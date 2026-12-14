---
doc_id: 08-menu-tray
title: 菜单与托盘（menu / tray）子系统
owner: menu-tray
status: done
confidence: high
generated_at: 2026-12-14
---

## 一句话定位

`menu` 与 `tray` 是 tauri crate 里唯一两个「由 OS 绘制、由 OS 派发点击」的 UI 构件：它们自己不产生 DOM、不经过 IPC invoke，而是把 OS 的原生回调收束成一条 `MenuId`，再经 winit 事件循环转成 `EventLoopMessage` 回到主线程，最后分发给 Rust 回调和（仅限 JS 创建过的项）一条 `Channel<MenuId>`。

---

## 主时序图

```mermaid
sequenceDiagram
  participant OS as OS 原生层<br/>(GTK / muda / tray-icon)
  participant MG as muda 全局 handler
  participant PX as runtime Proxy
  participant EL as winit 事件循环
  participant OE as on_event_loop_event
  participant MM as MenuManager
  participant U1 as Rust 项级 handler<br/>(MenuItemBuilder::handler)
  participant U2 as Rust 全局/托盘/窗口回调
  participant PG as menu 插件 on_event
  participant JS as 前端 Channel onmessage

  OS->>MG: 用户点击 MenuItem（GTK 菜单项 activate）
  MG->>PX: send_event(EventLoopMessage::MenuEvent(id))
  Note over MG: app.rs 2748-2754 在 Builder::build 里只注册一次
  PX->>EL: 用户事件入队
  EL->>OE: RuntimeRunEvent::UserEvent(MenuEvent)
  OE->>MM: dispatch_menu_item_event(e)
  MM->>U1: 按 MenuId 查 item_event_listeners（Weak 升级）
  OE->>U2: global_event_listeners 逐个调用
  OE->>U2: event_listeners 逐个调用（不按窗口过滤！）
  OE->>PG: plugins.on_event(&RunEvent::MenuEvent)
  PG->>JS: Channel::send(id) → webview.eval(...)
  Note over JS: 只有 JS 侧建过 action 的项才有 channel
```

---

## 关键数据结构表

