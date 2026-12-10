# Claude Code 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/claude-code-main`
> 来源：2026-03-31 通过 npm 包 source map 泄露的 `src/` 全量 TypeScript 源码
> 规划时间：2026-12-07　编排方式：**1 总控（lead）+ 12 流程 Agent**
> 产出目录：`source_learn/claude-code-main/plan`（计划+契约+提示词）与 `docs`（探索结果）

---

## 一、摸底结论（全部实测，2026-12-07）

### 1.1 仓库事实

| 项 | 实测值 | 命令/依据 |
| --- | --- | --- |
| 目录内容 | **只有 `README.md` 和 `src/`**，无 `package.json`、无 `tsconfig.json`、无 `node_modules` | `ls /home/edwin/SourceCode/claude-code-main` |
| 版本控制 | **不是 git 仓库**（没有 `.git`）→ 无法 `git log` / `git blame` 溯源 | `git rev-parse --short HEAD` 报「非 git 仓库」 |
| 文件数 | **1902 个**，其中 1884 个 `.ts/.tsx`，另有 **18 个 `index.js`** 转发壳（`commands/*/index.js`） | `find src -type f \| wc -l` |
| 总行数 | **512,685 行** | `find src -type f -exec cat {} + \| wc -l` |
| 测试 | **0 个测试文件**（无 `*.test.*`、无 `__tests__`） | `find src -name '*.test.*' \| wc -l` |
| 运行时 | Bun（`bun:bundle` feature flags、`Bun.*` 全局） | 各文件 `import { feature } from 'bun:bundle'` |
| 模块规范 | ESM，源码内 import 带 `.js` 后缀（**TS 源码写 `.js`**，构建时解析） | 1679 个文件出现 `from '*.js'` |
| 路径别名 | `src/...` 绝对导入与 `../` 相对导入**混用** | 例：`PermissionContext.ts` 同时有两者 |

> **重要**：这条结论直接约束所有子 Agent —— **凡涉及「为什么这么改」「历史上如何演化」的结论一律不可得**，
> 必须写进 `open_questions`，禁止拿 GitHub 上的公开 claude-code 仓库或博客去补。

### 1.2 体量分布（决定切分粒度）

顶层目录按行数排序（`find <dir> -type f -exec cat {} + | wc -l`）：

| 目录 | 行数 | 文件数 | 归属判断 |
| --- | ---: | ---: | --- |
| `utils/` | **180,472** | 564 | 太杂，必须按子域拆（见下） |
| `components/` | 81,546 | 389 | Ink UI 层 → FLOW-09 |
| `services/` | 53,680 | 130 | 按服务拆：api / mcp / compact / lsp / analytics |
| `tools/` | **50,828** | 184 | **42 个工具目录** + `shared/` + `utils.ts`，按工具族拆：Bash / 文件 / Agent |
| `commands/` | 26,449 | 207 | **87 个命令目录** + 顶层命令文件，共约 100 个斜杠命令 → FLOW-08 |
| `ink/` | 19,842 | 96 | 自研 Ink 渲染器 → FLOW-09 |
| `hooks/` | 19,204 | 104 | React hooks + 权限处理器 |
| `bridge/` | 12,613 | 31 | IDE 桥接 → FLOW-11 |
| `cli/` | 12,353 | 19 | 无头模式 / NDJSON → FLOW-11 |
| `screens/` | 5,977 | 3 | REPL 主屏（5005 行） |
| `main.tsx` | **4,683** | 1 | 启动主干 → FLOW-01 |
| `skills/` `plugins/` | 4,066+ | 4+ | 扩展系统 → FLOW-10 |
| 其余 20 个目录 | < 4,000 各 | — | 按归属并入各流程 |

`utils/` 内部最大的子域（这决定 FLOW-05/06/07 的边界）：

| 子目录/文件 | 行数 | 归属 |
| --- | ---: | --- |
| `utils/plugins/` | 20,521 | FLOW-10 |
| `utils/bash/` | 12,306 | FLOW-05 |
| `utils/permissions/` | 9,409 | FLOW-04 |
| `utils/swarm/` | 7,548 | FLOW-07 |
| `utils/settings/` | 4,562 | FLOW-02 |
| `utils/telemetry/` | 4,044 | FLOW-12 |
| `utils/hooks/` | 3,721 | FLOW-10 |
| `utils/messages.ts` | 5,512 | FLOW-03 |
| `utils/sessionStorage.ts` | 5,105 | FLOW-03 |
| `utils/hooks.ts` | 5,022 | FLOW-10 |

最大 10 个单文件（子 Agent 一律禁止整文件读）：

| 文件 | 行数 |
| --- | ---: |
| `cli/print.ts` | 5,594 |
| `utils/messages.ts` | 5,512 |
| `utils/sessionStorage.ts` | 5,105 |
| `utils/hooks.ts` | 5,022 |
| `screens/REPL.tsx` | 5,005 |
| `main.tsx` | 4,683 |
| `utils/bash/bashParser.ts` | 4,436 |
| `utils/attachments.ts` | 3,997 |
| `services/api/claude.ts` | 3,419 |
| `services/mcp/client.ts` | 3,348 |

