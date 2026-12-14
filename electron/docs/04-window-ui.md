---
doc_id: FLOW-04
title: 窗口家族（NativeWindow / NativeWindowViews / NativeWindowMac / BaseWindow / BrowserWindow）与 shell/browser/ui 的 UI 组件
owner: electron-window
status: done
confidence: high
repo: /home/edwin/SourceCode/electron
version: main (0.0.0-development)
commit: ef0697109f
scope_in:
  - "NativeWindow 抽象基类 + NativeWindowViews（Win/Linux）+ NativeWindowMac（macOS，含 app shim 的 NativeWindowMacRemote）三份平台实现、NativeWindow::Create 的两个平台定义、electron_api_base_window.cc 的 BaseWindow、electron_api_browser_window.cc 的 BrowserWindow、View/WebContentsView、shell/browser/ui/ 六个子目录（cocoa/views/win/gtk/x/webui）与根目录组件（菜单、Tray、对话框、InspectableWebContents）、window_list.cc、window-all-closed 到 app.quit 的默认退出链"
scope_out:
  - "页面内容本身：content::WebContents 的创建参数、导航、will-navigate/did-finish-load、file:// 与自定义协议、<webview> guest view（见 FLOW-05）；绑定层机制 NODE_LINKED_BINDING_CONTEXT_AWARE 宏与五张注册表如何把 C++ 变成 JS 对象（见 FLOW-02）"
entry_anchor: "NativeWindow::Create @ shell/browser/native_window.h:73"
exit_anchor:  "NODE_LINKED_BINDING_CONTEXT_AWARE @ shell/browser/api/electron_api_browser_window.cc:440"
handoff:
  - anchor: H-NATIVE-WINDOW
    peer: FLOW-05
    dir: out
  - anchor: H-MAIN-PARTS
    peer: FLOW-01
    dir: in
open_questions:
  - "H-NATIVE-WINDOW 的双向闭合在 `--doc 04` 口径下**结构性不可达成**：verify_structure.py 的 discover_docs(only) 会把不在 `04*` 里的文档全部过滤掉，因此 FLOW-05 的回执行永远不会进 declared 集合。这与 FLOW-06 声明 H-IPC-MOJOM -> FLOW-07/out 时遇到的是同一个脚本口径问题（06 交付时同样报 1 条）。按 plan.md 第三节该锚点是严格一对一，本轮不做规避（不改成广播、不自造 anchor），如实保留并在第 6 节给出证明实验。FLOW-05 交付时需在其 front-matter 声明 `H-NATIVE-WINDOW -> FLOW-04/in`，且校验需用不带 --doc 的全量模式才能闭合。"
  - "NativeWindow 上有**两个**窗口 id 计数器且都自增：`window_id_`（native_window.h:529 的 `next_id_` + 530 的初始化）与 `base_window_id_`（由 api::BaseWindow 传入，源头是 TrackableObjectBase 的 `next_id_`）。两者数值通常不同（前者含 GPU/菜单等其它 NativeWindow 消费者）。`window_id()` 仅被 accessibility_ui.cc 使用，`base_window_id()` 被 devtools_manager_delegate.cc 与 BrowserWindow::From 使用。为何不统一、是否有意让 accessibility UI 的 session id 与 JS 侧 id 解耦，仓库内无注释说明，标注「未确认」。"
  - "`TOOLKIT_VIEWS` 这个宏在 electron_api_base_window.cc:157 等 7 处决定是否编译图标/控件相关分支，但本仓库 BUILD.gn 与 build/*.gni 里 grep 不到它的定义，推测由上游 `//ui/views` 的 public config 注入；上游源码树不在 /home/edwin/SourceCode 下，未能逐行确认注入点，标注「未确认」。"
  - "macOS app shim 路径（NativeWindowMacRemote，native_window_mac_remote.mm 1,070 行）只在这次为确认 NativeWindow::Create 的第二个分支而扫了入口；其 remote_cocoa ApplicationHost 的跨进程窗口代理语义未细读，标注「未确认」。"
  - "Linux 上 gtk 子目录的定位由「谁 include 它」反推得出（只有 status_icon_gtk.cc 与 freedesktop_nav_button_provider.cc 两个消费者），窗口壳本身完全走 views；但 gtk_util.h 另有 7 个消费者（含 message_box_gtk.cc、browser_linux.cc），说明 GTK 并未被完全排除在 Linux 的 UI 栈之外，两者的边界是否有意设计未确认。"
---

# 窗口家族与 `shell/browser/ui` 的 UI 组件（04-window-ui）

> 范围：**只讲「窗口这一层」**——`NativeWindow` 抽象基类与它的两个平台实现、
> `BaseWindow` / `BrowserWindow` 两代 JS API 的 C++ 宿主、`View` / `WebContentsView` 的内容承载、
> `shell/browser/ui/` 下的菜单 / Tray / 对话框 / DevTools 宿主，以及窗口关闭到进程退出的收尾链。
> 页面里加载了什么、怎么导航，是 FLOW-05（`05-webcontents-navigation.md`，本轮尚未产出）的事。
>
> 源码根 `/home/edwin/SourceCode/electron`，分支 `main`，commit `ef0697109f`。
> **锚点写法** `[文件名:行号](../../../electron/相对路径#L行号)`，从
> `source_learn/electron/docs/` 起算，VSCode 内 Ctrl+点击可直接跳转。
> 所有命令禁用 `npx`（仓库 `CLAUDE.md` 硬规则）。

---

## 1. 一句话总览

Electron 的「窗口」是**四层套娃**：JS 侧 `BrowserWindow` 继承 `BaseWindow`（prototype 链来自 C++
的 `FunctionTemplate::Inherit`），`BaseWindow` 持有一个 `std::unique_ptr<NativeWindow>`，
`NativeWindow` 是纯虚基类，真正落地的只有 `NativeWindowViews`（Windows/Linux）与
`NativeWindowMac`（macOS）两个子类——**`NativeWindow::Create` 在代码树里有两份定义，靠
`filenames.gni` 的变量把其中一份排除出编译**，这是理解本层最关键的机制点。

四层各自的职责边界非常干净：

| 层 | 类 | 拥有什么 | 不知道什么 |
| --- | --- | --- | --- |
| JS 包装（C++ 侧） | `api::BaseWindow` / `api::BrowserWindow` | `NativeWindow` 实例、`content_view_`、`menu_`、JS 自引用 `self_ref_` | 平台窗口怎么画 |
| 平台抽象 | `NativeWindow` | `widget_`、尺寸约束、观察者表、两个 id 计数器 | JS 对象长什么样 |
| 平台实现 | `NativeWindowViews` / `NativeWindowMac` | `views::Widget`（两平台都有）+ 平台 `native_widget`（`ElectronDesktopWindowTreeHostLinux` / `ElectronDesktopNativeWidgetAura` / `ElectronNativeWidgetMac`）、原生 frame | 窗口里有没有 web 内容 |
| 内容承载 | `api::View` / `api::WebContentsView` | `views::View` 树、`WebContents` 包装 | 自己被挂到哪个窗口 |

两个反直觉之处，先摆在这里：

