---
doc_id: FLOW-11
title: Web Client 渲染
owner: flow-client
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["apps/web 入口与 AppWebEntry", "ClientModuleRegistry 与客户端插件加载/HMR", "连接层", "事件到聊天节点的映射", "ui-chat/ui-conversation/ui-tool 组合", "槽位与响应式", "本地化字典", "状态存储与重放"]
scope_out: ["Host 侧 RPC(FLOW-10)", "design token 细节(只列入口)"]
entry_anchor: "`AppWebEntry` @ packages/client/web/src/boot.ts:23"
exit_anchor: "`ConversationNodeDefinition` @ packages/client/ui-conversation/src/client/contract/conversation.ts:214"
handoff:
  - peer: FLOW-10
    direction: in
    anchor_id: "H-RPC-TO-CLIENT"
    from: "浏览器侧客户端模块完成 RPC 连接后渲染"
    to: "`ClientModuleRegistry` @ packages/client/modules/src/index.ts:665"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-TURN-TO-UI"
    from: "流式帧与 turn/step 事件是 UI 的输入"
    to: "`ReactLoopAgent` @ packages/core/agent-loop/src/agent.ts:111"
unverifiable: ["运行时行为（本树无依赖，不可执行）", "HMR 实际热替换效果（需要 dev:web 双进程，本树不可运行）"]
conflicts:
  - "packages/client/AGENTS.md:171 称 `dsh.client.inject` 为 informational only；但 browser 模块系统在 materialization 前按 row.inject 递归到达依赖（packages/client/modules/src/client/system.ts:433），并在 prune 中保留这些边（同文件 712 行）。以代码为准：inject 影响工厂到达顺序，只是不参与 Cordis 激活排序。"
open_questions:
  - "`ClientModuleRegistry.graphFor` 对非 owner Peer 用 schema 默认值替换 synced config（packages/client/modules/src/index.ts:756），served Web 页面的 principal 判定路径未在浏览器内实测。"
  - "Desktop 载体经 `applyIndexInjections` 注入 injections 后由 `remoteStreamUrl` 消费 streamBaseUrl（packages/api/gateway/src/client/stream-client.ts:540），desktop 侧 boot 注入未纳入本次只读核对范围。"
  - "`trajectory` 是并行注册的第二 View（packages/client/ui-trajectory/src/client/trajectory-assistant-definition.ts:333），本流程只核对 chat 的 Node 键集合，两 target 的 kind 是否有意重叠未验证。"
  - "`verify-client-ui-i18n` 在 run-gates 的 client-ui-i18n 项接线（scripts/run-gates.ts:451），而决策记录声称同时在 hygiene 图运行；本树不可执行 gates，两处是否同一命令未确认。"
---

# Web Client 渲染

## 1. 一句话总览

浏览器拿到 Host 渲染的 index（`__DSH_BOOT__` 图 + `__ModuleLoader__` 门面）后，`AppWebEntry` 用 `ClientModuleSystem` 把每个 `dsh.client` 包当作「注册工厂的 classic script」按需装入，交给 Cordis Loader 激活，再由 `uiRenderer.mount` 挂载唯一一次 `renderSlot('root')`；会话侧则把 Session 事件窗口喂给 `ConversationNodeAssembler`，由业务 `ConversationNodeDefinition` 折叠成 target 节点，最后由两层 keyed 槽位（`conversation.chat.node` 按节点 kind、`tool.call.toolview` 按工具名）选择 React 组件。

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant Doc as index.html(服务端渲染)
  participant Entry as apps/web main.ts
  participant Boot as AppWebEntry
  participant MS as ClientModuleSystem
  participant Loader as Cordis Loader
  participant Renderer as UiRenderer
  participant Conn as installConnection
  participant Stream as SessionEventStream
  participant Asm as ConversationNodeAssembler
  participant Slot as SlotRegistry

  Doc->>Entry: #root + __DSH_BOOT__ + __ModuleLoader__(mode:"queue") + __DSH_BOOT_READY__.resolve()
  Entry->>Boot: new AppWebEntry(el)
  Entry->>Boot: entry.run()
  Boot->>Boot: await __DSH_BOOT_READY__.promise
  Boot->>MS: __ModuleLoader__.create({ boot, staticModules })
  MS->>MS: pendingQueue 排空, mode = "live"
  Boot->>Loader: bootClient: ctx.plugin(Loader), loader.internal = modules
  Loader->>MS: import(entryName)
  MS->>MS: MainScriptRealm.execute(script) -> window.__ModuleLoader__.load({id, factory})
  Loader->>Loader: loader.await()
  Boot->>Boot: assertEntriesActive
  Boot->>Renderer: mountClient -> ctx.inject(['uiRenderer']) -> uiRenderer.mount(container)
  Renderer->>Slot: renderSlot('root', {})
  Conn->>Conn: installConnection / createWebConnectionRpc / openConnectionWebSocket
  Stream->>Stream: follow() 首帧 snapshot -> opened
  Stream-->>Asm: replaceWindow(entries, hasMore) 或 append(entry)
  Asm->>Asm: matchInput -> ConversationEventRegistry.forEvent(type)
  Asm-->>Slot: buildViewNode -> target snapshot (kind)
  Slot->>Slot: renderSlot('conversation.chat.node', { entryKey: kind })
  Slot->>Slot: renderSlot('tool.call.toolview', { entryKey: toolName })
```

## 3. 分阶段正文

### 阶段 A：文档入口与 boot 门面（HTML → 模块系统）

**做什么。** `apps/web` 的 Vite 入口只做三件事：导入品牌字体、构造 `AppWebEntry`、`run()`。`#root` 缺失直接抛错。Desktop 形态多一条支路：`globalThis.dshDesktopBoot` 存在时先等待桌面注入表，用 `applyIndexInjections` 逐行执行，再放行 `__DSH_BOOT_READY__` 这个 deferred。

