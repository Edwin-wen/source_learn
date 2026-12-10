---
doc_id: FLOW-03
title: 一次 Turn 的完整生命周期
owner: flow-turn
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["AgentRegistry create/resume", "AgentLoop 与 ReactLoopAgent 的 turn/step 状态机", "inbox 排队与 claim", "agent/* 事件族", "取消与重试", "assistant-stream 帧", "缺失工具结果记录"]
scope_out: ["LLM 协议细节(FLOW-05)", "工具执行内部(FLOW-06)", "提示词装配(FLOW-07)", "UI 渲染(FLOW-11)"]
entry_anchor: "`ReactLoopAgent` @ packages/core/agent-loop/src/agent.ts:111"
exit_anchor: "`packages/core/agent-loop/src/agent.ts:410`（turn/end 写入点）"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-TREE-TO-AGENT"
    from: "插件树就绪后 ctx.agents 可创建/恢复 Agent"
    to: "`AgentRegistry` @ packages/core/agent/src/index.ts:291"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-TURN-TO-LLM"
    from: "选中模型后进入适配器绑定与流式调用"
    to: "`stream` @ packages/llm/llm/src/index.ts:173"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-TURN-TO-TOOL"
    from: "模型返回 tool_call，交给工具管道"
    to: "`ToolExecutionPipeline` @ packages/core/tools/src/pipeline.ts:88"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-TURN-TO-SUBAGENT"
    from: "委派工具在 turn 内创建子代理"
    to: "`SubagentRuntime` @ packages/subagent/subagent/src/index.ts:198"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-TURN-TO-UI"
    from: "流式帧与 turn/step 事件是 UI 的输入"
    to: "`ReactLoopAgent` @ packages/core/agent-loop/src/agent.ts:111"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "process-local assistant 帧在不同 UI 客户端上的实际增量渲染效果（只能读消费者代码，不能跑）"]
conflicts:
  - claim: "`docs/agent-lifecycle.md` 把「proposed step rejected / first batch empty / pre-step failed」三种情况合并为一句「claimed batch stays removed」"
    doc: "docs/agent-lifecycle.md:33"
    code: "`this.inbox.returnClaims()` @ packages/core/agent-loop/src/agent.ts:400；claim 折叠规则 `return { queues, claim: { ...claim, pending: [...claim.pending, ...removed] } }` @ packages/core/agent-loop/src/inbox.ts:76"
    resolution: "以代码为准：该句只对 reject 与「首个 enter 被改写成空」成立。pre-step 抛错走 turn 的 catch，执行 `returnClaims()` 把整批 claim 归还到 next-turn 头部（除非 `clear()` 已置 claimDiscarded），随后才写 turn/end。"
  - claim: "`agent/request-error` 在失败的 model step 关闭之后、turn 关闭之前运行"
    doc: "docs/subsystems/core.md:399"
    code: "`'agent/request-error'` @ packages/core/agent-loop/src/agent.ts:531 位于 `step()` 内部循环中；`step/end` 由 `turn()` 的 finally 写入 @ packages/core/agent-loop/src/agent.ts:375"
    resolution: "以代码为准：`agent/request-error` 仍在打开的 step 内运行（step/end 尚未写入）。listener 可在 step 未关闭时修持久状态；`{ kind: 'retry' }` 是在同一步内 `continue` 重新准备请求。"
open_questions:
  - "`agent/request` 在当前树内没有任何生产 listener：全仓 `on('agent/request'` 只命中 tests/ 与 api-catalog 生成物，声明本身带 `@deprecated`。谁（若有）在仓库外依赖该 hook 无法从本树判定。"
  - "`agent/assistant-stream` 的 `revision` 是「每个 attached Agent 生命周期单调」（字段初始化 `private assistantStreamRevision = 0`，`packages/core/agent-loop/src/agent.ts:130`），resume 后会从 1 重新开始。Web/ACP 消费者是否在重连后按新 revision 重置增量状态，本次只读了 session-controller 的累加器入口，未逐个客户端核实。"
  - "`inbox` 的 claim 只在 `turn/end` 被折叠结算；若进程在 `turn/start` 与 `turn/end` 之间硬崩溃，恢复依赖持久层补 `interrupted` closer（`interruptedTurnClosers` @ packages/core/session/src/repair.ts:209，调用点 `packages/session/session-data-persisted/src/index.ts:63`）。内存态 Session（无 persistence）在这一窗口内的输入去向未在本树找到恢复路径。"
---

## 1. 一句话总览

`ctx.agents` 的工厂把一份可写 `SessionData` 变成一个 `ReactLoopAgent`；该驱动用「claim 输入 → `turn/start` → `agent/pre-step` → `step/start` → `agent/request`/`prepareCall` → 写 user/system → `llm/stream` 并同步发 `agent/assistant-stream` 帧 → `assistant/message`|`assistant/attempt` → `tools.execute` → `step/end` → `agent/turn-stopping` → `turn/end`」的单一 while 循环，把模型调用、工具批次和取消都收敛成**可重放的 Session 事件**，`agent/*` 只承担过程内的拦截与瞬时通知。

## 2. 时序图

### 2.1 带工具调用的正常 turn

```mermaid
sequenceDiagram
  participant C as Caller
  participant A as ReactLoopAgent
  participant I as ReactLoopInbox
  participant S as Session
  participant H as hook listeners
  participant L as ctx.llm
  participant T as ctx.tools
  participant U as UI listener

  C->>A: followup(message)
  A->>I: splice('next-turn', ...)
  I->>S: agent/inbox/spliced
  I-->>U: agent/inbox/inserted
  A->>A: wakeDriver()
  A-->>U: agent/status running
  A->>S: turn/start
  A->>I: claim('next-turn', turn)
  I->>S: agent/inbox/spliced (pure deletion)
  I-->>U: agent/inbox/claimed
  A->>A: ToolStep.capture(ctx.tools, this)
  A->>H: agent/pre-step waterfall
  H-->>A: enter messages
  A->>S: step/start
  A->>A: prepareRequest
  A->>H: agent/request waterfall
  A->>L: prepareCall(config, signal)
  A->>S: system/message, user/message
  A->>S: request/header, request/context
  A->>L: stream(request) via llm/stream
  A->>A: AssistantStreamAttempt.start
  loop every chunk
    L-->>A: StreamChunk
    A-->>U: agent/assistant-stream chunk
  end
  A->>S: assistant/message (settle)
  A-->>U: agent/assistant-stream end committed
  A->>T: tools.execute(calls, toolStep)
  T->>S: tool/call, tool/result
  A->>S: step/end
  Note over A: step returned null, tools owe one more request
  A->>I: claim('next-step', turn)
  A->>H: agent/pre-step waterfall
  A->>S: step/start
  Note over A: second request admitted from derived history
  A->>S: assistant/message
  A->>S: step/end
  A->>H: agent/turn-stopping serial
  A->>S: turn/end completed
  A-->>U: agent/status idle
```

### 2.2 被取消的 turn

```mermaid
sequenceDiagram
  participant C as Caller
  participant A as ReactLoopAgent
  participant I as ReactLoopInbox
  participant S as Session
  participant L as ctx.llm
  participant U as UI listener

  C->>A: cancel(kind user)
  A->>I: clear()
  I->>S: agent/inbox/spliced outcome canceled
  I-->>U: agent/inbox/discarded
  A->>A: phase.abort.abort(cause)
  L-->>A: stream throws after signal.throwIfAborted
  A->>A: live.interruptedBlocks()
  alt delivered prefix non-empty
    A->>S: assistant/message interrupted true
  else nothing delivered
    A->>S: assistant/attempt
  end
  A-->>U: agent/assistant-stream end committed
  A->>S: step/end (finally)
  A->>A: abortedCancelCause(signal)
  A->>I: returnClaims() (no-op: claim settled by step/start, clear() set claimDiscarded)
  A->>S: turn/end aborted with copied cause
  A-->>U: agent/status idle
```

