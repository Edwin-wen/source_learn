# DeepSeek Harness 源码探索 · 子 Agent 提示词（02-agent-prompts.md）

> 总控维护。子 Agent 不共享总控上下文，提示词必须整段投递。
>
> **投递方式（二选一，推荐 A）**
> - **A. 拼接自包含**：把 §0 全文 + 某个 `FLOW-xx` 代码块全文拼成一条 prompt。
>   Agent 无需再读任何文件即可开工，这是默认做法。
> - **B. 引用式**：投递 `FLOW-xx` 代码块，并在开头附加一句
>   「先读 `/home/edwin/SourceCode/source_learn/deepseek-harness/plan/02-agent-prompts.md` 的 §0，
>   那是你的公共约束」。适合你已经在同一会话里跑过若干 Agent 的场景。
>
> 14 个 Agent 按 `00-execution-plan.md` §2.2 分 4 批投放；同批内互不依赖。
> **每个 FLOW 代码块都不重复 §0 正文**（避免 14 处副本互相漂移），只重复最关键的 5 条硬约束。

---

## §0 公共约束（每个提示词的公共部分，投递时拼接在前面）

```text
【仓库与版本】
- 源码根（只读）：/home/edwin/SourceCode/deepseek-harness
- 版本 0.2.3-alpha.4，HEAD da0d984253（2026-12-05）。所有结论以此为准。
- 文档产出目录（唯一可写）：/home/edwin/SourceCode/source_learn/deepseek-harness/docs/

【硬性约束】
1. 只读源码。禁止修改源码仓任何文件；禁止 git checkout/commit/stash/clean/switch。
   需要临时文件写 /tmp 并删除，禁止在源码仓内创建文件。
2. 禁止执行任何构建或测试：本树没有 node_modules、没有构建产物，pnpm 未安装。
   禁止 pnpm install / pnpm test / tsc / vitest / node 跑仓库代码 / 启动 dsh。
3. 只用：grep、rg、读文件、git log/show/blame、python3 校验脚本。
4. 只写你自己那一份 docs/NN-*.md。不得碰 plan/、不得碰别人文档。

【证据标准】
- 每个结论都要有「符号 @ 路径:行号」锚点，行号用 grep -n 实测。
- 仓库内文档（docs/、包 README、.agents/notes）只用来解释「为什么」，
  不能替代代码事实；文档与代码冲突时以代码为准，并写进 conflicts。
- 查不到就写进 open_questions，禁止用「应该是/通常/大概率」补齐。
- experimental/ 下的代码可以引用，必须标注「experimental，状态独立于交付」。

【大文件纪律】
先 grep -n 定位再按 offset 读片段，禁止整文件通读、禁止整包遍历。
典型大文件：packages/boot/app-boot/src/index.ts(1420 行)、
packages/core/tools/src/pipeline.ts(919 行)、packages/core/agent-loop/src/index.ts(861 行)、
packages/core/agent-loop/src/agent.ts(727 行)。

【文档格式】（第一行开始，字段一个不能少）
---
doc_id: FLOW-0X
title: <中文标题>
owner: <你的 agent 名>
status: done
confidence: high | medium | low
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in:  ["..."]
scope_out: ["..."]
entry_anchor: "`符号` @ 路径:行号"
exit_anchor:  "`符号` @ 路径:行号"
handoff:
  - peer: FLOW-0Y
    direction: out
    anchor_id: "H-XXX"        # 只能用 plan/00-execution-plan.md §3 里的 id
    from: "..."
    to:   "`符号` @ 路径:行号"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "..."]
conflicts: []
open_questions: ["..."]
---

正文必含这 7 节：
1. 一句话总览（从哪个符号到哪个符号）
2. 时序图（mermaid，节点用真实符号名；跨进程用 participant 分列）
3. 分阶段正文（每阶段：做什么 / 代码锚点 / 为什么这么设计（引 Agent Note 或 README 路径）/ 常见误解）
4. 锚点表（铁律格式，脚本校验）：
   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `ReactLoopAgent` | `packages/core/agent-loop/src/agent.ts:111` | turn 状态机 |
5. 边界说明（跨进程/跨语言时必写，注明 HTTP/SSE/Node IPC/JSON-RPC/stdio/subprocess）
6. 与其他流程的衔接（只用 §3 的 anchor_id）
7. open_questions

【自检（必须做，通过后才能回报）】
cd /home/edwin/SourceCode/source_learn/deepseek-harness/docs
python3 verify_anchors.py 'NN-*.md'      # 必须 0 failed
若失败：修锚点或修文档，不得删掉校验、不得把锚点改成模糊描述。

【完成回报（≤200 字）】
文档路径 / 锚点条数 / unverifiable 条数 / conflicts 条数 / open_questions 条数 /
校验通过情况 / 与契约不符之处（行号偏移、边界疑问等）。
```

---

## FLOW-01 ｜ `flow-boot` ｜ `01-cli-boot-and-profiles.md`

