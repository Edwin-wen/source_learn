---
doc_id: FLOW-08
title: 输入事件：从 ArkUI XComponent 回调到 PointerDataPacket（触摸/鼠标/轴/键盘）
owner: flow-input
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "XComponent 五条回调的注册与派发链：DispatchTouchEvent / 轴事件（RegisterUIInputEventCallback）/ DispatchMouseEvent / DispatchHoverEvent / MouseWheel"
  - "OhosTouchProcessor（C++）单实例归属：XComponentBase::ohosTouchProcessor_ 成员，随 XComponent 实例走，不是全局单例"
  - "HandleTouchEvent 的 PointerData 逐字段填充、numTouchPoints 恒为 1 的设计意图、device=id 的多指语义"
  - "shouldDropTouchEvent + activeFingerIds_：鸿蒙系统重复 DOWN/UP 的兜底过滤"
  - "坐标缩放：ScaleTouchEventCoordinates + GetScreenToLayoutScale（匿名命名空间）+ PlatformViewOHOS::GetScreenToPlatformViewLayoutScale = system_density / flutter_dpr，以及 display_density_pixels 的来源"
  - "轴事件三分支：HandleAxisEvent 按 toolType 分派到 HandleScaleEvent（Ctrl+滚轮）/ HandleScrollEvent（滚轮）/ HandlePanZooomEvent（触控板）"
  - "鼠标：HandleMouseEvent / HandleMouseButtonEvent 的按键状态机、hover 改写、SendFinalMoveEventBeforeLeave 的离场补偿"
  - "HandleVirtualTouchEvent：API<20 时鼠标来源触摸转交平台视图"
  - "四张映射表：getPointerChangeForAction / getPointerChangeForMouseAction / getPointerButtonFromMouse / getPointerDeviceTypeForToolType"
  - "C++ → ArkTS 的平台视图转发：PlatformViewOnTouchEvent / PlatformViewOnAxisEvent / OnMouseEvent → napi InvokeJsMethod"
  - "线程：platform thread 即 ArkTS 主线程（napi_get_uv_event_loop），merged_platform_ui_thread 默认 kEnabled 导致 ui_runner == platform_runner"
  - "SmoothPointerDataDispatcher + ScheduleSecondaryVsyncCallback 对输入节奏的整形"
  - "键盘两条通道 flutter/keyboard（MethodChannel，Dart→OHOS 查询）与 flutter/keyevent（BasicMessageChannel+JSON，OHOS→Dart 事件）的分工，以及 flutter/keydata（二进制 embedder 通道）的第三条路"
  - "键码映射：KeyboardMap.toLogicalKey / toPhysicalKey / kOhosPlane 与 Dart 侧 kOhosToLogicalKey / LogicalKeyboardKey.ohosPlane 的对称性"
  - "鼠标光标：MouseCursorChannel 'flutter/mousecursor' → MouseCursorPlugin → pointer.setPointerStyle"
  - "与 Android（JVM MotionEvent + dispatchPointerDataPacket JNI）、iOS（UIResponder touchesBegan/dispatchTouches）的 API 级差异"
scope_out:
  - "手势识别算法（GestureArena / GestureRecognizer / DragGestureRecognizer 等）全部在上游框架层，本流程到 PointerDataPacket（及 PointerDownEvent 生成边界）为止"
  - "语义（SemanticsAction / 无障碍节点）属 FLOW-10；本文只在 SimulateTouchEvent 与无障碍点击的关系处一句带过"
  - "PlatformView 的自绘与控制权转移：TouchEventProcessor（ets，824 行）把事件分发给 ArkUI 节点、EmbeddingNodeController.postEvent、affineTransform 修正，属 FLOW-09；本文只交代边界与入口锚点"
  - "ets 侧 OhosTouchProcessor（66 行，PlatformView 内部控件自用，onTouchEvent 方法体为空）不展开，一句话定性"
  - "Android/iOS 的完整输入实现（MultiPointer / trackMotionEvents / 惯性滚动）不逐行对比，只对比入口 API 与映射表"
  - "鸿蒙 SDK 头 ace/xcomponent/native_interface_xcomponent.h 不在本树：OH_NativeXComponent_TouchEvent 的 touchPoints[] 固定长度、timeStamp 单位均为 unverifiable"
entry_anchor: "OhosTouchProcessor @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20"
exit_anchor:  "OhosTouchProcessor::BuildScaledAxisPacket @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:92"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-ARKTS-TO-INPUT"
    from: "napi 反向 InvokeJsMethod 把打包好的触摸/鼠标/轴事件数组打回 ArkTS：PlatformViewOHOSNapi::FlutterViewOnTouchEvent @ engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495（同族 FlutterViewOnMouseEvent @ :532、FlutterViewOnAxisEvent @ :569），由 PlatformViewOHOS::OnTouchEvent @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:833 发起"
    to:   "FlutterNapi.onTouchEvent @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074 → TouchEventProcessor.postTouchEvent @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/TouchEventProcessor.ets:474（该分支终点属 FLOW-09）"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-VSYNC-TO-INPUT"
    from: "二级 vsync 回调通路：Engine::ScheduleSecondaryVsyncCallback @ engine/src/flutter/shell/common/engine.cc:585 → VsyncWaiter::ScheduleSecondaryCallback @ engine/src/flutter/shell/common/vsync_waiter.cc:53（OHOS 侧 AwaitVSync 由 FLOW-07 的 VsyncWaiterOHOS 实现）"
    to:   "SmoothPointerDataDispatcher::DispatchPacket @ engine/src/flutter/shell/common/pointer_data_dispatcher.cc:28 依赖它释放 pending_packet_；同时触摸上下行会反向投票给 vsync：OhosTouchProcessor::VsyncVotingTouchValue @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:674 → OhosVsyncVotingMgr::VoteTouchValue @ engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:97"
unverifiable:
  - "OH_NativeXComponent_TouchEvent 的 touchPoints[] 数组长度（多指上限）：ace/xcomponent/native_interface_xcomponent.h 不在本树，test_stubs/ 里也没有该结构体桩；只能确认 cpp 侧不校验边界（ohos_touch_processor.cpp:78 与 :210 都直接 `for (i < numPoints)` 索引），真实上限由系统侧决定"
  - "OH_NativeXComponent_TouchEvent.timeStamp 的单位：本树无头文件。C++ 侧写 pointerData.time_stamp = timeStamp / MSEC_PER_SECOND（ohos_touch_processor.cpp:286，MSEC_PER_SECOND=1000），而 Dart 侧按微秒解读（platform_dispatcher.dart:491 `Duration(microseconds: ...)`）。若鸿蒙给的是纳秒则换算正确，若给的是微秒则差 1000 倍 —— 无法在本树判定"
  - "OH_NativeXComponent_TouchEvent.deviceId 与 id 的语义差异：C++ 用 id 当 device（:293）而把 deviceId 只塞进序列化包（:208），未使用 deviceId 作设备标识。两者在系统侧是否等同不可知"
  - "OH_NativeXComponent_GetTouchEventSourceType / GetTouchPointToolType / GetTouchPointTiltX / GetTouchPointTiltY / GetMouseEvent / RegisterUIInputEventCallback / SetNeedSoftKeyboard 的实现与线程保证：全是 NDK，头与实现均不在本树"
  - "OH_ArkUI_PointerEvent_GetX/GetY/GetWindowX/GetWindowY/GetDisplayX/GetDisplayY、OH_ArkUI_UIInputEvent_GetEventTime/GetToolType、OH_ArkUI_AxisEvent_GetVerticalAxisValue/HorizontalAxisValue/PinchAxisScaleValue、OH_ArkUI_UIInputEvent_GetModifierKeyStates 的返回单位与坐标系：SDK 头不在本树；代码里靠 libace_ndk.z.so 的 dlsym（ohos_touch_processor.cpp:348-357）按 API 版本 14/15/17 动态加载"
  - "pointer.setPointerStyle / pointer.setPointerVisibleSync（@ohos.multimodalInput.pointer）的真实生效范围：SDK 的 .d.ts 不在本树，只能看到调用点与回调"
  - "重复 DOWN/UP 过滤的真实触发率：shouldDropTouchEvent 注释（ohos_touch_processor.cpp:238-246）说鸿蒙多指时会连续给同 id 的 down/up，但本树无设备、无 out/，无法测量丢弃比例"
  - "@kit.InputKit 的 KeyCode 完整取值表与 event.intentionCode / event.keySource / event.isCapsLockOn / event.isNumLockOn 的可用性（不同 API 版本字段存在性不同，代码里用 `!== undefined` 兜底）：SDK 声明不在本树"
  - "端到端延迟数字：无 out/、无设备，HandleTouchEvent / HandleTouchEventUI / Shell::OnPlatformViewDispatchPointerDataPacket / SmoothPointerDataDispatcher::DispatchPacket 四条 TRACE_EVENT 均无法实抓，本文所有延迟结论都是结构性推断"
open_questions:
  - "merged_platform_ui_thread 默认 kEnabled（settings.h:388）意味着 PlatformView 的 OnTouchEvent、napi InvokeJsMethod、UI 线程的 build/layout/paint 全在**同一个 ArkTS 主线程**上串行（ohos_shell_holder.cpp:225 让 ui_runner = platform_runner，且 :161 的 ThreadHost mask 不含 kUi，物理上就没有 ui 线程）。那么一帧 build 期间到来的触摸事件只能在 OS 消息队列里排队，等这一帧完整跑完（含 Dart 的 build+layout+paint）才被处理。这是「输入延迟 = 1 帧」还是「输入延迟 = 1 帧 + 排队抖动」？本树无注释说明这样取舍的量化依据。"
  - "同上，合并线程让 Shell::OnPlatformViewDispatchPointerDataPacket 里的 `FML_DCHECK(task_runners_.GetPlatformTaskRunner()->RunsTasksOnCurrentThread())`（shell.cc:1170）与紧随其后的 `PostTask(GetUITaskRunner(), ...)`（shell.cc:1172）变成**同线程自我投递**：packet 被塞进平台线程自己的队列尾，要等当前这轮消息处理完才跑。而 FML_CHECK 在 OHOS 不 abort（logging.cc:284 的 KillProcess 只打 HILOG_ERROR），所以这条 DCHECK 即使不成立也静默通过。这是有意（保证输入与 build 的先后顺序）还是遗留？"
  - "HandleTouchEvent 里 `const int numTouchPoints = 1;`（ohos_touch_processor.cpp:280）—— 每个触摸事件只产生**一条** PointerData，多指信息全部塞进 packagePacketData 的序列化包（:187）走 ArkTS 分支，而 native 分支只看主事件。这意味着：多指时 Flutter 框架层看到的是一串独立的 device（device = touchEvent->id，:293），而不是一个 packet 里的多个 pointer。上游 PointerDataPacket 本来支持一包多指（Android 就是这么用的，AndroidTouchProcessor.java:170-224），OHOS 主动放弃了。为什么？"
  - "接上一条：既然 device 用的是 touchEvent->id，而鸿蒙的手指 id 是否单调/可复用未定（toolType 也从 index 0 取，:305 固定取第 0 个点）。若第二根手指的 id 复用已 UP 的 id，PointerDataPacketConverter 的 states_ 里残留状态会让新 DOWN 被当作 hover→down（converter.cc:186-214）。shouldDropTouchEvent 只挡重复 DOWN/UP，不挡 id 复用。这是缺口还是鸿蒙保证 id 不复用？"
  - "PointerDataPacketConverter 会在 kDown 时合成 kAdd（pointer_data_packet_converter.cc:163/186），但 OHOS **从不发 kRemove**（全树 `grep kRemove ohos_touch_processor.cpp` 为空）。于是每次抬手后 states_[device] 只把 is_down 置 false、条目不清除（converter.cc 的 kUp 分支）。触摸设备不会产生 hover，所以平时看不出来；但一旦出现「同 device 的 hover」（例如 PC 兼容模式下 toolType 报成 MOUSE 却走了 HandleTouchEvent 分支）就会命中 `FML_DCHECK(!state.is_down)` 与残留 state。是否需要补 kRemove？"
  - "HandleTouchEvent 里 toolType 固定取 `OH_NativeXComponent_GetTouchPointToolType(component, 0, &toolType)`（:305），只取第 0 个触点。多指混合输入（一指手指 + 一支笔）时所有触点都会被判成第 0 指的 DeviceKind。这是 API 限制（拿不到逐点 toolType）还是漏读？"
  - "坐标缩放是**双份**的：native 分支（HandleTouchEvent）把 XComponent 坐标**原样**写进 physical_x/physical_y 不做 GetScreenToLayoutScale 缩放（:288-289），只有 ArkTS 分支才缩放（PlatformViewOnTouchEvent :657-658 调 ScaleTouchEventCoordinates）。所以两条分支的坐标系不同：native 交给 Flutter 的是物理像素（框架再除 devicePixelRatio，converter.dart:74），ArkTS 交给平台视图的是 layout 像素。注释（ohos_touch_processor.cpp:44-53）只说「packets must carry layout pixels」，没说 native 分支为何不缩放。这是有意还是同一 bug 的两套修法？"
  - "GetScreenToLayoutScale 返回 system_density / flutter_dpr（platform_view_ohos.cpp:359-369），而 ArkTS 侧 decodeTouchPacket 又除了一次 `display.getDefaultDisplaySync().densityPixels`（TouchEventProcessor.ets:231-234）。也就是说 C++ 乘 system_density/flutter_dpr、ETS 除 system_density，净效果是 /flutter_dpr —— 恰好等于 Flutter 逻辑坐标。这个「相乘再相除」的接力是否有更直接写法？当前设计把 DPR 的知识分散在 C++ 与 ETS 两侧，任一侧改密度语义就会静默错位。"
  - "HandleAxisEvent 在 `apiVersion_ < 15` 时直接 return（:371-381），滚动改由 ArkTS 的 PanGesture 走 nativeXComponentDispatchMouseWheel → OnDispatchMouseWheelEvent（ohos_xcomponent_adapter.cpp:833）这条老路，且用 `g_resizeRate = 0.8`、`g_scrollDistance` 两个**全局变量**（:25-27）做增量差分与坐标缩放。这两个全局量在多窗口/多 XComponent 下是共享的（g_scrollDistance 只在 actionUpdate 与 else 分支重置，:845-858），滚动会不会串窗口？"
  - "OnDispatchMouseWheelEvent 里 `if (g_isMouseLeftActive) return;`（:839）—— 左键按下时丢弃滚轮。这是为了「拖拽时不滚动」，但 g_isMouseLeftActive 是全局 bool（:25），多窗口下 A 窗口按住左键会让 B 窗口的滚轮失效。是否有意为之？"
  - "HandleMouseEvent 里 hover 的判定是 `mouseEvent.button == OH_NATIVEXCOMPONENT_NONE_BUTTON && change == kMove`（:874-879），即「无按键的移动」一律当 hover。但手柄/触控板的轴事件也会流向这里（HandleScaleEvent 走 kPanZoom*，HandleScrollEvent 走 kHover + kScroll signal，:542-543），两条路径的 kind 一个是 kTrackpad 一个是 kMouse。同一物理设备（触控板）在滚动与捏合时被报成两种 DeviceKind，框架侧会当成两个设备吗？"
  - "SendFinalMoveEventBeforeLeave（:723）为了触发 MouseTracker 的 exit，把坐标推到窗口边界外 0.1（MOUSE_BOUNDARY_OFFSET，:29），而 HandleMouseEvent 在 isLeave 时又把 physical_x/y 覆写成 -1（:855-856）。两处「离场坐标」不一致（边界外 0.1 vs -1），MouseTracker 依赖哪一个？"
  - "滚轮路径的 change 落到 kCancel（MOUSE_NONE → default，:139-140）而 signal_kind = kScroll。当前无害（pointer_data_packet_converter.cc:47 的 kNone 前置判断与 converter.dart:83 的 signalKind switch 都先看 signal，signal 非 None 时 change 被忽略），但这是靠分支顺序而非显式契约保住的：HandleScrollEvent（:542-543）自己写 change = kHover，OnDispatchMouseWheelEvent 这条路写出来却是 kCancel。同一语义两条路给出不同 change，是否该统一或显式注释「signal_kind 非 None 时 change 无意义」？"
  - "键盘有**三条**并行通道：flutter/keyboard（MethodChannel，仅 getKeyboardState，KeyboardChannel.ets:20）、flutter/keyevent（BasicMessageChannel+JSON，完整按键，KeyEventChannel.ets:27）、flutter/keydata（二进制 embedder 通道，KeyData.ets:15 → platform_dispatcher.dart:81）。KeyboardManager.onKeyEvent（KeyboardManager.ets:58）同时喂 keyEmbedderResponder（走 keydata）和 keyEventChannel（走 keyevent），即**每个按键发两遍**。Dart 侧 KeyEventManager 的 _transitMode 会因先收到 keydata 而定为 keyDataThenRawKeyData（hardware_keyboard.dart:1080），随后 handleRawKeyMessage（:1154）又把 keyevent 那一路当 raw 处理 —— 双份事件不会重复触发吗？还是框架侧靠 embedder API 的 handled 语义去重？"
  - "KeyEventChannel.encodeKeyEvent 把 `message.set(\"flags\", keyEvent.event.keyText)`（KeyEventChannel.ets:72）—— flags 字段塞的是 **keyText 字符串**，而 Android 的 flags 是整型 modifier 位掩码。Dart 侧 RawKeyEventDataOhos 构造函数只读 type/keyCode/deviceId/character（raw_keyboard_ohos.dart:56-64、raw_keyboard.dart:410-416），根本不读 flags，所以这个错位目前无害。是历史遗留还是给未来留的？"
  - "KeyEmbedderResponder.getLogicalKey（:77-84）在 KeyboardMap 查不到时回退到 `keyCode | kOhosPlane`（kOhosPlane = 0x01900000000，KeyboardMap.ets:607），与 Dart 侧 `LogicalKeyboardKey(_keyCode | LogicalKeyboardKey.ohosPlane)`（raw_keyboard_ohos.dart:140，ohosPlane 同样 0x01900000000，keyboard_key.g.dart:350）对称。但**两侧各有一张表**：ets 的 KeyboardMap.toLogicalKey（:53，约 200 条）与 dart 的 kOhosToLogicalKey（keyboard_maps.g.dart:542）。两张表由谁生成、是否保证同步？表不一致时会出现「框架的 logicalKey 与 embedder 报的 logicalKey 不同」。"
  - "MouseCursorPlugin.resolveSystemCursor（:77-138）把大量 Flutter cursor kind 折叠成 pointer.PointerStyle.DEFAULT（alias/allScroll/basic/cell/contextMenu/noDrop/wait 全部 → DEFAULT），且 'none' 分支走 setPointerVisibleSync(false)（:49-56）而 destroy 又强制 setPointerVisibleSync(true)（:146）。多窗口下窗口 A destroy 会把全局光标设为可见，影响窗口 B。这是平台 API 粒度问题还是可以按窗口修？"
  - "OhosTouchProcessor 的成员 accumulatedPanX_/accumulatedPanY_/accumulatedScale_/lastMouseX_/lastMouseY_/mouse_button_state_/activeFingerIds_ 都是**每 XComponent 一份**（作为 XComponentBase 成员 ohosTouchProcessor_，ohos_xcomponent_adapter.h:113），但 HandleAxisEvent 里 deviceId 来自系统（dynamicGetDeviceId_），重连设备后 accumulated 值不会重置（只在 UI_TOUCH_EVENT_ACTION_DOWN 重置，:430-431/:575-577）。如果系统漏发 DOWN，累计值会带着上一轮的残留继续累加。是否需要超时重置？"
  - "HandleVirtualTouchEvent（:922）在 apiVersion_ >= 20 时直接 return（:926-930），因为 API20 起鼠标可以直接走 HandleMouseEvent。这意味着 API<20 的设备上，鼠标来源的触摸被转成「虚拟触摸」喂给平台视图，而 API>=20 走真鼠标事件 —— 同一次点击在不同 API 版本上，平台视图收到的事件类型不同（TouchEvent vs MouseEvent）。下游 FLOW-09 是否对两种都做了适配？本流程只能确认分流点在 ohos_xcomponent_adapter.cpp:781-787。"
