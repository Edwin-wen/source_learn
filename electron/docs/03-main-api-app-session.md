---
doc_id: FLOW-03
title: 主进程 API（一）：app 生命周期、退出三路径、session/partition、协议与权限
owner: electron-api
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "electron_api_app.cc 的 App 类全部注册面与生命周期 hook、Browser 单例的 quit/exit/shutdown/ready 状态机、三条退出路径（app.quit / app.exit / process.exit）的 C++ 落点、electron_browser_context.cc 的 partition→实例映射与缓存、electron_api_session.cc 的 Session 创建与属性域、protocol.handle 到 ElectronURLLoaderFactory 的完整链路、ElectronPermissionManager 的请求/检查两条链"
scope_out:
  - "窗口与 UI（FLOW-04）、webContents 内容加载与导航（FLOW-05）、原生绑定层与 js2c bundle 机制（FLOW-02）、启动时序本身（FLOW-01）、扩展体系与 OSR（第二批）"
entry_anchor: "App::OnFinishLaunching @ shell/browser/api/electron_api_app.cc:640"
exit_anchor:  "ElectronBrowserContext::From @ shell/browser/electron_browser_context.cc:1273"
handoff:
  - anchor: H-BROWSER-CONTEXT
    peer: FLOW-05
    dir: out
  - anchor: H-MAIN-PARTS
    peer: FLOW-01
    dir: in
  - anchor: H-APP-READY
    peer: FLOW-01
    dir: in
  - anchor: H-SESSION
    peer: FLOW-06
    dir: out
open_questions:
  - "`Session` 的 `_init` 由 C++ 用 `gin_helper::CallMethod(isolate, session, \"_init\")` 反向调用（[electron_api_session.cc:1800](../../../electron/shell/browser/api/electron_api_session.cc#L1800)），其实现是 `lib/browser/api/session.ts` 里的 `Session.prototype._init`。`CallMethod` 走的是 `CustomEmit`（[event_emitter_caller.h:64](../../../electron/shell/common/gin_helper/event_emitter_caller.h#L64)），**不带** `node::CallbackScope`，所以 `_init` 里若出现异步操作，其 microtask 归属哪个 scope 未逐行确认，标注「未确认」。"
  - "`process.exit` 的改写只在**主进程** `browser_init` bundle 里做（[lib/browser/init.ts:42](../../../electron/lib/browser/init.ts#L42)）。utility 进程（`utility_init`）与渲染进程是否也改写 `process.exit`，本树 grep 只在 `lib/browser/init.ts` 命中 `process.exit =`，因此判断「仅主进程」，但 `lib/utility/init.ts` 的完整语义属 FLOW-06，未逐行核对，标注「未确认」。"
  - "`protocol.handle` 对内置 scheme（`http`/`https`/`file`）走 `interceptProtocol`，其余走 `registerProtocol`（[lib/browser/api/protocol.ts:159](../../../electron/lib/browser/api/protocol.ts#L159)）。两条路在 `ProtocolRegistry` 里落到**两张不同的 map**（`handlers_` vs `intercept_handlers_`），前者进 `NonNetworkURLLoaderFactoryMap` 由 factory bundle 分发，后者由 `ProxyingURLLoaderFactory::CreateLoaderAndStart` 在请求期查表替换 target factory（[proxying_url_loader_factory.cc:875](../../../electron/shell/browser/net/proxying_url_loader_factory.cc#L875)）。两者最终都 `new` 一个 `ElectronURLLoaderFactory`，但**拦截路径额外有一条 webRequest 代理前置**；`kBypassCustomProtocolHandlers` 这个 option 位由谁设置未在本树确认（属 Chromium 侧），标注「未确认（上游不在本树）」。"
  - "`session.fromPartition` 的 `partition.substr(8)` 硬编码前缀长度 8，而不是 `std::size(kPersistPrefix) - 1`（[electron_api_session.cc:1824](../../../electron/shell/browser/api/electron_api_session.cc#L1824)）。两者当前都等于 8，但这是隐式耦合；若将来改前缀字符串需同步改魔数。属观察，非缺陷。"
  - "`ElectronPermissionManager` 的 `ResetPermission` 是**空实现**（[electron_permission_manager.cc:282](../../../electron/shell/browser/electron_permission_manager.cc#L282)），即 `permissions.reset()` 之类的上游调用在 Electron 里不产生任何效果；这与「权限全部由应用侧 handler 决定」的设计一致，但官方文档未显式说明，标注「文档缺位」。"
---

# 主进程 API（一）：`app` 生命周期、退出三路径、`session`/`partition`、协议与权限

> 范围：`shell/browser/api/electron_api_app.cc`（2,314 行）、`shell/browser/browser.cc`（354 行）、
> `shell/browser/electron_browser_context.cc`（1,302 行）、`shell/browser/api/electron_api_session.cc`（2,021 行）、
> `shell/browser/electron_permission_manager.{h,cc}`、`shell/browser/protocol_registry.cc`、
> `shell/browser/net/electron_url_loader_factory.{h,cc}`，以及 `lib/browser/{init,api/app,api/session,api/protocol,api/net}.ts`。
>
> 源码根 `/home/edwin/SourceCode/electron`，`main` 分支，commit `ef0697109f`，
> Chromium `161.0.8214.0`，Node `v26.15.0`（`DEPS`）。
>
> **锚点写法**：`[文件名:行号](../../../electron/相对路径#L行号)`，VSCode 内 Ctrl+点击可跳转。
> 本仓库路径前缀是 `../../../electron/`（从 `source_learn/electron/docs/` 起算）。
>
> 与既有文档的关系：**启动过程**（谁在什么时候创建 `Browser` / `ElectronBrowserMainParts`）见
> [01-boot-sequence.md](./01-boot-sequence.md)；**绑定层**（`_linkedBinding` 怎么把 `electron_browser_app`
> 变成 JS 对象）见 [02-native-js-bridge.md](./02-native-js-bridge.md)；**构建**（为什么改 `lib/` 要重建）
> 见 [08-build-patches.md](./08-build-patches.md)。本文只讲**这两个 API 域的业务语义**。

---

## 1. 一句话总览

`app` 和 `session` 在 C++ 侧是**两种完全不同的东西**，读代码时最容易在这里读错：

- **`app` 不是 class 的生命周期宿主，`electron::Browser` 才是。**
  `api::App`（[electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62)）是一个
  `gin::Wrappable` + `EventEmitterMixin` 的 **JS 门面**，它在构造函数里把自己注册成
  `Browser` 的 observer（[electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577)），
  然后把 `Browser` 的每个状态变化**翻译成一个 JS 事件**（`ready` / `before-quit` / `will-quit` / `quit` /
  `window-all-closed`）。**状态机在 `Browser` 里，事件发射在 `App` 里。**
  这也是为什么 `app.quit` / `app.exit` / `app.isReady` / `app.whenReady` 的
  `SetMethod` 绑的是 `&Browser::*` 而不是 `&App::*`
  （[electron_api_app.cc:2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089)）。

