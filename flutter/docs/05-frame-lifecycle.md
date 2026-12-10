---
doc_id: FLOW-05
title: 一帧的完整生命周期：vsync → build/layout/paint → 光栅化 → 上屏
owner: flow-frame
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "请求帧：SchedulerBinding.scheduleFrame 的去重与 framesEnabled 门闩 → PlatformDispatcher.scheduleFrame → PlatformConfigurationNativeApi::ScheduleFrame → Shell::OnPlatformViewScheduleFrame → Engine::ScheduleFrame → Animator::RequestFrame"
  - "vsync：VsyncWaiter 的单回调去重、AsyncWaitForVsync/AwaitVSync/FireCallback 的线程跳转、frame_start/frame_target 两个时间戳，以及 Android Choreographer / JNI / fallback 60Hz / embedder 四种实现"
  - "Animator::BeginFrame 的 pipeline 占位（ProducerContinuation、PipelineFull 重试）、frame_request_number_ 与 FrameTimingsRecorder 建立、Shell::OnAnimatorBeginFrame → Engine::BeginFrame → PlatformConfiguration::BeginFrame 的 DartInvoke 回环"
  - "框架侧帧开始：SchedulerBinding._handleBeginFrame → handleBeginFrame 的 idle 断言、_hasScheduledFrame 状态机、transientCallbacks 的遍历顺序、midFrameMicrotasks"
  - "框架侧帧绘制：handleDrawFrame → RendererBinding.drawFrame → WidgetsBinding.drawFrame（buildScope / super.drawFrame / finalizeTree）→ PipelineOwner.flushLayout/flushCompositingBits/flushPaint"
  - "提交：RenderView.compositeFrame → ContainerLayer.buildScene → SceneBuilder.build（@Native 'SceneBuilder::build'）→ FlutterView.render → PlatformConfigurationNativeApi::Render → RuntimeController::Render → Engine::Render → Animator::Render"
  - "跨线程交接：Animator::EndFrame 把 FrameItem 提交进 Pipeline<FrameItem>，Shell::OnAnimatorDraw 把 pipeline 投递到 raster task runner，Rasterizer::Draw → DoDraw → DrawToSurfaces → DrawToSurfaceUnsafe"
  - "光栅化：Surface::AcquireFrame → CompositorContext::ScopedFrame::Raster（Preroll → PaintLayerTreeSkia/Impeller）→ LayerTree::Preroll/Paint"
  - "上屏：SurfaceFrame::Submit/Encode/PerformSubmit 的回调式后端契约，DrawSurfaceStatus 的 kSuccess/kRetry/kDiscarded 状态机"
  - "帧时间与统计：FrameTimingsRecorder 的 6 状态机、RecordVsync/RecordBuildStart/RecordBuildEnd/RecordRasterStart/RecordRasterEnd 的起止点、FrameTiming 的三个区间，以及 Shell 的批量上报与 SceneDisplayLag"
scope_out:
  - "Widget/Element 的 build 语义与复用算法（buildScope 内部）→ FLOW-08"
  - "Layout 契约、RenderObject 的 performLayout/paint、Layer 树的 retained rendering 判据细节 → FLOW-06"
  - "Skia/Impeller 的 GPU 命令、shader 编译、后端选择 → FLOW-06 与图形类流程；本树无 Skia 源码，一律 unverifiable"
  - "文本排版（Paragraph/TextPainter）→ FLOW-09"
  - "指针事件如何触发一次 scheduleFrame（GestureBinding → RenderObject.markNeedsPaint 的完整链）→ FLOW-07"
  - "web_ui 的 FrameService/requestAnimationFrame 替换路径 → FLOW-10"
  - "测试绑定（AutomatedTestWidgetsFlutterBinding.pump 绕过 vsync）→ FLOW-12"
  - "热重载/热重启、Engine::Restart 之后的帧状态迁移"
entry_anchor: "SchedulerBinding.scheduleFrame @ packages/flutter/lib/src/scheduler/binding.dart:949"
exit_anchor:  "SurfaceFrame::Submit @ engine/src/flutter/flow/surface_frame.cc:63"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-ENGINE-TO-FRAME"
    from: "Shell::RunEngine 把 RunConfiguration 投递到 UI task runner 后 Engine::Run 进入 Running，_runMain → runApp → 首个 scheduleFrame 触发本篇时序"
    to:   "Engine::Run @ engine/src/flutter/shell/common/engine.cc:215"
  - peer: FLOW-06
    direction: in
    anchor_id: "H-RENDER-TO-FRAME"
    from: "RenderView.compositeFrame 里 layer.buildScene(builder) 产出 ui.Scene，随后 _view.render(scene, ...) 把帧交给引擎"
    to:   "void FlutterView.render @ engine/src/flutter/lib/ui/window.dart:379"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-FRAME-TO-INPUT"
    from: "帧之间的 idle 期（_schedulerPhase == SchedulerPhase.idle）是指针事件唯一允许插入并就地触发 scheduleFrame 的窗口"
    to:   "void GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392"
  - peer: FLOW-10
    direction: out
    anchor_id: "H-FRAME-TO-WEB"
    from: "框架侧的帧契约只有 onBeginFrame/onDrawFrame 一对回调；web 没有 Animator/Pipeline/Surface，由 FrameService 触发同一对回调"
    to:   "FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21"
  - peer: FLOW-12
    direction: in
    anchor_id: "H-TEST-TO-FRAME"
    from: "AutomatedTestWidgetsFlutterBinding.pump 跳过 scheduleFrame 与 onBeginFrame 整条 vsync 链路，直接用假时钟调用 handleBeginFrame/handleDrawFrame"
    to:   "SchedulerBinding.handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229"
unverifiable:
  - "本树无 bin/cache、无 engine/src/out、无 Skia 源码，整条帧链不可运行；所有「实际帧率 / 实际耗时 / 实际掉帧位置」结论都无法实测，只能给出代码路径与时间戳采集点"
  - "Animator 的 FramePipeline 深度在 Android 上取 2（SHELL_ENABLE_METAL 关闭且 platform runner != raster runner 时），本树不可运行，无法实测确认运行期实际取值"
  - "vsync 的真实周期依赖宿主：Android 上 Choreographer 的 refresh rate、fallback 的 60Hz 假设、embedder 由宿主回调决定，三者均无法在本树实测；「一帧最多延迟多久」只能给上界推导，不能给实测值"
  - "raster 线程与 platform 线程是否合并（RasterThreadMerger 的 lease 计数实际动态）无法在本树观测；DrawStatus::kYielded 与 DrawSurfaceStatus::kRetry 的真实触发频率不可测"
  - "GPU 后端（GL-Skia / GL-Impeller / VK-Impeller / Software）的选择与 Surface::AcquireFrame 的真实耗时不在本树可读范围（后端实现散落在平台 embedder，本树只有 shell/gpu 的壳）"
  - "SceneDisplayLag 的 vsync_transitions_missed 实际数值、FrameTimings 批量上报的 100 帧阈值在真机上的触发频率，均无法实测"
  - "Impeller 的 AiksContext 是否非空（决定走 PaintLayerTreeImpeller 还是 PaintLayerTreeSkia）在运行期由 Settings 决定，本树无法判定默认值在该 HEAD 上是否已翻转"
open_questions:
  - "契约（FLOW-05 任务书与 handoff 描述）写「PlatformConfigurationNativeApi::Render → Shell::OnPlatformViewRender」，但本树全局 grep 不存在 OnPlatformViewRender（engine/src/flutter 下 0 命中）。实测链路是 platform_configuration.cc:559 → client()->Render（client 是 RuntimeController，platform_configuration.h:93）→ runtime_controller.cc:422 → scene->takeLayerTree（:431）→ client_.Render（client_ 是 RuntimeDelegate，即 Engine，runtime_delegate.h:31）→ engine.cc:522 → animator_->Render（:534）→ animator.cc:214。请总控确认契约是否应改为 Engine::Render / Animator::Render"
  - "任务书写「transientCallbacks 排序」。实测 handleBeginFrame 内没有任何 sort()：_transientCallbacks 是 <int, _FrameCallbackEntry>{} 字面量（scheduler/binding.dart:565，Dart 的 LinkedHashMap 语义），遍历顺序即 id 单调递增的插入序（:1264 的 forEach）。对照地，flushCompositingBits 里确实有显式 sort（rendering/object.dart:1245，按 depth 升序）。契约用词是否应改为「按注册序」"
  - "任务书写 vsync_waiters（复数）。实测 Animator 只有一个成员 waiter_（animator.h:121，std::shared_ptr<VsyncWaiter>）；「waiters」只作为测试头文件名 vsync_waiters_test.h 与多个 VsyncWaiter 子类（Android/Fallback/Embedder）存在。请确认契约用词"
  - "vsync 反向路径的 Dart 侧入口是 hooks.dart:401 的 _beginFrame，但它同时调用 _beginFrame 与 _updateFrameData（:403），后者把 frame_number 灌进 PlatformDispatcher.frameData（platform_dispatcher.dart:1451）。Contract 里「onBeginFrame」只是其中一半语义；frameNumber 是否属于契约需要明确"
  - "PlatformConfiguration::BeginFrame 在一次 C++ 调用里连续 DartInvoke(_beginFrame)（:484）→ FlushMicrotasksNow（:489）→ DartInvokeVoid(_drawFrame)（:491），把两段帧压成一次；这与 SchedulerBinding 的 midFrameMicrotasks 阶段如何精确对齐（microtask 是否可能在同一 C++ 调用内重入 handleBeginFrame）未逐行验证"
  - "掉帧的兜底：框架侧没有任何主动丢帧/降分辨率机制；唯一「补救」是 animator.cc:119-128 的 pipeline full 时 RequestFrame() 到下一个 interval，以及 rasterizer 的 kRetry/kResubmit。这个「不丢帧、只延后」的策略在持续超载下会不会导致 pipeline 长期满而把延迟累积成不可恢复，本树不可实测"
  - "warm-up frame 在 Animator::Render 里用 placeholder 的 Now() 同时填 RecordVsync 与 RecordBuildStart（animator.cc:224-225），因此 warm-up 帧的 vsyncOverhead 恒为 0、frame_target 与 frame_start 相同；这是否会让首帧的 FrameTiming.vsyncOverhead 统计失真，未在引擎侧文档化"
  - "Animator 的 FramePipeline 深度在 Android 上取 2 还是 1 未确认：animator.cc:32-41 是编译期分支（SHELL_ENABLE_METAL 取 2；否则看 platform runner 是否等于 raster runner），而 RasterThreadMerger 是运行期状态，构造时只比较 task runner 对象；若实际取 1，背压会更早触发 PipelineFull"
  - "RasterThreadMerger 与 kRetry/kYielded 的交互无法实测：Rasterizer::Draw 开头不在 rasterizing thread 就 return kYielded（rasterizer.cc:277-281），kRetry 会把 task 塞回 resubmitted_tasks（:733-739）并由 ProduceIfEmpty() 插回队首（:300-311）；什么条件下会形成同一帧被反复重提的活锁，本树不可运行验证"
  - "首帧 sendFramesToEngine 为假时（rendering/binding.dart:705）会跳过 compositeFrame 但照跑 build/layout/paint，于是出现「只 build 不 render」的帧，不产生 FrameTiming 记录；这种帧的时间语义在代码与文档中均未定义"
---

## 1. 一句话总览

一帧是**在 UI 线程被 vsync 唤醒、由框架把 Widget 树编译成一棵 `flow::Layer` 树、再被交给 raster 线程光栅化成像素并提交给宿主**的一条单向流水线：`SchedulerBinding.scheduleFrame`（[`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949)）只登记「我要一帧」，真正的推进力来自引擎的 `VsyncWaiter`；vsync 到达后 C++ 用一次 `DartInvoke` 把控制权交给 Dart 的 `onBeginFrame`/`onDrawFrame` 两个回调（[`engine/src/flutter/lib/ui/window/platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484)、`:491`），框架在这一对回调里跑完 transientCallbacks → build → layout → compositing bits → paint → Scene 构建，最后用 `FlutterView.render`（[`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)）把 `Scene`（C++ 侧是持 `std::shared_ptr<Layer>` 的 `LayerTree`）交回引擎；引擎把 `LayerTree` 装进 `Pipeline<FrameItem>` 并投递到 raster 线程，由 `Rasterizer::Draw`（[`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)）取走、`Surface::AcquireFrame`（[`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)）拿到可绘表面、`CompositorContext::ScopedFrame::Raster`（[`engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114)）走 Preroll + Paint，最终 `SurfaceFrame::Submit`（[`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)）把 buffer 交给宿主上屏。

关键事实：**UI 线程与 raster 线程之间传的是 `std::unique_ptr<LayerTree>`（[`engine/src/flutter/shell/common/pipeline.h:67`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L67) 的 `ResourcePtr`），而这棵树的 `flow::Layer` 图本身是 `std::shared_ptr` 共享的**（[`engine/src/flutter/flow/layers/layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)、[`engine/src/flutter/lib/ui/compositing/scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)）——不是深拷贝，是「唯一所有权转移 + 底层节点引用计数共享」。

---

## 2. 时序图

两个线程，以及 layer tree 交接的确切位置：

```mermaid
sequenceDiagram
    autonumber
    participant App as Dart 应用代码
    participant UI as UI 线程<br/>Dart isolate + 框架
    participant ENG as UI 线程上的 C++<br/>Animator 与 Shell 与 Engine
    participant VS as VsyncWaiter<br/>platform 或宿主
    participant PIPE as FramePipeline<br/>深度 2
    participant RAS as raster 线程<br/>Rasterizer
    participant SURF as Surface 与宿主

    App->>UI: scheduleFrame() binding.dart:949
    Note over UI: _hasScheduledFrame 去重<br/>framesEnabled 门闩 :950
    UI->>ENG: PlatformDispatcher.scheduleFrame<br/>→ @Native ScheduleFrame pdd:901
    ENG->>ENG: Shell::OnPlatformViewScheduleFrame shell.cc:1208<br/>→ Engine::ScheduleFrame :514
    ENG->>VS: Animator::RequestFrame animator.cc:265<br/>→ AwaitVSync :293 / AsyncWaitForVsync :294
    Note over VS: 单回调去重 callback_<br/>vsync_waiter.cc:40

    VS-->>UI: FireCallback vsync_waiter.cc:48<br/>PostTask → UI runner :84
    Note over UI,ENG: ★ 控制权跨语言进入 Dart ★<br/>RecordVsync :94 → Animator::BeginFrame :81
    ENG->>PIPE: layer_tree_pipeline_->Produce() animator.cc:119
    Note over ENG: 满了 → PipelineFull :125<br/>RequestFrame() 下一 interval 重试

    ENG->>UI: Shell::OnAnimatorBeginFrame shell.cc:1480<br/>→ Engine::BeginFrame :295
    ENG->>UI: PlatformConfiguration::BeginFrame :454<br/>DartInvoke(_beginFrame) :484
    UI->>UI: handleBeginFrame :1229<br/>assert idle :1256 / transientCallbacks :1261
    Note over UI: FlushMicrotasksNow :489<br/>(midFrameMicrotasks)
    ENG->>UI: DartInvokeVoid(_drawFrame) :491
    UI->>UI: handleDrawFrame :1341<br/>persistent → buildScope/layout/paint
    Note over UI: WidgetsBinding.drawFrame :1582<br/>flushLayout/flushCompositingBits/flushPaint<br/>object.dart:1139/1241/1295
    UI->>UI: buildScene layer.dart:1117<br/>SceneBuilder::build scene_builder.cc:294
    UI->>ENG: FlutterView.render window.dart:379<br/>@Native PlatformConfigurationNativeApi::Render :388
    ENG->>ENG: RuntimeController::Render rc.cc:422<br/>takeLayerTree :431 → Engine::Render :522
    ENG->>ENG: Animator::Render animator.cc:214<br/>layer_trees_tasks_.try_emplace :234
    ENG->>PIPE: EndFrame → producer_continuation_.Complete<br/>animator.cc:165 (unique_ptr 移交)
    ENG->>RAS: Shell::OnAnimatorDraw shell.cc:1532<br/>PostTask → raster runner :1535

    Note over PIPE,RAS: ★★ layer tree 交接点 ★★<br/>唯一所有权 unique_ptr 过线程<br/>底层 flow::Layer 是 shared_ptr 共享

    RAS->>RAS: Rasterizer::Draw rasterizer.cc:275<br/>pipeline->Consume :293
    RAS->>RAS: DoDraw :536 → DrawToSurfaces :644
    RAS->>SURF: Surface::AcquireFrame surface.h:40<br/>rasterizer.cc:784
    SURF-->>RAS: SurfaceFrame
    RAS->>RAS: CompositorContext::ScopedFrame::Raster :114<br/>LayerTree::Preroll :28 → Paint :96
    RAS->>SURF: SurfaceFrame::Submit surface_frame.cc:63
    SURF-->>App: 宿主 present / vsync 下一拍
    RAS->>ENG: OnFrameRasterized shell.cc:1887<br/>→ FrameTimings 批量上报 :1927
```

---

## 3. 分阶段正文

### 3.1 阶段一：请求帧 —— 一次纯粹的「意愿登记」

**做什么**

`SchedulerBinding.scheduleFrame` 只做三件事：门闩判断、确保回调已注册、把意愿转发出去。它**不同步做任何 build/layout**，也**不保证立刻有帧**。

- 门闩：`if (_hasScheduledFrame || !framesEnabled) return;`（[`packages/flutter/lib/src/scheduler/binding.dart:950`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L950)）。两个条件分别对应「已经排过了，合并」与「应用不可见，不排」。
- 注册：`ensureFrameCallbacksRegistered()`（`:891`）把 `platformDispatcher.onBeginFrame ??= _handleBeginFrame`（`:892`）与 `onDrawFrame ??= _handleDrawFrame`（`:893`）装上——注意是 `??=`，**只装一次**，后续永不覆盖，这是「引擎回调入口唯一」的实现方式。
- 转发：`platformDispatcher.scheduleFrame()`（`:960`），Dart 侧在 `dart:ui` 里是纯转发 `void scheduleFrame() => _scheduleFrame();`（[`engine/src/flutter/lib/ui/platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899)），`_scheduleFrame` 是 `@Native`（`:901` 的 `symbol: 'PlatformConfigurationNativeApi::ScheduleFrame'`，extern 声明在 `:902`）。

