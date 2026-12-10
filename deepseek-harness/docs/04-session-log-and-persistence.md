---
doc_id: FLOW-04
title: Session 日志与持久化
owner: flow-session
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["Session 接口与 SessionStore", "append-only 日志与 seq 校验/repair", "SessionEventMap 与 durable/live 边界", "投影缝", "模型历史投影", "fork/resume 与迁移链", "JSONL/SQLite 后端与代际选择", "标题/统计/导出/检索"]
scope_out: ["prompt 组装细节(FLOW-07)", "RPC 传输(FLOW-10)", "UI 展示(FLOW-11)"]
entry_anchor: "`Session` @ packages/core/session/src/session.ts:31"
exit_anchor: "`JsonlSessionPersistence` @ packages/session/session-persistence-jsonl/src/index.ts:347"
handoff:
  - peer: FLOW-07
    direction: out
    anchor_id: "H-LOG-TO-PROMPT"
    from: "模型历史由日志投影而来，含 compaction 摘要"
    to: "`Session` @ packages/core/session/src/session.ts:31"
  - peer: FLOW-10
    direction: out
    anchor_id: "H-LOG-TO-RPC"
    from: "Host 的 Session 控制器把日志投给浏览器"
    to: "`SessionController` @ packages/api/session-controller/src/index.ts:82"
  - peer: FLOW-12
    direction: out
    anchor_id: "H-LOG-TO-PERSIST"
    from: "会话日志落盘并做格式迁移"
    to: "`JsonlSessionPersistence` @ packages/session/session-persistence-jsonl/src/index.ts:347"
unverifiable: ["运行时行为（本树无依赖，不可执行）"]
conflicts: []
open_questions: []
---

# Session 日志与持久化

## 1. 一句话总览

一个 Session 就是一条**只追加、seq 连续、每条形如 `{type,seq,time,data}` 的 JSON 事件流**：`Session.append` 是唯一写入口，在入口处做 JSON 无损快照与 surface 校验；模型历史不是被"保存"下来的，而是由 `surfaceOp` 标记 + `deriveMessages()` 从这条流**投影**出来的，落盘只是同一个事件流的物理编码（JSONL 代际文件 / SQLite 行），并通过 `SESSION_FORMAT_VERSION` 与相邻迁移链决定"这份日志本代能否读、能读就原地升代、不能读就拒绝"。

## 2. 时序图（真实符号名）

```mermaid
sequenceDiagram
    autonumber
    participant Loop as ReactLoopAgent (agent.ts)
    participant Sess as Session (session-store/src/index.ts:208)
    participant SM as SurfaceManager (session-store/src/surface.ts:296)
    participant Data as SessionData (session-data/src/data.ts:58)
    participant Store as SessionStore (session-store/src/index.ts:593)
    participant Proj as SessionProjectionRegistry (session-projection/src/index.ts:291)
    participant Jsonl as JsonlSessionHandle (storage.ts:86)
    participant Disk as JSONL generation file

    Loop->>Sess: append('assistant/message', data, {surfaceOp:'append'})
    Sess->>Sess: snapshotAppend() → snapshotJsonValue()
    Sess->>Sess: createAppendEvent() → validateSessionEventData()
    Sess->>SM: validateNext(event)
    SM->>SM: planSurfaceEvent()（surfaceOp / sourceEventSeqs / 消息投影）
    Sess->>Sess: log.push(event) + data.append([event])
    Sess->>SM: applySurfacePlan()（提交 surface 变更）
    Sess-->>Store: collectSessionCallbacks('session/event') → invokeContainedSessionObservers()
    Store-->>Proj: drive(session, event)（每个 projection unit.apply）
    Store-->>Jsonl: enqueueLive(event)（structuredClone 后入缓冲）
    Note over Jsonl: LIVE_WRITE_BATCH_MAX_DELAY_MS = 200ms 到期
    Jsonl->>Jsonl: drainLive() → persistContiguous(batch)
    Jsonl->>Disk: persistBatch() → materialize() / appendLines() + fsync
    Loop->>Store: flush(session)
    Store->>Jsonl: 'session/flush' → drainLive() + flush()
    Loop->>Sess: deriveMessages()
    Sess->>SM: surface.nodes + contentGeneration
    SM-->>Sess: deriveEventMessage(event, projectedMessages)
    Sess-->>Loop: Message[]（深冻结、按节点缓存）
```

## 3. 分阶段正文

### 3.1 事件从 append 到落盘到被投影成模型历史（flowchart）

```mermaid
flowchart TD
    A["`Session.append` @ session.ts:131"] --> B["`snapshotAppend` @ session-store/src/index.ts:176<br/>snapshotJsonValue：读一次、校验一次、拷贝一次"]
    B --> C["`createAppendEvent` @ index.ts:195<br/>seq = log.length，time = Date.now()"]
    C --> D["`validateNext` @ surface.ts:321"]
    D --> E{"surface 事件？<br/>SurfaceEventType"}
    E -- 是 --> F["`planSurfaceEvent` @ surface.ts:185<br/>surfaceOp='append' | replace"]
    E -- 否（log-only） --> G["无 surfaceOp / sourceEventSeqs<br/>否则抛错"]
    F --> H["`commit` @ index.ts:475 / `#appendEvents` @ index.ts:382<br/>log.push + data.append"]
    G --> H
    H --> I["`applySurfacePlan` @ surface.ts:247<br/>nodes / replaceGeneration / contentGeneration"]
    H --> J["`session/event` 广播<br/>index.ts:400 与 index.ts:483"]
    J --> K["durable 侧：`enqueueLive` @ storage.ts:278<br/>200ms 批量窗口"]
    J --> L["live/projection 侧：`drive` @ projection/index.ts:910<br/>纯同步 fold，无 I/O"]
    K --> M["`persistContiguous` @ storage.ts:323<br/>assertContiguous → persistBatch"]
    M --> N["`materialize` @ index.ts:1401（首次）<br/>或 `appendLines` @ index.ts:1549（追加）"]
    N --> O[("session.vN.jsonl.zstd<br/>代际文件，永不改写")]
    L --> P["`snapshot` @ projection/index.ts:520<br/>asOfSeq 一致切面"]
    I --> Q["`deriveMessages` @ session-store/src/index.ts:558"]
    Q --> R["`deriveEventMessage` @ core/session/src/surface.ts:120"]
    R --> S["Message[] → `buildRequest` @ agent-loop/src/agent.ts:638"]
    P --> S
