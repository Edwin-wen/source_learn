---
doc_id: FLOW-12
title: 模型 API 出站链路与遥测
owner: flow-api
status: done
confidence: high
source_root: /home/edwin/SourceCode/claude-code-main
source_rev: no-git
scope_in:
  - "src/services/api/（20 个 .ts 文件，claude.ts 3419 行 / withRetry.ts 822 行 / errors.ts 1207 行 / logging.ts 788 行 / promptCacheBreakDetection.ts 727 行 / client.ts 389 行 / errorUtils.ts 260 行 / usage.ts 63 行 / bootstrap.ts / filesApi.ts / sessionIngress.ts / metricsOptOut.ts / referral.ts / grove.ts）"
  - "src/utils/betas.ts、src/constants/betas.ts（beta header 常量与合并）"
  - "src/services/analytics/（index.ts:logEvent:133、config.ts、datadog.ts、firstPartyEventLogger.ts、firstPartyEventLoggingExporter.ts、metadata.ts、growthbook.ts）"
  - "src/utils/telemetry/（instrumentation.ts、events.ts、sessionTracing.ts、betaSessionTracing.ts、perfettoTracing.ts、bigqueryExporter.ts）"
  - "src/cost-tracker.ts、src/utils/modelCost.ts、src/services/tokenEstimation.ts、src/utils/tokens.ts"
  - "src/services/claudeAiLimits.ts、claudeAiLimitsHook.ts、rateLimitMessages.ts、rateLimitMocking.ts、mockRateLimits.ts、policyLimits/"
  - "src/utils/apiPreconnect.ts、src/utils/http.ts、src/utils/proxy.ts、src/utils/mtls.ts、src/utils/diagLogs.ts、src/utils/debug.ts"
  - "src/services/toolUseSummary/、src/services/PromptSuggestion/、src/utils/sideQuery.ts（作为「额外的小模型调用」举例）"
scope_out:
  - "主循环控制流本身（FLOW-03）：query() 的 while(true)、工具编排、压缩、transcript 落盘"
  - "认证凭据的获取与刷新（FLOW-02）：本流程只消费 getAnthropicClient 内部已完成鉴权后的 client"
  - "UI 层对 rate limit 的渲染细节（FLOW-09）与斜杠命令实现（FLOW-08），仅在解释「用户看到什么」时点到行号"
entry_anchor: "queryModelWithStreaming @ src/services/api/claude.ts:752"
exit_anchor: "logEvent @ src/services/analytics/index.ts:133"
handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-LOOP-TO-API"
    from: "deps.callModel @ src/query.ts:659"
    to:   "queryModelWithStreaming @ src/services/api/claude.ts:752"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-API-TO-LOOP"
    from: "content_block_stop 处 newMessages.push(m) + yield m @ src/services/api/claude.ts:2209"
    to:   "query.ts 的 for await 消费点，assistantMessages.push(message) @ src/query.ts:826"
unverifiable:
  - "依赖版本（无 package.json，@anthropic-ai/sdk / bedrock-sdk / vertex-sdk / foundry-sdk 版本均不可知）"
  - "演化史（无 .git，无法 git log / git blame；所有「为什么改成这样」只能引用代码内注释）"
  - "SDK 内部的 SSE 帧解析与 Stream 实现（无 node_modules，src/ 里只有消费方）"
  - "feature('XXX') 编译期常量在外部 npm 构建中的实际取值（本树看不到 bun:bundle 的替换结果）"
  - "GrowthBook 动态配置的真实内容（tengu-off-switch / tengu_event_sampling_config / tengu_disable_streaming_to_non_streaming_fallback 等的服务端返回值）"
  - "src/types/message.ts 缺失（180 个文件、181 条 import 语句引用该模块，全部为 import type，零值引用；树内无此文件，见 open_questions）"
open_questions:
  - "src/types/message.ts 在树内不存在，但 180 个 .ts/.tsx 文件共 181 条 import 语句从 'types/message.js'（相对形式 81×`../../`、71×`../`、20×`src/`、4×`./`、4×`../../../`、1×`src//`）引用该模块，且**全部 181 条都是 `import type`、零值引用**。因此 Message / AssistantMessage / UserMessage / StreamEvent / SystemAPIErrorMessage 的**字段级定义**无法在本树内读到；第 5 节只写能从生产方（claude.ts / utils/messages.ts 的构造字面量）反推出的字段，不外推。与之对照：总控的 `_missing-modules.md` §二 把该模块记为『纯类型缺失，import type 引用文件数 = 1』，与本文实测的 180 个文件不一致，疑为两侧扫描口径差异（本文按 import 语句计数、含全部相对与别名形式），已按要求上报为契约不符项。"
  - "Message 联合类型缺失导致的直接后果：无法确认 StreamEvent 是否除 {type:'stream_event', event, ttftMs?} 之外还有别的成员。"
  - "withRetry 的 DEFAULT_MAX_RETRIES=10 与 MAX_529_RETRIES=3 是常量；但「10 次重试 + 每次最长 32s 退避」在真实网络下的总耗时上界，本树无法测量（不可运行）。"
  - "queryModelWithoutStreaming 走的是同一条 queryModel 生成器（752 与 709 都 yield* queryModel），因此「非流式」在本树内指的是**消费者不转发增量**，而非不发 stream:true 请求；unless 另有参数覆盖，否则该结论只在 paramsFromContext 未改 stream 字段时成立 —— paramsFromContext 内没有 stream 字段，stream:true 只在 1824 行被加进 create() 的参数。此点已核，但「非流式 API 请求」是否存在于其它路径（executeNonStreamingRequest:818 明确不带 stream）需与 FLOW-03 对齐。"
  - "telemetry 的 OTEL 导出目标、采样率、Datadog 之外的 sink 是否启用，取决于运行时环境变量与 org 设置（isAnalyticsDisabled 的三个 provider 开关 + isTelemetryDisabled），本树只能读到判定逻辑。"
  - "CLAUDE_CODE_UNATTENDED_RETRY（feature('UNATTENDED_RETRY') 包裹）在外部构建中是否被剔除，无法从本树确认。"
  - "错误文案里出现的 GitHub issue 编号（GH #32920 / #32742 / #1513 / #10883 / #10789 / #20031、inc-4029 / inc-4258、PR #19823 / #18143 / #21729 / #25424）指向外部上下文，本树内无法打开，仅作为代码注释原样记录。"
---

## 1. 一句话总览

`query.ts` 的 `deps.callModel()`（[`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659)）把一批内部 `Message` 交给 `queryModelWithStreaming`（[`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)），后者经 `withStreamingVCR`（[`src/services/vcr.ts:349`](../../../claude-code-main/src/services/vcr.ts#L349)）落到 3419 行文件里的核心生成器 `queryModel`（[`src/services/api/claude.ts:1017`](../../../claude-code-main/src/services/api/claude.ts#L1017)）：它在同一函数内完成「门控 → beta header 合并 → 工具 schema → 消息归一化与修复 → system prompt 切块并打 `cache_control` → `paramsFromContext` 成形请求体 → `withRetry` 包住 `client.beta.messages.create({...params, stream:true}).withResponse()` → 逐 SSE 事件累加 → 用 `addToTotalSessionCost` 记钱 → 用 `logAPISuccessAndDuration` 上报」共五段、跨 `src/services/api/` 与 `src/services/analytics/` 两个顶层目录的链路；失败时由 `withRetry`（[`src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170)）在本层重试、由 `FallbackTriggeredError`（[`src/services/api/withRetry.ts:160`](../../../claude-code-main/src/services/api/withRetry.ts#L160)）向 [`src/query.ts:894`](../../../claude-code-main/src/query.ts#L894) 抛信号触达上层换模型。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant L as query.ts attemptWithFallback 654
    participant S as queryModelWithStreaming 752
    participant V as withStreamingVCR 349
    participant Q as queryModel 1017
    participant W as withRetry 170
    participant K as getAnthropicClient 88
    participant A as beta.messages.create 1822
    participant D as message_delta 2213
    participant C as addToTotalSessionCost 278
    participant G as logAPISuccessAndDuration 581

    L->>S: deps.callModel(options) 659
    S->>V: withStreamingVCR(messages, fn)
    V->>Q: yield* queryModel(...) 771
    Q->>Q: isNonCustomOpusModel + tengu-off-switch 1030
    Q->>Q: getMergedBetas 1071 / toolToAPISchema 1235
    Q->>Q: normalizeMessagesForAPI 1266 / ensureToolResultPairing 1301
    Q->>Q: stripExcessMediaItems 1312 / buildSystemPromptBlocks 1376
    Q-)Q: recordPromptState 1471 (PROMPT_CACHE_BREAK_DETECTION)
    Q->>W: withRetry(getClient, operation, opts) 1778

    loop attempt = 1 .. maxRetries+1  189
        W->>K: getClient() (首次 / 401 / Bedrock / Vertex 鉴权错 / 陈旧连接)
        K-->>W: Anthropic client
        W->>Q: operation(client, attempt, retryContext)
        Q->>Q: paramsFromContext(context) 1538
        Q->>A: create({...params, stream:true}).withResponse()
        alt 可重试错误 (5xx / 408 / 409 / 429 / 连接 / 529 且属前台 querySource)
            A-->>W: APIError
            W-)L: yield createSystemAPIErrorMessage(api_retry)
            W->>W: getRetryDelay 530 (500ms * 2^(n-1), 上限 32s, +0~25% 抖动)
            W->>A: 下一轮重试
        else 连续 529 达 MAX_529_RETRIES 且有 fallbackModel
            W-->>L: throw FallbackTriggeredError 347
            L->>L: currentModel = fallbackModel; attemptWithFallback = true 896
        else 404 且拿不到流
            Q->>Q: executeNonStreamingRequest 2650
        end
    end

    A-->>Q: Stream<BetaRawMessageStreamEvent>
    Q->>Q: startSessionActivity('api_call') 1931
    loop for await (const part of stream) 1940
        Q->>Q: message_start -> ttftMs 1982 / updateUsage 1983
        Q->>Q: content_block_delta -> 字符串拼接 2053
        Q-)L: yield AssistantMessage 2210
    end
    Q->>D: stop_reason 2242 / usage 回填 2246
    D->>C: calculateUSDCost 2251 -> addToTotalSessionCost 2252
    C->>C: logEvent('tengu_advisor_tool_token_usage') 306 (仅 advisor 用量)
    Q->>G: logAPISuccessAndDuration 2858
    G->>G: logEvent('tengu_api_success') 463
    G-)G: logOTelEvent('api_request') 718
    Q->>Q: releaseStreamResources / cleanupStream 2898
