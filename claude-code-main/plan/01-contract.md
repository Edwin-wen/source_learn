---
doc_id: CONTRACT
title: Claude Code 源码探索流程契约
owner: lead
status: revised                   # frozen | revised（rev2 见末尾修订记录）
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
frozen_at: 2026-12-07
revision: 7
---

# 流程梳理契约（01-contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订必须在本文件末尾追加「修订记录」并在
> `03-run-log.md` 留痕。

---

## 零、全树共性事实（所有子 Agent 视为已知，不必重复验证）

| 事实 | 值 | 影响 |
| --- | --- | --- |
| 源码根 | `/home/edwin/SourceCode/claude-code-main` | 所有路径相对它写，形如 `src/...` |
| 内容 | 只有 `README.md` + `src/`；**无** `package.json`/`tsconfig.json`/`node_modules`/`dist` | 依赖版本、构建配置、运行产物 **unverifiable** |
| 版本控制 | **不是 git 仓库** | 演化史、提交意图、blame **不可得**，只能进 `open_questions` |
| 规模 | 1902 文件 / 512,685 行 / 全 `.ts`+`.tsx` | 大文件必须 `grep` 定位后按 offset 读 |
| 测试 | **0 个测试文件** | 无法用测试当行为证据，只能读实现 |
| 运行时 | Bun（`bun:bundle` 编译期 flag） | `feature('XXX')` 需显式标注 |
| 模块规范 | ESM；**TS 源码 import 带 `.js` 后缀**是正常的 | 不要因为 `.js` 不存在就报「文件缺失」 |
| 路径别名 | `src/...` 绝对导入与 `./`、`../` 相对导入混用 | 解析时需自行拼回 `<repo>/src/...` |
| 动态加载 | `await import()` 302 处、`require('./x.js')` 100 处 | 必须标注「延迟加载」 |
| 泄露来源 | 2026-03-31 npm 包 source map | 本树**没有**打包后的分块结构，只有源码 |
| **树不完整** | **188 个被引用的模块文件不存在**（33 纯类型、**155 含值引用**）。最大的是 `src/types/message.ts`（182 个引用文件，全部 `import type`）。**统计口径经两次修订**：v1 仅 `import...from`=75，v2 +`require()`=159，v3 +动态 `import()`=**188** | 大量功能**实现不可得**；**任何依赖缺失模块的结论必须标 `unverifiable` 或 `inferred`**，值引用缺失一律禁止推测行为 |

---

## 一、12 条流程的边界（scope_in / scope_out）

### FLOW-01 进程启动与初始化（`flow-boot` → `01-bootstrap.md`）