---

## 1. 一句话总览

手指按下时，**ArkUI 的 XComponent 子系统**在自己的线程上调 `XComponentBase::OnDispatchTouchEvent`（[`ohos_xcomponent_adapter.cpp:753`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L753)），后者用 `OH_NativeXComponent_GetTouchEvent` 把 C 结构体 `OH_NativeXComponent_TouchEvent` 抄出来，交给**每个 XComponent 各持一份**的 `OhosTouchProcessor`；`HandleTouchEvent`（[`ohos_touch_processor.cpp:271`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L271)）先做重复事件过滤、再填一条 `PointerData`、再 `DispatchPointerDataPacket` 交给 `Shell`（platform runner 上同步调用，但 `Shell` 会 `PostTask` 到 UI runner——**因默认合并线程，两者是同一条线程，故实际是同线程排队**，见 3.9），随后**依次**做三件事：给 vsync 投票、投一个 UI 线程的 DFX 打点、把同一份数据重新序列化成字符串数组经 napi 打回 ArkTS 供平台视图使用（`:330` → `:335` → `:336`，严格顺序，非并行）。三角映射表（action→Change、toolType→DeviceKind、button→PointerButtonMouse）就在这一层完成，越界一律降级（未知 action→kCancel，未知 toolType→kTouch，未知 button→Primary）。

---

## 2. 时序图

### 2.1 触摸主链（native → Flutter 框架）

```mermaid
sequenceDiagram
    autonumber
    participant ARKUI as ArkUI/XComponent<br/>(系统侧)
    participant XC as XComponentBase<br/>(ohos_xcomponent_adapter.cpp)
    participant OTP as OhosTouchProcessor<br/>(ohos_touch_processor.cpp)
    participant PV as PlatformViewOHOS<br/>(platform_view_ohos.cpp)
    participant SH as Shell<br/>(shell.cc)
    participant ENG as Engine / RuntimeController
    participant DART as Dart<br/>(platform_dispatcher.dart)
    participant NAPI as PlatformViewOHOSNapi<br/>(napi)
    participant ETS as FlutterNapi → TouchEventProcessor<br/>(ArkTS, FLOW-09)

    ARKUI->>XC: DispatchTouchEventCB(component, window)<br/>ohos_xcomponent_adapter.cpp:252
    XC->>XC: 遍历 xcomponetMap_ 匹配 nativeXComponent_<br/>ohos_xcomponent_adapter.cpp:255-259
    XC->>XC: OnDispatchTouchEvent(component, window)<br/>ohos_xcomponent_adapter.cpp:753
    XC->>XC: OH_NativeXComponent_GetTouchEvent → touchEvent_<br/>ohos_xcomponent_adapter.cpp:756
    XC->>XC: OH_NativeXComponent_GetTouchEventSourceType<br/>ohos_xcomponent_adapter.cpp:769
    alt sourceType == MOUSE
        XC->>OTP: HandleVirtualTouchEvent(...)<br/>ohos_xcomponent_adapter.cpp:782 → ohos_touch_processor.cpp:922
    else 手指/笔
        XC->>OTP: HandleTouchEvent(shellholderId, component, &touchEvent_)<br/>ohos_xcomponent_adapter.cpp:785 → ohos_touch_processor.cpp:271
    end
    OTP->>OTP: shouldDropTouchEvent() 重复 DOWN/UP 过滤<br/>ohos_touch_processor.cpp:247
    OTP->>OTP: getPointerChangeForAction() / getPointerDeviceTypeForToolType()<br/>ohos_touch_processor.cpp:115 / :162
    OTP->>OTP: 填 PointerData（numTouchPoints = 1）<br/>ohos_touch_processor.cpp:280-325
    OTP->>PV: DispatchPointerDataPacket(packet)<br/>ohos_touch_processor.cpp:327
    PV->>SH: delegate_.OnPlatformViewDispatchPointerDataPacket<br/>platform_view.cc:35
    SH->>SH: FML_DCHECK(platform runner) + PostTask(UI runner)<br/>shell.cc:1170-1178
    SH->>ENG: Engine::DispatchPointerDataPacket<br/>engine.cc:469
    ENG->>ENG: SmoothPointerDataDispatcher::DispatchPacket<br/>pointer_data_dispatcher.cc:28
    ENG->>DART: PointerDataPacketConverter::Convert → PointerDataPacket<br/>pointer_data_packet_converter.cc:19
    DART->>DART: PointerEventConverter → PointerDownEvent<br/>converter.dart:54
    Note over OTP,ARKUI: 以下三步在 DispatchPointerDataPacket 之后<b>顺序</b>执行（正文 3.3 第 5-8 步）
    OTP->>OTP: VsyncVotingTouchValue(...)<br/>ohos_touch_processor.cpp:330 → :674
    OTP->>NAPI: PlatformViewOnTouchEvent → OnTouchEvent<br/>ohos_touch_processor.cpp:637 → platform_view_ohos.cpp:833
    NAPI-->>ETS: InvokeJsMethod("onTouchEvent")<br/>platform_view_ohos_napi.cpp:495 → FlutterNapi.ets:1074
```

### 2.2 轴 / 鼠标三条旁路

```mermaid
flowchart LR
    AX["DispatchAxisEventCB<br/>ohos_xcomponent_adapter.cpp:262"] --> AX2["XComponentBase::OnDispatchAxisEvent<br/>ohos_xcomponent_adapter.cpp:790"]
    AX2 --> AX3["OhosTouchProcessor::HandleAxisEvent<br/>ohos_touch_processor.cpp:363"]
    AX3 -->|"toolType == MOUSE 且 Ctrl 按下"| SC["HandleScaleEvent<br/>ohos_touch_processor.cpp:407"]
    AX3 -->|"toolType == MOUSE"| SR["HandleScrollEvent<br/>ohos_touch_processor.cpp:502"]
    AX3 -->|"触控板"| PZ["HandlePanZooomEvent<br/>ohos_touch_processor.cpp:556"]
    SC --> PK1["PointerData kPanZoomStart/Update/End<br/>kind = kTrackpad"]
    SR --> PK2["PointerData kHover + kScroll<br/>kind = kMouse"]
    PZ --> PK3["PointerData kPanZoom* + pinch scale<br/>kind = kTrackpad"]
    SC --> AXPK["BuildScaledAxisPacket<br/>ohos_touch_processor.cpp:92 (8 字段)"]
    PZ --> AXPK
    SR --> PAX["PlatformViewOnAxisEvent<br/>ohos_touch_processor.cpp:482"]
    AXPK --> PAX
    PAX --> ETSAX["OnAxisEvent → platform_view_ohos_napi.cpp:569 → FlutterNapi.onAxisEvent<br/>FlutterNapi.ets:1094 (仅 API>=20)"]

    MO["DispatchMouseEventCB<br/>ohos_xcomponent_adapter.cpp:274"] --> MO2["XComponentBase::OnDispatchMouseEvent<br/>ohos_xcomponent_adapter.cpp:804"]
    MO2 --> MO3["OhosTouchProcessor::HandleMouseEvent<br/>ohos_touch_processor.cpp:821"]
    MO3 --> MO4["HandleMouseButtonEvent 按键状态机<br/>ohos_touch_processor.cpp:783"]
    MO3 --> MO5["DispatchPointerDataPacket (kMouse)"]

    HV["DispatchHoverEventCB<br/>ohos_xcomponent_adapter.cpp:284"] --> HV2["OnDispatchMouseLeaveEvent<br/>ohos_xcomponent_adapter.cpp:296"]
    HV2 --> HV3["HandleMouseEvent(isLeave=true)"]
    HV3 --> HV4["SendFinalMoveEventBeforeLeave<br/>ohos_touch_processor.cpp:723"]

    WH["FlutterPage PanGesture<br/>FlutterPage.ets:264 → FlutterView.onMouseWheel<br/>FlutterView.ets:1338 → nativeXComponentDispatchMouseWheel"] --> WH2["XComponentAdapter::OnMouseWheel<br/>ohos_xcomponent_adapter.cpp:144"]
    WH2 --> WH3["OnDispatchMouseWheelEvent<br/>ohos_xcomponent_adapter.cpp:833 (仅 API<15)"]
```

---

## 3. 分阶段正文

### 3.1 三个「名字极像、职责完全不同」的东西

这是本流程最容易踩的坑，先钉死：

| 名字 | 语言 | 路径 | 职责 | 属于 |
| --- | --- | --- | --- | --- |
| `OhosTouchProcessor` | cpp | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L20) | **本流程主干**。ArkUI XComponent 原始事件 → `PointerDataPacket`（给 Flutter 框架）+ 字符串数组（给 ArkTS 平台视图） | FLOW-08（本文） |
| `TouchEventProcessor` | ets | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/TouchEventProcessor.ets:213` | **反方向**：把 C++ 打回来的字符串包解析成 `CustomTouchEvent`，按 `DVModel` 的 `left/top/affineTransform` 变换后 `nodeController.postEvent()` 分发给 ArkUI 的 PlatformView；`postTouchEvent` @ `:474` | FLOW-09 |
| `OhosTouchProcessor`（同名 .ets） | ets | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/OhosTouchProcessor.ets:14` | PlatformView 内部控件自用。66 行，`onTouchEvent(event, transformMatrix)` 的**方法体是空的**（`:25-27`），只贡献了 `PointerChange`/`PointerDeviceKind`/`PointerSignalKind` 三个枚举（`:29-65`） | FLOW-09 |

**为什么这么设计**：C++ 需要的是「原始事件 → 框架标准结构」的低延迟转换，不能碰 ArkUI 视图树；ArkTS 需要的是「框架标准结构 → 平台视图能消费的 ArkUI 事件」，必须知道视图布局。两边共享的只有一段字符串协议（`packagePacketData` 的序列化格式），这层协议是唯一的耦合面。