### 1.3 三个必须先说清的「本树局限」（会写进每份提示词）

1. **不是 git 仓库** → 所有「演化史/提交意图」类问题只能进 `open_questions`。
2. **无 package.json / tsconfig** → 依赖版本、构建配置、`paths` 别名规则**无法从本树确认**；
   只能从 import 语句反推模块边界。凡涉及「哪个包负责什么」的结论标记 `unverifiable`。
3. **大量 feature flag 与动态加载** → `feature('KAIROS')` 出现 154 次、`TRANSCRIPT_CLASSIFIER` 107 次、
   `TEAMMEM` 51 次；`await import()` 302 处、`require('./...')` 100 处。
   **本树是「全特性源码」，不是某个发行版的实际构建产物** —— 大量代码在你读到的二进制里根本不执行。
   子 Agent 必须区分「源码存在」与「运行时会走到」。
4. **树不完整（执行期发现，契约 rev3）** → 机械扫描确认 **75 个被引用的模块文件不存在**：
   纯类型 37 个、含值引用 38 个。最严重的是 `src/types/message.ts` 被 **181 处**引用却不存在，
   导致 `Message` / `AssistantMessage` 等核心类型没有定义处；
   `src/ssh/` **整个目录不存在**；`src/skills/bundled/claude-api/**/*.md.ts` 28 个全缺。
   完整清单见 `docs/_missing-modules.md`，使用规则见 `01-contract.md` §六。

---

## 二、为什么是 12 条流程（切分判据）

本仓库的性质是「**一个 REPL 外壳 + 一个 agent 主循环 + 40 个工具 + 30 个服务 + 自研终端渲染器**」。
切分不按目录罗列，而按**一次真实动作的完整跨层路径**，保证每条流程都有明确的入口与出口符号、
能机械校验、能互相咬合。

| # | 判据 | 结论 |
| --- | --- | --- |
| 1 | `main.tsx` 4683 行 + `entrypoints/` 4051 行 + `utils/config|auth|settings` 近 2 万行 | 启动与配置自成一极 → FLOW-01 / FLOW-02 |
| 2 | `query.ts` 1729 行是**整个产品的核心**（`while(true)` + 工具结果回灌递归），`QueryEngine.ts` 1295 行是其类封装 | 主循环必须单独一条 → FLOW-03 |
| 3 | 工具系统 = `Tool.ts`（792）+ `tools/`（50828）+ `services/tools/`（3113）+ `hooks/toolPermission/` | 一条装不下，**在「权限」这一刀切开** → FLOW-04（权限）/ FLOW-07（工具执行） |
| 4 | `tools/BashTool` 12411 + `utils/bash` 12306 = **2.4 万行只为跑一条 shell 命令** | 单独一条，占全仓库 4.7% → FLOW-05 |
| 5 | `tools/Bash|FileRead|FileEdit|Grep|Glob|Write` 是读代码的主路径，且与 `utils/fsOperations`、`fileReadCache` 强耦合 | 文件工具族 → FLOW-06 |
| 6 | `AgentTool` 6782 + `utils/swarm` 7548 + `coordinator` + `tasks/` = **1.6 万行多 Agent 编排** | 这是 Claude Code 最有特色的设计 → FLOW-07 |
| 7 | `commands/` 101 项 + `commands.ts` 754 + `utils/handlePromptSubmit.ts` | 用户输入的两条分流（斜杠命令 vs 普通提示） → FLOW-08 |
| 8 | `components/` 81546 + `ink/` 19842 + `screens/REPL.tsx` 5005 = **10 万行自研 TUI** | 单独一条，是全仓库最大单一子系统 → FLOW-09 |
| 9 | `utils/plugins` 20521 + `skills/` + `utils/hooks.ts` 5022 | 三类扩展点共享同一套加载/契约机制 → FLOW-10 |
| 10 | `bridge/` 12613 + `cli/` 12353（`print.ts` 5594 行的无头模式） | 同一份内核的另外两个前端 → FLOW-11 |
| 11 | `services/api` 10477 + `analytics` 4040 + `telemetry` 4044 + `rateLimit*` | 出站链路与成本/遥测 → FLOW-12 |
| 12 | `utils/sessionStorage` 5105 + `services/compact` 3960 + `memdir` 1736 | 上下文与持久化是 FLOW-03 的紧邻下游，但耦合度低 | 并入 FLOW-03（会话）而非单开 |

**最终：1 总控 + 12 流程 Agent，分 4 批跑，每批最多并发 4 个。**

> 为什么不是 8 或 16：8 的话 FLOW-05（Bash 2.4 万行）与 FLOW-09（TUI 10 万行）会严重超载；
> 16 的话每条流程平均只剩 3 万行、边界会碎到无法画出完整时序图，且总控合稿成本爆炸。
> 12 条后每条的「主战场」大致落在 **1.5 万 ~ 6 万行**，是一个 Agent 能读到位的量级。

---

