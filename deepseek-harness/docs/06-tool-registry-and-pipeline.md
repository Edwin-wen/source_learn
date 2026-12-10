---
doc_id: FLOW-06
title: 工具注册与执行管道
owner: flow-tools
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["ToolsService/ToolRegistry 注册与作用域", "工具定义 schema 与呈现元数据", "ToolExecutionPipeline 三段 waterfalls", "批量执行与 tool/call、tool/result", "错误码与 HarnessError", "spill 溢出裁剪", "native 与 PTC 两套注册面", "3 个具体工具样板"]
scope_out: ["seam provider 内部(FLOW-08)", "审批策略细节(FLOW-13)", "prompt 装配(FLOW-07)"]
entry_anchor: "`ToolsService` @ packages/core/tools/src/index.ts:113"
exit_anchor: "`postExecute` @ packages/core/tools/src/pipeline.ts:622"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TURN-TO-TOOL"
    from: "模型返回 tool_call，交给工具管道"
    to: "`ToolExecutionPipeline` @ packages/core/tools/src/pipeline.ts:88"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-TOOL-TO-PROMPT"
    from: "工具 schema 参与系统提示词装配"
    to: "`SystemPrompt` @ packages/core/system-prompt/src/index.ts:488"
  - peer: FLOW-13
    direction: out
    anchor_id: "H-TOOL-TO-APPROVAL"
    from: "工具执行前的审批与权限预设关卡"
    to: "`ApprovalService` @ packages/interaction/user-approval/src/index.ts:168"
unverifiable:
  - "运行时行为（本树无 node_modules、无构建产物，pnpm 未安装，不可执行）"
  - "spill 实际落盘位置与 cleanup 时序（需运行 ctx.spillStore 后端）"
  - "approval 在真实组合下是否真的被触发（base bundle 内找不到返回 ask 的 listener，见 open_questions #2）"
  - "presentCall/presentResult 的生产消费方（本树 grep 不到调用点，见 open_questions #1）"
conflicts:
  - claim: "Agent Note 与 lifecycle 文档都写 `ctx.tools.executionMode(exec)` 由工具服务提供并发分类"
    doc: ".agents/notes/implemented/feature/2026-07-10-parallel-tool-call-execution.md:23"
    code: "`executionMode` @ packages/core/tools/src/pipeline.ts:170"
    resolution: "以代码为准：`executionMode()` 是 `ToolExecutionPipeline` 的实例方法，`ToolsService` 从 113 行到 601 行都没有同名方法（grep 全仓仅命中 pipeline.ts:170、batch.ts:80、batch.ts:192、ptc.ts:632 与 ptc.ts 的注释）。调用方是 `executeToolBatch` 与 PTC 子调用调度器，不是 `ctx.tools`。该 Note 的机制描述（懒分类、fail-closed 为 exclusive）与代码一致，只有承载对象写错。"
  - claim: "docs/agent-lifecycle.md 的时序图写 `Driver->>Tools: classify pending call by executionMode`，把分类算作 Tools 服务的动作"
    doc: "docs/agent-lifecycle.md:56"
    code: "`executionMode` @ packages/core/tools/src/pipeline.ts:170"
    resolution: "以代码为准：分类发生在 `executeToolBatch` 内部的 `pipeline.executionMode()`（batch.ts:80、batch.ts:192），`ToolsService.execute()` 只是构造 pipeline 后转交（index.ts:558、index.ts:575）。时序图把 pipeline 折叠成了 Tools 这个参与者，属简化而非独立事实。"
open_questions:
  - "`presentCall`/`presentResult` 在本树内没有生产消费方。`defineTool` 会安装它们（`defineTool` @ packages/core/tools/src/schema.ts:559 起，第 620/626 行安装），但全仓 grep `definition.presentCall?.`/`.presentResult?.` 只命中 tests/ 与 `@deepseek-ai/dsh-tool-environment` 的转发包装（parameter-style.ts:77-89）。`packages/core/tools/README.md` 称其为「Host-local consumers」，`docs/subsystems/tools.md` 称「host/client runtimes project this neutral vocabulary」，但 apps/ 与 packages/client 下零调用点。谁在运行时读这两个回调未查实。"
  - "shipped 组合中哪个插件会在 `tools/pre-execute` 返回 `{ kind: 'ask' }` 未查实。全仓生产代码只有 `@deepseek-ai/dsh-experimental-hooks-claude-code`（hooks-claude-code/src/index.ts:251）与 `@deepseek-ai/dsh-experimental-auto-review`（auto-review/src/index.ts:719）产生 ask；base bundle 的 `tools/pre-execute` listener 集合（jobs、workspace-changes、spill 相关以外的核心插件）里没有产生 ask 的。因此默认组合下 `serviceAsk()` 可能从不被调用。是否有本树之外的部署 patch 注入 ask 策略未查实。"
  - "`tools/execute` wrapper 短路后 `normalizeDispatchResult` 的行为边界未在代码注释或 Note 中说明。wrapper 直接返回 `isError: false` 的非 canonical 结果会被重新走 `createSuccessResult`（含 output.schema 校验）；但若 wrapper 返回一个 prepare 阶段构造的 canonical 结果（`canonicalResults.get(result) === exec.token`），就原样通过。这条捷径是否被任何 wrapper 利用、是否有意为之，未查实。"
  - "`PtcToolRegistry.get`/`getAll` 的签名收窄（不接受 scope 参数）是否有意为之未在 JSDoc 中说明。两个方法都与 `ToolRegistry` 接口的 `scope?: ScopeKey` 不兼容但合法（参数少可赋值给参数多的签名），意味着 root 层不做 scope 过滤，过滤完全由 `ctx.tools` 的 `registered`/`visible` 与 `ToolStep` 承担。"
  - "`packages/core/tools/README.md` 与 `docs/subsystems/tools.md` 都称工具 schema 经 `projectToolSchema()` 显式白名单投影，代码一致；但「`toolOrder` 校验用的 `knownNames` 包含被 restriction 掉的工具名」这一行为只有注释声明（`knownNames` @ packages/core/tools/src/index.ts:151 与 system-prompt/src/index.ts:759 的注释），未找到断言该行为的测试文件位置，未核实其被快照测试覆盖。"
---

# 工具注册与执行管道（FLOW-06）

## 1. 一句话总览

一个工具在插件 `apply()` 里通过 `ctx.tools.register(defineTool({...}))` 进入**当前 scope 的 `ToolLayer`**，每个 scope 用 `setRoot()` 选定一个 root registry 并把该 scope 的注册视图 include 进去；AgentLoop 在**每一步开始前**用 `ToolStep.capture()` 冻结这一步的条目集，`SystemPrompt` 把这份条目集经 `projectToolSchema()` 投影成 `ToolSchema[]` 送进模型；模型返回 `tool_call` 后，`ToolsService.execute()` 建一个 `ToolExecutionPipeline`，由 `executeToolBatch()` 按并发分类把每个 call 依次推过 **`tools/pre-execute`（waterfall）→ approval（服务调用）→ guards（同步 for 循环）→ `tools/execute`（waterfall，包住 body）→ `tools/post-execute`（waterfall）→ `finalizeContent` → `tools/result`（emit）**，最后以 `tool/call` / `tool/result` 两个 Session 事件落账。

三段 waterfall 里 **pre-execute 和 execute 可以短路工具体**，post-execute 只能在 body 已执行后改写或阻断结果；guards 是唯一的**单调**关卡（只能收窄，不能放开）。

## 2. 流程图与时序图

### 2.1 注册到提示词（注册面）

```mermaid
flowchart TD
  subgraph plugin["插件 apply()"]
    P1["ctx.tools.register(tool)"]
    P2["assertToolDefinition(tool)"]
    P3["ownLayer 冲突探测<br/>findToolCandidate + resolveToolCandidate"]
    P4["layers.effect(... layer.tools.insert(name, tool))"]
    P5["同 effect: systemPrompt.section(guidance)"]
  end

  subgraph root["root registry（每 scope 一个）"]
    R1["ctx.tools.setRoot(registry)"]
    R2["registry.include(this.registrations)"]
    R3{"root 类型"}
    R4["NativeToolRegistry<br/>每条注册都是一个 entry"]
    R5["PtcToolRegistry<br/>只暴露 run_code 一个 entry<br/>注册变 binding"]
  end

  subgraph step["每个模型步"]
    S1["ToolStep.capture(ctx.tools, agent)"]
    S2["ctx.tools.getAll(agent)"]
    S3["systemPrompt.assemble({..., toolStep})"]
    S4["ToolsService 构造时的<br/>systemPrompt.tools(provider)"]
    S5["projectToolSchema(definition, false)<br/>只保留 name/description/parameters/deferLoading"]
    S6["orderTools(collected, toolOrder, knownNames)"]
    S7["ToolSchema[] 进模型请求"]
  end

  P1 --> P2 --> P3 --> P4 --> P5
  P4 -.->|经 registrations 视图| R2
  R1 --> R2 --> R3
  R3 -->|native| R4
  R3 -->|ptc| R5
  R2 --> S2
  S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
```

### 2.2 一次调用的三段管道（标出 waterfall / serial / 短路能力）

```mermaid
flowchart TD
  A["模型返回 tool-call block"]
  B["ctx.tools.execute(batch)<br/>selectRoot + new ToolExecutionPipeline"]
  C["executeToolBatch<br/>逐 call 解析参数、建 ToolExecutionInput"]
  D["BatchSettlement.start<br/>写 Session 事件 tool/call"]
  E["pipeline.prepare 开始<br/>createExecution"]
  F{"source.get 解析到定义？<br/>source.reject 拒绝？"}
  F1["generate final-result<br/>拒绝/UNKNOWN_TOOL/参数不可序列化<br/>不跑任何 waterfall"]
  G["tools/pre-execute<br/>WATERFALL · 可短路"]
  G1["deny / cancel / ask"]
  H{"gate.kind === 'ask'?"}
  H1["approval.request()<br/>普通服务调用，非事件<br/>allowed-once / rejected / cancelled / unavailable"]
  I["ToolsService.checkGuards(exec)<br/>SERIAL 同步 for 循环<br/>global 层 → scope 链，首个 denial 即 return<br/>只能收窄"]
  I1["guard denial"]
  J["tools/execute<br/>WATERFALL · 唯一可替换 exec.signal<br/>wrapper 可不调 next() 短路"]
  K["dispatchToolBody<br/>capturedDefinition 复核 → tool.execute(args, exec)"]
  L{"body 正常返回？"}
  L1["createSuccessResult<br/>snapshot → output.schema 校验 → render → presentationMeta"]
  L2["toolErrorResult<br/>HarnessError.info 保留"]
  M["normalizeDispatchResult<br/>wrapper 自造结果重新过 output 契约"]
  N["complete: projectContent<br/>definition 拥有的执行期内容投影"]
  O["tools/post-execute<br/>WATERFALL · accept/replace/block"]
  P["finish: materialize<br/>→ finalizeContent（同步）<br/>→ 再 materialize<br/>→ Object.freeze(exec)"]
  Q["tools/result<br/>EMIT · 不可短路，observer 异常被吞"]
  R["BatchSettlement.commit<br/>写 Session 事件 tool/result"]

  A --> B --> C --> D --> E --> F
  F -->|拒绝/解析失败| F1
  F -->|已解析| G
  G -->|allow| H
  G -->|deny 或 cancel 或 ask 被解析为 deny| G1
  H -->|否| I
  H -->|是| H1 --> I
  H1 -.->|rejected / cancelled / unavailable 都已转成 deny| I
  I -->|denial| I1
  I -->|无 denial| J
  J --> K --> L
  L -->|是| L1
  L -->|throw| L2
  L1 --> M
  L2 --> M
  M --> N --> O --> P --> Q --> R
  F1 --> P
  G1 --> O
  I1 --> O
```