**常见误解**：
- ❌「`OhosTouchProcessor` 是全局单例」。不是。它是 `XComponentBase` 的成员 `ohosTouchProcessor_`（[`ohos_xcomponent_adapter.h:113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L113)），每个 XComponent 实例一份。所以 `activeFingerIds_`、`mouse_button_state_`、`accumulatedPan*` 都是**每实例**状态。
- ❌「ets 的同名 `OhosTouchProcessor` 是 C++ 那个的 ArkTS 封装」。完全无关，它连事件都没处理（空方法体）。它被 `PlatformViewWrapper.ets:8`（`setTouchProcessor` @ `:41`）与 `FlutterMutatorView.ets:14` 引用，仅此而已。

---

### 3.2 XComponent 回调链：五条注册、五条派发

**做什么**：`XComponentAdapter`（进程级单例，`GetInstance()`）维护 `std::map<std::string, XComponentBase*> xcomponetMap_` + `recursive_mutex`。每个 `XComponentBase::SetNativeXComponent` 时绑一次回调（[`ohos_xcomponent_adapter.cpp:552`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L552)）：

| 回调 | 绑定处 | 注册 API | 派发入口 | 转发到 | 落到 processor |
| --- | --- | --- | --- | --- | --- |
| 触摸 | `:329` `callback_.DispatchTouchEvent = DispatchTouchEventCB;` | `OH_NativeXComponent_RegisterCallback` @ `:558` | `DispatchTouchEventCB` @ `:252` | `OnDispatchTouchEvent` @ `:753`（h:51） | `HandleTouchEvent` / `HandleVirtualTouchEvent` |
| 鼠标 | `:330` `mouseCallback_.DispatchMouseEvent = DispatchMouseEventCB;` | `OH_NativeXComponent_RegisterMouseEventCallback` @ `:562` | `DispatchMouseEventCB` @ `:274` | `OnDispatchMouseEvent` @ `:804`（h:55） | `HandleMouseEvent` |
| 悬停离开 | `:331` `mouseCallback_.DispatchHoverEvent = DispatchHoverEventCB;` | 同上 | `DispatchHoverEventCB` @ `:284` | `OnDispatchMouseLeaveEvent` @ `:296`（h:57） | `HandleMouseEvent(isLeave=true)` |
| 轴 | 无 callback 结构体字段 | `OH_NativeXComponent_RegisterUIInputEventCallback` @ `:570`（`ARKUI_UIINPUTEVENT_TYPE_AXIS`） | `DispatchAxisEventCB` @ `:262` | `OnDispatchAxisEvent` @ `:790`（h:52） | `HandleAxisEvent` |
| 滚轮（API<15 老路） | 无 | 由 ArkTS `PanGesture` 触发 | `XComponentAdapter::OnMouseWheel` @ `:148` | `OnDispatchMouseWheelEvent` @ `:833` | `HandleMouseEvent(offsetY=scrollY)` |

五个 `*CB` 函数体是同一个模式：加锁 → 遍历 `xcomponetMap_` → 用 `it.second->nativeXComponent_ == component` 认领 → 调用成员。注意是 `for (auto it : ...)` **不 break**（[`ohos_xcomponent_adapter.cpp:255-259`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L255-L259)），靠 nativeXComponent_ 指针唯一性去重，而不是靠 break。

**关键锚点**：[`ohos_xcomponent_adapter.cpp:252`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L252) / `:262` / `:274` / `:284` / `:329` / `:558` / `:570` / `:753` / `:790` / `:804` / `:833`；头文件接口 [`ohos_xcomponent_adapter.h:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L51) / `:52` / `:55` / `:57`。

**为什么这么设计**：XComponent 的 C 回调**不带 userdata**（只有 `component` + `window`），所以必须靠「回调里反查 map」把 `void*` 世界接回 C++ 对象世界。用 `component` 指针当 key 是唯一可行解。

**常见误解**：
- ❌「回调直接调 `OhosTouchProcessor`」。中间隔了一层 `XComponentBase`，而 `XComponentBase` 会做**引擎附着检查**：`if (!is_engine_attached_ || !is_surface_present_) return;`（`:762`）。surface 没就绪时触摸被**静默丢弃**，只在 LOGE 里留一行。
- ❌「鼠标滚轮也走轴回调」。API≥15 才走 `DispatchAxisEventCB`；API<15 时 `HandleAxisEvent` 自己早退（[`ohos_touch_processor.cpp:371-381`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L371-L381)），滚动实际来自 ArkTS 的 `PanGesture`（`FlutterPage.ets:264` → `FlutterView.onMouseWheel` @ `FlutterView.ets:1338` → napi `nativeXComponentDispatchMouseWheel` @ [`platform_view_ohos_napi.cpp:2338`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2338)）。

---

### 3.3 `HandleTouchEvent`：一条 PointerData 的 20 个字段

**做什么**（[`ohos_touch_processor.cpp:271-337`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L271-L337)，按执行顺序）：

1. `shouldDropTouchEvent`（`:247`）过滤重复 DOWN/UP —— 见 3.4。
2. `FML_TRACE_EVENT("flutter", "HandleTouchEvent", "timeStamp", ...)`（`:278`）打点。
3. **`const int numTouchPoints = 1;`**（`:280`）—— 固定 1 条 PointerData，多指信息不进 native 包。
4. 逐字段填 `PointerData`：
   - `embedder_id = touchEvent->id`（`:285`）、`device = touchEvent->id`（`:293`）—— **用触摸点 id 当设备号**，实现「每指一个 device」。
   - `time_stamp = timeStamp / 1000`（`:286`）—— 单位见 open_questions。
   - `change = getPointerChangeForAction(type)`（`:287`）。
   - `physical_x/y = touchEvent->x/y`（[`ohos_touch_processor.cpp:288-289`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L288-L289)）—— **未做 layout 缩放**（见 open_questions）。
   - `physical_delta_x/y = 0`、`pan_delta_x/y = 0` —— 注释说明由 `pointer_data_packet_converter.cc` 生成（[`ohos_touch_processor.cpp:290`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L290)、`:318`）。
   - `pointer_identifier = 0`（[`ohos_touch_processor.cpp:295`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L295)）—— 同样由 converter 生成（[`pointer_data_packet_converter.cc:435`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L435) `UpdatePointerIdentifier`）。
   - `signal_kind = kNone`（[`ohos_touch_processor.cpp:297`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L297)）—— 注释「XComponent not support Scroll」。
   - `pressure = force`，`pressure_max = 1.0`，`pressure_min = 0.0`（[`ohos_touch_processor.cpp:300-302`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L300-L302)）。
   - `kind = getPointerDeviceTypeForToolType(toolType)`（[`ohos_touch_processor.cpp:310`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L310)），`toolType` 来自 `OH_NativeXComponent_GetTouchPointToolType(component, 0, ...)`（[`ohos_touch_processor.cpp:305`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L305)，**只取第 0 点**）。
   - **PC 兼容模式补丁**：`if (change == kDown || change == kMove) buttons = kPointerButtonTouchContact;`（[`ohos_touch_processor.cpp:312-315`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L312-L315)）—— 因为 kind 可能被报成 kMouse，不补的话框架认为「无按键按下」。
   - `size = touchEvent->size`（[`ohos_touch_processor.cpp:322`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L322)，指腹接触面积）、`scale = 1.0`、`rotation = 0.0`。
5. `packet->SetPointerData(0, pointerData)`（[`ohos_touch_processor.cpp:325`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L325)）→ **`DispatchPointerDataPacket`**（[`ohos_touch_processor.cpp:327`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L327)）→ `Shell`。
6. **`VsyncVotingTouchValue`**（[`ohos_touch_processor.cpp:330`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L330) → `:674`）：UP 时投 `TOUCH_TYPE_UP` 并额外延迟 3 秒投 `TOUCH_TYPE_UP_3_SEC_AFTER`（[`ohos_touch_processor.cpp:694-707`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L694-L707)），DOWN 时投 `TOUCH_TYPE_DOWN`（[`ohos_touch_processor.cpp:710`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L710)）。两者都 `RunTask(OhosThreadType::kIO, ...)`。
7. **DFX 第二打点**：`RunTask(OhosThreadType::kUI, ...)` 里再打一条 `HandleTouchEventUI`（[`ohos_touch_processor.cpp:332-335`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L332-L335)），用同一 `timeStamp` 串起「采集 → UI 线程」的延迟。
8. **`PlatformViewOnTouchEvent`**（[`ohos_touch_processor.cpp:336`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L336) → `:637`）：缩放坐标 + 测 tilt + `packagePacketData` + `OnTouchEvent` 给 ArkTS。

**坐标缩放为什么必须做**（[`ohos_touch_processor.cpp:637-672`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L637-L672)）：

- XComponent 给的是**物理屏幕像素**；ArkTS 的 PlatformView 节点是**从 Flutter 逻辑尺寸布局出来的**（逻辑值当 vp 用，乘系统密度），再按 `flutter_dpr / system_density` 合成。
- ArkTS 侧解析转发包时用**系统密度**做 vp2px（`TouchEventProcessor.ets:231-234` 除 `display.getDefaultDisplaySync().densityPixels`），所以包里的数必须是 **layout 像素**。
- 当 `flutter/displaymetrics` 的 `updateDpiScale` 让 Flutter DPR 偏离系统密度时，物理像素 ≠ layout 像素，必须映射。正常情况两者相等 → 返回 1.0 → 恒等。

**缩放的三个函数**（注意：任务书里提到的 `getScaledTouchEventCoordinates` 在**本树不存在**，已 grep 全树确认；真实命名是下列三个）：

| 函数 | 位置 | 作用 |
| --- | --- | --- |
| `GetScreenToLayoutScale` | [`ohos_touch_processor.cpp:54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L54)（匿名命名空间） | 取 shellHolder → PlatformView → 问比例，空指针返回 1.0 |
| `PlatformViewOHOS::GetScreenToPlatformViewLayoutScale` | [`platform_view_ohos.cpp:359`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L359) | `system_density / flutter_dpr`；NaN/0/负值安全（`!(x > 0.0)`）返回 1.0 |
| `OhosTouchProcessor::ScaleTouchEventCoordinates` | [`ohos_touch_processor.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L69)（static，为单测拆出） | 拷贝事件，把主事件 x/y/screenX/screenY 与**每个** `touchPoints[i]` 的四个坐标乘 scale；`scale == 1.0` 时原样返回 |

`system_density` 从哪来：`PlatformViewOHOSNapi::display_density_pixels`（[`platform_view_ohos_napi.h:238`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L238)，初值 1.0 @ [`platform_view_ohos_napi.cpp:49`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L49)），唯一写入点是 `nativeUpdateDensity`（[`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1261)，赋值在 [`platform_view_ohos_napi.cpp:1283`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1283)，带 `FML_DCHECK(densityPixels > 0)`）。`flutter_dpr` 从 `viewport_metrics_.device_pixel_ratio` 来（[`platform_view_ohos.cpp:360`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L360)）。

**为什么这么设计**：把「像素坐标系换算」集中到两个纯函数里，并且 `BuildScaledAxisPacket` 的注释（[`ohos_touch_processor.h:118-130`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L118-L130)）明确说它是被 `HandleScaleEvent` / `HandlePanZooomEvent` / `PlatformViewOnAxisEvent` **共享**的，目的是「packet layout 与坐标缩放不能在事件类型之间漂移」。

**常见误解**：
- ❌「缩放对所有分支都生效」。**native 分支不缩放**（[`ohos_touch_processor.cpp:288-289`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L288-L289) 直接用 `touchEvent->x/y`），只有 ArkTS 分支缩放（[`ohos_touch_processor.cpp:657-658`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L657-L658)）。两条分支坐标系不同，见 open_questions。
- ❌「`numTouchPoints` 跟着 `numPoints` 走」。恒为 1（`:280`）。`numPoints` 只影响 ArkTS 包的**长度**（`packagePacketData` 的 `size`，`:194`）。
- ❌「`pointer_identifier` 是 OHOS 给的」。恒写 0，由 `PointerDataPacketConverter::UpdatePointerIdentifier`（[`pointer_data_packet_converter.cc:435`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L435)）分配。

---

### 3.4 多指：`touchPoints[]` 固定数组 + id 映射

**做什么**：

- C 结构体 `OH_NativeXComponent_TouchEvent` 里，主事件（`id/x/y/screenX/screenY/type/size/force/deviceId/timeStamp`）+ `touchPoints[]`（每点 10 个字段）+ `numPoints`。
- C++ 侧**不遍历 touchPoints 做 native 分发**（`HandleTouchEvent` 只看主事件），但 `packagePacketData`（`:187-236`）会**线性遍历** `numPoints` 个点，按 `CHANGES_POINTER_MEMBER(10) + PER_POINTER_MEMBER(10) * numPoints + TOUCH_EVENT_ADDITIONAL_ATTRIBUTES(4)` 拼数组（常量定义 [`ohos_touch_processor.cpp:20-22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L20-L22)）。
- ArkTS 侧 `decodeTouchPacket`（`TouchEventProcessor.ets:227`）按同一偏移反向解析，`touchPoints` 用**动态数组 push**（`:241-256`）；`constructCustomTouchEventImpl`（`:286`）用它重建多指 `touches[]`。

**多指上限**：`OH_NativeXComponent_TouchEvent.touchPoints[]` 是固定长度数组，但**长度定义在 `ace/xcomponent/native_interface_xcomponent.h`，该头不在本树**（全树 `find` 无结果，`test_stubs/` 只有 `ace_graphic_ndk_stub` / `ace_napi_stub` / `ace_deviceinfo_stub`，不含该结构体）。因此**上限 unverifiable**。可确认的是：
- cpp 侧**完全没有边界校验**：`:78`（`ScaleTouchEventCoordinates`）与 `:210`（`packagePacketData`）都是裸 `for (i < numPoints)` 索引 `touchPoints[i]`。
- ArkTS 侧无上限概念（动态数组）。
- 所以真实上限 100% 由系统侧决定，embedder 只做「拿到多少就转多少」。

**id 映射**：
- 主事件的 `id` → `PointerData.device` 与 `embedder_id`（[`ohos_touch_processor.cpp:285`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L285)、`:293`）。一个手指 = 一个 device。
- `touchPoints[i].id` 只进序列化包（`:212`），ArkTS 侧用它重建 ArkUI 触点 id。
- `deviceId`（设备号，非手指号）**只进序列化包**（`:208`），native 分支不用；轴事件分支才用 `dynamicGetDeviceId_(event)`（`:454`、`:532`、`:609`），且 `-1` 时回退到各自的 `DEFAULT_*_DEVICE_ID` 常量（`:23-25`，鼠标用 `-104` @ `:34`）。
- 鼠标**故意**用固定 `DEFAULT_MOUSE_DEVICE_ID = -104`（`:860`），注释（`:31-34`）说明原因：`OH_NativeXComponent_MouseEvent` 没有 deviceId 字段，若按事件序号生成会让系统误判为「多个鼠标接入」而触发多个 hover。

**为什么这么设计**：把多指语义放在「多设备」而不是「多 pointer 一包」，配合 `shouldDropTouchEvent` 的 id 集合去重，实现最省事的隔离。代价见 open_questions（id 复用、state 残留）。

---

### 3.5 重复事件过滤：`shouldDropTouchEvent` + `activeFingerIds_`

