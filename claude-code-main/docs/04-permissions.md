---
doc_id: FLOW-04
title: 权限系统
owner: flow-permission
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/Tool.ts 的 Tool.checkPermissions 契约、TOOL_DEFAULTS 默认实现、buildTool 注入、ToolPermissionContext 运行时形状"
  - "src/hooks/useCanUseTool.tsx 的 CanUseToolFn 与 allow/deny/ask 三分支，ask 分支的三段顺序回退"
  - "src/utils/permissions/permissions.ts 的 hasPermissionsToUseTool / hasPermissionsToUseToolInner 判定链与 checkRuleBasedPermissions 子集"
  - "src/utils/permissions/ 的规则解析、规则来源合并、模式切换、分类器、拒绝计数、bypass 开关"
  - "src/hooks/toolPermission/ 的 PermissionContext、三个 handler、decision 日志"
  - "PermissionUpdate 的 applyPermissionUpdates / persistPermissionUpdates / supportsPersistence 落盘路径"
  - "src/components/permissions/ 中「决定之后如何呈现与持久化」的回调面（onAllow/onReject 的 updates 载荷）"
scope_out:
  - "Bash 命令语义解析、子命令切分、路径约束细节（FLOW-05）"
  - "文件工具读写实现（FLOW-06）"
  - "子 Agent 编排与 mailbox 协议细节（FLOW-07）"
  - "权限弹窗的 Ink 渲染与样式（FLOW-09）"
  - "策略限额服务的网络拉取（src/services/policyLimits/ 只作为规则来源的外部前提提及）"
entry_anchor: "checkPermissions @ src/Tool.ts:500"
exit_anchor: "useCanUseTool @ src/hooks/useCanUseTool.tsx:203"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-PERMISSION"
    from: "resolveHookPermissionDecision @ src/services/tools/toolExecution.ts:921"
    to:   "canUseTool @ src/QueryEngine.ts:252"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-PERM-TO-BASH"
    from: "toolPermissionResult = await tool.checkPermissions @ src/utils/permissions/permissions.ts:1216"
    to:   "bashToolHasPermission @ src/tools/BashTool/bashPermissions.ts:1663"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-BASH-TO-PERM"
    from: "buildPendingClassifierCheck @ src/tools/BashTool/bashPermissions.ts:1459"
    to:   "pendingClassifierCheck @ src/hooks/useCanUseTool.tsx:99"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-PERM-TO-FILE"
    from: "checkWritePermissionForTool @ src/utils/permissions/filesystem.ts:1205"
    to:   "checkPermissions @ src/tools/FileEditTool/FileEditTool.ts:125"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-PERM-TO-TOOL"
    from: "buildAllow @ src/hooks/toolPermission/PermissionContext.ts:264"
    to:   "permissionDecision.behavior !== 'allow' @ src/services/tools/toolExecution.ts:995"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-PERM-TO-AGENT"
    from: "handleSwarmWorkerPermission @ src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:40"
    to:   "registerPermissionCallback @ src/hooks/useSwarmPermissionPoller.ts:82"
unverifiable:
  - "依赖版本（无 package.json）"
  - "演化史（无 git）"
  - "缺失模块（见 _missing-modules.md）"
  - "Statsig/GrowthBook 各 gate 的线上取值（tengu_iron_gate_closed、tengu_disable_bypass_permissions_mode、tengu_auto_mode_config 等只读到调用点，读不到远端配置）"
open_questions:
  - "本树不是 git 仓库，无法回答「这条判定顺序是先有 deny 优先还是先有 bypass 例外」「stripDangerousPermissionsForAutoMode 是为何时引入」等演化类问题。"
  - "src/types/message.ts 不存在（被 182 个文件 import type）。本流程里 AssistantMessage 只用于取 assistantMessage.message.id 做日志关联，属类型推断，未验证其完整字段。"
  - "src/utils/permissions/bashClassifier.ts 在本树是 stub（isClassifierPermissionsEnabled 直接返回 false、classifyBashCommand 恒返回 matches:false）。真实实现是否在别的构建里存在，本树无法判断；因此「prompt: 规则」这条自动放行路径在本树上是不可达的。"
  - "yoloClassifier.ts 有 1495 行且同时存在「1 阶段 tool_use」与「2 阶段 XML」两套 stage 字段，无法从静态代码确定生产环境走哪一套；本文只按 classifyYoloAction 的返回契约描述。"
  - "services/policyLimits/index.ts 只暴露 isPolicyAllowed 等通用策略位，没有在权限目录里被引用的痕迹（grep 无命中）。policySettings 里的权限规则究竟由哪条链路写入、是否与 policyLimits 共享同一份远端数据，本树无法确认。"
  - "permissionExplainer.ts（generatePermissionExplanation）与 dialog 的接线只在组件侧被引用，本流程未展开；它是否影响 allow/deny/ask 而不只是展示，未验证。"
  - "useCanUseTool 传 source: 'config' 进日志，但 PermissionApprovalSource 类型里没有这一项，是否为有意的第四类来源无设计说明可读。"
  - "dontAsk 下 Bash 子命令若先被 1b 的 ask 规则命中，结果会是 ask 而非 deny；本树无测试文件，该组合路径无法验证。"
  - "isAgentSwarmsEnabled 除 USER_TYPE==='ant' 与环境变量/--agent-teams 外是否还有远端 gate，本树只读到前两者。"
---

# FLOW-04 权限系统

## 1. 一句话总览

每一次工具调用前，`hasPermissionsToUseTool` 先按「deny 规则 → ask 规则 → 工具自己的 `checkPermissions` → 工具级安全/交互否决 → bypass 模式 → allow 规则」这条固定阶梯算出一个 `allow` / `deny` / `ask`；若落到 `ask`，`useCanUseTool` 的 `case "ask"` 再按「coordinator 自动检查 → swarm worker 转发 → 交互弹窗」三段顺序回退去求解；用户点「总是允许」时，弹窗把一条 `PermissionUpdate` 回传给 `ctx.persistPermissions`，内存里的 `ToolPermissionContext` 立刻更新（下次命中走规则），同时只在 `localSettings`/`userSettings`/`projectSettings` 三个可编辑源上落盘。

一句话回答第二个问题：**「总是允许」记在 `ToolPermissionContext.alwaysAllowRules[destination]` 这个按来源分桶的字符串数组里**，落盘时写进对应 settings 文件的 `permissions.allow`；下次命中靠 `getAllowRules()` 把这个分桶表拍平成 `PermissionRule[]` 再做匹配，**没有单独的缓存或索引**。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant RunTool as runToolUse<br/>toolExecution.ts:921
    participant Hooks as resolveHookPermissionDecision<br/>toolHooks.ts:332
    participant CanUse as useCanUseTool<br/>useCanUseTool.tsx:32
    participant Core as hasPermissionsToUseTool<br/>permissions.ts:473
    participant Inner as hasPermissionsToUseToolInner<br/>permissions.ts:1158
    participant Tool as tool.checkPermissions<br/>Tool.ts:500 的实现
    participant Ctx as PermissionContext<br/>PermissionContext.ts:96
    participant Coord as handleCoordinatorPermission<br/>coordinatorHandler.ts:26
    participant Swarm as handleSwarmWorkerPermission<br/>swarmWorkerHandler.ts:40
    participant UI as handleInteractivePermission<br/>interactiveHandler.ts:57
    participant Store as ToolPermissionContext<br/>AppState

    RunTool->>Hooks: (hookPermissionResult, tool, input, canUseTool)
    alt hook 返回 allow 且无 requireCanUseTool
        Hooks->>Core: checkRuleBasedPermissions(仅规则子集)
        Core-->>Hooks: deny / ask / null
    else hook 无决策或 ask
        Hooks->>CanUse: canUseTool(..., forceDecision?)
    end
    CanUse->>Ctx: createPermissionContext(...)
    CanUse->>Core: hasPermissionsToUseTool(...)
    Core->>Inner: hasPermissionsToUseToolInner(tool, input, context)
    Inner->>Inner: 1a getDenyRuleForTool / 1b getAskRuleForTool
    Inner->>Tool: 1c await tool.checkPermissions(parsedInput, context)
    Tool-->>Inner: PermissionResult(allow/deny/ask/passthrough)
    Inner->>Inner: 1d deny / 1e requiresUserInteraction<br/>1f 内容级 ask 规则 / 1g safetyCheck
    Inner->>Inner: 2a bypassPermissions(含 plan 继承)<br/>2b toolAlwaysAllowedRule
    Inner-->>Core: 3. passthrough → ask
    Core->>Core: allow → 记 recordSuccess(仅 auto)<br/>ask → dontAsk 改写 / auto 分类器 / headless hook
    Core-->>CanUse: PermissionDecision

    alt behavior === "allow"
        CanUse->>Ctx: buildAllow(updatedInput, decisionReason)
        CanUse-->>RunTool: resolve(allow)
    else behavior === "deny"
        CanUse->>Ctx: logPermissionDecision(reject, config)
        CanUse-->>RunTool: resolve(deny)
    else behavior === "ask"
        opt awaitAutomatedChecksBeforeDialog 为 true
            CanUse->>Coord: handleCoordinatorPermission
            Coord->>Ctx: runHooks(permissionMode, suggestions, updatedInput)
            Coord->>Ctx: tryClassifier(pendingClassifierCheck)
            Coord-->>CanUse: decision 或 null（null = 交给下一个）
        end
        CanUse->>Swarm: handleSwarmWorkerPermission
        Swarm->>Ctx: tryClassifier(...)
        Swarm-->>CanUse: decision 或 null
        CanUse->>UI: handleInteractivePermission(params, resolve)（不返回 Promise）
        UI->>Store: pushToQueue(ToolUseConfirm)
        Note over UI,Store: 四个 racer 竞争：本地弹窗 /<br/>hook 异步 / bash 分类器异步 / bridge+channel 远端
        Store-->>UI: 用户选择
        UI->>Ctx: handleUserAllow(updatedInput, permissionUpdates)
        Ctx->>Ctx: persistPermissions(updates)
        Ctx->>Store: setToolPermissionContext(applyPermissionUpdates(...))
        Ctx->>Ctx: persistPermissionUpdates(updates) 仅三个可编辑源
        UI-->>RunTool: resolve(allow)
    end
    RunTool->>RunTool: allow → tool.call；否则构造 is_error tool_result
