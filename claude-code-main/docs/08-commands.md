---
doc_id: FLOW-08
title: 斜杠命令与输入分流
owner: flow-command
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/utils/handlePromptSubmit.ts 的 handlePromptSubmit(120) 分支链与 executeUserInput(396)"
  - "src/utils/processUserInput/ 的四路分流：processBashCommand / processSlashCommand / processTextPrompt / 普通 prompt"
  - "src/commands.ts 全表：COMMANDS(258)、INTERNAL_ONLY_COMMANDS(225)、builtInCommandNames(348)、meetsAvailabilityRequirement(417)、getCommands(476)、clearCommandMemoizationCaches(523)"
  - "src/commands/ 下 86 个目录 + 15 个单文件（26,449 行）按功能族归类"
  - "src/types/command.ts 的 Command(205) / CommandBase(175) / PromptCommand(25) / LocalCommandResult(16)"
  - "src/utils/messageQueueManager.ts 与 src/utils/queueProcessor.ts 的排队/消费时机"
  - "/compact、/context、/vim、/rewind、/exit、/clear 的执行与主循环回灌"
  - "MCP/插件/技能命令并入命令表之后的**消费侧**行为"
scope_out:
  - "插件/技能/hook 的加载机制本身（FLOW-10）—— 本文只讲合并后列表如何被消费"
  - "UI 输入框、typeahead、Ink 渲染（FLOW-09）—— 本文只在分流与提示回灌处点到"
  - "src/cli/ 的子命令（claude mcp / claude plugin 等）：那是进程级前端，不是斜杠命令"
  - "feature('XXX') 在外部构建中的实际取值（编译期常量，本树不可运行）"
entry_anchor: "handlePromptSubmit @ src/utils/handlePromptSubmit.ts:120"
exit_anchor: "getCommands @ src/commands.ts:476"
handoff:
  - peer: FLOW-09
    direction: in
    anchor_id: "H-UI-TO-COMMAND"
    from: "onSubmit @ src/screens/REPL.tsx:3142"
    to:   "getCommands @ src/commands.ts:476"
  - peer: FLOW-10
    direction: out
    anchor_id: "H-COMMAND-TO-EXT"
    from: "loadAllCommands @ src/commands.ts:449"
    to:   "getPluginCommands @ src/utils/plugins/loadPluginCommands.ts:414"
unverifiable:
  - "依赖版本（无 package.json，无法确认 lodash-es / @anthropic-ai/sdk / uniqBy 的具体版本）"
  - "演化史（无 git，无 git log/blame，所有『为什么这么改』只能读注释里留下的 PR 号）"
  - "缺失模块（见 _missing-modules.md）：src/constants/querySource.ts、src/types/message.ts、src/types/tools.ts 等纯类型；src/tools/WorkflowTool/createWorkflowCommand.ts 等含值引用"
  - "feature('XXX') 在外部构建中的实际取值：PROACTIVE / KAIROS / BRIDGE_MODE / VOICE_MODE / WORKFLOW_SCRIPTS / ULTRAPLAN / UDS_INBOX / FORK_SUBAGENT / BUDDY / TORCH 等分支都不等于默认路径"
  - "18 个 isEnabled:()=>false 的 stub 命令（src/commands/*/index.js 只有 73 字节）的真实实现内容与命令名"
  - "真实交互行为（本树不可运行，所有『会弹出什么 UI』只能来自 JSX 结构）"
open_questions:
  - "命令名 'stub' 的 18 个模块（ant-trace/autofix-pr/backfill-sessions/break-cache/bughunter/ctx_viz/debug-tool-call/env/good-claude/issue/mock-limits/oauth-refresh/onboarding/perf-issue/reset-limits/share/summary/teleport）在 commands.ts 里被 import 并塞进 INTERNAL_ONLY_COMMANDS(225)，但它们导出的是 name:'stub' 且 isEnabled:()=>false。是泄露快照被替换过，还是构建期另有注入？本树无法判定"
  - "src/tools/WorkflowTool/createWorkflowCommand.ts 在本树缺失（_missing-modules.md 第 3 项，1 处值引用），getWorkflowCommands(401) 的实现不可得；feature('WORKFLOW_SCRIPTS') 打开时命令表会多出哪些名字，只能从 kind:'workflow' 的 badge 分支反推"
  - "`#` 记忆快捷输入在本树找不到实现。PromptInputMode(265) 只有 bash/prompt/orphaned-permission/task-notification 四种，没有 memory；inputModes.ts(16) 的 getModeFromInput 只认 '!'；全树 grep startsWith('#') 只命中颜色解析、bash 注释剥离、MCP channel 标签。任务书说 `#` 是记忆分支，本树证据不支持"
  - "getCommands 的 memoize key 是 cwd，但 availability/isEnabled 每次重算（注释明说为了 /login 后立刻生效）。若用户在会话中途 cd 到另一个项目（REPL 不重建），loadAllCommands 会按新 cwd 重新扫描磁盘——这个成本与 86 个命令目录的 I/O 在长会话里是否可接受，代码里没有说明"
  - "dynamicSkills 的插入逻辑（getCommands:491-516）用 COMMANDS() 的 name 集合找插入点，但 COMMANDS() 是 memoize 的模块级数组；若某个内置命令因 isEnabled 过滤掉了，findIndex 仍按名字命中——插入点可能落在被过滤命令原本的位置附近。这是否是设计意图？"
  - "REMOTE_SAFE_COMMANDS(619) 用 Set<Command> 存对象引用，filterCommandsForRemoteMode(684) 也按引用比对。任何一次 clearCommandsCache 后重建的 Command 对象都不再命中该 Set；remote 模式下重载命令表后白名单是否失效？"
  - "BRIDGE_SAFE_COMMANDS(651) 的注释说 'prompt' 类型按构造即安全，但 prompt 命令可以带 allowedTools 升权（getMessagesForPromptSlashCommand:887 的 parseToolListFromCLI）。移动端发 `/some-skill` 是否等于远程提权？代码注释没有讨论"
  - "18 个 stub 之外的 isEnabled 门控里，cost/index.ts(12) 与 context/index.ts(17) 用了 getter 形式的 isHidden，而 HelpV2(60) 与 useTypeahead(381) 直接读 cmd.isHidden。getter 每帧求值，是否会在同一帧内因为 auth 状态变化而产生不一致的可见性？"
---

# 斜杠命令与输入分流

## 1. 一句话总览

用户敲下的那一行字**不是**在输入框里被分流的，也不是每次提交都去查一次命令表：命令表由 `getCommands`([`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)) 在**启动期**一次性建好并 memoize，作为 `commands` 数组一路传到 REPL([`src/screens/REPL.tsx:835`](../../../claude-code-main/src/screens/REPL.tsx#L835))，提交时只是一次**数组查找**；真正的三路分流发生在 `processUserInput`([`src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)) 里两个相邻的 `if`——`mode === 'bash'`(`:517`) 走 `processBashCommand`，`inputString.startsWith('/')`(`:536`) 走 `processSlashCommand`，剩下的落到 `processTextPrompt`(`:578`)。执行完的结果统一变成消息数组返回给 `executeUserInput`([`handlePromptSubmit.ts:396`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L396))，由 `shouldQuery` 一个布尔决定是「继续喂给模型」还是「就地结束这一轮」。

必答问题的落点：Q1 在 §3.1–§3.3，Q2 在 §5.1，Q3 在 §3.4，Q4 在 §3.5，Q5 在 §3.7，Q6 在 §3.8，Q7 在 §3.9，Q8 在 §3.6，Q9 在 §3.10。

## 2. 时序图

### 2.1 从回车到三路分流（交互路径）

```mermaid
sequenceDiagram
    autonumber
    participant PI as PromptInput
    participant R as REPL
    participant HPS as handlePromptSubmit
    participant EUI as executeUserInput
    participant PUI as processUserInput
    participant PB as processBashCommand
    participant PS as processSlashCommand
    participant PT as processTextPrompt

    PI->>R: onSubmit(input, helpers)
    Note over R: inputMode 由 inputModes.getModeFromInput 决定<br/>只认前导 '!'，其余一律 'prompt'
    R->>R: isSlashCommand = input.trim().startsWith('/')
    alt 斜杠 + immediate + 正在跑
        R->>R: 直接 load() 并 setToolJSX，return
    end
    R->>HPS: await handlePromptSubmit({input, mode, commands, ...})
    Note over HPS: 空串→return(:188)<br/>exit 别名→转 /exit(:194)<br/>expandPastedTextRefs(:216)
    alt queryGuard.isActive
        HPS->>HPS: enqueue({value, mode, ...})(:336) 然后 return
    else 空闲
        HPS->>EUI: executeUserInput({queuedCommands:[cmd]})
        EUI->>EUI: queryGuard.reserve()(:437)
        EUI->>PUI: processUserInput(cmd)(:476)
        PUI->>PUI: 附件提取 shouldExtractAttachments(:496)
        alt mode === 'bash'(:517)
            PUI->>PB: await import + processBashCommand
            PB-->>PUI: {messages, shouldQuery:false}
        else startsWith('/')(:536)
            PUI->>PS: await import + processSlashCommand
            PS-->>PUI: {messages, shouldQuery, allowedTools, model}
        else 普通文本
            PUI->>PT: processTextPrompt(:578)
            PT-->>PUI: {messages, shouldQuery:true}
        end
        PUI-->>EUI: ProcessUserInputBaseResult
        alt newMessages.length > 0
            EUI->>EUI: onQuery(newMessages, ..., shouldQuery)(:560)
        else 无消息（local 命令 display:skip）
            EUI->>EUI: cancelReservation + 清 toolJSX(:578)
        end
    end
```

### 2.2 命令表在启动期建好、提交时只查表

```mermaid
sequenceDiagram
    autonumber
    participant M as main.tsx
    participant GC as getCommands
    participant LAC as loadAllCommands
    participant CM as COMMANDS
    participant R as REPL
    participant PS as processSlashCommand
    participant FC as findCommand

    M->>GC: getCommands(preSetupCwd)(main.tsx:1928)
    GC->>LAC: await loadAllCommands(cwd)(:477)
    LAC->>LAC: getSkills / getPluginCommands / getWorkflowCommands(并行)
    LAC->>CM: COMMANDS()(:467)
    Note over CM: memoize：71 个静态项 + 14 个展开项<br/>feature() 为假的整项为 null 被过滤
    LAC-->>GC: 拼接好的全量数组
    GC->>GC: filter(meetsAvailabilityRequirement && isCommandEnabled)(:484)
    GC->>GC: 插入 dynamicSkills(:491-516)
    GC-->>M: Command[]
    M->>R: commands prop(:2029)
    Note over R: 此后整场会话都拿这份快照<br/>清缓存要走 useSkillsChange(:32/:48)
    R->>PS: 提交时把 commands 塞进 context.options
    PS->>FC: findCommand(parsed.commandName, context.options.commands)
```

## 3. 分阶段正文

### 3.1 阶段一：提交前的 UI 侧只做「字符 → mode」翻译

**做什么**