**看图要点：**

- `deny` / `cancel` / `guard denial` 都返回 `{ kind: 'post-result' }`，因此**仍然经过 `tools/post-execute`**；只有 `refusal`、参数不可序列化、`prepare` 抛错、调度失败返回 `{ kind: 'final-result' }`，**跳过 post-execute 与 projectContent**。这两类在 `complete()` 的 switch 处分叉（见锚点表 #21/#22）。
- `tools/execute` 之下才有 body；body 之前 `capturedDefinition()` 会再查一次 root，所以「prepare 时能解析、dispatch 时不能」的竞态归为 `UNKNOWN_TOOL`，且**发生在 pre-execute、approval、guards、execute wrapper 之后**——这条归因写在 `ToolExecutionSource.get` 的 JSDoc 里（锚点表 #9）。
- `tools/result` 是 emit，observer 抛错只 `logger.warn`，不能改变结果（锚点表 #30）。

### 2.3 时序：一条被拒绝的调用 vs 一条执行后失败的调用

```mermaid
sequenceDiagram
  participant L as AgentLoop
  participant T as ToolsService
  participant B as executeToolBatch
  participant P as ToolExecutionPipeline
  participant S as Session

  Note over L,S: 执行前拒绝（source.reject 命中）
  L->>T: tools.execute(calls, signal, agent, log, toolStep)
  T->>B: executeToolBatch(input, pipeline)
  B->>S: append tool/call
  B->>P: prepare(exec)
  P->>P: createExecution → refusal 设置 → visible=undefined
  P-->>B: { kind:'final-result' }
  B->>P: complete(exec, final-result)
  P->>P: finish → finalizeContent → freeze
  P-->>B: tools/result (emit，无 pre-execute/execute/post-execute)
  B->>S: append tool/result

  Note over L,S: 执行后失败（body throw）
  L->>T: tools.execute(...)
  T->>B: executeToolBatch(input, pipeline)
  B->>S: append tool/call
  B->>P: prepare(exec)
  P->>P: tools/pre-execute (waterfall) → allow
  P->>P: checkGuards → 无 denial
  P-->>B: { kind:'dispatch' }
  B->>P: dispatch(exec)
  P->>P: tools/execute (waterfall) → body throw
  P-->>B: { kind:'post-result', isError:true }
  B->>P: complete(exec, post-result)
  P->>P: projectContent → tools/post-execute → finalizeContent
  P-->>B: tools/result (emit)
  B->>S: append tool/result
```

### 2.4 谁能在哪一步短路

| 关卡 | 派发方式 | 能否短路 body | 短路的后果 | 能否放开前面的拒绝 |
|---|---|---|---|---|
| `source.reject`（注册面拒绝） | 纯函数调用，在 `createExecution` 里 | **能**，且连 policy 都不进 | `final-result`，跳过全部 waterfall | 不能（它本身是拒绝） |
| `tools/pre-execute` | waterfall | **能**（listener 不调 `next()` 直接返回 `deny`/`cancel`） | `post-result`，跳过 guards 与 execute | 不能（返回 allow 才是放行） |
| `approval.request` | 服务调用 | **能**（返回非 grant 即 deny） | `post-result`，跳过 guards 与 execute | 不能 |
| `checkGuards` | **同步 for 循环，不是事件** | **能**，首个 denial 立即 return | `post-result`，跳过 execute | **不能**——类型上无 allow 分支 |
| `tools/execute` | waterfall（around 中间件） | **能**（wrapper 不调 `next()` 直接返回结果） | 自造结果仍要过 `normalizeDispatchResult` 的 output 契约 | 能（wrapper 可以忽略下游结果） |
| `post-execute` | waterfall | **不能**——body 已执行 | `block` 只把成功改成 isError，副作用已发生 | 能（可把 error 改成 accept） |
| `finalizeContent` | 同步回调 | 不能 | 只改 content，其它字段 registry 拥有 | 不能 |
| `tools/result` | emit | 不能 | 只观察，异常被吞 | 不能 |

## 3. 分阶段正文

### 3.1 注册面：`ToolsService` 是 scope 路由层，不是存储本身

`ToolsService` 同时 `extends Service` 和 `implements ToolRegistry`，挂成 `ctx.tools`（锚点表 #1、#2）。它自己**不持有扁平工具表**，而是持有一组按 scope 分层的 `ToolLayer`：

```ts
class ToolLayer implements ScopeLayer {
  readonly tools: NamedEntries<ToolDefinition>
  readonly includes = new AnonymousEntries<ToolSource>()
  readonly restrictions = new AnonymousEntries<CompiledToolRestriction>()
}
```

（锚点表 #3。）`tools` 用 `NamedEntries`，重复名在**同一层**内直接抛（`ToolLayer` 构造器里那句错误消息还顺手教了正确的做法：per-agent 变体应该走 `agent.ctx`）。

`register()` 的执行顺序（锚点表 #4）：

1. `assertToolDefinition(tool)` — 校验 `output` 声明、`output.schema` 在受支持 JSON Schema 子集内、`timeoutMs` 是正有限数，并**无条件**拒绝名字 `run_code`（锚点表 #5）。注释说明了为什么无条件：任何 Agent 都可能给自己选 PTC root，留到运行时才发现会撞名。
2. 在自己的层里做一次**冲突探测**：把本层 `includes` 里已经能解析到的定义与待注册定义 merge，再 resolve。若同一位置出现两个不同定义，`ToolCompositionError` 立刻抛，注册不落地（锚点表 #6）。
3. `this.layers.effect(this.ctx, layer => layer.tools.insert(tool.name, tool), ...)` — 注册是 Cordis effect，disposer 精确移除这一条（锚点表 #7）。
4. 若定义带 `guidance`，注册走一个 generator effect，把**提示词 section 和工具本体绑在同一条 effect 上**：工具被 dispose 时 section 一起退场（锚点表 #8）。section 的文本是惰性计算的，渲染时按 `context.scope` 过滤——只有当前 scope 真的解析到这条定义，文本才非空。

作用域解析有两条独立路径，很容易混淆：

- `get()` / `getAll()`：走 `selectRoot(scope)` → root 的 `get`/`getAll`。这是**模型能看到/能调用**的条目集（锚点表 #25、#26）。
- `registered(name, scope)`：走本服务的 layers 链，只回答「这个 scope 的注册视图解析到哪条定义」。`guidance` 的可见性判定用它（锚点表 #27）。

`setRoot()` 的机制是「把注册视图塞进 root」而不是「把注册复制进 root」：root 拿到的是一个 `ToolSource`，每次查询回调 `ctx.tools`（锚点表 #9）。选择失败要回滚，所以要 `resolveToolList(registry.getAll(scope))` 先探一次；探失败就撤掉 inclusion（锚点表 #10）。**一个 scope 只能有一个 root**，第二个直接抛；root 卸载后 selection 记成 `registry: undefined` 而不是删掉，这样调用会以 `TOOL_REGISTRY_UNAVAILABLE` 失败，而不会掉到上层 root 去（锚点表 #11、#12）。

### 3.2 工具定义 schema 与呈现元数据

`ToolDefinition` = `ToolSchema`（模型可见三件套：`name`/`description`/`parameters`，外加 `deferLoading`）+ 一堆**永不上线**的字段（锚点表 #13、#14）：

| 字段 | 归属 | 是否上模型 | 作用 |
|---|---|---|---|
| `output.schema` | 工具作者 | 否 | body 返回值的规范 JSON Schema，每次成功都要过 |
| `output.render(args, value)` | 工具作者 | 否 | 把规范值投影成 `ContentBlock[]` |
| `output.presentationMeta(args, value)` | 工具作者 | 否（进 `meta`） | 可重放的表现元数据 |
| `execute(args, exec)` | 工具作者 | 否 | 只返回规范值，不返回 content |
| `projectContent(exec, result)` | 工具作者 | 否 | **执行期**内容投影，在 post-execute 之前跑 |
| `finalizeContent(exec, result)` | 工具作者 | 否 | **最后一道**内容变换，同步、必须 total |
| `timeoutMs` | 工具作者 | 否 | 声明式；由 `tools/execute` wrapper 落实 |
| `guidance` | 工具作者 | 间接（prompt section） | 只在该定义被 scope 解析到时渲染 |
| `environment` | 工具作者 | 否 | `bound` / `explicit` / `independent` |
| `isConcurrencySafe(args)` | 工具作者 | 否 | 只有严格 `true` 才算并行 |
| `presentCall` / `presentResult` | 工具作者 | 否 | UI 渲染意图（见 open_questions #1） |
| `origin` | environment registry | 否 | 派生化链条 |

投影是**白名单**，不是黑名单：`projectToolSchema()` 显式只取四个字段（锚点表 #15）。这也解释了为什么 `timeoutMs` 的注释要专门写「NEVER sent to the model」——因为它长得像参数，容易被误加进 parameters。

`parameters` 的 schema 用 DSH 自己的 DSL 编译：`parameterSchemaSpecToJsonSchema()` 生成一个**隐式开放的对象根**（不写 `additionalProperties`），`valueSchemaSpecToJsonSchema()` 生成输出 schema。两者的共同下游是 `assertSupportedJsonSchema()`（锚点表 #16、#17）。`defineTool()` 把这两次编译做在**定义时**而不是调用时，所以参数校验在热路径上只是一次 schema walk（锚点表 #18、#19）。

`defineTool` 还做了一件容易被忽略的事：**presentation 回调软失败、execute 硬失败**。`execute` 前 `validate(args)`，违规抛 `ToolArgsError`；`presentCall`/`presentResult`/`isConcurrencySafe` 前同样 validate，但违规返回 `undefined` / `false`（锚点表 #20）。原因写在注释里：presentation 会在**重放**旧日志时被调用，旧参数可能不符合新 schema，不能因此炸掉 UI。

### 3.3 `ToolStep`：一步之内的冻结视图

`ToolStep` 是「这一步的模型看到了哪些条目」的快照（锚点表 #28）。`ToolStep.capture(tools, agent)` 就是 `resolveToolList(tools.getAll(agent))`，遇到同名多定义直接抛（锚点表 #29）。

它被用在两处：

- **提示词装配**：`systemPrompt.assemble({..., toolStep})`，`ToolsService` 的 provider 优先用 `toolStep.declarations` 而不是重新查 `getAll`（锚点表 #30、#31）。注意 `toolStep.agent === scope` 这个额外条件——超过两步的 step 不会被别的 Agent 复用。
- **执行准入**：`ToolsService.execute()` 构造 pipeline 时，`get` 里判断 `toolStep?.declares(entry) ?? true`；`declares()` 是**同一性**比较（`entries.get(name) === definition`），不是名字比较（锚点表 #32、#34）。

同一性比较的效果是：模型响应期间有人重新注册了一个同名工具，下一步之前的调用全部 `UNKNOWN_TOOL`；已声明的工具被 provider 撤走，未启动的调用同样 `UNKNOWN_TOOL`。这就是「注册变更只在下一步生效」的落地方式。

