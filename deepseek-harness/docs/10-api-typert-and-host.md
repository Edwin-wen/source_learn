---
doc_id: FLOW-10
title: API/BFF、Typert 与 Web 宿主
owner: flow-api-host
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["WebServer 与客户端握手", "TypertGatewayService RPC 面", "packages/api 各控制器", "Typert 类型图生成/加载/运行时注册", "认证(token/desktop)", "静态资源与 boot 注入", "远程访问与设备/工作区模型", "桌面宿主边界"]
scope_out: ["浏览器侧 DOM 渲染(FLOW-11)", "控制器内部业务规则(归各自流程)"]
entry_anchor: "`TypertGatewayService @ packages/api/gateway/src/index.ts:220`"
exit_anchor: "`WebServer @ packages/host/webserver/src/index.ts:432`"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-LOG-TO-RPC"
    from: "Host 的 Session 控制器把日志投给浏览器"
    to: "`SessionController @ packages/api/session-controller/src/index.ts:82`"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-RPC-TO-CLIENT"
    from: "浏览器侧客户端模块完成 RPC 连接后渲染"
    to: "`ClientModuleRegistry @ packages/client/modules/src/index.ts:665`"
  - peer: FLOW-01
    direction: in
    anchor_id: "H-CMD-TO-PROFILE"
    from: "命令模式选定 profile"
    to: "`runProfile @ apps/cli/src/profile-boot.ts:281`"
unverifiable: ["运行时行为（本树无 node_modules、无构建产物，不可执行）"]
conflicts:
  - claim: "packages/bundle/web-app/cordis.patch.yml 的 connection 行注释称 “browser half is the fetch/SSE client”"
    evidence: "`RemoteStreamMuxClient @ packages/api/gateway/src/client/stream-client.ts:90` 与 `remoteStreamUrl @ packages/api/gateway/src/client/stream-client.ts:540` 证明流式通道是 WebSocket(/api/remote.mux)，一元调用是 HTTP POST；packages/api/gateway/src 与 packages/client/connection/src 内没有任何 EventSource / text/event-stream 客户端"
    resolution: "以代码为准：Web 传输 = HTTP POST（请求-响应）+ WebSocket mux（流）。仓库内唯一的 SSE 在 LLM provider 侧（packages/llm/llm-deepseek/src/sse.ts），与浏览器传输无关。"
open_questions:
  - "Q1: 为什么 $events/result 回退到一元 HTTP 而不复用 mux socket（无设计记录）"
  - "Q2: 无 __DSH_BOOT_READY__ 时启动是否静默跳过等待（第三种 carrier 的缺口）"
  - "Q3: 非 owner principal 在 shipped profile 中如何出现（仅 liveshare 实验包合并 share-viewer）"
  - "Q4: webserver/index-inject 的跨插件行顺序是否为契约（无测试/文档声明）"
  - "Q5: 桌面 injections 与 streamBaseUrl 的一致性由谁保证（Host 替换时的原子性）"
---

# API/BFF、Typert 与 Web 宿主

## 1. 一句话总览

浏览器永远不直接“调用 Host 上的函数”：它把 `{type:'client-request', rpcId, method, payload}` POST 到 `/api/<namespace>/<method>`，`ClientConnection` 的 `/api` 前缀路由把它桥接成 Fetch 请求，`TypertGatewayService` 用**编译期生成、运行时注册在 `ctx.typert.local` 的 `InvocationDescriptor`** 反查真实 Cordis Service 与方法，按 codec 校验参数、解析 lookup/Context 身份、做一次非 owner 的 `remoteAccess.decide`，最后 `Reflect.apply` 到活的业务方法上；流式方法不进这条 HTTP 路径，而是走 Gateway 独占的 `/api/remote.mux` WebSocket，用 `streamId` 复用一条物理连接；**全链路没有 SSE**。页面本身由 `WebServer` 的 fallback 资源渲染 `index.html`，并在同一个 `webserver/index-inject` 事件里收集所有插件贡献的注入行，把 `window.__DSH_BOOT__`（客户端入口图）与 `window.__DSH_BOOT_READY__`（就绪 deferred）写进文档。

## 2. 跨进程时序图

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant W as WebServer (host/webserver)
    participant G as TypertGateway (api/gateway)
    participant S as SessionController (api/session-controller)
    participant L as AgentLoop (core/agent-loop)

    Note over B,W: ① 页面获取（HTTP GET，请求-响应）
    B->>W: GET /  (Cookie / ?token=)
    W->>W: authorize(auth:'required') → bail 'webserver/authorize' → ConnectionAuthentication.authenticate
    W->>G: (无) —— 渲染阶段只触发 'webserver/index-inject'
    W-->>B: index.html 含 __DSH_BOOT__ / __DSH_ACCESS__ / __DSH_BOOT_READY__.resolve()

    Note over B,G: ② 一元 RPC（HTTP POST，请求-响应）
    B->>W: POST /api/session/prompt  {type:'client-request',rpcId,method,payload}
    W->>W: /api prefix route (auth:'required') → bridge() → createSharedFetchHandler
    W->>G: rpcFetchHandler → interceptor.matches('session/prompt') → dispatchRpc
    G->>G: prepareInvocation: resolveDescriptor(ctx.typert.local) → assertExactArguments → validateArguments(codec.parse) → remoteAccess.decide(non-owner)
    G->>S: Reflect.apply(prompt, ctx.extend({invocation}).get('sessionController'), args)
    S->>L: commands.prompt → Agent 收件箱
    L-->>S: （异步）turn 开始，append 'session/event'
    G-->>W: encodeRpcResult {ok:true,value} / rpcFailure
    W-->>B: {type:'server-response',rpcId,result}

    Note over B,L: ③ 流式通道（WebSocket /api/remote.mux，非 SSE）
    B->>W: GET /api/remote.mux  Upgrade (auth:'required')
    W->>G: webserver/upgrade → mux.handleUpgrade → bindPeer
    B->>G: {type:'open',streamId,endpoint:'session/follow',payload}
    G->>S: openStream → follow(request, signal)  (AsyncIterable)
    S-->>G: yield snapshot / event 帧
    G-->>B: {type:'item',streamId,value} … {type:'end',streamId}

    Note over B,L: ④ 转发型 Host 事件（同一条 WebSocket 的 $events 逻辑流）
    B->>G: {type:'open',streamId,endpoint:'$events',payload:{args:{}}}
    G-->>B: {type:'item',value:{type:'ready',clientId,host:{home}}}
    L-->>G: 'api-session/activity' 等 Cordis emit
    G-->>B: {type:'item',value:{type:'emit',event,args}}
