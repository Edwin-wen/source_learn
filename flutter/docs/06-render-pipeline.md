---
doc_id: FLOW-06
title: 渲染管线：从 Widget 到 GPU
owner: flow-render
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "布局契约：约束向下、尺寸向上（RenderObject.layout → performLayout → set size），以及 relayoutBoundary 的短路条件"
  - "Paint 阶段三段式：PipelineOwner.flushLayout → flushCompositingBits → flushPaint 的先后依赖"
  - "RenderView 作为渲染树根：prepareInitialFrame / scheduleInitialPaint / paint / compositeFrame 的完整闭环"
  - "PaintingContext：PictureRecorder 录制、stopRecordingIfNeeded、pushLayer/addLayer，以及「什么时候新建一个 Layer」的判据（isRepaintBoundary / alwaysNeedsCompositing / needsCompositing）"
  - "Layer 树的 retained rendering：Layer._needsAddToScene、engineLayer、_addToSceneWithRetainedRendering → SceneBuilder.addRetained"
  - "Scene 构建：ContainerLayer.buildScene → ui.SceneBuilder（各 Layer 子类的 addToScene）"
  - "Dart ↔ C++ 边界：ui.SceneBuilder.build → @Native 'SceneBuilder::build' → flutter::SceneBuilder::build → flutter::Scene（持有 flow::Layer 根）"
  - "DisplayList：DisplayListBuilder / DlCanvas 接口、DisplayList::Dispatch 的 DlOpReceiver 分发模式、为什么需要 retained DisplayList"
  - "光栅化分派：CompositorContext::ScopedFrame::Raster 在 aiks_context_ 有无时走 PaintLayerTreeImpeller / PaintLayerTreeSkia；LayerTree::Preroll + Paint"
  - "Impeller 侧：CanvasDlDispatcher（DlOpReceiver 实现）→ impeller::Canvas（Entity/InlinePassContext/EntityPassTarget）→ RenderPass 编码；Compiler 的离线 shader 编译"
  - "缓存：RasterCache（preroll 登记 + paint 命中）、DiffContext 的帧间差分与 partial repaint"
  - "Surface/后端选择：Surface::AcquireFrame、SurfaceFrame::Encode/Submit，Android 上 GL-Skia / GL-Impeller / VK-Impeller / Software 的选择点"
scope_out:
  - "Skia 内部实现（本树 engine/src/flutter/skia 只有 BUILD.gn/flutter_defines.gni/modules，Skia 源码由 DEPS 拉取，无法阅读）→ 一律进 unverifiable"
  - "Impeller 后端（Vulkan/Metal/GLES）的 GPU 命令细节、shader 具体生成的 SPIR-V/MSL"
  - "文本排版本身（Paragraph/TextPainter 的断行、字体回退）→ FLOW-09"
  - "帧调度与 vsync（SchedulerBinding、Animator 的 VsyncWaiter 时序）→ FLOW-05"
  - "Widget/Element 的 build 与复用 → FLOW-08"
  - "web_ui / CanvasKit 下的 renderer 替换 → FLOW-10"
entry_anchor: "RenderView @ packages/flutter/lib/src/rendering/view.dart:134"
exit_anchor:  "CompositorContext::ScopedFrame::PaintLayerTreeSkia @ engine/src/flutter/flow/compositor_context.cc:157"
handoff:
  - peer: FLOW-08
    direction: in
    anchor_id: "H-WIDGET-TO-RENDER"
    from: "flushLayout/flushCompositingBits/flushPaint 接手被 build 阶段写成脏的 RenderObject 子树"
    to:   "void WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-RENDER-TO-FRAME"
    from: "RenderView.compositeFrame 把 Scene 交给视图后，帧进入引擎的光栅化与提交"
    to:   "void Window.render @ engine/src/flutter/lib/ui/window.dart:379"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-RENDER-TO-TEXT"
    from: "RenderParagraph.paint 通过 PaintingContext.canvas 把文本 Op 录进 PictureLayer 的 DisplayList"
    to:   "RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329"
unverifiable:
  - "Skia 光栅化内部：本树 engine/src/flutter/skia 下仅有 BUILD.gn、flutter_defines.gni 与 modules/，Skia 源码由 DEPS 拉取（skia_revision=4d643caa4c109538b41e5ff54c5af25d0aef0164，未落盘），DlSkCanvasDispatcher 之后的 SkCanvas/SkSurface 行为无法在本树验证"
  - "GPU 实际执行结果：无 build 目录、无法编译或运行，所有关于「像素如何被写入 framebuffer」的结论止于命令录制与提交，不含实测 trace"
  - "性能数字：本文件只给算法层面的复杂度（如 flushPaint 按 depth 逆序、raster cache 的 access_threshold=3），未做 benchmark，量化收益不可验证"
  - "Impeller 的 Metal/GLES 后端：Vulkan 与 GLES 的 GPUSurface*Impeller 可在本树读到，Metal 后端（impeller/renderer/backend/metal）未逐文件核对，不同后端的 pass 合并策略差异未验证"
  - "Impeller shader 编译产物：impeller/compiler 会调用第三方编译后端生成后端 IR，真实的 SPIR-V/MSL 内容与优化在构建时产生，本树无产物"
  - "Android 真机上的后端自动选择结果（kImpellerAutoselect 会按 api_level 与 GPU 黑名单动态降级），黑名单数据在运行时下发，本树只见判据不见数据"
  - "partial repaint 的实际收益：FrameDamage 的计算依赖 SurfaceFrame::FramebufferInfo.existing_damage，由平台 embedder 提供，本树无法验证各平台是否真的填了有效 damage"
  - "RasterCache 在 Impeller 下的行为：GPUSurfaceGLImpeller/GPUSurfaceVulkanImpeller::EnableRasterCache 均返回 false，即 Impeller 路径实际关闭了 flow 侧 RasterCache；该结论来自读代码，未经运行确认"
open_questions:
  - "ContainerLayer.buildScene 里 _needsAddToScene 的清零位置（在 addToScene 之后而非之前）依赖「子层 addToScene 可能反向标脏父层」这一不变量，代码只给了注释没有断言，是否存在漏清导致的重录未验证"
  - "Layer.engineLayer 的 setter 在 _debugMutationsLocked 下生效，但 _addToSceneWithRetainedRendering 中 addRetained 分支不更新 engineLayer；当同一 Layer 子树既走 retained 又走重录时，engineLayer 的归属是否始终正确，缺少文档"
  - "markNeedsCompositingBitsUpdate 的向上传播在「自己曾是 repaint boundary、现在不是」时会短路（!_wasRepaintBoundary || !isRepaintBoundary 的条件），该分支的正确性只有注释论证，未见对应单测"
  - "CompositorContext::ScopedFrame::Raster 用 aiks_context_ 是否为 null 决定 Skia/Impeller，但 needs_save_layer（root_needs_readback && !surface_supports_readback）只在 Skia 分支被消费；Impeller 分支下 readback 需求是否由别处兜底未验证"
  - "PaintLayerTreeImpeller 与 PaintLayerTreeSkia 的差异只有 clip/saveLayer/Clear，二者都调 layer_tree.Paint；但 Impeller 的 canvas() 实际是 DisplayListBuilder（display_list_fallback），Clear 被省略是否导致首帧残留，无法在无运行环境下确认"
  - "RasterCacheKey 由 unique_id + type + 变换矩阵构成，滚动时矩阵平移变化会导致 key 变化；「滚动列表复用上一帧图片」在代码上依赖 integralTransform 对齐与缓存上限，实际命中率随滚动速度变化，无法给出阈值"
  - "DiffContext 只在 CompositorContext::BeginFrame 的 frame_damage 路径被调用（compositor_context.cc:35），若 surface 不支持 partial repaint 则整棵 Layer 树被 MarkSubtreeDirty；两条路径的性能差未见文档"
  - "SceneBuilder 的 layer_stack_ 永不弹出根层（PopLayer 只在 size()>1 时 pop），因此 Scene 的根永远是 ContainerLayer；若出现多个 root 层（例如两次 build 之间未清栈）会怎样，只有 FML_DCHECK(layer_stack_.size() >= 1)"
  - "Impeller 的 FirstPassDispatcher + CanvasDlDispatcher 两遍 Dispatch（dl_dispatcher.cc 中 DisplayListToTexture/RenderToTarget）在整帧路径上是否也做两遍，代码里只在离屏路径看到显式两遍，帧路径的两遍与否未确认"
---

# FLOW-06 渲染管线：从 Widget 到 GPU

> 版本口径：`master` @ `b83ab5fcd42`（`3.33.0-0.0.pre-8984-gb83ab5fcd42`）。
> 所有行号为本树 `grep -n` 实测。Dart 侧在 `packages/flutter/lib/src/rendering/`，引擎侧在 `engine/src/flutter/`。
> **本树没有 Skia 源码**：`engine/src/flutter/skia/` 只有 `BUILD.gn`、`flutter_defines.gni`、`modules/`；凡涉及 Skia 内部行为一律不写结论。

---

## 1. 一句话总览

一帧的渲染是**三次树遍历 + 一次跨界序列化**：`PipelineOwner` 先按 `depth` 顺序把脏 `RenderObject` 重新布局（约束向下、尺寸向上），再重算 compositing bits 决定「谁需要自己的 Layer」，然后按 `depth` **逆序**（最深优先）调用 `paint`，把绘制指令录进 `ui.PictureRecorder` 得到 `DisplayList`、把结构录成 `Layer` 树；最后 `RenderView.compositeFrame` 用 `ui.SceneBuilder` 把这棵 Dart Layer 树**一对一翻译**成引擎里的 `flow::Layer` 树（`flutter::Scene`），引擎在 raster 线程 preroll 后按 `aiks_context_` 是否有值二选一走 Skia 或 Impeller，把整棵树画进 `SurfaceFrame` 的 canvas，`Submit` 提交给 GPU。

---

## 2. 时序图

一次「某 `RenderObject` 被标脏」到像素上屏的全链路（`flushPaint` 之后的部分是引擎线程语义的简化，不代表真实线程切换点）：

```mermaid
sequenceDiagram
    autonumber
    participant RB as RendererBinding
    participant PO as PipelineOwner
    participant RO as RenderObject
    participant PC as PaintingContext
    participant LY as Layer 树 (Dart)
    participant SB as ui.SceneBuilder
    participant SC as flutter::Scene
    participant CC as CompositorContext::ScopedFrame
    participant LT as LayerTree
    participant DL as DisplayList
    participant GPU as Skia / Impeller
    participant SF as SurfaceFrame

    Note over RO: 之前某处 markNeedsLayout / markNeedsPaint
    RB->>PO: drawFrame()  (rendering/binding.dart:701)
    PO->>PO: flushLayout()  按 depth 升序 → layout()
    PO->>RO: layout(constraints)
    RO->>RO: _constraints = constraints
    RO->>RO: performLayout()  → size = ...（尺寸向上）
    PO->>PO: flushCompositingBits()  自底向上重算 _needsCompositing
    PO->>PO: flushPaint()  按 depth 逆序，只处理 _nodesNeedingPaint
    PO->>PC: repaintCompositedChild(node)
    PC->>PC: _startRecording() 新建 PictureLayer + PictureRecorder
    PC->>PC: canvas.drawXxx(...)  → 录入 DisplayList
    PC->>PC: paintChild → isRepaintBoundary ? _compositeChild : 直接画
    PC->>PC: stopRecordingIfNeeded() → Picture = recorder.endRecording()
    PC->>LY: appendLayer / pushLayer 组装 Layer 树
    RB->>RB: renderView.compositeFrame()  (view.dart:352)
    RB->>LY: layer.buildScene(builder)  (layer.dart:1117)
    LY->>SB: 每个 Layer.addToScene(builder)
    SB->>SB: addPicture / pushOffset / pushClipRect / addRetained
    SB->>SB: builder.build()  (compositing.dart:1073)
    SB->>SC: @Native 'SceneBuilder::build' → flutter::SceneBuilder::build
    SC->>SC: Scene 持有 flow::Layer 根（layer_tree_root_layer_）
    RB->>RB: _view.render(scene)  (view.dart:366 → window.dart:379)
    Note over CC: raster 线程
    CC->>SF: surface->AcquireFrame(size)  (surface.h:40)
    CC->>CC: AcquireFrame(gr_context, canvas, aiks_context)
    CC->>LT: Preroll → 收集 raster cache 条目 / state flags
    CC->>CC: Raster(): aiks_context_ ? PaintLayerTreeImpeller : PaintLayerTreeSkia
    CC->>LT: LayerTree::Paint  (layer_tree.cc:96)
    LT->>DL: DisplayListLayer::Paint → canvas->DrawDisplayList
    DL->>GPU: DisplayList::Dispatch(DlOpReceiver)
    Note over GPU: Skia: DlSkCanvasDispatcher → SkCanvas<br/>Impeller: CanvasDlDispatcher → impeller::Canvas → RenderPass
    GPU->>SF: 命令编码进 framebuffer
    SF->>SF: Submit()  (surface_frame.cc:63) → Present
```

---

## 3. 分阶段正文

### 3.1 阶段一：布局契约 —— 约束向下、尺寸向上

**做什么**

父节点把自己的 `constraints` 传给子节点（`child.layout(constraints)`），子节点在 `performLayout()` 里**自己**决定 `size`，父节点再从 `child.size` 读回结果。整个过程里 `constraints` 与 `size` 都是单向传递的：父不能改子的 `size`，子不能改父给的 `constraints`。