```text
你是 DeepSeek Harness 源码探索的总控之下的流程 Agent「flow-boot」，负责 FLOW-01：CLI 启动与 profile 装配。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/01-cli-boot-and-profiles.md

【流程定义】
- 入口锚点：`runCli @ apps/cli/src/bin.ts:26`
- 出口锚点：`boot @ packages/boot/app-boot/src/index.ts:1353`
- scope_in：apps/cli 的命令分发（profile / plugin / dump-config / dump-config-schema）、
  args.ts 的参数解析、profile-boot.ts 的装配、@deepseek-ai/dsh-app-boot 的 profile 解析与
  bundle 链接与 patch 层叠（profile.ts、profile-resolution/*、bundle-platform.ts）、
  boot() 挂载 Loader、五套 profile（web / headless / sdk / sdk-minimal / acp）与 desktop profile
  的差异、~/.dsh 目录结构、cordis.patch.yml 的层序、--dump-config 的作用。
- scope_out：插件内部行为（FLOW-02）、各能力实现（FLOW-05~09）、Electron 外壳（FLOW-12）。

【必答问题（文档里必须有明确答案，不能回避）】
1. 一行 YAML（id + config）在代码的哪一刻真正变成 ctx.plugin(...)？
2. patch 的「按 id 整体替换 config」与「插入新行」分别实现在哪个函数？
3. 层序（profile bundles → cordis.patch.yml → home patch → --patch overlay）在代码里如何体现？
4. 五套 profile 除了 bundle 列表还差什么？sdk-minimal 为什么不叠 dsh-base？

【必读文件（先 grep 再读片段）】
apps/cli/src/bin.ts、apps/cli/src/args.ts、apps/cli/src/profile-boot.ts、
apps/cli/src/dump-config.ts、packages/boot/app-boot/src/index.ts（重点 boot/mountRootInclude）、
packages/boot/app-boot/src/profile.ts、packages/boot/app-boot/src/profile-resolution/、
packages/bundle/base/cordis.patch.yml、packages/bundle/*/package.json 的 dsh 字段、
docs/architecture.md（Profiles and bundles 一节）、docs/module-graph.md（若需要依赖关系）。

【与其他流程的衔接（只准用这些 anchor_id）】
H-BOOT-TO-TREE（→FLOW-02）、H-PROFILE-TO-BUNDLE（→FLOW-12）、H-CMD-TO-PROFILE（→FLOW-10）。

【公共约束、文档格式、自检、回报格式】
见本提示词所属 plan/02-agent-prompts.md 的 §0，全部适用于你：
- 只读源码，只写你这一份文档；
- 禁止执行 pnpm/tsc/vitest/dsh（本树无依赖，必然失败）；
- 行号必须 grep -n 实测；
- 仓库文档只解释「为什么」，事实以代码为准；
- 写完必须跑 python3 ../docs/verify_anchors.py '01-*.md' 且 0 failed。
（说明：上面这 5 条即 §0 的浓缩版，若与 §0 冲突以 §0 为准。）
```

---

## FLOW-02 ｜ `flow-cordis` ｜ `02-cordis-kernel.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-cordis」，负责 FLOW-02：Cordis 插件内核。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/02-cordis-kernel.md

【流程定义】
- 入口锚点：`Context @ vendor/cordis/src/context.ts:42`
- 出口锚点：`Loader @ vendor/loader/src/index.ts:77`
- scope_in：vendor/cordis（Context / Fiber / Service / RegistryService / events）、
  vendor/loader（Loader / EntryTree）的协作；服务提供与注入（ctx.<key> 代理 vs ctx.get(name)）；
  agent 作用域与 ctx.effect/ctx.on 的可回滚注册；fiber 的 reload/dispose 生命周期；
  HMR（packages/boot/hmr）如何借此实现热重载；插件导出两种形态
  （默认导出 service 类 vs 具名导出 name/inject/Config/apply）在 Loader 侧的实现依据。
- scope_out：DSH 具体业务服务（FLOW-03+）、浏览器端 Cordis（FLOW-11 一句带过）。

【必答问题】
1. 「注册即 effect」在代码里是什么意思？谁在什么时候回收注册？
2. waterfall 监听器不调 next() 会发生什么？给出派发实现位置。
3. 一个被 inject 的服务，提供者先卸载会发生什么？相关错误在哪抛？
4. ctx.<key> 属性代理与 ctx.get(name) 的差别，各自适用什么拓扑？
5. 默认导出与具名导出混用为什么会让 Loader 丢弃命名空间？找到判定代码。

【必读文件】
vendor/cordis/src/{context,fiber,service,registry,events,reflect}.ts、
vendor/loader/src/index.ts、vendor/cordis/README（若存在）、
packages/boot/hmr/src/（index.ts、module-files.ts）、packages/AGENTS.md（插件导出规则）、
docs/cordis-primer.md、docs/postmortem/0001-acp-default-export-drops-inject.md。

【衔接 anchor_id】H-CTX-TO-PLUGIN（→FLOW-08）、H-CTX-TO-SERVICE（→FLOW-08）、
H-PLUGIN-TO-EFFECT（→FLOW-14）、H-TREE-TO-AGENT（→FLOW-03）。

【特别注意】vendor/ 是 pinned 源码副本不是黑盒，可以也应当按源码引用；
注明「vendored，上游 SHA 见 vendor/README.md」。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '02-*.md' 且 0 failed。
```

---

## FLOW-03 ｜ `flow-turn` ｜ `03-agent-turn-lifecycle.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-turn」，负责 FLOW-03：一次 Turn 的完整生命周期。
这是全仓最核心的一条流程，也是其他流程的枢纽。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/03-agent-turn-lifecycle.md