- **`Session` 不是 partition 的宿主，`ElectronBrowserContext` 才是。**
  partition 字符串 → `ElectronBrowserContext` 实例的映射发生在
  `ElectronBrowserContext::From`（[electron_browser_context.cc:1273](../../../electron/shell/browser/electron_browser_context.cc#L1273)），
  用一个**进程级静态 `std::map<PartitionKey, unique_ptr<...>>`** 缓存
  （[electron_browser_context.cc:352](../../../electron/shell/browser/electron_browser_context.cc#L352)）。
  同一个 browser context 对应的 `api::Session` **只有一个**，靠 `SupportsUserData` 上的
  `kElectronApiSessionKey` 反查（[electron_api_session.cc:590](../../../electron/shell/browser/api/electron_api_session.cc#L590)）。
  两层缓存，键不同：context 用 **partition 字符串**，session 用 **context 指针**。

三句话概括三条最容易搞混的链路：

1. **`partition` 三支**：空串 → 默认 context（`in_memory=false`，落 `DIR_SESSION_DATA`）；
   `persist:xxx` → `From("xxx", false)`（**去掉前缀**，持久化，目录名 `Partitions/xxx`）；
   其余 → `From(partition, true)`（**保留原串**，`in_memory=true`，不落盘）。
   三支的差异全在 `ElectronBrowserContext` 构造函数的 `in_memory` 与 `path_` 两行
   （[electron_browser_context.cc:403](../../../electron/shell/browser/electron_browser_context.cc#L403)）。
2. **三条退出路径**：`app.quit()` → `Browser::Quit`（**可被 `before-quit`/`beforeunload` 拒绝**）；
   `app.exit(code)` → `Browser::Exit` → `Browser::ExitWithCode`（**不询问，直接销毁窗口**）；
   `process.exit(code)` → JS 层被改写成 `app.exit(process.exitCode || 0)`
   （[lib/browser/init.ts:42](../../../electron/lib/browser/init.ts#L42)），
   所以**它根本不是第三条 C++ 路径**，而是第二条的别名。
3. **`protocol.handle` 不分「协议层」和「网络层」**：它注册进 `ProtocolRegistry` 的两张表之一，
   请求期由 Chromium 的 `URLLoaderFactory` 机制回查到 `ElectronURLLoaderFactory`，
   再回调 JS 的 handler 拿 `Response`，最后把 `Response` 拆成
   `{headers, statusCode, data|loader}` 送回 Mojo。
   **它本身不建 `net::URLRequest`**；唯一的例外是 handler 返回的响应里带 `url`
   （`protocol.handle` 走 `kFree` 分支，`StartLoadingHttp` 那条支路会把请求转给
   `SimpleURLLoaderWrapper`，此时才有 `URLRequest` —— 见第 3.5 节）。

---

## 2. 时序图

### 2.1 `app` 生命周期：从 `ready` 到 `quit`（含三条退出路径）

```mermaid
sequenceDiagram
  autonumber
  participant C as Chromium<br/>ElectronBrowserMainParts
  participant B as electron::Browser<br/>(状态机)
  participant A as api::App<br/>(JS 门面)
  participant J as 用户 main 脚本
  participant W as WindowList

  Note over C,B: ① ready 之前
  C->>B: WillFinishLaunching() @ main_parts:636
  B->>A: OnWillFinishLaunching()
  A-->>J: emit('will-finish-launching')  (app.cc:637)
  C->>B: DidFinishLaunching({}) @ main_parts:637
  B->>B: is_ready_ = true (browser.cc:266)
  B->>B: ready_promise_->Resolve() (browser.cc:268)
  B->>A: OnFinishLaunching(launch_info)
  A-->>J: emit('ready')  (app.cc:646)
  C->>B: PreMainMessageLoopRun() @ main_parts:641
  C->>B: SetMainMessageLoopQuitClosure(QuitWhenIdle) @ main_parts:654
  Note over B: quit_main_message_loop_ 此刻才非空<br/>→ SetExitCode 从此返回 true

  Note over J,B: ② app.quit()：可拒绝的优雅退出
  J->>B: Quit()  (app.cc:2089 → browser.cc:123)
  B->>B: is_quitting_ = HandleBeforeQuit()
  B->>A: OnBeforeQuit() → emit('before-quit')<br/>返回 preventDefault
  alt before-quit 被 preventDefault
    B-->>J: is_quitting_ = false，流程终止
  else 放行
    alt WindowList 为空
      B->>B: NotifyAndShutdown()
    else 有窗口
      B->>W: CloseAllWindows()  (browser.cc:134)
      W-->>B: 逐个 close → beforeunload 可再次取消<br/>OnWindowCloseCancelled 会回滚 is_quitting_ (browser.cc:323)
      W->>B: OnWindowAllClosed() (browser.cc:330)
      B->>B: NotifyAndShutdown()
    end
    B->>A: OnWillQuit() → emit('will-quit')<br/>仍可 preventDefault (browser.cc:308)
    B->>B: Shutdown() (browser.cc:169)
    B->>A: OnQuit() → emit('quit', exitCode) (app.cc:612)
    B->>B: FlushCookieStore + partition->Flush (browser.cc:180)
    B->>W: RunQuitClosure(quit_main_message_loop_) (browser.cc:205)
  end

  Note over J,B: ③ app.exit(code)：不可拒绝
  J->>B: Exit(args)  (app.cc:2090 → browser.cc:137)
  B->>B: ExitWithCode(code) (browser.cc:143)
  alt SetExitCode 返回 false（消息循环还没就绪）
    B->>B: NodeBindings::TearDownOncePerProcess() (browser.cc:149)
    B->>B: ::exit(code)  (browser.cc:150) —— 不走任何析构
  else 正常
    B->>B: is_quitting_ = is_exiting_ = true
    B->>W: DestroyAllWindows()（不询问 beforeunload）(browser.cc:164)
    W->>B: OnWindowAllClosed() → is_exiting_ 分支
    B->>B: Shutdown()
  end
```

### 2.2 `session` / `partition` / 协议：从字符串到 URLLoaderFactory

```mermaid
flowchart TD
  subgraph PART["① partition → ElectronBrowserContext（进程级缓存）"]
    P1["session.fromPartition(p)"] --> P2["electron_api_session.cc:1987<br/>is_ready() 检查 (L1988)"]
    P2 --> P3["Session::FromPartition (L1816)"]
    P3 --> P4{"p 为空?"}
    P4 -- 是 --> P5["GetDefaultBrowserContext<br/>From('', false) (ctx:1288)"]
    P4 -- "p 以 persist: 开头" --> P6["name = p.substr(8) (L1824)<br/>From(name, false) (L1826)"]
    P4 -- 否 --> P7["From(p, true) (L1829)<br/>in_memory = true"]
    P5 --> P8["ElectronBrowserContext::From (ctx:1273)"]
    P6 --> P8
    P7 --> P8
    P8 --> P9["ContextMap()[PartitionKey(p, in_memory)]<br/>ctx:1277 / ctx:352"]
    P9 --> P10{"已存在?"}
    P10 -- 是 --> P11["返回既有 unique_ptr.get()"]
    P10 -- 否 --> P12["new ElectronBrowserContext (ctx:1279)<br/>in_memory=false 且 p 非空 →<br/>path_ = DIR_SESSION_DATA/Partitions/&lt;escaped&gt; (ctx:407)"]
    P11 --> P13["Session::FromOrCreate (ses:1789)"]
    P12 --> P13
    P13 --> P14{"UserData 上有<br/>kElectronApiSessionKey?"}
    P14 -- 是 --> P15["复用同一 api::Session (ses:1770)"]
    P14 -- 否 --> P16["MakeGarbageCollected&lt;Session&gt; (ses:1796)<br/>→ CallMethod('_init') (L1800)<br/>→ app.emit('session-created') (L1810)"]
    P16 --> P17["creating && p 为空<br/>→ WarmupSpare (L1836)"]
  end

  subgraph PROTO["② protocol.handle → ElectronURLLoaderFactory"]
    H1["protocol.handle(scheme, fn)"] --> H2["protocol.ts:154"]
    H2 --> H3{"isBuiltInScheme?<br/>http/https/file (ts:22)"}
    H3 -- 是 --> H4["this.interceptProtocol<br/>(ts:159)"]
    H3 -- 否 --> H5["this.registerProtocol"]
    H4 --> H6["Protocol::InterceptProtocol (api_protocol:284)<br/>→ intercept_handlers_ (reg:124)"]
    H5 --> H7["Protocol::RegisterProtocol (api_protocol:235)<br/>→ handlers_ (reg:105)"]
    H6 -.->|"注册时同时刷新"| H8["InterceptedProtocolsChanged (ctx:670)"]
    H7 --> H9["RegisterURLLoaderFactories (reg:26)<br/>factories.emplace(scheme, CreateRegisteredFactory)"]
    H8 --> H10["ProxyingURLLoaderFactory::CreateLoaderAndStart<br/>(proxying:852) 请求期查 intercept_handlers_ (proxying:875)"]
    H9 --> H11["ElectronURLLoaderFactory::Create (elf:506 / reg:68)"]
    H10 --> H11
    H11 --> H12["CreateLoaderAndStart (elf:534)<br/>IsCorsDisabledSchemeRequest 闸门 (elf:549)"]
    H12 --> H13["handler_.Run(request, StartLoading) (elf:560)"]
    H13 --> H14["JS handler(req) → Response<br/>(protocol.ts:188)"]
    H14 --> H15["cb({headers, statusCode, data | loader})<br/>(protocol.ts:213 / 215)"]
    H15 --> H16["StartLoading (elf:581)<br/>按 ProtocolType 分派 (elf:676)"]
    H16 --> H17["StartLoadingBuffer / SendContents /<br/>StartLoadingFile / StartLoadingHttp /<br/>StartLoadingStream / StartLoadingRelay"]
  end

  subgraph PERM["③ 权限：请求链与检查链"]
    M1["渲染进程请求权限"] --> M2["ElectronPermissionManager<br/>RequestPermissionsFromCurrentDocument (pm:287)"]
    M2 --> M3["RequestPermissionsWithDetails (pm:203)"]
    M3 --> M4{"request_handler_ 为空?"}
    M4 -- 是 --> M5["默认全 GRANTED (pm:233)<br/>MIDI_SYSEX 顺便授予进程策略 (pm:217)"]
    M4 -- 否 --> M6["details.requestingUrl / isMainFrame (pm:251)"]
    M6 --> M7["request_handler_.Run(wc, perm, cb, details) (pm:263)"]
    M7 --> M8["JS: ses.setPermissionRequestHandler 的回调<br/>(ses:927 包装 → ses:951)"]
    M8 --> M9["callback(true/false) → OnPermissionResponse (pm:267)"]
    M9 --> M10["全部权限就绪 → RunCallback → 回 Chromium"]
  end

  P17 -.->|"WebContents 构造时<br/>session->browser_context()"| PROTO
  PROTO -.->|"同一 browser_context<br/>持有 protocol_registry_"| PERM
```

---

## 3. 分阶段详解

### 3.1 阶段 0：`app` 的 C++/JS 双层结构（为什么状态机不在 `App` 里）

`api::App` 是一个 **cppgc 托管的单例 wrapper**：

| 事实 | 代码 | 含义 |
| --- | --- | --- |
| 单例 | [electron_api_app.cc:1990](../../../electron/shell/browser/api/electron_api_app.cc#L1990) `App::Get()` 用 `base::NoDestructor<cppgc::Persistent<App>>` | 进程内唯一，且**永不析构**（`NoDestructor`） |
| 继承 | [electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62) `gin::Wrappable<App>` + `EventEmitterMixin<App>` | 有 `emit`，能被 `app.on(...)` 订阅 |
| 注册 observer | [electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577) `Browser::Get()->AddObserver(this)` | 构造函数里就挂上，早于 `ready` |
| 注册 delegate | [electron_api_app.cc:575](../../../electron/shell/browser/api/electron_api_app.cc#L575) `ElectronBrowserClient::set_delegate(this)` | 接住 `ElectronBrowserClient` 的 `BrowserObserver` 语义 |

**为什么状态机在 `Browser` 而不是 `App`**：`App` 是 JS 对象，生命周期受 V8 GC 支配；
而「是否正在退出」必须能在**没有 JS 环境**的时刻被查询（例如信号处理、`ExitOnSessionLoss`）。
所以 `Browser` 持有 4 个裸 `bool`：
`is_quitting_`（[browser.h:355](../../../electron/shell/browser/browser.h#L355)）、
`is_exiting_`（[browser.h:372](../../../electron/shell/browser/browser.h#L372)）、
`is_ready_`（[browser.h:375](../../../electron/shell/browser/browser.h#L375)）、
`is_shutdown_`（[browser.h:378](../../../electron/shell/browser/browser.h#L378)）。
**四者语义不重叠**，这是本文第 4.1 节那张表要讲清的核心。

`App` 与 `Browser` 之间是**单向的 observer 关系**（`Browser` 不知道 `App` 存在）：

```
Browser::observers_（base::ObserverList<BrowserObserver>）
   ↓ Notify(&BrowserObserver::OnXxx)
BrowserObserver 虚函数（browser_observer.h:19 起 6 个 hook）
   ↓ App 覆写
App::OnXxx → Emit("xxx") → JS
```

**注意 `App::OnQuit` 不是纯转发**：它在 `emit('quit')` 之后还要清理
`ProcessSingleton`（[electron_api_app.cc:614](../../../electron/shell/browser/api/electron_api_app.cc#L614)），
这是「单实例锁必须在退出时释放」的落点。

`App::GetObjectTemplateBuilder` 一共注册 **92 项**（82 个 `SetMethod` + 10 个 `SetProperty`，
[electron_api_app.cc:2086](../../../electron/shell/browser/api/electron_api_app.cc#L2086) 起，`grep -o` 实测）。
按绑定的目标类分成三类：

| 绑定目标 | 项数 | 含义 |
| --- | ---: | --- |
| `&App::*` | 51 | `App` 自己的业务方法（路径、locale、GPU、单实例锁、登录项……） |
| `&Browser::*` | **37** | **直接转发给状态机**，`App` 只是命名空间 |
| 其它（自由函数 / `Menu::*`） | 4 | `SetAppUserModelIdNoOp`（非 Win）、`GetPreferredLanguages`、`ConfigureHostResolver`、`Menu::GetApplicationMenu` |

**37 项绑到 `Browser` 这件事本身就是结论**：`app` 的公开面里有四成是
「`Browser` 的方法换个名字暴露出来」。所以判断某个 `app.xxx` 属于「生命周期」还是「业务」，
**不能靠名字猜，要看它绑在哪个类上**。生命周期相关的是下面 5 个（其余 32 个是 `Browser` 里
的窗口/托盘/活动/登录项业务方法，与退出流程无关）：

| JS 名 | 绑定目标 | 行 |
| --- | --- | --- |
| `app.quit` | `Browser::Quit` | [2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089) |
| `app.exit` | `Browser::Exit` | [2090](../../../electron/shell/browser/api/electron_api_app.cc#L2090) |
| `app.focus` | `Browser::Focus` | [2091](../../../electron/shell/browser/api/electron_api_app.cc#L2091) |
| `app.isReady` | `Browser::is_ready` | [2099](../../../electron/shell/browser/api/electron_api_app.cc#L2099) |
| `app.whenReady` | `Browser::WhenReady` | [2100](../../../electron/shell/browser/api/electron_api_app.cc#L2100) |

**这 5 个才是「`app` 与退出/就绪流程的全部接口面」**；`Browser` 里还有 `GetVersion`/`SetName`/
`SetBadgeCount`/`SetLoginItemSettings`/`IsActive`/`ShowAboutPanel` 等 32 个业务方法也走同一路径转发。
读 `electron_api_app.cc` 时如果从头到尾找生命周期，会淹没在 2,300 行业务代码里；
按 `grep -o "&Browser::[A-Za-z_]*"` 跳读即可区分。

### 3.2 阶段 1：`ready` 的发射与 `is_ready()` 的 9 个门控

**发射链**（Linux/Windows 由 Chromium 主循环驱动，macOS 由 Cocoa 回调驱动）：

| 步 | 代码 | 做了什么 |
| ---: | --- | --- |
| 1 | [electron_browser_main_parts.cc:636](../../../electron/shell/browser/electron_browser_main_parts.cc#L636) `Browser::WillFinishLaunching()` | 非 macOS 的 `will-finish-launching` 触发点 |
| 2 | [browser.cc:252](../../../electron/shell/browser/browser.cc#L252) `observers_.Notify(OnWillFinishLaunching)` | 纯转发 |
| 3 | [electron_api_app.cc:635](../../../electron/shell/browser/api/electron_api_app.cc#L635) `App::OnWillFinishLaunching` | 先 `Menu::InstallDefaultApplicationMenu`，再 `emit` |
| 4 | [electron_browser_main_parts.cc:637](../../../electron/shell/browser/electron_browser_main_parts.cc#L637) `Browser::DidFinishLaunching({})` | **`ready` 的真正入口** |
| 5 | [browser.cc:266](../../../electron/shell/browser/browser.cc#L266) `is_ready_ = true` | **唯一置位点** |
| 6 | [browser.cc:268](../../../electron/shell/browser/browser.cc#L268) `ready_promise_->Resolve()` | 唤醒 `whenReady()` 的等待者 |
| 7 | [electron_api_app.cc:646](../../../electron/shell/browser/api/electron_api_app.cc#L646) `Emit("ready", launch_info)` | 通知用户 |

`DidFinishLaunching` 的**前两件事**不是事件：先创建 `DIR_USER_DATA` 目录
（[browser.cc:259](../../../electron/shell/browser/browser.cc#L259)），再置 `is_ready_`。
这个顺序解释了「为什么 `ready` 里就能同步写 userData 目录」。

**`app.whenReady()` 在 `is_ready()` 已 true 时走哪个分支？**
答案是**惰性建 Promise 后立刻 resolve**，而不是返回一个已存在的 promise。关键在
[Browser::WhenReady](../../../electron/shell/browser/browser.cc#L274)：

```cpp
v8::Local<v8::Value> Browser::WhenReady(v8::Isolate* isolate) {
  if (!ready_promise_) {                                    // L275
    ready_promise_ = std::make_unique<gin_helper::Promise<void>>(isolate);
    if (is_ready()) {                                       // L277
      ready_promise_->Resolve();                            // L278
    }
  }
  return ready_promise_->GetHandle();                       // L281
}
```

三个反直觉的点：

1. **`ready_promise_` 是 `std::unique_ptr` 成员，只建一次**。第一次调用（无论在 ready 前后）
   创建它；此后所有调用复用同一个 handle —— 所以 `app.whenReady() === app.whenReady()`
   （严格相等，因为返回的是同一个 `v8::Promise` handle，不是新 Promise）。
2. **「already ready」分支在 `if (!ready_promise_)` 内层**。如果 `ready` 事件已经发过、
   且**之前有人调过 `whenReady()`**，那么 L275 判断为 false，**L277-L278 整段不执行** ——
   但它也不需要执行，因为 L268 早已把这个 promise resolve 掉了。
3. **反过来的危险路径**：`ready_promise_` 在 `ready` 之后才第一次被创建时，
   L277 就是唯一的补救。若这个分支不存在，`app.whenReady()` 会永远 pending。
   注释里没有写这一点，但它就是 `app.whenReady() 在 ready 后调用也立即 resolve` 的全部实现。

`is_ready()` 在 C++ 侧被用作**准入闸门**，方向有两种（这点很容易读漏）：

| 方向 | 语义 | 出现处 | 报错文案 |
| --- | --- | --- | --- |
| `if (!is_ready()) throw` | **必须先 ready** | [electron_api_app.cc:1052](../../../electron/shell/browser/api/electron_api_app.cc#L1052) `getSystemLocale`、[1328](../../../electron/shell/browser/api/electron_api_app.cc#L1328)、[1372](../../../electron/shell/browser/api/electron_api_app.cc#L1372)、[1661](../../../electron/shell/browser/api/electron_api_app.cc#L1661) `setProxy`、[1909](../../../electron/shell/browser/api/electron_api_app.cc#L1909) `configureHostResolver`、[ses:1988](../../../electron/shell/browser/api/electron_api_session.cc#L1988) `fromPartition`、[ses:1998](../../../electron/shell/browser/api/electron_api_session.cc#L1998) `fromPath` | `... can only be called after app is ready` / `Session can only be received when app is ready` |
| `if (is_ready()) throw` | **必须早于 ready** | [electron_api_app.cc:1236](../../../electron/shell/browser/api/electron_api_app.cc#L1236) `disableHardwareAcceleration`、[1269](../../../electron/shell/browser/api/electron_api_app.cc#L1269) `disableDomainBlockingFor3DAPIs`、[1641](../../../electron/shell/browser/api/electron_api_app.cc#L1641) `enableSandbox`、[electron_api_protocol.cc:382](../../../electron/shell/browser/api/electron_api_protocol.cc#L382) `registerSchemesAsPrivileged` | `... can only be called before app is ready` |

实测计数：`electron_api_app.cc` 里 `Browser::Get()->is_ready()` 出现 **9 处**（`grep -c`），
方向是 5 个「必须 ready」+ 4 个「必须早于 ready」。
`electron_api_session.cc` 2 处，`electron_api_protocol.cc` 1 处。

**第 9 处不是闸门**，是 [electron_api_app.cc:466](../../../electron/shell/browser/api/electron_api_app.cc#L466)
的 `NotificationCallbackWrapper`：单实例锁的通知回调如果早于 `ready`，
不是抛错而是**推迟到下一个 task**（[electron_api_app.cc:470](../../../electron/shell/browser/api/electron_api_app.cc#L470)）。
这是「双实例启动时第二个实例的 argv 必须能被第一个实例的 `second-instance` 监听器收到」的实现。

### 3.3 阶段 2：三条退出路径的确切落点

#### `app.quit()` —— 可拒绝

`Browser::Quit`（[browser.cc:123](../../../electron/shell/browser/browser.cc#L123)）只有 12 行，
但每一行都是分支：

```cpp
void Browser::Quit() {
  if (is_quitting_) return;                              // L124 重入保护
  is_quitting_ = HandleBeforeQuit();                     // L127 before-quit
  if (!is_quitting_) return;                             // L128 被 preventDefault
  if (WindowList::IsEmpty()) NotifyAndShutdown();         // L131
  else WindowList::CloseAllWindows();                     // L134
}
```

**「可拒绝」有两处，而且第二处会回滚状态**：

1. `before-quit` 里 `event.preventDefault()` → `HandleBeforeQuit()` 返回 false
   （[browser.cc:317](../../../electron/shell/browser/browser.cc#L317)）→ 直接 return。
2. 关窗口时某个 `beforeunload` 返回 false → `WindowList` 通知
   `Browser::OnWindowCloseCancelled`（[browser.cc:323](../../../electron/shell/browser/browser.cc#L323)），
   它**把 `is_quitting_` 改回 false**。这一步是必须的：否则用户点「取消」后
   应用会停在「以为自己在退出」的状态，后续 `window-all-closed` 会走错分支。

`NotifyAndShutdown`（[browser.cc:303](../../../electron/shell/browser/browser.cc#L303)）是 `will-quit` 的发点，
同样可拒绝，且拒绝时也回滚 `is_quitting_`（[browser.cc:310](../../../electron/shell/browser/browser.cc#L310)）:

```cpp
bool prevent_default = false;
observers_.Notify(&BrowserObserver::OnWillQuit, &prevent_default);   // L308
if (prevent_default) { is_quitting_ = false; return; }               // L309-L311
Shutdown();                                                          // L314
```

#### `app.exit(code)` —— 不可拒绝

`Browser::Exit`（[browser.cc:137](../../../electron/shell/browser/browser.cc#L137)）只做参数提取，
立刻转 `ExitWithCode`（[browser.cc:143](../../../electron/shell/browser/browser.cc#L143)）。
**注意它完全不碰 `HandleBeforeQuit` / `NotifyAndShutdown`**，
所以官方文档说「`before-quit` 和 `will-quit` 不会发射」是与代码一致的
（[docs/api/app.md:769](../../../electron/docs/api/app.md#L769)）。

`ExitWithCode` 的主分支（`SetExitCode` 返回 true）：

```
is_quitting_ = true;                                  // L153
is_exiting_ = true;                                   // L156   ← 关键
if (WindowList::IsEmpty()) Shutdown();                // L159-L160
else WindowList::DestroyAllWindows();                 // L164   ← 不询问 beforeunload
```

`is_exiting_` 的唯一作用在 `OnWindowAllClosed`（[browser.cc:330](../../../electron/shell/browser/browser.cc#L330)）：

```cpp
if (is_exiting_) Shutdown();                          // L331  跳过 will-quit
else if (is_quitting_) NotifyAndShutdown();           // L333  走 will-quit
else observers_.Notify(&BrowserObserver::OnWindowAllClosed);  // L336
```

**这就是「`app.exit` 不发 `will-quit`」的实现位置** —— 不是靠某个 `if` 挡住事件，
而是靠 `is_exiting_` 让 `OnWindowAllClosed` 直接跳到 `Shutdown()` 的**上一行**。
这是本文最值得记住的一个「事件被跳过」的实现技巧：**跳过发生在状态机分支，不在事件发射处。**

#### `Browser::ExitWithCode` 里「消息循环没就绪就 `exit(code)`」那条分支的意义

```cpp
void Browser::ExitWithCode(int code) {
  if (!ElectronBrowserMainParts::Get()->SetExitCode(code)) {   // L144
    // Message loop is not ready, quit directly. Nothing below us gets torn
    // down on this path, so at least undo Node's per-process initialization
    // before exit() starts running static destructors underneath any threads
    // Node has started.
    NodeBindings::TearDownOncePerProcess();                     // L149
    exit(code);                                                 // L150
  } else { ... }
}
```

`SetExitCode` 返回 false 的**唯一条件**是 `exit_code_` 还是 `std::nullopt`
（[electron_browser_main_parts.cc:244](../../../electron/shell/browser/electron_browser_main_parts.cc#L244)），
而 `exit_code_` 只在 `WillRunMainMessageLoop` 里被赋值
（[electron_browser_main_parts.cc:653](../../../electron/shell/browser/electron_browser_main_parts.cc#L653)）。
所以这条分支 = **「`app.exit()` 在消息循环开始之前被调用」**。

它存在的**三个理由**（注释只写了第一条，后两条是代码事实）：

| # | 理由 | 证据 |
| ---: | --- | --- |
| 1 | 不能走正常 shutdown：`quit_main_message_loop_` 为空，`Shutdown()` 里那条 `RunQuitClosure` 无处可跑（只留一句「There is no message loop available so we are in early stage」注释，[browser.cc:206](../../../electron/shell/browser/browser.cc#L206)），进程会挂住不退 | 注释 L145-L148 |
| 2 | 不能「什么都不做就 `exit()`」：Node 已经在**其它线程**上起了 uv loop / CA 证书加载线程，`exit()` 会跑静态析构，与那些线程竞争 → `abort()` | 这是 `TearDownOncePerProcess()` 的唯一目的；`spec/fixtures/api/exit-before-ready-after-tls/main.js` 的注释原文即「used to race that thread against exit-time static destruction and abort()」 |
| 3 | **这是设计上承认「不干净」**：注释第一句就是「Nothing below us gets torn down on this path」。窗口、browser context、partition 都不析构 | 与 `spec/api-app.spec.ts` 里那条被 `ifit(!IS_ASAN)` 包住的用例对应（`exit-before-ready-after-tls`）——LeakSanitizer 会把它报成 exit code 1 |

`TearDownOncePerProcess`（[node_bindings.cc:564](../../../electron/shell/common/node_bindings.cc#L564)）是
**进程级、幂等**的：`g_is_initialized` 为假就直接 return（[node_bindings.cc:566](../../../electron/shell/common/node_bindings.cc#L566)），
否则调 `node::TearDownOncePerProcess()`（[node_bindings.cc:568](../../../electron/shell/common/node_bindings.cc#L568)）。
它同时被 `NodeBindings` 析构调用（[node_bindings.cc:560](../../../electron/shell/common/node_bindings.cc#L560)），
两条路径互斥靠那个 `bool`。

#### `process.exit` 为什么被改写

```ts
// lib/browser/init.ts:40
// Map process.exit to app.exit, which quits gracefully. When called without
// an explicit code, fall back to process.exitCode like Node.js does.
process.exit = ((code: number | string | undefined | null) => {
  if (code !== undefined) {
    process.exitCode = code;          // L46  Node.js 在这里做 string→number
  }
  app.exit(process.exitCode || 0);    // L49
}) as typeof process.exit;
```

**三个动机，从强到弱**：

1. **Node 的 `process.exit` 是 `::exit()` 的直接包装** —— 它会立刻杀掉进程，
   跳过 Chromium 的所有清理（窗口销毁、partition flush、`ProcessSingleton` 释放）。
   在 Electron 主进程里这等于「把单实例锁文件留在磁盘上」。
   改写成 `app.exit` 后，`ExitWithCode` 的**正常分支**会
   `DestroyAllWindows()` → `OnWindowAllClosed` → `Shutdown()`（[browser.cc:169](../../../electron/shell/browser/browser.cc#L169)），
   而 `Shutdown()` 里第一步就是给每个 partition 刷 cookie 与 storage
   （[browser.cc:180](../../../electron/shell/browser/browser.cc#L180)）。
2. **语义对齐**：Electron 里 `app.exit()` 就叫「立即退出」，用户从 `process.exit()` 迁移过来
   应该得到同一套行为，而不是一套「更暴力」的行为。
3. **保留 Node 的 code 规范化**：注释直接引了 Node 的
   `internal/process/per_thread.js`，说明 `code !== undefined → process.exitCode = code`
   这一步是为了让 `process.exit('2')`、`process.exit()`（无参，用上一次的 `process.exitCode`）
   这些边角行为与 Node 一致。

**必须知道的副作用**：改写发生在 `browser_init` bundle 里，也就是
**用户 `main` 脚本被加载之前**（[lib/browser/init.ts:120](../../../electron/lib/browser/init.ts#L120)）。
所以用户脚本里任何时刻调 `process.exit()` 都已经拿到改写后的版本。
但**如果代码在 `browser_init` 之前跑**（C++ 侧 `node_init` bundle、`node::OnNodePreload`），
拿到的仍是 Node 原生版本 —— 这是「utility 进程 / 纯 Node 子进程里 `process.exit` 行为不同」的根源。

另外 `app.on('quit')` 会把退出码**回灌**给 `process.emit('exit')`：

```ts
// lib/browser/init.ts:36
app.on('quit', (_event, exitCode) => {
  process.emit('exit', exitCode);       // L37
});
```

于是 `process.on('exit', cb)` 在 Electron 主进程里能收到 `app.exit(123)` 的 123 ——
这正是 `spec/fixtures/api/quit-app/main.js` 断言的东西：
`app.exit(123)` + `process.on('exit', ...)` → 输出 `Exit event with code: 123`
（`spec/api-app.spec.ts:380` 断言 `expect(output).toContain('Exit event with code: 123')`）。
**注意 `process.emit('exit')` 只是发事件，不会真的退出进程** —— 真正退出靠 `app.exit`。

#### 三条路径对照（这张表是本节结论）

| 维度 | `app.quit()` | `app.exit(code)` | `process.exit(code)` |
| --- | --- | --- | --- |
| C++ 入口 | [Browser::Quit:123](../../../electron/shell/browser/browser.cc#L123) | [Browser::Exit:137](../../../electron/shell/browser/browser.cc#L137) → [ExitWithCode:143](../../../electron/shell/browser/browser.cc#L143) | **同上**（JS 层改写） |
| JS 绑定 | [electron_api_app.cc:2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089) | [electron_api_app.cc:2090](../../../electron/shell/browser/api/electron_api_app.cc#L2090) | [init.ts:42](../../../electron/lib/browser/init.ts#L42) → `app.exit` |
| 发 `before-quit` | ✅ 可 preventDefault | ❌ | ❌ |
| 关窗口方式 | `CloseAllWindows()`（走 `beforeunload`） | `DestroyAllWindows()`（不走） | 同左 |
| 发 `will-quit` | ✅ 可 preventDefault | ❌（被 `is_exiting_` 跳过） | ❌ |
| 发 `quit(exitCode)` | ✅ | ✅（`Shutdown` 里统一发） | ✅ |
| 刷 cookie / storage | ✅（[browser.cc:180](../../../electron/shell/browser/browser.cc#L180)） | ✅ 正常分支；❌ 早退分支 | 同左 |
| 未 ready 时 | `Shutdown()` 里无处可退，**挂住** | `::exit()` + Node teardown | 同左 |
| 退出码来源 | `GetExitCode()`（默认 `RESULT_CODE_NORMAL_EXIT`） | 参数 | `process.exitCode \|\| 0` |

> ⚠️ 最后一格是三条路径**行为差异最大**的地方，但差异**不是「退不退」，而是「什么时候退、退得多干净」**：
>
> - `app.exit()` 在 ready 之前调用 → 走 `::exit()`（[browser.cc:150](../../../electron/shell/browser/browser.cc#L150)），
>   **立即**退出，什么都不析构。
> - `app.quit()` 在 ready 之前调用 → `Shutdown()` 立刻把 `is_shutdown_` 置真
>   （[browser.cc:173](../../../electron/shell/browser/browser.cc#L173)），但 `quit_main_message_loop_` 为空，
>   所以 `RunQuitClosure` 这一步**跳过**（[browser.cc:206](../../../electron/shell/browser/browser.cc#L206) 那个 else 分支）。
>   进程**不会立刻退**，而是继续把启动流程走完；等到 `WillRunMainMessageLoop` 里
>   `SetMainMessageLoopQuitClosure`（[main_parts:654](../../../electron/shell/browser/electron_browser_main_parts.cc#L654)）
>   发现 `is_shutdown_` 已为真，**立刻** `RunQuitClosure`（[browser.cc:298](../../../electron/shell/browser/browser.cc#L298)）——
>   消息循环一次都不转就退。
>
> 换言之 `SetMainMessageLoopQuitClosure` 里那个 `if (is_shutdown_)` 分支就是「早退请求的兜底唤醒点」。
> **整条链路没有「挂住」的可能**：`Shutdown()` 的 else 分支只是「先记账，等有人来收」。
> 容易被误读成 bug 的那句注释（「Exiting now would leave defunct processes behind」）说的是
> **为什么不在这里 `exit()`**，不是「不会退出」。

### 3.4 阶段 3：`partition` → `ElectronBrowserContext` 的映射与缓存

#### 三支分支的确切行为

[Session::FromPartition:1816](../../../electron/shell/browser/api/electron_api_session.cc#L1816) 只有 25 行，
但它是整个 `session` 模块的「真相所在」：

| 支 | 条件 | 调用 | `partition` 实参 | `in_memory` | 磁盘路径 `path_` | `storagePath` |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | `partition.empty()` | `GetDefaultBrowserContext`（[ctx:1286](../../../electron/shell/browser/electron_browser_context.cc#L1286)）→ `From("", false)` | `""` | `false` | `DIR_SESSION_DATA`（**不带** `Partitions/`） | 非 null |
| 2 | `starts_with("persist:")` | `From(name, false)`，`name = partition.substr(8)` | **去掉前缀**后的 `name` | `false` | `DIR_SESSION_DATA/Partitions/<escaped(name)>` | 非 null |
| 3 | 其它 | `From(partition, true)` | **原样**（含任意冒号） | `true` | 不设置（空 `path_`） | **`null`** |

三个关键推论：

1. **`persist:` 前缀是「唯一被特殊处理的前缀」，且它会被剥掉。**
   `persist:foo` 与 `foo` 是**两个不同的 context**（前者持久化、后者内存），
   而 `persist:foo` 与 `persist:foo` 是同一个 context。
   但注意 `name` 的派生只做了 `substr(8)`，**没有**任何归一化；
   归一化（小写 + `EscapePath`）发生在 `ElectronBrowserContext` 构造函数里
   （[ctx:257](../../../electron/shell/browser/electron_browser_context.cc#L257) `MakePartitionName`
   与 [ctx:408](../../../electron/shell/browser/electron_browser_context.cc#L408)）。
   也就是说 **`persist:FOO` 与 `persist:foo` 是两个不同的 context（不同 `PartitionKey`），
   但落在同一个磁盘目录**（因为 `ToLowerASCII`）。
   这是一个能用 `storagePath` 观测到的行为，`spec/api-session.spec.ts:2465` 只断言了
   「不同 partition 路径不同」，**没有**断言大小写行为。
2. **`in_memory=true` 的 context 没有磁盘路径**，所以 `storagePath` 是 `null`
   —— `Session::GetPath`（[ses:1510](../../../electron/shell/browser/api/electron_api_session.cc#L1510)）
   在 `IsOffTheRecord()` 为真时返回 `v8::Null`，
   而 `IsOffTheRecord()` 就是 `in_memory_`
   （[ctx:549](../../../electron/shell/browser/electron_browser_context.cc#L549)）。
   等价链：`in_memory_ == IsOffTheRecord() == !isPersistent()`。
   `spec/api-session.spec.ts:2391` 那组用例断言的正是这条链的三个点。
3. **`persist:` 的名字里不能带 `Partitions/` 之外的层级** —— `MakePartitionName` 只做 `EscapePath`，
   它把 `/` 转义掉，所以 `persist:a/b` 不会逃出 `Partitions/` 目录。这是安全边界，不是设计巧合。

#### `From()` / `GetDefaultBrowserContext()` 的创建与缓存

```cpp
// electron_browser_context.cc:1273
ElectronBrowserContext* ElectronBrowserContext::From(
    const std::string& partition, bool in_memory, base::DictValue options) {
  auto& context = ContextMap()[PartitionKey(partition, in_memory)];   // L1277
  if (!context) {                                                    // L1278
    context.reset(new ElectronBrowserContext{std::cref(partition), in_memory,
                                             std::move(options)});    // L1279
  }
  return context.get();                                              // L1282
}
```

四个必须记住的性质：

| 性质 | 实现 | 后果 |
| --- | --- | --- |
| **缓存键是三元组** | `PartitionKey{type, location, in_memory}`（[ctx:333](../../../electron/shell/browser/electron_browser_context.cc#L333)） | `From("x", true)` 与 `From("x", false)` 是**两个** context。这就是为什么 `session.fromPartition('x')` 与 `session.fromPath('/abs/x')` 不会撞车（`type` 不同） |
| **缓存是进程级静态** | `ContextMap()` 用 `base::NoDestructor<std::map<...>>`（[ctx:352](../../../electron/shell/browser/electron_browser_context.cc#L352)） | 与 `Browser` 单例同寿；**不随窗口销毁**。要清只能等进程退出或 `DestroyAllContexts()` |
| **`options` 只在首次创建时生效** | `if (!context)` 才有 `new` | 第二次传不同 `{cache: false}` **静默无效**，不报错。文档说了「There is no way to change the `options` of an existing `Session`」（[docs/api/session.md:49](../../../electron/docs/api/session.md#L49)），代码行为一致 |
| **默认 context 是 `From("", false)`** | [ctx:1288](../../../electron/shell/browser/electron_browser_context.cc#L1288) | 所以默认 context **恒持久化**（`in_memory=false`），且其 `path_` 是 `DIR_SESSION_DATA` 本身而非 `Partitions/` 子目录 |

`GetDefaultBrowserContext` 不是「预先创建的单例」，而是**惰性 alias** —— 它每次调用都走一遍
`From("", false)`，靠 `ContextMap` 兜住。这意味着：
**默认 context 的创建时机 = 第一次有人需要它**。谁先要？
按调用点有四个（`grep` 实测）：

| 调用点 | 何时 |
| --- | --- |
| [electron_api_session.cc:1822](../../../electron/shell/browser/api/electron_api_session.cc#L1822) | `session.defaultSession` / `session.fromPartition('')` |
| [electron_api_menu_roles.cc:154](../../../electron/shell/browser/api/electron_api_menu_roles.cc#L154) | spellcheck 取 prefs 时（无 webContents 兜底） |
| [electron_api_global_shortcut.cc:58](../../../electron/shell/browser/api/electron_api_global_shortcut.cc#L58) | 全局快捷键注册 |
| [devtools_manager_delegate.cc:452](../../../electron/shell/browser/ui/devtools_manager_delegate.cc#L452) | DevTools 前端 |

**`session.defaultSession` 与 `fromPartition('')` 是同一个 getter**：
`lib/browser/api/session.ts` 里
`get defaultSession() { return fromPartition(''); }`（[ts:99](../../../electron/lib/browser/api/session.ts#L99)），
且 `spec/api-session.spec.ts:48` 明确断言 `expect(session.defaultSession).toBe(session.fromPartition(''))`。
**「创建时机差」这个问题的正确答案是：没有差别。** 两者都是惰性的，都在第一次求值时创建。

> 但 `lib/browser/init.ts` 里有一行必须注意：它在加载用户脚本**之前**就
> `require('@electron/internal/browser/api/protocol')`（[init.ts:77](../../../electron/lib/browser/init.ts#L77)），
> 而 `protocol.ts` 顶层的 `protocol` 对象大量成员是
> `(...args) => session.defaultSession.protocol.xxx(...)`（[protocol.ts:262](../../../electron/lib/browser/api/protocol.ts#L262) 起）——
> **这些是 thunk，求值时不会创建 session**，只在真正调用时才触发 `defaultSession`。
> 所以「`protocol` 模块被提前加载」不等于「默认 session 被提前创建」。

#### `Session` 层的第二级缓存

`ElectronBrowserContext` 已经保证「一个 partition 一个 context」，但 `api::Session` 是**另一层**对象，
也可能被重复请求。去重靠 `SupportsUserData`：

```cpp
// electron_api_session.cc:1770
gin::WeakCell<Session>* Session::FromBrowserContext(content::BrowserContext* context) {
  auto* data = static_cast<UserDataLink*>(context->GetUserData(kElectronApiSessionKey));  // L1773
  if (data && data->session) return data->session.Get();
  return nullptr;
}
```

写入发生在 `Session` 构造函数（[ses:610](../../../electron/shell/browser/api/electron_api_session.cc#L610)），
存的是 `cppgc::WeakPersistent<gin::WeakCell<Session>>`（[ses:582](../../../electron/shell/browser/api/electron_api_session.cc#L582)）。
**是弱引用**，所以 JS 侧 `Session` 被 GC 后 `FromOrCreate` 会重新造一个（[ses:1791](../../../electron/shell/browser/api/electron_api_session.cc#L1791)）。

`FromOrCreate` 在「新建」分支上做三件事，顺序不能换：

1. `cppgc::MakeGarbageCollected<Session>`（[ses:1796](../../../electron/shell/browser/api/electron_api_session.cc#L1796)）
   —— 构造函数里建 `Protocol`、挂 `DownloadManager` observer、写 `UserDataLink`；
2. `gin_helper::CallMethod(isolate, session, "_init")`（[ses:1800](../../../electron/shell/browser/api/electron_api_session.cc#L1800)）
   —— **反向调用 JS** 的 `Session.prototype._init`（[session.ts:8](../../../electron/lib/browser/api/session.ts#L8)），
   做的是废弃告警与 `extensions` 事件转发；
   **带 `v8::TryCatch`**（[ses:1799](../../../electron/shell/browser/api/electron_api_session.cc#L1799)），
   抛了就 `TriggerUncaughtException` 并返回 `nullptr`（[ses:1801](../../../electron/shell/browser/api/electron_api_session.cc#L1801)）；
3. `App::Get()->EmitWithoutEvent("session-created", wrapper)`（[ses:1810](../../../electron/shell/browser/api/electron_api_session.cc#L1810)）
   —— 注意是 **`EmitWithoutEvent`**，不是 `Emit`：该事件**不带 `Event` 对象**，
   所以监听器里没有 `event.preventDefault()`，参数只有 `session`。
   与文档一致（[docs/api/app.md:687](../../../electron/docs/api/app.md#L687) 只列了 `session` 一个参数）。

`FromPartition` 最后还有一个「只在默认 context 首次创建时」的预热：

```cpp
const bool creating = !FromBrowserContext(browser_context);         // L1831
Session* session = FromOrCreate(isolate, browser_context);          // L1832
if (creating && partition.empty()) {                                // L1836
  content::SpareRenderProcessHostManager::Get().WarmupSpare(browser_context);  // L1837
}
```

注释解释了它的用途：「One renderer started ahead of the first window; the first sandboxed
WebContents takes it」。**只对默认 context 生效**，因为 `creating && partition.empty()`
两个条件必须同时成立 —— 而 `creating` 为真意味着此前没人建过 session。

### 3.5 阶段 4：`protocol.handle` 如何落到 `ElectronURLLoaderFactory`

这是一条**跨 4 个文件、2 张表、1 个 Mojo 接口**的链路，必须分段看。

#### 第 1 段：JS 层的分流（`http`/`https`/`file` 走拦截）

```ts
// lib/browser/api/protocol.ts:154
Protocol.prototype.handle = function (scheme, handler) {
  const register = isBuiltInScheme(scheme) ? this.interceptProtocol : this.registerProtocol;  // L159
  const success = register.call(this, scheme, async (preq, cb) => { ... });                   // L160
  if (!success) throw new Error(`Failed to register protocol: ${scheme}`);                    // L223
};
```

`isBuiltInScheme` 在 JS 侧是硬编码三个（[protocol.ts:22](../../../electron/lib/browser/api/protocol.ts#L22)）：
`['http', 'https', 'file']`。而 C++ 侧 `ProtocolRegistry::IsBuiltinScheme`
有 **15 个**（[reg:78](../../../electron/shell/browser/protocol_registry.cc#L78) 起：`about`/`blob`/`data`/`file`/
`filesystem`/`http`/`https`/`javascript`/`view-source`/`ws`/`wss`/`chrome`/`chrome-extension`/
`chrome-untrusted`/`devtools`）。

**这两份名单不一致，而且是有意的**：

- JS 那份决定「走 intercept 还是 register」；
- C++ 那份决定「`RegisterSource` 是否允许」（[reg:90](../../../electron/shell/browser/protocol_registry.cc#L90)
  `if (IsBuiltinScheme(scheme) || handlers_.contains(scheme)) return false;`）。

对 `data:`、`blob:` 这类 scheme 调 `protocol.handle` 会走 `registerProtocol` 分支，
而 C++ 的 `RegisterProtocol` **不检查** `IsBuiltinScheme`（[reg:105](../../../electron/shell/browser/protocol_registry.cc#L105)，
只有 `sources_.contains(scheme)` 一个前置），所以能注册成功 —— 但请求根本不会到这里
（`data:`/`blob:` 由 Blink 直接处理）。这是一个「能注册但永远不生效」的静默坑。

#### 第 2 段：C++ 的两张表

```cpp
// electron_api_protocol.cc:235
Protocol::Error Protocol::RegisterProtocol(ProtocolType type, const std::string& scheme,
                                          const ProtocolHandler& handler) {
  bool added = protocol_registry_->RegisterProtocol(type, scheme, handler);  // L238
  return added ? Error::kOK : Error::kRegistered;
}
```

`ProtocolRegistry` 里有**两张独立的 `HandlersMap`**（[reg:42](../../../electron/shell/browser/protocol_registry.cc#L42)、
[reg:82](../../../electron/shell/browser/protocol_registry.cc#L82)）：

| 表 | 写入 API | 写入函数 | 生效路径 | 是否影响 webRequest |
| --- | --- | --- | --- | --- |
| `handlers_` | `registerProtocol` / `register*Protocol` | [reg:105](../../../electron/shell/browser/protocol_registry.cc#L105) `try_emplace` | [reg:46](../../../electron/shell/browser/protocol_registry.cc#L46) 进 `NonNetworkURLLoaderFactoryMap`（**建表期**） | 不经过 |
| `intercept_handlers_` | `interceptProtocol` / `intercept*Protocol` | [reg:124](../../../electron/shell/browser/protocol_registry.cc#L124) `try_emplace` + [reg:130](../../../electron/shell/browser/protocol_registry.cc#L130) `InterceptedProtocolsChanged()` | [proxying:875](../../../electron/shell/browser/net/proxying_url_loader_factory.cc#L875) 请求期查表、替换 target factory | **必须经过**（`ProxyingURLLoaderFactory` 本身就是 webRequest 的代理） |

**这个区别是理解「为什么 `protocol.handle('http')` 能被 webRequest 看到」的关键**：
拦截表要能被 webRequest 拦截，就必须在 `ProxyingURLLoaderFactory` 里查；
注册表是「这个 scheme 根本没有网络实现」，只能在 factory bundle 建表时静态挂上去。

`InterceptedProtocolsChanged`（[ctx:670](../../../electron/shell/browser/electron_browser_context.cc#L670)）
做的是把当前拦截 scheme 列表推给 `InterceptState`，让 IO 线程的闸门知道
「这次请求要不要绕道 UI 线程」（[browser.cc:180](../../../electron/shell/browser/browser.cc#L180) 附近无关，
见 [ctx:672](../../../electron/shell/browser/electron_browser_context.cc#L672)）。
**没有这一步，拦截表就是空的** —— 这是「`handle('http')` 返回成功但请求不进 handler」的排查点。

#### 第 3 段：`ElectronURLLoaderFactory` 的创建与回调

两条路径最终都汇聚到同一个工厂：

```cpp
// electron_url_loader_factory.cc:506
mojo::PendingRemote<network::mojom::URLLoaderFactory>
ElectronURLLoaderFactory::Create(ProtocolType type, const ProtocolHandler& handler,
                                 base::WeakPtr<ElectronBrowserContext> browser_context) {
  mojo::PendingRemote<network::mojom::URLLoaderFactory> pending_remote;
  base::MakeSelfDeleting<ElectronURLLoaderFactory>(                        // L514
      type, handler, std::move(browser_context),
      pending_remote.InitWithNewPipeAndPassReceiver());
  return pending_remote;
}
```

**`SelfDeletingURLLoaderFactory`** 这个基类很关键：它自己管生命周期，
「没有 receiver 了就删自己」。所以 **`Create` 不需要调用方持有返回值**，
返回的是个 `PendingRemote`，绑定出去就撒手。这也解释了为什么没有 `unique_ptr` 管理。

请求到达时：

```cpp
// electron_url_loader_factory.cc:534
void ElectronURLLoaderFactory::CreateLoaderAndStart(...) {
  if (IsCorsDisabledSchemeRequest(request)) {                    // L549
    FailCorsDisabledSchemeRequest(std::move(client)); return;    // L550
  }
  mojo::PendingRemote<network::mojom::URLLoaderFactory> target_factory;
  this->Clone(target_factory.InitWithNewPipeAndPassReceiver());   // L558  重定向时用自己
  handler_.Run(request, base::BindOnce(&ElectronURLLoaderFactory::StartLoading, ...));  // L560
}
```

**`IsCorsDisabledSchemeRequest` 那道闸门是 Electron 加的补丁**（注释 L543-L548 明说）：
subresource 请求走 renderer 的 per-scheme factory bundle 时**绕过了 `CorsURLLoaderFactory`**，
所以要把 `kCorsDisabledScheme` 这个检查在这里复制一遍。
后果：一个 `{supportFetchAPI: true}` 但**没有** `{corsEnabled: true}` 的自定义 scheme，
跨源页面读不到它的响应 —— 这是安全边界，不是 bug。

`StartLoading`（[elf:581](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L581)）拿到 JS 的
`Response` 后按 `ProtocolType` 分派（[elf:676](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L676) 起）。
`protocol.handle` 走的是 `kFree`（[electron_api_protocol.cc:344](../../../electron/shell/browser/api/electron_api_protocol.cc#L344)
把 `registerProtocol` 绑到 `RegisterProtocolFor<ProtocolType::kFree>`），
所以**只会进 `case ProtocolType::kFree` 那一支**（[elf:729](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L729)），
由 `data` 的实际类型推断（`ArrayBufferView` / `string` / stream / `url` / `path`）。
其中 `url` 那一支会转成 `StartLoadingHttp`
（[elf:760](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L760) → [elf:820](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L820)），
**此时才会建 `SimpleURLLoaderWrapper`（即 `net::URLRequest`）** ——
这是 `protocol.handle` 里唯一「绕回去走网络栈」的分支，
也是「handler 里 `fetch()` 一个 http URL 再原样返回」这种写法的实际路径。
注释在 [elf:677](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L677) 写着
「DEPRECATED: Soon only `|kFree|` will be supported!」——
意思是 `registerStringProtocol` 等 5 个老 API 最终会并入 `kFree`。

**还有一条「零拷贝」快路**：如果 handler 直接返回 `net.fetch()` 的结果且 body 未被触碰，
`relayUntouchedFetch`（[protocol.ts:136](../../../electron/lib/browser/api/protocol.ts#L136)）会
`urlLoader.hold()` 后把 `{loader, data}` 一起回传（[protocol.ts:211](../../../electron/lib/browser/api/protocol.ts#L211)），
C++ 侧走 `StartLoadingRelay`（[elf:746](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L746)），
**响应体不再经过 JS**。这是 `protocol.handle` 里唯一一条「JS 不参与搬运」的路径，
判断条件是 `res.body === fetched.body && !res.bodyUsed && !res.body.locked`（[protocol.ts:138](../../../electron/lib/browser/api/protocol.ts#L138)）。

### 3.6 阶段 5：权限请求链 —— `ElectronPermissionManager` → 哪个 JS 事件

**这个问题的标准答案是：没有 JS 事件。** `ElectronPermissionManager` 直接调用
**用户通过 `session.setPermissionRequestHandler()` 注册的回调**，
不经过 `EventEmitter`（没有 `emit('permission-request')` 这种东西）。
本树全仓 grep `permission-request` 只在 `docs/api/session.md` 命中，
`shell/` 与 `lib/` 里**零命中** —— 这一点必须写清楚，因为很容易凭印象说成事件。

完整链路：

```
渲染进程请求（getUserMedia / Notification.requestPermission / ...）
   ↓ Chromium content::PermissionControllerDelegate
ElectronPermissionManager::RequestPermissionsFromCurrentDocument   pm:287
   ↓ 把 PermissionDescriptor → PermissionType
ElectronPermissionManager::RequestPermissionsWithDetails          pm:203
   ↓
   ├─ request_handler_ 为空 ─→ 全部按 GRANTED 处理                  pm:213 / pm:233
   └─ 否则
        details.requestingUrl / isMainFrame 补齐                   pm:251 / pm:255
        request_handler_.Run(web_contents, permission, cb, details) pm:263
          ↓ 这个 handler 是 Session 包装过的 lambda
        ElectronPermissionManager::RequestHandler（由
          Session::SetPermissionRequestHandler 构造）              ses:927 / ses:951
          ↓ gin 把 C++ callback 转成 JS 函数调用
        用户函数 (webContents, permission, callback, details)
          ↓ callback(true / false)
        ElectronPermissionManager::OnPermissionResponse            pm:267
          ↓ 多个权限全部到齐才 RunCallback                         pm:276
        content::PermissionResult 回到 Chromium
```

三个必须知道的点：

1. **`request_handler_` 为 null 时是「全放行」，不是「全拒绝」**（[pm:233](../../../electron/shell/browser/electron_permission_manager.cc#L233)）。
   但有两个例外：
   - `MIDI_SYSEX` 额外调 `GrantSendMidiSysExMessage`（[pm:217](../../../electron/shell/browser/electron_permission_manager.cc#L217)）——
     因为 MIDI sysex 是**进程级**策略，不只是返回 GRANTED 就够；
   - `GEOLOCATION` 若命令行禁用了定位则返回 DENIED（[pm:223](../../../electron/shell/browser/electron_permission_manager.cc#L223)），
     否则要 `UserDidOptIntoLocationServices()`（[pm:230](../../../electron/shell/browser/electron_permission_manager.cc#L230)）。
   **默认全放行是 Electron 的既有契约**（应用自己负责安全），不是遗漏。
2. **fenced frame 里的请求直接被拒**，不进 handler（[pm:189](../../../electron/shell/browser/electron_permission_manager.cc#L189)
   `IsNestedWithinFencedFrame()`）。这是 Chromium 的隐私要求，Electron 照抄。
3. **`details` 的字段是「补充式」的**：`requestingUrl` 与 `isMainFrame` 只在
   **调用方没填**时才由 manager 填（[pm:250](../../../electron/shell/browser/electron_permission_manager.cc#L250)、[pm:254](../../../electron/shell/browser/electron_permission_manager.cc#L254) `if (!details.Find(...))`）。
   因为 `WebContentsPermissionHelper::RequestOpenExternalPermission` 会自己带上
   「谁发起的」信息（[web_contents_permission_helper.cc:383](../../../electron/shell/browser/web_contents_permission_helper.cc#L383)），
   那时 `render_frame_host` 已不能代表发起者。

**检查链（同步）是另一条**，与请求链**完全独立**：

```
ElectronPermissionManager::CheckPermissionWithDetails              pm:347
   ├─ GEOLOCATION + 命令行禁用 → false
   ├─ check_handler_ 为空 → true                                    pm:356-L357
   └─ check_handler_.Run(web_contents, permission, origin, details)  pm:382
```

`check_handler_` 由 `session.setPermissionCheckHandler()` 注册（[ses:957](../../../electron/shell/browser/api/electron_api_session.cc#L957)）。
**两条链的默认值都是「放行」，但语义不同**：请求链的放行是「同意」，
检查链的放行是「声称已授权」。`session` 文档明确说两者要配合用
（[docs/api/session.md:1491](../../../electron/docs/api/session.md#L1491)：「you must also implement
`setPermissionRequestHandler` to get complete permission handling」）。

其余三个 handler 都是**特定设备域**，不参与主链：

| handler | 注册点 | 触发点 | 默认 |
| --- | --- | --- | --- |
| `device_permission_handler_` | [ses:992](../../../electron/shell/browser/api/electron_api_session.cc#L992) | [pm:386](../../../electron/shell/browser/electron_permission_manager.cc#L386) `CheckDevicePermission` | 回落到 `browser_context->CheckDevicePermission`（设备授权表） |
| `protected_usb_handler_` | [ses:1004](../../../electron/shell/browser/api/electron_api_session.cc#L1004) | [pm:426](../../../electron/shell/browser/electron_permission_manager.cc#L426) | 原样返回 classes |
| `bluetooth_pairing_handler_` | [ses:1016](../../../electron/shell/browser/api/electron_api_session.cc#L1016) | [pm:335](../../../electron/shell/browser/electron_permission_manager.cc#L335) | 返回 `{confirmed: false}` |

**`GetPermissionControllerDelegate` 是惰性创建的**（[ctx:589](../../../electron/shell/browser/electron_browser_context.cc#L589)）——
`permission_manager_` 第一次被访问才 `make_unique`。所以「没设过任何 permission handler 的 session」
在第一次有权限请求之前**没有 manager 实例**。这不影响行为（那时代码路径本来也不会被调用），
但用「有没有 manager」做诊断会误判。

### 3.7 `session` 的属性域：7 个 lazy 子对象

`Session` 的 `FillObjectTemplate`（[ses:1868](../../../electron/shell/browser/api/electron_api_session.cc#L1868)）注册了
**50 个 `SetMethod` + 9 个 `SetProperty`**。其中 7 个 `SetProperty` 是**惰性创建的子 API 对象**，
不是简单字段：

| JS 属性 | getter | 创建时机 | 底层 |
| --- | --- | --- | --- |
| `cookies` | [ses:1408](../../../electron/shell/browser/api/electron_api_session.cc#L1408) | 首次读 | `Cookies::Create`（[cookies:467](../../../electron/shell/browser/api/electron_api_cookies.cc#L467)） |
| `protocol` | [ses:1423](../../../electron/shell/browser/api/electron_api_session.cc#L1423) | **构造函数里就建好了**（[ses:608](../../../electron/shell/browser/api/electron_api_session.cc#L608)） | `Protocol::Create(registry)` |
| `serviceWorkers` | [ses:1427](../../../electron/shell/browser/api/electron_api_session.cc#L1427) | 首次读 | `ServiceWorkerContext::Create` |
| `webRequest` | [ses:1435](../../../electron/shell/browser/api/electron_api_session.cc#L1435) | 首次读 | `WebRequest::Create`（[web_request:953](../../../electron/shell/browser/api/electron_api_web_request.cc#L953)） |
| `netLog` | [ses:1442](../../../electron/shell/browser/api/electron_api_session.cc#L1442) | 首次读 | `NetLog::Create` |
| `extensions` | [ses:1415](../../../electron/shell/browser/api/electron_api_session.cc#L1415) | 首次读 | 受 `ENABLE_ELECTRON_EXTENSIONS` 编译门控 |
| `storagePath` | [ses:1510](../../../electron/shell/browser/api/electron_api_session.cc#L1510) | 每次求值 | 直接读 `browser_context_->GetPath()`，内存 session 返回 `null` |

**`protocol` 是唯一在构造函数里就创建的**，因为
`ProtocolRegistry` 由 context 持有（[ctx:390](../../../electron/shell/browser/electron_browser_context.cc#L390)），
而 `Session` 必须保证「同一 context 的 `protocol` 对象恒等」——
如果做成惰性，`webRequest` 的某些路径可能在 `protocol` 之前就触发请求。
这也是为什么 `lib/browser/init.ts` 提前 `require` 了 `protocol`（[init.ts:77](../../../electron/lib/browser/init.ts#L77)）：
注释说「Load protocol module to ensure it is populated on app ready」。

**`storagePath` 是 `SetProperty` 而不是 `SetMethod`**（[ses:1950](../../../electron/shell/browser/api/electron_api_session.cc#L1950)），
同一个 getter 又被注册成 `getStoragePath()` 方法（[ses:1939](../../../electron/shell/browser/api/electron_api_session.cc#L1939)）——
**两个名字一个实现**，属性是新 API，方法是旧的。

`Session` 的销毁路径也值得单列：`OnBeforeMicrotasksRunnerDispose`
（[ses:1974](../../../electron/shell/browser/api/electron_api_session.cc#L1974)）里
`Dispose()` + `Invalidate()` + `browser_context_ = nullptr` + `keep_alive_.Clear()`。
**`keep_alive_` 是 `gin_helper::SelfKeepAlive<Session>`**（[electron_api_session.h:233](../../../electron/shell/browser/api/electron_api_session.h#L233)），
它的存在意味着 `Session` 在 JS 引用消失后**不会立即被 GC**，必须显式 `Clear()`。
`Dispose()` 首行 `if (!keep_alive_) return;`（[ses:631](../../../electron/shell/browser/api/electron_api_session.cc#L631)）——
所以 **`Dispose()` 只会真正执行一次**，重复调用是幂等的。
这个模式与 FLOW-02 里讲的 `SelfKeepAlive` 契约一致。

---

## 4. 三组「看着像 A、其实是 B」的对照

### 4.1 `Browser` 的四个 bool：谁管什么

这是本文最容易读错的地方。四个 bool 都在 `browser.h` 里，各自表达一件事：

| 字段 | 声明 | 置 true | 置 false | 语义 |
| --- | --- | --- | --- | --- |
| `is_ready_` | [browser.h:375](../../../electron/shell/browser/browser.h#L375) | [browser.cc:266](../../../electron/shell/browser/browser.cc#L266) `DidFinishLaunching` | **永不** | `ready` 事件已发过；`app.isReady()` 的判据 |
| `is_quitting_` | [browser.h:355](../../../electron/shell/browser/browser.h#L355) | [browser.cc:127](../../../electron/shell/browser/browser.cc#L127) `Quit()`、[browser.cc:153](../../../electron/shell/browser/browser.cc#L153) `ExitWithCode`、[browser.cc:174](../../../electron/shell/browser/browser.cc#L174) `Shutdown()` | [browser.cc:310](../../../electron/shell/browser/browser.cc#L310) `will-quit` 被拒、[browser.cc:327](../../../electron/shell/browser/browser.cc#L327) `beforeunload` 被拒 | 「退出流程已启动」；`Quit()` 的重入保护 |
| `is_exiting_` | [browser.h:372](../../../electron/shell/browser/browser.h#L372) | [browser.cc:156](../../../electron/shell/browser/browser.cc#L156) `ExitWithCode` 正常分支 | **永不** | 「这次退出是 `app.exit()` 发起的」→ 跳过 `will-quit` |
| `is_shutdown_` | [browser.h:378](../../../electron/shell/browser/browser.h#L378) | [browser.cc:173](../../../electron/shell/browser/browser.cc#L173) `Shutdown()` | **永不** | 「`Shutdown()` 已执行」；`NotifyAndShutdown` / `SetMainMessageLoopQuitClosure` 的幂等保护 |

**四个 bool 里只有 `is_quitting_` 会回滚**，这是它与其他三个的本质差别：
`is_ready_` / `is_exiting_` / `is_shutdown_` 都是**单向闩锁**，一旦置位不可撤销；
`is_quitting_` 是**可逆状态**，因为「用户可能在 `before-quit` 或 `beforeunload` 里取消」。

这个设计的代价：**`is_quitting_` 必须被每一处取消路径显式回滚**，
两处都写了（[browser.cc:310](../../../electron/shell/browser/browser.cc#L310)、[browser.cc:327](../../../electron/shell/browser/browser.cc#L327)），
漏一处就会「取消后应用仍然认为自己在退出」。而 `is_exiting_` 永不回滚是安全的，
因为 `app.exit()` 语义上不接受取消。

### 4.2 `partition` 三种写法 × 三个可观测属性

同一个字符串在三个 API 上给出三种答案，这张表能一次性消掉大部分误解：

| `partition` 实参 | `isPersistent()` | `storagePath` | 与谁共享 context | 落盘目录 |
| --- | --- | --- | --- | --- |
| `''`（`defaultSession`） | `true` | 非 null（`DIR_SESSION_DATA`） | 所有 `''` | `DIR_SESSION_DATA` **本身** |
| `persist:foo` | `true` | 非 null | 所有 `persist:foo` | `DIR_SESSION_DATA/Partitions/foo` |
| `persist:FOO` | `true` | 非 null | 只与 `persist:FOO` | `DIR_SESSION_DATA/Partitions/foo`（**大小写折叠后同名**） |
| `foo` | `false` | `null` | 所有 `foo` | 不落盘 |
| `foo:bar` | `false` | `null` | 所有 `foo:bar` | 不落盘 |

> 第 3 行是本文发现的唯一「同一目录、不同 context」的情形：
> `PartitionKey` 存的是原始字符串（区分大小写，[ctx:335](../../../electron/shell/browser/electron_browser_context.cc#L335)），
> 而磁盘目录名经过 `ToLowerASCII`（[ctx:258](../../../electron/shell/browser/electron_browser_context.cc#L258)）。
> 两个 context 会写同一个 `Preferences` 文件 → **prefs 互相覆盖**。
> 这不是理论问题：`session.fromPartition('persist:A')` 与 `persist:a` 同时存在时，
> cookie/storage 是隔离的（不同 StoragePartition），但 `Preferences` 是同一份。
> 归入 `open_questions` 之外的风险提示：**不要用大小写不同的同名字 partition。**

### 4.3 三个 `ready` 相关 API 的差别

| 调用 | 落到 | ready 之前 | ready 之后 | 备注 |
| --- | --- | --- | --- | --- |
| `app.isReady()` | `Browser::is_ready`（[electron_api_app.cc:2099](../../../electron/shell/browser/api/electron_api_app.cc#L2099)） | `false` | `true` | 纯读，无副作用，**不会创建 promise** |
| `app.whenReady()` | `Browser::WhenReady`（[electron_api_app.cc:2100](../../../electron/shell/browser/api/electron_api_app.cc#L2100)） | 建 promise，等 `DidFinishLaunching` | 若尚未建过则建后**立刻 resolve** | **有副作用**：第一次调用会创建 `ready_promise_` |
| `app.on('ready', fn)` | `App::OnFinishLaunching` → `Emit`（[electron_api_app.cc:646](../../../electron/shell/browser/api/electron_api_app.cc#L646)） | 挂监听，等发射 | **永不触发** | 与 Node `EventEmitter` 语义一致，没有「补发」 |

**三者不可互换**：ready 之后写 `app.on('ready')` 是**静默失效**（不报错、不触发），
这是「应用在 ready 后动态加载模块」时最常见的坑。
正确写法是先 `if (app.isReady())` 否则 `app.whenReady()`。

而 `app.whenReady()` 返回的是**同一个 Promise 对象**（因为 `ready_promise_` 是成员），
所以 `app.whenReady() === app.whenReady()` 为 `true`。
这个性质在 `whenReady().then(...)` 里再调 `whenReady()` 时会体现 —— 不会产生第二个微任务队列。

---

## 5. 排查手段

### 5.1 按现象索引

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `session.fromPartition` 抛 `Session can only be received when app is ready` | [ses:1988](../../../electron/shell/browser/api/electron_api_session.cc#L1988) | 在 `ready` 前调用了 `session.*`。注意 `session.fromPath` 是**同一道闸门**（[ses:1998](../../../electron/shell/browser/api/electron_api_session.cc#L1998)） |
| `app.quit()` 没反应、进程不退 | [browser.cc:131](../../../electron/shell/browser/browser.cc#L131) / [browser.cc:204](../../../electron/shell/browser/browser.cc#L204) | ① 有窗口的 `beforeunload` 返回了 false（`is_quitting_` 被回滚，[browser.cc:327](../../../electron/shell/browser/browser.cc#L327)）；② `before-quit` 里 `preventDefault()`；③ **不是**「ready 前调用」——那条路径会在 `SetMainMessageLoopQuitClosure` 里被兜底唤醒（[browser.cc:298](../../../electron/shell/browser/browser.cc#L298)），只是不会跑消息循环 |
| `app.quit()` 在 ready 前调用后「窗口没关但进程退了」 | [browser.cc:169](../../../electron/shell/browser/browser.cc#L169) | `Shutdown()` 只发 `will-quit`/`quit` 并刷盘；**已存在的窗口不会被 `DestroyAllWindows`**（那条只在 `ExitWithCode` 里）。若在 ready 前就建了窗口，它们随进程一起消失，`beforeunload` 不执行 |
| `app.exit()` 后 `will-quit` 没触发 | [browser.cc:331](../../../electron/shell/browser/browser.cc#L331) | 设计如此：`is_exiting_` 让 `OnWindowAllClosed` 跳过 `NotifyAndShutdown`。要清理就监听 `quit`，不要监听 `will-quit` |
| `app.exit()` 后退出码不对 | [electron_browser_main_parts.cc:243](../../../electron/shell/browser/electron_browser_main_parts.cc#L243) | `SetExitCode` 调了 `BrowserMainRunner::SetOverrideResultCode`；若走早退分支（`::exit`）则直接是参数值 |
| `process.on('exit')` 收到 `undefined` | [init.ts:36](../../../electron/lib/browser/init.ts#L36) | 只在 `app.on('quit')` 之后回灌；若走了 `ExitWithCode` 的早退分支（`::exit`），**`quit` 事件不会发**，`exit` 也不会发 |
| `session.defaultSession` 与 `webContents.session` 不是同一个对象 | [ses:1770](../../../electron/shell/browser/api/electron_api_session.cc#L1770) | 只有当 `webContents` 用了非空 `partition` 才会不同。`new BrowserWindow({partition: 'x'})` 的 session 与默认 session 是两个 context |
| 传了 `{ cache: false }` 但不生效 | [ctx:1278](../../../electron/shell/browser/electron_browser_context.cc#L1278) | `options` 只在 `!context` 时被消费。该 partition 之前被创建过就静默忽略（文档 [session.md:49](../../../electron/docs/api/session.md#L49) 明说） |
| `persist:x` 的 `storagePath` 与预期不符 | [ctx:408](../../../electron/shell/browser/electron_browser_context.cc#L408) | 路径是 `DIR_SESSION_DATA/Partitions/<ToLowerASCII+EscapePath>`；**不是** `persist:x` 原串 |
| 两个大小写不同的 `persist:` 互相污染设置 | [ctx:258](../../../electron/shell/browser/electron_browser_context.cc#L258) | `PartitionKey` 区分大小写、目录名折叠大小写 → 两个 context 共用一个 `Preferences` |
| `protocol.handle('foo')` 返回成功但请求不进 handler | [reg:46](../../../electron/shell/browser/protocol_registry.cc#L46) | ① scheme 未 `registerSchemesAsPrivileged({standard: true})`；② factory bundle 只在**建表期**读 `handlers_`，运行期新注册的 `registerProtocol` 需要新建 renderer/导航才会生效（`registerSource`/`interceptProtocol` 不受此限） |
| `protocol.handle('http')` 不生效 | [ctx:670](../../../electron/shell/browser/electron_browser_context.cc#L670) | 拦截表必须把 scheme 推给 `InterceptState`；若 `interceptProtocol` 返回 `false`（已在表里）就不会有第二次 `InterceptedProtocolsChanged` |
| `protocol.handle` 里抛错，页面只看到 `ERR_UNEXPECTED` | [protocol.ts:190](../../../electron/lib/browser/api/protocol.ts#L190) | handler 的 catch 把一切异常转成 `ERR_UNEXPECTED`（`-9`），原始错误只进 `console.error`（[protocol.ts:219](../../../electron/lib/browser/api/protocol.ts#L219)） |
| 自定义 scheme 的 fetch 跨源读不到响应 | [elf:549](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L549) | `IsCorsDisabledSchemeRequest` 闸门：需要同时 `{supportFetchAPI: true, corsEnabled: true}` |
| `setPermissionRequestHandler` 设了但没被调用 | [pm:213](../../../electron/shell/browser/electron_permission_manager.cc#L213) | ① handler 设成 `null` 会让 `request_handler_` 变空 → 走「全放行」；② fenced frame 内直接拒（[pm:189](../../../electron/shell/browser/electron_permission_manager.cc#L189)） |
| `setPermissionCheckHandler` 返回 false 但仍能拿到权限 | [pm:347](../../../electron/shell/browser/electron_permission_manager.cc#L347) | 请求链与检查链**独立**；检查链只影响 `GetPermissionStatus*`，请求链照走 |
| `ses.setPermissionRequestHandler` 里 `details` 少了字段 | [pm:250](../../../electron/shell/browser/electron_permission_manager.cc#L250) | `requestingUrl`/`isMainFrame` 是**补充式**填充，调用方已给就不覆盖 |
| `session-created` 监听器里没有 `event` 参数 | [ses:1810](../../../electron/shell/browser/api/electron_api_session.cc#L1810) | 用的是 `EmitWithoutEvent`（[event_emitter_mixin.h:45](../../../electron/shell/browser/event_emitter_mixin.h#L45)），不是 `Emit` |
| `session-created` 不触发 | [ses:1831](../../../electron/shell/browser/api/electron_api_session.cc#L1831) | 只有**新建** session 才发；已有 context 复用时不发。`fromPartition` 同一个串第二次调用是静默的 |
| 想确认某个 `app.xxx` 是不是生命周期 API | [electron_api_app.cc:2086](../../../electron/shell/browser/api/electron_api_app.cc#L2086) | 92 项注册里 37 项绑 `Browser`、51 项绑 `App`、4 项绑自由函数。生命周期只有 5 个（第 3.1 节表）；名字带 `quit`/`exit`/`ready` 是唯一可靠的线索 |

### 5.2 只读排查命令（禁用 `npx`，见仓库 `CLAUDE.md`）

```bash
cd /home/edwin/SourceCode/electron

# 哪些 app.* 走 Browser 状态机（生命周期面就这 5 个）
sed -n '2086,2250p' shell/browser/api/electron_api_app.cc | grep -n "Browser::"

# 所有 is_ready 闸门的方向（5 个 !ready + 4 个 ready + 1 个非闸门）
grep -n "Browser::Get()->is_ready()" shell/browser/api/electron_api_app.cc

# partition 三支就这三行
sed -n '1816,1840p' shell/browser/api/electron_api_session.cc

# 两张协议表各自的写入点（注册 vs 拦截）
grep -n "handlers_\|intercept_handlers_" shell/browser/protocol_registry.cc

# 权限链：谁调用 handler、谁调用 check handler
grep -n "request_handler_.Run\|check_handler_.Run" shell/browser/electron_permission_manager.cc

# 确认"permission 不是事件"（应为空）
grep -rn "permission-request\|emit.*permission" shell/ lib/ --include=*.cc --include=*.h --include=*.ts

# 谁在用默认 context（默认 session 的真实创建时机）
grep -rn "GetDefaultBrowserContext" shell/ --include=*.cc --include=*.h

# 文档自检（本项目的两个校验脚本）
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 03
python3 plan/verify_structure.py --doc 03
```

---

## 6. 与其他流程的衔接

| 衔接点 | 上游/下游 | 说明 |
| --- | --- | --- |
| `H-BROWSER-CONTEXT`（本文 → FLOW-05，**一对一，需双向闭合**） | 本文产出 `ElectronBrowserContext` 的 partition→实例映射、缓存键、`in_memory`/`path_` 语义、`IsValidContext` 校验；FLOW-05 消费它解释「`WebContents` 构造时 `session->browser_context()` 指向谁、`new BrowserWindow({partition})` 为何得到不同进程」 | 关键接口有三处：[ctx:1273](../../../electron/shell/browser/electron_browser_context.cc#L1273) 创建、[ctx:367](../../../electron/shell/browser/electron_browser_context.cc#L367) 校验、[ctx:154](../../../electron/shell/browser/electron_browser_context.h#L154) `protocol_registry()`。FLOW-05 里 [electron_api_web_contents.cc:1797](../../../electron/shell/browser/api/electron_api_web_contents.cc#L1797) 的三支（`options.session` / `options.partition` / 默认）直接调用本文的 `Session::FromPartition` |
| `H-MAIN-PARTS`（FLOW-01 → 本文，**广播的接收方**） | FLOW-01 说明 `ElectronBrowserMainParts` 的 7 个 hook 顺序；本文只消费两个事实：① `PreMainMessageLoopRun` 里调 `DidFinishLaunching`（[main_parts:637](../../../electron/shell/browser/electron_browser_main_parts.cc#L637)）；② `WillRunMainMessageLoop` 里设 `exit_code_` 与 `quit_main_message_loop_`（[main_parts:653](../../../electron/shell/browser/electron_browser_main_parts.cc#L653)）。**本文不重复论证 hook 顺序** | 后一个事实是 `ExitWithCode` 早退分支存在的唯一原因（第 3.3 节） |
| `H-APP-READY`（FLOW-01 → 本文，**广播的接收方**） | FLOW-01 交付 `ready` 的发射链（`DidFinishLaunching` → `App::OnFinishLaunching` → `Emit("ready")`）；本文消费它并**向下延伸**：`is_ready()` 的 9 个闸门、`whenReady` 的 ready 后分支、`StoragePath`/`fromPartition` 的 ready 前置检查 | 本文不重复 `ready` 的发射顺序，只在第 3.2 节补「发射之后」的语义 |
| `H-SESSION`（本文 → FLOW-06/05，**广播**） | 本文产出 `api::Session` 的对象生命周期（`FromOrCreate` 的两级缓存、`SelfKeepAlive`、`_init` 反向调用、7 个 lazy 子对象）；FLOW-06 消费它解释 `ServiceWorkerContext` 为何挂在 session 上 | 本文的 [ses:1427](../../../electron/shell/browser/api/electron_api_session.cc#L1427) 已被 FLOW-06 引用（其 §6 衔接表），属该文档已消费的既有锚点 |
| `H-BINDING-TABLE`（FLOW-02 → 本文，**广播的接收方**） | FLOW-02 说明 `_linkedBinding('electron_browser_app')` 如何取回 `{app}`；本文从 [electron_api_app.cc:2288](../../../electron/shell/browser/api/electron_api_app.cc#L2288) 的 `Initialize` 往下讲，并指出 `dict.Set("app", app)`（[2301](../../../electron/shell/browser/api/electron_api_app.cc#L2301)）是**唯一**导出成员 | `lib/browser/api/app.ts` 只有 1 行 `const { app } = process._linkedBinding('electron_browser_app')`，本文不重复绑定机制 |
| FLOW-02 `ShouldUseSpareRenderProcessHost` | 本文 [ses:1836](../../../electron/shell/browser/api/electron_api_session.cc#L1836) 的 `WarmupSpare` 注释直接引用了它 | 但该函数在 FLOW-02 的 scope 之外，本文只注明「预热备胎渲染进程」这一效果 |
| FLOW-04 窗口 | 本文的 `WindowList::CloseAllWindows` / `DestroyAllWindows`（[browser.cc:134](../../../electron/shell/browser/browser.cc#L134)、[browser.cc:164](../../../electron/shell/browser/browser.cc#L164)）是窗口生命周期的一面；`NativeWindow` 本体见 FLOW-04 | 本文只讲「退出时窗口怎么被处理」，不讲窗口怎么建 |
| FLOW-05 webContents | `WebContents` 的 `session_` 成员由本文的 `Session::FromPartition` 填充；`GetBrowserContext()` 从 `content::WebContents` 反查（[electron_api_web_contents.cc:6874](../../../electron/shell/browser/api/electron_api_web_contents.cc#L6874)） | 反过来，本文的 `ElectronBrowserContext` 需要 FLOW-05 解释 `StoragePartition` 的创建时机 |
| FLOW-06 IPC | service worker 的 IPC 通道以 `api::Session` 为宿主；`session` 的 `Extensions`/`ServiceWorkerContext` 属性域是 FLOW-06 的入口 | 双向：本文给 session 对象，FLOW-06 给消息语义 |
| FLOW-08 构建 | `lib/browser/init.ts`（`process.exit` 改写）、`lib/browser/api/*.ts` 都被打进 `browser_init` bundle；改这些必须重建二进制 | 见 [08-build-patches.md](./08-build-patches.md) 的 bundle → js2c 一节 |

**本文发出的 handoff（2 条 out，1 条一对一 + 1 条广播）**：

| anchor | 方向 | peer | 本文交付什么 |
| --- | --- | --- | --- |
| `H-BROWSER-CONTEXT` | out（**一对一**） | FLOW-05 | partition → `ElectronBrowserContext` 的三支映射、`PartitionKey` 三元组、`ContextMap` 进程级缓存、`in_memory`/`path_`/`storagePath` 的等价链、`IsValidContext` 的用途。**FLOW-05 需在 front-matter 声明 `H-BROWSER-CONTEXT → FLOW-03/in` 才能闭合** |
| `H-SESSION` | out（广播，不要求回执） | FLOW-06（代表消费方登记） | `api::Session` 的创建/复用/销毁全流程、7 个 lazy 子对象、`protocol` 为何在构造函数里建 |

**本文接收的 handoff（2 条 in，均为广播消费方，不要求本文回执）**：

| anchor | 来源 | 本文消费了什么 |
| --- | --- | --- |
| `H-MAIN-PARTS` | FLOW-01 | `PreMainMessageLoopRun` / `WillRunMainMessageLoop` 的调用时机 |
| `H-APP-READY` | FLOW-01 | `DidFinishLaunching` → `Emit("ready")` 的完整发射链 |

**与既有文档的两处口径差异（已在本文修正，供总控核对）**：

1. **`00-overview.md` §3.4 第 6 点**说「`ready` 事件由 C++ 侧 `App::OnFinishLaunching` 在
   `Browser::DidFinishLaunching` 之后发射」—— 这与代码一致，但**漏了 `is_ready_ = true` 发生在
   `Emit` 之前**（[browser.cc:266](../../../electron/shell/browser/browser.cc#L266) vs
   [electron_api_app.cc:646](../../../electron/shell/browser/api/electron_api_app.cc#L646)）。
   这个顺序有意义：`ready` 监听器里同步调 `app.isReady()` 会得到 `true`。
2. **`00-overview.md` 的「exit_anchor」与本文不同**：00 的 exit 是 `electron_bundle @ BUILD.gn:262`；
   本文按任务书要求用 `ElectronBrowserContext::From @ electron_browser_context.cc:1273`。
   两者不冲突（00 是路由文档，不参与本文的 handoff 闭合），但总控如需统一，以本文为准。

**本文与 `02-native-js-bridge.md` 的一处交叉**：FLOW-02 §4.4 的「按进程类型汇总一个进程到底跑几个
bundle」里，主进程那一行写「contextIsolation 下另跑 `isolated_bundle`」。本文确认
**主进程不会跑 `isolated_bundle`**（该 bundle 只在渲染进程的 isolated world 里跑，
[renderer_client_base.cc:762](../../../electron/shell/renderer/renderer_client_base.cc#L762)）。
FLOW-02 那一行的表述容易被读成主进程也跑，属表述歧义，非事实错误。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `App` | [electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62) | `gin::Wrappable<App>` + `EventEmitterMixin`，JS 门面类 |
| `App::App` | [electron_api_app.cc:574](../../../electron/shell/browser/api/electron_api_app.cc#L574) | 构造函数：注册 delegate + `Browser` observer |
| `AddObserver` | [electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577) | `App` 成为 `Browser` 的 observer 的唯一位置 |
| `App::Get` | [electron_api_app.cc:1990](../../../electron/shell/browser/api/electron_api_app.cc#L1990) | `NoDestructor<cppgc::Persistent<App>>` 单例 |
| `NotificationCallbackWrapper` | [electron_api_app.cc:447](../../../electron/shell/browser/api/electron_api_app.cc#L447) | 单实例通知：未 ready 时推迟一个 task（L466 分支） |
| `OnBeforeQuit` | [electron_api_app.cc:594](../../../electron/shell/browser/api/electron_api_app.cc#L594) | `emit('before-quit')`，返回值即 `preventDefault` |
| `OnWillQuit` | [electron_api_app.cc:600](../../../electron/shell/browser/api/electron_api_app.cc#L600) | `emit('will-quit')`，仍可拒绝 |
| `OnWindowAllClosed` | [electron_api_app.cc:606](../../../electron/shell/browser/api/electron_api_app.cc#L606) | `emit('window-all-closed')` |
| `OnQuit` | [electron_api_app.cc:610](../../../electron/shell/browser/api/electron_api_app.cc#L610) | `emit('quit', exitCode)` + 清理 `ProcessSingleton` |
| `OnWillFinishLaunching` | [electron_api_app.cc:635](../../../electron/shell/browser/api/electron_api_app.cc#L635) | 装默认菜单 + `emit('will-finish-launching')` |
| `OnFinishLaunching` | [electron_api_app.cc:640](../../../electron/shell/browser/api/electron_api_app.cc#L640) | `emit('ready')` —— 本文 entry anchor |
| `OnPreMainMessageLoopRun` | [electron_api_app.cc:649](../../../electron/shell/browser/api/electron_api_app.cc#L649) | 开 `BrowserChildProcessObserver`、启动单实例 socket 监听 |
| `GetObjectTemplateBuilder` | [electron_api_app.cc:2086](../../../electron/shell/browser/api/electron_api_app.cc#L2086) | 82 个 `SetMethod` + 10 个 `SetProperty` 的起点 |
| `quit` | [electron_api_app.cc:2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089) | `app.quit` → `Browser::Quit` |
| `exit` | [electron_api_app.cc:2090](../../../electron/shell/browser/api/electron_api_app.cc#L2090) | `app.exit` → `Browser::Exit` |
| `isReady` | [electron_api_app.cc:2099](../../../electron/shell/browser/api/electron_api_app.cc#L2099) | `app.isReady` → `Browser::is_ready` |
| `whenReady` | [electron_api_app.cc:2100](../../../electron/shell/browser/api/electron_api_app.cc#L2100) | `app.whenReady` → `Browser::WhenReady` |
| `Initialize` | [electron_api_app.cc:2288](../../../electron/shell/browser/api/electron_api_app.cc#L2288) | 绑定入口：`dict.Set("app", app)`（L2301）是唯一导出成员 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [electron_api_app.cc:2314](../../../electron/shell/browser/api/electron_api_app.cc#L2314) | `electron_browser_app` 绑定注册 |
| `Browser` | [browser.h:96](../../../electron/shell/browser/browser.h#L96) | 真正的生命周期状态机宿主 |
| `RunQuitClosure` | [browser.cc:58](../../../electron/shell/browser/browser.cc#L58) | 把 quit 推迟一个 task，避免 `ready` 里立刻退导致崩溃 |
| `Quit` | [browser.cc:123](../../../electron/shell/browser/browser.cc#L123) | `app.quit` 的落点：`before-quit` → 关窗 / 直接 shutdown |
| `HandleBeforeQuit` | [browser.cc:127](../../../electron/shell/browser/browser.cc#L127) | `before-quit` 的 `preventDefault` 返回值决定 `is_quitting_` |
| `CloseAllWindows` | [browser.cc:134](../../../electron/shell/browser/browser.cc#L134) | 走 `beforeunload` 的关窗（与 `DestroyAllWindows` 相对） |
| `Exit` | [browser.cc:137](../../../electron/shell/browser/browser.cc#L137) | `app.exit` 的落点，只取参数 |
| `ExitWithCode` | [browser.cc:143](../../../electron/shell/browser/browser.cc#L143) | 早退分支 + 正常分支的岔口 |
| `SetExitCode` | [browser.cc:144](../../../electron/shell/browser/browser.cc#L144) | 返回 false ⇔ 消息循环未就绪 ⇔ 走 `::exit` |
| `TearDownOncePerProcess` | [browser.cc:149](../../../electron/shell/browser/browser.cc#L149) | 早退前唯一做的清理：撤 Node 的进程级初始化 |
| `exit` | [browser.cc:150](../../../electron/shell/browser/browser.cc#L150) | 早退分支的 `::exit(code)`，不跑任何析构 |
| `is_exiting_` | [browser.cc:156](../../../electron/shell/browser/browser.cc#L156) | 「本次退出由 `app.exit` 发起」的标记 |
| `DestroyAllWindows` | [browser.cc:164](../../../electron/shell/browser/browser.cc#L164) | 不询问 `beforeunload` 的销毁 |
| `Shutdown` | [browser.cc:169](../../../electron/shell/browser/browser.cc#L169) | 发 `OnQuit`、刷 cookie/storage、跑 quit closure |
| `FlushCookieStore` | [browser.cc:183](../../../electron/shell/browser/browser.cc#L183) | 退出时每个 partition 的 cookie 刷盘 |
| `quit_main_message_loop_` | [browser.cc:204](../../../electron/shell/browser/browser.cc#L204) | 为空 ⇔ 早退分支；非空才 `RunQuitClosure` |
| `DidFinishLaunching` | [browser.cc:255](../../../electron/shell/browser/browser.cc#L255) | 建 userData 目录、置 `is_ready_`、resolve promise、通知 observer |
| `is_ready_` | [browser.cc:266](../../../electron/shell/browser/browser.cc#L266) | `ready` 状态的唯一置位点（单向闩锁） |
| `WhenReady` | [browser.cc:274](../../../electron/shell/browser/browser.cc#L274) | 惰性建 Promise；`is_ready()` 为真时立刻 resolve（L277-L278） |
| `SetMainMessageLoopQuitClosure` | [browser.cc:296](../../../electron/shell/browser/browser.cc#L296) | 交出 quit closure；已 shutdown 则继续推迟 |
| `NotifyAndShutdown` | [browser.cc:303](../../../electron/shell/browser/browser.cc#L303) | `will-quit` 的发点；被拒时回滚 `is_quitting_` |
| `OnWindowAllClosed` | [browser.cc:330](../../../electron/shell/browser/browser.cc#L330) | 三支：`is_exiting_` → `Shutdown`；`is_quitting_` → `NotifyAndShutdown`；否则发事件 |
| `is_ready` | [browser.h:339](../../../electron/shell/browser/browser.h#L339) | `app.isReady()` 的唯一判据 |
| `SetExitCode` | [electron_browser_main_parts.cc:243](../../../electron/shell/browser/electron_browser_main_parts.cc#L243) | `exit_code_` 为空则返回 false，是早退分支的开关 |
| `WillRunMainMessageLoop` | [electron_browser_main_parts.cc:651](../../../electron/shell/browser/electron_browser_main_parts.cc#L651) | `exit_code_` 与 `quit_main_message_loop_` 的唯一赋值点 |
| `DidFinishLaunching` | [electron_browser_main_parts.cc:637](../../../electron/shell/browser/electron_browser_main_parts.cc#L637) | 非 macOS 的 `ready` 触发点 |
| `PreMainMessageLoopRun` | [electron_browser_main_parts.cc:578](../../../electron/shell/browser/electron_browser_main_parts.cc#L578) | 生命周期最后一站，`WillFinishLaunching`/`DidFinishLaunching` 在这里被调 |
| `process.exit` | [lib/browser/init.ts:42](../../../electron/lib/browser/init.ts#L42) | `process.exit` → `app.exit` 的改写点 |
| `app` | [lib/browser/api/app.ts:1](../../../electron/lib/browser/api/app.ts#L1) | `const { app } = process._linkedBinding('electron_browser_app')`，4 行的全部内容 |
| `ElectronBrowserContext` | [electron_browser_context.h:63](../../../electron/shell/browser/electron_browser_context.h#L63) | profile / session 的宿主类 |
| `MakePartitionName` | [electron_browser_context.cc:257](../../../electron/shell/browser/electron_browser_context.cc#L257) | `ToLowerASCII` + `EscapePath`，决定分区磁盘目录名 |
| `PartitionKey` | [electron_browser_context.cc:333](../../../electron/shell/browser/electron_browser_context.cc#L333) | `{type, location, in_memory}` 三元组缓存键 |
| `ContextMap` | [electron_browser_context.cc:352](../../../electron/shell/browser/electron_browser_context.cc#L352) | 进程级 `NoDestructor<std::map<...>>` |
| `BrowserContexts` | [electron_browser_context.cc:362](../../../electron/shell/browser/electron_browser_context.cc#L362) | 遍历全部 context（shutdown 刷盘用它） |
| `IsValidContext` | [electron_browser_context.cc:367](../../../electron/shell/browser/electron_browser_context.cc#L367) | 指针是否属于本进程的 context 表 |
| `DestroyAllContexts` | [electron_browser_context.cc:374](../../../electron/shell/browser/electron_browser_context.cc#L374) | 默认 context 最后销毁（`std::erase_if` 后 `clear`） |
| `Partitions` | [electron_browser_context.cc:408](../../../electron/shell/browser/electron_browser_context.cc#L408) | 持久 partition 的磁盘子目录 `Partitions/<escaped>` |
| `GetPath` | [electron_browser_context.cc:545](../../../electron/shell/browser/electron_browser_context.cc#L545) | `path_` 的读取；内存 context 为空 |
| `IsOffTheRecord` | [electron_browser_context.cc:549](../../../electron/shell/browser/electron_browser_context.cc#L549) | 直接返回 `in_memory_` |
| `GetPermissionControllerDelegate` | [electron_browser_context.cc:589](../../../electron/shell/browser/electron_browser_context.cc#L589) | `ElectronPermissionManager` 的惰性创建点 |
| `InterceptedProtocolsChanged` | [electron_browser_context.cc:670](../../../electron/shell/browser/electron_browser_context.cc#L670) | 把拦截 scheme 列表推给 `InterceptState` |
| `From` | [electron_browser_context.cc:1273](../../../electron/shell/browser/electron_browser_context.cc#L1273) | partition → context 的唯一创建入口（本文 exit anchor） |
| `GetDefaultBrowserContext` | [electron_browser_context.cc:1286](../../../electron/shell/browser/electron_browser_context.cc#L1286) | `From("", false)` 的 alias，惰性创建 |
| `FromPath` | [electron_browser_context.cc:1291](../../../electron/shell/browser/electron_browser_context.cc#L1291) | 绝对路径建 context，`PartitionKey` 的 `Type::Path` |
| `Session` | [electron_api_session.h:60](../../../electron/shell/browser/api/electron_api_session.h#L60) | `session` 模块的 C++ 类 |
| `kPersistPrefix` | [electron_api_session.cc:497](../../../electron/shell/browser/api/electron_api_session.cc#L497) | 字面量 `"persist:"`，三支分支的唯一依据 |
| `UserDataLink` | [electron_api_session.cc:582](../../../electron/shell/browser/api/electron_api_session.cc#L582) | context → Session 的弱引用载体 |
| `kElectronApiSessionKey` | [electron_api_session.cc:590](../../../electron/shell/browser/api/electron_api_session.cc#L590) | `SupportsUserData` 的键，第二级缓存的锚 |
| `Session::Session` | [electron_api_session.cc:597](../../../electron/shell/browser/api/electron_api_session.cc#L597) | 建 `Protocol`、挂 DownloadManager、写 `UserDataLink` |
| `_init` | [electron_api_session.cc:1800](../../../electron/shell/browser/api/electron_api_session.cc#L1800) | C++ 反向调用 JS 的 `Session.prototype._init` |
| `IsPersistent` | [electron_api_session.cc:1092](../../../electron/shell/browser/api/electron_api_session.cc#L1092) | `!IsOffTheRecord()` ⇔ `!in_memory_` |
| `GetPath` | [electron_api_session.cc:1510](../../../electron/shell/browser/api/electron_api_session.cc#L1510) | `storagePath` 的实现，内存 session 返回 `null` |
| `FromBrowserContext` | [electron_api_session.cc:1770](../../../electron/shell/browser/api/electron_api_session.cc#L1770) | 第二级缓存查询（弱引用，可被 GC 失效） |
| `FromOrCreate` | [electron_api_session.cc:1789](../../../electron/shell/browser/api/electron_api_session.cc#L1789) | 建 Session + `_init` + `session-created` |
| `EmitWithoutEvent` | [electron_api_session.cc:1810](../../../electron/shell/browser/api/electron_api_session.cc#L1810) | `session-created` 不带 `Event` 对象 |
| `FromPartition` | [electron_api_session.cc:1816](../../../electron/shell/browser/api/electron_api_session.cc#L1816) | `partition` 三支的**唯一**分岔点 |
| `kPersistPrefix` 分支 | [electron_api_session.cc:1823](../../../electron/shell/browser/api/electron_api_session.cc#L1823) | `persist:` 前缀判断，`substr(8)` 剥前缀（L1824） |
| `WarmupSpare` | [electron_api_session.cc:1837](../../../electron/shell/browser/api/electron_api_session.cc#L1837) | 仅默认 context 首次创建时预热备胎渲染进程 |
| `FromPartition` | [electron_api_session.cc:1987](../../../electron/shell/browser/api/electron_api_session.cc#L1987) | JS 入口 + `is_ready()` 闸门（L1988） |
| `FillObjectTemplate` | [electron_api_session.cc:1868](../../../electron/shell/browser/api/electron_api_session.cc#L1868) | 50 个 `SetMethod` + 9 个 `SetProperty` 的起点 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE` | [electron_api_session.cc:2021](../../../electron/shell/browser/api/electron_api_session.cc#L2021) | `electron_browser_session` 绑定注册 |
| `fromPartition` | [lib/browser/api/session.ts:6](../../../electron/lib/browser/api/session.ts#L6) | JS 侧解构 `_linkedBinding` 的四个成员 |
| `defaultSession` | [lib/browser/api/session.ts:99](../../../electron/lib/browser/api/session.ts#L99) | `get defaultSession() { return fromPartition(''); }` |
| `ElectronPermissionManager` | [electron_permission_manager.h:35](../../../electron/shell/browser/electron_permission_manager.h#L35) | `content::PermissionControllerDelegate` 的 Electron 实现 |
| `RequestHandler` | [electron_permission_manager.h:51](../../../electron/shell/browser/electron_permission_manager.h#L51) | 请求链回调签名（`wc, perm, cb, details`） |
| `SetPermissionRequestHandler` | [electron_permission_manager.h:79](../../../electron/shell/browser/electron_permission_manager.h#L79) | 请求 handler 的 setter |
| `RequestPermissionWithDetails` | [electron_permission_manager.cc:183](../../../electron/shell/browser/electron_permission_manager.cc#L183) | 单权限入口；fenced frame 直接拒（L189） |
| `RequestPermissionsWithDetails` | [electron_permission_manager.cc:203](../../../electron/shell/browser/electron_permission_manager.cc#L203) | 多权限聚合；`request_handler_` 为空则全放行 |
| `request_handler_` | [electron_permission_manager.cc:213](../../../electron/shell/browser/electron_permission_manager.cc#L213) | 默认放行分支的判定（GRANTED 在 L233） |
| `request_handler_.Run` | [electron_permission_manager.cc:263](../../../electron/shell/browser/electron_permission_manager.cc#L263) | **权限请求链的最后一跳**，直接调 JS 回调，无事件 |
| `OnPermissionResponse` | [electron_permission_manager.cc:267](../../../electron/shell/browser/electron_permission_manager.cc#L267) | JS 侧 `callback(bool)` 回到 C++ 的落点 |
| `CheckPermissionWithDetails` | [electron_permission_manager.cc:347](../../../electron/shell/browser/electron_permission_manager.cc#L347) | 同步检查链，与请求链独立 |
| `check_handler_` | [electron_permission_manager.cc:356](../../../electron/shell/browser/electron_permission_manager.cc#L356) | 检查链默认 `true`（L357） |
| `SetPermissionRequestHandler` | [electron_api_session.cc:913](../../../electron/shell/browser/api/electron_api_session.cc#L913) | `ses.setPermissionRequestHandler` 的实现与包装 |
| `SetPermissionCheckHandler` | [electron_api_session.cc:957](../../../electron/shell/browser/api/electron_api_session.cc#L957) | `ses.setPermissionCheckHandler` 的实现 |
| `RequestPermissionWithDetails` | [web_contents_permission_helper.cc:248](../../../electron/shell/browser/web_contents_permission_helper.cc#L248) | webContents 侧的统一转调点（含 openExternal 特例） |
| `ProtocolRegistry` | [protocol_registry.h:26](../../../electron/shell/browser/protocol_registry.h#L26) | 每个 context 一个，持两张 `HandlersMap` |
| `intercept_handlers()` | [protocol_registry.h:42](../../../electron/shell/browser/protocol_registry.h#L42) | 拦截表的只读访问器（webRequest 代理要用） |
| `RegisterURLLoaderFactories` | [protocol_registry.cc:26](../../../electron/shell/browser/protocol_registry.cc#L26) | 注册表在建表期进 factory bundle（L46-L49） |
| `CreateRegisteredFactory` | [protocol_registry.cc:66](../../../electron/shell/browser/protocol_registry.cc#L66) | scheme → `ElectronURLLoaderFactory::Create`（L68） |
| `IsBuiltinScheme` | [protocol_registry.cc:77](../../../electron/shell/browser/protocol_registry.cc#L77) | C++ 侧 15 个内置 scheme（与 JS 侧 3 个不一致） |
| `RegisterProtocol` | [protocol_registry.cc:105](../../../electron/shell/browser/protocol_registry.cc#L105) | 写 `handlers_`，**不检查** `IsBuiltinScheme` |
| `InterceptProtocol` | [protocol_registry.cc:124](../../../electron/shell/browser/protocol_registry.cc#L124) | 写 `intercept_handlers_` 并刷新 `InterceptState`（L130） |
| `RegisterProtocol` | [electron_api_protocol.cc:235](../../../electron/shell/browser/api/electron_api_protocol.cc#L235) | `Protocol` 层对 registry 的转发 |
| `registerProtocol` | [electron_api_protocol.cc:344](../../../electron/shell/browser/api/electron_api_protocol.cc#L344) | 绑到 `ProtocolType::kFree`，`protocol.handle` 走这支 |
| `RegisterSchemesAsPrivileged` | [electron_api_protocol.cc:380](../../../electron/shell/browser/api/electron_api_protocol.cc#L380) | 必须在 ready 前调用（L382 闸门） |
| `ElectronURLLoaderFactory` | [electron_url_loader_factory.h:78](../../../electron/shell/browser/net/electron_url_loader_factory.h#L78) | `SelfDeletingURLLoaderFactory`，协议请求的最终工厂 |
| `ProtocolType` | [electron_url_loader_factory.h:48](../../../electron/shell/browser/net/electron_url_loader_factory.h#L48) | 6 种响应类型，`kFree` 是 `protocol.handle` 那支 |
| `Create` | [electron_url_loader_factory.cc:506](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L506) | `MakeSelfDeleting` 建工厂并返回 `PendingRemote` |
| `CreateLoaderAndStart` | [electron_url_loader_factory.cc:534](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L534) | 请求入口；CORS 闸门（L549）后调 JS handler |
| `handler_.Run` | [electron_url_loader_factory.cc:560](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L560) | Mojo 请求 → JS handler 的那一跳 |
| `StartLoading` | [electron_url_loader_factory.cc:581](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L581) | 拿到 JS `Response` 后按类型分派（L676 起） |
| `kFree` | [electron_url_loader_factory.cc:729](../../../electron/shell/browser/net/electron_url_loader_factory.cc#L729) | `protocol.handle` 唯一进入的分支 |
| `ElectronURLLoaderFactory::Create` | [proxying_url_loader_factory.cc:878](../../../electron/shell/browser/net/proxying_url_loader_factory.cc#L878) | 拦截路径：请求期查 `intercept_handlers_` 后替换 target factory |
| `Protocol.prototype.handle` | [lib/browser/api/protocol.ts:154](../../../electron/lib/browser/api/protocol.ts#L154) | JS 侧 `handle` 的实现，分 intercept / register 两支（L159） |
| `isBuiltInScheme` | [lib/browser/api/protocol.ts:22](../../../electron/lib/browser/api/protocol.ts#L22) | JS 侧只有 `http`/`https`/`file` 三个 |
| `relayUntouchedFetch` | [lib/browser/api/protocol.ts:136](../../../electron/lib/browser/api/protocol.ts#L136) | `net.fetch` 响应体零拷贝直传的判定 |
| `session.defaultSession` | [lib/browser/api/protocol.ts:278](../../../electron/lib/browser/api/protocol.ts#L278) | 全局 `protocol.*` 全部转发到默认 session |
| `isReady` | [lib/browser/api/net.ts:10](../../../electron/lib/browser/api/net.ts#L10) | `net.request` 的 ready 前置检查（`net` 模块属本文的网络域） |
| `isPersistent()` | [spec/api-session.spec.ts:2391](../../../electron/spec/api-session.spec.ts#L2391) | 三个分区持久性断言的唯一来源 |
| `session-created event` | [spec/api-session.spec.ts:2443](../../../electron/spec/api-session.spec.ts#L2443) | 断言 `fromPartition(x) === session-created` 的参数 |
| `emits a process exit event` | [spec/api-app.spec.ts:366](../../../electron/spec/api-app.spec.ts#L366) | `app.exit(123)` + `process.on('exit')` 的端到端断言 |
| `closes all windows` | [spec/api-app.spec.ts:385](../../../electron/spec/api-app.spec.ts#L385) | `app.exit` 销毁窗口后退出码仍为 123 |
| `Event: 'ready'` | [docs/api/app.md:31](../../../electron/docs/api/app.md#L31) | 官方文档对 `ready` 的契约（readiness 语义） |
| `app.quit()` | [docs/api/app.md:759](../../../electron/docs/api/app.md#L759) | 文档明确「`before-quit` 先发，`beforeunload` 可取消」 |
| `app.exit` | [docs/api/app.md:769](../../../electron/docs/api/app.md#L769) | 文档明确「不发 `before-quit` / `will-quit`」，与 `is_exiting_` 实现一致 |
| `app.whenReady()` | [docs/api/app.md:859](../../../electron/docs/api/app.md#L859) | 官方契约：ready 后调用也应 resolve |
| `session.fromPartition` | [docs/api/session.md:26](../../../electron/docs/api/session.md#L26) | `persist:` 语义与「options 不可改」的官方表述（L44-L51） |
| `setPermissionRequestHandler` | [docs/api/session.md:1316](../../../electron/docs/api/session.md#L1316) | 权限请求回调的签名契约 |
| `ses.isPersistent()` | [docs/api/session.md:1898](../../../electron/docs/api/session.md#L1898) | `isPersistent` 的官方定义 |