- `RenderObject.layout` 是唯一入口（[`packages/flutter/lib/src/rendering/object.dart:2797`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2797)）。它先算 relayout 边界：`_isRelayoutBoundary = !parentUsesSize || sizedByParent || constraints.isTight || parent == null`（[`object.dart:2850`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2850)），然后拿 `if (!_needsLayout && constraints == _constraints)` 做整棵子树的短路（[`object.dart:2851`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2851)）——**约束没变且不脏，直接 return，一个孩子都不碰**。
- 真正的约束落地在 `_constraints = constraints`（[`object.dart:2870`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2870)），随后 `performLayout()` 被调用（[`object.dart:2910`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2910)）。
- `RenderObject.performLayout` 是抽象声明（[`object.dart:3004`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3004)）；`RenderBox` 的默认实现只会在 `sizedByParent == false` 时抛错（[`packages/flutter/lib/src/rendering/box.dart:2881`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2881)），`sizedByParent == true` 时改走 `performResize()`（[`box.dart:2874`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2874)）。
- 「尺寸向上」的写入口只有一个：`RenderBox.size` 的 setter（[`box.dart:2318`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2318)），它断言调用者正在 `performLayout`（或 `sizedByParent` 时的 `performResize`），并在 debug 下用 `debugAssertDoesMeetConstraints()` 校验结果落在约束内。
- 约束不可变的语义落在 `BoxConstraints.isTight`（[`box.dart:377`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L377)）——tight 约束意味着子节点没有选择权，这也是 `layout` 能把 `constraints.isTight` 直接当成 relayout boundary 的原因。
- 典型的下行调用点：`RenderStack` 里 `child.layout(childConstraints, parentUsesSize: true)`（[`packages/flutter/lib/src/rendering/stack.dart:548`](../../../flutter/packages/flutter/lib/src/rendering/stack.dart#L548)）。`parentUsesSize: true` 是父节点在宣告「我会读你的 size」，因此子节点**不会**成为 relayout boundary。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `layout` | [`packages/flutter/lib/src/rendering/object.dart:2797`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2797) |
| `_isRelayoutBoundary` | [`packages/flutter/lib/src/rendering/object.dart:2850`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2850) |
| `_constraints` | [`packages/flutter/lib/src/rendering/object.dart:2870`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2870) |
| `performLayout` | [`packages/flutter/lib/src/rendering/object.dart:2910`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2910) |
| `performLayout` | [`packages/flutter/lib/src/rendering/object.dart:3004`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3004) |

**为什么这么设计**

`constraints == _constraints` 的短路是整条管线里收益最大的优化：滚动一个 `ListView` 时，视口约束不变，于是只有真正越界的子树被重排。把「是否 relayout boundary」压成 `!parentUsesSize || sizedByParent || isTight || parent == null` 这一个布尔，是为了让 `markNeedsLayout` 能沿父链**走到第一个 boundary 就停**（[`object.dart:2663`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2663) 起），把一次标脏的成本从 O(tree) 降到 O(depth)。

**常见误解**

- 「父节点可以设置子节点的 size」——不行。`size` 的 setter 只在自身 `performLayout`/`performResize` 期间合法，跨对象写会被断言拦下（[`box.dart:2318`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2318) 里的 `debugDoingThisResize`/`debugDoingThisLayout` 检查）。
- 「`constraints` 是建议值」——不是，是**硬边界**。`size` 超出会被 `debugAssertDoesMeetConstraints()` 报错；想要「尽量大」必须显式 `constraints.biggest`。
- 「`performLayout` 必须调 `super.performLayout()`」——不必；`RenderBox` 的默认实现只是为了给出可读的错误信息。

### 3.2 阶段二：flushLayout → flushCompositingBits → flushPaint 的三段式

**做什么**

`RendererBinding.drawFrame`（[`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)）按死顺序调三个 flush：

1. `rootPipelineOwner.flushLayout()`（[`object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139)）——按 `depth` 升序处理 `_nodesNeedingLayout`。
2. `rootPipelineOwner.flushCompositingBits()`（[`object.dart:1241`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1241)）——自底向上重算 `_needsCompositing`（[`object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231)）。
3. `rootPipelineOwner.flushPaint()`（[`object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295)）——把 `_nodesNeedingPaint` **按 depth 逆序排序**（[`object.dart:1320`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1320) 的注释「Sort the dirty nodes in reverse order (deepest first)」），最深的重绘边界先画。

顺序不能换：`needsCompositing` 的 getter 带 `assert(!_needsCompositingBitsUpdate)`（[`object.dart:3226`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3226)），在 bits 还没算干净时读它会直接断言失败；而 `paint` 里的 `pushClipRect`/`pushTransform` 都要读 `needsCompositing` 来决定「要不要新开一层」。所以必须是 layout 完 → bits 算完 → paint。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) |
| `flushLayout` | [`packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139) |
| `flushCompositingBits` | [`packages/flutter/lib/src/rendering/object.dart:1241`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1241) |
| `flushPaint` | [`packages/flutter/lib/src/rendering/object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295) |
| `_updateCompositingBits` | [`packages/flutter/lib/src/rendering/object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231) |

**为什么这么设计**

`flushPaint` 逆序（深→浅）是因为一个重绘边界可能被它的祖先包含：先画深的，浅的就能在 `_compositeChild` 里直接拿到已经更新好的子 Layer（[`object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271)），而不是反过来「父画到一半发现子没画」。

**常见误解**

- 「`flushPaint` 会遍历整棵树」——不会。它只遍历 `_nodesNeedingPaint`，即被 `markNeedsPaint` 加进来的重绘边界（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325)）。整棵树只有 `RenderView` 是天然的根边界。
- 「compositing bits 是每帧重算」——不是。只有被 `markNeedsCompositingBitsUpdate`（[`object.dart:3197`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3197)）标脏的节点才会进 `_nodesNeedingCompositingBitsUpdate`。

### 3.3 阶段三：RenderView —— 渲染树的根，也是它自己的 Layer 根

**做什么**

`RenderView`（[`packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134)）是整个渲染树的根，它有三重身份：布局约束的来源、`isRepaintBoundary` 恒为 true（[`view.dart:320`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L320)）、以及 Layer 树的持有者。

- 约束来自视图配置：`RenderView.constraints` 直接返回 `configuration.logicalConstraints`（[`view.dart:201`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L201)）。
- 首帧引导：`prepareInitialFrame()`（[`view.dart:255`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L255)）先 `scheduleInitialLayout()`，再 `scheduleInitialPaint(_updateMatricesAndCreateNewRootLayer())`；后者（[`view.dart:272`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L272)）创建一个 `TransformLayer` 作为**根 Layer**，`scheduleInitialPaint`（[`object.dart:3441`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3441)）把它塞进 `_layerHandle.layer` 并把 `RenderView` 加进 `_nodesNeedingPaint`。
- 它的 `paint` 只做一件事：`context.paintChild(child!, offset)`（[`view.dart:323`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L323)，调用在 [`view.dart:325`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L325)）——把子树的绘制委托给第一个子节点。
- 收尾：`compositeFrame()`（[`view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352)）建 `ui.SceneBuilder`（[`view.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L361) 用的是 `RendererBinding.createSceneBuilder`，见 [`binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381)），`layer!.buildScene(builder)`，然后 `_view.render(scene, ...)`（[`view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366)）把 Scene 交给视图，最后 `scene.dispose()`。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `RenderView` | [`packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134) |
| `renderViewConstraints` 的取值 | [`packages/flutter/lib/src/rendering/view.dart:201`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L201)（`constraints` getter，符号名同名） |
| `prepareInitialFrame` | [`packages/flutter/lib/src/rendering/view.dart:255`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L255) |
| `_updateMatricesAndCreateNewRootLayer` | [`packages/flutter/lib/src/rendering/view.dart:272`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L272) |
| `isRepaintBoundary` | [`packages/flutter/lib/src/rendering/view.dart:320`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L320) |
| `paint` | [`packages/flutter/lib/src/rendering/view.dart:323`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L323) |
| `compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) |
| `buildScene` | [`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117) |

**为什么这么设计**

`RenderView` 必须是 repaint boundary，否则 `markNeedsPaint` 在没有父节点时会走到「root of render tree and not a repaint boundary」的兜底分支（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325) 起，注释明确说「Trees rooted at a RenderView do not go through this code path because RenderViews are repaint boundaries」）。把根做成边界，`flushPaint` 就永远有一个确定的起点。

Root Layer 用 `TransformLayer` 而不是 `ContainerLayer`，是为了把设备像素比与视图变换一次性烘焙进根矩阵，之后所有子 Layer 坐标都在逻辑像素空间里。

**常见误解**

- 「`RenderView.paint` 会画背景」——不会。它只委托子节点；背景由 `RenderDecoratedBox`/`ColoredBox` 之类的叶子提供。
- 「`compositeFrame` 是 GPU 上传」——不是。它只是把 Dart Layer 树翻译成引擎 Layer 树（`Scene`）。真正光栅化发生在 raster 线程的 `CompositorContext::ScopedFrame::Raster`。
- 「`RenderView` 由 `runApp` 直接创建」——现在不是。`runApp` → `attachRootWidget`（[`packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718)）→ `attachToBuildOwner`（[`widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731)）挂 `RootWidget`；`RenderView` 由 `_RawViewInternal.createRenderObject`（[`packages/flutter/lib/src/widgets/view.dart:485`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L485)）创建，`_RawViewElement.insertRenderObjectChild`（[`widgets/view.dart:630`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L630)）里 `renderObject.child = child` 把内容挂上去。

### 3.4 阶段四：PaintingContext —— 绘制指令怎么落成 Layer

**做什么**

`PaintingContext`（[`packages/flutter/lib/src/rendering/object.dart:96`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L96)）持有一个 `_containerLayer` 与一个可选的录制器。

- `canvas` getter（[`object.dart:353`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L353)）懒启动录制：`_startRecording()`（[`object.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L361)）新建 `PictureLayer(estimatedBounds)`、新建 `ui.PictureRecorder`、用 `RendererBinding.createCanvas` 包成 `Canvas`，然后 `_containerLayer.append(_currentLayer!)`。**一个 `PictureLayer` 对应一段连续的画布录制，而不是一个 `RenderObject`**。
- `stopRecordingIfNeeded()`（[`object.dart:397`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L397)）在切层前必须调用：`_currentLayer!.picture = _recorder!.endRecording()`，把 `Picture` 封进 `PictureLayer`。
- `paintChild`（[`object.dart:251`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L251)）是分叉点：

  ```
  if (child.isRepaintBoundary) { stopRecordingIfNeeded(); _compositeChild(child, offset); }
  else if (child._wasRepaintBoundary) { ... }   // 以前是，现在不是 → 复用/丢弃旧 Layer
  else { child._paintWithContext(this, offset); }   // 直接画进当前 canvas
  ```
- `_compositeChild`（[`object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271)）决定是重画还是只更新属性：`if (child._needsPaint || !child._wasRepaintBoundary) repaintCompositedChild(child, ...)`，否则只在 `_needsCompositedLayerUpdate` 时 `updateLayerProperties(child)`（[`object.dart:201`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L201)，走 `updateCompositedLayer`，[`object.dart:3115`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3115)）。最后 `appendLayer(childOffsetLayer)`。
- `pushLayer`（[`object.dart:506`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L506)）用于「我需要一层包住后续所有绘制」：先 `stopRecordingIfNeeded()`，`appendLayer(childLayer)`，再 `createChildContext` 在子 `ContainerLayer` 上继续画，最后 `childContext.stopRecordingIfNeeded()`。
- `pushClipRect`/`pushTransform`/`pushOpacity` 都带 `needsCompositing` 参数：为 true 才真的 `pushLayer`，否则退化成 canvas 的 `save/clipRect`、`save/transform`、`saveLayer`（[`object.dart:573`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L573)、[`object.dart:790`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L790)、[`object.dart:838`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L838)）。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `PaintingContext` | [`packages/flutter/lib/src/rendering/object.dart:96`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L96) |
| `_compositeChild` | [`packages/flutter/lib/src/rendering/object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271) |
| `appendLayer` | [`packages/flutter/lib/src/rendering/object.dart:306`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L306) |
| `canvas` | [`packages/flutter/lib/src/rendering/object.dart:353`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L353) |
| `_startRecording` | [`packages/flutter/lib/src/rendering/object.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L361) |
| `stopRecordingIfNeeded` | [`packages/flutter/lib/src/rendering/object.dart:397`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L397) |
| `pushLayer` | [`packages/flutter/lib/src/rendering/object.dart:506`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L506) |
| `pushClipRect` | [`packages/flutter/lib/src/rendering/object.dart:573`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L573) |
| `pushTransform` | [`packages/flutter/lib/src/rendering/object.dart:790`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L790) |
| `pushOpacity` | [`packages/flutter/lib/src/rendering/object.dart:838`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L838) |

**为什么这么设计**

这里就是「RenderObject 树 ≠ Layer 树」的根源。一个不是边界的 `RenderObject` 只是往**同一个** `PictureLayer` 的 canvas 里追加指令，它在 Layer 树上完全不存在；只有边界（或 `alwaysNeedsCompositing`）才会切一刀，产生新的 Layer 子树。这样 Layer 树的节点数 ≈ 边界数，而不是 ≈ 节点数。

`stopRecordingIfNeeded` 的语义是「本段录制结束，之后要么开新段，要么插一层」——所以任何 `pushLayer`/`addLayer` 之前都必须停录，否则顺序会错。

**常见误解**

- 「每个 `RenderObject` 有一个 Layer」——错，见上。`RenderBox` 只有 6 个地方会主动开层（`RenderOpacity`/`RenderAnimatedOpacity`/`RenderClip*`/`RenderTransform`/`RenderShaderMask`/`RenderBackdropFilter` 等），并且还要 `needsCompositing` 为真才开出真 Layer。
- 「`pushLayer` 每帧都新建 Layer 对象」——不一定。`pushClipRect` 之类都接受 `oldLayer`（[`object.dart:573`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L573) 的参数），`oldLayer ?? ClipRectLayer()` 才会新建；传入旧 Layer 就复用，这也是 retained rendering 的基础。

### 3.5 阶段五：什么时候新建 Layer —— compositing bits 与三个判据

**做什么**

三个判据层层递进：