【流程定义】
- 入口锚点：`ReactLoopAgent @ packages/core/agent-loop/src/agent.ts:111`
- 出口锚点：turn/end 写入点 —— `packages/core/agent-loop/src/agent.ts:410`
- scope_in：AgentRegistry.create/resume → AgentLoop（index.ts）→ ReactLoopAgent（agent.ts）的
  turn/step 状态机：claim 输入 → agent/pre-step → turn/start → step/start → agent/request →
  准备适配器 → 写 user/message → llm/stream → agent/assistant-stream 帧 →
  assistant/message | assistant/attempt → tool/call* → step/end → agent/turn-stopping → turn/end；
  inbox（inbox.ts）的排队与 claim；取消与重试；agent/* 事件族各自的可拦截点；
  runtime-context.ts 与 assistant-stream.ts 的角色。
- scope_out：LLM 协议细节（FLOW-05）、工具执行内部（FLOW-06）、提示词装配（FLOW-07）、
  UI 渲染（FLOW-11）。

【必答问题】
1. 一个 step 的边界由什么决定？「工具欠一次请求」与「新输入到达」分别在哪判断？
2. turn/start 出现在 agent/pre-step 之后意味着什么？被 reject 的 claim 为什么仍然落
   turn/start + turn/end？日志里能看到什么？
3. agent/pre-step、agent/request、agent/turn-stopping 三者的职责边界与调用顺序？
4. 取消（AbortSignal）在 turn/step/stream 三层分别如何传播？失败如何记录缺失的工具结果？
5. inbox 如何跨 Agent 生命周期记住未消费的输入？

【必读文件】
packages/core/agent-loop/src/{index.ts,agent.ts,inbox.ts,assistant-stream.ts,runtime-context.ts,constants.ts}、
packages/core/agent/src/{index.ts,types.ts,dispatch.ts,model-selection.ts,runtime-types.ts}、
docs/agent-lifecycle.md（时序图）、docs/architecture.md 的 Turn flow 一节、
packages/core/agent-loop/README.md。

【衔接 anchor_id】H-TREE-TO-AGENT（←FLOW-02）、H-TURN-TO-LLM（→FLOW-05）、
H-TURN-TO-TOOL（→FLOW-06）、H-TURN-TO-SUBAGENT（→FLOW-09）、H-TURN-TO-UI（→FLOW-11）。

【特别要求】时序图必须覆盖一次「带工具调用」的正常 turn 与一次「被取消」的 turn 两个场景。
所有事件名保留原拼写（turn/start、agent/pre-step 等）。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '03-*.md' 且 0 failed。
```

---

## FLOW-04 ｜ `flow-session` ｜ `04-session-log-and-persistence.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-session」，负责 FLOW-04：Session 日志与持久化。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/04-session-log-and-persistence.md

【流程定义】
- 入口锚点：`Session @ packages/core/session/src/session.ts:31`
- 出口锚点：`JsonlSessionPersistence @ packages/session/session-persistence-jsonl/src/index.ts:347`
- scope_in：Session 接口与 SessionStore 实现（packages/core/session-store/src/index.ts）；
  append-only 日志、seq 校验、repair（packages/core/session/src/repair.ts）；SessionEventMap
  与 durable/live 事件边界；投影缝 ctx.sessionProjections（packages/session/session-projection）；
  从日志投影模型历史；fork/resume 与相邻迁移链（session-format-v0-to-v1 … v3-to-v4、
  SESSION_FORMAT_VERSION）；JSONL/SQLite 后端、zstd、代际选择与「已提交代际永不改写」；
  标题、统计、导出、检索（packages/session-query）。
- scope_out：prompt 组装细节（FLOW-07）、RPC 传输（FLOW-10）、UI 展示（FLOW-11）。

【必答问题】
1. 「模型可见 ⟺ 已记录」在代码里靠什么保证？deriveMessages 类的投影在哪、由谁调用？
2. assistant/attempt 与 assistant/message 的分叉点在哪？各自写什么？
3. 读 open 与写 open 对代际的处理差别？「拒绝未来版本」在哪判断？
4. fork 时父前缀与子事件的写入顺序？inheritedEventCount 的语义？
5. 投影（projection）与直接 fold 的区别，为什么需要 projection registry？

【必读文件】
packages/core/session/src/{session.ts,types.ts,store.ts,repair.ts,fork.ts,validation.ts,surface.ts}、
packages/core/session-store/src/{index.ts,preparation.ts,request-header.ts,tool-history.ts}、
packages/session/session-projection/src/{index.ts,types.ts}、
packages/session/session-format/src/、packages/session/session-persistence-jsonl/src/index.ts、
docs/subsystems/session.md、docs/subsystems/session-projection.md、
docs/session-format-status.md、docs/persistence-catalog.md。

【衔接 anchor_id】H-LOG-TO-PROMPT（→FLOW-07）、H-LOG-TO-RPC（→FLOW-10）、
H-LOG-TO-PERSIST（→FLOW-12）。

【特别要求】画一张「事件从 append 到落盘到被投影成模型历史」的 flowchart；
说明 live 事件（agent/*）与 durable 事件（turn/*、tool/*）在本文档中的分流。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '04-*.md' 且 0 failed。
```

---

## FLOW-05 ｜ `flow-llm` ｜ `05-llm-adapter-and-streaming.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-llm」，负责 FLOW-05：LLM 适配器与流式。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/05-llm-adapter-and-streaming.md

【流程定义】
- 入口锚点：`stream @ packages/llm/llm/src/index.ts:173`
- 出口锚点：`DeepSeekAdapter @ packages/llm/llm-deepseek/src/adapter.ts:22`
- scope_in：LlmRuntime（缝）与 LlmAdapter（提供者基类）；prepareCall 绑定与
  PreparedAdapterCall 的「冻结身份」；llm/stream waterfall；DeepSeekAdapter 的 HTTP/SSE 实现
  （transport.ts、sse.ts、serialize.ts、messages-api.ts）；模型目录与能力元数据、模型选择；
  重试（llm-retry）、token 计量（token-meter）、图片与文件附件；loop 侧消费的 StreamChunk 词汇。
- scope_out：prompt 内容（FLOW-07）、工具调用语义（FLOW-06）、账号鉴权细节（一句带过）。

【必答问题】
1. 一次请求的 system/user/assistant 消息在哪一层被最终定型（assembler.ts？）？
2. SSE 分片如何变成 StreamChunk？工具调用的增量拼接在哪完成？
3. 取消在 HTTP 层如何体现？AbortSignal 在哪被转成 abort？
4. 重试为什么不会重放已提交的 system 与 user？哪些状态属于「已提交」？
5. PreparedAdapterCall 的「冻结」解决了什么问题（模型目录中途变化？）？

【必读文件】
packages/llm/llm/src/{index.ts,assembler.ts,adapter-failure.ts,call-config.ts,content.ts,
message.ts,request-images.ts,retry-policy.ts,types.ts}、
packages/llm/llm-deepseek/src/{adapter.ts,transport.ts,sse.ts,serialize.ts,messages-api.ts,models.ts}、
packages/llm/llm-retry/src/、packages/llm/token-meter/src/、
docs/subsystems/llm-streaming.md、docs/deepseek-llm-api-wire-extensions.md。

【衔接 anchor_id】H-TURN-TO-LLM（←FLOW-03）。

【特别要求】给出一张「HTTP 请求体逐字段对应到哪个 TS 类型」的对照表（至少覆盖
messages / tools / stream / 温度等调用参数），字段名以源码类型为准。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '05-*.md' 且 0 failed。
```

---

## FLOW-06 ｜ `flow-tools` ｜ `06-tool-registry-and-pipeline.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-tools」，负责 FLOW-06：工具注册与执行管道。

【你的产出】只写一个文件：
/home/edwin/SourceCode/deepseek-harness/docs/06-tool-registry-and-pipeline.md

【流程定义】
- 入口锚点：`ToolsService @ packages/core/tools/src/index.ts:113`
- 出口锚点：`tools/post-execute @ packages/core/tools/src/pipeline.ts:624`
- scope_in：ToolsService / ToolRegistry 的注册与作用域（scopeTarget）；工具定义 schema 与呈现元数据；
  ToolExecutionPipeline：tools/pre-execute → 审批 → guard → tools/execute → tools/post-execute →
  结果最终化；批量执行与 tool/call、tool/result 事件；错误码与 HarnessError；结果溢出与裁剪
  （packages/spill）；原生 vs PTC 两套注册面（tool-registry-native / tool-registry-ptc）；
  至少 3 个具体工具（tool-bash、tool-fs、tool-str-replace-editor）的完整实现路径作为样板。
- scope_out：seam provider 内部（FLOW-08）、审批策略细节（FLOW-13）、prompt 装配（FLOW-07）。

【必答问题】
1. 一个工具从 register() 到出现在 prompt 里、再到被模型调用，经过哪些转换？
2. 「执行前拒绝」与「执行后失败」在事件序列与日志上的差别？分别由谁产生？
3. guard 与 approval 的先后顺序？在哪行代码确定？
4. 批量工具调用（batch）如何并发、失败如何聚合？
5. 结果超长时 spill 在哪一步介入？

【必读文件】
packages/core/tools/src/{index.ts,pipeline.ts,registry.ts,contracts.ts,entries.ts,schema.ts,
step.ts,batch.ts,events.ts,error-codes.ts,presentation.ts,agent-tools.ts,native-registry.ts}、
packages/spill/spill/src/、packages/shell/tool-bash/src/、packages/fs/tool-fs/src/、
packages/fs/tool-str-replace-editor/src/、docs/subsystems/tools.md、
docs/tool-execution-pipeline.md、docs/tool-catalog.md（只做对照，不要复制生成表）。

【衔接 anchor_id】H-TURN-TO-TOOL（←FLOW-03）、H-TOOL-TO-PROMPT（→FLOW-07）、
H-TOOL-TO-APPROVAL（→FLOW-13）。

【特别要求】画一张 pipeline 的流程图，标出每个切入点是 waterfall 还是 serial，
以及「谁能短路」。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '06-*.md' 且 0 failed。
```

---

## FLOW-07 ｜ `flow-prompt` ｜ `07-system-prompt-assembly.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-prompt」，负责 FLOW-07：系统提示词装配。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/07-system-prompt-assembly.md

【流程定义】
- 入口锚点：`SystemPrompt @ packages/core/system-prompt/src/index.ts:488`
- 出口锚点：`sectionAdmissionsDefinition @ packages/core/system-prompt/src/projection.ts:67`
- scope_in：SystemPrompt 服务；prompt section 的注册与排序；每次 request 的 system 快照与
  systemUpdates() 增量；工具 schema 如何并入；agent-instructions（workspace AGENTS.md / skills 注入）；
  运行时上下文（时间、工作目录、引用）；compaction 摘要如何替换或清理已提交的 system 增量；
  缓存影响（哪些前缀稳定、什么会破坏前缀缓存）。
- scope_out：模型历史投影（FLOW-04）、各 section 的业务实现（FLOW-08 各 seam）。

【必答问题】
1. 一个 section 从注册到出现在请求体里经历哪几次合并？（admission.ts 的 assembleSystemAdmission？）
2. 压缩后为什么要重建 system head？代码在哪做？
3. 哪些内容会破坏前缀缓存？仓库里有没有显式的稳定性约束？
4. agent-instructions 如何找到并注入工作区 AGENTS.md？技能清单何时进 prompt？

【必读文件】
packages/core/system-prompt/src/{index.ts,admission.ts,projection.ts}、
packages/context/ 下各包（agent-instructions、time-context、references 等）、
packages/skill/skill/src/（catalog 部分）、packages/compaction/*/src/、
docs/subsystems/system-prompt.md、docs/architecture.md 的 Turn flow 与 system 相关段落、
packages/core/agent-instructions/README.md。

