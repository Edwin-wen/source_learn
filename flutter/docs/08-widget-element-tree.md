---
doc_id: FLOW-08
title: Widget/Element 树与状态：build 调度、复用与依赖传播
owner: flow-widget
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "runApp → WidgetsFlutterBinding → RootWidget/RootElement 的引导链路（binding.dart）"
  - "三棵树的分工：Widget 是 @immutable 配置，Element 是树节点与状态持有者，RenderObject 负责 layout/paint"
  - "脏标记与调度：Element.markNeedsBuild → BuildOwner.scheduleBuildFor → BuildScope._dirtyElements 按深度排序 → BuildOwner.buildScope"
  - "更新算法：Element.updateChild 的 canUpdate/update/inflateWidget 三分支，以及 updateChildren 的 key 匹配（首尾裁剪 + 中间 key 表）"
  - "生命周期：mount / activate / deactivate / unmount，_InactiveElements 的一帧保留期"
  - "依赖传播：InheritedWidget/InheritedElement 的 _dependencies、_dependents、notifyClients/notifyDependent"
  - "状态：State.setState、StatefulElement._firstBuild、didUpdateWidget 的触发条件"
  - "Key 语义：LocalKey/GlobalKey/canUpdate、GlobalKey._retakeInactiveElement 的跨父级迁移"
  - "从 build 到 layout 的最后一跳：updateRenderObject 的 setter 与 markNeedsLayout 条件"
  - "反模式断言：build 内 setState、跨 async gap 使用 BuildContext"
scope_out:
  - "布局算法细节（RenderBox.performLayout、约束求解）→ FLOW-06"
  - "Layer 树 → Scene → 光栅化的引擎内部 → FLOW-05/FLOW-06"
  - "具体 Material/Cupertino 组件的用法与语义"
  - "web_ui 下 dart:ui 的替代实现 → FLOW-10"
  - "热重载的 VM/DevFS 侧机制 → FLOW-03（本篇只覆盖框架侧 reassemble 与 Element 生命周期）"
entry_anchor: "void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946"
exit_anchor:  "Element.updateChild @ packages/flutter/lib/src/widgets/framework.dart:4017"
handoff:
  - peer: FLOW-06
    direction: out
    anchor_id: "H-WIDGET-TO-RENDER"
    from: "build 阶段产出 Element 树并同步 RenderObject 树；帧内 flushLayout/flushCompositingBits/flushPaint 接手"
    to:   "void WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582"
unverifiable:
  - "编译/运行验证：本树无 bin/cache、无引擎 build 目录，无法构建也无法跑 widget test，所有时序结论均来自源码阅读而非实测 trace"
  - "性能数字：O(dirty) 是算法复杂度结论（BuildScope._flushDirtyElements 只遍历 _dirtyElements），未做 benchmark"
  - "web_ui 路径：本篇锚点全部取自 native 通用 Dart 代码；web_ui 的 Element 构建是否有额外分支（如 platform view 的独立 render tree）未展开，属 FLOW-10"
  - "Layer→Scene 之后的光栅化（Skia/Impeller）：本树 engine/src/flutter/skia 仅有 BUILD.gn 与 modules/，无 Skia 源码，无法验证"
  - "RenderObject 的 layout/paint 内部算法：属 FLOW-06 范围，本篇只给分派点"
open_questions:
  - "为什么 _dirtyElements 需要在构建过程中 resort（_dirtyElementIndexAfter 的索引左移修正），而不是使用按深度分桶的结构？代码只有 assert 与注释说明正确性，未找到设计文档"
  - "BuildScope 作为独立类（2719 行）与 LayoutBuilder 的 _LayoutBuilderElement 耦合较深；嵌套 LayoutBuilder 下重建顺序是否被测试覆盖，未在 packages/flutter/test 中逐条核对"
  - "Element._hadUnsatisfiedDependencies 在 release 下仍参与 activate() 的 didChangeDependencies 判定，其语义边界（依赖查找失败后又被激活）未见文档化说明"
  - "GlobalKey 重复使用的检测主要靠 debug-only 的 _debugElementsThatWillNeedToBeRebuiltDueToGlobalKeyShenanigans；release 下出现重复 key 的实际行为未验证（无运行环境）"
  - "runApp 的 scheduleAttachRootWidget 用 Timer.run 延迟到微任务之后，与 scheduleWarmUpFrame 的配合时序在测试环境中如何对齐，未在 test 侧核对"
  - "Widget 上的 @pragma('track-creation-locations') 是否改变 const 折叠或内存布局，未找到说明"
  - "Element._debugConcreteSubtype 与 Widget._debugConcreteSubtype 的编码只有注释约束、没有断言强制同步，新增第三种组合型 Element 时是否会静默错配未验证"
---

# FLOW-08 Widget/Element 树与状态：build 调度、复用与依赖传播

> 版本口径：`master` @ `b83ab5fcd42`（`3.33.0-0.0.pre-8984-gb83ab5fcd42`）。
> 所有行号为本树 `grep -n` 实测。本篇纯 Dart，不涉及 Skia/引擎内部实现。

---

## 1. 一句话总览

`runApp` 把一个不可变的 `Widget` 配置挂成 `RootElement`，此后**每一帧只做两件事**：把「被标记为脏」的 `Element`（数量 = O(dirty)，不是 O(tree)）按深度顺序重建，再用 `updateChild` 的 `runtimeType + key` 匹配规则就地复用旧 `Element`、同步底下的 `RenderObject`，最后由 `WidgetsBinding.drawFrame` 把控制权交给 `RendererBinding` 去做 layout/paint/composite。

---

## 2. 时序图

一次 `setState` 到像素变化（不含光栅化细节，光栅化见 FLOW-06）：

```mermaid
sequenceDiagram
    autonumber
    participant U as 用户回调
    participant S as State
    participant E as StatefulElement
    participant BO as BuildOwner
    participant BS as BuildScope
    participant WB as WidgetsBinding
    participant RB as RendererBinding
    participant RO as RenderObject
    participant RV as RenderView

    U->>S: setState(fn)
    S->>S: 断言 _debugLifecycleState != defunct
    S->>S: fn()（同步执行，返回值不得是 Future）
    S->>E: _element.markNeedsBuild()
    E->>E: 断言：非 _debugBuilding，或当前构建目标是自己的祖先
    E->>BO: scheduleBuildFor(this)
    BO->>BS: _scheduleBuildFor(element)
    BS->>BS: if (!_inDirtyList) _dirtyElements.add(element)
    BS->>WB: onBuildScheduled → _handleBuildScheduled
    WB->>WB: ensureVisualUpdate()（安排下一帧）

    Note over WB: 下一帧 vsync
    WB->>WB: drawFrame()
    WB->>BO: buildScope(rootElement)
    BO->>BS: _flushDirtyElements(debugBuildRoot)
    BS->>BS: _dirtyElements.sort(Element._sort)  // 深度升序
    loop 逐个脏元素（O(dirty)）
        BS->>E: _tryRebuild → rebuild()
        E->>E: performRebuild(): build() 生成新 Widget
        E->>E: updateChild(_child, built, slot)
        E->>E: Widget.canUpdate(old, new) ? child.update(new) : inflateWidget(new)
        E->>RO: widget.updateRenderObject(this, renderObject)
        RO->>RO: setter 内 if (值变了) markNeedsLayout()
    end
    WB->>RB: super.drawFrame()
    RB->>RO: rootPipelineOwner.flushLayout()
    RB->>RO: flushCompositingBits()
    RB->>RO: flushPaint()
    RB->>RV: compositeFrame()
    RV->>RV: layer.buildScene(SceneBuilder) → _view.render(scene)
    WB->>BO: finalizeTree() → _InactiveElements._unmountAll() → State.dispose()
```

关键点：**从 `setState` 到 `buildScope` 之间没有任何树遍历**，只有一次 `List.add` 和一次 `scheduleFrame`；真正的「树」只在 `performRebuild` 里沿被重建节点的子树向下走。

---

## 3. 分阶段正文

### 3.1 阶段一：引导 —— `runApp` 如何造出第一棵 Element 树

**做什么**

`runApp(app)` 做三件事：确保 binding 初始化、用默认 `View` 包住用户 widget、把「挂根」与「预热一帧」都排进调度队列。

```dart
void runApp(Widget app) {
  final WidgetsBinding binding = WidgetsFlutterBinding.ensureInitialized();
  _runWidget(binding.wrapWithDefaultView(app), binding, 'runApp');
}
```

`_runWidget` 只做两件事：`..scheduleAttachRootWidget(app)..scheduleWarmUpFrame()`。`scheduleAttachRootWidget` 用 `Timer.run` 把 `attachRootWidget` 推到微任务队列之后；`attachRootWidget` 再把用户 widget 包进 `RootWidget`，交给 `attachToBuildOwner`。

**关键锚点**

