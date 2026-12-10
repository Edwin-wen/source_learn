---
doc_id: FLOW-05
title: Bash 工具与命令安全
owner: flow-bash
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/tools/BashTool/ 全部：BashTool.tsx 的 schema/契约/runShellCommand 生成器、bashPermissions.ts 的判定阶梯与规则匹配、bashSecurity.ts 的 legacy 校验器组、readOnlyValidation.ts 的只读判定、pathValidation.ts 的路径与重定向约束、bashCommandHelpers.ts 的管道分段、destructiveCommandWarning.ts、modeValidation.ts、sedValidation.ts、commandSemantics.ts、commentLabel.ts、shouldUseSandbox.ts"
  - "src/utils/bash/ 全部：bashParser.ts（4436 行纯 TS 词法/语法）、parser.ts 的门面、ast.ts（2679 行结构提取 walker）、treeSitterAnalysis.ts、heredoc.ts、commands.ts 的 splitCommand_DEPRECATED、ParsedCommand.ts、prefix.ts、registry.ts、specs/、shellQuote.ts、shellQuoting.ts、ShellSnapshot.ts、bashPipeCommand.ts"
  - "src/utils/shell/：readOnlyCommandValidation.ts（GIT/gh/docker/rg/pyright 的 flag 允许表）、bashProvider.ts、outputLimits.ts、prefix.ts、shellProvider.ts"
  - "执行侧：src/utils/Shell.ts、ShellCommand.ts、src/utils/task/TaskOutput.ts、diskOutput.ts、src/tasks/LocalShellTask/"
  - "只读静态推演三条复合命令的解析结果与判定路径（不执行）"
scope_out:
  - "通用权限流水线本身（hasPermissionsToUseTool / useCanUseTool / PermissionUpdate 落盘）属 FLOW-04，本文只讲 Bash 专属入口与返回值"
  - "PowerShellTool 的对应实现只做一句话对照，不展开"
  - "沙箱实现本体（SandboxManager.wrapWithSandbox 的 bwrap/seatbelt 细节）未展开，只描述 shouldUseSandbox 的判定"
  - "Ink 渲染与样式（BashPermissionRequest / BashToolResultMessage 的视觉层）属 FLOW-09"
  - "MCP 工具、Agent 工具、File 工具的权限与执行（FLOW-06/FLOW-07）"
entry_anchor: "BashTool @ src/tools/BashTool/BashTool.tsx:420"
exit_anchor: "parseForSecurity @ src/utils/bash/ast.ts:381"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-PERM-TO-BASH"
    from: "toolPermissionResult = await tool.checkPermissions @ src/utils/permissions/permissions.ts:1216"
    to:   "bashToolHasPermission @ src/tools/BashTool/bashPermissions.ts:1663"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BASH-TO-PERM"
    from: "buildPendingClassifierCheck @ src/tools/BashTool/bashPermissions.ts:1459"
    to:   "pendingClassifierCheck @ src/hooks/useCanUseTool.tsx:99"
unverifiable:
  - "依赖版本（无 package.json、无 lockfile）：zod v4、lodash-es、shell-quote、tree-kill、execa、@withfig/autocomplete 的实际版本与行为契约只能读调用点"
  - "演化史（无 git）：`_DEPRECATED` 后缀何时引入、TREE_SITTER_BASH 何时从 ant-only 放开，均无法从本树确认"
  - "缺失模块（见 _missing-modules.md，75 项）：`src/types/message.ts` 被 180 个文件 import（本次 grep 实测；总控清单记为 182），本文的 AssistantMessage 只用于 `parentMessage.uuid`（fileHistoryTrackEdit 入参），属 inferred"
  - "`feature('XXX')` 在外部构建里的实际取值：TREE_SITTER_BASH / TREE_SITTER_BASH_SHADOW / BASH_CLASSIFIER / MONITOR_TOOL / TRANSCRIPT_CLASSIFIER / KAIROS / COMMIT_ATTRIBUTION 只读到调用点，读不到编译期常量集合"
  - "tree-sitter 原生绑定本体不在本树：parser.ts 一律 `await import('./parser.js')`，bashParser.ts 的注释自称 “Pure-TypeScript bash parser producing tree-sitter-bash-compatible ASTs”，二者谁是生产实现由 feature 决定，但 feature 值不可见，因此只能按代码路径（而非线上行为）描述"
  - "GrowthBook gate 的线上取值：tengu_birch_trellis（shadow killswitch）、tengu_destructive_command_warning、tengu_sandbox_disabled_commands"
  - "shell 快照内容随用户 .bashrc/.zshrc 而变，本文只描述生成脚本的结构，不描述任何具体用户环境"
open_questions:
  - "本树不是 git 仓库，无法回答「为什么 `bashCommandIsSafeAsync_DEPRECATED` 还叫 _DEPRECATED 却仍是生产路径」「stripWrappersFromArgv 的两份实现为何长期并存」这类演化问题。函数注释只给了 @deprecated 的**语义**理由（tree-sitter 不可用时才用），没有给命名保留的理由。"
  - "bashPermissions.ts:678 的 `stripWrappersFromArgv` 被 pathValidation.ts:1155 的注释明确称为 DEAD CODE（无生产消费者），但同一注释说删掉会让 Bun 的 `feature('BASH_CLASSIFIER')` DCE 失效。这是构建工具约束反向决定源码结构，本树无 build 配置可复核该断言。"
  - "bashPermissions.ts:88 `const bashCommandIsSafeAsync = bashCommandIsSafeAsync_DEPRECATED` 是一层纯别名。为何要绕一层（而不是直接改名）本树无注释说明。"
  - "BashTool 把 `timeout || getDefaultTimeoutMs()` 直接交给 exec（BashTool.tsx:860），并未像 PowerShellTool 那样 `Math.min(..., getMaxTimeoutMs())`（PowerShellTool.tsx:698）。schema 描述里写的 “max” 是否只是提示、超过 10 分钟后实际以调用方给的值为准，本树只能确认代码不 clamp，无法确认这是有意还是遗漏。"
  - "CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK 一处开关同时短路四处：AST 权威解析（bashPermissions.ts:1679）、legacy misparsing gate（:2087）、`checkCommandAndSuggestRules` 的第 3 步（:1219）、逐子命令 re-check（:2346）。关掉后只剩规则匹配、路径约束与只读判定，是否有第二道兜底在本树看不到测试文件，无法验证。"
  - "`parseForSecurityFromAst` 的 pre-check 只覆盖 control char / Unicode 空白 / 反斜杠空白 / zsh ~[ 与 =cmd / 引号内花括号。tree-sitter 与 bash 的其它潜在 differential 是否还有未覆盖项，代码注释自称「known differentials」，无枚举清单可核对。"
  - "checkSemantics 的 wrapper 剥离（timeout/nice/stdbuf/env/time/nohup）与 bashPermissions 的 SAFE_WRAPPER_PATTERNS、pathValidation 的 stripWrappersFromArgv 是三份「保持同步」的实现（三处注释互指）。本树没有测试，无法验证三者当前是否完全一致。"
  - "示例剖析里的树形状（redirected_statement 包裹 pipeline / heredoc_redirect 作为 redirected_statement 子节点）依据 bashParser.ts 的构造代码与 ast.ts 的分支推断；由于无法运行解析器，具体节点嵌套顺序属静态推断，未做运行时校验。"
  - "readOnlyValidation.ts 的 `bashCommandIsSafe_DEPRECATED` 同步调用（:1894、:1971）在依赖 tree-sitter 的分析里是同步/异步混用：`BashTool.isReadOnly` 本身是同步契约，因此只读判定永远走 legacy 校验器而非 AST。这是否会与 AST 路径的 too-complex 结论产生分歧，本树无测试可证。"
  - "src/components/permissions/BashPermissionRequest/BashPermissionRequest.tsx 在 TREE_SITTER_BASH 关闭时用 getSimpleCommandPrefix/getFirstWordPrefix 做同步前缀猜测，注释称外部构建下异步 refinement 恒为空。这条 UI 侧行为只在 FLOW-09 展开，本文只记录接口。"
  - "§3.12 例 C 里 `tee out.txt` 的最终结论依赖用户规则：`tee` 既不在只读名单也不在 COMMAND_ALLOWLIST，无 settings 时无法给出唯一答案。"
---

# FLOW-05 Bash 工具与命令安全

## 1. 一句话总览