**关键锚点**

- [`SchedulerBinding.scheduleFrame @ packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949)
- [`bool get framesEnabled @ packages/flutter/lib/src/scheduler/binding.dart:875`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L875)
- [`void _setFramesEnabledState @ packages/flutter/lib/src/scheduler/binding.dart:878`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L878)
- [`void ensureFrameCallbacksRegistered @ packages/flutter/lib/src/scheduler/binding.dart:891`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L891)
- [`PlatformDispatcher.scheduleFrame @ engine/src/flutter/lib/ui/platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899)
- [`PlatformConfigurationNativeApi::ScheduleFrame @ engine/src/flutter/lib/ui/window/platform_configuration.cc:710`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L710)
- [`Shell::OnPlatformViewScheduleFrame @ engine/src/flutter/shell/common/shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208)
- [`Engine::ScheduleFrame @ engine/src/flutter/shell/common/engine.cc:514`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L514)
- [`Animator::RequestFrame @ engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265)

**为什么这么设计**

`_hasScheduledFrame` 是「一帧一次」的幂等性内核。整个框架里到处都在调 `scheduleFrame`（[`Ticker.scheduleTick @ packages/flutter/lib/src/scheduler/ticker.dart:291`](../../../flutter/packages/flutter/lib/src/scheduler/ticker.dart#L291)、`setState`、布局标记脏、`ensureVisualUpdate @ :909`……），如果每次都是一个真实请求，vsync 队列会被打爆。把「意愿」压成一个 bool，是让 N 次请求退化为 1 次 vsync 的最便宜手段。

`framesEnabled` 则把「应用生命周期」和「帧生产」解耦：后台时 `handleAppLifecycleStateChanged`（[`packages/flutter/lib/src/scheduler/binding.dart:416`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L416)）走 `_setFramesEnabledState(false)`，所有 `scheduleFrame` 直接变成空操作；回前台时 `_setFramesEnabledState(true)` 自己补一次 `scheduleFrame`（`:884`）。这样调用方完全不需要知道自己在不在前台。

**常见误解**

- 「`scheduleFrame` 会立刻开始 build」——不会。它是异步的、可被合并的、可被 `framesEnabled` 完全吞掉的。
- 「`scheduleForcedFrame` 只是忽略 lifecycle」——它还**忽略 `_hasScheduledFrame` 的去重**？不，它同样检查 `if (_hasScheduledFrame) return;`（`:985`）。它唯一多出来的能力是忽略 `framesEnabled`（对比 `:950` 与 `:985` 两个条件）。真正无条件的是 `scheduleWarmUpFrame`（`:1040`），它连 vsync 都不等。
- 「`FlutterView.scheduleFrame` 是新 API」——[`engine/src/flutter/lib/ui/window.dart:812`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L812) 的 `void scheduleFrame() => platformDispatcher.scheduleFrame();` 只是已废弃的 `SingletonFlutterWindow`（`:436`）上的便捷转发，真正的定义在 `PlatformDispatcher`。写代码时应直接用 `PlatformDispatcher.instance.scheduleFrame`。

---

### 3.2 阶段二：vsync 等待 —— 谁在按下暂停键

**做什么**

`Animator::RequestFrame`（[`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265)）做两件事：记下「这一帧要不要重建层树」（`regenerate_layer_trees_`），然后向 `VsyncWaiter` 排队等一次垂直同步。

- 去重一：`if (!pending_frame_semaphore_.TryWait()) return;`（`:276`）。`pending_frame_semaphore_` 初值为 1（`Animator` 构造函数 `:43`），被 `BeginFrame`（`:113`）与 `DrawLastLayerTrees`（`:254`）各自 `Signal()` 归还。它的语义是「已有一帧在等 vsync，别再加一个」。
- 去重二：`VsyncWaiter::AsyncWaitForVsync`（[`engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L27)）在锁内检查 `if (callback_) return;`（`:40`，trace 事件名 `MultipleCallsToVsyncInFrameInterval`）。这是第二道闸，因为 `RequestFrame` 可能在多个入口被调用。
- 等待：`AwaitVSync()`（`engine/src/flutter/shell/common/vsync_waiter.cc` 内的 `:45` 调用 → 纯虚接口 [`engine/src/flutter/shell/common/vsync_waiter.h:53`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.h#L53)）。

**关键锚点**

- [`Animator::RequestFrame @ engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265)
- [`Animator::AwaitVSync @ engine/src/flutter/shell/common/animator.cc:293`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L293)
- [`VsyncWaiter::AsyncWaitForVsync @ engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L27)
- [`void AsyncWaitForVsync @ engine/src/flutter/shell/common/vsync_waiter.h:29`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.h#L29)
- [`virtual void AwaitVSync @ engine/src/flutter/shell/common/vsync_waiter.h:53`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.h#L53)
- [`VsyncWaiterAndroid::AwaitVSync @ engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:29`](../../../flutter/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L29)
- [`VsyncWaiterFallback::AwaitVSync @ engine/src/flutter/shell/common/vsync_waiter_fallback.cc:34`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter_fallback.cc#L34)
- [`VsyncWaiterEmbedder @ engine/src/flutter/shell/platform/embedder/vsync_waiter_embedder.h:13`](../../../flutter/engine/src/flutter/shell/platform/embedder/vsync_waiter_embedder.h#L13)
- [`Engine::ScheduleFrame @ engine/src/flutter/shell/common/engine.cc:514`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L514)
- [`virtual void ScheduleFrame @ engine/src/flutter/runtime/runtime_delegate.h:27`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L27)

**为什么这么设计**

vsync 是**唯一能把「帧生产速率」钉在显示器刷新率上**的节拍器。没有它，框架会在事件驱动下疯狂产帧（每个 `setState` 一帧），既撕裂又耗电。`VsyncWaiter` 被做成抽象类而不是直接调用平台 API，是为了让同一套 Animator 逻辑跑在 Android Choreographer、iOS CADisplayLink、embedder 的宿主回调、以及无 GPU 环境下的 60Hz 定时器（[`vsync_waiter_fallback.cc:34`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter_fallback.cc#L34) 的 `kSingleFrameInterval = 1/60s`）之上。

`AsyncWaitForVsync` 的回调签名是 `std::function<void(std::unique_ptr<FrameTimingsRecorder>)>`（[`vsync_waiter.h:25`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.h#L25)），**每次 vsync 都新建一个 recorder**（[`vsync_waiter.cc:92-94`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L92-L94)）。把「时间戳记录器」作为参数往下传，而不是让 Animator 自己去问「现在几点」，是为了保证 vsync 的 `frame_start_time`/`frame_target_time` 来自**同一个权威来源**，避免跨线程读时钟导致的偏差。

**常见误解**

- 「`vsync_waiters` 是 Animator 的成员，复数」——**本树不存在这个符号**。`Animator` 只有一个 `std::shared_ptr<VsyncWaiter> waiter_;`（[`engine/src/flutter/shell/common/animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)）。带 s 的 `vsync_waiters_test.h` 只是测试替身集合（`ShellTestVsyncWaiter` / `ConstantFiringVsyncWaiter`）。契约里的复数写法应更正。
- 「`RequestFrame` 每次都会等一个新 vsync」——不会。`pending_frame_semaphore_`（`:276`）+ `callback_`（[`vsync_waiter.cc:40`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L40)）两层去重，意味着一帧间隔内多次 `RequestFrame` 只产生**一次** `AwaitVSync`。
- 「vsync 回调直接在 raster 线程跑」——不是。`FireCallback` 里明确 `task_runners_.GetUITaskRunner()->PostTask(...)`（[`vsync_waiter.cc:84`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L84)），回调体（含 `RecordVsync` 与 `Animator::BeginFrame`）在 UI 线程执行。

---

### 3.3 阶段三：vsync 到达 —— 建立时间线、抢占管线槽位

**做什么**

`VsyncWaiter::FireCallback`（[`engine/src/flutter/shell/common/vsync_waiter.cc:48`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L48)）在**平台/vsync 线程**上把 `callback_` swap 出来（`:56`），`PauseDartEventLoopTasks()` 后向 UI runner `PostTask`（`:84`）；投递的闭包在 UI 线程上：

1. 建 `FrameTimingsRecorder`（[`vsync_waiter.cc:93`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L93)）；
2. `RecordVsync(frame_start_time, frame_target_time)`（`:94`）；
3. `callback(std::move(recorder))`（`:95`）——这个 callback 是 `Animator::AwaitVSync` 里注册的 lambda（[`animator.cc:293-303`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L293-L303)），它分两叉：`CanReuseLastLayerTrees()` 为真走 `DrawLastLayerTrees`（复用上一帧层树，`:248`），否则 `BeginFrame` + `EndFrame`。

`Animator::BeginFrame`（[`animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81)）是本阶段的重头：

- `layer_trees_tasks_.clear()`（`:87`）——清掉帧外（warm-up 之外）的 `Render`；
- `frame_request_number_++`（`:89`）——**请求序号**，与 `FrameTimingsRecorder::frame_number_` 是**两套独立的编号**；
- `frame_timings_recorder_ = std::move(...)`（`:91`）并立刻 `RecordBuildStart(Now())`（`:92`）——**build 的起点在这里**，不是 Dart 开始跑的时候；
- `frame_scheduled_ = false; regenerate_layer_trees_ = false; pending_frame_semaphore_.Signal();`（`:111-113`）；
- 抢槽位：`producer_continuation_ = layer_tree_pipeline_->Produce()`（`:119`）。抢不到就 `TRACE_EVENT0("flutter", "PipelineFull")` 并 `RequestFrame()` 后 `return`（`:125-127`）；
- 通过后取 `frame_target_time`（`:134`）与 `frame_number`（`:137`），调 `delegate_.OnAnimatorBeginFrame(frame_target_time, frame_number)`（`:138`）。

**关键锚点**

- [`VsyncWaiter::FireCallback @ engine/src/flutter/shell/common/vsync_waiter.cc:48`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L48)
- [`FrameTimingsRecorder::RecordVsync @ engine/src/flutter/flow/frame_timings.cc:129`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L129)
- [`Animator::BeginFrame @ engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81)
- [`Animator::CanReuseLastLayerTrees @ engine/src/flutter/shell/common/animator.cc:244`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L244)
- [`Rasterizer::DrawLastLayerTrees @ engine/src/flutter/shell/common/rasterizer.cc:248`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L248)
- [`ProducerContinuation Produce @ engine/src/flutter/shell/common/pipeline.h:143`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L143)
- [`explicit Pipeline(uint32_t depth) @ engine/src/flutter/shell/common/pipeline.h:131`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L131)
- [`layer_tree_pipeline_ @ engine/src/flutter/shell/common/animator.cc:32`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32)
- [`pending_frame_semaphore_(1) @ engine/src/flutter/shell/common/animator.cc:43`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L43)
- [`void FrameTimingsRecorder @ engine/src/flutter/flow/frame_timings.h:30`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L30)

**为什么这么设计**

`Produce()` 是**背压（backpressure）的唯一实现**：`Pipeline` 深度是 2（[`animator.cc:32`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32)，Metal 平台；非 Metal 且 platform runner 与 raster runner 相同时退化为 1，见 `:37-40`）。UI 线程最多领先 raster 线程 2 帧，超了就整帧放弃（不是排队，是直接 return 并等下一个 vsync）。这保住了「UI 线程不会无限生产垃圾」的底线，代价是**掉帧不是被丢弃而是被推迟**。

`frame_request_number_` 与 `FrameTimingsRecorder::frame_number_` 分离，是因为前者标识「第几次请求」（可能因为 PipelineFull 而作废，用于 `Frame Request Pending` 这个 async trace 的成对 begin/end，见 `:83` 与 `:271`），后者标识「第几帧真正被构建出来」（全局原子自增，[`frame_timings.cc:41`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L41)）。两者在 PipelineFull 时会分叉。

**常见误解**

- 「`BeginFrame` 之后 Dart 立刻开始跑」——中间还隔着 `Shell::OnAnimatorBeginFrame`（[`shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480)）→ `Engine::BeginFrame`（[`engine.cc:295`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L295)）→ `RuntimeController::BeginFrame`（[`runtime_controller.cc:299`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L299)）→ `PlatformConfiguration::BeginFrame`（[`platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454)）四次转发。每一层都在检查自己的前置条件（`FML_DCHECK(is_set_up_)`、isolate 是否还在跑）。
- 「`begin_frame_`/`draw_frame_` 是虚拟回调」——不是。它们是 `tonic::DartPersistentValue`，在 `PlatformConfiguration` 构造时用 `Dart_GetField(library, "_beginFrame")`（[`platform_configuration.cc:85-86`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L85-L86)）从 dart:ui 库里**直接按名字取出**的函数句柄，`_drawFrame` 同理（`:87-88`）。所以删掉 `hooks.dart` 里的 `_beginFrame` 会让整条帧链静默断掉。
- 「build 的起点是 Dart 的 `handleBeginFrame`」——不是。`RecordBuildStart` 在 [`animator.cc:92`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L92)，早于 Dart 被调用。两者之差就是 **`FrameTiming.vsyncOverhead`**（[`platform_dispatcher.dart:2291`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2291) 的 `buildStart - vsyncStart`），它度量的是「UI 线程排队延迟」，通常是掉帧归因里最容易被忽略的一段。

---

### 3.4 阶段四：框架侧帧开始 —— 断言、状态机、transientCallbacks

**做什么**

`PlatformConfiguration::BeginFrame`（[`platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454)）先做两件健壮性修补：帧号乱序告警（`:463` 的 `last_frame_number_ > frame_number`）与时间戳单调化（`:472-480`，注释直接指向 issue 106277 的「时间旅行」。）然后：

- `DartInvoke(begin_frame_.Get(), {microseconds, frame_number})`（`:484`）——进入 `hooks.dart` 的 `void _beginFrame(int microseconds, int frameNumber)`（[`engine/src/flutter/lib/ui/hooks.dart:401`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L401)）；
- `FlushMicrotasksNow()`（[`platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489)）——**强制冲刷 microtask 队列**；
- `DartInvokeVoid(draw_frame_.Get())`（`:491`）。

Dart 侧 `_beginFrame` 调 `PlatformDispatcher._beginFrame`（[`platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434)），后者用 `_invoke1<Duration>(onBeginFrame, ...)`（`:435`）回调到 `SchedulerBinding._handleBeginFrame`（[`scheduler/binding.dart:1171`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1171)）。`_handleBeginFrame` 是一层 warm-up 拦截：若 `_warmUpFrame` 为真，置 `_rescheduleAfterWarmUpFrame = true` 并**直接 return**（`:1177-1178`），否则转发 `handleBeginFrame(rawTimeStamp)`（`:1180`）。

`handleBeginFrame`（`:1229`）本体：

- `_frameTimelineTask?.start('Frame')`（`:1230`）——时间线最外层；
- `_firstRawTimeStampInEpoch ??= rawTimeStamp`（`:1231`）与 `_currentFrameTimeStamp = _adjustForEpoch(...)`（`:1232`）——epoch 归一，保证回调里看到的时长单调递增（`_adjustForEpoch` 定义在 `:1119`，还顺手乘上 `timeDilation`）；
- `assert(schedulerPhase == SchedulerPhase.idle)`（`:1256`）——**铁律：一帧只能从 idle 开始**；
- `_hasScheduledFrame = false`（`:1257`）——在这里而非 `scheduleFrame` 里清，语义是「帧已经开始生产，去重标记此刻失效」；
- 进入 `SchedulerPhase.transientCallbacks`（`:1261`），先把 `_transientCallbacks` 换出到局部变量再清空（`:1262-1263`），然后 `callbacks.forEach(...)` 逐个 `_invokeFrameCallback`（`:1264`）；
- `finally` 里落到 `SchedulerPhase.midFrameMicrotasks`（`:1275`）。

**关键锚点**

- [`PlatformConfiguration::BeginFrame @ engine/src/flutter/lib/ui/window/platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454)
- [`DartInvoke(begin_frame_) @ engine/src/flutter/lib/ui/window/platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484)
- [`FlushMicrotasksNow @ engine/src/flutter/lib/ui/window/platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489)
- [`DartInvokeVoid(draw_frame_) @ engine/src/flutter/lib/ui/window/platform_configuration.cc:491`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L491)
- [`void _beginFrame @ engine/src/flutter/lib/ui/hooks.dart:401`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L401)
- [`_updateFrameData(frameNumber) @ engine/src/flutter/lib/ui/hooks.dart:403`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L403)
- [`PlatformDispatcher._beginFrame @ engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434)
- [`void _handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1171`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1171)
- [`handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)
- [`assert(schedulerPhase == SchedulerPhase.idle) @ packages/flutter/lib/src/scheduler/binding.dart:1256`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1256)
- [`_schedulerPhase = SchedulerPhase.transientCallbacks @ packages/flutter/lib/src/scheduler/binding.dart:1261`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1261)
- `_transientCallbacks` 字段 @ [packages/flutter/lib/src/scheduler/binding.dart:565](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L565)
- [`Duration _adjustForEpoch @ packages/flutter/lib/src/scheduler/binding.dart:1119`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1119)
- [`enum SchedulerPhase @ packages/flutter/lib/src/scheduler/binding.dart:162`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L162)

**为什么这么设计**

`FlushMicrotasksNow`（[`platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489)）插在 begin 与 draw **之间**是整条链最精妙的一处：transientCallbacks 里常常 resolve 一个 `Future`，其 `.then` 需要在本帧内、`drawFrame` 之前跑完（例如动画结束后立刻 `setState`）。若不冲刷，这个 microtask 会拖到下一帧，表现为「动画停一拍才更新」。`SchedulerPhase.midFrameMicrotasks`（`binding.dart:184`）这个枚举值就是为这段窗口命名的——它甚至不是 Dart 代码显式设置的，而是 `handleBeginFrame` 的 `finally`（`:1275`）自然落到的状态。

`_handleBeginFrame` 那层 warm-up 拦截（`:1171-1181`）解决的是「两套帧源撞车」：warm-up 帧由 `Timer` 驱动（[`platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926) 的 `scheduleWarmUpFrame` 用 `Timer.run`），真实帧由平台帧调度器驱动，两者可能在同一 tick 内交错。引擎帧让步给已在进行中的 warm-up 帧（`_rescheduleAfterWarmUpFrame = true`），并在 `_handleDrawFrame`（`:1183`）里用 `addPostFrameCallback` 把引擎帧推迟到 warm-up 的 draw 之后重新 `scheduleFrame`——注意那里显式重置了 `_hasScheduledFrame = false`（`:1196`），因为「取消了一次引擎帧却没经过 `handleBeginFrame`」，标记没被正常清掉。

**常见误解**

- 「transientCallbacks 会按某种优先级**排序**」——**不会，本树没有任何 `sort()`**。`_transientCallbacks` 是字面量 `<int, _FrameCallbackEntry>{}`（`:565`），Dart 里这是 `LinkedHashMap` 语义，遍历顺序 = 插入顺序 = `_nextFrameCallbackId` 单调递增的顺序（`scheduleFrameCallback` 在 `:610` 里 `_nextFrameCallbackId += 1` 后插入）。所以「先注册的先 tick」。作为对照，真正有显式排序的是 `flushCompositingBits`（[`packages/flutter/lib/src/rendering/object.dart:1245`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1245)，按 `depth` 升序）。
- 「`_hasScheduledFrame` 在 `handleDrawFrame` 里清」——在 `handleBeginFrame`（`:1257`）里清。`handleDrawFrame` 结束时只把 `_schedulerPhase` 落回 `idle`（`:1368`）并清 `_currentFrameTimeStamp`（`:1377`）。
- 「idle 断言只是 debug 洁癖」——它是**真正的一致性契约**。FLOW-12 的测试绑定正是靠「自己保证上一个 drawFrame 已结束」才能直接调用 `handleBeginFrame`；嵌套 `pump` 会先炸在这条断言上。
- 「`frame` 与 `frameNumber` 是同一件事」——`handleBeginFrame` 拿到的是 `Duration` 时间戳；`frameNumber` 走的是另一条路：[`hooks.dart:403`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L403) 的 `_updateFrameData(frameNumber)` → `PlatformDispatcher._updateFrameData`（[`platform_dispatcher.dart:1451`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1451)）→ 触发 `onFrameDataChanged`（`:1457`）。`SchedulerBinding` 完全看不到 `frameNumber`。

---

### 3.5 阶段五：build —— 把脏 Element 刷成新的 RenderObject 尺寸

**做什么**

`handleDrawFrame`（[`scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341)）断言当前处于 `midFrameMicrotasks`（`:1342`），结束 `Animate` 时间线段（`:1343`），进入 `SchedulerPhase.persistentCallbacks`（`:1346`），遍历 `_persistentCallbacks`（`:1347`）。

框架装进去的第一个（也是通常唯一一个）持久回调是 `RendererBinding._handlePersistentFrameCallback`（[`packages/flutter/lib/src/rendering/binding.dart:567`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L567)，注册点在 `initInstances` 的 `:62`），它做两件事：`drawFrame()` 与 `_scheduleMouseTrackerUpdate()`。

`WidgetsBinding.drawFrame`（[`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)）**覆盖**了父类 `RendererBinding.drawFrame`（[`rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L701)），三段结构：

1. `buildOwner!.buildScope(rootElement!)`（[`widgets/binding.dart:1617`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1617)）——build 阶段；
2. `super.drawFrame()`（`:1619`）——调回父类，即 layout + compositing bits + paint + composite；
3. `buildOwner!.finalizeTree()`（`:1624`）——清理已 unmount 的 Element。

**关键锚点**

- [`handleDrawFrame @ packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341)
- [`_persistentCallbacks @ packages/flutter/lib/src/scheduler/binding.dart:1347`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1347)
- [`SchedulerPhase.postFrameCallbacks @ packages/flutter/lib/src/scheduler/binding.dart:1352`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1352)
- [`_schedulerPhase = SchedulerPhase.idle @ packages/flutter/lib/src/scheduler/binding.dart:1368`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1368)
- [`RendererBinding.initInstances @ packages/flutter/lib/src/rendering/binding.dart:53`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53)
- [`addPersistentFrameCallback(_handlePersistentFrameCallback) @ packages/flutter/lib/src/rendering/binding.dart:62`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L62)
- [`_handlePersistentFrameCallback @ packages/flutter/lib/src/rendering/binding.dart:567`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L567)
- [`WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)
- [`buildOwner!.buildScope @ packages/flutter/lib/src/widgets/binding.dart:1617`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1617)
- [`super.drawFrame() @ packages/flutter/lib/src/widgets/binding.dart:1619`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1619)
- [`buildOwner!.finalizeTree @ packages/flutter/lib/src/widgets/binding.dart:1624`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1624)
- [`void addPersistentFrameCallback @ packages/flutter/lib/src/scheduler/binding.dart:784`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L784)
- [`void _invokeFrameCallback @ packages/flutter/lib/src/scheduler/binding.dart:1422`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1422)

**为什么这么设计**

`WidgetsBinding` 用**覆盖 + super** 而不是把 build 塞进 `RendererBinding`，是为了让「只有 widgets 层才需要 Element 树」这个事实体现在类型层次上：纯 `rendering` 用户（不引入 widgets）拿到的 `drawFrame` 只有 layout/paint/composite，不会凭空多一个 `BuildOwner`。`finalizeTree` 放在 `super.drawFrame()` **之后**，是因为被 unmount 的 Element 可能还持有需要在本帧绘制的 RenderObject——先画完再拆。

`_invokeFrameCallback`（`:1422`）把每个回调包在 try/catch 里并附带注册时的堆栈（`debugStack`），所以「帧回调里抛异常」不会中断整帧的其余部分，也不会让 `_schedulerPhase` 卡在非 idle。

**常见误解**

- 「`persistentCallbacks` 是一个 `addPersistentFrameCallback` 一个」——是**列表**（`:1347` 用 `List<FrameCallback>.of(...)` 复制后遍历），可以有多个，且**每个都调**。`RendererBinding` 只装了一个，但测试绑定、自定义 binding 会追加。
- 「build 完成后立刻 paint」——中间还夹着 layout、compositing bits 两个必经阶段，且 `finalizeTree` 在 composite 之后。
- 「`drawFrame` 是虚函数，子类重写会替换父类」——是**覆盖 + 显式 `super.drawFrame()`** 的协作式重写。若某个自定义 binding 重写 `drawFrame` 却忘了调 `super`，layout/paint/composite 全部静默消失，表现为「一直白屏但 setState 有反应」。

---

### 3.6 阶段六：layout / compositing bits / paint —— 三段的顺序不可换

**做什么**

`RendererBinding.drawFrame`（[`rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)）的主体只有五行：

- `rootPipelineOwner.flushLayout()`（`:702`）→ [`PipelineOwner.flushLayout @ packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139)
- `rootPipelineOwner.flushCompositingBits()`（`:703`）→ [`PipelineOwner.flushCompositingBits @ packages/flutter/lib/src/rendering/object.dart:1241`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1241)，内部先按 `depth` 升序排序（`:1245`）再逐个 `_updateCompositingBits()`
- `rootPipelineOwner.flushPaint()`（`:704`）→ [`PipelineOwner.flushPaint @ packages/flutter/lib/src/rendering/object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295)
- `if (sendFramesToEngine)`（`:705`，定义在 `:601`）为真时，对每个 `renderViews` 调 `renderView.compositeFrame()`（`:706-708`），并 `flushSemantics()`（`:709`，定义在 [`object.dart:1453`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1453)）；随后 `_firstFrameSent = true`（`:710`）

**关键锚点**

- [`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)
- [`flushLayout @ packages/flutter/lib/src/rendering/binding.dart:702`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L702)
- [`flushCompositingBits @ packages/flutter/lib/src/rendering/binding.dart:703`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L703)
- [`flushPaint @ packages/flutter/lib/src/rendering/binding.dart:704`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L704)
- [`bool get sendFramesToEngine @ packages/flutter/lib/src/rendering/binding.dart:601`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L601)
- [`renderView.compositeFrame() @ packages/flutter/lib/src/rendering/binding.dart:706`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L706)
- [`PipelineOwner.flushLayout @ packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139)
- [`PipelineOwner.flushCompositingBits @ packages/flutter/lib/src/rendering/object.dart:1241`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1241)
- [`_nodesNeedingCompositingBitsUpdate.sort @ packages/flutter/lib/src/rendering/object.dart:1245`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1245)
- [`PipelineOwner.flushPaint @ packages/flutter/lib/src/rendering/object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295)
- [`PipelineOwner.flushSemantics @ packages/flutter/lib/src/rendering/object.dart:1453`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1453)

**为什么这么设计**

三段是**数据依赖链**，不是风格选择：

- layout 产出每个 RenderObject 的 `size` 与 `offset`；paint 时的 `PictureLayer` 边界、裁剪矩形、`needsCompositing` 判定全都依赖它们。所以 layout 必须在 paint 之前。
- compositing bits 夹在中间，是因为「这个 RenderObject 是否需要自己一层 Layer」既依赖 layout 结果（尺寸），又决定 paint 时「就地画进父层」还是「开新层」。`flushCompositingBits` 必须先按 `depth` 排序（`:1245`），因为父节点的 `needsCompositing` 会向下传播——自顶向下才能一趟算完。
- `flushSemantics` 放在 composite 之后，是因为语义树的几何信息来自 paint 阶段的产物。

`sendFramesToEngine`（`:601`）这个门是给「首帧延后」用的：`_firstFrameDeferredCount` 非 0 时不把帧发给引擎，但 build/layout/paint 照跑（结果被缓存，下一帧直接用）。

**常见误解**

- 「`flushPaint` 会真的调用 GPU」——不会。它只把绘制指令录进每个 `PictureLayer` 的 `DisplayList`。真正的 GPU 工作在 raster 线程。
- 「compositing bits 只是优化开关」——它决定**Layer 树的形状**，进而决定 retained rendering（`Layer._engineLayer` 能否复用，[`packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696) 的 `_addToSceneWithRetainedRendering`）能否命中。算错了不是慢，是画面错。
- 「三段可以合并成一次遍历」——不行，是三次独立遍历三个不同的脏列表（`_nodesNeedingLayout` / `_nodesNeedingCompositingBitsUpdate` / `_nodesNeedingPaint`），且中间会新增脏节点。

---

### 3.7 阶段七：composite —— Scene 是怎么被「编」出来的

**做什么**

`RenderView.compositeFrame`（[`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352)）是框架侧最后一站：

- `FlutterTimeline.startSync('COMPOSITING')`（[`packages/flutter/lib/src/rendering/view.dart:354`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L354)）；
- 断言 `hasConfiguration` / `_rootTransform != null` / `layer != null`；
- `final ui.SceneBuilder builder = RendererBinding.instance.createSceneBuilder();`（[`rendering/binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381) 的 `ui.SceneBuilder() `）；
- `final ui.Scene scene = layer!.buildScene(builder);`（[`view.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L361)）；
- `_view.render(scene, size: configuration.toPhysicalSize(size));`（`:366`）；
- `scene.dispose();`（`:367`）。

`ContainerLayer.buildScene`（[`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117)）四步：`updateSubtreeNeedsAddToScene()`（`:1118`）→ `addToScene(builder)`（`:1119`）→ 触发 composition callbacks → `_needsAddToScene = false`（`:1124`）→ `final ui.Scene scene = builder.build();`（`:1127`）。

retained 的分叉点在 `_addToSceneWithRetainedRendering`（[`layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696)）：`if (!_needsAddToScene && _engineLayer != null) { builder.addRetained(_engineLayer!); return; }`（`:706-709`）——**整个子树被一条 `addRetained` 顶替**，Dart 侧不再逐层遍历。否则走 `addToScene(builder)`。

`builder.build()` 在 dart:ui 侧是 `Scene build() { final Scene scene = _NativeScene._(); _build(scene); return scene; }`（[`engine/src/flutter/lib/ui/compositing.dart:1073-1077`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073-L1077)），`_build` 是 `@Native ... symbol: 'SceneBuilder::build'`（`:1079`）。C++ 侧 `SceneBuilder::build`（[`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)）做 `Scene::create(scene_handle, std::move(layer_stack_[0]))` 并清空栈。

**关键锚点**

- [`RenderView.compositeFrame @ packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352)
- [`layer!.buildScene(builder) @ packages/flutter/lib/src/rendering/view.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L361)
- [`_view.render(scene, ...) @ packages/flutter/lib/src/rendering/view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366)
- [`RenderView.prepareInitialFrame @ packages/flutter/lib/src/rendering/view.dart:255`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L255)
- [`ui.SceneBuilder createSceneBuilder @ packages/flutter/lib/src/rendering/binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381)
- [`ContainerLayer.buildScene @ packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117)
- [`builder.build() @ packages/flutter/lib/src/rendering/layer.dart:1127`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1127)
- [`_addToSceneWithRetainedRendering @ packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696)
- [`builder.addRetained(_engineLayer!) @ packages/flutter/lib/src/rendering/layer.dart:708`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L708)
- [`ui.EngineLayer? get engineLayer @ packages/flutter/lib/src/rendering/layer.dart:440`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L440)
- [`SceneBuilder.build @ engine/src/flutter/lib/ui/compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073)
- [`@Native 'SceneBuilder::build' @ engine/src/flutter/lib/ui/compositing.dart:1079`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1079)
- [`void SceneBuilder::build @ engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)
- [`void SceneBuilder::addRetained @ engine/src/flutter/lib/ui/compositing/scene_builder.cc:228`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L228)
- [`void Scene::create @ engine/src/flutter/lib/ui/compositing/scene.cc:27`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L27)

**为什么这么设计**

`SceneBuilder` 是**流式 push/pop 协议**而不是一次性传一棵树：Dart 侧 `OffsetLayer.addToScene`（[`layer.dart:1497`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1497)）之类每次 `builder.pushOffset(...)` / `builder.pop()`，C++ 侧对应 `PushLayer`/`PopLayer`，`layer_stack_[0]` 始终是根（`scene_builder.cc` 的 `PopLayer` 明确「永不弹出根层」）。这样 Dart 侧不需要持有任何 C++ 对象树，只需要按深度优先顺序发指令——**降低了两侧的生命周期耦合**。

`addRetained` 是这套协议的保留字：它让「上一帧已经建好的 C++ 子树」（`EngineLayer`，[`engine/src/flutter/lib/ui/painting/engine_layer.h:15`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L15)，内部持 `std::shared_ptr<flutter::ContainerLayer>`，`Layer()` 访问器在 `:30`）被原样塞回新 Scene。**这是 Flutter 在滚动列表里能做到 60/120fps 的根本原因**——未变化的部分一次 DFS 都不用走。

**常见误解**

- 「`buildScene` 会 build Widget」——完全不会，它只做层树的序列化。Widget build 早在 3.5 阶段做完。
- 「`scene.dispose()` 会释放 C++ 的层树」——它只 `layer_tree_root_layer_.reset()`（[`scene.cc:44`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L44)）与 `ClearDartWrapper()`，也就是**减一次 `shared_ptr` 引用计数**。真正的 `LayerTree` 由 `takeLayerTree` 新建并持有自己那份 `shared_ptr`（[`scene.cc:131`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L131) 的 `std::make_unique<LayerTree>(layer_tree_root_layer_, ...)`）。
- 「retained rendering 会漏掉变化」——`_needsAddToScene` 的清除时机被刻意放在 `addToScene` **之后**（[`layer.dart:1124`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1124) 的注释），因为子层的 `addToScene` 可能把父层重新标脏。放前面会导致「脏了却没重画」的偶发花屏。

---

### 3.8 阶段八：Dart → C++ —— `FlutterView.render` 那一次跨越

**做什么**

`FlutterView.render`（[`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)）只有五行，但它是整个「框架 → 引擎」的唯一收口：

```dart
void render(Scene scene, {Size? size}) {
  _render(
    viewId,
    scene as _NativeScene,
    size?.width ?? physicalSize.width,
    size?.height ?? physicalSize.height,
  );
}
```

`_render` 是 `@Native<Void Function(Int64, Pointer<Void>, Double, Double)>(symbol: 'PlatformConfigurationNativeApi::Render')`（`:388-389`）。C++ 侧 `PlatformConfigurationNativeApi::Render`（[`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559)）先 `UIDartState::ThrowIfUIOperationsProhibited()`（`:563`），再 `client()->Render(view_id, scene, width, height)`（`:564`）——这里的 `client()` 是 `PlatformConfigurationClient`，实现者是 `RuntimeController`。

`RuntimeController::Render`（[`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422)）做三件事：用 `GetMetrics(view_id)` 查 `device_pixel_ratio`（查不到就直接 return，`:426-428`）、`client_.Render(view_id, scene->takeLayerTree(width, height), metrics->device_pixel_ratio)`（`:431`）、把 `view_id` 记进 `rendered_views_during_frame_` 并 `CheckIfAllViewsRendered()`（`:432-433`）。

`Engine::Render`（[`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）是**最后一道 sanity check**：`if (!layer_tree) return;`（`:525`）、`if (layer_tree->frame_size().IsEmpty() || device_pixel_ratio <= 0.0f) return;`（`:530`），然后 `animator_->Render(view_id, std::move(layer_tree), device_pixel_ratio)`（`:534`）。

`Animator::Render`（[`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）：

- `has_rendered_ = true`（`:217`）；
- 若当前**没有** `frame_timings_recorder_`（即这是 warm-up 帧或框架直接 render），造一个 placeholder recorder，把 `Now()` 同时填进 `RecordVsync`（`:224`）与 `RecordBuildStart`（`:225`）；
- trace `Animator::Render`（`:228`）；
- `layer_trees_tasks_.try_emplace(view_id, std::make_unique<LayerTreeTask>(...))`（`:234`）——**`try_emplace` 意味着同一 view 的重复 `render` 被静默忽略**（注释在 `:232-233`）。

**关键锚点**

- [`void FlutterView.render @ engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)
- [`@Native 'PlatformConfigurationNativeApi::Render' @ engine/src/flutter/lib/ui/window.dart:388`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L388)
- [`external static void _render @ engine/src/flutter/lib/ui/window.dart:391`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L391)
- [`PlatformConfigurationNativeApi::Render @ engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559)
- [`UIDartState::ThrowIfUIOperationsProhibited @ engine/src/flutter/lib/ui/window/platform_configuration.cc:563`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L563)
- [`client()->Render @ engine/src/flutter/lib/ui/window/platform_configuration.cc:564`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L564)
- [`virtual void Render (PlatformConfigurationClient) @ engine/src/flutter/lib/ui/window/platform_configuration.h:93`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L93)
- [`RuntimeController::Render @ engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422)
- [`scene->takeLayerTree @ engine/src/flutter/runtime/runtime_controller.cc:431`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L431)
- [`RuntimeController::CheckIfAllViewsRendered @ engine/src/flutter/runtime/runtime_controller.cc:441`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L441)
- [`Engine::Render @ engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)
- [`animator_->Render @ engine/src/flutter/shell/common/engine.cc:534`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L534)
- [`Animator::Render @ engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)
- [`has_rendered_ = true @ engine/src/flutter/shell/common/animator.cc:217`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L217)
- [`RecordVsync(placeholder_time, placeholder_time) @ engine/src/flutter/shell/common/animator.cc:224`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L224)
- [`layer_trees_tasks_.try_emplace @ engine/src/flutter/shell/common/animator.cc:234`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L234)
- [`virtual void Render (RuntimeDelegate) @ engine/src/flutter/runtime/runtime_delegate.h:31`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L31)
- [`Scene::takeLayerTree @ engine/src/flutter/lib/ui/compositing/scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121)
- [`Scene::BuildLayerTree @ engine/src/flutter/lib/ui/compositing/scene.cc:126`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L126)
- [`std::shared_ptr<Layer> layer_tree_root_layer_ @ engine/src/flutter/lib/ui/compositing/scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)

**为什么这么设计**

这条链有**四个转发层**（NativeApi → PlatformConfigurationClient → RuntimeController → RuntimeDelegate → Engine → Animator），看似冗余，实则每一层都在负责一件不同的事：

- `PlatformConfigurationNativeApi::Render`：**Dart 边界守卫**（禁止非 UI isolate 调用）；
- `PlatformConfigurationClient::Render`：**视图级语义**（`view_id` + metrics 查表）；
- `RuntimeController::Render`：**Scene → LayerTree 的类型转换**（`takeLayerTree`）与多视图聚齐判定（`CheckIfAllViewsRendered`）；
- `RuntimeDelegate::Render`：**引擎内部接口**，屏蔽 RuntimeController 的存在；
- `Animator::Render`：**帧归属**（`try_emplace` 去重、warm-up 的 recorder 补建）。

把「Scene 变 LayerTree」放在 `RuntimeController` 而不是 `Animator`，是因为这个转换需要 `view_id` 对应的 `device_pixel_ratio`，而 metrics 归 `PlatformConfiguration` 管——放在 `RuntimeController` 是唯一能在同一处拿到两样东西的地方。

**常见误解**

- 「契约里的 `Shell::OnPlatformViewRender`」——**本树不存在这个符号**（`engine/src/flutter` 全仓 0 命中）。`OnPlatformView*` 系列只有 `OnPlatformViewScheduleFrame`（[`shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208)）、`OnPlatformViewSetNextFrameCallback`（[`shell.cc:1456`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1456)）、`OnPlatformViewSetViewportMetrics`、`OnPlatformViewCreated/Destroyed` 等**平台视图生命周期**回调；`Render` 根本不在 `PlatformView::Delegate` 上，而在 `PlatformConfigurationClient` 与 `RuntimeDelegate` 上。详见 §6 与 open_questions 第 1 条。
- 「`render` 会触发一次 draw」——不会，它只把 LayerTree 放进 `layer_trees_tasks_`（一个 `unordered_map`）。真正的 draw 在 `Animator::EndFrame` 提交管线之后。
- 「warm-up 帧和真帧的 `render` 走不同代码」——**同一条代码**。区别只在 `frame_timings_recorder_` 是否为空：真帧在 `BeginFrame`（`:91`）已经装好，warm-up 帧在 `:223-226` 现造一个 placeholder。
- 「多视图会 render 多次、产生多个 LayerTree」——会，`layer_trees_tasks_` 是 `unordered_map<int64_t, std::unique_ptr<LayerTreeTask>>`（[`animator.h:122-123`](../../../flutter/engine/src/flutter/shell/common/animator.h#L122-L123)），按 `view_id` 索引；`FrameItem` 里装的是 `std::vector<std::unique_ptr<LayerTreeTask>>`（[`rasterizer.h:90`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L90)）。

---

### 3.9 阶段九：EndFrame —— 跨线程交接的确切位置

**做什么**

`Animator::EndFrame`（[`animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141)）是 `BeginFrame` 的配对：

- 若 `frame_timings_recorder_ == nullptr` 直接 return（`:142-146`，说明 `OnAllViewsRendered` 已经提前调过一次，[`animator.cc:308`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L308)）；
- 若 `!layer_trees_tasks_.empty()`（即本帧确实有 `Render`）：
  - `RecordBuildEnd(Now())`（`:151`）——**build 的终点在这里**；
  - 取 `build_start_time` 与 `GetVsyncTargetTime()` 通知 delegate（`:153-156`）；
  - 把 map 里的 `LayerTreeTask` 摊平成 `std::vector<std::unique_ptr<LayerTreeTask>>`（`:160-164`）；
  - `producer_continuation_.Complete(std::make_unique<FrameItem>(std::move(layer_tree_task_list), std::move(frame_timings_recorder_)))`（`:165`）——**这就是交接点**；
  - `if (result.is_first_item) delegate_.OnAnimatorDraw(layer_tree_pipeline_)`（`:174-175`）——**只有管线里第一个元素才唤醒 raster**；否则 raster 正在忙，等它 `Consume` 完下一个自然会出现；
  - `delegate_.OnAnimatorFrameBuilt(...)`（`:179`）；
- `frame_timings_recorder_ = nullptr;`（`:182`）；
- 若空闲，投递一个延迟任务做 GC 提示（`:186-205`，trace 名 `BeginFrame idle callback`）。

`Shell::OnAnimatorDraw`（[`shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)）在 UI 线程被调，然后 `task_runners_.GetRasterTaskRunner()->PostTask(...)`（`:1535`），闭包里 `rasterizer->Draw(pipeline)`（`:1544`）。

**关键锚点**

- [`Animator::EndFrame @ engine/src/flutter/shell/common/animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141)
- [`RecordBuildEnd(build_end_time) @ engine/src/flutter/shell/common/animator.cc:151`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L151)
- [`producer_continuation_.Complete @ engine/src/flutter/shell/common/animator.cc:165`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L165)
- [`if (result.is_first_item) @ engine/src/flutter/shell/common/animator.cc:174`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L174)
- [`delegate_.OnAnimatorDraw @ engine/src/flutter/shell/common/animator.cc:175`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L175)
- [`delegate_.OnAnimatorFrameBuilt @ engine/src/flutter/shell/common/animator.cc:179`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L179)
- [`Animator::OnAllViewsRendered @ engine/src/flutter/shell/common/animator.cc:308`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L308)
- [`Shell::OnAnimatorDraw @ engine/src/flutter/shell/common/shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)
- [`rasterizer->Draw(pipeline) @ engine/src/flutter/shell/common/shell.cc:1544`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1544)
- [`Shell::OnAnimatorDrawLastLayerTrees @ engine/src/flutter/shell/common/shell.cc:1570`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1570)
- [`using ResourcePtr = std::unique_ptr<Resource> @ engine/src/flutter/shell/common/pipeline.h:67`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L67)
- [`bool is_first_item @ engine/src/flutter/shell/common/pipeline.h:228`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L228)
- [`struct FrameItem @ engine/src/flutter/shell/common/rasterizer.h:90`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L90)
- [`using FramePipeline = Pipeline<FrameItem> @ engine/src/flutter/shell/common/rasterizer.h:99`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L99)
- [`struct LayerTreeTask @ engine/src/flutter/flow/layers/layer_tree.h:72`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L72)
- [`std::shared_ptr<Layer> root_layer_ @ engine/src/flutter/flow/layers/layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)

**为什么这么设计**

`is_first_item`（[`pipeline.h:228`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L228) 的 `queue_.empty()`）这个判断是**避免「唤醒风暴」**：如果每次 `Complete` 都 `PostTask` 一次 `Draw`，管线里积压 2 帧时会连续投递 2 个 draw 任务，raster 线程会在两次 `Consume` 之间空转。只唤醒第一项、让 `Draw` 结尾自己检查 `MoreAvailable` 再 `PostTask`（[`rasterizer.cc:324`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L324)），形成自我驱动的消费循环。

交接的**所有权语义**是这段代码的灵魂：`FrameItem` 里是 `std::vector<std::unique_ptr<LayerTreeTask>>`，每个 `LayerTreeTask` 里是 `std::unique_ptr<LayerTree>`——**整条路径全是 `unique_ptr`**，所以「同一棵层树不可能被两个线程同时持有」。而 `LayerTree` 内部的 `root_layer_` 是 `std::shared_ptr<Layer>`（[`layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)），所以「同一批 `flow::Layer` 节点可以被 Dart 侧的 retained 引用与 raster 侧共享」。

**常见误解**

- **「layer tree 是拷贝还是共享？」** —— 两者都不是简单的那个答案：**树的容器是 `unique_ptr` 独占转移，树的节点是 `shared_ptr` 共享**。`Scene::BuildLayerTree`（[`scene.cc:131`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L131)）把 `layer_tree_root_layer_`（`shared_ptr`，[`scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)）**拷贝一份引用**塞进新 `LayerTree`；Dart 侧 `scene.dispose()` 只减自己那一份。因此 raster 线程读的是与 Dart 侧共享的 `flow::Layer` 节点，但**不会**读到被并发修改的节点——因为 Dart 侧改层树只发生在 UI 线程，且 `_needsAddToScene` 机制保证「交给引擎的子树在下一帧重建前不再被改」。
- 「`EndFrame` 会把帧推给 raster 线程」——不直接推。它推的是**管线里的槽位**；`OnAnimatorDraw` 才做 `PostTask`，且只在 `is_first_item` 时。
- 「一帧里可以 render 多次多个视图，所以 EndFrame 会被调多次」——`EndFrame` 在 `BeginFrame` 之后同步调一次（`AwaitVSync` 的 lambda 里 `self->BeginFrame(...)` 紧跟 `self->EndFrame()`），或由 `OnAllViewsRendered`（`:308`）提前调一次。`frame_timings_recorder_ == nullptr` 的守卫（`:142`）就是为了容忍第二次调用。

---

### 3.10 阶段十：raster 线程 —— Consume、AcquireFrame、Preroll + Paint

**做什么**

`Rasterizer::Draw`（[`rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)）在 **raster 线程**执行：

- 若线程被 merge 且当前不在 raster 线程，`return DrawStatus::kYielded`（`:277-281`）；
- `FML_DCHECK(...RunsTasksOnCurrentThread())`；
- 构造 `FramePipeline::Consumer` lambda（`:286-291`），内部调 `DoDraw(std::move(item->frame_timings_recorder), std::move(item->layer_tree_tasks))`；
- `pipeline->Consume(consumer)`（`:293`，定义在 [`pipeline.h:183`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L183)）；空则 `DrawStatus::kPipelineEmpty`（`:294-296`）；
- `ShouldResubmitFrame` 为真时用 `ProduceIfEmpty()` 把重试项塞回队首（[`rasterizer.cc:300-311`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L300-L311)）；
- `MoreAvailable` 时再 `PostTask(Draw)`（`:324`）。

`DoDraw`（`:536`）：trace `Rasterizer::DoDraw`（`:539`）、`AssertInState(kBuildEnd)`（`:545`，**这是跨线程状态机的硬校验**）、`tasks.empty()` / `!surface_` 短路、`DrawToSurfaces`（`:557`）、`OnFrameRasterized(GetRecordedTime())`（`:579`）、最后算 `SceneDisplayLag`（`:581-610`，非 Fuchsia）。

`DrawToSurfaces`（`:644`）：trace（`:647`）、`AssertInState(kBuildEnd)`、按 `surface_->AllowsDrawingWhenGpuDisabled()` 分叉，GPU 不可用时只记 `RecordRasterStart`（`:662`）+`RecordRasterEnd`（`:663`）并置 `kGpuUnavailable`；可用时 `DrawToSurfacesUnsafe`（`:675`）。

`DrawToSurfacesUnsafe`（`:675`）：
- `compositor_context_->ui_time().SetLapTime(GetBuildDuration())`（`:679`）——把 UI 线程耗时喂给 raster 侧的 lap time，供 raster cache 做「本帧够不够快」的决策；
- 第一趟遍历，`ShouldDiscardLayerTree`（[`shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979)，按 `ExpectedFrameConstraints` 校验尺寸）剔除过期层树（`:683-695`）；
- 算 `presentation_time`（`:706-714`，仅当 vsync target 在未来）；
- `RecordRasterStart(Now())`（`:718`）；
- 第二趟遍历，每个 view 调 `DrawToSurfaceUnsafe`（调用点 `:727`，定义 `:765`），失败/重试分流（`kRetry` 进 `resubmitted_tasks`，`:733-739`）；
- `RecordRasterEnd(&raster_cache())`（`:743`）——**raster 的终点**；
- `FireNextFrameCallbackIfPresent()`（`:746`）。

`DrawToSurfaceUnsafe`（`:765`）：
- 必要时 `external_view_embedder_->PrepareFlutterView(...)` 与 `GetRootCanvas()`；
- `auto frame = surface_->AcquireFrame(layer_tree.frame_size());`（`:784`，接口在 [`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)），`nullptr` → `DrawSurfaceStatus::kFailed`；
- `compositor_context_->AcquireFrame(...)` 拿 `ScopedFrame`（`:797`）；
- `FrameDamage` 组装（`:823`，partial repaint 时用 `GetLastLayerTree(view_id)`，`:826`）；
- `compositor_frame->Raster(layer_tree, ignore_raster_cache, damage.get())`（`:840`）；
- `submit_info.presentation_time` 与 damage 装填，`frame->set_submit_info(submit_info)`；
- `frame->Submit()`（`:864`）或交给 `external_view_embedder_->SubmitFlutterView`。

`CompositorContext::ScopedFrame::Raster`（[`engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114)）：trace（`:118`）→ `layer_tree.Preroll(*this, ignore_raster_cache, clip_rect ? *clip_rect : kGiantRect)`（`:132`，实现 [`engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28)，内部 `root_layer_->Preroll(&context)` 在 `:61`）→ `PostPrerollAction` 可能返回 `kResubmit`/`kSkipAndRetry`（`:141-146`）→ 按 `aiks_context_` 分派：真走 `PaintLayerTreeImpeller`（`:149`），假走 `PaintLayerTreeSkia`（`:151`）。两者最终都 `layer_tree.Paint(*this, ignore_raster_cache)`（[`layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96)）。

**关键锚点**

- [`Rasterizer::Draw @ engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)
- [`pipeline->Consume @ engine/src/flutter/shell/common/rasterizer.cc:293`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L293)
- [`PipelineConsumeResult Consume @ engine/src/flutter/shell/common/pipeline.h:183`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L183)
- [`Rasterizer::DoDraw @ engine/src/flutter/shell/common/rasterizer.cc:536`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L536)
- [`AssertInState(kBuildEnd) @ engine/src/flutter/shell/common/rasterizer.cc:545`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L545)
- [`delegate_.OnFrameRasterized @ engine/src/flutter/shell/common/rasterizer.cc:579`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L579)
- [`SceneDisplayLag @ engine/src/flutter/shell/common/rasterizer.cc:602`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L602)
- [`Rasterizer::DrawToSurfaces @ engine/src/flutter/shell/common/rasterizer.cc:644`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L644)
- [`Rasterizer::DrawToSurfacesUnsafe @ engine/src/flutter/shell/common/rasterizer.cc:675`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L675)
- [`presentation_time @ engine/src/flutter/shell/common/rasterizer.cc:706`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L706)
- [`RecordRasterStart(Now()) @ engine/src/flutter/shell/common/rasterizer.cc:718`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L718)
- [`RecordRasterEnd @ engine/src/flutter/shell/common/rasterizer.cc:743`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L743)
- [`FireNextFrameCallbackIfPresent @ engine/src/flutter/shell/common/rasterizer.cc:746`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L746)
- [`Rasterizer::DrawToSurfaceUnsafe @ engine/src/flutter/shell/common/rasterizer.cc:765`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L765)
- [`surface_->AcquireFrame @ engine/src/flutter/shell/common/rasterizer.cc:784`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L784)
- [`compositor_frame->Raster @ engine/src/flutter/shell/common/rasterizer.cc:840`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L840)
- [`frame->Submit() @ engine/src/flutter/shell/common/rasterizer.cc:864`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L864)
- [`Surface::AcquireFrame @ engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)
- [`CompositorContext::ScopedFrame::Raster @ engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114)
- [`layer_tree.Preroll @ engine/src/flutter/flow/compositor_context.cc:132`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L132)
- [`PaintLayerTreeImpeller @ engine/src/flutter/flow/compositor_context.cc:183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L183)
- [`PaintLayerTreeSkia @ engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157)
- [`LayerTree::Preroll @ engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28)
- [`root_layer_->Preroll @ engine/src/flutter/flow/layers/layer_tree.cc:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L61)
- [`LayerTree::Paint @ engine/src/flutter/flow/layers/layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96)
- [`virtual void Preroll @ engine/src/flutter/flow/layers/layer.h:155`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L155)
- [`Shell::ShouldDiscardLayerTree @ engine/src/flutter/shell/common/shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979)
- [`Rasterizer::GetLastLayerTree @ engine/src/flutter/shell/common/rasterizer.cc:236`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L236)

**为什么这么设计**

`Preroll` 与 `Paint` 分离是**两趟遍历**的经典形态：Preroll 自底向上计算 `paint_bounds`、决定哪些子树需要 raster cache（`LayerTree::TryToRasterCache`）、算出 `context.surface_needs_readback`；Paint 才真正下发绘制指令。之所以不能合成一趟，是因为「某个子层是否被裁剪掉」取决于父层最终算出的边界，而这个边界只有整棵子树 Preroll 完才知道。

`ShouldDiscardLayerTree`（[`shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979)）在 raster 侧而不是 UI 侧检查尺寸，是因为**窗口尺寸可能在一帧内变化**：UI 线程按旧尺寸建好的层树，到达 raster 时窗口已 resize，直接画会错位。丢弃并等下一帧，比画错再纠正便宜。

`kRetry` / `kResubmit` 这套状态机解决的是**平台视图与 raster 线程合并**（Android 上 `FlutterImageView` 切换）时的时序问题：surface 可能中途失效，需要整帧重提。`ShouldResubmitFrame` 与 `ProduceIfEmpty()`（[`rasterizer.cc:300`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L300)）把重试项**插回队首**而不是队尾，保证重试帧不会被新帧饿死。

**常见误解**

- 「raster 线程会重新 layout」——绝不会。raster 线程只读 LayerTree，任何 layout 相关的脏都必须在 UI 线程的 `flushLayout` 阶段解决。
- 「`AcquireFrame` 会阻塞等 vsync」——不会。它只向宿主要一块可绘 buffer（[`GPUSurfaceGLSkia::AcquireFrame @ engine/src/flutter/shell/gpu/gpu_surface_gl_skia.cc:213`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_skia.cc#L213) 等）；等 vsync 是「presentation time」的事，由 `SubmitInfo.presentation_time`（[`rasterizer.cc:706-714`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L706-L714)）交给宿主去对齐。
- 「Impeller 与 Skia 是两套完全不同的代码」——在 `ScopedFrame::Raster` 这一层只差一次 `if (aiks_context_)`（`:148`）。`Preroll`、`LayerTree::Paint`、`SurfaceFrame` 完全共用。
- 「一帧只画一个 LayerTree」——`FrameItem` 里是 vector（[`rasterizer.h:90`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L90)），多视图场景下 `DrawToSurfacesUnsafe` 会对每个 task 调一次 `DrawToSurfaceUnsafe`（`:722-725`）。

---

### 3.11 阶段十一：上屏 —— `SurfaceFrame::Submit` 与它的回调契约

**做什么**

`SurfaceFrame` 是「一块可绘表面 + 一次提交」的抽象（`engine/src/flutter/flow/surface_frame.h`）。`Submit`（[`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)）：

```cpp
bool SurfaceFrame::Submit() {
  TRACE_EVENT0("flutter", "SurfaceFrame::Submit");
  if (!encoded_ && !Encode()) return false;
  if (submitted_) return false;
  submitted_ = PerformSubmit();
  return submitted_;
}
```

- `Encode()`（`:52`）→ `PerformEncode()`，把 `DisplayList` 编码成后端可提交的形式；`dl_builder_` 走 `BuildDisplayList()`；
- `submitted_` 是幂等标记（`:70-72`）；
- `PerformSubmit()`（`:102`）调 `submit_callback_(*this)`——**真正的上屏动作在 embedder 注册的回调里**，`SurfaceFrame` 自己不知道 GL/Vulkan/Metal。

`AcquireFrame` 是纯虚（[`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)），每个后端实现（`GPUSurfaceGLSkia::AcquireFrame` 等）。`SubmitInfo`（[`surface_frame.h:71`](../../../flutter/engine/src/flutter/flow/surface_frame.h#L71)）承载 `presentation_time` 与 damage 信息。

**关键锚点**

- [`Surface::AcquireFrame @ engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)
- [`SurfaceFrame::Encode @ engine/src/flutter/flow/surface_frame.cc:52`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L52)
- [`SurfaceFrame::Submit @ engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)
- [`TRACE_EVENT0("flutter", "SurfaceFrame::Submit") @ engine/src/flutter/flow/surface_frame.cc:64`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L64)
- [`submitted_ = PerformSubmit() @ engine/src/flutter/flow/surface_frame.cc:73`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L73)
- [`SurfaceFrame::PerformSubmit @ engine/src/flutter/flow/surface_frame.cc:102`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L102)
- [`struct SubmitInfo @ engine/src/flutter/flow/surface_frame.h:71`](../../../flutter/engine/src/flutter/flow/surface_frame.h#L71)
- [`GPUSurfaceGLSkia::AcquireFrame @ engine/src/flutter/shell/gpu/gpu_surface_gl_skia.cc:213`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_skia.cc#L213)

**为什么这么设计**

把「画」（`Raster`）与「提交」（`Submit`）分开，让 `CompositorContext` 完全不依赖后端：同一个 `ScopedFrame` 可以画到 Skia 的 `SkSurface`，也可以画到 Impeller 的 `DisplayList`，最后统一走 `Submit`。`Encoded`/`Submitted` 两个懒标记让它支持「先 Encode 后 Submit」与「重复 Submit 幂等」两种用法（后者对重试路径很关键：`kRetry` 时同一帧可能被 `Submit` 两次）。

**常见误解**

- 「`Submit` 会阻塞到 GPU 画完」——不会。它只是把 client buffer 交给平台/swapchain，真正 present 由宿主的 vsync 驱动。
- 「`Submit` 返回 true 就代表上屏了」——只代表**提交成功**。合成器可能之后丢帧、窗口可能不可见。上屏与否只有宿主知道。
- 「`SurfaceFrame` 的 `TRACE_EVENT0` 名字是 `SurfaceFrame::Submit`」——是，而 `Encode` 的是 `SurfaceFrame::Encode`（`:53`），两者独立计时，便于区分「编码慢」与「提交慢」。

---

### 3.12 阶段十二：帧时间与统计 —— 掉帧到底发生在哪一段

**做什么**

`FrameTimingsRecorder`（[`engine/src/flutter/flow/frame_timings.h:30`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L30)）是一个**六状态线性状态机**（`enum class State`，`:35`）：`kUninitialized → kVsync → kBuildStart → kBuildEnd → kRasterStart → kRasterEnd`。每次 `Record*` 都校验前驱状态（[`frame_timings.cc:154`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L154) 起的 `*Impl`，如 `RecordVsyncImpl` 要求 `state_ == kUninitialized`，`RecordBuildStartImpl` 要求 `kVsync`）。

五个采集点与归属：

| 采集点 | 代码位置 | 线程 | 时间含义 |
|---|---|---|---|
| `RecordVsync` | [`frame_timings.cc:129`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L129)（调用 [`vsync_waiter.cc:94`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L94)） | UI（PostTask 后） | 操作系统给出 vsync 信号的时刻 |
| `RecordBuildStart` | `frame_timings.cc` 的 `:136`（调用 [`animator.cc:92`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L92)） | UI | 引擎开始允许构建 |
| `RecordBuildEnd` | [`frame_timings.cc:142`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L142)（调用 [`animator.cc:151`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L151)） | UI | 框架交出 LayerTree、管线提交完成 |
| `RecordRasterStart` | [`frame_timings.cc:148`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L148)（调用 [`rasterizer.cc:718`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L718)） | raster | 拿到 surface、准备 draw |
| `RecordRasterEnd` | [`frame_timings.cc:204`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L204)（调用 [`rasterizer.cc:743`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L743)） | raster | 所有 view 画完并提交 |

`RecordRasterEnd` 里把五个时间点灌进 `FrameTiming`（[`frame_timings.cc:217-224`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L217-L224) 的 `timing_.Set(...)`），并附带 raster cache 统计与 `frame_number`。

Dart 侧三个区间（`engine/src/flutter/lib/ui/platform_dispatcher.dart`）：`buildDuration = buildFinish - buildStart`（`:2279`）、`rasterDuration = rasterFinish - rasterStart`（`:2286`）、`vsyncOverhead = buildStart - vsyncStart`（`:2291`）。`enum FramePhase` 在 `:2146`，`class FrameTiming` 在 `:2209`。

上报路径：`Shell::OnFrameRasterized`（[`shell.cc:1887`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1887)，**raster 线程**）把时间戳摊平进 `unreported_timings_`，`if (!first_frame_rasterized_ || UnreportedFramesCount() >= 100)`（`:1927`）才 `ReportTimings()`（`:1867`）——**批量、最多攒 100 帧**，然后 `PostTask` 到 UI 线程 `engine->ReportTimings(timings)`。`Engine::ReportTimings` → `RuntimeController::ReportTimings`（[`runtime_controller.cc:310`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L310)）→ `PlatformConfiguration::ReportTimings`（[`platform_configuration.cc:494`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L494)）→ `DartInvoke(report_timings_)` → `PlatformDispatcher._reportTimings`（[`platform_dispatcher.dart:660`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L660)）→ `_invoke1(onReportTimings, ...)`（`:666`）→ `SchedulerBinding._executeTimingsCallbacks`（[`scheduler/binding.dart:342`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L342)）。

**关键锚点**

- [`class FrameTimingsRecorder @ engine/src/flutter/flow/frame_timings.h:30`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L30)
- [`enum class State @ engine/src/flutter/flow/frame_timings.h:35`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L35)
- [`void RecordVsync @ engine/src/flutter/flow/frame_timings.h:91`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L91)
- [`void AssertInState @ engine/src/flutter/flow/frame_timings.h:127`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L127)
- [`FrameTimingsRecorder::RecordVsync @ engine/src/flutter/flow/frame_timings.cc:129`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L129)
- [`FrameTimingsRecorder::RecordBuildEnd @ engine/src/flutter/flow/frame_timings.cc:142`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L142)
- [`FrameTimingsRecorder::RecordRasterStart @ engine/src/flutter/flow/frame_timings.cc:148`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L148)
- [`FrameTimingsRecorder::RecordRasterEnd @ engine/src/flutter/flow/frame_timings.cc:204`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L204)
- [`FrameTimingsRecorder::CloneUntil @ engine/src/flutter/flow/frame_timings.cc:241`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L241)
- [`FrameTimingsRecorder::AssertInState @ engine/src/flutter/flow/frame_timings.cc:286`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L286)
- [`frame_number_gen_ @ engine/src/flutter/flow/frame_timings.cc:41`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L41)
- [`Shell::OnFrameRasterized @ engine/src/flutter/shell/common/shell.cc:1887`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1887)
- [`Shell::ReportTimings @ engine/src/flutter/shell/common/shell.cc:1867`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1867)
- [`UnreportedFramesCount @ engine/src/flutter/shell/common/shell.cc:1927`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1927)
- [`Shell::GetFrameBudget @ engine/src/flutter/shell/common/shell.cc:1955`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1955)
- [`RuntimeController::ReportTimings @ engine/src/flutter/runtime/runtime_controller.cc:310`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L310)
- [`PlatformConfiguration::ReportTimings @ engine/src/flutter/lib/ui/window/platform_configuration.cc:494`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L494)
- [`PlatformDispatcher._reportTimings @ engine/src/flutter/lib/ui/platform_dispatcher.dart:660`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L660)
- [`enum FramePhase @ engine/src/flutter/lib/ui/platform_dispatcher.dart:2146`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2146)
- [`class FrameTiming @ engine/src/flutter/lib/ui/platform_dispatcher.dart:2209`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2209)
- [`Duration get buildDuration @ engine/src/flutter/lib/ui/platform_dispatcher.dart:2279`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2279)
- [`Duration get rasterDuration @ engine/src/flutter/lib/ui/platform_dispatcher.dart:2286`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2286)
- [`Duration get vsyncOverhead @ engine/src/flutter/lib/ui/platform_dispatcher.dart:2291`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2291)
- [`SchedulerBinding._executeTimingsCallbacks @ packages/flutter/lib/src/scheduler/binding.dart:342`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L342)
- [`_profileFramePostEvent @ packages/flutter/lib/src/scheduler/binding.dart:1381`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1381)

**为什么这么设计**

**三个区间正好对应三个「可能超时的地方」**，这是回答「掉帧是哪一段超时」的依据：

1. **`vsyncOverhead`（vsync → buildStart）超时** = UI 线程被上一帧的 build/draw、或平台消息、或 Dart 的其它任务占满，`Animator::BeginFrame` 虽然被调度了但迟迟轮不到执行。这是「UI 线程排队延迟」，最容易被误判为「build 慢」。
2. **`buildDuration`（buildStart → buildEnd）超时** = 框架侧 build/layout/paint/composite 太慢，或 `DartInvoke` 往返（[`platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484)/`:491`）本身有开销。
3. **`rasterDuration`（rasterStart → rasterEnd）超时** = GPU 侧（Preroll + Paint + Submit）太慢，通常是 shader 编译、raster cache miss、或平台视图合成。

`AssertInState`（[`frame_timings.h:127`](../../../flutter/engine/src/flutter/flow/frame_timings.h#L127)/[`frame_timings.cc:286`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L286)）与 `Rasterizer::DoDraw` 的 `AssertInState(kBuildEnd)`（[`rasterizer.cc:545`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L545)）是**跨线程的状态机契约**：如果 UI 线程没跑完 `RecordBuildEnd` 就有人去 raster，debug 下会立刻炸。这把「跨线程时序 bug」从「偶发花屏」变成了「启动即失败」。

`CloneUntil`（[`frame_timings.cc:241`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L241)）用于 `kRetry`：重提的帧要保留 `kBuildEnd` 之前的时间戳，但清空 raster 段，避免把两次 raster 的耗时混在一起。

**框架侧有没有兜底？**

**没有主动丢帧机制。** 框架不会因为「上一帧还没画完」就跳帧或降分辨率；它做的是：

- `Pipeline` 深度 2（[`animator.cc:32`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32)）提供**有限背压**：满了就 `PipelineFull` 并 `RequestFrame()` 到下一 interval（`:119-128`）；
- `SceneDisplayLag` trace（[`rasterizer.cc:581-610`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L581-L610)）记录 `vsync_transitions_missed`，但**只上报不干预**；
- `ShouldDiscardLayerTree`（[`shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979)）在窗口尺寸变化时丢弃过期层树；
- `kRetry`/`kResubmit` 在 surface 失效时整帧重提。

换句话说：**Flutter 的策略是「延后」而不是「丢弃」**，代价是延迟会累积。

**常见误解**

- 「掉帧就是 build 慢」——统计上大量「掉帧」其实落在 `vsyncOverhead`。要区分必须先看 `FrameTiming.vsyncOverhead`，不能只看 `buildDuration`。
- 「`FrameTimings` 是实时逐帧回调」——不是。`Shell` 侧攒到 100 帧或首帧后才批量 `ReportTimings`（[`shell.cc:1927`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1927)），所以 `TimingsCallback` 天然是**批量的**，用它做「单帧精确定位」会失真。
- 「`frame` 有唯一编号，全局连贯」——本树有**两个**编号：`Animator::frame_request_number_`（[`animator.h:126`](../../../flutter/engine/src/flutter/shell/common/animator.h#L126)，初值 1，每次 `BeginFrame` 自增，标识「第几次请求」，可因 PipelineFull 作废）与 `FrameTimingsRecorder::frame_number_`（[`frame_timings.cc:41`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L41) 的全局原子 `frame_number_gen_`，标识「第几帧真正被构建」）。`PlatformConfiguration::BeginFrame` 还会检查 `last_frame_number_ > frame_number` 并打印 `Frame number is out of order`（[`platform_configuration.cc:463`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L463)）。
- 「warm-up 帧的时间统计和真帧一样有效」——`Animator::Render` 给 warm-up 帧填的是 `RecordVsync(placeholder_time, placeholder_time)` + `RecordBuildStart(placeholder_time)`，两者同一时刻（[`animator.cc:224-225`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L224-L225)），所以它的 `vsyncOverhead` 恒为 0，`frame_target_time == frame_start_time`。首帧的 `vsyncOverhead` 因此不可信。
- 「`FrameTiming` 里只有 build/raster 两段」——`FramePhase`（[`platform_dispatcher.dart:2146`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2146)）至少含 `vsyncStart`、`buildStart`、`buildFinish`、`rasterStart`、`rasterFinish`、`rasterFinishWallTime`；`_dataLength` 还加上 raster cache 统计（[`platform_dispatcher.dart:2253`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2253)）。

---

### 3.13 三个必答问题的集中回答

**问一：哪些阶段在 UI 线程、哪些在 raster 线程？layer tree 是拷贝还是共享？**

| 阶段 | 线程 | 依据 |
|---|---|---|
| `scheduleFrame` → `PlatformConfigurationNativeApi::ScheduleFrame` | UI（Dart） | [`binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) → [`platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899) |
| `Shell::OnPlatformViewScheduleFrame` | **platform** → 投递到 UI | [`shell.cc:1209`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1209) 的 DCHECK 是 platform runner；`:1213` PostTask 到 UI |
| `Animator::RequestFrame` / `AwaitVSync` | UI | [`animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265) 的 `pending_frame_semaphore_` 无锁跨线程风险，实际在 UI |
| `FireCallback` 内部 `RecordVsync` | UI（PostTask 后） | [`vsync_waiter.cc:84`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L84) |
| `Animator::BeginFrame` / `EndFrame` | UI | [`animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) / `:141` |
| `handleBeginFrame` / `handleDrawFrame` / build / layout / paint / `compositeFrame` | UI（Dart isolate） | [`binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) / `:1341` |
| `PlatformConfigurationNativeApi::Render` → `Animator::Render` | UI | [`platform_configuration.cc:563`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L563) 显式 `ThrowIfUIOperationsProhibited()` |
| `Shell::OnAnimatorDraw` | UI → 投递到 raster | [`shell.cc:1535`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1535) |
| `Rasterizer::Draw` / `DoDraw` / `DrawToSurfaces` / `DrawToSurfaceUnsafe` | raster | [`rasterizer.cc:282`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L282) 的 DCHECK |
| `Surface::AcquireFrame` / `Raster` / `Submit` | raster | [`rasterizer.cc:542`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L542) DCHECK；`DrawToSurfaceUnsafe` 在 raster |
| `Shell::OnFrameRasterized` | raster | [`shell.cc:1889`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1889) DCHECK |
| `Shell::ReportTimings` | raster → 投递到 UI | [`shell.cc:1869`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1869) DCHECK + `:1873` PostTask |

**layer tree 的传递语义**（三句话）：

1. **跨线程传的是 `std::unique_ptr`**：`Pipeline` 的 `ResourcePtr = std::unique_ptr<Resource>`（[`pipeline.h:67`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L67)），`FrameItem` 持 `std::vector<std::unique_ptr<LayerTreeTask>>`（[`rasterizer.h:90`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L90)），每个 `LayerTreeTask` 持 `std::unique_ptr<LayerTree>`（[`layer_tree.h:72`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L72)）。**没有拷贝**，是所有权转移。
2. **层树内部的节点是 `std::shared_ptr`**：`LayerTree::root_layer_`（[`layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)）、`Scene::layer_tree_root_layer_`（[`scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)）、`ContainerLayer::layers_`（[`container_layer.h:51`](../../../flutter/engine/src/flutter/flow/layers/container_layer.h#L51)）全是 `shared_ptr`。`Scene::BuildLayerTree`（[`scene.cc:131`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L131)）只是把 `shared_ptr` **拷贝一份引用**进新 `LayerTree`。
3. **因此 Dart 与 raster 共享同一批 `flow::Layer` 对象，但不会并发读写**：`Scene::dispose()` 只 `reset()` 自己那份（[`scene.cc:44`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L44)），而 Dart 侧重写层树只在下一帧的 UI 线程发生，且 `_needsAddToScene`（`layer.dart`）保证已交出的子树不会被原地修改——retained rendering 复用 `EngineLayer`（[`engine_layer.h:30`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L30)）读的是同一批 `shared_ptr`。

**问二：`scheduleFrame` 被调用后，一帧最多可能被延迟多久？`vsync_waiters` 的作用是什么？**

延迟上界由四段串联，**代码只能给出结构，给不出数值**（本树不可运行）：

1. **到下一个 vsync**：最坏 1 个刷新周期。Android `VsyncWaiterAndroid::AwaitVSync`（[`vsync_waiter_android.cc:29`](../../../flutter/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L29)）依赖 Choreographer/`asyncWaitForVsync`；fallback 实现直接把间隔写死为 `1/60s`（[`vsync_waiter_fallback.cc:35-36`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter_fallback.cc#L35-L36)）；embedder 由宿主回调决定（[`vsync_waiter_embedder.h:13`](../../../flutter/engine/src/flutter/shell/platform/embedder/vsync_waiter_embedder.h#L13)）。
2. **UI 线程排队**：无上界。`PostTask` 到 UI runner（[`vsync_waiter.cc:84`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L84)）后要排在已有任务之后，这正是 `vsyncOverhead`（[`platform_dispatcher.dart:2291`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2291)）度量的东西。
3. **`PipelineFull` 时额外 1 个周期**：[`animator.cc:119-128`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L119-L128) 抢不到槽位就 `RequestFrame()` 并 return，下一 vsync 再试。管线深度 2（`:32`），所以最坏要等 raster 消费掉两帧。
4. **`kRetry`/`kResubmit`**：整帧重提（[`rasterizer.cc:300-311`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L300-L311)、`:733-739`），每次重提至少再加一帧周期。

`vsync_waiters`（本树实为**单实例** `waiter_`，[`animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)）的作用有三层：**(a)** 把「何时可以开始产帧」的决定权交给平台，从而把帧率钉在刷新率上；**(b)** 通过 `AsyncWaitForVsync` 的 `callback_` 字段（[`vsync_waiter.cc:40`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L40)）做「一帧间隔内只响一次」的去重；**(c)** 把 `frame_start_time`/`frame_target_time` 与 `FrameTimingsRecorder` 一起下传（`:93-95`），让整条链共享同一个权威时间源。

**问三：掉帧时是哪个阶段超时？框架有没有兜底？**

按 §3.12 的三段归因：`vsyncOverhead` → UI 排队；`buildDuration` → 框架构建；`rasterDuration` → GPU。**兜底只有「延后」，没有「丢弃」**：

- 背压：`Pipeline` 深度 2（[`animator.cc:32`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32)）+ `PipelineFull` 重试（`:125`）；
- 丢弃仅两类：窗口尺寸不符的过期层树（[`shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979) 的 `ShouldDiscardLayerTree`）、GPU 不可用（[`rasterizer.cc:662-663`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L662-L663) 记空 raster 段）；
- 重提两类：surface 失效的 `kRetry`、线程合并的 `kResubmit`；
- 观测但**不干预**：`SceneDisplayLag`（[`rasterizer.cc:602`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L602)）记 `vsync_transitions_missed`。

框架侧**没有任何主动丢帧、降分辨率、跳过动画帧**的机制。代价是持续超载时延迟会累积而非被截断——这与「掉帧应该被丢弃以保持低延迟」的常见期待相反。


## 4. 锚点表

> 行号均为本树 `grep -n` 实测（HEAD `b83ab5fcd42`）。下表共 122 条：Dart 框架侧 50 条（`packages/flutter/`）、dart:ui 侧 26 条、C++ 引擎侧 46 条（`engine/src/flutter/`）。
>
> 全文（含正文内联锚点与 §5 的边界跳表）经 `python3 verify_anchors.py 05-frame-lifecycle.md` 机械校验：**264 条锚点，264 条通过，0 条失败（100%）**。

### 4.1 Dart 框架侧（`packages/flutter/`）

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `enum SchedulerPhase` | [`packages/flutter/lib/src/scheduler/binding.dart:162`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L162) | idle / transientCallbacks / midFrameMicrotasks / persistentCallbacks / postFrameCallbacks |
| 2 | `_transientCallbacks` | [`packages/flutter/lib/src/scheduler/binding.dart:565`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L565) | 字面量 Map，LinkedHashMap 语义，遍历序 = 注册序 |
| 3 | `scheduleFrameCallback` | [`packages/flutter/lib/src/scheduler/binding.dart:610`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L610) | 默认顺手 scheduleFrame；rescheduling 时不再排 |
| 4 | `addPersistentFrameCallback` | [`packages/flutter/lib/src/scheduler/binding.dart:784`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L784) | 装 build/layout/paint 管线的入口 |
| 5 | `addPostFrameCallback` | [`packages/flutter/lib/src/scheduler/binding.dart:821`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L821) | 帧尾回调，postFrameCallbacks 阶段执行 |
| 6 | `bool get hasScheduledFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:865`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L865) | 对外暴露的去重状态 |
| 7 | `_hasScheduledFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:866`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L866) | 去重内核；在 handleBeginFrame 里清 |
| 8 | `bool get framesEnabled` | [`packages/flutter/lib/src/scheduler/binding.dart:875`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L875) | 随 lifecycleState 变化 |
| 9 | `_setFramesEnabledState` | [`packages/flutter/lib/src/scheduler/binding.dart:878`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L878) | 重新启用时自动补一次 scheduleFrame |
| 10 | `ensureFrameCallbacksRegistered` | [`packages/flutter/lib/src/scheduler/binding.dart:891`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L891) | 用 ??= 只装一次 onBeginFrame/onDrawFrame |
| 11 | `platformDispatcher.onBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:892`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L892) | 装上 _handleBeginFrame |
| 12 | `platformDispatcher.onDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:893`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L893) | 装上 _handleDrawFrame |
| 13 | `ensureVisualUpdate` | [`packages/flutter/lib/src/scheduler/binding.dart:909`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L909) | 只在 idle/postFrameCallbacks 才排帧 |
| 14 | `SchedulerBinding.scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) | 本篇入口；两条件门闩 |
| 15 | `platformDispatcher.scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:960`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L960) | Dart 侧最后一次转发 |
| 16 | `scheduleForcedFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:984`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L984) | 忽略 framesEnabled，但仍查 _hasScheduledFrame |
| 17 | `scheduleWarmUpFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040) | 不等 vsync，用 Timer 驱动 |
| 18 | `resetEpoch` | [`packages/flutter/lib/src/scheduler/binding.dart:1106`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1106) | warm-up 帧后重置时间基准 |
| 19 | `_adjustForEpoch` | [`packages/flutter/lib/src/scheduler/binding.dart:1119`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1119) | 时间戳归一 + timeDilation 缩放 |
| 20 | `_handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1171`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1171) | warm-up 帧让步逻辑 |
| 21 | `_handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1183`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1183) | 被推迟的引擎帧在此重排 |
| 22 | `SchedulerBinding.handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) | 引擎回调的 Dart 落点 |
| 23 | `assert(schedulerPhase == SchedulerPhase.idle)` | [`packages/flutter/lib/src/scheduler/binding.dart:1256`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1256) | 一帧只能从 idle 开始 |
| 24 | `_hasScheduledFrame = false` | [`packages/flutter/lib/src/scheduler/binding.dart:1257`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1257) | 去重标记在此清除 |
| 25 | `_schedulerPhase = SchedulerPhase.transientCallbacks` | [`packages/flutter/lib/src/scheduler/binding.dart:1261`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1261) | 动画阶段开始 |
| 26 | `_transientCallbacks = <int, _FrameCallbackEntry>{}` | [`packages/flutter/lib/src/scheduler/binding.dart:1263`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1263) | 换出后清空，防止回调内重复注册丢失 |
| 27 | `SchedulerBinding.handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341) | 断言处于 midFrameMicrotasks |
| 28 | `_persistentCallbacks` | [`packages/flutter/lib/src/scheduler/binding.dart:1347`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1347) | 逐个调用，非只调一个 |
| 29 | `_schedulerPhase = SchedulerPhase.postFrameCallbacks` | [`packages/flutter/lib/src/scheduler/binding.dart:1352`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1352) | 帧尾回调阶段 |
| 30 | `_schedulerPhase = SchedulerPhase.idle` | [`packages/flutter/lib/src/scheduler/binding.dart:1368`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1368) | 帧结束，回到可插入指针事件的状态 |
| 31 | `_invokeFrameCallback` | [`packages/flutter/lib/src/scheduler/binding.dart:1422`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1422) | 异常隔离 + 注册堆栈 |
| 32 | `_profileFramePostEvent` | [`packages/flutter/lib/src/scheduler/binding.dart:1381`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1381) | 把 FrameTiming 上报成 Flutter.Frame 事件 |
| 33 | `handleAppLifecycleStateChanged` | [`packages/flutter/lib/src/scheduler/binding.dart:416`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L416) | 前后台切换 → _setFramesEnabledState |
| 34 | `_executeTimingsCallbacks` | [`packages/flutter/lib/src/scheduler/binding.dart:342`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L342) | FrameTiming 的 Dart 分发点 |
| 35 | `Ticker.scheduleTick` | [`packages/flutter/lib/src/scheduler/ticker.dart:291`](../../../flutter/packages/flutter/lib/src/scheduler/ticker.dart#L291) | 动画帧请求的典型来源 |
| 36 | `RendererBinding.initInstances` | [`packages/flutter/lib/src/rendering/binding.dart:53`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53) | 创建 rootPipelineOwner |
| 37 | `addPersistentFrameCallback(_handlePersistentFrameCallback)` | [`packages/flutter/lib/src/rendering/binding.dart:62`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L62) | 把渲染管线挂进调度器 |
| 38 | `createSceneBuilder` | [`packages/flutter/lib/src/rendering/binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381) | 可被测试绑定替换 |
| 39 | `_handlePersistentFrameCallback` | [`packages/flutter/lib/src/rendering/binding.dart:567`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L567) | drawFrame + 鼠标追踪更新 |
| 40 | `bool get sendFramesToEngine` | [`packages/flutter/lib/src/rendering/binding.dart:601`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L601) | 首帧延后门闩 |
| 41 | `RendererBinding.drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) | 三段 flush + compositeFrame |
| 42 | `WidgetsBinding.drawFrame` | [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582) | 覆盖父类：buildScope → super → finalizeTree |
| 43 | `buildOwner!.buildScope` | [`packages/flutter/lib/src/widgets/binding.dart:1617`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1617) | build 阶段唯一入口 |
| 44 | `super.drawFrame()` | [`packages/flutter/lib/src/widgets/binding.dart:1619`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1619) | 回到 RendererBinding 做 layout/paint |
| 45 | `buildOwner!.finalizeTree` | [`packages/flutter/lib/src/widgets/binding.dart:1624`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1624) | 在 composite 之后清理 |
| 46 | `RenderView.compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) | 框架侧最后一站 |
| 47 | `layer!.buildScene(builder)` | [`packages/flutter/lib/src/rendering/view.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L361) | 层树 → Scene |
| 48 | `ContainerLayer.buildScene` | [`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117) | updateSubtreeNeedsAddToScene → addToScene → build |
| 49 | `_addToSceneWithRetainedRendering` | [`packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696) | retained 分叉点 |
| 50 | `ui.EngineLayer? get engineLayer` | [`packages/flutter/lib/src/rendering/layer.dart:440`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L440) | Dart 侧持有的 C++ 层引用 |

### 4.2 `dart:ui` 侧（Dart 写、C++ 实现）

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 51 | `FlutterView` | [`engine/src/flutter/lib/ui/window.dart:87`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L87) | 本树 `Window` 类已不存在 |
| 52 | `void FlutterView.render` | [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | 框架 → 引擎唯一收口 |
| 53 | `@Native 'PlatformConfigurationNativeApi::Render'` | [`engine/src/flutter/lib/ui/window.dart:388`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L388) | Dart 侧符号声明 |
| 54 | `external static void _render` | [`engine/src/flutter/lib/ui/window.dart:391`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L391) | 四参数：viewId / scene / w / h |
| 55 | `SingletonFlutterWindow` | [`engine/src/flutter/lib/ui/window.dart:436`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L436) | 已废弃，仅作兼容转发 |
| 56 | `SingletonFlutterWindow.scheduleFrame` | [`engine/src/flutter/lib/ui/window.dart:812`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L812) | 纯转发，非定义 |
| 57 | `window` 单例 | [`engine/src/flutter/lib/ui/window.dart:1131`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L1131) | 已 @Deprecated |
| 58 | `PlatformDispatcher.scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899) | 转发到 _scheduleFrame |
| 59 | `@Native 'PlatformConfigurationNativeApi::ScheduleFrame'` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:901`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L901) | 零参 native 声明 |
| 60 | `external static void _scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:902`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L902) | 真正的外部函数 |
| 61 | `scheduleWarmUpFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926) | 两个 Timer.run 制造 begin/draw |
| 62 | `_endWarmUpFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:935`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L935) | @Native EndWarmUpFrame |
| 63 | `PlatformDispatcher._beginFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434) | 回调 onBeginFrame |
| 64 | `PlatformDispatcher._drawFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:452`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L452) | 回调 onDrawFrame |
| 65 | `PlatformDispatcher._reportTimings` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:660`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L660) | 摊平成 FrameTiming |
| 66 | `_updateFrameData` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:1451`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1451) | frameNumber 的唯一出口 |
| 67 | `onFrameDataChanged` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:1457`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1457) | 帧号变化通知 |
| 68 | `enum FramePhase` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:2146`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2146) | vsyncStart…rasterFinishWallTime |
| 69 | `class FrameTiming` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:2209`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2209) | 三个区间的宿主 |
| 70 | `Duration get buildDuration` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:2279`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2279) | buildFinish - buildStart |
| 71 | `Duration get rasterDuration` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:2286`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2286) | rasterFinish - rasterStart |
| 72 | `Duration get vsyncOverhead` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:2291`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2291) | buildStart - vsyncStart |
| 73 | `hooks._beginFrame` | [`engine/src/flutter/lib/ui/hooks.dart:401`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L401) | @pragma('vm:entry-point')，被 Dart_GetField 按名取 |
| 74 | `_updateFrameData(frameNumber)` | [`engine/src/flutter/lib/ui/hooks.dart:403`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L403) | frameNumber 与时间戳分流 |
| 75 | `hooks._drawFrame` | [`engine/src/flutter/lib/ui/hooks.dart:412`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L412) | 第二段回调入口 |
| 76 | `SceneBuilder.build` | [`engine/src/flutter/lib/ui/compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073) | 分配 _NativeScene 并 _build |

### 4.3 C++ 引擎侧（`engine/src/flutter/`）

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 77 | `PlatformConfiguration::BeginFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454) | 帧号乱序 + 时间戳单调化 |
| 78 | `DartInvoke(begin_frame_)` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484) | 进入 Dart 第一段 |
| 79 | `FlushMicrotasksNow` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489) | 两段之间的 microtask 冲刷 |
| 80 | `DartInvokeVoid(draw_frame_)` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:491`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L491) | 进入 Dart 第二段 |
| 81 | `PlatformConfigurationNativeApi::Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) | Render 的 native 入口 |
| 82 | `client()->Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:564`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L564) | client 是 RuntimeController |
| 83 | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:710`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L710) | ScheduleFrame 的 native 入口 |
| 84 | `PlatformConfiguration::ReportTimings` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:494`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L494) | 把 int64 数组灌进 Dart |
| 85 | `PlatformConfigurationClient::Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.h:93`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L93) | 纯虚接口，RuntimeController 实现 |
| 86 | `PlatformConfiguration::BeginFrame` 声明 | [`engine/src/flutter/lib/ui/window/platform_configuration.h:533`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L533) | 带 frame_number 参数 |
| 87 | `RuntimeController::Render` | [`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) | Scene → LayerTree 的转换点 |
| 88 | `scene->takeLayerTree` | [`engine/src/flutter/runtime/runtime_controller.cc:431`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L431) | 类型转换 + 传 device_pixel_ratio |
| 89 | `RuntimeController::BeginFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:299`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L299) | MarkAsFrameBorder 后转发 |
| 90 | `RuntimeController::CheckIfAllViewsRendered` | [`engine/src/flutter/runtime/runtime_controller.cc:441`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L441) | 多视图聚齐判定 |
| 91 | `RuntimeController::ScheduleFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:413`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L413) | 纯转发给 client_ |
| 92 | `RuntimeDelegate::ScheduleFrame` | [`engine/src/flutter/runtime/runtime_delegate.h:27`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L27) | 带 regenerate_layer_trees 默认参 |
| 93 | `RuntimeDelegate::Render` | [`engine/src/flutter/runtime/runtime_delegate.h:31`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L31) | unique_ptr<LayerTree> 语义 |
| 94 | `Engine::Run` | [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) | H-ENGINE-TO-FRAME 的 to 端 |
| 95 | `Engine::BeginFrame` | [`engine/src/flutter/shell/common/engine.cc:295`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L295) | 一层薄转发 |
| 96 | `Engine::ScheduleFrame` | [`engine/src/flutter/shell/common/engine.cc:514`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L514) | 直接 animator_->RequestFrame |
| 97 | `Engine::Render` | [`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) | 帧尺寸 / dpr 的 sanity check |
| 98 | `animator_->Render` | [`engine/src/flutter/shell/common/engine.cc:534`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L534) | 交给 Animator |
| 99 | `Shell::OnPlatformViewScheduleFrame` | [`engine/src/flutter/shell/common/shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208) | platform 线程 → UI 线程跳转 |
| 100 | `Shell::OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) | 记录 latest_frame_target_time |
| 101 | `Shell::OnAnimatorDraw` | [`engine/src/flutter/shell/common/shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532) | UI 线程 → raster 线程推管线 |
| 102 | `rasterizer->Draw(pipeline)` | [`engine/src/flutter/shell/common/shell.cc:1544`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1544) | raster 线程上真正开画 |
| 103 | `Shell::OnFrameRasterized` | [`engine/src/flutter/shell/common/shell.cc:1887`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1887) | 时间戳摊平进 unreported_timings_ |
| 104 | `Shell::ReportTimings` | [`engine/src/flutter/shell/common/shell.cc:1867`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1867) | raster 线程 → UI 线程回传 |
| 105 | `Shell::GetFrameBudget` | [`engine/src/flutter/shell/common/shell.cc:1955`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1955) | 由刷新率换算的帧预算 |
| 106 | `Shell::ShouldDiscardLayerTree` | [`engine/src/flutter/shell/common/shell.cc:1979`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1979) | 按 ExpectedFrameConstraints 丢弃 |
| 107 | `Animator::RequestFrame` | [`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265) | H-FRAME 链的 vsync 入口 |
| 108 | `pending_frame_semaphore_.TryWait` | [`engine/src/flutter/shell/common/animator.cc:276`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L276) | 去重闸门一 |
| 109 | `Animator::AwaitVSync` | [`engine/src/flutter/shell/common/animator.cc:293`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L293) | 注册 vsync 回调 lambda |
| 110 | `waiter_->AsyncWaitForVsync` | [`engine/src/flutter/shell/common/animator.cc:294`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L294) | 去重闸门二在 waiter 内部 |
| 111 | `Animator::BeginFrame` | [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) | pipeline 占位 + build 计时起点 |
| 112 | `layer_trees_tasks_.clear()` | [`engine/src/flutter/shell/common/animator.cc:87`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L87) | 清掉帧外的 Render |
| 113 | `frame_request_number_++` | [`engine/src/flutter/shell/common/animator.cc:89`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L89) | 请求序号（≠ 帧号） |
| 114 | `RecordBuildStart(Now())` | [`engine/src/flutter/shell/common/animator.cc:92`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L92) | **build 区间的真正起点** |
| 115 | `PipelineFull` | [`engine/src/flutter/shell/common/animator.cc:125`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L125) | 背压触发点 |
| 116 | `delegate_.OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/animator.cc:138`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L138) | 交给 Shell → Engine → Dart |
| 117 | `Animator::EndFrame` | [`engine/src/flutter/shell/common/animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141) | build 终点 + 管线提交 |
| 118 | `RecordBuildEnd(build_end_time)` | [`engine/src/flutter/shell/common/animator.cc:151`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L151) | **build 区间的真正终点** |
| 119 | `producer_continuation_.Complete` | [`engine/src/flutter/shell/common/animator.cc:165`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L165) | **跨线程 layer tree 交接点** |
| 120 | `Animator::Render` | [`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214) | 框架 render 的 C++ 落点 |
| 121 | `layer_trees_tasks_.try_emplace` | [`engine/src/flutter/shell/common/animator.cc:234`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L234) | 同 view 重复 render 被忽略 |
| 122 | `Rasterizer::Draw` | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) | raster 线程入口 |