### 3.4 批量入口：`execute()` 只做两件事

`ToolsService.execute()` 的职责极小（锚点表 #33）：

1. `selectRoot(input.agent)` —— 冻结这次批量的 root（root 中途卸载也要把已接受的批量跑完）。
2. `new ToolExecutionPipeline(ctx, { get, reject })` —— 把「查定义」和「拒绝」两个回调注入。
3. `executeToolBatch(input, pipeline)` —— 全部调度交给 batch。

`reject` 回调是「注册面拒绝」的唯一来源（锚点表 #35）：

```ts
reject: (exec) => {
  if (root.get(exec.name, exec.agent) !== undefined) return undefined
  if (this.registered(exec.name, exec.agent) === undefined) return undefined
  const callable = exec.toolStep === undefined
    ? root.getAll(exec.agent)
    : exec.toolStep.declarations.filter(entry => root.get(entry.name, exec.agent) === entry)
  return new ToolNotFoundError(exec.name, [...new Set(callable.map(entry => entry.name))])
}
```

三行判定的含义：**root 直接提供 → 放过；本 scope 根本没注册过 → 放过（让它在 dispatch 处以 `UNKNOWN_TOOL` 失败，这样 policy 还能看到它）；注册过但 root 不提供 → 拒绝**。第三种正是 PTC 的 program binding：`ctx.tools.get('read')` 存在，但 `run_code` 之外的 entry 模型不能直接调。拒绝消息会列出可直调的 entry 名字，把模型指向 `run_code`。

### 3.5 `prepare`：快照 → 拒绝 → pre-execute → approval → guards

`prepare()` 是所有状态机的第一段（锚点表 #36）。它先调 `createExecution()` 做**不 await 的同步准备工作**（锚点表 #37）：

1. 生成 `token`（`Symbol('dsh.tool.execution')`）、`rootCallId`。
2. `source.get` 解析定义，`source.reject` 判拒绝。两者都用 `lookup()` 包一层：只有 `ToolCompositionError` 会被转成「工具配置错误，别重试」的模型可读消息，其余错误原样抛（锚点表 #38）。转换前会 `logger.warn` 记下原始 message，因为原始消息里有冲突定义的第一行描述。
3. **参数快照**：`snapshotJsonValue(exec.arguments)` → 失败就 `TypeError('tool execution arguments must be losslessly JSON-serializable')`；成功就 `deepFreeze`（锚点表 #39）。快照在 policy 之前，所以 policy 改不动参数——这是刻意的：参数已经写进 `tool/call` 日志了，改了就与日志不一致。
4. `resolveCallEnvironment()`：**在 args 快照之后、pre-execute 之前**绑定环境目标。root 调用问定义要，program 调用继承 parent。定义不支持该环境就 `EnvironmentUnsupportedError`（锚点表 #40）。
5. 若 args 快照失败 → 直接 `final-result`，连 refusal 都不看（锚点表 #41）。若被拒绝 → `final-result`，且 `signal.aborted` 时优先报 `ABORTED_BEFORE_DISPATCH`（锚点表 #42）。

`prepare()` 主体（锚点表 #36）：

```ts
const gate = await this.ctx.waterfall(carrier, 'tools/pre-execute', exec,
  () => Promise.resolve<PreToolDecision>({ kind: 'allow' }))
const askResolution = gate.kind === 'ask'
  ? await this.serviceAsk(exec, gate)
  : { decision: gate, approvalCancelled: false }
const { decision } = askResolution
if (this.callerCancelled(exec) && askResolution.approvalCancelled) return post-result(aborted)
if (decision.kind === 'cancel') return post-result(aborted)
const denial = decision.kind === 'allow' ? this.tools.checkGuards(exec) : decision
```

三个细节：

- **`carrier = scopeTarget(this.tools, exec.agent)`**：所有 waterfall 都用一个「带 scope 过滤的替身对象」作 receiver，而不是 `this.tools` 本身。`scopeTarget` 的过滤器让**标了 tag 的 listener 只收到匹配 scope 或任一祖先的事件**（锚点表 #43）。这就是「agent-scoped listener 只收到该 agent 的调用」的实现。
- **`ask` 是纯同步分支，不是再进一个 waterfall**：`serviceAsk()` 直接 `ctx.get('approval')` 拿服务（锚点表 #44）。拿不到 → `APPROVAL_UNAVAILABLE`；没有 agent（无处审计、无处路由）→ 同样 `APPROVAL_UNAVAILABLE`；拿到就 `approval.request()`，四种 outcome 一一映射（锚点表 #45、#46）。三种非 grant 都带 `ApprovalError` 身份。
- **`cancel` 与 `deny` 的差别**：`cancel` 用 canonical 的 `ABORTED_BEFORE_DISPATCH` 结果，不带 policy 的 reason；`deny` 把 reason 写进 content 和 `error.message`，并把 `info` 原样带上。这样模型能区分「人说不」和「被取消了」。
- **`prepare` 的 catch 分支返回 `final-result`**（锚点表 #47）：任何 listener 抛错都直接跳过 post-execute。这是「policy 抛错不等同于工具失败」的设计选择。

### 3.6 `dispatch`：`tools/execute` 包住 body

`dispatch()` 只有一个 waterfall 加一堆归一化（锚点表 #48）：

```ts
const result = await this.ctx.waterfall(carrier, 'tools/execute', mutableExec,
  () => this.dispatchToolBody(mutableExec))
const normalized = this.normalizeDispatchResult(exec, result)
```

`tools/execute` 是**唯一**能拿到 `ToolDispatchExecution`（`signal` 可变）的地方。理由写在 `ToolDispatchExecution` 的 JSDoc 和 cooperative-cancellation Agent Note 里：timeout/retry wrapper 需要替换信号来表达自己的 deadline 作用域，但调用方信号不能被永久顶掉。

`dispatchToolBody()` 做四件事（锚点表 #49）：

1. `fuseToolSignals(callerSignal, wrapperSignal)` —— 把调用方信号与 wrapper 替换后的信号合成一个，而不是 `AbortSignal.any` 嵌套。合成是 **dispatch 作用域**的，body 一结束就 `dispose()` 摘掉 listener（锚点表 #50）。
2. `capturedDefinition(exec)` —— **dispatch 时再查一次** root。prepare 捕获的定义与当前解析到的不一致（或解析不到）→ `ToolNotFoundError`。注意这里用 `dispatchedDefinition` 取的是 `exec.definition`（prepare 时捕获的），不是重新解析的。
3. `state.bodyInvoked = true` 然后 `await tool.execute(exec.arguments, exec)`。
4. 成功 → `createSuccessResult()`（锚点表 #51）；body 抛错 → `toolErrorResult()`，但**若 signal 已 abort 且异常是未分类的取消**，换成 `cancellationErrorResult()`，保留原 message 但打上 `ABORTED` 身份（锚点表 #52）。`HarnessError` 身份优先，不会被改写成 ABORTED。

`createSuccessResult()` 是 output 契约的执行点（锚点表 #51）：

```ts
const detached = snapshotToolValue(tool.name, candidate)   // 必须无损 JSON
const violations = validateJsonSchemaValue(tool.output.schema, detached, 'value')
if (violations.length > 0) throw new ToolOutputError(tool.name, violations)
const value = deepFreeze(detached)
const rendered = tool.output.render(exec.arguments, value) // 抛错 → projectionError
const content = snapshotProjection(tool.name, 'render', rendered)
// presentationMeta 同理
```

因此「工具返回错类型」与「工具 throw」在模型侧长得几乎一样（都是 `isError: true`），但错误身份不同：前者是 `INVALID_TOOL_OUTPUT`，后者是工具自己的错误或 `ABORTED`。

`normalizeDispatchResult()` 处理 wrapper 自造的结果（锚点表 #53）：如果结果对象不是本 pipeline 认过的 canonical（`canonicalResults.get(result) === exec.token` 才认），`isError: false` 的会被**重新走一遍 `createSuccessResult`**，也就是 wrapper 不能绕过 output schema。这是「wrapper 能包装但不能伪造成功」的落地方式。

### 3.7 `complete`：projectContent → post-execute → finish

`complete()` 是第三段，也是结果分叉的地方（锚点表 #21、#22）：

```ts
switch (outcome.kind) {
  case 'final-result': return this.finish(exec, outcome.result)   // 跳过 post-execute 与 projectContent
  case 'post-result': break
  default: return assertNever(outcome, 'scheduled tool outcome')
}
```

`post-result` 的路径依次是：

1. **`projectContent`**（锚点表 #54）：从 `contentProjectors` WeakMap 取出 prepare 时捕获的回调，跑一次就 `delete`。它返回的内容会先 `materializeFinalResult` 再交给 post-execute，所以 policy 看到的是**已投影**的内容。返回 `undefined` 表示沿用 renderer 输出。
2. **`tools/post-execute` waterfall**（锚点表 #55）：`next()` 默认 `{ kind: 'accept' }`。决策三分支在 `postExecute()` 里处理（锚点表 #22）：
   - `block` → 变成 `isError: true`，content 用 `feedback`，`error.message` 由 `failureMessageFromContent()` 从 feedback 文本提取（空则用固定串 `tool result blocked by post-execute policy`）。**body 的副作用不会被撤销。**
   - `accept` + `value` → 重新 `createSuccessResult`，所以替换值也要过 output schema；`isError` 的结果不允许换 value（抛 `TypeError`）。
   - `accept` + `content` / 无 → 保留结果，替换 content。
   - `value` 和 `content` 同时给 → 抛 `TypeError`。
3. **`finish()`**（锚点表 #57）：`materializeFinalResult` → `applyFinalContent`（`finalizeContent`，同步，只改 content）→ 再 `materializeFinalResult` → `notifyResult`。注意**两次 materialize**：第一次把候选值变成权威结果，然后 finalizeContent 在权威结果上再改 content，第二次再冻结。两次都可能抛，各自兜底成 `toolErrorResult`。
4. **`notifyResult()`**（锚点表 #58）：先 `Object.freeze(exec)`，再 `ctx.events.dispatch('emit', [carrier, 'tools/result', exec, result])`，然后**手动**逐个调用 callback 并吞掉同步/异步异常（转成 `logger.warn`）。为什么不用 `ctx.emit`：需要拿到 callback 列表来逐个隔离失败。

### 3.8 必答 2：「执行前拒绝」与「执行后失败」的差别

| 维度 | 执行前拒绝（refusal） | 执行前 deny / guard denial | 执行后失败（body throw） |
|---|---|---|---|
| 产生者 | `ToolExecutionSource.reject`，由 `ToolsService.execute()` 注入（锚点表 #35） | `tools/pre-execute` listener，或 `ToolsService.checkGuards` | 工具 body 自己 `throw` |
| 触发时机 | `createExecution` 内，**任何 waterfall 之前** | `prepare` 内，pre-execute 之后 / guards 之中 | `dispatchToolBody` 内 |
| `tool/call` 事件 | **已写入**（batch 在 prepare 前 start） | 已写入 | 已写入 |
| `tools/pre-execute` | 不进 | 进（deny 由它产生；guard 时已 allow） | 进 |
| `approval.request` | 不进 | 只在 ask 时进 | 进（若 ask） |
| `checkGuards` | 不进 | deny 时**不进**；guard denial 就是它 | 进 |
| `tools/execute` | 不进 | 不进 | 进（body 在它里面） |
| `projectContent` | **不进** | 进 | 进 |
| `tools/post-execute` | **不进** | **进** | 进 |
| `finalizeContent` | 进 | 进 | 进 |
| `tools/result` | 进（emit） | 进 | 进 |
| 返回分叉 | `{ kind: 'final-result' }` | `{ kind: 'post-result' }` | `{ kind: 'post-result' }` |
| `error.info` | `{ name: 'ToolNotFoundError', code: 'UNKNOWN_TOOL' }` | deny 的 `info`，或 guard 的 `info`，或 `{ name: 'ApprovalError', code: 'APPROVAL_*' }` | 工具抛的 `HarnessError` 的 name/code，否则无 info |
| 部署日志 | `ToolCompositionError` 时 `logger.warn`；其余不打 | 不打 | 不打 |

