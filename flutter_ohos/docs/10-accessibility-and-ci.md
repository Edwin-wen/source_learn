---
doc_id: FLOW-10
title: 无障碍语义树与测试/CI 体系：从 SemanticsNode 到 ArkUI，以及这个仓库如何自证
owner: flow-a11y-test
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "语义入队与线程边界：PlatformViewOHOS::UpdateSemantics / semantics_queue_ / NotifyCreate 中的 drain 循环"
  - "SemanticsBridge 方法族：树更新、焦点、事件回传、搜索"
  - "SemanticsNodeExtend 与 SemanticsTree 对上游 Flutter SemanticsNode 的适配（坐标、bounds、action 映射、增量 diff）"
  - "ArkUI 无障碍 provider 的获取与回调注册（含 API>=15 多实例路径）"
  - "ArkTS 侧 AccessibilityChannel 与 FlutterView 的无障碍开关；C++ 直连 vs 过 ArkTS 的判定"
  - "C++ 单测（flutter_ohos_unittests / flutter_ohos_app_test）与其 BUILD.gn 构建"
  - "ArkTS 单测（ohosTest、OpenHarmonyTestRunner、FlutterRenderAbility）"
  - "ci/ 根脚本、ci/scripts/ 编排器、.ci_ohos.yaml 阶段序列"
  - "dev/integration_tests、dev/benchmarks、examples 下 ohos 工程清单与 CI 关系"
scope_out:
  - "上游 flutter_test 框架本身（hypium 之外的测试基础设施）"
  - "LUCI / Cocoon 平台配置内部（.ci.yaml 只做关系判定）"
  - "ArkUI 无障碍系统接口内部实现（头文件不在本树）"
  - "手势识别与语义生成（框架层 Flutter semantics 树的构建）"
entry_anchor: "PlatformViewOHOS::UpdateSemantics @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:455"
exit_anchor:  "python3 \"$RUNNER\" \"$STAGE\" @ ci/ohos_ci_runner.sh:151"
handoff:
  - peer: FLOW-06
    direction: in
    anchor_id: "H-RENDER-TO-TEXTURE"
    from: "FLOW-06 交付：XComponent 的 OHNativeWindow 已交给 PlatformViewOHOS::NotifyCreate 并建好 GPUSurface，渲染后端就绪"
    to:   "OHOSExternalTextureGL @ engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25"
unverifiable:
  - "<arkui/native_interface_accessibility.h> 不在本树，ArkUI_AccessibilityProvider / ArkUI_AccessibilityElementInfo / ArkUI_AccessibleAction / ArkUI_AccessibilityProviderCallbacksWithInstance 的真实字段布局与语义无法核对，只能从调用点与单测桩反推"
  - "<native_image/native_image.h> 不在本树，OH_NativeImage_* 的 wrapped 符号签名无法核对"
  - "engine/src/flutter/skia 无源码，SkM44 / SkRect 的运算符语义（absoluteTransform * points、rect != node.rect）依据上游 Flutter 惯例推断"
  - "engine/src/flutter/third_party/dart 不存在，无法确认 SemanticsNodeUpdates 的 map 容器在 UI 线程侧的生成细节"
  - "本树是部分树：engine/ohos 实测是一个 337 字节的 bash 脚本（`python3 ./src/flutter/attachment/scripts/ohos.py $@`）而非目录，engine/src/flutter/skia 与 third_party/dart 无源码；无引擎 out/、无 bin/cache、无鸿蒙 SDK，任何测试均无法运行，所有「测试通过」类结论均为静态推断"
  - "OHOS_API_VERSION 由 OH_GetSdkApiVersion() 运行时取得（ohos_xcomponent_adapter.cpp:23），本机无法得知实际取值，API>=15 分支是否命中不可验证"
  - "ArkUI 无障碍服务（AccessibilityKit）在真机上的回调节奏、线程模型、以及是否允许 provider 回调重入，均不在源码范围内"
open_questions:
  - "semantics_queue_ 只在 PlatformViewOHOS::NotifyCreate 里 drain；若 provider_ohos_ 在两次 NotifyCreate 之间才被设置，队列里的语义不会被消费，仅打印 WARNING。这是刻意设计还是缺口？"
  - "semantics_queue_ 存的是 pair<SemanticsNodeUpdates, CustomAccessibilityActionUpdates>，但 drain 循环只用 semantics.first，CustomAccessibilityActionUpdates 从未被消费——自定义无障碍动作在 OHOS 侧是否根本没有实现？"
  - "platform_view_ohos_unittests.cpp:2064 的 TEST 名为 UpdateSemanticsDrainsQueueWhenProviderSet，但实测用例体只断言了初始队列为空，并未验证「设置 provider 后 drain」；用例名与断言不符，是否应从测试名反推行为？"
  - "FillElementInfoWithRect 直接把 Flutter 的 absoluteRect（物理像素）写入 SetScreenRect，没有乘 GetScreenToPlatformViewLayoutScale()（该换算只在 ohos_touch_processor.cpp:63 使用）。自定义 DPI 下无障碍焦点框与触摸点是否会错位？"
  - "OHOSActionsUpdate 把 kIncrease 映射为 ACTION_TYPE_SCROLL_FORWARD、kDecrease 映射为 SCROLL_BACKWARD（ohos_semantics_node.cpp:308-319），而四个 moveCursor* 动作被合并成一个 SET_CURSOR_POSITION（源码注释 '@todo we don't support this'）——这是 ArkUI 动作枚举不够用还是未实现？"
  - "AccessibilityChannel 的 onOhosAccessibilityEnabled / onOhosAccessibilityFeatures / setAccessibilityMessageHandler / dispatchSemanticsAction 在 main/ets 下 grep 不到任何调用点，是否属于历史遗留（Android 语义照搬）？"
  - "契约 §FLOW-10 称 'flutter/src/ohosTest/ets/test/ 合计 27328 行'，实测 ets/test 为 27005 行，27328 是整个 ohosTest/（含 testability 189 行 + resources）；契约数字的统计口径需澄清"
  - "契约称 ci/scripts/ 有 46 个 .sh/.py，实测顶层 37 个（33 sh + 4 py）、递归 66 个（+mac_arm64/mac_x86/windows 各 6、arkts_linter 11）；46 的口径未知"
  - "冻结的 handoff 表里没有任何无障碍专属 anchor_id，H-RENDER-TO-TEXTURE 的正式方向是 06→09。本文按子任务要求引用它表示「渲染就绪是无障碍可用的前提」，但语义上并不严谨，建议总控补一个 H-RENDER-TO-A11Y"
  - "runIf 只在设了 PR_URL 时生效（runner.py:312-313），而 .ci_ohos.yaml 里唯一的 runIf 是 clang-tidy；日构建下 clang-tidy 对全仓库 C/C++ 跑一遍，成本是否可接受？"
  - "Skip unittests step 用 replace_in_file.sh 就地改写 testing.gni:18 的 enable_unittests=false（.ci_ohos.yaml:181-185），是改源码而非传 GN 参数；该 step 失败或顺序变化会让上游 15 万行单测重新被编进来，健壮性如何保证？"
  - "flutter_ohos_app_test（BUILD.gn:358）与 flutter_ohos_unittests（:199）几乎是同一份 sources 的两遍编译（executable vs shared_library -shared -fPIC），且 ohos.py:206-208 在 --coverage 时同时构建两者；能否合并以省一半构建时间？"
---

# 无障碍语义树与测试/CI 体系

> 上半场：Flutter 的语义树怎么变成 ArkUI 能读的无障碍节点，焦点与事件怎么原路返回。
> 下半场：这套宿主层契约靠 25083 行 C++ 单测 + 27005 行 ArkTS 单测 + 11 个 CI 阶段自证，以及为什么 `ci/test.sh` 其实不在这条链上。

## 1. 一句话总览

Dart 侧产生的 `SemanticsNodeUpdates` 在 platform 线程进入 `PlatformViewOHOS::UpdateSemantics`，被 `SemanticsTree` 增量 diff 成 `SemanticsNodeExtend` 树并逐字段写入 ArkUI 的 `ArkUI_AccessibilityElementInfo`；ArkUI 通过 7 个 C 回调（API≥15 起带 `instanceId`）反向查询与执行动作——**整条树/查询链路是 C++ 直连 ArkUI，ArkTS 只负责开关与 Dart 事件的转发**；这套契约由 35 个 `*_unittests.cpp` 驱动一个 `flutter_ohos_unittests` 可执行文件来锁死，CI 则由 `ci/ohos_ci_runner.sh` → `ci/scripts/runner.py` 读 `.ci_ohos.yaml` 编排 11 个阶段共 55 个 step。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant UI as Dart UI Thread (dart)
    participant Sh as Shell::OnEngineUpdateSemantics (cpp)
    participant PV as PlatformViewOHOS::UpdateSemantics (cpp)
    participant Q as semantics_queue_ (cpp)
    participant SB as SemanticsBridge (cpp)
    participant ST as SemanticsTree (cpp)
    participant SN as SemanticsNodeExtend (cpp)
    participant XC as XComponentBase (cpp)
    participant AX as ArkUI Accessibility (native)
    participant NC as PlatformViewOHOSNapi (cpp)
    participant NA as FlutterNapi (ets)
    participant FV as FlutterView (ets)
    participant AC as AccessibilityChannel (ets)

    UI->>Sh: OnEngineUpdateSemantics(view_id, update, actions)
    Note over Sh: FML_DCHECK RunsTasksOnCurrentThread()<br/>UITaskRunner
    Sh->>PV: RunNowOrPostTask(platform_runner, UpdateSemantics)
    alt bridge_->provider_ohos_ == nullptr
        PV->>Q: push(pair(update, actions))
        PV-->>Sh: return（不建树）
    else provider 已就绪
        PV->>SB: lock(bridge_mutex_) + UpdateNodeTree(update)
        SB->>ST: UpdateWithNodes(nodes)
        ST->>SN: UpdateWithNode + UpdateSelfRecursively
        SN->>SN: FillElementInfoWith*（8 个分片）
        ST-->>SB: updatedNodes
        SB->>AX: OH_ArkUI_SendAccessibilityAsyncEvent(SCROLLED / SELECTED)
        SB->>SB: UpdateFocusedNode()
        SB->>AX: PAGE_CONTENT_UPDATE / FOCUS_NODE_UPDATE / REQUEST_ACCESSIBILITY_FOCUS
    end

    Note over XC,AX: 首次上屏：XComponentBase::OnSurfaceCreated
    XC->>AX: OH_NativeXComponent_GetNativeAccessibilityProvider
    XC->>AX: OH_ArkUI_AccessibilityProviderRegisterCallback(WithInstance)
    XC->>PV: shellholder->SetAccessibilityProvider(provider)
    PV->>Q: NotifyCreate 中 while(!empty()) drain → UpdateNodeTree

    AX->>XC: findAccessibilityNodeInfosById / ByText / focused / nextFocus
    XC->>ST: FillNodesWithSearch / FillNodesWithSearchText / FindFocusNode / FindNextFocusNode
    AX->>XC: executeAccessibilityAction / clearFocusedFocusAccessibilityNode
    XC->>PV: OHOSShellHolder::ExecuteAction → RunNowOrPostTask(platform)
    PV->>UI: DispatchSemanticsAction(kImplicitViewId, id, action, args)

    FV->>NA: accessibility.on('accessibilityStateChange')
    NA->>NC: nativeAccessibilityStateChange(holder, state)
    NC->>PV: OnAccessibilityStateChange → SetSemanticsEnabled(true)
    AC->>NA: DefaultHandler.onTap/announce/onLongPress/onTooltip
    NA->>NC: nativeAccessibilityOnTap / Announce / OnLongPress / OnTooltip
    NC->>PV: AccessibilityOnTap → bridge_->OnTap → SendSemanticsEvent(CLICKED)