**做什么**（[`ohos_touch_processor.cpp:247-269`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L247-L269)）：

| 事件 | 条件 | 动作 |
| --- | --- | --- |
| DOWN | `id` 已在 `activeFingerIds_` | **丢弃**（`return true`），打 INFO 「Receive duplicate down events」 |
| DOWN | `id` 不在集合 | 插入，放行 |
| UP | `id` 不在集合 | **丢弃**，打 INFO 「Receive duplicate up events」 |
| UP | `id` 在集合 | 擦除，放行 |
| CANCEL | 任意 | 无条件擦除该 id，放行 |
| MOVE | 任意 | 不检查，放行 |

`activeFingerIds_` 是 `std::set<int32_t>`（[`ohos_touch_processor.h:133`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L133)）。

**为什么这么设计**：函数上方注释（[`ohos_touch_processor.cpp:238-246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L238-L246)）直接说明 —— 鸿蒙系统多指场景下会连续给**同一个 id** 的多个 down/up，对 Flutter 框架会导致「意外行为」，必须提前过滤；并且承认「不同手指的同 id move 事件暂时无法过滤，可能引起意外的滑动手势」。这是**已知不完美**的兜底。

**常见误解**：❌「过滤在 convert 里做」。不，在 `HandleTouchEvent` 最前面（`:275`），连 TRACE_EVENT 都不打就返回，所以**被丢弃的事件在 trace 里完全不可见**。

---

### 3.6 四张映射表（核心产出）

#### 3.6.1 触摸 action → `PointerData::Change`（`getPointerChangeForAction` @ [`ohos_touch_processor.cpp:115`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L115)）

| 鸿蒙 `OH_NativeXComponent_TouchEventType` | Flutter `PointerData::Change` | 备注 |
| --- | --- | --- |
| `OH_NATIVEXCOMPONENT_DOWN` | `kDown` | |
| `OH_NATIVEXCOMPONENT_UP` | `kUp` | |
| `OH_NATIVEXCOMPONENT_CANCEL` | `kCancel` | |
| `OH_NATIVEXCOMPONENT_MOVE` | `kMove` | |
| 其它/越界 | `kCancel` | 兜底，单测 `GetPointerChangeForActionUnknownReturnsCancel`（[`ohos_touch_processor_unittests.cpp:54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor_unittests.cpp#L54)） |

**注意**：只有 4 个 action。**没有** `POINTER_DOWN`/`POINTER_UP`（多指的第二指起），**没有** `HOVER_MOVE`，**不发** `kAdd`/`kRemove`/`kHover`。`kAdd` 由 converter 在 `kDown` 时合成（[`pointer_data_packet_converter.cc:163`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L163)），`kRemove` **全树无人发**（见 open_questions）。

对比 Android（[`AndroidTouchProcessor.java:517`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L517) `getPointerChangeForAction`）：8 个分支，含 `ACTION_POINTER_DOWN`→DOWN、`ACTION_POINTER_UP`→UP、`ACTION_HOVER_MOVE`→HOVER、`ACTION_SCROLL`→HOVER，且额外**合成** `REMOVE`（`:216-224`）。

#### 3.6.2 鼠标 action → `Change`（`getPointerChangeForMouseAction` @ [`ohos_touch_processor.cpp:130`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L130)）

| 鸿蒙 `OH_NativeXComponent_MouseEventAction` | `Change` |
| --- | --- |
| `OH_NATIVEXCOMPONENT_MOUSE_PRESS` | `kDown` |
| `OH_NATIVEXCOMPONENT_MOUSE_RELEASE` | `kUp` |
| `OH_NATIVEXCOMPONENT_MOUSE_MOVE` | `kMove` |
| 其它（含 `MOUSE_NONE`、`MOUSE_CANCEL`） | `kCancel` |

**但这张表不是最终结果**！`HandleMouseEvent` 实际用的是 `HandleMouseButtonEvent`（[`ohos_touch_processor.cpp:783`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L783)）的状态机，`getPointerChangeForMouseAction` 只在「既不是 PRESS 也不是 RELEASE」的 else 分支里调用（`:815`）：

| 场景 | `change` | `buttons` |
| --- | --- | --- |
| PRESS，且该 button 位已置（重复按下） | **返回 false** → 上层改写为 `kMove`（`:851`） | 当前 `mouse_button_state_` |
| PRESS，`old_state == 0`（首个键） | `kDown` | `state \|= button` 后 |
| PRESS，`old_state != 0`（第二个键） | `kMove` | 累积后 |
| RELEASE，该 button 位未置 | **返回 false** → `kMove` | 当前 state |
| RELEASE，`state == 0`（全松） | `kUp` | 0 |
| RELEASE，仍有其它键 | `kMove` | 剩余 state |
| 其它 action | 走 `getPointerChangeForMouseAction` | 当前 state |

再加一层 **hover 改写**（[`ohos_touch_processor.cpp:874-879`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L874-L879)）：`button == OH_NATIVEXCOMPONENT_NONE_BUTTON && change == kMove` → `change = kHover`、`buttons = 0`、`kind = kMouse`。

以及 **离场改写**（[`ohos_touch_processor.cpp:855-856`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L855-L856)）：`isLeave` 时 `physical_x = physical_y = -1`。

#### 3.6.3 鼠标 button → `PointerButtonMouse`（`getPointerButtonFromMouse` @ [`ohos_touch_processor.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L144)）

| 鸿蒙 `OH_NativeXComponent_MouseEventButton` | Flutter `PointerButtonMouse` | 值（[`pointer_data.h:13-19`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data.h#L13-L19)） |
| --- | --- | --- |
| `OH_NATIVEXCOMPONENT_LEFT_BUTTON` | `kPointerButtonMousePrimary` | `1 << 0` |
| `OH_NATIVEXCOMPONENT_RIGHT_BUTTON` | `kPointerButtonMouseSecondary` | `1 << 1` |
| `OH_NATIVEXCOMPONENT_MIDDLE_BUTTON` | `kPointerButtonMouseMiddle` | `1 << 2` |
| `OH_NATIVEXCOMPONENT_BACK_BUTTON` | `kPointerButtonMouseBack` | `1 << 3` |
| `OH_NATIVEXCOMPONENT_FORWARD_BUTTON` | `kPointerButtonMouseForward` | `1 << 4` |
| 其它（含 `NONE_BUTTON`） | `kPointerButtonMousePrimary` | 兜底，单测 `GetPointerButtonFromUnknownReturnsPrimary`（`:127`） |

注意返回值被当**位掩码**用（`mouse_button_state_ |= button`，`:795`），所以这套 1/2/4/8/16 的取值本身就是位定义，不是枚举序号。

#### 3.6.4 toolType → `DeviceKind`（`getPointerDeviceTypeForToolType` @ [`ohos_touch_processor.cpp:162`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L162)）

| 鸿蒙 `OH_NativeXComponent_TouchPointToolType` | Flutter `PointerData::DeviceKind` |
| --- | --- |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_FINGER` | `kTouch` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_PEN` | `kStylus` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_RUBBER` | `kInvertedStylus` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_BRUSH` | `kStylus` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_PENCIL` | `kStylus` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_AIRBRUSH` | `kStylus` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_MOUSE` | `kMouse` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_LENS` | `kTouch` |
| `OH_NATIVEXCOMPONENT_TOOL_TYPE_UNKNOWN` | `kTouch` |
| 其它 | `kTouch` |

**注意**：OHOS 把 6 种笔折叠成 2 个 Flutter kind（只有 RUBBER 能到 `kInvertedStylus`）。`kTrackpad` **不在**这张表里 —— 触控板走轴事件，硬编码 `kind = kTrackpad`（[`ohos_touch_processor.cpp:463`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L463)、`:618`）。OHOS 的 `DeviceKind` 没有 `kUnknown`（Flutter enum 只有 5 个值，[`pointer_data.h:54-60`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data.h#L54-L60)），所以 UNKNOWN 只能落到 `kTouch`；而 **Android 的同一函数返回 `PointerDeviceKind.UNKNOWN`**（[`AndroidTouchProcessor.java:573`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L573)）。这是一处真实的行为差异。

---

### 3.7 轴事件：三分支 + 8 字段包

**做什么**：`HandleAxisEvent`（[`ohos_touch_processor.cpp:363`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L363)）先查 `apiVersion_ < 15` → 早退（[`ohos_touch_processor.cpp:371-381`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L371-L381)，只警告一次）。然后：

1. `toolType = OH_ArkUI_UIInputEvent_GetToolType(event)`（`:384`）。
2. 若是 `UI_INPUT_EVENT_TOOL_TYPE_MOUSE`：查 modifier（`dynamicGetModifierKeyStates_`，API 17 的符号）→ 有 `ARKUI_MODIFIER_KEY_CTRL` 走 **`HandleScaleEvent`**（Ctrl+滚轮缩放），否则 **`HandleScrollEvent`**（滚轮滚动）。
3. 否则（触控板）：**`HandlePanZooomEvent`**（捏合 + 双指滚动）。

三个分支的共同套路：`PointerData` 一条 → `DispatchPointerDataPacket` → （API≥20 时）额外拼 8 字段包 → `OnAxisEvent` 给 ArkTS。

**轴 action → `Change` 映射**（`HandleScaleEvent` [`ohos_touch_processor.cpp:424-447`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L424-L447)、`HandlePanZooomEvent` [`ohos_touch_processor.cpp:569-592`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L569-L592)，两张 switch 完全同构）：

| `UI_TOUCH_EVENT_ACTION_*` | `Change` | 副作用 |
| --- | --- | --- |
| `CANCEL` | `kCancel` | |
| `DOWN` | `kPanZoomStart` | 重置 `accumulatedScale_ = 1.0` / `accumulatedPanX_ = accumulatedPanY_ = 0` |
| `MOVE` | `kPanZoomUpdate` | scale: `*= ZOOM_IN(10/8)` 或 `*= ZOOM_OUT(8/10)` 依 `GetVerticalAxisValue < 0`（`:436-438`）；pan: `+= -GetHorizontalAxisValue` / `+= -GetVerticalAxisValue`（`:582-583`） |
| `UP` | `kPanZoomEnd` | |
| 其它 | `kCancel` + ERROR 日志 | |

**`BuildScaledAxisPacket` 的 8 字段**（[`ohos_touch_processor.cpp:92-113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92-L113)，`AXIS_PACKET_FIELD_COUNT = 8` @ `:40`）：

| idx | 内容 | 是否缩放 |
| --- | --- | --- |
| [0] | `dynamicGetAxisAction_(event)`，符号缺失时降级为 `UI_TOUCH_EVENT_ACTION_CANCEL` | 否 |
| [1] | `OH_ArkUI_PointerEvent_GetX` | **× scale** |
| [2] | `OH_ArkUI_PointerEvent_GetY` | **× scale** |
| [3] | `OH_ArkUI_PointerEvent_GetWindowX` | **× scale** |
| [4] | `OH_ArkUI_PointerEvent_GetWindowY` | **× scale** |
| [5] | `OH_ArkUI_PointerEvent_GetDisplayX` | **× scale** |
| [6] | `OH_ArkUI_PointerEvent_GetDisplayY` | **× scale** |
| [7] | `delta_value`（滚动/缩放增量，非坐标） | **否**（`ohos_touch_processor.h` 注释明确） |

`HandleScrollEvent` 里还有一条**独立的单位换算**（[`ohos_touch_processor.cpp:511-523`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L511-L523)）：`AxisValue` 单位是 vp，乘 `display_density_pixels` 转 px 后写进 `scroll_delta_x/y`；密度为 0 时回退 `DEFAULT_DENSITY = 1.0`（`:36`）。这与 `BuildScaledAxisPacket` 的缩放是**两套不同的换算**，前者给 Flutter 框架（逻辑→物理），后者给 ArkTS（物理→layout）。

**为什么这么设计**：`HandleAxisEvent` 只做「按设备分流」，三个具体处理器各自负责自己的 `PointerData` 语义；`BuildScaledAxisPacket` 被抽出成 `const` 成员，正是为了「packet 布局不能在各事件类型间漂移」（`.h:118-130` 注释）。`apiVersion_ < 20` 早退（`:470-473`、`:625-628`、`:894-897`）是因为 `OH_ArkUI_PointerEvent_*` 系列接口在那之前不完整（注释「由于接口原因」）。

**常见误解**：
- ❌「轴事件只给 Flutter 框架」。实际上同时给两边：`DispatchPointerDataPacket`（框架）+ `OnAxisEvent`（ArkTS 平台视图），API≥20 才有后者。
- ❌「滚动 delta 直接用系统值」。滚轮乘了密度（`:522-523`），捏合没乘（`scale` 无量纲），pan 也没乘（累计的是 AxisValue 原值，`:582-583`）。三种量的单位不一致。

---

### 3.8 鼠标：状态机、hover、离场

**做什么**：`HandleMouseEvent`（[`ohos_touch_processor.cpp:821`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L821)）：

1. `isLeave == true` → `SendFinalMoveEventBeforeLeave`（`:723`）先补一帧 move（坐标推到最近边界外 `MOUSE_BOUNDARY_OFFSET = 0.1`，`:29`）；否则记录 `lastMouseX_/lastMouseY_/lastMouseTimestamp_`（`:834-836`）。
2. `HandleMouseButtonEvent` 定 `change` 与 `buttons`（失败则 `kMove`），见 3.6.2。
3. `physical_x/y = isLeave ? -1 : mouseEvent.x/y`（`:855-856`）。
4. `device = DEFAULT_MOUSE_DEVICE_ID (-104)`（`:860`）、`kind = kMouse`（`:872`，注释「kMouse 支持鼠标框选文字」）。
5. `signal_kind = offsetY != 0 ? kScroll : kNone`（[`ohos_touch_processor.cpp:865`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L865)）—— 滚轮走「kMove/kHover + kScroll signal」，不是轴事件。
6. hover 改写（`:874-879`）。
7. `DispatchPointerDataPacket`（`:891`）。
8. API≥20：拼 7 字段包 `[x, y, screenX, screenY, timestamp, action, button]`（`:902-909`，坐标乘 `GetScreenToLayoutScale`），`OnMouseEvent` 给 ArkTS（`:918`）。

**为什么这么设计**：`SendFinalMoveEventBeforeLeave` 的注释（`:729-731`）说得很直白 —— MouseTracker 靠「最后一个位置」比较状态来触发 exit 事件，如果只是把 x/y 设成 -1 而没有一次真实的 move，hit-test 仍会命中应用内的 MouseRegion，exit 就不触发。所以先把坐标挪到边界外一点（保证不命中），再让 `isLeave` 那条路径把 `physical_x/y` 改成 -1。

**常见误解**：
- ❌「有 `MouseEventAction::NONE` 就一定有对应 Change」。没有，落到 default → `kCancel`（[`ohos_touch_processor.cpp:139-140`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L139-L140)），且 `MOUSE_NONE` 在滚轮路径里被显式使用（[`ohos_xcomponent_adapter.cpp:852`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L852)）——也就是说滚轮事件的 action 是 `kCancel`，靠 hover 改写（`button == NONE_BUTTON && change == kMove`）救回来。等一下：`kCancel` 不满足 `change == kMove`，所以 hover 改写**不触发**。滚轮事件的最终 `change` 是 `kMove`（因为 `HandleMouseButtonEvent` 的 else 分支 `buttons_to_send = mouse_button_state_`，`change = getPointerChangeForMouseAction(MOUSE_NONE)` = `kCancel`）… 实际落到工具栏位的是 `kCancel` + `signal_kind = kScroll`。框架侧对 `kCancel` 是否会误判为「手势取消」？见 open_questions。
- ⚠️「滚轮事件的 `change` 是 `kCancel`，会不会被当成手势取消？」**不会**，但救回来的方式很绕：走 `OnDispatchMouseWheelEvent` 这条路时 `mouseEvent.action` 被设成 `OH_NATIVEXCOMPONENT_MOUSE_NONE`（[`ohos_xcomponent_adapter.cpp:852`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L852)），`HandleMouseButtonEvent` 落到 else 分支（[`ohos_touch_processor.cpp:814-818`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L814-L818)）→ `getPointerChangeForMouseAction(MOUSE_NONE)` → default → **`kCancel`**；而 hover 改写要求 `change == kMove`（`:875`），所以改写不触发。最终 `change = kCancel` + `signal_kind = kScroll`（`:865`）。之所以无害，是因为下游 `PointerDataPacketConverter::ConvertPointerData` 在 `signal_kind != kNone` 时**根本不看 `change`**，直接按 `signal_kind` 分支（[`pointer_data_packet_converter.cc:47`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L47)、`:341`），Dart 侧 `PointerEventConverter` 也是先 switch signalKind（[`converter.dart:83`](../../../flutter_ohos/packages/flutter/lib/src/gestures/converter.dart#L83)）。即：`change` 被两处分支顺序「意外」忽略了。一旦有人把 change 的判断提前，滚轮就会变成 cancel。
- ❌「`offsetY` 是原始滚轮位移」。它已经在 [`ohos_xcomponent_adapter.cpp:845`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L845) 做过 `g_scrollDistance - event.offsetY` 差分，且除以 `g_resizeRate(0.8)`（`:850`）。

---

### 3.9 线程：NAPI 回调在哪、合线程意味着什么

**事实链**：

1. `nativeAttach`（[`platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610)）用 `napi_get_uv_event_loop(env, &platform_loop)`（`:632`）拿到**当前 ArkTS 线程**的 uv loop，传给 `OHOSShellHolder` 构造函数（`:155` 形参 `/ :216` 使用）。
2. `OHOSShellHolder` 用 `fml::MessageLoop::EnsureInitializedForCurrentThread(platform_loop)`（[`ohos_shell_holder.cpp:216`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L216)）把**当前线程**变成 platform thread，`platform_runner = MessageLoop::GetCurrent().GetTaskRunner()`（`:220`）。
3. `MessageLoopOhos`（[`message_loop_ohos.cc:38`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L38)）在 `platform_loop != nullptr` 时走 `is_platform_loop_ = true` 分支：`uv_async_init(loop, &async_handle_, OnAsyncCallback)`（`:51`）+ 一个**独立 epoll 线程** `timerhandle_thread_`（`:53-56`）只负责定时唤醒（`uv_async_send`，`:124`），真正的任务执行回到 uv loop 所在线程。
4. **合并线程**：`Settings::merged_platform_ui_thread` 默认 `kEnabled`（[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)）。[`ohos_shell_holder.cpp:223-228`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L223-L228) 直接 `ui_runner = platform_runner`；`:161` 的 `ThreadHost::Type` mask 只有 `kRaster | kIo`，**不含 kUi** —— 物理上不存在 UI 线程。
5. 所以 `Shell::OnPlatformViewDispatchPointerDataPacket`（[`shell.cc:1162`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1162)）里的 `FML_DCHECK(task_runners_.GetPlatformTaskRunner()->RunsTasksOnCurrentThread())`（`:1170`）在 XComponent 回调线程上成立，然后 `PostTask(GetUITaskRunner(), ...)`（`:1172`）—— **同一条线程给同一个队列投任务**。

**NAPI 回调在哪个线程**：XComponent 的 C 回调（`DispatchTouchEventCB` 等）由 ArkUI 在**应用主线程（= ArkTS 主线程 = platform thread）**上调用，这也是 napi 环境合法的唯一线程（`napi_call_function` 必须在创建 env 的线程，见 [`napi_util.cc:236`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L236) `InvokeJsMethod`）。因此 `HandleTouchEvent` **完全同步地**在 ArkTS 主线程上跑，不投递、不排队。

**合并线程对输入延迟/丢帧意味着什么**：

- **好处**：`HandleTouchEvent` → `DispatchPointerDataPacket` → `RunTask(kUI, ...)` → Dart 处理，全程零跨线程切换（`RunTask` 用 `RunNowOrPostTask` @ [`platform_view_ohos.cpp:851-881`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L851-L881)，同线程时**立即执行**）。省掉一次线程唤醒与一次上下文切换。
- **坏处**：Dart 的 build/layout/paint、平台通道回调、napi 调用、**以及触摸处理本身**共享一个串行队列。一帧 build 期间到来 10 个 MOVE，它们全部排在队列里等这一帧结束；处理时 timestamp 已经很旧，但 `physical_delta` 仍会被逐个算出（[`pointer_data_packet_converter.cc:415`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L415)），于是框架看到一串「迟到的小位移」，滑动手感变成「先卡后跳」。
- **更坏**：`FML_CHECK` 在 OHOS 不 abort（[`logging.cc:284`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284) `KillProcess` 只 `HILOG_ERROR`），所以任何本该在 debug 就炸掉的线程断言（包括 [`shell.cc:1170`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1170)、[`ohos_xcomponent_adapter.h:113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L113) 的成员竞争）在 OHOS 上都是**静默通过**。
- **缓解机制**：`SmoothPointerDataDispatcher`（[`platform_view_ohos.cpp:609-613`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L609-L613) 的 `GetDispatcherMaker` 指定用它）。它在 `is_pointer_data_in_progress_` 为真时把新包存进 `pending_packet_`，等下个 vsync 再发（[`pointer_data_dispatcher.cc:28-49`](../../../flutter_ohos/engine/src/flutter/shell/common/pointer_data_dispatcher.cc#L28-L49)），靠 `ScheduleSecondaryVsyncCallback`（[`engine.cc:585`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L585) → [`vsync_waiter.cc:53`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L53)）释放在「上一帧还没跑完」时到达的包。设计意图是**丢帧换平滑**（注释 [`pointer_data_dispatcher.h:104-145`](../../../flutter_ohos/engine/src/flutter/shell/common/pointer_data_dispatcher.h#L104-L145) 解释了 iPhone X/Xs 的原始动机）。

---

### 3.10 键盘：两条通道 + 第三条隐式通道

**做什么**（ArkTS 侧全在 `KeyboardManager` 里汇合）：

```
FlutterPage.ets:169  .onKeyEvent((event) => this.flutterView?.onKeyEvent(event))
  → FlutterView.ets:1329  keyboardManager?.onKeyEvent(event)
    → KeyboardManager.ets:58  onKeyEvent()
        ├── KeyboardManager.ets:59  keyEmbedderResponder.handleKeyEvent(event)  ← flutter/keydata（二进制）
        ├── KeyboardManager.ets:61  keyEventChannel.sendFlutterKeyEvent(...)    ← flutter/keyevent（JSON）
        └── KeyboardManager.ets:65  keyEventHandler.handleKeyEvent(event)        ← 纯本地：往 TextInputPlugin 插字
```

**两条通道的区别**（这是本节的核心）：

| | `KeyboardChannel` | `KeyEventChannel` |
| --- | --- | --- |
| 通道名 | `"flutter/keyboard"`（`KeyboardChannel.ets:20`） | `"flutter/keyevent"`（`KeyEventChannel.ets:27`） |
| 通道类型 | `MethodChannel` + `StandardMethodCodec`（`KeyboardChannel.ets:55`） | `BasicMessageChannel` + `JSONMessageCodec`（`KeyEventChannel.ets:35-36`） |
| 方向 | **Dart → OHOS**（`onMethodCall` @ `KeyboardChannel.ets:29`，实现 `MethodCallHandler`） | **OHOS → Dart**（`send` 调用点 `KeyEventChannel.ets:50`，回调收 `handled`） |
| 唯一方法/载荷 | 只有 `"getKeyboardState"`（`KeyboardChannel.ets:38`），返回 `Map<number,number>` = 物理键→逻辑键 | 每次按键一条 JSON：`type/keymap/keyCode/deviceId/flags/metaState/source/intentionCode`（`KeyEventChannel.ets:66-79`） |
| 用途 | Dart 启动/重启时**同步**当前按下的键（框架 `syncKeyboardState` @ [`hardware_keyboard.dart:588-600`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L588-L600)） | 把每个按键**事件流**送进 Dart |
| 对端 | `KeyboardMethodHandler` 接口（`KeyboardChannel.ets:71-77`），实现是 `KeyboardManager.getKeyboardState`（`KeyboardManager.ets:73` → `keyEmbedderResponder.getPressedKeys`） | `EventResponseHandler`（`KeyEventChannel.ets:123-130`），`onFrameworkResponse(isEventHandled)` |

**第三条：`flutter/keydata`（真正的 embedder API）**

- `KeyData.CHANNEL = "flutter/keydata"`（`KeyData.ets:15`），二进制 `ArrayBuffer`（`KeyData.ets:84` `toBytes`，7 个 `int64` 字段 + 变长 UTF-8 字符：`charSize/timestamp/type/physicalKey/logicalKey/isSynthesized/deviceType`）。
- 走 `messenger.send(KeyData.CHANNEL, data.toBytes())`（`KeyEmbedderResponder.ets:226-228`），`DartExecutor` 本身实现 `BinaryMessenger`（`DartExecutor.ets:41`）。
- Dart 侧 `_kFlutterKeyDataChannel = 'flutter/keydata'`（[`platform_dispatcher.dart:81`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L81)），经 `channelBuffers.setListener`（[`platform_dispatcher.dart:560`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L560)）进 `KeyEventManager.handleKeyData`，把 `_transitMode` 定为 `keyDataThenRawKeyData`（[`hardware_keyboard.dart:1080`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L1080)）。
- **结论**：`flutter/keydata` 才是主路（embedder API，`KeyData` 结构化、带 `isSynthesized`），`flutter/keyevent` 是并行的 raw 兼容路（`handleRawKeyMessage` @ [`hardware_keyboard.dart:1154`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L1154)）。两条同时发（`KeyboardManager.ets:59` 与 `KeyboardManager.ets:61`），见 open_questions。

**物理键码 → `LogicalKeyboardKey` 的两级映射**（`KeyEmbedderResponder.ets`）：

1. `getLogicalKey(event)`（`:77-84`）：查 `KeyboardMap.toLogicalKey`（`KeyboardMap.ets:53`，`Map<number,number>`，约 200 条，键是 `KeyCode.*` 数值、值是 Flutter 逻辑键数值）；查不到则 `keyOfPlane(keyCode, kOhosPlane)` = `kOhosPlane | (key & kValueMask)`（`KeyEmbedderResponder.ets:58-60`；`kOhosPlane = 0x01900000000` @ `KeyboardMap.ets:607`，`kValueMask = 0x000FFFFFFFF` @ `KeyboardMap.ets:603`）。
2. 同理 `getPhysicalKey`（`KeyEmbedderResponder.ets:86-93`）查 `toPhysicalKey`（`KeyboardMap.ets:258`）。
3. 事件类型 `KDOWN/KREPEAT/KUP`（`KeyData.ets:126-130`）由 `pressingRecords` 推导：DOWN 且键已在按 → `KREPEAT`（`KeyEmbedderResponder.ets:273-281`）；UP 但键不在按 → **静默丢弃**（`KeyEmbedderResponder.ets:282-286`，注释「Ignore abrupt up events」）。
4. 修饰键同步：`KeyboardMap.modifierGoals`（`KeyboardMap.ets:609-631`）定义 Ctrl/Shift/Alt 各左右两键，`synchronizeModifierKey`（`KeyEmbedderResponder.ets:120` 起）在必要时**合成**缺失的修饰键事件（`synthesizeEvent` @ `KeyEmbedderResponder.ets:203` 带 `isSynthesized = true`）。
5. Dart 侧对称：`kOhosToLogicalKey`（[`keyboard_maps.g.dart:542`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_maps.g.dart#L542)）、`kOhosToPhysicalKey`（[`keyboard_maps.g.dart:924`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_maps.g.dart#L924)）、`LogicalKeyboardKey.ohosPlane = 0x01900000000`（[`keyboard_key.g.dart:350`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_key.g.dart#L350)）。注意 **Dart 的 raw 路径用的是 `RawKeyEventDataOhos`（[`raw_keyboard_ohos.dart:56`](../../../flutter_ohos/packages/flutter/lib/src/services/raw_keyboard_ohos.dart#L56)），它自己又有一份 `kOhosToLogicalKey` 查表（[`raw_keyboard_ohos.dart:136-141`](../../../flutter_ohos/packages/flutter/lib/src/services/raw_keyboard_ohos.dart#L136-L141)）** —— 两处 `ohosPlane` 值一致（逐位核对：都是 `0x01900000000`）。

**为什么这么设计**：`metaState` 是鸿蒙的缺口。`FlutterKeyEvent`（`KeyEventChannel.ets:139`）专门为此包装：`OHOS KeyEvent` 只有 `getModifierKeyState(['Ctrl'])` 这种「按名字问」的接口，且**分不清左右**，所以代码里显式「默认用左键」（`KeyEventChannel.ets:173-184`），再用 `ModifierKeyMetaInfo`（`KeyboardMap.ets` 尾部，`ALT=0x02`/`CTRL=0x1000`/`SHIFT=0x01`…）拼出 Android 风格的位掩码（`setMetaState` @ `KeyEventChannel.ets:215-235`）。`KeyEventHandler`（`KeyEventHandler.ets:49`）则是**模拟器/hdc 场景**的补丁：那时所有键都进 `onKeyEvent`，IME 不会帮忙插字，所以要自己按 `keyTextMap`（`KeyEventHandler.ets:51-118`）插字符，还要处理 CapsLock（`KeyEventHandler.ets:144-150`）/NumLock（`KeyEventHandler.ets:231-237`）/Ctrl-Alt 组合（`KeyEventHandler.ets:242-252`）。

**常见误解**：
- ❌「`flutter/keyboard` 是事件通道」。它是**查询**通道，且只有一个方法。名字里的 "keyboard" 指「键盘状态」，不是「按键事件」。
- ❌「键码映射只在一处」。至少四处：ets `KeyboardMap.toLogicalKey` / `toPhysicalKey`、dart `kOhosToLogicalKey` / `kOhosToPhysicalKey`。前两者在 ArkTS，后两者在 Dart，各自独立维护。
- ❌「C++ 参与键盘」。**完全不参与**。全树 `grep "flutter/keyevent\|flutter/keyboard" --include=*.cpp --include=*.h` 在 `shell/platform/ohos/` 下为空。键盘是纯 ArkTS ↔ Dart 通道，`OH_NativeXComponent_SetNeedSoftKeyboard`（[`ohos_xcomponent_adapter.cpp:672`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L672)）只用来告诉系统「需要软键盘」。

---

### 3.11 鼠标光标：`flutter/mousecursor` → `pointer.setPointerStyle`

**做什么**：

1. `MouseCursorChannel`（`MouseCursorChannel.ets:73`）建 `MethodChannel(dartExecutor, "flutter/mousecursor", StandardMethodCodec.INSTANCE)`；Dart 侧对应 `SystemChannels.mouseCursor = OptionalMethodChannel('flutter/mousecursor')`（[`system_channels.dart:454`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L454)）。
2. `onMethodCall`（`:34`）只认 `"activateSystemCursor"`（`:48`），从 `call.args` 取 `HashMap.get("kind")`，调 handler 的 `activateSystemCursor(kind)`，成功回 `result.success(true)`。
3. `MouseCursorPlugin`（`MouseCursorPlugin.ets:44`）：
   - `windowId < 0` → 直接 return（`:45-48`）。
   - `kind === 'none'` → `pointer.setPointerVisibleSync(false)` 并 return（`:49-57`）；否则 `setPointerVisibleSync(true)`（`:59-62`）。
   - `resolveSystemCursor(kind)`（`:77`）查一张 50+ 条的表（首次调用懒建，`:78-132`），miss 返回 `pointer.PointerStyle.DEFAULT`（`:133-135`）。
   - `pointer.setPointerStyle(this.windowId, pointStyle, callback)`（`:65`），回调里只打日志。
4. `destroy()`（`:144`）强制 `setPointerVisibleSync(true)` 并把 handler 置 null。
5. 装配点：`FlutterView.ets:969` `new MouseCursorPlugin(windowId, flutterEngine?.getMouseCursorChannel()!)`；channel 在 `FlutterEngine.ets:160` 创建。

**为什么这么设计**：Flutter 的 cursor 语义（`SystemMouseCursors.click/text/grab/...`）与鸿蒙 `pointer.PointerStyle` 枚举**不是一一对应**，所以中间必须有一张折叠表。折叠的取舍很明显：鸿蒙没有 alias/cell/contextMenu/noDrop/wait 这些语义，只能全给 `DEFAULT`（`:80-110`）；鸿蒙新增的能力（`MIDDLE_BTN_*` 系列、`LOADING`、`RUNNING`、`COLOR_SUCKER`、`SCREENSHOT_*`）则给了新名字（`:113-131`）。

**常见误解**：
- ❌「光标是 Flutter 渲染出来的」。不是，完全交给系统（`setPointerStyle` 按窗口生效）。
- ❌「`kind` 是枚举值」。它是**字符串**（`'click'`、`'text'`、`'basic'`…），来自 Dart 的 `SystemMouseCursor.name`。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `OhosTouchProcessor` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L20) | cpp | 本流程主干类；每 XComponent 实例一份，非全局单例 |
| 2 | `OhosTouchProcessor::HandleTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:271`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L271) | cpp | 触摸入口：过滤 → 填 PointerData → DispatchPointerDataPacket |
| 3 | `OhosTouchProcessor::shouldDropTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:247`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L247) | cpp | 重复 DOWN/UP 过滤，activeFingerIds_ 集合 |
| 4 | `OhosTouchProcessor::getPointerChangeForAction` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:115`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L115) | cpp | 触摸 4 action → Change，未知→kCancel |
| 5 | `OhosTouchProcessor::getPointerChangeForMouseAction` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:130`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L130) | cpp | 鼠标 3 action → Change，仅状态机 else 分支用 |
| 6 | `OhosTouchProcessor::getPointerButtonFromMouse` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L144) | cpp | 5 个键位，返回位掩码而非枚举序号 |
| 7 | `OhosTouchProcessor::getPointerDeviceTypeForToolType` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:162`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L162) | cpp | 9 个 toolType → 5 个 DeviceKind，无 kUnknown |
| 8 | `OhosTouchProcessor::packagePacketData` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:187`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L187) | cpp | 10 + 10*numPoints + 4 字段的字符串协议，native↔ArkTS 唯一耦合面 |
| 9 | `OhosTouchProcessor::ScaleTouchEventCoordinates` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L69) | cpp | static 纯函数，主事件 + 每触点四坐标乘 scale |
| 10 | `GetScreenToLayoutScale` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:54`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L54) | cpp | 匿名命名空间；shellHolder→PlatformView→比例，空指针返 1.0 |
| 11 | `PlatformViewOHOS::GetScreenToPlatformViewLayoutScale` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:359`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L359) | cpp | system_density / flutter_dpr，NaN/0/负值安全 |
| 12 | `PlatformViewOHOS::GetDispatcherMaker` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:609`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L609) | cpp | 指定 SmoothPointerDataDispatcher（输入节奏整形） |
| 13 | `OhosTouchProcessor::BuildScaledAxisPacket` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92) | cpp | 8 字段轴包；前 6 个坐标缩放、delta 不缩放（本文 exit_anchor） |
| 14 | `OhosTouchProcessor::HandleAxisEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:363`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L363) | cpp | 轴事件分流：API<15 早退；MOUSE→Scale/Scroll，否则 PanZoom |
| 15 | `OhosTouchProcessor::HandleScaleEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:407`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L407) | cpp | Ctrl+滚轮捏合；accumulatedScale_ 累计，ZOOM_IN=10/8 |
| 16 | `OhosTouchProcessor::HandleScrollEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:502`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L502) | cpp | 滚轮：AxisValue(vp) × display_density_pixels → px |
| 17 | `OhosTouchProcessor::HandlePanZooomEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:556`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L556) | cpp | 触控板捏合+双指滚动；函数名 Zooom 三个 o 是原文拼写 |
| 18 | `OhosTouchProcessor::PlatformViewOnAxisEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:482`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L482) | cpp | 轴包转发给 ArkTS，API<20 拒绝 |
| 19 | `OhosTouchProcessor::PlatformViewOnTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:637`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L637) | cpp | 触摸包转发给 ArkTS：缩放→测 tilt→打包→OnTouchEvent |
| 20 | `OhosTouchProcessor::HandleMouseEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:821`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L821) | cpp | 鼠标主干：状态机→hover 改写→Dispatch→ArkTS 7 字段包 |
| 21 | `OhosTouchProcessor::HandleMouseButtonEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:783`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L783) | cpp | 按键位状态机：首键 kDown、追加 kMove、全松 kUp |
| 22 | `OhosTouchProcessor::SendFinalMoveEventBeforeLeave` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:723`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L723) | cpp | 离场前补一帧边界外 move，让 MouseTracker 触发 exit |
| 23 | `OhosTouchProcessor::HandleVirtualTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:922`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L922) | cpp | API<20 时鼠标来源触摸转交平台视图；≥20 直接 return |
| 24 | `OhosTouchProcessor::VsyncVotingTouchValue` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:674`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L674) | cpp | 触摸 UP/DOWN 反向投票给 vsync（UP 还投 3 秒后一次） |
| 25 | `DispatchTouchEventCB` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:252`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L252) | cpp | 触摸 C 回调：加锁遍历 map，按 nativeXComponent_ 认领 |
| 26 | `callback_.DispatchTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:329`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L329) | cpp | 触摸回调绑定（BindXComponentCallback 内） |
| 27 | `DispatchAxisEventCB` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:262`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L262) | cpp | 轴事件 C 回调（RegisterUIInputEventCallback 注册） |
| 28 | `DispatchMouseEventCB` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:274`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L274) | cpp | 鼠标 C 回调 |
| 29 | `DispatchHoverEventCB` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:284`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L284) | cpp | 悬停离开回调；只在 isHover==false 时派发 |
| 30 | `OH_NativeXComponent_RegisterUIInputEventCallback` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:570`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L570) | cpp | 轴事件注册（ARKUI_UIINPUTEVENT_TYPE_AXIS） |
| 31 | `OH_NativeXComponent_RegisterCallback` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:558`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L558) | cpp | 五条回调的总注册点 |
| 32 | `XComponentBase::OnDispatchTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:753`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L753) | cpp | 取 TouchEvent → 查 SourceType → 分流 Touch/VirtualTouch |
| 33 | `XComponentBase::OnDispatchAxisEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:790`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L790) | cpp | 仅 ARKUI_UIINPUTEVENT_TYPE_AXIS 且引擎已附着才处理 |
| 34 | `XComponentBase::OnDispatchMouseEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:804`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L804) | cpp | 取 MouseEvent；顺带维护全局 g_isMouseLeftActive |
| 35 | `OnDispatchTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L51) | cpp | 头文件接口（同族 :52 轴、:55 鼠标、:57 离开） |
| 36 | `ohosTouchProcessor_` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L113) | cpp | 处理器是 XComponentBase 成员，故状态每实例一份 |
| 37 | `XComponentBase::OnDispatchMouseWheelEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:833`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L833) | cpp | API<15 滚轮老路；g_resizeRate=0.8 与 g_scrollDistance 全局量 |
| 38 | `XComponentAdapter::OnMouseWheel` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L144) | cpp | napi→cpp 的滚轮入口 |
| 39 | `PlatformViewOHOSNapi::FlutterViewOnTouchEvent` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L495) | cpp | 把字符串数组转 napi array 并 InvokeJsMethod("onTouchEvent") |
| 40 | `PlatformViewOHOSNapi::FlutterViewOnAxisEvent` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:569`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L569) | cpp | 轴包反向通道（同族鼠标 :532） |
| 41 | `PlatformViewOHOSNapi::nativeUpdateDensity` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1261) | cpp | system_density 唯一写入点，赋值在 :1283 |
| 42 | `display_density_pixels` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h:238`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L238) | cpp | static double，初值 1.0；被滚轮与缩放两处读 |
| 43 | `PlatformViewOHOS::OnTouchEvent` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:833`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L833) | cpp | 转发到 napi_facade_（同族 OnMouseEvent :839、OnAxisEvent :845） |
| 44 | `PlatformViewOHOS::RunTask` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:851`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L851) | cpp | OhosThreadType→TaskRunner；同线程时 RunNowOrPostTask 立即执行 |
| 45 | `Shell::OnPlatformViewDispatchPointerDataPacket` | [`engine/src/flutter/shell/common/shell.cc:1162`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1162) | cpp | platform→UI 的唯一投递点；DCHECK 在 OHOS 不 abort |
| 46 | `PlatformView::DispatchPointerDataPacket` | [`engine/src/flutter/shell/common/platform_view.cc:35`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L35) | cpp | 直接转 delegate，无缓冲 |
| 47 | `SmoothPointerDataDispatcher::DispatchPacket` | [`engine/src/flutter/shell/common/pointer_data_dispatcher.cc:28`](../../../flutter_ohos/engine/src/flutter/shell/common/pointer_data_dispatcher.cc#L28) | cpp | 帧内多包时缓存 pending_packet_，下个 vsync 再发 |
| 48 | `TaskRunner::RunNowOrPostTask` | [`engine/src/flutter/fml/task_runner.cc:56`](../../../flutter_ohos/engine/src/flutter/fml/task_runner.cc#L56) | cpp | 同线程立即跑的关键；决定合线程后零切换 |
| 49 | `MessageLoopOhos::MessageLoopOhos` | [`engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc:38`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L38) | cpp | platform_loop 分支：uv_async + 独立 epoll 线程只做唤醒 |
| 50 | `merged_platform_ui_thread` | [`engine/src/flutter/common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) | cpp | 默认 kEnabled，是「输入与 build 同线程」的根因 |
| 51 | `ui_runner = platform_runner` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225) | cpp | 合并线程的落地一行；:161 的 ThreadHost mask 无 kUi |
| 52 | `OHOSShellHolder::OHOSShellHolder` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:152`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L152) | cpp | 用当前 ArkTS 线程建 platform loop（EnsureInitializedForCurrentThread @ :216） |
| 53 | `PointerDataPacketConverter::Convert` | [`engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc:19`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L19) | cpp | 合成 kAdd、算 delta 与 pointer_identifier 的上游 |
| 54 | `PointerState PointerDataPacketConverter::EnsurePointerState` | [`engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc:398`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L398) | cpp | 每 device 一份状态；OHOS 不发 kRemove 导致条目残留 |
| 55 | `kPointerButtonMousePrimary` | [`engine/src/flutter/lib/ui/window/pointer_data.h:14`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data.h#L14) | cpp | 键位是位掩码（1<<0 … 1<<4），不是枚举序号 |
| 56 | `enum class Change` | [`engine/src/flutter/lib/ui/window/pointer_data.h:40`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data.h#L40) | cpp | 10 个 Change；OHOS 只用到 7 个（缺 kAdd/kRemove） |
| 57 | `enum class DeviceKind` | [`engine/src/flutter/lib/ui/window/pointer_data.h:54`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data.h#L54) | cpp | 只有 5 个值，没有 kUnknown |
| 58 | `OhosTouchProcessor::OhosTouchProcessor` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:339`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L339) | cpp | 构造时 dlsym libace_ndk.z.so 三个符号（API 14/15/17） |
| 59 | `handleKeyEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyEmbedderResponder.ets:235` | ets | 键盘主路：物理/逻辑键映射 + 修饰键合成 + 发 flutter/keydata |
| 60 | `getLogicalKey` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyEmbedderResponder.ets:77` | ets | 查 KeyboardMap.toLogicalKey，miss 则 kOhosPlane 兜底 |
| 61 | `toLogicalKey` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardMap.ets:53` | ets | ArkTS 侧逻辑键表（约 200 条），与 Dart 侧各一份 |
| 62 | `toPhysicalKey` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardMap.ets:258` | ets | ArkTS 侧物理键表 |
| 63 | `kValueMask` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardMap.ets:603` | ets | 0x000FFFFFFFF；同文件 :607 定义 kOhosPlane=0x01900000000 |
| 64 | `CHANNEL_NAME = "flutter/keyboard"` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyboardChannel.ets:20` | ets | 查询通道（MethodChannel），只有 getKeyboardState |
| 65 | `CHANNEL_NAME = "flutter/keyevent"` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:27` | ets | 事件通道（BasicMessageChannel + JSON），OHOS→Dart |
| 66 | `sendFlutterKeyEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:47` | ets | 编码 8 字段 JSON 并等 Dart 回 handled |
| 67 | `encodeKeyEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:66` | ets | flags 字段塞 keyText 字符串（与 Android 的整型 flags 错位） |
| 68 | `onKeyEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardManager.ets:58` | ets | 键盘三路汇合点：keydata + keyevent + 本地插字 |
| 69 | `CHANNEL` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyData.ets:15` | ets | "flutter/keydata"，二进制 embedder 通道（真正的主路） |
| 70 | `toBytes` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyData.ets:84` | ets | 7 个 int64 + 变长字符的序列化布局 |
| 71 | `MouseCursorChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/MouseCursorChannel.ets:24` | ets | MethodChannel "flutter/mousecursor"（名字内联，非常量） |
| 72 | `onMethodCall` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/MouseCursorChannel.ets:34` | ets | 只处理 activateSystemCursor，取 args 里的 kind 字符串 |
| 73 | `activateSystemCursor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/mouse/MouseCursorPlugin.ets:44` | ets | kind=='none' 隐藏光标，否则 setPointerStyle 按窗口下发 |
| 74 | `resolveSystemCursor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/mouse/MouseCursorPlugin.ets:77` | ets | 50+ 条折叠表，多数语义缺位时退 DEFAULT |
| 75 | `onTouchEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074` | ets | C++ 反向入口，转 TouchEventProcessor.postTouchEvent（FLOW-09 起点） |
| 76 | `onMouseEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1084` | ets | 同族鼠标入口（轴在 :1094） |
| 77 | `TouchEventProcessor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/TouchEventProcessor.ets:213` | ets | 反方向处理器（单例），本文只交代边界 |
| 78 | `decodeTouchPacket` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/TouchEventProcessor.ets:227` | ets | 按 C++ 协议偏移反解，坐标除 densityPixels（第 2 次密度换算） |
| 79 | `postTouchEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/TouchEventProcessor.ets:474` | ets | 按 DVModel 命中测试分发给 ArkUI（FLOW-09 主干） |
| 80 | `OhosTouchProcessor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/OhosTouchProcessor.ets:14` | ets | 66 行，onTouchEvent 空实现；只贡献三个枚举，勿与 C++ 同名类混淆 |
| 81 | `_kFlutterKeyDataChannel` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:81`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L81) | dart | Dart 侧 flutter/keydata 监听；Dart 用 microseconds 解读时间戳（:491） |
| 82 | `handleRawKeyMessage` | [`packages/flutter/lib/src/services/hardware_keyboard.dart:1154`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L1154) | dart | flutter/keyevent 的 raw 处理；_transitMode 推断在 :1080 |
| 83 | `kOhosToLogicalKey` | [`packages/flutter/lib/src/services/keyboard_maps.g.dart:542`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_maps.g.dart#L542) | dart | Dart 侧逻辑键表（与 ets KeyboardMap 各一份） |
| 84 | `ohosPlane` | [`packages/flutter/lib/src/services/keyboard_key.g.dart:350`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_key.g.dart#L350) | dart | 0x01900000000，与 ets kOhosPlane 同值 |
| 85 | `PointerEventConverter` | [`packages/flutter/lib/src/gestures/converter.dart:54`](../../../flutter_ohos/packages/flutter/lib/src/gestures/converter.dart#L54) | dart | physical/devicePixelRatio → 逻辑坐标（:74），PointerDownEvent 生成边界 |
| 86 | `DispatchPointerDataPacket` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:478`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L478) | cpp | JNI 侧从 DirectBuffer 直接构造 PointerDataPacket |