【衔接 anchor_id】H-TOOL-TO-PROMPT（←FLOW-06）、H-LOG-TO-PROMPT（←FLOW-04）。

【特别要求】给出一张「system 段落顺序表」：段落名 | 来源包 | 是否每步变化 | 是否受压缩影响。
顺序必须来自代码里的实际排序逻辑，不能凭印象。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '07-*.md' 且 0 failed。
```

---

## FLOW-08 ｜ `flow-seams` ｜ `08-capability-seams.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-seams」，负责 FLOW-08：能力缝（seam）全景。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/08-capability-seams.md

【流程定义】
- 入口锚点：`FileSystem @ packages/fs/fs/src/index.ts:115`
- 出口锚点：`SkillRegistry @ packages/skill/skill/src/index.ts:365`
- scope_in：先给出「缝 = Service Definition + Service Provider + Consumer」的判定法与违例识别法，
  然后逐缝核对至少 8 条：fs、shell、subprocess、sandbox、lsp、skill、web、ssh、terminal、
  jobs、compaction、workflow、spill、storage。每条缝给出：定义位置、至少一个提供者、
  至少一个消费者、交换提供者时哪些能力会一起移动。
- scope_out：单个 seam 的实现深度（sandbox 归 FLOW-13、tools 归 FLOW-06、session 归 FLOW-04）。