```

## 3. 分阶段正文

### 3.1 语义产生与入队：`semantics_queue_` 到底在挡什么

**做什么**：`PlatformViewOHOS::UpdateSemantics`（[`platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455)）是 `PlatformView` 的虚函数重载，参数是 `view_id` / `SemanticsNodeUpdates` / `CustomAccessibilityActionUpdates`。它只做两件事：判断 provider 是否就绪，就绪就同步建树，否则入队。

**关键锚点**
- `PlatformViewOHOS::UpdateSemantics` @ [`platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455)
- `semantics_queue_` 声明 @ [`platform_view_ohos.h:244`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L244)（`std::queue<std::pair<SemanticsNodeUpdates, CustomAccessibilityActionUpdates>>`）
- drain 循环 @ [`platform_view_ohos.cpp:202-209`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L202-L209)（在 `PlatformViewOHOS::NotifyCreate` 内）
- `bridge_->UpdateNodeTree(semantics.first)` @ [`platform_view_ohos.cpp:207`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L207)

**为什么用队列**：Dart→platform 的线程切换**不是**这个队列负责的。`Shell::OnEngineUpdateSemantics`（[`shell.cc:1395`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1395)）在 `FML_DCHECK(task_runners_.GetUITaskRunner()->RunsTasksOnCurrentThread())` 之后立刻 `RunNowOrPostTask(platform_task_runner, ...)`（[`shell.cc:1401-1408`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1401-L1408)）。也就是说 `UpdateSemantics` 被调用时**已经在 platform 线程上**。

队列真正挡的是**「窗口已创建但 ArkUI 还没把 provider 交过来」**这个时间窗：`provider_ohos_` 要到 `XComponentBase::OnSurfaceCreated` 调 `GetArkUIAccessibilityServiceProvider`（[`ohos_xcomponent_adapter.cpp:687`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L687)）→ `OHOSShellHolder::SetAccessibilityProvider`（[`ohos_shell_holder.cpp:659`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L659)）之后才非空。ArkUI 允许「无障碍服务在 App 启动后才打开」，此时 Flutter 已经在产语义了；若直接建树，`SendSemanticsEvent` 因为 `provider_ohos_` 为空只能丢弃事件，而节点头会白白丢掉 `hasUpdate` 标记，之后再也补不回来。入队保证「provider 就绪后一次性把这段时间的语义补给 ArkUI」。

**常见误解（重要）**：契约里写「线程边界：Dart UI 线程产生语义，platform 线程消费」——这句本身没错，但**不是队列的理由**。真正该记住的两点是：(a) `UpdateSemantics` 已经在 platform 线程，(b) 队列的排空点是 `NotifyCreate`，而不是「provider 被设置的那一刻」。实测 `UpdateSemantics` 里在 provider 非空但队列非空时只打 `FML_DLOG(WARNING) << "has unhandled calls"`（[`platform_view_ohos.cpp:465-468`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L465-L468)），**不排空**。所以队列的理论上界是「从 App 启动到第一次 NotifyCreate 之间累积的全部语义帧」，而不是一帧。

**第二个坑**：队列类型是 `pair<SemanticsNodeUpdates, CustomAccessibilityActionUpdates>`，但 drain 循环只 `bridge_->UpdateNodeTree(semantics.first)`——`actions` 这一半全仓库没有任何消费者。

### 3.2 SemanticsBridge + SemanticsTree 树同步：增量 diff 而非全量重建

**做什么**：`SemanticsBridge::UpdateNodeTree`（[`ohos_semantics_bridge.cpp:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L15)）把「建树」和「发事件」串成一条流水线；`SemanticsTree::UpdateWithNodes`（[`ohos_semantics_tree.cpp:55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L55)）负责节点复用、父子重连、失效节点回收、可聚焦链维护。

**关键锚点**
- `SemanticsBridge::UpdateNodeTree` @ [`ohos_semantics_bridge.cpp:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L15)
- `SemanticsTree::UpdateWithNodes` @ [`ohos_semantics_tree.cpp:55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L55)
- `SemanticsNodeExtend::UpdateWithNode` @ [`ohos_semantics_node.cpp:525`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L525)
- `SemanticsNodeExtend::UpdateSelfRecursively` @ [`ohos_semantics_node.cpp:382`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L382)
- `SemanticsTree::UpdateFocusableNodesInfo` @ [`ohos_semantics_tree.cpp:485`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L485)
- `SemanticsTree::UpdateNextFocusWhenDisappear` @ [`ohos_semantics_tree.cpp:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L120)

**三件套的分工**
1. `UpdateWithNodes`：对 `SemanticsNodeUpdates` 里每个 id 做 `GetOrAddNode`（[`ohos_semantics_tree.cpp:583`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L583)，`all_semantics_nodes_` 是 `unordered_map<int32_t, SemanticsNodeExtend*>`，指针长期持有）。id==0 记为 `root_node_`；`IsFocused()` 的记为 `input_focused_node_`；`childrenInTraversalOrder` 立刻解析成指针数组 `childrenInTraversalOrderList`。
2. 递归：`root_node_->UpdateSelfRecursively(visitorId, visitorOrder, transform, false)` 一趟遍历完成三件事——(a) 把父变换乘进 `absoluteTransform = SkM44(fatherTransform, transform)`，对 4 个角点做变换后取 AABB 写进 `absoluteRect`；(b) 重连 `parentNode/previousNode/nextNode` 与 `parentId`；(c) 根据可见子节点数重算 `scrollIndex/scrollEndIndex/scrollVisibleEndIndex`。这趟遍历顺手产出 `visitorId` 集合，`all_semantics_nodes_` 里不在集合中的就是失效节点，`RemoveNode` 掉（`:101-103`）。
3. 逐节点 `UpdateSelfElementInfo()`（[`ohos_semantics_node.cpp:64`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L64)）把脏标记落到 ArkUI 元素信息上：`idChanged / propertyChanged / contentChanged / childrenChanged / parentChanged / scrollChanged / rectChanged / selectChanged` 八个标记各自对应一个 `FillElementInfoWith*`，只有脏了才重写对应字段。`scrollChanged` 和 `selectChanged` **故意不清零**（源码注释「scroll event need sent, so we don't make it false」），以便 `UpdateNodeTree` 发完事件后再清。

**为什么这么设计**：`ArkUI_AccessibilityElementInfo` 是 C 结构体，没有 getter，写入即拷贝。全量重建意味着每帧把每个节点的十几二十个字段重新 memcpy 一遍，还要销毁/重建 elementInfo；增量 diff 把成本压到「只有变了的字段」。`SemanticsNodeExtend` 常驻不销毁（`GetOrAddNode` 复用指针），也因此 `elementInfoOHOS` 只在构造时 `OH_ArkUI_CreateAccessibilityElementInfo()` 一次、析构时销毁一次（[`ohos_semantics_node.h:93-101`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L93-L101)）。

**常见误解**：`hasUpdate` 不是「这帧变了」而是「ArkUI 还没被告知」。`SendSemanticsEvent` 里 `node->hasUpdate = false`（[`ohos_semantics_bridge.cpp:106`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L106)），而 `UpdateFocusedNode` 又靠 `focused_node->hasUpdate` 决定是否补发 `FOCUS_NODE_UPDATE`——所以「事件是否真的发出去」取决于 `is_accessibility_enabled_`，关闭状态下 `SendSemanticsEvent` 直接 return，`hasUpdate` 会一直挂着。

### 3.3 焦点与事件回传：两套焦点、六类事件、一条模拟触摸兜底

**做什么**：ArkUI 的无障碍焦点（accessibility focus，绿框）与 Flutter 的输入焦点（input focus，光标）是两套东西，`SemanticsTree` 用 `focused_node_` 与 `input_focused_node_` 分别持有，靠 `ArkUI_AccessibilityFocusType` 分流。

