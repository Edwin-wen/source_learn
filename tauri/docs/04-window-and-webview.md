---
doc_id: 04-window-webview
title: Window / Webview / WebviewWindow —— 三者关系、创建流程与 builder 设计
owner: window-webview
status: done
confidence: high
generated_at: 2026-12-14
---

## 一句话定位

Tauri v2 用一个 `WebviewWindowBuilder` 同时驱动两条彼此独立的创建链：`WindowBuilder` 走 tao 层造原生窗口，`WebviewBuilder` 走 wry 层造 web 内容；两者在 `PendingWindow.webview` 这一个字段上交汇，由 runtime 在一次主线程任务里先建窗口、再建 webview，最后回到 `AppManager` 的两张 label 注册表里各登记一次。

## 主时序图

以 `WebviewWindowBuilder::new(app, "main", url).build()` 为例，`unstable` 关闭（默认形态）。
非主线程调用时，`Context::create_window` 会阻塞式地把整个过程搬进事件循环线程
[wry/lib.rs:269-279](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L269-L279)。

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户代码 (setup/command)
    participant WWB as WebviewWindowBuilder
    participant WB as WebviewBuilder
    participant WBD as WindowBuilder
    participant AM as AppManager
    participant RT as Wry Runtime
    participant EventLoop as 事件循环线程 (tao + wry)

    U->>WWB: new(mgr, "main", url)
    WWB->>WBD: WindowBuilder::new(mgr, "main")
    WWB->>WB: WebviewBuilder::new("main", url)
    U->>WWB: .on_page_load(...) / .on_navigation(...)
    WWB->>WB: 转发到 webview_builder

    U->>WWB: build()
    WWB->>WBD: with_webview(webview_builder)
    WBD->>WB: into_pending_webview(&mgr, window_label)
    WB->>AM: WebviewManager::prepare_webview
    Note over AM: 查 webview label 唯一 / 解析 URL<br/>注入 IPC 脚本 / 包装 on_page_load 等回调
    AM-->>WBD: PendingWebview
    WBD->>AM: WindowManager::prepare_window
    Note over AM: 查 window label 唯一 / 补默认图标
    AM-->>WBD: PendingWindow{ label, window_builder, webview }

    WBD->>RT: create_window(PendingWindow, menu_handler)
    RT->>EventLoop: Message::TaskWithEventLoop (调用线程阻塞等待)
    EventLoop->>EventLoop: tao: window_builder.build(event_loop)
    EventLoop->>EventLoop: 菜单回调 after_window_creation
    EventLoop->>EventLoop: create_webview(WindowContent, &window, pending)
    Note over EventLoop: 逐个 with_* 把 pending 的 handler<br/>挂到 wry WebViewBuilder，再 build 并加载 URL
    EventLoop-->>RT: WindowWrapper{ inner, webviews, listeners }
    RT-->>WBD: DetachedWindow{ label, dispatcher, webview: Some(..) }

    WBD->>AM: WindowManager::attach_window → 注册 window
    WBD->>AM: WebviewManager::attach_webview → 注册 webview
    Note over AM: 此刻 get_webview(label) 才有效
    AM-->>U: WebviewWindow{ window, webview }