- [`void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)
- [`_runWidget @ packages/flutter/lib/src/widgets/binding.dart:2011`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2011)
- [`scheduleAttachRootWidget @ packages/flutter/lib/src/widgets/binding.dart:1703`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1703)
- [`attachRootWidget @ packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718)
- [`attachToBuildOwner @ packages/flutter/lib/src/widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731)
- [`RootWidget @ packages/flutter/lib/src/widgets/binding.dart:2046`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2046)
- [`RootWidget.attach @ packages/flutter/lib/src/widgets/binding.dart:2068`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2068)
- [`RootElement @ packages/flutter/lib/src/widgets/binding.dart:2099`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2099)
- [`RootElementMixin.assignOwner @ packages/flutter/lib/src/widgets/framework.dart:7087`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7087)

`RootWidget.attach` 是「第一次」与「后续」的分岔口：`element == null` 时 `lockState` 里 `createElement()` + `assignOwner(owner)`，再在 `buildScope` 里 `mount(null, null)`；否则把新 widget 存进 `_newWidget` 并 `markNeedsBuild()`。

**为什么这么设计**

- `Timer.run` 而不是同步挂载：让 `runApp` 返回后、首帧之前留出插入其他初始化（`ensureInitialized` 的后续、测试的 `pumpWidget`）的机会，避免在 `runApp` 内部就触发一次同步 build。
- `RootWidget`/`RootElement` 而不是 `RenderObjectToWidgetAdapter`：自 2023-07 的多视图重构（`git log -S "class RootWidget extends Widget"` → `6f09064e785`，2023-07-17，*Stand-alone widget tree with multiple render trees to enable multi-view rendering*）之后，Element 树可以脱离「已存在的 render tree」独立引导；`RenderObjectToWidgetAdapter` 退居为需要外部 `container` 的备用入口（[`adapter.dart:23`](../../../flutter/packages/flutter/lib/src/widgets/adapter.dart#L23)），框架内已不再调用它，仅文档交叉引用。
- 真正的 `RenderView` 由 `View` widget 子树里的 `_RawViewInternal` 创建：`_RawViewElement.mount` 里 `_effectivePipelineOwner.rootNode = renderObject`，这才把 render tree 接到 `PipelineOwner`。

**常见误解**

- 「`runApp` 会同步构建整棵树」——不会。`attachRootWidget` 是延迟的；首帧由 `scheduleWarmUpFrame` 驱动。
- 「`RootElement` 有 `build()`」——没有。它的 `debugDoingBuild` 恒为 false，`_rebuild()` 直接 `updateChild(_child, (widget as RootWidget).child, null)`。
- 「必须用 `RenderObjectToWidgetAdapter` 才能起 render tree」——当前版本用 `View` + `_RawViewInternal`；`adapter.dart` 只是兼容入口。

---

### 3.2 阶段二：三棵树的定义与四种 Element

**做什么**

- **Widget**：`@immutable` 的配置描述，`const Widget({this.key})`，唯一可变语义是 `key`；`Widget.operator ==` 被 `@nonVirtual` 锁成引用相等（[`framework.dart:368`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L368)），这与「`canUpdate` 只比较 `runtimeType` 与 `key`」互为支撑。
- **Element**：真正的树节点，`abstract class Element extends DiagnosticableTree implements BuildContext`。所以 `BuildContext` 就是 `Element`——文档原话在 [`framework.dart:2328`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2328)：「BuildContext objects are actually Element objects」。
- **RenderObject**：布局与绘制的执行者，由 `RenderObjectWidget.createElement()` 返回的 `RenderObjectElement` 在 `mount` 里 `createRenderObject` 得到。

四种关键 Element 的分工：

| 类型 | 锚点 | 职责 | 有无 RenderObject |
| --- | --- | --- | --- |
| `ComponentElement` | [`packages/flutter/lib/src/widgets/framework.dart:5810`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5810) | 组合型：`build()` 产出子 widget，再 `updateChild` | 无（`renderObjectAttachingChild` 指向 `_child`） |
| `StatelessElement` | [`packages/flutter/lib/src/widgets/framework.dart:5919`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5919) | `build() => (widget as StatelessWidget).build(this)` | 无 |
| `StatefulElement` | [`packages/flutter/lib/src/widgets/framework.dart:5935`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5935) | 持有 `State`，`build() => state.build(this)` | 无 |
| `ProxyElement` | [`packages/flutter/lib/src/widgets/framework.dart:6177`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6177) | 单子透传，`build() => (widget as ProxyWidget).child` | 无；但负责在 `update` 时 `notifyClients` |
| `RenderObjectElement` | [`packages/flutter/lib/src/widgets/framework.dart:6659`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6659) | `createRenderObject` / `updateRenderObject` / `insertRenderObjectChild` | 有 |

**关键锚点**

- [`Widget @ packages/flutter/lib/src/widgets/framework.dart:314`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L314)
- [`Widget.key @ packages/flutter/lib/src/widgets/framework.dart:340`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L340)
- [`Widget.createElement @ packages/flutter/lib/src/widgets/framework.dart:351`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L351)
- [`Element @ packages/flutter/lib/src/widgets/framework.dart:3592`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3592)
- [`Element.widget @ packages/flutter/lib/src/widgets/framework.dart:3688`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3688)
- [`Element.renderObject @ packages/flutter/lib/src/widgets/framework.dart:3814`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3814)
- [`RenderObjectWidget @ packages/flutter/lib/src/widgets/framework.dart:1915`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1915)
- [`RenderObjectWidget.createRenderObject @ packages/flutter/lib/src/widgets/framework.dart:1936`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1936)
- [`RenderObjectWidget.updateRenderObject @ packages/flutter/lib/src/widgets/framework.dart:1948`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1948)
- [`ComponentElement @ packages/flutter/lib/src/widgets/framework.dart:5810`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5810)
- [`ProxyElement @ packages/flutter/lib/src/widgets/framework.dart:6177`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6177)
- [`RenderObjectElement @ packages/flutter/lib/src/widgets/framework.dart:6659`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6659)

**为什么这么设计**

Widget 轻、可丢弃、可复用（`const` 构造 + 缓存即优化）；Element 重、长寿命、持有 `State` 与 `_dependencies`；RenderObject 最重，持有布局结果与图层句柄。三者分离的直接收益：**重建 widget 不等于重建状态，也不等于重新布局**。`StatefulWidget` 的文档甚至把它写成性能建议：把状态下沉、缓存子树 widget、用 `const`、不要改子树深度。

**常见误解**

- 「widget 是树节点」——widget 只是**配置**；同一 widget 实例可以被 inflate 多次（`Widget.createElement` 文档明说「a given widget can be included in the tree zero or more times」）。
- 「`context` 是个独立对象」——`context` 就是 `Element` 本身，`BuildContext` 只是收窄的接口，目的是「discourage direct manipulation」。
- 「`StatefulElement` 有 RenderObject」——没有。它必须靠子树里的 `RenderObjectElement` 才碰得到 RenderObject，`Element.renderObject` 会向下找到第一个 `RenderObjectElement`。

---

### 3.3 阶段三：脏标记与 buildScope —— 唯一 O(dirty) 的一步

**做什么**

`setState` → `State._element.markNeedsBuild()` →（若 `dirty` 已为 true 直接返回）`_dirty = true` → `owner!.scheduleBuildFor(this)` → `BuildScope._scheduleBuildFor` 把 element 追加进 `_dirtyElements` 并（若尚未排帧）通过 `onBuildScheduled` 回调 `ensureVisualUpdate()`。

帧内 `WidgetsBinding.drawFrame` 调 `buildOwner!.buildScope(rootElement!)`，`buildScope` 只在有 `callback` 或 `_dirtyElements` 非空时才继续；随后 `_flushDirtyElements` **先排序**（`_dirtyElements.sort(Element._sort)`，按 `depth` 升序、同深度时非脏在前），再顺序 `_tryRebuild`。

**关键锚点**

- [`State.setState @ packages/flutter/lib/src/widgets/framework.dart:1164`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1164)
- [`State.setState → _element.markNeedsBuild @ packages/flutter/lib/src/widgets/framework.dart:1225`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1225)
- [`Element.markNeedsBuild @ packages/flutter/lib/src/widgets/framework.dart:5374`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5374)
- [`Element.dirty @ packages/flutter/lib/src/widgets/framework.dart:5357`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5357)
- [`BuildOwner @ packages/flutter/lib/src/widgets/framework.dart:2936`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2936)
- [`BuildOwner.scheduleBuildFor @ packages/flutter/lib/src/widgets/framework.dart:2971`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2971)
- [`BuildScope @ packages/flutter/lib/src/widgets/framework.dart:2719`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2719)
- [`BuildScope._dirtyElements @ packages/flutter/lib/src/widgets/framework.dart:2746`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2746)
- [`BuildScope._scheduleBuildFor @ packages/flutter/lib/src/widgets/framework.dart:2751`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2751)
- [`BuildScope._flushDirtyElements @ packages/flutter/lib/src/widgets/framework.dart:2833`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2833)
- [`BuildScope._dirtyElementIndexAfter @ packages/flutter/lib/src/widgets/framework.dart:2884`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2884)
- [`Element._sort @ packages/flutter/lib/src/widgets/framework.dart:3651`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3651)
- [`BuildOwner.buildScope @ packages/flutter/lib/src/widgets/framework.dart:3091`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3091)
- [`Element.rebuild @ packages/flutter/lib/src/widgets/framework.dart:5538`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5538)
- [`WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)
- [`WidgetsBinding.drawFrame → buildOwner.buildScope @ packages/flutter/lib/src/widgets/binding.dart:1617`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1617)
- [`BuildOwner.onBuildScheduled @ packages/flutter/lib/src/widgets/framework.dart:2949`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2949)
- [`WidgetsBinding._handleBuildScheduled @ packages/flutter/lib/src/widgets/binding.dart:1476`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1476)

**为什么这么设计**

