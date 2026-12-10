---
doc_id: CONTRACT
title: DeepSeek Harness 源码探索流程契约
owner: lead
status: frozen                    # frozen | revised
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
frozen_at: 2026-12-07
revision: 1
---

# 流程梳理契约（01-contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订必须在本文件末尾追加「修订记录」并在
> `03-run-log.md` 留痕。行号基准：HEAD `da0d984253`（2026-12-05），已用
> `docs/verify_anchors.py` 校验。

---

## 一、14 条流程的边界（scope_in / scope_out）

每条流程给出：**入口符号（entry_anchor）**、**出口符号（exit_anchor）**、**必须覆盖的代码区**、
**明确排除区**。子 Agent 的文档范围以本节为准，超出即视为越界。

### FLOW-01 CLI 启动与 profile 装配（`flow-boot` → `01-cli-boot-and-profiles.md`）

- **scope_in**：`apps/cli/src/bin.ts` 的命令分发（profile / plugin / dump-config / dump-config-schema）
  → `apps/cli/src/args.ts` 参数解析 → `apps/cli/src/profile-boot.ts` 装配 → `@deepseek-ai/dsh-app-boot`
  的 profile 解析、bundle 链接、patch 层叠（`profile.ts`、`profile-resolution/*`）→ `boot()` 挂载
  `Loader` → 五套 profile（web / headless / sdk / sdk-minimal / acp）+ desktop profile 的差异 →
  `~/.dsh` 目录、`cordis.patch.yml` 层序、`--dump-config` 的诊断价值。