> 补充（同一批实测，按符号检索可得，未计入上表 122 条）：[`pipeline->Consume @ engine/src/flutter/shell/common/rasterizer.cc:293`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L293)、[`Rasterizer::DoDraw @ engine/src/flutter/shell/common/rasterizer.cc:536`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L536)、[`surface_->AcquireFrame @ engine/src/flutter/shell/common/rasterizer.cc:784`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L784)、[`compositor_frame->Raster @ engine/src/flutter/shell/common/rasterizer.cc:840`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L840)、[`frame->Submit() @ engine/src/flutter/shell/common/rasterizer.cc:864`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L864)、[`CompositorContext::ScopedFrame::Raster @ engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114)、[`LayerTree::Preroll @ engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28)、[`LayerTree::Paint @ engine/src/flutter/flow/layers/layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96)、[`Surface::AcquireFrame @ engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)、[`SurfaceFrame::Submit @ engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)、[`FrameTimingsRecorder::RecordRasterEnd @ engine/src/flutter/flow/frame_timings.cc:204`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L204)、[`VsyncWaiter::AsyncWaitForVsync @ engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L27)、[`std::shared_ptr<Layer> root_layer_ @ engine/src/flutter/flow/layers/layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)、[`std::shared_ptr<Layer> layer_tree_root_layer_ @ engine/src/flutter/lib/ui/compositing/scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)、[`using ResourcePtr = std::unique_ptr<Resource> @ engine/src/flutter/shell/common/pipeline.h:67`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L67)、[`using FramePipeline = Pipeline<FrameItem> @ engine/src/flutter/shell/common/rasterizer.h:99`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L99)、[`struct FrameItem @ engine/src/flutter/shell/common/rasterizer.h:90`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L90)、[`struct LayerTreeTask @ engine/src/flutter/flow/layers/layer_tree.h:72`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L72)、[`void SceneBuilder::build @ engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)、[`void Scene::create @ engine/src/flutter/lib/ui/compositing/scene.cc:27`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L27)、[`Scene::takeLayerTree @ engine/src/flutter/lib/ui/compositing/scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121)、[`std::shared_ptr<flutter::ContainerLayer> Layer() @ engine/src/flutter/lib/ui/painting/engine_layer.h:30`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L30)、[`std::vector<std::shared_ptr<Layer>> layers_ @ engine/src/flutter/flow/layers/container_layer.h:51`](../../../flutter/engine/src/flutter/flow/layers/container_layer.h#L51)、[`void ContainerLayer::Add @ engine/src/flutter/flow/layers/container_layer.cc:106`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L106)、[`Animator::OnAllViewsRendered @ engine/src/flutter/shell/common/animator.cc:308`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L308)、[`std::shared_ptr<VsyncWaiter> waiter_ @ engine/src/flutter/shell/common/animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)、[`FrameTimingsRecorder::CloneUntil @ engine/src/flutter/flow/frame_timings.cc:241`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L241)。

---

## 5. Dart ↔ C++ 边界（本篇核心）

一帧里有**两条方向相反的跨界链**：正向下行（Dart 交帧给引擎）与反向上行（C++ 叫醒 Dart）。两者唯一的共同点是——都靠 `tonic::DartInvoke` / `@Native` 这一对机制，**没有共享内存、没有 Future/promise 对象**。

### 5.1 下行：`FlutterView.render(Scene)` → `PlatformConfigurationNativeApi::Render` → `Shell` 侧

契约里写的终点是 `Shell::OnPlatformViewRender`，**本树不存在这个符号**（`engine/src/flutter` 全仓 0 命中）。实测链路如下，每一跳都给两侧锚点：

| 跳 | 层 | Dart 侧（发送） | C++ 侧（接收） |
|---|---|---|---|
| 1 | 框架 → dart:ui | `_view.render(scene, size: ...)` @ [`packages/flutter/lib/src/rendering/view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366) | — |
| 2 | dart:ui 声明 | `void FlutterView.render` @ [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | `@Native 'PlatformConfigurationNativeApi::Render'` @ [`engine/src/flutter/lib/ui/window.dart:388`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L388) |
| 3 | native 入口 | `external static void _render` @ [`engine/src/flutter/lib/ui/window.dart:391`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L391) | `PlatformConfigurationNativeApi::Render` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) |
| 4 | client 分派 | — | `client()->Render` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:564`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L564) |
| 5 | 视图语义 | — | `PlatformConfigurationClient::Render` @ [`engine/src/flutter/lib/ui/window/platform_configuration.h:93`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L93) |
| 6 | 类型转换 | — | `RuntimeController::Render` @ [`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) |
| 7 | Scene → LayerTree | — | `scene->takeLayerTree` @ [`engine/src/flutter/runtime/runtime_controller.cc:431`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L431) |
| 8 | 引擎接口 | — | `RuntimeDelegate::Render` @ [`engine/src/flutter/runtime/runtime_delegate.h:31`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L31) |
| 9 | 引擎实现 | — | `Engine::Render` @ [`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) |
| 10 | 交给 Animator | — | `animator_->Render` @ [`engine/src/flutter/shell/common/engine.cc:534`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L534) |
| 11 | 帧归属 | — | `Animator::Render` @ [`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)，`try_emplace` @ `:234` |

**与契约的差异（如实报告，未改动契约）**：契约的 `to` 端 `Shell::OnPlatformViewRender` 在本树**不存在**。`Shell` 只实现 `PlatformView::Delegate`、`Animator::Delegate`、`Engine::Delegate`、`Rasterizer::Delegate` 四个接口（[`engine/src/flutter/shell/common/shell.h:113`](../../../flutter/engine/src/flutter/shell/common/shell.h#L113)），`Render` 既不在 `PlatformView::Delegate` 上，也不在 `Shell` 上。`Shell` 与这条链的关系是：它在构造时把 `Engine` 的 delegate 接到自己身上，且 `Render` 一路走到 `Animator` 后**不再回到 `Shell`**——`Shell` 直到 `EndFrame` 触发的 `OnAnimatorDraw`（[`shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)）才重新登场。因此「下行链的 Shell 侧锚点」应写 `Engine::Render`（[`engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）或 `Animator::Render`（[`animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）。

**两侧类型对照**（这是理解边界的关键）：

| Dart 侧 | C++ 侧 | 所有权 |
|---|---|---|
| `ui.Scene` | `Scene`（[`engine/src/flutter/lib/ui/compositing/scene.h:16`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L16)） | Dart wrapper + `RefCountedDartWrappable` |
| `Scene` 内部 | `std::shared_ptr<Layer> layer_tree_root_layer_`（[`scene.h:50`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L50)） | `shared_ptr` |
| `Scene.takeLayerTree` | 新建 `flutter::LayerTree`（[`scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121)→`:126`→`:131`） | 新对象持同一份 `shared_ptr` |
| — | `LayerTree::root_layer_`（[`layer_tree.h:61`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L61)） | `shared_ptr` |
| `ui.EngineLayer` | `flutter::EngineLayer`（[`engine_layer.h:15`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L15)），`Layer()` @ `:30` | `RefCountedDartWrappable` + `shared_ptr<ContainerLayer>` |
| `Layer.engineLayer`（[`layer.dart:440`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L440)） | 上述对象的 Dart 句柄 | Dart 侧弱语义引用 |

一句话：**Scene 是 Dart 侧的一次性外壳，LayerTree 是 C++ 侧的一次性外壳，两者底下的 `flow::Layer` 图是 `shared_ptr` 共享的长寿对象**（长寿到可以被 retained rendering 跨帧复用）。

### 5.2 上行：`Animator::RequestFrame` → `VsyncWaiter` → Dart `onBeginFrame`

这是反向的「叫醒」链，跨两次线程跳转、一次语言跳转：

| 跳 | 层 | C++ 侧（发送/中间） | Dart 侧（接收） |
|---|---|---|---|
| 1 | 请求 | `Animator::RequestFrame` @ [`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265) | — |
| 2 | 去重 | `pending_frame_semaphore_.TryWait` @ [`engine/src/flutter/shell/common/animator.cc:276`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L276) | — |
| 3 | 注册 | `Animator::AwaitVSync` @ [`engine/src/flutter/shell/common/animator.cc:293`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L293) | — |
| 4 | 抽象接口 | `waiter_->AsyncWaitForVsync` @ [`engine/src/flutter/shell/common/animator.cc:294`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L294) → `VsyncWaiter::AsyncWaitForVsync` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L27) | — |
| 5 | 去重闸门二 | `if (callback_) return;` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:40`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L40) | — |
| 6 | 平台实现 | `virtual void AwaitVSync` @ [`engine/src/flutter/shell/common/vsync_waiter.h:53`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.h#L53)（Android `:29` / Fallback `:34` / Embedder `:13`） | — |
| 7 | vsync 到达 | `VsyncWaiter::FireCallback` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:48`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L48) | — |
| 8 | 线程跳转 | `GetUITaskRunner()->PostTask` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:84`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L84) | — |
| 9 | 建时间线 | `RecordVsync` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:94`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L94) → `FrameTimingsRecorder::RecordVsync` @ [`engine/src/flutter/flow/frame_timings.cc:129`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L129) | — |
| 10 | 回调 Animator | `callback(std::move(recorder))` @ [`engine/src/flutter/shell/common/vsync_waiter.cc:95`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L95) → `Animator::BeginFrame` @ [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) | — |
| 11 | 占管线 | `Produce()` @ [`engine/src/flutter/shell/common/animator.cc:119`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L119) → `Pipeline::Produce` @ [`engine/src/flutter/shell/common/pipeline.h:143`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L143) | — |
| 12 | 通知 Shell | `delegate_.OnAnimatorBeginFrame` @ [`engine/src/flutter/shell/common/animator.cc:138`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L138) → `Shell::OnAnimatorBeginFrame` @ [`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) | — |
| 13 | 通知 Engine | `engine_->BeginFrame` @ [`engine/src/flutter/shell/common/shell.cc:1491`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1491) → `Engine::BeginFrame` @ [`engine/src/flutter/shell/common/engine.cc:295`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L295) | — |
| 14 | 通知 Runtime | `RuntimeController::BeginFrame` @ [`engine/src/flutter/runtime/runtime_controller.cc:299`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L299) | — |
| 15 | 语言跳转（第一段） | `DartInvoke(begin_frame_)` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484) | `hooks._beginFrame` @ [`engine/src/flutter/lib/ui/hooks.dart:401`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L401) |
| 16 | 进 PlatformDispatcher | — | `PlatformDispatcher._beginFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434) |
| 17 | 冲刷 microtask | `FlushMicrotasksNow` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489) | （midFrameMicrotasks 阶段） |
| 18 | 语言跳转（第二段） | `DartInvokeVoid(draw_frame_)` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:491`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L491) | `hooks._drawFrame` @ [`engine/src/flutter/lib/ui/hooks.dart:412`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L412) |
| 19 | 进 PlatformDispatcher | — | `PlatformDispatcher._drawFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:452`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L452) |
| 20 | 框架落点 | — | `SchedulerBinding.handleBeginFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)（经 `_handleBeginFrame` @ `:1171`） |

