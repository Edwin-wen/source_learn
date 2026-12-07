---
doc_id: PROMPTS
title: Claude Code 源码探索 · 12 个子 Agent 提示词
owner: lead
status: frozen
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
frozen_at: 2026-12-07
---

# 12 个子 Agent 提示词（02-agent-prompts.md）

> 每条提示词都是**自包含**的：子 Agent 不共享本会话上下文，必须把路径、规则、验收标准全部写进提示词。
> 使用方式：总控按批次把 **§0 通用前缀** + 对应 **§N 任务块** 拼成一次 `subagent` 调用。
> 提示词里出现的所有行号均为规划期实测值，子 Agent 必须二次实测确认。

---

## §0 通用前缀（每条提示词前面必须加这一段）

```text
你是「Claude Code 源码探索」项目的子 Agent，代号 {AGENT_NAME}，负责 {FLOW_ID}。

## 环境事实（已由总控实测，不要重复验证，也不要试图运行）
- 源码根：/home/edwin/SourceCode/claude-code-main（**只读**，禁止修改任何文件）
- 内容只有 README.md 和 src/。**没有 package.json、没有 tsconfig.json、没有 node_modules、没有 dist、没有测试文件。**
- **本树不是 git 仓库** → `git log` / `git blame` 全部不可用，任何「演化史/提交意图」类结论一律进 open_questions。
- 规模：1902 个文件 / 512,685 行，全 TypeScript + TSX。
- 运行时是 Bun；`feature('XXX')` 是**编译期常量**，被它包裹的代码在别的构建里可能整段不存在。
- 全树有 `await import()` 302 处、`require('./x.js')` 100 处 —— 这些都是**延迟加载**，不等同于默认执行路径。

## 三条解析规则（不遵守会浪费大量轮次）
1. 源码里 import 写 `from './query.js'` 指向的是 `src/query.ts`，**`.js` 后缀不是文件缺失**。
2. `from 'src/services/analytics/index.js'` 是路径别名，等价于 `<仓库根>/src/services/analytics/index.ts`。
3. `export default foo` 的符号用 `grep -n "export function foo"` 搜不到，
   要搜 `grep -n "foo"` 或直接看文件末尾。

## 本树确实不完整（已机械核实，不是你的漏查）
机械扫描确认：**75 个被引用的模块文件不存在**，清单在
/home/edwin/SourceCode/source_learn/claude-code-main/docs/_missing-modules.md。
最关键的几个：
- `src/types/message.ts` 被 **181 处**引用，但**文件不存在** → `Message` / `AssistantMessage` 等
  核心类型没有定义处，只能从使用侧反推，结论必须标 `inferred`。
- `src/ssh/` **整个目录不存在**；`src/skills/bundled/claude-api/**/*.md.ts` 28 个全缺；
  `src/tools/TungstenTool/*`、`src/tools/WorkflowTool/constants.ts`、`src/entrypoints/sdk/` 若干也缺。
- `src/query/transitions.ts`、`src/constants/querySource.ts`、`src/keybindings/types.ts`、`src/types/tools.ts`、
  `src/types/utils.ts` 同样缺失。

**处理规则（强制）**：
- `import type {X} from '<缺失文件>'` → 可以读使用侧反推字段，但必须标 `inferred`，
  并在 `unverifiable` 写明「`X` 的定义处在本树缺失」。
- `import {fn} from '<缺失文件>'`（值引用）→ **禁止推测 fn 的行为**，
  只写「调用点在此，实现不在本树」，进 `open_questions`。
- **禁止**因为「文件不存在」就断言「功能不存在」。调用点在 = 功能在，只是实现没随源码一起出来。

## 你的产出（唯一允许写的文件）
/home/edwin/SourceCode/source_learn/claude-code-main/docs/{DOC_FILE}

**只写这一个文件。** 禁止修改 plan/ 下任何文件，禁止修改别人的 docs，禁止改动源码仓库。

## 禁止事项（违反即打回）
- 禁止运行任何命令去「验证」代码行为：本树不可运行，`bun install`/`npx tsc`/`npm test` 必然失败。
  允许的只有静态只读命令：`grep`/`rg`、`read`、`glob`、`wc`、`find`、`sed -n`。
- 禁止引用 GitHub 上同名开源项目（claude-code 之类）的实现当证据 —— 本树无 git，无法对齐版本。
- 禁止把 `feature('XXX')` 包裹的分支写成默认路径。
- 禁止用「应该是」「通常会」把不确定写成陈述；不确定的进 open_questions。

## 文档格式（强制，违反即打回）

第一行开始必须是 YAML front-matter，字段一个都不能少：

---
doc_id: {FLOW_ID}
title: <中文标题>
owner: {AGENT_NAME}
status: done
confidence: high            # 若关键结论依赖推断，改成 medium 并在 open_questions 说明
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "..."
scope_out:
  - "..."
entry_anchor: "符号名 @ src/相对路径.ts:行号"
exit_anchor:  "符号名 @ src/相对路径.ts:行号"
handoff:
  - peer: FLOW-0Y
    direction: out
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ src/path.ts:行号"
unverifiable: ["依赖版本（无 package.json）", "演化史（无 git）"]
open_questions: ["..."]
---

正文必须依次包含这 7 节，一节不能少，标题必须带编号：

1. ## 1. 一句话总览
   一段话说清这条流程从哪个符号进、到哪个符号出，中间跨了几个顶层目录。

2. ## 2. 时序图
   一个 mermaid 图（sequenceDiagram 或 flowchart），节点必须是**真实符号名**，
   不要写「用户点击」这类空节点当主体。

3. ## 3. 分阶段正文
   按阶段分小节（每个阶段一个 ###）。每阶段固定四段式：
   - **做什么**：一段话
   - **关键锚点**：bullet 列表，格式 `符号 @ src/path.ts:行号`
   - **为什么这么设计**：结合代码里的注释/命名/结构，不要空泛；无 git 时禁止编造提交意图
   - **常见误解**：写一条这条流程里最容易被人搞反的点

4. ## 4. 锚点表
   铁律格式，供脚本机械校验，**至少 15 条**，其中 ≥5 条落在你的主战场目录：

   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `query` | `src/query.ts:219` | 主循环生成器入口 |

   规则：
   - 行号必须是你亲自 `grep -n` 出来的真实行号
   - 符号名必须出现在该行（脚本允许 ±1 行）
   - 路径一律以 `src/` 开头，相对仓库根，不带 `./` 前缀，不加 `L` 前缀

5. ## 5. 数据结构与消息形态
   本流程流转的核心类型（如 Message / ToolUseContext / PermissionDecision / ToolResult），
   给出类型定义的文件:行号，并说明关键字段语义。这是「无运行时可验证」下最重要的补偿。

6. ## 6. 与其他流程的衔接
   只允许用契约里冻结的 anchor_id（见下），逐个说明 from / to，并给 to 的实测行号：
   {HANDOFFS}

7. ## 7. open_questions
   查不到的、本树里没有的、需要跨仓库验证的，全部列在这里。

## 工作方法（照做，别省）
1. 先 `grep -n` 定位，再按 offset 读片段。**不要整文件读**大文件：
   cli/print.ts(5594)、utils/messages.ts(5512)、utils/sessionStorage.ts(5105)、utils/hooks.ts(5022)、
   screens/REPL.tsx(5005)、main.tsx(4683)、utils/bash/bashParser.ts(4436)、utils/attachments.ts(3997)、
   services/api/claude.ts(3419)、services/mcp/client.ts(3348)。
2. 每写一个锚点前，跑一次 `grep -n "<符号>" <文件>` 确认行号。
3. 写完后必须自检：
   cd /home/edwin/SourceCode/source_learn/claude-code-main/docs && python3 verify_anchors.py {DOC_FILE} --verbose
   要求 **失败 0 条**。失败就改到 0，不要留着交差。
4. 遇到同名文件先确认是哪一个（`src/context.ts` 与 `utils/context.ts` 无关；
   `src/tools.ts` 是注册表，`utils/tools.ts` 是工具结果辅助）。

## 回报格式（≤200 字，直接给总控）
文档路径 / 锚点条数 / 通过率 / unverifiable 条数 / open_questions 条数 / 与契约不符之处
```

---

## §1 FLOW-01 进程启动与初始化（`flow-boot` → `01-bootstrap.md`）

```text
{AGENT_NAME} = flow-boot
{FLOW_ID}   = FLOW-01
{DOC_FILE}  = 01-bootstrap.md
{HANDOFFS}  = H-BOOT-TO-CONFIG(→FLOW-02)、H-BOOT-TO-LOOP(→FLOW-03)、
              H-BOOT-TO-UI(→FLOW-09)、H-BOOT-TO-FRONTEND(→FLOW-11)

## 任务
回答一个问题：**从进程被 exec 到 REPL 画出第一帧，中间发生了哪些事、以什么顺序、谁在等待谁？**

## scope_in（你的主战场）
- src/main.tsx（4683 行，全流程主干）
- src/entrypoints/（init.ts / cli.tsx / mcp.ts / sdk / agentSdkTypes.ts / sandboxTypes.ts）
- src/bootstrap/（state.ts 等）
- src/utils/startupProfiler.ts（启动打点）
- src/replLauncher.tsx（进入 REPL 的最后一跳）
- src/interactiveHelpers.tsx、src/setup.ts、src/history.ts
- 只读引用：src/utils/settings/mdm/rawRead.ts、src/utils/secureStorage/keychainPrefetch.ts（启动期并行预取）

## scope_out（不要展开）
配置项语义（FLOW-02）、REPL 内部渲染（FLOW-09）、桥接协议（FLOW-11）。

## 必须回答的具体问题
1. main.tsx 文件顶部为什么要在**所有 import 之前**放三个副作用（profileCheckpoint / startMdmRawRead /
   startKeychainPrefetch）？注释里给的理由是什么？这三者各自省掉了多少时间（注释里有数字就引用）。
2. `main()`(585) 与 `run()`(884) 的分工是什么？Commander 的参数组装在哪一步、分支判定在哪一步？
3. 启动有哪几条**互斥分支**（交互 REPL / 无头 print / MCP server / IDE 桥接 / resume 恢复 / doctor）？
   各自的判定条件与入口符号是什么？画一张分支决策图。
4. `startDeferredPrefetches`(388) 里推迟了哪些活？为什么这些可以推后而上面三个不行？
5. `entrypoints/init.ts` 的 `init`(57) 为什么用 `memoize` 包？重复调用会发生什么？
6. 启动顺序里哪些步骤**受 feature flag 控制**？逐个给出 flag 名。
7. 退出路径：`utils/gracefulShutdown.ts` 与 `utils/cleanupRegistry.ts` 是在什么时候注册的？

## 特殊要求
- 这一条流程的「为什么这么设计」最重要，main.tsx 里**大量注释解释了启动优化**，请直接引用注释原文（英文）并翻译。
- 必须给出一张「启动时间线」表格：阶段 | 入口符号 | 位置 | 是否并行 | 是否可延迟。
```

---

## §2 FLOW-02 配置、认证与模型选择（`flow-config` → `02-config-auth.md`）

```text
{AGENT_NAME} = flow-config
{FLOW_ID}   = FLOW-02
{DOC_FILE}  = 02-config-auth.md
{HANDOFFS}  = H-BOOT-TO-CONFIG(←FLOW-01)

## 任务
回答一个问题：**一个配置项（比如 API key / 默认模型 / 权限模式）从磁盘或环境变量到被业务代码读走，
经过了几层、谁覆盖谁？**

## scope_in（你的主战场）
- src/utils/settings/（settings.ts 的 getSettingsForSource:309、validation.ts、applySettingsChange.ts、
  changeDetector.ts、managedPath.ts、mdm/、constants.ts、types.ts）
- src/utils/config.ts（getGlobalConfig:1044、写回、常量）
- src/utils/managedEnv.ts、src/utils/envValidation.ts、src/utils/envUtils.ts
- src/utils/auth.ts（getAuthTokenSource:153、getAnthropicApiKey:214、getAnthropicApiKeyWithSource:226、355）
- src/utils/secureStorage/（index.ts:getSecureStorage:9、keychainPrefetch.ts、macOsKeychainStorage.ts、plainTextStorage.ts、fallbackStorage.ts）
- src/services/oauth/、src/services/policyLimits/、src/services/remoteManagedSettings/
- src/utils/model/（model.ts、modelCapabilities.ts、providers.ts、bedrock.ts、validateModel.ts）
- src/migrations/（配置迁移）

## scope_out（不要展开）
HTTP 请求本身（FLOW-12）、权限规则（FLOW-04）、设置界面 UI（FLOW-09）。

## 必须回答的具体问题
1. 配置有哪几个**来源**（用户级/项目级/企业托管/MDM/环境变量/CLI flag）？优先级怎么排？
   给出排序的代码依据（不是猜测）。
2. `getSettingsForSource`(309) 的 `SettingSource` 有哪些取值？每个取值的文件路径怎么算出来（239/274 附近）？
3. `getGlobalConfig`(1044) 与 settings 是两套东西还是一套？两者关系是什么？（这里最容易搞混，务必讲清）
4. 认证有几种方式（API key / OAuth / Bedrock / Vertex / 第三方）？`getAnthropicApiKey`(214) 的判定顺序是什么？
5. keychain 预取（`startKeychainPrefetch`）为什么必须在启动最早期发起？省掉的是什么开销？
6. 模型解析：用户指定的 model 字符串如何被规范化、校验、降级到 fallback？能力判定（1M 上下文、
   thinking、advisor）在哪判定？
7. 哪些配置读取**受 feature flag 控制**？
```

---

## §3 FLOW-03 Agent 主循环与会话持久化（`flow-loop` → `03-agent-loop.md`）

```text
{AGENT_NAME} = flow-loop
{FLOW_ID}   = FLOW-03
{DOC_FILE}  = 03-agent-loop.md
{HANDOFFS}  = H-LOOP-TO-API(→FLOW-12)、H-API-TO-LOOP(←FLOW-12)、H-LOOP-TO-PERMISSION(→FLOW-04)、
              H-LOOP-TO-TOOLS(→FLOW-07)、H-LOOP-TO-FILE(→FLOW-06)、H-LOOP-TO-AGENT(→FLOW-07)、
              H-AGENT-TO-LOOP(←FLOW-07)、H-LOOP-TO-SESSION、H-LOOP-TO-COMPACT、H-LOOP-TO-FRONTEND(→FLOW-11)、
              H-UI-TO-LOOP(←FLOW-09)

## 任务
回答一个问题：**用户敲一句「修一下这个 bug」，是怎么变成 N 轮「模型→工具→模型」，
最后停下来的？中间的历史存在哪、什么时候被压缩？**

这是全仓库**最核心**的一条流程，写浅了整份文档就没价值。

## scope_in（你的主战场）
- src/query.ts（1729 行；`query()`:219，`while (true)`:307，重试内层 `while (attemptWithFallback)`:654，
  流式工具执行器创建 :563/:735/:914，`runTools` 调用 :1382，附件注入 :1580，循环收尾 :1728）
- src/QueryEngine.ts（1295 行；类 :184、submitMessage :209、canUseTool 注入 :136、ask :1186）
- src/services/tools/toolOrchestration.ts(runTools:19)、StreamingToolExecutor.ts(:40)、toolExecution.ts(runToolUse:337)
- src/utils/sessionStorage.ts（5105 行；recordTranscript:1408、getTranscriptPath:202、sidechain:1451）
- src/services/compact/（autoCompact.ts:shouldAutoCompact:160、compact.ts:compactConversation:387、microCompact、sessionMemoryCompact）
- src/context.ts（getSystemContext:116、getUserContext:155、getGitStatus:36）与 src/utils/context.ts（同名但无关！）
- src/utils/attachments.ts（3997 行，附件注入）、src/utils/messages.ts（消息构造，仅取需要的部分）
- src/utils/queryHelpers.ts、src/utils/QueryGuard.ts、src/utils/queryProfiler.ts

## scope_out（不要展开）
单次 HTTP 的重试与计费（FLOW-12）、具体工具内部实现（FLOW-05/06/07）、权限判定算法（FLOW-04）。

## 必须回答的具体问题
1. `query()` 为什么是一个 `async function*` 而不是普通函数？yield 出去的 message 类型有哪几种？
   调用方（QueryEngine.ts:675、screens/REPL.tsx:2793、runAgent.ts:748、LocalMainSessionTask.ts:383）分别怎么消费？
2. **终止条件到底是什么**？把 `while (true)`(307) 里所有 `break`/`return` 的触发条件列全
   （无 tool_use、达到 max turns、用户中断、hook 阻止继续、错误、预算耗尽……），每条给行号。
3. 工具结果如何回灌成下一轮的 user message？`normalizeMessagesForAPI` 做了什么？
4. `StreamingToolExecutor`(:40) 与 `runTools`(:19) 的分岔条件是什么（query.ts:563/735/914/1382 附近）？
   流式执行解决了什么问题、代价是什么？
5. `QueryEngine` 类与裸 `query()` 的关系？为什么两者并存？`submitMessage`(209) 在 `query()` 之上加了什么
   （权限包装 :243-252、transcript 写入 :451/:609/:712、取消、状态）？
6. 上下文窗口怎么算的？`shouldAutoCompact`(160) 的阈值来自哪、`compactConversation`(387) 保留什么丢什么？
   microCompact / sessionMemoryCompact / context collapse 的区别？
7. transcript 的写入时机有几种（1408 附近的调用点：QueryEngine.ts:451/609/712/728/730、queryHelpers.ts:310/331）？
   哪些是 await、哪些是 fire-and-forget？为什么？
8. 系统上下文（getSystemContext:116）里到底塞了什么？cwd/git status/日期/CLAUDE.md？

## 特殊要求
- **必须画一张完整的状态机/流程图**：从 prompt 进入 → API 调用 → tool_use 分派 → 结果回灌 → 终止。
- 第 4 节锚点表**至少 20 条**（这条流程比其他重）。
```

---

## §4 FLOW-04 权限系统（`flow-permission` → `04-permissions.md`）

```text
{AGENT_NAME} = flow-permission
{FLOW_ID}   = FLOW-04
{DOC_FILE}  = 04-permissions.md
{HANDOFFS}  = H-LOOP-TO-PERMISSION(←FLOW-03)、H-PERM-TO-TOOL(→FLOW-07)、
              H-PERM-TO-BASH(→FLOW-05)、H-BASH-TO-PERM(←FLOW-05)、
              H-PERM-TO-FILE(→FLOW-06)、H-PERM-TO-AGENT(→FLOW-07)

## 任务
回答一个问题：**每一次工具调用之前，allow / deny / ask 这个三元决定是怎么算出来的？
用户点「总是允许」之后，这个决定被记在哪、下次怎么命中？**

## scope_in（你的主战场）
- src/Tool.ts（Tool 类型 :362、Tool.call :379、Tool.checkPermissions :500）
- src/hooks/useCanUseTool.tsx（`export default` 在 :203，CanUseToolFn 类型 :27）
- src/hooks/toolPermission/（PermissionContext.ts、permissionLogging.ts、
  handlers/interactiveHandler.ts、handlers/coordinatorHandler.ts、handlers/swarmWorkerHandler.ts）
- src/utils/permissions/（9,409 行 24 文件：permissions.ts、permissionRuleParser.ts、PermissionRule.ts、
  PermissionMode.ts、PermissionResult.ts、PermissionUpdate.ts、PermissionUpdateSchema.ts、filesystem.ts、
  pathValidation.ts、bashClassifier.ts、classifierDecision.ts、denialTracking.ts、dangerousPatterns.ts、
  autoModeState.ts、bypassPermissionsKillswitch.ts、permissionSetup.ts、permissionsLoader.ts）
- src/components/permissions/（弹窗族，只讲「决定之后如何呈现与持久化」，不讲长相）
- src/services/policyLimits/（企业策略上限）

## scope_out（不要展开）
Bash 命令语义解析（FLOW-05）、文件工具具体读写（FLOW-06）、子 Agent 编排（FLOW-07）、UI 样式（FLOW-09）。

## 必须回答的具体问题
1. 权限判定的**完整决策链**：从 `canUseTool` 被主循环调用，到最终返回 decision，中间依次经过哪些判定？
   顺序为什么是这个顺序（deny 优先还是 allow 优先？规则 vs 分类器 vs 用户交互 谁先谁后）？
2. 权限模式（default / plan / bypassPermissions / auto / acceptEdits 等）各有哪几种？
   每个模式下 `checkPermissions` 的行为差异是什么？`PermissionMode.ts` 里的定义与 `getNextPermissionMode.ts` 的作用？
3. 规则（rule）的**来源与优先级**：`PermissionRuleSource` 有哪些取值？用户级 / 项目级 / 会话级如何合并？
   规则字符串（`Bash(npm run test:*)`、`Read(./src/**)`）是怎么被解析成匹配器的（permissionRuleParser.ts）？
4. 用户选「总是允许」后发生了什么？`PermissionUpdate.ts`（applyPermissionUpdates / persistPermissionUpdates /
   supportsPersistence）分别写到哪？为什么有些更新不能持久化？
5. `hooks/toolPermission/handlers/` 下的三个 handler（interactive / coordinator / swarmWorker）
   在什么条件下被选中？它们的差异是什么？
6. 分类器（classifier）是什么？`bashClassifier.ts` 与 `autoModeState.ts`、`classifierDecision.ts` 的关系？
   自动模式下的判定是同步还是异步等待？
7. `denialTracking.ts` 记录什么？连续拒绝会触发什么行为？
8. 权限弹窗返回值如何回到主循环？被拒绝时生成的 ToolResult 长什么样（`utils/messages.ts` 里的 REJECT_MESSAGE）？

## 特殊要求
- 必须给一张**决策顺序图**（flowchart），每个判定节点标出对应的文件:行号与「命中即终止」的标记。
- 第 5 节要给出 `PermissionDecision` / `PermissionRule` / `ToolPermissionContext` 三个类型的完整字段说明。
```

---

## §5 FLOW-05 Bash 工具与命令安全（`flow-bash` → `05-bash-tool.md`）

```text
{AGENT_NAME} = flow-bash
{FLOW_ID}   = FLOW-05
{DOC_FILE}  = 05-bash-tool.md
{HANDOFFS}  = H-PERM-TO-BASH(←FLOW-04)、H-BASH-TO-PERM(→FLOW-04)、H-PERM-TO-FILE(←FLOW-06 的路径校验共享)

## 任务
回答一个问题：**一段用户或模型给出的 shell 字符串，如何被解析成结构化命令、判定危不危险、
最终交给系统执行并把输出带回上下文？**

这是全仓库**第二大**的单一流程（24,717 行），也是安全设计最密集的地方。

## scope_in（你的主战场）
- src/tools/BashTool/（12,411 行 18 文件：BashTool.tsx:420、bashPermissions.ts:2621 行、
  bashSecurity.ts:2592 行、pathValidation.ts:1303 行、readOnlyValidation.ts:1990 行、
  bashCommandHelpers.ts、commandSemantics.ts、destructiveCommandWarning.ts、modeValidation.ts、
  BashToolResultMessage.tsx、commentLabel.ts）
- src/utils/bash/（12,306 行 23 文件：bashParser.ts:4436 行(ensureParserInitialized:39)、ast.ts:2679 行
  (parseForSecurity:381)、treeSitterAnalysis.ts、heredoc.ts、prefix.ts、shellQuote.ts、shellQuoting.ts、
  ShellSnapshot.ts、registry.ts、specs/、bashPipeCommand.ts、shellCompletion.ts）
- src/utils/shell/（readOnlyCommandValidation.ts:1893 行等）
- src/utils/execFileNoThrow.ts、src/utils/execSyncWrapper.ts、src/utils/process.ts、src/utils/genericProcessUtils.ts
- src/utils/background/（后台任务）

## scope_out（不要展开）
通用权限模型（FLOW-04，只讲 Bash 的**专属**部分）、PowerShell 工具（只在必要处一句带过对比）。

## 必须回答的具体问题
1. `BashTool`(420) 的输入 schema 有哪些字段？`run_in_background`、timeout、description 各自怎么用？
2. 命令解析的**三层**是什么？（词法/语法层 bashParser → 结构层 ast → 语义层 readOnlyValidation）
   为什么需要 tree-sitter 而不是正则？（找出代码注释里的理由）
3. `parseForSecurity`(381) 的返回值结构是什么（ParseForSecurityResult:42）？它提取了哪些信息
   （子命令、重定向、管道、heredoc、命令替换……）？
4. 安全判定的**判定顺序**：`bashCommandIsSafeAsync_DEPRECATED`(2426) 与 `bashCommandIsSafe_DEPRECATED`(2257)
   为什么标 DEPRECATED？新的路径是什么？
5. 危险命令/模式清单在哪（destructiveCommandWarning.ts、utils/permissions/dangerousPatterns.ts）？
   列出规则形态与命中后的行为。
6. 只读命令判定（readOnlyValidation.ts 1990 行）：什么算只读？`git` 的哪些子命令被特殊处理？
7. 权限规则前缀提取（bashPermissions.ts 的 getSimpleCommandPrefix:161、matchWildcardPattern:353、
   stripSafeWrappers:524）—— 复合命令（`a && b | c`）如何拆成可匹配的规则？
   `MAX_SUBCOMMANDS_FOR_SECURITY_CHECK = 50`(:103) 这个上限为什么存在？
8. 实际执行：用什么 exec 封装、如何避免 shell 注入、超时/中断/输出截断怎么处理？
9. 后台任务：`run_in_background` 如何脱离主循环、输出如何回读？
10. `ShellSnapshot.ts` 是干什么的？为什么需要快照 shell 环境？

## 特殊要求
- 必须有一个**示例剖析**小节：拿 3 个真实复杂命令（含管道+重定向+命令替换+heredoc），
  逐个展示解析结果结构与判定路径。
- 第 4 节锚点表**至少 18 条**。
```

---

## §6 FLOW-06 文件工具族与读取缓存（`flow-file` → `06-file-tools.md`）

```text
{AGENT_NAME} = flow-file
{FLOW_ID}   = FLOW-06
{DOC_FILE}  = 06-file-tools.md
{HANDOFFS}  = H-LOOP-TO-FILE(←FLOW-03)、H-PERM-TO-FILE(←FLOW-04)

## 任务
回答一个问题：**Read / Edit / Write / Glob / Grep 这五个工具，共享了哪些基础设施？
为什么「先 Read 才能 Edit」？大文件、二进制、图片、PDF 分别怎么处理？**

## scope_in（你的主战场）
- src/tools/FileReadTool/（FileReadTool.ts:337、imageProcessor.ts、limits.ts、prompt.ts、UI.tsx）
- src/tools/FileEditTool/（FileEditTool.ts:86）、src/tools/FileWriteTool/（FileWriteTool.ts:94）
- src/tools/GlobTool/（GlobTool.ts:57）、src/tools/GrepTool/（GrepTool.ts:160）
- src/tools/NotebookEditTool/
- src/utils/fsOperations.ts（safeResolvePath:138、isDuplicatePath:187、getPathsForPermissionCheck:288、NodeFsOperations:384）
- src/utils/fileReadCache.ts（fileReadCache:96）、src/utils/fileStateCache.ts、src/utils/fileRead.ts、
  src/utils/readFileInRange.ts、src/utils/fileHistory.ts
- src/utils/ripgrep.ts、src/utils/glob.ts、src/utils/path.ts
- src/utils/toolResultStorage.ts（大结果外置）、src/utils/attachments.ts（仅取「文件如何变成附件」部分）
- src/utils/pdf.ts、src/utils/pdfUtils.ts、src/utils/notebook.ts
- src/utils/git/、src/utils/gitDiff.ts（Edit 的 diff 展示与冲突检测依赖）

## scope_out（不要展开）
权限规则算法（FLOW-04）、UI 上的 diff 渲染组件（FLOW-09）、Bash 工具（FLOW-05）。

## 必须回答的具体问题
1. 五个工具如何共享**路径解析**？`safeResolvePath`(138) 防的是什么（`..` 穿越、符号链接、Windows 盘符）？
   `getPathsForPermissionCheck`(288) 为什么返回**多个**路径？
2. `fileReadCache`(96) 缓存什么、key 是什么、什么时候失效？`fileStateCache.ts` 与它的区别？
3. **「先 Read 才能 Edit」的强制点在哪**？给出行号。这条约束失败时的错误消息是什么？
4. `FileEditTool` 的字符串替换如何避免误替换？`old_string` 必须唯一吗？replace_all 的语义？
   编辑后的 diff 怎么算出来的？
5. 读取的**截断策略**：行数上限、字符上限、token 估算在哪（limits.ts）？超限时的提示语是什么？
6. 大工具结果外置（`toolResultStorage.ts`）：超过多少阈值落盘？落盘后如何在后续轮次重新读取？
7. 二进制/图片/PDF/Notebook 的分派逻辑：什么后缀走哪条路？图片如何压缩与 base64 化（imageProcessor.ts）？
8. `GrepTool` 与 `GlobTool` 如何调用 ripgrep？与内置 `grep` 的语义差异（glob 参数、`-A/-B` 上下文）？
   为什么不用 node 侧遍历？
9. 文件历史（`fileHistory.ts`）在什么时候快照？与 `/rewind` 命令的关系？

## 特殊要求
- 必须有一张「五工具 × 共享基础设施」的矩阵表，标出每个工具用到了哪些 utils。
- 第 5 节必须给出 `ToolResult` / `FileReadResult` 的实际类型结构。
```

---

## §7 FLOW-07 子 Agent 与多 Agent 编排（`flow-agent` → `07-subagent-swarm.md`）

```text
{AGENT_NAME} = flow-agent
{FLOW_ID}   = FLOW-07
{DOC_FILE}  = 07-subagent-swarm.md
{HANDOFFS}  = H-LOOP-TO-AGENT(←FLOW-03)、H-PERM-TO-AGENT(←FLOW-04)、H-AGENT-TO-LOOP(→FLOW-03)、
              H-LOOP-TO-TOOLS(←FLOW-03)、H-PERM-TO-TOOL(←FLOW-04)、H-EXT-TO-TOOLS(←FLOW-10)

## 任务
回答一个问题：**一个子 Agent 是怎么被拉起来的？它和主 Agent 共享什么、隔离什么？
「团队模式（swarm）」和「普通子 Agent」的差别在哪？权限怎么继承？**

## scope_in（你的主战场）
- src/tools/AgentTool/（6,782 行 20 文件：AgentTool.tsx:196、runAgent.ts:248、forkSubagent.ts、
  builtInAgents.ts、loadAgentsDir.ts、built-in/、resumeAgent.ts、prompt.ts、agentMemory.ts、
  agentMemorySnapshot.ts、agentToolUtils.ts、constants.ts、UI.tsx、agentColorManager.ts、agentDisplay.ts）
- src/utils/swarm/（7,548 行 22 文件：inProcessRunner.ts:883/:1544、spawnInProcess.ts、spawnUtils.ts、
  teamHelpers.ts、teammateInit.ts、teammateModel.ts、teammatePromptAddendum.ts、permissionSync.ts、
  leaderPermissionBridge.ts、reconnection.ts、backends/）
- src/coordinator/coordinatorMode.ts(369 行)
- src/tasks/（LocalMainSessionTask.ts、LocalAgentTask/、RemoteAgentTask/、InProcessTeammateTask/、
  LocalShellTask/、DreamTask/、stopTask.ts、types.ts）与 src/tasks.ts、src/Task.ts
- src/tools/TeamCreateTool/(:74)、TeamDeleteTool/、SendMessageTool/、TaskCreateTool/、TaskStopTool/、TaskOutputTool/
- src/utils/forkedAgent.ts（fork 语义）、src/utils/agentContext.ts、src/utils/agentId.ts、
  src/utils/agenticSessionSearch.ts、src/utils/inProcessTeammateHelpers.ts
- src/utils/teammateContext.ts、src/utils/teammateMailbox.ts、src/utils/directMemberMessage.ts
- src/commands/agents/、src/components/agents/、src/components/teams/（只讲机制，不讲长相）

## scope_out（不要展开）
主循环本身（FLOW-03）、单个工具的实现（FLOW-05/06）、UI 渲染细节（FLOW-09）。

## 必须回答的具体问题
1. `AgentTool`(196) 的输入 schema 有哪些字段？`agentType`、`fork`、`run_in_background` 的语义各是什么？
2. `runAgent`(248) 是 `async function*`，它内部怎么调用 `query()`(runAgent.ts:748)？
   子 Agent 与主 Agent 的 `query()` 调用**参数差异**是什么（工具集、权限上下文、system prompt、模型）？
3. 子 Agent 的**工具集**如何被裁剪（`ASYNC_AGENT_ALLOWED_TOOLS`、`filterDeniedAgents`）？
   它能不能再开子 Agent（嵌套深度限制在哪）？
4. 内置 agent 有哪些（built-in/ 目录）？自定义 agent 从哪加载（loadAgentsDir.ts）？格式是什么？
5. `forkSubagent.ts` 与普通 agent 的差别？fork 的「共享上下文的哪一部分」具体是怎么实现的？
6. **团队模式**：`TeamCreateTool`(74) 到 `runInProcessTeammate`(883) 的完整链路？
   什么是 leader / teammate？它们之间的通信通道是什么（mailbox? socket? in-process 队列）？
7. **权限继承**：子 Agent 遇到的权限请求如何转给 leader 代批？
   `leaderPermissionBridge.ts`（registerLeaderToolUseConfirmQueue）与 `permissionSync.ts` 的职责分工？
   三个 permission handler 中 coordinatorHandler / swarmWorkerHandler 分别服务哪种形态？
8. 后台任务：`LocalAgentTask` / `RemoteAgentTask` / `InProcessTeammateTask` 三者的生命周期？
   任务状态如何被主 UI 观察（`useTaskListWatcher`）？
9. `coordinatorMode.ts`(369) 是干什么的？它的 feature flag 是什么？开与不开的差异？
10. 子 Agent 的 transcript 存在哪（`getAgentTranscriptPath`、`setAgentTranscriptSubdir`）？

## 特殊要求
- 必须画一张**三种形态对比图**：普通子 Agent / fork / 团队成员（in-process） / 远程 Agent。
  维度：进程、上下文来源、权限归属、通信方式、结果回传。
- 第 4 节锚点表**至少 18 条**。
```

---

## §8 FLOW-08 斜杠命令与输入分流（`flow-command` → `08-commands.md`）

```text
{AGENT_NAME} = flow-command
{FLOW_ID}   = FLOW-08
{DOC_FILE}  = 08-commands.md
{HANDOFFS}  = H-UI-TO-COMMAND(←FLOW-09)、H-COMMAND-TO-EXT(→FLOW-10)、H-UI-TO-LOOP(←FLOW-09)

## 任务
回答一个问题：**用户敲下的那一行字，在哪一个判断处被分成「斜杠命令」「bash 模式」「普通提示」三条路？
命令列表是怎么拼出来的、可用性怎么过滤、执行后怎么回到主循环？**

## scope_in（你的主战场）
- src/commands.ts（754 行：INTERNAL_ONLY_COMMANDS:225、builtInCommandNames:348、
  meetsAvailabilityRequirement:417、getCommands:476、clearCommandMemoizationCaches:523、
  getMcpSkillCommands:547、getSkillToolCommands:563）
- src/utils/handlePromptSubmit.ts（120）
- src/utils/processUserInput/（输入预处理）
- src/utils/messageQueueManager.ts、src/utils/queueProcessor.ts（命令队列）
- src/commands/（101 项，26,449 行）—— **不要逐个子目录写**，按功能族归类
  （会话类 / 配置类 / 权限类 / git 类 / 认证类 / 诊断类 / 扩展管理类 / 内测类），每族举 2-3 个代表并给锚点
- src/utils/immediateCommand.ts、src/utils/exampleCommands.ts、src/utils/promptCategory.ts
- src/commands/compact/、src/commands/context/、src/commands/cost/（作为复杂命令的例子各展开一个）

## scope_out（不要展开）
插件/技能/hook 的加载机制（FLOW-10，只讲「合并后的列表如何被消费」）、UI 输入框（FLOW-09）。

## 必须回答的具体问题
1. `handlePromptSubmit`(120) 的完整分支：斜杠命令 / `!` bash 模式 / `#` 记忆 / `@` 文件引用 / 普通 prompt，
   每个分支的判定条件与去向（给行号）。
2. `Command` 类型有哪些字段？`isEnabled`/`isHidden`/`allowedTools`/`userFacingName` 之类各起什么作用？
3. `getCommands`(476) 合并了哪几路来源？（内置 + 插件 + 技能 + MCP + 用户自定义）
   合并顺序与去重规则是什么？`builtInCommandNames`(348) 与 `INTERNAL_ONLY_COMMANDS`(225) 的作用？
4. `meetsAvailabilityRequirement`(417) 过滤什么（订阅等级、feature flag、平台）？
5. 命令执行后如何影响主循环：直接返回消息 / 注入 prompt / 修改 AppState / 退出 / 重新渲染？
   各举一例并给锚点。
6. 命令队列（messageQueueManager / queueProcessor）：什么时候排队、什么时候消费？
   用户输入被排队的条件是什么？
7. 一个复杂命令的完整剖析：选 `/compact` 或 `/context`，从命令定义到执行到状态更新走一遍。
8. 命令的 memoize 缓存（clearCommandMemoizationCaches:523）在什么时候必须清？
9. 哪些命令受 feature flag 控制？列出 5 个以上。

## 特殊要求
- 必须有一张**命令族分类表**（族 | 代表命令 | 代码位置 | 共同点），覆盖 `commands/` 下 101 项的主要部分。
- 必须明确：`cli/` 目录**不是**斜杠命令，是进程级前端（避免与 FLOW-11 混淆）。
```

---

## §9 FLOW-09 终端 UI：REPL 与自研 Ink（`flow-ui` → `09-tui-repl.md`）

```text
{AGENT_NAME} = flow-ui
{FLOW_ID}   = FLOW-09
{DOC_FILE}  = 09-tui-repl.md
{HANDOFFS}  = H-BOOT-TO-UI(←FLOW-01)、H-UI-TO-LOOP(→FLOW-03)、H-UI-TO-COMMAND(→FLOW-08)

## 任务
回答一个问题：**一个流式 token 从 SSE 抵达，到终端屏幕上前景色块变化，经过了几层？
这套自研的 Ink 与社区版 ink 有什么本质不同？**

这是全仓库**最大**的单一子系统（components 81,546 + ink 19,842 + screens 5,977 ≈ 10.7 万行）。

## scope_in（你的主战场）
- src/ink/（19,842 行 48 文件）：ink.tsx(Ink 类:76)、root.ts(wrappedRender:107、renderSync:76)、
  reconciler.ts（自定义 React reconciler）、renderer.ts、render-node-to-output.ts、render-to-screen.ts:59、
  output.ts、screen.ts、log-update.ts、frame.ts、layout/、events/、focus.ts、hit-test.ts、
  parse-keypress.ts、measure-text.ts、stringWidth.ts、wrap-text.ts、selection.ts、terminal.ts、
  terminal-querier.ts、termio/、optimizer.ts、dom.ts、instances.ts
- src/native-ts/yoga-layout/index.ts（2578 行，布局引擎）
- src/components/（81,546 行 389 项）：App.tsx:19、Messages.tsx:741、Message.tsx、MessageRow.tsx、
  VirtualMessageList.tsx、PromptInput/（PromptInput.tsx、inputModes.ts、inputPaste.ts、useMaybeTruncateInput.ts）、
  StructuredDiff.tsx、Markdown.tsx、MarkdownTable.tsx、HighlightedCode/、ToolUseLoader.tsx、
  permissions/（只讲与权限流程的 UI 契约）、tasks/、agents/、teams/、design-system/、ui/
- src/screens/（REPL.tsx:572、Doctor.tsx、ResumeConversation.tsx）
- src/state/（AppStateStore.ts:89(AppState 类型)/:456(getDefaultAppState)、AppState.tsx、onChangeAppState.ts、selectors.ts、store.ts）
- src/hooks/（只挑 UI 相关的：useTextInput、useArrowKeyHistory、useVirtualScroll、useTerminalSize、
  useDoublePress、useGlobalKeybindings 等，不要写全部的 85 个）
- src/keybindings/、src/vim/、src/outputStyles/、src/ink/components/

## scope_out（不要展开）
业务逻辑（命令/工具/权限的执行语义）、IDE 桥接的 UI、voice/buddy 这类彩蛋。

## 必须回答的具体问题
1. **渲染管线**：React 元素 → 自定义 reconciler → 布局（yoga）→ render-node-to-output → screen buffer →
   差量刷到终端。每一层给入口符号与行号，画一张管线图。
2. 为什么需要**自研 reconciler**（`ink/reconciler.ts`）而不能直接用 react-dom？它实现了哪些 host config 方法？
3. `wrappedRender`(107) 里那句 `await Promise.resolve()` 的注释解释了什么 bug？（原文引用并翻译）
4. **差量刷新**：`log-update.ts` / `screen.ts` 如何避免全屏重绘？哪些情况下会退化？滚动区（scrollback）如何维护？
5. `OffscreenFreeze.tsx`、`VirtualMessageList.tsx` 解决什么性能问题？长会话下消息列表如何虚拟化？
6. 流式消息：token 增量到达时，哪些组件重渲染、哪些被 memo 掉？`Messages.tsx`(741) 的 memo 比较函数比较了什么？
7. 输入框：`PromptInput/` 如何处理多行、粘贴、`@` 补全、`!` 模式、历史搜索？光标与选中区怎么实现？
8. 状态管理：AppState 是什么结构（AppStateStore.ts:89）？为什么用外部 store 而不是 Context？
   一次 state 变更如何触发重渲染（onChangeAppState.ts:43）？
9. 键位系统：`keybindings/` 与 `ink/parse-keypress.ts`、`useGlobalKeybindings` 的关系？vim 模式在哪切入？
10. 主题与配色（`ink/styles.ts`、`colorize.ts`、`outputStyles/`）：如何做到终端兼容？

## 特殊要求
- 这条流程**不要**写成一堆组件清单。核心是「管线」。
- 必须画两张图：① 渲染管线图（含行号）② 一次按键事件的分发图。
- 第 4 节锚点表**至少 20 条**。
```

---

## §10 FLOW-10 扩展系统：插件 / 技能 / hooks（`flow-ext` → `10-extensions.md`）

```text
{AGENT_NAME} = flow-ext
{FLOW_ID}   = FLOW-10
{DOC_FILE}  = 10-extensions.md
{HANDOFFS}  = H-COMMAND-TO-EXT(←FLOW-08)、H-EXT-TO-TOOLS(→FLOW-07)

## 任务
回答一个问题：**插件、技能、hooks 这三类扩展，共用哪些机制？它们各自的 manifest 长什么样、
什么时候加载、出错了怎么办、信任边界在哪？**

## scope_in（你的主战场）
- src/utils/plugins/（20,521 行 44 文件：pluginLoader.ts:1147(loadPluginManifest)、
  marketplaceManager.ts:2643 行、schemas.ts:1681 行、installedPluginsManager.ts:1268 行、
  mcpbHandler.ts、loadPluginCommands.ts、validatePlugin.ts、mcpPluginIntegration.ts、
  pluginInstallationHelpers.ts、marketplaceHelpers.ts）
- src/skills/（bundledSkills.ts、loadSkillsDir.ts:createSkillCommand:270、parseSkillFrontmatterFields:185、
  getSkillsPath:78、mcpSkillBuilders.ts、bundled/）
- src/utils/hooks.ts（5,022 行：getMatchingHooks:1603、shouldSkipHookDueToTrust:286、
  createBaseHookInput:301、getPreToolHookBlockingMessage:1882 及各 HookMessage）
- src/utils/hooks/（execAgentHook.ts 等具体 hook 执行器）
- src/plugins/（如果存在，插件运行时）
- src/tools/SkillTool/（:1477 行）
- src/services/plugins/
- src/commands/plugin/（7,575 行，管理命令，只讲契约不讲 UI）

## scope_out（不要展开）
MCP 协议本身（只讲「MCP 工具/资源如何变成 Tool 与 Command」这一层）、命令列表合并（FLOW-08 已讲）。

## 必须回答的具体问题
1. **三类扩展的对比表**：载体（目录/manifest 文件）、入口符号、加载时机（启动/首次使用/热重载）、
   声明的能力（工具/命令/skill/hook/MCP server）、隔离级别。这是本文档的核心。
2. 插件的 manifest schema（schemas.ts）有哪些字段？`loadPluginManifest`(1147) 的校验与失败处理？
3. 插件从哪里来：本地目录、marketplace、官方注册表、mcpb 包？`marketplaceManager.ts` 的模型是什么？
   安装/更新/卸载的状态存在哪（installedPluginsManager.ts）？
4. 技能（skill）：SKILL.md 的 frontmatter 有哪些字段（parseSkillFrontmatterFields:185）？
   技能如何变成 Command（createSkillCommand:270）？bundled 技能与用户技能的区别？
5. hooks：有哪几类 hook 事件（PreToolUse / PostToolUse / Stop / UserPromptSubmit / SessionStart / SessionEnd…）？
   给完整枚举与行号。`getMatchingHooks`(1603) 的匹配规则（matcher 语法）是什么？
6. hook **失败与阻塞**的语义：`blockingError` 如何中断主循环？`shouldSkipHookDueToTrust`(286) 防的是什么？
   hook 的超时（`getSessionEndHookTimeoutMs`:176）怎么算？
7. `execAgentHook.ts` 是什么？hook 里能再起一个 agent 吗（`for await (const message of query(...))` :167）？
8. 信任模型：插件/技能/hook 在什么条件下被执行？哪些属于「未信任不执行」？
9. 扩展如何影响工具调用链：`H-EXT-TO-TOOLS` 的具体接入点在哪一行？
10. 热重载（`/reload-plugins` 命令）做了什么？

## 特殊要求
- 第 5 节必须给出三类 manifest 的**最小可用示例**（结构照抄代码里的 schema，不要自创）。
- 必须有一节「扩展的失败模式」：manifest 非法、hook 超时、插件目录缺失、marketplace 不可达，各怎么处理。
```

---

## §11 FLOW-11 IDE 桥接与无头模式（`flow-frontend` → `11-bridge-headless.md`）

```text
{AGENT_NAME} = flow-frontend
{FLOW_ID}   = FLOW-11
{DOC_FILE}  = 11-bridge-headless.md
{HANDOFFS}  = H-BOOT-TO-FRONTEND(←FLOW-01)、H-LOOP-TO-FRONTEND(←FLOW-03)

## 任务
回答一个问题：**同一套内核，如何同时服务「终端交互」「IDE 扩展」「无头 SDK/print」「远程会话」四种前端？
每种前端的输入输出边界在哪、权限怎么走？**

## scope_in（你的主战场）
- src/bridge/（12,613 行 31 文件：bridgeMain.ts(runBridgeLoop:141、bridgeMain:1980、runBridgeHeadless:2810)、
  bridgeMessaging.ts、bridgePermissionCallbacks.ts、bridgeConfig.ts、bridgeApi.ts、bridgePointer.ts、
  bridgeStatusUtil.ts、bridgeUI.ts、bridgeDebug.ts、bridgeEnabled.ts、capacityWake.ts、codeSessionApi.ts、
  createSession.ts、envLessBridgeConfig.ts、flushGate.ts、inboundAttachments.ts、inboundMessages.ts、
  initReplBridge.ts、jwtUtils.ts、pollConfig.ts、pollConfigDefaults.ts、remoteBridgeCore.ts、
  replBridge.ts:2406、replBridgeHandle.ts、replBridgeTransport.ts、sessionIdCompat.ts、sessionRunner.ts、
  trustedDevice.ts、types.ts、workSecret.ts）
- src/cli/（12,353 行：print.ts(5594 行：runHeadless:455、createCanUseToolWithPermissionPrompt:4149、
  getCanUseToolFn:4267、handleMcpSetServers:5353)、structuredIO.ts、ndjsonSafeStringify.ts、remoteIO.ts、
  transports/、handlers/、exit.ts、update.ts）
- src/entrypoints/sdk/（agentSdkTypes.ts、coreSchemas.ts:1889 行）与 src/entrypoints/cli.tsx、mcp.ts
- src/remote/（RemoteSessionManager.ts、remotePermissionBridge.ts、sdkMessageAdapter.ts、SessionsWebSocket.ts）
- src/server/（directConnectManager.ts、createDirectConnectSession.ts、types.ts）
- src/utils/teleport.tsx、src/utils/teleport/、src/utils/deepLink/、src/utils/ide.ts、src/utils/jetbrains.ts
- src/utils/mailbox.ts、src/utils/concurrentSessions.ts、src/utils/sessionIngressAuth.ts
- src/commands/bridge/、src/commands/ide/、src/commands/teleport/、src/commands/desktop/、src/commands/mobile/

## scope_out（不要展开）
主循环（FLOW-03）、终端 Ink 渲染（FLOW-09）、IDE 扩展侧实现（不在本树）。

## 必须回答的具体问题
1. **四种前端的输入输出对比表**：进程形态、输入源、输出 sink、权限交互方式、状态承载。
   这是本文档的骨架。
2. 桥接的消息协议（bridgeMessaging.ts）：消息类型枚举、序列化格式、有没有版本协商？
3. JWT 与 trustedDevice：桥接怎么鉴权？token 从哪来、多久过期、怎么刷新？
4. `runBridgeLoop`(141) 的循环结构：poll 还是 push？`capacityWake.ts` 是什么？
5. 无头模式 `runHeadless`(455)：输入格式（`--print` / `--input-format stream-json`）？输出 NDJSON 的结构？
   无头模式如何做权限（`createCanUseToolWithPermissionPrompt`:4149 —— 没有 UI 时它弹什么）？
6. `QueryEngine` 在这两个前端里怎么被复用？`H-LOOP-TO-FRONTEND` 的具体接口是哪一行？
7. SDK 入口（entrypoints/sdk/）：暴露了哪些类型与函数？与 CLI 的关系？
8. 远程会话（remote/ + server/）：WebSocket 协议、会话恢复、与桥接的区别与重叠？
9. teleport：把会话搬到另一台机器，靠什么传递状态（`utils/teleport.tsx`）？

## 特殊要求
- 必须画一张**四前端拓扑图**（内核在中间，四个前端在外围，标出各自边界符号）。
- 必须明确回答：**桥接（bridge）与远程会话（remote/server）是不是同一套东西？**（依据代码，不要猜）
```

---

## §12 FLOW-12 模型 API 出站链路与遥测（`flow-api` → `12-api-telemetry.md`）

```text
{AGENT_NAME} = flow-api
{FLOW_ID}   = FLOW-12
{DOC_FILE}  = 12-api-telemetry.md
{HANDOFFS}  = H-LOOP-TO-API(←FLOW-03)、H-API-TO-LOOP(→FLOW-03)

## 任务
回答一个问题：**一次模型调用从「主循环决定发请求」到「第一个 token 返回」，
中间做了哪些准备、失败了怎么重试、花了多少钱、上报了什么？**

## scope_in（你的主战场）
- src/services/api/（10,477 行 20 文件：claude.ts(3419 行：queryModelWithStreaming:752、
  queryModelWithoutStreaming:709、userMessageToMessageParam:588、assistantMessageToMessageParam:633、
  getCacheControl:358、getExtraBodyParams:272、configureTaskBudgetParams:479)、client.ts、
  withRetry.ts、errors.ts、errorUtils.ts、usage.ts、logging.ts、bootstrap.ts、filesApi.ts、
  sessionIngress.ts、promptCacheBreakDetection.ts、metricsOptOut.ts、referral.ts、grove.ts）
- src/utils/betas.ts（beta header）
- src/services/analytics/（4,040 行：index.ts:logEvent:133、growthbook.ts、metadata.ts）
- src/utils/telemetry/（4,044 行）
- src/cost-tracker.ts(323)、src/utils/modelCost.ts、src/services/tokenEstimation.ts
- src/services/rateLimitMessages.ts、claudeAiLimits.ts、claudeAiLimitsHook.ts、rateLimitMocking.ts、mockRateLimits.ts
- src/services/policyLimits/（上限策略）
- src/utils/diagLogs.ts、src/utils/debug.ts、src/utils/apiPreconnect.ts、src/utils/http.ts、src/utils/proxy.ts、src/utils/mtls.ts
- src/services/tools/toolUseSummary/、src/services/PromptSuggestion/（作为「额外的小模型调用」的例子）

## scope_out（不要展开）
主循环控制流（FLOW-03）、认证 token 获取（FLOW-02，本流程只消费）。

## 必须回答的具体问题
1. 请求体是怎么组装的？`queryModelWithStreaming`(752) 内部按顺序做了哪些事（给行号）？
2. prompt caching：`getCacheControl`(358) 的 cache_control 打在哪些位置？`getPromptCachingEnabled`(333) 的判定依据？
   `promptCacheBreakDetection.ts` 在监测什么？
3. 重试：`withRetry.ts` 的策略（次数、退避、哪些错误重试哪些不重试）？
   与主循环里的 `while (attemptWithFallback)`(query.ts:654) 是**两层**重试吗？各自负责什么？
4. 错误分类：`errors.ts` / `errorUtils.ts` 定义了哪些错误类型？哪些会触发降级（fallback model）？
   哪些会触发 rate-limit-options？
5. 流式解析：SSE 如何被消费？增量 delta 如何拼成完整消息？中途断开怎么办？
6. usage 与成本：token 计数从哪来（API 返回 vs 本地估算）？`cost-tracker.ts` 的记录粒度？
   `tokenEstimation.ts` 的估算算法是什么？
7. 遥测：`logEvent`(133) 的调用密度如何（举个统计）？事件名有没有命名规范？
   哪些信息被明确禁止上报（找 `AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS` 这类类型标记）？
8. 第三方 provider：Bedrock / Vertex / 代理 / mTLS 的差异在哪个文件分支？
9. 限流与配额：用户看到 rate limit 时，内部走的是哪条路径？
10. `apiPreconnect.ts` 预热的是什么？为什么要在启动时做？

## 特殊要求
- 必须画一张**出站链路时序图**（含重试回环、降级分支、usage 回填）。
- 第 5 节必须给出请求体（`MessageParam` 系列）与流式事件的实际类型结构。
- 关于遥测：**只描述代码里存在什么**，不要评价好坏。
```

---

## §13 提示词拼装示例（总控照抄即可）

一次 `subagent` 调用的 prompt 结构：

```text
<§0 通用前缀，把 {AGENT_NAME} {FLOW_ID} {DOC_FILE} {HANDOFFS} 全部替换掉>

---

<§N 对应任务块>
```

注意：
- `{HANDOFFS}` 里的每一个 anchor_id，子 Agent 需要自己去 `01-contract.md` §二 / `00-execution-plan.md` §四
  查 `to` 的实测行号 —— **提示词里不直接把行号给它**，强迫它自己 `grep` 一遍，这是防幻觉的关键设计。
- 每批 4 个 Agent，同一批内的提示词**没有任何共享状态**，可以真并行。
