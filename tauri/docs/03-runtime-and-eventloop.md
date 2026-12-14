---
doc_id: 03-runtime-wry
title: Runtime 抽象与 tauri-runtime-wry 事件循环
owner: runtime-wry
status: done
confidence: high
generated_at: 2026-12-14
---

# Runtime 抽象与 tauri-runtime-wry 事件循环

## 1. 一句话定位

`tauri-runtime` 定义"窗口/Webview 应该能做什么"的五个 trait（`Runtime` / `RuntimeHandle` / `WindowDispatch` / `WebviewDispatch` / `EventLoopProxy`），`tauri-runtime-wry` 是它唯一的生产实现——一个把 tao 的 `EventLoop` + wry 的 WebView 关进主线程、并用唯一一种 `Message<T>` 消息把所有跨线程请求投递进去的 runtime。

> 版本事实：`crates/tauri-runtime-wry/Cargo.toml` 里该 crate 的 version 是 `2.14.0`，工作区其余部分是 Tauri 2.13.1；依赖 `tao = "0.38"`、`wry = "0.58.2"`。下文所有结论只来自本仓库源码，未编译、未运行。

## 2. 主时序图

两条最典型的路径：`set_title`（发后不管，1 次投递）与 `title()`（getter，1 次投递 + 阻塞等回包）。

```mermaid
sequenceDiagram
    autonumber
    participant W as "worker 线程<br/>tauri::Window"
    participant D as "WryWindowDispatcher"
    participant C as "Context"
    participant P as "tao EventLoopProxy"
    participant L as "主线程 EventLoop"
    participant H as "handle_event_loop / handle_user_message"
    participant T as "tao::Window (真实窗口)"

    Note over W,T: 路径 A：set_title，1 次跨线程投递，不阻塞
    W->>D: set_title(String)
    D->>C: send_user_message(Message::Window(id, SetTitle))
    C->>C: current_thread() != main_thread_id ?
    C->>P: proxy.send_event(message)
    P-->>L: 唤醒事件循环（平台级 wakeup）
    L->>H: Event::UserEvent(message)
    H->>H: 匹配 SetTitle 分支
    H->>T: window.set_title(&title)
    Note over W: 早已返回 Ok(())，结果未知

    Note over W,T: 路径 B：title()，1 次投递 + 阻塞等回包
    W->>D: title()
    D->>C: send_user_message(Message::Window(id, Title(tx)))
    C->>P: proxy.send_event(message)
    C->>C: rx.recv() —— 阻塞在这里
    P-->>L: 唤醒事件循环
    L->>H: Event::UserEvent(message)
    H->>T: window.title()
    H-->>C: tx.send(String) 唤醒 rx.recv()
    C-->>W: Ok(String)
```

事件冒泡方向（tao/wry → `RunEvent` → tauri crate）：

```mermaid
flowchart LR
    A["tao: Event::WindowEvent"] --> B["WindowEventWrapper::parse"]
    B --> C["RunEvent::WindowEvent { label, event }"]
    A2["tao: Event::NewEvents / MainEventsCleared / LoopDestroyed"] --> C2["RunEvent::Ready / Resumed / MainEventsCleared / Exit"]
    D["wry drag-drop 回调"] --> E{"WebviewKind?"}
    E -->|WindowContent| F["Message::SynthesizedWindowEvent"]
    E -->|WindowChild| G["Message::WebviewEvent"]
    F --> C
    G --> C3["RunEvent::WebviewEvent"]
    C --> H["tauri: on_event_loop_event"]
    C3 --> H
    H --> I["tauri::RunEvent"]
    B --> J["WindowEventListeners 逐个回调"]
```

## 3. 关键数据结构表

