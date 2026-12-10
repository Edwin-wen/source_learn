---
doc_id: FLOW-07
title: 输入、手势与语义
owner: flow-input
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "输入入口链路：平台原始 MotionEvent/按键 → 引擎 PointerDataPacket → PlatformDispatcher.onPointerDataPacket → GestureBinding._handlePointerDataPacket → PointerEventConverter.expand → handlePointerEvent"
  - "命中测试：GestureBinding.hitTestInView → RendererBinding.hitTestInView → RenderView.hitTest → RenderBox.hitTest/hitTestSelf/hitTestChildren，以及 HitTestResult.path 的语义与变换栈"
  - "事件派发：dispatchEvent 沿 path 逐个 target.handleEvent，PointerRouter 的路由表，以及 GestureBinding.handleEvent 作为 path 末端的 close/sweep 触发点"
  - "手势竞技场：GestureArenaManager 的 add/close/sweep/hold/release、GestureArenaEntry.resolve、eagerWinner、_tryToResolveArena 与 sweep 的「第一个成员获胜」规则；GestureArenaTeam 的合并语义"
  - "具体识别器：TapGestureRecognizer/drag(monodrag)/ScaleGestureRecognizer/LongPressGestureRecognizer 的 accept/reject 时机，deadline 与 Timer 的作用，kTouchSlop/kPressTimeout 等常量"
  - "键鼠与焦点：HardwareKeyboard、KeyEventManager 的 keyData/rawKeyData 双通道、FocusManager.applyFocusChangesIfNeeded、FocusTraversalPolicy、ShortcutManager.handleKeypress"
  - "语义树生成：RenderObject.describeSemanticsConfiguration → assembleSemanticsNode → SemanticsNode → SemanticsOwner._dirtyNodes 增量集合 → sendSemanticsUpdate → SemanticsUpdateBuilder"
  - "语义树上报：PlatformDispatcher.updateSemantics → PlatformConfigurationNativeApi::UpdateSemantics → RuntimeController/Engine/Shell → PlatformViewAndroid → JNI 序列化缓冲 → FlutterJNI.updateSemantics → AccessibilityBridge.updateSemantics"
  - "无障碍桥接：Java 侧 SemanticsNode.updateWith 解码、createAccessibilityNodeInfo 生成 AccessibilityNodeInfo、performAction 反向回到 Dart 的 SemanticsOwner.performAction"
scope_out:
  - "渲染与合成（Layer/GPU）→ FLOW-06；帧调度与 vsync → FLOW-05"
  - "平台通道的通用编解码内部（MethodChannel/StandardMessageCodec 的字节格式）→ FLOW-11 只保留边界；本篇只用到 SystemChannels.accessibility 这条通道的名字与用途"
  - "Web 后端的指针与语义实现（web_ui 有自己的 pointer_binding 与语义层）→ FLOW-10"
  - "具体 Material/Cupertino 组件的手势装配策略（InkWell 的水波纹、Scrollable 的 drag 装配细节），本篇只讲到 recognizer 层"
  - "文本输入法（TextInput / IME 的 TextEditingValue 同步）只在与语义 EditableText 节点相关处一笔带过，不展开"
  - "Android/iOS 无障碍服务的系统侧行为（TalkBack/VoiceOver 如何消费 AccessibilityNodeInfo/AXElement）不在本树内"
entry_anchor: "PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465"
exit_anchor:  "SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-FRAME-TO-INPUT"
    from: "帧的 persistentCallbacks 阶段结束后，绘制流水线把 flushSemantics 挂到同一帧末尾（RendererBinding.drawFrame 的最后一个动作），输入侧则在 vsync 之间的任意时刻从平台线程灌入事件队列"
    to:   "void GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392"
  - peer: FLOW-11
    direction: in
    anchor_id: "H-PLATFORM-TO-INPUT"
    from: "平台侧触摸不走平台通道，由 AndroidTouchProcessor 编码成 PointerDataPacket 后经 JNI → PlatformView::DispatchPointerDataPacket → Shell → Engine → RuntimeController（含 PointerDataPacketConverter）→ PlatformConfiguration::DispatchPointerDataPacket 送入 dart:ui"
    to:   "PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-INPUT-TO-PLATFORM"
    from: "SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105"
    to:   "PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982"
unverifiable:
  - "任何运行期行为：本树无 bin/cache、无引擎 out/，引擎不可编译，所有「指针事件实际几毫秒到达」「竞技场实际选了谁」「语义更新实际几帧一次」的结论都来自代码阅读而非运行观测"
  - "Android 真机上平台线程与 UI 线程是否真的合并：Settings.merged_platform_ui_thread 默认 kEnabled，android_shell_holder 据此把 ui_runner 设为 platform_runner；但 -Dmerged-platform-ui-thread=disabled 可在运行时改判，实际进程的取值无法在本树验证"
  - "iOS/macOS 的指针通路细节：darwin 侧把 UITouch 转成 PointerDataPacket 的实现（FlutterView.mm / FlutterPlatformViews）本篇未逐行展开，只确认 Android 侧完整链路"
  - "PointerDataPacketConverter 的合成事件（synthetic hover/move/up）在真机上的触发频率与必要性：只读到 ConvertPointerData 的分支逻辑，无法观测 hover 丢失、pointer id 复用的实际案例"
  - "手势竞技场的实际胜负分布：sweep 的「第一个成员获胜」与 tap 的 100ms deadline 相互作用，真实设备上 tap vs drag 的判定边界（手指抖动是否越过 18 逻辑像素）需要真机采样"
  - "TalkBack/VoiceOver 实际如何消费上报的树：AccessibilityBridge 只负责填 AccessibilityNodeInfo，系统侧的焦点遍历、朗读顺序、手势冲突不在本树"
  - "语义树的增量更新在真实 App 上的收益：_dirtyNodes 为空时 sendSemanticsUpdate 立即返回，但「一帧内多少节点变脏」取决于业务，无法给出量化结论"
  - "JNI 序列化缓冲的字节布局与 Dart 侧 _addToUpdate / Java 侧 SemanticsNode.updateWith 的三方一致性：三处都靠注释声明「必须同步」，本树没有跨语言的一致性断言，只能逐字段人工比对（kBytesPerNode 等常量在 platform_view_android_delegate.cc 内）"
  - "Impeller/Skia 之后的语义无关：本篇不涉及绘制，但语义节点的 rect 来自布局结果，若布局阶段有未定义行为会传导到无障碍，未做验证"
open_questions:
  - "GestureBinding.handleEvent 作为 hitTestResult.path 的最后一个 entry（RenderView 之后被 add 的 GestureBinding 自身）承担 close/sweep：Sweep 依赖「path 顺序」而不是「事件类型顺序」，一旦某个 target 在 handleEvent 里抛出被捕获的异常，sweep 是否仍然执行？dispatchEvent 的 try/catch 是按 entry 包裹的，注释未说明 sweep 的可靠性保证"
  - "sweep 的「first member wins」在 members 顺序上依赖 recognizer 被 addPointer 的顺序，而 RawGestureDetectorState 遍历的是 Map 的 values（插入顺序）；若同一控件同时注册 tap 与 longPress，longPress 的 500ms deadline 与 tap 的 100ms deadline 谁先 accept 取决于 Timer 到期顺序，而非成员顺序，两者交叉时的确定性没有文档"
  - "GestureArenaManager.close 之后若 arena 里只有一个成员，_tryToResolveArena 用 scheduleMicrotask 延迟 _resolveByDefault；这个 microtask 与 PointerUpEvent 的 sweep 之间的竞态（若 up 在同一 microtask 轮到来）没有显式保护，只靠 _arenas.containsKey 检查"
  - "SemanticsOwner.sendSemanticsUpdate 的 while (_dirtyNodes.isNotEmpty) 循环里，_markDirty 可能在遍历中重新加入节点（:5188 的 parent!._markDirty()），代码注释承认「this can add the node to the dirty list」，循环终止性只依赖 depth 排序后不再产生更深脏节点，缺少断言"
  - "语义节点的「不可见即报错」检查在 assert 块里跑遍全树（findInvisibleNodes），release 模式下完全消失；这是否意味着 release 模式会把不可见节点照常上报给无障碍服务，代码没有兜底"
  - "PlatformDispatcher.updateSemantics 用 _implicitViewId! 强制解包，多视图（multi-view）场景下若某个 FlutterView 是非 implicit 的，语义更新是否只能发给 implicit view？FlutterView.updateSemantics 有独立入口，但 SemanticsOwner 的 onSemanticsUpdate 回调由哪个 view 的 PipelineOwner 持有，取决于 widgets/view.dart 的装配，存在歧义"
  - "H-INPUT-TO-PLATFORM 的 to 指向 updateSemantics，但同一 anchor_id 在 FLOW-11 文档里被写成指向 sendPlatformMessage；语义树走 native 通路、语义事件走 flutter/accessibility 通道，两个方向共用了一个 anchor_id，建议后续拆成两个"
  - "PointerEventConverter.expand 在 devicePixelRatioForView 返回 null 时丢弃事件（view 已不存在），但 _hitTests 里该 pointer 的记录不会被清理，造成 _hitTests 泄漏；只有 resetGestureBinding 能清，正常路径无回收"
---

# FLOW-07 输入、手势与语义

> 版本口径：`master` @ `b83ab5fcd42`（`3.33.0-0.0.pre-8984-gb83ab5fcd42`）。
> 所有行号为本树 `grep -n` 实测。Dart 框架侧在 `packages/flutter/lib/src/`，dart:ui 与 C++ 引擎侧在 `engine/src/flutter/`。
> **本树不可运行**：无 `bin/cache`、无引擎 `out/`，凡涉及「实际跑了多久 / 实际选了谁」一律进 `unverifiable`。

---

## 1. 一句话总览

一次手指按下在框架里走的是**「一次命中测试 + 一次路径派发 + 一场竞技场投票」**：引擎把 Android 的 `MotionEvent` 压成定长 36 字段的 `PointerDataPacket` 字节缓冲，经 JNI 送进 dart:ui，`PlatformDispatcher` 解包成 `PointerDataPacket` 后回调框架的 `GestureBinding._handlePointerDataPacket`，后者用 `PointerEventConverter.expand` 把物理像素翻成逻辑像素的 `PointerEvent` 并入队；`handlePointerEvent` 对 `PointerDownEvent` 做一次 `hitTestInView`，`RenderBox.hitTest` 递归地在「子命中优先、自己兜底」的规则下把自己 `add` 进 `HitTestResult.path`，得到一个**从最深子节点到 RenderView** 的 target 列表；`dispatchEvent` 沿这个 path 逐个调 `target.handleEvent`，每个 `RenderGestureDetector` 的 listener 把事件转交给自己的全部 recognizer（`addPointer`），每个 recognizer 一边向 `PointerRouter` 注册路由、一边 `add` 进该 pointer 的 `GestureArena`；path 走完后，作为 path 末端之一的 `GestureBinding.handleEvent` 对 down 做 `gestureArena.close`、对 up 做 `gestureArena.sweep`，**sweep 时成员列表里的第一个（或唯一/被 eager 指定的那个）被 `acceptGesture`，其余全部 `rejectGesture`** —— 这就是「一次点击只有一个赢家」的全部机制。语义是另一条独立通路：渲染树上每个 `RenderObject` 用 `describeSemanticsConfiguration` 描述自己，`PipelineOwner.flushSemantics` 在**每帧 `compositeFrame` 之后**把脏节点增量编译成 `SemanticsNode`，`SemanticsOwner.sendSemanticsUpdate` 早退于「无脏节点」，否则只把脏节点 `_addToUpdate` 进 `SemanticsUpdateBuilder`，`build()` 出的 `SemanticsUpdate` 经 `PlatformDispatcher.updateSemantics` 走 **`@Native` 直通**（不是平台通道）到 C++，再序列化成字节缓冲经 JNI 交给 Java 的 `AccessibilityBridge`，由它转成 `AccessibilityNodeInfo` 交给 Android 无障碍服务。

---

## 2. 时序图

### 2.1 一根手指按下 → 命中测试 → 竞技场 → 回调

```mermaid
sequenceDiagram
    autonumber
    participant Android as Android MotionEvent<br/>(主线程)
    participant JNI as platform_view_android_jni_impl
    participant Shell as Shell/Engine<br/>(UI task runner)
    participant PD as PlatformDispatcher<br/>(dart:ui)
    participant GB as GestureBinding
    participant RV as RenderView/RenderBox
    participant RD as RawGestureDetectorState
    participant Rec as TapGestureRecognizer<br/>DragGestureRecognizer
    participant Arena as GestureArenaManager

    Android->>JNI: onTouchEvent → renderer.dispatchPointerDataPacket
    JNI->>Shell: DispatchPointerDataPacket(packet)<br/>RunNowOrPostTask(UI runner)
    Note over Shell: 默认合并线程时同步执行<br/>否则 PostTask 跨线程
    Shell->>PD: PlatformConfiguration::DispatchPointerDataPacket<br/>Dart_Invoke(_dispatchPointerDataPacket)
    PD->>GB: onPointerDataPacket → _handlePointerDataPacket
    GB->>GB: PointerEventConverter.expand<br/>物理像素 ÷ devicePixelRatio
    GB->>GB: _pendingPointerEvents.addAll
    GB->>GB: handlePointerEvent(event)
    GB->>GB: _handlePointerEventImmediately
    GB->>RV: hitTestInView(position, viewId)
    RV-->>GB: HitTestResult.path = [最深子 ... RenderView, GestureBinding]
    GB->>RD: dispatchEvent: 对 path 每项 target.handleEvent
    RD->>Rec: for each recognizer: addPointer(event)
    Rec->>Arena: _addPointerToArena → gestureArena.add(pointer, this)
    Rec->>Rec: startTrackingPointer → pointerRouter.addRoute
    GB->>GB: handleEvent(down) → gestureArena.close(pointer)
    Note over Arena: close 后不再收新成员<br/>若已有 eagerWinner 立即判胜
    Android->>JNI: ACTION_UP
    JNI->>Shell: 同上，第二包
    GB->>GB: handleEvent(up) → gestureArena.sweep(pointer)
    Arena->>Rec: members.first.acceptGesture(pointer)
    Arena->>Rec: members[1..].rejectGesture(pointer)
    Rec->>Rec: TapGestureRecognizer.acceptGesture<br/>→ _checkDown / _checkUp → onTap 回调
```