## 3. 分阶段正文

### 3.1 创建与恢复：从 `ctx.agents` 到 `ReactLoopAgent`

**做什么.** `AgentRegistry` 只是薄壳：`create`/`resume`/`createFromData` 都通过已注册的 `AgentFactory` 转发给 `AgentLoop`。工厂侧 `initializeAgent` 才有真正的顺序：构造驱动 → `sessions.enter`/`announce(session)` → `inbox.restoreInterrupted()` → `setup()` 与 commit → `agents.enter(agent)` → `agents.announce(agent, source)` → `ready = true` 放开输入。整个过程包在 `agent.runMaintenance(...)` 里，所以创建期 Agent 对外是 `idle` 而不是 `running`。

**代码锚点.** `AgentRegistry` @ [packages/core/agent/src/index.ts:291](../../../deepseek-harness/packages/core/agent/src/index.ts#L291)；转发 `create` @ [packages/core/agent/src/index.ts:464](../../../deepseek-harness/packages/core/agent/src/index.ts#L464)；`AgentFactory` @ [packages/core/agent/src/index.ts:205](../../../deepseek-harness/packages/core/agent/src/index.ts#L205)；`AgentLoop` @ [packages/core/agent-loop/src/index.ts:284](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L284)；`createAgent` @ [packages/core/agent-loop/src/index.ts:716](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L716)；`resume` @ [packages/core/agent-loop/src/index.ts:792](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L792)；`initializeAgent` @ [packages/core/agent-loop/src/index.ts:457](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L457)；`restoreInterrupted()` 调用 @ [packages/core/agent-loop/src/index.ts:625](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L625)；`announce` @ [packages/core/agent-loop/src/index.ts:634](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L634)；`ReactLoopAgent` @ [packages/core/agent-loop/src/agent.ts:111](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111)。

`lastTurn` 从 `turnBoundaryOf(session)` 的投影读取，而不是从 options：`turnBoundaryOf` @ [packages/core/agent/src/index.ts:345](../../../deepseek-harness/packages/core/agent/src/index.ts#L345)，调用点 @ [packages/core/agent-loop/src/index.ts:561](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L561)。投影本身只折四个边界事件：`turnBoundaryProjectionDefinition` @ [packages/core/agent/src/projection.ts:21](../../../deepseek-harness/packages/core/agent/src/projection.ts#L21)。

**为什么这么设计.** `packages/core/agent-loop/README.md:108`（Creation and teardown）把这段写成「one rollback-covered initialization」：先让 Session 可写并 announce，再让 setup 注册 agent-scoped 能力，最后才 `agent/created`。这样 `agent/created` 的 listener 看到的是一个已经能写、已经恢复过 claim 的 Session，而 setup 失败时 `agent.cancel({ kind: 'disposed' }, { keepInbox: true })` 保证排队输入不因初始化失败被释放成新 turn。

**常见误解.** ① 「`agents.enter` 之后 Agent 就可见了」——`enter` 只插入 store，`announce` 才串行派发 `agent/created`；期间发生 detach 会被延后到 announce 结算之后。② 「创建期收到的事件走 turn 循环」——创建期是 `runMaintenance`（`runMaintenance` @ [packages/core/agent-loop/src/agent.ts:201](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L201)）的 maintenance phase，`status` 对外仍是 `idle`（`get status` @ [packages/core/agent-loop/src/agent.ts:154](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L154)）。③ 「resume 会重新跑一遍 inbox」——resume 只调 `restoreInterrupted()`，它只归还「interrupted turn 留下的、尚未开 step 的 claim」。

### 3.2 唤醒与 phase：谁在跑 driver

**做什么.** `send(message, target, wakeup)` 先判断「唤醒是否发生在已 abort 的活动之后」，若是则把目标强制降级为 `next-turn`，再 splice 进 inbox；`followup` 走 `next-turn`+wake，`steer` 走 `next-step`+wake，`inject` 走 `next-step` 但不唤醒。`wakeDriver` 在 idle 时才真正起 driver（并把 phase 切到 `running`），在 maintenance 或已 abort 的活动里只置 `wakeRequested` 闩锁；`kick` 用 `while (await this.turn()) {}` 串起多个 turn。

**代码锚点.** `send` @ [packages/core/agent-loop/src/agent.ts:168](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L168)；`followup` @ [packages/core/agent-loop/src/agent.ts:177](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L177)；`steer` @ [packages/core/agent-loop/src/agent.ts:181](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L181)；`inject` @ [packages/core/agent-loop/src/agent.ts:185](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L185)；`wakeDriver` @ [packages/core/agent-loop/src/agent.ts:232](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L232)；闩锁写入 @ [packages/core/agent-loop/src/agent.ts:240](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L240)；`kick` @ [packages/core/agent-loop/src/agent.ts:271](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L271)；`setPhase` @ [packages/core/agent-loop/src/agent.ts:159](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L159)；`withInitiator` 包裹 @ [packages/core/agent-loop/src/agent.ts:253](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L253)；`Phase` 联合 @ [packages/core/agent-loop/src/agent.ts:52](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L52)。

**为什么这么设计.** `Phase` 是单值状态机（idle / maintenance / running），因此「谁拥有取消控制器」永远唯一：running 与 maintenance 各自持有 `AbortController`，`cancel` 只能 abort 当前那个。`agent/status` 只在**进入的状态跨过 idle⇄running 边界**时发（`setPhase` 比较前后 status），所以 turn 之间的 `running` 不会重复抖动。

**常见误解.** ① 「`inject` 会立刻被消费」——不唤醒；它可能错过一次已经 claim 完的 pre-step，只能等下一个 step 边界或下一次 followup/steer 唤醒。② 「取消后再 send 会加入当前 turn」——`wakingAfterAbort` 把目标改成 `next-turn`，因为已 abort 的活动不能再接收工作。

### 3.3 turn 边界：`turn/start` 一定先于 claim

**做什么.** `turn()` 先 `signal.throwIfAborted()`，算 `turn = phase.turn + 1`，立刻写 `turn/start`，然后进入 step while 循环。**claim 发生在循环体内、`preStep()` 内部**，因此执行顺序是 `turn/start` → claim → 装配 → `agent/pre-step`。`target` 初始为 `next-turn`（首个 step 顺带消费一条排队 prompt），之后恒为 `next-step`。

**代码锚点.** `turn` @ [packages/core/agent-loop/src/agent.ts:315](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L315)；`turn/start` @ [packages/core/agent-loop/src/agent.ts:324](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324)；首个 `preStep` 调用 @ [packages/core/agent-loop/src/agent.ts:335](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L335)；`target = 'next-step'` @ [packages/core/agent-loop/src/agent.ts:383](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L383)；`turn/end` @ [packages/core/agent-loop/src/agent.ts:410](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410)；事件声明 `turn/start` @ [packages/core/session/src/types.ts:281](../../../deepseek-harness/packages/core/session/src/types.ts#L281)，`turn/end` @ [packages/core/session/src/types.ts:290](../../../deepseek-harness/packages/core/session/src/types.ts#L290)。

**为什么这么设计.** `docs/architecture.md:85`（Turn flow）把 turn 定义成「zero or more steps: it opens before its first input is claimed and closes once nothing is owed」。先写 `turn/start` 的好处是：任何一次唤醒都留下**平衡的耐久边界**，即使这一轮什么都没做（reject / 首个 enter 被改写成空 / 失败），日志也能用 `turn/start`+`turn/end` 成对解释；claim 的结算也挂在 `turn/end` 上（见 3.10）。

**常见误解（也是必答问题 2 的前提）.**
- 文件行号会骗人：`preStep` 定义在 `preStep` @ [packages/core/agent-loop/src/agent.ts:286](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286)，`turn/start` 写在 `turn/start` @ [packages/core/agent-loop/src/agent.ts:324](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324)，但运行时是 `turn/start` **先**执行。任何「turn/start 出现在 pre-step 之后」的读法都是把定义顺序当成了执行顺序。
- 「被 reject 的 claim 为什么仍然落 `turn/start` + `turn/end`」：因为 `turn/start`（`turn/start` @ [packages/core/agent-loop/src/agent.ts:324](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324)）先于 claim（首个 `preStep` 调用 @ [packages/core/agent-loop/src/agent.ts:335](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L335) → `this.inbox.claim` @ [packages/core/agent-loop/src/agent.ts:290](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L290)），reject 只是选择「不开 step」，并把 turn 结束原因定为 `blocked`（`turnEnds = { kind: 'blocked' }` @ [packages/core/agent-loop/src/agent.ts:337](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L337)）。`turn/end` 是**claim 的唯一结算点**：inbox 投影在 `turn/end` 上把 `claim.pending` 清空，且只有 `reason.kind === 'interrupted'` 时才把它转成 `claim.interrupted`（[`packages/core/agent-loop/src/inbox.ts:108`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L108)）。若没有 `turn/end`，这条 claim 既不会被结算也不会被归还：消息已从队列删掉，`claim.pending` 只能一直挂在投影里，直到持久层补的 `interrupted` closer 关闭该 turn 才转成 `claim.interrupted`，再由 `restoreInterrupted()` 还回队首。
- 日志里能看到的形状：`turn/start` → `agent/inbox/spliced`（纯删除、无 `outcome`）→ `turn/end { reason: { kind: 'blocked' } }`，**没有** `step/start`/`step/end`，也没有 `user/message`。live 侧还能看到每条消息的 `agent/inbox/claimed`（[`packages/core/agent-loop/src/inbox.ts:205`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L205)），以及事件文档明确写的语义：被 reject 的 claim「neither discarded nor re-emitted as a `user/message`」（[`packages/core/agent/src/runtime-types.ts:320`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L320)）。需要保住它的 listener 必须自己 `inbox.prepend(...)`，goal driver 就是这么做的（[`packages/goal/goal-round-driver/src/index.ts:135`](../../../deepseek-harness/packages/goal/goal-round-driver/src/index.ts#L135)）。
- 「首个 enter 被改写成空」与 reject 不同：它把 turn 结束原因定为 `completed`（`turnEnds` @ [packages/core/agent-loop/src/agent.ts:344](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L344)），但同样不花一次模型调用（`phase.step === 0` 判定 @ [packages/core/agent-loop/src/agent.ts:343](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L343)）。

### 3.4 step 边界与 `agent/pre-step`

**做什么.** `preStep` 依次做五件事：claim → 取 `model.current()`（没选到 provider/model 直接抛）→ `ToolStep.capture(ctx.tools, this)` 固定本步可见工具 → `systemPrompt.assemble({...assembleContextFor(this, signal), modelSelection, toolStep})` → 派发 `agent/pre-step` waterfall。fallback（无 listener 短接时的默认 next）负责把 runtime context 投影成一条 `runtime-context` 用户消息追加在 claim 之后。返回 `PreparedStep`：`reject` 或 `enter{messages, assembly, selection, toolStep}`。

**代码锚点.** `preStep` @ [packages/core/agent-loop/src/agent.ts:286](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286)；`this.inbox.claim` @ [packages/core/agent-loop/src/agent.ts:290](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L290)；无 selection 抛错 @ [packages/core/agent-loop/src/agent.ts:293](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L293)；`ToolStep` 捕获 @ [packages/core/agent-loop/src/agent.ts:295](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L295)（实现 `capture` @ [packages/core/tools/src/step.ts:30](../../../deepseek-harness/packages/core/tools/src/step.ts#L30)）；`agent/pre-step` 派发 @ [packages/core/agent-loop/src/agent.ts:299](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L299)；fallback 的 `enter` @ [packages/core/agent-loop/src/agent.ts:303](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L303)；reject 早退 @ [packages/core/agent-loop/src/agent.ts:310](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L310)；事件声明 @ [packages/core/agent/src/runtime-types.ts:351](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L351)；`PreStepDecision` @ [packages/core/agent/src/runtime-types.ts:139](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L139)。

**为什么这么设计.** 这是「一次装配决定整个 step（含重试）」的落点：`assembly`、`selection`、`toolStep` 都随 `PreparedStep` 交给 `step()`，重试不再重新装配、不再重跑 pre-step、也不再重新捕获工具。`docs/architecture.md:85` 与 `packages/core/agent-loop/README.md:122` 都把它写成「retries retain both」。`agent/pre-step` 只在这里出现一次，是全流程**请求推导前唯一的 waterfall**（`docs/subsystems/core.md:406`）。

**常见误解.** ① 「pre-step 可以改模型」——不能。`modelSelection` 是只读捕获值，改路由要 `agent.model.select()`（见 `prepareRequest` 的校验）。② 「pre-step 是 reject 的唯一来源」——`installModelSelection` 会往 batch 里插「model changed」提示消息而**不**拒绝（`installModelSelection` @ [packages/core/agent/src/model-selection.ts:160](../../../deepseek-harness/packages/core/agent/src/model-selection.ts#L160)）；compaction 在压力场景也会调 `next()` 放行。③ 「空 batch 一定是 reject」——工具续接步的 `next-step` 为空是正常情况，靠 `turnEnds && decision.messages.length === 0` 结束 turn（`messages` @ [packages/core/agent-loop/src/agent.ts:340](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L340)），不是 reject。

### 3.5 `agent/request`、`prepareCall` 与「准入」

**做什么.** `step()` 的每次尝试都先 `prepareRequest`：读 `options.maxTokens` 或上次 `request/header` 折叠出的 controls（去掉 provider/model/reasoningEffort）→ 派发 `agent/request` waterfall 得到 `proposedConfig` → **硬校验** provider/model/reasoningEffort 与 step 固定 selection 一致，否则抛错 → `llm.prepareCall(proposedConfig, signal)` 绑定适配器，得到 `preparedCall.config`（`NO_ADAPTER` 时退回 proposedConfig，让终态派发自己报错）。之后才做「准入」：`systemUpdates()` 的写、`user/message` 的写、`request/header`、`request/context`、`deriveMessages()` 派生并冻结请求。

**代码锚点.** `prepareRequest` @ [packages/core/agent-loop/src/agent.ts:595](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L595)；`agent/request` 派发 @ [packages/core/agent-loop/src/agent.ts:613](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L613)；路由不一致抛错 @ [packages/core/agent-loop/src/agent.ts:617](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L617)；`prepareCall` @ [packages/core/agent-loop/src/agent.ts:626](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L626)（实现 @ [packages/llm/llm/src/index.ts:955](../../../deepseek-harness/packages/llm/llm/src/index.ts#L955)）；`buildRequest` @ [packages/core/agent-loop/src/agent.ts:638](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638)；`request/header` 写入 @ [packages/core/agent-loop/src/agent.ts:659](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L659)；`request/context` 写入 @ [packages/core/agent-loop/src/agent.ts:704](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L704)；请求对象 `markAgentLoopRequest(Object.freeze({...}))` @ [packages/core/agent-loop/src/agent.ts:717](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L717)。

**为什么这么设计.** `agent/request` 被标 `@deprecated`（[`packages/core/agent/src/runtime-types.ts:363`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L363)），保留只为既有 listener 调采样等 controls；模型/effort 选择权收到 `agent.model.select()`。把 `prepareCall` 放在**写 user/system 之前**，是为了让「取消在前两个 async 阶段发生则什么都不提交」成为结构性保证，而不是靠事后回滚（`packages/core/agent-loop/README.md:122`）。`request/header` 的四种 reason（initial/resume/change/series）也在同一处决定，`startsRequestSeries` 只在**首次尝试**生效（`startsRequestSeries` @ [packages/core/agent-loop/src/agent.ts:439](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L439)）。

**常见误解.** ① 「`agent/request` 能改消息」——不能，它只返回 `LlmCallConfig`；模型可见内容必须走已记录通道。② 「每次重试都会重写 header」——不会，header 未变且不需要开新 series 时什么都不写。③ 「`prepareCall` 失败就不写日志」——`NO_ADAPTER` 被单独吞下用于「middleware 可能服务未注册路由」的场景，其他失败照常上抛。

### 3.6 流式：`llm/stream` 与 `agent/assistant-stream` 帧

**做什么.** 每次尝试 new 一个 `AssistantStreamAttempt`（attemptId 形如 `sessionId:attempt`），调用 `preparedCall.stream(request)` 或退回 `ctx.llm.stream(request)`，先 `live.start()` 发 `start` 帧，然后 `for await` 每个 chunk 前 `signal.throwIfAborted()`、`live.push(chunk)` 发 `chunk` 帧。终态由 `live.settle(...)` **先写耐久事件、再发 `end{committed, eventType, seq}`**；无法结算时 `abandon()` 发 `end{abandoned}`。

**代码锚点.** `AssistantStreamAttempt`（构造）@ [packages/core/agent-loop/src/agent.ts:462](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L462)；帧发射回调 @ [packages/core/agent-loop/src/agent.ts:468](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L468)；`llm.stream` 调用 @ [packages/core/agent-loop/src/agent.ts:472](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L472)；`live.start()` @ [packages/core/agent-loop/src/agent.ts:474](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L474)；chunk 循环 @ [packages/core/agent-loop/src/agent.ts:476](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L476)；`live.push` @ [packages/core/agent-loop/src/agent.ts:478](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L478)；类实现 `AssistantStreamAttempt` @ [packages/core/agent-loop/src/assistant-stream.ts:19](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L19)；`settle` @ [packages/core/agent-loop/src/assistant-stream.ts:79](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L79)；`abandon` @ [packages/core/agent-loop/src/assistant-stream.ts:101](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L101)；attemptId 构造 @ [packages/core/agent-loop/src/assistant-stream.ts:46](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L46)；帧联合 `AssistantStreamFrame` @ [packages/core/agent/src/runtime-types.ts:155](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L155)；帧事件声明 @ [packages/core/agent/src/runtime-types.ts:400](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L400)；`llm/stream` waterfall 入口 @ [packages/llm/llm/src/index.ts:1175](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1175)；prepared call 的 `stream` 契约 @ [packages/llm/llm/src/index.ts:181](../../../deepseek-harness/packages/llm/llm/src/index.ts#L181)。

**为什么这么设计.** 帧是 process-local、可丢的；耐久证据只有两条：成功写 `assistant/message`（含完整 compact timed stream），失败/中断写 `assistant/attempt`（`### Failure and cancellation` 一节 @ `packages/core/agent-loop/README.md:130`）。`assistant/message` @ [packages/core/session/src/types.ts:333](../../../deepseek-harness/packages/core/session/src/types.ts#L333)，`assistant/attempt` @ [packages/core/session/src/types.ts:347](../../../deepseek-harness/packages/core/session/src/types.ts#L347)。settle 的「先 append 后 emit」让 UI 收到的 `end{committed}` 一定指向一个已存在的 seq。

**常见误解.** ① 「chunk 帧本身可以重放」——不能，硬进程丢失后没有耐久 attempt stream。② 「abandon 一定意味着错误」——`step()` 的外层 catch 用 `if (!live.ended) live.abandon()` 兜底（`live.ended` @ [packages/core/agent-loop/src/agent.ts:588](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L588)），它是「没有耐久结算」的标记，不是独立错误类型。

### 3.7 工具批次：step 什么时候「欠一次请求」

**做什么.** 成功拿到 `assistant/message` 后：`finish.kind === 'max-tokens'` 立即把该步判为 `max-tokens`；没有 `tool-call` 块则 `completed`；否则 `ctx.tools.execute({calls, signal, agent, log:{turn,step}, maxParallelToolCalls, toolStep})`，把 `result.additionalContexts` splice 到 `next-step` 尾部，并按 `result.concluded` 决定 `completed` 还是 **`null`**。`null` 就是「工具欠一次请求」的信号：turn 循环不 break，继续下一步。

**代码锚点.** `max-tokens` 返回 @ [packages/core/agent-loop/src/agent.ts:566](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L566)；`toolCalls` 过滤 @ [packages/core/agent-loop/src/agent.ts:568](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L568)；无工具调用早退 @ [packages/core/agent-loop/src/agent.ts:569](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L569)；`tools.execute` 调用 @ [packages/core/agent-loop/src/agent.ts:572](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L572)；`additionalContexts` 入队 @ [packages/core/agent-loop/src/agent.ts:576](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L576)；`concluded` 判定 @ [packages/core/agent-loop/src/agent.ts:579](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L579)；`ToolBatchExecutionError` 分支 @ [packages/core/agent-loop/src/agent.ts:581](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L581)；`maxParallelToolCalls` 读取 @ [packages/core/agent-loop/src/agent.ts:570](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L570)（默认值 `DEFAULT_MAX_PARALLEL_TOOL_CALLS` @ [packages/core/agent-loop/src/constants.ts:6](../../../deepseek-harness/packages/core/agent-loop/src/constants.ts#L6)）。

**为什么这么设计.** `step()` 的返回值类型 `StepEndReason | null`（`StepEndReason` 定义 @ [packages/core/agent-loop/src/agent.ts:62](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L62)）把「turn 要不要继续」编码成数据而不是控制流，turn 循环因此只有一处判断点。`max-tokens` 是**粘性**的：后续步骤正常完成不得把 turn 结局降级（`turnEnds.kind !== 'max-tokens'` @ [packages/core/agent-loop/src/agent.ts:360](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L360)）。

**常见误解.** ① 「`additionalContexts` 会进当前请求」——不会，它们进 `next-step` 队列，下次 claim 才可见。② 「工具批次抛错只影响工具」——`ToolBatchExecutionError` 会把已经产生的 `additionalContexts` 先入队再重抛 `cause`（`ToolBatchExecutionError` 分支 @ [packages/core/agent-loop/src/agent.ts:581](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L581)，`throw error.cause` @ [packages/core/agent-loop/src/agent.ts:585](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L585)），turn 仍以 error 收尾。

### 3.8 收尾：`step/end` → `agent/turn-stopping` → `turn/end`

**做什么.** `step()` 返回后，`step/end` 在 finally 里写（无论成功失败）；`ToolCallRecovery` 的 `session/event` 订阅也在 finally 里解绑。之后 `signal.throwIfAborted()`，若 `turnEnds` 非空且 `inbox.nextStep` 为空，则 `await dispatch.serial('agent/turn-stopping', { turn, signal })`；再判一次 `nextStep` 是否为空——**这是「新输入到达」的第二次判断**，turn-stopping 的 listener 可以 `agent.steer(...)` 让这一步之后继续跑。不 break 就 `target='next-step'` 回到循环顶部；break 则 finally 写 `turn/end`。若 `inbox.hasPending` 仍有下一条排队 prompt，turn 返回 `true`，`kick` 开下一个 turn，并**换一个新的 `AbortController`**、把 `phase.step` 归零。

**step 的边界由什么决定（必答问题 1 的正面回答）.** step 的关闭由 `step()` 的返回值决定，只有三种：`{kind:'completed'}`、`{kind:'max-tokens'}`、`null`。
- **「工具欠一次请求」** 只在一个地方判断：`return result.concluded ? { kind: 'completed' } : null`（`concluded` @ [packages/core/agent-loop/src/agent.ts:579](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L579)）。`null` 让 turn 循环不 break，`target` 切到 `next-step`，于是**不开新 turn**、只开新 step。
- **「新输入到达」** 判断三次，全在 turn 循环里：① `if (turnEnds && this.inbox.nextStep.length === 0)` 决定是否进 `agent/turn-stopping`（`nextStep` @ [packages/core/agent-loop/src/agent.ts:378](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L378)）；② 同条件再判一次决定是否 break（`nextStep` @ [packages/core/agent-loop/src/agent.ts:382](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L382)）——这第二次判断就是给 `agent/turn-stopping` 里 `agent.steer(...)` 留的窗口；③ turn 关闭后 `if (!this.inbox.hasPending) return false` 决定要不要开**下一个 turn**（`hasPending` @ [packages/core/agent-loop/src/agent.ts:415](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L415)）。
- 另有 `if (turnEnds && decision.messages.length === 0) break`（`messages` @ [packages/core/agent-loop/src/agent.ts:340](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L340)）：step 已判定结束、且这次续接的 claim 为空时直接收轮，不空跑一次装配。

**三者的职责边界与调用顺序（必答问题 3 的正面回答）.**
1. `agent/pre-step`（waterfall，每步一次，装配之后）：**准入**——能否开这一步、哪些消息进入这一步。可以 reject，可以改写 batch，可以置 `startsRequestSeries`。
2. `agent/request`（waterfall，每次尝试一次，`step/start` 之后、写 user/system 之前）：**请求参数**——只返回 `LlmCallConfig`，不能改模型路由、不能改消息。
3. `agent/turn-stopping`（serial，无 `next()`，`step/end` 之后、`turn/end` 之前）：**终态检查**——只能通过投递数据（`agent.steer` / `inject`）阻止关闭，不能否决。
顺序上三者严格串行：pre-step → step/start → request → 准入 → 流式 → 工具 → step/end →（可选）turn-stopping → turn/end；重试只重复 request→准入→流式这一段，不会回到 pre-step。

**代码锚点.** `step/end` @ [packages/core/agent-loop/src/agent.ts:375](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L375)；`agent/turn-stopping` @ [packages/core/agent-loop/src/agent.ts:379](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L379)；事件声明 @ [packages/core/agent/src/runtime-types.ts:418](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L418)；两处 `nextStep` 判断 @ [packages/core/agent-loop/src/agent.ts:378](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L378) 与 [`packages/core/agent-loop/src/agent.ts:382`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L382)；`turn/end` @ [packages/core/agent-loop/src/agent.ts:410](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410)；`hasPending` 续 turn @ [packages/core/agent-loop/src/agent.ts:415](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L415)；新 `AbortController` @ [packages/core/agent-loop/src/agent.ts:416](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L416)；`phase.step = 0` @ [packages/core/agent-loop/src/agent.ts:419](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L419)。

**为什么这么设计.** `agent/turn-stopping` 是 serial（无 `next()`），语义是「turn 即将关闭」的**终态检查点**，不是拦截器：listener 想阻止关闭只能投递数据（`agent.steer`），由机器重读 inbox 决定（`docs/subsystems/core.md:406`；实际消费者如 blocking Stop hook，[`packages/experimental/hooks-claude-code/src/index.ts:284`](../../../deepseek-harness/packages/experimental/hooks-claude-code/src/index.ts#L284)）。`docs/core-guidelines/backend.md:65` 明确要求「turn 结束时追加 Session 事件的工作监听 `agent/turn-stopping`」，因为它在 `turn/end` 之前。

**常见误解.** ① 「turn-stopping 每步都跑」——只在该 step 已判定 `turnEnds` 且 `nextStep` 为空时跑；工具续接步不会触发。② 「turn-stopping 抛错会阻止 turn/end」——它抛出会进入 turn 的 catch，`turn/end` 仍由 finally 写。

### 3.9 取消与失败：三层信号 + 缺失工具结果

**做什么 / 三层传播.**
- **turn 层**：`cancel(cause, options)` 先（除非 `keepInbox`）`inbox.clear()`，再 abort 当前 phase 的 controller；`abortedCancelCause(signal)` 把 `signal.reason` 复制成 `{kind}` 或 `{kind:'hook', reason}`，只保留 `turn/end` 能记录的字段。
- **step 层**：`step()` 从 `this.phase.abort.signal` 取同一个 signal（没有独立 step 信号），每次 await 后 `throwIfAborted()`。
- **stream 层**：每个 chunk 前后 `throwIfAborted()`；请求对象把 live `signal` 带进 `llm.stream`，因此传输中断表现为 stream 抛错而不是额外的取消协议。

**失败如何记录缺失的工具结果.** `step/start` 之后立刻 new `ToolCallRecovery` 并订阅 `session/event` 让它观察本 Session 的提交；step 抛错时，在 `step/end` 之前调用 `toolRecovery.results()`，把每个「有 `assistant/message` 的 tool-call 但无配对 `tool/result`」的调用补成一条 error 结果：已记录 `tool/call` 的用 `TOOL_OUTCOME_UNKNOWN`，连 `tool/call` 都没落盘的用 `TOOL_NOT_STARTED`。补写失败时抛 `AggregateError`，原始错误作为 cause 保留。而「取消导致根本没派发」的调用由工具批次自己补 `ABORTED_BEFORE_DISPATCH`。

**代码锚点.** `cancel` @ [packages/core/agent-loop/src/agent.ts:189](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L189)；`inbox.clear()` @ [packages/core/agent-loop/src/agent.ts:191](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L191)；`phase.abort.abort` @ [packages/core/agent-loop/src/agent.ts:196](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L196)；`abortedCancelCause` @ [packages/core/agent-loop/src/agent.ts:93](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L93)；step 取 signal @ [packages/core/agent-loop/src/agent.ts:426](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L426)；stream 前后检查 @ [packages/core/agent-loop/src/agent.ts:473](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L473) 与 [`packages/core/agent-loop/src/agent.ts:480`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L480)；请求携带 signal @ [packages/core/agent-loop/src/agent.ts:723](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L723)；`ToolCallRecovery` @ [packages/core/session/src/repair.ts:105](../../../deepseek-harness/packages/core/session/src/repair.ts#L105)；`ToolCallRecovery` 实例化 @ [packages/core/agent-loop/src/agent.ts:350](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L350)；补写 @ [packages/core/agent-loop/src/agent.ts:363](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L363)；`results()` @ [packages/core/session/src/repair.ts:157](../../../deepseek-harness/packages/core/session/src/repair.ts#L157)；两个错误码 @ [packages/core/session/src/repair.ts:18](../../../deepseek-harness/packages/core/session/src/repair.ts#L18) 与 [`packages/core/session/src/repair.ts:15`](../../../deepseek-harness/packages/core/session/src/repair.ts#L15)；`TOOL_ABORTED_BEFORE_DISPATCH` @ [packages/core/tools/src/contracts.ts:373](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L373)；`skip` @ [packages/core/tools/src/batch.ts:271](../../../deepseek-harness/packages/core/tools/src/batch.ts#L271)；`AgentCancelCause` @ [packages/core/session/src/types.ts:181](../../../deepseek-harness/packages/core/session/src/types.ts#L181)；`TurnEndReason` @ [packages/core/session/src/types.ts:225](../../../deepseek-harness/packages/core/session/src/types.ts#L225)。

**重试.** 只有 in-band 终态（`finish.kind` 为 `error` 或 `aborted`）会写 `assistant/attempt` 并进入 `agent/request-error` waterfall；listener 返回 `{kind:'retry'}` 且不调 `next()` 时 `continue` 重开同一步的请求准备，否则把失败抛成 `LlmError`。取消（signal 已 abort）在 retry 决定后还有一次 `throwIfAborted()`，避免「取消后仍继续重试」。中间件/工具/结果处理等扩展失败不进入该 waterfall，直接关 turn。

**为什么这么设计.** `packages/core/agent-loop/README.md:130`（Failure and cancellation）解释了两点：`turn/end` 记录的是**复制后的** cause，因为实时 `signal.reason` 可能被传输层加上 `stack`（Node fetch 就会），那样的对象 `Session.append` 要么记进日志要么因不可 JSON 化而拒绝；以及「plugin failure ends the turn, not the loop」。补缺失工具结果的理由是 provider 拒绝悬空 assistant tool-call，且「不确定的操作不要盲目重试」。

**常见误解.** ① 「取消会让 turn 结束于 `error`」——只要 signal 已 abort，`cause` 必然存在，结局是 `aborted`（`turnEnds = cause === undefined ? ... : { kind: 'aborted', reason: cause }` @ [packages/core/agent-loop/src/agent.ts:390](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L390)）。② 「`keepInbox` 只是不清队列」——它还决定 `clear()` 是否把 `claimDiscarded` 置真，从而决定 `returnClaims()` 是否归还本批 claim。③ 「补工具结果会在正常步也跑」——`results()` 只在 step 抛错路径被调用。

### 3.10 inbox：排队、claim 与跨 Agent 生命周期

**做什么.** inbox 的全部状态都来自耐久事件 `agent/inbox/spliced`（`{target, start, removedCount, inserted, outcome?}`），由 AgentLoop 在服务生命周期内注册的 projection 折叠：`next-turn`/`next-step` 两条队列 + `claim:{pending, interrupted}`。关键折叠规则：**没有 `outcome` 的移除就是一次 claim**（记入 `claim.pending`）；`outcome: 'canceled'` 的移除是把消息从 claim 里彻底抹掉；`step/start` 清空 `pending`（claim 已被步消化）；`turn/end` 清空 `pending`，并且只有 `reason.kind === 'interrupted'` 时把它转成 `interrupted`；fork seed 继承父队列但丢弃父的 claim。

`claim(target, turn)` 先清空 `next-step` 全部、再（仅当 `target==='next-turn'`）取 `next-turn` 的 1 条，逐条发 `agent/inbox/claimed`。`returnClaims()` 在 `turn/end` 之**前**把 `claim.pending` 归还到 `next-turn` 头部（已排队过的 id 跳过），`restoreInterrupted()` 归还 `interrupted` 那一份。

**代码锚点.** `inboxProjectionDefinition` @ [packages/core/agent-loop/src/inbox.ts:94](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L94)；fold 入口 `apply` @ [packages/core/agent-loop/src/inbox.ts:101](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L101)；claim 折叠规则 @ [packages/core/agent-loop/src/inbox.ts:76](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L76)；`step/start` 结算 @ [packages/core/agent-loop/src/inbox.ts:105](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L105)；`turn/end` 结算 @ [packages/core/agent-loop/src/inbox.ts:108](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L108)；fork seed @ [packages/core/agent-loop/src/inbox.ts:113](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L113)；`ReactLoopInbox` @ [packages/core/agent-loop/src/inbox.ts:138](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L138)；`claim` @ [packages/core/agent-loop/src/inbox.ts:201](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L201)；`agent/inbox/claimed` @ [packages/core/agent-loop/src/inbox.ts:205](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L205)；`returnClaims` @ [packages/core/agent-loop/src/inbox.ts:164](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L164)；`restoreInterrupted` @ [packages/core/agent-loop/src/inbox.ts:169](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L169)；`clear` @ [packages/core/agent-loop/src/inbox.ts:189](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L189)；splice 落盘 @ [packages/core/agent-loop/src/inbox.ts:309](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L309)；事件声明 `agent/inbox/spliced` @ [packages/core/agent/src/types.ts:110](../../../deepseek-harness/packages/core/agent/src/types.ts#L110)；服务级注册 @ [packages/core/agent-loop/src/index.ts:328](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L328)。

**为什么这么设计（跨生命周期的答案）.**
1. 状态不在驱动对象里，而在**服务级的 Session projection**：`AgentLoop` 在 `Service.init` 就注册它（`inboxProjectionDefinition` @ [packages/core/agent-loop/src/index.ts:328](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L328)），冷读在 Agent 存在之前、全部卸载之后都可用。新建驱动时把 reader 传进去（`readerFor` @ [packages/core/agent-loop/src/index.ts:564](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L564)）。
2. 崩溃/正常 resume 的桥是 `interrupted`：持久层在写打开时补 `turn/end {kind:'interrupted'}`（`interruptedTurnClosers` @ [packages/core/session/src/repair.ts:209](../../../deepseek-harness/packages/core/session/src/repair.ts#L209)，调用点 [`packages/session/session-data-persisted/src/index.ts:63`](../../../deepseek-harness/packages/session/session-data-persisted/src/index.ts#L63)），投影据此把 `pending` 转成 `interrupted`，`initializeAgent` 在 `agent/created` 之**前**调 `restoreInterrupted()`（`agent.inbox.restoreInterrupted()` @ [packages/core/agent-loop/src/index.ts:625](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L625)）把未消费输入放回 `next-turn` 队首。
3. fork 不继承 claim（`session/end-seed` 分支 @ [packages/core/agent-loop/src/inbox.ts:113](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L113)），因为父 Session 的未开 step 属于父进程，子分支重放它会造成重复消费。

**常见误解.** ① 「claim 会从日志消失」——不会，claim 只是 splice 的语义解释；`turn/end` 才结算。② 「`agent/inbox/claimed` 能还原批次」——它是逐条 emit，批次边界只能从 splice 坐标重建。③ 「resume 会把所有未消费输入都还回来」——只还 `interrupted` 那一份；reject/blocked 与「首个 enter 改写为空」都把 claim 结算成丢弃（`turn/end` 分支 @ [packages/core/agent-loop/src/inbox.ts:108](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L108) 只在 interrupted 时保留）。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `ReactLoopAgent` | [`packages/core/agent-loop/src/agent.ts:111`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111) | turn/step 状态机实现 |
| 2 | `Phase` | [`packages/core/agent-loop/src/agent.ts:52`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L52) | idle / maintenance / running 单值 phase |
| 3 | `setPhase` | [`packages/core/agent-loop/src/agent.ts:159`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L159) | 状态跃迁并只在跨 idle⇄running 时发 `agent/status` |
| 4 | `wakeDriver` | [`packages/core/agent-loop/src/agent.ts:232`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L232) | 起 driver 或闩锁 `wakeRequested` |
| 5 | `kick` | [`packages/core/agent-loop/src/agent.ts:271`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L271) | `while (await this.turn())` 的驱动循环 |
| 6 | `preStep` | [`packages/core/agent-loop/src/agent.ts:286`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L286) | claim → selection → ToolStep → assemble → `agent/pre-step` |
| 7 | `claim` | [`packages/core/agent-loop/src/inbox.ts:201`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L201) | 取 next-step 全批 + 可选一条 next-turn |
| 8 | `ToolStep` | [`packages/core/agent-loop/src/agent.ts:295`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L295) | 本步工具快照捕获点 |
| 9 | `agent/pre-step` | [`packages/core/agent-loop/src/agent.ts:299`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L299) | 请求推导前唯一 waterfall |
| 10 | `turn` | [`packages/core/agent-loop/src/agent.ts:315`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L315) | 一个 turn 的开闭与 step 循环 |
| 11 | `turn/start` | [`packages/core/agent-loop/src/agent.ts:324`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324) | 先于 claim 的耐久开轮 |
| 12 | `agent/inbox/claimed` | [`packages/core/agent-loop/src/inbox.ts:205`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L205) | claim 后的逐条 live 通知 |
| 13 | `abortedCancelCause` | [`packages/core/agent-loop/src/agent.ts:93`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L93) | 把实时 reason 复制成可记录的 cause |
| 14 | `turn/end` | [`packages/core/agent-loop/src/agent.ts:410`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410) | 唯一收轮点，也是 claim 的结算点 |
| 15 | `step` | [`packages/core/agent-loop/src/agent.ts:423`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L423) | 一次（可重试的）模型请求 + 工具批次 |
| 16 | `prepareRequest` | [`packages/core/agent-loop/src/agent.ts:595`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L595) | `agent/request` → 路由校验 → `prepareCall` |
| 17 | `agent/request` | [`packages/core/agent-loop/src/agent.ts:613`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L613) | 已废弃的 controls waterfall |
| 18 | `prepareCall` | [`packages/core/agent-loop/src/agent.ts:626`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L626) | 绑定适配器，发生在写 user/system 之前 |
| 19 | `buildRequest` | [`packages/core/agent-loop/src/agent.ts:638`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638) | header/context 日志 + 派生并冻结请求 |
| 20 | `AssistantStreamAttempt` | [`packages/core/agent-loop/src/agent.ts:462`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L462) | 每次尝试一个帧与流的累加器 |
| 21 | `agent/assistant-stream` | [`packages/core/agent-loop/src/agent.ts:468`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L468) | 过程内 start/chunk/end 帧发射 |
| 22 | `live.start` | [`packages/core/agent-loop/src/agent.ts:474`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L474) | 首帧标记 |
| 23 | `AssistantStreamAttempt` | [`packages/core/agent-loop/src/assistant-stream.ts:19`](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L19) | 帧/耐久结算的实现 |
| 24 | `settle` | [`packages/core/agent-loop/src/assistant-stream.ts:79`](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L79) | 先写耐久事件再发 `end{committed}` |
| 25 | `abandon` | [`packages/core/agent-loop/src/assistant-stream.ts:101`](../../../deepseek-harness/packages/core/agent-loop/src/assistant-stream.ts#L101) | 无耐久结算时的 `end{abandoned}` |
| 26 | `assistant/message` | [`packages/core/agent-loop/src/agent.ts:557`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L557) | 成功锚点，内嵌 compact stream |
| 27 | `assistant/attempt` | [`packages/core/agent-loop/src/agent.ts:504`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L504) | 失败/中断/重试的 log-only 结算 |
| 28 | `agent/request-error` | [`packages/core/agent-loop/src/agent.ts:531`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L531) | step 内、step/end 之前的重试决策 |
| 29 | `tools.execute` | [`packages/core/agent-loop/src/agent.ts:572`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L572) | 交给工具管道（FLOW-06 的入口） |
| 30 | `step/end` | [`packages/core/agent-loop/src/agent.ts:375`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L375) | finally 写入，成功失败都写 |
| 31 | `agent/turn-stopping` | [`packages/core/agent-loop/src/agent.ts:379`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L379) | serial 终态检查点，可 steer 续轮 |
| 32 | `returnClaims` | [`packages/core/agent-loop/src/agent.ts:400`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L400) | `turn/end` 之前归还未开步的 claim |
| 33 | `agent/status` | [`packages/core/agent-loop/src/agent.ts:164`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L164) | idle⇄running 的过程内通知 |
| 34 | `cancel` | [`packages/core/agent-loop/src/agent.ts:189`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L189) | 清队列 + abort 当前 phase |
| 35 | `agent/error` | [`packages/core/agent-loop/src/agent.ts:267`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L267) | 失败在活跃边界的即时上报 |
| 36 | `ReactLoopInbox` | [`packages/core/agent-loop/src/inbox.ts:138`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L138) | 队列/claim 的命令门面 |
| 37 | `inboxProjectionDefinition` | [`packages/core/agent-loop/src/inbox.ts:94`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L94) | 队列与 claim 的唯一折叠定义 |
| 38 | `apply` | [`packages/core/agent-loop/src/inbox.ts:101`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L101) | splice/step/start/turn/end 的结算分支 |
| 39 | `restoreInterrupted` | [`packages/core/agent-loop/src/inbox.ts:169`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L169) | resume 时归还 interrupted claim |
| 40 | `clear` | [`packages/core/agent-loop/src/inbox.ts:189`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L189) | 取消时清空并置 claimDiscarded |
| 41 | `agent/inbox/spliced` | [`packages/core/agent-loop/src/inbox.ts:309`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L309) | 每次队列变更的唯一耐久来源 |
| 42 | `RuntimeContextProjection` | [`packages/core/agent-loop/src/runtime-context.ts:37`](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L37) | runtime-context 快照的保留与失效跟踪 |
| 43 | `project` | [`packages/core/agent-loop/src/runtime-context.ts:76`](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L76) | 按 sections 差异产出 system-reminder 候选 |
| 44 | `AgentLoop` | [`packages/core/agent-loop/src/index.ts:284`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L284) | 工厂 + 两套 projection 的注册者 |
| 45 | `initializeAgent` | [`packages/core/agent-loop/src/index.ts:457`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L457) | 创建/恢复的唯一初始化与 teardown 边界 |
| 46 | `createAgent` | [`packages/core/agent-loop/src/index.ts:716`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L716) | `ctx.agents.create` 的真实入口 |
| 47 | `resume` | [`packages/core/agent-loop/src/index.ts:792`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L792) | 写打开 + 读历史 + 发布 |
| 48 | `restoreInterrupted` | [`packages/core/agent-loop/src/index.ts:625`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L625) | 在 `agent/created` 之前恢复输入 |
| 49 | `turnBoundaryOf` | [`packages/core/agent-loop/src/index.ts:561`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L561) | 从投影取 `lastTurn` 传给新驱动 |
| 50 | `AgentRegistry` | [`packages/core/agent/src/index.ts:291`](../../../deepseek-harness/packages/core/agent/src/index.ts#L291) | `ctx.agents`：工厂转发 + initiator 追踪 |
| 51 | `withInitiator` | [`packages/core/agent/src/index.ts:391`](../../../deepseek-harness/packages/core/agent/src/index.ts#L391) | driver 整段前台生命周期挂因果父 |
| 52 | `announce` | [`packages/core/agent/src/index.ts:620`](../../../deepseek-harness/packages/core/agent/src/index.ts#L620) | 串行派发 `agent/created` |
| 53 | `agent/created` | [`packages/core/agent/src/index.ts:633`](../../../deepseek-harness/packages/core/agent/src/index.ts#L633) | 创建完成的唯一外部边 |
| 54 | `AgentEventDispatch` | [`packages/core/agent/src/dispatch.ts:54`](../../../deepseek-harness/packages/core/agent/src/dispatch.ts#L54) | emit/serial/waterfall 三态派发器 |
| 55 | `emit` | [`packages/core/agent/src/dispatch.ts:120`](../../../deepseek-harness/packages/core/agent/src/dispatch.ts#L120) | 逐 listener 吞异常，不能否决流程 |
| 56 | `waterfall` | [`packages/core/agent/src/dispatch.ts:143`](../../../deepseek-harness/packages/core/agent/src/dispatch.ts#L143) | 必须 `next()` 才能继续链 |
| 57 | `agent/pre-step` | [`packages/core/agent/src/runtime-types.ts:351`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L351) | 声明：messages/turn/step/signal/modelSelection |
| 58 | `agent/request` | [`packages/core/agent/src/runtime-types.ts:374`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L374) | 声明 + `@deprecated` 契约 |
| 59 | `agent/request-error` | [`packages/core/agent/src/runtime-types.ts:390`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L390) | 声明：failure/retryPolicy/signal |
| 60 | `agent/turn-stopping` | [`packages/core/agent/src/runtime-types.ts:418`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L418) | 声明：serial，无 next |
| 61 | `PreStepDecision` | [`packages/core/agent/src/runtime-types.ts:139`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L139) | reject 与 enter 的判别联合 |
| 62 | `AssistantStreamFrame` | [`packages/core/agent/src/runtime-types.ts:155`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L155) | start/chunk/end 帧的线格式 |
| 63 | `AgentCancelCause` | [`packages/core/session/src/types.ts:181`](../../../deepseek-harness/packages/core/session/src/types.ts#L181) | user/parent/hook/disposed 四因 |
| 64 | `TurnEndReason` | [`packages/core/session/src/types.ts:225`](../../../deepseek-harness/packages/core/session/src/types.ts#L225) | 可合并扩展的结束原因联合 |
| 65 | `turn/start` | [`packages/core/session/src/types.ts:281`](../../../deepseek-harness/packages/core/session/src/types.ts#L281) | 声明：claim 之前的耐久开轮 |
| 66 | `turn/end` | [`packages/core/session/src/types.ts:290`](../../../deepseek-harness/packages/core/session/src/types.ts#L290) | 声明：结束原因与无 flush 的契约 |
| 67 | `step/start` | [`packages/core/session/src/types.ts:292`](../../../deepseek-harness/packages/core/session/src/types.ts#L292) | 声明：一次模型调用 + 它请求的工具 |
| 68 | `ToolCallRecovery` | [`packages/core/session/src/repair.ts:105`](../../../deepseek-harness/packages/core/session/src/repair.ts#L105) | 跟踪未配对 tool-call |
| 69 | `results` | [`packages/core/session/src/repair.ts:157`](../../../deepseek-harness/packages/core/session/src/repair.ts#L157) | 按 assistant 顺序合成缺失结果 |
| 70 | `TOOL_OUTCOME_UNKNOWN` | [`packages/core/session/src/repair.ts:18`](../../../deepseek-harness/packages/core/session/src/repair.ts#L18) | 已记录 `tool/call` 但无结果 |
| 71 | `TOOL_ABORTED_BEFORE_DISPATCH` | [`packages/core/tools/src/contracts.ts:373`](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L373) | 取消导致从未派发 |
| 72 | `interruptedTurnClosers` | [`packages/core/session/src/repair.ts:209`](../../../deepseek-harness/packages/core/session/src/repair.ts#L209) | resume 补 `step/end` + `turn/end{interrupted}` |
| 73 | `AgentModel` | [`packages/core/agent/src/model-selection.ts:99`](../../../deepseek-harness/packages/core/agent/src/model-selection.ts#L99) | step 开始前解析 run 的 provider/model |
| 74 | `installModelSelection` | [`packages/core/agent/src/model-selection.ts:160`](../../../deepseek-harness/packages/core/agent/src/model-selection.ts#L160) | pre-step 里插「model changed」而不拒绝 |

## 5. 边界说明

- **本流程不解释 LLM 协议细节**：`llm/stream` 的 waterfall 语义、chunk 类型、适配器能力协商属于 FLOW-05；本文只到「把冻结请求交给绑定好的 prepared call」为止。
- **不解释工具执行内部**：`tools.execute` 之后的分级、闸门、并发池、结果整形属于 FLOW-06；本文只记录「批次如何决定 step 是否欠一次请求」与「失败/取消时补了哪两个错误码」。
- **不解释提示词装配**：`systemPrompt.assemble`/`refreshContext`/`systemUpdates` 的节点级语义属于 FLOW-07；本文只记录调用顺序与「装配在 pre-step 之前、重试不重装配」。
- **不解释 UI 渲染**：`agent/assistant-stream` 如何被 Web/ACP/headless 消费属于 FLOW-11；本文只记录帧的三种形态与耐久结算的对应关系。
- **结论全部为静态阅读**：本树没有 `node_modules`/构建产物，无法执行，`unverifiable` 中已列。

## 6. 与其他流程的衔接

- **H-TREE-TO-AGENT（in, FLOW-02）**：插件树就绪后 `ctx.agents` 才能解析出 factory；本流程从 `AgentRegistry` @ [packages/core/agent/src/index.ts:291](../../../deepseek-harness/packages/core/agent/src/index.ts#L291) 起算，`create`/`resume` 只是转发。
- **H-TURN-TO-LLM（out, FLOW-05）**：step 在 `prepareCall` 之后把冻结请求交给 `stream` @ [packages/llm/llm/src/index.ts:173](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173)；此后 chunk 语义、重试策略、适配器能力都归 FLOW-05。
- **H-TURN-TO-TOOL（out, FLOW-06）**：`tools.execute` 携带 `{calls, signal, agent, log:{turn,step}, maxParallelToolCalls, toolStep}`，`ToolExecutionPipeline` @ [packages/core/tools/src/pipeline.ts:88](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L88) 接手。
- **H-TURN-TO-SUBAGENT（out, FLOW-09）**：委派工具的调用发生在工具批次内，子代理通过 `SubagentRuntime` @ [packages/subagent/subagent/src/index.ts:198](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198) 进入自己的创建/恢复流程，本流程只保证 `log:{turn,step}` 与取消 signal 已就位。
- **H-TURN-TO-UI（out, FLOW-11）**：`agent/assistant-stream` 帧与 `turn/*`、`step/*` 耐久事件是 UI 的全部输入；UI 侧从 `ReactLoopAgent` @ [packages/core/agent-loop/src/agent.ts:111](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111) 产出的这两类信号渲染，不回写流程状态。

## 7. open_questions

1. `agent/request` 在当前树内**没有生产 listener**（全仓 `on('agent/request'` 只命中 tests/ 和 api-catalog 生成物），声明已 `@deprecated`。仓库外是否仍有部署依赖它改采样等 controls，本树无法判定。
2. `assistantStreamRevision` 是「每个 attached Agent 生命周期单调」（`private assistantStreamRevision = 0` @ [packages/core/agent-loop/src/agent.ts:130](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L130)），契约写明 replacement restarts at 1（`revision` 注释 @ [packages/core/agent/src/runtime-types.ts:159](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L159)），resume 后从 1 重新开始；UI 消费者在重连/换 Agent 实例后是否按新 revision 重置增量状态，本次只读了 session-controller 的累加器入口，未逐个客户端核实。
3. 无 persistence 的内存 Session 若在 `turn/start` 与 `turn/end` 之间硬崩溃，没有 `interruptedTurnClosers` 的落盘机会，`claim.pending` 的恢复路径在本树内未找到；有持久层时该窗口由写打开时的补写覆盖。
