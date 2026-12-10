---
doc_id: CONTRACT
title: Flutter 源码探索流程契约
owner: lead
status: frozen                    # frozen | revised
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
frozen_at: 2026-12-07
revision: 1
---

# 流程梳理契约（01-contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订必须在本文件末尾追加「修订记录」并在
> `03-run-log.md` 留痕。

---

## 一、12 条流程的边界（scope_in / scope_out）

### FLOW-01 工具链命令生命周期（`flow-tool` → `01-tool-lifecycle.md`）

- **scope_in**：`bin/flutter` shell 引导 → `bin/internal/shared.sh` 缓存/版本检查 →
  `packages/flutter_tools/bin/flutter_tools.dart` → `lib/runner.dart:run` →
  `lib/executable.dart:main` → `FlutterCommandRunner.run` → `FlutterCommand` 参数校验与 `runCommand` →
  命令选择（run/build/create/test）→ 退出码与 `--verbose` 日志链路。
- **scope_out**：具体构建目标（FLOW-02）、设备端热重载（FLOW-03）、Analyzer/Daemon 协议细节。
- **entry_anchor**：[`main @ packages/flutter_tools/lib/executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67)
- **exit_anchor**：[`FlutterCommandRunner.run @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397)

### FLOW-02 项目创建与构建产物流水线（`flow-build` → `02-build-pipeline.md`）

- **scope_in**：`CreateCommand` 模板渲染（`template.dart` 与 `templates/`）→ `pubspec`/平台目录生成 →
  `build_system` 的 `Target`/`Environment`/`build_system.dart` 调度 → `assemble` 命令 →
  `KernelSnapshot`（frontend_server）→ asset bundle（`asset.dart`）→ Android Gradle / iOS Xcode 目标 →
  产物落 `build/`。
- **scope_out**：热重载增量编译（FLOW-03）、引擎 AOT 快照内部、Gradle/Xcode 自身构建逻辑。
- **entry_anchor**：[`CreateCommand.runCommand @ packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321)
- **exit_anchor**：[`AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401)

### FLOW-03 编译、热重载与 Attach（`flow-hotreload` → `03-compile-hotreload.md`）

- **scope_in**：`ResidentRunner` 会话建立 → `connectToVmService`（[`vmservice.dart:342`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L342)）→
  `DevFS` 增量同步 → `_reloadSources`（[`run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)）→ `reloadSources` **VM Service RPC** →
  Dart VM isolate reload → 框架侧 `reassembleApplication`/`performReassemble` →
  重新 build/layout/paint（与 FLOW-05 衔接）→ `attach` 与 `--debug`/`--profile` 差异。
  - **修订（v3）**：引擎 C++ 侧**不存在** `ReloadSources`/`ReloadKernel` 实现（全树仅 [`runtime/dart_isolate_unittests.cc:607`](../../../flutter/engine/src/flutter/runtime/dart_isolate_unittests.cc#L607)
    一个测试名命中）。引擎自有 service protocol 端点是硬编码白名单（[`shell/common/service_protocol.cc:49`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L49) 起的 11 个
    `_flutter.*`），**不含 `reloadSources`**。`reloadSources` 是 **Dart VM Service 标准 RPC**，实现位于 Dart SDK
    （`DEPS:58` pin `b79f78a71ef8dd6adabeb30e1d820ea6d339ed06`），而 `engine/src/flutter/third_party/dart`
    在本树**目录不存在、0 跟踪文件**，故该跳只能标 `unverifiable`。
  - **修订（v3）**：增量产物是 `main.dart.incremental.dill`（[`resident_runner.dart:1129`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1129)），
    不是 `app.dill.incremental.dill`；`--fast-start` 已由提交 `33edd494217`（2025-09-02）整体移除。
- **scope_out**：首次冷启动构建（FLOW-02）、DDS/DevTools 前端功能。
- **entry_anchor**：[`HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)
- **exit_anchor**：`AutomatedTestWidgetsFlutterBinding` 不涉及；出口为框架 `reassemble` 后的首帧
  （[`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)）

### FLOW-04 引擎启动、隔离区与初始化（`flow-engine-init` → `04-engine-init.md`）

- **scope_in**：Android `FlutterJNI.nativeInit` → `library_loader.cc` → `FlutterMain` →
  `Shell::Create`（[`shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)）→ `Engine::Run`（[`engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)）→
  `DartIsolate` 创建/`RunFromLibrary`（[`dart_isolate.cc:912`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L912)）→ `dart:ui` 初始化（`window.dart`/`platform_dispatcher.dart`）
  → `runApp`（[`widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)）→ 线程模型（UI/Raster/IO/Platform、task runner）。
