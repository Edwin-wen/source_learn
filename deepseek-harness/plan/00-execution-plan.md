# DeepSeek Harness 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/deepseek-harness`
> 版本：`0.2.3-alpha.4`（HEAD `da0d984253`，2026-12-05）
> 运行形态：Cordis 全插件 Agent Harness，Node 24 + TypeScript ESM，pnpm workspace
> 规划时间：2026-12-07　编排方式：1 总控（lead） + 14 流程 Agent
> 产出目录：`source_learn/deepseek-harness/plan`（计划+契约+提示词）与 `source_learn/deepseek-harness/docs`（探索结果）

---

## 一、这个仓库为什么需要 14 条流程

DSH 不是「一个框架 + 一个应用」，而是**一个插件内核 + 五套宿主形态**。它的公开文档已经覆盖了
「怎么用、怎么扩展」，本计划要补的是**代码层面的真实调用链**：一个模型请求从 CLI 进来，经过
插件树、Agent 循环、LLM 适配器、工具执行管道、Session 日志，最后变成 Web UI 上的一行消息，
中间每一跳到底在哪个文件的哪一行。

规划期实测（2026-12-07）：

| 事实 | 数值 | 对切分的影响 |
| --- | --- | --- |
| workspace 包数 | **435** 个 `package.json`（`packages/*/*`、`apps/*`、`vendor/*`、`python/*`、`native/*`） | 不能按包切，必须按流程切 |
| TypeScript/Python 源文件 | **8,355** 个 / **184 万**行（`packages` 占 134 万行） | 任何单个 Agent 都不可能通读 |
| 分组体量第一梯队 | `client/` 20.1 万行（87 包）、`experimental/` 18.5 万行（87 包） | Client 与 Experimental 必须各自独立成流程 |
| 核心运行链 | `core/` 1.7 万行（12 包）、`llm/` 1.6 万行、`session/` 2.4 万行 | 小体量、高中心度 → 单包一条流程 |
| 插件树配置 | 7 份 `cordis.patch.yml`（5 个 profile bundle + web/desktop 变体） | 启动流程必须覆盖「配置文件如何变成插件树」 |
| 测试资产 | 2,591 个 `*.spec.ts`、437 个 `tests/` 目录 | 测试与质量门自成一条流程 |
| 决策记录 | `.agents/notes` **2,932** 份 Markdown（含 `zh`/`i18n` 配对） | 历史设计意图有据可查，但**不能当当前事实** |
| 质量门 | `scripts/` 下 **97** 个 `verify-*.ts`（含 40 个 `.spec.ts`，实现 57 个）；`package.json` 里 **76** 个 `verify-*` 脚本，其中 70 个进 `run-gates` | 改动约束是硬性的，需要单独一条流程；口径必须写清，否则「97/76/70」三个数会被混用 |
| 本机状态 | **无 `node_modules`、无构建产物**，`pnpm` 未安装（只有 corepack） | **不可编译、不可跑测试**；凡涉及运行时行为的结论只能靠读源码 + 文档交叉验证 |

最后一条是本计划最重要的约束：**子树可读但不可执行**。所以证据标准是「源码锚点 + 仓库内文档
互相印证」，而不是「我跑出来了」。凡是只能靠推断的，一律进 `open_questions`。

### 1.1 与 Flutter / AOSP 版计划的差异

`source_learn/flutter` 与 `source_learn/AOSP` 是同一套方法论的先行版本，本计划沿用其骨架
（流程切分 → 冻结锚点 → 文档契约 → 机械校验），但有三处必须改：