---

## 5. 三语言边界说明

本流程跨 **dart / cpp / ets** 三界，**成对锚点**如下（每对给 ets 与 cpp，或 dart 与 ets）：

**对 1 · 触摸采集（ets 系统 → cpp）**
ArkUI 侧无 ets 代码可指（XComponent 由系统驱动，ets 只负责 `XComponent({...})` 声明 @ `FlutterPage.ets:45`）
→ cpp `DispatchTouchEventCB` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:252`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L252)。
这是唯一「没有 ets 对端」的一对，因为触发方是系统而非应用代码 —— 但这正是 ArkTS 与 C++ 的物理交界：`nativeXComponent_` 指针由 ArkTS 的 `XComponent` 组件创建，交给 C++ 持有。

**对 2 · 触摸回传平台视图（cpp → ets）**
cpp `PlatformViewOHOSNapi::FlutterViewOnTouchEvent` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L495)
→ ets `FlutterNapi.onTouchEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074`。
反向 napi，一参 `Array<string>`；字符串协议字段数与顺序由 `packagePacketData`（[`ohos_touch_processor.cpp:187`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L187)）与 `decodeTouchPacket`（`TouchEventProcessor.ets:227`）两头硬编码，任一侧改字段就必须同步改另一侧（当前 layout：`10 + 10*numPoints + 4`）。

**对 3 · 鼠标回传（cpp → ets）**
cpp `FlutterViewOnMouseEvent` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:532`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L532)
→ ets `FlutterNapi.onMouseEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1084`。
7 字段（[`ohos_touch_processor.cpp:902-909`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L902-L909)）；ets 侧 `postMouseEvent` @ `TouchEventProcessor.ets:617`。