**这个差异的意义**：`final-result` 跳过 post-execute，意味着 spill、结果重写、feedback 注入这类策略都**看不到被拒绝的调用**。这是合理的——它们的 content 是拒绝消息，不该被裁剪或改写。而 deny 仍然经过 post-execute，所以 post-execute 策略能对拒绝消息做统一包装（比如加前缀）。

另一个易错点：`tools/result` 事件先于 Session 的 `tool/result` 事件。前者在 `complete` 里 emit，后者在 `BatchSettlement.commit` 里 append（锚点表 #59）。订阅 `tools/result` 的插件拿到的是**尚未落账**的结果对象，但对象已经 deep-frozen。

### 3.9 必答 3：guard 与 approval 的先后，以及为什么

顺序由 **[`pipeline.ts:328`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328) 这一行**确定（锚点表 #47）：

```ts
const denial = decision.kind === 'allow' ? this.tools.checkGuards(exec) : decision
```

展开后是：

```
tools/pre-execute (waterfall)
  → 若 gate.kind === 'ask': approval.request()  →  allow / deny
  → 若最终 decision.kind === 'allow': checkGuards(exec)
  → 否则跳过 guards，直接按 decision 处理
```

也就是说 **approval 在 guards 之前**，guards 只在最终 allow 时运行。这条顺序不是靠 listener 注册顺序保证的，而是靠这行三元表达式的短路语义——即使把某个 guard 的注册提前，它也进不了 `decision.kind !== 'allow'` 的分支。

为什么必须这个顺序：

- `approval` 是**可重排的扩展策略**（谁来问、问什么），`guards` 是**单调的所有者策略**（任何情况下都不能做）。若 guards 先跑，一个 guard denial 就能让 approval 完全不被问到；但反过来，approval 拒绝后还跑 guards 只是在浪费同步检查，而且会把 approval 的 reason 覆盖成 guard 的 reason，让模型无法区分「人说不」和「策略不允许」。
- `ToolGuard` 的返回类型**故意没有 allow 分支**（锚点表 #61）。这不是省略，是把「listener 顺序不能把拒绝翻回许可」编码进类型。`checkGuards` 的实现也一致：`for` 双层循环，首个 denial 立即 `return`（锚点表 #60）。全局层先于 scope 链，所以全局 guard 的拒绝无法被 Agent 级 guard 覆盖。

`checkGuards` 不是事件，是**同步纯函数调用**。这点常被误解为「guard 也是一个 waterfall」——不是，它甚至连 dispatch mode 都没有。

### 3.10 必答 4：批量并发与失败聚合

`executeToolBatch()` 是唯一入口（锚点表 #63）。参数校验只有一条：`maxParallelToolCalls` 必须是正整数，否则 `RangeError`。

**并发模型**（锚点表 #64）：

```
while (next < planned.length) {
  const mode = pipeline.executionMode(first.exec).kind        // 每次重新分类
  const group = mode === 'parallel' ? planned.slice(next) : [first]
  const outcome = await runGroup(..., group, mode, signal)
  next += outcome.consumed
}
```

- **`parallel`**：从当前位置到末尾整段都进 pool（后续 call 在 `fillPool` 里再逐个重分类）。
- **`exclusive`**：单元素 group，天然成 barrier。

`runGroup()` 内部（锚点表 #65）：

- `fillPool()`：`while (!aborted && nextToStart < group.length && inFlight.size < maxParallel)`。每轮先 `startCall`（`prepare` + 可选 `dispatch`），再 `commitReady()`。
- **懒重分类**：`if (nextToStart > 0 && mode === 'parallel' && pipeline.executionMode(nextCall.exec).kind !== 'parallel') break`（锚点表 #66）。注释解释了为什么：registry 变更可以在排队期间把 call 变成 exclusive，必须形成 barrier。
- **并发默认值**：`DEFAULT_MAX_PARALLEL_TOOL_CALLS = 10`（锚点表 #67）。agent-loop 的 `maxParallelToolCalls` 是 `volatile` 配置，默认直接用这个常量。
- **模型顺序提交**：`commitReady()` 只沿**连续** slot 前进（`committed` 只在 `slots[committed]` 就绪时递增）。所以一个慢调用会让后面已完成的调用等待提交——这是刻意保证 `tool/result` 顺序与模型 call 顺序一致。

**失败聚合**分三层：

1. **单个 call 失败**：不聚合，变成一个 `isError: true` 的 `ToolExecutionResult`，batch 继续。这是常态。
2. **abort**：`fillPool` 停补，`Promise.race(inFlight)` 排空已启动项，然后对剩余 call 逐个 `settlement.skip()`（锚点表 #68）。`skip()` 合成 `{ isError: true, error: { name: 'AbortError', code: 'ABORTED_BEFORE_DISPATCH' } }` 并**也写 `tool/call` + `tool/result`**，这样重放时不会出现悬空 call（锚点表 #69）。
3. **调度器内部失败**（dispatch promise reject、commit 抛错）：`schedulerFailure` 记第一个错误，`fillPool` 停止补池，`catch` 里 `await Promise.allSettled(inFlight.values())` 排空，再抛（锚点表 #70）。外层 `executeToolBatch` 的 catch 把它包成 `ToolBatchExecutionError(error, settlement.result())`——**已提交的结果与 context 都保留在 `partial` 里**（锚点表 #71）。AgentLoop 拿到后会把 `partial.additionalContexts` 塞进下一步，然后抛 `error.cause`。

这个设计的语义是：**内部失败不丢弃已完成的工作**，但调用方必须自己修复缺失的日志结果（`ToolBatchExecutionError` 的 JSDoc 明说）。

结果聚合在 `BatchSettlement`（锚点表 #72）：`results[]` + `contexts[]`，`result()` 返回 `{ results, additionalContexts, concluded }`。`concluded` 来自任一结果的 `concludesTurn === true`，而 `concludesTurn` 由工具调用 `exec.concludeTurn()` 打标（prepare 时把 `concludingExecutions` WeakSet 注入 `base.concludeTurn`）。

**日志**：`start()` 写 `tool/call`（含 `turn`/`step`/`callId`/`name`/`arguments` 原文字符串），返回 `seq`；`commit()` 写 `tool/result`（含 `message`、可选 `error.info`、可选 `meta`），用 `sourceEventSeqs: [callSeq]` 建立因果关联（锚点表 #59）。注意 `start()` 在 `prepare` **之前**调用，所以被拒绝的调用也有 `tool/call`。

### 3.11 必答 5：spill 在哪一步介入

**在 `tools/post-execute` waterfall 里，而且是 `prepend: true` 的最外层**（锚点表 #73）。它是 post-execute 的一个**普通 listener**，不在 registry 里，也不在 `ToolExecutionPipeline` 里。

调用链（`spill-policy` 的 `apply()`，锚点表 #74）：

1. `const cap = config.maxInlineTokens; if (cap === undefined) return` —— **配置缺失就整个插件不生效**（锚点表 #75）。base bundle 设 `maxInlineTokens: 12500`。
2. listener 注册，`{ prepend: true }` —— 保证它在其它 post-execute listener 之前跑（锚点表 #73）。
3. `const decision = await next()` —— **先让下游决策**。spill 不改变决策的类型，只改 content。
4. 跳过条件（锚点表 #76）：非 `accept` / 决策带 `value`（替换值不能被裁剪，否则程序拿到的值与日志不一致）/ `exec.name === 'read'`（`read` 自带 offset/limit，裁剪会破坏它的语义）。
5. 纯文本 PTC 子调用跳过（`exec.parent !== undefined && !hasImages`）——文本子调用只在日志副本上裁剪，不阻塞程序值（锚点表 #77）。
6. `bound()`（锚点表 #78）：
   - `retainable(content)` —— 只处理 text/image 序列，其他 block 类型不碰。
   - 估算总 token；`<= maxTokens` 直接返回 `undefined`（不介入）（锚点表 #79）。
   - `ctx.get('spillStore')` 拿后端；没有就抛，被外层 catch 成「保留原内容」。
   - `spillStore.saveText({ owner, source: { kind:'tool', toolName, callId, label }, suggestedName: '${toolName}.txt', content: fullText(content) })`（锚点表 #80）。`fullText` 会把 image block 换成「可读附件路径 + read_image 提示」的文本，所以 spill 文件里的图片位置仍然可恢复。
   - `retainContent(content, maxTokens - reserved, price)` —— head/tail 各拿一半预算，text 可切、image 必须整块保留或整块丢弃（锚点表 #81）。
   - 拼 notice：head + `[...]` + tail + `formatSpillNotice(...)`（锚点表 #82）。notice 格式含 locator 与 retrievalHint。
   - 相邻 text block 合并，减少 framing 开销。
7. 任何异常 → `logger.warn` + `return undefined`（锚点表 #83）。**存储失败绝不让工具结果消失。**

还有一个**独立**的介入点：`tools/ptc-dispatch-log` waterfall（锚点表 #84）。PTC 子调用的**日志副本**在这里被裁剪，而程序拿到的 `value` 不受影响。这是 spill 唯一触及 PTC 的路径。

`SpillStore` 本身是能力 seam 的 Service Definition（锚点表 #85）：只有 `saveText`，没有 retention 策略、没有 result 替换、没有检索 API。`SpillRef` 携带 `locator` + `bytes` + `retrievalHint`（锚点表 #86）。

### 3.12 错误码与 `HarnessError`

所有工具相关错误都继承 `HarnessError`（`code` 是稳定的机器可路由标识，`name` 默认取子类构造名）（锚点表 #87）。`ToolExecutionResult.error.info` 只在 `error instanceof HarnessError` 时填（锚点表 #88）——别的错误在模型侧只有 message，没有 code。

| 错误类 | code | 产生点 | 后果 |
|---|---|---|---|
| `ToolCompositionError` | `INVALID_TOOL_COMPOSITION` | 注册冲突、inclusion 环、root 读 `ctx.tools` | 注册失败；批量里只失败该 call，`lookup()` 转成模型可读消息 |
| `ToolNotFoundError` | `UNKNOWN_TOOL` | `source.reject`、`capturedDefinition` 复核失败 | 拒绝或 dispatch 失败 |
| `ToolArgsError` | `INVALID_ARGS` | `defineTool` 的 `validate()` | 普通 error result |
| `ToolOutputError` | `INVALID_TOOL_OUTPUT` | `createSuccessResult`、`snapshotProjection` | 普通 error result |
| `ToolContextUnavailableError` | `TOOL_CONTEXT_UNAVAILABLE` | 工具 body 自查（如 bash 无 jobs 时调 `run_in_background`） | 普通 error result |
| `EnvironmentUnsupportedError` | `ENVIRONMENT_UNSUPPORTED` | `resolveCallEnvironment` | 拒绝（prepare 阶段） |
| `EnvironmentUnavailableError` | `ENVIRONMENT_UNAVAILABLE` | environment registry 缺位 | 普通 error result |
| `ToolRegistryUnavailableError` | `TOOL_REGISTRY_UNAVAILABLE` | `selectBaseRoot` 无可用 root | `execute`/`get`/`getAll`/prompt 装配整体抛 |
| `JsonSchemaError` | `UNSUPPORTED_SCHEMA` | schema 编译 | 注册失败 |
| `ToolBatchExecutionError` | 无 code（普通 `Error`） | 调度器内部失败 | 带 `partial` 结果后抛 |
| 非 HarnessError（如 `TypeError`） | 无 | 参数不可序列化、post-execute 决策自相矛盾 | `error.info` 缺省 |