- **scope_in**：**`entrypoints/cli.tsx` 的 `void main()`（:302）**是第一跳 —— 它做参数快速路由
  （`--version` / `--dump-system-prompt` / `--claude-in-chrome-mcp` / `--daemon-worker` /
  `remote-control` 桥接 / `daemon` / `bg` 会话 / 模板 / `environment-runner` 等），命中即 return；
  未命中才 `await import('../main.js')`（:295）进第二跳。
  第二跳：`main.tsx` 顶部副作用（`profileCheckpoint` → `startMdmRawRead` → `startKeychainPrefetch`）
  → `main()`（585）→ `runMigrations`（326）→ `initializeEntrypoint`（517）→ `run()`（884）Command 组装
  → Commander `preAction` 汇合 MDM/keychain（914）→ `entrypoints/init.ts:init`（57）
  → 默认 action 内分支判定（init-only / 无头 print / continue / resume / direct-connect / ssh / assistant / 默认 REPL）
  → `setup()`（[`src/setup.ts:56`](../../../claude-code-main/src/setup.ts#L56)）→ `startDeferredPrefetches`（388）→ `createRoot` → `launchRepl`（[`replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)）→ Ink 首帧。
- **scope_out**：配置项语义（FLOW-02）、REPL 内部渲染（FLOW-09）、桥接协议（FLOW-11）。
- **entry_anchor**：[`main @ src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)（`void main()`）
- **exit_anchor**：[`launchRepl @ src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12)
- **主战场**：`src/entrypoints/`（尤其 `cli.tsx`）、`src/main.tsx`、`src/bootstrap/`、`src/utils/startupProfiler.ts`、`src/setup.ts`

### FLOW-02 配置、认证与模型选择（`flow-config` → `02-config-auth.md`）

- **scope_in**：`utils/settings/settings.ts` 多来源配置（`getSettingsForSource`，309）→ 优先级与合并
  → `utils/config.ts:getGlobalConfig`（1044）与写回、迁移（`migrations/`）
  → `utils/managedEnv.ts` 环境变量注入 → `utils/auth.ts`（`getAnthropicApiKey` 214、`getAuthTokenSource` 153）
  → `utils/secureStorage/`（keychain 预取、明文回退）→ OAuth（`services/oauth/`）
  → 模型解析（`utils/model/`）与能力判定（`modelCapabilities.ts`）。
- **scope_out**：API 请求本身（FLOW-12）、权限规则（FLOW-04）、UI 上的设置界面（FLOW-09）。
- **entry_anchor**：[`getSettingsForSource @ src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309)
- **exit_anchor**：[`getAnthropicApiKey @ src/utils/auth.ts:214`](../../../claude-code-main/src/utils/auth.ts#L214)
- **主战场**：`src/utils/settings/`、`src/utils/config.ts`、`src/utils/auth.ts`、`src/utils/secureStorage/`、`src/utils/model/`、`src/services/oauth/`

### FLOW-03 Agent 主循环与会话持久化（`flow-loop` → `03-agent-loop.md`）

- **scope_in**：`query()`（[`query.ts:219`](../../../claude-code-main/src/query.ts#L219)，`while (true)` 在 307）→ 模型调用（`queryModelWithStreaming`，[`services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)）
  → tool_use 收集 → `runTools`/`StreamingToolExecutor`（[`query.ts:1382`](../../../claude-code-main/src/query.ts#L1382)/`:563`）→ 工具结果回灌
  → 递归/续轮直至无 tool_use → `QueryEngine` 类封装（[`QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184)，`submitMessage` 209）
  → transcript 持久化（`recordTranscript`，[`sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408)）→ 自动压缩（`shouldAutoCompact` 160 / `compactConversation` 387）
  → 上下文组装（`context.ts:getSystemContext` 116 / `getUserContext` 155）与附件（`utils/attachments.ts`）。
- **scope_out**：单次 HTTP 的细节与重试（FLOW-12）、具体工具的权限判定（FLOW-04）、UI 渲染（FLOW-09）。
- **entry_anchor**：[`query @ src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)
- **exit_anchor**：[`recordTranscript @ src/utils/sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408)
- **主战场**：`src/query.ts`、`src/QueryEngine.ts`、`src/services/tools/`、`src/utils/sessionStorage.ts`、`src/services/compact/`、`src/context.ts`

### FLOW-04 权限系统（`flow-permission` → `04-permissions.md`）

- **scope_in**：`Tool.checkPermissions`（[`Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500)）→ `hooks/toolPermission/PermissionContext.ts` 与
  `hooks/toolPermission/handlers/{interactive,coordinator,swarmWorker}Handler.ts` → `utils/permissions/`
  （规则解析 `permissionRuleParser.ts`、规则集 `permissions.ts`、模式 `PermissionMode.ts`、
  文件系统规则 `filesystem.ts`、路径校验 `pathValidation.ts`、分类器 `bashClassifier.ts`、拒绝追踪 `denialTracking.ts`）
  → `useCanUseTool.tsx`（203）→ 四种模式（default/plan/bypassPermissions/auto）的行为差异
  → 权限弹窗与持久化（`PermissionUpdate.ts`）。
- **scope_out**：Bash 专属的语义解析（FLOW-05）、文件工具的具体读写（FLOW-06）、UI 弹窗长相（FLOW-09）。
- **entry_anchor**：[`checkPermissions @ src/Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500)
- **exit_anchor**：[`useCanUseTool @ src/hooks/useCanUseTool.tsx:203`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L203)
- **主战场**：`src/utils/permissions/`（9,409 行）、`src/hooks/toolPermission/`（1,386 行）、`src/components/permissions/`

### FLOW-05 Bash 工具与命令安全（`flow-bash` → `05-bash-tool.md`）

- **scope_in**：`BashTool`（[`BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420)）→ 输入 schema 与校验 → 路径校验（`pathValidation.ts` 1,303 行）
  → shell 解析（`utils/bash/bashParser.ts` 4,436 行、`ast.ts:parseForSecurity` 381、`treeSitterAnalysis.ts`）
  → 安全判定（`bashSecurity.ts` 2,592 行、`bashCommandIsSafeAsync_DEPRECATED` 2426）
  → 权限规则提取（`bashPermissions.ts` 2,621 行）→ 只读命令判定（`readOnlyValidation.ts` 1,990 行）
  → 危险命令警告（`destructiveCommandWarning.ts`）→ 实际 exec（`utils/execFileNoThrow.ts`、`ShellSnapshot.ts`）
  → 输出截断与后台化（`utils/background/`、`run_in_background`）。
- **scope_out**：通用权限模型（FLOW-04）、PowerShell 工具（仅在对比时提及）。
- **entry_anchor**：[`BashTool @ src/tools/BashTool/BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420)
- **exit_anchor**：[`parseForSecurity @ src/utils/bash/ast.ts:381`](../../../claude-code-main/src/utils/bash/ast.ts#L381)
- **主战场**：`src/tools/BashTool/`（12,411 行）、`src/utils/bash/`（12,306 行）→ 合计 24,717 行

### FLOW-06 文件工具族与读取缓存（`flow-file` → `06-file-tools.md`）

- **scope_in**：`FileReadTool`（337）/`FileEditTool`（86）/`FileWriteTool`（94）/`GlobTool`（57）/`GrepTool`（160）
  → 共享的路径解析与校验（`utils/fsOperations.ts:safeResolvePath` 138、`getPathsForPermissionCheck` 288）
  → 读取缓存（`utils/fileReadCache.ts:fileReadCache` 96、`utils/fileStateCache.ts`、`fileRead.ts`）
  → 二进制/图片/PDF/Notebook 分派（`imageProcessor.ts`、`utils/pdf.ts`）→ 编辑的字符串替换与冲突检测
  → 结果截断与大文件外置（`utils/toolResultStorage.ts`、`utils/attachments.ts`）
  → Glob/Grep 与 ripgrep 的对接（`utils/ripgrep.ts`、`utils/glob.ts`）。
- **scope_out**：权限规则本身（FLOW-04）、UI 上的 diff 渲染（FLOW-09）。
- **entry_anchor**：[`FileReadTool @ src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337)
- **exit_anchor**：[`safeResolvePath @ src/utils/fsOperations.ts:138`](../../../claude-code-main/src/utils/fsOperations.ts#L138)
- **主战场**：`src/tools/FileReadTool|FileEditTool|FileWriteTool|GlobTool|GrepTool/`、`src/utils/fileReadCache.ts`、`src/utils/fsOperations.ts`

### FLOW-07 子 Agent 与多 Agent 编排（`flow-agent` → `07-subagent-swarm.md`）

- **scope_in**：`AgentTool`（[`AgentTool.tsx:196`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L196)）→ 输入（agentType、prompt、fork 语义）→ `runAgent`（248）
  → 子会话复用 `query()`（[`runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748)）→ 消息隔离与 `agentId` 作用域
  → 内置 agent 定义（`built-in/`、`builtInAgents.ts`、`loadAgentsDir.ts`）
  → 团队模式（`TeamCreateTool` 74、`utils/swarm/` 7,548 行、`runInProcessTeammate` 883）
  → leader 代批权限（`leaderPermissionBridge.ts`、`permissionSync.ts`）
  → 任务与后台化（`tasks/`、`TaskCreateTool` 系列、`LocalAgentTask`、`RemoteAgentTask`）
  → coordinator 模式（`coordinator/coordinatorMode.ts`）。
- **scope_out**：主循环本身（FLOW-03）、SendMessage 的传输层细节。
- **entry_anchor**：[`AgentTool @ src/tools/AgentTool/AgentTool.tsx:196`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L196)
- **exit_anchor**：[`runInProcessTeammate @ src/utils/swarm/inProcessRunner.ts:883`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L883)
- **主战场**：`src/tools/AgentTool/`（6,782 行）、`src/utils/swarm/`（7,548 行）、`src/tasks/`、`src/coordinator/`

### FLOW-08 斜杠命令与输入分流（`flow-command` → `08-commands.md`）

- **scope_in**：`handlePromptSubmit`（[`utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120)）→ `processUserInput`
  （[`utils/processUserInput/processUserInput.ts:85`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L85)）→ **真正的三路分流**：bash 模式（`mode === 'bash'`，:519）、
  斜杠命令（`inputString.startsWith('/')`，:536 → 动态 import [`processSlashCommand.tsx:309`](../../../claude-code-main/src/utils/processUserInput/processSlashCommand.tsx#L309)）、普通 prompt 归一（:499 附近）
  → `getCommands`（[`commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)）与 `builtInCommandNames`（348）、`INTERNAL_ONLY_COMMANDS`（225）
  → 命令的可用性过滤（`meetsAvailabilityRequirement` 417）→ 命令实现目录（`commands/` 101 项）
  → 命令队列（`utils/messageQueueManager.ts`、`utils/queueProcessor.ts`）→ 命令执行上下文与 UI 交互。
- **scope_out**：技能/插件的加载机制（FLOW-10，本流程只讲「合并后的列表怎么被消费」）、UI 渲染（FLOW-09）。
- **entry_anchor**：[`handlePromptSubmit @ src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120)
- **exit_anchor**：[`getCommands @ src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)（命令**表**的构建入口；注意它在启动期被调用，
  不是提交时。提交时的分流在 [`processUserInput.ts:536`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L536)）
- **主战场**：`src/commands/`（26,449 行）、`src/commands.ts`、`src/utils/handlePromptSubmit.ts`、`src/utils/processUserInput/`

### FLOW-09 终端 UI：REPL 与自研 Ink（`flow-ui` → `09-tui-repl.md`）

- **scope_in**：`wrappedRender`（[`ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)）→ `Ink` 类（[`ink/ink.tsx:76`](../../../claude-code-main/src/ink/ink.tsx#L76)）→ 自定义 reconciler
  （`ink/reconciler.ts`）→ 布局（`ink/layout/`、`native-ts/yoga-layout/`）→ 渲染到输出
  （`render-node-to-output.ts`、`render-to-screen.ts`、`output.ts`）→ 屏幕缓冲与差量刷新（`screen.ts`、`log-update.ts`）
  → 事件与按键（`ink/events/`、`parse-keypress.ts`、`focus.ts`）→ React 层 `components/App.tsx`（19）
  → `screens/REPL.tsx`（572）→ 消息列表（`components/Messages.tsx` 741、`VirtualMessageList.tsx`）
  → 输入框（`components/PromptInput/PromptInput.tsx`）→ 状态（`state/AppStateStore.ts:getDefaultAppState` 456）。
- **scope_out**：业务逻辑（命令/工具/权限的执行）、IDE 桥接的 UI。
- **entry_anchor**：[`wrappedRender @ src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)
- **exit_anchor**：[`REPL @ src/screens/REPL.tsx:572`](../../../claude-code-main/src/screens/REPL.tsx#L572)
- **主战场**：`src/ink/`（19,842 行）、`src/components/`（81,546 行）、`src/screens/`、`src/native-ts/yoga-layout/`

### FLOW-10 扩展系统：插件 / 技能 / hooks（`flow-ext` → `10-extensions.md`）

- **scope_in**：三类扩展点的**共同契约**：插件（`utils/plugins/` 20,521 行，`loadPluginManifest` 1147、
  `marketplaceManager.ts`、`installedPluginsManager.ts`）、技能（`skills/loadSkillsDir.ts:createSkillCommand` 270、
  frontmatter 解析 185）、hooks（`utils/hooks.ts` 5,022 行，`getMatchingHooks` 1603）
  → 加载时机与信任模型（`shouldSkipHookDueToTrust` 286）→ 与命令列表合并（`getCommands`）
  → 与工具调用链的交点（`H-EXT-TO-TOOLS`）→ MCP 技能/插件的桥（`mcpSkillBuilders.ts`、`mcpPluginIntegration.ts`）。
- **scope_out**：MCP 协议本身（可在 FLOW-10 只讲「MCP 工具如何变成 Tool」）、UI 管理界面。
- **entry_anchor**：[`loadPluginManifest @ src/utils/plugins/pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147)
- **exit_anchor**：[`getMatchingHooks @ src/utils/hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603)
- **主战场**：`src/utils/plugins/`、`src/skills/`、`src/utils/hooks.ts`、`src/utils/hooks/`

### FLOW-11 IDE 桥接与无头模式（`flow-frontend` → `11-bridge-headless.md`）

- **scope_in**：`runBridgeLoop`（[`bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141)）→ 消息协议（`bridgeMessaging.ts`）
  → 会话创建与恢复（`createSession.ts`、`sessionRunner.ts`）→ 权限回调（`bridgePermissionCallbacks.ts`）
  → JWT/信任设备（`jwtUtils.ts`、`trustedDevice.ts`）
  → 无头模式 `runHeadless`（[`cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)）与 `createCanUseToolWithPermissionPrompt`（4149）
  → 结构化 IO（`cli/structuredIO.ts`、`ndjsonSafeStringify.ts`）→ SDK 入口（`entrypoints/sdk/`）
  → 远程会话（`remote/`、`server/`、`utils/teleport.tsx`）。
- **scope_out**：主循环（FLOW-03）、IDE 扩展侧的实现（不在本树）。
- **entry_anchor**：[`runBridgeLoop @ src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141)
- **exit_anchor**：[`runHeadless @ src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)
- **主战场**：`src/bridge/`（12,613 行）、`src/cli/`（12,353 行）、`src/entrypoints/sdk/`、`src/remote/`、`src/server/`

### FLOW-12 模型 API 出站链路与遥测（`flow-api` → `12-api-telemetry.md`）

- **scope_in**：`queryModelWithStreaming`（[`services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)）/ `queryModelWithoutStreaming`（709）
  → 请求体组装（`userMessageToMessageParam` 588、`assistantMessageToMessageParam` 633、`getCacheControl` 358）
  → 客户端与重试（`services/api/client.ts`、`withRetry.ts`、`errors.ts`、`errorUtils.ts`）
  → 流式解析与 SSE → usage/Beta header（`utils/betas.ts`）→ 速率限制与配额
  （`services/rateLimitMessages.ts`、`claudeAiLimits.ts`、`policyLimits/`）
  → 成本核算（`cost-tracker.ts`、`utils/modelCost.ts`、`tokenEstimation.ts`）
  → 遥测（`services/analytics/` 4,040 行 `logEvent` 133、`utils/telemetry/` 4,044 行、`utils/diagLogs.ts`）
  → 重试退避与降级（fallback model）。
- **scope_out**：主循环的控制流（FLOW-03）、认证获取（FLOW-02，本流程只消费 token）。
- **entry_anchor**：[`queryModelWithStreaming @ src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)
- **exit_anchor**：[`logEvent @ src/services/analytics/index.ts:133`](../../../claude-code-main/src/services/analytics/index.ts#L133)
- **主战场**：`src/services/api/`（10,477 行）、`src/services/analytics/`、`src/utils/telemetry/`、`src/cost-tracker.ts`

---

## 二、跨流程 handoff 锚点（**只允许引用这些 anchor_id**）

| anchor_id | 上游 → 下游 | 语义 |
| --- | --- | --- |
| `H-BOOT-TO-CONFIG` | 01 → 02 | 启动期读取配置/认证的时机与调用点 |
| `H-BOOT-TO-LOOP` | 01 → 03 | CLI 解析完成，选定交互模式后进入会话 |
| `H-BOOT-TO-UI` | 01 → 09 | Ink 根实例就绪，可挂载 React 树 |
| `H-BOOT-TO-FRONTEND` | 01 → 11 | 无头模式经 `main.tsx` 的 `void runHeadless(...)`（:2829）进入；桥接是 **cli.tsx 的独立快速路径**（`BRIDGE_MODE`，:112 → `bridgeMain` :160），**不经过 main.tsx** |
| `H-UI-TO-LOOP` | 09 → 03 | 用户提交一条输入，转成 API 消息 |
| `H-UI-TO-COMMAND` | 09 → 08 | 提交的输入串进入 `processUserInput` 后被判定为斜杠命令（**不是** `getCommands`，后者是启动期命令表加载） |
| `H-COMMAND-TO-EXT` | 08 → 10 | 命令/技能/插件合并成统一 Command 列表 |
| `H-LOOP-TO-API` | 03 → 12 | 主循环发起一次模型调用 |
| `H-API-TO-LOOP` | 12 → 03 | 流式响应归一化为内部 Message 并回灌 |
| `H-LOOP-TO-PERMISSION` | 03 → 04 | 执行 tool_use 前先要权限裁决 |
| `H-PERM-TO-TOOL` | 04 → 07 | 权限放行后交回统一工具执行器 |
| `H-LOOP-TO-TOOLS` | 03 → 07 | 一批 tool_use 进入编排 |
| `H-PERM-TO-BASH` | 04 → 05 | Bash 工具的自定义权限逻辑接管裁决 |
| `H-BASH-TO-PERM` | 05 → 04 | 解析出的子命令结构用于规则匹配与分类器 |
| `H-PERM-TO-FILE` | 04 → 06 | 文件工具走文件系统权限模式 |
| `H-LOOP-TO-FILE` | 03 → 06 | 工具结果如何回灌上下文（截断/外置） |
| `H-LOOP-TO-AGENT` | 03 → 07 | 主循环遇到 Agent 工具，转入子会话 |
| `H-PERM-TO-AGENT` | 04 → 07 | 子 Agent 权限继承与 leader 代批 |
| `H-AGENT-TO-LOOP` | 07 → 03 | 子 Agent 复用同一 `query()` 内核 |
| `H-EXT-TO-AGENTS` | 10 → 07 | 插件声明 **agent**，合并进 agent 定义表 | [`loadPluginAgents @ src/utils/plugins/loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) → [`pluginAgents @ src/tools/AgentTool/loadAgentsDir.ts:355`](../../../claude-code-main/src/tools/AgentTool/loadAgentsDir.ts#L355) |
| `H-EXT-TO-TOOLS` | 10 → 07 | 插件/hook **拦截工具调用**（PreToolUse 链路） | [`runPreToolUseHooks @ src/services/tools/toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435) → [`executePreToolHooks @ src/utils/hooks.ts:3394`](../../../claude-code-main/src/utils/hooks.ts#L3394) |
| `H-LOOP-TO-SESSION` | 03 → 03 | 每轮结束写 transcript |
| `H-LOOP-TO-COMPACT` | 03 → 03 | 上下文逼近上限触发压缩 |
| `H-LOOP-TO-FRONTEND` | 03 → 11 | 内核以消息流形式对前端暴露 |

**每条 anchor 的具体 `to` 位置见 `00-execution-plan.md` §四 的表格**（含实测行号）。

---

## 三、文档格式（强制）

见 `00-execution-plan.md` §五。要点复述（子 Agent 最容易漏的）：

1. front-matter 字段一个不能少，`source_rev` 固定写 `no-git`。
2. 正文 7 节，顺序不可变，标题必须带编号（`## 1.` … `## 7.`）。
3. 锚点表至少 15 条，格式 `` | 序号 | `符号` | `src/path.ts:行号` | 说明 | ``。
4. **路径一律以 `src/` 开头**，相对仓库根，不带 `./`。
5. 行号必须 `grep -n` 实测；写完跑 `python3 docs/verify_anchors.py <文件名>` 自检到 0 失败。
6. handoff 只能引用 §二 的 anchor_id，`to` 必须给实测行号。

---

## 四、质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 列出失败项 |
| 用推测代替「查不到」 | 必须移入 `open_questions` |
| 引用 GitHub 同名项目当证据 | 一票否决（本树无 git，无法对齐版本） |
| 把 `feature('XXX')` 分支当默认路径 | 必须显式标注 flag 名与三种加载状态 |
| 自创 handoff anchor | 一票否决 |
| 只写单个目录、无跨模块调用链 | 视为未完成（至少 2 个顶层目录） |
| 声称「已运行/已验证」 | 一票否决（本树不可运行） |

---

## 五、常见陷阱（规划期已踩到，直接告诉子 Agent）

1. **`.js` 后缀不是文件缺失**。`from './query.js'` 指向 `src/query.ts`。
   用 `grep -n` 找符号时直接在 `.ts/.tsx` 里找。
2. **`src/` 前缀是别名**。`import ... from 'src/services/analytics/index.js'` 等价于 `../../services/analytics/index.ts`。
3. **锚点表的「符号」列必须写真实标识符，不能写中文概括**。
   `| 15 | \`bash 分流\` | \`[src/.../processUserInput.ts:517](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L517)\` | ... |` 会被脚本判失败，
   因为第 517 行里没有「bash 分流」这四个字。正确写法是把该行真实出现的标识符放进符号列，
   中文说明放第 4 列：`| 15 | \`mode === 'bash'\` | \`[src/.../processUserInput.ts:517](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L517)\` | bash 分流 |`。
   校验脚本已能自动识别「含中日韩文字的符号列」并判为不合格 —— 这是刻意的，防止用概括句糊弄。
4. **表格里允许 `:150` 这种简写行号**（脚本会继承本小节最近一次出现的完整路径），
   但 `位置` 列一旦写全路径，就必须是 `src/...ts:行号` 的完整形式，不能只写 `文件:39`。
5. **`export default` 的符号没法靠 `export function` 搜到**。例：
   `useCanUseTool` 是 `export default useCanUseTool;`（[`useCanUseTool.tsx:203`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L203)），
   `wrappedRender` 是 `const wrappedRender = ...; export default wrappedRender`（[`root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107)）。
6. **同名文件多处存在**。`utils/context.ts`(221 行，模型上下文窗口常量) 与 `src/context.ts`(189 行，系统/用户上下文收集)
   完全无关；`utils/messages.ts`(消息构造) 与 `utils/messages/`(目录) 并存。写锚点前先确认是哪个。
7. **`utils/tools.ts` 与 `src/tools.ts`**：后者是工具注册表（389 行），前者是工具结果辅助。
8. **`cli/` 与 `commands/`**：`cli/` 是进程级前端（无头/结构化 IO），`commands/` 是斜杠命令实现，不要混。
9. **同名 handler 三分**：`hooks/toolPermission/handlers/` 下的三个文件导出的是
   `handleInteractivePermission`([interactiveHandler.ts:535](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L535)) / `handleCoordinatorPermission`([coordinatorHandler.ts:64](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L64)) /
   `handleSwarmWorkerPermission`([swarmWorkerHandler.ts:158](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L158))，**文件名与导出名不一致**。
   三者**不是「三选一」而是「顺序回退」**：都在 `useCanUseTool.tsx` 的 `case "ask"` 分支里（:92 起），
   依次 try coordinator → swarmWorker → 最后落到 interactive（:160）。前两个返回 `null` 表示「我不处理，交给下一个」。
   这个顺序是 FLOW-04 的关键结论之一，不要写成互斥分派。

---

## 五之二、已实测的高价值结论（rev5 追加，后续 Agent 直接引用，避免重复踩）

### 5.2.1 权限判定是「编号步骤流水线」，bypass 不是完全绕过

`src/utils/permissions/permissions.ts` 里的主判定按注释编号 1a / 1b / 1c / 1d / 1e / 1f / 1g … 2a 顺序执行。
**bypassPermissions 只跳过 2a 及其之后的步骤**（allow 规则查询、默认 ask、分类器、`dontAsk`/`auto` 模式变换），
**不跳过任何否决节点**。这个语义有代码原话为证：

> `Check only the rule-based steps of the permission pipeline — the subset that bypassPermissions mode respects (everything that fires before step 2a).`
> —— `checkRuleBasedPermissions` 的 JSDoc @ [`src/utils/permissions/permissions.ts:1062-1063`](../../../claude-code-main/src/utils/permissions/permissions.ts#L1062-L1063)

其中：
- `1a` 整个工具被 deny 规则否决 @ `:1078`（第二处同编号 `:1170`）
- `1d` 工具实现自身否决 @ `:1128` / `:1225`
- `1e` **即使 bypass 模式也必须向用户确认** @ `:1230`
- `1f` 内容级 ask 规则优先于 bypass @ `:1238`
- `1g` 安全路径（`.git/`、`.claude/`、`.vscode/`、shell 配置文件）**免疫 bypass** @ `:1144`

**子 Agent 写 FLOW-04/05/06 时必须用这个口径**，不要写「bypass 完全绕过权限」。

### 5.2.2 `bashClassifier.ts` 在本树是 stub

`src/utils/permissions/bashClassifier.ts` 开头即写明：

> `// Stub for external builds - classifier permissions feature is ANT-ONLY`

即 `isClassifierPermissionsEnabled` 恒为 false，`Bash(prompt: ...)` 那条分类器规则路径在本树**不可达**。
凡涉及「Bash 提示级分类器」的结论，必须标注「本树为 stub，仅描述调用点，行为不可得」。

### 5.2.3 配置来源的「真实优先级」不等于 `SETTING_SOURCES` 的书写顺序

[`src/utils/settings/constants.ts:9`](../../../claude-code-main/src/utils/settings/constants.ts#L9) 的 `SETTING_SOURCES` 是 **user → project → local → flag → policy**，
注释写「Order matters - later sources override earlier ones」。但**实际合并顺序**取自
`getEnabledSettingSources()`（[`constants.ts:159`](../../../claude-code-main/src/utils/settings/constants.ts#L159)）：

```ts
const result = new Set<SettingSource>(allowed)   // allowed = getAllowedSettingSources()
result.add('policySettings')
result.add('flagSettings')
return Array.from(result)
```

即：**先按 `allowed` 的顺序，再把 policy、flag 追加到末尾**。合并循环（[`settings.ts:674`](../../../claude-code-main/src/utils/settings/settings.ts#L674)，
注释原话 "Merge settings from each source in priority order"）就按这个数组顺序 deep merge。

后果（必须写进 FLOW-02 的「常见误解」）：
- 默认 `allowed` 全开时，顺序 = user, project, local, policy, flag —— **flagSettings 最高**，
  与 `SETTING_SOURCES` 里 policy 在 flag 之后的写法相反。
- 用户传 `--setting-sources user` 时，`allowed` 只剩 user，`getEnabledSettingSources()` 变成
  **[user, policy, flag]**，flag 仍然最高。
- 所以「`SETTING_SOURCES` 的书写顺序 = 覆盖优先级」是**错的**；只有在 `allowed` 恰好等于
  前三个来源时才碰巧一致。

### 5.2.4 `getGlobalConfig` 与 settings 是两套存储

- `getGlobalConfig`（[`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044)）：单文件、无 schema 校验、~248 处调用。
- settings 体系（`src/utils/settings/`）：五来源 deep merge + zod 校验、~80 处调用。
- 两者都有 `env` 字段。**settings.env 会压过 GlobalConfig.env**（`src/utils/managedEnv.ts` 的
  应用顺序：先 GlobalConfig 后 settings，后赋值覆盖）。

### 5.2.5 「先 Read 才能 Edit」的硬强制点，以及 `MAX_LINES_TO_READ` 的真实作用

- 「先 Read 才能 Edit」的强制点**不在权限层**，而在各工具的 `validateInput`：
  [`FileEditTool.ts:275`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L275) / [`FileWriteTool.ts:198`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L198) / `NotebookEditTool:221` 查 `readFileState`（`FileStateCache`），
  失败文案：`File has not been read yet. Read it first before writing to it.`
- **`validateInput` 早于 `checkPermissions`**（[`Tool.ts:495`](../../../claude-code-main/src/Tool.ts#L495) 注释明确），所以这类失败**不弹权限框**。
- `MAX_LINES_TO_READ = 2000`（[`src/tools/FileReadTool/prompt.ts:10`](../../../claude-code-main/src/tools/FileReadTool/prompt.ts#L10)）**不是** `FileReadTool.call` 的内部上限：
  它只用于 (a) 工具描述文案（[`prompt.ts:37`](../../../claude-code-main/src/tools/FileReadTool/prompt.ts#L37)）、(b) [`src/utils/attachments.ts:3153`](../../../claude-code-main/src/utils/attachments.ts#L3153) 的附件截断、
  (c) [`src/utils/messages.ts:3565`](../../../claude-code-main/src/utils/messages.ts#L3565) 的超大文件提示语。
  文本读取真正受限的是 **256KB 字节 + 25000 token**（超限报错，提示改用 offset/limit）。

### 5.2.6 输入分流只有「三路」，没有 `#` 记忆模式，`@` 也不是一条路

- **`#` 记忆分支在本树不存在**（这是规划期的错误假设，已更正）：
  `PromptInputMode`（[`src/types/textInputTypes.ts:265`](../../../claude-code-main/src/types/textInputTypes.ts#L265)）只有 `bash` / `prompt` / `orphaned-permission` /
  `task-notification` 四种；`getModeFromInput`（[`src/components/PromptInput/inputModes.ts:16`](../../../claude-code-main/src/components/PromptInput/inputModes.ts#L16)）只认 `!`。
  全树 `startsWith('#')` 仅命中：颜色解析（[`ink/colorize.ts:132`](../../../claude-code-main/src/ink/colorize.ts#L132)）、bash 注释剥离
  （[`utils/bash/commands.ts:66`](../../../claude-code-main/src/commands.ts#L66)、[`tools/BashTool/commentLabel.ts:11`](../../../claude-code-main/src/tools/BashTool/commentLabel.ts#L11)）、gitignore/git 输出过滤
  （[`utils/worktree.ts:405`](../../../claude-code-main/src/utils/worktree.ts#L405)、[`utils/git/gitFilesystem.ts:249`](../../../claude-code-main/src/utils/git/gitFilesystem.ts#L249)）。**都不是「记忆输入」**。
- **`@` 文件引用也不是第四条分流**：它在 [`processUserInput.ts:496`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L496) 的附件提取阶段处理
  （`at_mentioned_files` → [`utils/attachments.ts:775/1894`](../../../claude-code-main/src/utils/attachments.ts#L775)），**不改变 `shouldQuery`**，只是往消息里塞附件。
- 真正的三路分流在 `src/utils/processUserInput/processUserInput.ts`：
  bash `mode === 'bash'`（:517）、斜杠 `startsWith('/')`（:536）、其余走 `processTextPrompt`（:578）。
- `src/commands.ts` 里有 18 个 `name:'stub'` + `isEnabled: () => false` 的 73 字节占位模块 ——
  它们是**故意禁用**的命令，不是缺失。统计命令数量时不要把它们算成可用命令。

### 5.2.7 Bash 判定是「AST 与 legacy 双轨」，且有一个总开关

- `bashCommandIsSafeAsync_DEPRECATED` 的调用点有两个：[`bashCommandHelpers.ts:225`](../../../claude-code-main/src/tools/BashTool/bashCommandHelpers.ts#L225)（按原名）与
  [`bashPermissions.ts:88`](../../../claude-code-main/src/tools/BashTool/bashPermissions.ts#L88) 的顶层别名重绑定 `const bashCommandIsSafeAsync = bashCommandIsSafeAsync_DEPRECATED`
  （其后 5 处使用）。所以「唯一调用点是 225」只对「按原名调用」成立。
- 判定**双轨**：AST 路径成功时，legacy 检查被 3 处 `astSubcommands === null` 挡掉；
  只有 `feature('TREE_SITTER_BASH')` 关闭（注释称 external builds 即如此）或 AST 解析失败时，
  legacy 才是唯一防线。
- **`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 是总开关**，一个环境变量短路 4 处检查
  （`bashPermissions.ts` 附近 :1679 / :2087 / :1219 / :2346）。关掉后只剩「规则 + 路径 + 只读」。
- 复合命令里真正触发 ask 的往往不是「只读判定」，而是 `validateOutputRedirections` 的
  `compoundCommandHasCd && redirections.length > 0` 硬规则 —— 这是 FLOW-05 的一个反直觉结论。
- 修正规划期笔误：`tools/BashTool/pathValidation.ts` 实为 **1,303 行**（原写 2,049，已改）。

### 5.2.8 三个权限 handler 的真实收口方式

- `handleInteractivePermission`([interactiveHandler.ts:535](../../../claude-code-main/src/hooks/toolPermission/handlers/interactiveHandler.ts#L535)) 返回 **void**，用 `resolve` 回调收口。
- `handleCoordinatorPermission`([coordinatorHandler.ts:64](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L64)) / `handleSwarmWorkerPermission`([swarmWorkerHandler.ts:158](../../../claude-code-main/src/hooks/toolPermission/handlers/swarmWorkerHandler.ts#L158))
  返回 decision 或 `null`；`null` = 「我不处理，交给下一个」。
- 三段的顺序与条件见 `useCanUseTool.tsx` 的 `case "ask"`(:93)：coordinator(:96，仅当
  `awaitAutomatedChecksBeforeDialog`)、swarmWorker(:113)、interactive(:160)。

---

## 六、树不完整：缺失模块清单（rev3 新增，全体必读）

用「本地相对 import / export / 字面量 `require()` / `typeof import()` → 目标文件是否存在」机械扫描全树
（1902 文件），得到 **188 个模块被引用但文件不存在**：33 个纯类型、**155 个含值引用**。
这不是子 Agent 漏查，是本树（泄露的 `src/` 快照）本身缺失。

> **口径修订史（数字变过两次，都是扫描遗漏不是笔误）**：
> v1 只匹配 `import/export ... from` → 75；v2 补上 244 处字面量 `require()` → 159；
> v3 补上动态 `import()` 与 `typeof import()` → **188**。
> **`require()` 与 `import()` 恰恰集中在本树最「可选/内测」的功能上**（proactive、contextCollapse、
> skillSearch、WorkflowTool、各类 ANT-ONLY 工具、`server/` 的 8 个连接模块），
> 所以漏扫会**系统性低估**「功能空洞」的规模。这也说明：**「缺失数」本身需要标定口径**。

### 6.1 影响最大的缺失（必须知道）

| 缺失模块 | 被引用处数 | 后果 |
| --- | ---: | --- |
| `src/types/message.ts` | **182 个引用文件 / 181 条 import 语句**（全部 `import type`，零值引用） | `Message` / `AssistantMessage` / `CompactMetadata` 等**核心消息类型没有定义处**，只能从使用侧反推字段 |
| `src/constants/querySource.ts` | 21 | `QuerySource` 字面量集合无法枚举 |
| `src/entrypoints/sdk/controlTypes.ts` | 19 | SDK 控制协议类型缺失 |
| `src/keybindings/types.ts` | 17 | 键位类型缺失 |
| `src/types/tools.ts` | 15 | 工具类型缺失 |
| `src/types/utils.ts` | 15 | `DeepImmutable` 等通用类型缺失 |
| `src/query/transitions.ts` | 1 | 主循环的 `Terminal` / `Continue` 状态类型缺失（FLOW-03） |
| `src/types/permission*` 相关 | — | 权限类型实际在 `src/types/permissions.ts`，**存在**，不要误判 |

完整清单（75 项）见 `docs/_missing-modules.md`。

### 6.2 子 Agent 的强制写法

1. **遇到 `import type { X } from '<不存在的文件>'`**：可以继续读使用侧反推结构，
   但结论必须标注 `inferred`，并在 `unverifiable` 里写明「`X` 的定义处 `path` 在本树缺失」。
2. **遇到值引用缺失（`import { fn } from '<不存在>'`）**：该函数体不可得，**禁止推测其行为**，
   只能写「调用点在此，实现不在本树」，进 `open_questions`。
3. **禁止**因为「文件不存在」就断言「这个功能不存在」—— 恰恰相反，调用点在，说明功能在，
   只是实现没随源码一起泄露/打包。
4. 引用 `types/message.ts` 里的类型时，**优先引用使用侧的真实字段用法**（如 `message.type === 'assistant'`），
   而不是编造一个类型定义。

### 6.3 已知的 38 个「值引用缺失」聚类（便于快速判断）

- `src/skills/bundled/claude-api/**/*.md.ts`、`verify/**/*.md.ts`：内置技能文档被转成 TS 模块，全缺失。
- **`src/tools/` 下 20+ 个工具整个目录缺失**（经 `require()` 引用）：`WorkflowTool`、`SnipTool`、
  `MonitorTool`、`WebBrowserTool`、`REPLTool`、`SleepTool`、`SendUserFileTool`、`SubscribePRTool`、
  `VerifyPlanExecutionTool`、`CtxInspectTool`、`TerminalCaptureTool`、`ListPeersTool`、`ReviewArtifactTool`、
  `PushNotificationTool`、`SuggestBackgroundPRTool`、`OverflowTestTool`、`DiscoverSkillsTool`、`TungstenTool` 等。
  **这些工具在 `constants/tools.ts` 里有名字与描述，但实现体不在树里。**
- `src/proactive/`（11 处引用）、`src/services/contextCollapse/`（9 处）、`src/services/skillSearch/`（8 处）：
  整块功能目录缺失。
- `src/services/compact/` 的 `snipCompact.ts` / `snipProjection.ts` / `reactiveCompact.ts` / `cachedMCConfig.ts`：
  **压缩子系统的一半实现不在树里**（这直接影响 FLOW-03 的完整度）。
- `src/skills/mcpSkills.ts`：`feature('MCP_SKILLS')` 下 MCP 技能的唯一生产者缺失。
- `src/entrypoints/sdk/*`：SDK 类型/运行时缺失。
- `src/ssh/*`（**整个 `src/ssh/` 目录都不存在**）：SSH 会话功能实现缺失。
- `src/udsMessaging.ts` / `udsClient.ts` / `jobs/classifier.ts` / `assistant/`：整块缺失。

---

## 七、修订记录

| revision | 日期 | 修订内容 | 触发 |
| --- | --- | --- | --- |
| 1 | 2026-12-07 | 初版冻结：12 条流程边界 + 24 个 handoff anchor | 规划期 S0 |
| 2 | 2026-12-07 | ① FLOW-01 的真入口改为 [`src/entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302) 的 `void main()`（`main.tsx` 只是被动态 import 的第二跳）；② 删除「IDE 桥接是顶层启动分支」的错误表述 —— 全树无以 IDE 为条件的启动判定，`--ide` 只是透传给 REPL 的 `autoConnectIdeFlag`，进程级桥接是 `cli.tsx` 的 `BRIDGE_MODE` 快速路径；③ `H-BOOT-TO-FRONTEND` 语义按 ② 拆分；④ 修正三个权限 handler 的导出名与「顺序回退非互斥分派」 | FLOW-01 执行期反馈 |
| 3 | 2026-12-07 | 新增「§六 树不完整」：机械扫描确认 **75 个被引用的模块文件不存在**（37 个纯类型 / 38 个含值引用），其中 `src/types/message.ts` 被 181 处引用。规定子 Agent 对缺失模块只能标注 `inferred` 或进 `open_questions`，禁止据「文件不存在」断言功能不存在 | FLOW-03 执行期反馈 + 总控复核 |
| 4 | 2026-12-07 | 修正 `_missing-modules.md` 的计数 bug（`src//types/message.js` 双斜杠经 normpath 后被误判成独立模块 `/types/message.ts`）。口径统一为：**按文件数**计 `types/message.ts` = 182 个引用文件，全部 `import type`、零值引用（flow-api 按 import 语句计为 181，两者不矛盾）。缺失总数 75 不变 | flow-api 执行期反馈 |
| 5 | 2026-12-07 | ① 修正 `H-UI-TO-COMMAND` 与 FLOW-08 的分流点：真正的斜杠/bash/普通三路分流在 `src/utils/processUserInput/processUserInput.ts`（bash :519、slash :536），`getCommands`(:476) 是**启动期**由 [`main.tsx:1928/2029`](../../../claude-code-main/src/main.tsx#L1928) 调用的命令表构建，不是提交时匹配；② 明确下游文档可以登记 `direction: in` 的 handoff（此前只写了「01 → 09」未规定下游形态） | flow-ui 执行期反馈 + 总控复核 |
| 5.1 | 2026-12-07 | 追加「§五之二 已实测的高价值结论」：bypass 语义（只跳过 2a 之后，不跳过否决节点，有 JSDoc 原话）、`bashClassifier.ts` 是 ANT-ONLY stub、三个 handler 的收口方式 | FLOW-04 执行期反馈 + 总控复核 |
| 5.2 | 2026-12-07 | 追加 §5.2.3/5.2.4：`SETTING_SOURCES` 书写顺序 ≠ 实际覆盖优先级（实为 `getEnabledSettingSources()` 的 Set 顺序，flag 恒在末尾即最高）；`getGlobalConfig` 与 settings 是两套存储，settings.env 因后赋值压过 GlobalConfig.env | FLOW-02 执行期反馈 + 总控复核 |
| 5.3 | 2026-12-07 | 追加 §5.2.5：`MAX_LINES_TO_READ=2000` 不是读取硬上限（仅文案+附件截断），真正限制是 256KB/25000 token；「先 Read 才能 Edit」在 `validateInput` 而非权限层，故不弹权限框 | FLOW-06 执行期反馈 + 总控复核 |
| 5.4 | 2026-12-07 | 追加 §5.2.6，**更正规划期错误假设**：本树没有 `#` 记忆输入分支（`PromptInputMode` 只有 bash/prompt/orphaned-permission/task-notification），`@` 文件引用也只是附件提取、不是独立分流；并记录 `commands.ts` 里 18 个 stub 命令是故意禁用而非缺失 | FLOW-08 执行期反馈 + 总控复核 |
| 5.5 | 2026-12-07 | 追加 §5.2.7：Bash 双轨判定（AST vs legacy）、`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 单开关短路 4 处、复合命令 ask 的真实触发规则；修正 `pathValidation.ts` 行数笔误（2049→1303） | FLOW-05 执行期反馈 + 总控复核 |
| 6 | 2026-12-07 | **重大修正**：缺失模块清单补上 244 处字面量 `require()` 后，缺失数 **75 → 159**（值引用 38 → 123）。新增可见的功能空洞：20+ 个 `tools/*` 实现、`proactive/`、`services/contextCollapse/`、`services/skillSearch/`、`compact` 子系统的 snip/reactive 分支、`skills/mcpSkills.ts`、`ssh/*`、`udsMessaging`。**FLOW-03 的压缩部分因此不完整** | FLOW-10 执行期反馈 + 总控复核 |
| 6.1 | 2026-12-07 | **拆分 `H-EXT-TO-TOOLS`**：原一条边混了两种语义，拆为 `H-EXT-TO-AGENTS`（插件 agent 合并，`loadPluginAgents:231`→`pluginAgents@loadAgentsDir.ts:355`）与 `H-EXT-TO-TOOLS`（PreToolUse hook 拦截，`runPreToolUseHooks@toolHooks.ts:435`→`executePreToolHooks@hooks.ts:3394`）。两端点均实测存在 | FLOW-10 执行期反馈 + 总控裁决 |
| 7 | 2026-12-07 | **最终口径**：缺失模块补上动态 `import()` 与 `typeof import()` 后 **159 → 188**（含值引用 123 → 155）。新增可见空洞集中在 `src/server/`（8 个连接模块）、`src/cli/transports/`、`src/utils/attributionHooks` 等动态加载点。`01-contract.md` §六 与 `docs/_missing-modules.md` 已同步为 v3 口径 | FLOW-11 执行期反馈 + 总控复核 |
