---
doc_id: FLOW-03
title: Agent 主循环与会话持久化
owner: flow-loop
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/query.ts 的 query/queryLoop 双层生成器、while(true) 迭代体、7 处 continue、12 处 return、7 处 state=next 续跑"
  - "src/QueryEngine.ts 的 QueryEngine 类、submitMessage、ask 包装与 SDK 结果归一化"
  - "src/services/tools/toolOrchestration.ts 的 runTools 分区并发、StreamingToolExecutor 的流式执行器"
  - "src/services/tools/toolExecution.ts 的 runToolUse 与权限决策接入点"
  - "src/utils/sessionStorage.ts 的 recordTranscript/recordSidechainTranscript/写队列/flush"
  - "src/services/compact/ 的压缩阶梯：toolResultBudget、microCompact、sessionMemoryCompact、autoCompact、compactConversation、postCompactCleanup"
  - "src/context.ts 与 src/utils/queryContext.ts 的系统/用户上下文装载"
  - "src/utils/messages.ts 的 normalizeMessagesForAPI 与消息构造器"
scope_out:
  - "单次 HTTP 的重试、退避、流式 fallback 与计费（FLOW-12）"
  - "具体工具内部实现（Bash/Read/Edit/Agent 等，FLOW-05/06/07）"
  - "权限判定算法与规则匹配（FLOW-04）"
  - "REPL 的 React 渲染与 Ink 组件（FLOW-11）"
entry_anchor: "query @ src/query.ts:219"
exit_anchor: "recordTranscript @ src/utils/sessionStorage.ts:1408"
handoff:
  - peer: FLOW-12
    direction: out
    anchor_id: "H-LOOP-TO-API"
    from: "deps.callModel @ src/query.ts:659"
    to:   "queryModelWithStreaming @ src/services/api/claude.ts:752"
  - peer: FLOW-12
    direction: in
    anchor_id: "H-API-TO-LOOP"
    from: "queryModelWithStreaming @ src/services/api/claude.ts:752"
    to:   "deps.callModel @ src/query.ts:659"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-LOOP-TO-PERMISSION"
    from: "resolveHookPermissionDecision @ src/services/tools/toolExecution.ts:921"
    to:   "resolveHookPermissionDecision @ src/services/tools/toolHooks.ts:332"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-LOOP-TO-TOOLS"
    from: "runTools @ src/query.ts:1382"
    to:   "runTools @ src/services/tools/toolOrchestration.ts:19"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-LOOP-TO-FILE"
    from: "runToolUse @ src/services/tools/toolExecution.ts:337"
    to:   "FileReadTool @ src/tools/FileReadTool/FileReadTool.ts:337"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-LOOP-TO-AGENT"
    from: "runTools @ src/services/tools/toolOrchestration.ts:19"
    to:   "runAgent @ src/tools/AgentTool/runAgent.ts:248"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-AGENT-TO-LOOP"
    from: "query @ src/tools/AgentTool/runAgent.ts:748"
    to:   "query @ src/query.ts:219"
  - peer: FLOW-03
    direction: self
    anchor_id: "H-LOOP-TO-SESSION"
    from: "query @ src/query.ts:219"
    to:   "recordTranscript @ src/utils/sessionStorage.ts:1408"
  - peer: FLOW-03
    direction: self
    anchor_id: "H-LOOP-TO-COMPACT"
    from: "deps.autocompact @ src/query.ts:454"
    to:   "autoCompactIfNeeded @ src/services/compact/autoCompact.ts:241"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-LOOP-TO-FRONTEND"
    from: "query @ src/query.ts:219"
    to:   "handleMessageFromStream @ src/utils/messages.ts:2930"
  - peer: FLOW-09
    direction: in
    anchor_id: "H-UI-TO-LOOP"
    from: "onQueryEvent @ src/screens/REPL.tsx:2584"
    to:   "query @ src/query.ts:219"
unverifiable:
  - "依赖版本（无 package.json，无法确认 zod/lodash-es/@anthropic-ai/sdk 的具体版本）"
  - "演化史与提交意图（无 git，无 git log/blame）"
  - "类型形态的权威定义：src/types/message.ts 在本树缺失，而 180 个文件 import 它，Message/AssistantMessage/UserMessage 只能从头部的 type-only import 列表与使用点反推"
  - "src/constants/querySource.ts 缺失（21 个文件 import），QuerySource 的字面量集合无法枚举，只能从使用点看到 repl_main_thread / sdk / compact / session_memory / marble_origami / agent:* / task-notification 这些字符串"
  - "src/query/transitions.ts 缺失，Terminal 与 Continue 的字段只能从 query.ts 里的 12 处 return 与 7 处 transition 反推，无法确认是否有遗漏的 reason 值"
  - "feature('XXX') 在外部构建中的实际取值：REACTIVE_COMPACT / CONTEXT_COLLAPSE / CACHED_MICROCOMPACT / HISTORY_SNIP / TOKEN_BUDGET / BG_SESSIONS / PROMPT_CACHE_BREAK_DETECTION 的分支都不等于默认路径"
  - "reactiveCompact.ts、contextCollapse/、snipCompact.ts、snipProjection.ts、cachedMicrocompact.ts 在本树缺失，这些分支的行为只能从 query.ts 的调用点与注释推断"
  - "statsig gate tengu_streaming_tool_execution2 的线上默认值（本树只有 gate 名，没有开关历史）"
open_questions:
  - "Terminal 的 reason 集合在契约上是否还有本树未出现的值？transitions.ts 缺失，只能确认 12 个实际 return 值"
  - "maxOutputTokensRecoveryCount 重置为 0 的时机不一致：next_turn 与 stop_hook_blocking 都重置，token_budget_continuation 也重置，但 stop_hook_blocking 保留 hasAttemptedReactiveCompact 而 next_turn 清零。这是有意区分还是历史遗留？"
  - "StreamingToolExecutor 与 runTools 两条路径的语义并不完全等价：流式路径下 getCompletedResults 会按接收顺序而非完成顺序 yield，而 runTools 的分区并发只保证批内顺序。同一批工具在两条路径下 tool_result 的顺序是否可能不同？注释只说 results 是 buffered 并按收到的顺序发出"
  - "QueryEngine 注释说 REPL 会在 future phase 切到 QueryEngine，但 REPL 现在走自己的 onQuery + useLogMessages。两条持久化路径（QueryEngine 的 messages 数组 vs useLogMessages 的增量切片）对未来合并是否兼容？"
  - "toolResultBudget 的 contentReplacementState 只在 querySource 以 agent: 或 repl_main_thread 开头时持久化（src/query.ts:373-377）。sdk 路径的替换记录不落盘，resume 后是否会让 prompt cache 的字节前缀发生变化？"
  - "sessionMemoryCompact 的 lastSummarizedMessageId 在压缩后会被清空（autoCompact.ts:295 附近），resume 场景下 lastSummarizedIndex 被设为 messages.length - 1，等于本轮不保留任何消息。这个降级是否有兜底？"
  - "CONTEXT_COLLAPSE 与 REACTIVE_COMPACT 同时关闭时，413 只能靠 blocking limit 预检拦截；预检被 collapseOwnsIt 或 reactiveCompact 抑制的那个组合（两者都开但都失效）是否存在无恢复路径的窗口？"
  - "recordTranscript 用 messageSet 做去重，依赖 getSessionMessages(sessionId) 的全量读。长会话（MAX_TRANSCRIPT_READ_BYTES = 50MB）下这个集合的读取成本与去重正确性如何权衡？"
  - "querySource 的字面量集合无法枚举（src/constants/querySource.ts 缺失，21 个文件 import）。shouldAutoCompact 对 marble_origami 的豁免、microCompact 对 repl_main_thread:outputStyle:* 的 startsWith 匹配，说明该类型仍在演化；是否还有第三处按字符串前缀判断的地方被漏掉？"
  - "isSessionPersistenceDisabled 为真时 submitMessage 完全不写 transcript，但 recordContentReplacement 走 getProject() 且不检查该开关。两者语义是否需要对齐？"
---

# Agent 主循环与会话持久化

## 1. 一句话总览

`query()` 是一个**无状态的 async 生成器**：它把「messages + systemPrompt + 上下文 + canUseTool」喂给模型，只要流里出现过 `tool_use` 就把工具结果归一化成 `user` 消息追加到 `messages` 尾部再转一圈，直到某轮流里没有 `tool_use`（或触发 12 个终止分支之一）为止；历史本身不在 `query()` 里，而由调用方（`QueryEngine` 的 `mutableMessages`、REPL 的 `messages` 状态）持有，并被 `recordTranscript` 增量追加到 `<config home>/projects/<project>/<sessionId>.jsonl`；上下文压力由「toolResultBudget → microCompact → sessionMemory/compact → (可选) context collapse」这条阶梯在**每次迭代开头**处理，而不是在结束时。

必答问题的落点：Q1 在 §3.1/§3.4，Q2 在 §3.7，Q3 在 §3.6，Q4 在 §3.5，Q5 在 §3.9，Q6 在 §3.3/§3.8，Q7 在 §3.10，Q8 在 §3.2。

## 2. 时序图

### 2.1 一轮 prompt 的调用时序（主线程 / SDK 共用）

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant HPS as handlePromptSubmit
    participant PUI as processUserInput
    participant RE as QueryEngine.submitMessage
    participant Q as queryLoop
    participant API as queryModelWithStreaming
    participant STE as StreamingToolExecutor
    participant RT as runTools
    participant RTU as runToolUse
    participant NORM as normalizeMessagesForAPI
    participant SS as recordTranscript
    participant SH as handleStopHooks

    U->>HPS: "修一下这个 bug"
    HPS->>PUI: 展开 slash command / @file / 附件
    PUI-->>RE: messagesFromUserInput + shouldQuery
    RE->>SS: recordTranscript(messages)  [await，保证可 resume]
    RE->>Q: query({messages, systemPrompt, userContext, systemContext, canUseTool})
    loop while (true)
        Q->>Q: getMessagesAfterCompactBoundary
        Q->>Q: applyToolResultBudget
        Q->>Q: microcompactMessages
        Q->>Q: autoCompactIfNeeded  [可能返回 compactionResult]
        Q->>Q: calculateTokenWarningState  [isAtBlockingLimit 则 return]
        Q->>API: deps.callModel(prependUserContext(messagesForQuery))
        API-->>Q: yield assistant / stream_event
        Q-->>RE: yield message  (RE 侧 void/await recordTranscript)
        alt 流里出现 tool_use
            Q->>STE: addTool(block, message)    [gate 开]
            STE->>RTU: executeTool
            RTU->>RTU: resolveHookPermissionDecision → tool.call
            RTU-->>STE: UserMessage(tool_result)
            STE-->>Q: getCompletedResults / getRemainingResults
            Q->>NORM: normalizeMessagesForAPI([update.message])
            Q->>Q: toolResults.push(...)
            Q->>Q: getAttachmentMessages  [注入附件]
            Q->>Q: state = next_turn  → continue
        else 流里没有 tool_use
            Q->>SH: handleStopHooks
            SH-->>Q: {blockingErrors, preventContinuation}
            Q-->>RE: return {reason: 'completed'}
        end
    end
```

### 2.2 状态机（终止判定是这张图的核心）

```mermaid
stateDiagram-v2
    [*] --> Preflight
    Preflight --> Blocked: isAtBlockingLimit
    Preflight --> Streaming: 通过
    Streaming --> ApiError: callModel 抛异常
    Streaming --> AbortedStreaming: abortController.aborted
    Streaming --> Gate: 流结束
    Gate --> ToolPhase: needsFollowUp == true
    Gate --> Recover: needsFollowUp == false
    Recover --> CollapseDrain: isWithheld413 且未 drain 过
    Recover --> ReactiveCompact: 413 / media 超限
    Recover --> MaxTokens: max_output_tokens
    Recover --> StopHooks: 正常 assistant 回复
    CollapseDrain --> Preflight: transition=collapse_drain_retry
    ReactiveCompact --> Preflight: transition=reactive_compact_retry
    MaxTokens --> Preflight: transition=max_output_tokens_escalate / _recovery
    StopHooks --> Preflight: transition=stop_hook_blocking
    StopHooks --> Budget: 无 blockingErrors
    Budget --> Preflight: transition=token_budget_continuation
    Budget --> Completed: 预算不续跑
    ToolPhase --> ToolAborted: abortController.aborted
    ToolPhase --> HookStopped: hook_stopped_continuation
    ToolPhase --> MaxTurns: nextTurnCount > maxTurns
    ToolPhase --> Preflight: transition=next_turn
    Blocked --> [*]: reason=blocking_limit
    ApiError --> [*]: reason=model_error / image_error
    AbortedStreaming --> [*]: reason=aborted_streaming
    ToolAborted --> [*]: reason=aborted_tools
    HookStopped --> [*]: reason=hook_stopped
    MaxTurns --> [*]: reason=max_turns
    Completed --> [*]: reason=completed / stop_hook_prevented / prompt_too_long