| 结构 | 位置 | 作用 / 关键约束 |
| --- | --- | --- |
| `trait Runtime<T>` | [lib.rs:464](../../../tauri/crates/tauri-runtime/src/lib.rs#L464) | 无 `Send`/`Sync` 约束（`Debug + Sized + 'static`），因此只应在主线程持有；四个关联类型把 dispatch/handle/proxy 钉到同一个实现上 [lib.rs:466-472](../../../tauri/crates/tauri-runtime/src/lib.rs#L466-L472) |
| `trait RuntimeHandle<T>` | [lib.rs:310](../../../tauri/crates/tauri-runtime/src/lib.rs#L310) | `Clone + Send + Sync`，带 `create_window`/`create_webview`/`run_on_main_thread`/monitor 查询 |
| `trait WindowDispatch<T>` | [lib.rs:721](../../../tauri/crates/tauri-runtime/src/lib.rs#L721) | 每窗口一个，`Clone + Send + Sync`；getter 返回 `Result`，setter 也返回 `Result` |
| `trait WebviewDispatch<T>` | [lib.rs:591](../../../tauri/crates/tauri-runtime/src/lib.rs#L591) | 每 webview 一个，多出 `with_webview`/`eval_script`/cookie 一族 |
| `trait EventLoopProxy<T>` | [lib.rs:445](../../../tauri/crates/tauri-runtime/src/lib.rs#L445) | 只有 `send_event(T)`；不知道窗口存在 |
| `enum RunEvent<T>` | [lib.rs:216](../../../tauri/crates/tauri-runtime/src/lib.rs#L216) | `#[non_exhaustive]`，事件循环回调收到的唯一载荷 |
| `enum Message<T>` | [lib.rs:1467](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1467) | 通往主线程的唯一通道，7 个变体 |
| `enum WindowMessage` | [lib.rs:1332](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1332) | 79 个变体（含 `cfg` 限定的）的"窗口操作指令表"，由 `Message::Window` 承载 |
| `struct Context<T>` | [lib.rs:215](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L215) | 全 runtime 的中枢；含 `main_thread_id`、`proxy`、`DispatcherMainThreadContext`；外层有 `unsafe impl Send/Sync` |
| `struct DispatcherMainThreadContext<T>` | [lib.rs:477](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L477) | 只能在主线程用的那部分：`window_target: Weak<...>` + `windows: Arc<WindowsStore>` |
| `struct Wry<T>` | [lib.rs:2690](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2690) | 拥有 `EventLoop`；`run*` 都消费它 |
| `struct WindowsStore` | [lib.rs:465](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L465) | `RefCell<BTreeMap<WindowId, WindowWrapper>>`，**非**线程安全，靠"只在主线程访问"成立 |
| `enum WebviewKind` | [lib.rs:4370](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4370) | `WindowContent`（webview 就是窗口内容）vs `WindowChild`（多 webview），直接决定事件走哪个 `Message` 变体 |
| `enum SynthesizedWindowEvent` | [lib.rs:1436](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1436) | `Focused(bool)` / `DragDrop(..)`：不是 tao 给的事件，是本 runtime 自己造出来的 |

## 4. 逐步走查

### 步骤 0：trait 分工——为什么要 handle 与 dispatch 两层

`Runtime` 本身**不** `Send`：它拥有 `EventLoop`，而 tao/wry 的窗口对象都绑死在创建它们的线程上。所以 API 被切成三档：

1. **`Runtime`（不可跨线程）**：`create_window` 直接在当前线程干活，不走消息 [lib.rs:3140](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3140)；`primary_monitor`/`set_theme`/`set_device_event_filter` 直接打 `self.event_loop`。
2. **`RuntimeHandle`（可跨线程）**：`handle()` 只克隆一个 `Context` [lib.rs:3134](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3134)。它的 `create_window` 走阻塞投递 [lib.rs:2836](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2836) 到 `Context::create_window` [lib.rs:299](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L299)，后者用 `run_on_main_thread_with_event_loop_blocking` 建完窗口后把结果经 mpsc channel 送回来 [lib.rs:318](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L318)。
3. **`WindowDispatch` / `WebviewDispatch`（可跨线程、按对象分）**：只持有 `window_id`（webview 还持 `Arc<Mutex<WindowId>>`，因为 `reparent` 会改它）+ `Context` 克隆。窗口对象可以比 `&Runtime` 活得久，也可能有很多个，所以必须有这一层"按 id 寻址"的轻量句柄。

`RuntimeHandle` 与 `WindowDispatch` 的边界不是"能力"而是"是否已绑定到某个窗口"：两者都有 `run_on_main_thread`，实现完全相同（`send_user_message(Message::Task(..))`）[lib.rs:2853](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2853) 与 [lib.rs:2024](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2024)。

上层确实按这三档分支，证明分层不是为了好看：[mod.rs:409-413](../../../tauri/crates/tauri/src/window/mod.rs#L409-L413) 里 `RuntimeOrDispatch::{Runtime, RuntimeHandle, Dispatch}` 三种情况各调一次 `create_window`（枚举定义在 [lib.rs:1077](../../../tauri/crates/tauri/src/lib.rs#L1077)）。

`EventLoopProxy` 是最薄的一层：`send_event(T)` 直接包成 `Message::UserEvent` [lib.rs:2663](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2663)。tauri crate 用它投菜单/托盘事件 [app.rs:2751](../../../tauri/crates/tauri/src/app.rs#L2751)，因为它不需要窗口坐标。

### 步骤 1：`RunEvent<T>` 的完整变体与触发条件

定义从 [lib.rs:216](../../../tauri/crates/tauri-runtime/src/lib.rs#L216) 到 [lib.rs:287](../../../tauri/crates/tauri-runtime/src/lib.rs#L287)。共 12 个变体，其中 4 个被 `cfg` 限定平台：

| 变体 | 平台 | 谁把它造出来 |
| --- | --- | --- |
| `Exit` | 全 | `Event::LoopDestroyed` [lib.rs:3863](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3863) |
| `ExitRequested { code, tx }` | 全 | 两处：最后一个窗口 `Destroyed` 且 store 变空（`code: None`）[lib.rs:3963](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3963)；`Message::RequestExit(code)` [lib.rs:4009](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4009) |
| `WindowEvent { label, event }` | 全 | tao 窗口事件 [lib.rs:3918](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3918)、合成事件 [lib.rs:3894](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3894)、`CloseRequested` [lib.rs:4063](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4063) |
| `WebviewEvent { label, event }` | 全 | 仅来自 `Message::WebviewEvent` [lib.rs:3872](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3872)（目前唯一来源是子 webview 的拖放） |
| `Ready` | 全 | `Event::NewEvents(StartCause::Init)` [lib.rs:3851](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3851) |
| `Resumed` | 全 | `Event::NewEvents(StartCause::Poll)` [lib.rs:3855](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3855)——见"坑 1" |
| `MainEventsCleared` | 全 | `Event::MainEventsCleared` [lib.rs:3859](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3859) |
| `UserEvent(T)` | 全 | `Message::UserEvent(t)`，即 `EventLoopProxy::send_event` 的产物 [lib.rs:4029](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4029) |
| `Opened { urls }` | macOS/iOS/Android | `Event::Opened` [lib.rs:4035](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4035) |
| `Reopen { has_visible_windows }` | macOS | `Event::Reopen` [lib.rs:4039](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4039) |
| `SceneRequested { scene, options }` | iOS | `Event::SceneRequested` [lib.rs:4046](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4046) |
| `ActivityRequested { activity_id, activity_name }` | Android | `Event::ActivityRequested` [lib.rs:4050](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4050) |

`WindowEvent` 自身的变体（`Resized`/`Moved`/`CloseRequested`/`Destroyed`/`Focused`/`ScaleFactorChanged`/`DragDrop`/`ThemeChanged`，移动端另有 `Suspended`/`Resumed`）定义在 [window.rs:30](../../../tauri/crates/tauri-runtime/src/window.rs#L30)；`WebviewEvent` 只有一个 `DragDrop` 变体 [window.rs:91](../../../tauri/crates/tauri-runtime/src/window.rs#L91)，`DragDropEvent` 的 Enter/Over/Drop/Leave 在 [window.rs:99](../../../tauri/crates/tauri-runtime/src/window.rs#L99)。

注意 tauri crate 的 `RunEvent`（[app.rs:220](../../../tauri/crates/tauri/src/app.rs#L220)）**不是**同一个类型：它是 runtime `RunEvent` 经 `on_event_loop_event` [app.rs:2945](../../../tauri/crates/tauri/src/app.rs#L2945) 转换后的产物，`ExitRequested.tx` 被换成 `ExitRequestApi` [app.rs:2960](../../../tauri/crates/tauri/src/app.rs#L2960)，`UserEvent(MenuEvent)` 被吞掉变成 `RunEvent::MenuEvent`。

### 步骤 2：`Message<T>`——唯一的主线程通道

```text
Message::Task(fn)                       // 纯闭包
Message::TaskWithEventLoop(fn(target, windows))
Message::RequestExit(code)
Message::Window(WindowId, WindowMessage)
Message::WebviewEvent(WindowId, WebviewId, WebviewEvent)
Message::SynthesizedWindowEvent(WindowId, SynthesizedWindowEvent)
Message::UserEvent(T)
```

见 [lib.rs:1467-1475](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1467-L1475)。前两个变体的闭包类型是 `TaskWithEventLoop<T>` [lib.rs:1451](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1451)，这就是"任意闭包塞进主线程执行"的载体。

`send_user_message` 是**唯一**入口，且它是双分支的 [lib.rs:243-260](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L243-L260)：

- **不在主线程** → `proxy.send_event(message)`，真正的跨线程投递。
- **就在主线程** → 直接 `upgrade()` 出 `window_target` 并**同步调用** `handle_user_message` [lib.rs:252](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L252)。这里用 `Weak::upgrade` 而不是长期持有强引用，注释给出了原因：别的线程持有的强引用可能变成最后一个，从而在那个线程上 drop 掉 event loop target [lib.rs:245-246](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L245-L246)。

所以严格说 `Message` 不是"投递队列"，而是"需要在主线程做的事"的表示；主线程上它退化成直接调用。

### 步骤 3：三条 run 路径的差异

| | `run` | `run_return` | `run_iteration` |
| --- | --- | --- | --- |
| 位置 | [lib.rs:3333](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3333) | [lib.rs:3339](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3339) | [lib.rs:3278](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3278) |
| 消费 `self` | 是 | 是 | 否（`&mut self`） |
| 底层 | `event_loop.run(handler)` | `event_loop.run_return(handler)` | 自己写的闭包 + `run_return` [lib.rs:3292](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3292) |
| handler 来源 | `make_event_handler` [lib.rs:3353](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3353) | 同左，复用 | **重新实现了一遍**插件循环 + `handle_event_loop` |
| 退出控制 | 交给 tao | 交给 tao，返回 `i32` | 强制：遇到第一个 `MainEventsCleared` 就把 `ControlFlow` 设为 `Exit` [lib.rs:3294-3296](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3294-L3296) |
| 退出码 | 无 | 返回 | **丢弃**返回值 |

`make_event_handler` 做两件事：先跑 `plugins`（任一插件返回 `true` 就整轮 `return`，不调 `handle_event_loop`）[lib.rs:3366-3385](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3366-L3385)，再调 `handle_event_loop` [lib.rs:3386](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3386)。

`run_iteration` 在 tauri crate 层已被标记 deprecated，理由是"在循环里调用会 busy-loop"[app.rs:1653-1656](../../../tauri/crates/tauri/src/app.rs#L1653-L1656)。

### 步骤 4：主线程等待 / 唤醒模型

- `Context` 里存的是 **`main_thread_id`**（`ThreadId`）+ **`proxy`**（`TaoEventLoopProxy<Message<T>>`）+ **`main_thread.window_target: Weak<EventLoopWindowTarget>`** 三个东西 [lib.rs:215-226](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L215-L226)、[lib.rs:477-484](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L477-L484)。`main_thread_id` 在 `Wry::init` 里取 `current_thread().id()` [lib.rs:3062](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3062)。
- `proxy` 与 `receiver` 的"配对"不是一对 channel：`proxy` 是 tao 的 `EventLoopProxy`，投出去的消息最终以 `Event::UserEvent(..)` 形式回到同一个 `EventLoop` 的回调里 [lib.rs:4008](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4008)。唤醒机制在 tao 内部（未在本仓库，具体实现**未确认**），本仓库只依赖"`send_event` 返回 `Err` 表示事件循环已关闭"这一契约。
- 空闲时 `handle_event_loop` 一开始就把 `ControlFlow` 归位为 `Wait`（除非已经是 `Exit`）[lib.rs:3846-3848](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3846-L3848)。所以整个应用默认是"睡着等事件"，没有轮询。
- **为什么不能从非主线程直接碰窗口**：窗口对象在 `WindowsStore` 里，而 `WindowsStore` 是 `RefCell<BTreeMap<..>>` [lib.rs:465](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L465)——`RefCell` 连 `Sync` 都不是。`Context` 上那两个 `unsafe impl Send/Sync` 之所以敢写，依据是"所有对 `main_thread` 的访问都发生在主线程专属路径上"（`send_user_message` 的内联分支、`run*` 入口、wry 的主线程回调）；注释把它简化成了"被 `send_user_message` 收口"。`WindowWrapper` 里还直接塞了 `gtk::Fixed`（Linux）/ `Arc<Mutex<FocusState>>`（Windows），同样是主线程物件 [lib.rs:2618-2639](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2618-L2639)。

### 步骤 5：`run_on_main_thread` 的语义与死锁风险

`run_on_main_thread` 的语义是"**把这个闭包放到主线程跑完**"，不是"现在跑"：

- 非主线程调用 → 入 `Message::Task` → `proxy.send_event` → 立即返回 `Ok(())`。闭包何时执行不确定，执行结果无法回传（闭包是 `FnOnce() -> ()`）。
- 主线程调用 → `handle_user_message` **同步**执行 `Message::Task(task) => task()` [lib.rs:3415](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3415)。即"在当前位置立刻跑"，语义等价于直接调用。

**在主线程里调它会怎样**：不会死锁，会立刻执行。这条快路径正是刻意设计的（见步骤 2）。真正会挂住的是"需要回包"的那一类——`window_getter!` 宏 [lib.rs:207](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L207) / `getter!` 宏 [lib.rs:197](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L197) 与 `run_on_main_thread_with_event_loop_blocking` [lib.rs:269](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L269)：它们 `send_user_message` 之后 `rx.recv()` 阻塞。从主线程调用时因为 send 是内联执行的，`tx.send` 已经先发生，`rx.recv()` 立刻返回——**仍然不死锁**。

死锁只在一种组合下出现：**主线程被阻塞在等调用线程，而调用线程正阻塞在等主线程**。tauri crate 把这句写进了文档注释："When calling from another thread, the main thread must be able to process the task. Do not call this while the main thread is waiting for the calling thread." [app.rs:594-597](../../../tauri/crates/tauri/src/app.rs#L594-L597)。

还有一条约束比死锁更硬：`Message::RequestExit` 与 `WindowMessage::Close` / `Destroy` 必须先经过**事件回调**（要发 `ExitRequested` / `CloseRequested` 并等用户 `try_recv`），而 `handle_user_message` 这条内联路径拿不到 callback，所以它在三个对应分支上直接 `panic!` [lib.rs:3417](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3417)、[lib.rs:3624-3629](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3624-L3629)。因此这三个操作**故意绕开** `send_user_message`，一律走 `proxy.send_event`（即便在主线程也不内联，保证一定回到事件回调）：[lib.rs:2297-2303](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2297-L2303)（close）、[lib.rs:2306-2313](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2306-L2313)（destroy）、[lib.rs:2826-2833](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2826-L2833)（request_exit），注释都写着 "cannot use `Context::send_user_message` because it accesses the event loop callback"。

### 步骤 6：事件如何冒泡成 `RunEvent`

`handle_event_loop` 是一个大 `match event` [lib.rs:3833](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3833)，按来源分四类：

1. **生命周期类**：`NewEvents(Init)` → `Ready`、`NewEvents(Poll)` → `Resumed`、`MainEventsCleared` → `MainEventsCleared`、`LoopDestroyed` → `Exit`（[lib.rs:3851-3865](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3851-L3865)）。
2. **`Message::WebviewEvent` / `Message::SynthesizedWindowEvent`**：先在 `windows` 里按 id 找到 window/webview，取出 `label` 和 listeners 的克隆，**`drop(windows_ref)`**，再 `callback(RunEvent::..)`，最后逐个跑 listeners（[lib.rs:3872-3892](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3872-L3892)、[lib.rs:3894-3916](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3894-L3916)）。"先 drop 再回调"是硬约束，否则回调里再碰 `WindowsStore` 直接 panic。
3. **`Event::WindowEvent`**：先用 `window_id_map`（tao 的 `WindowId` → tauri 的 `WindowId`）翻译 id [lib.rs:3921](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3921)，再 `WindowEventWrapper::parse` [lib.rs:601](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L601) 过滤/改写，返回 `Some` 才 `callback(RunEvent::WindowEvent)` 并跑 listeners [lib.rs:3925-3939](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3925-L3939)。然后还有**第二个** `match event` 处理副作用：Windows 的 `ThemeChanged` 下发给每个 webview、`CloseRequested`、`Destroyed`（移除窗口；store 空则发 `ExitRequested`）、`Resized`（给 webview 重设尺寸）[lib.rs:3944-4006](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3944-L4006)。
4. **`Message::*`**：`Event::UserEvent(message)` 里先拦 `RequestExit` / `WindowMessage::Close` / `WindowMessage::Destroy` / `UserEvent`，剩下的兜底交给 `handle_user_message` [lib.rs:4008-4032](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4008-L4032)。

`WindowEventWrapper::parse` 里有两个"改写"值得注意：`Resized` 在 macOS 上用 webview 的 frame 重算尺寸而不是信 tao 给的 size [lib.rs:601-612](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L601-L612)（`inner_size` 的 macOS 特化在 [lib.rs:5117](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L5117)）；Windows 上 `Focused` 有一整套基于 `FocusState` 的抑制逻辑，很多情况下直接返回 `None`（详见坑 3）。

进入 tauri crate 后，`on_event_loop_event` 做一次类型改名 + `UserEvent` 拆包 [app.rs:2945-2971](../../../tauri/crates/tauri/src/app.rs#L2945-L2971)；用户代码在 `Builder::run(callback)` 里收到的 `RunEvent` 就是这个 [app.rs:1513](../../../tauri/crates/tauri/src/app.rs#L1513)。此外 `WindowDispatch::on_window_event` 注册的 listener 走的是另一条路——不经过 `RunEvent`，在 runtime 内直接回调 [lib.rs:2028](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2028)（注册指令 `AddEventListener` 在 [lib.rs:3447](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3447)）。

### 步骤 7：`undecorated_resizing.rs`（781 行）是什么

它是"无边框窗口手动拖拽改尺寸"的实现，781 行里真正干活的只有两个平台模块 + 一份共享的命中测试。文件头用 crate 级 `cfg` 把它限制在 Windows 和类 Unix 上 [undecorated_resizing.rs:5-12](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L5-L12)。

结构分三层：

1. **共享命中测试**：8 个方位位标志（`LEFT=1`/`RIGHT=2`/`TOP=4`/`BOTTOM=8` 及组合）[undecorated_resizing.rs:14-22](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L14-L22) + `HitTestResult` 枚举 [undecorated_resizing.rs:34-46](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L34-L46) + 位运算拼结果的 `hit_test` [undecorated_resizing.rs:49](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L49)。因为坐标类型不同，用 `WindowPositions = i32 / f64` 别名隔开。
2. **`mod windows`** [undecorated_resizing.rs:79](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L79)：创建**一个覆盖整个窗口的子 HWND**（窗口类名 `TAURI_DRAG_RESIZE_BORDERS`）[undecorated_resizing.rs:107](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L107)，再用 `SetWindowRgn` 把中间挖空，让鼠标能穿透到 webview（`set_drag_hwnd_rgn` [undecorated_resizing.rs:423](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L423)）。子窗口的 `WM_NCHITTEST` 返回 `HTLEFT` 等让系统自己去拖 [undecorated_resizing.rs:91-105](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L91-L105)。`attach` / `detach` / `update_drag_hwnd_rgn_for_undecorated` 三个入口在 [undecorated_resizing.rs:117](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L117)、[undecorated_resizing.rs:413](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L413)、[undecorated_resizing.rs:455](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L455)。
3. **`mod gtk`** [undecorated_resizing.rs:624](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L624)：完全不同的思路——不给独立窗口，而是给 **webkit2gtk 的 WebView 挂三个事件回调**：`motion_notify`（换鼠标形状）[undecorated_resizing.rs:703](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L703)、`button_press`（`begin_resize_drag`）[undecorated_resizing.rs:725](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L725)、`touch` [undecorated_resizing.rs:746](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L746)。命中测试面积用 `BORDERLESS_RESIZE_INSET = 5`（逻辑像素 × scale_factor）[undecorated_resizing.rs:629](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L629)。

**为什么单独一个文件**：因为它是纯平台/纯 Win32-GTK 操作，跟 `Message` 通道、`EventLoop`、`RunEvent` 一点关系都没有；它对外只有 4 个 `pub fn`（Linux 1 个 `attach_resize_handler`，Windows 3 个 `attach`/`detach`/`update_drag_hwnd_rgn_for_undecorated`），调用点全在 `handle_user_message` 的 `SetResizable`/`SetDecorations`/`SetShadow` 分支与 `create_webview` 里 [lib.rs:3603-3646](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3603-L3646)、[lib.rs:5027-5040](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L5027-L5040)。只有 Windows 版依赖 `util`（`util::hwnd_dpi` + `get_system_metrics_for_dpi` 取自系统边框宽度）[util.rs:69](../../../tauri/crates/tauri-runtime-wry/src/util.rs#L69)、[util.rs:114](../../../tauri/crates/tauri-runtime-wry/src/util.rs#L114)；Linux 版完全不碰 `util`，它用的是固定常量 `BORDERLESS_RESIZE_INSET`。

Linux 侧还有一条"只在需要时才挂"的判据 `resizable_window`：窗口必须 `!is_decorated() && is_resizable() && !is_maximized()` [undecorated_resizing.rs:665](../../../tauri/crates/tauri-runtime-wry/src/undecorated_resizing.rs#L665)。

### 步骤 8：平台分叉在抽象层留下的痕迹

只看它们"逼"抽象层多出了什么：

- **Linux / GTK（主线）**：
  - `WindowMessage::GtkWindow` / `GtkBox` 两个变体直接暴露 GTK 对象 [lib.rs:1364](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1364)、[lib.rs:1372](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1372)，对应 `WindowDispatch::gtk_window()`。
  - `monitor/linux.rs` 用 `gdk_monitor().workarea()` 算工作区 [linux.rs:9-18](../../../tauri/crates/tauri-runtime-wry/src/monitor/linux.rs#L9-L18)，经 `MonitorExt` trait [mod.rs:20](../../../tauri/crates/tauri-runtime-wry/src/monitor/mod.rs#L20) 统一成 `PhysicalRect`（macOS 用 `NSScreen::visibleFrame` [macos.rs:7](../../../tauri/crates/tauri-runtime-wry/src/monitor/macos.rs#L7)，Windows 用 `GetMonitorInfoW` [windows.rs:8](../../../tauri/crates/tauri-runtime-wry/src/monitor/windows.rs#L8)）。
  - 内容区不等于窗口内尺寸：GTK 会扣掉菜单栏、Wayland 下还有 CSD。于是抽象层多出一个 `WebviewContainer`（`GtkFixed` 子类，`preferred_width/height` 返回 `(0,0)` 以免撑大窗口）[linux.rs:60-79](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L60-L79)、[linux.rs:107](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L107)，以及 `room` / `allocated_room` 两个函数 [linux.rs:130](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L130)、[linux.rs:141](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L141)。运行时靠 `WebviewWrapper::room` 优先取 GTK 给的空间、否则退回 `inner_size`；`size_to_room` 在 `RefCell` 已被借用时把工作推迟到 glib 空闲回调 [lib.rs:4425-4431](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4425-L4431)。
  - `WindowExt::center` 在 Linux 上用 `set_outer_position` [linux.rs:25-31](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L25-L31)。
- **Windows**：`WindowExt` 的 `set_enabled` 走 `EnableWindow` [windows.rs:13-20](../../../tauri/crates/tauri-runtime-wry/src/window/windows.rs#L13-L20)；`center` 要先 `DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS)` 修掉带边框窗口的高度偏差 [windows.rs:22-43](../../../tauri/crates/tauri-runtime-wry/src/window/windows.rs#L22-L43)；`WindowWrapper` 里多两个字段 `is_window_transparent`、`focused_webview` [lib.rs:2635-2638](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2635-L2638)；`FocusState` 这个枚举本身只为 Windows 存在 [lib.rs:2599](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2599)；WebView2 的 profile 管理单独成 `webview2_profile.rs` [webview2_profile.rs:34](../../../tauri/crates/tauri-runtime-wry/src/webview2_profile.rs#L34)。
- **macOS**：`window/macos.rs` 的 `set_enabled(false)` 实现是弹一张 alpha=0.5 的 sheet 挡住窗口，`is_enabled()` 就是"有没有 attachedSheet" [macos.rs:9-37](../../../tauri/crates/tauri-runtime-wry/src/window/macos.rs#L9-L37)——抽象层的"启用/禁用"在 macOS 上是纯 UI 遮挡，不是 Win32 那种输入禁用。`WindowMessage::SetSimpleFullscreen` / `SetTitleBarStyle` / `SetTrafficLightPosition` 也是 macOS 独占变体。

## 5. 必须回答的问题：从非主线程调 `window.set_title()`

调用链（全部在主线程之外完成前 3 步）：

1. `tauri::Window::set_title` [mod.rs:1880](../../../tauri/crates/tauri/src/window/mod.rs#L1880) → `dispatcher.set_title(String)`
2. `WryWindowDispatcher::set_title` [lib.rs:2254](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2254) → `context.send_user_message(Message::Window(id, WindowMessage::SetTitle(..)))`
3. `send_user_message` 走 else 分支 [lib.rs:254-259](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L254-L259)：`proxy.send_event(message)`
4. 主线程：`Event::UserEvent(message)` [lib.rs:4008](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4008) → 兜底分支 [lib.rs:4030](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4030) → `handle_user_message` [lib.rs:3418](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3418) → `WindowMessage::SetTitle(title) => window.set_title(&title)` [lib.rs:3616](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3616)

**答案：1 次跨线程投递。** 中间没有经过任何 mpsc channel、没有二次转发、没有 reply 通道；`proxy` → `Event::UserEvent` → `handle_user_message` 就到底了。对比 getter（比如 `title()`）：投递次数一样是 1 次，但多一个 `rx.recv()`。

**什么时候会阻塞到主线程返回**：

- 只有"需要回包"的 API 才会阻塞：`window_getter!` 系的 getter [lib.rs:207](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L207)、`monitor_from_point`（手写版本）[lib.rs:2116-2125](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2116-L2125)、`run_on_main_thread_with_event_loop_blocking` [lib.rs:269](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L269)、webview 侧的 `run_on_main_thread_with_webview_blocking` [lib.rs:1521](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1521)。`set_title` 不在此列。
- 阻塞时长 = 主线程下一次处理到这条消息为止。主线程空闲会立刻处理；主线程正卡在别的地方就会一直等。最坏情况是主线程在等调用线程（例如调用线程持有某把锁而主线程要拿它），此时互等 → 真死锁，[app.rs:594-597](../../../tauri/crates/tauri/src/app.rs#L594-L597) 明确禁止这种组合。
- 还有一个容易忽略的窗口期：`Wry` 还没开始 `run*`（事件循环未跑）时投递出去的消息不会有人消费，getter 的 `rx.recv()` 会一直挂着（此结论由"消息只由事件循环回调消费"推得，行为**未实测**）。

## 6. handoff

**H3：`Message` 与 `run_on_main_thread` 的语义交给 04（窗口）与 08（菜单/托盘）。**

- 给 04：`WindowDispatch` 的 getter/setter 二分（阻塞 vs 发后不管）、`WindowMessage` 的 79 个变体、`WindowEventWrapper::parse` 的过滤规则、`WindowsStore` 是 `RefCell` 这四件事，本文只到"通道语义"为止；具体每个窗口 API 的平台行为留给 04。
- 给 08：`EventLoopProxy` 是菜单/托盘事件的唯一入口（`EventLoopProxy::send_event` → `Message::UserEvent` → `RunEvent::UserEvent`），tauri crate 在 [app.rs:2751](../../../tauri/crates/tauri/src/app.rs#L2751) 创建 proxy 发 `EventLoopMessage::MenuEvent`。这条链的语义本文已定，菜单事件本身的内容归 08。
- 另有一条给所有人的警告：`Message::RequestExit` / `WindowMessage::Close` / `WindowMessage::Destroy` **不能**走 `send_user_message`（主线程内联路径会 panic），任何新增的"需要在事件回调里处理"的消息都必须自带 `#[cfg]` 之外的第二通道，参照 `close()`/`destroy()`/`request_exit()` 的写法。

## 7. 读源码时的坑

**坑 1：`RunEvent::Resumed` 根本不是"恢复"事件。**
它由 `Event::NewEvents(StartCause::Poll)` 触发 [lib.rs:3855-3857](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3855-L3857)。字面意思是"这一轮事件处理以 Poll 方式开始"，而移动端的 `WindowEvent::Resumed`（`TaoWindowEvent::Resumed`）是完全不同的东西 [lib.rs:595](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L595)。同一个词在 `RunEvent` 和 `WindowEvent` 里语义不同，且桌面端的 `RunEvent::Resumed` 可能反复出现。

**坑 2：`send_user_message` 在主线程上不是"发消息"，而是"直接执行"。**
名字暗示异步，实际有一个内联快路径 [lib.rs:244-253](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L244-L253)。后果有三：(a) 主线程调用 getter 不死锁，因为回包在 `recv` 之前就写好了；(b) `handle_user_message` 里有三个 `panic!("cannot handle .. on the main thread")` 分支（`RequestExit` [lib.rs:3417](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3417)、`Close`/`Destroy` [lib.rs:3624-3629](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3624-L3629)），说明设计上明确承认"并非所有消息都能内联执行"——不过公开 API 里这三个操作都刻意绕开 `send_user_message`（见步骤 5），所以这三个 panic 目前是防御性的、正常调用走不到；(c) 在主线程内联执行意味着 `WindowsStore` 的 `RefCell` 可能在已被借用时再次 `borrow()`——不是死锁而是 `already borrowed` panic。源码里到处是防御性 `drop(windows_ref)`（[lib.rs:3929](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3929)）和刻意不 borrow 的 `Debug` 实现（[lib.rs:467-471](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L467-L471) 注释原文："formatting can happen re-entrantly while the store is already borrowed ... which would panic"）。

**坑 3：Windows 上的 `WindowEvent::Focused` 是从 WebView2 反推出来的，不是 tao 给的。**
`WindowEventWrapper::map_from_tao` 里 `TaoWindowEvent::Focused` 在 Windows 上多数情况返回 `Self(None)` [lib.rs:533-590](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L533-L590)：有子 webview 时靠 `FocusState` 缓存判断，失焦事件干脆丢弃（"Blur events are handled in the webview side"）；单 webview 时也丢弃（"wry will set focus to the webview"）。真正的来源是 `add_focus_change_listeners` 里的 `add_GotFocus` / `add_LostFocus`，它们投 `Message::SynthesizedWindowEvent(id, Focused(..))` [lib.rs:5155](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L5155)、[lib.rs:5217](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L5217)。也就是说一个"窗口事件"绕道 webview 又回到窗口事件。

**坑 4：拖放事件是 `WindowEvent` 还是 `WebviewEvent` 取决于 webview 的种类。**
同一个 wry 拖放回调里做分支：`WebviewKind::WindowContent` → `Message::SynthesizedWindowEvent`，`WindowChild` → `Message::WebviewEvent` [lib.rs:4596-4600](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4596-L4600)。所以 `WebviewKind` 的选择（Linux 上还受 `unstable` feature 影响，见 [lib.rs:4304-4327](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4304-L4327)）会改变用户代码该监听 `RunEvent::WindowEvent` 还是 `RunEvent::WebviewEvent`。

**坑 5：`Message<T>` 的 `Clone` 实现只对 `UserEvent` 有效，其余变体 `unimplemented!()`。**
见 [lib.rs:1477-1483](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1477-L1483)。它实现 `Clone` 大概只是为了满足某个泛型约束；任何对 `Task`/`Window` 消息的 clone 都是运行时 panic。本文全仓库搜索未发现对这些变体的 `.clone()` 调用，属于"埋着的地雷"而非"现存的 bug"。

**坑 6：`run_iteration` 是三条路径里唯一"复制粘贴"的。**
它没有复用 `make_event_handler`，而是把插件循环和 `handle_event_loop` 调用重写了一遍 [lib.rs:3298-3329](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3298-L3329)；同时它把 `ControlFlow` 定为"第一个 `MainEventsCleared` 就 `Exit`"，并且**丢弃** `run_return` 的 `i32` 返回值（函数签名返回 `()`），因此拿不到退出码。读代码时若以为 `run_iteration` 是 `run_return` 的薄封装，会得出错误结论（它比 `run_return` 少了一次机会：`Message::RequestExit` 仍会设置 `ControlFlow::ExitWithCode(code)` [lib.rs:4020](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4020)，但那个 code 随返回值一起被丢掉）。

**坑 7（顺带）：`Context` 的 `Send`/`Sync` 是 `unsafe impl`，而注释把安全性寄托在 `send_user_message` 上。**
`WryHandle` 上的注释原文是 "this is safe since the `Context` usage is guarded by `Context::send_user_message`" [lib.rs:2713-2715](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2713-L2715)。但 `send_user_message` 有内联快路径，所以真正的不变式比注释说的更细：`main_thread` 字段的全部读取点都在主线程专属路径上——内联分支 [lib.rs:252](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L252)、`run*` 的入口 [lib.rs:3357-3363](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3357-L3363)、`create_window` 里给 GTK container 装 `on_room` 回调 [lib.rs:4317](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4317)、以及 wry 的 new-window / 进程终止回调 [lib.rs:4647](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4647)、[lib.rs:4864](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4864)。**唯一的例外**是 `Debug for Wry` / `Debug for Context` 也会读 [lib.rs:2701-2702](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2701-L2702)：它之所以没炸，是因为 `WindowsStore` 的 `Debug` 被刻意写成不 borrow 内层（[lib.rs:467-471](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L467-L471) 的注释就是这个原因），`web_context` 则是 `Arc<Mutex<..>>`、加锁是线程安全的。换句话说这块 `unsafe` 的安全性由**好几处局部防御**共同维持，而不是单靠一个 `send_user_message`。