| 维度 | Flutter 版 | DSH 版（本计划） |
| --- | --- | --- |
| 语言边界 | Dart ↔ C++（`dart:ui` FFI） | **TS ↔ 宿主（Web/Electron/SDK 进程）↔ 原生插件（Rust/napi）**，跨的是进程与 RPC 边界，不是 FFI |
| 事实来源 | 源码唯一权威 | **源码 + 仓库内文档/Agent Note 双层**：文档解释「为什么」，代码决定「是什么」；两者冲突以代码为准并记入 `conflicts` |
| 可执行性 | 部分可 analyze | **完全不可执行**（无依赖、无构建）；禁止任何 `pnpm`/`vitest`/`tsc` 尝试 |
| 规模 | 12 条流程 / 约 160 万行 | 14 条流程 / 约 184 万行，且包数是 Flutter 的 3 倍以上 |

---

## 二、14 条流程总览

编号即文档号，**不允许改号**。每条流程一个 Agent、一份文档。

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | CLI 启动与 profile 装配 | `flow-boot` | `01-cli-boot-and-profiles.md` | `dsh --profile web` 这行命令如何把 YAML 变成一棵活插件树？ |
| FLOW-02 | Cordis 插件内核 | `flow-cordis` | `02-cordis-kernel.md` | Context/Fiber/Service/effect 的语义是什么，插件如何被挂载与回滚？ |
| FLOW-03 | 一次 Turn 的完整生命周期 | `flow-turn` | `03-agent-turn-lifecycle.md` | 用户一句话进来，turn/step/stream/工具调用如何编排？ |
| FLOW-04 | Session 日志与持久化 | `flow-session` | `04-session-log-and-persistence.md` | 事件如何落盘、如何投影成模型历史、如何 fork/resume？ |
| FLOW-05 | LLM 适配器与流式 | `flow-llm` | `05-llm-adapter-and-streaming.md` | `ctx.llm` 到 DeepSeek HTTP/SSE 的具体链路与重试/取消？ |
| FLOW-06 | 工具注册与执行管道 | `flow-tools` | `06-tool-registry-and-pipeline.md` | 工具如何注册、schema 如何进 prompt、执行前后有哪些关卡？ |
| FLOW-07 | 系统提示词装配 | `flow-prompt` | `07-system-prompt-assembly.md` | 哪些东西进了 prompt、按什么顺序、缓存与压缩如何影响？ |
| FLOW-08 | 能力缝（seam）全景 | `flow-seams` | `08-capability-seams.md` | fs/shell/subprocess/sandbox/lsp/skill/web 等缝的定义-提供-消费三角如何成立？ |
| FLOW-09 | 子代理、团队与工作流 | `flow-delegation` | `09-subagent-team-workflow.md` | subagent 如何创建/续聊、团队任务板、workflow 脚本如何跑？ |
| FLOW-10 | API/BFF、Typert 与 Web 宿主 | `flow-api-host` | `10-api-typert-and-host.md` | 浏览器如何经 RPC 驱动 Host？类型图如何生成？ |
| FLOW-11 | Web Client 渲染 | `flow-client` | `11-web-client-rendering.md` | 事件如何变成聊天节点、UI 插件如何组合、状态存哪？ |
| FLOW-12 | 工具链、扩展与平台集成 | `flow-platform` | `12-tooling-and-platforms.md` | 构建/打包/发布、桌面 Electron、SDK、ACP、MCP、Python 各自如何接入？ |
| FLOW-13 | 权限、审批与沙箱 | `flow-security` | `13-permission-approval-sandbox.md` | 一次危险操作为什么会被拦？三套机制如何叠加？ |
| FLOW-14 | 测试体系与质量门 | `flow-quality` | `14-testing-and-gates.md` | 2,591 个 spec 怎么组织？97 个 verify-* 各自守什么？ |

### 2.1 为什么不是 20 条，也不是 8 条

- **不能再少**：把 FLOW-03/04/05/06 合成一条，文档会突破 1,500 行且跨 4 个包组，anchor 校验
  会变成整仓 grep；把 FLOW-10/11 合并，Host 与 Client 的进程边界会被写糊——而这正是 DSH 最
  独特的架构点（`docs/architecture.md` §Desktop application）。
