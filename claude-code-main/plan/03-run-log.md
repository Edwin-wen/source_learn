---
doc_id: RUNLOG
title: Claude Code 源码探索执行日志
owner: lead
status: done
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
started_at: 2026-12-07
---

# 执行日志（03-run-log.md）

> 总控维护。记录批次、每个 Agent 的产出与偏差、契约修订。

---

## 一、规划期（S0–S2，2026-12-07）

### 1.1 摸底结论（全部实测）

| 项 | 实测值 | 命令 | 用于 |
| --- | --- | --- | --- |
| 目录内容 | 仅 `README.md` + `src/` | `ls` | 确定「无构建配置」这一前提 |
| 文件数 | 1902 | `find src -type f \| wc -l` | 体量判断 |
| 总行数 | 512,685 | `find src -type f -exec cat {} + \| wc -l` | 流程切分 |
| 测试文件 | 0 | `find src -name '*.test.*' \| wc -l` | 排除「用测试当证据」 |
| git | 非仓库 | `git rev-parse --short HEAD` | 演化史不可得 |
| ESM `.js` 后缀引用 | 1679 文件 | `grep -rl "from '.*\.js'"` | 写进解析规则 |
| `await import()` | 302 处 | `grep -rn "await import("` | 延迟加载标注 |
| `require('./...')` | 100 处 | `grep -rn "require('\./"` | 同上 |
| top feature flag | KAIROS 154 / TRANSCRIPT_CLASSIFIER 107 / TEAMMEM 51 / VOICE_MODE 46 / BASH_CLASSIFIER 45 | `grep -rho "feature('[A-Z_]*')" \| sort \| uniq -c` | 死代码判断 |

### 1.2 体量分布（决定切分）

顶层目录（行数）：
`utils 180472` / `components 81546` / `services 53680` / `tools 50828` / `commands 26449` /
`ink 19842` / `hooks 19204` / `bridge 12613` / `cli 12353` / `screens 5977` /
`main.tsx 4683` / `native-ts 4081` / `skills 4066` / `entrypoints 4051` / 其余 <3500。

`utils` 子域：
`plugins 20521` / `bash 12306` / `permissions 9409` / `swarm 7548` / `settings 4562` /
`telemetry 4044` / `hooks 3721` / `messages.ts 5512` / `sessionStorage.ts 5105` / `hooks.ts 5022`。

### 1.3 规划期踩到的坑（已写进契约 §五）

1. `.js` 后缀不代表文件缺失 —— 差点误判成「源码不完整」。
2. `src/context.ts`（189 行，系统上下文）与 `utils/context.ts`（221 行，模型窗口常量）同名不同物。
3. `src/tools.ts`（注册表）与 `utils/tools.ts`（工具结果辅助）同名不同物。
4. `useCanUseTool` / `wrappedRender` / `Ink` 都是 `export default`，用 `export function` 搜不到。
5. `hooks/toolPermission/handlers/` 有三个 handler，对应三种运行形态，不看分派条件会写成「只有一个」。
6. 初始以为 `QueryEngine.submitMessage` 是主循环，实际主循环在 `query.ts` 的 `while (true)`(307)，
   `QueryEngine` 只是带状态的外壳 —— 这一条必须写进 FLOW-03 提示词的重点。

### 1.4 产出清单（S1–S2）

| 文件 | 状态 | 说明 |
| --- | --- | --- |
| `plan/00-execution-plan.md` | 完成 | 摸底 + 12 流程划分 + 24 个 handoff 锚点 + 契约 + 执行步骤 + 验收 |
| `plan/01-contract.md` | 完成（frozen, rev 1） | 12 条流程 scope_in/out + 全树共性事实 + 陷阱清单 |
| `plan/02-agent-prompts.md` | 完成（frozen） | §0 通用前缀 + 12 条自包含提示词 + 拼装示例 |
| `plan/03-run-log.md` | 本文件 | 执行日志 |
| `docs/verify_anchors.py` | 完成 | 锚点机械校验（适配 `src/` 前缀） |