```

### 3.2 Session 接口与 SessionStore：所有权先于写权限

**做什么。** `Session` 是纯接口，声明 `header`/`id`/`seq`/`inheritedEventCount`/`firstLiveSeq`/`firstLifecycleSeq`、两种 `append` 重载、`deriveMessages()`、`deriveEventMessage()`、`requestHeader()`、`requestContext()`、`toolHistory()`。实现类是 `SessionStore` 包里的 `Session`；`ctx.sessions` 是 `SessionStore` 服务，负责 `prepare`/`enter`/`announce`/`flush`/`get`/`list` 与消息投影注册。

**代码锚点。**
- 接口：`Session` @ [packages/core/session/src/session.ts:31](../../../deepseek-harness/packages/core/session/src/session.ts#L31)；`seq` 明确写着"永远是 log 长度"（`seq = log.length` 连续性契约）@ [packages/core/session/src/session.ts:117](../../../deepseek-harness/packages/core/session/src/session.ts#L117)。
- 实现：`Session` @ [packages/core/session-store/src/index.ts:208](../../../deepseek-harness/packages/core/session-store/src/index.ts#L208)；`static fromData` @ [packages/core/session-store/src/index.ts:247](../../../deepseek-harness/packages/core/session-store/src/index.ts#L247)。
- 存储服务：`SessionStore` @ [packages/core/session-store/src/index.ts:593](../../../deepseek-harness/packages/core/session-store/src/index.ts#L593)；`prepare` @ .../index.ts:634；`enter` @ .../index.ts:642；`announce` @ .../index.ts:689；`flush` @ .../index.ts:735。
- 接口侧契约：`SessionStore` @ [packages/core/session/src/store.ts:16](../../../deepseek-harness/packages/core/session/src/store.ts#L16)；`flush` @ [packages/core/session/src/store.ts:75](../../../deepseek-harness/packages/core/session/src/store.ts#L75)。

**为什么这么设计。** 构造与发布被拆成三步，是为了让"能写"这件事有一个显式闸门。`prepare` 只构造对象并把它登记为 `null` 附件（未入册）；`enter` 装发布钩子并入册，但 `announcement: 'pending'`，此时 `publicationEntry()` 直接抛 `cannot append outside... / cannot append before session/created completes`；`announce` 同步派发 `session/created`，同步抛错会否决创建并回滚（`announce` 的 `try/catch` 把状态置 `failed`）。源码注释说明理由是"让调用方先 yield detach disposer 再 announce，这样抛错的 created 监听器会回滚而不是泄漏"（`enter` @ [packages/core/session/src/store.ts:49](../../../deepseek-harness/packages/core/session/src/store.ts#L49) 起的 JSDoc）。`session/created` 契约见 `session/created` @ [packages/core/session/src/index.ts:52](../../../deepseek-harness/packages/core/session/src/index.ts#L52)。

**常见误解。**
- 误解：`new Session(...)` 之后就能写。事实：构造函数是 private，只能走 `Session.fromData`；且 store-owned Session 在 `announce` 完成前 `append` 必抛（`publicationEntry` @ [packages/core/session-store/src/index.ts:455](../../../deepseek-harness/packages/core/session-store/src/index.ts#L455)）。
- 误解：`prepare` 抛错后 data 被回收。事实：`prepare` 的 JSDoc 明确"`create` 抛错时 data 仍归调用方"（@ [packages/core/session-store/src/index.ts:629](../../../deepseek-harness/packages/core/session-store/src/index.ts#L629)）。
- 误解：`get`/`list` 返回快照。事实：返回的是活对象，`list()` 只是复制外层数组（@ [packages/core/session-store/src/index.ts:767](../../../deepseek-harness/packages/core/session-store/src/index.ts#L767)）。

### 3.3 append：唯一写入口，模型可见性在入口处被强制

**做什么。** `append` 分两条路径：单事件 `append(type, data, ...opts)` 与批量 `append(inputs)`（`SessionEventInput[]` 元组）。两者都先 `snapshotJsonValue` 深快照（BigInt/函数/undefined/-0/NaN/环/稀疏数组/Map/Set/Date 一律抛），再 `deepFreeze`，再 `validateSessionEventData`，再走 `SurfaceManager.validateNext`/`prepareBatch`，最后 `log.push` + `data.append` + 提交 surface + 广播 `session/event`。

**代码锚点。**
- 两个重载声明：`append` @ [packages/core/session/src/session.ts:131](../../../deepseek-harness/packages/core/session/src/session.ts#L131) 与 @ [packages/core/session/src/session.ts:175](../../../deepseek-harness/packages/core/session/src/session.ts#L175)。
- 实现：`append` @ [packages/core/session-store/src/index.ts:354](../../../deepseek-harness/packages/core/session-store/src/index.ts#L354)。
- 快照与建事件：`snapshotAppend` @ [packages/core/session-store/src/index.ts:176](../../../deepseek-harness/packages/core/session-store/src/index.ts#L176)；`createAppendEvent` @ [packages/core/session-store/src/index.ts:195](../../../deepseek-harness/packages/core/session-store/src/index.ts#L195)。
- 单事件提交：`commit` @ [packages/core/session-store/src/index.ts:475](../../../deepseek-harness/packages/core/session-store/src/index.ts#L475)。
- 批量提交：`#appendEvents` @ [packages/core/session-store/src/index.ts:382](../../../deepseek-harness/packages/core/session-store/src/index.ts#L382)。
- 事件本地校验（request/header 空字段、developer 角色、tool 失败一致性）：`validateSessionEventData` @ [packages/core/session/src/surface.ts:166](../../../deepseek-harness/packages/core/session/src/surface.ts#L166)。
- 广播：`session/event` @ [packages/core/session/src/index.ts:75](../../../deepseek-harness/packages/core/session/src/index.ts#L75)（`@mode emit`，监听器失败被逐条包含）。

**为什么这么设计（"模型可见 ⟺ 已记录"的第一半）。** 硬规则写在 `AGENTS.md`：`Model-visible ⟺ logged` @ ./AGENTS.md:145，以及 `docs/architecture.md`：`Model-visible means logged` @ docs/architecture.md:136。代码把它落成两件事：(1) 类型层面，任何产生消息的事件**必须**是 `SurfaceEventType` 并携带 `surfaceOp`，非 surface 事件在编译期就被禁止携带 `surfaceOp`（`SurfaceIntent` @ [packages/core/session/src/types.ts:462](../../../deepseek-harness/packages/core/session/src/types.ts#L462)、`SessionEvent` 的条件交叉 @ [packages/core/session/src/types.ts:490](../../../deepseek-harness/packages/core/session/src/types.ts#L490)）；(2) 运行层面，`validateSurfaceMetadata` 对"surface 类型缺 marker"直接抛 `requires a surfaceOp marker`（@ [packages/core/session/src/surface.ts:299](../../../deepseek-harness/packages/core/session/src/surface.ts#L299)），对"非 surface 类型带了 marker"抛 `is not surface-eligible and cannot carry surfaceOp`（@ [packages/core/session/src/surface.ts:290](../../../deepseek-harness/packages/core/session/src/surface.ts#L290)）。因此进不了日志的东西，也进不了 `deriveMessages()`——因为它只能沿 `surface.nodes` 走。

**为什么是"入口处失败"而不是"落盘处失败"。** `append` 的 JSDoc 写明"The event log is the durable source of truth, so a bad event fails at the append site rather than later during a backend flush"（@ [packages/core/session/src/session.ts:169-171](../../../deepseek-harness/packages/core/session/src/session.ts#L169-L171)）。这保证 `session.snapshotEvents()` 恒等于任何后端可持久化的内容（`Durability contract` 一节 @ docs/subsystems/session.md:1102）。

**常见误解。**
- 误解：`append` 是同步落盘。事实：热路径不碰 I/O，持久化插件异步缓冲（`append` @ [packages/core/session/src/session.ts:131-137](../../../deepseek-harness/packages/core/session/src/session.ts#L131-L137)；`enqueueLive` @ [packages/session/session-persistence-jsonl/src/storage.ts:278](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L278)）。
- 误解：监听器抛错会让 append 失败。事实：`invokeContainedSessionObservers` 逐监听器 try/catch 并 `logger.warn`（@ [packages/core/session-store/src/index.ts:59](../../../deepseek-harness/packages/core/session-store/src/index.ts#L59)），提交已生效。
- 误解：`data` 按引用存。事实：存的是快照，读回 `event.data` 永远不是调用方那块可变对象（`snapshotAppend` @ [packages/core/session-store/src/index.ts:176](../../../deepseek-harness/packages/core/session-store/src/index.ts#L176)）。

### 3.4 批量 append 的原子性边界

**做什么。** `append(inputs)` 先对全部成员做快照与校验，再一次性赋 seq、一次性 `prepareBatch`（可能先在一个隔离 fold 状态上试跑），全部通过后才 `log.push` 全部成员并发布。

**代码锚点。** `#appendEvents` @ [packages/core/session-store/src/index.ts:382](../../../deepseek-harness/packages/core/session-store/src/index.ts#L382)；`prepareBatch` @ [packages/core/session-store/src/surface.ts:337](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L337)（快路径直接复用当前 state，慢路径克隆 `nodes`/`projectedMessages`/`projections` 后试跑）。

**为什么。** 观察者必须看到"完整已提交日志与最终消息面"，且任一候选失败都要在日志变化前拒绝（`append` @ [packages/core/session/src/session.ts:123-131](../../../deepseek-harness/packages/core/session/src/session.ts#L123-L131)）。`session/event` 的 JSDoc 补充：数组 append 先提交全部成员，再按顺序发布，`session.seq` 与 `session.surface` 已包含整批（@ [packages/core/session/src/index.ts:66-68](../../../deepseek-harness/packages/core/session/src/index.ts#L66-L68)），`currentBatchPublication` 标识当前正在投递的成员。

**常见误解。** 误解：批量 append 等于崩溃原子。事实：接口明确 "Persistence listeners retain their own durability rules"（`append` @ [packages/core/session/src/session.ts:123-131](../../../deepseek-harness/packages/core/session/src/session.ts#L123-L131)），store README 亦写 "array admission alone does not guarantee crash-atomic storage"（@ packages/core/session-store/README.md:157）。

### 3.5 durable 事件与 live 事件的分流

这是本文最容易被混淆的一处，必须分清两个**完全不同的命名空间**。

**A. durable（进日志的东西）** —— `SessionEventMap` 的成员（`SessionEventMap` @ [packages/core/session/src/types.ts:274](../../../deepseek-harness/packages/core/session/src/types.ts#L274)）以及插件通过 declaration merging 合并进来的成员（例：`agent/inbox/spliced` @ [packages/core/agent/src/types.ts:110](../../../deepseek-harness/packages/core/agent/src/types.ts#L110)、`model/selection` @ [packages/core/agent/src/types.ts:121](../../../deepseek-harness/packages/core/agent/src/types.ts#L121)、`session/title` @ [packages/session/session-title/src/index.ts:78](../../../deepseek-harness/packages/session/session-title/src/index.ts#L78)）。其中：

- **turn/\* 与 tool/\***：`turn/start` @ [packages/core/session/src/types.ts:281](../../../deepseek-harness/packages/core/session/src/types.ts#L281)、`turn/end` @ .../types.ts:290、`step/start` @ .../types.ts:292、`step/end` @ .../types.ts:294、`tool/call` @ .../types.ts:353、`tool/result` @ .../types.ts:367。它们是 **log-only**：不携带 `surfaceOp`，不投影成消息（`deriveEventMessage` 的 `default: return null` @ [packages/core/session/src/surface.ts:147](../../../deepseek-harness/packages/core/session/src/surface.ts#L147)）。
- **真正产生模型历史的只有 5 种**：`SurfaceEventType` @ [packages/core/session/src/types.ts:431](../../../deepseek-harness/packages/core/session/src/types.ts#L431) = `system/message` | `developer/message` | `user/message` | `assistant/message` | `tool/result`。
- 注意 `tool/result` 是唯一"既是 tool/\* 又上 surface"的类型；`assistant/message` 上 surface 但**禁止**带 `sourceEventSeqs`（`assertSourceEventReferences` @ [packages/core/session/src/surface.ts:317](../../../deepseek-harness/packages/core/session/src/surface.ts#L317)），因为它把 provider 原始流内嵌在 `data.stream` 里。

**B. live（根本不进日志的东西）** —— Cordis 事件族 `agent/*`，声明在 `packages/core/agent/src/runtime-types.ts` 的 `interface Events` 里：`agent/created` @ .../runtime-types.ts:291、`agent/disposed` @ ...:300、`agent/status` @ ...:310、`agent/inbox/inserted` @ ...:318、`agent/inbox/claimed` @ ...:329、`agent/inbox/discarded` @ ...:337、`agent/pre-step` @ ...:351、`agent/request` @ ...:374、`agent/request-error` @ ...:390、`agent/assistant-stream` @ ...:400、`agent/turn-stopping` @ ...:418、`agent/error` @ ...:430。它们有 `@mode emit` / `waterfall` / `serial`，是**进程内**通知，没有 `seq`、不落盘、不参与 resume。

**分流的判据（一句话）**：看它是 `SessionEventMap` 的 key 还是 Cordis `Events` 的 key。`agent/*` 里唯一持久化的是 `agent/inbox/spliced`——它被**特意**声明成 `SessionEventMap` 成员（@ [packages/core/agent/src/types.ts:110](../../../deepseek-harness/packages/core/agent/src/types.ts#L110)），Ports 上就写着 "The session-projection registry applies the committed event before `Session.append()` returns; Inbox live notifications follow that commit"。

**为什么这么分。** `agent/assistant-stream` 的 JSDoc 给出范例："Chunk frames are transient; the loop appends one final v2 `assistant/message` or `assistant/attempt` with the same stream before a committed end frame"（@ [packages/core/agent/src/runtime-types.ts:392-394](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L392-L394)）。即：**流式帧是 live，结算事件是 durable，两者共享同一条被压缩的 stream**。这样 UI 能实时渲染，而日志仍是唯一可重放的真相。

**常见误解。**
- 误解：`agent/*` 都在日志里。事实：只有声明进 `SessionEventMap` 的那几个（如 `agent/inbox/spliced`）在日志里。
- 误解：`turn/*` 会投影成消息。事实：不会，见 `deriveEventMessage` 的 `default` 分支。
- 误解：`assistant/attempt` 也是 live。事实：它是 durable 的 `assistant/attempt` @ [packages/core/session/src/types.ts:347](../../../deepseek-harness/packages/core/session/src/types.ts#L347)，只是"不产生 surface 消息"。

### 3.6 surface：`surfaceOp` 决定"如何进入模型可见序列"

**做什么。** surface 是一个**有序的 message-producing 事件序列**（`SessionSurface` @ [packages/core/session/src/surface.ts:252](../../../deepseek-harness/packages/core/session/src/surface.ts#L252)），只有两种操作：`'append'`（尾部追加）与 `{op:'replace', startSeq, endSeq}`（用当前节点替换一段已有 surface 节点）。

**代码锚点。**
- 类型：`SurfaceOp` @ [packages/core/session/src/types.ts:454](../../../deepseek-harness/packages/core/session/src/types.ts#L454)；`SurfaceIntent` @ [packages/core/session/src/types.ts:462](../../../deepseek-harness/packages/core/session/src/types.ts#L462)。
- 校验：`validateSurfaceMetadata` @ [packages/core/session/src/surface.ts:361](../../../deepseek-harness/packages/core/session/src/surface.ts#L361)；`assertSourceEventReferences` @ [packages/core/session/src/surface.ts:317](../../../deepseek-harness/packages/core/session/src/surface.ts#L317)（引用必须是**更早**的 seq、不得重复、replace 必须覆盖全部被遮蔽节点）。
- 增量执行器：`SurfaceManager` @ [packages/core/session-store/src/surface.ts:296](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L296)；`validateNext` @ ...:321；`prepareBatch` @ ...:337；`_processDelta` @ ...:415；`_assertProjections` @ ...:433。
- 全量 fold（等价实现，供离线重建）：`foldSurface` @ [packages/core/session-store/src/surface.ts:278](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L278)。

**为什么。** 引入 surface 是为了让**压缩**可以"改写模型看到的历史，但不动已提交的日志"。compaction 的做法就是 append 一条新的 `user/message` 摘要，`surfaceOp: {op:'replace', startSeq: start, endSeq: end}`，并把被遮蔽的 seq 全部写进 `sourceEventSeqs`（`compaction-basic` 的 `session.append('user/message', checkpointMessage, {...})` @ [packages/compaction/compaction-basic/src/region.ts:512](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L512)）。这样 `isAppendSurfaceEvent` / `isReplacementSurfaceEvent` 能把"给人看的人类转录"与"给模型看的当前 surface"分开（@ [packages/core/session/src/surface.ts:89](../../../deepseek-harness/packages/core/session/src/surface.ts#L89) 与 @ .../surface.ts:102 的 JSDoc 明确说明 replacement 不该用来渲染人类转录）。

**常见误解。**
- 误解：replace 会删除事件。事实：日志一字不改，只有 surface 的节点集合变了；`replaceGeneration`/`contentGeneration` 递增（@ [packages/core/session-store/src/surface.ts:253-260](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L253-L260)），`deriveMessages` 据此重建缓存。
- 误解：任意事件都能 replace。事实：`tool/result` 的 replace 只能改 `content`（`assertToolResultRewrite` @ [packages/core/session-store/src/surface.ts:133](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L133)），node 0 若是 system prompt 只能被"覆盖它自己那一个节点"的 `system/message` 改写（`assertSystemHeadRewrite` @ .../surface.ts:169）。

### 3.7 必答 1：`deriveMessages` 在哪、由谁调用

**结论。** `Session.deriveMessages()` 在 `Session` 实现类上（`deriveMessages` @ [packages/core/session-store/src/index.ts:558](../../../deepseek-harness/packages/core/session-store/src/index.ts#L558)），单节点纯函数是 `deriveEventMessage`（@ [packages/core/session/src/surface.ts:120](../../../deepseek-harness/packages/core/session/src/surface.ts#L120)，实现类转发 @ [packages/core/session-store/src/index.ts:581](../../../deepseek-harness/packages/core/session-store/src/index.ts#L581)）。**唯一的生产调用点是 agent-loop 组装请求时**：`buildRequest` 里 `const boundaryMessages = session.deriveMessages()`（@ [packages/core/agent-loop/src/agent.ts:710](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L710)），随后 `markAgentLoopRequest(Object.freeze({... messages: boundaryMessages, toolHistory: session.toolHistory() ...}))`。

**算法。** 遍历 `surface.nodes`（不是整条日志），对每个 seq 取 `log[seq]` 调 `deriveEventMessage`，null 的跳过（空 content 的 assistant/message 就是空）。缓存用 `surface.contentGeneration` 作代：generation 变了就整体重建，否则只对 `nodes.slice(this.derivedNodes)` 增量补齐（@ [packages/core/session-store/src/index.ts:562-577](../../../deepseek-harness/packages/core/session-store/src/index.ts#L562-L577)）。

**保证"模型可见 ⟺ 已记录"的第二半。** 因为 `deriveMessages()` 只读 `surface.nodes`，而 `surface.nodes` 只可能由带 `surfaceOp` 的事件推入（`validateSurfaceMetadata` 强制），所以"模型能看到的每条消息"必然对应一条已提交事件。反过来，"已记录但不该给模型看的"（`assistant/attempt`、`turn/*`、`llm/retry` 等）在 `deriveEventMessage` 的 `default` 分支返回 null（@ [packages/core/session/src/surface.ts:147](../../../deepseek-harness/packages/core/session/src/surface.ts#L147)）。README 把它写成一句话："Model-visible means logged: anything that reaches a model request must be reconstructable from the log."（@ packages/core/session-store/README.md:175）

**常见误解。**
- 误解：`deriveMessages` 每次全量重算。事实：正常尾部增长是 O(新增节点)，只有 replace 或消息投影（`contentGeneration` 变化）才重建（`deriveMessages` @ [packages/core/session/src/session.ts:216-223](../../../deepseek-harness/packages/core/session/src/session.ts#L216-L223)）。
- 误解：调用方可以改返回的消息来"改历史"。事实：返回数组每次新建，元素是共享且深冻结的（同上 JSDoc）。

### 3.8 必答 2：`assistant/attempt` 与 `assistant/message` 的分叉点

**分叉点只有一处**：`AssistantStreamAttempt.settle(eventType, append)`（`settle` @ [packages/core/agent-loop/src/assistant-stream.ts:79](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L79)）。它接收 `'assistant/message' | 'assistant/attempt'`，先同步执行 `append()`，成功后才 `emit({type:'end', outcome:{kind:'committed', eventType, seq}})`；`append()` 抛错则 `abandon()` 并重抛。也就是说：**durable 结算先于 live 的 end 帧**。

**决策树（按 agent.ts 实测）。**
1. 流被 abort，且 `live.interruptedBlocks()` 非空 → `assistant/message` + `interrupted: true` + `usage` + `stream`，`surfaceOp:'append'`（@ [packages/core/agent-loop/src/agent.ts:487-501](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L487-L501)）。这是"已交付的文本前缀"，必须让模型下一轮看到。
2. 流被 abort，可见前缀为空 → `assistant/attempt`，只带 `{turn, step, stream}`（@ .../agent.ts:505）。**没有 surfaceOp**：不带任何模型可见内容。
3. `finish.kind === 'error' | 'aborted'` → `assistant/attempt`（@ .../agent.ts:528），随后走 `agent/request-error` waterfall 决定 retry 与否。
4. 正常完成 → `assistant/message`，带 `message`、`usage`、`stream`（@ .../agent.ts:558-564）。

**各自写什么。** `assistant/message` 写 `data.message`（assembled blocks + provider/model + 可选 replayState）、`data.stream`（精确压缩后的定时 chunk）、可选 `usage`、可选 `interrupted`；类型定义见 `assistant/message` @ [packages/core/session/src/types.ts:333](../../../deepseek-harness/packages/core/session/src/types.ts#L333)。`assistant/attempt` 只有 `{turn, step, stream}`，见 @ [packages/core/session/src/types.ts:347](../../../deepseek-harness/packages/core/session/src/types.ts#L347)，JSDoc 写明它"preserves a failed, retried, cancelled, or stream-error attempt that reached settlement without fabricating model-visible history"。

**为什么。** 让"provider 的 token 计费"和"模型可见历史"解耦：失败的 attempt 也要留住 usage 与 stream 供计费/诊断，但绝不能在 transcript 里凭空多一条 assistant 消息。`Durability contract` 把这写成硬契约："every Assistant attempt is one `assistant/message` or `assistant/attempt` whose embedded compact stream preserves the original timed chunks"（@ docs/subsystems/session.md:1102 起）。

**常见误解。**
- 误解：失败的请求不落盘。事实：落的是 `assistant/attempt`，只是不上 surface。
- 误解：两个事件都会写 `message`。事实：`assistant/attempt` 没有 `message` 字段（类型上就没有）。
- 误解：stream 只是 UI 用。事实：`assertCurrentAssistantStreams` 会在隔离校验时重放 stream 并核对 `message.content`/`usage`/`replayState` 与之一致（@ [packages/session/session-persistence-jsonl/src/generation.ts:553](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L553)）。

### 3.9 必答 5：投影（projection）与直接 fold 的区别，为什么要 registry

这里的"投影"有两层，必须分开讲，否则一定会混。

**第一层：消息投影（message projection）——改的是"内容"，不改结构。**
`SessionMessageProjection`（@ [packages/core/session/src/surface.ts:35](../../../deepseek-harness/packages/core/session/src/surface.ts#L35)）是一个**纯解释器**：`project(event, context) → ReadonlyMap<SessionSeq, Message>`，把某个插件事件对**已有消息内容**的修改叠加上去，且必须保持消息 identity 与节点成员关系不变。`Session.deriveEventMessage` 会先查 `projectedMessages.get(event.seq)`，命中就直接返回投影后的消息（@ [packages/core/session/src/surface.ts:124-125](../../../deepseek-harness/packages/core/session/src/surface.ts#L124-L125)）。

为什么需要它：某些事件**必须**改已提交消息，但又不能是 surface 事件（否则每次改图都要 replace 一次、污染 surface 与人类转录）。实例是图片卸载：`image/offload` 事件 + `imageOffloadProjection`（@ [packages/compaction/compaction-image-offload/src/projection.ts:40](../../../deepseek-harness/packages/compaction/compaction-image-offload/src/projection.ts#L40)），注册在 `ctx.sessions.registerMessageProjection(imageOffloadProjection)`（@ [packages/compaction/compaction-image-offload/src/index.ts:26](../../../deepseek-harness/packages/compaction/compaction-image-offload/src/index.ts#L26)）。registry 在 store 侧：`registerMessageProjection` @ [packages/core/session-store/src/index.ts:601](../../../deepseek-harness/packages/core/session-store/src/index.ts#L601)（同 type 重复注册直接抛）。"必须提供解释器"是硬约束：`MESSAGE_PROJECTION_EVENT_TYPES`（@ [packages/core/session/src/known-event-types.ts:91](../../../deepseek-harness/packages/core/session/src/known-event-types.ts#L91)）里的类型（当前只有 `image/offload`）若没注册解释器，replay 直接抛 `requires a message projection; load its owning plugin`（@ [packages/core/session-store/src/surface.ts:213-214](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L213-L214)）；解释器被卸载则后续读抛 `was removed or replaced`（`_assertProjections` @ [packages/core/session-store/src/surface.ts:433](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L433)）。

**第二层：会话投影（session projection）——每域一个"当前值"，供客户端/服务读。**
`ProjectionDefinition<K,S>`（@ [packages/session/session-projection/src/index.ts:84](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L84)）= `key` + `stateSchema` + `init(header, inheritedEventCount)` + `apply(state, event)`（纯同步，无关事件必须**返回同一引用**）+ 可选 `wire`（`view`/`viewSchema`/`summary`）+ `stateVersion`。registry 是 `SessionProjectionRegistry`（@ [packages/session/session-projection/src/index.ts:291](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L291)），在构造时**只订阅一次** `session/event`（@ .../index.ts:319）并 `drive`（@ .../index.ts:910）每个已提交事件穿过所有 unit。

**与"直接 fold"的区别。**
| 维度 | 直接 fold（`foldSurface` / 自己 reduce 日志） | projection registry |
|---|---|---|
| 谁拥有订阅 | 每个消费者自己 | 框架一份 `session/event` 订阅 |
| 增量还是全量 | 通常全量重放 | 每 unit 维护 `observedSeq` 水位，只增量 |
| 跨重启 | 每次从头 | `checkpoint`/`restore`/`hydrate` 用持久化缓存行快进 |
| 一致性切面 | 调用方自己保证 | `snapshot().asOfSeq` 与该次读取同 tick |
| 变更通知 | 无 | `onChanged`/`onEventChanged`，`Object.is` 双闸门 |

**为什么需要 registry（而不是各域自己 fold）。** 三条理由都能在代码里找到依据：
1. **订阅只有一份**：`session/event` 是同步热路径，每加一个自己 fold 的消费者就多一次全量遍历；registry 把"遍历"变成"一次遍历 N 个 unit"（`drive` @ [projection/index.ts:910](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L910) 的 for 循环）。
2. **冷启动必须能快进**：`ProjectionCheckpointRow`（@ [packages/session/session-projection/src/index.ts:202](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L202)）把"每 unit 的状态 + 已折叠到哪个 seq + stateVersion"存成 `(sessionId, key, ver, seq, val)` 行；`restore`（@ .../index.ts:734）对 `ver` 不匹配或水位越界的行直接丢弃并回退全量；`restoreFloor`（@ .../index.ts:660）刻意取"最低可用水位 - 1"作为尾读锚点，这样"日志比缓存短"（崩溃修复截断）能被检出而不是被当成最新。这部分落在 `SessionProjectionCache`（@ [packages/session/session-projection-cache/src/index.ts:106](../../../deepseek-harness/packages/session/session-projection-cache/src/index.ts#L106)）。
3. **一致性由框架给，不由每个域给**：`snapshot`（@ .../index.ts:520）与 `snapshotData`（@ .../index.ts:535）同步返回 `values` + `asOfSeq`，`ProjectionSnapshot` @ .../index.ts:187。

**常见误解。**
- 误解：projection 是异步的。事实：`ProjectionDefinition` 的 JSDoc 明确"All functions MUST be synchronous (an async unit would tear the carriers' consistency cut)"（@ [packages/session/session-projection/src/index.ts:80-82](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L80-L82)）；异步 view 返回 Promise 会让 `viewSchema.parse` 失败。
- 误解：`SessionProjectionMap` 是运行时的东西。事实：它是**纯类型**表（`SessionProjectionMap` @ [packages/session/session-projection/src/types.ts:42](../../../deepseek-harness/packages/session/session-projection/src/types.ts#L42)），运行时只有 `wire` 决定哪些 key 发给客户端。
- 误解：两种 projection 是一回事。事实：消息投影改 `Message` 内容、挂在 SessionStore；会话投影算每域当前值、挂在 `ctx.sessionProjections`。二者唯一的连接点是都在 `session/event` 之后生效。

### 3.10 必答 3：读 open 与写 open 的代际处理差别

**先看"代际"是什么。** 每个 Session 有自己的目录，里面按格式版本放**只追加的整代文件**：`session.vN.jsonl(.zstd)`，v0 保留原名 `session.jsonl`（`sessionFormatLogFilename` @ [packages/session/session-format/src/filename.ts:14](../../../deepseek-harness/packages/session/session-format/src/filename.ts#L14)，`parseSessionFormatLogFilename` @ .../filename.ts:26，JSONL 侧包装 `generationLogFilename` @ [packages/session/session-persistence-jsonl/src/format.ts:59](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L59)）。当前写的代 = `SESSION_FORMAT_VERSION`（=4，`SESSION_FORMAT_VERSION` @ [packages/core/session/src/types.ts:92](../../../deepseek-harness/packages/core/session/src/types.ts#L92)），`logPath` 由此得到（@ .../format.ts:300）。

**"选最高代"由同一段代码决定**：`resolveGenerationInDirectory` 用 `latestGeneration`（@ [packages/session/session-persistence-jsonl/src/index.ts:256](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L256)）取**数值最大**的规范文件名（@ .../index.ts:1672）。注意它先查"对向压缩"的代，有就抛 `encodingMismatch`——即 `zstd` 与 `none` 两种编码不能混在同一目录。

**读 open（`access === 'read'`）**：`open` @ [packages/session/session-persistence-jsonl/src/index.ts:501](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L501)。对历史代，它调用 `requireStoredLog`（@ .../index.ts:672）走到 `prepareStoredMigration`，拿到一个 `status:'prepared'` 的内存结果，然后**直接把 `primed: stored` 塞进读句柄**（@ .../index.ts:520-526），**绝不写盘**。源码注释写得很直白："The JSONL provider returns a read handle from that in-memory result without publishing"（@ docs/subsystems/persistence.md:196 起）。

**写 open（`access === 'write'`）**：同函数后半段（@ .../index.ts:538-560）。它先 `claimWrite`（进程内独占）+ `acquireLease`（跨进程文件租约，`SessionWriteLease` @ [packages/session/session-persistence-jsonl/src/lease.ts:58](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/lease.ts#L58)），再 `requireStoredLog`；若结果是 `prepared`，**必须** `publishStoredMigration`（@ .../index.ts:852 → `publishPreparedMigration` @ [generation.ts:883](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L883)）把当前代真正发布出去，然后才返回可写句柄。

**"拒绝未来版本"在哪判断 —— 三处，都在解码结构之前。**
1. **通用方向性文案**：`sessionFormatVersionRefusal(id, version)` 按 `version > SESSION_FORMAT_VERSION` 分叉出"升级 harness" vs "本构建无升级路径"（@ [packages/session/session-persistence/src/errors.ts:133](../../../deepseek-harness/packages/session/session-persistence/src/errors.ts#L133)）。
2. **元数据闸门**：`assertVersion` 在 `meta.version !== SESSION_FORMAT_VERSION` 时抛 `SessionFormatUnsupportedError`（@ [packages/session/session-persistence/src/storage-contract.ts:46](../../../deepseek-harness/packages/session/session-persistence/src/storage-contract.ts#L46)）。
3. **JSONL 冷读的具体分叉**：`requireStoredLog` 里 `selected.sourceVersion > SESSION_FORMAT_VERSION` 分支先尝试只读 header（`readGenerationHeader` @ .../index.ts:1309），再抛带 raw log 路径的拒绝（@ .../index.ts:707-720）；`resolveCurrentLog` 同样对未来代抛拒绝（@ .../index.ts:1002）。
4. **格式目录侧**：`readHeader` 对 `storedVersion > chain.currentVersion` 返回 `status:'unsupported'`（`createSessionFormatCatalog` @ [packages/session/session-format/src/catalog.ts:29-58](../../../deepseek-harness/packages/session/session-format/src/catalog.ts#L29-L58)）；迁移链 `plan` 对 `from > currentVersion` 抛 `uses newer format`（@ [packages/session/session-format/src/chain.ts:81-85](../../../deepseek-harness/packages/session/session-format/src/chain.ts#L81-L85)）。

**SQLite 的差别。** SQLite 后端没有"代际文件"，版本闸门在 header 解析处：`parseHeader` 在 `version !== SESSION_FORMAT_VERSION` 时抛同一类拒绝（@ [packages/session/session-persistence-sqlite/src/sqlite.ts:265](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/sqlite.ts#L265)）；冷归档读出时同样拒绝（@ .../cold.ts:125-127）。它的"代际"是**库结构**版本：`SCHEMA_VERSION = 3`（@ [packages/session/session-persistence-sqlite/src/schema.ts:8](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/schema.ts#L8)），语义上单调递增、只升不降。

**为什么读不发布、写才发布。** 因为"已提交代际永不改写"是硬约束（AGENTS.md 的 released Session data 一节，以及 `immutable generation files` @ [packages/session/session-persistence-jsonl/src/generation.ts:5](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L5)）：发布新代是**创建新文件**（`publishCurrentExclusive` 用 `link(2)` 原子占位，@ [generation.ts:816](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L816)），源文件字节/inode 一律不动。读路径没有写权限，自然不能发布；写路径持有租约，才允许"用新代替换旧代作为当前代"。发布前后还会做身份校验（`validateRelatedSources`、源 stat 比对），源在迁移过程中被改就抛 `JsonlGenerationSourceChangedError`（@ [generation.ts:904-909](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L904-L909)）。

**常见误解。**
- 误解：读到旧代会自动升级。事实：读 open 只得到 `prepared` 的内存结果，磁盘上仍是旧代。
- 误解：升级会覆盖 `session.v3.jsonl`。事实：会新写 `session.v4.jsonl`，源文件保留。
- 误解："最高代不可读但低代可读"时会回退。事实：`resolveGenerationInDirectory` 只取最高代；最高代是未来版本就直接拒（`docs/subsystems/persistence.md:196` 亦如此描述）。
- 误解：`zstd` 与 `none` 可共存。事实：`rejectOppositeArtifact` / `encodingMismatch` 明确拒绝混用。

### 3.11 必答 4：fork 的父前缀与子事件写入顺序、`inheritedEventCount` 语义

**顺序（严格四步）。** `buildForkSeed(events, boundary)`（@ [packages/core/session/src/fork.ts:21](../../../deepseek-harness/packages/core/session/src/fork.ts#L21)）做三件事，顺序固定：
1. `prefix = events.slice(0, boundary + 1)` —— 复制 `[0..boundary]` 闭区间（**保留源事件对象引用**）。
2. 在 `seq = boundary + 1` 处 **push 继承标记** `session/end-seed { inherited: true }`，`time` 复用 `events[boundary].time`。
3. 再 `concat(openTurnClosers(prefix, { kind: 'forked' }))` —— 未闭合 turn 的合成收尾（见下）。

也就是"父前缀 → 继承标记 → 合成收尾事件"三段。`buildForkCreation` 把 `seed: buildForkSeed(events, at)` 与 `inheritedEventCount: SessionLogOffset(at + 1)` 一起返回（@ [packages/core/session-data/src/data.ts:216-227](../../../deepseek-harness/packages/core/session-data/src/data.ts#L216-L227)），`parentSource.endSeq` 取 `min(at + 1, persistedEventCount)`。

**`inheritedEventCount` 的语义（三条，缺一不可）。**
- 它是**继承前缀长度**，数值上等于 `boundary + 1`（`buildForkCreation` 同上）。它指的是"子 Session 从父那里继承了多少条事件"，不是"子自己产生了多少条"。
- 它是**存储元数据，不是事件**：JSONL 把它写进 header 行（`toHeaderLine` 要求 seeded header 必须带 cut，@ [packages/session/session-persistence-jsonl/src/format.ts:124](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L124)）；恢复时由**最后一个带 `inherited: true` 的标记**推导（`v3-to-v4` 的 `transformEvent` 在遇到该标记时更新 `this.cut`，@ [packages/session/session-format-v3-to-v4/src/migration.ts:74-78](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/migration.ts#L74-L78)；校验侧 `assertReleasedV4Relationships` @ .../validation.ts:110）。
- 它**不等于** `firstLiveSeq`：`firstLiveSeq` 是"构造时种子的长度"（构造完成后追加的标记会占掉那个 seq 且不发布），见 `firstLiveSeq` @ [packages/core/session/src/session.ts:49-61](../../../deepseek-harness/packages/core/session/src/session.ts#L49-L61)；`firstLifecycleSeq` 在"新建 + isSeeded"时等于 `inheritedEventCount`，否则等于 `firstLiveSeq`（@ [packages/core/session-store/src/index.ts:266](../../../deepseek-harness/packages/core/session-store/src/index.ts#L266)）。`ownEvents()`/`isOwnSeq()` 都以 `inheritedEventCount` 为界（@ [packages/core/session-store/src/index.ts:337](../../../deepseek-harness/packages/core/session-store/src/index.ts#L337)、:342），并已标记 `@deprecated`。

**父前缀与子事件谁先落盘。** fork 子 Session 的**整条子日志（含父前缀与继承标记）在 create 时就整体写入子档案**：`SessionPersistence.create` 的 `parentSource.events` 会被"copy 完整 child log"（`create` @ [packages/session/session-persistence-jsonl/src/index.ts:452-462](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L452-L462)；实现 @ .../index.ts:465-486：`seed.length === 0` 走 `flush`，否则 `handle.append(seed)`）。也就是说：**不存在"先写父再写子"的两段提交**——父只是被读成 seed，子在一个原子创建里拿到完整前缀。

**为什么用"标记"而不是 header 字段。** `session/end-seed` 的 JSDoc 给了完整理由：seed 历史与 live 工作"byte-identical"，一个 owning 插件无法判断一个未闭合的 `compaction/start` 是崩溃残留还是正在进行；有了这条边界，边界之前的未闭合 bracket 一定是"已结束的 lifecycle"（`session/end-seed` @ [packages/core/session/src/types.ts:394-419](../../../deepseek-harness/packages/core/session/src/types.ts#L394-L419)）。同时它也标出"谁拥有这段历史"，而 `isSeeded` 只表示"有没有 fork 前缀"（`isSeeded` @ [packages/core/session/src/types.ts:123](../../../deepseek-harness/packages/core/session/src/types.ts#L123) 的 JSDoc 明确说"exact prefix length is Session state rather than ordinary header metadata"）。

**为什么还要合成收尾。** `openTurnClosers`（@ [packages/core/session/src/repair.ts:53](../../../deepseek-harness/packages/core/session/src/repair.ts#L53)）扫描到"有 `turn/start` 无 `turn/end`"时，先补未答复工具的 error `tool/result`（措辞按 cause 分 `interrupted`/`forked` 两套，@ .../repair.ts:32-41），再补 `step/end`，最后补 `turn/end { kind: 'forked' }`。理由：provider 拒绝"有 assistant tool-call 却无对应 tool 结果"的请求，而 fork 边界可能正好切在父 Session 的工具执行中途（`forked` 文案："The parent session may have completed it after the fork point"）。

**`needsInheritedSeedMarker` 与构造期的补标记。** 规则是"seeded 且 cut 处那条事件**不是**带 `inherited: true` 的标记时才需要补"（@ [packages/core/session/src/validation.ts:464-470](../../../deepseek-harness/packages/core/session/src/validation.ts#L464-L470)；`validateInheritedCut` 还要求"该标记必须是最后一个继承标记"，@ .../validation.ts:423-451）。构造函数据此在 `create` 模式补标记，`restore` 模式则只补普通 `session/end-seed {}`（@ [packages/core/session-store/src/index.ts:273-277](../../../deepseek-harness/packages/core/session-store/src/index.ts#L273-L277)）。

**常见误解。**
- 误解：`inheritedEventCount` = 父的 `seq`。事实：它是 `boundary + 1`（长度），父的 `seq` 可能更大（父在 fork 后继续写）。
- 误解：`isSeeded` 就够判断 fork。事实：`isSeeded` 只是布尔；精确 cut 要靠标记或存储元数据，且 `parentSession` 对普通 fork 是**可选**的、present 也不代表 subagent（`parentSession` @ [packages/core/session/src/types.ts:113-118](../../../deepseek-harness/packages/core/session/src/types.ts#L113-L118)）。
- 误解：fork 后父子共享日志。事实：子拿到的是复制（含未冻结对象被 `deepFreeze` 或 detached 快照），此后完全独立。

### 3.12 repair：崩溃尾巴怎么处理（读侧 vs 写侧）

**做什么。** 有两类"坏尾巴"，处理方式完全不同：

1. **物理撕裂尾**（一次 append 没写完）：只丢弃**不完整的最后一条记录**；若 Zstandard 帧撕裂但其中已 flush 出完整 JSONL 记录，则**把它们恢复出来**并在写路径第一次新 append 前先截断撕裂字节、再把恢复出的事件持久化重写（`readZstdPrefix` @ [packages/session/session-persistence-jsonl/src/index.ts:1099](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1099) 的 `tornTruncateTo` / `recoveredTail`，以及 `persistContiguous` @ [storage.ts:323-341](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L323-L341) 的提交顺序）。截断本身是 `truncateTornTail` @ .../index.ts:1049 → `repair` @ .../index.ts:1590。
2. **语义未闭合 turn**（日志完整但 turn 没结束）：**不截断、不修补**。持久化层只返回"物理上合法的连续前缀"，语义修复交给读侧：`interruptedTurnClosers`（@ [packages/core/session/src/repair.ts:209](../../../deepseek-harness/packages/core/session/src/repair.ts#L209)）算出合成收尾。写路径（resume）把这些 closer 当普通批 append 进去；只读路径（session-query / cold read）只在内存里补，**绝不写回**。

**代码锚点。** 写路径：`openWrite` @ [packages/session/session-data-persisted/src/index.ts:54-75](../../../deepseek-harness/packages/session/session-data-persisted/src/index.ts#L54-L75)（`handle.read` → `interruptedTurnClosers` → `handle.append(closers)`）；只读路径：`openRead` @ .../index.ts:77-101（注释"Closers stay in memory: a reader must not write to the stored log"）与 `readColdSessionLog` @ [packages/session-query/session-query/src/cold-read.ts:34](../../../deepseek-harness/packages/session-query/session-query/src/cold-read.ts#L34)。

**为什么。** 一个 turn 可能极大（很多 step、很长工具输出），而这些事件在崩溃前**已经持久化**了；截断它们等于丢用户数据。所以"物理上截到最后一条完整记录，语义上补收尾"。`docs/subsystems/persistence.md:108` 的 `Crash recovery preserves an interrupted turn` 一节是这段设计的权威说明，代码侧的 `TurnEndReasonMap.interrupted` JSDoc 也写明"the loop never emits this marker live"（`interrupted` @ [packages/core/session/src/types.ts:214](../../../deepseek-harness/packages/core/session/src/types.ts#L214)）。

**常见误解。**
- 误解：崩溃后会 `drop` 未完成的 turn。事实：只会补 `turn/end {kind:'interrupted'}`。
- 误解：只读打开也会修日志。事实：只读路径明确只读，`persistedEventCount` 把"存储的事件"与"内存补的 closer"分开（`ReadonlyPersistedSessionData` @ [packages/session/session-data-persisted/src/data.ts:26](../../../deepseek-harness/packages/session/session-data-persisted/src/data.ts#L26)）。
- 误解：`turn/end {kind:'forked'}` 也会被 loop 发出。事实：只有 fork seed 带（`TurnEndReasonMap.forked` @ [packages/core/session/src/types.ts:216-221](../../../deepseek-harness/packages/core/session/src/types.ts#L216-L221)）。

### 3.13 落盘：JSONL 句柄的写入与 flush 契约

**做什么。** 持久化是插件，`SessionStore` 自己**不落盘**（`SessionStore` 类注释 @ [packages/core/session-store/src/index.ts:586-592](../../../deepseek-harness/packages/core/session-store/src/index.ts#L586-L592)："Persistence is intentionally not implemented here"）。JSONL 后端把 `session/event` 路由到该 session 当前写句柄的缓冲，200ms 窗口到期后一次 `append`；`session/flush` 取消等待并 drain 到静默。

**代码锚点。**
- 路由安装：`install` @ [packages/session/session-persistence-jsonl/src/storage.ts:548](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L548)；三个订阅 `session/event` @ .../storage.ts:562、`session/flush` @ ...:567、`session/disposed` @ ...:575。
- 缓冲与窗口：`enqueueLive` @ .../storage.ts:278；`LIVE_WRITE_BATCH_MAX_DELAY_MS` @ .../storage.ts:37（=200）；`drainLive` @ ...:292。
- 写体：`persistContiguous` @ .../storage.ts:323（`assertContiguous` → 修复尾 → `persistBatch`）。
- 后端写：`persistBatch` @ [packages/session/session-persistence-jsonl/src/index.ts:1016](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1016)（未物化走 `materialize` @ .../index.ts:1401，已物化走 `appendLines` @ .../index.ts:1549）；`appendLines` 失败会 `rollbackAppend` 把文件截回原大小（注释解释：不截回会产生重复 seq）。
- 服务级屏障：`flushAll` @ .../storage.ts:521。
- 存储契约：`SessionHandle` @ [packages/session/session-persistence/src/handle.ts:59](../../../deepseek-harness/packages/session/session-persistence/src/handle.ts#L59)；`append` @ .../handle.ts:97（"Persistence is best-effort"）；`flush` @ .../handle.ts:109（"the one operation that promises storage"）；`read` @ .../handle.ts:83（"never backtracks"）。

**为什么 append 与 flush 分开。** 因为"已接受"与"已持久"是两个不同强度的承诺：`append` 只承诺"有序、可被本进程读、未被改写"，`flush` 才承诺"过 crash"。这让热路径零 I/O（`append` @ [packages/core/session/src/session.ts:131-137](../../../deepseek-harness/packages/core/session/src/session.ts#L131-L137)），同时给上层一个显式检查点。谁来卡这个检查点由 `session-checkpoint-policy` 决定：`apply` @ [packages/session/session-checkpoint-policy/src/index.ts:63](../../../deepseek-harness/packages/session/session-checkpoint-policy/src/index.ts#L63) 在 `llm/stream`、`tools/execute`、`agent/pre-step` 三处 `ctx.sessions.flush(...)`，即"模型请求前、工具副作用前、下一步前"必须已持久——这也是"模型可见 ⟺ 已记录"的**时间维度**补充：不只是"日志里有"，而是"在副作用发生前日志里就有"。

**常见误解。**
- 误解：`append` 返回就安全了。事实：只有 `flush` 解析后才"survives a crash"（`SessionHandle.flush` JSDoc 同上）。
- 误解：批量窗口会拖慢 UI。事实：窗口只约束"故意的批量等待"，不约束事件循环调度与后端延迟（`docs/subsystems/persistence.md:104`）。
- 误解：`session/disposed` 会丢缓冲。事实：`close()` 会反复 drain 直到缓冲空、并在持锁状态下完成（`close` @ .../storage.ts:227-263）。

### 3.14 存储契约与格式迁移链

**做什么。** 所有后端共享一套"同输入同拒绝"的校验，位于 `storage-contract.ts`：版本闸门（`assertVersion` @ [packages/session/session-persistence/src/storage-contract.ts:46](../../../deepseek-harness/packages/session/session-persistence/src/storage-contract.ts#L46)）、事件词表闸门（`validateStoredEvents` @ .../storage-contract.ts:69：未知类型且无 `ignorable: true` 就拒；并特判 `request/header.reason === 'fallback'`）、append 批快照（`materializeAppendBatch`）、连续性（`assertContiguous` @ .../storage-contract.ts:145）。

**迁移链是"相邻、唯一、完整"的。** `createSessionFormatChain`（@ [packages/session/session-format/src/chain.ts:41](../../../deepseek-harness/packages/session/session-format/src/chain.ts#L41)）在构造时强制：每条迁移必须 `to === from + 1`（`defineSessionFormatMigration` @ .../chain.ts:30-31）、每个 `from` 只能有一条、从 0 到 current 必须**无缺口**（@ .../chain.ts:64-75）。运行期 `plan` 对"比当前更新"的源抛拒绝（@ .../chain.ts:79-87）。四段边在装配点显式列出：`sessionFormatV0ToV1` @ [packages/session/session-format-v0-to-v1/src/migration.ts:27](../../../deepseek-harness/packages/session/session-format-v0-to-v1/src/migration.ts#L27)、`sessionFormatV1ToV2` @ [packages/session/session-format-v1-to-v2/src/migration.ts:43](../../../deepseek-harness/packages/session/session-format-v1-to-v2/src/migration.ts#L43)、`sessionFormatV2ToV3` @ [packages/session/session-format-v2-to-v3/src/migration.ts:12](../../../deepseek-harness/packages/session/session-format-v2-to-v3/src/migration.ts#L12)、`sessionFormatV3ToV4` @ [packages/session/session-format-v3-to-v4/src/migration.ts:15](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/migration.ts#L15)；目录 `sessionFormatCatalog` 在 `session-format-catalog/src/generated.ts` 生成（@ [packages/session/session-format-catalog/src/generated.ts:48](../../../deepseek-harness/packages/session/session-format-catalog/src/generated.ts#L48)，`currentVersion: 4` 与 codec 列表 @ .../generated.ts:17-31）。

**迁移是流式、有状态的，不是整文件函数。** `SessionFormatMigration` 每个边有 `migrateHeader` + `createStage` + `validateTargetHeader`（`SessionFormatMigration` @ [packages/session/session-format/src/types.ts:45](../../../deepseek-harness/packages/session/session-format/src/types.ts#L45)），`createStream` 逐段串起来（@ .../chain.ts:89）。理由见 Agent Note：整文件迁移把 116MB Session 撑爆 16GB 进程，v0/v1 的 packed chunks 展开成约 914 万逻辑事件（`released-session-format-migrations`（标题）@ .agents/notes/implemented/architecture/2026-08-31-released-session-format-migrations.md:1-20）。因此改为同步 Stage + `emitEvent`/`emitRun` 的 push 协议。

**为什么 `SESSION_FORMAT_VERSION` 只在"现有判别符防不住误读"时才升。** 常量 JSDoc 写得很明确：结构差异本身不足以升版；只有"旧读者会不安全地解释"才升；同版本读者必须保留历史表示（@ [packages/core/session/src/types.ts:70-91](../../../deepseek-harness/packages/core/session/src/types.ts#L70-L91)）。发布状态由 `docs/session-format-status.md` 记录（`latestReleasedVersion: 4`，`SESSION_FORMAT_VERSION` 是唯一权威 @ docs/session-format-status.md:20）。

**常见误解。**
- 误解：迁移会"降级"。事实：链只向 current 单向走；比 current 新的直接拒。
- 误解：同版本就不校验。事实：同版本仍有 `assertV4RowAdmission`（@ [packages/session/session-format-v3-to-v4/src/codec.ts:77](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/codec.ts#L77)）与 `assertReleasedV4Relationships`（@ .../validation.ts:110）在每次扫描时执行。
- 误解：未知事件一律丢。事实：带 `ignorable: true` 才可跳；v0/v1/v2 迁移即使带 `ignorable` 也拒未知类型（`docs/subsystems/persistence.md:196`）。`ignorable` 的默认语义是"必需"，忘记标记会**过度拒绝**而不是静默丢（`ignorable` @ [packages/core/session/src/types.ts:498-508](../../../deepseek-harness/packages/core/session/src/types.ts#L498-L508)）。

### 3.15 SQLite 后端与代际选择的差异

**做什么。** `SqliteSessionPersistence`（@ [packages/session/session-persistence-sqlite/src/persistence.ts:47](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/persistence.ts#L47)）实现同一个 `SessionPersistence` 抽象（`SessionPersistence` @ [packages/session/session-persistence/src/index.ts:160](../../../deepseek-harness/packages/session/session-persistence/src/index.ts#L160)），把事件写成 SQLite 行（`eventRow` 有 codec 列：JSON / ZSTD / 冷归档），并带"派生表"供 SQL 检索。历史 JSONL 在首次打开时导入，**源文件保持原样**（README：`Choose this provider explicitly: shipped profiles continue to use JSONL.` @ packages/session/session-persistence-sqlite/README.md:9-11）。

**关键差别。**
| 维度 | JSONL | SQLite |
|---|---|---|
| "代"的载体 | 文件名里的 `vN` | 库结构 `SCHEMA_VERSION = 3`（@ .../schema.ts:8） |
| 选代方式 | 目录里数值最大者（`latestGeneration`） | 单库 + `application_id` 校验 |
| 版本拒绝 | 文件名 + header 双重 | header 解析处（@ .../sqlite.ts:265） |
| 旧格式 | 相邻迁移链现场升级并发布新代文件 | `LegacySessionMigration` 导入 JSONL |
| 写入缓冲 | `LIVE_WRITE_BATCH_MAX_DELAY_MS` 自建缓冲 | 共享 `LiveWriteBuffer`（@ .../buffer.ts:15） |
| 路由 | `install` @ [storage.ts:548](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L548) | `session/event` @ .../sqlite.ts:1425 |

**为什么两套都要有。** JSONL 是**默认**且是"一 Session 一文件"的可移植格式（`root: !!js dshHomePath('sessions')` @ [packages/bundle/base/cordis.patch.yml:142-145](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L142-L145)）；SQLite 是**显式选择**的、可 SQL 查询与可并发的形态（README 同上）。两者共享同一个 seam，所以上层（`session-data-persisted`、`session-query`）不需要知道后端。

**常见误解。**
- 误解：装了 SQLite 就自动双写。事实：要显式禁用 JSONL 并插入 SQLite（README 的 `disabled: true` 配置示例）。
- 误解：SQLite 的 schema 版本与 `SESSION_FORMAT_VERSION` 是一回事。事实：前者是库结构（3），后者是日志格式（4），且 SQLite 的 codec 里显式断言 `SQLITE_SESSION_FORMAT_VERSION = 4 satisfies typeof SESSION_FORMAT_VERSION`（@ [packages/session/session-persistence-sqlite/src/codec.ts:10](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/codec.ts#L10)）。

### 3.16 标题、统计、导出、检索（都建在日志/投影之上）

- **标题**：`session/title` 是 log-only 事件（声明 `session/title` @ [packages/session/session-title/src/index.ts:78](../../../deepseek-harness/packages/session/session-title/src/index.ts#L78)，payload `SessionTitleEventData` @ [packages/session/session-title/src/types.ts:41](../../../deepseek-harness/packages/session/session-title/src/types.ts#L41)），latest-wins；客户端读的是 `title` 投影键（`title` @ [packages/session/session-title/src/types.ts:86](../../../deepseek-harness/packages/session/session-title/src/types.ts#L86)），注册在 `titleProjectionDefinition` @ [packages/session/session-title/src/index.ts:369](../../../deepseek-harness/packages/session/session-title/src/index.ts#L369)。四种写入点（fallback / provider / user rename / 失败回退）都走 `session.append('session/title', …)`（如 @ .../index.ts:420）。"用户改名即钉住"的语义写在 `SessionTitleSource` 的 `user` 分支（@ .../types.ts:35-38）。
- **统计**：`sessionStatsProjectionDefinition`（@ [packages/session/session-stats/src/projection.ts:107](../../../deepseek-harness/packages/session/session-stats/src/projection.ts#L107)）注册为 `sessionStats` 键（`sessionStats` @ [packages/session/session-stats/src/types.ts:50](../../../deepseek-harness/packages/session/session-stats/src/types.ts#L50)），并用 `SessionProjectionSummaryExcluded` 排除出列表摘要（理由：列表行不渲染这些数字）。它的单位选择有明确论证：数 `step/end` 而不是 `assistant/message`，因为 loop 在 `finally` 里对每个进入的 step 恰好写一条，能覆盖 completed/failed/cancelled/max-tokens（@ [packages/session/session-stats/src/projection.ts:6-11](../../../deepseek-harness/packages/session/session-stats/src/projection.ts#L6-L11)）。
- **导出**：`formatSessionMarkdown`（@ [packages/session-query/session-log-export/src/markdown.ts:65](../../../deepseek-harness/packages/session-query/session-log-export/src/markdown.ts#L65)）把事件渲染成 Markdown，标题取最后一个 `session/title`；导出走 `session-query` 的 detached 观察，不写日志（@ [packages/session-query/session-log-export/src/index.ts:40](../../../deepseek-harness/packages/session-query/session-log-export/src/index.ts#L40) 的 re-export 与同文件路由）。
- **检索**：`SessionQueryEngine`（@ [packages/session-query/session-query/src/index.ts:102](../../../deepseek-harness/packages/session-query/session-query/src/index.ts#L102)）是"live-preferred"的服务，`static inject = ['sessions','sessionProjections']`，自己注册 `sessionListMetadataDefinition`（@ [packages/session-query/session-query/src/list-metadata.ts:28](../../../deepseek-harness/packages/session-query/session-query/src/list-metadata.ts#L28)）。冷读走 `readColdSessionLog`（@ [packages/session-query/session-query/src/cold-read.ts:34](../../../deepseek-harness/packages/session-query/session-query/src/cold-read.ts#L34)），即"用读句柄读完整日志 + 内存补 closer + 关闭句柄"。全文检索后端是独立的 `SESSION_QUERY_SQLITE_SCHEMA_VERSION = 8`（@ [packages/session-query/session-query-sqlite/src/schema.ts:8](../../../deepseek-harness/packages/session-query/session-query-sqlite/src/schema.ts#L8)），与 Session 格式版本无关。

**常见误解。** 误解：标题/统计是"存在 Session 表里的字段"。事实：标题是日志事件，统计是投影；两者都可由日志重建。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Session` | [`packages/core/session/src/session.ts:31`](../../../deepseek-harness/packages/core/session/src/session.ts#L31) | Session 接口（入口） |
| 2 | `append` | [`packages/core/session/src/session.ts:131`](../../../deepseek-harness/packages/core/session/src/session.ts#L131) | 批量 append 重载 |
| 3 | `append` | [`packages/core/session/src/session.ts:175`](../../../deepseek-harness/packages/core/session/src/session.ts#L175) | 单事件 append 重载（surface 事件强制 opts） |
| 4 | `deriveMessages` | [`packages/core/session/src/session.ts:223`](../../../deepseek-harness/packages/core/session/src/session.ts#L223) | 模型历史由 surface 派生 |
| 5 | `deriveEventMessage` | [`packages/core/session/src/session.ts:231`](../../../deepseek-harness/packages/core/session/src/session.ts#L231) | 单节点投影 |
| 6 | `seq` | [`packages/core/session/src/session.ts:117`](../../../deepseek-harness/packages/core/session/src/session.ts#L117) | `seq = log.length` 连续性契约 |
| 7 | `inheritedEventCount` | [`packages/core/session/src/session.ts:44`](../../../deepseek-harness/packages/core/session/src/session.ts#L44) | fork 继承前缀长度 |
| 8 | `firstLiveSeq` | [`packages/core/session/src/session.ts:62`](../../../deepseek-harness/packages/core/session/src/session.ts#L62) | 构造期种子长度（不持久化） |
| 9 | `firstLifecycleSeq` | [`packages/core/session/src/session.ts:69`](../../../deepseek-harness/packages/core/session/src/session.ts#L69) | 本对象生命周期起点 |
| 10 | `readEvents` | [`packages/core/session/src/session.ts:99`](../../../deepseek-harness/packages/core/session/src/session.ts#L99) | 异步区间快照 |
| 11 | `SessionStore` | [`packages/core/session/src/store.ts:16`](../../../deepseek-harness/packages/core/session/src/store.ts#L16) | `ctx.sessions` 接口 |
| 12 | `registerMessageProjection` | [`packages/core/session/src/store.ts:27`](../../../deepseek-harness/packages/core/session/src/store.ts#L27) | 消息投影注册缝 |
| 13 | `flush` | [`packages/core/session/src/store.ts:75`](../../../deepseek-harness/packages/core/session/src/store.ts#L75) | 唯一 flush 入口 |
| 14 | `SESSION_FORMAT_VERSION` | [`packages/core/session/src/types.ts:92`](../../../deepseek-harness/packages/core/session/src/types.ts#L92) | 当前日志格式版本 = 4 |
| 15 | `SessionHeader` | [`packages/core/session/src/types.ts:97`](../../../deepseek-harness/packages/core/session/src/types.ts#L97) | 日志外的存储元数据 |
| 16 | `SessionEventMap` | [`packages/core/session/src/types.ts:274`](../../../deepseek-harness/packages/core/session/src/types.ts#L274) | durable 事件词表 |
| 17 | `turn/start` | [`packages/core/session/src/types.ts:281`](../../../deepseek-harness/packages/core/session/src/types.ts#L281) | durable、log-only |
| 18 | `step/start` | [`packages/core/session/src/types.ts:292`](../../../deepseek-harness/packages/core/session/src/types.ts#L292) | durable、log-only |
| 19 | `assistant/message` | [`packages/core/session/src/types.ts:333`](../../../deepseek-harness/packages/core/session/src/types.ts#L333) | 唯一带 message 的 assistant 结算 |
| 20 | `assistant/attempt` | [`packages/core/session/src/types.ts:347`](../../../deepseek-harness/packages/core/session/src/types.ts#L347) | 无 surface 的失败/取消结算 |
| 21 | `tool/call` | [`packages/core/session/src/types.ts:353`](../../../deepseek-harness/packages/core/session/src/types.ts#L353) | 日志-only 的工具请求 |
| 22 | `tool/result` | [`packages/core/session/src/types.ts:367`](../../../deepseek-harness/packages/core/session/src/types.ts#L367) | 既是 tool/\* 又上 surface |
| 23 | `request/header` | [`packages/core/session/src/types.ts:382`](../../../deepseek-harness/packages/core/session/src/types.ts#L382) | 每次请求的完整 header 快照 |
| 24 | `session/end-seed` | [`packages/core/session/src/types.ts:419`](../../../deepseek-harness/packages/core/session/src/types.ts#L419) | seed/live 生命周期边界 |
| 25 | `SurfaceEventType` | [`packages/core/session/src/types.ts:431`](../../../deepseek-harness/packages/core/session/src/types.ts#L431) | 5 种产生消息的事件 |
| 26 | `SurfaceOp` | [`packages/core/session/src/types.ts:454`](../../../deepseek-harness/packages/core/session/src/types.ts#L454) | append / replace 两种进面方式 |
| 27 | `SurfaceIntent` | [`packages/core/session/src/types.ts:462`](../../../deepseek-harness/packages/core/session/src/types.ts#L462) | append 的 opts 形状 |
| 28 | `SessionEvent` | [`packages/core/session/src/types.ts:490`](../../../deepseek-harness/packages/core/session/src/types.ts#L490) | 日志条目的判别联合 |
| 29 | `ignorable` | [`packages/core/session/src/types.ts:508`](../../../deepseek-harness/packages/core/session/src/types.ts#L508) | 未知事件可否安全跳过 |
| 30 | `SessionMessageProjection` | [`packages/core/session/src/surface.ts:35`](../../../deepseek-harness/packages/core/session/src/surface.ts#L35) | 纯消息内容解释器 |
| 31 | `deriveEventMessage` | [`packages/core/session/src/surface.ts:120`](../../../deepseek-harness/packages/core/session/src/surface.ts#L120) | 事件 → Message 的唯一规则 |
| 32 | `SessionSurface` | [`packages/core/session/src/surface.ts:252`](../../../deepseek-harness/packages/core/session/src/surface.ts#L252) | 有序 surface 视图 |
| 33 | `isAppendSurfaceEvent` | [`packages/core/session/src/surface.ts:89`](../../../deepseek-harness/packages/core/session/src/surface.ts#L89) | 人类转录的材料来源 |
| 34 | `validateSessionEventData` | [`packages/core/session/src/surface.ts:166`](../../../deepseek-harness/packages/core/session/src/surface.ts#L166) | 事件本地语义校验 |
| 35 | `validateSurfaceMetadata` | [`packages/core/session/src/surface.ts:361`](../../../deepseek-harness/packages/core/session/src/surface.ts#L361) | marker 合法性 + 位置校验 |
| 36 | `assertSourceEventReferences` | [`packages/core/session/src/surface.ts:317`](../../../deepseek-harness/packages/core/session/src/surface.ts#L317) | 引用必须更早、不重复、全覆盖 |
| 37 | `buildForkSeed` | [`packages/core/session/src/fork.ts:21`](../../../deepseek-harness/packages/core/session/src/fork.ts#L21) | 父前缀 + 标记 + 收尾 |
| 38 | `openTurnClosers` | [`packages/core/session/src/repair.ts:53`](../../../deepseek-harness/packages/core/session/src/repair.ts#L53) | 按 cause 生成合成收尾 |
| 39 | `ToolCallRecovery` | [`packages/core/session/src/repair.ts:105`](../../../deepseek-harness/packages/core/session/src/repair.ts#L105) | 未答复工具调用的跟踪 |
| 40 | `interruptedTurnClosers` | [`packages/core/session/src/repair.ts:209`](../../../deepseek-harness/packages/core/session/src/repair.ts#L209) | 崩溃恢复入口 |
| 41 | `checkSessionLog` | [`packages/core/session/src/validation.ts:496`](../../../deepseek-harness/packages/core/session/src/validation.ts#L496) | header/seq/inherited cut 校验 |
| 42 | `needsInheritedSeedMarker` | [`packages/core/session/src/validation.ts:464`](../../../deepseek-harness/packages/core/session/src/validation.ts#L464) | 是否需要补继承标记 |
| 43 | `validateInheritedCut` | [`packages/core/session/src/validation.ts:423`](../../../deepseek-harness/packages/core/session/src/validation.ts#L423) | cut 与 header 一致性 |
| 44 | `KNOWN_SESSION_EVENT_TYPES` | [`packages/core/session/src/known-event-types.ts:22`](../../../deepseek-harness/packages/core/session/src/known-event-types.ts#L22) | 本构建认识的事件词表（生成） |
| 45 | `MESSAGE_PROJECTION_EVENT_TYPES` | [`packages/core/session/src/known-event-types.ts:91`](../../../deepseek-harness/packages/core/session/src/known-event-types.ts#L91) | 必须解释器的类型集合 |
| 46 | `encodeSeqRanges` | [`packages/core/session/src/seq-ranges.ts:18`](../../../deepseek-harness/packages/core/session/src/seq-ranges.ts#L18) | `sourceEventSeqs` 无损区间编码 |
| 47 | `Session` | [`packages/core/session-store/src/index.ts:208`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L208) | Session 实现类 |
| 48 | `fromData` | [`packages/core/session-store/src/index.ts:247`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L247) | 唯一的构造入口 |
| 49 | `append` | [`packages/core/session-store/src/index.ts:354`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L354) | append 实现 |
| 50 | `#appendEvents` | [`packages/core/session-store/src/index.ts:382`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L382) | 批量原子提交 |
| 51 | `snapshotAppend` | [`packages/core/session-store/src/index.ts:176`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L176) | JSON 无损快照（一次遍历） |
| 52 | `createAppendEvent` | [`packages/core/session-store/src/index.ts:195`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L195) | 赋 seq/time 并校验 |
| 53 | `publicationEntry` | [`packages/core/session-store/src/index.ts:455`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L455) | 写权限与重入闸门 |
| 54 | `commit` | [`packages/core/session-store/src/index.ts:475`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L475) | 单事件提交 + 广播 |
| 55 | `deriveMessages` | [`packages/core/session-store/src/index.ts:558`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L558) | 按 contentGeneration 缓存的历史 |
| 56 | `SessionStore` | [`packages/core/session-store/src/index.ts:593`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L593) | `ctx.sessions` 实现 |
| 57 | `registerMessageProjection` | [`packages/core/session-store/src/index.ts:601`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L601) | 同 type 唯一注册 |
| 58 | `prepare` | [`packages/core/session-store/src/index.ts:634`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L634) | 构造但未入册 |
| 59 | `enter` | [`packages/core/session-store/src/index.ts:642`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L642) | 入册 + 装钩子，仍只读 |
| 60 | `announce` | [`packages/core/session-store/src/index.ts:689`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L689) | 派发 created，成功才可写 |
| 61 | `flush` | [`packages/core/session-store/src/index.ts:735`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L735) | 并行 `session/flush` 并汇总失败 |
| 62 | `SurfaceManager` | [`packages/core/session-store/src/surface.ts:296`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L296) | 增量 surface 执行器 |
| 63 | `validateNext` | [`packages/core/session-store/src/surface.ts:321`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L321) | 提交前验证候选 |
| 64 | `prepareBatch` | [`packages/core/session-store/src/surface.ts:337`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L337) | 批量隔离试跑 |
| 65 | `planSurfaceEvent` | [`packages/core/session-store/src/surface.ts:185`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L185) | 单事件的 surface 计划 |
| 66 | `applySurfacePlan` | [`packages/core/session-store/src/surface.ts:247`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L247) | 提交计划、递增 generation |
| 67 | `_assertProjections` | [`packages/core/session-store/src/surface.ts:433`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L433) | 解释器被卸载即失效 |
| 68 | `foldSurface` | [`packages/core/session-store/src/surface.ts:278`](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L278) | 全量等价 fold |
| 69 | `replaySurfaceEvents` | [`packages/core/session-store/src/validation.ts:36`](../../../deepseek-harness/packages/core/session-store/src/validation.ts#L36) | 构造期 surface 重放 |
| 70 | `validateSessionLog` | [`packages/core/session-store/src/validation.ts:65`](../../../deepseek-harness/packages/core/session-store/src/validation.ts#L65) | 不构造 Session 的完整校验 |
| 71 | `SessionProjectionRegistry` | [`packages/session/session-projection/src/index.ts:291`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L291) | `ctx.sessionProjections` |
| 72 | `ProjectionDefinition` | [`packages/session/session-projection/src/index.ts:84`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L84) | 每域一个纯 fold unit |
| 73 | `ProjectionHandle` | [`packages/session/session-projection/src/index.ts:52`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L52) | 保留的同步读取器 |
| 74 | `drive` | [`packages/session/session-projection/src/index.ts:910`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L910) | 每事件穿全部 unit |
| 75 | `snapshot` | [`packages/session/session-projection/src/index.ts:520`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L520) | 同步一致切面 |
| 76 | `checkpoint` | [`packages/session/session-projection/src/index.ts:627`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L627) | 持久化行（结构化克隆） |
| 77 | `restoreFloor` | [`packages/session/session-projection/src/index.ts:660`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L660) | 尾读锚点（水位 - 1） |
| 78 | `restore` | [`packages/session/session-projection/src/index.ts:734`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L734) | 按行快进 + 丢弃失效行 |
| 79 | `hydrate` | [`packages/session/session-projection/src/index.ts:793`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L793) | 把恢复结果装到 Session |
| 80 | `ProjectionCheckpointRow` | [`packages/session/session-projection/src/index.ts:202`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L202) | `(ver, seq, val)` 行 |
| 81 | `SessionProjectionMap` | [`packages/session/session-projection/src/types.ts:42`](../../../deepseek-harness/packages/session/session-projection/src/types.ts#L42) | 纯类型客户端值表 |
| 82 | `SessionProjectionCache` | [`packages/session/session-projection-cache/src/index.ts:106`](../../../deepseek-harness/packages/session/session-projection-cache/src/index.ts#L106) | 持久化缓存服务 |
| 83 | `JsonlSessionPersistence` | [`packages/session/session-persistence-jsonl/src/index.ts:347`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347) | JSONL 后端（出口） |
| 84 | `create` | [`packages/session/session-persistence-jsonl/src/index.ts:462`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L462) | fork 子日志整体写入 |
| 85 | `open` | [`packages/session/session-persistence-jsonl/src/index.ts:501`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L501) | 读写 open 的分叉点 |
| 86 | `requireStoredLog` | [`packages/session/session-persistence-jsonl/src/index.ts:672`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L672) | 选代 + 迁移准备 + 未来版本拒绝 |
| 87 | `publishStoredMigration` | [`packages/session/session-persistence-jsonl/src/index.ts:852`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L852) | 只有写 open 才发布新代 |
| 88 | `persistBatch` | [`packages/session/session-persistence-jsonl/src/index.ts:1016`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1016) | 物化或追加 |
| 89 | `persistHeader` | [`packages/session/session-persistence-jsonl/src/index.ts:1037`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1037) | 空会话物化 |
| 90 | `truncateTornTail` | [`packages/session/session-persistence-jsonl/src/index.ts:1049`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1049) | 丢弃撕裂物理尾 |
| 91 | `appendLines` | [`packages/session/session-persistence-jsonl/src/index.ts:1549`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1549) | 追加 + fsync + 失败回滚 |
| 92 | `repair` | [`packages/session/session-persistence-jsonl/src/index.ts:1590`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1590) | 截断并 fsync |
| 93 | `resolveGenerationInDirectory` | [`packages/session/session-persistence-jsonl/src/index.ts:1672`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1672) | 取数值最高代 |
| 94 | `latestGeneration` | [`packages/session/session-persistence-jsonl/src/index.ts:256`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L256) | 规范文件名比较 |
| 95 | `readGenerationHeader` | [`packages/session/session-persistence-jsonl/src/index.ts:1309`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1309) | 只读 header 的拒绝路径 |
| 96 | `readZstdPrefix` | [`packages/session/session-persistence-jsonl/src/index.ts:1099`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1099) | 撕裂帧恢复 |
| 97 | `DEFAULT_COMPRESSION` | [`packages/session/session-persistence-jsonl/src/index.ts:82`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L82) | 默认 zstd |
| 98 | `materialize` | [`packages/session/session-persistence-jsonl/src/index.ts:1401`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L1401) | 首次原子写 |
| 99 | `JsonlSessionHandle` | [`packages/session/session-persistence-jsonl/src/storage.ts:86`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L86) | 每 Session 一个写句柄 |
| 100 | `enqueueLive` | [`packages/session/session-persistence-jsonl/src/storage.ts:278`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L278) | 缓冲 live 事件 |
| 101 | `drainLive` | [`packages/session/session-persistence-jsonl/src/storage.ts:292`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L292) | 单飞 drain |
| 102 | `persistContiguous` | [`packages/session/session-persistence-jsonl/src/storage.ts:323`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L323) | 连续性 + 修复 + 写入 |
| 103 | `install` | [`packages/session/session-persistence-jsonl/src/storage.ts:548`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L548) | 装 event/flush/disposed 路由 |
| 104 | `LIVE_WRITE_BATCH_MAX_DELAY_MS` | [`packages/session/session-persistence-jsonl/src/storage.ts:37`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/storage.ts#L37) | 200ms 批量窗口 |
| 105 | `generationLogFilename` | [`packages/session/session-persistence-jsonl/src/format.ts:59`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L59) | `session.vN.jsonl` 命名 |
| 106 | `logPath` | [`packages/session/session-persistence-jsonl/src/format.ts:300`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L300) | 当前代路径 |
| 107 | `toHeaderLine` | [`packages/session/session-persistence-jsonl/src/format.ts:120`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L120) | header 行与 inherited cut |
| 108 | `SessionLogScanner` | [`packages/session/session-persistence-jsonl/src/format.ts:388`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L388) | 逐行扫描 + 恢复策略 |
| 109 | `scanLog` | [`packages/session/session-persistence-jsonl/src/format.ts:534`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/format.ts#L534) | 完整/撕裂缓冲解析 |
| 110 | `publishCurrentExclusive` | [`packages/session/session-persistence-jsonl/src/generation.ts:816`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L816) | `link(2)` 原子占位 |
| 111 | `publishPreparedMigration` | [`packages/session/session-persistence-jsonl/src/generation.ts:883`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L883) | 校验 + 发布整代 |
| 112 | `prepareMigration` | [`packages/session/session-persistence-jsonl/src/generation.ts:945`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L945) | 历史代 → 当前代（流式） |
| 113 | `SessionWriteLease` | [`packages/session/session-persistence-jsonl/src/lease.ts:58`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/lease.ts#L58) | 跨进程写租约 |
| 114 | `SessionPersistence` | [`packages/session/session-persistence/src/index.ts:160`](../../../deepseek-harness/packages/session/session-persistence/src/index.ts#L160) | 后端抽象缝 |
| 115 | `SessionHandle` | [`packages/session/session-persistence/src/handle.ts:59`](../../../deepseek-harness/packages/session/session-persistence/src/handle.ts#L59) | 句柄契约 |
| 116 | `append` | [`packages/session/session-persistence/src/handle.ts:97`](../../../deepseek-harness/packages/session/session-persistence/src/handle.ts#L97) | best-effort 追加 |
| 117 | `flush` | [`packages/session/session-persistence/src/handle.ts:109`](../../../deepseek-harness/packages/session/session-persistence/src/handle.ts#L109) | 唯一的持久承诺 |
| 118 | `assertVersion` | [`packages/session/session-persistence/src/storage-contract.ts:46`](../../../deepseek-harness/packages/session/session-persistence/src/storage-contract.ts#L46) | 版本闸门 |
| 119 | `validateStoredEvents` | [`packages/session/session-persistence/src/storage-contract.ts:69`](../../../deepseek-harness/packages/session/session-persistence/src/storage-contract.ts#L69) | 未知事件 fail-closed |
| 120 | `assertContiguous` | [`packages/session/session-persistence/src/storage-contract.ts:145`](../../../deepseek-harness/packages/session/session-persistence/src/storage-contract.ts#L145) | append 批连续性 |
| 121 | `sessionFormatVersionRefusal` | [`packages/session/session-persistence/src/errors.ts:133`](../../../deepseek-harness/packages/session/session-persistence/src/errors.ts#L133) | 方向性拒绝文案 |
| 122 | `SessionFormatUnsupportedError` | [`packages/session/session-persistence/src/errors.ts:111`](../../../deepseek-harness/packages/session/session-persistence/src/errors.ts#L111) | "没坏但读不了" |
| 123 | `createSessionFormatChain` | [`packages/session/session-format/src/chain.ts:41`](../../../deepseek-harness/packages/session/session-format/src/chain.ts#L41) | 唯一完整相邻链 |
| 124 | `plan` | [`packages/session/session-format/src/chain.ts:79`](../../../deepseek-harness/packages/session/session-format/src/chain.ts#L79) | 未来版本即拒 |
| 125 | `SessionFormatMigration` | [`packages/session/session-format/src/types.ts:45`](../../../deepseek-harness/packages/session/session-format/src/types.ts#L45) | 单边迁移声明 |
| 126 | `SessionFormatCatalog` | [`packages/session/session-format/src/types.ts:210`](../../../deepseek-harness/packages/session/session-format/src/types.ts#L210) | 由 header 分类的物理调度 |
| 127 | `sessionFormatLogFilename` | [`packages/session/session-format/src/filename.ts:14`](../../../deepseek-harness/packages/session/session-format/src/filename.ts#L14) | v0 无 `.vN` |
| 128 | `sessionFormatCatalog` | [`packages/session/session-format-catalog/src/generated.ts:48`](../../../deepseek-harness/packages/session/session-format-catalog/src/generated.ts#L48) | 生成的装配点 |
| 129 | `sessionFormatV0ToV1` | [`packages/session/session-format-v0-to-v1/src/migration.ts:27`](../../../deepseek-harness/packages/session/session-format-v0-to-v1/src/migration.ts#L27) | 迁移边 0→1 |
| 130 | `sessionFormatV1ToV2` | [`packages/session/session-format-v1-to-v2/src/migration.ts:43`](../../../deepseek-harness/packages/session/session-format-v1-to-v2/src/migration.ts#L43) | 迁移边 1→2 |
| 131 | `sessionFormatV2ToV3` | [`packages/session/session-format-v2-to-v3/src/migration.ts:12`](../../../deepseek-harness/packages/session/session-format-v2-to-v3/src/migration.ts#L12) | 迁移边 2→3 |
| 132 | `sessionFormatV3ToV4` | [`packages/session/session-format-v3-to-v4/src/migration.ts:15`](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/migration.ts#L15) | 迁移边 3→4 |
| 133 | `assertV4RowAdmission` | [`packages/session/session-format-v3-to-v4/src/codec.ts:77`](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/codec.ts#L77) | 当前代逐行准入 |
| 134 | `assertReleasedV4Relationships` | [`packages/session/session-format-v3-to-v4/src/validation.ts:110`](../../../deepseek-harness/packages/session/session-format-v3-to-v4/src/validation.ts#L110) | 当前代跨行关系 |
| 135 | `SqliteSessionPersistence` | [`packages/session/session-persistence-sqlite/src/persistence.ts:47`](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/persistence.ts#L47) | SQLite 后端 |
| 136 | `SCHEMA_VERSION` | [`packages/session/session-persistence-sqlite/src/schema.ts:8`](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/schema.ts#L8) | 库结构版本（=3） |
| 137 | `SQLITE_SESSION_FORMAT_VERSION` | [`packages/session/session-persistence-sqlite/src/codec.ts:10`](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/codec.ts#L10) | 与 SESSION_FORMAT_VERSION 对齐 |
| 138 | `parseHeader` | [`packages/session/session-persistence-sqlite/src/sqlite.ts:253`](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/sqlite.ts#L253) | SQLite 侧版本拒绝 |
| 139 | `LiveWriteBuffer` | [`packages/session/session-persistence-sqlite/src/buffer.ts:15`](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/buffer.ts#L15) | 后端共享写入缓冲 |
| 140 | `buildForkCreation` | [`packages/core/session-data/src/data.ts:197`](../../../deepseek-harness/packages/core/session-data/src/data.ts#L197) | 子 header + seed + parentSource |
| 141 | `appendInheritedSeedMarker` | [`packages/core/session-data/src/data-array.ts:176`](../../../deepseek-harness/packages/core/session-data/src/data-array.ts#L176) | 存储前补标记 |
| 142 | `SessionDataService` | [`packages/core/session-data/src/data.ts:248`](../../../deepseek-harness/packages/core/session-data/src/data.ts#L248) | `ctx.sessionData` 缝 |
| 143 | `ReadonlySessionData` | [`packages/core/session-data/src/data.ts:58`](../../../deepseek-harness/packages/core/session-data/src/data.ts#L58) | 读面（含 `readonlyView`） |
| 144 | `openWrite` | [`packages/session/session-data-persisted/src/index.ts:54`](../../../deepseek-harness/packages/session/session-data-persisted/src/index.ts#L54) | 写 open 路径 + 语义修复 |
| 145 | `openRead` | [`packages/session/session-data-persisted/src/index.ts:77`](../../../deepseek-harness/packages/session/session-data-persisted/src/index.ts#L77) | 读 open 路径（不写回） |
| 146 | `settle` | [`packages/core/agent-loop/src/assistant-stream.ts:79`](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L79) | attempt/message 的唯一分叉点 |
| 147 | `assistant/message` | [`packages/core/agent-loop/src/agent.ts:487`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L487) | 中断但有可见前缀 |
| 148 | `assistant/attempt` | [`packages/core/agent-loop/src/agent.ts:505`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L505) | 中断且无可见前缀 |
| 149 | `buildRequest` | [`packages/core/agent-loop/src/agent.ts:638`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638) | header 落日志 + 请求组装 |
| 150 | `deriveMessages` | [`packages/core/agent-loop/src/agent.ts:710`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L710) | 模型历史的唯一生产调用点 |
| 151 | `apply` | [`packages/session/session-checkpoint-policy/src/index.ts:63`](../../../deepseek-harness/packages/session/session-checkpoint-policy/src/index.ts#L63) | 请求/工具/步前的 durability 检查点 |
| 152 | `imageOffloadProjection` | [`packages/compaction/compaction-image-offload/src/projection.ts:40`](../../../deepseek-harness/packages/compaction/compaction-image-offload/src/projection.ts#L40) | 消息投影实例 |
| 153 | `registerMessageProjection` | [`packages/compaction/compaction-image-offload/src/index.ts:26`](../../../deepseek-harness/packages/compaction/compaction-image-offload/src/index.ts#L26) | 注册该实例 |
| 154 | `sessionStatsProjectionDefinition` | [`packages/session/session-stats/src/projection.ts:107`](../../../deepseek-harness/packages/session/session-stats/src/projection.ts#L107) | 统计投影 |
| 155 | `sessionStats` | [`packages/session/session-stats/src/types.ts:50`](../../../deepseek-harness/packages/session/session-stats/src/types.ts#L50) | 统计键（从摘要排除） |
| 156 | `session/title` | [`packages/session/session-title/src/index.ts:78`](../../../deepseek-harness/packages/session/session-title/src/index.ts#L78) | log-only 标题事件 |
| 157 | `SessionTitleEventData` | [`packages/session/session-title/src/types.ts:41`](../../../deepseek-harness/packages/session/session-title/src/types.ts#L41) | 标题 payload |
| 158 | `titleProjectionDefinition` | [`packages/session/session-title/src/index.ts:369`](../../../deepseek-harness/packages/session/session-title/src/index.ts#L369) | 标题投影注册 |
| 159 | `SessionQueryEngine` | [`packages/session-query/session-query/src/index.ts:102`](../../../deepseek-harness/packages/session-query/session-query/src/index.ts#L102) | 检索/浏览服务 |
| 160 | `sessionListMetadataDefinition` | [`packages/session-query/session-query/src/list-metadata.ts:28`](../../../deepseek-harness/packages/session-query/session-query/src/list-metadata.ts#L28) | 列表元数据投影 |
| 161 | `readColdSessionLog` | [`packages/session-query/session-query/src/cold-read.ts:34`](../../../deepseek-harness/packages/session-query/session-query/src/cold-read.ts#L34) | 只读冷读（内存补 closer） |
| 162 | `formatSessionMarkdown` | [`packages/session-query/session-log-export/src/markdown.ts:65`](../../../deepseek-harness/packages/session-query/session-log-export/src/markdown.ts#L65) | Markdown 导出 |
| 163 | `SESSION_QUERY_SQLITE_SCHEMA_VERSION` | [`packages/session-query/session-query-sqlite/src/schema.ts:8`](../../../deepseek-harness/packages/session-query/session-query-sqlite/src/schema.ts#L8) | 检索库版本（=8，与日志格式无关） |
| 164 | `SessionController` | [`packages/api/session-controller/src/index.ts:82`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82) | Host 侧把日志/投影投给客户端 |
| 165 | `agent/inbox/spliced` | [`packages/core/agent/src/types.ts:110`](../../../deepseek-harness/packages/core/agent/src/types.ts#L110) | 少数"进了日志的 agent/\*" |
| 166 | `model/selection` | [`packages/core/agent/src/types.ts:121`](../../../deepseek-harness/packages/core/agent/src/types.ts#L121) | log-only 模型选择 |
| 167 | `agent/status` | [`packages/core/agent/src/runtime-types.ts:310`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L310) | live 事件（不落盘）范例 |
| 168 | `agent/assistant-stream` | [`packages/core/agent/src/runtime-types.ts:400`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L400) | live 流式帧（终局才落盘） |
| 169 | `session/event` | [`packages/core/session/src/index.ts:75`](../../../deepseek-harness/packages/core/session/src/index.ts#L75) | 唯一提交后广播 |
| 170 | `session/flush` | [`packages/core/session/src/index.ts:83`](../../../deepseek-harness/packages/core/session/src/index.ts#L83) | 并行 durability 检查点 |
| 171 | `deriveMessages` | `docs/subsystems/session.md:801` | 官方派生历史说明 |
| 172 | `SESSION_FORMAT_VERSION` | `docs/session-format-status.md:20` | 版本权威与发布记录 |
| 173 | `sessionProjections` | `docs/subsystems/session-projection.md:233` | 投影缝官方说明 |
| 174 | `checkpoint` | `packages/session/session-projection/README.md:135` | drive/checkpoint 契约 |

## 5. 边界说明

- **本文只覆盖日志与持久化**。prompt 如何被组装（FLOW-07）、`session/*` 与 `agent/*` 如何经 RPC 到浏览器（FLOW-10）、UI 如何渲染（FLOW-11）都在范围外；本文提到 `SessionController` / `agent/*` 只为划清 durable/live 边界。
- **`Session` 不负责落盘**。`SessionStore` 的实现只做内存日志 + surface + 派生；持久化是订阅 `session/event`/`session/flush` 的插件（`SessionStore` 类注释 @ [packages/core/session-store/src/index.ts:586-592](../../../deepseek-harness/packages/core/session-store/src/index.ts#L586-L592)）。
- **`seq` 只能是"日志长度"**。任何"跳号/补号"都会破坏 `seq = log.length` 契约（`seq` @ [packages/core/session/src/session.ts:117](../../../deepseek-harness/packages/core/session/src/session.ts#L117)），`assertContiguous` 在存储层再兜一次。
- **日志不是人类转录**。要给人看的历史应该取 append-origin 事件（`isAppendSurfaceEvent` @ [packages/core/session/src/surface.ts:89](../../../deepseek-harness/packages/core/session/src/surface.ts#L89)），否则 compaction 的 replace 会"擦掉"用户已经看过的内容。
- **`session/event` 是同步 emit，不是 waterfall**。没有否决权，监听器失败只记录（`session/event` @ [packages/core/session/src/index.ts:62-75](../../../deepseek-harness/packages/core/session/src/index.ts#L62-L75)）。
- **投影 unit 必须同步且纯**。任何 I/O、await、Cordis 调用都违反 `ProjectionDefinition` 契约（@ [packages/session/session-projection/src/index.ts:76-82](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L76-L82)；亦见 `dsh-session-projection` @ .agents/skills/dsh-session-projection/SKILL.md:1-3）。
- **已提交代际永不改写**。发布新代是创建新文件；迁移不 move/overwrite/delete 已提交代（`immutable generation files` @ [packages/session/session-persistence-jsonl/src/generation.ts:5](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/generation.ts#L5)；AGENTS.md 的 released Session data 段落）。
- **同版本不等于免校验**。每次扫描仍跑 `assertV4RowAdmission` 与 `assertReleasedV4Relationships`。
- **本文所有结论均为静态阅读**。本树无 `node_modules`/构建产物，未执行任何代码路径。

## 6. 与其他流程的衔接

- **H-LOG-TO-PROMPT → FLOW-07**：模型历史不是 prompt 层自己拼的，而是由日志投影而来（`deriveMessages` @ [packages/core/agent-loop/src/agent.ts:710](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L710)），且 compaction 的摘要是一条带 `surfaceOp: {op:'replace', …}` 的 `user/message`（`session.append('user/message', checkpointMessage, …)` @ [packages/compaction/compaction-basic/src/region.ts:512](../../../deepseek-harness/packages/compaction/compaction-basic/src/region.ts#L512)）。FLOW-07 讲"system prompt 怎么组装"时，其**输入基线**（`requestHeader()`、`toolHistory()`、`deriveMessages()`）在这里定义；`system/message` 的增量替换也遵循本文的 surface 规则（`assertSystemHeadRewrite` @ [packages/core/session-store/src/surface.ts:169](../../../deepseek-harness/packages/core/session-store/src/surface.ts#L169)）。锚点出口：`Session` @ [packages/core/session/src/session.ts:31](../../../deepseek-harness/packages/core/session/src/session.ts#L31)。
- **H-LOG-TO-RPC → FLOW-10**：Host 的 `SessionController`（@ [packages/api/session-controller/src/index.ts:82](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82)）把日志尾页与 `ctx.sessionProjections.snapshot(...)`（@ [packages/api/session-controller/src/control.ts:67](../../../deepseek-harness/packages/api/session-controller/src/control.ts#L67)）投给浏览器；`firstLiveSeq` 决定历史页起点（@ [packages/api/session-controller/src/history/listener.ts:117](../../../deepseek-harness/packages/api/session-controller/src/history/listener.ts#L117)）。FLOW-10 负责传输与帧格式，本文负责"投什么、切面在哪（`asOfSeq`）"。锚点出口：`SessionController` @ [packages/api/session-controller/src/index.ts:82](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82)。
- **H-LOG-TO-PERSIST → FLOW-12**：日志落盘与格式迁移的完整实现收束在 `JsonlSessionPersistence`（@ [packages/session/session-persistence-jsonl/src/index.ts:347](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347)），迁移链装配在 `sessionFormatCatalog`（@ [packages/session/session-format-catalog/src/generated.ts:48](../../../deepseek-harness/packages/session/session-format-catalog/src/generated.ts#L48)）。FLOW-12 负责存储/运维形态，本文负责"代际选择、读写 open 差别、永不改写"的语义。锚点出口：`JsonlSessionPersistence` @ [packages/session/session-persistence-jsonl/src/index.ts:347](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347)。

## 7. open_questions

1. **`Session.eventAt` / `snapshotEvents` / `ownEvents` 的最终移除路径**：三者已标 `@deprecated`（@ [packages/core/session/src/session.ts:73-107](../../../deepseek-harness/packages/core/session/src/session.ts#L73-L107)），Agent Note 说明"现有逻辑可以暂不迁移，但禁止新调用"（`.agents/notes/implemented/architecture/2026-09-09-deprecate-synchronous-session-event-reads.md`）。当前实现仍全量驻留内存；**何时**切换为"历史走存储 I/O"、届时 `deriveMessages` 的缓存策略如何变化，代码里没有时间点，本文无法确认。
2. **`MESSAGE_PROJECTION_EVENT_TYPES` 的扩张规则**：目前只有 `image/offload`（@ [packages/core/session/src/known-event-types.ts:91](../../../deepseek-harness/packages/core/session/src/known-event-types.ts#L91)）。一个插件想新增消息投影时需要满足哪些额外条件（除"改内容不改 identity"外），只有 skill 与 README 的原则性表述，没有可执行的判定清单。
3. **`SessionProjectionSummaryExcluded` 的"运行时键集与类型标记必须一致"靠什么保证**：类型层用 unique symbol 标记、运行层用 `wire.summary`，`types.ts` 的 JSDoc 明确写 "the registration types do not enforce that pairing"（@ [packages/session/session-projection/src/types.ts:16-20](../../../deepseek-harness/packages/session/session-projection/src/types.ts#L16-L20)）。是否存在生成/校验脚本覆盖这一点，本次未在 `scripts/` 内确认。
4. **SQLite 与 JSONL 的"代际"是否会分叉**：SQLite 的 `SCHEMA_VERSION`（=3）与 `SESSION_FORMAT_VERSION`（=4）是两套独立单调计数（@ [packages/session/session-persistence-sqlite/src/schema.ts:8](../../../deepseek-harness/packages/session/session-persistence-sqlite/src/schema.ts#L8)、@ [packages/core/session/src/types.ts:92](../../../deepseek-harness/packages/core/session/src/types.ts#L92)）。当 Session 格式升到 5 时，SQLite 是否需要同时升 schema、以及导入的 JSONL 历史能否直接复用相邻迁移链，代码里没有显式约束说明。
5. **`agent/*` 中哪些未来会转成 durable**：目前只有 `agent/inbox/spliced` 与 `model/selection` 进了 `SessionEventMap`（@ [packages/core/agent/src/types.ts:110](../../../deepseek-harness/packages/core/agent/src/types.ts#L110)、:121）。判定标准（"哪些 live 通知必须可重放"）只在具体事件的 JSDoc 里逐条说明，没有一条统一规则；这是 FLOW-03 与本文的交界，需要双方对齐。