【必答问题】
1. 为什么换一个 fs provider 会让 bash、PTY、LSP 一起搬家？找出「共享执行世界」的代码证据。
2. 哪些包同时扮演三个角色？违例风险与仓库里的判定脚本（若存在）？
3. ctx.get(name) 与 ctx.<key> 在拓扑上的后果差异？
4. 一条缝「只差一个 Consumer」时算不算完成？仓库的文档怎么说、代码怎么写？

【必读文件】
packages/fs/fs/src/index.ts、packages/fs/fs-local/src/index.ts、packages/fs/fs-sandbox/src/index.ts、
packages/shell/shell/src/index.ts、packages/shell/bash-local/src/index.ts、
packages/subprocess/subprocess/src/index.ts、packages/sandbox/sandbox/src/index.ts、
packages/lsp/lsp/src/index.ts、packages/skill/skill/src/index.ts、packages/web/web/src/index.ts、
packages/ssh/ssh/src/index.ts、packages/terminal/terminal/src/index.ts、packages/jobs/jobs/src/、
packages/compaction/compaction/src/index.ts、packages/workflow/workflow/src/index.ts、
packages/spill/spill/src/、packages/storage/storage/src/、
docs/capability-seams.md、docs/glossary.md（capability-seam 条目）、
.agents/notes/implemented/architecture/2026-06-13-capability-seams.md、
docs/module-graph.md（依赖方向证据）。

【衔接 anchor_id】H-CTX-TO-PLUGIN（←FLOW-02）、H-CTX-TO-SERVICE（←FLOW-02）、
H-SEAM-TO-SANDBOX（→FLOW-13）。

【特别要求】主表必须是「缝 × 三角角色 × 锚点」的矩阵，14 条缝一行一条，缺角色要显式标注
「缺 Provider / 缺 Consumer」，不得含糊。禁止把本文件写成包清单。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '08-*.md' 且 0 failed。
```

---

## FLOW-09 ｜ `flow-delegation` ｜ `09-subagent-team-workflow.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-delegation」，负责 FLOW-09：子代理、团队与工作流。

【你的产出】只写一个文件：
/home/edwin/SourceCode/deepseek-harness/docs/09-subagent-team-workflow.md

【流程定义】
- 入口锚点：`SubagentRuntime @ packages/subagent/subagent/src/index.ts:198`
- 出口锚点：`TeamService @ packages/team/agent-team/src/index.ts:46`
- scope_in：SubagentRuntime 与 provider 注册（subagent-spawn-in-process、subagent-fork-in-process、
  subagent-dsh-sdk、subagent-claude-code、subagent-codex、subagent-acp）；tool-subagent 与
  tool-subagent-control 的模型面；activation 树与命名；inbox 等待与 send_message 语义；
  Agent Teams 任务板；Workflow 缝（WorkflowEngine / workflow-ptc / tool-workflow）脚本编排；
  与主 turn 的并发与取消关系。
- scope_out：子代理内部跑的是同一套 FLOW-03（不要重写 loop）、SDK 传输细节（FLOW-10）。

【必答问题】
1. 子代理的「续聊」靠什么维持（同 session？同进程？独立进程？）——逐个 provider 给出答案。
2. fork 与 spawn 的差别？各自适用场景？
3. 工作流脚本里的 agent() 调用与直接 subagent 调用的差别？管道/并行语义在哪实现？
4. 取消父 turn 时子代理如何收尾？谁负责等待？
5. 团队任务板与 subagent 的关系：谁是策略、谁是执行？

