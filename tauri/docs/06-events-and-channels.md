---
doc_id: 06-event-channel
title: 事件系统与 Channel（Rust → 前端的两条单向推送通道）
owner: event-channel
status: done
confidence: medium
generated_at: 2026-12-14
---

# 事件系统与 Channel

## 一句话定位

本文只讲 Tauri 里 **Rust → 前端** 的两条单向推送通道：**事件系统**（全局主题式 pub/sub，`emit` / `emit_to` / `emit_filter` ↔ `listen` / `listen_any`）与 **`ipc::Channel<T>`**（绑定单次 invoke 生命周期的管道）。命令的请求-响应主链路、ACL 校验、以及前端 TS 包的整体分层不在本文范围（分别见 01 / 其他篇）。本文结论全部来自静态阅读（本仓库无 `target/`、无 cargo，**未编译未运行**），行号均已逐一核对。

## 主时序图

### 事件推送：从 Rust `emit` 到前端回调

```mermaid
sequenceDiagram
  autonumber
  participant FE as 前端 webview X
  participant CMD as plugin:event|emit
  participant M as AppManager
  participant L as Listeners
  participant RH as Rust Handler

  FE->>CMD: invoke("plugin:event|emit", {event, payload})
  CMD->>M: app.emit(event, payload)
  M->>M: EmitArgs::new → serde_json::to_string 一次
  M->>M: 取 webviews_lock 的克隆列表后立即释放锁
  M->>L: emit_js(all_webviews, &emit_args)
  L->>L: 逐 webview 查 js_event_listeners[label][event]
  L->>L: 用 match_any_or_filter 过滤 target 得到 ids
  L->>FE: eval "__internal_unstable_listeners_function_id__(...)"
  FE->>FE: window.__TAURI_INTERNALS__.runCallback(handlerId, eventData)
  M->>L: emit(emit_args) 或 emit_filter(emit_args, filter)
  L->>RH: callback(Event { id, payload: Arc<str> })
```

### 目标匹配决策（`emit_to` 的唯一分叉点）

```mermaid
flowchart TD
  E["emit_to(target, ...)"] -->|target == Any| A["直接 emit()：无 filter，投递给该 event 下全部 Handler"]
  E -->|target 为其他| F["emit_filter(..., filter_target(target, candidate))"]
  F --> G{"listener 的 target == Any ?"}
  G -->|是| H["投递（嗅探器短路，filter 不参与）"]
  G -->|否| I{"filter_target 返回 true ?"}
  I -->|是| H
  I -->|否| J["丢弃"]
```

## 关键数据结构