```

## 3. 分阶段正文

### 3.1 决策阶梯全图（先看这张 flowchart）

**做什么**：把 `hasPermissionsToUseToolInner` 的十一个判定节点按代码顺序画出来。**任何一个节点返回，整条链就终止**；只有全部落空才会走到第 3 步的 `passthrough → ask`。

```mermaid
flowchart TD
    A["入口 hasPermissionsToUseToolInner<br/>permissions.ts:1158"] --> A0{"abortSignal.aborted?<br/>permissions.ts:1163"}
    A0 -->|是| X0["throw AbortError<br/>命中即终止"]
    A0 -->|否| S1a{"1a 整工具 deny 规则<br/>getDenyRuleForTool<br/>permissions.ts:1170"}
    S1a -->|命中| D1["deny / reason:rule<br/>命中即终止"]
    S1a -->|未命中| S1b{"1b 整工具 ask 规则<br/>getAskRuleForTool<br/>permissions.ts:1183"}
    S1b -->|命中且非 sandbox 自动放行| K1["ask / reason:rule<br/>命中即终止"]
    S1b -->|未命中或可 sandbox 放行| S1c["1c tool.checkPermissions<br/>permissions.ts:1216"]
    S1c --> S1d{"1d 工具返回 deny?<br/>permissions.ts:1225"}
    S1d -->|是| D2["deny<br/>命中即终止"]
    S1d -->|否| S1e{"1e requiresUserInteraction<br/>且返回 ask?<br/>permissions.ts:1230"}
    S1e -->|是| K2["ask<br/>命中即终止"]
    S1e -->|否| S1f{"1f 内容级 ask 规则<br/>ruleBehavior==='ask'<br/>permissions.ts:1238"}
    S1f -->|是| K3["ask<br/>命中即终止（bypass 也拦）"]
    S1f -->|否| S1g{"1g safetyCheck<br/>permissions.ts:1252"}
    S1g -->|是| K4["ask<br/>命中即终止（bypass 也拦）"]
    S1g -->|否| S2a{"2a mode==='bypassPermissions'<br/>或 plan 且 isBypassAvailable<br/>permissions.ts:1269"}
    S2a -->|是| A1["allow / reason:mode<br/>命中即终止"]
    S2a -->|否| S2b{"2b toolAlwaysAllowedRule<br/>permissions.ts:1283"}
    S2b -->|命中| A2["allow / reason:rule<br/>命中即终止"]
    S2b -->|未命中| S3{"3 passthrough → ask<br/>permissions.ts:1299"}
    S3 --> P["回到 hasPermissionsToUseTool 后处理<br/>permissions.ts:505"]

    P --> M1{"mode === 'dontAsk'?<br/>permissions.ts:508"}
    M1 -->|是| D3["deny / DONT_ASK_REJECT_MESSAGE<br/>命中即终止"]
    M1 -->|否| M2{"auto 或 plan+autoActive?<br/>permissions.ts:522"}
    M2 -->|是| C0{"safetyCheck 且不可分类器审批?<br/>permissions.ts:529"}
    C0 -->|是| C1["保留 ask（或 headless 下 deny）<br/>命中即终止"]
    C0 -->|否| C2["acceptEdits 快路 → 安全工具白名单<br/>→ classifyYoloAction（await）<br/>permissions.ts:607 / 660 / 693"]
    C2 --> C3{"连续 3 次或累计 20 次拒绝?<br/>permissions.ts:984"}
    C3 -->|是| C4["改回 ask（headless 抛 AbortError）<br/>命中即终止"]
    C3 -->|否| M3
    M2 -->|否| M3{"shouldAvoidPermissionPrompts?<br/>permissions.ts:932"}
    M3 -->|是| M4["PermissionRequest hooks<br/>→ 仍无决策则 AUTO_REJECT deny<br/>命中即终止"]
    M3 -->|否| OUT["返回 ask，进入三段顺序回退<br/>useCanUseTool.tsx:93"]