- **不宜再多**：`packages/util`、`packages/typert` 单体太小（`util` 虽 26 包但全是零依赖小工具），
  单独成篇会产出「包清单」式文档，违反「一条流程要有入口符号和出口符号」的切分原则。
  `experimental/` 87 个包**不单独成流程**——它是「能力试验田」，按 FLOW-12 的一节处理并注明
  「experimental 状态独立于交付」，避免文档随试验代码腐烂。
- **固定 14 条**的另一个原因：14 = 4 批 × 4 并发 - 2，正好在总控可核对的批次内，且编号稳定，
  后续追加只能占用 15+。

### 2.2 批次与依赖（含并行度建议）

```
第 1 批（地基，无依赖，并发 4）
  FLOW-01 CLI 启动与 profile ──┐
  FLOW-02 Cordis 内核          │  01/02 是所有后续流程的公共前提
  FLOW-04 Session 日志         │
  FLOW-14 测试与质量门         ┘  （纯静态，与运行链无耦合，可最早开工）

第 2 批（依赖 01/02 的装配结论）
  FLOW-03 Turn 生命周期   ← FLOW-02(H-CTX-TO-PLUGIN)、FLOW-01(H-BOOT-TO-TREE)
  FLOW-05 LLM 适配器      ← FLOW-03(H-TURN-TO-LLM)
  FLOW-06 工具管道        ← FLOW-02、FLOW-03(H-TURN-TO-TOOL)
  FLOW-08 能力缝全景      ← FLOW-02(H-CTX-TO-SERVICE)

第 3 批（依赖 03/04/06）
  FLOW-07 系统提示词      ← FLOW-06(H-TOOL-TO-PROMPT)、FLOW-04(H-LOG-TO-PROMPT)
  FLOW-09 子代理/团队     ← FLOW-03(H-TURN-TO-SUBAGENT)
  FLOW-13 权限/审批/沙箱  ← FLOW-06(H-TOOL-TO-APPROVAL)、FLOW-08(H-SEAM-TO-SANDBOX)
  FLOW-10 API/Typert/Host ← FLOW-04(H-LOG-TO-RPC)、FLOW-02

第 4 批（依赖全部）
  FLOW-11 Web Client 渲染 ← FLOW-10(H-RPC-TO-CLIENT)、FLOW-03(H-TURN-TO-UI)
  FLOW-12 工具链与平台    ← FLOW-01(H-BOOT-TO-BUNDLE)、FLOW-10
```

**并行度**：同批内最多 4 个子 Agent 同时跑；每批结束总控做一次「锚点复核 + 契约修订」，
再放下一批。14 条流程 4 批跑完，总控核对点 3 个。

---

## 三、冻结的跨流程接口锚点（handoff anchor）

> **子 Agent 只能引用下表的 anchor_id，不得自创。** 发现行号漂移不要改契约，
> 在回报里写「契约行号偏移，实测为 X」，由总控统一修订并在 `03-run-log.md` 留痕。
> 所有行号均为**规划期实测**（2026-12-07，HEAD `da0d984253`），已通过 `docs/verify_anchors.py` 校验。