| 类型 | 位置 | 角色 |
| --- | --- | --- |
| `MenuEvent` | [mod.rs:28](../../../tauri/crates/tauri/src/menu/mod.rs#L28) | 只有一个字段 `id: MenuId`；不含窗口/托盘归属信息 |
| `MenuId` | [mod.rs:24](../../../tauri/crates/tauri/src/menu/mod.rs#L24) | `pub use muda::MenuId`，命令与菜单项之间的唯一键 |
| `MenuItemKind<R>` | [mod.rs:570](../../../tauri/crates/tauri/src/menu/mod.rs#L570) | 5 个变体的枚举：`MenuItem`/`Submenu`/`Predefined`/`Check`/`Icon` |
| `IsMenuItem<R>` | [mod.rs:721](../../../tauri/crates/tauri/src/menu/mod.rs#L721) | 密封 trait，只暴露 `kind()` 与 `id()` |
| `MenuManager<R>` | [manager/menu.rs:20](../../../tauri/crates/tauri/src/manager/menu.rs#L20) | 5 个字段：`menus`(stash) / `menu`(app 级) / `global_event_listeners` / `event_listeners` / `item_event_listeners` |
| `MenuItemEventListener` | [manager/menu.rs:15](../../../tauri/crates/tauri/src/manager/menu.rs#L15) | `item: Weak<dyn Send+Sync>` + handler，故意不强引用菜单项 |
| `MenuChannels` | [plugin.rs:921](../../../tauri/crates/tauri/src/menu/plugin.rs#L921) | `Mutex<HashMap<MenuId, Channel<MenuId>>>`，Rust→前端的唯一出口 |
| `TrayIconBuilder<R>` | [mod.rs:207](../../../tauri/crates/tauri/src/tray/mod.rs#L207) | 包一层 `tray_icon::TrayIconBuilder`，额外持有两个回调 |
| `TrayIcon<R>` | [mod.rs:505](../../../tauri/crates/tauri/src/tray/mod.rs#L505) | `Arc<TrayIconInner<R>>`，引用计数，最后一份 drop 时图标消失 |
| `TrayIconInner<R>` | [mod.rs:468](../../../tauri/crates/tauri/src/tray/mod.rs#L468) | `ManuallyDrop<tray_icon::TrayIcon>` + `event_listener` |
| `TrayManager<R>` | [manager/tray.rs:17](../../../tauri/crates/tauri/src/manager/tray.rs#L17) | `icon`（配置图标缓存）、`icons: Vec<(TrayIconId, ResourceId)>`、`global_event_listeners` |
| `EventLoopMessage` | [lib.rs:264](../../../tauri/crates/tauri/src/lib.rs#L264) | 只有两个变体：`MenuEvent` / `TrayIconEvent` |

---

## 逐步走查

### 1. 对象模型：5 个主体类型由同一个宏生成

[mod.rs:161-188](../../../tauri/crates/tauri/src/menu/mod.rs#L161-L188) 用 `gen_wrappers!` 一次性生成 `Menu` / `MenuItem` / `Submenu` / `PredefinedMenuItem` / `CheckMenuItem` / `IconMenuItem`。宏体在 [mod.rs:46-159](../../../tauri/crates/tauri/src/menu/mod.rs#L46-L159)，每个类型展开出三层：

1. `XxxInner<R>`（`pub(crate)`）：持有 `ManuallyDrop<muda::Xxx>` + `AppHandle<R>`，`unsafe impl Send/Sync`；
2. `pub struct Xxx<R>(Arc<XxxInner<R>>)`：对外唯一句柄，`Clone` 就是 Arc 克隆；
3. 对 `Resource`、`AsRef<muda::Xxx>`、`sealed::IsMenuItemBase`、`sealed::IsMenuItemSealed`、`IsMenuItem` 的实现。

所以「`Menu` 是个 Arc 句柄」不是隐喻：`Menu<R>` 的浅拷贝不会复制原生菜单，`Menu::items()` 读的是 `MenuInner.items` 这个 Rust 侧镜像（[mod.rs:168-171](../../../tauri/crates/tauri/src/menu/mod.rs#L168-L171)），注释明写必须与 `muda::Menu::items` 同步修改。

`Menu` 的 `Drop` 在 [mod.rs:81-93](../../../tauri/crates/tauri/src/menu/mod.rs#L81-L93)：先 `remove_menu_item_event` + `remove_menu_channel`，再把 `ManuallyDrop` 取出、包成 `UnsafeSend`、丢回主线程 drop。原生对象**只能**在主线程销毁。

类型关系上：`Menu` 和 `Submenu` 是**容器**（能 `append`），另外三个是**叶子**。但 `Submenu` 同时是容器和 `IsMenuItem`，所以能塞进父容器——这就是 `MenuItemKind::Submenu` 存在的原因。`predefined` 项（`Copy`/`Quit`/`Separator` 等）由 OS 处理，点击后 Rust 侧**不一定**收到事件（见「坑」一节）。

### 2. builders/ 子目录：与主体类型的对应关系不是一对一

| builder | 构建出的类型 | 位置 |
| --- | --- | --- |
| `MenuBuilder<'m, R, M>` | `Menu<R>` | [builders/menu.rs:40](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L40) |
| `SubmenuBuilder<'m, R, M>` | `Submenu<R>` | [builders/menu.rs:114](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L114) |
| `MenuItemBuilder<H = NoHandler>` | `MenuItem<R>` | [builders/normal.rs:14](../../../tauri/crates/tauri/src/menu/builders/normal.rs#L14) |
| `CheckMenuItemBuilder<H = NoHandler>` | `CheckMenuItem<R>` | [builders/check.rs:14](../../../tauri/crates/tauri/src/menu/builders/check.rs#L14) |
| `IconMenuItemBuilder<'a, H = NoHandler>` | `IconMenuItem<R>` | [builders/icon.rs:15](../../../tauri/crates/tauri/src/menu/builders/icon.rs#L15) |

反直觉点：**`PredefinedMenuItem` 没有自己的 builder**。它由 `MenuBuilder`/`SubmenuBuilder` 上的 `separator()` / `copy()` / `quit()` / `about()` 等方法直接产出一个 `MenuItemKind::Predefined`（宏 `shared_menu_builder!`，[builders/menu.rs:214](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L214)，实例化在 [builders/menu.rs:674-675](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L674-L675)）。也就是说这个宏被 `MenuBuilder` 和 `SubmenuBuilder` 各展开一次——这正是 4,983 行里体积最大的部分。

`MenuBuilder` / `SubmenuBuilder` 的 `items: Vec<crate::Result<MenuItemKind<R>>>`（[builders/menu.rs:40-44](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L40-L44)）存的是 **Result**：链式调用中途失败不 panic，错误被推迟到 `build()` 才 `?` 出来（[builders/menu.rs:66-84](../../../tauri/crates/tauri/src/menu/builders/menu.rs#L66-L84)）。

三个 item builder 共享一个 `H = NoHandler` 泛型参数做「有没有 handler」的类型级标记，见 [builders/mod.rs:9-40](../../../tauri/crates/tauri/src/menu/builders/mod.rs#L9-L40)：`ItemEventHandler<T>` 只为 `NoHandler` 和 `Fn(&T, MenuEvent)` 实现，`into_handler()` 在被调用时才把 handler 掏出来。所以 `.handler(...)` 能改变返回类型（`MenuItemBuilder<F>`），没调 `.handler()` 的 builder 完全不注册任何监听。

注册动作在 `build()` 末尾，例如 [builders/normal.rs:102-107](../../../tauri/crates/tauri/src/menu/builders/normal.rs#L102-L107)：把 `i.0`（那个 `Arc<MenuItemInner>`）的 **Weak** 交给 `MenuManager::on_menu_item_event`。

### 3. MenuId 的语义：它既是键，也是（前端可见的）全部载荷

`MenuId` 直接 `pub use muda::MenuId`（[mod.rs:24](../../../tauri/crates/tauri/src/menu/mod.rs#L24)），tauri 不自己定义。它出现在三个地方，且三处语义一致：

1. **Rust 侧查表键**：`MenuChannels`、`item_event_listeners`、`menus` stash、`TrayManager::icons` 的 key 都是 id；
2. **事件载荷**：`MenuEvent { id }`（[mod.rs:28-31](../../../tauri/crates/tauri/src/menu/mod.rs#L28-L31)）；
3. **前端 action 回调参数**：`Channel<MenuId>` 发出去的**就是** `e.id.clone()`（[plugin.rs:945](../../../tauri/crates/tauri/src/menu/plugin.rs#L945)），JS 侧声明为 `new Channel<string>()`（`packages/api/src/menu/base.ts`）。

如果建项时不给 id，`Menu::new` / `MenuItem::new` 不传 id，id 由 muda 生成；tauri 侧的 `let id = item.id().clone()` 只是把它读出来。具体生成规则在 muda 内部，**未逐行核对 muda 源码**。

### 4. 点击一个 MenuItem：从 OS 到 Rust 回调，共 6 跳

**第 1 跳 — OS → muda。** Linux/X11 上菜单挂在 GTK 窗口里（tauri 侧证据是 `muda` 开了 `gtk3` feature，见 [Cargo.toml:81-84](../../../tauri/crates/tauri/Cargo.toml#L81-L84)，以及 [manager/menu.rs:93-95](../../../tauri/crates/tauri/src/manager/menu.rs#L93-L95) 的 `init_for_gtk_window`），点击后由 muda 把该项的 `MenuId` 包成 `muda::MenuEvent`。muda 内部具体接的是 GTK 的哪个信号——**未核对**（本仓库不含 muda 源码，只有 `Cargo.lock` 里的 `muda 0.22.0` 记录）。

**第 2 跳 — muda 全局 handler → runtime Proxy。** 在 `Builder::build()` 里注册，全局只注册**一次**：

```rust
muda::MenuEvent::set_event_handler(Some(Arc::new(move |e| {
  let _ = proxy.send_event(EventLoopMessage::MenuEvent(e.into()));
})));
```

见 [app.rs:2748-2754](../../../tauri/crates/tauri/src/app.rs#L2748-L2754)。`From<muda::MenuEvent> for MenuEvent` 在 [mod.rs:40-44](../../../tauri/crates/tauri/src/menu/mod.rs#L40-L44) 完成转换——**只搬 id**。

**第 3 跳 — Proxy → winit 事件循环 → `EventLoopMessage::UserEvent`。** `EventLoopMessage` 只有 `MenuEvent` / `TrayIconEvent` 两个变体（[lib.rs:264-272](../../../tauri/crates/tauri/src/lib.rs#L264-L272)）。事件从任意线程被送回主线程，这是「菜单回调为什么总在主线程」的根据。

**第 4 跳 — `on_event_loop_event` 分发。** [app.rs:2996-3013](../../../tauri/crates/tauri/src/app.rs#L2996-L3013) 依次做三件事：

- 先 `dispatch_menu_item_event(e.clone())`（项级，来自 builder 的 `.handler()`）；
- 再遍历 `global_event_listeners`（app 级 `on_menu_event` + 每个托盘注册的 menu 回调）；
- 再遍历 `event_listeners`（窗口级，**全部**遍历，不做过滤）。

**第 5 跳 — 项级 handler 的 Weak 升级。** [manager/menu.rs:131-143](../../../tauri/crates/tauri/src/manager/menu.rs#L131-L143)：取锁 → 克隆 handler → **先释放锁** → 再调用。注释明写「handler 可能创建或 drop 菜单项，所以绝不能在持锁时调用」。

**第 6 跳 — 插件 `on_event` → 前端。** 三轮回调全部走完后，[app.rs:3058-3062](../../../tauri/crates/tauri/src/app.rs#L3058-L3062) 才调用 `plugins.on_event`；menu 插件的钩子在 [plugin.rs:934-948](../../../tauri/crates/tauri/src/menu/plugin.rs#L934-L948)，按 `e.id` 从 `MenuChannels` 里取出 `Channel<MenuId>` 并 `send`。`Channel::send` 最终落到 `webview.eval(...)`（`ipc/channel.rs` 里 `JavaScriptChannelId::channel_on` 的闭包），本质是**执行 JS**，不是事件总线。

### 5. 谁先收到？——顺序是确定的

**Rust 先，前端最后。** 精确顺序：

1. `MenuItemBuilder::handler` / `CheckMenuItemBuilder::handler` / `IconMenuItemBuilder::handler` 注册的**项级**回调；
2. `global_event_listeners` 按注册顺序：`Builder::on_menu_event` 先（`Builder` 阶段收集，见 [app.rs:2241-2247](../../../tauri/crates/tauri/src/app.rs#L2241-L2247)），之后才是各个 `TrayIconBuilder::on_menu_event` / `TrayIcon::on_menu_event` 在 `register` 时 push 进去的（[tray/mod.rs:519-527](../../../tauri/crates/tauri/src/tray/mod.rs#L519-L527)、[tray/mod.rs:589-599](../../../tauri/crates/tauri/src/tray/mod.rs#L589-L599)）；
3. `event_listeners`（窗口级，即 `Window::on_menu_event`）；
4. 插件 `on_event` → `Channel` → JS 的 `action` 回调。

所以「同时有前端 listener」这个说法本身要打折扣：**前端没有全局 listener**。前一节第 6 跳只有在「该项是 JS 侧创建、且带了 `action`」时才发生——JS 的 `injectChannel` 把 `action` 包成 `Channel` 塞进 `handler` 字段（`packages/api/src/menu/base.ts` 的 `injectChannel`），Rust 侧在 `new` 命令末尾把它存进 `MenuChannels`（[plugin.rs:496](../../../tauri/crates/tauri/src/menu/plugin.rs#L496)）。从来没有 `emit("menu-event")` 这种东西：`grep emit crates/tauri/src/menu/` 为空。

### 6. 托盘：builder → inner → register 三段落

`TrayIconBuilder` 自己不做任何原生操作，是 `tray_icon::TrayIconBuilder` 的皮（[mod.rs:207-211](../../../tauri/crates/tauri/src/tray/mod.rs#L207-L211)）。`build_inner` 在 [mod.rs:431-457](../../../tauri/crates/tauri/src/tray/mod.rs#L431-L457)：

1. `UnsafeSend(self.inner)` 包一层，`run_on_main_thread_blocking` 里 `.build()` —— 原生托盘必须主线程创建；
2. 组出 `TrayIconInner`，`event_listener` 用 `Mutex<Option<Arc<dyn Fn>>>`；
3. `icon.register(&app_handle, self.on_menu_event)`。

`register` 在 [mod.rs:514-538](../../../tauri/crates/tauri/src/tray/mod.rs#L514-L538)，做两件事：把 `on_menu_event` **塞进 `menu.global_event_listeners`**，把 `(TrayIconId, ResourceId)` 记到 `tray.icons`。

这就是一个必须点出来的设计：**托盘的菜单回调不是托盘事件监听器，而是全局菜单监听器**。文档自己写明「This handler is not specific to this tray icon. It receives each menu event of the application」（[mod.rs:397-407](../../../tauri/crates/tauri/src/tray/mod.rs#L397-L407)），并且警告重复注册会跑两次。

托盘点击本身走另一条路：`tray_icon::TrayIconEvent::set_event_handler`（[app.rs:2756-2763](../../../tauri/crates/tauri/src/app.rs#L2756-L2763)）→ `EventLoopMessage::TrayIconEvent` → [app.rs:3015-3028](../../../tauri/crates/tauri/src/app.rs#L3015-L3028)：先全局 `tray.global_event_listeners`，再 `app_handle.tray_by_id(e.id())` 找到具体托盘、调 `tray.dispatch_event`（[mod.rs:609-614](../../../tauri/crates/tauri/src/tray/mod.rs#L609-L614)）。注意这里是**按 id 精确路由**的，和菜单的「全广播」形成鲜明对比。

`TrayIcon` 是引用计数语义：`Resource::close` 只把 `(id, rid)` 从 `tray.icons` 里 `swap_remove`（[mod.rs:856-866](../../../tauri/crates/tauri/src/tray/mod.rs#L856-L866)），真正的原生图标在 `TrayIconInner::drop` 里回主线程销毁（[mod.rs:476-491](../../../tauri/crates/tauri/src/tray/mod.rs#L476-L491)）。那段 drop 注释值得一读：它**故意不等主线程**，因为最后一份引用通常在持锁时被丢弃，阻塞会死锁。

### 7. Linux 上的硬分叉：libappindicator vs linux-ksni

依赖声明在 [Cargo.toml:85-88](../../../tauri/crates/tauri/Cargo.toml#L85-L88)：`tray-icon` 默认开 `libappindicator` feature。分叉开关是 [Cargo.toml:210](../../../tauri/crates/tauri/Cargo.toml#L210)：

```toml
linux-ksni = ["tray-icon?/ksni"]
```

`?` 意味着它**不会**顺带打开 `tray-icon`；要同时有 `tray-icon` feature 才生效（`lib.rs` 第 31 行文档也这么写）。

两条实现的差异直接写在类型文档里（[mod.rs:63-71](../../../tauri/crates/tauri/src/tray/mod.rs#L63-L71)）：

| 能力 | libappindicator（默认） | linux-ksni |
| --- | --- | --- |
| `TrayIconEvent` | 基本不发（图标能显示，右键能出菜单） | 只发 `Click`，且仅左键/中键 + `MouseButtonState::Up` |
| 右键 | 出菜单，不报事件 | 出菜单，不报事件 |
| tooltip | 不支持 | 支持 |
| `temp_dir_path` | 需要（图标要落盘成 PNG） | 无效果 |

`temp_dir_path` 的文档（[mod.rs:323-331](../../../tauri/crates/tauri/src/tray/mod.rs#L323-L331)）给出的原因只有一句：「On Linux, we need to write the icon to the disk」。所以可以确认的事实是：**libappindicator 路径下图标必须先落盘，ksni 路径下不需要**（同一行写明 `linux-ksni` 时该设置无效）。至于落盘之后是「把路径交给 indicator 进程」还是别的机制，属于 `tray-icon` crate 内部实现，**未核对**。`set_show_menu_on_left_click` / `set_show_menu_on_right_click` 在 `#[cfg(any(target_os = "macos", windows))]` 里（[mod.rs:799-814](../../../tauri/crates/tauri/src/tray/mod.rs#L799-L814)），Linux 两条实现都是空操作——菜单由 indicator/ksni 自己弹（这一点与 [mod.rs:63-71](../../../tauri/crates/tauri/src/tray/mod.rs#L63-L71) 里「右键出菜单」的描述一致）。

### 8. 平台分叉：macOS app menu 与 Windows common-controls-v6

**macOS。** `enable_macos_default_menu` 默认 `true`（[app.rs:1812](../../../tauri/crates/tauri/src/app.rs#L1812)）。`build()` 一开始就判断：如果用户没设 menu 且开关开着，就塞一个默认菜单工厂进去（[app.rs:2538-2543](../../../tauri/crates/tauri/src/app.rs#L2538-L2543)）。默认菜单内容在 [menu/menu.rs:134-233](../../../tauri/crates/tauri/src/menu/menu.rs#L134-L233)，里面全是 `#[cfg]`：Linux 不建 "File" 子菜单（[menu/menu.rs:189-195](../../../tauri/crates/tauri/src/menu/menu.rs#L189-L195)），macOS 才建 app 子菜单和 "View"，非 macOS 才在 Help 里塞 `about`。

macOS 的 app menu 安装路径与其它平台完全不同：不是逐个 window，而是 `init_app_menu`（[app.rs:2894-2910](../../../tauri/crates/tauri/src/app.rs#L2894-L2910)）调 `menu.inner().init_for_nsapp()`，再按 `WINDOW_SUBMENU_ID`（`"__tauri_window_menu__"`）和 `HELP_SUBMENU_ID`（`"__tauri_help_menu__"`）两个魔法常量（[menu/menu.rs:17-19](../../../tauri/crates/tauri/src/menu/menu.rs#L17-L19)）把对应 Submenu 交给 AppKit。这两个常量是 tauri 与用户的隐含契约：id 写错就静默失去 Window/Help 的系统行为。

对应地，`Window::set_menu` / `remove_menu` 在 macOS 上是 no-op（[window/mod.rs:1385-1390](../../../tauri/crates/tauri/src/window/mod.rs#L1385-L1390)），文档直接说「macOS 上菜单是 app 级的，请用 `AppHandle::set_menu`」。

**Windows。** `common-controls-v6` 在默认 features 里（[Cargo.toml:186-200](../../../tauri/crates/tauri/Cargo.toml#L186-L200)），同时喂给 `muda`、`tray-icon`、`tauri-runtime-wry` 三家。`lib.rs` 第 14 行说明其用途：「mainly for the predefined `about` menu item」——Common Controls v6 才让 `about` 走原生 `TaskDialog`。这就是为什么 `PredefinedMenuItem::about` 在 Windows 上长得像系统关于框、在 Linux 上只是个普通菜单项。

Windows 还有一处 stash 的真实用武之地：msg_hook 里遍历 `manager.menu.menus` 全部菜单，逐个 `TranslateAcceleratorW`（[app.rs:2591-2608](../../../tauri/crates/tauri/src/app.rs#L2591-L2608)）。stash 在 Windows 上是加速键路由表；在 Linux 上它只是保活。

### 9. stash 机制：`remove_menu_from_stash_by_id` 到底在防什么

三个函数：`insert_menu_into_stash`（[manager/menu.rs:55-59](../../../tauri/crates/tauri/src/manager/menu.rs#L55-L59)）、`menus_stash_lock`（[manager/menu.rs:43-45](../../../tauri/crates/tauri/src/manager/menu.rs#L43-L45)）、`remove_menu_from_stash_by_id`（[manager/mod.rs:735-745](../../../tauri/crates/tauri/src/manager/mod.rs#L735-L745)）。

`menus: Arc<Mutex<HashMap<MenuId, Menu<R>>>>` 是一个**额外的强引用注册表**。`AppHandle::set_menu` → `insert_menu_into_stash` + `menu_lock().replace(...)` + 给每个窗口 `set_menu`（[app.rs:1092-1124](../../../tauri/crates/tauri/src/app.rs#L1092-L1124)）；`Window::set_menu` 同样先入 stash 再 `init_for_gtk_window` / `init_for_hwnd_with_theme`（[window/mod.rs:1390-1424](../../../tauri/crates/tauri/src/window/mod.rs#L1390-L1424)）。

删除时**不是无条件删**：

```rust
let is_used_by_a_window = windows.values().any(|w| w.is_menu_in_use(id));
if !(self.menu.is_menu_in_use(id) || is_used_by_a_window) {
  self.menu.menus_stash_lock().remove(id);
}
```

[manager/mod.rs:735-745](../../../tauri/crates/tauri/src/manager/mod.rs#L735-L745)。含义是：`AppHandle::remove_menu` 先把 app 级引用摘掉，但如果还有窗口挂着同一个菜单（`Window::is_menu_in_use`，[window/mod.rs:1370-1376](../../../tauri/crates/tauri/src/window/mod.rs#L1370-L1376)），就不能让它离开 stash。反过来 `Window::remove_menu` 也会调它，此时因为 app 级可能还挂着，同样不会删。

所以 stash 的语义是「仍然挂在某个原生窗口/应用上的菜单，必须被 Rust 侧强引用着」——因为 GTK 与 HWND 都只持有裸指针语义的宿主关系，Rust 侧一旦把 `Menu<R>` 全 drop，原生菜单就成悬垂。文档注释说它「mainly used to access `Menu::haccel`」（[manager/menu.rs:22-25](../../../tauri/crates/tauri/src/manager/menu.rs#L22-L25)），只说了一半：Windows 加速键路由确实靠它，Linux 上它就是纯保活。

### 10. 前端通道的建立与拆除

`new` 命令签名是 `(ResourceId, MenuId)` + 一个 `handler: Channel<MenuId>` 参数（[plugin.rs:391-399](../../../tauri/crates/tauri/src/menu/plugin.rs#L391-L399)）。建完项后统一 `channels.0.lock().unwrap().insert(id.clone(), handler)`（[plugin.rs:496](../../../tauri/crates/tauri/src/menu/plugin.rs#L496)）。子项（Submenu 内嵌的项）走另一条：payload 里自带 `handler: Option<JavaScriptChannelId>`，由 `channel_on(webview)` 现场造 `Channel` 再插表（[plugin.rs:172-180](../../../tauri/crates/tauri/src/menu/plugin.rs#L172-L180)）。

拆除在 `Menu`/`MenuItem` 等所有 5 个类型的 `Drop` 里（宏展开，[mod.rs:81-93](../../../tauri/crates/tauri/src/menu/mod.rs#L81-L93)）：`remove_menu_item_event(self.inner.id())` + `remove_menu_channel(&app_handle, self.inner.id())`。`remove_menu_channel` 就是 `HashMap::remove`（[plugin.rs:924-926](../../../tauri/crates/tauri/src/menu/plugin.rs#L924-L926)）。

于是前端有一个隐含生命周期规则：**JS 侧必须一直持有 `MenuItem` 对象**。`packages/api/src/menu.ts` 的模块注释也直说「Menus live on the Rust side, the frontend only holds handles to them, so keep a reference to a menu for as long as it is in use」。JS 对象被 GC、`close()` 掉，或 `rid` 被释放 → Rust 侧最后一份 `Arc` 落地 → `Drop` → channel 被移除 → 之后点击这个项，前端再也收不到任何东西。

---

## handoff

**与 06 事件系统的边界（三条，互不重叠）：**

1. **通道不同。** 06 的事件系统是 `Emitter::emit` / `emit_to`（[lib.rs:963-987](../../../tauri/crates/tauri/src/lib.rs#L963-L987)）→ `EventTarget` 路由 → JS 侧 `listen()`，是一条**命名事件**总线，前端可主动订阅任何名字。菜单/托盘**完全不用它**：`grep -rn "emit" crates/tauri/src/menu/ crates/tauri/src/tray/` 无任何 `emit` 调用。菜单→前端只有 `Channel<MenuId>`（点对点、按 `rid` 生命周期绑定）。
2. **事件名不同。** 06 的 `RunEvent` 里确实有 `MenuEvent` / `TrayIconEvent` 两个变体（[lib.rs:264-272](../../../tauri/crates/tauri/src/lib.rs#L264-L272)），但它们是 **Rust 侧**的 `RunEvent`，给 `App::run(|app, event| ...)` 和插件 `on_event` 用的，不会变成 JS 的 `listen("tauri://menu")`。JS 侧没有对应的 TauriEvent 常量。
3. **可以自己桥接。** 如果确实需要「前端用事件总线收菜单点击」，正确做法是在 Rust 回调里显式 `app.emit("my-menu", event.id())`。这一步 tauri 不做，也不该由 tauri 做——因为 `on_menu_event` 是全局广播，自动桥接会把这层语义强加给所有 app。06 的 `Emitter` 是本 crate 唯一的跨端广播原语，菜单层只是它的**上游**。

**给后续子系统的注意项：**

- `EventLoopMessage` 是本 crate 的 winit 用户事件类型，`tauri-runtime` / `tauri-runtime-wry` 都按它泛型化。任何新 UI 构件要回主线程，都得往这个枚举加变体（`lib.rs:264`）。
- `manager/{window,webview}.rs` 与本文的耦合点是 `prepare_window_menu_creation_handler`（[manager/menu.rs:61-98](../../../tauri/crates/tauri/src/manager/menu.rs#L61-L98)），它返回一个 `Fn(tauri_runtime::window::RawWindow)` 给 `runtime.create_window`（调用点 [window/mod.rs:401-413](../../../tauri/crates/tauri/src/window/mod.rs#L401-L413)）。窗口子系统若要改 raw handle 传递方式，这个是直接受影响点。
- `on_window_close`（[manager/mod.rs:681-683](../../../tauri/crates/tauri/src/manager/mod.rs#L681-L683)）会清掉该窗口的菜单监听器，窗口销毁路径修改时要保住这一行。

---

## 读源码时的坑

1. **`Window::on_menu_event` 不是「这个窗口的菜单事件」，而是「任何菜单事件 + 一个窗口参数」。**
   [app.rs:3008-3012](../../../tauri/crates/tauri/src/app.rs#L3008-L3012) 是 `for (label, listener) in event_listeners` —— 遍历**所有**已注册窗口的监听器，只把 label 拿去 `get_window()` 换出 `Window` 句柄，**完全没有 `if event.id 属于这个窗口的菜单` 之类的判断**。而 `MenuEvent` 本身只有一个 `id` 字段（[mod.rs:28-31](../../../tauri/crates/tauri/src/menu/mod.rs#L28-L31)），压根不带窗口信息，想做这个判断也做不到。三个窗口各注册一个 `on_menu_event`，点一次菜单 → 三个回调各跑一次。对比托盘那条路（[app.rs:3026-3028](../../../tauri/crates/tauri/src/app.rs#L3026-L3028)）是 `tray_by_id(e.id())` 精确路由的，两边行为不对称。

2. **托盘的 `on_menu_event` 不是托盘的监听器，是全局菜单监听器。**
   `TrayIconBuilder::on_menu_event` 被存进 `on_menu_event` 字段（[mod.rs:408-414](../../../tauri/crates/tauri/src/tray/mod.rs#L408-L414)），然后在 `register` 里 `push` 到 `app_handle.manager.menu.global_event_listeners`（[mod.rs:519-527](../../../tauri/crates/tauri/src/tray/mod.rs#L519-L527)）。也就是说：一个 app 菜单点击会触发所有托盘的 menu 回调；两个托盘各注册一个，点一次托盘菜单按钮的回调会跑两次。文档自己在 [mod.rs:397-406](../../../tauri/crates/tauri/src/tray/mod.rs#L397-L406) 承认了这点，还提醒「同一个 handler 既注册在 Builder 又注册在托盘，每次事件跑两次」。要按托盘过滤只能自己比 `MenuEvent::id` 与该项的 id。

3. **channel 是「一个 Rust 对象一个」的，容器和叶子各算各的；前端回调的生命周期因此绑在最内层的那个 `Arc` 上。**
   `Drop` 里写的是 `remove_menu_channel(&self.app_handle, self.inner.id())`（[mod.rs:83-84](../../../tauri/crates/tauri/src/menu/mod.rs#L83-L84)）。而 `MenuChannels` 的插入点是 `new` 命令末尾的 `channels.0.lock().unwrap().insert(id.clone(), handler)`（[plugin.rs:496](../../../tauri/crates/tauri/src/menu/plugin.rs#L496)）——它在 `match kind` **之外**，所以 `ItemKind::Menu` / `Submenu` / 叶子项**全都**会以**自己的 id** 拿到一条 channel（[plugin.rs:402-499](../../../tauri/crates/tauri/src/menu/plugin.rs#L402-L499)）；子项则由各自的 payload `handler` 单独插入（[plugin.rs:172-180](../../../tauri/crates/tauri/src/menu/plugin.rs#L172-L180)）。于是表里同时存在「Menu 的 id → Menu 的 channel」和「每个子项的 id → 每个子项的 channel」。

   但 `MenuEvent` 携带的永远是**被点击的叶子项**的 id（[mod.rs:28-31](../../../tauri/crates/tauri/src/menu/mod.rs#L28-L31)），所以 Menu 自己那条 channel 实际只在极少数情况下被用到，真正跑起来的是叶子项那条。反过来说：容器 `Drop` 时 `MenuInner.items: Mutex<Vec<MenuItemKind<R>>>` 这个镜像（[mod.rs:170](../../../tauri/crates/tauri/src/menu/mod.rs#L170)）会随 `MenuInner` 一起 drop，Vec 里每个 `MenuItemKind` 的 `Arc` 落地、各自 `Drop` 再跑一遍，**子项的 channel 是被这一层连锁 drop 摘掉的**，不是被 `Menu` 那一次 `remove_menu_channel` 摘掉的。

   这解释了两件看起来矛盾的事：(a) 托盘菜单 `TrayIconBuilder::menu` 用的是 `inner_context_owned()` 克隆出的 **muda** 菜单（[tray/mod.rs:245-248](../../../tauri/crates/tauri/src/tray/mod.rs#L245-L248) 与 [menu/menu.rs:78-80](../../../tauri/crates/tauri/src/menu/menu.rs#L78-L80)），原生菜单在 `Menu<R>` drop 后依然存在，但前端 action 已经收不到了；(b) Linux 上「菜单一旦设给托盘就不能移除或替换」（[tray/mod.rs:240-248](../../../tauri/crates/tauri/src/tray/mod.rs#L240-L248)）——因为托盘握着的是自己那份克隆，`set_menu(None)` 也撤不回来。

4. **`item_event_listeners` 的键是 `MenuId`，同 ID 后注册的覆盖先注册的，且用 Weak 防泄漏。**
   `on_menu_item_event` 里 `listeners.insert(id, listener)`（[manager/menu.rs:123-128](../../../tauri/crates/tauri/src/manager/menu.rs#L123-L128)）——立刻丢弃返回值 `previous` 的同时还刻意先 `drop(listeners)` 再 `drop(previous)`，因为 handler 的捕获可能持有菜单项，在持锁时析构会重入 `remove_menu_item_event`。builder 文档明写「Items with the same ID share a handler registration; the last handler registered for that ID is used」([builders/normal.rs:71-75](../../../tauri/crates/tauri/src/menu/builders/normal.rs#L71-L75))。`MenuItemEventListener.item` 是 `Weak<dyn Send+Sync>`，`dispatch` 时 `upgrade` 失败就静默跳过（[manager/menu.rs:116-120](../../../tauri/crates/tauri/src/manager/menu.rs#L116-L120)）——所以「项还在但 handler 没跑」的常见原因是项被 drop 了，而不是 id 写错。`remove_menu_item_event` 更绕：只有当 `listener.item.strong_count() == 0` 才真的 remove（[manager/menu.rs:145-158](../../../tauri/crates/tauri/src/manager/menu.rs#L145-L158)），防止「一个新项复用了旧项的 id」时把新项的 handler 删掉。

5. **`PredefinedMenuItem` 点击不一定产生 `MenuEvent`。**
   这五个类型共用同一套 `Drop` 和同一套 `IsMenuItem`（[mod.rs:139-156](../../../tauri/crates/tauri/src/menu/mod.rs#L139-L156)），但 `PredefinedMenuItem` 的行为由 OS 决定：`Copy`/`Cut`/`Paste`/`Undo` 在 Windows 上是发给焦点控件，`Quit` 直接退进程，`Separator` 根本不可点。而 `set_enabled` / `set_accelerator` 对这些项直接返回 `UnexpectedMenuKind`（[plugin.rs:807-839](../../../tauri/crates/tauri/src/menu/plugin.rs#L807-L839) 用 `do_menu_item!` 的 `!Predefined` / `!Predefined | !Submenu` 排除）。别指望能用 `on_menu_event` 抓到 predefined 项的点击。

6. **`TrayIconEvent::from` 里有一个 `todo!()`。**
   [tray/mod.rs:200](../../../tauri/crates/tauri/src/tray/mod.rs#L200)：`_ => todo!()`。`TrayIconEvent` 自己标了 `#[non_exhaustive]`（[tray/mod.rs:74](../../../tauri/crates/tauri/src/tray/mod.rs#L74)），但转换时对 `tray_icon::TrayIconEvent` 的任何未知变体是 **panic 而不是忽略**。上游 `tray-icon` 加一个变体，这里就变成运行时崩溃——这是升级 `tray-icon` 时的真实雷点。