**关键锚点**
- `SemanticsBridge::UpdateFocusedNode` @ [`ohos_semantics_bridge.cpp:62`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L62)
- `SemanticsBridge::SendSemanticsEvent` @ [`ohos_semantics_bridge.cpp:97`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L97)
- `SemanticsBridge::Announce` / `OnTap` / `OnLongPress` / `OnTooltip` @ [`ohos_semantics_bridge.h:51-54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L51-L54)
- `SemanticsTree::FindFocusNode` @ [`ohos_semantics_tree.cpp:267`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L267)（`FOCUS_TYPE_INPUT` → `input_focused_node_`，`FOCUS_TYPE_ACCESSIBILITY` → `focused_node_`；`id != -1` 时还要求 id 是该节点的祖先才返回，否则 nullptr）
- `SemanticsTree::FindNextFocusNode` @ [`ohos_semantics_tree.cpp:305`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L305)（四方向：UP→parent，DOWN→首个孩子，LEFT→previousNode，RIGHT→nextNode；找不到时返回自身，源码注释明确「If no next focusable node is found, return the search node」）
- `SemanticsBridge::GainAccessibilityFocus` @ [`ohos_semantics_bridge.cpp:196`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L196)（`needShowOnScreen=false` 的分支专门避免「原焦点节点被滚动移除时新节点上下抖动」，代码注释写得很清楚）
- `OHOSShellHolder::ExecuteAction` @ [`ohos_shell_holder.cpp:701`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L701)
- `ArkuiActionsToFlutterActions` @ [`ohos_shell_holder.cpp:532`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L532)
- `PlatformViewOHOS::SimulateTouchEvent` @ [`platform_view_ohos.cpp:966`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L966)

**事件回传的三条路径**
1. **树自身产生的事件**（`UpdateNodeTree` 内）：滚动位置变化 → `EVENT_TYPE_SCROLLED`；`performSelectAction && selectChanged` → `EVENT_TYPE_SELECTED`。路由变化 → `PAGE_CONTENT_UPDATE`；焦点节点有更新 → `FOCUS_NODE_UPDATE`；焦点节点消失 → `REQUEST_ACCESSIBILITY_FOCUS`（用 `focus_request_has_send_` 做一次性闩锁，防止重复请求）。
2. **ArkUI 主动执行动作**：`executeAccessibilityAction` 回调 → `XComponentBase::ExecuteAccessibilityAction`（[`ohos_xcomponent_adapter.cpp:917`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L917)）→ `OHOSShellHolder::ExecuteAction` → **切到 platform 线程**再 `platform_view_->DispatchSemanticsAction(kImplicitViewId, id, flutter_action, args)`。注意回调线程不是 platform 线程，所以这里必须 `RunNowOrPostTask`；而 `SendSemanticsEvent` 本身却是在被调用线程上直接 `OH_ArkUI_SendAccessibilityAsyncEvent`（异步，所以安全）。
3. **Dart 的语义动作**（`SemanticsAction` 上行，走 `flutter/accessibility` 通道 → ArkTS → NAPI → C++）：`AccessibilityChannel.onMessage` 收到 `announce/tap/longPress/tooltip` 之后由 `DefaultHandler` 调 `flutter.nativeAccessibility*`，经 `PlatformViewOHOSNapi::nativeAccessibilityOnTap`（[`platform_view_ohos_napi.cpp:2802`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2802)）等落到 `PlatformViewOHOS::AccessibilityOnTap`（[`platform_view_ohos.cpp:896`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L896)）→ `bridge_->OnTap` → `SendSemanticsEvent(CLICKED)`。

**兜底逻辑**：`ARKUI_ACCESSIBILITY_NATIVE_ACTION_TYPE_CLICK` 分支先判 `node->HasAction(SemanticsAction::kTap)`，没有就走 `SimulateTouchEvent` 合成 PointerData，而不是硬塞一个语义动作。这是为了兼容「ArkUI 认为可点、但 Flutter 没声明 tap 语义」的节点（典型是平台视图）。

**常见误解**：`OnTooltip` 会发**两个**事件（先 `PAGE_STATE_UPDATE`，再带文本的 `ANNOUNCE_FOR_ACCESSIBILITY`），而 `Announce` 只发后者；`OnTooltip` 的 `PAGE_STATE_UPDATE` 目标节点是 `FindNodeById(0)`（根节点）而不是被 tooltip 的节点。

### 3.4 多实例：`multi_instance_xcomp_accessibility` 解决的是「provider 回调没有实例标识」

**做什么**：ArkUI 的 provider 回调是**进程级**注册的（`libace_ndk.z.so` 里一份 provider 对应一个 XComponent 表面），当 App 里同时存在多个 XComponent（多 FlutterView / 多引擎 / 平台视图内嵌 Flutter）时，回调里必须知道「这次查询问的是哪个 XComponent」。API 15 起 ArkUI 提供了带 `instanceId` 的回调族 `ArkUI_AccessibilityProviderCallbacksWithInstance`，本项目为此单独建了一个类。

**关键锚点**
- `class MultiInstanceXCompAccessibility` @ [`multi_instance_xcomp_accessibility.h:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.h#L15)
- `MultiInstanceXCompAccessibility::BindAccessibilityCallbackWithInstance` @ [`multi_instance_xcomp_accessibility.cpp:153`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp#L153)（一次性挂 7 个回调）
- `FindA11yNodeInfosByIdCallbackWithInstance` @ [`multi_instance_xcomp_accessibility.cpp:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp#L13)（先 `xcomponentMap_mutex_` 加锁，再 `GetXcomponentBase(instanceId)` 找到实例，找不到返回 `ARKUI_ACCESSIBILITY_NATIVE_RESULT_FAILED`）
- `ARKUI_REGISTER_CALLBACK_WITH_INSTANCE` 符号名 @ [`ohos_xcomponent_adapter.h:29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L29)，`OH_ArkUI_AccessibilityProviderRegisterCallbackWithInstance_` 函数指针 @ `:33`
- `XComponentBase::GetArkUIAccessibilityServiceProvider` @ [`ohos_xcomponent_adapter.cpp:582`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L582)

**两条代码路径的分叉点**（[`ohos_xcomponent_adapter.cpp:585`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L585)）：

```
OHOS_API_VERSION >= 15 → GetArkUIAccessibilityServiceProviderWithInstance()  # 带 instanceId
否则                    → BindAccessibilityProviderCallback() + OH_ArkUI_AccessibilityProviderRegisterCallback
```

旧路径（`< 15`）的回调无法区分实例，只能退化成 `GetCurrentXcomponent()`——即「当前活动的那个 XComponent」。这在单引擎场景够用，多引擎就会串台。API 15 路径通过 `xcomponentMap_mutex_` + `GetXcomponentBase(instanceId)` 做到精确路由。

**与 FLOW-05 多引擎的关系**：`FlutterEngineGroup.createAndRunEngineByOptions`（`FlutterEngineGroup.ets:66`）在多引擎场景下 `spawn`（`:95`）出新引擎，每个引擎有自己的 `FlutterView`（即自己的 `XComponent`），因此每个 XComponent 都会独立调 `OH_NativeXComponent_GetNativeAccessibilityProvider` 拿到 **自己的** provider，但同时向 ArkUI 注册**同一族**进程级回调——这正是必须带 `instanceId` 的原因。换句话说：**多实例无障碍是 FLOW-05 多引擎在无障碍侧的必要配套**，不是独立的可选特性。

**常见误解**：`multi_instance_xcomp_accessibility` 不管理语义树。它只是一层「instanceId → XComponentBase」的路由表；语义树仍然是每个 `OHOSShellHolder` 一份（`bridge_` 挂在 shell holder 上，[`ohos_shell_holder.h:125`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L125)）。

### 3.5 C++ 单测：`*_unittests.cpp` 就是这个仓库最硬的契约文档

**体量实测**：`shell/platform/ohos/**/*_unittests.cpp` = 35 个文件 / **25083 行**；加上 `testing/ohos_unittests_entry.cc`（201 行）恰好 **25284 行**——契约里的 25284 就是「含 entry」的口径，25083 是「纯测试文件」的口径。

| 测试文件（相对 `engine/src/flutter/shell/platform/ohos/`） | 被测对象 | 行数 | 覆盖的关键行为 |
|---|---|---|---|
| `napi/platform_view_ohos_napi_unittests.cpp` | `PlatformViewOHOSNapi` 全部 NAPI 导出 | 2854 | 每个 `nativeXxx` 的参数校验、类型错误分支、`OHOS_SHELL_HOLDER` 空指针防护 |
| `ohos_touch_processor_unittests.cpp` | `OhosTouchProcessor` | 2314 | 触摸/轴/鼠标事件缩放、坐标换算、`GetScreenToPlatformViewLayoutScale` 语义 |
| `platform_view_ohos_unittests.cpp` | `PlatformViewOHOS` | 2214 | 语义入队与 drain（:973 / :2064）、无障碍生命周期（:1396）、NotifyCreate/Preload/GpuReclaim |
| `ohos_semantics_node_unittests.cpp` | `SemanticsNodeExtend` | 2140 | 见下方专段 |
| `ohos_semantics_tree_unittests.cpp` | `SemanticsTree` | 1716 | 节点增删、失效回收、焦点四方向、路由变化检测、可聚焦链 |
| `ohos_external_texture_unittests.cpp` | `OHOSExternalTexture` 基类 | 1697 | 纹理生命周期、fence、帧可用回调 |
| `ohos_vsync_voting_mgr_unittests.cpp` | `OhosVsyncVotingMgr` | 1071 | 多 vsync 源投票、刷新率切换 |
| `ohos_egl_surface_unittests.cpp` | `OHOSEGLSurface` | 1003 | EGL 配置、buffer 交换、销毁时序 |
| `ohos_xcomponent_adapter_unittests.cpp` | `XComponentAdapter` / `XComponentBase` | 851 | 单例、attach/detach、表面回调路由、mouse wheel |
| `ohos_surface_gl_skia_unittests.cpp` | `OhosSurfaceGL`（Skia） | 844 | 上屏、尺寸变更、上下文丢失重建 |
| `ohos_image_generator_unittests.cpp` | `OhosImageGenerator` | 761 | PixelMap 解码、dirty rect |
| `message_loop_ohos_unittests.cpp` | `MessageLoop`（ohos） | 739 | 任务投递、延迟任务、销毁顺序 |
| `surface/ohos_surface_unittests.cpp` | `OhosSurface` 抽象层 | 701 | 工厂选择、尺寸/VSync 交互 |
| `accessibility/ohos_semantics_bridge_unittests.cpp` | `SemanticsBridge` | 577 | 6 类事件、焦点分支、搜索、provider 缺失 |
| `ohos_shell_holder_unittests.cpp` | `OHOSShellHolder` | 544 | `SetAccessibilityProvider(nullptr)`（:175）、空树焦点清理（:243）、光标位置（:254） |
| `ohos_asset_provider_unittests.cpp` | `OHOSAssetProvider` | 540 | 资源路径解析、映射生命周期 |
| `ohos_context_gl_skia_unittests.cpp` | `OHOSContextGL` | 529 | GL 上下文创建/失效 |
| `ohos_surface_gl_impeller_unittests.cpp` | Impeller GL surface | 477 | Impeller 与 Skia 双后端一致性 |
| `vsync_waiter_ohos_unittests.cpp` | `VsyncWaiterOHOS` | 441 | `AwaitVSync`、帧缓存、多回调 |
| `ohos_trace_event_unittests.cpp` | `OhosTraceEvent` | 408 | Trace 宏、hisysevent 上报 |
| `ohos_external_texture_gl_unittests.cpp` | `OHOSExternalTextureGL` | 394 | EGLImage 绑定、纹理 id 有效性 |
| `ohos_surface_software_unittests.cpp` | 软件渲染 surface | 310 | 回退路径 |
| `ohos_surface_vulkan_impeller_unittests.cpp` | Vulkan surface | 268 | swapchain 重建 |
| `image_lru_unittests.cpp` | `ImageLRU` | 274 | LRU 淘汰、引用计数 |
| `platform_message_handler_ohos_unittests.cpp` | `PlatformMessageHandlerOHOS` | 225 | 通道消息与空响应 |
| `accessibility/multi_instance_xcomp_accessibility_unittests.cpp` | `MultiInstanceXCompAccessibility` | 127 | 7 回调挂载（:42）、未注册 instanceId 失败（:55） |
| `surface/ohos_native_window_unittests.cpp` | `OHOSNativeWindow` | 89 | 引用计数 |
| `paths_ohos_unittests.cpp` | `paths_ohos` | 43 | 路径拼接 |
| `ohos_environment_gl_unittests.cpp` | GL 环境 | 33 | 环境初始化 |

**为什么 `ohos_semantics_node_unittests.cpp`（2140 行 / 166 个 TEST_F）最大**：它是唯一一个「被测类的每个派生属性 × 每种 flag 组合 × 每种 action」都要覆盖的文件，而且是**唯一一个必须自造 ArkUI 桩**的文件。文件头注释直接写明（[`ohos_semantics_node_unittests.cpp:14-18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_semantics_node_unittests.cpp#L14-L18)）：

> The ArkUI NDK has no getters on `ArkUI_AccessibilityElementInfo`, so same-signature definitions below capture the setter calls (they take precedence over `libace_ndk.z.so`). `SetComponentIdentifier` is resolved via dlsym in production and cannot be captured.

也就是说，这个测试文件在同一文件内用 `extern "C"` 重定义了 `OH_ArkUI_AccessibilityElementInfoSetAccessibilityText / SetHintText / SetContents / SetRangeInfo`（`:35-71`），把 setter 的入参截获到 `g_capturedA11yContent` 里再断言。**这反过来成了 ArkUI 无障碍接口形状的最佳文档**：从测试名与桩函数就能反推出——文本有三个不同字段（`accessibilityText` / `contents` / `hintText`）、矩形是 4 个 int32 的 `ArkUI_AccessibleRect`、子节点是 id 数组、滚动是 `itemCount/startItemIndex/endItemIndex/accessibilityOffset` 四元组、选中是 `selectedTextStart/End`、可聚焦性通过 `SetAccessibilityLevel("yes"/"auto")` 表达。

把 166 个用例按组读，等于读完一份 ArkUI 无障碍行为规格：
- **派生属性组**（`IsFocusable*` / `IsCheckable*` / `IsChecked*` / `IsPassword*` / `IsEditable*` / `IsVisible*` / `IsScrollable*`）：`IsFocusable()` 的判定顺序被测试钉死——`scopesRoute` 一票否决 → `isFocusable` flag → 平台视图 → 任一可聚焦 flag → 非滚动类 action → 非空 label/value/hint（[`ohos_semantics_node.h:161-182`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L161-L182)）。
- **组件类型映射组**（`OHOSComponentTypeUpdate*`）：`View/Text/TextInput/TextArea/Image/Scroll/Button/Link/Slider/Header/Radio/Checkbox/Toggle/SeekBar/root` 共 16 个字符串常量（[`ohos_semantics_node.h:22-39`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L22-L39)），有一个用例专门钉「Button 优先于 ProgressBar role」（`ButtonBeatsProgressBarRole`）。
- **动作映射组**（`OHOSActionsUpdate*`）：`kTap→CLICK`、`kLongPress→LONG_CLICK`、`kIncrease→SCROLL_FORWARD`、`kDecrease→SCROLL_BACKWARD`、`kSetSelection→SELECT_TEXT`、`kSetText→SET_TEXT`、四个 moveCursor*→`SET_CURSOR_POSITION`，以及「可聚焦就补 GAIN/CLEAR_ACCESSIBILITY_FOCUS」。
- **增量 diff 组**（`UpdateWithNode*` / `UpdateSelfRecursively*` / `UpdateSelfElementInfo*`）：逐字段验证脏标记的置位与清除。
- **内容拼装组**（`FillContent*`）：文本框 `value` 为空时把 hint 写进 `accessibilityText`、非文本框清空 hint、`componentIdentifier` 超长（`K_ARK_UI_COMPONENT_IDENTIFIER_MAX_BYTES`）时写空串并置 `componentIdentifierWriteFailed`。
- **边界组**：`FillElementInfoNullInfoReturns`（`:2058`，info 为 nullptr 直接返回）、`DestructorSkipsNullElementInfo`（`:2131`）。

**关于 [`platform_view_ohos_unittests.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L2064) 的一个反例**：用例名 `UpdateSemanticsDrainsQueueWhenProviderSet` 看起来是在验证「provider 设置后 drain」，但正文只在队列本来就为空时断言了 `EXPECT_TRUE(empty())`，随后 push 一个节点断言 `EXPECT_FALSE(empty())`，再设 provider 调一次 `UpdateSemantics({}, {})` 后**没有任何断言**。结合 3.1 的实现，drain 只发生在 `NotifyCreate`——所以「从测试名反推行为」也有踩空的时候，这条已记入 open_questions。

### 3.6 ArkTS 单测：hypium + 一个专门的 Flutter 渲染页

**体量实测**：`flutter/src/ohosTest/**/*.ets` = **27328 行**（其中 `ets/test/` 114 个文件 27005 行，`ets/testability/` 3 个文件 189 行）。

**启动链路**（三段）
1. `OpenHarmonyTestRunner`（134 行，`OpenHarmonyTestRunner.ets:29` 实现 `@kit.TestKit` 的 `TestRunner`）：`onRun` 取 `abilityDelegatorRegistry.getArguments()`，把 `__savePath__ / __readPath__ / __testMode__` 三个 key 塞进 global（为 js 覆盖率落盘用），`application.createModuleContext` 之后 `doOnRun`，添加 `AbilityMonitor { abilityName: 'TestAbility' }`，最后 `executeShellCommand('aa start -b <bundle> -a TestAbility -m <module>')`。若输出含 `error: unlock screen failed in developer mode` 或 `10106102`，直接 `finishTest('', -3)`——**测试没有开始就失败**，这是真机上最常见的「0 个用例」原因。
2. `TestAbility`（`TestAbility.ets:17`）：`onCreate` 里 `Hypium.hypiumTest(this.abilityDelegator, abilityDelegatorArguments, testsuite)`，`testsuite` 来自 `import testsuite from '../test/List.test'`。`List.test.ets` 是一份**手写 import 清单**（`List.test.ets:103` 是 `accessibilityChannelTest` 那一行），不是自动发现。
3. `FlutterRenderAbility` + `FlutterRenderPage`：`FlutterRenderAbility`（`FlutterRenderAbility.ets:19`）在 `onWindowStageCreate` 里 `FlutterEngineGroup.checkLoader` → `createAndRunEngineByOptions` → `FlutterManager.createFlutterView` → `attachToFlutterEngine` → `onWindowCreated`，把 viewId 写进 `AppStorage('flutterRenderViewId')`，然后 `windowStage.loadContent('testability/pages/FlutterRenderPage')`；`FlutterRenderPage`（`FlutterRenderPage.ets:11`）只有一个 `FlutterPage({ viewId: flutterViewId })`。

**为什么需要单独的渲染页**：`TestAbility` 自己的窗口是 ArkUI 普通页面，**没有 XComponent，因而没有 `OH_NativeXComponent`、没有 surface、没有 ArkUI 无障碍 provider**。任何需要「真引擎 + 真表面」的用例（`FlutterEngineTest`、`FlutterViewTest`、`FlutterNapiTest`，以及 `AccessibilityChannel.test.ets` 里那些断言「无 native shell 时 `DefaultHandler` 应当抛异常」的用例）都必须跑在由 `FlutterRenderViewId` 驱动的 `FlutterPage` 上。两个页面都在 `test_pages.json` 里注册（`testability/pages/Index` + `testability/pages/FlutterRenderPage`）。

**无障碍相关用例的结构**（`AccessibilityChannel.test.ets`，319 行 / 41 个 `it` / 3 个 `describe`）：
- `AccessibilityChannel.Action` 段：逐个位断言 `Action` 枚举值（`TAP=1`…`SET_NEXT=2097152`），并验证四个 scroll 位或起来等于 60。这实际上是在锁 Dart `SemanticsAction` 与 ArkTS `Action` 的位序一致。
- `AccessibilityChannel.onMessage.branches` 段：用真实 `HashMap` 造 `{type, data, nodeId}` 消息，覆盖 `announce/tap/longPress/tooltip/unknown` 五条分支 + 四个 null 分支。**注意断言方式**：`tap/longPress/tooltip` 三个用例断言 `expect(threw).assertEqual(true)`——因为没有 native shell，`DefaultHandler` 调 `flutter.nativeAccessibilityOnTap` 会抛。这类「断言它确实炸了」的用例说明 ArkTS 单测在当前 CI 里**拿不到真引擎**。
- `DefaultHandler` 段：四个方法一律断言 `threw === true`，理由同上。

**测试目录结构（按目录 / 文件数 / 行数）**

| 目录（相对 `ohosTest/ets/test/`） | 文件数 | 行数 | 内容 |
|---|---|---|---|
| `embedding/ohos/` | 19 | 6606 | Ability/Entry/FlutterManager/触摸与键盘事件、窗口信息 |
| `embedding/engine/systemchannels/` | 19 | 4488 | 19 个 system channel（含 `AccessibilityChannel.test.ets`） |
| `plugin/editing/` | 8 | 4634 | `ListenableEditingState`(1776)、`TextUtils`(749)、`TextInputPlugin`(643) |
| `plugin/common/` | 20 | 3123 | 编解码器、MessageChannel、Sendable 变体 |
| `embedding/engine/` | 10 | 1947 | Engine/EngineGroup/Cache/Napi/ShellArgs |
| `plugin/platform/` | 9 | 1672 | `PlatformViewsController`(739)、Wrapper、DVModel |
| `util/` | 8 | 1023 | PathUtils、StringUtils、ByteBuffer |
| `view/` | 3 + 2 | 758 + 212 | `FlutterView`(621)、`DynamicView` |
| `embedding/engine/dart/` | 2 | 318 | `DartExecutor`、`DartMessenger` |
| `embedding/engine/mutatorsstack/` | 2 | 229 | 裁剪栈 |
| `plugin/localization/` | 1 | 225 | |
| `app/` | 1 | 139 | |
| `embedding/engine/loader/` | 3 | 137 | |
| `plugin/view/` `plugin/mouse/` `embedding/engine/renderer/` | 各 1 | 117 / 60 / 112 | |
| 根目录 | 3 | 720 | `List.test.ets`(248)、`WindowCheck.test.ets`(442)、`FlutterInjector.test.ets`(30) |

覆盖率口径由 `flutter_embedding/coverage-filter.json5` 的 `exclude` 白名单控制（排除纯接口/抽象类，注释明确「zero-hit + zero-branch」）。

### 3.7 CI 流水线：`runner.py` 是唯一编排器，`ci/test.sh` 不在这条链上

**四个根脚本的实测职责**（三者结构完全对称，都是 26 行的薄壳）

| 脚本 | 干什么 | 关键证据 |
|---|---|---|
| `ci/prepare.sh` | 校验 python3 + PyYAML，然后 `python3 scripts/runner.py "preparation"` | [`ci/prepare.sh:26`](../../../flutter_ohos/ci/prepare.sh#L26) |
| `ci/compile.sh` | 同上，stage = `compilation` | [`ci/compile.sh:26`](../../../flutter_ohos/ci/compile.sh#L26) |
| `ci/test.sh` | 同上，stage = `test` | [`ci/test.sh:26`](../../../flutter_ohos/ci/test.sh#L26) |
| `ci/ohos_ci_runner.sh` | 统一入口，把 `prepare/compile/test/integration_gate/daily_*/customer/mac_arm64_build/mac_x86_build/windows_build` 归一化成 stage 名，处理 `--publish` / `--no-sync` 参数，最后 `python3 "$RUNNER" "$STAGE"` | [`ci/ohos_ci_runner.sh:39`](../../../flutter_ohos/ci/ohos_ci_runner.sh#L39)（case）、`:151`（执行） |

**重点核查结论（grep 验证）**：`.ci_ohos.yaml` **没有**调用 `ci/test.sh`、`ci/compile.sh`、`ci/prepare.sh`。全文只有一个 `ohos_ci_runner` 字样，且出现在注释 `# Usage: sh ci/ohos_ci_runner.sh mac_arm64_build [--publish]`（`.ci_ohos.yaml:318`）。YAML 里 55 个 step 的 `script:` 字段全部指向 `ci/scripts/*.sh` 或 `engine/src/flutter/ci/*.sh`（共 55 处 `script:` 行，与 55 个 step 一一对应；其中 `replace_in_file.sh` 被复用 **9** 次，是复用最多的脚本）。

三个薄壳脚本在全仓库的唯一「调用者」是 [`dev/bots/analyze.dart:2767`](../../../flutter_ohos/dev/bots/analyze.dart#L2767) 的可执行位白名单 `kExecutableAllowlist`（`:2714` 起是「OHOS CI scripts」段）。它们的注释 `# compileCMD：sh ./third_party/flutter_flutter/ci/compile.sh` / `# preCompile：` / `# testCMD：` 指向的是**外部厂商 CI 平台**的 preCompile/compileCMD/testCMD 钩子，与 `.ci_ohos.yaml` 是两套并行入口。结论：**`.ci_ohos.yaml` 这条路走 `ohos_ci_runner.sh`/`runner.py`；`prepare.sh`+`compile.sh`+`test.sh` 是给另一套（外部）流水线用的兼容壳，在本仓库内是死链**。

**`runner.py`（358 行）的职责**：读 `.ci_ohos.yaml`（路径写死在 [`runner.py:32`](../../../flutter_ohos/ci/scripts/runner.py#L32)）→ 算 `work_dir`（`work_dir_levels: 2`，即从仓库根往上两级）→ 注入 `env_vars`（含特判的 `PATH` 数组，[`runner.py:128-144`](../../../flutter_ohos/ci/scripts/runner.py#L128-L144)）→ 按 `<stage>_steps` 取步骤列表（[`runner.py:212`](../../../flutter_ohos/ci/scripts/runner.py#L212)）→ 逐步 `bash <script> <args...>`，`cwd=work_dir`、`env=os.environ.copy()`（`runner.py:164-195`）→ `required: true` 的步骤失败即中止（[`runner.py:226-229`](../../../flutter_ohos/ci/scripts/runner.py#L226-L229)）。另有 `runIf` 增量过滤：只有设了 `PR_URL` 才生效，无 `PR_URL` 的日构建一律全跑（[`runner.py:312-313`](../../../flutter_ohos/ci/scripts/runner.py#L312-L313)），changed files 拿不到时 fail-open（`:317`）。`.ci_ohos.yaml:231` 是唯一的 `runIf`，`"**/*.{h,c,cc,cpp}"` 控制 clang-tidy。

**`ci/scripts/` 的规模与分工**（实测）

- 顶层 38 个常规文件：**33 个 `.sh` + 4 个 `.py` + 1 个 `.bat`**；另有 4 个子目录 `mac_arm64/`(6) `mac_x86/`(6) `windows/`(6) `arkts_linter/`(11 个 py + config/core/utils 子包)。递归 `.sh`+`.py` 共 **66** 个，全部文件 **69** 个。
- 四个 Python：`runner.py`(358，主编排器)、`publish.py`(229，按 `publish_files` 配置把 `out/` 里的 `artifacts.zip`/`symbols.zip`/`linux-x64.zip`/`dart-sdk-linux-x64.zip`/`sky_engine.zip`/`flutter_patched_sdk.zip`/`flutter-web-sdk.zip` 找出来 `archive cp` 上云，入口 `publish_files()` 在 [`publish.py:95`](../../../flutter_ohos/ci/scripts/publish.py#L95))、`logger.py`(27，`[INFO]/[WARN]/[ERROR]` + 分隔线，[`logger.py:8`](../../../flutter_ohos/ci/scripts/logger.py#L8))、`arkts_linter_cli.py`(17，`from arkts_linter import main` 的向后兼容壳)。
- Shell 脚本按职责分组：**环境准备**（`prepare_openharmony_sdk.sh` `prepare_cipd.sh` `prepare_repos.sh` `prepare_project.sh` `prepare_tool.sh` `gclient_sync.sh` `check_*.sh`）、**引擎构建**（[`compile_engine.sh:9`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L9) 的 `compile_engine()`，内部就是 `./ohos` 和 `./ohos -t profile -g "\--coverage \--no-lto"` 两条路）、**Web/HAR/示例**（`compile_web.sh` `compile_hello_world.sh` `pack_flutter.sh`）、**测试编排**（`init_flutter_test_env.sh` [`run_parallel_shards.sh:30`](../../../flutter_ohos/ci/scripts/run_parallel_shards.sh#L30) 的 `launch_shard()` [`run_shard_test.sh:19`](../../../flutter_ohos/ci/scripts/run_shard_test.sh#L19) `run_unit_tests.sh` `prepare_tests.sh` `patch_tests_for_ohos.sh` `run_customer_testing.sh`）、**产物**（`upload_to_cloud.sh` `publish.sh` `publish.py`）、**平台专用**（mac_arm64/mac_x86/windows 各 6 个）。

**`.ci_ohos.yaml` 的 11 个阶段（55 个 step，实测分布）**

| # | 阶段（YAML key，首个 step 锚点） | steps | 做什么 |
|---|---|---|---|
| P | `preparation_steps` @ `.ci_ohos.yaml:92` | 9 | 下 SDK → 系统/工具/网络/目录自检 → CIPD → repos → Flutter → 记录 commit |
| C | `compilation_steps` @ `.ci_ohos.yaml:144` | 19 | 打包 Flutter → gclient → 3 处 URL 本地化 patch → hooks → **关掉上游单测** → 构建模式检查 → 恢复 mtime → `compile_engine.sh` → dart analyze / format / pylint / clang-tidy → Web SDK → hello_world → 收集测试资源 → 上云 → publish |
| T | `test_steps` @ `.ci_ohos.yaml:264` | 2 | 初始化测试环境 → 并行分片跑 `flutter test` |
| IG | `integration_gate_steps` @ `.ci_ohos.yaml:276` | 1 | 只 clone `flutter_gate` 测试仓并归档，**不在本机执行** |
| DI | `daily_integration_steps` @ `.ci_ohos.yaml:284` | 1 | 同上，`flutter_daily_integration` |
| DM | `daily_memory_steps` @ `.ci_ohos.yaml:292` | 1 | 同上，`flutter_daily_memory` |
| DP | `daily_perf_steps` @ `.ci_ohos.yaml:300` | 1 | 同上，`flutter_daily_perf` |
| CU | `customer_steps` @ `.ci_ohos.yaml:308` | 1 | `run_customer_testing.sh` 跑上游 customer_testing（约 10 min） |
| M1 | `mac_arm64_build_steps` @ `.ci_ohos.yaml:321` | 7 | 环境检查 → sync → 2 处 patch → 构建 → 打包 → 上传（`--publish` 才真发） |
| M2 | `mac_x86_build_steps` @ `.ci_ohos.yaml:360` | 7 | 同上 |
| W | `windows_build_steps` @ `.ci_ohos.yaml:400` | 6 | 同上，少一个 patch |

合计 9+19+2+1+1+1+1+1+7+7+6 = **55**，与 `grep -c "name:"` 的 55 一致。

**两个值得单独记住的 step**
1. **Skip unittests**（`.ci_ohos.yaml:181-185`）：用 `replace_in_file.sh` 把 [`engine/src/flutter/testing/testing.gni:18`](../../../flutter_ohos/engine/src/flutter/testing/testing.gni#L18) 的 `enable_unittests = current_toolchain == host_toolchain || is_fuchsia || is_mac` 改写成 `enable_unittests = false`。也就是说主流水线**主动关掉了上游 15 万行单测**（`engine/src/flutter/**` 下 `*_unittests.cpp/.cc` 实测 155752 行），只保留 OHOS 自己的 `flutter_ohos_unittests` 走设备侧 gtest。这是「本仓库 CI 只验宿主层」的直接证据。
2. **Publish 是 optional**（`.ci_ohos.yaml:257-261` 的 `required: false`）：上传失败不阻断流水线。

**与上游 `.ci.yaml` 的关系**：`.ci.yaml` 实测 211512 字节 / 450 个 `- name:` target，`enabled_branches` 是 `master` 与 `flutter-\d+\.\d+-candidate\.\d+`（`.ci.yaml:14-16`），是上游 LUCI/Cocoon 的配置；**全文 grep `ohos` 命中 0 处**。结论：两套流水线**完全独立**，不共用引擎编译、不共用 runner、不共用 target 定义。`.ci_ohos.yaml` 的 `target_branch: oh-3.35.7-release`（`:12`）也只对本仓库有效。

**OHOS 单测实际怎么被执行**（这条链跨了三个地方，容易漏）
- [`attachment/scripts/ohos.py:206-208`](../../../flutter_ohos/engine/src/flutter/attachment/scripts/ohos.py#L206-L208)：只有 `--coverage` 时才额外 `ninja` 两个 target —— `flutter_ohos_unittests` 与 `flutter_ohos_app_test`。
- [`prepare_tests.sh:110`](../../../flutter_ohos/ci/scripts/prepare_tests.sh#L110) 的 `collect_engine_artifacts()`：从 `out/ohos_<mode>_arm64/` 里把 `flutter_ohos_unittests` 和 `exe.unstripped/` 版本拷进测试包的 `resource/gtest/<variant>/`（`:140-156`）。
- 两条执行路径并存：`run_tests.py` 推 `flutter_ohos_unittests` 二进制直接跑（root 设备）；`run_ohos_unittest.py`（446 行）走 App 路线——把同源码编成 `libflutter_ohos_app_test.so`，由已安装的 `testing/ohos/unittest_ohos` HAP `dlopen` 后调导出的 `FlutterOhosRunAllTests`，从 hilog 读退出码，再生成覆盖率报告。非 root 设备只能走后者。

### 3.8 集成测试工程：存在、成体系，但**不被 `.ci_ohos.yaml` 驱动**

**实测清单**

| 类别 | 数量 | 工程 |
|---|---|---|
| `dev/integration_tests/*/ohos` | 14 | `channels` `deferred_components_test` `display_cutout_rotation` `external_textures` `flavors` `flutter_gallery` `keyboard_hot_restart` `new_gallery` `platform_interaction` `release_smoke_test` `spell_check` `split_view` `ui` `wide_gamut_test` |
| `dev/benchmarks/*/ohos` | 5 | `complex_layout` `macrobenchmarks` `microbenchmarks` `platform_channels_benchmarks` `platform_views_layout` |
| `examples/*/ohos` | 7 | `flutter_view` `hello_world` `image_list` `layers` `platform_channel` `platform_view` `texture` |

**与 `examples/` 的关系**：三者是同一套脚手架（`AppScope/ + build-profile.json5 + entry/ + hvigor/ + hvigorfile.ts + oh-package.json5`），`integration_tests` 与 `benchmarks` 的 ohos 工程是「把对应 Dart 工程包成 HAP」，`examples/*/ohos` 是「把官方 example 包成 HAP」。目录结构完全对齐（实测 `dev/integration_tests/flutter_gallery/ohos/` 与 `examples/hello_world/ohos/` 只差一个 `hvigorconfig.ts`）。

**怎么被 CI 使用（grep 结论）**：`.ci_ohos.yaml` 里 **`dev/` 与 `examples/` 一次都没出现**，也没有任何 `integration_tests` / `benchmarks` 引用。真正用到这些工程的只有两处：
1. [`ci/scripts/compile_hello_world.sh:9`](../../../flutter_ohos/ci/scripts/compile_hello_world.sh#L9) 的 `compile_hello_world()` → `PROJECT_DIR/flutter_flutter/examples/hello_world`（`:19`），构建 `lib/main_ohos.dart` 入口，作为 **ArkTS 单测的 flutter_assets 供给**；`prepare_tests.sh` 再把 `hello_world` 的 flutter_assets 与 arm64-v8a `.so` 收进 `resource/`。
2. [`ci/scripts/build_hello_world_for_arkts_test.sh:22`](../../../flutter_ohos/ci/scripts/build_hello_world_for_arkts_test.sh#L22) → 把 hello_world 的 assets 直接拷到 `ohosTest/resources/rawfile/flutter_assets`（`:50`）。这个脚本**不在 `.ci_ohos.yaml` 里**，只在 [`dev/bots/analyze.dart:2715`](../../../flutter_ohos/dev/bots/analyze.dart#L2715) 的可执行位白名单里，属于手工/本地用。

另外 [`init_flutter_test_env.sh:66-69`](../../../flutter_ohos/ci/scripts/init_flutter_test_env.sh#L66-L69) 列出了 4 个 `dev/integration_tests/*` 目录（`ui` / `link_hook` / `flutter_gallery` / `hook_user_defines`），但那是 `flutter test` **主机侧**分片的 pub 依赖初始化，跑的是 Dart 单测，跟 ohos 目录、真机、无障碍都无关。

结论：**14 + 5 + 7 个 ohos 工程是「可供真机手动/脚本化验证的样例与基准」，不是门禁的一部分**。它们的存在证明宿主层已被多种 App 形态验证过，但不能据此认为 CI 覆盖了它们。这条必须写清楚，否则很容易被误读成「CI 在跑集成测试」。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `PlatformViewOHOS::UpdateSemantics` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455) | cpp | 语义入口：provider 就绪则建树，否则入队 |
| 2 | `semantics_queue_` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.h:246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L246) | cpp | 语义暂存队列（pair：节点更新 + 自定义动作） |
| 3 | `UpdateNodeTree` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:207`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L207) | cpp | NotifyCreate 内 drain 循环，逐帧补建树 |
| 4 | `class SemanticsBridge` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L13) | cpp | 语义树与 ArkUI 之间的唯一桥 |
| 5 | `SemanticsBridge::UpdateNodeTree` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L15) | cpp | 建树 + 发 SCROLLED/SELECTED + 焦点更新 |
| 6 | `SemanticsBridge::UpdateFocusedNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:62`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L62) | cpp | 路由变化/焦点更新/焦点请求三事件 |
| 7 | `SemanticsBridge::SendSemanticsEvent` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:97`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L97) | cpp | 唯一事件出口，受 `is_accessibility_enabled_` 闸门 |
| 8 | `SemanticsBridge::GetNodeById` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:93`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L93) | cpp | id 查询，-1 重定向到根 |
| 9 | `SemanticsBridge::FindFocusNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:130`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L130) | cpp | 按焦点类型返回节点并填充 elementInfo |
| 10 | `SemanticsBridge::FindNextFocusNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:145`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L145) | cpp | 四方向焦点移动 |
| 11 | `SemanticsBridge::FillNodesWithSearchText` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:159`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L159) | cpp | 按文本搜索无障碍节点 |
| 12 | `SemanticsBridge::FillNodesWithSearch` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L171) | cpp | 按 search mode 枚举节点 |
| 13 | `Announce` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L51) | cpp | 播报事件声明 |
| 14 | `OnTap` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:52`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L52) | cpp | 点击事件回传声明 |
| 15 | `OnLongPress` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:53`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L53) | cpp | 长按事件回传声明 |
| 16 | `OnTooltip` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L54) | cpp | tooltip 双事件回传声明 |
| 17 | `struct SemanticsNodeExtend` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h:41`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L41) | cpp | 继承 `flutter::SemanticsNode` 的鸿蒙扩展节点 |
| 18 | `kArkuiAccessibilityRootParentId` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h:49`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L49) | cpp | 根节点向 ArkUI 报的虚拟父 id（-2100000） |
| 19 | `FillElementInfoWithRect` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:213`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L213) | cpp | absoluteRect → `ArkUI_AccessibleRect`（4 个 int32） |
| 20 | `FillElementInfoWithProperty` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L116) | cpp | 15 次 setter：12 个布尔属性 + 组件类型 + 动作列表 + `SetAccessibilityLevel("yes"/"auto")` |
| 21 | `OHOSComponentTypeUpdate` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:234`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L234) | cpp | Flutter flags → ArkUI 组件类型字符串（16 种） |
| 22 | `OHOSActionsUpdate` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:272`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L272) | cpp | SemanticsAction → `ArkUI_AccessibleAction` 列表 |
| 23 | `UpdateWithNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:525`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L525) | cpp | 上游节点 → 扩展节点，置 8 个脏标记 |
| 24 | `UpdateSelfRecursively` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp:382`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L382) | cpp | 变换合成、AABB、父子重连、滚动索引重算 |
| 25 | `SemanticsTree::UpdateWithNodes` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L55) | cpp | 增量建树 + 失效节点回收 + 可聚焦链更新 |
| 26 | `SemanticsTree::UpdateNextFocusWhenDisappear` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L120) | cpp | 焦点节点消失时的接续逻辑 |
| 27 | `SemanticsTree::FindFocusNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:267`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L267) | cpp | INPUT / ACCESSIBILITY 两套焦点分流 |
| 28 | `SemanticsTree::FindNextFocusNode` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:305`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L305) | cpp | UP/DOWN/LEFT/RIGHT 四方向遍历 |
| 29 | `SemanticsTree::UpdateFocusableNodesInfo` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:485`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L485) | cpp | 维护 previous/nextFocusableNode 链 |
| 30 | `SemanticsTree::DetectRouteChange` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp:619`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.cpp#L619) | cpp | 路由栈比对，决定是否发 PAGE_CONTENT_UPDATE |
| 31 | `class SemanticsTree` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.h:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.h#L17) | cpp | 节点池 + 焦点状态 + 路由快照 |
| 32 | `MultiInstanceXCompAccessibility::BindAccessibilityCallbackWithInstance` | [`engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp:153`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp#L153) | cpp | API≥15 一次性挂 7 个带 instanceId 的回调 |
| 33 | `FindA11yNodeInfosByIdCallbackWithInstance` | [`engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp#L13) | cpp | instanceId → XComponentBase 路由样板 |
| 34 | `ARKUI_REGISTER_CALLBACK_WITH_INSTANCE` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L29) | cpp | 从 `libace_ndk.z.so` 动态取的唯一符号名 |
| 35 | `XComponentBase::GetArkUIAccessibilityServiceProvider` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:582`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L582) | cpp | API 15 分叉点：带/不带 instance 两套注册 |
| 36 | `BindAccessibilityProviderCallback` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:459`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L459) | cpp | 旧路径：挂 7 个无 instanceId 的回调 |
| 37 | `XComponentBase::ExecuteAccessibilityAction` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:917`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L917) | cpp | 回调 → shellholder 的动作转发 |
| 38 | `OHOSShellHolder::ExecuteAction` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:701`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L701) | cpp | 切 platform 线程后 `DispatchSemanticsAction` |
| 39 | `ArkuiActionsToFlutterActions` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:532`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L532) | cpp | ArkUI 动作 → `SemanticsAction` 反向映射 |
| 40 | `OHOSShellHolder::SetAccessibilityProvider` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:659`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L659) | cpp | provider 注入点，队列开始可 drain 的前提 |
| 41 | `PlatformViewOHOS::OnAccessibilityStateChange` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:912`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L912) | cpp | 开关语义 + 置 accessibleNavigation feature flag |
| 42 | `PlatformViewOHOS::SimulateTouchEvent` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:966`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L966) | cpp | 无 tap 语义时的点击兜底（合成 PointerData） |
| 43 | `PlatformViewOHOSNapi::nativeAccessibilityStateChange` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2764`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2764) | cpp | NAPI 侧无障碍开关入口 |
| 44 | `PlatformViewOHOSNapi::nativeAccessibilityAnnounce` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2780`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2780) | cpp | 播报的 NAPI 边界 |
| 45 | `PlatformViewOHOSNapi::nativeAccessibilityOnTap` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2802`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2802) | cpp | 点击的 NAPI 边界 |
| 46 | `PlatformViewOHOSNapi::nativeAccessibilityOnTooltip` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2835`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2835) | cpp | tooltip 的 NAPI 边界 |
| 47 | `PlatformViewOHOSNapi::nativeSetSemanticsEnabled` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2857`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2857) | cpp | 语义总开关的 NAPI 边界 |
| 48 | `AccessibilityChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:26` | ets | `flutter/accessibility` 通道（Dart 事件 → ArkTS） |
| 49 | `onMessage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:39` | ets | announce / tap / longPress / tooltip 四分支 |
| 50 | `onOhosAccessibilityEnabled` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:105` | ets | 通道侧开语义（main/ets 内无调用者） |
| 51 | `DefaultHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:176` | ets | 把通道消息转成 `flutter.nativeAccessibility*` |
| 52 | `announce` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:192` | ets | `nativeAccessibilityAnnounce` 调用点 |
| 53 | `onTap` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:201` | ets | `nativeAccessibilityOnTap` 调用点 |
| 54 | `onTooltip` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:219` | ets | `nativeAccessibilityOnTooltip` 调用点 |
| 55 | `accessibilityStateChangeCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:648` | ets | 系统无障碍开关变化的 ArkTS 回调 |
| 56 | `accessibility.on` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:685` | ets | 订阅 AccessibilityKit 事件 |
| 57 | `isOpenAccessibilitySync` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:952` | ets | attach 时补一次「已开启」状态 |
| 58 | `setSemanticsEnabledWithRespId` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:631` | ets | 语义开关的 ArkTS 声明（native 方法） |
| 59 | `setAccessibilityFeatures` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:663` | ets | feature flag（accessibleNavigation / boldText）下传 |
| 60 | `dispatchSemanticsAction` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:688` | ets | ArkTS 侧动作下发声明 |
| 61 | `setAccessibilityDelegate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:713` | ets | 事件回调注册（无 native 调用） |
| 62 | `accessibilityStateChange` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:728` | ets | 先通知 delegate，再 `nativeAccessibilityStateChange` |
| 63 | `if (is_ohos)` | [`engine/src/flutter/BUILD.gn:195`](../../../flutter_ohos/engine/src/flutter/BUILD.gn#L195) | gn | 把 `flutter_ohos_unittests` 挂进 `group("unittests")` |
| 64 | `executable("flutter_ohos_unittests")` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:199`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L199) | gn | 48 个 sources / 28800 行的单测目标 |
| 65 | `shared_library("flutter_ohos_app_test")` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:358`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L358) | gn | 同源码编成 .so 供非 root 设备 dlopen |
| 66 | `deps` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:269`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L269) | gn | fixtures / sources / stubs / gtest / gmock / libdart |
| 67 | `preparation_steps` | `.ci_ohos.yaml:92` | yaml | 9 个准备 step 的起点 |
| 68 | `compilation_steps` | `.ci_ohos.yaml:144` | yaml | 19 个构建 step（含 Skip unittests） |
| 69 | `test_steps` | `.ci_ohos.yaml:264` | yaml | 只有 2 个 step：初始化环境 + 并行分片 |
| 70 | `integration_gate_steps` | `.ci_ohos.yaml:276` | yaml | 只 clone 测试仓，不在本机执行 |
| 71 | `python3 "$RUNNER" "compilation"` | [`ci/compile.sh:26`](../../../flutter_ohos/ci/compile.sh#L26) | sh | 薄壳：compile.sh → runner.py compilation |
| 72 | `python3 "$RUNNER" "test"` | [`ci/test.sh:26`](../../../flutter_ohos/ci/test.sh#L26) | sh | 薄壳：test.sh → runner.py test（不被 YAML 调用） |
| 73 | `python3 "$RUNNER" "preparation"` | [`ci/prepare.sh:26`](../../../flutter_ohos/ci/prepare.sh#L26) | sh | 薄壳：prepare.sh → runner.py preparation |
| 74 | `python3 "$RUNNER" "$STAGE"` | [`ci/ohos_ci_runner.sh:151`](../../../flutter_ohos/ci/ohos_ci_runner.sh#L151) | sh | 统一入口真正执行 runner.py 的一行（本文 exit anchor） |
| 75 | `launch_shard` | [`ci/scripts/run_parallel_shards.sh:30`](../../../flutter_ohos/ci/scripts/run_parallel_shards.sh#L30) | sh | 三波错峰并行的分片启动器 |
| 76 | `SHARD=` | [`ci/scripts/run_shard_test.sh:19`](../../../flutter_ohos/ci/scripts/run_shard_test.sh#L19) | sh | 单分片：`flutter test` + 重试 + 日志 |
| 77 | `collect_engine_artifacts` | [`ci/scripts/prepare_tests.sh:110`](../../../flutter_ohos/ci/scripts/prepare_tests.sh#L110) | sh | 把 `flutter_ohos_unittests` 收进测试包 gtest 目录 |
| 78 | `compile_engine` | [`ci/scripts/compile_engine.sh:9`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L9) | sh | `./ohos` 全量 / `./ohos -t profile -g coverage` 增量 |
| 79 | `OpenHarmonyTestRunner` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/testrunner/OpenHarmonyTestRunner.ets:29` | ets | hypium TestRunner，`aa start` 拉起 TestAbility |
| 80 | `TestAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/testability/TestAbility.ets:17` | ets | `Hypium.hypiumTest(..., testsuite)` 的真正入口 |
| 81 | `FlutterRenderAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/testability/FlutterRenderAbility.ets:19` | ets | 为单测单独拉起引擎 + FlutterView 的 UIAbility |
| 82 | `FlutterRenderPage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/testability/pages/FlutterRenderPage.ets:11` | ets | 只有 `FlutterPage({viewId})` 的最小渲染页 |
| 83 | `accessibilityChannelTest` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/test/embedding/engine/systemchannels/AccessibilityChannel.test.ets:23` | ets | 41 个 `it` / 3 个 describe：Action 位序 + onMessage 分支 + DefaultHandler |
| 84 | `accessibilityChannelTest` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/ohosTest/ets/test/List.test.ets:103` | ets | 手写 import 清单里的无障碍用例注册行 |
| 85 | `SemanticsNodeTest` | [`engine/src/flutter/shell/platform/ohos/ohos_semantics_node_unittests.cpp:76`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_semantics_node_unittests.cpp#L76) | cpp | 166 个用例的 fixture，文件内自造 ArkUI setter 桩 |
| 86 | `SemanticsTreeTest` | [`engine/src/flutter/shell/platform/ohos/ohos_semantics_tree_unittests.cpp:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_semantics_tree_unittests.cpp#L22) | cpp | 82 个用例，靠 `#define private public` 直插私有成员 |
| 87 | `SemanticsBridgeTest` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge_unittests.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge_unittests.cpp#L19) | cpp | 21 个用例，`SetUp` 里强制 `is_accessibility_enabled_ = true` |
| 88 | `BindWiresAllSevenCallbacks` | [`engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility_unittests.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility_unittests.cpp#L42) | cpp | 多实例 7 回调挂载的契约用例 |
| 89 | `UpdateSemanticsQueuedUntilNotifyCreateDrains` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp:973`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L973) | cpp | 「入队 → NotifyCreate 后可见」的行为锁定 |
| 90 | `AccessibilityLifecycleAndSemanticsTree` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp:1396`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L1396) | cpp | 开关 → feature flag(1) → 事件 → `hasUpdate` 清零全链 |
| 91 | `build_hello_world_for_arkts_test` | [`ci/scripts/build_hello_world_for_arkts_test.sh:22`](../../../flutter_ohos/ci/scripts/build_hello_world_for_arkts_test.sh#L22) | sh | 把 hello_world assets 灌进 ohosTest（不在 YAML 中） |

> 说明：`ci/scripts/runner.py`、`ci/scripts/publish.py`、`engine/src/flutter/attachment/scripts/ohos.py` 是本流程三个关键 Python 文件，但校验器的「位置」列只接受 `dart/cpp/h/cc/ets/gn/yaml/sh/json5/gni/tmpl` 后缀（`.py` 无法解析），且「语言」列限定为 dart/cpp/ets/gn/yaml/sh。因此它们不进锚点表，改在正文给出实测行号：`runner.py:148`（`execute_step`）、[`runner.py:208`](../../../flutter_ohos/ci/scripts/runner.py#L208)（`execute_steps`）、[`runner.py:212`](../../../flutter_ohos/ci/scripts/runner.py#L212)（`<stage>_steps` 取值）、[`runner.py:312-313`](../../../flutter_ohos/ci/scripts/runner.py#L312-L313)（`runIf` 仅在 `PR_URL` 下生效）、[`publish.py:95`](../../../flutter_ohos/ci/scripts/publish.py#L95)（`publish_files`）、[`ohos.py:206-208`](../../../flutter_ohos/engine/src/flutter/attachment/scripts/ohos.py#L206-L208)（`--coverage` 才 ninja 两个测试目标）。

## 5. 三语言边界说明

无障碍这条流程是**三语言里边界最清晰的一条**：Dart 只产语义、C++ 包办一切与 ArkUI 的交互、ArkTS 只做开关和 Dart 事件转发。

**成对锚点（ets ↔ cpp）**

| 方向 | ets 侧 | cpp 侧 | 边界真相 |
|---|---|---|---|
| 语义开关 | `FlutterView.accessibilityStateChangeCallback` @ `FlutterView.ets:648` | `PlatformViewOHOS::OnAccessibilityStateChange` @ [`platform_view_ohos.cpp:912`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L912) | 中间过 `FlutterNapi.accessibilityStateChange`（`FlutterNapi.ets:728`）→ `nativeAccessibilityStateChange`（[`platform_view_ohos_napi.cpp:2764`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2764)）→ `SetSemanticsEnabled(true)` |
| 开局补状态 | `isOpenAccessibilitySync` @ `FlutterView.ets:952` | 同上 | attach 引擎时若系统已开无障碍，主动补发一次 true |
| feature flag | `setAccessibilityFeatures` @ `FlutterNapi.ets:663` | `PlatformViewOHOS::SetBoldText` / `SetAccessibleNavigation` @ [`platform_view_ohos.cpp:952`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L952) / `:935` | `accessibleNavigation`=1、`boldText`=8，单测断言 `flags == 1 \| 8` |
| 播报 | `DefaultHandler.announce` @ `AccessibilityChannel.ets:192` | `PlatformViewOHOSNapi::nativeAccessibilityAnnounce` @ [`platform_view_ohos_napi.cpp:2780`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2780) | `flutter.nativeAccessibilityAnnounce(holder, msg)` → `AccessibilityAnnounce` → `bridge_->Announce` |
| 点击 | `DefaultHandler.onTap` @ `AccessibilityChannel.ets:201` | `PlatformViewOHOSNapi::nativeAccessibilityOnTap` @ [`platform_view_ohos_napi.cpp:2802`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2802) | 同上链路，落到 `SendSemanticsEvent(CLICKED)` |
| tooltip | `DefaultHandler.onTooltip` @ `AccessibilityChannel.ets:219` | `PlatformViewOHOSNapi::nativeAccessibilityOnTooltip` @ [`platform_view_ohos_napi.cpp:2835`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2835) | 落到 `OnTooltip`，发 PAGE_STATE_UPDATE + ANNOUNCE 两个事件 |
| 语义总开关（通道版） | `onOhosAccessibilityEnabled` @ `AccessibilityChannel.ets:105` | `nativeSetSemanticsEnabled` @ [`platform_view_ohos_napi.cpp:2857`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2857) | 这条是**冗余路径**，main/ets 内无调用者 |

**关键判断题结论：语义树是 C++ 直连 ArkUI，不过 ArkTS。**

证据链（三条互相独立）：
1. **provider 的获取在纯 C++ 里**：`XComponentBase::GetArkUIAccessibilityServiceProvider`（[`ohos_xcomponent_adapter.cpp:582`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L582)）直接调 `OH_NativeXComponent_GetNativeAccessibilityProvider(nativeXComponent, &provider)`，再 `OH_ArkUI_AccessibilityProviderRegisterCallback[_WithInstance]` 注册回调，然后把 provider 指针交给 `OHOSShellHolder::SetAccessibilityProvider`（[`ohos_shell_holder.cpp:659`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L659)）存进 `bridge_->provider_ohos_`。全程没有 NAPI、没有 ArkTS 对象参与。
2. **ArkUI 的 7 个查询/动作回调全在 C++**：`findAccessibilityNodeInfosById` / `ByText` / `focusedAccessibilityNode` / `nextFocusAccessibilityNode` / `executeAccessibilityAction` / `clearFocusedFocusAccessibilityNode` / `getAccessibilityNodeCursorPosition`（[`ohos_xcomponent_adapter.h:60-88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L60-L88)），每个都是 `XComponentBase::Xxx` → `shellholder_ptr_->Xxx` → `bridge_->Xxx` → `SemanticsTree`，一条 3 跳的 C++ 调用链。
3. **事件出口在 C++**：`SendSemanticsEvent`（[`ohos_semantics_bridge.cpp:97`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L97)）用 `OH_ArkUI_CreateAccessibilityEventInfo` + `OH_ArkUI_SendAccessibilityAsyncEvent` 直接投给 ArkUI，不经过 `flutter/accessibility` 通道。

ArkTS 的确切职责只有三件：**(a)** 监听 `AccessibilityKit` 的 `accessibilityStateChange` 并把布尔值送进 native（开关）；**(b)** 把 Dart 经 `flutter/accessibility` 通道发来的 announce/tap/longPress/tooltip 转发给 native（事件，不是树）；**(c)** 下发 feature flag。`AccessibilityChannel` 里名字最像「树同步」的 `onOhosAccessibilityEnabled`/`onOhosAccessibilityFeatures`/`dispatchSemanticsAction`/`setAccessibilityMessageHandler` 在 `main/ets` 下**一个调用者都没有**（grep 验证），是从 Android `AccessibilityChannel` 照搬过来后未接线的历史残留。

**为什么这个边界是对的**：ArkUI 的无障碍协议是**同步拉取 + 异步事件**（`findAccessibilityNodeInfosById` 要立刻回填 elementList，所以必须同线程、同进程、无跨语言编组）。任何一次「过 ArkTS」都会引入 NAPI 编组和线程切换，而回调要求即时返回；语义树又每帧都在变，跨语言拷贝一遍开销不可接受。所以工程上唯一可行的形态就是「C++ 持有 provider + C++ 持有树」，ArkTS 只能做控制面。

## 6. 与 Android/iOS 实现的差异

| 维度 | OHOS（本仓库） | Android（`AccessibilityBridge.java` + `AccessibilityChannel.java`） | iOS（`SemanticsObject.mm` + `FlutterSemanticsScrollView.mm`） |
|---|---|---|---|
| 协议宿主 | ArkUI NDK 的 **C 接口**（`ArkUI_AccessibilityProvider` + 7 个 C 回调） | Android framework 的 **Java 类** `AccessibilityNodeProvider` / `AccessibilityNodeInfo` | UIKit 的 `UIAccessibilityElement` + `UIAccessibilityContainer`（Objective-C） |
| 桥接语言 | C++ 直连，零跨语言编组 | Java（embedding 层），JNI 只用在通道与引擎交互 | Objective-C++，与 C++ 引擎同进程混编 |
| 树的所有权 | `SemanticsTree`（C++ 自建节点池，`SemanticsNodeExtend` 复用） | `AccessibilityBridge`（Java 侧 `SemanticsNode` 对象树，逐次 rebuild） | `SemanticsObject`（ObjC 对象树，`-updateWithSemantics:`） |
| 增量策略 | 8 个脏标记（id/property/content/children/parent/scroll/rect/select），逐字段写 elementInfo | `updateSemantics` 里比对 `SemanticsNode` 后整节点重建 `AccessibilityNodeInfo` | `SemanticsObject` 内部按属性分派，UIKit 侧自动 diff |
| 坐标系 | Flutter 逻辑变换链合成 `absoluteTransform` → 4 角点变换 → AABB → **直接 int32 截断**写 `SetScreenRect`（**未乘** `system_density/flutter_dpr`） | `AccessibilityNodeInfo.setBoundsInScreen` 前会做 density 换算 | 走 UIKit 的 point 坐标系，天然同尺度 |
| 组件类型 | **16 个中文字符串常量**（`View/Text/TextInput/TextArea/Image/Scroll/Button/Link/Slider/Header/Radio/Checkbox/Toggle/SeekBar/root`）+ 每类映射规则 | `AccessibilityNodeInfo.setClassName("android.widget.Button")` 等 Android class name | 不显式建模，靠 `accessibilityTraits` |
| 动作枚举 | `ArkUI_Accessibility_ActionType`（含 SCROLL_FORWARD/BACKWARD/SET_TEXT/SET_CURSOR_POSITION）与 `SemanticsAction` **多对一/一对多** | 基本一一对应（`ACTION_CLICK` ↔ `kTap`） | `UIAccessibilityAction`，部分动作靠自定义 rotor |
| 动作描述文案 | **硬编码中文**（"向上滑动" "文本复制" "获取焦点"…，[`ohos_semantics_node.cpp:272-380`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L272-L380)） | 由系统本地化 | 由系统本地化 |
| 焦点模型 | 两套独立焦点（`focused_node_` 无障碍绿框 / `input_focused_node_` 输入光标）+ `need_request_focused_node_` 消失接续 + `focus_request_has_send_` 闩锁 | `AccessibilityBridge` 单一 `accessibilityFocusedVirtualViewId` + `inputFocusedVirtualViewId` | `UIAccessibilityFocusedElement` + `FlutterSemanticsScrollView` 承接滚动 |
| 多实例 | **必须**：进程级 provider 回调靠 `instanceId` 路由到 `XComponentBase`（API≥15） | 不需要：一 Activity 一 `AccessibilityBridge`，framework 按 window 分发 | 不需要：一 view 一 container |
| 关闭开关 | `is_accessibility_enabled_` 闸门在 `SendSemanticsEvent` 最外层 | `AccessibilityBridge.setAccessibilityEnabled` | `SemanticsObject` 侧加锁 + 引擎 `SetSemanticsEnabled` |
| 点击兜底 | `SimulateTouchEvent` 合成 PointerData（节点无 `kTap` 时） | 无此兜底，直接 `performAction` | 无此兜底 |

**最能说明「鸿蒙特有」的三点**：
1. **`kArkuiAccessibilityRootParentId = -2100000`**（[`ohos_semantics_node.h:49`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L49)）。给根节点报一个**不存在的负 parentId**，是为了让 ArkUI 认为根节点「有父但不属于本 app」，从而避免在系统层面把 Flutter 根节点当作可聚焦容器。源码注释写着 `// @TODO why? documents don't say this.`——连作者都没在文档里找到依据，这属于「对着 ArkUI 的行为试出来的魔法值」。Android/iOS 都没有这种东西。
2. **动态加载符号 + API 版本分叉**：`OH_ArkUI_AccessibilityProviderRegisterCallbackWithInstance` 是从 `libace_ndk.z.so` 用 `dlopen/dlsym` 拿的（[`ohos_xcomponent_adapter.h:29-36`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L29-L36)），因为老设备 `libace_ndk` 里没有这个符号；拿不到就退回无 instanceId 的旧回调。Android 用 `Build.VERSION.SDK_INT` 判分支，不需要 dlsym。
3. **中文动作描述**：`ArkUI_AccessibleAction` 的第二个字段是给人读的描述，OHOS 侧直接写死中文（`"向上滑动"` / `"增加"` / `"文本选择"`）。这不影响功能，但意味着读屏播报的动作名不随系统语言变化——是鸿蒙实现里一个可见的粗糙点。

**不能误判为 OHOS 特有**：`UpdateSemantics` 的签名、`SemanticsNodeUpdates` 类型、`DispatchSemanticsAction(kImplicitViewId, ...)`、`hasUpdate` 脏标记的本质（「ArkUI 还没被告知」）——这些全是上游 `PlatformView` / `SemanticsNode` 的通用契约，OHOS 只是填了实现。`AccessibilityChannel.ets` 的 `CHANNEL_NAME = "flutter/accessibility"` 与 Android 完全相同，也是上游约定。

## 7. 与其他流程的衔接

本流程只被允许引用冻结表中的 anchor_id，实际用到的：

| anchor_id | 关系 | 本文落点 |
|---|---|---|
| `H-RENDER-TO-TEXTURE` | FLOW-06 → 本文（in） | 渲染就绪（[`OHOSExternalTextureGL @ ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25)）是无障碍可用的前提之一：没有 `NotifyCreate` 就没有 `semantics_queue_` 的 drain 点，语义永远停在队列里。**注**：该 anchor 在冻结表里的正式方向是 06→09，本文按子任务要求以它表示「渲染/表面就绪」这一前置条件，语义不够严谨，已在 open_questions 记录。 |

**与其他流程的实质耦合（不新增 anchor_id，仅描述）**
- **FLOW-04 引擎启动**：`Shell::OnEngineUpdateSemantics` 是本文的线程起点；`OHOSShellHolder` 同时持有 `bridge_`（[`ohos_shell_holder.h:125`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L125)）与 `platform_view_`，是无障碍与引擎生命周期的交点。
- **FLOW-05 ArkTS 宿主**：`FlutterView` 是无障碍开关的唯一 ArkTS 入口；`FlutterEngineGroup.spawn` 造成多 XComponent，直接催生 3.4 的多实例路径。`FlutterView` 里 `accessibility.on(...)` 的注册与 `detach` 时的 `accessibility.off(...)`（`:731`）成对出现，漏一边就会泄漏监听。
- **FLOW-06 渲染与上屏**：`NotifyCreate` 既是渲染就绪点，也是语义队列的排空点——这两个职责挤在同一个函数里，是「无障碍依赖渲染」的物理证据。
- **FLOW-07 Vsync**：语义更新不参与帧调度，`UpdateSemantics` 里没有 vsync 相关逻辑；但 `SemanticsTree` 的滚动索引重算依赖 `childrenInTraversalOrder`，而后者由框架在每帧 layout 后产出，所以语义的「新鲜度」间接被帧率约束。
- **FLOW-08 输入**：`SimulateTouchEvent` 把无障碍点击降级成 PointerData 注入；坐标换算 `GetScreenToPlatformViewLayoutScale` 只在触摸路径使用、语义路径不用，这个不对称是 6 章「坐标系」一行和 open_questions 的来源。
- **FLOW-09 通道**：`flutter/accessibility` 是 19 个 system channel 之一；`AccessibilityChannel` 的 `dispatchSemanticsAction` 与 `FlutterNapi.dispatchSemanticsAction` 是同名不同层，容易混淆。

## 8. open_questions

1. `semantics_queue_` 只在 `NotifyCreate` drain；若 `provider_ohos_` 在两次 `NotifyCreate` 之间才被设置，队列不会被消费，仅打 WARNING（[`platform_view_ohos.cpp:465-468`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L465-L468)）。是刻意设计（等下次上屏）还是缺口？
2. 队列存了 `CustomAccessibilityActionUpdates` 但 drain 只用 `semantics.first`，这半边数据全仓库无消费者。自定义无障碍动作在 OHOS 侧是否根本没实现？
3. [`platform_view_ohos_unittests.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L2064) 的用例名 `UpdateSemanticsDrainsQueueWhenProviderSet` 与断言不符（只断言了初始队列为空，末尾无断言）。以测试名反推行为在这里会踩空——`ohos_semantics_node_unittests.cpp` 是不是唯一可信的契约来源？
4. `FillElementInfoWithRect` 不乘 `GetScreenToPlatformViewLayoutScale()`（该换算只在 [`ohos_touch_processor.cpp:63`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L63) 用）。自定义 DPI 下无障碍焦点框与触摸点是否错位？是否需要把 rect 也按 `system_density/flutter_dpr` 缩放？
5. `OHOSActionsUpdate` 把 `kIncrease→SCROLL_FORWARD`、`kDecrease→SCROLL_BACKWARD`（[`ohos_semantics_node.cpp:308-319`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.cpp#L308-L319)），四个 `moveCursor*` 合并成一个 `SET_CURSOR_POSITION`（注释 `@todo we don't support this`），`kShowOnScreen`/`kCustomAction`/`kDismiss` 是**空分支**。这些是 ArkUI 动作枚举不够用，还是未实现？
6. `AccessibilityChannel` 的 `onOhosAccessibilityEnabled` / `onOhosAccessibilityFeatures` / `setAccessibilityMessageHandler` / `dispatchSemanticsAction` 在 `main/ets` 下 grep 不到调用点。是否应删除，还是等某个 ArkTS 侧无障碍实现来接？
7. 契约称「`flutter/src/ohosTest/ets/test/` 合计 27328 行」，实测 `ets/test/` 为 27005 行，27328 是整个 `ohosTest/`（含 `testability/` 189 行）。统计口径需澄清。
8. 契约称 `ci/scripts/` 有 46 个 `.sh/.py`，实测顶层 37（33 sh + 4 py）、递归 66（+mac_arm64/mac_x86/windows 各 6、arkts_linter 11）。46 的口径未知。
9. 冻结的 handoff 表里没有无障碍专属 anchor_id。本文被迫用 `H-RENDER-TO-TEXTURE`（正式方向 06→09）表达「渲染就绪是无障碍前提」，建议总控补一个 `H-RENDER-TO-A11Y` 或 `H-SURFACE-TO-A11Y`。
10. `runIf` 只在设了 `PR_URL` 时生效（[`runner.py:312-313`](../../../flutter_ohos/ci/scripts/runner.py#L312-L313)），而 `.ci_ohos.yaml` 里唯一的 `runIf` 是 clang-tidy。日构建下 clang-tidy 对**全仓库** C/C++ 跑一遍，成本是否可接受？
11. `Skip unittests` step 用 `sed` 把 `testing.gni` 的 `enable_unittests` 改成 `false`（`.ci_ohos.yaml:181-185`），这是**就地改源码**。若该 step 失败或顺序变化，上游 15 万行单测会重新被编进来（或反过来污染工作树）。这种 patch-in-place 的健壮性如何保证？
12. `flutter_ohos_app_test`（[`BUILD.gn:358`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L358)）与 `flutter_ohos_unittests`（`:199`）**几乎是同一份 sources 的两遍编译**（一个 executable、一个 shared_library + `-shared -fPIC`）。是否可以用一个 target + 两种产物避免重复编译？当前 [`ohos.py:206-208`](../../../flutter_ohos/engine/src/flutter/attachment/scripts/ohos.py#L206-L208) 在 `--coverage` 时同时构建两者，构建时间翻倍。