| anchor_id | 上游 → 下游 | from（上游产出什么） | to（下游从哪接，含实测行号） |
| --- | --- | --- | --- |
| `H-BOOT-TO-TREE` | 01 → 02 | CLI 解析出 profile 与 patch 层，交给 boot | [`boot @ packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353) |
| `H-PROFILE-TO-BUNDLE` | 01 → 12 | profile 声明 bundle 列表，bundle 用 patch 文件插入行 | [`bundlePatchPaths @ packages/boot/app-boot/src/profile.ts:70`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L70) |
| `H-CMD-TO-PROFILE` | 01 → 10 | 命令模式选定 profile（web/sdk/acp…） | [`runProfile @ apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281) |
| `H-CTX-TO-PLUGIN` | 02 → 08 | Context 由 Loader 装载插件，插件向 ctx 贡献服务/事件 | [`Loader @ vendor/loader/src/index.ts:77`](../../../deepseek-harness/vendor/loader/src/index.ts#L77) |
| `H-CTX-TO-SERVICE` | 02 → 08 | `Service` 基类提供 `ctx.<key>` 代理与生命周期 | [`Service @ vendor/cordis/src/service.ts:12`](../../../deepseek-harness/vendor/cordis/src/service.ts#L12) |
| `H-PLUGIN-TO-EFFECT` | 02 → 14 | 注册即 effect，卸载即回收，HMR 依赖该语义 | [`Fiber @ vendor/cordis/src/fiber.ts:214`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L214) |
| `H-TREE-TO-AGENT` | 02 → 03 | 插件树就绪后 `ctx.agents` 可创建/恢复 Agent | [`AgentRegistry @ packages/core/agent/src/index.ts:291`](../../../deepseek-harness/packages/core/agent/src/index.ts#L291) |
| `H-TURN-TO-LLM` | 03 → 05 | 选中模型后进入适配器绑定与流式调用 | [`stream @ packages/llm/llm/src/index.ts:173`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173) |
| `H-TURN-TO-TOOL` | 03 → 06 | 模型返回 tool_call，交给工具管道 | [`ToolExecutionPipeline @ packages/core/tools/src/pipeline.ts:88`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L88) |
| `H-TURN-TO-SUBAGENT` | 03 → 09 | 委派工具在 turn 内创建子代理 | [`SubagentRuntime @ packages/subagent/subagent/src/index.ts:198`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198) |
| `H-TURN-TO-UI` | 03 → 11 | 流式帧与 turn/step 事件是 UI 的输入 | [`ReactLoopAgent @ packages/core/agent-loop/src/agent.ts:111`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111) |
| `H-TOOL-TO-PROMPT` | 06 → 07 | 工具的 schema 参与系统提示词装配 | [`SystemPrompt @ packages/core/system-prompt/src/index.ts:488`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L488) |
| `H-LOG-TO-PROMPT` | 04 → 07 | 模型历史由日志投影而来，含 compaction 摘要 | [`Session @ packages/core/session/src/session.ts:31`](../../../deepseek-harness/packages/core/session/src/session.ts#L31) |
| `H-LOG-TO-RPC` | 04 → 10 | Host 的 Session 控制器把日志投给浏览器 | [`SessionController @ packages/api/session-controller/src/index.ts:82`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82) |
| `H-RPC-TO-CLIENT` | 10 → 11 | 浏览器侧客户端模块完成 RPC 连接后渲染 | [`ClientModuleRegistry @ packages/client/modules/src/index.ts:665`](../../../deepseek-harness/packages/client/modules/src/index.ts#L665) |
| `H-SEAM-TO-SANDBOX` | 08 → 13 | 缝的消费者在 spawn 前包一层沙箱策略 | [`SandboxProvider @ packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) |
| `H-TOOL-TO-APPROVAL` | 06 → 13 | 工具执行前的审批与权限预设关卡 | [`ApprovalService @ packages/interaction/user-approval/src/index.ts:168`](../../../deepseek-harness/packages/interaction/user-approval/src/index.ts#L168) |
| `H-LOG-TO-PERSIST` | 04 → 12 | 会话日志落到 JSONL/SQLite 后端并做格式迁移 | [`JsonlSessionPersistence @ packages/session/session-persistence-jsonl/src/index.ts:347`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347) |

**运行期已实测的补充锚点**（供各 Agent 直接引用，避免重复找行号）

| 符号 | 位置 |
| --- | --- |
| `runCli` | [`apps/cli/src/bin.ts:26`](../../../deepseek-harness/apps/cli/src/bin.ts#L26) |
| `parseDshArgs` | [`apps/cli/src/args.ts:156`](../../../deepseek-harness/apps/cli/src/args.ts#L156) |
| `resolveProfileDir` | [`packages/boot/app-boot/src/profile.ts:194`](../../../deepseek-harness/packages/boot/app-boot/src/profile.ts#L194) |
| `Context` | [`vendor/cordis/src/context.ts:42`](../../../deepseek-harness/vendor/cordis/src/context.ts#L42) |
| `AgentLoop` | [`packages/core/agent-loop/src/index.ts:284`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L284) |
| `ReactLoopInbox` | [`packages/core/agent-loop/src/inbox.ts:138`](../../../deepseek-harness/packages/core/agent-loop/src/inbox.ts#L138) |
| `turn/start` 写入点 | [`packages/core/agent-loop/src/agent.ts:324`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324) |
| `step/start` 写入点 | [`packages/core/agent-loop/src/agent.ts:348`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L348) |
| `agent/pre-step` 派发点 | [`packages/core/agent-loop/src/agent.ts:299`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L299) |
| `agent/request` 派发点 | [`packages/core/agent-loop/src/agent.ts:613`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L613) |
| `turn/end` 写入点 | [`packages/core/agent-loop/src/agent.ts:410`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410) |
| `'llm/stream'` waterfall 声明 | [`packages/llm/llm/src/index.ts:78`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L78) |
| `LlmAdapter` | [`packages/llm/llm/src/index.ts:190`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L190) |
| `LlmRuntime` | [`packages/llm/llm/src/index.ts:336`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L336) |
| `DeepSeekAdapter` | [`packages/llm/llm-deepseek/src/adapter.ts:22`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L22) |
| `PreparedAdapterCall` | [`packages/llm/llm/src/index.ts:177`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L177) |
| `ToolsService` | [`packages/core/tools/src/index.ts:113`](../../../deepseek-harness/packages/core/tools/src/index.ts#L113) |
| `ToolRegistry.register` | [`packages/core/tools/src/registry.ts:23`](../../../deepseek-harness/packages/core/tools/src/registry.ts#L23) |
| `tools/pre-execute` 派发点 | [`packages/core/tools/src/pipeline.ts:315`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L315) |
| `tools/post-execute` 派发点 | [`packages/core/tools/src/pipeline.ts:624`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L624) |
| `Session.append` | [`packages/core/session/src/session.ts:131`](../../../deepseek-harness/packages/core/session/src/session.ts#L131) |
| `Session` 实现 | [`packages/core/session-store/src/index.ts:208`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L208) |
| `SessionStore` | [`packages/core/session-store/src/index.ts:593`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L593) |
| `SessionProjectionRegistry` | [`packages/session/session-projection/src/index.ts:291`](../../../deepseek-harness/packages/session/session-projection/src/index.ts#L291) |
| `sectionAdmissionsDefinition` | [`packages/core/system-prompt/src/projection.ts:67`](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L67) |
| `FileSystem` | [`packages/fs/fs/src/index.ts:115`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L115) |
| `ShellExecutor` | [`packages/shell/shell/src/index.ts:64`](../../../deepseek-harness/packages/shell/shell/src/index.ts#L64) |
| `LocalBashExecutor` | [`packages/shell/bash-local/src/index.ts:97`](../../../deepseek-harness/packages/shell/bash-local/src/index.ts#L97) |
| `SubprocessRuntime` | [`packages/subprocess/subprocess/src/index.ts:124`](../../../deepseek-harness/packages/subprocess/subprocess/src/index.ts#L124) |
| `WorkflowEngine` | [`packages/workflow/workflow/src/index.ts:163`](../../../deepseek-harness/packages/workflow/workflow/src/index.ts#L163) |
| `SkillRegistry` | [`packages/skill/skill/src/index.ts:365`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L365) |
| `Lsp` | [`packages/lsp/lsp/src/index.ts:93`](../../../deepseek-harness/packages/lsp/lsp/src/index.ts#L93) |
| `TerminalSessionService` | [`packages/terminal/terminal/src/index.ts:87`](../../../deepseek-harness/packages/terminal/terminal/src/index.ts#L87) |
| `TeamService` | [`packages/team/agent-team/src/index.ts:46`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L46) |
| `GoalService` | [`packages/goal/goal/src/index.ts:237`](../../../deepseek-harness/packages/goal/goal/src/index.ts#L237) |
| `ScheduleService` | [`packages/schedule/schedule/src/index.ts:230`](../../../deepseek-harness/packages/schedule/schedule/src/index.ts#L230) |
| `CommandRuntime` | [`packages/interaction/commands/src/index.ts:263`](../../../deepseek-harness/packages/interaction/commands/src/index.ts#L263) |
| `PermissionPresetService` | [`packages/interaction/permission-presets/src/index.ts:198`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L198) |
| `LocalSandboxProvider` | [`packages/sandbox/sandbox-local/src/index.ts:271`](../../../deepseek-harness/packages/sandbox/sandbox-local/src/index.ts#L271) |
| `TypertGatewayService` | [`packages/api/gateway/src/index.ts:220`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L220) |
| `McpServerManager` | [`packages/mcp/mcp-manager/src/index.ts:84`](../../../deepseek-harness/packages/mcp/mcp-manager/src/index.ts#L84) |
| `McpClientHost` | [`packages/mcp/mcp-client/src/host.ts:44`](../../../deepseek-harness/packages/mcp/mcp-client/src/host.ts#L44) |
| `AgentPresetRegistry` | [`packages/preset/agent-preset-registry/src/index.ts:53`](../../../deepseek-harness/packages/preset/agent-preset-registry/src/index.ts#L53) |
| `PluginManager` | [`packages/boot/plugin-manager/src/index.ts:327`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L327) |
| `DynamicCordisRunnerService` | [`packages/extensions/cordis-host-runner/src/index.ts:147`](../../../deepseek-harness/packages/extensions/cordis-host-runner/src/index.ts#L147) |
| `WebServer` | [`packages/host/webserver/src/index.ts:432`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L432) |
| `HarnessSdkJsonRpcServer` | [`packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142) |
| `apply`（ACP 插件入口） | [`packages/acp/acp/src/index.ts:96`](../../../deepseek-harness/packages/acp/acp/src/index.ts#L96) |
| `SshConnection` | [`packages/ssh/ssh/src/index.ts:59`](../../../deepseek-harness/packages/ssh/ssh/src/index.ts#L59) |
| `AppWebEntry` | [`packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23) |
| `ConversationNodeDefinition` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:214`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L214) |
| `ConversationEventRegistry` | [`packages/client/ui-conversation/src/client/conversation/event-registry.ts:13`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L13) |
| `gate` 类型定义 | [`scripts/run-gates.ts:50`](../../../deepseek-harness/scripts/run-gates.ts#L50) |

> **注意**：`packages/llm/llm/src/index.ts` 等文件在后续提交中行号会漂移。校验脚本按
> 「锚点行 ±1 窗口内出现符号名」判定，能容忍小幅漂移；`>1` 行漂移会被判 FAIL 并要求复核。

---

## 四、文档契约（**强制**，所有子 Agent 必须遵守）

### 4.1 目录与文件命名

```
source_learn/deepseek-harness/
├── plan/
│   ├── 00-execution-plan.md        # 本文件（总控维护）
│   ├── 01-contract.md              # 流程契约 + 锚点（冻结，总控维护）
│   ├── 02-agent-prompts.md         # 14 个子 Agent 的完整提示词（总控维护）
│   └── 03-run-log.md               # 执行日志：批次、偏差、契约修订（执行期产生）
└── docs/
    ├── INDEX.md                    # 总索引 + 阅读路径 + 衔接图（总控在全部完成后写）
    ├── _audit.md                   # 锚点校验报告（脚本生成）
    ├── verify_anchors.py           # 锚点机械校验脚本（零依赖，已写好）
    └── NN-<topic>.md               # 14 份流程文档，命名严格对应 §2 表格
```

- `NN` 与流程 ID 一一对应，禁止改号；新增流程只能占用 15 之后。
- 子 Agent **只写 `docs/` 下自己的那一份文件**，不得改 `plan/`、不得改他人文档。
- rules.md 第 2 条的「对某个源码目录的追加提问」→ 结果落到 `docs/q-<主题>.md`，
  并在 `INDEX.md` 追加一行；同样适用于「补一章」「深挖某模块」这类追问。

### 4.2 文档 front-matter（第一行开始，字段一个不能少）

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253          # 必须与实测 HEAD 前 10 位一致
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "`runCli` @ apps/cli/src/bin.ts:26"
exit_anchor:  "`boot` @ packages/boot/app-boot/src/index.ts:1353"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "`符号` @ 路径:行号"
  - peer: FLOW-0Z
    direction: in
    anchor_id: "H-YYY"
    from: "..."
    to:   "`符号` @ 路径:行号"

unverifiable: ["运行时行为（本树无 node_modules，不可执行）", "..."]
conflicts: []                   # 文档说 A、代码实为 B 的地方，模板见 §4.5
open_questions: ["未查实的写这里，不要猜"]
---
```

### 4.3 正文骨架（每份必须齐这几节）

1. **一句话总览** —— 一段话说清这条流程从哪个符号到哪个符号。
2. **时序图** —— mermaid `sequenceDiagram`（跨进程用 `participant` 分列）或 `flowchart`，
   节点必须是**真实符号名**，不得用「某模块」这类模糊指代。
3. **分阶段正文** —— 每阶段四段式：做什么 / 关键代码锚点 / 为什么这么设计（引 Agent Note
   或 README 原文，给出路径）/ 常见误解。
4. **锚点表** —— 铁律格式，供脚本机械校验：

   ```
   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `ReactLoopAgent` | `packages/core/agent-loop/src/agent.ts:111` | turn 状态机实现 |
   ```

   **行号规则**：必须是 `grep -n` 实测得到的行号；符号名必须出现在该行 ±1 内。
   只写「大概在这个文件」的一律不合格。
5. **进程/语言边界说明**（跨 Host/Client/进程的流程必写，FLOW-10/11/12 尤其）——
   两侧符号成对给出，并注明边界类型（HTTP、Node IPC、JSON-RPC、stdio、stdin/stdout）。
6. **与其他流程的衔接** —— 只允许用 §3 的 anchor_id。
7. **open_questions** —— 查不到就写这里，**禁止用「应该是/通常/大概率」补齐**。

### 4.4 质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 列出失败项 |
| 用推测代替「查不到」 | 必须移入 `open_questions` |
| 把 Agent Note/README 当当前事实而不核对代码 | 视为未完成；冲突要写进 `conflicts` |
| 自创 handoff anchor | 一票否决 |
| 改动 `plan/` 或他人文档 | 一票否决 |
| 尝试 `pnpm install` / `pnpm test` / `tsc` / 启动 `dsh` | 一票否决（本树无依赖，必失败且污染工作区） |
| 修改源码仓任何文件 | 一票否决 |
| 只写「有哪些包」不写「谁调谁」 | 视为未完成（这是包清单，不是流程文档） |

### 4.5 `conflicts` 条目模板

文档与代码不一致时，**不改文档结论、不改源码**，按下列格式记录：

```yaml
conflicts:
  - claim: "docs/architecture.md 说 X 由 Y 负责"
    doc: "docs/architecture.md:120"
    code: "`符号` @ 路径:行号"
    resolution: "以代码为准；文档滞后，属于 FLOW-07 的观察项"
```

---

## 五、子 Agent 通用约束（每条提示词都会重复一遍）

1. **只读源码，只写自己那一份 `docs/NN-*.md`。** 不得 `git checkout/commit/stash/clean`，
   不得修改源码仓任何文件，不得创建源码仓内文件（临时文件也不行——用 `/tmp` 且用完删除）。
2. **不执行**：本树无 `node_modules`、无构建产物，`pnpm` 未安装（只有 corepack）。
   禁止 `pnpm install`/`pnpm test`/`tsc`/`vitest`/`node` 跑仓库代码。可用：
   `grep`/`rg`、读文件、`git log`、`git show`、`git blame`、`python3 docs/verify_anchors.py`。
3. **行号必须实测**：给每个锚点前先 `grep -n` 确认；写完后跑
   `python3 ../docs/verify_anchors.py NN-*.md` 自检，必须 0 失败。
4. **大文件用法**：`packages/core/agent-loop/src/index.ts`(861 行)、`agent.ts`(727 行)、
   `packages/core/tools/src/pipeline.ts`(919 行)、`packages/boot/app-boot/src/index.ts`(1420 行)、
   `packages/core/session-store/src/index.ts`(593 行起) 等，必须先 `grep -n` 定位再按 offset 读片段，
   **不要整文件读**，更不要整包遍历。
5. **版本口径**：所有结论以 HEAD `da0d984253` 为准。引用历史设计意图时用
   `.agents/notes/implemented/**` 并在正文注明「设计意图出处」，但**必须回到代码验证**。
6. **`experimental/` 的处理**：可以引用，但必须标注「experimental，状态独立于交付」，
   不得把试验代码写成主线行为。
7. **完成标志**：写完后回报总控 ≤200 字摘要，含：文档路径、锚点数、
   `unverifiable` / `conflicts` / `open_questions` 各几条、与契约不符之处（若有）。

---

## 六、执行步骤（总控操作手册）

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| S0 | 摸底：规模、版本、可执行性、锚点实测（**已完成**，见 §一/§三） | 本计划 §一~§三 |
| S1 | 冻结 `01-contract.md` 与 `02-agent-prompts.md`（**本步骤即本次交付**） | 两份 plan 文档 |
| S2 | 校验器就绪：`docs/verify_anchors.py` 已写好，并对 `plan/` 内引用跑一次 | 校验通过 |
| S3 | 第 1 批：并发 4 个 Agent（FLOW-01/02/04/14） | 4 份 docs |
| S4 | 总控核对：脚本跑这 4 份 + 读 handoff + 补契约（修订写 `03-run-log.md`） | 核对记录 |
| S5 | 第 2 批：并发 4 个（FLOW-03/05/06/08） | 4 份 docs |
| S6 | 第 3 批：并发 4 个（FLOW-07/09/10/13） | 4 份 docs |
| S7 | 第 4 批：并发 2 个（FLOW-11/12）+ 总控并行写 `INDEX.md` 骨架 | 2 份 docs |
| S8 | 全量校验：`verify_anchors.py` 全跑，生成 `_audit.md`；差异项打回对应 Agent | 校验报告 |
| S9 | 交付：`docs/` 14 份 + INDEX + _audit，按 rules.md 汇报 | 最终产出 |

**回退策略**：单个 Agent 锚点失败率 > 5%、或缺少跨边界证据、或写成包清单 →
总控**打回该 Agent 重写对应章节**，不新增 Agent、不拆分编号，避免编号漂移。

---

## 七、验收标准

- [ ] `docs/` 下 14 份流程文档齐全，编号与 §2 表格严格一致
- [ ] 每份 front-matter 字段齐全，`source_rev` 均为 `da0d984253`
- [ ] `verify_anchors.py` 全量通过率 **100%**（失败项必须修到 0，不接受「另 N 条需人工复核」）
- [ ] 至少 6 条流程（03/04/05/06/10/11）同时给出流程两端锚点与边界类型
- [ ] `unverifiable` 项全部显式列出，且**集中在运行时可执行性**（无依赖/无构建）而非「懒得查」
- [ ] `conflicts` 项均已核对代码，并写明以谁为准
- [ ] `docs/INDEX.md` 含 mermaid 衔接图与按场景阅读路径
      （如「我想懂一个请求怎么走完」「我想加一个工具」「我想改 Web UI」）
- [ ] `plan/03-run-log.md` 记录批次、每个 Agent 的偏差与契约修订
- [ ] 全程未修改源码仓、未尝试安装依赖或执行构建