```

### 2.3 每次迭代的压缩阶梯（顺序不可换）

```mermaid
flowchart LR
    A["getMessagesAfterCompactBoundary<br/>src/query.ts:365"] --> B["applyToolResultBudget<br/>src/query.ts:379"]
    B --> C{"feature HISTORY_SNIP"}
    C -->|on| D["snipCompactIfNeeded"]
    C -->|off| E["deps.microcompact<br/>src/query.ts:414"]
    D --> E
    E --> F{"feature CONTEXT_COLLAPSE"}
    F -->|on| G["applyCollapsesIfNeeded"]
    F -->|off| H["deps.autocompact<br/>src/query.ts:454"]
    G --> H
    H --> I{"compactionResult?"}
    I -->|有| J["buildPostCompactMessages<br/>src/query.ts:528"]
    I -->|无| K["calculateTokenWarningState<br/>src/query.ts:637"]
    J --> K
    K --> L{"isAtBlockingLimit"}
    L -->|是| M["return blocking_limit<br/>src/query.ts:646"]
    L -->|否| N["deps.callModel<br/>src/query.ts:659"]
```

## 3. 分阶段正文

### 3.1 入口层：一句话变成 `query()` 的六个参数

**做什么**

用户敲的那句文本先经过 `handlePromptSubmit`（[`src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120)）→ `processUserInput`（[`src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)）。后者负责 slash command 展开、`@file` 展开、粘贴内容替换、skill 触发，最后返回 `{ messages, shouldQuery, allowedTools, model, resultText }`。只有 `shouldQuery` 为真才进入模型循环（纯本地命令如 `/help` 直接返回 `messagesFromUserInput`，QueryEngine 在 [`src/QueryEngine.ts:609`](../../../claude-code-main/src/QueryEngine.ts#L609) 单独写一次 transcript 然后 yield `result`）。

进入 `query()` 的参数是 `QueryParams`（[`src/query.ts:181`](../../../claude-code-main/src/query.ts#L181)）：`messages`、`systemPrompt`、`userContext`、`systemContext`、`canUseTool`、`toolUseContext`，加上可选的 `fallbackModel`、`querySource`、`maxTurns`、`taskBudget`、`maxOutputTokensOverride`、`deps`。

`query()` 自己在 [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219) 只做两件事：`const terminal = yield* queryLoop(params, consumedCommandUuids)`，然后在**正常返回路径**上把这一轮真正消费掉的排队命令标成 `completed`（throw 或 `.return()` 都不会走到，注释称这是刻意保留「started 无 completed」的不对称信号）。真正的循环体在 `queryLoop`（[`src/query.ts:241`](../../../claude-code-main/src/query.ts#L241)）。

**关键锚点**

- 入口生成器：[`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)；循环体：[`src/query.ts:241`](../../../claude-code-main/src/query.ts#L241)；`while (true)`：[`src/query.ts:307`](../../../claude-code-main/src/query.ts#L307)。
- `State` 类型定义：[`src/query.ts:204`](../../../claude-code-main/src/query.ts#L204)，10 个可变字段（`messages`、`toolUseContext`、`autoCompactTracking`、`maxOutputTokensRecoveryCount`、`hasAttemptedReactiveCompact`、`maxOutputTokensOverride`、`pendingToolUseSummary`、`stopHookActive`、`turnCount`、`transition`）。
- 每个 `continue` 站点写整个 `state = { ... }` 而不是逐字段赋值，注释明确说是为了避免 9 次分散赋值。
- `config = buildQueryConfig()` 在 [`src/query.ts:295`](../../../claude-code-main/src/query.ts#L295) 只快照一次（[`src/query/config.ts:29`](../../../claude-code-main/src/query/config.ts#L29)），只含 runtime gate（statsig/env），**刻意排除** `feature()` —— 因为 `feature()` 是 tree-shaking 边界，必须留在被守卫的代码块里内联。

**为什么这么设计**

`async function*` 是这三件事同时成立的最小代价方案：(a) UI 要边生成边渲染，必须能逐条消费；(b) 调用方要能随时掐断（`.return()` 会关闭生成器，`using` 的 dispose 与 `finally` 都会跑）；(c) 循环内部的 `yield` 需要把「流事件」和「真正的消息」放在同一个管道里，调用方按 `type` 分派，而不是维护两套回调。

`query()` 与 `queryLoop()` 拆成两层，是为了让「命令生命周期记账」只发生一次并且只在成功路径上：单层生成器里没法区分「yield* 内部正常返回」和「外层被 return」。

**常见误解**

- 误以为 `query()` 会保存对话历史。它不保存：`state.messages` 是每一轮的局部快照，函数返回即消失；历史在调用方的数组里（`QueryEngine.mutableMessages` 或 REPL 的 `messages`）。
- 误以为 `querySource` 只是日志字段。它实际参与分支：`shouldAutoCompact` 对 `session_memory`/`compact` 直接返回 false（[`src/services/compact/autoCompact.ts:172`](../../../claude-code-main/src/services/compact/autoCompact.ts#L172)），`persistReplacements` 看它是否以 `agent:`/`repl_main_thread` 开头，`isMainThread` 看它是否 `repl_main_thread`/`sdk`。
- 误以为 `querySource === 'repl_main_thread'` 是稳定值。`getQuerySourceForREPL`（[`src/utils/promptCategory.ts:36`](../../../claude-code-main/src/utils/promptCategory.ts#L36)）在非默认 output style 下返回 `repl_main_thread:outputStyle:<style>`，所以全树都用 `startsWith` 判断。

### 3.2 上下文装载：`systemContext` 与 `userContext` 是两套东西

**做什么**

三个东西在 `query()` 之外就算好了：

1. `systemPrompt`（`string[]`）：由 `getSystemPrompt`（[`src/constants/prompts.ts:444`](../../../claude-code-main/src/constants/prompts.ts#L444)）产出，REPL 侧再经 `buildEffectiveSystemPrompt`（[`src/utils/systemPrompt.ts:41`](../../../claude-code-main/src/utils/systemPrompt.ts#L41)）叠加 agent 定义/自定义/追加提示。其中 `<env>` 段带 `Working directory`、`Is directory a git repo`、`Platform`、shell、`OS Version`（[`src/constants/prompts.ts:642`](../../../claude-code-main/src/constants/prompts.ts#L642)）。
2. `systemContext`（`{[k:string]:string}`）：`getSystemContext`（[`src/context.ts:116`](../../../claude-code-main/src/context.ts#L116)），**只有** `gitStatus` 与（`feature('BREAK_CACHE_COMMAND')` 下的）`cacheBreaker`。`gitStatus` 来自 `getGitStatus`（[`src/context.ts:36`](../../../claude-code-main/src/context.ts#L36)）：当前分支、主分支、`Git user`、`git status --short`（超过 2000 字符截断并提示改用 BashTool）、最近 5 条 `git log --oneline`；`CLAUDE_CODE_REMOTE` 为真或 git 指令被关闭时返回 null。
3. `userContext`：`getUserContext`（[`src/context.ts:155`](../../../claude-code-main/src/context.ts#L155)），只有 `claudeMd`（`getClaudeMds(getMemoryFiles())`，见 [`src/utils/claudemd.ts:790`](../../../claude-code-main/src/utils/claudemd.ts#L790) / `:1153`）与 `currentDate`。

两者注入位置完全不同：`systemContext` 用 `appendSystemContext`（[`src/utils/api.ts:437`](../../../claude-code-main/src/utils/api.ts#L437)）拼成 `key: value` 追加到 system prompt 文本末尾；`userContext` 用 `prependUserContext`（[`src/utils/api.ts:449`](../../../claude-code-main/src/utils/api.ts#L449)）包成一条 `isMeta` 的 `<system-reminder>` user 消息，插在 `messages` 最前面，**每次请求现拼**（[`src/query.ts:660`](../../../claude-code-main/src/query.ts#L660)）。

两者都是 `memoize`：整个会话只计算一次（注释：cached for the duration of the conversation）。`setSystemPromptInjection` 会主动 `cache.clear()`。

**关键锚点**

- `getSystemContext` / `getUserContext` / `getGitStatus`：[`src/context.ts:116`](../../../claude-code-main/src/context.ts#L116) / `:155` / `:36`。
- 组装入口（SDK 路径）：`fetchSystemPromptParts`，[`src/utils/queryContext.ts:44`](../../../claude-code-main/src/utils/queryContext.ts#L44)。
- `appendSystemContext` / `prependUserContext`：[`src/utils/api.ts:437`](../../../claude-code-main/src/utils/api.ts#L437) / `:449`。
- 注意 `src/utils/context.ts` 是**另一个文件**，只放模型窗口与 max output tokens 常量（`getContextWindowForModel` 在 [`src/utils/context.ts:51`](../../../claude-code-main/src/utils/context.ts#L51)，`ESCALATED_MAX_TOKENS` 在 `:25`）。

**为什么这么设计**

`gitStatus` 是「会话开始时的时间快照」，会被写进 system prompt 并参与 prompt cache 前缀，所以它必须 memoize 且不能每轮刷新（否则每轮都 cache miss）。`claudeMd` 放 `userContext` 而不是 system prompt，是因为它可以很长且需要随 `/memory` 之类操作更新；放在 `<system-reminder>` 里、且带上「这段上下文可能不相关」的免责句，是让模型把它当参考而不是当指令。

**常见误解**

- 误以为 cwd / 日期 / CLAUDE.md 都在 `getSystemContext` 里。cwd 在 system prompt 的 `<env>`；日期与 CLAUDE.md 在 `getUserContext`。
- 误以为 `userContext` 会出现在 transcript 里。它每次请求现拼，`recordTranscript` 记录的是调用方数组，不含这条 meta 消息。
- 误以为 `gitStatus` 会实时更新。它在会话开始就固定，[`src/context.ts:97`](../../../claude-code-main/src/context.ts#L97) 的返回文本里自己写了「this status is a snapshot in time」。

### 3.3 每轮开头的压缩阶梯：五个阶段，顺序不可换

**做什么**

`while (true)` 一进来先重建「这一轮真正发给模型的 messages」，顺序是：

1. `getMessagesAfterCompactBoundary(messages)`（[`src/query.ts:365`](../../../claude-code-main/src/query.ts#L365)，实现 [`src/utils/messages.ts:4643`](../../../claude-code-main/src/utils/messages.ts#L4643)）——找到最后一个 compact boundary 并从它开始切；`HISTORY_SNIP` 开启时再过一层 `projectSnippedView`。
2. `applyToolResultBudget`（[`src/query.ts:379`](../../../claude-code-main/src/query.ts#L379)，实现 [`src/utils/toolResultStorage.ts:924`](../../../claude-code-main/src/utils/toolResultStorage.ts#L924)）——按工具的 `maxResultSizeChars` 对超大 tool_result 做内容替换，并把替换记录写回 transcript（仅当 `querySource` 以 `agent:` 或 `repl_main_thread` 开头）。
3. `[feature HISTORY_SNIP]` `snipCompactIfNeeded`（[`src/query.ts:405`](../../../claude-code-main/src/query.ts#L405) 附近），产出 `snipTokensFreed`。
4. `deps.microcompact`（[`src/query.ts:414`](../../../claude-code-main/src/query.ts#L414)，实现 [`src/services/compact/microCompact.ts:253`](../../../claude-code-main/src/services/compact/microCompact.ts#L253)）。
5. `[feature CONTEXT_COLLAPSE]` `applyCollapsesIfNeeded`（[`src/query.ts:437`](../../../claude-code-main/src/query.ts#L437) 附近，模块本树缺失）。
6. `deps.autocompact`（[`src/query.ts:454`](../../../claude-code-main/src/query.ts#L454)，实现 [`src/services/compact/autoCompact.ts:241`](../../../claude-code-main/src/services/compact/autoCompact.ts#L241)）；有结果就 `buildPostCompactMessages`（[`src/query.ts:528`](../../../claude-code-main/src/query.ts#L528)，实现 [`src/services/compact/compact.ts:330`](../../../claude-code-main/src/services/compact/compact.ts#L330)）并逐条 `yield`。
7. `calculateTokenWarningState`（[`src/query.ts:637`](../../../claude-code-main/src/query.ts#L637)）→ `isAtBlockingLimit` 时直接 yield 一条 `PROMPT_TOO_LONG_ERROR_MESSAGE` 并 `return { reason: 'blocking_limit' }`（[`src/query.ts:646`](../../../claude-code-main/src/query.ts#L646)）。这个预检在 `compactionResult` 存在、`querySource` 是 `compact`/`session_memory`、reactive compact 可用、或 `collapseOwnsIt` 时**跳过**。

**关键锚点**

- 阈值常量：`AUTOCOMPACT_BUFFER_TOKENS = 13_000`（[`src/services/compact/autoCompact.ts:62`](../../../claude-code-main/src/services/compact/autoCompact.ts#L62)）、`MANUAL_COMPACT_BUFFER_TOKENS = 3_000`（`:65`）、`WARNING_THRESHOLD_BUFFER_TOKENS = 20_000`（`:63`）、`MAX_CONSECUTIVE_AUTOCOMPACT_FAILURES = 3`（`:70`）。
- 有效窗口：`getEffectiveContextWindowSize`（[`src/services/compact/autoCompact.ts:33`](../../../claude-code-main/src/services/compact/autoCompact.ts#L33)）= 模型 context window − min(max output tokens, 20_000)，可被 `CLAUDE_CODE_AUTO_COMPACT_WINDOW` 收紧。
- 阈值：`getAutoCompactThreshold`（`:72`）= 有效窗口 − 13_000，可被 `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` 取更小值。
- 状态判定：`calculateTokenWarningState`（`:93`）同时给 warning/error/autoCompact/blocking 四个布尔；blocking 上限 = 有效窗口 − 3_000，可被 `CLAUDE_CODE_BLOCKING_LIMIT_OVERRIDE` 覆盖。
- token 计数：`tokenCountWithEstimation`（[`src/utils/tokens.ts:226`](../../../claude-code-main/src/utils/tokens.ts#L226)）；另有 `finalContextTokensFromLastResponse`（`:79`）与 `doesMostRecentAssistantMessageExceed200k`（`:159`）。

**为什么这么设计**

顺序的每一条都有注释解释：budget 必须在 microcompact 之前，因为 cached MC 只按 `tool_use_id` 工作、从不看内容，两者才能干净组合；collapse 必须在 autocompact 之前，因为 collapse 若能把上下文降到阈值以下，autocompact 就 no-op，从而保住细粒度上下文而不是「一刀切成摘要」。blocking 预检的豁免条件都是为了「别在正要自救的时候把人拦住」——compact agent 自己就是来降 token 的，拦它等于死锁。

**常见误解**

- 误以为压缩发生在 turn 结束时。它发生在**下一轮开头**，因此第一轮永不压缩，且压缩的输入包含上一轮刚追加的 tool_result。
- 误以为 `microcompactMessages` 在外部构建里也会清 tool_result。本树的 cached MC 分支被 `feature('CACHED_MICROCOMPACT')` 守卫，legacy 路径已被删除（[`src/services/compact/microCompact.ts:293`](../../../claude-code-main/src/services/compact/microCompact.ts#L293) 注释原文：Legacy microcompact path removed），所以外部构建下它**原样返回**，上下文压力全交给 autocompact。
- 误以为 reaching blocking limit 一定报错。`isAutoCompactEnabled()` 为真时，阈值就是 autocompact 阈值，通常先被压缩掉，走不到 blocking。

### 3.4 API 调用与流式装配：`needsFollowUp` 是唯一的续跑信号

**做什么**

`while (attemptWithFallback)`（[`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654)）是**单次请求的 fallback 重试内层循环**（重试细节归 FLOW-12），里面 `for await (const message of deps.callModel({...}))`（[`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659)）。对每条流出消息：

1. 若此前发生过 streaming fallback，先给已收集的 assistant 消息逐个 yield `tombstone`（[`src/query.ts:717`](../../../claude-code-main/src/query.ts#L717)），清空 `assistantMessages`/`toolResults`/`toolUseBlocks`/`needsFollowUp`，并 `streamingToolExecutor.discard()` 后新建一个执行器。
2. 对 `tool_use` block 做 `backfillObservableInput` 的**克隆**回填（只在新增字段时才 yield 克隆，覆盖字段不 yield，避免破坏 prompt cache 字节一致性）。
3. 决定是否 `withheld`：prompt-too-long（collapse 或 reactiveCompact）、media 超限、`max_output_tokens` 都可以先扣住不 yield，等恢复逻辑判定；但**仍然 push 进 `assistantMessages`**，否则后面的恢复检查找不到它。
4. `yield yieldMessage`（未 withheld 时）。
5. 若是 assistant：`assistantMessages.push`；`filter(type === 'tool_use')`，只要非空就 `toolUseBlocks.push(...)` 且 **`needsFollowUp = true`**（[`src/query.ts:834`](../../../claude-code-main/src/query.ts#L834)）。这就是循环唯一的续跑信号——注释明确写 `stop_reason === 'tool_use'` 不可靠，不能用作判据。
6. 若流式执行器存在且未 abort：对每个 tool_use block `addTool`（[`src/query.ts:842`](../../../claude-code-main/src/query.ts#L842)）；随后非阻塞地 `getCompletedResults()`（[`src/query.ts:851`](../../../claude-code-main/src/query.ts#L851)），把已经完成的工具结果**在流中间**就 yield 出去。

**关键锚点**

- 内层重试循环：[`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654)；API 调用：[`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659)。
- `needsFollowUp` 定义与置真：[`src/query.ts:558`](../../../claude-code-main/src/query.ts#L558) / `:834`。
- 三个集合：`assistantMessages`（`:551`）、`toolResults`（`:552`）、`toolUseBlocks`（`:557`）——**每个迭代都重置**，所以它们只代表「这一轮」。
- withhold 判定与 tombstone：[`src/query.ts:717`](../../../claude-code-main/src/query.ts#L717)。

**为什么这么设计**

把「是否继续」压缩到一个布尔，而不是看 `stop_reason`，是因为实测 `stop_reason` 不总被正确设置；而「流里出现过 tool_use block」是模型行为的直接证据。三个集合每轮重置，是因为它们只用于「构造下一轮的增量」；跨轮的历史由 `state.messages` 承担。

withhold 机制是为了不把可恢复错误提前漏给 SDK 消费者：注释说 cowork/desktop 一看到带 `error` 字段的消息就会终止会话，而恢复循环还在跑、却已经没人听了。

**常见误解**

- 误以为一条 `assistant` 消息等于一次 API 响应。`claude.ts` 按 content block 逐条 yield，`[text, tool_use]` 会落成两条共享同一 `message.id` 的 `AssistantMessage`；这正是 `normalizeMessagesForAPI` 要按 `message.id` 合并、且 `handleOrphanedPermission` 要按 `tool_use_id` 而不是 `message.id` 去重的原因。
- 误以为 tombstone 只是 UI 指令。它同时用于从 transcript 移除（`removeTranscriptMessage`），因为 fallback 前的部分消息带无效 thinking 签名，重放会 400。

### 3.5 工具分派：`StreamingToolExecutor` 与 `runTools` 的唯一分岔

**做什么**

分岔点只有一个布尔：`const useStreamingToolExecution = config.gates.streamingToolExecution`（[`src/query.ts:561`](../../../claude-code-main/src/query.ts#L561)），值来自 statsig gate `tengu_streaming_tool_execution2`（[`src/query/config.ts:33`](../../../claude-code-main/src/query/config.ts#L33)，经 `checkStatsigFeatureGate_CACHED_MAY_BE_STALE` 读，见 [`src/services/analytics/growthbook.ts:804`](../../../claude-code-main/src/services/analytics/growthbook.ts#L804)）。

- **开**：`new StreamingToolExecutor(tools, canUseTool, toolUseContext)`（[`src/query.ts:563`](../../../claude-code-main/src/query.ts#L563)；fallback 后重建于 `:735` 与 `:914`）。每收到一个 tool_use block 就 `addTool`，工具立即在后台排队执行；流中每个 chunk 之后用 `getCompletedResults()` 把已完成的按接收顺序取出。
- **关**：迭代末尾 `const toolUpdates = runTools(toolUseBlocks, assistantMessages, canUseTool, toolUseContext)`（[`src/query.ts:1382`](../../../claude-code-main/src/query.ts#L1382)，实现 [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19)）。

两者最终都调到同一个 `runToolUse`（[`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337)），所以权限、zod 校验、错误包装、hook 行为完全一致。迭代末尾统一 `for await (const update of toolUpdates)`，`update.message` 就 `yield`，`update.newContext` 就替换 `updatedToolUseContext`。

`runTools` 内部：`partitionToolCalls`（[`src/services/tools/toolOrchestration.ts:91`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L91)）按 `isConcurrencySafe(parsedInput)` 把连续的只读工具合成一批；安全批走 `runToolsConcurrently`（`:152`，上限 `getMaxToolUseConcurrency()`，默认 10，可 `CLAUDE_CODE_MAX_TOOL_USE_CONCURRENCY` 覆盖），非安全批走 `runToolsSerially`（`:118`）。并发批里各工具返回的 `contextModifier` 先按 `toolUseID` 排队，**等整批结束后**再按块顺序依次应用（[`src/services/tools/toolOrchestration.ts:61`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L61) 附近），保证确定性。

`StreamingToolExecutor`（[`src/services/tools/StreamingToolExecutor.ts:40`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L40)）有四个关键机制：`canExecuteTool`（`:129`）保证非并发安全工具独占；`createSyntheticErrorMessage`（`:153`）为被中断/兄弟错误/fallback 丢弃的工具合成 `tool_result`；`siblingAbortController` 是父 `abortController` 的子控制器，一个 Bash 报错就掐掉兄弟进程但**不**结束整个 turn；`discard()`（`:69`）只置一个标志，让后续 `getCompletedResults`/`getRemainingResults` 直接返回。

**关键锚点**

- 分岔：[`src/query.ts:561`](../../../claude-code-main/src/query.ts#L561)、创建 `:563`、流中取结果 `:851`、迭代末取剩余 `:1380`、非流式 `:1382`。
- 流式执行器：类 [`src/services/tools/StreamingToolExecutor.ts:40`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L40)、`addTool` `:76`、`executeTool` `:265`、`getCompletedResults` `:412`、`getRemainingResults` `:453`。
- 非流式：`runTools` [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19)、`partitionToolCalls` `:91`、`runToolsSerially` `:118`、`runToolsConcurrently` `:152`、`getMaxToolUseConcurrency` `:8`。
- 单工具：`runToolUse` [`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337)。

**为什么这么设计**

流式执行把「工具执行时间」藏进「模型生成时间」里：一个 `[Read, Read, Bash]` 响应里，第一个 `tool_use` 一出现就能开跑，不必等最后一块。对慢工具收益最大。代价是三条复杂度：顺序（结果要按接收顺序而非完成顺序发）、中断（abort 时必须用 `getRemainingResults` 补齐合成 `tool_result`，否则 `tool_use` 没有配对会 400）、fallback（必须 `discard` 并重建，否则旧 `tool_use_id` 的孤儿结果会污染重试）。

**常见误解**

- 误以为「流式」等于「全并行」。非并发安全工具在 `StreamingToolExecutor` 里依然独占（`canExecuteTool` 要求 `executingTools.length === 0`）。
- 误以为两条路径产出顺序完全一致。`runTools` 的并发只发生在「连续只读」批内，且批与批之间严格串行；流式路径的 `getCompletedResults` 按 tools 数组顺序扫已完成项，但工具是在流式到达时陆续加入的。同一批工具在两条路径下的相对顺序不能假定相同。
- 误以为 `contextModifier` 在流式路径也会被排队重放。流式路径把 `newContext` 随每个 update 直接带回，由 `query.ts` 逐个覆盖 `updatedToolUseContext`；只有 `runTools` 需要排队。

### 3.6 单工具执行与结果回灌：`tool_result` 长什么样

**做什么**

`runToolUse` 的流程：`findToolByName` → 找不到就 yield 一条 `is_error: true` 的 `tool_result`（内容 `<tool_use_error>Error: No such tool available: ...`）→ 已 abort 就 yield `tengu_tool_use_cancelled` 并短路 → `checkPermissionsAndCallTool`（[`src/services/tools/toolExecution.ts:604`](../../../claude-code-main/src/services/tools/toolExecution.ts#L604)）：

1. `tool.inputSchema.safeParse(input)` 失败 → 合成 `InputValidationError` 的 `tool_result`，并附上「这个工具的 schema 没发给 API，请先 ToolSearch」的提示。
2. `tool.validateInput` 返回 `result === false` → 同类错误。
3. `resolveHookPermissionDecision`（[`src/services/tools/toolHooks.ts:332`](../../../claude-code-main/src/services/tools/toolHooks.ts#L332)，调用点 [`src/services/tools/toolExecution.ts:921`](../../../claude-code-main/src/services/tools/toolExecution.ts#L921)）→ 得到 `permissionDecision` 与可能被改写过的 input。`canUseTool` 是 `CanUseToolFn`（[`src/hooks/useCanUseTool.tsx:27`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L27)），REPL 的实现是弹权限对话框；SDK 的实现最终落到 `hasPermissionsToUseTool`（[`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)）。
4. `tool.call(...)`（[`src/services/tools/toolExecution.ts:1208`](../../../claude-code-main/src/services/tools/toolExecution.ts#L1208) 附近），带 `toolUseId`、`userModified`、`canUseTool`、progress 回调。
5. 结果被包成 `MessageUpdate`：`message` 是一条 `UserMessage`，`content` 里是 `{ type: 'tool_result', tool_use_id, content, is_error }`，附 `toolUseResult`、`sourceToolAssistantUUID`。

回灌路径很短：`query.ts` 的 `for await` 拿到 `update.message` 后，立刻 `normalizeMessagesForAPI([update.message], tools).filter(_ => _.type === 'user')` 并 `toolResults.push(...)`（[`src/query.ts:1396`](../../../claude-code-main/src/query.ts#L1396)）。迭代末尾 `next.messages = [...messagesForQuery, ...assistantMessages, ...toolResults]`（[`src/query.ts:1716`](../../../claude-code-main/src/query.ts#L1716)）。所以下一轮模型看到的是 `assistant(tool_use)` + `user(tool_result)` 严格相邻。

`normalizeMessagesForAPI`（[`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989)）做九件事：

1. `reorderAttachmentsForAPI`（`:1481`）把 attachment 上浮到最近的 tool_result / assistant 之前；
2. 过滤 `isVirtual` 消息（REPL 内部工具调用，只用于显示）；
3. 过滤 `progress`、非 `local_command` 的 `system`、`isSyntheticApiErrorMessage`；
4. 把 `local_command` 的 system 消息转成 user（让模型能引用上一条命令输出）；
5. 连续 user 消息合并（`mergeUserMessages`，`:2411`）——Bedrock 不支持连续两条 user；
6. 同 `message.id` 的 assistant 合并（`mergeAssistantMessages`），并跳过中间的 tool_result/其他 ID assistant（并发 teammate 会交错）；
7. tool_use 的 `input` 过 `normalizeToolInputForAPI`、`name` 换成 canonical name，未启用 tool search 时只保留标准字段（剥掉 `caller` 等）；
8. 对触发过 PDF/图片/请求过大错误的那条 meta user 消息，按错误类型**剥离** `document`/`image` block，避免每次都重发超限媒体；
9. 可用工具集里已不存在的 `tool_reference` 剥掉。

发请求前 `claude.ts` 会在 [`src/services/api/claude.ts:1266`](../../../claude-code-main/src/services/api/claude.ts#L1266) **再跑一次** `normalizeMessagesForAPI`，然后 `ensureToolResultPairing`（`:1301`）修补孤立的 tool_use/tool_result（resume/teleport 会引入）。

**关键锚点**

- `runToolUse`：[`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337)；权限解析：[`src/services/tools/toolHooks.ts:332`](../../../claude-code-main/src/services/tools/toolHooks.ts#L332)、[`src/hooks/useCanUseTool.tsx:27`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L27)、[`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)。
- 归一化：[`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989)、`:1481`、`:2411`、`:2372`；第二次归一化与配对修复：[`src/services/api/claude.ts:1266`](../../../claude-code-main/src/services/api/claude.ts#L1266)、`:1301`。
- 回灌：[`src/query.ts:1396`](../../../claude-code-main/src/query.ts#L1396)、[`src/query.ts:1716`](../../../claude-code-main/src/query.ts#L1716)。

**为什么这么设计**

`normalizeMessagesForAPI` 是「内部消息模型 → API 消息模型」的唯一收敛点。内部模型有 progress、attachment、tombstone、virtual 这些只为 UI 存在的类型，API 只认 user/assistant。把它做成幂等函数，才能同时被「每次工具结果」「每次请求前」调用而不出错。

**常见误解**

- 误以为 tool_result 是独立消息类型。它在内部就是一条 `user` 消息（`type: 'user'`，content 里放 `tool_result` block），所以才需要 `filter(_ => _.type === 'user')` 这一步。
- 误以为 `normalizeMessagesForAPI` 会删消息。它只删 UI 专用类型与已失效的 reference/媒体 block；真正的裁剪由 compact 系列完成。

### 3.7 终止条件：12 个 `return`、7 个状态续跑（外加内层 fallback 的 1 个 `continue`）、1 个 rethrow

**做什么**

`while (true)` 里穷举（全部行号已逐条核对）：

| # | 终止符号 | 触发条件 | 位置 | 产出说明 |
| --- | --- | --- | --- | --- |
| 1 | `blocking_limit` | 预检到 hard blocking limit（autocompact 关闭或被豁免时） | [`src/query.ts:646`](../../../claude-code-main/src/query.ts#L646) | 先 yield `PROMPT_TOO_LONG_ERROR_MESSAGE`，再返回 |
| 2 | `image_error` | 抛出 `ImageSizeError` 或 `ImageResizeError` | [`src/query.ts:977`](../../../claude-code-main/src/query.ts#L977) | yield 用户友好错误文案后返回 |
| 3 | `model_error` | `callModel` 抛异常（非 FallbackTriggeredError，或 fallback 已用尽） | [`src/query.ts:996`](../../../claude-code-main/src/query.ts#L996) | 补发缺失 tool_result + 合成 api_error 后返回 |
| 4 | `aborted_streaming` | 流式期间 `abortController.signal.aborted` | [`src/query.ts:1051`](../../../claude-code-main/src/query.ts#L1051) | 补发 tool_result、可选中断消息后返回 |
| 5 | `prompt_too_long` | 413 或媒体超限，且 reactive compact 无法恢复 | [`src/query.ts:1175`](../../../claude-code-main/src/query.ts#L1175) | yield 被扣住的错误 + `executeStopFailureHooks` |
| 6 | `prompt_too_long` | `reactiveCompact` 被编译掉，仅 collapse 扣住且救不回来 | [`src/query.ts:1182`](../../../claude-code-main/src/query.ts#L1182) | 同上，绝不落到 stop hooks |
| 7 | `completed` | 最后一条是 API 错误消息（跳过 stop hooks） | [`src/query.ts:1264`](../../../claude-code-main/src/query.ts#L1264) | 先跑 `executeStopFailureHooks` |
| 8 | `stop_hook_prevented` | stop hook 返回 `preventContinuation` | [`src/query.ts:1279`](../../../claude-code-main/src/query.ts#L1279) | — |
| 9 | `completed` | 正常结束：无 tool_use、stop hooks 不阻塞、budget 不续跑 | [`src/query.ts:1357`](../../../claude-code-main/src/query.ts#L1357) | 唯一「模型自己收尾」的出口 |
| 10 | `aborted_tools` | 工具执行期间 abort | [`src/query.ts:1515`](../../../claude-code-main/src/query.ts#L1515) | 可选中断消息、可选 max_turns 附件 |
| 11 | `hook_stopped` | hook 给了 `hook_stopped_continuation` 附件 | [`src/query.ts:1520`](../../../claude-code-main/src/query.ts#L1520) | 判据是 `shouldPreventContinuation` |
| 12 | `max_turns` | `nextTurnCount` 超过 maxTurns | [`src/query.ts:1711`](../../../claude-code-main/src/query.ts#L1711) | 先 yield `max_turns_reached` 附件 |

不是终止但决定轮次的续跑（都写 `state = next` 并回到 `while (true)` 顶部）：`collapse_drain_retry`（`:1110`）、`reactive_compact_retry`（`:1162`）、`max_output_tokens_escalate`（`:1217`，把 max output tokens 从 8k 提到 `ESCALATED_MAX_TOKENS = 64_000`，仅一次）、`max_output_tokens_recovery`（`:1246`，注入「续写」meta 消息，最多 `MAX_OUTPUT_TOKENS_RECOVERY_LIMIT = 3` 次，常量在 [`src/query.ts:164`](../../../claude-code-main/src/query.ts#L164)）、`stop_hook_blocking`（`:1302`，把阻塞错误追加为消息再跑，`stopHookActive: true`）、`token_budget_continuation`（`:1338`）、`next_turn`（`:1725`，唯一的正常续跑）。

还有一条**非 return 的退出**：`throw innerError`（[`src/query.ts:952`](../../../claude-code-main/src/query.ts#L952)）—— 内层 catch 只处理 `FallbackTriggeredError`，其它原样抛出，被外层 catch（`:955`）接住后转成 #2/#3。

SDK 侧还有三个不在 `query.ts` 的终止：`error_max_turns`（[`src/QueryEngine.ts:853`](../../../claude-code-main/src/QueryEngine.ts#L853)，由 `max_turns_reached` 附件触发）、`error_max_budget_usd`（`:983`，判据 `getTotalCost() >= maxBudgetUsd`，`:972`）、`error_max_structured_output_retries`（`:1026`，默认 5 次，`MAX_STRUCTURED_OUTPUT_RETRIES` 可覆盖）；以及收尾的 `error_during_execution`（`:1085`，`isResultSuccessful` 为假时）与 `success`（`:1137`）。

**关键锚点**

- 12 个 return 的行号见上表；`isResultSuccessful` 在 [`src/utils/queryHelpers.ts:56`](../../../claude-code-main/src/utils/queryHelpers.ts#L56)。
- `MAX_OUTPUT_TOKENS_RECOVERY_LIMIT`：[`src/query.ts:164`](../../../claude-code-main/src/query.ts#L164)；`isWithheldMaxOutputTokens`：[`src/query.ts:175`](../../../claude-code-main/src/query.ts#L175)。
- token budget 判定：`checkTokenBudget`（[`src/query/tokenBudget.ts:45`](../../../claude-code-main/src/query/tokenBudget.ts#L45)），`feature('TOKEN_BUDGET')` 守卫在 [`src/query.ts:1308`](../../../claude-code-main/src/query.ts#L1308)；`agentId` 存在或 budget 为空/≤0 直接 stop，续跑条件是 `turnTokens < budget * 0.9` 且未陷入「边际收益递减」（连续 3 次增量 < 500 token）。
- stop hooks：`handleStopHooks`（[`src/query/stopHooks.ts:65`](../../../claude-code-main/src/query/stopHooks.ts#L65)），`preventContinuation` 判定在 `:269`，`hook_stopped_continuation` 附件在 `:274`，阻塞错误收集在 `:330`。

**为什么这么设计**

每个终止分支都要「补发缺失的 tool_result」或「说明为什么停」，因为下游（SDK/UI）会把「有 tool_use 但没有 tool_result」当成协议损坏。`yieldMissingToolResultBlocks`（[`src/query.ts:123`](../../../claude-code-main/src/query.ts#L123)）就是为此存在的补齐器：遍历已收集的 assistant 消息，为每个 tool_use 发一条 `is_error: true` 的 `tool_result`。

stop-hook 相关的两个「不要落下去」也是刻意的：413 与 API 错误时**不跑** stop hooks，否则会形成「错误 → hook 阻塞 → 重试 → 错误」的死亡螺旋（注释在 [`src/query.ts:1168`](../../../claude-code-main/src/query.ts#L1168)、`:1252` 附近明确写了）。

**常见误解**

- 误以为 `reason: 'completed'` 只有一种含义。它同时覆盖「模型正常收尾」「最后一条是 API 错误被跳过 stop hooks」两种情况。
- 误以为 `maxTurns` 一定生效。`maxTurns` 是可选参数，subagent 从 `agentDefinition.maxTurns` 取，主线程多数时候是 undefined；`nextTurnCount` 从 1 开始，所以 `maxTurns: 1` 意味着「只允许一次工具往返」。
- 误以为 abort 一定产生「[Request interrupted by user]」。`signal.reason === 'interrupt'`（提交式中断）时不发这条消息，因为随后排队的用户消息已经提供上下文。

### 3.8 压缩三形态：microCompact / sessionMemoryCompact / compactConversation / collapse 的分工

**做什么**

四种机制，四个不同的问题：

1. **microCompact**（[`src/services/compact/microCompact.ts:253`](../../../claude-code-main/src/services/compact/microCompact.ts#L253)）：不改结构，只把**旧 tool_result 的内容**替换成 `TIME_BASED_MC_CLEARED_MESSAGE = '[Old tool result content cleared]'`（`:36`，替换点在 `:483` 附近），按 `tool_use_id` 保留最近 `keepRecent`（默认 5，[`src/services/compact/timeBasedMCConfig.ts:32`](../../../claude-code-main/src/services/compact/timeBasedMCConfig.ts#L32)）个。两条互斥路径：time-based（距最后一条 assistant 超过 60 分钟 → 服务端 cache 已冷，先清再发；`evaluateTimeBasedTrigger` `:422`、`maybeTimeBasedMicrocompact` `:446`）与 cached MC（`feature('CACHED_MICROCOMPACT')` 的 cache-editing，只对主线程 + 支持 cache editing 的模型生效；`cachedMicrocompactPath` `:305`）。后者在外部构建不可用，函数直接返回原数组。
2. **sessionMemoryCompact**（[`src/services/compact/sessionMemoryCompact.ts:514`](../../../claude-code-main/src/services/compact/sessionMemoryCompact.ts#L514)）：不做「总结整段对话」，而是复用后台持续维护的 session memory 文件。从 `lastSummarizedMessageId` 之后开始保留，用 `calculateMessagesToKeepIndex`（`:324`）在 `minTokens`/`minTextBlockMessages`/`maxTokens` 与「最近一个 compact boundary」下限之间向前扩张，再用 `adjustIndexToPreserveAPIInvariants`（`:232`）对齐 tool_use/tool_result 配对。开关 `shouldUseSessionMemoryCompaction`（`:403`）。autocompact 会**先试它**（[`src/services/compact/autoCompact.ts:288`](../../../claude-code-main/src/services/compact/autoCompact.ts#L288)），成功就直接返回，不再走 `compactConversation`。
3. **compactConversation**（[`src/services/compact/compact.ts:387`](../../../claude-code-main/src/services/compact/compact.ts#L387)）：真·全量摘要。跑 PreCompact hooks → 用 `getCompactPrompt`（[`src/services/compact/prompt.ts:293`](../../../claude-code-main/src/services/compact/prompt.ts#L293)，模板 `BASE_COMPACT_PROMPT` 在 `:61`，前后强制「只用文本、不要调用任何工具」）向模型要一份 `<analysis>+<summary>` → 自己 413 时按 `MAX_PTL_RETRIES = 3`（[`src/services/compact/compact.ts:227`](../../../claude-code-main/src/services/compact/compact.ts#L227)）截断最老的 API-round 重试 → 清空 `readFileState` 与 `loadedNestedMemoryPaths` → 生成 post-compact 文件附件（最多 `POST_COMPACT_MAX_FILES_TO_RESTORE = 5`，[`src/services/compact/compact.ts:122`](../../../claude-code-main/src/services/compact/compact.ts#L122)，单文件 ≤5k、总 ≤50k token）→ 跑 SessionStart hooks 重新注入 CLAUDE.md 等 → 返回 `CompactionResult`。
4. **context collapse**（`feature('CONTEXT_COLLAPSE')`，模块本树缺失）：**不是压缩**，是读时投影。旧的段落被「提交」进 collapse store，`projectView()` 每次进入时重放 commit log；它跑在 autocompact 之前，若把上下文降到阈值以下 autocompact 就 no-op，从而保住细粒度上下文。它同时抑制 autocompact（`shouldAutoCompact` 里 `isContextCollapseEnabled()` 为真就返回 false），并在 413 时先 `recoverFromOverflow` 排空、再交给 reactive compact。`collapseOwnsIt` 还会让 blocking 预检跳过。
5. **reactiveCompact**（`feature('REACTIVE_COMPACT')`，模块本树缺失）：只在**已经吃到 413/媒体超限之后**才动手，是 proactive 失败后的兜底（`tryReactiveCompact`，调用点 [`src/query.ts:1120`](../../../claude-code-main/src/query.ts#L1120)），单次尝试由 `hasAttemptedReactiveCompact` 守住。

`autoCompactIfNeeded` 的结构：`DISABLE_COMPACT` → 熔断器（`consecutiveFailures >= 3`，[`src/services/compact/autoCompact.ts:262`](../../../claude-code-main/src/services/compact/autoCompact.ts#L262)）→ `shouldAutoCompact` → 先 session memory → 再 `compactConversation`；失败则把 `consecutiveFailures + 1` 回传给 `query.ts` 存进 `autoCompactTracking`。`shouldAutoCompact`（`:160`）的豁免：`querySource` 是 `session_memory`/`compact`/`marble_origami`、`isAutoCompactEnabled()` 为假、reactive-only 模式、collapse 启用 —— 全部返回 false。

`compactConversation` 的产物顺序被 `buildPostCompactMessages`（[`src/services/compact/compact.ts:330`](../../../claude-code-main/src/services/compact/compact.ts#L330)）固定为：**boundaryMarker → summaryMessages → messagesToKeep → attachments → hookResults**。`annotateBoundaryWithPreservedSegment`（`:349`）把保留段的 `headUuid/anchorUuid/tailUuid` 写进 boundary 的 `compactMetadata.preservedSegment`，供 resume 时做 relink（把 head→anchor、anchor 的其它子节点→tail 改链）。

**丢什么留什么**（回答 Q6 后半）：全量 `compactConversation` 的返回值里**没有** `messagesToKeep` 字段（[`src/services/compact/compact.ts:738`](../../../claude-code-main/src/services/compact/compact.ts#L738)），即所有旧消息被摘要取代，只剩 boundary + summary + 附件 + session-start hook 结果。只有 `partialCompactConversation`（`:772`）才有 `messagesToKeep`（`:790`），按 `direction` 决定保留 pivot 的哪一侧。session memory 路径则有 `messagesToKeep`（保留 `lastSummarizedMessageId` 之后的尾部）。

**关键锚点**

- 阈值与开关：[`src/services/compact/autoCompact.ts:33`](../../../claude-code-main/src/services/compact/autoCompact.ts#L33)/`:62`/`:65`/`:72`/`:93`/`:147`/`:160`/`:241`/`:262`。
- 产物重建：[`src/services/compact/compact.ts:330`](../../../claude-code-main/src/services/compact/compact.ts#L330)/`:349`；主流程：`:387`；partial：`:772`；摘要子调用：`:1136`。
- microCompact：[`src/services/compact/microCompact.ts:36`](../../../claude-code-main/src/services/compact/microCompact.ts#L36)/`:253`/`:305`/`:422`/`:446`；配置 [`src/services/compact/timeBasedMCConfig.ts:32`](../../../claude-code-main/src/services/compact/timeBasedMCConfig.ts#L32)。
- session memory：[`src/services/compact/sessionMemoryCompact.ts:232`](../../../claude-code-main/src/services/compact/sessionMemoryCompact.ts#L232)/`:324`/`:403`/`:514`。
- 收尾清理：`runPostCompactCleanup`（[`src/services/compact/postCompactCleanup.ts:31`](../../../claude-code-main/src/services/compact/postCompactCleanup.ts#L31)），会重置 collapse 等模块级状态。

**为什么这么设计**

四层是成本递增的：microCompact 只是字符串替换（0 次 API 调用）；session memory 复用已有摘要（0 次额外 API 调用）；compactConversation 要一次完整摘要调用（贵）；collapse 是纯本地投影（便宜但只在 feature 构建里）。所以顺序永远是「便宜的先上」，autocompact 之前先让 microCompact 与 collapse 尽量把压力解决掉。

**常见误解**

- 误以为压缩会丢工具能力。`preCompactDiscoveredTools` 被写进 boundary（[`src/services/compact/compact.ts:606`](../../../claude-code-main/src/services/compact/compact.ts#L606) 附近），post-compact 的工具 schema 过滤靠它保住已加载的 deferred tool schema。
- 误以为 `microcompactMessages` 是「删消息」。它只替换 `tool_result` 的 `content` 字段，消息条数不变，`tool_use_id` 不变 —— 这正是它能和 cached MC 组合的前提。
- 误以为 session memory 压缩和 `/compact` 是同一件事。`/compact` 走 `compactConversation`（session memory 只在 autocompact 路径先试），而 `shouldAutoCompact` 对 `querySource === 'compact'` 直接返回 false 以防递归。

### 3.9 `QueryEngine` 与裸 `query()`：有状态外壳 vs 无状态内核

**做什么**

`QueryEngine`（[`src/QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184)）是「一个会话一个实例」的外壳，持有 7 份跨 turn 状态：`config`、`mutableMessages`、`abortController`、`permissionDenials`、`totalUsage`、`hasHandledOrphanedPermission`、`readFileState`，外加两个 turn 级集合（`discoveredSkillNames`、`loadedNestedMemoryPaths`）。

`submitMessage`（[`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209)）在 `query()` 之上加了六层：

1. **权限包装**：`wrappedCanUseTool`（`:244`）转调外部 `canUseTool`，`behavior !== 'allow'` 时把 `{tool_name, tool_use_id, tool_input}` 记进 `permissionDenials`，供最终 `result.permission_denials` 上报。
2. **系统提示组装**：`fetchSystemPromptParts`（[`src/utils/queryContext.ts:44`](../../../claude-code-main/src/utils/queryContext.ts#L44)）+ `getCoordinatorUserContext` + 条件性的 memory-mechanics prompt，再拼 `customSystemPrompt`/`appendSystemPrompt`。
3. **输入处理**：`processUserInput`（[`src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)），并据此更新 `alwaysAllowRules.command`。
4. **持久化编排**：见 §3.10。
5. **消息归一化**：`normalizeMessage`（[`src/utils/queryHelpers.ts:102`](../../../claude-code-main/src/utils/queryHelpers.ts#L102)）把内部 `Message` 转成 `SDKMessage` 并 `yield*`。
6. **终止归一化**：`max_turns_reached` 附件 → `error_max_turns`（`:853`）；USD 预算 → `error_max_budget_usd`（`:983`）；结构化输出重试超限 → `error_max_structured_output_retries`（`:1026`）；`isResultSuccessful`（[`src/utils/queryHelpers.ts:56`](../../../claude-code-main/src/utils/queryHelpers.ts#L56)）为假 → `error_during_execution`（`:1085`）；否则 `success`（`:1137`）。另有内存裁剪：收到 `compact_boundary` 后把 boundary 之前的所有元素 `splice` 掉（[`src/QueryEngine.ts:926`](../../../claude-code-main/src/QueryEngine.ts#L926)/`:932`），注释说 query.ts 内部本来就只用 boundary 之后的消息，留着是纯内存泄漏。

`ask()`（[`src/QueryEngine.ts:1186`](../../../claude-code-main/src/QueryEngine.ts#L1186)）是一次性包装：新建 `QueryEngine` → `yield* engine.submitMessage(...)`（`:1288`）→ `finally` 里把 `engine.getReadFileState()` 回写。

**关键锚点**

- 类与入口：[`src/QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184)/`:209`；权限包装：`:244`；调用 `query`：[`src/QueryEngine.ts:675`](../../../claude-code-main/src/QueryEngine.ts#L675)。
- 状态访问器与中断：`interrupt`（`:1158`）、`getMessages`（`:1162`）。
- orphaned permission 恢复：`handleOrphanedPermission`（[`src/utils/queryHelpers.ts:224`](../../../claude-code-main/src/utils/queryHelpers.ts#L224)）。

**为什么这么设计**

`query()` 刻意不放任何持久化逻辑，才能被五种完全不同的宿主复用：REPL（自带 AppState 与 `useLogMessages`）、SDK/headless（`QueryEngine`）、subagent（`runAgent`，写 sidechain 文件）、后台主会话任务（`LocalMainSessionTask`，写 taskId 的 sidechain）、fork/hook agent（`forkedAgent.ts`、`execAgentHook.ts`）。每个宿主的「历史存哪、写多快、失败怎么办」都不同，塞进内核会让内核同时承担五种策略。

**常见误解**

- 误以为 REPL 也走 `QueryEngine`。它不走：REPL 在 [`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793) 直接 `for await (const event of query({...}))`，持久化交给 `useLogMessages`（[`src/hooks/useLogMessages.ts:69`](../../../claude-code-main/src/hooks/useLogMessages.ts#L69)）。`QueryEngine` 的类注释写的是「and (in a future phase) the REPL」，说明这是计划而非现状。
- 误以为 `ask()` 会复用会话。它每次新建 engine；传入的 `mutableMessages` 只是初始值，`readFileCache` 也是 clone（`cloneFileStateCache`，[`src/utils/fileStateCache.ts:122`](../../../claude-code-main/src/utils/fileStateCache.ts#L122)）。
- 误以为 `submitMessage` 的 `querySource` 可配。SDK 路径硬编码 `'sdk'`（[`src/QueryEngine.ts:427`](../../../claude-code-main/src/QueryEngine.ts#L427) 与 `:683`）。

### 3.10 持久化：写入时机与 await/void 的选择

**做什么**

存储形态是**追加式 JSONL**，不是数据库：`getTranscriptPath`（[`src/utils/sessionStorage.ts:202`](../../../claude-code-main/src/utils/sessionStorage.ts#L202)）= `<config home>/projects/<projectDir>/<sessionId>.jsonl`。子 agent 另有 sidechain 文件，由 `recordSidechainTranscript`（`:1451`）按 `agentId`/`taskId` 写。

`recordTranscript`（`:1408`）是**增量**写入：先 `cleanMessagesForLogging`，再拿 `getSessionMessages(sessionId)` 的集合做差，只把新消息交给 `insertMessageChain`，并维护 `parentUuid` 链。它的去重有个精细约定：已记录的消息**只有构成前缀时**才被当作 parent，这样压缩场景（新的 boundary/summary 出现在 `messagesToKeep` 之前）能让 boundary 的 `parentUuid` 为 null，从而在 `--continue` 时正确截断链。

真正落盘走 `enqueueWrite`（`:606`）的 per-file 队列 + 100ms 定时 drain（`FLUSH_INTERVAL_MS`，`:567`；远程 ingress 时改成 10ms），所以「fire-and-forget」在字节层面仍然是保序的。需要强制落盘时调 `flushSessionStorage`（`:1583`）。

调用点与 await 选择（回答 Q7）：

| 调用位置 | 符号 | 写入内容 | await? | 理由 |
| --- | --- | --- | --- | --- |
| [`src/QueryEngine.ts:451`](../../../claude-code-main/src/QueryEngine.ts#L451) | `recordTranscript` | 进循环前的 user 消息 | await（`--bare` 下 void） | 进程若在首个 API 返回前被杀，`--resume` 仍要有东西可恢复；`getLastSessionLog` 会过滤纯 queue-operation 记录 |
| [`src/QueryEngine.ts:609`](../../../claude-code-main/src/QueryEngine.ts#L609) | `recordTranscript` | 纯本地命令分支 | await | 同上，且此时不会有后续 assistant 触发写入 |
| [`src/QueryEngine.ts:712`](../../../claude-code-main/src/QueryEngine.ts#L712) | `recordTranscript` | boundary 之前、保留段尾之前的部分 | await | 尾消息没落盘时 resume 的 tail→head relink 会失败，导致不裁剪、加载全量旧历史 |
| [`src/QueryEngine.ts:728`](../../../claude-code-main/src/QueryEngine.ts#L728) | `recordTranscript` | assistant | **void** | 流式每个 content block 各 yield 一条，usage/stop_reason 在 `message_delta` 才被改写；await 会阻塞生成器，而写队列本身有 100ms 惰性序列化 |
| [`src/QueryEngine.ts:730`](../../../claude-code-main/src/QueryEngine.ts#L730) | `recordTranscript` | user / compact_boundary | await | 链的结构性节点，顺序错了会 orphan |
| [`src/QueryEngine.ts:780`](../../../claude-code-main/src/QueryEngine.ts#L780) | `recordTranscript` | progress | **void** | 先推入数组让下一次调用的去重循环看到它已记录，避免 `startingParentUuid` 冻结在错的位置 |
| [`src/QueryEngine.ts:834`](../../../claude-code-main/src/QueryEngine.ts#L834) | `recordTranscript` | attachment | **void** | 同上 |
| [`src/utils/queryHelpers.ts:310`](../../../claude-code-main/src/utils/queryHelpers.ts#L310) | `recordTranscript` | orphaned permission 恢复：带 tool_use 的 assistant | await | 恢复场景必须让 tool_use 先于 tool_result 落定 |
| [`src/utils/queryHelpers.ts:331`](../../../claude-code-main/src/utils/queryHelpers.ts#L331) | `recordTranscript` | orphaned permission 恢复：tool_result | await | 同上 |
| [`src/tools/AgentTool/runAgent.ts:794`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L794) | `recordSidechainTranscript` | 子 agent 每条消息 | await | 写独立 sidechain，O(1) 父链，注释称 per-message write |
| [`src/tasks/LocalMainSessionTask.ts:416`](../../../claude-code-main/src/tasks/LocalMainSessionTask.ts#L416) | `recordSidechainTranscript` | 后台会话每条 | **void** | 允许丢一点新鲜度换取不阻塞，任务状态另有独立更新路径 |
| [`src/hooks/useLogMessages.ts:69`](../../../claude-code-main/src/hooks/useLogMessages.ts#L69) | `recordTranscript` | REPL 增量切片 | **void** | 只在首次与压缩后传全量，其余传新增尾部 |

`flushSessionStorage` 只在三个时机被 await：`CLAUDE_CODE_EAGER_FLUSH`、`CLAUDE_CODE_IS_COWORK`、以及 yield 最终 `result` 之前（桌面端收到 result 会立刻杀进程）。

**关键锚点**

- 路径与增量写入：[`src/utils/sessionStorage.ts:202`](../../../claude-code-main/src/utils/sessionStorage.ts#L202)/`:1408`；sidechain：`:1451`；替换记录：`:1494`；flush：`:1583`；队列：`:606`/`:567`。
- 写入开关：`isSessionPersistenceDisabled`（[`src/bootstrap/state.ts:1329`](../../../claude-code-main/src/bootstrap/state.ts#L1329)），QueryEngine 在 `:240` 取一次。

**为什么这么设计**

持久化的目标是「崩溃可恢复」，不是「强一致」。所以判据是「这条记录丢了，resume 还能不能重建对话」：user 消息与 boundary 丢了就不可恢复 → await；assistant 的 usage 是流式末尾才填的、progress/attachment 是装饰性 → void。100ms 批量 drain 把「每条消息一次 fs append」摊平成「每 100ms 一次」，这是长会话能跑下去的前提。

**常见误解**

- 误以为 `void recordTranscript(...)` 会丢数据。它只是不阻塞调用方，`enqueueWrite` 仍按文件保序，进程正常退出前会 drain。
- 误以为 transcript 是「消息数组的快照」。它是追加日志 + 父子链 + 多种 entry 类型（message、queue-operation、content-replacement、file-history-snapshot、attribution-snapshot），所以读取端要过滤。
- 误以为 sidechain 是主 transcript 的一部分。sidechain 是独立文件，按 `agentId`/`taskId` 路由，主线程 `--resume` 不会加载它们。

### 3.11 一个完整例子：「修一下这个 bug」的 3 轮

**做什么**

第 1 轮：`processUserInput` 产出 1 条 user 消息 → `recordTranscript` await 落盘 → `queryLoop` 第一迭代：无 boundary、无压缩、`needsFollowUp=false` → 模型回 `[text("我先看看"), tool_use(Read)]`。`needsFollowUp=true`，`toolUseBlocks=[Read]` → `runTools`/`StreamingToolExecutor` 执行 → `tool_result` 归一化后进 `toolResults` → 附件注入（`getAttachmentMessages`，[`src/query.ts:1580`](../../../claude-code-main/src/query.ts#L1580)）→ `state = next_turn`。

第 2 轮：`messagesForQuery` 已经带上第 1 轮的 assistant + tool_result。模型回 `tool_use(Edit)` → 同上 → 第 3 轮。

第 3 轮：模型回 `[text("改好了")]`，无 tool_use。`needsFollowUp=false` → 走 `!needsFollowUp` 分支 → 非 413、非 max_tokens、非 apiError → `handleStopHooks`（[`src/query.ts:1267`](../../../claude-code-main/src/query.ts#L1267)）→ 返回空 blockingErrors → token budget 不续跑 → `return { reason: 'completed' }`（[`src/query.ts:1357`](../../../claude-code-main/src/query.ts#L1357)）。QueryEngine 侧 `isResultSuccessful` 为真 → yield `success`，带上 `num_turns`、`total_cost_usd`、`usage`。

如果这中间上下文涨过阈值：第 2 或第 3 轮**开头**的 `deps.autocompact` 会先触发 session memory（若可用），否则 `compactConversation`；`buildPostCompactMessages` 的 5 段产物逐条 `yield` 给 UI，`messagesForQuery` 被替换成它们，然后照常发起本轮 API 调用。QueryEngine 收到 `compact_boundary` 后会把 boundary 之前的内存数组 `splice` 掉。

**关键锚点**

附件注入：`getAttachmentMessages`（[`src/utils/attachments.ts:2937`](../../../claude-code-main/src/utils/attachments.ts#L2937)）与 `createAttachmentMessage`（`:3201`）；memory 预取：`startRelevantMemoryPrefetch`（`:2361`）。队列命令排空与优先级：`getCommandsByMaxPriority`（[`src/query.ts:1570`](../../../claude-code-main/src/query.ts#L1570)）。

**为什么这么设计**

附件注入放在**工具结果之后、下一轮请求之前**，是为了让 `edited_text_file`、`new_file`、`queued_command`、memory 这些「环境变化」变成模型下一轮能看到的新信息，而不是塞进 system prompt 破坏 cache。排空队列时按 `querySource` 做作用域隔离（主线程只取 `agentId === undefined`，子 agent 只取给自己的 task-notification），避免子 agent 抢走用户输入。

**常见误解**

- 误以为附件是「user 消息」。内部类型是 `attachment`，只在 `normalizeMessagesForAPI` 里被转成 user 文本并合并。
- 误以为 `SleepTool` 无关紧要。`sleepRan` 会改变队列排空优先级（`next` → `later`，[`src/query.ts:1566`](../../../claude-code-main/src/query.ts#L1566)），这是刻意避免「刚 sleep 完就被新通知打断」。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `query` | [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219) | 外层生成器，只负责 `yield*` 与命令生命周期收尾 |
| 2 | `queryLoop` | [`src/query.ts:241`](../../../claude-code-main/src/query.ts#L241) | 真正的循环体，含全部 12 个 return |
| 3 | `while` | [`src/query.ts:307`](../../../claude-code-main/src/query.ts#L307) | 无限循环入口，每轮重建 messagesForQuery |
| 4 | `getMessagesAfterCompactBoundary` | [`src/query.ts:365`](../../../claude-code-main/src/query.ts#L365) | 每轮起点：从最后一个 compact boundary 之后切 |
| 5 | `applyToolResultBudget` | [`src/query.ts:379`](../../../claude-code-main/src/query.ts#L379) | 超大 tool_result 的内容替换预算 |
| 6 | `microcompact` | [`src/query.ts:414`](../../../claude-code-main/src/query.ts#L414) | deps 注入点，指向 microcompactMessages |
| 7 | `autocompact` | [`src/query.ts:454`](../../../claude-code-main/src/query.ts#L454) | deps 注入点，指向 autoCompactIfNeeded |
| 8 | `buildPostCompactMessages` | [`src/query.ts:528`](../../../claude-code-main/src/query.ts#L528) | 压缩产物 5 段拼接并逐条 yield |
| 9 | `assistantMessages` | [`src/query.ts:551`](../../../claude-code-main/src/query.ts#L551) | 本轮 assistant 收集器，每轮重置 |
| 10 | `toolResults` | [`src/query.ts:552`](../../../claude-code-main/src/query.ts#L552) | 本轮 tool_result 收集器，下一轮拼进 messages |
| 11 | `toolUseBlocks` | [`src/query.ts:557`](../../../claude-code-main/src/query.ts#L557) | 本轮所有 tool_use block |
| 12 | `needsFollowUp` | [`src/query.ts:558`](../../../claude-code-main/src/query.ts#L558) | 唯一的续跑信号，替代不可靠的 stop_reason |
| 13 | `streamingToolExecution` | [`src/query.ts:561`](../../../claude-code-main/src/query.ts#L561) | 流式/批量两条工具路径的唯一分岔布尔 |
| 14 | `StreamingToolExecutor` | [`src/query.ts:563`](../../../claude-code-main/src/query.ts#L563) | 每轮新建；fallback 后重建 |
| 15 | `calculateTokenWarningState` | [`src/query.ts:637`](../../../claude-code-main/src/query.ts#L637) | blocking limit 预检 |
| 16 | `blocking_limit` | [`src/query.ts:646`](../../../claude-code-main/src/query.ts#L646) | 终止 #1：预检拦截 |
| 17 | `attemptWithFallback` | [`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654) | 单请求 fallback 重试内层循环 |
| 18 | `callModel` | [`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659) | 进入 FLOW-12 的唯一出口 |
| 19 | `needsFollowUp` | [`src/query.ts:834`](../../../claude-code-main/src/query.ts#L834) | 置真处：流里出现 tool_use |
| 20 | `addTool` | [`src/query.ts:842`](../../../claude-code-main/src/query.ts#L842) | 流式路径：边收边派发 |
| 21 | `getCompletedResults` | [`src/query.ts:851`](../../../claude-code-main/src/query.ts#L851) | 流式路径：非阻塞取已完成结果 |
| 22 | `image_error` | [`src/query.ts:977`](../../../claude-code-main/src/query.ts#L977) | 终止 #2：图片尺寸/缩放失败 |
| 23 | `model_error` | [`src/query.ts:996`](../../../claude-code-main/src/query.ts#L996) | 终止 #3：callModel 抛异常 |
| 24 | `aborted_streaming` | [`src/query.ts:1051`](../../../claude-code-main/src/query.ts#L1051) | 终止 #4：流式中断 |
| 25 | `needsFollowUp` | [`src/query.ts:1062`](../../../claude-code-main/src/query.ts#L1062) | 无 tool_use 时的收尾分支入口 |
| 26 | `collapse_drain_retry` | [`src/query.ts:1110`](../../../claude-code-main/src/query.ts#L1110) | continue：先排空 collapse 再重试 |
| 27 | `reactive_compact_retry` | [`src/query.ts:1162`](../../../claude-code-main/src/query.ts#L1162) | continue：413 后兜底压缩重试 |
| 28 | `prompt_too_long` | [`src/query.ts:1175`](../../../claude-code-main/src/query.ts#L1175) | 终止 #5：无法恢复的 413/媒体超限 |
| 29 | `prompt_too_long` | [`src/query.ts:1182`](../../../claude-code-main/src/query.ts#L1182) | 终止 #6：reactiveCompact 被编译掉时 |
| 30 | `max_output_tokens_escalate` | [`src/query.ts:1217`](../../../claude-code-main/src/query.ts#L1217) | continue：8k 上限提到 64k，一次 |
| 31 | `max_output_tokens_recovery` | [`src/query.ts:1246`](../../../claude-code-main/src/query.ts#L1246) | continue：注入续写消息，最多 3 次 |
| 32 | `completed` | [`src/query.ts:1264`](../../../claude-code-main/src/query.ts#L1264) | 终止 #7：最后一条是 API 错误，跳过 stop hook |
| 33 | `handleStopHooks` | [`src/query.ts:1267`](../../../claude-code-main/src/query.ts#L1267) | 正常收尾时的 hook 判定入口 |
| 34 | `stop_hook_prevented` | [`src/query.ts:1279`](../../../claude-code-main/src/query.ts#L1279) | 终止 #8：hook 要求不再继续 |
| 35 | `stop_hook_blocking` | [`src/query.ts:1302`](../../../claude-code-main/src/query.ts#L1302) | continue：把阻塞错误追加为消息再跑 |
| 36 | `TOKEN_BUDGET` | [`src/query.ts:1308`](../../../claude-code-main/src/query.ts#L1308) | feature 门，预算续跑整体被守卫 |
| 37 | `token_budget_continuation` | [`src/query.ts:1338`](../../../claude-code-main/src/query.ts#L1338) | continue：预算未用完且未边际递减 |
| 38 | `completed` | [`src/query.ts:1357`](../../../claude-code-main/src/query.ts#L1357) | 终止 #9：正常结束 |
| 39 | `toolUpdates` | [`src/query.ts:1380`](../../../claude-code-main/src/query.ts#L1380) | 两条工具路径汇合点 |
| 40 | `runTools` | [`src/query.ts:1382`](../../../claude-code-main/src/query.ts#L1382) | 非流式路径调用点 |
| 41 | `normalizeMessagesForAPI` | [`src/query.ts:1396`](../../../claude-code-main/src/query.ts#L1396) | 单条工具结果归一化后进 toolResults |
| 42 | `aborted_tools` | [`src/query.ts:1515`](../../../claude-code-main/src/query.ts#L1515) | 终止 #10：工具阶段中断 |
| 43 | `hook_stopped` | [`src/query.ts:1520`](../../../claude-code-main/src/query.ts#L1520) | 终止 #11：hook_stopped_continuation |
| 44 | `getCommandsByMaxPriority` | [`src/query.ts:1570`](../../../claude-code-main/src/query.ts#L1570) | 迭代末排空排队命令，按 source 作用域隔离 |
| 45 | `getAttachmentMessages` | [`src/query.ts:1580`](../../../claude-code-main/src/query.ts#L1580) | 附件注入点 |
| 46 | `nextTurnCount` | [`src/query.ts:1679`](../../../claude-code-main/src/query.ts#L1679) | 轮次计数：有工具结果就是一轮 |
| 47 | `max_turns` | [`src/query.ts:1711`](../../../claude-code-main/src/query.ts#L1711) | 终止 #12：超过 maxTurns |
| 48 | `next_turn` | [`src/query.ts:1725`](../../../claude-code-main/src/query.ts#L1725) | 唯一的正常续跑 transition |
| 49 | `while` | [`src/query.ts:1728`](../../../claude-code-main/src/query.ts#L1728) | 循环闭合处 |
| 50 | `yieldMissingToolResultBlocks` | [`src/query.ts:123`](../../../claude-code-main/src/query.ts#L123) | 为每个 tool_use 补发合成 tool_result |
| 51 | `QueryEngine` | [`src/QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184) | 有状态会话外壳 |
| 52 | `submitMessage` | [`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209) | 一次 turn 的生成器入口 |
| 53 | `wrappedCanUseTool` | [`src/QueryEngine.ts:244`](../../../claude-code-main/src/QueryEngine.ts#L244) | 权限包装与 denial 记录 |
| 54 | `recordTranscript` | [`src/QueryEngine.ts:451`](../../../claude-code-main/src/QueryEngine.ts#L451) | 进循环前 await 写 user 消息 |
| 55 | `recordTranscript` | [`src/QueryEngine.ts:728`](../../../claude-code-main/src/QueryEngine.ts#L728) | assistant 的 fire-and-forget 写 |
| 56 | `recordTranscript` | [`src/QueryEngine.ts:730`](../../../claude-code-main/src/QueryEngine.ts#L730) | user/boundary 的 await 写 |
| 57 | `query` | [`src/QueryEngine.ts:675`](../../../claude-code-main/src/QueryEngine.ts#L675) | SDK 侧调用主循环 |
| 58 | `mutableBoundaryIdx` | [`src/QueryEngine.ts:926`](../../../claude-code-main/src/QueryEngine.ts#L926) | 压缩后释放前置消息内存 |
| 59 | `error_max_turns` | [`src/QueryEngine.ts:853`](../../../claude-code-main/src/QueryEngine.ts#L853) | SDK 终止：轮次上限 |
| 60 | `error_max_budget_usd` | [`src/QueryEngine.ts:983`](../../../claude-code-main/src/QueryEngine.ts#L983) | SDK 终止：美元预算 |
| 61 | `error_during_execution` | [`src/QueryEngine.ts:1085`](../../../claude-code-main/src/QueryEngine.ts#L1085) | SDK 终止：结果不成功 |
| 62 | `ask` | [`src/QueryEngine.ts:1186`](../../../claude-code-main/src/QueryEngine.ts#L1186) | QueryEngine 的一次性包装 |
| 63 | `runTools` | [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) | 非流式工具编排入口 |
| 64 | `partitionToolCalls` | [`src/services/tools/toolOrchestration.ts:91`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L91) | 按 isConcurrencySafe 分批 |
| 65 | `runToolsConcurrently` | [`src/services/tools/toolOrchestration.ts:152`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L152) | 只读批并发，默认上限 10 |
| 66 | `runToolsSerially` | [`src/services/tools/toolOrchestration.ts:118`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L118) | 非只读批串行 |
| 67 | `StreamingToolExecutor` | [`src/services/tools/StreamingToolExecutor.ts:40`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L40) | 流式执行器类 |
| 68 | `discard` | [`src/services/tools/StreamingToolExecutor.ts:69`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L69) | fallback 时丢弃在跑的工具 |
| 69 | `canExecuteTool` | [`src/services/tools/StreamingToolExecutor.ts:129`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L129) | 非并发安全工具独占判定 |
| 70 | `createSyntheticErrorMessage` | [`src/services/tools/StreamingToolExecutor.ts:153`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L153) | 中断/兄弟错误/fallback 的合成结果 |
| 71 | `executeTool` | [`src/services/tools/StreamingToolExecutor.ts:265`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L265) | 实际执行与 abort 检查 |
| 72 | `getRemainingResults` | [`src/services/tools/StreamingToolExecutor.ts:453`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L453) | abort 时补齐剩余（含合成）结果 |
| 73 | `runToolUse` | [`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337) | 单工具执行，两条路径共用 |
| 74 | `resolveHookPermissionDecision` | [`src/services/tools/toolExecution.ts:921`](../../../claude-code-main/src/services/tools/toolExecution.ts#L921) | 权限决策接入点 |
| 75 | `resolveHookPermissionDecision` | [`src/services/tools/toolHooks.ts:332`](../../../claude-code-main/src/services/tools/toolHooks.ts#L332) | hook 权限语义实现 |
| 76 | `CanUseToolFn` | [`src/hooks/useCanUseTool.tsx:27`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L27) | 权限回调类型 |
| 77 | `hasPermissionsToUseTool` | [`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473) | 非交互路径的权限实现 |
| 78 | `recordTranscript` | [`src/utils/sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408) | 增量写 JSONL 的唯一入口 |
| 79 | `getTranscriptPath` | [`src/utils/sessionStorage.ts:202`](../../../claude-code-main/src/utils/sessionStorage.ts#L202) | JSONL 路径推导 |
| 80 | `enqueueWrite` | [`src/utils/sessionStorage.ts:606`](../../../claude-code-main/src/utils/sessionStorage.ts#L606) | per-file 保序写队列 |
| 81 | `recordSidechainTranscript` | [`src/utils/sessionStorage.ts:1451`](../../../claude-code-main/src/utils/sessionStorage.ts#L1451) | 子 agent 独立 transcript |
| 82 | `flushSessionStorage` | [`src/utils/sessionStorage.ts:1583`](../../../claude-code-main/src/utils/sessionStorage.ts#L1583) | 强制落盘 |
| 83 | `recordContentReplacement` | [`src/utils/sessionStorage.ts:1494`](../../../claude-code-main/src/utils/sessionStorage.ts#L1494) | tool_result 替换记录持久化 |
| 84 | `shouldAutoCompact` | [`src/services/compact/autoCompact.ts:160`](../../../claude-code-main/src/services/compact/autoCompact.ts#L160) | 压缩阈值判定 + 递归豁免 |
| 85 | `getAutoCompactThreshold` | [`src/services/compact/autoCompact.ts:72`](../../../claude-code-main/src/services/compact/autoCompact.ts#L72) | 有效窗口 − 13k |
| 86 | `getEffectiveContextWindowSize` | [`src/services/compact/autoCompact.ts:33`](../../../claude-code-main/src/services/compact/autoCompact.ts#L33) | 窗口 − min(maxOut, 20k) |
| 87 | `AUTOCOMPACT_BUFFER_TOKENS` | [`src/services/compact/autoCompact.ts:62`](../../../claude-code-main/src/services/compact/autoCompact.ts#L62) | 13k 保留量 |
| 88 | `autoCompactIfNeeded` | [`src/services/compact/autoCompact.ts:241`](../../../claude-code-main/src/services/compact/autoCompact.ts#L241) | 熔断 + session memory 优先 |
| 89 | `compactConversation` | [`src/services/compact/compact.ts:387`](../../../claude-code-main/src/services/compact/compact.ts#L387) | 全量摘要压缩主流程 |
| 90 | `buildPostCompactMessages` | [`src/services/compact/compact.ts:330`](../../../claude-code-main/src/services/compact/compact.ts#L330) | 产物 5 段固定顺序 |
| 91 | `annotateBoundaryWithPreservedSegment` | [`src/services/compact/compact.ts:349`](../../../claude-code-main/src/services/compact/compact.ts#L349) | 保留段 relink 元数据 |
| 92 | `getCompactPrompt` | [`src/services/compact/prompt.ts:293`](../../../claude-code-main/src/services/compact/prompt.ts#L293) | 摘要提示词组装 |
| 93 | `trySessionMemoryCompaction` | [`src/services/compact/sessionMemoryCompact.ts:514`](../../../claude-code-main/src/services/compact/sessionMemoryCompact.ts#L514) | 复用 session memory 的压缩 |
| 94 | `calculateMessagesToKeepIndex` | [`src/services/compact/sessionMemoryCompact.ts:324`](../../../claude-code-main/src/services/compact/sessionMemoryCompact.ts#L324) | 保留尾部窗口计算 |
| 95 | `microcompactMessages` | [`src/services/compact/microCompact.ts:253`](../../../claude-code-main/src/services/compact/microCompact.ts#L253) | 时间触发 + cached MC 两条路径 |
| 96 | `TIME_BASED_MC_CLEARED_MESSAGE` | [`src/services/compact/microCompact.ts:36`](../../../claude-code-main/src/services/compact/microCompact.ts#L36) | 被清空 tool_result 的占位文本 |
| 97 | `getSystemContext` | [`src/context.ts:116`](../../../claude-code-main/src/context.ts#L116) | 只有 gitStatus 与 cacheBreaker |
| 98 | `getUserContext` | [`src/context.ts:155`](../../../claude-code-main/src/context.ts#L155) | 只有 claudeMd 与 currentDate |
| 99 | `getGitStatus` | [`src/context.ts:36`](../../../claude-code-main/src/context.ts#L36) | 分支/状态/最近 5 条提交的会话初快照 |
| 100 | `appendSystemContext` | [`src/utils/api.ts:437`](../../../claude-code-main/src/utils/api.ts#L437) | systemContext 注入 system prompt |
| 101 | `prependUserContext` | [`src/utils/api.ts:449`](../../../claude-code-main/src/utils/api.ts#L449) | userContext 注入为首条 meta user |
| 102 | `normalizeMessagesForAPI` | [`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989) | 内部消息模型到 API 模型的唯一收敛点 |
| 103 | `getMessagesAfterCompactBoundary` | [`src/utils/messages.ts:4643`](../../../claude-code-main/src/utils/messages.ts#L4643) | 按 boundary 切片 |
| 104 | `createUserMessage` | [`src/utils/messages.ts:460`](../../../claude-code-main/src/utils/messages.ts#L460) | tool_result 也用它构造 |
| 105 | `handleMessageFromStream` | [`src/utils/messages.ts:2930`](../../../claude-code-main/src/utils/messages.ts#L2930) | REPL 侧的流事件分派 |
| 106 | `handleStopHooks` | [`src/query/stopHooks.ts:65`](../../../claude-code-main/src/query/stopHooks.ts#L65) | 停机的 hook 判定 |
| 107 | `checkTokenBudget` | [`src/query/tokenBudget.ts:45`](../../../claude-code-main/src/query/tokenBudget.ts#L45) | 预算续跑判定（90% 阈值 + 边际递减） |
| 108 | `buildQueryConfig` | [`src/query/config.ts:29`](../../../claude-code-main/src/query/config.ts#L29) | 每 turn 快照一次 runtime gate |
| 109 | `QueryGuard` | [`src/utils/QueryGuard.ts:29`](../../../claude-code-main/src/utils/QueryGuard.ts#L29) | REPL 的并发查询状态机 |
| 110 | `queryCheckpoint` | [`src/utils/queryProfiler.ts:69`](../../../claude-code-main/src/utils/queryProfiler.ts#L69) | 各阶段埋点 |
| 111 | `tokenCountWithEstimation` | [`src/utils/tokens.ts:226`](../../../claude-code-main/src/utils/tokens.ts#L226) | 上下文规模估算 |
| 112 | `runAgent` | [`src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248) | 子 agent 宿主 |
| 113 | `query` | [`src/tools/AgentTool/runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748) | 子 agent 调用主循环 |
| 114 | `query` | [`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793) | REPL 直接消费主循环 |
| 115 | `onQueryEvent` | [`src/screens/REPL.tsx:2584`](../../../claude-code-main/src/screens/REPL.tsx#L2584) | REPL 事件回调 |
| 116 | `query` | [`src/tasks/LocalMainSessionTask.ts:383`](../../../claude-code-main/src/tasks/LocalMainSessionTask.ts#L383) | 后台主会话任务消费 |
| 117 | `queryModelWithStreaming` | [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) | FLOW-12 入口 |
| 118 | `ensureToolResultPairing` | [`src/services/api/claude.ts:1301`](../../../claude-code-main/src/services/api/claude.ts#L1301) | 请求前的 tool_use/tool_result 配对修复 |
| 119 | `query` | [`src/utils/forkedAgent.ts:545`](../../../claude-code-main/src/utils/forkedAgent.ts#L545) | fork agent 消费主循环（隔离 context，保留 cache-safe 参数） |
| 120 | `query` | [`src/utils/hooks/execAgentHook.ts:167`](../../../claude-code-main/src/utils/hooks/execAgentHook.ts#L167) | hook agent 消费主循环（`querySource: 'hook_agent'`） |

## 5. 数据结构与消息形态

### 5.1 循环状态

`State`（[`src/query.ts:204`](../../../claude-code-main/src/query.ts#L204)）是唯一的跨迭代可变状态，每轮 `continue` 时整体替换。关键两点：`turnCount` 从 1 开始，只在「有工具结果、要再跑一轮」时 +1（[`src/query.ts:1679`](../../../claude-code-main/src/query.ts#L1679)）；`transition` 记录上一次为什么继续，使恢复类分支能「只做一次」（例如 `collapse_drain_retry` 的判据就是 `state.transition?.reason !== 'collapse_drain_retry'`）。

`QueryParams`（[`src/query.ts:181`](../../../claude-code-main/src/query.ts#L181)）是不可变的：注释明确「Immutable params — never reassigned during the query loop」，循环体内只读不写（唯一例外是 fallback 时对 `toolUseContext.options.mainLoopModel` 赋值，那是 context 不是 params）。

`ToolUseContext`（[`src/Tool.ts:158`](../../../claude-code-main/src/Tool.ts#L158)）是穿在整条链上的大对象：`options`（tools/model/thinkingConfig/mcpClients/agentDefinitions/...）、`abortController`、`readFileState`、`getAppState`/`setAppState`、`queryTracking`、`contentReplacementState` 等。它每轮被 `{...toolUseContext, queryTracking}` 浅拷贝一次，`queryTracking.depth` 随之 +1。

### 5.2 `query()` yield 的五种形态（回答 Q1 后半）

`AsyncGenerator<StreamEvent | RequestStartEvent | Message | TombstoneMessage | ToolUseSummaryMessage, Terminal>`：

| 形态 | 来源 | 语义 |
| --- | --- | --- |
| `stream_event` | `claude.ts` 透传 | 原始 SSE 事件（message_start/delta/stop、content_block_*） |
| `stream_request_start` | [`src/query.ts:337`](../../../claude-code-main/src/query.ts#L337) | 「即将发请求」信号，UI 用来切 spinner |
| `Message`（assistant/user/attachment/progress/system） | 模型流、工具、附件、hook | 真正的对话增量；`system` 又含 `compact_boundary`/`api_error`/`local_command` |
| `tombstone` | [`src/query.ts:717`](../../../claude-code-main/src/query.ts#L717) | 撤回已 yield 的消息（fallback 的部分 thinking 块） |
| `createToolUseSummaryMessage` | [`src/utils/messages.ts:5105`](../../../claude-code-main/src/utils/messages.ts#L5105) | 产出 `tool_use_summary` 消息：Haiku 生成的一行工具摘要，跨轮预取 |

返回值 `Terminal` 只在 `query()` → `queryLoop()` 之间存在：`query()` 用 `yield*` 拿到后原样 `return`。本树共有六个 for-await 消费方（`QueryEngine`、REPL、`runAgent`、`LocalMainSessionTask`、`forkedAgent`、`execAgentHook`），全部**没有**接收返回值，所以 `Terminal` 目前是内部契约（加上未来用途）。`Continue` 是 7 个 `transition.reason` 的联合。

### 5.3 归一化前后的消息形状差异

归一化前，`Message` 有 6 种 `type`：`user`、`assistant`、`attachment`、`progress`、`system`、`tombstone`。归一化后只剩 `UserMessage | AssistantMessage`（`normalizeMessagesForAPI` 的返回类型），且满足：

- 严格 user/assistant 交替（连续 user 被 `mergeUserMessages` 合并）；
- 每个 `tool_use` 都有同 `tool_use_id` 的 `tool_result`（`ensureToolResultPairing` 兜底）；
- assistant 按 `message.id` 唯一（流式按 block 拆分的多条被合并）；
- 没有 `progress`、没有非 `local_command` 的 `system`、没有 `isVirtual`、没有已失效的 `tool_reference`；
- 触发过媒体错误的 meta 消息里，对应的 `document`/`image` block 已被剥离。

### 5.4 必答问题 → 锚点速查

| 问题 | 结论一句话 | 主要锚点 |
| --- | --- | --- |
| Q1 生成器与消费 | 五种 yield 形态 + Terminal；四个消费方各自分派 | [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)、[`src/QueryEngine.ts:675`](../../../claude-code-main/src/QueryEngine.ts#L675)、[`src/screens/REPL.tsx:2793`](../../../claude-code-main/src/screens/REPL.tsx#L2793)、[`src/tools/AgentTool/runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748)、[`src/tasks/LocalMainSessionTask.ts:383`](../../../claude-code-main/src/tasks/LocalMainSessionTask.ts#L383) |
| Q2 终止条件 | 12 个 return + 7 个 state=next 续跑 + 1 个 rethrow | [`src/query.ts:646`](../../../claude-code-main/src/query.ts#L646) 起至 `:1711`，见 §3.7 表 |
| Q3 结果回灌 | tool_result 就是 user 消息，归一化后拼进下一轮 messages | [`src/query.ts:1396`](../../../claude-code-main/src/query.ts#L1396)、[`src/query.ts:1716`](../../../claude-code-main/src/query.ts#L1716)、[`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989) |
| Q4 分岔 | 只有 `streamingToolExecution` 一个 gate；共用 runToolUse | [`src/query.ts:561`](../../../claude-code-main/src/query.ts#L561)、[`src/query.ts:1382`](../../../claude-code-main/src/query.ts#L1382)、[`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) |
| Q5 两者关系 | QueryEngine = 有状态外壳，query = 无状态内核 | [`src/QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184)、[`src/QueryEngine.ts:244`](../../../claude-code-main/src/QueryEngine.ts#L244)、[`src/QueryEngine.ts:451`](../../../claude-code-main/src/QueryEngine.ts#L451) |
| Q6 窗口与压缩 | 有效窗口 − 13k 触发；四层机制成本递增 | [`src/services/compact/autoCompact.ts:33`](../../../claude-code-main/src/services/compact/autoCompact.ts#L33)、`:72`、[`src/services/compact/compact.ts:330`](../../../claude-code-main/src/services/compact/compact.ts#L330) |
| Q7 写入时机 | 结构性节点 await，装饰性节点 void，100ms 批量 drain | [`src/QueryEngine.ts:451`](../../../claude-code-main/src/QueryEngine.ts#L451)、`:728`、[`src/utils/sessionStorage.ts:606`](../../../claude-code-main/src/utils/sessionStorage.ts#L606) |
| Q8 系统上下文 | 只有 gitStatus（cwd/日期/CLAUDE.md 在别处） | [`src/context.ts:116`](../../../claude-code-main/src/context.ts#L116)、`:155`、[`src/constants/prompts.ts:642`](../../../claude-code-main/src/constants/prompts.ts#L642) |

## 6. 与其他流程的衔接

| 锚点 ID | 符号 | 位置 | 对方流程与方向 |
| --- | --- | --- | --- |
| `H-LOOP-TO-API` | `callModel` | [`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659) | → FLOW-12，单请求重试/计费/流式 fallback 在那一侧 |
| `H-API-TO-LOOP` | `queryModelWithStreaming` | [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) | ← FLOW-12，以生成器形式把 assistant/stream_event 送回循环 |
| `H-LOOP-TO-PERMISSION` | `resolveHookPermissionDecision` | [`src/services/tools/toolExecution.ts:921`](../../../claude-code-main/src/services/tools/toolExecution.ts#L921) | → FLOW-04，权限算法与规则匹配 |
| `H-LOOP-TO-TOOLS` | `runTools` | [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) | → FLOW-07，工具编排与并发语义 |
| `H-LOOP-TO-FILE` | `FileReadTool` | [`src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337) | → FLOW-06，文件类工具实现 |
| `H-LOOP-TO-AGENT` | `runAgent` | [`src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248) | → FLOW-07，子 agent 生命周期 |
| `H-AGENT-TO-LOOP` | `query` | [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219) | ← FLOW-07，子 agent 递归进入同一个主循环 |
| `H-LOOP-TO-SESSION` | `recordTranscript` | [`src/utils/sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408) | 自环：持久化与 resume |
| `H-LOOP-TO-COMPACT` | `autoCompactIfNeeded` | [`src/services/compact/autoCompact.ts:241`](../../../claude-code-main/src/services/compact/autoCompact.ts#L241) | 自环：压缩子系统 |
| `H-LOOP-TO-FRONTEND` | `handleMessageFromStream` | [`src/utils/messages.ts:2930`](../../../claude-code-main/src/utils/messages.ts#L2930) | → FLOW-11，事件如何变成 UI 状态 |
| `H-UI-TO-LOOP` | `onQueryEvent` | [`src/screens/REPL.tsx:2584`](../../../claude-code-main/src/screens/REPL.tsx#L2584) | ← FLOW-09/11，用户输入如何进入 query |

三条边界上的强约束，跨流程时必须遵守：

1. **`tool_use` 与 `tool_result` 必须成对**。任何在工具阶段提前退出的路径（#10 `aborted_tools`、#11 `hook_stopped`、#3 `model_error`）都依赖 `yieldMissingToolResultBlocks` 或 `getRemainingResults` 的合成结果补齐，否则 FLOW-12 那边会 400。
2. **prompt cache 前缀不能被打断**。`backfillObservableInput` 只在新字段时才克隆、`normalizeToolInputForAPI` 保持幂等、`compactConversation` 走 cache-sharing 的 fork 路径，都是为了同一件事：发给 API 的字节前缀稳定。任何在循环里「顺手改历史」的改动都会让 cache 归零。
3. **`feature()` 分支不是默认路径**。本树里 `REACTIVE_COMPACT`、`CONTEXT_COLLAPSE`、`CACHED_MICROCOMPACT`、`HISTORY_SNIP`、`TOKEN_BUDGET`、`BG_SESSIONS` 守卫的代码块在别的构建里可能整段不存在；阅读这些分支的结论必须标注条件。

## 7. open_questions

1. `Terminal` 的 reason 集合是否还有本树未出现的值？`src/query/transitions.ts` 缺失，只能确认 12 个实际 `return` 值。
2. `maxOutputTokensRecoveryCount` 的重置策略不一致：`next_turn` 与 `token_budget_continuation` 重置为 0，`stop_hook_blocking` 也重置为 0，但 `stop_hook_blocking` 保留 `hasAttemptedReactiveCompact` 而 `next_turn` 清零。这是刻意区分还是历史遗留？
3. 两条工具路径产出的 `tool_result` 相对顺序是否可能不同？`StreamingToolExecutor` 注释称「results 按收到的顺序发出」，`runTools` 只保证批内顺序与批间串行。同一批工具在两条路径下的顺序一致性没有测试可对照（本树无测试文件）。
4. `QueryEngine` 类注释提到 REPL 会在 future phase 切过来，但 REPL 现在走自己的 `onQuery` + `useLogMessages`。两套持久化路径（`mutableMessages` 全量数组 vs 增量切片）未来如何合并？[`useLogMessages.ts:23`](../../../claude-code-main/src/hooks/useLogMessages.ts#L23) 的注释暗示增量切片依赖「只传新尾巴」的假设。
5. `applyToolResultBudget` 的 `contentReplacementState` 只在 `querySource` 以 `agent:`/`repl_main_thread` 开头时持久化（[`src/query.ts:373`](../../../claude-code-main/src/query.ts#L373) 附近）。`sdk` 路径的替换记录不落盘，resume 后同一个 tool_result 可能被重新替换成不同长度，是否会让 prompt cache 前缀漂移？
6. `sessionMemoryCompact` 在压缩后清空 `lastSummarizedMessageId`，resume 场景把 `lastSummarizedIndex` 设为 `messages.length - 1`（即本轮不保留任何消息）。这个降级是否会让刚恢复的会话立刻再次触发压缩？
7. `collapseOwnsIt` 的判据是「collapse 启用 且 autocompact 启用」。若两者都启用但 collapse 内部失效（staged 队列空/陈旧），413 恢复路径先 drain、再 reactive compact；如果 reactive compact 也被编译掉，是否只剩 #6 `prompt_too_long` 这一个出口？
8. `recordTranscript` 用 `getSessionMessages(sessionId)` 做去重，等于每条消息都要拿全量集合。`MAX_TRANSCRIPT_READ_BYTES = 50MB` 的注释说长会话可能到几 GB —— 去重集合的构建成本与正确性在超长会话下如何权衡？
9. `querySource` 的字面量集合无法枚举（`src/constants/querySource.ts` 缺失，21 个文件 import 它）。`shouldAutoCompact` 对 `marble_origami` 的豁免、`microCompact` 对 `repl_main_thread:outputStyle:*` 的 `startsWith` 匹配，说明这个类型仍在演化。是否有第三处按字符串前缀判断的地方被漏掉？
10. `isSessionPersistenceDisabled` 为真时 `submitMessage` 完全不写 transcript，但 `recordContentReplacement` 仍可能被调用（它走 `getProject()`，不检查这个开关）。两者语义是否需要对齐？