**代码锚点。** `AppWebEntry` @ [packages/client/web/src/boot.ts:23](../../../deepseek-harness/packages/client/web/src/boot.ts#L23)；`getElementById` @ [apps/web/src/main.ts:18](../../../deepseek-harness/apps/web/src/main.ts#L18)；`new AppWebEntry` @ [apps/web/src/main.ts:20](../../../deepseek-harness/apps/web/src/main.ts#L20)；`run` @ [apps/web/src/main.ts:37](../../../deepseek-harness/apps/web/src/main.ts#L37)；`applyIndexInjections` @ [apps/web/src/main.ts:3](../../../deepseek-harness/apps/web/src/main.ts#L3)；`applyIndexInjections` @ [packages/client/web/src/apply-injections.ts:18](../../../deepseek-harness/packages/client/web/src/apply-injections.ts#L18)；`READY_MARKUP` @ [packages/host/webserver/src/injections.ts:86](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L86)；`connectWorkerHost` @ [apps/web/src/preview.ts:14](../../../deepseek-harness/apps/web/src/preview.ts#L14)。

**为什么这么设计。** boot 页面是 framework-free 的：React 只在 `ui-renderer` 那一行插件里才出现，所以加载失败必须能在没有 React 的情况下画出来。`BootPage` 自己创建 DOM 卡片与进度环，`AppWebEntry.run` 的 catch 分支把失败交给 `page.fail` 或调用方传入的 `onFailure`。Agent Note `docs/subsystems/web-client.md:26` 与 `.agents/notes/implemented/architecture/2026-07-23-client-plugin-loading-model.md` 解释了同一条约束：加载机制不能经由被加载的东西到达，因此模块系统是「在 cordis 存在之前」就被 shell 建好的 bootstrap 例外（[`packages/client/modules/src/client/index.ts:1-12`](../../../deepseek-harness/packages/client/modules/src/client/index.ts#L1-L12) 的模块头注释写明这一点）。

**常见误解。** 「`apps/web/src/main.ts` 是应用入口，所以它 import 了 React 应用」。不是：它只 import `@deepseek-ai/dsh-client-ui-theme/brand-font.css` 与 `dsh-client-web` 的导出，`AppWebEntry` 也不 import React（[`packages/client/web/src/index.ts:1-12`](../../../deepseek-harness/packages/client/web/src/index.ts#L1-L12)）。真正的 React 树在 `UiRenderer.mount` 里由 `mountApp` 挂载（`mount` @ [packages/client/ui-renderer/src/client/renderer.ts:72](../../../deepseek-harness/packages/client/ui-renderer/src/client/renderer.ts#L72)）。

另一个误解：`__DSH_BOOT_READY__` 是客户端自己造的。它是 Host 注入表尾部的脚本（`READY_MARKUP` 用 `??=` 创建并 resolve），客户端只 await（[`packages/client/web/src/boot.ts:59`](../../../deepseek-harness/packages/client/web/src/boot.ts#L59)）；异步注入载体（desktop）则自己保留 deferred 并在最后一行之后 resolve（[`apps/web/src/main.ts:22-35`](../../../deepseek-harness/apps/web/src/main.ts#L22-L35)）。

### 阶段 B：模块系统与 `AppWebEntry.run`

**做什么。** `run()` 的顺序是固定的：(1) await boot readiness；(2) 取 `window.__ModuleLoader__`，不存在即抛；(3) 读可选的 `__DSH_TRANSPORT__`（worker/desktop 载体用它接管 bundle 与 asset 字节）；(4) `moduleLoader.create({ boot, staticModules, ...transport, ...seams })` 得到 `ClientModuleSystem`；(5) 对 `immediately` 行做 stage-one prefetch；(6) `bootClient` 装配 Cordis；(7) 安装 Electron 拖动矩形跟随；(8) `mountClient`。

**代码锚点。** `run` @ [packages/client/web/src/boot.ts:51](../../../deepseek-harness/packages/client/web/src/boot.ts#L51)；`prefetchImmediateTier` @ [packages/client/web/src/boot.ts:128](../../../deepseek-harness/packages/client/web/src/boot.ts#L128)；`bootClient` @ [packages/client/web/src/boot-client.ts:59](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L59)；`mountClient` @ [packages/client/web/src/mount.ts:19](../../../deepseek-harness/packages/client/web/src/mount.ts#L19)；`ClientModuleSystem` @ [packages/client/modules/src/client/system.ts:125](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L125)；`createClientModuleSystem` @ [packages/client/modules/src/client/index.ts:41](../../../deepseek-harness/packages/client/modules/src/client/index.ts#L41)；`getStaticModules` @ [packages/client/web/src/seed.ts:30](../../../deepseek-harness/packages/client/web/src/seed.ts#L30)；`PLATFORM_MODULES` @ [packages/client/web/src/platform.ts:13](../../../deepseek-harness/packages/client/web/src/platform.ts#L13)。

**为什么这么设计。** `staticModules` 只有三项：Cordis、Zod、`staticLinked` 构建的 `client/store`——shell 在 React 之前就 seed 它们，因为「模块表本身」和 zustand 式 store 引擎不能靠模块表提供。其余平台名（React、React DOM、TanStack Virtual、`ui-slots`/`ui-primitives`/`ui-dockkit`）由 `immediately` 行自己回答；`PRELOADED_CLIENT_EXTERNALS` 当前为空数组（[`packages/client/web/src/platform.ts:30-31`](../../../deepseek-harness/packages/client/web/src/platform.ts#L30-L31)）。`apps/web/reject-react.ts` 在构建期禁止 shell 引入 React，把这个分层变成机器可检的约束（`packages/client/AGENTS.md:87`）。

**常见误解。** 「客户端插件用原生 `import()` 动态加载」。不是。浏览器侧是 factory-form CJS：每个 bundle 末尾调用 `window.__ModuleLoader__.load({ id, factory })` 注册工厂，`materialize` 同步执行工厂并 `require` 平台模块，**require 环是致命错误**（`materialize` @ [packages/client/modules/src/client/system.ts:458](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L458)，注释在 465 行）。脚本以 `<script>` 元素注入（`MainScriptRealm` @ [packages/client/modules/src/client/main-realm.ts:21](../../../deepseek-harness/packages/client/modules/src/client/main-realm.ts#L21)，默认 `loadPageBundle` 在 5-18 行）。这也是为什么 `dsh.client.external` 的循环必须在 Host 侧就被拒绝（`orderByModuleGraph` @ [packages/client/modules/src/index.ts:570](../../../deepseek-harness/packages/client/modules/src/index.ts#L570)）。

### 阶段 C：`ClientModuleRegistry`（Host 侧表）与激活审计

> Host 侧的扫描/compose/路由细节归 FLOW-10 与 `docs/subsystems/client-modules.md`；本节只写「它给浏览器什么」与「浏览器怎么验收」。

**做什么。** `ClientModuleRegistry` 构造时同步做一次激活扫描：枚举 Loader entries，对每个 entry 找到 owning `package.json`，解析 `dsh.client`（必须 `platform: 'web'`，且必须有 `./client` export），把 bundle 路径、`inject`、`external`、`immediately` 记进表；随后 `compose()` 出 `WebBootGraph`（entries + batches + rev + release）。`bootInjections(graph)` 把它变成 index 注入行：内联注册队列脚本 → 所有 application 预加载 → 所有 bootstrap 阻塞脚本 → `__DSH_BOOT__` 全局。

**代码锚点。** `ClientModuleRegistry` @ [packages/client/modules/src/index.ts:665](../../../deepseek-harness/packages/client/modules/src/index.ts#L665)；`resolveMeta` @ [packages/client/modules/src/index.ts:931](../../../deepseek-harness/packages/client/modules/src/index.ts#L931)；`compose` @ [packages/client/modules/src/index.ts:860](../../../deepseek-harness/packages/client/modules/src/index.ts#L860)；`bootInjections` @ [packages/client/modules/src/index.ts:621](../../../deepseek-harness/packages/client/modules/src/index.ts#L621)；`parseBootManifest` @ [packages/client/modules/src/client/manifest.ts:294](../../../deepseek-harness/packages/client/modules/src/client/manifest.ts#L294)；`parseDshClient` @ [packages/client/modules/src/client/manifest.ts:238](../../../deepseek-harness/packages/client/modules/src/client/manifest.ts#L238)；`bootClient` @ [packages/client/web/src/boot-client.ts:59](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L59)；`assertEntriesActive` @ [packages/client/web/src/boot-client.ts:98](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L98)；`requiredClientEntryNames` @ [packages/client/web/src/boot-client.ts:26](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L26)。

**做什么（浏览器侧验收）。** `bootClient` 把 Loader 挂上：`ctx.plugin(Loader)`、`loader.internal = modules`、每个 manifest 行一次 `modules.entries.start`、`loader.await()`，最后 `assertEntriesActive`。审计规则是二分法：`requiredClientEntryNames` 里的 8 个包只要有一个非 active 就整体抛错；其余非 active 只 `console.warn`，兄弟插件继续跑。

**为什么这么设计。** 必须 fatal 的集合按「可用 Web 客户端的最小集合」定义，而不是按页面或 profile 元数据：模块系统、Session 控制、renderer、layout、session 视图、状态表、chat、sidebar。注释同时说明它的传递性：被 required 行等待的补丁行若失活，也会让 required 行 pending，从而同样触发 fatal。这避免了「应用半启动、用户面对空白」的不可诊断状态。

**常见误解。** 「`dsh.client.inject` 决定激活顺序」。不是：`inject` 只影响**工厂到达**——`ClientModuleSystem` 在 materialize 一个 row 前递归 arrival 它声明的包（[`system.ts:433-436`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L433-L436)，prune 里也保留这些边，712 行），而 Cordis 激活顺序只由 **service inject** 决定（`packages/client/AGENTS.md:100-110` 的三表对照）。同理，`immediately` 只是 stage-one prefetch，不表示它先激活。

### 阶段 D：连接层（HTTP + WebSocket）

**做什么。** `installConnection` 造一个 `connection` 服务：`rpc`（unary）、`openWebSocket`（流）、`generation`/`state` 两个 observable、`isLoopback`、`reconnect`。`ConnectionController` 拥有「连接代」循环：指数退避 + 抖动、浏览器 online/offline 跟随、手动 reconnect。每条新代建立时 Gateway 触发 `connection/reset`，下游（如 remote-connection 的控制器）据此重新拉取。

**代码锚点。** `installConnection` @ [packages/client/connection/src/client/index.ts:229](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L229)；`apply` @ [packages/client/connection/src/client/index.ts:348](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L348)；`ConnectionController` @ [packages/client/connection/src/client/connection.ts:77](../../../deepseek-harness/packages/client/connection/src/client/connection.ts#L77)；`createWebConnectionRpc` @ [packages/client/connection/src/client/rpc.ts:31](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L31)；`openConnectionWebSocket` @ [packages/client/connection/src/client/socket.ts:56](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L56)；`ConnectionWebSocketFactory` @ [packages/client/connection/src/client/socket.ts:47](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L47)；`connection/reset` @ [packages/client/connection/src/client/index.ts:30](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L30)；`RemoteStreamMuxClient` @ [packages/api/gateway/src/client/stream-client.ts:90](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L90)。

**为什么这么设计。** 物理恢复与逻辑恢复分离（`docs/subsystems/web-client.md:79-89`）：`ConnectionController` 只负责「让物理载体可用并公布代次」，每个逻辑流自己在代次变化时重开。`ConnectionController` 的注释明确「state 是实例私有，永不进 store」，并且 sink 抛异常不能杀死循环——这样 UI 崩溃不会连带断线重连机制。

**常见误解。** 「浏览器只开一条 WebSocket 传所有东西」。unary RPC 走 HTTP `POST /api/<endpoint>`（[`rpc.ts:45-54`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L45-L54)，二进制响应用 `multipart/form-data` 分支 58-61 行）；只有 Gateway 的逻辑流走 WebSocket mux，路径为绝对路径 `/api/remote.mux`（`REMOTE_STREAM_MUX_PATH` @ [packages/api/gateway/src/stream-protocol.ts:8](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L8)）。bundle 又走第三条通道：`GET /plugins/??...` 的 HTTP 路由（`PLUGIN_ROUTE` @ [packages/client/modules/src/index.ts:252](../../../deepseek-harness/packages/client/modules/src/index.ts#L252)；响应实现 `fetchBundle` @ [packages/client/modules/src/index.ts:782](../../../deepseek-harness/packages/client/modules/src/index.ts#L782)）。

### 阶段 E：事件 → 节点（Conversation 装配）

**做什么。** Session Controller 维护「连续事件窗口」，把 `replace`/`prepend`/`append` 变化交给 `BoundConversation`；后者把整窗交给 `ConversationNodeAssembler.replaceWindow`（或逐条 `append`）。Assembler 对每个事件调用 `matchInput`：先按事件 **type** 从 `ConversationEventRegistry.forEvent(type)` 取预计算候选，逐个调 `Definition.match(event)`，得到 `{ id, role }`；`start` 初始化 State，`update` 折叠。最后每个 Definition 的 `buildViewNode` 产出 target 节点。

**代码锚点。** `ConversationEventRegistry` @ [packages/client/ui-conversation/src/client/conversation/event-registry.ts:13](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L13)；`forEvent` @ [packages/client/ui-conversation/src/client/conversation/event-registry.ts:70](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L70)；`ConversationNodeDefinition` @ [packages/client/ui-conversation/src/client/contract/conversation.ts:214](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L214)；`ConversationNodeAssembler` @ [packages/client/ui-conversation/src/client/conversation/assembler.ts:198](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L198)；`replaceWindow` @ [packages/client/ui-conversation/src/client/conversation/assembler.ts:251](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L251)；`matchInput` @ [packages/client/ui-conversation/src/client/conversation/assembler.ts:531](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L531)；`UiConversation` @ [packages/client/ui-conversation/src/client/conversation/assembly.ts:311](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L311)；`binding` @ [packages/client/ui-conversation/src/client/conversation/assembly.ts:368](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L368)；`registerConversationNodes` @ [packages/client/ui-chat/src/client/conversation-nodes/register.ts:23](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/register.ts#L23)；`chatNode` @ [packages/client/ui-chat/src/client/conversation-nodes/common.ts:52](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/common.ts#L52)。

**为什么这么设计。** 上一步骤里的每个业务对象（assistant、tool、error、plan、todo）都自带身份与折叠规则，Session 层只交窗口、不做业务解释。Agent Note `.agents/notes/implemented/architecture/2026-08-09-client-conversation-node-assembly.md` 把责任分层写成表：Session 只判 replace/prepend/append；Registry 只存唯一 kind 与唯一 fallback；Assembler 只维护 Context/Location/依赖与脏集；Definition 只定义身份、State、target 节点；View Builder 只做增量快照；React 只按 kind 渲染。这解释了为什么加一个业务节点不需要改 Session 或中央 switch。

**常见误解。** 「按事件再按业务 id 全局扫一遍」。`ConversationEventRegistry.refresh` 在注册变化时**预计算** type → 候选路由表，且 function-form matcher 的 Definition 会被放进所有 type 的候选集（`refresh` @ .../event-registry.ts:85-108）；匹配顺序是注册顺序，`exclusive` 声明在**接受前**统一解析冲突，两个 Definition 同时 claim 同一 target 会直接抛错（[`assembler.ts:588-601`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L588-L601)）。另外，「update-only 证据」不会凭空造 State：没有 start 的 Context 保持 pending。

**事件 → 节点 → renderer → 组件（四段映射表）。**

| 业务 | 触发事件（match 键） | 节点 kind / target | renderer 注册（槽位 + key） | 组件 |
|---|---|---|---|---|
| assistant 消息 | `step/start`、`assistant/live-chunk`、`assistant/message`、`llm/retry`（`registerAssistantConversationNode` @ [packages/client/ui-chat/src/client/conversation-nodes/assistant.ts:373](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/assistant.ts#L373)） | `assistant-step` / `chat`（`assistantDefinition` @ [packages/client/ui-chat/src/client/conversation-nodes/assistant.ts:304](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/assistant.ts#L304)） | `conversation.chat.node` key `assistant-step`（`registerChatNodeRenderers` @ [packages/client/ui-chat/src/client/chat/register-node-renderers.ts:24](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/register-node-renderers.ts#L24)，注册在 56-68 行） | `AssistantNodeView` @ [packages/client/ui-chat/src/client/chat/AssistantNodeView.tsx:18](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/AssistantNodeView.tsx#L18) |
| tool 调用 | `tool/call`、`tool/result`、`assistant/live-chunk`、`tool/ptc-dispatch*`（`toolDefinition` @ [packages/client/ui-chat/src/client/conversation-nodes/tool.ts:313](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/tool.ts#L313)） | `tool-call` / `chat`（`ToolChatData` @ [packages/client/ui-chat/src/client/contract/chat-nodes.ts:54](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-nodes.ts#L54)） | `conversation.chat.node` key `tool-call`（`apply` @ [packages/client/ui-tool/src/client/apply.ts:31](../../../deepseek-harness/packages/client/ui-tool/src/client/apply.ts#L31)，注册在 47-55 行）→ 再分发 `tool.call.toolview` key=wire 工具名 | `ToolCallTree` @ [packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:220](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/ToolCallTree.tsx#L220) 内 `renderSlot` 于 49-52 行；叶子如 `ReadRow` @ [packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx:16](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx#L16)，未命中用 `GenericToolCard` @ [packages/client/ui-tool/src/client/tool/toolviews/GenericToolCard.tsx:36](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/GenericToolCard.tsx#L36) |
| turn 错误 | `turn/start` + `turn/end`（reason 为 error / aborted-out / interrupted）（`turnErrorDefinition` @ [packages/client/ui-chat/src/client/conversation-nodes/turn-error.ts:79](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/turn-error.ts#L79)） | `turn-error` / `chat`（`TurnErrorNode`） | `conversation.chat.node` key `turn-error`（[`register-node-renderers.ts:24`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/register-node-renderers.ts#L24)，注册在 83-84 行） | `TurnErrorNodeView` @ [packages/client/ui-chat/src/client/chat/MessageItem.tsx:457](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/MessageItem.tsx#L457) |
| 计划 | `tool/call` / `tool/ptc-dispatch*` 且 `name === 'exit_plan_mode'`（`submittedPlan` @ [packages/client/ui-plan/src/client/plan.ts:33](../../../deepseek-harness/packages/client/ui-plan/src/client/plan.ts#L33)） | `submitted-plan` / `chat`，`visibility: 'hidden'`（`planDefinition` @ [packages/client/ui-plan/src/client/plan-definition.ts:15](../../../deepseek-harness/packages/client/ui-plan/src/client/plan-definition.ts#L15)，隐藏于 31 行）→ 不作为 flow 行渲染，而作为 Turn 数据被读取 | 无 `conversation.chat.node` key；改注册 `conversation.chat.turnTail`（`apply` @ [packages/client/ui-plan/src/client/index.ts:58](../../../deepseek-harness/packages/client/ui-plan/src/client/index.ts#L58)，注册在 79-96 行） | `PlanCards` @ [packages/client/ui-plan/src/client/PlanCard.tsx:43](../../../deepseek-harness/packages/client/ui-plan/src/client/PlanCard.tsx#L43)（经 `turnDataSource` @ [packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts:154](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts#L154) 读节点数据） |
| todo | `todo/write`（`todoWriteDefinition` @ [packages/client/ui-tool/src/client/tool/models/todo-history.ts:27](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L27)）；`tool/call`/`tool/ptc-dispatch-start` 且 `name === 'todo_write'`（`todoCallDefinition` @ [packages/client/ui-tool/src/client/tool/models/todo-history.ts:39](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L39)） | 前者 state-only（无 target）；后者 target `tool-todo-history`，`registerTodoHistory` @ [packages/client/ui-tool/src/client/tool/models/todo-history.ts:85](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L85) 同时注册 view | `tool.call.toolview` key `todo_write`（`todoToolview` @ [packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx:81](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx#L81)，注册在 86-92 行） | `TodoRow` @ [packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx:53](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx#L53)（用 `useTodoHistory` 取调用前基线） |

### 阶段 F：槽位、响应式与本地化

**做什么。** 两层 keyed 分发：`conversation.chat.node` 按 `ChatNode.kind`（`ChatNodeSeat` 传 `entryKey: routedNode.kind`，并给未命中 key 一个 `JsonBlock` fallback）；`tool.call.toolview` 按 **wire 工具名**（`ToolCallTree` 传 `entryKey: toolName`，fallback 是 `GenericToolCard`）。根节点只有一个：`ui-layout` 注册 `root`，`ui-renderer` 调一次 `renderSlot('root', {})`。响应式只有两个标准 prop：`useMediaQuery`/`useMobile`，由 `UiResponsiveService` 通过 `slots.provideRoot` 一次性发布，同 query 复用同一 source。

**代码锚点。** `renderSlot` @ [packages/client/ui-renderer/src/client/app.tsx:21](../../../deepseek-harness/packages/client/ui-renderer/src/client/app.tsx#L21)；`root` @ [packages/client/ui-layout/src/client/index.ts:202](../../../deepseek-harness/packages/client/ui-layout/src/client/index.ts#L202)；`AppFrame` @ [packages/client/ui-layout/src/client/AppFrame.tsx:142](../../../deepseek-harness/packages/client/ui-layout/src/client/AppFrame.tsx#L142)；`ChatNodeSeat` @ [packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:51](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx#L51)；`entriesOfSlot` @ [packages/client/ui-slots/src/client/index.ts:1430](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L1430)；`RenderOpts` @ [packages/client/ui-slots/src/client/index.ts:265](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L265)；`UiResponsiveService` @ [packages/client/ui-responsive/src/client/index.ts:43](../../../deepseek-harness/packages/client/ui-responsive/src/client/index.ts#L43)；`useMediaQuery` @ [packages/client/ui-responsive/src/client/index.ts:31](../../../deepseek-harness/packages/client/ui-responsive/src/client/index.ts#L31)。

**为什么这么设计。** keyed 槽位的语义是「一个 cell 一个赢家」：`entriesOfSlot` 按 priority 取每个 cell 的第一个存活 entry；同 key **且同 priority** 的第二次注册在加载期直接抛错（`register` @ [packages/client/ui-slots/src/client/index.ts:1268](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L1268)，keyed 分支在 1286-1292 行），因此覆盖必须显式改 priority，不能靠注册顺序。这样「替换某个 kind 的渲染器」是覆盖而不是追加，`docs/subsystems/slots.md` 与 `packages/client/AGENTS.md:9-19` 把这条写成不可违反的规则。响应式那条也有明确边界：`useMediaQuery` 只用于**选择结构或行为**，纯样式差异留在 CSS `@media`（[`packages/client/ui-responsive/src/client/index.ts:23-39`](../../../deepseek-harness/packages/client/ui-responsive/src/client/index.ts#L23-L39) 的 JSDoc）。

**本地化怎么做。** 字典按 namespace 注册（`register` @ [packages/client/locale/src/client/index.ts:404](../../../deepseek-harness/packages/client/locale/src/client/index.ts#L404)），`bind(ns)` 返回**引用稳定**的 `t`（`bind` @ 同文件:460），翻译时按语言 fallback 链查表、miss 再查 `common`、再 miss 回落 key 本身（`translate` @ 同文件:470），英文是双重兜底（`FALLBACK_LOCALE` @ 同文件:110）。界面文案只能经 `t` 座位或已本地化的 prop 到达组件。

**常见误解 1（工具渲染器怎么找）。** 不是「每个工具名一个 registry 条目」。`tool/result` 事件**不重复携带工具名**（只有 `data.message.source.callId`），所以 ui-chat 用 callId 把它折叠进同一个 `ToolCallBlock`；`ToolCallTree` 再从块的阶段里取名字：result 阶段读 `block.call?.name`，start/preparing 阶段读 `block.name`（`callName` @ [packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:18](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/ToolCallTree.tsx#L18)）。因此「事件 → renderer」是 **type→Definition→节点 kind→槽位 key（工具名）** 的两跳，第二跳的 key 来自折叠结果而不是事件字段。

**常见误解 2（硬编码文案为什么会被门禁拒绝）。** 门禁不是「禁止一切字符串字面量」，而是语法上下文判定：`findUiI18nViolations` 用 TypeScript AST 遍历，只对 JSX 文本、copy-bearing 属性（`COPY_ATTRIBUTES` @ [scripts/verify-client-ui-i18n.ts:17](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L17)，另加 `COPY_ATTRIBUTE_SUFFIX` @ [scripts/verify-client-ui-i18n.ts:33](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L33) 的后缀规则）、以及命名规则匹配 copy 语义的变量/返回值报告；字典文件本身由 `localeOwner` 豁免（文件名是 `locale.ts`/`locales.ts` 或路径含 `/locales/`），不可译记号（`KB`/`Function`/`true` 等）与已是 locale key 形态的字符串也豁免（`containsProductText` @ [scripts/verify-client-ui-i18n.ts:77](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L77)）。语料被意外收窄会直接失败：发现文件数少于 `MINIMUM_CLIENT_UI_SOURCES`（450）即报错，而不是「0 违规、静默通过」。设计理由写在 `.agents/notes/implemented/architecture/2026-08-23-locale-owned-client-ui-copy.md`：字典齐全但代码绕过 `t` 也能让所有 locale 检查全绿，因此必须有一个在引入行就失败的源码级检查。

**常见误解 3（计划卡片）。** 直觉上是给 `submitted-plan` 注册一个 `conversation.chat.node` key。代码不是这样：它 `visibility: 'hidden'`，`isVisibleChatNode` 要求 `visibility === 'visible'` 才进 flow（`isVisibleChatNode` @ [packages/client/ui-chat/src/client/contract/chat-visibility.ts:10](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-visibility.ts#L10)），于是它只作为 Turn 维度数据被 `conversation.chat.turnTail` 的 `PlanCards` 读出来。要新增一个「不进正文但按 Turn 汇总」的节点，这是现成范式。

### 阶段 G：刷新后的恢复——快照 + 重放，而不是持久化 UI 树

**做什么。** 刷新后浏览器没有本地会话缓存可用：`Session.open` → `doOpen` → `SessionEventStream.open(HISTORY_PAGE_OPTIONS)`；`follow` 的首帧是 `snapshot`，被 yield 成 `opened` 页（含 records/hasMore/projections/assistantStream）；`Session.installWindow` 用它**整体替换**事件窗口并 `eventSource.replace`。`BoundConversation` 收到 `kind: 'replace'` 就 `assembler.replaceWindow`：清空所有 Context，把整窗事件按 seq 排序后**逐条重新 match**，再从零 build 出所有 target 快照。旧页用 `page()` 取（`readPage`），窗口前的已释放记录先走内存 buffer。

**代码锚点。** `doOpen` @ [packages/api/session-controller/src/client/sessions/session.ts:749](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L749)；`HISTORY_PAGE_OPTIONS` @ [packages/api/session-controller/src/client/sessions/session.ts:55](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L55)；`installWindow` @ [packages/api/session-controller/src/client/sessions/session.ts:803](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L803)；`SessionEventStream` @ [packages/api/session-controller/src/client/transport.ts:151](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L151)；`follow` @ [packages/api/session-controller/src/client/transport.ts:206](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L206)；`readPage` @ [packages/api/session-controller/src/client/transport.ts:258](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L258)；`replaceWindow` @ [packages/client/ui-conversation/src/client/conversation/assembler.ts:251](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L251)；`replace` @ [packages/client/ui-conversation/src/client/conversation/assembly.ts:199](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L199)；`RemoteJournalStream` @ [packages/api/gateway/src/client/journal-stream.ts:90](../../../deepseek-harness/packages/api/gateway/src/client/journal-stream.ts#L90)。

**UI 侧本地状态另存。** 草稿、选中的 View、一次性 focus 请求走 localStorage，key 为 `dsh.conversation` 加 session 后缀；`createConversationStore` 用 `defineStore({ persist })`，`attachPersistence` 做整体 JSON 写入，读侧在 React 发布前用 `readConversationDraft`/`readConversationViewPreference` 取值，`restoredViewRequest` 丢弃没有 `kind` 标签的一次性请求。

**代码锚点。** `createConversationStore` @ [packages/client/ui-conversation/src/client/stores.ts:22](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L22)；`readConversationDraft` @ [packages/client/ui-conversation/src/client/stores.ts:59](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L59)；`readConversationViewPreference` @ [packages/client/ui-conversation/src/client/stores.ts:79](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L79)；`restoredViewRequest` @ [packages/client/ui-conversation/src/client/stores.ts:45](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L45)；`CONVERSATION_STORE_KEY` @ [packages/client/ui-conversation/src/client/stores.ts:8](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L8)；`defineStore` @ [packages/client/store/src/client/index.ts:246](../../../deepseek-harness/packages/client/store/src/client/index.ts#L246)；`attachPersistence` @ [packages/client/store/src/client/index.ts:175](../../../deepseek-harness/packages/client/store/src/client/index.ts#L175)；`createSnapshotStore` @ [packages/client/store/src/client/index.ts:132](../../../deepseek-harness/packages/client/store/src/client/index.ts#L132)；`DefaultConversationViews` @ [packages/client/ui-conversation/src/client/skeleton/DefaultConversationViews.tsx:14](../../../deepseek-harness/packages/client/ui-conversation/src/client/skeleton/DefaultConversationViews.tsx#L14)；`resolveActiveView` @ [packages/client/ui-conversation/src/client/view-selection.ts:15](../../../deepseek-harness/packages/client/ui-conversation/src/client/view-selection.ts#L15)。

**结论（必答第 3 题）。** **两者都用了，但恢复的是「数据 + 折叠」而不是「DOM/组件状态」**：durable 会话窗口由 Host 的 opening snapshot 整体替换，UI 快照靠对已加载窗口的确定性重放（`replaceWindow` 重跑所有 `match`/`start`）重建；只有草稿与 View 偏好在 localStorage 里。Agent Note（`.agents/notes/implemented/architecture/2026-08-09-client-conversation-node-assembly.md` 的「Definition 契约」段）要求 `update` 必须「按逻辑 seq 升序可确定性重放」，正是为了让这条重放路径成立。

**常见误解。** 「刷新会恢复滚动位置与展开状态」。滚动位置只存在内存 `Map`（`chatScroll` 的 `save`/`read` 在 `chatScroll` @ [packages/client/ui-chat/src/client/apply.ts:315](../../../deepseek-harness/packages/client/ui-chat/src/client/apply.ts#L315)，Map 声明于同文件 162 行的 `chatScrollPositions`），展开状态是组件本地 state；跨刷新不保留。

### 阶段 H：HMR（同一 document 内的插件替换）

**做什么。** `client-hmr` 跟随 `pluginEvents` 流：`baseline` 是整张图，`increment` 分 `graph`（重新 `entries.sync`）与 `rebuilt`（单行 `entries.reload(id, rev)`）。Host 侧 `ClientModuleRegistry.rebuilt` 只在 rev 变化时读新字节、重 compose、通知 `onRebuilt`/`onGraphChanged`。

**代码锚点。** `sync` @ [packages/client/modules/src/client/entries.ts:156](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L156)；`reload` @ [packages/client/modules/src/client/entries.ts:184](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L184)；`rebuilt` @ [packages/client/modules/src/index.ts:812](../../../deepseek-harness/packages/client/modules/src/index.ts#L812)；`onGraphChanged` @ [packages/client/modules/src/index.ts:855](../../../deepseek-harness/packages/client/modules/src/index.ts#L855)；`ClientEntries` @ [packages/client/modules/src/client/entries.ts:50](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L50)；`pluginEvents` 的 apply 在 [`packages/client/hmr/src/client/index.ts:88`](../../../deepseek-harness/packages/client/hmr/src/client/index.ts#L88)。

**常见误解。** 「HMR 会重载页面」。注释与代码都表明它是页内 entry 级失效/重建，静态平台模块与 bootstrap 保留页生命周期；`rebuilt` 的 rev 由 mtime/ctime/size 派生，不变则不读字节（[`packages/client/modules/src/index.ts:806-820`](../../../deepseek-harness/packages/client/modules/src/index.ts#L806-L820)）。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `AppWebEntry` | [`packages/client/web/src/boot.ts:23`](../../../deepseek-harness/packages/client/web/src/boot.ts#L23) | 浏览器启动入口类 |
| 2 | `run` | [`packages/client/web/src/boot.ts:51`](../../../deepseek-harness/packages/client/web/src/boot.ts#L51) | 加载→审计→挂载的唯一编排函数 |
| 3 | `prefetchImmediateTier` | [`packages/client/web/src/boot.ts:128`](../../../deepseek-harness/packages/client/web/src/boot.ts#L128) | `immediately` 行的 stage-one 预取 |
| 4 | `bootClient` | [`packages/client/web/src/boot-client.ts:59`](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L59) | 装配 Cordis Loader 并 await 静默 |
| 5 | `assertEntriesActive` | [`packages/client/web/src/boot-client.ts:98`](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L98) | required 失活即 fatal 的审计 |
| 6 | `requiredClientEntryNames` | [`packages/client/web/src/boot-client.ts:26`](../../../deepseek-harness/packages/client/web/src/boot-client.ts#L26) | 8 个必须激活的客户端包 |
| 7 | `mountClient` | [`packages/client/web/src/mount.ts:19`](../../../deepseek-harness/packages/client/web/src/mount.ts#L19) | 依赖 `uiRenderer` 的挂载 fiber |
| 8 | `getStaticModules` | [`packages/client/web/src/seed.ts:30`](../../../deepseek-harness/packages/client/web/src/seed.ts#L30) | Cordis/Zod/client-store 三项静态 seed |
| 9 | `PLATFORM_MODULES` | [`packages/client/web/src/platform.ts:13`](../../../deepseek-harness/packages/client/web/src/platform.ts#L13) | 动态 bundle 的隐式平台外部名 |
| 10 | `applyIndexInjections` | [`packages/client/web/src/apply-injections.ts:18`](../../../deepseek-harness/packages/client/web/src/apply-injections.ts#L18) | 结构化注入表的页面侧解释器 |
| 11 | `BootPage` | [`packages/client/web/src/boot-page.ts:18`](../../../deepseek-harness/packages/client/web/src/boot-page.ts#L18) | framework-free 加载页与失败报告 |
| 12 | `STATE_LABELS` | [`packages/client/web/src/loader-status.ts:28`](../../../deepseek-harness/packages/client/web/src/loader-status.ts#L28) | fiber 状态到加载页标签的投影 |
| 13 | `AppWebEntry` | [`apps/web/src/main.ts:20`](../../../deepseek-harness/apps/web/src/main.ts#L20) | Vite 入口实例化启动类 |
| 14 | `applyIndexInjections` | [`apps/web/src/main.ts:3`](../../../deepseek-harness/apps/web/src/main.ts#L3) | 入口从 dsh-client-web 引入注入解释器 |
| 15 | `connectWorkerHost` | [`apps/web/src/preview.ts:14`](../../../deepseek-harness/apps/web/src/preview.ts#L14) | worker 预览页的载体握手（非 served 路径） |
| 16 | `READY_MARKUP` | [`packages/host/webserver/src/injections.ts:86`](../../../deepseek-harness/packages/host/webserver/src/injections.ts#L86) | boot readiness 的尾部脚本 |
| 17 | `ClientModuleRegistry` | [`packages/client/modules/src/index.ts:665`](../../../deepseek-harness/packages/client/modules/src/index.ts#L665) | Host 侧客户端插件表服务 |
| 18 | `resolveMeta` | [`packages/client/modules/src/index.ts:931`](../../../deepseek-harness/packages/client/modules/src/index.ts#L931) | 从 owning package.json 解析 dsh.client |
| 19 | `compose` | [`packages/client/modules/src/index.ts:860`](../../../deepseek-harness/packages/client/modules/src/index.ts#L860) | 生成 WebBootGraph（entries/batches/rev） |
| 20 | `bootInjections` | [`packages/client/modules/src/index.ts:621`](../../../deepseek-harness/packages/client/modules/src/index.ts#L621) | 图 → index 注入行 |
| 21 | `orderByModuleGraph` | [`packages/client/modules/src/index.ts:570`](../../../deepseek-harness/packages/client/modules/src/index.ts#L570) | external 边的拓扑排序与环拒绝 |
| 22 | `fetchBundle` | [`packages/client/modules/src/index.ts:782`](../../../deepseek-harness/packages/client/modules/src/index.ts#L782) | `/plugins` bundle/asset 路由的实现 |
| 23 | `rebuilt` | [`packages/client/modules/src/index.ts:812`](../../../deepseek-harness/packages/client/modules/src/index.ts#L812) | 单行 bundle 重建后发布新 rev |
| 24 | `onGraphChanged` | [`packages/client/modules/src/index.ts:855`](../../../deepseek-harness/packages/client/modules/src/index.ts#L855) | 图变化的拉模型订阅 |
| 25 | `graphFor` | [`packages/client/modules/src/index.ts:756`](../../../deepseek-harness/packages/client/modules/src/index.ts#L756) | 按 Peer 视角投影图（配置替换） |
| 26 | `ClientModuleSystem` | [`packages/client/modules/src/client/system.ts:125`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L125) | 浏览器侧 lazy-CJS 模块表 |
| 27 | `materialize` | [`packages/client/modules/src/client/system.ts:458`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L458) | 同步执行工厂、拒绝 require 环 |
| 28 | `import` | [`packages/client/modules/src/client/system.ts:633`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L633) | 按 specifier 装载并返回 exports |
| 29 | `prefetch` | [`packages/client/modules/src/client/system.ts:651`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L651) | 只提前触发传输 |
| 30 | `arriveGraphRow` | [`packages/client/modules/src/client/system.ts:412`](../../../deepseek-harness/packages/client/modules/src/client/system.ts#L412) | 按 inject/external 递归到达依赖 |
| 31 | `MainScriptRealm` | [`packages/client/modules/src/client/main-realm.ts:21`](../../../deepseek-harness/packages/client/modules/src/client/main-realm.ts#L21) | 主 Realm 的脚本执行载体 |
| 32 | `createClientModuleSystem` | [`packages/client/modules/src/client/index.ts:41`](../../../deepseek-harness/packages/client/modules/src/client/index.ts#L41) | 由 bootstrap 模块面构造模块系统 |
| 33 | `ClientEntries` | [`packages/client/modules/src/client/entries.ts:50`](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L50) | 页内 entry 控制器（sync/reload） |
| 34 | `sync` | [`packages/client/modules/src/client/entries.ts:156`](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L156) | 应用 HMR 图基线/增量 |
| 35 | `reload` | [`packages/client/modules/src/client/entries.ts:184`](../../../deepseek-harness/packages/client/modules/src/client/entries.ts#L184) | 单行 bundle 热替换 |
| 36 | `parseBootManifest` | [`packages/client/modules/src/client/manifest.ts:294`](../../../deepseek-harness/packages/client/modules/src/client/manifest.ts#L294) | 浏览器解析并校验 boot 图 |
| 37 | `parseDshClient` | [`packages/client/modules/src/client/manifest.ts:238`](../../../deepseek-harness/packages/client/modules/src/client/manifest.ts#L238) | dsh.client 声明解析 |
| 38 | `installConnection` | [`packages/client/connection/src/client/index.ts:229`](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L229) | 安装 connection 服务 |
| 39 | `apply` | [`packages/client/connection/src/client/index.ts:348`](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L348) | 读 `__DSH_TRANSPORT__` 与 page location |
| 40 | `ConnectionController` | [`packages/client/connection/src/client/connection.ts:77`](../../../deepseek-harness/packages/client/connection/src/client/connection.ts#L77) | 连接代/退避/网络状态循环 |
| 41 | `createWebConnectionRpc` | [`packages/client/connection/src/client/rpc.ts:31`](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L31) | unary RPC 的浏览器调用方 |
| 42 | `openConnectionWebSocket` | [`packages/client/connection/src/client/socket.ts:56`](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L56) | 逻辑通道 → ws/wss URL |
| 43 | `ConnectionWebSocketFactory` | [`packages/client/connection/src/client/socket.ts:47`](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L47) | 可替换的物理 socket 工厂 |
| 44 | `connection/reset` | [`packages/client/connection/src/client/index.ts:30`](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L30) | 新代建立后要求缓存重拉的广播 |
| 45 | `RemoteStreamMuxClient` | [`packages/api/gateway/src/client/stream-client.ts:90`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L90) | 逻辑流复用单条 socket 的 mux |
| 46 | `REMOTE_STREAM_MUX_PATH` | [`packages/api/gateway/src/stream-protocol.ts:8`](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L8) | 流 mux 的绝对路径 |
| 47 | `remoteStreamUrl` | [`packages/api/gateway/src/client/stream-client.ts:540`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L540) | 流 socket URL 的解析（含 streamBaseUrl） |
| 48 | `RemoteJournalStream` | [`packages/api/gateway/src/client/journal-stream.ts:90`](../../../deepseek-harness/packages/api/gateway/src/client/journal-stream.ts#L90) | 快照优先开启 + 分页 + 修复 |
| 49 | `SessionEventStream` | [`packages/api/session-controller/src/client/transport.ts:151`](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L151) | 单 Session 事件日志流 |
| 50 | `follow` | [`packages/api/session-controller/src/client/transport.ts:206`](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L206) | 首帧 snapshot→opened |
| 51 | `readPage` | [`packages/api/session-controller/src/client/transport.ts:258`](../../../deepseek-harness/packages/api/session-controller/src/client/transport.ts#L258) | 旧页读取（先 buffer 后 Host） |
| 52 | `doOpen` | [`packages/api/session-controller/src/client/sessions/session.ts:749`](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L749) | 打开事件窗口的入口 |
| 53 | `installWindow` | [`packages/api/session-controller/src/client/sessions/session.ts:803`](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L803) | 用 opening 快照整体替换窗口 |
| 54 | `HISTORY_PAGE_OPTIONS` | [`packages/api/session-controller/src/client/sessions/session.ts:55`](../../../deepseek-harness/packages/api/session-controller/src/client/sessions/session.ts#L55) | 首屏窗口大小与 turnWindow |
| 55 | `ConversationNodeDefinition` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:214`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L214) | 业务「事件→节点」契约（本流程出口锚点） |
| 56 | `ConversationEventRegistry` | [`packages/client/ui-conversation/src/client/conversation/event-registry.ts:13`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L13) | Definition 注册表与 type 路由 |
| 57 | `forEvent` | [`packages/client/ui-conversation/src/client/conversation/event-registry.ts:70`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L70) | 按事件 type 取预计算候选 |
| 58 | `registerFallback` | [`packages/client/ui-conversation/src/client/conversation/event-registry.ts:39`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/event-registry.ts#L39) | 唯一 fallback Definition |
| 59 | `ConversationDefinitionRegistry` | [`packages/client/ui-conversation/src/client/conversation/definition-registry.ts:5`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/definition-registry.ts#L5) | effect 生命周期 + 引用稳定缓存 |
| 60 | `ConversationNodeAssembler` | [`packages/client/ui-conversation/src/client/conversation/assembler.ts:198`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L198) | 每 Session 一个的折叠引擎 |
| 61 | `replaceWindow` | [`packages/client/ui-conversation/src/client/conversation/assembler.ts:251`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L251) | 清空后整窗重放 |
| 62 | `append` | [`packages/client/ui-conversation/src/client/conversation/assembler.ts:279`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L279) | 增量追加一条尾事件 |
| 63 | `matchInput` | [`packages/client/ui-conversation/src/client/conversation/assembler.ts:531`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembler.ts#L531) | 单事件的 match/claim 派发 |
| 64 | `UiConversation` | [`packages/client/ui-conversation/src/client/conversation/assembly.ts:311`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L311) | 根服务：events/views/groups/binding |
| 65 | `binding` | [`packages/client/ui-conversation/src/client/conversation/assembly.ts:368`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L368) | Session 绑定解析与创建 |
| 66 | `BoundConversation` | [`packages/client/ui-conversation/src/client/conversation/assembly.ts:77`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/assembly.ts#L77) | 窗口 → Assembler 的适配层 |
| 67 | `ConversationViewRegistry` | [`packages/client/ui-conversation/src/client/conversation/view-registry.ts:5`](../../../deepseek-harness/packages/client/ui-conversation/src/client/conversation/view-registry.ts#L5) | target builder 注册表 |
| 68 | `inject` | [`packages/client/ui-conversation/src/client/apply.ts:69`](../../../deepseek-harness/packages/client/ui-conversation/src/client/apply.ts#L69) | Conversation 的服务依赖声明 |
| 69 | `apply` | [`packages/client/ui-conversation/src/client/apply.ts:157`](../../../deepseek-harness/packages/client/ui-conversation/src/client/apply.ts#L157) | shell/input/dock 的装配点 |
| 70 | `main.conversation` | [`packages/client/ui-conversation/src/client/apply.ts:341`](../../../deepseek-harness/packages/client/ui-conversation/src/client/apply.ts#L341) | 会话区根槽位注册 |
| 71 | `conversation.view` | [`packages/client/ui-conversation/src/client/apply.ts:402`](../../../deepseek-harness/packages/client/ui-conversation/src/client/apply.ts#L402) | View 列表槽位声明 |
| 72 | `ConversationSession` | [`packages/client/ui-conversation/src/client/skeleton/ConversationSession.tsx:274`](../../../deepseek-harness/packages/client/ui-conversation/src/client/skeleton/ConversationSession.tsx#L274) | 会话面板组件 |
| 73 | `DefaultConversationViews` | [`packages/client/ui-conversation/src/client/skeleton/DefaultConversationViews.tsx:14`](../../../deepseek-harness/packages/client/ui-conversation/src/client/skeleton/DefaultConversationViews.tsx#L14) | 只渲染当前 View 的 `conversation.view` |
| 74 | `registerConversationNodes` | [`packages/client/ui-chat/src/client/conversation-nodes/register.ts:23`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/register.ts#L23) | Chat 全部业务 Definition 的注册入口 |
| 75 | `assistantDefinition` | [`packages/client/ui-chat/src/client/conversation-nodes/assistant.ts:304`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/assistant.ts#L304) | assistant-step 定义（target chat） |
| 76 | `toolDefinition` | [`packages/client/ui-chat/src/client/conversation-nodes/tool.ts:313`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/tool.ts#L313) | tool-call 定义（start/update/buildViewNode） |
| 77 | `turnErrorDefinition` | [`packages/client/ui-chat/src/client/conversation-nodes/turn-error.ts:79`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/turn-error.ts#L79) | turn-error 定义（读 turn/end reason） |
| 78 | `unknownFallbackDefinition` | [`packages/client/ui-chat/src/client/conversation-nodes/fallback.ts:16`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/fallback.ts#L16) | 未认领 append-surface 事件的兜底 |
| 79 | `chatNode` | [`packages/client/ui-chat/src/client/conversation-nodes/common.ts:52`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/common.ts#L52) | Chat 节点构造（key/target/anchorSeq） |
| 80 | `chatViewDefinition` | [`packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts:1234`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts#L1234) | chat target 的 builder 工厂 |
| 81 | `turnDataSource` | [`packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts:154`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/chat-snapshot-builder.ts#L154) | 按 Turn+kind 读节点数据（计划卡片用） |
| 82 | `isVisibleChatNode` | [`packages/client/ui-chat/src/client/contract/chat-visibility.ts:10`](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-visibility.ts#L10) | 隐藏节点不进 flow 的判据 |
| 83 | `registerChatNodeRenderers` | [`packages/client/ui-chat/src/client/chat/register-node-renderers.ts:24`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/register-node-renderers.ts#L24) | `conversation.chat.node` 的 key 注册表 |
| 84 | `ChatNodeSeat` | [`packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx:51`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/ChatNodeSeat.tsx#L51) | 以节点 kind 为 entryKey 的分发点 |
| 85 | `ChatFlow` | [`packages/client/ui-chat/src/client/chat/ChatFlow.tsx:26`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/ChatFlow.tsx#L26) | 流式列表容器（声明 keyed 子槽） |
| 86 | `ChatView` | [`packages/client/ui-chat/src/client/chat/ChatView.tsx:65`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/ChatView.tsx#L65) | chat View 根组件 |
| 87 | `AssistantNodeView` | [`packages/client/ui-chat/src/client/chat/AssistantNodeView.tsx:18`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/AssistantNodeView.tsx#L18) | assistant-step 渲染器 |
| 88 | `TurnErrorNodeView` | [`packages/client/ui-chat/src/client/chat/MessageItem.tsx:457`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/MessageItem.tsx#L457) | turn-error 渲染器 |
| 89 | `UnknownNodeView` | [`packages/client/ui-chat/src/client/chat/MessageItem.tsx:467`](../../../deepseek-harness/packages/client/ui-chat/src/client/chat/MessageItem.tsx#L467) | unknown 节点渲染器 |
| 90 | `apply` | [`packages/client/ui-chat/src/client/apply.ts:91`](../../../deepseek-harness/packages/client/ui-chat/src/client/apply.ts#L91) | Chat 插件装配点 |
| 91 | `apply` | [`packages/client/ui-tool/src/client/apply.ts:31`](../../../deepseek-harness/packages/client/ui-tool/src/client/apply.ts#L31) | Tool 插件装配点（注册 tool-call 节点） |
| 92 | `ToolCallTree` | [`packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:220`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/ToolCallTree.tsx#L220) | 递归调用树根组件 |
| 93 | `callName` | [`packages/client/ui-tool/src/client/tool/ToolCallTree.tsx:18`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/ToolCallTree.tsx#L18) | 按阶段取 wire 工具名 |
| 94 | `readToolview` | [`packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx:26`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx#L26) | 单工具行注册范式（key=read） |
| 95 | `ReadRow` | [`packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx:16`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/read-row.tsx#L16) | read 工具卡片 |
| 96 | `GenericToolCard` | [`packages/client/ui-tool/src/client/tool/toolviews/GenericToolCard.tsx:36`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/GenericToolCard.tsx#L36) | 未命中 key 的通用卡片 |
| 97 | `todoToolview` | [`packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx:81`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx#L81) | todo_write 行注册（key=todo_write） |
| 98 | `TodoRow` | [`packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx:53`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/toolviews/todo-row.tsx#L53) | todo 行组件 |
| 99 | `todoCallDefinition` | [`packages/client/ui-tool/src/client/tool/models/todo-history.ts:39`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L39) | 调用前基线定义（target tool-todo-history） |
| 100 | `todoWriteDefinition` | [`packages/client/ui-tool/src/client/tool/models/todo-history.ts:27`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L27) | todo/write 的 state-only 定义 |
| 101 | `registerTodoHistory` | [`packages/client/ui-tool/src/client/tool/models/todo-history.ts:85`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/todo-history.ts#L85) | 注册写入索引与 view |
| 102 | `classifyTool` | [`packages/client/ui-tool/src/client/tool/models/tool-call-model.ts:138`](../../../deepseek-harness/packages/client/ui-tool/src/client/tool/models/tool-call-model.ts#L138) | 工具名 → 行变体（决定是否程序调用） |
| 103 | `planDefinition` | [`packages/client/ui-plan/src/client/plan-definition.ts:15`](../../../deepseek-harness/packages/client/ui-plan/src/client/plan-definition.ts#L15) | submitted-plan 定义（hidden） |
| 104 | `submittedPlan` | [`packages/client/ui-plan/src/client/plan.ts:33`](../../../deepseek-harness/packages/client/ui-plan/src/client/plan.ts#L33) | 从 exit_plan_mode 参数解析计划 |
| 105 | `PlanCards` | [`packages/client/ui-plan/src/client/PlanCard.tsx:43`](../../../deepseek-harness/packages/client/ui-plan/src/client/PlanCard.tsx#L43) | Turn Tail 里的计划卡片 |
| 106 | `conversation.chat.turnTail` | [`packages/client/ui-plan/src/client/index.ts:80`](../../../deepseek-harness/packages/client/ui-plan/src/client/index.ts#L80) | 计划卡片实际使用的槽位 |
| 107 | `renderSlot` | [`packages/client/ui-renderer/src/client/app.tsx:21`](../../../deepseek-harness/packages/client/ui-renderer/src/client/app.tsx#L21) | 全应用唯一的 root 级槽位渲染 |
| 108 | `mount` | [`packages/client/ui-renderer/src/client/renderer.ts:72`](../../../deepseek-harness/packages/client/ui-renderer/src/client/renderer.ts#L72) | React 根挂载与卸载 |
| 109 | `root` | [`packages/client/ui-layout/src/client/index.ts:202`](../../../deepseek-harness/packages/client/ui-layout/src/client/index.ts#L202) | 内置 root 槽位的唯一注册 |
| 110 | `AppFrame` | [`packages/client/ui-layout/src/client/AppFrame.tsx:142`](../../../deepseek-harness/packages/client/ui-layout/src/client/AppFrame.tsx#L142) | 三栏框架组件 |
| 111 | `entriesOfSlot` | [`packages/client/ui-slots/src/client/index.ts:1430`](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L1430) | keyed cell 赢家投影 |
| 112 | `RenderOpts` | [`packages/client/ui-slots/src/client/index.ts:265`](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L265) | entryKey/fallback 等分发选项 |
| 113 | `UiResponsiveService` | [`packages/client/ui-responsive/src/client/index.ts:43`](../../../deepseek-harness/packages/client/ui-responsive/src/client/index.ts#L43) | 发布 useMediaQuery/useMobile |
| 114 | `useMediaQuery` | [`packages/client/ui-responsive/src/client/index.ts:31`](../../../deepseek-harness/packages/client/ui-responsive/src/client/index.ts#L31) | 全局标准 prop 之一 |
| 115 | `register` | [`packages/client/locale/src/client/index.ts:404`](../../../deepseek-harness/packages/client/locale/src/client/index.ts#L404) | 按 namespace 注册字典 |
| 116 | `bind` | [`packages/client/locale/src/client/index.ts:460`](../../../deepseek-harness/packages/client/locale/src/client/index.ts#L460) | 引用稳定的 t 绑定 |
| 117 | `translate` | [`packages/client/locale/src/client/index.ts:470`](../../../deepseek-harness/packages/client/locale/src/client/index.ts#L470) | fallback 链 + common + key 回落 |
| 118 | `FALLBACK_LOCALE` | [`packages/client/locale/src/client/index.ts:110`](../../../deepseek-harness/packages/client/locale/src/client/index.ts#L110) | 英文双重兜底常量 |
| 119 | `parseLocaleBootstrap` | [`packages/client/locale/src/client/bootstrap.ts:24`](../../../deepseek-harness/packages/client/locale/src/client/bootstrap.ts#L24) | 原生壳注入语言的校验 |
| 120 | `createConversationStore` | [`packages/client/ui-conversation/src/client/stores.ts:22`](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L22) | 草稿/View 偏好持久化声明 |
| 121 | `readConversationViewPreference` | [`packages/client/ui-conversation/src/client/stores.ts:79`](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L79) | 首渲染前读回 View |
| 122 | `restoredViewRequest` | [`packages/client/ui-conversation/src/client/stores.ts:45`](../../../deepseek-harness/packages/client/ui-conversation/src/client/stores.ts#L45) | 丢弃无 kind 的一次性 focus |
| 123 | `defineStore` | [`packages/client/store/src/client/index.ts:246`](../../../deepseek-harness/packages/client/store/src/client/index.ts#L246) | init/persist/actions 声明式 store |
| 124 | `attachPersistence` | [`packages/client/store/src/client/index.ts:175`](../../../deepseek-harness/packages/client/store/src/client/index.ts#L175) | localStorage 整体 JSON 写入 |
| 125 | `createSnapshotStore` | [`packages/client/store/src/client/index.ts:132`](../../../deepseek-harness/packages/client/store/src/client/index.ts#L132) | 无 React 的 observable 引擎 |
| 126 | `resolveActiveView` | [`packages/client/ui-conversation/src/client/view-selection.ts:15`](../../../deepseek-harness/packages/client/ui-conversation/src/client/view-selection.ts#L15) | 存偏好→chat 兜底 |
| 127 | `findUiI18nViolations` | [`scripts/verify-client-ui-i18n.ts:110`](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L110) | 硬编码文案的 AST 判定 |
| 128 | `localeOwner` | [`scripts/verify-client-ui-i18n.ts:69`](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L69) | 字典文件豁免判据 |
| 129 | `sourceFiles` | [`scripts/verify-client-ui-i18n.ts:319`](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L319) | 受检语料发现 |
| 130 | `MINIMUM_CLIENT_UI_SOURCES` | [`scripts/verify-client-ui-i18n.ts:15`](../../../deepseek-harness/scripts/verify-client-ui-i18n.ts#L15) | 语料被收窄即失败的下限 |
| 131 | `checkPackage` | [`scripts/verify-client-domain-graph.ts:54`](../../../deepseek-harness/scripts/verify-client-domain-graph.ts#L54) | 包内 domain 分层检查 |
| 132 | `resolveClientImport` | [`scripts/verify-client-domain-graph.ts:50`](../../../deepseek-harness/scripts/verify-client-domain-graph.ts#L50) | 相对 import 的规范化解析 |
| 133 | `collectClientPackageViolations` | [`scripts/verify-client-packages.ts:297`](../../../deepseek-harness/scripts/verify-client-packages.ts#L297) | dsh.client 声明与模块请求校验 |
| 134 | `client-domain-graph` | [`scripts/run-gates.ts:383`](../../../deepseek-harness/scripts/run-gates.ts#L383) | 分层门禁接线 |
| 135 | `client-ui-i18n` | [`scripts/run-gates.ts:451`](../../../deepseek-harness/scripts/run-gates.ts#L451) | 本地化门禁接线 |
| 136 | `ConversationLocation` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:117`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L117) | 引擎拥有的 Session/Turn/Step 坐标 |
| 137 | `ConversationViewNode` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:141`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L141) | target 中立节点身份（key/kind/id/target/data） |
| 138 | `ChatNodeDataMap` | [`packages/client/ui-chat/src/client/contract/chat-nodes.ts:24`](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-nodes.ts#L24) | Chat 节点 payload 的声明合并表 |
| 139 | `ChatNodeKind` | [`packages/client/ui-chat/src/client/contract/chat-nodes.ts:27`](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-nodes.ts#L27) | 由 payload 表推导的 renderer kind 集合 |
| 140 | `ChatNode` | [`packages/client/ui-chat/src/client/contract/chat-nodes.ts:30`](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-nodes.ts#L30) | kind+data 收紧后的最终节点 |
| 141 | `ToolChatData` | [`packages/client/ui-chat/src/client/contract/chat-nodes.ts:54`](../../../deepseek-harness/packages/client/ui-chat/src/client/contract/chat-nodes.ts#L54) | 根 tool 行 payload（root: ToolCallBlock） |
| 142 | `chatNode` | [`packages/client/ui-chat/src/client/conversation-nodes/common.ts:52`](../../../deepseek-harness/packages/client/ui-chat/src/client/conversation-nodes/common.ts#L52) | 统一构造 target=chat 的最终节点 |
| 143 | `ConversationMatchResult` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:9`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L9) | match 返回的 id/role/exclusive |
| 144 | `ConversationMatchHandler` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:211`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L211) | 单事件匹配函数签名 |
| 145 | `ConversationViewBuilder` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:289`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L289) | 每 Session 增量快照构建器（replace/apply） |
| 146 | `ConversationViewDefinition` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:318`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L318) | target → builder 的注册条目 |
| 147 | `ConversationNodeDefinitionInput` | [`packages/client/ui-conversation/src/client/contract/conversation.ts:277`](../../../deepseek-harness/packages/client/ui-conversation/src/client/contract/conversation.ts#L277) | 接受 match 表形式的注册输入 |
| 148 | `register` | [`packages/client/ui-slots/src/client/index.ts:1268`](../../../deepseek-harness/packages/client/ui-slots/src/client/index.ts#L1268) | 槽位注册；keyed 同 key 同 priority 抛错 |

## 5. 边界说明

**HTTP（unary + bundle + index）。** 所有 unary RPC 是 `POST /api/<endpoint>`，请求体为 `{ type: 'client-request', rpcId, method, payload }`，响应按 `content-type` 分流 JSON 或 `multipart/form-data`；`rpcId` 由调用方生成、响应必须回显同一值，否则视为协议错误（`createWebConnectionRpc` @ [packages/client/connection/src/client/rpc.ts:31](../../../deepseek-harness/packages/client/connection/src/client/rpc.ts#L31)，route 拼装在 45 行，rpcId 校验在 63-65 行）。插件 bundle 与包资源是第三条 HTTP 面：`/plugins` 前缀路由由 `fetchBundle` 回答（[`packages/client/modules/src/index.ts:782`](../../../deepseek-harness/packages/client/modules/src/index.ts#L782)）。index 本身是 Host 渲染出的 HTML，注入表在最后一格放出 `__DSH_BOOT__`（`bootInjections` @ [packages/client/modules/src/index.ts:621](../../../deepseek-harness/packages/client/modules/src/index.ts#L621)）。

**WebSocket。** 只有 Gateway 的逻辑流走 socket，绝对路径 `/api/remote.mux`（`REMOTE_STREAM_MUX_PATH` @ [packages/api/gateway/src/stream-protocol.ts:8](../../../deepseek-harness/packages/api/gateway/src/stream-protocol.ts#L8)），协议由 `https:`/`wss:` 决定（`openConnectionWebSocket` @ [packages/client/connection/src/client/socket.ts:56](../../../deepseek-harness/packages/client/connection/src/client/socket.ts#L56)，协议改写 63-64 行）。一条物理 socket 上 mux 多条逻辑流（`RemoteStreamMuxClient` @ [packages/api/gateway/src/client/stream-client.ts:90](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L90)）；socket 丢失是可重试的 carrier failure，业务错误/协议违规对所在逻辑流是终态（`docs/subsystems/web-client.md:79-89`）。

**不属于本流程。** Host 侧 RPC 生成、Typert 编解码、网关方法分发、`session.follow` 的服务端产出，都属 FLOW-10（`docs/10-api-typert-and-host.md`）；本文只在「浏览器拿到什么」这一侧引用它们。design token 细节只列入口：`packages/client/ui-theme/src/styles/`（`docs/web-styling.md:5`），本文不展开。

**载体差异。** served Web 用 `document.baseURI` 与浏览器 cookie 的 WebSocket；desktop 由 preload 提供 `dshDesktopBoot.ready()` 与 `streamBaseUrl`（[`apps/web/src/main.ts:24-35`](../../../deepseek-harness/apps/web/src/main.ts#L24-L35)）；worker 预览页用 `connectWorkerHost` 装 `__DSH_TRANSPORT__`（`connectWorkerHost` @ [apps/web/src/preview.ts:14](../../../deepseek-harness/apps/web/src/preview.ts#L14)；该全局的写入在 `__DSH_TRANSPORT__` @ [packages/experimental/webworker-runtime/src/client/index.ts:159](../../../deepseek-harness/packages/experimental/webworker-runtime/src/client/index.ts#L159)）。这三条共用一个 `Connection` 插件，不 fork（`ClientTransportHooks` 的注释写明这一点，[`packages/client/connection/src/client/index.ts:86-122`](../../../deepseek-harness/packages/client/connection/src/client/index.ts#L86-L122)）。

## 6. 与其他流程的衔接

- **H-RPC-TO-CLIENT（FLOW-10 → 本文，in）。** Host 侧完成 RPC/流式通道与 boot 注入后，浏览器侧从 `ClientModuleRegistry` 产出的 `WebBootGraph` 起步（`ClientModuleRegistry` @ [packages/client/modules/src/index.ts:665](../../../deepseek-harness/packages/client/modules/src/index.ts#L665)）；注入表经 `bootInjections`（同文件 621）落到 index，客户端 `AppWebEntry` 消费。URL 规则、rpcId 方向、取消语义由 FLOW-10 定义，本文只描述消费侧。
- **H-TURN-TO-UI（FLOW-03 → 本文，in）。** `ReactLoopAgent`（`ReactLoopAgent` @ [packages/core/agent-loop/src/agent.ts:111](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L111)）产生的 `turn/*`、`step/*`、`tool/*`、`assistant/*` 以及 Client-only `assistant/live-chunk`，是 `ConversationNodeDefinition` 的唯一输入；DEFINITION 的 `match` 只读当前事件，`update` 折叠一条 Match，保证按 seq 升序可确定性重放（第 3 节阶段 E/G）。

## 7. open_questions

1. `graphFor` 对非 owner Peer 用每行 schema 默认值替换 synced config（[`packages/client/modules/src/index.ts:756`](../../../deepseek-harness/packages/client/modules/src/index.ts#L756)）。served Web 页面在浏览器里的 principal 判定路径（何时是 owner）未实测，只读到 `webserver/index-inject` 用 `peer.principal` 取值（同文件 737-739）。
2. Desktop 载体：`dshDesktopBoot.ready()` 返回的 `injections` 与 `streamBaseUrl` 由 `applyIndexInjections` 与 `remoteStreamUrl` 消费（[`packages/api/gateway/src/client/stream-client.ts:540`](../../../deepseek-harness/packages/api/gateway/src/client/stream-client.ts#L540)），但 desktop 侧生成逻辑不在本次只读核对范围内。
3. `trajectory` 与 `chat` 是两个并行 target（[`packages/client/ui-trajectory/src/client/trajectory-assistant-definition.ts:333`](../../../deepseek-harness/packages/client/ui-trajectory/src/client/trajectory-assistant-definition.ts#L333)）。本流程只核对 chat 的 kind 集合，两者是否有意共享 kind 名（影响 keyed 渲染器可否复用）未验证。