### 2.2 语义树生成与上报

```mermaid
sequenceDiagram
    autonumber
    participant RO as RenderObject
    participant PO as PipelineOwner
    participant SO as SemanticsOwner
    participant B as SemanticsUpdateBuilder<br/>(dart:ui native)
    participant PD as PlatformDispatcher
    participant Cpp as PlatformConfigurationNativeApi<br/>→ Runtime/Engine/Shell
    participant PV as PlatformViewAndroid<br/>+ Delegate
    participant JNI as platform_view_android_jni_impl
    participant AB as AccessibilityBridge.java

    RO->>RO: describeSemanticsConfiguration(config)
    RO->>PO: markNeedsSemanticsUpdate<br/>→ _nodesNeedingSemanticsUpdate
    Note over PO: drawFrame 末尾<br/>compositeFrame 之后
    PO->>PO: flushSemantics()<br/>ensureSemanticsNode + assembleSemanticsNode
    PO->>SO: sendSemanticsUpdate()
    SO->>SO: if (_dirtyNodes.isEmpty) return
    SO->>SO: while (_dirtyNodes 非空) 按 depth 排序<br/>重算几何、合并子节点
    loop 每个 still-dirty 的 visitedNode
        SO->>B: node._addToUpdate(builder, customActionIds)
        B->>B: updateNode(...) @Native
    end
    SO->>B: builder.build()
    B-->>SO: SemanticsUpdate（native 句柄）
    SO->>PD: onSemanticsUpdate(update)
    PD->>Cpp: updateSemantics → @Native UpdateSemantics
    Cpp->>Cpp: takeNodes()/takeActions()<br/>UI 线程 → RunNowOrPostTask(platform)
    Cpp->>PV: PlatformViewAndroid::UpdateSemantics
    PV->>PV: 序列化进 ByteBuffer + strings + stringAttributeArgs
    PV->>JNI: FlutterViewUpdateSemantics
    JNI->>AB: CallVoidMethod(updateSemantics)
    AB->>AB: SemanticsNode.updateWith(buffer) 解码<br/>diff 后 sendAccessibilityEvent
    Note over AB: 系统查询时<br/>createAccessibilityNodeInfo → AccessibilityNodeInfo
```

---

## 3. 分阶段正文

### 3.1 阶段一：引擎侧打包 —— 从 `MotionEvent` 到 `PointerDataPacket`

**做什么**
Android 的触摸事件在 Java 侧由 `AndroidTouchProcessor.onTouchEvent` 接收，它把 `MotionEvent` 的每个 pointer 展开成定长字段写进一个直接 `ByteBuffer`（`MotionEvent.PointerCoords` 的 x/y、pressure、size，加上 eventTime、deviceId、kind、action、buttons、viewId 等），然后调用 `renderer.dispatchPointerDataPacket(packet, packet.position())`。`FlutterRenderer` 只是转发给 `FlutterJNI.dispatchPointerDataPacket`，再经 `nativeDispatchPointerDataPacket` 落到 C++ 的 `DispatchPointerDataPacket`，构造 `flutter::PointerDataPacket` 后交给 `PlatformViewAndroid::DispatchPointerDataPacket`。