## 三、12 条流程总览

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 进程启动与初始化 | `flow-boot` | `01-bootstrap.md` | `main()` 到 REPL 首帧之间，谁在什么时候做了什么？ |
| FLOW-02 | 配置、认证与模型选择 | `flow-config` | `02-config-auth.md` | 一次 API key 读取，跨了几层？多来源配置谁覆盖谁？ |
| FLOW-03 | Agent 主循环与会话持久化 | `flow-loop` | `03-agent-loop.md` | 一句话怎么变成 N 轮「模型→工具→模型」，历史存哪？ |
| FLOW-04 | 权限系统 | `flow-permission` | `04-permissions.md` | 每个工具调用前，allow/deny/ask 是怎么算出来的？ |
| FLOW-05 | Bash 工具与命令安全 | `flow-bash` | `05-bash-tool.md` | 一段 shell 字符串如何被解析、判危、执行、回传？ |
| FLOW-06 | 文件工具族与读取缓存 | `flow-file` | `06-file-tools.md` | Read/Edit/Write/Glob/Grep 如何共享路径校验与缓存？ |
| FLOW-07 | 子 Agent 与多 Agent 编排 | `flow-agent` | `07-subagent-swarm.md` | 子 Agent 怎么被拉起、怎么隔离、怎么共享权限？ |
| FLOW-08 | 斜杠命令与输入分流 | `flow-command` | `08-commands.md` | 输入 `/xxx` 和普通文本，在哪一行分道扬镳？ |
| FLOW-09 | 终端 UI：REPL 与自研 Ink | `flow-ui` | `09-tui-repl.md` | 一个 token 从 SSE 抵达，到屏幕上刷新，经过哪些层？ |
| FLOW-10 | 扩展系统：插件 / 技能 / hooks | `flow-ext` | `10-extensions.md` | 三类扩展点共用哪套 manifest、加载时机与信任模型？ |
| FLOW-11 | IDE 桥接与无头模式 | `flow-frontend` | `11-bridge-headless.md` | 同一内核，如何同时服务终端、IDE、SDK 三种前端？ |
| FLOW-12 | 模型 API 出站链路与遥测 | `flow-api` | `12-api-telemetry.md` | 一次流式请求怎么发出、重试、计费、上报？ |

### 3.1 依赖与阅读顺序（含并行度建议）

```
第 1 批（无依赖，并行 4 个）
  FLOW-01 启动与初始化 ──┐
  FLOW-03 Agent 主循环  │   （内核，是 04/05/06/07/12 的前置认知）
  FLOW-09 终端 UI       │   （TUI 与内核耦合弱，可完全独立）
  FLOW-12 API 出站链路  ┘   （纯出站，只依赖 FLOW-01 的初始化顺序）

第 2 批（依赖第 1 批的入口锚点）
  FLOW-02 配置认证   ← FLOW-01（H-BOOT-TO-CONFIG）
  FLOW-04 权限系统   ← FLOW-03（H-LOOP-TO-PERMISSION）
  FLOW-06 文件工具族 ← FLOW-03（H-LOOP-TO-FILE）、FLOW-04（H-PERM-TO-FILE）
  FLOW-08 斜杠命令   ← FLOW-09（H-UI-TO-COMMAND）

第 3 批
  FLOW-05 Bash 工具     ← FLOW-04（H-PERM-TO-BASH）、FLOW-06（H-FILE-TO-BASH）
  FLOW-07 子 Agent 编排 ← FLOW-03（H-LOOP-TO-AGENT）、FLOW-04（H-PERM-TO-AGENT）
  FLOW-10 扩展系统      ← FLOW-08（H-COMMAND-TO-EXT）
  FLOW-11 桥接与无头    ← FLOW-01（H-BOOT-TO-FRONTEND）、FLOW-03（H-LOOP-TO-FRONTEND）

第 4 批
  FLOW-12 回填遥测视图 ← 全部（只读 handoff，不反向依赖）
```

**并行度建议**：总控一次最多同时放 **4 个**子 Agent（同批内互不依赖），每批结束后总控做一次
handoff 锚点核对 + 契约修订，再放下一批。12 条流程按 4 批跑完，总控的核对点是 3 个。

### 3.2 与其他三个项目的差异（本项目的特殊约束）

| 维度 | Flutter / Vue / AOSP | Claude Code（本计划） |
| --- | --- | --- |
| 语言 | 单一或两种 | **纯 TypeScript + TSX**（React/Ink），无编译期跨语言 |
| 树完整性 | 完整/部分 | **只有 `src/`**：无构建配置、无依赖清单、无测试 |
| 历史 | 有 git | **无 git**，演化史不可得 |
| 可验证性 | 可 analyze / 可编译 | **完全不可运行**：无依赖、无入口产物；只能静态阅读 + `grep` |
| 死代码 | 少量 | **极多**：20+ feature flag、302 处动态 import，全特性源码 |
| 跨层证据 | 进程/接口边界 | **模块边界为主**，但存在 `require()` 循环依赖与 `bun:bundle` 编译期裁剪两条特殊线 |

> 因为「不可运行」，本项目的**唯一机械防线是锚点校验脚本**（见 §四 4.4）。
> 没有它，12 个 Agent 会大量编造行号与符号名。

