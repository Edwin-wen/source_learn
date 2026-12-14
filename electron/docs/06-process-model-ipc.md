---
doc_id: FLOW-06
title: 进程间通信（Mojo IPC）与 utility 进程模型
owner: electron-ipc
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "api.mojom 的 ElectronApiIPC / ElectronRenderer / ElectronFrame 三个接口、ipc_dispatch 的 C++ 分发、ipcMain/ipcRenderer 的 JS 面、MessagePort/MessageChannelMain、utilityProcess + NodeService、service worker 的 IPC 差异"
scope_out:
  - "绑定层机制（NODE_LINKED_BINDING_CONTEXT_AWARE 宏与 5 张注册表如何把 C++ 变成 JS 对象，见 FLOW-02）；preload 脚本执行与 contextBridge（见 FLOW-07）"
entry_anchor: "ElectronApiIPC @ shell/common/api/api.mojom:108"
exit_anchor:  "NODE_LINKED_BINDING_CONTEXT_AWARE @ shell/browser/api/electron_api_ipc_dispatch.cc:918"
handoff:
  - anchor: H-IPC-MOJOM
    peer: FLOW-07
    dir: out
  - anchor: H-BINDING-TABLE
    peer: FLOW-02
    dir: in
  - anchor: H-PRELOAD
    peer: FLOW-07
    dir: in
open_questions:
  - "`--utility-sub-type=node.mojom.NodeService` 这个字符串本身由 Chromium 的 ServiceProcessHost 写入（本树 grep 只命中 electron_main_win.cc:45-46 的定义与一处测试基线），Chromium 侧的赋值点不在本仓库内（上游源码树未包含在 /home/edwin/SourceCode），标注「未确认」。"
  - "service worker 线程上走 Mojo `[Sync]` 的实际可用性：代码路径存在（sw handler 的 MessageSync 分支），但 worker 线程是否允许同步 Mojo 调用未实测，标注「未确认」。"
  - "`MessageHost` 是五个 method 里唯一没有 `bool internal` 参数、也不经过 frame/webContents 目标表的；注释只说明它是 `<webview>` 的 host 通道，是否刻意保持不对称未说明，标注「未确认」。"
  - "H-IPC-MOJOM 的双向闭合尚未成立：本文声明 -> FLOW-07/out，但 FLOW-07（07-renderer-preload.md）本轮尚未产出，结构校验会因此报 1 条 handoff 未闭合。这是排期问题不是内容缺失；FLOW-07 交付时需在其 front-matter 声明 H-IPC-MOJOM -> FLOW-06/in。"
---

# 进程间通信（Mojo IPC）与 utility 进程模型

> 范围：`shell/common/api/api.mojom` 的三个 IPC 接口、`shell/browser/api/electron_api_ipc_dispatch.cc`
> （918 行，本仓库 IPC 的唯一分发实现）、`lib/browser/ipc-dispatch.ts` 起的整条 JS 面、
> `MessagePort`/`MessageChannelMain`、`utilityProcess` + `node.mojom.NodeService`、service worker 的 IPC。
>
> 锚点写法 `[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`。

---

## 1. 一句话总览

Electron 的跨进程通信只有**一条 Mojo 缝**：渲染进程（及 service worker）的 `ipcRenderer` 把结构化克隆后的参数
打到**按 frame 关联**的 Mojo 接口 `ElectronApiIPC` 上；主进程侧不再由 JS 监听器扇出，而是由 C++ 的
`api::ipc_dispatch` **反向**把事件 `emit` 到启动时一次性注入的两个 JS 对象 `ipcMain` / `ipcMainInternal` 上
（[api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) →
[electron_api_ipc_dispatch.cc:586](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L586)）；
utility 进程则是「Chromium 的 `utility` 进程 + `node.mojom.NodeService` 这个 Mojo 服务」，
用一条**独立的** MessagePort（`parentPort`）承载消息，而不是复用 `ElectronApiIPC`。

三句话概括三个最容易被读反的点：

1. `ipcMain` **不是**消息入口，它是一个纯 JS 的 `EventEmitter` 子类；消息入口在 C++（`ipc_dispatch`），
   C++ 反过来持有它（注入发生在 [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7)）。
2. `ipcMain` 与 `ipcMainInternal` 是**两个不同的对象、两张不同的事件表**，`internal: true` 就是选表开关，
   这是 Electron 自己的内部控制通道（`BROWSER_PRELOAD_ERROR`、guest view RPC）不被应用代码看见/伪造的机制。