- **scope_out**：帧调度细节（FLOW-05）、平台通道（FLOW-11）、AOT 快照生成过程（FLOW-02）。
- **entry_anchor**：[`FlutterJNI.nativeInit @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194)
- **exit_anchor**：[`void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)

### FLOW-05 一帧的完整生命周期（`flow-frame` → `05-frame-lifecycle.md`）

- **scope_in**：`scheduleFrame`（框架侧 [`scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) / 引擎侧 [`shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208)、`engine.cc:514`）→
  vsync（`Animator::BeginFrame` [`animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81)、`Shell::OnAnimatorBeginFrame` [`shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480)）→
  `handleBeginFrame`（[`scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)）→ `handleDrawFrame`（`:1341`）→
  `RendererBinding.drawFrame`（[`rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)）→ `flushLayout/flushCompositingBits/flushPaint`
  （[`rendering/object.dart:1139/1241/1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139)）→ `FlutterView.render`（[`window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)）→
  `Rasterizer::Draw`（[`rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)）/`DoDraw`（`:536`）→ `SurfaceFrame::Submit`（[`surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)）。
- **scope_out**：单个 Widget 的 build 算法（FLOW-08）、Impeller 内部分格化（FLOW-06 只到分派点）、
  平台侧上屏（Android SurfaceFlinger / iOS CoreAnimation）。