`PromptInput` 的 `onSubmit` 往上抛的 `input` 是**去掉前导 `!` 之后的裸文本**，同时通过 `onModeChange` 把 `mode` 单独存进 REPL 的 `inputMode` 状态([`src/screens/REPL.tsx:1372`](../../../claude-code-main/src/screens/REPL.tsx#L1372))。`inputModes.ts` 只有三个函数，判据全部是「首字符是不是 `!`」：

- `getModeFromInput`([`src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16))：`input.startsWith('!')` → `'bash'`，否则 `'prompt'`。
- `getValueFromInput`(`:23`)：bash 模式返回 `input.slice(1)`。
- `prependModeCharacterToInput`(`:4`)：仅在写 history 时把 `!` 加回去([`REPL.tsx:3318`](../../../claude-code-main/src/screens/REPL.tsx#L3318))。

REPL 另外算一个 `isSlashCommand = input.trim().startsWith('/')`([`REPL.tsx:3339`](../../../claude-code-main/src/screens/REPL.tsx#L3339))，但它**只用于三件事**：不恢复 stash、不显示 placeholder、以及 immediate 命令的提前拦截，**不用来分流**。

**关键锚点**

[`onSubmit @ src/screens/REPL.tsx:3142`](../../../claude-code-main/src/screens/REPL.tsx#L3142)、[`inputMode @ src/screens/REPL.tsx:1372`](../../../claude-code-main/src/screens/REPL.tsx#L1372)、[`isSlashCommand @ src/screens/REPL.tsx:3339`](../../../claude-code-main/src/screens/REPL.tsx#L3339)、[`getModeFromInput @ src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16)、[`handlePromptSubmit @ src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120)。

**为什么这么设计**

把「模式」和「文本」拆成两个参数，是为了让 `processUserInput` 的签名对 SDK / bridge / 队列三条入口都成立：SDK 直接传 `ContentBlockParam[]`、bridge 传带 `skipSlashCommands` 的字符串、队列里躺的是 `QueuedCommand`。如果 UI 直接把 `!` 拼在字符串里传下去，下游每个入口都要重新解析前缀，且 `!` 会污染 `@` 引用解析与粘贴占位符展开。

**常见误解**

- 「输入框里输入 `/` 就会去查命令表」——不会。typeahead 用的是 REPL 传下来的**同一份 `commands` 数组**([`useTypeahead.tsx:381`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L381) 只做 `filter(cmd => !cmd.isHidden)`)，不触发任何加载。
- 「`!` 是 bash 模式的语法标记，会传给模型」——不会，`getValueFromInput` 就把它切掉了；模型看到的是 `<bash-input>…</bash-input>` 包裹后的命令体([`processBashCommand.tsx:32`](../../../claude-code-main/src/utils/processUserInput/processBashCommand.tsx#L32))。

### 3.2 阶段二：`handlePromptSubmit` 的分支链（提交时的第一层判断）

**做什么**

`handlePromptSubmit`([`src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120)) 里按顺序有五道判断，**没有一道是真正的三路分流**，它做的是「预处理 + 准入 + 排队决策」：

| 次序 | 条件 | 行号 | 去向 |
| --- | --- | --- | --- |
| 1 | `queuedCommands?.length` | `:150` | 队列路径：跳过全部校验，直接 `executeUserInput` |
| 2 | `input.trim()` | [`src/utils/handlePromptSubmit.ts:188`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L188) | 空串静默 return |
| 3 | `includes(input.trim())` 且非 remote | `:196` | 递归调自己，`input: '/exit'`(`:202`)；找不到 exit 命令则 `exit()` |
| 4 | `!skipSlashCommands && finalInput.trim().startsWith('/')` | `:229` | 只筛 **immediate 且 local-jsx** 的命令(`:239`)，且要求 `queryGuard.isActive \|\| isExternalLoading`(`:248`)，才直接执行并 return |
| 5 | `queryGuard.isActive \|\| isExternalLoading` | `:313` | `mode` 不是 prompt/bash 直接丢弃(`:315`)；否则 `enqueue`(`:336`) 后 return |

五道全过 → 构造一个 `QueuedCommand`(`:359`) → `executeUserInput({queuedCommands:[cmd]})`(`:368`)。

`finalInput` 是 `expandPastedTextRefs(input, pastedContents)`(`:216`) 的结果。注意第 4 道用的是 `finalInput`（已展开粘贴），而 `enqueue` 时同时存了 `value: finalInput.trim()` 与 `preExpansionValue: input.trim()`：后者专供 ultraplan 关键字检测，防止粘贴内容里的词触发 CCR 会话。

**关键锚点**

[`queuedCommands @ src/utils/handlePromptSubmit.ts:150`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L150)、[`includes(input.trim()) @ src/utils/handlePromptSubmit.ts:196`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L196)、[`expandPastedTextRefs @ src/utils/handlePromptSubmit.ts:216`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L216)、[`immediateCommand @ src/utils/handlePromptSubmit.ts:239`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L239)、[`enqueue @ src/utils/handlePromptSubmit.ts:336`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L336)、[`executeUserInput @ src/utils/handlePromptSubmit.ts:396`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L396)。

**为什么这么设计**

第 4 道单独立一个「immediate 命令」分支，是为了让 `/config`、`/mcp`、`/exit` 这类**纯 UI 命令在模型还在流式输出时也能用**。它们不产生消息、不进队列、不动 queryGuard，用完即走——这也是唯一一处「斜杠命令绕过 `processUserInput`」的地方。第 5 道把「正在跑」的输入降级成排队而不是丢弃，是 REPL 支持「边跑边输入下一条」的基础。

**常见误解**

- 「`/xxx` 在这里被识别为命令」——这里只识别 `immediate: true` 的极少数命令（`exit`/`btw`/`mcp`/`config`/`plugin`/`color`/`hooks`/`rename`/`status`/`sandbox-toggle`/`bridge` 等），其余 `/xxx` 原样进队列，由下游识别。
- 「`#` 开头的记忆输入在这里分支」——本树**没有**这个分支。搜索全树的 `startsWith('#')` 只命中颜色解析([`src/ink/colorize.ts:132`](../../../claude-code-main/src/ink/colorize.ts#L132))、bash 注释剥离([`src/tools/BashTool/bashPermissions.ts:513`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L513))与 MCP channel 标签([`src/tools/MCPTool/UI.tsx:399`](../../../claude-code-main/src/tools/MCPTool/UI.tsx#L399))；`PromptInputMode`([`src/types/textInputTypes.ts:265`](../../../claude-code-main/src/types/textInputTypes.ts#L265))也没有 `memory`。详见 §7 第 3 条。

### 3.3 阶段三：`processUserInput` 的三路分流（唯一的分岔口）

**做什么**

`processUserInput`([`src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)) 是个薄包装，真正干活的是 `processUserInputBase`(`:281`)。分流点在文件后半段的三个并列 `if`，顺序**不可交换**：

```text
:467  ultraplan 关键字（feature('ULTRAPLAN') 且 prompt 模式 且非 / 开头）→ 改写成 /ultraplan 并转 processSlashCommand
:496  shouldExtractAttachments 计算（斜杠命令不在这里提附件）
:517  if (inputString !== null && mode === 'bash')  → processBashCommand   ← bash 模式
:536  if (inputString !== null && !effectiveSkipSlash && inputString.startsWith('/')) → processSlashCommand  ← 斜杠命令
:578  return processTextPrompt(...)                                        ← 普通提示
```

三个判据的精确语义：

1. **bash 模式**判据是 `mode === 'bash'`，**不看首字符**。`mode` 由 UI 的 `inputMode` 传来([`REPL.tsx:3495`](../../../claude-code-main/src/screens/REPL.tsx#L3495))，队列路径则由 `QueuedCommand.mode` 传来。所以程序化入队的 `{value:'ls', mode:'bash'}` 也会走 bash，不需要 `!`。
2. **斜杠命令**判据是 `inputString.startsWith('/')`，且 `!effectiveSkipSlash`。`effectiveSkipSlash` 初值是 `skipSlashCommands`(`:428`)；当 `bridgeOrigin` 且输入以 `/` 开头时(`:429`)，会 `parseSlashCommand` 后用 `isBridgeSafeCommand`(`:435`) 逐个放行：安全则把 `effectiveSkipSlash` 置回 `false`，不安全则**直接返回一段 `<local-command-stdout>` 错误**(`:438`)。
3. **普通提示**是兜底，没有 `else if`——前面都不匹配就落到 `:578`。

附件提取的边界条件（`:496`）值得单独记：`!skipAttachments && inputString !== null && (mode !== 'prompt' || effectiveSkipSlash || !inputString.startsWith('/'))`。也就是说**斜杠命令在 prompt 模式下不预先提附件**，因为 `getMessagesForSlashCommand` 会自己按命令参数再提一次([`processSlashCommand.tsx:897`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L897))；而 bash 模式会提（`mode !== 'prompt'` 为真）。

**关键锚点**

[`processUserInput @ src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)、[`effectiveSkipSlash @ src/utils/processUserInput/processUserInput.ts:428`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L428)、[`processSlashCommand @ src/utils/processUserInput/processUserInput.ts:480`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L480)、[`shouldExtractAttachments @ src/utils/processUserInput/processUserInput.ts:496`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L496)、[`mode === 'bash' @ src/utils/processUserInput/processUserInput.ts:517`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L517)、[`startsWith('/') @ src/utils/processUserInput/processUserInput.ts:536`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L536)、[`processTextPrompt @ src/utils/processUserInput/processUserInput.ts:578`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L578)。

**为什么这么设计**

`mode === 'bash'` 排在 `startsWith('/')` **前面**，是为了让 bash 模式里能敲 `/usr/bin/env` 这类路径而不被当命令。反过来，如果先判 `/`，任何以斜杠开头的 shell 绝对路径都会被误判。这是顺序敏感的设计，改顺序会直接破坏 bash 模式。`effectiveSkipSlash` 的三态（`undefined` / `true` / bridge 放行后 `false`）则把「远程输入的 `/` 该不该当命令」这个策略集中在 20 行内。

**常见误解**

- 「`@` 文件引用是第四条路」——**不是**。`@` 不是分流条件，而是 `:496` 那个附件提取阶段的内容：`getAttachmentMessages` 内部并行跑 `at_mentioned_files` / `mcp_resources` / `agent_mentions` 三类([`src/utils/attachments.ts:775`](../../../claude-code-main/src/utils/attachments.ts#L775))，`processAtMentionedFiles`(`:1894`) 用 `extractAtMentionedFiles`(`:2757`) 的正则抽路径。它产出的是 `AttachmentMessage`，与用户文本一起进同一条 `UserMessage` 流，不改变 `shouldQuery`。
- 「`processUserInput` 会判断命令是否存在」——不会。存在的判断在 `processSlashCommand`(`:333` 的 `hasCommand`)。
- 「这条链路是唯一的入口」——headless / SDK 走 `src/cli/print.ts`，但它最终也调同一个 `processUserInput`；差异只在队列消费循环([`print.ts:1934`](../../../claude-code-main/src/cli/print.ts#L1934) 的 `drainCommandQueue`)。

### 3.4 阶段四：命令表怎么拼出来（`getCommands` 的六个来源与去重）

**做什么**

命令表是**两层 memoize + 一层过滤**：

```text
COMMANDS (memoize, src/commands.ts:258)
  └─ 71 个静态 import + 14 个 feature() 展开项 (:343 的 USER_TYPE==='ant' 才并 INTERNAL_ONLY_COMMANDS)
loadAllCommands (memoize by cwd, :449)
  └─ 拼接顺序：bundledSkills → builtinPluginSkills → skillDirCommands → workflowCommands
              → pluginCommands → pluginSkills → COMMANDS()          (:460-468)
getCommands (async, 不 memoize, :476)
  └─ filter(meetsAvailabilityRequirement && isCommandEnabled)      (:484)
  └─ 插入 dynamicSkills 到「第一个内置命令」之前                    (:505-516)
```

六个来源的加载器与失败策略：

| 来源 | 加载器 | 锚点 | 失败时 |
| --- | --- | --- | --- |
| 内置 | `COMMANDS()` | [`src/commands.ts:258`](../../../claude-code-main/src/commands.ts#L258) | 模块级，无失败路径 |
| 技能目录 | `getSkillDirCommands(cwd)` | [`src/skills/loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638) | catch 后返回 `[]`（`getSkills:353` 内） |
| 插件技能 | `getPluginSkills()` | [`src/utils/plugins/loadPluginCommands.ts:840`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L840) | 同上 |
| 打包技能 | `getBundledSkills()` | [`src/skills/bundledSkills.ts:106`](../../../claude-code-main/src/skills/bundledSkills.ts#L106) | 启动期同步注册，无 I/O |
| 内置插件技能 | `getBuiltinPluginSkillCommands()` | [`src/plugins/builtinPlugins.ts:108`](../../../claude-code-main/src/plugins/builtinPlugins.ts#L108) | 只返回已启用插件的 |
| 工作流命令 | `getWorkflowCommands(cwd)` | [`src/commands.ts:401`](../../../claude-code-main/src/commands.ts#L401) | `feature('WORKFLOW_SCRIPTS')` 为假时 `Promise.resolve([])` |
| 插件命令 | `getPluginCommands()` | [`src/utils/plugins/loadPluginCommands.ts:414`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L414) | 由 `loadAllCommands` 的 `Promise.all` 直接抛出 |

**去重规则有三处，各不相同**：

1. `builtInCommandNames`(`:348`) 只服务于「判断某个名字是不是内置的」——[`processSlashCommand.tsx:330`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L330) 用它把遥测里的命令名归成 `'mcp' / 'custom' / 原名` 三档，避免把用户自定义命令名打进分析事件。
2. `loadAllCommands` **完全不去重**。同名命令的胜负由 `findCommand`(`:688`) 的 `Array.prototype.find` 决定——先出现者胜，而拼接顺序里插件在前、内置在后，所以**插件可以遮蔽内置**。`getCommand`(`:704`) 在找不到时抛 `ReferenceError` 并列出全部可用名。
3. dynamicSkills 这一层有显式去重：`baseCommandNames.has(s.name)`(`:495`)。

MCP 命令**不在** `getCommands` 里。它由 MCP 客户端连接后写进 `AppState.mcp.commands`([`src/main.tsx:2715`](../../../claude-code-main/src/main.tsx#L2715) 的 `uniqBy`)，再在 REPL 侧两次 `useMergedCommands` 合进来（[`REPL.tsx:833`](../../../claude-code-main/src/screens/REPL.tsx#L833)），合并规则是 `uniqBy([...initialCommands, ...mcpCommands], 'name')`([`src/hooks/useMergedCommands.ts:11`](../../../claude-code-main/src/hooks/useMergedCommands.ts#L11))——同样是「先出现者胜」，所以本地命令遮蔽 MCP 同名命令。

`INTERNAL_ONLY_COMMANDS`(`:225`) 的作用是**构建期裁剪清单**：里面 31 个（含 `.filter(Boolean)`）只对 `USER_TYPE === 'ant'` 且非 `IS_DEMO` 生效(`:343`)。它不控制可见性（那是 `isHidden`），控制的是「这个命令是否存在于这个构建产物里」。

**关键锚点**

[`COMMANDS @ src/commands.ts:258`](../../../claude-code-main/src/commands.ts#L258)、[`INTERNAL_ONLY_COMMANDS @ src/commands.ts:225`](../../../claude-code-main/src/commands.ts#L225)、[`builtInCommandNames @ src/commands.ts:348`](../../../claude-code-main/src/commands.ts#L348)、[`loadAllCommands @ src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449)、[`getCommands @ src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)、[`findCommand @ src/commands.ts:688`](../../../claude-code-main/src/commands.ts#L688)、[`uniqBy @ src/hooks/useMergedCommands.ts:11`](../../../claude-code-main/src/hooks/useMergedCommands.ts#L11)。

**为什么这么设计**

把「昂贵加载」（磁盘 I/O、动态 import）与「廉价过滤」（`availability` / `isEnabled`）拆成两层 memoize，是因为认证状态会在会话中途变（`/login`、`/logout`），而磁盘扫描不会。所以 `loadAllCommands` 按 cwd 缓存，`getCommands` 每次重算过滤——注释在 `:471-475` 明说了这一点。

**常见误解**

- 「每敲一次 `/xxx` 就去 `getCommands` 查一次」——**这是最容易搞错的一点**。`getCommands` 的调用点只有 [`main.tsx:1928`](../../../claude-code-main/src/main.tsx#L1928)（启动期 `commandsPromise`）、[`main.tsx:2029`](../../../claude-code-main/src/main.tsx#L2029)（`Promise.all` 汇合）、[`setup.ts:322`](../../../claude-code-main/src/setup.ts#L322)（预取）、[`cli/print.ts:1770`](../../../claude-code-main/src/cli/print.ts#L1770)（headless 重载）、[`tools/SkillTool/SkillTool.ts:92`](../../../claude-code-main/src/tools/SkillTool/SkillTool.ts#L92)、[`hooks/useSkillsChange.ts:33/49`](../../../claude-code-main/src/hooks/useSkillsChange.ts#L33)。**提交路径上一次都不调**。提交时用的是 REPL 的 `commands` 快照做 `findCommand`。
- 「命令表是排序好的」——没有排序。`getCommand` 抛错时的可用列表才 `localeCompare` 排了一次(`:717`)。typeahead 的排序在 UI 侧，不在这里。

### 3.5 阶段五：可用性过滤的两道闸（`availability` 与 `isEnabled`）

**做什么**

`getCommands:484` 用一句话串了两道闸：`meetsAvailabilityRequirement(_) && isCommandEnabled(_)`。

**第一道 `meetsAvailabilityRequirement`(`:417`)** 只看 `cmd.availability`，是「**谁**能用」（静态、认证维度）：

- `!cmd.availability` → 直接 `true`（绝大多数命令）。
- `'claude-ai'` → `isClaudeAISubscriber()`。
- `'console'` → `!isClaudeAISubscriber() && !isUsing3PServices() && isFirstPartyAnthropicBaseUrl()`，即直连 `api.anthropic.com` 的 Console key 用户；把 Bedrock/Vertex/Foundry 和自建 base URL 网关都排除掉。
- 数组是 **OR** 语义：命中任一即通过；全不命中返回 `false`。

本树声明了 `availability` 的只有 7 个：`remote-setup`、`upgrade`、`install-github-app`、`usage`、`install-slack-app`、`desktop`、`fast`、`voice`、`chrome`（其中 `install-github-app`、`fast` 是 `['claude-ai','console']`，其余是 `['claude-ai']`）。

**第二道 `isCommandEnabled`([`src/types/command.ts:214`](../../../claude-code-main/src/types/command.ts#L214))** 是 `cmd.isEnabled?.() ?? true`，即「**现在**开不开」（动态：环境变量、GrowthBook、平台、非交互会话）。它在 `getCommands` 里执行，但**不在任何 memoize 内**，所以 GrowthBook 刷新后只需清 memo 就能立刻反映。显式声明 `isEnabled` 的命令有 20 余个，口径分四类：

| 口径 | 代表命令 | 锚点 |
| --- | --- | --- |
| 非交互会话不显示 | `/context`、`/chrome`、`/extra-usage`（交互版） | `isEnabled` @ [`src/commands/context/index.ts:7`](../../../claude-code-main/src/commands/context/index.ts#L7) |
| 环境变量开关 | `/compact`（`DISABLE_COMPACT`）、`/doctor`（`DISABLE_DOCTOR_COMMAND`） | `isEnabled` @ [`src/commands/compact/index.ts:9`](../../../claude-code-main/src/commands/compact/index.ts#L9) |
| 平台能力 | `/desktop`（`isSupportedPlatform`） | `isEnabled` @ [`src/commands/desktop/index.ts:19`](../../../claude-code-main/src/commands/desktop/index.ts#L19) |
| 远程/会话状态 | `/session`（`getIsRemoteMode`）、`/ultrareview` | `isEnabled` @ [`src/commands/session/index.ts:9`](../../../claude-code-main/src/commands/session/index.ts#L9) |

`isHidden` 与 `isEnabled` 是**两回事**：`isHidden` 不影响 `getCommands` 的返回，只影响展示位（[`useTypeahead.tsx:381`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L381)、[`HelpV2.tsx:60`](../../../claude-code-main/src/components/HelpV2/HelpV2.tsx#L60)）。`/output-style`、`/heapdump`、`/rate-limit-options`、`/thinkback-play` 是 `isHidden: true` 的常量；`/cost`([`src/commands/cost/index.ts:12`](../../../claude-code-main/src/commands/cost/index.ts#L12))、`/context`(非交互版) 用 getter 动态算。

第三道闸在 headless：[`main.tsx:2622`](../../../claude-code-main/src/main.tsx#L2622) 把 `type === 'prompt' && !disableNonInteractive` 或 `type === 'local' && supportsNonInteractive` 的命令单独筛一份给 `-p` 模式；`local-jsx` 在 print 模式下被整体排除（[`processUserInput.ts:461`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L461) 的注释解释了这个前提）。

**关键锚点**

[`meetsAvailabilityRequirement @ src/commands.ts:417`](../../../claude-code-main/src/commands.ts#L417)、[`isCommandEnabled @ src/types/command.ts:214`](../../../claude-code-main/src/types/command.ts#L214)、[`CommandAvailability @ src/types/command.ts:169`](../../../claude-code-main/src/types/command.ts#L169)、[`availability @ src/commands/usage/index.ts:7`](../../../claude-code-main/src/commands/usage/index.ts#L7)、[`isEnabled @ src/commands/compact/index.ts:9`](../../../claude-code-main/src/commands/compact/index.ts#L9)、[`commandsHeadless @ src/main.tsx:2622`](../../../claude-code-main/src/main.tsx#L2622)。

**为什么这么设计**

把两类闸分开的动机写在 [`src/types/command.ts:154-168`](../../../claude-code-main/src/types/command.ts#L154-L168) 的注释里：`availability` 是「who can use this（auth/provider requirement, static）」，`isEnabled` 是「is this turned on right now（GrowthBook, platform, env vars）」。`meetsAvailabilityRequirement` 必须**先**执行，注释(`:411-416`)说「provider-gated commands are hidden regardless of feature-flag state」——否则一个既需要 claude.ai 订阅、又受 GrowthBook 控制的命令，在自建网关上可能因为 flag 打开而短暂可见。

**常见误解**

- 「`availability` 是订阅等级」——不完全是。`'console'` 不是等级，是「直连 1P API 而非 claude.ai OAuth」这个**认证方式**；它连 `isUsing3PServices()` 都要一起判。
- 「`isEnabled` 返回 false 等于命令不存在」——等于「不返回给你」，但 `findCommand` 若拿到一份**旧快照**仍能找到它并执行（因为 `processSlashCommand` 不复查 `isEnabled`）。这是为什么 `useSkillsChange` 要在 GrowthBook 刷新后重建列表。

### 3.6 阶段六：缓存失效（`clearCommandMemoizationCaches` 何时必须调用）

**做什么**

`clearCommandMemoizationCaches`(`:523`) 只清三层：

```text
loadAllCommands.cache        (:524)
getSkillToolCommands.cache   (:525)
getSlashCommandToolSkills.cache (:526)
clearSkillIndexCache?.()     (:529)
```

它**不**碰 `getPluginCommands` / `getPluginSkills` / `getSkillDirCommands` 的缓存。后者由 `clearCommandsCache`(`:534`) 负责，它 = 前者 + `clearPluginCommandCache` + `clearPluginSkillsCache` + `clearSkillCaches`(`:535-538`)。

第四行的 `clearSkillIndexCache` 必须单独写，原因在注释里(`:527-530`)：`getSkillIndex` 是**建立在** `getSkillToolCommands` **之上**的另一层 memoize，只清内层对它是 no-op（外层直接返回缓存结果，根本走不到被清的内层）。

四种调用场景，口径不同：

| 场景 | 用哪个 | 锚点 | 理由 |
| --- | --- | --- | --- |
| 技能文件磁盘变更 | `clearCommandsCache` | [`src/hooks/useSkillsChange.ts:32`](../../../claude-code-main/src/hooks/useSkillsChange.ts#L32) | 内容变了，必须重扫描 |
| GrowthBook 刷新 | `clearCommandMemoizationCaches` | [`src/hooks/useSkillsChange.ts:48`](../../../claude-code-main/src/hooks/useSkillsChange.ts#L48) | 只有 `isEnabled()` 的判定可能变，磁盘不必重读 |
| 动态技能加载完成 | `clearCommandMemoizationCaches` | [`src/utils/skills/skillChangeDetector.ts:97`](../../../claude-code-main/src/utils/skills/skillChangeDetector.ts#L97) | 见下 |
| `/clear` 命令 | `clearCommandsCache` | `clearCommandsCache` @ [`src/commands/clear/caches.ts:60`](../../../claude-code-main/src/commands/clear/caches.ts#L60) | 整场会话状态重置 |

动态技能那一处为什么**不能**用 `clearCommandsCache`：注释(`:94-96`)说得直接——`clearCommandsCache` 会连带 `clearSkillCaches()`，而后者会把「刚刚加载进来的动态技能」本身抹掉，于是清了又没了。

**关键锚点**

[`clearCommandMemoizationCaches @ src/commands.ts:523`](../../../claude-code-main/src/commands.ts#L523)、[`clearCommandsCache @ src/commands.ts:534`](../../../claude-code-main/src/commands.ts#L534)、[`clearCommandMemoizationCaches @ src/hooks/useSkillsChange.ts:48`](../../../claude-code-main/src/hooks/useSkillsChange.ts#L48)、[`clearCommandMemoizationCaches @ src/utils/skills/skillChangeDetector.ts:97`](../../../claude-code-main/src/utils/skills/skillChangeDetector.ts#L97)、[`clearSessionCaches @ src/commands/clear/caches.ts:47`](../../../claude-code-main/src/commands/clear/caches.ts#L47)。

**为什么这么设计**

memoize key 是 `cwd`，而 `cwd` 只在启动与 `--worktree` 时变，所以「加载」可以长期缓存；但认证/flag 会变，所以把过滤放在 memo 外。两级缓存 + 两种清理函数的组合，本质是用「清哪一层」表达「什么变了」：内容变了清到底，开关变了只清滤网。

**常见误解**

- 「清缓存是统一的，调哪个都行」——不是。清错了要么白扫盘（用 `clearCommandsCache` 处理 flag 变化），要么把动态技能抹掉（用 `clearCommandsCache` 处理动态技能加载），要么留下陈旧的外层索引（只清内层不清 `clearSkillIndexCache`）。
- 「`clearCommandMemoizationCaches` 会刷新 UI 上的命令列表」——不会。它只清缓存，`onCommandsChange` 通知是调用方做的([`useSkillsChange.ts:34`](../../../claude-code-main/src/hooks/useSkillsChange.ts#L34))。

### 3.7 阶段七：命令执行后怎么回到主循环（五种回灌方式）

**做什么**

`processUserInput` 返回 `ProcessUserInputBaseResult`(`:64`)，字段只有 7 个：`messages` / `shouldQuery` / `allowedTools` / `model` / `effort` / `resultText` / `nextInput` / `submitNextInput`。`executeUserInput` 拿到后按 `newMessages.length` 二分(`:541`)：

```text
newMessages.length > 0  → resetHistory + 清 toolJSX + onQuery(newMessages, ..., shouldQuery, allowedTools, model)(:560)
newMessages.length === 0 → cancelReservation(:578) + 清 toolJSX + setAbortController(null)(:585)
```

五种对主循环的作用方式，各举一例：

| 方式 | 机制 | 例子 | 锚点 |
| --- | --- | --- | --- |
| 只返回消息，不查模型 | `type: 'text'` | `shouldQuery:false`：`/vim` 返回 text 结果，再变成 `<local-command-stdout>` | [`src/commands/vim/vim.ts:30`](../../../claude-code-main/src/commands/vim/vim.ts#L30) |
| 注入 prompt 让模型继续 | `allowedTools` | `shouldQuery:true`：`/commit` 用 `getPromptForCommand` 产出文本并附带工具许可 | [`src/utils/processUserInput/processSlashCommand.tsx:916`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L916) |
| 直接改 AppState / config | `saveGlobalConfig` | `/vim` 写 `editorMode`；`/clear` 重置 `tasks`（`setAppState`，[`conversation.ts:135`](../../../claude-code-main/src/commands/clear/conversation.ts#L135)） | [`src/commands/vim/vim.ts:19`](../../../claude-code-main/src/commands/vim/vim.ts#L19) |
| 完全不留痕 | `type: 'skip'` | 返回 skip → `messages: []`；`/rewind` 只 `openMessageSelector()` | [`src/commands/rewind/rewind.ts:12`](../../../claude-code-main/src/commands/rewind/rewind.ts#L12) |
| 退出进程 | `gracefulShutdown` | `/exit` → `ExitFlow` → `await gracefulShutdown(0,'prompt_input_exit')` | [`src/commands/exit/exit.tsx:30`](../../../claude-code-main/src/commands/exit/exit.tsx#L30) |

`/clear` 是比较特殊的一种：它**既有消息也可能没有**，因为 `clearConversation`([`src/commands/clear/conversation.ts:49`](../../../claude-code-main/src/commands/clear/conversation.ts#L49)) 内部先 `setMessages(() => [])`(`:109`) 再逐项清 AppState——从 `executeUserInput` 的视角它就是一条产生消息（或全空）的 local 命令，`setMessages` 是命令自己发起的副作用，不走返回值。

`allowedTools` 的流转值得单独看：`getMessagesForPromptSlashCommand`(`:827`) 里 `parseToolListFromCLI(command.allowedTools)`(`:887`)，既塞进返回值的 `allowedTools`(`:916`)，又额外造一条 `command_permissions` 附件(`:908`)；`executeUserInput` 把返回值里的 `allowedTools` 直接传给 `onQuery` 的第 4 参([`handlePromptSubmit.ts:564`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L564))。**这就是「技能可以临时提权」的实现点**。

`nextInput` 是链式入口：`/discover` 之类命令执行完可以建议下一条输入，`submitNextInput` 决定是 `enqueue` 还是只回填输入框([`handlePromptSubmit.ts:589-594`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L589-L594))。

**关键锚点**

[`ProcessUserInputBaseResult @ src/utils/processUserInput/processUserInput.ts:64`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L64)、[`onQuery @ src/utils/handlePromptSubmit.ts:560`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L560)、[`cancelReservation @ src/utils/handlePromptSubmit.ts:578`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L578)、[`nextInput @ src/utils/handlePromptSubmit.ts:589`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L589)、[`command_permissions @ src/utils/processUserInput/processSlashCommand.tsx:908`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L908)。

**为什么这么设计**

`shouldQuery` 而不是「有没有消息」来决定是否查模型，是因为**有消息但不必查模型**是常态（所有 `local` 命令的输出都是这个消息形态）。反过来「没消息但要查模型」也要支持——`local-jsx` 的 `display:'skip'` 加 `shouldQuery:true` 就是这种组合([`processSlashCommand.tsx:564-571`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L564-L571))。

**常见误解**

- 「命令执行完就 `return` 到 UI 重新渲染」——不是。除了 immediate 命令，其余全部走 `onQuery`。`local` 命令的「立即返回」是通过 `shouldQuery:false` 实现的：`onQuery` 仍被调用，只是带着 `shouldQuery=false` 进去。
- 「`/model`、`/theme` 这类是直接改 React state 就完了」——`/theme` 是 `local-jsx`，走 `onDone` 回调([`src/commands/theme/theme.tsx:54`](../../../claude-code-main/src/commands/theme/theme.tsx#L54))；`/model` 同时改 AppState 与 `onDone` 报文案([`src/commands/model/model.tsx:53`](../../../claude-code-main/src/commands/model/model.tsx#L53))。

### 3.8 阶段八：命令队列（何时排队、何时消费）

**做什么**

队列是一个**模块级数组**([`src/utils/messageQueueManager.ts:53`](../../../claude-code-main/src/utils/messageQueueManager.ts#L53))，不依赖 React 状态，通过 `useSyncExternalStore` 暴露给组件(`:71`)给非 React 代码直接读(`:90`)。

**什么时候排队**：[`handlePromptSubmit.ts:313`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L313) 那一道——`queryGuard.isActive || isExternalLoading`。此时 `mode` 必须是 `prompt` 或 `bash`(`:315`)，否则直接丢弃。`enqueue`(`:128`) 默认优先级 `'next'`；`enqueuePendingNotification`(`:142`) 默认 `'later'`，让用户输入永远优先于系统消息。优先级语义写在 [`src/types/textInputTypes.ts:276-293`](../../../claude-code-main/src/types/textInputTypes.ts#L276-L293)：`now` 会中断当前工具调用，`next` 在当前工具调用结束后插队，`later` 等这一轮结束。

**什么时候消费**：`useQueueProcessor`([`src/hooks/useQueueProcessor.ts:28`](../../../claude-code-main/src/hooks/useQueueProcessor.ts#L28)) 的 `useEffect`(`:48`) 三个前置条件——`!isQueryActive`、`!hasActiveLocalJsxUI`、队列非空——满足就调 `processQueueIfReady`(`:60`)。

`processQueueIfReady`([`src/utils/queueProcessor.ts:52`](../../../claude-code-main/src/utils/queueProcessor.ts#L52)) 的批处理规则：

- 只处理主线程命令（`cmd.agentId === undefined`，`:61`），否则子代理通知会把整个队列卡住（注释 `:55-60` 解释了这个死锁）。
- **斜杠命令与 bash 模式逐条处理**(`:70`)：bash 需要各自独立的错误隔离、退出码与进度 UI；斜杠命令因为每条都要单独走 `processSlashCommand`。
- 其余按「与最高优先级项**同 mode**」整批抽干(`:78`)，一次 `executeInput(commands)`。不同 mode 绝不混批。

headless 是另一套消费循环：[`src/cli/print.ts:1934`](../../../claude-code-main/src/cli/print.ts#L1934) 的 `drainCommandQueue`，用 `do-while` 逐条 `dequeue`，只允许 `prompt` / `orphaned-permission` / `task-notification` 三种 mode（否则抛 `'only prompt commands are supported in streaming mode'`），并会把连续的 prompt 合并成一次 `ask()`。

**关键锚点**

[`enqueue @ src/utils/messageQueueManager.ts:128`](../../../claude-code-main/src/utils/messageQueueManager.ts#L128)、[`dequeue @ src/utils/messageQueueManager.ts:167`](../../../claude-code-main/src/utils/messageQueueManager.ts#L167)、[`isSlashCommand @ src/utils/messageQueueManager.ts:541`](../../../claude-code-main/src/utils/messageQueueManager.ts#L541)、[`processQueueIfReady @ src/utils/queueProcessor.ts:52`](../../../claude-code-main/src/utils/queueProcessor.ts#L52)、[`useQueueProcessor @ src/hooks/useQueueProcessor.ts:28`](../../../claude-code-main/src/hooks/useQueueProcessor.ts#L28)、[`executeQueuedInput @ src/screens/REPL.tsx:3861`](../../../claude-code-main/src/screens/REPL.tsx#L3861)。

**为什么这么设计**

`QueryGuard`([`src/utils/QueryGuard.ts:29`](../../../claude-code-main/src/utils/QueryGuard.ts#L29)) 是这套东西的核心。它有三态 `idle` → `dispatching` → `running`，`isActive` 对后两态都为真。`reserve()`(`:38`) 在 `processUserInput` **之前**就被调用([`handlePromptSubmit.ts:437`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L437))，因为 `processBashCommand` 会 `await BashTool.call()`、`processSlashCommand` 会 `await getMessagesForSlashCommand`——如果不提前占位，这两个 `await` 期间的第二次 `handlePromptSubmit` 会看到 `idle` 从而并发起第二个 `executeUserInput`。注释(`:430-436`)把这个理由写得很清楚。

**常见误解**

- 「排队的东西是原始文本」——是 `QueuedCommand`([`src/types/textInputTypes.ts:299`](../../../claude-code-main/src/types/textInputTypes.ts#L299))，字段包括 `value`（可能是 `ContentBlockParam[]`）、`mode`、`priority`、`pastedContents`、`skipSlashCommands`、`bridgeOrigin`、`isMeta`、`workload`。图片**不**在这里缩放，延迟到执行时([`handlePromptSubmit.ts:335`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L335) 注释)。
- 「按 ESC 会清空队列」——`clearCommandQueue`(`:322`) 确实存在，但 `popAllEditable`(`:428`) 更常用：把可编辑的队列项合并回输入框，`task-notification` 这类不可编辑的留在队列里。
- 「队列只在 REPL 里」——`cli/print.ts` 也用它，且消费策略不同。

### 3.9 阶段九：复杂命令完整剖析——`/compact`

**做什么**

分三段：**定义（元数据 + 懒加载）→ 执行（三条压缩路径）→ 状态更新（回到消息流）**。

**第一段：定义**。`src/commands/compact/index.ts` 只有 15 行：

```ts
const compact = {
  type: 'local',
  name: 'compact',
  description: 'Clear conversation history but keep a summary in context. …',
  isEnabled: () => !isEnvTruthy(process.env.DISABLE_COMPACT),   // :9
  supportsNonInteractive: true,
  argumentHint: '<optional custom summarization instructions>',
  load: () => import('./compact.js'),                            // :12
} satisfies Command
```

注意 `load()` 是**动态 import**：`/compact` 的实现在会话中从没被用过之前根本不进内存。全树 67 个命令用了这种 `load: () => import(...)` 形态。`satisfies Command` 保证结构对齐 `Command` 联合（[`src/types/command.ts:205`](../../../claude-code-main/src/types/command.ts#L205)）。

**第二段：执行**。`processSlashCommand` 落到 `case 'local'`(`:657`)，先造 `userMessage`（`isSensitive` 时把 args 打码，`:659`），然后 `await command.load()` 再 `mod.call(args, context)`(`:668-669`)。[`compact.ts:40`](../../../claude-code-main/src/commands/compact/compact.ts#L40) 的 `call` 内部依次：

1. `getMessagesAfterCompactBoundary(messages)`(`:46`)——按压缩边界投影，不复述已被有意删除的内容。
2. `messages.length === 0` 直接抛 `'No messages to compact'`(`:49`)。
3. 无自定义指令时先试 `trySessionMemoryCompaction`(`:58`)，成功则 `runPostCompactCleanup()`(`:64`) 并返回 `{type:'compact', compactionResult, displayText}`(`:78`)。
4. `reactiveCompact?.isReactiveOnlyMode()`(`:87`) 为真则走 `compactViaReactive`。
5. 兜底：`microcompactMessages(messages, context)`(`:98`) 先降 token，再 `compactConversation(...)`(`:101`)，然后 `runPostCompactCleanup()`(`:118`)，返回同样的 `compact` 结果(`:120-123`)。
6. 异常分支按 `abortController.signal.aborted` / `ERROR_MESSAGE_NOT_ENOUGH_MESSAGES` / `ERROR_MESSAGE_INCOMPLETE_RESPONSE` 分类。

**第三段：状态更新**。这是 `/compact` 与普通 local 命令的分水岭——`LocalCommandResult`([`src/types/command.ts:16`](../../../claude-code-main/src/types/command.ts#L16)) 是判别联合，`compact` 分支比 `text` 分支多带 `compactionResult`。回到 [`processSlashCommand.tsx:679`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L679)：

```text
:682  把 syntheticCaveatMessage + userMessage + displayText 拼成 slashCommandMessages
:691  compactionResultWithSlashMessages = {...result.compactionResult,
         messagesToKeep: [...(原有), ...slashCommandMessages]}
:699  resetMicrocompactState()          ← 全量压缩替换了所有消息，旧 tool ID 失效
:701  messages: buildPostCompactMessages(...)   ← 不是追加，是**整体替换**
```

`shouldQuery:false`(`:702`)——压缩完不自动查模型。随后 `executeUserInput` 看到 `newMessages.length > 0` 走 `onQuery`([`handlePromptSubmit.ts:560`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L560))，`onQuery` 内部再按 `shouldQuery=false` 决定不进流。`timestamp: new Date(Date.now()+100)`(`:689`) 这个 +100ms 是为了让 `--resume` 找到正确的叶子节点（注释 `:684-688`）。

**对照 `/context`**（`local-jsx` 型）：[`context/index.ts:4`](../../../claude-code-main/src/commands/theme/index.ts#L4) 定义 `type:'local-jsx'`，`:12` 又导出一个同名 `contextNonInteractive`（`type:'local'`），靠 `isEnabled`/`isHidden` 的互补 getter 做「交互/非交互二选一」。[`context.tsx:30`](../../../claude-code-main/src/commands/context/context.tsx#L30) 的 `call(onDone, context)` 先 `toApiView(messages)`(`:39`) 复刻 `query.ts` 的上下文变换（含 `feature('CONTEXT_COLLAPSE')` 的 `projectView`），再 `analyzeContextUsage`、`renderToAnsiString`，最后 `onDone(output)`(`:61`) 把 ANSI 字符串当结果交出去。也就是说：**local-jsx 命令自己渲染，`onDone` 才是回到消息流的唯一出口**。

**关键锚点**

[`compact @ src/commands/compact/index.ts:6`](../../../claude-code-main/src/commands/compact/index.ts#L6)、[`load @ src/commands/compact/index.ts:12`](../../../claude-code-main/src/commands/compact/index.ts#L12)、[`local case @ src/utils/processUserInput/processSlashCommand.tsx:657`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L657)、[`result.type === 'compact' @ src/utils/processUserInput/processSlashCommand.tsx:679`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L679)、[`buildPostCompactMessages @ src/utils/processUserInput/processSlashCommand.tsx:701`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L701)、[`compact.call @ src/commands/compact/compact.ts:40`](../../../claude-code-main/src/commands/compact/compact.ts#L40)、[`compactConversation @ src/commands/compact/compact.ts:101`](../../../claude-code-main/src/commands/compact/compact.ts#L101)、[`context @ src/commands/context/index.ts:4`](../../../claude-code-main/src/commands/context/index.ts#L4)、[`context.call @ src/commands/context/context.tsx:30`](../../../claude-code-main/src/commands/context/context.tsx#L30)、[`onDone @ src/commands/context/context.tsx:61`](../../../claude-code-main/src/commands/context/context.tsx#L61)。

**为什么这么设计**

`LocalCommandResult` 要做成判别联合而不是统一返回 string，就是因为 `/compact` 必须把**结构化的 `CompactionResult`** 交给主循环去整体替换消息数组——如果压成字符串，`buildPostCompactMessages` 就拿不到 `messagesToKeep`、`summary` 这些字段。同理 `{type:'skip'}` 是第三种必要形态：`/rewind` 这类只产生 UI 副作用的命令不能凭空造一条「空输出」消息污染 transcript。

**常见误解**

- 「`/compact` 是 `local` 所以不碰模型」——错。它内部会调压缩模型（`compactConversation`），`shouldQuery:false` 只表示**压缩完不再额外查一轮**。
- 「`local-jsx` 与 `local` 的区别是会渲染 UI」——那只是表象。关键区别在**返回值类型**：`local-jsx` 的 `call` 返回 `React.ReactNode` 且必须调 `onDone`([`src/types/command.ts:131`](../../../claude-code-main/src/types/command.ts#L131))，`local` 的 `call` 返回 `Promise<LocalCommandResult>`(`:62`)。`local-jsx` 无法返回 `'compact'` 类型。

### 3.10 阶段十：受 feature flag 控制的命令（编译期裁剪）

**做什么**

`feature('XXX')` 是 Bun 的**编译期常量**，用法是「条件 `require` + 可能为 null」：

```ts
const voiceCommand = feature('VOICE_MODE')
  ? require('./commands/voice/index.js').default
  : null
```

然后 `COMMANDS()` 里用 `...(voiceCommand ? [voiceCommand] : [])` 展开([`src/commands.ts:323`](../../../claude-code-main/src/commands.ts#L323))。为假时整段代码被 DCE 删掉，`require` 的模块连 chunk 都不生成。

本树命令表里出现的 flag（每个都是「为真才存在」，**都不是默认路径**）：

| # | flag | 影响的命令 | 锚点 |
| --- | --- | --- | --- |
| 1 | `VOICE_MODE` | `/voice` | [`src/commands.ts:80`](../../../claude-code-main/src/commands.ts#L80) |
| 2 | `BRIDGE_MODE` | `/remote-control` | [`src/commands.ts:73`](../../../claude-code-main/src/commands.ts#L73) |
| 3 | `DAEMON` **且** `BRIDGE_MODE` | `/remoteControlServer` | [`src/commands.ts:76`](../../../claude-code-main/src/commands.ts#L76) |
| 4 | `KAIROS` | `/assistant` | [`src/commands.ts:70`](../../../claude-code-main/src/commands.ts#L70) |
| 5 | `KAIROS` 或 `KAIROS_BRIEF` | `/brief` | [`src/commands.ts:66`](../../../claude-code-main/src/commands.ts#L66) |
| 6 | `PROACTIVE` 或 `KAIROS` | `proactive` | [`src/commands.ts:62`](../../../claude-code-main/src/commands.ts#L62) |
| 7 | `WORKFLOW_SCRIPTS` | 工作流命令 + `getWorkflowCommands` 加载器 | [`src/commands.ts:86`](../../../claude-code-main/src/commands.ts#L86)、[`src/commands.ts:401`](../../../claude-code-main/src/commands.ts#L401) |
| 8 | `ULTRAPLAN` | `/ultraplan` + 关键字改写分支 | [`src/commands.ts:104`](../../../claude-code-main/src/commands.ts#L104)、[`src/utils/processUserInput/processUserInput.ts:467`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L467) |
| 9 | `UDS_INBOX` | `/peers` | [`src/commands.ts:108`](../../../claude-code-main/src/commands.ts#L108) |
| 10 | `FORK_SUBAGENT` | `/fork` | [`src/commands.ts:113`](../../../claude-code-main/src/commands.ts#L113) |
| 11 | `BUDDY` | `/buddy` | [`src/commands.ts:118`](../../../claude-code-main/src/commands.ts#L118) |
| 12 | `TORCH` | `torch` | [`src/commands.ts:107`](../../../claude-code-main/src/commands.ts#L107) |
| 13 | `HISTORY_SNIP` | `forceSnip`（并入 `INTERNAL_ONLY_COMMANDS`） | [`src/commands.ts:83`](../../../claude-code-main/src/commands.ts#L83)、[`src/commands.ts:235`](../../../claude-code-main/src/commands.ts#L235) |
| 14 | `CCR_REMOTE_SETUP` | `/web-setup` | [`src/commands.ts:91`](../../../claude-code-main/src/commands.ts#L91) |
| 15 | `KAIROS_GITHUB_WEBHOOKS` | `subscribePr`（并入 internal 清单） | [`src/commands.ts:101`](../../../claude-code-main/src/commands.ts#L101) |
| 16 | `getMcpSkillCommands` | `feature('MCP_SKILLS')` 为假时整体短路 | [`src/commands.ts:547`](../../../claude-code-main/src/commands.ts#L547) |
| 17 | `EXPERIMENTAL_SKILL_SEARCH` | `clearSkillIndexCache`（缓存失效链的一环） | [`src/commands.ts:96`](../../../claude-code-main/src/commands.ts#L96) |

命令**内部**还有一层 flag，作用域更细：`CONTEXT_COLLAPSE`（`/context` 的 `projectView`，[`src/commands/context/context.tsx:20`](../../../claude-code-main/src/commands/context/context.tsx#L20)）、`PROMPT_CACHE_BREAK_DETECTION`（`/compact` 后的 `notifyCompaction`，[`src/commands/compact/compact.ts:67`](../../../claude-code-main/src/commands/compact/compact.ts#L67)）、`REACTIVE_COMPACT`（`/compact` 的 reactive 路径，[`src/commands/compact/compact.ts:87`](../../../claude-code-main/src/commands/compact/compact.ts#L87) 附近）、`NEW_INIT`（`/init` 的 prompt 与描述，[`src/commands/init.ts:230`](../../../claude-code-main/src/commands/init.ts#L230)）、`COORDINATOR_MODE`（技能简化摘要，[`src/utils/processUserInput/processSlashCommand.tsx:837`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L837)）、`COMMIT_ATTRIBUTION`（[`REPL.tsx:3379`](../../../claude-code-main/src/screens/REPL.tsx#L3379)）。

**关键锚点**

[`VOICE_MODE 条件 require @ src/commands.ts:80`](../../../claude-code-main/src/commands.ts#L80)、[`feature('MCP_SKILLS') @ src/commands.ts:550`](../../../claude-code-main/src/commands.ts#L550)、[`feature('WORKFLOW_SCRIPTS') @ src/commands.ts:401`](../../../claude-code-main/src/commands.ts#L401)、[`INTERNAL_ONLY 里的 forceSnip @ src/commands.ts:235`](../../../claude-code-main/src/commands.ts#L235)、[`feature('ULTRAPLAN') @ src/utils/processUserInput/processUserInput.ts:468`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L468)。

**为什么这么设计**

注释在 [`src/commands.ts:57`](../../../claude-code-main/src/commands.ts#L57) 写着 `// Dead code elimination: conditional imports`。这不是运行时开关，而是**产物体积**控制：`insights.ts` 有 113KB，[`commands.ts:186-202`](../../../claude-code-main/src/commands.ts#L186-L202) 干脆用了一个手写的 `usageReport` 惰性 shim 代替静态 import，注释明说「defers the heavy module until `/insights` is actually invoked」。

**常见误解**

- 「`feature()` 是运行时读配置」——不是。它是编译期常量，`feature('X') ? A : B` 在构建时就被折叠成其中一个分支。所以本树里看到的 `? require(...) : null` 在**另一个构建里可能整段不存在**，不能据此说「某命令在某版本可用」。
- 「`INTERNAL_ONLY_COMMANDS` 是 flag 控制」——一半是。它整体受 `USER_TYPE==='ant' && !IS_DEMO`(`:343`) 控制，但**数组内部**还有 `forceSnip`/`ultraplan`/`subscribePr` 三个自身受 flag 控制后再 `.filter(Boolean)`(`:255`)。

### 3.11 阶段十一：命令族分类表（`src/commands/` 全景）

**做什么**

`src/commands/` 下有 **86 个目录 + 15 个单文件**，共 26,449 行。按 `type` 分布：`local-jsx` 56 个文件、`local` 19 个、`prompt` 8 个（同一文件可被 `createMovedToPluginCommand` 复用）。按**功能族**归类如下（不是按 type）：

| 族 | 代表命令（2–3 个） | 代码位置 | 共同点 |
| --- | --- | --- | --- |
| **会话与上下文** | `/compact`、`/context`、`/clear` | [`src/commands/compact/index.ts:9`](../../../claude-code-main/src/commands/compact/index.ts#L9)、[`src/commands/context/index.ts:4`](../../../claude-code-main/src/commands/context/index.ts#L4)、[`src/commands/clear/index.ts:10`](../../../claude-code-main/src/commands/clear/index.ts#L10) | 都要读 `context.messages` 并改写消息数组；都依赖 `getMessagesAfterCompactBoundary` 做边界投影 |
| **配置与偏好** | `/config`、`/theme`、`/model` | `name` @ [`src/commands/config/index.ts:6`](../../../claude-code-main/src/commands/config/index.ts#L6)、[`src/commands/theme/index.ts:4`](../../../claude-code-main/src/commands/theme/index.ts#L4)、[`src/commands/model/index.ts:7`](../../../claude-code-main/src/commands/model/index.ts#L7) | 全是 `local-jsx`，都通过 `onDone` 回一句确认文案，真状态写 `saveGlobalConfig` 或 `setAppState` |
| **账户与计费** | `/login`、`/upgrade`、`/usage` | `name` @ [`src/commands/login/index.ts:8`](../../../claude-code-main/src/commands/login/index.ts#L8)、[`src/commands/upgrade/index.ts:9`](../../../claude-code-main/src/commands/upgrade/index.ts#L9)、[`src/commands/usage/index.ts:7`](../../../claude-code-main/src/commands/usage/index.ts#L7) | 多数带 `availability:['claude-ai']`；都在 `COMMANDS()` 里受 `!isUsing3PServices()` 或 auth 判断影响 |
| **权限与安全** | `/permissions`、`/sandbox`、`/privacy-settings` | `name` @ [`src/commands/permissions/index.ts:5`](../../../claude-code-main/src/commands/permissions/index.ts#L5)、[`src/commands/sandbox-toggle/index.ts:39`](../../../claude-code-main/src/commands/sandbox-toggle/index.ts#L39) | 改 `toolPermissionContext`；`/sandbox` 用 `get isHidden()` 动态判平台 |
| **插件与技能** | `/plugin`、`/skills`、`/reload-plugins` | `name` @ [`src/commands/plugin/index.tsx:4`](../../../claude-code-main/src/commands/plugin/index.tsx#L4)、[`src/commands/skills/index.ts:5`](../../../claude-code-main/src/commands/skills/index.ts#L5)、[`src/commands/reload-plugins/index.ts:9`](../../../claude-code-main/src/commands/reload-plugins/index.ts#L9) | 都要与 `clearCommandsCache`/`clearPluginCommandCache` 协作；`/plugin` 带 `immediate:true` |
| **MCP 与 IDE** | `/mcp`、`/ide`、`/chrome` | `name` @ [`src/commands/mcp/index.ts:5`](../../../claude-code-main/src/commands/mcp/index.ts#L5)、[`src/commands/ide/index.ts:5`](../../../claude-code-main/src/commands/ide/index.ts#L5)、[`src/commands/chrome/index.ts:7`](../../../claude-code-main/src/commands/chrome/index.ts#L7) | 反映**外部连接状态**，`/chrome` 还受 `!getIsNonInteractiveSession()` 门控 |
| **工作区与目录** | `/add-dir`、`/files`、`/diff` | `name` @ [`src/commands/add-dir/index.ts:5`](../../../claude-code-main/src/commands/add-dir/index.ts#L5)、[`src/commands/files/index.ts:5`](../../../claude-code-main/src/commands/files/index.ts#L5)、[`src/commands/diff/index.ts:5`](../../../claude-code-main/src/commands/diff/index.ts#L5) | 依赖 `cwd`/`getOriginalCwd`；`/files` 是 ant-only，`/add-dir` 会改权限上下文 |
| **Git 与 PR** | `/commit`、`/review`、`/pr-comments` | `type` @ [`src/commands/commit.ts:58`](../../../claude-code-main/src/commands/commit.ts#L58)、[`src/commands/review.ts:34`](../../../claude-code-main/src/commands/review.ts#L34)、[`src/commands/pr_comments/index.ts:3`](../../../claude-code-main/src/commands/pr_comments/index.ts#L3) | `prompt` 型（除 ultrareview），都靠 `getPromptForCommand` 产出指令文本 + `allowedTools` |
| **会话恢复与分支** | `/resume`、`/rewind`、`/branch` | `name` @ [`src/commands/resume/index.ts:5`](../../../claude-code-main/src/commands/resume/index.ts#L5)、[`src/commands/rewind/rewind.ts:12`](../../../claude-code-main/src/commands/rewind/rewind.ts#L12)、[`src/commands/branch/index.ts:6`](../../../claude-code-main/src/commands/branch/index.ts#L6) | 都与 transcript 历史交互；`/rewind` 返回 `{type:'skip'}`，`/branch` 在 `FORK_SUBAGENT` 为真时多一个别名 |
| **诊断与遥测** | `/doctor`、`/status`、`/stats` | `name` @ [`src/commands/doctor/index.ts:5`](../../../claude-code-main/src/commands/doctor/index.ts#L5)、[`src/commands/status/index.ts:8`](../../../claude-code-main/src/commands/status/index.ts#L8)、[`src/commands/stats/index.ts:5`](../../../claude-code-main/src/commands/stats/index.ts#L5) | 只读诊断，不产生 prompt；`/doctor`/`/status` 支持非交互 |
| **远程与桥接** | `/remote-control`、`/session`、`/mobile` | `isEnabled` @ [`src/commands/bridge/index.ts:19`](../../../claude-code-main/src/commands/bridge/index.ts#L19)、[`src/commands/session/index.ts:5`](../../../claude-code-main/src/commands/session/index.ts#L5)、[`src/commands/mobile/index.ts:5`](../../../claude-code-main/src/commands/mobile/index.ts#L5) | 都在 `REMOTE_SAFE_COMMANDS`([`src/commands.ts:619`](../../../claude-code-main/src/commands.ts#L619)) 里，remote 模式下仍可用 |
| **任务与后台** | `/tasks`、`/bashes`（别名）、`/heapdump` | `name` @ [`src/commands/tasks/index.ts:5`](../../../claude-code-main/src/commands/tasks/index.ts#L5)、[`src/commands/heapdump/index.ts:7`](../../../claude-code-main/src/commands/heapdump/index.ts#L7) | 与 `AppState.tasks` 交互；`/heapdump` 是 `isHidden:true` 的 ant 工具 |
| **导出与留存** | `/export`、`/copy`、`/tag` | `name` @ [`src/commands/export/index.ts:5`](../../../claude-code-main/src/commands/export/index.ts#L5)、[`src/commands/copy/index.ts:5`](../../../claude-code-main/src/commands/copy/index.ts#L5)、[`src/commands/tag/index.ts:7`](../../../claude-code-main/src/commands/tag/index.ts#L7) | 把当前会话搬到别处；`/tag` 是 ant-only |
| **退出与重载** | `/exit`、`/reload-plugins` | `type` @ [`src/commands/exit/index.ts:3`](../../../claude-code-main/src/commands/exit/index.ts#L3)、[`src/commands/reload-plugins/index.ts:9`](../../../claude-code-main/src/commands/reload-plugins/index.ts#L9) | `/exit` 带 `immediate:true`，是唯一在流式中也能用的退出路径 |
| **彩蛋与实验** | `/stickers`、`/think-back`、`/btw` | `name` @ [`src/commands/stickers/index.ts:5`](../../../claude-code-main/src/commands/stickers/index.ts#L5)、`isEnabled` @ [`src/commands/thinkback/index.ts:8`](../../../claude-code-main/src/commands/thinkback/index.ts#L8)、[`src/commands/btw/index.ts:5`](../../../claude-code-main/src/commands/btw/index.ts#L5) | 都不碰模型上下文；`/btw` 是 `immediate:true` 的便签 |
| **内部 stub（不可用）** | 18 个 `name:'stub'` | `src/commands/env/index.js`、`src/commands/share/index.js` 等 | 每个文件只有 73 字节：`{ isEnabled: () => false, isHidden: true, name: 'stub' }`，**实现不可得**，见 §7 第 1 条 |

**`src/cli/` 不是斜杠命令。** 这一点必须与 FLOW-11 分清：`src/cli/` 下是 `add`…（`print.ts`、`exit.ts`、`structuredIO.ts`、`remoteIO.ts`、`transports/`、`handlers/`），它们是**进程级前端**——Commander 解析出的 `claude mcp add` / `claude plugin install` 这类子命令，在 REPL 起来之前或 `-p` 模式下执行，走的是 `process.exit` 与 `console.error`(`src/cli/exit.ts` 头部注释明说「consolidates the 'print + lint-suppress + exit' block」)。它们不经过 `handlePromptSubmit`，不受 `isEnabled`/`availability` 过滤，也不进消息队列。唯一的交叉点是 `src/cli/print.ts` 在 headless 模式下**复用**了 `getCommands`(`:1770`) 与命令队列(`:1934`)——但那是「同一个基础设施」，不是「同一个入口」。

**关键锚点**

[`type: 'local-jsx' @ src/commands/theme/index.ts:4`](../../../claude-code-main/src/commands/theme/index.ts#L4)、[`type: 'local' @ src/commands/clear/index.ts:11`](../../../claude-code-main/src/commands/clear/index.ts#L11)、[`type: 'prompt' @ src/commands/review.ts:34`](../../../claude-code-main/src/commands/review.ts#L34)、[`isEnabled @ src/commands/env/index.js:1`](../../../claude-code-main/src/commands/env/index.js#L1)、[`isHidden @ src/commands/heapdump/index.ts:7`](../../../claude-code-main/src/commands/heapdump/index.ts#L7)、[`headless 复用 getCommands @ src/cli/print.ts:1770`](../../../claude-code-main/src/cli/print.ts#L1770)。

**为什么这么设计**

绝大多数命令是「元数据文件 + 懒加载实现」两文件结构（`index.ts` 只声明 `name/description/type/isEnabled/load`，`xxx.tsx` 才是实现）。这样做让 71 个静态 import 都只付出一个很小的对象成本，重实现（`insights.ts` 113KB、`clear.ts` 拆四个文件）延迟到真正调用时。26,449 行里真正进启动包的比例很小。

**常见误解**

- 「一个命令一个目录，所以有 86 个命令」——不对。目录数 ≠ 命令数：有的目录导出两个命令（`context/index.ts` 导出 `context` + `contextNonInteractive`，`review.ts` 导出 `review` + `ultrareview`，`reset-limits` 导出两个），有的单文件就是一个命令（`commit.ts`、`init.ts`、`security-review.ts`）。
- 「`src/cli/` 里的就是命令行版的斜杠命令」——见上，完全不同的两层。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `handlePromptSubmit` | [`src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120) | 提交入口；五道判断但不做三路分流 |
| 2 | `queuedCommands` | [`src/utils/handlePromptSubmit.ts:150`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L150) | 队列路径跳过全部校验直接 execute |
| 3 | `expandPastedTextRefs` | [`src/utils/handlePromptSubmit.ts:216`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L216) | 粘贴占位符在此展开，产出 finalInput |
| 4 | `immediateCommand` | [`src/utils/handlePromptSubmit.ts:239`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L239) | 唯一绕过 processUserInput 的斜杠命令分支 |
| 5 | `enqueue` | [`src/utils/handlePromptSubmit.ts:336`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L336) | 正在跑时降级为排队，mode 限 prompt/bash |
| 6 | `executeUserInput` | [`src/utils/handlePromptSubmit.ts:396`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L396) | 核心：reserve → processUserInput → onQuery |
| 7 | `queryGuard.reserve` | [`src/utils/handlePromptSubmit.ts:437`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L437) | 在任何 await 之前占位，防并发 |
| 8 | `processUserInput` | [`src/utils/handlePromptSubmit.ts:476`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L476) | 逐条命令串行处理 |
| 9 | `onQuery` | [`src/utils/handlePromptSubmit.ts:560`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L560) | 回到主循环的唯一出口（有消息时） |
| 10 | `cancelReservation` | [`src/utils/handlePromptSubmit.ts:578`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L578) | 无消息（local 命令 skip）时释放 guard |
| 11 | `processUserInput` | [`src/utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85) | 薄包装，转调 processUserInputBase |
| 12 | `ProcessUserInputBaseResult` | [`src/utils/processUserInput/processUserInput.ts:64`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L64) | 命令回灌主循环的字段契约 |
| 13 | `effectiveSkipSlash` | [`src/utils/processUserInput/processUserInput.ts:428`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L428) | bridge 放行逻辑的开关变量 |
| 14 | `feature('ULTRAPLAN')` | [`src/utils/processUserInput/processUserInput.ts:468`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L468) | ULTRAPLAN 关键字改写分支的守卫 |
| 15 | `hasUltraplanKeyword` | [`src/utils/processUserInput/processUserInput.ts:476`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L476) | 关键字检测（在 preExpansionInput 上） |
| 16 | `shouldExtractAttachments` | [`src/utils/processUserInput/processUserInput.ts:496`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L496) | 斜杠命令不走这里提附件 |
| 17 | `mode === 'bash'` | [`src/utils/processUserInput/processUserInput.ts:517`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L517) | bash 分流：不看首字符 |
| 18 | `startsWith('/')` | [`src/utils/processUserInput/processUserInput.ts:536`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L536) | 斜杠分流：且非 effectiveSkipSlash |
| 19 | `processTextPrompt` | [`src/utils/processUserInput/processUserInput.ts:578`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L578) | 兜底分支，没有 else if |
| 20 | `processBashCommand` | [`src/utils/processUserInput/processBashCommand.tsx:17`](../../../claude-code-main/src/utils/processUserInput/processBashCommand.tsx#L17) | BashTool.call + dangerouslyDisableSandbox:true |
| 21 | `processSlashCommand` | [`src/utils/processUserInput/processSlashCommand.tsx:309`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L309) | 解析 + hasCommand + 分发 |
| 22 | `hasCommand` | [`src/utils/processUserInput/processSlashCommand.tsx:333`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L333) | 未知命令走 Unknown skill |
| 23 | `getMessagesForSlashCommand` | [`src/utils/processUserInput/processSlashCommand.tsx:525`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L525) | 按 command.type 三路 switch |
| 24 | `case 'local-jsx'` | [`src/utils/processUserInput/processSlashCommand.tsx:551`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L551) | onDone 回调是唯一出口 |
| 25 | `case 'local'` | [`src/utils/processUserInput/processSlashCommand.tsx:657`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L657) | 三种 LocalCommandResult 分支 |
| 26 | `result.type === 'compact'` | [`src/utils/processUserInput/processSlashCommand.tsx:679`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L679) | compact 结果分支：整体替换而非追加 |
| 27 | `buildPostCompactMessages` | [`src/utils/processUserInput/processSlashCommand.tsx:701`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L701) | 压缩后消息重建 |
| 28 | `case 'prompt'` | [`src/utils/processUserInput/processSlashCommand.tsx:723`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L723) | fork 与 inline 两条 |
| 29 | `getMessagesForPromptSlashCommand` | [`src/utils/processUserInput/processSlashCommand.tsx:827`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L827) | 技能内容 + allowedTools + 附件 |
| 30 | `parseToolListFromCLI` | [`src/utils/processUserInput/processSlashCommand.tsx:887`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L887) | 技能提权的实现点 |
| 31 | `parseSlashCommand` | [`src/utils/slashCommandParsing.ts:25`](../../../claude-code-main/src/utils/slashCommandParsing.ts#L25) | 拆 name/args/isMcp，识别 (MCP) |
| 32 | `Command` | [`src/types/command.ts:205`](../../../claude-code-main/src/types/command.ts#L205) | CommandBase & (PromptCommand | LocalCommand | LocalJSXCommand) |
| 33 | `CommandBase` | [`src/types/command.ts:175`](../../../claude-code-main/src/types/command.ts#L175) | availability/isEnabled/isHidden/aliases/immediate 等 |
| 34 | `PromptCommand` | [`src/types/command.ts:25`](../../../claude-code-main/src/types/command.ts#L25) | getPromptForCommand + allowedTools + context:'fork' |
| 35 | `LocalCommandResult` | [`src/types/command.ts:16`](../../../claude-code-main/src/types/command.ts#L16) | text / compact / skip 判别联合 |
| 36 | `CommandAvailability` | [`src/types/command.ts:169`](../../../claude-code-main/src/types/command.ts#L169) | 只有 'claude-ai' 与 'console' 两种 |
| 37 | `isCommandEnabled` | [`src/types/command.ts:214`](../../../claude-code-main/src/types/command.ts#L214) | cmd.isEnabled?.() ?? true |
| 38 | `COMMANDS` | [`src/commands.ts:258`](../../../claude-code-main/src/commands.ts#L258) | memoize 的 71 静态项 + 14 展开项 |
| 39 | `INTERNAL_ONLY_COMMANDS` | [`src/commands.ts:225`](../../../claude-code-main/src/commands.ts#L225) | 构建期裁剪清单，ant-only |
| 40 | `builtInCommandNames` | [`src/commands.ts:348`](../../../claude-code-main/src/commands.ts#L348) | 只用于遥测归类与 Help 分组 |
| 41 | `meetsAvailabilityRequirement` | [`src/commands.ts:417`](../../../claude-code-main/src/commands.ts#L417) | 认证/提供商维度：「谁能用」 |
| 42 | `loadAllCommands` | [`src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449) | 多路来源按固定顺序拼接，不去重 |
| 43 | `getCommands` | [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) | 两道闸过滤 + dynamicSkills 插入 |
| 44 | `meetsAvailabilityRequirement` | [`src/commands.ts:484`](../../../claude-code-main/src/commands.ts#L484) | availability 与 isEnabled 在此联合过滤 |
| 45 | `clearCommandMemoizationCaches` | [`src/commands.ts:523`](../../../claude-code-main/src/commands.ts#L523) | 只清 command 层，不碰 skill/plugin |
| 46 | `clearCommandsCache` | [`src/commands.ts:534`](../../../claude-code-main/src/commands.ts#L534) | 前者 + 插件/技能缓存全清 |
| 47 | `getMcpSkillCommands` | [`src/commands.ts:547`](../../../claude-code-main/src/commands.ts#L547) | MCP 技能过滤入口 |
| 48 | `feature('MCP_SKILLS')` | [`src/commands.ts:550`](../../../claude-code-main/src/commands.ts#L550) | MCP_SKILLS 为假时整体短路 |
| 49 | `getSkillToolCommands` | [`src/commands.ts:563`](../../../claude-code-main/src/commands.ts#L563) | 模型可见的 prompt 命令清单 |
| 50 | `REMOTE_SAFE_COMMANDS` | [`src/commands.ts:619`](../../../claude-code-main/src/commands.ts#L619) | remote 模式白名单（对象引用比对） |
| 51 | `isBridgeSafeCommand` | [`src/commands.ts:672`](../../../claude-code-main/src/commands.ts#L672) | local-jsx 一律拒，prompt 一律过 |
| 52 | `findCommand` | [`src/commands.ts:688`](../../../claude-code-main/src/commands.ts#L688) | 先出现者胜，见 loadAllCommands 顺序 |
| 53 | `getCommand` | [`src/commands.ts:704`](../../../claude-code-main/src/commands.ts#L704) | 找不到抛 ReferenceError 并列出全部 |
| 54 | `feature('WORKFLOW_SCRIPTS')` | [`src/commands.ts:401`](../../../claude-code-main/src/commands.ts#L401) | getWorkflowCommands 的开关 |
| 55 | `uniqBy` | [`src/hooks/useMergedCommands.ts:11`](../../../claude-code-main/src/hooks/useMergedCommands.ts#L11) | 本地 + MCP 合并，按 name 去重 |
| 56 | `mergedCommands` | [`src/screens/REPL.tsx:833`](../../../claude-code-main/src/screens/REPL.tsx#L833) | 提交时用的就是这份快照 |
| 57 | `onSubmit` | [`src/screens/REPL.tsx:3142`](../../../claude-code-main/src/screens/REPL.tsx#L3142) | immediate 拦截 + 转 handlePromptSubmit |
| 58 | `handlePromptSubmit` | [`src/screens/REPL.tsx:3490`](../../../claude-code-main/src/screens/REPL.tsx#L3490) | mode: inputMode 在此传入 |
| 59 | `getModeFromInput` | [`src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16) | 只认前导 ! |
| 60 | `enqueue` | [`src/utils/messageQueueManager.ts:128`](../../../claude-code-main/src/utils/messageQueueManager.ts#L128) | 默认 priority 'next' |
| 61 | `dequeue` | [`src/utils/messageQueueManager.ts:167`](../../../claude-code-main/src/utils/messageQueueManager.ts#L167) | 按优先级取，同级 FIFO |
| 62 | `isSlashCommand` | [`src/utils/messageQueueManager.ts:541`](../../../claude-code-main/src/utils/messageQueueManager.ts#L541) | value 以 / 开头且非 skipSlashCommands |
| 63 | `QueuePriority` | [`src/types/textInputTypes.ts:294`](../../../claude-code-main/src/types/textInputTypes.ts#L294) | now > next > later |
| 64 | `QueuedCommand` | [`src/types/textInputTypes.ts:299`](../../../claude-code-main/src/types/textInputTypes.ts#L299) | 排队单元，含 mode/pastedContents/bridgeOrigin |
| 65 | `processQueueIfReady` | [`src/utils/queueProcessor.ts:52`](../../../claude-code-main/src/utils/queueProcessor.ts#L52) | 斜杠/bash 逐条，其余同 mode 整批 |
| 66 | `useQueueProcessor` | [`src/hooks/useQueueProcessor.ts:28`](../../../claude-code-main/src/hooks/useQueueProcessor.ts#L28) | 三条件满足才消费 |
| 67 | `QueryGuard` | [`src/utils/QueryGuard.ts:29`](../../../claude-code-main/src/utils/QueryGuard.ts#L29) | idle/dispatching/running 三态机 |
| 68 | `isEnabled` | [`src/commands/compact/index.ts:9`](../../../claude-code-main/src/commands/compact/index.ts#L9) | /compact 的 isEnabled 读 DISABLE_COMPACT |
| 69 | `load` | [`src/commands/compact/index.ts:12`](../../../claude-code-main/src/commands/compact/index.ts#L12) | load 懒加载实现模块 |
| 70 | `compactConversation` | [`src/commands/compact/compact.ts:101`](../../../claude-code-main/src/commands/compact/compact.ts#L101) | 传统压缩兜底路径 |
| 71 | `context` | [`src/commands/context/index.ts:4`](../../../claude-code-main/src/commands/context/index.ts#L4) | local-jsx；同名非交互版在 :12 |
| 72 | `onDone` | [`src/commands/context/context.tsx:61`](../../../claude-code-main/src/commands/context/context.tsx#L61) | local-jsx 回灌消息流的唯一出口 |
| 73 | `saveGlobalConfig` | [`src/commands/vim/vim.ts:19`](../../../claude-code-main/src/commands/vim/vim.ts#L19) | 改 config 后返回 {type:'text'} |
| 74 | `type: 'skip'` | [`src/commands/rewind/rewind.ts:12`](../../../claude-code-main/src/commands/rewind/rewind.ts#L12) | 只开选择器，不产生消息 |
| 75 | `gracefulShutdown` | [`src/commands/exit/exit.tsx:30`](../../../claude-code-main/src/commands/exit/exit.tsx#L30) | 退出进程 |
| 76 | `setMessages` | [`src/commands/clear/conversation.ts:109`](../../../claude-code-main/src/commands/clear/conversation.ts#L109) | setMessages(() => []) |
| 77 | `getBundledSkills` | [`src/skills/bundledSkills.ts:106`](../../../claude-code-main/src/skills/bundledSkills.ts#L106) | 同步注册，无 I/O |
| 78 | `getSkillDirCommands` | [`src/skills/loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638) | 磁盘扫描，失败返回空 |
| 79 | `getPluginCommands` | [`src/utils/plugins/loadPluginCommands.ts:414`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L414) | 插件命令加载器 |
| 80 | `commandsHeadless` | [`src/main.tsx:2622`](../../../claude-code-main/src/main.tsx#L2622) | headless 的第三道闸 |
| 81 | `currentCommands` | [`src/cli/print.ts:1770`](../../../claude-code-main/src/cli/print.ts#L1770) | print 模式的命令表刷新 |

## 5. 数据结构与消息形态

### 5.1 `Command` 类型全貌（[`src/types/command.ts:205`](../../../claude-code-main/src/types/command.ts#L205)）

```ts
export type Command = CommandBase & (PromptCommand | LocalCommand | LocalJSXCommand)
```

`CommandBase`(`:175`) 是共用字段，剩下的按 `type` 三选一。字段作用逐个列：

| 字段 | 定义处 | 作用 | 谁在读 |
| --- | --- | --- | --- |
| `name` | [`src/types/command.ts:183`](../../../claude-code-main/src/types/command.ts#L183) | 命令名，不含 `/` | `findCommand`、`builtInCommandNames` |
| `aliases?` | [`src/types/command.ts:184`](../../../claude-code-main/src/types/command.ts#L184) | 别名数组（`/clear` 有 `reset`/`new`，`/exit` 有 `quit`） | `findCommand`(`:692`)、`handlePromptSubmit` 的 immediate 查找 |
| `description` | [`src/types/command.ts:177`](../../../claude-code-main/src/types/command.ts#L177) | typeahead / help 的说明 | `useTypeahead`、`HelpV2` |
| `hasUserSpecifiedDescription?` | [`src/types/command.ts:178`](../../../claude-code-main/src/types/command.ts#L178) | 技能的 SKILL.md 是否显式写了 description | `getSkillToolCommands`(`:577`) 的准入条件 |
| `availability?` | [`src/types/command.ts:176`](../../../claude-code-main/src/types/command.ts#L176) | `('claude-ai'\|'console')[]`，OR 语义 | `meetsAvailabilityRequirement`(`:417`) |
| `isEnabled?` | [`src/types/command.ts:180`](../../../claude-code-main/src/types/command.ts#L180) | 「现在开不开」，默认 true | `isCommandEnabled`(`:214`)，在 `getCommands:484` 被调 |
| `isHidden?` | [`src/types/command.ts:182`](../../../claude-code-main/src/types/command.ts#L182) | 从 typeahead/help 隐藏，默认 false | [`useTypeahead.tsx:381`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L381)、[`HelpV2.tsx:60`](../../../claude-code-main/src/components/HelpV2/HelpV2.tsx#L60) |
| `isMcp?` | [`src/types/command.ts:185`](../../../claude-code-main/src/types/command.ts#L185) | 标记 MCP 来源 | 遥测归类（[`processSlashCommand.tsx:330`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L330)） |
| `argumentHint?` | [`src/types/command.ts:186`](../../../claude-code-main/src/types/command.ts#L186) | 灰字参数提示 | PromptInput 的 ghost text |
| `whenToUse?` | [`src/types/command.ts:187`](../../../claude-code-main/src/types/command.ts#L187) | 技能的详细使用场景 | `getSkillToolCommands:580`、`getSlashCommandToolSkills:597` |
| `version?` | [`src/types/command.ts:188`](../../../claude-code-main/src/types/command.ts#L188) | 技能版本 | 技能加载侧 |
| `disableModelInvocation?` | [`src/types/command.ts:189`](../../../claude-code-main/src/types/command.ts#L189) | 禁止模型通过 SkillTool 调用 | `getSkillToolCommands:567`、`getMcpSkillCommands:553` |
| `userInvocable?` | [`src/types/command.ts:190`](../../../claude-code-main/src/types/command.ts#L190) | 用户能否 `/name` 调用；false 则只有模型能调 | `getMessagesForSlashCommand:535` 直接拒绝 |
| `loadedFrom?` | [`src/types/command.ts:191`](../../../claude-code-main/src/types/command.ts#L191) | `commands_DEPRECATED` / `skills` / `plugin` / `managed` / `bundled` / `mcp` | `getSkillToolCommands:574-578` 的来源白名单 |
| `kind?` | [`src/types/command.ts:198`](../../../claude-code-main/src/types/command.ts#L198) | 目前只有 `'workflow'`，用于 badge | `formatDescriptionWithSource:738` |
| `immediate?` | [`src/types/command.ts:199`](../../../claude-code-main/src/types/command.ts#L199) | true 则绕过队列、流式中也能执行 | [`handlePromptSubmit.ts:241`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L241)、[`REPL.tsx:3184`](../../../claude-code-main/src/screens/REPL.tsx#L3184) |
| `isSensitive?` | [`src/types/command.ts:200`](../../../claude-code-main/src/types/command.ts#L200) | args 从历史里打码 | [`processSlashCommand.tsx:659`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L659)（`displayArgs`） |
| `userFacingName?()` | [`src/types/command.ts:202`](../../../claude-code-main/src/types/command.ts#L202) | 显示名与内部名可不同（插件前缀剥离） | `getCommandName`(`:209`) |
| `source` | [`src/types/command.ts:32`](../../../claude-code-main/src/types/command.ts#L32) | `SettingSource \| 'builtin' \| 'mcp' \| 'plugin' \| 'bundled'` | `getSkillToolCommands:570` 排除 builtin |
| `progressMessage` | [`src/types/command.ts:27`](../../../claude-code-main/src/types/command.ts#L27) | 加载中的 spinner 文案 | UI |
| `contentLength` | [`src/types/command.ts:28`](../../../claude-code-main/src/types/command.ts#L28) | 内容字符数，用于 token 估算 | 压缩估算；本树多数写 `0 // Dynamic content` |
| `allowedTools?` | [`src/types/command.ts:30`](../../../claude-code-main/src/types/command.ts#L30) | **技能声明的临时提权清单** | [`processSlashCommand.tsx:887`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L887) → `onQuery` 第 4 参 |
| `model?` | [`src/types/command.ts:31`](../../../claude-code-main/src/types/command.ts#L31) | 该技能指定的模型 | [`handlePromptSubmit.ts:566`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L566) 经 `resolveSkillModelOverride` |
| `effort?` | [`src/types/command.ts:49`](../../../claude-code-main/src/types/command.ts#L49) | 思考预算 | `onQuery` 第 8 参 |
| `context?` | [`src/types/command.ts:45`](../../../claude-code-main/src/types/command.ts#L45) | `'inline'`（默认）或 `'fork'`（子代理） | [`processSlashCommand.tsx:727`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L727) |
| `agent?` | [`src/types/command.ts:48`](../../../claude-code-main/src/types/command.ts#L48) | fork 时用哪个 agent 类型 | `executeForkedSlashCommand` @ [`src/utils/processUserInput/processSlashCommand.tsx:62`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L62) |
| `paths?` | [`src/types/command.ts:52`](../../../claude-code-main/src/types/command.ts#L52) | glob 匹配后技能才对模型可见 | `getDynamicSkills` 侧 |
| `hooks?` / `skillRoot?` | [`src/types/command.ts:39`](../../../claude-code-main/src/types/command.ts#L39)、[`src/types/command.ts:41`](../../../claude-code-main/src/types/command.ts#L41) | 技能自带的 hook 与资源根目录 | `registerSkillHooks` @ [`src/utils/processUserInput/processSlashCommand.tsx:877`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L877) |
| `pluginInfo?` | [`src/types/command.ts:33`](../../../claude-code-main/src/types/command.ts#L33) | 插件 manifest + 仓库 | `formatDescriptionWithSource:744` |
| `disableNonInteractive?` | [`src/types/command.ts:37`](../../../claude-code-main/src/types/command.ts#L37) | print 模式下排除 | [`main.tsx:2622`](../../../claude-code-main/src/main.tsx#L2622) |
| `supportsNonInteractive` | [`src/types/command.ts:76`](../../../claude-code-main/src/types/command.ts#L76) | print 模式下保留 | [`main.tsx:2622`](../../../claude-code-main/src/main.tsx#L2622) |
| `load()` | [`src/types/command.ts:77`](../../../claude-code-main/src/types/command.ts#L77)、[`src/types/command.ts:151`](../../../claude-code-main/src/types/command.ts#L151) | 懒加载实现模块 | [`processSlashCommand.tsx:668`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L668) |
| `getPromptForCommand(args, context)` | [`src/types/command.ts:53`](../../../claude-code-main/src/types/command.ts#L53) | 产出 `ContentBlockParam[]` | [`processSlashCommand.tsx:869`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L869) |

**`isEnabled` / `isHidden` / `allowedTools` 三者的分工**（最容易混）：

- `isEnabled` = **能不能用**。影响 `getCommands` 的返回，即影响 `findCommand` 能否找到。动态（每次调用求值）。
- `isHidden` = **要不要展示**。不影响能否执行，只影响 typeahead / help 的列表。
- `allowedTools` = **用的时候能多拿哪些工具**。与上面两者正交，是 `prompt` 型命令独有的提权通道。

### 5.2 `LocalCommandResult` 三态（[`src/types/command.ts:16`](../../../claude-code-main/src/types/command.ts#L16)）

```ts
export type LocalCommandResult =
  | { type: 'text'; value: string }
  | { type: 'compact'; compactionResult: CompactionResult; displayText?: string }
  | { type: 'skip' }   // Skip messages
```

三种在 `getMessagesForSlashCommand` 的 `case 'local'` 里各对应一条分支：`'skip'` → `messages: []`(`:671`)、`'compact'` → `buildPostCompactMessages` 整体替换(`:701`)、`'text'` → `userMessage + <local-command-stdout>`(`:709`)。异常则统一成 `<local-command-stderr>`(`:717`)。

### 5.3 消息形态：三种输入各自长什么样

**bash 模式**（[`processBashCommand.tsx:107-112`](../../../claude-code-main/src/utils/processUserInput/processBashCommand.tsx#L107-L112)）产出的消息序列是固定的四段：

```text
1. createSyntheticUserCaveatMessage()                     ← 提示模型「这是本地命令，不是用户请求」
2. createUserMessage('<bash-input>…</bash-input>')         ← 命令体，XML 包裹
3. ...attachmentMessages                                    ← 该模式会提附件
4. createUserMessage('<bash-stdout>…</bash-stdout><bash-stderr>…</bash-stderr>')
   shouldQuery: false
```

XML 标签名集中在 `src/constants/xml.ts`：`BASH_INPUT_TAG`(`:8`)、`BASH_STDOUT_TAG`、`BASH_STDERR_TAG`、`LOCAL_COMMAND_STDOUT_TAG`(`:11`)、`LOCAL_COMMAND_STDERR_TAG`、`LOCAL_COMMAND_CAVEAT_TAG`。`:16` 的 `TERMINAL_OUTPUT_TAGS` 把这六个归为「终端输出，不是用户提示」，供下游判断是否计入用户输入统计。

stdout 的处理有个细节：`processToolResultBlock` 若把大输出落盘，`mapped.content` 已经是 `<persisted-output>` 包装好的可信 XML，**不能再转义**，只对回退路径 `escapeXml(data.stdout)` 转义([`processBashCommand.tsx:106`](../../../claude-code-main/src/utils/processUserInput/processBashCommand.tsx#L106))。

**斜杠命令**（`local` 型，[`processSlashCommand.tsx:709`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L709)）：

```text
1. createUserMessage(formatCommandInput(command, args))
   → '<command-name>/name</command-name>
      <command-message>name</command-message>
      <command-args>args</command-args>'       ← formatCommandInputTags @ src/utils/messages.ts:576
2. createCommandInputMessage('<local-command-stdout>…</local-command-stdout>')
   → { type:'system', subtype:'local_command', level:'info', isMeta:false }  @ :4516
```

这两条消息的分工：第 1 条是**模型可见**的「用户执行了什么命令」面包屑；第 2 条是 **UI 可见、模型不可见**的系统消息（`system` 类型在 `normalizeMessagesForAPI` 时被过滤）。`textForResubmit`([`src/utils/messages.ts:2873`](../../../claude-code-main/src/utils/messages.ts#L2873)) 正好反过来用这两个标签做「重新提交」：抽 `<bash-input>` 得 bash 模式、抽 `<command-name>`+`<command-args>` 得 prompt 模式。

**`prompt` 型（技能）**（[`processSlashCommand.tsx:902-912`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L902-L912)）是四条：

```text
1. createUserMessage(metadata)                    ← formatCommandLoadingMetadata，带 command-name 标签
2. createUserMessage(mainMessageContent, isMeta:true)  ← 技能内容本体，用户不可见但模型可见
3. ...attachmentMessages                           ← 对技能内容再做一次 @ 提取（skipSkillDiscovery:true）
4. createAttachmentMessage({type:'command_permissions', allowedTools, model})
```

第 2 条的 `isMeta:true` 是技能机制的关键：整份 SKILL.md 内容进上下文但不占用户的 transcript 视觉空间。

### 5.4 `QueuedCommand`（[`src/types/textInputTypes.ts:299`](../../../claude-code-main/src/types/textInputTypes.ts#L299)）

排队单元，与 `Command` 无关，只是「待处理的输入」。要点字段：`value: string | ContentBlockParam[]`（bridge/SDK 可传块数组）、`mode: PromptInputMode`、`priority`、`pastedContents`、`preExpansionValue`（ultraplan 检测用）、`skipSlashCommands`、`bridgeOrigin`、`isMeta`、`workload`、`agentId`（子代理命令带，主线程队列会跳过）。

`PromptInputMode`(`:265`) 只有四个值：`'bash' | 'prompt' | 'orphaned-permission' | 'task-notification'`——**没有 memory**，这是 §7 第 3 条的机械证据。

## 6. 与其他流程的衔接

### H-UI-TO-COMMAND（FLOW-09 → FLOW-08，入）

[`onSubmit @ src/screens/REPL.tsx:3142`](../../../claude-code-main/src/screens/REPL.tsx#L3142) 是分界点。它之前是纯 UI：`PromptInput` 的 `chat:submit` handler([`PromptInput.tsx:1650`](../../../claude-code-main/src/components/PromptInput/PromptInput.tsx#L1650)) 只把「按了回车」翻译成一次 `onSubmit(input)`；`inputModes.ts` 只把首字符 `!` 翻译成 `mode`。它之后，[`REPL.tsx:3490`](../../../claude-code-main/src/screens/REPL.tsx#L3490) 的 `await handlePromptSubmit({...})` 把控制权交给本流程。

本流程需要 FLOW-09 交付的输入契约（全部来自 `HandlePromptSubmitParams`，[`handlePromptSubmit.ts:92`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L92)）：

- `input`：**已展开粘贴占位符之前**的原始字符串。展开发生在 `:216`，所以 UI 传原文即可。
- `mode`：`'prompt' | 'bash'`，由 `inputModes.getModeFromInput` 判定后存在 REPL 的 `inputMode` 状态里([`REPL.tsx:1372`](../../../claude-code-main/src/screens/REPL.tsx#L1372))，提交时作为 `mode` 传入(`:3495`)。
- `pastedContents`：`Record<number, PastedContent>`，id 对应 `[Image #N]` / `[Pasted text #N]`；图片若占位符已删会被 `:180-185` 过滤掉。
- `commands`：**命令表快照**（含 MCP 合并结果，[`REPL.tsx:835`](../../../claude-code-main/src/screens/REPL.tsx#L835)）。UI 只用它做补全/高亮/immediate 拦截，不重新加载。
- `messages`：`messagesRef.current` 的 ref 快照（[`REPL.tsx:3263`](../../../claude-code-main/src/screens/REPL.tsx#L3263) 注释说明这是为了避免 stale-by-one-render 的代价）。
- `queryGuard`、`abortController`、`querySource`、`setToolJSX`、`getToolUseContext`。

**交接时的关键澄清**：[`getCommands @ src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) 是**命令表入口**，不是提交时的匹配点。表在启动期由 [`main.tsx:1928`](../../../claude-code-main/src/main.tsx#L1928) 的 `commandsPromise` 建好、[`main.tsx:2029`](../../../claude-code-main/src/main.tsx#L2029) 汇合后作为 prop 传下来；提交时只是 `findCommand` 在这份数组里查找。所以 FLOW-09 若在 UI 侧做任何「命令是否存在」的判断，用的必须是同一份 `commands`，不能用别的来源。

### H-COMMAND-TO-EXT（FLOW-08 → FLOW-10，出）

[`loadAllCommands @ src/commands.ts:449`](../../../claude-code-main/src/commands.ts#L449) 是分界点。它之前是本流程（命令表如何被过滤、插入、消费），它之后是 FLOW-10（插件/技能/hook 如何被发现与加载）。交接函数是 [`getPluginCommands @ src/utils/plugins/loadPluginCommands.ts:414`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L414)，同一处并列的还有 `getPluginSkills`(`:840`)、`getSkillDirCommands`([`src/skills/loadSkillsDir.ts:638`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L638))、`getBundledSkills`([`src/skills/bundledSkills.ts:106`](../../../claude-code-main/src/skills/bundledSkills.ts#L106))、`getBuiltinPluginSkillCommands`([`src/plugins/builtinPlugins.ts:108`](../../../claude-code-main/src/plugins/builtinPlugins.ts#L108))。

本流程需要 FLOW-10 保证的**消费侧契约**（即本文依赖的假设，反过来也是给 FLOW-10 的约束）：

1. 加载器返回的是**已经成形的 `Command` 对象**，`type` 必须是 `'prompt'` 或 `'local'`/`'local-jsx'`——`loadAllCommands` 不做类型转换，只做拼接。
2. 加载器必须**自己 catch 并降级**。`getSkills`(`:353`) 用 `Promise.all` + 每个 `.catch(() => [])`，注释(`:361-366`)说「continuing without them」。但 `getPluginCommands()` 在 `loadAllCommands` 的 `Promise.all` 里**没有内层 catch**——它抛错会让整个 `getCommands` 失败。这是两条不一致的失败策略。
3. 加载器返回的顺序**就是**同名命令的优先级（`findCommand` 取第一个）。所以「插件能遮蔽内置」这件事是 `loadAllCommands:460-468` 的拼接顺序决定的，不是插件加载器决定的。
4. 缓存失效必须由 FLOW-10 侧触发：`clearPluginCommandCache`([`loadPluginCommands.ts:679`](../../../claude-code-main/src/utils/plugins/loadPluginCommands.ts#L679))、`clearPluginSkillsCache`(`:944`)、`clearSkillCaches`([`loadSkillsDir.ts:806`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L806))，都由 `clearCommandsCache`([`src/commands.ts:534`](../../../claude-code-main/src/commands.ts#L534)) 统一调用。

### 与 FLOW-03（主循环）的边界

本流程的出口是 `onQuery`([`handlePromptSubmit.ts:560`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L560))，FLOW-03 的入口是 `query()`([`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219))。中间不存在命令层的判断——`shouldQuery` 只是 `onQuery` 的一个参数，由 FLOW-03 决定怎么用。`/compact` 这类会整体替换消息数组的命令，替换结果通过 `newMessages` 传出去，FLOW-03 看到的是「一批完整的消息」。

### 与 FLOW-11 / `src/cli/` 的边界

`src/cli/` 是**进程级前端**，不是斜杠命令：它处理 `claude mcp add` / `claude plugin install` 这类 Commander 子命令，在 REPL 启动前或 `-p` 模式下执行，直接 `process.exit`。它与本流程唯一的交叉是 `src/cli/print.ts` 在 headless 模式下复用 `getCommands`(`:1770`) 与命令队列(`:1934`)。**不要把 `src/cli/print.ts` 里的 `currentCommands` 当成「命令定义的第二份来源」**——它就是 `getCommands` 的返回值。

## 7. open_questions

1. **18 个 `name:'stub'` 的模块到底是占位还是被替换**。`src/commands/` 下 18 个目录（`env`、`share`、`summary`、`teleport`、`onboarding`、`issue`、`good-claude`、`bughunter`、`break-cache`、`ctx_viz`、`mock-limits`、`oauth-refresh`、`reset-limits`、`perf-issue`、`ant-trace`、`autofix-pr`、`backfill-sessions`、`debug-tool-call`）里的 `index.js` 都只有 73 字节：`export default { isEnabled: () => false, isHidden: true, name: 'stub' };`。它们在 `commands.ts` 里被正常 import 并塞进 `INTERNAL_ONLY_COMMANDS`（`autofix-pr`、`issue`、`good-claude`、`bughunter`、`env`、`share`、`summary`、`teleport` 等），但导出的名字是 `stub`、永远 `isEnabled:false`。这是泄露快照被机械替换过，还是构建期另有注入？**本树无法判定**，因此本文没有把这 18 个写进任何功能族的具体行为。

2. **`getWorkflowCommands` 的实现不可得**。`src/tools/WorkflowTool/createWorkflowCommand.ts` 在 `_missing-modules.md` 第 3 项（1 处值引用），`src/tools/WorkflowTool/` 目录整个不存在。[`src/commands.ts:401`](../../../claude-code-main/src/commands.ts#L401) 的 `feature('WORKFLOW_SCRIPTS') ? require(...).getWorkflowCommands : null` 是**值引用**，按契约不能推测行为。只能确认：它为真时 `loadAllCommands:457` 会多一路来源，其命令带 `kind:'workflow'`（`formatDescriptionWithSource:738` 会加 `(workflow)` 后缀）。

3. **`#` 记忆快捷输入在本树不存在**。任务书把它列为 `handlePromptSubmit` 的分支之一，但机械检索不支持：`PromptInputMode`（[`src/types/textInputTypes.ts:265`](../../../claude-code-main/src/types/textInputTypes.ts#L265)）只有 `bash`/`prompt`/`orphaned-permission`/`task-notification`；`getModeFromInput`（[`inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16)）只认 `'!'`；全树 `startsWith('#')` 只命中 [`src/ink/colorize.ts:132`](../../../claude-code-main/src/ink/colorize.ts#L132)（颜色）、[`src/tools/BashTool/bashPermissions.ts:513`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L513)（bash 注释）、[`src/tools/MCPTool/UI.tsx:399`](../../../claude-code-main/src/tools/MCPTool/UI.tsx#L399)（channel 标签）；`handlePromptSubmit` 与 `processUserInput` 里没有任何 `'#'` 字面量判断。记忆功能确实存在（`src/memdir/`、`/memory` 命令 [`src/commands/memory/index.ts:5`](../../../claude-code-main/src/commands/memory/index.ts#L5)），但入口是斜杠命令与 `CLAUDE.md` 自动发现，**不是 `#` 前缀**。若某个版本确有 `#` 快捷输入，本树不含该实现。

4. **`availability` 的 OR 语义在数组为空时的行为**。`meetsAvailabilityRequirement:417` 的循环在 `availability: []` 时一次都不进，直接落到 `return false`——即空数组等于「谁都不可用」，而 `undefined` 等于「谁都可用」。这个反直觉的差异是否是刻意的？本树没有 `availability: []` 的实例，无法从调用侧验证。

5. **`dynamicSkills` 插入点的稳定性**。`getCommands:505-506` 用 `COMMANDS()` 的 name 集合找「第一个内置命令」的位置，但 `COMMANDS()` 是**未过滤**的全量数组，而 `baseCommands` 已经被 `isEnabled` 过滤过。若第一个内置命令恰好被过滤掉，`findIndex` 仍会命中它在 `baseCommands` 里的下一个内置邻居——插入点会前移到别的内置命令之前。这是否是设计意图（「反正都在内置区之前」），代码没写。

6. **`REMOTE_SAFE_COMMANDS` 的对象引用陷阱**。[`src/commands.ts:619`](../../../claude-code-main/src/commands.ts#L619) 是 `Set<Command>`，`filterCommandsForRemoteMode:684` 用 `REMOTE_SAFE_COMMANDS.has(cmd)` 按**对象引用**比对。任何一次 `clearCommandsCache` → `getCommands` 重建都会产出全新的 `Command` 对象，白名单立即全部失效。[`REPL.tsx:1379-1382`](../../../claude-code-main/src/screens/REPL.tsx#L1379-L1382) 的注释提到「Keep commands that CCR lists OR that are in the local-safe set」，说明 remote 模式确实在用这个集合。重建后是否需要重新灌入？本树没有对应代码。

7. **`BRIDGE_SAFE_COMMANDS` 与技能提权的交互**。`isBridgeSafeCommand:672` 对 `type === 'prompt'` 一律返回 `true`，注释(`:668-671`)的理由是「'prompt' commands (skills) expand to text and are safe by construction」。但 `getMessagesForPromptSlashCommand:887` 会把 `command.allowedTools` 解析成实际的工具许可并塞进 `onQuery`。若一个技能声明了 `allowedTools: ['Bash']`，从手机端发 `/skill-name` 是否等于远程提权？代码注释讨论了 PR #19134 的 UI 弹窗问题，但**没有**讨论权限维度。

8. **两条失败策略不一致**。`getSkills`(`:353`) 对技能目录与插件技能的加载失败做了内层 `.catch(() => [])`，注释说「continuing without them」；但 `getPluginCommands()`(`:456`) 在同一个 `Promise.all` 里**没有**内层 catch，它抛错会让整个 `loadAllCommands` reject，进而让 `getCommands` 失败。这是有意的（插件命令比技能更关键？）还是遗漏？本树只有 `useSkillsChange:35-40` 与 `print.ts` 的 catch 兜底，没有更上游的处理。

9. **`getter` 形式的 `isHidden` 与帧内一致性**。`/cost`([`src/commands/cost/index.ts:12`](../../../claude-code-main/src/commands/cost/index.ts#L12))、`/context`([`src/commands/context/index.ts:17`](../../../claude-code-main/src/commands/context/index.ts#L17))、`/fast`、`/voice`、`/remote-env`、`/bridge`、`/desktop`、`/sandbox`、`/advisor` 都用 `get isHidden() {...}` 动态求值，而 [`useTypeahead.tsx:381`](../../../claude-code-main/src/hooks/useTypeahead.tsx#L381)、[`HelpV2.tsx:60/69`](../../../claude-code-main/src/components/HelpV2/HelpV2.tsx#L60) 在渲染时直接读 `cmd.isHidden`。getter 每次访问都重算——如果 auth 状态在两次读取之间变化（例如 `/login` 正在提交），同一个列表里的可见性可能不一致。是否有意为之？

10. **`immediate` 命令有两条实现路径**。[`REPL.tsx:3161-3281`](../../../claude-code-main/src/screens/REPL.tsx#L3161-L3281) 与 [`handlePromptSubmit.ts:229-311`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L229-L311) 各有一份「immediate + local-jsx + 正在跑 → 直接 load() 执行」的代码，逻辑高度重复（都处理 `doneWasCalled`、都设 `isLocalJSXCommand`、都判断 `jsx && !doneWasCalled`）。`REPL` 那份多处理了 `fromKeybinding`、stash 恢复、`isFullscreenEnvEnabled()` 下的 transcript 抑制。两份是否会随版本漂移？注释（[`handlePromptSubmit.ts:299-300`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L299-L300)）只说「see processSlashCommand.tsx local-jsx case for full mechanism」，没解释为何 REPL 侧要复制一份。