```

## 关键数据结构表

| 类型 | 位置 | 角色 | 关键字段 |
| --- | --- | --- | --- |
| `WebviewWindow<R>` | [webview_window.rs:1615-1618](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1615-L1618) | 稳定的对外合体句柄 | `window: Window<R>`、`webview: Webview<R>` 直接内嵌两份 |
| `WebviewWindowBuilder<'a, R, M>` | [webview_window.rs:48-51](../../../tauri/crates/tauri/src/webview/webview_window.rs#L48-L51) | 合体 builder，本身不存字段值 | `window_builder`、`webview_builder` 两个子 builder |
| `Window<R>` | [window/mod.rs:1007-1017](../../../tauri/crates/tauri/src/window/mod.rs#L1007-L1017) | 原生窗口句柄 | `window: DetachedWindow<..>`、`manager: Arc<AppManager<R>>`、`menu`、`resources_table` |
| `Webview<R>` | [webview/mod.rs:1577-1586](../../../tauri/crates/tauri/src/webview/mod.rs#L1577-L1586) | web 内容句柄 | `window: Arc<Mutex<Window<R>>>`、`webview: DetachedWebview<..>`、`resources_table` |
| `WindowBuilder` | [window/mod.rs:118-135](../../../tauri/crates/tauri/src/window/mod.rs#L118-L135)（在 `unstable_struct!` 内） | 窗口属性 | `manager`、`label`、`window_builder`（runtime 的）、`menu`、`window_effects` |
| `WebviewBuilder` | [webview/mod.rs:273-286](../../../tauri/crates/tauri/src/webview/mod.rs#L273-L286)（在 `unstable_struct!` 内） | webview 属性 + 回调 | `label`、`webview_attributes`、7 个 handler 字段 |
| `WebviewAttributes` | [runtime/webview.rs:337-441](../../../tauri/crates/tauri-runtime/src/webview.rs#L337-L441) | 被 runtime 消费的 webview 配置 | `url`、`initialization_scripts`、`data_directory`、`bounds`、`use_https_scheme`、`related_view`(Linux)… |
| `PendingWindow` | [runtime/window.rs:534-543](../../../tauri/crates/tauri-runtime/src/window.rs#L534-L543) | 窗口与 webview 的交汇点 | `label`、`window_builder`、`webview: Option<PendingWebview>` |
| `PendingWebview` | [runtime/webview.rs:201-216](../../../tauri/crates/tauri-runtime/src/webview.rs#L201-L216) | runtime 待建 webview | `label`、`webview_attributes`、`url`(解析后)、各 handler |
| `DetachedWindow` | [runtime/window.rs:595-606](../../../tauri/crates/tauri-runtime/src/window.rs#L595-L606) | runtime 造好、未接管 | `id`、`label`、`dispatcher`、`webview: Option<DetachedWindowWebview>` |
| `WindowManager` | [manager/window.rs:45-50](../../../tauri/crates/tauri/src/manager/window.rs#L45-L50) | 窗口注册表 | `windows: Mutex<HashMap<String, Window<R>>>` |
| `WebviewManager` | [manager/webview.rs:70-95](../../../tauri/crates/tauri/src/manager/webview.rs#L70-L95) | webview 注册表 + 协议 | `webviews: Mutex<HashMap<String, Webview<R>>>`、`on_page_load`、`uri_scheme_protocols` |
| `PlatformWebview` | [webview/mod.rs:155](../../../tauri/crates/tauri/src/webview/mod.rs#L155) | 平台裸句柄包装 | 元组字段 `tauri_runtime_wry::Webview` |

## 逐步走查

### 1. 三个对象为什么是「1 + 2 = 3」

`WebviewWindow` 只是 `Window` + `Webview` 的值内嵌，无独立状态
[webview_window.rs:1615-1618](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1615-L1618)，
`PartialEq` 只比 `webview`
[webview_window.rs:1635-1641](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1635-L1641)，
并且**没有** `Hash`——而 `Window`、`Webview` 都实现了（只 hash label）
[window/mod.rs:1058-1063](../../../tauri/crates/tauri/src/window/mod.rs#L1058-L1063)、
[webview/mod.rs:1611-1624](../../../tauri/crates/tauri/src/webview/mod.rs#L1611-L1624)，所以它不能做
`HashMap` 的 key。

`Webview` 反向持有窗口：`window: Arc<Mutex<Window<R>>>`
[webview/mod.rs:1578](../../../tauri/crates/tauri/src/webview/mod.rs#L1578)，对外是 `window()`（克隆）与
`window_ref()`（MutexGuard）
[webview/mod.rs:1933-1940](../../../tauri/crates/tauri/src/webview/mod.rs#L1933-L1940)；`reparent` 就是改写
这个 Arc 的内容 [webview/mod.rs:1889-1890](../../../tauri/crates/tauri/src/webview/mod.rs#L1889-L1890)。

### 2. `unstable_struct!`：同一个 struct 名，两套可见性

`WindowBuilder` 与 `WebviewBuilder` 的定义都写在宏调用内部，宏展开时按 feature 生成两份同名项，
一份 `pub` 一份 `pub(crate)`：window 侧宏只判 `feature = "unstable"`
[window/mod.rs:106-116](../../../tauri/crates/tauri/src/window/mod.rs#L106-L116)（调用点
[window/mod.rs:118-135](../../../tauri/crates/tauri/src/window/mod.rs#L118-L135)）；webview 侧是
`any(test, feature = "unstable")`
[webview/mod.rs:261-271](../../../tauri/crates/tauri/src/webview/mod.rs#L261-L271)（调用点
[webview/mod.rs:273-286](../../../tauri/crates/tauri/src/webview/mod.rs#L273-L286)）。

两者 `cfg` **不一样**，`cfg(test)` 下 `WebviewBuilder` 是 `pub`、`WindowBuilder` 仍 `pub(crate)`
[window/mod.rs:113-114](../../../tauri/crates/tauri/src/window/mod.rs#L113-L114) 对比
[webview/mod.rs:268-269](../../../tauri/crates/tauri/src/webview/mod.rs#L268-L269)。不过 crate 内单元测试本来
就能用 `pub(crate)`，两种构建都能写测试
（[manager/mod.rs:864-872](../../../tauri/crates/tauri/src/manager/mod.rs#L864-L872)）。
**未确认**：webview 侧多这个 `test` 的动机，仓库内没找到证据。

配套入口同样被门控：`Window::builder`
[window/mod.rs:1166-1170](../../../tauri/crates/tauri/src/window/mod.rs#L1166-L1170)、
`Webview::builder` [webview/mod.rs:1658-1662](../../../tauri/crates/tauri/src/webview/mod.rs#L1658-L1662)、
`Window::add_child` [window/mod.rs:1235-1254](../../../tauri/crates/tauri/src/window/mod.rs#L1235-L1254)
以及 `Manager` 的 `get_webview` / `webviews` / `windows` / `get_focused_window`
[tauri/lib.rs:576-602](../../../tauri/crates/tauri/src/lib.rs#L576-L602)；`WebviewWindowBuilder` 与
`get_webview_window` 则始终可用 [tauri/lib.rs:604-614](../../../tauri/crates/tauri/src/lib.rs#L604-L614)。

### 3. builder 链：属性分两处存

`WebviewWindowBuilder::new` 只是把 label 同时交给两个子 builder
[webview_window.rs:101-107](../../../tauri/crates/tauri/src/webview/webview_window.rs#L101-L107)；
`from_config` 同理，两份配置各解析一遍
[webview_window.rs:150-155](../../../tauri/crates/tauri/src/webview/webview_window.rs#L150-L155)。
此后所有 setter 都是纯转发：窗口属性 → `window_builder.xxx(..)`，webview 属性 →
`webview_builder.xxx(..)`；同时影响两者的少数几个（如 `focused`
[webview_window.rs:586-590](../../../tauri/crates/tauri/src/webview/webview_window.rs#L586-L590)、
`transparent`
[webview_window.rs:1146-1153](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1146-L1153)）
会写两份。

`WebviewBuilder` 的字段分组很清晰：`label` + `webview_attributes` 是配置，其余 7 个是回调
[webview/mod.rs:276-284](../../../tauri/crates/tauri/src/webview/mod.rs#L276-L284)。
`webview_attributes` 的完整内容在 runtime 侧定义
[runtime/webview.rs:337-441](../../../tauri/crates/tauri-runtime/src/webview.rs#L337-L441)，
默认值见 [runtime/webview.rs:531-560](../../../tauri/crates/tauri-runtime/src/webview.rs#L531-L560)：
`focus: true`、`drag_drop_handler_enabled: true`、`browser_accelerator_keys: true`，
其余多为 `None`/`false`。Linux 专属的是 `related_view: Option<webkit2gtk::WebView>`
[runtime/webview.rs:430-437](../../../tauri/crates/tauri-runtime/src/webview.rs#L430-L437)。

回调字段的类型别名集中在文件顶部
[webview/mod.rs:60-70](../../../tauri/crates/tauri/src/webview/mod.rs#L60-L70)，注意 `NavigationHandler`
只要 `Send`（不要 `Sync`），而 `OnPageLoad` / `DownloadHandler` 要 `Send + Sync`。

### 4. 七个 on_* 回调的挂载点与触发层

| 回调 | builder 方法 | 在 tauri 侧被谁消费 | 触发层 |
| --- | --- | --- | --- |
| `on_web_resource_request` | [webview/mod.rs:589-597](../../../tauri/crates/tauri/src/webview/mod.rs#L589-L597) | `prepare_pending_webview` 里取出，塞进 `tauri` 协议 | **tauri 自身**（协议处理函数内） |
| `on_navigation` | [webview/mod.rs:630-633](../../../tauri/crates/tauri/src/webview/mod.rs#L630-L633) | 双重包装（插件钩子 + 用户闭包） | wry（`with_navigation_handler`） |
| `on_new_window` | [webview/mod.rs:687-695](../../../tauri/crates/tauri/src/webview/mod.rs#L687-L695) | `into_pending_webview` 统一成 runtime 的 `NewWindowResponse` | wry（`with_new_window_req_handler`） |
| `on_document_title_changed` | [webview/mod.rs:698-704](../../../tauri/crates/tauri/src/webview/mod.rs#L698-L704) | 包一层 `get_webview(label)` 查表 | wry（`with_document_title_changed_handler`） |
| `on_download` | [webview/mod.rs:747-753](../../../tauri/crates/tauri/src/webview/mod.rs#L747-L753) | 包一层 `get_webview(label)` 查表 | wry（started + completed 两个 handler） |
| `on_page_load` | [webview/mod.rs:792-798](../../../tauri/crates/tauri/src/webview/mod.rs#L792-L798) | 三层包装：插件/App → builder 闭包 | wry（`with_on_page_load_handler`） |
| `on_permission_request` | [webview/mod.rs:846-854](../../../tauri/crates/tauri/src/webview/mod.rs#L846-L854) | 与 `Builder::on_permission_request` 串成链 | wry（`with_permission_handler`） |

挂载动作全部发生在 wry 的 `create_webview` 里、且在真正 `build` 之前：navigation
[wry/lib.rs:4607-4614](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4607-L4614)、new window
[wry/lib.rs:4616-4676](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4616-L4676)、title
[wry/lib.rs:4678-4681](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4678-L4681)、permission
[wry/lib.rs:4683-4689](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4683-L4689)、download
[wry/lib.rs:4741-4758](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4741-L4758)、page load
[wry/lib.rs:4760-4772](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4760-L4772)。

只有 `on_web_resource_request` 完全不走 wry：它在
[manager/webview.rs:272-288](../../../tauri/crates/tauri/src/manager/webview.rs#L272-L288)
被 `take()` 出来交给 `crate::protocol::tauri::get`，最终在协议处理末尾同步调用
[tauri.rs:188-190](../../../tauri/crates/tauri/src/protocol/tauri.rs#L188-L190)。
所以它只对 `tauri://` / `http(s)://tauri.localhost` 的响应生效，远程 URL 一律不触发
（builder 的文档注释也这么写：[webview/mod.rs:542-547](../../../tauri/crates/tauri/src/webview/mod.rs#L542-L547)）。

### 5. on_page_load 的三层包装

这是最容易看错的一段：实际有三层嵌套。

1. **最内层**：用户闭包存进 `WebviewBuilder.on_page_load_handler`
   [webview/mod.rs:792-798](../../../tauri/crates/tauri/src/webview/mod.rs#L792-L798)。
2. **`into_pending_webview`**：包成「先 `get_webview(&label)` 查表、命中才调用」
   [webview/mod.rs:925-935](../../../tauri/crates/tauri/src/webview/mod.rs#L925-L935)——**守卫在这一步引入**。
3. **`prepare_pending_webview`**：再包一层，先调 `Builder::on_page_load` 与插件钩子，再调第 2 层
   闭包 [manager/webview.rs:298-321](../../../tauri/crates/tauri/src/manager/webview.rs#L298-L321)，
   最后被 wry 的 `with_on_page_load_handler` 拿走
   [wry/lib.rs:4760-4772](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4760-L4772)。

`on_permission_request` 方向相反：builder 的 handler **先**跑，返回非 `Default` 就短路，否则才轮到
`Builder::on_permission_request`
[manager/webview.rs:323-345](../../../tauri/crates/tauri/src/manager/webview.rs#L323-L345)。

### 6. 创建路径：builder → manager → runtime → 回到 builder

`WebviewWindowBuilder::build` 只有三行
[webview_window.rs:489-492](../../../tauri/crates/tauri/src/webview/webview_window.rs#L489-L492)，
活交给 `WindowBuilder::with_webview`
[window/mod.rs:339-349](../../../tauri/crates/tauri/src/window/mod.rs#L339-L349)：

1. `webview.into_pending_webview(self.manager, &self.label)`
   [webview/mod.rs:856-953](../../../tauri/crates/tauri/src/webview/mod.rs#L856-L953)：先校验 label 语法
   （`PendingWebview::new` 走 `is_label_valid`
   [runtime/webview.rs:243-250](../../../tauri/crates/tauri-runtime/src/webview.rs#L243-L250)），把 7 个
   handler 转换/包装进 `PendingWebview`，最后调 `prepare_webview`
   [webview/mod.rs:949-952](../../../tauri/crates/tauri/src/webview/mod.rs#L949-L952)。
2. `prepare_webview` 先查 webview label 唯一性
   [manager/webview.rs:464-472](../../../tauri/crates/tauri/src/manager/webview.rs#L464-L472)，再解析
   `WebviewUrl`、拼装初始化脚本（Tauri 元数据 / IPC / plugin / 用户脚本）、注册 `tauri` 与 `ipc`
   协议、包装 page-load / permission 链，最后补默认 `data_directory`
   [manager/webview.rs:573-604](../../../tauri/crates/tauri/src/manager/webview.rs#L573-L604)。
3. `build_internal(Some(pending_webview))`：构造 `PendingWindow` 并 `set_webview`
   [window/mod.rs:383-386](../../../tauri/crates/tauri/src/window/mod.rs#L383-L386)，过
   `WindowManager::prepare_window` 查 window label 唯一性
   [manager/window.rs:66-81](../../../tauri/crates/tauri/src/manager/window.rs#L66-L81)。
4. `create_window(pending, menu_handler)` 三分支（Runtime / RuntimeHandle / Dispatch）
   [window/mod.rs:409-413](../../../tauri/crates/tauri/src/window/mod.rs#L409-L413)，对应 runtime
   trait 的三份声明 [runtime/lib.rs:330-341](../../../tauri/crates/tauri-runtime/src/lib.rs#L330-L341)、
   [runtime/lib.rs:506-517](../../../tauri/crates/tauri-runtime/src/lib.rs#L506-L517)、
   [runtime/lib.rs:872-883](../../../tauri/crates/tauri-runtime/src/lib.rs#L872-L883)；`Window::runtime()`
   此处恒返回 `Dispatch`
   [window/mod.rs:1091-1093](../../../tauri/crates/tauri/src/window/mod.rs#L1091-L1093)。
5. 回来后先 `attach_window` 再（如果有）`attach_webview`
   [window/mod.rs:414-431](../../../tauri/crates/tauri/src/window/mod.rs#L414-L431)——**窗口先入表、
   webview 后入表**。
6. `attach_webview` 建 `Webview::new`、挂全局监听、插入注册表、异步通知插件 `webview_created`、
   emit `tauri://webview-created`
   [manager/webview.rs:662-717](../../../tauri/crates/tauri/src/manager/webview.rs#L662-L717)。
7. `with_webview` 用 `window.webviews().first().unwrap()` 取回刚注册的 webview
   [window/mod.rs:346-347](../../../tauri/crates/tauri/src/window/mod.rs#L346-L347)——能成功正说明注册表
   插入发生在 `create_window` 内部、`build` 返回之前。

### 7. runtime 内部：窗口先、webview 后

wry 的 `Context::create_window` 先取 id，再阻塞式把任务丢到事件循环线程
[wry/lib.rs:298-334](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L298-L334)；同一逻辑另有
`Wry` [wry/lib.rs:3140-3201](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L3140-L3201) 与
`WryHandle` [wry/lib.rs:2836-2842](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L2836-L2842)
两份实现。

真正的函数 `create_window`（自由函数）顺序是：

1. `window_builder.inner.build(event_loop)` 造 tao 窗口
   [wry/lib.rs:4242-4246](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4242-L4246)；
2. 调 `after_window_creation`（菜单就挂在这里）
   [wry/lib.rs:4274-4297](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4274-L4297)；
3. Linux 专属：`add_webview_container` 塞一个 `gtk::Fixed` 容器
   [wry/lib.rs:4309-4319](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4309-L4319)，该函数在非
   `unstable` 下直接返回 `None`
   [linux.rs:107-118](../../../tauri/crates/tauri-runtime-wry/src/window/linux.rs#L107-L118)；
4. 若 `pending.webview` 存在则 `create_webview(kind, &window, ..)`
   [wry/lib.rs:4321-4343](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4321-L4343)；
5. 装进 `WindowWrapper` 返回。

其中 `kind` 由 feature 决定（unstable → `WindowChild`，否则 `WindowContent`
[wry/lib.rs:4323-4326](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4323-L4326)），最终落到
`build_as_child` / `build_gtk(fixed)` / `build_gtk(default_vbox)`
[wry/lib.rs:4990-5025](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4990-L5025)。

### 8. label：一个字符串，三处用途

label 在三层被校验，且三层校验的是**不同东西**：

| 层 | 校验内容 | 位置 |
| --- | --- | --- |
| 语法 | 只允许字母数字与 `-` `/` `:` `_` | [runtime/window.rs:545-549](../../../tauri/crates/tauri-runtime/src/window.rs#L545-L549)，错误 `InvalidWindowLabel`（webview 也复用它） |
| 窗口唯一 | window 注册表 | [manager/window.rs:70-72](../../../tauri/crates/tauri/src/manager/window.rs#L70-L72) |
| webview 唯一 | webview 注册表 | [manager/webview.rs:470-472](../../../tauri/crates/tauri/src/manager/webview.rs#L470-L472) |

两个注册表是**独立的 HashMap**，「window 叫 `x`」与「webview 叫 `x`」并不冲突；`unstable`
关掉时它们天然同名（同一个 label 造两者
[webview_window.rs:101-107](../../../tauri/crates/tauri/src/webview/webview_window.rs#L101-L107)）。
判断窗口是否「合体形态」用的就是 label 相等
[window/mod.rs:1268-1276](../../../tauri/crates/tauri/src/window/mod.rs#L1268-L1276)，
`get_webview_window` 与 `WebviewWindow` 的 `CommandArg` 都靠它
[tauri/lib.rs:604-614](../../../tauri/crates/tauri/src/lib.rs#L604-L614)、
[webview_window.rs:1661-1671](../../../tauri/crates/tauri/src/webview/webview_window.rs#L1661-L1671)。

另外两处用途：

- **ACL**：每个命令带 `windows: Vec<glob::Pattern>` 与 `webviews: Vec<glob::Pattern>`
  [resolved.rs:54-67](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L54-L67)，运行期「两者
  之一命中即可」[authority.rs:462-483](../../../tauri/crates/tauri/src/ipc/authority.rs#L462-L483)，
  调用点分别传 window label 与 webview label
  [webview/mod.rs:2205-2212](../../../tauri/crates/tauri/src/webview/mod.rs#L2205-L2212)。
- **事件路由**：`EventTarget` 的三种 target 都只按 label 比较
  [manager/mod.rs:633-658](../../../tauri/crates/tauri/src/manager/mod.rs#L633-L658)。

`on_new_window` 自动建窗时 label 形如 `{父 webview label}-created-{n}`，循环里同时查
`get_webview` 与 `get_window`
[webview/mod.rs:329-337](../../../tauri/crates/tauri/src/webview/mod.rs#L329-L337)——全仓库唯一对两个
命名空间做**交叉**避让的地方。

### 9. PlatformWebview：裸指针与其安全边界

`PlatformWebview` 是 `#[cfg(feature = "wry")]` 的 newtype
[webview/mod.rs:155](../../../tauri/crates/tauri/src/webview/mod.rs#L155)，唯一入口是
`Webview::with_webview` [webview/mod.rs:2002-2011](../../../tauri/crates/tauri/src/webview/mod.rs#L2002-L2011)
——把 dispatcher 给的 `Box<dyn Any>` 用 `downcast().unwrap()` 转成 wry 的 `Webview`。各平台导出
差异极大，这正是「安全边界」所在：

- **Linux**：`inner() -> webkit2gtk::WebView` 是 `self.0.clone()` 的**引用计数克隆**，不是裸指针，
  生命周期由 GTK refcount 保证
  [webview/mod.rs:177-179](../../../tauri/crates/tauri/src/webview/mod.rs#L177-L179)、
  类型 [wry/webview.rs:12-14](../../../tauri/crates/tauri-runtime-wry/src/webview.rs#L12-L14)。
- **macOS / iOS**：`inner()` / `controller()` / `ns_window()` 全是 `*mut c_void`
  [webview/mod.rs:204-224](../../../tauri/crates/tauri/src/webview/mod.rs#L204-L224)，来自
  `Retained::as_ptr`——把别处持有的 ObjC 对象「借」出来，注释写明
  「must not be mutated through」
  [wry/webview.rs:20-29](../../../tauri/crates/tauri-runtime-wry/src/webview.rs#L20-L29)。
- **Windows**：导出 WebView2 的 COM 接口，克隆即加引用计数
  [webview/mod.rs:184-197](../../../tauri/crates/tauri/src/webview/mod.rs#L184-L197)。

边界：闭包**只在主线程、且 webview 仍存活于 `WindowsStore` 期间**执行——wry 先从 store 克隆
`WebviewWrapper` 再调闭包
[wry/lib.rs:1500-1518](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1500-L1518)。闭包内用是安全的；
把裸指针带出闭包（尤其 Apple 平台）就越界，webview 关闭后即悬垂。文档也只承诺「闭包在主线程执行」
[webview/mod.rs:1942-1947](../../../tauri/crates/tauri/src/webview/mod.rs#L1942-L1947)。

### 10. 关闭流程：两条清理路径

**窗口关闭**是事件驱动：`app.rs` 的循环回调见到 `RuntimeWindowEvent::Destroyed` 就调
`manager.on_window_close(label)`
[app.rs:2950-2956](../../../tauri/crates/tauri/src/app.rs#L2950-L2956)。它移除菜单监听、从 window
注册表 `remove`、并**遍历该窗口所有 webview 逐个清理**（注册表、事件监听、IPC channel 队列）；
注释明确说 window 自己的 Rust 监听要等 `tauri://destroyed` 送达后才清
[manager/mod.rs:680-697](../../../tauri/crates/tauri/src/manager/mod.rs#L680-L697)——后者在
`attach_window` 挂的闭包里
[manager/window.rs:99-111](../../../tauri/crates/tauri/src/manager/window.rs#L99-L111)。

**webview 关闭**是主动调用驱动：`Webview::close` 先让 runtime 把 webview 从窗口里摘掉
[webview/mod.rs:1792-1796](../../../tauri/crates/tauri/src/webview/mod.rs#L1792-L1796)，
dispatcher 侧只是 `window.webviews.retain(|w| w.id != webview.id)`
[wry/lib.rs:1699-1705](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L1699-L1705)，
然后（且仅此处）手动调 `manager.on_webview_close(label)`
[manager/mod.rs:700-707](../../../tauri/crates/tauri/src/manager/mod.rs#L700-L707)。

`WebviewEvent` 目前只有 `DragDrop` 一种
[app.rs:202-205](../../../tauri/crates/tauri/src/app.rs#L202-L205)，**没有**「webview destroyed」事件，
所以子 webview 的关闭清理只能靠这条显式调用路径。

细节：`Window::close` 先发可被拦截的 `CloseRequested`，`destroy` 不发
[window/mod.rs:1907-1915](../../../tauri/crates/tauri/src/window/mod.rs#L1907-L1915)；`close` 本身
不清理注册表——清理在 `Destroyed` 之后，可能晚一个事件循环轮次。

## 必须回答的问题

**Q: 同一次 `WebviewWindowBuilder::new().build()` 里，窗口和 webview 的创建顺序是什么？**

窗口先、webview 后，严格串行、嵌套在同一个主线程任务内：`PendingWindow` 带着
`Option<PendingWebview>` 一起交给 runtime
[runtime/window.rs:534-543](../../../tauri/crates/tauri-runtime/src/window.rs#L534-L543)，wry 先
`window_builder.inner.build(event_loop)` 得到 tao 窗口
[wry/lib.rs:4242-4246](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4242-L4246)，再以它为父调
`create_webview`
[wry/lib.rs:4321-4343](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4321-L4343)；回到 tauri 后
同样先 `attach_window` 再 `attach_webview`
[window/mod.rs:414-431](../../../tauri/crates/tauri/src/window/mod.rs#L414-L431)。菜单挂载
（`after_window_creation`）夹在两者之间。

**Q: `on_page_load` 回调有可能在 builder 返回之前就被触发吗？**

**可能，但分两种情况，且用户闭包会被守卫拦掉一次。**

1. handler 一定先于页面加载存在：wry 先 `with_on_page_load_handler`
   [wry/lib.rs:4760-4772](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4760-L4772)、
   URL 在更早的 `with_url` 写入
   [wry/lib.rs:4527-4529](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4527-L4529)，
   末尾才 `webview_builder.build_*()`
   [wry/lib.rs:4990-5025](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4990-L5025)。**不会丢事件。**
2. 但 `into_pending_webview` 给用户闭包套了
   `if let Some(w) = manager.get_webview(&label)` 守卫
   [webview/mod.rs:925-935](../../../tauri/crates/tauri/src/webview/mod.rs#L925-L935)，而注册表插入在
   `attach_webview` [manager/webview.rs:679-684](../../../tauri/crates/tauri/src/manager/webview.rs#L679-L684)，
   即 `create_webview` **返回之后**。
3. 若 wry/GTK 在 `build_gtk` 内部同步吐出 `PageLoadEvent::Started`，这次用户闭包**不会**被调用
   （查表失败）；注册表插入后同一个 handler 再被调用才生效。
4. 反之，`attach_webview` 在 `build()` 返回点
   [webview_window.rs:489-492](../../../tauri/crates/tauri/src/webview/webview_window.rs#L489-L492)
   之前完成，所以「注册表已并入、`build` 尚未返回」之间若有页面加载事件派发，闭包会正常触发，
   **早于 `build()` 返回**。App 级 `Builder::on_page_load` 与插件钩子也被同一个 `if let Some(w)`
   包着 [manager/webview.rs:304-316](../../../tauri/crates/tauri/src/manager/webview.rs#L304-L316)，
   丢失条件一致。

**未确认**：wry 0.58.2 的 `build_gtk` / `build` 是否在内部同步触发 page-load 信号。本仓库不含
wry 源码（`Cargo.lock` 只有 registry 依赖，本机无 `~/.cargo` 缓存），无法从源码确认；
第 3、4 点是基于 tauri 侧守卫位置的必要条件分析，而非实测。

## handoff

- **H5 → 05（协议/资源）**：`on_web_resource_request` 的 handler 在
  [manager/webview.rs:272-288](../../../tauri/crates/tauri/src/manager/webview.rs#L272-L288)
  被交给 `crate::protocol::tauri::get`，与 `tauri` scheme 的 `WebContext` 注册强绑定。
  「webview label 何时可被协议处理函数安全查询」以及 `uri_scheme_protocols` 在 Linux 上同一
  `WebContext` 只能注册一次的约束
  [wry/lib.rs:4934-4952](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4934-L4952) 留给 05。
- **H5 → 06（事件路由）**：`Webview` 句柄的创建时点（`attach_webview` 插入注册表 → emit
  `tauri://webview-created`）、label 作为 `EventTarget` 唯一键的语义、以及
  `remove_webview_listeners` 的时机，交给 06。
- **H5 → 08（菜单托盘）**：`after_window_creation` 是菜单挂载的唯一入口
  [wry/lib.rs:4274-4297](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4274-L4297)，
  本文只说明它在「窗口已建、webview 未建」之间执行。

## 读源码时的坑

1. **两个 `unstable_struct!` 宏不是同一个宏。** 名字相同、各写一份、`cfg` 还不同：window 版只要
   `feature = "unstable"`，webview 版是 `any(test, feature = "unstable")`
   [window/mod.rs:106-116](../../../tauri/crates/tauri/src/window/mod.rs#L106-L116) 对比
   [webview/mod.rs:261-271](../../../tauri/crates/tauri/src/webview/mod.rs#L261-L271)。第一次读很容易把
   `pub(crate) struct WindowBuilder` 当成笔误，其实是宏展开的另一半。

2. **`WebviewWindowBuilder` 不存任何属性值。** 所有 setter 立刻转发给两个子 builder，因此
   setter 顺序完全无关；但 `from_config` 里 `WindowConfig` 被**解析两遍**
   （`WindowBuilder::from_config` 与 `WebviewBuilder::from_config`
   [webview_window.rs:150-155](../../../tauri/crates/tauri/src/webview/webview_window.rs#L150-L155)），
   两遍对同一字段的解释可能不同——这正是 `focused` 得手写两份的原因
   [webview_window.rs:586-590](../../../tauri/crates/tauri/src/webview/webview_window.rs#L586-L590)。

3. **`unstable` 不只多暴露 API，它还改变 `WebviewWindow` 的底层实现。** `WebviewKind` 由
   feature 决定 [wry/lib.rs:4323-4326](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4323-L4326)，
   `has_children` 也只在 unstable 下才为 `webview.is_some()`
   [wry/lib.rs:4304-4307](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4304-L4307)。
   Linux 上 webview 被塞进 `gtk::Fixed` 容器，否则塞进 `default_vbox`
   [wry/lib.rs:4990-5025](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4990-L5025)。
   反直觉之处在于 `has_children` 被带进 `Resized` 尺寸计算
   [wry/lib.rs:601-616](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L601-L616)，但
   [wry/lib.rs:5117-5143](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L5117-L5143) 显示
   **只有 macOS 版的 `inner_size` 真的用了它**，Linux 版直接 `window.inner_size()`——
   所以这条尺寸差异在 Linux/X11 上**不成立**。

4. **`on_web_resource_request` 可能被无声丢弃。** 它的 `take()` 写在
   `if !registered_scheme_protocols.contains(&"tauri")` 分支**内部**
   [manager/webview.rs:272-273](../../../tauri/crates/tauri/src/manager/webview.rs#L272-L273)；若应用
   自己注册了 `tauri` scheme（会先被记进 `registered_scheme_protocols`
   [manager/webview.rs:236-248](../../../tauri/crates/tauri/src/manager/webview.rs#L236-L248)），
   per-webview 的 handler 就永不触发，也不报错。

5. **回调 setter 全是「覆盖」而非「追加」。** 每个 `on_*` 内部都是 `Option::replace`
   （如 [webview/mod.rs:747-753](../../../tauri/crates/tauri/src/webview/mod.rs#L747-L753)），
   想挂两个 `on_navigation` 做不到，第二个会静默顶掉第一个。`on_download` 更直白地写成
   `self.webview_builder.download_handler.replace(Arc::new(f))`，连 setter 都没走
   [webview_window.rs:384-390](../../../tauri/crates/tauri/src/webview/webview_window.rs#L384-L390)。

6. **`Window::close()` 返回时注册表未必已清理。** `close` 只发消息
   [window/mod.rs:1908-1910](../../../tauri/crates/tauri/src/window/mod.rs#L1908-L1910)，清理由
   `Destroyed` 之后的 `on_window_close` 完成
   [app.rs:2950-2956](../../../tauri/crates/tauri/src/app.rs#L2950-L2956)。要立刻确认已消失只能用
   `Webview::is_registered`
   [webview/mod.rs:1626-1637](../../../tauri/crates/tauri/src/webview/mod.rs#L1626-L1637)——它比
   `resources_table` 指针相等而非 label，所以**同 label 重建的新实例**也能被区分。
