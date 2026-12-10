---
doc_id: FLOW-07
title: 子 Agent 与多 Agent 编排
owner: flow-agent
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/tools/AgentTool/ 全部：AgentTool.tsx(:196)、runAgent.ts(:248)、forkSubagent.ts、builtInAgents.ts(:22)、loadAgentsDir.ts(:296)、built-in/ 六个内置定义、resumeAgent.ts(:42)、prompt.ts(:66)、agentMemory.ts、agentMemorySnapshot.ts、agentToolUtils.ts、constants.ts、UI.tsx"
  - "src/utils/swarm/ 全部：inProcessRunner.ts(:883/:1544)、spawnInProcess.ts(:104)、spawnMultiAgent.ts(:1088)、permissionSync.ts、leaderPermissionBridge.ts(:28)、backends/ 三类后端、teamHelpers.ts、teammateInit.ts、reconnection.ts、spawnUtils.ts"
  - "src/coordinator/coordinatorMode.ts(:36/:111) 与 src/utils/toolPool.ts(:35) 的 coordinator 工具池过滤"
  - "src/tasks/ 中与 agent 相关的四类任务：LocalAgentTask、RemoteAgentTask、InProcessTeammateTask、LocalMainSessionTask，以及 stopTask.ts、types.ts"
  - "src/hooks/toolPermission/handlers/ 的 coordinator / swarmWorker 两个前置 handler 与 useCanUseTool.tsx(:96/:113/:160) 的顺序回退"
  - "src/utils/ 的 forkedAgent.ts(:345)、agentContext.ts、agentId.ts(:38)、teammateContext.ts、teammateMailbox.ts(:84/:134)、directMemberMessage.ts"
  - "transcript 落点：sessionStorage.ts 的 getAgentTranscriptPath(:247)/setAgentTranscriptSubdir(:236)/recordSidechainTranscript(:1451)"
scope_out:
  - "主循环 query() 的迭代体、压缩阶梯、工具编排并发（FLOW-03）"
  - "单工具实现（Bash/Read/Edit 等，FLOW-05/06）"
  - "权限判定链、规则解析、分类器内部（FLOW-04）；本文只讲子 Agent 侧如何复用与转发判定结果"
  - "REPL/Ink 组件渲染、任务面板样式（FLOW-09）；本文只讲状态形状与观测入口"
  - "插件的发现、安装、清单解析（FLOW-10）；本文只讲 loadPluginAgents() 返回的 agent 如何并入 activeAgents"
entry_anchor: "AgentTool @ src/tools/AgentTool/AgentTool.tsx:196"
exit_anchor: "runInProcessTeammate @ src/utils/swarm/inProcessRunner.ts:883"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-TOOLS"
    from: "runTools @ src/services/tools/toolOrchestration.ts:19"
    to:   "tool.call @ src/services/tools/toolExecution.ts:1207"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-AGENT"
    from: "runTools @ src/services/tools/toolOrchestration.ts:19"
    to:   "runAgent @ src/tools/AgentTool/runAgent.ts:248"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-AGENT-TO-LOOP"
    from: "query @ src/tools/AgentTool/runAgent.ts:748"
    to:   "query @ src/query.ts:219"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-PERM-TO-AGENT"
    from: "handleSwarmWorkerPermission @ src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:40"
    to:   "registerPermissionCallback @ src/hooks/useSwarmPermissionPoller.ts:82"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-PERM-TO-TOOL"
    from: "buildAllow @ src/hooks/toolPermission/PermissionContext.ts:264"
    to:   "permissionDecision.behavior !== 'allow' @ src/services/tools/toolExecution.ts:995"
  - peer: FLOW-10
    direction: in
    anchor_id: "H-EXT-TO-AGENTS"
    from: "loadPluginAgents @ src/utils/plugins/loadPluginAgents.ts:231"
    to:   "pluginAgents @ src/tools/AgentTool/loadAgentsDir.ts:355"
unverifiable:
  - "依赖版本（无 package.json）"
  - "演化史（无 git）"
  - "缺失模块（见 _missing-modules.md）"
  - "src/coordinator/workerAgent.ts 不存在但被 builtInAgents.ts:39 以 require() 值引用；coordinator 模式下 getCoordinatorAgents() 返回什么 agent 列表，本树读不到"
  - "src/types/message.ts 不存在（182 文件引用）；本文所有 Message/AssistantMessage 相关结论只依赖属性访问点，未验证完整字段集"
  - "src/types/tools.ts 不存在；AgentToolProgress / ShellProgress 的字段未验证"
  - "src/hooks/toolPermission/handlers/interactiveHandler.ts 之外的分支细节不在本文范围；只确认了它在 useCanUseTool.tsx:160 被最后调用"
  - "GrowthBook gate 的线上取值（tengu_amber_flint、tengu_amber_stoat、tengu_hive_evidence、tengu_slim_subagent_claudemd 等）只读到调用点，读不到远端配置"
  - "feature() 是编译期常量；本树看不到 bunfig/构建配置，无法确定各 feature 的实际开关值，本文一律按「gated」描述而非默认路径"
open_questions:
  - "本树不是 git 仓库，无法回答「fork 与 swarm 谁先出现」「run_in_background 为何被 fork gate 移除」这类演化问题。"
  - "AgentTool.tsx:435 与 :99 的 'external' === 'ant' 是构建目标字面量比较，本快照恒为 false；remote isolation 分支与 isolation 枚举里的 'remote' 均为死代码，真实 ant 构建行为不可验证。"
  - "全树 grep 无任何深度计数参与判定；queryTracking.depth 只在 query.ts:350 与 forkedAgent.ts:454 递增并写入遥测。嵌套能力由 ALL_AGENT_DISALLOWED_TOOLS 决定（外部构建无 Agent 工具），ant 构建是否有其它拦截点无法证明。"
  - "src/coordinator/workerAgent.ts 被 builtInAgents.ts:39 以 require() 值引用但文件缺失；coordinator 模式下 getCoordinatorAgents() 返回什么 agent 列表不可推测。"
  - "src/types/message.ts 缺失（182 文件引用）；fork 前缀「保留 thinking 与全部 tool_use」的结论只基于 buildForkedMessages 对 message.content 的过滤与展开。"
  - "契约把 useTaskListWatcher 列为「主 UI 观察 agent 任务状态」的通道，实测它是「认领磁盘任务列表」的 hook，且调用点在 if ('external' === 'ant') 内（REPL.tsx:4070）。观测任务的真实通道是 AppState.tasks + isBackgroundTask。"
  - "runAgent 的 availableTools 语义不一致：AgentTool 传按 'acceptEdits' 重建的池，inProcessRunner 传父的原池（inProcessRunner.ts:1201），teammate 侧是否有意继承父池无说明。"
  - "TEAMMATE_MESSAGES_UI_CAP=50 的注释引用 BQ 分析（whale session 9a990de8、36.8GB、292 agents/2min），本树不可复核，只能确认常量与 appendCappedMessage 存在。"
  - "requiredMcpServers 有类型定义（loadAgentsDir.ts:122）与判定（:233），但 parseAgentFromMarkdown 与 AgentJsonSchema 都没有解析它的代码路径；填充链本树未见。"
  - "GrowthBook gate 的线上取值不可读：tengu_amber_flint（swarm killswitch）、tengu_amber_stoat、tengu_hive_evidence、tengu_slim_subagent_claudemd、tengu_auto_background_agents 只读到调用点与默认值。"
  - "tmux/iTerm2 后端的 pane 布局、getSwarmSocketName()（含 pid）的 socket 生命周期、reconnection.ts:23 的 computeInitialTeamContext 恢复路径依赖外部进程行为，无法从静态代码验证运行时效果。"
  - "stopTask 按 task.type 分派到各 Task 实现的 kill；本文只验证 LocalAgentTask（killAsyncAgent）与 InProcessTeammateTask（killInProcessTeammate）两条，RemoteAgentTask 与 LocalMainSessionTask 未展开。"
  - "fork gate 打开后 forceAsync 与 coordinator / assistantForceAsync / proactive 三条强制异步路径重叠；多 gate 同时打开时的优先级与用户可见差异，本树只有布尔或运算，无说明。"
---

# FLOW-07 子 Agent 与多 Agent 编排

## 1. 一句话总览

`Agent` 工具是一次「在同进程内、用一份独立 ToolUseContext 再跑一遍 `query()`」的调用：`AgentTool.call`（196）先按 `team_name`/`name`/`subagent_type`/`isolation` 四个条件把请求分流到**团队成员**、**fork**、**远程**或**普通子 Agent** 四条路径，再由 `runAgent`（248）用裁剪后的工具池、独立的 agentId、独立的 transcript 和继承来的权限上下文装配出新的一轮 `query()`（748）；「团队模式」与普通子 Agent 的根本差别不在 agent 循环，而在**生命周期**（跑完即结束 vs. 空闲后继续等消息）与**通信/审批通道**（无 vs. mailbox 文件 + leader 的 ToolUseConfirm 队列）。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant Q as query 主循环
    participant OT as runTools
    participant AT as AgentTool.call
    participant LAD as getAgentDefinitionsWithOverrides
    participant RA as runAgent
    participant TC as createSubagentContext
    participant Q2 as query 子循环
    participant SP as spawnTeammate
    participant SIT as spawnInProcessTeammate
    participant RIT as runInProcessTeammate
    participant CU as createInProcessCanUseTool
    participant BR as getLeaderToolUseConfirmQueue
    participant MB as writeToMailbox

    Q->>OT: runTools(toolUseBlocks, ...)
    OT->>AT: tool.call({prompt, subagent_type, ...})
    Note over AT: 分流判定 effectiveType / teamName&&name / effectiveIsolation
    AT->>LAD: activeAgents 查询 + filterDeniedAgents
    alt team_name && name 团队分支
        AT->>SP: spawnTeammate(config, toolUseContext)
        SP->>SIT: isInProcessEnabled() ? 走 in-process : 走 pane 后端
        SIT-->>SP: taskId + abortController + teammateContext
        SP->>RIT: startInProcessTeammate(config)
        Note over RIT: 常驻循环 runAgent → isIdle → waitForNextPromptOrShutdown
        RIT->>RA: runAgent(iterationAgentDefinition, ...)
        RA->>CU: 注入 canUseTool
        CU->>BR: setToolUseConfirmQueue 推入带 workerBadge 的 ToolUseConfirm
        BR-->>CU: onAllow / onReject
        CU->>MB: 桥不可用时退到 sendPermissionRequestViaMailbox
        AT-->>OT: status = teammate_spawned
    else 普通子 Agent 或 fork
        AT->>AT: buildForkedMessages 或 createUserMessage
        AT->>RA: runAgent({agentDefinition, promptMessages, availableTools, ...})
        RA->>TC: createSubagentContext(parentContext, overrides)
        TC-->>RA: agentToolUseContext
        RA->>Q2: query({messages, systemPrompt, canUseTool, toolUseContext, maxTurns})
        Q2-->>RA: yield Message
        RA-->>AT: yield Message
        AT-->>OT: status = completed 或 async_launched
    end