两个**取消码**是 contract 持久化的一部分：`ABORTED`（body 已启动）与 `ABORTED_BEFORE_DISPATCH`（body 未启动）（锚点表 #89、#90）。这个区分让 replay/审计能判断「有没有可能产生副作用」。审批相关的三个码在 `error-codes.ts`，注释明确写「values are persisted contract」（锚点表 #91）。

### 3.13 native 与 PTC：两套注册面，一个 pipeline

两者都 `implements ToolRegistry`，都通过 `setRoot()` 挂载，区别在**entry 的数量与查询语义**：

| 维度 | `NativeToolRegistry` | `PtcToolRegistry` |
|---|---|---|
| entry 数 | 每个可见工具一个 entry | **一个** `run_code` |
| `get(name)` | 解析该 scope 的注册 | 只返回 `name === 'run_code'` 的那个，其余 `undefined` |
| `getAll()` | 全部可见工具 | `[run_code]` |
| 注册去向 | 就是 entry | 变成 **binding**，不 `get` 不到 |
| 子调用调度 | batch 直接跑 | 自己的 scheduler 跑，但用**同一个** `ToolExecutionPipeline` |
| prompt | `ToolSchema[]` 逐条声明 | `run_code` + 生成的 TS SDK 声明 |
| 源码 | [native-registry.ts:12-34](../../../deepseek-harness/packages/core/tools/src/native-registry.ts#L12-L34)（锚点表 #92） | [ptc/index.ts:43-210](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L43-L210)（锚点表 #93） |

`NativeToolRegistry` 只是 `ToolEntries` 的薄包装（锚点表 #94）。`PtcToolRegistry` 的 `get`/`getAll` 是硬编码的（`name === this.entry.name ? this.entry : undefined` / `[this.entry]`），所以 `ctx.tools.getAll()` 在 PTC root 下就是 `[run_code]`。

PTC 的关键机制是 **binding 与 step 的 pin 关系**（锚点表 #95、#96）：`bindings(scope, toolStep)` 在没有 `toolStep` 时实时解析，有 `toolStep` 时**首次查询就把 bindings 快照进 `WeakMap<ToolStep, ...>`**。这样同一 step 的 SDK 声明与 program 调用永远一致——SDK 里出现的名字一定能调，没出现的调不到。

PTC 的子调用走 `createRunCodeTransport()` 返回的 `run_code` 定义（锚点表 #97）。它的 scheduler 与 native batch **语义对齐但实现独立**：同样的懒重分类、同样的「ordered prepare 在单条 driver lane 内、只有 body 并行」、同样的 head-of-line 提交。子调用产生两个事件：`tool/ptc-dispatch-start` 与 `tool/ptc-dispatch`（锚点表 #98、#99），并且日志副本经过 `tools/ptc-dispatch-log` waterfall 才落盘（锚点表 #84）。

base bundle 默认挂 native、ptc 行 `disabled: true`（锚点表 #100）。`AgentToolRegistry` 是第三种：它继承 `NativeToolRegistry` 并用 `WeakMap<ScopeKey, Set<string>>` 记录「哪些 Agent 能看到哪些工具」（锚点表 #101）。它的 unscoped 视图列出全部注册，所以 `restrict`/`toolOrder` 能在 Agent 见到工具之前就命名它。

### 3.14 三个工具样板

#### `tool-bash`：最复杂的样板（环境绑定 + 沙箱升级 + job）

- 插件面：`name = 'tool-bash'`、`inject = ['tools', 'shell', 'systemPrompt', 'shellEnv', 'workingDirectory']`（[bash/index.ts:41-42](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L41-L42)）。
- 定义工厂：`bashTool(jobs)` 是个**闭包**，因为 schema 随 `jobs` 是否存在而变（有无 `run_in_background`）（锚点表 #102）。
- `defineTool` 调用（锚点表 #103）：`parameters` 里 `description`/`command` 必填，`timeoutMs`/`workdir` 可选，`run_in_background` 与沙箱升级字段**条件展开**。
- `output.schema` 是 `oneOf`：background / promoted / foreground 三种结果形状（锚点表 #104）。`render` 按 `kind` 分支渲染，`presentationMeta` 只带 `cwd`。
- `environment: 'bound'`（锚点表 #105）—— bash 可以在远端环境跑。
- `execute`（锚点表 #106）：先看 `exec.environment`，非本地走 `executeInEnvironment`；否则解析 sandbox policy、解析 workdir、收集 `shellEnv`、构造 `ShellExecRequest`，然后按 `run_in_background` / jobs-promoted / 纯前景三条路径分派。
- 注册（锚点表 #107）：无 jobs registry 时注册前景版并 `return`；有则先注册前景版占位，再 `ctx.inject(['jobs'], ...)` 时换成 job 版，jobs 卸载时换回。**同一个插件在不同组合下注册不同 schema**，这是「注册是 effect」最直观的例子。
- 提示词：`tool:bash` section 是**独立注册**的，不通过 `guidance`（锚点表 #108）。所以 bash 被 restrict 掉时，这段提示词仍然在——`README` 的 known limitations 明确记了这一点。

#### `tool-fs` 的 `read`：标准样板（guidance + 并发安全 + 结构化输出）

- `applyReadTool()`（锚点表 #109）：`ctx.tools.register(defineTool({...}))` 一行完成注册。
- `guidance`（锚点表 #110）：带 `order: 'TOOL_READ'`、`text`、`retirement`。所以 read 被 restrict 掉时这段提示词消失。
- `output.schema` 是结构化对象（`path`/`offset`/`lines[{number,text}]`/`totalLines`）（锚点表 #111），`render` 把它转成 `<path>...</path>` 信封文本。
- `presentationMeta` 把同一个结构化窗口投影进持久化 `meta`（锚点表 #112）。注释说明了为什么必须这样做：模型侧只有文本，行号/语言信息无法从文本恢复，UI 重放要靠 meta。
- `isConcurrencySafe: () => true`（锚点表 #113）：read 是纯读，可以并行。
- `environment: 'bound'`（锚点表 #114）。
- `execute`（锚点表 #115）：解析参数 → `selection.files(exec)` 拿环境文件句柄 → `resolveRegularReadTarget` 一次 stat 同时解决「不存在/类型/大小/版本」→ 大文件流式读 → `buildWindow` 开窗 → `ctx.emit('fs/observed', ...)`。
- `presentResult` 从 `result.meta` 反解结构化数据，解析失败返回 `undefined` 走通用卡片（锚点表 #116）。这是「重放安全」的直接体现。

`tool-fs` 的插件入口 `apply()` 还演示了**组合条件注册**：`read_image` 要 `ctx.inject(['attachments'], ...)` 才注册（锚点表 #117）。

#### `tool-str-replace-editor`：最小样板（纯字符串输出 + 无 guidance）

- `registerStrReplaceEditor()`（锚点表 #118）：一个 `defineTool`，`parameters` 是全 flat 的（`command`/`path`/`file_text`/`insert_line`/`new_str`/`old_str`/`view_range`），用 `oneOf: [{type:'string'},{type:'null'}]` 表达「这些参数对不同 command 才必填」。
- `output.schema: { type: 'string' }`（锚点表 #119）—— 输出就是一段文本，`render` 是一行 `[{ type:'text', text: value }]`。这是最简单的合法 output 契约。
- `execute`（锚点表 #120）：按 `command` 四分支（view/create/str_replace/insert），每支走自己的实现。
- `presentCall`（锚点表 #121）—— 只有 call-time presenter，没有 `presentResult`。因为结果是文本，通用卡片足够。
- 没有 `guidance`、没有 `isConcurrencySafe`、没有 `environment`（默认本地）、没有 `timeoutMs`。**默认值全走 fail-closed**：非并发安全、只能本地、无超时。

### 3.15 必答 1 的完整答案：从 `register()` 到被调用的七次转换

| # | 转换 | 位置（见锚点表） | 说明 |
|---|---|---|---|
| 1 | `defineTool(options)` → `ToolDefinition` | #18 | 编译 parameters/output schema，装 presentation 软校验包装 |
| 2 | `ToolDefinition` → `ToolLayer.tools` 条目 | #4/#7 | `assertToolDefinition` + 冲突探测 + `layers.effect` |
| 3 | 条目 → root 的 `ToolSource` 视图 | #9 | `setRoot` 时 `root.include(this.registrations)` |
| 4 | root 视图 → `ToolStep.declarations` | #29 | 每步 `ToolStep.capture(tools, agent)` |
| 5 | `ToolStep.declarations` → `ToolSchema[]` | #15/#31 | `projectToolSchema(definition, false)`，只留四字段 |
| 6 | `ToolSchema[]` → prompt 的有序列表 | #30 | `systemPrompt.tools(provider)` → `orderTools(collected, toolOrder, knownNames)` |
| 7 | 模型 `tool_call` → `ToolExecutionInput` | #63 | `parseArguments`（非法 JSON 保留原文）+ `toolStep` 注入 |
| 8 | `ToolExecutionInput` → `ToolExecution` | #37 | 快照参数、冻结、分配 token、捕获回调 |
| 9 | `ToolExecution` → `ToolExecutionResult` | #21/#22 | 三段 waterfall + finalize |
| 10 | `ToolExecutionResult` → Session `tool/result` | #59 | `createToolResultMessage` + `append` |

第 5 步是关键的「信息丢失」点：`ToolDefinition` 上的 11 个可选字段只有 4 个能过桥。任何让模型知道的额外信息都必须放进 `description` 或 `parameters` 的描述里——这也是 `contracts.ts` 里 `guidance` 的 JSDoc 反复强调「新工具别用 guidance」的原因。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `ToolsService` | [`packages/core/tools/src/index.ts:113`](../../../deepseek-harness/packages/core/tools/src/index.ts#L113) | 工具注册服务，`extends Service implements ToolRegistry`，挂成 `ctx.tools` |
| 2 | `ToolRegistry` | [`packages/core/tools/src/registry.ts:17`](../../../deepseek-harness/packages/core/tools/src/registry.ts#L17) | 注册面接口：register/include/get/getAll，无批量执行 |
| 3 | `ToolLayer` | [`packages/core/tools/src/index.ts:55`](../../../deepseek-harness/packages/core/tools/src/index.ts#L55) | 一个 scope 的完整贡献：tools + includes + restrictions |
| 4 | `register` | [`packages/core/tools/src/index.ts:168`](../../../deepseek-harness/packages/core/tools/src/index.ts#L168) | `ctx.tools.register()` 入口，冲突探测 + effect 注册 |
| 5 | `assertToolDefinition` | [`packages/core/tools/src/entries.ts:40`](../../../deepseek-harness/packages/core/tools/src/entries.ts#L40) | 注册前校验 output/timeoutMs，无条件拒绝 `run_code` |
| 6 | `findToolCandidate` | [`packages/core/tools/src/entries.ts:93`](../../../deepseek-harness/packages/core/tools/src/entries.ts#L93) | 在本层 includes 里找同名定义，用于注册冲突探测 |
| 7 | `effect` | [`packages/core/tools/src/index.ts:177`](../../../deepseek-harness/packages/core/tools/src/index.ts#L177) | 无 guidance 的注册：`layer.tools.insert` 的 effect |
| 8 | `guidanceTools` | [`packages/core/tools/src/index.ts:136`](../../../deepseek-harness/packages/core/tools/src/index.ts#L136) | 按 section 名分组的工具表，guidance 渲染的数据源 |
| 9 | `registrations` | [`packages/core/tools/src/index.ts:138`](../../../deepseek-harness/packages/core/tools/src/index.ts#L138) | 交给 root include 的 ToolSource，每次查询回调本服务 |
| 10 | `setRoot` | [`packages/core/tools/src/index.ts:435`](../../../deepseek-harness/packages/core/tools/src/index.ts#L435) | 选定 scope 的 root；探一次 getAll 后回滚或提交 |
| 11 | `selectBaseRoot` | [`packages/core/tools/src/index.ts:481`](../../../deepseek-harness/packages/core/tools/src/index.ts#L481) | 沿 scope 链找最近的 root；缺失/卸载抛 TOOL_REGISTRY_UNAVAILABLE |
| 12 | `ToolRegistryUnavailableError` | [`packages/core/tools/src/registry.ts:106`](../../../deepseek-harness/packages/core/tools/src/registry.ts#L106) | root 缺位错误，lookup/execute/prompt 都抛它 |
| 13 | `ToolDefinition` | [`packages/core/tools/src/contracts.ts:57`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L57) | 注册的完整定义：schema + output + execute + 可选回调 |
| 14 | `ToolSchema` | [`packages/llm/llm/src/types.ts:517`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L517) | 模型可见四字段：name/description/parameters/deferLoading |
| 15 | `projectToolSchema` | [`packages/core/tools/src/schema.ts:647`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L647) | 白名单投影，只取 name/description/parameters/deferLoading |
| 16 | `parameterSchemaSpecToJsonSchema` | [`packages/core/tools/src/schema.ts:450`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L450) | 把 DSL 编译成隐式开放的对象根 JSON Schema |
| 17 | `valueSchemaSpecToJsonSchema` | [`packages/core/tools/src/schema.ts:439`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L439) | 把 DSL 编译成输出 schema |
| 18 | `defineTool` | [`packages/core/tools/src/schema.ts:559`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L559) | 建定义：定义时编译两份 schema，装软/硬校验包装 |
| 19 | `validateArgs` | [`packages/core/tools/src/schema.ts:479`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L479) | 对参数 schema 做一次 walk，返回路径化违规列表 |
| 20 | `ToolArgsError` | [`packages/core/tools/src/schema.ts:462`](../../../deepseek-harness/packages/core/tools/src/schema.ts#L462) | 参数违规，code `INVALID_ARGS` |
| 21 | `complete` | [`packages/core/tools/src/pipeline.ts:471`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L471) | 第三段入口；final-result 直接 finish，post-result 走 post-execute |
| 22 | `postExecute` | [`packages/core/tools/src/pipeline.ts:622`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L622) | `tools/post-execute` waterfall 的派发点（exit_anchor） |
| 23 | `prepare` | [`packages/core/tools/src/pipeline.ts:305`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L305) | 第一段：快照 → 拒绝 → pre-execute → approval → guards |
| 24 | `dispatch` | [`packages/core/tools/src/pipeline.ts:421`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L421) | 第二段：`tools/execute` waterfall + 归一化 + 延迟 context |
| 25 | `get` | [`packages/core/tools/src/index.ts:373`](../../../deepseek-harness/packages/core/tools/src/index.ts#L373) | 按 scope 解析 root 的一个 entry |
| 26 | `getAll` | [`packages/core/tools/src/index.ts:387`](../../../deepseek-harness/packages/core/tools/src/index.ts#L387) | 按 scope 列出 root 的 entries，`resolveToolList` 查冲突 |
| 27 | `registered` | [`packages/core/tools/src/index.ts:347`](../../../deepseek-harness/packages/core/tools/src/index.ts#L347) | 本层链的解析结果，guidance 可见性判定用它 |
| 28 | `ToolStep` | [`packages/core/tools/src/step.ts:15`](../../../deepseek-harness/packages/core/tools/src/step.ts#L15) | 一个模型步声明的条目快照 |
| 29 | `capture` | [`packages/core/tools/src/step.ts:30`](../../../deepseek-harness/packages/core/tools/src/step.ts#L30) | `resolveToolList(tools.getAll(agent))` |
| 30 | `systemPrompt.tools` | [`packages/core/tools/src/index.ts:145`](../../../deepseek-harness/packages/core/tools/src/index.ts#L145) | ToolsService 构造时注册的 schema provider |
| 31 | `schemas` | [`packages/core/tools/src/index.ts:150`](../../../deepseek-harness/packages/core/tools/src/index.ts#L150) | `declared.map(d => projectToolSchema(d, false))` |
| 32 | `declares` | [`packages/core/tools/src/step.ts:44`](../../../deepseek-harness/packages/core/tools/src/step.ts#L44) | 同一性比较：`entries.get(name) === definition` |
| 33 | `execute` | [`packages/core/tools/src/index.ts:556`](../../../deepseek-harness/packages/core/tools/src/index.ts#L556) | 批量入口：selectRoot + new pipeline + executeToolBatch |
| 34 | `get` | [`packages/core/tools/src/index.ts:559`](../../../deepseek-harness/packages/core/tools/src/index.ts#L559) | pipeline 的 source.get：root 查找 + toolStep 准入 |
| 35 | `reject` | [`packages/core/tools/src/index.ts:563`](../../../deepseek-harness/packages/core/tools/src/index.ts#L563) | 执行前拒绝：注册过但 root 不直接提供 |
| 36 | `waterfall` | [`packages/core/tools/src/pipeline.ts:314`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L314) | `tools/pre-execute` 派发点 |
| 37 | `createExecution` | [`packages/core/tools/src/pipeline.ts:182`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L182) | 同步准备：token、参数快照、拒绝、回调捕获、环境解析 |
| 38 | `lookup` | [`packages/core/tools/src/pipeline.ts:114`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L114) | 包住 source 调用，把 ToolCompositionError 转成模型可读消息 |
| 39 | `snapshotJsonValue` | [`packages/core/tools/src/pipeline.ts:210`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L210) | 参数无损快照；失败抛 TypeError |
| 40 | `resolveCallEnvironment` | [`packages/core/tools/src/pipeline.ts:283`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L283) | 在 pre-execute 前绑定环境目标 |
| 41 | `toolErrorResult` | [`packages/core/tools/src/pipeline.ts:840`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L840) | 任何错误 → `{ isError, content:[text], error:{message, info?} }` |
| 42 | `toolAbortedBeforeDispatchResult` | [`packages/core/tools/src/pipeline.ts:902`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L902) | canonical 取消结果，code `ABORTED_BEFORE_DISPATCH` |
| 43 | `scopeTarget` | [`packages/core/scope/src/index.ts:170`](../../../deepseek-harness/packages/core/scope/src/index.ts#L170) | 带 scope 过滤的 dispatch receiver，所有工具事件都用它 |
| 44 | `serviceAsk` | [`packages/core/tools/src/pipeline.ts:568`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L568) | ask → approval 的分支解析，非事件 |
| 45 | `request` | [`packages/interaction/user-approval/src/index.ts:243`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L243) | 审批服务入口，写 approval/asked + approval/decided |
| 46 | `approvalDenial` | [`packages/core/tools/src/pipeline.ts:799`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L799) | 非 grant 统一包成 `{ kind:'deny', info:{ name:'ApprovalError', code } }` |
| 47 | `checkGuards` | [`packages/core/tools/src/pipeline.ts:328`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328) | 这一行三元表达式确定 approval 先于 guards |
| 48 | `waterfall` | [`packages/core/tools/src/pipeline.ts:425`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L425) | `tools/execute` 派发点 |
| 49 | `dispatchToolBody` | [`packages/core/tools/src/pipeline.ts:378`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L378) | 信号融合 + 定义复核 + body 调用 |
| 50 | `fuseToolSignals` | [`packages/core/tools/src/pipeline.ts:858`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L858) | 调用方信号与 wrapper 信号的 dispatch 作用域融合 |
| 51 | `createSuccessResult` | [`packages/core/tools/src/pipeline.ts:671`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L671) | 快照 → output.schema 校验 → render → presentationMeta |
| 52 | `cancellationErrorResult` | [`packages/core/tools/src/pipeline.ts:819`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L819) | 未分类取消 → 保留 message 但打 ABORTED 身份 |
| 53 | `normalizeDispatchResult` | [`packages/core/tools/src/pipeline.ts:704`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L704) | wrapper 自造结果重新过 output 契约 |
| 54 | `contentProjectors` | [`packages/core/tools/src/pipeline.ts:160`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L160) | projectContent 的 WeakMap，跑一次即删 |
| 55 | `tools/post-execute` | [`packages/core/tools/src/pipeline.ts:624`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L624) | post-execute 的 waterfall 派发行（carrier + 事件名），契约中的 exit 派发点 |
| 56 | `applyFinalContent` | [`packages/core/tools/src/pipeline.ts:527`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L527) | finalizeContent 的唯一调用点 |
| 57 | `finish` | [`packages/core/tools/src/pipeline.ts:509`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L509) | 两次 materialize + finalizeContent + notify |
| 58 | `notifyResult` | [`packages/core/tools/src/pipeline.ts:535`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L535) | freeze exec、emit tools/result、逐个隔离 observer 失败 |
| 59 | `BatchSettlement` | [`packages/core/tools/src/batch.ts:237`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L237) | 结果与 context 聚合，写 tool/call 与 tool/result |
| 60 | `checkGuards` | [`packages/core/tools/src/index.ts:592`](../../../deepseek-harness/packages/core/tools/src/index.ts#L592) | 同步 for 循环，global 层 → scope 链，首个 denial 即返回 |
| 61 | `ToolGuard` | [`packages/core/tools/src/contracts.ts:517`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L517) | 返回 string/denial/undefined，类型上无 allow 分支 |
| 62 | `checkGuards` | [`packages/core/tools/src/pipeline.ts:328`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L328) | （同上，三元表达式）guard 只在 allow 后运行 |
| 63 | `executeToolBatch` | [`packages/core/tools/src/batch.ts:54`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L54) | 批量调度唯一入口 |
| 64 | `executionMode` | [`packages/core/tools/src/pipeline.ts:170`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L170) | 并发分类，只有严格 true 为 parallel，其余 fail-closed |
| 65 | `runGroup` | [`packages/core/tools/src/batch.ts:117`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L117) | exclusive barrier 或 bounded rolling pool |
| 66 | `executionMode` | [`packages/core/tools/src/batch.ts:192`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L192) | 懒重分类：排队期间变 exclusive 就 break 形成 barrier |
| 67 | `DEFAULT_MAX_PARALLEL_TOOL_CALLS` | [`packages/core/tools/src/batch.ts:24`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L24) | 默认 10 |
| 68 | `skip` | [`packages/core/tools/src/batch.ts:271`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L271) | abort 后为未启动 call 合成 ABORTED_BEFORE_DISPATCH 结果 |
| 69 | `start` | [`packages/core/tools/src/batch.ts:243`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L243) | 写 `tool/call`，返回 seq 供 result 引用 |
| 70 | `allSettled` | [`packages/core/tools/src/batch.ts:221`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L221) | 调度失败后排空 in-flight 再抛 |
| 71 | `ToolBatchExecutionError` | [`packages/core/tools/src/registry.ts:98`](../../../deepseek-harness/packages/core/tools/src/registry.ts#L98) | 携带 partial 结果与 context 的内部失败 |
| 72 | `result` | [`packages/core/tools/src/batch.ts:282`](../../../deepseek-harness/packages/core/tools/src/batch.ts#L282) | 返回 `{ results, additionalContexts, concluded }` |
| 73 | `tools/post-execute` | [`packages/spill/spill-policy/src/index.ts:134`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L134) | spill 的介入点，`{ prepend: true }` |
| 74 | `apply` | [`packages/spill/spill-policy/src/index.ts:49`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L49) | spill 插件入口 |
| 75 | `maxInlineTokens` | [`packages/spill/spill-policy/src/index.ts:51`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L51) | 配置缺失则整个策略不生效 |
| 76 | `read` | [`packages/spill/spill-policy/src/index.ts:136`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L136) | 跳过条件：非 accept / 有 value / 工具名是 read |
| 77 | `parent` | [`packages/spill/spill-policy/src/index.ts:140`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L140) | 纯文本 PTC 子调用跳过（只处理图片子调用） |
| 78 | `bound` | [`packages/spill/spill-policy/src/index.ts:92`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L92) | 裁剪主函数：估算 → 存盘 → 保留 head/tail → 拼 notice |
| 79 | `reduce` | [`packages/spill/spill-policy/src/index.ts:99`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L99) | 总量不超 maxTokens 就不介入 |
| 80 | `saveText` | [`packages/spill/spill-policy/src/index.ts:104`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L104) | 调后端持久化全文 |
| 81 | `retainContent` | [`packages/spill/spill-policy/src/retention.ts:48`](../../../deepseek-harness/packages/spill/spill-policy/src/retention.ts#L48) | head/tail 各半预算，text 可切、image 整块 |
| 82 | `formatSpillNotice` | [`packages/spill/spill-policy/src/notice.ts:21`](../../../deepseek-harness/packages/spill/spill-policy/src/notice.ts#L21) | 生成 omitted bytes + locator + retrievalHint 的 notice |
| 83 | `logger.warn` | [`packages/spill/spill-policy/src/index.ts:129`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L129) | 恢复失败只警告，保留原内容 |
| 84 | `tools/ptc-dispatch-log` | [`packages/spill/spill-policy/src/index.ts:153`](../../../deepseek-harness/packages/spill/spill-policy/src/index.ts#L153) | PTC 子调用日志副本的裁剪点 |
| 85 | `SpillStore` | [`packages/spill/spill/src/index.ts:45`](../../../deepseek-harness/packages/spill/spill/src/index.ts#L45) | 能力 seam 的 Service Definition，只有 saveText |
| 86 | `SpillRef` | [`packages/spill/spill/src/types.ts:76`](../../../deepseek-harness/packages/spill/spill/src/types.ts#L76) | locator + bytes + retrievalHint |
| 87 | `HarnessError` | [`packages/util/error/src/index.ts:13`](../../../deepseek-harness/packages/util/error/src/index.ts#L13) | 稳定 code + cause 链的基类 |
| 88 | `errorInfo` | [`packages/core/tools/src/pipeline.ts:790`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L790) | 只对 HarnessError 提取 `{ name, code }` |
| 89 | `TOOL_ABORTED` | [`packages/core/tools/src/contracts.ts:370`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L370) | body 已启动的取消码 |
| 90 | `TOOL_ABORTED_BEFORE_DISPATCH` | [`packages/core/tools/src/contracts.ts:373`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L373) | body 未启动的取消码 |
| 91 | `APPROVAL_REJECTED` | [`packages/core/tools/src/error-codes.ts:12`](../../../deepseek-harness/packages/core/tools/src/error-codes.ts#L12) | 用户拒绝码（持久化契约） |
| 92 | `NativeToolRegistry` | [`packages/core/tools/src/native-registry.ts:12`](../../../deepseek-harness/packages/core/tools/src/native-registry.ts#L12) | 每个可见工具都是一个 entry |
| 93 | `PtcToolRegistry` | [`packages/core/tool-registry-ptc/src/index.ts:43`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/index.ts#L43) | 只有一个 program entry，其余是 binding |
| 94 | `ToolEntries` | [`packages/core/tools/src/entries.ts:175`](../../../deepseek-harness/packages/core/tools/src/entries.ts#L175) | 无 scope 的注册/包含实现，native 与 ptc 共用 |
| 95 | `bindings` | [`packages/core/tool-registry-ptc/src/index.ts:119`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/index.ts#L119) | 有 toolStep 时用 pin 住的快照，否则实时解析 |
| 96 | `declaredBindings` | [`packages/core/tool-registry-ptc/src/index.ts:202`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/index.ts#L202) | `WeakMap<ToolStep, Map<name, definition>>` 的首次查询快照 |
| 97 | `createRunCodeTransport` | [`packages/core/tool-registry-ptc/src/ptc.ts:285`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/ptc.ts#L285) | run_code 定义与子调用调度器 |
| 98 | `tool/ptc-dispatch-start` | [`packages/core/tool-registry-ptc/src/ptc.ts:637`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/ptc.ts#L637) | 子调用开始事件 |
| 99 | `tool/ptc-dispatch` | [`packages/core/tool-registry-ptc/src/ptc.ts:610`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/ptc.ts#L610) | 子调用落账事件（含裁剪后的日志副本） |
| 100 | `disabled` | [`packages/bundle/base/cordis.patch.yml:547`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L547) | base 默认挂 native，ptc 行禁用 |
| 101 | `AgentToolRegistry` | [`packages/core/tools/src/agent-tools.ts:16`](../../../deepseek-harness/packages/core/tools/src/agent-tools.ts#L16) | per-Agent 可见集合，WeakMap 存储 |
| 102 | `bashTool` | [`packages/shell/tool-bash/src/index.ts:381`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L381) | 闭包工厂，schema 随 jobs 存在与否变化 |
| 103 | `defineTool` | [`packages/shell/tool-bash/src/index.ts:489`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L489) | bash 的定义调用点 |
| 104 | `oneOf` | [`packages/shell/tool-bash/src/index.ts:526`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L526) | output.schema 的三种结果形状 |
| 105 | `environment` | [`packages/shell/tool-bash/src/index.ts:600`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L600) | `'bound'`，可在远端环境执行 |
| 106 | `execute` | [`packages/shell/tool-bash/src/index.ts:601`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L601) | 本地/远端分派 + 前景/后台/job 三条路径 |
| 107 | `register` | [`packages/shell/tool-bash/src/index.ts:665`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L665) | 无 jobs 时注册前景版并 return |
| 108 | `systemPrompt.section` | [`packages/shell/tool-bash/src/index.ts:320`](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L320) | bash 的提示词独立注册，不随 restrict 消失 |
| 109 | `applyReadTool` | [`packages/fs/tool-fs/src/read.ts:70`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L70) | read 的注册函数 |
| 110 | `guidance` | [`packages/fs/tool-fs/src/read.ts:73`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L73) | read 的 guidance（TOOL_READ order + retirement） |
| 111 | `render` | [`packages/fs/tool-fs/src/read.ts:106`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L106) | 结构化输出 → `<path>` 信封文本 |
| 112 | `presentationMeta` | [`packages/fs/tool-fs/src/read.ts:123`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L123) | 结构化窗口投影进持久化 meta |
| 113 | `isConcurrencySafe` | [`packages/fs/tool-fs/src/read.ts:135`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L135) | 纯读，恒 true |
| 114 | `environment` | [`packages/fs/tool-fs/src/read.ts:136`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L136) | `'bound'` |
| 115 | `execute` | [`packages/fs/tool-fs/src/read.ts:137`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L137) | 单次 stat + 流式读 + 开窗 + fs/observed |
| 116 | `presentResult` | [`packages/fs/tool-fs/src/read.ts:174`](../../../deepseek-harness/packages/fs/tool-fs/src/read.ts#L174) | 从 meta 反解，失败降级通用卡片 |
| 117 | `inject` | [`packages/fs/tool-fs/src/index.ts:102`](../../../deepseek-harness/packages/fs/tool-fs/src/index.ts#L102) | read_image 只在有 attachments 时注册 |
| 118 | `registerStrReplaceEditor` | [`packages/fs/tool-str-replace-editor/src/index.ts:432`](../../../deepseek-harness/packages/fs/tool-str-replace-editor/src/index.ts#L432) | 最小样板注册函数 |
| 119 | `schema` | [`packages/fs/tool-str-replace-editor/src/index.ts:474`](../../../deepseek-harness/packages/fs/tool-str-replace-editor/src/index.ts#L474) | 输出 schema 是 `{ type: 'string' }` |
| 120 | `execute` | [`packages/fs/tool-str-replace-editor/src/index.ts:477`](../../../deepseek-harness/packages/fs/tool-str-replace-editor/src/index.ts#L477) | 按 command 四分支 |
| 121 | `presentCall` | [`packages/fs/tool-str-replace-editor/src/index.ts:503`](../../../deepseek-harness/packages/fs/tool-str-replace-editor/src/index.ts#L503) | 只有 call-time presenter |
| 122 | `SystemPrompt` | [`packages/core/system-prompt/src/index.ts:488`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L488) | 提示词装配服务（FLOW-07 入口） |
| 123 | `orderTools` | [`packages/core/system-prompt/src/index.ts:284`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L284) | 按 toolOrder 排序，校验未知名 |
| 124 | `ApprovalService` | [`packages/interaction/user-approval/src/index.ts:168`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L168) | 审批服务（FLOW-13 入口） |
| 125 | `ToolExecutionPipeline` | [`packages/core/tools/src/pipeline.ts:88`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L88) | 三段共享管道（FLOW-03 交接点） |
| 126 | `ToolStep.capture` | [`packages/core/agent-loop/src/agent.ts:295`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L295) | AgentLoop 每步冻结条目集 |
| 127 | `tools.execute` | [`packages/core/agent-loop/src/agent.ts:572`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L572) | 模型 tool_call 交给工具管道的调用点 |
| 128 | `pre-execute` | [`packages/core/tools/src/events.ts:18`](../../../deepseek-harness/packages/core/tools/src/events.ts#L18) | 事件声明与 `@mode waterfall` |
| 129 | `tools/execute` | [`packages/core/tools/src/events.ts:29`](../../../deepseek-harness/packages/core/tools/src/events.ts#L29) | around-dispatch 事件声明 |
| 130 | `tools/post-execute` | [`packages/core/tools/src/events.ts:41`](../../../deepseek-harness/packages/core/tools/src/events.ts#L41) | 结果改写事件声明 |
| 131 | `tools/result` | [`packages/core/tools/src/events.ts:49`](../../../deepseek-harness/packages/core/tools/src/events.ts#L49) | `@mode emit` 的终态观察点 |
| 132 | `tools/change` | [`packages/core/tools/src/events.ts:64`](../../../deepseek-harness/packages/core/tools/src/events.ts#L64) | 注册/包含/限制/root 变更通知 |
| 133 | `PreToolDecision` | [`packages/core/tools/src/contracts.ts:481`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L481) | allow/deny/cancel/ask 四分支 |
| 134 | `PostToolDecision` | [`packages/core/tools/src/contracts.ts:492`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L492) | accept(content\|value)/block |
| 135 | `ToolRestriction` | [`packages/core/tools/src/contracts.ts:502`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L502) | allow/deny 掩码 |
| 136 | `ToolCallView` | [`packages/core/tools/src/presentation.ts:46`](../../../deepseek-harness/packages/core/tools/src/presentation.ts#L46) | generic/terminal/diff 三种调用卡 |
| 137 | `ToolResultView` | [`packages/core/tools/src/presentation.ts:140`](../../../deepseek-harness/packages/core/tools/src/presentation.ts#L140) | 六种结果卡 |
| 138 | `restrict` | [`packages/core/tools/src/index.ts:273`](../../../deepseek-harness/packages/core/tools/src/index.ts#L273) | 继承工具的 allow/deny 掩码，仅 scoped context 可调 |
| 139 | `include` | [`packages/core/tools/src/index.ts:224`](../../../deepseek-harness/packages/core/tools/src/index.ts#L224) | 包含另一个 registry，注册冲突预检 |
| 140 | `setEnvironments` | [`packages/core/tools/src/index.ts:512`](../../../deepseek-harness/packages/core/tools/src/index.ts#L512) | 选择环境 registry，让派生化 entry 参与查找 |
| 141 | `mountRoot` | [`packages/core/tool-registry-ptc/src/index.ts:174`](../../../deepseek-harness/packages/core/tool-registry-ptc/src/index.ts#L174) | PTC root 挂载 + 两个 prompt section |
| 142 | `apply` | [`packages/core/tool-registry-native/src/index.ts:18`](../../../deepseek-harness/packages/core/tool-registry-native/src/index.ts#L18) | native root 挂载：`ctx.tools.setRoot(new NativeToolRegistry())` |
| 143 | `TOOL_TIMEOUT` | [`packages/guard/timeout-policy/src/index.ts:25`](../../../deepseek-harness/packages/guard/timeout-policy/src/index.ts#L25) | `tools/execute` wrapper 的超时码 |
| 144 | `apply` | [`packages/guard/timeout-policy/src/index.ts:55`](../../../deepseek-harness/packages/guard/timeout-policy/src/index.ts#L55) | timeout wrapper：换 signal、next、按 code 判定 |
| 145 | `deferContext` | [`packages/core/tools/src/contracts.ts:357`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L357) | 工具延迟上下文通道（ToolRunContext 成员） |
| 146 | `concludeTurn` | [`packages/core/tools/src/contracts.ts:366`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L366) | 标记本 turn 结束，经 concluded 汇总 |

> 注：锚点表中 #22 是 `postExecute()` 的入口签名行（front-matter 的 exit_anchor），#55 是同函数内 `tools/post-execute` 的实际派发行（契约点名的 [`pipeline.ts:624`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L624)）；#60 是 `checkGuards` 的实现行。
>
> #122–#146 是衔接点与配套符号（`SystemPrompt`、`ApprovalService`、`ToolExecutionPipeline`、事件声明、决策类型、PTC 子事件、timeout wrapper 等），供第 2/3.13/6 节的图与文字引用；未逐条编号进正文，避免重复。

## 5. 边界说明

**在本流程内**：注册面（`ToolsService` / `ToolRegistry` / `NativeToolRegistry` / `PtcToolRegistry` / `AgentToolRegistry` / `ToolEntries`）、scope 与 root 的选择语义、`ToolStep` 的冻结语义、`ToolExecutionPipeline` 的三段与结果归一化、`executeToolBatch` 的调度与结果聚合、`tool/call` 与 `tool/result` 的写入、错误码与 `HarnessError` 身份、spill 作为 post-execute listener 的介入点与裁剪算法、三个工具样板的实现路径。

**不在本流程内**（按 scope_out）：

- **seam provider 内部**：`ctx.shell`、`ctx.fs`、`ctx.subprocess` 的具体实现（本地 vs 远端、沙箱如何落实）属于 FLOW-08。本文只到 `exec.environment` 的分派边界与 `ShellExecRequest` 的构造。
- **审批策略细节**：`ApprovalPolicy`（`ask`/`never`）、`decide()` 的选择逻辑、`approval/asked`+`approval/decided` 的审计格式、UI 如何呈现审批卡，属于 FLOW-13。本文只到 `serviceAsk()` 的四分支映射。
- **prompt 装配**：`SystemPrompt` 的 section 排序、`toolOrder` 的解析、`knownNames` 的用途、prompt 缓存与 KV cache 影响，属于 FLOW-07。本文只到 `systemPrompt.tools(provider)` 这个交接点。
- **PTC 运行时**：`PtcRuntime` 如何执行脚本、状态保持、`maxSubCallsPerMinute` 的计时、进程隔离，属于 FLOW-08/FLOW-11 范围。本文只到 `run_code` 定义与子调用如何复用同一个 pipeline。
- **UI 呈现**：`tool.call.toolview` 槽位、`ui-tool` 的卡片模型、`ui-trajectory` 的轨迹渲染，属于前端流程。本文只记录 `presentCall`/`presentResult` 的类型词汇与其（未找到的）消费方。

**本文的验证边界**：所有结论来自源码静态阅读 + `grep -n` 实测行号。本树没有 `node_modules`、没有构建产物、`pnpm` 未安装，因此**没有任何运行时验证**：调度器的真实交错、spill 的实际落盘、approval 的真实触发都无法执行确认。

## 6. 与其他流程的衔接

**H-TURN-TO-TOOL（FLOW-03 → 本流程，in）**：模型流结束后，AgentLoop 从 `message.content` 里 `filter(block => block.type === 'tool-call')`，把原始 `ToolCallBlock[]` 连同 `signal`、`agent`、`log: { turn, step }`、`maxParallelToolCalls`、`decision.toolStep` 一起交给 `ctx.tools.execute()`。这一步之后，工具管道不再回看模型消息——它只认 `ToolCallBlock` 与 `ToolStep`。拿到 `ToolBatchResult` 后，AgentLoop 把 `additionalContexts` splice 进下一步的 inbox，并按 `concluded` 决定是否提前结束 turn；`ToolBatchExecutionError` 则先取 `partial.additionalContexts` 再抛 `cause`。

**H-TOOL-TO-PROMPT（本流程 → FLOW-07，out）**：`ToolsService` 在构造器里向 `SystemPrompt` 注册一个 tool provider，每次装配时返回 `{ schemas, knownNames }`。`schemas` 是白名单投影后的 `ToolSchema[]`；`knownNames` 是**限制前**的名字全集（`declared` 的名字 + `this.names(scope).known`），专门给 `toolOrder` 校验用——即使某个工具被 restrict 掉，`toolOrder` 里写它的名字也不该报错。`SystemPrompt` 侧负责 `structuredClone(parameters)`（[`systemPrompt/src/index.ts:768`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L768)）与 `orderTools()` 排序，最后交给模型适配器；它**不去重同名 schema**，provider 返回什么就收什么。**衔接契约**：工具侧保证 `parameters` 是 lossless JSON（`projectToolSchema` 会 `snapshotJsonValue` 校验，失败直接抛）；prompt 侧保证不改写 schema 内容。

**H-TOOL-TO-APPROVAL（本流程 → FLOW-13，out）**：`tools/pre-execute` 的 listener 返回 `{ kind: 'ask', reason?, displayReason? }` 时，`serviceAsk()` 用 `ctx.get('approval')` **机会式**取服务（`ctx.get` 而非 `inject`，所以未组合时不会阻塞加载）。取不到、或 `exec.agent === undefined`，都降级为 `APPROVAL_UNAVAILABLE` 拒绝——**不是抛错，是让模型看到原因**。`approval.request()` 的入参是 `{ agent, toolName, callId, reason?, displayReason?, signal: exec.signal }`，出参是 `allowed-once`/`rejected`/`cancelled`/`unavailable` 四值，由 `serviceAsk` 一一映射成 allow 或三种带 `APPROVAL_*` code 的 deny。**衔接契约**：approval 不返回「允许并改写参数」，参数在 approval 之前已经快照并冻结；approval 也不负责审计之外的持久化，`approval/asked`+`approval/decided` 由 ApprovalService 自己写。

## 7. open_questions

1. **`presentCall`/`presentResult` 的生产消费方未查实。** `defineTool` 会安装这两个回调，`presentation.ts` 定义了完整的 9 种卡片类型，`docs/subsystems/tools.md` 与包 README 都说有 host/client runtime 消费，但全仓 `grep` 只在 tests/ 与 `@deepseek-ai/dsh-tool-environment` 的 [`parameter-style.ts:77-89`](../../../deepseek-harness/packages/experimental/tool-environment/src/parameter-style.ts#L77-L89)（转发包装）里找到调用点。`apps/web`、`apps/cli`、`packages/client` 全部零命中。`packages/core/tools/README.md:105` 反而说「The built-in Web Client does not consume those values」。这两个回调当前是否还有真实消费者，需要看本树之外的 host 实现或已删除的消费方。
2. **shipped 组合里谁会触发 `ask` 未查实。** 生产代码只有两个 experimental 插件（hooks-claude-code、auto-review）产生 `{ kind: 'ask' }`。base bundle 的 `tools/pre-execute` listener 集合里没有产生 ask 的。若默认组合确实没有 ask 来源，那么 `ApprovalService` 与整条 `serviceAsk` 路径在标准部署下是死代码，只有特定 patch 才激活。这一点会影响 FLOW-13 的结论范围。
3. **`knownNames` 的「限制前名字全集」行为缺测试定位。** 代码有注释说明（[`index.ts:151`](../../../deepseek-harness/packages/core/tools/src/index.ts#L151)、[`system-prompt/src/index.ts:759`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L759)），逻辑也清晰（declared 的名字 ∪ `this.names(scope).known`），但我没有在本树内定位到断言该行为的测试文件与用例名，无法确认它被快照测试覆盖。
4. **`tools/execute` wrapper 短路后 `normalizeDispatchResult` 的行为边界。** wrapper 直接返回 `isError: false` 的非 canonical 结果时，会被重新走 `createSuccessResult`（含 output.schema 校验）。但**如果 wrapper 返回一个 prepare 阶段构造的 canonical 结果**（`canonicalResults.get(result) === exec.token`），就原样通过。这条捷径是否被任何 wrapper 利用、是否有意为之，未在代码注释或 Note 中说明。
5. **`PtcToolRegistry` 的 `get`/`getAll` 签名收窄是否影响 scope 过滤。** 两个方法都**不接受 scope 参数**（`get(name: string)` / `getAll()`），与 `ToolRegistry` 接口的 `scope?: ScopeKey` 不兼容但是合法实现（参数少可赋值给参数多的签名）。这意味着 root 层不做 scope 过滤，过滤完全由 `ctx.tools` 的 `registered`/`visible` 与 `ToolStep` 承担。是否有意省略（因为 PTC root 只有 `run_code`，不需要 per-scope 变化）未在 JSDoc 中说明。