**这条链的三个设计后果**

1. **回调是「按名取出」的**：`begin_frame_` / `draw_frame_` 不是编译期绑定，而是 `Dart_GetField(library, "_beginFrame")`（[`platform_configuration.cc:85-86`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L85-L86)）在 isolate 启动时抓的 `DartPersistentValue`。改名会静默断链。
2. **一次 C++ 调用跑完两段 Dart**：`begin` 与 `draw` 在同一个 `PlatformConfiguration::BeginFrame` 里连续 invoke（`:484`/`:491`），中间只有一个 `FlushMicrotasksNow`。这让「帧内 microtask 必须在 draw 前跑完」成为硬保证，但也意味着 **Dart 侧无法在这两段之间让出控制权**——长时间阻塞的 transient callback 会直接推迟 `drawFrame`。
3. **vsync 时间戳是「随回调携带」而非「现场读取」**：`FrameTimingsRecorder` 在 `FireCallback` 里创建（[`vsync_waiter.cc:93`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L93)），跨线程时 `PostTask` 把它 move 进去（`:84` 的捕获列表）。因此 `vsyncStart` 反映的是**平台侧**的 vsync 时刻，而非 UI 线程开始处理的时刻——这正是 `vsyncOverhead` 能度量「排队延迟」的原因。