### 1.5 目录名决策

`source_learn/` 下原有 `flutter`、`vue`、`AOSP` 三个仓库目录，另有一个**空的** `claude_code/`。
本次按 rules.md「以源码仓库命名」的要求，采用 **`claude-code-main`**（与仓库实际名一致），
空的 `claude_code/` 保留未动。已向用户确认。

---

## 二、执行期（S3–S8）

### 2.1 第 1 批（FLOW-01 / 03 / 09 / 12）— 已完成

| Agent | 状态 | 锚点数 | 通过率 | 偏差与贡献 |
| --- | --- | ---: | ---: | --- |
| flow-boot | ✅ | 77 | 100% | 纠正「入口是 main.tsx」→ 实为 [`entrypoints/cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)；指出「IDE 桥接是顶层分支」不成立；标注 main.tsx 顶部注释与 ESM 求值顺序的张力 |
| flow-loop | ✅ | 142 | 100% | 拆清 `while(true)` 的 7 处续跑 + 1 处内层重试；首次报告树不完整（5 个文件缺失） |
| flow-ui | ✅ | 136 | 100% | 纠正 `H-UI-TO-COMMAND`：分流在 [`processUserInput.ts:536`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L536)，`getCommands` 是启动期建表；证实位打包 `Int32Array` 屏幕缓冲 |
| flow-api | ✅ | 321 | 100% | 发现 `_missing-modules` 计数 bug（`src//` 双斜杠）；锚点密度最高 |

### 2.2 第 2 批（FLOW-02 / 04 / 06 / 08）— 已完成

| Agent | 状态 | 锚点数 | 通过率 | 偏差与贡献 |
| --- | --- | ---: | ---: | --- |
| flow-config | ✅ | 141 | 100% | **推翻「SETTING_SOURCES 顺序 = 优先级」**（实为 `getEnabledSettingSources()` 的 Set 顺序，flag 恒最高）；厘清 GlobalConfig 与 settings 是两套存储 |
| flow-permission | ✅ | 86 | 100% | 证实 bypass 只跳过 2a 之后、不跳过否决节点（有 JSDoc 原话）；发现 `bashClassifier.ts` 是 ANT-ONLY stub |
| flow-file | ✅ | 82 | 100% | 纠正 `MAX_LINES_TO_READ` 并非读取硬上限；定位「先 Read 才能 Edit」在 `validateInput` 故不弹权限框 |
| flow-command | ✅ | 186 | 100% | **纠正规划期错误假设：本树无 `#` 记忆分支**；首轮 35 条锚点格式不合格，经 1 轮返修到 100% |

### 2.3 第 3 批（FLOW-05 / 07 / 10 / 11）— 已完成

| Agent | 状态 | 锚点数 | 通过率 | 偏差与贡献 |
| --- | --- | ---: | ---: | --- |
| flow-bash | ✅ | 84 | 100% | 发现 Bash 判定是 **AST/legacy 双轨**；`CLAUDE_CODE_DISABLE_COMMAND_INJECTION_CHECK` 单开关短路 4 处；纠正 `pathValidation.ts` 行数笔误 |
| flow-agent | ✅ | 75 | 100% | 纠正契约中 `useTaskListWatcher` 的作用（本快照是死代码）；证伪「嵌套深度限制」；发现跨文档 handoff 符号不一致（促成校验盲区修复） |
| flow-ext | ✅ | 102 | 100% | **发现缺失模块清单漏扫 `require()`（75→159）**；指出 `H-EXT-TO-TOOLS` 端点三方不一致（促成 anchor 拆分） |
| flow-frontend | ✅ | 92 | 100% | **发现动态 `import()` 也未扫描（159→188）**；回答 bridge ≠ remote（零互相 import、传输层都不共用）；发现 `src/server/` 8 个模块缺失 |

### 2.4 契约修订

| revision | 日期 | 内容 | 触发 |
| --- | --- | --- | --- |
| 1 | 2026-12-07 | 初版冻结：12 条流程边界 + 24 个 handoff anchor | S1 |
| 2 | 2026-12-07 | FLOW-01 入口改为 [`cli.tsx:302`](../../../claude-code-main/src/entrypoints/cli.tsx#L302)；删除「IDE 桥接是顶层分支」；修正三个权限 handler 的导出名与顺序回退语义 | FLOW-01 |
| 3 | 2026-12-07 | 新增「§六 树不完整」：75 个被引用模块不存在，`types/message.ts` 被 182 文件引用 | FLOW-03 + 总控复核 |
| 4 | 2026-12-07 | 修正缺失模块计数 bug（`src//` 双斜杠），统一口径为「按文件数」 | FLOW-12 |
| 5 | 2026-12-07 | 修正 `H-UI-TO-COMMAND` 分流点（[`processUserInput.ts:536`](../../../claude-code-main/src/utils/processUserInput/processUserInput.ts#L536)）；明确下游可登记 `direction: in` | FLOW-09 |
| 5.1 | 2026-12-07 | 新增 §五之二 实测结论：bypass 语义、bashClassifier stub、三 handler 收口方式 | FLOW-04 |
| 5.2 | 2026-12-07 | 追加：`SETTING_SOURCES` 书写顺序 ≠ 实际优先级；GlobalConfig 与 settings 两套存储 | FLOW-02 |
| 5.3 | 2026-12-07 | 追加：`MAX_LINES_TO_READ` 非读取硬上限；「先 Read 才能 Edit」在 `validateInput` | FLOW-06 |
| 5.4 | 2026-12-07 | 追加 §5.2.6，**更正规划期错误假设**：本树无 `#` 记忆分支；`@` 非独立分流；18 个 stub 命令是故意禁用 | FLOW-08 + 总控复核 |
| 5.5 | 2026-12-07 | 追加 §5.2.7：Bash 双轨判定、注入检查总开关；修正 `pathValidation.ts` 行数（2049→1303） | FLOW-05 |
| 6 | 2026-12-07 | **缺失模块 75→159**：补上 244 处字面量 `require()`。新增空洞：20+ tools、proactive/、contextCollapse/、skillSearch/、compact 的 snip 分支、mcpSkills、ssh/ | FLOW-10 |
| 6.1 | 2026-12-07 | **拆分 `H-EXT-TO-TOOLS`** 为 `H-EXT-TO-AGENTS`（插件 agent）与 `H-EXT-TO-TOOLS`（PreToolUse hook） | FLOW-10 + 总控裁决 |
| 7 | 2026-12-07 | **缺失模块 159→188**：补上动态 `import()` 与 `typeof import()` | FLOW-11 |

### 2.5 校验脚本加固记录

| 轮次 | 问题 | 修法 |
| --- | --- | --- |
| 1 | `export default` 符号被当成普通符号解析失败 | 允许 ±1 行 + 提取符号末段标识符 |
| 2 | 表格里只写 `:150`（继承本章节最近路径）被判缺失 | 支持「简写行号」，向前继承最近一次出现的完整路径 |
| 3 | Mermaid 图里的节点标注 [`coordinatorHandler.ts:26`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L26) 被误当锚点 | 先剥 ```` ```mermaid ```` 块再剥普通围栏 |
| 4 | 表格「说明」列里的交叉引用（[`定义 coordinatorHandler.ts:26`](../../../claude-code-main/src/hooks/toolPermission/handlers/coordinatorHandler.ts#L26)）被误当锚点 | 符号只从「位置列之前」的单元格取；简写行号必须整格匹配 |
| 5 | 中文概括（`bash 分流`）混进符号列仍可能蒙混 | 含中日韩文字的符号列直接判不合格（写进契约 §五 第 3 条） |

---

---

## 三、归档（S9，2026-12-07）

### 3.1 最终产出

| 项 | 数量 |
| --- | --- |
| 流程文档 | **12 份** |
| 文档正文总行数 | **7,546 行** |
| 锚点总数 | **1,543 条** |
| 锚点通过率 | **100.00%（失败 0）** |
| 机械校验脚本 | 1 个（零依赖，被返修 6 轮） |
| plan 文档 | 4 份（含 7 轮契约修订记录） |
| 附加产物 | `INDEX.md`、`_audit.md`、`_missing-modules.md` |

### 3.2 各文档明细

| 文档 | 锚点 | 行数 | mermaid | 阶段 | unverifiable | open_questions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01-bootstrap | 80 | 578 | 2 | 10 | 6 | 8 |
| 02-config-auth | 142 | 734 | 2 | 19 | 4 | 10 |
| 03-agent-loop | 144 | 810 | 3 | 18 | 8 | 10 |
| 04-permissions | 95 | 602 | 2 | 8 | 4 | 9 |
| 05-bash-tool | 84 | 718 | 2 | 21 | 7 | 11 |
| 06-file-tools | 83 | 664 | 1 | 20 | 4 | 8 |
| 07-subagent-swarm | 75 | 592 | 1 | 14 | 9 | 13 |
| 08-commands | 186 | 840 | 2 | 21 | 6 | 8 |
| 09-tui-repl | 137 | 722 | 2 | 23 | 5 | 7 |
| 10-extensions | 102 | 767 | 1 | 18 | 6 | 11 |
| 11-bridge-headless | 92 | 504 | 2 | 14 | 6 | 10 |
| 12-api-telemetry | 323 | 1016 | 1 | 23 | 6 | 7 |
| **合计** | **1,543** | **7,546** | **21** | **209** | **71** | **112** |

### 3.3 执行复盘：三个「如果重来会做得更好」的点

**1. 缺失模块的扫描口径，我低估了两次。**
规划期我只扫 `import ... from`，得 75 个；FLOW-10 的 Agent 发现漏了 `require()`，涨到 159；
FLOW-11 的 Agent 发现动态 `import()` 也没扫，最终 **188**。
教训：**在「源码树可能不完整」这个前提下，扫描口径本身就是需要探索的对象**，
应该在规划期就用多种引用形态交叉验证，而不是让子 Agent 在任务中途撞见。

**2. handoff 的 `from`/`to` 是校验盲区，直到第 3 批才补上。**
补上后立刻抓出 5 条 4 个文档里的真实错误（符号名与该行实际内容不符）。
教训：**契约里定义了 24 个 anchor_id，却只校验了正文没校验契约本身** —— 这是设计漏洞。

**3. 我在任务书里写入了未经证实的假设，被 Agent 纠正。**
最典型的是「`#` 记忆输入分支」—— 我凭印象写进了 FLOW-08 的任务书，flow-command 用机械检索
证伪（`PromptInputMode` 只有四种取值、全树 `startsWith('#')` 无一处是记忆输入）。
还有「`useTaskListWatcher` 是任务观测通道」（实际在本快照是死代码）、「子 Agent 有嵌套深度限制」。
教训：**派单时的「已知事实」必须标来源，否则子 Agent 会把它当既定条件照抄**；
反过来，这也证明了「要求子 Agent 自己 grep 一遍」这个设计是对的。

### 3.4 值得记一笔的：Agent 之间的自我纠错

多份文档之间存在交叉引用，纠错是通过 Agent 之间「撞车」暴露的：
- flow-agent 发现 FLOW-03 的 handoff 符号写错 → 触发校验盲区修复 → 又抓出 5 条同类错误。
- flow-ext 发现 FLOW-07 与自己对 `H-EXT-TO-TOOLS` 的定义不同 → 触发 anchor 拆分裁决。
- flow-frontend 发现 `_missing-modules.md` 不含动态 import → 触发口径第三次修订。

**这说明「契约冻结 + 机械校验 + 允许上报不符」这套机制是有效的** ——
契约冻结保证了并行不打架，机械校验保证了不互相糊弄，而「允许上报不符」让错误有机会浮出来。
