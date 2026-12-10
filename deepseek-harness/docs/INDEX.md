# DeepSeek Harness 源码探索 · 总索引（INDEX.md）

> 源码根：`/home/edwin/SourceCode/deepseek-harness`
> 版本：`0.2.3-alpha.4`，HEAD `da0d984253`（2026-12-05）
> 探索完成：2026-12-07　编排：1 总控 + 14 个流程 Agent（4 批，每批 4 并发）
> 机械校验：`docs/_audit.md` —— **2,584 条锚点，0 失败；14 份文档契约 0 问题**

---

## 一、这个仓库是什么

DeepSeek Harness（DSH）是一个**全插件 Agent Harness**：没有可打补丁的特权内核，模型适配器、工具注册表、会话日志、甚至 Agent 循环本身都是挂在同一棵 Cordis 插件树上的插件，因此都能从配置替
换。一个 `dsh` 进程的身份由**profile**（命名的插件组合）决定，profile 由**bundle**（分发的 Cordis 配置层）叠成，bundle 用 `cordis.patch.yml` 向一个空 entry 列表插入行。

规模基线（规划期实测）：435 个 workspace 包、8,355 个源文件、184 万行；`packages/` 134 万行，其中 `client/` 20 万行（87 包）、`experimental/` 18.5 万行（87 包）。

**重要约束**：本次探索的树**没有 `node_modules`、没有构建产物、`pnpm` 未安装**。所有结论来自源码阅读 + 仓库内文档交叉验证，**没有任何运行时实证**。每份文档的 `unverifiable` 字段列的就是这类边界。凡是只能推断的，都在 `open_questions` 里，没有被写成陈述句。

---

## 二、14 条流程总表

