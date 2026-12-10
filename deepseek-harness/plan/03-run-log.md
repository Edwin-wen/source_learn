# DeepSeek Harness 源码探索 · 执行日志（03-run-log.md）

> 总控维护。记录批次时间线、每个 Agent 的回报摘要、发现的契约行号偏移、契约修订。
> 与 `01-contract.md` §六「修订记录」一一对应。
> 基准：HEAD `da0d984253`，2026-12-05；执行日 2026-12-07。

---

## 一、批次时间线

| 批次 | 计划 Agent | 计划产出 | 状态 | 备注 |
| --- | --- | --- | --- | --- |
| S0 摸底 | 总控 | `00-execution-plan.md` §一~§三 | ✅ 完成 | 规模、版本、可执行性、55 条补充锚点实测 |
| S1 冻结 | 总控 | `01-contract.md`、`02-agent-prompts.md` | ✅ 完成 | 14 条流程边界 + 18 个 handoff |
| S2 校验器 | 总控 | `docs/verify_anchors.py` | ✅ 完成（含 4 次加固） | 覆盖 1,024 → 2,584 锚点；四次漏解析见 §四 |
| S3 第 1 批 | flow-boot / flow-cordis / flow-session / flow-quality | 01 / 02 / 04 / 14 | ✅ 完成 | 4 并发，403 锚点 0 失败 |
| S4 核对 | 总控 | 本文件 + 契约修订 | ✅ 完成 | 契约升 v2（FLOW-03 顺序修正） |
| S5 第 2 批 | flow-turn / flow-llm / flow-tools / flow-seams | 03 / 05 / 06 / 08 | ✅ 完成 | 4 并发，384 锚点 0 失败 |
| S6 第 3 批 | flow-prompt / flow-delegation / flow-api-host / flow-security | 07 / 09 / 10 / 13 | ✅ 完成 | 4 并发，532 锚点 0 失败 |
| S7 第 4 批 | flow-client / flow-platform | 11 / 12 | ✅ 完成 | 2 并发，431 锚点 0 失败 |
| S8 全量校验 | 总控 | `docs/_audit.md` | ✅ 完成 | 2,584 锚点 0 失败，14 份文档契约 0 问题 |
| S9 交付 | 总控 | `docs/INDEX.md` + 汇总 | ✅ 完成 | 索引含衔接图、5 条阅读路径、待裁决汇总 |

---

## 二、Agent 回报摘要

| Agent | 文档 | 锚点数 | unverifiable | conflicts | open_questions | 校验 | 回报时间 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| flow-boot | `docs/01-cli-boot-and-profiles.md` | 91 | 3 | 2 | 4 | 0 failed | 17:32 |
| flow-cordis | `docs/02-cordis-kernel.md` | 66 | 1 | 2 | 4 | 0 failed | 17:34 |
| flow-session | `docs/04-session-log-and-persistence.md` | 174 | 1 | 0 | 5 | 0 failed | 17:32 |
| flow-quality | `docs/14-testing-and-gates.md` | 65 | 3 | 3 | 2 | 0 failed | 17:33 |
| flow-llm | `docs/05-llm-adapter-and-streaming.md` | 102 | 3 | 3 | 5 | 0 failed | 17:59 |
| flow-tools | `docs/06-tool-registry-and-pipeline.md` | 146 | 4 | 2 | 5 | 0 failed | 17:48 |
| flow-turn | `docs/03-agent-turn-lifecycle.md` | 74 | 2 | 2 | 3 | 0 failed | 18:05 |
| flow-prompt | `docs/07-system-prompt-assembly.md` | 56 | 3 | 2 | 4 | 0 failed | 18:20 |
| flow-seams | `docs/08-capability-seams.md` | 162 | 1 | 2 | 5 | 0 failed | 18:35 |
| flow-security | `docs/13-permission-approval-sandbox.md` | 81 | 3 | 3 | 3 | 0 failed | 18:40 |
| flow-api-host | `docs/10-api-typert-and-host.md` | 309 | 1 | 1 | 5 | 0 failed | 18:25 |
| flow-delegation | `docs/09-subagent-team-workflow.md` | 85 | 3 | 2 | 3 | 0 failed | 19:05 |
| flow-client | `docs/11-web-client-rendering.md` | 273 | 2 | 1 | 3 | 0 failed | 18:32 |
| flow-platform | `docs/12-tooling-and-platforms.md` | 158 | 3 | 0 | 5 | 0 failed | 18:45 |