### 5.3 两侧的 trace 事件名（用于对时间线）

| 事件名 | 侧 | 位置 |
|---|---|---|
| `AsyncWaitForVsync` | C++ | [`engine/src/flutter/shell/common/vsync_waiter.cc:32`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L32) |
| `MultipleCallsToVsyncInFrameInterval` | C++ | [`engine/src/flutter/shell/common/vsync_waiter.cc:40`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L40) |
| `VsyncFireCallback` | C++ | [`engine/src/flutter/shell/common/vsync_waiter.cc:76`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L76) |
| `Frame Request Pending` | C++ async | [`engine/src/flutter/shell/common/animator.cc:271`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L271) / `:83` |
| `Animator::BeginFrame` | C++（带帧号） | [`engine/src/flutter/shell/common/animator.cc:101`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L101) |
| `Animator::Render` | C++（带帧号） | [`engine/src/flutter/shell/common/animator.cc:228`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L228) |
| `Animator::DrawLastLayerTrees` | C++ | [`engine/src/flutter/shell/common/animator.cc:252`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L252) |
| `PipelineFull` | C++ | [`engine/src/flutter/shell/common/animator.cc:125`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L125) |
| `PipelineItem` / `Pipeline Depth` | C++ | [`engine/src/flutter/shell/common/pipeline.h:121`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L121) / `:148` |
| `Shell::OnPlatformViewScheduleFrame` | C++ | [`engine/src/flutter/shell/common/shell.cc:1209`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1209) |
| `GPURasterizer::Draw` | C++ | [`engine/src/flutter/shell/common/rasterizer.cc:276`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L276) |
| `Rasterizer::DoDraw` | C++（带帧号） | [`engine/src/flutter/shell/common/rasterizer.cc:539`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L539) |
| `Rasterizer::DrawToSurfaces` | C++ | [`engine/src/flutter/shell/common/rasterizer.cc:647`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L647) |
| `CompositorContext::ScopedFrame::Raster` | C++ | [`engine/src/flutter/flow/compositor_context.cc:118`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L118) |
| `LayerTree::Preroll` | C++ | [`engine/src/flutter/flow/layers/layer_tree.cc:31`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L31) |
| `LayerTree::Paint` | C++ | [`engine/src/flutter/flow/layers/layer_tree.cc:98`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L98) |
| `SurfaceFrame::Encode` | C++ | [`engine/src/flutter/flow/surface_frame.cc:53`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L53) |
| `SurfaceFrame::Submit` | C++ | [`engine/src/flutter/flow/surface_frame.cc:64`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L64) |
| `SceneDisplayLag` | C++ async | [`engine/src/flutter/shell/common/rasterizer.cc:602`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L602) |
| `Frame` / `Animate` / `POST_FRAME` | Dart | [`packages/flutter/lib/src/scheduler/binding.dart:1230`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1230) / `:1260` / `:1356` |
| `COMPOSITING` | Dart | [`packages/flutter/lib/src/rendering/view.dart:354`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L354) |
| `LAYOUT` / `UPDATING COMPOSITING BITS` / `PAINT` | Dart | [`packages/flutter/lib/src/rendering/object.dart:1152`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1152) / `:1243` / `:1308` |