```

---

## 3. 分阶段正文

### 3.1 输入 schema 与字段语义

**做什么**
`baseInputSchema`（`:82`）定义五个基础字段：`description`（3–5 词）、`prompt`（任务正文）、`subagent_type`（可选）、`model`（`'sonnet' | 'opus' | 'haiku'`）、`run_in_background`（布尔）。`fullInputSchema`（`:91`）在其上 merge 三个多 Agent 字段 `name` / `team_name` / `mode`（`permissionModeSchema()`），再 extend 两个隔离字段 `isolation` 与 `cwd`。最终导出的是 `inputSchema`（`:110`），按两个条件做 `.omit()`。

**关键锚点**
- `baseInputSchema` @ [src/tools/AgentTool/AgentTool.tsx:82](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L82)
- `fullInputSchema` @ [src/tools/AgentTool/AgentTool.tsx:91](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L91)
- `inputSchema` @ [src/tools/AgentTool/AgentTool.tsx:110](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L110)
- `AgentToolInput` @ [src/tools/AgentTool/AgentTool.tsx:132](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L132)
- `permissionModeSchema` @ [src/utils/permissions/PermissionMode.ts:21](../../../claude-code-main/src/utils/permissions/PermissionMode.ts#L21)

**为什么这么设计**
三处 gate 都是「让模型看不见字段」而不是「看见了再拒绝」：
1. `feature('KAIROS')` 为假时 `.omit({cwd: true})`；
2. `isBackgroundTasksDisabled || isForkSubagentEnabled()` 为真时 `.omit({run_in_background: true})`——注意源码注释明确说这是因为 fork 实验把所有 spawn 强制成异步，此时 `run_in_background` 变成无效参数，而不是被禁用；
3. `isolation` 用 `("external" === 'ant' ? z.enum(['worktree','remote']) : z.enum(['worktree']))`，即外部构建的枚举里根本没有 `remote`。
源码注释（`:103`–`:108`）解释了为何用 `.omit()` 而不是在 `.extend()` 里做条件展开：展开会破坏 Zod 的类型推断，字段类型塌成 `unknown`。同时 `AgentToolInput`（`:132`）被手写成「永远包含全部可选字段」的宽类型，这样 `call()` 的解构不会因 gate 而报错。

**常见误解**
- 误以为 `subagent_type` 是必填。它是 `.optional()`；`call()` 在 `:322` 用 `subagent_type ?? (isForkSubagentEnabled() ? undefined : GENERAL_PURPOSE_AGENT.agentType)` 兜底，所以「省略 `subagent_type`」在 fork gate 关闭时等同 `general-purpose`，开启时才走 fork。
- 误以为 `run_in_background` 被 omit 就等于「后台被禁用」。omit 只是不把字段暴露给模型；是否异步由 `:567` 的 `shouldRunAsync` 六项或运算决定，其中包含 `forceAsync = isForkSubagentEnabled()`（`:557`）。
- 误以为 `isolation` 在此树能取 `'remote'`。`"external" === 'ant'` 是字符串字面量比较，本快照恒为 false，`'remote'` 不可达。

### 3.2 形态分流

**做什么**
`call()`（`:239`）解构出十个字段后，按固定顺序做四次分流：

1. `:269` `resolveTeamName({team_name}, appState)` → `team_name || appState.teamContext?.teamName`，且 `isAgentSwarmsEnabled()` 为假时直接返回 `undefined`。
2. `:272` 若 `isTeammate() && teamName && name` → 抛错（teammate 不能再 spawn teammate，roster 是扁平数组）。
3. `:278` 若 `isInProcessTeammate() && teamName && run_in_background === true` → 抛错（in-process teammate 不能开后台 agent）。`:361` 还有一条同源检查：`selectedAgent.background === true` 的 agent 定义也不能被 in-process teammate 使用。
4. `:284` `if (teamName && name)` → `:290` 调 `spawnTeammate(...)`，返回 `teammate_spawned`。
5. 否则进入 agent 路径：`:322` 算 `effectiveType`，`:323` 算 `isForkPath`；fork 路径先做递归守卫（`:332` 检查 `options.querySource === 'agent:builtin:fork'` 或 `isInForkChild(messages)`），再取 `FORK_AGENT`；普通路径用 `filterDeniedAgents`（`:342`）过滤后按 `agentType` 查找。
6. `:431` `effectiveIsolation = isolation ?? selectedAgent.isolation`；`:435` 的 remote 分支在本构建不可达；`worktree` 走 `:592` `createAgentWorktree(slug)`。

**关键锚点**
- `resolveTeamName` @ [src/tools/AgentTool/AgentTool.tsx:1388](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L1388)
- `isTeammate` @ [src/tools/AgentTool/AgentTool.tsx:272](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L272)
- `isInProcessTeammate` @ [src/tools/AgentTool/AgentTool.tsx:278](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L278)
- `spawnTeammate` @ [src/tools/AgentTool/AgentTool.tsx:290](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L290)
- `effectiveType` @ [src/tools/AgentTool/AgentTool.tsx:322](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L322)
- `isForkPath` @ [src/tools/AgentTool/AgentTool.tsx:323](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L323)
- `isInForkChild` @ [src/tools/AgentTool/AgentTool.tsx:332](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L332)
- `effectiveIsolation` @ [src/tools/AgentTool/AgentTool.tsx:431](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L431)
- `createAgentWorktree` @ [src/utils/worktree.ts:902](../../../claude-code-main/src/utils/worktree.ts#L902)

**为什么这么设计**
分流条件被刻意收敛到「两个必填参数同时存在」：`team_name` 与 `name` 都来自上下文或显式传参，所以「说得出名字」才等于「进团队」，避免普通子 Agent 被误注册进 roster。`:265`–`:267` 的注释给出理由：`TeamFile.members` 是一个带单一 `leadAgentId` 的扁平数组，嵌套 teammate 会让成员表失去来源信息。
递归守卫放在 `call()` 而不是工具池，是因为 fork 子 Agent 为了「工具定义逐字节一致以命中 prompt cache」必须保留 Agent 工具在池里（`useExactTools`）。因此只能在调用时拒绝，而不是在装配期剔除。

**常见误解**
- 误以为 `team_name` 单独出现就进团队模式。必须同时有 `name`；只有 `team_name` 时仍走普通 agent 路径。
- 误以为 `isolation: 'worktree'` 会改变分流。它不改变走哪条路径，只在 `:592` 建 worktree 并把 `worktreePath` 传给 `runAgentParams`，再由 `:641` `wrapWithCwd` 包住整段执行。
- 误以为 fork 守卫只看消息。主检查是 `options.querySource`（[`runAgent.ts:694`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L694) 在 `useExactTools` 时把 `querySource` 写进 `context.options`），因为 autocompact 会重写消息、冲掉 `<fork-boilerplate>` 文本；消息扫描只是兜底。

### 3.3 agent 定义解析与工具池裁剪

**做什么**
`getAgentDefinitionsWithOverrides`（`:296`）是 memoize 的 async 函数，返回 `{activeAgents, allAgents, failedFiles?}`。流程：`loadMarkdownFilesForSubdir('agents', cwd)`（`:308`）拿到 managed/user/project 三档 markdown → 逐个 `parseAgentFromMarkdown`（`:541`）→ 并发取 `loadPluginAgents()`（`:347`）→ 与 `getBuiltInAgents()`（`:22`）合并 → `getActiveAgentsFromList`（`:193`）按 built-in → plugin → user → project → flag → managed 顺序覆盖同名 `agentType`。
工具裁剪发生在两处：`filterToolsForAgent`（`:70`）先剔 `ALL_AGENT_DISALLOWED_TOOLS`（[`src/constants/tools.ts:36`](../../../claude-code-main/src/constants/tools.ts#L36)）、再剔 `CUSTOM_AGENT_DISALLOWED_TOOLS`、最后在 `isAsync` 时只保留 `ASYNC_AGENT_ALLOWED_TOOLS`（[`src/constants/tools.ts:55`](../../../claude-code-main/src/constants/tools.ts#L55)）；`resolveAgentTools`（`:122`）再把 `disallowedTools` 与显式 `tools` 列表应用上去，并解析 `Agent(a,b)` 里的 `allowedAgentTypes`。

**关键锚点**
- `getAgentDefinitionsWithOverrides` @ [src/tools/AgentTool/loadAgentsDir.ts:296](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L296)
- `loadMarkdownFilesForSubdir` @ [src/utils/markdownConfigLoader.ts:297](../../../claude-code-main/src/utils/markdownConfigLoader.ts#L297)
- `parseAgentFromMarkdown` @ [src/tools/AgentTool/loadAgentsDir.ts:541](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L541)
- `getActiveAgentsFromList` @ [src/tools/AgentTool/loadAgentsDir.ts:193](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L193)
- `getBuiltInAgents` @ [src/tools/AgentTool/builtInAgents.ts:22](../../../claude-code-main/src/tools/AgentTool/builtInAgents.ts#L22)
- `filterToolsForAgent` @ [src/tools/AgentTool/agentToolUtils.ts:70](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L70)
- `resolveAgentTools` @ [src/tools/AgentTool/agentToolUtils.ts:122](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L122)
- `ALL_AGENT_DISALLOWED_TOOLS` @ [src/constants/tools.ts:36](../../../claude-code-main/src/constants/tools.ts#L36)
- `ASYNC_AGENT_ALLOWED_TOOLS` @ [src/constants/tools.ts:55](../../../claude-code-main/src/constants/tools.ts#L55)
- `IN_PROCESS_TEAMMATE_ALLOWED_TOOLS` @ [src/constants/tools.ts:77](../../../claude-code-main/src/constants/tools.ts#L77)

**为什么这么设计**
- `ALL_AGENT_DISALLOWED_TOOLS` 里对 `AGENT_TOOL_NAME` 用了 `...(process.env.USER_TYPE === 'ant' ? [] : [AGENT_TOOL_NAME])`：外部构建的子 Agent 池里没有 Agent 工具，因此**不存在嵌套**；ant 构建才放行。这就是「嵌套深度限制」的实际实现方式——靠工具集合，而不是靠计数。
- `ASYNC_AGENT_ALLOWED_TOOLS` 是白名单制，注释明确列出被挡住的类型及理由（AgentTool/TaskOutputTool 防递归、ExitPlanModeTool 是主线程抽象、TaskStopTool 依赖主线程任务状态）。
- 唯一的两处例外写在 `filterToolsForAgent` 内部：`ExitPlanMode` 在 `permissionMode === 'plan'` 时放行；`isAgentSwarmsEnabled() && isInProcessTeammate()` 时把 Agent 工具和 `IN_PROCESS_TEAMMATE_ALLOWED_TOOLS`（TaskCreate/TaskGet/TaskList/TaskUpdate/SendMessage）重新加回。这解释了「为什么 in-process teammate 既能开同步子 Agent 又能用任务板，但不能开后台 agent」——后者由 `AgentTool.call` 的两条 throw 兜住。
- 内置定义里 Explore/Plan 用 `disallowedTools` 而非白名单（[`exploreAgent.ts:67`](../../../claude-code-main/src/tools/AgentTool/built-in/exploreAgent.ts#L67)），并带 `omitClaudeMd: true`（`:81`），注释说明是为了省掉对只读搜索 agent 无用的 commit/PR/lint 规则。
- `getActiveAgentsFromList` 的覆盖顺序让 managed（policy）能压过 project/user。

**常见误解**
- 误以为 `tools: ['*']` 等于「全部工具」。`resolveAgentTools` 的 wildcard 分支返回的是**已经过滤过的** `allowedAvailableTools`，不是原始池。
- 误以为自定义 agent 只能来自项目目录。加载顺序是 managed（`getManagedFilePath()/.claude/agents`）→ user（`getClaudeConfigHomeDir()/agents`）→ project（从 cwd 向上直到 git root 的每一层 `.claude/agents`），且 `isSettingSourceEnabled` 与 `isRestrictedToPluginOnly('agents')` 都会影响是否加载 user/project 档。
- 误以为 JSON 格式的 agent 也走 markdown 加载。JSON 走独立的 `parseAgentsFromJson`（`:521`），只由 `main.tsx`/`cli/print.ts` 的 CLI/SDK 入口注入，`source` 为 `flagSettings`。

### 3.4 runAgent 装配 query 参数

**做什么**
`runAgent`（`:248`）是 `async function*`，是整条链路里唯一直接 `query()` 的地方。装配顺序：
1. `:347` 取/生成 `agentId`；`:351` 若有 `transcriptSubdir` 调 `setAgentTranscriptSubdir`。
2. `:416` 定义 `agentGetAppState`：在父 state 基础上按需改 `mode`、置 `shouldAvoidPermissionPrompts`、置 `awaitAutomatedChecksBeforeDialog`，并在 `allowedTools !== undefined` 时（`:469`）**整体替换** `alwaysAllowRules.session`（保留 `cliArg`）。
3. `:500` 决定工具：`useExactTools ? availableTools : resolveAgentTools(...).resolvedTools`；随后 `:95` `initializeAgentMcpServers` 把 agent 专属 MCP 工具并进来（按 name uniqBy）。
4. `:508` 系统提示：有 `override.systemPrompt` 就用，否则 `:906` `getAgentSystemPrompt` 走 `enhanceSystemPromptWithEnvDetails`。
5. `:667` 构造 `agentOptions`（`isNonInteractiveSession`、`tools`、`commands: []`、`mainLoopModel`、`thinkingConfig`、`mcpClients`、`agentDefinitions`，fork 时额外带 `querySource`）。
6. `:700` `createSubagentContext(toolUseContext, {...})` 得到 `agentToolUseContext`；`:718` 若 `preserveToolUseResults` 则置位。
7. `:735` 记录初始 transcript、`:738` 写 metadata，然后 `:748` `for await (const message of query({...}))`。

**关键锚点**
- `runAgent` @ [src/tools/AgentTool/runAgent.ts:248](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248)
- `agentId` @ [src/tools/AgentTool/runAgent.ts:347](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L347)
- `setAgentTranscriptSubdir` @ [src/tools/AgentTool/runAgent.ts:352](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L352)
- `agentGetAppState` @ [src/tools/AgentTool/runAgent.ts:416](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L416)
- `allowedTools` @ [src/tools/AgentTool/runAgent.ts:469](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L469)
- `resolvedTools` @ [src/tools/AgentTool/runAgent.ts:500](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L500)
- `agentSystemPrompt` @ [src/tools/AgentTool/runAgent.ts:508](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L508)
- `agentOptions` @ [src/tools/AgentTool/runAgent.ts:667](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L667)
- `createSubagentContext` @ [src/tools/AgentTool/runAgent.ts:700](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L700)
- `preserveToolUseResults` @ [src/tools/AgentTool/runAgent.ts:718](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L718)
- `query` @ [src/tools/AgentTool/runAgent.ts:748](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748)
- `createSubagentContext` @ [src/utils/forkedAgent.ts:345](../../../claude-code-main/src/utils/forkedAgent.ts#L345)

**为什么这么设计**
「子 Agent 与主 Agent 的 `query()` 参数差异」可以逐项对照：

| 维度 | 主 Agent | 普通子 Agent | fork 子 Agent |
| --- | --- | --- | --- |
| `messages` 起点 | 会话历史 | 单条 `createUserMessage(prompt)` | 父 assistant 消息 + 占位 tool_result + 指令 |
| `systemPrompt` | 主提示 + env | 该 agent 定义自己的提示 + env | 父已渲染的字节（`renderedSystemPrompt`） |
| 工具集 | `assembleToolPool(主 mode)` | `assembleToolPool({...ctx, mode: agentMode ?? 'acceptEdits'})` 再 `resolveAgentTools` 过滤 | 父的 `options.tools` 原样（`useExactTools`） |
| `thinkingConfig` | 会话配置 | `{type:'disabled'}` | 继承父（cache 前缀一致） |
| `isNonInteractiveSession` | 会话值 | 异步时强制 `true` | 继承父 |
| 模型 | `mainLoopModel` | `getAgentModel(agent.model, ..., modelParam, mode)` | `model: 'inherit'`（且 `call()` 不传 `model`） |
| `commands` | 全量 | `[]` | `[]` |
| `maxTurns` | 无 | `agent.maxTurns`（多数为 undefined） | `FORK_AGENT.maxTurns = 200` |

思考配置与 `isNonInteractiveSession` 的继承是 fork 路径的硬要求：二者都参与 API 请求的 cache key，任一处不同就整段前缀失效。普通子 Agent 则相反，注释写明「disable thinking to control output token costs」。

**常见误解**
- 误以为子 Agent 共享父的 `readFileState`。`createSubagentContext` 里是 `cloneFileStateCache(...)`——克隆，不是共享；因此子 Agent 改了文件，父的读缓存不会自动失效。
- 误以为子 Agent 能写 AppState。只有 `shareSetAppState: !isAsync`（`:410`）时 `setAppState` 才指向父的；异步子 Agent 的 `setAppState` 是 `() => {}`。但 `setAppStateForTasks` 永远指向根 store（`:416`），否则后台 bash 任务永远不会被注册/杀掉。
- 误以为 `commands: []` 是 bug。子 Agent 没有斜杠命令表，技能通过 `agentDefinition.skills` 预加载成 `isMeta` 用户消息（`:639`）而不是命令。
- 误以为 fork 会重新计算系统提示。注释明确说重算可能因 GrowthBook 冷热状态漂移而破坏 cache，所以优先用 `toolUseContext.renderedSystemPrompt`；只有缺失时才回退重算。

### 3.5 fork：共享上下文的精确范围

**做什么**
`buildForkedMessages`（`:107`）把父的 assistant 消息整条克隆（保留 thinking、text 和**每一个** tool_use 块），再构造一条 user 消息：为每个 tool_use 生成 `tool_result`，内容统一是占位串 `FORK_PLACEHOLDER_RESULT`（`:93` `'Fork started — processing in background'`），最后追加该子 Agent 独有的指令块（`buildChildMessage`，`:171`）。结果形状是 `[...history, assistant(全部 tool_use), user(占位结果..., 指令)]`——只有最后一个 text 块因 agent 而异。
`FORK_AGENT`（`:60`）是一个合成定义：`tools: ['*']`、`maxTurns: 200`、`model: 'inherit'`、`permissionMode: 'bubble'`、`getSystemPrompt: () => ''`（注释说明它不被使用，因为 fork 路径总带 `override.systemPrompt`）。

**关键锚点**
- `isForkSubagentEnabled` @ [src/tools/AgentTool/forkSubagent.ts:32](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L32)
- `FORK_AGENT` @ [src/tools/AgentTool/forkSubagent.ts:60](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L60)
- `isInForkChild` @ [src/tools/AgentTool/forkSubagent.ts:78](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L78)
- `buildForkedMessages` @ [src/tools/AgentTool/forkSubagent.ts:107](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L107)
- `buildChildMessage` @ [src/tools/AgentTool/forkSubagent.ts:171](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L171)
- `FORK_PLACEHOLDER_RESULT` @ [src/tools/AgentTool/forkSubagent.ts:93](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L93)
- `buildForkedMessages` @ [src/tools/AgentTool/AgentTool.tsx:512](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L512)
- `useExactTools: true` @ [src/tools/AgentTool/AgentTool.tsx:632](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L632)
- `forkContextMessages` @ [src/tools/AgentTool/AgentTool.tsx:630](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L630)
- `buildWorktreeNotice` @ [src/tools/AgentTool/forkSubagent.ts:205](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L205)

**为什么这么设计**
共享的是**字节级前缀**，不是「语境理解」：
- 父 assistant 消息整条保留，因此子 Agent 看得到父调用 Agent 工具时的思考与全部 tool_use；
- 所有 tool_result 用同一个占位串，保证 N 个 fork 子 Agent 的请求前缀逐字节相同，从而共享同一条 prompt cache；
- 每个子 Agent 的差异被压到最后一个 text 块，即指令本身，这使 cache 命中发生在差异点之前。
`permissionMode: 'bubble'` 是第二个关键点：它让 fork 子 Agent 的权限提示「冒泡」到父终端；[`runAgent.ts:440`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L440) 的 `shouldAvoidPrompts` 判定里专门有 `agentPermissionMode === 'bubble' ? false` 这一支，并进一步在 `isAsync && !shouldAvoidPrompts` 时打开 `awaitAutomatedChecksBeforeDialog`。
`isForkSubagentEnabled` 自身带三条互斥条件：`isCoordinatorMode()` 为真时关闭（coordinator 已有自己的编排模型）、`getIsNonInteractiveSession()` 为真时关闭、`feature('FORK_SUBAGENT')` 为假时关闭。

**常见误解**
- 误以为 fork 共享父的会话历史对象。共享的是**复制出的消息副本**（`uuid: randomUUID()`，content 数组 `[...]` 浅拷贝），父的对象不被修改。
- 误以为 fork 子 Agent 的 tool_result 是真结果。全部是同一个占位串；子 Agent 要拿真实结果必须自己重新执行工具。
- 误以为 `maxTurns: 200` 是全局默认。它只写在 `FORK_AGENT`；普通 agent 的 `maxTurns` 来自 frontmatter，多数未设置，即不限制。
- 误以为 fork 与 worktree 互斥。二者可叠加：[`AgentTool.tsx:596`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L596) 在 `isForkPath && worktreeInfo` 时追加 `buildWorktreeNotice(parentCwd, worktreeCwd)` 作为最新一条用户消息，提示子 Agent 翻译路径并重读可能过期的文件。

### 3.6 团队模式：TeamCreate → spawnTeammate → runInProcessTeammate

**做什么**
1. `TeamCreateTool.call`（`:74` → `:128`）：若 `appState.teamContext?.teamName` 已存在则抛错（一个 leader 只能管一个队）；用 `generateUniqueTeamName` 避开重名；`leadAgentId = formatAgentId(TEAM_LEAD_NAME, finalTeamName)`（形如 `team-lead@my-team`）；写 `TeamFile`（[`src/utils/swarm/teamHelpers.ts:64`](../../../claude-code-main/src/utils/swarm/teamHelpers.ts#L64)），成员表初始只含 leader；`resetTaskList` + `ensureTasksDir` 建同名任务列表；`setLeaderTeamName` 注册；最后写 `appState.teamContext`。
2. `spawnTeammate`（[`src/tools/shared/spawnMultiAgent.ts:1088`](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L1088)）→ `handleSpawn`（`:1040`）：`isInProcessEnabled()` 为真走 `handleSpawnInProcess`（`:840`），否则先 `detectAndGetBackend()`，失败且模式为 `auto` 时 `markInProcessFallback()` 再回落 in-process；成功则按 `use_splitpane` 走 split pane 或独立窗口（tmux/iTerm2 后端）。
3. in-process 分支：`spawnInProcessTeammate`（[`src/utils/swarm/spawnInProcess.ts:104`](../../../claude-code-main/src/utils/swarm/spawnInProcess.ts#L104)）生成 `agentId = name@teamName`、`taskId = generateTaskId('in_process_teammate')`、**独立的** AbortController（注释：teammate 不应因 leader 的 query 被中断而终止）、`createTeammateContext`、注册 `InProcessTeammateTaskState`，返回后由 `handleSpawnInProcess` 调 `startInProcessTeammate`（[`src/utils/swarm/inProcessRunner.ts:1544`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L1544)）。
4. `runInProcessTeammate`（`:883`）是常驻循环：`while (!abort && !shouldExit)` → 每次迭代建 `currentWorkAbortController`（Escape 只停当前轮）→ `runWithTeammateContext` + `runWithAgentContext` → `:1175` 调 `runAgent` → 结束后标 `isIdle: true` 并 `:1334` `sendIdleNotification` → `:1354` `waitForNextPromptOrShutdown` 等下一轮。

**关键锚点**
- `TeamCreateTool` @ [src/tools/TeamCreateTool/TeamCreateTool.ts:74](../../../claude-code-main/src/tools/TeamCreateTool/TeamCreateTool.ts#L74)
- `TeamFile` @ [src/utils/swarm/teamHelpers.ts:64](../../../claude-code-main/src/utils/swarm/teamHelpers.ts#L64)
- `formatAgentId` @ [src/utils/agentId.ts:38](../../../claude-code-main/src/utils/agentId.ts#L38)
- `spawnTeammate` @ [src/tools/shared/spawnMultiAgent.ts:1088](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L1088)
- `handleSpawn` @ [src/tools/shared/spawnMultiAgent.ts:1040](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L1040)
- `handleSpawnInProcess` @ [src/tools/shared/spawnMultiAgent.ts:840](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L840)
- `isInProcessEnabled` @ [src/utils/swarm/backends/registry.ts:351](../../../claude-code-main/src/utils/swarm/backends/registry.ts#L351)
- `markInProcessFallback` @ [src/utils/swarm/backends/registry.ts:326](../../../claude-code-main/src/utils/swarm/backends/registry.ts#L326)
- `spawnInProcessTeammate` @ [src/utils/swarm/spawnInProcess.ts:104](../../../claude-code-main/src/utils/swarm/spawnInProcess.ts#L104)
- `createTeammateContext` @ [src/utils/teammateContext.ts:83](../../../claude-code-main/src/utils/teammateContext.ts#L83)
- `startInProcessTeammate` @ [src/tools/shared/spawnMultiAgent.ts:912](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L912)
- `runInProcessTeammate` @ [src/utils/swarm/inProcessRunner.ts:883](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L883)
- `resolvedAgentDefinition` @ [src/utils/swarm/inProcessRunner.ts:975](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L975)
- `runAgent` @ [src/utils/swarm/inProcessRunner.ts:1175](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L1175)
- `waitForNextPromptOrShutdown` @ [src/utils/swarm/inProcessRunner.ts:689](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L689)
- `readMailbox` @ [src/utils/teammateMailbox.ts:84](../../../claude-code-main/src/utils/teammateMailbox.ts#L84)
- `writeToMailbox` @ [src/utils/teammateMailbox.ts:134](../../../claude-code-main/src/utils/teammateMailbox.ts#L134)

**为什么这么设计**
- **leader/teammate 不是两种代码路径**，只是身份差异：leader 没有 `CLAUDE_CODE_AGENT_ID`（或 id 恰为 `team-lead`），`isTeamLeader`（[`permissionSync.ts:581`](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L581)）据此判定；[`TeamCreateTool.ts:219`](../../../claude-code-main/src/tools/TeamCreateTool/TeamCreateTool.ts#L219) 的注释明确说「故意不给 leader 设 `CLAUDE_CODE_AGENT_ID`，因为 leader 不是 teammate，`isTeammate()` 必须为 false」。
- **teammate 的 agent 定义是每轮重建的**：`runInProcessTeammate` 在 `:975` 构造一个 `CustomAgentDefinition`，`permissionMode` 先写死 `'default'`（注释：让 teammate 始终拿到全量工具权限，不受 leader 当前 mode 影响），再在每次迭代从 `task.permissionMode` 读当前值覆盖——这样 leader 用 Shift+Tab 切 mode 能按 teammate 生效。`tools` 若是显式列表则强制并上 SendMessage / TeamCreate / TeamDelete / TaskCreate / TaskGet / TaskList / TaskUpdate 七个「团队必需」工具。
- **teammate 系统提示 = 主提示 + `TEAMMATE_SYSTEM_PROMPT_ADDENDUM`（`:937`）+ 可选 agent 定义提示**；`systemPromptMode` 支持 `'replace'`（完全替换）与 `'append'`（追加在默认之后）两种覆盖。加言部分只讲一件事：文字回复队友看不见，必须用 `SendMessage`。
- **通信通道是文件 mailbox**，不是 socket、也不是纯内存队列：`getInboxPath` 为 `~/.claude/teams/<team>/inboxes/<agent>.json`，`writeToMailbox` 先 `wx` 建文件、再用 `proper-lockfile`（10 次退避重试）加锁、锁内重读-追加-写回。in-process teammate 每 500ms 轮询一次自己的 inbox；tmux teammate 是独立进程，读同一批文件。`getSwarmSocketName()` 只在「不在 tmux 内」的外部 swarm 会话里给 tmux 客户端用独立 socket。
- **取消息有优先级**：`waitForNextPromptOrShutdown` 先扫未读里的 shutdown_request（最高），再优先 `from === TEAM_LEAD_NAME` 的消息，最后才是任意未读；此外每轮先查 `task.pendingUserMessages` 内存队列（transcript 视图里直接打字进来的消息），最后才 `tryClaimNextTask` 从任务板领活。
- **结果回传是「不自动回传」**：源码注释写明 teammate 的响应不会自动发给 leader，必须显式用 SendMessage；只有 idle 状态会通过 `sendIdleNotification` 广播。

**常见误解**
- 误以为 in-process teammate 是「后台任务的一种」。它的状态机不同：`status` 有 `running`，另有独立的 `isIdle`；空闲不是 `completed`，任务不会被驱逐，`killInProcessTeammate`（[`spawnInProcess.ts:227`](../../../claude-code-main/src/utils/swarm/spawnInProcess.ts#L227)）才把它置 `killed` 并在 `STOPPED_DISPLAY_MS` 后 `evictTerminalTask`。
- 误以为 mailbox 就是 socket。文件是唯一权威通道；`UDS_INBOX` feature 只是给 `SendMessage` 的 `to` 增加了 `uds:<socket-path>` 与 `bridge:<session-id>` 两种额外目标形式。
- 误以为 teammate 之间可以随意嵌套。[`AgentTool.tsx:272`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L272) 明确禁止 teammate 再 spawn teammate（含 tmux 队友，因为 roster 扁平），只能 spawn 无名的普通同步子 Agent。
- 误以为 in-process teammate 的消息全在 `task.messages`。那只是给缩放视图用的 UI 镜像，上限 `TEAMMATE_MESSAGES_UI_CAP = 50`（`appendCappedMessage` 截断）；完整历史在 runner 的 `allMessages` 与磁盘 transcript 里。注释给出量化理由：500+ 轮时每 agent 约 20MB RSS，swarm 突发时每并发 agent 约 125MB。

### 3.7 权限继承与 leader 代批

**做什么**
权限有三层，逐层不同：
1. **装配期（工具池）**：[`AgentTool.tsx:573`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L573) `workerPermissionContext = {...appState.toolPermissionContext, mode: selectedAgent.permissionMode ?? 'acceptEdits'}`，再 `:577` `assembleToolPool(workerPermissionContext, appState.mcp.tools)`。注释强调 worker 的工具池是独立算的，不受父的工具限制影响。
2. **运行期（模式与提示开关）**：[`runAgent.ts:416`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L416) `agentGetAppState` 在 agent 定义了 `permissionMode` 时覆盖 mode，但**不覆盖**父已是 `bypassPermissions` / `acceptEdits` /（`TRANSCRIPT_CLASSIFIER` 下的）`auto` 的情况；然后按 `canShowPermissionPrompts`（缺省 `!isAsync`，`bubble` 模式恒为可显示）设 `shouldAvoidPermissionPrompts`，并在 `isAsync && !shouldAvoidPrompts` 时设 `awaitAutomatedChecksBeforeDialog = true`。
3. **决策期（谁来批）**：`useCanUseTool.tsx` 的 `ask` 分支是三段顺序回退——`:96` `handleCoordinatorPermission` → `:113` `handleSwarmWorkerPermission` → `:160` `handleInteractivePermission`，前两个返回 `null`/假值时交给下一个。

**关键锚点**
- `workerPermissionContext` @ [src/tools/AgentTool/AgentTool.tsx:573](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L573)
- `assembleToolPool` @ [src/tools/AgentTool/AgentTool.tsx:577](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L577)
- `handleCoordinatorPermission` @ [src/hooks/useCanUseTool.tsx:96](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L96)
- `handleSwarmWorkerPermission` @ [src/hooks/useCanUseTool.tsx:113](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L113)
- `handleInteractivePermission` @ [src/hooks/useCanUseTool.tsx:160](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L160)
- `handleCoordinatorPermission` @ [src/hooks/toolPermission/handlers/coordinatorHandler.ts:26](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L26)
- `handleSwarmWorkerPermission` @ [src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:40](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L40)
- `registerPermissionCallback` @ [src/hooks/useSwarmPermissionPoller.ts:82](../../../claude-code-main/src/hooks/useSwarmPermissionPoller.ts#L82)
- `processMailboxPermissionResponse` @ [src/hooks/useSwarmPermissionPoller.ts:124](../../../claude-code-main/src/hooks/useSwarmPermissionPoller.ts#L124)
- `registerLeaderToolUseConfirmQueue` @ [src/utils/swarm/leaderPermissionBridge.ts:28](../../../claude-code-main/src/utils/swarm/leaderPermissionBridge.ts#L28)
- `getLeaderToolUseConfirmQueue` @ [src/utils/swarm/leaderPermissionBridge.ts:34](../../../claude-code-main/src/utils/swarm/leaderPermissionBridge.ts#L34)
- `registerLeaderSetToolPermissionContext` @ [src/utils/swarm/leaderPermissionBridge.ts:42](../../../claude-code-main/src/utils/swarm/leaderPermissionBridge.ts#L42)
- `registerLeaderToolUseConfirmQueue` @ [src/screens/REPL.tsx:1179](../../../claude-code-main/src/screens/REPL.tsx#L1179)
- `createPermissionRequest` @ [src/utils/swarm/permissionSync.ts:167](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L167)
- `sendPermissionRequestViaMailbox` @ [src/utils/swarm/permissionSync.ts:676](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L676)
- `SwarmPermissionRequestSchema` @ [src/utils/swarm/permissionSync.ts:49](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L49)
- `isSwarmWorker` @ [src/utils/swarm/permissionSync.ts:596](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L596)
- `createInProcessCanUseTool` @ [src/utils/swarm/inProcessRunner.ts:128](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L128)

**为什么这么设计**
`leaderPermissionBridge.ts` 与 `permissionSync.ts` 的分工不是「新旧替代」，而是**两条并行通道 + 主备关系**：

| 维度 | leaderPermissionBridge.ts | permissionSync.ts |
| --- | --- | --- |
| 位置 | 模块级两个变量（`registeredSetter` / `registeredPermissionContextSetter`） | 磁盘目录 `~/.claude/teams/<team>/permissions/{pending,resolved}` + mailbox |
| 注册方 | leader 的 REPL：[`REPL.tsx:1179`](../../../claude-code-main/src/screens/REPL.tsx#L1179) 注册队列 setter、`:2379` 注册 permission context setter | 无注册；worker 侧直接 `createPermissionRequest` 后写文件/发 mailbox |
| 使用方 | 同进程的 in-process teammate（`createInProcessCanUseTool`） | 跨进程的 tmux/iTerm2 worker（`swarmWorkerHandler`）+ in-process 的退路 |
| 交互形态 | 直接把一条带 `workerBadge{name,color}` 的 `ToolUseConfirm` 推进 leader 的队列，复用 leader 自己的 BashPermissionRequest / FileEditToolDiff 等工具专属 UI | 序列化成 `SwarmPermissionRequest`（含 `id/workerId/toolName/toolUseId/input/permissionSuggestions/status/createdAt`），leader 侧轮询/写入 resolution，worker 侧轮询 mailbox 取回 |
| 审批结果落回 | `onAllow` 里 `persistPermissionUpdates` 后再 `applyPermissionUpdates` 写回 leader 的 `toolPermissionContext`，且 `{preserveMode: true}`（防止 worker 被改写的 `acceptEdits` 泄漏回 coordinator） | `processMailboxPermissionResponse` 触发先前注册的 callback，再走 `ctx.handleUserAllow` |

之所以需要 bridge：`inProcessRunner` 是**非 React 代码**，但 leader 的 `setToolUseConfirmQueue` 是 React state setter。bridge 用模块级变量把 setter 暴露给非 React 调用方，注释写得很直白（[`leaderPermissionBridge.ts:4`](../../../claude-code-main/src/utils/swarm/leaderPermissionBridge.ts#L4)–`:10`）。bridge 不可用时 `createInProcessCanUseTool` 退到 mailbox：`sendPermissionRequestViaMailbox` 发请求，然后 500ms `setInterval` 轮询自己的 inbox，命中 `isPermissionResponse` 且 `request_id` 匹配就 `processMailboxPermissionResponse`。

`handleSwarmWorkerPermission`（[`swarmWorkerHandler.ts:40`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L40)）针对的是**独立进程**的 worker：`if (!isAgentSwarmsEnabled() || !isSwarmWorker()) return null` 先自门控；然后 Bash 先尝试 `ctx.tryClassifier` 自动放行；否则 `createPermissionRequest` → **先注册 callback 再发请求**（注释：避免 leader 先回、callback 还没注册的竞态）→ `sendPermissionRequestViaMailbox` → 在 `appState.pendingWorkerRequest` 上挂 UI 指示 → abort 时 `cancelAndAbort` 兜底。

**常见误解**
- 误以为子 Agent 继承父的 allow 规则。[`runAgent.ts:469`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L469) 的语义相反：只要传了 `allowedTools`，就是**替换**全部 session 级 allow 规则（只保留 `cliArg`，即 SDK `--allowedTools`），目的正是「父的批准不要漏过去」。
- 误以为 `permissionMode: 'bubble'` 是「免批」。它只是让提示能显示到父终端；[`runAgent.ts:442`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L442) 的 `shouldAvoidPrompts` 因此为 `false`，进而打开 `awaitAutomatedChecksBeforeDialog`。
- 误以为 in-process teammate 完全不用 mailbox 做权限。bridge 是主路径，但 mailbox 是实现的退路（`createInProcessCanUseTool` 的 else 分支）；两条路径都用 `SUBAGENT_REJECT_MESSAGE` 作为拒绝话术。
- 误以为 coordinator handler 会自己弹窗。它只做「hooks → classifier」两步自动化尝试，然后 `return null` 交给下一段；`awaitAutomatedChecksBeforeDialog` 为假时它整个被跳过（[`useCanUseTool.tsx:95`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L95)）。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `baseInputSchema` | [`src/tools/AgentTool/AgentTool.tsx:82`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L82) | 五个基础字段：description/prompt/subagent_type/model/run_in_background |
| 2 | `fullInputSchema` | [`src/tools/AgentTool/AgentTool.tsx:91`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L91) | 并入 name/team_name/mode，再 extend isolation/cwd |
| 3 | `inputSchema` | [`src/tools/AgentTool/AgentTool.tsx:110`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L110) | 两处 `.omit()`：cwd 按 KAIROS，run_in_background 按后台禁用或 fork gate |
| 4 | `AgentToolInput` | [`src/tools/AgentTool/AgentTool.tsx:132`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L132) | 手写宽类型，保证 gate 后解构不报错 |
| 5 | `outputSchema` | [`src/tools/AgentTool/AgentTool.tsx:141`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L141) | sync/async 的 union；teammate_spawned 与 remote_launched 故意不入 schema |
| 6 | `AgentTool` | [`src/tools/AgentTool/AgentTool.tsx:196`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L196) | 入口，`buildTool({...})` |
| 7 | `call` | [`src/tools/AgentTool/AgentTool.tsx:239`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L239) | 十字段解构 + 四次分流 |
| 8 | `spawnTeammate` | [`src/tools/AgentTool/AgentTool.tsx:290`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L290) | team_name 且 name 时的团队分支 |
| 9 | `effectiveType` | [`src/tools/AgentTool/AgentTool.tsx:322`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L322) | `subagent_type ?? (fork gate ? undefined : general-purpose)` |
| 10 | `isInForkChild` | [`src/tools/AgentTool/AgentTool.tsx:332`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L332) | fork 递归守卫的消息兜底检查 |
| 11 | `effectiveIsolation` | [`src/tools/AgentTool/AgentTool.tsx:431`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L431) | 显式参数覆盖 agent 定义的 isolation |
| 12 | `runAgentParams` | [`src/tools/AgentTool/AgentTool.tsx:603`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L603) | 传给 runAgent 的完整参数对象 |
| 13 | `useExactTools: true` | [`src/tools/AgentTool/AgentTool.tsx:632`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L632) | 仅 fork 路径置位，复用父的工具数组 |
| 14 | `shouldRunAsync` | [`src/tools/AgentTool/AgentTool.tsx:567`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L567) | 六项或运算：显式后台/agent 定义/coordinator/fork/assistant/proactive |
| 15 | `workerPermissionContext` | [`src/tools/AgentTool/AgentTool.tsx:573`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L573) | worker 工具池用独立 mode 装配 |
| 16 | `runAgent` | [`src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248) | 唯一调用 query() 的 async generator |
| 17 | `agentGetAppState` | [`src/tools/AgentTool/runAgent.ts:416`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L416) | 运行期权限上下文的包装层 |
| 18 | `allowedTools` | [`src/tools/AgentTool/runAgent.ts:469`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L469) | 替换 session 级 allow 规则，仅保留 cliArg |
| 19 | `resolvedTools` | [`src/tools/AgentTool/runAgent.ts:500`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L500) | `useExactTools ? availableTools : resolveAgentTools(...)` |
| 20 | `agentOptions` | [`src/tools/AgentTool/runAgent.ts:667`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L667) | 子 Agent 的 options：tools/commands:[]/模型/thinking/mcp |
| 21 | `createSubagentContext` | [`src/tools/AgentTool/runAgent.ts:700`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L700) | 构造独立 ToolUseContext |
| 22 | `query` | [`src/tools/AgentTool/runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748) | 子 Agent 进入主循环的交接点 |
| 23 | `filterToolsForAgent` | [`src/tools/AgentTool/agentToolUtils.ts:70`](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L70) | 三层过滤 + 两处例外放行 |
| 24 | `resolveAgentTools` | [`src/tools/AgentTool/agentToolUtils.ts:122`](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L122) | wildcard 展开、disallowedTools、allowedAgentTypes |
| 25 | `runAsyncAgentLifecycle` | [`src/tools/AgentTool/agentToolUtils.ts:508`](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L508) | 异步 agent 的流消费、进度、完成/失败/通知 |
| 26 | `isForkSubagentEnabled` | [`src/tools/AgentTool/forkSubagent.ts:32`](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L32) | 三条互斥条件：feature、coordinator、非交互 |
| 27 | `FORK_AGENT` | [`src/tools/AgentTool/forkSubagent.ts:60`](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L60) | 合成定义：tools ['*']、maxTurns 200、model inherit、permissionMode bubble |
| 28 | `buildForkedMessages` | [`src/tools/AgentTool/forkSubagent.ts:107`](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L107) | 父 assistant 消息 + 占位 tool_result + 指令 |
| 29 | `buildChildMessage` | [`src/tools/AgentTool/forkSubagent.ts:171`](../../../claude-code-main/src/tools/AgentTool/forkSubagent.ts#L171) | fork 子 Agent 的十条硬规则与输出格式 |
| 30 | `getAgentDefinitionsWithOverrides` | [`src/tools/AgentTool/loadAgentsDir.ts:296`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L296) | memoize 的 agent 定义装载总入口 |
| 31 | `parseAgentFromMarkdown` | [`src/tools/AgentTool/loadAgentsDir.ts:541`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L541) | frontmatter → CustomAgentDefinition |
| 32 | `getBuiltInAgents` | [`src/tools/AgentTool/builtInAgents.ts:22`](../../../claude-code-main/src/tools/AgentTool/builtInAgents.ts#L22) | 内置列表的真源，含 coordinator 短路 |
| 33 | `areExplorePlanAgentsEnabled` | [`src/tools/AgentTool/builtInAgents.ts:13`](../../../claude-code-main/src/tools/AgentTool/builtInAgents.ts#L13) | Explore/Plan 的 feature + GrowthBook 双门 |
| 34 | `ALL_AGENT_DISALLOWED_TOOLS` | [`src/constants/tools.ts:36`](../../../claude-code-main/src/constants/tools.ts#L36) | 外部构建含 Agent 工具 → 决定能否嵌套 |
| 35 | `ASYNC_AGENT_ALLOWED_TOOLS` | [`src/constants/tools.ts:55`](../../../claude-code-main/src/constants/tools.ts#L55) | 异步 agent 白名单 |
| 36 | `IN_PROCESS_TEAMMATE_ALLOWED_TOOLS` | [`src/constants/tools.ts:77`](../../../claude-code-main/src/constants/tools.ts#L77) | 仅 in-process teammate 放行的任务板与 SendMessage |
| 37 | `TeamCreateTool` | [`src/tools/TeamCreateTool/TeamCreateTool.ts:74`](../../../claude-code-main/src/tools/TeamCreateTool/TeamCreateTool.ts#L74) | 建队、写 TeamFile、建任务列表 |
| 38 | `TeamFile` | [`src/utils/swarm/teamHelpers.ts:64`](../../../claude-code-main/src/utils/swarm/teamHelpers.ts#L64) | 团队配置形状，members 为扁平数组 |
| 39 | `spawnTeammate` | [`src/tools/shared/spawnMultiAgent.ts:1088`](../../../claude-code-main/src/tools/shared/spawnMultiAgent.ts#L1088) | 团队 spawn 的唯一主入口 |
| 40 | `isInProcessEnabled` | [`src/utils/swarm/backends/registry.ts:351`](../../../claude-code-main/src/utils/swarm/backends/registry.ts#L351) | 决定走 in-process 还是 pane 后端 |
| 41 | `spawnInProcessTeammate` | [`src/utils/swarm/spawnInProcess.ts:104`](../../../claude-code-main/src/utils/swarm/spawnInProcess.ts#L104) | 建 identity/context/AbortController，注册任务 |
| 42 | `runInProcessTeammate` | [`src/utils/swarm/inProcessRunner.ts:883`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L883) | teammate 常驻循环主体 |
| 43 | `resolvedAgentDefinition` | [`src/utils/swarm/inProcessRunner.ts:975`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L975) | 每轮重建的 teammate agent 定义，强注七个团队工具 |
| 44 | `waitForNextPromptOrShutdown` | [`src/utils/swarm/inProcessRunner.ts:689`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L689) | 500ms 轮询：pendingUserMessages → shutdown → lead → 任意 → 任务板 |
| 45 | `TEAMMATE_SYSTEM_PROMPT_ADDENDUM` | [`src/utils/swarm/inProcessRunner.ts:937`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L937) | 只讲一件事：文字回复队友看不见，必须 SendMessage |
| 46 | `createInProcessCanUseTool` | [`src/utils/swarm/inProcessRunner.ts:128`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L128) | teammate 的 canUseTool：bridge 优先、mailbox 兜底 |
| 47 | `registerLeaderToolUseConfirmQueue` | [`src/utils/swarm/leaderPermissionBridge.ts:28`](../../../claude-code-main/src/utils/swarm/leaderPermissionBridge.ts#L28) | leader 的 React setter 暴露给非 React 代码 |
| 48 | `registerLeaderToolUseConfirmQueue` | [`src/screens/REPL.tsx:1179`](../../../claude-code-main/src/screens/REPL.tsx#L1179) | 实际注册点（另一个 setter 在 2379） |
| 49 | `sendPermissionRequestViaMailbox` | [`src/utils/swarm/permissionSync.ts:676`](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L676) | 跨进程审批的发送端 |
| 50 | `processMailboxPermissionResponse` | [`src/hooks/useSwarmPermissionPoller.ts:124`](../../../claude-code-main/src/hooks/useSwarmPermissionPoller.ts#L124) | 收到响应后触发已注册 callback |
| 51 | `handleCoordinatorPermission` | [`src/hooks/toolPermission/handlers/coordinatorHandler.ts:26`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L26) | 回退链第一段：hooks → classifier → null |
| 52 | `handleSwarmWorkerPermission` | [`src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:40`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L40) | 回退链第二段：classifier → mailbox → pending |
| 53 | `handleCoordinatorPermission` | [`src/hooks/useCanUseTool.tsx:96`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L96) | 三段回退的调度点（第二、三段在 113/160） |
| 54 | `createSubagentContext` | [`src/utils/forkedAgent.ts:345`](../../../claude-code-main/src/utils/forkedAgent.ts#L345) | 克隆 readFileState、按 share 标志决定 setAppState |
| 55 | `LocalAgentTaskState` | [`src/tasks/LocalAgentTask/LocalAgentTask.tsx:116`](../../../claude-code-main/src/tasks/LocalAgentTask/LocalAgentTask.tsx#L116) | 后台 agent 的任务形状 |
| 56 | `registerAsyncAgent` | [`src/tasks/LocalAgentTask/LocalAgentTask.tsx:466`](../../../claude-code-main/src/tasks/LocalAgentTask/LocalAgentTask.tsx#L466) | 异步 agent 注册 |
| 57 | `enqueueAgentNotification` | [`src/tasks/LocalAgentTask/LocalAgentTask.tsx:197`](../../../claude-code-main/src/tasks/LocalAgentTask/LocalAgentTask.tsx#L197) | 拼 `<task-notification>` 并原子去重 |
| 58 | `RemoteAgentTaskState` | [`src/tasks/RemoteAgentTask/RemoteAgentTask.tsx:22`](../../../claude-code-main/src/tasks/RemoteAgentTask/RemoteAgentTask.tsx#L22) | 远程 agent 任务形状（多一个 pollStartedAt） |
| 59 | `InProcessTeammateTaskState` | [`src/tasks/InProcessTeammateTask/types.ts:22`](../../../claude-code-main/src/tasks/InProcessTeammateTask/types.ts#L22) | teammate 任务形状，含 isIdle/shutdownRequested |
| 60 | `TEAMMATE_MESSAGES_UI_CAP` | [`src/tasks/InProcessTeammateTask/types.ts:101`](../../../claude-code-main/src/tasks/InProcessTeammateTask/types.ts#L101) | UI 镜像上限 50 条 |
| 61 | `TaskState` | [`src/tasks/types.ts:12`](../../../claude-code-main/src/tasks/types.ts#L12) | 七类任务的联合 |
| 62 | `stopTask` | [`src/tasks/stopTask.ts:38`](../../../claude-code-main/src/tasks/stopTask.ts#L38) | 按 type 分派到各 Task 实现的 kill |
| 63 | `isCoordinatorMode` | [`src/coordinator/coordinatorMode.ts:36`](../../../claude-code-main/src/coordinator/coordinatorMode.ts#L36) | feature 门 + 环境变量 |
| 64 | `applyCoordinatorToolFilter` | [`src/utils/toolPool.ts:35`](../../../claude-code-main/src/utils/toolPool.ts#L35) | coordinator 只剩四个工具 |
| 65 | `getAgentTranscriptPath` | [`src/utils/sessionStorage.ts:247`](../../../claude-code-main/src/utils/sessionStorage.ts#L247) | `.../subagents/[subdir]/agent-<agentId>.jsonl` |
| 66 | `setAgentTranscriptSubdir` | [`src/utils/sessionStorage.ts:236`](../../../claude-code-main/src/utils/sessionStorage.ts#L236) | 内存 map，按 agentId 分组 transcript |
| 67 | `isAgentSwarmsEnabled` | [`src/utils/agentSwarmsEnabled.ts:24`](../../../claude-code-main/src/utils/agentSwarmsEnabled.ts#L24) | ant 恒真；外部需 opt-in + killswitch |

---

## 5. 数据结构与消息形态

### 5.1 AgentDefinition（三型联合）

`BaseAgentDefinition`（[`loadAgentsDir.ts:106`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L106)）的字段：

| 字段 | 类型 | 语义 |
| --- | --- | --- |
| `agentType` | `string` | 唯一键，来自 frontmatter 的 `name` |
| `whenToUse` | `string` | 注入主 Agent 工具描述的「何时用」文本 |
| `tools` | `string[]?` | 显式工具列表；缺省或 `['*']` 表示通配（仍经过滤） |
| `disallowedTools` | `string[]?` | 黑名单，在通配/列表之后应用 |
| `skills` | `string[]?` | 预加载技能名，按 `:` 后缀回退匹配插件命名空间 |
| `mcpServers` | `AgentMcpServerSpec[]?` | 字符串（引用已有）或内联配置；启动时连接、结束时清理 |
| `hooks` | `HooksSettings?` | 会话作用域 hook，`registerFrontmatterHooks` 注册 |
| `color` | `AgentColorName?` | UI 颜色，spawn 前 `setAgentColor` |
| `model` | `string?` | `'inherit'` / 别名 / 完整 ID；被 `getAgentModel` 解析 |
| `effort` | `EffortValue?` | 覆盖 AppState 的 effortValue |
| `permissionMode` | `PermissionMode?` | 子 Agent 的运行模式（见 3.7 的覆盖例外） |
| `maxTurns` | `number?` | 单次 agent 循环的 turn 上限 |
| `background` | `boolean?` | 定义层强制异步（仍受 `isInProcessTeammate` 限制） |
| `memory` | `'user' \| 'project' \| 'local'?` | 持久记忆作用域 |
| `isolation` | `'worktree' \| 'remote'?` | 定义层默认隔离 |
| `omitClaudeMd` | `boolean?` | 从 userContext 去掉 CLAUDE.md 层级（Explore/Plan 用） |
| `requiredMcpServers` | `string[]?` | 必须可用的 MCP server 名模式 |
| `criticalSystemReminder_EXPERIMENTAL` | `string?` | 每个用户轮次重注入的短提醒 |
| `initialPrompt` | `string?` | 拼在第一个用户轮次之前 |

三型判别靠 `source`：`BuiltInAgentDefinition`（`source:'built-in'`，`getSystemPrompt(params)` 可读 `toolUseContext.options`）、`CustomAgentDefinition`（`source: SettingSource`，`getSystemPrompt()` 无参、提示存在闭包里）、`PluginAgentDefinition`（`source:'plugin'`，多一个 `plugin` 字段）。判别函数是 `isBuiltInAgent` / `isCustomAgent` / `isPluginAgent`（[`loadAgentsDir.ts:170`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L170) 起）。

**文件格式**：markdown + YAML frontmatter，路径为 `<configHome>/agents/*.md`、`<managedPath>/.claude/agents/*.md`、以及从 cwd 向上直到 git root 的每一层 `.claude/agents/*.md`。必填 frontmatter 只有 `name` 与 `description`（`parseAgentFromMarkdown` 在缺失时返回 `null`；若连 `name` 都没有则静默跳过，视为同目录参考文档）。JSON 形式由 `parseAgentsFromJson` 处理，字段集是 `AgentJsonSchema`（`description`/`tools`/`disallowedTools`/`prompt`/`model`/`effort`/`permissionMode`/`mcpServers`/`hooks`/`maxTurns`/`skills`/`initialPrompt`/`memory`/`background`/`isolation`），只由 CLI/SDK 入口注入。

### 5.2 AgentToolInput / Output

输入（[`AgentTool.tsx:132`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L132)）：`description`、`prompt`、`subagent_type?`、`model?`、`run_in_background?`、`name?`、`team_name?`、`mode?: PermissionMode`、`isolation?: 'worktree' | 'remote'`、`cwd?`。其中 `PermissionMode` 是 `EXTERNAL_PERMISSION_MODES`（`acceptEdits`/`bypassPermissions`/`default`/`dontAsk`/`plan`）加 `TRANSCRIPT_CLASSIFIER` 下的 `auto`。

输出是 union（`:141`）：
- 同步：`{ status:'completed', prompt, ...agentToolResult }`，`agentToolResult`（[`agentToolUtils.ts:227`](../../../claude-code-main/src/tools/AgentTool/agentToolUtils.ts#L227)）含 `agentId`、`agentType?`、`content`（text 块数组）、`totalToolUseCount`、`totalDurationMs`、`totalTokens`、`usage`（含 cache_creation/cache_read/service_tier）。
- 异步：`{ status:'async_launched', agentId, description, prompt, outputFile, canReadOutputFile? }`。
- 另外两个内部形态刻意不进导出 schema（为了 dead code elimination）：`teammate_spawned`（`teammate_id`/`name`/`color`/`tmux_session_name`/`tmux_window_name`/`tmux_pane_id`/`team_name`/`is_splitpane`/`plan_mode_required`）与 `remote_launched`（`taskId`/`sessionUrl`/`outputFile`）。

### 5.3 任务状态类型

`TaskStateBase`（[`src/Task.ts:45`](../../../claude-code-main/src/Task.ts#L45)）提供 `id`/`type`/`status`/`description`/`toolUseId?`/`startTime`/`endTime?`/`totalPausedMs?`/`outputFile`/`outputOffset`/`notified`；`TaskStatus`（`:15`）只有五值 `pending|running|completed|failed|killed`。

| 类型 | `type` | 自有字段（相对 base 的增量） |
| --- | --- | --- |
| `LocalAgentTaskState` | `local_agent` | `agentId`、`prompt`、`selectedAgent?`、`agentType`、`model?`、`abortController?`、`error?`、`result?`、`progress?`、`retrieved`、`messages?`、`lastReportedToolCount`、`lastReportedTokenCount`、`isBackgrounded`、`pendingMessages`、`retain`、`diskLoaded`、`evictAfter?` |
| `RemoteAgentTaskState` | `remote_agent` | `remoteTaskType`（`remote-agent`/`ultraplan`/`ultrareview`/`autofix-pr`/`background-pr`）、`remoteTaskMetadata?`、`sessionId`、`command`、`title`、`todoList`、`log`、`isLongRunning?`、`pollStartedAt`、`isRemoteReview?`、`reviewProgress?`、`isUltraplan?`、`ultraplanPhase?` |
| `InProcessTeammateTaskState` | `in_process_teammate` | `identity`（见下）、`prompt`、`model?`、`selectedAgent?`、`abortController?`（杀整个 teammate）、`currentWorkAbortController?`（只杀当前轮）、`awaitingPlanApproval`、`permissionMode`、`error?`、`result?`、`progress?`、`messages?`、`inProgressToolUseIDs?`、`pendingUserMessages`、`spinnerVerb?`、`pastTenseVerb?`、`isIdle`、`shutdownRequested`、`onIdleCallbacks?`、`lastReportedToolCount`、`lastReportedTokenCount` |

`TeammateIdentity`（[`InProcessTeammateTask/types.ts:13`](../../../claude-code-main/src/tasks/InProcessTeammateTask/types.ts#L13)）：`agentId`（`name@team`）、`agentName`、`teamName`、`color?`、`planModeRequired`、`parentSessionId`。它与 `TeammateContext`（[`teammateContext.ts:22`](../../../claude-code-main/src/utils/teammateContext.ts#L22)，多一个 `isInProcess: true` 与 `abortController`）形状对齐但用途不同：前者是 AppState 里的纯数据，后者是 AsyncLocalStorage 的运行时对象。

`LocalMainSessionTask`（[`tasks/LocalMainSessionTask.ts:307`](../../../claude-code-main/src/tasks/LocalMainSessionTask.ts#L307) `isMainSessionTask`）是 `LocalAgentTaskState` 的一个变体，`agentType === 'main-session'`；`isPanelAgentTask`（[`LocalAgentTask.tsx:159`](../../../claude-code-main/src/tasks/LocalAgentTask/LocalAgentTask.tsx#L159)）正是用「`local_agent` 且 `agentType !== 'main-session'`」来区分面板任务与主会话任务。

### 5.4 消息形态

- **teammate → teammate**：`writeToMailbox` 写 `{from, text, timestamp, read:false, color?, summary?}` 到 JSON 数组；读出后由 `formatAsTeammateMessage`（[`inProcessRunner.ts:457`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L457)）包成 `<teammate-message teammate_id="..." color="..." summary="...">...</teammate-message>`。
- **权限请求**：`createPermissionRequestMessage`（[`teammateMailbox.ts:488`](../../../claude-code-main/src/utils/teammateMailbox.ts#L488)）产出结构化 XML 文本（含 `request_id`/`agent_id`/`tool_name`/`tool_use_id`/`description`/`input`/`permission_suggestions`），走同一个 mailbox。
- **后台完成通知**：`<task-notification>` 含 `task_id`、`output_file`、`status`、`summary`、可选 `<result>`、`<usage>`（total_tokens/tool_uses/duration_ms）、可选 worktree 段。
- **fork 指令**：`<fork-boilerplate>` 包裹的十条规则 + 固定输出标签（`Scope:` / `Result:` / `Key files:` / `Files changed:` / `Issues:`），末尾接 `FORK_DIRECTIVE_PREFIX + directive`。
- **transcript**：每个 agent 一个 `<projectDir>/<sessionId>/subagents/[subdir]/agent-<agentId>.jsonl`，旁边 `.meta.json` 存 `{agentType, worktreePath?, description?}`；`recordSidechainTranscript` 增量追加，resume 走 `getAgentTranscript`（`:4190`）重放。

---

## 6. 与其他流程的衔接

### 6.1 四种形态对比

| 维度 | 普通子 Agent | fork 子 Agent | 团队成员（in-process） | 远程 Agent |
| --- | --- | --- | --- | --- |
| 进程 | 父进程内 | 父进程内 | 父进程内（另有一种 tmux/iTerm2 形态是独立进程） | 远端 CCR 环境 |
| 上下文来源 | 零上下文，只有 `prompt` 一条 user 消息 | 父的 assistant 消息全文 + 占位 tool_result + 指令 | 自己累积的 `allMessages`（首轮是 `<teammate-message>` 包裹的 prompt） | 只有 `prompt`（`teleportToRemote({initialMessage})`） |
| 系统提示 | 该 agent 定义自己的提示 + env | 父已渲染的字节（cache 一致） | 主提示 + teammate addendum + 可选 agent 定义提示 | 远端会话自己的提示 |
| 权限归属 | 自己的 `agentGetAppState`；异步时 `shouldAvoidPermissionPrompts` | `bubble`，提示冒泡到父终端 | 自己的 `permissionMode`（可由 leader 逐轮改写）；审批由 leader 的 ToolUseConfirm 队列代批 | 远端环境自己的权限模型（本树无代码） |
| 通信方式 | 无（只回一个结果） | 无 | 文件 mailbox（`~/.claude/teams/<team>/inboxes/*.json`，proper-lockfile）+ 共享任务板 + `pendingUserMessages` 内存队列 | 远端 session 事件轮询 |
| 结果回传 | `finalizeAgentTool` → 工具结果（同步）或 `<task-notification>`（异步） | 同普通子 Agent | **不自动回传**，必须显式 `SendMessage`；idle 时广播 idle notification | `registerRemoteAgentTask` 建任务 + `sessionUrl`，完成时通知 |
| 任务类型 | `local_agent` | `local_agent` | `in_process_teammate` | `remote_agent` |
| 生命周期终点 | 一轮跑完即结束 | 一轮跑完即结束 | 空闲不结束，等消息或 shutdown；`killInProcessTeammate` 才终态 | 远端会话结束或任务被 stop |
| 递归能力 | 外部构建无（工具池无 Agent） | 有 Agent 工具但 `call()` 拒绝 fork | 可开同步普通子 Agent，禁止 teammate 与后台 agent | 不在本树 |

### 6.2 handoff

- `H-LOOP-TO-TOOLS`（← FLOW-03）：[`runTools @ src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) → [`tool.call @ src/services/tools/toolExecution.ts:1207`](../../../claude-code-main/src/services/tools/toolExecution.ts#L1207)。工具编排把 `Agent` 当成普通工具调用；`AgentTool` 的 `isReadOnly()` 恒返回 `true`（[`AgentTool.tsx:1264`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L1264)，注释：权限检查下放给子 Agent 实际使用的工具）、`isConcurrencySafe()` 恒 `true`（`:1273`），所以并行发多个 `Agent` 调用是编排层允许的。
- `H-LOOP-TO-AGENT`（← FLOW-03）：[`runTools @ src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) → [`runAgent @ src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248)。纯路径型交接（中间还隔着 `AgentTool.call`），用于说明「子 Agent 生命周期从哪个符号开始」。
- `H-AGENT-TO-LOOP`（→ FLOW-03）：[`query @ src/tools/AgentTool/runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748) → [`query @ src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)。子 Agent 复用同一个 `query()`，因此压缩阶梯、工具编排、权限接入点全部继承；差异只在传参。
- `H-PERM-TO-AGENT`（← FLOW-04）：[`handleSwarmWorkerPermission @ src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:40`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L40) → [`registerPermissionCallback @ src/hooks/useSwarmPermissionPoller.ts:82`](../../../claude-code-main/src/hooks/useSwarmPermissionPoller.ts#L82)。FLOW-04 负责三段回退的调度，本流程负责「跨进程 worker 的请求如何序列化、谁来回填 callback」。
- `H-PERM-TO-TOOL`（← FLOW-04）：[`buildAllow @ src/hooks/toolPermission/PermissionContext.ts:264`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L264) → [`permissionDecision.behavior !== 'allow' @ src/services/tools/toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995)。审批通过后如何变成工具调用与最终结果，是工具执行侧的事；本流程只提供 `ctx.handleUserAllow` 的调用形态。
- `H-EXT-TO-AGENTS`（← FLOW-10）：[`loadPluginAgents @ src/utils/plugins/loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) → [`pluginAgents @ src/tools/AgentTool/loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355)。FLOW-10 保证 `loadPluginAgents()` 是 memoize 的无参函数、返回 `PluginAgentDefinition[]`；本流程只负责把它与内置、markdown 定义合并并按 source 优先级覆盖。消费侧契约：插件 agent 的 `agentType` 必须是 `pluginName:agentName` 形式，否则 `resolveSkillName`（[`runAgent.ts:945`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L945)）的插件前缀回退匹配失效。

### 6.3 与任务观测的区别（重要）

契约里把 `useTaskListWatcher` 列为「主 UI 观察任务状态」的通道，实测不是。两者是两套不同的东西：

| | `AppState.tasks` | 任务列表（`src/utils/tasks.ts`） |
| --- | --- | --- |
| 载体 | 内存里的 `Record<taskId, TaskState>` | 磁盘目录（`listTasks`/`claimTask`/`updateTask`） |
| 消费者 | `BackgroundTaskStatus`、`taskStatusUtils`、`isBackgroundTask`、`isPanelAgentTask` | `tryClaimNextTask`（in-process teammate 领活）、`useTaskListWatcher`（REPL 把未认领任务变成一次 prompt 提交） |
| 语义 | 「这个 agent 现在跑到哪了」 | 「还有哪些活没人做」 |
| gate | 无 | `useTaskListWatcher` 的调用点在 [`REPL.tsx:4070`](../../../claude-code-main/src/screens/REPL.tsx#L4070)，包在 `if ("external" === 'ant')` 里，本快照为死代码 |

真正的「UI 观察任务」是三件事：`AppState.tasks` 的写回（`updateTaskState`/`registerTask`）、`isBackgroundTask`（[`src/tasks/types.ts:37`](../../../claude-code-main/src/tasks/types.ts#L37)）的过滤、以及各 Task 组件对 `status` 的渲染。in-process teammate 另有一条 `onIdleCallbacks` 通知链，用于让 leader 免轮询地等空闲。

---

## 7. open_questions

1. **演化史**：本树无 git，`subagent_type` 在注释里被提到「removed in 906da6c723」，但该 commit 不可查；fork 与 swarm 的先后关系无法确定。
2. **build target 字面量**：`"external" === 'ant'` 在本快照恒 false，所有 ant 专属分支（remote isolation、coordinator 的 `getCoordinatorAgents()`、Explore 的 `model: 'inherit'`、isolation 的 `'remote'` 枚举、`Agent` 工具放行）都是不可达或不可验证的。它们的真实行为需要 ant 构建才能确认。
3. **嵌套深度**：全树没有深度计数器参与判定；`queryTracking.depth` 只递增并写入遥测。所以嵌套能力完全取决于工具池，而工具池取决于 `USER_TYPE`。若存在其它拦截点（例如远端策略或 hook），本树无法证明。
4. **`src/coordinator/workerAgent.ts` 缺失**：[`builtInAgents.ts:39`](../../../claude-code-main/src/tools/AgentTool/builtInAgents.ts#L39) 用 `require('../../coordinator/workerAgent.js')` 做**值引用**。按契约，coordinator 模式下 `getCoordinatorAgents()` 返回什么、worker 的工具集与系统提示如何构造，全部不得推测，进 open_questions。
5. **`src/types/message.ts` 缺失（182 文件引用）**：`AssistantMessage`/`Message`/`NormalizedUserMessage` 的完整字段不可知。本文关于 fork 前缀「保留 thinking 与全部 tool_use」的结论只基于 `buildForkedMessages` 里对 `message.content` 的过滤与展开，以及 `BetaToolUseBlock` 的 `type` 判别。
6. **`useTaskListWatcher` 的契约错位**：见 6.3。是否需要修正契约由总控决定；本文按实测写。
7. **`availableTools` 语义不一致**：`AgentTool` 传按 `'acceptEdits'` 重建的池，`inProcessRunner` 传父的原池（[`inProcessRunner.ts:1200`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L1200)）。注释只解释了 `AgentTool` 侧的理由，teammate 侧是否有意继承父池无说明。
8. **`TEAMMATE_MESSAGES_UI_CAP` 的量化依据**：注释引用 BQ 分析（whale session 9a990de8、36.8GB、292 agents/2min），本树不可复核，只能确认常量与截断函数存在。
9. **`requiredMcpServers` 的来源**：类型与判定（[`loadAgentsDir.ts:233`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L233)）都有，但 `parseAgentFromMarkdown` 与 `AgentJsonSchema` 都没有解析该字段的代码路径（grep 只命中类型定义与判定两处）。可能是另一条注入链（如 `main.tsx` 的 flagSettings）在填，本树未见。
10. **GrowthBook gate 的线上取值**：`tengu_amber_flint`（swarm killswitch）、`tengu_amber_stoat`（Explore/Plan）、`tengu_hive_evidence`（verification agent）、`tengu_slim_subagent_claudemd`、`tengu_auto_background_agents` 等只读到调用点与默认值，读不到远端配置。
11. **tmux/iTerm2 后端**：[`spawnUtils.ts:135`](../../../claude-code-main/src/utils/swarm/spawnUtils.ts#L135) `buildInheritedEnvVars` 只拼 `CLAUDECODE=1`、`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` 与一张代理/证书白名单；pane 布局、`getSwarmSocketName()`（含 pid）的 socket 生命周期、[`reconnection.ts:23`](../../../claude-code-main/src/utils/swarm/reconnection.ts#L23) 的 `computeInitialTeamContext` 恢复路径，都依赖外部进程行为，本树无法验证运行时效果。
12. **`TaskStopTool` / `TeamDeleteTool` / `TaskOutputTool` 的完整分派**：`stopTask` 按 `task.type` 走 `getTaskByType(...).kill`，本文只验证了 `LocalAgentTask`（`killAsyncAgent`）与 `InProcessTeammateTask`（`killInProcessTeammate`）两条，`RemoteAgentTask` 与 `LocalMainSessionTask` 的 kill 未逐一展开。
13. **fork 的 `<task-notification>` 统一交互模型**：注释说 fork gate 打开后「所有 spawn 强制异步」，以统一成 `<task-notification>` 交互；但 `forceAsync` 同时也让 coordinator/assistant/proactive 三条强制异步路径重叠。多 gate 同时打开时的优先级与用户可见差异，本树只有布尔或运算，无说明。