> 表内 `—` 表示该 Agent 尚未回报或尚未核对；总控在 S4/S8 统一回填，
> 并以 `python3 verify_anchors.py` 的实测结果为准，不采信 Agent 自报数字。

---

## 三、契约行号偏移记录

> 子 Agent 报告「契约行号偏移，实测为 X」时登记在此，由总控决定是否修订 `01-contract.md`。

| 日期 | 报告者 | anchor / 符号 | 契约行号 | 实测行号 | 处理 |
| --- | --- | --- | --- | --- | --- |
| 2026-12-07 | 总控（S1 校验） | `PreparedAdapterCall`（packages/llm/llm/src/index.ts） | 181 | 177 | 已修正 `00-execution-plan.md` 补充锚点表 |

---

## 四、校验器自身的问题记录

**S2-1｜表格行漏解析（已修）**

首版 `verify_anchors.py` 只识别 `| # | \`符号\` | \`路径:行\` |` 三列形态，
对「符号在第一列」的补充锚点表（`| \`符号\` | \`路径:行\` |`）完全不解析。
后果：`00-execution-plan.md` 的 55 条补充锚点里只有 1 条被校验，其余 54 条**静默通过**。

- 发现方式：用 `--list` 打印已解析锚点，数量 72 远低于人工计数；
  改用「单元格独立匹配」后升到 126，并立刻抓出一条真实错误（`PreparedAdapterCall` 偏移 4 行）。
- 修复：`parse_table_row()` 独立提取每个反引号单元格，先找「像路径:行号」的单元格，
  其余单元格按顺序取第一个作为符号；与列序无关。
- 教训：**校验器必须先自证能抓到已知错误**（负样本测试），否则「0 failed」毫无意义。
  当前版本已用负样本 `NoSuchSymbolXYZ` 验证会报 FAIL。

**S2-2｜front-matter 锚点从未被校验（已修）**

`entry_anchor` / `exit_anchor` / `handoff.to` / `conflicts.code` 里的 `符号 @ 路径:行号`
是文档最常被引用的位置，但首版只解析正文，这些行**完全没进校验**。

- 发现方式：flow-delegation 回报「多反引号单元格被静默跳过」后，我统计「含 `路径:行` 但未产生锚点」的行，
  发现 14 份文档共数百行属于此类，其中 front-matter 每份至少 2 条。
- 修复：新增 `YAML_ANCHOR_RE` 专门解析这四个键。
- 效果：校验总量 1,024 → 1,475。

**S2-3｜正文锚点写法不全（已修）**

正文里有四种合法写法，首版只认其一：`符号 @ 路径:行`、`` `符号`（`路径:行`） ``、
`` `符号` @ `路径:行` ``、mermaid 的 `X["符号<br/>路径:行"]`。

- 修复：新增 `LOOSE_AT_RE` / `PAREN_RE` / `MERMAID_RE`。
- 效果：1,475 → 2,206，并立即暴露 27 条此前不可见的错锚（多为行号落在注释上而非定义上）。

**S2-4｜路径过宽导致缩写被当锚点（已修）**

放宽写法后，`.../index.ts:12`、`sandbox-policy/index.ts:212` 这类**正文缩写**也被当作锚点，
产生 20 余条「missing file」假失败。

- 修复：`PATH_PATTERN` 必须以真实顶层目录（`packages|apps|vendor|scripts|docs|python|native|...`）开头。
- 效果：2,206 → 2,163，假的 missing-file 失败清零。

> **最终覆盖 2,584 条**（含 14 份流程文档 + INDEX）。四轮加固的共同教训：
> 校验器的「0 failed」只有在**先证明它抓得到错**时才有意义。每轮都用负样本验证过
> （伪造符号、越界行号、缩写路径），且每轮都真的抓出了内容错误——不是只改了脚本。

---

## 五、执行期约定变更

| 日期 | 变更 | 原因 |
| --- | --- | --- |
| 2026-12-07 | 提示词改为「§0 拼接 / §0 引用」二选一投递 | 14 份提示词各自内联一份 §0 会产生 14 个副本，改一处规则要改 14 处，必然漂移。改为单一定义 + 拼接，同时每个 FLOW 块保留 5 条最关键硬约束做兜底。 |

