---
doc_id: FLOW-10
title: Web 引擎：同一份 Dart 代码如何在浏览器里运行
owner: flow-web
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "engine/src/flutter/lib/web_ui/lib/src/engine/ 的全景分层（59 个顶层条目）"
  - "启动引导：bootstrapEngine → AppBootstrap → initializeEngineServices → initializeEngineUi"
  - "渲染后端选择与实现：Renderer / CanvasKitRenderer / SkwasmRenderer / 光栅化器"
  - "帧循环：FrameService.scheduleFrame / scheduleWarmUpFrame / _renderFrame"
  - "dart:ui 的 web 替身：web_ui/lib/ui.dart 及其 part 文件、sdk_rewriter 改写"
  - "事件与输入：PointerBinding / _PointerAdapter / KeyboardBinding / platform_views"
  - "文本与字体：FontManifest / EngineFontCollection / FallbackFontService"
  - "构建：web_sdk/BUILD.gn 的 sdk_rewriter 目标、skwasm/BUILD.gn、flutter_js、flutter_web_plugins"
scope_out:
  - "native 引擎（FLOW-04/05/06/09/11）"
  - "Skia 内部实现（本树 skia 仅有 BUILD.gn 与 modules/）"
  - "Web 编译产物的实际生成与部署（本树无 bin/cache、无 out/）"
entry_anchor: "FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21"
exit_anchor: "EnginePlatformDispatcher @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:30"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-FRAME-TO-WEB"
    from: "SchedulerBinding.handleDrawFrame @ packages/flutter/lib/src/scheduler/binding.dart:1341"
    to:   "FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21"
unverifiable:
  - "web 编译产物的实际内容与体积（本树无 bin/cache、无 out/、无 flutter_web_sdk 产物）"
  - "CanvasKit 与 skwasm wasm 二进制的具体生成结果（skia 源码与 emscripten 工具链均不在本树）"
  - "浏览器 rAF 的实际刷新率与帧间隔（运行时行为，非源码可证）"
  - "skwasm 多线程模式下 web worker 的调度细节（依赖浏览器与 wasm 运行时）"
  - "字体回退的实际匹配效果（依赖 fonts.gstatic.com 的网络响应）"
open_questions:
  - "configuration.dart 中没有 Renderer 枚举，只有 flutterWebUseSkwasm/useSkia 两个 const bool；契约表述与代码不一致，已按代码改写，待总控确认"
  - "requestedRendererType 在本树只被 legacy 告警与 assert 读取，未参与后端选择；运行时切换后端是否已被完全移除，未找到显式提交说明"
  - "lib/web_ui 下不存在 bin/ 目录，打包与测试脚本位于 lib/web_ui/dev/（felt）；契约中的 bin/ 打包脚本应指向何处待确认"
  - "FrameTimingRecorder.recordCurrentFrameVsync 在 web 上记录的是 rAF 时间戳还是帧目标时间，未逐行追证其对 FrameTiming 的影响"
  - "WebParagraph（浏览器排版）默认关闭，仅在 preferWebParagraph 且非 skwasm 时启用；其与 CanvasKit 排版的一致性未验证"
  - "多视图（multiViewEnabled）下 BrowserHistory 与 flutter/navigation 通道的单视图假设（源码 TODO 已标注）是否会阻塞多视图，未验证"
---

## 1. 一句话总览

Flutter Web 不是「把 native 引擎编译到浏览器」，而是**在 `engine/src/flutter/lib/web_ui/` 里用纯 Dart 重写的第二套引擎**：它在编译期把自己伪装成 `dart:ui`（`library ui` 被改写成 `library dart.ui`），于是同一份 `packages/flutter` 框架代码一行不改地跑在浏览器里；帧由 `FrameService` 用 `requestAnimationFrame` 驱动，场景由 `Renderer`（CanvasKit 或 skwasm，两块由同一份 Skia 编译出的 wasm）光栅化后画进 `<canvas>`。

---

## 2. 时序图（从 bootstrap 到首帧）

```mermaid
sequenceDiagram
    autonumber
    participant Tool as flutter_tools 生成的 main.dart
    participant Loader as flutter.js loader
    participant BS as AppBootstrap
    participant Init as initializeEngineServices
    participant InitUi as initializeEngineUi
    participant VM as FlutterViewManager
    participant App as 用户 main / runApp
    participant SB as SchedulerBinding
    participant FS as FrameService
    participant PD as EnginePlatformDispatcher
    participant RB as RendererBinding
    participant R as Renderer
    participant Rast as ViewRasterizer
    participant DOM as 浏览器 canvas

    Tool->>Loader: 调用 ui_web.bootstrapEngine(runApp, registerPlugins)
    Loader->>BS: bootstrapEngine 构造 AppBootstrap(initializeEngine, runApp)
    alt _flutter.loader 不存在或 isAutoStart
        BS->>BS: autoStart()
        BS->>Init: initializeEngine()
        Init->>Init: configuration.setUserConfiguration(jsConfiguration)
        Init->>Init: renderer.initialize() + _downloadAssetFonts() + 资产清单
        BS->>InitUi: runApp 回调
        InitUi->>InitUi: RawKeyboard.initialize + KeyboardBinding.initInstance
        InitUi->>VM: ensureImplicitViewInitialized(hostElement)
        InitUi->>App: runApp()
    else 用户接管
        BS->>Loader: prepareEngineInitializer() → didCreateEngineInitializer
        Loader->>BS: engineInitializer.initializeEngine(config)
        Loader->>BS: appRunner.runApp()
    end

    App->>SB: runApp → scheduleAttachRootWidget + scheduleWarmUpFrame
    SB->>PD: PlatformDispatcher.instance.scheduleWarmUpFrame(beginFrame, drawFrame)
    PD->>FS: FrameService.scheduleWarmUpFrame
    Note over FS: 用两个 Timer.run 而非 rAF<br/>首个 Timer 里 beginFrame，第二个里 drawFrame
    FS->>SB: handleBeginFrame(null)
    FS->>SB: handleDrawFrame()
    SB->>RB: 持久帧回调 → RendererBinding.drawFrame
    RB->>RB: flushLayout / flushCompositingBits / flushPaint
    RB->>R: RenderView.compositeFrame → view.render(scene)
    R->>PD: EnginePlatformDispatcher.render(scene, view, size)
    PD->>R: renderer.renderScene(scene, view, size)
    R->>Rast: ViewRasterizer.draw(layerTree, frameSize)
    Rast->>DOM: 绘制到 canvas / OffscreenCanvas
    PD->>DOM: dispatchEvent('flutter-first-frame')

    Note over FS,PD: 之后每帧走稳态路径
    SB->>PD: scheduleFrame()
    PD->>FS: FrameService.scheduleFrame()
    FS->>DOM: domWindow.requestAnimationFrame
    DOM->>FS: 高精度时间戳
    FS->>PD: invokeOnBeginFrame(Duration)
    FS->>PD: invokeOnFrameDataChanged()
    FS->>PD: invokeOnDrawFrame()
    PD->>R: render → renderScene
```

---

## 3. 分阶段正文

### 阶段 -1：目录分层地图（`engine/src/flutter/lib/web_ui/lib/src/engine/`）

实测：该目录下 **18 个子目录 + 41 个顶层 `.dart` 文件 = 59 个顶层条目**，递归共 **222 个 Dart 文件**。按「谁依赖谁」分成四层（数字为该目录下的 `.dart` 文件数）：

| 层 | 入口 / 目录 | 文件数 | 职责 |
| --- | --- | --- | --- |
| **L0 引导层** | 顶层 `app_bootstrap.dart`、`initialization.dart`、`configuration.dart`、`js_interop/`（4） | — | 从 JS 拿到配置与回调，按状态机把引擎拉起来；`js_interop/` 只做 `FlutterLoader`/`FlutterEngineInitializer`/`FlutterApp` 的 `@JS()` 绑定 |
| **L1 平台抽象层** | 顶层 `platform_dispatcher.dart`、`window.dart`、`display.dart`、`frame_service.dart`、`renderer.dart`，`view_embedder/`（13）、`platform_dispatcher/`（4）、`navigation/`（1） | — | 实现 web 版 `dart:ui` 的平台侧契约：视图/窗口/显示器/帧调度/后端选择；`view_embedder/` 管 DOM 树与尺寸、`navigation/` 管浏览器历史 |
| **L2 渲染层** | `backend/`（11）、`primitives/`（15）、`compositing/`（8）、`layer/`（6）、`canvaskit/`（21）、`skwasm/`（41）、`web_paragraph/`（9） | 111 | `backend/` 是纯接口，`primitives/` 是后端无关实现，`canvaskit/`+`skwasm/` 是两个后端，`compositing/`+`layer/` 是场景与光栅化，`web_paragraph/` 是浏览器排版的可选路径 |
| **L3 交互与服务层** | `pointer_binding/`（1）、`platform_views/`（4）、`text/`（2）、`text_editing/`（6）、`semantics/`（28）、`services/`（4）、`mouse/`（3） | 48 | 指针/键盘/文本输入/平台视图/语义 DOM/消息编解码/光标菜单 |