| 结构 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `EventId` | [mod.rs:19](../../../tauri/crates/tauri/src/event/mod.rs#L19) | `u32`，**全进程**单调递增（Rust 监听与 JS 监听共用同一计数器） |
| `EventTarget` | [mod.rs:25-55](../../../tauri/crates/tauri/src/event/mod.rs#L25-L55) | 六种形态，`#[serde(tag = "kind")]`，前后端共用同一 JSON 形状 |
| `EmitArgs` | [mod.rs:117-122](../../../tauri/crates/tauri/src/event/mod.rs#L117-L122) | `event: EventName` + `payload: String`（**已序列化成字符串**） |
| `Event` | [mod.rs:146-149](../../../tauri/crates/tauri/src/event/mod.rs#L146-L149) | `id` + `data: Arc<str>`，Rust 侧多个 handler 共享同一份 payload |
| `EmitPayload<'a, S>` | [manager/mod.rs:252-255](../../../tauri/crates/tauri/src/manager/mod.rs#L252-L255) | `Serialize(&S)` 或 `Str(String)`，决定要不要再序列化 |
| `InnerListeners` | [listener.rs:61-68](../../../tauri/crates/tauri/src/event/listener.rs#L61-L68) | `pending` / `handlers` / `js_event_listeners` 三张表 + 计数器 |
| `Listeners` | [listener.rs:72-74](../../../tauri/crates/tauri/src/event/listener.rs#L72-L74) | `Arc<InnerListeners>` 的薄壳，`Clone` 即共享 |
| `handlers` | [listener.rs:63](../../../tauri/crates/tauri/src/event/listener.rs#L63) | `HashMap<EventName, HashMap<EventId, Handler>>`：**先按事件名，再按 id** |
| `js_event_listeners` | [listener.rs:64](../../../tauri/crates/tauri/src/event/listener.rs#L64) | `HashMap<WebviewLabel, HashMap<EventName, HashSet<JsHandler>>>`：**外层是 webview label** |
| `Handler` / `JsHandler` | [listener.rs:32-35](../../../tauri/crates/tauri/src/event/listener.rs#L32-L35) / [listener.rs:46-50](../../../tauri/crates/tauri/src/event/listener.rs#L46-L50) | 都持有 `target: EventTarget`，这是过滤的唯一依据 |
| `Pending` | [listener.rs:20-29](../../../tauri/crates/tauri/src/event/listener.rs#L20-L29) | 拿不到锁时的延迟队列（注意 `Emit` 变体**不带 filter**） |
| `EventName<S>` | [event_name.rs:14-15](../../../tauri/crates/tauri/src/event/event_name.rs#L14-L15) | 事件名的 newtype 校验，构造期即拒绝非法字符 |
| `Channel<TSend>` | [channel.rs:188-191](../../../tauri/crates/tauri/src/ipc/channel.rs#L188-L191) | `Arc<ChannelInner>` + `PhantomData`，克隆共享同一个 JS 回调 |
| `ChannelInner` | [channel.rs:213-217](../../../tauri/crates/tauri/src/ipc/channel.rs#L213-L217) | `id` + `on_message` + `on_drop`，`Drop` 时发 `{end:true}` |
| `InvokeResponseBody` | [mod.rs:99-104](../../../tauri/crates/tauri/src/ipc/mod.rs#L99-L104) | `Json(String)` / `Raw(Vec<u8>)`，Channel 的默认 `TSend` |
| `ChannelDataIpcQueue` | [channel.rs:46-47](../../../tauri/crates/tauri/src/ipc/channel.rs#L46-L47) | 大包走 fetch 的中转队列，**按 webview label 分域** |
| `CallbackFn` | [mod.rs:601](../../../tauri/crates/tauri/src/ipc/mod.rs#L601) | `u32`，`transformCallback` 的返回 id；事件 handler 与 Channel 复用同一张 JS 回调表 |

## 逐步走查

### A. Rust 侧发事件

**1. `EventTarget` 的六种形态与字符串退化**

`EventTarget` 有 `Any`、`AnyLabel`、`App`、`Window`、`Webview`、`WebviewWindow` 六种（[mod.rs:25-55](../../../tauri/crates/tauri/src/event/mod.rs#L25-L55)）。注意 `From<T: AsRef<str>>` 一律落到 `AnyLabel`，**不是** `Window`（[mod.rs:97-103](../../../tauri/crates/tauri/src/event/mod.rs#L97-L103)）；`FromStr` 同理。所以 `emit_to("main", ...)` 等价于 `EventTarget::labeled("main")`，而不是 `EventTarget::window("main")` —— 这是全篇最关键的一处隐式转换，`Emitter::emit_to` 的 doc 里也明写了这一点（[lib.rs:1011-1019](../../../tauri/crates/tauri/src/lib.rs#L1011-L1019)）。

**2. 三个 emit 的分工**

- `emit` 在 trait 默认实现里只做 `EventName::new` + 包成 `EmitPayload::Serialize`，然后调 `manager.emit`（[lib.rs:976-980](../../../tauri/crates/tauri/src/lib.rs#L976-L980)）。`emit_str` 走 `EmitPayload::Str`，跳过序列化（[lib.rs:983-987](../../../tauri/crates/tauri/src/lib.rs#L983-L987)）。
- `emit_to` 把 `I: Into<EventTarget>` 转换后交给 `manager.emit_to`（[lib.rs:1011-1019](../../../tauri/crates/tauri/src/lib.rs#L1011-L1019)）。
- `emit_filter` 直接把闭包交给 `manager.emit_filter`（[lib.rs:1049-1057](../../../tauri/crates/tauri/src/lib.rs#L1049-L1057)）。

三者的差异**全在 manager 层**，trait 层只是转发。

**3. `manager.emit`：无 filter 的广播**

`AppManager::emit` 先把 payload 变成 `EmitArgs`（一次 `serde_json::to_string`），再**克隆出全部 webview 列表后释放 `webviews_lock`**（注释说明 `eval` 可能阻塞主线程，持锁会死锁），然后依次 `listeners.emit_js(...)` 与 `listeners.emit(...)`（[manager/mod.rs:551-577](../../../tauri/crates/tauri/src/manager/mod.rs#L551-L577)）。注意顺序：**前端先、Rust 后**。

**4. `manager.emit_filter` 与 `manager.emit_to`**

`emit_filter` 结构同上，只是两处都传了 `filter`（[manager/mod.rs:583-615](../../../tauri/crates/tauri/src/manager/mod.rs#L583-L615)）。`emit_to` 则是唯一带匹配逻辑的地方：先定义内部函数 `filter_target`（[manager/mod.rs:633-660](../../../tauri/crates/tauri/src/manager/mod.rs#L633-L660)），然后 `EventTarget::Any` 直接降级成 `emit`，其余全部降级成 `emit_filter`（[manager/mod.rs:662-667](../../../tauri/crates/tauri/src/manager/mod.rs#L662-L667)）。

`filter_target(target, candidate)` 的参数方向极易读反：**`target` 是发射方指定的目标，`candidate` 是监听方注册时记录的 target**。四组规则：

| emit 的 target | 能命中的 listener target |
| --- | --- |
| `AnyLabel{X}` | `AnyLabel{X}` / `Window{X}` / `Webview{X}` / `WebviewWindow{X}`（**四者都命中**） |
| `Window{X}` | `Window{X}` / `AnyLabel{X}` |
| `Webview{X}` | `Webview{X}` / `AnyLabel{X}` |
| `WebviewWindow{X}` | `WebviewWindow{X}` / `AnyLabel{X}` |
| `App` / `Any` | 落到 `_ => target == candidate`，只命中同型 |

两个反直觉点：`Window{X}` **不会**命中 `WebviewWindow{X}`；`WebviewWindow{X}` **不会**命中它自己那个 `Window{X}`。带上 `AnyLabel` 的写法才是"这个 label 上的所有东西"。

**5. 监听侧的四种 target 绑定**

`listen` 的 target 由**调用的接收者类型**决定，不是参数：

- `App` / `AppHandle` → `EventTarget::App`（[app.rs:1332-1338](../../../tauri/crates/tauri/src/app.rs#L1332-L1338)）
- `Window::listen` → `EventTarget::Window{label}`（[window/mod.rs:2502-2514](../../../tauri/crates/tauri/src/window/mod.rs#L2502-L2514)）
- `Webview::listen` → `EventTarget::Webview{label}`（[webview/mod.rs:2655-2667](../../../tauri/crates/tauri/src/webview/mod.rs#L2655-L2667)）
- `WebviewWindow::listen` → `EventTarget::WebviewWindow{label}`（[webview_window.rs:2833-2845](../../../tauri/crates/tauri/src/webview/webview_window.rs#L2833-L2845)）
- `listen_any` / `once_any` 只有 `Manager` 系的默认实现，固定 `EventTarget::Any`（[lib.rs:940-946](../../../tauri/crates/tauri/src/lib.rs#L940-L946)、[lib.rs:953-959](../../../tauri/crates/tauri/src/lib.rs#L953-L959)）

注意 `listen_any` 是 trait 默认方法，**只有 `Manager` 系（App/AppHandle）能拿到的路径**；`Window` 等类型虽然也实现了 `Listener`，但 spec 文档也点明它们只能用 `listen/once`（见 [event-system-spec.md:27](../../../tauri/crates/tauri/src/event/event-system-spec.md#L27)）。

**6. `Listeners` 的两张表与插入路径**

`listen` 分配 id → 构造 `Handler{target, callback}` → `listen_with_id` 用 `try_lock` 尝试写入 `handlers[event][id]`；失败则塞进 `pending` 队列（[listener.rs:139-159](../../../tauri/crates/tauri/src/event/listener.rs#L139-L159)）。`once` 用 `Cell<Option<F>>` 包一层，回调里先 `unlisten(event.id)` 再 `take()`（[listener.rs:162-179](../../../tauri/crates/tauri/src/event/listener.rs#L162-L179)）—— 源码注释明确指出这是为了修 #16214 里"`unlisten` 被排队导致回调可能执行两次"的问题。

**7. `emit_filter` 的执行细节**

拿到 `handlers` 锁后遍历同一 event 下的所有 `Handler`，用 `match_any_or_filter` 过滤，然后**给所有命中者共享同一个 `Arc<str>`**（`shared_payload.get_or_insert_with`，[listener.rs:208-237](../../../tauri/crates/tauri/src/event/listener.rs#L208-L237)）。`match_any_or_filter` 就是那个臭名昭著的短路：

```
*target == EventTarget::Any || filter.as_ref().map(|f| f(target)).unwrap_or(true)
```

（[listener.rs:359-365](../../../tauri/crates/tauri/src/event/listener.rs#L359-L365)）即：**监听方 target 只要是 `Any`，任何 filter 都拦不住它**；而 `filter == None`（普通 `emit`）时一律放行。

**8. 前端事件投递：按 webview 分域查表**

`emit_js` → `emit_js_filter(webviews, emit_args, None)`（[listener.rs:347-356](../../../tauri/crates/tauri/src/event/listener.rs#L347-L356)），后者在**短暂的锁持有期**里为每个 webview 取出该 event 下的 `JsHandler` 集合、按 target 过滤成 `ids: Vec<u32>`，**释放锁之后**才逐个 `webview.emit_js(emit_args, &ids)`（[listener.rs:313-345](../../../tauri/crates/tauri/src/event/listener.rs#L313-L345)）。这里 `filter_map` 里的两个 `?` 意味着：**该 webview 若没有这个 event 的任何 JS 监听，根本不会 eval**。

**9. eval 出去的脚本长什么样**

`emit_js_script` 生成的是"把 JSON 直接内联成 JS 对象字面量"的脚本（[mod.rs:194-206](../../../tauri/crates/tauri/src/event/mod.rs#L194-L206)）：

```js
(function () { const fn = window['<fnName>']; fn && fn({event: '<name>', payload: <payload>}, <ids>) })()
```

`webview.emit_js` 只是把 `ids` 序列化后拼进去再 `eval`（[webview/mod.rs:2383-2390](../../../tauri/crates/tauri/src/webview/mod.rs#L2383-L2390)）。接收端的函数由 `event_initialization_script` 注入，逻辑是"用 `eventData.event` 找到 listeners 表，再按 `ids` 逐个 `runCallback(listener.handlerId, eventData)`"（[mod.rs:227-243](../../../tauri/crates/tauri/src/event/mod.rs#L227-L243)、注入点 [webview.rs:453-456](../../../tauri/crates/tauri/src/manager/webview.rs#L453-L456)）。

**10. 注册与注销的完整生命周期**

- 前端 `listen()` 调 `invoke('plugin:event|listen', {event, target, handler: transformCallback(handler)})`（[event.ts:190-206](../../../tauri/packages/api/src/event.ts#L190-L206)）。**target 缺省是 `{kind:'Any'}`**（[event.ts:195-198](../../../tauri/packages/api/src/event.ts#L195-L198)），传字符串则退化成 `AnyLabel`。
- Rust 命令 `listen` 直接把参数交给 `webview.listen_js`（[plugin.rs:14-22](../../../tauri/crates/tauri/src/event/plugin.rs#L14-L22)）。
- `Webview::listen_js` 先 `next_event_id()`，再 `eval` 一段注册脚本往 `window[listeners][event][eventId]` 写 `{target, handlerId}`，**最后**才 `listeners.listen_js(event, self.label(), target, id)` 写入 Rust 侧表（[webview/mod.rs:2351-2372](../../../tauri/crates/tauri/src/webview/mod.rs#L2351-L2372)、脚本 [mod.rs:167-192](../../../tauri/crates/tauri/src/event/mod.rs#L167-L192)）。顺序值得注意：**先写 JS，后写 Rust**。
- 前端 `_unlisten` 是**两段式**：先同步调 `window.__TAURI_EVENT_PLUGIN_INTERNALS__.unregisterListener(event, eventId)` 注销 JS 回调表，再 `await invoke('plugin:event|unlisten')`（[event.ts:154-160](../../../tauri/packages/api/src/event.ts#L154-L160)）。前者由插件 init 脚本提供（[init.js:6-10](../../../tauri/crates/tauri/src/event/init.js#L6-L10)），本质是 `unlisten_js_script` 里对 `unregisterCallback(listener.handlerId)` 的调用（[mod.rs:208-225](../../../tauri/crates/tauri/src/event/mod.rs#L208-L225)）；后者从 Rust 侧的 `js_event_listeners` 里删（[listener.rs:261-274](../../../tauri/crates/tauri/src/event/listener.rs#L261-L274)）。
- `once()` 在前端**不是**独立命令，就是 `listen` 包一层：收到第一条时自己调 `_unlisten`（[event.ts:238-251](../../../tauri/packages/api/src/event.ts#L238-L251)）。Rust 侧另有真正的 `once`（[listener.rs:162-179](../../../tauri/crates/tauri/src/event/listener.rs#L162-L179)），两条路径并存。

**11. 清理：webview / window 关闭时的三种粒度**

`remove_webview_listeners(label)` = 删 `js_event_listeners[label]` + 删 Rust 侧 target 为 `Webview{label}` 的 handler（[listener.rs:287-290](../../../tauri/crates/tauri/src/event/listener.rs#L287-L290)、[listener.rs:195-205](../../../tauri/crates/tauri/src/event/listener.rs#L195-L205)）；`remove_window_listeners(label)` **只删 Rust 侧** `Window{label}` 与 `WebviewWindow{label}`（[listener.rs:293-296](../../../tauri/crates/tauri/src/event/listener.rs#L293-L296)）。

调用点有两个时机：`on_window_close` 里对每个子 webview 调 `remove_webview_listeners` 并清 Channel 队列（[manager/mod.rs:680-697](../../../tauri/crates/tauri/src/manager/mod.rs#L680-L697)），而 window 级别的 Rust 监听要等到 `WindowEvent::Destroyed` 之后才清，**这样 `tauri://destroyed` 还能送到它们**（[window.rs:99-111](../../../tauri/crates/tauri/src/manager/window.rs#L99-L111)，理由见 [mod.rs:695-696](../../../tauri/crates/tauri/src/manager/mod.rs#L695-L696) 的注释）。这正对应 handoff 给 04 的那部分。

**12. Channel：与事件系统完全独立的第二通道**

前端 `new Channel()` 走 `transformCallback` 拿 id，`toJSON()` / `[SERIALIZE_TO_IPC_FN]()` 返回 `__CHANNEL__:<id>`（[core.ts:119](../../../tauri/packages/api/src/core.ts#L119)、[core.ts:213-219](../../../tauri/packages/api/src/core.ts#L213-L219)）；Rust 侧 `Serialize for Channel` 输出同样的字符串（[channel.rs:227-234](../../../tauri/crates/tauri/src/ipc/channel.rs#L227-L234)），`JavaScriptChannelId::from_str` 剥前缀解析回 id（[channel.rs:260-269](../../../tauri/crates/tauri/src/ipc/channel.rs#L260-L269)），作为命令参数由 `CommandArg` 自动接住（[channel.rs:466-482](../../../tauri/crates/tauri/src/ipc/channel.rs#L466-L482)）。

`channel_on(webview)` 构造的 `on_message` 闭包把每条消息投给**那一个** webview（[channel.rs:273-334](../../../tauri/crates/tauri/src/ipc/channel.rs#L273-L334)），并按大小分三档：JSON < 8192 字节直接 `eval`、Raw < 1024 字节直接 `eval`，否则塞进 `ChannelDataIpcQueue` 再让前端用 `plugin:__TAURI_CHANNEL__|fetch` + `Tauri-Channel-Id` header 拉取（阈值 [channel.rs:34-38](../../../tauri/crates/tauri/src/ipc/channel.rs#L34-L38)，fetch 端 [channel.rs:484-504](../../../tauri/crates/tauri/src/ipc/channel.rs#L484-L504)）。队列按 `(webview_label, id)` 二维分域，并有 `insert_if(|| webview.is_registered())` 防止给已关闭的 webview 塞数据（[channel.rs:69-89](../../../tauri/crates/tauri/src/ipc/channel.rs#L69-L89)、[webview/mod.rs:1631-1641](../../../tauri/crates/tauri/src/webview/mod.rs#L1631-L1641)）。

顺序性由 Rust 侧的 per-channel `index` 计数器和前端的 `#pendingMessages` 缓冲共同保证（[core.ts:142-178](../../../tauri/packages/api/src/core.ts#L142-L178)）；最后一个 `Channel` 克隆析构时 `on_drop` 发 `{end:true,index}`，前端 `cleanupCallback`（[channel.rs:219-225](../../../tauri/crates/tauri/src/ipc/channel.rs#L219-L225)、[core.ts:194-196](../../../tauri/packages/api/src/core.ts#L194-L196)）。

**本质区别**：事件是"按名字的主题"，订阅表在 `Listeners` 里，生命周期跨 invoke，任何 Emitter 都能发；`Channel` 没有名字，没有订阅表，绑定在**一次 invoke**（或一次显式 `channel_on`）上，只能由持有它的 Rust 代码单向推给创建它的那个 webview。两者唯一的交集是都复用 JS 侧的 `window.__TAURI_INTERNALS__` 回调表（[core.js:22](../../../tauri/crates/tauri/scripts/core.js#L22)、[core.js:39-48](../../../tauri/crates/tauri/scripts/core.js#L39-L48)），id 空间却各自独立（Channel::new 用 `CHANNEL_COUNTER`，[channel.rs:40](../../../tauri/crates/tauri/src/ipc/channel.rs#L40)）。

**13. 事件名校验**

`is_event_name_valid` 只允许 `is_alphanumeric()` 与 `-` `/` `:` `_`（[event_name.rs:8-12](../../../tauri/crates/tauri/src/event/event_name.rs#L8-L12)）。`EventName::new` 返回 `Result`（[event_name.rs:19-25](../../../tauri/crates/tauri/src/event/event_name.rs#L19-L25)），而 `Listener::listen` 这类 API 直接 `.unwrap()`（例如 [window/mod.rs:2506](../../../tauri/crates/tauri/src/window/mod.rs#L2506)），所以 doc 里写的是 `# Panics`。跨 IPC 时走 `Deserialize` 实现，非法名变成 serde 错误而不是 panic（[event_name.rs:56-69](../../../tauri/crates/tauri/src/event/event_name.rs#L56-L69)）。内部常量事件用 `const fn from_str` 绕过校验（[event_name.rs:42-48](../../../tauri/crates/tauri/src/event/event_name.rs#L42-L48)）。

### B. 必答：`emit` 到 label 为 X 的 webview window，有几条 listener 会收到？

先固定前提：`WebviewWindowBuilder::new(app, "X", ..)` 建出来的窗口，**window label 与 webview label 同为 `"X"`**（builder 用同一个 `label` 初始化两者，[webview_window.rs:104-105](../../../tauri/crates/tauri/src/webview/webview_window.rs#L104-L105)；`WebviewWindow::label()` 直接转发到 `self.webview.label()`，[webview_window.rs:1693-1695](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1693-L1695)）。

"几条 listener" 本身没有上限 —— 每调一次 `listen` 就多一条。有意义的问法是**哪几类 target 会命中**：

| 发射方式 | `Any` | `AnyLabel{X}` | `Window{X}` | `Webview{X}` | `WebviewWindow{X}` | `App` |
| --- | --- | --- | --- | --- | --- | --- |
| `emit(e, p)` / `emit_to(Any,..)` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `emit_to("X", ..)`（= `AnyLabel{X}`） | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |
| `emit_to(EventTarget::window("X"))` | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ |
| `emit_to(EventTarget::webview("X"))` | ✓ | ✓ | ✓ | ✓ | ✗ | ✗ |
| `emit_to(EventTarget::webview_window("X"))` | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ |

对 `emit_to("X", ...)`（最常见的写法，等价于 `EventTarget::labeled("X")`）：该 webview window 上的 `AnyLabel{X}`、`Window{X}`、`Webview{X}`、`WebviewWindow{X}` **四类 target 全部命中**，外加进程内任意 `Any` 嗅探者，**只有 `App` 不命中**。

对 `emit_to(EventTarget::webview_window("X"), ...)`：只剩 `AnyLabel{X}`、`WebviewWindow{X}`、`Any` 三类命中 —— 同一窗口上 `Window::listen` 与 `Webview::listen` 注册的监听都收不到。

对裸 `emit(e, p)`：**全部六种 target 都命中**，此时"目标"概念完全失效（见坑 1）。

**`listen_any` 会不会收到？会。** 因为 `match_any_or_filter` 对监听方 target 为 `Any` 的情况无条件放行（[listener.rs:359-365](../../../tauri/crates/tauri/src/event/listener.rs#L359-L365)）。**而且这会连带一个更大的结论**：前端顶层 `listen()` 不传 `target` 时注册的就是 `{kind:'Any'}`，所以它也是嗅探器 —— 在 webview "settings" 里写 `listen('x')`，能收到 `emitTo('main', 'x')`。只有 `getCurrentWindow().listen()` / `getCurrentWebviewWindow().listen()` 这类封装才绑定了具体 target。

## handoff

| 方向 | 内容 | 对应符号 |
| --- | --- | --- |
| 交给 11（TS 侧 API） | `listen` / `once` / `emit` / `emitTo` 到 `plugin:event|*` 的映射、`EventTarget` 的 TS 联合类型、默认 `{kind:'Any'}` 的语义后果、`UnlistenFn` 目前是同步签名（`TODO(v3)`） | [event.ts:39-45](../../../tauri/packages/api/src/event.ts#L39-L45)、[event.ts:190-206](../../../tauri/packages/api/src/event.ts#L190-L206)、[event.ts:58-59](../../../tauri/packages/api/src/event.ts#L58-L59) |
| 交给 04（窗口生命周期） | webview 关闭清 JS 监听（`js_event_listeners[label]`）与 `Webview{label}` handler；window 关闭只清 `Window{label}`/`WebviewWindow{label}`，且要延后到 `tauri://destroyed` 之后；Channel 队列按 label 清理 | [listener.rs:287-296](../../../tauri/crates/tauri/src/event/listener.rs#L287-L296)、[window.rs:99-111](../../../tauri/crates/tauri/src/manager/window.rs#L99-L111)、[manager/mod.rs:680-707](../../../tauri/crates/tauri/src/manager/mod.rs#L680-L707) |
| 交给 01（命令/IPC） | `CallbackFn` 的分配、`transformCallback` / `runCallback` 回调表、Channel 的大包 fetch 路径与 `Tauri-Channel-Id` header | [core.js:22-48](../../../tauri/crates/tauri/scripts/core.js#L22-L48)、[channel.rs:484-504](../../../tauri/crates/tauri/src/ipc/channel.rs#L484-L504) |
| 上游给我的 | 只有 `webview.eval` 与 `AppManager` 的 webview 表；事件系统不参与 ACL，权限点在 `plugin:event|emit` 命令本身 | [manager/webview.rs:719-725](../../../tauri/crates/tauri/src/manager/webview.rs#L719-L725) |

## 读源码时的坑

**坑 1：`emit` 是"无 filter"，不是"target = All"，所以 `listen` 的可见性在 `emit` 下完全没有体现。**

spec 文档说 `listen` 只监听自己 target 的事件（[event-system-spec.md:31](../../../tauri/crates/tauri/src/event/event-system-spec.md#L31)），文档字符串也说 `listen` 只收本 target、`listen_any` 才嗅探全部。但 `manager.emit` 走的是 `listeners.emit` → `emit_filter(args, None)`（[listener.rs:240-242](../../../tauri/crates/tauri/src/event/listener.rs#L240-L242)），而 `match_any_or_filter(.., None)` 恒为 `true`。结论：**只要发射方用 `emit`（`app.emit` / `window.emit` / `webview.emit` 全一样），任何 target 的 Rust 监听都会收到，包括 `Window{X}` 监听会收到本该属于别的窗口的事件**。`listen` 与 `listen_any` 的差别**只在 `emit_to*` 路径上才可观测**。而且 `Window` 实现了 `Emitter` 却用的是默认方法（[window/mod.rs:2567](../../../tauri/crates/tauri/src/window/mod.rs#L2567)），所以 `window.emit(..)` 是全局广播，不是"发给这个窗口"。

**坑 2：被排队的 `Pending::Emit` 会丢掉 filter，导致 `emit_to` 变成广播。**

`emit_filter` 抢锁失败时只把 `EmitArgs` 塞进队列（[listener.rs:214-216](../../../tauri/crates/tauri/src/event/listener.rs#L214-L216)），而 `Pending::Emit` 这个变体**只有一个字段 `EmitArgs`，没有 filter**（[listener.rs:27](../../../tauri/crates/tauri/src/event/listener.rs#L27)），`flush_pending` 处理它时调的是无过滤的 `self.emit(args)`（[listener.rs:131](../../../tauri/crates/tauri/src/event/listener.rs#L131)）。触发条件是**在事件回调里再发事件**（外层 `emit` 持着 `handlers` 锁执行 callbacks，内层 `emit_to` 必然 `try_lock` 失败）。也就是说嵌套的定向发射会退化成全局广播。这是静态推断，未运行验证，但代码路径是闭合的。

**坑 3：JS 监听对象里的 `target` 是死数据，真正的过滤在 Rust 侧。**

`listen_js_script` 确实把 `target: <serialized>` 写进了 `window[listeners][event][id]`（[mod.rs:184-188](../../../tauri/crates/tauri/src/event/mod.rs#L184-L188)），但真正投递的 `event_initialization_script` 只读 `listener.handlerId`，`unlisten_js_script` 也只读 `handlerId`（[mod.rs:227-243](../../../tauri/crates/tauri/src/event/mod.rs#L227-L243)、[mod.rs:208-225](../../../tauri/crates/tauri/src/event/mod.rs#L208-L225)）。前端拿到的事件对象里也没有 target。**改 JS 侧那个 `target` 不会有任何效果，也不会被前端读到**；过滤权威永远是 `js_event_listeners` 里 `JsHandler.target`。这也解释了为什么 `emit_js` 必须把过滤后的 `ids` 显式传进去。

**坑 4：`has_js_listener` 只认 `Window` / `WebviewWindow`，所以默认 target 的 `listen` 拦不住关窗。**

`WindowEvent::CloseRequested` 里靠 `window.has_js_listener(WINDOW_CLOSE_REQUESTED_EVENT)` 决定 `api.prevent_close()`（[window.rs:177-182](../../../tauri/crates/tauri/src/manager/window.rs#L177-L182)），而这个判断的 filter 只匹配 `Window{label}` 和 `WebviewWindow{label}`（[window.rs:156-163](../../../tauri/crates/tauri/src/manager/window.rs#L156-L163)）。由于 `js_event_listeners` 存的正是注册时的 target，用裸 `listen('tauri://close-requested')`（默认 `Any`）注册的监听**不会**触发 `prevent_close`，尽管它确实能收到事件。想拦关窗必须用 `Window.onCloseRequested` / `getCurrentWindow().listen` 这类绑定了 `Window` target 的封装。

**坑 5：`emit_to_window` / `emit_to_webview` 的 doc 注释有一处和代码不符。**

`Webview::emit_to_webview` 的注释写 "Emits event to `EventTarget::Window` and `EventTarget::WebviewWindow`"（[webview.rs:737](../../../tauri/crates/tauri/src/manager/webview.rs#L737)），但下面 `match` 的分支是 `EventTarget::Webview{..} | EventTarget::WebviewWindow{..}`（[webview.rs:747-752](../../../tauri/crates/tauri/src/manager/webview.rs#L747-L752)）。`Window::emit_to_window` 才是真的 `Window | WebviewWindow`（[window.rs:147-152](../../../tauri/crates/tauri/src/manager/window.rs#L147-L152)）。**以代码为准**：`tauri://drag-*` 这类 webview 事件只到 `Webview` / `WebviewWindow` 监听，`Window::listen` 收不到；而 `tauri://resize` 等到 `Window` / `WebviewWindow`，`Webview::listen` 收不到。

**坑 6：payload 是"字符串化 + 内联进 JS 源码"，`emit_str` 才是省一次序列化的那个。**

`EmitArgs.payload` 是 `String`（[mod.rs:117-122](../../../tauri/crates/tauri/src/event/mod.rs#L117-L122)），`EmitArgs::new` 里做一次 `serde_json::to_string`（[mod.rs:125-132](../../../tauri/crates/tauri/src/event/mod.rs#L125-L132)）。之后 `emit_js_script` 把这段 JSON **原样拼进 JS 源码**当作对象字面量（[mod.rs:194-206](../../../tauri/crates/tauri/src/event/mod.rs#L194-L206)），并且是**每个有监听的 webview 各拼一份**。所以大对象的真实代价不是"序列化两次"，而是：1 次序列化 + N 份源码内联 + N 次 `eval` 编译。**真正的重复序列化陷阱在嵌套 emit**：外层 handler 里再 `emit` 同一个大对象，会重新走一遍 `EmitArgs::new`。想避开就用 `emit_str` / `emit_str_to`（`EmitPayload::Str`，[lib.rs:983-987](../../../tauri/crates/tauri/src/lib.rs#L983-L987)），自备已序列化好的 JSON。

**坑 7：事件名允许空串，也允许中文。**

`is_event_name_valid` 用的是 `c.is_alphanumeric()`（Unicode 版，[event_name.rs:8-12](../../../tauri/crates/tauri/src/event/event_name.rs#L8-L12)），且是 `all()` 语义 —— 空字符串 `"".chars().all(..)` 返回 `true`，所以**空事件名能通过校验**；中文、日文假名同样能过。写 ACL / 做事件名白名单时不要假设"一定是 ASCII 且非空"。

**坑 8：`EventId` 是全局的，不是 per-webview 的。**

`next_event_id` 挂在 `Listeners`（整个 App 一份）上，`AtomicU32` 递增（[listener.rs:92-94](../../../tauri/crates/tauri/src/event/listener.rs#L92-L94)），Rust 监听与 JS 监听**共用**这一条序列。所以 `js_event_listeners` 虽然按 webview label 分域，id 却是全局唯一的；`unlisten_js(event, id)` 干脆遍历**所有** webview 去找这个 id（[listener.rs:261-274](../../../tauri/crates/tauri/src/event/listener.rs#L261-L274)），并不检查来源 label。反过来说，`Pending::Unlisten` / `unlisten(id)` 也是遍历全部 event 名去删（[listener.rs:182-189](../../../tauri/crates/tauri/src/event/listener.rs#L182-L189)），因为 id 不携带事件名 —— 单次 `unlisten` 是 O(事件数 × handler 数)。