1. **按深度排序是为了「父先于子」**：父被重建时其 `build` 会用 `updateChild` 直接更新子，子若已在脏列表里，稍后 `_tryRebuild` 会发现它已 `!dirty` 而空转。深度序把「父子在同一帧都被标脏」的重复劳动降到接近零。
2. **排序还带 `dirty` 次序作为同深度 tiebreak**：把「已经干净的」排在前面。这不是美观问题——`_dirtyElementIndexAfter` 在构建过程中若检测到新脏元素（`_dirtyElementsNeedsResorting` 被置 true），会重新排序并把索引向左回退到「最右侧干净节点之后」，正是依赖这个次序。该 tiebreak 是 2022-05-23 `41c606335646`（*Sped up Element._sort (#104103)*）加的，`git show` 可见改动前是四次比较，改动后是一次减法加 dirty 比较。
3. **`BuildScope` 独立成类**（2024-06-03 `8e15e56c817`，*Reland "Prevent LayoutBuilder from rebuilding more than once"*）：`LayoutBuilder` 需要自己的脏列表，不允许子元素在拿到约束前重建。`_LayoutBuilderElement` 覆写 `buildScope` 返回自己的 `BuildScope`。
4. **`_flushDirtyElements` 末尾统一清 `_inDirtyList`、清空列表、复位 `_buildScheduled`**，保证异常路径下状态可恢复。

**常见误解**

- 「`setState` 会立刻 rebuild」——不会，只标脏 + 排帧。
- 「`buildScope` 会遍历整棵树找脏节点」——不会，它只消费 `_dirtyElements`。
- 「`setState` 的回调必须返回值」——不；但返回 `Future` 会被断言拦下（[`framework.dart:1209`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1209)）。
- 「`LayoutBuilder` 的 build 也在主脏列表里」——不在，它在自己的 `BuildScope`。

---

### 3.4 阶段四：`updateChild` —— Element 复用的唯一入口

**做什么**

`Element.updateChild(child, newWidget, newSlot)` 是整个复用算法的核心，四分支：

| 情形 | 行为 |
| --- | --- |
| `newWidget == null` 且 `child != null` | `deactivateChild(child)`，返回 null |
| `child != null` 且 `child.widget == newWidget`（引用相等） | 什么都不做（仅必要时 `updateSlotForChild`），返回原 child |
| `child != null` 且 `Widget.canUpdate(old, new)` | `child.update(newWidget)`，返回原 child |
| 否则 | `deactivateChild(child)` + `inflateWidget(newWidget, newSlot)` |

`Widget.canUpdate` 只有一行：

```dart
static bool canUpdate(Widget oldWidget, Widget newWidget) {
  return oldWidget.runtimeType == newWidget.runtimeType && oldWidget.key == newWidget.key;
}
```

**关键锚点**

- [`Element.updateChild @ packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017)
- [`Widget.canUpdate @ packages/flutter/lib/src/widgets/framework.dart:384`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L384)
- [`Element.update @ packages/flutter/lib/src/widgets/framework.dart:4410`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4410)
- [`Element.inflateWidget @ packages/flutter/lib/src/widgets/framework.dart:4591`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4591)
- [`Element.deactivateChild @ packages/flutter/lib/src/widgets/framework.dart:4667`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4667)
- [`ComponentElement.performRebuild → updateChild @ packages/flutter/lib/src/widgets/framework.dart:5876`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5876)
- [`StatelessElement.update @ packages/flutter/lib/src/widgets/framework.dart:5927`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5927)
- [`StatefulElement.update @ packages/flutter/lib/src/widgets/framework.dart:6021`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6021)
- [`ProxyElement.update @ packages/flutter/lib/src/widgets/framework.dart:6185`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6185)

`inflateWidget` 里还有一条捷径：若新 widget 带 `GlobalKey`，先 `_retakeInactiveElement(key, newWidget)`，命中则 `_activateWithParent` + 递归 `updateChild`，把旧 Element 连同其 `State` 整体搬过来；否则 `newWidget.createElement()` + `mount`。

**为什么这么设计**

- **`runtimeType + key` 而不是深度比较 widget 字段**：字段比较对深层 widget 是 O(subtree)，而且 `Widget` 被 `@nonVirtual` 固定为引用相等，框架明确拒绝「值相等即复用」的语义——这既是性能选择也是语义选择（相同配置的两个 widget 仍是两个位置）。
- **`child.widget == newWidget` 的引用相等短路**：`const` widget 与缓存 widget 会命中这一分支，整个子树连 `update` 都不用走。这是「用 `const` 优化」在代码里的落点。
- **`deactivateChild` 而不是立即 unmount**：给 `GlobalKey` 迁移留出同一帧内的窗口（见 3.6）。

**常见误解**

- 「`key` 相同、类型不同可以复用」——**不行**。`canUpdate` 是 `&&`：`runtimeType` 不同直接 false，走 `deactivateChild` + `inflateWidget`，旧 `Element` 及其 `State` 被丢弃（`State.dispose` 在本帧末调用）。key 相同只保证「若类型也相同则一定复用」，并不豁免类型检查。
- 「不写 key 就一定复用」——同位置、同类型、且列表长度/顺序稳定时才复用；无 key 的列表项在 `updateChildren` 中「可能被同步，但没有保证」。
- 「`update` 会重新 `createRenderObject`」——不会，`update` 只调 `updateRenderObject`；`createRenderObject` 只在 `mount` 里调一次。

---

### 3.5 阶段五：`updateChildren` —— 多子列表的 key 匹配

**做什么**

`MultiChildRenderObjectElement` 的 `update` 调 `updateChildren`，算法注释写得很清楚（[`framework.dart:4160`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4160) 起的注释块），六步：

1. 从顶部逐项比对，`canUpdate` 通过就 `updateChild`，一旦不匹配即停。
2. 从底部只**扫描**不同步，直到不匹配。
3. 扫描旧列表中段，带 key 的进 `oldKeyedChildren` 表，无 key 的直接 `deactivateChild`。
4. 正向遍历新列表中段：无 key 的配 null（必然新建）；有 key 的查表，命中且 `canUpdate` 才复用并移出表，不命中则「假装没看见」（`oldChild = null`）。
5. 同步底部。
6. 表中剩余项 `deactivateChild`。

**关键锚点**

- [`Element.updateChildren @ packages/flutter/lib/src/widgets/framework.dart:4160`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4160)
- [`oldKeyedChildren[oldChild.widget.key!] @ packages/flutter/lib/src/widgets/framework.dart:4260`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4260)
- `oldChild = null` @ [packages/flutter/lib/src/widgets/framework.dart:4283](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4283)
- [`MultiChildRenderObjectElement @ packages/flutter/lib/src/widgets/framework.dart:7210`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7210)

**为什么这么设计**

绝大多数列表更新只有「一处插入/删除」。首尾裁剪把公共前缀与后缀的处理压到 O(1) 次比较（每项仍是 O(1) 的 `canUpdate`），只有真正变动的中段才建 `Map<Key, Element>`。这是「针对常见情形优化」的教科书实现，注释里也这么写。

**常见误解**

- 「无 key 列表重排会全部重建」——不是全部。相同位置的同类型项仍会被复用，只是「语义上可能错位」（item 的 `State` 跟着位置走而不是跟着数据走）。
- 「key 必须全局唯一」——`LocalKey` 只要求**同级唯一**；`GlobalKey` 才是全树唯一。

---

### 3.6 阶段六：Key 语义与 GlobalKey 的跨父级迁移

**做什么**

- `Key` 是标记接口；`LocalKey`（`ValueKey`/`UniqueKey`/`ObjectKey`/`KeyedSubtree`）只在同父级比较；`GlobalKey` 额外维护一个全树注册表 `BuildOwner._globalKeyRegistry`。
- `Element.mount` 时若 `widget.key is GlobalKey` 则 `_registerGlobalKey`；`unmount` 时 `_unregisterGlobalKey`。注册表就是 `GlobalKey.currentContext` / `currentState` 的数据源。
- 迁移发生在 `inflateWidget`：`_retakeInactiveElement` 用 `key._currentElement` 找到旧 element，若 `!canUpdate` 则放弃；否则 `parent.forgetChild(element)` + `parent.deactivateChild(element)` 把它从旧父级摘掉，再从 `_inactiveElements` 移除，返回给调用方 `_activateWithParent(this, newSlot)`。
- `_activateWithParent` 里 `_updateDepth(parent.depth)`（递归修正整棵子树的 `_depth`）、`_updateBuildScopeRecursively()`（若 scope 变了，清 `_inDirtyList` 并重挂）、`_activateRecursively`（逐个子树 `activate`）、`attachRenderObject(newSlot)`。

**关键锚点**

- [`Key @ packages/flutter/lib/src/foundation/key.dart:40`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L40)
- [`LocalKey @ packages/flutter/lib/src/foundation/key.dart:62`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L62)
- [`ValueKey @ packages/flutter/lib/src/foundation/key.dart:137`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L137)
- [`UniqueKey @ packages/flutter/lib/src/foundation/key.dart:72`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L72)
- [`GlobalKey @ packages/flutter/lib/src/widgets/framework.dart:160`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L160)
- [`GlobalKey._currentElement @ packages/flutter/lib/src/widgets/framework.dart:174`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L174)
- [`BuildOwner._globalKeyRegistry @ packages/flutter/lib/src/widgets/framework.dart:3183`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3183)
- [`BuildOwner._registerGlobalKey @ packages/flutter/lib/src/widgets/framework.dart:3212`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3212)
- [`BuildOwner._unregisterGlobalKey @ packages/flutter/lib/src/widgets/framework.dart:3224`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3224)
- [`Element.mount 注册 GlobalKey @ packages/flutter/lib/src/widgets/framework.dart:4391`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4391)
- [`Element._retakeInactiveElement @ packages/flutter/lib/src/widgets/framework.dart:4516`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4516)
- [`Widget.canUpdate(element.widget, newWidget) @ packages/flutter/lib/src/widgets/framework.dart:4527`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4527)
- [`Element._activateWithParent @ packages/flutter/lib/src/widgets/framework.dart:4752`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4752)
- [`Element._updateDepth @ packages/flutter/lib/src/widgets/framework.dart:4462`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4462)
- [`Element._updateBuildScopeRecursively @ packages/flutter/lib/src/widgets/framework.dart:4472`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4472)
- [`Element.activate @ packages/flutter/lib/src/widgets/framework.dart:4789`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4789)

**为什么这么设计**

`GlobalKey` 存在的唯一目的就是「保住 `State` 的同时换父级」：动画中一棵子树从 `Row` 挪到 `Column`、`Overlay` 里的对话框、`Hero` 飞行，都依赖它。代价是一个全树 `Map` 的注册/注销，以及 `_updateDepth` 的递归修正——所以框架文档明确建议「让 `State` 持有 `GlobalKey`，不要在 `build` 里每次 new」。

**常见误解**

- 「`GlobalKey` 能跨帧无限期保留」——不能。`deactivate` 后只保留到本帧末，`finalizeTree` 里 `_unmountAll` 会把未认领的全部 `unmount`。
- 「两个 widget 用同一个 `GlobalKey` 只是最后一个赢」——同级重复会直接抛错（[`framework.dart:4543`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4543)："A GlobalKey was used multiple times inside one widget's child list."）。
- 「`activate` 不会触发 rebuild」——`StatefulElement.activate` 会 `markNeedsBuild()`，因为 `State` 可能在 `deactivate` 里释放了资源，必须重建来重新申请。

---

### 3.7 阶段七：生命周期 —— initial / active / inactive / defunct

**做什么**

`_ElementLifecycle`（[`framework.dart:2080`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2080)）四态：

- `initial` → `mount` → `active`：`_parent`/`_slot`/`_owner`/`_parentBuildScope`/`_depth` 一次性写定，`_updateInheritance()` 与 `attachNotificationTree()`。
- `active` → `deactivateChild` →（进 `_InactiveElements`）→ `deactivate` → `inactive`：`_ensureDeactivated` 逐条 `dependency.removeDependent(this)`，并把 `_inheritedElements = null`。
- `inactive` → `activate`（被 `GlobalKey` 认领）→ `active`：清空 `_dependencies`、`_updateInheritance()`、若 `_dirty` 重新入列、`hadDependencies` 则 `didChangeDependencies()`。
- `inactive` → 帧末 `finalizeTree` → `unmount` → `defunct`：注销 `GlobalKey`、`_widget = null`、`_dependencies = null`；`StatefulElement.unmount` 先 `state.dispose()` 再 `state._element = null`。

`_InactiveElements._unmountAll` 有个容易忽略的细节：先按 `_sort` 排序，再 `.reversed.forEach(_unmount)`——即**先卸载深层节点**，保证 `dispose` 顺序是子先于父。

**关键锚点**

- [`_ElementLifecycle @ packages/flutter/lib/src/widgets/framework.dart:2080`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2080)
- [`_InactiveElements @ packages/flutter/lib/src/widgets/framework.dart:2123`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2123)
- [`_InactiveElements._unmountAll @ packages/flutter/lib/src/widgets/framework.dart:2145`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2145)
- [`Element.mount @ packages/flutter/lib/src/widgets/framework.dart:4363`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4363)
- [`Element.deactivate @ packages/flutter/lib/src/widgets/framework.dart:4832`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4832)
- [`Element._ensureDeactivated @ packages/flutter/lib/src/widgets/framework.dart:4843`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4843)
- [`Element.unmount @ packages/flutter/lib/src/widgets/framework.dart:4886`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4886)
- [`StatefulElement.unmount @ packages/flutter/lib/src/widgets/framework.dart:6063`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6063)
- [`StatefulElement.activate @ packages/flutter/lib/src/widgets/framework.dart:6046`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6046)
- [`BuildOwner.finalizeTree @ packages/flutter/lib/src/widgets/framework.dart:3374`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3374)
- [`WidgetsBinding.drawFrame → finalizeTree @ packages/flutter/lib/src/widgets/binding.dart:1624`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1624)

**为什么这么设计**

`inactive` 这一态存在的理由就是给 `GlobalKey` 迁移留「同一帧内的悔改机会」。若没有它，任何换父级都必然销毁重建，`State` 与动画进度全丢。`_ensureDeactivated` 清理依赖但**故意不清空 `_dependencies` 集合**（注释明说：如果不再复用无所谓，如果复用则在 `activate` 里清），这样 `activate` 能据 `hadDependencies` 决定是否补一次 `didChangeDependencies`。

**常见误解**

- 「`deactivate` 等于 `dispose`」——不等。`dispose` 在 `unmount` 里，帧末才发生。
- 「`unmount` 顺序无所谓」——有所谓，`.reversed` 保证子先父后。
- 「`deactivate` 后还能读 `context` 的祖先」——断言会拦（[`framework.dart:5085`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5085)）。

---

### 3.8 阶段八：依赖传播 —— 为什么 `InheritedWidget` 变了只有依赖者重建

**做什么**

依赖是**在查找时被动记录**的，不需要任何显式订阅：

1. `Element._inheritedElements` 是一个 `PersistentHashMap<Type, InheritedElement>`，沿树向下继承（`_updateInheritance`：默认 `= _parent?._inheritedElements`；`InheritedElement` 覆写为在父表基础上 `put(widget.runtimeType, this)`）。用持久化哈希表是为了让「父子共享前缀」零拷贝。
2. 业务代码在 `build` 里调 `Theme.of(context)` → `dependOnInheritedWidgetOfExactType<T>()` → 从 `_inheritedElements[T]` 拿到祖先 `InheritedElement`（O(1)，不是向上遍历）→ `dependOnInheritedElement(ancestor)`：
   - `(_dependencies ??= HashSet<InheritedElement>()).add(ancestor)` —— 记录在**依赖者**身上；
   - `ancestor.updateDependencies(this, aspect)` → 默认 `setDependencies(dependent, null)` → `_dependents[dependent] = null` —— 记录在**被依赖者**身上。
3. 祖先 `InheritedWidget` 被重建 → `ProxyElement.update` → `updated(oldWidget)` → `InheritedElement.updated` 先问 `updateShouldNotify(oldWidget)`，为 true 才 `super.updated` → `notifyClients(oldWidget)`。
4. `notifyClients` 只遍历 `_dependents.keys`，对每个调 `notifyDependent(oldWidget, dependent)` → 默认 `dependent.didChangeDependencies()` → `markNeedsBuild()`。

所以：**「变了」由 `updateShouldNotify` 决定，「通知谁」由 `_dependents` 决定，二者交叉后进脏列表的只有依赖者**。未被依赖的子孙哪怕在同一子树下也不会被标脏——它们的 `Element.widget` 仍是旧的 `InheritedWidget` 实例，但没人读它。

**关键锚点**

- [`InheritedWidget @ packages/flutter/lib/src/widgets/framework.dart:1877`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1877)
- [`InheritedWidget.updateShouldNotify @ packages/flutter/lib/src/widgets/framework.dart:1898`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1898)
- [`Element._inheritedElements @ packages/flutter/lib/src/widgets/framework.dart:5077`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5077)
- [`Element._dependencies @ packages/flutter/lib/src/widgets/framework.dart:5078`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5078)
- [`Element.dependOnInheritedElement @ packages/flutter/lib/src/widgets/framework.dart:5109`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5109)
- [`Element.dependOnInheritedWidgetOfExactType @ packages/flutter/lib/src/widgets/framework.dart:5116`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5116)
- [`Element._updateInheritance @ packages/flutter/lib/src/widgets/framework.dart:5151`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5151)
- [`Element.didChangeDependencies @ packages/flutter/lib/src/widgets/framework.dart:5225`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5225)
- [`InheritedElement @ packages/flutter/lib/src/widgets/framework.dart:6294`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6294)
- [`InheritedElement._dependents @ packages/flutter/lib/src/widgets/framework.dart:6298`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6298)
- [`InheritedElement._updateInheritance @ packages/flutter/lib/src/widgets/framework.dart:6301`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6301)
- [`InheritedElement.updateDependencies @ packages/flutter/lib/src/widgets/framework.dart:6399`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6399)
- [`InheritedElement.notifyDependent @ packages/flutter/lib/src/widgets/framework.dart:6420`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6420)
- [`InheritedElement.updated @ packages/flutter/lib/src/widgets/framework.dart:6444`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6444)
- [`InheritedElement.notifyClients @ packages/flutter/lib/src/widgets/framework.dart:6462`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6462)
- [`ProxyElement.updated @ packages/flutter/lib/src/widgets/framework.dart:6200`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6200)
- [`InheritedModelElement.updateDependencies @ packages/flutter/lib/src/widgets/inherited_model.dart:224`](../../../flutter/packages/flutter/lib/src/widgets/inherited_model.dart#L224)

**为什么这么设计**

- **被动记录**：若要求显式 `subscribe`/`unsubscribe`，每个 `build` 都要成对维护，`build` 重入、条件分支、提前 return 都会漏。把「读即依赖」做成查找副作用，语义上天然正确：这一帧读了什么，就在这一帧依赖什么。
- **`PersistentHashMap`**：`_updateInheritance` 在每个 `mount`/`activate` 都跑，若每次深拷贝 Map 就是 O(深度 × 类型数)。持久化结构让「子表 = 父表 + 一项」变成 O(log n) 且共享结构（2022-07-20 `81300293747`，*Use persistent hash map to store _inheritedWidgets*）。
- **`updateDependencies` 的 `aspect` 参数**：默认实现丢弃 aspect，`InheritedModel` 覆写它把 aspect 存进 `_dependents` 的值，再覆写 `notifyDependent` 只通知「aspect 变了」的依赖者——这是框架预留的「细粒度订阅」扩展点。

**常见误解**

- 「`InheritedWidget` 变了整棵子树重建」——只有 `_dependents` 里的 element 重建。
- 「`updateShouldNotify` 返回 false 就完全不通知」——对，`updated` 里先判它；但**自身仍会 `rebuild(force: true)`**（`ProxyElement.update` 在 `updated` 之后无条件 rebuild），因为它的子 widget 可能变了。
- 「`initState` 里可以 `Theme.of(context)`」——断言拦（[`framework.dart:6098`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6098)）。`initState` 时 `_debugLifecycleState == created`。
- 「依赖只在 `build` 里能建」——`didChangeDependencies` 也可以，且这是官方推荐的「一次读取、缓存到字段」的位置。

---

### 3.9 阶段九：状态 —— `setState` / `_firstBuild` / `didUpdateWidget`

**做什么**

- **首次构建**：`StatefulElement` 构造时 `_state = widget.createState()`，构造体里 `state._element = this`、`state._widget = widget`；`mount` → `ComponentElement._firstBuild` 被 `StatefulElement._firstBuild` 覆写为：`state.initState()` → `_debugLifecycleState = initialized` → `state.didChangeDependencies()` → `ready` → `super._firstBuild()`（即 `rebuild()`）。
- **`didChangeDependencies` 的延迟**：`StatefulElement.performRebuild` 开头若 `_didChangeDependencies` 为 true，先 `state.didChangeDependencies()` 再清标志。因为依赖变更可能发生在 build 之外（`notifyClients` 期间），不能在那一刻直接调用户代码。
- **`didUpdateWidget` 的触发条件**：只有 `StatefulElement.update(newWidget)` 才调，而 `update` 只在 `canUpdate` 为 true 时被 `updateChild` 调用。所以：**同位置 + 同 `runtimeType` + 同 `key`** 三个条件同时成立，`didUpdateWidget(oldWidget)` 才会执行，随后 `rebuild(force: true)`。
- **`setState` 的三条断言**：`defunct`（已 dispose）、`created && !mounted`（构造函数里）、回调返回 `Future`。

**关键锚点**

- [`State @ packages/flutter/lib/src/widgets/framework.dart:918`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L918)
- [`State.mounted @ packages/flutter/lib/src/widgets/framework.dart:975`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L975)
- [`State.didUpdateWidget @ packages/flutter/lib/src/widgets/framework.dart:1040`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1040)
- [`State.setState @ packages/flutter/lib/src/widgets/framework.dart:1164`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1164)
- [`setState() called after dispose() @ packages/flutter/lib/src/widgets/framework.dart:1168`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1168)
- [`setState() called in constructor @ packages/flutter/lib/src/widgets/framework.dart:1194`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1194)
- [`setState() callback argument returned a Future @ packages/flutter/lib/src/widgets/framework.dart:1209`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1209)
- [`StatefulElement @ packages/flutter/lib/src/widgets/framework.dart:5935`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5935)
- [`StatefulElement._firstBuild @ packages/flutter/lib/src/widgets/framework.dart:5983`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5983)
- [`StatefulElement.performRebuild @ packages/flutter/lib/src/widgets/framework.dart:6012`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6012)
- [`StatefulElement.update → didUpdateWidget @ packages/flutter/lib/src/widgets/framework.dart:6026`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6026)
- [`StatefulElement.didChangeDependencies @ packages/flutter/lib/src/widgets/framework.dart:6159`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6159)
- [`StatefulElement.unmount @ packages/flutter/lib/src/widgets/framework.dart:6063`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6063)
- [`state.dispose() @ packages/flutter/lib/src/widgets/framework.dart:6065`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6065)

**为什么这么设计**

`setState` 把「改数据」与「标脏」绑成一个原子操作，且**同步执行回调**（`final Object? result = fn() as dynamic;` 在断言之前），这样用户不会误以为回调是异步的。`didUpdateWidget` 与 `didChangeDependencies` 分开，是因为它们的触发源不同：前者是「父级传了新配置」，后者是「我依赖的祖先数据变了」——两者的正确响应往往不同（前者可能要 `setState` 重置派生状态，后者通常只需重读缓存）。

**常见误解**

- 「`didUpdateWidget` 里调 `setState` 是多余的」——不是多余而是**禁止的**：`update` 之后紧接着 `rebuild(force: true)`，`setState` 只会触发一次额外的脏标记（且在 build 锁内可能撞断言）。文档建议直接改字段。
- 「`initState` 只调一次，所以可以放心读 `widget`」——`widget` 会随 `update` 变，`initState` 里读到的只是首帧值。
- 「`dispose` 后 `mounted` 仍为 true 直到 GC」——`unmount` 里 `state._element = null`，`mounted` 立即为 false。

---

### 3.10 阶段十：从 build 到 layout —— `markNeedsLayout` 到底在哪触发

**做什么**

`RenderObjectElement.update` **自己不调 `markNeedsLayout`**，它只做三件事：`super.update`（换 `_widget`）、更新 `debugCreator`、`_performRebuild()`。`_performRebuild` 调 `(widget as RenderObjectWidget).updateRenderObject(this, renderObject)`，把「是否要重新布局」的决定权下放给**每个 RenderObject 的 setter**：

```dart
set additionalConstraints(BoxConstraints value) {
  assert(value.debugAssertIsValid());
  if (_additionalConstraints == value) {
    return;            // ← 值没变，直接返回，不标脏
  }
  _additionalConstraints = value;
  markNeedsLayout();   // ← 只有真变了才标
}
```

所以条件链条是：`canUpdate` 成立 → `updateRenderObject` 被调用 → setter 内 `if (newValue != oldValue)` → `markNeedsLayout()`。`markNeedsLayout` 自身还有一层短路：`if (_needsLayout) return;`，然后若自身是 relayout boundary 就进 `_nodesNeedingLayout` 并 `requestVisualUpdate()`，否则 `markParentNeedsLayout()` 逐级上抛。

另一条与 build 无关的布局触发路径是**子节点挂载/摘除**：`RenderObject.adoptChild` 与 `dropChild` 无条件 `markNeedsLayout()`（因为子列表变了必然影响布局）。

**关键锚点**

- [`RenderObjectElement.update @ packages/flutter/lib/src/widgets/framework.dart:6854`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6854)
- [`RenderObjectElement._performRebuild @ packages/flutter/lib/src/widgets/framework.dart:6880`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6880)
- [`updateRenderObject(this, renderObject) @ packages/flutter/lib/src/widgets/framework.dart:6885`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6885)
- [`RenderObjectWidget.updateRenderObject @ packages/flutter/lib/src/widgets/framework.dart:1948`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1948)
- [`SizedBox.updateRenderObject @ packages/flutter/lib/src/widgets/basic.dart:2827`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L2827)
- [`RenderConstrainedBox.additionalConstraints @ packages/flutter/lib/src/rendering/proxy_box.dart:240`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L240)
- [`RenderConstrainedBox.additionalConstraints → markNeedsLayout @ packages/flutter/lib/src/rendering/proxy_box.dart:246`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L246)
- [`RenderObject.markNeedsLayout @ packages/flutter/lib/src/rendering/object.dart:2663`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2663)
- [`RenderObject.markParentNeedsLayout @ packages/flutter/lib/src/rendering/object.dart:2694`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2694)
- [`RenderObject.adoptChild → markNeedsLayout @ packages/flutter/lib/src/rendering/object.dart:2163`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2163)
- [`RenderObject.dropChild → markNeedsLayout @ packages/flutter/lib/src/rendering/object.dart:2192`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2192)
- [`PipelineOwner._nodesNeedingLayout @ packages/flutter/lib/src/rendering/object.dart:1105`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1105)
- [`PipelineOwner.flushLayout @ packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139)

**为什么这么设计**

把「变更检测」放在 setter 而不是框架层，是因为只有具体 RenderObject 知道哪个字段影响布局、哪个只影响绘制（例如 `RenderDecoratedBox.decoration` 的 setter 调的是 `markNeedsPaint()`，完全不碰布局）。框架层若统一 `markNeedsLayout`，每次父级 rebuild 都会让整棵子树重新布局——这正是 `const` 优化要避免的。

**常见误解**

- 「父 rebuild 就一定触发子 layout」——不一定。若 `updateRenderObject` 写入的值与旧值相等（`==` 比较通过），setter 直接 return，布局树完全不动。
- 「`markNeedsLayout` 会递归标记所有祖先」——不会，它走到最近的 relayout boundary 就停（`_isRelayoutBoundary`）。
- 「`build` 与 `layout` 在同一个 flush 阶段」——不是。`buildScope` 与 `flushLayout` 是 `drawFrame` 里两个先后独立的步骤。

---

### 3.11 阶段十一：反模式与对应断言

**做什么 / 关键锚点**

| 反模式 | 后果 | 断言位置 |
| --- | --- | --- |
| 在 `build` 里对**自己或祖先** `setState` | `setState() or markNeedsBuild() called during build.` | [`called during build @ packages/flutter/lib/src/widgets/framework.dart:5389`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5389) |
| 在 `build` 里对**后代** `setState` | 允许（父先于子构建，后代这一帧必被访问） | 逃逸分支 [`_debugIsDescendantOf @ packages/flutter/lib/src/widgets/framework.dart:5385`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5385) |
| 在 layout/paint 回调（如 `LayoutBuilder` 之外）里 `setState` | `Build scheduled during frame.` | [`Build scheduled during frame @ packages/flutter/lib/src/widgets/binding.dart:1482`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1482) |
| 在 `lockState` 作用域内 `setState`（如 `dispose` 中） | `...called when widget tree was locked.` | [`widget tree was locked @ packages/flutter/lib/src/widgets/framework.dart:5411`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5411) |
| `dispose` 之后 `setState` | `setState() called after dispose(): ...` | [`setState() called after dispose @ packages/flutter/lib/src/widgets/framework.dart:1168`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1168) |
| 跨 async gap 使用 `BuildContext` | 轻则读到已 deactivate 的 element，重则抛错 | [`_debugCheckStateIsActiveForAncestorLookup @ packages/flutter/lib/src/widgets/framework.dart:5085`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5085)（祖先查找）、[`called after dispose @ packages/flutter/lib/src/widgets/framework.dart:6117`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6117)（依赖查找 after dispose） |
| 正确写法：gap 后先判 `mounted` | 避免上述全部 | [`mounted @ packages/flutter/lib/src/widgets/framework.dart:2348`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2348)；[`mounted @ packages/flutter/lib/src/widgets/framework.dart:975`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L975) |
| `GlobalKey` 在同一子列表重复 | 直接抛错 | [`GlobalKey was used multiple times @ packages/flutter/lib/src/widgets/framework.dart:4543`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4543) |

**为什么这么设计**

`markNeedsBuild` 里的逃逸分支（`_debugIsDescendantOf(owner!._debugCurrentBuildTarget!)`）不是宽容，而是**精确**：只有当调用者是被构建节点的后代时，才能保证「本帧的构建循环一定还会走到它」。对祖先或兄弟调用则无法保证，会让本次构建结果自相矛盾，所以必须抛错。

**常见误解**

- 「`build` 里 `setState` 一律报错」——对后代不报错，但仍是不良实践（一帧内多做一次无用构建）。
- 「`mounted` 检查是可选的美化」——是必须的；`BuildContext.mounted` 的文档整段就叫 `flutter.widgets.BuildContext.asynchronous_gap`（[`framework.dart:2308`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2308)）。
- 「`context.mounted` 与 `State.mounted` 等价」——语义等价但取用路径不同：前者是 `Element.mounted`（`_widget != null`），后者是 `State._element != null`。

### 3.12 三个必答问题的集中回答

**Q1：一次 `setState` 到界面变化，最少经过几个阶段？哪一步是 O(dirty) 而不是 O(tree)？**

最少 6 个阶段，前 3 个在「事件回调/微任务」里，后 3 个在「下一帧」里：

1. **标脏**（同步，`setState` 内）：`markNeedsBuild` 只写一个 bool 并 `scheduleBuildFor`。
2. **入列**（同步）：`_scheduleBuildFor` 里 `List.add`，若 `_inDirtyList` 已 true 则连 add 都跳过。
3. **排帧**（同步）：首次入列时 `onBuildScheduled` → `ensureVisualUpdate` → `scheduleFrame`。
4. **build**（帧内，O(dirty)）：`buildScope` → `_flushDirtyElements` 只遍历 `_dirtyElements`。
5. **layout/paint**（帧内，O(dirty render objects)）：`flushLayout` 只遍历 `_nodesNeedingLayout`，`flushPaint` 只遍历 `_nodesNeedingPaint`。
6. **composite**（帧内，一次）：`RenderView.compositeFrame` → `SceneBuilder.build` → `FlutterView.render`。

**第 4 步是唯一「按脏元素数量计费」的构建步骤**，代码依据是 `buildScope` 开头的 `if (callback == null && buildScope._dirtyElements.isEmpty) return;`（[`framework.dart:3093`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3093)）与 `_flushDirtyElements` 的 `for` 循环只跑 `_dirtyElements.length` 次（[`framework.dart:2833`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2833)）。树的总节点数不出现在这条路径的任何循环条件里。第 5 步同理，但计费单位是脏 RenderObject。

**Q2：`Element` 复用靠什么匹配？key 相同但类型不同会怎样？**

靠 `Widget.canUpdate(oldWidget, newWidget)`：`runtimeType` 与 `key` **同时**相等才复用（[`framework.dart:384`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L384)）。`runtimeType` 先决——`&&` 左侧不成立时右侧根本不求值。

**key 相同但 `runtimeType` 不同 → 不复用**：`canUpdate` 返回 false → `updateChild` 走 `deactivateChild(child)` + `inflateWidget(newWidget, newSlot)`（[`framework.dart:4083`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4083)）→ 旧 Element 进 `_InactiveElements`，本帧末 `unmount` 时 `State.dispose()` 被调用。**`GlobalKey` 也救不了这种情况**：`_retakeInactiveElement` 第一步就是 `if (!Widget.canUpdate(element.widget, newWidget)) return null;`（[`framework.dart:4527`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4527)），type 不符直接放弃迁移、返回 null，调用方退回 `createElement()`。

反过来，**key 不同但 `runtimeType` 相同 → 同样不复用**：`Key` 的 `==` 参与比较，不同 key 即 false。这就是「列表项加 key 后重排能保住 `State`、不加 key 时 `State` 跟着位置走」的机制来源。

**Q3：`InheritedWidget` 的依赖怎么被记录？为什么不需要显式订阅？**

双向记录，且记录动作是**查找的副作用**：

- 依赖者侧：`Element._dependencies`（`Set<InheritedElement>`），由 `dependOnInheritedElement` 里 `(_dependencies ??= HashSet<InheritedElement>()).add(ancestor)` 写入（[`framework.dart:5109`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5109)）。
- 被依赖者侧：`InheritedElement._dependents`（`Map<Element, Object?>`），由同一个调用链里的 `ancestor.updateDependencies(this, aspect)` → `setDependencies(dependent, null)` 写入（[`framework.dart:6399`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6399)、`6372`）。
- 查找本身是 O(1)：`Element._inheritedElements` 是一个随树向下继承的 `PersistentHashMap<Type, InheritedElement>`（[`framework.dart:5077`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5077)），`dependOnInheritedWidgetOfExactType` 只做一次 `?[T]`（[`framework.dart:5116`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5116)），不向上遍历。

不需要显式订阅，是因为**「读到即依赖」把订阅动作绑定到了唯一正确的时机**：`build`（或 `didChangeDependencies`）里读了什么，就说明这一帧的计算依赖什么。若要求手写 `subscribe`/`unsubscribe`，就必须在条件分支、提前 return、异常路径、`build` 重入这四种情况下都保证配对，而这在工程上不可靠。代价是「只读一次的祖先也会被永久记为依赖」，框架接受这个代价，因为重建一个 Element 的成本远低于漏更新导致的错误 UI。

传播时也不是「通知整棵子树」：`InheritedElement.updated` 先用 `updateShouldNotify(oldWidget)` 做闸门（[`framework.dart:6444`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6444)），通过后 `notifyClients` **只遍历 `_dependents.keys`**（[`framework.dart:6462`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6462)），逐个 `notifyDependent` → `dependent.didChangeDependencies()` → `markNeedsBuild()`（[`framework.dart:6420`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6420)、`5225`）。

---

## 4. 锚点表

> 全部行号为本树 `grep -n` 实测（HEAD `b83ab5fcd42`）；符号均出现在该行或相邻行。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `void runApp` | [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946) | 全流程入口：ensureInitialized + wrapWithDefaultView + _runWidget |
| 2 | `_runWidget` | [`packages/flutter/lib/src/widgets/binding.dart:2011`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2011) | scheduleAttachRootWidget + scheduleWarmUpFrame |
| 3 | `WidgetsBinding.scheduleAttachRootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:1703`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1703) | Timer.run 延迟挂根 |
| 4 | `WidgetsBinding.attachRootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718) | 包成 RootWidget 后交给 attachToBuildOwner |
| 5 | `WidgetsBinding.attachToBuildOwner` | [`packages/flutter/lib/src/widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731) | 首次挂载时 ensureVisualUpdate |
| 6 | `RootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:2046`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2046) | Element 树根 widget |
| 7 | `RootWidget.attach` | [`packages/flutter/lib/src/widgets/binding.dart:2068`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2068) | element==null 走 createElement+assignOwner+buildScope+mount |
| 8 | `RootElement` | [`packages/flutter/lib/src/widgets/binding.dart:2099`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2099) | Element 树根节点，无 build 阶段 |
| 9 | `RootElement._rebuild` | [`packages/flutter/lib/src/widgets/binding.dart:2152`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2152) | 直接 updateChild(null-slot) 挂用户 widget |
| 10 | `WidgetsFlutterBinding` | [`packages/flutter/lib/src/widgets/binding.dart:2191`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2191) | 框架 binding，持有 BuildOwner |
| 11 | `BuildOwner` | [`packages/flutter/lib/src/widgets/framework.dart:2944`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2944) | 构造函数，接收 onBuildScheduled |
| 12 | `BuildOwner.onBuildScheduled` | [`packages/flutter/lib/src/widgets/framework.dart:2949`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2949) | 脏列表首次变化时排帧的回调 |
| 13 | `WidgetsBinding._handleBuildScheduled` | [`packages/flutter/lib/src/widgets/binding.dart:1476`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1476) | 排帧 + 帧内再排帧的断言 |
| 14 | `WidgetsBinding.drawFrame` | [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582) | build 阶段入口（H-WIDGET-TO-RENDER 的 to） |
| 15 | `WidgetsBinding.drawFrame → buildScope` | [`packages/flutter/lib/src/widgets/binding.dart:1617`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1617) | 帧内先 build |
| 16 | `WidgetsBinding.drawFrame → finalizeTree` | [`packages/flutter/lib/src/widgets/binding.dart:1624`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1624) | 帧内最后卸载未复用的 inactive |
| 17 | `Widget` | [`packages/flutter/lib/src/widgets/framework.dart:314`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L314) | @immutable 配置基类 |
| 18 | `Widget.key` | [`packages/flutter/lib/src/widgets/framework.dart:340`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L340) | 复用匹配的唯一可变语义 |
| 19 | `Widget.createElement` | [`packages/flutter/lib/src/widgets/framework.dart:351`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L351) | 配置 → 节点的工厂 |
| 20 | `Widget.operator` | [`packages/flutter/lib/src/widgets/framework.dart:368`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L368) | @nonVirtual 引用相等，拒绝值比较 |
| 21 | `Widget.canUpdate` | [`packages/flutter/lib/src/widgets/framework.dart:384`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L384) | runtimeType && key 的双条件 |
| 22 | `State` | [`packages/flutter/lib/src/widgets/framework.dart:918`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L918) | 与 StatefulElement 一一对应 |
| 23 | `State.mounted` | [`packages/flutter/lib/src/widgets/framework.dart:975`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L975) | _element != null |
| 24 | `State.didUpdateWidget` | [`packages/flutter/lib/src/widgets/framework.dart:1040`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1040) | 仅 canUpdate 通过时被调用 |
| 25 | `State.setState` | [`packages/flutter/lib/src/widgets/framework.dart:1164`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1164) | 同步执行回调 + 标脏 |
| 26 | `setState() called after dispose()` | [`setState() called after dispose @ packages/flutter/lib/src/widgets/framework.dart:1168`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1168) | dispose 后调用的报错文案 |
| 27 | `setState() callback argument returned a Future` | [`packages/flutter/lib/src/widgets/framework.dart:1209`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1209) | 回调不得返回 Future |
| 28 | `State.setState → markNeedsBuild` | [`packages/flutter/lib/src/widgets/framework.dart:1225`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1225) | 标脏的实际调用点 |
| 29 | `InheritedWidget` | [`packages/flutter/lib/src/widgets/framework.dart:1877`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1877) | ProxyWidget 子类，依赖传播的载体 |
| 30 | `InheritedWidget.updateShouldNotify` | [`packages/flutter/lib/src/widgets/framework.dart:1898`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1898) | 决定是否通知依赖者的唯一开关 |
| 31 | `RenderObjectWidget` | [`packages/flutter/lib/src/widgets/framework.dart:1915`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1915) | 唯一能创建 RenderObject 的 widget 族 |
| 32 | `RenderObjectWidget.createRenderObject` | [`packages/flutter/lib/src/widgets/framework.dart:1936`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1936) | 仅在 mount 调用一次 |
| 33 | `RenderObjectWidget.updateRenderObject` | [`packages/flutter/lib/src/widgets/framework.dart:1948`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1948) | 每次 update 调用，默认空实现 |
| 34 | `_ElementLifecycle` | [`packages/flutter/lib/src/widgets/framework.dart:2080`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2080) | initial/active/inactive/defunct 四态 |
| 35 | `_InactiveElements` | [`packages/flutter/lib/src/widgets/framework.dart:2123`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2123) | 一帧保留期的容器 |
| 36 | `_InactiveElements._unmountAll` | [`packages/flutter/lib/src/widgets/framework.dart:2145`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2145) | 排序后 reversed，子先父后 dispose |
| 37 | `BuildContext` | [`packages/flutter/lib/src/widgets/framework.dart:2330`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2330) | 即 Element 的收窄接口 |
| 38 | `BuildContext.mounted` | [`packages/flutter/lib/src/widgets/framework.dart:2348`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2348) | 跨 async gap 的安全检查点 |
| 39 | `BuildScope` | [`packages/flutter/lib/src/widgets/framework.dart:2719`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2719) | 独立脏列表作用域（LayoutBuilder 用） |
| 40 | `BuildScope._dirtyElements` | [`packages/flutter/lib/src/widgets/framework.dart:2746`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2746) | 唯一的待构建列表 |
| 41 | `BuildScope._scheduleBuildFor` | [`packages/flutter/lib/src/widgets/framework.dart:2751`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2751) | _inDirtyList 去重 + 首帧排帧 |
| 42 | `BuildScope._flushDirtyElements` | [`packages/flutter/lib/src/widgets/framework.dart:2833`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2833) | 排序 + 逐个 _tryRebuild + 清账 |
| 43 | `BuildScope._dirtyElementIndexAfter` | [`packages/flutter/lib/src/widgets/framework.dart:2884`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2884) | 构建中 resort 与索引左移修正 |
| 44 | `BuildOwner.scheduleBuildFor` | [`packages/flutter/lib/src/widgets/framework.dart:2971`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2971) | 公共入口 + 「必须已 dirty」断言 |
| 45 | `scheduleBuildFor() called for a widget that is not marked as dirty` | [`packages/flutter/lib/src/widgets/framework.dart:2983`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2983) | 框架内部一致性检查 |
| 46 | `BuildOwner.lockState` | [`packages/flutter/lib/src/widgets/framework.dart:3048`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3048) | 禁止 setState 的作用域 |
| 47 | `BuildOwner.buildScope` | [`packages/flutter/lib/src/widgets/framework.dart:3091`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3091) | 空脏列表直接 return（O(1) 快路径） |
| 48 | `_dirtyElements.isEmpty` | [`packages/flutter/lib/src/widgets/framework.dart:3093`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3093) | _dirtyElements.isEmpty 即返回 |
| 49 | `BuildOwner._globalKeyRegistry` | [`packages/flutter/lib/src/widgets/framework.dart:3183`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3183) | GlobalKey 全树注册表 |
| 50 | `BuildOwner._registerGlobalKey` | [`packages/flutter/lib/src/widgets/framework.dart:3212`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3212) | mount 时注册 |
| 51 | `BuildOwner._unregisterGlobalKey` | [`packages/flutter/lib/src/widgets/framework.dart:3224`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3224) | unmount 时注销 |
| 52 | `BuildOwner.finalizeTree` | [`packages/flutter/lib/src/widgets/framework.dart:3374`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3374) | 帧末卸载 + 重复 GlobalKey 校验 |
| 53 | `Element` | [`packages/flutter/lib/src/widgets/framework.dart:3592`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3592) | 真正的树节点；文档给出完整生命周期 |
| 54 | `Element._sort` | [`packages/flutter/lib/src/widgets/framework.dart:3651`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3651) | 按 depth 升序，同深度非脏优先 |
| 55 | `Element.widget` | [`packages/flutter/lib/src/widgets/framework.dart:3688`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3688) | 当前配置，随 update 替换 |
| 56 | `Element.buildScope` | [`packages/flutter/lib/src/widgets/framework.dart:3755`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3755) | 默认继承父的 scope |
| 57 | `Element.renderObject` | [`packages/flutter/lib/src/widgets/framework.dart:3814`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3814) | 向下找到第一个 RenderObjectElement |
| 58 | `Element.updateChild` | [`packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017) | 复用算法核心，四分支 |
| 59 | `hasSameSuperclass && child.widget == newWidget` | [`packages/flutter/lib/src/widgets/framework.dart:4049`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4049) | child.widget == newWidget 时不 update |
| 60 | `Widget.canUpdate(child.widget, newWidget)` | [`packages/flutter/lib/src/widgets/framework.dart:4057`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4057) | 命中则 child.update(newWidget) |
| 61 | `deactivateChild` | [`packages/flutter/lib/src/widgets/framework.dart:4083`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4083) | deactivateChild + inflateWidget |
| 62 | `Element.updateChildren` | [`packages/flutter/lib/src/widgets/framework.dart:4160`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4160) | 多子列表的首尾裁剪 + key 表 |
| 63 | `oldKeyedChildren` | [`packages/flutter/lib/src/widgets/framework.dart:4260`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4260) | 中段旧子按 key 建表 |
| 64 | `oldChild = null` | [`packages/flutter/lib/src/widgets/framework.dart:4283`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4283) | 类型不符时假装未命中 |
| 65 | `Element.mount` | [`packages/flutter/lib/src/widgets/framework.dart:4363`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4363) | 写定 parent/slot/owner/depth |
| 66 | `mount 里写 depth` | [`packages/flutter/lib/src/widgets/framework.dart:4380`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4380) | 1 + parent.depth |
| 67 | `mount 里继承 buildScope` | [`packages/flutter/lib/src/widgets/framework.dart:4386`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4386) | _parentBuildScope = parent.buildScope |
| 68 | `mount 里注册 GlobalKey` | [`packages/flutter/lib/src/widgets/framework.dart:4391`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4391) | 注册表的数据来源 |
| 69 | `Element.update` | [`packages/flutter/lib/src/widgets/framework.dart:4410`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4410) | 仅替换 _widget，断言 canUpdate |
| 70 | `Element._updateDepth` | [`packages/flutter/lib/src/widgets/framework.dart:4462`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4462) | 迁移后递归修正深度 |
| 71 | `Element._updateBuildScopeRecursively` | [`packages/flutter/lib/src/widgets/framework.dart:4472`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4472) | 迁移后重挂脏列表 |
| 72 | `Element._retakeInactiveElement` | [`packages/flutter/lib/src/widgets/framework.dart:4516`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4516) | GlobalKey 迁移的取回逻辑 |
| 73 | `Widget.canUpdate(element.widget, newWidget)` | [`packages/flutter/lib/src/widgets/framework.dart:4527`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4527) | 类型不符则放弃迁移 |
| 74 | `A GlobalKey was used multiple times` | [`GlobalKey was used multiple times @ packages/flutter/lib/src/widgets/framework.dart:4543`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4543) | 同子列表内重复即抛 |
| 75 | `Element.inflateWidget` | [`packages/flutter/lib/src/widgets/framework.dart:4591`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4591) | createElement + mount，或迁移后 activate |
| 76 | `inactiveChild` | [`packages/flutter/lib/src/widgets/framework.dart:4606`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4606) | key is GlobalKey 时先试 _retake |
| 77 | `_activateWithParent` | [`packages/flutter/lib/src/widgets/framework.dart:4617`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4617) | _activateWithParent + updateChild |
| 78 | `Element.deactivateChild` | [`packages/flutter/lib/src/widgets/framework.dart:4667`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4667) | 摘链 + detachRenderObject + 进 inactive 池 |
| 79 | `Element._activateWithParent` | [`packages/flutter/lib/src/widgets/framework.dart:4752`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4752) | 换父后的深度/scope/渲染树三重重挂 |
| 80 | `Element.activate` | [`packages/flutter/lib/src/widgets/framework.dart:4789`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4789) | 清依赖、重挂、必要时补 didChangeDependencies |
| 81 | `Element.deactivate` | [`packages/flutter/lib/src/widgets/framework.dart:4832`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4832) | active → inactive |
| 82 | `Element._ensureDeactivated` | [`packages/flutter/lib/src/widgets/framework.dart:4843`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4843) | 逐条 removeDependent + 置空继承表 |
| 83 | `removeDependent` | [`packages/flutter/lib/src/widgets/framework.dart:4846`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4846) | dependency.removeDependent(this) |
| 84 | `Element.unmount` | [`packages/flutter/lib/src/widgets/framework.dart:4886`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4886) | 注销 key、置空 widget/dependencies |
| 85 | `Element._inheritedElements` | [`packages/flutter/lib/src/widgets/framework.dart:5077`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5077) | 类型 → InheritedElement 的持久化表 |
| 86 | `Element._dependencies` | [`packages/flutter/lib/src/widgets/framework.dart:5078`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5078) | 依赖者侧的祖先集合 |
| 87 | `Element._debugCheckStateIsActiveForAncestorLookup` | [`packages/flutter/lib/src/widgets/framework.dart:5081`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5081) | 祖先查找前的活性断言 |
| 88 | `deactivated widget's ancestor is unsafe` | [`packages/flutter/lib/src/widgets/framework.dart:5085`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5085) | 「Looking up a deactivated widget's ancestor is unsafe.」 |
| 89 | `Element.dependOnInheritedElement` | [`packages/flutter/lib/src/widgets/framework.dart:5109`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5109) | 双向记录依赖的唯一写入口 |
| 90 | `Element.dependOnInheritedWidgetOfExactType` | [`packages/flutter/lib/src/widgets/framework.dart:5116`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5116) | O(1) 查表，未命中置 hadUnsatisfied |
| 91 | `Element._updateInheritance` | [`packages/flutter/lib/src/widgets/framework.dart:5151`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5151) | 默认共享父表（零拷贝） |
| 92 | `Element.didChangeDependencies` | [`packages/flutter/lib/src/widgets/framework.dart:5225`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5225) | 默认实现即 markNeedsBuild |
| 93 | `Element.dirty` | [`packages/flutter/lib/src/widgets/framework.dart:5357`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5357) | 脏标志读取 |
| 94 | `Element._dirty` | [`packages/flutter/lib/src/widgets/framework.dart:5358`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5358) | 初值 true（新建即脏） |
| 95 | `Element.markNeedsBuild` | [`packages/flutter/lib/src/widgets/framework.dart:5374`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5374) | 生命周期守卫 + 构建期断言 |
| 96 | `_debugIsDescendantOf` | [`packages/flutter/lib/src/widgets/framework.dart:5385`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5385) | 被构建节点的后代允许标脏 |
| 97 | `setState() or markNeedsBuild() called during build` | [`called during build @ packages/flutter/lib/src/widgets/framework.dart:5389`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5389) | 「called during build.」 |
| 98 | `called when widget tree was locked` | [`widget tree was locked @ packages/flutter/lib/src/widgets/framework.dart:5411`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5411) | 「when widget tree was locked.」 |
| 99 | `Element.rebuild` | [`packages/flutter/lib/src/widgets/framework.dart:5538`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5538) | 非 active 或非脏直接 return |
| 100 | `Element.performRebuild` | [`packages/flutter/lib/src/widgets/framework.dart:5583`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5583) | 基类只清 dirty 标志 |
| 101 | `ComponentElement` | [`packages/flutter/lib/src/widgets/framework.dart:5810`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5810) | 组合型 Element |
| 102 | `ComponentElement._firstBuild` | [`packages/flutter/lib/src/widgets/framework.dart:5832`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5832) | 首次构建即 rebuild() |
| 103 | `ComponentElement.performRebuild` | [`packages/flutter/lib/src/widgets/framework.dart:5845`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5845) | build() → updateChild，异常转 ErrorWidget |
| 104 | `markNeedsBuild` | [`packages/flutter/lib/src/widgets/framework.dart:5872`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5872) | build 内的 markNeedsBuild 被忽略 |
| 105 | `updateChild` | [`packages/flutter/lib/src/widgets/framework.dart:5876`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5876) | 新 widget 落到子树 |
| 106 | `StatelessElement` | [`packages/flutter/lib/src/widgets/framework.dart:5919`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5919) | 无状态组合 |
| 107 | `StatelessElement.update` | [`packages/flutter/lib/src/widgets/framework.dart:5927`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5927) | 换 widget 后 rebuild(force: true) |
| 108 | `StatefulElement` | [`packages/flutter/lib/src/widgets/framework.dart:5935`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5935) | 构造时 createState 并绑定 _element |
| 109 | `StatefulElement._firstBuild` | [`packages/flutter/lib/src/widgets/framework.dart:5983`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5983) | initState → didChangeDependencies → rebuild |
| 110 | `StatefulElement.performRebuild` | [`packages/flutter/lib/src/widgets/framework.dart:6012`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6012) | 延迟投递 didChangeDependencies |
| 111 | `StatefulElement.update` | [`packages/flutter/lib/src/widgets/framework.dart:6021`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6021) | 换 state._widget 并触发 didUpdateWidget |
| 112 | `StatefulElement.update → didUpdateWidget` | [`packages/flutter/lib/src/widgets/framework.dart:6026`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6026) | didUpdateWidget 的唯一调用点 |
| 113 | `StatefulElement.activate` | [`packages/flutter/lib/src/widgets/framework.dart:6046`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6046) | 复用前先 markNeedsBuild |
| 114 | `StatefulElement.unmount` | [`packages/flutter/lib/src/widgets/framework.dart:6063`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6063) | dispose 之前先 super.unmount |
| 114a | `state.dispose()` | [`packages/flutter/lib/src/widgets/framework.dart:6065`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6065) | dispose 的唯一调用点 |
| 115 | `state._element = null` | [`packages/flutter/lib/src/widgets/framework.dart:6085`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6085) | state._element = null |
| 116 | `initState() completed` | [`packages/flutter/lib/src/widgets/framework.dart:6098`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6098) | created 状态禁止依赖查找 |
| 117 | `was called after dispose()` | [`called after dispose @ packages/flutter/lib/src/widgets/framework.dart:6117`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6117) | defunct 状态禁止依赖查找 |
| 118 | `StatefulElement.didChangeDependencies` | [`packages/flutter/lib/src/widgets/framework.dart:6159`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6159) | 置 _didChangeDependencies 标志 |
| 119 | `ProxyElement` | [`packages/flutter/lib/src/widgets/framework.dart:6177`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6177) | 单子透传 + notifyClients 时机 |
| 120 | `ProxyElement.update` | [`packages/flutter/lib/src/widgets/framework.dart:6185`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6185) | updated() 后无条件 rebuild |
| 121 | `ProxyElement.updated` | [`packages/flutter/lib/src/widgets/framework.dart:6200`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6200) | 默认转 notifyClients |
| 122 | `InheritedElement` | [`packages/flutter/lib/src/widgets/framework.dart:6294`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6294) | 依赖表持有者 |
| 123 | `InheritedElement._dependents` | [`packages/flutter/lib/src/widgets/framework.dart:6298`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6298) | Element → aspect 的映射 |
| 124 | `InheritedElement._updateInheritance` | [`packages/flutter/lib/src/widgets/framework.dart:6301`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6301) | 父表 put(runtimeType, this) |
| 125 | `InheritedElement.updateDependencies` | [`packages/flutter/lib/src/widgets/framework.dart:6399`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6399) | 默认存 null（无条件依赖） |
| 126 | `InheritedElement.notifyDependent` | [`packages/flutter/lib/src/widgets/framework.dart:6420`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6420) | 默认 didChangeDependencies |
| 127 | `InheritedElement.removeDependent` | [`packages/flutter/lib/src/widgets/framework.dart:6433`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6433) | deactivate 时解绑 |
| 128 | `InheritedElement.updated` | [`packages/flutter/lib/src/widgets/framework.dart:6444`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6444) | updateShouldNotify 为闸门 |
| 129 | `InheritedElement.notifyClients` | [`packages/flutter/lib/src/widgets/framework.dart:6462`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6462) | 只遍历 _dependents |
| 130 | `RenderObjectElement` | [`packages/flutter/lib/src/widgets/framework.dart:6659`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6659) | 唯一持有 RenderObject 的 Element |
| 131 | `RenderObjectElement.mount` | [`packages/flutter/lib/src/widgets/framework.dart:6832`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6832) | createRenderObject + attachRenderObject |
| 132 | `mount 里 createRenderObject` | [`packages/flutter/lib/src/widgets/framework.dart:6838`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6838) | RenderObject 的唯一创建点 |
| 133 | `RenderObjectElement.update` | [`packages/flutter/lib/src/widgets/framework.dart:6854`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6854) | 不直接标 layout，交 setter 决定 |
| 134 | `RenderObjectElement._performRebuild` | [`packages/flutter/lib/src/widgets/framework.dart:6880`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6880) | 调 updateRenderObject |
| 135 | `updateRenderObject(this, renderObject)` | [`packages/flutter/lib/src/widgets/framework.dart:6885`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6885) | 布局脏标记的分派点 |
| 136 | `RenderObjectElement.unmount` | [`packages/flutter/lib/src/widgets/framework.dart:6906`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6906) | didUnmountRenderObject + dispose |
| 137 | `RenderObjectElement.attachRenderObject` | [`packages/flutter/lib/src/widgets/framework.dart:6964`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L6964) | 找祖先并 insertRenderObjectChild |
| 138 | `RootElementMixin.assignOwner` | [`packages/flutter/lib/src/widgets/framework.dart:7087`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7087) | 根节点自建 BuildScope |
| 139 | `MultiChildRenderObjectElement` | [`packages/flutter/lib/src/widgets/framework.dart:7210`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7210) | updateChildren + slot 语义 |
| 140 | `MultiChildRenderObjectElement.update` | [`packages/flutter/lib/src/widgets/framework.dart:7338`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7338) | 调 updateChildren 后同步渲染树 |
| 141 | `RenderTreeRootElement.attachRenderObject` | [`packages/flutter/lib/src/widgets/framework.dart:7365`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L7365) | 根不挂到祖先，交给 PipelineOwner |
| 142 | `Key` | [`packages/flutter/lib/src/foundation/key.dart:40`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L40) | 标记接口 |
| 143 | `LocalKey` | [`packages/flutter/lib/src/foundation/key.dart:62`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L62) | 同级唯一 |
| 144 | `UniqueKey` | [`packages/flutter/lib/src/foundation/key.dart:72`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L72) | 每次构造必不等，强制重建 |
| 145 | `ValueKey` | [`packages/flutter/lib/src/foundation/key.dart:137`](../../../flutter/packages/flutter/lib/src/foundation/key.dart#L137) | 按值比较，列表项最常用 |
| 146 | `GlobalKey` | [`packages/flutter/lib/src/widgets/framework.dart:160`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L160) | 全树唯一，可迁移 |
| 147 | `GlobalKey._currentElement` | [`packages/flutter/lib/src/widgets/framework.dart:174`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L174) | 从注册表反查 |
| 148 | `SizedBox.updateRenderObject` | [`packages/flutter/lib/src/widgets/basic.dart:2827`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L2827) | 只赋值，脏标记在 setter |
| 149 | `RenderConstrainedBox.additionalConstraints` | [`packages/flutter/lib/src/rendering/proxy_box.dart:240`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L240) | 变更检测示例 setter |
| 150 | `additionalConstraints → markNeedsLayout` | [`packages/flutter/lib/src/rendering/proxy_box.dart:246`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L246) | 值变才标脏 |
| 151 | `RenderObject.markNeedsLayout` | [`packages/flutter/lib/src/rendering/object.dart:2663`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2663) | 已脏短路 + relayout boundary 上抛 |
| 152 | `RenderObject.markParentNeedsLayout` | [`packages/flutter/lib/src/rendering/object.dart:2694`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2694) | 非 boundary 时交给父 |
| 153 | `RenderObject.adoptChild` | [`packages/flutter/lib/src/rendering/object.dart:2151`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2151) | 加子节点 |
| 154 | `adoptChild → markNeedsLayout` | [`packages/flutter/lib/src/rendering/object.dart:2163`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2163) | 无条件标布局脏 |
| 155 | `dropChild → markNeedsLayout` | [`packages/flutter/lib/src/rendering/object.dart:2192`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2192) | 摘子节点后同样标脏 |
| 156 | `PipelineOwner._nodesNeedingLayout` | [`packages/flutter/lib/src/rendering/object.dart:1105`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1105) | 布局脏列表 |
| 157 | `PipelineOwner.flushLayout` | [`packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139) | build 之后的第一阶段 |
| 158 | `PipelineOwner.flushPaint` | [`packages/flutter/lib/src/rendering/object.dart:1295`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1295) | build 之后的第三阶段 |
| 159 | `RenderObject.paint` | [`packages/flutter/lib/src/rendering/object.dart:3611`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3611) | 基类空实现，绘制契约起点 |
| 160 | `RendererBinding.drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) | layout→paint→composite 的调度者 |
| 161 | `RendererBinding.createSceneBuilder` | [`packages/flutter/lib/src/rendering/binding.dart:381`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L381) | 唯一的 SceneBuilder 工厂 |
| 162 | `RenderView` | [`packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134) | render tree 的根 |
| 163 | `RenderView.paint` | [`packages/flutter/lib/src/rendering/view.dart:323`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L323) | 直接 paintChild 到根 |
| 164 | `RenderView.compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) | 帧的最后一步 |
| 165 | `compositeFrame 里的 buildScene` | [`packages/flutter/lib/src/rendering/view.dart:361`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L361) | Layer 树 → Scene |
| 166 | `compositeFrame 里的 render` | [`packages/flutter/lib/src/rendering/view.dart:366`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L366) | Scene 交给 engine |
| 167 | `ContainerLayer.buildScene` | [`packages/flutter/lib/src/rendering/layer.dart:1117`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1117) | 递归填充 SceneBuilder |
| 168 | `_LayoutBuilderElement.buildScope` | [`packages/flutter/lib/src/widgets/layout_builder.dart:119`](../../../flutter/packages/flutter/lib/src/widgets/layout_builder.dart#L119) | 独立 BuildScope 的实例 |
| 169 | `_LayoutBuilderElement._buildScope` | [`packages/flutter/lib/src/widgets/layout_builder.dart:121`](../../../flutter/packages/flutter/lib/src/widgets/layout_builder.dart#L121) | BuildScope(scheduleRebuild: ...) |
| 170 | `InheritedModelElement` | [`packages/flutter/lib/src/widgets/inherited_model.dart:219`](../../../flutter/packages/flutter/lib/src/widgets/inherited_model.dart#L219) | aspect 级细粒度订阅 |
| 171 | `InheritedModelElement.updateDependencies` | [`packages/flutter/lib/src/widgets/inherited_model.dart:224`](../../../flutter/packages/flutter/lib/src/widgets/inherited_model.dart#L224) | 存 aspect 值 |

---

## 5. Dart ↔ C++ 边界 —— 本篇纯 Dart，最后一跳在哪

### 5.1 「框架层不直接碰 C++」的代码依据

三条实测证据：

1. **`framework.dart` 全文没有 `import 'dart:ui'`**。唯一出现 `dart:ui` 的地方是第 5 行的 `/// @docImport 'dart:ui';` 文档注释（`grep -c "dart:ui" framework.dart` = 1，且是注释）。也就是说 `Widget`/`Element`/`BuildOwner`/`InheritedElement`/`State` 这套机制**在类型层面完全不知道引擎存在**。
2. **`framework.dart` / `binding.dart` / `adapter.dart` / `rendering/object.dart` / `rendering/view.dart` / `rendering/layer.dart` 中 `dart:ffi` 与 `@Native` 的出现次数均为 0**。整个 `packages/flutter/lib/src/` 里用 `dart:ffi` 的只有 `_window_win32.dart`、`_window_linux.dart`、`_window_macos.dart` 三个窗口实验文件（由 `_window.dart` 条件导入），与 build/render 主链路无关。
3. **`binding.dart` 的 `dart:ui` 导入是收窄的**：只 `show AccessibilityFeatures, AppExitResponse, AppLifecycleState, FrameTiming, Locale, PlatformDispatcher, TimingsCallback, ViewFocusEvent`——全是平台事件与元数据，没有任何绘制原语。绘制原语只出现在 `rendering/` 层。

### 5.2 最后一跳的完整链条

```
[纯 Dart，不认识引擎]
  Element.build() → updateChild → RenderObjectElement.updateRenderObject
        ↓
[开始接触 dart:ui]
  rendering/view.dart:11  import 'dart:ui' as ui show FlutterView, Scene, SceneBuilder, SemanticsUpdate;
  RenderView.compositeFrame (view.dart:352)
      → RendererBinding.instance.createSceneBuilder()   (rendering/binding.dart:381 → ui.SceneBuilder())
      → layer!.buildScene(builder)                       (view.dart:361 → layer.dart:1117)
      → _view.render(scene, size: ...)                   (view.dart:366)
        ↓
[dart:ui 的 Dart 侧壳]
  FlutterView.render (engine/src/flutter/lib/ui/window.dart:379)
      → _render(viewId, scene as _NativeScene, w, h)     (window.dart:380-385)
        ↓
[dart:ui 的 @Native 声明 —— Dart 与 C++ 的唯一接缝]
  @Native<Void Function(Int64, Pointer<Void>, Double, Double)>(
    symbol: 'PlatformConfigurationNativeApi::Render')    (window.dart:388-391)
```

`Scene` 本身的产生也跨了一次边界：

| 步骤 | Dart 侧锚点 | C++ 侧锚点 |
| --- | --- | --- |
| 构造 builder | `SceneBuilder` @ [`engine/src/flutter/lib/ui/compositing.dart:259`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L259)；实现类 `_NativeSceneBuilder` @ [`engine/src/flutter/lib/ui/compositing.dart:593`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L593) | — |
| 构造进 native | `@Native SceneBuilder::Create` @ [`engine/src/flutter/lib/ui/compositing.dart:599`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L599) | `SceneBuilder::SceneBuilder`（`engine/src/flutter/lib/ui/compositing/scene_builder.cc`） |
| 提交 builder | `_NativeSceneBuilder.build` @ [`engine/src/flutter/lib/ui/compositing.dart:1073`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1073)；`@Native SceneBuilder::build` @ [`engine/src/flutter/lib/ui/compositing.dart:1079`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L1079) | `SceneBuilder::build` (c++) @ [`engine/src/flutter/lib/ui/compositing/scene_builder.cc:294`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.cc#L294)；声明 @ [`engine/src/flutter/lib/ui/compositing/scene_builder.h:125`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene_builder.h#L125) |
| 生成 Scene | 返回 `Scene`（[`compositing.dart:590`](../../../flutter/engine/src/flutter/lib/ui/compositing.dart#L590) 的抽象声明） | `Scene::create` @ [`engine/src/flutter/lib/ui/compositing/scene.cc:27`](../../../flutter/engine/src/flutter/lib/ui/compositing/scene.cc#L27) |

### 5.3 结论性表述（严格按代码能支撑的范围）

- 本篇讨论的**全部算法**（脏列表、深度排序、`canUpdate`、`updateChildren`、依赖传播、生命周期）**完全在 Dart 的 widgets 层**，不跨边界。
- 唯一的跨界点是「Layer 树 → `Scene`」与「`Scene` → `FlutterView.render`」，二者分别落在 `rendering/layer.dart` 与 `rendering/view.dart`，**不在** `widgets/`。这也解释了为什么 `widgets/framework.dart` 能对引擎一无所知。
- `Scene` 之后（`PlatformConfigurationNativeApi::Render` → `Rasterizer::Draw` → `SurfaceFrame::Submit`）属 FLOW-05/FLOW-06 的范围，本篇不复述；光栅化内部的 Skia/Impeller 细节在本树**不可验证**（`engine/src/flutter/skia` 仅有 `BUILD.gn` 与 `modules/`）。

---

## 6. 与其他流程的衔接

只使用冻结 anchor `H-WIDGET-TO-RENDER`（08 → 06）。

| anchor_id | peer | direction | from | to |
| --- | --- | --- | --- | --- |
| `H-WIDGET-TO-RENDER` | FLOW-06 | out | build 阶段产出 Element 树并同步 RenderObject 树；脏列表 flush 完之后由渲染管线接手 layout/paint/composite | [`void WidgetsBinding.drawFrame @ packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582) |

**行号确认**：`H-WIDGET-TO-RENDER` 的 `to` 实测为本树 [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)（`grep -n "void drawFrame()" binding.dart` → `1582`），**与冻结契约一致，无偏移**。

衔接点的语义说明（给 FLOW-06 的交接要点）：

1. `WidgetsBinding.drawFrame` 是 `WidgetsBinding` 对 `RendererBinding.drawFrame` 的覆写：先 `buildOwner!.buildScope(rootElement!)`（1582 行内，1617 行调用），再 `super.drawFrame()`（触发 `flushLayout`/`flushCompositingBits`/`flushPaint`/`compositeFrame`），最后 `buildOwner!.finalizeTree()`（1624 行）。
2. FLOW-06 从 [`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) 接手时，可以假定：**Element 树已全部 active 且 dirty 已清；RenderObject 树的 attach/detach 已完成**（由 `attachRenderObject`/`detachRenderObject` 在 build 阶段同步），但 `_nodesNeedingLayout` 可能非空。
3. `finalizeTree` 在 `super.drawFrame()` **之后**，这是刻意的：layout/paint 阶段仍可能需要访问即将被 unmount 的 element（例如动画最后一帧的 `RenderObject`）；只有等这一帧真正画完，才能安全 `dispose`。
4. 反向不成立：FLOW-06 不回调 `widgets/`。若 layout 期间需要重建（`LayoutBuilder`），它走的是自己的 `BuildScope`（[`layout_builder.dart:119`](../../../flutter/packages/flutter/lib/src/widgets/layout_builder.dart#L119)），而不是 `BuildOwner.buildScope`。

---

## 7. open_questions

1. **`_dirtyElements` 的 resort 设计**：`_dirtyElementIndexAfter`（[`framework.dart:2884`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L2884)）在构建过程中若检测到新脏元素会重排并把索引左移，注释解释了正确性，但没有说明为何不采用「按深度分桶 + 逐桶消费」的结构。分桶在理论上能把 resort 降为 O(1)，代价是桶内顺序不确定。未找到设计讨论。
2. **嵌套 `LayoutBuilder` 的重建顺序**：`_LayoutBuilderElement` 自建 `BuildScope`（[`layout_builder.dart:119-121`](../../../flutter/packages/flutter/lib/src/widgets/layout_builder.dart#L119-L121)），而 `Element.updateChild` 的文档明确说「ignores buildScope：父对跨 scope 的子调 updateChild 时子仍可能重建」。二者交互在多层嵌套下的实际顺序，代码未给出图示，也未在本次时间内核对 `packages/flutter/test/widgets/layout_builder_test.dart` 的全部用例。
3. **`_hadUnsatisfiedDependencies` 的语义边界**：`activate()` 用它决定是否补 `didChangeDependencies()`（[`framework.dart:4793`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4793)、`4805`）。当依赖查找曾经失败（祖先尚未出现）后又重新激活时，是否会重复投递或漏投递，缺少文档说明。
4. **release 下重复 `GlobalKey` 的行为**：`_debugElementsThatWillNeedToBeRebuiltDueToGlobalKeyShenanigans` 与 `_debugReserveGlobalKeyFor` 都是 debug-only；release 下重复 key 会导致什么（静默覆盖/其中一个永远不被 attach），本树无法通过阅读断言得出，也无运行环境验证。
5. **`runApp` 的 `Timer.run` 与 `scheduleWarmUpFrame` 时序**：`scheduleAttachRootWidget` 用 `Timer.run`，`_runWidget` 紧接着 `scheduleWarmUpFrame`。若 warm-up 帧先于 attach 执行会怎样？代码看起来依赖 `Timer.run` 在微任务后、帧回调前执行，但这一顺序由 `dart:async` 事件循环保证，未在框架内加断言。
6. **`Widget` 的 `@pragma('track-creation-locations')`**：[`framework.dart:313`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L313) 上的这个 pragma 会影响 `Widget` 的创建位置追踪（用于 devtools/inspector）。它是否改变 `Widget` 的内存布局或 `const` 折叠行为，未在本树找到说明。
7. **`Element._debugConcreteSubtype` 与 `Widget._debugConcreteSubtype` 的编码必须同步**：两处注释互相引用（[`framework.dart:392`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L392) 附近与 `Element._debugConcreteSubtype`），但只有注释约束、没有断言强制。若新增第三种组合型 Element，是否会静默错配，未验证。