**关键锚点**
- [`AndroidTouchProcessor.onTouchEvent @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java:149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L149)（带 transform 的重载在同文件的 `:161`）
- [`FlutterJNI.dispatchPointerDataPacket @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:798`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L798)
- [`DispatchPointerDataPacket @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:517`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L517)
- [`PlatformView::DispatchPointerDataPacket @ engine/src/flutter/shell/common/platform_view.cc:33`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L33)
- [`Shell::OnPlatformViewDispatchPointerDataPacket @ engine/src/flutter/shell/common/shell.cc:1301`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1301)

**为什么这么设计**
用**定长记录的裸字节缓冲**而不是结构化对象跨 JNI，是为了把一次触摸（可能一次带多个 pointer）压成**一次 JNI 调用**：`AndroidTouchProcessor` 在 Java 侧只做一次 `NewDirectByteBuffer`，C++ 侧 `GetDirectBufferAddress` 后零拷贝构造 `PointerDataPacket`。字段数 36 在 C++（[`kPointerDataFieldCount @ engine/src/flutter/lib/ui/window/pointer_data.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data.cc#L19)）与 Dart（`static const int _kPointerDataFieldCount = 36`，见 [`PlatformDispatcher._unpackPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:488`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L488)）两侧各写一份，靠注释要求同步。

**常见误解**
- ❌「触摸事件走平台通道（MethodChannel）」：不走。触摸是 `PlatformView::DispatchPointerDataPacket` 这条**专用同步通路**，与通道并行。通道传的是方法调用，输入传的是原始事件。
- ❌「Java 侧已经把坐标转成逻辑像素」：没有。Java 与 C++ 全程是**物理像素**，除以 `devicePixelRatio` 发生在 Dart 的 `PointerEventConverter.expand` 里。

### 3.2 阶段二：`PointerDataPacketConverter` 的中间加工

**做什么**
`Engine::DispatchPointerDataPacket` 把包交给 `RuntimeController::DispatchPointerDataPacket`，后者**先过** `pointer_data_packet_converter_.Convert(packet)`，再调 `PlatformConfiguration::DispatchPointerDataPacket`。转换器逐条 `ConvertPointerData`，补全 `PointerState`（按 deviceId+pointerIdentifier 记账）、必要时**合成**事件（例如补一个 hover 让框架知道鼠标位置、或补 down/up 让序列完整），并修正 delta。转换后长度为 0 时整个包被丢弃。

**关键锚点**
- [`Engine::DispatchPointerDataPacket @ engine/src/flutter/shell/common/engine.cc:468`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L468)
- [`RuntimeController::DispatchPointerDataPacket @ engine/src/flutter/runtime/runtime_controller.cc:362`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L362)
- [`PointerDataPacketConverter::Convert @ engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L19)
- [`PointerDataPacketConverter @ engine/src/flutter/lib/ui/window/pointer_data_packet_converter.h:77`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.h#L77)

**为什么这么设计**
不同平台给的原始事件「语义粒度」不一致：Android 在手指抬起后不再发 move，鼠标在窗口外会丢事件，pointer id 可能被系统复用。转换器是**唯一的规范化点**，让下游（Dart）可以假设「每个 down 都有对应 up」「指针移出会收到 removed」。它也承担 `synthetic` 标记，使 Dart 侧能区分真实事件与补出来的事件。

**常见误解**
- ❌「转换器只做坐标变换」：它做的是**事件序列补全**（状态机），坐标不动。
- ❌「转换器在 UI 线程跑就说明它是异步的」：`Engine::DispatchPointerDataPacket` 在调用后立刻 `FlushMicrotaskQueue()`，这是**同步**把 Dart 侧 microtask 排空，降低延迟。

### 3.3 阶段三：进入 Dart —— `onPointerDataPacket` 与事件队列

**做什么**
C++ 侧通过 `Dart_GetField(library, "_dispatchPointerDataPacket")` 拿到顶层函数句柄，`Dart_Invoke` 时把字节缓冲包成 `DartByteData`。Dart 侧 `hooks.dart` 的顶层 `_dispatchPointerDataPacket` 转手给 `PlatformDispatcher.instance._dispatchPointerDataPacket`，后者 `_unpackPointerDataPacket` 把 36 字段/条解码成 `List<PointerData>`，在**注册回调时捕获的 Zone** 里调 `onPointerDataPacket`。框架在 `GestureBinding.initInstances` 里把自己挂上去。`_handlePointerDataPacket` 用 `PointerEventConverter.expand` 生成 `PointerEvent` 序列（**这里才把物理像素除以 devicePixelRatio 变成逻辑像素**，所以 `kTouchSlop` 才能定义成设备无关的 18 逻辑像素），push 进 `_pendingPointerEvents` 队列，随后 `_flushPointerEventQueue` 逐条 `handlePointerEvent`。

**关键锚点**
- [`PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465)
- [`PlatformDispatcher._dispatchPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L474)
- [`_dispatchPointerDataPacket @ engine/src/flutter/lib/ui/hooks.dart:373`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L373)
- [`GestureBinding.initInstances @ packages/flutter/lib/src/gestures/binding.dart:278`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278)
- [`GestureBinding._handlePointerDataPacket @ packages/flutter/lib/src/gestures/binding.dart:302`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L302)
- [`PointerEventConverter.expand @ packages/flutter/lib/src/gestures/converter.dart:62`](../../../flutter/packages/flutter/lib/src/gestures/converter.dart#L62)
- [`GestureBinding._flushPointerEventQueue @ packages/flutter/lib/src/gestures/binding.dart:347`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L347)

**为什么这么设计**
用**队列 + `locked` 闸门**而不是直接同步派发：如果某个手势回调里触发了 `Navigator.push` 之类会 `lockEvents` 的操作，剩余事件必须排队等解锁，否则会在树结构变更中途派发导致崩溃。`unlocked()` 里重新 `_flushPointerEventQueue`，这是重入安全的唯一保证点。

**常见误解**
- ❌「`onPointerDataPacket` 就是给 `GestureDetector` 用的回调」：它是 dart:ui 层的**原始数据**回调，一个包可以含多个 pointer 的多条数据；框架层拿到的是展开后的 `PointerEvent`。
- ❌「事件先进微任务队列再处理」：`_flushPointerEventQueue` 是**同步 while 循环**，不是 microtask。

### 3.4 阶段四：命中测试 —— `HitTestResult.path` 的顺序语义

**做什么**
`handlePointerEvent` 先看 `resamplingEnabled`（触摸重采样，用于把高频触摸事件按 vsync 对齐），未开启则直接 `_handlePointerEventImmediately`。后者按事件类型决定**是否新做命中测试**：

| 事件 | 命中测试 |
|---|---|
| `PointerDownEvent` / `PointerSignalEvent` / `PointerHoverEvent` / `PointerPanZoomStartEvent` | 新建 `HitTestResult`，`hitTestInView`；down 与 panZoomStart 的结果存进 `_hitTests[pointer]` |
| `PointerUpEvent` / `PointerCancelEvent` / `PointerPanZoomEndEvent` | 从 `_hitTests` **取出并移除** down 时存的那份 |
| `event.down == true` 的 move 等 | 复用 `_hitTests[pointer]`，**不重测** |
| `PointerAddedEvent` / `PointerRemovedEvent` | 不测，`hitTestResult == null` 直接派发 |

命中测试本身是「**子优先**」的递归：`hitTestInView` 在 `GestureBinding` 里只 `result.add(HitTestEntry(this))`（把自己加到最前，作为兜底 target），真正递归发生在 `RendererBinding.hitTestInView`：它按 viewId 找到 `RenderView` 调 `hitTest`，`RenderView.hitTest` 把 `HitTestResult` 包成 `BoxHitTestResult` 交给 child，**然后无条件 `result.add(HitTestEntry(this))` 并返回 true**（所以 RenderView 永远在 path 里）。`RenderBox.hitTest` 的规则是：`_size.contains(position)` 且（`hitTestChildren(...) || hitTestSelf(...)`）时，才 `result.add(BoxHitTestEntry(this, position))` 并返回 true。因为子节点先 `add`、父节点后 `add`，所以 `path` 是**从最深命中节点到根**的逆序（绘制顺序的逆序），这正是「触摸事件先给最上层」的语义。坐标变换靠 `HitTestResult` 内的 `_transforms` 栈承载，`BoxHitTestResult.addWithPaintTransform/addWithPaintOffset/addWithRawTransform` 调用 `pushTransform`，条目出栈后 `path` 里的 `HitTestEntry.transform` 就是「全局 → 该 target 局部」的矩阵。

**关键锚点**
- [`GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392)
- [`GestureBinding._handlePointerEventImmediately @ packages/flutter/lib/src/gestures/binding.dart:407`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L407)
- [`GestureBinding.hitTestInView @ packages/flutter/lib/src/gestures/binding.dart:454`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L454)
- [`RendererBinding.hitTestInView @ packages/flutter/lib/src/rendering/binding.dart:734`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L734)
- [`RenderView.hitTest @ packages/flutter/lib/src/rendering/view.dart:313`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L313)
- [`RenderBox.hitTest @ packages/flutter/lib/src/rendering/box.dart:2921`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2921)
- [`RenderBox.hitTestSelf @ packages/flutter/lib/src/rendering/box.dart:2980`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2980)
- [`RenderProxyBoxWithHitTestBehavior.hitTest @ packages/flutter/lib/src/rendering/proxy_box.dart:197`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L197)
- [`HitTestResult @ packages/flutter/lib/src/gestures/hit_test.dart:124`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L124)
- [`HitTestResult.add @ packages/flutter/lib/src/gestures/hit_test.dart:190`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L190)
- [`HitTestResult.path @ packages/flutter/lib/src/gestures/hit_test.dart:147`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L147)
- [`HitTestResult.pushTransform @ packages/flutter/lib/src/gestures/hit_test.dart:225`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L225)
- [`hitTest @ packages/flutter/lib/src/rendering/object.dart:3966`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3966)（只有注释模板，`RenderObject` 不声明 `hitTest`；实际签名由子类给出）

**为什么这么设计**
「子先 add、父后 add」使 `path` 天然满足「事件先给绘制在最上层的节点」，无需额外排序。而「down 时测一次、后续 move/up 复用」保证了**同一次触摸序列的 target 集合稳定**——否则手指滑出按钮范围会让 up 落到别的 target，tap 永远无法完成。`HitTestBehavior.translucent` 是这条规则的一个刻意例外：`RenderProxyBoxWithHitTestBehavior.hitTest` 在 `hitTarget == false` 但 `behavior == translucent` 时**仍然 `add` 自己**（返回 false 让底下继续命中），用来实现「我要知道这个位置被点了，但别挡住下层」。

**常见误解**
- ❌「`path` 是自根向下的」：相反，是自最深向上；`GestureBinding` 自己虽然在 `hitTestInView` 里第一个被 add，但因为 `RendererBinding.hitTestInView` 先调 `RenderView.hitTest` 再调 `super.hitTestInView`，所以它在 path **最末**，正好在 RenderView 之后被 dispatch。
- ❌「`RenderObject` 定义了 `hitTest`」：`RenderObject implements HitTestTarget`，但 `hitTest` 只在 `box.dart` 的 `RenderBox` 层出现；[`object.dart:3952`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3952) 只是**注释掉的签名模板**，说明「子类应自行定义坐标类型」。
- ❌「hover 也用 down 的 path」：hover **每次都重测**（`PointerHoverEvent` 在重测分支里），这正是鼠标悬停切换高亮的实现基础。

### 3.5 阶段五：派发 —— `dispatchEvent` 与 `PointerRouter`

**做什么**
`dispatchEvent` 对 `hitTestResult == null`（只有 added/removed）走「只 route 不派发」分支；否则 `for (final HitTestEntry entry in hitTestResult.path)` 依次 `entry.target.handleEvent(event.transformed(entry.transform), entry)`，**每个 entry 单独 try/catch**，异常通过 `FlutterError.reportError` 上报后继续下一个 target。两条并行的传递通道：① `HitTestTarget.handleEvent` 沿 path 逐个节点；② `PointerRouter.route` 按 pointer id 查路由表，把所有注册者（recognizer）都通知一遍。`GestureBinding.handleEvent` 是 path 里的最后一环，它先 `pointerRouter.route(event)`，然后按事件类型触发竞技场终结：down → `close`，up → `sweep`，signal → `pointerSignalResolver.resolve`。`RawGestureDetectorState._handlePointerDown` 收到 down 后 `for (final recognizer in _recognizers!.values) recognizer.addPointer(event)` —— **一个 detector 上的所有 recognizer 都在这一步入局**。

**关键锚点**
- [`GestureBinding.dispatchEvent @ packages/flutter/lib/src/gestures/binding.dart:477`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L477)
- [`GestureBinding.handleEvent @ packages/flutter/lib/src/gestures/binding.dart:537`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L537)
- [`PointerRouter.route @ packages/flutter/lib/src/gestures/pointer_router.dart:124`](../../../flutter/packages/flutter/lib/src/gestures/pointer_router.dart#L124)
- [`RawGestureDetectorState._handlePointerDown @ packages/flutter/lib/src/widgets/gesture_detector.dart:1558`](../../../flutter/packages/flutter/lib/src/widgets/gesture_detector.dart#L1558)
- [`GestureRecognizer.addPointer @ packages/flutter/lib/src/gestures/recognizer.dart:247`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L247)

**为什么这么设计**
**双通道**是必要的：`handleEvent` 只通知「几何上命中的 render object」，而 recognizer 往往要跟踪「几何上已经不在命中范围」的后续事件（手指滑出按钮后仍要判断是否变成 drag），所以它注册到 `PointerRouter` 这个**纯按 pointer id 索引**的全局表，绕开 hit test。每个 entry 独立 try/catch 则保证一个坏 widget 不会吞掉整条链的其余事件。

**常见误解**
- ❌「`pointerRouter.route` 和 `target.handleEvent` 是同一件事」：`GestureBinding.handleEvent` 里两者都做，但路径不同——前者按 id 找注册者（可能是任意坐标空间的 recognizer），后者沿 path 走几何节点。
- ❌「`dispatchEvent` 里抛异常会中断派发」：不会，catch 在循环体内。

### 3.6 阶段六：手势竞技场 —— 怎么保证只有一个赢家

**做什么**
`GestureArenaManager` 维护 `Map<int pointer, _GestureArena>`。每个 arena 有 `members`（有序）、`isOpen`、`isHeld`、`hasPendingSweep`、`eagerWinner`。生命周期四步：

1. **add**（[`GestureArenaManager.add @ packages/flutter/lib/src/gestures/arena.dart:121`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L121)）：recognizer 通过 `_addPointerToArena` 进来，`assert(isOpen)`；若 arena 不存在则创建。返回 `GestureArenaEntry` 给 recognizer 持有。
2. **close**（`:134`）：down 派发完毕后 `isOpen = false`；若此时已有 `eagerWinner` 就立刻 `_resolveInFavorOf`，否则 `_tryToResolveArena`。
3. **resolve**（[`GestureArenaEntry.resolve @ packages/flutter/lib/src/gestures/arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54) → `_resolve @ :226`）：若 arena 还开着，accept 只记 `eagerWinner ??= member`（**不立刻判胜**）；若已关闭，直接 `_resolveInFavorOf`。reject 则把成员移出并 `rejectGesture`，然后 `_tryToResolveArena`。
4. **sweep**（`:157`）：up 时调用，**members 非空则 `members.first.acceptGesture`，`members[1..]` 全部 `rejectGesture`**。若 `isHeld` 则只记 `hasPendingSweep = true`，等 `release` 再 sweep。

`_tryToResolveArena @ :254` 的三分支是「只剩一个成员 → `scheduleMicrotask(_resolveByDefault)`」、「空 → 直接删」、「有 eagerWinner → 立刻判它胜」。`_resolveInFavorOf @ :281` 保证**先给所有其他成员 reject，最后给赢家 accept**（顺序重要：reject 里可能清状态）。

**关键锚点**
- [`GestureArenaManager @ packages/flutter/lib/src/gestures/arena.dart:117`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L117)
- [`GestureArenaEntry.resolve @ packages/flutter/lib/src/gestures/arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54)
- [`GestureArenaManager.add @ packages/flutter/lib/src/gestures/arena.dart:121`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L121)
- [`GestureArenaManager.close @ packages/flutter/lib/src/gestures/arena.dart:134`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L134)
- [`GestureArenaManager.sweep @ packages/flutter/lib/src/gestures/arena.dart:157`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L157)
- [`GestureArenaManager._resolve @ packages/flutter/lib/src/gestures/arena.dart:226`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L226)
- [`GestureArenaManager._tryToResolveArena @ packages/flutter/lib/src/gestures/arena.dart:254`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L254)
- [`GestureArenaManager._resolveInFavorOf @ packages/flutter/lib/src/gestures/arena.dart:281`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L281)
- [`OneSequenceGestureRecognizer._addPointerToArena @ packages/flutter/lib/src/gestures/recognizer.dart:517`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L517)
- [`OneSequenceGestureRecognizer.startTrackingPointer @ packages/flutter/lib/src/gestures/recognizer.dart:536`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L536)

> 更正一处此前的误标：[`arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54) 的 `resolve` 属于 **`GestureArenaEntry`**（`class GestureArenaEntry @ :43`），不是 `GestureArenaManager`。`GestureArenaManager` 自己的解析入口是私有的 `_resolve @ :226`。

**为什么这么设计**
竞技场把「谁赢」从「谁先响应」变成「**谁先声明 + 申明时是否已封闭**」。三条裁决规则覆盖全部情形：① 关闭前有人 accept → `eagerWinner`，close 时立即胜（`EagerGestureRecognizer` 就是靠这个在 down 瞬间抢走手势）；② 关闭后有人 accept → 立即胜（drag 越过 slop 后的 `resolve(accepted)` 走这条）；③ 没人 accept 就等到 up，sweep 用「**第一个加入的成员**」兜底（tap 之所以能赢，是因为它在 detector 的 `_recognizers` 里通常排第一个，且 up 时没有别人抢）。`hold`/`release` 是为了 `LongPressGestureRecognizer` 这类「需要跨 up 事件继续存活」的成员——把 arena 挂住，up 时不 sweep。

**常见误解**
- ❌「竞技场同时只会有一个 winner，所以只有第一个 accept 有效」：`isOpen` 期间多个成员都可以 accept，只是**只记第一个**（`eagerWinner ??=`）。
- ❌「`GestureArenaTeam` 让多个 recognizer 都赢」：团队在 arena 里只占**一个** `_CombiningGestureArenaMember` 位；团队内部再选一个 `_winner`（`captain` 优先，否则 `_members[0]`），其余成员被 reject。对 arena 而言仍是一个赢家。
- ❌「sweep 之后 arena 还在」：`sweep` 里 `_arenas.remove(pointer)` 之后才做 accept/reject，所以重复 sweep 是安全的 no-op。

### 3.7 阶段七：具体识别器 —— tap / drag / scale / long press

**做什么**
每个 recognizer 都是 `OneSequenceGestureRecognizer`（或 `PrimaryPointerGestureRecognizer`）的子类，核心差异在「**什么条件 accept**」：

| 识别器 | 入局 | accept 条件 | reject 条件 |
|---|---|---|---|
| [`TapGestureRecognizer @ packages/flutter/lib/src/gestures/tap.dart:461`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L461) | `addAllowedPointer` → `startTrackingPointer` | up 时已在 `_wonArenaForPrimaryPointer`（即 arena 判它赢）→ `_checkUp` | 移动超 slop / `buttons` 变化 / cancel / 被 arena reject |
| [`VerticalDragGestureRecognizer @ packages/flutter/lib/src/gestures/monodrag.dart:81`](../../../flutter/packages/flutter/lib/src/gestures/monodrag.dart#L81) | 同上 | 移动距离超 `kTouchSlop`（`hasSufficientGlobalDistanceToAccept`）→ `resolve(accepted) @ :709` | up 前未达阈值且被别人抢 |
| [`ScaleGestureRecognizer @ packages/flutter/lib/src/gestures/scale.dart:345`](../../../flutter/packages/flutter/lib/src/gestures/scale.dart#L345) | 同上（多指） | span 超 `kScaleSlop` 或 focal point 超 `kPanSlop` 或 scale 比 >1.05 → `resolve(accepted) @ :749` | 同左 |
| [`LongPressGestureRecognizer @ packages/flutter/lib/src/gestures/long_press.dart:262`](../../../flutter/packages/flutter/lib/src/gestures/long_press.dart#L262) | 同上 | `deadline`（默认 `kLongPressTimeout` = 500ms）到期 → `didExceedDeadline` 里 `resolve(accepted) @ :641` | 500ms 内移动超 slop |

**deadline 与 `Timer` 的作用**：`PrimaryPointerGestureRecognizer` 在构造时接受一个 `deadline`（[`final Duration? deadline @ packages/flutter/lib/src/gestures/recognizer.dart:642`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L642)），`addAllowedPointer` 里若非空就 `_timer = Timer(deadline!, () => didExceedDeadlineWithEvent(event))`（`:708`）。这是**唯一**让识别器在「没有新事件到来」时改变状态的机制——没有它，long press 就永远等不到触发点。`acceptGesture`（[`recognizer.dart:770`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L770)）和 `rejectGesture` 都会 `_stopTimer()`，防止迟到的 Timer 回调污染已决出胜负的手势。tap 的 `deadline` 是 `kPressTimeout`（100ms，`kPressTimeout` 由 `BaseTapGestureRecognizer` 的构造 [`super(deadline: kPressTimeout) @ packages/flutter/lib/src/gestures/tap.dart:212`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L212) 指定），它到期只调 `_checkDown()`（`TapGestureRecognizer.didExceedDeadline @ :343` → `_checkDown @ :370`），也就是**只为了让 `onTapDown` 尽早触发**，不参与胜负。

**关键锚点**
- [`TapGestureRecognizer @ packages/flutter/lib/src/gestures/tap.dart:461`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L461)
- [`BaseTapGestureRecognizer.handlePrimaryPointer @ packages/flutter/lib/src/gestures/tap.dart:311`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L311)
- [`TapGestureRecognizer.didExceedDeadline @ packages/flutter/lib/src/gestures/tap.dart:343`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L343)
- [`TapGestureRecognizer.acceptGesture @ packages/flutter/lib/src/gestures/tap.dart:348`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L348)
- [`TapGestureRecognizer._checkDown @ packages/flutter/lib/src/gestures/tap.dart:370`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L370)
- [`DragGestureRecognizer @ packages/flutter/lib/src/gestures/monodrag.dart:81`](../../../flutter/packages/flutter/lib/src/gestures/monodrag.dart#L81)
- [`DragGestureRecognizer.resolve(accepted) @ packages/flutter/lib/src/gestures/monodrag.dart:709`](../../../flutter/packages/flutter/lib/src/gestures/monodrag.dart#L709)
- [`ScaleGestureRecognizer @ packages/flutter/lib/src/gestures/scale.dart:345`](../../../flutter/packages/flutter/lib/src/gestures/scale.dart#L345)
- [`ScaleGestureRecognizer.resolve(accepted) @ packages/flutter/lib/src/gestures/scale.dart:749`](../../../flutter/packages/flutter/lib/src/gestures/scale.dart#L749)
- [`LongPressGestureRecognizer.didExceedDeadline @ packages/flutter/lib/src/gestures/long_press.dart:641`](../../../flutter/packages/flutter/lib/src/gestures/long_press.dart#L641)
- [`PrimaryPointerGestureRecognizer.deadline @ packages/flutter/lib/src/gestures/recognizer.dart:642`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L642)
- [`PrimaryPointerGestureRecognizer Timer(deadline) @ packages/flutter/lib/src/gestures/recognizer.dart:708`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L708)
- [`kPressTimeout @ packages/flutter/lib/src/gestures/constants.dart:14`](../../../flutter/packages/flutter/lib/src/gestures/constants.dart#L14)
- [`kTouchSlop @ packages/flutter/lib/src/gestures/constants.dart:65`](../../../flutter/packages/flutter/lib/src/gestures/constants.dart#L65)

**为什么这么设计**
tap 与 drag 的竞争有了「**阈值 + 时间**」两个正交维度：drag 靠 18 逻辑像素的 `kTouchSlop` 空间阈值，long press 靠 500ms 时间阈值，tap 什么都不抢——它等到 up 才动作，因此**只要别人不抢，它就赢**。这个组合让「轻点」不被微小抖动误判成 drag（slop 过滤），「按住不动」不被误判成 tap（deadline 让 long press 先 accept），「拖动」不必等 up（越过 slop 立刻 accept，保证跟手感）。

**常见误解**
- ❌「tap 的 100ms deadline 决定 tap 是否成功」：不。它只控制 `onTapDown` 的时机；胜负由 arena 决定。
- ❌「drag 必须在 up 时才 accept」：相反，**越过 slop 立刻 accept**，这正是拖动无延迟的原因。
- ❌「scale 是 drag 的特例」：`ScaleGestureRecognizer` 独立实现，判据是 span/focal/scale 三个量，与单指 drag 的位移判据不同。

### 3.8 阶段八：键盘、鼠标与焦点

**做什么**
键盘事件**不走 pointer 通路**，而是走平台通道 + `KeyData` 专用回调双轨：`KeyEventManager` 用 `_transitMode` 判断本次运行是「`keyData` 优先（新）」、「`rawKeyData`（旧）」还是两者交替，`handleKeyData` 把 `ui.KeyData` 转成 `KeyEvent` 后 `_dispatchKeyMessage` 交给 `HardwareKeyboard._dispatchKeyEvent` 更新按键状态表（`_pressedKeys`）并调 `Handlers`。焦点侧 `FocusManager` 用 `_primaryFocus` 表示当前焦点，任何 `requestFocus` 只做 `_markNeedsUpdate`，真正生效要等 `scheduleMicrotask(applyFocusChangesIfNeeded)`——也就是**焦点变更被批量合并到微任务里**，避免同一帧内多次改变焦点导致反复 `Focus` 回调。遍历由 `FocusTraversalPolicy`（`next`/`previous`/`_moveFocus`）实现，`ShortcutManager.handleKeypress` 在最上层把按键匹配成 `Intent`。

**关键锚点**
- [`HardwareKeyboard @ packages/flutter/lib/src/services/hardware_keyboard.dart:411`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L411)
- [`KeyEventManager @ packages/flutter/lib/src/services/hardware_keyboard.dart:949`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L949)
- [`KeyEventManager.handleKeyData @ packages/flutter/lib/src/services/hardware_keyboard.dart:1094`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L1094)
- [`FocusManager @ packages/flutter/lib/src/widgets/focus_manager.dart:1668`](../../../flutter/packages/flutter/lib/src/widgets/focus_manager.dart#L1668)
- [`FocusManager.applyFocusChangesIfNeeded @ packages/flutter/lib/src/widgets/focus_manager.dart:2039`](../../../flutter/packages/flutter/lib/src/widgets/focus_manager.dart#L2039)
- [`FocusTraversalPolicy @ packages/flutter/lib/src/widgets/focus_traversal.dart:185`](../../../flutter/packages/flutter/lib/src/widgets/focus_traversal.dart#L185)
- [`ShortcutManager @ packages/flutter/lib/src/widgets/shortcuts.dart:824`](../../../flutter/packages/flutter/lib/src/widgets/shortcuts.dart#L824)
- [`ShortcutManager.handleKeypress @ packages/flutter/lib/src/widgets/shortcuts.dart:919`](../../../flutter/packages/flutter/lib/src/widgets/shortcuts.dart#L919)

**为什么这么设计**
键盘需要**全局一致的按键状态**（判断「是否按住 Shift」必须知道之前的事件），所以 `HardwareKeyboard` 是单例状态机而不是逐控件的监听器；焦点需要**可撤销与可合并**（同一帧内 A→B→C 只需最终 C 的 `onFocusChange`），所以走微任务批处理。二者组合出「焦点决定谁接收按键、`Shortcuts` 决定按键变成什么 Intent」。

**常见误解**
- ❌「焦点切换是同步的」：`requestFocus` 只标脏，真正的 `_primaryFocus` 变更在 microtask 里。
- ❌「鼠标 hover 走 pointer 的 down-path」：hover 每次重新 hit test（见 3.4 表格），这也是 `MouseTracker` 能正确切换高亮的原因。

### 3.9 阶段九：语义树生成 —— 从 `RenderObject` 到 `SemanticsNode`

**做什么**
两套 API 分工明确：`describeSemanticsConfiguration`（[`RenderObject.describeSemanticsConfiguration @ packages/flutter/lib/src/rendering/object.dart:3834`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3834)）让每个 `RenderObject` **声明**自己的语义属性（label、value、flags、actions、是否语义边界）；`assembleSemanticsNode`（`:3945`）让「语义边界」节点**组装**自己的 `SemanticsNode` 与子节点（默认实现调 `node.updateWith(config:..., childrenInInversePaintOrder:...)`）。任何属性变化必须调 `markNeedsSemanticsUpdate`（`:3908`），它把 render object 记进 `PipelineOwner._nodesNeedingSemanticsUpdate`。`PipelineOwner.flushSemantics`（`:1453`）在帧末运行：先按 depth 处理几何（`ensureSemanticsNode`）、再调 `assembleSemanticsNode`，然后 `_semanticsOwner!.sendSemanticsUpdate()`，最后递归子 `PipelineOwner`。调用点在 `RendererBinding.drawFrame`（[`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)）的 `rootPipelineOwner.flushSemantics()`（`:709`）——**在 `compositeFrame` 之后**，因为语义节点的 rect 依赖最终的 layer 变换。

`SemanticsNode`（[`packages/flutter/lib/src/semantics/semantics.dart:2893`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L2893)）自带脏标记：`_markDirty`（`:3449`）把自己加进 `SemanticsOwner._dirtyNodes`；`updateWith`（`:3858`）先用 `_isDifferentFromCurrentSemanticAnnotation`（`:3476`）逐字段比对，**只有真的变了才标脏**。这是增量的第一道闸。

**关键锚点**
- [`RenderObject.describeSemanticsConfiguration @ packages/flutter/lib/src/rendering/object.dart:3834`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3834)
- [`RenderObject.assembleSemanticsNode @ packages/flutter/lib/src/rendering/object.dart:3945`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3945)
- [`RenderObject.markNeedsSemanticsUpdate @ packages/flutter/lib/src/rendering/object.dart:3908`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3908)
- [`PipelineOwner.flushSemantics @ packages/flutter/lib/src/rendering/object.dart:1453`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1453)
- [`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)
- [`PipelineOwner.semanticsOwner @ packages/flutter/lib/src/rendering/object.dart:1638`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1638)
- [`SemanticsNode @ packages/flutter/lib/src/semantics/semantics.dart:2893`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L2893)
- [`SemanticsNode._markDirty @ packages/flutter/lib/src/semantics/semantics.dart:3449`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L3449)
- [`SemanticsNode._isDifferentFromCurrentSemanticAnnotation @ packages/flutter/lib/src/semantics/semantics.dart:3476`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L3476)

**为什么这么设计**
把「声明」与「组装」拆开，是为了让**合并**成为可能：`SemanticsConfiguration.isMergingSemanticsOfDescendants` / `explicitChildNodes` 决定子节点是被压进父节点还是独立成节点，`assembleSemanticsNode` 给了子类改写子节点顺序（`childrenInInversePaintOrder` 转成 traversal + hitTest 两份顺序）的机会。语义树的结构**不等于**渲染树结构——很多 render object 完全不产生语义节点。

**常见误解**
- ❌「每个 RenderObject 都对应一个 SemanticsNode」：不。只有 `isSemanticBoundary` 或需要合并的位置才产生节点，其余配置被上抛给最近的边界。
- ❌「`describeSemanticsConfiguration` 每帧无条件被调」：只有被标脏的路径才会重新走 `_RenderObjectSemantics` 的组装。

### 3.10 阶段十：语义树上报 —— `sendSemanticsUpdate` 到 `AccessibilityBridge`

**做什么**
`SemanticsOwner.sendSemanticsUpdate`（[`packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)）分三步：

1. **早退**：`if (_dirtyNodes.isEmpty) return;`（[`_dirtyNodes @ packages/flutter/lib/src/semantics/semantics.dart:5168`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5168)）。
2. **几何 + 合并**：`while (_dirtyNodes.isNotEmpty)` 循环，每轮取快照、清空、按 `depth` 排序，逐个重算 `rect`/`transform`，处理合并（`node.parent!._markDirty()` 可能把父节点重新加回脏集）、遍历父/子标识。
3. **序列化**：`visitedNodes` 再按 depth 排序，`SemanticsBinding.instance.createSemanticsUpdateBuilder()`（[`packages/flutter/lib/src/semantics/binding.dart:233`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L233)）创建 builder，对每个仍 dirty 且 attached 的节点调 `node._addToUpdate(builder, customSemanticsActionIds)`（`:4258`），最后 `onSemanticsUpdate(builder.build())` 并 `notifyListeners()`。

`_addToUpdate` 里算出 traversal 顺序与 hitTest 顺序两份 children id 列表，写进 builder 的 `updateNode(...)`（dart:ui 侧 [`SemanticsUpdateBuilder.updateNode @ engine/src/flutter/lib/ui/semantics.dart:1957`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1957)；native 实现 [`_NativeSemanticsUpdateBuilder.updateNode @ engine/src/flutter/lib/ui/semantics.dart:2040`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L2040)）。`build()` 在 C++ 侧是 [`SemanticsUpdateBuilder::build @ engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc:160`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L160)，产出 `SemanticsUpdate`（[`engine/src/flutter/lib/ui/semantics/semantics_update.h:14`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update.h#L14)）。

`onSemanticsUpdate` 的接线：`SemanticsBinding` 是 mixin（[`packages/flutter/lib/src/semantics/binding.dart:23`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L23)），它把 `platformDispatcher.onSemanticsEnabledChanged` / `onSemanticsActionEvent` 挂到自己的处理函数上，并 `setSemanticsTreeEnabled`（`SemanticsOwner` 侧的 view 装配在 `WidgetsBinding` 的 `View` 里：[`_handleSemanticsUpdate @ packages/flutter/lib/src/widgets/view.dart:513`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L513) 调 `view.updateSemantics(update)`）。于是调用链是：

```
SemanticsOwner.sendSemanticsUpdate
  → onSemanticsUpdate(update)                    // 由 PipelineOwner 构造时注入
  → FlutterView.updateSemantics(update)          // window.dart:400
  → PlatformDispatcher.updateSemantics(update)   // platform_dispatcher.dart:982
  → @Native PlatformConfigurationNativeApi::UpdateSemantics   // platform_configuration.cc:720
```

C++ 侧再分三段：`RuntimeController::UpdateSemantics`（[`engine/src/flutter/runtime/runtime_controller.cc:451`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L451)，`takeNodes()/takeActions()` 把 native 对象拆成纯数据）→ `Engine::UpdateSemantics`（[`engine/src/flutter/shell/common/engine.cc:537`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L537)）→ `Shell::OnEngineUpdateSemantics`（[`engine/src/flutter/shell/common/shell.cc:1586`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1586)，断言在 UI 线程，然后 `RunNowOrPostTask` 到 platform 线程）→ `PlatformView::UpdateSemantics`（[`engine/src/flutter/shell/common/platform_view.cc:130`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L130)）→ Android 覆写 `PlatformViewAndroid::UpdateSemantics`（[`engine/src/flutter/shell/platform/android/platform_view_android.cc:353`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L353)）→ `PlatformViewAndroidDelegate::UpdateSemantics`（[`engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc:158`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc#L158)，**在这里把节点序列化成定长字节缓冲 + 字符串表 + 字符串属性表**，最后 `FlutterViewUpdateSemantics @ :309`）→ JNI `FlutterViewUpdateSemantics`（[`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1489`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1489)，`NewDirectByteBuffer` 零拷贝）→ Java `FlutterJNI.updateSemantics`（[`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:847`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L847)，`@UiThread`）→ `AccessibilityBridge.updateSemantics`（[`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1533`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1533)）。

Java 侧 `AccessibilityBridge`（[`AccessibilityBridge.java:80`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L80)，`extends AccessibilityNodeProvider`）的 `updateSemantics` 循环 `while (buffer.hasRemaining())` 逐节点 `getOrCreateSemanticsNode(id)`（`:1370`，复用已有节点）→ `SemanticsNode.updateWith(buffer, strings, stringAttributeArgs)`（`:2470`，按固定字段序读 flags/actions/rect/文本……），然后递归 `updateRecursively` 重算全局 rect、收集路由、删掉本轮未访问到的节点、按差量发 `AccessibilityEvent`（滚动、文本变化、窗口名变化等）。**真正的 `SemanticsNode` → `AccessibilityNodeInfo` 转换点不在 `updateSemantics` 里，而在系统回调 `createAccessibilityNodeInfo(virtualViewId)`（`:781`）**：它从 `flutterSemanticsTree` 取出节点，`obtainAccessibilityNodeInfo` 拿到空壳，设 packageName/className/source，`getGlobalRect` 算 bounds（`:872` 的 `setBoundsInScreen`），再按 Flag 映射成 EditText/Button/ImageView 等角色，并把子节点 `addChild`。

反向（无障碍动作回到 Dart）：`AccessibilityBridge.performAction`（`:948`）把 `ACTION_CLICK` 等翻译成 `SemanticsAction`，经 JNI 回到 Dart 的 `PlatformDispatcher._dispatchSemanticsAction`（[`engine/src/flutter/lib/ui/platform_dispatcher.dart:1474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1474)）→ `SemanticsBinding._handleSemanticsActionEvent`（[`packages/flutter/lib/src/semantics/binding.dart:171`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L171)）→ `SemanticsOwner.performAction`（[`packages/flutter/lib/src/semantics/semantics.dart:5373`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5373)）。

**关键锚点**
- [`SemanticsOwner @ packages/flutter/lib/src/semantics/semantics.dart:5065`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5065)
- [`SemanticsOwner._dirtyNodes @ packages/flutter/lib/src/semantics/semantics.dart:5079`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5079)
- [`SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)
- [`_dirtyNodes @ packages/flutter/lib/src/semantics/semantics.dart:5168`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5168)（`sendSemanticsUpdate` 的早退判据）
- [`SemanticsNode._addToUpdate @ packages/flutter/lib/src/semantics/semantics.dart:4258`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L4258)
- [`SemanticsOwner.sendSemanticsUpdate builder @ packages/flutter/lib/src/semantics/semantics.dart:5290`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5290)
- [`SemanticsBinding @ packages/flutter/lib/src/semantics/binding.dart:23`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L23)
- [`SemanticsBinding.createSemanticsUpdateBuilder @ packages/flutter/lib/src/semantics/binding.dart:233`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L233)
- [`SemanticsUpdateBuilder @ engine/src/flutter/lib/ui/semantics.dart:1818`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1818)
- [`SemanticsUpdateBuilder.updateNode @ engine/src/flutter/lib/ui/semantics.dart:1957`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1957)
- [`PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)
- [`FlutterView.updateSemantics @ engine/src/flutter/lib/ui/window.dart:400`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L400)
- [`PlatformConfigurationNativeApi::UpdateSemantics @ engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)
- [`RuntimeController::UpdateSemantics @ engine/src/flutter/runtime/runtime_controller.cc:451`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L451)
- [`Engine::UpdateSemantics @ engine/src/flutter/shell/common/engine.cc:537`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L537)
- [`Shell::OnEngineUpdateSemantics @ engine/src/flutter/shell/common/shell.cc:1586`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1586)
- [`PlatformView::UpdateSemantics @ engine/src/flutter/shell/common/platform_view.cc:130`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L130)
- [`PlatformViewAndroid::UpdateSemantics @ engine/src/flutter/shell/platform/android/platform_view_android.cc:353`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L353)
- [`PlatformViewAndroidDelegate::UpdateSemantics @ engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc:158`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc#L158)
- [`FlutterViewUpdateSemantics @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1489`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1489)
- [`FlutterJNI.updateSemantics @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:847`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L847)
- [`AccessibilityBridge @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:80`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L80)
- [`AccessibilityBridge.updateSemantics @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1533`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1533)
- [`AccessibilityBridge.createAccessibilityNodeInfo @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:781`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L781)
- [`SemanticsNode.updateWith @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:2470`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L2470)
- [`AccessibilityBridge.performAction @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:948`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L948)
- [`PlatformDispatcher._dispatchSemanticsAction @ engine/src/flutter/lib/ui/platform_dispatcher.dart:1474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1474)
- [`SemanticsOwner.performAction @ packages/flutter/lib/src/semantics/semantics.dart:5373`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5373)

**为什么这么设计**
`sendSemanticsUpdate` 的**增量化**是性能命门：语义树规模与控件数同阶，每帧全量序列化会带来可观测的卡顿。所以设计成「脏集 + 早退 + 只序列化脏节点」，而 `AccessibilityBridge` 侧靠 `getOrCreateSemanticsNode` **按 id 复用**已有节点、只对变化的字段发 event，形成端到端的增量。`updateSemantics` 只更新缓存、`createAccessibilityNodeInfo` 才构造 `AccessibilityNodeInfo`，是因为 Android 无障碍服务的查询是**按需拉取**的（系统问你某个 virtualViewId 的节点信息），推送侧只负责维护缓存；把构造推迟到查询时刻可以省掉大量无用对象。

**常见误解**
- ❌「语义树走 `sendPlatformMessage` / `flutter/accessibility` 通道上报」：**树**不走通道，走 `@Native` 的 `UpdateSemantics` 直通 C++。只有语义**事件**（[`SemanticsNode.sendEvent @ packages/flutter/lib/src/semantics/semantics.dart:4509`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L4509) → `SystemChannels.accessibility`，通道名 `flutter/accessibility`，见 [`packages/flutter/lib/src/services/system_channels.dart:413`](../../../flutter/packages/flutter/lib/src/services/system_channels.dart#L413)）才走通道，落到 [`PlatformDispatcher.sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)。
- ❌「`updateSemantics` 里就构造了 `AccessibilityNodeInfo`」：不，它只解码进 `flutterSemanticsTree` 缓存并发事件；构造在 `createAccessibilityNodeInfo`。
- ❌「语义树每帧全量重建」：见下面的问答 2。

### 3.11 必须回答的三个问题

**Q1：一次点击最多会触发几个 recognizer？竞技场怎么保证只有一个赢？**

「入局」的 recognizer 数量**没有上限**：命中 path 上每个 `RawGestureDetector` 都会把它 `_recognizers` 里的**全部** recognizer `addPointer`（[`_handlePointerDown @ packages/flutter/lib/src/widgets/gesture_detector.dart:1558`](../../../flutter/packages/flutter/lib/src/widgets/gesture_detector.dart#L1558) 遍历 `_recognizers!.values`），且 `RenderSemanticsGestureHandler` 这类还会额外挂 tap/longPress。嵌套布局里 path 可能几十层，所以同一 pointer 的 arena 成员数可以是任意多。但**能拿到 `acceptGesture` 的只有一个**：

1. `close` 之后不再收新成员（`add` 里 `assert(isOpen)`）；
2. `_resolveInFavorOf` 内部对 `state.members` 里除赢家外的**每一个**都调 `rejectGesture` 然后才给赢家 `acceptGesture`；
3. `sweep` 的兜底是 `members.first` 赢、其余 reject；
4. 唯一「多人赢」的错觉来自 `GestureArenaTeam`，但团队在 arena 里只占一个 `_CombiningGestureArenaMember` 位（[`GestureArenaTeam @ packages/flutter/lib/src/gestures/team.dart:139`](../../../flutter/packages/flutter/lib/src/gestures/team.dart#L139)），团队内部再淘汰到只剩一个 `_winner`。

所以对**同一个 pointer 的同一次手势**，`acceptGesture` 恰好一次；`rejectGesture` 零到多次。

**Q2：语义树是每帧全量重建还是增量？代码依据在哪？**

**增量**。四条依据：

1. `SemanticsOwner.sendSemanticsUpdate` 第一件事就是 `if (_dirtyNodes.isEmpty) return;` —— 没有脏节点时**连 builder 都不创建**，直接返回，不发任何语义更新。
2. 脏集是 `Set<SemanticsNode> _dirtyNodes`，由 `SemanticsNode._markDirty` 单点维护；`updateWith` 里先跑 `_isDifferentFromCurrentSemanticAnnotation` 做**逐字段比对**，只有真变了才标脏。
3. 序列化循环只处理 `node._dirty && node.attached` 的节点（`_addToUpdate` 开头 `assert(_dirty)`），并且注释明确说「`_serialize()` 会沿树深度序列化所有连续脏节点，返回后可能后来的节点已不脏，这里跳过」。
4. 接收端 `AccessibilityBridge.getOrCreateSemanticsNode` 按 id **复用**节点，`SemanticsNode.updateWith` 保存 `previousValue/previousFlags/previousActions` 等快照，`updateSemantics` 末尾只对**差量**发 `AccessibilityEvent`。

需要补充的是：**「每帧都会调用 `sendSemanticsUpdate`」是对的，但「每帧都会重建」是错的**。`flushSemantics` 每帧都跑（`RendererBinding.drawFrame` 的最后一步），但绝大多数帧在第一条早退就返回。

**Q3：事件从引擎进到框架，中间是否跨线程？**

**取决于平台的线程合并设置，默认不跨（同步），但代码路径是「能同步就同步、否则 PostTask」**。

- 平台侧：`AndroidTouchProcessor.onTouchEvent` 在 Android 主线程（平台线程）。
- `Shell::OnPlatformViewDispatchPointerDataPacket` 在 platform task runner 上，且断言 `FML_DCHECK(task_runners_.GetPlatformTaskRunner()->RunsTasksOnCurrentThread())`。
- 它构造 task 后判断：若**当前就在 UI task runner 上且没有存活的 Dart isolate**，直接 `task()` **同步执行**；否则 `task_runners_.GetUITaskRunner()->PostTask(task)` 跨线程。注释明确写「Dispatch the event synchronously if possible to reduce latency」。
- 而 Android 默认把 UI 线程合并进平台线程：`Settings.merged_platform_ui_thread` 的默认值是 `kEnabled`（[`engine/src/flutter/common/settings.h:403`](../../../flutter/engine/src/flutter/common/settings.h#L403)），`AndroidShellHolder` 据此把 `ui_runner = platform_runner`（[`engine/src/flutter/shell/platform/android/android_shell_holder.cc:143`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L143)）。于是 UI 与 platform 是同一个 runner，上面那个判断命中「同步」分支，**不跨线程**。
- 若用 `-Dmerged-platform-ui-thread=disabled` 启动，两个 runner 分离，就会 `PostTask` 到独立的 UI 线程 —— **跨线程**。`kMergeAfterLaunch` 模式则先分离、`Engine::Run` 里再 `MessageLoopTaskQueues::Merge`（[`engine/src/flutter/shell/common/engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283)）。
- 反方向（语义）：`Shell::OnEngineUpdateSemantics` 在 UI 线程，用 `RunNowOrPostTask` 投到 platform 线程，再由 `FlutterJNI`（`@UiThread` 注解）在同一（合并后）线程上调 Java。

---

## 4. 锚点表

> 行号均为本树 `grep -n` 实测（HEAD `b83ab5fcd42`）。表格共 138 条：Dart 框架侧 85 条（`packages/flutter/`）、dart:ui 侧 15 条（`engine/src/flutter/lib/ui/*.dart`）、C++ 引擎侧 27 条（`.cc`/`.h`）、Java 侧 11 条（`.java`）。加上 front-matter 的 2 条与正文内联的 9 条，全文被 `verify_anchors.py` 识别并按行校验的锚点共 149 条，全部通过。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `PlatformDispatcher.onPointerDataPacket` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465) | 输入入口：dart:ui 暴露给框架的原始包回调 |
| 2 | `PlatformDispatcher._dispatchPointerDataPacket` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L474) | 引擎调用的私有入口，在回调注册的 Zone 里 invoke |
| 3 | `PlatformDispatcher._unpackPointerDataPacket` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:488`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L488) | 36 字段/条解码成 `List<PointerData>` |
| 4 | `PointerDataPacket` | [`engine/src/flutter/lib/ui/pointer.dart:463`](../../../flutter/engine/src/flutter/lib/ui/pointer.dart#L463) | Dart 侧的包容器 |
| 5 | `_dispatchPointerDataPacket` | [`engine/src/flutter/lib/ui/hooks.dart:373`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L373) | C++ `Dart_GetField` 找到的顶层函数 |
| 6 | `PlatformDispatcher.updateSemantics` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982) | 语义树上报的 dart:ui 出口（非通道） |
| 7 | `PlatformDispatcher.setSemanticsTreeEnabled` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:758`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L758) | 开关语义树生成，`@Native` 到 C++ |
| 8 | `PlatformDispatcher._dispatchSemanticsAction` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:1474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L1474) | 无障碍动作反向回 Dart 的入口 |
| 9 | `PlatformDispatcher.sendPlatformMessage` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678) | 只承载语义**事件**与文本输入，不承载语义树 |
| 10 | `FlutterView.updateSemantics` | [`engine/src/flutter/lib/ui/window.dart:400`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L400) | 按 view 转发到 native |
| 11 | `SemanticsUpdateBuilder` | [`engine/src/flutter/lib/ui/semantics.dart:1818`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1818) | dart:ui 的 builder 接口 |
| 12 | `SemanticsUpdateBuilder.updateNode` | [`engine/src/flutter/lib/ui/semantics.dart:1957`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1957) | 每节点的字段序定义（与 Java 侧解码严格对应） |
| 13 | `_NativeSemanticsUpdateBuilder.updateNode` | [`engine/src/flutter/lib/ui/semantics.dart:2040`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L2040) | native 实现版本 |
| 14 | `SemanticsAction` | [`engine/src/flutter/lib/ui/semantics.dart:14`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L14) | 动作位枚举 |
| 15 | `SemanticsFlags` | [`engine/src/flutter/lib/ui/semantics.dart:1238`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1238) | Flag 位枚举，映射到 Java 的 `Flag` |
| 16 | `GestureBinding.initInstances` | [`packages/flutter/lib/src/gestures/binding.dart:278`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278) | 挂 `onPointerDataPacket` 与 `onHitTest` |
| 17 | `GestureBinding._handlePointerDataPacket` | [`packages/flutter/lib/src/gestures/binding.dart:302`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L302) | 展开成 PointerEvent 并入队 |
| 18 | `GestureBinding._flushPointerEventQueue` | [`packages/flutter/lib/src/gestures/binding.dart:347`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L347) | 同步 while 循环排空队列 |
| 19 | `GestureBinding.handlePointerEvent` | [`packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392) | 本篇入口锚点；重采样分支 |
| 20 | `GestureBinding._handlePointerEventImmediately` | [`packages/flutter/lib/src/gestures/binding.dart:407`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L407) | 决定是否重做命中测试的核心分支 |
| 21 | `GestureBinding.hitTestInView` | [`packages/flutter/lib/src/gestures/binding.dart:454`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L454) | 只 add 自己，作为 path 兜底 target |
| 22 | `GestureBinding.dispatchEvent` | [`packages/flutter/lib/src/gestures/binding.dart:477`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L477) | 沿 path 逐 entry 派发，逐 entry try/catch |
| 23 | `GestureBinding.handleEvent` | [`packages/flutter/lib/src/gestures/binding.dart:537`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L537) | path 末端：route + close/sweep |
| 24 | `GestureBinding._handleHitTest` | [`packages/flutter/lib/src/gestures/binding.dart:324`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L324) | 平台侧查 hit test（用于平台视图判定） |
| 25 | `PointerEventConverter.expand` | [`packages/flutter/lib/src/gestures/converter.dart:62`](../../../flutter/packages/flutter/lib/src/gestures/converter.dart#L62) | 物理像素 → 逻辑像素的唯一换算点 |
| 26 | `HitTestResult` | [`packages/flutter/lib/src/gestures/hit_test.dart:124`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L124) | path 与变换栈的容器 |
| 27 | `HitTestResult.add` | [`packages/flutter/lib/src/gestures/hit_test.dart:190`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L190) | path 增长的唯一入口 |
| 28 | `HitTestResult.path` | [`packages/flutter/lib/src/gestures/hit_test.dart:147`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L147) | 自最深到根的 target 序列 |
| 29 | `HitTestResult.pushTransform` | [`packages/flutter/lib/src/gestures/hit_test.dart:225`](../../../flutter/packages/flutter/lib/src/gestures/hit_test.dart#L225) | 变换栈，决定 entry.transform |
| 30 | `RenderBox.hitTest` | [`packages/flutter/lib/src/rendering/box.dart:2921`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2921) | 子优先 + 自身兜底的递归规则 |
| 31 | `RenderBox.hitTestChildren` | [`packages/flutter/lib/src/rendering/box.dart:2958`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2958) | 命中测试的短路点（children 或 self 之一成立即命中） |
| 32 | `RenderBox.hitTestSelf` | [`packages/flutter/lib/src/rendering/box.dart:2980`](../../../flutter/packages/flutter/lib/src/rendering/box.dart#L2980) | 默认 false，opaque 行为覆写 |
| 33 | `RenderProxyBoxWithHitTestBehavior.hitTest` | [`packages/flutter/lib/src/rendering/proxy_box.dart:197`](../../../flutter/packages/flutter/lib/src/rendering/proxy_box.dart#L197) | translucent 语义的实现处 |
| 34 | `RenderView.hitTest` | [`packages/flutter/lib/src/rendering/view.dart:313`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L313) | 无条件 add 自己并返回 true |
| 35 | `RendererBinding.hitTestInView` | [`packages/flutter/lib/src/rendering/binding.dart:734`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L734) | 按 viewId 找 RenderView 后递归 |
| 36 | `RendererBinding.drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) | flushSemantics 的调用点（帧末） |
| 37 | `RendererBinding.drawFrame flushSemantics` | [`packages/flutter/lib/src/rendering/binding.dart:709`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L709) | semantics 在 compositeFrame 之后 |
| 38 | `RenderObject` | [`packages/flutter/lib/src/rendering/object.dart:1990`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1990) | implements HitTestTarget，但不声明 hitTest |
| 39 | `hitTest` | [`packages/flutter/lib/src/rendering/object.dart:3966`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3966) | 只有注释掉的签名模板，需子类自定义 |
| 40 | `RenderObject.describeSemanticsConfiguration` | [`packages/flutter/lib/src/rendering/object.dart:3834`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3834) | 每个 RO 声明自己的语义属性 |
| 41 | `RenderObject.assembleSemanticsNode` | [`packages/flutter/lib/src/rendering/object.dart:3945`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3945) | 语义边界节点组装节点与子顺序 |
| 42 | `RenderObject.markNeedsSemanticsUpdate` | [`packages/flutter/lib/src/rendering/object.dart:3908`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L3908) | 语义侧标脏的唯一公开入口 |
| 43 | `PipelineOwner.flushSemantics` | [`packages/flutter/lib/src/rendering/object.dart:1453`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1453) | 帧末语义编译，递归子 owner |
| 44 | `PipelineOwner.semanticsOwner` | [`packages/flutter/lib/src/rendering/object.dart:1638`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1638) | 语义关闭时整个步骤跳过 |
| 45 | `GestureArenaEntry.resolve` | [`packages/flutter/lib/src/gestures/arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54) | 注意：属于 `GestureArenaEntry`，不是 Manager |
| 46 | `GestureArenaManager` | [`packages/flutter/lib/src/gestures/arena.dart:117`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L117) | 竞技场管理器，按 pointer id 建 arena |
| 47 | `GestureArenaManager.add` | [`packages/flutter/lib/src/gestures/arena.dart:121`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L121) | 入局，assert(isOpen) |
| 48 | `GestureArenaManager.close` | [`packages/flutter/lib/src/gestures/arena.dart:134`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L134) | down 后封闭，eagerWinner 立即判胜 |
| 49 | `GestureArenaManager.sweep` | [`packages/flutter/lib/src/gestures/arena.dart:157`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L157) | up 后裁决：first 赢、其余 reject |
| 50 | `GestureArenaManager._resolve` | [`packages/flutter/lib/src/gestures/arena.dart:226`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L226) | accept/reject 的真实分发点 |
| 51 | `GestureArenaManager._tryToResolveArena` | [`packages/flutter/lib/src/gestures/arena.dart:254`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L254) | 剩一个 / 空 / eagerWinner 三分支 |
| 52 | `GestureArenaManager._resolveInFavorOf` | [`packages/flutter/lib/src/gestures/arena.dart:281`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L281) | 先 reject 其他人，最后 accept 赢家 |
| 53 | `GestureArenaTeam` | [`packages/flutter/lib/src/gestures/team.dart:139`](../../../flutter/packages/flutter/lib/src/gestures/team.dart#L139) | 团队在 arena 只占一个席位 |
| 54 | `GestureRecognizer.addPointer` | [`packages/flutter/lib/src/gestures/recognizer.dart:247`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L247) | 检查 isPointerAllowed 后入局 |
| 55 | `OneSequenceGestureRecognizer._addPointerToArena` | [`packages/flutter/lib/src/gestures/recognizer.dart:517`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L517) | team 优先，否则全局 arena |
| 56 | `OneSequenceGestureRecognizer.startTrackingPointer` | [`packages/flutter/lib/src/gestures/recognizer.dart:536`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L536) | 同时注册 PointerRouter 与 arena |
| 57 | `PrimaryPointerGestureRecognizer.deadline` | [`packages/flutter/lib/src/gestures/recognizer.dart:642`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L642) | 无事件时改变状态的唯一机制 |
| 58 | `PrimaryPointerGestureRecognizer Timer` | [`packages/flutter/lib/src/gestures/recognizer.dart:708`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L708) | deadline 到期的 Timer 创建 |
| 59 | `PrimaryPointerGestureRecognizer.acceptGesture` | [`packages/flutter/lib/src/gestures/recognizer.dart:770`](../../../flutter/packages/flutter/lib/src/gestures/recognizer.dart#L770) | 停 Timer，防迟到回调 |
| 60 | `TapGestureRecognizer` | [`packages/flutter/lib/src/gestures/tap.dart:461`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L461) | 轻点识别器 |
| 61 | `kPressTimeout` | [`packages/flutter/lib/src/gestures/tap.dart:212`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L212) | `super(deadline: kPressTimeout)` 的所在 |
| 62 | `BaseTapGestureRecognizer.handlePrimaryPointer` | [`packages/flutter/lib/src/gestures/tap.dart:311`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L311) | up 时 `_checkUp`，cancel 时 reject |
| 63 | `TapGestureRecognizer.didExceedDeadline` | [`packages/flutter/lib/src/gestures/tap.dart:343`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L343) | 100ms 到只触发 onTapDown |
| 64 | `TapGestureRecognizer.acceptGesture` | [`packages/flutter/lib/src/gestures/tap.dart:348`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L348) | 赢后记 `_wonArenaForPrimaryPointer` |
| 65 | `TapGestureRecognizer._checkDown` | [`packages/flutter/lib/src/gestures/tap.dart:370`](../../../flutter/packages/flutter/lib/src/gestures/tap.dart#L370) | `_sentTapDown` 幂等保护 |
| 66 | `DragGestureRecognizer` | [`packages/flutter/lib/src/gestures/monodrag.dart:81`](../../../flutter/packages/flutter/lib/src/gestures/monodrag.dart#L81) | 单指拖动基类 |
| 67 | `DragGestureRecognizer.resolve(accepted)` | [`packages/flutter/lib/src/gestures/monodrag.dart:709`](../../../flutter/packages/flutter/lib/src/gestures/monodrag.dart#L709) | 越过 slop 立刻 accept |
| 68 | `ScaleGestureRecognizer` | [`packages/flutter/lib/src/gestures/scale.dart:345`](../../../flutter/packages/flutter/lib/src/gestures/scale.dart#L345) | 多指缩放/平移 |
| 69 | `ScaleGestureRecognizer.resolve(accepted)` | [`packages/flutter/lib/src/gestures/scale.dart:749`](../../../flutter/packages/flutter/lib/src/gestures/scale.dart#L749) | span/focal/scale 三判据 |
| 70 | `LongPressGestureRecognizer` | [`packages/flutter/lib/src/gestures/long_press.dart:262`](../../../flutter/packages/flutter/lib/src/gestures/long_press.dart#L262) | 长按识别器 |
| 71 | `LongPressGestureRecognizer.didExceedDeadline` | [`packages/flutter/lib/src/gestures/long_press.dart:641`](../../../flutter/packages/flutter/lib/src/gestures/long_press.dart#L641) | 500ms 到期直接 accept |
| 72 | `PointerRouter.route` | [`packages/flutter/lib/src/gestures/pointer_router.dart:124`](../../../flutter/packages/flutter/lib/src/gestures/pointer_router.dart#L124) | 按 pointer id 的独立通知通道 |
| 73 | `kPressTimeout` | [`packages/flutter/lib/src/gestures/constants.dart:14`](../../../flutter/packages/flutter/lib/src/gestures/constants.dart#L14) | tap 的 deadline，100ms |
| 74 | `kTouchSlop` | [`packages/flutter/lib/src/gestures/constants.dart:65`](../../../flutter/packages/flutter/lib/src/gestures/constants.dart#L65) | drag 的空间阈值，18 逻辑像素 |
| 75 | `RawGestureDetectorState._handlePointerDown` | [`packages/flutter/lib/src/widgets/gesture_detector.dart:1558`](../../../flutter/packages/flutter/lib/src/widgets/gesture_detector.dart#L1558) | 一个 detector 的全部 recognizer 入局 |
| 76 | `HardwareKeyboard` | [`packages/flutter/lib/src/services/hardware_keyboard.dart:411`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L411) | 全局按键状态单例 |
| 77 | `KeyEventManager` | [`packages/flutter/lib/src/services/hardware_keyboard.dart:949`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L949) | keyData/rawKeyData 双通道仲裁 |
| 78 | `KeyEventManager.handleKeyData` | [`packages/flutter/lib/src/services/hardware_keyboard.dart:1094`](../../../flutter/packages/flutter/lib/src/services/hardware_keyboard.dart#L1094) | 新通道入口，`_transitMode` 推断 |
| 79 | `FocusManager` | [`packages/flutter/lib/src/widgets/focus_manager.dart:1668`](../../../flutter/packages/flutter/lib/src/widgets/focus_manager.dart#L1668) | 焦点树与 `_primaryFocus` |
| 80 | `FocusManager.applyFocusChangesIfNeeded` | [`packages/flutter/lib/src/widgets/focus_manager.dart:2039`](../../../flutter/packages/flutter/lib/src/widgets/focus_manager.dart#L2039) | 焦点变更的微任务批处理 |
| 81 | `FocusTraversalPolicy` | [`packages/flutter/lib/src/widgets/focus_traversal.dart:185`](../../../flutter/packages/flutter/lib/src/widgets/focus_traversal.dart#L185) | 焦点遍历策略基类 |
| 82 | `ShortcutManager` | [`packages/flutter/lib/src/widgets/shortcuts.dart:824`](../../../flutter/packages/flutter/lib/src/widgets/shortcuts.dart#L824) | 按键 → Intent 的映射 |
| 83 | `ShortcutManager.handleKeypress` | [`packages/flutter/lib/src/widgets/shortcuts.dart:919`](../../../flutter/packages/flutter/lib/src/widgets/shortcuts.dart#L919) | 快捷键匹配入口 |
| 84 | `SemanticsNode` | [`packages/flutter/lib/src/semantics/semantics.dart:2893`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L2893) | 语义树节点 |
| 85 | `SemanticsNode._markDirty` | [`packages/flutter/lib/src/semantics/semantics.dart:3449`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L3449) | 增量更新的唯一标脏点 |
| 86 | `SemanticsNode._isDifferentFromCurrentSemanticAnnotation` | [`packages/flutter/lib/src/semantics/semantics.dart:3476`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L3476) | 逐字段 diff，只有真变才标脏 |
| 87 | `SemanticsOwner` | [`packages/flutter/lib/src/semantics/semantics.dart:5065`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5065) | 语义树 owner，持 `_nodes` 与 `_dirtyNodes` |
| 88 | `SemanticsOwner._dirtyNodes` | [`packages/flutter/lib/src/semantics/semantics.dart:5079`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5079) | 增量集合本体 |
| 89 | `SemanticsOwner.sendSemanticsUpdate` | [`packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105) | 本篇出口锚点 |
| 90 | `_dirtyNodes` | [`packages/flutter/lib/src/semantics/semantics.dart:5168`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5168) | `if (_dirtyNodes.isEmpty) return` —— 增量的第一道闸 |
| 91 | `SemanticsNode._addToUpdate` | [`packages/flutter/lib/src/semantics/semantics.dart:4258`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L4258) | 只对 dirty+attached 节点序列化 |
| 92 | `SemanticsOwner.sendSemanticsUpdate builder` | [`packages/flutter/lib/src/semantics/semantics.dart:5290`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5290) | 创建 builder 的位置 |
| 93 | `SemanticsOwner.performAction` | [`packages/flutter/lib/src/semantics/semantics.dart:5373`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5373) | 无障碍动作落到 handler |
| 94 | `SemanticsNode.sendEvent` | [`packages/flutter/lib/src/semantics/semantics.dart:4509`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L4509) | 语义**事件**走通道（区别于树） |
| 95 | `SemanticsBinding` | [`packages/flutter/lib/src/semantics/binding.dart:23`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L23) | 语义层与引擎的胶水 mixin |
| 96 | `SemanticsBinding.ensureSemantics` | [`packages/flutter/lib/src/semantics/binding.dart:144`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L144) | 句柄计数控制语义开关 |
| 97 | `SemanticsBinding.createSemanticsUpdateBuilder` | [`packages/flutter/lib/src/semantics/binding.dart:233`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L233) | builder 的工厂（可被测试替换） |
| 98 | `SemanticsBinding._handleSemanticsActionEvent` | [`packages/flutter/lib/src/semantics/binding.dart:171`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L171) | 动作解码与监听者广播 |
| 99 | `View._handleSemanticsUpdate` | [`packages/flutter/lib/src/widgets/view.dart:513`](../../../flutter/packages/flutter/lib/src/widgets/view.dart#L513) | 语义更新落到具体 FlutterView |
| 100 | `SystemChannels.accessibility` | [`packages/flutter/lib/src/services/system_channels.dart:413`](../../../flutter/packages/flutter/lib/src/services/system_channels.dart#L413) | `flutter/accessibility` 通道，只走语义事件 |
| 101 | `PlatformConfiguration::DispatchPointerDataPacket` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:385`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L385) | C++ → Dart 的 Dart_Invoke 点 |
| 102 | `_dispatchPointerDataPacket` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:79`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L79) | `Dart_GetField` 取的顶层函数名 |
| 103 | `PlatformConfiguration::HitTest` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:405`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L405) | 平台侧查命中结果（平台视图转发用） |
| 104 | `PlatformConfigurationNativeApi::UpdateSemantics` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720) | 语义树进 C++ 的 native 入口 |
| 105 | `PointerDataPacketConverter` | [`engine/src/flutter/lib/ui/window/pointer_data_packet_converter.h:77`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.h#L77) | 事件序列规范化的类声明 |
| 106 | `PointerDataPacketConverter::Convert` | [`engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L19) | 逐条转换 + 合成补全 |
| 107 | `kPointerDataFieldCount` | [`engine/src/flutter/lib/ui/window/pointer_data.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data.cc#L19) | 每条 36 字段，与 Dart 侧必须一致 |
| 108 | `SemanticsUpdate` | [`engine/src/flutter/lib/ui/semantics/semantics_update.h:14`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update.h#L14) | native 侧语义更新对象，持有 nodes/actions |
| 109 | `SemanticsNode` | [`engine/src/flutter/lib/ui/semantics/semantics_node.h:126`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_node.h#L126) | C++ 侧节点，含 traversal/hitTest 两份子序 |
| 110 | `SemanticsUpdateBuilder::updateNode` | [`engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc:33`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L33) | builder 的 C++ 实现 |
| 111 | `SemanticsUpdateBuilder::build` | [`engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc:160`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L160) | 产出 `SemanticsUpdate` 句柄 |
| 112 | `RuntimeController::DispatchPointerDataPacket` | [`engine/src/flutter/runtime/runtime_controller.cc:362`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L362) | 转换器在此被调用 |
| 113 | `RuntimeController::UpdateSemantics` | [`engine/src/flutter/runtime/runtime_controller.cc:451`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L451) | `takeNodes()/takeActions()` 拆成纯数据 |
| 114 | `Engine::DispatchPointerDataPacket` | [`engine/src/flutter/shell/common/engine.cc:468`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L468) | UI 线程入口，末尾 FlushMicrotaskQueue |
| 115 | `Engine::UpdateSemantics` | [`engine/src/flutter/shell/common/engine.cc:537`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L537) | 转给 Shell delegate |
| 116 | `Merge` | [`engine/src/flutter/shell/common/engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283) | `kMergeAfterLaunch` 模式下合并 UI/平台队列 |
| 117 | `Shell::OnPlatformViewDispatchPointerDataPacket` | [`engine/src/flutter/shell/common/shell.cc:1301`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1301) | 断言平台线程，能同步就同步 |
| 118 | `Shell::OnEngineUpdateSemantics` | [`engine/src/flutter/shell/common/shell.cc:1586`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1586) | 断言 UI 线程，RunNowOrPostTask 到平台线程 |
| 119 | `merged_platform_ui_thread` | [`engine/src/flutter/shell/common/shell.cc:683`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L683) | `kMergeAfterLaunch` 的 Unmerge 分支 |
| 120 | `PlatformView::DispatchPointerDataPacket` | [`engine/src/flutter/shell/common/platform_view.cc:33`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L33) | 纯虚转发到 delegate |
| 121 | `PlatformView::UpdateSemantics` | [`engine/src/flutter/shell/common/platform_view.cc:130`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L130) | 默认空实现，各平台覆写 |
| 122 | `AccessibilityBridge` | [`engine/src/flutter/shell/platform/common/accessibility_bridge.h:40`](../../../flutter/engine/src/flutter/shell/platform/common/accessibility_bridge.h#L40) | 跨平台无障碍桥基类（非 Android 用） |
| 123 | `AccessibilityBridge::ConvertFlutterUpdate` | [`engine/src/flutter/shell/platform/common/accessibility_bridge.cc:283`](../../../flutter/engine/src/flutter/shell/platform/common/accessibility_bridge.cc#L283) | 公共桥的语义 → AXNodeData 转换 |
| 124 | `AndroidTouchProcessor.onTouchEvent` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java:149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L149) | MotionEvent → 字节缓冲的编码点 |
| 125 | `onTouchEvent` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java:161`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L161) | 多指 + 矩阵变换重载 |
| 126 | `FlutterJNI.dispatchPointerDataPacket` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:798`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L798) | Java → native 的输入入口 |
| 127 | `DispatchPointerDataPacket` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:517`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L517) | `GetDirectBufferAddress` 零拷贝构造包 |
| 128 | `PlatformViewAndroid::UpdateSemantics` | [`engine/src/flutter/shell/platform/android/platform_view_android.cc:353`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L353) | 转给 Android delegate |
| 129 | `PlatformViewAndroidDelegate::UpdateSemantics` | [`engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc:158`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc#L158) | 序列化成 ByteBuffer + 字符串表的点 |
| 130 | `FlutterViewUpdateSemantics` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1489`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1489) | `NewDirectByteBuffer` 后 CallVoidMethod |
| 131 | `FlutterJNI.updateSemantics` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:847`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L847) | `@UiThread`，转到 accessibilityDelegate |
| 132 | `AccessibilityBridge` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:80`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L80) | extends AccessibilityNodeProvider |
| 133 | `AccessibilityBridge.updateSemantics` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1533`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1533) | 解码进 flutterSemanticsTree 并发差量事件 |
| 134 | `AccessibilityBridge.createAccessibilityNodeInfo` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:781`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L781) | SemanticsNode → AccessibilityNodeInfo 的转换点 |
| 135 | `AccessibilityBridge setBoundsInScreen` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:872`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L872) | 全局 rect 写进节点信息 |
| 136 | `updateWith` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:2470`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L2470) | 按固定字段序解码，与 Dart updateNode 严格对应 |
| 137 | `AccessibilityBridge.performAction` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:948`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L948) | Android 动作 → SemanticsAction 的反向点 |
| 138 | `getOrCreateSemanticsNode` | [`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1370`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1370) | 按 id 复用节点，端到端增量的接收端 |

---

## 5. Dart ↔ C++ 边界

本篇有**两条**边界，方向相反，机制完全不同：输入是「C++ 主动 `Dart_Invoke`」，语义是「Dart 主动 `@Native` 调 C++」。

### 5.1 边界①：输入 —— C++ 产生 `PointerDataPacket` → Dart `onPointerDataPacket`

**C++ 侧打包点**（自下而上）：

```
AndroidTouchProcessor.onTouchEvent                 Java，主线程，写 ByteBuffer
  → FlutterJNI.dispatchPointerDataPacket           Java:798
  → DispatchPointerDataPacket (JNI)                platform_view_android_jni_impl.cc:517
      └ GetDirectBufferAddress → make_unique<PointerDataPacket>
  → PlatformView::DispatchPointerDataPacket        platform_view.cc:33
  → Shell::OnPlatformViewDispatchPointerDataPacket shell.cc:1301
      └ 断言 platform runner；能同步则同步，否则 PostTask(UI runner)
  → Engine::DispatchPointerDataPacket              engine.cc:468
  → RuntimeController::DispatchPointerDataPacket   runtime_controller.cc:362
      └ PointerDataPacketConverter::Convert        converter.cc:19（可能合成事件）
  → PlatformConfiguration::DispatchPointerDataPacket  platform_configuration.cc:385
      └ DartByteData::Create(buffer) + Dart_Invoke("_dispatchPointerDataPacket")
  ─────────────── 跨界 ───────────────
  → hooks.dart _dispatchPointerDataPacket          hooks.dart:373
  → PlatformDispatcher._dispatchPointerDataPacket  platform_dispatcher.dart:474
      └ _unpackPointerDataPacket                   platform_dispatcher.dart:488
  → PlatformDispatcher.onPointerDataPacket         platform_dispatcher.dart:465   ★ Dart 侧锚点
  → GestureBinding._handlePointerDataPacket        binding.dart:302
```

**两侧成对锚点**

| 方向 | C++ 侧 | Dart 侧 |
|---|---|---|
| 命名契约 | `_dispatchPointerDataPacket`，`Dart_GetField` 取得（[`engine/src/flutter/lib/ui/window/platform_configuration.cc:79`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L79)） | 同名顶层函数（[`engine/src/flutter/lib/ui/hooks.dart:373`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L373)） |
| 数据格式 | `kPointerDataFieldCount`（[`engine/src/flutter/lib/ui/window/pointer_data.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data.cc#L19)，值 36） | `_kPointerDataFieldCount = 36`，见 [`_unpackPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:488`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L488) |
| 投递 | [`PlatformConfiguration::DispatchPointerDataPacket @ engine/src/flutter/lib/ui/window/platform_configuration.cc:385`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L385) | [`PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465) |
| 规范化 | [`PointerDataPacketConverter::Convert @ engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc:19`](../../../flutter/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L19) | [`PointerEventConverter.expand @ packages/flutter/lib/src/gestures/converter.dart:62`](../../../flutter/packages/flutter/lib/src/gestures/converter.dart#L62) |

> **注意两处「converter」不是同一个东西**：C++ 的 `PointerDataPacketConverter` 做的是**事件序列补全**（状态机、合成事件），坐标不动；Dart 的 `PointerEventConverter` 做的是**物理像素 → 逻辑像素**的换算与 `PointerData` → `PointerEvent` 的类型化。二者串联，缺一不可。

### 5.2 边界②：语义 —— Dart `updateSemantics` → C++ `UpdateSemantics` → Java `AccessibilityBridge`

**严格链路**（**不走 `sendPlatformMessage`**）：

```
SemanticsOwner.sendSemanticsUpdate                semantics.dart:5105
  → onSemanticsUpdate(builder.build())
  → FlutterView.updateSemantics                    window.dart:400
  → PlatformDispatcher.updateSemantics             platform_dispatcher.dart:982   ★ Dart 侧锚点
  → @Native PlatformConfigurationNativeApi::UpdateSemantics
                                                   platform_configuration.cc:720  ★ C++ 侧锚点
  → RuntimeController::UpdateSemantics             runtime_controller.cc:451
      └ update->takeNodes() / takeActions()
  → Engine::UpdateSemantics                        engine.cc:537
  → Shell::OnEngineUpdateSemantics                 shell.cc:1586（UI 线程 → 平台线程）
  → PlatformView::UpdateSemantics                  platform_view.cc:130
  → PlatformViewAndroid::UpdateSemantics           platform_view_android.cc:353
  → PlatformViewAndroidDelegate::UpdateSemantics   platform_view_android_delegate.cc:158
      └ 序列化：定长字节 + strings[] + stringAttributeArgs[]
  → FlutterViewUpdateSemantics (JNI)               platform_view_android_jni_impl.cc:1489
  ─────────────── 跨界 ───────────────
  → FlutterJNI.updateSemantics                     FlutterJNI.java:847
  → AccessibilityBridge.updateSemantics            AccessibilityBridge.java:1533 ★ Java 侧锚点
  → SemanticsNode.updateWith (Java)                AccessibilityBridge.java:2470
      系统查询时：createAccessibilityNodeInfo      AccessibilityBridge.java:781
                  → AccessibilityNodeInfo（setBoundsInScreen @ :872）
```

**两侧成对锚点**

| 契约 | Dart 侧 | C++ 侧 | Java 侧 |
|---|---|---|---|
| 入参构造 | `SemanticsUpdateBuilder`（[`engine/src/flutter/lib/ui/semantics.dart:1818`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1818)） | `SemanticsUpdateBuilder`（`engine/src/flutter/lib/ui/semantics/semantics_update_builder.h`） | — |
| 每节点字段 | `updateNode`（[`engine/src/flutter/lib/ui/semantics.dart:1957`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1957)） | `SemanticsUpdateBuilder::updateNode`（[`engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc:33`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L33)） | `SemanticsNode.updateWith`（[`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:2470`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L2470)） |
| 产出 | `builder.build()` | `SemanticsUpdateBuilder::build`（[`engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc:160`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L160)） | — |
| 投递 | `updateSemantics`（[`engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)） | `PlatformConfigurationNativeApi::UpdateSemantics`（[`engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)） | `updateSemantics`（[`engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1533`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1533)） |

**三方字节布局的一致性风险**：`updateNode` 的字段序在 Dart（[`engine/src/flutter/lib/ui/semantics.dart:1957`](../../../flutter/engine/src/flutter/lib/ui/semantics.dart#L1957) 起的命名参数）、C++（[`semantics_update_builder.cc:33`](../../../flutter/engine/src/flutter/lib/ui/semantics/semantics_update_builder.cc#L33)）、Java（[`AccessibilityBridge.java:2470`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L2470) 起的顺序 `getLong/getInt/...`）三处**各写一遍**，只靠注释声明「decode logic must be kept in sync」。本树没有跨语言断言，这是最脆弱的一处契约（见 open_questions）。

**语义事件与语义树的分工**（本树实测纠正）：语义**树**走上面这条 `@Native` 直通；语义**事件**（[`SemanticsNode.sendEvent @ packages/flutter/lib/src/semantics/semantics.dart:4509`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L4509)）走 `SystemChannels.accessibility`（通道名 `flutter/accessibility`，[`packages/flutter/lib/src/services/system_channels.dart:413`](../../../flutter/packages/flutter/lib/src/services/system_channels.dart#L413)）→ [`PlatformDispatcher.sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)。把两者混为一谈会得出「语义走通道」的错误结论。

---

## 6. 与其他流程的衔接

只用三个冻结 `anchor_id`，from/to 均带实测行号。

### 6.1 `H-FRAME-TO-INPUT`（FLOW-05 → FLOW-07，方向 in）

- **from**：FLOW-05 的帧回调在 `persistentCallbacks` 阶段结束；`RendererBinding.drawFrame` 在同一帧内依次 `flushLayout` → `flushCompositingBits` → `flushPaint` → `compositeFrame` → `flushSemantics`（[`packages/flutter/lib/src/rendering/binding.dart:709`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L709)），**语义就在这一帧的末尾发出**，而指针事件则在 vsync 之间的任意时刻由平台线程灌入 `_pendingPointerEvents` 队列，二者只在「同一帧内谁先谁后」这一点上交错。
- **to**：[`void GestureBinding.handlePointerEvent @ packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392)
- **本篇用到的延伸**：事件队列的排空在 [`GestureBinding._flushPointerEventQueue @ packages/flutter/lib/src/gestures/binding.dart:347`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L347)；`locked` 闸门对应的解锁回调是 [`GestureBinding.unlocked @ packages/flutter/lib/src/gestures/binding.dart:295`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L295)。

### 6.2 `H-PLATFORM-TO-INPUT`（FLOW-11 → FLOW-07，方向 in）

- **from**：平台侧触摸**不走**平台通道，由 [`AndroidTouchProcessor.onTouchEvent @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java:149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L149) 编码成字节缓冲，经 [`DispatchPointerDataPacket @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:517`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L517) → [`PlatformView::DispatchPointerDataPacket @ engine/src/flutter/shell/common/platform_view.cc:33`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L33) → [`Shell::OnPlatformViewDispatchPointerDataPacket @ engine/src/flutter/shell/common/shell.cc:1301`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1301) → [`Engine::DispatchPointerDataPacket @ engine/src/flutter/shell/common/engine.cc:468`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L468) → [`RuntimeController::DispatchPointerDataPacket @ engine/src/flutter/runtime/runtime_controller.cc:362`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L362)（内含转换器）→ [`PlatformConfiguration::DispatchPointerDataPacket @ engine/src/flutter/lib/ui/window/platform_configuration.cc:385`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L385) 送入 dart:ui。
- **to**：[`PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465)
- **说明**：这是一条与平台通道并行的独立通路 —— 通道传「方法调用」，输入传「原始事件」。两者的共同点只有「都从平台线程发起」；不同点是输入**默认不跨线程**（UI 线程合并进平台线程），而通道消息有 `route_messages_through_platform_thread_` 的窗口期逻辑（见 FLOW-11）。

### 6.3 `H-INPUT-TO-PLATFORM`（FLOW-07 → FLOW-11，方向 in / 对 FLOW-11 是 in）

- **from**：[`SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)
- **to**：[`PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)
- **实际链路**：语义树更新经 `@Native` 的 [`PlatformConfigurationNativeApi::UpdateSemantics @ engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720) **直接进 C++**，随后在 C++ 内部由 [`Shell::OnEngineUpdateSemantics @ engine/src/flutter/shell/common/shell.cc:1586`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1586) 投到平台线程，最终由 [`PlatformViewAndroidDelegate::UpdateSemantics @ engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc:158`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_delegate/platform_view_android_delegate.cc#L158) 序列化、[`FlutterViewUpdateSemantics @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1489`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1489) 过 JNI，落到 [`AccessibilityBridge.updateSemantics @ engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java:1533`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/view/AccessibilityBridge.java#L1533)。
- **与 FLOW-11 文档的差异（需对齐）**：FLOW-11 把本 anchor 的 `to` 写成 [`PlatformDispatcher.sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)，同时在同一节的「实际链路」里承认树走 `UpdateSemantics`。**本篇按后者写**（`updateSemantics` 才是树的出口，`:678` 只承载语义**事件**与文本输入）。建议后续把这一条拆成 `H-INPUT-TO-PLATFORM-TREE` 与 `H-INPUT-TO-PLATFORM-EVENT` 两个 anchor_id。

---

## 7. open_questions

1. **`sweep` 的可靠性边界**：`GestureBinding.handleEvent` 作为 path 里的一个 entry，靠 `dispatchEvent` 的 per-entry `try/catch` 包裹。若它前面的某个 target 抛异常被捕获，`handleEvent` 仍会执行，但若 `GestureBinding` 自己的 `pointerRouter.route` 抛了（route 内部对每个 route 单独 try/catch，所以大概率不会），`close`/`sweep` 就会被跳过，导致 arena 永不裁决。有没有兜底？代码未见。
2. **`members.first` 的顺序即胜负**：`sweep` 的兜底规则是「首个成员赢」，而成员顺序来自 `_recognizers!.values` 的插入顺序。但 tap（100ms deadline）与 longPress（500ms deadline）是**靠 Timer 抢胜负**，不是靠顺序；两者交叉时（例如按下 120ms 后抬起），谁赢取决于 `acceptGesture` 与 `sweep` 的先后，而不是成员序。这个语义组合没有文档化。
3. **`scheduleMicrotask(_resolveByDefault)` 与 `sweep` 的竞态**：`_tryToResolveArena` 在「只剩一个成员」时用微任务延迟判胜，而 `sweep` 是同步的。若 up 事件恰好在微任务之前到达，两条路径都会尝试裁决，靠 `_arenas.containsKey(pointer)` 兜底。这个竞态是否会漏掉 `acceptGesture`（例如微任务先执行、随后 sweep 发现 arena 已删而 no-op）缺少测试说明。
4. **`sendSemanticsUpdate` 的 while 循环终止性**：循环体内 `node.parent!._markDirty()` 会往 `_dirtyNodes` 里加节点（注释明确承认），循环只靠「depth 排序后不再产生更深的脏节点」这一不变量终止。代码没有断言每轮的 max depth 单调递减，理论上存在不终止风险。
5. **release 模式下不可见语义节点不再报错**：`sendSemanticsUpdate` 开头的 `assert(() { ... throw FlutterError ... }())` 会遍历全树检测 `rect.isEmpty` 的不可见节点。这段在 release 模式被整体编译掉，意味着 release 下不可见节点会被静默上报给无障碍服务。是否有意取舍？
6. **`PlatformDispatcher.updateSemantics` 的 `_implicitViewId!`**：`void updateSemantics(SemanticsUpdate update) => _updateSemantics(_implicitViewId!, ...)`（[`engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)）。多视图场景下非 implicit view 的语义更新必须走 `FlutterView.updateSemantics`（[`engine/src/flutter/lib/ui/window.dart:400`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L400)），但 `SemanticsOwner` 的 `onSemanticsUpdate` 由哪个 view 的 `PipelineOwner` 持有，取决于 `WidgetsBinding` 的装配。`SemanticsBinding` 只有一个，`View` 有多个，谁的语义树能上报到平台没有明确文档。
7. **三方字节布局的一致性**：`_addToUpdate`（Dart）、`SemanticsUpdateBuilder::updateNode`（C++）、`AccessibilityBridge.SemanticsNode.updateWith`（Java）三处各写一遍字段序，仅靠注释「must be kept in sync」。本树没有跨语言的一致性测试（Java 侧的 `updateWith` 长度 3016 行文件里也没有对 buffer 剩余长度的防御）。这是最容易在版本升级时静默错位的一处契约。
8. **`_hitTests` 的泄漏**：`_handlePointerEventImmediately` 只在 up/cancel/panZoomEnd 时 `_hitTests.remove(pointer)`。若指针在 down 之后被系统丢弃（Android 的 `ACTION_CANCEL` 未送达、或 `PointerEventConverter.expand` 因 view 消失返回 null 丢事件），这条记录永不清理，只有 `resetGestureBinding`（测试用）能清。长期运行下是否会随 pointer id 复用而累积？
9. **`H-INPUT-TO-PLATFORM` 的 anchor_id 语义过载**：同一个 id 在 FLOW-11 里指 `sendPlatformMessage`（语义事件/文本输入），在本篇指 `updateSemantics`（语义树）。虽然 FLOW-11 的正文已澄清，但 front-matter 的 `to` 字段仍是旧的，机械校验会认为两个文档不一致。建议拆分或修正 FLOW-11 的 `to`。
10. **语义 rect 与 hit test 的耦合**：语义节点的 `rect` 来自布局 + layer 变换（`flushSemantics` 在 `compositeFrame` 之后正是为此）。但 `createAccessibilityNodeInfo` 用 `getGlobalRect` 算 `boundsInScreen`，若某帧语义更新发生在 layer 变换改变之后、而 `compositeFrame` 之前（例如 `flushSemantics` 被别处直接调用，如 `PipelineOwner` 树中的子 owner），rect 是否可能落后一帧？`flushSemantics` 的调用顺序注释只说明「在帧末」，未约束非帧路径。