- **entry_anchor**：[`SchedulerBinding.scheduleFrame @ packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949)
- **exit_anchor**：[`SurfaceFrame::Submit @ engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)
  - **修订（v4）**：本树**没有 `Shell::OnPlatformViewRender`**。提交链实为
    `PlatformConfigurationNativeApi::Render`（[`lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559)）→
    `RuntimeController::Render`（[`runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422)）→
    `Engine::Render`（[`shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）→ `Animator::Render`（[`shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）；
    Shell 在 `OnAnimatorDraw`（[`shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)）才会重新登场。
  - **修订（v4）**：`SchedulerBinding` 的 transientCallbacks **不排序**（`_transientCallbacks` 为 Map，
    遍历序 = 注册序，[`scheduler/binding.dart:565`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L565)/`:1264`）；只有 `flushCompositingBits` 按 depth 排序（[`object.dart:1245`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1245)）。
  - **修订（v4）**：`vsync_waiters`（复数）不存在，`Animator` 只有 `waiter_`（[`animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)）。

### FLOW-06 渲染管线：Widget → Layer → DisplayList → GPU（`flow-render` → `06-render-pipeline.md`）

- **scope_in**：`RenderObject` 布局/绘制契约 → `RenderView`（[`rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134)）→
  Layer 树（`flow/layers/*`，`LayerTree::Paint` [`layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96)）→
  `DisplayListBuilder::Build`（[`dl_builder.cc:161`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L161)）→ `CompositorContext::ScopedFrame::PaintLayerTreeSkia/Impeller`
  （[`compositor_context.cc:157/183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157)）→ `Surface::AcquireFrame`（[`surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)）→
  Impeller 后端分派（GL/Vulkan/Metal，`shell/platform/*` + `impeller/*`）→ raster cache 与 diff。
- **scope_out**：帧调度（FLOW-05）、文本排版内部（FLOW-09）、Web 渲染（FLOW-10）。
- **entry_anchor**：[`RenderView @ packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134)
- **exit_anchor**：[`CompositorContext::ScopedFrame::PaintLayerTreeSkia @ engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157)

### FLOW-07 输入、手势与语义（`flow-input` → `07-input-and-semantics.md`）

- **scope_in**：平台原始事件 → `PointerDataPacket`（[`platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465)）→
  `GestureBinding.handlePointerEvent`（`gestures/binding.dart:392`）→ hit test →
  `GestureArenaManager.resolve`（[`arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54)）→ 具体 recognizer（tap/drag/scale）→
  焦点与键盘（`services/hardware_keyboard.dart`）→
  语义树生成与上报（`SemanticsOwner.sendSemanticsUpdate` [`semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)）→
  `SemanticsBinding` 与 a11y 桥接。
- **scope_out**：渲染（FLOW-05/06）、平台通道编解码内部（FLOW-11 只给边界）。
- **entry_anchor**：[`PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465)
- **exit_anchor**：[`SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)
  - **修订（v2）**：语义**树**上报走的不是 `sendPlatformMessage`，而是
    [`PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)
    → [`PlatformConfigurationNativeApi::UpdateSemantics @ engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)。
    `sendPlatformMessage` 只承载语义**事件**（`flutter/accessibility` 通道）。

### FLOW-08 Widget/Element 树与状态（`flow-widget` → `08-widget-element-tree.md`）

- **scope_in**：`runApp` → `WidgetsFlutterBinding` → `Widget`/`Element`/`RenderObject` 三棵树的关系 →
  `BuildOwner.buildScope`（[`framework.dart:3091`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3091)）→ `Element.updateChild`（`:4017`）→
  `Element.mount`（`:4363`）→ 轻量重建与 `dirty` 标记 → `InheritedWidget` 依赖传播 →
  `State.setState` → Key/GlobalKey 的复用与移动 → `BuildContext` 的真实语义。
- **scope_out**：布局算法细节（FLOW-06）、具体 Material/Cupertino 组件用法。
- **entry_anchor**：[`void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)
- **exit_anchor**：[`Element.updateChild @ packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017)

### FLOW-09 文本排版与文字渲染（`flow-text` → `09-text-layout.md`）

- **scope_in**：`Text`/`RichText` → `RenderParagraph` → `TextPainter` → `dart:ui` `ParagraphBuilder` →
  引擎 `txt` 层 `ParagraphBuilder`/`Paragraph`/`FontCollection` →
  Skia 排版与 Impeller 文本后端 → 字体加载/回退（`FontFallbackManager`）→
  文本测量、基线、省略号、emoji（COLR/CBDT）。
- **scope_out**：Skia 内部 shaping 算法（**本树无 Skia 源码，标 unverifiable**）、i18n 文本方向细节。
- **entry_anchor**：`RenderParagraph`（`packages/flutter/lib/src/rendering/paragraph.dart`）
- **exit_anchor**：`ParagraphBuilderSkia::Build` @ [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)
  - **修订（v2）**：`ParagraphBuilder::Build` 在 [`engine/src/flutter/txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69) 只是**纯虚声明**
    （`virtual std::unique_ptr<Paragraph> Build() = 0;`），`txt/src/txt/paragraph_builder.cc` 里没有实现；
    唯一实现在 [`txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)。原 exit_anchor 指向不存在的实现，已作废。

### FLOW-10 Web 引擎（`flow-web` → `10-web-engine.md`）

- **scope_in**：`web_ui` 整体架构（`engine/src/flutter/lib/web_ui/lib/src/engine/*`，59 个顶层目录/文件）→
  启动引导（`app_bootstrap.dart`/`initialization.dart`）→ 渲染后端选择（CanvasKit / skwasm；**HTML 后端已删除**，
  见提交 `6b5b468a601`）→ `FrameService`（[`frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21)）帧循环 →
  `dart:ui` 的 web 实现（`web_ui/lib/`）→ 事件与文本输入 → `flutter_web_plugins` → JS interop 与 sdk_rewriter 产物。
- **修订（v2）**：本树 `configuration.dart` **没有** `Renderer` 枚举，只有 `flutterWebUseSkwasm:194`
  与 `useSkia:201` 两个 `const bool.fromEnvironment`；`enum Renderer` 只存在于测试工具
  [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11)—（仅 canvaskit/skwasm 两值）。
  `lib/web_ui` 下**没有 `bin/`**，打包与测试编排在 `lib/web_ui/dev/`（felt）。原表述已作废。
- **scope_out**：native 引擎（FLOW-04/05/06）、Web 编译产物部署。
- **entry_anchor**：[`FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21)
- **exit_anchor**：`web_ui` 的 `PlatformDispatcher` 实现（需在文档中给出实测锚点）

### FLOW-11 平台通道与宿主嵌入（`flow-platform` → `11-platform-embedding.md`）

- **scope_in**：`MethodChannel`（[`services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291)）→ `BinaryMessenger` →
  `PlatformDispatcher.sendPlatformMessage`（[`platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)）→ 引擎
  `PlatformMessageHandler`/`Shell` → Android `JNI` 侧 `FlutterJNI`/`PlatformChannel` → iOS `FlutterPlatformPlugin` →
  宿主嵌入（`FlutterEngine`、`FlutterActivity`、`FlutterViewController`）→ 平台视图（PlatformView）与外部纹理。
- **scope_out**：具体插件的业务逻辑、Web 侧通道（FLOW-10 只提一句）。
- **entry_anchor**：[`MethodChannel @ packages/flutter/lib/src/services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291)
- **exit_anchor**：`FlutterJNI.nativeInit` 之后的 `PlatformMessageHandler` 注册点（需实测）

### FLOW-12 测试体系与 CI 产物（`flow-test` → `12-test-and-ci.md`）

- **scope_in**：三层测试（`flutter_test` 单元/Widget、`integration_test`、`devicelab` 真机）→
  `TestWidgetsFlutterBinding`（[`flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157)）/`AutomatedTestWidgetsFlutterBinding`（`:2404`）→
  fake clock 与帧驱动 → `dev/bots/*.dart` presubmit 校验（analyze、test、docs、format）→
  `engine/src/flutter/tools/*` 与 `ci/` 构建产物 → 发布通道（`bin/internal/*.version`）。
- **scope_out**：单个测试用例写法、LUCI 平台配置内部。
- **entry_anchor**：[`TestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157)
- **exit_anchor**：`dev/bots/test.dart`（需实测锚点）

---

## 二、冻结的跨流程接口锚点

见 `00-execution-plan.md` §3（同一张表，此处不重复；以该表为准）。
**补充规则**：子 Agent 若发现某 handoff 的 `to` 行号失效，**不要自行改契约**，
在回报中标注「契约行号偏移，实测为 X」，由总控统一修订。

---

## 三、文档 front-matter 与正文骨架

见 `00-execution-plan.md` §4.2 / §4.3 / §4.4。三者效力等同本契约。

---

## 四、路径书写规范（Flutter 特有，必须遵守）

1. **一律相对 `source_root`**：`packages/flutter/lib/src/...`、`engine/src/flutter/...`、`dev/bots/...`。
   禁止绝对路径、禁止 `./` 前缀。
2. **行号用 `:N`**（单个）或 `:N-M`（跨行），不加 `L` 前缀、不加 `#`。
   正文表格里写成 `` `符号 @ 路径:行号` ``；Markdown 链接里写成 `[文件](路径#L12-L20)`。
3. **Dart 与 C++ 同名符号必须加语言后缀区分**，例如 `FlutterView.render (dart)` 与
   `CompositorContext::ScopedFrame::PaintLayerTreeSkia (c++)`。
4. **引擎路径统一前缀 `engine/src/flutter/`**，不要写成 `engine/flutter` 或 `src/flutter`。

---

## 五、禁止事项

- 禁止修改 `/home/edwin/SourceCode/flutter` 下任何文件（只读）。
- 禁止 `git checkout` / `git commit` / `git stash` / `git clean`。
- 禁止尝试编译（无 `bin/cache`、无引擎 build 目录，必然失败且浪费时间）。
- 禁止引用网上博客结论作为锚点；一切以本树代码为准。
- 禁止把 `unverifiable` 的内容写成陈述句。

---

## 六、修订记录

| 版本 | 日期 | 修订人 | 内容 |
| --- | --- | --- | --- |
| v1 | 2026-12-07 | lead | 首版冻结：12 条流程、14 个 handoff 锚点、文档契约 |
| v2 | 2026-12-07 | lead | 依 flow-web 实测修订 FLOW-10：本树无 `Renderer` 枚举（仅 `flutterWebUseSkwasm`/`useSkia` 两个环境变量开关，`enum Renderer` 只在 [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11)）；HTML 后端已删除；`lib/web_ui` 无 `bin/`，编排在 `dev/`。冻结表 14 个 handoff 不变。 |