1. `isRepaintBoundary`（默认 false，[`object.dart:3069`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3069)）：这个节点是否需要**独立的重绘单元**。为 true 时它拥有自己的 `_layerHandle.layer`，`markNeedsPaint` 只把自己加进 `_nodesNeedingPaint` 就停（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325)），不会波及祖先。
2. `alwaysNeedsCompositing`（默认 false，[`object.dart:3090`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3090)）：这个节点**每帧都**需要一层（比如非 0/1 的透明度、变换、着色器遮罩）。`RenderOpacity` 的 `alwaysNeedsCompositing` 是 `child != null && _alpha > 0`（[`packages/flutter/lib/src/rendering/proxy_box.dart:897`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L897)），而它的 `isRepaintBoundary` 直接返回 `alwaysNeedsCompositing`（[`proxy_box.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L900)）——**不透明度动画的边界身份是随 alpha 变化的**。
3. `needsCompositing`（[`object.dart:3226`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3226)）：「我或我的后代里有需要合成的」。初值在构造函数里写死：`_needsCompositing = isRepaintBoundary || alwaysNeedsCompositing`（[`object.dart:1994`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1994)）；之后由 `markNeedsCompositingBitsUpdate`（[`object.dart:3197`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3197)）标脏、`_updateCompositingBits`（[`object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231)）自底向上重算：

   ```
   _needsCompositing = false;
   visitChildren(... if (child.needsCompositing) _needsCompositing = true; ...);
   if (isRepaintBoundary || alwaysNeedsCompositing) _needsCompositing = true;
   ```

   并且中点还有一个特例：如果某个节点**曾经**是边界现在不是（`!isRepaintBoundary && _wasRepaintBoundary`），会清 `_needsPaint`、从 `_nodesNeedingPaint` 里摘掉自己、再 `markNeedsPaint()`，目的是「给它在新的祖先下重新找一个可绘制的起点」（[`object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231) 内的注释）。

`needsCompositing` 向上传播的短路在 `markNeedsCompositingBitsUpdate` 里：遇到「自己不是边界且父也不是边界」就继续往上传；一旦父是边界就停（因为边界以上的重算不影响它的 `_needsCompositing`）。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `isRepaintBoundary` | [`packages/flutter/lib/src/rendering/object.dart:3069`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3069) |
| `alwaysNeedsCompositing` | [`packages/flutter/lib/src/rendering/object.dart:3090`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3090) |
| `markNeedsCompositingBitsUpdate` | [`packages/flutter/lib/src/rendering/object.dart:3197`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3197) |
| `needsCompositing` | [`packages/flutter/lib/src/rendering/object.dart:3226`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3226) |
| `_updateCompositingBits` | [`packages/flutter/lib/src/rendering/object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231) |
| `_needsCompositing` 初值 | [`packages/flutter/lib/src/rendering/object.dart:1994`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1994) |
| `RenderRepaintBoundary.isRepaintBoundary` | [`packages/flutter/lib/src/rendering/proxy_box.dart:3479`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L3479) |
| `RenderOpacity.alwaysNeedsCompositing` | [`packages/flutter/lib/src/rendering/proxy_box.dart:897`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L897) |
| `RenderOpacity.isRepaintBoundary` | [`packages/flutter/lib/src/rendering/proxy_box.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L900) |

**为什么这么设计**

「边界」和「需要合成」被拆成两个位，是因为它们的生命周期不同：`isRepaintBoundary` 一般由类型决定（编译期常量性质），`alwaysNeedsCompositing` 可能随属性变化（透明度从 1.0 变 0.5 时才需要一层）。把「是否边界」和「是否需要层」解耦，`markNeedsPaint` 才能在属性变化时只标脏自己而不重算整条祖先链。

**对话式回答：RenderObject 树与 Layer 树是一一对应的吗？**

**不是。** 映射规则是：`isRepaintBoundary || alwaysNeedsCompositing` 的节点在 Layer 树上有一个对应节点（`OffsetLayer` 及其子类）；其余节点不产生 Layer，只往当前的 `PictureLayer` 里追加绘制指令。不对应时的隔离机制是**重绘边界 + `_nodesNeedingPaint` 队列**：

- 一个非边界节点被 `markNeedsPaint`（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325)），会沿父链向上找第一个 `isRepaintBoundary && _wasRepaintBoundary` 的祖先，把自己挂到它的重绘范围内——注意实现上是**父节点递归调用 `parent.markNeedsPaint()`**，最终只有那个边界进 `_nodesNeedingPaint`。
- `flushPaint` 只对队列里的边界调 `repaintCompositedChild`，`_compositeChild` 里 `child._needsPaint` 为 false 的子树**整棵跳过**（[`object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271)），其 `PictureLayer.picture` 原样保留，`SceneBuilder.addRetained` 直接复用（见 3.7）。
- 所以「隔离」不是靠空间上的分块，而是靠「脏标记向上收敛到边界 + Layer 复用」。

**常见误解**

- 「`RepaintBoundary` 一定省性能」——不一定，见下面的代价/收益分析。
- 「`needsCompositing` 为 true 就会新建 Layer」——不会。它只是告诉祖先「我这里有层」，使得祖先的 clip/transform 走 `pushLayer` 而不是 canvas 的 `clipRect`/`transform`；真正建层的是叶子自己那次 `pushLayer`。

**对话式回答：repaint boundary 的代价与收益分别落在哪几行代码？**

收益：

- `markNeedsPaint`（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325)）里 `if (isRepaintBoundary && _wasRepaintBoundary) { owner!._nodesNeedingPaint.add(this); return; }` ——**脏标记在这里被截断**，不再向父传播。这是收益的核心一行。
- `flushPaint`（[`object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295)）只遍历 `_nodesNeedingPaint`；`_compositeChild`（[`object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271)）在 `child._needsPaint == false` 时直接 `appendLayer(childOffsetLayer)`，整棵子树零成本复用。
- Dart 侧复用在 `Layer._addToSceneWithRetainedRendering`（[`packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696)）：`if (!_needsAddToScene && _engineLayer != null) { builder.addRetained(_engineLayer!); return; }`（[`layer.dart:708`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L708)）——引擎侧连 Layer 对象都不重建。

代价：

- 多一次 `PictureRecorder` 与一个 `PictureLayer`：`_startRecording`（[`object.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L361)）每个边界至少一次分配；`stopRecordingIfNeeded`（[`object.dart:397`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L397)）每段录制一次 `endRecording()`。
- 多一次离屏目标（当边界内容需要被合成时）：Skia 侧落成 `saveLayer`，Impeller 侧落成 `EntityPassTarget`（[`engine/src/flutter/impeller/entity/entity_pass_target.h:15`](../../../flutter/engine/src/flutter/impeller/entity/entity_pass_target.h#L15)）+ `InlinePassContext`（[`engine/src/flutter/impeller/entity/inline_pass_context.h:17`](../../../flutter/engine/src/flutter/impeller/entity/inline_pass_context.h#L17)），即一次额外的 render pass 与一次纹理往返。
- 多一层 `OffsetLayer` 的坐标间接：`OffsetLayer.addToScene`（[`layer.dart:1497`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1497)）注释明说「为了 retained rendering，不把 offset 下推给每个叶子，否则改一个高层的 offset 会级联到太多叶子」——代价是每次绘制多一层变换。
- 引擎侧多一次 `preroll` 期的 cache item 登记与 `paint` 期的 `RasterCache::Draw` 查表（[`engine/src/flutter/flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109)）。

**结论**：边界把「重绘成本」从 O(子树) 换成 O(1) 查找 + 一次离屏合成，只有当子树足够大、且重绘频率足够高（滚动、动画）时才划算。`ListView` 的每个 item 加 `RepaintBoundary` 是收益最大化场景；给一个 `Text` 加边界就是纯亏。

### 3.6 阶段六：Layer 树 → SceneBuilder（Dart 侧序列化）

**做什么**

`ContainerLayer.buildScene`（[`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117)）是整棵树的序列化入口：

```
updateSubtreeNeedsAddToScene();
addToScene(builder);
if (subtreeHasCompositionCallbacks) _fireCompositionCallbacks(includeChildren: true);
_needsAddToScene = false;
final ui.Scene scene = builder.build();   // layer.dart:1127
```

每个 Layer 子类的 `addToScene` 都是「push 自己 → 递归子节点 → pop」的形状：

- `PictureLayer.addToScene`（[`layer.dart:893`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L893)）：`builder.addPicture(Offset.zero, picture!, ...)`（[`layer.dart:895`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L895)）——**DisplayList 在这里跨过 Dart/C++ 边界**。
- `OffsetLayer.addToScene`（[`layer.dart:1497`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1497)）：`builder.pushOffset(...)` + `addChildrenToScene(builder)` + `builder.pop()`。
- `ClipRectLayer.addToScene`（[`layer.dart:1657`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1657)）：`builder.pushClipRect(clipRect!, clipBehavior: ..., oldLayer: ...)`。
- `TransformLayer.addToScene`（[`layer.dart:2067`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2067)）：`builder.pushTransform(_lastEffectiveTransform!.storage, oldLayer: ...)`。
- `OpacityLayer.addToScene`（[`layer.dart:2161`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2161)）：`builder.pushOpacity(realizedAlpha, offset: offset, ...)`。
- `ContainerLayer.addChildrenToScene`（[`layer.dart:1368`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1368)）对每个孩子调 `_addToSceneWithRetainedRendering`（[`layer.dart:1371`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1371)）。

`Layer` 基类（[`layer.dart:144`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L144)）的 `addToScene` 是抽象（[`layer.dart:694`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L694)），`_needsAddToScene` 由 `markNeedsAddToScene()`（[`layer.dart:377`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L377)）置脏，属性 setter 里调用。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `Layer` | [`packages/flutter/lib/src/rendering/layer.dart:144`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L144) |
| `markNeedsAddToScene` | [`packages/flutter/lib/src/rendering/layer.dart:377`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L377) |
| `addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:694`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L694) |
| `_addToSceneWithRetainedRendering` | [`packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696) |
| `PictureLayer` | [`packages/flutter/lib/src/rendering/layer.dart:824`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L824) |
| `PictureLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:893`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L893) |
| `ContainerLayer` | [`packages/flutter/lib/src/rendering/layer.dart:1076`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1076) |
| `addChildrenToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1368`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1368) |
| `OffsetLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1497`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1497) |
| `ClipRectLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1657`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1657) |
| `TransformLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:2067`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2067) |
| `OpacityLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:2161`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2161) |

**为什么这么设计**

`buildScene` 必须在 `addToScene` **之后**才清 `_needsAddToScene`（[`layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117) 附近的注释明确说明：因为 `addToScene` 会调子节点，子节点可能反向标脏父节点）。同时 `buildScene` 放在 `ContainerLayer` 而不是 `PipelineOwner`，是为了让**子树**也能单独出 Scene——`OffsetLayer.toImage`（同文件 `_createSceneForImage`）就是同一个入口。

`addRetained` 是跨帧复用的关键：只要某层这一帧没脏，就把上一帧的**引擎 side Layer**（`engineLayer`）直接交给 SceneBuilder，避免重新构造 C++ 对象与重新遍历其子树。

**常见误解**

- 「`buildScene` 每帧全量重建 C++ Layer」——不是。没脏的子树走 `addRetained`，C++ 侧只是把已有的 `fml::RefPtr<Layer>` 再挂一次。
- 「`engineLayer` 是 Layer 的一个字段」——是 `Layer.engineLayer`（getter/setter 在 [`layer.dart:440`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L440)、[`layer.dart:449`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L449) 附近），它持有 Dart 侧的 `ui.EngineLayer` 句柄，真正的 `flow::Layer` 由 `EngineLayer::MakeRetained`（[`engine/src/flutter/lib/ui/painting/engine_layer.h:21`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L21)）关联。

### 3.7 阶段七：SceneBuilder 的 C++ 侧 —— Layer 树真的成了 `flow::Layer`

**做什么**

Dart 的 `ui.SceneBuilder` 是 `_NativeSceneBuilder`（[`engine/src/flutter/lib/ui/compositing.dart:593`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L593)），每个方法都是 `@Native` 转发：