**对 4 · 轴回传（cpp → ets）**
cpp `FlutterViewOnAxisEvent` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:569`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L569)
→ ets `FlutterNapi.onAxisEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1094`。
8 字段（`BuildScaledAxisPacket`，[`ohos_touch_processor.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92)）；ets 侧 `postAxisEvent` @ `TouchEventProcessor.ets:409` 用 `densityPixels` 再换一次（`TouchEventProcessor.ets:427`）。

**对 5 · 轴事件注册（ets → cpp）**
ets 无显式调用（`RegisterUIInputEventCallback` 在 cpp 侧自发）
→ cpp `OH_NativeXComponent_RegisterUIInputEventCallback` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:570`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L570)。
值得注意：轴事件是**五条回调里唯一不走 `callback_` 结构体**的，用独立注册 API + 独立回调签名（带 `ArkUI_UIInputEvent_Type`）。

**对 6 · 滚轮（ets → cpp，API<15 专用）**
ets `FlutterView.onMouseWheel` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1338`（`deviceInfo.sdkApiVersion < 15` 才发，`FlutterView.ets:1339`）被 `FlutterPage.ets:264` 的 `PanGesture` 三回调驱动
→ cpp `XComponentAdapter::OnMouseWheel` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L144) → `OnDispatchMouseWheelEvent` @ [`ohos_xcomponent_adapter.cpp:833`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L833)。
这条是**版本降级路径**：API≥15 用轴事件，API<15 靠 ets 的手势模拟。