---

## 四、冻结的跨流程接口锚点（handoff anchor）

> **任何子 Agent 只能引用下表中的 anchor_id，不得自创。** 发现缺失按 §五 5.5 提修订，由总控补入。
> 所有行号均为**规划期实测**（2026-12-07，实测方式见每条备注）。

| anchor_id | 上游 → 下游 | from（上游产出什么） | to（下游从哪接，含实测行号） |
| --- | --- | --- | --- |
| `H-BOOT-TO-CONFIG` | 01 → 02 | 启动时读取配置/认证的**时机**与调用点 | `getGlobalConfig` @ [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) |
| `H-BOOT-TO-LOOP` | 01 → 03 | CLI 解析完成，选定交互/非交互后进入会话 | `launchRepl` @ [`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) |
| `H-BOOT-TO-UI` | 01 → 09 | Ink 根实例创建完成，可挂载 React 树 | `wrappedRender` @ [`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107) |
| `H-BOOT-TO-FRONTEND` | 01 → 11 | 启动分支判定为 IDE 桥接 / 无头模式 | `runHeadless` @ [`src/cli/print.ts:455`](../../../claude-code-main/src/cli/print.ts#L455)；`runBridgeLoop` @ [`src/bridge/bridgeMain.ts:141`](../../../claude-code-main/src/bridge/bridgeMain.ts#L141) |
| `H-UI-TO-LOOP` | 09 → 03 | 用户在 REPL 提交一条输入，转成 API 消息 | `handlePromptSubmit` @ [`src/utils/handlePromptSubmit.ts:120`](../../../claude-code-main/src/utils/handlePromptSubmit.ts#L120) |
| `H-LOOP-TO-API` | 03 → 12 | 主循环决定发起一次模型调用 | `queryModelWithStreaming` @ [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) |
| `H-API-TO-LOOP` | 12 → 03 | 流式响应被归一化为内部 Message 并回灌循环 | `deps.callModel` 的 `for await` 消费点 @ [`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659)（`while (attemptWithFallback)` 内层，行号 654） |
| `H-LOOP-TO-PERMISSION` | 03 → 04 | 主循环拿到 tool_use，执行前先要权限裁决 | `canUseTool` 注入点 @ [`src/QueryEngine.ts:136`](../../../claude-code-main/src/QueryEngine.ts#L136)；`Tool.checkPermissions` @ [`src/Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500) |
| `H-PERM-TO-TOOL` | 04 → 07 | 权限放行后交回统一工具执行器 | `runToolUse` @ [`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337) |
| `H-LOOP-TO-TOOLS` | 03 → 07 | 一批 tool_use 进入编排（串行或流式并发） | `runTools` @ [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19)；`StreamingToolExecutor` @ [`src/services/tools/StreamingToolExecutor.ts:40`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L40) |
| `H-PERM-TO-BASH` | 04 → 05 | Bash 工具的自定义权限逻辑接管裁决 | `BashTool` 定义 @ [`src/tools/BashTool/BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420)；`bashCommandIsSafeAsync_DEPRECATED` @ [`src/tools/BashTool/bashSecurity.ts:2426`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2426) |
| `H-BASH-TO-PERM` | 05 → 04 | 解析出的子命令结构用于规则匹配与分类器判定 | `parseForSecurity` @ [`src/utils/bash/ast.ts:381`](../../../claude-code-main/src/utils/bash/ast.ts#L381) |
| `H-PERM-TO-FILE` | 04 → 06 | 文件工具走文件系统权限模式（cwd/临时目录/受保护路径） | `FileReadTool` 定义 @ [`src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337) |
| `H-LOOP-TO-FILE` | 03 → 06 | 工具结果如何回灌上下文（含截断与大文件外置） | `FileEditTool` 定义 @ [`src/tools/FileEditTool/FileEditTool.ts:86`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L86)；`GrepTool` @ [`src/tools/GrepTool/GrepTool.ts:160`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L160) |
| `H-LOOP-TO-AGENT` | 03 → 07 | 主循环遇到 Agent 工具，转入子会话 | `AgentTool` 定义 @ [`src/tools/AgentTool/AgentTool.tsx:196`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L196)；`runAgent` @ [`src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248) |
| `H-PERM-TO-AGENT` | 04 → 07 | 子 Agent 的权限继承与转交（leader 代批） | `runInProcessTeammate` @ [`src/utils/swarm/inProcessRunner.ts:883`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L883) |
| `H-AGENT-TO-LOOP` | 07 → 03 | 子 Agent 复用同一 `query()` 内核 | `query` @ [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219)（[`runAgent.ts:748`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L748) 调用） |
| `H-COMMAND-TO-EXT` | 08 → 10 | 命令/技能/插件三类来源合并成统一 Command 列表 | `getCommands` @ [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476)；`builtInCommandNames` @ [`src/commands.ts:348`](../../../claude-code-main/src/commands.ts#L348) |
| `H-UI-TO-COMMAND` | 09 → 08 | UI 层输入提交前先做斜杠命令匹配 | `getCommands` @ [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) |
| `H-EXT-TO-AGENTS` | 10 → 07 | 插件声明 agent，合并进 agent 定义表 | [`loadPluginAgents @ src/utils/plugins/loadPluginAgents.ts:231`](../../../claude-code-main/src/utils/plugins/loadPluginAgents.ts#L231) |
| `H-EXT-TO-TOOLS` | 10 → 07 | 插件/hook 拦截工具调用（PreToolUse 链路） | [`runPreToolUseHooks @ src/services/tools/toolHooks.ts:435`](../../../claude-code-main/src/services/tools/toolHooks.ts#L435) | `getMatchingHooks` @ [`src/utils/hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603) |
| `H-LOOP-TO-SESSION` | 03 → 03(自) | 每轮结束写 transcript | `recordTranscript` @ [`src/utils/sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408) |
| `H-LOOP-TO-COMPACT` | 03 → 03(自) | 上下文逼近上限时触发压缩 | `compactConversation` @ [`src/services/compact/compact.ts:387`](../../../claude-code-main/src/services/compact/compact.ts#L387)；`shouldAutoCompact` @ [`src/services/compact/autoCompact.ts:160`](../../../claude-code-main/src/services/compact/autoCompact.ts#L160) |
| `H-LOOP-TO-FRONTEND` | 03 → 11 | 内核以消息流形式对前端暴露 | `QueryEngine.submitMessage` @ [`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209) |

**运行期已实测的补充锚点（供各 Agent 直接引用，避免重复找行号）**

| 符号 | 位置 |
| --- | --- |
| `profileCheckpoint` | [`src/utils/startupProfiler.ts:65`](../../../claude-code-main/src/utils/startupProfiler.ts#L65) |
| `startDeferredPrefetches` | [`src/main.tsx:388`](../../../claude-code-main/src/main.tsx#L388) |
| `initializeEntrypoint` | [`src/main.tsx:517`](../../../claude-code-main/src/main.tsx#L517) |
| `main` | [`src/main.tsx:585`](../../../claude-code-main/src/main.tsx#L585) |
| `run`（Commander 组装） | [`src/main.tsx:884`](../../../claude-code-main/src/main.tsx#L884) |
| `init`（`entrypoints/init.ts`，memoize 包裹） | [`src/entrypoints/init.ts:57`](../../../claude-code-main/src/entrypoints/init.ts#L57) |
| `initializeTelemetryAfterTrust` | [`src/entrypoints/init.ts:247`](../../../claude-code-main/src/entrypoints/init.ts#L247) |
| `getSystemContext` / `getUserContext` | [`src/context.ts:116`](../../../claude-code-main/src/context.ts#L116) / [`src/context.ts:155`](../../../claude-code-main/src/context.ts#L155) |
| `getGitStatus` | [`src/context.ts:36`](../../../claude-code-main/src/context.ts#L36) |
| `query`（`async function*`） | [`src/query.ts:219`](../../../claude-code-main/src/query.ts#L219) |
| `QueryEngine` 类 / `submitMessage` | [`src/QueryEngine.ts:184`](../../../claude-code-main/src/QueryEngine.ts#L184) / [`src/QueryEngine.ts:209`](../../../claude-code-main/src/QueryEngine.ts#L209) |
| `ask`（QueryEngine 的便捷封装） | [`src/QueryEngine.ts:1186`](../../../claude-code-main/src/QueryEngine.ts#L1186) |
| `Tool` 类型 / `Tool.call` / `Tool.checkPermissions` | [`src/Tool.ts:362`](../../../claude-code-main/src/Tool.ts#L362) / [`src/Tool.ts:379`](../../../claude-code-main/src/Tool.ts#L379) / [`src/Tool.ts:500`](../../../claude-code-main/src/Tool.ts#L500) |
| `buildTool` | [`src/Tool.ts:783`](../../../claude-code-main/src/Tool.ts#L783) |
| `getTools` / `getMergedTools` / `assembleToolPool` | [`src/tools.ts:271`](../../../claude-code-main/src/tools.ts#L271) / [`src/tools.ts:383`](../../../claude-code-main/src/tools.ts#L383) / [`src/tools.ts:345`](../../../claude-code-main/src/tools.ts#L345) |
| `getCommands` | [`src/commands.ts:476`](../../../claude-code-main/src/commands.ts#L476) |
| `queryModelWithStreaming` / `queryModelWithoutStreaming` | [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) / [`src/services/api/claude.ts:709`](../../../claude-code-main/src/services/api/claude.ts#L709) |
| `createUserMessage` / `createAssistantMessage` | [`src/utils/messages.ts:460`](../../../claude-code-main/src/utils/messages.ts#L460) / [`src/utils/messages.ts:411`](../../../claude-code-main/src/utils/messages.ts#L411) |
| `getTranscriptPath` / `recordTranscript` | [`src/utils/sessionStorage.ts:202`](../../../claude-code-main/src/utils/sessionStorage.ts#L202) / [`src/utils/sessionStorage.ts:1408`](../../../claude-code-main/src/utils/sessionStorage.ts#L1408) |
| `shouldAutoCompact` / `compactConversation` | [`src/services/compact/autoCompact.ts:160`](../../../claude-code-main/src/services/compact/autoCompact.ts#L160) / [`src/services/compact/compact.ts:387`](../../../claude-code-main/src/services/compact/compact.ts#L387) |
| `FileReadTool` / `FileEditTool` / `FileWriteTool` | [`src/tools/FileReadTool/FileReadTool.ts:337`](../../../claude-code-main/src/tools/FileReadTool/FileReadTool.ts#L337) / [`src/tools/FileEditTool/FileEditTool.ts:86`](../../../claude-code-main/src/tools/FileEditTool/FileEditTool.ts#L86) / [`src/tools/FileWriteTool/FileWriteTool.ts:94`](../../../claude-code-main/src/tools/FileWriteTool/FileWriteTool.ts#L94) |
| `GlobTool` / `GrepTool` | [`src/tools/GlobTool/GlobTool.ts:57`](../../../claude-code-main/src/tools/GlobTool/GlobTool.ts#L57) / [`src/tools/GrepTool/GrepTool.ts:160`](../../../claude-code-main/src/tools/GrepTool/GrepTool.ts#L160) |
| `BashTool` / `BashTool.buildTool` | [`src/tools/BashTool/BashTool.tsx:420`](../../../claude-code-main/src/tools/BashTool/BashTool.tsx#L420) |
| `parseForSecurity` | [`src/utils/bash/ast.ts:381`](../../../claude-code-main/src/utils/bash/ast.ts#L381) |
| `ensureParserInitialized` | [`src/utils/bash/bashParser.ts:39`](../../../claude-code-main/src/utils/bash/bashParser.ts#L39) |
| `bashCommandIsSafeAsync_DEPRECATED` | [`src/tools/BashTool/bashSecurity.ts:2426`](../../../claude-code-main/src/tools/BashTool/bashSecurity.ts#L2426) |
| `AgentTool` / `runAgent` | [`src/tools/AgentTool/AgentTool.tsx:196`](../../../claude-code-main/src/tools/AgentTool/AgentTool.tsx#L196) / [`src/tools/AgentTool/runAgent.ts:248`](../../../claude-code-main/src/tools/AgentTool/runAgent.ts#L248) |
| `TeamCreateTool` | [`src/tools/TeamCreateTool/TeamCreateTool.ts:74`](../../../claude-code-main/src/tools/TeamCreateTool/TeamCreateTool.ts#L74) |
| `runInProcessTeammate` | [`src/utils/swarm/inProcessRunner.ts:883`](../../../claude-code-main/src/utils/swarm/inProcessRunner.ts#L883) |
| `runTools` / `runToolUse` | [`src/services/tools/toolOrchestration.ts:19`](../../../claude-code-main/src/services/tools/toolOrchestration.ts#L19) / [`src/services/tools/toolExecution.ts:337`](../../../claude-code-main/src/services/tools/toolExecution.ts#L337) |
| `StreamingToolExecutor` | [`src/services/tools/StreamingToolExecutor.ts:40`](../../../claude-code-main/src/services/tools/StreamingToolExecutor.ts#L40) |
| `getMatchingHooks` | [`src/utils/hooks.ts:1603`](../../../claude-code-main/src/utils/hooks.ts#L1603) |
| `loadPluginManifest` | [`src/utils/plugins/pluginLoader.ts:1147`](../../../claude-code-main/src/utils/plugins/pluginLoader.ts#L1147) |
| `createSkillCommand` | [`src/skills/loadSkillsDir.ts:270`](../../../claude-code-main/src/skills/loadSkillsDir.ts#L270) |
| `initializeLspServerManager` | [`src/services/lsp/manager.ts:145`](../../../claude-code-main/src/services/lsp/manager.ts#L145) |
| `ensureConnectedClient`（MCP） | [`src/services/mcp/client.ts:1688`](../../../claude-code-main/src/services/mcp/client.ts#L1688) |
| `getSettingsForSource` | [`src/utils/settings/settings.ts:309`](../../../claude-code-main/src/utils/settings/settings.ts#L309) |
| `getGlobalConfig` | [`src/utils/config.ts:1044`](../../../claude-code-main/src/utils/config.ts#L1044) |
| `logEvent` | [`src/services/analytics/index.ts:133`](../../../claude-code-main/src/services/analytics/index.ts#L133) |
| `REPL` 组件 | [`src/screens/REPL.tsx:572`](../../../claude-code-main/src/screens/REPL.tsx#L572) |
| `Messages` 组件 | [`src/components/Messages.tsx:741`](../../../claude-code-main/src/components/Messages.tsx#L741) |
| `App` 组件 | [`src/components/App.tsx:19`](../../../claude-code-main/src/components/App.tsx#L19) |
| `getDefaultAppState` | [`src/state/AppStateStore.ts:456`](../../../claude-code-main/src/state/AppStateStore.ts#L456) |
| `useCanUseTool`（`export default`） | [`src/hooks/useCanUseTool.tsx:203`](../../../claude-code-main/src/hooks/useCanUseTool.tsx#L203) |
| `launchRepl` | [`src/replLauncher.tsx:12`](../../../claude-code-main/src/replLauncher.tsx#L12) |
| `wrappedRender`（`export default`） | [`src/ink/root.ts:107`](../../../claude-code-main/src/ink/root.ts#L107) |
| `Ink` 类（`export default`） | [`src/ink/ink.tsx:76`](../../../claude-code-main/src/ink/ink.tsx#L76) |

> 表格中所有行号已用 `grep -n "<符号>" <文件>` 实测。子 Agent **仍须自己再验一遍**（`SLACK` 校验会兜底）。

---

## 五、文档契约（**强制**，所有子 Agent 必须遵守）

### 5.1 目录与文件命名

```
source_learn/claude-code-main/
├── plan/
│   ├── 00-execution-plan.md        # 本文件（总控维护）
│   ├── 01-contract.md              # 流程契约 + handoff 锚点（冻结，总控维护）
│   ├── 02-agent-prompts.md         # 12 个子 Agent 的完整提示词（总控维护）
│   └── 03-run-log.md               # 执行日志：批次、耗时、偏差、修订（总控维护）
└── docs/
    ├── INDEX.md                    # 总索引 + 阅读路径 + 衔接图（总控最后写）
    ├── _audit.md                   # 锚点校验报告（脚本生成）
    ├── verify_anchors.py           # 锚点机械校验脚本（零依赖，总控写）
    └── NN-<topic>.md               # 12 份流程文档，命名严格对应 §三 表格
```

- 文档编号 `NN` 与流程 ID 一一对应，**不允许改号**；新增流程只能占用 13 之后。
- 子 Agent **只写 `docs/` 下自己的那一份文件**，不得改 `plan/`、不得改他人文档。
- 对某个源码目录的追加提问（rules.md 第 2 条），结果一律落到 `docs/` 下的新文件，
  命名 `NN-<topic>.md` 或 `q-<主题>.md`，并在 `INDEX.md` 追加一行。

### 5.2 文档 front-matter（第一行开始，字段一个不能少）

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git              # 本树不是 git 仓库，固定写 no-git
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号名 @ src/xxx.ts:123"
exit_anchor:  "符号名 @ src/yyy.ts:456"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ src/path:行号"
  - peer: FLOW-0Z
    direction: in
    anchor_id: "H-YYY"
    from: "..."
    to:   "符号 @ src/path:行号"

unverifiable: ["依赖版本（无 package.json）", "演化史（无 git）"]
open_questions: ["未查实的写这里，不要猜"]
---
```

### 5.3 文档正文骨架（每份必须齐这 7 节）

1. **一句话总览** —— 用一句话说清这条流程从哪个符号进、到哪个符号出，中间跨了几层。
2. **时序图** —— mermaid `sequenceDiagram` 或 `flowchart`，节点用**真实符号名**，不要写「用户点击」这类空节点当主体。
3. **分阶段正文** —— 每阶段一个 `###`，固定四段式：
   - **做什么**：一段话
   - **关键锚点**：bullet 列表，格式 `` `符号 @ src/path.ts:行号` ``
   - **为什么这么设计**：结合代码里的注释/命名/结构，不要空泛；**无 git 时禁止编造提交意图**
   - **常见误解**：写一条这条流程里最容易被人搞反的点
4. **锚点表** —— 铁律格式，供脚本机械校验，**至少 15 条**：

   ```
   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `query` | `src/query.ts:219` | 主循环生成器入口 |
   ```

   规则：
   - 行号必须是你亲自 `grep -n` 出来的真实行号
   - 符号名必须出现在该行（或相邻一行，脚本允许 ±1）
   - 路径一律相对**仓库根**（即以 `src/` 开头），不带 `./` 前缀，不加 `L` 前缀
   - 至少 3 条来自 `src/` 之外目录不可用（本树只有 `src/`）→ 至少 5 条必须落在**本流程主战场目录**

5. **数据结构与消息形态** —— 本流程里流转的核心类型（如 `Message`、`ToolUseContext`、`PermissionDecision`），
   给类型定义的文件:行号，并说明字段语义。这是「无运行时可验证」下最重要的补偿。
6. **与其他流程的衔接** —— 只允许用 §四 的 anchor_id，逐个说明 from / to，并给 to 的实测行号。
7. **open_questions** —— 查不到的、本树里没有的、需要跨仓库验证的，全部列在这里。禁止用「应该是」「通常」把不确定写成陈述。

### 5.4 质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 会列出失败项 |
| 用推测代替「查不到」 | 必须移入 `open_questions` |
| 引用 GitHub 上同名项目的实现当证据 | 一票否决（本树无 git，无法对齐版本） |
| 把 `feature('XXX')` 包裹的代码当成默认执行路径 | 必须显式标注「受 flag 控制」并给出 flag 名 |
| 自创 handoff anchor | 一票否决 |
| 改动 `plan/` 或他人文档 | 一票否决 |
| 只写某一个目录不写跨模块调用 | 视为未完成（至少 2 个顶层目录之间的调用链） |

### 5.5 契约修订流程

子 Agent 发现契约缺 anchor_id：
1. **不要自创**，在回报里写「需要新 anchor：<建议 id> / <上游>→<下游> / <to 位置>」。
2. 总控汇总后修订 `01-contract.md`，`revision` +1，追加「修订记录」段。
3. 修订同步写进 `03-run-log.md`。

---

## 六、子 Agent 通用约束（每条提示词都会重复一遍）

1. **只读源码，只在 `docs/` 写自己的那一份文件。** 禁止修改源码仓库任何文件，禁止写 `plan/`。
2. **不要尝试运行/build**：本树无 `package.json`、无 `node_modules`、无测试。
   `bun install`、`npx tsc`、`npm test` 一律会失败，**不要浪费轮次**。
   允许的工具：`grep`/`rg`、`read`、`glob`、`wc`、`find`。
3. **行号必须实测**：给每个锚点前先跑 `grep -n` 确认；写完后用
   `python3 ../docs/verify_anchors.py <你的文件>` 自检，要求**失败 0 条**。
4. **大文件用法**：`cli/print.ts`(5594)、`utils/messages.ts`(5512)、`utils/sessionStorage.ts`(5105)、
   `utils/hooks.ts`(5022)、`screens/REPL.tsx`(5005)、`main.tsx`(4683)、`utils/bash/bashParser.ts`(4436)、
   `utils/attachments.ts`(3997)、`services/api/claude.ts`(3419)、`services/mcp/client.ts`(3348)，
   必须先用 `grep -n` 定位再按 offset 读片段，**不要整文件读**。
5. **模块解析规则**（本树特有，务必遵守）：
   - 源码里 import 带 `.js` 后缀是**正常现象**（TS 源码写 `.js`），不是文件不存在。
   - `src/...` 开头的导入是路径别名，等价于 `<repo>/src/...`。
   - `require('./x.js')` 是**延迟加载**（多用于破循环依赖或按 flag 裁剪），标注时写「延迟 require」。
6. **feature flag 口径**：`feature('KAIROS')` 这类调用是 Bun 编译期常量。
   写结论时必须区分三种状态：**无条件执行 / 受 flag 控制 / 仅动态 import 时加载**。
7. **完成标志**：写完后回报给总控一段 ≤200 字的摘要，含：文档路径、锚点条数、
   `unverifiable` 条数、`open_questions` 条数、与契约不符之处（若有）。

---

## 七、执行步骤（总控操作手册）

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| S0 | 摸底：目录体量、版本、可行落点（**已完成**，见 §一） | 本计划 §一/§二/§三/§四 |
| S1 | 冻结 `01-contract.md` 与 `02-agent-prompts.md` | 两份 plan 文档 |
| S2 | 写 `docs/verify_anchors.py`（适配 `src/` 前缀规则） | 校验脚本 |
| S3 | 第 1 批：并发 4 个 Agent（FLOW-01/03/09/12） | 4 份 docs |
| S4 | 总控核对：脚本跑这 4 份，读 handoff，补契约（修订写 `03-run-log.md`） | 核对记录 |
| S5 | 第 2 批：并发 4 个 Agent（FLOW-02/04/06/08） | 4 份 docs |
| S6 | 第 3 批：并发 4 个 Agent（FLOW-05/07/10/11） | 4 份 docs |
| S7 | 总控写 `docs/INDEX.md`（含 mermaid 衔接图与按场景阅读路径） | 总索引 |
| S8 | 全量校验：`verify_anchors.py` 全跑，生成 `_audit.md`；差异项回退给对应 Agent 修 | 校验报告 |
| S9 | 交付：`docs/` 12 份 + INDEX + _audit，按 rules.md 要求汇报 | 最终产出 |

**回退策略**：某 Agent 产出的锚点失败率 > 5%，或跨模块证据缺失（只写一个目录），
总控打回该 Agent 重写对应章节，**不新增 Agent、不拆分**，避免编号漂移。

---

## 八、验收标准

- [ ] `docs/` 下 12 份流程文档齐全，编号与 §三 表格严格一致
- [ ] 每份 front-matter 字段齐全，`source_rev` 均为 `no-git`
- [ ] `verify_anchors.py` 全量通过率 100%（失败项必须修到 0，不接受「另 N 条需人工复核」这种含糊项）
- [ ] 每份至少 15 条锚点，其中 ≥5 条落在该流程的主战场目录
- [ ] 至少 8 条流程（01/03/04/05/07/08/09/12）给出**跨两个以上顶层目录**的调用链
- [ ] 所有 `feature('XXX')` 控制的分支在正文里显式标注，不冒充默认路径
- [ ] `unverifiable` 项集中列出：依赖版本（无 package.json）、演化史（无 git）、构建产物（无 dist）、
      缺失模块（`docs/_missing-modules.md` 列出的 75 项）
- [ ] 涉及缺失模块的结论，一律标注 `inferred` 或进 `open_questions`，不出现「据此推断该功能不存在」
- [ ] `docs/INDEX.md` 含衔接图、按场景阅读路径（「我想懂工具怎么被调用」/「我想加一个工具」…）
- [ ] `plan/03-run-log.md` 记录了批次、每个 Agent 的偏差与契约修订
