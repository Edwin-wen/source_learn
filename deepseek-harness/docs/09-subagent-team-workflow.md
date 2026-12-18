---
doc_id: FLOW-09
title: 子代理、团队与工作流
owner: flow-delegation
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["SubagentRuntime 与 6 个 provider", "tool-subagent 与 tool-subagent-control 模型面", "activation 树与命名", "inbox 等待与 send_message", "Agent Teams 任务板", "Workflow 缝与脚本编排", "与主 turn 的并发与取消"]
scope_out: ["子代理内部复用 FLOW-03 的 loop(不重写)", "SDK 传输细节(FLOW-10)"]
entry_anchor: "`SubagentRuntime` @ packages/subagent/subagent/src/index.ts:198"
exit_anchor: "`TeamService` @ packages/team/agent-team/src/index.ts:46"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TURN-TO-SUBAGENT"
    from: "委派工具在 turn 内创建子代理"
    to: "`SubagentRuntime` @ packages/subagent/subagent/src/index.ts:198"
  - peer: FLOW-06
    direction: in
    anchor_id: "H-TURN-TO-TOOL"
    from: "subagent/workflow/team 工具都是工具管道里的一种工具，取消信号由 exec.signal 带入"
    to: "`ToolExecutionPipeline` @ packages/core/tools/src/pipeline.ts:88"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "provider 子进程的真实退出时序与 platform 信号阶梯（只能读代码，不能跑）", "provider 侧 KV-cache 前缀复用是否真的命中（代码只保证请求头字节相等，不保证服务端缓存）"]
conflicts:
  - claim: "`packages/team/agent-team/README.md:59` 说配置里出现 `maxMembers`/`maxMessageBytes`/`disposalTimeoutMs` 时「does not activate, and dsh names the key in its startup warning」"
    doc: "packages/team/agent-team/README.md:59"
    code: "`const REMOVED_CONFIG_KEYS = ['maxMembers', 'maxMessageBytes', 'disposalTimeoutMs'] as const` @ packages/team/agent-team/src/index.ts:35；命中即在构造器里 `throw new TeamError(...)` @ packages/team/agent-team/src/index.ts:63-67"
    resolution: "以代码为准：这三个 key 命中是**构造器抛错**，走 Cordis fiber 的加载失败路径（`this.ctx.logger.error(reason)` @ vendor/cordis/src/fiber.ts:717 与 `entry` 变 inactive），不是「warning 后继续以默认值激活」。README 的 upgrade 语义没错（该 row 确实不生效），但「startup warning」这个描述与 `throw` 的事实不符。"
  - claim: "`.agents/notes/implemented/architecture/2026-08-10-fork-children-stay-one-shot.md:17` 让 fork 子代理用 `send_message({ agent_id, message })` 回传结果"
    doc: ".agents/notes/implemented/architecture/2026-08-10-fork-children-stay-one-shot.md:17"
    code: "`send_message` 的参数名是 `agent`，不是 `agent_id`：`agent: { type: 'string', required: true, description: 'The name of another agent in your subagent tree, as shown by list_agents.' }` @ packages/subagent/tool-subagent-control/src/index.ts:51-55；改名原因见 `.agents/notes/implemented/architecture/2026-11-02-subagent-catalog-names.md:39`"
    resolution: "以代码为准：字段名 `agent`。2026-11-02 的 catalog-names note 已显式记录 `send_message`/`interrupt_agent` 把 `agent_id` 改名为 `agent`，所以这条是 08-10 note 未随改名更新的残留，不是运行时缺陷。"
open_questions:
  - "`SubagentRuntime.prompt`（`@Remote({ name: 'prompt' })` @ packages/subagent/subagent/src/index.ts:490）的 `delivery: 'queue' | 'steer'` 语义在 manager 侧如何分流到 `followup`/`steer`？本树只看到 `deliver()` 里 `delivery === 'steer' ? agent.steer : agent.followup` @ packages/subagent/subagent/src/manager.ts:835，但 `SubagentPromptRequest.delivery` 的类型与校验在 `control-types.ts`/`control.ts`，未逐行读完，故不给闭合结论。"
  - "外部 provider 的 `runId`/`childId` 都是 `brandString<SessionId>(randomUUID())`（如 `@ packages/subagent/subagent-dsh-sdk/src/run.ts:235`、`@ packages/subagent/subagent-acp/src/run.ts:341`），这些 id 并非真实 Session；它们出现在 `subagent/start` 事件的 `id` 字段（`SubagentRunInfo.id` @ packages/subagent/subagent/src/types.ts:114）。哪些 host 消费者会把该 id 当作可打开的 Session id 使用，未在本流程范围内查清。"
  - "workflow-ptc 的并发槽位（`maxConcurrentAgents`）与 subagent 自身的 `maxActiveSubagents`（默认 8，@ packages/subagent/subagent/src/index.ts:201）是两套独立限流。两者相乘的最坏情况（workflow 默认 min(16, cores-2) × 8 = 最高 128 个在跑 child）是否有意为之、是否有部署侧约束，代码里没有说明。"
---

# 子代理、团队与工作流

## 1. 一句话总览

`ctx.subagents` 是一个**按名字注册 provider 的 activation 注册表**：它把「起一个子代理」统一成 `startActivation(spec)`，把「和它说话」统一成 `sendMessage(sender, targetId, …)`，把「收掉它」统一成 `dispose()` / `drainDescendants([root])`；6 个 provider 只负责「子代理跑在哪个执行体里」这一件事，本地两个（spawn、fork）只提供一份「要不要用父历史做 seed」的数据，外部四个（dsh-sdk、claude-code、codex、acp）只提供一次性执行句柄。Agent Teams 不是第 7 种执行体，它在同一个 subagent 树上加一块**任务板**（策略），Workflow 不是第 7 种执行体，它在 PTC 沙箱子进程里加一个**脚本编排器**（扇出），两者都复用同一个 `startActivation`。

## 2. 时序图

以「主 turn 里模型调用 `subagent` 工具 → 子代理跑完 → 结果回到主 turn」为主线，标注进程边界。

```mermaid
sequenceDiagram
    autonumber
    participant UI as 客户端 / 调用方
    participant AgentLoop as AgentLoop（主 Agent，进程 A）
    participant Pipe as ToolExecutionPipeline（进程 A）
    participant Tool as tool-subagent<br/>`apply`（进程 A）
    participant RT as SubagentRuntime<br/>startActivation（进程 A）
    participant Mgr as SubagentManager<br/>startLocal（进程 A）
    participant Prov as 选中的 provider<br/>prepareContinuable / start（进程 A 或 进程 B）
    participant Child as 子 Agent / 子进程
    participant Parent as 主 Agent inbox（进程 A）

    UI->>AgentLoop: 用户消息进入 turn
    AgentLoop->>Pipe: tools.execute({calls, signal, agent, log})
    Pipe->>Tool: execute(args, exec)
    Note over Tool: 校验 provider capabilities<br/>解析 preset / 路由 / maxDepth
    Tool->>RT: startActivation({provider, label, prompt, parent, signal: exec.signal, delivery:'parent'})
    RT->>RT: expectProvider + assertCapabilities
    RT->>Mgr: startLocal / startExternal（按 provider 有无 prepareContinuable 分流）
    Mgr->>Mgr: trackStartup（把启动纳入 drain 观察）
    Mgr->>Mgr: rootPool(root).reserve(maxActiveSubagents)
    Mgr->>Prov: prepareContinuable({sessionId, cwd, parent, signal})
    Prov-->>Mgr: ContinuableCreateSpec（spawn: {}；fork: {seed}）
    Mgr->>Child: agents.create({seed, meta, agentOptions, setup})
    Note over Child: setup 内追加 descriptor / model selection<br/>并 attachStructuredRuntime
    Mgr->>Parent: establishCatalogChild（父 Session 追加 subagent/catalog）
    Mgr->>Mgr: submitMaterialized → deliver('queue') 初始任务
    Mgr-->>RT: 发布 subagent/start 生命周期事件
    RT-->>Tool: SubagentActivation{childId, name, result, dispose}
    Tool-->>Pipe: {kind:'activation', name}
    Pipe-->>AgentLoop: tool result（模型看到 "started subagent <name>"）

    Note over Child: 子代理自己跑一次完整 turn（FLOW-03 的 loop）
    Child->>Child: turn/end
    Mgr->>Mgr: watchLocalSettlement 观察到 idle 且无 pending input
    Mgr->>Mgr: finishDisposal → captureLocalResult
    Mgr->>Mgr: notifySettlement（构造 subagent-settled 通知）
    Mgr->>Parent: sendWaking(parent, message, 'queue'|'steer')
    Mgr->>Mgr: emitLifecycle('subagent/end')
    Mgr-->>Tool: activation.result resolve

    Note over AgentLoop: 主 turn 结束时 host 侧等待子代理
    AgentLoop->>RT: waitForTreeWork(root)（由 headless / sdk / acp host 调用）
    RT->>Mgr: 等每个 child whenIdle + materializations
    Mgr-->>AgentLoop: 是否还有进行中的树内工作
```

同一张图里的三条**替代路径**（画在一起会失真，单列）：

- **外部 provider**（`dsh-sdk` / `claude-code` / `codex` / `acp`）：`Mgr.startExternal` 调 `provider.start(...)`，provider 自己 spawn 子进程、建自己的会话，返回 `SubagentRun{id, result, dispose}`；`delivery: 'parent'` 时仍会进父 catalog，但**永不接受后续消息**。
- **Workflow**：`tool-workflow` → `ctx.workflowEngine.start()` → `PtcWorkflowEngine.start` 在 PTC 子进程里跑脚本，脚本每次 `agent()` 由 host 侧 `PtcWorkflowRun.startChild` 调 `subagents.startActivation({delivery:'caller'})`，**断开**父通知链路，结果由 `run.result` 直接返回脚本。
- **Agent Teams**：不新增执行体；只在根 Session 上开 `team/mode`，给树内 Agent 增删 4 个 `team_task_*` 工具与 `team:policy` 提示词段。

## 3. 分阶段正文

### 3.1 阶段 A：注册表与 provider 契约

**做什么.** `SubagentRuntime` 只做四件事：按名字注册 provider、把 `startActivation` 的请求先按 `capabilities` 校验再绑到**那一个** provider 实例上、维护 provider 增删的生命周期事件、对外暴露 5 个 `@Remote` 方法给浏览器/网关。