**对 7 · 键盘事件（ets → dart，cpp 完全不参与）**
ets `KeyboardManager.onKeyEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardManager.ets:58`
→ dart `_kFlutterKeyDataChannel` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:81`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L81)（经 `KeyData.CHANNEL` @ `KeyData.ets:15` 的 `flutter/keydata`）。
**成对锚点的第三方是 dart 而不是 cpp** —— 这是本流程里唯一一条完全绕过 C++ 的输入路径。cpp 侧对键盘的唯一接触是 `OH_NativeXComponent_SetNeedSoftKeyboard`（[`ohos_xcomponent_adapter.cpp:672`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L672)，只是「需要软键盘」的开关）。

**对 8 · 键盘事件（第二条：ets → dart 的 raw 路）**
ets `sendFlutterKeyEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:47`（通道名常量在 `KeyEventChannel.ets:27`）
→ dart `handleRawKeyMessage` @ [`packages/flutter/lib/src/services/hardware_keyboard.dart:1154`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L1154)（`SystemChannels.keyEvent` 定义在 [`packages/flutter/lib/src/services/system_channels.dart:374`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L374)）。

**对 9 · 键盘状态查询（dart → ets）**
dart `syncKeyboardState` 发 `'getKeyboardState'`（[`packages/flutter/lib/src/services/hardware_keyboard.dart:595`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L595)，通道 `SystemChannels.keyboard` @ [`packages/flutter/lib/src/services/system_channels.dart:612`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L612)）
→ ets `KeyboardChannel.onMethodCall` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyboardChannel.ets:29`（唯一方法分支 `KeyboardChannel.ets:38`）。
方向与对 7/8 **相反**，这是它容易被误认为「键盘通道」的原因。

**对 10 · 键码映射（ets 表 ↔ dart 表，值必须相等）**
ets `KeyboardMap.toLogicalKey` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/KeyboardMap.ets:53` 与 `kOhosPlane` @ `KeyboardMap.ets:607`
↔ dart `kOhosToLogicalKey` @ [`packages/flutter/lib/src/services/keyboard_maps.g.dart:542`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_maps.g.dart#L542) 与 `LogicalKeyboardKey.ohosPlane` @ [`packages/flutter/lib/src/services/keyboard_key.g.dart:350`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_key.g.dart#L350)。
两处 `ohosPlane` 都是 `0x01900000000`（逐位核对一致）；但**两张映射表是各自维护的**，不是同一份生成物。

**对 11 · 光标（dart → ets，cpp 不参与）**
dart `SystemChannels.mouseCursor` @ [`packages/flutter/lib/src/services/system_channels.dart:454`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L454)（名 `'flutter/mousecursor'`）
→ ets `MouseCursorChannel` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/MouseCursorChannel.ets:73` → `MouseCursorPlugin.activateSystemCursor` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/mouse/MouseCursorPlugin.ets:44`。
cpp 侧零参与，与键盘同属「纯 ArkTS 通道」。

**成对锚点合计：11 对，其中 4 对（对 2/3/4/6）是 cpp↔ets 双向，3 对（对 7/8/9）是 ets↔dart，2 对（对 10/11）是 ets↔dart 查表/通道，1 对（对 1）是系统↔cpp，1 对（对 5）是 cpp 自发。**

---

## 6. 与 Android/iOS 实现的差异

### 6.1 事件从哪来：三种完全不同的入口

| | OHOS | Android | iOS |
| --- | --- | --- | --- |
| 谁送来 | **ArkUI XComponent 的 C 回调**：`DispatchTouchEventCB` @ [`ohos_xcomponent_adapter.cpp:252`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L252)，由 `OH_NativeXComponent_RegisterCallback`（`:558`）注册 | **JVM 层的 `MotionEvent`**：`FlutterView.onTouchEvent(MotionEvent)` @ [`FlutterView.java:894`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterView.java#L894) → `AndroidTouchProcessor.onTouchEvent` @ [`AndroidTouchProcessor.java:143`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L143) | **`UIResponder` 四联**：`touchesBegan/Moved/Ended/Cancelled` @ [`FlutterViewController.mm:1339/1343/1347/1351`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L1339) → 统一走 `dispatchTouches:` @ `:1176` |
| 事件对象 | `OH_NativeXComponent_TouchEvent`（C 结构体副本，需 `OH_NativeXComponent_GetTouchEvent` 主动取，`:756`） | `MotionEvent`（Java 对象，由 View 系统直接传入，含全部指针与历史点） | `NSSet<UITouch*>` + `UIEvent`（Objective-C） |
| 到 Flutter 的桥 | **C++ 直接构造** `PointerDataPacket`（[`ohos_touch_processor.cpp:281`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L281)），同进程调用 | **JNI + 直接 ByteBuffer**：`FlutterJNI.dispatchPointerDataPacket(ByteBuffer, position)` @ [`FlutterJNI.java:747`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L747) → `nativeDispatchPointerDataPacket` → [`platform_view_android_jni_impl.cc:478`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L478) 用 `env->GetDirectBufferAddress` 零拷贝构造 | **C++ 直接构造**（同 OHOS），`dispatchTouches` 里 `make_unique<PointerDataPacket>` |
| 关于 `InputChannel` | **不使用**。OHOS 的输入分发由 ArkUI 的 XComponent 组件层接管，应用侧只拿到回调 | 本树 `shell/platform/android/` 下 **`grep InputChannel` 无命中**：Flutter 的 Android 嵌入层不自己开 `InputChannel`，`MotionEvent` 由 Android View 系统的 `ViewRootImpl` 正常投递到 `FlutterView`（`FlutterView` 只是普通 `View` 子类） | 不使用 |
| 线程 | 回调在 **ArkTS 主线程**（= platform thread = merged UI thread） | `MotionEvent` 在 **Android 主线程**（= platform thread）；`FlutterJNI.dispatchPointerDataPacket` 带 `@UiThread` 注解（`:746`） | 主线程（`UIResponder` 语义） |

**关键差异一句话**：Android 的输入是**「JVM 层 MotionEvent → JNI → DirectByteBuffer → PointerDataPacket」**，中间有一次 JNI 跨界 + 一次 Java 侧打包（`AndroidTouchProcessor` 用 `ByteBuffer.putLong` 逐字段，`:362-395`）；OHOS 的输入是**「ArkUI XComponent C 回调 → C 结构体 → C++ 直接填 PointerData」**，**零 JNI、零序列化**（native 分支）。所以 OHOS 的触摸到框架延迟理论上比 Android 少一次 JNI 往返，但代价是**丢了 MotionEvent 的批量信息**（见下）。

### 6.2 打包粒度：Android 一包多指，OHOS 一包一指

| | OHOS | Android |
| --- | --- | --- |
| `PointerDataPacket` 大小 | **恒为 1**（`numTouchPoints = 1`，[`ohos_touch_processor.cpp:280`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L280)） | `originalPointerCount + (shouldRemovePointer ? 1 : 0)`（[`AndroidTouchProcessor.java:175`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L175)） |
| 多指如何表达 | 每指一个独立 `device = touchEvent->id`（[`ohos_touch_processor.cpp:293`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L293)），系统分别回调 | 一个 packet 内多条 PointerData，各自 `device = (pointerId << TOOL_TYPE_BITS) \| toolType`（`uniquePointerIdByType`，[`AndroidTouchProcessor.java:290-294`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L290-L294)） |
| MOVE 是否带其它指 | 不带（只有主事件） | ACTION_MOVE 时**遍历所有指针**各发一条（[`AndroidTouchProcessor.java:214-216`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L214-L216)）；ACTION_UP 时还把非抬起指转成带 `POINTER_DATA_FLAG_BATCHED` 的 MOVE（[`AndroidTouchProcessor.java:188-192`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L188-L192)） |
| 是否合成 REMOVE | **不合成**（全树无 kRemove） | ACTION_UP/POINTER_UP 且 kind==TOUCH 时**合成一条 kRemove**（[`AndroidTouchProcessor.java:198-209`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L198-L209)），注释说明是为了「把触摸切成以 DOWN 开始、UP 结束的独立段，防止 Flutter 在段之间产生 hover」 |
| `view_id` | 不赋值（`PointerData::Clear()` 后为 0，恰好等于 `kFlutterImplicitViewId`，[`engine/src/flutter/common/constants.h:35`](../../../flutter_ohos/engine/src/flutter/common/constants.h#L35)） | 显式 `IMPLICIT_VIEW_ID = 0`（[`AndroidTouchProcessor.java:114`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L114)，使用于 `:312`） |
| `buttons`（触摸） | DOWN/MOVE 时补 `kPointerButtonTouchContact`（[`ohos_touch_processor.cpp:312-315`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L312-L315)，PC 兼容补丁） | kind 非 MOUSE/STYLUS 时 `buttons = 0`（[`AndroidTouchProcessor.java:339`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L339)） |

**后果**：OHOS 多点触控在框架层表现为「多个独立设备各自 DOWN/MOVE/UP」，Android 表现为「一个设备一次带多指」。这对 `PointerDataPacketConverter` 的 `states_[device]` 语义完全不同 —— OHOS 天然每指独立 state，Android 是一个 packet 内多 device 各自 state。

### 6.3 映射表的逐项差异

| 维度 | OHOS | Android |
| --- | --- | --- |
| `Change` 分支数 | **4**（DOWN/UP/CANCEL/MOVE）+ 兜底 CANCEL（[`ohos_touch_processor.cpp:115`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L115)） | **8**（DOWN/UP/POINTER_DOWN/POINTER_UP/MOVE/HOVER_MOVE/CANCEL/SCROLL）+ 返回 -1 表示忽略（[`AndroidTouchProcessor.java:517`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L517)） |
| 多点 DOWN/UP | 无专门 action，靠系统给独立事件 | `ACTION_POINTER_DOWN`/`ACTION_POINTER_UP` 显式映射 |
| HOVER | 触摸路径**没有**；鼠标路径用「无按键 + kMove」改写（[`ohos_touch_processor.cpp:874`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L874)） | `ACTION_HOVER_MOVE` 直接映射 HOVER（`:541-543`） |
| SCROLL（signal） | 触摸路径 `kNone`（注释「XComponent not support Scroll」，[`ohos_touch_processor.cpp:297`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L297)），滚轮走鼠标路径 `kScroll`（[`ohos_touch_processor.cpp:865`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L865)） | `ACTION_SCROLL` → HOVER + `PointerSignalKind.SCROLL`（`:356-360`） |
| `toolType` 未知 | → `kTouch`（`:181-182`） | → `PointerDeviceKind.UNKNOWN`（`:571-574`） |
| 笔的种类 | 9 个 toolType 映射到 5 个 kind，含 BRUSH/PENCIL/AIRBRUSH（`:165-183`） | 4 个 toolType（FINGER/STYLUS/MOUSE/ERASER，`:561-575`） |
| `kTrackpad` | 轴事件硬编码（[`ohos_touch_processor.cpp:463`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L463)、`:618`） | `isTrackpadPan` 时硬编码（`:366-368`），靠 `ongoingPans` 状态判断 |
| 鼠标 `device` | **常量 -104**（`:34`、`:860`），注释说防多 hover | `uniquePointerIdByType` 动态生成 |
| 鼠标按键处理 | 自建 `mouse_button_state_` 位状态机（`:783`），首键 kDown、追加 kMove | 直接用 `event.getButtonState() & 0x1F`（`:324-327`），不维护跨事件状态 |

### 6.4 iOS 的对照点

- iOS 的 `dispatchTouches`（[`FlutterViewController.mm:1176`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L1176)）**同时**决定 `Change`（`PointerDataChangeFromUITouchPhase`）与 `kind`（`DeviceKindFromTouchType`），并用 `reinterpret_cast<int64_t>(touch)` 当 `device`（`:1236`）—— 与 OHOS 用 `touchEvent->id` 当 device 是同一思路（对象指针/id 即设备标识）。
- iOS 显式 `pointer_data.view_id = self.viewIdentifier`（`:1238`），OHOS 不设（靠 Clear 归零）。
- iOS 的 `touches_to_remove_count`（`:1205-1211`）与 `remove_pointer_data.change = kRemove`（`:1331`）—— 又一次证明「抬手后发 REMOVE」是跨平台惯例，OHOS 缺这一步。
- iOS 的时间戳是 `touch.timestamp * 1000 * 1000`（秒→微秒，`:1232-1233`），Android 是 `getEventTime() * 1000`（毫秒→微秒，[`AndroidTouchProcessor.java:362`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L362)），**两家都往微秒走**。OHOS 是 `timeStamp / 1000`（`:286`），方向**相反** —— 这只在「系统给的是纳秒」时才对。见 open_questions。
- iOS 有 `triggerTouchRateCorrectionIfNeeded`（[`FlutterViewController.mm:1211`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L1211) 调用，实现于 `:1385`）主动修正触摸投递帧率；OHOS 没有对应机制，只有被动的 `SmoothPointerDataDispatcher`。

---

## 7. 与其他流程的衔接

本流程只使用任务书给定的 anchor_id，不新增。

| anchor_id | 方向 | 本流程视角 |
| --- | --- | --- |
| `H-ARKTS-TO-INPUT` | in（FLOW-05 → 本流程） | 见 front-matter handoff。C++ 在把触摸打包成字符串数组后，经 `napi` 反向 `InvokeJsMethod` 打回 ArkTS：`FlutterViewOnTouchEvent` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L495) → `FlutterNapi.onTouchEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074`。**注意这条分支的终点属 FLOW-09**（平台视图分发），本流程只负责把包做对（字段数、顺序、坐标单位）。 |
| `H-VSYNC-TO-INPUT` | in（FLOW-07 → 本流程） | 两处耦合：① 触摸上下行**反向投票**给 vsync（`VsyncVotingTouchValue` @ [`ohos_touch_processor.cpp:674`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L674) → `VoteTouchValue` @ [`ohos_vsync_voting_mgr.h:97`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L97)，UP 还额外延迟 3 秒投一次）；② 输入节奏整形依赖**二级 vsync**：`SmoothPointerDataDispatcher::DispatchPacket`（[`engine/src/flutter/shell/common/pointer_data_dispatcher.cc:28`](../../../flutter_ohos/engine/src/flutter/shell/common/pointer_data_dispatcher.cc#L28)）靠 `ScheduleSecondaryVsyncCallback`（[`engine/src/flutter/shell/common/engine.cc:585`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L585) → [`engine/src/flutter/shell/common/vsync_waiter.cc:53`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L53)）释放在帧内积压的 `pending_packet_`。 |
| `H-INIT-TO-VSYNC` | 参考（FLOW-04 → FLOW-07） | 只用来确认「谁提供 `AwaitVSync` 的实现」——本流程不展开。 |

**与 FLOW-09 的边界（非 anchor，仅说明）**：`TouchEventProcessor`（ets，824 行）拿到包之后如何按 `DVModel.children` 逆序命中测试、如何用 `params['affineTransform']` 修正旋转/缩放后的本地坐标（`TouchEventProcessor.ets:776` `applyAffineTransform`）、如何 `nodeController.postEvent()`（`EmbeddingNodeController.ets:279`）并「在第一个消费事件的视图处 break」——全部归 FLOW-09。**本流程的交出点**是 `postTouchEvent` / `postMouseEvent` / `postAxisEvent` 的**入参字符串数组**，即 `packagePacketData`（[`ohos_touch_processor.cpp:187`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L187)）与 `BuildScaledAxisPacket`（[`ohos_touch_processor.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92)）定义的协议。