- **scope_out**：插件内部行为（FLOW-02）、各能力的具体实现（FLOW-05~09）、桌面 Electron 外壳（FLOW-12）。
- **entry_anchor**：[`runCli @ apps/cli/src/bin.ts:26`](../../../deepseek-harness/apps/cli/src/bin.ts#L26)
- **exit_anchor**：[`boot @ packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353)
- **必答问题**：一个 YAML 行（`id` + `config`）何时真正变成 `ctx.plugin(...)` 调用？patch 的
  「按 id 整体替换 config、或插入新行」在代码里的确切位置？profile 之间除了 bundle 列表还差什么？

### FLOW-02 Cordis 插件内核（`flow-cordis` → `02-cordis-kernel.md`）

- **scope_in**：`vendor/cordis`（Context / Fiber / Service / RegistryService / events）与
  `vendor/loader`（Loader / EntryTree）的协作 → 服务提供与注入（`ctx.<key>` 代理 vs `ctx.get`）
  → `agents` 作用域与 `ctx.effect`/`ctx.on` 的可回滚注册 → fiber 的 reload/dispose 生命周期
  → HMR（`packages/boot/hmr`）如何借此实现热重载 → 插件导出形态约束（默认导出 service 类 vs
  具名导出 `name`/`inject`/`Config`/`apply`）在 Loader 侧的实现依据。
- **scope_out**：DSH 具体业务服务（FLOW-03+）、前端 Cordis（FLOW-11 只提一句）。
- **entry_anchor**：[`Context @ vendor/cordis/src/context.ts:42`](../../../deepseek-harness/vendor/cordis/src/context.ts#L42)
- **exit_anchor**：[`Loader @ vendor/loader/src/index.ts:77`](../../../deepseek-harness/vendor/loader/src/index.ts#L77)
- **必答问题**：为什么「注册即 effect」是硬约束（卸载时谁来回收？）？waterfall 监听器不调 `next()`
  会怎样？一个服务被别的插件 `inject` 后，提供者先卸载会发生什么？

### FLOW-03 一次 Turn 的完整生命周期（`flow-turn` → `03-agent-turn-lifecycle.md`）

- **scope_in**：`AgentRegistry.create/resume` → `AgentLoop`（`packages/core/agent-loop/src/index.ts`）
  → `ReactLoopAgent`（`agent.ts`）的 turn/step 状态机：`turn/start` → claim 输入 →
  `agent/pre-step` → `step/start` → `agent/request` → 准备适配器 → 写 `user/message` →
  `llm/stream` → `agent/assistant-stream` 帧 → `assistant/message`/`assistant/attempt` →
  `tool/call*` → `step/end` → `agent/turn-stopping` → `turn/end`；inbox（`inbox.ts`）的排队与
  claim 语义；取消与重试；`agent/*` 事件族各自的可拦截点。
- **scope_out**：LLM 协议细节（FLOW-05）、工具执行内部（FLOW-06）、提示词装配（FLOW-07）、
  UI 渲染（FLOW-11）。
- **entry_anchor**：[`ReactLoopAgent @ packages/core/agent-loop/src/agent.ts:111`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111)
- **exit_anchor**：`turn/end` 写入点 — [`packages/core/agent-loop/src/agent.ts:410`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410)
- **必答问题**：一次 turn 里 `step` 的边界到底由什么决定（工具欠一次请求？新输入到达？）
  被 reject 的 claim 为什么仍已落 `turn/start`，随后落 `turn/end`？取消时 claim 如何归还？
- **执行顺序（实测，勿按定义顺序推断）**：`turn/start` @ [`packages/core/agent-loop/src/agent.ts:324`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324)
  在 `while` 循环之外**最先**落盘；claim 与 `agent/pre-step` 在循环体内（`:335` → `:286`）。

### FLOW-04 Session 日志与持久化（`flow-session` → `04-session-log-and-persistence.md`）

- **scope_in**：`Session` 接口（`packages/core/session/src/session.ts`）与 `SessionStore` 实现
  （`packages/core/session-store/src/index.ts`）→ append-only 日志、seq 校验、repair →
  `SessionEventMap` 与 durable/live 事件的边界 → 投影缝 `ctx.sessionProjections`
  （`packages/session/session-projection`）→ 从日志投影模型历史 → fork/resume/相邻迁移链
  （`session-format-v0-to-v1` … `v3-to-v4`、`SESSION_FORMAT_VERSION`）→ JSONL/SQLite 后端、
  zstd、代际选择与「已提交代际永不改写」→ 标题、统计、导出、检索（`session-query`）。
- **scope_out**：prompt 组装细节（FLOW-07）、RPC 传输（FLOW-10）、UI 展示（FLOW-11）。
- **entry_anchor**：[`Session @ packages/core/session/src/session.ts:31`](../../../deepseek-harness/packages/core/session/src/session.ts#L31)
- **exit_anchor**：[`JsonlSessionPersistence @ packages/session/session-persistence-jsonl/src/index.ts:347`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347)
- **必答问题**：「模型可见 ⟺ 已记录」在代码里靠什么保证？一条 `assistant/attempt` 与
  `assistant/message` 的分叉点在哪？读 open 与写 open 的代际处理差别？

### FLOW-05 LLM 适配器与流式（`flow-llm` → `05-llm-adapter-and-streaming.md`）

- **scope_in**：`LlmRuntime`（缝）与 `LlmAdapter`（提供者基类）→ `prepareCall` 绑定与
  `PreparedAdapterCall` 的「冻结身份」→ `llm/stream` waterfall → `DeepSeekAdapter` 的 HTTP/SSE
  具体实现（`transport.ts`、`sse.ts`、`serialize.ts`、`messages-api.ts`）→ 模型目录/能力元数据
  与模型选择 → 重试（`llm-retry`）、token 计量（`token-meter`）、图片与文件附件 →
  `llm/stream` 消费者（loop）拿到的 `StreamChunk` 词汇。
- **scope_out**：prompt 内容（FLOW-07）、工具调用语义（FLOW-06）、账号鉴权细节（FLOW-13 只提边界）。
- **entry_anchor**：[`stream @ packages/llm/llm/src/index.ts:173`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173)
- **exit_anchor**：[`DeepSeekAdapter @ packages/llm/llm-deepseek/src/adapter.ts:22`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L22)
- **必答问题**：一次请求的 system/user/assistant 消息在哪一层被最终定型？SSE 分片如何变成
  `StreamChunk`？取消在 HTTP 层如何体现？重试为什么不会重放已提交的 system 与 user？

### FLOW-06 工具注册与执行管道（`flow-tools` → `06-tool-registry-and-pipeline.md`）

- **scope_in**：`ToolsService`/`ToolRegistry` 的注册与作用域（`scopeTarget`）→ 工具定义的
  schema 与呈现元数据 → `ToolExecutionPipeline`：`tools/pre-execute` → 审批 → guard →
  `tools/execute` → `tools/post-execute` → 结果最终化 → 批量执行与 `tool/call`/`tool/result`
  事件 → 错误码与 `HarnessError` → 溢出/裁剪（`packages/spill`）→ 原生 vs PTC 两套注册面
  （`tool-registry-native` / `tool-registry-ptc`）→ 至少 3 个具体工具（bash / fs / str-replace-editor）
  的完整实现路径作为样板。
- **scope_out**：seam provider 内部（FLOW-08）、审批策略细节（FLOW-13）、prompt 装配（FLOW-07）。
- **entry_anchor**：[`ToolsService @ packages/core/tools/src/index.ts:113`](../../../deepseek-harness/packages/core/tools/src/index.ts#L113)
- **exit_anchor**：`tools/post-execute` 派发点 — [`packages/core/tools/src/pipeline.ts:624`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L624)
- **必答问题**：一个工具从 `register()` 到出现在 prompt 里、再到被模型调用，经过哪些转换？
  「执行前拒绝」与「执行后失败」在事件序列与日志上的差别？guard 与 approval 谁先谁后？

### FLOW-07 系统提示词装配（`flow-prompt` → `07-system-prompt-assembly.md`）

- **scope_in**：`SystemPrompt` 服务 → prompt section 的注册与排序 → 每次 request 的 system
  快照与 `systemUpdates()` 增量 → 工具 schema 如何并入 → 运行时上下文（时间、工作目录、引用）
  → compaction 摘要如何替换或清理已提交的 system 增量 → 缓存影响（哪些前缀稳定）。
- **scope_out**：模型历史投影（FLOW-04）、各 section 的业务实现（FLOW-08 各 seam）。
  **注意：workspace AGENTS.md 与 skills 清单不属于本流程的 system 段**——它们是 `agent/pre-step`
  监听器产出的 **user 角色** 消息，本流程只需说明「它们不走 system」及其衔接点。
- **entry_anchor**：[`SystemPrompt @ packages/core/system-prompt/src/index.ts:488`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L488)
- **exit_anchor**：[`sectionAdmissionsDefinition @ packages/core/system-prompt/src/projection.ts:67`](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L67)
- **必答问题**：一个 section 从注册到出现在请求体里经历哪几次合并？压缩后为什么要重建 system
  head？哪些内容会破坏前缀缓存？

### FLOW-08 能力缝（seam）全景（`flow-seams` → `08-capability-seams.md`）

- **scope_in**：先给出「缝 = Service Definition + Service Provider + Consumer」的判定法，然后
  逐缝核对至少 8 条：`fs`（FileSystem / LocalFileSystem / SandboxedFileSystem / tool-fs）、
  `shell`（ShellExecutor / LocalBashExecutor / tool-bash）、`subprocess`（SubprocessRuntime）、
  `sandbox`（SandboxProvider / 各后端）、`lsp`、`skill`、`web`、`ssh`、`terminal`、`jobs`、
  `compaction`、`workflow`、`spill`、`storage`。每条缝给出：定义位置、至少一个提供者、至少一个
  消费者、交换提供者时哪些能力会一起移动。
- **scope_out**：单个 seam 的实现细节深度（那条缝归它自己的流程，如 FLOW-13 之于 sandbox）。
- **entry_anchor**：[`FileSystem @ packages/fs/fs/src/index.ts:115`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L115)
- **exit_anchor**：[`SkillRegistry @ packages/skill/skill/src/index.ts:365`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L365)
- **必答问题**：为什么「换一个 fs provider」会让 bash、PTY、LSP 一起搬家？哪些包同时扮演三个角色
  （违例风险在哪）？`ctx.get(name)` 与 `ctx.<key>` 的区别在拓扑上的后果？

### FLOW-09 子代理、团队与工作流（`flow-delegation` → `09-subagent-team-workflow.md`）

- **scope_in**：`SubagentRuntime` 与 provider 注册（`subagent-spawn-in-process`、
  `subagent-fork-in-process`、`subagent-dsh-sdk`、`subagent-claude-code`、`subagent-codex`、
  `subagent-acp`）→ `tool-subagent` / `tool-subagent-control` 的模型面 → activation 树与命名 →
  inbox 等待与 `send_message` 语义 → Agent Teams 任务板（`TeamService`）→ Workflow 缝
  （`WorkflowEngine` / `workflow-ptc` / `tool-workflow`）脚本编排 → 与主 turn 的并发/取消关系。
- **scope_out**：子代理内部跑的是同一套 FLOW-03（不要重复写 loop）、SDK 传输细节（FLOW-10）。
- **entry_anchor**：[`SubagentRuntime @ packages/subagent/subagent/src/index.ts:198`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198)
- **exit_anchor**：[`TeamService @ packages/team/agent-team/src/index.ts:46`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L46)
- **必答问题**：子代理的「续聊」靠什么维持（同 session？同进程？）？fork 与 spawn 的差别？
  工作流脚本里 `agent()` 调用与直接 subagent 的差别？取消父 turn 时子代理怎么收尾？

### FLOW-10 API/BFF、Typert 与 Web 宿主（`flow-api-host` → `10-api-typert-and-host.md`）

- **scope_in**：`WebServer`（`packages/host/webserver`）与客户端握手 → `TypertGatewayService`
  的 RPC 面 → `packages/api/*` 各控制器（session / settings / workspace / terminal / job）→
  Typert 类型图生成、加载与运行时注册（`packages/typert` 四个包）→ 认证（token / desktop）→
  静态资源与 boot 注入（`window.__DSH_BOOT__`）→ 远程访问与设备/工作区模型 →
  桌面宿主（Electron Node 模式）与 Web 的差异（只在此处给边界，细节在 FLOW-12）。
- **scope_out**：浏览器侧 DOM 渲染（FLOW-11）、具体控制器业务规则（归各自流程）。
- **entry_anchor**：[`TypertGatewayService @ packages/api/gateway/src/index.ts:220`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L220)
- **exit_anchor**：[`WebServer @ packages/host/webserver/src/index.ts:432`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L432)
- **必答问题**：一个前端方法调用如何变成 Host 上的 JS 调用（类型图何时校验）？流式事件走哪条
  通道、和请求-响应 RPC 如何区分？桌面与浏览器在 boot 注入上的差别？

### FLOW-11 Web Client 渲染（`flow-client` → `11-web-client-rendering.md`）

- **scope_in**：`apps/web/src/main.ts` → `AppWebEntry`（`packages/client/web`）→
  `ClientModuleRegistry` 与客户端插件加载/HMR → 连接层（`client/connection`、
  `client/remote-connection`）→ 会话事件如何变成聊天节点（`ConversationNodeDefinition`、
  `ConversationEventRegistry`）→ `ui-chat`/`ui-conversation`/`ui-tool` 的组合关系 → 槽位
  （slots）与响应式（`ui-responsive`）→ 本地化（`client/locale` 字典与 `verify-client-ui-i18n`）
  → 状态存储与重放（刷新后如何恢复）。
- **scope_out**：Host 侧 RPC（FLOW-10）、design token 细节（只列入口）。
- **entry_anchor**：[`AppWebEntry @ packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23)
- **exit_anchor**：[`ConversationNodeDefinition @ packages/client/ui-conversation/src/client/contract/conversation.ts:214`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L214)
- **必答问题**：一个 `tool/result` 事件怎么找到自己的 renderer？UI 插件之间的依赖通过什么声明？
  刷新后靠重放还是靠快照恢复会话？

### FLOW-12 工具链、扩展与平台集成（`flow-platform` → `12-tooling-and-platforms.md`）

- **scope_in**：构建体系（`tsdown.config.ts`、`build:artifacts`/`build:check`、tsconfig 的
  host/client 面切分）→ 发布与 rescope（`docs/rescope.md`、`vendor` 策略、`scripts/` 中发布类脚本）
  → 插件与 bundle 的安装/管理/市场（`plugin-manager`、`plugin-market`、`DynamicCordisRunnerService`）
  → 桌面应用（`apps/desktop`、`apps/desktop-host`，Electron + Node IPC + 打包签名）→
  SDK（`packages/sdk/*`、`HarnessSdkJsonRpcServer`、Python SDK 与 runtime wheel）→
  ACP（`packages/acp`）→ MCP（`mcp-client`/`mcp-manager`/`mcp-resources`）→ 原生插件
  （`native/system`）→ `benchmarks/` 与 `snapshots/` 的作用 → `experimental/` 的定位与状态政策。
- **scope_out**：启动时的 profile 装配（FLOW-01）、运行时 RPC（FLOW-10）。
- **entry_anchor**：[`PluginManager @ packages/boot/plugin-manager/src/index.ts:327`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L327)
- **exit_anchor**：[`HarnessSdkJsonRpcServer @ packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142)
- **必答问题**：一次 `dsh plugin add` 改了磁盘上哪些文件、动了哪个 profile？桌面版为什么不复用
  CLI 的 packages？SDK 与 ACP 分别是给谁用的、边界在哪？MCP 工具如何长成原生工具？

### FLOW-13 权限、审批与沙箱（`flow-security` → `13-permission-approval-sandbox.md`）

- **scope_in**：`PermissionPresetService`（权限预设）→ `ApprovalService`（人工审批，含
  action-cards 与 ask-user）→ 工具管道中的关卡顺序 → `SandboxProvider` 各后端
  （`sandbox-local`、`bash-sandbox`、`sandbox-windows-acl`、`sandbox-ssh`）与
  `SandboxPolicyService` → 文件写根与工作目录（`working-directory`）→ 凭据与鉴权
  （`credentials`、`account`、`authorization`）→ 网络/远程访问策略（`remote-access`、
  `remote-policy`）→ 「配置不了就失败」的 loud-failure 落点。
- **scope_out**：seam 全景（FLOW-08）、工具管道主体（FLOW-06）。
- **entry_anchor**：[`PermissionPresetService @ packages/interaction/permission-presets/src/index.ts:198`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L198)
- **exit_anchor**：[`SandboxProvider @ packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209)
- **必答问题**：一次 `bash` 调用要过几道关卡、顺序如何？预设与审批谁是策略谁是执行？
  沙箱是如何包住 argv 的（在哪一层 wrap）？哪些策略是「安全不变量」因此不可配置？

### FLOW-14 测试体系与质量门（`flow-quality` → `14-testing-and-gates.md`）

- **scope_in**：测试分层与配置（`vitest.config.ts`、`vitest.e2e.config.ts`、
  `vitest.snapshot.config.ts`、`vitest.web.config.ts`、`vitest.bench.config.ts`）→ 覆盖率门槛
  （per-file 100%、`scripts/coverage-partitions.ts`）→ test-support 的 testkit 与 REAL-composition
  要求 → snapshots/（session / sdk / web / acp）回放机制 → `scripts/run-gates.ts` 的 gate 模型与
  97 个 `verify-*.ts` 的分类（文档、类型、架构、i18n、包契约、发布）→ `doc-sync`/`test:docs`/
  `hygiene`/`duplication` → 并发与 flake 约束（端口/路径/子进程所有权）→ CI 与本地分工
  （为什么本地不跑全量）。
- **scope_out**：被测功能的业务语义（归各流程）、CI 平台配置内部。
- **entry_anchor**：[`gate @ scripts/run-gates.ts:50`](../../../deepseek-harness/scripts/run-gates.ts#L50)
- **exit_anchor**：[`defineConfig @ vitest.config.ts:262`](../../../deepseek-harness/vitest.config.ts#L262)
- **必答问题**：改一处 `packages/` 代码，最小可信验证集是什么？哪 3 个门最容易被打回？
  为什么 `test:coverage` 而不是 `test` 才是 CI 门槛？

---

## 二、冻结的跨流程接口锚点

见 `00-execution-plan.md` §3（同一张表，此处不重复，以该表为准）。
**补充规则**：子 Agent 若发现某 handoff 的 `to` 行号失效，**不要自行改契约**，
在回报中标注「契约行号偏移，实测为 X」，由总控统一修订。

---

## 三、文档 front-matter 与正文骨架

见 `00-execution-plan.md` §4.2 / §4.3 / §4.4 / §4.5。三者效力等同本契约。

---

## 四、路径书写规范（DSH 特有，必须遵守）

1. **一律相对 `source_root`**：`packages/core/agent-loop/src/agent.ts`、
   `apps/cli/src/bin.ts`、`vendor/cordis/src/context.ts`、`scripts/run-gates.ts`。
   禁止绝对路径、禁止 `./` 前缀、禁止写 `@deepseek-ai/dsh-xxx` 当作路径。
2. **包名与路径分开写**：第一次出现时写 `` `dsh-agent-loop`(packages/core/agent-loop) ``，
   之后用包名或路径其一即可。
3. **行号用 `:N`**（单个）或 `:N-M`（跨行），不加 `L` 前缀、不加 `#`。
   锚点表写成 `` `符号` | `路径:行号` ``；正文链接写成 `[文件](路径#L12-L20)`。
4. **跨进程边界必须注明类型**，用固定词汇：`HTTP`、`SSE`、`WebSocket`、`Node IPC`、
   `JSON-RPC`、`stdio`、`subprocess`、`stdin/stdout`。禁止只写「通过网络」。
5. **事件名保留原始拼写**（`turn/start`、`agent/pre-step`、`llm/stream`、`tools/post-execute`），
   不翻译、不改大小写。
6. **`vendor/` 不是第三方黑盒**：本仓 `vendor/cordis` 等是 pinned 源码副本，可以也必须按源码引用；
   引用时注明「vendored，上游 SHA 见 `vendor/README.md`」。

---

## 五、禁止事项

- 禁止修改 `/home/edwin/SourceCode/deepseek-harness` 下任何文件（**只读**）。
  需要临时文件时写 `/tmp` 并在结束时删除。
- 禁止 `git checkout` / `git commit` / `git stash` / `git clean` / `git switch`。
- 禁止执行 `pnpm install` / `pnpm test` / `pnpm build` / `tsc` / `vitest` / `dsh`。
  本树无 `node_modules`、无构建产物、`pnpm` 未安装；执行必然失败且会污染工作区。
- 禁止引用网上博客或模型记忆作为锚点；一切以本树代码为准。
- 禁止把 `unverifiable`（尤其是「运行时到底怎么表现」）写成陈述句。
- 禁止把 `experimental/` 的行为当作主产品行为陈述。

---

## 六、修订记录

| 版本 | 日期 | 修订人 | 内容 |
| --- | --- | --- | --- |
| v1 | 2026-12-07 | lead | 首版冻结：14 条流程边界、18 个 handoff 锚点、55 条补充锚点、文档契约与路径规范 |
| v2 | 2026-12-07 | lead（据 flow-turn 回报） | FLOW-03 顺序有误：原写 claim → pre-step → turn/start，实测 `turn/start` @ [agent.ts:324](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L324) 在循环外先行，claim 与 pre-step 在其后。已改 scope_in 与必答问题，并补「执行顺序」条目。 |
| v3 | 2026-12-07 | lead（据 flow-prompt 回报） | FLOW-07 范围有误：原把「agent-instructions 与 skills 注入」列为 system prompt 装配的一部分，实测两者都是 `agent/pre-step` 监听器产出的 **user 角色** 消息（`agentInstructionsMessage` @ [packages/context/agent-instructions/src/state.ts:99](../../../deepseek-harness/packages/context/agent-instructions/src/state.ts#L99)、`renderCatalogMessage` @ [packages/skill/tool-skill/src/index.ts:268](../../../deepseek-harness/packages/skill/tool-skill/src/index.ts#L268)）。已从 scope_in 移出，改为明确排除并注明衔接点。 |