```

**通道划分**：② 是 HTTP 请求-响应；③④ 共用一条 WebSocket，帧内以 `streamId` 复用；④ 里 Host 发起的 waterfall 需要浏览器作答时，答复走回 **HTTP** 的 `$events/result` 一元端点（`REMOTE_EVENT_RESULT_ENDPOINT`），不是同一条 socket。仓库内不存在把这两类混在一条 SSE 流上的实现。

## 3. 分阶段正文

### 3.1 WebServer：先绑定，后按 auth 策略准入

**做什么.** `WebServer` 在 `Service.init` 里就直接 `listen`，失败即 FAILED fiber；路由分 exact / prefix / upgrade / fallback 四张表，`register`、`registerUpgrade`、`registerFallback` 各自返回 disposer，重复注册抛错。每个匹配到的路由先算 `auth` 策略（`'anonymous' | 'required' | 'deny'`，或一个同步 selector），`deny` 直接 403 不进事件；其余策略 `bail('webserver/authorize')`，**首个决定胜出**；无监听者时 `anonymous` 放行、`required` 返回 503；`required` 且没有 peer 也返回 503；peer 已中止返回 401。放行后 handler 直接拿到 `PeerScope`，不再二次认证。

**代码锚点.** [`WebServer @ packages/host/webserver/src/index.ts:432`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L432)；[`WebRoute @ packages/host/webserver/src/index.ts:117`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L117)；[`WebAdmission @ packages/host/webserver/src/index.ts:111`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L111)；[`register @ packages/host/webserver/src/index.ts:520`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L520)；[`registerUpgrade @ packages/host/webserver/src/index.ts:535`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L535)；[`registerFallback @ packages/host/webserver/src/index.ts:552`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L552)；[`authorize @ packages/host/webserver/src/index.ts:784`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L784)；[`Service.init @ packages/host/webserver/src/index.ts:608`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L608)；[`webserver/request @ packages/host/webserver/src/index.ts:654`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L654)；[`webserver/upgrade @ packages/host/webserver/src/index.ts:731`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L731)。

**为什么这么设计.** WebServer 自己不做身份判断，只承认“策略 + 一个 bail 结果”，把凭据与来源判定交给 Connection（`webserver/authorize` 的监听者就是 `HostConnectionService` 的构造函数）。这也是「一个 Host 可以换认证 provider 而不换 HTTP 服务器」的结构前提；`docs/subsystems/web-server.md` 的 Routes 段与代码一致。通配地址在 Config 校验期就被拒绝，理由写在错误文案里（绑定所有接口等于把 RCE 暴露到网络）。

**常见误解.** “`auth: 'anonymous'` 就是完全不设防”。不成立：匿名路由只是**跳过凭据校验**，仍要过 `webserver/authorize` 的**来源策略**（loopback / bind IP / trustedHosts）。Connection 的 README 与 `isTrustedApiRequest` 的 Host 围栏说明了原因：明文 HTTP 下浏览器的图片/导航请求不带 Origin，只能靠 Host 头防 DNS rebinding。

### 3.2 页面渲染：结构化注入行 → `window.__DSH_BOOT__`

**做什么.** 唯一持有 fallback 座位的是 `frontend-static`：它按请求路径区分“索引请求（auth `required`）”与“普通静态资源（auth `anonymous`）”，索引请求走 `webServer.renderIndex(html, peer)`。`renderIndex` 先 `collectIndexInjections(peer)`（**一次** `emit('webserver/index-inject', table, peer)`，订阅者按激活顺序 push 行），再由 `renderIndexInjections` 按 `head`/`body` 分区渲染，并在 body 末尾追加 `READY_MARKUP`——一句 `(globalThis.__DSH_BOOT_READY__ ??= Promise.withResolvers()).resolve()`；最后才跑 `tapIndex` 的裸 HTML 变换。注入行是 6 种纯 JSON 可序列化的 kind（`global` / `script` / `script-src` / `script-preload` / `style` / `html`），因为**同一张表要喂两个渲染器**：服务端渲染成 HTML 文本，桌面/worker 形态在页面侧用 `applyIndexInjections` 逐行执行。

**代码锚点.** [`renderIndexInjections @ packages/host/webserver/src/injections.ts:96`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L96)；[`READY_MARKUP @ packages/host/webserver/src/injections.ts:86`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L86)；[`IndexInjection @ packages/host/webserver/src/injections.ts:15`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L15)；[`collectIndexInjections @ packages/host/webserver/src/index.ts:854`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L854)；[`renderIndex @ packages/host/webserver/src/index.ts:867`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L867)；[`apply @ packages/host/frontend-static/src/index.ts:130`](../../../deepseek-harness/packages/host/frontend-static/src/index.ts#L130)；[`registerFallback @ packages/host/frontend-static/src/index.ts:133`](../../../deepseek-harness/packages/host/frontend-static/src/index.ts#L133)；[`bootInjections @ packages/client/modules/src/index.ts:621`](../../../deepseek-harness/packages/client/modules/src/index.ts#L621)；[`__DSH_BOOT__ @ packages/client/modules/src/index.ts:654`](../../../deepseek-harness/packages/client/modules/src/index.ts#L654)；[`index-inject @ packages/client/modules/src/index.ts:737`](../../../deepseek-harness/packages/client/modules/src/index.ts#L737)；[`applyIndexInjections @ packages/client/web/src/apply-injections.ts:18`](../../../deepseek-harness/packages/client/web/src/apply-injections.ts#L18)。

**谁往表里写.** `ClientModuleRegistry` 写启动协议行 + `__DSH_BOOT__` 图；`RemoteAccessService` 写 `__DSH_REMOTE_ACCESS__`（该 Peer 的权限基线）；主题、目录选择器、账号设置各自写自己的行。客户端启动序列（`AppWebEntry`）先 `await __DSH_BOOT_READY__?.promise`，再拿 `__ModuleLoader__` 与 `__DSH_BOOT__` 建模块系统，激活后交给 `mountClient`。

**为什么这么设计.** 行是“纯数据”而不是字符串拼接，注释里给了硬理由：同一张表要同时支持“服务端渲染”和“无 HTML 的 worker/桌面页面”；`global` 行还强制把 JSON 里的 `<` 转成 `\u003c`，避免注入值提前闭合 `<script>`。`ClientModuleRegistry.graphFor(principal)` 说明表是**按 Peer 现场生成**的：owner 拿到配置值，其他 Peer 只拿到各行的 schema 默认值。

**常见误解.** “`__DSH_BOOT__` 是编译产物里的静态 manifest”。不是：它是每次索引请求时由活着的插件表**现算**的入口图（含 `rev` 与分包 URL），所以 HMR 重载后同一个 URL 的图会变；`bootInjections` 里还带着一段内联的 `__ModuleLoader__` 队列脚本，用来在 Cordis 存在之前接住 bootstrap 包。

### 3.3 一个前端方法调用如何变成 Host 上的 JS 调用（必答 1）

调用链是 8 步，每步的失败都是**具名错误码**，不是笼统 500：

1. **Client 侧具名对象，不是 Proxy.** `ctx.remote.session.prompt(...)` 里的 `session` 是一个 Cordis 子 Service（key 为 `remote.session`），方法是在 `installDirect`/`installScoped` 时用 `Object.defineProperty` 装上的 getter（`RemoteNamespaceService`）；参数个数先按 descriptor 校验（含可选尾参 `AbortSignal`）。
2. **组信封并 POST.** `createWebConnectionRpc().call('/api', endpoint, {args})` 生成 `rpcId`，`POST` 到 `api/<endpoint>`，`content-type: application/json`；响应必须是 `{type:'server-response', rpcId, result}`，`rpcId` 不匹配直接抛错（防串包）。二进制结果走 `multipart/form-data`，`metadata` 部分是信封，其余 part 按 `path` 还原成 `ArrayBuffer` 视图。
3. **WebServer 准入 + 桥接.** `/api` 是 Connection 注册的 prefix 路由，`auth:'required'`；`bridge()` 负责 node:http ↔ Fetch 转换、请求体上限（默认 300 MiB）、背压与断连取消。
4. **共享 handler 选路.** `createSharedFetchHandler('/api')` 先查精确 Fetch 路由（**只有 owner 能进**，因为它们绕过 Gateway 访问检查），再查 Gateway 注册的 interceptor；`endpointFromPath` 做 `[A-Za-z0-9_$.-]` 段校验。
5. **Gateway 认领与分发.** `claimsEndpoint` 只认 `ns/method` 两段式，且必须命中 `ctx.typert.local.get(endpoint)` 或 `hasSeen(endpoint)` 或 SRC 声明集合；`dispatchRpc` 对 `$events/result` 特判，其余进 `invokeRpc`。
6. **解析 descriptor（严格优先，SRC 兜底）.** `resolveDescriptor`：`ctx.typert.local.get(endpoint)` 命中则用生成的 `InvocationDescriptor`；若 `hasSeen` 为真但定义已被撤下，**直接失败**（`gateway/definition-unavailable`，禁止降级到 SRC）；只有从未见过的 endpoint 才走 `resolveSrcDescriptor`（扫描 `ctx.reflect.props` 里带 `typertRemote` 绑定的 Service，用 `remoteMethods` 读装饰器 marker，多命中即 `gateway/ambiguous-endpoint`）。
7. **参数与身份校验.** `assertExactArguments` 要求 `args` 的键集**恰好等于** descriptor 的 wire 字段（`context` 接收者还要加它的 wire 字段），多一个少一个都 `gateway/arguments-invalid`；`validateArguments` 对每个 json 参数跑 `decode` → strict codec 的 `codec.create().parse(value)` + JSON 安全断言，失败为 `gateway/input-invalid`。**类型图校验就发生在这一步**（见 3.6）。lookup/Context 身份保留 wire 值，等到访问检查之后才 `provider.resolve()`。
8. **访问检查 → 接收者 → 调用.** 非 owner 先 `callResources(...)` 收集资源再 `remoteAccess.decide(...)`，拒绝抛 `remote-access/denied`（details 带 `{action, reason}`）；`resolveReceiverContext` 取 Context 并校验 provider 与 descriptor 的 wire/wireTypeSymbol 一致；`resolveParameter` 逐个解析 lookup；`methodSignal` 合成取消信号；最后用 `receiverContext.extend({ invocation })` 拿到**绑定本次调用的 Service 视图**，`Reflect.apply(method, receiver, args)`。

**代码锚点.** [`$mount @ packages/api/gateway/src/client/index.ts:216`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L216)；[`ClientRemoteService @ packages/api/gateway/src/client/index.ts:146`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L146)；[`invoke @ packages/api/gateway/src/client/index.ts:446`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L446)；[`RemoteNamespaceService @ packages/api/gateway/src/client/index.ts:640`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L640)；[`installDirect @ packages/api/gateway/src/client/index.ts:674`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L674)；[`createWebConnectionRpc @ packages/client/connection/src/client/rpc.ts:31`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L31)；[`call @ packages/client/connection/src/client/rpc.ts:34`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L34)；[`bridge @ packages/client/connection/src/http-bridge.ts:37`](../../../deepseek-harness/packages/client/connection/src/http-bridge.ts#L37)；[`createSharedFetchHandler @ packages/client/connection/src/rpc-host.ts:143`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L143)；[`rpcFetchHandler @ packages/client/connection/src/rpc-host.ts:237`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L237)；[`route @ packages/client/connection/src/index.ts:125`](../../../deepseek-harness/packages/client/connection/src/index.ts#L125)；[`dispatchRpc @ packages/api/gateway/src/index.ts:468`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L468)；[`claimsEndpoint @ packages/api/gateway/src/index.ts:357`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L357)；[`resolveDescriptor @ packages/api/gateway/src/index.ts:855`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L855)；[`resolveSrcDescriptor @ packages/api/gateway/src/index.ts:868`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L868)；[`assertExactArguments @ packages/api/gateway/src/index.ts:1607`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1607)；[`validateArguments @ packages/api/gateway/src/index.ts:1642`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1642)；[`decode @ packages/api/gateway/src/index.ts:1657`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1657)；[`prepareInvocation @ packages/api/gateway/src/index.ts:770`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L770)；[`invokeRpc @ packages/api/gateway/src/index.ts:748`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L748)；[`invokePrepared @ packages/api/gateway/src/index.ts:405`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L405)；[`encodeRpcResult @ packages/api/gateway/src/index.ts:1100`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1100)；[`callResources @ packages/api/gateway/src/access.ts:40`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L40)；[`GatewayInvocation @ packages/api/gateway/src/index.ts:1435`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1435)。

**为什么这么设计.** 设计记录 `.agents/notes/implemented/architecture/2026-08-02-typert-remote-method-calls.md` 把它拆成「业务包只声明可远程的方法 / 生成器产出描述符 / Gateway 消费描述符」三段，并明确“descriptor 不上线，只在本进程”；`docs/api-gateway.md` 的 Programming model 与 `packages/api/gateway/README.md` 的 Host service 一节记录的正是上面这条顺序。**访问先于 lookup 解析**有可验证的动机注释：“Access precedes lookup resolution, so a refused call activates nothing”。

**常见误解.** ① “`ctx.remote.x` 是 JS Proxy 转发任意属性”。不成立：方法集在 mount 时就固定，未生成的 endpoint 在 Client 根本没属性，在 Host 也会 `gateway/invocation-unavailable`。② “Gateway 会把未知字段透传给业务方法”。不成立：strict codec 的 parse 会**丢掉未声明字段**（`docs/api-gateway.md` 明说），且 `assertExactArguments` 连字段名集合都要逐个相等。③ “有 SRC 就意味着任何方法都能调”。不成立：SRC 只覆盖“从未有过严格定义”的 endpoint，且非 lookup 参数只做 JSON 安全校验、不做结构恢复。

### 3.4 流式事件走哪条通道（必答 2）

**做什么.** 所有 `@Remote({ mode: 'stream' })` 方法走 Gateway 独占的 `/api/remote.mux` **WebSocket**：`RemoteStreamMuxServer` 以 `noServer: true` 接管 upgrade（upgrade 路由 `auth:'required'`），每个物理 socket 由一个 `RemoteStreamMuxConnection` 管理多条逻辑流。协议只有 4 种客户端帧和 3 种服务端帧：客户端 `open{streamId,endpoint,payload}` / `item` / `end`（半关 uplink）/ `cancel`；服务端 `item` / `error` / `end`。`streamId` 重复 `open` 是唯一会关 socket 的协议违规（1008）。心跳 2s，连续 2 次未活跃即终止；uplink 有 per-stream 字节上限（默认 256 KiB，超限 `gateway/uplink-overflow`），downlink 有 per-connection 待写上限（默认 1 MiB），超限时**暂停读源**而不是无限缓冲。

**流与请求-响应的区别是“载体”而不是“协议变体”.** 一元调用是 HTTP POST + `{ok:false,error}` 信封；流是 WebSocket 帧 + `{type:'error', streamId, error:{code,message,details}}`。两者共用同一套 `RemoteError` 词表（`remoteErrorOf`），所以同一个业务错误码在两条通道上是同一个字符串。Host 侧 `openStream` 会检查 descriptor 的 `mode`：用流载体打开一元方法、或用一元通道调用流方法，都返回 `gateway/signature-invalid`。

**转发型 Host 事件复用同一条 socket.** `$events` 是 Gateway 自己认领的**内部流**（`REMOTE_EVENT_STREAM_ENDPOINT`），payload 必须是空 `args`；开流后先发一帧 `{type:'ready', clientId, host:{home}}`（Connection 侧把它当作“本代连接成立”的信号），随后是 `emit`、`waterfall`、`cancel` 三种下推帧。`waterfall` 需要浏览器作答，答复**走回 HTTP**：`rpc.call('/api', '$events/result', {args: result})`。非 owner 的 Peer 只收被访问策略放行的 `emit`（`eventResources` 算不出合法资源就整条丢弃，不裁剪 payload），且只有 owner 流能answer waterfall。

**代码锚点.** [`RemoteStreamMuxServer @ packages/api/gateway/src/stream-server.ts:57`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L57)；[`handleUpgrade @ packages/api/gateway/src/stream-server.ts:98`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L98)；[`RemoteStreamMuxConnection @ packages/api/gateway/src/stream-server.ts:170`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L170)；[`receive @ packages/api/gateway/src/stream-server.ts:228`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L228)；[`send @ packages/api/gateway/src/stream-server.ts:358`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L358)；[`REMOTE_STREAM_MUX_PATH @ packages/api/gateway/src/stream-protocol.ts:8`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L8)；[`REMOTE_EVENT_STREAM_ENDPOINT @ packages/api/gateway/src/stream-protocol.ts:11`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L11)；[`REMOTE_EVENT_RESULT_ENDPOINT @ packages/api/gateway/src/stream-protocol.ts:14`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L14)；[`RemoteStreamClientMessage @ packages/api/gateway/src/stream-protocol.ts:236`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L236)；[`RemoteStreamServerMessage @ packages/api/gateway/src/stream-protocol.ts:255`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L255)；[`parseRemoteStreamClientMessage @ packages/api/gateway/src/stream-protocol.ts:265`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L265)；[`openWireStream @ packages/api/gateway/src/index.ts:502`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L502)；[`openStream @ packages/api/gateway/src/index.ts:438`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L438)；[`registerRemoteEvents @ packages/api/gateway/src/index.ts:329`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L329)；[`hasLiveClient @ packages/api/gateway/src/index.ts:308`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L308)；[`eventResources @ packages/api/gateway/src/access.ts:93`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L93)；[`RemoteStreamMuxClient @ packages/api/gateway/src/client/stream-client.ts:90`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L90)；[`remoteStreamUrl @ packages/api/gateway/src/client/stream-client.ts:540`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L540)；[`answer @ packages/api/gateway/src/client/remote-events.ts:187`](../../../deepseek-harness/packages/api/gateway/src/client/remote-events.ts#L187)；[`RemoteStreamHandle @ packages/typert/protocol/src/types.ts:160`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L160)；[`uplink @ packages/typert/protocol/src/types.ts:523`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L523)；[`UplinkDecoder @ packages/api/gateway/src/index.ts:1355`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1355)。

**为什么这么设计.** 一元调用可以靠 HTTP 状态机拿重试、鉴权、背压；而“一条逻辑流里既有下行 item 又有上行 item，还要半关”用 HTTP 表达会变成 chunked 双向流，Node 与浏览器都不好用。把流集中到一条 socket 上复用，代价是要自己做心跳、上行窗口与连接级背压——所以 Gateway Config 暴露了 `websocketHeartbeatIntervalMs` / `streamInboxBytes` / `streamOutboxBytes` / `websocketCompression` 四个可调项（都属于“部署相关”，符合仓库“不许硬编码 tunable”的规则）。

**常见误解.** ① “Session 事件是 SSE”。不成立，见 frontmatter 的 conflicts：`follow` / `control` / `observeEvent` 都是 `mode:'stream'` 的 Remote 方法，走 WebSocket。② “uplink 是 RPC 参数的一部分”。不成立：`uplink` 是 descriptor 的独立字段，方法通过 `this.ctx.invocation.uplink()` 取，且**只能取一次**；它从不进入 `args`。③ “流断开等于业务失败”。不成立：Client 侧 `gateway/carrier-lost` 是**本地**生成的可重试错误码，Host 返回的 `RemoteError` 即使同码也不重试——用 `remoteErrorOf` 区分，而不是类身份。

### 3.5 认证发生在哪一层（必答 4）

认证是**两层**，且顺序固定：

- **第一层：来源围栏（无身份）.** `HostConnectionService` 构造时挂 `webserver/authorize` 监听：先 `isTrustedApiRequest`（Host 头必须 loopback / 等于 bind IP / 命中 `trustedHosts`；`sec-fetch-site: cross-site` 拒绝；带 Origin 时必须同源），不通过就 403；`policy === 'anonymous'` 直接 allow；否则 `ConnectionAuthentication.authenticate(facts)`。
- **第二层：凭据校验（产生身份）.** `ConnectionAuthentication` 按注册顺序询问 provider，**第一个返回活 Peer 的胜出**；全失败返回 401，任一 provider 抛错且无成功则 503。Peer 的 `principal` 在创建时就固定，`Peer.dispose()` 通过 `AbortSignal` 让后续调用 `gateway/peer-disposed`。

**token 形态（默认 Web 部署）.** `BrowserAuth` 持有**进程级 launch token**：`GET /?token=…`（恰好一个 token、GET、authority 匹配）校验通过后铸一个签名 cookie（`dsh-auth-<sha256(authority)>`，payload 带 version/issuedAt/secret），之后靠 cookie 认证；`authorizeIndex` 在 `webserver/request` waterfall 上处理根路径的 token 交换。API 调用者另有 `/connect?token=…&interactions=answer|none`：校验 token → 建一个独立 API Peer → 302 到 mux 并下发 API cookie；`webserver/upgrade` 监听器为 `/api/remote.mux` 做**单 socket 归属**（重复接入 409），socket 关闭时**先撤销 cookie 再异步 dispose Peer**。`webserver/entry-url` 让 Token 插件把自己的签名 URL 贡献给启动打印。

**桌面形态.** 凭据不经过浏览器 cookie jar：Electron 主进程通过**私有 IPC** 把 43 字节 base64url secret 交给 Host 子进程（`receiveDesktopSecret` 校验长度与 base64url 往返），`host-authentication-desktop` 注册一个 provider，只认 cookie `dsh-desktop-session`，并用 `timingSafeEqual` 比较。Host 启动后用该 secret 自证一次（`authenticate({headers:{cookie:…}})`），确保 provider 真的接受它，再把 URL 与注入行报给 Electron。

**本地回环 vs 远程访问.** 绑定地址是**具体 IP 字面量**，通配地址在 Config 与 CLI 两处都被拒绝；loopback 绑定只服务本机，非 loopback 绑定（或 `--public-url` + `--trusted-host`）才对外。远程浏览器不是“另一个 owner”，而是先经 `remote-connection` 的匿名登录页：QR 一次性票据（`?login=qr`，凭据放 URL fragment，POST 同源兑换）或 owner 在设置里审批的 **pairing 请求**，兑换成功后由 `RemoteBrowserAuth` 铸造**独立的 Remote cookie**；`trustedHosts` 只影响来源围栏，不授予任何身份。`isLoopback` 在客户端还有一个额外来源：`__DSH_TRANSPORT__.ownsHost`（桌面页面自持 Host 时为 true）。

**代码锚点.** [`ConnectionAuthentication @ packages/client/connection/src/authentication.ts:7`](../../../deepseek-harness/packages/client/connection/src/authentication.ts#L7)；[`authenticate @ packages/client/connection/src/authentication.ts:41`](../../../deepseek-harness/packages/client/connection/src/authentication.ts#L41)；[`HostConnectionService @ packages/client/connection/src/rpc-host.ts:58`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L58)；[`webserver/authorize @ packages/client/connection/src/rpc-host.ts:87`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L87)；[`isTrustedApiRequest @ packages/client/connection/src/api-request-trust.ts:121`](../../../deepseek-harness/packages/client/connection/src/api-request-trust.ts#L121)；[`BrowserAuth @ packages/host/authentication-token/src/browser-auth.ts:261`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L261)；[`authenticatedUrl @ packages/host/authentication-token/src/browser-auth.ts:299`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L299)；[`authorizeIndex @ packages/host/authentication-token/src/browser-auth.ts:321`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L321)；[`isAuthenticated @ packages/host/authentication-token/src/browser-auth.ts:417`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L417)；[`authenticateApi @ packages/host/authentication-token/src/browser-auth.ts:427`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L427)；[`apply @ packages/host/authentication-token/src/index.ts:31`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L31)；[`register @ packages/host/authentication-token/src/index.ts:35`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L35)；[`CONNECT_PATH @ packages/host/authentication-token/src/index.ts:62`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L62)；[`webserver/upgrade @ packages/host/authentication-token/src/index.ts:79`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L79)；[`webserver/entry-url @ packages/host/authentication-token/src/index.ts:152`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L152)；[`CONNECT_PATH @ packages/client/connection/src/connect-protocol.ts:7`](../../../deepseek-harness/packages/client/connection/src/connect-protocol.ts#L7)；[`apply @ packages/host/authentication-desktop/src/index.ts:23`](../../../deepseek-harness/packages/host/authentication-desktop/src/index.ts#L23)；[`register @ packages/host/authentication-desktop/src/index.ts:26`](../../../deepseek-harness/packages/host/authentication-desktop/src/index.ts#L26)；[`receiveDesktopSecret @ apps/desktop-host/src/authentication.ts:33`](../../../deepseek-harness/apps/desktop-host/src/authentication.ts#L33)；[`RemoteConnection @ packages/client/remote-connection/src/index.ts:60`](../../../deepseek-harness/packages/client/remote-connection/src/index.ts#L60)；[`RemoteBrowserAuth @ packages/client/remote-connection/src/remote-auth.ts:132`](../../../deepseek-harness/packages/client/remote-connection/src/remote-auth.ts#L132)；[`handleLogin @ packages/client/remote-connection/src/host-route.ts:38`](../../../deepseek-harness/packages/client/remote-connection/src/host-route.ts#L38)；[`isQrLogin @ packages/client/remote-connection/src/host-route.ts:25`](../../../deepseek-harness/packages/client/remote-connection/src/host-route.ts#L25)；[`registerPairingRoutes @ packages/client/remote-connection/src/pairing-routes.ts:26`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-routes.ts#L26)；[`PairingRequests @ packages/client/remote-connection/src/pairing-requests.ts:36`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L36)。

**为什么这么设计.** 把“来源”和“身份”分开，是因为两者威胁不同：来源围栏防 DNS rebinding 与跨站请求（这类请求可能带合法 cookie），凭据校验才回答“你是谁”。Token 用**进程级 launch token** 而不是持久密钥，意味着 Host 重启后旧链接失效（README 的文案也这么警告）；桌面用 IPC 私有 secret 而不是 cookie，是为了让凭据从不进入浏览器的 cookie jar。

**常见误解.** ① “`trustedHosts` 是授权名单”。不是，它只放宽 Host/Origin 围栏；身份仍由 provider 决定。② “匿名路由不受来源策略约束”。Connection README 明确：匿名路由跳过凭据校验但仍过来源检查，未受信来源连静态资源都拿 403。③ “一个 Peer 可以复用给多个连接”。不成立：`/api/remote.mux` 对 API Peer 强制单 socket，第二个接入直接 409。

### 3.6 Typert 的“类型图”是编译期的，运行时只有描述符（必答 5）

**编译期：类型图 → descriptor + codec + schema 工厂.** 生成器以 Host 聚合 `ts.Program` 为唯一种子，先产出编译器无关的 `TypeGraph` / `FaceModel` 模型，再由 `FaceGraphEmitter` 与 `TypeGraphRenderer` 渲染成 JS + d.ts。产物**写进各包自己的 `lib/`**，不是源码目录：

| 文件 | 消费者 | 内容 |
|---|---|---|
| `lib/typert.host.js` | Host Loader | `TYPERT` manifest：package/face、`schemas`（name + `create()` 工厂）、`invocations`（getter，来自 `createTypertRemoteInfo(...).descriptors`）、`model` |
| `lib/typert.host.d.ts` | Host 类型系统 | Host face 声明 |
| `lib/typert.remote-client.js` | `api-remotes` | 可 mount 的 `TypertRemoteContribution`（严格 descriptor + 运行时 codec） |
| `lib/typert.remote-client.d.ts` / `.d.ts.map` | Client 类型系统 / 编辑器 | `TypertRemoteNamespaceMap` / `TypertRemoteScopeMap` 声明合并，映射回 Host 源方法 |

写入由 `writePackageArtifacts` 统一负责（tsdown 插件与独立脚本 `scripts/generate-typert.ts` 共用同一写入器，保证同一次 pass 字节一致）；当某 Host 产物不再含 Remote 方法时，它会**删掉**上一轮的 `typert.remote-client.*`，避免陈旧投影。

**运行时：注册，不分析.** `typert-loader` 在 Loader entry 挂载时解析该 entry 的 `package.json`，若声明了 `exports["./typert"]` 就 `import()` 该模块，用 `validateTypertManifest` 校验 `TYPERT`（package 必须自洽、`face` 必须是 `host`、`schemas` 必须是带 `create()` 的对象数组、`invocations` 形状逐项检查），然后 `ctx.typert.register(manifest)`。注册是**原子 effect**：`TypertRegistry.register` 校验完 package-face/schema/invocation id/endpoint 后一次性 commit，卸载时整批 withdraw；`DescriptorStore` 还保留 `history`，所以 `hasSeen(endpoint)` 能在定义被撤下后仍然为真——这正是 Gateway 拒绝 SRC 降级的依据。

**类型图在哪一步被“校验”.** 严格说是**两次、且都不在 Gateway 里读图**：① 构建期，生成器把 `TypeGraph` 节点编译成 zod schema 工厂（`codec.create()`）；② 运行时，Gateway 的 `validateArguments → decode` 调用 `codec.create().parse(value)`，parse 失败即 `gateway/input-invalid`。Gateway 只持有 `InvocationDescriptor` 这一层，`TypeGraph` 在运行时**不存在**。同理，Client 侧 `requireStrictInputs` 要求每个参数的 codec 必须是 `mode:'strict'`，SRC 描述符根本进不了 Client 的 mount。

**代码锚点.** [`TypeGraph @ packages/typert/generator/src/model.ts:440`](../../../deepseek-harness/packages/typert/generator/src/model.ts#L440)；[`FaceModel @ packages/typert/generator/src/model.ts:183`](../../../deepseek-harness/packages/typert/generator/src/model.ts#L183)；[`WorkspaceAnalyzer @ packages/typert/generator/src/analyzer.ts:330`](../../../deepseek-harness/packages/typert/generator/src/analyzer.ts#L330)；[`WorkspaceTypertGenerator @ packages/typert/generator/src/workspace.ts:39`](../../../deepseek-harness/packages/typert/generator/src/workspace.ts#L39)；[`TypeGraphRenderer @ packages/typert/generator/src/renderer.ts:26`](../../../deepseek-harness/packages/typert/generator/src/renderer.ts#L26)；[`TYPERT @ packages/typert/generator/src/emitter.ts:205`](../../../deepseek-harness/packages/typert/generator/src/emitter.ts#L205)；[`invocations @ packages/typert/generator/src/emitter.ts:213`](../../../deepseek-harness/packages/typert/generator/src/emitter.ts#L213)；[`writePackageArtifacts @ packages/typert/generator/src/artifact-files.ts:29`](../../../deepseek-harness/packages/typert/generator/src/artifact-files.ts#L29)；[`writeWorkspaceArtifacts @ packages/typert/generator/src/artifact-files.ts:57`](../../../deepseek-harness/packages/typert/generator/src/artifact-files.ts#L57)；[`TYPERT_HOST_EXPORT @ packages/typert/loader/src/index.ts:40`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L40)；[`validateTypertManifest @ packages/typert/loader/src/index.ts:90`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L90)；[`apply @ packages/typert/loader/src/index.ts:330`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L330)；[`ctx.typert.register @ packages/typert/loader/src/index.ts:448`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L448)；[`TypertRegistry @ packages/typert/registry/src/service.ts:508`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L508)；[`register @ packages/typert/registry/src/service.ts:568`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L568)；[`local @ packages/typert/registry/src/service.ts:531`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L531)；[`hasSeen @ packages/typert/registry/src/service.ts:173`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L173)；[`InvocationDescriptor @ packages/typert/protocol/src/types.ts:389`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L389)；[`createTypertRemoteInfo @ packages/typert/protocol/src/remote-info.ts:28`](../../../deepseek-harness/packages/typert/protocol/src/remote-info.ts#L28)；[`bindTypertRemote @ packages/typert/protocol/src/index.ts:236`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L236)；[`TypertRemoteService @ packages/typert/protocol/src/index.ts:250`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L250)；[`remoteMethods @ packages/typert/protocol/src/index.ts:404`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L404)；[`RemoteMethodMarker @ packages/typert/protocol/src/index.ts:129`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L129)。

**为什么这么设计.** `.agents/notes/implemented/architecture/2026-07-27-compiler-independent-typert-model.md` 的核心主张就是“让 emitter 消费一个不含编译器对象的模型”，从而同一次分析能产出 Host 与 Client 两个独立 `ts.Program` 的产物；`docs/api-gateway.md` 的 Strict generation pipeline 记录了同样的文件表与消费方。业务包因此**只写一个 `@Remote`**，不需要维护中央路由表、参数转换表与 client stub。

**常见误解.** ① “运行时靠反射读 TypeScript 类型”。不成立：`remoteMethods` 只读装饰器写在原型上的 descriptor（`@deepseek-ai/dsh-typert-protocol/remote-methods`），不碰类型信息；SRC 模式连这个都不用，只按 JS 形参数名推 wire 名。② “`typert.host.js` 是给人看的文档”。它是**可执行注册值**（schema 工厂与 codec 都是函数）。③ “生成物在源码里”。不成立：一律在 `lib/`，且 `scripts/generate-typert.ts` 用 `rejectBuildOutputs: true` 强制这趟 pass 只读源码。

### 3.7 远程访问与设备/工作区模型

**做什么（访问控制）.** `RemoteAccessService` 为每个**非 owner** principal kind 保存一份策略（`registerPolicy`，同一 kind 重复注册抛错）。`decide({principal, action, resources, args})` 的规则是：owner 与 `remoteAccess/follow` 恒 allow；否则要求**每一个**列出的 resource 上，存在某条 binding 命中该 resource、其 role 的 `actions` 含该 action、且 condition 缺省或放行。资源解析顺序（`callResources`）有明确优先级：方法的 `@Remote({resources})` reader > lookup 参数 provider 声明的 kind + Context 身份 > `typert.resources` 注册的默认字段/解析器；**reader 抛错、返回空数组、id 非非空字符串**都判 `invalid`，直接拒绝而不去问策略。列表类方法在方法体内用 `this.ctx.remoteAccess.allows(resource)` 逐项过滤（从 `ctx.invocation` 读回调用上下文）。页面首帧的基线通过 `__DSH_REMOTE_ACCESS__` 注入，之后由 `follow()` 流增量推送。

**做什么（工作区）.** `WorkspaceController` 是 `ctx.remote.workspace` 的宿主，构造时 `super(ctx, 'workspaceController', { namespace: 'workspace' })`，并注册资源 kind：`ctx.typert.resources.register('workspace', { field: 'workspaceId' })`（默认字段法）。Session 侧对应 `ctx.typert.resources.register('session', { resolve: resolveSessionResource })`（解析器法）——两种默认来源在同一个仓库里都有实例，正好说明 `callResources` 为什么要有两条路径。

**做什么（“设备”）.** 仓库里**没有设备注册表**：不存在 `devices` 表、`deviceId` 列或设备 CRUD 服务。实际存在的“设备”语义只有两处：① `PairingRequests`——**进程内**、有上限（`maxRequests` 默认 32）、带 TTL（默认 300 s）的待审批请求池，owner 对比显示码后 `decide(allow|deny)`，批准后下发 Remote cookie；② cookie 本身——`cookieMaxAgeDays` 默认 30 天，是唯一的“跨重启设备记忆”。换言之，一个“设备”= 一张有效 cookie + 每次认证新建的 Peer，没有可枚举的设备实体。

**代码锚点.** [`RemoteAccessService @ packages/api/remote-access/src/index.ts:125`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L125)；[`decide @ packages/api/remote-access/src/index.ts:199`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L199)；[`allows @ packages/api/remote-access/src/index.ts:235`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L235)；[`REMOTE_ACCESS_SNAPSHOT_KEY @ packages/api/remote-access/src/snapshot.ts:8`](../../../deepseek-harness/packages/api/remote-access/src/snapshot.ts#L8)；[`callResources @ packages/api/gateway/src/access.ts:40`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L40)；[`eventResources @ packages/api/gateway/src/access.ts:93`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L93)；[`PrincipalMap @ packages/typert/protocol/src/types.ts:455`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L455)；[`WorkspaceController @ packages/api/workspace-controller/src/index.ts:57`](../../../deepseek-harness/packages/api/workspace-controller/src/index.ts#L57)；[`register @ packages/api/workspace-controller/src/index.ts:75`](../../../deepseek-harness/packages/api/workspace-controller/src/index.ts#L75)；[`register @ packages/api/session-controller/src/index.ts:125`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L125)；[`PairingRequests @ packages/client/remote-connection/src/pairing-requests.ts:36`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L36)；[`PairingRequests.create @ packages/client/remote-connection/src/pairing-requests.ts:51`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L51)；[`PairingRequests.decide @ packages/client/remote-connection/src/pairing-requests.ts:92`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L92)。

**为什么这么设计.** 权限判定放在资源粒度而不是方法粒度，是因为同一个 `session/follow` 对不同 Session 必须给出不同答案；而“资源解析失败即拒绝”（而不是退化成 global）避免了“解析器一崩就放行一切”。设备不建模成实体，与“Peer 是一次连接的临时身份、principal 才持久”的分层一致：`PrincipalMap` 的注释明确要求每个 principal 是**无凭据、可写进 Session 日志**的 JSON 值。

**常见误解.** ① “shipped Web 里 non-owner 策略在生效”。实际上是**空转**：默认 `PrincipalMap` 只有 `owner`，token/desktop/remote-connection 创建的 Peer 全部是 `principal: {kind:'owner'}`；唯一的非 owner kind 是实验包 `experimental/liveshare` 合并进来的 `'share-viewer'`。所以在 Web profile 下 `decide` 对 owner 直接 allow，几乎没有资源解析开销。② “pairing 会持久记录设备”。不成立：请求池是进程内、`clear()` 即失；持久的是兑换出的 cookie。

### 3.8 桌面宿主边界（必答 3）

**做什么.** `apps/desktop-host` 是一个**普通 Node 子进程**（Electron 的 Node 模式）而不是另一套服务器：它 `loadProfileDirectory('dsh', projectDir, installAnchor)` 读 desktop profile，然后 `runProfile({profile:'desktop', args:['--no-open','--host','127.0.0.1','--port','0']})` —— 也就是**跑完整的 Web 应用**，只是绑 loopback、端口交给 OS。拿到 `ctx` 后再补三件桌面专属物：注册桌面凭据 provider、把启动凭据自证一次、用 `ctx.webServer.collectIndexInjections(admission.peer)` 现算注入行，最后 `process.send({type:'ready', url, injections})`。

**与浏览器形态的差别只在“谁送注入行、谁代理请求”：**

| 维度 | 浏览器（`dsh web`） | 桌面（Electron） |
|---|---|---|
| 页面来源 | `frontend-static` 的 fallback 座位读 dist | Electron 主进程 `serveWebDocument` 读打包 dist |
| 注入行交付 | `renderIndex` 直接渲染进 index.html | 通过 IPC 把**行表**送给页面，页面用 `applyIndexInjections` 执行 |
| 就绪 deferred | `READY_MARKUP` 在 body 末尾自动 resolve | `serveWebDocument` 注入 `__DSH_BOOT_READY__ = Promise.withResolvers()`，由 `main.ts` 在注入完成后 resolve |
| 凭据 | launch token → 签名 cookie | IPC 私有 secret → `dsh-desktop-session` cookie（不进 cookie jar） |
| HTTP 到 Host | 浏览器直连 WebServer | `dsh-app://app` 的请求由 `forwardWebRequest` 带 cookie 转发给 Host |
| 流 WebSocket | 文档相对路径 | `__DSH_TRANSPORT__.streamBaseUrl = new URL(hostUrl).origin` |
| 端口 | `--port` 默认 3080 | `--port 0`（OS 分配） |