一段 shell 字符串进入 `BashTool` 后，先被**纯 TypeScript 词法器/语法器**（`bashParser.ts`，由 `feature('TREE_SITTER_BASH')` 决定是否启用；本树同时存在一条 legacy regex/shell-quote 路径）解析成树，再由 `parseForSecurity`（[ast.ts:381](../../../claude-code-main/src/utils/bash/ast.ts#L381)）用一个**显式 allowlist 的树 walker** 拍平成 `SimpleCommand[]`（argv + envVars + redirects + text），任何不在 allowlist 里的节点类型让整条命令变成 `too-complex`（fail-closed，直接送权限弹窗）；`bashToolHasPermission`（[bashPermissions.ts:1663](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663)）随后按「AST 结果 → 沙箱自动放行 → 精确规则 → 分类器 → 运算符/管道分段 → legacy misparsing 闸门 → 子命令拆分 → 逐子命令规则+路径约束 → 重定向路径」这条固定顺序算 allow/deny/ask；`allow` 之后 `BashTool.call`（[BashTool.tsx:624](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L624)）用 `exec`（[Shell.ts:181](../../../claude-code-main/src/utils/Shell.ts#L181)）拼出 `source <snapshot> && … && eval '<quoted>' && pwd -P >| <file>`，以 `detached` 子进程写文件 fd 的方式执行，stdout/stderr 合并落到 `TaskOutput` 的磁盘文件，回读时只取前 `BASH_MAX_OUTPUT_LENGTH`（默认 30 000）字节，超出部分转存 `tool-results/` 并在 tool_result 里换成 `<persisted-output>` 预览；`run_in_background: true` 则把同一个 `ShellCommand` 交给 `spawnShellTask` 注册成 `local_bash` 任务，命令结束时以 `<task-notification>` 入队通知模型，模型再用 `TaskOutput` 工具或 Read 读输出文件。

必答问题的落点：Q1→§3.1，Q2→§3.2/§3.3，Q3→§3.3/§5，Q4→§3.5（含 `_DEPRECATED` 命名解释），Q5→§3.5/§3.7，Q6→§3.7，Q7→§3.6，Q8→§3.9，Q9→§3.10，Q10→§3.11，示例→§3.12。

## 2. 时序图

### 2.1 权限判定（谁在什么顺序上否决）

```mermaid
sequenceDiagram
    autonumber
    participant TP as hasPermissionsToUseTool<br/>(FLOW-04)
    participant BT as BashTool.checkPermissions
    participant BP as bashToolHasPermission
    participant AST as parseForSecurityFromAst
    participant SEM as checkSemantics
    participant OP as checkCommandOperatorPermissions
    participant SPL as splitCommand / astSubcommands
    participant SUB as bashToolCheckPermission
    participant PATH as checkPathConstraints
    participant RO as checkReadOnlyConstraints
    participant SEC as bashCommandIsSafeAsync_DEPRECATED

    TP->>BT: tool.checkPermissions(parsedInput, context)
    BT->>BP: bashToolHasPermission(input, context)
    BP->>AST: parseCommandRaw(command) → parseForSecurityFromAst
    AST-->>BP: {kind:'simple'|'too-complex'|'parse-unavailable'}
    alt kind === 'too-complex'
        BP->>BP: checkEarlyExitDeny（精确规则 → 前缀 deny）
        alt earlyExit !== null
            BP-->>TP: 直接返回 earlyExit（deny / ask / allow）
        else 无规则命中
            BP-->>TP: ask（reason = astResult.reason）
        end
    else kind === 'simple'
        BP->>SEM: checkSemantics(commands)
        SEM-->>BP: {ok:true} → 继续走下面的通用阶梯
        SEM-->>BP: {ok:false, reason}
        BP->>BP: checkSemanticsDeny（逐 SimpleCommand.text 前缀 deny）
        BP-->>TP: 命中 deny 则 deny，否则 ask（reason = sem.reason）
    else kind === 'parse-unavailable'
        BP->>BP: tryParseShellCommand 预检（解析失败即 ask）
    end
    BP->>BP: checkSandboxAutoAllow（沙箱 + autoAllow 才走）
    BP->>BP: bashToolCheckExactMatchPermission
    BP->>OP: checkCommandOperatorPermissions(astRoot)
    OP->>OP: compoundStructure.hasSubshell/hasCommandGroup
    OP->>SEC: 只为取更具体的 message
    OP->>SUB: segmentedCommandPermissionResult → 逐 pipe 段递归
    BP->>SEC: legacy misparsing gate（仅 astSubcommands === null）
    BP->>SPL: astSubcommands ?? splitCommand_DEPRECATED
    BP->>BP: 子命令数 > 50 → ask；cd 数 > 1 → ask；cd 且 git → ask
    loop 每个子命令
        BP->>SUB: bashToolCheckPermission({command}, ctx, hasCd, astCommand)
        SUB->>PATH: checkPathConstraints（带 astCommand.redirects/argv）
        SUB->>RO: BashTool.isReadOnly → checkReadOnlyConstraints
    end
    BP->>PATH: checkPathConstraints(原始命令, astRedirects, astCommands)
    BP-->>TP: allow / deny / ask + suggestions
```

### 2.2 执行与回读

```mermaid
sequenceDiagram
    autonumber
    participant BT as BashTool.call
    participant RSC as runShellCommand
    participant EX as exec
    participant BP2 as createBashShellProvider
    participant SS as createAndSaveSnapshot
    participant SC as ShellCommandImpl
    participant TO as TaskOutput
    participant LS as spawnShellTask
    participant MQ as enqueuePendingNotification

    BT->>RSC: runShellCommand({input, abortController, ...})
    RSC->>EX: exec(command, signal, 'bash', {timeout, onProgress, shouldUseSandbox, shouldAutoBackground})
    EX->>BP2: buildExecCommand(command, {id, sandboxTmpDir, useSandbox})
    BP2->>SS: createAndSaveSnapshot(shellPath)（模块级 Promise，会话内一次）
    SS-->>BP2: snapshot 路径 或 undefined
    BP2-->>EX: "source <snap> || true && <sessionEnv> && shopt -u extglob && eval '<cmd>' && pwd -P >| <cwdFile>"
    EX->>SC: spawn(...) → wrapSpawn(child, signal, timeout, taskOutput, shouldAutoBackground)
    alt run_in_background === true
        RSC->>LS: spawnShellTask({command, shellCommand, toolUseId, agentId})
        LS->>SC: shellCommand.background(taskId)（清 foreground timeout，起 size watchdog）
        RSC-->>BT: {code:0, backgroundTaskId}
        SC-->>LS: result.then(...) → enqueueShellNotification
        LS->>MQ: <task-notification><task-id/><output-file/><status/><summary/>
    else 前台
        RSC->>TO: startPolling(taskId)
        loop 每秒 tick 或 result 先到
            RSC-->>BT: yield {type:'progress', output, fullOutput, totalLines}
        end
        RSC-->>BT: ExecResult{stdout, stderr, code, interrupted, outputFilePath?}
    end
    BT->>BT: interpretCommandResult / EndTruncatingAccumulator / 持久化大输出
    BT-->>BT: mapToolResultToToolResultBlockParam → tool_result 文本
```

## 3. 分阶段正文

### 3.1 输入 schema 与工具契约

**做什么**
`BashTool` 用 `buildTool`（Tool.ts）声明，`name: 'Bash'`（`BASH_TOOL_NAME`），`maxResultSizeChars: 30_000`（[BashTool.tsx:424](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L424)，tool result 外置阈值）。模型可见字段由 `fullInputSchema`（:227）用 `z.strictObject` 定义，再由 `inputSchema`（:254）做**两处 `.omit()`** 得到最终暴露面：

| 字段 | 类型 | 用途 |
| --- | --- | --- |
| `command` | `string`（必填） | 交给解析与执行的全部 shell 文本 |
| `timeout` | `semanticNumber(z.number().optional())` | 毫秒；`runShellCommand` 里 `timeout || getDefaultTimeoutMs()`，默认 120 000、schema 描述写 max 600 000（来自 utils/timeouts.ts） |
| `description` | `string`（可选） | 主动语态一句话描述；用于 UI 标签、后台任务摘要、`getToolUseSummary`/`getActivityDescription` |
| `run_in_background` | `semanticBoolean(z.boolean().optional())` | 为 true 时**不等待**，直接 spawn 后台任务并返回 taskId |
| `dangerouslyDisableSandbox` | `semanticBoolean(...)` | 仅在 `SandboxManager.areUnsandboxedCommandsAllowed()` 为真时才真的关闭沙箱（[shouldUseSandbox.ts:130](../../../claude-code-main/src/tools/BashTool/shouldUseSandbox.ts#L130)） |
| `_simulatedSedEdit` | `z.object({filePath,newContent}).optional()` | **内部字段，永远 omit**：SedEditPermissionRequest 在用户批准预览后回填，直接落盘代替执行 sed |

`.omit()` 的两个理由都写在 :249-255 的注释里：`_simulatedSedEdit` 若暴露，「模型可以把一条无害命令和一个任意文件写配对，绕过权限检查与沙箱」；`run_in_background` 则在 `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` 为真时（`isBackgroundTasksDisabled`，:224，**模块加载期常量**）一并 omit。`BashToolInput` 类型刻意用 `fullInputSchema` 推导，好让内部代码仍能处理被 omit 的字段。

受 feature/gate 控制的还有三处：`validateInput`（:523）在 `feature('MONITOR_TOOL')` 且非后台时，用 `detectBlockedSleepPattern`（:322）拦掉 `sleep N`（N≥2）并提示改用后台或 Monitor（`errorCode: 10`）；`userFacingName` 在 `CLAUDE_CODE_BASH_SANDBOX_SHOW_INDICATOR` 且 `shouldUseSandbox` 时显示 `SandboxedBash`；`isConcurrencySafe` 直接复用 `isReadOnly`（:437→`checkReadOnlyConstraints`）。

**关键锚点**
[`BashTool @ src/tools/BashTool/BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420)、[`fullInputSchema @ src/tools/BashTool/BashTool.tsx:227`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L227)、[`inputSchema @ src/tools/BashTool/BashTool.tsx:254`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L254)、[`run_in_background @ src/tools/BashTool/BashTool.tsx:241`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L241)、[`maxResultSizeChars @ src/tools/BashTool/BashTool.tsx:424`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L424)、[`isReadOnly @ src/tools/BashTool/BashTool.tsx:437`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L437)、[`validateInput @ src/tools/BashTool/BashTool.tsx:523`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L523)、[`checkPermissions @ src/tools/BashTool/BashTool.tsx:539`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L539)。

**为什么这么设计**
schema 是**唯一**能被模型看到的输入声明面，所以「安全相关但不应由模型填写」的字段必须用 `.omit()` 从声明面移除，而不是靠运行时校验——注释明确说暴露 `_simulatedSedEdit` 等于给出绕过通道。`run_in_background` 的条件 omit 是因为后台任务能力被环境变量整体关掉时，让模型看见一个永不生效的字段只会产生无效调用。`timeout`/`run_in_background` 用 `semanticNumber`/`semanticBoolean` 而非 `z.coerce`，注释解释了原因：模型偶尔把布尔/数字写成字符串，`z.coerce.boolean()` 会把 `"false"` 变成 `true`。

**常见误解**
- 「`maxResultSizeChars: 30_000` 是命令输出上限」——不是。它是 **tool result 外置阈值**（超过就把结果整体转存并给模型换成引用）；命令输出本身的截断另有 `BASH_MAX_OUTPUT_LENGTH`（默认 30 000、上限 150 000 字符，[outputLimits.ts:6](../../../claude-code-main/src/utils/shell/outputLimits.ts#L6)）与磁盘 5 GB 上限（`MAX_TASK_OUTPUT_BYTES`），三个数彼此独立。
- 「`dangerouslyDisableSandbox: true` 一定关沙箱」——不成立，必须先满足 `areUnsandboxedCommandsAllowed()`。
- 「`timeout` 会被 10 分钟上限夹住」——BashTool 不做 clamp（直接 `timeout || getDefaultTimeoutMs()`）；只有 PowerShellTool 做 `Math.min(..., getMaxTimeoutMs())`。见 open_questions。

### 3.2 第一层：词法 + 语法（把字符串变成树）

**做什么**
`parser.ts` 是对外的门面：`ensureInitialized` 依据 `feature('TREE_SITTER_BASH') || feature('TREE_SITTER_BASH_SHADOW')` 决定是否 `await ensureParserInitialized()`；`parseCommand` / `parseCommandRaw` 在该 feature 关闭时**直接返回 null**（Bun DCE 掉 import）。`parseCommandRaw`（[parser.ts:104](../../../claude-code-main/src/utils/bash/parser.ts#L104)）是安全路径用的瘦入口：不做 `findCommandNode`/`extractEnvVars`，省一次树遍历。三种返回值被刻意区分：`Node`（成功）、`null`（模块没加载/空/超长）、`PARSE_ABORTED`（模块加载了但超时/节点预算/Rust panic）。

超长与预算上限：`MAX_COMMAND_LENGTH = 10000`（[parser.ts:19](../../../claude-code-main/src/utils/bash/parser.ts#L19)）在门面处截断；`bashParser.ts` 内部 `PARSE_TIMEOUT_MS = 50`（:29）与 `MAX_NODES = 50_000`（:32）是真正的资源闸门。`bashParser.ts` 的文件头自称 “Pure-TypeScript bash parser producing tree-sitter-bash-compatible ASTs”，`TsNode` 的 `startIndex/endIndex` 是 **UTF-8 字节偏移**而非 JS 字符索引——这一点在 `ParsedCommand.ts` 里用 `Buffer.subarray` 切片来兜住多字节字符。

**关键锚点**
[`parseCommandRaw @ src/utils/bash/parser.ts:104`](../../../claude-code-main/src/utils/bash/parser.ts#L104)、[`PARSE_ABORTED @ src/utils/bash/parser.ts:93`](../../../claude-code-main/src/utils/bash/parser.ts#L93)、[`ensureParserInitialized @ src/utils/bash/bashParser.ts:39`](../../../claude-code-main/src/utils/bash/bashParser.ts#L39)、[`PARSE_TIMEOUT_MS @ src/utils/bash/bashParser.ts:29`](../../../claude-code-main/src/utils/bash/bashParser.ts#L29)、[`buildParsedCommandFromRoot @ src/utils/bash/ParsedCommand.ts:255`](../../../claude-code-main/src/utils/bash/ParsedCommand.ts#L255)。

**为什么这么设计**
注释给出的核心理由是**解析器差分（parser differential）**：正则和 `shell-quote` 对 bash 的边界情况建模不完整，攻击者只要找到一处「我们看见的 token 和 bash 实际执行的 token 不一样」就能绕过所有基于字符串的校验。`ast.ts` 文件头把这件事写成设计原则：「Instead of detecting parser differentials one-by-one, we parse with tree-sitter-bash and walk the tree with an EXPLICIT allowlist of node types」；并且补了一句边界声明：「This is NOT a sandbox. It does not prevent dangerous commands from running. It answers exactly one question: Can we produce a trustworthy argv[]」。`PARSE_ABORTED` 之所以要从 `null` 里拆出来，注释给了具体攻击：`(( a[0][0]... ))` 约 2800 层下标能在 10 000 字符限制内打满 50 ms 预算；若把它折叠成 `null`（=模块不可用）就会退回 legacy 路径，而 legacy 路径**缺少 `EVAL_LIKE_BUILTINS`**，`trap`/`enable`/`hash` 会漏过 `Bash(*)`。

**常见误解**
- 「用正则检查危险字符串就够了」——代码里有整整一组注释在反驳这个：`splitCommand` 会把 CR 折成空格（`validateCarriageReturn`）、`shell-quote` 在单引号内把 `\` 当转义（`hasShellQuoteSingleQuoteBug`）、`stripCommentLines` 逐行处理会吃掉引号内换行后的内容（`NEWLINE_HASH_RE`）。所以 `checkReadOnlyConstraints` 与 `checkPathConstraints` 在拿到 AST 后都优先用 `astCommand.argv` / `astRedirects`，注释直接说这是为了绕开 shell-quote 的单引号 bug。
- 「超长命令会被执行」——超过 `MAX_COMMAND_LENGTH` 时 `parseCommand` 返回 null，上层按 `parse-unavailable` 处理，走 legacy 预检，不是放行。
- 「`.js` 后缀说明文件缺失」——`from './x.js'` 指向 `src/x.ts`，本仓库全部 import 都是这个形态。

### 3.3 第二层：结构提取 `parseForSecurity`

**做什么**
`parseForSecurity`（[ast.ts:381](../../../claude-code-main/src/utils/bash/ast.ts#L381)）先短路空串，再 `parseCommandRaw`，`PARSE_ABORTED` 直接变成 `too-complex`（reason 写 “Parser aborted (timeout or resource limit) — possible adversarial input”），否则进 `parseForSecurityFromAst`（:400）。

`parseForSecurityFromAst` 分两步。**预检**（在 tree-sitter 之前，针对已知 differential）：控制字符 `CONTROL_CHAR_RE`、Unicode 空白、反斜杠转义空白、zsh `~[`、zsh `=cmd`、以及「引号内出现花括号」的混淆形态（先用 `maskBracesInQuotedContexts` 屏蔽引号内容再匹配）。任何一条命中即 `too-complex`。**再走树**：`walkProgram`（:460）→ `collectCommands`（:482）→ `walkCommand`（:1237）/ `walkRedirectedStatement`（:1017）/ `walkFileRedirect`（:1071）/ `walkHeredocRedirect`（:1143）/ `walkArgument`（:1399）/ `walkString`（:1508）/ `walkVariableAssignment`（:1777）。任何未显式处理的子节点类型都落到 `tooComplex(node)`（:2033），reason 分三类：`Parse error`（ERROR 节点）、`Contains <type>`（在 `DANGEROUS_TYPES` 里）、`Unhandled node type: <type>`。

walk 过程中有三类「不 fail 而是继续」的工程妥协，都带 SECURITY 注释：
- **命令替换**：`$(...)` 内部命令被 `collectCommandSubstitution`（:1374）递归抽出，作为**额外子命令**追加到 `commands[]`，外层 argv 拿占位符 `__CMDSUB_OUTPUT__`；唯一例外是 `$(cat <<'EOF' … EOF)`（`extractSafeCatHeredoc`，:1721），它的 heredoc body 是字面量，body 单行时**直接进 argv**（注释说明：早前把 body 丢掉导致 `rm "$(cat <<'EOF'\n/etc/passwd\nEOF)"` 的 argv 变成 `['rm','']`，路径校验把空串解析成 cwd 从而放行）。
- **变量**：`varScope` 跟踪 `VAR=value`；静态字面量**返回真实值**（`VAR=/etc && rm $VAR` → argv 含 `/etc`，路径校验能拦住）；含占位符或来自 `$()` 的值只在字符串内允许（`__TRACKED_VAR__`），裸用时 `too-complex`。`||`、`|`、`|&`、`&` 会重置 scope（否则 `true || FLAG=--dry-run && cmd $FLAG` 会让我们看到带了 `--dry-run` 的 argv 而 bash 不带）。
- **`declaration_command` / `variable_assignment`**：`export FOO=bar` 会作为一条 `argv[0]='export'` 的命令入列（好让 `Bash(export:*)` 能匹配）；裸 `VAR=x` 不入列（惰性）。`declare -n/-i/-a/-A` 和带下标的 positional 直接 `too-complex`，理由是下标里会算术求值 `$(cmd)`。

**关键锚点**
[`parseForSecurity @ src/utils/bash/ast.ts:381`](../../../claude-code-main/src/utils/bash/ast.ts#L381)、[`parseForSecurityFromAst @ src/utils/bash/ast.ts:400`](../../../claude-code-main/src/utils/bash/ast.ts#L400)、[`walkProgram @ src/utils/bash/ast.ts:460`](../../../claude-code-main/src/utils/bash/ast.ts#L460)、[`walkCommand @ src/utils/bash/ast.ts:1237`](../../../claude-code-main/src/utils/bash/ast.ts#L1237)、[`walkRedirectedStatement @ src/utils/bash/ast.ts:1017`](../../../claude-code-main/src/utils/bash/ast.ts#L1017)、[`walkHeredocRedirect @ src/utils/bash/ast.ts:1143`](../../../claude-code-main/src/utils/bash/ast.ts#L1143)、[`extractSafeCatHeredoc @ src/utils/bash/ast.ts:1721`](../../../claude-code-main/src/utils/bash/ast.ts#L1721)。

**为什么这么设计**
注释反复出现的句式是「fail closed」：不理解的节点 → `too-complex` → 交给权限弹窗，而不是猜测。另一条贯穿全文件的原则是 **allowlist 而非 blocklist**，[`ast.ts:1860`](../../../claude-code-main/src/utils/bash/ast.ts#L1860) 那段注释写得很直白：「ALLOWLIST, not blocklist. 5 rounds of bypass patches taught us that a value-dependent blocklist is structurally fragile」，并举了 `PS4` 的三个反例（`+=` 的有效值计算、bash 的 prompt 转义 `\044` 会在 trace 时变 `$(id)`、`for` 循环直接赋 `PS4` 绕过 `walkVariableAssignment`）。因此 `PS4` 的值被限制在 `[A-Za-z0-9 _+:./=[\]-]` 加 `${VAR}` 引用。

**常见误解**
- 「`too-complex` 等于拒绝」——不是。它等于 **ask**：代码先跑 `checkEarlyExitDeny`（精确 deny/ask，再前缀 deny），只有没有 deny 命中时才返回 ask。注释强调「don't downgrade deny to ask」。
- 「`$()` 一律拒绝」——不是。字符串内的 `$()` 会被递归抽出成额外子命令，外层只放占位符；裸的 `$()`（如 `cd $(echo /etc)`）才保持 `too-complex`，因为占位符会让路径校验看不到真实路径。
- 「heredoc 一律拒绝」——只有**未加引号定界符**的 heredoc 被拒（`walkHeredocRedirect`），因为 bash 会对 body 做完整展开；`<<'EOF'` 的 body 是字面量，允许。

### 3.4 第三层：语义校验 `checkSemantics`

**做什么**
`checkSemantics`（[ast.ts:2213](../../../claude-code-main/src/utils/bash/ast.ts#L2213)）在 AST 已经给出干净 argv 之后，再按**名字和参数内容**做一遍检查（这些命令 tokenize 完全正常，但语义上危险）。它先剥离 wrapper（`time`/`nohup`/`timeout N`/`nice -n N`/`stdbuf`/`env`），对每个 wrapper 的未知 flag **fail closed**（`timeout -k 5 10 eval …` 这类曾有 SAST 报告）。然后逐命令检查：空 argv[0]、argv[0] 是占位符、argv[0] 以 `-`/`|`/`&` 开头（fragment）、`SUBSCRIPT_EVAL_FLAGS` 里那些会在 NAME 位置算术求值下标的 builtin（`printf -v`、`test -v` 等）、`jq` 的 `system()` 与 `-f/--rawfile/--slurpfile/-L`、`ZSH_DANGEROUS_BUILTINS`（:2060，`zmodload`/`zpty`/`zf_*` 等）、`EVAL_LIKE_BUILTINS`（:2086，`eval`/`source`/`.`/`exec`/`command`/`builtin`/`fc`/`coproc`/`noglob`/`nocorrect`/`trap`/`enable`/`mapfile`/`readarray`/`hash`/`bind`/`complete`/`compgen`/`alias`/`let`）、`/proc/*/environ` 访问（argv 与 redirect target 都查）、以及 argv/envVar value/redirect target 里「换行 + `#`」的 `NEWLINE_HASH_RE`。

`EVAL_LIKE_BUILTINS` 里有三个白名单例外，写得很细：`command -v/-V`（只打印路径）、`fc -l/-ln`（列历史）、`compgen -c/-f/-v`（只列补全）放行；而 `compgen -C/-F/-W` 会立即执行。

**关键锚点**
[`checkSemantics @ src/utils/bash/ast.ts:2213`](../../../claude-code-main/src/utils/bash/ast.ts#L2213)、[`EVAL_LIKE_BUILTINS @ src/utils/bash/ast.ts:2086`](../../../claude-code-main/src/utils/bash/ast.ts#L2086)、[`checkSemanticsDeny @ src/tools/BashTool/bashPermissions.ts:1431`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1431)。

**为什么这么设计**
这一层存在的理由是「argv 干净 ≠ 命令安全」：`eval "rm -rf /"` 的 argv 是 `['eval','rm -rf /']`，任何按 flag 允许表校验的逻辑都看不出问题，但它执行字符串。同理 `trap 'cmd' EXIT` 在每次 BashTool 调用结束时都会触发，是**必然执行**。`checkSemanticsDeny` 之所以要额外逐 `SimpleCommand.text` 查前缀 deny，注释给了具体理由：`filterRulesByContentsMatchingInput` 对复合命令有「prefix 规则不匹配 compound」的保护（防 `Bash(cd:*)` 匹配 `cd x && python evil.py`），这条保护会让 `Bash(eval:*)` 匹配不到 `echo foo | eval rm`，所以改用每个 `SimpleCommand.text`（天然单命令）再查一次。

**常见误解**
- 「`checkSemantics` 是 AST 层的一部分，属于解析」——它是独立的语义层，只在 `kind === 'simple'` 时运行；`too-complex` 分支不会跑它。
- 「`bashCommandIsSafeAsync_DEPRECATED` 才是安全判定的主力」——在 AST 可用时它被三处 `astSubcommands === null` 的条件挡在外面（:2003、:2086、:2345；另 :2163 处是子命令数上限的判断），只在 legacy 路径上跑。见 §3.5。

### 3.5 安全判定顺序与 `_DEPRECATED` 新旧路径

**做什么**
`bashToolHasPermission`（[bashPermissions.ts:1663](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663)）的判定顺序（按代码出现顺序，编号取自注释或插入位置）：

| 序 | 步骤 | 命中结果 |
| --- | --- | --- |
| 0 | AST 解析（`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 可整体关闭；`feature('TREE_SITTER_BASH_SHADOW')` 时先记 `tengu_tree_sitter_shadow` 再强制降级为 `parse-unavailable`） | — |
| 0a | `kind === 'too-complex'` → `checkEarlyExitDeny` | 精确 deny/ask/allow；否则前缀 deny；否则 **ask** |
| 0b | `kind === 'simple'` → `checkSemantics` 失败 → `checkSemanticsDeny` | 同上，否则 **ask** |
| 0c | `kind === 'parse-unavailable'` → `tryParseShellCommand` | 解析失败 **ask** |
| 1 | 沙箱自动放行 `checkSandboxAutoAllow`（需 sandboxing + `isAutoAllowBashIfSandboxed` + `shouldUseSandbox`） | deny/ask/allow |
| 2 | 精确匹配 `bashToolCheckExactMatchPermission`（:991） | deny 立即返回；ask/allow 先记住 |
| 3 | 分类器 prompt 规则（`isClassifierPermissionsEnabled()`；本树 stub 恒 false） | deny / ask |
| 4 | 运算符/管道 `checkCommandOperatorPermissions`（[bashCommandHelpers.ts:181](../../../claude-code-main/src/tools/BashTool/bashCommandHelpers.ts#L181)） | 见下 |
| 5 | legacy misparsing gate（仅 `astSubcommands === null`） | **ask**（`isBashSecurityCheckForMisparsing`） |
| 6 | 子命令拆分 + 三个结构性否决 | ask（>50 子命令 / 多个 cd / cd+git） |
| 7 | 逐子命令 `bashToolCheckPermission`（:1050） | deny/ask/allow 收集 |
| 8 | 任一 deny → deny；否则对**原始命令**跑 `checkPathConstraints` | deny/ask |
| 9 | 单子命令走 `checkCommandAndSuggestRules`；多子命令汇总建议（截断到 5 条） | allow / ask |

第 4 步内部还有一层顺序：`parsed.getTreeSitterAnalysis()` 的 `compoundStructure.hasSubshell || hasCommandGroup` 为真时，用 `bashCommandIsSafeAsync_DEPRECATED` **只为取更具体的提示文案**，最终返回 ask 并说明「不使用 shell 运算符需要审批」；否则若 `getPipeSegments().length > 1`，逐段 `buildSegmentWithoutRedirections` 后交给 `segmentedCommandPermissionResult`（每段递归回 `bashToolHasPermission`），并且段内还有自己的两条否决：多 cd、跨段 cd+git。当分段结果为 `allow` 时，代码**仍会对原始命令**补跑一次 safety 检查与 `checkPathConstraints`，注释给的例子是 `echo 'x' | xargs printf '%s' >> /tmp/file`：重定向在分段时被剥掉，不补跑就会漏掉目标校验。

**`_DEPRECATED` 为什么还在用（新旧的差别）**
`bashSecurity.ts` 全文件只有 4 个 export：`stripSafeHeredocSubstitutions`（:521）、`hasSafeHeredocSubstitution`（:581）、`bashCommandIsSafe_DEPRECATED`（:2257）、`bashCommandIsSafeAsync_DEPRECATED`（:2426）。两个 `_DEPRECATED` 都带同一句注释：「Legacy regex/shell-quote path. Only used when tree-sitter is unavailable. The primary gate is parseForSecurity (ast.ts).」——注释给的是**语义**上的 deprecated（不再是主闸门），没有给命名保留的理由（无 git，见 open_questions）。

新旧差别的实际内容（对照两个函数体）：
- **相同**：控制字符检查、`hasShellQuoteSingleQuoteBug` 检查、`extractHeredocs({quotedOnly:true})` 剥离、`earlyValidators = [validateEmpty, validateIncompleteCommands, validateSafeCommandSubstitution, validateGitCommit]`、以及 19 个主校验器的**完全相同的列表与顺序**、`nonMisparsingValidators = {validateNewlines, validateRedirections}` 的「延后非误解析结果」策略。
- **不同**：async 版先 `ParsedCommand.parse(command)` 拿 `treeSitterAnalysis`；quote context 用 `extractQuoteContext`（tree-sitter 节点级：`raw_string` / `string` / `ansi_c_string` / 带引号的 `heredoc_redirect`）替代 `extractQuotedContent` 的逐字符 walker；`dangerousPatterns.hasHeredoc` 为真时跳过 divergence 对比（避免 heredoc 造成的假分歧）；两者 quote context 不一致时打 `tengu_tree_sitter_security_divergence`（`onDivergence` 回调存在时改为计数，注释 CC-643 说明逐条 logEvent 会读 `/proc/self/stat` 拖垮事件循环）。没有 tree-sitter 时 async 版**直接退化为** sync 版（`return bashCommandIsSafe_DEPRECATED(command)`）。
- **调用点**：[`bashPermissions.ts:88`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L88) 用 `const bashCommandIsSafeAsync = bashCommandIsSafeAsync_DEPRECATED` 起别名后在 :1221、:2004、:2089、:2102、:2356 使用；[`bashCommandHelpers.ts:225`](../../../claude-code-main/src/tools/BashTool/bashCommandHelpers.ts#L225) 是**唯一直接按原名**调用 `bashCommandIsSafeAsync_DEPRECATED` 的地方（只用来生成 ask 文案；注释 :224 逐字写着「Check if bashCommandIsSafe_DEPRECATED has a more specific message」）。`readOnlyValidation.ts` 因为是同步契约，两处调用点（:1894 查原始命令、:1971 查每个子命令）永远用 **sync** 版，且不经过任何 async 分支。

**关键锚点**
[`bashToolHasPermission @ src/tools/BashTool/bashPermissions.ts:1663`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663)、[`bashToolCheckExactMatchPermission @ src/tools/BashTool/bashPermissions.ts:991`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L991)、[`bashToolCheckPermission @ src/tools/BashTool/bashPermissions.ts:1050`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1050)、[`checkCommandAndSuggestRules @ src/tools/BashTool/bashPermissions.ts:1183`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1183)、[`bashCommandIsSafeAsync_DEPRECATED @ src/tools/BashTool/bashSecurity.ts:2426`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2426)、[`bashCommandIsSafe_DEPRECATED @ src/tools/BashTool/bashSecurity.ts:2257`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2257)、[`BASH_SECURITY_CHECK_IDS @ src/tools/BashTool/bashSecurity.ts:77`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L77)。

**为什么这么设计**
顺序里有两处**被注释显式记录的历史修复**，说明顺序本身就是安全属性：
1. deny/ask 规则必须**先于**路径约束（`bashToolCheckPermission` 第 2 步在 `checkPathConstraints` 之前）。注释：否则绝对路径出项目（如 `ls /home`）会先触发路径 ask，让 `Bash(ls:*)` deny 失效。
2. `MAX_SUBCOMMANDS_FOR_SECURITY_CHECK = 50`（:103）是为 CC-643：复合命令经 `splitCommand_DEPRECATED` 可能产生极长子命令数组，每条都要跑一次 parse + 约 20 个校验器 + logEvent，微任务链会饿死事件循环（strace 看到 `/proc/self/stat` 以 ~127 Hz 被读、没有 `epoll_wait`）；超过 50 直接 ask（「we can't prove safety, so we prompt」）。`MAX_SUGGESTED_RULES_FOR_COMPOUND = 5`（:110）是 GH#11380：一条命令建议 10+ 条规则只会变噪音，UI 文案也会退化成 “similar commands”。

第 5 步的 `isBashSecurityCheckForMisparsing` 标志（[types/permissions.ts:214](../../../claude-code-main/src/utils/permissions/permissions.ts#L214) 有专门字段注释）是一种**降级通道**：legacy 校验器区分「误解析风险」（必须提前拦，`Bash(...)` 精确 allow 仍可放行）与「普通 ask」（走标准权限流程）。注释说明为何 `validateRedirections`/`validateNewlines` 不在误解析集合里：`>` 和 LF 是 `splitCommand` 能正确处理、且日常极常见的模式。

**常见误解**
- 「`_DEPRECATED` 意味着死代码」——不是。它是 legacy 路径的唯一实现，在 `TREE_SITTER_BASH` 关闭（注释明说 external builds 就是这样）或解析失败时是**唯一**防线。
- 「AST 路径和 legacy 路径结论一致」——代码里有 `tengu_tree_sitter_shadow` 与 `tengu_tree_sitter_security_divergence` 两个事件专门度量「两者不一致」；shadow 模式的注释写明「Always force legacy — shadow mode is observational only」。
- 「AST 成功就跳过所有 legacy 校验器」——只跳过 misparsing 类（第 5 步）与 `checkCommandAndSuggestRules` 第 3 步，`checkSemantics` 与路径约束照跑。

### 3.6 前缀提取、规则匹配与复合命令拆分

**做什么**
命令字符串最终要落到 `Bash(<rule>)` 形式的规则上，三种形态由 `bashPermissionRule`（:364，转调 `parsePermissionRule`，[shellRuleMatching.ts:159](../../../claude-code-main/src/utils/permissions/shellRuleMatching.ts#L159)）解析：`exact`、`prefix`（`cmd:*`）、`wildcard`。匹配在 `filterRulesByContentsMatchingInput`（:778）里做，步骤是：

1. 用 `extractOutputRedirections` 去掉输出重定向（这样 `Bash(python:*)` 能匹配 `python x.py > out`，重定向目标另有 `checkPathConstraints` 把关）；
2. 对每个候选再生成 `stripSafeWrappers` 后的版本；
3. **仅 deny/ask 规则**额外做 `stripAllLeadingEnvVars`，并且与 `stripSafeWrappers` **反复迭代到不动点**，以覆盖 `nohup FOO=bar timeout 5 claude` 这种交错前缀；
4. prefix 模式下先算候选是否 compound（`splitCommand(cmd).length > 1`），**prefix 与 wildcard 规则都不允许匹配 compound**（deny/ask 用 `skipCompoundCheck: true` 豁免，否则 deny 能被 `&&` 绕过）；
5. prefix 规则要求词边界（`cmd === prefix` 或 `startsWith(prefix + ' ')`），并额外支持 `xargs <prefix>` 形态（让 `Bash(grep:*)` 匹配 `xargs grep`，同时 `xargs -n1 grep` 不匹配）。

三个「防绕过」工具的职责边界：
- `stripSafeWrappers`（:524）：只剥 **allowlist 内**的环境变量（`SAFE_ENV_VARS`，:378；ant 额外 `ANT_ONLY_SAFE_ENV_VARS`）与 wrapper（`timeout`/`time`/`nice`/`stdbuf`/`nohup`）。理由注释写明：allow 规则若也剥任意变量，`DOCKER_HOST=evil docker ps` 就能命中 `Bash(docker ps:*)`。它还分两阶段（先 env+comment，再 wrapper）——因为 wrapper 用 `execvp` 跑参数，`timeout 5 VAR=x cmd` 里的 `VAR=x` 是**命令**而非赋值（HackerOne #3543050）。
- `stripAllLeadingEnvVars`（:733）：**剥掉全部**前导 `VAR=val`，只给 deny/ask 与 `sandbox.excludedCommands` 用。理由是「deny 规则必须更难绕过」：`FOO=bar rm` 仍应被 `Bash(rm:*)` deny 命中。它的值模式比 `stripSafeWrappers` 宽（允许 `=`、`+`、`@`、`~`、`,`），但排除 `$`/反引号/`;`/`|`/`&`/括号/重定向/引号/反斜杠，注释说明排除 `$` 是为了避免 ReDoS（CodeQL #671）。
- `BINARY_HIJACK_VARS = /^(LD_|DYLD_|PATH$)/`（:708）：`stripAllLeadingEnvVars(command, blocklist)` 的可选黑名单。命中这些变量名时**停止剥离**，因为它们会换掉真正执行的二进制（`LD_PRELOAD`/`DYLD_*`/`PATH`）。唯一使用者是 [`shouldUseSandbox.ts:89`](../../../claude-code-main/src/tools/BashTool/shouldUseSandbox.ts#L89) 的 `sandbox.excludedCommands` 匹配，且那里注释承认「excludedCommands 不是安全边界，只是便利功能」。

复合命令的拆分有**两条**路：AST 路径下 `astSubcommands = astResult.commands.map(c => c.text)`，同时 `astCommandsByIdx` 把对应的 `SimpleCommand` 传给每个子命令的 `bashToolCheckPermission`（好让路径校验直接用 argv/redirects，不再 re-tokenize）；legacy 路径用 `splitCommand_DEPRECATED`（[commands.ts:265](../../../claude-code-main/src/utils/bash/commands.ts#L265)）。两者之前还会过一道 `filterCdCwdSubcommands`（:1367），把模型爱加的 `cd ${cwd}` 前缀去掉。建议规则的生成：单命令优先 2 词前缀（`getSimpleCommandPrefix`，:161；要求第二 token 形如 `[a-z][a-z0-9]*(-[a-z0-9]+)*`，所以 `-rf`/`file.txt`/`/tmp`/URL/数字都被拒），失败时 UI 用 `getFirstWordPrefix`（:243），后者额外拒绝 `BARE_SHELL_PREFIXES`（`sh`/`bash`/`env`/`xargs`/`nice`/`stdbuf`/`nohup`/`timeout`/`time`/`sudo`/`doas`/`pkexec` 等），注释解释 `Bash(bash:*)` 等于 `Bash(*)`。heredoc 与多行命令改用 `extractPrefixBeforeHeredoc`（:307）取稳定前缀，否则 exact 规则下次永远不命中。复合命令则把每个子命令的建议收进 Map 后截断到 `MAX_SUGGESTED_RULES_FOR_COMPOUND`（:2525）。

**关键锚点**
[`getSimpleCommandPrefix @ src/tools/BashTool/bashPermissions.ts:161`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L161)、[`matchWildcardPattern @ src/tools/BashTool/bashPermissions.ts:353`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L353)、[`stripSafeWrappers @ src/tools/BashTool/bashPermissions.ts:524`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L524)、[`stripWrappersFromArgv @ src/tools/BashTool/bashPermissions.ts:678`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L678)、[`BINARY_HIJACK_VARS @ src/tools/BashTool/bashPermissions.ts:708`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L708)、[`stripAllLeadingEnvVars @ src/tools/BashTool/bashPermissions.ts:733`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L733)、[`MAX_SUBCOMMANDS_FOR_SECURITY_CHECK @ src/tools/BashTool/bashPermissions.ts:103`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L103)、[`MAX_SUGGESTED_RULES_FOR_COMPOUND @ src/tools/BashTool/bashPermissions.ts:110`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L110)、[`splitCommand_DEPRECATED @ src/utils/bash/commands.ts:265`](../../../claude-code-main/src/utils/bash/commands.ts#L265)。

**为什么这么设计**
这里最值得注意的观察是：**同一段前缀语义被实现了三份**，三处注释互相要求「KEEP IN SYNC」——`SAFE_WRAPPER_PATTERNS`（[bashPermissions.ts:524](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L524) 内）、`checkSemantics` 的 wrapper 剥离循环（[ast.ts:2213](../../../claude-code-main/src/utils/bash/ast.ts#L2213) 之后）、`stripWrappersFromArgv`（[pathValidation.ts:1263](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1263)）。注释还解释了**为什么不能合并**：[`bashPermissions.ts:678`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L678) 那份被 [pathValidation.ts:1155](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1155) 明说为 DEAD CODE，但删掉约 80 行会让 bashPermissions.ts 掉出 Bun 的 `feature()` DCE 复杂度阈值，导致 `feature('BASH_CLASSIFIER')` 求值失效、所有 `pendingClassifierCheck` 丢失（注释称 PR #21503 round 3 实测：基线 30/30 通过，删除后 22/30 失败）。这是一条「构建工具约束反向固化源码结构」的客观记录。

**常见误解**
- 「`stripSafeWrappers` 会剥掉所有 `VAR=val`」——只剥安全名单内的；`FOO=bar` 不剥，因此 allow 规则不会误命中。
- 「deny 和 allow 用同一套剥离」——不是，deny/ask 用更激进的 `stripAllLeadingEnvVars`（+不动点迭代），这是有意的非对称。
- 「`MAX_SUGGESTED_RULES_FOR_COMPOUND` 也限制安全检查」——不，它只截断建议规则数量；安全检查的上限是 `MAX_SUBCOMMANDS_FOR_SECURITY_CHECK`。

### 3.7 只读判定与危险清单

**做什么**
**只读判定**入口是 `checkReadOnlyConstraints`（[readOnlyValidation.ts:1876](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1876)），被 `BashTool.isReadOnly`（[BashTool.tsx:437](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L437)）与 `bashToolCheckPermission` 第 7 步复用。它的顺序是：

1. `tryParseShellCommand` 失败 → `passthrough`（交给后续检查）；
2. **对原始命令**跑 `bashCommandIsSafe_DEPRECATED`，非 `passthrough` → `passthrough`（注释：`splitCommand_DEPRECATED` 会改写命令，如 `${VAR}` → `$VAR`，所以必须先查原始串）；
3. Windows UNC 路径（`containsVulnerableUncPath`）→ `ask`；
4. `compoundCommandHasCd && hasGitCommand` → `passthrough`（防 `cd /malicious && git status` 触发裸仓库 hook）；
5. 当前目录像裸仓库（`isCurrentDirectoryBareGitRepo`）→ `passthrough`；
6. 命令写 git 内部路径（`commandWritesToGitInternalPaths`，模式 `HEAD`/`objects/`/`refs/`/`hooks/`）且含 git → `passthrough`；
7. 含 git 且沙箱开启且 `getCwd() !== getOriginalCwd()` → `passthrough`（注释给了 race：`sleep 10 && git status` 在评估时裸仓库文件还不存在）；
8. 每个子命令都 `bashCommandIsSafe_DEPRECATED === 'passthrough'` 且 `isCommandReadOnly` → `allow`；
9. 否则 `passthrough`。

`isCommandReadOnly`（:1678）的顺序：去掉尾部 ` 2>&1` → UNC → `containsUnquotedExpansion`（引号外的 `$VAR` 与 glob `?*[]` 一律否决，注释举了 `uniq --skip-chars=0$_` 与 `python *` 会展开成 `python --help`）→ `isCommandSafeViaFlagParsing`（:1246，`COMMAND_ALLOWLIST` 的声明式 flag 校验）→ 逐个 `READONLY_COMMAND_REGEXES`（:1509），命中后还要过三道 git 否决：`\s-c[\s=]`、`--exec-path`、`--config-env`（理由：`core.fsmonitor`/`diff.external`/`core.gitProxy` 都能命令执行）。

`isCommandSafeViaFlagParsing` 自身还有两道 token 级防线（在 `validateFlags` 之前）：token 含 `$` 一律拒（注释给了三条具体绕过：`git diff "$Z--output=/tmp/pwned"` 任意写、`rg . "$Z--pre=bash" FILE` 单步 RCE、`ps ax"$Z"e` 绕过 callback 正则）；token 同时含 `{` 与 `,`/`..` 一律拒（brace 展开混淆，注释里 `<` 配了 `stash@{0}`、`{{.State}}`、`prefix-{}-suffix` 三个合法反例所以要求「同时含」）。

**git 的特殊处理**：`GIT_READ_ONLY_COMMANDS`（[readOnlyCommandValidation.ts:107](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L107)）是一张**逐个 flag 允许**的表，覆盖 `git diff/log/show/shortlog/reflog/stash list/ls-remote/status/blame/ls-files/config --get/remote show/remote/merge-base/rev-parse/rev-list/describe/cat-file/for-each-ref/grep/stash show/worktree list/tag/branch`。flag 值类型是 `FlagArgType`（:18，`none`/`string`/`number`/`char`/`'{}'`/`'EOF'`）。其中至少 `git reflog`、`git remote show`、`git remote`、`git tag`、`git branch` 额外带 `additionalCommandIsDangerousCallback`（用于「flag 合法但有位置参数就危险」的场合，例如 `git branch <name>` 会建分支，`git branch --abbrev N` 的 detached 形式会让 N 变成分支名）。`git ls-remote` 在 `isCommandSafeViaFlagParsing` 里被单独拦 URL/`@`/`:`/`$`（防数据外泄）。`validateFlags`（:1684）负责逐个消费 flag 与值，并用 `respectsDoubleDash` 处理「工具不认 `--`」的情况（注释举例 pyright `-- --createstub os`）。`xargs` 的目标命令只允许 `SAFE_TARGET_COMMANDS_FOR_XARGS`（`echo`/`printf`/`wc`/`grep`/`head`/`tail`，注释要求逐条查 man page 确认无写文件/执行/网络能力）。

**危险清单**（三处，职责完全不同）：
1. `destructiveCommandWarning.ts` 的 `DESTRUCTIVE_PATTERNS`（:12，16 条正则）：git `reset --hard`/`push --force`/`clean -f`/`checkout .`/`stash drop`/`branch -D`/`--no-verify`/`commit --amend`、`rm -rf` 三种排列、SQL `DROP/TRUNCATE`/`DELETE FROM`、`kubectl delete`、`terraform destroy`。文件头一句就写明「purely informational — it doesn't affect permission logic or auto-approval」。唯一消费点是 UI（[`BashPermissionRequest.tsx:274`](../../../claude-code-main/src/components/permissions/BashPermissionRequest/BashPermissionRequest.tsx#L274)），且被 GrowthBook `tengu_destructive_command_warning` 包住。
2. `utils/permissions/dangerousPatterns.ts` 的 `DANGEROUS_BASH_PATTERNS`（:44）：这是**规则形态**的黑名单（`python`/`node`/`npx`/`npm run`/`bash`/`ssh`/`eval`/`exec`/`env`/`xargs`/`sudo` 等，ant 用户再加 `fa run`/`coo`/`gh`/`curl`/`wget`/`git`/`kubectl`/`aws`/`gcloud`/`gsutil`），由 `isDangerousBashPermission`（[permissionSetup.ts:94](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L94)）匹配 `python`、`python:*`、`python*` 等规则形态，用途是**进入 auto 模式时剥离过于宽泛的 allow 规则**，不是命令级检查。
3. `bashSecurity.ts` 的 `BASH_SECURITY_CHECK_IDS`（:77，23 个编号）+ 19 个校验器：这才是命令级的 legacy 危险模式库，覆盖 jq `system()`、混淆 flag、shell 元字符、危险变量、注释-引号失步、引号内换行、CR、IFS 注入、`/proc/*/environ`、反射/重定向、反斜杠转义空白与运算符、Unicode 空白、词中 `#`、brace 展开、zsh 危险命令、malformed token。

**关键锚点**
[`checkReadOnlyConstraints @ src/tools/BashTool/readOnlyValidation.ts:1876`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1876)、[`isCommandReadOnly @ src/tools/BashTool/readOnlyValidation.ts:1678`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1678)、[`isCommandSafeViaFlagParsing @ src/tools/BashTool/readOnlyValidation.ts:1246`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1246)、[`GIT_READ_ONLY_COMMANDS @ src/utils/shell/readOnlyCommandValidation.ts:107`](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L107)、[`validateFlags @ src/utils/shell/readOnlyCommandValidation.ts:1684`](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L1684)、[`getDestructiveCommandWarning @ src/tools/BashTool/destructiveCommandWarning.ts:95`](../../../claude-code-main/src/tools/BashTool/destructiveCommandWarning.ts#L95)、[`DANGEROUS_BASH_PATTERNS @ src/utils/permissions/dangerousPatterns.ts:44`](../../../claude-code-main/src/utils/permissions/dangerousPatterns.ts#L44)、[`isDangerousBashPermission @ src/utils/permissions/permissionSetup.ts:94`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L94)。

**为什么这么设计**
只读判定是「自动放行」的**唯一**依据（`isReadOnly` 为真 → `bashToolCheckPermission` 第 7 步直接 allow，且 `isConcurrencySafe` 也用它），所以它选择了**声明式 flag 允许表**而不是正则：`isCommandReadOnly` 里的注释直说 `--upload-pack=cmd` 可以缩写成 `--up=cmd`，正则过滤会被绕过，所以改用严格 allowlist；`READONLY_COMMAND_REGEXES` 那一段也写着「If possible, avoid adding new regexes here and prefer COMMAND_ALLOWLIST instead… more secure and avoids vulns coming from gnu getopt_long」。`containsUnquotedExpansion` 的存在是因为 glob 和 `$` 会在校验之后才展开，等于「校验的和执行的不是同一个字符串」。

**常见误解**
- 「`git` 一律不作为只读」——反了：`git status`/`git diff`/`git log` 等在表里，只是每个 flag 都要在允许名单内，且额外受 4 道裸仓库/内部路径/`-c`/`--exec-path` 否决。
- 「`rm -rf /` 会被 destructive warning 拦住」——不会。它只是弹窗里的一行提示；真正的拦截来自 `checkDangerousRemovalPaths`（[pathValidation.ts:70](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L70)，`isDangerousRemovalPath` 命中即 ask 且**不给建议**）与权限规则。
- 「只读判定走 AST」——不走。`BashTool.isReadOnly` 是同步契约，链路上只有 `bashCommandIsSafe_DEPRECATED`（sync）与 `splitCommand_DEPRECATED`。

### 3.8 路径约束与输出重定向

**做什么**
`checkPathConstraints`（[pathValidation.ts:1013](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1013)）在两条时机被调用：`bashToolCheckPermission` 第 3 步（逐子命令，带该子命令的 `astCommand.redirects` 与单元素 `astCommands`）和 `bashToolHasPermission` 第 8 步（原始命令，带**全部** `astRedirects`/`astCommands`）。它对三类东西下手：

1. **进程替换**：无 AST 数据时用 `>>\s*>\s*\(|>\s*>\s*\(|<\s*\(` 直接 ask；有 AST 时不需要，因为 `process_substitution` 在 `DANGEROUS_TYPES` 里早已 `too-complex`。
2. **输出重定向**：有 AST 时走 `astRedirectsToOutputRedirections`（:1116），把 `>`/`>|`/`&>` 映射为 `>`，`>>`/`&>>` 映射为 `>>`，`>&N`（纯数字，即 fd 复制如 `2>&1`）**丢弃**，`<`/`<<`/`<&`/`<<<` 跳过，并显式返回 `hasDangerousRedirection: false`（理由：AST 目标已完全解析，`checkSemantics` 校验过）。
3. **路径命令**：有 AST 时用 `validateSinglePathCommandArgv`（:888，argv 先 `stripWrappersFromArgv`，再按 `SUPPORTED_PATH_COMMANDS` 找 `createPathChecker`）；否则 `splitCommand_DEPRECATED` + `parseCommandArguments`。

`validateOutputRedirections`（:924）的两条硬规则：**`compoundCommandHasCd && redirections.length > 0` 直接 ask**（`cd .claude/ && echo x > settings.json` 无法静态确定最终 cwd）；`/dev/null` 永远放行；其余目标按 `'create'` 操作调 `validatePath`，被 deny 规则命中返回 **deny**，否则 ask 并附 `addDirectories` 建议。

`validateCommandPaths`（:603）另有两道：`COMMAND_VALIDATOR`（`mv`/`cp` 只要带任何 `-` 开头参数就 ask，防 `--target-directory=PATH` 绕过路径提取）；`compoundCommandHasCd && operationType !== 'read'` 时 ask。

**关键锚点**
[`checkPathConstraints @ src/tools/BashTool/pathValidation.ts:1013`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1013)、[`validateOutputRedirections @ src/tools/BashTool/pathValidation.ts:924`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L924)、[`validateSinglePathCommandArgv @ src/tools/BashTool/pathValidation.ts:888`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L888)、[`astRedirectsToOutputRedirections @ src/tools/BashTool/pathValidation.ts:1116`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1116)、[`stripWrappersFromArgv @ src/tools/BashTool/pathValidation.ts:1263`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1263)。

**为什么这么设计**
这一层反复出现同一个动机：**「校验时看到的路径」和「实际写入的路径」可能不同**。三种偏离方式各有对应防线——`cd` 改变相对路径基准（两条 cd 否决）、`--` 让 `-/../x` 这类参数变成路径（`filterOutFlags`/`parsePatternCommand` 显式跟踪 `afterDoubleDash`）、wrapper 让真实命令不是 argv[0]（`stripWrappersFromArgv`）。AST 数据被优先使用也是为了避开 shell-quote 的单引号 bug：注释写明该 bug 会让 `parseCommandArguments` **静默返回 `[]`**，从而跳过全部路径校验（不是解析失败，所以 fail-closed 守卫也救不了）。

**常见误解**
- 「`> /tmp/x` 一定被拦」——不一定。`/tmp` 是否在允许工作目录内取决于会话配置；不在时才 ask。但若命令里同时有 `cd`，则**无论目标**都 ask。
- 「`2>&1` 会被当成写文件」——不会，纯数字的 `>&` 目标被显式过滤。

### 3.9 实际执行：exec 封装、超时、中断

**做什么**
`exec`（[Shell.ts:181](../../../claude-code-main/src/utils/Shell.ts#L181)）的流程：`resolveProvider[shellType]()` 取 bash/powershell provider → 生成 4 位随机 `id` → `provider.buildExecCommand(command, {id, sandboxTmpDir, useSandbox})` → 检查 cwd 是否还存在（不存在则回退 `getOriginalCwd()`，再不行 `createFailedCommand`）→ 已 abort 则 `createAbortedCommand` → 需要沙箱时 `SandboxManager.wrapWithSandbox(commandString, sandboxBinShell, …)` → `spawn(binShell, provider.getSpawnArgs(commandString), {env: subprocessEnv()+SHELL/GIT_EDITOR='true'/CLAUDECODE='1', cwd, stdio: ['pipe', outputFd, outputFd], detached: provider.detached, windowsHide: true})` → `wrapSpawn(...)` 得到 `ShellCommand`。

bash 的命令串由 `createBashShellProvider.buildExecCommand`（[bashProvider.ts:77](../../../claude-code-main/src/utils/shell/bashProvider.ts#L77)）拼装，顺序是：`source <snapshot> 2>/dev/null || true` → 会话环境脚本（sessionEnv，来自 session start hooks）→ 关掉扩展 glob（`shopt -u extglob` / `setopt NO_EXTENDED_GLOB`，注释：扩展 glob 可用恶意文件名在校验之后展开）→ **`eval '<quoted>'`** → `pwd -P >| <cwdFile>`，各段用 ` && ` 连接，最后可选套 `CLAUDE_CODE_SHELL_PREFIX`。`getSpawnArgs`（:200）在快照可用时**不加 `-l`**（登录 shell 会重复加载 profile），快照丢失时回到 `-c -l`。

stdout/stderr 在 file 模式下**合并到同一个 fd**（`O_APPEND`，POSIX 下每次写原子；Windows 用 `'w'` 因为 `'a'` 会剥掉 `FILE_WRITE_DATA` 导致 MSYS2 探测后丢弃输出），并带 `O_NOFOLLOW` 防符号链接攻击；`usePipeMode`（`onStdout` 存在时）才走内存 `StreamWrapper`。命令里含 `|` 时用 `rearrangePipeCommand`（[bashPipeCommand.ts:14](../../../claude-code-main/src/utils/bash/bashPipeCommand.ts#L14)）把 stdin 重定向挪到第一段之后——否则 `eval 'rg foo | wc -l' < /dev/null` 会让 `wc` 读到 `/dev/null` 得 0，而 `rg` 永远阻塞在 spawn 的 stdin 管道上。该函数对反引号/`$(`/`$VAR`/控制结构/裸换行/单引号 bug 一律**放弃重排**，退回 `quoteWithEvalStdinRedirect`。

超时与中断在 `ShellCommandImpl`（ShellCommand.ts）里：`#handleTimeout`（:135）在 `shouldAutoBackground && onTimeoutCallback` 时**不杀**而是调用 background 回调（即「超时自动转后台」），否则 `#doKill(SIGTERM)`；`#abortHandler`（:186）在 `abortSignal.reason === 'interrupt'` 时**故意不杀**（让调用方把进程转后台保留部分输出），其它原因 `treeKill(pid,'SIGKILL')`；`#handleExit` 把 `code` 折算成 `interrupted: code === SIGKILL`，`SIGTERM`(143) 时在 stderr 前置 `Command timed out after <duration>`；`#startSizeWatchdog`（:239）每 5 s `stat` 一次输出文件，后台任务超 `MAX_TASK_OUTPUT_BYTES`（5 GB）即 `SIGKILL` 并置 `#killedForSize`（注释提到一次 768 GB 事故）。事件用 `'exit'` 而非 `'close'`，因为 `'close'` 会等孙进程释放 fd（`sleep 30 &` 会让它永不触发）。

**关键锚点**
[`exec @ src/utils/Shell.ts:181`](../../../claude-code-main/src/utils/Shell.ts#L181)、[`buildExecCommand @ src/utils/shell/bashProvider.ts:77`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L77)、[`getSpawnArgs @ src/utils/shell/bashProvider.ts:200`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L200)、[`wrapSpawn @ src/utils/ShellCommand.ts:387`](../../../claude-code-main/src/utils/ShellCommand.ts#L387)、[`#handleTimeout @ src/utils/ShellCommand.ts:135`](../../../claude-code-main/src/utils/ShellCommand.ts#L135)、[`#abortHandler @ src/utils/ShellCommand.ts:186`](../../../claude-code-main/src/utils/ShellCommand.ts#L186)、[`ExecResult @ src/utils/ShellCommand.ts:13`](../../../claude-code-main/src/utils/ShellCommand.ts#L13)。

**为什么这么设计**
用 `eval` 而不是直接 `bash -c`，注释给了明确目的：`source` 一个含 alias 的文件后，别名不会在**同一行**生效（shell 会先整行解析再执行），必须再 `eval` 一次触发第二遍解析，用户 alias 才可用。`pwd -P >| <file>` 这一步让每条命令都能回报**物理** cwd（`-P` 解符号链接，与 `process.cwd()` 对齐），回读后才 `setCwd`，从而支持 `cd` 跨命令生效；回读用的是 `readFileSync`/`unlinkSync` 并且注释特意解释：必须同步完成，否则 `await shellCommand.result` 之后 cwd 还没更新会产生竞态。

**常见误解**
- 「stdout 和 stderr 是分开的两路」——bash 命令里它们是**同一个 fd**，因此 file 模式下 `TaskOutput.getStderr()` 基本为 `''`（唯一例外是 `#handleExit` 为超时/超量在 stderr 前置的那句说明），stderr 内容其实混在 stdout 里（[BashTool.tsx:686](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L686) 的注释明说 `stderr is interleaved in stdout (merged fd)`）。
- 「超时会杀进程」——前台且允许自动转后台时，超时只是**转后台**；只有不允许自动转后台（`sleep`、后台功能被禁）才 `SIGTERM`。
- 「用户按 Esc 中断一定杀进程」——`reason === 'interrupt'` 时刻意不杀。

### 3.10 输出回读、截断与后台任务

**做什么**
`TaskOutput`（[TaskOutput.ts:32](../../../claude-code-main/src/utils/task/TaskOutput.ts#L32)）是「一条命令输出的唯一真相源」。file 模式下子进程直接写文件、**不经过 JS**，进度靠共享 poller 每 1 s `POLL_INTERVAL_MS` 读文件尾部（`PROGRESS_TAIL_BYTES = 4096`、`CircularBuffer(1000)` 行）；`getStdout`（:282）调 `readFileRange(path, 0, getMaxOutputLength())`，只读前 N 字节，`bytesTotal <= bytesRead` 时标记 `outputFileRedundant` 并允许删文件。`runShellCommand` 的 progress 循环用 `Promise.race([resultPromise, progressSignal])`，`resolveProgress` 由 `onProgress` 回调唤醒，每轮 `yield {type:'progress', output, fullOutput, elapsedTimeSeconds, totalLines, totalBytes}` 给 UI。

工具层再叠三道：`EndTruncatingAccumulator`（[stringUtils.ts:140](../../../claude-code-main/src/utils/stringUtils.ts#L140)，`MAX_STRING_LENGTH = 2**25`）累计 stdout；`interpretCommandResult`（[commandSemantics.ts:124](../../../claude-code-main/src/tools/BashTool/commandSemantics.ts#L124)）按 `COMMAND_SEMANTICS` 表解释退出码（`grep`/`rg` 的 1 = 无匹配、`find` 的 1 = 部分目录不可读、`diff` 的 1 = 有差异、`test`/`[` 的 1 = 条件为假），判为 error 时追加 `Exit code N` 并抛 `ShellError`；`result.outputFilePath` 存在时把输出文件 `link`/`copyFile` 到 `tool-results/`，超过 `MAX_PERSISTED_SIZE = 64 MB` 先 `truncate`，`mapToolResultToToolResultBlockParam`（:555）再把 stdout 换成 `buildLargeToolResultMessage` 的 `<persisted-output>` + 首屏预览（`PREVIEW_SIZE_BYTES`），并把 `persistedOutputPath`/`persistedOutputSize` 放进 output schema。UI 侧不展示该包装（`BashToolResultMessage` 用 `data.stdout`）。

**后台任务**：`run_in_background === true && !isBackgroundTasksDisabled`（:989）时 `spawnBackgroundTask` → `spawnShellTask`（[LocalShellTask.tsx:180](../../../claude-code-main/src/tasks/LocalShellTask/LocalShellTask.tsx#L180)）：用 `shellCommand.taskOutput.taskId` 作 taskId（保证磁盘写入一致）、`registerCleanup`、`createTaskStateBase(...)` 后 `registerTask`、然后 `shellCommand.background(taskId)`（[ShellCommand.ts:349](../../../claude-code-main/src/utils/ShellCommand.ts#L349)：置 `#backgroundTaskId`、`status='backgrounded'`、`#cleanupListeners()` 清掉前台超时、file 模式启动 size watchdog、pipe 模式 `spillToDisk`）。前台长命令另有一条路：`PROGRESS_THRESHOLD_MS = 2000` 后 `registerForeground`（:259）注册可 Ctrl+B 的后台化任务，`backgroundExistingForegroundTask`（:420）原地转后台（注释：重新 spawn 会覆盖 `tasks[taskId]`、重复发 `task_started`、泄漏第一个 cleanup 回调）。完成时 `enqueueShellNotification`（:105）先原子置 `notified` 去重，再 `enqueuePendingNotification` 一条 XML：

```xml
<task-notification>
<task-id>…</task-id>
<tool-use-id>…</tool-use-id>
<output-file>…</output-file>
<status>completed|failed|killed</status>
<summary>Background command "…" completed (exit code 0)</summary>
</task-notification>
```

还有 `startStallWatchdog`（:46）：输出 45 s 不增长且尾行匹配 `(y/n)`、`[Y/n]`、`Press any key` 等交互提示模式时才发一次通知（`kind === 'monitor'` 直接跳过）。模型侧回读有两条路：`TaskOutput` 工具（`task_id`+`block`+`timeout`，`formatTaskOutput` 截断到 `TASK_MAX_OUTPUT_LENGTH` 默认 32 000 并保留**尾部**），或直接 Read `<output-file>` 路径。

**关键锚点**
[`TaskOutput @ src/utils/task/TaskOutput.ts:32`](../../../claude-code-main/src/utils/task/TaskOutput.ts#L32)、[`getMaxOutputLength @ src/utils/shell/outputLimits.ts:6`](../../../claude-code-main/src/utils/shell/outputLimits.ts#L6)、[`spawnShellTask @ src/tasks/LocalShellTask/LocalShellTask.tsx:180`](../../../claude-code-main/src/tasks/LocalShellTask/LocalShellTask.tsx#L180)、[`enqueueShellNotification @ src/tasks/LocalShellTask/LocalShellTask.tsx:105`](../../../claude-code-main/src/tasks/LocalShellTask/LocalShellTask.tsx#L105)、[`mapToolResultToToolResultBlockParam @ src/tools/BashTool/BashTool.tsx:555`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L555)。

**为什么这么设计**
「输出不进 JS」是核心取舍：bash 命令的输出量不可控，走 Node 流会占内存并制造背压问题，直接写 fd 让内核负责；代价是 stdout/stderr 无法分离（见 §3.9 误解），以及需要额外的 size watchdog 防磁盘打满。截断策略也不一致——工具层保留**头部**（`formatOutput` 取前 `maxOutputLength` 并加 `... [N lines truncated] ...`），`TaskOutput` 回收后台任务时保留**尾部**（`formatTaskOutput` 用 `output.slice(-availableSpace)`），因为前台看开头、后台看结尾更符合排查习惯。

**常见误解**
- 「`run_in_background` 只是命令末尾加 `&`」——不是。它完全脱离前台等待循环（`runShellCommand` 立刻返回），进程生命周期交给 `LocalShellTask`/`registerCleanup`，且和 `isAutobackgroundingAllowed` 无关（那是**自动**转后台的开关，`sleep` 被显式排除）。
- 「后台输出靠内存缓冲」——file 模式下完全在磁盘文件里，只有 pipe 模式（hooks）才有内存缓冲与 `spillToDisk`。

### 3.11 `ShellSnapshot`：为什么要给 shell 拍快照

**做什么**
`createAndSaveSnapshot`（[ShellSnapshot.ts:413](../../../claude-code-main/src/utils/bash/ShellSnapshot.ts#L413)）在 provider 创建时**并行启动**（模块内 `snapshotPromise`，会话内一次），流程是：定位用户配置文件（`getConfigFile`，:181）→ 在 `<config home>/shell-snapshots/` 生成 `snapshot-<shell>-<ts>-<rand>.sh` → 用 `execFile(binShell, ['-c','-l', snapshotScript], {timeout: SNAPSHOT_CREATION_TIMEOUT=10000, maxBuffer: 1MB})` 跑一段脚本 → 脚本 `source` 用户 rc（< /dev/null），然后把 **函数（`typeset -f`）、shell 选项（`shopt -p` + `set -o`）、别名（`alias`）** 逐条写入快照文件，并追加 Claude 自己的 shell 集成（`rg` 的 argv0 函数、ant-native 下 shadow `find`/`grep` 为内嵌 bfs/ugrep、`export PATH=…`）→ 成功则 `registerCleanup` 在退出时删除，失败（超时/权限/文件没生成）resolve `undefined` 并打 `tengu_shell_snapshot_failed`。

运行时 `buildExecCommand` 的第一段就是 `source <snapshot> 2>/dev/null || true`；快照文件若在会话中被 tmpdir 清理掉，`access()` 检查会把 `lastSnapshotFilePath` 清空，`getSpawnArgs` 于是补上 `-l` 回到登录 shell。

**关键锚点**
[`createAndSaveSnapshot @ src/utils/bash/ShellSnapshot.ts:413`](../../../claude-code-main/src/utils/bash/ShellSnapshot.ts#L413)、[`getSnapshotScript @ src/utils/bash/ShellSnapshot.ts:345`](../../../claude-code-main/src/utils/bash/ShellSnapshot.ts#L345)、[`getDisableExtglobCommand @ src/utils/shell/bashProvider.ts:39`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L39)、[`getSpawnArgs @ src/utils/shell/bashProvider.ts:200`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L200)。

**为什么这么设计**
注释写了两条理由：**保真**（让命令像在用户交互 shell 里执行，拿到用户 alias/函数/选项）与**性能**（避免每条命令都起一个登录 shell 重新 source 全套 rc）。`alias` 的处理还解释了为什么执行时要 `eval`（§3.9）：alias 在定义它的同一行不生效。快照损坏/创建失败被设计成**降级而非失败**——注释明确「If the snapshot creation fails… the CLI will still function but without the user's custom shell environment」。

**常见误解**
- 「快照让每条命令环境隔离」——不是，它是一种**复现**机制，让每条命令看到用户环境；真正的隔离来自进程边界与可选沙箱。
- 「快照只存环境变量」——不存 `env`，存的是**函数、shell 选项、别名**（变量由 `subprocessEnv()`+`getEnvironmentOverrides` 另行注入）。

### 3.12 示例剖析（三条复合命令的静态推演，未执行）

以下三例只做**静态推演**：树形状依据 `bashParser.ts` 的构造分支与 `ast.ts` 的 walker 分支推断（无法运行解析器，见 open_questions），判定路径依据实际代码顺序。

**做什么**

**例 A：管道 + 重定向 + `cd`**
```
cd src && grep -rn "TODO" . | head -20 > report.txt
```
- 树：`program` → `list`（`cd src`、`&&`、`pipeline`），`pipeline` 的右侧段被 `redirected_statement` 包裹（`head -20` + `file_redirect('>', 'report.txt')`）。`walkRedirectedStatement` 把 `Redirect{op:'>', target:'report.txt'}` 挂到**最后一条**命令（`head`）上。
- 结构结果：`{kind:'simple', commands:[cd(no redirects), grep(no redirects), head([>report.txt])]}`；`astSubcommands = ['cd src','grep -rn "TODO" .','head -20']`，`astRedirects=[{op:'>',target:'report.txt'}]`。
- 判定：`checkSemantics` 通过（三者都不在 `EVAL_LIKE_BUILTINS`）。第 4 步管道分支先判 `hasSubshell || hasCommandGroup`（此处皆 false），再因 `getPipeSegments().length === 2` 进入 `segmentedCommandPermissionResult`；两段分别是 `cd src` 与 `grep -rn "TODO" . | head -20`（重定向已被 `buildSegmentWithoutRedirections` 剥掉），后者作为独立命令再次递归、又拆成两段。全部段的循环判定里 `cd` 只有一条、未同时出现 git，故不被结构性否决；`grep`/`head` 命中只读名单 → allow，`cd src`（项目内）也判只读 → allow，于是**分段整体 allow**。**但**分段 allow 后代码仍对原始命令补跑 `checkPathConstraints(…, compoundCommandHasCd=true, astRedirects, astCommands)`，`validateOutputRedirections` 的第一条规则命中：`compoundCommandHasCd && redirections.length > 0` → **ask**（「Commands that change directories and write via output redirection require explicit approval」）。
- 若删掉 `cd src`，同一命令会走到 `validatePath('report.txt', …, 'create')`，相对路径落在 cwd 内 → allow。

**例 B：字符串内命令替换**
```
echo "HEAD: $(git rev-parse HEAD)" && git status --short
```
- 树：`list(command(echo, string("HEAD: " + command_substitution)), &&, command(git, …))`。`walkString`（:1508）遇到 `command_substitution`：`extractSafeCatHeredoc` 返回 null（不是 `cat <<'EOF'`），于是 `collectCommandSubstitution` 递归抽出 `git rev-parse HEAD` **追加为独立子命令**，外层得到 `HEAD: __CMDSUB_OUTPUT__`。因存在字面量前缀（`sawLiteralContent=true`），不触发 solo-placeholder 否决（[`ast.ts:1636`](../../../claude-code-main/src/utils/bash/ast.ts#L1636)）。
- 结构结果：`commands = [echo "HEAD: __CMDSUB_OUTPUT__", git rev-parse HEAD, git status --short]`，共 3 条；`echo` 那条的 `text` 含 `$(`，但 `walkCommand` 的 `.text` 重建条件只匹配 `/\$[A-Za-z_]/`（`$(` 不算），所以 `text` 保持原样。
- 判定：`checkSemantics` 通过；`git rev-parse` 在 `GIT_READ_ONLY_COMMANDS` 白名单内（`HEAD` 是位置参数、无 flag）→ `isCommandReadOnly` 为真；`git status` / `echo` 同理（`echo` 走专门正则，允许 `'…'`/`"…"` 但排除 `$<>()`）。三条子命令全部 allow → **allow**。这条命令说明了 §3.3 的设计意图：`$()` 的内部命令**必须也匹配规则**，否则 `echo "$(rm -rf /)"` 会以 `echo` 的名义放行。

**例 C：heredoc（两种定界符）**
```
cat <<EOF | tee out.txt
payload $(id)
EOF
```
- 树：`pipeline(redirected_statement(command(cat), heredoc_redirect), |, redirected_statement(command(tee), file_redirect('>','out.txt')))`。`walkHeredocRedirect`（:1143）读 `heredoc_start` 文本 `EOF`（不带引号/反斜杠）→ `isQuoted === false` → 返回 `{kind:'too-complex', reason:'Heredoc with unquoted delimiter undergoes shell expansion', nodeType:'heredoc_redirect'}`。注释解释为何不能放宽：tree-sitter-bash 对未加引号 heredoc body 里的**反引号**不产生 `command_substitution` 节点，但 bash 会执行，所以无法安全放开。
- 判定：`too-complex` → `checkEarlyExitDeny`（无精确/前缀 deny）→ **ask**，`decisionReason.reason` 就是上面那句，并打 `tengu_bash_ast_too_complex`（带 `nodeTypeId`）。
- 把定界符改成 `<<'EOF'`：`walkHeredocRedirect` 判定 `isQuoted`，`heredoc_body` 只含 `heredoc_content` → 通过；注意 heredoc 重定向**不会**进入 `Redirect[]`（`walkRedirectedStatement` 只把 `file_redirect` 的结果 push 进去），因为它不是文件写。此时 `commands = [cat, tee([>out.txt])]`，`checkSemantics` 通过，两条都只读（`tee` 不在只读名单，会走规则/passthrough → 最终 ask 或按 `Bash(tee:*)` 规则 allow）。

**关键锚点**
[`walkString @ src/utils/bash/ast.ts:1508`](../../../claude-code-main/src/utils/bash/ast.ts#L1508)、[`walkHeredocRedirect @ src/utils/bash/ast.ts:1143`](../../../claude-code-main/src/utils/bash/ast.ts#L1143)、[`walkRedirectedStatement @ src/utils/bash/ast.ts:1017`](../../../claude-code-main/src/utils/bash/ast.ts#L1017)、[`validateOutputRedirections @ src/tools/BashTool/pathValidation.ts:924`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L924)。

**为什么这么设计**
三例分别展示了 fail-closed 的三种出口：**结构性否决**（例 A 的 cd+重定向）、**递归可见**（例 B 的内部命令必须独立匹配）、**语义拒绝**（例 C 的未加引号 heredoc）。共同点是都不去猜「这个字符串大概想干什么」，而是把「能不能给出可信 argv」当作唯一判据。

**常见误解**
- 「例 B 的 `git rev-parse` 是 `echo` 的参数，不该单独校验」——代码刻意相反：内部命令作为独立 `SimpleCommand` 参与规则匹配，这正是 `collectCommandSubstitution` 存在的理由。
- 「例 C 加了引号就一定能跑」——只保证 heredoc 本身不再 `too-complex`；`tee out.txt` 仍要过规则与路径校验。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `BashTool` | [`src/tools/BashTool/BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420) | 工具定义入口（entry_anchor）；`maxResultSizeChars: 30_000` |
| 2 | `fullInputSchema` | [`src/tools/BashTool/BashTool.tsx:227`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L227) | 完整输入 schema：command/timeout/description/run_in_background/dangerouslyDisableSandbox/_simulatedSedEdit |
| 3 | `inputSchema` | [`src/tools/BashTool/BashTool.tsx:254`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L254) | 模型可见 schema：恒 omit `_simulatedSedEdit`，后台禁用时再 omit `run_in_background` |
| 4 | `run_in_background` | [`src/tools/BashTool/BashTool.tsx:241`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L241) | 显式后台开关；`isBackgroundTasksDisabled` 为模块加载期常量 |
| 5 | `isReadOnly` | [`src/tools/BashTool/BashTool.tsx:437`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L437) | 同步只读契约，转 `checkReadOnlyConstraints`；`isConcurrencySafe` 复用它 |
| 6 | `validateInput` | [`src/tools/BashTool/BashTool.tsx:523`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L523) | `feature('MONITOR_TOOL')` 下拦 `sleep N`（N≥2），errorCode 10 |
| 7 | `checkPermissions` | [`src/tools/BashTool/BashTool.tsx:539`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L539) | 直接转 `bashToolHasPermission`，无额外逻辑 |
| 8 | `async call` | [`src/tools/BashTool/BashTool.tsx:624`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L624) | 执行入口；先处理 `_simulatedSedEdit`，再消费 `runShellCommand` 生成器 |
| 9 | `runShellCommand` | [`src/tools/BashTool/BashTool.tsx:826`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L826) | 调 exec、管理后台转交、progress 循环 |
| 10 | `exec(command` | [`src/tools/BashTool/BashTool.tsx:881`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L881) | 唯一执行调用点；`timeout || getDefaultTimeoutMs()`（不 clamp） |
| 11 | `mapToolResultToToolResultBlockParam` | [`src/tools/BashTool/BashTool.tsx:555`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L555) | 组装 tool_result：`<persisted-output>` 包装、backgroundInfo、`<error>Command was aborted…</error>` |
| 12 | `bashToolHasPermission` | [`src/tools/BashTool/bashPermissions.ts:1663`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663) | Bash 权限总入口（H-PERM-TO-BASH 的 to）；判定阶梯见 §3.5 |
| 13 | `checkEarlyExitDeny` | [`src/tools/BashTool/bashPermissions.ts:1391`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1391) | too-complex 分支的 deny 保全：精确 → 前缀 deny，避免把 deny 降级成 ask |
| 14 | `checkSemanticsDeny` | [`src/tools/BashTool/bashPermissions.ts:1431`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1431) | 逐 `SimpleCommand.text` 查前缀 deny，绕开 compound 保护 |
| 15 | `MAX_SUBCOMMANDS_FOR_SECURITY_CHECK` | [`src/tools/BashTool/bashPermissions.ts:103`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L103) | 50；CC-643 防子命令爆炸导致事件循环饿死，超限 ask |
| 16 | `MAX_SUGGESTED_RULES_FOR_COMPOUND` | [`src/tools/BashTool/bashPermissions.ts:110`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L110) | 5；GH#11380 限制一次弹窗保存的规则条数 |
| 17 | `getSimpleCommandPrefix` | [`src/tools/BashTool/bashPermissions.ts:161`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L161) | 2 词前缀提取；第二 token 必须形如子命令，安全 env 变量才跳过 |
| 18 | `stripSafeWrappers` | [`src/tools/BashTool/bashPermissions.ts:524`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L524) | allow 规则用：只剥安全 env 变量与 timeout/time/nice/stdbuf/nohup |
| 19 | `stripAllLeadingEnvVars` | [`src/tools/BashTool/bashPermissions.ts:733`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L733) | deny/ask 用：剥全部前导赋值，支持引号/数组合并、可选 blocklist |
| 20 | `BINARY_HIJACK_VARS` | [`src/tools/BashTool/bashPermissions.ts:708`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L708) | `/^(LD_\|DYLD_\|PATH$)/`；仅用于 sandbox.excludedCommands，命中即停止剥离 |
| 21 | `bashToolCheckExactMatchPermission` | [`src/tools/BashTool/bashPermissions.ts:991`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L991) | 精确规则：deny → ask → allow → passthrough（附 exact 建议） |
| 22 | `bashToolCheckPermission` | [`src/tools/BashTool/bashPermissions.ts:1050`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1050) | 单子命令 8 步：精确 → 前缀 deny/ask → 路径 → 精确 allow → allow 规则 → sed → mode → 只读 |
| 23 | `checkCommandAndSuggestRules` | [`src/tools/BashTool/bashPermissions.ts:1183`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1183) | 单命令收口：AST 成功时跳过 legacy safety 检查 |
| 24 | `checkSandboxAutoAllow` | [`src/tools/BashTool/bashPermissions.ts:1270`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1270) | 沙箱自动放行前先尊重显式 deny/ask |
| 25 | `buildPendingClassifierCheck` | [`src/tools/BashTool/bashPermissions.ts:1459`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1459) | H-BASH-TO-PERM 的 from；本树 stub 下恒 undefined |
| 26 | `parseForSecurity` | [`src/utils/bash/ast.ts:381`](../../../claude-code-main/src/utils/bash/ast.ts#L381) | 安全解析门面（exit_anchor）；空串短路、PARSE_ABORTED 转 too-complex |
| 27 | `parseForSecurityFromAst` | [`src/utils/bash/ast.ts:400`](../../../claude-code-main/src/utils/bash/ast.ts#L400) | 预检 6 项（控制字符/Unicode 空白/反斜杠空白/zsh `~[`/`=cmd`/引号内花括号）+ 树 walk |
| 28 | `ParseForSecurityResult` | [`src/utils/bash/ast.ts:42`](../../../claude-code-main/src/utils/bash/ast.ts#L42) | 三态联合：simple / too-complex(reason,nodeType) / parse-unavailable |
| 29 | `SimpleCommand` | [`src/utils/bash/ast.ts:31`](../../../claude-code-main/src/utils/bash/ast.ts#L31) | argv/envVars/redirects/text 四字段 |
| 30 | `Redirect` | [`src/utils/bash/ast.ts:25`](../../../claude-code-main/src/utils/bash/ast.ts#L25) | op 11 值联合 + target + 可选 fd |
| 31 | `walkCommand` | [`src/utils/bash/ast.ts:1237`](../../../claude-code-main/src/utils/bash/ast.ts#L1237) | argv 提取主循环；未处理子节点 → `tooComplex`；必要时用 argv 重建 `.text` |
| 32 | `walkRedirectedStatement` | [`src/utils/bash/ast.ts:1017`](../../../claude-code-main/src/utils/bash/ast.ts#L1017) | 重定向挂到最后一条命令；`heredoc_redirect` 只校验不记录 |
| 33 | `walkHeredocRedirect` | [`src/utils/bash/ast.ts:1143`](../../../claude-code-main/src/utils/bash/ast.ts#L1143) | 仅接受带引号定界符；未加引号 → too-complex |
| 34 | `extractSafeCatHeredoc` | [`src/utils/bash/ast.ts:1721`](../../../claude-code-main/src/utils/bash/ast.ts#L1721) | `$(cat <<'EOF')` 特例；body 单行则进 argv，含 `/proc/*/environ` 或 `system(` → DANGEROUS |
| 35 | `checkSemantics` | [`src/utils/bash/ast.ts:2213`](../../../claude-code-main/src/utils/bash/ast.ts#L2213) | 语义层：wrapper 剥离、eval-like/zsh builtin、subscript 求值、jq、`/proc`、newline+# |
| 36 | `EVAL_LIKE_BUILTINS` | [`src/utils/bash/ast.ts:2086`](../../../claude-code-main/src/utils/bash/ast.ts#L2086) | 20 个「参数即代码」的 builtin；`command -v`/`fc -l`/`compgen -c` 例外 |
| 37 | `parseCommandRaw` | [`src/utils/bash/parser.ts:104`](../../../claude-code-main/src/utils/bash/parser.ts#L104) | 瘦解析入口；区分 null（未加载）与 PARSE_ABORTED（超时/panic） |
| 38 | `PARSE_ABORTED` | [`src/utils/bash/parser.ts:93`](../../../claude-code-main/src/utils/bash/parser.ts#L93) | Symbol 哨兵，必须 fail-closed，不得退回 legacy |
| 39 | `ensureParserInitialized` | [`src/utils/bash/bashParser.ts:39`](../../../claude-code-main/src/utils/bash/bashParser.ts#L39) | 纯 TS 实现下是 no-op，保留 API 兼容 |
| 40 | `PARSE_TIMEOUT_MS` | [`src/utils/bash/bashParser.ts:29`](../../../claude-code-main/src/utils/bash/bashParser.ts#L29) | 50 ms；`MAX_NODES = 50_000` 防 OOM |
| 41 | `extractQuoteContext` | [`src/utils/bash/treeSitterAnalysis.ts:224`](../../../claude-code-main/src/utils/bash/treeSitterAnalysis.ts#L224) | 单次遍历收集 4 类引号 span，产出三种剥离视图 |
| 42 | `extractCompoundStructure` | [`src/utils/bash/treeSitterAnalysis.ts:296`](../../../claude-code-main/src/utils/bash/treeSitterAnalysis.ts#L296) | 产出 operators/segments/hasSubshell/hasCommandGroup/hasPipeline |
| 43 | `bashCommandIsSafeAsync_DEPRECATED` | [`src/tools/BashTool/bashSecurity.ts:2426`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2426) | legacy 路径 async 版；tree-sitter 不可用时退化为 sync |
| 44 | `bashCommandIsSafe_DEPRECATED` | [`src/tools/BashTool/bashSecurity.ts:2257`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2257) | legacy sync 版；只读判定链路唯一依赖的安全校验 |
| 45 | `BASH_SECURITY_CHECK_IDS` | [`src/tools/BashTool/bashSecurity.ts:77`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L77) | 23 个数字化 checkId，供 `tengu_bash_security_check_triggered` |
| 46 | `checkReadOnlyConstraints` | [`src/tools/BashTool/readOnlyValidation.ts:1876`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1876) | 只读判定的 9 步；4 道 git 否决都返回 passthrough |
| 47 | `isCommandReadOnly` | [`src/tools/BashTool/readOnlyValidation.ts:1678`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1678) | 单命令只读：`2>&1` 剥离 → UNC → 未引用展开 → flag 表 → 正则表 |
| 48 | `isCommandSafeViaFlagParsing` | [`src/tools/BashTool/readOnlyValidation.ts:1246`](../../../claude-code-main/src/tools/BashTool/readOnlyValidation.ts#L1246) | 声明式 flag 校验；token 级 `$` 与 `{`+`,` 否决在 validateFlags 之前 |
| 49 | `GIT_READ_ONLY_COMMANDS` | [`src/utils/shell/readOnlyCommandValidation.ts:107`](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L107) | git 逐子命令逐 flag 允许表，24 项 |
| 50 | `validateFlags` | [`src/utils/shell/readOnlyCommandValidation.ts:1684`](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L1684) | flag/值消费与 `--` 语义（`respectsDoubleDash`） |
| 51 | `checkPathConstraints` | [`src/tools/BashTool/pathValidation.ts:1013`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1013) | 进程替换 → 重定向 → 路径命令；优先用 AST 数据 |
| 52 | `validateOutputRedirections` | [`src/tools/BashTool/pathValidation.ts:924`](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L924) | cd+重定向无条件下 ask；`/dev/null` 放行；其余按 create 校验 |
| 53 | `exec` | [`src/utils/Shell.ts:181`](../../../claude-code-main/src/utils/Shell.ts#L181) | spawn 封装：provider 拼串 → 沙箱包裹 → detached spawn → wrapSpawn |
| 54 | `buildExecCommand` | [`src/utils/shell/bashProvider.ts:77`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L77) | `source snapshot && … && eval '<cmd>' && pwd -P >| <cwdFile>` |
| 55 | `getSpawnArgs` | [`src/utils/shell/bashProvider.ts:200`](../../../claude-code-main/src/utils/shell/bashProvider.ts#L200) | 快照可用时省略 `-l`；否则回退登录 shell |
| 56 | `wrapSpawn` | [`src/utils/ShellCommand.ts:387`](../../../claude-code-main/src/utils/ShellCommand.ts#L387) | 构造 `ShellCommand`，暴露 result/kill/background/onTimeout/status/cleanup |
| 57 | `#handleTimeout` | [`src/utils/ShellCommand.ts:135`](../../../claude-code-main/src/utils/ShellCommand.ts#L135) | 可自动后台时交给回调，否则 SIGTERM |
| 58 | `#abortHandler` | [`src/utils/ShellCommand.ts:186`](../../../claude-code-main/src/utils/ShellCommand.ts#L186) | `reason === 'interrupt'` 故意不杀 |
| 59 | `ExecResult` | [`src/utils/ShellCommand.ts:13`](../../../claude-code-main/src/utils/ShellCommand.ts#L13) | stdout/stderr/code/interrupted/backgroundTaskId/outputFilePath… |
| 60 | `TaskOutput` | [`src/utils/task/TaskOutput.ts:32`](../../../claude-code-main/src/utils/task/TaskOutput.ts#L32) | 输出唯一真相源；file 模式轮询文件尾，pipe 模式内存+spill |
| 61 | `getMaxOutputLength` | [`src/utils/shell/outputLimits.ts:6`](../../../claude-code-main/src/utils/shell/outputLimits.ts#L6) | `BASH_MAX_OUTPUT_LENGTH`，默认 30 000、上限 150 000 |
| 62 | `spawnShellTask` | [`src/tasks/LocalShellTask/LocalShellTask.tsx:180`](../../../claude-code-main/src/tasks/LocalShellTask/LocalShellTask.tsx#L180) | 后台任务注册：registerTask + `shellCommand.background()` |
| 63 | `enqueueShellNotification` | [`src/tasks/LocalShellTask/LocalShellTask.tsx:105`](../../../claude-code-main/src/tasks/LocalShellTask/LocalShellTask.tsx#L105) | `<task-notification>` 入队；先置 notified 去重 |
| 64 | `createAndSaveSnapshot` | [`src/utils/bash/ShellSnapshot.ts:413`](../../../claude-code-main/src/utils/bash/ShellSnapshot.ts#L413) | 拍函数/选项/别名快照；10 s 超时，失败降级为 undefined |
| 65 | `getDestructiveCommandWarning` | [`src/tools/BashTool/destructiveCommandWarning.ts:95`](../../../claude-code-main/src/tools/BashTool/destructiveCommandWarning.ts#L95) | 纯提示，不影响权限；被 GrowthBook gate 包裹 |
| 66 | `DANGEROUS_BASH_PATTERNS` | [`src/utils/permissions/dangerousPatterns.ts:44`](../../../claude-code-main/src/utils/permissions/dangerousPatterns.ts#L44) | auto 模式下要剥离的宽泛 allow 规则形态 |
| 67 | `isDangerousBashPermission` | [`src/utils/permissions/permissionSetup.ts:94`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L94) | 匹配 `python`/`python:*`/`python*` 等规则形态 |
| 68 | `isClassifierPermissionsEnabled` | [`src/utils/permissions/bashClassifier.ts:23`](../../../claude-code-main/src/utils/permissions/bashClassifier.ts#L23) | 本树恒 `false` → 分类器路径不可达 |
| 69 | `splitCommand_DEPRECATED` | [`src/utils/bash/commands.ts:265`](../../../claude-code-main/src/utils/bash/commands.ts#L265) | legacy 子命令切分；剥重定向，被 50 上限保护 |
| 70 | `buildParsedCommandFromRoot` | [`src/utils/bash/ParsedCommand.ts:255`](../../../claude-code-main/src/utils/bash/ParsedCommand.ts#L255) | 复用已解析 AST 构造 IParsedCommand，省一次 native.parse |
| 71 | `#createResultPromise` | [`src/utils/ShellCommand.ts:263`](../../../claude-code-main/src/utils/ShellCommand.ts#L263) | 'exit' 而非 'close'；`#handleExit`(:291) 把 SIGTERM→143、SIGKILL→interrupted |
| 72 | `Math.min` | [`src/tools/PowerShellTool/PowerShellTool.tsx:698`](../../../claude-code-main/src/tools/PowerShellTool/PowerShellTool.tsx#L698) | PowerShell 对照：timeout 被 max 夹住，Bash 没有 |

## 5. 数据结构与消息形态

### 5.1 `ParseForSecurityResult`（[ast.ts:42](../../../claude-code-main/src/utils/bash/ast.ts#L42)）

```ts
type ParseForSecurityResult =
  | { kind: 'simple'; commands: SimpleCommand[] }
  | { kind: 'too-complex'; reason: string; nodeType?: string }
  | { kind: 'parse-unavailable' }
```

三态的语义差别是**谁来做决定**：`simple` 表示「argv 可信，可以拿去做规则匹配」；`too-complex` 表示「解析器成功但不理解这段结构，必须问用户」；`parse-unavailable` 表示「解析器不可用（feature 关闭/超长/模块没加载），退回 legacy 正则」。`nodeType` 只用于埋点（`nodeTypeId` 把类型名映射成数字，`DANGEROUS_TYPES` 的顺序即 ID 基准，注释要求「Append new entries at the end to keep IDs stable」，另有 `-1 = ERROR`、`-2 = pre-check`）。

### 5.2 `SimpleCommand`（[ast.ts:31](../../../claude-code-main/src/utils/bash/ast.ts#L31)）与 `Redirect`（[ast.ts:25](../../../claude-code-main/src/utils/bash/ast.ts#L25)）

```ts
type SimpleCommand = {
  argv: string[]            // argv[0] 是命令名，引号已解析
  envVars: { name: string; value: string }[]  // 前导 VAR=val
  redirects: Redirect[]
  text: string              // 原始 source span（UI 展示 / legacy 再分词）
}

type Redirect = {
  op: '>' | '>>' | '<' | '<<' | '>&' | '>|' | '<&' | '&>' | '&>>' | '<<<'
  target: string
  fd?: number
}
```

`REDIRECT_OPS`（:224）是 `tree-sitter 节点类型 → op` 的映射表。`fd` 来自 `file_descriptor` 子节点（`3<<'EOF'`、`2>file`）。注意 `text` 有一个**重建分支**：当原文含 `/\$[A-Za-z_]/`（说明某个 `$VAR` 被解析成了真实值）或含换行时，`text` 改为用 argv 重新 shell-escape 拼出来，注释给了两个必须重建的攻击：`SUB=push && git $SUB --force` 若保留原文，deny 规则 `Bash(git push:*)` 匹配不到；`timeout 5 \<LF>curl evil.com` 若保留原文，`stripSafeWrappers` 只剥到 `timeout 5 ` 而留下换行。

占位符是这套结构里的「不可知值」标记：`CMDSUB_PLACEHOLDER = '__CMDSUB_OUTPUT__'`（:74）、`VAR_PLACEHOLDER = '__TRACKED_VAR__'`（:82）。`containsAnyPlaceholder` 用**子串**而非全等判断（覆盖 `VAR="prefix$(cmd)"` 这类复合值），并且刻意把「用户手写的、恰好等于占位符字面量的值」也当成不可信（保守方向）。

### 5.3 `TreeSitterAnalysis` 家族（treeSitterAnalysis.ts）

```ts
type QuoteContext   = { withDoubleQuotes; fullyUnquoted; unquotedKeepQuoteChars }   // :21
type CompoundStructure = { hasCompoundOperators; hasPipeline; hasSubshell;
                           hasCommandGroup; operators: string[]; segments: string[] } // :30
type DangerousPatterns = { hasCommandSubstitution; hasProcessSubstitution;
                           hasParameterExpansion; hasHeredoc; hasComment }          // :45
type TreeSitterAnalysis = { quoteContext; compoundStructure;
                            hasActualOperatorNodes; dangerousPatterns }             // :58
```

`QuoteContext` 的三个视图是 legacy 校验器的输入契约（不同校验器要看不同「剥法」）：`withDoubleQuotes` 去掉单引号内容但保留双引号内容，`fullyUnquoted` 去掉全部引号内容，`unquotedKeepQuoteChars` 去内容留定界符（用于 `'x'#` 这种「引号紧邻 `#`」的检测）。`hasActualOperatorNodes` 用来区分「真有 `;` 节点」与「`\;` 只是个词」——没有它，`find -exec {} \;` 会被误判成复合命令。

### 5.4 `HeredocInfo` / `HeredocExtractionResult`（heredoc.ts）

```ts
type HeredocInfo = { fullText; delimiter; operatorStartIndex; operatorEndIndex;
                     contentStartIndex; contentEndIndex }        // :73
type HeredocExtractionResult = { processedCommand: string;
                                 heredocs: Map<string, HeredocInfo> } // :88
```

用途是「给 shell-quote 喂一个没有 heredoc 的等价串」：把每个 heredoc 换成带 salt 的占位符（`__HEREDOC_0_a1b2c3d4__`），解析完再用 `restoreHeredocs`（:711）还原。`extractHeredocs(command, {quotedOnly: true})` 是安全路径唯一用法——只剥**带引号定界符**的 body（字面量），未加引号的 body 保留原样让校验器看见 `$()`/反引号。函数头明确写了「Paranoid pre-validation」：遇到无法安全跟踪的引号/注释组合就整体放弃提取（`processedCommand` 返回原文），放弃方向是「让校验器看到更多」，属于安全方向。

### 5.5 `IParsedCommand`（[ParsedCommand.ts:21](../../../claude-code-main/src/utils/bash/ParsedCommand.ts#L21)）

```ts
interface IParsedCommand {
  readonly originalCommand: string
  toString(): string
  getPipeSegments(): string[]
  withoutOutputRedirections(): string
  getOutputRedirections(): OutputRedirection[]     // { target, operator: '>' | '>>' }
  getTreeSitterAnalysis(): TreeSitterAnalysis | null   // regex 实现恒 null
}
```

两个实现：`TreeSitterParsedCommand`（用 `Buffer.subarray` + 字节偏移切片，注释解释 `—` U+2014 是 3 字节/1 码元，直接 `String.slice` 会切在 token 中间）与 `RegexParsedCommand_DEPRECATED`（:42，`getTreeSitterAnalysis()` 返回 null，是「有没有 AST」的唯一判据）。`ParsedCommand.parse`（:305）带**单入口 size-1 缓存**，因为 legacy 调用方（`bashCommandIsSafeAsync_DEPRECATED`、`buildSegmentWithoutRedirections`）会反复用同一个字符串调用。

### 5.6 执行侧结构

```ts
type ExecResult = { stdout; stderr; code; interrupted;
                    backgroundTaskId?; backgroundedByUser?; assistantAutoBackgrounded?;
                    outputFilePath?; outputFileSize?; outputTaskId?; preSpawnError? }  // ShellCommand.ts:13

type ShellCommand = { background(taskId): boolean; result: Promise<ExecResult>;
                      kill(): void; status: 'running'|'backgrounded'|'completed'|'killed';
                      cleanup(): void;
                      onTimeout?: (cb: (bg: (taskId)=>boolean) => void) => void;
                      taskOutput: TaskOutput }                                    // ShellCommand.ts:32
```

`status` 的四态直接驱动调用方分支：`runShellCommand` 的进度循环用 `shellCommand.status === 'backgrounded'` 判断「用户按了 Ctrl+B」。`preSpawnError` 是「进程根本没起来」（删掉 cwd 之类）的专用通道，`BashTool.call` 见到它直接 `throw`。

`ExternalCommandConfig`（[readOnlyCommandValidation.ts:26](../../../claude-code-main/src/utils/shell/readOnlyCommandValidation.ts#L26)）与 `FlagArgType`（:18）是只读白名单的元类型：

```ts
type FlagArgType = 'none' | 'string' | 'number' | 'char' | '{}' | 'EOF'
type ExternalCommandConfig = {
  safeFlags: Record<string, FlagArgType>
  regex?: RegExp
  additionalCommandIsDangerousCallback?: (rawCommand: string, args: string[]) => boolean
  respectsDoubleDash?: boolean        // 默认 true
}
```

`{}`/`EOF` 这类「字面量期望值」类型（`xargs -I '{}'`、`xargs -E 'EOF'`）让 `validateFlags` 能校验「值必须等于约定串」，而不是任意字符串。

### 5.7 消息形态：模型看到什么

`mapToolResultToToolResultBlockParam` 组装出的 `tool_result.content` 是纯文本，按顺序拼接：处理过的 stdout（去前导空行/去尾部空白）→ stderr（trim 后）→ 中断标记 `<error>Command was aborted before completion</error>` → `backgroundInfo`。四种 `backgroundInfo` 文案对应四种来源：显式 `run_in_background`（「Output is being written to: <path>」）、用户 Ctrl+B（「manually backgrounded by user」）、assistant 模式 15 s 预算（「exceeded the assistant-mode blocking budget… delegate long-running work to a subagent or use run_in_background」）、以及完成竞态（此时 `backgroundTaskId` 被剥离，模型看到干净的完成结果）。

大输出时 stdout 被替换为 `PERSISTED_OUTPUT_TAG` 包裹的文本（`buildLargeToolResultMessage`）：

```
<persisted-output>
Output too large (N MB). Full output saved to: <tool-results 路径>

Preview (first <PREVIEW_SIZE_BYTES>):
<预览>
...
</persisted-output>
```

后台任务完成则走**完全不同的通道**——不是 tool_result，而是一条 `mode: 'task-notification'` 的排队消息（`<task-notification>` XML，字段见 §3.10），模型需要自己再去 `TaskOutput` 工具或 Read 输出文件。

## 6. 与其他流程的衔接

- **FLOW-04（权限系统）**：`H-PERM-TO-BASH` —— `hasPermissionsToUseTool` 在 1c 步调用 `tool.checkPermissions`（[permissions.ts:1216](../../../claude-code-main/src/utils/permissions/permissions.ts#L1216)），Bash 侧落到 `bashToolHasPermission`（[bashPermissions.ts:1663](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663)）。Bash 返回的 `PermissionResult` 里，`decisionReason` 有多种 `type`（`rule` / `other` / `subcommandResults` / `mode` / `classifier` / `safetyCheck`），FLOW-04 用它决定弹窗文案与建议；`suggestions: PermissionUpdate[]` 是「总是允许」按钮要写入的规则（`addRules` → `localSettings`，见 [bashPermissions.ts:2531](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L2531)；另有 `addDirectories`、`setMode: acceptEdits`）。`isBashSecurityCheckForMisparsing`（[types/permissions.ts:214](../../../claude-code-main/src/utils/permissions/permissions.ts#L214)）是 Bash 独占的标志位，FLOW-04 不需要懂它的语义。
- **FLOW-04（反向）**：`H-BASH-TO-PERM` —— `buildPendingClassifierCheck`（[bashPermissions.ts:1459](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1459)）把 `{command, cwd, descriptions}` 塞进 `PermissionResult.pendingClassifierCheck`，`useCanUseTool` 在 `case "ask"` 里读它（[useCanUseTool.tsx:99](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L99) / 117 / 126）并可在弹窗期间被分类器自动放行。**本树 `src/utils/permissions/bashClassifier.ts` 是 ANT-ONLY stub，`isClassifierPermissionsEnabled()` 恒 `false`，因此该字段恒为 `undefined`，整条自动放行路径不可达。** `awaitClassifierAutoApproval`（:1555）另被 swarm 侧使用（`inProcessRunner.ts`、`PermissionContext.ts` 有 import），同样受 stub 限制。`startSpeculativeClassifierCheck`（:1497）的调用点分布在 `services/tools/toolExecution.ts`、`services/compact/postCompactCleanup.ts`（清缓存）。
- **FLOW-03（Agent 主循环）**：工具调用由主循环的 tool 执行器发起；Bash 的 progress 事件通过 `onProgress` 以 `type: 'bash_progress'` 上报（[BashTool.tsx:668](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L668)）。`commandHasAnyCd`（:2617）被 `services/PromptSuggestion/speculation.ts` 复用，`startSpeculativeClassifierCheck` 被 tool 执行器用来预热分类器。
- **FLOW-06（文件工具）**：大输出持久化后，模型用 FileRead 读 `tool-results/` 下的文件；`getToolResultPath`/`ensureToolResultsDir`/`buildLargeToolResultMessage` 都在 `utils/toolResultStorage.ts`，与 File 工具共享。`BashTool.call` 的 `_simulatedSedEdit` 分支会把结果写进 `readFileState`（与 FileEdit 的读时间戳机制同源）。
- **FLOW-07（子 Agent）**：`BashTool.call` 用 `toolUseContext.agentId` 判断是否主线程，非主线程时 `preventCwdChanges = true`（子 Agent 的 `cd` 不影响主会话 cwd）；`setAppStateForTasks` 保证子 Agent 的后台 bash 任务可被注册并在 Agent 退出时 `killShellTasksForAgent` 清掉（LocalShellTask/killShellTasks.ts）。`awaitClassifierAutoApproval` 是 swarm worker 决定「要不要上报 leader」的前置。
- **FLOW-09（TUI）**：`BashPermissionRequest` 负责弹窗，其中两处与本文强相关——`getDestructiveCommandWarning` 的提示行（被 `tengu_destructive_command_warning` gate 包裹），以及 `editablePrefix` 的初始化（`getSimpleCommandPrefix` → 失败用 `getFirstWordPrefix`；`decisionReason.type === 'subcommandResults'` 时改用后端建议，注释 GH#11380 解释为何不能用同步启发式处理复合命令）。`BashToolResultMessage` 只读 `data.stdout`，从不展示 `<persisted-output>` 包装。
- **PowerShell 对照（一句话）**：`PowerShellTool` 有平行的 `powershellPermissions.ts` / `readOnlyValidation.ts` / `modeValidation.ts` 与共享的 `readOnlyCommandValidation.ts`（`EXTERNAL_READONLY_COMMANDS` 只有 `docker ps`/`docker images` 两项属于「跨 shell 通用」），但 timeout 处理不同（`Math.min(..., getMaxTimeoutMs())`），且沙箱路径要用 `-EncodedCommand` 绕开 `shellquote.quote()`。

## 7. open_questions

1. **`_DEPRECATED` 命名的保留理由无注释**。两个函数的 doc comment 只说明「legacy，只在 tree-sitter 不可用时用」，没有说明为何不重命名。结合 [`bashPermissions.ts:88`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L88) 的纯别名 `const bashCommandIsSafeAsync = bashCommandIsSafeAsync_DEPRECATED`，命名与实现的错位是持续存在的。无 git，无法回溯。
2. **`stripWrappersFromArgv` 双实现**。[`bashPermissions.ts:678`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L678) 的那份被 [pathValidation.ts:1155](../../../claude-code-main/src/tools/BashTool/pathValidation.ts#L1155) 注释判定为 dead code，但同一注释称删除会让 Bun 的 `feature()` DCE 失效（并给出 PR #21503 的 30/30 → 22/30 数字）。本树无 build 配置、无测试，无法复核这条断言；也无法判断两份实现当前是否等价。
3. **timeout 不 clamp**。[`BashTool.tsx:860`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L860) 直接 `timeout || getDefaultTimeoutMs()`，schema 描述与 prompt 都写「max `${getMaxTimeoutMs()}``」，但代码不夹。PowerShellTool 有 `Math.min`。这是有意（让调用方自负其责）还是遗漏，本树无法判断。
4. **`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 的四处短路是否留有兜底**。它同时关掉 AST 权威解析（:1679）、legacy misparsing gate（:2087）、`checkCommandAndSuggestRules` 第 3 步（:1219）和逐子命令 re-check（:2346）。关闭后仅剩规则匹配、路径约束与只读判定。无测试文件，无法验证是否存在设计上的补偿。
5. **只读判定永久走 legacy**。`BashTool.isReadOnly` 是同步契约，`checkReadOnlyConstraints` 只用 `bashCommandIsSafe_DEPRECATED` + `splitCommand_DEPRECATED`。可能出现「AST 判定 too-complex 导致 ask，但同一命令在只读判定里被正则判为 allow」的组合；本树无测试可证两套结论是否会冲突，也无法判断实际弹窗行为。
6. **例 A/B/C 的树形状属静态推断**。`redirected_statement` 与 `heredoc_redirect` 的嵌套关系来自 `bashParser.ts` 的构造分支（如 `pipeline(redirected_statement(...))`）与 `ast.ts` 的 walker 分支，未运行解析器验证（任务禁止执行）。若启用的是原生 tree-sitter 绑定（本树不可见），节点形状可能不同。
7. **`BINARY_HIJACK_VARS` 自称 heuristic**。[`shouldUseSandbox.ts:76`](../../../claude-code-main/src/tools/BashTool/shouldUseSandbox.ts#L76) 的注释写「BINARY_HIJACK_VARS kept as a heuristic」，并且同文件开头就把 `excludedCommands` 定性为「user-facing convenience feature, not a security boundary」。哪些变量算「换掉要跑的二进制」只有 `LD_`/`DYLD_`/`PATH` 三条正则；`PYTHONPATH`/`NODE_OPTIONS`/`GOFLAGS`/`BASH_ENV` 这类同样能注入代码的变量**不在**其中。它们只是被 bashPermissions 的 `SAFE_ENV_VARS` 注释列为「绝不可加入安全名单」，与这份 blocklist 是两回事——这份是否也该覆盖它们，本树无设计说明。
8. **`COMMAND_SEMANTICS` 表的覆盖面**。`interpretCommandResult` 只对表内命令（grep/rg/find/diff/test/`[` 等，[commandSemantics.ts:124](../../../claude-code-main/src/tools/BashTool/commandSemantics.ts#L124) 附近）改写退出码语义，其余走 `DEFAULT_SEMANTIC`（非 0 即错）。表内命令是否完整（例如 `git diff --exit-code` 的 1）本树无法枚举校验。
9. **`ShellSnapshot` 的快照内容不可复现**。快照来自用户 `.bashrc`/`.zshrc`，其中若定义了与校验器假设冲突的 alias（如 `alias grep='grep --color'`）或函数，命令的实际行为与静态分析对象会有偏差。代码只做了「`unalias -a` 再重放 alias」与关 extglob 两项收口，是否还有其它需要中和的 shell 侧改写，本树无清单。
10. **`MAX_SUBCOMMANDS_FOR_SECURITY_CHECK` 只保护 legacy 路径**。判断条件带 `astSubcommands === null`，注释称 AST 路径天然有界（要么 bounded list，要么 too-complex）。若某个输入能让 AST 产出大量 `SimpleCommand`（例如长子命令链的 `&&` 序列），这条上限不生效——本树只能确认代码如此，无法测出实际边界。
11. **示例 C 的 `tee out.txt` 定论依赖规则配置**。文中把它写成「最终 ask 或按 `Bash(tee:*)` allow」，因为 `tee` 不在只读名单、也不在 `COMMAND_ALLOWLIST`，实际结果取决于用户规则；无 settings 无法给唯一结论。
