---
doc_id: 11-api-ts
title: JS API 表面（@tauri-apps/api 的 export 面 → IPC 命令名 → Rust 处理函数 → ACL 权限）
owner: api-ts
status: done
confidence: high
generated_at: 2026-12-14
---

# JS API 表面

## 一句话定位

本文是 01 篇的镜像视角：01 看 Rust 怎么收（`plugin:<name>|<cmd>` 的解析、ACL 校验、`Invoke` 构造），本篇看 JS 怎么发——`packages/api/src` 里每个 TS 函数最终 invoke 出哪个字符串命令名、参数怎么被改名、落到哪个 Rust 处理函数、命中的是哪个 ACL 权限标识符。仓库为 Tauri 2.13.1（dev 分支 `f5702eddf`），结论全部来自静态阅读：本机没有 `target/`、cargo/rustc/pnpm 均不在 PATH，**未编译未运行**，行号逐条 `sed -n` 核对。

## 主时序图

以 `getCurrentWindow().setTitle('hi')` 为例，走完 JS → IPC → ACL → Rust 处理函数：

```mermaid
sequenceDiagram
  autonumber
  participant APP as 前端代码
  participant W as Window 实例 (window.ts)
  participant CORE as invoke() (core.ts)
  participant INT as __TAURI_INTERNALS__.invoke (core.js 注入)
  participant RUST as webview/mod.rs on_message
  participant ACL as RuntimeAuthority
  participant PLG as window plugin handler

  APP->>W: setTitle('hi')
  W->>CORE: invoke('plugin:window' + '|' + 'set_title', {label, value})
  CORE->>INT: window.__TAURI_INTERNALS__.invoke(cmd,args,options)
  Note over INT: 注册 success/error 两个 callback,<br/>拿到 callback id 后走 ipc 通道
  INT->>RUST: {cmd, callback, error, payload, options}
  RUST->>ACL: resolve_access("plugin:window" + "|" + "set_title", window, webview, origin)
  ACL-->>RUST: Some(Vec<ResolvedCommand>) 或 None
  Note over RUST: None 时按 debug/release 分别走<br/>resolve_access_message 或 "not allowed by ACL"
  RUST->>PLG: strip_prefix("plugin:") → ("window","set_title")<br/>invoke.message.command = "set_title"
  PLG->>PLG: get_window(window,label)? 再 window.set_title(value)
  PLG-->>INT: resolver.resolve(())
  INT->>CORE: runCallback(callback_id, ...) → Promise resolve
```

## 关键数据结构表