3. `MessagePort` **不走** `ElectronApiIPC`：它是 `mojo::Connector` 上的一条点对点消息管道，
   消息不经过主进程转发（[message_port.cc:110](../../../electron/shell/browser/api/message_port.cc#L110)）。

---

## 2. 时序图

### 2.1 `ipcRenderer.send` → Mojo → `ipcMain.on`（含启动期注入）

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户代码 (renderer main world / preload)
  participant JS as ipcRenderer (native emitter)
  participant MO as ElectronApiIPC<br/>Mojo associated interface
  participant H as ElectronApiIPCHandlerImpl<br/>(browser, per RenderFrameHost)
  participant D as api::ipc_dispatch<br/>(browser C++)
  participant M as ipcMain (JS EventEmitter)

  Note over D,M: 启动期一次性反转注入<br/>ipc-dispatch.ts:7 → setup({ipcMain, ipcMainInternal})<br/>→ Setup() 存成 v8::Global
  U->>JS: ipcRenderer.send('ch', a, b)
  JS->>JS: EmitterMethods::Send 取 transport/internal/channel, 其余参数打包成 array
  JS->>JS: IPCBase::SendMessage → SerializeV8Value → electron::SerializedValue
  JS->>MO: remote->Message(internal, channel, message)
  MO->>H: 关联接口送达 (与 frame 的导航消息同序)
  H->>H: MakeIPCEvent() 造 api::IpcMainEvent
  H->>D: ipc_dispatch::Message(isolate, wc, event, internal, channel, args, sync=false)
  D->>D: 一个 DispatchScope 包住整次分发 (context + node CallbackScope + microtasks)
  alt internal == true
    D->>M: 只 emit 到 ipcMainInternal
  else internal == false
    D->>U: webContents.emit('ipc-message', event, channel, ...args)
    D->>D: CollectFrameTargets: senderFrame.ipc → webContents.ipc → ipcMain
    D->>M: Emit(target, argv) 逐个 emit (ipcMain 是最后一个)
  end
  M-->>U: ipcMain.on('ch', fn) 的 fn(event, ...args) 执行
  D->>D: NotifySessionObservers: 还有监听者时补发 Session 的 '-ipc-message'
```

### 2.2 `utilityProcess.fork()` 的进程从哪来

```mermaid
flowchart TD
  A["app: utilityProcess.fork(modulePath, args)"] --> B["lib/browser/api/utility-process.ts:93<br/>_fork({options, modulePath, args})"]
  B --> C["electron_browser_utility_process<br/>binding, _fork @ :764"]
  C --> D["UtilityProcessWrapper::Create @ :644<br/>填 node::mojom::NodeServiceParams @ :667"]
  D --> E["ctor @ :109<br/>ServiceProcessHost::Launch @ :234"]
  E --> F["Chromium 起 utility 子进程<br/>--type=utility --utility-sub-type=node.mojom.NodeService"]
  F --> G["ElectronContentUtilityClient::<br/>RegisterMainThreadServices @ :134"]
  G --> H["services.Add(RunNodeService) @ :155<br/>→ new NodeService @ :103"]
  H --> I["NodeBindings(kUtility) + CreateEnvironment<br/>+ LoadEnvironment @ :235"]
  I --> J["internal/electron/js2c/utility_init<br/>= lib/utility/init.ts"]
  J --> K["createParentPort @ :33<br/>（独立 MessagePort，不走 ElectronApiIPC）"]
  K --> L["runEntryPointWithESMLoader @ :58<br/>跑用户 modulePath"]
  E -.->|pending_receiver| H
  L -.->|parentPort.postMessage| A
```

---

## 3. 分阶段详解

### 3.1 阶段 0：启动期的一次性反转注入（为什么需要 `setup()`）

`ipcMain` / `ipcMainInternal` 的**实体**在 JS 里：

| 对象 | 定义 | 是什么 |
| --- | --- | --- |
| `ipcMain` | [ipc-main.ts:3](../../../electron/lib/browser/api/ipc-main.ts#L3) | `new IpcMainImpl()`，即 `EventEmitter` 子类 |
| `ipcMainInternal` | [ipc-main-internal.ts:3](../../../electron/lib/browser/ipc-main-internal.ts#L3) | 另一个 `new IpcMainImpl()` |
| `IpcMainImpl` | [ipc-main-impl.ts:5](../../../electron/lib/browser/ipc-main-impl.ts#L5) | 只有 `handle`/`handleOnce`/`removeHandler` 与 `_invokeHandlers: Map`（[第 6 行](../../../electron/lib/browser/ipc-main-impl.ts#L6)） |

C++ 侧在 `ipc_dispatch` 里存一个进程级单例 `Registry`（[electron_api_ipc_dispatch.cc:37](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L37)），
三个 `v8::Global`：`ipc_main`、`ipc_main_internal`、`promise_constructor`。

注入路径只有一条：

```
lib/browser/init.ts:53   require('@electron/internal/browser/ipc-dispatch')
        ↓
ipc-dispatch.ts:7        process._linkedBinding('electron_browser_ipc_dispatch')
                             .setup({ ipcMain, ipcMainInternal })
        ↓
electron_api_ipc_dispatch.cc:889      void Setup(isolate, options)
        ↓                 :892-895 options.Get("ipcMain"/"ipcMainInternal") → v8::Global::Reset
                          :899-903 顺手抓 %Promise% 构造器
```

**为什么方向是「JS 交给 C++」，而不是「C++ 提供 ipcMain」？**

1. `ipcMain` 的状态全在 JS（`_invokeHandlers` 是 `v8::Map`、`'error'` 空监听在构造器里注册
   [ipc-main-impl.ts:12](../../../electron/lib/browser/ipc-main-impl.ts#L12)）。用 C++ 另造一个等价物会**造出第二个对象**，
   `require('electron').ipcMain` 与内部分发用的也就不是同一个东西了——这正是要避免的。
2. 分发逻辑必须留在 C++（性能与正确性，见 3.2 / 3.3），于是 C++ 需要「别人的对象」，
   依赖方向天然是倒的：只能由持有者（JS init bundle）主动交一次。
3. 只交一次、存成 `v8::Global`，之后每条消息只是解引用 + 一次 `Emit`；
   若改成每条消息去 `require('electron').ipcMain`，就退回到「每次分发都做一次模块解析 + 属性读」。
4. 注入完成前 C++ 是「不可分发」状态：每个入口都先查
   [ipc_dispatch::IsReady](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L579)（调用点在
   [handler:58](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L58)），
   没注入就**静默丢弃**而不是 `CHECK`。实际运行时不可能撞上：`browser_init` 在
   [init.ts:53](../../../electron/lib/browser/init.ts#L53) 就完成注入，而那时还没有任何渲染进程。

**这个反转是重构的产物，不是从一开始就这样**：commit `7b0696681c`（PR #53861，`perf: dispatch IPC to its
JavaScript listeners natively`）之前，每条消息都是由 Session 上的一个 JS 监听器读 hidden 内部标志、
每条消息现造 `reply()`/`returnValue` 闭包、再逐目标 `emit` 四次；现在事件是
`api::IpcMainEvent`，属性是实例模板上的 native data property（`ports`/`frameTreeNodeId`/`processId`/
`frameId`/`senderFrame`/`sender`/`type`，见
[electron_api_ipc_event.cc:134](../../../electron/shell/browser/api/electron_api_ipc_event.cc#L134) 起）。
`process._linkedBinding('electron_browser_ipc_dispatch')` 就是为这次重构新增的绑定
（注册表里的位置：[node_bindings.cc:74](../../../electron/shell/common/node_bindings.cc#L74)）。

### 3.2 阶段 1：`ipcRenderer.send` → `ipcMain.on` 的完整跳数（7 跳 + 1 次启动注入）

以 `ipcRenderer.send('ch', a)` 为例，逐跳给行号。

| 跳 | 位置 | 发生了什么 |
| ---: | --- | --- |
| H0（启动期一次） | [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7) → [electron_api_ipc_dispatch.cc:889](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L889) | 把 `ipcMain`/`ipcMainInternal` 存进 `Registry`，`IsReady()` 从此为真 |
| H1 | [ipc-renderer.ts:1](../../../electron/lib/renderer/api/ipc-renderer.ts#L1) → [electron_api_ipc_renderer.cc:465](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L465) → [第 367 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L367) | `ipcRenderer` 由 `electron_renderer_ipc` 绑定造出；`send` 是 `CreateEmitter` 装在**原型**上的 native 函数，回调是 `EmitterMethods::Send` |
| H2 | [electron_api_ipc_renderer.cc:374](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L374) → [第 76 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L76) | `Send` 从函数的 data 对象里取出 `transport` 与 `internal` 标志、校验第 0 参是 channel，其余参数收成 array，转交 `IPCBase::SendMessage` |
| H3 | [electron_api_ipc_renderer.cc:89](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L89) | `SerializeV8Value` 做结构化克隆（:86）后 `electron_ipc_remote_->Message(internal, channel, message)`；该 remote 是 `IPCRenderFrame` 构造时从 RenderFrame 的关联接口取的（[第 239 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L239)） |
| H4 | [electron_browser_client.cc:1939](../../../electron/shell/browser/electron_browser_client.cc#L1939) → [electron_api_ipc_handler_impl.cc:191](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L191) → [第 48 行](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L48) | 接口在 browser 侧按 **RenderFrameHost** 注册；消息落到 `ElectronApiIPCHandlerImpl::Message`，先 `MakeIPCEvent`（[第 158 行](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L158)）再造事件，然后 `IsReady()` 校验 |
| H5 | [electron_api_ipc_handler_impl.cc:60](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L60) → [electron_api_ipc_dispatch.cc:586](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L586) | 进入 `ipc_dispatch::Message`：一个 `DispatchScope`（[第 511 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L511)）包住整次分发，事件按需加装饰（sync 加 `returnValue` [第 614 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L614)、非 internal 加 `reply` [第 616 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L616)），`BuildArgv` 拼成 `[channel, event, ...args]`（[第 123 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L123)） |
| H6 | [electron_api_ipc_dispatch.cc:641](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L641) → [第 649 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L649) → [第 556 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L556) | 先 `webContents.emit('ipc-message', ...)`，再 `CollectFrameTargets` 收集：`senderFrame.ipc`（[第 548 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L548)）→ `webContents.ipc`（[第 555 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L555)）→ **`ipcMain`（最后）** |
| H7 | [electron_api_ipc_dispatch.cc:653](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L653) → [ipc-main.ts:3](../../../electron/lib/browser/api/ipc-main.ts#L3) | 对每个目标 `Emit`（本质是 `target.emit(...)`，见 [第 102 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L102)）；`ipcMain` 是普通 `EventEmitter`，于是 `ipcMain.on('ch', fn)` 的 `fn(event, ...args)` 被调用 |
| H8（旁路观察者） | [electron_api_ipc_dispatch.cc:665](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L665) | 分发完才判断 Session 上是否还有 `'-ipc-message'` 监听者，有才补发（Devtron 之类的 IPC 检查器靠它活着） |

要点：

- **`ipcMain` 是最后一个目标**，顺序固定为 `senderFrame.ipc` → `webContents.ipc` → `ipcMain`；
  且 frame 目标是在 WebContents 监听器**跑完之后**才查的（注释在
  [第 645 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L645)），
  这样监听器里现场创建的 `event.senderFrame.ipc` 也能收到本条消息。
- **整次分发只有一个 `node::CallbackScope` + 一个 `MicrotasksScope`**（`DispatchScope`，[第 511 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L511)），
  所以四个目标里排入的 microtask 仍然只在分发表闭包时跑一次——这是为了保持「老实现只有一个 JS 监听器」时的
  microtask 时机。
- `internal == true` 时 H6/H7 塌缩成一次 `emit` 到 `ipcMain_internal`（[第 624 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L624)），
  **不碰** WebContents、不碰 frame 目标。

### 3.3 阶段 2：C++ 分发目标表（frame / service worker 两条收集器）

`internal == false` 时目标由两个收集器决定，区别就在「消息的发送者有没有 render frame」：

| 发送者 | 收集器 | 目标列表 | 会不会到 `ipcMain` |
| --- | --- | --- | --- |
| 渲染进程的 frame | `CollectFrameTargets`（[第 537 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L537)） | `senderFrame.ipc` → `webContents.ipc` → `ipcMain` | **会**（最后） |
| service worker | `CollectServiceWorkerTargets`（[第 560 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L560)） | 只有 `ServiceWorkerMain.ipc` | **不会**（列表里根本不加 `ipcMain`） |

`CollectServiceWorkerTargets` 的实现值得单独看：它从 `api::Session` 拿 `ServiceWorkerContext`，再用
`version_id` 去查 `ServiceWorkerMain`（[第 569 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L569)），
拿不到（worker 已销毁）就直接不给目标——**消息静默丢弃**，而不是报错。这一条直接决定了 3.6 里
service worker 的语义差异。

`internal == true` 时两个收集器都不使用，目标固定为 `[ipcMainInternal]`（Message 走
[第 624 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L624)，Invoke 走
[第 692 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L692) 的 `targets.push_back`）。

### 3.4 阶段 3：反向通道（browser → renderer）

反方向是**另一个** interface，不要和 `ElectronApiIPC` 混：

| 接口 | 方向 | 方法 | 用途 |
| --- | --- | --- | --- |
| `ElectronRenderer`（[api.mojom:80](../../../electron/shell/common/api/api.mojom#L80)） | browser → renderer | `Message`（[第 81 行](../../../electron/shell/common/api/api.mojom#L81)）、`ReceivePostMessage`（[第 86 行](../../../electron/shell/common/api/api.mojom#L86)）、`TakeHeapSnapshot`（[第 88 行](../../../electron/shell/common/api/api.mojom#L88)） | `webContents.send` / `frame.send` / `ipcRenderer` 收消息 / heap snapshot |
| `ElectronFrame`（[api.mojom:52](../../../electron/shell/common/api/api.mojom#L52)） | browser → renderer | `SetStartupData`、`ExecuteJavaScript`、`InsertCSS`、`InsertText`、`SetVisualZoomLevelLimits`、`ReceiveSharedTexture` | 与 frame 强绑定、需要和导航同序的操作 |

链路上行：`webContents.send`（[electron_api_web_contents.cc:6078](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6078)）
→ 取主 frame → `WebFrameMain::DeliverMessage`（[electron_api_web_frame_main.cc:440](../../../electron/shell/browser/api/electron_api_web_frame_main.cc#L440)）
→ `GetRendererApi()->Message(...)`（[第 451 行](../../../electron/shell/browser/api/electron_api_web_frame_main.cc#L451)）。
renderer 侧实现是 `ElectronApiServiceImpl`（[electron_api_service_impl.cc:201](../../../electron/shell/renderer/electron_api_service_impl.cc#L201)），
它最终调 `ipc_native::EmitIPCEvent`（[electron_ipc_native.cc:40](../../../electron/shell/renderer/electron_ipc_native.cc#L40)），
从 global 的私有键 `ipcNative`（[第 21 行](../../../electron/shell/renderer/electron_ipc_native.cc#L21)，
由 [electron_api_ipc_renderer.cc:492](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L492) 写入）
取回 `ipcRenderer`/`ipcRendererInternal` 再 `emit`。

**这条「从 global 私有键取 emitter」的写法解释了一个常见现象**：没跑过 preload 的 context 里取不到
`ipcNative`，`EmitIPCEvent` 直接返回（[第 53 行](../../../electron/shell/renderer/electron_ipc_native.cc#L53)），
所以 `ipcRenderer` 收不到任何东西——不是接口没连上，而是那个 realm 里没有监听者。

### 3.5 阶段 4：utility 进程 —— `fork()` 怎么起、`NodeService` 干什么

**JS 面**只有薄薄一层：[utility-process.ts:93](../../../electron/lib/browser/api/utility-process.ts#L93) 调
`_fork({ options, modulePath, args })`，绑定名 `electron_browser_utility_process`
（注册表位置 [node_bindings.cc:96](../../../electron/shell/common/node_bindings.cc#L96)，`_fork` 在
[electron_api_utility_process.cc:764](../../../electron/shell/browser/api/electron_api_utility_process.cc#L764)）。

**C++ 面**（`UtilityProcessWrapper`）：

1. `Create`（[第 644 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L644)）要求 `app` 已 ready，
   然后把选项填进 `node::mojom::NodeServiceParams`（[第 667 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L667)）：
   `script` / `args` / `exec_args` / `port` / `url_loader_factory_params`。
2. 构造器（[第 109 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L109)）先处理 stdio 管道，
   然后 `content::ServiceProcessHost::Launch(receiver, Options()...)`（[第 234 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L234)）
   ——**进程不是 Electron 自己 `fork` 的**，是把手里的 `PendingReceiver<node::mojom::NodeService>`
   交给 Chromium 的 service process 机制，由它按接口上的 `[ServiceSandbox=...kNoSandbox]`
   （[node_service.mojom:41](../../../electron/shell/services/node/public/mojom/node_service.mojom#L41)）决定沙箱与命令行。
3. `parentPort` 用一条**独立的** `MessagePortDescriptorPair` + `mojo::Connector`（[第 274 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L274)），
   注释明说这么做是为了「排队消息不阻塞其它接口」。
4. 最后 `node_service_remote_->Initialize(params, client_remote)`（[第 287 行](../../../electron/shell/browser/api/electron_api_utility_process.cc#L287)）
   才真正让子进程开始建 Node 环境。

**子进程侧**（为什么必须是 utility 进程）：

- `ElectronContentUtilityClient::RegisterMainThreadServices`（[electron_content_utility_client.cc:134](../../../electron/shell/utility/electron_content_utility_client.cc#L134)）
  在这一进程里把 `RunNodeService` 注册进 Mojo `ServiceFactory`（[第 155 行](../../../electron/shell/utility/electron_content_utility_client.cc#L155)），
  `RunNodeService` 就是 `new electron::NodeService(receiver)`（[第 102 行](../../../electron/shell/utility/electron_content_utility_client.cc#L102)）。
- `NodeService::NodeService`（[node_service.cc:103](../../../electron/shell/services/node/node_service.cc#L103)）第一件事是
  `NodeBindings::Create(BrowserEnvironment::kUtility, uv_default_loop())`——**utility 进程的绑定表**是
  `ELECTRON_UTILITY_BINDINGS`（[node_bindings.cc:130](../../../electron/shell/common/node_bindings.cc#L130)，5 条：
  `event_emitter`/`system_preferences`/`net`/prompt-api/`parent_port`），
  `ProcessType()` 返回 `"utility"`（[第 1058 行](../../../electron/shell/common/node_bindings.cc#L1058)），
  于是执行的是 `internal/electron/js2c/utility_init` = [lib/utility/init.ts](../../../electron/lib/utility/init.ts)。
- `NodeService::Initialize`（[第 131 行](../../../electron/shell/services/node/node_service.cc#L131)）里依次：
  URL loader factory（:140）、`JsEnvironment`（:154）、`node_bindings_->Initialize`（:165）、
  `ParentPort::GetInstance()->Initialize(params->port)`（[第 172 行](../../../electron/shell/services/node/node_service.cc#L172)）、
  `CreateEnvironment`（:186）、`electron_bindings_->BindTo`（:216）、把入口脚本塞进
  `process._serviceStartupScript`（:220，读取点是 [init.ts:8](../../../electron/lib/utility/init.ts#L8)），
  最后 `LoadEnvironment`（[第 235 行](../../../electron/shell/services/node/node_service.cc#L235)）。
- JS 侧建出 `parentPort`（[init.ts:33](../../../electron/lib/utility/init.ts#L33)，绑定 `electron_utility_parent_port`，
  `createParentPort` 在 [parent_port.cc:173](../../../electron/shell/services/node/parent_port.cc#L173)），
  然后 `runEntryPointWithESMLoader`（[init.ts:58](../../../electron/lib/utility/init.ts#L58)）跑用户模块。

**`NodeService` 的角色一句话**：它是「Chromium utility 进程」与「Node.js 运行时」之间的适配层——
负责建 Node 环境、装 Electron 扩展绑定、把 `parentPort` 挂进进程、并把 `process.exit` 转成
Mojo 断连原因 `process_exit_termination`（[node_service.cc:199](../../../electron/shell/services/node/node_service.cc#L199) 起的 exit handler），
主进程靠这个原因把 `exit` 事件发得干净（[electron_api_utility_process.cc:308](../../../electron/shell/browser/api/electron_api_utility_process.cc#L308) 之后）。

**`--utility-sub-type=node.mojom.NodeService` 在哪判断**：本树里**只有一处**做字符串比较，
而且不是判断「我是 Node 进程」，而是判断「**不是** Node 进程就跳过 CRT 退出」：

```
shell/app/electron_main_win.cc:44  const char kUtilityProcess[]   = "utility";
shell/app/electron_main_win.cc:45  const char kUtilitySubType[]   = "utility-sub-type";
shell/app/electron_main_win.cc:46  const char kNodeService[]      = "node.mojom.NodeService";
shell/app/electron_main_win.cc:232 if (process_type == kUtilityProcess &&
shell/app/electron_main_win.cc:233     command_line->GetSwitchValueASCII(kUtilitySubType) != kNodeService) {
shell/app/electron_main_win.cc:234   base::Process::TerminateCurrentProcessImmediately(rc);
shell/app/electron_main_win.cc:235 }
```

含义：Windows 上普通 utility 进程退出时，系统 DLL 的 `DLL_PROCESS_DETACH` 会崩，
所以**非** Node 的 utility 进程走「立刻终止、不跑 CRT 退出」；Node utility 进程要保留正常退出，
因为它加载的原生插件依赖 `DLL_PROCESS_DETACH` / atexit 钩子。这个 sub-type 字符串本身是 Chromium
`ServiceProcessHost` 按 `node::mojom::NodeService::Name_` 写进去的（见 `open_questions` 第 1 条）。

### 3.6 阶段 5：service worker 的 IPC 与 renderer 的差异

service worker 没有 render frame，于是**整条链路换了一套宿主**，但接口名仍然复用 `ElectronApiIPC`：

| 维度 | 普通 renderer frame | service worker |
| --- | --- | --- |
| browser 侧注册 | `RegisterAssociatedInterfaceBindersForRenderFrameHost`（[electron_browser_client.cc:1927](../../../electron/shell/browser/electron_browser_client.cc#L1927)）→ `AddInterface<mojom::ElectronApiIPC>`（[第 1939 行](../../../electron/shell/browser/electron_browser_client.cc#L1939)） | `RegisterAssociatedInterfaceBindersForServiceWorker`（[第 1896 行](../../../electron/shell/browser/electron_browser_client.cc#L1896)）→ `AddInterface`（[第 1900 行](../../../electron/shell/browser/electron_browser_client.cc#L1900)），绑到 `ElectronApiSWIPCHandlerImpl::BindReceiver`（[electron_api_sw_ipc_handler_impl.cc:212](../../../electron/shell/browser/electron_api_sw_ipc_handler_impl.cc#L212)） |
| handler 身份 | 一个 `RenderFrameHost` 一个 | `(render_process_id, version_id)`，同一个 RPH 下多个版本共存 |
| 事件对象 | `IpcMainEvent`（有 `processId`/`frameId`/`senderFrame`） | `IpcMainServiceWorkerEvent`（有 `session`/`versionId`，没有 frame 相关属性） |
| 分发目标 | frame.ipc → webContents.ipc → **ipcMain** | 只有 `ServiceWorkerMain.ipc`（`CollectServiceWorkerTargets`，[electron_api_ipc_dispatch.cc:560](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L560)） |
| 到 `ipcMain`？ | 会 | **不会**，`spec/api-service-worker-main.spec.ts:379` 有断言 |
| `sendToHost` | 可用（`<webview>` host 通道） | `NOTIMPLEMENTED()`（[sw handler:161](../../../electron/shell/browser/electron_api_sw_ipc_handler_impl.cc#L161)，注释「Service workers have no `<webview>`」） |
| renderer 侧绑定 | RenderFrame 的关联接口（[electron_api_ipc_renderer.cc:239](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L239)） | ServiceWorkerContextProxy 的关联接口（[第 290 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L290)），transport 类是 `IPCServiceWorker`（[第 276 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276)） |
| 落地 context | `renderer_client_->GetContext(frame, isolate)`（页面/isolated world） | 只在 **preload realm** 的 context 里 emit（[service_worker_data.cc:38](../../../electron/shell/renderer/service_worker_data.cc#L38) 起，取不到 preload realm 就直接返回） |

一句话：**service worker 的 IPC 是一条「Session 级、只到 `ServiceWorkerMain.ipc`、且只在 preload realm 里可见」的支线**，
它连 `ipcMain` 都不会打扰——所以应用代码想接管 service worker 消息，必须显式拿那个 worker 的 `.ipc` 对象。

---

## 4. 四个 Mojo method、`internal` 双表、MessagePort 与普通 IPC 的横向对比

### 4.1 `ElectronApiIPC` 的 method 矩阵

`ElectronApiIPC` 定义在 [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108)，五个 method：

| method | 定义 | 有回复 | 渲染侧入口 | 主进程分发函数 | 事件装饰 | 适用场景 |
| --- | --- | --- | --- | --- | --- | --- |
| `Message` | [第 111 行](../../../electron/shell/common/api/api.mojom#L111) | 否 | `ipcRenderer.send` | `ipc_dispatch::Message`（[第 586 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L586)），`sync=false` | 非 internal 时加 `event.reply`（[第 616 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L616)） | 单向通知，最常用；`event.reply(...)` 内部走 `sender.sendToFrame`（[第 183 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L183) 起） |
| `Invoke` | [第 118 行](../../../electron/shell/common/api/api.mojom#L118) | 是（`InvokeResult` union） | `ipcRenderer.invoke` | `ipc_dispatch::Invoke`（[第 669 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L669)） | 无 `returnValue`；回复走 `ReplyChannel` | 请求/响应；handler 从 `_invokeHandlers` 查（[第 392 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L392)），支持 async |
| `ReceivePostMessage` | [第 123 行](../../../electron/shell/common/api/api.mojom#L123) | 否 | `ipcRenderer.postMessage` | `ipc_dispatch::PostMessage`（[第 702 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L702)） | `event.ports` = 解缠后的 `MessagePortMain` 数组 | 需要**转移** MessagePort / 大数据结构克隆；载荷是 `blink.mojom.TransferableMessage` 而非 `SerializedValue` |
| `MessageSync` | [第 128 行](../../../electron/shell/common/api/api.mojom#L128)，带 `[Sync]`（[第 127 行](../../../electron/shell/common/api/api.mojom#L127)） | 是（同步） | `ipcRenderer.sendSync` | 同一个 `ipc_dispatch::Message`，`sync=true` | 加 `event.returnValue` native setter（[第 172 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L172)） | 必须立刻拿到返回值的极少数场景；阻塞调用方 |
| `MessageHost` | [第 133 行](../../../electron/shell/common/api/api.mojom#L133) | 否 | `ipcRenderer.sendToHost` | `ipc_dispatch::MessageHost`（[第 739 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L739)） | 在 **WebContents 自身**上 emit `'-ipc-message-host'`（[第 759 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L759)） | 仅 `<webview>` guest → embedder，**不到** frame 目标也**不到** `ipcMain` |

四个「非 host」method 的共有结构：都是「`bool internal` + `string channel` + `SerializedValue arguments`」，
其中 `internal` 是第一个参数，且 `MessageSync` 是唯一带 `[Sync]` 的。

`MessageHost` 是例外：**没有 `internal` 参数**，也**不经过** frame/webContents 目标表，只在 sender 的
WebContents 上 emit 一个私有事件，由 JS 侧 [guest-view-manager.ts:177](../../../electron/lib/browser/guest-view-manager.ts#L177)
把它转成 `<webview>` 的 `ipc-message` DOM 事件。——它存在的理由只有一个：`<webview>` 的 embedder 不该看到
guest 的普通 IPC（后者会打到 `ipcMain`），两者必须分流。

### 4.2 `[Sync]` 那条的代价

`MessageSync` 在 mojom 里标 `[Sync]`（[api.mojom:127](../../../electron/shell/common/api/api.mojom#L127)），
renderer 侧就是一个**阻塞调用**：

```cpp
// shell/renderer/api/electron_api_ipc_renderer.cc:200
electron_ipc_remote_->MessageSync(internal, channel, std::move(message), &result);
return electron::DeserializeV8Value(isolate, result);
```

代价清单（都能在本树代码里指到）：

1. **阻塞调用线程**。renderer 的 `sendSync` 会卡住该渲染线程直到 browser 的 UI 线程跑完监听器并回包。
   I/O、动画、其它同步脚本全部停等——这是 `sendSync` 被官方标为「尽量避免」的根本原因。
2. **死锁面**。browser 侧监听器若又去等这个 renderer（或等另一个同步回包），直接互锁；
   关联接口只保证与同一 frame 的其它 host 消息**同序**，不提供任何重入保护。
3. **没有监听器时不是异常，是空值 + 一条 warning**。`handled` 为假时 C++
   只在主进程 `console.warn` 一行（[第 658 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L658)），
   回复是**空的** `SerializedValue`，renderer 侧反序列化得到 `undefined`——这会让「忘了注册监听器」
   表现成「返回 undefined」而不是报错。
4. **回复回调必须被调用**。Mojo 要求 reply callback 在销毁前被调用，所以 `ReplyChannel` 的析构函数兜底
   发一条 `"reply was never sent"`（[reply_channel.cc:25](../../../electron/shell/common/gin_helper/reply_channel.cc#L25)）：
   `Invoke` 的兜底是 `InvokeResult.error`，`MessageSync` 的兜底是**空值**（`SendError` 里按 variant 分派，
   [第 30 行](../../../electron/shell/common/gin_helper/reply_channel.cc#L30)）。
5. **返回值必须可结构化克隆**。`event.returnValue = x` 走 native setter（[第 163 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L163)）
   → `SendReply`（[第 148 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L148)）→
   `ReplyChannel::SendReply`（[reply_channel.cc:77](../../../electron/shell/common/gin_helper/reply_channel.cc#L77)）；
   不可克隆时返回 false，通道仍可用（不会回一个半截消息）。

`Invoke` 则是异步的，且专门优化过「handler 返回普通值/已落定的 Promise」这条常见路径：直接在
**microtask** 里回复，不分配 promise reaction（[第 318 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L318)）；
只有未落定的 Promise 才挂 reaction（[第 356 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L356)）。
判断「是不是原生 Promise」靠注入时抓的 `%Promise%` 构造器（[第 378 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L378)），
所以 Promise 子类会被当 thenable 走 resolver——语义与 `await` 一致。

### 4.3 `internal: bool` 与两张事件表

`internal` 是「选表开关」，不是「调试标志」：

| internal | 目标 | WebContents 的 `'ipc-message'` | `ipcMain` | `ipcMainInternal` | renderer 侧对象 |
| --- | --- | --- | --- | --- | --- |
| `false` | frame.ipc / webContents.ipc / ipcMain | **发** | 收到 | 收不到 | `ipcRenderer` |
| `true` | 只有 `ipcMainInternal` | 不发 | 收不到 | 收到 | `ipcRendererInternal` |

renderer 侧这两个对象是 `CreateEmitter` 连续造两次的结果（`internal=false` 在
[electron_api_ipc_renderer.cc:483](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L483)，
`internal=true` 在 [第 485 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L485)，
导出名在 [第 488 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L488)），
`internal=true` 的那份**故意**不装 `sendToHost`/`postMessage`（[第 468 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L468) 起），
即内部通道不能用于转移端口、也不能走 `<webview>` host 通道。

**为什么要分开，而不是给 `ipcMain` 加一个前缀/白名单？**

1. **可见性**：Electron 自己的通道（`BROWSER_PRELOAD_ERROR`、`BROWSER_GET_PROCESS_MEMORY_INFO`、
   guest view 的 `GUEST_VIEW_MANAGER_*`，见 [ipc-messages.ts:1](../../../electron/lib/common/ipc-messages.ts#L1)）
   不能出现在应用的事件表里——否则 `ipcMain.on('BROWSER_PRELOAD_ERROR')` 既能**偷看**也能**伪造**。
   两张独立的 `EventEmitter` 表让「应用在 `ipcMain` 上注册什么」与「内部通道有什么」物理隔离。
2. **不可枚举性**：`ipcMainInternal` 根本不在 `module-list` 的导出里（主进程对外模块清单
   [module-list.ts:17](../../../electron/lib/browser/api/module-list.ts#L17) 只有 `ipcMain`），
   应用拿不到这个对象；类型上也只在内部 typings 里声明（[internal-electron.d.ts:292](../../../electron/typings/internal-electron.d.ts#L292)）。
3. **分发路径更短**：`internal=true` 时不做 frame 目标收集、不装饰 `reply`（[第 623 行](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L623)），
   一次 emit 就结束——内部通道是热路径（preload 报错、进程内存查询），没必要为它付公开通道的成本。
4. **JS 侧的对应结构**：`ipcMainInternal` 就是把同一个 `IpcMainImpl` 再 new 一次
   （[ipc-main-internal.ts:3](../../../electron/lib/browser/ipc-main-internal.ts#L3)），
   `handleSync` 这类内部工具也挂在它上面（[ipc-main-internal-utils.ts:5](../../../electron/lib/browser/ipc-main-internal-utils.ts#L5)），
   而 `rpc-server` 的两个内部 handler 也注册在它上面（[rpc-server.ts:4](../../../electron/lib/browser/rpc-server.ts#L4)）。

### 4.4 `MessagePort` / `MessageChannelMain` 与普通 IPC 的区别

| 维度 | 普通 IPC（`ipcRenderer.send` 等） | `MessagePort` / `MessageChannelMain` |
| --- | --- | --- |
| 传输实现 | `ElectronApiIPC` 的关联接口方法调用 | `mojo::Connector` 上的**原生 Mojo 消息**（[message_port.cc:110](../../../electron/shell/browser/api/message_port.cc#L110)） |
| 载荷类型 | `electron::SerializedValue`（结构化克隆） | `blink::mojom::TransferableMessage`，可携带 ports（[第 108 行](../../../electron/shell/browser/api/message_port.cc#L108)） |
| 是否经过主进程 | 是（主进程是唯一的中转与分发者） | **否**：端口建立后两端直连，消息不经过 browser 进程 |
| 路由方式 | `channel` 字符串 + 监听表 | 没有 channel，端口对象本身就是端点；收发用 `postMessage`/`'message'` |
| 能否跨进程直连 | 只能「renderer ↔ main」 | 可以：主进程 `new MessageChannelMain()`（[第 329 行](../../../electron/shell/browser/api/message_port.cc#L329)）造一对端口，把 `port2` 转移给任意一端 |
| 生命周期 | 无状态，每次调用一条消息 | 有状态：`start()` 才恢复接收（[第 113 行](../../../electron/shell/browser/api/message_port.cc#L113)）、转移后原端口被 neuter、析构时要 disentangle |
| 与 web 标准的关系 | Electron 自有 | 对齐 HTML 的 `MessagePort`（`MessagePortMain` 命名、`start`/`close`/`postMessage`） |

三条容易踩的细节：

1. **`MessageChannelMain` 的两端都从 `blink::MessagePortDescriptorPair` 来**（[第 339 行](../../../electron/shell/browser/api/message_port.cc#L339)），
   `port1`/`port2` 各自只拿到一半句柄；把其中一个 `postMessage` 转移出去后，本地那个就废了。
2. **必须 `start()`（或挂 `'message'` 监听）才会收**，否则端口像「暂停」状态——
   这和 web 的 `MessagePort` 一脉相承，`IsEntangled()` + `started_` 共同决定
   `HasPendingActivity`（[第 183 行](../../../electron/shell/browser/api/message_port.cc#L183)）。
3. **转移端口本身必须走带 ports 的通道**：`ipcRenderer.postMessage`（[第 129 行](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L129)）→
   `ReceivePostMessage`（mojom [第 123 行](../../../electron/shell/common/api/api.mojom#L123)）→ browser 侧
   `MessagePort::EntanglePorts`（[message_port.cc:187](../../../electron/shell/browser/api/message_port.cc#L187)）；
   普通 `send` 的 `SerializedValue` 里塞不进端口。

---

## 5. 排查手段

### 5.1 按现象索引

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `ipcMain` 上完全收不到消息 | [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7) → [electron_api_ipc_dispatch.cc:889](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L889) | 注入没跑（被裁剪的 init bundle、或 `browser_init` 提前抛错）；`IsReady()` 为假时消息是静默丢弃的 |
| `ipcRenderer.send` 抛 `IPC method called after context was released` | [electron_api_ipc_renderer.cc:76](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L76) | frame 已 detach / context 已释放，`electron_ipc_remote_` 为空；异步回调里用老 `ipcRenderer` 最常见 |
| preload 里发的东西主进程收不到，但页面里能发 | [electron_ipc_native.cc:53](../../../electron/shell/renderer/electron_ipc_native.cc#L53) | 该 context 没有 `ipcNative`（没跑过 preload），`EmitIPCEvent` 直接 return |
| `invoke` 永远 pending | [electron_api_ipc_dispatch.cc:411](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L411) | handler 没注册（应该 reject `No handler registered`）、或 handler 返回的 Promise 永不落定；`_invokeHandlers` 的键是 channel 字符串，拼错就查不到 |
| `invoke` 报 `Error invoking remote method 'x': ...` | [electron_api_ipc_renderer.cc:114](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L114) | handler 抛错/被 reject 的原始错误文本被包进 `InvokeResult.error` |
| `invoke` 报 `reply was never sent` | [reply_channel.cc:25](../../../electron/shell/common/gin_helper/reply_channel.cc#L25) | 事件对象被 GC 前没人回复——通常是 handler 把 `event` 存起来后忘了回 |
| `sendSync` 返回 `undefined` 且主进程有 warning | [electron_api_ipc_dispatch.cc:658](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L658) | 该 channel 没有任何监听器；`returnValue` 从未被设置 |
| 界面卡死 / 偶发死锁 | [electron_api_ipc_renderer.cc:200](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L200) | 某处用了 `sendSync`；换 `invoke` |
| service worker 的消息 `ipcMain` 收不到 | [electron_api_ipc_dispatch.cc:560](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L560) | 设计如此：SW 目标列表不含 `ipcMain`，要用 `ServiceWorkerMain.ipc` |
| service worker 里 `sendToHost` 报未实现 | [sw handler:161](../../../electron/shell/browser/electron_api_sw_ipc_handler_impl.cc#L161) | SW 没有 `<webview>`，`MessageHost` 是 `NOTIMPLEMENTED()` |
| `MessagePort` 收不到消息 | [message_port.cc:113](../../../electron/shell/browser/api/message_port.cc#L113) | 忘了 `start()` 或没挂 `'message'` 监听 |
| `utilityProcess` 子进程起不来 / 立刻退出 | [electron_api_utility_process.cc:111](../../../electron/shell/browser/api/electron_api_utility_process.cc#L111) → [node_service.cc:131](../../../electron/shell/services/node/node_service.cc#L131) | `fork` 前 `app` 必须 ready；子进程侧看 `NodeService::Initialize` 是否被调到（`Initialize` 里 `NodeBindings::IsInitialized()` 为真会直接 return） |
| Windows 上 Node utility 进程退出码怪 | [electron_main_win.cc:233](../../../electron/shell/app/electron_main_win.cc#L233) | 非 Node 的 utility 进程走 `TerminateCurrentProcessImmediately`，退出码语义与 Node 的不同 |
| 想抓「消息到底发给了谁」 | [electron_api_ipc_dispatch.cc:665](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L665) | Session 仍会补发 `-ipc-message`；挂一个监听即可观察，不影响正常分发 |

### 5.2 只读排查命令（禁用 `npx`，见仓库 `CLAUDE.md`）

```bash
cd /home/edwin/SourceCode/electron

# 某个 channel 到底谁在收：内部表还是公开表
grep -rn "BROWSER_PRELOAD_ERROR\|GUEST_VIEW_MANAGER_CALL" lib/ | head

# 五张绑定表里 IPC 相关的四条在哪张表
grep -n "ipc_dispatch\|message_port\|utility_process\|parent_port" shell/common/node_bindings.cc

# utility 子进程的 sub-type 只有这一处比较
grep -rn "utility-sub-type" shell/ script/ | head

# 谁在调 ipc_dispatch（分发函数的所有调用点）
grep -rn "ipc_dispatch::" shell/ --include=*.cc

# 同步 IPC 的使用面（排查卡死时先看这个）
grep -rn "\.sendSync(" lib/ spec/ | head -30

# 文档自检（本项目的两个校验脚本）
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 06
python3 plan/verify_structure.py --doc 06
```

---

## 6. 与其他流程的衔接

| 衔接点 | 上游/下游 | 说明 |
| --- | --- | --- |
| `H-IPC-MOJOM`（本文件 → FLOW-07） | 本章产出 `ElectronApiIPC` 的语义；FLOW-07 消费它解释 preload 里 `ipcRenderer` 为何可用、以及 `ipcNative` 私有键由谁写入 | renderer 侧 transport 的创建在 `IPCRenderFrame` 构造函数，需要 FLOW-07 说明「preload 跑在哪个 context / world」才能解释 `ipcNative` 的可见性 |
| `H-BINDING-TABLE`（FLOW-02 → 本文件） | FLOW-02 说明四张 `V(...)` 表和 `_linkedBinding` 机制；本章只引用具体条目（`electron_browser_ipc_dispatch` 在 [node_bindings.cc:74](../../../electron/shell/common/node_bindings.cc#L74)、`electron_renderer_ipc` 在 [第 120 行](../../../electron/shell/common/node_bindings.cc#L120)、`electron_utility_parent_port` 在 [第 135 行](../../../electron/shell/common/node_bindings.cc#L135)） | 绑定表本身的注册/解析流程不在本文重复 |
| FLOW-01 启动时序 | `browser_init` 里 `require('@electron/internal/browser/ipc-dispatch')` 的位置（[init.ts:53](../../../electron/lib/browser/init.ts#L53)）决定了注入早于任何 renderer | `Setup()` 能在没有 renderer 的情况下安全完成，依赖「用户 main 脚本在 `PreMainMessageLoopRun` 之前同步跑完」这条 FLOW-01 的结论 |
| FLOW-05 webContents | `webContents.send` 走 `ElectronRenderer`（另一条缝，[electron_api_web_contents.cc:6078](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6078)）；`event.sender`/`senderFrame` 的对象语义由 FLOW-05 定义 | 本文只交代「反方向用哪个接口」，不展开 WebContents 生命周期 |
| FLOW-03 session | service worker 的 IPC 以 `api::Session` 为宿主（事件对象里有 `session`），`ServiceWorkerContext` 由 Session 持有（[electron_api_session.cc:1427](../../../electron/shell/browser/api/electron_api_session.cc#L1427)） | 没有 Session 就没有 service worker 通道；SW 消息不到 `ipcMain` 也源于此 |
| FLOW-07 渲染进程 | `electron_renderer_ipc` 绑定在 renderer 侧执行；沙箱渲染进程没有 Node 环境，但 `ipcRenderer` 仍然可用（绑定表含它） | 两边共用同名接口；差异在「谁来收」——[electron_ipc_native.cc:69](../../../electron/shell/renderer/electron_ipc_native.cc#L69) 只在有 Node 环境时才包 `CallbackScope` |
| FLOW-08 构建 | `lib/browser/ipc-dispatch.ts` 被打进 `browser_init` bundle；`lib/utility/init.ts` 打进 `utility_init` | 改这两个文件必须重新构建二进制，不能只重启 |

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `ElectronApiIPC` | [api.mojom:108](../../../electron/shell/common/api/api.mojom#L108) | 渲染/worker → 主进程的唯一 Mojo 接口 |
| `Message` | [api.mojom:111](../../../electron/shell/common/api/api.mojom#L111) | 单向消息（`ipcRenderer.send`） |
| `internal` | [api.mojom:112](../../../electron/shell/common/api/api.mojom#L112) | 选表开关：`ipcMain` vs `ipcMainInternal` |
| `Invoke` | [api.mojom:118](../../../electron/shell/common/api/api.mojom#L118) | 请求/响应，回复是 `InvokeResult` |
| `ReceivePostMessage` | [api.mojom:123](../../../electron/shell/common/api/api.mojom#L123) | 可携带 MessagePort 的 postMessage |
| `[Sync]` | [api.mojom:127](../../../electron/shell/common/api/api.mojom#L127) | 同步标记，阻塞调用方 |
| `MessageSync` | [api.mojom:128](../../../electron/shell/common/api/api.mojom#L128) | 同步消息（`sendSync`） |
| `MessageHost` | [api.mojom:133](../../../electron/shell/common/api/api.mojom#L133) | `<webview>` guest → embedder，无 `internal` 参数 |
| `InvokeResult` | [api.mojom:103](../../../electron/shell/common/api/api.mojom#L103) | `result` 或 `error` 的二选一 union |
| `ElectronRenderer` | [api.mojom:80](../../../electron/shell/common/api/api.mojom#L80) | 反方向接口（browser → renderer） |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [electron_api_ipc_dispatch.cc:918](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L918) | 分发模块的绑定注册（本文 exit anchor） |
| `Setup` | [electron_api_ipc_dispatch.cc:889](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L889) | 接住 `ipcMain`/`ipcMainInternal` 存进 Registry |
| `DispatchScope` | [electron_api_ipc_dispatch.cc:511](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L511) | 一次分发一个 callback/microtask scope |
| `IsReady` | [electron_api_ipc_dispatch.cc:579](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L579) | 注入完成才允许分发 |
| `CollectFrameTargets` | [electron_api_ipc_dispatch.cc:537](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L537) | frame.ipc → webContents.ipc → ipcMain |
| `CollectServiceWorkerTargets` | [electron_api_ipc_dispatch.cc:560](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L560) | 只收集 `ServiceWorkerMain.ipc`，不含 ipcMain |
| `ipc_main` | [electron_api_ipc_dispatch.cc:556](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L556) | `ipcMain` 作为最后一个分发目标 |
| `Message` | [electron_api_ipc_dispatch.cc:586](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L586) | 分发主函数（sync/async 共用） |
| `Invoke` | [electron_api_ipc_dispatch.cc:669](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L669) | invoke 分发入口 |
| `FindInvokeHandler` | [electron_api_ipc_dispatch.cc:392](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L392) | 查 `_invokeHandlers` 的 Map |
| `RunInvokeHandler` | [electron_api_ipc_dispatch.cc:411](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L411) | 调 handler 并把结果/异常转成回复 |
| `QueueInvokeReply` | [electron_api_ipc_dispatch.cc:318](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L318) | 在 microtask 里回复（省 promise reaction） |
| `ReplyWhenSettled` | [electron_api_ipc_dispatch.cc:356](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L356) | 未落定 Promise 才挂 reaction |
| `AddReturnValue` | [electron_api_ipc_dispatch.cc:172](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L172) | 给 sync 事件加 `returnValue` setter |
| `PostMessage` | [electron_api_ipc_dispatch.cc:702](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L702) | 带 ports 的分发 |
| `MessageHost` | [electron_api_ipc_dispatch.cc:739](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L739) | 只在 WebContents 上 emit `-ipc-message-host` |
| `ServiceWorkerMessage` | [electron_api_ipc_dispatch.cc:768](../../../electron/shell/browser/api/electron_api_ipc_dispatch.cc#L768) | SW 版分发（以 Session 为宿主） |
| `ElectronApiIPCHandlerImpl::Message` | [electron_api_ipc_handler_impl.cc:48](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L48) | browser 侧接口实现入口 |
| `MakeIPCEvent` | [electron_api_ipc_handler_impl.cc:158](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L158) | 造 `IpcMainEvent`，失败时兜底回错 |
| `Create` | [electron_api_ipc_handler_impl.cc:191](../../../electron/shell/browser/electron_api_ipc_handler_impl.cc#L191) | 按 RenderFrameHost 创建 handler |
| `AddInterface` | [electron_browser_client.cc:1939](../../../electron/shell/browser/electron_browser_client.cc#L1939) | 给 RenderFrameHost 注册 `ElectronApiIPC` |
| `RegisterAssociatedInterfaceBindersForServiceWorker` | [electron_browser_client.cc:1896](../../../electron/shell/browser/electron_browser_client.cc#L1896) | SW 的接口注册入口 |
| `BindReceiver` | [electron_api_sw_ipc_handler_impl.cc:212](../../../electron/shell/browser/electron_api_sw_ipc_handler_impl.cc#L212) | 按 (process, version) 建 SW handler |
| `NOTIMPLEMENTED` | [electron_api_sw_ipc_handler_impl.cc:161](../../../electron/shell/browser/electron_api_sw_ipc_handler_impl.cc#L161) | SW 没有 `<webview>`，MessageHost 未实现 |
| `SendMessage` | [electron_api_ipc_renderer.cc:76](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L76) | renderer 侧序列化 + 发 Mojo |
| `Send` | [electron_api_ipc_renderer.cc:367](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L367) | `ipcRenderer.send` 的 native 回调 |
| `CreateEmitter` | [electron_api_ipc_renderer.cc:436](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L436) | 造 `ipcRenderer`/`ipcRendererInternal` 两个 emitter |
| `ipcRendererInternal` | [electron_api_ipc_renderer.cc:488](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L488) | 内部 emitter 的导出名 |
| `IPCServiceWorker` | [electron_api_ipc_renderer.cc:276](../../../electron/shell/renderer/api/electron_api_ipc_renderer.cc#L276) | worker 线程上的 transport 实现 |
| `EmitIPCEvent` | [electron_ipc_native.cc:40](../../../electron/shell/renderer/electron_ipc_native.cc#L40) | renderer 侧把消息 emit 给 emitter |
| `ElectronApiServiceImpl::Message` | [electron_api_service_impl.cc:201](../../../electron/shell/renderer/electron_api_service_impl.cc#L201) | 反方向（browser → renderer）的实现 |
| `ServiceWorkerData::Message` | [service_worker_data.cc:38](../../../electron/shell/renderer/service_worker_data.cc#L38) | SW 内只在 preload realm 里 emit |
| `SendReply` | [reply_channel.cc:77](../../../electron/shell/common/gin_helper/reply_channel.cc#L77) | 回复的序列化与发送 |
| `class ReplyChannel` | [reply_channel.h:26](../../../electron/shell/common/gin_helper/reply_channel.h#L26) | 包住 Mojo reply callback，GC 时兜底回错 |
| `IpcMainImpl` | [ipc-main-impl.ts:5](../../../electron/lib/browser/ipc-main-impl.ts#L5) | `ipcMain` 的真实类型（EventEmitter 子类） |
| `_invokeHandlers` | [ipc-main-impl.ts:6](../../../electron/lib/browser/ipc-main-impl.ts#L6) | invoke handler 表，C++ 直接读这个 Map |
| `ipcMain` | [ipc-main.ts:3](../../../electron/lib/browser/api/ipc-main.ts#L3) | 主进程公开对象 |
| `ipcMainInternal` | [ipc-main-internal.ts:3](../../../electron/lib/browser/ipc-main-internal.ts#L3) | 内部事件表，不在 module-list 导出 |
| `ipc-dispatch` | [init.ts:53](../../../electron/lib/browser/init.ts#L53) | 注入时机：browser_init 内、用户脚本之前 |
| `setup` | [ipc-dispatch.ts:7](../../../electron/lib/browser/ipc-dispatch.ts#L7) | 反转注入的唯一调用点 |
| `MessageChannelMainNew` | [message_port.cc:329](../../../electron/shell/browser/api/message_port.cc#L329) | 造一对互相缠结的端口 |
| `EntanglePorts` | [message_port.cc:187](../../../electron/shell/browser/api/message_port.cc#L187) | Mojo 通道 → `MessagePortMain` 包装 |
| `MessagePort::PostMessage` | [message_port.cc:71](../../../electron/shell/browser/api/message_port.cc#L71) | 端口直发，不经主进程分发 |
| `MessagePort::Start` | [message_port.cc:113](../../../electron/shell/browser/api/message_port.cc#L113) | `start()` 才恢复接收 |
| `UtilityProcessWrapper::Create` | [electron_api_utility_process.cc:644](../../../electron/shell/browser/api/electron_api_utility_process.cc#L644) | `_fork` 的 C++ 入口 |
| `ServiceProcessHost::Launch` | [electron_api_utility_process.cc:234](../../../electron/shell/browser/api/electron_api_utility_process.cc#L234) | 由 Chromium 起 utility 子进程 |
| `NodeServiceParams::New` | [electron_api_utility_process.cc:667](../../../electron/shell/browser/api/electron_api_utility_process.cc#L667) | 传给子进程的参数结构 |
| `RegisterMainThreadServices` | [electron_content_utility_client.cc:134](../../../electron/shell/utility/electron_content_utility_client.cc#L134) | 子进程侧注册 Mojo 服务 |
| `RunNodeService` | [electron_content_utility_client.cc:102](../../../electron/shell/utility/electron_content_utility_client.cc#L102) | 构造 `NodeService` 的工厂 |
| `NodeService::NodeService` | [node_service.cc:103](../../../electron/shell/services/node/node_service.cc#L103) | 用 `kUtility` 建 bindings，Node 环境宿主 |
| `NodeService::Initialize` | [node_service.cc:131](../../../electron/shell/services/node/node_service.cc#L131) | 建 JS/Node 环境、装绑定、跑入口脚本 |
| `LoadEnvironment` | [node_service.cc:235](../../../electron/shell/services/node/node_service.cc#L235) | 执行 `utility_init` bundle |
| `ServiceSandbox` | [node_service.mojom:41](../../../electron/shell/services/node/public/mojom/node_service.mojom#L41) | `kNoSandbox`，决定子进程命令行与沙箱 |
| `createParentPort` | [parent_port.cc:173](../../../electron/shell/services/node/parent_port.cc#L173) | 绑出 `parentPort` 的工厂方法 |
| `parentPort` | [init.ts:33](../../../electron/lib/utility/init.ts#L33) | utility 进程的消息端口，独立于 ElectronApiIPC |
| `kNodeService` | [electron_main_win.cc:46](../../../electron/shell/app/electron_main_win.cc#L46) | `node.mojom.NodeService` 的字符串常量 |
| `TerminateCurrentProcessImmediately` | [electron_main_win.cc:234](../../../electron/shell/app/electron_main_win.cc#L234) | 非 Node 的 utility 进程跳过 CRT 退出 |
| `GetProcessType` | [process_util.cc:18](../../../electron/shell/common/process_util.cc#L18) | 读 `--type` 判定进程角色 |
| `IsUtilityProcess` | [process_util.cc:33](../../../electron/shell/common/process_util.cc#L33) | utility 进程判定 |
| `GetWorkerFromVersionIDIfExists` | [electron_api_service_worker_context.cc:220](../../../electron/shell/browser/api/electron_api_service_worker_context.cc#L220) | SW 分发时按 version_id 找回 worker |
| `V(electron_browser_ipc_dispatch)` | [node_bindings.cc:74](../../../electron/shell/common/node_bindings.cc#L74) | 分发模块登记在主进程绑定表 |
| `V(electron_renderer_ipc)` | [node_bindings.cc:120](../../../electron/shell/common/node_bindings.cc#L120) | `ipcRenderer` 登记在渲染进程绑定表 |
| `V(electron_browser_message_port)` | [node_bindings.cc:79](../../../electron/shell/common/node_bindings.cc#L79) | `MessageChannelMain` 的绑定登记 |
| `V(electron_utility_parent_port)` | [node_bindings.cc:135](../../../electron/shell/common/node_bindings.cc#L135) | utility 进程的 parentPort 登记 |
| `ProcessType` | [node_bindings.cc:1050](../../../electron/shell/common/node_bindings.cc#L1050) | 四种环境的字符串映射（含 `utility`） |
| `WebContents::SendImpl` | [electron_api_web_contents.cc:6078](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6078) | 反方向的起点：`webContents.send` |
| `WebFrameMain::DeliverMessage` | [electron_api_web_frame_main.cc:440](../../../electron/shell/browser/api/electron_api_web_frame_main.cc#L440) | 反方向落到具体 frame |
| `handleSync` | [ipc-main-internal-utils.ts:5](../../../electron/lib/browser/ipc-main-internal-utils.ts#L5) | 内部同步 RPC 的糖：`event.returnValue = [err, result]` |
| `invokeSync` | [ipc-renderer-internal-utils.ts:3](../../../electron/lib/renderer/ipc-renderer-internal-utils.ts#L3) | 内部同步 RPC 的 renderer 侧封装 |
| `IPC_MESSAGES` | [ipc-messages.ts:1](../../../electron/lib/common/ipc-messages.ts#L1) | 走 `ipcMainInternal` 的内部 channel 名清单 |