【必读文件】
packages/subagent/subagent/src/{index.ts,types.ts}、packages/subagent/*/src/index.ts（6 个 provider）、
packages/subagent/tool-subagent/src/、packages/subagent/tool-subagent-control/src/、
packages/team/agent-team/src/index.ts、packages/team/tool-agent-team/src/、
packages/workflow/workflow/src/{index.ts,types.ts,runtime-types.ts}、
packages/workflow/workflow-ptc/src/index.ts、packages/workflow/tool-workflow/src/index.ts、
docs/subsystems/subagent.md、docs/subsystems/agent-team.md、docs/subsystems/workflow.md、
docs/architecture.md（Subagent 段）。

【衔接 anchor_id】H-TURN-TO-SUBAGENT（←FLOW-03）。

【特别要求】给出「6 个 provider 对照表」：provider | 进程模型 | 会话归属 | 取消方式 | 适用场景。
必须来自代码，不能来自 README 推断（README 只做交叉验证，冲突写 conflicts）。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '09-*.md' 且 0 failed。
```

---

## FLOW-10 ｜ `flow-api-host` ｜ `10-api-typert-and-host.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-api-host」，负责 FLOW-10：
API/BFF、Typert 与 Web 宿主。

【你的产出】只写一个文件：
/home/edwin/SourceCode/deepseek-harness/docs/10-api-typert-and-host.md

【流程定义】
- 入口锚点：`TypertGatewayService @ packages/api/gateway/src/index.ts:220`
- 出口锚点：`WebServer @ packages/host/webserver/src/index.ts:432`
- scope_in：WebServer 与客户端握手；TypertGatewayService 的 RPC 面；packages/api/* 各控制器
  （session / settings / workspace / terminal / job）；Typert 类型图生成、加载与运行时注册
  （packages/typert 四个包）；认证（token / desktop）；静态资源与 boot 注入（window.__DSH_BOOT__）；
  远程访问与设备/工作区模型；桌面宿主（Electron Node 模式）与 Web 的差异（只给边界）。
- scope_out：浏览器侧 DOM 渲染（FLOW-11）、控制器内部业务规则（归各自流程）。

【必答问题】
1. 一个前端方法调用如何变成 Host 上的 JS 调用？类型图在哪一步校验？
2. 流式事件走哪条通道？与请求-响应 RPC 如何区分（stream-protocol.ts / stream-server.ts）？
3. 桌面与浏览器在 boot 注入上的差别（apps/desktop-host 起了什么作用）？
4. 认证发生在哪一层？本地回环与远程访问的差别？
5. Typert 的「类型图」是编译期生成还是运行时反射？生成物在哪、谁读它？

【必读文件】
packages/host/webserver/src/{index.ts,injections.ts}、packages/api/gateway/src/{index.ts,
stream-protocol.ts,stream-server.ts,access.ts,types.ts}、
packages/api/session-controller/src/{index.ts,control.ts,remote-events.ts,client/}、
packages/api/*/src/index.ts（其余控制器）、packages/typert/{generator,loader,protocol,registry}/src/、
apps/desktop-host/src/、apps/web/src/main.ts、
docs/subsystems/typert.md、docs/subsystems/web-server.md、docs/api-gateway.md、
docs/architecture.md（Desktop application 段）。

【衔接 anchor_id】H-LOG-TO-RPC（←FLOW-04）、H-RPC-TO-CLIENT（→FLOW-11）、
H-CMD-TO-PROFILE（←FLOW-01）。

【特别要求】必须画一张跨进程时序图，participant 至少包含 Browser / WebServer / TypertGateway /
SessionController / AgentLoop，并明确标注哪段是 SSE 或 stream 通道、哪段是请求-响应。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '10-*.md' 且 0 failed。
```

---

## FLOW-11 ｜ `flow-client` ｜ `11-web-client-rendering.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-client」，负责 FLOW-11：Web Client 渲染。
这是全仓体量最大的部分（packages/client 20 万行、87 个包），必须克制：只写主干，不写每个 ui-* 包。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/11-web-client-rendering.md

【流程定义】
- 入口锚点：`AppWebEntry @ packages/client/web/src/boot.ts:23`
- 出口锚点：`ConversationNodeDefinition @ packages/client/ui-conversation/src/client/contract/conversation.ts:214`
- scope_in：apps/web/src/main.ts → AppWebEntry → ClientModuleRegistry 与客户端插件加载/HMR →
  连接层（client/connection、client/remote-connection）→ 会话事件如何变成聊天节点
  （ConversationNodeDefinition、ConversationEventRegistry）→ ui-chat / ui-conversation / ui-tool
  的组合关系 → 槽位（slots）与响应式（ui-responsive）→ 本地化（client/locale 与
  verify-client-ui-i18n）→ 状态存储与重放（刷新后如何恢复）。
- scope_out：Host 侧 RPC（FLOW-10）、design token 细节（只列入口文件）。

【必答问题】
1. 一个 tool/result 事件怎么找到自己的 renderer？注册表在哪、按什么键匹配？
2. UI 插件之间的依赖如何声明与校验（verify-client-domain-graph 之类脚本？）
3. 刷新后靠重放还是靠快照恢复会话？代码证据在哪？
4. 客户端插件如何在同一个 document 里被激活（boot 注入 → 动态 import？）
5. 硬编码文案为什么会被门禁拒绝？字典在哪、怎么用？

【必读文件】
apps/web/src/{main.ts,preview.ts}、packages/client/web/src/{boot.ts,mount.ts,boot-client.ts,
apply-injections.ts}、packages/client/modules/src/{index.ts,chunks.ts,client/}、
packages/client/connection/src/、packages/client/remote-connection/src/、
packages/client/ui-conversation/src/client/{contract/,conversation/,apply.ts,service.ts,stores.ts}、
packages/client/ui-chat/src/client/（只挑入口与节点注册）、packages/client/locale/src/、
packages/client/ui-responsive/src/（只看入口）、
docs/subsystems/conversation.md、docs/subsystems/web-client.md、docs/subsystems/client-modules.md、
docs/web-styling.md、packages/client/AGENTS.md。