**代码锚点.**
- `SubagentRuntime` @ [packages/subagent/subagent/src/index.ts:198](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198)，`static inject = ['workingDirectory', 'sessionProjections']` @ [packages/subagent/subagent/src/index.ts:203](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L203)。
- `registerProvider(provider: SubagentProvider): () => void` @ [packages/subagent/subagent/src/index.ts:601](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L601)：先拒绝「两个执行方法都不实现」的 provider，再用 `ctx.effect(function* …)` 把 `providers.set` 与 `providers.delete` 配成一对，注册期发出 `subagent/provider-added`、注销期发出 `subagent/provider-removed`。
- `startActivation` @ [packages/subagent/subagent/src/index.ts:276](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L276)：`expectProvider` → `assertCapabilities` @ [packages/subagent/subagent/src/index.ts:659](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L659) → 校验 `ctx.get('agents')?.get(spec.parent.id) === spec.parent`（必须是**同一个活的**父 Agent）→ 用 `provider.prepareContinuable?.bind(provider)` 的有无决定走 `manager.startLocal` 还是 `manager.startExternal` @ [packages/subagent/subagent/src/index.ts:288-300](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L288-L300)。
- `SubagentProvider` @ [packages/subagent/subagent/src/types.ts:331](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L331)：`start?` 与 `prepareContinuable?` 二选一；`inheritsParentContext` 只是「描述」，JSDoc 明确说它「is descriptive, not a service-validated start capability」@ [packages/subagent/subagent/src/types.ts:341](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L341)。
- `SubagentCapabilities` @ [packages/subagent/subagent/src/types.ts:140](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L140) 四个布尔位：`agentOptions` / `agentPreset` / `outputSchema` / `depthLimit`。

**为什么这么设计.** `startActivation` 用「绑定的闭包」而不是「provider 名查找」是为了让启动期间 provider 被 HMR 换掉时**不可能**用旧能力校验配新实现：`assertProviderCurrent` 在每次 dispatch 前比对实例身份，不符就抛 `PROVIDER_CHANGED`（[`@ packages/subagent/subagent/src/index.ts:632-636`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L632-L636)）。同一条理由在 tool 侧再出现一次：tool-subagent 在路由 preflight 后重新比对 `ctx.subagents.getProvider(config.provider) !== subagentProvider`（[`@ packages/subagent/tool-subagent/src/index.ts:333-338`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L333-L338)）。这对应 `.agents/notes/implemented/simplification/2026-09-17-unified-subagent-activations.md:13` 的「`startActivation()` is the consumer entry point for every provider」。