- `SceneBuilder` 抽象类在 [`engine/src/flutter/lib/ui/compositing.dart:259`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L259)，`Scene build();` 声明在 [`compositing.dart:590`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L590)。
- `_NativeSceneBuilder()` 调 `@Native 'SceneBuilder::Create'`（[`compositing.dart:599`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L599)），对应 `flutter::SceneBuilder::Create`（[`engine/src/flutter/lib/ui/compositing/scene_builder.h:31`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.h#L31)）。
- `addPicture` 转发到 [`compositing.dart:1028`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1028) 的 `external void _addPicture(...)`，C++ 侧 `SceneBuilder::addPicture`（[`scene_builder.cc:236`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L236)）把 `Picture::display_list()`（[`engine/src/flutter/lib/ui/painting/picture.h:28`](../../../flutter/engine/src/flutter/lib/ui/painting/picture.h#L28)）包成 `flutter::DisplayListLayer` 再 `AddLayer`。
- `pushClipRect`/`pushTransform`/`pushOpacity` 各建一个对应的 `flow` Layer（例如 `SceneBuilder::pushTransform` 在 [`scene_builder.cc:43`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L43) 建的是 `flutter::TransformLayer`），`EngineLayer::MakeRetained` 把 C++ 对象绑回 Dart 句柄，`AssignOldLayer` 接上上一帧的身份用于 diff。
- `layer_stack_` 的维护：`SceneBuilder::AddLayer`（[`scene_builder.cc:302`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L302)）、`PushLayer`（[`scene_builder.cc:310`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L310)）、`PopLayer`（[`scene_builder.cc:315`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L315)）。`PopLayer` 只在 `size() > 1` 时弹，**根层永不弹出**。
- `SceneBuilder::build`（[`scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)）取出 `layer_stack_[0]`（`std::shared_ptr<flutter::Layer>`）交给 `Scene::create`（[`engine/src/flutter/lib/ui/compositing/scene.cc:27`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L27)）。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `SceneBuilder` | [`engine/src/flutter/lib/ui/compositing.dart:259`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L259) |
| `_NativeSceneBuilder` | [`engine/src/flutter/lib/ui/compositing.dart:593`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L593) |
| `_addPicture` | [`engine/src/flutter/lib/ui/compositing.dart:1028`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1028) |
| `SceneBuilder::Create` | [`engine/src/flutter/lib/ui/compositing/scene_builder.h:31`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.h#L31) |
| `SceneBuilder::pushTransform` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:43`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L43) |
| `SceneBuilder::addPicture` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:236`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L236) |
| `SceneBuilder::build` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294) |
| `SceneBuilder::AddLayer` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:302`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L302) |
| `SceneBuilder::PushLayer` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:310`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L310) |
| `EngineLayer` | [`engine/src/flutter/lib/ui/painting/engine_layer.h:15`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L15) |
| `MakeRetained` | [`engine/src/flutter/lib/ui/painting/engine_layer.h:21`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L21) |

**为什么这么设计**

SceneBuilder 是**命令式栈式 API**（`push*` / `pop` / `addPicture`），而不是声明式传一棵树。原因是栈式 API 与「paint 期间按 DFS 顺序边走边录」天然同构：Dart 侧 `addToScene` 的递归本身就是 DFS，栈式协议不需要额外构造中间树，也不需要一次性把整棵树序列化成参数。代价是必须保证 push/pop 严格配对——`PopLayer` 的「根层不弹」就是这条不变量。

`AssignOldLayer` + `original_layer_id_`（[`engine/src/flutter/flow/layers/layer.h:132`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L132)）把「新一帧的 Layer 对象」与「上一帧的 Layer」通过 **id 而非指针**关联，这样即使上一帧的 Layer 已被销毁，也能判断可否 diff。

**常见误解**

- 「`SceneBuilder` 会做渲染」——完全不。它只建对象。
- 「`pushOffset` 会建 `OffsetLayer`」——不会。`SceneBuilder::pushOffset`（[`engine/src/flutter/lib/ui/compositing/scene_builder.cc:58`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L58)）建的是 `flutter::TransformLayer`（内部装一个平移矩阵），flow 侧没有 `OffsetLayer`。

### 3.8 阶段八：DisplayList —— 为什么不是直接录 SkCanvas

**做什么**

录制阶段 Dart 侧用的是 `ui.PictureRecorder` + `Canvas`（`_startRecording`，[`object.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L361)；`endRecording` 在 [`engine/src/flutter/lib/ui/painting.dart:8664`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8664)）。产物是一个 `Picture`，其 C++ 侧本质是 `sk_sp<DisplayList>`（[`engine/src/flutter/lib/ui/painting/picture.h:28`](../../../flutter/engine/src/flutter/lib/ui/painting/picture.h#L28)）。

DisplayList 的构造与消费：

- 构造：`DisplayListBuilder`（[`engine/src/flutter/display_list/dl_builder.h:27`](../../../flutter/engine/src/flutter/display_list/dl_builder.h#L27)）实现 `DlCanvas`（[`display_list/dl_canvas.h:32`](../../../flutter/engine/src/flutter/display_list/dl_canvas.h#L32)）——**`DlCanvas` 是 Skia `SkCanvas` 的同构替代接口**（头文件注释自述「The interface resembles closely the familiar |SkCanvas| interface」）。`Build()` 在 [`display_list/dl_builder.cc:161`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L161)，收尾时把未闭合的 save 栈全部 restore，再固化 op 数组、bounds、r-tree、depth。
- 嵌套：`DisplayListBuilder::DrawDisplayList`（[`dl_builder.cc:1763`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L1763)）把子 DisplayList 作为一个 op 塞进来（`Push<DrawDisplayListOp>` 在 [`dl_builder.cc:1794`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L1794)），因此 DisplayList 是**可嵌套**的树，不是一个平铺指令流。
- 消费：`DisplayList::Dispatch(DlOpReceiver&)`（[`display_list/display_list.h:276`](../../../flutter/engine/src/flutter/display_list/display_list.h#L276)）把每个 op 回放给实现了 `DlOpReceiver`（[`display_list/dl_op_receiver.h:90`](../../../flutter/engine/src/flutter/display_list/dl_op_receiver.h#L90)）的对象。`DlOpReceiver::drawDisplayList`（[`dl_op_receiver.h:362`](../../../flutter/engine/src/flutter/display_list/dl_op_receiver.h#L362)）递归处理嵌套。这就是**访问者 / dispatcher 模式**——DisplayList 自己不知道是被 Skia 画还是被 Impeller 画。
- 属性标志：`DisplayListAttributeFlags`（[`display_list/dl_op_flags.h:163`](../../../flutter/engine/src/flutter/display_list/dl_op_flags.h#L163)）为每个 op 声明「是否几何、是否用 mask filter、是否需要 saveLayer」等，供 bounds 累加与「能否把 opacity 下推」判定使用；`DisplayList::can_apply_group_opacity()`（[`display_list/display_list.h:307`](../../../flutter/engine/src/flutter/display_list/display_list.h#L307)）就是这套标志的产物，它让 `OpacityLayer` 能把透明度下推给子 op 而不必 `saveLayer`。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `DlCanvas` | [`engine/src/flutter/display_list/dl_canvas.h:32`](../../../flutter/engine/src/flutter/display_list/dl_canvas.h#L32) |
| `DisplayListBuilder` | [`engine/src/flutter/display_list/dl_builder.h:27`](../../../flutter/engine/src/flutter/display_list/dl_builder.h#L27) |
| `DisplayListBuilder::Build` | [`engine/src/flutter/display_list/dl_builder.cc:161`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L161) |
| `DisplayListBuilder::DrawDisplayList` | [`engine/src/flutter/display_list/dl_builder.cc:1763`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L1763) |
| `DisplayList::Dispatch` | [`engine/src/flutter/display_list/display_list.h:276`](../../../flutter/engine/src/flutter/display_list/display_list.h#L276) |
| `DlOpReceiver` | [`engine/src/flutter/display_list/dl_op_receiver.h:90`](../../../flutter/engine/src/flutter/display_list/dl_op_receiver.h#L90) |
| `DisplayListAttributeFlags` | [`engine/src/flutter/display_list/dl_op_flags.h:163`](../../../flutter/engine/src/flutter/display_list/dl_op_flags.h#L163) |
| `DlSkCanvasAdapter` | [`engine/src/flutter/display_list/skia/dl_sk_canvas.h:23`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_canvas.h#L23) |

**为什么这么设计**

如果直接录 `SkCanvas`，录下来的产物就是 Skia 私有的 `SkPicture`，那么：

1. **无法双后端**。Impeller 要复用同一份录制结果，就必须能自己「重放」这些指令——`DlOpReceiver` 提供了这个重放接口，Skia 与 Impeller 各实现一份（`DlSkCanvasDispatcher` 与 `CanvasDlDispatcher`）。
2. **无法做 retained / 缓存复用**。DisplayList 带 `op_count()`、`total_depth()`、`GetBounds()`、r-tree（[`display_list.h:288`](../../../flutter/engine/src/flutter/display_list/display_list.h#L288)、[`display_list.h:292`](../../../flutter/engine/src/flutter/display_list/display_list.h#L292)、[`display_list.h:296`](../../../flutter/engine/src/flutter/display_list/display_list.h#L296)），这些元数据让引擎能判断「这段内容值不值得缓存」「能不能被裁掉」。`SkPicture` 不暴露等价信息。
3. **无法做帧间差分**。`DiffContext` 要按 paint region 比对两帧 Layer 树，需要的是稳定的 DisplayList 身份（`RasterCacheKeyID`）与可查询的 bounds，而不是 Skia 内部对象。
4. **线程**。DisplayList 是「录制在 UI 线程、回放在 raster 线程」的载体；它被设计成不可变（`DisplayList : public SkRefCnt`，[`display_list.h:270`](../../../flutter/engine/src/flutter/display_list/display_list.h#L270)），跨线程共享无需加锁。

**常见误解**

- 「DisplayList 是 Flutter 自己实现的光栅器」——不是。它只是**指令容器 + 分发协议**，真正的光栅化仍然交给 Skia 或 Impeller。
- 「一个 `PictureLayer` 一个 DisplayList，一棵树只有一个 DisplayList」——两者都不对：一个 `PictureLayer` 对应一段录制（一个 DisplayList），而 DisplayList 之间可以通过 `DrawDisplayList` op 嵌套。
- 「DisplayList 一定比 SkPicture 快」——本树无法验证性能，只能说它解锁了缓存与双后端。

### 3.9 阶段九：引擎侧 preroll + paint，Skia / Impeller 的分派点

**做什么**

raster 线程的入口链路（按调用顺序）：

1. `Rasterizer::Draw`（[`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)）→ `surface_->AcquireFrame(...)`（[`rasterizer.cc:784`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L784)，接口在 [`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)）。
2. `compositor_context_->AcquireFrame(gr_context, root_surface_canvas, ..., surface_->GetAiksContext().get())`（[`rasterizer.cc:797`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L797)）。**`aiks_context` 是否为 null 从这里就决定了后面走哪条路**。
3. `compositor_frame->Raster(layer_tree, ignore_raster_cache, damage)`（[`rasterizer.cc:840`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L840)，实现 [`engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114)）。
4. `Raster` 里先 `layer_tree.Preroll(...)`（[`engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28)）做一遍**只读遍历**：算 bounds、收集 raster cache 条目、传播 `renderable_state_flags`、判断 `surface_needs_readback`。
5. 分派（[`compositor_context.cc:148`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L148) 起的 if/else）：

   ```
   if (aiks_context_) PaintLayerTreeImpeller(layer_tree, clip_rect, ignore_raster_cache);
   else              PaintLayerTreeSkia(layer_tree, clip_rect, needs_save_layer, ignore_raster_cache);
   ```

6. 两个 `PaintLayerTree*` 的差别（[`compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157) 与 [`compositor_context.cc:183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L183)）：Skia 侧会 `canvas()->ClipRect` + （必要时）`canvas()->SaveLayer` + `canvas()->Clear(kTransparent)`；Impeller 侧只 `ClipRect`，**不 Clear、不 SaveLayer**（透明度与合成在 Impeller 自己的 pass 体系里做）。两者最后都调同一个 `layer_tree.Paint(*this, ignore_raster_cache)`。
7. `LayerTree::Paint`（[`layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96)）：`RasterCache::EvictUnusedCacheEntries()` → `TryToRasterCache(...)`（[`layer_tree.cc:138`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L138)）→ `root_layer_->Paint(context)`（[`layer_tree.cc:143`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L143)）。
8. Layer 逐个绘制：`ContainerLayer::Paint`（[`engine/src/flutter/flow/layers/container_layer.cc:116`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L116)）→ `PaintChildren`（[`container_layer.cc:169`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L169)）；叶子 `DisplayListLayer::Paint`（[`engine/src/flutter/flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109)）在 raster cache 未命中时调 `context.canvas->DrawDisplayList(display_list_, opacity)`（[`display_list_layer.cc:134`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L134)）。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `Surface::AcquireFrame` | [`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40) |
| `Surface::EnableRasterCache` | [`engine/src/flutter/flow/surface.h:52`](../../../flutter/engine/src/flutter/flow/surface.h#L52) |
| `Surface::GetAiksContext` | [`engine/src/flutter/flow/surface.h:54`](../../../flutter/engine/src/flutter/flow/surface.h#L54) |
| `Rasterizer::Draw` | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) |
| `CompositorContext::ScopedFrame::Raster` | [`engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114) |
| `PaintLayerTreeImpeller` | [`engine/src/flutter/flow/compositor_context.cc:149`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L149) |
| `PaintLayerTreeSkia` | [`engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157) |
| `PaintLayerTreeImpeller` | [`engine/src/flutter/flow/compositor_context.cc:183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L183) |
| `LayerTree` | [`engine/src/flutter/flow/layers/layer_tree.h:22`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L22) |
| `LayerTree::Preroll` | [`engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28) |
| `LayerTree::Paint` | [`engine/src/flutter/flow/layers/layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96) |
| `ContainerLayer::Paint` | [`engine/src/flutter/flow/layers/container_layer.cc:116`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L116) |
| `ContainerLayer::PaintChildren` | [`engine/src/flutter/flow/layers/container_layer.cc:169`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L169) |
| `DisplayListLayer::Paint` | [`engine/src/flutter/flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109) |

**为什么这么设计**

preroll 与 paint 分离，是为了在真正发绘制命令之前拿到整棵树的全局信息：`surface_needs_readback`（有 `BackdropFilter` 或平台视图时才需要读回，此时 Skia 侧要 `saveLayer`）、`renderable_state_flags`（哪些祖先属性可以下推给孩子而不必开离屏层）、raster cache 候选。这些信息只能自底向上聚合，而绘制只能自顶向下进行，所以必须两遍。

**常见误解**

- 「preroll 是空跑，纯浪费」——不是。raster cache 的命中和 `can_apply_group_opacity` 的下推都依赖 preroll 的结论。
- 「Skia 和 Impeller 在这里就开始不同了」——不是。**分派点在 `Raster` 的 if 上**，而 `LayerTree::Paint` 与 `Layer::Paint` 是两条路共用的；真正的差异在更下层（`canvas` 的实现 + `DrawDisplayList` 的实现）。

### 3.10 阶段十：Impeller —— 谁来替代 SkCanvas，粒度是什么

**做什么**

Impeller 路径下 `canvas()` 返回的 `DlCanvas*` 并不是 `DlSkCanvasAdapter`，而是 `DisplayListBuilder`：`SurfaceFrame` 的构造里，`surface_` 为 null 且有 `display_list_fallback` 时，`dl_builder_ = sk_make_sp<DisplayListBuilder>(...)` 并把 `canvas_` 指过去（[`engine/src/flutter/flow/surface_frame.cc:48`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L48)）。Impeller 的各 GPU surface 都传 `display_list_fallback = true`（`GPUSurfaceGLImpeller::AcquireFrame` @ [`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:51`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L51) 的实现里，构造参数在 `:137`；`GPUSurfaceVulkanImpeller::AcquireFrame` @ [`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:55`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L55)，参数在 `:138`）。

于是整棵 Layer 树的绘制被**重录成一个巨大的 DisplayList**，然后：
1. `SurfaceFrame::Encode()` → `EncodeCallback`（[`engine/src/flutter/flow/surface_frame.h:30`](../../../flutter/engine/src/flutter/flow/surface_frame.h#L30)）→ `BuildDisplayList()`（[`surface_frame.cc:114`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L114)）。
2. `impeller::RenderToTarget(content_context, render_target, display_list, cull_rect, ...)`（[`impeller/display_list/dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393)；GL 侧调用点 [`shell/gpu/gpu_surface_gl_impeller.cc:119`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L119)）。
3. `RenderToTarget` 里 `display_list->Dispatch(impeller_dispatcher, cull_rect)`，`impeller_dispatcher` 的类型是 `CanvasDlDispatcher`（[`impeller/display_list/dl_dispatcher.h:309`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L309)）。
4. `CanvasDlDispatcher` 继承 `DlDispatcherBase`（[`dl_dispatcher.h:65`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L65)），后者实现 `flutter::DlOpReceiver`；每个 op 落到 `impeller::Canvas`（[`impeller/display_list/canvas.h:122`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.h#L122)）上，`Canvas::SaveLayer`（[`canvas.cc:1826`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L1826)）/`Canvas::Restore`（[`canvas.cc:2062`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L2062)）驱动 `InlinePassContext`（[`impeller/entity/inline_pass_context.h:17`](../../../flutter/engine/src/flutter/impeller/entity/inline_pass_context.h#L17)）与 `EntityPassTarget`（[`impeller/entity/entity_pass_target.h:15`](../../../flutter/engine/src/flutter/impeller/entity/entity_pass_target.h#L15)）切 pass。
5. 每个绘制 op 变成一个 `Entity`，`Entity::Render`（[`impeller/entity/entity.cc:145`](../../../flutter/engine/src/flutter/impeller/entity/entity.cc#L145)）在 `ContentContext`（[`impeller/entity/contents/content_context.h:123`](../../../flutter/engine/src/flutter/impeller/entity/contents/content_context.h#L123)）里选 pipeline、发命令。
6. `RenderPass`（[`impeller/renderer/render_pass.h:31`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.h#L31)）收集 `Command`，`RenderPass::EncodeCommands`（[`impeller/renderer/render_pass.cc:78`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.cc#L78)）编码到后端 command buffer；资源由 `impeller::Context`（[`impeller/renderer/context.h:70`](../../../flutter/engine/src/flutter/impeller/renderer/context.h#L70)）与 `impeller::Allocator`（[`impeller/core/allocator.h:24`](../../../flutter/engine/src/flutter/impeller/core/allocator.h#L24)）提供。
7. shader 不在运行时编译成 GLSL：`impeller::Compiler`（[`impeller/compiler/compiler.h:25`](../../../flutter/engine/src/flutter/impeller/compiler/compiler.h#L25)，构造在 [`compiler.cc:456`](../../../flutter/engine/src/flutter/impeller/compiler/compiler.cc#L456)）是**构建期离线工具**（`impellerc`），产出各后端的 shader bundle，运行时只反序列化。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `BuildDisplayList` | [`engine/src/flutter/flow/surface_frame.cc:114`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L114) |
| `AiksContext` | [`engine/src/flutter/impeller/display_list/aiks_context.h:20`](../../../flutter/engine/src/flutter/impeller/display_list/aiks_context.h#L20) |
| `DlDispatcherBase` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.h:65`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L65) |
| `CanvasDlDispatcher` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.h:309`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L309) |
| `DlDispatcherBase::drawDisplayList` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:787`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L787) |
| `RenderToTarget` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393) |
| `Canvas` | [`engine/src/flutter/impeller/display_list/canvas.h:122`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.h#L122) |
| `Canvas::SaveLayer` | [`engine/src/flutter/impeller/display_list/canvas.cc:1826`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L1826) |
| `InlinePassContext` | [`engine/src/flutter/impeller/entity/inline_pass_context.h:17`](../../../flutter/engine/src/flutter/impeller/entity/inline_pass_context.h#L17) |
| `EntityPassTarget` | [`engine/src/flutter/impeller/entity/entity_pass_target.h:15`](../../../flutter/engine/src/flutter/impeller/entity/entity_pass_target.h#L15) |
| `Entity::Render` | [`engine/src/flutter/impeller/entity/entity.cc:145`](../../../flutter/engine/src/flutter/impeller/entity/entity.cc#L145) |
| `ContentContext` | [`engine/src/flutter/impeller/entity/contents/content_context.h:123`](../../../flutter/engine/src/flutter/impeller/entity/contents/content_context.h#L123) |
| `RenderPass` | [`engine/src/flutter/impeller/renderer/render_pass.h:31`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.h#L31) |
| `RenderPass::EncodeCommands` | [`engine/src/flutter/impeller/renderer/render_pass.cc:78`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.cc#L78) |
| `Context` | [`engine/src/flutter/impeller/renderer/context.h:70`](../../../flutter/engine/src/flutter/impeller/renderer/context.h#L70) |
| `Allocator` | [`engine/src/flutter/impeller/core/allocator.h:24`](../../../flutter/engine/src/flutter/impeller/core/allocator.h#L24) |
| `Compiler` | [`engine/src/flutter/impeller/compiler/compiler.h:25`](../../../flutter/engine/src/flutter/impeller/compiler/compiler.h#L25) |

**为什么这么设计**

Impeller 需要一个**统一的、可断言的、跨后端一致**的指令流，而不是「跟着 Skia 的 `SkCanvas` 走」。两个原因：

1. **pass 合并需要全局视野**。Skia 是即时模式，`saveLayer` 一调用就得开一个离屏目标；Impeller 需要知道「这棵树里有多少层 saveLayer、哪些可以合并成一个 pass」，才能把移动 GPU 的 tile memory 用满。把整棵树先聚合成一个 DisplayList，再一次性 Dispatch，就有了这个全局视野。
2. **blend mode 与 backdrop 需要前置扫描**。`CanvasDlDispatcher` 的构造函数要接收 `display_list->root_has_backdrop_filter()` 与 `display_list->max_root_blend_mode()`（[`impeller/display_list/dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393) 起的调用点），这两个值必须在不产生任何绘制副作用的前提下先算出来——只有「先聚合、后执行」才做得到。

代价是：整棵树的 op 要暂存在内存里（见 open_questions 第 10 条）。

**对话式回答：Impeller 路径下哪一步替换了 Skia 的 SkCanvas？分派粒度是每个 Layer 还是整棵树？**

**替换点有两级，且都发生在「绘制指令」层，而不是 Layer 层。**

- 第一级（把 `SkCanvas` 换成 `DisplayListBuilder`）：`SurfaceFrame` 构造里 `canvas_ = dl_builder_.get()`（[`engine/src/flutter/flow/surface_frame.cc:48`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L48)）。此时 Layer 树的 `Paint` 完全不知道自己在一个「假 canvas」上画——`LayerStateStack` 与 `DlCanvas` 接口让它无感。
- 第二级（把 DisplayList 换成 Impeller 命令）：`RenderToTarget` 里 `display_list->Dispatch(CanvasDlDispatcher, cull_rect)`（[`impeller/display_list/dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393) 起），`DlOpReceiver` 的每个 `drawXxx` 落到 `impeller::Canvas`。这里才是真正「Skia 的 `SkCanvas` 不再参与」的地方。

**粒度**：**整棵树**。Layer 树在 `DisplayListLayer::Paint` 里逐个 `DrawDisplayList`（[`flow/layers/display_list_layer.cc:134`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L134)），但这些调用只是往**同一个** `DisplayListBuilder` 里追加 `DrawDisplayListOp`，最终在 `Encode` 阶段被**一次性** Dispatch 给 Impeller。也就是说：

- Skia 路径：`DisplayListLayer::Paint` → `DlSkCanvasAdapter::DrawDisplayList`（[`display_list/skia/dl_sk_canvas.cc:345`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_canvas.cc#L345)）→ 立即 `DlSkCanvasDispatcher`（[`display_list/skia/dl_sk_dispatcher.h:20`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_dispatcher.h#L20)）回放 → 真 `SkCanvas` 收到 `drawXxx`。**粒度 = 每个 DisplayList（近似每个 Layer）**。
- Impeller 路径：`DisplayListLayer::Paint` → 只是录进 builder → 帧末整棵树一次 Dispatch。**粒度 = 整棵树**。

这个差异有实际后果：Impeller 能在「整棵树」范围内做 pass 合并与 backdrop 分组（所以 `DlDispatcherBase::drawDisplayList` 在 [`dl_dispatcher.cc:787`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L787) 里要处理 `total_depth` 与 `SaveLayer` 的嵌套语义），而 Skia 路径只能在单个 DisplayList 范围内优化。也正因为如此，`FirstPassDispatcher` + `CanvasDlDispatcher` 的两遍 Dispatch 在离屏路径（`RenderToTarget`）里是显式的。

**常见误解**

- 「Impeller 也实现了 `DlCanvas`」——在本树里**没有**找到 `impeller` 命名空间下 `DlCanvas` 的实现类（只有 `DlOpReceiver` 的实现 `DlDispatcherBase`）。Impeller 走的是「先重录成 DisplayList，再 Dispatch」，而不是「提供一个 DlCanvas 直通 GPU」。
- 「Impeller 已经彻底移除 Skia」——本树仍有 `display_list/skia/` 与 `DlSkCanvasAdapter`，Skia 路径可通过 `SLIMPELLER`/`enable_impeller` 编译期与运行时开关切换；`#if !SLIMPELLER` 的守卫遍布 `flow/`。
- 「shader 是运行时编译的」——不是，`impeller/compiler` 是离线的。

### 3.11 阶段十一：缓存 —— 为什么滚动列表能复用上一帧的图片

**做什么**

两层缓存，服务两个不同的问题：

**（A）RasterCache：把「一段已光栅化的像素」缓存成纹理。**
- preroll 期登记：`RasterCacheItem`（[`engine/src/flutter/flow/raster_cache_item.h:27`](../../../flutter/engine/src/flutter/flow/raster_cache_item.h#L27)）在 `PrerollSetup`/`PrerollFinalize` 里把候选条目挂到 `PrerollContext::raster_cached_entries`。
- paint 期准备：`LayerTree::TryToRasterCache`（[`flow/layers/layer_tree.cc:67`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L67)）对候选条目调 `TryToPrepareRasterCache`，内部用 `RasterCache::Rasterize`（[`flow/raster_cache.cc:80`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L80)）——它自己建一个 `SkSurface`（[`raster_cache.cc:99`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L99) 附近）、套一个 `DlSkCanvasAdapter`（[`raster_cache.cc:103`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L103)）、把 `draw_function` 画进去、`makeImageSnapshot()`。
- paint 期命中：`RasterCache::Draw`（[`raster_cache.cc:177`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L177)）按 `RasterCacheKey(id, ToSkMatrix(canvas.GetMatrix()))` 查表，命中就 `entry.image->draw(canvas, paint, preserve_rtree)`——**一次纹理 blit 代替整段 DisplayList 回放**。
- 叶子侧调用：`DisplayListLayer::Paint`（[`flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109)）先 `mutator.integralTransform()`（保证缓存键的矩阵是整数对齐的），再 `display_list_raster_cache_item_->Draw(...)`，命中直接 `return` 并打点「raster cache hit」。
- 淘汰：`RasterCache::EvictUnusedCacheEntries()` 与 `EndFrame()`（`flow/raster_cache.cc` 内），按 access count 与内存上限。

**（B）DiffContext：把「这一帧和上一帧哪里变了」算出来，只重绘脏矩形。**
- `CompositorContext::BeginFrame` 里 `layer_tree.root_layer()->Diff(&context, prev_root_layer)`（[`flow/compositor_context.cc:35`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L35)），`DiffContext`（[`flow/diff_context.h:41`](../../../flutter/engine/src/flutter/flow/diff_context.h#L41)）沿两棵 Layer 树比对。
- 能否比对由 `Layer::IsReplacing`（[`flow/layers/layer.h:139`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L139)，比较 `original_layer_id_`）与 `Layer::Diff`（[`layer.h:144`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L144)）决定；`ContainerLayer::Diff`（[`flow/layers/container_layer.cc:13`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L13)）做首尾裁剪 + 中间匹配。
- 结果 `context.ComputeDamage(...)` 得到 buffer damage，交给 `Raster` 的 `clip_rect`，再由 `LayerStateStack` 的 cull rect 让 `needs_painting`（[`flow/layers/layer.h:218`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L218)）为 false 的层整棵跳过。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `RasterCache` | [`engine/src/flutter/flow/raster_cache.h:119`](../../../flutter/engine/src/flutter/flow/raster_cache.h#L119) |
| `RasterCacheItem` | [`engine/src/flutter/flow/raster_cache_item.h:27`](../../../flutter/engine/src/flutter/flow/raster_cache_item.h#L27) |
| `RasterCache::Rasterize` | [`engine/src/flutter/flow/raster_cache.cc:80`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L80) |
| `RasterCache::Draw` | [`engine/src/flutter/flow/raster_cache.cc:177`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L177) |
| `LayerTree::TryToRasterCache` | [`engine/src/flutter/flow/layers/layer_tree.cc:67`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L67) |
| `DiffContext` | [`engine/src/flutter/flow/diff_context.h:41`](../../../flutter/engine/src/flutter/flow/diff_context.h#L41) |
| `Diff` | [`engine/src/flutter/flow/compositor_context.cc:35`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L35) |
| `IsReplacing` | [`engine/src/flutter/flow/layers/layer.h:139`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L139) |
| `needs_painting` | [`engine/src/flutter/flow/layers/layer.h:218`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L218) |

**为什么这么设计**

两层缓存的职责被刻意分开：RasterCache 解决「**同一段内容被反复光栅化**」（内容不变、位置或矩阵小变），DiffContext 解决「**同一帧内大部分像素没变**」（内容变了一点、其余不变）。

把「缓存什么」的决策交给 preroll 而不是 paint，是因为 preroll 是只读的、可以自由拒绝；paint 一旦开始就必须画完，没有回头路。

**为什么滚动列表能复用上一帧的图片（机制层面的答案）**

1. 滚动时列表项的**内容 DisplayList 没有重新录制**——`RenderObject` 没脏，`PictureLayer.picture` 还是上一帧那个对象，`RasterCacheKeyID` 因此不变。
2. 滚动改变的是**变换矩阵**。`DisplayListLayer::Paint` 在查缓存前先 `mutator.integralTransform()` 把当前矩阵取整（[`flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109) 起），使得「平移了整数像素」的滚动仍能命中同一张缓存图，只是 blit 位置不同。
3. 命中的是**像素**而不是指令：`RasterCache::Draw` 直接 blit 纹理，跳过了整段 op 回放与光栅化。
4. 只有新进入视口的项才需要首次 `Rasterize`，而且 `access_threshold`（默认 3）会让「只出现一帧」的内容不进入缓存，避免抖动。

**注意**：Impeller 路径下这条链基本不生效——`GPUSurfaceGLImpeller::EnableRasterCache`（[`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:170`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L170)）与 `GPUSurfaceVulkanImpeller::EnableRasterCache`（[`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:284`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L284)）都返回 `false`，`rasterizer` 于是 `ignore_raster_cache = true`（[`engine/src/flutter/shell/common/rasterizer.cc:834`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L834)），`DisplayListLayer::Paint` 整段 `#if !SLIMPELLER` 被跳过。Impeller 侧的「复用」主要靠 DisplayList 的 retained 与它自己的 render target 缓存，而不是 flow 的 RasterCache。

**常见误解**

- 「RasterCache 缓存的是 DisplayList」——缓存的是 `DlImage`（`RasterCacheResult` 持有一个 `sk_sp<DlImage>`，见 [`flow/raster_cache.h:30`](../../../flutter/engine/src/flutter/flow/raster_cache.h#L30)），即光栅化后的位图。
- 「开了 RasterCache 就一定更快」——每张缓存图占显存，且 `Rasterize` 本身就是一次完整绘制；对每帧都在变的内容（视频、动画）是纯亏，所以有 `willChangeHint`（`layer.dart` 的 `PictureLayer.willChangeHint`）与 `isComplexHint` 这类提示位。
- 「DiffContext 等价于 partial repaint」——DiffContext 只算出 damage；是否真的局部重绘还取决于 `FramebufferInfo.supports_partial_repaint` 与平台 embedder 提供的 `existing_damage`（`flow/surface_frame.h` 的 `FramebufferInfo`）。

### 3.12 阶段十二：出口 —— SurfaceFrame、后端选择与提交

**做什么**

- `Surface::AcquireFrame`（[`flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40)）返回一个 `SurfaceFrame`，后者持有 canvas（Skia 时是 `DlSkCanvasAdapter`，[`surface_frame.cc:34`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L34)；Impeller 时是 `DisplayListBuilder`，[`surface_frame.cc:48`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L48)）。
- 画完之后 `SurfaceFrame::Submit()`（[`surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63)）先 `Encode()`（若有 `encode_callback_`）再 `PerformSubmit()`。Skia GL 的 encode callback 只做 `context_->flushAndSubmit()`（[`shell/gpu/gpu_surface_gl_skia.cc:213`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_skia.cc#L213) 起的 `AcquireFrame` 里）；Impeller GL 的 encode callback 做 `BuildDisplayList()` + `RenderToTarget(...)`（[`shell/gpu/gpu_surface_gl_impeller.cc:119`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L119) 附近）。
- 后端选择：Android 上 `FlutterMain::SelectedRenderingAPI`（[`shell/platform/android/flutter_main.cc:268`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L268)）先看 `enable_software_rendering`，再看 `enable_impeller && api_level >= kMinimumAndroidApiLevelForImpeller && !IsVivante()`，决定 `kImpellerAutoselect` 还是 `kSkiaOpenGLES`；随后 `AndroidSurfaceFactoryImpl::CreateSurface`（[`shell/platform/android/platform_view_android.cc:83`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L83)）按 `RenderingApi()` 实例化 `AndroidSurfaceGLSkia` / `AndroidSurfaceGLImpeller` / `AndroidSurfaceVKImpeller` / `AndroidSurfaceSoftware` / `AndroidSurfaceDynamicImpeller`。
- 具体 GPU surface 的 `AcquireFrame`：GL-Impeller 在 [`shell/gpu/gpu_surface_gl_impeller.cc:51`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L51)，VK-Impeller 在 [`shell/gpu/gpu_surface_vulkan_impeller.cc:55`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L55)。

**关键锚点**

| 符号 | 位置 |
|---|---|
| `SurfaceFrame::Submit` | [`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63) |
| `SurfaceFrame::BuildDisplayList` | [`engine/src/flutter/flow/surface_frame.cc:114`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L114) |
| `GPUSurfaceGLImpeller::AcquireFrame` | [`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:51`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L51) |
| `GPUSurfaceVulkanImpeller::AcquireFrame` | [`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:55`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L55) |
| `GPUSurfaceGLImpeller::EnableRasterCache` | [`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:170`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L170) |
| `GPUSurfaceVulkanImpeller::EnableRasterCache` | [`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:284`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L284) |
| `FlutterMain::SelectedRenderingAPI` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:268`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L268) |
| `AndroidSurfaceFactoryImpl::CreateSurface` | [`engine/src/flutter/shell/platform/android/platform_view_android.cc:83`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L83) |

**为什么这么设计**

`SurfaceFrame` 把「画」与「提交」解耦，使得同一个 `CompositorContext` 可以在不同后端上工作，也使得离屏截图（`RasterCache::Rasterize` 自己建 `SkSurface`）能复用同一套绘制代码。`display_list_fallback` 这个参数更是把「Skia 的 SkSurface 路径」与「Impeller 的 DisplayList 路径」统一到同一个 `SurfaceFrame` 接口下。

**常见误解**

- 「`Submit` 会同步等待 GPU」——不会，它只是把 client buffer 交给平台（`delegate->GLContextPresent` / swapchain `Present`）。
- 「Impeller 一定走 Vulkan」——Android 上 `kImpellerOpenGLES` 与 `kImpellerVulkan` 都存在，且 release 下由 `kImpellerAutoselect` 在运行时决定。

---

## 4. 锚点表

> 行号均为本树 `grep -n` 实测（HEAD `b83ab5fcd42`）。共 159 条：Dart 框架侧 69 条（`packages/flutter/`），引擎 C++/dart:ui 侧 90 条（`engine/src/flutter/`）。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `RenderView` | [`packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134) | 渲染树根，恒为 repaint boundary |
| 2 | `RenderView.constraints` | [`packages/flutter/lib/src/rendering/view.dart:201`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L201) | 约束来自 ViewConfiguration.logicalConstraints |
| 3 | `prepareInitialFrame` | [`packages/flutter/lib/src/rendering/view.dart:255`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L255) | scheduleInitialLayout + scheduleInitialPaint |
| 4 | `_updateMatricesAndCreateNewRootLayer` | [`packages/flutter/lib/src/rendering/view.dart:272`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L272) | 创建根 TransformLayer |
| 5 | `isRepaintBoundary` | [`packages/flutter/lib/src/rendering/view.dart:320`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L320) | RenderView 恒 true |
| 6 | `paint` | [`packages/flutter/lib/src/rendering/view.dart:323`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L323) | 只调 context.paintChild(child) |
| 7 | `compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) | buildScene + _view.render |
| 8 | `drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) | 三段 flush + compositeFrame |
| 9 | `createSceneBuilder` | [`packages/flutter/lib/src/rendering/binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381) | 默认 ui.SceneBuilder()，可被测试替换 |
| 10 | `flushLayout` | [`packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139) | 按 depth 升序 |
| 11 | `flushCompositingBits` | [`packages/flutter/lib/src/rendering/object.dart:1241`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1241) | 自底向上重算 _needsCompositing |
| 12 | `flushPaint` | [`packages/flutter/lib/src/rendering/object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295) | 按 depth 逆序，只处理 _nodesNeedingPaint |
| 13 | `paintChild` | [`packages/flutter/lib/src/rendering/object.dart:251`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L251) | 是否开层的分叉点 |
| 14 | `_compositeChild` | [`packages/flutter/lib/src/rendering/object.dart:271`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L271) | 重画 or 只更新 Layer 属性 |
| 15 | `appendLayer` | [`packages/flutter/lib/src/rendering/object.dart:306`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L306) | 断言未在录制中，挂到 _containerLayer |
| 16 | `canvas` | [`packages/flutter/lib/src/rendering/object.dart:353`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L353) | 懒启动录制 |
| 17 | `_startRecording` | [`packages/flutter/lib/src/rendering/object.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L361) | 新建 PictureLayer + PictureRecorder |
| 18 | `stopRecordingIfNeeded` | [`packages/flutter/lib/src/rendering/object.dart:397`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L397) | recorder.endRecording() 固化成 Picture |
| 19 | `pushLayer` | [`packages/flutter/lib/src/rendering/object.dart:506`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L506) | 停录 → 挂层 → 子 context 继续画 |
| 20 | `pushClipRect` | [`packages/flutter/lib/src/rendering/object.dart:573`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L573) | needsCompositing 才真开层 |
| 21 | `pushTransform` | [`packages/flutter/lib/src/rendering/object.dart:790`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L790) | 否则退化为 canvas.save/transform |
| 22 | `pushOpacity` | [`packages/flutter/lib/src/rendering/object.dart:838`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L838) | 无条件开 OpacityLayer |
| 23 | `markNeedsPaint` | [`packages/flutter/lib/src/rendering/object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325) | 脏标记在 repaint boundary 处截断 |
| 24 | `markNeedsLayout` | [`packages/flutter/lib/src/rendering/object.dart:2663`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2663) | 脏标记在 relayout boundary 处截断 |
| 25 | `layout` | [`packages/flutter/lib/src/rendering/object.dart:2797`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2797) | 唯一布局入口 |
| 26 | `_isRelayoutBoundary` | [`packages/flutter/lib/src/rendering/object.dart:2850`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2850) | 四个条件的或 |
| 27 | `_constraints` | [`packages/flutter/lib/src/rendering/object.dart:2870`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2870) | 约束落地（向下传递） |
| 28 | `performLayout` | [`packages/flutter/lib/src/rendering/object.dart:3004`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3004) | 抽象声明 |
| 29 | `isRepaintBoundary` | [`packages/flutter/lib/src/rendering/object.dart:3069`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3069) | 默认 false |
| 30 | `alwaysNeedsCompositing` | [`packages/flutter/lib/src/rendering/object.dart:3090`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3090) | 默认 false |
| 31 | `updateCompositedLayer` | [`packages/flutter/lib/src/rendering/object.dart:3115`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3115) | 只改属性时的钩子 |
| 32 | `markNeedsCompositingBitsUpdate` | [`packages/flutter/lib/src/rendering/object.dart:3197`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3197) | 向上传播并短路 |
| 33 | `needsCompositing` | [`packages/flutter/lib/src/rendering/object.dart:3226`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3226) | getter 带 assert（必须 bits 已清） |
| 34 | `_updateCompositingBits` | [`packages/flutter/lib/src/rendering/object.dart:3231`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3231) | 自底向上重算，处理「曾经是边界」特例 |
| 35 | `scheduleInitialPaint` | [`packages/flutter/lib/src/rendering/object.dart:3441`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3441) | 把根 Layer 塞进 _layerHandle |
| 36 | `_paintWithContext` | [`packages/flutter/lib/src/rendering/object.dart:3471`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3471) | 真正调用 paint，前后清 _needsPaint |
| 37 | `repaintCompositedChild` | [`packages/flutter/lib/src/rendering/object.dart:125`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L125) | 复用或新建 OffsetLayer 后重画 |
| 38 | `updateLayerProperties` | [`packages/flutter/lib/src/rendering/object.dart:201`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L201) | 不重画只改 Layer 字段 |
| 39 | `RenderBox.performResize` | [`packages/flutter/lib/src/rendering/box.dart:2874`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2874) | sizedByParent 时的尺寸入口 |
| 40 | `RenderBox.performLayout` | [`packages/flutter/lib/src/rendering/box.dart:2881`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2881) | 默认实现只在 sizedByParent 下合法 |
| 41 | `RenderBox.size` | [`packages/flutter/lib/src/rendering/box.dart:2318`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2318) | 尺寸向上（唯一写入口 + 断言） |
| 42 | `BoxConstraints.isTight` | [`packages/flutter/lib/src/rendering/box.dart:377`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L377) | tight 即无选择权 |
| 43 | `RenderBox.hitTest` | [`packages/flutter/lib/src/rendering/box.dart:2921`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2921) | 与渲染共享同一份几何 |
| 44 | `RenderStack.layout` 的下行调用 | [`packages/flutter/lib/src/rendering/stack.dart:548`](../../../flutter/packages/flutter/lib/src/rendering/stack.dart#L548) | child.layout(constraints, parentUsesSize) |
| 45 | `RenderRepaintBoundary.isRepaintBoundary` | [`packages/flutter/lib/src/rendering/proxy_box.dart:3479`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L3479) | 用户显式加边界 |
| 46 | `RenderOpacity.alwaysNeedsCompositing` | [`packages/flutter/lib/src/rendering/proxy_box.dart:897`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L897) | 随 alpha 变化 |
| 47 | `RenderOpacity.isRepaintBoundary` | [`packages/flutter/lib/src/rendering/proxy_box.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L900) | 直接等于 alwaysNeedsCompositing |
| 48 | `RenderClipRect.paint` | [`packages/flutter/lib/src/rendering/proxy_box.dart:1645`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L1645) | 内部 pushClipRect |
| 49 | `RenderTransform.paint` | [`packages/flutter/lib/src/rendering/proxy_box.dart:3002`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L3002) | 内部 pushTransform |
| 50 | `RenderParagraph` | [`packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329) | 文本叶子（交给 FLOW-09） |
| 51 | `Layer` | [`packages/flutter/lib/src/rendering/layer.dart:144`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L144) | 所有 Layer 的基类 |
| 52 | `markNeedsAddToScene` | [`packages/flutter/lib/src/rendering/layer.dart:377`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L377) | 属性变化即置脏 |
| 53 | `addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:694`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L694) | 抽象：把本层写进 SceneBuilder |
| 54 | `_addToSceneWithRetainedRendering` | [`packages/flutter/lib/src/rendering/layer.dart:696`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L696) | 未脏则 addRetained |
| 55 | `PictureLayer` | [`packages/flutter/lib/src/rendering/layer.dart:824`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L824) | 一段录制对应一个 |
| 56 | `PictureLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:893`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L893) | builder.addPicture |
| 57 | `ContainerLayer` | [`packages/flutter/lib/src/rendering/layer.dart:1076`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1076) | push/pop 的容器 |
| 58 | `ContainerLayer.buildScene` | [`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117) | 整棵层树 → Scene |
| 59 | `addChildrenToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1368`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1368) | 逐个孩子 addToScene |
| 60 | `OffsetLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1497`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1497) | pushOffset/pop，不下推 offset |
| 61 | `ClipRectLayer` | [`packages/flutter/lib/src/rendering/layer.dart:1600`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1600) | 需要合成时的裁剪层 |
| 62 | `ClipRectLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:1657`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1657) | pushClipRect |
| 63 | `TransformLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:2067`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2067) | pushTransform |
| 64 | `OpacityLayer.addToScene` | [`packages/flutter/lib/src/rendering/layer.dart:2161`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L2161) | pushOpacity（alpha<255 才 push） |
| 65 | `attachRootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718) | 包成 RootWidget |
| 66 | `attachToBuildOwner` | [`packages/flutter/lib/src/widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731) | 首帧 ensureVisualUpdate |
| 67 | `_RawViewInternal` | [`packages/flutter/lib/src/widgets/view.dart:451`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L451) | 创建 RenderView 的 widget |
| 68 | `createRenderObject` | [`packages/flutter/lib/src/widgets/view.dart:485`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L485) | RenderView(view: view) |
| 69 | `insertRenderObjectChild` | [`packages/flutter/lib/src/widgets/view.dart:630`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L630) | renderObject.child = child 挂根 |
| 70 | `Scene` | [`engine/src/flutter/lib/ui/compositing.dart:12`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L12) | Dart 侧不透明句柄抽象类 |
| 71 | `_NativeScene` | [`engine/src/flutter/lib/ui/compositing.dart:37`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L37) | NativeFieldWrapperClass1 实现 |
| 72 | `SceneBuilder` | [`engine/src/flutter/lib/ui/compositing.dart:259`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L259) | Dart 侧抽象类 |
| 73 | `_NativeSceneBuilder` | [`engine/src/flutter/lib/ui/compositing.dart:593`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L593) | 全部方法 @Native 转发 |
| 74 | `_constructor` | [`engine/src/flutter/lib/ui/compositing.dart:600`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L600) | @Native 'SceneBuilder::Create' |
| 75 | `_addPicture` | [`engine/src/flutter/lib/ui/compositing.dart:1028`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1028) | @Native 'SceneBuilder::addPicture' |
| 76 | `SceneBuilder.build` | [`engine/src/flutter/lib/ui/compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073) | Dart 侧 build 入口 |
| 77 | `_build` | [`engine/src/flutter/lib/ui/compositing.dart:1080`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1080) | @Native 'SceneBuilder::build' |
| 78 | `SceneBuilder::Create` | [`engine/src/flutter/lib/ui/compositing/scene_builder.h:31`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.h#L31) | C++ 侧构造 |
| 79 | `SceneBuilder::pushTransform` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:43`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L43) | 建 flow::TransformLayer |
| 80 | `SceneBuilder::addPicture` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:236`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L236) | 建 flow::DisplayListLayer |
| 81 | `SceneBuilder::build` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294) | 取 layer_stack_[0] 交给 Scene |
| 82 | `SceneBuilder::AddLayer` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:302`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L302) | 挂到栈顶 |
| 83 | `SceneBuilder::PushLayer` | [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:310`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L310) | 入栈 |
| 84 | `Scene` | [`engine/src/flutter/lib/ui/compositing/scene.h:16`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L16) | C++ 类型：持有 flow::Layer 根 |
| 85 | `Scene::create` | [`engine/src/flutter/lib/ui/compositing/scene.cc:27`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L27) | 关联 Dart wrapper |
| 86 | `Scene::takeLayerTree` | [`engine/src/flutter/lib/ui/compositing/scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121) | Scene → LayerTree |
| 87 | `Scene::BuildLayerTree` | [`engine/src/flutter/lib/ui/compositing/scene.cc:126`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L126) | 包一层 LayerTree |
| 88 | `SceneBuilder::Create` 注册行 | [`engine/src/flutter/lib/ui/dart_ui.cc:83`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L83) | FFI_FUNCTION_LIST 里的 V(SceneBuilder::Create) |
| 89 | `SceneBuilder, build` | [`engine/src/flutter/lib/ui/dart_ui.cc:298`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L298) | V(SceneBuilder, build) 实例方法注册 |
| 90 | `FlutterView.render` | [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | Dart → 引擎的帧提交入口 |
| 91 | `PlatformConfigurationNativeApi::Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) | @Native 目标 |
| 92 | `RuntimeController::Render` | [`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) | scene->takeLayerTree |
| 93 | `Engine::Render` | [`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) | 转给 Animator |
| 94 | `Animator::Render` | [`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214) | 入 layer_trees_tasks_ |
| 95 | `EngineLayer` | [`engine/src/flutter/lib/ui/painting/engine_layer.h:15`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L15) | Dart 句柄 ↔ flow::ContainerLayer |
| 96 | `MakeRetained` | [`engine/src/flutter/lib/ui/painting/engine_layer.h:21`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L21) | 绑定 + refcount |
| 97 | `display_list` | [`engine/src/flutter/lib/ui/painting/picture.h:28`](../../../flutter/engine/src/flutter/lib/ui/painting/picture.h#L28) | Picture 本质是 DisplayList |
| 98 | `endRecording` | [`engine/src/flutter/lib/ui/painting.dart:8664`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8664) | 录制结束点 |
| 99 | `DlCanvas` | [`engine/src/flutter/display_list/dl_canvas.h:32`](../../../flutter/engine/src/flutter/display_list/dl_canvas.h#L32) | SkCanvas 的同构替代接口 |
| 100 | `DlCanvas::DrawDisplayList` | [`engine/src/flutter/display_list/dl_canvas.h:182`](../../../flutter/engine/src/flutter/display_list/dl_canvas.h#L182) | 嵌套 DisplayList 的绘制入口 |
| 101 | `DisplayListBuilder` | [`engine/src/flutter/display_list/dl_builder.h:27`](../../../flutter/engine/src/flutter/display_list/dl_builder.h#L27) | 实现 DlCanvas 的录制器 |
| 102 | `DisplayListBuilder::Build` | [`engine/src/flutter/display_list/dl_builder.cc:161`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L161) | 收尾 save 栈并固化 |
| 103 | `DisplayListBuilder::DrawDisplayList` | [`engine/src/flutter/display_list/dl_builder.cc:1763`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L1763) | 嵌套变成 DrawDisplayListOp |
| 104 | `DisplayList` | [`engine/src/flutter/display_list/display_list.h:270`](../../../flutter/engine/src/flutter/display_list/display_list.h#L270) | 不可变指令容器（SkRefCnt） |
| 105 | `DisplayList::Dispatch` | [`engine/src/flutter/display_list/display_list.h:276`](../../../flutter/engine/src/flutter/display_list/display_list.h#L276) | 访问者模式的入口 |
| 106 | `DlOpReceiver` | [`engine/src/flutter/display_list/dl_op_receiver.h:90`](../../../flutter/engine/src/flutter/display_list/dl_op_receiver.h#L90) | 双后端的公共接口 |
| 107 | `DisplayListAttributeFlags` | [`engine/src/flutter/display_list/dl_op_flags.h:163`](../../../flutter/engine/src/flutter/display_list/dl_op_flags.h#L163) | 决定 bounds 与能否下推属性 |
| 108 | `DlSkCanvasAdapter` | [`engine/src/flutter/display_list/skia/dl_sk_canvas.h:23`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_canvas.h#L23) | Skia 侧 DlCanvas 实现 |
| 109 | `DlSkCanvasAdapter::DrawDisplayList` | [`engine/src/flutter/display_list/skia/dl_sk_canvas.cc:345`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_canvas.cc#L345) | 立即回放 |
| 110 | `DlSkCanvasDispatcher` | [`engine/src/flutter/display_list/skia/dl_sk_dispatcher.h:20`](../../../flutter/engine/src/flutter/display_list/skia/dl_sk_dispatcher.h#L20) | Skia 侧 DlOpReceiver 实现 |
| 111 | `LayerTree` | [`engine/src/flutter/flow/layers/layer_tree.h:22`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.h#L22) | 引擎侧的整棵树 |
| 112 | `LayerTree::Preroll` | [`engine/src/flutter/flow/layers/layer_tree.cc:28`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L28) | 只读遍历，收集全局信息 |
| 113 | `LayerTree::TryToRasterCache` | [`engine/src/flutter/flow/layers/layer_tree.cc:67`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L67) | paint 前准备缓存图 |
| 114 | `LayerTree::Paint` | [`engine/src/flutter/flow/layers/layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96) | 逐层绘制入口 |
| 115 | `Layer::Paint` | [`engine/src/flutter/flow/layers/layer.h:183`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L183) | 纯虚，各层自己实现 |
| 116 | `Layer::IsReplacing` | [`engine/src/flutter/flow/layers/layer.h:139`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L139) | 用 original_layer_id_ 判可否 diff |
| 117 | `needs_painting` | [`engine/src/flutter/flow/layers/layer.h:218`](../../../flutter/engine/src/flutter/flow/layers/layer.h#L218) | 被 cull 时整棵跳过 |
| 118 | `ContainerLayer::Paint` | [`engine/src/flutter/flow/layers/container_layer.cc:116`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L116) | 调 PaintChildren |
| 119 | `ContainerLayer::PaintChildren` | [`engine/src/flutter/flow/layers/container_layer.cc:169`](../../../flutter/engine/src/flutter/flow/layers/container_layer.cc#L169) | 顺序遍历孩子 |
| 120 | `DisplayListLayer::Paint` | [`engine/src/flutter/flow/layers/display_list_layer.cc:109`](../../../flutter/engine/src/flutter/flow/layers/display_list_layer.cc#L109) | 先查 raster cache 再 DrawDisplayList |
| 121 | `OpacityLayer::Paint` | [`engine/src/flutter/flow/layers/opacity_layer.cc:71`](../../../flutter/engine/src/flutter/flow/layers/opacity_layer.cc#L71) | applyOpacity 下推或 saveLayer |
| 122 | `CompositorContext::AcquireFrame` | [`engine/src/flutter/flow/compositor_context.cc:72`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L72) | 绑定 canvas / gr_context / aiks_context |
| 123 | `CompositorContext::ScopedFrame::Raster` | [`engine/src/flutter/flow/compositor_context.cc:114`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L114) | preroll + 分派 + Paint |
| 124 | `PaintLayerTreeImpeller` | [`engine/src/flutter/flow/compositor_context.cc:149`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L149) | aiks_context_ 非空时的分支 |
| 125 | `PaintLayerTreeSkia` | [`engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157) | Skia 分支（Clip+SaveLayer+Clear） |
| 126 | `PaintLayerTreeImpeller` | [`engine/src/flutter/flow/compositor_context.cc:183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L183) | Impeller 分支（只有 Clip） |
| 127 | `Diff` | [`engine/src/flutter/flow/compositor_context.cc:35`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L35) | 帧间差分算 damage |
| 128 | `DiffContext` | [`engine/src/flutter/flow/diff_context.h:41`](../../../flutter/engine/src/flutter/flow/diff_context.h#L41) | 差分上下文 |
| 129 | `RasterCache` | [`engine/src/flutter/flow/raster_cache.h:119`](../../../flutter/engine/src/flutter/flow/raster_cache.h#L119) | 像素级缓存 |
| 130 | `RasterCache::Rasterize` | [`engine/src/flutter/flow/raster_cache.cc:80`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L80) | 自建 SkSurface 画进去 |
| 131 | `RasterCache::Draw` | [`engine/src/flutter/flow/raster_cache.cc:177`](../../../flutter/engine/src/flutter/flow/raster_cache.cc#L177) | 命中则 blit |
| 132 | `RasterCacheItem` | [`engine/src/flutter/flow/raster_cache_item.h:27`](../../../flutter/engine/src/flutter/flow/raster_cache_item.h#L27) | preroll 登记 / paint 查询 |
| 133 | `Surface::AcquireFrame` | [`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40) | 拿一帧的绘制目标 |
| 134 | `Surface::EnableRasterCache` | [`engine/src/flutter/flow/surface.h:52`](../../../flutter/engine/src/flutter/flow/surface.h#L52) | 后端是否允许 raster cache |
| 135 | `SurfaceFrame::Submit` | [`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63) | Encode + PerformSubmit |
| 136 | `SurfaceFrame::BuildDisplayList` | [`engine/src/flutter/flow/surface_frame.cc:114`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L114) | Impeller 路径取回整帧 DL |
| 137 | `Rasterizer::Draw` | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) | raster 线程一帧入口 |
| 138 | `AiksContext` | [`engine/src/flutter/impeller/display_list/aiks_context.h:20`](../../../flutter/engine/src/flutter/impeller/display_list/aiks_context.h#L20) | Impeller 的渲染上下文封装 |
| 139 | `DlDispatcherBase` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.h:65`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L65) | Impeller 侧 DlOpReceiver 基类 |
| 140 | `CanvasDlDispatcher` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.h:309`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.h#L309) | 第二遍 Dispatch 的实现 |
| 141 | `DlDispatcherBase::drawDisplayList` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:787`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L787) | 嵌套 DL 的 SaveLayer/深度处理 |
| 142 | `RenderToTarget` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393) | 整条 DL → Impeller 命令 |
| 143 | `Canvas` | [`engine/src/flutter/impeller/display_list/canvas.h:122`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.h#L122) | Impeller 的绘制画布 |
| 144 | `Canvas::SaveLayer` | [`engine/src/flutter/impeller/display_list/canvas.cc:1826`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L1826) | 触发 pass 切分 |
| 145 | `InlinePassContext` | [`engine/src/flutter/impeller/entity/inline_pass_context.h:17`](../../../flutter/engine/src/flutter/impeller/entity/inline_pass_context.h#L17) | 管理 onscreen/offscreen pass |
| 146 | `EntityPassTarget` | [`engine/src/flutter/impeller/entity/entity_pass_target.h:15`](../../../flutter/engine/src/flutter/impeller/entity/entity_pass_target.h#L15) | pass 的渲染目标与 flip |
| 147 | `Entity::Render` | [`engine/src/flutter/impeller/entity/entity.cc:145`](../../../flutter/engine/src/flutter/impeller/entity/entity.cc#L145) | 一个绘制 op 的执行 |
| 148 | `ContentContext` | [`engine/src/flutter/impeller/entity/contents/content_context.h:123`](../../../flutter/engine/src/flutter/impeller/entity/contents/content_context.h#L123) | pipeline 与资源上下文 |
| 149 | `RenderPass` | [`engine/src/flutter/impeller/renderer/render_pass.h:31`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.h#L31) | 命令收集 |
| 150 | `RenderPass::EncodeCommands` | [`engine/src/flutter/impeller/renderer/render_pass.cc:78`](../../../flutter/engine/src/flutter/impeller/renderer/render_pass.cc#L78) | 编码到后端 command buffer |
| 151 | `Context` | [`engine/src/flutter/impeller/renderer/context.h:70`](../../../flutter/engine/src/flutter/impeller/renderer/context.h#L70) | Impeller 设备上下文 |
| 152 | `Allocator` | [`engine/src/flutter/impeller/core/allocator.h:24`](../../../flutter/engine/src/flutter/impeller/core/allocator.h#L24) | 缓冲/纹理分配 |
| 153 | `Compiler` | [`engine/src/flutter/impeller/compiler/compiler.h:25`](../../../flutter/engine/src/flutter/impeller/compiler/compiler.h#L25) | 离线 shader 编译（impellerc） |
| 154 | `GPUSurfaceGLImpeller::AcquireFrame` | [`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:51`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L51) | GL-Impeller 的帧获取 + encode 回调 |
| 155 | `GPUSurfaceVulkanImpeller::AcquireFrame` | [`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:55`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L55) | VK-Impeller 同上 |
| 156 | `GPUSurfaceGLImpeller::EnableRasterCache` | [`engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc:170`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_gl_impeller.cc#L170) | 返回 false（Impeller 关闭 flow 缓存） |
| 157 | `GPUSurfaceVulkanImpeller::EnableRasterCache` | [`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:284`](../../../flutter/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L284) | 返回 false |
| 158 | `FlutterMain::SelectedRenderingAPI` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:268`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L268) | GL/Vulkan/Skia 的后端判据 |
| 159 | `AndroidSurfaceFactoryImpl::CreateSurface` | [`engine/src/flutter/shell/platform/android/platform_view_android.cc:83`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L83) | 按 RenderingApi 实例化 Surface |

---

## 5. Dart ↔ C++ 边界（本篇核心）

### 5.1 从 `SceneBuilder.build` 到 native 的那一行

Dart 侧 `SceneBuilder.build()` 的声明在 [`engine/src/flutter/lib/ui/compositing.dart:590`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L590)，实现只有三行（[`compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073)）：

```dart
@override
Scene build() {
  final Scene scene = _NativeScene._();   // 先造一个空壳 C++ Scene wrapper
  _build(scene);                          // compositing.dart:1075
  return scene;
}

@Native<Void Function(Pointer<Void>, Handle)>(symbol: 'SceneBuilder::build')
external void _build(Scene outScene);      // compositing.dart:1080
```

**绑定就在 [`compositing.dart:1080`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1080) 这一行的 `@Native(... symbol: 'SceneBuilder::build')`**。它通过 dart:ui 的 FFI 符号表解析到 native 函数；该符号在 [`engine/src/flutter/lib/ui/dart_ui.cc:298`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L298) 的 `FFI_METHOD_LIST` 里以 `V(SceneBuilder, build)` 登记（实例方法形式，参数为 receiver + outScene）。构造函数的注册则在 [`dart_ui.cc:83`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L83) 的 `FFI_FUNCTION_LIST` 里 `V(SceneBuilder::Create)`。

native 侧实现（[`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)）：

```cpp
void SceneBuilder::build(Dart_Handle scene_handle) {
  FML_DCHECK(layer_stack_.size() >= 1);
  Scene::create(scene_handle, std::move(layer_stack_[0]));  // 根 Layer 交给 Scene
  layer_stack_.clear();
  ClearDartWrapper();  // may delete this object.
}
```

注意 `ClearDartWrapper()` 的注释「may delete this object」——`build()` 之后 Dart 侧的 `SceneBuilder` 立即失效，这与 Dart 文档「After calling this function, the scene builder object is invalid」完全对应。

### 5.2 `Scene` 在 C++ 侧是什么类型

Dart 的 `Scene` 是抽象类（[`compositing.dart:12`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L12)），唯一实现是 `_NativeScene extends NativeFieldWrapperClass1`（[`compositing.dart:37`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L37)）。它对应的 C++ 类型是 **`flutter::Scene`**（[`engine/src/flutter/lib/ui/compositing/scene.h:16`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L16)）：

```cpp
class Scene : public RefCountedDartWrappable<Scene> {
  DEFINE_WRAPPERTYPEINFO();
  static void create(Dart_Handle scene_handle, std::shared_ptr<flutter::Layer> rootLayer);
  std::unique_ptr<flutter::LayerTree> takeLayerTree(uint64_t width, uint64_t height);
  ...
 private:
  std::shared_ptr<Layer> layer_tree_root_layer_;   // 整棵 flow Layer 树的根
};
```

所以三者等价关系是：

```
Dart ui.Scene  ==  C++ flutter::Scene  ==  shared_ptr<flow::Layer>（layer_stack_[0]）
                   ↑ build() 后
Dart ui.SceneBuilder  ==  C++ flutter::SceneBuilder  ==  vector<shared_ptr<Layer>> layer_stack_
```

`Scene` 不持有像素、不持有 DisplayList 的所有权（DisplayList 由 `flow::DisplayListLayer` 持有，来自 `Picture`），它只是「Layer 树的根 + 一个 Dart 句柄」。真正把它变成可绘制对象的是 `Scene::takeLayerTree`（[`scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121)）：`RuntimeController::Render`（[`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422)）里调用 `scene->takeLayerTree(width, height)`，把它包成 `std::unique_ptr<flow::LayerTree>`（`Scene::BuildLayerTree`，[`scene.cc:126`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L126)），再交给 `Engine::Render`（[`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）→ `Animator::Render`（[`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）。

### 5.3 成对锚点表

| 概念 | Dart 侧 | C++ 侧 |
|---|---|---|
| SceneBuilder 构造 | `_NativeSceneBuilder` @ [`engine/src/flutter/lib/ui/compositing.dart:593`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L593) | `SceneBuilder::Create` @ [`engine/src/flutter/lib/ui/compositing/scene_builder.h:31`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.h#L31) |
| 添加一段绘制 | `_addPicture` @ [`engine/src/flutter/lib/ui/compositing.dart:1028`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1028) | `SceneBuilder::addPicture` @ [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:236`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L236) |
| 结束构建 | `SceneBuilder.build` @ [`engine/src/flutter/lib/ui/compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073) | `SceneBuilder::build` @ [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294) |
| 绑定声明 | `_build` @ [`engine/src/flutter/lib/ui/compositing.dart:1080`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1080) | `V(SceneBuilder, build)` @ [`engine/src/flutter/lib/ui/dart_ui.cc:298`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L298) |
| Scene 类型 | `_NativeScene` @ [`engine/src/flutter/lib/ui/compositing.dart:37`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L37) | `Scene` @ [`engine/src/flutter/lib/ui/compositing/scene.h:16`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.h#L16) |
| 提交帧 | `FlutterView.render` @ [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | `PlatformConfigurationNativeApi::Render` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) |
| Scene → LayerTree | （无 Dart 对应） | `Scene::takeLayerTree` @ [`engine/src/flutter/lib/ui/compositing/scene.cc:121`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L121) |
| Layer 句柄 | `Layer.engineLayer`（`engineLayer` getter）@ [`packages/flutter/lib/src/rendering/layer.dart:440`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L440) | `EngineLayer` @ [`engine/src/flutter/lib/ui/painting/engine_layer.h:15`](../../../flutter/engine/src/flutter/lib/ui/painting/engine_layer.h#L15) |
| 录制产物 | `Picture` / `endRecording` @ [`engine/src/flutter/lib/ui/painting.dart:8664`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8664) | `display_list` @ [`engine/src/flutter/lib/ui/painting/picture.h:28`](../../../flutter/engine/src/flutter/lib/ui/painting/picture.h#L28) |

### 5.4 这条边界的三个设计后果

1. **边界只有「结构」，没有「内容」**。跨界的只有 Layer 树的形状（push/pop/addPicture）与 DisplayList 的句柄；绘制指令的字节从不逐条跨语言。
2. **跨界是单向的、一次性的**。`buildScene` 在 UI 线程一次走完，之后引擎侧完全独立；raster 线程不回调 Dart。
3. **`EngineLayer` 是唯一的双向引用**。Dart 持 `ui.EngineLayer` 句柄（保证 C++ Layer 不被回收），C++ 侧 `EngineLayer` 持 `shared_ptr<ContainerLayer>`。这也是 retained rendering 能跨帧复用的原因——上一帧的 C++ 对象没被回收，这一帧直接 `addRetained`。

---

## 6. 与其他流程的衔接

### 6.1 FLOW-08 → FLOW-06（in，`H-WIDGET-TO-RENDER`）

- **from**：`Element` 重建完成后，`updateRenderObject` 里的 setter 调用 `markNeedsLayout`（[`packages/flutter/lib/src/rendering/object.dart:2663`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2663)）/ `markNeedsPaint`（[`object.dart:3325`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3325)）把 `RenderObject` 标脏。
- **to**：[`void WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)（实测行号一致，无偏移）。它先 `buildScope` 跑 build，然后 `super.drawFrame()` 进 `RendererBinding.drawFrame`（[`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)），本篇从这里接手。
- **接口契约**：FLOW-08 只负责「把脏节点写进 `_nodesNeedingLayout` / `_nodesNeedingPaint` / `_nodesNeedingCompositingBitsUpdate`」；三个队列的消费顺序由本篇定义（layout → compositingBits → paint）。

### 6.2 FLOW-06 → FLOW-05（out，`H-RENDER-TO-FRAME`）

- **from**：`RenderView.compositeFrame`（[`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352)）里 `_view.render(scene, size: ...)`（[`view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366)）——Dart 框架的最后一跳，此后帧归引擎。
- **to**：[`void Window.render @ engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379)。
- **⚠️ 与契约不符**：该行在**本树里的实际宿主类是 `FlutterView` 而不是 `Window`**——`dart:ui` 的 `Window` 类已不存在，只剩 `class FlutterView`（[`engine/src/flutter/lib/ui/window.dart:87`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L87)）与已废弃的 `SingletonFlutterWindow`（[`window.dart:436`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L436)，`window` 单例在 [`window.dart:1131`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L1131)）。[`window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) 的签名是 `void render(Scene scene, {Size? size})`，与契约给的行号完全吻合，只是符号名 `Window.render` 已过时（`@Native` 目标是 `PlatformConfigurationNativeApi::Render`，见 [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559)）。建议 FLOW-05 更新符号名，行号无需改。
- **接口契约**：本篇交出的是 `ui.Scene`（其 C++ 侧是 `flutter::Scene`，持 `shared_ptr<flow::Layer>`）；FLOW-05 负责的是「这个 Scene 何时被 render、vsync 何时来、`Animator` 如何把它排进 `layer_trees_tasks_`（[`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）」。

### 6.3 FLOW-06 → FLOW-09（out，`H-RENDER-TO-TEXT`）

- **from**：`RenderParagraph.paint`（[`packages/flutter/lib/src/rendering/paragraph.dart:1046`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1046)）通过 `PaintingContext.canvas`（[`object.dart:353`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L353)）把文本绘制 Op（`drawParagraph`/`TextBlob` 相关）录进当前 `PictureLayer` 的 DisplayList。
- **to**：[`RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329)。
- **实测行号：329，与契约一致，无偏移**（`class RenderParagraph extends RenderBox` 正好在 329 行；其 `performLayout` 在同文件 972 行）。
- **接口契约**：本篇只保证「`RenderParagraph.paint` 拿到的 canvas 是当前 `PictureLayer` 的录制 canvas，写进去的东西会成为 DisplayList 的一部分」；断行、字体回退、`TextPainter` 缓存等全部归 FLOW-09。文本 Op 在引擎侧走 `DisplayList` 的 text op → Skia 的 `drawTextBlob` / Impeller 的 `TextContents`。

---

## 7. open_questions

1. `ContainerLayer.buildScene` 里 `_needsAddToScene = false` 放在 `addToScene` **之后**，依赖「子层 addToScene 可能反向标脏父层」这一不变量；代码只给了注释没有断言，是否存在漏清导致的重录未验证。
2. `Layer.engineLayer` 的 setter 在 `_debugMutationsLocked` 下生效，但 `_addToSceneWithRetainedRendering` 的 `addRetained` 分支不更新 `engineLayer`；同一 Layer 子树既走 retained 又走重录时，`engineLayer` 的归属是否始终正确，缺少文档。
3. `markNeedsCompositingBitsUpdate` 的向上传播在「自己曾是 repaint boundary、现在不是」时短路（`!_wasRepaintBoundary || !isRepaintBoundary` 的条件），该分支的正确性只有注释论证，未见对应单测。
4. `Raster` 用 `aiks_context_` 是否为 null 决定 Skia/Impeller，但 `needs_save_layer`（`root_needs_readback && !surface_supports_readback`）只在 Skia 分支被消费；Impeller 分支下 readback 需求是否由别处兜底未验证。
5. `PaintLayerTreeImpeller` 比 `PaintLayerTreeSkia` 少了 `Clear(kTransparent)` 与 `SaveLayer`；Impeller 的 `canvas()` 实际是 `DisplayListBuilder`（`display_list_fallback`），首帧是否有残留无法在无运行环境下确认。
6. `RasterCacheKey` 由 unique_id + type + 变换矩阵构成，滚动时矩阵平移变化会改 key；「滚动列表复用上一帧图片」在代码上依赖 `integralTransform` 对齐与缓存上限，实际命中率随滚动速度变化，无法给出阈值。
7. `DiffContext` 只在 `CompositorContext::BeginFrame` 的 `frame_damage` 路径被调用（[`compositor_context.cc:35`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L35)）；surface 不支持 partial repaint 时整棵 Layer 树被 `MarkSubtreeDirty`，两条路径的性能差未见文档。
8. `SceneBuilder` 的 `layer_stack_` 永不弹出根层（`PopLayer` 只在 `size() > 1` 时 pop），因此 Scene 的根永远是 `ContainerLayer`；若出现多个 root 层（两次 build 之间未清栈）只有 `FML_DCHECK` 兜底，行为未定义。
9. Impeller 的 `FirstPassDispatcher` + `CanvasDlDispatcher` 两遍 `Dispatch` 在离屏路径（`RenderToTarget`）里是显式的；整帧路径（`SurfaceFrame::Encode` → `RenderToTarget`）是否也两遍，从 [`dl_dispatcher.cc:1393`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1393) 只能看到一遍 `Dispatch` 到 `CanvasDlDispatcher`，`FirstPassDispatcher` 的调用点需进一步确认。
10. `SurfaceFrame` 在 Impeller 下把整棵 Layer 树重录成一个 DisplayList；这与 Skia 路径「每个 DisplayList 立即回放」的语义差异，在出现超大树（几十万个 op）时是否有内存峰值问题，本树无法验证。
11. `GPUSurfaceGLImpeller`/`GPUSurfaceVulkanImpeller::EnableRasterCache` 均返回 `false`，即 Impeller 关闭了 flow 的 RasterCache；Impeller 自己是否有等价的「已光栅化子树复用」机制（`ContentContext` 的 render target cache？），未在 `impeller/entity/contents/content_context.cc` 中逐条核对。
12. Android 的 `kImpellerAutoselect` 会按 `api_level` 与 `IsVivante()` 等判据动态降级，黑名单数据在运行时下发；本树只见判据不见数据，实际设备上的分派结果无法静态确定。