| ID | 流程 | 文档 | 入口锚点 | 出口锚点 | 一句话 |
| --- | --- | --- | --- | --- | --- |
| FLOW-01 | CLI 启动与 profile 装配 | [01](01-cli-boot-and-profiles.md) | `runCli` @ [`apps/cli/src/bin.ts:26`](../../../deepseek-harness/apps/cli/src/bin.ts#L26) | `boot` @ [`packages/boot/app-boot/src/index.ts:1353`](../../../deepseek-harness/packages/boot/app-boot/src/index.ts#L1353) | 一行 YAML 如何经四层 patch 变成 `ctx.plugin(...)` |
| FLOW-02 | Cordis 插件内核 | [02](02-cordis-kernel.md) | `Context` @ [`vendor/cordis/src/context.ts:42`](../../../deepseek-harness/vendor/cordis/src/context.ts#L42) | `Loader` @ [`vendor/loader/src/index.ts:77`](../../../deepseek-harness/vendor/loader/src/index.ts#L77) | 上下文代理 + 依赖纪元 + 可回滚注册 |
| FLOW-03 | 一次 Turn 的生命周期 | [03](03-agent-turn-lifecycle.md) | `ReactLoopAgent` @ [`packages/core/agent-loop/src/agent.ts:111`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111) | `turn/end` @ [`packages/core/agent-loop/src/agent.ts:410`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L410) | 单一 while 循环把模型调用、工具批次、取消收敛成可重放事件 |
| FLOW-04 | Session 日志与持久化 | [04](04-session-log-and-persistence.md) | `Session` @ [`packages/core/session/src/session.ts:31`](../../../deepseek-harness/packages/core/session/src/session.ts#L31) | `JsonlSessionPersistence` @ [`packages/session/session-persistence-jsonl/src/index.ts:347`](../../../deepseek-harness/packages/session/session-persistence-jsonl/src/index.ts#L347) | 模型历史是投影出来的，不是保存下来的 |
| FLOW-05 | LLM 适配器与流式 | [05](05-llm-adapter-and-streaming.md) | `stream` @ [`packages/llm/llm/src/index.ts:173`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173) | `DeepSeekAdapter` @ [`packages/llm/llm-deepseek/src/adapter.ts:22`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L22) | 锁定适配器代 → 冻结请求 → SSE 翻成 StreamChunk |
| FLOW-06 | 工具注册与执行管道 | [06](06-tool-registry-and-pipeline.md) | `ToolsService` @ [`packages/core/tools/src/index.ts:113`](../../../deepseek-harness/packages/core/tools/src/index.ts#L113) | `tools/post-execute` @ [`packages/core/tools/src/pipeline.ts:624`](../../../deepseek-harness/packages/core/tools/src/pipeline.ts#L624) | 三段 waterfall + 唯一单调的 guards |
| FLOW-07 | 系统提示词装配 | [07](07-system-prompt-assembly.md) | `SystemPrompt` @ [`packages/core/system-prompt/src/index.ts:488`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L488) | `sectionAdmissionsDefinition` @ [`packages/core/system-prompt/src/projection.ts:67`](../../../deepseek-harness/packages/core/system-prompt/src/projection.ts#L67) | 按 scope 分层的注册表 + 纯比较函数 |
| FLOW-08 | 能力缝全景 | [08](08-capability-seams.md) | `FileSystem` @ [`packages/fs/fs/src/index.ts:115`](../../../deepseek-harness/packages/fs/fs/src/index.ts#L115) | `SkillRegistry` @ [`packages/skill/skill/src/index.ts:365`](../../../deepseek-harness/packages/skill/skill/src/index.ts#L365) | 14 条缝的定义-提供-消费三角核对 |
| FLOW-09 | 子代理、团队与工作流 | [09](09-subagent-team-workflow.md) | `SubagentRuntime` @ [`packages/subagent/subagent/src/index.ts:198`](../../../deepseek-harness/packages/subagent/subagent/src/index.ts#L198) | `TeamService` @ [`packages/team/agent-team/src/index.ts:46`](../../../deepseek-harness/packages/team/agent-team/src/index.ts#L46) | provider 只管执行体，任务板与扇出都是复用 |
| FLOW-10 | API/Typert 与 Web 宿主 | [10](10-api-typert-and-host.md) | `TypertGatewayService` @ [`packages/api/gateway/src/index.ts:220`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L220) | `WebServer` @ [`packages/host/webserver/src/index.ts:432`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L432) | 一元 HTTP + `/api/remote.mux` WebSocket，无 SSE |
| FLOW-11 | Web Client 渲染 | [11](11-web-client-rendering.md) | `AppWebEntry` @ [`packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23) | `ConversationNodeDefinition` @ [`packages/client/ui-conversation/src/client/contract/conversation.ts:214`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L214) | 事件 → 节点 → 两层 keyed 槽位 |
| FLOW-12 | 工具链与平台集成 | [12](12-tooling-and-platforms.md) | `PluginManager` @ [`packages/boot/plugin-manager/src/index.ts:327`](../../../deepseek-harness/packages/boot/plugin-manager/src/index.ts#L327) | `HarnessSdkJsonRpcServer` @ [`packages/sdk/server/src/server.ts:142`](../../../deepseek-harness/packages/sdk/server/src/server.ts#L142) | 构建双面切分、三条发布序列、四个进程间入口 |
| FLOW-13 | 权限、审批与沙箱 | [13](13-permission-approval-sandbox.md) | `PermissionPresetService` @ [`packages/interaction/permission-presets/src/index.ts:198`](../../../deepseek-harness/packages/interaction/permission-presets/src/index.ts#L198) | `SandboxProvider` @ [`packages/sandbox/sandbox/src/index.ts:209`](../../../deepseek-harness/packages/sandbox/sandbox/src/index.ts#L209) | 两道独立授权关卡，预设只写旋钮不执行 |
| FLOW-14 | 测试体系与质量门 | [14](14-testing-and-gates.md) | `gate` @ [`scripts/run-gates.ts:50`](../../../deepseek-harness/scripts/run-gates.ts#L50) | `defineConfig` @ [`vitest.config.ts:262`](../../../deepseek-harness/vitest.config.ts#L262) | 一个 gate 调度器 + 多 lane + 生成物校验 |

---

## 三、流程衔接图

边上的标签是 `plan/00-execution-plan.md` §3 冻结的 handoff anchor id，14 份文档只准引用这些 id。

```mermaid
flowchart TD
  F01["FLOW-01 CLI 启动与 profile"] -->|H-BOOT-TO-TREE| F02["FLOW-02 Cordis 内核"]
  F01 -->|H-PROFILE-TO-BUNDLE| F12["FLOW-12 工具链与平台"]
  F01 -->|H-CMD-TO-PROFILE| F10["FLOW-10 API/Typert/Host"]

  F02 -->|H-TREE-TO-AGENT| F03["FLOW-03 Turn 生命周期"]
  F02 -->|H-CTX-TO-PLUGIN, H-CTX-TO-SERVICE| F08["FLOW-08 能力缝"]
  F02 -->|H-PLUGIN-TO-EFFECT| F14["FLOW-14 测试与质量门"]

  F03 -->|H-TURN-TO-LLM| F05["FLOW-05 LLM 适配器"]
  F03 -->|H-TURN-TO-TOOL| F06["FLOW-06 工具管道"]
  F03 -->|H-TURN-TO-SUBAGENT| F09["FLOW-09 子代理/团队/工作流"]
  F03 -->|H-TURN-TO-UI| F11["FLOW-11 Web Client"]

  F06 -->|H-TOOL-TO-PROMPT| F07["FLOW-07 系统提示词"]
  F06 -->|H-TOOL-TO-APPROVAL| F13["FLOW-13 权限/审批/沙箱"]
  F04["FLOW-04 Session 日志"] -->|H-LOG-TO-PROMPT| F07
  F04 -->|H-LOG-TO-RPC| F10
  F04 -->|H-LOG-TO-PERSIST| F12

  F08 -->|H-SEAM-TO-SANDBOX| F13
  F10 -->|H-RPC-TO-CLIENT| F11
```

**读图的三个要点**

1. **FLOW-02 与 FLOW-03 是枢纽**：几乎所有运行期流程都要么依赖「插件树怎么建」（02），要么依赖「一个 turn 怎么跑」（03）。
2. **FLOW-04 横切所有持久化**：「模型可见 ⟺ 已记录」意味着任何改变模型输入的插件都必须经 Session 事件表达，这是全仓最强的一条约束。
3. **FLOW-08 不是一条时间线**：它是横切面，说明为什么换一个 provider 会连带搬走一整片能力（fs/shell/PTY/LSP 共享同一个执行世界）。

---

## 四、按场景阅读路径

**「我想弄懂一个用户请求怎么走完」**
`01`（进程怎么起来）→ `02`（插件树语义）→ `03`（turn/step 编排）→ `05`（模型怎么调）→ `06`（工具怎么跑）→ `04`（事件怎么落）→ `10`（怎么送到浏览器）→ `11`（怎么渲染）

**「我想加一个工具」**
`06`（注册面与管道）→ `08`（如果要用现成能力缝）→ `07`（schema 怎么进 prompt）→ `13`（要不要审批/沙箱）→ `14`（改完跑什么）

**「我想改 Web UI」**
`10`（数据从哪来、通道是什么）→ `11`（节点与槽位）→ `03`（事件语义）　改文案另看 `14` 的 i18n 门禁

**「我想发布 / 打包 / 接外部系统」**
`12`（构建、发布序列、SDK/ACP/MCP/Python）→ `01`（profile 与 bundle）→ `14`（发布前门禁）

**「我想理解为什么这么设计」**
先读对应流程的「为什么这么设计」小节（每条都给了 Agent Note 或 README 路径），再回 `02` 看插件内核的约束，最后看 `docs/defensive-patterns/`。

**「我要动 Session 格式 / 持久化」**
`04` 全文，特别是迁移链与「已提交代际永不改写」；再对照 `14` 的 persistence 类门禁。

---

## 五、跨流程「待裁决」问题汇总

这些是探索中发现的、**树内无法给出确定答案**的问题。它们不修改任何文档结论，只登记待查。完整证据链见 [`plan/03-run-log.md`](../plan/03-run-log.md) §七。

| # | 问题 | 状态 |
| --- | --- | --- |
| Q1 | `Loader.exit()` 是空方法，HMR 却把它当「请宿主重启」的唯一信号；全仓无任何覆写 | 待裁决：谁提供实现未知 |
| Q2 | 默认 profile 下 **工具管道的 `ask` 关卡**不可达（只有 experimental 插件产出 `kind: 'ask'`），但**审批服务可达**——入口是沙箱越权升级（5 个 shipped 调用方） | **已裁决**（FLOW-13 更正了 FLOW-06 的初判） |
| Q3 | 仓库文档称 DeepSeek 走 `/chat/completions`，代码已全量改走 Anthropic Messages API | 已确认：文档滞后，以代码为准 |
| Q4 | 生成的缝角色表把 `compaction` 的 Consumer 记成 `compaction-basic`，真实消费者是 `command-compact`；`assertServiceRolesComplete` 只查 key 不查该列 | 已确认：生成器数据错误，需改源码修（超出只读范围） |

---

## 六、`conflicts` 汇总（文档说 A、代码实为 B）

各文档 `conflicts` 字段共 17 条，全部「以代码为准」记录。最值得注意的 6 条：

| 文档 | 文档说法 | 代码事实 |
| --- | --- | --- |
| 01 | Agent Note 称 profile manifest 有 `patchReload` 字段 | `DshProfileManifest` 只有 `bundles`；全仓 `patchReload` 零命中 |
| 05 | Note 称走 `/chat/completions`、默认重试 2 次 | 已改 Anthropic Messages；`DEFAULT_MAX_RETRIES = 5` |
| 07 | （契约原假设）AGENTS.md/skills 进 system prompt | 实为 `agent/pre-step` 产出的 **user 角色** 消息 |
| 10 | 配置注释称浏览器半边是 "fetch/SSE client" | 流走 `/api/remote.mux` **WebSocket**，全链路无 EventSource |
| 11 | `packages/client/AGENTS.md` 称 `dsh.client.inject` 仅作信息声明 | 实际驱动工厂到达顺序与 prune 保留 |
| 13 | `docs/subsystems/approval.md` 称消费者用 `ctx.approval.effectivePolicy()` | 该方法为 `private`，公开读面只有 `overrideOf` |

> 这些冲突大多源于**文档滞后于代码**，不是代码缺陷。归档的 Agent Note 是冻结历史，不修改；本索引只标注「此刻以代码为准」。

---

## 七、目录与复现方式

```
source_learn/deepseek-harness/
├── plan/
│   ├── 00-execution-plan.md      # 为什么是 14 条流程、18 个 handoff、文档契约
│   ├── 01-contract.md            # 14 条流程边界（v3，含两次据实修订）
│   ├── 02-agent-prompts.md       # 14 个子 Agent 的完整提示词 + §0 公共约束
│   └── 03-run-log.md             # 批次时间线、契约修订、待裁决问题
└── docs/
    ├── INDEX.md                  # 本文件
    ├── _audit.md                 # 锚点与契约校验报告（生成物，勿手改）
    ├── verify_anchors.py         # 锚点机械校验器（零依赖）
    ├── audit.py                  # 契约合规 + 聚合报告生成器
    └── 01..14-*.md               # 14 份流程文档
```

**复现校验**：

```sh
cd source_learn/deepseek-harness/docs
python3 verify_anchors.py        # 逐条锚点：符号是否真在 路径:行号 ±1 内出现
python3 audit.py                 # 契约字段 + 必需章节 + 汇总成 _audit.md
```

校验器的判定规则（写给后来者，避免误以为「0 failed」等于「全部正确」）：

- 只把**反引号内**的 `符号 @ 路径:行号` 当锚点；`路径:行号` 必须以真实顶层目录（`packages/ apps/ vendor/ scripts/ docs/ …`）开头，所以 `.../index.ts:12` 这类缩写不算锚点。
- 表格支持两种规范形态（编号表 + 两列表），单元格里有多个反引号时取全部候选，**任一**命中即通过。
- front-matter 的 `entry_anchor` / `exit_anchor` / `handoff.to` / `conflicts.code` 也纳入校验——这些是最容易写错又最常被引用的位置。
- 允许 **±1 行漂移**（文档记录的是实测行号，上游提交会小幅移动）；超过就必须复核。

**已知局限**：校验器只证明「符号出现在该行附近」，不能证明「该行确实说明了文档声称的语义」。后者靠人工复核与 `_audit.md` 的逐文档抽检。探索期间它先后三轮漏解析（符号在首列的表格行、front-matter 锚点、多反引号单元格），每次都靠负样本测试发现——完整记录见 `plan/03-run-log.md` §四。

---

## 八、这次探索的产出与代价

| 指标 | 数值 |
| --- | --- |
| 流程文档 | 14 份 |
| 文档总行数 | 6,405 行（含 INDEX 与 _audit）／6,183 行（14 份流程文档） |
| 机械校验锚点 | **2,584 条，0 失败** |
| 记录 `conflicts`（文档 vs 代码） | 17 条 |
| 记录 `unverifiable` | 30 条 |
| 记录 `open_questions` | 40 条 |
| 待裁决跨流程问题 | 4 条（1 条已由后续流程更正） |
| 执行批次 | 4 批 × 4 并发 |
| 契约修订 | 2 次（均为子 Agent 据代码纠正总控的假设） |

**两次契约修订值得单独说**：FLOW-03 纠正了「`turn/start` 在 `agent/pre-step` 之后」的顺序错误（实际 `turn/start` 在循环外先行）；FLOW-07 纠正了「AGENTS.md 与 skills 进 system prompt」的范围错误（实际是 user 角色消息）。这两处都是总控凭定义顺序推断、被子 Agent 用 `grep -n` 实测推翻的——**流程文档的价值正在于此：它把「以为的」和「实际的」分开记录。**

源码仓在整个过程中**零改动**（`git status --porcelain` 全程为空），未执行任何安装、构建或测试。