**代码锚点.** [`runProfile @ apps/desktop-host/src/index.ts:57`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L57)；[`DesktopAuthentication @ apps/desktop-host/src/index.ts:170`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L170)；[`collectIndexInjections @ apps/desktop-host/src/index.ts:177`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L177)；[`ready @ apps/desktop-host/src/index.ts:179`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L179)；[`dshDesktopBoot @ apps/desktop/src/preload-app.ts:120`](../../../deepseek-harness/apps/desktop/src/preload-app.ts#L120)；[`DESKTOP_IPC.boot @ apps/desktop/src/main.ts:863`](../../../deepseek-harness/apps/desktop/src/main.ts#L863)；[`serveWebDocument @ apps/desktop/src/web-document.ts:18`](../../../deepseek-harness/apps/desktop/src/web-document.ts#L18)；[`forwardWebRequest @ apps/desktop/src/web-document.ts:83`](../../../deepseek-harness/apps/desktop/src/web-document.ts#L83)；[`AppWebEntry @ packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23)；[`__DSH_BOOT_READY__ @ packages/client/web/src/boot.ts:59`](../../../deepseek-harness/packages/client/web/src/boot.ts#L59)；[`mountClient @ packages/client/web/src/boot.ts:102`](../../../deepseek-harness/packages/client/web/src/boot.ts#L102)；[`dshDesktopBoot @ apps/web/src/main.ts:11`](../../../deepseek-harness/apps/web/src/main.ts#L11)；[`applyIndexInjections @ apps/web/src/main.ts:27`](../../../deepseek-harness/apps/web/src/main.ts#L27)；[`applyIndexInjections @ packages/client/web/src/apply-injections.ts:18`](../../../deepseek-harness/packages/client/web/src/apply-injections.ts#L18)；[`openConnectionWebSocket @ packages/client/connection/src/client/socket.ts:56`](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L56)；[`remoteStreamUrl @ packages/api/gateway/src/client/stream-client.ts:540`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L540)。

**为什么这么设计.** `docs/architecture.md` 的 Desktop application 段写得很直白：“Web owns RPC and streams; the desktop carrier connects the local page to the authenticated Host. Node IPC carries boot injections, readiness, fatal errors, and shutdown.” 桌面**不复制**业务进程，只替换传输与页面来源，所以 API/BFF/Typert 全部零改动复用；`ownsHost: true` 则是承认“页面自持 Host，loopback 这个代理判据在此处无意义”。

**常见误解.** ① “桌面跑的是另一套 Host/API”。不成立：同一个 `runProfile`、同一个 `TypertGatewayService`，差异只有 bind 与认证 provider。② “桌面注入行是服务端渲染好的 HTML”。不成立：IPC 传的是结构化行表，页面侧才执行（这正是 3.2 里“一张表两个渲染器”的第二个渲染器）。③ “`dsh-app://app` 能直接连 Host”。不成立：`forwardWebRequest` 会校验 `origin` 必须是 `dsh-app://app`，然后**删掉** host/origin/cookie 并换上桌面凭据再转发；流式 WebSocket 另走 `streamBaseUrl`。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `TypertGatewayService` | [`packages/api/gateway/src/index.ts:220`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L220) | RPC 网关服务（流程入口） |
| 2 | `TypertGateway` | [`packages/api/gateway/src/types.ts:154`](../../../deepseek-harness/packages/api/gateway/src/types.ts#L154) | 网关接口：invoke / stream / registerRemoteEvents |
| 3 | `dispatchRpc` | [`packages/api/gateway/src/index.ts:468`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L468) | `/api` 分发：`$events/result` 特判，其余进 invokeRpc |
| 4 | `claimsEndpoint` | [`packages/api/gateway/src/index.ts:357`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L357) | 只认 `ns/method` 两段式且必须被认领 |
| 5 | `prepareInvocation` | [`packages/api/gateway/src/index.ts:770`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L770) | 解析→校验→访问→lookup→合成调用 |
| 6 | `resolveDescriptor` | [`packages/api/gateway/src/index.ts:855`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L855) | 严格优先；已见但撤下则拒绝降级 |
| 7 | `resolveSrcDescriptor` | [`packages/api/gateway/src/index.ts:868`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L868) | SRC 兜底：扫 typertRemote + 装饰器 marker |
| 8 | `assertExactArguments` | [`packages/api/gateway/src/index.ts:1607`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1607) | args 键集必须与 descriptor 完全一致 |
| 9 | `validateArguments` | [`packages/api/gateway/src/index.ts:1642`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1642) | 逐参数走 codec decode |
| 10 | `decode` | [`packages/api/gateway/src/index.ts:1657`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1657) | strict codec parse + JSON 安全断言 |
| 11 | `invokePrepared` | [`packages/api/gateway/src/index.ts:405`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L405) | 一元调用真正落地；流方法在此被拒 |
| 12 | `invokeRpc` | [`packages/api/gateway/src/index.ts:748`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L748) | 一元 RPC 的错误折叠与结果编码 |
| 13 | `encodeRpcResult` | [`packages/api/gateway/src/index.ts:1100`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1100) | 结果编码 + 字节附件路径表 |
| 14 | `GatewayInvocation` | [`packages/api/gateway/src/index.ts:1435`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1435) | `ctx.invocation`：uplink / signal / peer |
| 15 | `UplinkDecoder` | [`packages/api/gateway/src/index.ts:1355`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L1355) | 逐项 codec 校验的上行解码器 |
| 16 | `TypertGatewayError` | [`packages/api/gateway/src/index.ts:184`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L184) | `gateway/*` 具名失败基类 |
| 17 | `openStream` | [`packages/api/gateway/src/index.ts:438`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L438) | 流方法打开；非 iterable → result-invalid |
| 18 | `openWireStream` | [`packages/api/gateway/src/index.ts:502`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L502) | 载体无关的流打开入口（含 `$events`） |
| 19 | `registerRemoteEvents` | [`packages/api/gateway/src/index.ts:329`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L329) | 唯一转发事件源的注册点 |
| 20 | `hasLiveClient` | [`packages/api/gateway/src/index.ts:308`](../../../deepseek-harness/packages/api/gateway/src/index.ts#L308) | 是否有能作答 waterfall 的 owner 流 |
| 21 | `REMOTE_STREAM_MUX_PATH` | [`packages/api/gateway/src/stream-protocol.ts:8`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L8) | `/api/remote.mux`，流的唯一物理通道 |
| 22 | `REMOTE_EVENT_STREAM_ENDPOINT` | [`packages/api/gateway/src/stream-protocol.ts:11`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L11) | `$events` 内部逻辑流 |
| 23 | `REMOTE_EVENT_RESULT_ENDPOINT` | [`packages/api/gateway/src/stream-protocol.ts:14`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L14) | `$events/result`：waterfall 答复走 HTTP |
| 24 | `RemoteStreamClientMessage` | [`packages/api/gateway/src/stream-protocol.ts:236`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L236) | open / item / end / cancel 四帧 |
| 25 | `RemoteStreamServerMessage` | [`packages/api/gateway/src/stream-protocol.ts:255`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L255) | item / error / end 三帧 |
| 26 | `RemoteStreamMuxServer` | [`packages/api/gateway/src/stream-server.ts:57`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L57) | noServer WebSocket 接受器 + 逻辑流表 |
| 27 | `handleUpgrade` | [`packages/api/gateway/src/stream-server.ts:98`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L98) | upgrade 时把 Peer 固定到整条 socket |
| 28 | `RemoteStreamMuxConnection` | [`packages/api/gateway/src/stream-server.ts:170`](../../../deepseek-harness/packages/api/gateway/src/stream-server.ts#L170) | 单 socket 的连接级写队列与背压 |
| 29 | `RemoteStreamMuxClient` | [`packages/api/gateway/src/client/stream-client.ts:90`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L90) | 浏览器侧：一条 socket 复用多条逻辑流 |
| 30 | `remoteStreamUrl` | [`packages/api/gateway/src/client/stream-client.ts:540`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L540) | `streamBaseUrl` → `ws(s)://` 解析 |
| 31 | `ClientRemoteService` | [`packages/api/gateway/src/client/index.ts:146`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L146) | 客户端 `ctx.remote` 宿主 |
| 32 | `$mount` | [`packages/api/gateway/src/client/index.ts:216`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L216) | 挂载生成的 contribution |
| 33 | `invoke` | [`packages/api/gateway/src/client/index.ts:446`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L446) | 一元调用：rpc.call + 结果 decode |
| 34 | `invokeStream` | [`packages/api/gateway/src/client/index.ts:479`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L479) | 流调用：返回 ClientStreamHandle |
| 35 | `RemoteNamespaceService` | [`packages/api/gateway/src/client/index.ts:640`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L640) | `remote.<ns>` 是子 Service 而非 Proxy |
| 36 | `installDirect` | [`packages/api/gateway/src/client/index.ts:674`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L674) | 方法以 getter 形式装到命名空间上 |
| 37 | `ClientRemote` | [`packages/api/gateway/src/client/index.ts:104`](../../../deepseek-harness/packages/api/gateway/src/client/index.ts#L104) | 客户端远程接口（含 `$stream`/`$mount`） |
| 38 | `createWebConnectionRpc` | [`packages/client/connection/src/client/rpc.ts:31`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L31) | 浏览器一元 RPC 调用器 |
| 39 | `call` | [`packages/client/connection/src/client/rpc.ts:34`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L34) | 组信封 + POST + rpcId 校验 |
| 40 | `bridge` | [`packages/client/connection/src/http-bridge.ts:37`](../../../deepseek-harness/packages/client/connection/src/http-bridge.ts#L37) | node:http ↔ Fetch，含 300 MiB 上限 |
| 41 | `createSharedFetchHandler` | [`packages/client/connection/src/rpc-host.ts:143`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L143) | 精确 Fetch 路由优先，再交给 Gateway |
| 42 | `rpcFetchHandler` | [`packages/client/connection/src/rpc-host.ts:237`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L237) | 信封 schema 校验与 method 一致性校验 |
| 43 | `route` | [`packages/client/connection/src/index.ts:125`](../../../deepseek-harness/packages/client/connection/src/index.ts#L125) | prefix 路由，`auth:'required'` |
| 44 | `API_PATH` | [`packages/client/connection/src/api-path.ts:7`](../../../deepseek-harness/packages/client/connection/src/api-path.ts#L7) | `/api` 单一来源常量 |
| 45 | `WebServer` | [`packages/host/webserver/src/index.ts:432`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L432) | HTTP/TLS 监听与路由（流程出口） |
| 46 | `WebRoute` | [`packages/host/webserver/src/index.ts:117`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L117) | 命名路由：exact / prefix，handler 可长挂 |
| 47 | `WebAdmission` | [`packages/host/webserver/src/index.ts:111`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L111) | allow(+peer) / deny(401\|403\|503) |
| 48 | `register` | [`packages/host/webserver/src/index.ts:520`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L520) | 注册路由，返回 disposer，重复抛错 |
| 49 | `registerUpgrade` | [`packages/host/webserver/src/index.ts:535`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L535) | 注册 upgrade 路由（一条 socket 一个 owner） |
| 50 | `registerFallback` | [`packages/host/webserver/src/index.ts:552`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L552) | 唯一 fallback 座位（SPA dist） |
| 51 | `authorize` | [`packages/host/webserver/src/index.ts:784`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L784) | 策略解析 + `bail('webserver/authorize')` |
| 52 | `Service.init` | [`packages/host/webserver/src/index.ts:608`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L608) | 激活即 listen，失败即 FAILED fiber |
| 53 | `webserver/request` | [`packages/host/webserver/src/index.ts:654`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L654) | HTTP waterfall（Token 在此做根路径 token 交换） |
| 54 | `webserver/upgrade` | [`packages/host/webserver/src/index.ts:731`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L731) | upgrade waterfall（Token 在此做单 socket 归属） |
| 55 | `collectIndexInjections` | [`packages/host/webserver/src/index.ts:854`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L854) | 一次 emit 收齐注入行（按 Peer 现算） |
| 56 | `renderIndex` | [`packages/host/webserver/src/index.ts:867`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L867) | 行渲染后再跑 tapIndex |
| 57 | `renderIndexInjections` | [`packages/host/webserver/src/injections.ts:96`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L96) | head/body 分区渲染 |
| 58 | `READY_MARKUP` | [`packages/host/webserver/src/injections.ts:86`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L86) | 就绪 deferred 的自动 resolve |
| 59 | `IndexInjection` | [`packages/host/webserver/src/injections.ts:15`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L15) | 6 种纯 JSON 注入行 |
| 60 | `apply` | [`packages/host/frontend-static/src/index.ts:130`](../../../deepseek-harness/packages/host/frontend-static/src/index.ts#L130) | 认领 fallback，索引 required / 资源 anonymous |
| 61 | `bootInjections` | [`packages/client/modules/src/index.ts:621`](../../../deepseek-harness/packages/client/modules/src/index.ts#L621) | 启动协议行（队列脚本 + 预取 + 图） |
| 62 | `__DSH_BOOT__` | [`packages/client/modules/src/index.ts:654`](../../../deepseek-harness/packages/client/modules/src/index.ts#L654) | 客户端入口图以 global 行注入 |
| 63 | `ClientModuleRegistry` | [`packages/client/modules/src/index.ts:665`](../../../deepseek-harness/packages/client/modules/src/index.ts#L665) | 组合 `window.__DSH_BOOT__`（交接点） |
| 64 | `graphFor` | [`packages/client/modules/src/index.ts:756`](../../../deepseek-harness/packages/client/modules/src/index.ts#L756) | 按 Peer 裁剪（非 owner 只见 schema 默认） |
| 65 | `AppWebEntry` | [`packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23) | 浏览器启动内核 |
| 66 | `__DSH_BOOT_READY__` | [`packages/client/web/src/boot.ts:59`](../../../deepseek-harness/packages/client/web/src/boot.ts#L59) | 启动前等待注入表生效 |
| 67 | `applyIndexInjections` | [`packages/client/web/src/apply-injections.ts:18`](../../../deepseek-harness/packages/client/web/src/apply-injections.ts#L18) | 行表的页面侧解释器（桌面共用） |
| 68 | `ConnectionAuthentication` | [`packages/client/connection/src/authentication.ts:7`](../../../deepseek-harness/packages/client/connection/src/authentication.ts#L7) | 凭据校验注册表 |
| 69 | `authenticate` | [`packages/client/connection/src/authentication.ts:41`](../../../deepseek-harness/packages/client/connection/src/authentication.ts#L41) | 首个成功 provider 胜出；全失败 401 |
| 70 | `HostConnectionService` | [`packages/client/connection/src/rpc-host.ts:58`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L58) | 来源围栏 + `/api` 共享 handler |
| 71 | `webserver/authorize` | [`packages/client/connection/src/rpc-host.ts:87`](../../../deepseek-harness/packages/client/connection/src/rpc-host.ts#L87) | Connection 的准入监听（403 / allow / 认证） |
| 72 | `isTrustedApiRequest` | [`packages/client/connection/src/api-request-trust.ts:121`](../../../deepseek-harness/packages/client/connection/src/api-request-trust.ts#L121) | Host/Origin/sec-fetch-site 围栏 |
| 73 | `BrowserAuth` | [`packages/host/authentication-token/src/browser-auth.ts:261`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L261) | launch token + 签名 cookie |
| 74 | `authorizeIndex` | [`packages/host/authentication-token/src/browser-auth.ts:321`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L321) | 根路径 token 换 cookie |
| 75 | `isAuthenticated` | [`packages/host/authentication-token/src/browser-auth.ts:417`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L417) | cookie 校验（浏览器 Peer） |
| 76 | `authenticateApi` | [`packages/host/authentication-token/src/browser-auth.ts:427`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L427) | API cookie → API Peer id |
| 77 | `authenticatedUrl` | [`packages/host/authentication-token/src/browser-auth.ts:299`](../../../deepseek-harness/packages/host/authentication-token/src/browser-auth.ts#L299) | 把进程 token 拼进入口 URL |
| 78 | `apply` | [`packages/host/authentication-token/src/index.ts:31`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L31) | 注册 provider + Web 传输集成 |
| 79 | `CONNECT_PATH` | [`packages/host/authentication-token/src/index.ts:62`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L62) | API 凭据交换（anonymous 准入） |
| 80 | `webserver/upgrade` | [`packages/host/authentication-token/src/index.ts:79`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L79) | mux 单归属 + 关闭即撤销 cookie |
| 81 | `webserver/entry-url` | [`packages/host/authentication-token/src/index.ts:152`](../../../deepseek-harness/packages/host/authentication-token/src/index.ts#L152) | 打印/打开用的签名入口 |
| 82 | `CONNECT_PATH` | [`packages/client/connection/src/connect-protocol.ts:7`](../../../deepseek-harness/packages/client/connection/src/connect-protocol.ts#L7) | `/connect` 常量 |
| 83 | `apply` | [`packages/host/authentication-desktop/src/index.ts:23`](../../../deepseek-harness/packages/host/authentication-desktop/src/index.ts#L23) | 桌面私有凭据 provider |
| 84 | `dsh-desktop-session` | [`packages/host/authentication-desktop/src/index.ts:33`](../../../deepseek-harness/packages/host/authentication-desktop/src/index.ts#L33) | `dsh-desktop-session` + timingSafeEqual |
| 85 | `receiveDesktopSecret` | [`apps/desktop-host/src/authentication.ts:33`](../../../deepseek-harness/apps/desktop-host/src/authentication.ts#L33) | 私有 IPC 接收 43 字节 secret |
| 86 | `RemoteConnection` | [`packages/client/remote-connection/src/index.ts:60`](../../../deepseek-harness/packages/client/remote-connection/src/index.ts#L60) | QR / token / pairing 远程登录 |
| 87 | `RemoteBrowserAuth` | [`packages/client/remote-connection/src/remote-auth.ts:132`](../../../deepseek-harness/packages/client/remote-connection/src/remote-auth.ts#L132) | 远程浏览器独立 cookie |
| 88 | `handleLogin` | [`packages/client/remote-connection/src/host-route.ts:38`](../../../deepseek-harness/packages/client/remote-connection/src/host-route.ts#L38) | 一次性票据兑换（同源 + 长度上限） |
| 89 | `isQrLogin` | [`packages/client/remote-connection/src/host-route.ts:25`](../../../deepseek-harness/packages/client/remote-connection/src/host-route.ts#L25) | `?login=qr` 且不带 token |
| 90 | `registerPairingRoutes` | [`packages/client/remote-connection/src/pairing-routes.ts:26`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-routes.ts#L26) | `/pairing/{request,status,cancel}` 匿名路由 |
| 91 | `PairingRequests` | [`packages/client/remote-connection/src/pairing-requests.ts:36`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L36) | 进程内、有上限、带 TTL 的审批池 |
| 92 | `PairingRequests.create` | [`packages/client/remote-connection/src/pairing-requests.ts:51`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L51) | 生成待审批请求（绑定 authority） |
| 93 | `PairingRequests.decide` | [`packages/client/remote-connection/src/pairing-requests.ts:92`](../../../deepseek-harness/packages/client/remote-connection/src/pairing-requests.ts#L92) | owner 决定，首个决定生效 |
| 94 | `RemoteAccessService` | [`packages/api/remote-access/src/index.ts:125`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L125) | 非 owner 方法级访问控制 |
| 95 | `decide` | [`packages/api/remote-access/src/index.ts:199`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L199) | 每个 resource 都要被某 binding 放行 |
| 96 | `allows` | [`packages/api/remote-access/src/index.ts:235`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L235) | 方法体内逐项过滤（读 `ctx.invocation`） |
| 97 | `REMOTE_ACCESS_SNAPSHOT_KEY` | [`packages/api/remote-access/src/index.ts:139`](../../../deepseek-harness/packages/api/remote-access/src/index.ts#L139) | `__DSH_REMOTE_ACCESS__` 首帧基线 |
| 98 | `callResources` | [`packages/api/gateway/src/access.ts:40`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L40) | 资源来源优先级与 invalid 判定 |
| 99 | `eventResources` | [`packages/api/gateway/src/access.ts:93`](../../../deepseek-harness/packages/api/gateway/src/access.ts#L93) | 事件资源：reader 返回 undefined 即 invalid |
| 100 | `PrincipalMap` | [`packages/typert/protocol/src/types.ts:455`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L455) | 默认只有 owner；非 owner 由驱动合并 |
| 101 | `WorkspaceController` | [`packages/api/workspace-controller/src/index.ts:57`](../../../deepseek-harness/packages/api/workspace-controller/src/index.ts#L57) | `ctx.remote.workspace` 宿主 |
| 102 | `register` | [`packages/api/workspace-controller/src/index.ts:75`](../../../deepseek-harness/packages/api/workspace-controller/src/index.ts#L75) | 默认字段法：`workspaceId` |
| 103 | `register` | [`packages/api/session-controller/src/index.ts:125`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L125) | 解析器法：`resolveSessionResource` |
| 104 | `SessionController` | [`packages/api/session-controller/src/index.ts:82`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82) | Session RPC 面（FLOW-04 交接点） |
| 105 | `prompt` | [`packages/api/session-controller/src/index.ts:282`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L282) | 唯一 prompt 入口（含 clientTimeZone 校验） |
| 106 | `follow` | [`packages/api/session-controller/src/index.ts:424`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L424) | 快照 + 增量事件流 |
| 107 | `control` | [`packages/api/session-controller/src/index.ts:445`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L445) | 全 Host 控制基线 + 替换帧 |
| 108 | `SessionControlController` | [`packages/api/session-controller/src/control.ts:17`](../../../deepseek-harness/packages/api/session-controller/src/control.ts#L17) | 控制流的队列与广播 |
| 109 | `EventListener` | [`packages/api/session-controller/src/history/listener.ts:17`](../../../deepseek-harness/packages/api/session-controller/src/history/listener.ts#L17) | 订阅 `session/event` 驱动增量 |
| 110 | `session/event` | [`packages/core/session/src/index.ts:75`](../../../deepseek-harness/packages/core/session/src/index.ts#L75) | 日志事件（RPC 的数据源） |
| 111 | `AgentLoop` | [`packages/core/agent-loop/src/index.ts:284`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L284) | 事件的生产者（turn 生命周期） |
| 112 | `TypeGraph` | [`packages/typert/generator/src/model.ts:440`](../../../deepseek-harness/packages/typert/generator/src/model.ts#L440) | 编译器无关类型图（仅构建期存在） |
| 113 | `FaceModel` | [`packages/typert/generator/src/model.ts:183`](../../../deepseek-harness/packages/typert/generator/src/model.ts#L183) | 一个 face 的包 + 图 |
| 114 | `WorkspaceAnalyzer` | [`packages/typert/generator/src/analyzer.ts:330`](../../../deepseek-harness/packages/typert/generator/src/analyzer.ts#L330) | 以 Host `ts.Program` 为种子的分析器 |
| 115 | `WorkspaceTypertGenerator` | [`packages/typert/generator/src/workspace.ts:39`](../../../deepseek-harness/packages/typert/generator/src/workspace.ts#L39) | 工作区级生成 pass |
| 116 | `TypeGraphRenderer` | [`packages/typert/generator/src/renderer.ts:26`](../../../deepseek-harness/packages/typert/generator/src/renderer.ts#L26) | 不碰 AST 的渲染器 |
| 117 | `TYPERT` | [`packages/typert/generator/src/emitter.ts:205`](../../../deepseek-harness/packages/typert/generator/src/emitter.ts#L205) | Host 产物：package/face/schemas/invocations/model |
| 118 | `invocations` | [`packages/typert/generator/src/emitter.ts:213`](../../../deepseek-harness/packages/typert/generator/src/emitter.ts#L213) | descriptor 由 `createTypertRemoteInfo` 懒装配 |
| 119 | `writePackageArtifacts` | [`packages/typert/generator/src/artifact-files.ts:29`](../../../deepseek-harness/packages/typert/generator/src/artifact-files.ts#L29) | 唯一写 `lib/typert.*` 的入口 |
| 120 | `writeWorkspaceArtifacts` | [`packages/typert/generator/src/artifact-files.ts:57`](../../../deepseek-harness/packages/typert/generator/src/artifact-files.ts#L57) | 按包分发写入 |
| 121 | `TYPERT_HOST_EXPORT` | [`packages/typert/loader/src/index.ts:40`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L40) | `./typert` 导出名 |
| 122 | `validateTypertManifest` | [`packages/typert/loader/src/index.ts:90`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L90) | 构建产物 → 类型化注册值的边界校验 |
| 123 | `apply` | [`packages/typert/loader/src/index.ts:330`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L330) | 随 Loader entry 增量挂载/卸载注册 |
| 124 | `ctx.typert.register` | [`packages/typert/loader/src/index.ts:448`](../../../deepseek-harness/packages/typert/loader/src/index.ts#L448) | 注册原子 effect |
| 125 | `TypertRegistry` | [`packages/typert/registry/src/service.ts:508`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L508) | 运行时注册表（不做类型分析） |
| 126 | `register` | [`packages/typert/registry/src/service.ts:568`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L568) | 整批 commit / withdraw |
| 127 | `local` | [`packages/typert/registry/src/service.ts:531`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L531) | `ctx.typert.local` 视图 |
| 128 | `hasSeen` | [`packages/typert/registry/src/service.ts:173`](../../../deepseek-harness/packages/typert/registry/src/service.ts#L173) | 保留历史，禁 SRC 降级 |
| 129 | `InvocationDescriptor` | [`packages/typert/protocol/src/types.ts:389`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L389) | 本地反射（不上线） |
| 130 | `createTypertRemoteInfo` | [`packages/typert/protocol/src/remote-info.ts:28`](../../../deepseek-harness/packages/typert/protocol/src/remote-info.ts#L28) | 懒装配 descriptor + `invoke` |
| 131 | `bindTypertRemote` | [`packages/typert/protocol/src/index.ts:236`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L236) | 非 TypertRemoteService 基类的绑定兜底 |
| 132 | `TypertRemoteService` | [`packages/typert/protocol/src/index.ts:250`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L250) | 服务基类：serviceKey + namespace |
| 133 | `remoteMethods` | [`packages/typert/protocol/src/index.ts:404`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L404) | 从原型读装饰器 marker |
| 134 | `RemoteMethodMarker` | [`packages/typert/protocol/src/index.ts:129`](../../../deepseek-harness/packages/typert/protocol/src/index.ts#L129) | method/exportName/mode/invocation/resources |
| 135 | `runProfile` | [`apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281) | 桌面与 Web 共用的 profile 启动器 |
| 136 | `runProfile` | [`apps/desktop-host/src/index.ts:57`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L57) | loopback + 端口 0 + no-open |
| 137 | `collectIndexInjections` | [`apps/desktop-host/src/index.ts:177`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L177) | 注入行经 IPC 而非 HTML |
| 138 | `ready` | [`apps/desktop-host/src/index.ts:179`](../../../deepseek-harness/apps/desktop-host/src/index.ts#L179) | `{type:'ready', url, injections}` |
| 139 | `dshDesktopBoot` | [`apps/desktop/src/preload-app.ts:120`](../../../deepseek-harness/apps/desktop/src/preload-app.ts#L120) | 页面侧 ready/failed 桥 |
| 140 | `DESKTOP_IPC.boot` | [`DESKTOP_IPC.boot @ apps/desktop/src/main.ts:863`](../../../deepseek-harness/apps/desktop/src/main.ts#L863) | 返回注入行 + `streamBaseUrl` |
| 141 | `serveWebDocument` | [`apps/desktop/src/web-document.ts:18`](../../../deepseek-harness/apps/desktop/src/web-document.ts#L18) | 桌面页面来源 + 就绪 deferred |
| 142 | `forwardWebRequest` | [`apps/desktop/src/web-document.ts:83`](../../../deepseek-harness/apps/desktop/src/web-document.ts#L83) | 带桌面凭据转发，剥离连接头 |
| 143 | `dshDesktopBoot` | [`apps/web/src/main.ts:11`](../../../deepseek-harness/apps/web/src/main.ts#L11) | 桌面与浏览器的分支点 |
| 144 | `applyIndexInjections` | [`apps/web/src/main.ts:27`](../../../deepseek-harness/apps/web/src/main.ts#L27) | 注入完成后才 resolve 就绪 |
| 145 | `openConnectionWebSocket` | [`packages/client/connection/src/client/socket.ts:56`](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L56) | 文档相对 / streamBaseUrl 解析 |
| 146 | `API_REMOTE_FORWARDED_EVENTS` | [`packages/api/remotes/src/remote-events.ts:27`](../../../deepseek-harness/packages/api/remotes/src/remote-events.ts#L27) | 允许转发的 Host 事件白名单 |
| 147 | `apply` | [`packages/api/remotes/src/index.ts:41`](../../../deepseek-harness/packages/api/remotes/src/index.ts#L41) | 注册唯一转发事件源 |
| 148 | `getOrigin` | [`packages/bundle/web-app/src/index.ts:214`](../../../deepseek-harness/packages/bundle/web-app/src/index.ts#L214) | `publicUrl` 优先，否则 listener origin |

## 5. 边界说明

- **本文只讲传输与宿主，不讲业务规则**。`session/prompt` 之后 AgentLoop 怎么跑一轮、工具怎么执行、日志怎么落盘，分别属于 FLOW-03 / FLOW-04 / FLOW-06；本文只在时序图里点到 `AgentLoop` 是事件生产者。
- **浏览器 DOM 渲染不在本文**。`ClientModuleRegistry` 之后的模块系统、插件加载、React 挂载属于 FLOW-11；本文只到“入口图与注入行怎么送到页面”。
- **“类型图”不进入运行时**。仓库里没有任何序列化 `TypeGraph` 的产物或网络字段；如果你在运行时抓到类型信息，那是 `InvocationDescriptor` + zod schema 工厂，不是图。
- **没有 SSE 传输**。这条要强调：[`createGzipMiddleware @ packages/host/webserver/src/index.ts:312`](../../../deepseek-harness/packages/host/webserver/src/index.ts#L312) 只是 gzip 过滤器“遇到 `text/event-stream` 不压缩”的通用规则，不代表有人在用；仓库内 `text/event-stream` 的真实生产者只有 LLM provider 侧与测试夹具。详见 frontmatter 的 conflicts。
- **没有设备实体**。见 3.7：“设备”≈ cookie + 每次认证新建的 Peer；`PairingRequests` 是进程内对象，随插件卸载 `clear()`。
- **认证不保证“你是谁”**。来源围栏（`isTrustedApiRequest`）只防 rebinding/跨站，`trustedHosts` 不是授权名单；身份只由 provider 产生。
- **本文所有结论均为静态阅读**。本树无 `node_modules`、无构建产物、未执行任何 dsh 进程，因此“某个请求实际会返回什么状态码组合”这类运行期结论只能在代码层推断。

## 6. 与其他流程的衔接

- **H-LOG-TO-RPC（FLOW-04 → 本文）.** 日志侧的出口是 [`SessionController @ packages/api/session-controller/src/index.ts:82`](../../../deepseek-harness/packages/api/session-controller/src/index.ts#L82)。它把日志尾页与投影基线暴露成两类 Remote：一元读（`events`/`projections`/`state`/`wait`）与流（`follow`/`control`/`observeEvent`/`observeProjections`/`observeState`）。**帧格式与切面是本文的责任**：`follow` 的首帧是 `{type:'snapshot', header, projections, ...history}`，随后是 gap-free 的 durable 事件帧与可选的 assistant-stream 帧；`control` 的首帧是全 Host 的 `{type:'baseline'}`，随后是 `{type:'projection'}` 替换帧。“投什么、`asOfSeq` 怎么定”是 FLOW-04 的责任。增量来源在 `EventListener` 订阅 `session/event`（[`EventListener @ packages/api/session-controller/src/history/listener.ts:17`](../../../deepseek-harness/packages/api/session-controller/src/history/listener.ts#L17)）。
- **H-RPC-TO-CLIENT（本文 → FLOW-11）.** 本文的出口是 [`ClientModuleRegistry @ packages/client/modules/src/index.ts:665`](../../../deepseek-harness/packages/client/modules/src/index.ts#L665)：它把 `dsh.client` 扫成 `window.__DSH_BOOT__` 图并经 `webserver/index-inject` 交付，同时提供 `/plugins` 分包路由与 HMR 重载后的图重算。FLOW-11 从 `AppWebEntry`（已 `await __DSH_BOOT_READY__`、已拿到 `__DSH_BOOT__`）接手，负责模块系统建树、`ctx.remote.*` 调用与 DOM 渲染。**边界很硬**：本文不描述任何组件、布局或样式；FLOW-11 不应重新解释信封格式、`rpcId` 语义或流帧类型。
- **H-CMD-TO-PROFILE（FLOW-01 → 本文）.** FLOW-01 选定 profile 后调用 [`runProfile @ apps/cli/src/profile-boot.ts:281`](../../../deepseek-harness/apps/cli/src/profile-boot.ts#L281)；本文的 Web 与桌面两条形态都只是“给同一个 `runProfile` 不同的参数与 profile 名”（桌面为 `profile:'desktop'` + `--host 127.0.0.1 --port 0 --no-open`）。因此 profile/patch 层叠（哪些行被 insert、`webStartup` 提供 host/port/publicUrl/trustedHosts）是 FLOW-01 的职责；本文只消费结果，并假定 `WebServer`/`typert`/`typert-loader`/`typert-gateway`/`remote-access`/`connection`/`api-remotes` 这些行已被组合进来（见 `packages/bundle/base/cordis.patch.yml` 与 `packages/bundle/web-app/cordis.patch.yml`）。

## 7. open_questions

1. **`$events/result` 为什么回退到一元 HTTP，而不复用同一条 WebSocket？** 代码事实是 `answer()`（[`answer @ packages/api/gateway/src/client/remote-events.ts:187`](../../../deepseek-harness/packages/api/gateway/src/client/remote-events.ts#L187)）里 `this.connection.rpc.call('/api', REMOTE_EVENT_RESULT_ENDPOINT, …)`（[`answer @ packages/api/gateway/src/client/remote-events.ts:187`](../../../deepseek-harness/packages/api/gateway/src/client/remote-events.ts#L187)，其中的 `rpc.call` 在 :219）。仓库内没有注释解释这个选择（stream-protocol.ts 只说它是 “Gateway-internal unary endpoint”）。可能的动机是让答复带上 HTTP 的取消语义与错误信封，但**没有可引用的设计记录**，本文不推测。
2. **无 `__DSH_BOOT_READY__` 时的启动语义是否为有意缺口？** `AppWebEntry.run` 用 `await __DSH_BOOT_READY__?.promise`（[`__DSH_BOOT_READY__ @ packages/client/web/src/boot.ts:59`](../../../deepseek-harness/packages/client/web/src/boot.ts#L59)），注释说“absent global means no bootstrap owns the document”。但 `apps/web/index.html` 本身不装这个 deferred，只有服务端 `READY_MARKUP` 与桌面 `serveWebDocument` 会装；若将来出现第三种 carrier 且它异步注入，就会**静默跳过**等待。这是设计上的“谁拥有文档谁负责装 deferred”还是待补的防御，代码无法判定。
3. **非 owner principal 在 shipped profile 里如何出现？** 默认 `PrincipalMap` 只有 `owner`（[`PrincipalMap @ packages/typert/protocol/src/types.ts:455`](../../../deepseek-harness/packages/typert/protocol/src/types.ts#L455)），token / desktop / remote-connection 创建的 Peer 全是 owner，唯一的非 owner 合并来自实验包 `experimental/liveshare` 的 `'share-viewer'`。因此 `RemoteAccessService` 的完整策略逻辑在 Web profile 下几乎不执行。未来若有新产品驱动（例如真正的多用户远程访问）要注册 principal kind，需要同时提供 `bindings()`、`explain()`，以及各资源 kind 的 reader——这条装配路径在仓库里没有非测试样例。
4. **`webserver/index-inject` 的行顺序是否构成契约？** 代码按订阅者激活顺序 push（`collectIndexInjections` 用 `ctx.emit`），`renderIndexInjections` 按表序渲染，`bootInjections` 依赖“队列脚本在 bootstrap 脚本之前”这一顺序。但仓库没有测试或文档声明“跨插件的行顺序”是稳定契约；HMR 重排后是否仍安全，静态阅读无法回答。
5. **桌面 `injections` 与 `streamBaseUrl` 的一致性由谁保证？** [`DESKTOP_IPC.boot @ apps/desktop/src/main.ts:863`](../../../deepseek-harness/apps/desktop/src/main.ts#L863) 在 `boot` IPC 里返回 `{injections, streamBaseUrl}`，其中 `injections` 来自 Host 上报、`streamBaseUrl` 来自 `hostUrl`。若 Host 在启动后被替换（代码注释提到“replacement Host can have a new port, cookie, or boot injections”），二者是否原子更新取决于 Electron 侧的重启序列，本文未逐行追踪该序列。