---

## 6. 与其他流程的衔接

只用五个冻结 `anchor_id`。逐个给 `from` / `to` 与 `to` 端实测行号；**有偏移或符号不符的如实标注，未改动契约**。

### 6.1 `H-ENGINE-TO-FRAME`（peer: FLOW-04，direction: in）

- **contract `to`**：[`Engine::Run @ engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)
- **实测**：[`engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) 的内容是 `Engine::RunStatus Engine::Run(RunConfiguration configuration) {` —— **行号与符号完全吻合，无偏移**。
- **from（本篇接收面）**：`Engine::Run` 成功后 root isolate 进入 `Phase::Running`，`_runMain` → `runApp` → `WidgetsFlutterBinding.ensureInitialized` → 首个 `scheduleFrame`。本篇从 [`SchedulerBinding.scheduleFrame @ packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) 接手。
- **交接内容**：`RunConfiguration`（entrypoint / library / args / isolate configuration / engine id / asset manager）与 `Engine::RunStatus` 语义；本篇负责回答「首帧如何被 vsync 驱动、走完哪些阶段、从哪里上屏」。
- **⚠️ 补充说明（非行号偏移）**：FLOW-04 的 §6.2 把 `to` 写成 `Engine::Run`，与契约一致。但需注意 `Engine::Run` 本身**不直接调 `scheduleFrame`**——首帧的帧请求来自 Dart 侧 `runApp` 之后的 `scheduleFrame`，`Engine::Run` 只负责把 isolate 推到 Running。两者之间隔着 `_runMain` 的异步执行。本篇 §3.1 已把这段补齐。

### 6.2 `H-RENDER-TO-FRAME`（peer: FLOW-06，direction: in）

- **contract `to`**：[`void FlutterView.render @ engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)
- **实测**：[`window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) 的内容是 `void render(Scene scene, {Size? size}) {` —— **行号与签名完全吻合，无偏移**；宿主类确为 `class FlutterView`（[`window.dart:87`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L87)），`Window` 类在本树已不存在（只剩 `SingletonFlutterWindow @ :436` 与单例 `window @ :1131`）。契约的 `Window.render` 写法应更正为 `FlutterView.render`，**行号无需改**。
- **from（FLOW-06 交出）**：[`RenderView.compositeFrame @ packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) 里 `layer!.buildScene(builder)`（`:361`）产出 `ui.Scene`，随后 `_view.render(scene, size: configuration.toPhysicalSize(size))`（`:366`）交出。本篇从这一跳接手，负责之后的 `PlatformConfigurationNativeApi::Render` → `RuntimeController::Render` → `Engine::Render` → `Animator::Render` 全链。
- **交接内容**：`ui.Scene`（C++ 侧 `flutter::Scene`，持 `std::shared_ptr<flow::Layer>`）。FLOW-06 负责「Scene 是怎么被编出来的」；本篇负责「Scene 何时被交、如何变成 LayerTree、如何过线程、何时上屏」。

### 6.3 `H-FRAME-TO-INPUT`（peer: FLOW-07，direction: out）

- **contract `to`**：[`void GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392)
- **实测**：`binding.dart:392` 的内容是 `void handlePointerEvent(PointerEvent event) {` —— **行号与符号完全吻合，无偏移**。
- **from（本篇交出）**：帧之间的 **idle 窗口**——`SchedulerBinding.handleDrawFrame` 的 `finally` 把 `_schedulerPhase = SchedulerPhase.idle`（[`packages/flutter/lib/src/scheduler/binding.dart:1368`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1368)）之后，指针事件才被允许插入并就地调 `scheduleFrame`。`handlePointerEvent` 内部第一行 `assert(!locked)`（[`gestures/binding.dart:393`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L393)）正是对「帧外」的断言：`scheduleWarmUpFrame` 会在 warm-up 期间锁事件（`scheduler/binding.dart` 的 `lockEvents` 调用）。
- **交接内容**：本篇定义「一帧的边界」与「`_schedulerPhase` 的五个取值」；FLOW-07 在此边界内处理指针事件、命中测试、手势竞技场，并可随时通过 `ensureVisualUpdate` / `scheduleFrame` 请求下一帧（受 `_hasScheduledFrame` 去重约束）。
- **下游回流**：FLOW-07 处理完事件后通常调 `RenderObject.markNeedsPaint` 之类的脏标记，最终仍回到本篇 §3.1 的 `scheduleFrame`。**这条 out 边是双向语义的**。

### 6.4 `H-FRAME-TO-WEB`（peer: FLOW-10，direction: out）

- **contract `to`**：[`FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21)
- **实测**：[`frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21) 的内容是 `class FrameService {` —— **行号与符号完全吻合，无偏移**。
- **from（本篇交出）**：框架侧的帧契约只有 `onBeginFrame`/`onDrawFrame` 一对回调（注册点 [`packages/flutter/lib/src/scheduler/binding.dart:892-893`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L892-L893)）。native 路径用 `Animator` + `Pipeline` + `Surface` 实现这对回调；web 没有 `Animator`，由 `FrameService` 用 `requestAnimationFrame` 驱动同一对回调。
- **交接内容**：起来的是同一对回调，因此本篇描述的所有**框架侧**阶段（`handleBeginFrame` @ `:1229`、`handleDrawFrame` @ `:1341`、build/layout/paint/composite）在 web 上完全复用；差异只在 3.2–3.10（vsync/管线/raster/Submit）全部被替换。FLOW-10 的 §6 已确认 `FrameService._renderFrame` 依次 `invokeOnBeginFrame` 与 `invokeOnDrawFrame`。
- **注意**：web 上 `FlutterView.render` 落在 `EnginePlatformDispatcher.render`，而非本树 native 的 `PlatformConfigurationNativeApi::Render`。**这是同一契约的两套实现，契约本身不需要改**。

### 6.5 `H-TEST-TO-FRAME`（peer: FLOW-12，direction: in）

- **contract `to`**：[`SchedulerBinding.handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)
- **实测**：`binding.dart:1229` 的内容是 `void handleBeginFrame(Duration? rawTimeStamp) {` —— **行号与符号完全吻合，无偏移**。
- **from（FLOW-12 交出）**：`AutomatedTestWidgetsFlutterBinding.pump`（[`packages/flutter_test/lib/src/binding.dart:2466`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2466)）在 `hasScheduledFrame` 为真时，**跳过 `scheduleFrame` 与 `platformDispatcher.onBeginFrame` 整条 vsync 链**，直接用假时钟时间戳调 `handleBeginFrame`（`:2476`），紧接着无条件调 `handleDrawFrame`（`:2478`）。
- **交接内容**：测试路径**绕过**本篇的 3.1–3.10（无 `scheduleFrame`、无 `VsyncWaiter`、无 `Animator`、无 `Pipeline`、无 `Rasterizer`、无 `Surface`），只复用 3.4–3.8（`handleBeginFrame` / `handleDrawFrame` / build / layout / paint / composite）与 `RenderView.compositeFrame` 之前的一切。这也解释了为什么测试里的 `FlutterView.render` 会被替换成空实现——`SendFramesToEngine` 在测试绑定里被改写。
- **对契约的意义**：`handleBeginFrame` 的 `assert(schedulerPhase == SchedulerPhase.idle)`（`:1256`）与 `_hasScheduledFrame = false`（`:1257`）说明它假定「一帧只能从 idle 开始」。测试直接调用它，等于**替引擎履行了「上一个 drawFrame 已结束」的契约**；因此在 `pump` 里嵌套 `pump` 会先炸在这条断言上。这正是 FLOW-12 需要的那个入口点。

### 6.6 五条边的一览

| anchor_id | peer | direction | to 端（实测行号） | 行号是否偏移 |
|---|---|---|---|---|
| `H-ENGINE-TO-FRAME` | FLOW-04 | in | [`Engine::Run @ engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) | ✅ 无偏移 |
| `H-RENDER-TO-FRAME` | FLOW-06 | in | [`void FlutterView.render @ engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | ✅ 无偏移（符号名 `Window` → `FlutterView` 已更正） |
| `H-FRAME-TO-INPUT` | FLOW-07 | out | [`void GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392) | ✅ 无偏移 |
| `H-FRAME-TO-WEB` | FLOW-10 | out | [`FrameService @ engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21) | ✅ 无偏移 |
| `H-TEST-TO-FRAME` | FLOW-12 | in | [`SchedulerBinding.handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) | ✅ 无偏移 |

**与本篇内部契约不符的两处（已如实报告，未改契约）**：

1. 任务书 §5 写「`PlatformConfigurationNativeApi::Render` → `Shell::OnPlatformViewRender`」——`Shell::OnPlatformViewRender` **本树不存在**。实测终点为 `RuntimeController::Render`（[`runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422)）→ `Engine::Render`（[`engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）→ `Animator::Render`（[`animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）。详见 §5.1 与 open_questions 第 1 条。
2. 任务书 §2/§3 写 `vsync_waiters`（复数成员）——本树 `Animator` 只有单数 `waiter_`（[`animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)）。详见 §3.2 与 open_questions 第 3 条。

---

## 7. open_questions

1. **契约里的 `Shell::OnPlatformViewRender` 不存在。** 全仓 `grep -rn "OnPlatformViewRender" engine/src/flutter` 零命中。`Shell` 只实现 `PlatformView::Delegate` / `Animator::Delegate` / `Engine::Delegate` / `Rasterizer::Delegate`（[`shell.h:113`](../../../flutter/engine/src/flutter/shell/common/shell.h#L113)），`Render` 不在任何一个上。实际链路是 [`platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) → `client()->Render`（`PlatformConfigurationClient`，[`platform_configuration.h:93`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L93)）→ [`runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) → `scene->takeLayerTree`（`:431`）→ `client_.Render`（`RuntimeDelegate`，[`runtime_delegate.h:31`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L31)）→ [`engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) → `animator_->Render`（`:534`）→ [`animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)。请总控确认是否把 §5 的 Shell 侧锚点改成 `Engine::Render` 或 `Animator::Render`，并同步更新 FLOW-06 §6.2 里「FLOW-05 负责……`Animator` 如何把它排进 `layer_trees_tasks_`」的表述（该表述本身是对的，只是没提 `Engine::Render` 这一跳）。

2. **「transientCallbacks 排序」不成立，应为「按注册序」。** `handleBeginFrame` 内没有任何 `sort()`（`grep -n "sort(" packages/flutter/lib/src/scheduler/binding.dart` 零命中）。`_transientCallbacks` 是字面量 `<int, _FrameCallbackEntry>{}`（`:565`），Dart 语义为 `LinkedHashMap`，遍历序 = 插入序 = `_nextFrameCallbackId` 单调递增序（`scheduleFrameCallback` 在 `:610` 自增后插入，`handleBeginFrame` 在 `:1264` `forEach`）。对照组：`flushCompositingBits` 确有显式 `sort`（[`rendering/object.dart:1245`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1245)，按 `depth`）。建议契约用词改为「按注册序」，并注意 `_transientCallbacks` 在 `:1263` 被整体替换为空 Map —— 遍历的是 `:1262` 换出的旧 Map，所以回调内部新注册的 callback **不会**在本帧执行。

3. **`vsync_waiters`（复数）不存在。** `Animator` 只有 `std::shared_ptr<VsyncWaiter> waiter_;`（[`animator.h:121`](../../../flutter/engine/src/flutter/shell/common/animator.h#L121)）。带 s 的只有测试头文件 `vsync_waiters_test.h` 与 [`BUILD.gn:250-251`](../../../flutter/engine/src/flutter/shell/common/BUILD.gn#L250-L251)。运行时去重靠两层：`pending_frame_semaphore_`（[`animator.cc:276`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L276)）与 `VsyncWaiter::callback_`（[`vsync_waiter.cc:40`](../../../flutter/engine/src/flutter/shell/common/vsync_waiter.cc#L40)）。建议契约改为「`VsyncWaiter`（单实例，多平台实现）」。

4. **`frame` 与 `frameNumber` 在 Dart 侧是两条独立通道，契约只提了一半。** `hooks._beginFrame(int microseconds, int frameNumber)`（[`hooks.dart:401`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L401)）内部把两者分流：时间戳进 `PlatformDispatcher._beginFrame`（`:402`），帧号进 `_updateFrameData`（`:403` → [`platform_dispatcher.dart:1451`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1451)）。`SchedulerBinding` 完全看不到 `frameNumber`。另外本树有**两个**帧号：`Animator::frame_request_number_`（[`animator.cc:89`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L89) 自增，标识请求）与 `FrameTimingsRecorder::frame_number_`（[`frame_timings.cc:41`](../../../flutter/engine/src/flutter/flow/frame_timings.cc#L41) 全局原子，标识实际构建）。`PlatformConfiguration::BeginFrame` 还额外检查乱序并打日志（[`platform_configuration.cc:463`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L463)）。契约是否需要把 frameNumber 纳入交接语义，待确认。

5. **`FlushMicrotasksNow` 与 `midFrameMicrotasks` 的精确对应未逐行验证。** `PlatformConfiguration::BeginFrame` 在一次 C++ 调用里 `DartInvoke(_beginFrame)`（`:484`）→ `FlushMicrotasksNow`（`:489`）→ `DartInvokeVoid(_drawFrame)`（`:491`）。而 Dart 侧 `handleBeginFrame` 的 `finally` 把 phase 落到 `midFrameMicrotasks`（`:1275`），`handleDrawFrame` 又断言当前正是 `midFrameMicrotasks`（`:1342`）。问题在于：microtask 里如果调用了 `scheduleFrame` 再触发一次 `handleBeginFrame` 会怎样？`FlushMicrotasksNow` 是否可能在 `_drawFrame` 之前重入 `_beginFrame`？本树不可运行，无法用测试确认；只能从 `assert(schedulerPhase == SchedulerPhase.idle)`（`:1256`）推断「设计上假定不会重入」。

6. **「掉帧时是哪个阶段超时」缺少实测归因数据。** 本篇只能给出三段区间与它们的采集点（§3.12），无法在本树实测哪一段最常超时。特别是 `vsyncOverhead`（[`platform_dispatcher.dart:2291`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L2291)）这一段，在社区讨论里常被忽略；`FrameTiming` 已暴露它，但 Flutter DevTools 的帧图是否默认展示它，未在代码中确认（属工具侧，不在本树）。

7. **warm-up 帧的时间统计可信度。** `Animator::Render` 对没有 recorder 的情况用 `placeholder_time = Now()` 同时填 `RecordVsync`（`:224`）与 `RecordBuildStart`（`:225`），因此 warm-up 帧的 `vsyncOverhead` 恒为 0、`frame_target_time == frame_start_time`。`SceneDisplayLag` 的计算（[`rasterizer.cc:581-610`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L581-L610)）若遇到 warm-up 帧会不会得出错误的 `vsync_transitions_missed`，代码里没有防护。这是「首帧统计失真」的一个具体来源，未在引擎文档中说明。

8. **`RasterThreadMerger` 与 `kRetry`/`kYielded` 的交互无法实测。** `Rasterizer::Draw` 开头若不在 rasterizing thread 就 `return kYielded`（[`rasterizer.cc:277-281`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L277-L281)），`DrawToSurfacesUnsafe` 里 `kRetry` 会把 task 塞回 `resubmitted_tasks`（`:733-739`），`Draw` 里 `ProduceIfEmpty()` 插回队首（`:300-311`）。这套重试在什么条件下会形成「同一帧被反复重提」的活锁，本树无法运行验证。

9. **`FramePipeline` 深度在 Android 上到底是 2 还是 1。** [`animator.cc:32-41`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32-L41) 的编译期分支：`SHELL_ENABLE_METAL` 为真取 2；否则看 `platform runner == raster runner`，相同取 1、不同取 2。Android 默认 `merged platform+UI thread`，但 raster 是否与 platform 合并取决于 `RasterThreadMerger` 运行期状态，而构造时只比较 task runner 对象。本树不可运行，无法确认实际值。若实际取了 1，则「UI 最多领先 raster 一帧」，背压会更早触发 `PipelineFull`。

10. **首帧 `sendFramesToEngine` 为假时的「静默丢帧」未在框架侧文档化。** `RendererBinding.drawFrame` 的 `if (sendFramesToEngine)`（`:705`）在首帧延后期间会跳过 `compositeFrame`，但 build/layout/paint 照常执行（结果被缓存）。这意味着「首帧的一次 build 可能不对应任何一次 render」，`FrameTimings` 也就不会产生这一帧的记录。是否需要为一个「只 build 不 render」的帧定义 FrameTiming 语义，代码与文档均未涉及。