```

降级与兜底分支在同一张图的 `alt` 里：**404 流式端点不可用 → 非流式**、**连续 529 → 换模型（跨进程内重试层）**、**流中途异常 → 非流式回放（可被 `CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK` 或 `tengu_disable_streaming_to_non_streaming_fallback` 关掉）**。usage 回填有两条：流式在 `message_delta`（2213→2246），非流式在 `finally` 里用 `fallbackMessage.message.usage` 补记（2824）。

## 3. 分阶段正文

### 3.1 交棒与入口包装：752 → 349 → 1017

**做什么**
`queryModelWithStreaming` 本身不做事，只是把调用包进 `withStreamingVCR` 再 `yield*` 给 `queryModel`；`queryModelWithoutStreaming`（[`src/services/api/claude.ts:709`](../../../claude-code-main/src/services/api/claude.ts#L709)）走**同一个** `queryModel`，区别是它用 `for await` 把生成器吃掉、只留最后一条 `type === 'assistant'` 的消息返回（并且把「信号已 abort」翻译成 `APIUserAbortError`）。`withStreamingVCR` 只在 `shouldUseVCR()` 为真时改行为：把整段流先缓冲成数组、交给 `withVCR` 录制/回放，否则直接透传。

**关键锚点**
- [`queryModelWithStreaming @ src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)
- [`queryModelWithoutStreaming @ src/services/api/claude.ts:709`](../../../claude-code-main/src/services/api/claude.ts#L709)
- [`yield* queryModel(...) @ src/services/api/claude.ts:771`](../../../claude-code-main/src/services/api/claude.ts#L771)
- [`withStreamingVCR @ src/services/vcr.ts:349`](../../../claude-code-main/src/services/vcr.ts#L349)
- [`withVCR @ src/services/vcr.ts:88`](../../../claude-code-main/src/services/vcr.ts#L88)
- [`queryModel @ src/services/api/claude.ts:1017`](../../../claude-code-main/src/services/api/claude.ts#L1017)
- [`productionDeps @ src/query/deps.ts:33`](../../../claude-code-main/src/query/deps.ts#L33)（[`callModel: queryModelWithStreaming @ src/query/deps.ts:35`](../../../claude-code-main/src/query/deps.ts#L35) → 依赖注入点）

**为什么这么设计**
`queryModelWithoutStreaming` 的注释写明要「继续把生成器消费完，以确保 `logAPISuccessAndDuration` 被调用（它在所有 yield 之后才执行）」。也就是说**非流式不是另一条协议路径，而是同一个流式实现的消费者**：协议层只有一套，日志与用量核算只写一遍。VCR 的存在使同一份 `messages` 可以被录制/回放，属于测试与复现设施，不属于线上默认路径（`shouldUseVCR()` 为假时零开销透传）。

**常见误解**
把「非流式」理解成「发一个不带 `stream: true` 的请求」。实际上 `stream: true` 只在 1824 行被加进 `create()` 参数，`queryModelWithoutStreaming` 同样会走这一行——它只是不把增量转发给调用方。真正不带流的是另一个函数 `executeNonStreamingRequest`（[`src/services/api/claude.ts:818`](../../../claude-code-main/src/services/api/claude.ts#L818)），它是**流失败后的兜底**，不是 `queryModelWithoutStreaming` 的实现。

### 3.2 请求前置门控：off-switch、请求链、Bedrock 推理配置

**做什么**
进入 `queryModel` 后先做三件与请求体无关的事：(1) 对「非订阅用户 + 非自定义 Opus 模型」查 `tengu-off-switch` 动态配置，命中就直接吐一条错误消息并 `return`（不发请求）；(2) 从消息数组里推导 `previousRequestId`，用于把同一条会话链的请求串起来；(3) 若 provider 是 Bedrock 且模型串里带 `application-inference-profile`，先解析出后端真实模型名得到 `resolvedModel`（后续算钱用它）。

**关键锚点**
- [`isNonCustomOpusModel(options.model) @ src/services/api/claude.ts:1033`](../../../claude-code-main/src/services/api/claude.ts#L1033)
- [`getDynamicConfig_BLOCKS_ON_INIT @ src/services/api/claude.ts:1035`](../../../claude-code-main/src/services/api/claude.ts#L1035)
- [`logEvent('tengu_off_switch_query', {}) @ src/services/api/claude.ts:1043`](../../../claude-code-main/src/services/api/claude.ts#L1043)
- [`getPreviousRequestIdFromMessages @ src/services/api/claude.ts:1055`](../../../claude-code-main/src/services/api/claude.ts#L1055)
- [`getInferenceProfileBackingModel @ src/services/api/claude.ts:1060`](../../../claude-code-main/src/services/api/claude.ts#L1060)

**为什么这么设计**
注释直说「先查便宜的：off-switch 那个 await 会阻塞在 GrowthBook 初始化上（~10ms）；对非 Opus 模型（haiku、sonnet）整段 await 被跳过；订阅用户根本不走这条路径」。把成本最高的判定放在最后、并用模型类型短路，是这个函数开头的固定写法。`previousRequestId` 的注释解释了作用域：它按 `messages` 数组隔离，主线程/子 Agent/teammate 各自一条链，「也自然处理回滚/撤销，因为被移除的消息不在数组里」。

**常见误解**
把 `previousRequestId` 当成「同一个 session 的唯一请求 id」。它是「从历史消息里找到的上一条 assistant 的 requestId」，用于链式归因，不是新生成的 id；新生成的客户端 id 是另一回事（3.7 的 `clientRequestId`）。

### 3.3 beta header 与工具 schema 组装

**做什么**
先算 `isAgenticQuery`（按 `querySource` 前缀判定），再用 `getMergedBetas(model, {isAgenticQuery})` 取「模型自带的 beta + SDK 传入的 beta」；随后按需追加：advisor header（`ADVISOR_BETA_HEADER`，只要 advisor 开启就加，注释说明是为了让非 agentic 查询也能解析历史里的 advisor 块）、tool search header（**Bedrock 例外**，必须走 `extraBodyParams` 而不是 betas 数组）、`PROMPT_CACHING_SCOPE_BETA_HEADER`（全局缓存开启时）。然后判定工具搜索是否启用、算出 `filteredTools`（未发现的 deferred 工具不发给 API），并用 `toolToAPISchema` 并发地把每个工具转成 API schema。

**关键锚点**
- [`getMergedBetas @ src/utils/betas.ts:397`](../../../claude-code-main/src/utils/betas.ts#L397)
- [`betas.push(ADVISOR_BETA_HEADER) @ src/services/api/claude.ts:1077`](../../../claude-code-main/src/services/api/claude.ts#L1077)
- [`isToolSearchEnabled @ src/services/api/claude.ts:1120`](../../../claude-code-main/src/services/api/claude.ts#L1120)
- [`toolSearchHeader @ src/services/api/claude.ts:1177`](../../../claude-code-main/src/services/api/claude.ts#L1177)（Bedrock 走 extraBody，见 3.6 的 extraBodyParams）
- [`shouldUseGlobalCacheScope @ src/utils/betas.ts:227`](../../../claude-code-main/src/utils/betas.ts#L227)
- [`betas.push(PROMPT_CACHING_SCOPE_BETA_HEADER) @ src/services/api/claude.ts:1221`](../../../claude-code-main/src/services/api/claude.ts#L1221)
- [`toolToAPISchema @ src/utils/api.ts:119`](../../../claude-code-main/src/utils/api.ts#L119)
- [`toolSchemas = await Promise.all(...) @ src/services/api/claude.ts:1235`](../../../claude-code-main/src/services/api/claude.ts#L1235)
- [`betas.push(toolSearchHeader) @ src/services/api/claude.ts:1180`](../../../claude-code-main/src/services/api/claude.ts#L1180)（前面 1179 行的条件是 `getAPIProvider() !== 'bedrock'`）

**为什么这么设计**
两条注释点明了取舍：其一，`toolToAPISchema` 传入的是**完整** `tools` 而非 `filteredTools`，因为 `ToolSearchTool` 的 prompt 需要列出全部可发现的 MCP 工具，「过滤只影响实际发给 API 的工具，不影响模型看到的工具描述」；其二，`toolToAPISchema` 里工具 schema 是「会话级稳定的 base + 每次请求的 overlay」，注释说明 `cache_control` 与 `defer_loading` 才逐请求变化，因此 base 被缓存（`toolSchemaCache`），避免 GrowthBook 中途翻转导致序列化字节变化而打碎缓存。

**常见误解**
以为「`filteredTools` 就是最终发出去的工具集」。`allTools = [...toolSchemas, ...extraToolSchemas]`（claude.ts 里 `extraToolSchemas` 在 advisor 开启时会追加一个 `advisor_20260301` 服务端工具），所以最终数组比 `filteredTools` 多；而且 advisor 工具被**故意放在最后**，注释说「这样切 `/advisor` 只抖动小尾巴，不动被缓存的 prefix」。

### 3.4 消息归一化与四道修复

**做什么**
`logEvent('tengu_api_before_normalize')` 记下归一化前的消息条数，然后依次做：`normalizeMessagesForAPI`（核心归一化）→ 若工具搜索未启用则剥掉 `tool_reference` 与 tool_use 的 `caller` 字段 → `ensureToolResultPairing` 修复 tool_use/tool_result 配对 → 若没有 advisor header 则 `stripAdvisorBlocks` → `stripExcessMediaItems` 把媒体块压到 100 个以内。最后 `logEvent('tengu_api_after_normalize')` 与 `computeFingerprintFromMessages` 算指纹。

**关键锚点**
- [`logEvent('tengu_api_before_normalize', ...) @ src/services/api/claude.ts:1261`](../../../claude-code-main/src/services/api/claude.ts#L1261)
- [`normalizeMessagesForAPI @ src/services/api/claude.ts:1266`](../../../claude-code-main/src/services/api/claude.ts#L1266)（定义在 [`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989)）
- [`ensureToolResultPairing @ src/services/api/claude.ts:1301`](../../../claude-code-main/src/services/api/claude.ts#L1301)（定义在 [`src/utils/messages.ts:5133`](../../../claude-code-main/src/utils/messages.ts#L5133)）
- [`stripExcessMediaItems @ src/services/api/claude.ts:1312`](../../../claude-code-main/src/services/api/claude.ts#L1312)（定义 [`src/services/api/claude.ts:956`](../../../claude-code-main/src/services/api/claude.ts#L956)；上限常量 [`API_MAX_MEDIA_PER_REQUEST @ src/constants/apiLimits.ts:94`](../../../claude-code-main/src/constants/apiLimits.ts#L94)，值为 100）
- [`logEvent('tengu_api_after_normalize', ...) @ src/services/api/claude.ts:1318`](../../../claude-code-main/src/services/api/claude.ts#L1318)
- [`computeFingerprintFromMessages @ src/services/api/claude.ts:1325`](../../../claude-code-main/src/services/api/claude.ts#L1325)

**为什么这么设计**
三处注释给了明确的「不打补丁就会 400」理由：`ensureToolResultPairing` 是为了「恢复 remote/teleport 会话时可能出现的 tool_use/tool_result 错配」——给孤儿 tool_use 补合成 error result、删掉指向不存在 tool_use 的孤儿 result；`stripExcessMediaItems` 是因为「API 拒绝超过 100 个媒体项，且返回的错误很难恢复，所以静默丢弃最旧的」；指纹必须在「注入合成消息（如 deferred 工具名）之前」算，否则指纹反映的不是真实用户输入。

**常见误解**
以为 `ensureToolResultPairing` 是「跳过错配的消息」。它不跳过，而是**改写**：插入合成的 error 型 `tool_result` 或删除孤儿 result，从而让请求仍然合法。这解释了为什么有些「模型看到一条奇怪的错误工具结果」其实来自客户端修补，而不是服务端。

### 3.5 system prompt 切块与 cache_control 打点（问题 2）

**做什么**
先把 `attribution header`、CLI sysprompt prefix、调用方传入的 systemPrompt、以及可选的 advisor / chrome 指令拼成 `SystemPrompt`，`logAPIPrefix` 打一条调试日志，然后 `buildSystemPromptBlocks` 按 `splitSysPromptPrefix` 的结果切块，并对「`cacheScope !== null` 的块」逐个挂 `cache_control`。消息侧则由 `addCacheBreakpoints` 在**恰好一条**消息上挂 `cache_control`。`getCacheControl` 是唯一构造点，它只产出三种字段组合：`{type:'ephemeral'}`、加 `ttl:'1h'`、加 `scope:'global'`。

**关键锚点**
- [`getPromptCachingEnabled @ src/services/api/claude.ts:333`](../../../claude-code-main/src/services/api/claude.ts#L333)
- [`getCacheControl @ src/services/api/claude.ts:358`](../../../claude-code-main/src/services/api/claude.ts#L358)
- [`should1hCacheTTL(querySource) @ src/services/api/claude.ts:371`](../../../claude-code-main/src/services/api/claude.ts#L371)（该行即 `...(should1hCacheTTL(querySource) && { ttl: '1h' })`）
- [`scope === 'global' @ src/services/api/claude.ts:372`](../../../claude-code-main/src/services/api/claude.ts#L372)（该行即 `...(scope === 'global' && { scope })`）
- [`should1hCacheTTL @ src/services/api/claude.ts:393`](../../../claude-code-main/src/services/api/claude.ts#L393)
- [`buildSystemPromptBlocks @ src/services/api/claude.ts:3213`](../../../claude-code-main/src/services/api/claude.ts#L3213)
- 系统块挂载点 [`cache_control: getCacheControl({...}) @ src/services/api/claude.ts:3230`](../../../claude-code-main/src/services/api/claude.ts#L3230)
- [`splitSysPromptPrefix @ src/utils/api.ts:321`](../../../claude-code-main/src/utils/api.ts#L321)
- [`addCacheBreakpoints @ src/services/api/claude.ts:3063`](../../../claude-code-main/src/services/api/claude.ts#L3063)
- [`markerIndex @ src/services/api/claude.ts:3089`](../../../claude-code-main/src/services/api/claude.ts#L3089)
- [`userMessageToMessageParam @ src/services/api/claude.ts:588`](../../../claude-code-main/src/services/api/claude.ts#L588)（`cache_control` 在 603 / 615）
- [`assistantMessageToMessageParam @ src/services/api/claude.ts:633`](../../../claude-code-main/src/services/api/claude.ts#L633)（`cache_control` 在 648 / 663）
- [`cache_reference: block.tool_use_id @ src/services/api/claude.ts:3202`](../../../claude-code-main/src/services/api/claude.ts#L3202)
- [`recordPromptState @ src/services/api/promptCacheBreakDetection.ts:247`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L247)
- [`checkResponseForCacheBreak @ src/services/api/promptCacheBreakDetection.ts:437`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L437)
- [`logEvent('tengu_prompt_cache_break', ...) @ src/services/api/promptCacheBreakDetection.ts:590`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L590)
- [`MIN_CACHE_MISS_TOKENS @ src/services/api/promptCacheBreakDetection.ts:120`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L120)（2000）
- [`CACHE_TTL_1HOUR_MS @ src/services/api/promptCacheBreakDetection.ts:126`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L126)

`cache_control` 的实际落点（全部实测）：
1. **system 的块级**：`buildSystemPromptBlocks`（3213）对 `splitSysPromptPrefix` 返回的每个块，若 `block.cacheScope !== null` 就挂 `getCacheControl({scope: block.cacheScope, querySource})`（3230）。`splitSysPromptPrefix` 的注释给出三种形态：MCP 工具存在时 ≤3 块（attribution 无 scope、prefix `'org'`、其余 `'org'`）；全局缓存 + 有边界标记时 ≤4 块（静态段 `'global'`、动态段 `null`）；默认 ≤3 块全部 `'org'`。
2. **消息级**：`addCacheBreakpoints`（3063）算出 `markerIndex`（默认最后一条消息；`skipCacheWrite` 时为倒数第二条），只在该条消息的**最后一个内容块**上挂 `cache_control`（`userMessageToMessageParam` 603/615、`assistantMessageToMessageParam` 648/663）；assistant 侧还额外排除 `thinking` / `redacted_thinking` / connector_text 块。
3. **tool_result 的 `cache_reference`**：缓存开启时，给「严格位于最后一个 cache_control 标记之前」的 tool_result 块补 `cache_reference = tool_use_id`（3202）。
4. **工具 schema 的 `cache_control`**：`toolToAPISchema` 支持 `options.cacheControl`（[`src/utils/api.ts:119`](../../../claude-code-main/src/utils/api.ts#L119)，赋值在 228），但 [`claude.ts:1237`](../../../claude-code-main/src/services/api/claude.ts#L1237) 的调用**没有传**这个参数；树内实际传 `cacheControl` 的只有权限分类器 `yoloClassifier`（[`src/utils/permissions/yoloClassifier.ts:1096`](../../../claude-code-main/src/utils/permissions/yoloClassifier.ts#L1096)）。

`getPromptCachingEnabled`（333）的判定顺序：`DISABLE_PROMPT_CACHING` 全局关 → 否则 `DISABLE_PROMPT_CACHING_HAIKU` 且 model 等于 `getSmallFastModel()` → 否则 `DISABLE_PROMPT_CACHING_SONNET` 且等于默认 Sonnet → 否则 `DISABLE_PROMPT_CACHING_OPUS` 且等于默认 Opus → 全不命中返回 `true`。**没有**「按模型能力判定」的逻辑，全是环境变量开关。另有覆盖点：`options.enablePromptCaching ?? getPromptCachingEnabled(...)`（1374），调用方可以逐个请求覆盖。

`should1hCacheTTL`（393）的判定：Bedrock + `ENABLE_PROMPT_CACHING_1H_BEDROCK` 直接真；否则要求用户合格（`USER_TYPE==='ant'` 或「订阅且不在 overage」），且 `querySource` 命中 `tengu_prompt_cache_1h_config` 的 `allowlist`（支持尾部 `*` 前缀匹配）。两个值都被 latch 进 bootstrap state，注释理由：「防止会话中途 overage 翻转改变 TTL，那会打碎服务端缓存（每次约 20K tokens）」。

`promptCacheBreakDetection.ts` 在监测什么：`recordPromptState`（发请求前）把「会影响服务端 cache key 的东西」做哈希存档——`systemHash`（**剥掉** cache_control 后）、`cacheControlHash`（**保留** cache_control，用于抓 scope/ttl 翻转）、`toolsHash` 与 `perToolHashes`、`systemCharCount`、`model`、`fastMode`、`globalCacheStrategy`、`betas`、`autoModeActive`、`isUsingOverage`、`cachedMCEnabled`、`effortValue`、`extraBodyHash`；`checkResponseForCacheBreak`（437）在响应后比较 `cache_read_input_tokens`，判据是「跌超 5% **且** 绝对跌幅 ≥ 2000」才认为是 break，然后把 `pendingChanges` 里登记的差异翻译成原因（model changed / system prompt changed / tools changed / betas changed / effort changed / extra body changed …），若所有客户端标志都为假则按时间间隔归因为 `possible 5min TTL expiry` / `possible 1h TTL expiry` / `likely server-side`。工具名在上报前会被 `sanitizeToolName`（[`src/services/api/promptCacheBreakDetection.ts:183`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L183)）把 `mcp__*` 收敛成 `mcp`，注释理由是「MCP 工具是用户配置的，可能泄露路径」。

**为什么这么设计**
`addCacheBreakpoints` 的注释是本流程信息量最大的一段：消息级标记**必须恰好一个**，因为「Mycro 的轮间淘汰会释放任何不在 `cache_store_int_token_boundaries` 里的 cached prefix 位置的 local-attention KV 页；有两个标记时倒数第二个位置被保护，它的 local 会多活一轮，但其实没有任何东西会从那里续上；只有一个标记时它们立刻被释放」。`skipCacheWrite` 时把标记挪到倒数第二条，是因为那是「最后一个共享前缀点」，写入在 mycro 上是 no-op 合并，且 fork 不会把自己的尾巴留在 KVCC 里。`buildSystemPromptBlocks` 上方则只有一句硬约束：「不要再为缓存加块，否则会 400」。

**常见误解**
以为 cache_control 是「给整段前缀打一个标记就完事」。本树的打点是**分层的**：system 每个带 scope 的块各一个、消息侧恰好一个、tool_result 上是 `cache_reference` 而非 `cache_control`，而工具数组这一层在 `claude.ts` 的主路径上**不打** `cache_control`（只有分类器传）。把「每请求 4 个 cache_control 上限」套到这里会得出错误结论。

### 3.6 `paramsFromContext`：请求体的唯一成形点（问题 1）

**做什么**
`paramsFromContext(retryContext)`（1538）是一个**纯函数式**的组装器，每次重试都会被再次调用（而不是复用第一次的产物），从而让 `maxTokensOverride`、`fastMode`、模型等随重试上下文变化。它按顺序做：复制 betas → 按需追加 `CONTEXT_1M_BETA_HEADER` → Bedrock 时把 `getBedrockExtraBodyParamsBetas` + tool search header 变成 `anthropic_beta` 塞进 extraBody → `getExtraBodyParams(bedrockBetas)` → 取 `output_config` → `configureEffortParams` → `configureTaskBudgetParams` → 合并 `outputFormat`（并补 `STRUCTURED_OUTPUTS_BETA_HEADER`）→ 决定 `max_tokens`（`retryContext.maxTokensOverride || options.maxOutputTokensOverride || getMaxOutputTokensForModel`）→ 决定 `thinking`（adaptive 或 `{type:'enabled', budget_tokens}`，且 budget 被 `Math.min(maxOutputTokens-1, ...)` 夹住）→ `getAPIContextManagement` → 重新判一次 `enablePromptCaching` → fast mode 的 `speed` → 各 latched header → `temperature`（仅在 thinking 关闭时发）→ 最后拼出返回对象。

**关键锚点**
- [`paramsFromContext @ src/services/api/claude.ts:1538`](../../../claude-code-main/src/services/api/claude.ts#L1538)
- [`getExtraBodyParams @ src/services/api/claude.ts:1557`](../../../claude-code-main/src/services/api/claude.ts#L1557)（定义 [`src/services/api/claude.ts:272`](../../../claude-code-main/src/services/api/claude.ts#L272)）
- [`configureEffortParams @ src/services/api/claude.ts:440`](../../../claude-code-main/src/services/api/claude.ts#L440)
- [`configureTaskBudgetParams @ src/services/api/claude.ts:479`](../../../claude-code-main/src/services/api/claude.ts#L479)（调用点 1571）
- [`getMaxOutputTokensForModel @ src/services/api/claude.ts:3399`](../../../claude-code-main/src/services/api/claude.ts#L3399)
- [`const temperature = !hasThinking @ src/services/api/claude.ts:1693`](../../../claude-code-main/src/services/api/claude.ts#L1693)
- [`model: normalizeModelStringForAPI(options.model) @ src/services/api/claude.ts:1700`](../../../claude-code-main/src/services/api/claude.ts#L1700)
- [`messages: addCacheBreakpoints(...) @ src/services/api/claude.ts:1701`](../../../claude-code-main/src/services/api/claude.ts#L1701)
- [`tool_choice: options.toolChoice @ src/services/api/claude.ts:1712`](../../../claude-code-main/src/services/api/claude.ts#L1712)
- [`max_tokens: maxOutputTokens @ src/services/api/claude.ts:1715`](../../../claude-code-main/src/services/api/claude.ts#L1715)
- [`getAPIMetadata @ src/services/api/claude.ts:503`](../../../claude-code-main/src/services/api/claude.ts#L503)（[`metadata: getAPIMetadata() @ src/services/api/claude.ts:1714`](../../../claude-code-main/src/services/api/claude.ts#L1714)）

返回对象字段（实测于 1699–1730 行区间）：`model`、`messages`、`system`、`tools`、`tool_choice`、可选 `betas`、`metadata`、`max_tokens`、`thinking`、可选 `temperature`、可选 `context_management`、展开的 `extraBodyParams`、可选 `output_config`、可选 `speed`。

`getExtraBodyParams`（272）的语义：先解析 `CLAUDE_CODE_EXTRA_BODY`（必须是 JSON 对象，注释特意说明 `safeParseJSON` 有 LRU 缓存、必须浅拷贝否则污染缓存），再在 `feature('ANTI_DISTILLATION_CC')` 分支里（**受 flag 控制**，且要求 entrypoint 为 `cli` + 一方 beta 允许 + `tengu_anti_distill_fake_tool_injection` 为真）加 `anti_distillation: ['fake_tools']`，最后把 `betaHeaders` 去重并入 `anthropic_beta`。

`getAPIMetadata`（503）只产出 `{user_id: jsonStringify({...extra, device_id, account_uuid, session_id})}`，`extra` 来自 `CLAUDE_CODE_EXTRA_METADATA`。

**为什么这么设计**
`configureTaskBudgetParams` 上方注释说明这是「API 侧的任务预算（`output_config.task_budget`），区别于 tokenBudget.ts 的 +500k 自动续跑特性——这个发给 API 让模型自己控速」，且被 `shouldIncludeFirstPartyOnlyBetas()` 门控。thinking 那一段有最重的一句警告：「不要在未通知 model launch DRI 与研究的情况下改动下面的 adaptive-vs-budget 选择」。

**常见误解**
以为重试会复用第一次构造的 `params`。实际上 `withRetry` 每次调 `operation(client, attempt, context)`，`operation` 内部**重新**调 `paramsFromContext(context)`（[`src/services/api/claude.ts:1797`](../../../claude-code-main/src/services/api/claude.ts#L1797)），所以 `maxTokensOverride`（上下文溢出调参）与 `fastMode`（降速）能生效。这也是为什么 `consumedCacheEdits` 要在 `paramsFromContext` 定义**之前**只消费一次——注释明说：「`paramsFromContext` 会被多次调用（日志、重试），在里面消费会让第一次调用把后续调用的编辑偷走」。

### 3.7 客户端创建与第一层重试（问题 3、8）

**做什么**
`withRetry(getClient, operation, options)`（1778）包住整个「建 client + 发请求」。`getClient` 是 `getAnthropicClient({ maxRetries: 0, ... })`——注释写「禁用 SDK 自动重试，改用手动实现」。`operation` 里依次：记 `attemptNumber`、`start`、`attemptStartTimes` → `paramsFromContext` → `captureAPIRequest`（给 /issue 抓请求）→ `queryCheckpoint('query_api_request_sent')` → 生成 `clientRequestId`（**仅一方且是一方 base URL**，3P 不发，注释引 inc-4029）→ `create({...params, stream:true}, {signal, headers}).withResponse()` → `queryCheckpoint('query_response_headers_received')` → 存 `streamRequestId` / `streamResponse` → 返回 `result.data`。

**关键锚点**
- [`withRetry @ src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170)
- [`for (let attempt = 1; attempt <= maxRetries + 1; attempt++) @ src/services/api/withRetry.ts:189`](../../../claude-code-main/src/services/api/withRetry.ts#L189)
- [`DEFAULT_MAX_RETRIES @ src/services/api/withRetry.ts:52`](../../../claude-code-main/src/services/api/withRetry.ts#L52)（10）
- [`MAX_529_RETRIES @ src/services/api/withRetry.ts:54`](../../../claude-code-main/src/services/api/withRetry.ts#L54)（3）
- [`BASE_DELAY_MS @ src/services/api/withRetry.ts:55`](../../../claude-code-main/src/services/api/withRetry.ts#L55)（500）
- [`PERSISTENT_MAX_BACKOFF_MS @ src/services/api/withRetry.ts:96`](../../../claude-code-main/src/services/api/withRetry.ts#L96)（5 分钟）
- [`shouldRetry @ src/services/api/withRetry.ts:696`](../../../claude-code-main/src/services/api/withRetry.ts#L696)
- [`getRetryDelay @ src/services/api/withRetry.ts:530`](../../../claude-code-main/src/services/api/withRetry.ts#L530)
- [`getDefaultMaxRetries @ src/services/api/withRetry.ts:789`](../../../claude-code-main/src/services/api/withRetry.ts#L789)
- [`logEvent('tengu_api_retry', ...) @ src/services/api/withRetry.ts:468`](../../../claude-code-main/src/services/api/withRetry.ts#L468)
- [`logEvent('tengu_api_529_background_dropped', ...) @ src/services/api/withRetry.ts:319`](../../../claude-code-main/src/services/api/withRetry.ts#L319)
- [`logEvent('tengu_api_opus_fallback_triggered', ...) @ src/services/api/withRetry.ts:338`](../../../claude-code-main/src/services/api/withRetry.ts#L338)
- [`throw new FallbackTriggeredError(...) @ src/services/api/withRetry.ts:347`](../../../claude-code-main/src/services/api/withRetry.ts#L347)
- [`logEvent('tengu_max_tokens_context_overflow_adjustment', ...) @ src/services/api/withRetry.ts:418`](../../../claude-code-main/src/services/api/withRetry.ts#L418)
- [`CannotRetryError @ src/services/api/withRetry.ts:144`](../../../claude-code-main/src/services/api/withRetry.ts#L144)
- [`getAnthropicClient @ src/services/api/client.ts:88`](../../../claude-code-main/src/services/api/client.ts#L88)
- [`withRetry @ src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170)（`maxRetries: 0` 在调用点 [`src/services/api/claude.ts:1781`](../../../claude-code-main/src/services/api/claude.ts#L1781)）
- [`queryCheckpoint @ src/utils/queryProfiler.ts:69`](../../../claude-code-main/src/utils/queryProfiler.ts#L69)（`query_api_request_sent` 在 [`src/services/api/claude.ts:1805`](../../../claude-code-main/src/services/api/claude.ts#L1805)）
- [`CLIENT_REQUEST_ID_HEADER @ src/services/api/client.ts:356`](../../../claude-code-main/src/services/api/client.ts#L356)
- [`buildFetch @ src/services/api/client.ts:358`](../../../claude-code-main/src/services/api/client.ts#L358)

`withRetry` 的策略（全部实测自代码）：
- **次数**：`attempt` 从 1 到 `maxRetries + 1`；`maxRetries` 取 `options.maxRetries ?? getDefaultMaxRetries()`，默认 10（可由 `CLAUDE_CODE_MAX_RETRIES` 覆盖）。
- **退避**：`getRetryDelay(attempt, retryAfter, maxDelayMs=32000)`（530）——若有 `retry-after` 头则直接用它（**不受 maxDelay 限制**，代码注释说「这是服务端指令，遵守它是对的」）；否则 `min(500 * 2^(attempt-1), maxDelay)` 再加 `0~25%` 的随机抖动。
- **重试哪些**（`shouldRetry`，696）：mock 错误不重试；持久模式（`CLAUDE_CODE_UNATTENDED_RETRY`，受 `feature('UNATTENDED_RETRY')` 控制）下 429/529 一律重试；CCR 模式（`CLAUDE_CODE_REMOTE`）下 401/403 视为瞬时；消息里含 `"type":"overloaded_error"` 的视为可重试；可解析的 `max_tokens` 上下文溢出 400；`x-should-retry` 头为 `true`（但对订阅用户要求是 enterprise）；`x-should-retry` 为 `false` 时**一律不重试**，唯一例外是 ant 且状态码 ≥500；`APIConnectionError`；408；409；429（订阅用户除外、enterprise 例外）；401（清 api key 缓存后重试）；403「OAuth token 已撤销」；状态码 ≥500。
- **不重试但换模型**：连续 529 达 `MAX_529_RETRIES` 且配了 `fallbackModel` → `FallbackTriggeredError`。门控条件是「`FALLBACK_FOR_ALL_PRIMARY_MODELS` 环境变量，或（非订阅用户且是非自定义 Opus 模型）」。
- **上下文溢出调参**：`parseMaxTokensContextOverflowError`（550）解析 `input length and max_tokens exceed context limit: A + B > C`，算出可用上下文；若 `< FLOOR_OUTPUT_TOKENS`(3000) 就放弃，否则写入 `retryContext.maxTokensOverride` 并 `continue`。
- **鉴权刷新重建 client**：仅当首次、401、OAuth 撤销、Bedrock 鉴权错、Vertex 鉴权错、`ECONNRESET`/`EPIPE`（且 `tengu_disable_keepalive_on_econnreset` 为真时先 `disableKeepAlive()`）时才重新 `getClient()`；401/撤销还会先 `handleOAuth401Error`。
- **心跳**：持久模式下把长睡切成 `HEARTBEAT_INTERVAL_MS`(30s) 的块，每块 `yield createSystemAPIErrorMessage(...)`，注释理由是「让宿主看到周期性 stdout 活动，不把会话判成 idle」。

**与主循环 `while (attemptWithFallback)`（[`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654)）是不是两层？是，职责不同。**

| 维度 | 内层 `withRetry`（[`src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170)） | 外层 `while (attemptWithFallback)`（[`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654)） |
| --- | --- | --- |
| 触发条件 | 单个错误是否可重试（状态码 / 头 / 连接） | 只由 `FallbackTriggeredError` 触发（[`src/query.ts:894`](../../../claude-code-main/src/query.ts#L894)） |
| 改动对象 | 同一模型、同一条 `messages`，只可能改 `max_tokens` / `fastMode` | **换模型**（`currentModel = fallbackModel`，896）并**重发整轮** |
| 次数上限 | 11 次尝试（10 次重试） | 逻辑上只可能成功一次换模型（`attemptWithFallback` 在循环头被置回 false） |
| 副作用 | `yield` api_retry 系统消息给 UI | 清空 `assistantMessages`/`toolResults`/`toolUseBlocks`、`streamingToolExecutor.discard()` 重建、ant 下 `stripSignatureBlocks` |
| 记账口径 | `attempt` 进 `tengu_api_retry` 与 `tengu_api_success.attempt` | `tengu_model_fallback_triggered`（[`src/query.ts:932`](../../../claude-code-main/src/query.ts#L932)）单独记 |

**为什么这么设计**
`maxRetries: 0` 那一行的注释只有一句「Disabled auto-retry in favor of manual implementation」，说明手动重试是为了拿到 attempt 编号、退避策略、529 预算与 fallback 信号这些 SDK 重试给不了的东西。`FOREGROUND_529_RETRY_SOURCES` 的注释解释了为什么按 `querySource` 白名单而不是全量重试：「容量雪崩时每次重试是 3–10 倍的网关放大，而且用户根本看不到那些调用失败」——所以后台任务（摘要、标题、建议、分类器）遇 529 立即放弃，只有用户正在等的源才重试。`FallbackTriggeredError` 被设计成**必须冒泡到 query.ts**（claude.ts 里两处 catch 都显式重抛并注释「吞掉它会让 fallback 变成 no-op，用户只会看到一条『Model fallback triggered: X -> Y』的错误消息」）。

**常见误解**
以为「重试次数用完了就一定是硬失败」。两条例外：持久模式下 `attempt` 被夹在 `maxRetries` 上使 for 循环永不终止（429/529 无限重试，退避封顶 5 分钟、单次等待封顶 6 小时 reset cap）；以及 529 达阈值时抛的是 `FallbackTriggeredError` 而非 `CannotRetryError`——后者会被上层当错误展示，前者会被上层当「换模型」信号。

### 3.8 流式消费与增量拼装（问题 5）

**做什么**
先从 `withRetry` 拿到的生成器里 `do { e = await generator.next() ... } while (!e.done)` 抽取，把「不是流」的值（`SystemAPIErrorMessage`）立刻 `yield` 给调用方，最终 `e.value` 才是 `Stream<BetaRawMessageStreamEvent>`（1857）。随后重置状态、建看门狗、`startSessionActivity('api_call')`，进入 `for await (const part of stream)`，按 `part.type` 分派：`message_start` 拿 `partialMessage` 与 `ttftMs`/初版 usage；`content_block_start` 按块类型初始化可变累加器（tool_use 的 `input` 置 `''`、text 的 `text` 置 `''`、thinking 的 `thinking`/`signature` 置 `''`）；`content_block_delta` 按 delta 类型**字符串拼接**（`input_json_delta` → `contentBlock.input += delta.partial_json`、`text_delta` → `+= delta.text`、`thinking_delta` → `+= delta.thinking`、`signature_delta` → 直接赋值）；`content_block_stop` 用 `partialMessage` + 该块组一条 `AssistantMessage` 并 `push` + `yield`；`message_delta` 更新 usage 与 `stop_reason` 并回写到最后一条已 yield 的消息；`message_stop` 空分支。每个 part 处理完还会额外 `yield {type:'stream_event', event: part, ttftMs?}`。

**关键锚点**
- [`stream = e.value as Stream<BetaRawMessageStreamEvent> @ src/services/api/claude.ts:1857`](../../../claude-code-main/src/services/api/claude.ts#L1857)
- [`STREAM_IDLE_TIMEOUT_MS @ src/services/api/claude.ts:1877`](../../../claude-code-main/src/services/api/claude.ts#L1877)（默认 90_000，可由 `CLAUDE_STREAM_IDLE_TIMEOUT_MS` 覆盖；`CLAUDE_ENABLE_STREAM_WATCHDOG` 控制是否启用）
- [`startSessionActivity('api_call') @ src/services/api/claude.ts:1931`](../../../claude-code-main/src/services/api/claude.ts#L1931)
- [`STALL_THRESHOLD_MS @ src/services/api/claude.ts:1936`](../../../claude-code-main/src/services/api/claude.ts#L1936)（30_000）
- [`for await (const part of stream) @ src/services/api/claude.ts:1940`](../../../claude-code-main/src/services/api/claude.ts#L1940)
- [`logEvent('tengu_streaming_stall', ...) @ src/services/api/claude.ts:1954`](../../../claude-code-main/src/services/api/claude.ts#L1954)
- [`case 'message_start' @ src/services/api/claude.ts:1980`](../../../claude-code-main/src/services/api/claude.ts#L1980)
- [`ttftMs = Date.now() - start @ src/services/api/claude.ts:1982`](../../../claude-code-main/src/services/api/claude.ts#L1982)
- [`usage = updateUsage(usage, part.message?.usage) @ src/services/api/claude.ts:1983`](../../../claude-code-main/src/services/api/claude.ts#L1983)
- [`case 'content_block_start' @ src/services/api/claude.ts:1995`](../../../claude-code-main/src/services/api/claude.ts#L1995)
- [`case 'content_block_delta' @ src/services/api/claude.ts:2053`](../../../claude-code-main/src/services/api/claude.ts#L2053)
- [`logEvent('tengu_streaming_error', ...) @ src/services/api/claude.ts:2057`](../../../claude-code-main/src/services/api/claude.ts#L2057)（同一事件在流解析里出现 9 处）
- [`case 'content_block_stop' @ src/services/api/claude.ts:2171`](../../../claude-code-main/src/services/api/claude.ts#L2171)
- [`newMessages.push(m) @ src/services/api/claude.ts:2209`](../../../claude-code-main/src/services/api/claude.ts#L2209) / [`yield m @ src/services/api/claude.ts:2210`](../../../claude-code-main/src/services/api/claude.ts#L2210)
- [`case 'message_delta' @ src/services/api/claude.ts:2213`](../../../claude-code-main/src/services/api/claude.ts#L2213)
- [`stopReason = part.delta.stop_reason @ src/services/api/claude.ts:2242`](../../../claude-code-main/src/services/api/claude.ts#L2242)
- [`lastMsg.message.usage = usage @ src/services/api/claude.ts:2246`](../../../claude-code-main/src/services/api/claude.ts#L2246)
- [`case 'message_stop' @ src/services/api/claude.ts:2295`](../../../claude-code-main/src/services/api/claude.ts#L2295)
- [`type: 'stream_event' @ src/services/api/claude.ts:2300`](../../../claude-code-main/src/services/api/claude.ts#L2300)
- [`updateUsage @ src/services/api/claude.ts:2924`](../../../claude-code-main/src/services/api/claude.ts#L2924)
- [`EMPTY_USAGE @ src/services/api/emptyUsage.ts:8`](../../../claude-code-main/src/services/api/emptyUsage.ts#L8)

增量拼装的关键细节：
1. **不用 SDK 的 `BetaMessageStream`**。注释：「用原始 stream 以避免 O(n²) 的 partial JSON 解析——`BetaMessageStream` 对每个 `input_json_delta` 都调 `partialParse()`，而我们自己处理工具入参累加，不需要它」。
2. **块内容由客户端做不可变副本**。`content_block_start` 的 default 分支注释：「SDK 会在工作时 mutate text 块的内容，我们希望块不可变，以便自己累加状态」。
3. **text 块在 start 时收到的文本被丢弃**（置 `''`），注释：「SDK 有时在 `content_block_start` 里就带 text，然后又在 `content_block_delta` 里重复同一段；没法检测重复，所以这里忽略」。
4. **写回 usage 必须用属性赋值而非对象替换**。2246 上方注释：「transcript 写队列持有 `message.message` 的引用并惰性序列化（100ms flush），对象替换会切断这个引用」。
5. **`stream_event` 与 `AssistantMessage` 并行 yield**：消费方既能看到增量（UI 逐字），也能拿到完整消息（用于 transcript 与工具执行）。

**为什么这么设计**
`queryModel` 自己维护 `contentBlocks` 数组而不让 SDK 持有状态，注释给的理由是「SDK 会在工作时 mutate text 块的内容，我们希望块不可变，以便自己累加状态」；不用 `BetaMessageStream` 是为了避开它对每个 `input_json_delta` 调 `partialParse()` 造成的 O(n²) 解析；而 `message_delta` 的 usage 必须用属性赋值写回，是因为 transcript 写队列持有 `message.message` 的引用并惰性序列化（100ms flush），对象替换会切断引用。三处注释指向同一个设计约束：**流式期间的可变状态必须由本函数独占且可预测**，任何交给 SDK 或由新对象替换的做法都会在别处（性能、transcript 正确性）付出代价。

**常见误解**
以为「第一个 token 返回」对应某条专门的日志。实际上没有任何「first token」上报；TTFT 是 `ttftMs = Date.now() - start`（1982），只在 `message_start` 时算一次，然后随 `stream_event`（message_start 那条）与 `tengu_api_success.ttftMs` 一起流出。另一个高频误解是「`input_json_delta` 会边收边 JSON.parse」——本树里它只是字符串拼接（2053 区块），解析发生在 `normalizeContentFromAPI`（`content_block_stop` 处调用）。

### 3.9 断流、看门狗与非流式降级

**做什么**
三重防线：
1. **空闲看门狗**（`setTimeout`，默认 90s）：每收到一个 chunk 就 `resetStreamIdleTimer()`；超时则置 `streamIdleAborted`、记 `tengu_streaming_idle_timeout`、`releaseStreamResources()`（abort 流并 `response.body.cancel()`）。注释说明它补的是 SDK 的缺口：「SDK 的请求 timeout 只覆盖初始 `fetch()`，不覆盖流式 body，所以静默断连会永久挂住」。
2. **停顿检测**（被动，30s）：只在收到**下一个** chunk 时才发现间隔过长，记 `tengu_streaming_stall`（累计 `stallCount` / `totalStallTime`），流结束后再记 `tengu_streaming_stall_summary`。
3. **空流判定**：`!partialMessage || (newMessages.length === 0 && !stopReason)` 时记 `tengu_stream_no_events` 并抛错，注释列出两种代理故障：「代理返回 200 但 body 不是 SSE（完全没事件）」与「代理发了 `message_start` 但流在 `content_block_stop`/`message_delta` 之前就结束」；同时说明为什么要检查 `stopReason` 才不误判——结构化输出场景下第二轮可能合法地只有 `end_turn` 没有内容块。

异常路径（`catch (streamingError)`）：
- `streamIdleAborted` 时补记 `tengu_stream_loop_exited_after_watchdog`（`exit_path` 区分 `clean`/`error`，`exit_delay_ms` 衡量 abort 传播延迟），然后抛 `Stream idle timeout - no chunks received`。
- `APIUserAbortError` 且 `signal.aborted` → 真用户中断，直接重抛（advisor 进行中还会记 `tengu_advisor_tool_interrupted`）；`signal` 未 abort → 说明是 SDK 内部 timeout，翻译成 `APIConnectionTimeoutError`。
- 其余错误 → 记 `tengu_streaming_fallback_to_non_streaming`（含 `fallback_cause: 'watchdog' | 'other'`），然后 `yield* executeNonStreamingRequest(...)` 用**非流式**再打一次；流式那次若是 529，会以 `initialConsecutive529Errors: 1` 预置计数，使「流式 529 + 非流式 529」共享同一份 3 次预算。
- 降级可被关掉：`CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK` 或 GrowthBook `tengu_disable_streaming_to_non_streaming_fallback`，此时 `fallback_disabled: true` 并直接抛。注释给了硬理由：「流中途降级会导致工具被执行两次——部分流已经启动了工具，非流式重试又产生同一个 tool_use 并再跑一遍（inc-4258）」。
- 流创建阶段的 **404** 单独处理：`CannotRetryError` + `originalError.status === 404` 且尚未降级过 → 也走非流式（`fallback_cause: '404_stream_creation'`），注释说明「v2.1.8 之前 404 是在迭代时抛，现在原始 stream 在创建时就抛」。

**关键锚点**
- [`releaseStreamResources @ src/services/api/claude.ts:1519`](../../../claude-code-main/src/services/api/claude.ts#L1519)
- [`logEvent('tengu_streaming_idle_timeout', ...) @ src/services/api/claude.ts:1919`](../../../claude-code-main/src/services/api/claude.ts#L1919)
- [`logEvent('tengu_streaming_stall_summary', ...) @ src/services/api/claude.ts:2372`](../../../claude-code-main/src/services/api/claude.ts#L2372)
- [`logEvent('tengu_stream_no_events', ...) @ src/services/api/claude.ts:2357`](../../../claude-code-main/src/services/api/claude.ts#L2357)
- [`logEvent('tengu_stream_loop_exited_after_watchdog', ...) @ src/services/api/claude.ts:2322`](../../../claude-code-main/src/services/api/claude.ts#L2322)
- [`logEvent('tengu_stream_loop_exited_after_watchdog', ...) @ src/services/api/claude.ts:2419`](../../../claude-code-main/src/services/api/claude.ts#L2419)（error 路径）
- [`logEvent('tengu_streaming_fallback_to_non_streaming', ...) @ src/services/api/claude.ts:2481`](../../../claude-code-main/src/services/api/claude.ts#L2481)（降级被禁用）
- [`logEvent('tengu_streaming_fallback_to_non_streaming', ...) @ src/services/api/claude.ts:2513`](../../../claude-code-main/src/services/api/claude.ts#L2513)（正常降级）
- [`logEvent('tengu_nonstreaming_fallback_started', ...) @ src/services/api/claude.ts:2542`](../../../claude-code-main/src/services/api/claude.ts#L2542)
- [`initialConsecutive529Errors @ src/services/api/claude.ts:2559`](../../../claude-code-main/src/services/api/claude.ts#L2559)
- [`yield* executeNonStreamingRequest(...) @ src/services/api/claude.ts:2551`](../../../claude-code-main/src/services/api/claude.ts#L2551)
- [`executeNonStreamingRequest @ src/services/api/claude.ts:818`](../../../claude-code-main/src/services/api/claude.ts#L818)
- [`getNonstreamingFallbackTimeoutMs @ src/services/api/claude.ts:807`](../../../claude-code-main/src/services/api/claude.ts#L807)（`API_TIMEOUT_MS` > 远端 120s > 默认 300s）
- [`MAX_NON_STREAMING_TOKENS @ src/services/api/claude.ts:3354`](../../../claude-code-main/src/services/api/claude.ts#L3354)（64_000）
- [`adjustParamsForNonStreaming @ src/services/api/claude.ts:3364`](../../../claude-code-main/src/services/api/claude.ts#L3364)
- [`logEvent('tengu_nonstreaming_fallback_error', ...) @ src/services/api/claude.ts:882`](../../../claude-code-main/src/services/api/claude.ts#L882)
- 404 分支 [`executeNonStreamingRequest @ src/services/api/claude.ts:2650`](../../../claude-code-main/src/services/api/claude.ts#L2650)
- [`logEvent('tengu_streaming_fallback_to_non_streaming', ...) @ src/services/api/claude.ts:2633`](../../../claude-code-main/src/services/api/claude.ts#L2633)（404 分支）
- [`logAPIError @ src/services/api/claude.ts:2720`](../../../claude-code-main/src/services/api/claude.ts#L2720)

**为什么这么设计**
`executeNonStreamingRequest` 把 `max_tokens` 夹到 64k（`adjustParamsForNonStreaming`），并同步把 `thinking.budget_tokens` 夹到 `cappedMaxTokens - 1`，注释给出的原因只有一个：满足 API 约束「`max_tokens` 必须大于 `thinking.budget_tokens`」。超时用独立函数 `getNonstreamingFallbackTimeoutMs` 而不是流式那套看门狗，注释说明「远端会话默认 120s，以躲开 CCR 容器的 idle-kill」。

**常见误解**
以为看门狗超时就算一次「失败并重试」。它先抛错进入 `catch`，然后**走非流式降级**（不是原地重开流）；而且降级前会把 `streamWatchdogFiredAt` 置空以防重复 emit 事件（2326-2328 附近的注释）。另一个误解是「非流式降级一定会记一笔 usage」——它确实会，但记账位置在 `finally`（2824）而非 `message_delta`，因为 fallback 消息是「push 后再 yield」，若在 yield 处记账，消费方提前 `.return()` 就会漏掉。

### 3.10 usage 与成本（问题 6）

**做什么**
token 计数**全部来自 API 返回值**，本地只做估算（用于上下文告警/压缩判断，不进入账单）。每条流式消息的 `message_start` 给一份 usage、`message_delta` 给一份增量，`updateUsage`（2924）把非空且 >0 的字段覆盖进累计对象（`output_tokens` 用 `??`，其余用「>0 才覆盖」以防被 0 冲掉）。每处理完一个 `message_delta`，用当前累计 `usage` 算一次 `calculateUSDCost(resolvedModel, usage)` 并 `addToTotalSessionCost(...)`。

**关键锚点**
- [`updateUsage @ src/services/api/claude.ts:2924`](../../../claude-code-main/src/services/api/claude.ts#L2924)
- [`EMPTY_USAGE @ src/services/api/emptyUsage.ts:8`](../../../claude-code-main/src/services/api/emptyUsage.ts#L8)
- [`calculateUSDCost @ src/services/api/claude.ts:2251`](../../../claude-code-main/src/services/api/claude.ts#L2251)（定义 [`src/utils/modelCost.ts:177`](../../../claude-code-main/src/utils/modelCost.ts#L177)）
- [`addToTotalSessionCost @ src/services/api/claude.ts:2252`](../../../claude-code-main/src/services/api/claude.ts#L2252)（定义 [`src/cost-tracker.ts:278`](../../../claude-code-main/src/cost-tracker.ts#L278)）
- [`tokensToUSDCost @ src/utils/modelCost.ts:131`](../../../claude-code-main/src/utils/modelCost.ts#L131)
- [`getModelCosts @ src/utils/modelCost.ts:144`](../../../claude-code-main/src/utils/modelCost.ts#L144)
- [`logEvent('tengu_unknown_model_cost', ...) @ src/utils/modelCost.ts:167`](../../../claude-code-main/src/utils/modelCost.ts#L167)
- [`addToTotalModelUsage @ src/cost-tracker.ts:250`](../../../claude-code-main/src/cost-tracker.ts#L250)
- [`logEvent('tengu_advisor_tool_token_usage', ...) @ src/cost-tracker.ts:306`](../../../claude-code-main/src/cost-tracker.ts#L306)
- [`getStoredSessionCosts @ src/cost-tracker.ts:87`](../../../claude-code-main/src/cost-tracker.ts#L87)
- [`formatTotalCost @ src/cost-tracker.ts:228`](../../../claude-code-main/src/cost-tracker.ts#L228)
- 非流式兜底记账 [`calculateUSDCost @ src/services/api/claude.ts:2824`](../../../claude-code-main/src/services/api/claude.ts#L2824) / [`addToTotalSessionCost @ src/services/api/claude.ts:2825`](../../../claude-code-main/src/services/api/claude.ts#L2825)
- [`tokenCountFromLastAPIResponse @ src/utils/tokens.ts:55`](../../../claude-code-main/src/utils/tokens.ts#L55)
- [`tokenCountWithEstimation @ src/utils/tokens.ts:226`](../../../claude-code-main/src/utils/tokens.ts#L226)
- [`roughTokenCountEstimation @ src/services/tokenEstimation.ts:203`](../../../claude-code-main/src/services/tokenEstimation.ts#L203)
- [`bytesPerTokenForFileType @ src/services/tokenEstimation.ts:215`](../../../claude-code-main/src/services/tokenEstimation.ts#L215)
- [`roughTokenCountEstimationForMessages @ src/services/tokenEstimation.ts:327`](../../../claude-code-main/src/services/tokenEstimation.ts#L327)
- [`countMessagesTokensWithAPI @ src/services/tokenEstimation.ts:140`](../../../claude-code-main/src/services/tokenEstimation.ts#L140)
- [`countTokensViaHaikuFallback @ src/services/tokenEstimation.ts:251`](../../../claude-code-main/src/services/tokenEstimation.ts#L251)
- [`fetchUtilization @ src/services/api/usage.ts:33`](../../../claude-code-main/src/services/api/usage.ts#L33)
- [`checkQuotaStatus @ src/services/claudeAiLimits.ts:220`](../../../claude-code-main/src/services/claudeAiLimits.ts#L220)

`calculateUSDCost` 的公式（`tokensToUSDCost`，131）：
`input/1e6*inputTokens + output/1e6*outputTokens + cache_read/1e6*promptCacheReadTokens + cache_creation/1e6*promptCacheWriteTokens + server_tool_use.web_search_requests * webSearchRequests`。
单价表在 `MODEL_COSTS`（[`src/utils/modelCost.ts:104`](../../../claude-code-main/src/utils/modelCost.ts#L104)），按 `getCanonicalName(model)` 查；Opus 4.6 特殊：`usage.speed === 'fast'` 时走另一档 `getOpus46CostTier`（[`src/utils/modelCost.ts:94`](../../../claude-code-main/src/utils/modelCost.ts#L94)）；查不到就 `logEvent('tengu_unknown_model_cost')` 并回退到默认主循环模型的价目。**注意**：`calculateUSDCost` 用的是**累计 usage**，而 `addToTotalSessionCost` 累加的是「本次调用的费用」——因为 `costUSDForPart` 每次都用当前累计值重算，所以同一段流里多次 `message_delta` 会把中间态累计值重复计入会话总额；这是代码现有行为（`costUSD` 变量本身也只在开始时清零一次）。

`cost-tracker.ts` 的记录粒度：一次 `addToTotalSessionCost` 更新三层——(1) `modelUsage` 按模型维度累加（`addToTotalModelUsage`，250：input/output/cache 读/cache 写/web_search/costUSD/contextWindow/maxOutputTokens）；(2) 会话全局状态（`addToTotalCostState`）；(3) 可选的 OTel counter（`getCostCounter()?.add(cost, attrs)` 与四个 `getTokenCounter()?.add(..., {type: input|output|cacheRead|cacheCreation})`）。若 usage 里带 advisor 用量，还会为每个 advisor 模型再递归记一次并单独上报。会话级还有持久化：`saveCurrentSessionCosts`（[`src/cost-tracker.ts:143`](../../../claude-code-main/src/cost-tracker.ts#L143)）写进 project config，`getStoredSessionCosts`（87）在恢复会话时读回。

`tokenEstimation.ts` 的算法：
- **粗估**：`Math.round(content.length / bytesPerToken)`，默认 4 字节/token；对 `json`/`jsonl`/`jsonc` 用 2（注释：「密集 JSON 有大量单字符 token（`{ } : , "`），真实比例接近 2」）——这是 `roughTokenCountEstimation`(203) 与 `bytesPerTokenForFileType`(215) 的分工。
- **API 精确计数**：`countMessagesTokensWithAPI`(140) 调 `anthropic.beta.messages.countTokens`，Bedrock 走 `countTokensWithBedrock`（SDK 不支持），Vertex 会过滤 beta 白名单；拿不到返回 `null`。
- **兜底计数**：`countTokensViaHaikuFallback`(251) 用小模型发一次 `max_tokens: 1`（含 thinking 时 2048）的真实请求，把返回的 `input_tokens + cache_creation + cache_read` 当总数；模型选择规则：Vertex global 区域 / Bedrock 或 Vertex 且含 thinking 块 → 用默认 Sonnet，否则用 `getSmallFastModel()`（注释：「Vertex global 没有 Haiku；Bedrock + thinking 因 Haiku 3.5 不支持 thinking」）。

**为什么这么设计**
`updateUsage` 里对 `input_tokens` 等字段用「>0 才覆盖」而不是 `??`，注释解释是为了「防止 `message_delta` 用 0 覆盖掉真实值」——因为 `message_delta` 的 usage 只带增量字段，很多字段是 0/null。`EMPTY_USAGE` 被单独抽到 `emptyUsage.ts`，注释说明是为了让 `bridge/replBridge.ts` 不必经由 `api/errors.ts → utils/messages.ts → BashTool.tsx` 这条巨型依赖链。

**常见误解**
以为 `costUSD` 是「本次请求的真实账单」。它有三个偏差源：(1) 只有 `message_delta` 才触发计算，若流在第一个 delta 前就失败则是 0；(2) 非流式兜底在 `finally` 另记一笔；(3) 单价表是**客户端静态表**（`MODEL_COSTS`），与真实计费无关，未知模型会回退到默认模型价。另外 `tokenCountFromLastAPIResponse`（[`src/utils/tokens.ts:55`](../../../claude-code-main/src/utils/tokens.ts#L55)）读的是「上一条 assistant 消息里的 usage」，不是本地估算，所以它在没有 API 响应时会退化。

### 3.11 错误分类、限流与配额（问题 4、9）

**做什么**
错误在三处被分类：
1. **上报分类**：`classifyAPIError`（[`src/services/api/errors.ts:965`](../../../claude-code-main/src/services/api/errors.ts#L965)）产出字符串标签，写进 `tengu_api_error.error_type` 与 OTel `api_error.error`。
2. **SDK 错误码**：`categorizeRetryableAPIError`（1163）产出 `SDKAssistantMessageError`（`rate_limit` / `authentication_failed` / `server_error` / `unknown`）。
3. **用户可见文案**：`getAssistantMessageFromError`（425）把异常翻译成一条 `AssistantMessage`（`isApiErrorMessage: true` + `apiError` + `error`），由 claude.ts 在失败处 `yield` 出去。

**关键锚点**
- [`classifyAPIError @ src/services/api/errors.ts:965`](../../../claude-code-main/src/services/api/errors.ts#L965)
- [`categorizeRetryableAPIError @ src/services/api/errors.ts:1163`](../../../claude-code-main/src/services/api/errors.ts#L1163)
- [`getAssistantMessageFromError @ src/services/api/errors.ts:425`](../../../claude-code-main/src/services/api/errors.ts#L425)
- [`getErrorMessageIfRefusal @ src/services/api/errors.ts:1184`](../../../claude-code-main/src/services/api/errors.ts#L1184)
- [`API_ERROR_MESSAGE_PREFIX @ src/services/api/errors.ts:54`](../../../claude-code-main/src/services/api/errors.ts#L54)
- [`CUSTOM_OFF_SWITCH_MESSAGE @ src/services/api/errors.ts:167`](../../../claude-code-main/src/services/api/errors.ts#L167)
- [`REPEATED_529_ERROR_MESSAGE @ src/services/api/errors.ts:166`](../../../claude-code-main/src/services/api/errors.ts#L166)
- [`sanitizeAPIError @ src/services/api/errorUtils.ts:122`](../../../claude-code-main/src/services/api/errorUtils.ts#L122)
- [`formatAPIError @ src/services/api/errorUtils.ts:200`](../../../claude-code-main/src/services/api/errorUtils.ts#L200)
- [`extractConnectionErrorDetails @ src/services/api/errorUtils.ts:42`](../../../claude-code-main/src/services/api/errorUtils.ts#L42)
- [`tengu_refusal_api_response @ src/services/api/errors.ts:1192`](../../../claude-code-main/src/services/api/errors.ts#L1192)
- [`logAPIError @ src/services/api/logging.ts:235`](../../../claude-code-main/src/services/api/logging.ts#L235)（[`errorType = classifyAPIError(error) @ src/services/api/logging.ts:282`](../../../claude-code-main/src/services/api/logging.ts#L282)）

`classifyAPIError` 的返回标签（实测枚举，按出现顺序）：`aborted`、`api_timeout`、`repeated_529`、`capacity_off_switch`、`rate_limit`、`server_overload`、`prompt_too_long`、`pdf_too_large`、`pdf_password_protected`、`image_too_large`、`tool_use_mismatch`、`unexpected_tool_result`、`duplicate_tool_use_id`、`invalid_model`、`credit_balance_low`、`invalid_api_key`、`token_revoked`、`oauth_org_not_allowed`、`auth_error`、`bedrock_model_access`、`server_error`、`client_error`、`ssl_cert_error`、`connection_error`、`unknown`。

**哪些触发 fallback model**：只有一条路径——连续 529（`is529Error` 真，即 `status === 529` 或消息含 `"type":"overloaded_error"`）累计到 `MAX_529_RETRIES = 3`，且配了 `fallbackModel`，且门控通过（`FALLBACK_FOR_ALL_PRIMARY_MODELS` 或「非订阅 + 非自定义 Opus」）→ `FallbackTriggeredError`。**其余错误类型都不触发换模型**（401/403/429/400/5xx 只在 `withRetry` 内重试或直接失败）。

**哪些触发 rate-limit-options**：`/rate-limit-options` 是**用户侧命令**，不是错误码。链路是：429 响应头 `anthropic-ratelimit-unified-*` → `extractQuotaStatusFromError`（[`src/services/claudeAiLimits.ts:487`](../../../claude-code-main/src/services/claudeAiLimits.ts#L487)）把 `status` 强制设为 `'rejected'` 并 `emitStatusChange`（184）→ `statusListeners` 通知 `useClaudeAiLimits`（[`src/services/claudeAiLimitsHook.ts:8`](../../../claude-code-main/src/services/claudeAiLimitsHook.ts#L8)）→ UI 渲染 `RateLimitMessage`（[`src/components/messages/RateLimitMessage.tsx:52`](../../../claude-code-main/src/components/messages/RateLimitMessage.tsx#L52)）→ 在满足条件时自动打开选项菜单（[`shouldAutoOpenRateLimitOptionsMenu @ src/components/messages/RateLimitMessage.tsx:88`](../../../claude-code-main/src/components/messages/RateLimitMessage.tsx#L88)），其 `onOpenRateLimitOptions` 由 REPL 注入为提交 `/rate-limit-options` 命令（[`src/screens/REPL.tsx:3616`](../../../claude-code-main/src/screens/REPL.tsx#L3616)），命令实现里再 `logEvent`（`src/commands/rate-limit-options/rate-limit-options.tsx` 内 import 了 `logEvent`）。成功响应也会更新配额：claude.ts 在流建立后调 `extractQuotaStatusFromHeaders(resp.headers)`（2400）。

限流的内部判定全在 `claudeAiLimits.ts`：
- `shouldProcessRateLimits(isSubscriber)`（[`src/services/rateLimitMocking.ts:32`](../../../claude-code-main/src/services/rateLimitMocking.ts#L32)）= 真订阅者 **或** `/mock-limits` 模拟开启（ant 专用）。
- `computeNewLimitsFromHeaders`（376）从响应头读 `unified-status`、`unified-reset`、`unified-fallback`、`unified-representative-claim`、`unified-overage-status`、`unified-overage-reset`、`unified-overage-disabled-reason`。
- 文案由 `getRateLimitMessage`（[`src/services/rateLimitMessages.ts:45`](../../../claude-code-main/src/services/rateLimitMessages.ts#L45)）生成，`severity` 为 `error`/`warning`；`RATE_LIMIT_ERROR_PREFIXES`（21）用于 UI 反向识别这类消息；警告阈值是 `utilization >= 0.7`。
- `getRateLimitErrorMessage`（110）只把 `error` 级转成字符串供 `errors.ts` 使用；若它返回 `null`，`getAssistantMessageFromError` 会**不显示错误**（内容置 `NO_RESPONSE_REQUESTED`），注释说明这是「回退机制会静默处理（例如符合条件的 Opus→Sonnet 回退）」。
- 没有任何配额头部的 429 被当作「非配额限流」，会优先暴露 `Extra usage is required for long context` 等原文，否则拼成 `Request rejected (429) · <detail>`。
- `policyLimits/` 是另一套：`isPolicyAllowed`（[`src/services/policyLimits/index.ts:510`](../../../claude-code-main/src/services/policyLimits/index.ts#L510)）读组织级策略缓存，**fail open**（拿不到就允许），与 429 无关。

**为什么这么设计**
`getAssistantMessageFromError` 里对 429 的三分支（新头部 / 无头部 / overage 关闭原因）说明了一个设计取舍：宁可按头部精确生成文案，也不用统一的「Rate limit reached」——注释明确写「没有配额头部的 429 不是配额限流，应暴露 API 实际说的话，而不是通用的 Rate limit reached」。

**常见误解**
以为 `rate_limit` 这个 `classifyAPIError` 标签等同于「用户被限流」。它同时覆盖 529（`server_overload` 之外还有 `categorizeRetryableAPIError` 把 529 也映射成 `rate_limit`），所以看 `error_type=rate_limit` 无法区分「配额用尽」与「服务端过载」。

### 3.12 遥测上报（问题 7）

**做什么**
两条独立管道：
1. **产品分析（`logEvent`）**：`src/services/analytics/index.ts` 是一个**零依赖**模块（注释：「本模块不依赖任何东西以避免循环引用；事件在 `attachAnalyticsSink()` 之前排队」）。`logEvent(eventName, metadata)`（133）在 sink 未挂载时把事件推进 `eventQueue`，挂载后直接转给 `sink.logEvent`。`attachAnalyticsSink`（95）用 `queueMicrotask` 排空队列以免拖慢启动。另有 `logEventAsync`（154）。
2. **OTel（`logOTelEvent`）**：[`src/utils/telemetry/events.ts:21`](../../../claude-code-main/src/utils/telemetry/events.ts#L21)，无 eventLogger 时只 warn 一次并丢弃；用户 prompt 内容由 `redactIfDisabled`（[`redactIfDisabled @ src/utils/telemetry/events.ts:17`](../../../claude-code-main/src/utils/telemetry/events.ts#L17)）按 `OTEL_LOG_USER_PROMPTS` 决定是否替换成 `<REDACTED>`。

**关键锚点**
- [`logEvent @ src/services/analytics/index.ts:133`](../../../claude-code-main/src/services/analytics/index.ts#L133)（本流程 exit_anchor）
- [`AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS @ src/services/analytics/index.ts:19`](../../../claude-code-main/src/services/analytics/index.ts#L19)
- [`AnalyticsMetadata_I_VERIFIED_THIS_IS_PII_TAGGED @ src/services/analytics/index.ts:33`](../../../claude-code-main/src/services/analytics/index.ts#L33)
- [`stripProtoFields @ src/services/analytics/index.ts:45`](../../../claude-code-main/src/services/analytics/index.ts#L45)
- [`LogEventMetadata @ src/services/analytics/index.ts:61`](../../../claude-code-main/src/services/analytics/index.ts#L61)
- [`attachAnalyticsSink @ src/services/analytics/index.ts:95`](../../../claude-code-main/src/services/analytics/index.ts#L95)
- [`logEventAsync @ src/services/analytics/index.ts:154`](../../../claude-code-main/src/services/analytics/index.ts#L154)
- [`logOTelEvent @ src/utils/telemetry/events.ts:21`](../../../claude-code-main/src/utils/telemetry/events.ts#L21)
- [`redactIfDisabled @ src/utils/telemetry/events.ts:17`](../../../claude-code-main/src/utils/telemetry/events.ts#L17)
- [`isAnalyticsDisabled @ src/services/analytics/config.ts:19`](../../../claude-code-main/src/services/analytics/config.ts#L19)
- [`DATADOG_ALLOWED_EVENTS @ src/services/analytics/datadog.ts:19`](../../../claude-code-main/src/services/analytics/datadog.ts#L19)
- [`getEventSamplingConfig @ src/services/analytics/firstPartyEventLogger.ts:43`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L43)
- [`shouldSampleEvent @ src/services/analytics/firstPartyEventLogger.ts:57`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L57)
- [`sanitizeToolNameForAnalytics @ src/services/analytics/metadata.ts:70`](../../../claude-code-main/src/services/analytics/metadata.ts#L70)
- [`isToolDetailsLoggingEnabled @ src/services/analytics/metadata.ts:86`](../../../claude-code-main/src/services/analytics/metadata.ts#L86)
- [`getEventMetadata @ src/services/analytics/metadata.ts:693`](../../../claude-code-main/src/services/analytics/metadata.ts#L693)
- [`startLLMRequestSpan @ src/utils/telemetry/sessionTracing.ts:274`](../../../claude-code-main/src/utils/telemetry/sessionTracing.ts#L274)
- [`endLLMRequestSpan @ src/utils/telemetry/sessionTracing.ts:353`](../../../claude-code-main/src/utils/telemetry/sessionTracing.ts#L353)
- [`bootstrapTelemetry @ src/utils/telemetry/instrumentation.ts:87`](../../../claude-code-main/src/utils/telemetry/instrumentation.ts#L87)
- [`logAPIQuery @ src/services/api/logging.ts:171`](../../../claude-code-main/src/services/api/logging.ts#L171) / [`tengu_api_query @ src/services/api/logging.ts:196`](../../../claude-code-main/src/services/api/logging.ts#L196)
- [`logAPIError @ src/services/api/logging.ts:235`](../../../claude-code-main/src/services/api/logging.ts#L235) / [`tengu_api_error @ src/services/api/logging.ts:304`](../../../claude-code-main/src/services/api/logging.ts#L304)
- [`logAPISuccessAndDuration @ src/services/api/logging.ts:581`](../../../claude-code-main/src/services/api/logging.ts#L581) / [`tengu_api_success @ src/services/api/logging.ts:463`](../../../claude-code-main/src/services/api/logging.ts#L463)
- [`logForDebugging @ src/utils/debug.ts:203`](../../../claude-code-main/src/utils/debug.ts#L203)（本地日志，不进遥测）
- [`logForDiagnosticsNoPII @ src/utils/diagLogs.ts:27`](../../../claude-code-main/src/utils/diagLogs.ts#L27)（诊断日志，明示 no-PII）

**调用密度（实测统计，命令依据见文末）**

| 统计项 | 数值 |
| --- | --- |
| 全树 `logEvent(` 出现次数（含 1 处定义与 sink 转发） | 1093 |
| 含 `logEvent(` 的文件数 | 262 |
| 字面量事件名的 `logEvent('...')` 调用 | 967 |
| 其中以 `tengu_` 开头的 | 966（唯一例外：[`analytics_sink_attached @ src/services/analytics/index.ts:108`](../../../claude-code-main/src/services/analytics/index.ts#L108)，仅 ant） |
| 不同事件名（字面量） | 665 |
| 全树 `tengu_*` 字符串 token（去重） | 903 |
| `logEventAsync('...')` 字面量调用 | 1 |
| `src/services/api/` 内 `logEvent(` | 54（claude.ts 28、withRetry.ts 6、logging.ts 5、promptCacheBreakDetection.ts 1、其余分散） |
| `AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS` 出现次数 | 1174 |
| `AnalyticsMetadata_I_VERIFIED_THIS_IS_PII_TAGGED` 出现次数 | 52 |
| `logOTelEvent(` 调用 / 不同事件名 | 11 / 9（`api_request`、`api_error`、`system_prompt`、`tool`、`tool_result`、`tool_decision`、`user_prompt`、`hook_execution_start`、`hook_execution_complete`） |

**命名规范**：是的，且只有一个例外。全部字面量事件名除 `analytics_sink_attached` 外都以 `tengu_` 为前缀（966/967），命名统一为 `tengu_<snake_case 领域>_<动作/对象>`，例如 `tengu_api_query`、`tengu_api_success`、`tengu_api_error`、`tengu_api_retry`、`tengu_streaming_stall`、`tengu_prompt_cache_break`、`tengu_model_fallback_triggered`、`tengu_claudeai_limits_status_changed`。前缀不是强制的——`logEvent` 的签名里 `eventName` 只是普通 `string`，没有任何校验或断言。

**哪些信息被明确禁止上报**
- `LogEventMetadata` 的类型是 `{ [key: string]: boolean | number | undefined }`（[`src/services/analytics/index.ts:61`](../../../claude-code-main/src/services/analytics/index.ts#L61)）——**值只允许 boolean / number / undefined，不允许 string**。`logEvent` 的形参上还有一行注释：「intentionally no strings unless `AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS`，以避免意外记录代码或文件路径」。
- `AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS` 是 `export type ... = never`（[`src/services/analytics/index.ts:19`](../../../claude-code-main/src/services/analytics/index.ts#L19)）。作用机制：`never` 不可赋值给 `string`，所以要把字符串塞进 `metadata` 必须写成 `someString as AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS`——这个 cast 是**编译期强制的人工确认点**，出现即代表「作者声明此值不含代码/路径」。全树 1174 处。
- `AnalyticsMetadata_I_VERIFIED_THIS_IS_PII_TAGGED`（33）是第二个标记，用于 `_PROTO_*` 键：这些键会被 `stripProtoFields`（45）在进 Datadog 之前剥掉，只有一方 exporter（`firstPartyEventLoggingExporter`）能看到并提升到 proto 顶层字段；注释说「BQ 那一列有特权访问控制，所以未脱敏值可接受——与通用访问后端不同」。
- 具体的收敛逻辑：工具名上报前经 `sanitizeToolNameForAnalytics`（[`src/services/analytics/metadata.ts:70`](../../../claude-code-main/src/services/analytics/metadata.ts#L70)）把 `mcp__*` 变成 `mcp_tool`（注释：「按 go/taxonomy，MCP 名属于 medium PII」）；是否记录 MCP server/tool 与 Skill 名由 `isToolDetailsLoggingEnabled`（[`src/services/analytics/metadata.ts:86`](../../../claude-code-main/src/services/analytics/metadata.ts#L86)，开关 `OTEL_LOG_TOOL_DETAILS`）决定，默认关。promptCacheBreakDetection 里另有本地 `sanitizeToolName`（183）做同样的 `mcp__* → mcp` 归并。
- 阻断开关：`isAnalyticsDisabled`（[`src/services/analytics/config.ts:19`](../../../claude-code-main/src/services/analytics/config.ts#L19)）在 `NODE_ENV==='test'`、Bedrock、Vertex、Foundry、或 `isTelemetryDisabled()` 时为真；Datadog 侧还有事件白名单 `DATADOG_ALLOWED_EVENTS`（[`src/services/analytics/datadog.ts:19`](../../../claude-code-main/src/services/analytics/datadog.ts#L19)），`tengu_api_error`/`tengu_api_success`/`tengu_model_fallback_triggered`/`tengu_query_error` 在名单内，绝大多数 `tengu_*` 不在。采样由 `shouldSampleEvent`（[`src/services/analytics/firstPartyEventLogger.ts:57`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L57)）按 GrowthBook `tengu_event_sampling_config`（[`getEventSamplingConfig @ src/services/analytics/firstPartyEventLogger.ts:43`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L43)）决定，未配置的事件 100% 记录，命中采样时把 `sample_rate` 附加到 metadata。

**本流程内实际会发出的核心事件**（按调用位置）：
`tengu_api_query`（196，请求前，fire-and-forget 在 `getToolPermissionContext().then()` 里）、`tengu_api_success`（463，在 `logAPISuccessAndDuration` 内）、`tengu_api_error`（304，在 `logAPIError` 内）、`tengu_api_retry`（[`src/services/api/withRetry.ts:468`](../../../claude-code-main/src/services/api/withRetry.ts#L468)）、`tengu_api_529_background_dropped`（319）、`tengu_api_opus_fallback_triggered`（338）、`tengu_max_tokens_context_overflow_adjustment`（418）、`tengu_api_before_normalize`/`tengu_api_after_normalize`（1261/1318）、`tengu_api_cache_breakpoints`（3072）、`tengu_streaming_stall`(1954)/`tengu_streaming_idle_timeout`(1919)/`tengu_stream_no_events`(2357)/`tengu_streaming_fallback_to_non_streaming`(2481/2513/2633)/`tengu_nonstreaming_fallback_started`(2542)/`tengu_nonstreaming_fallback_error`(882)、`tengu_streaming_error`（2057 等 9 处）、`tengu_max_tokens_reached`（2267）、`tengu_context_window_exceeded`（2280）、`tengu_refusal_api_response`（[`src/services/api/errors.ts:1192`](../../../claude-code-main/src/services/api/errors.ts#L1192)）、`tengu_prompt_cache_break`（[`src/services/api/promptCacheBreakDetection.ts:590`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L590)）、`tengu_advisor_tool_call`（2011）、`tengu_claudeai_limits_status_changed`（[`src/services/claudeAiLimits.ts:191`](../../../claude-code-main/src/services/claudeAiLimits.ts#L191)）、`tengu_unknown_model_cost`（[`src/utils/modelCost.ts:167`](../../../claude-code-main/src/utils/modelCost.ts#L167)）。

**为什么这么设计**
`logAPIQuery` 的调用点（1736–1745）有一段很具体的注释：先把标量算好，再在 `.then()` 里上报，理由是「避免闭包捕获 `paramsFromContext` 的整个作用域（`messagesForAPI`、`system`、`allTools`、`betas` —— 整个请求构建上下文），否则这些会被钉住直到 promise 解决」。也就是说遥测本身被当作「可能很慢的异步尾巴」，所有上报都要主动切断对请求体的引用。

**常见误解**
以为 `logEvent` 会立刻发网络请求。它在本模块里只做「入队或转交 sink」，`attachAnalyticsSink` 之前的事件全部堆在内存数组里；真正的批量发送、采样、脱敏、白名单过滤都在 sink / datadog / firstPartyEventLoggingExporter 里。另一个误解是「`tengu_` 前缀有 lint 强制」——`logEvent` 只接受任意字符串，规范是约定而非机制。

### 3.13 第三方 provider、代理与 mTLS（问题 8）

**做什么**
`getAnthropicClient`（[`src/services/api/client.ts:88`](../../../claude-code-main/src/services/api/client.ts#L88)）先拼统一头部（`x-app: cli`、`User-Agent`、`X-Claude-Code-Session-Id`、`ANTHROPIC_CUSTOM_HEADERS` 解析出的自定义头、容器/远端会话 id、`x-client-app`），按需加 `x-anthropic-additional-protection`，然后 `checkAndRefreshOAuthTokenIfNeeded()`；非订阅者再 `configureApiKeyHeaders`。随后构造 `ARGS`：`defaultHeaders`、`maxRetries`、`timeout = API_TIMEOUT_MS || 600_000`、`dangerouslyAllowBrowser: true`、`fetchOptions: getProxyFetchOptions({forAnthropicAPI: true})`、可选自定义 `fetch`。最后按环境变量四选一分支。

**关键锚点**
- [`getAnthropicClient @ src/services/api/client.ts:88`](../../../claude-code-main/src/services/api/client.ts#L88)
- [`ARGS @ src/services/api/client.ts:141`](../../../claude-code-main/src/services/api/client.ts#L141)
- [`timeout: parseInt(process.env.API_TIMEOUT_MS ...) @ src/services/api/client.ts:144`](../../../claude-code-main/src/services/api/client.ts#L144)
- [`getProxyFetchOptions @ src/services/api/client.ts:146`](../../../claude-code-main/src/services/api/client.ts#L146)（定义 [`src/utils/proxy.ts:288`](../../../claude-code-main/src/utils/proxy.ts#L288)）
- Bedrock 分支 [`if (isEnvTruthy(process.env.CLAUDE_CODE_USE_BEDROCK)) @ src/services/api/client.ts:153`](../../../claude-code-main/src/services/api/client.ts#L153)
- [`return new AnthropicBedrock(bedrockArgs) @ src/services/api/client.ts:189`](../../../claude-code-main/src/services/api/client.ts#L189)
- Foundry 分支 [`CLAUDE_CODE_USE_FOUNDRY @ src/services/api/client.ts:191`](../../../claude-code-main/src/services/api/client.ts#L191)
- [`return new AnthropicFoundry(foundryArgs) @ src/services/api/client.ts:219`](../../../claude-code-main/src/services/api/client.ts#L219)
- Vertex 分支 [`CLAUDE_CODE_USE_VERTEX @ src/services/api/client.ts:221`](../../../claude-code-main/src/services/api/client.ts#L221)
- [`return new AnthropicVertex(vertexArgs) @ src/services/api/client.ts:297`](../../../claude-code-main/src/services/api/client.ts#L297)
- [`buildFetch @ src/services/api/client.ts:358`](../../../claude-code-main/src/services/api/client.ts#L358)（注入 `x-client-request-id`，仅一方）
- [`getMTLSConfig @ src/utils/mtls.ts:23`](../../../claude-code-main/src/utils/mtls.ts#L23)
- `getTLSFetchOptions`（[`src/utils/mtls.ts:117`](../../../claude-code-main/src/utils/mtls.ts#L117)）
- `configureGlobalMTLS`（[`src/utils/mtls.ts:166`](../../../claude-code-main/src/utils/mtls.ts#L166)）
- [`isAnalyticsDisabled @ src/services/analytics/config.ts:19`](../../../claude-code-main/src/services/analytics/config.ts#L19)（3P 上分析整体关闭）
- [`getAPIProvider @ src/utils/model/providers.ts:6`](../../../claude-code-main/src/utils/model/providers.ts#L6)
- [`getAPIProviderForStatsig @ src/utils/model/providers.ts:16`](../../../claude-code-main/src/utils/model/providers.ts#L16)（遥测里只报 provider 标签，不报 endpoint）

差异点（全部实测自 client.ts）：
- **Bedrock**：`awsRegion` 可由 `ANTHROPIC_SMALL_FAST_MODEL_AWS_REGION`（仅对小快模型）或 `getAWSRegion()` 决定；`CLAUDE_CODE_SKIP_BEDROCK_AUTH` → `skipAuth: true`；有 `AWS_BEARER_TOKEN_BEDROCK` 时也 `skipAuth: true` 并加 `Authorization: Bearer ...`；否则 `refreshAndGetAwsCredentials()` 拿 accessKey/secretKey/sessionToken。另外 **Bedrock 的 beta header 走 `extraBodyParams.anthropic_beta` 而不是 betas 参数**（3.3），且 `application-inference-profile` 需要先解析后端模型名（3.2）。
- **Foundry**：默认由 SDK 读 `ANTHROPIC_FOUNDRY_API_KEY`；无 key 时若 `CLAUDE_CODE_SKIP_FOUNDRY_AUTH` 则注入一个恒返回空串的 mock token provider，否则用 `@azure/identity` 的 `DefaultAzureCredential` + `getBearerTokenProvider(... 'https://cognitiveservices.azure.com/.default')`。
- **Vertex**：非 skip 时先 `refreshGcpCredentialsIfNeeded()`；`GoogleAuth` 有「mock 掉以避免 12 秒 metadata server 超时」的注释，并给出 projectId 兜底顺序（注释列举 4 条来源）。
- **通用**：`timeout` 默认 600s；`fetchOptions` 里 proxy / unix socket / mTLS 三者互斥优先级由 `getProxyFetchOptions` 决定——Bun 下 `ANTHROPIC_UNIX_SOCKET` 直接把 fetch 变成 unix socket（仅当 `forAnthropicAPI` 为真，注释：「claude ssh 的 auth proxy 把上游硬编码为 Anthropic API，所以要限制作用域，免得 MCP/SSE 被误路由」）；有代理时 Bun 用 `{proxy, ...getTLSFetchOptions()}`、Node 用 `dispatcher: getProxyAgent(proxyUrl)`；都没有则只用 `getTLSFetchOptions()`（mTLS 的 cert/key/passphrase + 自定义 CA）。

**为什么这么设计**
四个分支都写在同一个函数里、且都 `await import()` SDK（`@anthropic-ai/bedrock-sdk`、`@anthropic-ai/foundry-sdk`、`@anthropic-ai/vertex-sdk`、`@azure/identity`、`google-auth-library` 全是动态 import），目的是**按需加载**——不选 Bedrock 的用户不必付 AWS SDK 的体积成本（`tokenEstimation.ts` 里也有一条注释明说 `@aws-sdk/client-bedrock-runtime` 是为了推迟约 279KB）。所有分支末尾都是 `as unknown as Anthropic` 并带一句注释「我们一直在返回类型上撒谎——它不支持 batching 或 models」，说明上层只依赖最小的 `beta.messages` 子集。

**常见误解**
以为「3P provider 只是换 base URL」。实际差异至少四处：鉴权方式（AWS 凭据链 / Azure AD / GCP 凭据）、beta header 的承载位置（Bedrock 走 body）、`x-client-request-id` 是否注入（仅一方）、以及遥测是否整体关闭（`isAnalyticsDisabled` 对三个 3P 都返回真）。此外 `apiPreconnect` 在 3P 与代理/mTLS 场景下**主动跳过**（见 3.14），这也是一处仅看 base URL 会漏掉的差异。

### 3.14 `apiPreconnect.ts` 预热的是什么（问题 10）

**做什么**
在 `entrypoints/init.ts` 里、`applyExtraCACertsFromConfig()` + `configureGlobalAgents()` **之后**调用 `preconnectAnthropicApi()`（[`src/utils/apiPreconnect.ts:31`](../../../claude-code-main/src/utils/apiPreconnect.ts#L31)）：对 `ANTHROPIC_BASE_URL || getOauthConfig().BASE_API_URL` 发一个 fire-and-forget 的 `HEAD` 请求，`AbortSignal.timeout(10_000)`，错误全部 `.catch(() => {})`。用一个模块级 `fired` 布尔保证只发一次。

**关键锚点**
- [`preconnectAnthropicApi @ src/utils/apiPreconnect.ts:31`](../../../claude-code-main/src/utils/apiPreconnect.ts#L31)
- 调用点 [`preconnectAnthropicApi() @ src/entrypoints/init.ts:159`](../../../claude-code-main/src/entrypoints/init.ts#L159)
- [`getOauthConfig @ src/constants/oauth.ts:186`](../../../claude-code-main/src/constants/oauth.ts#L186)（`BASE_API_URL `@ [src/constants/oauth.ts:85](../../../claude-code-main/src/constants/oauth.ts#L85)`，默认值 `https://api.anthropic.com`）
- [`getAPIProvider @ src/utils/model/providers.ts:6`](../../../claude-code-main/src/utils/model/providers.ts#L6)

**预热的是 TCP + TLS 握手，不是「模型」或「认证」。** 文件头注释写得很具体：「TCP+TLS 握手是 100–200ms，正常会阻塞在第一次 API 调用里；初始化时踢一个 fire-and-forget fetch，让握手与 action-handler 的工作并行（`-p` 模式在请求前约有 100ms 的 setup/commands/mcp；交互模式则是无界的『用户正在打字』窗口）」。以及为什么能复用：「Bun 的 fetch 全局共享 keep-alive 连接池，所以真正的 API 请求会复用这条已预热的连接」。

**为什么必须放在 init 的特定位置**：注释记录了一个已修的问题——早期在 `cli.tsx` 里调用，但那时 `settings.json` 还没加载，「`ANTHROPIC_BASE_URL`/proxy/mTLS 在 settings 里会不可见，preconnect 会预热错误的池，更糟的是可能在 `NODE_EXTRA_CA_CERTS` 应用前锁死 BoringSSL 的证书存储」。

**跳过条件**（三条注释）：(1) Bedrock/Vertex/Foundry——「不同 endpoint、不同鉴权」；(2) 配了 `HTTPS_PROXY`/`HTTP_PROXY`/`ANTHROPIC_UNIX_SOCKET`/`CLAUDE_CODE_CLIENT_CERT`/`CLAUDE_CODE_CLIENT_KEY`——「preconnect 会用错传输方式，因为 SDK 传的是自定义 dispatcher/agent，不共享全局池」；(3) 已发过一次（`fired`）。

**为什么用 HEAD**：注释说「HEAD 没有响应体，头一到连接就立刻可被 keep-alive 池复用」。

**为什么这么设计**
整段逻辑的存在意义就是「把不可见的启动期等待挪到用户还在打字的窗口里」，因此它必须是 fire-and-forget（不 await、不重试、错误全吞）、必须幂等（`fired` 布尔）、必须短命（10s 超时 abort，注释说「真实请求需要在时自己重新握手也没关系」）。而它对位置的敏感性（必须晚于 CA/全局 agent 配置）说明这个优化的前提是「目标 endpoint 与传输方式已经最终确定」——在配置未定之前预热，比不预热更糟。

**常见误解**
以为它是「预热 prompt cache」或「提前建立会话」。它只是一个 HTTP 连接级预热，不携带任何鉴权头、不触碰模型、不产生计费；而且在 3P 与代理/mTLS 下**完全不执行**——所以在这些环境里「启动变快了」不能归因于它。

### 3.15 额外的小模型调用：toolUseSummary 与 PromptSuggestion

**做什么**
这两条是「额外的小模型调用」的两种典型形态：
- **独立的一次小模型请求**：`toolUseSummaryGenerator` 用 `queryHaiku`（[`src/services/api/claude.ts:3241`](../../../claude-code-main/src/services/api/claude.ts#L3241)）发一次 `querySource: 'tool_use_summary_generation'` 的非流式调用，`enablePromptCaching: true`，把工具名 + 截断到 300 字符的输入输出塞进 prompt；失败只 `logError` 并返回 `null`（注释：「摘要不是关键路径」）。
- **复用主线程缓存的 fork**：`PromptSuggestion` 走 `runForkedAgent`（[`src/services/PromptSuggestion/promptSuggestion.ts:319`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L319)），用 `cacheSafeParams` + `skipCacheWrite: true`，并且**故意不覆盖任何会影响 cache key 的参数**。

**关键锚点**
- [`queryHaiku @ src/services/api/claude.ts:3241`](../../../claude-code-main/src/services/api/claude.ts#L3241)
- [`queryHaiku(...) @ src/services/toolUseSummary/toolUseSummaryGenerator.ts:69`](../../../claude-code-main/src/services/toolUseSummary/toolUseSummaryGenerator.ts#L69)
- [`runForkedAgent(...) @ src/services/PromptSuggestion/promptSuggestion.ts:319`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L319)
- [`skipCacheWrite: true @ src/services/PromptSuggestion/promptSuggestion.ts:329`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L329)
- [`sideQuery @ src/utils/sideQuery.ts:107`](../../../claude-code-main/src/utils/sideQuery.ts#L107)（另一条独立小模型通道，自带 [`logEvent('tengu_api_success') @ src/utils/sideQuery.ts:204`](../../../claude-code-main/src/utils/sideQuery.ts#L204)）
- [`logEvent('tengu_prompt_suggestion', ...) @ src/services/PromptSuggestion/promptSuggestion.ts:474`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L474)

**为什么这么设计**
`promptSuggestion.ts` 里有一段异常直白的成本注释：「fork 靠发送与主线程完全相同的 cache-key 参数来蹭 prompt 缓存。计费 cache key 不止 system/tools/model/messages/thinking——经验上在 fork 上设 `effortValue` 或 `maxOutputTokens`（哪怕通过 `output_config` 或 `getAppState`）都会打碎缓存。PR #18143 试过 `effort:'low'`，导致 cache 写入暴涨 45 倍（命中率 92.7% → 61%）。唯一安全的覆盖是 `abortController`（不进 API）、`skipTranscript`（纯客户端）、`skipCacheWrite`（控制 cache_control 标记，不改 cache key）、`canUseTool`（客户端权限）」。同一段还说明「不要用 `tools: []` 来禁用工具，那会让命中率变 0%」，而应在 `canUseTool` 回调里拒绝。

**常见误解**
以为「小模型调用便宜所以可以随便加参数」。本树的证据正好相反：fork 类调用的成本几乎全在缓存命中率上，任何 cache-key 抖动都会让「便宜的小调用」变成最贵的那一笔。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `queryModelWithStreaming` | [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) | 本流程入口：把调用包进 withStreamingVCR 后交给 queryModel |
| 2 | `queryModelWithoutStreaming` | [`src/services/api/claude.ts:709`](../../../claude-code-main/src/services/api/claude.ts#L709) | 同一条生成器的「吃掉流、只返回最后一条 assistant」消费者 |
| 3 | `yield* queryModel` | [`src/services/api/claude.ts:771`](../../../claude-code-main/src/services/api/claude.ts#L771) | 流式入口到核心生成器的唯一跳转点 |
| 4 | `withStreamingVCR` | [`src/services/vcr.ts:349`](../../../claude-code-main/src/services/vcr.ts#L349) | 录制/回放包装，非 VCR 时零开销透传 |
| 5 | `withVCR` | [`src/services/vcr.ts:88`](../../../claude-code-main/src/services/vcr.ts#L88) | VCR 缓冲实现 |
| 6 | `queryModel` | [`src/services/api/claude.ts:1017`](../../../claude-code-main/src/services/api/claude.ts#L1017) | 3419 行文件里的核心生成器，组装+重试+解析+记账全在此 |
| 7 | `productionDeps` | [`src/query/deps.ts:33`](../../../claude-code-main/src/query/deps.ts#L33) | 依赖注入点，callModel 在此绑定到 queryModelWithStreaming |
| 8 | `callModel: queryModelWithStreaming` | [`src/query/deps.ts:35`](../../../claude-code-main/src/query/deps.ts#L35) | H-LOOP-TO-API 的实际绑定 |
| 9 | `isNonCustomOpusModel` | [`src/services/api/claude.ts:1033`](../../../claude-code-main/src/services/api/claude.ts#L1033) | off-switch 门控的第一条件 |
| 10 | `getDynamicConfig_BLOCKS_ON_INIT` | [`src/services/api/claude.ts:1035`](../../../claude-code-main/src/services/api/claude.ts#L1035) | 读 tengu-off-switch（会阻塞 GrowthBook 初始化） |
| 11 | `logEvent` | [`src/services/api/claude.ts:1043`](../../../claude-code-main/src/services/api/claude.ts#L1043) | tengu_off_switch_query：唯一不发请求就返回的分支 |
| 12 | `getPreviousRequestIdFromMessages` | [`src/services/api/claude.ts:1055`](../../../claude-code-main/src/services/api/claude.ts#L1055) | 从历史消息推导请求链 id（链式归因） |
| 13 | `getInferenceProfileBackingModel` | [`src/services/api/claude.ts:1060`](../../../claude-code-main/src/services/api/claude.ts#L1060) | Bedrock 推理配置 → 真实模型名（用于算钱） |
| 14 | `getMergedBetas` | [`src/utils/betas.ts:397`](../../../claude-code-main/src/utils/betas.ts#L397) | 模型自带 beta 与 SDK beta 的合并点 |
| 15 | `betas.push` | [`src/services/api/claude.ts:1077`](../../../claude-code-main/src/services/api/claude.ts#L1077) | ADVISOR_BETA_HEADER 追加 |
| 16 | `isToolSearchEnabled` | [`src/services/api/claude.ts:1120`](../../../claude-code-main/src/services/api/claude.ts#L1120) | 工具搜索总判定（含 MCP 描述尺寸计算） |
| 17 | `betas.push` | [`src/services/api/claude.ts:1221`](../../../claude-code-main/src/services/api/claude.ts#L1221) | PROMPT_CACHING_SCOPE_BETA_HEADER 追加 |
| 18 | `toolToAPISchema` | [`src/utils/api.ts:119`](../../../claude-code-main/src/utils/api.ts#L119) | 工具 → API schema（会话级 base + 请求级 overlay） |
| 19 | `toolSchemas` | [`src/services/api/claude.ts:1235`](../../../claude-code-main/src/services/api/claude.ts#L1235) | 并发转换全部 filteredTools |
| 20 | `normalizeMessagesForAPI` | [`src/services/api/claude.ts:1266`](../../../claude-code-main/src/services/api/claude.ts#L1266) | 消息归一化调用点（定义在 [utils/messages.ts:1989](../../../claude-code-main/src/utils/messages.ts#L1989)） |
| 21 | `ensureToolResultPairing` | [`src/services/api/claude.ts:1301`](../../../claude-code-main/src/services/api/claude.ts#L1301) | 修复 tool_use/tool_result 错配（补合成 or 删孤儿） |
| 22 | `stripExcessMediaItems` | [`src/services/api/claude.ts:1312`](../../../claude-code-main/src/services/api/claude.ts#L1312) | 媒体块裁剪到 100 以内 |
| 23 | `logEvent` | [`src/services/api/claude.ts:1318`](../../../claude-code-main/src/services/api/claude.ts#L1318) | tengu_api_after_normalize |
| 24 | `computeFingerprintFromMessages` | [`src/services/api/claude.ts:1325`](../../../claude-code-main/src/services/api/claude.ts#L1325) | 首条用户消息指纹（必须在注入合成消息之前） |
| 25 | `asSystemPrompt` | [`src/services/api/claude.ts:1358`](../../../claude-code-main/src/services/api/claude.ts#L1358) | attribution + CLI prefix + 调用方 prompt 的拼接 |
| 26 | `logAPIPrefix` | [`src/services/api/claude.ts:1372`](../../../claude-code-main/src/services/api/claude.ts#L1372) | 调试用：把 system prompt 前缀打出来 |
| 27 | `buildSystemPromptBlocks` | [`src/services/api/claude.ts:1376`](../../../claude-code-main/src/services/api/claude.ts#L1376) | 系统提示切块 + cache_control 挂载调用点（定义 3213） |
| 28 | `getPromptCachingEnabled` | [`src/services/api/claude.ts:333`](../../../claude-code-main/src/services/api/claude.ts#L333) | 缓存开关判定，全部依据环境变量 |
| 29 | `getCacheControl` | [`src/services/api/claude.ts:358`](../../../claude-code-main/src/services/api/claude.ts#L358) | 唯一的 cache_control 构造点（ephemeral / 1h / global） |
| 30 | `ttl` | [`src/services/api/claude.ts:371`](../../../claude-code-main/src/services/api/claude.ts#L371) | 1h TTL 的注入位置 |
| 31 | `scope` | [`src/services/api/claude.ts:372`](../../../claude-code-main/src/services/api/claude.ts#L372) | global scope 的注入位置 |
| 32 | `should1hCacheTTL` | [`src/services/api/claude.ts:393`](../../../claude-code-main/src/services/api/claude.ts#L393) | 1h TTL 的资格判定（用户 + allowlist，均 latch） |
| 33 | `configureEffortParams` | [`src/services/api/claude.ts:440`](../../../claude-code-main/src/services/api/claude.ts#L440) | effort 进 output_config / anthropic_internal |
| 34 | `configureTaskBudgetParams` | [`src/services/api/claude.ts:479`](../../../claude-code-main/src/services/api/claude.ts#L479) | output_config.task_budget（一方 beta，EAP） |
| 35 | `getAPIMetadata` | [`src/services/api/claude.ts:503`](../../../claude-code-main/src/services/api/claude.ts#L503) | 请求 metadata 的唯一构造点（device/account/session） |
| 36 | `userMessageToMessageParam` | [`src/services/api/claude.ts:588`](../../../claude-code-main/src/services/api/claude.ts#L588) | 用户消息 → MessageParam，含 cache_control 位置 |
| 37 | `assistantMessageToMessageParam` | [`src/services/api/claude.ts:633`](../../../claude-code-main/src/services/api/claude.ts#L633) | 助手消息 → MessageParam，排除 thinking 块 |
| 38 | `getExtraBodyParams` | [`src/services/api/claude.ts:272`](../../../claude-code-main/src/services/api/claude.ts#L272) | CLAUDE_CODE_EXTRA_BODY + beta 合并进 body |
| 39 | `resolveAppliedEffort` | [`src/services/api/claude.ts:1458`](../../../claude-code-main/src/services/api/claude.ts#L1458) | env → options → 模型默认 的 effort 解析 |
| 40 | `recordPromptState` | [`src/services/api/claude.ts:1471`](../../../claude-code-main/src/services/api/claude.ts#L1471) | 缓存断点检测的存档（受 feature 控制） |
| 41 | `startLLMRequestSpan` | [`src/services/api/claude.ts:1498`](../../../claude-code-main/src/services/api/claude.ts#L1498) | OTel/Perfetto span 起点（贯穿重试） |
| 42 | `releaseStreamResources` | [`src/services/api/claude.ts:1519`](../../../claude-code-main/src/services/api/claude.ts#L1519) | 显式 cancel 响应体，防原生 TLS/socket 缓冲泄漏 |
| 43 | `paramsFromContext` | [`src/services/api/claude.ts:1538`](../../../claude-code-main/src/services/api/claude.ts#L1538) | 请求体唯一成形点，每次重试重新调用 |
| 44 | `temperature` | [`src/services/api/claude.ts:1693`](../../../claude-code-main/src/services/api/claude.ts#L1693) | 仅 thinking 关闭时才发 temperature |
| 45 | `normalizeModelStringForAPI` | [`src/services/api/claude.ts:1700`](../../../claude-code-main/src/services/api/claude.ts#L1700) | 请求体的 model 字段 |
| 46 | `addCacheBreakpoints` | [`src/services/api/claude.ts:1701`](../../../claude-code-main/src/services/api/claude.ts#L1701) | 消息级 cache 标记调用点（定义 3063） |
| 47 | `max_tokens` | [`src/services/api/claude.ts:1715`](../../../claude-code-main/src/services/api/claude.ts#L1715) | 输出上限字段（受 retryContext 覆盖） |
| 48 | `logAPIQuery` | [`src/services/api/claude.ts:1745`](../../../claude-code-main/src/services/api/claude.ts#L1745) | tengu_api_query 的 fire-and-forget 上报 |
| 49 | `withRetry` | [`src/services/api/claude.ts:1778`](../../../claude-code-main/src/services/api/claude.ts#L1778) | 第一层重试的包装点 |
| 50 | `maxRetries` | [`src/services/api/claude.ts:1781`](../../../claude-code-main/src/services/api/claude.ts#L1781) | 显式置 0，禁用 SDK 自动重试 |
| 51 | `queryCheckpoint` | [`src/services/api/claude.ts:1805`](../../../claude-code-main/src/services/api/claude.ts#L1805) | query_api_request_sent：fetch 派发前的最后检查点 |
| 52 | `clientRequestId` | [`src/services/api/claude.ts:1813`](../../../claude-code-main/src/services/api/claude.ts#L1813) | 仅一方注入的客户端请求 id |
| 53 | `create` | [`src/services/api/claude.ts:1822`](../../../claude-code-main/src/services/api/claude.ts#L1822) | beta.messages.create，落 stream:true |
| 54 | `stream` | [`src/services/api/claude.ts:1857`](../../../claude-code-main/src/services/api/claude.ts#L1857) | 从 withRetry 生成器取出原始 Stream |
| 55 | `STREAM_IDLE_TIMEOUT_MS` | [`src/services/api/claude.ts:1877`](../../../claude-code-main/src/services/api/claude.ts#L1877) | 空闲看门狗阈值（默认 90s） |
| 56 | `startSessionActivity` | [`src/services/api/claude.ts:1931`](../../../claude-code-main/src/services/api/claude.ts#L1931) | 标记会话活跃（api_call） |
| 57 | `for await` | [`src/services/api/claude.ts:1940`](../../../claude-code-main/src/services/api/claude.ts#L1940) | SSE 事件消费主循环 |
| 58 | `case 'message_start'` | [`src/services/api/claude.ts:1980`](../../../claude-code-main/src/services/api/claude.ts#L1980) | 首个事件：partialMessage + ttft + 初版 usage |
| 59 | `ttftMs` | [`src/services/api/claude.ts:1982`](../../../claude-code-main/src/services/api/claude.ts#L1982) | TTFT 的唯一计算点 |
| 60 | `updateUsage` | [`src/services/api/claude.ts:1983`](../../../claude-code-main/src/services/api/claude.ts#L1983) | usage 累计（防 0 覆盖） |
| 61 | `case 'content_block_delta'` | [`src/services/api/claude.ts:2053`](../../../claude-code-main/src/services/api/claude.ts#L2053) | 增量拼装的唯一位置（字符串 +=） |
| 62 | `case 'content_block_stop'` | [`src/services/api/claude.ts:2171`](../../../claude-code-main/src/services/api/claude.ts#L2171) | 单块完成 → 构造 AssistantMessage |
| 63 | `newMessages.push` | [`src/services/api/claude.ts:2209`](../../../claude-code-main/src/services/api/claude.ts#L2209) | 已完成消息记账（供日志与 beta tracing） |
| 64 | `yield m` | [`src/services/api/claude.ts:2210`](../../../claude-code-main/src/services/api/claude.ts#L2210) | H-API-TO-LOOP 的实际出站口 |
| 65 | `case 'message_delta'` | [`src/services/api/claude.ts:2213`](../../../claude-code-main/src/services/api/claude.ts#L2213) | 终版 usage + stop_reason 的唯一来源 |
| 66 | `lastMsg.message.usage` | [`src/services/api/claude.ts:2246`](../../../claude-code-main/src/services/api/claude.ts#L2246) | usage 回填（必须属性赋值，不能用对象替换） |
| 67 | `calculateUSDCost` | [`src/services/api/claude.ts:2251`](../../../claude-code-main/src/services/api/claude.ts#L2251) | 每次 message_delta 用累计 usage 重算费用 |
| 68 | `addToTotalSessionCost` | [`src/services/api/claude.ts:2252`](../../../claude-code-main/src/services/api/claude.ts#L2252) | 三层记账入口（模型维度/会话/OTel counter） |
| 69 | `tengu_max_tokens_reached` | [`src/services/api/claude.ts:2267`](../../../claude-code-main/src/services/api/claude.ts#L2267) | stop_reason=max_tokens 的上报与用户消息 |
| 70 | `tengu_context_window_exceeded` | [`src/services/api/claude.ts:2280`](../../../claude-code-main/src/services/api/claude.ts#L2280) | stop_reason=model_context_window_exceeded |
| 71 | `case 'message_stop'` | [`src/services/api/claude.ts:2295`](../../../claude-code-main/src/services/api/claude.ts#L2295) | 空分支：终止事件本身不做事 |
| 72 | `stream_event` | [`src/services/api/claude.ts:2300`](../../../claude-code-main/src/services/api/claude.ts#L2300) | 每条 part 都额外转发一条增量事件 |
| 73 | `tengu_stream_no_events` | [`src/services/api/claude.ts:2357`](../../../claude-code-main/src/services/api/claude.ts#L2357) | 空流/代理非 SSE 的判定点 |
| 74 | `checkResponseForCacheBreak` | [`src/services/api/claude.ts:2384`](../../../claude-code-main/src/services/api/claude.ts#L2384) | 缓存断点检测的响应侧触发（定义 437） |
| 75 | `extractQuotaStatusFromHeaders` | [`src/services/api/claude.ts:2400`](../../../claude-code-main/src/services/api/claude.ts#L2400) | 成功响应也会更新配额状态 |
| 76 | `tengu_streaming_fallback_to_non_streaming` | [`src/services/api/claude.ts:2481`](../../../claude-code-main/src/services/api/claude.ts#L2481) | 降级被 env/GrowthBook 关掉时的上报 |
| 77 | `tengu_streaming_fallback_to_non_streaming` | [`src/services/api/claude.ts:2513`](../../../claude-code-main/src/services/api/claude.ts#L2513) | 正常降级的上报（含 fallback_cause） |
| 78 | `tengu_nonstreaming_fallback_started` | [`src/services/api/claude.ts:2542`](../../../claude-code-main/src/services/api/claude.ts#L2542) | 证明兜底请求真的被派发（而非挂在 dispatch） |
| 79 | `executeNonStreamingRequest` | [`src/services/api/claude.ts:2551`](../../../claude-code-main/src/services/api/claude.ts#L2551) | 流失败后的非流式兜底调用点 |
| 80 | `initialConsecutive529Errors` | [`src/services/api/claude.ts:2559`](../../../claude-code-main/src/services/api/claude.ts#L2559) | 流式 529 计入同一份 3 次预算 |
| 81 | `executeNonStreamingRequest` | [`src/services/api/claude.ts:2650`](../../../claude-code-main/src/services/api/claude.ts#L2650) | 404 流式端点不可用的兜底调用点 |
| 82 | `addToTotalSessionCost` | [`src/services/api/claude.ts:2825`](../../../claude-code-main/src/services/api/claude.ts#L2825) | 兜底路径的补记账（在 finally 里，防 .return() 漏记） |
| 83 | `logAPISuccessAndDuration` | [`src/services/api/claude.ts:2858`](../../../claude-code-main/src/services/api/claude.ts#L2858) | 成功上报的总入口 |
| 84 | `cleanupStream` | [`src/services/api/claude.ts:2898`](../../../claude-code-main/src/services/api/claude.ts#L2898) | 流资源清理（导出以便测试） |
| 85 | `updateUsage` | [`src/services/api/claude.ts:2924`](../../../claude-code-main/src/services/api/claude.ts#L2924) | usage 合并算法本体 |
| 86 | `addCacheBreakpoints` | [`src/services/api/claude.ts:3063`](../../../claude-code-main/src/services/api/claude.ts#L3063) | 消息级 cache 标记的实现 |
| 87 | `markerIndex` | [`src/services/api/claude.ts:3089`](../../../claude-code-main/src/services/api/claude.ts#L3089) | 唯一标记位置的计算（skipCacheWrite 时前移一位） |
| 88 | `cache_reference` | [`src/services/api/claude.ts:3202`](../../../claude-code-main/src/services/api/claude.ts#L3202) | tool_result 上挂 cache_reference（非 cache_control） |
| 89 | `buildSystemPromptBlocks` | [`src/services/api/claude.ts:3213`](../../../claude-code-main/src/services/api/claude.ts#L3213) | 系统块切分 + 逐块挂 cache_control |
| 90 | `cache_control` | [`src/services/api/claude.ts:3230`](../../../claude-code-main/src/services/api/claude.ts#L3230) | 系统块 cache_control 的实际赋值行 |
| 91 | `queryHaiku` | [`src/services/api/claude.ts:3241`](../../../claude-code-main/src/services/api/claude.ts#L3241) | 小模型非流式调用（摘要/建议类复用） |
| 92 | `MAX_NON_STREAMING_TOKENS` | [`src/services/api/claude.ts:3354`](../../../claude-code-main/src/services/api/claude.ts#L3354) | 兜底请求的 max_tokens 上限（64k） |
| 93 | `adjustParamsForNonStreaming` | [`src/services/api/claude.ts:3364`](../../../claude-code-main/src/services/api/claude.ts#L3364) | 同步夹 thinking budget 以满足 API 约束 |
| 94 | `getMaxOutputTokensForModel` | [`src/services/api/claude.ts:3399`](../../../claude-code-main/src/services/api/claude.ts#L3399) | 默认输出上限（含 slot-reservation cap 与环境变量） |
| 95 | `stripExcessMediaItems` | [`src/services/api/claude.ts:956`](../../../claude-code-main/src/services/api/claude.ts#L956) | 媒体裁剪实现 |
| 96 | `API_MAX_MEDIA_PER_REQUEST` | [`src/constants/apiLimits.ts:94`](../../../claude-code-main/src/constants/apiLimits.ts#L94) | 媒体项上限常量（100） |
| 97 | `getNonstreamingFallbackTimeoutMs` | [`src/services/api/claude.ts:807`](../../../claude-code-main/src/services/api/claude.ts#L807) | 兜底请求的独立超时（600s/120s/300s） |
| 98 | `getAnthropicClient` | [`src/services/api/client.ts:88`](../../../claude-code-main/src/services/api/client.ts#L88) | 四个 provider 分支的唯一入口 |
| 99 | `ARGS` | [`src/services/api/client.ts:141`](../../../claude-code-main/src/services/api/client.ts#L141) | 公共 client 参数的组装点 |
| 100 | `API_TIMEOUT_MS` | [`src/services/api/client.ts:144`](../../../claude-code-main/src/services/api/client.ts#L144) | 默认 600s 的请求超时 |
| 101 | `getProxyFetchOptions` | [`src/services/api/client.ts:146`](../../../claude-code-main/src/services/api/client.ts#L146) | 代理/unix socket/mTLS 的 fetchOptions |
| 102 | `CLAUDE_CODE_USE_BEDROCK` | [`src/services/api/client.ts:153`](../../../claude-code-main/src/services/api/client.ts#L153) | Bedrock 分支起点 |
| 103 | `AnthropicBedrock` | [`src/services/api/client.ts:189`](../../../claude-code-main/src/services/api/client.ts#L189) | Bedrock client 构造（含 skipAuth / Bearer / AWS 凭据） |
| 104 | `CLAUDE_CODE_USE_FOUNDRY` | [`src/services/api/client.ts:191`](../../../claude-code-main/src/services/api/client.ts#L191) | Foundry 分支起点（Azure AD） |
| 105 | `AnthropicFoundry` | [`src/services/api/client.ts:219`](../../../claude-code-main/src/services/api/client.ts#L219) | Foundry client 构造 |
| 106 | `CLAUDE_CODE_USE_VERTEX` | [`src/services/api/client.ts:221`](../../../claude-code-main/src/services/api/client.ts#L221) | Vertex 分支起点（GCP 凭据） |
| 107 | `AnthropicVertex` | [`src/services/api/client.ts:297`](../../../claude-code-main/src/services/api/client.ts#L297) | Vertex client 构造 |
| 108 | `CLIENT_REQUEST_ID_HEADER` | [`src/services/api/client.ts:356`](../../../claude-code-main/src/services/api/client.ts#L356) | x-client-request-id 常量 |
| 109 | `buildFetch` | [`src/services/api/client.ts:358`](../../../claude-code-main/src/services/api/client.ts#L358) | fetch 包装：注入请求 id + 调试日志 |
| 110 | `getProxyFetchOptions` | [`src/utils/proxy.ts:288`](../../../claude-code-main/src/utils/proxy.ts#L288) | 代理/unix/mTLS 的优先级实现 |
| 111 | `getMTLSConfig` | [`src/utils/mtls.ts:23`](../../../claude-code-main/src/utils/mtls.ts#L23) | mTLS 证书配置读取（memoize） |
| 112 | `withRetry` | [`src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170) | 第一层重试的生成器本体 |
| 113 | `attempt` | [`src/services/api/withRetry.ts:189`](../../../claude-code-main/src/services/api/withRetry.ts#L189) | 重试主循环（1 .. maxRetries+1） |
| 114 | `DEFAULT_MAX_RETRIES` | [`src/services/api/withRetry.ts:52`](../../../claude-code-main/src/services/api/withRetry.ts#L52) | 默认重试次数常量（10） |
| 115 | `MAX_529_RETRIES` | [`src/services/api/withRetry.ts:54`](../../../claude-code-main/src/services/api/withRetry.ts#L54) | 换模型前的 529 预算（3） |
| 116 | `BASE_DELAY_MS` | [`src/services/api/withRetry.ts:55`](../../../claude-code-main/src/services/api/withRetry.ts#L55) | 退避基数（500ms） |
| 117 | `shouldRetry529` | [`src/services/api/withRetry.ts:84`](../../../claude-code-main/src/services/api/withRetry.ts#L84) | 前台 querySource 白名单判定 |
| 118 | `PERSISTENT_MAX_BACKOFF_MS` | [`src/services/api/withRetry.ts:96`](../../../claude-code-main/src/services/api/withRetry.ts#L96) | 持久模式退避封顶（5 分钟） |
| 119 | `RetryContext` | [`src/services/api/withRetry.ts:120`](../../../claude-code-main/src/services/api/withRetry.ts#L120) | 跨重试的可变上下文（model/maxTokensOverride/fastMode） |
| 120 | `CannotRetryError` | [`src/services/api/withRetry.ts:144`](../../../claude-code-main/src/services/api/withRetry.ts#L144) | 重试耗尽的包装错误（携带 retryContext） |
| 121 | `FallbackTriggeredError` | [`src/services/api/withRetry.ts:160`](../../../claude-code-main/src/services/api/withRetry.ts#L160) | 换模型信号，必须冒泡到 query.ts |
| 122 | `tengu_api_529_background_dropped` | [`src/services/api/withRetry.ts:319`](../../../claude-code-main/src/services/api/withRetry.ts#L319) | 后台源遇 529 直接放弃的上报 |
| 123 | `tengu_api_opus_fallback_triggered` | [`src/services/api/withRetry.ts:338`](../../../claude-code-main/src/services/api/withRetry.ts#L338) | 529 达阈值且配了 fallback 的上报 |
| 124 | `FallbackTriggeredError` | [`src/services/api/withRetry.ts:347`](../../../claude-code-main/src/services/api/withRetry.ts#L347) | 抛信号的唯一位置 |
| 125 | `tengu_max_tokens_context_overflow_adjustment` | [`src/services/api/withRetry.ts:418`](../../../claude-code-main/src/services/api/withRetry.ts#L418) | 上下文溢出调 max_tokens 的上报 |
| 126 | `tengu_api_retry` | [`src/services/api/withRetry.ts:468`](../../../claude-code-main/src/services/api/withRetry.ts#L468) | 每次退避前的上报（attempt/delayMs/status） |
| 127 | `getRetryDelay` | [`src/services/api/withRetry.ts:530`](../../../claude-code-main/src/services/api/withRetry.ts#L530) | 退避算法（retry-after 优先，否则指数+抖动） |
| 128 | `parseMaxTokensContextOverflowError` | [`src/services/api/withRetry.ts:550`](../../../claude-code-main/src/services/api/withRetry.ts#L550) | 解析 400 里的 token 三元组 |
| 129 | `is529Error` | [`src/services/api/withRetry.ts:610`](../../../claude-code-main/src/services/api/withRetry.ts#L610) | 529 判定（status 或消息里的 overloaded_error） |
| 130 | `shouldRetry` | [`src/services/api/withRetry.ts:696`](../../../claude-code-main/src/services/api/withRetry.ts#L696) | 「哪些错误重试」的唯一判据函数 |
| 131 | `getDefaultMaxRetries` | [`src/services/api/withRetry.ts:789`](../../../claude-code-main/src/services/api/withRetry.ts#L789) | CLAUDE_CODE_MAX_RETRIES 覆盖点 |
| 132 | `APIError` | [`src/services/api/errors.ts:965`](../../../claude-code-main/src/services/api/errors.ts#L965) | classifyAPIError 的标签枚举起点 |
| 133 | `categorizeRetryableAPIError` | [`src/services/api/errors.ts:1163`](../../../claude-code-main/src/services/api/errors.ts#L1163) | API 状态 → SDKAssistantMessageError |
| 134 | `getAssistantMessageFromError` | [`src/services/api/errors.ts:425`](../../../claude-code-main/src/services/api/errors.ts#L425) | 异常 → 用户可见 AssistantMessage |
| 135 | `getErrorMessageIfRefusal` | [`src/services/api/errors.ts:1184`](../../../claude-code-main/src/services/api/errors.ts#L1184) | stop_reason=refusal 的特殊文案 |
| 136 | `tengu_refusal_api_response` | [`src/services/api/errors.ts:1192`](../../../claude-code-main/src/services/api/errors.ts#L1192) | 拒答事件上报 |
| 137 | `sanitizeAPIError` | [`src/services/api/errorUtils.ts:122`](../../../claude-code-main/src/services/api/errorUtils.ts#L122) | 错误消息清洗（HTML 等） |
| 138 | `formatAPIError` | [`src/services/api/errorUtils.ts:200`](../../../claude-code-main/src/services/api/errorUtils.ts#L200) | 错误消息格式化 |
| 139 | `extractConnectionErrorDetails` | [`src/services/api/errorUtils.ts:42`](../../../claude-code-main/src/services/api/errorUtils.ts#L42) | 沿 cause 链提取 code（含 SSL 判定） |
| 140 | `logAPIQuery` | [`src/services/api/logging.ts:171`](../../../claude-code-main/src/services/api/logging.ts#L171) | 请求前上报的实现 |
| 141 | `tengu_api_query` | [`src/services/api/logging.ts:196`](../../../claude-code-main/src/services/api/logging.ts#L196) | 请求前事件体（model/messagesLength/betas/...） |
| 142 | `logAPIError` | [`src/services/api/logging.ts:235`](../../../claude-code-main/src/services/api/logging.ts#L235) | 错误上报的实现 |
| 143 | `tengu_api_error` | [`src/services/api/logging.ts:304`](../../../claude-code-main/src/services/api/logging.ts#L304) | 错误事件体 |
| 144 | `logOTelEvent` | [`src/services/api/logging.ts:368`](../../../claude-code-main/src/services/api/logging.ts#L368) | OTel api_error 上报 |
| 145 | `tengu_api_success` | [`src/services/api/logging.ts:463`](../../../claude-code-main/src/services/api/logging.ts#L463) | 成功事件体（token/耗时/ttft/cost/attempt） |
| 146 | `logAPISuccessAndDuration` | [`src/services/api/logging.ts:581`](../../../claude-code-main/src/services/api/logging.ts#L581) | 成功上报的实现（含 span 收尾） |
| 147 | `logOTelEvent` | [`src/services/api/logging.ts:718`](../../../claude-code-main/src/services/api/logging.ts#L718) | OTel api_request 上报 |
| 148 | `logEvent` | [`src/services/analytics/index.ts:133`](../../../claude-code-main/src/services/analytics/index.ts#L133) | 本流程出口：产品分析事件入口 |
| 149 | `AnalyticsMetadata_I_VERIFIED_THIS_IS_NOT_CODE_OR_FILEPATHS` | [`src/services/analytics/index.ts:19`](../../../claude-code-main/src/services/analytics/index.ts#L19) | 编译期人工确认点（= never） |
| 150 | `AnalyticsMetadata_I_VERIFIED_THIS_IS_PII_TAGGED` | [`src/services/analytics/index.ts:33`](../../../claude-code-main/src/services/analytics/index.ts#L33) | _PROTO_* 键的 PII 标记 |
| 151 | `stripProtoFields` | [`src/services/analytics/index.ts:45`](../../../claude-code-main/src/services/analytics/index.ts#L45) | 非一方 sink 前的 _PROTO_* 剥离 |
| 152 | `LogEventMetadata` | [`src/services/analytics/index.ts:61`](../../../claude-code-main/src/services/analytics/index.ts#L61) | metadata 只允许 boolean/number/undefined |
| 153 | `attachAnalyticsSink` | [`src/services/analytics/index.ts:95`](../../../claude-code-main/src/services/analytics/index.ts#L95) | sink 挂载 + 队列排空 |
| 154 | `logEventAsync` | [`src/services/analytics/index.ts:154`](../../../claude-code-main/src/services/analytics/index.ts#L154) | 异步事件入口 |
| 155 | `isAnalyticsDisabled` | [`src/services/analytics/config.ts:19`](../../../claude-code-main/src/services/analytics/config.ts#L19) | 3P/测试/隐私级别下的总开关 |
| 156 | `DATADOG_ALLOWED_EVENTS` | [`src/services/analytics/datadog.ts:19`](../../../claude-code-main/src/services/analytics/datadog.ts#L19) | Datadog 侧事件白名单 |
| 157 | `getEventSamplingConfig` | [`src/services/analytics/firstPartyEventLogger.ts:43`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L43) | 读 tengu_event_sampling_config |
| 158 | `shouldSampleEvent` | [`src/services/analytics/firstPartyEventLogger.ts:57`](../../../claude-code-main/src/services/analytics/firstPartyEventLogger.ts#L57) | 逐事件采样判定 |
| 159 | `sanitizeToolNameForAnalytics` | [`src/services/analytics/metadata.ts:70`](../../../claude-code-main/src/services/analytics/metadata.ts#L70) | mcp__* → mcp_tool 的收敛 |
| 160 | `isToolDetailsLoggingEnabled` | [`src/services/analytics/metadata.ts:86`](../../../claude-code-main/src/services/analytics/metadata.ts#L86) | OTEL_LOG_TOOL_DETAILS 开关 |
| 161 | `getEventMetadata` | [`src/services/analytics/metadata.ts:693`](../../../claude-code-main/src/services/analytics/metadata.ts#L693) | 事件富化（env/model/betas/session） |
| 162 | `logOTelEvent` | [`src/utils/telemetry/events.ts:21`](../../../claude-code-main/src/utils/telemetry/events.ts#L21) | OTel 事件入口（无 logger 时丢弃） |
| 163 | `redactIfDisabled` | [`src/utils/telemetry/events.ts:17`](../../../claude-code-main/src/utils/telemetry/events.ts#L17) | 用户 prompt 的红act开关 |
| 164 | `startLLMRequestSpan` | [`src/utils/telemetry/sessionTracing.ts:274`](../../../claude-code-main/src/utils/telemetry/sessionTracing.ts#L274) | LLM 请求 span 起点 |
| 165 | `endLLMRequestSpan` | [`src/utils/telemetry/sessionTracing.ts:353`](../../../claude-code-main/src/utils/telemetry/sessionTracing.ts#L353) | span 收尾（成功/失败两路） |
| 166 | `bootstrapTelemetry` | [`src/utils/telemetry/instrumentation.ts:87`](../../../claude-code-main/src/utils/telemetry/instrumentation.ts#L87) | OTel 导出器与采样引导 |
| 167 | `addToTotalSessionCost` | [`src/cost-tracker.ts:278`](../../../claude-code-main/src/cost-tracker.ts#L278) | 单次调用的三层记账 |
| 168 | `addToTotalModelUsage` | [`src/cost-tracker.ts:250`](../../../claude-code-main/src/cost-tracker.ts#L250) | 按模型维度累加 usage |
| 169 | `tengu_advisor_tool_token_usage` | [`src/cost-tracker.ts:306`](../../../claude-code-main/src/cost-tracker.ts#L306) | advisor 用量的独立上报 |
| 170 | `getStoredSessionCosts` | [`src/cost-tracker.ts:87`](../../../claude-code-main/src/cost-tracker.ts#L87) | 会话恢复时读回成本 |
| 171 | `formatTotalCost` | [`src/cost-tracker.ts:228`](../../../claude-code-main/src/cost-tracker.ts#L228) | /cost 展示格式化 |
| 172 | `tokensToUSDCost` | [`src/utils/modelCost.ts:131`](../../../claude-code-main/src/utils/modelCost.ts#L131) | 五项费用公式 |
| 173 | `getModelCosts` | [`src/utils/modelCost.ts:144`](../../../claude-code-main/src/utils/modelCost.ts#L144) | 模型 → 价目（Opus 4.6 fast 特例） |
| 174 | `calculateUSDCost` | [`src/utils/modelCost.ts:177`](../../../claude-code-main/src/utils/modelCost.ts#L177) | 对外费用计算入口 |
| 175 | `tengu_unknown_model_cost` | [`src/utils/modelCost.ts:167`](../../../claude-code-main/src/utils/modelCost.ts#L167) | 未知模型回退默认价目的上报 |
| 176 | `EMPTY_USAGE` | [`src/services/api/emptyUsage.ts:8`](../../../claude-code-main/src/services/api/emptyUsage.ts#L8) | EMPTY_USAGE 零值对象（跨模块复用以免拉依赖） |
| 177 | `roughTokenCountEstimation` | [`src/services/tokenEstimation.ts:203`](../../../claude-code-main/src/services/tokenEstimation.ts#L203) | length / bytesPerToken 粗估 |
| 178 | `bytesPerTokenForFileType` | [`src/services/tokenEstimation.ts:215`](../../../claude-code-main/src/services/tokenEstimation.ts#L215) | json 类文件用 2，其余 4 |
| 179 | `roughTokenCountEstimationForMessages` | [`src/services/tokenEstimation.ts:327`](../../../claude-code-main/src/services/tokenEstimation.ts#L327) | 逐条消息累加粗估 |
| 180 | `countMessagesTokensWithAPI` | [`src/services/tokenEstimation.ts:140`](../../../claude-code-main/src/services/tokenEstimation.ts#L140) | 官方 countTokens（Bedrock 单独实现） |
| 181 | `countTokensViaHaikuFallback` | [`src/services/tokenEstimation.ts:251`](../../../claude-code-main/src/services/tokenEstimation.ts#L251) | 用小模型真实请求兜底计数 |
| 182 | `fetchUtilization` | [`src/services/api/usage.ts:33`](../../../claude-code-main/src/services/api/usage.ts#L33) | OAuth 用量端点（5s 超时） |
| 183 | `checkQuotaStatus` | [`src/services/claudeAiLimits.ts:220`](../../../claude-code-main/src/services/claudeAiLimits.ts#L220) | 交互模式发起的最小配额探测请求 |
| 184 | `makeTestQuery` | [`src/services/claudeAiLimits.ts:199`](../../../claude-code-main/src/services/claudeAiLimits.ts#L199) | 配额探测用的 max_tokens:1 请求 |
| 185 | `emitStatusChange` | [`src/services/claudeAiLimits.ts:184`](../../../claude-code-main/src/services/claudeAiLimits.ts#L184) | 配额状态广播 + 事件上报 |
| 186 | `computeNewLimitsFromHeaders` | [`src/services/claudeAiLimits.ts:376`](../../../claude-code-main/src/services/claudeAiLimits.ts#L376) | 从 unified-* 头算出限制对象 |
| 187 | `extractQuotaStatusFromHeaders` | [`src/services/claudeAiLimits.ts:454`](../../../claude-code-main/src/services/claudeAiLimits.ts#L454) | 成功响应的配额更新 |
| 188 | `extractQuotaStatusFromError` | [`src/services/claudeAiLimits.ts:487`](../../../claude-code-main/src/services/claudeAiLimits.ts#L487) | 429 时强制 status=rejected |
| 189 | `RATE_LIMIT_ERROR_PREFIXES` | [`src/services/rateLimitMessages.ts:21`](../../../claude-code-main/src/services/rateLimitMessages.ts#L21) | UI 反向识别限流文案的前缀表 |
| 190 | `isRateLimitErrorMessage` | [`src/services/rateLimitMessages.ts:32`](../../../claude-code-main/src/services/rateLimitMessages.ts#L32) | 前缀匹配 |
| 191 | `getRateLimitMessage` | [`src/services/rateLimitMessages.ts:45`](../../../claude-code-main/src/services/rateLimitMessages.ts#L45) | 限流文案生成（error/warning） |
| 192 | `getRateLimitErrorMessage` | [`src/services/rateLimitMessages.ts:110`](../../../claude-code-main/src/services/rateLimitMessages.ts#L110) | 只取 error 级文案 |
| 193 | `processRateLimitHeaders` | [`src/services/rateLimitMocking.ts:19`](../../../claude-code-main/src/services/rateLimitMocking.ts#L19) | /mock-limits 的头部注入 |
| 194 | `shouldProcessRateLimits` | [`src/services/rateLimitMocking.ts:32`](../../../claude-code-main/src/services/rateLimitMocking.ts#L32) | 订阅者或模拟开启 |
| 195 | `checkMockRateLimitError` | [`src/services/rateLimitMocking.ts:42`](../../../claude-code-main/src/services/rateLimitMocking.ts#L42) | ant 专用的模拟 429 |
| 196 | `isPolicyAllowed` | [`src/services/policyLimits/index.ts:510`](../../../claude-code-main/src/services/policyLimits/index.ts#L510) | 组织策略（fail open，与 429 无关） |
| 197 | `useClaudeAiLimits` | [`src/services/claudeAiLimitsHook.ts:8`](../../../claude-code-main/src/services/claudeAiLimitsHook.ts#L8) | React 侧订阅配额变化 |
| 198 | `RateLimitMessage` | [`src/components/messages/RateLimitMessage.tsx:52`](../../../claude-code-main/src/components/messages/RateLimitMessage.tsx#L52) | 用户看到的限流组件 |
| 199 | `shouldAutoOpenRateLimitOptionsMenu` | [`src/components/messages/RateLimitMessage.tsx:88`](../../../claude-code-main/src/components/messages/RateLimitMessage.tsx#L88) | 自动弹出选项菜单的条件 |
| 200 | `onSubmitRef` | [`src/screens/REPL.tsx:3616`](../../../claude-code-main/src/screens/REPL.tsx#L3616) | 注入 /rate-limit-options 命令 |
| 201 | `preconnectAnthropicApi` | [`src/utils/apiPreconnect.ts:31`](../../../claude-code-main/src/utils/apiPreconnect.ts#L31) | TCP+TLS 预热（HEAD，10s 超时） |
| 202 | `preconnectAnthropicApi` | [`src/entrypoints/init.ts:159`](../../../claude-code-main/src/entrypoints/init.ts#L159) | 唯一调用点（在 CA 与全局 agent 配置之后） |
| 203 | `getOauthConfig` | [`src/constants/oauth.ts:186`](../../../claude-code-main/src/constants/oauth.ts#L186) | BASE_API_URL 的来源 |
| 204 | `logForDebugging` | [`src/utils/debug.ts:203`](../../../claude-code-main/src/utils/debug.ts#L203) | 本地调试日志（不进遥测） |
| 205 | `logForDiagnosticsNoPII` | [`src/utils/diagLogs.ts:27`](../../../claude-code-main/src/utils/diagLogs.ts#L27) | 诊断日志（明示 no-PII） |
| 206 | `captureAPIRequest` | [`src/utils/log.ts:331`](../../../claude-code-main/src/utils/log.ts#L331) | 仅用于 /issue 的请求抓取 |
| 207 | `attemptWithFallback` | [`src/query.ts:654`](../../../claude-code-main/src/query.ts#L654) | 外层循环 while (attemptWithFallback) |
| 208 | `deps.callModel` | [`src/query.ts:659`](../../../claude-code-main/src/query.ts#L659) | H-LOOP-TO-API 的实际调用点 |
| 209 | `FallbackTriggeredError` | [`src/query.ts:894`](../../../claude-code-main/src/query.ts#L894) | 外层换模型的判定 |
| 210 | `currentModel` | [`src/query.ts:896`](../../../claude-code-main/src/query.ts#L896) | 换模型赋值 |
| 211 | `tengu_model_fallback_triggered` | [`src/query.ts:932`](../../../claude-code-main/src/query.ts#L932) | 外层换模型的上报 |
| 212 | `message.type` | [`src/query.ts:826`](../../../claude-code-main/src/query.ts#L826) | 消费点：assistant 消息进入 assistantMessages |
| 213 | `assistantMessages.push` | [`src/query.ts:827`](../../../claude-code-main/src/query.ts#L827) | H-API-TO-LOOP 的落点 |
| 214 | `queryCheckpoint` | [`src/query.ts:658`](../../../claude-code-main/src/query.ts#L658) | query_api_streaming_start |
| 215 | `queryCheckpoint` | [`src/query.ts:864`](../../../claude-code-main/src/query.ts#L864) | query_api_streaming_end |
| 216 | `tengu_api_success` | [`src/utils/sideQuery.ts:204`](../../../claude-code-main/src/utils/sideQuery.ts#L204) | 另一条独立小模型通道的自行上报 |
| 217 | `sideQuery` | [`src/utils/sideQuery.ts:107`](../../../claude-code-main/src/utils/sideQuery.ts#L107) | 小模型 side query 入口 |
| 218 | `queryHaiku` | [`src/services/toolUseSummary/toolUseSummaryGenerator.ts:69`](../../../claude-code-main/src/services/toolUseSummary/toolUseSummaryGenerator.ts#L69) | 工具摘要的小模型调用 |
| 219 | `runForkedAgent` | [`src/services/PromptSuggestion/promptSuggestion.ts:319`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L319) | 复用主线程缓存的 fork 调用 |
| 220 | `skipCacheWrite` | [`src/services/PromptSuggestion/promptSuggestion.ts:329`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L329) | 唯一允许改的缓存相关开关 |
| 221 | `tengu_prompt_suggestion` | [`src/services/PromptSuggestion/promptSuggestion.ts:474`](../../../claude-code-main/src/services/PromptSuggestion/promptSuggestion.ts#L474) | 建议采纳/忽略/抑制的上报 |
| 222 | `tengu_claudeai_limits_status_changed` | [`src/services/claudeAiLimits.ts:191`](../../../claude-code-main/src/services/claudeAiLimits.ts#L191) | 配额状态变化事件 |
| 223 | `MIN_CACHE_MISS_TOKENS` | [`src/services/api/promptCacheBreakDetection.ts:120`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L120) | 判为缓存断裂的最小绝对跌幅（2000） |
| 224 | `CACHE_TTL_1HOUR_MS` | [`src/services/api/promptCacheBreakDetection.ts:126`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L126) | 1h TTL 常量（也是 thinking clear 的阈值） |
| 225 | `sanitizeToolName` | [`src/services/api/promptCacheBreakDetection.ts:183`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L183) | 缓存事件里的工具名收敛 |
| 226 | `recordPromptState` | [`src/services/api/promptCacheBreakDetection.ts:247`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L247) | 断点检测的请求侧存档实现 |
| 227 | `checkResponseForCacheBreak` | [`src/services/api/promptCacheBreakDetection.ts:437`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L437) | 断点检测的响应侧实现（5% + 2000 双阈值） |
| 228 | `tengu_prompt_cache_break` | [`src/services/api/promptCacheBreakDetection.ts:590`](../../../claude-code-main/src/services/api/promptCacheBreakDetection.ts#L590) | 断点事件体（逐项布尔 + 归因） |
| 229 | `splitSysPromptPrefix` | [`src/utils/api.ts:321`](../../../claude-code-main/src/utils/api.ts#L321) | 系统提示切块策略（三种形态） |
| 230 | `toolToAPISchema` | [`src/utils/api.ts:119`](../../../claude-code-main/src/utils/api.ts#L119) | 工具 schema 的 base/overlay 分离 |
| 231 | `shouldUseGlobalCacheScope` | [`src/utils/betas.ts:227`](../../../claude-code-main/src/utils/betas.ts#L227) | 全局缓存 scope 的开关 |
| 232 | `shouldIncludeFirstPartyOnlyBetas` | [`src/utils/betas.ts:215`](../../../claude-code-main/src/utils/betas.ts#L215) | 一方专属 beta 的总闸 |
| 233 | `getModelBetas` | [`src/utils/betas.ts:371`](../../../claude-code-main/src/utils/betas.ts#L371) | 模型 → beta 列表（memoize） |
| 234 | `getAssistantMessageFromError` | [`src/services/api/errors.ts:425`](../../../claude-code-main/src/services/api/errors.ts#L425) | 429 三分支文案生成所在函数 |
| 235 | `EMPTY_USAGE` | [`src/services/api/emptyUsage.ts:8`](../../../claude-code-main/src/services/api/emptyUsage.ts#L8) | 零值 usage（导出以免拉入巨型依赖） |
| 236 | `tokenCountFromLastAPIResponse` | [`src/utils/tokens.ts:55`](../../../claude-code-main/src/utils/tokens.ts#L55) | 读上一条 assistant 的 usage |
| 237 | `tokenCountWithEstimation` | [`src/utils/tokens.ts:226`](../../../claude-code-main/src/utils/tokens.ts#L226) | 有 API 值用 API 值、否则估算 |
| 238 | `queryModelWithStreaming` | [`src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752) | entry_anchor 对照 |
| 239 | `logEvent` | [`src/services/analytics/index.ts:133`](../../../claude-code-main/src/services/analytics/index.ts#L133) | exit_anchor 对照 |
| 240 | `createSystemAPIErrorMessage` | [`src/utils/messages.ts:4585`](../../../claude-code-main/src/utils/messages.ts#L4585) | 重试期间 yield 给 UI 的系统消息 |
| 241 | `createAssistantAPIErrorMessage` | [`src/utils/messages.ts:435`](../../../claude-code-main/src/utils/messages.ts#L435) | 错误消息构造（isApiErrorMessage） |
| 242 | `normalizeMessagesForAPI` | [`src/utils/messages.ts:1989`](../../../claude-code-main/src/utils/messages.ts#L1989) | 归一化实现 |
| 243 | `ensureToolResultPairing` | [`src/utils/messages.ts:5133`](../../../claude-code-main/src/utils/messages.ts#L5133) | 配对修复实现 |
| 244 | `getCLISyspromptPrefix` | [`src/constants/system.ts:30`](../../../claude-code-main/src/constants/system.ts#L30) | CLI 系统提示前缀（token 计数也依赖它） |

## 5. 数据结构与消息形态

### 5.1 请求体：`BetaMessageStreamParams`（由 `paramsFromContext` 产出）

字段表（全部来自 [`src/services/api/claude.ts:1699-1730`](../../../claude-code-main/src/services/api/claude.ts#L1699-L1730) 的返回字面量，以及 1538–1698 的赋值过程）：

| 字段 | 类型（树内可读到的部分） | 来源与语义 |
| --- | --- | --- |
| `model` | string | `normalizeModelStringForAPI(options.model)`（1700）；Bedrock 推理配置已解析成 `resolvedModel` 但**发出去的仍是 `options.model`**，`resolvedModel` 只用于算钱 |
| `messages` | `MessageParam[]`（= SDK 的 `BetaMessageParam`，别名定义在 [`src/services/api/claude.ts:18`](../../../claude-code-main/src/services/api/claude.ts#L18)） | `addCacheBreakpoints(messagesForAPI, enablePromptCaching, querySource, useCachedMC, consumedCacheEdits, consumedPinnedEdits, options.skipCacheWrite)`（1701） |
| `system` | `TextBlockParam[]` | `buildSystemPromptBlocks(...)`（1376） |
| `tools` | `BetaToolUnion[]` | `allTools = [...toolSchemas, ...extraToolSchemas]` |
| `tool_choice` | `BetaToolChoiceTool \| BetaToolChoiceAuto \| undefined` | 直接透传 `options.toolChoice`（1712） |
| `betas` | `string[]`（条件展开） | 仅当 `useBetas`（`betas.length > 0`）时出现；`lastRequestBetas` 会记下最后一次实际发送值 |
| `metadata` | `{ user_id: string }` | `getAPIMetadata()`（1714 / 定义 503） |
| `max_tokens` | number | `retryContext?.maxTokensOverride \|\| options.maxOutputTokensOverride \|\| getMaxOutputTokensForModel(options.model)` |
| `thinking` | `{type:'adaptive'} \| {type:'enabled', budget_tokens:number} \| undefined` | 仅在 `hasThinking && modelSupportsThinking` 时非空 |
| `temperature` | number（条件） | **仅** `!hasThinking` 时发送，值 `options.temperatureOverride ?? 1` |
| `context_management` | 由 `getAPIContextManagement` 产出（条件） | 需同时满足「有值 + useBetas + betas 含 `CONTEXT_MANAGEMENT_BETA_HEADER`」 |
| `...extraBodyParams` | `JsonObject` | `getExtraBodyParams(bedrockBetas)`，可含用户 `CLAUDE_CODE_EXTRA_BODY`、`anthropic_beta`、`anti_distillation`、`anthropic_internal` |
| `output_config` | `BetaOutputConfig`（条件） | 可含 `effort`、`task_budget`、`format` |
| `speed` | `'fast'`（条件） | fast mode 且未 cooldown 时 |

`create()` 调用时**额外**加入 `stream: true`（1824），并可选带 `headers: { 'x-client-request-id': clientRequestId }`（1828）。

### 5.2 `MessageParam` 的两种形态（`userMessageToMessageParam` / `assistantMessageToMessageParam`）

用户侧（588）：
```ts
// 字符串内容且需要缓存标记
{ role: 'user', content: [{ type: 'text', text, cache_control?: {type:'ephemeral', ttl?:'1h', scope?:'global'} }] }
// 数组内容且需要缓存标记：只在**最后一个**块上加 cache_control
{ role: 'user', content: blocks.map((b, i) => ({ ...b, ...(i === blocks.length - 1 && enablePromptCaching ? { cache_control: getCacheControl({querySource}) } : {}) })) }
// 不需要标记：克隆数组（注释：防止 insertCacheEditsBlock 的 splice 污染原消息）
{ role: 'user', content: Array.isArray(c) ? [...c] : c }
```
助手侧（633）：与用户侧同构，但最后一个块的 `cache_control` 需要额外排除 `thinking` / `redacted_thinking` /（feature('CONNECTOR_TEXT') 下）connector_text 块；不需要标记时**不克隆**（直接引用 `message.message.content`）。

`cache_control` 的形状由 `getCacheControl`（358）唯一决定，返回类型声明为 `{ type: 'ephemeral'; ttl?: '1h'; scope?: CacheScope }`；`CacheScope` 从 `src/utils/api.ts` 导入，实际取值在 `splitSysPromptPrefix` 里出现 `'org'` 与 `'global'` 两种，另有 `null` 表示「不挂标记」。

### 5.3 流式事件：`BetaRawMessageStreamEvent` 的消费契约

本树消费的 `part.type` 只有六种（`switch` 的 case 全集，实测 1980–2298）：`message_start`、`content_block_start`、`content_block_delta`、`content_block_stop`、`message_delta`、`message_stop`。每种的实际字段访问：

| `part.type` | 访问的字段 | 客户端动作 |
| --- | --- | --- |
| `message_start` | `part.message`（存为 `partialMessage`）、`part.message.usage`、`part.message.research`（ant） | 记 `ttftMs`、初版 usage |
| `content_block_start` | `part.index`、`part.content_block.type`、`part.content_block.name`（server_tool_use 时） | 建立/覆盖 `contentBlocks[index]`，text/thinking/tool_use 的内容字段置空串 |
| `content_block_delta` | `part.index`、`part.delta.type`、`part.delta.{partial_json,text,thinking,signature,connector_text}` | 字符串累加到对应块；类型不匹配时记 `tengu_streaming_error` 并抛错 |
| `content_block_stop` | `part.index` | 用 `partialMessage` + 该块构造 `AssistantMessage`，push + yield |
| `message_delta` | `part.usage`、`part.delta.stop_reason`、`part.research`（ant） | 更新 usage、回写最后一条消息、算钱、按 stop_reason 上报 |
| `message_stop` | （无） | 空操作 |

`content_block_delta` 的 delta 子类型全集（switch 的分支，2053–2170）：`citations_delta`（空操作，带 `// TODO: handle citations`）、`input_json_delta`、`text_delta`、`signature_delta`、`thinking_delta`，以及受 `feature('CONNECTOR_TEXT')` 控制的 `connector_text_delta`。

### 5.4 内部消息：`AssistantMessage` 的构造字面量

`content_block_stop` 处的构造（[`src/services/api/claude.ts:2191-2208`](../../../claude-code-main/src/services/api/claude.ts#L2191-L2208)）：
```ts
const m: AssistantMessage = {
  message: {
    ...partialMessage,                      // 来自 message_start 的 BetaMessage
    content: normalizeContentFromAPI([contentBlock] as BetaContentBlock[], tools, options.agentId),
  },
  requestId: streamRequestId ?? undefined,  // 来自 .withResponse() 的 result.request_id
  type: 'assistant',
  uuid: randomUUID(),
  timestamp: new Date().toISOString(),
  ...(process.env.USER_TYPE === 'ant' && research !== undefined && { research }),
  ...(advisorModel && { advisorModel }),
}
```
之后在 `message_delta` 处被**原地改写** `message.usage` 与 `message.stop_reason`（2245-2247），注释给出了必须原地改的原因（transcript 写队列持有引用）。

`SystemAPIErrorMessage`（重试期间 yield 给 UI）的构造在 `createSystemAPIErrorMessage`（[`src/utils/messages.ts:4585`](../../../claude-code-main/src/utils/messages.ts#L4585)），字段：`type:'system'`、`subtype:'api_error'`、`level:'error'`、`cause`、`error`（原始 `APIError`）、`retryInMs`、`retryAttempt`、`maxRetries`、`timestamp`、`uuid`。

`StreamEvent`（每条 part 都额外转发）的构造（2299-2303）：`{ type: 'stream_event', event: part, ...(part.type === 'message_start' ? { ttftMs } : undefined) }`。

**重要缺口**：`Message` / `AssistantMessage` / `UserMessage` / `StreamEvent` / `SystemAPIErrorMessage` 的**类型定义所在文件 `src/types/message.ts` 在本树中不存在**（见 §7）。树内对该模块的 181 条引用**全部是 `import type`、零值引用**，因此也不存在「运行时能反查到实现」的可能。上面这些结构是从**生产方的对象字面量**反推的，不是从类型声明读到的；消费方字段（如 `message.message.content`、`message.message.usage`）也是从读取点反推。

### 5.5 usage、配额与成本对象

- `NonNullableUsage` / `EMPTY_USAGE`（[`src/services/api/emptyUsage.ts:8`](../../../claude-code-main/src/services/api/emptyUsage.ts#L8)）：`input_tokens`、`cache_creation_input_tokens`、`cache_read_input_tokens`、`output_tokens`、`server_tool_use.{web_search_requests,web_fetch_requests}`、`service_tier`、`cache_creation.{ephemeral_1h_input_tokens,ephemeral_5m_input_tokens}`、`inference_geo`、`iterations`、`speed`。`feature('CACHED_MICROCOMPACT')` 下另可能有 `cache_deleted_input_tokens`（刻意不放进 `NonNullableUsage`，以便外部构建做死代码消除）。
- `ClaudeAILimits`（`src/services/claudeAiLimits.ts` 内定义并被 `rateLimitMessages.ts` / `errors.ts` 引用）：`status`（`allowed`/`allowed_warning`/`rejected`）、`unifiedRateLimitFallbackAvailable`、`isUsingOverage`、`resetsAt?`、`rateLimitType?`、`overageStatus?`、`overageResetsAt?`、`overageDisabledReason?`、`utilization?`。
- `Utilization` / `RateLimit` / `ExtraUsage`（[`src/services/api/usage.ts:12-31`](../../../claude-code-main/src/services/api/usage.ts#L12-L31)）：OAuth 用量端点的响应形状（`five_hour`/`seven_day`/`seven_day_opus`/`seven_day_sonnet`/`seven_day_oauth_apps`/`extra_usage`）。
- `ModelCosts`（[`src/utils/modelCost.ts:27`](../../../claude-code-main/src/utils/modelCost.ts#L27)）：`inputTokens`/`outputTokens`/`promptCacheReadTokens`/`promptCacheWriteTokens`/`webSearchRequests`，单价常量有 `COST_TIER_3_15`(36)、`COST_TIER_15_75`(45)、`COST_TIER_5_25`(54)、`COST_TIER_30_150`(63)、`COST_HAIKU_35`(72)、`COST_HAIKU_45`(81)。

## 6. 与其他流程的衔接

### 6.1 `H-LOOP-TO-API`（FLOW-03 → FLOW-12，direction: in）

- **from**：`src/query.ts` 的主循环 `while (attemptWithFallback)`（[`attemptWithFallback @ src/query.ts:654`](../../../claude-code-main/src/query.ts#L654)）在 try 块内构造 `deps.callModel({ messages, systemPrompt, thinkingConfig, tools, signal, options })`，其中 `options` 里包含 `model: currentModel`、`fallbackModel`、`onStreamingFallback`、`querySource`、`taskBudget`、`queryTracking` 等。
- **to**：[`queryModelWithStreaming @ src/services/api/claude.ts:752`](../../../claude-code-main/src/services/api/claude.ts#L752)。绑定关系在 [`callModel: queryModelWithStreaming @ src/query/deps.ts:35`](../../../claude-code-main/src/query/deps.ts#L35)（[`productionDeps @ src/query/deps.ts:33`](../../../claude-code-main/src/query/deps.ts#L33)）。
- 调用前主循环还设了一个检查点 [`queryCheckpoint('query_api_streaming_start') @ src/query.ts:658`](../../../claude-code-main/src/query.ts#L658)，返回后设 [`queryCheckpoint('query_api_streaming_end') @ src/query.ts:864`](../../../claude-code-main/src/query.ts#L864)。
- 本流程的 `options.querySource` 一路影响：529 是否重试（[`shouldRetry529 @ src/services/api/withRetry.ts:84`](../../../claude-code-main/src/services/api/withRetry.ts#L84) 的白名单）、1h TTL 是否启用（[`should1hCacheTTL @ src/services/api/claude.ts:393`](../../../claude-code-main/src/services/api/claude.ts#L393) 的 allowlist 前缀匹配）、缓存断点是否被跟踪（`TRACKED_SOURCE_PREFIXES`，最大 10 个源）、是否算 agentic（决定 advisor 与 beta 集合）、以及 `useCachedMC` 与 cache editing header 是否启用（要求 `querySource === 'repl_main_thread'`）。

### 6.2 `H-API-TO-LOOP`（FLOW-12 → FLOW-03，direction: out）

- **from**：`content_block_stop` 分支里 `newMessages.push(m)`（[`newMessages.push @ src/services/api/claude.ts:2209`](../../../claude-code-main/src/services/api/claude.ts#L2209)）紧跟 [`yield m @ src/services/api/claude.ts:2210`](../../../claude-code-main/src/services/api/claude.ts#L2210)；非流式兜底路径在同一语义位置也 `push` + `yield`（[`newMessages.push @ src/services/api/claude.ts:2592`](../../../claude-code-main/src/services/api/claude.ts#L2592) 与 [`newMessages.push @ src/services/api/claude.ts:2685`](../../../claude-code-main/src/services/api/claude.ts#L2685)）。
- **to**：`src/query.ts` 的 `for await (const message of deps.callModel({...}))`（[`deps.callModel @ src/query.ts:659`](../../../claude-code-main/src/query.ts#L659)）内，`if (message.type === 'assistant')`（[`message.type @ src/query.ts:826`](../../../claude-code-main/src/query.ts#L826)）成立时 `assistantMessages.push(message)`（[`assistantMessages.push @ src/query.ts:827`](../../../claude-code-main/src/query.ts#L827)）。
- 附带语义：本流程还会 yield 两类非 assistant 值——`SystemAPIErrorMessage`（重试/配额提示，消费方按 `type === 'system'` 另行处理）与 `{ type: 'stream_event', event, ttftMs? }`（增量转发，[`stream_event @ src/services/api/claude.ts:2300`](../../../claude-code-main/src/services/api/claude.ts#L2300)）。
- 反向信号（同属本 handoff 的语义，但方向是 upstream 控制）：`FallbackTriggeredError` 由 [`src/services/api/withRetry.ts:347`](../../../claude-code-main/src/services/api/withRetry.ts#L347) 抛出，在 [`src/query.ts:894`](../../../claude-code-main/src/query.ts#L894) 被捕获，[`currentModel = fallbackModel @ src/query.ts:896`](../../../claude-code-main/src/query.ts#L896)，并记 [`tengu_model_fallback_triggered @ src/query.ts:932`](../../../claude-code-main/src/query.ts#L932)。
- 主循环对「流式曾降级」有专门处理：`onStreamingFallback` 回调把 `streamingFallbackOccured` 置真，随后主循环为本轮已产生的 assistant 消息 yield `tombstone`（[`src/query.ts:719`](../../../claude-code-main/src/query.ts#L719) 附近）并记 `tengu_orphaned_messages_tombstoned`，注释理由是「这些部分消息（尤其 thinking 块）签名非法，重放会触发『thinking blocks cannot be modified』的 API 错误」。

### 6.3 与 FLOW-02 的边界（scope_out 但必须说明消费点）

本流程不获取凭据，只在两处**消费**结果：`getAnthropicClient` 内部的 `checkAndRefreshOAuthTokenIfNeeded()` 与 `configureApiKeyHeaders()`（[`src/services/api/client.ts:88`](../../../claude-code-main/src/services/api/client.ts#L88) 起），以及 `withRetry` 在 401 / OAuth 撤销时调 `handleOAuth401Error` 并重建 client（[`src/services/api/withRetry.ts:170`](../../../claude-code-main/src/services/api/withRetry.ts#L170) 起）。这些调用本身属于 FLOW-02 的实现细节，本文只标出「本流程依赖它们已完成」。

## 7. open_questions

1. **`src/types/message.ts` 在树内不存在**，但 180 个 `.ts/.tsx` 文件共 181 条 `import type` 语句从 `types/message.js`（或其相对/别名形式）引入 `Message` / `AssistantMessage` / `UserMessage` / `StreamEvent` / `SystemAPIErrorMessage` / `NormalizedMessage` 等类型，且**无任何值引用**。因此这些类型的**字段级定义不可读**，也不可能在运行时反查。第 5 节的结构全部从生产方对象字面量与消费方字段访问反推，未做外推。这可能是源码泄露时的裁剪，也可能另有原因；本树无法判定。
2. 同上，`StreamEvent` 是否只有 `{ type: 'stream_event'; event: BetaRawMessageStreamEvent; ttftMs?: number }` 一种形态，无法从类型确认。
3. `DEFAULT_MAX_RETRIES = 10` 与「每次退避最长 32s」组合的最坏重试耗时上界无法实测（本树不可运行）；且 `CLAUDE_CODE_MAX_RETRIES` 若被设成非数字，`parseInt` 会得到 `NaN`，循环条件 `attempt <= NaN + 1` 的行为在无运行时的情况下无法确证。
4. `withRetry` 的持久模式（`feature('UNATTENDED_RETRY')` 且 `CLAUDE_CODE_UNATTENDED_RETRY`）把 `attempt` 夹回 `maxRetries`，理论上使重试无限；但「无限重试在真实会话里是否会被外层 abort / 容器回收截断」取决于外部运行时，本树无证据。
5. `queryModelWithoutStreaming` 与 `executeNonStreamingRequest` 的语义边界：前者被注释称为「非流式」，但实际走 `stream: true` 的 `queryModel` 并把增量吃掉；真正的非流式请求只出现在兜底路径。这是否是命名遗留，无法从注释确认。
6. `calculateUSDCost` 在每次 `message_delta` 都用**累计 usage** 重算，而 `addToTotalSessionCost` 每次都把这笔累加进会话总额——若一条流出现多次 `message_delta`，会话成本可能被重复计入。代码里没有去重逻辑，也没有注释解释，无法判断这是预期行为还是缺陷；需要运行时（多次 message_delta 的实际出现次数）才能量化。
7. GrowthBook 动态配置的真实内容不可见：`tengu-off-switch`（off-switch 是否激活）、`tengu_prompt_cache_1h_config.allowlist`、`tengu_event_sampling_config`（逐事件采样率）、`tengu_disable_streaming_to_non_streaming_fallback`、`tengu_anti_distill_fake_tool_injection`、`tengu_disable_keepalive_on_econnreset`、`tengu_otk_slot_v1`、`tengu_tool_pear`、`tengu_fgts`、`tengu_otk_slot_v1` 等的服务端返回值本树都没有，只能读到读取点与默认值。
8. `feature('XXX')` 的编译期取值不可见。本文显式标注了以下位置受 flag 控制：`CACHED_MICROCOMPACT`（缓存编辑、`cache_deleted_input_tokens`）、`PROMPT_CACHE_BREAK_DETECTION`（`recordPromptState`/`checkResponseForCacheBreak`）、`CONNECTOR_TEXT`（`connector_text_delta` 与相关类型）、`TRANSCRIPT_CLASSIFIER`（AFK beta header）、`ANTI_DISTILLATION_CC`（`anti_distillation`）、`UNATTENDED_RETRY`（持久重试）、`BASH_CLASSIFIER`（529 白名单里的 `bash_classifier`）。这些分支在外部构建中可能整段不存在。
9. 遥测的 OTEL 导出目标、采样与批量参数由环境变量（`OTEL_*`、`ANT_OTEL_*`）与 `isAnalyticsDisabled` / `isTelemetryDisabled` 决定；`bootstrapTelemetry`（[`src/utils/telemetry/instrumentation.ts:87`](../../../claude-code-main/src/utils/telemetry/instrumentation.ts#L87)）只做默认值与 ant 前缀搬运，真正的 exporter 选择在后续函数里，本树未逐一展开。
10. Datadog 与 1P 两条 sink 的实际启用条件、以及 `firstPartyEventLoggingExporter` 的 proto 字段映射，本树只能读到「谁被 strip、谁被提升」的逻辑，读不到 schema 定义（`src/types/generated/events_mono/` 下只有目录名可见，具体 proto 生成物未逐文件核对）。
11. 错误文案与注释引用的外部编号（`GH #32920`、`#32742`、`#1513`、`#10883`、`#10789`、`#20031`、`inc-4029`、`inc-4258`、`PR #19823`、`#18143`、`#21729`、`#25424`、`ANT-344`、`go/taxonomy`、`go/…` 文档链接）指向本树之外的材料，无法打开核对，仅原样记录为注释内容。
12. `src/utils/telemetry/` 与 `src/services/analytics/` 各自的精确行数（契约写 4,044 与 4,040 行）与本文实测的 `cat` 总行数（两目录 + `services/api/` 合计 18,561 行）口径不同（是否含子目录、是否含 `.tsx`），未逐一复核，故本文未引用这两个数字作为结论。
13. `apiPreconnect` 的收益（100–200ms）来自代码注释，本树无法测量；且注释里「Bun fetch 全局共享 keep-alive 池」是运行时断言，无运行时证据。
14. `isMaxTokensCapEnabled`（[`src/services/api/claude.ts:3394`](../../../claude-code-main/src/services/api/claude.ts#L3394)）读 `tengu_otk_slot_v1` 决定是否把默认输出上限压到 `CAPPED_DEFAULT_MAX_TOKENS`；该常量的具体数值未在本文核对（常量定义在 `src/constants/` 下的另一文件，由 66 行的 import 引入），因此「默认 8k」这一注释结论未做二次验证。
