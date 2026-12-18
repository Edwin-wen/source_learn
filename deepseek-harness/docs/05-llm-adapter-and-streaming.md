---
doc_id: FLOW-05
title: LLM 适配器与流式
owner: flow-llm
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["LlmRuntime 缝与 LlmAdapter 基类", "prepareCall 绑定与 PreparedAdapterCall", "llm/stream waterfall", "DeepSeekAdapter HTTP/SSE 实现", "模型目录与能力元数据", "重试与 token 计量", "图片与文件附件", "StreamChunk 词汇"]
scope_out: ["prompt 内容(FLOW-07)", "工具调用语义(FLOW-06)", "账号鉴权细节(一句带过)"]
entry_anchor: "`stream` @ packages/llm/llm/src/index.ts:173"
exit_anchor: "`DeepSeekAdapter` @ packages/llm/llm-deepseek/src/adapter.ts:22"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TURN-TO-LLM"
    from: "选中模型后进入适配器绑定与流式调用"
    to: "`stream` @ packages/llm/llm/src/index.ts:173"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "真实 SSE 分片切分与事件合并时序（eventsource-parser 行为依赖实际网络字节）", "DeepSeek 服务端对 anthropic-beta 字段的实际接受度（代码只声明发送）"]
conflicts:
  - claim: "`dsh-llm-deepseek` 使用 `/chat/completions` 端点，请求序列化与 SSE 解析「保持不变」"
    doc: ".agents/notes/implemented/architecture/2026-07-14-provider-routed-llm-adapters.md:27"
    code: "`messagesApiRoot` @ packages/llm/llm-deepseek/src/messages-api.ts:14"
    resolution: "以代码为准：适配器早已改走 Anthropic Messages 协议，端点是 `${messagesApiRoot(baseURL)}/messages`（`messagesURL` @ packages/llm/llm-deepseek/src/adapter.ts:130），body 形状由 `WireRequest` @ packages/llm/llm-deepseek/src/wire-types.ts:24 定义（`max_tokens`/`system`/`thinking`/`stop_sequences`），而非 OpenAI Chat Completions 的 `max_completion_tokens`/`stop`。该 note 的这一句是 Messages 迁移之前的陈述，属历史残留。"
  - claim: "provider 省略 `retryPolicy` 时「两次瞬态重试」（two transient retries）"
    doc: ".agents/notes/implemented/architecture/2026-06-21-bounded-llm-request-recovery.md:57"
    code: "`DEFAULT_MAX_RETRIES` @ packages/llm/llm/src/retry-policy.ts:15"
    resolution: "以代码为准：`DEFAULT_MAX_RETRIES = 5`，默认可重试集合是 6 个码（`EMPTY_RESPONSE`/`INVALID_TOOL_ARGUMENTS`/`RATE_LIMIT`/`SERVER`/`TIMEOUT`/`TRANSPORT`）。`packages/llm/llm-retry/README.md:50` 与 `.agents/notes/archived/feature/2026-07-24-provider-retry-policies.md:16` 都写「five retries」，与代码一致；该条已被后者的归档 note 取代。"
  - claim: "`agent/request-error` 载荷携带「此前授权重试的失败列表」"
    doc: ".agents/notes/implemented/architecture/2026-06-21-bounded-llm-request-recovery.md:55"
    code: "`agent/request-error` @ packages/core/agent/src/runtime-types.ts:390"
    resolution: "以代码为准：载荷是 `{ agent, turn, step, provider, failure, retryPolicy, signal }`，没有失败历史字段。重试计数由 `dsh-llm-retry` 自己的 `llmRetry` 会话投影（`retryStateKey` @ packages/llm/llm-retry/src/index.ts:80）累计，不在事件载荷里。"
open_questions:
  - "裸 `ctx.llm.stream()` 与 `preparedCall.stream()` 的元信息可能不同代：`adapterStream` 在 `prepared === undefined` 时会再调一次 `adapter.prepareCall()`（`packages/llm/llm/src/index.ts:1075`），生产上的 compaction 摘要与 auto-review 走这条路径。两次 `resolveModel` 之间配置代变化是否会让 `systemPromptUpdate`/`toolUpdate` 投影落在不同能力上，本树无运行手段验证。"
  - "`projectToolUpdates` 负责把 `tool-addition`/`tool-removal` 从非 developer 消息里投影掉（`packages/llm/llm/src/content.ts:366`），而 `serialize` 对同一情况直接抛 `UNSUPPORTED_CONTENT`（`UNSUPPORTED_CONTENT` @ packages/llm/llm-deepseek/src/serialize.ts:13）。这一「谁负责清理」的分工在文档里没有单独说明；是否存在插件会把该类块写进非 developer 消息，本树未找到生产者。"
  - "`purpose` → HTTP 头是硬编码映射：`x-deepseek-harness-compact: 1` 只在 `purpose === 'compaction'` 时加（`packages/llm/llm-deepseek/src/adapter.ts:162`），而 `LlmRequestPurposeMap` 是 merge-extensible 的（`packages/llm/llm/src/types.ts:555`；当前四个声明是 `'compaction'`、`'session-title'`、`'timeline-report'`、`'auto-review'`）。新增 purpose 是否应获得自己的头、由谁决定，代码里没有对应机制。"
  - "`resolveCallConfig`（`packages/llm/llm/src/index.ts:893`）在 subagent/acp/sdk/session-controller 里被单独调用来校验选择，真正请求时 `prepareCall` 再解析一次；两次之间配置变化会让「校验过的选择」与「实际发出的请求」不同代。是否属于可接受的校验/派发解耦，代码里没有注释说明。"
  - "`imageRequestTarget` 在 token-meter 之外只有 `packages/experimental/cua/src/index.ts:175` 一个消费者，而 `packages/experimental` 的状态独立于交付；该方法是否只服务 screenshot 一类实验路径，未在 README 的 Known Limitations 里登记。"

---

## 1. 一句话总览

一次模型调用是「`LlmRuntime.prepareCall()` 先选定并锁定一个适配器注册代，产出**一次性的** `PreparedLlmCall`；agent-loop 用它把 `GenerateOptions` 冻结成请求；`stream()` 经 `llm/stream` waterfall 落到 `adapterStream`，由那里做完文件/图片/工具投影后交给 `DeepSeekAdapter.generate()`；后者用 `fetch` + `parseSse` + `translate` 把 Anthropic Messages 的 SSE 事件逐块翻成 `StreamChunk`，最后由 `BlockAssembler` 折回 `ContentBlock`。**适配器自己不做重试、不做块拼装、不做 token 计量**——这三件事分别归 `dsh-llm-retry`、`BlockAssembler`、`dsh-token-meter`。

## 2. 时序图（真实符号名）

```mermaid
sequenceDiagram
  autonumber
  participant AgentLoop as agent-loop: step
  participant LLM as llm: LlmRuntime
  participant ADP as llm-deepseek: DeepSeekAdapter
  participant TR as adapter.ts: generate / request
  participant HTTP as 网络边界: fetch
  participant SSE as sse.ts: parseSse
  participant XL as translate.ts: translate
  participant ASM as assembler.ts: BlockAssembler
  participant RET as llm-retry: recover
  participant TM as token-meter: TokenMeter

  AgentLoop->>LLM: prepareCall(proposedConfig, signal)
  LLM->>LLM: registration(provider)
  LLM->>ADP: prepareCall(provider, model, signal)
  ADP->>ADP: connection(signal) → modelInfo(...)
  ADP-->>LLM: PreparedAdapterCall { model, stream }
  LLM->>LLM: normalizeModelInfo → resolveCallWithInfo
  LLM-->>AgentLoop: PreparedLlmCall（frozen，一次性）
  AgentLoop->>AgentLoop: buildRequest → markAgentLoopRequest
  AgentLoop->>LLM: preparedCall.stream(request)
  LLM->>LLM: callConfigEquals 守卫 + dispatched = true
  LLM->>LLM: ctx.waterfall('llm/stream', ...)
  LLM->>LLM: adapterStream(options, prepared)
  LLM->>LLM: projectFilesToText / projectImagesForTextModel / projectToolUpdates
  LLM->>LLM: forAdapter(projectedOptions, adapter)
  LLM->>ADP: dispatch(options) = adapterCall.stream
  ADP->>TR: generate(options, connection)
  TR->>TR: AbortSignal.any + idleWatchdog
  TR->>TR: prepareImages → resolveAuth → RequestFiles
  TR->>TR: serialize(...) → prepareRequestExtensions
  TR->>HTTP: fetch(messagesURL, { signal: live, headers })
  HTTP-->>TR: 2xx + ReadableStream body
  TR->>TR: await extensions.accept()
  TR->>SSE: parseSse(response.body, activity)
  SSE-->>XL: AsyncGenerator<Record<string, unknown>>
  XL-->>TR: StreamChunk*（block-start / text-delta / …）
  TR-->>AgentLoop: yield next.value（经 watchdog.next）
  AgentLoop->>ASM: push(chunk)
  AgentLoop->>RET: waterfall('agent/request-error')
  RET-->>AgentLoop: { kind: 'retry' } | undefined
  AgentLoop->>TM: measure(session) → priceSurface
```

每一步的源码行号见第 4 节锚点表（图中只保留真实符号名，不嵌行号）。

## 3. 分阶段正文

### 3.1 阶段 A：缝的两半 —— `LlmRuntime` 与 `LlmAdapter`