**常见误解.** 「`inheritsParentContext` 决定子代理继承多少能力」——不对。它**只**决定 tool 描述里那句措辞（`providerWording` @ [packages/subagent/tool-subagent/src/index.ts:120](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L120)），真正决定「子代理能不能选独立 preset」的是 `capabilities.agentPreset` **且** `inheritsParentContext === false`（[`@ packages/subagent/subagent/src/index.ts:660`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L660)；tool 侧同一条件 [`@ packages/subagent/tool-subagent/src/preset-selection.ts:53-57`](../../../deepseek-harness/packages/subagent/tool-subagent/src/preset-selection.ts#L53-L57)）。所以 fork 的 `agentPreset` 只能是 false，尽管它确实支持 `agentOptions`/`outputSchema`/`depthLimit`。

### 3.2 阶段 B：6 个 provider 的进程模型与会话归属

这是本流程的**核心对照表**，全部来自代码，不来自 README 推断。

| provider（注册名默认值） | 进程模型 | 会话归属 | 取消方式 | 适用场景 |
|---|---|---|---|---|
| `spawn` | 同进程：`ctx.agents.create` 造一个子 `Agent`，共用同一个 Cordis context（`prepareContinuable` @ [packages/subagent/subagent-spawn-in-process/src/index.ts:50](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L50) 返回 `{}`） | 子代理有**自己的 Session**（新 `SessionId`），持久化后可冷恢复；历史**不继承**（`inheritsParentContext = false` @ [packages/subagent/subagent-spawn-in-process/src/index.ts:46](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L46)） | manager 侧 `agent.cancel({kind})` + `dispose()`（[`@ packages/subagent/subagent/src/manager.ts:1264`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1264)） | 独立、自包含的子任务；需要续聊、需要独立 preset（`capabilities` 四项全 true @ [packages/subagent/subagent-spawn-in-process/src/index.ts:39-44](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L39-L44)） |
| `fork` | 同进程，同 spawn，唯一差别是 `prepareContinuable` 返回父日志的**已完成 turn 前缀**（`completedTurnPrefix` @ [packages/subagent/subagent-fork-in-process/src/index.ts:46](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L46)，`prepareContinuable` @ [packages/subagent/subagent-fork-in-process/src/index.ts:71](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L71)） | 子代理有自己的 Session，但**开头是一段父 Session 的 seed**（`seed` 交给 `agents.create({seed, parentSource})` @ [packages/subagent/subagent/src/manager.ts:1055-1066](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1055-L1066)）；`inheritsParentContext = true` @ [packages/subagent/subagent-fork-in-process/src/index.ts:67](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L67) | 同 spawn（本地 Agent 路径） | 子任务要接着本对话做（review、续写、跟进）；可续聊，但不能选独立 preset（`agentPreset: false` @ [packages/subagent/subagent-fork-in-process/src/index.ts:62](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L62)） |
| `dsh-sdk` | **独立进程**：一个完整的 DSH runtime，走 stdio JSON-RPC（`DeepSeekHarness` @ [packages/subagent/subagent-dsh-sdk/src/run.ts:117](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L117)；子 session id 由 `session-<uuid>` 造成 @ [packages/subagent/subagent-dsh-sdk/src/run.ts:296](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L296)） | 会话属于**子 runtime**，父侧只持有一个 `SessionId` 形状的 run id（`brandString<SessionId>(randomUUID())` @ [packages/subagent/subagent-dsh-sdk/src/run.ts:235](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L235)）；`inheritsParentContext = false` @ [packages/subagent/subagent-dsh-sdk/src/index.ts:128](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/index.ts#L128) | 无线上 cancel：`settleRunResult` 先本地判定 `aborted`，再由 `subprocessRunHandle.dispose()` 走 bounded `shutdown` + 进程阶梯（注释 @ [packages/subagent/subagent-dsh-sdk/src/run.ts:366-368](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L366-L368)；句柄 @ [packages/subagent/subagent/src/out-of-process.ts:206](../../../deepseek-harness/packages/subagent/subagent/src/out-of-process.ts#L206)） | 需要「另一个配置好的 DSH」跑任务（独立 profile / patch 组合 / 独立模型路由）；只支持 `agentOptions`（`SDK_START_CAPABILITIES` @ [packages/subagent/subagent-dsh-sdk/src/index.ts:100-103](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/index.ts#L100-L103)） |
| `claude-code` | **独立进程**：官方 Claude Agent SDK 起真实 CLI，进程交给共享 subprocess seam 管理（`spawn: spawnSpec => this.ctx.subprocess.spawn(spawnSpec)` @ [packages/subagent/subagent-claude-code/src/index.ts:106](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/index.ts#L106)） | 会话归 Claude Code 自己，且 `persistSession: false` @ [packages/subagent/subagent-claude-code/src/run.ts:330](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L330)——**没有**可恢复会话；`inheritsParentContext = false` @ [packages/subagent/subagent-claude-code/src/index.ts:75](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/index.ts#L75) | `AbortController` 交给 SDK（`abortController: controller` @ [packages/subagent/subagent-claude-code/src/run.ts:326](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L326)），`requestCancel` 触发 abort @ [packages/subagent/subagent-claude-code/src/run.ts:395-401](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L395-L401)，`disposeClaudeCodeChild` 里 `query?.close()` + `child.terminate()` + `waitForExit()` @ [packages/subagent/subagent-claude-code/src/run.ts:270-300](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L270-L300) | 需要**真正的 Claude Code 行为**（原生权限模式、原生工具）；一次性，`capabilities = NO_START_CAPABILITIES` @ [packages/subagent/subagent-claude-code/src/index.ts:74](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/index.ts#L74) |
| `codex` | **独立进程**：`codex app-server --stdio`（argv 由 `codexAppServerArgv` 固定 @ [packages/subagent/subagent-codex/src/run.ts:135-137](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L135-L137)），经 `ctx.subprocess.spawn` 起 @ [packages/subagent/subagent-codex/src/run.ts:236](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L236) | 会话归 Codex 的**ephemeral thread**（`thread/start` 带 `ephemeral: true` @ [packages/subagent/subagent-codex/src/wire.ts:290-300](../../../deepseek-harness/packages/subagent/subagent-codex/src/wire.ts#L290-L300)）；`persistSession` 概念不存在，thread 本身就是临时的 | `wire.interrupt()` → 协议 `turn/interrupt`（[`@ packages/subagent/subagent-codex/src/wire.ts:382-389`](../../../deepseek-harness/packages/subagent/subagent-codex/src/wire.ts#L382-L389)），叠加本地 `runAbort` + 进程阶梯 @ [packages/subagent/subagent-codex/src/run.ts:307-312](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L307-L312) | 需要原生 Codex 行为；一次性，`NO_START_CAPABILITIES` @ [packages/subagent/subagent-codex/src/index.ts:64](../../../deepseek-harness/packages/subagent/subagent-codex/src/index.ts#L64) |
| `acp` | **独立进程**：任意符合 ACP 的子代理可执行文件，命令行来自配置（`command`/`args` @ [packages/subagent/subagent-acp/src/index.ts:56-64](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L56-L64)），经 `ctx.subprocess.spawn` 起 @ [packages/subagent/subagent-acp/src/index.ts:112](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L112) | 会话归子 ACP agent：`session/new` 返回的 `sessionId` 被 `Reflect.get` 取出（[`@ packages/subagent/subagent-acp/src/run.ts:493-500`](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L493-L500)），父侧 run id 是另一个 uuid（`const id = brandString<SessionId>(randomUUID())` @ [packages/subagent/subagent-acp/src/run.ts:341](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L341)）；`inheritsParentContext = false` @ [packages/subagent/subagent-acp/src/index.ts:88](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L88) | 先 best-effort `session/cancel` 通知（`agent.notify(methods.agent.session.cancel, …)` @ [packages/subagent/subagent-acp/src/run.ts:471](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L471)），进程 teardown 才是权威；`disposeAcpChild` @ [packages/subagent/subagent-acp/src/run.ts:192](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L192) | 要接**第三方 ACP 生态**；一次性，`capabilities` 四项全 false @ [packages/subagent/subagent-acp/src/index.ts:81-86](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L81-L86) |

**必答问题 1：续聊靠什么维持.**

| provider | 同一 Session？ | 同一进程？ | 能续聊？ |
|---|---|---|---|
| spawn | 是（子 Session 持久化，`resumeSessionId` 恢复 @ [packages/subagent/subagent/src/manager.ts:1043](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1043)） | 是（同 Cordis context） | **能**——`prepareContinuable` 存在即「local activation」，`sendMessage` 可冷恢复 |
| fork | 是（子 Session，开头含父 seed） | 是 | **能**，且冷恢复重放的是**当时**的 seed，不会重新 fork 父的新历史（注释 @ [packages/subagent/subagent-fork-in-process/src/index.ts:72-74](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L72-L74)） |
| dsh-sdk | 否 | 否 | **不能**——`prepareContinuable` 未实现，`startActivation` 走 `startExternal`，`requireLocalActivation` 对外部实例抛 `NOT_CONTINUABLE`（[`@ packages/subagent/subagent/src/activation.ts:131-135`](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L131-L135)） |
| claude-code | 否 | 否 | **不能**（`persistSession: false`） |
| codex | 否 | 否 | **不能**（`ephemeral: true`） |
| acp | 否 | 否 | **不能**（子 agent 自持 session，父侧无恢复入口） |

这条分界的**代码判据**只有一行：`provider.prepareContinuable !== undefined`（[`@ packages/subagent/subagent/src/index.ts:288`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L288)）。本地两个 provider 各实现一次，外部四个一次都没实现——`grep prepareContinuable` 在本树只命中 spawn/fork（[`@ packages/subagent/subagent-spawn-in-process/src/index.ts:50`](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L50)、[`@ packages/subagent/subagent-fork-in-process/src/index.ts:71`](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L71)）。

**必答问题 2：fork 与 spawn 的差别.**

差别**只有 seed**，其他全部共享。`ForkInProcessProvider` 与 `SpawnInProcessProvider` 的 `capabilities` 唯一不同是 `agentPreset`（fork false @ [packages/subagent/subagent-fork-in-process/src/index.ts:62](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L62)，spawn true @ [packages/subagent/subagent-spawn-in-process/src/index.ts:41](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L41)），`inheritsParentContext` 一真一假。seed 的构造规则：读父日志，`findLast(e => e.type === 'turn/end')`，切到该 `seq` 闭区间（[`@ packages/subagent/subagent-fork-in-process/src/index.ts:47-51`](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L47-L51)）——**正在飞的那个 turn 被排除**，因为它没有配平的 `turn/end`，不能作为合法的子 Session 前缀。适用场景来自 `.agents/notes/implemented/architecture/2026-08-10-fork-children-stay-one-shot.md:11`：fork 付 token 换 provider 侧前缀复用，「a child request whose leading bytes match the parent's does not prefill the shared span again」；因此 fork 的子代理**不能**加任何 child-only 的 system-prompt section 或 tool schema，否则复用失效。这就是为什么 `send_message` 的返回指引被塞进**初始任务正文**而不是 system prompt（同一 note 的 Alternatives 段）。

**常见误解.** 「fork 会看到父代理后续的新消息」。不会。seed 是创建时的一次性快照（`prepareContinuable` 里读一次 @ [packages/subagent/subagent-fork-in-process/src/index.ts:75](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L75)），之后父代理的 turn 再也进不去。

### 3.3 阶段 C：activation 树、命名与容量

**做什么.** manager 维护一棵「以某个 root Agent 为根」的树；树成员有三种身份维度：**创建祖先链**（`ancestors`，用于鉴权与授权）、**运行时属于哪个 root**（`root`，用于容量池与 drain）、**模型可见名字**（`path`，用于 `send_message`/`list_agents`）。

**代码锚点.**
- `SubagentManager` @ [packages/subagent/subagent/src/manager.ts:146](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L146)，字段 `resident: Map<SessionId, Activation>`（进程内，绝不持久化）@ [packages/subagent/subagent/src/manager.ts:149](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L149)。
- `ancestryForChild` @ [packages/subagent/subagent/src/manager.ts:546](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L546)：`root = this.rootOf(creator)`，`ancestors = [...(creator 的 ancestors ?? []), creator.id]`——**创建祖先链与 root 是分开算的**。
- `rootOf` @ [packages/subagent/subagent/src/manager.ts:530](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L530)：优先用 resident activation 的 `root`，其次看 `session.header.origin === 'subagent'` 或 identity projection 的 seq 归属；「普通 Session fork 会开一棵独立树」。
- 容量：`ActivationPool` @ [packages/subagent/subagent/src/activation.ts:16](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L16)，`reserve(capacity)` @ [packages/subagent/subagent/src/activation.ts:29](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L29) 满了抛 `ACTIVATION_LIMIT_REACHED`；每个 root 一个池（`rootPool` @ [packages/subagent/subagent/src/manager.ts:985](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L985)，`WeakMap<Agent, ActivationPool>`）；上限来自 `maxActiveSubagents`（默认 8 @ [packages/subagent/subagent/src/index.ts:201](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L201)）。
- 命名：`ROOT_AGENT_NAME = 'lead'` @ [packages/subagent/subagent/src/names.ts:13](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L13)；合法性 `/^[a-z][a-z0-9-]{0,31}$/` 且不等于 `lead` @ [packages/subagent/subagent/src/names.ts:16-25](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L16-L25)；`joinAgentPath` @ [packages/subagent/subagent/src/names.ts:33](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L33)；`agentAddress` @ [packages/subagent/subagent/src/names.ts:44](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L44)（`''` → `lead`，`undefined` → Session id，否则完整斜杠路径）；`SiblingNameReservations.reserve` @ [packages/subagent/subagent/src/names.ts:78](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L78)（在**任何 await 之前**同步占名，防止并发兄弟重名）。
- `namesOf` @ [packages/subagent/subagent/src/manager.ts:568](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L568)；`resolveName` @ [packages/subagent/subagent/src/index.ts:349](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L349)：`lead` → root，斜杠路径逐级查 catalog，**单 token 找不到就当 Session id**（因为它可能真是），斜杠地址找不到直接抛 `AGENT_NAME_NOT_FOUND`。

**为什么这么设计.** 「名字唯一只在**直接创建者**范围内」而不是全树唯一：`SiblingNameReservations` 的 key 是 `Agent`（creator），`reserve(parent, committed, requested)` 只比对 creator 的 catalog 与 in-flight 兄弟（[`@ packages/subagent/subagent/src/names.ts:78-101`](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L78-L101)）。这样两个不同分支都可以有 `checker`，模型看到的是 `reviewer/checker` 与 `tester/checker` 两个不同地址。改名/去重的历史写在 `.agents/notes/implemented/architecture/2026-11-02-subagent-catalog-names.md:39`：`send_message`/`interrupt_agent` 把 `agent_id` 改成 `agent`，`list_agents` 去掉 parent id 与 depth，「因为完整名称已经编码了这两项」。

**常见误解.** 「`rootOf` 等于沿 `parentSession` 往上爬」。不等于：冷恢复出来的子代理，其**创建祖先**可能早已离线；`rootOf` 只认真的活 Agent，找不到就抛 `UNAUTHORIZED`/`CONTINUATION_UNAVAILABLE`。真正的「创建祖先链」另有一份 `ancestors`，而且 archive admission 还准备了**只读 header** 的降级路径 `headerAncestors` @ [packages/subagent/subagent/src/archive-admission.ts:62-75](../../../deepseek-harness/packages/subagent/subagent/src/archive-admission.ts#L62-L75)。

### 3.4 阶段 D：模型面的两套工具

**做什么.** 模型能看到的委派/协作工具分两个包，因为它们的**绑定维度**不同：`tool-subagent` 每个实例绑死**一个 provider**（可以装多个，`spawn` 与 `fork` 就是两个实例），`tool-subagent-control` 是**全局一份**、与 provider 无关。

**代码锚点.**
- `tool-subagent`：`apply` @ [packages/subagent/tool-subagent/src/index.ts:152](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L152)；`Config.provider` 必填、`toolName` 默认 `subagent`（[`@ packages/subagent/tool-subagent/src/index.ts:86-106`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L86-L106)）；工具 `environment: 'independent'` 与 `isConcurrencySafe: () => true` @ [packages/subagent/tool-subagent/src/index.ts:287](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L287)（多个委派可同批并发）；`execute` 最终只返回 `{kind:'activation', name}` @ [packages/subagent/tool-subagent/src/index.ts:358](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L358)。
- 装/卸随 provider 生命周期：`ctx.on('subagent/provider-added'/'provider-removed')` 决定 mount/unmount（[`@ packages/subagent/tool-subagent/src/index.ts:367-374`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L367-L374)）——provider 后到也能装上，provider 走掉工具就消失。
- 深度策略：`maxDepth` 可给数字或 `'provider-managed'`（[`@ packages/subagent/tool-subagent/src/index.ts:83`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L83)）；数字要求 provider 有 `depthLimit`，否则**挂载即失败**（[`@ packages/subagent/tool-subagent/src/index.ts:171-176`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L171-L176)）；系统提示里注入一段 `tool:<name>:depth` context 告诉模型「你已经到顶了，自己干」（[`@ packages/subagent/tool-subagent/src/index.ts:382-394`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L382-L394)）。
- `tool-subagent-control`：`apply` @ [packages/subagent/tool-subagent-control/src/index.ts:40](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L40) 注册 `list_agents` / `wait_agent` / `send_message` / 可选 `interrupt_agent`（`interrupt` 默认 true，false 就 `return` @ [packages/subagent/tool-subagent-control/src/index.ts:120](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L120)）。
- `send_message` 参数是 `agent`（名字）+ `message`（[`@ packages/subagent/tool-subagent-control/src/index.ts:44-61`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L44-L61)），实现只有三步：`resolveName` → `subagents.sendMessage` → 回 `{messageId}`（[`@ packages/subagent/tool-subagent-control/src/index.ts:75-84`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L75-L84)）。
- `wait_agent`：`waitForInput` @ [packages/subagent/tool-subagent-control/src/wait-agent.ts:26](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L26)，只订阅 `agent/inbox/inserted` 且只比对 `agent.inbox.nextStep`（[`@ packages/subagent/tool-subagent-control/src/wait-agent.ts:50-56`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L50-L56)）；超时 10s–3600s（[`@ packages/subagent/tool-subagent-control/src/wait-agent.ts:110`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L110)）；插件卸载时用 `lifetime.abort` 把仍在等的调用拒掉（[`@ packages/subagent/tool-subagent-control/src/wait-agent.ts:84-89`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L84-L89)）。
- `list_agents`：`registerListAgents` @ [packages/subagent/tool-subagent-control/src/list-agents.ts:44](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/list-agents.ts#L44)，只投影 `mode === 'continuable'` 的行（[`@ packages/subagent/tool-subagent-control/src/list-agents.ts:35`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/list-agents.ts#L35)），状态只有 `running`/`inactive`（`statusOf` @ [packages/subagent/tool-subagent-control/src/list-agents.ts:22](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/list-agents.ts#L22)）——**故意不暴露「是否已加载」**。
- 身份提示词：`subagent:identity` @ [packages/subagent/tool-subagent-control/src/index.ts:88](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L88)，`required: true`、`interpolate: false`；Team 模式下**不**要求子代理回传结果（`if (names.parent !== undefined && ctx.get('agentTeams')?.isEnabled(agent) !== true)` @ [packages/subagent/tool-subagent-control/src/index.ts:103](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L103)）。

**为什么这么设计.** `wait_agent` 只认「自己下一步的 inbox」而不是「全树活动」，是为了让任务板变更**不**打断等待：`.agents/notes/implemented/simplification/2026-10-29-inbox-only-agent-wait.md:11` 起写明「Queued next-turn input, other Agents' activity, and task-board changes do not end the wait」，并给了理由——「task-board commit changes shared state but does not deliver input to a member」。代码里对应的是 `waitForInput` 只挑 `nextStep` 且用 `ReportedInput` WeakMap 记住「本次 tool call 已经报过的 id」以免同一个 run_code 程序内的循环自旋（[`@ packages/subagent/tool-subagent-control/src/wait-agent.ts:17-18, 39-55`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L17-L18)）。

**必答问题 4（前半）：谁负责等待.** 三层各管一段，别混：
1. **模型层**：`wait_agent` 等的是「下一步的 inbox」，不消费、不认任务板、不认别的 Agent 的状态。
2. **单个 child 的收尾**：`watchLocalSettlement` @ [packages/subagent/subagent/src/manager.ts:1173](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1173) —— `whenIdle()` 之后过 `settlementState` @ [packages/subagent/subagent/src/manager.ts:1230](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1230)（closing? → closed；poke 变了 → retry；还有 pending input 且没失败 → wait；否则 ready），ready 才 `runMaintenance(() => close(...))`。
3. **宿主层（root 的正确收尾）**：`waitForTreeWork(root)` @ [packages/subagent/subagent/src/manager.ts:273](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L273) —— 循环等所有 child 的 `whenIdle` 与 `materializations`，返回「是否真的 join 了工作」；调用方要**再查一遍 root 是否 idle 且 seq 未变**才敢结束。四个真实消费者：headless（[`@ packages/bundle/headless/src/index.ts:414`](../../../deepseek-harness/packages/bundle/headless/src/index.ts#L414)）、SDK server（[`@ packages/sdk/server/src/server.ts:485`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L485)）、ACP session（[`@ packages/acp/acp/src/session.ts:496`](../../../deepseek-harness/packages/acp/acp/src/session.ts#L496)）、goal round driver（[`@ packages/goal/goal-round-driver/src/index.ts:179`](../../../deepseek-harness/packages/goal/goal-round-driver/src/index.ts#L179)）。
4. **树级销毁**：`drainDescendants([root])` @ [packages/subagent/subagent/src/manager.ts:311](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L311) —— 把 root 记进 `closingRoots`（此后 `assertAdmitting` 全拒）、abort 所有 in-flight materialization、`disposeRoots` 全部 resident activation。README 明确要求「hosts must await `drainDescendants([root])` before disposing the root handle」（`packages/subagent/subagent/README.md:95`）。

**常见误解.** 「子代理跑完会自动有人来收」。只有 `accept()` @ [packages/subagent/subagent/src/manager.ts:1142](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1142) 之后才启动 `watchLocalSettlement`（本地）或挂 result 的 `.then(finish)`（外部）；未 `accept` 前的失败走 `rollbackUnpublished` @ [packages/subagent/subagent/src/manager.ts:1153](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1153)。而 `delivery: 'caller'` 的 activation（workflow 用）**不**发父通知（`notifySettlement` 第一行 `if (!activation.accepted || activation.delivery === 'caller') return` @ [packages/subagent/subagent/src/manager.ts:1325](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1325)），收尾责任在调用方。

### 3.5 阶段 E：`send_message` 与冷恢复

**做什么.** 把一个模型编写的消息投给树内另一个成员；目标不在内存里就先**只恢复它一个**，不恢复它的创建祖先。

**代码锚点.**
- `SubagentRuntime.sendMessage` @ [packages/subagent/subagent/src/index.ts:386](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L386) → `SubagentManager.sendMessage` @ [packages/subagent/subagent/src/manager.ts:588](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L588)。顺序：`rootOf(sender)` → 拒绝 `sender.id === targetId`（不能发给自己）→ `assertAdmitting(sender)` → `createAgentMessage`（前缀 `Agent <name> sent a message: ` @ [packages/subagent/subagent/src/continuation-messages.ts:64-76](../../../deepseek-harness/packages/subagent/subagent/src/continuation-messages.ts#L64-L76)）→ `deliverToMember(..., delivery: 'steer')` @ [packages/subagent/subagent/src/manager.ts:1371](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1371)。
- `deliverToMember` 的三条分支：目标是 root 自己 → 直接 `sendWaking(root, …)`；目标不在 resident → `restoreTarget` 冷恢复后 `submitMaterialized`；目标在 resident → 校验 `activation.root === root`，必要时查图片模态，然后 `submitAdmitted` @ [packages/subagent/subagent/src/manager.ts:1525](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1525)。
- `deliver` @ [packages/subagent/subagent/src/manager.ts:824](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L824)：`delivery === 'steer' ? agent.steer(message) : agent.followup(message)`；`steer` 进 `next-step`、`followup` 进 `next-turn`（[`@ packages/core/agent-loop/src/agent.ts:177-187`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L177-L187)）。
- 冷恢复：`restoreTarget` @ [packages/subagent/subagent/src/manager.ts:1427](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1427) —— 用 `sessionQuery.observeSession` 读日志、`foldSubagentDescriptor(ownEvents)` 拿 descriptor、`resolveCreationAncestry` 沿 catalog 逐级验边、`materialize({kind:'local', maintenance: …})`。descriptor 不存在或 `mode !== 'continuable'` → `NOT_RESUMABLE`。
- 输入关闭：`requireLocalActivation` 对外部实例抛 `NOT_CONTINUABLE` @ [packages/subagent/subagent/src/activation.ts:131-135](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L131-L135)；结构化结果提交后 `local.structured?.acceptsInput() === false` → `INPUT_CLOSED` @ [packages/subagent/subagent/src/manager.ts:832](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L832)。

**为什么这么设计.** 冷恢复**只**恢复目标、不恢复祖先，是为了让「创建者已离线」不阻塞协作：`resolveCreationAncestry` 的 JSDoc 写着「without activating ancestors」（[`@ packages/subagent/subagent/src/manager.ts:610-612`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L610-L612)），并在 `parentId === root?.id` 时提前返回。鉴权**靠 catalog 逐级验边**而不是靠 `parentSession` header，因为 header 可以被旧世代数据伪造；`resolveCreationAncestry` 每级都要 `entry = parent.projections?.values.subagentCatalog?.find(e => e.id === header.id)`，找不到就 `UNAUTHORIZED`（[`@ packages/subagent/subagent/src/manager.ts:626-640`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L626-L640)）。

**常见误解.** 「`send_message` 只对直接父子有效」。不是。`sendMessage` 只要求「同一个 root 树」（`rootOf(sender)` 与目标 `activation.root` 一致），树内跨分支可发；而**旧的** 07-28 note 里那句「permits only its direct parent or direct continuable child」已被 tree-wide 通信取代（`.agents/notes/implemented/architecture/2026-10-15-agent-teams-as-subagents.md:13` 引用的 supersede 链）。

### 3.6 阶段 F：Agent Teams —— 策略在 Team，执行在 subagent

**做什么.** 在某个 root Session 上开一个开关；开了之后，这棵树里每个 Agent 多出 4 个任务板工具和一段 `team:policy`，任务本身存在 **root Session 的日志**里。

**代码锚点.**
- `TeamService` @ [packages/team/agent-team/src/index.ts:46](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L46)，`static inject` 含 `subagents` @ [packages/team/agent-team/src/index.ts:47](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L47) —— **它就是靠 subagent 服务算 root 的**。
- 开关：`isEnabled(caller)` @ [packages/team/agent-team/src/index.ts:94](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L94)（`rootOf(caller)` 后读投影）；`setEnabled` @ [packages/team/agent-team/src/index.ts:112](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L112) 只允许 root 调用（`root !== agent` → `TEAM_LEAD_REQUIRED`），写入 `team/mode`（事件声明 @ [packages/team/agent-team/src/types.ts:177](../../../deepseek-harness/packages/team/agent-team/src/types.ts#L177)）后 `sessions.flush`。
- 任务板：`TeamTaskBoard` @ [packages/team/agent-team/src/task-board.ts:30](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L30)；`create` @ [packages/team/agent-team/src/task-board.ts:56](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L56)（限 `maxTasks`，默认 256 @ [packages/team/agent-team/src/index.ts:32](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L32)）；`update` @ [packages/team/agent-team/src/task-board.ts:118](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L118) 是 compare-and-set（`expected_revision` 不符 → `TEAM_TASK_STALE_REVISION`），动作枚举 `claim|release|edit|set_dependencies|complete|reopen|reassign|delete`。
- 授权：`lead = caller === root`、`owner = current.ownerId === caller.id`，两者都没有 → `TEAM_TASK_UNAUTHORIZED`（[`@ packages/team/agent-team/src/task-board.ts:138-141`](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L138-L141)）；`reassign` 只有 lead 能做（[`@ packages/team/agent-team/src/task-board.ts:193`](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L193)）。
- 工具是按 Agent 动态增删的：`AgentToolRegistry` + `tools.set(agent, enabled(agent) ? TEAM_TOOL_NAMES : [])` @ [packages/team/tool-agent-team/src/index.ts:120](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L120)，`TEAM_TOOL_NAMES` @ [packages/team/tool-agent-team/src/index.ts:84](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L84)；触发点是 `agent/created`、`subagent/start`、`team/mode` 事件（global）、`agent/disposed`（[`@ packages/team/tool-agent-team/src/index.ts:122-126`](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L122-L126)）。
- 策略文本：`TEAM_POLICY` @ [packages/team/tool-agent-team/src/index.ts:28](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L28)，作为 `team:policy` section 注册（[`@ packages/team/tool-agent-team/src/index.ts:130-135`](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L130-L135)）；其中关键约束：写作用域是**建议性**不是锁（`Write-scope overlap is advisory, not a lock.`）、任务就绪**不会**启动 owner（`Task readiness never starts an owner.`）、任务变更**不**会结束 `wait_agent`（`Task changes do not end wait_agent calls…`）。
- 持久化：`TeamJournal` @ [packages/team/agent-team/src/journal.ts:15](../../../deepseek-harness/packages/team/agent-team/src/journal.ts#L15)，所有变更 `transact(root.id, …)` + `appendAndFlush` @ [packages/team/agent-team/src/journal.ts:63](../../../deepseek-harness/packages/team/agent-team/src/journal.ts#L63)。
- 投影：`agentTeam` @ [packages/team/agent-team/src/projection.ts:208](../../../deepseek-harness/packages/team/agent-team/src/projection.ts#L208)（`TeamProjection` @ [packages/team/agent-team/src/types.ts:98](../../../deepseek-harness/packages/team/agent-team/src/types.ts#L98)）。

**必答问题 5：谁是策略、谁是执行.**

- **执行**完全归 subagent：谁存在、谁在跑、谁能收消息、容量多少、取消怎么落地，`TeamService` 一行都不碰。它甚至把旧的成员/邮箱配置直接拒掉：`REMOVED_CONFIG_KEYS = ['maxMembers', 'maxMessageBytes', 'disposalTimeoutMs']` @ [packages/team/agent-team/src/index.ts:35](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L35)，命中即抛（[`@ packages/team/agent-team/src/index.ts:63-67`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L63-L67)），理由写在错误信息里——「teammates are subagents, so subagent limits and inbox delivery apply」。
- **策略**归 Team：任务的依赖图、写作用域建议、CAS 版本、谁能 claim/reassign/delete、以及「Team 模式下不需要子代理回传结果」这条提示词差异（[`@ packages/subagent/tool-subagent-control/src/index.ts:103`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L103)）。
- 中间那条**连接线**是 `ctx.subagents.rootOf/namesOf/listDescendants`：Team 用它们把「名字」解析成 Session id（`resolveAssignee` @ [packages/team/agent-team/src/task-board.ts:236](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L236) 用 `listDescendants` 找 continuable 后代），但从不自己造 Agent。

**为什么这么设计.** `.agents/notes/implemented/architecture/2026-10-15-agent-teams-as-subagents.md:19` 的原话：「Every root Agent and its descendants form the Team identified by the root Session id. Team creates no agents and contributes task tools and task policy.」理由是「a separate Team roster duplicates identity, provisioning recovery, and teardown」。`.agents/notes/implemented/architecture/2026-10-19-team-task-board-inbox.md:13` 再收紧一次：「The subagent tree is the Team.」

**常见误解.** 「开了 Team 就会有队友」。不会。Team 只加任务板；队友仍然要用 `subagent`/`subagent_fork` 自己造。`defaultEnabled`（默认 false @ [packages/team/agent-team/src/index.ts:51](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L51)）只是给新 root Session 自动写 `team/mode: true`（[`@ packages/team/agent-team/src/index.ts:79-86`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L79-L86)）。

### 3.7 阶段 G：Workflow —— 脚本编排器，不是第 7 种 provider

**做什么.** 模型写一段 JS，在**沙箱子进程**里跑；脚本里的 `agent()` 由 host 侧转成一次 `startActivation({delivery:'caller'})`，`parallel()`/`pipeline()` 在脚本侧做并发组合。

**代码锚点.**
- 缝：`WorkflowEngine` @ [packages/workflow/workflow/src/index.ts:163](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L163)（`abstract start(request): WorkflowRun` @ [packages/workflow/workflow/src/index.ts:174](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L174)），单实现 + `ctx.workflowEngine`（没有 named-provider registry）。
- 请求/句柄：`WorkflowStartRequest` @ [packages/workflow/workflow/src/runtime-types.ts:19](../../../deepseek-harness/packages/workflow/workflow/src/runtime-types.ts#L19)（含 `parent` 必填、可选 `subagentProvider`/`maxTotalAgents`/`signal`）；`WorkflowRun` @ [packages/workflow/workflow/src/runtime-types.ts:40](../../../deepseek-harness/packages/workflow/workflow/src/runtime-types.ts#L40)（`result` 永不 reject）。
- PTC 实现：`PtcWorkflowEngine` @ [packages/workflow/workflow-ptc/src/index.ts:105](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L105)，`static inject = ['subagents', 'ptcRuntime', 'sandboxPolicy', 'workingDirectory']` @ [packages/workflow/workflow-ptc/src/index.ts:106](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L106)；`start` @ [packages/workflow/workflow-ptc/src/index.ts:136](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L136) 先 `validateMeta` + `assertBodyParses`（host 侧先 parse 一遍，坏脚本同步抛 `SCRIPT_PARSE`）+ `resolveSubagentProvider` @ [packages/workflow/workflow-ptc/src/index.ts:70](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L70)。并发上限默认 `min(16, max(1, cores-2))` @ [packages/workflow/workflow-ptc/src/index.ts:144-146](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L144-L146)，总 child 上限默认 1000 @ [packages/workflow/workflow-ptc/src/index.ts:111](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L111)。
- 脚本全局：`globals` @ [packages/workflow/workflow-ptc/src/runtime.ts:77-85](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L77-L85)（`agent`/`parallel`/`pipeline`/`phase`/`log`/`args`），`agent` 实现 @ [packages/workflow/workflow-ptc/src/runtime.ts:161](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L161)，`parallel` @ [packages/workflow/workflow-ptc/src/runtime.ts:283](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L283)，`pipeline` @ [packages/workflow/workflow-ptc/src/runtime.ts:309](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L309)，`acquireSlot` FIFO @ [packages/workflow/workflow-ptc/src/runtime.ts:141](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L141)。
- host 侧 child 端口：`PtcWorkflowRun` @ [packages/workflow/workflow-ptc/src/host.ts:128](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L128)，`bindings()` @ [packages/workflow/workflow-ptc/src/host.ts:193](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L193)，`startChild` @ [packages/workflow/workflow-ptc/src/host.ts:215](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L215)（`delivery: 'caller'` @ [packages/workflow/workflow-ptc/src/host.ts:221](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L221)），`childResult` @ [packages/workflow/workflow-ptc/src/host.ts:244](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L244)，`disposeChild` @ [packages/workflow/workflow-ptc/src/host.ts:262](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L262)。
- 沙箱：`PROGRAM` 通过 `runtime.run({program:…, bindings:[{global:'workflowHost', functions}], …})` 执行 @ [packages/workflow/workflow-ptc/src/host.ts:303-315](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L303-L315)；PTC 的 `isolation = 'process'` @ [packages/ptc-runtime/ptc-runtime-node/src/index.ts:28](../../../deepseek-harness/packages/ptc-runtime/ptc-runtime-node/src/index.ts#L28)。
- 模型面：`tool-workflow` `apply` @ [packages/workflow/tool-workflow/src/index.ts:320](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L320)，`DESCRIPTION` @ [packages/workflow/tool-workflow/src/index.ts:160](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L160) 完整写出三个 hook 的语义；**使用时机**由独立 prompt section 管：`Use the ${toolName} tool ONLY when the user explicitly asks for a workflow…For one or two delegations, prefer plain subagent calls.` @ [packages/workflow/tool-workflow/src/index.ts:328-332](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L328-L332)。

**必答问题 3：脚本 `agent()` 与直接 `subagent` 调用的差别.**

| 维度 | 脚本 `agent()` | 直接 `subagent` 工具 |
|---|---|---|
| 谁写编排 | 模型写**一段脚本**，编排逻辑（循环/扇出/依赖）在脚本里 | 模型**逐个**发工具调用，编排在对话轮次里 |
| 结果投递 | `delivery: 'caller'`：结果只回脚本，**不发**父通知（[`@ packages/workflow/workflow-ptc/src/host.ts:221`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L221)） | `delivery: 'parent'`：`finishDisposal` 后 `notifySettlement` 往父 inbox 投 `subagent-settled` 通知（[`@ packages/subagent/tool-subagent/src/index.ts:356`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L356) → [`@ packages/subagent/subagent/src/manager.ts:1324`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1324)） |
| 结果形状 | 无 `schema` 时取子代理最终文本（`extractTextContent(result.output)` @ [packages/workflow/workflow-ptc/src/runtime.ts:217](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L217)）；有 `schema` 时取 `result.structured`（[`@ packages/workflow/workflow-ptc/src/runtime.ts:206-215`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L206-L215)） | 工具只返回 `{kind:'activation', name}`；正文走后续通知 |
| 失败语义 | 子代理非 `completed` → 该项 `null`（[`@ packages/workflow/workflow-ptc/src/runtime.ts:219-220`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L219-L220)）；基础设施故障 → 抛 `AGENT_RESULT` 致命错（[`@ packages/workflow/workflow-ptc/src/runtime.ts:196-204`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L196-L204)） | 失败是 `isError` 工具结果 / 通知里的 stopReason |
| 并发控制 | 两套闸：脚本 `acquireSlot`（`maxConcurrentAgents`）+ 服务端 `maxActiveSubagents` | 只有服务端 `maxActiveSubagents` |
| 生命周期 | `finally { await run.dispose() }` @ [packages/workflow/workflow-ptc/src/runtime.ts:221-223](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L221-L223) —— 每个 child 用完立即释放 | activation 留在 resident 里直到自然结算，可后续 `send_message` 续聊 |
| 可否续聊 | **不能**（`delivery:'caller'` 且用完 dispose） | 本地 provider 可以 |

**管道/并行语义在哪实现.** 都在脚本侧 `WorkflowExecution`，不在 host：
- `parallel(thunks)`：`Promise.all(thunks.map(...))`，每个 thunk 的普通异常 → `null`，`isFatalWorkflowError` 的错**重抛**（[`@ packages/workflow/workflow-ptc/src/runtime.ts:294-305`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L294-L305)）。
- `pipeline(items, ...stages)`：`Promise.all(rawItems.map(...))` 内层 `for (const stage of stages) value = await stage(value, item, index)` —— **item 之间无 barrier，stage 之间是串行**；某个 item 的 stage 抛普通错 → 该 item `null` 且跳过后续 stage（[`@ packages/workflow/workflow-ptc/src/runtime.ts:323-337`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L323-L337)）。
- 致命/非致命的分界由 `WorkflowError.fatal` 决定（[`@ packages/workflow/workflow/src/index.ts:134-145`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L134-L145)，`isFatalWorkflowError` @ [packages/workflow/workflow/src/index.ts:152](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L152)）：参数错、未知 option、超帽、`AGENT_START`、`AGENT_RESULT`、取消都是致命的，不能被吃成 `null`。
- 同时这两个 hook 的 `length` 受 `maxItemsPerCall`（默认 4096）限制，超了抛 `ITEM_CAP`（`assertItemCap` @ [packages/workflow/workflow-ptc/src/runtime.ts:340](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L340)）。

**为什么这么设计.** 脚本在**另一个进程**里跑，所以「值必须能过 JSON 通道」是硬约束：`materializeFromRealm` 把返回值/option 变成纯 JSON，失败抛 `RESULT_UNSERIALIZABLE`（[`@ packages/workflow/workflow-ptc/src/runtime.ts:126-138`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L126-L138)）。同时脚本里**没有** fs / network / timer / Node API（`DESCRIPTION` 最后一句 @ [packages/workflow/tool-workflow/src/index.ts:175](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L175)）——真正的副作用只能由子代理做，这是 `workflow-ptc` 复用 PTC 沙箱进程的理由（`.agents/notes/implemented/architecture/2026-09-13-workflow-ptc-sandbox-reuse.md`）。

**常见误解.** 「`workflow` 是一个更快的 `subagent`」。不是同一层：`workflow` 的每个 `agent()` 仍然是一次完整 `startActivation`，因此子代理的进程模型、能力校验、容量上限全部照旧；`workflow` 只省掉**对话轮次**，不省 token、不绕过任何 provider 限制。

### 3.8 阶段 H：与主 turn 的并发与取消

**做什么.** 把「父 turn 的取消」与「子代理的取消」两条链讲清楚——它们**不是同一条**。

**代码锚点（信号来源）.** 主 turn 的 step signal 来自 `this.phase.abort.signal`（[`@ packages/core/agent-loop/src/agent.ts:289`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L289)），作为 `signal` 传给 `tools.execute`（[`@ packages/core/agent-loop/src/agent.ts:572-575`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L572-L575)），工具管道再把「原始 caller signal」与「wrapper signal」fuse 成 `exec.signal`（`fuseToolSignals` @ [packages/core/tools/src/pipeline.ts:383](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L383)）。委派工具把 `exec.signal` 原样作为 `SubagentStartRequest.signal` 传下去（[`@ packages/subagent/tool-subagent/src/index.ts:355`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L355)）。

**必答问题 4（后半）：取消父 turn 时子代理如何收尾.**

按「信号在哪个阶段到达」分四种，全部有代码依据：

1. **启动尚未发布**：`trackStartup` @ [packages/subagent/subagent/src/manager.ts:908](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L908) 把「调用方 signal」与「manager 自己的 controller」合成 `AbortSignal.any([signal, controller.signal])`（[`@ packages/subagent/subagent/src/manager.ts:915`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L915)）；`materialize` 每步 `throwIfAborted`；失败走 `rollbackUnpublished`（释放 handle + 归还容量槽 + `result.reject`）。→ **不产生 activation，不产生 catalog 条目**。
2. **外部 provider 的 startup**：`materializeTracked` 里额外挂一个 `cancelStartup` listener 去 abort provider 的 controller（[`@ packages/subagent/subagent/src/manager.ts:1003-1015`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1003-L1015)），provider 自己负责清掉半成品进程。
3. **已发布、父 turn 被取消**：`manager.interrupt` @ [packages/subagent/subagent/src/manager.ts:216](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L216) 是**唯一**的「打断一个已发布 child」入口。本地：`agent.cancel({kind}, {keepInbox: true})`（[`@ packages/subagent/subagent/src/manager.ts:249`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L249)）——`keepInbox` 保证已排队的输入不被清掉；外部：`controller.abort({kind})` **再**调 `dispose(activation)`（[`@ packages/subagent/subagent/src/manager.ts:251-253`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L251-L253)）。
4. **宿主销毁 / root 归档**：`drainDescendants` @ [packages/subagent/subagent/src/manager.ts:311](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L311)（先 `closingRoots.add(root)` 关掉准入，再 abort in-flight，再 `disposeRoots`）；archive 走 `workspace/session-stop` → 对每个 running 后代 `child.cancel({ kind: 'parent' })`（[`@ packages/subagent/subagent/src/archive-admission.ts:40-49`](../../../deepseek-harness/packages/subagent/subagent/src/archive-admission.ts#L40-L49)），并给后续 step 装 `agent/pre-step` 的 reject 门（[`@ packages/subagent/subagent/src/archive-admission.ts:50-55`](../../../deepseek-harness/packages/subagent/subagent/src/archive-admission.ts#L50-L55)）。

**谁负责「等」.** `finishDisposal` @ [packages/subagent/subagent/src/manager.ts:1242](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1242) 是唯一的收尾事务：本地先 `cancel` → `whenIdle()` → `flushFinalState`（best-effort flush，失败只 warn）→ `captureLocalResult` → `handle.dispose()`；外部先 `controller.abort` → `run.dispose()` → `await run.result`。**顺序**是「先拿到 result，再放资源，再发通知，最后 resolve」，注释写得很直白：`subagent/end` 在资源释放与父通知之后、结果投递之前（[`@ packages/subagent/subagent/src/manager.ts:1310-1315`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1310-L1315)）。

**关键细节：`aborted` vs `completed` 谁说了算.** 不是「teardown 成功就是完成」。`epochStopReason` @ [packages/subagent/subagent/src/lifecycle.ts:80](../../../deepseek-harness/packages/subagent/subagent/src/lifecycle.ts#L80) 从**子代理自己的日志**折叠 `ConsumedWork`：`turn/end.reason.kind` 是 `aborted`/`interrupted` → `aborted`；`blocked` → `refusal`；`max-tokens` → `max-tokens`；`error` → `error`；`undefined`/`completed` 还要看 `droppedUnrun`（有被取消的排队输入才算 `aborted`）。理由在 JSDoc 里：「teardown succeeding says nothing about whether the model errored」。

**Workflow 的取消是另一条链.** `tool-workflow` 前台路径把 `exec.signal` 同时传给 `workflowEngine.start` 并**额外**自己桥一个 listener：`exec.signal.addEventListener('abort', () => run.cancel('parent step aborted'))`（[`@ packages/workflow/tool-workflow/src/index.ts:455-456`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L455-L456)），注释说明这是「即使实现忽略 signal 也能保住工具契约」。run 侧 `cancel` @ [packages/workflow/workflow-ptc/src/host.ts:166](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L166) → abort controller + 逐个 `disposeChild`；`drive()` 的 `finally` 再兜一层：abort、dispose 所有 child、`while (pending.size > 0) await Promise.allSettled(...)`，最后给仍 live 的 agent 合成 `outcome: 'cancelled'` 的 end 事件（[`@ packages/workflow/workflow-ptc/src/host.ts:325-335`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L325-L335)）——这是「每个 started 的 agent 在**每条**停止路径上都必须有 end」的保证（事件声明 @ [packages/workflow/workflow/src/index.ts:69-79](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L69-L79)）。

**常见误解.** 「父 turn 一结束子代理就被杀」。不会。子代理是**后台 activation**，父 turn 结束后仍在跑；只有三种东西会收掉它：`interrupt_agent`/`interrupt`、宿主 `drainDescendants`、或它自己跑完。反过来说，「父 turn 等子代理」也不是自动的——只有显式调 `waitForTreeWork` 的宿主（headless/sdk/acp/goal）才等；Web GUI 靠通知驱动下一轮。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `SubagentRuntime` | [`packages/subagent/subagent/src/index.ts:198`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198) | 能力缝的 Service Definition，`ctx.subagents` |
| 2 | `registerProvider` | [`packages/subagent/subagent/src/index.ts:601`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L601) | effect 作用域的 provider 注册，注册/注销各发一次事件 |
| 3 | `startActivation` | [`packages/subagent/subagent/src/index.ts:276`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L276) | 唯一创建入口；按 `prepareContinuable` 有无分流 local/external |
| 4 | `assertCapabilities` | [`packages/subagent/subagent/src/index.ts:659`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L659) | 启动前逐项校验 capability，不支持就 `UNSUPPORTED_CAPABILITY` |
| 5 | `SubagentProvider` | [`packages/subagent/subagent/src/types.ts:331`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L331) | provider 契约：`start?` 或 `prepareContinuable?` 二选一 |
| 6 | `SubagentCapabilities` | [`packages/subagent/subagent/src/types.ts:140`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L140) | `agentOptions`/`agentPreset`/`outputSchema`/`depthLimit` 四位 |
| 7 | `SubagentActivationSpec` | [`packages/subagent/subagent/src/types.ts:37`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L37) | 含 `name`/`childId`/`signal`/`delivery` 的 activation 规格 |
| 8 | `SubagentActivation` | [`packages/subagent/subagent/src/types.ts:57`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L57) | 回执：`childId`/`name`/`messageId?`/`result`/`dispose` |
| 9 | `SubagentRun` | [`packages/subagent/subagent/src/types.ts:305`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L305) | 外部执行的句柄；`result` 不因 child 级失败而 reject |
| 10 | `SubagentResult` | [`packages/subagent/subagent/src/types.ts:269`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L269) | `output`/`structured?`/`diagnostic?`/`stopReason` |
| 11 | `ContinuableCreateSpec` | [`packages/subagent/subagent/src/types.ts:234`](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L234) | provider 唯一贡献：`{seed?}`，无 Agent、无 handle |
| 12 | `SubagentManager` | [`packages/subagent/subagent/src/manager.ts:146`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L146) | 进程内 activation 注册表与收尾事务所有者 |
| 13 | `startLocal` | [`packages/subagent/subagent/src/manager.ts:330`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L330) | 本地路径：占名 → 占槽 → prepare → create → catalog → 投首条任务 |
| 14 | `startExternal` | [`packages/subagent/subagent/src/manager.ts:450`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L450) | 外部路径：`delivery:'caller'` 时**不**进 catalog、不占名 |
| 15 | `sendMessage` | [`packages/subagent/subagent/src/manager.ts:588`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L588) | 树内消息；固定 `steer` 语义，目标缺席则冷恢复 |
| 16 | `deliverToMember` | [`packages/subagent/subagent/src/manager.ts:1371`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1371) | 三分支：root 自己 / 冷恢复 / 已驻留 |
| 17 | `interrupt` | [`packages/subagent/subagent/src/manager.ts:216`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L216) | 唯一打断入口；本地 `keepInbox:true`，外部 abort+dispose |
| 18 | `drainDescendants` | [`packages/subagent/subagent/src/manager.ts:311`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L311) | 树级销毁：先关准入、再 abort 在途、再 dispose 全部 |
| 19 | `waitForTreeWork` | [`packages/subagent/subagent/src/manager.ts:273`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L273) | 宿主等待入口；返回「是否 join 到工作」 |
| 20 | `finishDisposal` | [`packages/subagent/subagent/src/manager.ts:1242`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1242) | 唯一收尾事务：capture → 释放 → 通知 → emit end |
| 21 | `notifySettlement` | [`packages/subagent/subagent/src/manager.ts:1324`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1324) | 父通知；`delivery:'caller'` 直接 return |
| 22 | `watchLocalSettlement` | [`packages/subagent/subagent/src/manager.ts:1173`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1173) | 本地自然结算观察者，`whenIdle` + `settlementState` |
| 23 | `materialize` | [`packages/subagent/subagent/src/manager.ts:894`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L894) | 占容量槽（maintenance 除外）并发布 Activation |
| 24 | `trackStartup` | [`packages/subagent/subagent/src/manager.ts:908`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L908) | 把启动纳入 drain 观察，合成 caller+manager 双信号 |
| 25 | `ActivationPool` | [`packages/subagent/subagent/src/activation.ts:16`](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L16) | 每 root 一个的容量池 |
| 26 | `requireLocalActivation` | [`packages/subagent/subagent/src/activation.ts:131`](../../../deepseek-harness/packages/subagent/subagent/src/activation.ts#L131) | 外部实例遇输入即抛 `NOT_CONTINUABLE` |
| 27 | `ROOT_AGENT_NAME` | [`packages/subagent/subagent/src/names.ts:13`](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L13) | 根名固定 `lead`，子名不得占用 |
| 28 | `SiblingNameReservations` | [`packages/subagent/subagent/src/names.ts:67`](../../../deepseek-harness/packages/subagent/subagent/src/names.ts#L67) | 兄弟名在首个 await 前同步占用 |
| 29 | `epochStopReason` | [`packages/subagent/subagent/src/lifecycle.ts:80`](../../../deepseek-harness/packages/subagent/subagent/src/lifecycle.ts#L80) | 从子代理自己的日志折叠 stopReason，不看 teardown 成败 |
| 30 | `establishCatalogChild` | [`packages/subagent/subagent/src/catalog.ts:149`](../../../deepseek-harness/packages/subagent/subagent/src/catalog.ts#L149) | 父 Session 追加 `subagent/catalog`（v3 含 name） |
| 31 | `snapshotSubagentDescriptor` | [`packages/subagent/subagent/src/descriptor.ts:233`](../../../deepseek-harness/packages/subagent/subagent/src/descriptor.ts#L233) | `subagent/descriptor` 写入；冷恢复的唯一 composition 来源 |
| 32 | `foldSubagentDescriptor` | [`packages/subagent/subagent/src/descriptor.ts:256`](../../../deepseek-harness/packages/subagent/subagent/src/descriptor.ts#L256) | 版本不匹配返回 `undefined` → `NOT_RESUMABLE` |
| 33 | `createSettlementMessage` | [`packages/subagent/subagent/src/continuation-messages.ts:141`](../../../deepseek-harness/packages/subagent/subagent/src/continuation-messages.ts#L141) | 父通知正文；`omitClosingText` 处理「刚发过消息」 |
| 34 | `installSubagentArchiveAdmission` | [`packages/subagent/subagent/src/archive-admission.ts:25`](../../../deepseek-harness/packages/subagent/subagent/src/archive-admission.ts#L25) | 归档即对 running 后代 `cancel({kind:'parent'})` |
| 35 | `NO_START_CAPABILITIES` | [`packages/subagent/subagent/src/out-of-process.ts:57`](../../../deepseek-harness/packages/subagent/subagent/src/out-of-process.ts#L57) | 外部 provider 的统一「零能力」广告 |
| 36 | `settleRunResult` | [`packages/subagent/subagent/src/out-of-process.ts:153`](../../../deepseek-harness/packages/subagent/subagent/src/out-of-process.ts#L153) | 外部 run 的「never reject」结算 |
| 37 | `subprocessRunHandle` | [`packages/subagent/subagent/src/out-of-process.ts:206`](../../../deepseek-harness/packages/subagent/subagent/src/out-of-process.ts#L206) | 幂等 dispose：移除 listener → requestCancel → teardown |
| 38 | `SpawnInProcessProvider` | [`packages/subagent/subagent-spawn-in-process/src/index.ts:38`](../../../deepseek-harness/packages/subagent/subagent-spawn-in-process/src/index.ts#L38) | spawn：`prepareContinuable` 返回 `{}`，四能力全开 |
| 39 | `ForkInProcessProvider` | [`packages/subagent/subagent-fork-in-process/src/index.ts:59`](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L59) | fork：`agentPreset:false`、`inheritsParentContext:true` |
| 40 | `completedTurnPrefix` | [`packages/subagent/subagent-fork-in-process/src/index.ts:46`](../../../deepseek-harness/packages/subagent/subagent-fork-in-process/src/index.ts#L46) | seed = 到最后一个 `turn/end` 的闭区间 |
| 41 | `SdkSubagentProvider` | [`packages/subagent/subagent-dsh-sdk/src/index.ts:124`](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/index.ts#L124) | dsh-sdk：仅 `agentOptions`，其余不支持 |
| 42 | `ClaudeCodeProvider` | [`packages/subagent/subagent-claude-code/src/index.ts:73`](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/index.ts#L73) | claude-code：零能力，一次性 |
| 43 | `CodexProvider` | [`packages/subagent/subagent-codex/src/index.ts:63`](../../../deepseek-harness/packages/subagent/subagent-codex/src/index.ts#L63) | codex：零能力，一次性 |
| 44 | `AcpProvider` | [`packages/subagent/subagent-acp/src/index.ts:80`](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L80) | acp：零能力，一次性，命令来自配置 |
| 45 | `codexAppServerArgv` | [`packages/subagent/subagent-codex/src/run.ts:135`](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L135) | 固定 `app-server --stdio`，不走 PATH |
| 46 | `persistSession` | [`packages/subagent/subagent-claude-code/src/run.ts:330`](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L330) | 显式 false，Claude Code 无可恢复会话 |
| 47 | `CodexAppServerWire` | [`packages/subagent/subagent-codex/src/wire.ts:193`](../../../deepseek-harness/packages/subagent/subagent-codex/src/wire.ts#L193) | codex 的 JSON-RPC 线；`interrupt` 走 `turn/interrupt` |
| 48 | `mount` | [`packages/subagent/tool-subagent/src/index.ts:213`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L213) | 每实例绑一个 provider；provider 增删驱动挂载 |
| 49 | `providerWording` | [`packages/subagent/tool-subagent/src/index.ts:120`](../../../deepseek-harness/packages/subagent/tool-subagent/src/index.ts#L120) | 仅凭 `inheritsParentContext` 决定工具描述措辞 |
| 50 | `registerListAgents` | [`packages/subagent/tool-subagent-control/src/index.ts:42`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L42) | 全局一份：list/wait/send/interrupt |
| 51 | `send_message` | [`packages/subagent/tool-subagent-control/src/index.ts:44`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/index.ts#L44) | 参数是 `agent`（名字）+ `message` |
| 52 | `waitForInput` | [`packages/subagent/tool-subagent-control/src/wait-agent.ts:26`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/wait-agent.ts#L26) | 只认自己 `inbox.nextStep` 的插入事件 |
| 53 | `registerListAgents` | [`packages/subagent/tool-subagent-control/src/list-agents.ts:44`](../../../deepseek-harness/packages/subagent/tool-subagent-control/src/list-agents.ts#L44) | 只投影 continuable 行，状态仅 running/inactive |
| 54 | `TeamService` | [`packages/team/agent-team/src/index.ts:46`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L46) | 任务板服务；`inject` 里显式依赖 `subagents` |
| 55 | `isEnabled` | [`packages/team/agent-team/src/index.ts:94`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L94) | 用 `rootOf(caller)` 读根 Session 的投影 |
| 56 | `setEnabled` | [`packages/team/agent-team/src/index.ts:112`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L112) | 只有 root 能改；写 `team/mode` 后 flush |
| 57 | `TeamTaskBoard` | [`packages/team/agent-team/src/task-board.ts:30`](../../../deepseek-harness/packages/team/agent-team/src/task-board.ts#L30) | CAS 任务状态机；owner/lead 授权 |
| 58 | `TeamJournal` | [`packages/team/agent-team/src/journal.ts:15`](../../../deepseek-harness/packages/team/agent-team/src/journal.ts#L15) | 任务事件落到 root Session 日志的事务层 |
| 59 | `TEAM_POLICY` | [`packages/team/tool-agent-team/src/index.ts:28`](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L28) | 模型可见的协作政策（写域仅建议、就绪不启动） |
| 60 | `TEAM_TOOL_NAMES` | [`packages/team/tool-agent-team/src/index.ts:84`](../../../deepseek-harness/packages/team/tool-agent-team/src/index.ts#L84) | 4 个按 Agent 动态增删的团队工具 |
| 61 | `WorkflowEngine` | [`packages/workflow/workflow/src/index.ts:163`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L163) | 工作流缝；单实例 `ctx.workflowEngine` |
| 62 | `WorkflowStartRequest` | [`packages/workflow/workflow/src/runtime-types.ts:19`](../../../deepseek-harness/packages/workflow/workflow/src/runtime-types.ts#L19) | `parent` 必填、可选 provider/规模上限/signal |
| 63 | `WorkflowRun` | [`packages/workflow/workflow/src/runtime-types.ts:40`](../../../deepseek-harness/packages/workflow/workflow/src/runtime-types.ts#L40) | `result` 不 reject；`cancel`/`dispose` 幂等 |
| 64 | `WorkflowError` | [`packages/workflow/workflow/src/index.ts:134`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L134) | `fatal` 决定组合器是否 re-throw 而非 ls`null` |
| 65 | `isFatalWorkflowError` | [`packages/workflow/workflow/src/index.ts:152`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L152) | `instanceof` 判定，脚本 realm 无法伪造 |
| 66 | `PtcWorkflowEngine` | [`packages/workflow/workflow-ptc/src/index.ts:105`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L105) | PTC 实现；host 侧先 parse 再发布 run |
| 67 | `resolveSubagentProvider` | [`packages/workflow/workflow-ptc/src/index.ts:70`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L70) | 跑之前就确认 provider 存在，否则 `AGENT_START` |
| 68 | `WorkflowExecution` | [`packages/workflow/workflow-ptc/src/runtime.ts:48`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L48) | 脚本执行体；`globals` 定义三个 hook |
| 69 | `agent` | [`packages/workflow/workflow-ptc/src/runtime.ts:161`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L161) | 脚本 `agent()` hook：总帽 → 槽位 → startChild → 等 result → dispose |
| 70 | `parallel` | [`packages/workflow/workflow-ptc/src/runtime.ts:283`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L283) | 脚本 `parallel()` hook：`Promise.all`，普通错 → `null`，fatal 重抛 |
| 71 | `pipeline` | [`packages/workflow/workflow-ptc/src/runtime.ts:309`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L309) | 脚本 `pipeline()` hook：item 间无 barrier，stage 间串行 |
| 72 | `acquireSlot` | [`packages/workflow/workflow-ptc/src/runtime.ts:141`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L141) | 脚本侧 FIFO 并发槽 |
| 73 | `PtcWorkflowRun` | [`packages/workflow/workflow-ptc/src/host.ts:128`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L128) | host 侧 holder-owned run |
| 74 | `startChild` | [`packages/workflow/workflow-ptc/src/host.ts:215`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L215) | `delivery:'caller'` 的 `startActivation` |
| 75 | `cancel` | [`packages/workflow/workflow-ptc/src/host.ts:166`](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L166) | 第一次请求获胜；逐个 dispose child |
| 76 | `apply` | [`packages/workflow/tool-workflow/src/index.ts:320`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L320) | 模型面：前台 await+dispose，后台注册为 job |
| 77 | `DESCRIPTION` | [`packages/workflow/tool-workflow/src/index.ts:160`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L160) | 三个 hook 的完整语义写进工具描述 |
| 78 | `onAbort` | [`packages/workflow/tool-workflow/src/index.ts:455`](../../../deepseek-harness/packages/workflow/tool-workflow/src/index.ts#L455) | 工具侧额外桥接 `exec.signal` → run.cancel |
| 79 | `subagent` | [`packages/bundle/base/cordis.patch.yml:381`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L381) | 基础组合里挂载 runtime |
| 80 | `subagent-spawn-in-process` | [`packages/bundle/base/cordis.patch.yml:392`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L392) | 默认 spawn（`providerName: spawn`） |
| 81 | `subagent-fork-in-process` | [`packages/bundle/base/cordis.patch.yml:397`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L397) | 默认 fork（`providerName: fork`） |
| 82 | `tool-subagent` | [`packages/bundle/base/cordis.patch.yml:409`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L409) | 默认 `toolName: subagent`、`provider: spawn` |
| 83 | `tool-subagent-fork` | [`packages/bundle/base/cordis.patch.yml:419`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L419) | 第二个实例，`toolName: subagent_fork`、`provider: fork` |
| 84 | `workflow-ptc` | [`packages/bundle/base/cordis.patch.yml:428`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L428) | 默认 `provider: spawn` |
| 85 | `tool-workflow` | [`packages/bundle/base/cordis.patch.yml:433`](../../../deepseek-harness/packages/bundle/base/cordis.patch.yml#L433) | workflow 工具挂载点 |

## 5. 边界说明

本流程横跨**三种传输边界**，必须分清，否则会把「同进程内的方法调用」误当成 RPC：

1. **同进程（无序列化）——spawn / fork**。子代理是同一 Cordis context 里的另一个 `Agent`（`ctx.agents.create` @ [packages/subagent/subagent/src/manager.ts:1055](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1055)）。`SubagentProvider` 的 JSDoc 明确写「Providers are trusted same-process implementations; callers treat descriptors and returned values as borrowed immutable data」@ [packages/subagent/subagent/src/types.ts:323-330](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L323-L330)。因此这里的「不可信输入校验」**不**存在，也不该存在。

2. **stdio JSON-RPC——dsh-sdk / codex**。
   - dsh-sdk：`@deepseek-ai/dsh-sdk-client` 的 `DeepSeekHarness` 通过 stdio JSON-RPC 驱动一个完整的子 DSH（[`@ packages/subagent/subagent-dsh-sdk/src/run.ts:3-3`](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L3-L3)、[`@ packages/subagent/subagent-dsh-sdk/src/run.ts:117`](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L117)）；host 收到的每条 `session.event` 都要过 `validatedSessionEvent(notification.params.event)`（[`@ packages/subagent/subagent-dsh-sdk/src/run.ts:305-308`](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L305-L308)），这是真正的 wire 边界校验。
   - codex：`codex app-server --stdio`，argv 写死不用 PATH（[`@ packages/subagent/subagent-codex/src/run.ts:135-137`](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L135-L137)），stdio 三管道（`stdio: { stdin:'pipe', stdout:'pipe', stderr:'pipe' }` @ [packages/subagent/subagent-codex/src/run.ts:239](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L239)）。
   - 这两个都**不**经 `ctx.subprocess`？只有 dsh-sdk 是例外：注释写「The SDK client spawns the child rather than using `ctx.subprocess` — the subprocess seam's documented exception for SDK-managed transports」@ [packages/subagent/subagent-dsh-sdk/src/run.ts:6-8](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L6-L8)；codex/acp/claude-code 都走 `ctx.subprocess.spawn`（[`@ packages/subagent/subagent-codex/src/index.ts:91`](../../../deepseek-harness/packages/subagent/subagent-codex/src/index.ts#L91)、[`@ packages/subagent/subagent-acp/src/index.ts:112`](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L112)、[`@ packages/subagent/subagent-claude-code/src/index.ts:106`](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/index.ts#L106)）。

3. **ACP over ndjson——acp**。`clientApp.connect(ndJsonStream(NodeWritable.toWeb(child.stdin), NodeReadable.toWeb(child.stdout)))` @ [packages/subagent/subagent-acp/src/run.ts:453-456](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L453-L456)；子端用 `session/new`/`session/cancel` 等 ACP 方法，权限请求被固定策略自动答复（`permission: 'allow' | 'reject'`，默认 reject @ [packages/subagent/subagent-acp/src/index.ts:60](../../../deepseek-harness/packages/subagent/subagent-acp/src/index.ts#L60)）。

4. **沙箱子进程——workflow**。脚本本身在 PTC 的独立 Node 进程里跑（`isolation = 'process'` @ [packages/ptc-runtime/ptc-runtime-node/src/index.ts:28](../../../deepseek-harness/packages/ptc-runtime/ptc-runtime-node/src/index.ts#L28)），host 与脚本之间只有一层 `workflowHost` 绑定函数（`bindings()` @ [packages/workflow/workflow-ptc/src/host.ts:193](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L193)），参数与返回值都必须是 lossless JSON（`json()` @ [packages/workflow/workflow-ptc/src/host.ts:41-45](../../../deepseek-harness/packages/workflow/workflow-ptc/src/host.ts#L41-L45)）。**注意**：这里的「子代理」仍然在 host 进程侧由 `startActivation` 创建，脚本只是发起方——进程边界包住的**只是脚本**，不是子代理。

两条**不**属于本流程边界的东西，容易被误算进来：
- `subagent/acp` 的 ACP 协议细节（消息类型、permission 语义）属于子代理内部，本文只记录「起进程 + session/new + cancel 通知」三件事。
- dsh-sdk 的 SDK 传输细节（握手、`session/wait`、`shutdown`）属 FLOW-10，本文只记录「它是独立进程、没有 wire-level cancel、dispose 才真正拆除」。

## 6. 与其他流程的衔接

- **H-TURN-TO-SUBAGENT（in，FLOW-03 → 本流程）**：委派工具的调用发生在**工具批次内**，`exec.signal`、`exec.agent`、`log:{turn,step}` 都已就位；本流程从 `SubagentRuntime` @ [packages/subagent/subagent/src/index.ts:198](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198) 接手，负责此后的全部 activation 生命周期。本流程**不**重写子代理内部的一次 turn——那是 FLOW-03 的 loop。反方向上，本地 provider 造出的子代理仍然是一个普通 `Agent`，它自己的一次完整 turn（claim → pre-step → LLM → 工具 → turn/end）由 `ReactLoopAgent` @ [packages/core/agent-loop/src/agent.ts:111](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111) 驱动；本流程只在 `materialize` 时提供 setup 组合（descriptor、model selection、preset、working directory、structured runtime），以及在它 idle 后做结算观察。

- **H-TURN-TO-TOOL（in，FLOW-06 → 本流程）**：`subagent` / `subagent_fork` / `send_message` / `wait_agent` / `list_agents` / `interrupt_agent` / `workflow` / `team_task_*` 全部是工具管道里的一种工具；它们拿到的 `exec.signal` 是 caller signal 与 wrapper signal 的 fuse 结果（`fuseToolSignals` @ [packages/core/tools/src/pipeline.ts:383](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L383)），所以「父 turn 取消」传到本流程时已经是「工具级取消」。工具管道的 `ABORTED` 语义（取消后仍等 body 到 quiescence）在这里尤其重要：`agent()` 的 `finally { await run.dispose() }`（@ [packages/workflow/workflow-ptc/src/runtime.ts:221-223](../../../deepseek-harness/packages/workflow/workflow-ptc/src/runtime.ts#L221-L223)）与 `startActivation` 的 rollback 都是这条语义的下游。

（按契约，本条只用 `H-TURN-TO-TOOL` 这个 anchor_id。）

## 7. open_questions

1. **`SubagentRuntime.prompt` 的 `delivery` 分流**：`@Remote({ name: 'prompt' })` @ [packages/subagent/subagent/src/index.ts:490](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L490) 接受 `delivery: 'queue' | 'steer'`，但 manager 侧看到的只有 `deliver()` 里 `delivery === 'steer' ? steer : followup` @ [packages/subagent/subagent/src/manager.ts:835](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L835)。`queue` 到 `followup`（next-turn）的映射、以及 `control-types.ts`/`control.ts` 里的校验细节未逐行读完，故不声称完全闭合。

2. **外部 provider 的假 Session id 被谁当作真 Session 用**：dsh-sdk/acp/claude-code/codex 的 run id 都是 `brandString<SessionId>(randomUUID())`（如 [`@ packages/subagent/subagent-dsh-sdk/src/run.ts:235`](../../../deepseek-harness/packages/subagent/subagent-dsh-sdk/src/run.ts#L235)、[`@ packages/subagent/subagent-acp/src/run.ts:341`](../../../deepseek-harness/packages/subagent/subagent-acp/src/run.ts#L341)、[`@ packages/subagent/subagent-claude-code/src/run.ts:572`](../../../deepseek-harness/packages/subagent/subagent-claude-code/src/run.ts#L572)、[`@ packages/subagent/subagent-codex/src/run.ts:429`](../../../deepseek-harness/packages/subagent/subagent-codex/src/run.ts#L429)），并作为 `SubagentRunInfo.id` @ [packages/subagent/subagent/src/types.ts:114](../../../deepseek-harness/packages/subagent/subagent/src/types.ts#L114) 出现在 `subagent/start` 事件里。catalog 明确把外部条目标成 `mode: 'external'` 且「cannot open a child Session」，但是否**所有** host 消费者都遵守这条，未在本流程范围内穷举。

3. **两套并发上限的乘积**：workflow 的 `maxConcurrentAgents` 默认 `min(16, max(1, cores-2))` @ [packages/workflow/workflow-ptc/src/index.ts:144-146](../../../deepseek-harness/packages/workflow/workflow-ptc/src/index.ts#L144-L146)，subagent 的 `maxActiveSubagents` 默认 8 @ [packages/subagent/subagent/src/index.ts:201](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L201)，两者独立。一次 workflow run 在最坏情况下能否同时压到 128 个 live child、部署侧是否应显式下调其中之一，代码里没有给出指导。

4. **`subagent/end` 的 `lastAssistantMessage` 与「结果已被父通知」是否重复投递**：`finishDisposal` 既 `notifySettlement`（把 closing text 作为消息投给父）又 emit `subagent/end` 带 `lastAssistantMessage`（[`@ packages/subagent/subagent/src/manager.ts:1312-1316`](../../../deepseek-harness/packages/subagent/subagent/src/manager.ts#L1312-L1316)）。前者是模型可见输入，后者是 observe-only 事件；`notifySettlement` 的注释与 `omitClosingText` 机制（[`@ packages/subagent/subagent/src/continuation-messages.ts:157-162`](../../../deepseek-harness/packages/subagent/subagent/src/continuation-messages.ts#L157-L162)）说明设计上接受「同一段文本出现两次」。这是**有意**的重复还是可收敛的冗余，本文只记录机制不给结论。