【衔接 anchor_id】H-RPC-TO-CLIENT（←FLOW-10）、H-TURN-TO-UI（←FLOW-03）。

【特别要求】给出「事件 → 节点 → renderer → 组件」四段映射表（至少覆盖 assistant 消息、
tool 调用、turn 错误、计划、todo 五类），每行都要锚点。禁止罗列全部 ui-* 包清单。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '11-*.md' 且 0 failed。
```

---

## FLOW-12 ｜ `flow-platform` ｜ `12-tooling-and-platforms.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-platform」，负责 FLOW-12：
工具链、扩展与平台集成。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/12-tooling-and-platforms.md

【流程定义】
- 入口锚点：`PluginManager @ packages/boot/plugin-manager/src/index.ts:327`
- 出口锚点：`HarnessSdkJsonRpcServer @ packages/sdk/server/src/server.ts:142`
- scope_in：构建体系（tsdown.config.ts、build:artifacts/build:check、tsconfig 的 host/client 面切分）；
  发布与 rescope（docs/rescope.md、vendor 策略、scripts/ 中发布类脚本）；插件与 bundle 的安装/
  管理/市场（plugin-manager、plugin-market、DynamicCordisRunnerService）；桌面应用
  （apps/desktop、apps/desktop-host，Electron + Node IPC + 打包签名）；SDK（packages/sdk/*、
  HarnessSdkJsonRpcServer、Python SDK 与 runtime wheel）；ACP（packages/acp）；MCP
  （mcp-client / mcp-manager / mcp-resources）；原生插件（native/system）；benchmarks/ 与
  snapshots/ 的作用；experimental/ 的定位与状态政策。
- scope_out：启动时的 profile 装配（FLOW-01）、运行时 RPC（FLOW-10）。

【必答问题】
1. 一次 dsh plugin add 改了磁盘上哪些文件、动了哪个 profile？失败如何回滚？
2. 桌面版为什么不复用 CLI 的 packages？两套 packages 如何隔离？
3. SDK 与 ACP 分别是给谁用的、边界在哪？两者都走 JSON-RPC，差别在哪？
4. MCP 工具如何长成原生工具（在哪个注册面）？
5. experimental/ 里的东西什么时候算「进主线」？仓库的判定在哪个文件？

【必读文件】
packages/boot/plugin-manager/src/index.ts、packages/boot/plugin-market/src/、
packages/extensions/cordis-host-runner/src/index.ts、
packages/boot/app-boot/src/profile.ts（bundle 部分）、packages/bundle/*/package.json 与
cordis.patch.yml、tsdown.config.ts、tsconfig.host.json / tsconfig.client.json（只看结构）、
docs/development.md、docs/rescope.md、docs/upgrade-guide/、
apps/desktop/README.md、apps/desktop-host/src/、
packages/sdk/{protocol,client,server}/src/、python/README.md、python/sdk/、
packages/acp/src/index.ts、packages/mcp/{mcp-client,mcp-manager,mcp-resources}/src/、
native/README.md、benchmarks/AGENTS.md、packages/experimental/README.md、
docs/architecture.md（Application launch 与 Desktop application 段）。

【衔接 anchor_id】H-PROFILE-TO-BUNDLE（←FLOW-01）、H-LOG-TO-PERSIST（←FLOW-04）。

【特别要求】必须有一条「一次发布从源码到 npm/桌面产物」的 flowchart；
MCP/ACP/SDK/Python 四个外部入口各自给一张小表：入口符号 | 传输 | 谁调用 | 权限模型。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '12-*.md' 且 0 failed。
```

---

## FLOW-13 ｜ `flow-security` ｜ `13-permission-approval-sandbox.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-security」，负责 FLOW-13：
权限、审批与沙箱。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/13-permission-approval-sandbox.md

【流程定义】
- 入口锚点：`PermissionPresetService @ packages/interaction/permission-presets/src/index.ts:198`
- 出口锚点：`SandboxProvider @ packages/sandbox/sandbox/src/index.ts:209`
- scope_in：权限预设 → 人工审批（ApprovalService，含 action-cards 与 ask-user）→
  工具管道中的关卡顺序 → SandboxProvider 各后端（sandbox-local、bash-sandbox、
  sandbox-windows-acl、sandbox-ssh）与 SandboxPolicyService → 文件写根与工作目录
  （working-directory）→ 凭据与鉴权（credentials、account、authorization）→
  网络/远程访问策略（remote-access、remote-policy）→「配置不了就失败」的 loud-failure 落点。
- scope_out：seam 全景（FLOW-08）、工具管道主体（FLOW-06）。

【必答问题】
1. 一次 bash 调用要过几道关卡、顺序如何？在哪行代码把这个顺序固定下来？
2. 预设与审批谁是策略谁是执行？自动批准的条件在哪个函数判断？
3. 沙箱是怎么包住 argv 的（在哪一层 wrap，wrap 成什么）？
4. 哪些策略属于「安全不变量」因此不可配置？找出 Config 里缺失即报错的位置。
5. 拒绝、超时、崩溃三种失败各自的可见报告与日志事件？