| 结构 | 位置 | 作用 / 关键点 |
| --- | --- | --- |
| `__TAURI_INTERNALS__` | [global.d.ts:24-48](../../../tauri/packages/api/src/global.d.ts#L24-L48) | TS 侧的"内核"契约：`invoke` / `transformCallback` / `unregisterCallback` / `runCallback` / `callbacks` / `convertFileSrc` / `ipc` / `metadata` / `plugins.path`。由 Rust 注入的 `core.js` 实现，`mocks.ts` 可整体替换 |
| `InvokeArgs` | [core.ts:403](../../../tauri/packages/api/src/core.ts#L403) | `Record<string,unknown> \| number[] \| ArrayBuffer \| Uint8Array`。后三种是"裸载荷"，整包以 `application/octet-stream` 发出 |
| `InvokeOptions` | [core.ts:408-426](../../../tauri/packages/api/src/core.ts#L408-L426) | 只有 `headers: HeadersInit`，Rust 侧从 `ipc::Request::headers()` 读 |
| `SERIALIZE_TO_IPC_FN` | [core.ts:59](../../../tauri/packages/api/src/core.ts#L59) | 魔法键 `__TAURI_TO_IPC_KEY__`。对象带这个方法时，IPC 序列化改用它的返回值（不是 `toJSON`），用于 `Size`/`Position`/`Channel` |
| `Channel<T>` | [core.ts:119-221](../../../tauri/packages/api/src/core.ts#L119-L221) | 序号 `index` + `#pendingMessages` 做乱序重排；`toJSON()` 返回 `__CHANNEL__:<id>` |
| `Resource` | [core.ts:557-584](../../../tauri/packages/api/src/core.ts#L557-L584) | 只有 `#rid` 一个字段；`close()` 打 `plugin:resources\|close`；只实现 `Symbol.asyncDispose` |
| `EventTarget` (TS) | [event.ts:39-45](../../../tauri/packages/api/src/event.ts#L39-L45) | 6 个 variant 的 tagged union，`kind` 是标签；与 Rust 的 `EventTarget` 枚举同名同形 |
| `Options.target` | [event.ts:63-71](../../../tauri/packages/api/src/event.ts#L63-L71) | `string \| EventTarget`。传字符串会被改写成 `{kind:'AnyLabel',label}`；**不传则是 `{kind:'Any'}`** |
| `TauriEvent` | [event.ts:91-144](../../../tauri/packages/api/src/event.ts#L91-L144) | 16 个内置事件名常量（`tauri://resize` 等），`Window.on*` 助手的底层名字 |
| `WindowSizeConstraints` | [window.rs:231-233](../../../tauri/crates/tauri-runtime/src/window.rs#L231-L233) | Rust 侧 `#[serde(rename_all = "camelCase")]`，所以 TS 传 `minWidth`/`maxWidth` 能对上 |
| `WebviewRef` | [plugin.rs:14-18](../../../tauri/crates/tauri/src/webview/plugin.rs#L14-L18) | **没有** camelCase 属性，序列化出 `window_label`，与 TS 侧读的 `windowLabel` 不一致（详见坑 2） |
| `Monitor` | [mod.rs:56-64](../../../tauri/crates/tauri/src/window/mod.rs#L56-L64) | 有 `#[serde(rename_all = "camelCase")]`，`scale_factor` 出去是 `scaleFactor`，TS 的 `mapMonitor` 正是按 camelCase 取 |
| `ResourceId` | [mod.rs:64](../../../tauri/crates/tauri/src/resources/mod.rs#L64) | `type ResourceId = u32`，**随机生成**而非自增 |

## 逐步走查

**1. 包结构：12 个模块 + 一个 re-export 门面**

`index.ts` 只做两件事：`import * as X from './X'` 再原样 `export { ... }`（[index.ts:26-52](../../../tauri/packages/api/src/index.ts#L26-L52)），没有任何逻辑，也没有 default export。`menu` 是个门面：`menu.ts` 只 `export * from './menu/*'` 6 个子模块（[menu.ts:26-31](../../../tauri/packages/api/src/menu.ts#L26-L31)），实际实现全在 `src/menu/` 目录下。

行数分布（`wc -l`）：`window.ts` 3219、`webview.ts` 1108、`path.ts` 882、`tray.ts` 669、`core.ts` 623、`dpi.ts` 575、`app.ts` 496、`mocks.ts` 383、`webviewWindow.ts` 328、`event.ts` 312、`image.ts` 243、`global.d.ts` 64、`index.ts` 52、`menu.ts` 31；`menu/` 目录 7 个文件合计 1471 行（`menu.ts` 343、`submenu.ts` 299、`predefinedMenuItem.ts` 231、`iconMenuItem.ts` 217、`base.ts` 169、`menuItem.ts` 126、`checkMenuItem.ts` 86）。注意行数主要来自 JSDoc 而不是逻辑——`window.ts` 里参数拼装通常只有 3~5 行。

模块与 Rust 插件的对应关系（一对一，插件名就是命令名的中缀）：`window` → `crates/tauri/src/window/plugin.rs`（351 行），`webview` → `webview/plugin.rs`（255 行），`path` → `path/plugin.rs`（327 行），`image` → `image/plugin.rs`（88 行），`menu` → `menu/plugin.rs`（1030 行），`tray` → `tray/plugin.rs`（325 行），`app` → `app/plugin.rs`（182 行），`event` → `event/plugin.rs`（82 行），`core` 的 `Resource` → `resources/plugin.rs`（31 行）。三个**没有**对应 Rust 插件的模块：`dpi`（纯前端 DPI 类，通过 `SERIALIZE_TO_IPC_FN` 变成 `{Logical:{...}}`）、`mocks`（测试桩）、`webviewWindow`（纯前端 mixin，见步骤 8）。

**2. `invoke` 只有一层，真正的内核在 `core.js`**

`core.ts` 的 `invoke` 是个一行转发（[core.ts:443-449](../../../tauri/packages/api/src/core.ts#L443-L449)），`convertFileSrc` 同理（[core.ts:495-497](../../../tauri/packages/api/src/core.ts#L495-L497)）。实际实现是 Rust 侧 insert 的初始化脚本：`registerCallback` 用 `crypto.getRandomValues` 分配 id，存进 `callbacks: Map`（[core.js:22-33](../../../tauri/crates/tauri/scripts/core.js#L22-L33)），`invoke` 每次调用注册**成对**的 success/error 两个一次性 callback（[core.js:81-91](../../../tauri/crates/tauri/scripts/core.js#L81-L91)）。这解释了两件事：一次 invoke 消耗两个 callback id；`__TAURI_INTERNALS__.callbacks` 是调试可见的全局 Map。

`metadata` 也是注入的：`currentWindow: { label }` 与 `currentWebview: { label }`（[webview.rs:191-196](../../../tauri/crates/tauri/src/manager/webview.rs#L191-L196)）。所以 `getCurrentWindow()` 就是 `new Window(metadata.currentWindow.label, {skip:true})`（[window.ts:316-320](../../../tauri/packages/api/src/window.ts#L316-L320)），`getCurrentWebview()` 再叠一层（[webview.ts:88-97](../../../tauri/packages/api/src/webview.ts#L88-L97)），`getCurrentWebviewWindow()` 又叠回来（[webviewWindow.ts:55-59](../../../tauri/packages/api/src/webviewWindow.ts#L55-L59)）。三者都靠 `skip:true` 跳过构造函数的 IPC。

**3. `Channel`：`transformCallback` 的第二个用户**

`transformCallback` 直接转发到 internals（[core.ts:69-75](../../../tauri/packages/api/src/core.ts#L69-L75)）。`Channel` 在构造函数里拿一个回调 id 存成 `this.id`，然后靠 `[SERIALIZE_TO_IPC_FN]()` 把整个对象压成字符串 `__CHANNEL__:<id>`（[core.ts:213-220](../../../tauri/packages/api/src/core.ts#L213-L220)）——所以 Channel 作为命令参数过 IPC 时，Rust 收到的其实是一个字符串，不是对象。

乱序重排逻辑：Rust 每发一条带 `{message, index}`，收到的 `index === #nextMessageIndex` 才投递并推进，否则塞进 `#pendingMessages[index]` 等前驱（[core.ts:142-178](../../../tauri/packages/api/src/core.ts#L142-L178)）。`{end:true,index}` 表示 Rust 那边 `Channel` 全部 drop 了，前后端一起 `unregisterCallback`（[core.ts:194-196](../../../tauri/packages/api/src/core.ts#L194-L196)）。

**4. `Resource` 与 rid：随机数，不是计数器**

`Resource` 构造函数就存一个 `#rid`（[core.ts:557-567](../../../tauri/packages/api/src/core.ts#L557-L567)），`close()` 打 `plugin:resources|close`（[core.ts:575-579](../../../tauri/packages/api/src/core.ts#L575-L579)）。rid 本身是 Rust 生成后作为命令返回值传下来的：`add_arc_dyn` 用 `getrandom::fill` 取 4 字节转 u32，撞了再抽一次（[mod.rs:81-86](../../../tauri/crates/tauri/src/resources/mod.rs#L81-L86)、[mod.rs:114-124](../../../tauri/crates/tauri/src/resources/mod.rs#L114-L124)）。**所以 rid 不可预测、不连续、不可排序**——把它当"资源在表里的下标"是错的。

`close` 的处理函数是**三级 fallback**：先查 webview 的 resources table，失败查所属 window 的，再失败查 app 的（[plugin.rs:12-22](../../../tauri/crates/tauri/src/resources/plugin.rs#L12-L22)）。这就是为什么同一个 `close()` 能关掉 `Menu`（存在 webview 表）、`TrayIcon`（存在 app 表）这些不同层级的资源。`Symbol.asyncDispose` 只是转调 `close()`（[core.ts:581-583](../../../tauri/packages/api/src/core.ts#L581-L583)），所以只能 `await using`，不能用同步 `using`。

**5. 命名转换：两套完全不同的规则，别混**

规则 A（**命令名**）：**没有**任何自动转换。命令名由 `generate_handler!` 注册时的 Rust 函数标识符决定，`plugin:<插件名>|<函数名>`；TS 侧是人肉写死的字符串字面量。`plugin` 名单里的命令是 snake_case 的（[build.rs:14-237](../../../tauri/crates/tauri/build.rs#L14-L237)），所以 TS 也在字面量里写 snake_case。

规则 B（**参数名**）：默认 camelCase。`#[command]` 的 `argument_case` 默认是 `ArgumentCase::Camel`（[wrapper.rs:48-52](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L48-L52)），参数 key 经 `key.to_lower_camel_case()` 生成（[wrapper.rs:541-544](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L541-L544)）。所以 Rust 的 `as_template: bool` 在 IPC 里叫 `asTemplate`，`on_left` 叫 `onLeft`，`window_label` 叫 `windowLabel`。

逐条核对（三个例子，全部实读）：

- **`window.setTitle`**：TS 字面量 `'plugin:window|set_title'`，参数 `{label, value}`（[window.ts:1222-1227](../../../tauri/packages/api/src/window.ts#L1222-L1227)）。Rust 侧由 `setter!(set_title, &str)` 宏展开成 `pub async fn set_title(window, label: Option<String>, value: &str)`（[plugin.rs:88](../../../tauri/crates/tauri/src/window/plugin.rs#L88)、宏体 [plugin.rs:32-46](../../../tauri/crates/tauri/src/window/plugin.rs#L32-L46)）。`label`→`label`、`value`→`value`，无改名。命中的是 `value` 而不是 `title`——**TS 方法名 `setTitle`、Rust 方法名 `set_title`、参数名 `value`，三者互不相同**。
- **`tray.setIcon`**：TS 传 `{rid, icon}`（[tray.ts:347-353](../../../tauri/packages/api/src/tray.ts#L347-L353)），Rust `set_icon(app, webview, rid, icon: Option<JsImage>)`（[plugin.rs:128-142](../../../tauri/crates/tauri/src/tray/plugin.rs#L128-L142)）。`rid`/`icon` 同名，但 Rust 多两个注入参数（`AppHandle`、`Webview`）不在 payload 里。注意 `icon` 的类型是 `Option<JsImage>`，`JsImage` 是 `#[serde(untagged)]`（[mod.rs:452-455](../../../tauri/crates/tauri/src/image/mod.rs#L452-L455)），所以前端可以传字符串路径 / 数字 rid / `{rgba,width,height}`，Rust 按形状猜 variant。
- **`event.listen`**：TS 传 `{event, target, handler}`（[event.ts:199-206](../../../tauri/packages/api/src/event.ts#L199-L206)），Rust `listen(webview, event: EventName, target: EventTarget, handler: CallbackFn)`（[plugin.rs:14-23](../../../tauri/crates/tauri/src/event/plugin.rs#L14-L23)）。四个名字全同；`handler` 是 `transformCallback` 返回的数字，Rust 侧类型 `CallbackFn(u32)`。

反例（会踩的坑）：`plugin:window|create` 的 TS payload 是 `options: {...}` 且 `label` 塞在 **options 里**（[window.ts:405-421](../../../tauri/packages/api/src/window.ts#L405-L421)），Rust 签名是 `create(window, options: WindowConfig)`（[plugin.rs:65-70](../../../tauri/crates/tauri/src/window/plugin.rs#L65-L70)）。而 `set_title` 是 `label` 顶层 + `value`。**同一个插件里存在两种 payload 形状**：创建类命令把 `label` 埋进 config 结构，操作类命令把 `label` 提到顶层做"目标选择器"（`get_window` 优先用它去 manager 里换一个别的 window，空/缺省则用当前 window，[plugin.rs:13-21](../../../tauri/crates/tauri/src/window/plugin.rs#L13-L21)）。

**6. 命令名两侧的枚举差异（我逐插件 diff 过）**

把 TS 里所有 `invoke('plugin:X|cmd')` 字面量抽出来和 Rust `generate_handler!` 里的标识符做差集：window 侧 TS 78 个、Rust 79 个，唯一多出的是 `internal_toggle_maximize`（[plugin.rs:348](../../../tauri/crates/tauri/src/window/plugin.rs#L348)），它的调用者不是 `packages/api`，而是 Rust 注入的 `drag.js`——双击 `data-tauri-drag-region` 时直接 `invoke('plugin:window|internal_toggle_maximize')`（[drag.js:103-104](../../../tauri/crates/tauri/src/window/scripts/drag.js#L103-L104)、[drag.js:123-125](../../../tauri/crates/tauri/src/window/scripts/drag.js#L123-L125)）。webview 侧 TS 16 个、Rust 18 个，多出 `print` 和 `internal_toggle_devtools`（[plugin.rs:240-252](../../../tauri/crates/tauri/src/webview/plugin.rs#L240-L252)）——`packages/api` 里**根本没有** `print()` 方法，这两个命令只给 Rust/内部脚本用。其余 event(4)、path(9)、menu(22)、tray(16)、image(5)、app(16)、resources(1) 两侧完全对齐，无缺失。

**7. event：默认 target 是"嗅探器"这条要单独讲清**

`listen(event, handler)` 不给 options 时，target 落成 `{kind:'Any'}`（[event.ts:195-198](../../../tauri/packages/api/src/event.ts#L195-L198)、[event.ts:63-71](../../../tauri/packages/api/src/event.ts#L63-L71)）。Rust 侧的匹配逻辑是 `*target == EventTarget::Any || filter(target)`（[listener.rs:360-365](../../../tauri/crates/tauri/src/event/listener.rs#L360-L365)）——`Any` **短路**，根本不去看 filter。后果：`emit_to('other-window', 'x')` 的 filter 只对 `Window{label:'other-window'}` 这类具体 target 生效，而 `Any` 监听器无论如何都会被投递。也就是说**顶层 `listen('x')` 是全 app 的广播嗅探器，能收到任何窗口/任何 target 的事件**，哪怕那条事件是 `emit_to` 定向发给别人的。

只有类上的封装才绑定具体 target：`Window.listen` 传 `{kind:'Window',label}`（[window.ts:498-511](../../../tauri/packages/api/src/window.ts#L498-L511)），`Webview.listen` 传 `{kind:'Webview',label}`（[webview.ts:331-344](../../../tauri/packages/api/src/webview.ts#L331-L344)），`WebviewWindow.listen` 传 `{kind:'WebviewWindow',label}`（[webviewWindow.ts:203-215](../../../tauri/packages/api/src/webviewWindow.ts#L203-L215)）。所以"只收本窗口事件"必须写成 `getCurrentWindow().listen()`，写顶层 `listen()` 收不到这个保证。这一点与 06 号 agent 已确认的结论一致（06 篇由其实测得出，本文仅做静态复核）。

另一个易忽略项：`Window.listen` / `once` / `emit` / `emitTo` 对 `tauri://created` 和 `tauri://error` 两个"本地事件"走**纯前端**分支，不发 IPC（[window.ts:345](../../../tauri/packages/api/src/window.ts#L345)、[window.ts:610-620](../../../tauri/packages/api/src/window.ts#L610-L620)）。

`emit` 无 target（[event.ts:267-272](../../../tauri/packages/api/src/event.ts#L267-L272)），`emitTo` 传字符串会被包成 `AnyLabel`（[event.ts:294-300](../../../tauri/packages/api/src/event.ts#L294-L300)），而在 Rust 侧 target 是 `Any` 时会直接退化成 `emit`（[mod.rs:662-666](../../../tauri/crates/tauri/src/manager/mod.rs#L662-L666)）。`once` 不是独立命令，它就是 `listen` 加一个"第一次触发先 `_unlisten`"的包装（[event.ts:238-251](../../../tauri/packages/api/src/event.ts#L238-L251)），且 `UnlistenFn` 目前是同步 `() => void`（[event.ts:58-59](../../../tauri/packages/api/src/event.ts#L58-L59)，带 `TODO(v3)`）。

**8. window / webview / webviewWindow：继承关系是运行时打的补丁**

`Window` 与 `Webview` 是两个独立类，各带 `label` + `listeners`（[window.ts:377-380](../../../tauri/packages/api/src/window.ts#L377-L380)、[webview.ts:207-214](../../../tauri/packages/api/src/webview.ts#L207-L214)），webview 额外持有宿主 `window`。`WebviewWindow` 三者都不是——它的 interface 声明 `extends Webview, Window`，但**运行时**靠 `applyMixins(WebviewWindow, [Window, Webview])` 把两个原型上的属性描述符逐个 `defineProperty` 拷过来，且**先到先得**（`name in baseClass.prototype` 就跳过）（[webviewWindow.ts:298](../../../tauri/packages/api/src/webviewWindow.ts#L298)）。顺序是 `[Window, Webview]`，注释明写"window APIs by default"。所以重名方法（如 `listen`、`setBackgroundColor`）走的是 `Window` 的版本，`Webview` 的同名实现被丢——只有 `WebviewWindow` 自己重写过的（`setBackgroundColor`）才是真的。

`WebviewWindow.setBackgroundColor` 是唯一**一个方法打两个命令**的地方，先 window 后 webview，串行 `then`（[webviewWindow.ts:284-294](../../../tauri/packages/api/src/webviewWindow.ts#L284-L294)），因此需要两个权限，且第二个失败时第一个已经生效——不是原子的。

webview 的创建有个隐式门槛：`create_webview` 在没开 `unstable` feature 时是个直接返回 `UnstableFeatureNotSupported` 的桩（[plugin.rs:129-133](../../../tauri/crates/tauri/src/webview/plugin.rs#L129-L133)），真实现要 `#[cfg(feature = "unstable")]`（[plugin.rs:135-162](../../../tauri/crates/tauri/src/webview/plugin.rs#L135-L162)）。而 `create_webview_window`（`WebviewWindow` 用）是稳定的（[plugin.rs:33-41](../../../tauri/crates/tauri/src/webview/plugin.rs#L33-L41)）。TS 文档里 `webview.ts` 的模块注释也这么写。

**9. menu / tray：全是 Resource 句柄 + `kind` 路由**

菜单的每个操作都同时传 `rid` 和 `kind`：`kind` 是 TS 侧的字符串联合 `'MenuItem'|'Predefined'|'Check'|'Icon'|'Submenu'|'Menu'`（[base.ts:20-27](../../../tauri/packages/api/src/menu/base.ts#L20-L27)），Rust 侧 `ItemKind` 反序列化后 `match kind { ItemKind::Menu => ... }` 分流到不同具体类型（[plugin.rs:501-510](../../../tauri/crates/tauri/src/menu/plugin.rs#L501-L510)）。为什么不能只靠 rid：rid 指向的资源类型在 Rust 里是类型擦除的（`Arc<dyn Resource>`），`get::<Menu<R>>(rid)` 需要先知道该 `get` 成什么，`kind` 就是这个类型标签。

`plugin:menu|new` 一个命令建所有 6 种菜单对象，返回 `(ResourceId, MenuId)` 二元组（[base.ts:131-135](../../../tauri/packages/api/src/menu/base.ts#L131-L135)、[plugin.rs:391-398](../../../tauri/crates/tauri/src/menu/plugin.rs#L391-L398)）；TS 侧用 `[rid, kind]` 数组表示"已有对象"（`prepareItem`，[base.ts:56-64](../../../tauri/packages/api/src/menu/base.ts#L56-L64)），这也是为什么 `Menu.remove(item)` 传的是 `item: [item.rid, item.kind]`（[menu.ts:196-200](../../../tauri/packages/api/src/menu/menu.ts#L196-L200)）。

`tray` 的 `TrayIcon extends Resource`（[tray.ts:230-232](../../../tauri/packages/api/src/tray.ts#L230-L232)），但 tray 资源存在 **app** 的 resources table 里（处理函数用的是 `app.resources_table()`，[plugin.rs:128-142](../../../tauri/crates/tauri/src/tray/plugin.rs#L128-L142)），而菜单存在 **webview** 表里——所以 `Resource.close()` 才需要三级 fallback。`TrayIcon.new` 还带一个 `Channel<TrayIconEvent>` 作为 `handler` 参数（[tray.ts:323-326](../../../tauri/packages/api/src/tray.ts#L323-L326)），这是 tray 事件（click/move/enter）的唯一入口，没有走 event 系统。

**10. image / path / app：纯转发与一个"不走 IPC"的特例**

`image` 5 个命令全是 `rid` 的 CRUD，`Image.new/fromBytes/fromPath` 返回 rid 后包装成 `Image` 实例（[image.ts:113-124](../../../tauri/packages/api/src/image.ts#L113-L124)、[image.ts:147-154](../../../tauri/packages/api/src/image.ts#L147-L154)），`transformImage` 把 `string | Image | number` 统一成 `path | rid`（[image.ts:232-241](../../../tauri/packages/api/src/image.ts#L232-L241)）送给 `setIcon` 之类的参数。`from_bytes`/`from_path` 在没开 `image-png`/`image-ico` feature 时是返回静态错误的桩（[plugin.rs:26-31](../../../tauri/crates/tauri/src/image/plugin.rs#L26-L31) 与紧随其后的 `#[cfg(not(...))]` 版本）。

`path` 的 24 个目录函数（`appConfigDir`/`audioDir`/...）全部指向**同一个**命令 `plugin:path|resolve_directory`，差别只在 `directory: BaseDirectory` 的枚举值（[path.ts:167-171](../../../tauri/packages/api/src/path.ts#L167-L171)，枚举 [path.ts:35](../../../tauri/packages/api/src/path.ts#L35)；Rust 侧 `BaseDirectory` 是 `#[repr(u16)]` 的数字枚举，[mod.rs:99-101](../../../tauri/crates/tauri/src/path/mod.rs#L99-L101)）。所以 ACL 上这 24 个函数**共享一个权限** `core:path:allow-resolve-directory`，无法只授权 `homeDir` 而不授权 `audioDir`。

`path.sep()` / `path.delimiter()` 是唯一**不走 IPC** 的公开 API：直接读 `window.__TAURI_INTERNALS__.plugins.path`（[path.ts:727-729](../../../tauri/packages/api/src/path.ts#L727-L729)），这个对象由 path 插件的 `init.js` 模板注入，值是编译期常量（[init.js:5-10](../../../tauri/crates/tauri/src/path/init.js#L5-L10)，Rust 侧取值 [plugin.rs:210-224](../../../tauri/crates/tauri/src/path/plugin.rs#L210-L224)）。

`app.getTauriVersion()` 返回的是编译进 `tauri` crate 的 `CARGO_PKG_VERSION`（[plugin.rs:22-24](../../../tauri/crates/tauri/src/app/plugin.rs#L22-L24) → [lib.rs:251](../../../tauri/crates/tauri/src/lib.rs#L251)），即 Rust 侧版本；`app.getVersion()` 返回的是**用户 app 的**版本（[plugin.rs:13-15](../../../tauri/crates/tauri/src/app/plugin.rs#L13-L15)）。两个"版本"语义完全不同。

**11. ACL：命令名到权限标识符的换算有三步**

第一步，`build.rs` 里有一张 `PLUGINS` 静态表，列每个插件的命令以及"是否进 default 权限集"（[build.rs:14-237](../../../tauri/crates/tauri/build.rs#L14-L237)）；例如 `set_title` / `set_icon` 是 `false`（[build.rs:81](../../../tauri/crates/tauri/build.rs#L81)、[build.rs:119](../../../tauri/crates/tauri/build.rs#L119)），`core:resources` 的 `close` 是 `true`（[build.rs:187](../../../tauri/crates/tauri/build.rs#L187)）。

第二步，权限标识符是 `allow-` + **命令名把 `_` 换成 `-`**（[build.rs:307-316](../../../tauri/crates/tauri-utils/src/acl/build.rs#L307-L316)），所以 `set_title`→`allow-set-title`、`get_all_windows`→`allow-get-all-windows`、`set_webview_size`→`allow-set-webview-size`。**只换下划线，不动大小写**——这点和 `WebviewRef` 的字段名坑正好相反。

第三步，运行时 key 是 `plugin:{插件名}|{命令名}`（[resolved.rs:190-200](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L190-L200)），`core:` 前缀会被剥掉。校验发生在 `on_message` 里：先 `resolve_access(&request.cmd, window_label, webview_label, origin)`（[mod.rs:2203-2211](../../../tauri/crates/tauri/src/webview/mod.rs#L2203-L2211)），再在 `plugin_command.is_some() || has_app_acl_manifest || !is_local` 且 `acl.is_none()` 时拒绝（[mod.rs:2228-2236](../../../tauri/crates/tauri/src/webview/mod.rs#L2228-L2236)）。**注意这个条件**：纯本地、且 app 没定义自己的 ACL manifest 时，非 plugin 的裸命令**不做 ACL 检查**；只要命令带 `plugin:` 前缀就一定要过 ACL。

**12. 版本同步：两个包各走各的 version 流**

`packages/api/package.json` 是 `2.13.0`（[package.json:3](../../../tauri/packages/api/package.json#L3)），`crates/tauri/Cargo.toml` 是 `2.13.1`（[Cargo.toml:3](../../../tauri/crates/tauri/Cargo.toml#L3)）。`.changes/config.json` 里两者是**平级、互不依赖**的独立条目：`@tauri-apps/api` 用 `"manager": "javascript"`、只有 publish 步骤、**没有 `dependencies` 字段**（[config.json:124-144](../../../tauri/.changes/config.json#L124-L144)）；`tauri` 用 `"manager": "rust"`、`dependencies` 里是 5 个 Rust crate，也不含 api（[config.json:190-205](../../../tauri/.changes/config.json#L190-L205)）。

`.changes/README.md` 说明了 covector 的模型：改动文件只标"哪个包 + major/minor/patch"，依赖它的包会被**自动连带 bump**。既然 api 与 tauri 之间没有依赖边，任何一方 bump 都不会带动另一方——`2.13.0` 与 `2.13.1` 的差就是"tauri 在 api 最后一次发版之后又修了一个 bug"（`crates/tauri/CHANGELOG.md` 的 2.13.1 段落列了 7 条 bug fix，全是 Rust 侧），api 没跟着发版。所以**不要用版本号相等来判断 API 与运行时版本匹配**：`api@2.13.0` 配 `tauri@2.13.1` 是正常的，判断运行时版本应当读 `getTauriVersion()`。仓库里也存在两处版本流各自发标签的历史痕迹（`api-v*` 与 `tauri-v*` 两套 tag）。

**13. mocks.ts：把 `__TAURI_INTERNALS__` 整体换掉**

`mockInternals()` 只保证 `window.__TAURI_INTERNALS__` 与 `__TAURI_EVENT_PLUGIN_INTERNALS__` 两个对象存在（[mocks.ts:47-52](../../../tauri/packages/api/src/mocks.ts#L47-L52)），不填内容。`mockIPC(cb, {shouldMockEvents})` 才是主力：它替换 `invoke` / `transformCallback` / `unregisterCallback` / `runCallback` / `callbacks` 五个字段（[mocks.ts:242-248](../../../tauri/packages/api/src/mocks.ts#L242-L248)），id 分配用 `crypto.getRandomValues`——与 `core.js` 的真实实现同构。

关键分支：只有 `options.shouldMockEvents` 为真、且命令以 `plugin:event|` 开头时，才由内置的假事件表接管（[mocks.ts:199-204](../../../tauri/packages/api/src/mocks.ts#L199-L204)、[mocks.ts:150-165](../../../tauri/packages/api/src/mocks.ts#L150-L165)），否则一律转发给用户回调。**`emitTo` 不被 mock 支持**（[mocks.ts:140](../../../tauri/packages/api/src/mocks.ts#L140) 明写），而且假事件表只按 `event` 名字索引，**完全没有 target 概念**——所以 mock 环境下事件的 target 语义等于不存在，用它测不出本文步骤 7 那类 target 相关的行为。

`mockWindows` 只造 `metadata`（[mocks.ts:290-299](../../../tauri/packages/api/src/mocks.ts#L290-L299)），且注意它造的 `currentWebview` **带了 `windowLabel`**（`{windowLabel: current, label: current}`），而 Rust 真注入的 `currentWebview` 只有 `{label}`（[webview.rs:191-196](../../../tauri/crates/tauri/src/manager/webview.rs#L191-L196)）——mock 比真实实现"更宽"，这会让按 mock 写的代码在真机上少读一个字段而不报错。`mockConvertFileSrc` 只伪造 URL 形状（[mocks.ts:319-330](../../../tauri/packages/api/src/mocks.ts#L319-L330)），不碰文件系统。`clearMocks` 逐字段 `delete` 回去（[mocks.ts:358-376](../../../tauri/packages/api/src/mocks.ts#L358-L376)）。

**14. e2e：真窗口 + WebDriver，11 个 spec / 56 个用例**

`packages/api-e2e` 用 WebdriverIO 驱动 `examples/api` 这个真实 app：WebDriver 端点是 `127.0.0.1:4444`，capability 里 `'tauri:options': { application }`（[wdio.conf.ts:37-50](../../../tauri/packages/api-e2e/wdio.conf.ts#L37-L50)），`maxInstances: 1`（驱动只能对单个 app 实例说话，必须串行）。`beforeSession` 里起一个 `pnpm exec tauri-driver` 进程（[wdio.conf.ts:146-176](../../../tauri/packages/api-e2e/wdio.conf.ts#L146-L176)），所以**每个 spec 文件 = 一个新的 tauri-driver = 一个新的 app 实例**，模块之间天然隔离。

spec 清单与规模：`app`(6) / `core`(8) / `dpi`(6) / `event`(5) / `image`(1) / `menu`(4) / `path`(4) / `tray`(1) / `webview`(4) / `webviewWindow`(2) / `window`(15)，合计 56 个用例（`grep -cE "^\s+(it|itWm|itDesktop|itOn)\("`）。覆盖密度极不均匀：`window` 15 个，而 `tray` / `image` 各只有 1 个（tray 只测了 create/getById/removeById 这一条生命周期，`setIcon`、`setTooltip` 等一个都没测）。`menu` 与 `tray` 带 `{desktopOnly:true}`，在移动端整组 skip（`describeApi`，[index.ts:182-206](../../../tauri/packages/api-e2e/test/helpers/index.ts#L182-L206)）。

用例分四档闸门：`it`（无条件）、`itDesktop`（移动端 skip，[index.ts:227-234](../../../tauri/packages/api-e2e/test/helpers/index.ts#L227-L234)）、`itWm`（依赖真窗口管理器，`E2E_SKIP_WM` 或移动端 skip，[index.ts:240-246](../../../tauri/packages/api-e2e/test/helpers/index.ts#L240-L246)）、`itOn('android'|'ios')`。window spec 里 6 个 `itWm`（minimize/maximize/fullscreen/setPosition/hide-show 等）在无窗口管理器的环境里必然被跳过——**这意味着 CI 不跑 WM 相关的断言时，"通过这些测试"不代表窗口行为正确**。

spec 函数不能 `eval`：所有代码通过 `tauri(fn, ...args)` 序列化后由 driver 自己的（CSP 豁免的）脚本注入执行，`fn` 被 `Function.prototype.toString` 变成字符串，因此**不能闭包捕获**任何 spec 模块里的变量（[index.ts:44-60](../../../tauri/packages/api-e2e/test/helpers/index.ts#L44-L60)）。返回值必须是 JSON 可序列化的。

为什么不能在随便一台机器上跑：① 需要 `packages/api/dist` 与本地 CLI 先构建好，`onPrepare` 第一步就检查 `dist/index.js` 是否存在，缺了直接抛（[wdio.conf.ts:60-69](../../../tauri/packages/api-e2e/wdio.conf.ts#L60-L69)）；② 默认每次跑都要 `tauri build --debug` 重编 app，且 macOS 必须 `--bundles app`、其它平台 `--no-bundle`（[wdio.conf.ts:71-107](../../../tauri/packages/api-e2e/wdio.conf.ts#L71-L107)）；③ 每个平台要各自的原生 driver——Linux 要 `WebKitWebDriver`、Windows 要匹配版本且**非管理员**运行 `msedgedriver.exe`、macOS 要 `CN_API_KEY`；④ 默认构建用的是 `tauri.e2e.conf.json` 覆盖配置，打开 `automation` feature 并**关掉 `removeUnusedCommands`**（否则插件通过运行时 capability 注册的 `resolve` 命令会被裁掉，macOS 的 webdriver 就断了）；⑤ `before` 钩子要轮询等 `window.__TAURI__` 出现（最长 30s），冷启动 WebView2 会先显示 `about:blank`（[wdio.conf.ts:183-190](../../../tauri/packages/api-e2e/wdio.conf.ts#L183-L190)）。结论：需要 GUI 会话 + 平台原生 WebDriver + 能编译 Rust，纯 headless 容器里跑不起来。

**15. `bundle.global.js` 是构建产物，不是源**

`crates/tauri/scripts/bundle.global.js` 是 `packages/api` 的 rollup 第 4 个输出：`format:'iife'`、`name:'__TAURI_IIFE__'`、footer `window.__TAURI__ = __TAURI_IIFE__`，直接写进 Rust 仓库（[rollup.config.ts:62-69](../../../tauri/packages/api/rollup.config.ts#L62-L69)），再由 `build.rs` 注册成全局 API 脚本（[build.rs:361-364](../../../tauri/crates/tauri/build.rs#L361-L364)）。这就是 `withGlobalTauri: true` 时 `window.__TAURI__` 的来源。**改 TS 源码不会自动改这个文件**，要 `pnpm build:api`。

## 硬产物：TS 公开 API → Rust 命令名 → Rust 处理函数 → ACL 权限

命令名一列是 TS 源码里的字符串字面量原文（无任何自动转换）；处理函数列指向 `#[command]` 的 Rust 定义 + `generate_handler!` 里的注册行；权限列指向自动生成文档里的标识符所在行。

| # | TS 公开 API | TS → 命令名 | Rust 处理函数（定义 / 注册） | ACL 权限标识符 |
| --- | --- | --- | --- | --- |
| 1 | `Window.setTitle` [window.ts:1222-1227](../../../tauri/packages/api/src/window.ts#L1222-L1227) | `plugin:window\|set_title` | [plugin.rs:88](../../../tauri/crates/tauri/src/window/plugin.rs#L88) / [plugin.rs:281](../../../tauri/crates/tauri/src/window/plugin.rs#L281) | `core:window:allow-set-title` [reference.md:1816](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L1816) |
| 2 | `Window.title` [window.ts:894-898](../../../tauri/packages/api/src/window.ts#L894-L898) | `plugin:window\|title` | [plugin.rs:80](../../../tauri/crates/tauri/src/window/plugin.rs#L80) / [plugin.rs:273](../../../tauri/crates/tauri/src/window/plugin.rs#L273) | `core:window:allow-title` [reference.md:1998](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L1998) |
| 3 | `getAllWindows` [window.ts:331-344](../../../tauri/packages/api/src/window.ts#L331-L344) | `plugin:window\|get_all_windows` | [plugin.rs:61-63](../../../tauri/crates/tauri/src/window/plugin.rs#L61-L63) / [plugin.rs:263](../../../tauri/crates/tauri/src/window/plugin.rs#L263) | `core:window:allow-get-all-windows` [reference.md:256](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L256) |
| 4 | `Window.setSize` [window.ts:1595-1600](../../../tauri/packages/api/src/window.ts#L1595-L1600) | `plugin:window\|set_size` | [plugin.rs:94](../../../tauri/crates/tauri/src/window/plugin.rs#L94) / [plugin.rs:287](../../../tauri/crates/tauri/src/window/plugin.rs#L287) | `core:window:allow-set-size` [reference.md:1712](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L1712) |
| 5 | `Window.setIcon` [window.ts:1848-1853](../../../tauri/packages/api/src/window.ts#L1848-L1853) | `plugin:window\|set_icon` | [plugin.rs:193-203](../../../tauri/crates/tauri/src/window/plugin.rs#L193-L203) / [plugin.rs:344](../../../tauri/crates/tauri/src/window/plugin.rs#L344) | `core:window:allow-set-icon` [reference.md:1400](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L1400) |
| 6 | `listen`（顶层） [event.ts:190-206](../../../tauri/packages/api/src/event.ts#L190-L206) | `plugin:event\|listen` | [plugin.rs:14-23](../../../tauri/crates/tauri/src/event/plugin.rs#L14-L23) / [plugin.rs:71-74](../../../tauri/crates/tauri/src/event/plugin.rs#L71-L74) | `core:event:allow-listen` [reference.md:76](../../../tauri/crates/tauri/permissions/event/autogenerated/reference.md#L76) |
| 7 | `emitTo` [event.ts:289-301](../../../tauri/packages/api/src/event.ts#L289-L301) | `plugin:event\|emit_to` | [plugin.rs:43-50](../../../tauri/crates/tauri/src/event/plugin.rs#L43-L50) / [plugin.rs:71-74](../../../tauri/crates/tauri/src/event/plugin.rs#L71-L74) | `core:event:allow-emit-to` [reference.md:50](../../../tauri/crates/tauri/permissions/event/autogenerated/reference.md#L50) |
| 8 | `Webview.setSize` [webview.ts:538-543](../../../tauri/packages/api/src/webview.ts#L538-L543) | `plugin:webview\|set_webview_size` | [plugin.rs:115](../../../tauri/crates/tauri/src/webview/plugin.rs#L115) / [plugin.rs:240](../../../tauri/crates/tauri/src/webview/plugin.rs#L240) | `core:webview:allow-set-webview-size` [reference.md:310](../../../tauri/crates/tauri/permissions/webview/autogenerated/reference.md#L310) |
| 9 | `Webview.reparent` [webview.ts:682-687](../../../tauri/packages/api/src/webview.ts#L682-L687) | `plugin:webview\|reparent` | [plugin.rs:166-177](../../../tauri/crates/tauri/src/webview/plugin.rs#L166-L177) / [plugin.rs:250](../../../tauri/crates/tauri/src/webview/plugin.rs#L250) | `core:webview:allow-reparent` [reference.md:180](../../../tauri/crates/tauri/permissions/webview/autogenerated/reference.md#L180) |
| 10 | `Menu.append` [menu.ts:117-135](../../../tauri/packages/api/src/menu/menu.ts#L117-L135) | `plugin:menu\|append` | [plugin.rs:501-510](../../../tauri/crates/tauri/src/menu/plugin.rs#L501-L510) / [plugin.rs:952](../../../tauri/crates/tauri/src/menu/plugin.rs#L952) | `core:menu:allow-append` [reference.md:42](../../../tauri/crates/tauri/permissions/menu/autogenerated/reference.md#L42) |
| 11 | `Menu.default` [menu.ts:105-108](../../../tauri/packages/api/src/menu/menu.ts#L105-L108) | `plugin:menu\|create_default` | [plugin.rs:731-740](../../../tauri/crates/tauri/src/menu/plugin.rs#L731-L740) / [plugin.rs:960](../../../tauri/crates/tauri/src/menu/plugin.rs#L960) | `core:menu:allow-create-default` [reference.md:68](../../../tauri/crates/tauri/permissions/menu/autogenerated/reference.md#L68) |
| 12 | `IconMenuItem.setIcon` [iconMenuItem.ts:210-215](../../../tauri/packages/api/src/menu/iconMenuItem.ts#L210-L215) | `plugin:menu\|set_icon` | [plugin.rs:895-900](../../../tauri/crates/tauri/src/menu/plugin.rs#L895-L900) / [plugin.rs:972](../../../tauri/crates/tauri/src/menu/plugin.rs#L972) | `core:menu:allow-set-icon` [reference.md:536](../../../tauri/crates/tauri/permissions/menu/autogenerated/reference.md#L536) |
| 13 | `TrayIcon.new` [tray.ts:323-326](../../../tauri/packages/api/src/tray.ts#L323-L326) | `plugin:tray\|new` | [plugin.rs:43-47](../../../tauri/crates/tauri/src/tray/plugin.rs#L43-L47) / [plugin.rs:306](../../../tauri/crates/tauri/src/tray/plugin.rs#L306) | `core:tray:allow-new` [reference.md:62](../../../tauri/crates/tauri/permissions/tray/autogenerated/reference.md#L62) |
| 14 | `TrayIcon.setIcon` [tray.ts:347-353](../../../tauri/packages/api/src/tray.ts#L347-L353) | `plugin:tray\|set_icon` | [plugin.rs:128-142](../../../tauri/crates/tauri/src/tray/plugin.rs#L128-L142) / [plugin.rs:309](../../../tauri/crates/tauri/src/tray/plugin.rs#L309) | `core:tray:allow-set-icon` [reference.md:114](../../../tauri/crates/tauri/permissions/tray/autogenerated/reference.md#L114) |
| 15 | `TrayIcon.setTitle` [tray.ts:438-440](../../../tauri/packages/api/src/tray.ts#L438-L440) | `plugin:tray\|set_title` | [plugin.rs:184-192](../../../tauri/crates/tauri/src/tray/plugin.rs#L184-L192) / [plugin.rs:312](../../../tauri/crates/tauri/src/tray/plugin.rs#L312) | `core:tray:allow-set-title` [reference.md:348](../../../tauri/crates/tauri/permissions/tray/autogenerated/reference.md#L348) |
| 16 | `TrayIcon.setIconAsTemplate` [tray.ts:523-528](../../../tauri/packages/api/src/tray.ts#L523-L528) | `plugin:tray\|set_icon_as_template` | [plugin.rs:261-270](../../../tauri/crates/tauri/src/tray/plugin.rs#L261-L270) / [plugin.rs:321](../../../tauri/crates/tauri/src/tray/plugin.rs#L321) | `core:tray:allow-set-icon-as-template` [reference.md:140](../../../tauri/crates/tauri/permissions/tray/autogenerated/reference.md#L140) |
| 17 | `join` [path.ts:782-784](../../../tauri/packages/api/src/path.ts#L782-L784) | `plugin:path\|join` | [plugin.rs:145-148](../../../tauri/crates/tauri/src/path/plugin.rs#L145-L148) / [plugin.rs:236](../../../tauri/crates/tauri/src/path/plugin.rs#L236) | `core:path:allow-join` [reference.md:133](../../../tauri/crates/tauri/permissions/path/autogenerated/reference.md#L133) |
| 18 | `appConfigDir` 等 24 个目录函数 [path.ts:167-171](../../../tauri/packages/api/src/path.ts#L167-L171) | `plugin:path\|resolve_directory` | [plugin.rs:87-95](../../../tauri/crates/tauri/src/path/plugin.rs#L87-L95) / [plugin.rs:232](../../../tauri/crates/tauri/src/path/plugin.rs#L232) | `core:path:allow-resolve-directory` [reference.md:211](../../../tauri/crates/tauri/permissions/path/autogenerated/reference.md#L211) |
| 19 | `Image.fromBytes` [image.ts:147-154](../../../tauri/packages/api/src/image.ts#L147-L154) | `plugin:image\|from_bytes` | [plugin.rs:26-31](../../../tauri/crates/tauri/src/image/plugin.rs#L26-L31) / [plugin.rs:85](../../../tauri/crates/tauri/src/image/plugin.rs#L85) | `core:image:allow-from-bytes` [reference.md:25](../../../tauri/crates/tauri/permissions/image/autogenerated/reference.md#L25) |
| 20 | `Resource.close` [core.ts:575-579](../../../tauri/packages/api/src/core.ts#L575-L579) | `plugin:resources\|close` | [plugin.rs:12-22](../../../tauri/crates/tauri/src/resources/plugin.rs#L12-L22) / [plugin.rs:28](../../../tauri/crates/tauri/src/resources/plugin.rs#L28) | `core:resources:allow-close` [reference.md:21](../../../tauri/crates/tauri/permissions/resources/autogenerated/reference.md#L21) |
| 21 | `getVersion` [app.ts:94](../../../tauri/packages/api/src/app.ts#L94) | `plugin:app\|version` | [plugin.rs:13-15](../../../tauri/crates/tauri/src/app/plugin.rs#L13-L15) / [plugin.rs:153](../../../tauri/crates/tauri/src/app/plugin.rs#L153) | `core:app:allow-version` [reference.md:470](../../../tauri/crates/tauri/permissions/app/autogenerated/reference.md#L470) |

**四段核对（任务要求的三个抽样，逐段给行号）**

- `window.setTitle('x')` → `"plugin:window|set_title"`（[window.ts:1223](../../../tauri/packages/api/src/window.ts#L1223)）→ `setter!(set_title, &str)` 展开的 `commands::set_title`（[plugin.rs:88](../../../tauri/crates/tauri/src/window/plugin.rs#L88)），经 `crate::generate_handler!` 以 `commands::set_title` 注册（[plugin.rs:281](../../../tauri/crates/tauri/src/window/plugin.rs#L281)）→ ACL `core:window:allow-set-title`（[reference.md:1816](../../../tauri/crates/tauri/permissions/window/autogenerated/reference.md#L1816)）；`build.rs` 里标 `false`，即**不在** `core:window:default` 内（[build.rs:81](../../../tauri/crates/tauri/build.rs#L81)）。
- `event.listen('x', cb)` → `"plugin:event|listen"`（[event.ts:199](../../../tauri/packages/api/src/event.ts#L199)）→ `async fn listen(webview, event, target, handler)`（[plugin.rs:14-23](../../../tauri/crates/tauri/src/event/plugin.rs#L14-L23)），注册在 [plugin.rs:71-74](../../../tauri/crates/tauri/src/event/plugin.rs#L71-L74) → ACL `core:event:allow-listen`（[reference.md:76](../../../tauri/crates/tauri/permissions/event/autogenerated/reference.md#L76)）；`build.rs` 标 `true`，**在** default 内（[build.rs:35](../../../tauri/crates/tauri/build.rs#L35)）。
- `tray.setIcon(img)` → `"plugin:tray|set_icon"`（[tray.ts:352](../../../tauri/packages/api/src/tray.ts#L352)）→ `fn set_icon(app, webview, rid, icon: Option<JsImage>)`（[plugin.rs:128-142](../../../tauri/crates/tauri/src/tray/plugin.rs#L128-L142)），注册在 [plugin.rs:309](../../../tauri/crates/tauri/src/tray/plugin.rs#L309) → ACL `core:tray:allow-set-icon`（[reference.md:114](../../../tauri/crates/tauri/permissions/tray/autogenerated/reference.md#L114)）；`build.rs` 标 `true`（[build.rs:221](../../../tauri/crates/tauri/build.rs#L221)）。

## handoff

| 方向 | 内容 | 对应符号 |
| --- | --- | --- |
| 交给 01（ACL 校验） | 上表 21 行「命令名 → 处理函数 → 权限标识符」可直接作为 ACL 校验的对照基线。要点：权限标识符 = `allow-` + 命令名下划线转连字符（**不动大小写**）；运行时 key 是 `plugin:{plugin}\|{cmd}`；`core:` 前缀在校验前被剥掉；纯本地且 app 无 ACL manifest 时裸命令不校验 | [build.rs:307-316](../../../tauri/crates/tauri-utils/src/acl/build.rs#L307-L316)、[resolved.rs:190-200](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L190-L200)、[mod.rs:2228-2236](../../../tauri/crates/tauri/src/webview/mod.rs#L2228-L2236) |
| 交给 07（插件命令） | `plugin:` 前缀的解析只有一处：`strip_prefix("plugin:")` + `split('|')`，缺 `\|` 时 command 为空串并继续走下去；plugin 名找不到就 `Command {cmd} not found`。移动端还会把命令名再转成 lowerCamelCase 交给原生插件——**同一份 TS 命令名在桌面与移动端被解释成两种名字** | [mod.rs:2220-2226](../../../tauri/crates/tauri/src/webview/mod.rs#L2220-L2226)、[mod.rs:2296-2306](../../../tauri/crates/tauri/src/webview/mod.rs#L2296-L2306) |
| 交给 08（menu/tray） | `menu` 的 `kind` 是必需的运行时类型标签（rid 已类型擦除）；traits 层面 6 种 item 共用一个 `new` 与共用 `text`/`set_text`/`is_enabled` 等命令 | [base.ts:20-27](../../../tauri/packages/api/src/menu/base.ts#L20-L27)、[plugin.rs:391-398](../../../tauri/crates/tauri/src/menu/plugin.rs#L391-L398) |
| 交给 06（事件/Channel） | TS 侧默认 target `{kind:'Any'}` 的短路语义已在此确认；mock 环境没有 target 概念，无法复现 | [listener.rs:360-365](../../../tauri/crates/tauri/src/event/listener.rs#L360-L365)、[mocks.ts:199-204](../../../tauri/packages/api/src/mocks.ts#L199-L204) |
| 上游给我的 | 只有 `packages/api/src`、`packages/api-e2e` 与各 `plugin.rs` 的注册表；命令派发与 ACL 判定的内部细节属于 01，本文只引用其入口 | [mod.rs:2203-2211](../../../tauri/crates/tauri/src/webview/mod.rs#L2203-L2211) |

## 读源码时的坑

**坑 1：命令名与人肉字面量——`setTitle` → `set_title` 之间没有任何机器保证。**

`#[command]` 的自动改名只作用于**参数名**（`ArgumentCase::Camel` → `to_lower_camel_case()`，[wrapper.rs:541-544](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L541-L544)），命令名原样取自 Rust 函数标识符。TS 侧 `'plugin:window|set_title'` 是手写字符串（[window.ts:1223](../../../tauri/packages/api/src/window.ts#L1223)）。所以在 Rust 侧把 `set_title` 重命名（哪怕只是改大小写）不会让任何 TS 编译失败，只会在运行时变成 `Command setTitle not found`。这就是与 01 篇 H4 假设对不上的根因：**"命令名可从方法名推导"是错的**，只能靠 `generate_handler!` 注册表反查。我的 diff 结果显示两侧目前严格对齐（window 78/79、webview 16/18、其余完全相等），但这是人工维护出来的巧合，不是机制保证。

**坑 2：`getAllWebviews` 的 `windowLabel` 字段实际是 `undefined`。**

Rust `WebviewRef { window_label, label }` 没有 `#[serde(rename_all = "camelCase")]`（[plugin.rs:14-18](../../../tauri/crates/tauri/src/webview/plugin.rs#L14-L18)），序列化出去是 `window_label`；TS 声明并读取的是 `w.windowLabel`（[webview.ts:108](../../../tauri/packages/api/src/webview.ts#L108)、[webview.ts:114](../../../tauri/packages/api/src/webview.ts#L114)）。而同一仓库里的 `Monitor` **有** camelCase 属性（[mod.rs:56-64](../../../tauri/crates/tauri/src/window/mod.rs#L56-L64)）并把 `scale_factor` 送成 `scaleFactor`。同一插件包里 camelCase 约定不一致，TS 声明层用 `invoke<Array<{windowLabel:...}>>` 硬写了期望形状，把不一致藏进了类型断言——编译器不会报错，运行时 `new Window(undefined)` 只在多 webview 场景暴露。对照 `mocks.ts` 造的 `currentWebview` 反而带了 `windowLabel`（[mocks.ts:295-298](../../../tauri/packages/api/src/mocks.ts#L295-L298)），比 Rust 真实注入的 `{label}`（[webview.rs:191-196](../../../tauri/crates/tauri/src/manager/webview.rs#L191-L196)）更宽，进一步掩盖了这个问题。

**坑 3：默认 target `Any` 在 Rust 侧是短路，不是"匹配所有"。**

直觉上 `Any` 应该理解为"我能匹配任何 target"，实际实现是 `*target == EventTarget::Any || filter(target)`（[listener.rs:360-365](../../../tauri/crates/tauri/src/event/listener.rs#L360-L365)）——先看**监听器自己的** target 是不是 Any，是就直接返回 true，**根本不调用 filter**。所以 `emit_to(定向)` 的 filter 对 Any 监听器完全失效：顶层 `listen('x')` 会收到本来"发给别的窗口"的事件。这意味着"用 `emitTo` 做窗口间隔离"这件事在存在任何顶层 `listen` 的情况下不成立。另外 `emitTo` 的 target 是 `Any` 时会退化成全局 `emit`（[mod.rs:662-666](../../../tauri/crates/tauri/src/manager/mod.rs#L662-L666)），所以"定向广播"和"广播"在 target 为 Any 时是同一条路径。

**坑 4：rid 是随机 u32，而且资源的归属层次不统一。**

`new_random_rid()` 用 `getrandom` 抽 4 字节（[mod.rs:81-86](../../../tauri/crates/tauri/src/resources/mod.rs#L81-L86)），碰撞就重抽（[mod.rs:114-124](../../../tauri/crates/tauri/src/resources/mod.rs#L114-L124)）。所以 rid 既不从 1 开始也不连续，日志里看到一个 `rid=3847291056` 是正常的，别当成数组越界或内存地址。更麻烦的是归属：菜单资源存在 **webview** 的 table（`webview.resources_table()`，[plugin.rs:398-400](../../../tauri/crates/tauri/src/menu/plugin.rs#L398-L400)），tray 资源存在 **app** 的 table（`app.resources_table()`，[plugin.rs:134-135](../../../tauri/crates/tauri/src/tray/plugin.rs#L134-L135)），image 又回到 **webview** 的 table（[plugin.rs:28-30](../../../tauri/crates/tauri/src/image/plugin.rs#L28-L30)）。`Resource.close()` 之所以能统一，是因为 Rust 侧做了 webview → window → app 三级 fallback（[plugin.rs:12-22](../../../tauri/crates/tauri/src/resources/plugin.rs#L12-L22)）；如果自己按"资源一定在 app 表里"写代码，菜单会 `BadResourceId`。

**坑 5：`window.ts` 里一个方法不等于一个命令，也不等于一个权限。**

`setSizeConstraints` 在 TS 侧把 4 个数字包成 `{minWidth,minHeight,maxWidth,maxHeight}` 且每项再包一层 `{Logical: n}` 或 `null`（[window.ts:1664-1680](../../../tauri/packages/api/src/window.ts#L1664-L1680)），Rust 侧收 `WindowSizeConstraints { min_width: Option<PixelUnit>, ... }`（[window.rs:233-250](../../../tauri/crates/tauri-runtime/src/window.rs#L233-L250)）——三层名字（TS 参数名 / 序列化字段名 / Rust 字段名）恰好都对得上，靠的是 serde camelCase 加 `PixelUnit` 的枚举形状。反过来 `setBackgroundColor` 在 `WebviewWindow` 上打**两个**命令两个权限（[webviewWindow.ts:284-294](../../../tauri/packages/api/src/webviewWindow.ts#L284-L294)），`clearEffects` 和 `setEffects` 打的是**同一个** `plugin:window|set_effects`，只靠 `value: null` 区分（[window.ts:1513-1517](../../../tauri/packages/api/src/window.ts#L1513-L1517)）。所以"一个方法一个权限"的对应关系不成立，做权限最小化时必须按命令而不是按方法。

**坑 6：`packages/api` 的版本号不能用来判断运行时版本。**

`api@2.13.0` 与 `tauri@2.13.1` 是两个独立的 covector 版本流，配置文件里互不依赖（[config.json:124-144](../../../tauri/.changes/config.json#L124-L144) vs [config.json:190-205](../../../tauri/.changes/config.json#L190-L205)），所以两者版本号不同是**正常状态**而非发版事故。真实运行时版本只能问 `getTauriVersion()`，它返回编译进 crate 的 `CARGO_PKG_VERSION`（[plugin.rs:22-24](../../../tauri/crates/tauri/src/app/plugin.rs#L22-L24)、[lib.rs:251](../../../tauri/crates/tauri/src/lib.rs#L251)）。