读代码的顺序建议：`app_bootstrap.dart` → `initialization.dart` → `platform_dispatcher.dart` 的帧回调段 → `frame_service.dart` → `renderer.dart` → 具体后端。**不要从 `skwasm/` 开始**：它有 41 个文件且大半是 `raw/` 下的 wasm 符号绑定，属于叶子实现。

---

### 阶段 0：工具栏先改写入口（`main.dart` 生成器）

**做什么**：`flutter_tools` 在编译 web 应用时生成一个合成入口 `main.dart`，它的 `main()` 只做两件事：`import 'dart:ui_web'` 后调用 `ui_web.bootstrapEngine(runApp:..., registerPlugins:...)`，把用户的 `entrypoint.main` 用一个 `_UnaryFunction`/`_NullaryFunction` 的 typedef 判断包起来。

**关键锚点**：[`generateMainDartFile @ packages/flutter_tools/lib/src/web/file_generators/main_dart.dart:8`](../../../flutter/packages/flutter_tools/lib/src/web/file_generators/main_dart.dart#L8)、[`ui_web.bootstrapEngine @ packages/flutter_tools/lib/src/web/file_generators/main_dart.dart:32`](../../../flutter/packages/flutter_tools/lib/src/web/file_generators/main_dart.dart#L32)。

**为什么这么设计**：用户代码里没有 `bootstrapEngine` 调用，也不该有——引擎初始化必须先于 `runApp`（要先下载 wasm、字体、资产清单），但又不能写进框架 `runApp` 里，否则 native 也得跟着改。放在生成入口里，等价于「给 web 平台单独换了一个 `main()`」。

**常见误解**：以为 `runApp` 里会初始化引擎。不是：`runApp` 只做 `scheduleAttachRootWidget` + `scheduleWarmUpFrame`（[`packages/flutter/lib/src/widgets/binding.dart:2014`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2014)、`:2015`），此时 CanvasKit 早已下载完毕。

---

### 阶段 1：`bootstrapEngine` 与 `AppBootstrap` 的两段式启动

**做什么**：`bootstrapEngine` 构造一个 `AppBootstrap`，`AppBootstrap` 持有两个回调 `_initializeEngine` 与 `_runApp`；`flutter.js` 存在且允许接管的场景下，它把 `prepareEngineInitializer()` 产出的 `FlutterEngineInitializer`（含 `autoStart`、`initializeEngine`）交给 JS，由网页分两步调用；否则直接 `autoStart()` 一次跑完。

**关键锚点**：[`bootstrapEngine @ engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/initialization.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/initialization.dart#L28)、[`AppBootstrap @ engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L19)、[`autoStart @ engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:34`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L34)、[`prepareEngineInitializer @ engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:40`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L40)、[`FlutterLoader.isAutoStart @ engine/src/flutter/lib/web_ui/lib/src/engine/js_interop/js_loader.dart:31`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/js_interop/js_loader.dart#L31)。

**为什么这么设计**：把「引擎初始化」与「跑 app」拆成两个 JS Promise，是为了让宿主页面能在两者之间插入自己的逻辑（隐藏 loading、加自定义配置）——这是 add-to-app 与自定义 splash 的唯一干净切入点。判据是 `didCreateEngineInitializer` 这个方法在 loader 上是否存在（`isAutoStart` 即「loader 没提供接管方法」）。

**常见误解**：以为 `initializeEngine` 之后页面就有东西了。`initializeEngineServices` 明确「不往页面放任何 UI」（[`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:123`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L123) 处的文档说明），DOM 结构要等 `initializeEngineUi`（`:181`）才开始改。

---

### 阶段 2：`initializeEngineServices` —— 只初始化服务

**做什么**：按状态机 `uninitialized → initializingServices → initializedServices → initializingUi → initialized` 推进；期间：保存 JS 配置、注册热重启扩展 `ext.flutter.disassemble`、建立 `AssetManager`、并行地做 `renderer.initialize()`、`_downloadAssetFonts()`、加载内容哈希资产清单。

**关键锚点**：[`DebugEngineInitializationState @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:76`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L76)、[`initializeEngineServices @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:123`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L123)、[`setUserConfiguration @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:140`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L140)、[`initializeRendererCallback @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L165)、[`Future.wait @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:166`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L166)、[`_downloadAssetFonts @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:364`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L364)。

**为什么这么设计**：三项 I/O（wasm、字体、资产清单）互不依赖，用 `Future.wait` 并行把首帧前的串行等待压到最长那一项。字体放在这里而不是首帧时下载，是因为「没有系统字体可用」——字体全部来自网络，必须提前拉。

**常见误解**：以为状态机只是断言。它同时是「重复调用保护」：状态不是 `uninitialized` 时直接 return（release 模式）或抛 `StateError`（debug 模式），避免二次初始化把已注册的 DOM 监听器叠加。

---

### 阶段 3：`initializeEngineUi` —— 把 UI 挂上去

**做什么**：初始化键盘（`RawKeyboard.initialize` 带 `onMacOs` 判据、`KeyboardBinding.initInstance()`）、插入 `generator` meta 标签、单视图模式下 `ensureImplicitViewInitialized(hostElement:)` 创建隐式视图与它的 DOM 树、指针绑定、语义宿主。

**关键锚点**：[`initializeEngineUi @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:181`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L181)、[`RawKeyboard.initialize @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:196`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L196)、[`KeyboardBinding.initInstance @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:197`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L197)、[`ensureImplicitViewInitialized @ engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:203`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L203)、[`ensureImplicitViewInitialized @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:773`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L773)、[`FlutterViewManager @ engine/src/flutter/lib/web_ui/lib/src/engine/view_embedder/flutter_view_manager.dart:9`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/view_embedder/flutter_view_manager.dart#L9)、[`EngineFlutterView @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:47`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L47)、[`EngineFlutterWindow @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:438`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L438)。

**为什么这么设计**：这一步是唯一允许改宿主页面 DOM 的地方（add-to-app 场景下宿主需要自己准备好容器）。把键盘、视图、语义分开，是因为它们各自要往 `document` 上挂全局监听器，必须能被热重启统一清理。

**常见误解**：以为 `hostElement` 只是个挂载点。它决定了 `DomManager` 的 root、`GlobalHtmlAttributes` 的作用域、平台视图 slot 的插入位置；不传时引擎自己 `document.body` 上建容器。

---

### 阶段 4：`runApp` 之后第一帧是谁驱动的

**做什么**：`runApp` 末尾 `scheduleWarmUpFrame()`；框架的 `SchedulerBinding.scheduleWarmUpFrame` 调 `PlatformDispatcher.instance.scheduleWarmUpFrame(beginFrame:, drawFrame:)`；web 的 `EnginePlatformDispatcher` 转给 `FrameService.scheduleWarmUpFrame`，后者用**两个 `Timer.run`** 分别执行 `beginFrame` 与 `drawFrame`，而不是 `requestAnimationFrame`。

**关键锚点**：[`void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)、[`scheduleAttachRootWidget @ packages/flutter/lib/src/widgets/binding.dart:2014`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2014)、[`scheduleWarmUpFrame @ packages/flutter/lib/src/widgets/binding.dart:2015`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2015)、[`SchedulerBinding.scheduleWarmUpFrame @ packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040)、[`PlatformDispatcher.instance.scheduleWarmUpFrame @ packages/flutter/lib/src/scheduler/binding.dart:1051`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1051)、[`EnginePlatformDispatcher.scheduleWarmUpFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:738`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L738)、[`FrameService.scheduleWarmUpFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:136`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L136)、[`Timer.run @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:150`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L150)、[`Timer.run @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:166`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L166)。

**为什么这么设计**：warm-up 帧的目的就是「不等 vsync，尽快出图，别让用户看白屏」。浏览器没有可编程 vsync，唯一的「立刻」手段是宏任务（`Timer.run`）；用两个 Timer 是为了在 `beginFrame` 与 `drawFrame` 之间把微任务队列冲干净（源码注释明确写了这条，以及它与常规路径不一致的 TODO）。**与 native 的本质差异**：native 的首帧也是走 `Animator::RequestFrame → VsyncWaiter::AsyncWaitForVsync`，即等一个真实 vsync；web 的首帧完全绕开 rAF，靠 Dart 定时器。

**常见误解**：
1. 以为 web 首帧由 `requestAnimationFrame` 驱动——不是，首帧是 Timer；rAF 从第二帧（`scheduleFrame`）才介入。
2. 以为 web 帧率与显示器刷新率严格对齐——`EngineFlutterDisplay` 把 `refreshRate` 硬编码成 60（[`engine/src/flutter/lib/web_ui/lib/src/engine/display.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/display.dart#L19)），并带 TODO 承认它不跟随浏览器；框架拿到的刷新率就是 60。

---

### 阶段 5：稳态帧循环 `FrameService`

**做什么**：`scheduleFrame()` 先看 `_isFrameScheduled`，未调度则置位并 `domWindow.requestAnimationFrame(...)`；回调进来**立刻**把 `_isFrameScheduled` 复位（避免连续动画期间锁死），再在 try/finally 里把 `_isRenderingFrame = true`、`frameData.frameNumber++`、调用 `_renderFrame(highResTime)`；`_renderFrame` 依次 `invokeOnBeginFrame(Duration(microseconds: 1000*highResTime))` → `invokeOnFrameDataChanged()` → `invokeOnDrawFrame()`。

**关键锚点**：[`FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21)、[`isFrameScheduled @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:61`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L61)、[`isRenderingFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:77`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L77)、[`scheduleFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:89`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L89)、[`requestAnimationFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:97`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L97)、[`_renderFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:177`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L177)、[`invokeOnBeginFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:196`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L196)、[`invokeOnDrawFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:215`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L215)、[`requestAnimationFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/dom.dart:165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/dom.dart#L165)、[`EnginePlatformDispatcher.scheduleFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:733`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L733)。

**为什么这么设计**：
- `_isFrameScheduled` 复位点放在回调**最前面**：注释解释了双重理由——绘制中框架可能再次 `scheduleFrame`（连续动画），而这个值若卡在 true，整个 app 会永久冻住；同时复位要早于任何可能抛异常/触发 wasm trap 的代码。
- `_isRenderingFrame` 暴露出来给 DOM 事件处理器：某些 DOM 事件（如 `focus`）会在 DOM 变更时**同步**触发，此时若向框架发通知并改状态，就违反了「一帧之内不改状态」的框架契约，处理器应改用 timer 延后。
- `onFinishedRenderingFrame` 在 finally 里调用，保证异常路径也能收尾。

**与 native 对照**：native 的等价物是 `Animator::RequestFrame`（[`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265)）→ `Animator::AwaitVSync`（`:293`）→ `Animator::BeginFrame`（`:81`）→ `delegate_.OnAnimatorBeginFrame`（`:138`）→ `Shell::OnAnimatorBeginFrame`（[`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480)）。native 在 `BeginFrame` 里做的是 **layer tree pipeline 的 continuation 申请**（流水线满时 `RequestFrame()` 重试，`:126`）；web 完全没有 layer tree pipeline 与 raster 线程，`_renderFrame` 直接把两个回调同步调完。

**常见误解**：
1. 以为 web 也分 UI 线程与 raster 线程。web 默认单线程（CanvasKit），光栅化是**异步但同线程**的 `Future`（见阶段 6），只有 skwasm 能用 web worker。
2. 以为微任务会在 beginFrame 与 drawFrame 之间 flush。web 明确**不 flush**（[`frame_service.dart:206`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L206) 起的注释），因为浏览器事件循环不可插入钩子；这与 native 行为不同，是已知差异。

---

### 阶段 6：`Scene` → `LayerScene` → `ViewRasterizer`

**做什么**：框架在 `RenderView.compositeFrame` 里用 `SceneBuilder` 建场景并调 `view.render(scene, size)`；web 的 `EngineFlutterView.render` 转给 `EnginePlatformDispatcher.render`，它用 `_viewsRenderedInCurrentFrame` 做「一帧内每个视图只渲染一次」的门禁，然后 `renderer.renderScene`；`renderScene` 把场景 `_pinScene` 住、进 `RenderQueue`（若已有帧在光栅化，**丢弃队列里的旧帧**只保留最新一帧），再 `_kickRenderLoop` 串行消费。

**关键锚点**：[`compositeFrame @ packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352)、[`_view.render @ packages/flutter/lib/src/rendering/view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366)、[`EngineFlutterView.render @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:143`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L143)、[`EnginePlatformDispatcher.render @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:778`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L778)、[`_viewsRenderedInCurrentFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:789`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L789)、[`renderer.renderScene @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:383`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L383)、[`LayerScene @ engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:13`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L13)、[`LayerSceneBuilder @ engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:48`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L48)、[`LayerScene build @ engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:115`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L115)、[`Rasterizer @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:12`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L12)、[`ViewRasterizer @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:100`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L100)、[`ViewRasterizer.draw @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:140`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L140)、[`OffscreenCanvasRasterizer @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/offscreen_canvas_rasterizer.dart:12`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/offscreen_canvas_rasterizer.dart#L12)、[`MultiSurfaceRasterizer @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/multi_surface_rasterizer.dart:16`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/multi_surface_rasterizer.dart#L16)、[`Surface @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/surface.dart:70`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/surface.dart#L70)、[`CkSurface @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/surface.dart:20`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/surface.dart#L20)。

**为什么这么设计**：web 的 `scene.dispose()` 在框架 `compositeFrame` 里紧接着 `render` 就调用了（[`rendering/view.dart:367`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L367)），而光栅化是异步的。所以 `renderScene` 必须先 `pinForRender` 把 layer 树的资源钉住，光栅化结束后再 `unpinForRender`——这是 native 没有的问题，native 用 `std::shared_ptr` 的引用计数天然解决。队列「丢弃旧、保留新」则对应 native 的 `SurfaceFrame`/pipeline 的背压语义：宁可丢帧也不排队积压（避免延迟无限增长）。

**常见误解**：
1. 以为 web 有 `Rasterizer::Draw`/`SurfaceFrame::Submit`。没有——那是 native 的 [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) 与 [`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)；web 对应的是 `ViewRasterizer.draw` + `Surface.setSize/rasterizeImage`。
2. 以为 `MultiSurfaceRasterizer` 是优化默认项。默认是 `OffscreenCanvasRasterizer`，只有配置强制、或 Safari/Firefox 时才走 MultiSurface（[`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:44`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L44)）。

---

### 阶段 7：渲染后端选择 —— 两份 Skia，两种绑定

**做什么**：后端在**编译期**决定：`FlutterConfiguration.flutterWebUseSkwasm` / `useSkia` 两个 `const bool.fromEnvironment` 决定 `Renderer._internal()` 返回 `SkwasmRenderer` 还是 `CanvasKitRenderer`，两者都不满足则抛 `StateError`。CanvasKit 走 **JS interop**：从 `canvaskit/` 拉 `canvaskit.js`，`CanvasKitInit` 再拉 `.wasm`，Dart 侧是一整套 `@JS()` 的 `extension type CanvasKit`。skwasm 走 **dart:ffi**：`skwasm.js/wasm` 由 `flutter.js` 预加载，实例挂到 `window._flutter_skwasmInstance`，Dart 侧用 `@Native(symbol: 'skwasm_...')` 直接调 wasm 导出。

**关键锚点**：[`flutterWebUseSkwasm @ engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:194`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L194)、[`useSkia @ engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:201`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L201)、[`Renderer @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:24`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L24)、[`Renderer._internal @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L28)、[`StateError @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:34`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L34)、[`CanvasKitRenderer @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L18)、[`CanvasKitRenderer.rendererTag @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:25`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L25)、[`CanvasKitRenderer.initialize @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:65`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L65)、[`downloadCanvasKit @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart:2434`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart#L2434)、[`extension type CanvasKit @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart:45`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart#L45)、[`SkwasmRenderer @ engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart:15`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart#L15)、[`SkwasmRenderer.isMultiThreaded @ engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart:17`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart#L17)、[`skwasm_isMultiThreaded @ engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart#L26)、[`_flutter_skwasmInstance @ engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart:20`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart#L20)、[`skwasm_stub @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L11)。

**CanvasKit 与 skwasm 的本质区别（代码依据）**：

| 维度 | CanvasKit | skwasm |
| --- | --- | --- |
| 底层 Skia | 编译 Skia 的 `modules/canvaskit`，产物由 [`copy("canvaskit_group") @ engine/src/flutter/third_party/canvaskit/BUILD.gn:24`](../../../flutter/engine/src/flutter/third_party/canvaskit/BUILD.gn#L24) 拷出 `canvaskit.js` 与 `canvaskit.wasm` | 自研 C++ 包装层 `engine/src/flutter/skwasm/*.cc`，链接 `//flutter/skia`（[`engine/src/flutter/skwasm/BUILD.gn:117`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L117)） |
| Dart 绑定方式 | JS interop，`@JS()` extension type（[`canvaskit_api.dart:45`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart#L45)） | `dart:ffi`、`@Native(symbol: ...)`（[`skwasm_module.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart#L26)） |
| 编译目标 | dart2js 与 dart2wasm 都可用 | **必须 dart2wasm**（[`engine/src/flutter/lib/web_ui/flutter_js/src/loader.js:117`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/src/loader.js#L117) 明确列出 WasmGC/SIMD/js-string/try_table 依赖） |
| 线程 | 单线程，跑在 JS 堆上 | 可多线程（web worker），需 cross-origin isolated（[`engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js:40`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js#L40)） |
| 变体 | `full` / `chromium` 两套（[`CanvasKitVariant @ engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:53`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L53)） | 四套：[`skwasm_variant("skwasm") @ engine/src/flutter/skwasm/BUILD.gn:122`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L122)、[`skwasm_variant("wimp") @ engine/src/flutter/skwasm/BUILD.gn:132`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L132)，另有 `skwasm_heavy` / `wimp_heavy` |

所以答案是：**同一份 Skia，不同的编译目标与不同的绑定层**。CanvasKit 是「Skia 官方给 Web 的 JS 门面」，skwasm 是「Flutter 为 dart:ffi 定制的 ABI 门面」，后者才能多线程、才能接 Impeller（[`skwasm/BUILD.gn:114`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L114) 起在 `use_impeller` 时依赖 `//flutter/impeller`）。

**默认值（以本树代码为准）**：引擎侧没有默认值，只有「必须二选一，否则 `StateError`」；默认值在工具侧——`WebRendererMode.defaultForJs = canvaskit`、`defaultForWasm = skwasm`（[`packages/flutter_tools/lib/src/web/compile.dart:248`](../../../flutter/packages/flutter_tools/lib/src/web/compile.dart#L248)、`:249`），并通过 `--dart-define=FLUTTER_WEB_USE_SKIA/FLUTTER_WEB_USE_SKWASM` 注入（[`packages/flutter_tools/lib/src/web/compile.dart:258`](../../../flutter/packages/flutter_tools/lib/src/web/compile.dart#L258)）。

**常见误解**：
1. **本树没有 HTML renderer**。`configuration.dart` 里没有 `Renderer` 枚举（契约表述有误），`html` 分支已被删除——`enum Renderer` 只剩 `canvaskit / skwasm` 两值，且只在测试工具 [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11) 里。历史提交 `6b5b468a601 [web] Actual removal of HTML code (#164003)`。
2. 以为 `window.flutterWebRenderer` 还能切后端。本树的 `requestedRendererType`（[`engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:359`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L359)）只被 legacy 告警与 assert 读取，**没有参与后端选择**——因为两个开关都是 `const bool.fromEnvironment`，为了 tree shaking 必须是编译期常量。
3. 以为 skwasm 只需要浏览器支持 WebAssembly。它还要求 WebGL 与一整套 wasm 新特性，`loader.js` 的 `rendererIncompatibilityReason` 会给出人可读的不兼容原因。

---

### 阶段 8：`dart:ui` 的 web 替身 —— 框架为什么不用改

**做什么**：`engine/src/flutter/lib/web_ui/lib/ui.dart` 是一个 `library ui;` 加一堆 `part`（canvas/compositing/geometry/painting/path/platform_dispatcher/semantics/text/window…），每个公开类都以 `factory` 转发到 `src/engine/` 里的实现（例如 `Canvas` 转发到 `engine.EngineCanvas`、`PictureRecorder` 转发到 `engine.EnginePictureRecorder`）。构建时 `sdk_rewriter` 把 `library ui;` 改写成 `library dart.ui;`、`part of ui;` 改写成 `part of dart.ui;`、`import 'src/engine.dart' as engine` 改写成 `import 'dart:_engine'`，并把 web_sdk 目录写进 `libraries.json` 的 `ui` / `_engine` 条目。

**关键锚点**：[`library ui @ engine/src/flutter/lib/web_ui/lib/ui.dart:8`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui.dart#L8)、[`Canvas @ engine/src/flutter/lib/web_ui/lib/canvas.dart:56`](../../../flutter/engine/src/flutter/lib/web_ui/lib/canvas.dart#L56)、[`PictureRecorder @ engine/src/flutter/lib/web_ui/lib/canvas.dart:50`](../../../flutter/engine/src/flutter/lib/web_ui/lib/canvas.dart#L50)、[`PlatformDispatcher @ engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart:30`](../../../flutter/engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart#L30)、[`Display @ engine/src/flutter/lib/web_ui/lib/window.dart:7`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L7)、[`FlutterView @ engine/src/flutter/lib/web_ui/lib/window.dart:14`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L14)、[`FlutterView.render @ engine/src/flutter/lib/web_ui/lib/window.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L28)、[`library engine @ engine/src/flutter/lib/web_ui/lib/src/engine.dart:16`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine.dart#L16)、[`EngineCanvas @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/canvas.dart:25`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/canvas.dart#L25)、[`library dart.ui @ engine/src/flutter/web_sdk/sdk_rewriter.dart:24`](../../../flutter/engine/src/flutter/web_sdk/sdk_rewriter.dart#L24)、[`_engine @ engine/src/flutter/web_sdk/libraries.json:18`](../../../flutter/engine/src/flutter/web_sdk/libraries.json#L18)。

**为什么这么设计**：框架层的 `import 'dart:ui'` 是一个**魔改过的 SDK 库**，不是真实 native 库。只要 web 版把 `dart:ui` 的公开 API 全部实现（类型名、构造、方法签名一致），框架代码就完全不知道自己跑在浏览器上。这是「同一份 Dart 代码」的全部秘密——**替换点在 SDK 库解析层，不在框架层**。

**常见误解**：
1. 以为有运行时分支 `if (kIsWeb)`。框架里没有；分支只在局部 API 上（例如 web 版某个方法直接抛 `UnsupportedError`），不是整体分流。
2. 以为 `dart:ui` 的 web 实现是 native 的 Dart 绑定。完全相反：web 版是**纯 Dart 重写**，一行 C++ 都不经过（除了 skwasm 的 wasm 导出）。

---

### 阶段 9：事件与输入

**做什么**：`PointerBinding` 在构造时按 `PointerSupportDetector.hasPointerEvents` 选适配器，支持则用 `_PointerAdapter`（监听 `pointerdown/move/up/cancel`，带按钮状态净化 `_ButtonSanitizer`、触摸中止修复、点击去抖 `ClickDebouncer`），否则抛 `UnsupportedError`。事件经 `PointerDataConverter` 转成 `ui.PointerData`，`_sendToFramework` 打包成 `PointerDataPacket` 后 `invokeOnPointerDataPacket`，进入框架 `GestureBinding.handlePointerEvent`。键盘由 `KeyboardBinding` 在 `document` 上监听 `keydown/keyup`，转成 `ui.KeyData`；鼠标光标与右键菜单在 `mouse/`；HTML 元素嵌入在 `platform_views/`。

**关键锚点**：[`PointerBinding @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:119`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L119)、[`_createAdapter @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:171`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L171)、[`_PointerAdapter @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:173`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L173)、[`UnsupportedError @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:175`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L175)、[`_PointerAdapter @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:1119`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L1119)、[`onPointerData @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:284`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L284)、[`_sendToFramework @ engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:516`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L516)、[`invokeOnPointerDataPacket @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:328`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L328)、[`KeyboardBinding @ engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart:106`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart#L106)、[`keydown @ engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart:108`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart#L108)、[`KeyboardBinding.initInstance @ engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart:124`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart#L124)、[`RawKeyboard.initialize @ engine/src/flutter/lib/web_ui/lib/src/engine/raw_keyboard.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/raw_keyboard.dart#L28)、[`MouseCursor @ engine/src/flutter/lib/web_ui/lib/src/engine/mouse/cursor.dart:10`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/mouse/cursor.dart#L10)、[`ContextMenu @ engine/src/flutter/lib/web_ui/lib/src/engine/mouse/context_menu.dart:9`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/mouse/context_menu.dart#L9)、[`PlatformViewManager @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/content_manager.dart:25`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/content_manager.dart#L25)、[`PlatformViewEmbedder @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/embedder.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/embedder.dart#L11)、[`PlatformViewMessageHandler @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/message_handler.dart:42`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/message_handler.dart#L42)、[`BrowserHistory @ engine/src/flutter/lib/web_ui/lib/src/engine/navigation/history.dart:44`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/navigation/history.dart#L44)、[`handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392)。

**为什么这么设计**：浏览器归一化程度太低——同一个点击在触屏/鼠标/笔下会产生不同的事件序列，还会额外冒出一个 DOM `click`。去抖与按钮净化必须在进框架前做，否则框架的手势竞技场会收到自相矛盾的序列。`_PointerAdapter` 只处理标准 PointerEvent，是「现代浏览器唯一需要的那条路径」。

**常见误解**：以为 `_MouseAdapter` 还在用。本树 `_createAdapter` 只有两条路：`_PointerAdapter` 或抛异常；不支持 PointerEvent 的浏览器**直接不支持**。

---

### 阶段 10：文本与字体 —— 没有系统字体怎么办

**做什么**：引擎启动时并行 `_downloadAssetFonts()`：`renderer.fontCollection.clear()` → 读 `FontManifest.json`（`fetchFontManifest`）→ `loadAssetFonts` 逐个下载并注册；若清单里没有 `Roboto`，额外从 Google Fonts 拉一个可变字重的 Roboto 当默认字体。渲染时若遇到当前字体都不含的字形，`FallbackFontService` 收集缺失码点，按 `FontFallbackManager` 的覆盖表贪心挑最少的一组 Noto 字体，从 `fontFallbackBaseUrl`（默认 `https://fonts.gstatic.com/s/`）下载并注册，带 3 次重试与「永久失败」标记。

**关键锚点**：[`fetchFontManifest @ engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart:34`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart#L34)、[`FlutterFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart:127`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart#L127)、[`EngineFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:38`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L38)、[`EngineFontCollection.loadAssetFonts @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:91`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L91)、[`_robotoUrl @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:14`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L14)、[`CkTypeface @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:9`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L9)、[`CkFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L26)、[`CkFontCollection.skFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:36`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L36)、[`SkwasmFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/font_collection.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/font_collection.dart#L28)、[`FontFallbackManager @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart:17`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart#L17)、[`FallbackFontService @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L18)、[`addMissingCodePoints @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:71`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L71)、[`_startDownloadTask @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:246`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L246)、[`FallbackFontService.instance.addMissingCodePoints @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart:780`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart#L780)、[`fontFallbackBaseUrl @ engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:366`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L366)。

**为什么这么设计**：浏览器**不给**「枚举本机字体」的能力（隐私 + 指纹），Flutter Web 干脆放弃系统字体，把字体当成普通资源：**全部走 assets + CDN**。这项能力必须在 native 侧对应 `SetupDefaultFontManager`（向 OS 要字体）——web 没有对应物，因此字体在 web 上是「异步、可能失败、可能延迟到达」的，必须允许先渲染再替换。`CkFontCollection.skFontCollection` 每次注册字体后都要把 `SkFontCollection` 丢掉重建，因为 `FontCollection` 会缓存 family 查找——这是 web 独有的坑。

**常见误解**：
1. 以为 web 能像 native 那样「回退到系统字体」。不能：没有字体 = 豆腐块，只能靠下载 Noto 补。
2. 以为缺字形是同步发现、同步修复的。是异步的：`RenderParagraph` 的段落构建后一次性查 `getUnresolvedCodePoints`，只在第一次非空时把码点交给 `FallbackFontService`（[`FallbackFontService.instance.addMissingCodePoints @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart:780`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart#L780)），这一帧先出豆腐块，字体到达后经字体变更通知触发重排重绘。

---

### 阶段 11：语义

**做什么**：web 把语义做成**真实 DOM 树**（`flt-semantics` 元素），挂在视图的 `semanticsHost` 下，带 `role`/`aria-*` 属性；`EngineSemanticsOwner.updateSemantics` 接收框架的 `ui.SemanticsUpdate` 并增量改 DOM。启用与否由 `EngineSemantics.semanticsEnabled` 控制，未启用时用一个占位元素（placeholder）来「探测」需要无障碍的用户（点它才开）。

**关键锚点**：[`EngineSemantics @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:2871`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L2871)、[`EngineSemanticsOwner @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:3165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L3165)、[`EngineSemanticsOwner.updateSemantics @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:3346`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L3346)、[`SemanticsHelper @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart:38`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart#L38)、[`SemanticsHelper.addPlaceholderForView @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart:57`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart#L57)、[`_addAccessibilityPlaceholder @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:110`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L110)、[`EngineFlutterView.updateSemantics @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:152`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L152)。

**为什么这么设计**：native 是把语义树交给平台的无障碍框架（Android AccessibilityNodeInfo / iOS UIAccessibility）；web 的「平台无障碍框架」就是 DOM + ARIA，所以引擎直接把语义树**物化**成 DOM，交给浏览器与读屏软件。代价是 DOM 节点数量与样式必须与 canvas 内容精确对齐（滚动、裁剪、变换都要同步），这也解释了为什么 `semantics/` 下按控件类型拆了二十多个文件。

**常见误解**：以为语义树是 canvas 上的覆盖层或调试绘制。它是可被读屏软件真实聚焦、朗读的 DOM 元素；`debugShowSemanticsNodes` 只是把它的边界画出来。

---

### 阶段 12：构建与产物

**做什么**：`engine/src/flutter/web_sdk/BUILD.gn` 用 `sdk_rewriter` 把 `web_ui/lib` 改写成 SDK 库树：`web_ui_library_sources`（→ `lib/ui/`，排除 `src/`）、`web_engine_library`（→ `lib/_engine/`，排除 `skwasm/`）、`skwasm_stub_library`（→ `lib/_skwasm_stub/`）、`skwasm_impl_library`（→ `lib/_skwasm_impl/`），外加 `copy("web_ui_library")` 把 `libraries.json` 拷进去；`flutter_js` 目标拷贝 `flutter.js` 及其 loader 模块。wasm 侧：`third_party/canvaskit/BUILD.gn` 产出 `canvaskit/` 与 `canvaskit/chromium/` 两套，`skwasm/BUILD.gn` 产出 `skwasm` / `skwasm_heavy` / `wimp` / `wimp_heavy` 四套。

**关键锚点**：[`sdk_rewriter("web_ui_library_sources") @ engine/src/flutter/web_sdk/BUILD.gn:37`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L37)、[`sdk_rewriter("web_engine_library") @ engine/src/flutter/web_sdk/BUILD.gn:51`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L51)、[`sdk_rewriter("skwasm_impl_library") @ engine/src/flutter/web_sdk/BUILD.gn:68`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L68)、[`copy("web_ui_library") @ engine/src/flutter/web_sdk/BUILD.gn:90`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L90)、[`group("flutter_js") @ engine/src/flutter/lib/web_ui/flutter_js/BUILD.gn:9`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/BUILD.gn#L9)、[`template("skwasm_variant") @ engine/src/flutter/skwasm/BUILD.gn:7`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L7)、[`wasm_lib @ engine/src/flutter/skwasm/BUILD.gn:8`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L8)、[`skwasm_variant("skwasm") @ engine/src/flutter/skwasm/BUILD.gn:122`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L122)、[`skwasm_variant("wimp") @ engine/src/flutter/skwasm/BUILD.gn:132`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L132)、[`copy("canvaskit_group") @ engine/src/flutter/third_party/canvaskit/BUILD.gn:24`](../../../flutter/engine/src/flutter/third_party/canvaskit/BUILD.gn#L24)、[`copy("canvaskit_chromium_group") @ engine/src/flutter/third_party/canvaskit/BUILD.gn:54`](../../../flutter/engine/src/flutter/third_party/canvaskit/BUILD.gn#L54)、[`loadSkwasm @ engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js:8`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js#L8)、[`_flutter_skwasmInstance @ engine/src/flutter/lib/web_ui/flutter_js/src/entrypoint_loader.js:172`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/src/entrypoint_loader.js#L172)。

**`flutter_web_plugins` 的角色**：它是**框架侧的 web 插件 SDK**，不是引擎的一部分。`PluginRegistry`/`Registrar` 实现 `BinaryMessenger`，把插件消息接到引擎的 `pluginMessageCallHandler`；引擎侧对应 `setPluginHandler`（[`engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart:12`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart#L12)）与兜底分派（[`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:681`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L681)）。URL 策略（[`usePathUrlStrategy @ packages/flutter_web_plugins/lib/src/navigation/url_strategy.dart:26`](../../../flutter/packages/flutter_web_plugins/lib/src/navigation/url_strategy.dart#L26)）也在这里。

**关键锚点**：[`Registrar @ packages/flutter_web_plugins/lib/src/plugin_registry.dart:49`](../../../flutter/packages/flutter_web_plugins/lib/src/plugin_registry.dart#L49)、[`setPluginHandler @ engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart:12`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart#L12)、[`pluginMessageCallHandler @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:681`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L681)。

**为什么这么设计**：SDK 目录树是「编译期契约」——`libraries.json` 里 `ui` / `_engine` / `_skwasm_impl` 的映射决定了编译器把 `dart:ui` 与 `dart:_engine` 解析到哪里。这也是为什么 skwasm 必须单独成库：`dart:ffi` 与 `dart:_wasm` 只有 dart2wasm 目标能用，混在 `_engine` 里会让 dart2js 编译失败——条件导入 `if (dart.library.ffi)` 在 `renderer.dart` 的 import 处承担了这个切换。

**常见误解**：以为有四套独立引擎。只有一套 Dart 引擎代码，加两套 wasm 二进制（CanvasKit / skwasm），skwasm 再按「要不要内置 ICU/图片编解码」「要不要 Impeller」分出四个变体。

---

### 阶段 13：哪些框架 API 在 web 上降级或不支持

**做什么 / 代码怎么表达**：web 版 `dart:ui` 用三种方式表达「做不到」：

1. **直接 `UnimplementedError`**：`PluginUtilities.getCallbackHandle`、`IsolateNameServer.*`（[`engine/src/flutter/lib/web_ui/lib/window.dart:145`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L145)，第 `:147`、`:151`、`:157`、`:161`、`:165` 行）、`DartPluginRegistrant.ensureInitialized`（[`engine/src/flutter/lib/web_ui/lib/natives.dart:13`](../../../flutter/engine/src/flutter/lib/web_ui/lib/natives.dart#L13)）、`decodeImageFromPixelsSync`（[`engine/src/flutter/lib/web_ui/lib/painting.dart:903`](../../../flutter/engine/src/flutter/lib/web_ui/lib/painting.dart#L903)）。
2. **`UnsupportedError`**：`RootIsolateToken.instance`（[`engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart#L26)）、`ImmutableBuffer.fromAsset`（[`engine/src/flutter/lib/web_ui/lib/painting.dart:1016`](../../../flutter/engine/src/flutter/lib/web_ui/lib/painting.dart#L1016)）、`ImmutableBuffer.fromFilePath`（[`engine/src/flutter/lib/web_ui/lib/painting.dart:1020`](../../../flutter/engine/src/flutter/lib/web_ui/lib/painting.dart#L1020)）、`ImageDescriptor.bytesPerPixel`（[`engine/src/flutter/lib/web_ui/lib/painting.dart:1076`](../../../flutter/engine/src/flutter/lib/web_ui/lib/painting.dart#L1076)）、无 PointerEvent 的浏览器（[`engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:175`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L175)）。
3. **普通 `Exception` 或 assert**：`sendPortPlatformMessage` / `registerBackgroundIsolate` 抛 `Exception("Isolates aren't supported in web.")`（[`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:410`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L410)、`:415`）；多视图未开启时 `addView`/`removeView` 用 `assert` 拦截（[`engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:75`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L75)、`:79`）；skwasm 不支持 WebParagraph，`createWebParagraphPainter` 抛 `UnimplementedError`（[`engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart:173`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart#L173)）；skwasm 在非 wasm 目标上是整份 stub（[`engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_stub/renderer.dart:17`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_stub/renderer.dart#L17)）。

**为什么这么设计**：`UnimplementedError` 表示「语义上不适用」（web 没有 isolate 句柄、没有文件路径），`UnsupportedError` 表示「这个平台上该能力不存在」（web 无本地文件系统），`assert` 表示「只有 debug 才该被发现的使用错误」（多视图 API 误用）。三者不可混用，因为它决定了 release 模式下是「静默降级」还是「崩溃」。

**常见误解**：以为被降级的 API 会在运行时被框架检测并绕开。多数不会——框架按 `dart:ui` 的签名调用，异常直接冒到上层；只有少数地方框架自己用 `kIsWeb` 或条件导入绕开。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `AppBootstrap` | [`engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L19) | 粗粒度生命周期控制类 |
| 2 | `autoStart` | [`engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:34`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L34) | 初始化+跑 app 一步到位 |
| 3 | `prepareEngineInitializer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart:40`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/app_bootstrap.dart#L40) | 把两段式启动暴露给 JS |
| 4 | `bootstrapEngine` | [`engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/initialization.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/initialization.dart#L28) | 引擎引导的公开入口 |
| 5 | `FlutterLoader.isAutoStart` | [`engine/src/flutter/lib/web_ui/lib/src/engine/js_interop/js_loader.dart:31`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/js_interop/js_loader.dart#L31) | 判断是否由用户接管启动 |
| 6 | `initializeEngineServices` | [`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:123`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L123) | 非 UI 服务初始化 |
| 7 | `initializeEngineUi` | [`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:181`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L181) | UI 表面初始化（开始改 DOM） |
| 8 | `DebugEngineInitializationState` | [`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:76`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L76) | 初始化状态机 |
| 9 | `initializeRendererCallback` | [`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L165) | 渲染器初始化被并行启动 |
| 10 | `_downloadAssetFonts` | [`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:364`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L364) | 启动期下载全部字体资源 |
| 11 | `FrameService` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21) | web 帧调度单例 |
| 12 | `FrameService.scheduleFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:89`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L89) | 稳态帧调度入口 |
| 13 | `requestAnimationFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:97`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L97) | web 的「vsync」来源 |
| 14 | `FrameService.scheduleWarmUpFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:136`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L136) | 首帧走 Timer 而非 rAF |
| 15 | `_renderFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:177`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L177) | beginFrame/drawFrame 串联点 |
| 16 | `invokeOnBeginFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:196`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L196) | 分发到框架 handleBeginFrame |
| 17 | `invokeOnDrawFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:215`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L215) | 分发到框架 handleDrawFrame |
| 18 | `requestAnimationFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/dom.dart:165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/dom.dart#L165) | DOM 层 rAF 绑定 |
| 19 | `EnginePlatformDispatcher.scheduleFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:733`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L733) | dart:ui 侧调度转发 |
| 20 | `EnginePlatformDispatcher` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:30`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L30) | web 版 PlatformDispatcher |
| 21 | `EnginePlatformDispatcher.render` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:778`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L778) | 场景提交入口 |
| 22 | `_viewsRenderedInCurrentFrame` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:789`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L789) | 一帧内每视图只渲一次 |
| 23 | `invokeOnPointerDataPacket` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:328`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L328) | 指针数据进入框架 |
| 24 | `EnginePlatformDispatcher.sendPlatformMessage` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:400`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L400) | 平台通道出口 |
| 25 | `pluginMessageCallHandler` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:681`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L681) | 未命中内置通道时交给插件 |
| 26 | `EngineFlutterView.render` | [`engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:143`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L143) | 视图级渲染入口 |
| 27 | `EngineFlutterView` | [`engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:47`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L47) | web 版 FlutterView |
| 28 | `EngineFlutterWindow` | [`engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:438`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L438) | 单视图窗口实现 |
| 29 | `ensureImplicitViewInitialized` | [`engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:773`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L773) | 隐式视图创建 |
| 30 | `EngineFlutterDisplay` | [`engine/src/flutter/lib/web_ui/lib/src/engine/display.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/display.dart#L11) | web 版 Display |
| 31 | `EngineFlutterDisplay.refreshRate` | [`engine/src/flutter/lib/web_ui/lib/src/engine/display.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/display.dart#L19) | 刷新率硬编码 60 |
| 32 | `Renderer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:24`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L24) | 后端抽象 |
| 33 | `Renderer._internal` | [`engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:28`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L28) | 后端二选一的分派 |
| 34 | `Renderer.renderScene` | [`engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:383`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L383) | 场景入队与光栅化 |
| 35 | `flutterWebUseSkwasm` | [`engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:194`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L194) | skwasm 编译期开关 |
| 36 | `useSkia` | [`engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:201`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L201) | CanvasKit 编译期开关 |
| 37 | `CanvasKitRenderer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L18) | CanvasKit 后端 |
| 38 | `CanvasKitRenderer.initialize` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart:65`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/renderer.dart#L65) | 下载并初始化 CanvasKit |
| 39 | `multi_surface_rasterizer.MultiSurfaceRasterizer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/compositing/multi_surface_rasterizer.dart:16`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/multi_surface_rasterizer.dart#L16) | 多 canvas 光栅化器 |
| 40 | `downloadCanvasKit` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart:2434`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart#L2434) | 拉 canvaskit.js 与 wasm |
| 41 | `CanvasKit` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart:45`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/canvaskit_api.dart#L45) | JS interop 的 CanvasKit 门面 |
| 42 | `SkwasmRenderer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart:15`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart#L15) | skwasm 后端 |
| 43 | `SkwasmRenderer.isMultiThreaded` | [`engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart:17`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/renderer.dart#L17) | 多线程能力查询 |
| 44 | `skwasm_isMultiThreaded` | [`engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/skwasm/skwasm_impl/raw/skwasm_module.dart#L26) | wasm 导出符号 |
| 45 | `ViewRasterizer` | [`engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:100`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L100) | 每视图一个光栅化器 |
| 46 | `ViewRasterizer.draw` | [`engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:140`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L140) | layer 树落到 canvas |
| 47 | `LayerScene` | [`engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:13`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L13) | web 版 Scene |
| 48 | `LayerSceneBuilder` | [`engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:48`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L48) | web 版 SceneBuilder |
| 49 | `LayerScene build` | [`engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart:115`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/layer/layer_scene_builder.dart#L115) | 场景构建出口 |
| 50 | `EngineCanvas` | [`engine/src/flutter/lib/web_ui/lib/src/engine/primitives/canvas.dart:25`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/canvas.dart#L25) | 后端无关的 Canvas 实现 |
| 51 | `library ui` | [`engine/src/flutter/lib/web_ui/lib/ui.dart:8`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui.dart#L8) | dart:ui 的 web 替身库 |
| 52 | `Canvas` | [`engine/src/flutter/lib/web_ui/lib/canvas.dart:56`](../../../flutter/engine/src/flutter/lib/web_ui/lib/canvas.dart#L56) | 公开 Canvas 转发到 EngineCanvas |
| 53 | `PlatformDispatcher` | [`engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart:30`](../../../flutter/engine/src/flutter/lib/web_ui/lib/platform_dispatcher.dart#L30) | 公开 PlatformDispatcher 接口 |
| 54 | `Display` | [`engine/src/flutter/lib/web_ui/lib/window.dart:7`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L7) | 公开 Display 接口 |
| 55 | `library dart.ui` | [`engine/src/flutter/web_sdk/sdk_rewriter.dart:24`](../../../flutter/engine/src/flutter/web_sdk/sdk_rewriter.dart#L24) | 改写 library ui 为 dart.ui |
| 56 | `_engine` | [`engine/src/flutter/web_sdk/libraries.json:18`](../../../flutter/engine/src/flutter/web_sdk/libraries.json#L18) | SDK 库解析表项 |
| 57 | `PointerBinding` | [`engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:119`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L119) | 指针事件入口 |
| 58 | `_createAdapter` | [`engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:171`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L171) | 适配器选择 |
| 59 | `_sendToFramework` | [`engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart:516`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/pointer_binding.dart#L516) | 打包 PointerDataPacket |
| 60 | `KeyboardBinding` | [`engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart:106`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart#L106) | 键盘事件绑定 |
| 61 | `KeyboardBinding.initInstance` | [`engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart:124`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/keyboard_binding.dart#L124) | 键盘绑定单例初始化 |
| 62 | `PlatformViewManager` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/content_manager.dart:25`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/content_manager.dart#L25) | HTML 平台视图生命周期 |
| 63 | `PlatformViewEmbedder` | [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/embedder.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_views/embedder.dart#L11) | 平台视图与 layer 树合成 |
| 64 | `BrowserHistory` | [`engine/src/flutter/lib/web_ui/lib/src/engine/navigation/history.dart:44`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/navigation/history.dart#L44) | 浏览器历史集成 |
| 65 | `fetchFontManifest` | [`engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart:34`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart#L34) | 读 FontManifest.json |
| 66 | `FlutterFontCollection` | [`engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart:127`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/fonts.dart#L127) | 字体集合抽象 |
| 67 | `EngineFontCollection` | [`engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:38`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L38) | 字体下载与注册实现 |
| 68 | `EngineFontCollection.loadAssetFonts` | [`engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:91`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L91) | 清单字体批量加载 |
| 69 | `_robotoUrl` | [`engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:14`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L14) | 默认字体的 CDN 地址 |
| 70 | `CkFontCollection` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L26) | CanvasKit 字体注册表 |
| 71 | `CkFontCollection.skFontCollection` | [`engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:36`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L36) | 注册后需重建的字体集合 |
| 72 | `FontFallbackManager` | [`engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart:17`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart#L17) | Noto 覆盖表与选择器 |
| 73 | `FallbackFontService` | [`engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L18) | 缺失字形的异步补字体 |
| 74 | `fontFallbackBaseUrl` | [`engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:366`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L366) | 回退字体 CDN 基址 |
| 75 | `EngineSemantics` | [`engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:2871`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L2871) | 语义总控 |
| 76 | `EngineSemanticsOwner` | [`engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:3165`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L3165) | 每视图语义所有者 |
| 77 | `EngineSemanticsOwner.updateSemantics` | [`engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:3346`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L3346) | 语义更新落到 DOM |
| 78 | `web_ui_library_sources` | [`engine/src/flutter/web_sdk/BUILD.gn:37`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L37) | 生成 lib/ui/ SDK 库 |
| 79 | `web_engine_library` | [`engine/src/flutter/web_sdk/BUILD.gn:51`](../../../flutter/engine/src/flutter/web_sdk/BUILD.gn#L51) | 生成 lib/_engine/ SDK 库 |
| 80 | `skwasm_variant` | [`engine/src/flutter/skwasm/BUILD.gn:7`](../../../flutter/engine/src/flutter/skwasm/BUILD.gn#L7) | skwasm 变体模板 |
| 81 | `canvaskit_group` | [`engine/src/flutter/third_party/canvaskit/BUILD.gn:24`](../../../flutter/engine/src/flutter/third_party/canvaskit/BUILD.gn#L24) | CanvasKit 产物拷贝 |
| 82 | `loadSkwasm` | [`engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js:8`](../../../flutter/engine/src/flutter/lib/web_ui/flutter_js/src/skwasm_loader.js#L8) | flutter.js 侧加载 skwasm |
| 83 | `generateMainDartFile` | [`packages/flutter_tools/lib/src/web/file_generators/main_dart.dart:8`](../../../flutter/packages/flutter_tools/lib/src/web/file_generators/main_dart.dart#L8) | 生成 web 入口 |
| 84 | `bootstrapEngine` | [`packages/flutter_tools/lib/src/web/file_generators/main_dart.dart:32`](../../../flutter/packages/flutter_tools/lib/src/web/file_generators/main_dart.dart#L32) | 生成入口里的引导调用 |
| 85 | `WebRendererMode` | [`packages/flutter_tools/lib/src/web/compile.dart:226`](../../../flutter/packages/flutter_tools/lib/src/web/compile.dart#L226) | 工具侧后端枚举 |
| 86 | `defaultForJs` | [`packages/flutter_tools/lib/src/web/compile.dart:248`](../../../flutter/packages/flutter_tools/lib/src/web/compile.dart#L248) | JS 编译默认后端 canvaskit |
| 87 | `Registrar` | [`packages/flutter_web_plugins/lib/src/plugin_registry.dart:49`](../../../flutter/packages/flutter_web_plugins/lib/src/plugin_registry.dart#L49) | web 插件注册器 |
| 88 | `usePathUrlStrategy` | [`packages/flutter_web_plugins/lib/src/navigation/url_strategy.dart:26`](../../../flutter/packages/flutter_web_plugins/lib/src/navigation/url_strategy.dart#L26) | web URL 策略 |
| 89 | `PluginUtilities` | [`engine/src/flutter/lib/web_ui/lib/window.dart:145`](../../../flutter/engine/src/flutter/lib/web_ui/lib/window.dart#L145) | web 上不支持的插件工具类 |
| 90 | `DartPluginRegistrant` | [`engine/src/flutter/lib/web_ui/lib/natives.dart:8`](../../../flutter/engine/src/flutter/lib/web_ui/lib/natives.dart#L8) | web 上不支持的插件注册入口 |
| 91 | `addMissingCodePoints` | [`engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:71`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L71) | 缺失码点的收集入口 |
| 92 | `FallbackFontService.instance.addMissingCodePoints` | [`engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart:780`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/paragraph.dart#L780) | 排版后首次发现缺字形即上报 |
| 93 | `SemanticsHelper.addPlaceholderForView` | [`engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart:57`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart#L57) | 语义启用前的占位元素 |
| 94 | `_addAccessibilityPlaceholder` | [`engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:110`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L110) | 视图创建时挂无障碍占位 |

---

## 5. Web 与 Native 的边界

> 本章替换常规的「Dart↔C++ 边界」。Web 引擎没有 Dart↔C++ 边界（除了 skwasm 的 wasm ABI），真正的边界是「同一批 `dart:ui` 符号，两套实现」。

| 能力 | native（`engine/src/flutter/shell` + `lib/ui`） | web（`engine/src/flutter/lib/web_ui`） |
| --- | --- | --- |
| **帧调度** | `Animator::RequestFrame` → `VsyncWaiter::AsyncWaitForVsync` → `Animator::BeginFrame`，vsync 由平台（Choreographer/DisplayLink）提供：[`Animator::BeginFrame @ engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81)、[`AsyncWaitForVsync @ engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L27)、[`Shell::OnAnimatorBeginFrame @ engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) | `FrameService.scheduleFrame` → `domWindow.requestAnimationFrame` → `_renderFrame`；首帧绕过 rAF 用 `Timer.run`：[`FrameService.scheduleFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:89`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L89)、[`FrameService.scheduleWarmUpFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:136`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L136)、[`_renderFrame @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:177`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L177) |
| **光栅化** | UI 线程产出 layer tree → pipeline → raster 线程 `Rasterizer::Draw` → `Surface::AcquireFrame` → `SurfaceFrame::Submit`：[`Rasterizer::Draw @ engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)、[`Surface::AcquireFrame @ engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)、[`SurfaceFrame::Submit @ engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63) | 单线程（CanvasKit）或 worker（skwasm），`Renderer.renderScene` 入队后 `ViewRasterizer.draw` 直接画 canvas：[`Renderer.renderScene @ engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart:383`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/renderer.dart#L383)、[`ViewRasterizer.draw @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart:140`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/rasterizer.dart#L140)、[`Surface @ engine/src/flutter/lib/web_ui/lib/src/engine/compositing/surface.dart:70`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/compositing/surface.dart#L70) |
| **字体** | 向操作系统要系统字体并建默认字体管理器：[`FontCollection @ engine/src/flutter/lib/ui/text/font_collection.h:19`](../../../flutter/engine/src/flutter/lib/ui/text/font_collection.h#L19)、[`SetupDefaultFontManager @ engine/src/flutter/lib/ui/text/font_collection.h:33`](../../../flutter/engine/src/flutter/lib/ui/text/font_collection.h#L33)、[`FontCollection @ engine/src/flutter/txt/src/txt/font_collection.h:24`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.h#L24) | 无系统字体，全部来自 assets 与 CDN，缺字形异步下载 Noto：[`EngineFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart:38`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/primitives/font_collection.dart#L38)、[`FallbackFontService @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallback_service.dart#L18)、[`CkFontCollection @ engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart:26`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/canvaskit/fonts.dart#L26) |
| **平台通道** | `PlatformConfigurationNativeApi::SendPlatformMessage` → `PlatformMessageHandler`（平台线程）→ 宿主：[`SendPlatformMessage @ engine/src/flutter/lib/ui/window/platform_configuration.cc:603`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L603)、[`DispatchPointerDataPacket @ engine/src/flutter/lib/ui/window/platform_configuration.cc:385`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L385) | 同名方法在 Dart 内分派，内置通道用 switch 实现，其余交给插件 handler，未命中回 null：[`sendPlatformMessage @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:400`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L400)、[`pluginMessageCallHandler @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:681`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L681)、[`setPluginHandler @ engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart:12`](../../../flutter/engine/src/flutter/lib/web_ui/lib/ui_web/src/ui_web/plugins.dart#L12) |
| **语义** | 语义树交给平台无障碍框架：[`SemanticsUpdateBuilder @ engine/src/flutter/lib/ui/semantics.dart:1818`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1818)、[`UpdateSemantics @ engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)、[`UpdateSemanticsEnabled @ engine/src/flutter/lib/ui/window/platform_configuration.cc:328`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L328) | 语义树物化成 DOM + ARIA，交给浏览器与读屏软件：[`EngineSemanticsOwner.updateSemantics @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:3346`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L3346)、[`EngineSemantics @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart:2871`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics.dart#L2871)、[`SemanticsHelper @ engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart:38`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/semantics/semantics_helper.dart#L38) |

最上层的**共同契约**是框架侧的三个回调：`onBeginFrame`/`onDrawFrame` 的注册（[`packages/flutter/lib/src/scheduler/binding.dart:892`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L892)、`:893`）与 `Window.render`（[`void render(Scene scene @ engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) 的 native 版、[`EngineFlutterView.render @ engine/src/flutter/lib/web_ui/lib/src/engine/window.dart:143`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/window.dart#L143) 的 web 版）。两套引擎都只需要满足这三个符号的语义，框架就不知道自己在哪。

---

## 6. 与其他流程的衔接

**H-FRAME-TO-WEB（← FLOW-05）**

- `from`：[`SchedulerBinding.handleDrawFrame @ packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341)（FLOW-05 的帧出口，框架侧持久帧回调在此触发）
- `to`：[`FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21)（web 侧帧调度的总入口，实测行号 21 为 `class FrameService {`）

衔接语义：native 用 `Animator::BeginFrame` + `Window.render` 作为帧契约；web 没有 `Animator`，**唯一对齐点就是 `onBeginFrame`/`onDrawFrame` 这对回调**——`FrameService._renderFrame` 依次调用 `invokeOnBeginFrame` 与 `invokeOnDrawFrame`，最终仍然落到同一个 `SchedulerBinding.handleBeginFrame`（[`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)）/ `handleDrawFrame`（`:1341`）。因此 FLOW-05 描述的所有框架侧阶段（build/layout/paint/compositing）在 web 上完全复用，区别只在于「谁触发、何时触发」以及「提交给谁光栅化」。

下游衔接：[`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) → [`RenderView.compositeFrame @ packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) → [`EnginePlatformDispatcher.render @ engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:778`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L778)。语义数据则走 FLOW-07 的出口：[`SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105) → web 的 `EngineSemanticsOwner.updateSemantics`（见 §5 表末行）。

---

## 7. open_questions

1. 契约（`plan/01-contract.md` §FLOW-10 与 `02-agent-prompts.md` §10）写「`configuration.dart` 的 `Renderer` 枚举（canvaskit / skwasm / html）」，但本树 `configuration.dart` **没有** `Renderer` 枚举，只有 `flutterWebUseSkwasm` 与 `useSkia` 两个 `const bool.fromEnvironment`；`enum Renderer` 仅存在于测试工具 [`dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11) 且只有 `canvaskit, skwasm` 两值。本文已按代码改写，请总控确认契约是否需要修订。
2. `requestedRendererType`（[`engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:359`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L359)）在本树只被 legacy 配置告警与一处 assert 读取，没有任何后端选择代码使用它。运行时通过 `window.flutterWebRenderer` 切换后端是否已被彻底移除，未找到明确说明这一点的提交或注释（只有 `FlutterConfiguration.legacy` 里的弃用警告）。
3. 契约提到「`bin/` 里的打包脚本」，但 `engine/src/flutter/lib/web_ui/` 下**没有** `bin/` 目录；打包与测试编排脚本位于 `lib/web_ui/dev/`（`felt`，见 [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11) 与 `dev/steps/compile_bundle_step.dart`）。契约所指待确认。
4. `FrameTimingRecorder.recordCurrentFrameVsync`（[`engine/src/flutter/lib/web_ui/lib/src/engine/frame_timing_recorder.dart:47`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_timing_recorder.dart#L47)）在 web 上记录的到底是 rAF 时间戳还是经修正的帧目标时间，未逐行追证；这会影响 web 上报给框架的 `FrameTiming` 中 vsync-overhead 的含义。
5. WebParagraph（用浏览器排版而非 Skia 排版）默认关闭（[`preferWebParagraph @ engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart:314`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/configuration.dart#L314) 默认 false），且仅在非 skwasm 且浏览器支持时启用。它与 CanvasKit 排版路径的度量一致性（尤其 `TextPainter` 的换行位置）未验证。
6. 多视图模式下 `flutter/navigation` 通道仍假设单视图（源码 TODO 已标注「Right now only one view is supported」，[`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:656`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L656) 附近），`BrowserHistory` 与多视图的交互未验证。