**与 FLOW-07 的投票重复（提示，非 anchor）**：`nativeLTPODispatchHighFrameRate`（[`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3309`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3309) 附近）在返回键时也会投 `TOUCH_TYPE_UP`，与 `OhosTouchProcessor::VsyncVotingTouchUp`（[`ohos_touch_processor.cpp:684`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L684)）可能重复。已在 FLOW-07 的 open_questions 里提出交叉确认，本流程确认**两条代码路径都真实存在**，但「同一次交互是否投两遍」需要运行期才能定。

---

## 8. open_questions

见 front-matter 的 `open_questions`（共 19 条）。按主题归类，编号与 front-matter 顺序一致。

**线程与延迟（1-2）**
1. 合并线程（[`engine/src/flutter/common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) 默认 `kEnabled` → [`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225) `ui_runner = platform_runner`，且 [`ohos_shell_holder.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L161) 的 ThreadHost mask 无 `kUi`）下，触摸处理与 build/layout/paint 串行。「输入延迟 = 1 帧」还是「1 帧 + 排队抖动」，无量化依据。
2. [`engine/src/flutter/shell/common/shell.cc:1170`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1170) 的 platform-runner DCHECK 与 [`shell.cc:1172`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1172) 的同线程自我投递：`FML_CHECK` 在 OHOS 不 abort（[`logging.cc:284`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284)），断言形同虚设，是否有意。

**多指与状态残留（3-7）**
3. `numTouchPoints = 1`（[`ohos_touch_processor.cpp:280`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L280)）—— 主动放弃「一包多指」（Android 一包多指，[`AndroidTouchProcessor.java:177`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/AndroidTouchProcessor.java#L177)），为什么。
4. `device = touchEvent->id`（[`ohos_touch_processor.cpp:293`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L293)）+ 鸿蒙手指 id 是否可复用未定；若复用，`states_` 残留状态会让新 DOWN 被当作 hover→down（[`pointer_data_packet_converter.cc:186-214`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L186-L214)），`shouldDropTouchEvent` 挡不住。
5. OHOS 从不发 `kRemove`（全树无写入点），`states_[device]` 永不清除（kUp 分支只置 `is_down=false`）；补不补。
6. `toolType` 固定取第 0 点（[`ohos_touch_processor.cpp:305`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L305)），多指混合输入（手指+笔）判定错。
7. 缩放双份：native 分支不缩放（[`ohos_touch_processor.cpp:288-289`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L288-L289)），ArkTS 分支缩放（[`ohos_touch_processor.cpp:657-658`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L657-L658)），注释（[`ohos_touch_processor.cpp:44-53`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L44-L53)）只解释后者。

**坐标系与换算（8）**
8. `GetScreenToLayoutScale` 返 `system_density / flutter_dpr`（[`platform_view_ohos.cpp:359-369`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L359-L369)），ets 侧 `decodeTouchPacket` 又除 `display.getDefaultDisplaySync().densityPixels`（`TouchEventProcessor.ets:231-234`）—— 乘再除，净效果 `÷ flutter_dpr`；DPR 知识分散 C++/ETS 两侧，任一侧改密度语义就静默错位。

**轴与滚轮（9-10）**
9. `apiVersion_ < 15` 走 ets PanGesture 老路，`g_resizeRate(0.8)` / `g_scrollDistance` 是全局量（[`ohos_xcomponent_adapter.cpp:25-27`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L25-L27)，且 `g_scrollDistance` 只在 `:845-858` 重置），多窗口会串；`accumulatedPan*` 只在 DOWN 时重置（`:430-431`/`:575-577`），漏 DOWN 就带残留。
10. `if (g_isMouseLeftActive) return;`（[`ohos_xcomponent_adapter.cpp:839`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L839)）—— 全局左键状态让 A 窗口按住左键时 B 窗口滚轮失效。

**鼠标（11-13）**
11. hover 判定 `button == NONE_BUTTON && change == kMove`（`:874-879`）；触控板滚动报 `kMouse`（`:541`）而捏合报 `kTrackpad`（`:618`），同一设备两种 kind，框架侧会否当两个设备。
12. `SendFinalMoveEventBeforeLeave` 用「边界外 0.1」（`MOUSE_BOUNDARY_OFFSET`，`:29`）而 `HandleMouseEvent` isLeave 时又把 `physical_x/y` 覆写成 -1（`:855-856`）；MouseTracker 依赖哪个。
13. 滚轮路径 `change` 落到 `kCancel`（`MOUSE_NONE` → default，[`ohos_touch_processor.cpp:139-140`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L139-L140)）而 `signal_kind = kScroll`。**已确认当前无害**（[`pointer_data_packet_converter.cc:47`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/pointer_data_packet_converter.cc#L47) 的 kNone 前置判断与 [`converter.dart:83`](../../../flutter_ohos/packages/flutter/lib/src/gestures/converter.dart#L83) 的 signalKind switch 先看 signal，signal 非 None 时 `change` 被忽略），但靠分支顺序而非显式契约：`HandleScrollEvent`（`:542-543`）自己写 `change = kHover`，`OnDispatchMouseWheelEvent` 这条路写出 `kCancel`。同一语义两条路不同值，是否该统一或显式注释「signal_kind 非 None 时 change 无意义」。

**键盘（14-16）**
14. 三条通道并行（`flutter/keyboard` 查询、`flutter/keyevent` 事件、`flutter/keydata` 二进制 embedder），`KeyboardManager.onKeyEvent`（`KeyboardManager.ets:58-66`）同时喂 keydata 与 keyevent，每键发两遍；`_transitMode` 定为 `keyDataThenRawKeyData`（[`hardware_keyboard.dart:1080`](../../../flutter_ohos/packages/flutter/lib/src/services/hardware_keyboard.dart#L1080)）后 `handleRawKeyMessage`（`:1154`）仍会处理 raw 那一路，框架靠什么去重。
15. `encodeKeyEvent` 把 `flags` 塞成 keyText 字符串（`KeyEventChannel.ets:72`），与 Android 的整型 flags 错位；Dart 侧 `RawKeyEventDataOhos` 不读 flags（[`raw_keyboard_ohos.dart:56-64`](../../../flutter_ohos/packages/flutter/lib/src/services/raw_keyboard_ohos.dart#L56-L64)）所以无害，是遗留还是预留。
16. 键码映射表两份（ets `KeyboardMap.toLogicalKey` @ `KeyboardMap.ets:53` / dart `kOhosToLogicalKey` @ [`keyboard_maps.g.dart:542`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_maps.g.dart#L542)），`ohosPlane` 两处同值（`KeyboardMap.ets:607` 与 [`keyboard_key.g.dart:350`](../../../flutter_ohos/packages/flutter/lib/src/services/keyboard_key.g.dart#L350)，均 `0x01900000000`）。两张表由谁生成、如何保证同步；不一致会导致「框架 logicalKey ≠ embedder logicalKey」。

**光标（17）**
17. `resolveSystemCursor`（`MouseCursorPlugin.ets:77-138`）把多数 kind 折叠成 `PointerStyle.DEFAULT`；`activateSystemCursor` 的 'none' 分支走 `setPointerVisibleSync(false)`（`:49-56`）而 `destroy` 强制 `setPointerVisibleSync(true)`（`:146`）—— 多窗口下 A 窗口 destroy 会把全局光标设为可见，影响 B。平台 API 粒度问题还是可按窗口修。

**状态与版本分叉（18-19）**
18. `OhosTouchProcessor` 的成员（`accumulatedPanX_/accumulatedPanY_/accumulatedScale_/lastMouseX_/lastMouseY_/mouse_button_state_/activeFingerIds_`）是每 XComponent 一份（作为 `XComponentBase` 成员 `ohosTouchProcessor_`，[`ohos_xcomponent_adapter.h:113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L113)），但 `deviceId` 来自系统（`dynamicGetDeviceId_`），设备重连后累计值不重置。是否需要超时重置？
19. `HandleVirtualTouchEvent`（[`ohos_touch_processor.cpp:922`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L922)）在 `apiVersion_ >= 20` 直接 return（[`ohos_touch_processor.cpp:926-930`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L926-L930)），API<20 的鼠标来源触摸被转成虚拟触摸喂平台视图，API>=20 走真鼠标事件 —— 同一次点击在不同 API 上给平台视图的事件类型不同（TouchEvent vs MouseEvent）。下游 FLOW-09 是否对两种都适配？

**另见 `unverifiable`**
- 时间戳单位（纳秒 vs 微秒）决定 `timeStamp / 1000`（[`ohos_touch_processor.cpp:286`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L286)）是对还是差 1000 倍 —— 本流程**最可能藏真 bug** 的一处，SDK 头缺失，本树无法判定（Android 是 `getEventTime() * 1000`、iOS 是 `timestamp * 1000 * 1000`，两家都往微秒走，OHOS 方向相反）。
- `OH_NativeXComponent_TouchEvent.touchPoints[]` 的固定长度（多指上限）、`timeStamp`/`deviceId` 语义、各 `OH_ArkUI_*` 接口的单位与坐标系 —— 全部依赖不在本树的 SDK 头。