**做什么。** `LlmRuntime` 是 Cordis 服务（`export class LlmRuntime extends TypertRemoteService` @ [packages/llm/llm/src/index.ts:336](../../../deepseek-harness/packages/llm/llm/src/index.ts#L336)），持有三张表：`adapters`（provider → 注册代）、`directory`（可配置但可能未激活的 provider）、`discoveries`（按 settings 命名空间的端点探测）。注册以 **provider 路由**为键，不是 model 名：`registerAdapter(providers, adapter)` @ [packages/llm/llm/src/index.ts:383](../../../deepseek-harness/packages/llm/llm/src/index.ts#L383) 一次校验整批（`prepareRoutes` @ :419），冲突抛 `DUPLICATE_ADAPTER`，然后 `commitRoutes` @ :450 在一个同步区间内整体换掉路由集。

`LlmAdapter` 是抽象基类（@ [packages/llm/llm/src/index.ts:190](../../../deepseek-harness/packages/llm/llm/src/index.ts#L190)），只有一个抽象方法：`abstract stream(options: GenerateOptions): AsyncIterable<StreamChunk>` @ :284。其余七个钩子都有默认实现：`providerInfo` @ :196、`providerRetryPolicy` @ :205、`imageRequestPricing` @ :218、`imageRequestTarget` @ :230、`listModels` @ :242、`resolveModel` @ :255、`prepareCall` @ :272。

**为什么这么设计。** 这条缝是「定义 / 实现 / 消费」三角的教科书例子：定义方（dsh-llm）只提供词汇表，实现方（llm-deepseek、llm-pi-ai）各自翻译自己的 wire，消费方（agent-loop、compaction、session-title）只认 `StreamChunk`。仓库刻意同时保留两个结构完全不同的适配器（直连 fetch 与 pi-ai 库）作为「设计验证双胞胎」，理由写在 `docs/../.agents/notes/implemented/architecture/2026-06-13-twin-llm-adapters.md:9`：只对着一个适配器定义「provider 中立」的词汇，等于把那个实现者的怪癖固化成事实标准。该 note 第 18 行给出这条缝的具体产出——`usage` 必须在 `finish` 之前、`finish` 之后不得再有 chunk、tool arguments 全程是原始 JSON 字符串。

**常见误解。** ①「`user-agent` 之类的归属头是适配器各自记得加的」——错，`attributionHeaders()` @ [packages/llm/llm/src/attribution.ts:86](../../../deepseek-harness/packages/llm/llm/src/attribution.ts#L86) 是契约要求，基类 JSDoc 明确要求「prove the headers are added in the wire request or library header hook」（@ [packages/llm/llm/src/index.ts:184-189](../../../deepseek-harness/packages/llm/llm/src/index.ts#L184-L189)），实现在 `DeepSeekAdapter` 的 fetch headers 首行（@ [packages/llm/llm-deepseek/src/adapter.ts:154](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L154)）。②「model 名也必须注册」——错，`invoke` 只要求 provider 已注册；model 字符串原样透传给 provider（`model: options.model` @ [packages/llm/llm-deepseek/src/serialize.ts:153](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L153)），目录成员资格是 advisory 的，`isModelInCatalog` @ [packages/llm/llm/src/index.ts:741](../../../deepseek-harness/packages/llm/llm/src/index.ts#L741) 只给 GUI 一类入口用。

### 3.2 阶段 B：`prepareCall` 的绑定与 `PreparedAdapterCall` 的「冻结身份」（本节回答必答问题 5）

**做什么。** `LlmRuntime.prepareCall(config, signal, configure?)` @ [packages/llm/llm/src/index.ts:955](../../../deepseek-harness/packages/llm/llm/src/index.ts#L955) 做五件事，顺序不能换：

1. `signal?.throwIfAborted()` @ :960 —— 取消在**任何** await 之前先检查一次；
2. `this.registration(provider)` @ :962 —— 取出注册代，未注册抛 `NO_ADAPTER`（@ :1015）；
3. `registration.adapter.prepareCall(provider, model, signal)` @ :963 —— 由适配器给出「这一代」的模型元信息 + 一个绑定好这一代的 `stream`；
4. `configure(...)` @ :966-968 用**已经深冻结的** controls 与 modelInfo 挑选具体参数，然后 `resolveCallWithInfo` @ :970 施加适配器默认值并校验 reasoning effort（`UNSUPPORTED_REASONING_EFFORT` 在 provider I/O 之前抛）；
5. `deepFreeze(structuredClone(...))` @ :971-982 把 config / context / adapterDefaults 全部冻结，返回 `Object.freeze({...})` @ :984。

返回的 `stream` 闭包（@ :994）带两个守卫：`dispatched` @ :983/995 保证**只能派发一次**，`callConfigEquals(options, resolvedConfig)` @ :998 保证请求的调用参数没有被中途改动，两者都抛 `INVALID_PREPARED_CALL`。

`PreparedAdapterCall` @ [packages/llm/llm/src/index.ts:177](../../../deepseek-harness/packages/llm/llm/src/index.ts#L177) 只有两个字段：`model: LlmResolvedModelInfo` 与 `stream(options)`。基类默认实现 @ :272 就是 `{ model: await this.resolveModel(...), stream: o => this.stream(o) }`；`DeepSeekAdapter` 覆写它（@ [packages/llm/llm-deepseek/src/adapter.ts:50](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L50)）以把 `connection` 一并捕获进闭包：`stream: options => this.generate(options, connection)` @ :53。

**为什么这么设计。** 冻结要解决的不是「模型目录中途变化」这一件事，而是更一般的**代际混搭**：模型元信息（能力、上下文窗口、图片模态、`systemPromptUpdate`）与真正发请求的那个端点/凭据必须来自同一代配置。pi-ai 适配器的模块注释把这条理由写得最直白（`.agents/notes/archived/architecture/2026-08-03-pi-ai-declared-provider-catalog.md:25`）：`Models.streamSimple()` 是惰性的，真正解析 provider 发生在流被消费时——也就是在凭据 await 之后；如果集合是原地可变的，一个在配置 A 下开始的请求就可能以配置 B 结束。`llm.prepareCall()` 的每步冻结之所以能「一路到底」，靠的就是每个操作在任何 await 之前先捕获整份快照。

**常见误解。** ①「`PreparedLlmCall.stream()` 和 `ctx.llm.stream()` 是同一条路径」——不是。前者带 `PreparedDispatch`（[`packages/llm/llm/src/index.ts:1210`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1210)）直接复用已捕获的 `registration/config/modelInfo/dispatch`（分支在 @ :1079-1083）；后者在 `adapterStream` 里**重新** `adapter.prepareCall()`（@ :1075）。②「冻结的是消息内容」——不是。`prepareCall` 冻结的是**调用参数信封**（provider/model/reasoningEffort/temperature/maxTokens/stop），消息内容由 agent-loop 在 `buildRequest` 里另外 `Object.freeze` + `markAgentLoopRequest`（@ [packages/core/agent-loop/src/agent.ts:717](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L717)）。③「一次性」只是风格——它是可观测契约：第二次派发抛 `INVALID_PREPARED_CALL`，测试与文档都把这条列为不变量（`packages/llm/llm/README.md:142`）。

### 3.3 阶段 C：`llm/stream` waterfall

**做什么。** 事件声明在 [`packages/llm/llm/src/index.ts:78`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L78)（`@mode waterfall`，`this: LlmRuntime`，`next: () => AsyncIterable<StreamChunk>`）。派发点只有一个：`streamWithRegistration` @ :1169 里的 `this.ctx.waterfall(this, 'llm/stream', options, () => this.adapterStream(options, prepared))` @ :1173-1178。也就是说 **adapter 查找发生在 waterfall 的终点**，中间件因此可以改写 `options.provider` 来改路由（测试 [`service.spec.ts:1488`](../../../deepseek-harness/packages/llm/llm/tests/service.spec.ts#L1488) 的用例名就是这件事）。

生产代码里的 `llm/stream` 监听者只有三个：

| 监听者 | 位置 | 作用 |
|---|---|---|
| session-title | [`packages/session/session-title/src/index.ts:358`](../../../deepseek-harness/packages/session/session-title/src/index.ts#L358) | 用 `{ global: true, prepend: true }` 抢占，记录主请求以便自动起标题 |
| session-checkpoint-policy | [`packages/session/session-checkpoint-policy/src/index.ts:64`](../../../deepseek-harness/packages/session/session-checkpoint-policy/src/index.ts#L64) | 派发前 `flush` 会话，`fail-closed`：checkpoint 失败就不调用下游 |
| llm-replay（测试支持） | [`packages/test-support/llm-replay/src/index.ts:1092`](../../../deepseek-harness/packages/test-support/llm-replay/src/index.ts#L1092) | 录制/回放，短路掉真实网络 |

**为什么这么设计。** 把 seam 做成 waterfall 而不是「适配器内部钩子」，是因为「要不要发这个请求、发到哪个 provider、要不要重放」这些决定属于**外层策略**，不该污染 wire 适配器。Agent Note 明确列出三类用户：retry、replay、routing（@ [packages/llm/llm/src/index.ts:67](../../../deepseek-harness/packages/llm/llm/src/index.ts#L67)）。同时它给了一个明确的边界：waterfall 的**返回值**是 stream handle，所以「请求尝试」从外层返回 handle 那一刻就算开始，但这**不证明**惰性的终端适配器已经构造或已发 I/O（`docs/subsystems/llm-streaming.md:887` 明确写了这一点）。而 `LlmRuntime.stream()` 的 JSDoc 把失败归一化的归属划得很清：只有「终端适配器的选择、派发、迭代器构造和 `next()`」会被转成终止 chunk，中间件/嵌套调用/清理/消费者的失败仍照常抛出（@ [packages/llm/llm/src/index.ts:1154-1164](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1154-L1164)）。

**常见误解。** 「waterfall 监听者可以重写 `options.messages`」——对 loop 构建的请求不行。`GenerateOptions` 到达 waterfall 时是**深冻结**的（`markAgentLoopRequest` @ [packages/llm/llm/src/call-config.ts:83](../../../deepseek-harness/packages/llm/llm/src/call-config.ts#L83) + `Object.freeze` @ [packages/core/agent-loop/src/agent.ts:717](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L717)），JSDoc 写得很硬：「arrives deep-frozen (mutation throws)... listeners read it, never rewrite it」（@ [packages/llm/llm/src/index.ts:71-72](../../../deepseek-harness/packages/llm/llm/src/index.ts#L71-L72)）。手工构造的一次性调用没有这个标记，所以调用方自己负责在流结束前别改。

### 3.4 阶段 D：`adapterStream` —— 冻结之后、适配器之前的最后一道投影

**做什么。** `adapterStream` @ [packages/llm/llm/src/index.ts:1063](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1063) 在 `yield` 任何东西之前做完四类投影，顺序固定：

1. **文件 → handle 文本**（无条件，所有路由）：`projectFilesToText` @ :1098（实现 @ [packages/llm/llm/src/content.ts:188](../../../deepseek-harness/packages/llm/llm/src/content.ts#L188)）。任何 provider 都不会原生收到文件字节，只收到一行确定性文本（`fileHandleText` @ [packages/llm/llm/src/content.ts:154](../../../deepseek-harness/packages/llm/llm/src/content.ts#L154)），里面带名字、字节数、sha256 前 8 位和当前执行世界里的只读路径。
2. **图片 → 文本占位**（仅当路由的 `inputModalities` 明确不含 `image`）：`projectImagesForTextModel` @ :1103（实现 @ [packages/llm/llm/src/content.ts:288](../../../deepseek-harness/packages/llm/llm/src/content.ts#L288)）。注意判定条件是 `!== undefined && !includes('image')`——**未声明**模态（undefined）不清洗，交给适配器自己判断。
3. **工具声明与 developer 消息 → 按路由的 `toolUpdate` 投影**：`projectToolUpdates` @ :1106（实现 @ [packages/llm/llm/src/content.ts:366](../../../deepseek-harness/packages/llm/llm/src/content.ts#L366)）。`undefined` = 每次发完整声明、剥掉所有 developer 消息；`'addition-only'` = 保留 `tool-addition`、丢弃 `tool-removal`；`'in-history'` = 两者都保留。
4. **replay state 隔离**：`forAdapter(projectedOptions, adapter)` @ :1117（实现 @ :1022）。只有当**同一个适配器实例**同时拥有历史 assistant 消息的 provider 和当前目标的 provider 时，才把 `source.replayState` 传下去；否则剥掉（@ :1027-1031）。

之后 `dispatch(...)` @ :1009/1117 才真正进入适配器。

**为什么这么设计。** 这四种投影共享一个性质：它们都是**请求侧的可重建变换**，因此必须在唯一的派发点做一次，而不是让每个适配器各写一遍。README 把它们列成不变量：「File projection is unconditional」「Image projection follows the captured route」「Replay state travels only within one adapter」（`packages/llm/llm/README.md:144` / `:143` / `:141`）。特别值得注意的是 `adapterStream` 还负责**错误归一化的边界**：同步派发/迭代器构造失败在 @ :1120 转成 `adapterFailureChunk`，`iterator.next()` 失败在 @ :1135 转成同一个函数；而 `yield item.value` 被刻意放在适配器 `try` 之外（注释 @ :1142-1143），这样消费者恢复进生成器的失败仍然是被抛出的异常，不会误入请求恢复流程。

`adapterFailureChunk` @ :1183 的判定同样只有一条：`signal?.aborted || failure.code === 'ABORTED'` → `{ kind: 'aborted' }`，否则 `{ kind: 'error' }`。失败值先经 `normalizeLlmFailure` @ [packages/llm/llm/src/adapter-failure.ts:17](../../../deepseek-harness/packages/llm/llm/src/adapter-failure.ts#L17) 脱敏成 `LlmFailure`（只信任自己 `HarnessError` 的 code，第三方 SDK 的 code 一律归 `UNKNOWN`）。

**常见误解。** 「`IMAGE_OFFLOAD_REQUIRED` 由 runtime 自动降级」——不会。runtime 只提供 `requiredImageOffload` / `requestImageBudgetFailure`（@ [packages/llm/llm/src/request-images.ts:77](../../../deepseek-harness/packages/llm/llm/src/request-images.ts#L77) / :98）这两个纯函数，真正抛出并记录 `image/offload` 事件、再重试的是 `dsh-compaction-image-offload` 与适配器自己（`assertImagesFit` @ [packages/llm/llm-deepseek/src/images.ts:15](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L15)）。适配器「从不悄悄改写旧前缀」，超出预算就失败并报出**还要再 offload 几个**。

### 3.5 阶段 E：`DeepSeekAdapter` 的 HTTP 与 SSE（本节回答必答问题 2、3）

**做什么。** `generate` @ [packages/llm/llm-deepseek/src/adapter.ts:70](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L70) 是每条请求的**生命周期所有者**：

- 自建 `consumer = new AbortController()` @ :71，再与调用方信号合并：`AbortSignal.any([consumer.signal, options.signal])` @ :72；
- 用 `idleWatchdog(signal, connection.streamIdleTimeoutMs, 'MESSAGES_IDLE')` @ :73 包住迭代器（实现 @ [packages/util/timeout/src/index.ts:135](../../../deepseek-harness/packages/util/timeout/src/index.ts#L135)），每次读都用 `watchdog.next(iterator)` @ :77；
- `finally` 里 `consumer.abort()` @ :87 —— 无论正常结束、异常还是消费者提前 `return`，socket 都会被拆掉；随后 `void iterator.return(undefined).catch(() => {})` @ :92 是**故意不等**的（注释 @ :89-91 解释：abort 已经接管 teardown，等 drain 反而会挂住已经结算的结果）。

`request` @ :96 是单次 HTTP 尝试：

1. `prepareImages` @ :100（[`packages/llm/llm-deepseek/src/images.ts:44`](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L44)）把已 offload 的图片换成占位文本，其余读成 `RequestImageAttachment`；
2. `resolveAuth(connection, connection.baseURL)` @ :103，没有凭据抛 `MISSING_CREDENTIAL`（@ :65-68）；
3. 把凭据的 `revoked` 信号并入：`AbortSignal.any([signal, auth.revoked])` @ :106 —— **凭据被撤回与用户取消走同一条路径**；
4. 进入 `while (true)` 重试环 @ :113：先 `prepareFileIds`（Files API）@ :119，失败且是 `FileResolutionFailure` 就 `inline = true; continue` @ :121-123 改成 inline base64 重建整个请求（一次请求绝不会混用 file id 与 inline）；
5. `serialize(...)` @ :127 → `prepareRequestExtensions(...)` @ :136 让插件贡献顶层字段；
6. `fetch(messagesURL, { method:'POST', signal: live, body: extensions.payload, redirect:'error', headers })` @ :151-164；
7. 非 2xx：解析文本 → `providerErrorDetail` → `files.retry(detail)` 判断是否 stale file id 可重来一次（@ :172）→ 否则 `providerError(...)` 分类后 `throw LlmError.fromFailure(...)` @ :175；
8. 2xx：`await extensions.accept()` @ :177（**先 accept 再读 body**，与 wire-extensions 文档第 43 行一致），然后 `yield* translate(parseSse(response.body, activity), options.model)` @ :179。

`parseSse` @ [packages/llm/llm-deepseek/src/sse.ts:13](../../../deepseek-harness/packages/llm/llm-deepseek/src/sse.ts#L13) 只做四件事：`TextDecoderStream` + `EventSourceParserStream({ onComment: activity })` @ :14（**SSE 分帧完全委托给 `eventsource-parser`**）、每个事件和心跳注释都 `activity()` 喂看门狗 @ :16、`JSON.parse` 失败抛 `MALFORMED_RESPONSE` @ :19、`frame.event` 与 payload `type` 不一致也抛 @ :22-24。in-band 的 `event.type === 'error'` 直接 `throw providerError(event, undefined)` @ :25。

`translate` @ [packages/llm/llm-deepseek/src/translate.ts:127](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L127) 才把 SSE 事件变成 `StreamChunk`：

| Messages 事件 | 产出 |
|---|---|
| `message_start` | 无 chunk，`updateUsage(usage, message.usage)` @ :136 |
| `content_block_start` | `block-start` @ :150；若 block 自带初始文本再补一条 `text-delta`/`reasoning-delta` @ :152；tool_use 则补一条 `argumentsDelta: ''` 的 `tool-call-delta` @ :154 |
| `content_block_delta` | `text_delta`→`text-delta` @ :72；`thinking_delta`→`reasoning-delta` @ :77；`signature_delta`→**无 chunk**，只累积进 replay @ :80；`input_json_delta`→`tool-call-delta` @ :86（**工具参数增量拼接就在这里**：`block.json += argumentsDelta` @ :85，同时把 delta 转发给消费者） |
| `content_block_stop` | `block-end` @ :165，并用累积的 `block.json` 覆盖 `content.arguments` @ :164 |
| `message_delta` | 更新 stop_reason（`stopReason` @ :112 映射 end_turn/stop_sequence→stop、tool_use→tool-calls、max_tokens→max-tokens）与 usage @ :171；`refusal` 记成待抛错误 @ :169 |
| `message_stop` | `usage` @ :187 再 `finish` @ :188（带 `replayState`）；refusal 则先 yield usage 再抛 @ :176-177 |

**为什么这么设计。** 「块索引相关性」是这条缝的核心抽象：`block-start`/`block-end` 带 `index`，delta 也带 `index`，于是**适配器只需要产出格式正确的 chunk，块重组不是每个适配器的问题**（`docs/subsystems/llm-streaming.md:887`）。DeepSeek 的 `translate` 里维护 `blocks: Map<number, Block>` @ :128 并额外维护一个 `blocks.size` 作为**对外 index**（`startBlock(event, blocks.size)` @ :148）——即 wire 上的 index 可以是任意数字，对外一定是 0,1,2… 连续；这是 assembler 能容忍「delta-only 协议」的前提。第二条设计是 `usage`/`finish` 的严格顺序：`usage` 先、`finish` 后、之后什么都没有，由双胞胎 note 固化成契约（`.agents/notes/implemented/architecture/2026-06-13-twin-llm-adapters.md:18`）。

**取消在 HTTP 层的体现（必答问题 3）。** 三层信号合成，全部最终落到 `fetch` 的 `signal`：

| 层 | 位置 | 合并方式 |
|---|---|---|
| 调用方取消 | `options.signal` | `AbortSignal.any([consumer.signal, options.signal])` @ [packages/llm/llm-deepseek/src/adapter.ts:72](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L72) |
| 流空闲超时 | `idleWatchdog` 内部 `AbortController` | 同一个 `any` 里（`idleWatchdog` @ [packages/util/timeout/src/index.ts:141-144](../../../deepseek-harness/packages/util/timeout/src/index.ts#L141-L144)） |
| 凭据撤回 | `auth.revoked` | 再 `any` 一次 @ :106，成为 `live` |

`live` 同时用于：`prepareFileIds` 的 upload（`RequestFiles` 构造参数 @ :111）、`fetch` 的 `signal` @ :152、`live.throwIfAborted()` 的显式检查 @ :114 / :144。捕获侧靠**原因判定**而不是靠「谁 abort 的」：`timeoutOf(watchdog.signal, 'MESSAGES_IDLE')` 命中就抛 `TIMEOUT` @ :82，`options.signal?.aborted` 就抛 `ABORTED` @ :83，其余归 `TRANSPORT` @ :85。上游 `adapterStream` 再把 `ABORTED` 或已 abort 的任意失败统一成 `{ kind: 'aborted' }`。

**常见误解。** ①「SSE 是自己 split 的」——不是，`eventsource-parser` 的 stream 变换做分帧，`sse.ts` 只剩 JSON 解析与类型校验（Agent Note `.agents/notes/archived/simplification/2026-07-26-eventsource-parser-for-deepseek-sse.md` 记录了这次替换，本树只引其结论）。②「`thinking` 的 signature 会作为 chunk 传给消费者」——不会，signature 只进 `ReplayEnvelope`（`replay.ts` @ [packages/llm/llm-deepseek/src/replay.ts:29](../../../deepseek-harness/packages/llm/llm-deepseek/src/replay.ts#L29)），再随 `finish` 的 `replayState` 落到 assistant 消息上，下一轮由 `readReplay` 校验后还原成 `thinking.signature`（@ [packages/llm/llm-deepseek/src/serialize.ts:33-35](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L33-L35)）。跨模型时 `readReplay` 会返回 undefined（@ [packages/llm/llm-deepseek/src/replay.ts:63](../../../deepseek-harness/packages/llm/llm-deepseek/src/replay.ts#L63)），签名静默丢弃并报一次降级告警。

### 3.6 阶段 F：消息在哪一层「最终定型」（本节回答必答问题 1）

答案分两段，**没有任何一层单独「定型」**：

1. **session 层决定有哪些消息、顺序如何**：`Session.deriveMessages()` @ [packages/core/session-store/src/index.ts:558](../../../deepseek-harness/packages/core/session-store/src/index.ts#L558) 遍历 surface 节点，`deriveEventMessage` @ [packages/core/session/src/surface.ts:120](../../../deepseek-harness/packages/core/session/src/surface.ts#L120) 只把产生消息的事件投影成 `Message`（`user/message`、`system/message`、`developer/message`、`assistant/message`、`tool/result`），turn/step 边界与 `assistant/attempt` 一律投影成 `null`（@ :147-150）。空内容的 system/developer/assistant 也投影成 `null`（@ :141）。
2. **wire 层决定每类消息怎么落成 provider JSON**：`serialize()` @ [packages/llm/llm-deepseek/src/serialize.ts:58](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L58)。

`serialize` 的 role 映射表（按代码逐条实测）：

| `Message.role` | wire 落点 | 代码 |
|---|---|---|
| `system` | 声明 `systemPromptUpdate: 'in-history'` 且已有前序消息 → 推入 `systemUpdates`，在该轮 user 之后、下一个 assistant 之前 flush；否则拼进顶层 `system` 字符串（空行分隔、逐块 trim） | [`serialize.ts:107-117`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L107-L117)、`flushSystemUpdates` @ :86-90 |
| `developer` | 变成 `role: 'system'` 的 `WireMessage`，其 `tool-addition`/`tool-removal` 块变成 `tool_addition`/`tool_removal` + `tool_reference`；同样走 `systemUpdates` 延后 flush | [`serialize.ts:92-103`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L92-L103) |
| `user` | `role: 'user'`，content 逐块过 `input()`：`text` 保留、`image` 变 `{type:'text'}` handle + `{type:'image'}`（base64 或 file_id） | [`serialize.ts:122`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L122)、`input()` @ :66-80 |
| `assistant` | `text` / `thinking`（带 signature）/ `tool_use`（`input` 由 `arguments` JSON 解析，非法则 `{}`） | `assistant()` @ :27-40 |
| `tool` | `role: 'user'` + `{type:'tool_result', tool_use_id, content, is_error?}` | [`serialize.ts:120-121`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L120-L121) |
| 相邻同 role | 合并进同一个 `WireMessage.content` | [`serialize.ts:126-128`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L126-L128) |

随后两道**结构性校验**：重复 tool call id、tool result 无对应 call、以及「assistant 的 tool call 必须紧跟结果」（@ :132-146）。最后组装 `WireRequest`（@ :152-168）。

**为什么这么设计。** 「模型可见 ⟺ 已记录」这条不变量要求请求是会话日志的纯函数，所以**定型必须发生在既能看到日志、又能看到路由能力的地方**：日志视图归 session，路由能力（`systemPromptUpdate`、`toolUpdate`、模态）归适配器，二者只在 `serialize` 相遇。这也是为什么 `GenerateOptions.system` 只服务一次性调用方（loop 构建的请求留空，prompt 是 `messages` 里的第一条 system 消息）——[`packages/llm/llm/src/types.ts:577-581`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L577-L581) 的 JSDoc 明确写了这个分工。

**常见误解。** ①「`generateOptions.messages` 就是用户输入」——不是，它是**派生历史**，包含 runtime-context 的 `<system-reminder>` 快照（`RuntimeContextProjection` @ [packages/core/agent-loop/src/runtime-context.ts:37](../../../deepseek-harness/packages/core/agent-loop/src/runtime-context.ts#L37)）、compaction 摘要、tool result 等。②「tool result 是 content block」——不是，`ToolResultMessage` 是独立 role，不是 `ContentBlockMap` 成员（@ [packages/llm/llm/src/types.ts:144](../../../deepseek-harness/packages/llm/llm/src/types.ts#L144) 的 map 里没有 tool-result），只有 wire 层才把它塞进 `content`。③「system 消息永远在顶部」——只在 `systemPromptUpdate` 缺省时成立；声明 `in-history` 的路由会把后续 system 更新保留在**对话中段**（DeepSeek 默认目录里 `deepseek-flash` 就声明了 `'in-history'` @ [packages/llm/llm-deepseek/src/models.ts:14](../../../deepseek-harness/packages/llm/llm-deepseek/src/models.ts#L14)）。

### 3.7 阶段 G：HTTP 请求体逐字段对照表（特别要求）

字段名以 `WireRequest` @ [packages/llm/llm-deepseek/src/wire-types.ts:24](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L24) 为准，来源列写「哪个 TS 类型的哪一行」。

| HTTP 字段 | TS 类型 | 赋值位置 | 值来源 |
|---|---|---|---|
| `model` | `WireRequest.model: string` | [`serialize.ts:153`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L153) | `GenerateOptions.model` @ [`packages/llm/llm/src/types.ts:567`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L567)，原样透传 |
| `stream` | `WireRequest.stream: true` | [`serialize.ts:153`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L153) | 常量 `true`——适配器只发流式 |
| `messages` | `WireRequest.messages: WireMessage[]` @ [`wire-types.ts:28`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L28) | [`serialize.ts:153`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L153) | 由 `GenerateOptions.messages: RequestMessage[]`（@ [`types.ts:576`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L576)）逐条投影，见 3.6 的 role 表 |
| `messages[].role` | `WireMessage.role: 'user'\|'assistant'\|'system'` @ [`wire-types.ts:19`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L19) | [`serialize.ts:125`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L125)、`:101`、`:112` | `Message.role`，其中 `tool` → `'user'`，`developer` → `'system'` |
| `messages[].content` | `WireMessage.content: WireBlock[]` @ [`wire-types.ts:20`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L20) | [`serialize.ts:118-128`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L118-L128) | `ContentBlock` 逐块翻译（`text`/`thinking`/`tool_use`/`tool_result`/`image`/`tool_addition`/`tool_removal`） |
| `system` | `WireRequest.system?: string` @ [`wire-types.ts:29`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L29) | [`serialize.ts:157`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L157) | `[options.system, historySystem].join('\n\n')` @ `:151`；为空则整字段省略 |
| `max_tokens` | `WireRequest.max_tokens: number` @ [`wire-types.ts:27`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L27) | [`serialize.ts:154`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L154) | `options.maxTokens ?? model?.maxTokens ?? connection.maxTokens`——三级回退 |
| `thinking` | `WireRequest.thinking: { type: 'enabled'\|'disabled' }` @ [`wire-types.ts:30`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L30) | [`serialize.ts:155`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L155) | `effort === 'off'` → `disabled`，否则 `enabled` |
| `output_config.effort` | `WireRequest.output_config?: { effort: 'low'\|'high'\|'max' }` @ [`wire-types.ts:31`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L31) | [`serialize.ts:156`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L156) | `GenerateOptions.reasoningEffort`（@ [`types.ts:569`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L569)）→ 缺省 `connection.defaults.reasoningEffort` → `thinking:'disabled'` 时 `'off'` → 否则 `'high'`（@ `:147`）；`off` 时整字段省略 |
| `temperature` | `WireRequest.temperature?: number` @ [`wire-types.ts:32`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L32) | [`serialize.ts:158`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L158) | `GenerateOptions.temperature`（@ [`types.ts:586`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L586)），undefined 则省略。DeepSeek 在 thinking 开启时接受但忽略其值（`packages/llm/llm-deepseek/README.md` 明说） |
| `stop_sequences` | `WireRequest.stop_sequences?: string[]` @ [`wire-types.ts:33`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L33) | [`serialize.ts:159`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L159) | `GenerateOptions.stop`（@ [`types.ts:593`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L593)）——OpenAI 叫 `stop`，Messages 叫 `stop_sequences` |
| `tools[]` | `WireRequest.tools?: {...}[]` @ [`wire-types.ts:34-40`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L34-L40) | [`serialize.ts:160-167`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L160-L167) | `GenerateOptions.tools: ToolSchema[]`（@ [`types.ts:583`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L583)），**已经过 `projectToolUpdates` 投影** |
| `tools[].name` | 同上 | [`serialize.ts:162`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L162) | `ToolSchema.name` @ [`types.ts:524`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L524) |
| `tools[].description` | 同上 | [`serialize.ts:163`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L163) | `ToolSchema.description` @ [`types.ts:525`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L525) |
| `tools[].input_schema` | 同上 | [`serialize.ts:164`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L164) | `ToolSchema.parameters` @ [`types.ts:527`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L527)——TS 侧叫 parameters，wire 叫 `input_schema` |
| `tools[].defer_loading` | 同上 | [`serialize.ts:165`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L165) | `ToolSchema.deferLoading === true`（@ [`types.ts:523`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L523)），否则省略 |
| `dsh_*`（顶层扩展） | 不在 `WireRequest` 里 | `prepareRequestExtensions` @ [`packages/llm/llm-deepseek/src/request-extensions.ts:21`](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-extensions.ts#L21)，payload 合并在 `:42` | 插件经 `ctx.deepseekLlmApiExtensions.prepare()` 贡献；与基础字段冲突则抛 `REQUEST_EXTENSION` @ `:37` |
| （无对应字段） | — | — | `GenerateOptions.toolHistory`（@ [`types.ts:585`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L585)）、`sessionId`（@ `:599`）、`purpose`（@ `:605`）、`signal`（@ `:594`）**都不进 body**：`toolHistory` 只用于投影，后三者变成 HTTP 头（见下） |

HTTP 头与 body 的分工（同样以代码为准）：`x-deepseek-harness-session-id` @ [`adapter.ts:159`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L159)、`x-deepseek-harness-compact` @ `:162`（仅 `purpose === 'compaction'`）、`x-deepseek-harness-user-id` @ `:158`、`anthropic-version: 2023-06-01` @ `:156`、`anthropic-beta` @ `:157`（`files-api-2025-04-14` 与/或 `mid-conversation-tool-changes-2026-07-01`，常量在 [`messages-api.ts:4`](../../../deepseek-harness/packages/llm/llm-deepseek/src/messages-api.ts#L4) / `:7`）、`user-agent` 来自 `attributionHeaders()` @ `:154`。

### 3.8 阶段 H：模型目录与能力元数据

**做什么。** 有三层，别混：

| 层 | 类型 | 谁来回答 | 是否约束路由 |
|---|---|---|---|
| 广告目录 | `LlmModelInfo` @ [packages/llm/llm/src/types.ts:369](../../../deepseek-harness/packages/llm/llm/src/types.ts#L369) | `adapter.listModels()`（默认空数组 @ [index.ts:242](../../../deepseek-harness/packages/llm/llm/src/index.ts#L242)） | 否 |
| 精确模型 | `LlmResolvedModelInfo` @ [packages/llm/llm/src/types.ts:454](../../../deepseek-harness/packages/llm/llm/src/types.ts#L454) | `adapter.resolveModel()` / `prepareCall().model` | 否，但决定能力（上下文、模态、`systemPromptUpdate`、`toolUpdate`、reasoning efforts、`defaultMaxTokens`） |
| 可配置路由目录 | `LlmConfigurableProvider` @ [packages/llm/llm/src/types.ts:252](../../../deepseek-harness/packages/llm/llm/src/types.ts#L252) | 插件 `registerConfigurableProviders()` | 否，只服务设置界面 |

`normalizeModelInfo` @ [packages/llm/llm/src/index.ts:773](../../../deepseek-harness/packages/llm/llm/src/index.ts#L773) 是精确模型的**唯一**校验与脱拷贝点：provider/id 必须自洽、`context.contextWindow` 必须正整数、`systemPromptUpdate` 只允许 `'in-history'`（@ :805）、`toolUpdate` 只允许 `'in-history'`/`'addition-only'`（@ :813）、`defaultMaxTokens` 必须正安全整数、reasoning efforts 非空且不重复且 `defaultEffort` 必须在集合内。全部失败码都落在 `INVALID_MODEL_*` 上。

DeepSeek 侧：`DEFAULT_MODELS` @ [packages/llm/llm-deepseek/src/models.ts:8](../../../deepseek-harness/packages/llm/llm-deepseek/src/models.ts#L8) 只有两条——`deepseek-flash`（`inputModalities: ['text','image']`、`systemPromptUpdate: 'in-history'`、`toolUpdate: 'addition-only'`）与 `deepseek-v4-pro`（无任何可选声明）。`modelInfo()` @ [packages/llm/llm-deepseek/src/model-info.ts:64](../../../deepseek-harness/packages/llm/llm-deepseek/src/model-info.ts#L64) 的关键判断是**未编目的模型一律当 text-only**（@ :76-78，注释解释：声明未验证的图片能力会让 harness 持久化一份端点每次都会拒绝的输入）。reasoning efforts 固定四个 `off/low/high/max`（@ :11-32），`thinking: 'disabled'` 时收窄成只有 `off`（@ :33-39）。

**为什么这么设计。** 「目录是广告、精确解析才是权威」的分裂是为了让**任意 model 字符串**都能发出去（私有网关、新模型不用重新注册插件），同时让 GUI 这类需要可枚举列表的入口有稳定来源。`packages/llm/llm/README.md` 的 Known Limitations 里也留了一条相关边界：`GenerateOptions` 的采样参数只有 `temperature`/`maxTokens`/`stop`，没有 `tool_choice`/`top_p`/penalty——「词汇表随生产者增长」，不是遗漏。

**常见误解。** 「`listModels()` 空 = 没模型可用」——只是 GUI 选不到，`ctx.llm.stream()` 仍可发任意 model。反向的误解也要注意：`isModelInCatalog` @ [packages/llm/llm/src/index.ts:741](../../../deepseek-harness/packages/llm/llm/src/index.ts#L741) 对未注册 provider 直接返回 `false`，不抛错。

### 3.9 阶段 I：重试为什么不会重放已提交的 system 与 user（本节回答必答问题 4）

**做什么。** `llm-retry` 是监听 `agent/request-error` 的**函数插件**，不引入新服务、不改 loop 分支（@ [packages/llm/llm-retry/src/index.ts:22](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L22) 起）。`recover()` @ :191 的判定顺序：

1. `policy === undefined` → `next()`（没有服务注册代就没有策略，比如纯中间件路由）；
2. `policy.mode === 'always'` → 先问下游（`settleDownstream(next)` @ :202），下游说 retry 就 retry，否则继续按 always 走；
3. 普通模式且 `!policy.retryableCodes.includes(failure.code)` → `next()` @ :213；
4. 从 `llmRetry` 会话投影读出该 `(provider, policyKey)` 已重试次数 @ :218-220，普通模式超过 `maxRetries` 就 `next()` @ :221；
5. 计算延迟：`providerRetryAfterMs` 有效且不超 `maxDelayMs` 就用它，否则 `localDelay(...)` @ :60（指数 × 对称抖动，钳到 `maxDelayMs`）；
6. `backoff(...)` @ :147 **先** `agent.session.append('llm/retry', eventData)` @ :185（可取消等待之前就落盘），等完再 append `llm/retry-started` @ :187，返回 `{ kind: 'retry' }` @ :188。

**「已提交」的准确范围。** 重试点位于 `step()` 的 `while (true)` 里（@ [packages/core/agent-loop/src/agent.ts:431](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L431)），`continue` @ :545 回到循环顶部；而**写入动作全在循环顶部、且在首次尝试时才做**：

| 状态 | 位置 | 重试时是否重放 |
|---|---|---|
| `systemUpdates()` 写出的 `system/message` | [`agent.ts:442`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L442) | **不重放**（除非中间发生过压缩：`systemUpdates(retry)` 在 `retry && !state.needsRebuild` 时返回空数组 @ [packages/core/system-prompt/src/index.ts:838](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L838)） |
| 进入本步的 `user/message` | [`agent.ts:445`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L445) 的 `if (firstAttempt)` 块内 | **不重放**（`firstAttempt` @ :460 已置 false） |
| `request/header` / `request/context` | `buildRequest` @ :638 内（`requestHeaderLogged` / 值比较决定写不写） | 值不变则不写；变化才写 `reason: 'change'` @ :665-670 |
| 失败的 `assistant/attempt` | [`agent.ts:526-529`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L526-L529) | 每次尝试都写一条，**这是重试的durable痕迹** |
| `llm/retry` / `llm/retry-started` | [`llm-retry:index.ts:185`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L185) / `:187` | 每次调度写一对 |

所以「已提交」= **system messages + 本步 user messages + 请求信封快照 + 上次失败的 attempt**。重试不重放前两者，因为 `deriveMessages()` 每次从日志重新派生历史——日志里已经有的东西，重放只会让它们出现两次。这也解释了 [`agent.ts:441`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L441) 那行注释：「A retry writes only the rebuild that an intervening compaction requires」。

**为什么这么设计。** 归因于一条更强的不变量：失败的请求不能污染模型历史。`assistant/attempt` 是 log-only 的（[`packages/core/session/src/types.ts:347`](../../../deepseek-harness/packages/core/session/src/types.ts#L347)），`deriveEventMessage` 对它返回 `null`（@ [packages/core/session/src/surface.ts:147-150](../../../deepseek-harness/packages/core/session/src/surface.ts#L147-L150)），所以失败的半截输出永远不进下一轮 prompt；而成功的那次会以 `assistant/message` 进 surface。Terminal 失败归一化那条 note 把这个边界说成「loop 消费一种失败表示」（`.agents/notes/implemented/architecture/2026-07-29-terminal-llm-stream-failures.md:17`），其代价是放弃原始异常的同一性，换来消费端不必再猜「哪个语句抛的」。

**常见误解。** ①「重试会重发同一个 HTTP 请求字节」——不会，重试是新的 `prepareCall`（`prepareRequest` 在循环顶部每轮都调 @ :432），所以可能拿到新的凭据、新的 attempt id；模型目录在两次尝试之间变化会体现为新的 `request/header`。②「`always` 模式会无限重试到天荒地老」——它会一直重试，但 `cancellableDelay` @ :84 与 `ctx.fiber` 生命周期都会中断；插件 dispose 时 `lifetime.abort()` 并 `Promise.allSettled([...active])` 等待在途回调（`apply` @ :248-252）。

### 3.10 阶段 J：token 计量（不在流里，在日志上）

**做什么。** `TokenMeter` @ [packages/llm/token-meter/src/index.ts:86](../../../deepseek-harness/packages/llm/token-meter/src/index.ts#L86) 是重放式服务，不参与 streaming。`measure(session, requestHeader?)` @ :150 的流程：`_sync(session)` 追平日志 → `_routeImagePricing(header)` @ :198 从 `ctx.llm.imageRequestPricing(provider, model)` 取该路由的图片定价 @ :201 → `priceSurface(state.surface, pricing, fileText)` @ [packages/llm/token-meter/src/route-pricing.ts:32](../../../deepseek-harness/packages/llm/token-meter/src/route-pricing.ts#L32) 逐节点重算 → 与 anchor 比较得出 `TokenMeasurement`。

两处与 LLM 缝直接耦合：

1. **图片定价**：`LlmImageRequestPricing.priceImages(images)` @ [packages/llm/llm/src/types.ts:219](../../../deepseek-harness/packages/llm/llm/src/types.ts#L219) 由适配器同步实现（**禁止 I/O**，JSDoc 明说），DeepSeek 版是 `deepSeekImageRequestPricing` @ [packages/llm/llm-deepseek/src/request-pricing.ts:90](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-pricing.ts#L90)——它复刻了 `projectImagesForTextModel` 的文本替换（`textOnlyPrice` @ [packages/llm/llm-deepseek/src/request-pricing.ts:72](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-pricing.ts#L72)，用的就是同一个 `textOnlyImageText`）与 offload 占位文本（`offloadedImageText` @ [packages/llm/llm-deepseek/src/request-pricing.ts:102](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-pricing.ts#L102)），保证「计价用的文本 = 实际发出的文本」。
2. **文件 handle 文本**：`ctx.llm.fileRequestText(ref)` @ [packages/llm/llm/src/index.ts:684](../../../deepseek-harness/packages/llm/llm/src/index.ts#L684)，实现直接复用 `fileHandleText` @ [packages/llm/llm/src/content.ts:154](../../../deepseek-harness/packages/llm/llm/src/content.ts#L154)，即与 `projectFilesToText` 同一函数——这是「计价与派发不能漂移」的机械保证。

**为什么这么设计。** token 计量的输入必须是**日志**而不是**流**：流只存在于一次尝试的内存里，而上下文压力要跨 resume/fork/compaction 保持可重建。`usage` chunk 真正被消费的地方是两处：`streamUsage` @ [packages/llm/token-meter/src/turn-usage.ts:77](../../../deepseek-harness/packages/llm/token-meter/src/turn-usage.ts#L77)（按 Turn 汇总）与 `usageOf` @ [packages/llm/token-meter/src/usage-projection.ts:82](../../../deepseek-harness/packages/llm/token-meter/src/usage-projection.ts#L82)（逐次结算），两者都用 `lastAssistantStreamChunk(stream, 'usage')` 从**已落盘的 compact stream** 里回溯最后一个 usage chunk，而不是从内存里的 assembler 读。

**常见误解。** 「`TokenUsage` 的四个桶可以直接相加」——`inputTokens` 是**不含缓存**的输入，计费输入 = `inputTokens + cacheReadTokens + cacheWriteTokens`；`reasoningTokens` 已包含在 `outputTokens` 里，再加一次就是重复计费（@ [packages/llm/llm/src/types.ts:174-196](../../../deepseek-harness/packages/llm/llm/src/types.ts#L174-L196) 与 `docs/subsystems/llm-streaming.md:344`）。DeepSeek 的 `translate` 在 `message_stop` 时把 `totalTokens` 显式算成四项之和（@ [packages/llm/llm-deepseek/src/translate.ts:173](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L173)）。

### 3.11 阶段 K：图片与文件附件

**做什么。** 图片有两条完全不同的路径，取决于路由是否声明 `image` 模态：

| 情况 | 谁处理 | 结果 |
|---|---|---|
| 路由 `inputModalities` 不含 `image` | runtime `projectImagesForTextModel` @ [packages/llm/llm/src/index.ts:1103](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1103) | 每个 image 变成确定性文本 `textOnlyImageText` @ [packages/llm/llm/src/content.ts:79](../../../deepseek-harness/packages/llm/llm/src/content.ts#L79) |
| 路由含 `image` 且未被 offload | 适配器 `prepareImages` @ [packages/llm/llm-deepseek/src/images.ts:44](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L44) | `attachments.readImageRequest(ref, resolveRequestImageTarget(model, ref), signal)` @ :60 得到请求版本，再由 `serialize` 写成 base64 或 file_id @ [`serialize.ts:75-79`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L75-L79) |
| 图片被标记 `offloaded: true` | `projectOffloadedImages` @ [packages/llm/llm-deepseek/src/images.ts:49](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L49) | 变成 `offloadedImageText` 占位（带路径时给只读路径） |
| 路由含 `image` 但超预算 | `assertImagesFit` @ [packages/llm/llm-deepseek/src/images.ts:15](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L15) | 抛 `IMAGE_OFFLOAD_REQUIRED`，`LlmFailure.offloadImages` 告诉上层还要撤几张 |

文件只有一条路径：**任何 provider 都收不到文件字节**。runtime 无条件把 `FileBlock` 换成 `fileHandleText`（@ [packages/llm/llm/src/index.ts:1098](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1098)、[`content.ts:154`](../../../deepseek-harness/packages/llm/llm/src/content.ts#L154)），模型拿到的是「文件名 + 字节数 + sha256 前 8 位 + 只读保存路径 + 用文件工具去读它」的一段提示。

**为什么这么设计。** 图片与文件被刻意做成**不对称**：图片是「可能原生支持」的能力，所以先投影再按路由能力分流；文件是「一律不支持」，所以无条件投影。README 把后者写成不变量（`packages/llm/llm/README.md` 的 "File projection is unconditional"）。图片侧的预算设计还有一条理由：`requiredImageOffload` 的结果只依赖**长度序列**，因此「该撤几张」在任何路由上算出来都一样，offload 决策可以记录成一条共享的 durable 事实，而不是每个适配器各算一套。

**常见误解。** ①「file id 与 inline 可以混用」——`request` 的 `inline` 是整请求级开关（@ [packages/llm/llm-deepseek/src/adapter.ts:112](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L112)/126），一次请求绝不同时出现两种 image source。②「图片 URL 也能发」——`WireInput` 只有 `base64` 与 `file` 两种 source（@ [packages/llm/llm-deepseek/src/wire-types.ts:4-7](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L4-L7)），没有 URL 形式。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `stream` | [`packages/llm/llm/src/index.ts:173`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173) | entry_anchor：`PreparedLlmCall` 上的一次性派发入口 |
| 2 | `PreparedAdapterCall` | [`packages/llm/llm/src/index.ts:177`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L177) | 适配器「一代」的模型元信息 + 绑定 stream |
| 3 | `LlmAdapter` | [`packages/llm/llm/src/index.ts:190`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L190) | 提供者基类（7 个可选钩子 + 1 个抽象方法） |
| 4 | `prepareCall` | [`packages/llm/llm/src/index.ts:272`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L272) | 基类默认实现：resolveModel + stream 组合 |
| 5 | `LlmRuntime` | [`packages/llm/llm/src/index.ts:336`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L336) | 缝的服务实现：注册表 + 流式调用 API |
| 6 | `'llm/stream'` | [`packages/llm/llm/src/index.ts:78`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L78) | waterfall 声明（`@mode waterfall`） |
| 7 | `streamWithRegistration` | [`packages/llm/llm/src/index.ts:1169`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1169) | waterfall 唯一派发点 |
| 8 | `adapterStream` | [`packages/llm/llm/src/index.ts:1063`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1063) | 冻结后、适配器前的投影与错误归一化边界 |
| 9 | `forAdapter` | [`packages/llm/llm/src/index.ts:1022`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1022) | replay state 只在同一适配器实例内传递 |
| 10 | `adapterFailureChunk` | [`packages/llm/llm/src/index.ts:1183`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1183) | 抛出的失败 → 终止 finish chunk |
| 11 | `PreparedDispatch` | [`packages/llm/llm/src/index.ts:1210`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1210) | prepared 分支复用的四个捕获值 |
| 12 | `registerAdapter` | [`packages/llm/llm/src/index.ts:383`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L383) | 以 provider 为键的原子注册 |
| 13 | `prepareRoutes` | [`packages/llm/llm/src/index.ts:419`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L419) | 整批校验、失败不改状态 |
| 14 | `commitRoutes` | [`packages/llm/llm/src/index.ts:450`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L450) | 单同步区间换路由 + 发 `llm/adapters-updated` |
| 15 | `resolveCallWithInfo` | [`packages/llm/llm/src/index.ts:907`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L907) | 适配器默认值materialize + reasoning 校验 |
| 16 | `normalizeModelInfo` | [`packages/llm/llm/src/index.ts:773`](../../../deepseek-harness/packages/llm/llm/src/index.ts#L773) | 精确模型元信息的唯一校验/脱拷贝点 |
| 17 | `callConfigEquals` | [`packages/llm/llm/src/call-config.ts:66`](../../../deepseek-harness/packages/llm/llm/src/call-config.ts#L66) | 「调用参数有没有被改」的字段级比较 |
| 18 | `markAgentLoopRequest` | [`packages/llm/llm/src/call-config.ts:83`](../../../deepseek-harness/packages/llm/llm/src/call-config.ts#L83) | 给 loop 请求打进程内身份 |
| 19 | `StreamChunk` | [`packages/llm/llm/src/types.ts:496`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L496) | 7 种 chunk 的封闭联合 |
| 20 | `ContentBlockMap` | [`packages/llm/llm/src/types.ts:144`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L144) | 7 种内容块（**无** tool-result） |
| 21 | `FinishReasonMap` | [`packages/llm/llm/src/types.ts:163`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L163) | stop/tool-calls/max-tokens/aborted/error |
| 22 | `TokenUsage` | [`packages/llm/llm/src/types.ts:182`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L182) | 四个不相交计数桶 |
| 23 | `GenerateOptions` | [`packages/llm/llm/src/types.ts:564`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L564) | 一次请求的完整信封 |
| 24 | `ToolSchema` | [`packages/llm/llm/src/types.ts:517`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L517) | `deferLoading`/name/description/parameters |
| 25 | `LlmFailure` | [`packages/llm/llm/src/types.ts:48`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L48) | 可序列化失败事实（status/retryAfter/requestId/offloadImages） |
| 26 | `LlmResolvedModelInfo` | [`packages/llm/llm/src/types.ts:454`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L454) | 精确模型元信息（能力来源） |
| 27 | `LlmModelInfo` | [`packages/llm/llm/src/types.ts:369`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L369) | 广告目录条目（不约束路由） |
| 28 | `LlmImageRequestPricing` | [`packages/llm/llm/src/types.ts:219`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L219) | 适配器同步实现的每图定价 |
| 29 | `LlmImageRequestBudget` | [`packages/llm/llm/src/types.ts:400`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L400) | 路由侧图片字节/张数预算 |
| 30 | `SystemPromptUpdate` | [`packages/llm/llm/src/types.ts:440`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L440) | 只有 `'in-history'` 一个值 |
| 31 | `ToolUpdate` | [`packages/llm/llm/src/types.ts:451`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L451) | `'in-history'` / `'addition-only'` |
| 32 | `ReplayEnvelope` | [`packages/llm/llm/src/types.ts:474`](../../../deepseek-harness/packages/llm/llm/src/types.ts#L474) | response + 每块 opaque 元数据 |
| 33 | `BlockAssembler` | [`packages/llm/llm/src/assembler.ts:38`](../../../deepseek-harness/packages/llm/llm/src/assembler.ts#L38) | 唯一的 chunk→block 折叠算法 |
| 34 | `push` | [`packages/llm/llm/src/assembler.ts:49`](../../../deepseek-harness/packages/llm/llm/src/assembler.ts#L49) | 按 chunk.type 分发累加 |
| 35 | `tool-call-delta` | [`packages/llm/llm/src/assembler.ts:69`](../../../deepseek-harness/packages/llm/llm/src/assembler.ts#L69) | 工具参数字符串增量拼接 |
| 36 | `interruptedBlocks` | [`packages/llm/llm/src/assembler.ts:169`](../../../deepseek-harness/packages/llm/llm/src/assembler.ts#L169) | 取消时只能finalize 文本/推理前缀 |
| 37 | `assembled` | [`packages/llm/llm/src/assembler.ts:135`](../../../deepseek-harness/packages/llm/llm/src/assembler.ts#L135) | 内容与 replay 元数据共用一次 keep/drop 决策 |
| 38 | `normalizeLlmFailure` | [`packages/llm/llm/src/adapter-failure.ts:17`](../../../deepseek-harness/packages/llm/llm/src/adapter-failure.ts#L17) | 失败值 → 冻结 `LlmFailure`，第三方 code 归 UNKNOWN |
| 39 | `LLM_FAILURE_CODES` | [`packages/llm/llm/src/error.ts:17`](../../../deepseek-harness/packages/llm/llm/src/error.ts#L17) | 全部内置失败码 + `retryChoice` 标记 |
| 40 | `resolveRetryPolicy` | [`packages/llm/llm/src/retry-policy.ts:156`](../../../deepseek-harness/packages/llm/llm/src/retry-policy.ts#L156) | 校验/默认/冻结一条路由策略 |
| 41 | `DEFAULT_RETRYABLE_CODES` | [`packages/llm/llm/src/retry-policy.ts:19`](../../../deepseek-harness/packages/llm/llm/src/retry-policy.ts#L19) | 默认 6 个可重试码 |
| 42 | `projectFilesToText` | [`packages/llm/llm/src/content.ts:188`](../../../deepseek-harness/packages/llm/llm/src/content.ts#L188) | 文件→handle 文本（无条件） |
| 43 | `projectImagesForTextModel` | [`packages/llm/llm/src/content.ts:281`](../../../deepseek-harness/packages/llm/llm/src/content.ts#L281) | 图片→文本占位（仅 text-only 路由） |
| 44 | `projectToolUpdates` | [`packages/llm/llm/src/content.ts:366`](../../../deepseek-harness/packages/llm/llm/src/content.ts#L366) | 按 `toolUpdate` 选 developer 消息与声明集 |
| 45 | `fileHandleText` | [`packages/llm/llm/src/content.ts:154`](../../../deepseek-harness/packages/llm/llm/src/content.ts#L154) | 模型可见的文件唯一表示 |
| 46 | `requiredImageOffload` | [`packages/llm/llm/src/request-images.ts:77`](../../../deepseek-harness/packages/llm/llm/src/request-images.ts#L77) | 超预算时该撤几张（纯函数） |
| 47 | `requestImageBudgetFailure` | [`packages/llm/llm/src/request-images.ts:98`](../../../deepseek-harness/packages/llm/llm/src/request-images.ts#L98) | 包装成 `IMAGE_OFFLOAD_REQUIRED` 失败 |
| 48 | `AssistantStreamAccumulator` | [`packages/llm/llm/src/assistant-stream.ts:99`](../../../deepseek-harness/packages/llm/llm/src/assistant-stream.ts#L99) | 时间戳+delta 的紧凑 durable 表示 |
| 49 | `DeepSeekAdapter` | [`packages/llm/llm-deepseek/src/adapter.ts:22`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L22) | exit_anchor：Messages 直连实现 |
| 50 | `prepareCall` | [`packages/llm/llm-deepseek/src/adapter.ts:50`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L50) | 覆写：把 connection 捕获进闭包 |
| 51 | `generate` | [`packages/llm/llm-deepseek/src/adapter.ts:70`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L70) | 每请求生命周期 + consumer abort + 看门狗 |
| 52 | `AbortSignal.any` | [`packages/llm/llm-deepseek/src/adapter.ts:72`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L72) | 调用方信号与内部 consumer 合并 |
| 53 | `idleWatchdog` | [`packages/util/timeout/src/index.ts:135`](../../../deepseek-harness/packages/util/timeout/src/index.ts#L135) | 空闲超时（`MESSAGES_IDLE`） |
| 54 | `request` | [`packages/llm/llm-deepseek/src/adapter.ts:96`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L96) | 单次 HTTP 尝试（含 inline 回退环） |
| 55 | `live` | [`packages/llm/llm-deepseek/src/adapter.ts:106`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L106) | 再并入凭据撤回信号的最终信号 |
| 56 | `messagesURL` | [`packages/llm/llm-deepseek/src/adapter.ts:130`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L130) | `${messagesApiRoot(baseURL)}/messages` |
| 57 | `fetch` | [`packages/llm/llm-deepseek/src/adapter.ts:151`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L151) | 唯一出网调用，`redirect: 'error'` |
| 58 | `attributionHeaders` | [`packages/llm/llm-deepseek/src/adapter.ts:154`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L154) | 归属头（契约要求，非可选） |
| 59 | `extensions.accept` | [`packages/llm/llm-deepseek/src/adapter.ts:177`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L177) | 2xx 之后、读 body 之前提交扩展 |
| 60 | `translate` | [`packages/llm/llm-deepseek/src/adapter.ts:179`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L179) | `parseSse` 的输出接进 translator |
| 61 | `parseSse` | [`packages/llm/llm-deepseek/src/sse.ts:13`](../../../deepseek-harness/packages/llm/llm-deepseek/src/sse.ts#L13) | SSE 分帧（eventsource-parser）+ JSON 校验 |
| 62 | `translate` | [`packages/llm/llm-deepseek/src/translate.ts:127`](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L127) | Messages 事件 → `StreamChunk` |
| 63 | `deltaChunk` | [`packages/llm/llm-deepseek/src/translate.ts:66`](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L66) | 各类 delta 的分派与 signature 静默处理 |
| 64 | `input_json_delta` | [`packages/llm/llm-deepseek/src/translate.ts:83`](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L83) | 工具参数增量拼接的发生点 |
| 65 | `stopReason` | [`packages/llm/llm-deepseek/src/translate.ts:112`](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L112) | provider stop_reason → `FinishReason` |
| 66 | `serialize` | [`packages/llm/llm-deepseek/src/serialize.ts:58`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L58) | 请求体定型的唯一函数 |
| 67 | `input` | [`packages/llm/llm-deepseek/src/serialize.ts:66`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L66) | user/tool-result 块 → `WireInput` |
| 68 | `flushSystemUpdates` | [`packages/llm/llm-deepseek/src/serialize.ts:86`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L86) | in-history 模式下 system 更新的插入点 |
| 69 | `assistant` | [`packages/llm/llm-deepseek/src/serialize.ts:27`](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L27) | text/thinking/tool_use 三种块 |
| 70 | `WireRequest` | [`packages/llm/llm-deepseek/src/wire-types.ts:24`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L24) | HTTP body 的 TS 类型（字段对照表的依据） |
| 71 | `WireBlock` | [`packages/llm/llm-deepseek/src/wire-types.ts:10`](../../../deepseek-harness/packages/llm/llm-deepseek/src/wire-types.ts#L10) | 会话轮次的块联合 |
| 72 | `messagesApiRoot` | [`packages/llm/llm-deepseek/src/messages-api.ts:14`](../../../deepseek-harness/packages/llm/llm-deepseek/src/messages-api.ts#L14) | baseURL 归一（末尾 `/v1` 不重复） |
| 73 | `DEFAULT_MODELS` | [`packages/llm/llm-deepseek/src/models.ts:8`](../../../deepseek-harness/packages/llm/llm-deepseek/src/models.ts#L8) | 两条官方目录条目及能力声明 |
| 74 | `modelInfo` | [`packages/llm/llm-deepseek/src/model-info.ts:64`](../../../deepseek-harness/packages/llm/llm-deepseek/src/model-info.ts#L64) | 未编目模型当 text-only 的判定 |
| 75 | `providerError` | [`packages/llm/llm-deepseek/src/transport.ts:34`](../../../deepseek-harness/packages/llm/llm-deepseek/src/transport.ts#L34) | HTTP/in-band 错误 → `LlmError` 分类 |
| 76 | `retryAfterMs` | [`packages/llm/llm-deepseek/src/transport.ts:22`](../../../deepseek-harness/packages/llm/llm-deepseek/src/transport.ts#L22) | `Retry-After` 秒或 HTTP-date → 正毫秒 |
| 77 | `prepareImages` | [`packages/llm/llm-deepseek/src/images.ts:44`](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L44) | offload 投影 + 请求版本读取 + 预算断言 |
| 78 | `assertImagesFit` | [`packages/llm/llm-deepseek/src/images.ts:15`](../../../deepseek-harness/packages/llm/llm-deepseek/src/images.ts#L15) | 超预算抛 `IMAGE_OFFLOAD_REQUIRED` |
| 79 | `RequestFiles` | [`packages/llm/llm-deepseek/src/request-files.ts:95`](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-files.ts#L95) | Files API 解析与 stale-id 单次重试 |
| 80 | `deepSeekImageRequestPricing` | [`packages/llm/llm-deepseek/src/request-pricing.ts:90`](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-pricing.ts#L90) | 复刻派发文本的每图定价 |
| 81 | `prepareRequestExtensions` | [`packages/llm/llm-deepseek/src/request-extensions.ts:21`](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-extensions.ts#L21) | `dsh_*` 顶层字段的合并与冲突检测 |
| 82 | `replayState` | [`packages/llm/llm-deepseek/src/replay.ts:29`](../../../deepseek-harness/packages/llm/llm-deepseek/src/replay.ts#L29) | 构造 versioned replay 信封 |
| 83 | `readReplay` | [`packages/llm/llm-deepseek/src/replay.ts:39`](../../../deepseek-harness/packages/llm/llm-deepseek/src/replay.ts#L39) | 校验并还原 thinking signature |
| 84 | `registerDeepSeekProvider` | [`packages/llm/llm-deepseek/src/host.ts:46`](../../../deepseek-harness/packages/llm/llm-deepseek/src/host.ts#L46) | 适配器构造 + 注册 + 策略热替换 |
| 85 | `recover` | [`packages/llm/llm-retry/src/index.ts:191`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L191) | 重试判定主函数 |
| 86 | `localDelay` | [`packages/llm/llm-retry/src/index.ts:60`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L60) | 指数退避 + 对称抖动 |
| 87 | `backoff` | [`packages/llm/llm-retry/src/index.ts:147`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L147) | 先落 `llm/retry` 再可取消等待 |
| 88 | `cancellableDelay` | [`packages/llm/llm-retry/src/index.ts:84`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L84) | 等待可被 abort 打断 |
| 89 | `apply` | [`packages/llm/llm-retry/src/index.ts:121`](../../../deepseek-harness/packages/llm/llm-retry/src/index.ts#L121) | 注册投影 + 监听 + dispose 时 drain |
| 90 | `TokenMeter` | [`packages/llm/token-meter/src/index.ts:86`](../../../deepseek-harness/packages/llm/token-meter/src/index.ts#L86) | 重放式计量服务 |
| 91 | `measure` | [`packages/llm/token-meter/src/index.ts:150`](../../../deepseek-harness/packages/llm/token-meter/src/index.ts#L150) | 日志→压力/表面测量 |
| 92 | `priceSurface` | [`packages/llm/token-meter/src/route-pricing.ts:32`](../../../deepseek-harness/packages/llm/token-meter/src/route-pricing.ts#L32) | 路由定价替换固定启发式 |
| 93 | `deriveMessages` | [`packages/core/session-store/src/index.ts:558`](../../../deepseek-harness/packages/core/session-store/src/index.ts#L558) | 从日志派生模型历史 |
| 94 | `deriveEventMessage` | [`packages/core/session/src/surface.ts:120`](../../../deepseek-harness/packages/core/session/src/surface.ts#L120) | 只投影 5 类事件，attempt 为 null |
| 95 | `buildRequest` | [`packages/core/agent-loop/src/agent.ts:638`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L638) | 记录 header/context 并冻结请求 |
| 96 | `prepareRequest` | [`packages/core/agent-loop/src/agent.ts:595`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L595) | 每轮尝试都调 `prepareCall` |
| 97 | `agent/request-error` | [`packages/core/agent/src/runtime-types.ts:390`](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L390) | 重试策略的接驳点（载荷无失败历史） |
| 98 | `systemUpdates` | [`packages/core/system-prompt/src/index.ts:835`](../../../deepseek-harness/packages/core/system-prompt/src/index.ts#L835) | 重试且 `needsRebuild` 为假时返回 `[]`（判定 @ :838） |
| 99 | `AgentModel.select` | [`packages/core/agent/src/model-selection.ts:113`](../../../deepseek-harness/packages/core/agent/src/model-selection.ts#L113) | 模型选择的唯一合法写入点 |
| 100 | `EpochHeader` | [`packages/core/session/src/types.ts:233`](../../../deepseek-harness/packages/core/session/src/types.ts#L233) | 请求信封的 durable 形状 |

## 5. 边界说明

本流程**穿过一条真正的网络边界**，其余全在一个 Node 进程内。

| 边界 | 两侧符号 | 类型 | 说明 |
|---|---|---|---|
| runtime ↔ adapter | `dispatch` @ [packages/llm/llm/src/index.ts:1117](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1117) → `DeepSeekAdapter.stream` @ [packages/llm/llm-deepseek/src/adapter.ts:55](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L55) | 同进程抽象方法调用 | 唯一的分派点；此前所有投影已完成 |
| **adapter ↔ 网络** | `fetch` @ [packages/llm/llm-deepseek/src/adapter.ts:151](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L151) | **HTTP `POST` + `accept: text/event-stream` 响应**（HTTP 版本由 `fetch` 实现协商，代码不指定） | `signal: live`、`redirect: 'error'`；请求体是 JSON 整串，响应体是 SSE 字节流 |
| **adapter ↔ SSE 解码** | `parseSse` @ [packages/llm/llm-deepseek/src/sse.ts:13](../../../deepseek-harness/packages/llm/llm-deepseek/src/sse.ts#L13) | **SSE 分帧**（`TextDecoderStream` + `EventSourceParserStream`） | 分包、`event:`/`data:` 多行合并、`\n\n` 边界全交给 `eventsource-parser`；注释行（心跳）只用来喂看门狗 |
| **adapter ↔ SSE→chunk 语义** | `translate` @ [packages/llm/llm-deepseek/src/translate.ts:127](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L127) | 同进程异步生成器 | wire 事件 index → 连续对外 index；`usage`/`finish` 顺序在此固定 |
| adapter ↔ Files API | `RequestFiles` @ [packages/llm/llm-deepseek/src/request-files.ts:95](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-files.ts#L95) → `DeepSeekFilesClient` @ [packages/llm/llm-deepseek/src/files-api.ts:134](../../../deepseek-harness/packages/llm/llm-deepseek/src/files-api.ts#L134) | **HTTP**（`${messagesApiRoot(baseURL)}/files` @ [files-api.ts:145](../../../deepseek-harness/packages/llm/llm-deepseek/src/files-api.ts#L145),206，同样携带凭据与 beta 头） | 只在请求含图片且走 file-id 模式时发生；失败降级为 inline |
| 吊销凭据 ↔ 请求 | `auth.revoked` @ [packages/llm/llm-deepseek/src/adapter.ts:106](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L106) | AbortSignal | 与用户取消同路径，最终表现为 `aborted` |
| loop ↔ retry 插件 | `agent/request-error` @ [packages/core/agent/src/runtime-types.ts:390](../../../deepseek-harness/packages/core/agent/src/runtime-types.ts#L390) | Cordis waterfall | 不跨进程、不跨网络；策略随注册代捕获 |

关于 HTTP/SSE 的两点必须写清：

1. **请求侧不流式**。`body: extensions.payload` 是一个已经 `JSON.stringify` 完的整串（[`request-extensions.ts:42`](../../../deepseek-harness/packages/llm/llm-deepseek/src/request-extensions.ts#L42)），不存在分块上传。
2. **响应侧严格单遍**。`response.body` 只能被消费一次；`translate` 是唯一的消费者（[`adapter.ts:179`](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L179)），并且 `message_stop` 之后立即 `return`（[`translate.ts:189`](../../../deepseek-harness/packages/llm/llm-deepseek/src/translate.ts#L189)）。若流在 `message_stop` 之前结束，`translate` 抛 `STREAM_CLOSED`（@ :192），再由 `adapterStream` 归一化成终止 `finish` chunk。

## 6. 与其他流程的衔接

- `H-TURN-TO-LLM` ← FLOW-03：本流程从 `stream` @ [packages/llm/llm/src/index.ts:173](../../../deepseek-harness/packages/llm/llm/src/index.ts#L173) 起接。上游负责「选中模型并进入适配器绑定」——具体是 `prepareRequest` @ [packages/core/agent-loop/src/agent.ts:595](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L595) 调 `prepareCall`，再 `buildRequest` @ :638 冻结请求。本流程往回只交代两件事：`prepareCall` 的取消会阻止 system/user 提交（`docs/architecture.md:97`），以及模型选择只能经 `AgentModel.select` @ [packages/core/agent/src/model-selection.ts:113](../../../deepseek-harness/packages/core/agent/src/model-selection.ts#L113) 写入。

本流程**没有**在本文件内新增其它 handoff 条目：与 FLOW-06（工具调用语义）的分界是 `translate` 产出的 `tool-call-delta`/`block-end`，与 FLOW-07（prompt 内容）的分界是 `serialize` 收到的 `messages` 已经是派生历史。这两处都不改变本流程的入口/出口锚点，故不另设 anchor_id。

## 7. open_questions

1. **裸 stream 与 prepared stream 的元信息可能不同。** `adapterStream` 在 `prepared === undefined` 时会**再调一次** `adapter.prepareCall()`（@ [packages/llm/llm/src/index.ts:1075](../../../deepseek-harness/packages/llm/llm/src/index.ts#L1075)），因此 `ctx.llm.stream()` 直接调用（compaction 摘要 @ [packages/compaction/compaction-basic/src/summarizer.ts:140](../../../deepseek-harness/packages/compaction/compaction-basic/src/summarizer.ts#L140)、auto-review @ [packages/experimental/auto-review/src/index.ts:696](../../../deepseek-harness/packages/experimental/auto-review/src/index.ts#L696)）走的是「waterfall 之后才绑定」的路径，而 agent-loop 走「绑定后才 waterfall」。两次 `resolveModel` 之间若配置代变化，`systemPromptUpdate`/`toolUpdate` 投影可能落在不同能力上。本树无运行手段验证这一差异是否真实发生，以及 `serialize` 是否会因此看到不该出现的 developer 消息。
2. **`projectToolUpdates` 与 `serialize` 的校验分工。** `serialize` 对非 developer 消息里的 `tool-addition`/`tool-removal` 抛 `UNSUPPORTED_CONTENT`（@ [packages/llm/llm-deepseek/src/serialize.ts:104](../../../deepseek-harness/packages/llm/llm-deepseek/src/serialize.ts#L104)），但把这两个块类型投影掉的逻辑在 runtime 的 `projectToolUpdates`（@ [packages/llm/llm/src/content.ts:366](../../../deepseek-harness/packages/llm/llm/src/content.ts#L366)）。当路由声明了 `toolUpdate` 且历史里存在非 developer 携带此类块（是否可能由插件写入，本树未见生产者）时，失败点在 serialize 而非投影。归属边界未在文档中单独说明。
3. **`purpose` → HTTP 头的映射是硬编码。** `x-deepseek-harness-compact: 1` 只在 `purpose === 'compaction'` 时加（@ [packages/llm/llm-deepseek/src/adapter.ts:162](../../../deepseek-harness/packages/llm/llm-deepseek/src/adapter.ts#L162)），而 `LlmRequestPurposeMap` 是 merge-extensible 的（@ [packages/llm/llm/src/types.ts:555](../../../deepseek-harness/packages/llm/llm/src/types.ts#L555)；当前四个声明分别是 `'compaction'` @ [packages/compaction/compaction-basic/src/types.ts:9](../../../deepseek-harness/packages/compaction/compaction-basic/src/types.ts#L9)、`'session-title'` @ [packages/session/session-title-llm/src/index.ts:11](../../../deepseek-harness/packages/session/session-title-llm/src/index.ts#L11)、`'timeline-report'` @ [packages/experimental/timeline/src/summary.ts:12](../../../deepseek-harness/packages/experimental/timeline/src/summary.ts#L12)、`'auto-review'` @ [packages/experimental/auto-review/src/index.ts:13](../../../deepseek-harness/packages/experimental/auto-review/src/index.ts#L13)）。新增 purpose 是否应获得自己的头、由谁决定，代码里没有对应机制。
4. **`resolveCallConfig` 与 `prepareCall` 的重复解析。** 前者（@ [packages/llm/llm/src/index.ts:893](../../../deepseek-harness/packages/llm/llm/src/index.ts#L893)）在 subagent/acp/sdk/session-controller 里被单独调用来校验选择，后者在真正请求时再解析一次；两次之间配置变化会让「校验过的选择」与「实际发出的请求」不同代。是否算可接受地把校验与派发解耦，本树没有注释说明。
5. **`imageRequestTarget` 的生产消费者只有一处。** 除 token-meter 走 `imageRequestPricing` 外，`llm.imageRequestTarget` 在 [`packages/experimental/cua/src/index.ts:175`](../../../deepseek-harness/packages/experimental/cua/src/index.ts#L175) 之外没有其它生产调用者（`packages/experimental` 的状态独立于交付）。该方法是否只服务 screenshot 一类实验路径，未在 README 的 Known Limitations 里登记。