---

## 六、风险与偏差

| 风险 | 现状 | 缓解 |
| --- | --- | --- |
| 子 Agent 整包遍历导致超时 | 提示词已列大文件清单与「先 grep 再读」纪律 | 回报超时可打回重派，不改编号 |
| 把 README/Agent Note 当事实 | 提示词强制 `conflicts` 字段 + 「以代码为准」 | S8 抽查每份的 `conflicts` 是否为空；空且引用了文档 → 复核 |
| 锚点随上游提交漂移 | 校验器容忍 ±1 行 | 超过 ±1 必须复核，写进 §三 |
| 14 份文档风格不一致 | 统一 front-matter + 7 节骨架 | `INDEX.md` 汇总时统一术语 |

| flow-boot | `docs/01-cli-boot-and-profiles.md` | 91 | 3 | 2 | 4 | 0 failed | 17:32 |
| flow-cordis | `docs/02-cordis-kernel.md` | 66 | 1 | 2 | 4 | 0 failed | 17:34 |
| flow-session | `docs/04-session-log-and-persistence.md` | 174 | 1 | 0 | 5 | 0 failed | 17:32 |
| flow-llm | `docs/05-llm-adapter-and-streaming.md` | 102 | 3 | 3 | 5 | 0 failed | 17:59 |
| flow-tools | `docs/06-tool-registry-and-pipeline.md` | 146 | 4 | 2 | 5 | 0 failed | 17:48 |
| flow-turn | `docs/03-agent-turn-lifecycle.md` | 74 | 2 | 2 | 3 | 0 failed | 18:05 |
| flow-prompt | `docs/07-system-prompt-assembly.md` | 56 | 3 | 2 | 4 | 0 failed | 18:20 |
| flow-seams | `docs/08-capability-seams.md` | 162 | 1 | 2 | 5 | 0 failed | 18:35 |
| flow-security | `docs/13-permission-approval-sandbox.md` | 81 | 3 | 3 | 3 | 0 failed | 18:40 |
| flow-api-host | `docs/10-api-typert-and-host.md` | 309 | 1 | 1 | 5 | 0 failed | 18:25 |
| flow-delegation | `docs/09-subagent-team-workflow.md` | 85 | 3 | 2 | 3 | 0 failed | 19:05 |
| flow-client | `docs/11-web-client-rendering.md` | 273 | 2 | 1 | 3 | 0 failed | 18:32 |
| flow-platform | `docs/12-tooling-and-platforms.md` | 158 | 3 | 0 | 5 | 0 failed | 18:45 |
| flow-quality | `docs/14-testing-and-gates.md` | 65 | 3 | 3 | 2 | 0 failed | 17:33 |（总控发现，需在 S8 汇总进 INDEX）