1. **`BrowserWindow` 不是「`BaseWindow` 的一种」，而是「`BaseWindow` 加一个 primary WebContentsView」。**
   C++ 里是 `class BrowserWindow : public BaseWindow`
   （[electron_api_browser_window.h:21](../../../electron/shell/browser/api/electron_api_browser_window.h#L21)），
   但构造时 `BaseWindow` 先把自己的 `SetContentView(View::Create(isolate))` 装好
   （[electron_api_base_window.cc:155](../../../electron/shell/browser/api/electron_api_base_window.cc#L155)），
   `BrowserWindow` 再把 `WebContentsView` **插到同一个 `GetContentsView()` 的最前面（索引 0）**，
   于是两者是**兄弟而不是父子**
   （[electron_api_browser_window.cc:110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110)），
   好处是用户往 `BaseWindow.contentView` 里加的东西会画在 web 内容**之上**。
2. **`id` 在窗口销毁后仍可读，是 JS 侧主动抄了一份。** C++ 的 `id` 是 `BaseWindow` 上一个
   绑定到 `GetID()` 的 property
   （[electron_api_base_window.cc:1268](../../../electron/shell/browser/api/electron_api_base_window.cc#L1268)），
   而 `MarkDestroyed()` 会把 wrapper 的 internal field 清空
   （[electron_api_base_window.cc:218](../../../electron/shell/browser/api/electron_api_base_window.cc#L218)），
   之后任何方法都会抛 `Object has been destroyed`
   （[function_template.cc:32](../../../electron/shell/common/gin_helper/function_template.cc#L32)）。
   所以 `lib/browser/api/browser-window.ts` 在构造期就把当时的 `this.id` 值
   **重定义成一个普通 data property**
   （[browser-window.ts:13](../../../electron/lib/browser/api/browser-window.ts#L13)）。

---

## 2. 时序图

### 2.1 建窗：从 `new BrowserWindow()` 到第一帧窗口上屏

```mermaid
flowchart TD
  subgraph JS["① JS 层（lib/browser/api/）"]
    J1["require('electron').BrowserWindow<br/>module-list.ts:9"]
    J2["browser-window.ts:4<br/>process._linkedBinding('electron_browser_window')"]
    J3["C++ New() 返回实例后<br/>WrappableBase::InitWith 回调 _init<br/>wrappable.cc:52"]
    J4["browser-window.ts:13<br/>Object.defineProperty(this, 'id')"]
  end

  subgraph API["② C++ API 层（shell/browser/api/）"]
    A1["BrowserWindow::New<br/>electron_api_browser_window.cc:367"]
    A2["BrowserWindow::BrowserWindow<br/>electron_api_browser_window.cc:29"]
    A3["BaseWindow::BaseWindow<br/>electron_api_base_window.cc:130"]
    A4["WebContentsView::Create<br/>electron_api_browser_window.cc:76"]
    A5["window()->InitPrimaryWebContentsView<br/>electron_api_browser_window.cc:86"]
    A6["GetContentsView()->AddChildViewAt(view, 0)<br/>electron_api_browser_window.cc:110"]
    A7["window()->InitFromOptions<br/>electron_api_browser_window.cc:114"]
  end

  subgraph NW["③ 平台抽象 + 平台实现"]
    N1["NativeWindow::Create<br/>native_window.h:73"]
    N2{"哪一份定义被编进来？"}
    N3["NativeWindowViews<br/>native_window_views.cc:2135"]
    N4["NativeWindowMac<br/>native_window_mac.mm:1888"]
    N5["NativeWindow::NativeWindow<br/>native_window.cc:95<br/>base_window_id_ 落地 + WindowList::AddWindow"]
    N6["views::Widget::Init<br/>native_window_views.cc:340"]
    N7["views::Widget::Init（同一个 API）<br/>native_window_mac.mm:195<br/>native_widget = ElectronNativeWidgetMac"]
  end

  subgraph CT["④ 内容承载（FLOW-05 的入口）"]
    C1["WebContentsView::Create<br/>electron_api_web_contents_view.cc:504"]
    C2["WebContents::InitWithWebContents<br/>electron_api_web_contents.cc:2033"]
    C3["InspectableWebContents 构造<br/>inspectable_web_contents.cc:539 后"]
    C4["WebContentsViewHost 领养 InspectableView<br/>electron_api_web_contents_view.cc:214"]
  end

  J1 --> J2 --> A1 --> A2
  A2 --> A3
  A3 --> N1 --> N2
  N2 -->|"Win / Linux"| N3 --> N5
  N2 -->|"macOS"| N4 --> N5
  N5 --> N6
  N5 --> N7
  A3 -->|"SetContentView(View::Create)"| A6
  A2 --> A4 --> C1
  C1 --> C2 --> C3 --> C4
  A4 -->|"GetWebContents()"| A5
  A5 --> A6
  A6 --> A7
  A7 -->|"外层构造函数返回"| J3
  J3 --> J4
```

### 2.2 关窗与退出：`window-all-closed` 那条默认链

```mermaid
flowchart TD
  S1["用户点关闭按钮<br/>NativeWindow::NotifyWindowCloseButtonClicked<br/>native_window.cc:558"]
  S2{"观察者里有人 preventDefault？"}
  S3["BrowserWindow::OnCloseButtonClicked<br/>electron_api_browser_window.cc:183<br/>永远先 prevent_default = true，转去跑 beforeunload"]
  S4["NativeWindowViews::CloseImmediately<br/>native_window_views.cc:594 / NativeWindowMac::Close<br/>native_window_mac.mm:349"]
  S5["平台销毁回调<br/>views: OnWidgetDestroyed native_window_views.cc:1974<br/>mac: windowWillClose electron_ns_window_delegate.mm:376"]
  S6["NativeWindow::NotifyWindowClosed<br/>native_window.cc:576<br/>is_closed_ = true"]
  S7["WindowList::RemoveWindow<br/>window_list.cc:56"]
  S8{"windows_ 空了？"}
  S9["WindowListObserver::OnWindowAllClosed<br/>window_list.cc:61"]
  S10["Browser::OnWindowAllClosed<br/>browser.cc:330"]
  S11{"is_exiting_ / is_quitting_？"}
  S12["Shutdown / NotifyAndShutdown<br/>browser.cc:169 / browser.cc:303"]
  S13["observers_ 通知<br/>含 api::App"]
  S14["App::OnWindowAllClosed<br/>electron_api_app.cc:606<br/>Emit('window-all-closed')"]
  S15["init.ts:89 默认监听器<br/>listenerCount === 1 → app.quit()"]
  S16["Browser::Quit<br/>browser.cc:123"]
  S17["WindowList::CloseAllWindows<br/>window_list.cc:80"]

  S1 --> S2
  S2 -->|"是"| X1["WindowCloseCancelled 并返回"]
  S2 -->|"否"| S3 --> S4 --> S5 --> S6 --> S7 --> S8
  S8 -->|"否"| END1["什么都不发生"]
  S8 -->|"是"| S9 --> S10 --> S11
  S11 -->|"正在退出"| S12
  S11 -->|"否"| S13 --> S14 --> S15 --> S16 --> S17
  S17 -.->|"逐个 Close()"| S4
```

图里最容易被误读的两条边：

1. **`OnCloseButtonClicked` 把 `prevent_default` 设成 `true` 是刻意的**
   （[electron_api_browser_window.cc:183](../../../electron/shell/browser/api/electron_api_browser_window.cc#L183)）：
   它不直接关窗，而是先给页面一次 `beforeunload` 的机会；页面真同意后由
   `content::WebContents::Close()` → `WebContentsDestroyed()` →
   `CloseImmediately()` 绕回来
   （[electron_api_browser_window.cc:139](../../../electron/shell/browser/api/electron_api_browser_window.cc#L139)）。
   所以「点关闭 → 窗口没关」不是 bug，是 `preventDefault` 的正常路径。
2. **`window-all-closed` 的默认监听器只在「没有人也监听」时才退出**
   （[init.ts:90](../../../electron/lib/browser/init.ts#L90)）：
   `app.listenerCount('window-all-closed') === 1` 判断的是「除去我这个内置监听器之外还有没有别人」。
   用户只要自己 `app.on('window-all-closed', ...)`，内置这个就自动弃权，`app.quit()` 不再发生。
   这也是 macOS 上「关掉所有窗口应用仍在 Dock 里」的实现方式——不是平台特判，而是
   应用自己注册了监听器。

---

## 3. 分阶段详解

### 3.0 规模与文件清单（实测）

窗口这一层的七个核心文件，加起来 8,972 行：

| 文件 | 行数 | 归属 |
| --- | ---: | --- |
| [native_window.h](../../../electron/shell/browser/native_window.h) | 663 | 平台无关抽象 |
| [native_window.cc](../../../electron/shell/browser/native_window.cc) | 1,250 | 平台无关实现（尺寸约束、观察者扇出、`InitFromOptions`） |
| [native_window_views.h](../../../electron/shell/browser/native_window_views.h) | 426 | Win/Linux |
| [native_window_views.cc](../../../electron/shell/browser/native_window_views.cc) | 2,142 | Win/Linux |
| [native_window_views_win.cc](../../../electron/shell/browser/native_window_views_win.cc) | 819 | 仅 Windows（`PreHandleMSG`、taskbar、DPI） |
| [native_window_mac.h](../../../electron/shell/browser/native_window_mac.h) | 326 | macOS |
| [native_window_mac.mm](../../../electron/shell/browser/native_window_mac.mm) | 1,900 | macOS |
| [native_window_mac_remote.h](../../../electron/shell/browser/native_window_mac_remote.h) + `.mm` | 269 + 1,070 | macOS app shim |
| [native_window_observer.h](../../../electron/shell/browser/native_window_observer.h) | 107 | 观察者接口 |

`shell/browser/ui/` 实测 **152 个文件 / 22,861 行**，分布如下（这个分布是本文 3.6 节的事实基础）：

| 位置 | 文件 | 行数 | 谁在用 |
| --- | ---: | ---: | --- |
| 根目录（`ui/*.cc`, `ui/*.h`） | 63 | 9,929 | 跨平台组件：菜单 model、Tray、对话框、DevTools、拖拽 |
| `ui/cocoa/` | 26 | 4,131 | 仅 macOS（`lib_sources_mac`） |
| `ui/views/` | 39 | 5,214 | 非 macOS（`lib_sources_views`）+ Linux X11 |
| `ui/win/` | 14 | 2,234 | 仅 Windows（`lib_sources_win`） |
| `ui/gtk/` | 6 | 607 | 仅 Linux（`lib_sources_linux`），**只服务于 Tray/菜单** |
| `ui/x/` | 2 | 117 | 仅 Linux 且 `ozone_platform_x11`（`lib_sources_linux_x11`） |
| `ui/webui/` | 2 | 629 | 全平台（`accessible` 页面） |

### 3.1 四层类布局：谁继承谁

```
views::WidgetDelegate
   └── NativeWindow                        native_window.h:63（纯虚，34 个 = 0 的接口）
         ├── NativeWindowViews             native_window_views.h:52   （Win/Linux）
         └── NativeWindowMac               native_window_mac.h:32     （macOS）
               └── NativeWindowMacRemote   native_window_mac_remote.h:46（app shim）

gin_helper::TrackableObject<BaseWindow>
   └── BaseWindow                          electron_api_base_window.h:40
         └── BrowserWindow                 electron_api_browser_window.h:21

gin::Wrappable<View>
   └── View                                electron_api_view.h:54
         └── WebContentsView               electron_api_web_contents_view.h:31
```

**`NativeWindow : public views::WidgetDelegate`**
（[native_window.h:63](../../../electron/shell/browser/native_window.h#L63)）是这一层唯一的
「借用 Chromium 生态」的地方：`WidgetDelegate` 是 `views::Widget`（Chromium 自己的窗口抽象）
的回调接口，Electron 把 `NativeWindow` 本身作为 `Widget` 的 delegate 传进去
（`params.delegate = this`，[native_window_views.cc:294](../../../electron/shell/browser/native_window_views.cc#L294)）。
于是 `views::Widget` 的生命周期事件（`OnWidgetDestroyed` 等）会回调到 `NativeWindowViews`，
再由它扇出给 Electron 自己的 `NativeWindowObserver`。

**修正一个常见误判**：macOS **同样**走 `views::Widget`。`NativeWindowMac` 构造时也调
`widget()->Init(std::move(params))`
（[native_window_mac.mm:195](../../../electron/shell/browser/native_window_mac.mm#L195)），
区别只在 `params.native_widget` 换成了 `ElectronNativeWidgetMac`
（[L193](../../../electron/shell/browser/native_window_mac.mm#L193)），
再由它产出 `ElectronNSWindow`，最后才缓存成 `window_`
（[L198](../../../electron/shell/browser/native_window_mac.mm#L198)）。
源码里那句 TODO 说得很直白：「Create `views::Widget` and assign `window_` with it.
TODO(zcbenz): Get rid of the `window_` in future.」
（[L180](../../../electron/shell/browser/native_window_mac.mm#L180)）——
即 `window_` 是历史包袱，`views::Widget` 才是两平台共同的正主。

**`BaseWindow : public gin_helper::TrackableObject<BaseWindow>, private NativeWindowObserver`**
（[electron_api_base_window.h:40](../../../electron/shell/browser/api/electron_api_base_window.h#L40)）
两个父类各给一样东西：`TrackableObject` 给**弱表 + 自增 id**
（后面 3.2 节讲），`NativeWindowObserver` 给**窗口事件的反向通道**（`private` 继承，
所以 C++ 外部只能通过 `NativeWindow::AddObserver` 注册，不能直接调虚函数）。

**`BrowserWindow : public BaseWindow, private content::WebContentsObserver,
private ExtendedWebContentsObserver`**
（[electron_api_browser_window.h:21](../../../electron/shell/browser/api/electron_api_browser_window.h#L21)）：
第三个父类是 Electron 自己的扩展观察者，用来接 `OnSetContentBounds`（页面里
`window.resizeTo()`）、`OnActivateContents`、`OnPageTitleUpdated`。
注意 `BrowserWindow` **不拥有** `NativeWindow`——它用 `BaseWindow::window()` 借用，
`window_` 是 `BaseWindow` 的成员。

### 3.2 `BaseWindow` 构造：`base_window_id` 到底谁分配

四步，顺序不能换：

#### 第 1 步：id 来自 `TrackableObjectBase` 的静态计数器

```cpp
static inline int32_t next_id_ = 0;
const int32_t weak_map_id_ = ++next_id_;
```
（[trackable_object.h:39](../../../electron/shell/common/gin_helper/trackable_object.h#L39) 起）

也就是说 **id 不是 `NativeWindow` 分配的，而是 `BaseWindow` 这个 C++ 包装对象一构造就拿到**。
`BaseWindow::GetID()` 只是把它转出去：
`[[nodiscard]] constexpr int32_t GetID() const { return weak_map_id(); }`
（[electron_api_base_window.h:214](../../../electron/shell/browser/api/electron_api_base_window.h#L214)）。

为什么用「构造即分配」而不是「窗口创建成功后分配」：因为这个 id 同时是
**弱表（`KeyWeakMap<int32_t>`）的 key**，`fromId()` 要靠它反查
（[trackable_object.h:70](../../../electron/shell/common/gin_helper/trackable_object.h#L70)
的 `FromWeakMapID`）。id 必须在对象第一次对 JS 可见之前就确定。

#### 第 2 步：`BaseWindow` 构造里创建 `NativeWindow`

```cpp
NativeWindow* parent_native = parent.IsEmpty() ? nullptr : parent->window();
window_ = NativeWindow::Create(GetID(), options, parent_native);
window_->AddObserver(this);
```
（[electron_api_base_window.cc:152](../../../electron/shell/browser/api/electron_api_base_window.cc#L152) 起 2 行）

注意这里调的是 `Create` 而**不是** `new NativeWindowViews`——这正是 `H-NATIVE-WINDOW`
这个跨流程锚点的意义：FLOW-05 只需要知道「拿到一个 `NativeWindow*`，它有
`primary_web_contents_view()`」，不需要知道它是哪个平台类。

#### 第 3 步：`NativeWindow` 构造只做「平台无关」的事

`NativeWindow::NativeWindow` 的成员初始化表
（[native_window.cc:95](../../../electron/shell/browser/native_window.cc#L95)）解析了
`titleBarStyle` / `transparent` / `frame` / `modal` 这些**纯选项**，函数体只做三件：
`DCHECK_NE(base_window_id_, 0)`、解析窗口状态持久化选项、最后
`WindowList::AddWindow(this)`
（[native_window.cc:158](../../../electron/shell/browser/native_window.cc#L158)）。

**`WindowList::AddWindow` 是本层最重要的副作用**：从这一刻起窗口进入全局列表，
`BrowserWindow.getAllWindows()`、`window-all-closed` 的计数、`CloseAllWindows()` 的顺序
（macOS 上从后往前，`std::ranges::reverse`）全都依赖它。

#### 第 4 步：`InitFromOptions` 才是「应用选项」的地方

`NativeWindow::InitFromOptions`
（[native_window.cc:182](../../../electron/shell/browser/native_window.cc#L182)）270 行，
按固定顺序处理 `min/max` 约束 → 位置/居中 → 可关闭/可移动/阴影/透明度 → 置顶 →
全屏能力 → **恢复持久化状态** → 全屏 → 可缩放 → skipTaskbar → kiosk → 平台特化
（mac `vibrancy` / win `backgroundMaterial`）→ 背景色 → 标题 → 保存状态 → `Show()`。

顺序有语义：`RestoreWindowState(options)` 被刻意放在「设 min/max 之后、设 fullscreen 之前」
（源码注释写明：目标显示器取决于初始 bounds）。这也是「窗口第一次显示位置不对」类问题的
第一排查点。

### 3.3 `BrowserWindow` 构造：把 WebContents 挂进窗口的 7 跳

`BrowserWindow::BrowserWindow`
（[electron_api_browser_window.cc:29](../../../electron/shell/browser/api/electron_api_browser_window.cc#L29)）
是本文最长的一条链路，按源码顺序拆：

| # | 代码位置 | 做了什么 | 为什么不能换序 |
| ---: | --- | --- | --- |
| 1 | [L29](../../../electron/shell/browser/api/electron_api_browser_window.cc#L29) | 先 `BaseWindow(args->isolate(), options)` | 后面所有步骤都要 `window()` 已经存在 |
| 2 | [L76](../../../electron/shell/browser/api/electron_api_browser_window.cc#L76) | `WebContentsView::Create(isolate, web_preferences)` | 通过 JS 构造器创建，保证 wrapper 有正确 prototype |
| 3 | [L85](../../../electron/shell/browser/api/electron_api_browser_window.cc#L85) | `web_contents_view->GetWebContents()` | 拿到 `api::WebContents` 包装 |
| 4 | [L86](../../../electron/shell/browser/api/electron_api_browser_window.cc#L86) | `window()->InitPrimaryWebContentsView(...)` | 让 `NativeWindow` 记住「主内容视图」 |
| 5 | [L110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110) | `GetContentsView()->AddChildViewAt(view, 0)` | 索引 0 = **画在最底下**，用户加的内容在它之上 |
| 6 | [L114](../../../electron/shell/browser/api/electron_api_browser_window.cc#L114) | `window()->InitFromOptions(options)` | 最后才 `Show()`，否则会先白屏一下 |
| 7 | [L101](../../../electron/shell/browser/api/electron_api_browser_window.cc#L101) | `InitWithArgs(args)` → `_init` | 让 JS 层在 C++ 全部就绪后才有机会运行 |

**为什么第 2 步要绕道 JS 构造器**：`WebContentsView::Create` 并不 `new` 一个 C++ 对象，
而是拿 `gin_helper::Constructible<WebContentsView>::GetConstructor()` 再 `NewInstance`
（[electron_api_web_contents_view.cc:504](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L504)）。
这样即使 `electron.WebContentsView` 这个模块从来没被 `require` 过，产出的对象原型也是对的。
这是 Electron 处理「C++ 内部需要创建一个对 JS 可见的对象」的通用手法，
`View::Create` 同理（[electron_api_view.cc:687](../../../electron/shell/browser/api/electron_api_view.cc#L687)）。

**`ownedByWindow` 这个隐藏选项**：第 2 步把 `web_preferences.SetHidden(kOwnedByWindow, true)`
塞进去（[options_switches.h:204](../../../electron/shell/common/options_switches.h#L204)），
紧接着第 3 步之后立刻 `DeleteHidden` 删掉。原因写在源码注释里：`openDevTools()` 可能被
`web-contents-created` 监听器在 `SetOwnerWindow()` 之前调用，此时窗口还不存在，
不能让 DevTools 提前决定「要不要 dock」——所以先打个「owner 马上就来」的标记。

**`GetContentsView` 名字的坑**：源码注释直说
「`GetContentsView` 与 `BaseWindow::GetContentView` 指的不是同一个东西」
（[electron_api_browser_window.cc:108](../../../electron/shell/browser/api/electron_api_browser_window.cc#L108)）。
`BaseWindow::GetContentView()` 返回的是 JS 侧 `contentView` 那个 `api::View`
（[electron_api_base_window.cc:776](../../../electron/shell/browser/api/electron_api_base_window.cc#L776)），
`NativeWindow::GetContentsView()` 返回的是平台层的根 views::View。

### 3.4 JS 侧：为什么两个文件都用 `_linkedBinding` 而不是 `require`

```ts
// lib/browser/api/base-window.ts:4
const { BaseWindow } = process._linkedBinding('electron_browser_base_window') as { BaseWindow: typeof TLWT };
```
（[base-window.ts:4](../../../electron/lib/browser/api/base-window.ts#L4)）

```ts
// lib/browser/api/browser-window.ts:4
const { BrowserWindow } = process._linkedBinding('electron_browser_window') as { BrowserWindow: typeof BWT };
```
（[browser-window.ts:4](../../../electron/lib/browser/api/browser-window.ts#L4)）

三个原因，缺一不可：

1. **避免循环 require**。`browser-window.ts` 第 1 行就从 `'electron/main'` 里
   `import { BaseWindow, WebContents, BrowserView }`，而 `'electron/main'` 自身是
   `browserModuleList` 逐项惰性 `require` 出来的
   （[module-list.ts:7](../../../electron/lib/browser/api/module-list.ts#L7) 起、
   [define-properties.ts:22](../../../electron/lib/common/define-properties.ts#L22)）。
   如果 `BaseWindow` 走 `require('electron')`，就在 `browserModuleList` 还没装配完时回环了。
   `_linkedBinding` 是**直接问 Node 要 C++ 注册的 binding**，完全绕开 JS 模块图。
2. **拿到的是构造函数本身，不是副本**。`_linkedBinding` 返回的就是 C++ 在
   `Initialize` 里塞进 exports 的那个 `v8::Function`
   （[electron_api_browser_window.cc:433](../../../electron/shell/browser/api/electron_api_browser_window.cc#L433)
   的 `CreateConstructor<BrowserWindow>`）。下面 `BrowserWindow.prototype._init = ...`
   才能真的改到原型。
3. **原型链已经在 C++ 侧建好了**。`CreateConstructor` 的第三个参数是
   `BaseWindow::GetConstructorTemplate(isolate)`
   （[electron_api_browser_window.cc:435](../../../electron/shell/browser/api/electron_api_browser_window.cc#L435)），
   而 `CreateConstructorTemplate` 对它做 `templ->Inherit(parent)`
   （[constructor.h:101](../../../electron/shell/common/gin_helper/constructor.h#L101)）。
   于是 **JS 里 `instanceof BaseWindow` 成立，但 `browser-window.ts` 里一行 prototype 桥接代码都没有**。

所以 `BaseWindow` 与 `BrowserWindow` 的关系是**双重继承，且两重都在 C++ 侧建立**：

| 维度 | 谁建立 | 证据 |
| --- | --- | --- |
| C++ 类继承 | `class BrowserWindow : public BaseWindow` | [electron_api_browser_window.h:21](../../../electron/shell/browser/api/electron_api_browser_window.h#L21) |
| JS 原型继承 | `FunctionTemplate::Inherit` | [constructor.h:101](../../../electron/shell/common/gin_helper/constructor.h#L101) |
| JS 静态方法复用 | **JS 侧手写转发** | [browser-window.ts:79](../../../electron/lib/browser/api/browser-window.ts#L79) 的 `fromId` 包一层 `BaseWindow.fromId` + `isBrowserWindow` 过滤 |

第三行是唯一「JS 复用 JS」的地方，且**必须过滤**：`BaseWindow.getAllWindows()` 会同时
返回纯 `BaseWindow` 与 `BrowserWindow`，判据是构造函数名
（[browser-window.ts:75](../../../electron/lib/browser/api/browser-window.ts#L75) 的
`win.constructor.name === 'BrowserWindow'`）。这个判据依赖
`prototype->SetClassName(..., "BrowserWindow")`
（[electron_api_browser_window.cc:402](../../../electron/shell/browser/api/electron_api_browser_window.cc#L402)）——
改那个字符串会让 `BrowserWindow.getAllWindows()` 静默返回空数组。

`base-window.ts` 全文只有 10 行，因为 `BaseWindow` 几乎不需要 JS 侧加工，
唯一的加工是 macOS Touch Bar：
`BaseWindow.prototype.setTouchBar`（[base-window.ts:6](../../../electron/lib/browser/api/base-window.ts#L6)），
因为 `TouchBar` 是纯 JS 概念，C++ 侧没有对应物。

### 3.5 关闭与销毁：`id` 为什么在 `closed` 之后还能读

这条链有**四个不同的终点**，混淆它们是本层最常见的误解：

| 终点 | 触发 | 代码 | 之后还能调方法吗 |
| --- | --- | --- | --- |
| `close` 事件 | 用户点关闭按钮 / `win.close()` | [electron_api_base_window.cc:201](../../../electron/shell/browser/api/electron_api_base_window.cc#L201) 的 `WillCloseWindow` | ✅ 可以（还没销毁） |
| `closed` 事件 | 平台窗口真的没了 | `BaseWindow::OnWindowClosed` → `Emit("closed")` | ❌ 抛 `Object has been destroyed` |
| 弱表移除 | 同上 | `RemoveFromWeakMap()` | —— `fromId(id)` 开始返回 `null` |
| C++ 对象析构 | `PostTask(GetDestroyClosure())` | [electron_api_base_window.cc:225](../../../electron/shell/browser/api/electron_api_base_window.cc#L225) | —— |

`BaseWindow::OnWindowClosed`
（[electron_api_base_window.cc:207](../../../electron/shell/browser/api/electron_api_base_window.cc#L207)）
的顺序是**刻意排的**，每一步都在防一类崩溃：

```cpp
weak_factory_.InvalidateWeakPtrs();   // 先掐掉所有延迟 emit
RemoveFromWeakMap();                  // fromId(id) 从此返回 null
window_->RemoveObserver(this);        // 不再收窗口事件
MarkDestroyed();                      // wrapper 的 internal field 清空
window_->FlushWindowState();          // 落盘窗口状态持久化
Emit("closed");                       // 最后才让 JS 看到 closed
parent_window_.Reset();
PostTask(GetDestroyClosure());        // 下一个 tick 才真正 delete
```

`MarkDestroyed()` 之后，JS 侧任何走 `gin::Converter<NativeWindow*>` 的方法都会失败，
`ThrowConversionError` 会区分「已销毁」与「非法调用」并抛出
`Object has been destroyed`
（[function_template.cc:32](../../../electron/shell/common/gin_helper/function_template.cc#L32)）。

而 `id` 之所以例外，是因为它在**构造期就被 JS 抄走了**：

```ts
const id = this.id;
Object.defineProperty(this, 'id', { value: id, writable: false });
```
（[browser-window.ts:13](../../../electron/lib/browser/api/browser-window.ts#L13)）

`this.id` 这一次读取发生在 `_init` 里，也就是 `WrappableBase::InitWith` 的末尾
（[wrappable.cc:52](../../../electron/shell/common/gin_helper/wrappable.cc#L52)）——
此时 `MarkDestroyed()` 还没发生，`GetID()` 能正常取到值。之后 `id` 变成一个
**不可写的数据属性**，不再经过 C++ getter，所以销毁后依然可读。

实测断言：`spec/api-base-window.spec.ts` 只断言了「id 是数字且两窗不同」，
**没有**断言「销毁后 id 仍可读」——这条行为只由源码注释保证
（注释原文：`Set ID at construction time so it's accessible after underlying window destruction.`）。

> **`browser-window.ts` 的 `_init` 只覆盖 `BrowserWindow`，`BaseWindow` 没有。**
> 纯 `BaseWindow` 的 `id` 在销毁后仍然会抛 `Object has been destroyed`。
> 这是有意的还是遗漏，仓库内无说明，本文不臆断。

### 3.6 `shell/browser/ui/` 的六个子目录：Linux 走 views 还是 gtk

先给结论，再说依据：

> **窗口壳本身在 Linux 上完全走 `views`（`NativeWindowViews`），
> `gtk/` 与 `x/` 只是两个「外挂」：`gtk/` 服务 Tray 与菜单，`x/` 服务 X11 的窗口属性。**

判断依据是 `filenames.gni` 的变量归属 + `BUILD.gn` 的拼接规则：

```gn
sources = filenames.lib_sources + ...
if (is_win)     { sources += filenames.lib_sources_win }
if (is_mac)     { sources += filenames.lib_sources_mac }
if (is_posix)   { sources += filenames.lib_sources_posix }
if (is_linux)   { sources += filenames.lib_sources_linux }
if (!is_mac)    { sources += filenames.lib_sources_views }   // ← 关键
```
（[BUILD.gn:796](../../../electron/BUILD.gn#L796) 起）

`lib_sources_views` 的**第一个条目**就是 `native_window_views.cc`
（[filenames.gni:238](../../../electron/filenames.gni#L238) 起），而它的条件是
`!is_mac`——所以 **Windows 与 Linux 共用同一个 `NativeWindowViews`**，
`native_window_views_win.cc`（819 行）只在 Windows 上额外补进来
（[filenames.gni:77](../../../electron/filenames.gni#L77)）。

六个子目录逐个交代：

| 子目录 | 编进哪个变量 | 实际职责 | 谁 include 它 |
| --- | --- | --- | --- |
| `cocoa/` | `lib_sources_mac`（26 个文件全在这里，[filenames.gni:186](../../../electron/filenames.gni#L186) 起） | `NSWindow` 子类 `ElectronNSWindow`（[electron_ns_window.h:30](../../../electron/shell/browser/ui/cocoa/electron_ns_window.h#L30)）、delegate、窗口红绿灯按钮代理 `WindowButtonsProxy`（[window_buttons_proxy.h:25](../../../electron/shell/browser/ui/cocoa/window_buttons_proxy.h#L25)）、`RootViewMac`（[root_view_mac.h:15](../../../electron/shell/browser/ui/cocoa/root_view_mac.h#L15)）、mac 菜单 controller、TouchBar | 只有 `native_window_mac.mm`（[L26-L33](../../../electron/shell/browser/native_window_mac.mm#L26)） |
| `views/` | `lib_sources_views`（非 mac）+ 少数进 `lib_sources_linux`（[filenames.gni:46](../../../electron/filenames.gni#L46) 起的 `electron_frame_view_linux.cc` 等 4 对） | 自绘 frame（`FramelessView` / `WinFrameView` / `NativeFrameView` / `ElectronFrameViewLinux`）、`RootView` 与 `MenuBar`、Windows caption 按钮、GTK/KDE 风格的 nav button | `native_window_views.cc`（[L29-L31](../../../electron/shell/browser/native_window_views.cc#L29)、[L64-L68](../../../electron/shell/browser/native_window_views.cc#L64)、[L78](../../../electron/shell/browser/native_window_views.cc#L78)、[L90-L92](../../../electron/shell/browser/native_window_views.cc#L90)） |
| `win/` | `lib_sources_win`（[filenames.gni:70](../../../electron/filenames.gni#L70) 区段） | `ElectronDesktopNativeWidgetAura`、`ElectronDesktopWindowTreeHostWin`、`NotifyIcon`（[notify_icon.h:33](../../../electron/shell/browser/ui/win/notify_icon.h#L33)）、`TaskbarHost`（[taskbar_host.h:24](../../../electron/shell/browser/ui/win/taskbar_host.h#L24)）、`JumpList`、对话框专用线程 `dialog_thread` | `native_window_views.cc`（[L90-L92](../../../electron/shell/browser/native_window_views.cc#L90)） |
| `gtk/` | `lib_sources_linux`（[filenames.gni:35](../../../electron/filenames.gni#L35) 起，6 个文件） | `MenuGtk`（[menu_gtk.h:21](../../../electron/shell/browser/ui/gtk/menu_gtk.h#L21)）与 `menu_util`（用 `GtkImageMenuItem` 手工搭菜单）、`gtk_symbolic_icon_provider` | **不是** `NativeWindowViews`，只有 `status_icon_gtk.cc`（Tray 的旧式实现）与 `freedesktop_nav_button_provider.cc`（自绘窗口按钮） |
| `x/` | `lib_sources_linux_x11`，且**再套一层** `if (ozone_platform_x11)`（[BUILD.gn:929](../../../electron/BUILD.gn#L929)） | `SetWindowType`（设 `_NET_WM_WINDOW_TYPE`）、`ShouldUseGlobalMenuBar`（探测 `com.canonical.AppMenu.Registrar` 是否在总线上）、`MoveWindowToForeground` | `native_window_views.cc` 的 `BUILDFLAG(IS_LINUX)` 块（[L79](../../../electron/shell/browser/native_window_views.cc#L79)） |
| `webui/` | `lib_sources`（[filenames.gni:605](../../../electron/filenames.gni#L605) 起，全平台） | `chrome://accessibility` 的 Electron 版 `ElectronAccessibilityUI`（[accessibility_ui.h:12](../../../electron/shell/browser/ui/webui/accessibility_ui.h#L12)） | `electron_web_ui_controller_factory.cc`，**唯一一个不参与窗口绘制的子目录** |

**所以「Linux 走 views 还是 gtk」的正确回答是三层**：

1. **窗口壳 = views**。`NativeWindowViews` 的 Linux 分支创建
   `views::DesktopNativeWidgetAura` + `ElectronDesktopWindowTreeHostLinux`
   （[native_window_views.cc:337](../../../electron/shell/browser/native_window_views.cc#L337)），
   全程不碰 GTK 的 `GtkWindow`。
2. **GTK 仍在场，但只做「非窗口」的活**。`gtk_util.h` 有 7 个消费者
   （`message_box_gtk.cc`、`browser_linux.cc`、`status_icon_gtk.cc`、`menu_bar.cc` 等），
   它们要 GTK 的是**控件外观**（图标、按钮文案）而不是窗口。
   `gtk_util::IsGtkAvailable()` 那行注释说得很直白：
   「`//ui/gtk` 里的 helper 在这个返回 false 时会崩」——即 GTK 是**可选运行时依赖**。
3. **X11 是 views 的补丁层**。Linux 上真正让窗口形态正确（对话框类型、全屏 hint、全局菜单栏）
   的代码在 `views/` 与 `x/` 里，且 `x/` 只在 `ozone_platform_x11` 为真时编进来——
   **Wayland 会话下这 6 个文件根本不参与编译**。

### 3.7 菜单：一次点击跨 C++ 与 JS 的 6 跳

菜单是本层唯一「C++ 主动调 JS 函数」的地方（Tray 是观察者反向，见 3.8），值得逐步走一遍。

#### 数据流：JS 数组 → C++ `ui::MenuModel`

```
JS: Menu.buildFromTemplate([{label, click, role, ...}])
      │  electron_api_menu.cc:630
      ▼
C++: Menu::BuildFromTemplate  (electron_api_menu_template.cc:323)
      │  逐项 new MenuItem，塞进 ElectronMenuModel
      ▼
    ElectronMenuModel : public ui::MenuModel   (electron_menu_model.h:26)
      │  每个 Item 是个虚接口 (electron_menu_model.h:56)
      ▼
    平台 runner：views → MenuViews::PopupAt (electron_api_menu_views.cc:32)
                mac  → MenuMac::PopupAt   (electron_api_menu_mac.mm:94)
```

`ElectronMenuModel` 的关键设计在它自己的注释里：
「A `ui::MenuModel` over Items that it **does not own**」
（[electron_menu_model.h:25](../../../electron/shell/browser/ui/electron_menu_model.h#L25)）。
item 的所有权在 `api::Menu` 的 cppgc 图里（`items_`），model 只持有裸引用。
所以 `Menu::~Menu` 必须 `RemoveModelObserver()`
（[electron_api_menu.cc:69](../../../electron/shell/browser/api/electron_api_menu.cc#L69)），
否则 model 会回调一个已经 GC 的 Menu。

#### 回调链：6 跳回到用户写的 `click`

| 跳 | 位置 | 做什么 |
| ---: | --- | --- |
| 1 | [electron_menu_model.cc:186](../../../electron/shell/browser/ui/electron_menu_model.cc#L186) | `ui::MenuModel::ActivatedAt(index, flags)` → `delegate_->ActivatedAt(index, event_flags)` |
| 2 | [electron_api_menu.cc:121](../../../electron/shell/browser/api/electron_api_menu.cc#L121) | `Menu::ActivatedAt` 建 `node::CallbackScope`，再 `ItemAt(index)->Activate(...)` |
| 3 | [electron_api_menu_item.cc:509](../../../electron/shell/browser/api/electron_api_menu_item.cc#L509) | `MenuItem::Activate` 取 `focusedWindow` / `focusedWebContents` 两个上下文 |
| 4 | [electron_api_menu_item.cc:544](../../../electron/shell/browser/api/electron_api_menu_item.cc#L544) | `RunBuiltInAction`：先处理 checkbox/radio 的翻转，再跑 `role` |
| 5 | [electron_api_menu_roles.cc:302](../../../electron/shell/browser/api/electron_api_menu_roles.cc#L302) | `menu_roles::Execute` 走 `Browser::Get()->Quit()` 这类内置动作 |
| 6 | [electron_api_menu_item.cc:561](../../../electron/shell/browser/api/electron_api_menu_item.cc#L561) | `CallClick` 真正调用户函数，签名固定 3 参 `(item, window, event)` |

**为什么 `RunBuiltInAction` 返回 `bool` 而 `Activate` 用「先看 `replaced_click_`」而不是这个 bool**：
源码里两条分支是**互斥**的（`if (replaced_click_.IsEmpty())` 才进内置动作），
这意味着 **`menuItem.click = fn` 这个赋值会整体覆盖掉 `role` 的语义**，
而构造期的 `options.click` 不是——构造期存进的是 `user_click_`
（[electron_api_menu_item.cc:305](../../../electron/shell/browser/api/electron_api_menu_item.cc#L305)），
`RunBuiltInAction` 会先跑 role 再 `return false` 让它继续走到 `CallClick`。
即：**`{ role: 'quit', click: fn }` 两者都会跑，但事后 `item.click = fn` 只有 fn 会跑。**

#### 一个容易踩的实现细节：`click` getter 是懒生成的

`MenuItem` 的 `click` 属性 getter 在第一次被读时**现场造一个 thunk 函数**
（[electron_api_menu_item.cc:756](../../../electron/shell/browser/api/electron_api_menu_item.cc#L756)
的 `v8::Function::New(..., ClickThunk, wrapper, 3, ...)`），
而 `ClickThunk`（[L576](../../../electron/shell/browser/api/electron_api_menu_item.cc#L576)）
是给 `views` 的 accelerator 用的反向入口：它从参数里反解出 `BaseWindow` 与
`api::WebContents`，再调 `RunBuiltInAction` + `CallClick`。
所以「菜单项的 `click` 是个函数」这个 JS 观测结果，在你不读它的时候并不存在。

#### 平台菜单装配的两条完全不同的路

| | macOS | Windows / Linux |
| --- | --- | --- |
| 应用菜单 | `Menu::SetApplicationMenu`（[electron_api_menu_mac.mm:327](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L327)）装到 `NSApp.mainMenu`，且刻意延到下一个 runloop 周期做（注释：不能在菜单展开时换主菜单） | `Menu::ChangeApplicationMenu`（[electron_api_menu.cc:451](../../../electron/shell/browser/api/electron_api_menu.cc#L451)）**遍历所有窗口**逐个 `SetMenuNatively` |
| 窗口菜单 | 无「每窗菜单」概念，全局唯一 | `NativeWindowViews::SetMenu`（[native_window_views.cc:1480](../../../electron/shell/browser/native_window_views.cc#L1480)）：优先试 `GlobalMenuBarX11`（[global_menu_bar_x11.h:36](../../../electron/shell/browser/ui/views/global_menu_bar_x11.h#L36)），失败则退回窗口内 `MenuBar`（[menu_bar.h:24](../../../electron/shell/browser/ui/views/menu_bar.h#L24)） |
| 弹出菜单 | `MenuMac::PopupAt`（[electron_api_menu_mac.mm:94](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L94)） | `MenuViews::PopupAt`（[electron_api_menu_views.cc:32](../../../electron/shell/browser/api/electron_api_menu_views.cc#L32)）用 `views::MenuRunner` |
| 命令分发 | `NSMenuItem` → `MenuMac` 的 selector 机制 | `MenuDelegate::ExecuteCommand`（[menu_delegate.cc:53](../../../electron/shell/browser/ui/views/menu_delegate.cc#L53)）→ `adapter_->ExecuteCommand(id)` → `ElectronMenuModel` |

`MenuDelegate::ExecuteCommand` 前有一行 `observers_.Notify(&Observer::OnBeforeExecuteCommand)`
（[menu_delegate.cc:54](../../../electron/shell/browser/ui/views/menu_delegate.cc#L54)），
`MenuBar::OnBeforeExecuteCommand`（[menu_bar.cc:112](../../../electron/shell/browser/ui/views/menu_bar.cc#L112)）
借它实现「auto-hide 菜单栏点击后隐藏」。

JS 侧的 `menu.ts` 只有 3 行（[menu.ts:1](../../../electron/lib/browser/api/menu.ts#L1)），
因为 `Menu` 的 JS 面完全由 C++ 的 `BuildPrototype` 提供——
`popup`（[electron_api_menu.cc:574](../../../electron/shell/browser/api/electron_api_menu.cc#L574)）、
`buildFromTemplate`（[L630](../../../electron/shell/browser/api/electron_api_menu.cc#L630)）、
`setApplicationMenu`（[L631](../../../electron/shell/browser/api/electron_api_menu.cc#L631)）
全都是 `SetMethod` 绑上去的。

### 3.8 Tray：观察者模式的「反向」

Tray 与菜单的传回调方向**相反**：菜单是 C++ 从 JS 里取函数来调，
Tray 是 C++ **发事件**、JS 自己 `tray.on('click', ...)`。

```
api::Tray (electron_api_tray.cc:58)
   │ 构造时 tray_icon_->AddObserver(this)   (L63)
   ▼
ui::TrayIcon (tray_icon.h:25)  ← 平台工厂 TrayIcon::Create (L27)
   ├── TrayIconLinux  (tray_icon_linux.h:21)  TrayIcon::Create @ tray_icon_linux.cc:183
   ├── TrayIconCocoa  (tray_icon_cocoa.h:19)  TrayIcon::Create @ tray_icon_cocoa.mm:438
   └── NotifyIcon     (win/notify_icon.h:33)  TrayIcon::Create @ tray_icon_win.cc:11
   │  平台事件 → TrayIcon::NotifyClicked  (tray_icon.cc:21)
   ▼
TrayIconObserver::OnClicked → api::Tray::OnClicked (electron_api_tray.cc:102)
   │  EmitWithoutEvent("click", event, bounds, location)
   ▼
JS 的 tray.on('click', (event, bounds, location) => ...)
```

三个设计点：

1. **`TrayIcon::Create` 也是「每个平台一份定义」**，和 `NativeWindow::Create` 完全同构。
   Linux 那份（[tray_icon_linux.cc:183](../../../electron/shell/browser/ui/tray_icon_linux.cc#L183)）
   走的是 `ui::StatusIconLinux` 的 D-Bus 实现（`StatusIconLinuxDbus`），
   而 `StatusIconGtk`（[status_icon_gtk.h:23](../../../electron/shell/browser/ui/status_icon_gtk.h#L23)）
   是它的 GTK 回退——这就是 3.6 节说 `gtk/` 服务 Tray 的具体含义。
2. **`EmitWithoutEvent` 而不是 `Emit`**：Tray 的事件对象是由 `CreateEventFromFlags(modifiers)`
   现场造的精简 event，不带 `preventDefault` 语义，所以不走 EventEmitter 的完整路径。
3. **`TrayIcon` 的观察者表在基类**（`observers_`），所以一个 `TrayIcon` 可以挂多个 observer；
   但 `api::Tray` 是 `final`（[electron_api_tray.h:35](../../../electron/shell/browser/api/electron_api_tray.h#L35)），
   实际上一对一。

### 3.9 DevTools：`InspectableWebContents` 怎么挂到窗口上

这是本文最绕的一处，因为**「挂」分两个层面**：DevTools 的前端 WebContents 归属
`InspectableWebContents`，而它的 `views::View` 归属窗口的视图树。

#### 第一层：每个 `WebContents` 天生带一个 `InspectableWebContents`

不是「开 DevTools 时才创建」，而是**创建 WebContents 时就建好**：
`WebContents::InitWithWebContents`
（[electron_api_web_contents.cc:2033](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2033)）
末尾 `std::make_unique<InspectableWebContents>(std::move(web_contents), ...)`
（[L2063](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2063)）。
`InspectableWebContents` 的构造里同时建了视图：
`view_(new InspectableWebContentsView(this))`
（[inspectable_web_contents.cc:392](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L392)）。

`InspectableWebContentsView` 本身是个 `views::View`
（[inspectable_web_contents_view.h:39](../../../electron/shell/browser/ui/inspectable_web_contents_view.h#L39)），
构造时挂两个子 view：`devtools_web_view_`（一开始不可见）与 `contents_web_view_`
（[inspectable_web_contents_view.cc:106](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L106) 起）。
**所以「窗口里那块能显示网页的区域」本质上是 `InspectableWebContentsView`，不是裸的 `WebContentsView`。**

#### 第二层：`WebContentsViewHost` 把这个 view「领养」进自己的容器

`WebContentsViewHost`（[electron_api_web_contents_view.cc:145](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L145)）
构造时：

```cpp
InspectableWebContentsView* inspectable_view =
    web_contents->inspectable_web_contents()->GetView();
SetOwnedByClient(inspectable_view);
container()->TakeInspectableView(inspectable_view);
```
（[electron_api_web_contents_view.cc:212](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L212) 起 3 行）

`TakeInspectableView`（[L77](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L77)）
把 inspectable view 塞进 `WebContentsContainerView`（[L62](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L62)）。
`SetOwnedByClient` 是给 cppgc 的所有权提示：这个 view 由外部管，不在 wrapper 释放时销毁。

#### 第三层：`BrowserWindow` 把这个容器挂上窗口

回到 3.3 节第 4、5 跳：`InitPrimaryWebContentsView(view)`
（[electron_api_browser_window.cc:86](../../../electron/shell/browser/api/electron_api_browser_window.cc#L86)）
让 `NativeWindow` 用一个 `views::ViewTracker` 弱引用记住它
（[native_window.h:632](../../../electron/shell/browser/native_window.h#L632)），
然后 `AddChildViewAt(..., 0)` 挂进窗口根视图
（[electron_api_browser_window.cc:110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110)）。
之所以用 `ViewTracker` 而不是裸指针：这个 view 可能比窗口先死。

#### 开 DevTools 的那一下

```
win.webContents.openDevTools({ mode })
  → WebContents::OpenDevTools              electron_api_web_contents.cc:4616
      ├─ owned_by_window_ && !owner_window()  → 挂起（pending_devtools_open_）
      └─ ShowDevToolsNow(mode, activate)    electron_api_web_contents.cc:4664
           ├─ inspectable->SetDockState(state)      决定 dock/undock
           └─ inspectable->ShowDevTools(activate)   inspectable_web_contents.cc:491
                ├─ 建 embedder_message_dispatcher_
                ├─ 若 can_dock_：读 prefs 的 currentDockState
                ├─ 无 external frontend 时：
                │     managed_devtools_web_contents_ = content::WebContents::Create(...)  L539
                ├─ AttachTo(DevToolsAgentHost::GetOrCreateFor(...))   L584
                └─ LoadURL(GetDevToolsURL(can_dock_))                 L554
```

**`AttachTo` 那行是「挂」的语义核心**：
`agent_host_->AttachClient(this)`（[inspectable_web_contents.cc:584](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L584) 起）
把 `InspectableWebContents` 自己（它实现了 `content::DevToolsAgentHostClient`）注册成后端会话的客户端。
从这一刻起，被调试页面的 protocol 消息才会流到 DevTools 前端。

#### dock 与 undock 是**两套完全不同的视觉结构**

| 模式 | `devtools_web_view_` | `devtools_window_` |
| --- | --- | --- |
| docked（默认 `right`） | `SetVisible(true)` + `SetWebContents(devtools_wc)` 挂进**同一个** `InspectableWebContentsView`（[L161](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L161)） | `nullptr` |
| undocked / detach | 保持隐藏 | `SetIsDocked(false, ...)` 时新建一个独立 `views::Widget`（[L225](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L225)）当窗口用 |

`SetIsDocked` 第一行就是 `CloseDevTools()`（[L226](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L226)）——
**切换 dock 模式会先关掉再重开**，所以 DevTools 里的滚动位置/焦点在切换后会丢，这属于设计而非 bug。

还有一个跨流程细节：WCO（Window Controls Overlay）开启时，
docked 的 DevTools 会**强制 undock** 以避免和窗口按钮重叠
（[inspectable_web_contents.cc:521](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L521) 附近的
`win->IsWindowControlsOverlayEnabled()` 分支）——这是窗口层与 UI 层唯一一处直接耦合。

### 3.10 `window-all-closed` 的两个发射点与默认退出

C++ 侧只有**一处**真正发 JS 事件，但到那里之前有两级过滤：

**第 1 级：`WindowList::RemoveWindow` 判空**
（[window_list.cc:56](../../../electron/shell/browser/window_list.cc#L56)）

```cpp
std::erase(windows, window);
if (windows.empty())
  GetObservers().Notify(&WindowListObserver::OnWindowAllClosed);
```
（[window_list.cc:60](../../../electron/shell/browser/window_list.cc#L60) 起 2 行）

`WindowList` 是**纯静态类**（[window_list.h:18](../../../electron/shell/browser/window_list.h#L18)），
实例唯一（`instance_`），窗口在 `NativeWindow` 构造时加入
（[native_window.cc:158](../../../electron/shell/browser/native_window.cc#L158)）、
在 `NotifyWindowClosed` 时移除
（[native_window.cc:576](../../../electron/shell/browser/native_window.cc#L576)）。
所以「所有窗口关了」的判定依据是**平台窗口真的销毁了**，不是 `close()` 被调用。

**第 2 级：`Browser::OnWindowAllClosed` 的三分支**
（[browser.cc:330](../../../electron/shell/browser/browser.cc#L330)）

```cpp
if (is_exiting_)            Shutdown();        // app.exit() 路径
else if (is_quitting_)      NotifyAndShutdown(); // app.quit() 路径
else  observers_.Notify(&BrowserObserver::OnWindowAllClosed);  // 普通关窗
```

**只有第三个分支才会走到 JS**。前两个分支直接推进退出流程，
这也是「`app.quit()` 之后不会再触发 `window-all-closed` 回调」的原因
（`BrowserObserver` 的头注释写明：「If the browser is quitting, then this method
will not be called, instead it will call `OnWillQuit`」,
见 [browser_observer.h:25](../../../electron/shell/browser/browser_observer.h#L25) 附近）。

**第 3 级：`App::OnWindowAllClosed` 发事件**
（[electron_api_app.cc:606](../../../electron/shell/browser/api/electron_api_app.cc#L606)）

```cpp
void App::OnWindowAllClosed() {
  Emit("window-all-closed");
}
```
（[electron_api_app.cc:607](../../../electron/shell/browser/api/electron_api_app.cc#L607)）

`App` 作为 `BrowserObserver`（[electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62)
起，`private BrowserObserver` 在 L65）在自己构造时注册进去
（[electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577) 的
`Browser::Get()->AddObserver(this)`）。

**第 4 级：JS 默认监听器**

```ts
app.on('window-all-closed', () => {
  if (app.listenerCount('window-all-closed') === 1) {
    app.quit();
  }
});
```
（[init.ts:89](../../../electron/lib/browser/init.ts#L89) 起）

`app.quit()` 最终绑到 `Browser::Quit`
（[electron_api_app.cc:2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089)
的 `.SetMethod("quit", base::BindRepeating(&Browser::Quit, browser))`），
而 `Browser::Quit`（[browser.cc:123](../../../electron/shell/browser/browser.cc#L123)）在
`WindowList::IsEmpty()` 时直接 `NotifyAndShutdown()`，否则
`WindowList::CloseAllWindows()`（[window_list.cc:80](../../../electron/shell/browser/window_list.cc#L80)）
——**这里必然已经是空的**，所以实际总是走前者。

> **一个易漏的旁证**：`AutoUpdater` 也实现了 `WindowListObserver::OnWindowAllClosed`
> （[electron_api_auto_updater.cc:110](../../../electron/shell/browser/api/electron_api_auto_updater.cc#L110)），
> 用来在无窗口时跳过更新提示框。说明 `OnWindowAllClosed` 是个**多订阅者**广播，
> 不是只给 `Browser` 用的单播。

---

## 4. 六组「看着像 A、其实是 B」的对照

### 4.1 `NativeWindow::Create` 有两份定义，靠构建系统二选一

这是本层最反直觉的一点：**同一个静态成员函数在两个 `.cc/.mm` 里各有一份完整定义，
而它们永不同时参与编译。**

| | views 版 | mac 版 |
| --- | --- | --- |
| 定义位置 | [native_window_views.cc:2135](../../../electron/shell/browser/native_window_views.cc#L2135) | [native_window_mac.mm:1888](../../../electron/shell/browser/native_window_mac.mm#L1888) |
| 编入条件 | `!is_mac`（[BUILD.gn:808](../../../electron/BUILD.gn#L808) 的 `lib_sources_views`） | `is_mac`（[BUILD.gn:799](../../../electron/BUILD.gn#L799) 的 `lib_sources_mac`） |
| 返回 | `std::make_unique<NativeWindowViews>(...)` | 先看 `ApplicationHostFromOptions`，是 app shim 就 `NativeWindowMacRemote`，否则 `NativeWindowMac` |
| 分支数 | 1 | 2（多一个 `NativeWindowMacRemote`） |

**为什么不是虚工厂或 `#ifdef`**：因为 `NativeWindow` 是**抽象基类**，工厂必须是静态的
（不能先有对象再问对象）。用「同签名两份定义 + 构建期排除」而不是
`#if BUILDFLAG(IS_MAC)` 的好处是**每个平台文件里看到的是自己平台的完整实现**，
坏处是 grep 到两处定义时容易误判为重复符号。判断「当前平台用哪份」的唯一正确方式是看
`filenames.gni` 的变量归属，而不是看文件名。

`NativeWindow::Create` 的声明在 [native_window.h:73](../../../electron/shell/browser/native_window.h#L73)，
注意它的形参 `base_window_id` 是**第一个**参数
（[native_window.h:74](../../../electron/shell/browser/native_window.h#L74)），
这个 id 从 `api::BaseWindow` 一路传进来，是 `H-NATIVE-WINDOW` 这个锚点要传出去的信息。

### 4.2 两个 `id`：`window_id_` 与 `base_window_id_`

`NativeWindow` 上有两个自增 id，都在头文件里明确定义：

| | `window_id_` | `base_window_id_` |
| --- | --- | --- |
| 声明 | [native_window.h:530](../../../electron/shell/browser/native_window.h#L530) | [native_window.h:533](../../../electron/shell/browser/native_window.h#L533) |
| 自增源 | `NativeWindow::next_id_`（[L529](../../../electron/shell/browser/native_window.h#L529)） | `TrackableObjectBase::next_id_`（[trackable_object.h:39](../../../electron/shell/common/gin_helper/trackable_object.h#L39)） |
| 谁赋值 | `NativeWindow` 自己 | `api::BaseWindow` 构造时传入 |
| 读法 | `window_id()`（[native_window.h:419](../../../electron/shell/browser/native_window.h#L419)） | `base_window_id()`（[native_window.h:443](../../../electron/shell/browser/native_window.h#L443)） |
| 唯一消费者 | `accessibility_ui.cc`（accessibility 页面的 session id） | `BrowserWindow::From`（[electron_api_browser_window.cc:413](../../../electron/shell/browser/api/electron_api_browser_window.cc#L413)）、`devtools_manager_delegate.cc`（[L194](../../../electron/shell/browser/ui/devtools_manager_delegate.cc#L194) 的 `windowId`） |
| 与 JS 的 `win.id` 同源吗 | ❌ 不同源 | ✅ 就是 `win.id` |

**实践结论**：调试时看到的 `win.id` 是 `base_window_id`；
DevTools 的 `Target.windowId` 也是它；
而 accessibility 页面里的 session id 是另一个数，两者**不能互查**。
这两个计数器为什么不合并，仓库里没有注释，已列入 `open_questions`。

### 4.3 六个 `ui/` 子目录：按「编译变量」而不是「平台名」理解

容易犯的错是以为 `ui/win/` 只装窗口代码、`ui/gtk/` 是 Linux 窗口实现。实际按
`filenames.gni` 的变量归类，职责是这样的：

| 目录 | 想当然的理解 | 实际 |
| --- | --- | --- |
| `cocoa/` | 「mac 的窗口实现」 | 是。但它同时包含 `electron_menu_controller.mm`（菜单的 mac 装配）与 `electron_touch_bar.mm`（TouchBar 的 mac 侧），二者都不属于窗口 |
| `views/` | 「Windows 的窗口实现」 | 是 **Win + Linux 共享**，还含 `menu_bar.cc`（窗口内菜单栏）与 `global_menu_bar_x11.cc`（X11 全局菜单） |
| `win/` | 「Windows 窗口实现」 | 是**补充件**：`native_window_views.cc` 之外只 Windows 才需要的东西（taskbar、jump list、通知图标、对话框线程、`ElectronDesktopWindowTreeHostWin`） |
| `gtk/` | 「Linux 窗口实现」 | ❌ **不参与窗口绘制**，只服务 Tray（`status_icon_gtk.cc`）与自绘窗口按钮（`freedesktop_nav_button_provider.cc`） |
| `x/` | 「Linux 窗口实现」 | ❌ 是 X11 的**属性补丁层**，且 Wayland 下不编译 |
| `webui/` | ——（容易被忽略） | 是 `chrome://accessibility` 的宿主，和窗口无关 |

一句话记法：**窗口本体在 `native_window_views.cc` / `native_window_mac.mm`（不在 `ui/` 下），
`ui/` 里装的是窗口需要的零件。**

### 4.4 三套「内容承载」：`View` / `WebContentsView` / `InspectableWebContentsView`

三者名字都带 View，层级完全不同：

| 类 | 层次 | 是不是 `views::View` | 与窗口的关系 |
| --- | --- | --- | --- |
| `api::View`（[electron_api_view.h:54](../../../electron/shell/browser/api/electron_api_view.h#L54)） | JS 可见的 C++ 包装 | 否（**持有**一个 `views::View`，通过 `View::Host`，[L151](../../../electron/shell/browser/api/electron_api_view.h#L151)） | `BaseWindow.contentView` 就是它 |
| `api::WebContentsView`（[electron_api_web_contents_view.h:31](../../../electron/shell/browser/api/electron_api_web_contents_view.h#L31)） | `View` 的子类，多了「拥有一个 WebContents」 | 否（同上） | `BrowserWindow` 构造时自建，插在索引 0 |
| `InspectableWebContentsView`（[inspectable_web_contents_view.h:39](../../../electron/shell/browser/ui/inspectable_web_contents_view.h#L39)） | **纯平台层**，不认识 JS | **是**，直接 `: public views::View` | 被 `WebContentsViewHost` 领养后挂进 `WebContentsContainerView` |

两条必须记住的连线：

- `api::View` / `WebContentsView` 的 native 侧是 `View::Host`，
  而 `WebContentsView` 的 host 是 `WebContentsViewHost`
  （[electron_api_web_contents_view.cc:145](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L145)），
  它同时是 `content::WebContentsObserver` + `NativeWindowObserver` + `DraggableRegionProvider`。
  **拖拽区域（`-webkit-app-region: drag`）就是通过它注册到窗口的**
  （`RegisterDraggableRegionProvider`，[electron_api_browser_window.cc:84](../../../electron/shell/browser/api/electron_api_browser_window.cc#L84)）。
- `InspectableWebContentsView` 在 `api::View` 体系里**没有** JS 对应物。
  `electron.WebContentsView` 是 `api::WebContentsView`，不是它。混淆这两者会导致
  「为什么我的 `WebContentsView` 上不能 `openDevTools`」这类问题——
  DevTools 在 `webContents` 上，不在 view 上。

### 4.5 菜单回调 vs Tray 回调：方向相反

| | 菜单 | Tray |
| --- | --- | --- |
| C++ → JS 的手段 | **直接调用** JS 函数（`CallClick`，[electron_api_menu_item.cc:561](../../../electron/shell/browser/api/electron_api_menu_item.cc#L561)） | **发事件**（`EmitWithoutEvent`，[electron_api_tray.cc:102](../../../electron/shell/browser/api/electron_api_tray.cc#L102)） |
| JS → C++ 的手段 | `SetMethod` 绑定（`buildFromTemplate`、`popup`） | `SetMethod` 绑定（`popUpContextMenu` 等） |
| 回调签名 | 固定 `(item, window, event)` 三参 | 可变，随事件不同（`click` 是 `(event, bounds, location)`） |
| 一次点击最多调几个 JS 函数 | 1 个（role 或 click，见 3.7 的互斥说明） | N 个（`tray.on` 可注册多个） |
| 谁持有 JS 引用 | C++ 侧 `v8::TracedReference<v8::Value> user_click_`（[electron_api_menu_item.cc:305](../../../electron/shell/browser/api/electron_api_menu_item.cc#L305)） | 全部在 JS 的 EventEmitter 里 |

为什么不对称：菜单项本质是**数据**（模板数组），数据里带函数就只能由 C++ 存起来调；
Tray 本质是**一个长生命周期对象**，用观察者/事件是 Node 的自然写法。

### 4.6 三代「窗口里放什么」的 API 演进痕迹

`BrowserView` → `WebContentsView` → `BaseWindow + View` 这条演进线在窗口层留下了三套并存的结构：

| API | 挂载方式 | 遗留痕迹 |
| --- | --- | --- |
| `BrowserView`（旧） | `win.addBrowserView(bv)` → `contentView.addChildView(bv.webContentsView)` | `browser-window.ts` 里 233 行中有一大段 `_browserViews` 数组与 `setBrowserView`（[L109](../../../electron/lib/browser/api/browser-window.ts#L109) 起） |
| `WebContentsView`（新） | `win.contentView.addChildView(view)`，无窗口级 API | `lib/browser/api/browser-window.ts` 的 `addBrowserView` 内部**就是**在调 `contentView.addChildView`（[browser-window.ts:177](../../../electron/lib/browser/api/browser-window.ts#L177) 与 [browser-window.ts:186](../../../electron/lib/browser/api/browser-window.ts#L186)） |
| `BaseWindow + View`（最底层） | 全手动 | `BaseWindow` 自带 `contentView`（`View::Create`，[electron_api_base_window.cc:155](../../../electron/shell/browser/api/electron_api_base_window.cc#L155)） |

这条演进对排查的含义：**`BrowserWindow` 自己的那个 webContents 不是通过 `addChildView` 加的**，
它在构造器里一次性 `AddChildViewAt(..., 0)`（[electron_api_browser_window.cc:110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110)），
位置固定在最底层且**没有 JS API 能移动它**。想让内容压在页面之上，必须用 `contentView`。

---

## 5. 排查手段

### 5.1 现象 → 定位表

| 现象 | 先看 | 说明 |
| --- | --- | --- |
| `Cannot create BrowserWindow before app is ready` | [electron_api_browser_window.cc:370](../../../electron/shell/browser/api/electron_api_browser_window.cc#L370) | `Browser::Get()->is_ready()` 为假。注意 `BaseWindow` **没有**这个检查（[electron_api_base_window.cc:966](../../../electron/shell/browser/api/electron_api_base_window.cc#L966)），所以 `new BaseWindow()` 可以在 ready 之前 |
| `Object has been destroyed` | [function_template.cc:32](../../../electron/shell/common/gin_helper/function_template.cc#L32) | 窗口已 `closed`。想保留某个字段，学 `id` 的做法在 `_init` 里抄一份（[browser-window.ts:13](../../../electron/lib/browser/api/browser-window.ts#L13)） |
| `win.id` 在 `closed` 后仍可读，但 `win.isDestroyed()` 之类报错 | 同上 | 正常。`id` 被重定义成 data property，其余方法走 C++ getter |
| `BaseWindow.fromId(id)` 返回 `null` 但窗口看着还在 | [electron_api_base_window.cc:213](../../../electron/shell/browser/api/electron_api_base_window.cc#L213) 的 `RemoveFromWeakMap()` | 弱表在 `OnWindowClosed` 里就清空，比 C++ 对象析构早一个 tick |
| `BrowserWindow.getAllWindows()` 返回空数组 | [browser-window.ts:75](../../../electron/lib/browser/api/browser-window.ts#L75) | 判据是 `constructor.name === 'BrowserWindow'`，它来自 [electron_api_browser_window.cc:402](../../../electron/shell/browser/api/electron_api_browser_window.cc#L402) 的 `SetClassName` |
| `win.contentView.addChildView()` 加的东西被页面盖住 | [electron_api_browser_window.cc:110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110) | 主 WebContentsView 在索引 0（最底）。加的内容默认在它之上；若被盖住，检查是否用了 `addChildViewAt(v, 0)` |
| 点关闭按钮没关窗 | [electron_api_browser_window.cc:183](../../../electron/shell/browser/api/electron_api_browser_window.cc#L183) | `OnCloseButtonClicked` 刻意 `prevent_default = true`，先跑 `beforeunload`。页面 `returnValue` 非空就会真的拦住 |
| 自己加了 `window-all-closed` 监听后应用不退出了 | [init.ts:90](../../../electron/lib/browser/init.ts#L90) | 内置监听器看 `listenerCount === 1`，你加一个它就弃权。要退出得自己调 `app.quit()` |
| `app.quit()` 之后没收到 `window-all-closed` | [browser.cc:330](../../../electron/shell/browser/browser.cc#L330) | `is_quitting_` 分支走 `NotifyAndShutdown()`，直接发 `will-quit`，跳过 `OnWindowAllClosed` |
| Linux 上窗口没有标题栏/按钮错位 | [native_window_views.cc:325](../../../electron/shell/browser/native_window_views.cc#L325) 起的 `BUILDFLAG(IS_LINUX)` 块 | `wm_role_name` / `wm_class_name` / `wayland_app_id` 的拼装；自绘 frame 在 `ui/views/electron_frame_view_linux.cc` |
| Linux 上自定义 `_NET_WM_WINDOW_TYPE` 不生效 | [x_window_utils.h:15](../../../electron/shell/browser/ui/x/x_window_utils.h#L15) | 先确认构建期 `ozone_platform_x11` 为真（[BUILD.gn:929](../../../electron/BUILD.gn#L929)），Wayland 下这 6 个文件不编译 |
| Linux 上全局菜单栏（Unity 风格）不出现 | [x_window_utils.h:18](../../../electron/shell/browser/ui/x/x_window_utils.h#L18) + [native_window_views.cc:1500](../../../electron/shell/browser/native_window_views.cc#L1500) 附近 | 要总线上有 `com.canonical.AppMenu.Registrar`；没有就退回窗口内 `MenuBar` |
| Tray 图标在 Linux 上不显示 | [tray_icon_linux.cc:183](../../../electron/shell/browser/ui/tray_icon_linux.cc#L183) | 走 D-Bus StatusNotifier，失败会回退 `StatusIconGtk`（[status_icon_gtk.h:23](../../../electron/shell/browser/ui/status_icon_gtk.h#L23)）；两者都要 GTK 可用 |
| `tray.on('click')` 不触发 | [tray_icon.cc:21](../../../electron/shell/browser/ui/tray_icon.cc#L21) | `TrayIcon::NotifyClicked` 是唯一入口，平台实现没调就等于没事件。mac 上可先用 `setIgnoreDoubleClickEvents` 排除单击/双击竞争 |
| 菜单项 `{ role: 'quit', click: fn }` 只跑了 quit | [electron_api_menu_item.cc:544](../../../electron/shell/browser/api/electron_api_menu_item.cc#L544) | 构造期 role 优先、`return false` 让 click 也跑；但**事后** `item.click = fn` 会整体覆盖（`replaced_click_` 分支直接 `return`） |
| 菜单点击后窗口尺寸跳一下 | [native_window_views.cc:1526](../../../electron/shell/browser/native_window_views.cc#L1526) 的 `SetRootViewMenu` | 设菜单会改 content size 约束（要让出菜单栏高度），源码里有 `should_reset_size` 判断 |
| `openDevTools()` 开了但没 dock 在窗口里 | [electron_api_web_contents.cc:4616](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4616) | `type_` 是 `kWebView`/`kBackgroundPage` 或 `!owner_window()` 时强制 `state = "detach"`；WCO 开启时也会被强制 undock |
| `web-contents-created` 里调 `openDevTools()` 无效 | [electron_api_web_contents.cc:4641](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4641) 的 `pending_devtools_open_` | 那时 owner window 还没设好，调用被挂起，等 `SetOwnerWindow` 重放（[L3796](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3796)） |
| DevTools 切换 dock 模式后焦点/滚动丢失 | [inspectable_web_contents_view.cc:226](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L226) | `SetIsDocked` 第一行就 `CloseDevTools()`，属设计 |
| 拖拽区域（`-webkit-app-region: drag`）无效 | [electron_api_browser_window.cc:84](../../../electron/shell/browser/api/electron_api_browser_window.cc#L84) | 只有 `BrowserWindow` 构造时会 `RegisterDraggableRegionProvider`。纯 `BaseWindow + WebContentsView` 需自己接 |
| 窗口第一次出现的位置不对 | [native_window.cc:275](../../../electron/shell/browser/native_window.cc#L275) 附近的 `RestoreWindowState` | 持久化状态覆盖了传进来的 `x/y`；`options.windowStatePersistence` 控制 |
| Windows 上 `setPosition` 不准 | [native_window.cc:230](../../../electron/shell/browser/native_window.cc#L230) 的 `BUILDFLAG(IS_WIN)` 双调 | 源码注释说是 issue 10862 的 workaround，刻意调两次 |

### 5.2 只读排查命令集（禁用 `npx`）

```bash
cd /home/edwin/SourceCode/electron

# ---- 当前平台到底编了哪个 NativeWindow 实现 ----
# 非 macOS → lib_sources_views；macOS → lib_sources_mac
grep -n "lib_sources_views\|lib_sources_mac\b" BUILD.gn
grep -n "native_window_views.cc\|native_window_mac.mm" filenames.gni

# ---- 两份 NativeWindow::Create 定义 ----
grep -rn "std::unique_ptr<NativeWindow> NativeWindow::Create" shell/browser/

# ---- ui/ 各子目录的编译归属 ----
for d in cocoa views win gtk x webui; do
  printf '%-8s ' "$d"
  awk -v pat="shell/browser/ui/$d/" '/^  lib_sources/{var=$1} index($0,pat){print var" "$0; exit}' filenames.gni
done

# ---- 一棵窗口的 id 关系（两个计数器）----
grep -n "next_id_\|window_id_\|base_window_id_" shell/browser/native_window.h \
  shell/common/gin_helper/trackable_object.h

# ---- 谁在用哪个 id ----
grep -rn "window_id()" shell/browser/            # 只有 accessibility_ui.cc
grep -rn "base_window_id()" shell/browser/       # devtools_manager_delegate.cc + BrowserWindow::From

# ---- 菜单回调链的六个点 ----
grep -n "ActivatedAt\|RunBuiltInAction\|CallClick\|ClickThunk" \
  shell/browser/ui/electron_menu_model.cc shell/browser/api/electron_api_menu*.cc

# ---- Tray 平台工厂 ----
grep -rn "TrayIcon\* TrayIcon::Create" shell/browser/ui/

# ---- window-all-closed 全链 ----
grep -rn "OnWindowAllClosed" shell/browser/ | grep -v observer.h
grep -n "window-all-closed" lib/browser/init.ts

# ---- 窗口规模（本文第 3.0 节表格的复现）----
wc -l shell/browser/native_window*.h shell/browser/native_window*.cc \
      shell/browser/native_window*.mm 2>/dev/null
find shell/browser/ui -type f | wc -l
find shell/browser/ui -type f -exec cat {} + | wc -l
for d in cocoa views win gtk x webui; do
  printf '%-8s files=%-4s lines=%s\n' "$d" \
    "$(find shell/browser/ui/$d -type f | wc -l)" \
    "$(find shell/browser/ui/$d -type f -exec cat {} + | wc -l)"
done

# ---- 本文档自检 ----
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_anchors.py --doc 04
python3 plan/verify_structure.py --doc 04
```

> 关于禁用 `npx`：仓库 `CLAUDE.md` 的硬规则是直接调 `node_modules/.bin/<tool>` 或
> `yarn <tool>`。上面一条都没用到包管理器，全部是 `grep` / `awk` / `find` / `wc` 与
> 本项目自己的 `python3 plan/*.py`。

---

## 6. 与其他流程的衔接

### 6.1 本文的产出：`H-NATIVE-WINDOW`（一对一，04 → 05）

这是一条**严格一对一**的锚点（`plan.md` 第三节），内容的实质是：

> **窗口层负责「拿到一个 `NativeWindow*` 并给它一个 `InspectableWebContentsView`」；
> 页面层负责「那个 `WebContents` 里加载什么」。两者之间唯一的交接面就是
> `NativeWindow::Create` 的返回值 + `InitPrimaryWebContentsView`。**

具体交给 FLOW-05 的三样东西：

| 交出物 | 定义位置 | FLOW-05 拿它做什么 |
| --- | --- | --- |
| `NativeWindow*`（抽象，不关心平台） | 声明 [native_window.h:73](../../../electron/shell/browser/native_window.h#L73)，实现 views [L2135](../../../electron/shell/browser/native_window_views.cc#L2135) / mac [L1888](../../../electron/shell/browser/native_window_mac.mm#L1888) | 在导航/`<webview>` 场景里判断「有没有 owner window」、决定 DevTools 默认 dock 模式 |
| `primary_web_contents_view()` | [native_window.h:421](../../../electron/shell/browser/native_window.h#L421)，实现 [native_window.cc:161](../../../electron/shell/browser/native_window.cc#L161) | 判断「当前窗口的主体内容视图是谁」；Linux 自绘 frame 用它算边框（见 `electron_frame_view_linux.cc`） |
| `InitPrimaryWebContentsView(view)` | [native_window.cc:166](../../../electron/shell/browser/native_window.cc#L166) | 只有它能设置这个 tracker；`CHECK(!primary_web_contents_view_)` 保证**一个窗口只能有一个主内容视图** |

`CHECK(!primary_web_contents_view_)`（[native_window.cc:169](../../../electron/shell/browser/native_window.cc#L169)）
这条断言是跨流程的硬约束：**FLOW-05 不能在一个已经有主内容视图的窗口上再挂一个**。
`BrowserWindow` 的构造路径天然满足它（只调一次），但自己拼 `BaseWindow + WebContentsView`
的代码要小心。

### 6.2 本文的输入：`H-MAIN-PARTS`（广播，01 → 03/04/05）

`ElectronBrowserMainParts` 给窗口层的只有一件事：**Local State 的 `PrefService`**。

`NativeWindow` 的窗口状态持久化（`windowStatePersistence`）需要它：

```cpp
if (auto* browser_process =
        electron::ElectronBrowserMainParts::Get()->browser_process()) {
  prefs_ = browser_process->local_state();
}
```
（[native_window.cc:135](../../../electron/shell/browser/native_window.cc#L135) 附近）

`PrefService` 只在 `window_state_persistence_enabled_ && !window_name_.empty()`
时才会被取（[native_window.cc:130](../../../electron/shell/browser/native_window.cc#L130) 的 if 条件），
否则留空。这解释了为什么「不给 `name` 选项时持久化静默失效」——
构造里有 `LOG(WARNING)` 明说这一点。

### 6.3 与其他 FLOW 的边界

| 相邻流程 | 交界面 | 边界判据 |
| --- | --- | --- |
| [FLOW-01 启动时序](./01-boot-sequence.md) | `ready` 事件之后才允许建 `BrowserWindow` | 窗口层只**检查** `is_ready()`（[electron_api_browser_window.cc:369](../../../electron/shell/browser/api/electron_api_browser_window.cc#L369)），不负责触发它 |
| [FLOW-02 native↔JS 绑定](./02-native-js-bridge.md) | `electron_browser_window` / `electron_browser_base_window` / `electron_browser_menu` / `electron_browser_tray` / `electron_browser_view` 五个 binding 名 | 本文只讲「这五个 binding 各自导出什么」，不说宏怎么展开、注册表怎么登记 |
| FLOW-05 webContents 与导航（`05-webcontents-navigation.md`，本轮尚未产出） | `WebContentsView` / `InspectableWebContents` | 窗口层负责**创建并摆放**它们，页面层负责**里面发生了什么**。判断线：出现 `LoadURL` / `DidFinishLoad` / `NavigationEntry` 就归 05 |
| [FLOW-06 进程模型与 IPC](./06-process-model-ipc.md) | 无直接交面 | 菜单/Tray 的 `click` 回调是**进程内**的 C++→JS 调用，不经过 Mojo。这点容易误解：`tray.on('click')` 不是 IPC |
| [FLOW-08 构建与 patches](./08-build-patches.md) | `filenames.gni` 的 `lib_sources_views` / `lib_sources_mac` 决定「哪份 `NativeWindow::Create` 参与编译」 | 本文只引用结论，patch 机制本身归 08 |

### 6.4 关于 `H-NATIVE-WINDOW` 闭合的实测说明

`plan/verify_structure.py --doc 04` 会报 **1 条 handoff 未闭合**。这不是内容缺失，
而是脚本口径的必然结果，实验可复现：

```bash
cd /home/edwin/SourceCode/source_learn/electron
python3 plan/verify_structure.py --doc 04     # 报 H-NATIVE-WINDOW -> FLOW-05/out 未闭合
python3 plan/verify_structure.py              # 全量模式；05 存在时才会闭合
```

原因在 `verify_structure.py` 的 `discover_docs(only)`：带 `--doc` 时它把不在
`04*` 前缀内的文档全部过滤掉，于是 FLOW-05 的回执行永远进不了 `declared` 集合。
换句话说，**任何「一对一 + 04→05」的声明在 `--doc 04` 模式下都不可能通过**，
与 FLOW-06 声明 `H-IPC-MOJOM -> FLOW-07/out` 时遇到的是同一个问题
（06 交付时同样报 1 条，已在其 `open_questions` 记录）。

**这个判断做过对照实验**（在临时目录里复制 `plan/` + `docs/`，不污染本仓库）：
造一份只声明反向 `H-NATIVE-WINDOW -> FLOW-04/in` 的最小 FLOW-05，然后

| 运行方式 | 结果 |
| --- | --- |
| `--doc 04`，且 05 **存在** | 仍报同一条未闭合 —— 证明 `--doc` 模式下 05 被 `discover_docs` 过滤掉，与 05 是否已写无关 |
| 全量模式，且 05 **存在** | FLOW-04 的这一条不再出现（剩下的告警来自 00 的互链和我造的假 05 缺锚点表） |

实验同时暴露了第二个口径问题（本文已规避）：`parse_handoff` 是对**全文**做
`anchor:` / `peer:` / `dir:` 三连正则的，不区分 front-matter 与正文代码块。
所以本文 6.4 节**不贴**那段 YAML 示例——否则会被当成一条真实声明，
凭空多出一个 `FLOW-04 -> FLOW-04` 的自环 handoff。

按 `plan.md` 第三节该锚点被显式标注为「一对一」，本文**不做规避**：
不改写成广播、不自造 anchor_id、不删 handoff。闭合的正确做法是 FLOW-05 交付时
在其 front-matter 的 `handoff` 块里补一条反向声明——锚点仍写 `H-NATIVE-WINDOW`，
对端写 `FLOW-04`、方向写 `in`（方向值只能是 `in` 或 `out`，此处必须是 `in`）。
补上之后用**不带 `--doc`** 的全量模式校验即可闭合。这条已写进本文 `open_questions` 第一条。

> 注：本节不贴那段 YAML 原文，因为 `verify_structure.py` 的 `parse_handoff`
> 是**对全文**做 `anchor:` / `peer:` / `dir:` 三连正则匹配的，不区分「front-matter」
> 与「正文代码块」。在正文里贴示例会被当成一条真实声明，从而凭空多出一个
> `FLOW-04 -> FLOW-04` 的自环 handoff。这是该脚本的一个已知口径特性。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `NativeWindow` | [native_window.h:63](../../../electron/shell/browser/native_window.h#L63) | 平台无关窗口抽象基类，继承 `views::WidgetDelegate` |
| `NativeWindow::Create` | [native_window.h:73](../../../electron/shell/browser/native_window.h#L73) | 平台窗口工厂声明（`entry_anchor`） |
| `InitPrimaryWebContentsView` | [native_window.h:421](../../../electron/shell/browser/native_window.h#L421) | 记录「主内容视图」的 getter 声明 |
| `base_window_id` | [native_window.h:443](../../../electron/shell/browser/native_window.h#L443) | `win.id` 的来源，由 `api::BaseWindow` 传入 |
| `NativeWindow`（构造） | [native_window.h:473](../../../electron/shell/browser/native_window.h#L473) | protected 构造函数，只接受 `base_window_id` + options + parent |
| `next_id_` | [native_window.h:529](../../../electron/shell/browser/native_window.h#L529) | `window_id_` 的静态计数器（与 `base_window_id` 不同源） |
| `base_window_id_` | [native_window.h:533](../../../electron/shell/browser/native_window.h#L533) | 成员声明：`api::BaseWindow` 的 id |
| `primary_web_contents_view_` | [native_window.h:632](../../../electron/shell/browser/native_window.h#L632) | `views::ViewTracker` 弱引用，防 view 比窗口先死 |
| `SetMenu`（虚） | [native_window.h:210](../../../electron/shell/browser/native_window.h#L210) | 平台菜单的默认空实现（mac 不覆写） |
| `NativeWindow::NativeWindow` | [native_window.cc:95](../../../electron/shell/browser/native_window.cc#L95) | 解析 frame/transparent/modal 等纯选项 |
| `AddWindow` | [native_window.cc:158](../../../electron/shell/browser/native_window.cc#L158) | 进全局 `WindowList`，`window-all-closed` 从此开始计数 |
| `primary_web_contents_view` | [native_window.cc:161](../../../electron/shell/browser/native_window.cc#L161) | 主内容视图的实现（`static_cast` 到 `InspectableWebContentsView`） |
| `InitPrimaryWebContentsView` | [native_window.cc:166](../../../electron/shell/browser/native_window.cc#L166) | 设置主内容视图；`CHECK(!...)` 保证只能设一次 |
| `InitFromOptions` | [native_window.cc:182](../../../electron/shell/browser/native_window.cc#L182) | 270 行选项应用，含持久化状态恢复与 `Show()` |
| `NotifyWindowCloseButtonClicked` | [native_window.cc:558](../../../electron/shell/browser/native_window.cc#L558) | 关闭按钮的两段式询问（`close` 事件 → 平台关闭） |
| `NotifyWindowClosed` | [native_window.cc:576](../../../electron/shell/browser/native_window.cc#L576) | 唯一的窗口已关通知点：`is_closed_` + 扇出 + 移出 WindowList |
| `FromWidget` | [native_window.cc:314](../../../electron/shell/browser/native_window.cc#L314) | 从 `views::Widget` 反查 `NativeWindow`（靠 native property） |
| `NativeWindowViews` | [native_window_views.h:52](../../../electron/shell/browser/native_window_views.h#L52) | Windows/Linux 实现（`!is_mac` 时唯一编入者） |
| `NativeWindowViews::NativeWindowViews` | [native_window_views.cc:205](../../../electron/shell/browser/native_window_views.cc#L205) | 构造 `views::Widget`，设置 WM_CLASS / wayland_app_id |
| `widget()->Init` | [native_window_views.cc:340](../../../electron/shell/browser/native_window_views.cc#L340) | 真正创建平台窗口的那一刻 |
| `SetNativeWindowProperty` | [native_window_views.cc:341](../../../electron/shell/browser/native_window_views.cc#L341) | 把 `this` 挂到 widget 上，供 `FromWidget` 反查 |
| `NativeWindow::Create`（views） | [native_window_views.cc:2135](../../../electron/shell/browser/native_window_views.cc#L2135) | Win/Linux 的工厂定义 |
| `NativeWindowViews::Close` | [native_window_views.cc:585](../../../electron/shell/browser/native_window_views.cc#L585) | 先查 `IsClosable()`，再 `widget()->Close()` |
| `NativeWindowViews::CloseImmediately` | [native_window_views.cc:594](../../../electron/shell/browser/native_window_views.cc#L594) | `widget()->CloseNow()`，跳过询问 |
| `NativeWindowViews::SetContentView` | [native_window_views.cc:570](../../../electron/shell/browser/native_window_views.cc#L570) | 把 `api::View` 的 `views::View` 挂进 `RootView` |
| `NativeWindowViews::SetMenu` | [native_window_views.cc:1480](../../../electron/shell/browser/native_window_views.cc#L1480) | Linux 优先全局菜单栏，否则窗口内 `MenuBar` |
| `NativeWindowViews::OnWidgetDestroyed` | [native_window_views.cc:1974](../../../electron/shell/browser/native_window_views.cc#L1974) | views 侧的窗口销毁回调 → `NotifyWindowClosed` |
| `NativeWindowMac` | [native_window_mac.h:32](../../../electron/shell/browser/native_window_mac.h#L32) | macOS 实现（`is_mac` 时唯一编入者） |
| `NativeWindowMac::NativeWindowMac` | [native_window_mac.mm:120](../../../electron/shell/browser/native_window_mac.mm#L120) | 建 `RootViewMac`、注册 NativeTheme/Display 观察者 |
| `NativeWindowMac::Close` | [native_window_mac.mm:349](../../../electron/shell/browser/native_window_mac.mm#L349) | 处理全屏过渡中的延迟关闭 |
| `NativeWindowMac::SetContentView` | [native_window_mac.mm:327](../../../electron/shell/browser/native_window_mac.mm#L327) | mac 的视图挂载（与 views 语义一致、实现不同） |
| `NativeWindow::Create`（mac） | [native_window_mac.mm:1888](../../../electron/shell/browser/native_window_mac.mm#L1888) | macOS 工厂：app shim 分支 → `NativeWindowMacRemote` |
| `NativeWindowMacRemote` | [native_window_mac_remote.h:46](../../../electron/shell/browser/native_window_mac_remote.h#L46) | app shim 进程里的窗口代理（独立 1,070 行实现） |
| `windowWillClose` | [electron_ns_window_delegate.mm:376](../../../electron/shell/browser/ui/cocoa/electron_ns_window_delegate.mm#L376) | mac 侧唯一的窗口销毁通知点 |
| `ElectronNSWindow` | [electron_ns_window.h:30](../../../electron/shell/browser/ui/cocoa/electron_ns_window.h#L30) | `NativeWidgetMacNSWindow` 子类 |
| `WindowButtonsProxy` | [window_buttons_proxy.h:25](../../../electron/shell/browser/ui/cocoa/window_buttons_proxy.h#L25) | 红绿灯按钮的位置/显隐代理（hover 显示等） |
| `RootViewMac` | [root_view_mac.h:15](../../../electron/shell/browser/ui/cocoa/root_view_mac.h#L15) | mac 的窗口根视图，只负责 min/max size |
| `BaseWindow` | [electron_api_base_window.h:40](../../../electron/shell/browser/api/electron_api_base_window.h#L40) | JS 侧 `BaseWindow` 的 C++ 宿主 |
| `GetID` | [electron_api_base_window.h:214](../../../electron/shell/browser/api/electron_api_base_window.h#L214) | `weak_map_id()` 的对外出口，就是 `win.id` |
| `BaseWindow::BaseWindow` | [electron_api_base_window.cc:130](../../../electron/shell/browser/api/electron_api_base_window.cc#L130) | 建 `NativeWindow` + 默认 contentView + 图标 |
| `NativeWindow::Create`（调用点） | [electron_api_base_window.cc:152](../../../electron/shell/browser/api/electron_api_base_window.cc#L152) | `H-NATIVE-WINDOW` 的实际调用位置 |
| `View::Create` | [electron_api_base_window.cc:155](../../../electron/shell/browser/api/electron_api_base_window.cc#L155) | 每个窗口默认带一个 `contentView` |
| `BaseWindow::OnWrapped` | [electron_api_base_window.cc:165](../../../electron/shell/browser/api/electron_api_base_window.cc#L165) | 非 mac：把应用菜单设为该窗口的菜单栏 |
| `BaseWindow::BaseWindow`（args 版） | [electron_api_base_window.cc:174](../../../electron/shell/browser/api/electron_api_base_window.cc#L174) | 独立 `BaseWindow` 的构造函数，末尾 `InitFromOptions` |
| `~BaseWindow` | [electron_api_base_window.cc:182](../../../electron/shell/browser/api/electron_api_base_window.cc#L182) | `DeleteSoon(window_)`，避免在遍历中析构 |
| `BaseWindow::InitWith` | [electron_api_base_window.cc:194](../../../electron/shell/browser/api/electron_api_base_window.cc#L194) | 存 `self_ref_`，防 JS 对象被提前 GC |
| `BaseWindow::OnWindowClosed` | [electron_api_base_window.cc:207](../../../electron/shell/browser/api/electron_api_base_window.cc#L207) | 销毁顺序的权威实现（7 步） |
| `MarkDestroyed` | [electron_api_base_window.cc:218](../../../electron/shell/browser/api/electron_api_base_window.cc#L218) | 清空 internal field，此后方法全抛 `Object has been destroyed` |
| `BaseWindow::SetContentView` | [electron_api_base_window.cc:417](../../../electron/shell/browser/api/electron_api_base_window.cc#L417) | JS `setContentView` 的实现，转给 `NativeWindow` |
| `GetContentView` | [electron_api_base_window.cc:776](../../../electron/shell/browser/api/electron_api_base_window.cc#L776) | JS `contentView` getter（与 `GetContentsView` 不是一个东西） |
| `BaseWindow::New` | [electron_api_base_window.cc:966](../../../electron/shell/browser/api/electron_api_base_window.cc#L966) | `new BaseWindow()` 的入口，**没有** ready 检查 |
| `BaseWindow::GetConstructorTemplate` | [electron_api_base_window.cc:1049](../../../electron/shell/browser/api/electron_api_base_window.cc#L1049) | 只建一次的构造器模板，`BrowserWindow` 继承它 |
| `BaseWindow::BuildPrototype` | [electron_api_base_window.cc:1060](../../../electron/shell/browser/api/electron_api_base_window.cc#L1060) | 设置类名 + 注入 EventEmitter/Destroyable + 绑定全部方法 |
| `SetProperty<&BaseWindow::GetID>` | [electron_api_base_window.cc:1268](../../../electron/shell/browser/api/electron_api_base_window.cc#L1268) | `id` 作为 C++ getter 属性，销毁后失效 |
| `fromId` | [electron_api_base_window.cc:1286](../../../electron/shell/browser/api/electron_api_base_window.cc#L1286) | 静态方法，靠弱表反查窗口 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE`（base_window） | [electron_api_base_window.cc:1298](../../../electron/shell/browser/api/electron_api_base_window.cc#L1298) | 注册 `electron_browser_base_window` binding |
| `SetMenuNatively` | [electron_api_base_window.cc:623](../../../electron/shell/browser/api/electron_api_base_window.cc#L623) | 菜单交给 `NativeWindow::SetMenu`，并持有 cppgc 引用 |
| `BaseWindow::SetMenu` | [electron_api_base_window.cc:634](../../../electron/shell/browser/api/electron_api_base_window.cc#L634) | JS `setMenu` 的实现（支持 `null` 移除） |
| `BrowserWindow` | [electron_api_browser_window.h:21](../../../electron/shell/browser/api/electron_api_browser_window.h#L21) | `class BrowserWindow : public BaseWindow` |
| `BrowserWindow::BrowserWindow` | [electron_api_browser_window.cc:29](../../../electron/shell/browser/api/electron_api_browser_window.cc#L29) | 建窗全链的起点（7 跳） |
| `WebContentsView::Create` | [electron_api_browser_window.cc:76](../../../electron/shell/browser/api/electron_api_browser_window.cc#L76) | 绕道 JS 构造器创建内容视图 |
| `RegisterDraggableRegionProvider` | [electron_api_browser_window.cc:84](../../../electron/shell/browser/api/electron_api_browser_window.cc#L84) | 把 `-webkit-app-region: drag` 接到窗口的 hit test |
| `InitPrimaryWebContentsView`（调用） | [electron_api_browser_window.cc:86](../../../electron/shell/browser/api/electron_api_browser_window.cc#L86) | 告知窗口「这是主内容视图」 |
| `AddChildViewAt` | [electron_api_browser_window.cc:110](../../../electron/shell/browser/api/electron_api_browser_window.cc#L110) | 索引 0 = 画在最底，用户内容在上 |
| `InitFromOptions`（调用） | [electron_api_browser_window.cc:114](../../../electron/shell/browser/api/electron_api_browser_window.cc#L114) | 全部就绪后才应用选项并 `Show()` |
| `~BrowserWindow` | [electron_api_browser_window.cc:117](../../../electron/shell/browser/api/electron_api_browser_window.cc#L117) | 主动销毁 WebContents，避免泄漏 |
| `WebContentsDestroyed` | [electron_api_browser_window.cc:139](../../../electron/shell/browser/api/electron_api_browser_window.cc#L139) | 页面死 → 窗口 `CloseImmediately()` |
| `OnCloseButtonClicked` | [electron_api_browser_window.cc:183](../../../electron/shell/browser/api/electron_api_browser_window.cc#L183) | 先跑 `beforeunload` 再关（刻意 `prevent_default = true`） |
| `BrowserWindow::New` | [electron_api_browser_window.cc:367](../../../electron/shell/browser/api/electron_api_browser_window.cc#L367) | `new BrowserWindow()` 入口，含参数与 parent 校验 |
| `ThrowError`（ready 检查） | [electron_api_browser_window.cc:370](../../../electron/shell/browser/api/electron_api_browser_window.cc#L370) | `Cannot create BrowserWindow before app is ready` |
| `BuildPrototype`（BrowserWindow） | [electron_api_browser_window.cc:400](../../../electron/shell/browser/api/electron_api_browser_window.cc#L400) | 只加 3 个成员：`focusOnWebView`/`blurWebView`/`webContents` |
| `BrowserWindow::From` | [electron_api_browser_window.cc:410](../../../electron/shell/browser/api/electron_api_browser_window.cc#L410) | 从 `NativeWindow` 反查 JS 对象（用 `base_window_id`） |
| `CreateConstructor` | [electron_api_browser_window.cc:433](../../../electron/shell/browser/api/electron_api_browser_window.cc#L433) | 创建 `BrowserWindow` 构造函数 |
| `GetConstructorTemplate`（继承） | [electron_api_browser_window.cc:435](../../../electron/shell/browser/api/electron_api_browser_window.cc#L435) | **JS 原型继承的唯一来源**：把 `BaseWindow` 模板作为 parent |
| `NODE_LINKED_BINDING_CONTEXT_AWARE`（browser_window） | [electron_api_browser_window.cc:440](../../../electron/shell/browser/api/electron_api_browser_window.cc#L440) | 注册 `electron_browser_window` binding（`exit_anchor`） |
| `CreateConstructorTemplate` | [constructor.h:87](../../../electron/shell/common/gin_helper/constructor.h#L87) | 构造器模板工厂，`NDEBUG` 下断言「一个类型只能建一次」 |
| `templ->Inherit` | [constructor.h:101](../../../electron/shell/common/gin_helper/constructor.h#L101) | JS 原型链在此建立（代码里没有 JS 侧桥接） |
| `WrappableBase::InitWith` | [wrappable.cc:40](../../../electron/shell/common/gin_helper/wrappable.cc#L40) | 绑定 wrapper 与 C++ 对象 |
| `_init` 回调 | [wrappable.cc:52](../../../electron/shell/common/gin_helper/wrappable.cc#L52) | 自动调用 JS 侧 `_init`（`browser-window.ts` 靠它注入） |
| `next_id_`（TrackableObject） | [trackable_object.h:39](../../../electron/shell/common/gin_helper/trackable_object.h#L39) | `base_window_id` 的真正来源 |
| `FromWeakMapID` | [trackable_object.h:70](../../../electron/shell/common/gin_helper/trackable_object.h#L70) | 弱表反查，`fromId` 的实现基础 |
| `RemoveFromWeakMap` | [trackable_object.h:101](../../../electron/shell/common/gin_helper/trackable_object.h#L101) | `OnWindowClosed` 时调用，之后 `fromId` 返回 null |
| `Object has been destroyed` | [function_template.cc:32](../../../electron/shell/common/gin_helper/function_template.cc#L32) | 销毁后调方法的统一错误文案 |
| `BaseWindow`（lib） | [base-window.ts:4](../../../electron/lib/browser/api/base-window.ts#L4) | 直接 `_linkedBinding('electron_browser_base_window')` |
| `setTouchBar` | [base-window.ts:6](../../../electron/lib/browser/api/base-window.ts#L6) | `BaseWindow` 唯一的 JS 侧加工（macOS TouchBar） |
| `module.exports = BaseWindow` | [base-window.ts:10](../../../electron/lib/browser/api/base-window.ts#L10) | `lib/browser/api/` 的导出约定 |
| `BrowserWindow`（lib） | [browser-window.ts:4](../../../electron/lib/browser/api/browser-window.ts#L4) | 直接 `_linkedBinding('electron_browser_window')` |
| `BrowserWindow.prototype._init` | [browser-window.ts:6](../../../electron/lib/browser/api/browser-window.ts#L6) | 全部 JS 侧窗口装配的入口 |
| `Object.defineProperty`（id） | [browser-window.ts:13](../../../electron/lib/browser/api/browser-window.ts#L13) | 抄一份 `id` 成 data property，销毁后仍可读 |
| `isBrowserWindow` | [browser-window.ts:75](../../../electron/lib/browser/api/browser-window.ts#L75) | 靠 `constructor.name` 过滤，依赖 C++ 的 `SetClassName` |
| `BrowserWindow.fromId` | [browser-window.ts:79](../../../electron/lib/browser/api/browser-window.ts#L79) | 包一层 `BaseWindow.fromId` + 类型过滤 |
| `addBrowserView` | [browser-window.ts:177](../../../electron/lib/browser/api/browser-window.ts#L177) | 旧 API 内部其实在调 `contentView.addChildView`（[L186](../../../electron/lib/browser/api/browser-window.ts#L186)） |
| `browserModuleList` 的 `BaseWindow` | [module-list.ts:7](../../../electron/lib/browser/api/module-list.ts#L7) | `BaseWindow` 模块入口 |
| `browserModuleList` 的 `BrowserWindow` | [module-list.ts:9](../../../electron/lib/browser/api/module-list.ts#L9) | `BrowserWindow` 模块入口 |
| `browserModuleList` 的 `View` | [module-list.ts:44](../../../electron/lib/browser/api/module-list.ts#L44) | `View` 直接指向 binding，无中间文件 |
| `browserModuleList` 的 `WebContentsView` | [module-list.ts:47](../../../electron/lib/browser/api/module-list.ts#L47) | 同上 |
| `defineProperties` | [define-properties.ts:22](../../../electron/lib/common/define-properties.ts#L22) | 惰性 getter 装配，`require('electron')` 的落脚点 |
| `View` | [electron_api_view.h:54](../../../electron/shell/browser/api/electron_api_view.h#L54) | JS 可见的 View 包装（cppgc 管理，`View::Host` 持原生侧） |
| `View::Host` | [electron_api_view.h:151](../../../electron/shell/browser/api/electron_api_view.h#L151) | 原生 peer：持 `views::View` 与所有原生注册 |
| `View::Create` | [electron_api_view.cc:687](../../../electron/shell/browser/api/electron_api_view.cc#L687) | 绕道 JS 构造器创建 View |
| `WebContentsView` | [electron_api_web_contents_view.h:31](../../../electron/shell/browser/api/electron_api_web_contents_view.h#L31) | `View` 的子类，额外拥有一个 `WebContents` |
| `WebContentsView::Create` | [electron_api_web_contents_view.cc:504](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L504) | 同上手法：走 JS 构造器 |
| `WebContentsViewHost` | [electron_api_web_contents_view.cc:145](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L145) | 同时是 WebContentsObserver / NativeWindowObserver / DraggableRegionProvider |
| `TakeInspectableView` | [electron_api_web_contents_view.cc:77](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L77) | 把 `InspectableWebContentsView` 放进容器 |
| `container()->TakeInspectableView` | [electron_api_web_contents_view.cc:214](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L214) | Host 构造时领养 inspectable view |
| `WebContentsContainerView` | [electron_api_web_contents_view.cc:62](../../../electron/shell/browser/api/electron_api_web_contents_view.cc#L62) | 真正被挂进窗口视图树的那一层 |
| `InspectableWebContents` | [inspectable_web_contents.h:38](../../../electron/shell/browser/ui/inspectable_web_contents.h#L38) | DevTools 宿主：同时是 `DevToolsAgentHostClient` 与 WebContentsObserver |
| `view_(new InspectableWebContentsView` | [inspectable_web_contents.cc:392](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L392) | **每个 WebContents 天生带一个 DevTools 视图**，不是开时才建 |
| `GetView` | [inspectable_web_contents.cc:431](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L431) | 窗口层拿到的就是这个 view |
| `SetDevToolsWebContents` | [inspectable_web_contents.cc:481](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L481) | 允许 app 自带 DevTools 前端 |
| `ShowDevTools` | [inspectable_web_contents.cc:491](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L491) | 建 dispatcher、读 dock prefs、建前端 WebContents |
| `managed_devtools_web_contents_` | [inspectable_web_contents.cc:539](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L539) | 内置前端的 WebContents 在此创建 |
| `LoadURL`（DevTools） | [inspectable_web_contents.cc:554](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L554) | 加载 `devtools://` 前端 |
| `AttachTo` | [inspectable_web_contents.cc:584](../../../electron/shell/browser/ui/inspectable_web_contents.cc#L584) | `AttachClient(this)`：后端会话绑定的核心一行 |
| `InspectableWebContentsView` | [inspectable_web_contents_view.h:39](../../../electron/shell/browser/ui/inspectable_web_contents_view.h#L39) | 唯一一个直接继承 `views::View` 的内容承载类 |
| `InspectableWebContentsView`（构造） | [inspectable_web_contents_view.cc:90](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L90) | 建 `devtools_web_view_` + `contents_web_view_` |
| `devtools_web_view_` | [inspectable_web_contents_view.cc:93](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L93) | docked DevTools 的宿主，初始不可见 |
| `AddChildViewRaw` | [inspectable_web_contents_view.cc:106](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L106) | 固定加两个子 view（0=DevTools，1=内容） |
| `ShowDevTools`（view） | [inspectable_web_contents_view.cc:142](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L142) | docked 与 detached 两条分支的分岔点 |
| `CloseDevTools`（view） | [inspectable_web_contents_view.cc:186](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L186) | 拆 context menu + 销毁 detached widget |
| `SetIsDocked` | [inspectable_web_contents_view.cc:225](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L225) | 先 `CloseDevTools()` 再重建，切换会丢状态 |
| `Layout`（view） | [inspectable_web_contents_view.cc:303](../../../electron/shell/browser/ui/inspectable_web_contents_view.cc#L303) | docked 时按 `DevToolsContentsResizingStrategy` 分配两块区域 |
| `InitWithWebContents` | [electron_api_web_contents.cc:2033](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2033) | WebContents 的全部初始化（含建 Inspectable） |
| `inspectable_web_contents_` | [electron_api_web_contents.cc:2063](../../../electron/shell/browser/api/electron_api_web_contents.cc#L2063) | `make_unique<InspectableWebContents>` 的确切位置 |
| `SetOwnerWindow` | [electron_api_web_contents.cc:3796](../../../electron/shell/browser/api/electron_api_web_contents.cc#L3796) | 设置 owner 并重放被挂起的 `openDevTools` |
| `OpenDevTools` | [electron_api_web_contents.cc:4616](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4616) | 可能被挂起（`pending_devtools_open_`） |
| `ShowDevToolsNow` | [electron_api_web_contents.cc:4664](../../../electron/shell/browser/api/electron_api_web_contents.cc#L4664) | 决定 dock state 并转给 Inspectable |
| `GetOwnerBrowserWindow` | [electron_api_web_contents.cc:5753](../../../electron/shell/browser/api/electron_api_web_contents.cc#L5753) | `BrowserWindow.fromWebContents` 的 C++ 实现 |
| `ElectronMenuModel` | [electron_menu_model.h:26](../../../electron/shell/browser/ui/electron_menu_model.h#L26) | `ui::MenuModel` 实现，**不拥有** Item |
| `Item` | [electron_menu_model.h:56](../../../electron/shell/browser/ui/electron_menu_model.h#L56) | 菜单项虚接口（GetLabel/GetAccelerator/IsChecked…） |
| `ActivatedAt`（model） | [electron_menu_model.cc:186](../../../electron/shell/browser/ui/electron_menu_model.cc#L186) | 平台点击 → delegate 的第一跳 |
| `delegate_->ActivatedAt` | [electron_menu_model.cc:187](../../../electron/shell/browser/ui/electron_menu_model.cc#L187) | 转给 `api::Menu` |
| `Menu` | [electron_api_menu.h:47](../../../electron/shell/browser/api/electron_api_menu.h#L47) | JS `Menu` 的 C++ 宿主（cppgc） |
| `Menu::ActivatedAt` | [electron_api_menu.cc:121](../../../electron/shell/browser/api/electron_api_menu.cc#L121) | 第二跳：建 `node::CallbackScope` 后调 `MenuItem::Activate` |
| `Popup` | [electron_api_menu.cc:355](../../../electron/shell/browser/api/electron_api_menu.cc#L355) | JS `menu.popup()` 的实现入口 |
| `SetApplicationMenuFromJS` | [electron_api_menu.cc:382](../../../electron/shell/browser/api/electron_api_menu.cc#L382) | JS `setApplicationMenu()` |
| `ChangeApplicationMenu` | [electron_api_menu.cc:451](../../../electron/shell/browser/api/electron_api_menu.cc#L451) | 非 mac：遍历所有窗口逐个设菜单 |
| `buildFromTemplate` | [electron_api_menu.cc:630](../../../electron/shell/browser/api/electron_api_menu.cc#L630) | 静态方法绑定点 |
| `NODE_LINKED_BINDING_CONTEXT_AWARE`（menu） | [electron_api_menu.cc:643](../../../electron/shell/browser/api/electron_api_menu.cc#L643) | 注册 `electron_browser_menu` |
| `Menu::BuildFromTemplate` | [electron_api_menu_template.cc:323](../../../electron/shell/browser/api/electron_api_menu_template.cc#L323) | JS 数组 → `MenuItem` 树的实现 |
| `Menu::Create` | [electron_api_menu_template.cc:391](../../../electron/shell/browser/api/electron_api_menu_template.cc#L391) | 模板构建时创建 Menu 实例 |
| `MenuViews` | [electron_api_menu_views.h:17](../../../electron/shell/browser/api/electron_api_menu_views.h#L17) | Win/Linux 的 Menu 子类 |
| `MenuViews::PopupAt` | [electron_api_menu_views.cc:32](../../../electron/shell/browser/api/electron_api_menu_views.cc#L32) | 用 `views::MenuRunner` 弹菜单 |
| `Menu::Create`（views） | [electron_api_menu_views.cc:108](../../../electron/shell/browser/api/electron_api_menu_views.cc#L108) | Win/Linux 的 Menu 工厂 |
| `MenuMac` | [electron_api_menu_mac.h:22](../../../electron/shell/browser/api/electron_api_menu_mac.h#L22) | macOS 的 Menu 子类 |
| `MenuMac::PopupAt` | [electron_api_menu_mac.mm:94](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L94) | 用 `NSMenu` 弹出 |
| `SetApplicationMenu`（mac） | [electron_api_menu_mac.mm:327](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L327) | 延到下一 runloop 装到 `NSApp.mainMenu` |
| `Menu::Create`（mac） | [electron_api_menu_mac.mm:354](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L354) | macOS 的 Menu 工厂 |
| `ElectronApplicationMenuHolder` | [electron_api_menu_mac.mm:27](../../../electron/shell/browser/api/electron_api_menu_mac.mm#L27) | 延迟安装主菜单时保持 Menu 存活的 holder |
| `menu_roles::Execute` | [electron_api_menu_roles.cc:302](../../../electron/shell/browser/api/electron_api_menu_roles.cc#L302) | `role` 的内置动作表（quit/copy/about…） |
| `MenuItem::Activate` | [electron_api_menu_item.cc:509](../../../electron/shell/browser/api/electron_api_menu_item.cc#L509) | 第三跳：取 focused 上下文 |
| `RunBuiltInAction` | [electron_api_menu_item.cc:544](../../../electron/shell/browser/api/electron_api_menu_item.cc#L544) | 先翻转 checkbox/radio，再跑 role |
| `CallClick` | [electron_api_menu_item.cc:561](../../../electron/shell/browser/api/electron_api_menu_item.cc#L561) | 第六跳：真正调用 JS 的 `click(item, window, event)` |
| `ClickThunk` | [electron_api_menu_item.cc:576](../../../electron/shell/browser/api/electron_api_menu_item.cc#L576) | 给 accelerator 用的反向入口 |
| `user_click_` | [electron_api_menu_item.cc:305](../../../electron/shell/browser/api/electron_api_menu_item.cc#L305) | 构造期 `options.click` 的存储点 |
| `v8::Function::New`（click） | [electron_api_menu_item.cc:756](../../../electron/shell/browser/api/electron_api_menu_item.cc#L756) | `click` getter 懒造 thunk |
| `MenuDelegate`（views） | [menu_delegate.h:29](../../../electron/shell/browser/ui/views/menu_delegate.h#L29) | `views::MenuDelegate` 的 Electron 实现 |
| `ExecuteCommand`（声明） | [menu_delegate.h:54](../../../electron/shell/browser/ui/views/menu_delegate.h#L54) | 平台命令分发的接口 |
| `MenuDelegate::ExecuteCommand` | [menu_delegate.cc:53](../../../electron/shell/browser/ui/views/menu_delegate.cc#L53) | 先通知观察者（auto-hide），再 `adapter_->ExecuteCommand` |
| `MenuBar` | [menu_bar.h:24](../../../electron/shell/browser/ui/views/menu_bar.h#L24) | 窗口内菜单栏（非全局菜单栏时的回退） |
| `OnBeforeExecuteCommand` | [menu_bar.cc:112](../../../electron/shell/browser/ui/views/menu_bar.cc#L112) | 点菜单前隐藏 auto-hide 菜单栏 |
| `MenuModelAdapter` | [menu_model_adapter.h:15](../../../electron/shell/browser/ui/views/menu_model_adapter.h#L15) | `views::MenuModelAdapter` 的子类，多接 accelerator 查询 |
| `RootView` | [root_view.h:25](../../../electron/shell/browser/ui/views/root_view.h#L25) | 窗口根视图（装 `MenuBar` + 内容） |
| `RootView::SetMenu` | [root_view.cc:43](../../../electron/shell/browser/ui/views/root_view.cc#L43) | 把 `ElectronMenuModel` 变成窗口内菜单栏 |
| `GlobalMenuBarX11` | [global_menu_bar_x11.h:36](../../../electron/shell/browser/ui/views/global_menu_bar_x11.h#L36) | Linux 全局菜单栏（Unity 风格总线） |
| `MenuGtk` | [gtk/menu_gtk.h:21](../../../electron/shell/browser/ui/gtk/menu_gtk.h#L21) | 用 GTK 手工搭菜单（仅 Tray 用） |
| `MenuGtk::MenuGtk` | [gtk/menu_gtk.cc:15](../../../electron/shell/browser/ui/gtk/menu_gtk.cc#L15) | 绑 `OnMenuItemActivated` 回调 |
| `OnMenuItemActivated` | [gtk/menu_gtk.cc:39](../../../electron/shell/browser/ui/gtk/menu_gtk.cc#L39) | GTK 菜单项 → `MenuModel::ActivatedAt` |
| `Menu`（lib） | [menu.ts:1](../../../electron/lib/browser/api/menu.ts#L1) | 3 行文件（取 binding + `module.exports`），功能全在 C++ `BuildPrototype` |
| `TrayIcon` | [tray_icon.h:25](../../../electron/shell/browser/ui/tray_icon.h#L25) | 平台 Tray 抽象（与 `NativeWindow` 同构的设计） |
| `TrayIcon::Create` | [tray_icon.h:27](../../../electron/shell/browser/ui/tray_icon.h#L27) | 平台 Tray 工厂声明（三份定义） |
| `NotifyClicked` | [tray_icon.cc:21](../../../electron/shell/browser/ui/tray_icon.cc#L21) | 平台事件 → 观察者扇出的唯一入口 |
| `TrayIconLinux` | [tray_icon_linux.h:21](../../../electron/shell/browser/ui/tray_icon_linux.h#L21) | Linux：`ui::StatusIconLinux` 的 D-Bus 实现 |
| `TrayIcon::Create`（linux） | [tray_icon_linux.cc:183](../../../electron/shell/browser/ui/tray_icon_linux.cc#L183) | Linux Tray 工厂 |
| `StatusIconGtk` | [status_icon_gtk.h:23](../../../electron/shell/browser/ui/status_icon_gtk.h#L23) | Linux Tray 的 GTK 回退（gtk/ 目录的真实用途） |
| `TrayIconCocoa` | [tray_icon_cocoa.h:19](../../../electron/shell/browser/ui/tray_icon_cocoa.h#L19) | macOS：`NSStatusItem` 实现 |
| `TrayIcon::Create`（cocoa） | [tray_icon_cocoa.mm:438](../../../electron/shell/browser/ui/tray_icon_cocoa.mm#L438) | macOS Tray 工厂 |
| `NotifyIcon` | [win/notify_icon.h:33](../../../electron/shell/browser/ui/win/notify_icon.h#L33) | Windows：`Shell_NotifyIcon` 实现 |
| `TrayIcon::Create`（win） | [tray_icon_win.cc:11](../../../electron/shell/browser/ui/tray_icon_win.cc#L11) | Windows Tray 工厂 |
| `TaskbarHost` | [win/taskbar_host.h:24](../../../electron/shell/browser/ui/win/taskbar_host.h#L24) | Windows 任务栏缩略图按钮（`setThumbnailToolTip` 等） |
| `Tray::Tray` | [electron_api_tray.cc:58](../../../electron/shell/browser/api/electron_api_tray.cc#L58) | JS `Tray` 的 C++ 宿主 |
| `AddObserver`（tray） | [electron_api_tray.cc:63](../../../electron/shell/browser/api/electron_api_tray.cc#L63) | `Tray` 作为 `TrayIconObserver` 注册 |
| `Tray::OnClicked` | [electron_api_tray.cc:102](../../../electron/shell/browser/api/electron_api_tray.cc#L102) | C++ → JS 的 `click` 事件（`EmitWithoutEvent`） |
| `NODE_LINKED_BINDING_CONTEXT_AWARE`（tray） | [electron_api_tray.cc:489](../../../electron/shell/browser/api/electron_api_tray.cc#L489) | 注册 `electron_browser_tray` |
| `Tray`（lib） | [tray.ts:1](../../../electron/lib/browser/api/tray.ts#L1) | 3 行文件（取 binding + `export default`），完全靠 C++ 绑定 |
| `WindowList` | [window_list.h:18](../../../electron/shell/browser/window_list.h#L18) | 全局窗口表（纯静态类） |
| `CloseAllWindows` | [window_list.cc:80](../../../electron/shell/browser/window_list.cc#L80) | 逐个 `Close()`；macOS 从后往前 |
| `RemoveWindow` | [window_list.cc:56](../../../electron/shell/browser/window_list.cc#L56) | 移出表并判空 |
| `OnWindowAllClosed`（notify） | [window_list.cc:61](../../../electron/shell/browser/window_list.cc#L61) | 「窗口全关」的唯一判定点 |
| `Browser::OnWindowAllClosed` | [browser.cc:330](../../../electron/shell/browser/browser.cc#L330) | 三分支：退出中 / 退出请求中 / 普通关窗 |
| `class Browser`（observer） | [browser.h:96](../../../electron/shell/browser/browser.h#L96) | `private WindowListObserver`：它就是窗口表的订阅者 |
| `AddObserver`（browser） | [browser.cc:68](../../../electron/shell/browser/browser.cc#L68) | `Browser` 构造时订阅 `WindowList` |
| `Browser::Quit` | [browser.cc:123](../../../electron/shell/browser/browser.cc#L123) | `app.quit()` 的落点 |
| `Browser::Shutdown` | [browser.cc:169](../../../electron/shell/browser/browser.cc#L169) | 发 `quit`、flush cookie/storage |
| `Browser::NotifyAndShutdown` | [browser.cc:303](../../../electron/shell/browser/browser.cc#L303) | 发 `will-quit`（可被 preventDefault） |
| `App::OnWindowAllClosed` | [electron_api_app.cc:606](../../../electron/shell/browser/api/electron_api_app.cc#L606) | C++ 侧唯一发 `window-all-closed` 的函数 |
| `Emit`（window-all-closed） | [electron_api_app.cc:607](../../../electron/shell/browser/api/electron_api_app.cc#L607) | JS 事件名，5 行的函数体 |
| `App::OnQuit` | [electron_api_app.cc:610](../../../electron/shell/browser/api/electron_api_app.cc#L610) | 发 `quit` + 清理 process singleton |
| `app.quit`（绑定） | [electron_api_app.cc:2089](../../../electron/shell/browser/api/electron_api_app.cc#L2089) | `.SetMethod("quit", ...Browser::Quit)` |
| `App`（类） | [electron_api_app.h:62](../../../electron/shell/browser/api/electron_api_app.h#L62) | 继承 BrowserObserver，作为窗口表的二级订阅者 |
| `app.on`（默认监听） | [init.ts:89](../../../electron/lib/browser/init.ts#L89) | 默认退出逻辑的注册点 |
| `listenerCount` | [init.ts:90](../../../electron/lib/browser/init.ts#L90) | 「没有别人监听才退出」的判据 |
| `app.quit()` | [init.ts:91](../../../electron/lib/browser/init.ts#L91) | 默认退出动作 |
| `OnWindowAllClosed`（updater） | [electron_api_auto_updater.cc:110](../../../electron/shell/browser/api/electron_api_auto_updater.cc#L110) | 旁证：该事件是多订阅者广播 |
| `ShowMessageBox` | [electron_api_dialog.cc:44](../../../electron/shell/browser/api/electron_api_dialog.cc#L44) | 对话框 async 包装（窗口模态的宿主） |
| `NODE_LINKED_BINDING_CONTEXT_AWARE`（dialog） | [electron_api_dialog.cc:110](../../../electron/shell/browser/api/electron_api_dialog.cc#L110) | 注册 `electron_browser_dialog` |
| `ShowMessageBoxSync` | [message_box.h:51](../../../electron/shell/browser/ui/message_box.h#L51) | 消息框平台实现入口 |
| `ShowOpenDialogSync` | [file_dialog.h:77](../../../electron/shell/browser/ui/file_dialog.h#L77) | 文件对话框平台实现入口 |
| `DraggableRegionDebugger` | [draggable_region_debugger.h:29](../../../electron/shell/browser/ui/draggable_region_debugger.h#L29) | 拖拽区域的调试可视化（`--debug` 类开关用） |
| `ElectronDesktopWindowTreeHostLinux` | [electron_desktop_window_tree_host_linux.h:26](../../../electron/shell/browser/ui/electron_desktop_window_tree_host_linux.h#L26) | Linux 的 `DesktopWindowTreeHost`，窗口壳在这里落地 |
| `WinFrameView` | [win_frame_view.h:22](../../../electron/shell/browser/ui/views/win_frame_view.h#L22) | Windows 自绘 frame（含 caption 按钮） |
| `FramelessView` | [frameless_view.h:21](../../../electron/shell/browser/ui/views/frameless_view.h#L21) | 无边框窗口的 hit test / resize 边缘 |
| `ElectronFrameViewLinux` | [electron_frame_view_linux.h:30](../../../electron/shell/browser/ui/views/electron_frame_view_linux.h#L30) | Linux 自绘 frame，会读 `primary_web_contents_view()` |
| `NativeFrameViewLinux` | [native_frame_view_linux.h:22](../../../electron/shell/browser/ui/views/native_frame_view_linux.h#L22) | Linux 原生 frame 的包装 |
| `ElectronFrameViewLayoutLinux` | [electron_frame_view_layout_linux.h:22](../../../electron/shell/browser/ui/views/electron_frame_view_layout_linux.h#L22) | Linux frame 的布局算法（按钮位置） |
| `WinCaptionButtonContainer` | [win_caption_button_container.h:27](../../../electron/shell/browser/ui/views/win_caption_button_container.h#L27) | Windows caption 按钮容器（WCO 相关） |
| `SetWindowType` | [x_window_utils.h:15](../../../electron/shell/browser/ui/x/x_window_utils.h#L15) | 设 `_NET_WM_WINDOW_TYPE`（dialog/normal…） |
| `ShouldUseGlobalMenuBar` | [x_window_utils.h:18](../../../electron/shell/browser/ui/x/x_window_utils.h#L18) | 探测 `com.canonical.AppMenu.Registrar` |
| `ElectronAccessibilityUI` | [webui/accessibility_ui.h:12](../../../electron/shell/browser/ui/webui/accessibility_ui.h#L12) | `chrome://accessibility` 的 Electron 版（`ui/webui` 的全部内容） |
| `windowId`（DevTools target） | [devtools_manager_delegate.cc:194](../../../electron/shell/browser/ui/devtools_manager_delegate.cc#L194) | 用的是 `base_window_id()`，与 `win.id` 同源 |
| `WindowList::AddObserver` | [electron_api_app.cc:577](../../../electron/shell/browser/api/electron_api_app.cc#L577) | `App` 注册为 `BrowserObserver` |
| `electron_browser_base_window` | [node_bindings.cc:92](../../../electron/shell/common/node_bindings.cc#L92) | 主进程绑定表里的窗口基类条目 |
| `electron_browser_window` | [node_bindings.cc:102](../../../electron/shell/common/node_bindings.cc#L102) | 主进程绑定表里的窗口条目 |
| `lib_sources_views` | [BUILD.gn:809](../../../electron/BUILD.gn#L809) | `!is_mac` 时才加 views 源（决定哪份 `Create` 参与编译） |
| `lib_sources_linux_x11` | [BUILD.gn:930](../../../electron/BUILD.gn#L930) | X11 专有源，Wayland 下不编译 |
| `lib_sources_views`（gni） | [filenames.gni:238](../../../electron/filenames.gni#L238) | `native_window_views.cc` 所在变量 |
| `lib_sources_linux`（gni） | [filenames.gni:22](../../../electron/filenames.gni#L22) | `ui/gtk/` 与 `ui/views/*_linux.cc` 所在变量 |
| `lib_sources_linux_x11`（gni） | [filenames.gni:61](../../../electron/filenames.gni#L61) | `ui/x/` 与 `global_menu_bar_*` 所在变量 |
| `lib_sources_mac`（gni） | [filenames.gni:123](../../../electron/filenames.gni#L123) | `native_window_mac.mm` 与 `ui/cocoa/` 所在变量 |