【必读文件】
packages/interaction/permission-presets/src/index.ts、
packages/interaction/user-approval/src/index.ts、packages/interaction/action-cards/src/、
packages/interaction/tool-ask-user/src/、packages/interaction/commands/src/（审批命令部分）、
packages/sandbox/sandbox/src/{index.ts,escalation.ts,roots.ts,remote-policy.ts,diagnostics.ts}、
packages/sandbox/sandbox-local/src/、packages/shell/bash-sandbox/src/、
packages/sandbox/sandbox-windows-acl/src/、packages/sandbox/sandbox-ssh/src/、
packages/credentials/*/src/、packages/account/*/src/（只取鉴权边界）、
packages/api/remote-access/src/、
docs/subsystems/approval.md、docs/subsystems/sandbox.md、
docs/subsystems/permission-presets.md、docs/subsystems/credentials.md、
docs/defensive-patterns/（与权限/子进程相关页）。

【衔接 anchor_id】H-TOOL-TO-APPROVAL（←FLOW-06）、H-SEAM-TO-SANDBOX（←FLOW-08）。

【特别要求】必须给出一张「关卡顺序图」，每一项标注：拦截发生的位置锚点、拒绝后的事件、
用户可见的提示来源。并且单列一节「安全不变量清单」（不可配置项 + 代码依据）。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '13-*.md' 且 0 failed。
```

---

## FLOW-14 ｜ `flow-quality` ｜ `14-testing-and-gates.md`

```text
你是 DeepSeek Harness 源码探索的流程 Agent「flow-quality」，负责 FLOW-14：
测试体系与质量门。

【你的产出】只写一个文件：
/home/edwin/SourceCode/source_learn/deepseek-harness/docs/14-testing-and-gates.md

【流程定义】
- 入口锚点：`gate @ scripts/run-gates.ts:50`
- 出口锚点：`defineConfig @ vitest.config.ts:262`
- scope_in：测试分层与配置（vitest.config.ts、vitest.e2e.config.ts、vitest.snapshot.config.ts、
  vitest.web.config.ts、vitest.bench.config.ts）；覆盖率门槛（per-file 100%、
  scripts/coverage-partitions.ts）；test-support 的 testkit 与 REAL-composition 要求；
  snapshots/（session / sdk / web / acp）回放机制；scripts/run-gates.ts 的 gate 模型与
  97 个 verify-*.ts 的分类（文档、类型、架构、i18n、包契约、发布）；doc-sync / test:docs /
  hygiene / duplication；并发与 flake 约束（端口/路径/子进程所有权）；CI 与本地分工。
- scope_out：被测功能的业务语义（归各流程）、CI 平台配置内部。

【必答问题】
1. 改一处 packages/ 代码，最小可信验证集是什么？给出决策表（改什么 → 跑什么）。
2. 哪 3 个门最容易被打回？为什么（给出规则与脚本位置）？
3. 为什么 test:coverage 而不是 test 才是 CI 门槛？
4. 97 个 verify-* 各守什么？按主题分组给出表（不要逐个复述实现）。
5. snapshot 回放为什么必须 keyless？fixture 里保留了什么、省掉了什么？

【必读文件】
scripts/run-gates.ts、package.json 的 scripts 段、vitest.config.ts、vitest.e2e.config.ts、
vitest.snapshot.config.ts、vitest.web.config.ts、vitest.bench.config.ts、
scripts/coverage-partitions.ts、scripts/verify-cordis-config.ts、scripts/verify-export-jsdoc.ts、
scripts/verify-doc-budgets.ts、packages/test-support/README.md 与 agent-loop-testkit / tool-testkit、
snapshots/AGENTS.md、docs/testing.md、docs/development.md、packages/AGENTS.md。

【衔接 anchor_id】H-PLUGIN-TO-EFFECT（←FLOW-02，注册类改动必须证明可回收）。

【特别要求】「改什么 → 跑什么」决策表至少覆盖 8 种改动类型（新增包、改事件、改文档、
改 UI 文案、改工具定义、改 persisting 类型、改 profile/bundle、纯内部重构），
每行的验证命令必须是 package.json 里真实存在的脚本名。

【公共约束、文档格式、自检、回报格式】见 plan/02-agent-prompts.md §0，全部适用。
写完必须跑：python3 ../docs/verify_anchors.py '14-*.md' 且 0 failed。
```

---

## §9 总控侧的收尾提示词（不派发，供总控自己执行）

```text
【写 INDEX.md】在 14 份文档齐备且校验通过后，由总控写 docs/INDEX.md，包含：
1. 一句话仓库定位 + 版本 + 阅读前提；
2. 14 条流程总表（ID / 标题 / 文档 / 入口锚点 / 出口锚点 / 一句话）；
3. mermaid 衔接图，节点为 FLOW-xx，边为 §3 的 anchor_id；
4. 四条按场景的阅读路径：
   - 「我想懂一个请求怎么走完」：01 → 02 → 03 → 05 → 06 → 04 → 10 → 11
   - 「我想加一个工具」：06 → 08 → 07 → 14 → 13
   - 「我想改 Web UI」：10 → 11 → 03
   - 「我想发布/打包」：12 → 01 → 14
5. 未解问题汇总（聚合各文档 open_questions）与 conflicts 汇总。

【写 _audit.md】跑全量校验并把结果落盘：
cd docs && python3 verify_anchors.py > _audit.md
再在文件头部补：执行时间、source_rev、覆盖文档数、锚点总数、失败数（必须 0）。

【写 plan/03-run-log.md】记录：批次时间线、每个 Agent 的回报摘要、发现的契约行号偏移、
契约修订记录（与 01-contract.md §六 对应）。
```