| # | 来源 | 问题 | 证据 | 裁决 |
| --- | --- | --- | --- | --- |
| Q1 | flow-cordis 报告 | `Loader.exit()` 是空方法，但 HMR 把它当作「请宿主重启进程」的唯一信号 | `exit` @ [vendor/loader/src/index.ts:226](../../../deepseek-harness/vendor/loader/src/index.ts#L226)（空实现）；调用点 `loader.exit()` @ [packages/boot/hmr/src/index.ts:476](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L476)、[vendor/hmr/src/index.ts:136](../../../deepseek-harness/vendor/hmr/src/index.ts#L136)；全仓 `extends Loader` 零命中、无任何覆写 | **登记为待裁决**：树内无证据表明谁提供实现。可能是宿主（apps/cli / desktop-host）在运行时赋值，也可能是抽掉了实现。已并入 INDEX 的「未解问题汇总」，不作为任何流程的事实陈述。 |
| Q2 | flow-tools 报告 → **FLOW-13 更正** → 总控复核 | 「默认 profile 下没有产生 `{ kind: 'ask' }` 的 `tools/pre-execute` listener」为真，但由它推出的「审批不可达」**为假** | ①管道 ask 关卡：全仓 `kind: 'ask'` 仅 3 处——类型声明 `kind: 'ask'` @ [packages/core/tools/src/contracts.ts:485](../../../deepseek-harness/packages/core/tools/src/contracts.ts#L485)、`runPoint`（PreToolUse 钩子返回 ask）@ [packages/experimental/hooks-claude-code/src/index.ts:251](../../../deepseek-harness/packages/experimental/hooks-claude-code/src/index.ts#L251)、`kind: 'ask'` @ [packages/experimental/auto-review/src/index.ts:719](../../../deepseek-harness/packages/experimental/auto-review/src/index.ts#L719)；shipped 两个 listener（[packages/jobs/tool-jobs/src/index.ts:287](../../../deepseek-harness/packages/jobs/tool-jobs/src/index.ts#L287)、[packages/deliverables/workspace-changes/src/index.ts:183](../../../deepseek-harness/packages/deliverables/workspace-changes/src/index.ts#L183)）只 `next()`。②但 `ApprovalService` 有第二条入口绕开管道：`approval.approver.request` @ [packages/sandbox/sandbox/src/escalation.ts:249](../../../deepseek-harness/packages/sandbox/sandbox/src/escalation.ts#L249)，5 个 shipped 调用方——[packages/shell/tool-bash/src/index.ts:307](../../../deepseek-harness/packages/shell/tool-bash/src/index.ts#L307)、[packages/shell/tool-pwsh/src/index.ts:290](../../../deepseek-harness/packages/shell/tool-pwsh/src/index.ts#L290)、[packages/fs/tool-fs/src/sandbox.ts:131](../../../deepseek-harness/packages/fs/tool-fs/src/sandbox.ts#L131)、[packages/core/tool-registry-ptc/src/ptc.ts:399](../../../deepseek-harness/packages/core/tool-registry-ptc/src/ptc.ts#L399)、[packages/boot/plugin-manager/src/tools.ts:107](../../../deepseek-harness/packages/boot/plugin-manager/src/tools.ts#L107)。| **已裁决，以后者为准**：默认 profile 下「工具管道 ask 关卡」不可达（需显式装 experimental 插件），但「审批服务」**可达**，入口是沙箱越权升级（workspace-write → danger-full-access）。原 Q2 表述作废，已在 FLOW-13 的 conflicts 中记录精确版本。 |
| Q3 | flow-llm 报告 + 总控复核 | 仓库文档称 DeepSeek 走 `/chat/completions`，代码已全量改走 Anthropic Messages API | `messagesApiRoot` @ [packages/llm/llm-deepseek/src/messages-api.ts:14](../../../deepseek-harness/packages/llm/llm-deepseek/src/messages-api.ts#L14)；端点拼接 `${messagesApiRoot(...)}/messages` @ [packages/llm/llm-deepseek/src/adapter.ts:130](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L130)；全仓 `chat/completions` 在 `packages/llm` 下**零命中** | **确认为文档滞后**（非代码缺陷）：`.agents/notes/implemented/**/2026-07-14-*.md` 的 wire 描述已过期。属 FLOW-05 的 conflicts，已在文档内以代码为准记录；不修改源码与旧 note（归档 note 冻结）。 |
| Q4 | flow-seams 报告 + 总控复核 | 生成的缝角色表把 `compaction` 的 Consumer 记成 `compaction-basic`，但后者根本不用 `ctx.compaction`；真实消费者是 `command-compact` | `consumers: ['compaction-basic']` @ [scripts/gen-doc-graphs.ts:1034](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1034)；`compaction-basic` 源码零处 `ctx.compaction`；`command-compact` 的 `inject` 含 `compaction` @ [packages/compaction/command-compact/src/index.ts:13](../../../deepseek-harness/packages/compaction/command-compact/src/index.ts#L13)；`assertServiceRolesComplete` @ [scripts/gen-doc-graphs.ts:1252](../../../deepseek-harness/scripts/gen-doc-graphs.ts#L1252) 只比对 key 覆盖，不校验 consumers 列 | **确认为生成器数据错误**（非文档错误）：`docs/capability-seams.md` 由该表生成，因此生成的缝图 **compaction 一行的消费者是错的**。属 FLOW-08 的 conflicts；修 `SERVICE_ROLES` 需改源码，超出本次只读探索范围，故只登记不修。 |

> 这类问题不修改契约、不改文档结论，只集中登记。若后续版本补上实现，只需更新本表与 INDEX。