```

**关键锚点**：[`hasPermissionsToUseToolInner @ src/utils/permissions/permissions.ts:1158`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1158)、[`hasPermissionsToUseTool @ src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473)、[`checkRuleBasedPermissions @ src/utils/permissions/permissions.ts:1071`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1071)、[`handleDenialLimitExceeded @ src/utils/permissions/permissions.ts:984`](../../../claude-code-main/src/utils/permissions/permissions.ts#L984)。

**为什么这么设计**：这是一条**单向下行、先否决后放行**的阶梯。否决类节点（deny / 内容级 ask / safetyCheck / requiresUserInteraction）全部排在模式节点（2a bypass）之前，所以「模式」不能推翻规则；而 allow 类节点（2b 整工具 allow 规则）排在模式之后，意味着 bypass 优先于显式 allow——不是因为 allow 更弱，而是因为两者结果相同，把更便宜的判断放前面。`passthrough` 这个第四种取值是刻意的：工具可以表达「我查了，但没有意见」，由外层统一翻译成 `ask`，避免每个工具自己拼提示文案。`dontAsk`、`auto`、headless 三者的改写放在 `hasPermissionsToUseTool` 而不是 `Inner`，注释明确写了理由——**放在最后才能不被 `Inner` 里的 early return 绕过**。

**常见误解**：
- 误解：`checkPermissions` 是判定入口。实际它只是阶梯中的第 1c 步，且它的返回值可以被 1d/1e/1f/1g 之外的后续节点覆盖（例如它返回 `passthrough`，最终被 2b 的整工具 allow 规则改成 `allow`，或保留为 `ask`）。
- 误解：deny 和 allow 是「同优先级、看谁先匹配」。实际是**按行为分类整体排序**：`getDenyRules` 全部查完才轮到 `getAllowRules`。
- 误解：`feature('BASH_CLASSIFIER')` 包裹的自动放行是默认路径。本树里 `isClassifierPermissionsEnabled()` 恒为 `false`（stub 实现），该分支在外部构建中不生效。

### 3.2 规则从哪来：来源合并与解析

**做什么**：把散落在 settings 文件、CLI 参数、slash command 前置元数据、内存 session 里的规则，拍平成 `PermissionRule[]`，并解析规则字符串。

来源集合写死在一处：`PERMISSION_RULE_SOURCES = [...SETTING_SOURCES, 'cliArg', 'command', 'session']`，即 **userSettings → projectSettings → localSettings → flagSettings → policySettings → cliArg → command → session** 这八个桶。`getAllowRules` / `getDenyRules` / `getAskRules` 三个函数结构完全一样：对这个数组做 `flatMap`，把每个桶里的字符串经 `permissionRuleValueFromString` 解析成 `PermissionRuleValue`。**没有跨来源的优先级表**——顺序只决定「同一行为下第一个被报告出来的规则是哪个」，不改变结果。

规则字符串的解析（`permissionRuleParser.ts`）是纯语法层：
- `ToolName` → `{ toolName }`，`ruleContent` 为 `undefined`，代表**整工具**规则；
- `ToolName(content)` → `{ toolName, ruleContent: content }`，代表**内容级**规则；
- 找第一个未转义 `(` 和最后一个未转义 `)`，且 `)` 必须在串尾，否则整串当工具名；
- `content` 是空串或单独的 `*` → 退化成整工具规则（所以 `Bash()` 与 `Bash(*)` 都等于 `Bash`）；
- 内容里的括号用 `\(` / `\)` 转义，反斜杠翻倍；解析时反向还原。转义顺序不可交换（先转义反斜杠，再转义括号）。
- 工具名过 `normalizeLegacyToolName`，把 `Task`→`Agent`、`KillShell`→`TaskStop`、`AgentOutputTool`/`BashOutputTool`→`TaskOutput` 等历史名归一到现名。

内容怎么被解释，完全交给工具。文件类工具用 `matchingRuleForInput` 把 `ruleContent` 当 glob（用 `ignore` 库匹配，`/**` 后缀先剥掉再匹配）；Bash 用 `parsePermissionRule` 把 `ruleContent` 归成三类：`prefix`（老语法 `npm:*`）、`wildcard`（含未转义 `*`）、`exact`。

**关键锚点**：[`PERMISSION_RULE_SOURCES @ src/utils/permissions/permissions.ts:109`](../../../claude-code-main/src/utils/permissions/permissions.ts#L109)、[`getAllowRules @ src/utils/permissions/permissions.ts:122`](../../../claude-code-main/src/utils/permissions/permissions.ts#L122)、[`permissionRuleValueFromString @ src/utils/permissions/permissionRuleParser.ts:93`](../../../claude-code-main/src/utils/permissions/permissionRuleParser.ts#L93)、[`permissionRuleValueToString @ src/utils/permissions/permissionRuleParser.ts:144`](../../../claude-code-main/src/utils/permissions/permissionRuleParser.ts#L144)、[`matchingRuleForInput @ src/utils/permissions/filesystem.ts:955`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L955)、[`parsePermissionRule @ src/utils/permissions/shellRuleMatching.ts:159`](../../../claude-code-main/src/utils/permissions/shellRuleMatching.ts#L159)。

**为什么这么设计**：来源用「分桶的字符串数组」而不是「扁平的规则对象列表」，是因为**写回**需要知道该往哪个文件写。`ToolPermissionRulesBySource` 的 key 直接就是 `PermissionUpdateDestination` 的名字，`applyPermissionUpdate` 的 `addRules` 分支可以用 `[update.destination]` 直接定位桶。如果把来源摊平就丢掉了写回目标。

**常见误解**：
- 误解：`policySettings` 优先级最高所以它的 allow 能压过 `localSettings` 的 deny。实际同行为内无语义优先级，跨行为才是 deny > ask > allow。
- 误解：`Bash(npm run test:*)` 里的 `:*` 是新通配符。它是**老的前缀语法**，`hasWildcards` 会显式把它排除出 wildcard 判定。
- 误解：`Read(./src/**)` 是按 cwd 相对匹配。实际 `matchingRuleForInput` 会对每个 root 算相对路径，路径落在 root 之外（`..` 开头）直接跳过该 root。

### 3.3 三种来源的「谁先谁后」：规则 / 分类器 / 用户交互

**做什么**：回答「deny 优先还是 allow 优先，规则 vs 分类器 vs 用户谁先」。

顺序是：**规则（同步）→ 分类器（异步 await）→ 用户交互（阻塞）**，但三者之间还有两次「改写」插入。

1. **规则永远最先**，且在 `Inner` 内部就完成，不经过任何 await（除 `tool.checkPermissions` 本身）。`deny` 与内容级 `ask` 一旦命中，后面的分类器和弹窗都不会被考虑。
2. **分类器只在 `ask` 之后介入**，两种完全不同的分类器：
   - `BASH_CLASSIFIER` 的 **prompt 规则分类器**：`tool.checkPermissions` 返回 `ask` 时附带 `pendingClassifierCheck`，`ctx.tryClassifier` 调 `awaitClassifierAutoApproval`，命中则直接 `allow`。
   - `TRANSCRIPT_CLASSIFIER` 的 **auto mode 分类器**：`classifyYoloAction` 拿完整 transcript + 当前动作判是否 block。这是**同步等待**（`await`），不是 race——[`permissions.ts:693`](../../../claude-code-main/src/utils/permissions/permissions.ts#L693) 处直接 `await`，在此期间 `setClassifierChecking(toolUseID)` 让 UI 显示「分类器检查中」。
3. **用户交互**只在前两者都没结论时才出现，且它自己内部还有四个 racer（见 3.4）。

**关键锚点**：[`tryClassifier @ src/hooks/toolPermission/PermissionContext.ts:176`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L176)、[`classifyYoloAction @ src/utils/permissions/yoloClassifier.ts:1012`](../../../claude-code-main/src/utils/permissions/yoloClassifier.ts#L1012)、[`runHooks @ src/hooks/toolPermission/PermissionContext.ts:216`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L216)。

**为什么这么设计**：把分类器放在规则之后、用户之前，是为了让「便宜的确定性判断」先跑完，只有真正模糊的动作才付推理成本。而 auto mode 选择 `await` 而不是 race，是因为它的输出要参与拒绝计数（连续 3 次拒绝要降级回弹窗），race 会让计数不可靠。

**常见误解**：
- 误解：两个分类器是同一个东西。它们是**两套独立 feature flag、两套独立触发条件、两套不同并发模型**（bash 分类器可与弹窗 race，auto 分类器必须 await）。
- 误解：`PermissionRequest` hook 也在 `Inner` 里。它在 handler 层（`ctx.runHooks`），只在 `ask` 之后才跑。

### 3.4 `ask` 之后：三段顺序回退（本流程最关键的结构）

**做什么**：`useCanUseTool.tsx` 的 `case "ask"`（第 93 行）里，依次尝试三个 handler，**前两个返回 `null` 表示「我不处理，交给下一个」**，最后一个不返回而是通过回调 `resolve`。

| 次序 | handler | 触发条件（精确） | 返回值语义 | 行号 |
| --- | --- | --- | --- | --- |
| 1 | `handleCoordinatorPermission` | `appState.toolPermissionContext.awaitAutomatedChecksBeforeDialog` 为真 | `PermissionDecision` 直接收口；`null` 继续 | 调用 [`useCanUseTool.tsx:96`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L96)，定义 [`coordinatorHandler.ts:26`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L26)，导出 `:64` |
| 2 | `handleSwarmWorkerPermission` | `isAgentSwarmsEnabled() && isSwarmWorker()`（`teamName` 与 `agentId` 皆非空且非 leader） | `PermissionDecision` 收口；`null` 继续 | 调用 [`useCanUseTool.tsx:113`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L113)，定义 [`swarmWorkerHandler.ts:40`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L40)，导出 `:158` |
| 3 | `handleInteractivePermission` | 无条件兜底 | **不返回 Promise**，用 `resolve` 回调收口 | 调用 [`useCanUseTool.tsx:160`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L160)，定义 [`interactiveHandler.ts:57`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L57)，导出 `:535` |

三段之间的顺序**不是互斥分派**，而是依次「要不要我处理」。注意第 1 段的开关 `awaitAutomatedChecksBeforeDialog` 是在 `runAgent` 里设置的：后台 agent（`isAsync`）且仍能显示弹窗（`!shouldAvoidPrompts`）时为真，注释说这适用于 `bubble` 模式与显式 `canShowPermissionPrompts`。

第 3 段内部有四个并发 racer，都靠 `createResolveOnce` 的 `claim()` 做原子「检查并置位」，谁先 `claim` 成功谁赢：
1. 本地弹窗（`ToolUseConfirm.onAllow` / `onReject` / `onAbort`）；
2. `PermissionRequest` hook（`ctx.runHooks`，异步）；
3. bash 分类器（`executeAsyncClassifierCheck`，异步，`shouldContinue: () => !isResolved() && !userInteracted`，即用户一动键盘就放弃）；
4. bridge（CCR / claude.ai）与 channel（手机聊天）远端响应。

还有一个 `recheckPermission` 回调：模式被远端切换后重新跑一遍 `hasPermissionsToUseTool`，若变成 `allow` 则直接收口并 dismiss 远端弹窗。

**关键锚点**：[`case "ask" @ src/hooks/useCanUseTool.tsx:93`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L93)、[`handleCoordinatorPermission @ src/hooks/toolPermission/handlers/coordinatorHandler.ts:64`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L64)、[`handleSwarmWorkerPermission @ src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:158`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L158)、[`handleInteractivePermission @ src/hooks/toolPermission/handlers/interactiveHandler.ts:535`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L535)、[`createResolveOnce @ src/hooks/toolPermission/PermissionContext.ts:75`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L75)、[`isSwarmWorker @ src/utils/swarm/permissionSync.ts:596`](../../../claude-code-main/src/utils/swarm/permissionSync.ts#L596)。

**为什么这么设计**：三个场景对「等」的容忍度完全不同。coordinator（后台 agent 可弹窗）愿意先同步等自动检查跑完，因为晚一点打扰用户是可接受的；swarm worker 不能弹窗，必须把请求丢给 leader，所以只能转发或等分类器；主 agent 必须立刻把弹窗画出来，所以自动化检查只能**并行 race**，且一检测到用户开始操作（200ms 宽限期后）就主动放弃分类器。把三者写成顺序回退而不是 `switch`，是为了让 coordinator 场景在自动检查失败（抛错）时能安全降级到弹窗——`coordinatorHandler` 的 `catch` 打完日志就 `return null`。

**常见误解**：
- 误解：`awaitAutomatedChecksBeforeDialog` 为真时就走 coordinator handler、为假就走 interactive。实际它是**第 1 段的开关**，为假时第 1 段跳过，第 2、3 段照常；且第 3 段会根据同一个 flag 决定「要不要再跑一次 hooks/分类器」（[`interactiveHandler.ts:411`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L411) 与 `:438` 都写成 `if (!awaitAutomatedChecksBeforeDialog)`，避免重复执行）。
- 误解：三个 handler 的导出名与文件名一致。实际是 `interactiveHandler.ts`→`handleInteractivePermission`、`coordinatorHandler.ts`→`handleCoordinatorPermission`、`swarmWorkerHandler.ts`→`handleSwarmWorkerPermission`，容易按文件名搜不到。
- 误解：`handleInteractivePermission` 是 async 的所以调用处会 await。它**返回 void**，函数注释明确写了「sets up callbacks that eventually call resolve()，本函数不返回 Promise」。

### 3.5 六种权限模式 × 行为差异

**做什么**：把模式对判定的影响限定在「`Inner` 里读 `mode` 的地方 + `hasPermissionsToUseTool` 后处理 + 工具内部读 `mode`」。`plan` 在本流程里**没有按名字分叉**——`permissions.ts` 全文只有两处提到 `'plan'`，且都是复合条件（`plan && isBypassPermissionsModeAvailable`、`plan && isAutoModeActive()`）；`filesystem.ts` 里的 `'plan'` 只影响**建议**（要不要建议 `setMode:acceptEdits`）。

| 模式 | `Inner` 里怎么走 | 落到 `ask` 之后 | 谁读 `mode` 改变结果 | 备注 |
| --- | --- | --- | --- | --- |
| `default` | 完整阶梯：deny → ask → 工具 → 1d/1e/1f/1g → bypass(否) → allow 规则 → `passthrough→ask` | 三段回退全开，落交互弹窗 | 仅工具内部（如 Bash 的 `checkPermissionMode` 对不同 base command 返回 passthrough） | 唯一「什么都没被改写」的模式 |
| `plan` | 与 `default` 相同，**外加**：若 `isBypassPermissionsModeAvailable` 为真，2a 直接 `allow`（继承 bypass）；若 `isAutoModeActive()` 为真，走 auto 分类器分支 | 同 `default`；但 auto-in-plan 时改走分类器 | [`permissions.ts:523`](../../../claude-code-main/src/utils/permissions/permissions.ts#L523)、[`permissions.ts:1270`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1270)、[`filesystem.ts:1446`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1446)（仅建议） | plan 的「只读」约束主要来自工具池与 `EnterPlanMode`/`ExitPlanMode`，不在本判定链里 |
| `bypassPermissions` | 2a 命中即 `allow`，但 1a/1d/1e/1f/1g 全部**先于**它 | 通常不出现；出现则照常回退 | [`permissions.ts:1269`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1269)、[`BashTool/modeValidation.ts:77`](../../../claude-code-main/src/tools/BashTool/modeValidation.ts#L77)（返回 passthrough 让主流程处理） | 见 3.7：并非完全绕过 |
| `acceptEdits` | `Inner` 不读它；由工具自己读：文件写入在允许工作目录内直接 `allow`（[`filesystem.ts:1366`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1366)），Bash 对文件系统类命令直接 `allow`（[`BashTool/modeValidation.ts:39`](../../../claude-code-main/src/tools/BashTool/modeValidation.ts#L39)） | 未命中工具快路时照常 `ask` | [`filesystem.ts:1366`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1366)、[`BashTool/modeValidation.ts:39`](../../../claude-code-main/src/tools/BashTool/modeValidation.ts#L39)、`context.mode === 'acceptEdits'` 在两处 pathValidation 里放宽读操作 | 语义是「编辑免问」，不是「全部免问」 |
| `dontAsk` | `Inner` 不读它（Bash 的 `checkPermissionMode` 显式返回 passthrough 交给主流程） | **后处理里把任何残留 `ask` 改写成 `deny`**，message 用 `DONT_ASK_REJECT_MESSAGE` | [`permissions.ts:508`](../../../claude-code-main/src/utils/permissions/permissions.ts#L508) | 改写放在最后，注释说明是为了不被 early return 绕过 |
| `auto` | `Inner` 不读它；全部逻辑在 `hasPermissionsToUseTool` 后处理：safetyCheck 不可审批→保留 ask/headless deny → `requiresUserInteraction`→保留 ask → PowerShell 守卫 → acceptEdits 快路 → 安全工具白名单 → `classifyYoloAction` await | 分类器 allow → 直接收口；block → `deny`（含 `buildYoloRejectionMessage`）；连续 3/累计 20 → 降级回 `ask` | [`permissions.ts:522`](../../../claude-code-main/src/utils/permissions/permissions.ts#L522)、[`permissions.ts:607`](../../../claude-code-main/src/utils/permissions/permissions.ts#L607)、[`permissions.ts:660`](../../../claude-code-main/src/utils/permissions/permissions.ts#L660)、[`permissions.ts:693`](../../../claude-code-main/src/utils/permissions/permissions.ts#L693)、[`classifierDecision.ts:96`](../../../claude-code-main/src/utils/permissions/classifierDecision.ts#L96) | 受 `feature('TRANSCRIPT_CLASSIFIER')` 控制；外部构建下 `INTERNAL_PERMISSION_MODES` 不含 `auto` |

另有内部值 `bubble`：出现在 `InternalPermissionMode` 与 `isExternalPermissionMode` 的排除列表里，在 `runAgent` 中影响 `shouldAvoidPrompts` 的计算（`bubble` 恒为「可以显示弹窗」），并作为 `forkSubagent` 的默认 `permissionMode`。它**不是**可持久化的 `ExternalPermissionMode`，`setMode` 更新的 zod schema 也只接受外部模式。

**关键锚点**：[`EXTERNAL_PERMISSION_MODES @ src/types/permissions.ts:16`](../../../claude-code-main/src/types/permissions.ts#L16)、[`INTERNAL_PERMISSION_MODES @ src/types/permissions.ts:33`](../../../claude-code-main/src/types/permissions.ts#L33)、[`permissionUpdateSchema @ src/utils/permissions/PermissionUpdateSchema.ts:42`](../../../claude-code-main/src/utils/permissions/PermissionUpdateSchema.ts#L42)、[`checkPermissionMode @ src/tools/BashTool/modeValidation.ts:72`](../../../claude-code-main/src/tools/BashTool/modeValidation.ts#L72)、[`getNextPermissionMode @ src/utils/permissions/getNextPermissionMode.ts:34`](../../../claude-code-main/src/utils/permissions/getNextPermissionMode.ts#L34)。

**为什么这么设计**：`acceptEdits` 与 `auto` 故意不放进 `Inner`，因为它们是「工具语义相关」的放宽——只有工具自己知道「这个输入是不是一次编辑」「这个命令是不是文件系统命令」，框架层无法泛化。而 `dontAsk` 是纯粹的「把 ask 变成 deny」，与工具无关，所以放在框架层的最后一步。

**常见误解**：
- 误解：`plan` 模式会让 `checkPermissions` 返回 deny。实际 `plan` 在判定链里只参与两个复合条件，其余靠工具池。
- 误解：`acceptEdits` 等于「所有工具都允许」。它对 Bash 只对 `isFilesystemCommand` 的 base command 放行，对其他命令仍返回 passthrough 并可能落 `ask`。

### 3.6 「总是允许」：决定被记在哪、下次怎么命中

**做什么**：把弹窗的返回值一路追到内存与磁盘。

调用链是 `onAllow(updatedInput, permissionUpdates, feedback, contentBlocks)` → `ctx.handleUserAllow(...)` → `await this.persistPermissions(permissionUpdates)` → 两件并行的事：

1. **内存**：`setToolPermissionContext(applyPermissionUpdates(appState.toolPermissionContext, updates))`。`applyPermissionUpdate` 按 `update.type` 分支：`addRules`/`replaceRules`/`removeRules` 先按 `behavior` 选桶（`alwaysAllowRules` / `alwaysDenyRules` / `alwaysAskRules`），再按 `destination` 定位子数组；`addDirectories`/`removeDirectories` 改 `additionalWorkingDirectories`（`Map`）；`setMode` 改 `mode`。这是**立即生效且不可回滚**的。
2. **磁盘**：`persistPermissionUpdates(updates)` 逐个调 `persistPermissionUpdate`，**开头就有一道门**：`if (!supportsPersistence(update.destination)) return`。

`supportsPersistence` 只认三个值：`localSettings` / `userSettings` / `projectSettings`。

**哪些更新不能持久化，为什么**：

| destination | 能落盘吗 | 原因（代码事实） |
| --- | --- | --- |
| `userSettings` | 能，写 `~/.claude` 级 settings 的 `permissions.{allow,deny,ask}` | 在 `supportsPersistence` 白名单里 |
| `projectSettings` | 能，写项目内共享 settings | 同上 |
| `localSettings` | 能，写项目内 gitignored settings | 同上；**「总是允许」的默认目标就是它** |
| `session` | **不能**，只在内存 | `supportsPersistence` 返回 false；`session` 桶只存在于 `ToolPermissionContext` 里，没有对应文件 |
| `cliArg` | **不能**，来自命令行 | 同上；`cliArg` 规则由 `--allowed-tools` 注入，本流程只读不写 |
| `flagSettings` / `policySettings` / `command` | **根本不能作为目的地** | 它们出现在 `PermissionRuleSource`（读取侧）里，但不在 `PermissionUpdateDestination` 的 zod 枚举里；`permissionSetup.ts` 的 `isPermissionUpdateDestination` 显式排除了它们 |

另外还有一道策略门：`allowManagedPermissionRulesOnly` 为真时（`policySettings` 里的企业开关），`shouldShowAlwaysAllowOptions()` 返回 false，弹窗直接**不显示任何「总是允许」选项**；即使有更新传进来，`addPermissionRulesToSettings` 也会在写入前 return。`syncPermissionRulesFromDisk` 在这种情况下还会把所有非 policy 来源的三种行为清空。

不同弹窗给出的 `destination` 并不统一，这是读代码时必须注意的细节：

| 弹窗选项 | 产生的 update | destination |
| --- | --- | --- |
| 通用 fallback 的 `yes-dont-ask-again` | `addRules` + 只有 `toolName`（整工具规则） | `localSettings` |
| Bash 的 `yes-prefix-edited` | `addRules` + `ruleContent = trimmedPrefix`（用户可编辑前缀） | `localSettings` |
| Bash 的 `yes-apply-suggestions` | 直接用 `permissionResult.suggestions`（由工具算好，可能是 `addRules` + `addDirectories`） | 工具决定，Bash 的 `suggestions` 是 `localSettings` |
| Bash 的 `yes-classifier-reviewed` | `addRules` + `ruleContent = createPromptRuleContent(描述)`（`prompt: ...`） | `session`（**不落盘**） |
| 文件写入的 `setMode:acceptEdits` / `addDirectories` | `setMode` / `addDirectories` | `session`（**不落盘**） |
| 远端 bridge 返回的 `updatedPermissions` | 原样透传 | 由远端决定 |

「下次怎么命中」：下一次工具调用时，`getAllowRules(context)` 重新把这个分桶表拍平，`toolAlwaysAllowedRule` 或工具的 `matchingRuleForInput` 做匹配。**没有索引、没有反向缓存**，每次都是全量线性扫描。

**关键锚点**：[`applyPermissionUpdate @ src/utils/permissions/PermissionUpdate.ts:55`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L55)、[`applyPermissionUpdates @ src/utils/permissions/PermissionUpdate.ts:196`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L196)、[`supportsPersistence @ src/utils/permissions/PermissionUpdate.ts:208`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L208)、[`persistPermissionUpdate @ src/utils/permissions/PermissionUpdate.ts:222`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L222)、[`persistPermissionUpdates @ src/utils/permissions/PermissionUpdate.ts:349`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L349)、[`handleUserAllow @ src/hooks/toolPermission/PermissionContext.ts:291`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L291)、[`persistPermissions @ src/hooks/toolPermission/PermissionContext.ts:139`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L139)、[`shouldAllowManagedPermissionRulesOnly @ src/utils/permissions/permissionsLoader.ts:31`](../../../claude-code-main/src/utils/permissions/permissionsLoader.ts#L31)。

**为什么这么设计**：把「内存应用」和「磁盘持久化」拆开，是为了让 `session` 类更新仍然能立刻生效但绝不污染用户的配置文件——`setMode:acceptEdits` 和「加一个工作目录」本质是本次会话的意图，不该变成永久设置。`persistPermissions` 的返回值只用于日志（`source: { type: 'user', permanent: boolean }` 与 `tengu_tool_use_granted_in_prompt_permanent` / `_temporary` 两个事件），**不影响判定结果**：即使是 `session` 更新，本次判定也已经 allow 了。

**常见误解**：
- 误解：「总是允许」写进 `settings.json` 的 `permissions.allow`。通用弹窗和 Bash 前缀实际写 `localSettings`（gitignored 的本地文件），只有显式选「保存到用户设置」的路径才写 `userSettings`。
- 误解：`supportsPersistence` 为 false 时更新被丢弃。实际**内存里已经应用了**，只是不落盘。
- 误解：`removeRules` 是按字符串精确比对。实际落盘路径会做一次 `parse → serialize` 归一化，让 `Bash(*)` 和 `Bash` 视为同一条。

### 3.7 分类器、拒绝计数、bypass 开关

**做什么**：把三个「非规则、非用户」的判定源讲清。

**（a）分类器家族的关系**（这是容易混的部分）：

| 文件 | 角色 | 与谁交互 |
| --- | --- | --- |
| `bashClassifier.ts` | **prompt 规则分类器**的接口层：定义 `PROMPT_PREFIX = 'prompt:'`、`ClassifierResult`、`createPromptRuleContent`、`isClassifierPermissionsEnabled`、`classifyBashCommand`。规则字符串 `Bash(prompt: 描述)` 里的 `prompt:` 前缀就是它的命名空间。 | 被 `bashPermissions` 调用；本树是 stub，`isClassifierPermissionsEnabled()` 恒 false |
| `classifierShared.ts` | 两个分类器共用的提示词/工具描述片段 | 被上面两者引用 |
| `classifierDecision.ts` | **不需要分类器的安全工具白名单** `SAFE_YOLO_ALLOWLISTED_TOOLS`：Read/Grep/Glob/LSP/ToolSearch/ListMcpResources/TodoWrite/Task*/AskUserQuestion/Enter|ExitPlanMode/Team*/SendMessage/Sleep 等；`isAutoModeAllowlistedTool` 是唯一出口 | 被 [`permissions.ts:660`](../../../claude-code-main/src/utils/permissions/permissions.ts#L660) 调用，命中即 `allow`，**跳过分类器 API 调用** |
| `autoModeState.ts` | auto 模式的**进程级开关**：`autoModeActive`、`autoModeFlagCli`、`autoModeCircuitBroken`（熔断） | `isAutoModeActive()` 被 [`permissions.ts:523`](../../../claude-code-main/src/utils/permissions/permissions.ts#L523) 读（决定 `plan` 下是否走分类器）；熔断状态被 `isAutoModeGateEnabled` 读 |
| `yoloClassifier.ts` | **auto mode 的 AI 分类器实现**：`classifyYoloAction(messages, action, tools, context, signal)`，把 transcript + 当前动作压成 prompt 问模型「该不该 block」，返回 `YoloClassifierResult`（含 `shouldBlock`、`reason`、`unavailable`、`transcriptTooLong`、两阶段 usage/requestId）；`formatActionForClassifier` 只把一次 tool_use 包成一条 transcript entry | 被 [`permissions.ts:693`](../../../claude-code-main/src/utils/permissions/permissions.ts#L693) **同步 await** |
| `denialTracking.ts` | 拒绝计数状态机 | 被 auto 分支读写 |

auto 模式判定是**同步等待**（阻塞该次工具调用），但内部有两条失败降级：`unavailable`（API 错误）时读 `tengu_iron_gate_closed`（默认 true）决定 fail-closed（`deny` + `buildClassifierUnavailableMessage`）还是 fail-open（退回原始 `ask`）；`transcriptTooLong` 时视为确定性错误，直接退回 `ask`（headless 下抛 `AbortError`）。

**（b）拒绝计数**：`DenialTrackingState = { consecutiveDenials, totalDenials }`，`DENIAL_LIMITS = { maxConsecutive: 3, maxTotal: 20 }`。`recordDenial` 双加一，`recordSuccess` 只把 `consecutiveDenials` 清零（`totalDenials` 保留）。`shouldFallbackToPrompting` 命中任一上限即真。触发后的行为：headless（`shouldAvoidPermissionPrompts`）直接 `throw AbortError('Agent aborted: too many classifier denials in headless mode')`；交互模式把结果改写成 `ask`，`decisionReason.reason` 前置一句 `N consecutive actions were blocked` 或 `N actions were blocked this session`，让用户看到分类器理由后再决定。命中 total 上限时会把两个计数一起归零。计数写入位置因调用者而异：有 `localDenialTracking`（异步子 agent，`setAppState` 是 no-op）就原地 `Object.assign`，否则写进 `appState.denialTracking`。

**（c）bypass 开关与「是否真的完全绕过」**：
- `initializeToolPermissionContext` 里计算 `isBypassPermissionsModeAvailable = (mode === 'bypassPermissions' || allowDangerouslySkipPermissions) && !statsigGate && !settingsGate`——即**必须先显式声明要用 bypass，才谈得上「可用」**。
- `bypassPermissionsKillswitch.ts` 的 `checkAndDisableBypassPermissionsIfNeeded` 在组件 mount 时**只跑一次**（`bypassPermissionsCheckRan` 模块级 flag），读 `shouldDisableBypassPermissions()`（即 `tengu_disable_bypass_permissions_mode` gate）；命中就 `createDisabledBypassPermissionsContext`：若当前正在 bypass，先 `setMode` 到 `default`（destination `session`），再把 `isBypassPermissionsModeAvailable` 置 false。`/login` 后需要手动 `resetBypassPermissionsCheck()` 重跑。
- 另一条同义路径 `checkAndDisableBypassPermissions`（[`permissionSetup.ts:1411`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1411)）不降级而是直接 `gracefulShutdown(1, 'bypass_permissions_disabled')`。
- **bypass 不是完全绕过**：`Inner` 里 1a（整工具 deny 规则）、1d（工具返回 deny）、1e（`requiresUserInteraction` + ask）、1f（内容级 ask 规则）、1g（`safetyCheck`）全部排在 2a 之前。`checkRuleBasedPermissions` 的存在就是这个子集的显式抽象，注释写明它是「bypassPermissions mode respects 的那一部分」。此外 Bash 的 `checkPermissionMode` 在 bypass 下自己返回 passthrough，把决定权交回主流程。所以 bypass 的准确语义是：**跳过 allow 规则查询与「无意见」的默认 ask，但不跳过任何否决类节点**。

**关键锚点**：[`PROMPT_PREFIX @ src/utils/permissions/bashClassifier.ts:3`](../../../claude-code-main/src/utils/permissions/bashClassifier.ts#L3)、[`isAutoModeAllowlistedTool @ src/utils/permissions/classifierDecision.ts:96`](../../../claude-code-main/src/utils/permissions/classifierDecision.ts#L96)、[`isAutoModeActive @ src/utils/permissions/autoModeState.ts:15`](../../../claude-code-main/src/utils/permissions/autoModeState.ts#L15)、[`formatActionForClassifier @ src/utils/permissions/yoloClassifier.ts:1487`](../../../claude-code-main/src/utils/permissions/yoloClassifier.ts#L1487)、[`DENIAL_LIMITS @ src/utils/permissions/denialTracking.ts:12`](../../../claude-code-main/src/utils/permissions/denialTracking.ts#L12)、[`shouldFallbackToPrompting @ src/utils/permissions/denialTracking.ts:40`](../../../claude-code-main/src/utils/permissions/denialTracking.ts#L40)、[`checkAndDisableBypassPermissionsIfNeeded @ src/utils/permissions/bypassPermissionsKillswitch.ts:19`](../../../claude-code-main/src/utils/permissions/bypassPermissionsKillswitch.ts#L19)、[`createDisabledBypassPermissionsContext @ src/utils/permissions/permissionSetup.ts:1389`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1389)、[`isAutoModeGateEnabled @ src/utils/permissions/permissionSetup.ts:1283`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1283)。

**为什么这么设计**：`classifierDecision.ts` 的白名单与 `yoloClassifier` 分开，是为了把「确定性安全」与「需要推理」两类工具分开，省掉绝大多数分类器调用；白名单里注释明确写了「不含写/编辑工具——那些走 acceptEdits 快路」。bypass 保留否决节点的设计意图，代码注释直接给了理由：内容级 ask 规则和 safetyCheck「must be respected even in bypass mode, just as deny rules are respected at step 1d」。

**常见误解**：
- 误解：`autoModeState.ts` 是分类器实现。它只是三个布尔开关的持有者。
- 误解：bypass 下什么都不问。safetyCheck（`.git/`、`.claude/`、`.vscode/`、shell 配置等）仍会 `ask`。
- 误解：熔断（circuit broken）与 gate 关闭是一回事。`isAutoModeGateEnabled` 三者取与：熔断、settings 里 `disableAutoMode: 'disable'`、模型是否支持 auto。

### 3.8 结果回到主循环 & 被拒绝时的 ToolResult

**做什么**：`resolve(decision)` 之后，控制权回到 `toolExecution.ts`。

- `allow`：`processedInput = resolved.input`，随后 `tool.call(...)`。
- 非 `allow`（`deny` 或残留 `ask`）：在 [`toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995) 进拒绝分支，构造
  ```
  { type: 'tool_result', content: errorMessage, is_error: true, tool_use_id: toolUseID }
  ```
  外面套一条 `createUserMessage`，`toolUseResult` 写成 `Error: ${errorMessage}`，并把 `contentBlocks`（用户粘贴的图片）作为**顶层** block 追加在 `tool_result` 之后（因为 `is_error` 的 `tool_result` 不接受非文本块）。同时生成连续的 `imagePasteIds`。之后再跑 `PermissionDenied` hook；若 hook 返回 `{retry: true}`，会告诉模型可以重试。

`errorMessage` 就是 `decision.message`，来源按拒绝原因不同：

| 场景 | 常量/构造器 | 形态 |
| --- | --- | --- |
| 交互弹窗点「No」无反馈（主 agent） | `REJECT_MESSAGE` | 「The user doesn't want to proceed…STOP what you are doing and wait…」+ 可选的 memory correction hint |
| 点了「No」并输入反馈 | `REJECT_MESSAGE_WITH_REASON_PREFIX` + feedback | 同上，末尾「…the user said:\n<反馈>」 |
| 子 agent 被拒 | `SUBAGENT_REJECT_MESSAGE` / `_WITH_REASON_PREFIX` | 换成「Permission for this tool use was denied…Try a different approach or report the limitation」，因为子 agent 没有「等用户」的语义 |
| headless 无弹窗兜底 | `AUTO_REJECT_MESSAGE(toolName)` | 「Permission to use X has been denied.」+ `DENIAL_WORKAROUND_GUIDANCE` |
| `dontAsk` 模式 | `DONT_ASK_REJECT_MESSAGE(toolName)` | 同上 + 「…because Claude Code is running in don't ask mode」 |
| auto 分类器拦截 | `buildYoloRejectionMessage(reason)` | 以 `Permission for this action has been denied. Reason: ` 开头（`isClassifierDenial` 靠这个前缀识别并做简短渲染），附「去做别的任务」与「建议加 `Bash(prompt: ...)` 规则」 |
| 分类器不可用（fail-closed） | `buildClassifierUnavailableMessage(toolName, model)` | 说明模型暂时不可用、稍后重试 |
| 分类器 transcript 超长 | 直接 `...result` | 保留原 ask，`decisionReason.type='other'` |

注意 `cancelAndAbort` 的一个隐藏副作用：`isAbort` 为真、或「无反馈且无图片且非子 agent」时，会**直接 `abortController.abort()` 中断整个会话**，而不只是拒绝这一次工具调用。所以「点 No 且没写反馈」在主 agent 上是终止性动作。

**关键锚点**：[`REJECT_MESSAGE @ src/utils/messages.ts:212`](../../../claude-code-main/src/utils/messages.ts#L212)、[`AUTO_REJECT_MESSAGE @ src/utils/messages.ts:234`](../../../claude-code-main/src/utils/messages.ts#L234)、[`DONT_ASK_REJECT_MESSAGE @ src/utils/messages.ts:237`](../../../claude-code-main/src/utils/messages.ts#L237)、[`buildYoloRejectionMessage @ src/utils/messages.ts:267`](../../../claude-code-main/src/utils/messages.ts#L267)、[`cancelAndAbort @ src/hooks/toolPermission/PermissionContext.ts:154`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L154)、[`permissionDecision.behavior !== 'allow' @ src/services/tools/toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995)。

**为什么这么设计**：拒绝信息必须是 `is_error` 的 `tool_result`，因为模型对 `tool_result` 的 is_error 有专门的处理倾向（会尝试别的路径而不是重试同一动作）；把「别绕过去」的 `DENIAL_WORKAROUND_GUIDANCE` 直接拼进 message，是把策略约束写进模型的输入而不是靠提示词外挂。子 agent 用不同的文案是因为它不能「等用户」，只能「换个办法或报告限制」。

**常见误解**：
- 误解：被拒绝时抛异常给上层。实际是返回一条正常的 `user` 消息（带 `is_error` tool_result），主循环继续下一轮。
- 误解：点 No 一定只是拒绝本次。无反馈时会 abort 整个 abortController。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `Tool` | [`src/Tool.ts:362`](../../../claude-code-main/src/Tool.ts#L362) | 工具类型定义，`checkPermissions` 是可选契约成员 |
| 2 | `call` | [`src/Tool.ts:379`](../../../claude-code-main/src/Tool.ts#L379) | 工具执行入口；allow 之后才被调用 |
| 3 | `checkPermissions` | [`src/Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500) | 工具级权限契约（entry_anchor）；注释说明「只被 validateInput 通过后调用」 |
| 4 | `buildTool` | [`src/Tool.ts:783`](../../../claude-code-main/src/Tool.ts#L783) | `{...TOOL_DEFAULTS, ...def}` 注入默认实现 |
| 5 | `ToolPermissionContext` | [`src/Tool.ts:123`](../../../claude-code-main/src/Tool.ts#L123) | 运行时形状（`DeepImmutable`），比 types 版多 `isAutoModeAvailable` |
| 6 | `getEmptyToolPermissionContext` | [`src/Tool.ts:140`](../../../claude-code-main/src/Tool.ts#L140) | 初始空上下文：mode default、规则桶全空 |
| 7 | `CanUseToolFn` | [`src/hooks/useCanUseTool.tsx:27`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L27) | 六参签名，第 6 参 `forceDecision` 可跳过判定 |
| 8 | `useCanUseTool` | [`src/hooks/useCanUseTool.tsx:203`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L203) | `export default`（exit_anchor）；调用处按名引用，`grep "export function useCanUseTool"` 搜不到 |
| 9 | `case "ask"` | [`src/hooks/useCanUseTool.tsx:93`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L93) | 三段顺序回退的总入口 |
| 10 | `hasPermissionsToUseTool` | [`src/utils/permissions/permissions.ts:473`](../../../claude-code-main/src/utils/permissions/permissions.ts#L473) | 对外唯一判定函数；含 dontAsk/auto/headless 三个后处理 |
| 11 | `hasPermissionsToUseToolInner` | [`src/utils/permissions/permissions.ts:1158`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1158) | 1a→3 的十一步阶梯实现 |
| 12 | `checkRuleBasedPermissions` | [`src/utils/permissions/permissions.ts:1071`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1071) | 只跑规则子集（1a→1g），供 hook allow 后复检 |
| 13 | `PERMISSION_RULE_SOURCES` | [`src/utils/permissions/permissions.ts:109`](../../../claude-code-main/src/utils/permissions/permissions.ts#L109) | 八个规则来源的固定拍平顺序 |
| 14 | `getAllowRules` | [`src/utils/permissions/permissions.ts:122`](../../../claude-code-main/src/utils/permissions/permissions.ts#L122) | allow 桶拍平为 `PermissionRule[]` |
| 15 | `getDenyRules` | [`src/utils/permissions/permissions.ts:213`](../../../claude-code-main/src/utils/permissions/permissions.ts#L213) | deny 桶拍平；阶梯第一步就用它 |
| 16 | `getAskRules` | [`src/utils/permissions/permissions.ts:223`](../../../claude-code-main/src/utils/permissions/permissions.ts#L223) | ask 桶拍平 |
| 17 | `toolMatchesRule` | [`src/utils/permissions/permissions.ts:238`](../../../claude-code-main/src/utils/permissions/permissions.ts#L238) | 只匹配 `ruleContent === undefined` 的整工具规则，含 `mcp__server__*` 通配 |
| 18 | `toolAlwaysAllowedRule` | [`src/utils/permissions/permissions.ts:275`](../../../claude-code-main/src/utils/permissions/permissions.ts#L275) | 2b：整工具 allow 规则 |
| 19 | `getDenyRuleForTool` | [`src/utils/permissions/permissions.ts:287`](../../../claude-code-main/src/utils/permissions/permissions.ts#L287) | 1a：整工具 deny 规则 |
| 20 | `getAskRuleForTool` | [`src/utils/permissions/permissions.ts:297`](../../../claude-code-main/src/utils/permissions/permissions.ts#L297) | 1b：整工具 ask 规则 |
| 21 | `getRuleByContentsForToolName` | [`src/utils/permissions/permissions.ts:362`](../../../claude-code-main/src/utils/permissions/permissions.ts#L362) | 按 `ruleContent` 建 Map，供工具做内容级匹配 |
| 22 | `persistDenialState` | [`src/utils/permissions/permissions.ts:963`](../../../claude-code-main/src/utils/permissions/permissions.ts#L963) | 有 `localDenialTracking` 就原地改，否则写 appState |
| 23 | `handleDenialLimitExceeded` | [`src/utils/permissions/permissions.ts:984`](../../../claude-code-main/src/utils/permissions/permissions.ts#L984) | 拒绝超限：headless 抛 AbortError，交互改回 ask |
| 24 | `classifyYoloAction` | [`src/utils/permissions/yoloClassifier.ts:1012`](../../../claude-code-main/src/utils/permissions/yoloClassifier.ts#L1012) | auto mode 分类器主入口（被 await） |
| 25 | `isAutoModeAllowlistedTool` | [`src/utils/permissions/classifierDecision.ts:96`](../../../claude-code-main/src/utils/permissions/classifierDecision.ts#L96) | 安全工具白名单，命中即跳过分类器 |
| 26 | `isAutoModeActive` | [`src/utils/permissions/autoModeState.ts:15`](../../../claude-code-main/src/utils/permissions/autoModeState.ts#L15) | 进程级 auto 开关，plan 下靠它决定是否走分类器 |
| 27 | `DENIAL_LIMITS` | [`src/utils/permissions/denialTracking.ts:12`](../../../claude-code-main/src/utils/permissions/denialTracking.ts#L12) | `maxConsecutive: 3` / `maxTotal: 20` |
| 28 | `shouldFallbackToPrompting` | [`src/utils/permissions/denialTracking.ts:40`](../../../claude-code-main/src/utils/permissions/denialTracking.ts#L40) | 任一上限命中即为真 |
| 29 | `permissionRuleValueFromString` | [`src/utils/permissions/permissionRuleParser.ts:93`](../../../claude-code-main/src/utils/permissions/permissionRuleParser.ts#L93) | 规则串 → `{toolName, ruleContent}`，含括号转义与 legacy 名归一 |
| 30 | `permissionRuleValueToString` | [`src/utils/permissions/permissionRuleParser.ts:144`](../../../claude-code-main/src/utils/permissions/permissionRuleParser.ts#L144) | 反向序列化，落盘前归一化用 |
| 31 | `escapeRuleContent` | [`src/utils/permissions/permissionRuleParser.ts:55`](../../../claude-code-main/src/utils/permissions/permissionRuleParser.ts#L55) | 转义顺序敏感：先反斜杠再括号 |
| 32 | `parsePermissionRule` | [`src/utils/permissions/shellRuleMatching.ts:159`](../../../claude-code-main/src/utils/permissions/shellRuleMatching.ts#L159) | Bash 内容级规则归为 prefix/wildcard/exact |
| 33 | `applyPermissionUpdate` | [`src/utils/permissions/PermissionUpdate.ts:55`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L55) | 单个 update 应用到内存 context（六种 type 分支） |
| 34 | `applyPermissionUpdates` | [`src/utils/permissions/PermissionUpdate.ts:196`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L196) | 顺序折叠多个 update |
| 35 | `supportsPersistence` | [`src/utils/permissions/PermissionUpdate.ts:208`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L208) | 只有 local/user/projectSettings 可落盘 |
| 36 | `persistPermissionUpdate` | [`src/utils/permissions/PermissionUpdate.ts:222`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L222) | 落盘实现，首行即 `!supportsPersistence` 早退 |
| 37 | `persistPermissionUpdates` | [`src/utils/permissions/PermissionUpdate.ts:349`](../../../claude-code-main/src/utils/permissions/PermissionUpdate.ts#L349) | 批量落盘 |
| 38 | `createPermissionContext` | [`src/hooks/toolPermission/PermissionContext.ts:96`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L96) | 冻结的上下文对象，承载 log/persist/build/resolve |
| 39 | `persistPermissions` | [`src/hooks/toolPermission/PermissionContext.ts:139`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L139) | 先落盘再改内存，返回「是否有可持久化项」 |
| 40 | `cancelAndAbort` | [`src/hooks/toolPermission/PermissionContext.ts:154`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L154) | 生成拒绝决议；主 agent 无反馈时会 abort 整个会话 |
| 41 | `buildAllow` | [`src/hooks/toolPermission/PermissionContext.ts:264`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L264) | 归一化 allow 决议（`userModified` 由此计算） |
| 42 | `handleUserAllow` | [`src/hooks/toolPermission/PermissionContext.ts:291`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L291) | 用户允许的完整收口：持久化 + 日志 + 决议 |
| 43 | `runHooks` | [`src/hooks/toolPermission/PermissionContext.ts:216`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L216) | 消费 `executePermissionRequestHooks` 的决策 |
| 44 | `tryClassifier` | [`src/hooks/toolPermission/PermissionContext.ts:176`](../../../claude-code-main/src/hooks/toolPermission/PermissionContext.ts#L176) | 仅 Bash 且带 `pendingClassifierCheck` 时生效 |
| 45 | `handleCoordinatorPermission` | [`src/hooks/toolPermission/handlers/coordinatorHandler.ts:64`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L64) | 第 1 段：hooks → classifier，失败降级 null |
| 46 | `handleSwarmWorkerPermission` | [`src/hooks/toolPermission/handlers/swarmWorkerHandler.ts:158`](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L158) | 第 2 段：classifier → mailbox 转发给 leader |
| 47 | `handleInteractivePermission` | [`src/hooks/toolPermission/handlers/interactiveHandler.ts:535`](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L535) | 第 3 段：四个 racer 竞争，不返回 Promise |
| 48 | `logPermissionDecision` | [`src/hooks/toolPermission/permissionLogging.ts:181`](../../../claude-code-main/src/hooks/toolPermission/permissionLogging.ts#L181) | 唯一的决策日志出口，顺便写 `toolDecisions` Map |
| 49 | `EXTERNAL_PERMISSION_MODES` | [`src/types/permissions.ts:16`](../../../claude-code-main/src/types/permissions.ts#L16) | 五个对外模式：acceptEdits/bypassPermissions/default/dontAsk/plan |
| 50 | `INTERNAL_PERMISSION_MODES` | [`src/types/permissions.ts:33`](../../../claude-code-main/src/types/permissions.ts#L33) | 外部五个 + 条件性 `auto`（受 `TRANSCRIPT_CLASSIFIER`） |
| 51 | `PermissionBehavior` | [`src/types/permissions.ts:44`](../../../claude-code-main/src/types/permissions.ts#L44) | `'allow'` / `'deny'` / `'ask'` 三元 |
| 52 | `PermissionRuleSource` | [`src/types/permissions.ts:54`](../../../claude-code-main/src/types/permissions.ts#L54) | 五个 settings 源 + cliArg/command/session |
| 53 | `PermissionRule` | [`src/types/permissions.ts:75`](../../../claude-code-main/src/types/permissions.ts#L75) | `{source, ruleBehavior, ruleValue}` |
| 54 | `PermissionAllowDecision` | [`src/types/permissions.ts:174`](../../../claude-code-main/src/types/permissions.ts#L174) | allow 分支字段全集 |
| 55 | `PermissionAskDecision` | [`src/types/permissions.ts:199`](../../../claude-code-main/src/types/permissions.ts#L199) | ask 分支字段全集（含 `pendingClassifierCheck`、`suggestions`） |
| 56 | `PermissionDenyDecision` | [`src/types/permissions.ts:231`](../../../claude-code-main/src/types/permissions.ts#L231) | deny 分支：`message` 与 `decisionReason` 皆必填 |
| 57 | `PermissionDecisionReason` | [`src/types/permissions.ts:271`](../../../claude-code-main/src/types/permissions.ts#L271) | 十种 reason 的判别联合 |
| 58 | `ToolPermissionRulesBySource` | [`src/types/permissions.ts:419`](../../../claude-code-main/src/types/permissions.ts#L419) | `{[source]?: string[]}`，即「决定被记在哪」的实际结构 |
| 59 | `ToolPermissionContext` | [`src/types/permissions.ts:427`](../../../claude-code-main/src/types/permissions.ts#L427) | 只读投影版本 |
| 60 | `permissionUpdateSchema` | [`src/utils/permissions/PermissionUpdateSchema.ts:42`](../../../claude-code-main/src/utils/permissions/PermissionUpdateSchema.ts#L42) | 六种 update 的 zod 判别联合，`destination` 枚举不含 policy/flag/command |
| 61 | `matchingRuleForInput` | [`src/utils/permissions/filesystem.ts:955`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L955) | glob 匹配：按 root 算相对路径，用 `ignore` 库判定 |
| 62 | `checkWritePermissionForTool` | [`src/utils/permissions/filesystem.ts:1205`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1205) | 文件工具的主检查：deny → ask → acceptEdits 快路 → allow → 默认 ask |
| 63 | `checkPathSafetyForAutoEdit` | [`src/utils/permissions/filesystem.ts:620`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L620) | 产出 `safetyCheck` 决议，带 `classifierApprovable` 标记 |
| 64 | `transitionPermissionMode` | [`src/utils/permissions/permissionSetup.ts:597`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L597) | 模式切换的唯一副作用集中地 |
| 65 | `stripDangerousPermissionsForAutoMode` | [`src/utils/permissions/permissionSetup.ts:510`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L510) | 进 auto 前剥掉会绕过分类器的 allow 规则 |
| 66 | `restoreDangerousPermissions` | [`src/utils/permissions/permissionSetup.ts:561`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L561) | 离开 auto 时从 `strippedDangerousRules` 恢复 |
| 67 | `prepareContextForPlanMode` | [`src/utils/permissions/permissionSetup.ts:1462`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1462) | 进 plan 时暂存 `prePlanMode`，决定 auto 是否延续 |
| 68 | `isAutoModeGateEnabled` | [`src/utils/permissions/permissionSetup.ts:1283`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1283) | 熔断 + settings + 模型支持三者取与 |
| 69 | `createDisabledBypassPermissionsContext` | [`src/utils/permissions/permissionSetup.ts:1389`](../../../claude-code-main/src/utils/permissions/permissionSetup.ts#L1389) | 关掉 bypass 时把模式降回 default 并置不可用 |
| 70 | `checkAndDisableBypassPermissionsIfNeeded` | [`src/utils/permissions/bypassPermissionsKillswitch.ts:19`](../../../claude-code-main/src/utils/permissions/bypassPermissionsKillswitch.ts#L19) | mount 时只跑一次的 gate 检查 |
| 71 | `shouldAllowManagedPermissionRulesOnly` | [`src/utils/permissions/permissionsLoader.ts:31`](../../../claude-code-main/src/utils/permissions/permissionsLoader.ts#L31) | 企业开关：为真时隐藏所有「总是允许」选项且禁止写规则 |
| 72 | `loadAllPermissionRulesFromDisk` | [`src/utils/permissions/permissionsLoader.ts:120`](../../../claude-code-main/src/utils/permissions/permissionsLoader.ts#L120) | 启动时装载；managed-only 时只读 policySettings |
| 73 | `detectUnreachableRules` | [`src/utils/permissions/shadowedRuleDetection.ts:193`](../../../claude-code-main/src/utils/permissions/shadowedRuleDetection.ts#L193) | 检测被整工具 deny/ask 规则遮蔽的内容级 allow 规则 |
| 74 | `REJECT_MESSAGE` | [`src/utils/messages.ts:212`](../../../claude-code-main/src/utils/messages.ts#L212) | 主 agent 拒绝文案常量 |
| 75 | `buildYoloRejectionMessage` | [`src/utils/messages.ts:267`](../../../claude-code-main/src/utils/messages.ts#L267) | 分类器拦截文案，前缀被 `isClassifierDenial` 识别 |
| 76 | `resolveHookPermissionDecision` | [`src/services/tools/toolHooks.ts:332`](../../../claude-code-main/src/services/tools/toolHooks.ts#L332) | PreToolUse hook 结果与权限判定的合流点 |
| 77 | `checkPermissionMode` | [`src/tools/BashTool/modeValidation.ts:72`](../../../claude-code-main/src/tools/BashTool/modeValidation.ts#L72) | Bash 内部读 mode：acceptEdits 放行文件系统命令，bypass/dontAsk 交回主流程 |
| 78 | `getNextPermissionMode` | [`src/utils/permissions/getNextPermissionMode.ts:34`](../../../claude-code-main/src/utils/permissions/getNextPermissionMode.ts#L34) | Shift+Tab 循环顺序；`dontAsk` 不在循环里 |
| 79 | `permissionPromptToolResultToPermissionDecision` | [`src/utils/permissions/PermissionPromptToolResultSchema.ts:84`](../../../claude-code-main/src/utils/permissions/PermissionPromptToolResultSchema.ts#L84) | SDK/远端 permission prompt tool 的返回值归一化 |

## 5. 数据结构与消息形态

#### 5.1 `PermissionDecision`（[`src/types/permissions.ts:174`](../../../claude-code-main/src/types/permissions.ts#L174) 起）

三分支判别联合，`behavior` 是判别键。`PermissionResult` 在此基础上多一个 `passthrough` 分支。

**`PermissionAllowDecision`**（`:174`）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `behavior` | `'allow'` | 是 | 判别键 |
| `updatedInput` | `Input` | 否 | 替换工具入参（用户编辑、hook 改写、`backfillObservableInput` 产物） |
| `userModified` | `boolean` | 否 | 由 `tool.inputsEquivalent?.(原入参, 新入参)` 取反得出；无该方法的工具恒 false |
| `decisionReason` | `PermissionDecisionReason` | 否 | 为什么允许（rule / mode / classifier / hook / sandboxOverride …） |
| `toolUseID` | `string` | 否 | 关联的 tool_use id |
| `acceptFeedback` | `string` | 否 | 用户点「Yes」时顺带输入的下一轮指令（trim 后非空才带） |
| `contentBlocks` | `ContentBlockParam[]` | 否 | 允许时附带的内容块 |

**`PermissionAskDecision`**（`:199`）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `behavior` | `'ask'` | 是 | 判别键 |
| `message` | `string` | 是 | 弹窗与拒绝 tool_result 的文案来源，由 `createPermissionRequestMessage` 生成 |
| `updatedInput` | `Input` | 否 | 预置入参 |
| `decisionReason` | `PermissionDecisionReason` | 否 | 触发问询的原因 |
| `suggestions` | `PermissionUpdate[]` | 否 | 「总是允许」要应用的更新候选；由工具算好 |
| `blockedPath` | `string` | 否 | 被拦的路径，供 UI 高亮 |
| `metadata` | `PermissionMetadata` | 否 | 目前只有 `{command: PermissionCommandMetadata}` 一种 |
| `isBashSecurityCheckForMisparsing` | `boolean` | 否 | 标记「因可能误解析而提前拦截」，需在 `splitCommand` 之前就挡住 |
| `pendingClassifierCheck` | `PendingClassifierCheck` | 否 | `{command, cwd, descriptions}`；据此异步跑允许分类器 |
| `contentBlocks` | `ContentBlockParam[]` | 否 | 用户粘贴图片作为反馈时携带 |

**`PermissionDenyDecision`**（`:231`）

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `behavior` | `'deny'` | 是 | 判别键 |
| `message` | `string` | 是 | 写进 `tool_result.content` 的拒绝文案 |
| `decisionReason` | `PermissionDecisionReason` | **是**（唯一强制 reason 的分支） | deny 必须能说明理由 |
| `toolUseID` | `string` | 否 | 关联 id |

**`PermissionDecisionReason` 十种取值**（`:271`）：`rule`（带完整 `PermissionRule`）、`mode`（带 `PermissionMode`）、`subcommandResults`（`Map<命令, PermissionResult>`，Bash 复合命令专用）、`permissionPromptTool`（带工具名与原始 `toolResult`）、`hook`（带 `hookName`/`hookSource`/`reason`）、`asyncAgent`（headless 无法弹窗）、`sandboxOverride`（`excludedCommand` 或 `dangerouslyDisableSandbox`）、`classifier`（带 `classifier` 名与 `reason`）、`workingDir`（路径在允许工作目录之外）、`safetyCheck`（带 `classifierApprovable`——决定 auto 模式能否把它交给分类器）、`other`。

#### 5.2 `PermissionRule`（[`src/types/permissions.ts:75`](../../../claude-code-main/src/types/permissions.ts#L75)）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `source` | `PermissionRuleSource` | 八个来源之一：`userSettings` / `projectSettings` / `localSettings` / `flagSettings` / `policySettings` / `cliArg` / `command` / `session` |
| `ruleBehavior` | `PermissionBehavior` | `'allow'` / `'deny'` / `'ask'`，决定它落在哪个桶 |
| `ruleValue` | `PermissionRuleValue` | `{ toolName: string; ruleContent?: string }` |

`ruleContent === undefined` 是**整工具规则**的唯一判据（`toolMatchesRule` 第一行就 `if (rule.ruleValue.ruleContent !== undefined) return false`）。`ruleContent` 的语义由工具解释：文件类当 glob，Bash 当 prefix/wildcard/exact，`prompt:` 开头的当分类器描述。序列化形式即 `ToolName` 或 `ToolName(escapedContent)`。

`PermissionUpdate` 的六种 `type`（[`PermissionUpdateSchema.ts:42`](../../../claude-code-main/src/utils/permissions/PermissionUpdateSchema.ts#L42)）：`addRules` / `replaceRules` / `removeRules` / `setMode` / `addDirectories` / `removeDirectories`，每种都带 `destination`（`userSettings`/`projectSettings`/`localSettings`/`session`/`cliArg`）。

#### 5.3 `ToolPermissionContext`（[`src/Tool.ts:123`](../../../claude-code-main/src/Tool.ts#L123) 运行时 / [`src/types/permissions.ts:427`](../../../claude-code-main/src/types/permissions.ts#L427) 只读投影）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `mode` | `PermissionMode` | 当前模式；**每次判定前都会重新 `getAppState()` 读它**，注释明确写「IMPORTANT: Call getAppState() to get the latest value」 |
| `additionalWorkingDirectories` | `Map<string, AdditionalWorkingDirectory>` | 额外工作目录；`{path, source}`，`source` 复用 `PermissionRuleSource` |
| `alwaysAllowRules` | `ToolPermissionRulesBySource` | allow 规则的**分桶字符串数组**——「总是允许」的最终落点 |
| `alwaysDenyRules` | `ToolPermissionRulesBySource` | deny 规则分桶 |
| `alwaysAskRules` | `ToolPermissionRulesBySource` | ask 规则分桶 |
| `isBypassPermissionsModeAvailable` | `boolean` | 由 CLI 选项 + 两个 gate 计算；plan 模式据此继承 bypass |
| `isAutoModeAvailable` | `boolean`（仅运行时版有） | 启动时由 `verifyAutoModeGateAccess` 写入，type-only 投影里没有 |
| `strippedDangerousRules` | `ToolPermissionRulesBySource` | 进 auto 时剥掉、离开时恢复的规则暂存区，同时充当「plan 下 auto 是否激活」的判据 |
| `shouldAvoidPermissionPrompts` | `boolean` | 后台/headless agent 置真；`ask` 后处理会据此自动拒绝 |
| `awaitAutomatedChecksBeforeDialog` | `boolean` | coordinator 场景置真；是「三段回退第 1 段」的开关 |
| `prePlanMode` | `PermissionMode` | 进 plan 前的模式，`ExitPlanMode` 据此恢复 |

`getEmptyToolPermissionContext` 给出初始值：`mode: 'default'`、`additionalWorkingDirectories: new Map()`、三个规则桶皆为 `{}`。

#### 5.4 消息形态

**弹窗队列条目 `ToolUseConfirm`**（[`src/components/permissions/PermissionRequest.tsx:103`](../../../claude-code-main/src/components/permissions/PermissionRequest.tsx#L103)）：`assistantMessage`、`tool`、`description`、`input`、`toolUseContext`、`toolUseID`、`permissionResult`（即 ask 决议）、`permissionPromptStartTimeMs`、`classifierCheckInProgress?`、`classifierAutoApproved?`、`classifierMatchedRule?`、`workerBadge?`，以及五个回调 `onUserInteraction` / `onAbort` / `onDismissCheckmark?` / `onAllow(updatedInput, permissionUpdates, feedback?, contentBlocks?)` / `onReject(feedback?, contentBlocks?)` / `recheckPermission`。

**「总是允许」的载荷**：不是布尔，而是一个 `PermissionUpdate[]`。常见形态：
```ts
{ type: 'addRules', rules: [{ toolName: 'Bash', ruleContent: 'npm run test' }],
  behavior: 'allow', destination: 'localSettings' }
```

**被拒绝产生的 tool_result**（[`toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995) 起）：`createUserMessage({ content: [tool_result(is_error:true, content: message), ...图片块], imagePasteIds?, toolUseResult: 'Error: ' + message, sourceToolAssistantUUID })`。

## 6. 与其他流程的衔接

- **FLOW-03（Agent 主循环）**：`runToolUse` 在调工具前调 `resolveHookPermissionDecision`（[`toolExecution.ts:921`](../../../claude-code-main/src/services/tools/toolExecution.ts#L921)），后者把 PreToolUse hook 的结果与 `canUseTool` 合流。`canUseTool` 的实例来自上层的 `wrappedCanUseTool`（[`QueryEngine.ts:252`](../../../claude-code-main/src/QueryEngine.ts#L252)）或 REPL 的 `useCanUseTool(...)`（[`REPL.tsx:2382`](../../../claude-code-main/src/screens/REPL.tsx#L2382)）或 headless 的 `getCanUseToolFn` / `createCanUseToolWithPermissionPrompt`（[`print.ts:4152`](../../../claude-code-main/src/cli/print.ts#L4152)）。hook 返回 `allow` 时**不直接放行**：若工具 `requiresUserInteraction` 或 `requireCanUseTool` 为真则仍走 `canUseTool`；否则先跑 `checkRuleBasedPermissions` 复检，deny 规则可推翻 hook，ask 规则要求弹窗。

- **FLOW-05（Bash）**：`Inner` 的 1c 是唯一把控制权交给工具的节点，Bash 由此进入 `bashToolHasPermission`（[`bashPermissions.ts:1663`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1663)）。它返回 `passthrough`/`ask` 时把 `suggestions`（`localSettings` 的 `addRules`）与 `pendingClassifierCheck`（`buildPendingClassifierCheck`，[`bashPermissions.ts:1459`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L1459)）带回来，后者正是 `useCanUseTool` 异步分类器与 coordinator/swarm handler 的输入。反方向，权限层把 `PermissionDecision` 交回，Bash 不参与收口。

- **FLOW-06（文件工具）**：`FileEditTool.checkPermissions`（`:125`）只是 `checkWritePermissionForTool`（[`filesystem.ts:1205`](../../../claude-code-main/src/utils/permissions/filesystem.ts#L1205)）的薄封装。文件类的 deny/ask/allow 规则匹配、`acceptEdits` 快路、`safetyCheck` 全在那一个函数里，权限层只负责把它的返回值接进阶梯。

- **FLOW-07（工具编排 / 子 Agent）**：`buildAllow` 产出的决议被 [`toolExecution.ts:995`](../../../claude-code-main/src/services/tools/toolExecution.ts#L995) 消费成「继续执行」或「is_error tool_result」。子 Agent 方向：`runAgent` 会给子上下文加 `shouldAvoidPermissionPrompts`（headless）或 `awaitAutomatedChecksBeforeDialog`（后台可弹窗），从而改变三段回退的走向；swarm worker 场景则通过 `handleSwarmWorkerPermission` → `registerPermissionCallback`（[`useSwarmPermissionPoller.ts:82`](../../../claude-code-main/src/hooks/useSwarmPermissionPoller.ts#L82)）把决议权交给 leader，本地只等 mailbox 回包。

- **本流程自身不涉及**：Bash 命令语义（FLOW-05）、文件读写（FLOW-06）、子 Agent 编排细节（FLOW-07）、弹窗 Ink 渲染（FLOW-09）、策略限额服务网络拉取。

## 7. open_questions

1. **演化史不可得**：本树不是 git 仓库，`git log` / `git blame` 全部不可用。因此「为什么 deny 检查排在 bypass 之前」「`awaitAutomatedChecksBeforeDialog` 与 `shouldAvoidPermissionPrompts` 谁先引入」「`strippedDangerousRules` 的双重职责（规则暂存 + auto 激活判据）是否是有意设计」都无法回答。
2. **`src/types/message.ts` 缺失**：被 182 个文件 `import type` 却不存在。本流程只用到 `AssistantMessage` 的 `message.id` 与 `uuid`，属类型推断（`inferred`），其完整字段未验证。同类缺失见 `_missing-modules.md`。
3. **`bashClassifier.ts` 是 stub**：`isClassifierPermissionsEnabled()` 恒 `false`、`classifyBashCommand` 恒返回 `matches: false`、`extractPromptDescription` 恒返回 `null`。因此 `Bash(prompt: ...)` 规则在本树上是一条**不可达路径**。真实实现是否存在于别的构建、其提示词与判定阈值如何，本树无法判断。
4. **`yoloClassifier.ts` 的双阶段不确定**：文件同时存在「单阶段 tool_use」与「两阶段 XML（fast → thinking）」的字段（`stage`、`stage1Usage`、`stage2Usage` 等），无法从静态代码确定生产环境实际走哪一套、什么条件触发 stage 2。
5. **`policySettings` 的写入链路不明**：`services/policyLimits/index.ts` 只暴露 `isPolicyAllowed` 等通用策略位，在 `utils/permissions/` 与 `hooks/toolPermission/` 里 grep 不到任何引用。企业托管规则究竟由哪条链路注入、与 policyLimits 是否共享同一份远端数据，本树无法确认。
6. **`permissionExplainer.ts` 的作用边界未验证**：`generatePermissionExplanation` 同时在 [`permissionExplainer.ts:147`](../../../claude-code-main/src/utils/permissions/permissionExplainer.ts#L147) 与 `permissionPromptToolResultToPermissionDecision` 附近被引用，无法判断它只是生成展示文案，还是会改写 `decisionReason` 从而影响判定。
7. **`config` 作为 `PermissionApprovalSource`**：[`useCanUseTool.tsx:46-49`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L46-L49) 与 `:76` 把 `source: 'config'` 传给日志，但 `PermissionApprovalSource` 类型里并没有这一项（它是 `PermissionDecisionArgs` 的联合分支）。这是否是有意区分「规则自动放行」与「用户放行」，本树只能读到类型定义，读不到设计说明。
8. **`dontAsk` 与 `bypassPermissions` 在 Bash 中的分工**：`BashTool/modeValidation.ts` 对两者都返回 passthrough 交给主流程，但 `dontAsk` 在主流程里是「ask→deny」、bypass 是「→allow」。若 Bash 某子命令在 `dontAsk` 下先被 1b 的 ask 规则命中，结果会是 ask 而非 deny——这条组合路径无测试可验证（本树无测试文件）。
9. **`isAgentSwarmsEnabled` 的开关面**：除 `USER_TYPE === 'ant'` 与环境变量/`--agent-teams` 外，是否还有远端 gate 参与，本树只读到前两者。
