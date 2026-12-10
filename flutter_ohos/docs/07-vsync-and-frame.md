---
doc_id: FLOW-07
title: Vsync 与帧调度：从 OH_NativeVSync 到 SchedulerBinding.handleBeginFrame
owner: flow-vsync
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "vsync 信号的真实来源：C++ 直调 OHOS native_vsync NDK（OH_NativeVSync_Create / OH_NativeVSync_RequestFrameWithMultiCallback），而非 ArkTS 侧"
  - "ArkTS NativeVsyncChannel 的真实职责：flutter/nativevsync 控制通道（DVsync / LTPO 投票 / 开关查询），既不是 vsync 发起方也不是 vsync 接收方"
  - "VsyncWaiterOHOS 构造/析构：vsync_handle_ 的创建、Attach/DetachNativeVsync"
  - "AwaitVSync 的时序：VSyncVotingFrameRate → UI runner 上 RequestFrameWithMultiCallback；vsync_handle_ 为空时的日志级早退及其后果"
  - "OnVsyncFromOHOS：data 空指针检查、thread_local firstCall 的 QoS 提升、GetVsyncPeriod 换 period、frame cache 的 4ms 补偿、FrameTimingsRecorder 三时间戳"
  - "基类 VsyncWaiter：AsyncWaitForVsync 的每帧一次语义、FireCallback 两个重载、Pause/ResumeDartEventLoopTasks、ScheduleSecondaryCallback（二级 vsync）"
  - "刷新率感知：UpdateDisplayRefreshRate 的 period→rate 换算与最近档位吸附、PlatformViewOHOSNapi::all_refresh_rates / display_refresh_rate、OHOSDisplay::GetRefreshRate 上报"
  - "OhosVsyncVotingMgr：单例、公开方法清单、投票优先级、降档阻尼、SetExpectedFrameRateRange 下发"
  - "vsync → Animator::BeginFrame → Shell::OnAnimatorBeginFrame → Engine::BeginFrame → PlatformConfiguration::BeginFrame → Dart _beginFrame → SchedulerBinding.handleBeginFrame / handleDrawFrame 的完整调用链"
  - "首帧特殊路径：Shell::OnPlatformViewCreated 的 waiting_for_first_frame_ + ScheduleFrame、PlatformViewOHOS::InstallFirstFrameCallback → FlutterViewOnFirstFrame；OHOS 不调用 Shell::WaitForFirstFrame"
  - "与 Android（Choreographer / JNI VsyncWaiter / nativeOnVsync）/ iOS（CADisplayLink）的 API 级差异"
scope_out:
  - "surface 提交与上屏（FLOW-06）：SET_DESIRED_PRESENT_TIMESTAMP 的 -2ms 补偿只作为下游交接提及，不展开"
  - "触摸/键鼠/轴事件的分发（FLOW-08）：只讲 OhosTouchProcessor 与 napi 触摸路径对 OhosVsyncVotingMgr 的投票副作用"
  - "鸿蒙 displaySync 系统能力内部实现（系统 API 不在本树，unverifiable）"
  - "OH_NativeVSync_* / OH_QoS_SetThreadQoS / OH_NativeVSync_SetExpectedFrameRateRange 的 NDK 内部实现（SDK 头文件与实现均不在本树）"
entry_anchor: "VsyncWaiterOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20"
exit_anchor: "VsyncWaiterOHOS::OnVsyncFromOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:122"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-INIT-TO-VSYNC"
    from: "Shell::CreateShellOnPlatformThread 向 PlatformViewOHOS 索要 waiter（shell.cc:296），拿到后注入 Animator（shell.cc:376）；TaskRunners 的 ui/platform 是否同一 runner 由 settings.merged_platform_ui_thread 决定"
    to: "PlatformViewOHOS::CreateVSyncWaiter @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:490"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-VSYNC-TO-INPUT"
    from: "vsync 时间基准（frame_start_time / frame_target_time / dart_frame_deadline）由 FireCallback 打到 UI runner；触摸的二级 vsync 复用同一条 AwaitVSync 通路"
    to: "VsyncWaiter::ScheduleSecondaryCallback @ engine/src/flutter/shell/common/vsync_waiter.cc:53"
unverifiable:
  - "OH_NativeVSync_Create / OH_NativeVSync_GetPeriod / OH_NativeVSync_RequestFrameWithMultiCallback / OH_NativeVSync_Destroy / OH_NativeVSync_DVSyncSwitch 的实现与回调线程保证：SDK 头 native_vsync/native_vsync.h 不在本树，单测只能靠 test_stubs/ace_graphic_ndk_stub.cc 的 __wrap_ 桩（桩里 GetPeriod 恒返 16666667，RequestFrame 恒返 0）"
  - "OH_QoS_SetThreadQoS(QOS_USER_INTERACTIVE) 的真实调度效果（qos/qos.h 不在本树），以及它对合并后的 ArkTS 主线程是否真的生效"
  - "OH_NativeVSync_SetExpectedFrameRateRange 的期望值语义（range {min,max,expected} 如何被显示子系统采纳）；本树只能看到 dlsym 与调用点"
  - "鸿蒙 displaySync / 显示子系统的 vsync 产生机制：本树没有任何 @ohos.graphics.displaySync 引用，vsync 由 NDK 层向上交付，系统侧实现不可读"
  - "vsync 缺失（notify 不来）时的真实设备表现：只能从代码推断 pending_frame_semaphore_ 不被 Signal、后续 RequestFrame 全部早退，无法运行验证"
  - "端到端帧率是否真的按 60/90/120 运行：无 out/、无设备，TRACE_EVENT 的 OHOSVsync / SetExpectedFrameRateRange 无法抓取"
open_questions:
  - "thread_local firstCall 的 QoS 提升在合并线程下的语义：合并后 UI runner == platform runner（ohos_shell_holder.cpp:225），而 ThreadHost 不创建 ui 线程（mask 无 kUi，thread_host.cc:86），因此 kDisplay 对应的 QOS_USER_INTERACTIVE（ohos_shell_holder.cpp:44）根本不会作用于平台线程。firstCall 分支（vsync_waiter_ohos.cpp:127-132）很可能是平台线程唯一一次 QoS 提升——这是有意设计还是巧合？本树无注释说明。"
  - "firstCall 是 thread_local，跨 VsyncWaiterOHOS 实例共享：多引擎（FlutterEngineGroup）共用同一条 ArkTS 主线程时，只有第一个引擎的第一次 vsync 会打 QoS，之后的引擎全部跳过。多引擎场景下后续引擎是否缺少 QoS 提升？"
  - "若创建时 OH_NativeVSync_Create 返回 null（vsync_waiter_ohos.cpp:31-33 仅 FML_LOG(ERROR)），AwaitVSync 会永久早退（:101-104）。此时 VsyncWaiter::AsyncWaitForVsync 已把 callback_ 存下、Animator 已 TryWait 掉 pending_frame_semaphore_（animator.cc:253）且只有 BeginFrame 会 Signal（:94）——形成一个静默死锁。FML_CHECK 在 OHOS 不 abort，所以表现是「应用不崩但永不重绘」。这是有意降级还是漏检？"
  - "OhosVsyncVotingMgr::AttachNativeVsync 的 key 是硬编码字符串 \"VsyncWaiterOHOS\"（vsync_waiter_ohos.cpp:37），而实现用 map::insert（ohos_vsync_voting_mgr.cpp:291）——同一 key 不会覆盖。多引擎/多窗口下第二个 waiter 的 handle 进不去这张表，VotingBySelf 的下发列表（:453）会漏引擎；且任一引擎析构时 Detach（:46/:296）会把共享条目删掉。这是已知取舍还是缺陷？"
  - "display_refresh_rate 是裸 static int32_t（platform_view_ohos_napi.h:236），存在两条无锁写入路径：Ets 的 updateRefreshRate → nativeUpdateRefreshRate（:1208），和 vsync 回调线程的 GetVsyncPeriod → UpdateDisplayRefreshRate（vsync_waiter_ohos.cpp:85）。all_refresh_rates 用了 atomic shared_ptr，但 display_refresh_rate 没有。二者竞争时以谁为准？"
  - "OhosVsyncVotingMgr::local_framerate_ / delay_drop_framerate_times_ 是裸 int（h:151/:174），VotingByNativeVsync 跑在 IO runner（vsync_waiter_ohos.cpp:216），VotingBySelf 跑在 NAPI 调用线程（ohos_touch_processor.cpp:690/715）。跨线程读写未加锁，是否只依靠「IO 串行 + NAPI 串行」的弱假设？"
  - "VoteVideoValue 写入 video_voting_（ohos_vsync_voting_mgr.cpp:249/251），但 VoteFinalFrameRateByPriority（:302）从不读它——视频投票在优先级链里没有出口。单测 VoteVideoSetsFpsByFrameRate 也承认「video 不直接影响结果」。是功能未接线还是已废弃？"
  - "LTPO 统计口径：VoteFinalFrameRateByPriority 在 touch_voting_ == FPS_NO_VOTING 时直接返回 60（:314-318），而触屏设备默认无触摸投票，意味着「无触摸即锁 60」。这与 LTPO 的省电目标一致，但动画投票（ANIMATION 分支）在该前置判据下永远不可达，是否与设计意图相悖？"
  - "SetDvsyncSwitch 末端未接线：nativeSetDVsyncSwitch（napi:2946）取到 waiter 后只 LOGD（:2986），未调 VsyncWaiterOHOS::SetDvsyncSwitch（vsync_waiter_ohos.cpp:183），全树该函数只在单测里被调用；同时 ets 的 isEnable 分支（NativeVsyncChannel.ets:55）在 Dart 侧也没有调用方。是预留还是遗漏？"
  - "首帧为何 OHOS 不走 WaitForFirstFrame：Shell::WaitForFirstFrame（shell.cc:2242）唯一生产调用方是 iOS，OHOS 改为 napi 回调 FlutterViewOnFirstFrame 的 fire-and-forget 模式，shell.cc:1367-1372 的 waiting_for_first_frame_ 清除逻辑无人等待。首帧卡住是否只能靠黑屏/超时暴露？"
  - "AnimationType::SCALE/ROTATION 无实现是否有意：VoteAnimationValue 的 switch 落到 default: break（ohos_vsync_voting_mgr.cpp:188-193），但 ets 枚举（NativeVsyncChannel.ets:29-33）与 NAPI 都保留了这两个取值。是预留还是遗留？"
  - "HIGH_FPS_MAINTAINED_TIMES = 4 的依据：DelayFrameRateDropForStability（ohos_vsync_voting_mgr.cpp:353）用 4 次 vsync 作降档阻尼，注释只说「需要等一定帧数」（:53-54），未说明为何是 4；60Hz 下约 66ms、120Hz 下约 33ms，阻尼时长差 2 倍是否符合预期？"
  - "投票路径重复：nativeLTPODispatchHighFrameRate（napi:3309）在返回键时投一次 TOUCH_TYPE_UP（:3338），与 OhosTouchProcessor 的 VotingTouchUp（ohos_touch_processor.cpp:690）重复，同一次交互是否投两遍？需 FLOW-08 交叉确认。"
  - "端到端帧率不可验证：本树无 out/、无设备，OHOSVsync / SetExpectedFrameRateRange / ChangeRefreshRate 三条 TRACE_EVENT 都无法实抓，「动画是否真的按 60/90/120 跑」只能靠代码推断。"
  - "-2ms present 补偿与 4ms target 补偿叠加是否互相抵消：ohos_surface_gl_skia.cpp:258-261 把 present 时间戳减 2ms（注释明说理由是「vsync may get a perid of 7.1 ms when 120hz」），而 VsyncWaiterOHOS 在 frame cache 开启时把 frame_target_time 加 4ms（vsync_waiter_ohos.cpp:149-151）。一减一加量级接近，净效果是否为设计意图？本树无法运行验证。"
---

## 1. 一句话总览

鸿蒙的 vsync 不走 ArkTS：`PlatformViewOHOS::CreateVSyncWaiter` 造出一个 `VsyncWaiterOHOS`，构造时用 NDK `OH_NativeVSync_Create` 拿到一个 `vsync_handle_`，`AwaitVSync` 把「要下一帧」的请求以 `OH_NativeVSync_RequestFrameWithMultiCallback` 挂到 UI runner 上，系统在下一个 vsync 回调 `OnVsyncFromOHOS(timestamp, data)`，后者用 `OH_NativeVSync_GetPeriod` 现取刷新周期、算出 `frame_start_time / frame_target_time / dart_frame_deadline`，经基类 `VsyncWaiter::FireCallback` 抛回 UI runner，最终落到 `Animator::BeginFrame` → `Shell::OnAnimatorBeginFrame` → Dart 的 `SchedulerBinding.handleBeginFrame`。ArkTS 的 `NativeVsyncChannel` 只承担 `flutter/nativevsync` 这条**控制通道**（DVsync 开关、LTPO 动画速度投票、LTPO 开关状态查询），与 vsync 信号本身无关。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant Sys as OH 显示子系统 (native_vsync, 不在本树)
    participant NDK as libnative_vsync.so (NDK)
    participant W as VsyncWaiterOHOS (cpp)
    participant Base as VsyncWaiter (cpp)
    participant An as Animator (cpp)
    participant Sh as Shell / Engine (cpp)
    participant PC as PlatformConfiguration (cpp)
    participant Dart as SchedulerBinding (dart)
    participant Ets as NativeVsyncChannel (ets)

    Note over Sh: Shell::CreateShellOnPlatformThread<br/>platform_view->CreateVSyncWaiter() (shell.cc:296)
    Sh->>W: make_unique<VsyncWaiterOHOS>(task_runners_, enable_frame_cache_)
    W->>NDK: OH_NativeVSync_Create("flutterSyncName", 14) (cpp:30)
    NDK-->>W: vsync_handle_
    W->>W: OhosVsyncVotingMgr::AttachNativeVsync("VsyncWaiterOHOS", handle) (cpp:37)
    Sh->>An: make_unique<Animator>(*shell, task_runners, std::move(vsync_waiter)) (shell.cc:376)

    Note over Dart: 需要一帧 → PlatformDispatcher.scheduleFrame (dart:855)<br/>→ PlatformConfigurationNativeApi::ScheduleFrame (cpp:659)
    Dart->>Sh: Engine::ScheduleFrame → Animator::RequestFrame (animator.cc:241)
    Sh->>Sh: pending_frame_semaphore_.TryWait() (animator.cc:253)<br/>false → 本帧已有请求，直接返回
    Sh->>An: PostTask(UI runner) → Animator::AwaitVSync (animator.cc:277)
    An->>Base: waiter_->AsyncWaitForVsync(cb) (animator.cc:279 / vsync_waiter.cc:27)
    Note over Base: callback_ 已存在 → 只记一次，不重复 RequestFrame
    Base->>W: AwaitVSync() (cpp:99)
    W->>W: vsync_handle_ == nullptr ? (cpp:101) → LOGE 并 return
    W->>W: VSyncVotingFrameRate() (cpp:106) → PostTask(IO) → VotingByNativeVsync (voting:415)
    W->>NDK: RunNowOrPostTask(UI runner) → OH_NativeVSync_RequestFrameWithMultiCallback(handle, &OnVsyncFromOHOS, weak_this) (cpp:114)

    Note over Sys: 下一个硬件 vsync 到来
    Sys->>NDK: 帧时钟边沿
    NDK->>W: OnVsyncFromOHOS(timestamp, weak_this) (cpp:122)
    W->>W: data == nullptr ? (cpp:123) → LOGE 并 return
    W->>W: firstCall ? (cpp:127) → OH_QoS_SetThreadQoS(QOS_USER_INTERACTIVE) (cpp:128)<br/>firstCall = false (cpp:131)
    W->>W: GetVsyncPeriod() (cpp:143 → :90)
    W->>NDK: OH_NativeVSync_GetPeriod(handle, &period) (cpp:93)
    NDK-->>W: period (ns)
    W->>W: UpdateDisplayRefreshRate(period) (cpp:94 → :53)<br/>1e9/period → 吸附到 all_refresh_rates 最近档
    W->>W: frame_time = epoch(timestamp); target = frame_time + period<br/>; deadline = frame_time + deadline_period（frame cache 开时 target += 4ms）(cpp:149-156)
    W->>W: ConsumePendingCallback(weak_this, ...) (cpp:165 → :169)
    W->>Base: shared_this->FireCallback(f, t, deadline) (cpp:178 → vsync_waiter.cc:94)
    Base->>Base: PauseDartEventLoopTasks() (vsync_waiter.cc:123 → :162)
    Base->>Dart: PostTask(UI runner)：RecordVsync(f,t,deadline) 后 callback(recorder) (vsync_waiter.cc:138/147)
    Base->>Dart: ResumeDartEventLoopTasks(ui_task_queue_id)

    Dart->>An: Animator::AwaitVSync 的 lambda (animator.cc:280)
    An->>An: Animator::BeginFrame(recorder) (animator.cc:62)<br/>frame_scheduled_=false / pending_frame_semaphore_.Signal() (:94)
    An->>Sh: delegate_.OnAnimatorBeginFrame(target, frame_number) (animator.cc:120)
    Sh->>Sh: Shell::OnAnimatorBeginFrame (shell.cc:1312) → Engine::BeginFrame (engine.cc:296)
    Sh->>PC: RuntimeController::BeginFrame (runtime_controller.cc:302) → PlatformConfiguration::BeginFrame (cpp:410)
    PC->>Dart: DartInvoke(_beginFrame, [microseconds, frameNumber]) (cpp:443 → hooks.dart:290)
    Dart->>Dart: PlatformDispatcher._beginFrame (dart:425) → onBeginFrame<br/>→ SchedulerBinding._handleBeginFrame (binding:1171) → handleBeginFrame (binding:1229)
    PC->>Dart: DartInvokeVoid(_drawFrame) (cpp:448) → SchedulerBinding.handleDrawFrame (binding:1341)
    An->>Sh: EndFrame → delegate_.OnAnimatorDraw(pipeline) (animator.cc:155 → shell.cc:1353)

    Note over Ets: 另一条独立通道：LTPO/DVsync 控制，不产生 vsync
    Dart->>Ets: SystemChannels.nativeVsync.invokeMethod('sendVelocity' 或 'checkLTPOSwitchStatus') (system_channels:632 / binding:1344,1354)
    Ets->>Ets: onMethodCall (ets:51) → FlutterNapi.animationVoting / checkLTPOSwitchState (ets:66 / :72)
```

## 3. 分阶段正文

### 阶段 A：vsync 源在哪里——先破除「ArkTS 提供 vsync」的误解

**做什么。** 先把角色分清：

- **vsync 的真正来源**是 NDK：[`vsync_waiter_ohos.cpp:29-30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L29-L30) 直接 `OH_NativeVSync_Create("flutterSyncName", strlen(flutterSyncName))`，把返回的 `OH_NativeVSync*` 存进 `vsync_handle_`（[`vsync_waiter_ohos.h:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L45)）。之后每一帧用 `OH_NativeVSync_RequestFrameWithMultiCallback(handle, &OnVsyncFromOHOS, weak_this)`（`.cpp:114`）**主动拉取**下一帧的回调。这是一个「要了才给」的 pull 模型，不是推送模型，ArkTS 完全不参与。
- **`NativeVsyncChannel`（ets:39，`implements MethodCallHandler`）是「接收方」**——它接收的是 **Dart 发来的 MethodCall**，不是系统 vsync。`onMethodCall`（ets:51）只处理三个方法：`isEnable`（ets:55 → `SetDVsyncSwitch`，ets:58）、`sendVelocity`（ets:61 → `FlutterNapi.animationVoting`，ets:66）、`checkLTPOSwitchStatus`（ets:70 → `checkLTPOSwitchState`，ets:72）。通道名 `flutter/nativevsync`（ets:41）在 Dart 侧就是 `SystemChannels.nativeVsync`（[`system_channels.dart:632`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L632)），调用点只有 [`packages/flutter/lib/src/widgets/binding.dart:1344`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1344)（`sendVelocity`）与 `:1354`（`checkLTPOSwitchStatus`）。整棵树里 **`isEnable` 没有 Dart 调用方**。
- 因此回答「是接收方还是发起方」：**两者都不是（对 vsync 而言）**；它是一条纯控制通道，方向是 Dart → ArkTS → NAPI → C++。真正的 vsync 发起方是 C++ 里的 `AwaitVSync`，交付方是 NDK 回调。

**关键锚点。** `.cpp:29`（`OH_NativeVSync_Create`）、`.cpp:30`（调用参数）、`.h:45`（`vsync_handle_`）、`.cpp:114`（`RequestFrameWithMultiCallback`）、`ets:39`/`ets:51`/`ets:55`/`ets:61`/`ets:70`、`FlutterNapi.ets:1178`（`SetDVsyncSwitch` 包装）、`:1189`（`animationVoting`）、`:1220`（`checkLTPOSwitchState`）、`FlutterEngine.ets:167`（通道构造点）。

**为什么这么设计。** 把 vsync 放在 C++ 直调 NDK，绕开了 ArkTS 的一次跨语言往返：vsync 是每帧（60/90/120Hz）都要跑的热路径，若经过 ets→napi 会引入一次 JS 线程调度，正好落在最不能有抖动的路径上。而 LTPO/DVsync 是低频控制（触摸抬起、动画速度变化、开关查询），走 MethodChannel 完全可以接受。这条分界线就是「热路径直连、冷路径走通道」。

**常见误解。**
1. ❌「`NativeVsyncChannel` 就是 vsync 回调入口，C++ 通过它收 vsync」——错。C++ 侧 `vsync_waiter_ohos.cpp` 一次都没引用该通道；ets 侧也没有任何 `channel.invokeMethod` 回推（该文件内无 invokeMethod 调用）。
2. ❌「鸿蒙的 vsync 来自 `@ohos.graphics.displaySync`」——本树中 `displaySync` 只出现在 `display.getDefaultDisplaySync()`（取显示属性，如 `FlutterView.ets:381`），与帧时钟无关；`@ohos.graphics.displaySync` 模块零引用。**系统侧 vsync 产生机制不在本树，unverifiable**。
3. ❌「`isEnable` 会真的切 DVsync」——当下不会：`nativeSetDVsyncSwitch`（napi:2946）取到 waiter 后只 `LOGD("EnableDVsync")`（:2986），**没有调用** `VsyncWaiterOHOS::SetDvsyncSwitch`（`.cpp:183`）。全树 `SetDvsyncSwitch` 只在单测里被调用。这是一处「通道通了但末端未接线」的现状。

### 阶段 B：VsyncWaiterOHOS 与基类契约

**做什么。** `VsyncWaiterOHOS`（[`vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20)）是 `final : public VsyncWaiter`，只重写 `AwaitVSync()`（`.h:32`）。基类 `VsyncWaiter`（[`shell/common/vsync_waiter.h:24`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.h#L24)）把派生类列为 friend（`:43` `friend class VsyncWaiterOHOS;`），这正是 `OnVsyncFromOHOS` → `ConsumePendingCallback` 能在 static 上下文里调 `FireCallback` 的编译期前提（`FireCallback` 是 `protected`，`:74/:78`）。

调用链上的三段语义必须分开记：

1. `Animator::AwaitVSync`（[`animator.cc:277`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L277)）调 `waiter_->AsyncWaitForVsync(cb)`（`:279`）。
2. `VsyncWaiter::AsyncWaitForVsync`（[`vsync_waiter.cc:27`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L27)）做**去重**：若 `callback_` 已有值，说明本帧已请求过，直接返回（`:36-42`，打点 `MultipleCallsToVsyncInFrameInterval`）；否则存下 `callback_` 并调 `AwaitVSync()`（`:50`）。同理 `ScheduleSecondaryCallback`（`:53`）在同一帧内只登记一次。
3. `VsyncWaiterOHOS::AwaitVSync`（`.cpp:99`）才真正碰硬件。

`AwaitVSync` 内部还有两个细节：

- `VSyncVotingFrameRate()`（`.cpp:106` → `:212`）把投票动作**丢到 IO runner**（`:215-216` `RunNowOrPostTask(task_runners_.GetIOTaskRunner(), ...)`），不在 UI 线程做。这是为了不要把 `SetExpectedFrameRateRange` 的 dlopen/dlsym 或日志拖进帧路径。
- 请求本身也被包一层 `RunNowOrPostTask(task_runners_.GetUITaskRunner(), ...)`（`:111-112`）。在**合并线程**下（OHOS 默认），`GetUITaskRunner()` 与当前线程是同一个，`RunNowOrPostTask` 会**就地执行**（`task_runner.cc:59-61` 的 `RunsTasksOnCurrentThread()` 判定），于是 `RequestFrameWithMultiCallback` 直接在平台线程上同步发出。

**vsync_handle_ 从哪来。** 只来自构造函数 `.cpp:29`。没有第二处赋值，析构时 `.cpp:49` `OH_NativeVSync_Destroy(vsync_handle_)` 且置 nullptr（`:50`）。单测 `ConstructorCreatesValidHandle`（[`vsync_waiter_ohos_unittests.cpp:94`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L94)）断言的正是这条契约。

**为空时为什么直接报错返回。** `.cpp:101-104`：`LOGE("AwaitVSync vsync_handle_ is nullptr"); return;`。理由有三层：

1. 此时已无处可挂 `RequestFrameWithMultiCallback`，继续往下走只能空指针崩；
2. 这里**不能**用 `FML_CHECK` 兜底——OHOS 上 `FML_CHECK` 走 `LogMessage` 的 `severity_ >= kLogFatal` 分支，`KillProcess()` 在 `FML_OS_OHOS` 下只打 `HILOG_ERROR("FML KILL PROCESS")` 而不 `abort()`（[`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)），所以「CHECK 失败即崩」的前提在鸿蒙根本不成立；
3. 于是它退化为**日志级**错误。代价很实在：`AsyncWaitForVsync` 已经把 `callback_` 存下、`Animator::RequestFrame` 已经 `TryWait` 掉 `pending_frame_semaphore_`（[`animator.cc:253`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L253)），而 `Signal()` 只在 `BeginFrame`（`:94`）里发生。vsync 不来 → `BeginFrame` 不跑 → 信号量不还 → 之后所有 `RequestFrame` 全部早退。表现是「不崩、不重绘」。**这是排障时第一优先要看的日志**（`AwaitVSync vsync_handle_ is nullptr` / `OH_NativeVSync_Create returned null`，`.cpp:32`）。

**常见误解。** ❌「`AwaitVSync` 会阻塞到 vsync」——不会。基类注释明确要求「should not block the current thread」（[`vsync_waiter.h:60`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.h#L60)），OHOS 实现只做一次登记就返回。

### 阶段 C：OnVsyncFromOHOS——三时间戳、4ms 补偿、thread_local 的 QoS

**做什么。** `.cpp:122` 的 static 回调是整条流程的信息密度最高处：

1. **`data == nullptr` 检查**（`:123-126`）。`data` 是 `AwaitVSync` 里 `new` 出来的 `std::weak_ptr<VsyncWaiter>*`（`:108`），由 `RunNowOrPostTask` 的 lambda 捕获后原样传给 NDK（`:115`）。它会为空的现实路径是：NDK 在某种失败/取消语义下回调了但丢了 userdata，或跨版本 ABI 不匹配。这里只 `FML_LOG(ERROR)` 后 `return`，**不 delete**（因为无法确认指针有效性）。单测 `OnVsyncFromOHOSNullDataNoCrash`（unittests:226）在 `kLogInfo` 与 `kLogFatal` 两种日志级别下都只断言「不崩」——契约就是「静默丢弃」。
2. **`firstCall` 的 QoS 提升**（`:127-132`）。每个线程第一次进这个回调时执行 `OH_QoS_SetThreadQoS(QoS_Level::QOS_USER_INTERACTIVE)`（`:128`），然后把 `firstCall` 置 false（`:131`）。
3. **时间戳换算**：`frame_time = TimePoint::FromEpochDelta(TimeDelta::FromNanoseconds(timestamp))`（`:133-135`）。`timestamp` 是 `long long`，与 `fml::TimePoint` 的纳秒 tick 同一口径（[`time_point.h:43`](../../../flutter_ohos/engine/src/flutter/fml/time/time_point.h#L43) 的 `FromEpochDelta`）。
4. **周期现取**：`GetVsyncPeriod()`（`:143` → `:90`）内部 `OH_NativeVSync_GetPeriod`（`:93`）。取不到（handle 空）时返回 0。
5. **三时间戳**（`:154-156`）：
   - `target_time = frame_time + vsync_period`（`:154`）——下一帧的呈现目标；
   - `dart_frame_deadline = frame_time + dart_frame_deadline_period`（`:155-156`），其中 `dart_frame_deadline_period` 在 `:144` 被赋成**未加补偿**的 `vsync_period`；
   - **frame cache 只抬 target、不抬 deadline**：若 `*enable_frame_cache_` 为真，`vsync_period += OPTIMAL_FRAME_LATENCY`（`:149-151`，4ms，常量定义在 `:22`），但 `target_time` 用的是加过补偿的局部变量，deadline 用的是提前保存的 `dart_frame_deadline_period`。两条 trace 也分开打（`:160` 的 `OHOSVsync/timestamp-period`、`:161-164` 的 `OHOSVsync/deadline`）。
6. **交付**：`ConsumePendingCallback(weak_this, frame_time, target_time, dart_frame_deadline)`（`:165` → `:169-181`）。它 `lock()` 弱引用（`:174`）、`delete weak_this`（`:175`，**唯一释放点**，与 `:108` 的 `new` 配对）、`shared_this` 有效时调 `FireCallback`（`:178-179`）。

**为什么 deadline 与 target 要分开。** `dart_frame_deadline` 的下游用途是 `Animator::EndFrame` 里的 GC 空闲判定：`dart_frame_deadline_ = recorder->GetDartFrameDeadline()`（[`animator.cc:117-118`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L117-L118)），延迟任务里 `if (now > self->dart_frame_deadline_)` 才允许报 idle（[`animator.cc:177`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L177)）。如果把 4ms 补偿也算进 deadline，VM 会以为还有富余时间而晚进入 GC，反而在下一帧抢 CPU。所以「补偿只影响呈现节奏（target），不影响 Dart 侧的时间预算（deadline）」是刻意的。单测把这条钉死了：`OnVsyncFromOHOSEndToEndDartFrameDeadline`（unittests:250）断言 cache 关时 `deadline == target`；`OnVsyncFromOHOSFrameCacheOffsetsTargetNotDeadline`（unittests:303）断言 cache 开时 `deadline < target`。

**thread_local 意味着什么（本流程最精妙处）。** `thread_local static bool firstCall = true;`（`.h:30` / `.cpp:24`）不是「每个 VsyncWaiterOHOS 实例一次」，也不是「每个进程一次」，而是**每个线程一次**，且因为它是类的静态 thread_local，**同一线程上所有 VsyncWaiterOHOS 实例共享同一个标志**。三层后果：

1. **它只能在「真正跑回调的那个线程」上生效。** 回调跑在哪，取决于谁调了 `RequestFrameWithMultiCallback`：`AwaitVSync` 把它包进 `GetUITaskRunner()`（`.cpp:112`）。于是：
   - **合并线程（OHOS 默认）**：`ui_runner == platform_runner`（[`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225)），`RunNowOrPostTask` 就地执行，回调落在 **ArkTS 平台主线程**上。`firstCall` 就是「主线程的一次性初始化」。
   - **不合并**：回调落在 `thread_host->ui_thread` 上，而该线程在创建时已经由 `kDisplay` 优先级拿到同一个 `QOS_USER_INTERACTIVE`（[`ohos_shell_holder.cpp:44`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L44)，`ui_config` 见 `:169-172`）。此时 `firstCall` 分支是**冗余的**。
2. **合并线程下它恰好补上了一个空洞。** 合并时 `mask` 只含 `kRaster|kIo`（[`ohos_shell_holder.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L161)，条件分支 `:162-165` 不成立时不含 `kUi`），`ThreadHost` 因此**根本不创建 ui 线程**（[`thread_host.cc:86`](../../../flutter_ohos/engine/src/flutter/shell/common/thread_host.cc#L86) 的 `isThreadNeeded` 为假）。所以 `host_config.ui_config`（`:169`）那份 `kDisplay` QoS 设置**永远没有线程可施加**；平台线程是 ArkTS 建好后交进来的（`MessageLoop::EnsureInitializedForCurrentThread(platform_loop)`，`:216`），从未经过 `OHOSPlatformThreadConfigSetter`。**合并配置下，平台/UI 线程唯一一次 `QOS_USER_INTERACTIVE` 提升，就是 `OnVsyncFromOHOS` 的 `firstCall` 分支。** 这解释了为什么这段代码在一个「看起来只是优化」的位置上如此关键。（这是从代码结构推出的必然结果；是否为设计意图，见 open_questions。）
3. **多引擎会互相「吃掉」这次提升。** `firstCall` 是线程级共享，`FlutterEngineGroup` 的多个引擎共用同一条 ArkTS 主线程时，只有第一个真正出帧的引擎会打 QoS，后续引擎全部命中 `firstCall == false` 而跳过。单测 `OnVsyncFromOHOSFirstCallSetsQos`（unittests:362）只验证了「单实例首次 → 置 false」，没有覆盖多实例场景。

**常见误解。**
1. ❌「`thread_local` 是防止多线程竞争的数据竞争修复」——它确实免了锁，但真正的语义是**线程级一次性副作用**（QoS），不是状态保护；`firstCall` 置 false 后永不回滚。
2. ❌「frame cache 会把整帧延后 4ms，降低延迟」——恰恰相反，它是**用一帧延迟换平滑**：`enable_frame_cache_` 默认 `true`（[`platform_view_ohos.h:233`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L233)），ets 侧 `frameCache` 默认也是 `true`（`FlutterView.ets:350`），可在 `:1458` 改。注释写得很清楚（`.cpp:145-148`）。
3. ❌「`OnVsyncFromOHOS` 在 UI 线程被调用所以可以直接动 UI 状态」——它跑在**请求 vsync 的那个线程**上，合并时是平台线程、不合并时是 ui 线程；代码本身对线程没有任何断言，所有跨线程语义都压在 `FireCallback` 内部的 `PostTask` 上。

### 阶段 D：刷新率感知——period 怎么变成 60/90/120

**做什么。** 两条独立路径：

1. **硬件→Flutter（每帧刷新）**：`GetVsyncPeriod`（`.cpp:90`）取到纳秒 period 后立刻 `UpdateDisplayRefreshRate(period)`（`:94`）。后者（`:53`）：
   - `period == 0` 直接返回（`:54`），不污染状态；
   - `refresh_rate = 1000000000 / period`（`:55`，**整数除法**，故 16666667ns → 59，而非 60）；
   - `atomic_load(&PlatformViewOHOSNapi::all_refresh_rates)`（`:56`），为空则放弃（`:57-59`）；
   - 用 `upper_bound(refresh_rate)`（`:60`）找上界，`prev` 找下界（`:61-62`），边界外取集合极值（`:64-71`）；
   - **中点吸附**：`refresh_rate >= (small_rate + big_rate) / 2` 取大的，否则取小的（`:72-76`）；
   - 与旧值不同才更新并打 `ChangeRefreshRate` trace（`:78-86`）。
2. **ArkTS→Flutter（显示变化时）**：`FlutterView` 订阅 `display.on("change", ...)`（`FlutterView.ets:707`），回调里 `updateRefreshRate(displayInfo.refreshRate)`（`:626`），引擎附着时也补一次（`:948`）。ets 包装 `FlutterNapi.updateRefreshRate`（`FlutterNapi.ets:86`）→ `flutter.nativeUpdateRefreshRate` → `nativeUpdateRefreshRate`（napi:1186），后者直接写 `display_refresh_rate = refreshRate`（`:1208`）并把新档位塞进 `all_refresh_rates`（`:1209-1213`）。

**静态初值。** `display_refresh_rate = 60`（napi:45）、`all_refresh_rates = {60}`（`:47`）。所以**首帧之前只有 60 这一档**，`UpdateDisplayRefreshRate` 会把任何 period 都吸附到 60，直到 ets 通过 `nativeUpdateRefreshRate` 把 90/120 加进集合。这个顺序依赖很重要：`FlutterView.ets:948` 的 `updateRefreshRate` 在 attach 时执行，而 `PlatformViewOhos::CreateVSyncWaiter` 早在 Shell 创建时就跑完了——**集合是先有 {60}、后被 ets 补齐的**。

**上报给 Flutter 框架的一侧。** `OHOSDisplay`（[`ohos_shell_holder.cpp:449`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L449) 构造，`Launch` 里 `OnDisplayUpdates`，`:452`）的 `GetRefreshRate()` 直接读 `napi_facade_->display_refresh_rate`（[`ohos_display.cpp:20-21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.cpp#L20-L21)），`Shell::OnDisplayUpdates`（[`shell.cc:2315`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L2315)）把它转成 `DisplayData` 推给 UI 线程的 `Engine::SetDisplays`（[`engine.cc:679`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L679)）——注意 `Engine::SetDisplays` 结尾还会 `ScheduleFrame()`（`:680`），于是**刷新率变化本身就会触发一帧**。

**为什么这么设计。** `all_refresh_rates` 是**离散档位集合**而不是连续值：LTPO 屏的实际档位有限（60/90/120/…），把 system 报的小数 rate 吸附到设备真实支持的档位，才能让后续投票下发的 `expected` 落在可命中的值上。中点判定（`:72`）则是给「正好卡在两档之间」一个确定答案，避免抖动。

**常见误解。**
1. ❌「`1e9/period` 就是精确刷新率」——整数除法 + 再吸附，得到的是**档位**，不是测量值。
2. ❌「`display_refresh_rate` 只有一个写者」——两个写者（napi:1208 与 `.cpp:85`），且都没有加锁（见 open_questions）。
3. ❌「`GetVsyncPeriod` 保证非零」——handle 为空时返回 0（`.cpp:91-96` 的 `period` 初值），`target_time` 于是等于 `frame_time`。单测只断言 `>= 0`（unittests:199）。

### 阶段 E：OhosVsyncVotingMgr——「投票」到底在投什么

**做什么。** `OhosVsyncVotingMgr`（[`ohos_vsync_voting_mgr.h:59`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L59)）是**进程级单例**（`GetInstance`，`:69`；`ResetInstance` 供单测用），负责把「本帧该跑多少 Hz」的意图下发给显示子系统。所谓**投票**是：多个**帧率诉求来源**各自写一个期望值，再由固定优先级合成一个结果。

- **四类票源**（对应 4 个 setter）：
  - 触摸：`VoteTouchValue`（`.h:97` / `.cpp:196`），DOWN→120、UP→120 并记时间戳、UP_3_SEC_AFTER→超时后清零；
  - 动画：`VoteAnimationValue`（`.h:93` / `.cpp:162`），只有 `AN_TYPE_TRANSLATE` 真正生效（`.cpp:188-193`，SCALE/ROTATION 是空分支），按速度查内置映射表 `kDefaultTranslateFramesConfig`（`.cpp:72-79`：≥500→90、60~500→120、35~60→90、10~35→72、0~10→60）；
  - 视频：`VoteVideoValue`（`.h:99` / `.cpp:233`），按 `frame_count/second` 分到 30 或 60（`:246-252`）；
  - PlatformView：`SetPlatformViewExist`（`.h:111` / `.cpp:698`），由外部纹理侧置位（[`ohos_external_texture.cpp:237`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L237)），**一次性**——被 `VoteFinalFrameRateByPriority` 读取后立刻清零（`.cpp:332-333`）。
- **合成**：`VoteFinalFrameRateByPriority`（`.cpp:302`）是一条 `do{...}while(0)` 优先级链：触摸按下（:305-310）> 无触摸投票→60（:314-319）> UP 后 100ms 内→120（:321-327）> PlatformView→120（:331-337）> 动画→动画票（:339-344）。**短路**，先命中先返回。
- **降档阻尼**：`DelayFrameRateDropForStability`（`.cpp:353`）。升档立即生效并重置计数（`:362-366`）；降档则要等 `HIGH_FPS_MAINTAINED_TIMES = 4` 次 vsync（`.cpp:55`），且期间记录「历史最高期望值」，到期才真正降（`:371-386`）。这是为了避免动画结束时帧率瞬间掉档造成的可感知卡顿。
- **下发**：`VoteExpectedRateRange` 的前置判断 `VotingExpectedRateRange`（`.cpp:389`）——若结果与 `local_framerate_` 相同、且结果等于 `display_refresh_rate` 或为 0，则返回 `RET_FAILED`（`:392-397`）**不下发**（省一次系统调用）；否则组 `{min:30, max:120, expected:结果}`（`:400-402`），结果为 0 时组 `{0,0,0}` 表示「交还系统管理」（`:403-409`）。真正调系统函数在 `VotingByNativeVsync`（`.cpp:415`）：`func_SetExpectedFrameRateRange_symbol_handle_(handle, &range)`（`:445`），该符号由构造函数 `dlopen("libnative_vsync.so")` + `dlsym("OH_NativeVSync_SetExpectedFrameRateRange")` 得到（`.cpp:82`、`:145-153`）。
- **两个入口的差别**：`VotingByNativeVsync(handle)` 只针对**传入的这一个** handle，由 `AwaitVSync` 每帧经 IO runner 调用（`.cpp:220`）；`VotingBySelf()`（`.cpp:453`）遍历 `native_vsync_map_` 里**所有** Attach 过的 handle（`:486-508`），用于触摸/动画这类「瞬时事件要立刻生效、不必等下一次 vsync」的场景。

**公开方法清单**（`ohos_vsync_voting_mgr.h`，全部已核实）：

| 方法 | 行 | 作用 |
|---|---|---|
| `GetInstance` | `:69` | 单例（每次取都加锁，为 `ResetInstance` 服务） |
| `ResetInstance` | — | 销毁单例供单测重建 |
| `VoteAnimationValue` | `:93` | 动画速度投票（仅 TRANSLATE 生效） |
| `VoteTouchValue` | `:97` | 触摸 DOWN/UP/UP+3s 投票 |
| `VoteVideoValue` | `:99` | 视频帧率投票 |
| `AttachNativeVsync` | `:101` | 登记 handle（key 为字符串） |
| `DetachNativeVsync` | `:103` | 注销 handle |
| `VotingByNativeVsync` | `:105` | 对单个 handle 下发期望帧率 |
| `ParseFramesCfg` | `:107` | 读 `framesconfig.json`（可选逃生口），定 LTPO 开关 |
| `SetAssetProvider` | `:109` | 注入 asset provider 以读配置 |
| `SetPlatformViewExist` | `:111` | PlatformView 存在→投 120 |
| `CheckVotingSwitchState` | `:113` | 返回 `LTPO_SWITCH_ON/OFF/NOT_INIT` |

**「多引擎/多窗口争抢」到底有没有。** 需要纠正一个常见叙事：这张表**不是**「多引擎争抢同一个 vsync」的仲裁器；它是「**多个票源**合成一个期望帧率」的聚合器。多引擎只体现在 `AttachNativeVsync` 的 `map<string, OH_NativeVSync*>`（`.h:157`）：`VotingBySelf` 会对所有登记过的 handle 逐一压同一个 range，从而实现「多窗口同步换挡」。而 `VotingByNativeVsync` 只作用于调用者自己那条 handle。**但 key 是硬编码 `"VsyncWaiterOHOS"`（`.cpp:37`）且用 `map::insert`（`:291`）**——多引擎下第二条 handle 进不了表（insert 不覆盖），任一引擎析构还会把共享条目删掉。这是本流程最值得上报的疑点（见 open_questions）。

**为什么这么设计。** 帧率不是 Flutter 单方面能定的：系统要综合触摸、视频、动效、以及「别让屏幕频繁换挡」的稳定性诉求。把这个决策放在 embedder 侧（而不是 Dart 侧），是因为只有 embedder 拿得到触摸原始时间戳（[`ohos_touch_processor.cpp:690/698/715`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L690)）与外部纹理的生产节奏。`OH_NativeVSync_SetExpectedFrameRateRange` 用 `dlsym` 延迟绑定，则是为了在低 API 版本设备上不至于因缺符号而加载失败——构造函数里 dlsym 失败会 `dlclose` 并把指针清空（`.cpp:148-153`），后续所有调用因 `func_..._ == nullptr` 直接返回（`:417-419`、`:454-457`）。

**常见误解。**
1. ❌「投票是多引擎抢占」——是票源聚合，见上。
2. ❌「LTPO 默认关闭」——默认**开**：`ParseFramesCfg` 先置 `LTPO_SWITCH_ON`（`.cpp:578`）并用内置映射表，`framesconfig.json` 只是「可选逃生口」（`:575-577` 注释）；只有 `dlopen` 失败才置 OFF（`:560-563`）。
3. ❌「投票一定生效」——有两层闸：**投票入口**（`VoteAnimationValue` / `VoteTouchValue` / `VoteVideoValue`）只查「`lib_native_vsync_handle_` 非空 + `switch_status_ == LTPO_SWITCH_ON`」两道（[`ohos_vsync_voting_mgr.cpp:165-168`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L165-L168)）；**下发入口**（`VotingByNativeVsync` / `VotingBySelf`）查三道，多一道 `func_SetExpectedFrameRateRange_symbol_handle_` 非空（`:416-419` / `:454-457`）。低于 API 14 或 dlsym 失败时，投票会被记下但永远发不出去。
4. ❌「视频投票参与合成」——`video_voting_` 只被写（`:249/:251`）、从未被读；优先级链里没有它。

### 阶段 F：从 FireCallback 到 handleBeginFrame——帧是怎么真正开始的

**做什么。** vsync 回调把三个时间戳交给基类后，剩下全是「跨线程 + 跨语言」的固定套路：

1. `VsyncWaiter::FireCallback(frame_start, frame_target, dart_deadline, pause_secondary_tasks=true)`（[`vsync_waiter.cc:94`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L94)；三参重载 `:87` 转调并把 `dart_frame_deadline` 取成 `frame_target`）。它先 `FML_DCHECK(Now() >= frame_start_time)`（`:98`）——**注意 OHOS 的 `frame_time` 是直接从 NDK timestamp 来的，没有 Android 那样的 `if (frame_time > now) frame_time = now;` 钳位**（对比 [`vsync_waiter_android.cc:66-67`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L66-L67)），时序异常时只会在 debug 下撞 DCHECK。
2. 取走 `callback_` 与全部 `secondary_callbacks_`（`:100-110`）；两者都空则打 `MismatchedFrameCallback` 并返回（`:112-118`）——这是「实现方多回调了一次」的防御。
3. `PauseDartEventLoopTasks()`（`:123` → `:162`）：把 UI 队列的 **secondary source**（`TaskSourceGrade::kDartEventLoop`，[`task_source_grade.h:21`](../../../flutter_ohos/engine/src/flutter/fml/task_source_grade.h#L21)）暂停，`secondary_pause_requests_++`（[`task_source.cc:94-96`](../../../flutter_ohos/engine/src/flutter/fml/task_source.cc#L94-L96)）。效果是 `TaskSource::Top()` 在暂停期间只从 primary 队列取（[`task_source.cc:70-74`](../../../flutter_ohos/engine/src/flutter/fml/task_source.cc#L70-L74)），**让帧任务优先于 Dart 事件循环任务**。
4. `PostTask(UI runner)`（`:138`）：在任务体内 `RecordVsync(frame_start, frame_target, dart_deadline)`（`:147-148`，实现在 [`frame_timings.cc:142`](../../../flutter_ohos/engine/src/flutter/flow/frame_timings.cc#L142)，要求 recorder 处于 `kUninitialized`，否则返回 FailedPrecondition）→ 调 `callback(std::move(recorder))`（`:149`）→ `ResumeDartEventLoopTasks`（`:151-153`）。
5. 该 `callback` 就是 `Animator::AwaitVSync` 里那个 lambda（[`animator.cc:280-290`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L280-L290)）：`CanReuseLastLayerTrees()` 为真走 `DrawLastLayerTrees`，否则 `BeginFrame(recorder)` 紧跟 `EndFrame()`（`:286-287`）。
6. `Animator::BeginFrame`（[`animator.cc:62`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L62)）：清 `layer_trees_tasks_`、`frame_request_number_++`、`RecordBuildStart`、`frame_scheduled_=false`（`:92`）、`pending_frame_semaphore_.Signal()`（`:94`，**归还 RequestFrame 借走的那张票**）、必要时 `Produce()` 拿 pipeline continuation（`:96-100`），拿不到就 `RequestFrame()` 重排（`:102-108`）。拿到后 `delegate_.OnAnimatorBeginFrame(frame_target_time, frame_number)`（`:120`）。
7. `Shell::OnAnimatorBeginFrame`（[`shell.cc:1312`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1312)）记录 `latest_frame_target_time_` 后转 `engine_->BeginFrame`（`:1323`）；`Engine::BeginFrame`（[`engine.cc:296`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L296)）转 `RuntimeController::BeginFrame`（[`runtime_controller.cc:302`](../../../flutter_ohos/engine/src/flutter/runtime/runtime_controller.cc#L302)）→ `PlatformConfiguration::BeginFrame`（[`platform_configuration.cc:410`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L410)）。
8. `PlatformConfiguration::BeginFrame` 做**单调性钳位**（`:428-436`，报 `Reported frame time is older than the last one; clamping`）后 `DartInvoke(_beginFrame, {microseconds, frame_number})`（`:439-443`）→ [`hooks.dart:290`](../../../flutter_ohos/engine/src/flutter/lib/ui/hooks.dart#L290) 的 `_beginFrame` → `PlatformDispatcher._beginFrame`（[`platform_dispatcher.dart:425`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L425)）→ `onBeginFrame` → `SchedulerBinding._handleBeginFrame`（[`binding.dart:1171`](../../../flutter_ohos/packages/flutter/lib/src/scheduler/binding.dart#L1171)）→ `handleBeginFrame`（`:1229`）。**紧接着同一个函数里** `DartInvokeVoid(_drawFrame)`（`:448`）→ `SchedulerBinding.handleDrawFrame`（[`binding.dart:1341`](../../../flutter_ohos/packages/flutter/lib/src/scheduler/binding.dart#L1341)）。也就是说 **beginFrame 与 drawFrame 是同一次 native 调用里的两段 Dart 调用**，中间只 `FlushMicrotasksNow()`（`:446`）。
9. 绘制侧出口是 `Animator::EndFrame` 的 `delegate_.OnAnimatorDraw(pipeline)`（[`animator.cc:155`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L155)）→ `Shell::OnAnimatorDraw`（[`shell.cc:1353`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1353)）→ 投递到 raster runner 执行 `rasterizer->Draw(pipeline)`。**surface 提交细节属 FLOW-06**。

**为什么这么设计。** 这三件事都有明确目的：① `PauseDartEventLoopTasks` 保证「帧优先于用户 Dart 任务」，否则一个繁忙的 microtask 队列会把帧挤到下一个 vsync；② `pending_frame_semaphore_`（[`animator.cc:44`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L44) 初值 1，`:253` `TryWait`，`:94` `Signal`）保证「同一时刻只有一次 vsync 请求在飞」，把 `RequestFrame` 的多次调用折叠成一次；③ `RecordVsync` 的状态机（[`frame_timings.cc:169-183`](../../../flutter_ohos/engine/src/flutter/flow/frame_timings.cc#L169-L183)）保证一帧的四个阶段（vsync/build_start/build_end/raster_start）严格有序，供 `FrameTimings` 上报。

**常见误解。**
1. ❌「`Animator::BeginFrame` 里会等 raster」——不等，它只 `Produce()` 一个 continuation，pipeline 满就重新 `RequestFrame` 下一帧（[`animator.cc:110-113`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L110-L113)，打点 `PipelineFull`）。
2. ❌「OHOS 的 vsync 时间戳会被钳到 `now`」——只有 Android 这么做（[`vsync_waiter_android.cc:66-67`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L66-L67)）；OHOS 把 NDK timestamp 原样当 `frame_start_time`，钳位责任下移到了 Dart 侧（[`platform_configuration.cc:428-436`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L428-L436)）。
3. ❌「`FireCallback` 的 4 参重载只在 OHOS 用」——基类自己就用（`:90` 三参→四参转调，`dart_frame_deadline` 取 `frame_target`），Android 走的就是这条（[`vsync_waiter_android.cc:110`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L110) 只传两个时间）。

### 阶段 G：首帧为什么特殊

**做什么。** 首帧的「特殊」不在 vsync 回调里（回调逻辑完全相同），而在**谁先要这一帧**：

1. **正常路径**：`PlatformView::NotifyCreated()`（[`platform_view.cc:61`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L61)）→ `delegate_.OnPlatformViewCreated(surface)`（`:81`）→ `Shell::OnPlatformViewCreated`（[`shell.cc:910`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L910)）。后者在 raster 任务里 `waiting_for_first_frame.store(true)`（`:951`），并在 ui_task 里 `engine->ScheduleFrame()`（`:954-956`）。**注意 `waiting_for_first_frame_` 初值就是 `true`**（[`shell.h:493`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.h#L493)），这里是在给「已就绪、尚未出图」重新上膛。
2. **OHOS 侧的分叉**：[`platform_view_ohos.cpp:190-199`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L190-L199)。非 preload → `PlatformView::NotifyCreated()`（`:192`）；preload 且 surface 需要新帧 → `PlatformView::ScheduleFrame()`（`:194`，[`platform_view.cc:88`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L88) → `delegate_.OnPlatformViewScheduleFrame()` → `Shell::OnPlatformViewScheduleFrame`，[`shell.cc:1068`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1068)，同样投 `engine->ScheduleFrame()`）；preload 且不需要 → 直接 `FireFirstFrameCallback()`（`:198`）。
3. **首帧通知**：`InstallFirstFrameCallback`（[`platform_view_ohos.cpp:587`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L587)）用 `SetNextFrameCallback` 注册，回调里回到平台线程再 `FireFirstFrameCallback`（`:604`）→ `napi_facade_->FlutterViewOnFirstFrame(is_preload)`（napi:394）→ ets `onFirstFrame`（`FlutterView.ets:987`/`:990`）。
4. **`Shell::WaitForFirstFrame`（[`shell.cc:2242`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L2242)）在 OHOS 上是死代码**：全树唯一的生产调用方是 iOS（[`FlutterEngine.mm:1395/1413`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1395)）。因此 `Shell::OnAnimatorDraw` 里 `waiting_for_first_frame_.load()` 的清除分支（[`shell.cc:1367-1372`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1367-L1372)，含 `OHOS_LOGI("first-frame wait cleared")`）在 OHOS 上**没有人等**，只有日志价值。OHOS 的首帧是「fire-and-forget + napi 回调」。

**为什么首帧要单独设计。** 三个原因：① 首帧之前没有 surface（`ohos_surface_` 为空时 `NotifyCreate` 直接报错返回，`platform_view_ohos.cpp` 的 else 分支），需要 preload 这条旁路先出一帧；② 首帧成本极高（编译 shader、建字体缓存、解析图片），不能与稳定态用同一套背压假设；③ `Shell::WaitForFirstFrame` 是给「embedder 想阻塞到首帧」的场景准备的，而 OHOS 选择不阻塞平台线程——这与合并线程的取向一致（平台线程就是 UI 线程，堵住它等于堵住一切）。

**常见误解。**
1. ❌「首帧会跳过 vsync 直接画」——不会。`ScheduleFrame` → `Animator::RequestFrame` 之后照样要等 `OnVsyncFromOHOS`。首帧**特殊在触发者**（创建/附着事件），不在时钟。
2. ❌「`firstCall` 就是首帧标记」——不是。`firstCall` 是**线程**级一次性标志（阶段 C），与「应用的首帧」只是恰好时间上接近；`waiting_for_first_frame_` 才是首帧标志（[`shell.h:493`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.h#L493)）。
3. ❌「OHOS 会用 `WaitForFirstFrame` 等首帧」——不会，见上。

### 阶段 H：从测试反推契约（vsync_waiter_ohos_unittests.cpp，27 个 TEST_F）

测试文件用 `#define private public`（unittests:9-10）直接摸私有成员，桩在 `test_stubs/ace_graphic_ndk_stub.cc`（`__wrap_OH_NativeVSync_GetPeriod` 恒返 16666667，`__wrap_OH_NativeVSync_RequestFrameWithMultiCallback` 由 `g_stub_vsync_request_fail` 控制返回值，见 `:157-173`）。可提炼的契约：

1. **构造必得非空 handle**：`ConstructorCreatesValidHandle`（:94）；析构后单例仍在且可再取（`DestructorDetachesFromVotingMgr`，:98）。
2. **档位吸附是「最近档 + 中点归上 + 边界截断」**：`ExactMatch`(:117)/`ClosestLow`(:125)/`ClosestHigh`(:133)/`BelowMin`(:141)/`AboveMax`(:149)/`MidpointBoundary`(:173，{60,120} 下 90 → 120，证明 `>=` 取大)。
3. **period 0 是 no-op**：`PeriodZero`(:157)——旧值 30 保持不变。
4. **集合为空时不改状态**：`NullRates`(:108)——setter 不落值。
5. **值未变不重复写**：`NoChangeWhenSame`(:165)。
6. **handle 空时 `AwaitVSync` 静默返回**：`AwaitVSyncNullHandleReturnsEarly`(:355)——只断言「不崩」，即契约是「无副作用、无异常」。
7. **请求失败只打日志**：`AwaitVSyncRequestFrameFailureLogs`(:237)——`g_stub_vsync_request_fail = 1` 时同样不崩，且在 `kLogInfo`/`kLogFatal` 下都一样。
8. **`data` 空只丢弃**：`OnVsyncFromOHOSNullDataNoCrash`(:226)。
9. **弱引用过期不崩**：`ConsumePendingCallbackExpiredWeakPtrNoCrash`(:213)——传入空 `weak_ptr`，`lock()` 失败即止（对应 `.cpp:174-177`）。
10. **`firstCall` 一次性**：`OnVsyncFromOHOSFirstCallSetsQos`(:362)——首次后必为 false。
11. **frame cache 只改 target**：`FrameCacheOffsetsTargetNotDeadline`(:303) 断言 `deadline < target`；`NoCacheKeepsDeadlineEqualToTarget`(:371) 断言相等。
12. **DVsync 开关按 API 版本闸门**：`LowApiVersion`(:183) 与 `LowApiVersionLoudInfo`(:192) 断言 api 10 时 `handle_`/`nativeDvsyncFunc_` 都留空；`ApiVersionZeroQueriesSdk`(:395) 断言 apiversion 为 0 时会去查 `OH_GetSdkApiVersion`；`WithApi14LoadsLibrary`(:411) 与 `DlsymFailureReleasesHandle`(:426) 覆盖 dlopen/dlsym 成败两条路。

**这组测试没覆盖的**（=本流程的盲区，已进 open_questions）：多实例共享 `firstCall`、合并线程下的线程归属、`display_refresh_rate` 双写竞争、vsync 长期不来时的信号量死锁、`AttachNativeVsync` 同 key 冲突。`ohos_vsync_voting_mgr_unittests.cpp` 另有 44 个 TEST_F，覆盖优先级链（:219）、降档阻尼（:156/:407/:415/:424）、开关闸门（:319）、range 组装（:181/:191）与 handle 表（:147/:391/:396）。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `VsyncWaiterOHOS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20) | cpp | 入口：`final : public VsyncWaiter` |
| 2 | `firstCall` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L30) | cpp | `thread_local static bool`，线程级一次性 |
| 3 | `GetVsyncPeriod` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L25) | cpp | 唯一对外暴露的周期查询 |
| 4 | `vsync_handle_` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L45) | cpp | `OH_NativeVSync*`，只由构造函数赋值 |
| 5 | `firstCall` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:24`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L24) | cpp | 定义处，初值 `true` |
| 6 | `OH_NativeVSync_Create` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L30) | cpp | vsync 句柄的真实来源（NDK） |
| 7 | `AttachNativeVsync` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L37) | cpp | key 硬编码 `"VsyncWaiterOHOS"` |
| 8 | `UpdateDisplayRefreshRate` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:53`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L53) | cpp | period→rate，最近档吸附 |
| 9 | `all_refresh_rates` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:56`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L56) | cpp | `atomic_load` 读档位集合 |
| 10 | `display_refresh_rate` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:85`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L85) | cpp | 无锁写静态全局（与 napi 双写） |
| 11 | `GetVsyncPeriod` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:90`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L90) | cpp | 实取周期，handle 空则返回 0 |
| 12 | `OH_NativeVSync_GetPeriod` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:93`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L93) | cpp | NDK 调用点 |
| 13 | `AwaitVSync` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L99) | cpp | 请求下一帧的唯一入口 |
| 14 | `vsync_handle_ is nullptr` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:102`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L102) | cpp | 日志级早退（不 abort）的后果点 |
| 15 | `VSyncVotingFrameRate` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:106`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L106) | cpp | 投票丢到 IO runner |
| 16 | `OH_NativeVSync_RequestFrameWithMultiCallback` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:114`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L114) | cpp | 在 UI runner 上注册回调 |
| 17 | `OnVsyncFromOHOS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:122`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L122) | cpp | 出口锚点：vsync 到达 |
| 18 | `OnVsyncFromOHOS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:124`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L124) | cpp | `data == nullptr` 只打日志 |
| 19 | `firstCall` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:127`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L127) | cpp | 首次进回调的判定 |
| 20 | `OH_QoS_SetThreadQoS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L128) | cpp | 合并线程下平台线程唯一一次 QoS 提升 |
| 21 | `OPTIMAL_FRAME_LATENCY` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L22) | cpp | frame cache 的 4ms 补偿常量 |
| 22 | `enable_frame_cache_` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:149`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L149) | cpp | 开时只抬 target，不抬 deadline |
| 23 | `dart_frame_deadline` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:155`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L155) | cpp | 三时间戳组装处（deadline 用未补偿的 period） |
| 24 | `ConsumePendingCallback` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L169) | cpp | 释放 weak_this 并交付 |
| 25 | `FireCallback` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:178`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L178) | cpp | 调基类 protected 出口 |
| 26 | `SetDvsyncSwitch` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:183`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L183) | cpp | 生产代码无调用方，仅单测覆盖 |
| 27 | `VSyncVotingFrameRate` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:212`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L212) | cpp | 定义处 |
| 28 | `GetIOTaskRunner` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:216`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L216) | cpp | 投票在 IO 线程执行 |
| 29 | `VsyncWaiter` | [`engine/src/flutter/shell/common/vsync_waiter.h:24`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.h#L24) | cpp | 基类，`enable_shared_from_this` |
| 30 | `friend class VsyncWaiterOHOS` | [`engine/src/flutter/shell/common/vsync_waiter.h:43`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.h#L43) | cpp | 派生类调 protected `FireCallback` 的编译期前提 |
| 31 | `AsyncWaitForVsync` | [`engine/src/flutter/shell/common/vsync_waiter.cc:27`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L27) | cpp | 每帧一次去重 + 分出 `AwaitVSync` |
| 32 | `ScheduleSecondaryCallback` | [`engine/src/flutter/shell/common/vsync_waiter.cc:53`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L53) | cpp | 二级 vsync（输入流程复用点） |
| 33 | `FireCallback` | [`engine/src/flutter/shell/common/vsync_waiter.cc:87`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L87) | cpp | 三参重载，deadline 取 target |
| 34 | `FireCallback` | [`engine/src/flutter/shell/common/vsync_waiter.cc:94`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L94) | cpp | 四参：唯一回调出口 |
| 35 | `RecordVsync` | [`engine/src/flutter/shell/common/vsync_waiter.cc:147`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L147) | cpp | 状态机落盘三时间戳 |
| 36 | `PauseDartEventLoopTasks` | [`engine/src/flutter/shell/common/vsync_waiter.cc:162`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L162) | cpp | 帧优先于 Dart 事件循环 |
| 37 | `PauseSecondary` | [`engine/src/flutter/fml/task_source.cc:94`](../../../flutter_ohos/engine/src/flutter/fml/task_source.cc#L94) | cpp | secondary 队列暂停计数 |
| 38 | `Animator::AwaitVSync` | [`engine/src/flutter/shell/common/animator.cc:277`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L277) | cpp | 向 waiter 要 vsync |
| 39 | `AsyncWaitForVsync` | [`engine/src/flutter/shell/common/animator.cc:279`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L279) | cpp | 回调 lambda 起点 |
| 40 | `pending_frame_semaphore_` | [`engine/src/flutter/shell/common/animator.cc:253`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L253) | cpp | 单飞控制：TryWait |
| 41 | `pending_frame_semaphore_.Signal` | [`engine/src/flutter/shell/common/animator.cc:94`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L94) | cpp | 唯一归还点（在 BeginFrame 内） |
| 42 | `Animator::BeginFrame` | [`engine/src/flutter/shell/common/animator.cc:62`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L62) | cpp | 帧开始 |
| 43 | `OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/animator.cc:120`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L120) | cpp | 转给 Shell |
| 44 | `Shell::OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/shell.cc:1312`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1312) | cpp | 记录 target time 并转 Engine |
| 45 | `Shell::OnAnimatorDraw` | [`engine/src/flutter/shell/common/shell.cc:1353`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1353) | cpp | 绘制侧出口（转 raster） |
| 46 | `Engine::BeginFrame` | [`engine/src/flutter/shell/common/engine.cc:296`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L296) | cpp | 转 RuntimeController |
| 47 | `RuntimeController::BeginFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:302`](../../../flutter_ohos/engine/src/flutter/runtime/runtime_controller.cc#L302) | cpp | 转 PlatformConfiguration |
| 48 | `PlatformConfiguration::BeginFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:410`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L410) | cpp | 单调钳位 + 两次 DartInvoke |
| 49 | `_beginFrame` | [`engine/src/flutter/lib/ui/hooks.dart:290`](../../../flutter_ohos/engine/src/flutter/lib/ui/hooks.dart#L290) | dart | VM entrypoint，进 Dart |
| 50 | `_beginFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:425`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L425) | dart | 调 `onBeginFrame` |
| 51 | `_handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1171`](../../../flutter_ohos/packages/flutter/lib/src/scheduler/binding.dart#L1171) | dart | warm-up 帧避让 |
| 52 | `handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter_ohos/packages/flutter/lib/src/scheduler/binding.dart#L1229) | dart | transient 回调执行处 |
| 53 | `handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter_ohos/packages/flutter/lib/src/scheduler/binding.dart#L1341) | dart | 同一次 native 调用的第二段 |
| 54 | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:659`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L659) | cpp | Dart 侧要帧的 native 入口 |
| 55 | `scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:855`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L855) | dart | Dart 侧要帧的公开 API |
| 56 | `CreateVSyncWaiter` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:490`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L490) | cpp | 交接入口（H-INIT-TO-VSYNC 落点） |
| 57 | `VsyncWaiterOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:492`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L492) | cpp | 注入 `enable_frame_cache_` |
| 58 | `enable_frame_cache_` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.h:233`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L233) | cpp | 默认 `true`（一帧延迟换平滑） |
| 59 | `CreateVSyncWaiter` | [`engine/src/flutter/shell/common/shell.cc:296`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L296) | cpp | waiter 为 null 则整个 Shell 创建失败 |
| 60 | `std::make_unique<Animator>` | [`engine/src/flutter/shell/common/shell.cc:376`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L376) | cpp | waiter 交给 Animator |
| 61 | `Animator::Animator` | [`engine/src/flutter/shell/common/animator.cc:26`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L26) | cpp | Animator 构造，持有 `waiter_` |
| 62 | `merged_platform_ui_thread` | [`engine/src/flutter/common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) | cpp | 默认 `kEnabled`（UI 合并进平台线程） |
| 63 | `merged_platform_ui_thread` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:223`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L223) | cpp | 合并时 `ui_runner = platform_runner` |
| 64 | `ThreadHost::Type::kUi` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:164`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L164) | cpp | 合并时**不**加 kUi（`mask` 只含 kRaster/kIo） |
| 65 | `host_config.ui_config` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L169) | cpp | 合并下这份 kDisplay 配置无线程可施 |
| 66 | `isThreadNeeded` | [`engine/src/flutter/shell/common/thread_host.cc:86`](../../../flutter_ohos/engine/src/flutter/shell/common/thread_host.cc#L86) | cpp | 没 kUi 就不建 ui 线程 |
| 67 | `QOS_USER_INTERACTIVE` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:44`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L44) | cpp | kDisplay 线程的 QoS（合并时无对象） |
| 68 | `OnPlatformViewCreated` | [`engine/src/flutter/shell/common/shell.cc:910`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L910) | cpp | 首帧路径起点 |
| 69 | `waiting_for_first_frame` | [`engine/src/flutter/shell/common/shell.cc:951`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L951) | cpp | 首帧标志上膛 |
| 70 | `engine->ScheduleFrame` | [`engine/src/flutter/shell/common/shell.cc:956`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L956) | cpp | 首帧触发 |
| 71 | `first-frame wait cleared` | [`engine/src/flutter/shell/common/shell.cc:1370`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1370) | cpp | OHOS 无人 wait，仅日志 |
| 72 | `WaitForFirstFrame` | [`engine/src/flutter/shell/common/shell.cc:2242`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L2242) | cpp | 仅 iOS 调用，OHOS 死代码 |
| 73 | `PlatformView::NotifyCreated` | [`engine/src/flutter/shell/common/platform_view.cc:61`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L61) | cpp | 转 `OnPlatformViewCreated` |
| 74 | `PlatformView::ScheduleFrame` | [`engine/src/flutter/shell/common/platform_view.cc:88`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L88) | cpp | preload 分支用 |
| 75 | `InstallFirstFrameCallback` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:587`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L587) | cpp | 注册首帧回调 |
| 76 | `FireFirstFrameCallback` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:604`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L604) | cpp | 转 napi 通知 ets |
| 77 | `FlutterViewOnFirstFrame` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:394`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L394) | cpp | C++→ets 首帧通知 |
| 78 | `OnDisplayUpdates` | [`engine/src/flutter/shell/common/shell.cc:2315`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L2315) | cpp | 刷新率推给框架 |
| 79 | `OHOSDisplay` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:449`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L449) | cpp | Launch 时构造并上报 |
| 80 | `OHOSDisplay::GetRefreshRate` | [`engine/src/flutter/shell/platform/ohos/ohos_display.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.cpp#L20) | cpp | 读静态 `display_refresh_rate` |
| 81 | `display_refresh_rate` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h:236`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L236) | cpp | 裸 static，双写无锁 |
| 82 | `all_refresh_rates` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h:237`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L237) | cpp | `shared_ptr<set<int>>`，atomic 读写 |
| 83 | `nativeUpdateRefreshRate` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1186`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1186) | cpp | ets 刷新率入口 |
| 84 | `display_refresh_rate = refreshRate` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1208`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1208) | cpp | 无锁写（与 `.cpp:85` 竞争） |
| 85 | `nativeSetDVsyncSwitch` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2946`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2946) | cpp | 取到 waiter 后只打日志，未接线 |
| 86 | `OHOS_SHELL_HOLDER->GetVsyncWaiter` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2981`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2981) | cpp | 唯一从 napi 侧摸 waiter 的地方 |
| 87 | `nativeAnimationVoting` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2996`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2996) | cpp | 动画票的 napi 入口 |
| 88 | `nativeCheckLTPOSwitchState` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3093`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3093) | cpp | LTPO 状态查询 |
| 89 | `nativeLTPODispatchHighFrameRate` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3309`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3309) | cpp | 返回键时补一次高刷投票 |
| 90 | `nativeEnableFrameCache` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2019`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2019) | cpp | frame cache 开关的 napi 入口 |
| 91 | `OhosVsyncVotingMgr` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:59`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L59) | cpp | 投票聚合器（进程级单例） |
| 92 | `GetInstance` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L69) | cpp | 单例获取（每次加锁） |
| 93 | `VoteAnimationValue` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:93`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L93) | cpp | 动画票 |
| 94 | `VoteTouchValue` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:97`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L97) | cpp | 触摸票 |
| 95 | `VoteVideoValue` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L99) | cpp | 视频票（写而不读） |
| 96 | `AttachNativeVsync` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:101`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L101) | cpp | handle 登记（同 key 不覆盖） |
| 97 | `DetachNativeVsync` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:103`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L103) | cpp | handle 注销 |
| 98 | `VotingByNativeVsync` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:105`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L105) | cpp | 单 handle 下发 |
| 99 | `ParseFramesCfg` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:107`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L107) | cpp | 配置加载 / LTPO 开关 |
| 100 | `SetAssetProvider` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:109`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L109) | cpp | 注入 asset provider |
| 101 | `SetPlatformViewExist` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:111`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L111) | cpp | PlatformView 一次性投票 |
| 102 | `CheckVotingSwitchState` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L113) | cpp | 返回 LTPO 三态 |
| 103 | `OH_NativeVSync_SetExpectedFrameRateRange` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L82) | cpp | dlsym 的符号名 |
| 104 | `VoteAnimationValue` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:162`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L162) | cpp | 速度→mm/frame 换算后查表 |
| 105 | `VoteTouchValue` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:196`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L196) | cpp | DOWN/UP/UP+3s 三态 |
| 106 | `VoteFinalFrameRateByPriority` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:302`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L302) | cpp | 优先级短路合成 |
| 107 | `DelayFrameRateDropForStability` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:353`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L353) | cpp | 降档阻尼（4 次 vsync） |
| 108 | `VotingExpectedRateRange` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:389`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L389) | cpp | 同档不下发 + range 组装 |
| 109 | `VotingByNativeVsync` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:415`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L415) | cpp | 三道闸 + 调系统函数 |
| 110 | `VotingBySelf` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:453`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L453) | cpp | 遍历所有已登记 handle |
| 111 | `ParseFramesCfg` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:559`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L559) | cpp | 默认 ON + 可选逃生口 |
| 112 | `SetPlatformViewExist` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:698`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L698) | cpp | 定义处 |
| 113 | `CheckVotingSwitchState` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:705`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L705) | cpp | 定义处 |
| 114 | `native_vsync_map_.insert` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp:291`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L291) | cpp | `insert` 同 key 不覆盖的疑点 |
| 115 | `SetPlatformViewExist` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:237`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L237) | cpp | 外部纹理帧到达时投票 |
| 116 | `VoteTouchValue` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:715`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L715) | cpp | 触摸按下投票（FLOW-08 副作用） |
| 117 | `NativeVsyncChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:39` | ets | 控制通道类（**不是 vsync 源**） |
| 118 | `CHANNEL_NAME` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:41` | ets | `flutter/nativevsync` |
| 119 | `onMethodCall` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:51` | ets | 接收方：处理 Dart 的 MethodCall |
| 120 | `case "isEnable"` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:55` | ets | DVsync 分支（Dart 侧无调用方） |
| 121 | `SetDVsyncSwitch` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:58` | ets | ets→NAPI 的成对锚点之一 |
| 122 | `case "sendVelocity"` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:61` | ets | LTPO 动画速度分支 |
| 123 | `animationVoting` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:66` | ets | 静态调用 FlutterNapi |
| 124 | `checkLTPOSwitchStatus` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:70` | ets | 状态查询分支 |
| 125 | `checkLTPOSwitchState` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:72` | ets | 回传 int 给 Dart |
| 126 | `setMethodCallHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:90` | ets | 通道注册（构造期） |
| 127 | `updateRefreshRate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:86` | ets | 刷新率上报的 ets 包装 |
| 128 | `SetDVsyncSwitch` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1178` | ets | 与 `napi:2946` 成对 |
| 129 | `animationVoting` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1189` | ets | 与 `napi:2996` 成对 |
| 130 | `checkLTPOSwitchState` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1220` | ets | 与 `napi:3093` 成对 |
| 131 | `LTPODispatchHighFrameRate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1246` | ets | 与 `napi:3309` 成对 |
| 132 | `enableFrameCache` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1052` | ets | 与 `napi:2019` 成对 |
| 133 | `NativeVsyncChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:167` | ets | 通道在此构造并挂到引擎 |
| 134 | `updateRefreshRate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:626` | ets | display change 回调里上报 |
| 135 | `updateRefreshRate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:948` | ets | attach 时补报 |
| 136 | `display.on("change"` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:707` | ets | 刷新率变化的监听注册 |
| 137 | `frameCache` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:350` | ets | 默认 `true`，与 C++ 侧默认一致 |
| 138 | `nativeVsync` | [`packages/flutter/lib/src/services/system_channels.dart:632`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L632) | dart | Dart 侧通道常量 |
| 139 | `sendVelocity` | [`packages/flutter/lib/src/widgets/binding.dart:1344`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1344) | dart | 整棵树唯一的 velocity 上报点 |
| 140 | `checkLTPOSwitchStatus` | [`packages/flutter/lib/src/widgets/binding.dart:1354`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1354) | dart | 唯一的 LTPO 状态查询点 |
| 141 | `VsyncWaiterAndroid::AwaitVSync` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:29`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L29) | cpp | 对照：Android 两条路（NDK/Java） |
| 142 | `Choreographer::IsAvailableOnPlatform` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:31`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L31) | cpp | 对照：API 29+ 走 NDK Choreographer |
| 143 | `Choreographer::GetInstance` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L37) | cpp | 对照：`PostFrameCallback` |
| 144 | `OnVsyncFromNDK` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:62`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L62) | cpp | 对照：Android 回调 |
| 145 | `frame_time > now` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:66`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L66) | cpp | 对照：Android 有钳位，OHOS 没有 |
| 146 | `g_refresh_rate_` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:70`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L70) | cpp | 对照：Android 用静态 rate，OHOS 每帧现取 period |
| 147 | `OnVsyncFromJava` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L82) | cpp | 对照：JNI 回传路径 |
| 148 | `FireCallback` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:110`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L110) | cpp | 对照：Android 只传两个时间（无 deadline） |
| 149 | `ASurfaceTransaction` | [`engine/src/flutter/shell/platform/android/android_surface_vk_impeller.cc:90`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_surface_vk_impeller.cc#L90) | cpp | 对照：ASurfaceTransaction 属 surface 路径，不属 vsync |
| 150 | `PostFrameCallback` | [`engine/src/flutter/impeller/toolkit/android/choreographer.h:74`](../../../flutter_ohos/engine/src/flutter/impeller/toolkit/android/choreographer.h#L74) | cpp | 对照：Android NDK 帧回调的原型 |
| 151 | `vsync_waiter_ohos.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:130`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L130) | gn | vsync 实现被编进 flutter 目标 |
| 152 | `vsync_waiter_ohos_unittests.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:251`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L251) | gn | 单测目标归属 |
| 153 | `VsyncWaiterOhosTest` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L51) | cpp | 测试夹具（`#define private public`） |
| 154 | `OnVsyncFromOHOSFirstCallSetsQos` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp:362`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L362) | cpp | firstCall 契约 |
| 155 | `OnVsyncFromOHOSFrameCacheOffsetsTargetNotDeadline` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp:303`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L303) | cpp | 4ms 只抬 target 的契约 |
| 156 | `UpdateDisplayRefreshRateMidpointBoundary` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp:173`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L173) | cpp | 中点归上的契约 |
| 157 | `AwaitVSyncNullHandleReturnsEarly` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp:355`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos_unittests.cpp#L355) | cpp | 空 handle 静默早退的契约 |
| 158 | `g_stub_vsync_request_fail` | [`engine/src/flutter/shell/platform/ohos/test_stubs/ace_graphic_ndk_stub.h:85`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/test_stubs/ace_graphic_ndk_stub.h#L85) | cpp | 桩开关：模拟 RequestFrame 失败 |
| 159 | `__wrap_OH_NativeVSync_GetPeriod` | [`engine/src/flutter/shell/platform/ohos/test_stubs/ace_graphic_ndk_stub.cc:157`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/test_stubs/ace_graphic_ndk_stub.cc#L157) | cpp | 桩：周期恒返 16666667 |
| 160 | `VoteFinalFrameRatePriorityOrder` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp:219`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp#L219) | cpp | 优先级链契约 |
| 161 | `DelayFrameRateDropForStability` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp#L156) | cpp | 降档阻尼契约 |
| 162 | `VotingCallsIgnoredWhenSwitchOff` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp:319`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr_unittests.cpp#L319) | cpp | LTPO 关闭时投票无效的契约 |
| 163 | `KillProcess` | [`engine/src/flutter/fml/logging.cc:284`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284) | cpp | OHOS 下 CHECK 失败不 abort 的根据 |

## 5. 三语言边界说明

vsync 这条流程的跨语言边界有**两条**，方向相反，必须分开看，不能把二者混为一谈。

### 边界一（热路径，每帧）：C++ ↔ Dart，**不经过 ets**

vsync 从系统进到 Dart，全程在 C++ 与 Dart 之间往返，ArkTS 完全不参与：

- C++ 侧：`OnVsyncFromOHOS`（`.cpp:122`）→ `FireCallback`（`.cpp:178` / [`vsync_waiter.cc:94`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L94)）→ `Shell::OnAnimatorBeginFrame`（[`shell.cc:1312`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1312)）→ `Engine::BeginFrame`（[`engine.cc:296`](../../../flutter_ohos/engine/src/flutter/shell/common/engine.cc#L296)）→ `PlatformConfiguration::BeginFrame`（[`platform_configuration.cc:410`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L410)）。
- 过界点：[`platform_configuration.cc:443`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L443) 的 `DartInvoke(begin_frame_.Get(), ...)`，`begin_frame_` 是 `hooks.dart` 里 `_beginFrame` 的 Dart 句柄（绑定点在 [`platform_configuration.cc:87`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L87)）。
- Dart 侧：[`hooks.dart:290`](../../../flutter_ohos/engine/src/flutter/lib/ui/hooks.dart#L290) `_beginFrame` → [`platform_dispatcher.dart:425`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L425) → [`scheduler/binding.dart:1171/1229`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1171)；另一段是 `:448` `DartInvokeVoid(draw_frame_)` → `binding.dart:1341`。

**成对锚点（cpp↔dart）**：

| cpp | dart | 语义 |
|---|---|---|
| [`platform_configuration.cc:443`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L443)（`DartInvoke`） | [`hooks.dart:290`](../../../flutter_ohos/engine/src/flutter/lib/ui/hooks.dart#L290)（`_beginFrame`） | 帧开始跨语言调用 |
| [`platform_configuration.cc:448`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L448)（`DartInvokeVoid`） | `binding.dart:1341`（`handleDrawFrame`） | 帧绘制跨语言调用 |
| [`platform_configuration.cc:659`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L659)（`ScheduleFrame`） | [`platform_dispatcher.dart:855`](../../../flutter_ohos/engine/src/flutter/lib/ui/platform_dispatcher.dart#L855)（`scheduleFrame`） | 反方向：Dart 要帧 |

### 边界二（冷路径，事件驱动）：Dart ↔ ets ↔ C++，**与 vsync 无关**

`NativeVsyncChannel` 是这条边上唯一的 ets 节点，方向是 **Dart → ets → NAPI → C++**，承载的只有 LTPO/DVsync 控制。若只看 C++ 侧就下结论「鸿蒙 vsync 走 NativeVsyncChannel」，是把两条边混同——这是本流程最容易犯的错。

**成对锚点（ets↔cpp）**，四对全部落在「NAPI 函数名一一对应」上：

| ets | cpp | 语义 |
|---|---|---|
| `NativeVsyncChannel.ets:58`（`SetDVsyncSwitch`）→ `FlutterNapi.ets:1178` | [`platform_view_ohos_napi.cpp:2946`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2946)（`nativeSetDVsyncSwitch`） | DVsync 开关；**末端未接线**（只 `LOGD`） |
| `NativeVsyncChannel.ets:66`（`animationVoting`）→ `FlutterNapi.ets:1189` | [`platform_view_ohos_napi.cpp:2996`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2996)（`nativeAnimationVoting`） | 动画速度票 |
| `NativeVsyncChannel.ets:72`（`checkLTPOSwitchState`）→ `FlutterNapi.ets:1220` | [`platform_view_ohos_napi.cpp:3093`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3093)（`nativeCheckLTPOSwitchState`） | LTPO 三态查询 |
| `FlutterView.ets:402`（`LTPODispatchHighFrameRate`）→ `FlutterNapi.ets:1246` | [`platform_view_ohos_napi.cpp:3309`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3309)（`nativeLTPODispatchHighFrameRate`） | 返回键补一次 120 票 |

第五对是刷新率（严格说也是控制面，但影响 vsync 计算）：

| ets | cpp | 语义 |
|---|---|---|
| `FlutterView.ets:626` / `:948` → `FlutterNapi.ets:86`（`updateRefreshRate`） | [`platform_view_ohos_napi.cpp:1186`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1186)（`nativeUpdateRefreshRate`） | 把设备档位写进 `all_refresh_rates`，供 `UpdateDisplayRefreshRate` 吸附 |

**NAPI 名字绑定处**：[`library_loader.cpp:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L22)（`"nativeUpdateRefreshRate"`）、`:218`（`nativeSetDVsyncSwitch`）、`:220`（`nativeAnimationVoting`）、`:228`（`nativeCheckLTPOSwitchState`）、`:240`（`nativeLTPODispatchHighFrameRate`）。ets 侧还能看到 `FlutterEngine.ets:167` 把通道建出来、`NativeVsyncChannel.ets:90` 用 `setMethodCallHandler(this)` 注册为 `MethodCallHandler`——**「implements MethodCallHandler」正是「它是接收方」的代码级证据**。

**一句话**：vsync 源在 C++ 直连的 NDK 里，不在 ets 里；ets 只负责把 Dart 的 LTPO/DVsync 意图转成 NAPI 调用，最终落到 `OhosVsyncVotingMgr`（影响「要多少 Hz」）和 `VsyncWaiterOHOS::SetDvsyncSwitch`（**预留但未接**）。`OH_NativeVSync_*` 与 `OH_QoS_SetThreadQoS` 的实现、以及鸿蒙 displaySync 如何产生 vsync，均**不在本树，unverifiable**。

## 6. 与 Android/iOS 实现的差异

| 维度 | OHOS | Android | iOS |
|---|---|---|---|
| vsync 源 | NDK `OH_NativeVSync_Create` + `OH_NativeVSync_RequestFrameWithMultiCallback`（[`vsync_waiter_ohos.cpp:30/114`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L30)） | 双路：API 29+ 走 `impeller::android::Choreographer::GetInstance().PostFrameCallback`（[`vsync_waiter_android.cc:31/37`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L31)）；旧路径 JNI 调 `FlutterJNI.asyncWaitForVsync` → Java `Choreographer.getInstance().postFrameCallback` | `CADisplayLink`（[`vsync_waiter_ios.mm:79`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.mm#L79)），`await` 时 `paused = NO` |
| 周期来源 | **每帧现取**：`OH_NativeVSync_GetPeriod`（`.cpp:93`） | **静态缓存**：`static std::atomic_uint g_refresh_rate_ = 60`（[`vsync_waiter_android.cc:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L21)），只在 `OnUpdateRefreshRate` 里更新（`:119`） | `CADisplayLink.targetTimestamp - link.timestamp`（[`vsync_waiter_ios.mm:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.mm#L120)） |
| 回调线程 | 请求 vsync 的那条线程：合并时=平台线程，否则=ui 线程（`.cpp:111-112`） | Choreographer 的 looper 线程（NDK 路径）/ platform 线程（Java 路径） | 主线程 runloop |
| 时间戳钳位 | **无**（直接用 NDK timestamp 作 `frame_start_time`，`.cpp:133-135`） | **有**：`if (frame_time > now) frame_time = now;`（`:66-67`） | 有：用 `CACurrentMediaTime() - link.timestamp` 反推（`:117-118`） |
| Dart 帧预算 | **有**：`dart_frame_deadline` 三时间戳（`.cpp:155-156`，经 `RecordVsync` 三参版本，[`vsync_waiter.cc:147`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L147)） | **无**：只传两个时间，`FireCallback` 走三参重载（`:110`），deadline 等于 target | 需查 [`vsync_waiter_ios.mm:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.mm#L37) 的 `FireCallback(start, target, true)`，同为无独立 deadline |
| 帧缓存补偿 | **有**：`enable_frame_cache_` 时 target +4ms（`.cpp:22/149-151`） | 无 | 无 |
| 首帧 QoS | **有**：`thread_local firstCall` 首次打 `QOS_USER_INTERACTIVE`（`.cpp:127-132`） | 无对应逻辑 | 无 |
| 帧率投票 | **有**：`OhosVsyncVotingMgr` + `OH_NativeVSync_SetExpectedFrameRateRange`（[`ohos_vsync_voting_mgr.cpp:435`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L435)） | 无（Android 的变速由 Choreographer/系统按 `preferredFrameRate` 走，本树未见 embedder 侧投票） | 部分：`_displayLink.preferredFrameRateRange` / `preferredFramesPerSecond`（[`vsync_waiter_ios.mm:101/104`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.mm#L101)），由 `DisplayLinkManager.displayRefreshRate` 驱动（`:44/50-55`） |
| 刷新率上报接口 | 无 `VariableRefreshRateReporter` 实现；靠 `OHOSDisplay::GetRefreshRate` 读静态值（[`ohos_display.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.cpp#L20)） | `VsyncWaiterAndroid` 未继承 reporter（[`vsync_waiter_android.h:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/vsync_waiter_android.h#L19)） | **继承** `VariableRefreshRateReporter` 并 `override GetRefreshRate()`（[`vsync_waiter_ios.h:77/84`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.h#L77)） |
| 变帧率时是否重建 vsync 对象 | 否，只改 `display_refresh_rate` 静态值 | 否，只改 `g_refresh_rate_` | **是**：`AwaitVSync` 里比较 `DisplayLinkManager.displayRefreshRate`，差异超阈值就 `setMaxRefreshRate:`（[`vsync_waiter_ios.mm:51-56`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/vsync_waiter_ios.mm#L51-L56)） |
| `ASurfaceTransaction` | 不适用 | 出现在**surface** 路径（[`android_surface_vk_impeller.cc:90`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_surface_vk_impeller.cc#L90) 的 `jni_facade->createTransaction()`），**不在 vsync waiter 里** | 不适用 |

**要点归纳**：

1. **OHOS 是唯一「每帧问系统要周期」的实现**。这带来一个真实好处：LTPO 屏在 60↔120 之间切换时，period 变化当帧就能反映到 `target_time`；代价是每帧多一次 NDK 调用 + 一次 `all_refresh_rates` 的 `atomic_load`（shared_ptr 的原子操作，非免费）。
2. **OHOS 是唯一有「Dart 帧预算 + 帧缓存补偿」这对概念的实现**。`dart_frame_deadline` 喂给 `Animator` 的 idle 判定（[`animator.cc:177`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L177)），而 4ms 补偿只抬呈现目标。这两个字段是 OHOS 独有的调优面。
3. **只有 OHOS 在 vsync 回调里做 QoS 副作用**。Android 的线程优先级在 embedder 线程创建时就设好了；OHOS 因为合并线程后「没有独立的 ui 线程可设」，把这步挪到了首次 vsync。
4. **只有 OHOS 有 embedder 侧帧率投票**。Android/iOS 把变速交给系统或 `CADisplayLink`，OHOS 需要自己合成触摸/动画/视频/PV 四路诉求再 `SetExpectedFrameRateRange`——这是因为鸿蒙的 `native_vsync` 把「期望帧率」暴露成了显式 API。
5. **Android 的 `ASurfaceTransaction` 与 vsync 无关**，它属 FLOW-06 的 surface 提交路径；对比 vsync 时不应把它算作 Android 的 vsync 机制。

## 7. 与其他流程的衔接

本流程只使用两个 handoff 锚点：入边 `H-INIT-TO-VSYNC`（FLOW-04 → 本文），出边 `H-VSYNC-TO-INPUT`（本文 → FLOW-08）。

**入边 `H-INIT-TO-VSYNC`（FLOW-04 → FLOW-07）**

- from：`Shell::CreateShellOnPlatformThread` 向 `PlatformViewOHOS` 索要 waiter（[`shell.cc:296`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L296)），非空则注入 `Animator`（[`shell.cc:376`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L376)）；`TaskRunners` 的 ui/platform 是否同一 runner 由 `settings.merged_platform_ui_thread` 决定（[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) 默认 `kEnabled`，[`ohos_shell_holder.cpp:223`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L223) 落成 `ui_runner = platform_runner`）。
- to：[`PlatformViewOHOS::CreateVSyncWaiter @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:490`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L490)。
- 上游给本文的硬前提有三条，违反任一都会让本流程失效：
  1. **waiter 必须非空**（[`shell.cc:297-299`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L297-L299)：为空则整个 Shell 创建返回 nullptr）。注意 `CreateVSyncWaiter` 只 `make_unique`，即使内部 `OH_NativeVSync_Create` 失败也**不会**返回 null（`.cpp:31-33` 只打日志），所以「Shell 建起来了」**不等于**「vsync 可用」——`vsync_handle_ == nullptr` 的检测只能靠 `.cpp:102` 的日志。
  2. **`enable_frame_cache_` 必须是共享的 `shared_ptr<bool>`**（[`platform_view_ohos.h:233`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L233) 默认 true）。`VsyncWaiterOHOS` 持有的是同一个 shared_ptr（`.cpp:28`），ets 的 `enableFrameCache` 才能在运行期改变 `OnVsyncFromOHOS` 的 target 计算（`.cpp:149`）。若有人改成值拷贝，运行期开关会静默失效。
  3. **`merged_platform_ui_thread` 的取值决定回调线程**（阶段 C 的三层后果全建立在此之上）。FLOW-04 若改变该设置，本流程的 `thread_local firstCall` 语义随之改变。
- 另有上游副作用：`BuildRunConfiguration` 里已把 asset provider 交给投票器（[`ohos_shell_holder.cpp:507-511`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L507-L511)），使 `ParseFramesCfg`（[`ohos_vsync_voting_mgr.cpp:559`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L559)）能读 `framesconfig.json`；不注入则走内置默认映射并仍置 LTPO ON（`:578`）。

**出边 `H-VSYNC-TO-INPUT`（FLOW-07 → FLOW-08）**

- from：vsync 的时间基准（`frame_start_time` / `frame_target_time` / `dart_frame_deadline`）由 `FireCallback` 打到 UI runner；触摸的**二级 vsync** 复用同一条 `AwaitVSync` 通路——`SmoothPointerDataDispatcher::ScheduleSecondaryVsyncCallback`（[`pointer_data_dispatcher.cc:51`](../../../flutter_ohos/engine/src/flutter/shell/common/pointer_data_dispatcher.cc#L51)）→ `Animator::ScheduleSecondaryVsyncCallback`（[`animator.cc:302`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L302)）→ `VsyncWaiter::ScheduleSecondaryCallback`（[`vsync_waiter.cc:53`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L53)）。因为基类 `AwaitVSyncForSecondaryCallback` 默认就是 `AwaitVSync()`（[`vsync_waiter.h:70`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.h#L70)），**OHOS 不需要任何额外实现**，二级 vsync 自动可用。
- to：[`VsyncWaiter::ScheduleSecondaryCallback @ engine/src/flutter/shell/common/vsync_waiter.cc:53`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L53)。
- 交接给 FLOW-08 的三条语义：
  1. **一帧内只会有一次回调**：`AsyncWaitForVsync`（[`vsync_waiter.cc:36-42`](../../../flutter_ohos/engine/src/flutter/shell/common/vsync_waiter.cc#L36-L42)）与 `ScheduleSecondaryCallback`（`:66-72`）都会去重。输入侧在一帧内多次 `ScheduleSecondaryCallback` 只会在下一个 vsync 收到一次回调。
  2. **二级回调与主回调同一个 vsync、同一批 PostTask**：`FireCallback` 里主回调走 `PostTask`（`:138`），二级回调逐个 `PostTask`（`:157-159`），顺序不保证；输入侧不应假设「主回调先于二级回调」。
  3. **触摸会反向影响帧率**：`OhosTouchProcessor` 在 DOWN/UP/UP+3s 时调 `VoteTouchValue`（[`ohos_touch_processor.cpp:715/690/698`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L715)），进而改变 `expected` 帧率（阶段 E）。也就是说 FLOW-08 的事件流会改变 FLOW-07 的出帧节奏——这条反向耦合必须由 FLOW-08 知情。

**与 FLOW-06 的边界（无专属 anchor，仅说明）**：FLOW-06 文档把 `SET_DESIRED_PRESENT_TIMESTAMP` 的 -2ms 补偿（[`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L261)）留给了本流程判断。源码注释直接给出了答案：

> `// [-1ms] is to avoid this situation:`
> `// ui_timestamp(xxx8.334ms) > now_time(xxx8.332ms) => skip this frame`
> `// update [-2ms]: vsync may get a perid of 7.1 ms when 120hz.`
> —— [`ohos_surface_gl_skia.cpp:258-260`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L258-L260)

即 **-2ms 与 vsync period 直接相关**：注释明确点名「120Hz 时 period 可能是 7.1ms」，说明它要覆盖的是 vsync 周期抖动带来的 `ui_timestamp > now_time` 竞态（否则该帧被跳过）。因此本文原先的「与 period 无关」判断是错的，应更正为：

- 它是**对 vsync 时间基准的一处下游补偿**，与 `VsyncWaiterOHOS` 的 4ms 补偿（`.cpp:22/149-151`）属于两个不同层面的修正：4ms 修的是 **present 目标**（把 `frame_target_time` 推后一档，换平滑），-2ms 修的是 **present 时间戳与 vsync 时钟的对齐容差**（避免因 1~2ms 的抖动丢帧）。
- 二者的共同上游是 `frame_start_time`（NDK timestamp，`.cpp:133-135`）与 Dart 侧 `PlatformConfiguration::BeginFrame` 的单调钳位（[`platform_configuration.cc:428-436`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L428-L436)）。
- 两处补偿**叠加后的净效果**（target +4ms、present −2ms）是否为设计意图、在 120Hz 下会不会互相抵消，本树无法运行验证，已记入 open_questions。

## 8. open_questions

1. **`thread_local firstCall` 的 QoS 提升在合并线程下是否为唯一一次？** 合并后 `ui_runner == platform_runner`（[`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225)），`mask` 不含 `kUi`（`:161-165`）导致 `ThreadHost` 不建 ui 线程（[`thread_host.cc:86`](../../../flutter_ohos/engine/src/flutter/shell/common/thread_host.cc#L86)），`host_config.ui_config`（`:169`）那份 `kDisplay`→`QOS_USER_INTERACTIVE`（`:44`）因此没有线程可施；平台线程由 ArkTS 建好后交进来（`:216`），从未过 `OHOSPlatformThreadConfigSetter`。结论是「`OnVsyncFromOHOS` 的 `firstCall` 分支是平台线程唯一一次 QoS 提升」——但这是设计意图还是巧合？本树无注释说明。
2. **多引擎共享 `firstCall` 是否导致后续引擎缺 QoS？** `firstCall` 是**类静态 thread_local**（`.h:30`），同线程所有 `VsyncWaiterOHOS` 实例共享。`FlutterEngineGroup` 多引擎共用 ArkTS 主线程时，只有第一个出帧的引擎打 QoS，其余全部命中 `false`。单测 `OnVsyncFromOHOSFirstCallSetsQos`（unittests:362）只覆盖单实例。
3. **`vsync_handle_` 为 null 时是否形成静默死锁？** `.cpp:31-33` 仅 `FML_LOG(ERROR)` 后继续构造（waiter 非空，Shell 正常建成）；`.cpp:101-104` 早退但 `AsyncWaitForVsync` 已存 `callback_`、`Animator::RequestFrame` 已 `TryWait` 掉 `pending_frame_semaphore_`（[`animator.cc:253`](../../../flutter_ohos/engine/src/flutter/shell/common/animator.cc#L253)），而 `Signal()` 只在 `BeginFrame`（`:94`）。FML_CHECK 在 OHOS 不 abort（[`logging.cc:284`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284)），于是表现为「不崩、永不重绘」。这是有意降级（宁可不画也别崩）还是漏检？
4. **`AttachNativeVsync` 的固定 key 在多引擎下是否失效？** key 硬编码 `"VsyncWaiterOHOS"`（`.cpp:37`），实现是 `map::insert`（`.cpp:291`，同 key 不覆盖）；任一引擎析构时 `Detach`（`.cpp:46` → `:296`）会删掉共享条目。后果：`VotingBySelf` 的遍历下发（`:453`）会漏掉后续引擎的 handle，且先销毁的引擎会让存活引擎失去登记。这是已知取舍还是缺陷？
5. **`display_refresh_rate` 双写是否需要同步？** 裸 `static int32_t`（`.h:236`），写者有 ets 线程的 `nativeUpdateRefreshRate`（`:1208`）与 vsync 回调线程的 `UpdateDisplayRefreshRate`（`.cpp:85`）。相邻的 `all_refresh_rates` 用了 `atomic_store/load`（`.cpp:56`、napi:1212），唯独这个值没有。二者不一致时（例如 ets 报 120、vsync 吸附回 60）以谁为准？
6. **`OhosVsyncVotingMgr` 的跨线程状态是否安全？** `local_framerate_`、`delay_drop_framerate_times_`、`expected_drop_framerate_` 都是裸 int（`.h:151/174/176`），而 `VotingByNativeVsync` 跑 IO runner（`.cpp:216`）、`VotingBySelf` 跑 NAPI 线程（[`ohos_touch_processor.cpp:690/715`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L690)）。是否只依赖「各自串行」的弱假设？
7. **`video_voting_` 是否属于未接线功能？** 只写不读（`.cpp:249/251` 写，`VoteFinalFrameRateByPriority` `:302` 从不读）。单测 `VoteVideoSetsFpsByFrameRate`（:124）自己也注释承认「video 不直接影响结果」。
8. **动画票是否永远不可达？** 优先级链里 `touch_voting_ == FPS_NO_VOTING` 时直接返回 60（`.cpp:314-318`），而触屏设备默认无触摸投票 → 恒 60，`VOTING_TYPE_ANIMATION` 分支（`:339-343`）实际不可达。单测 `VoteAnimationTranslateSetsFpsByVelocity` 的注释也承认这一点。这与「按动画速度升到 90/120」的设计目标是否矛盾？
9. **`SetDvsyncSwitch` 的末端未接线是有意还是遗漏？** `nativeSetDVsyncSwitch`（napi:2946）取到 waiter 后只 `LOGD`（`:2986`），未调 `VsyncWaiterOHOS::SetDvsyncSwitch`（`.cpp:183`）；全树该函数只在单测里被调用（unittests:186/195/401/416/419/426）。同时 ets 的 `case "isEnable"` 分支（`NativeVsyncChannel.ets:55`）在 Dart 侧没有调用方。两端都「准备好了」，中间断了一节。
10. **首帧为何 OHOS 不走 `WaitForFirstFrame`？** `Shell::WaitForFirstFrame`（[`shell.cc:2242`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L2242)）的唯一生产调用方是 iOS（[`FlutterEngine.mm:1395/1413`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1395)）。OHOS 改为 napi 回调 `FlutterViewOnFirstFrame`（[`platform_view_ohos.cpp:604`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L604) → napi:394）的 fire-and-forget 模式，因此 `Shell::OnAnimatorDraw` 里 `waiting_for_first_frame_` 的清除逻辑（[`shell.cc:1367-1372`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1367-L1372)）在 OHOS 上无人等待。是否意味着 OHOS 侧「首帧卡住」只能靠超时/黑屏暴露，而没有任何可观测信号？
11. **`AnimationType::SCALE/ROTATION` 无实现是否有意？** `VoteAnimationValue` 的 switch 里 SCALE/ROTATION 落到 `default: break`（`.cpp:188-193`），但 ets 枚举（`NativeVsyncChannel.ets:29-33`）与 NAPI 都保留了这两个取值。是预留还是遗留？
12. **`HIGH_FPS_MAINTAINED_TIMES = 4` 的依据？** `DelayFrameRateDropForStability`（`.cpp:353`）用 4 次 vsync 作为降档阻尼，注释只说「需要等一定帧数」（`:53-54`），未说明为何是 4（60Hz 下约 66ms，120Hz 下约 33ms）。不同刷新率下阻尼时长差 2 倍，是否符合预期？
13. **`VideoVoting` / `VoteTouchValue` 的调用方在 FLOW-08 之外还有一处**：`nativeLTPODispatchHighFrameRate`（napi:3309）在返回键时也投一次 `TOUCH_TYPE_UP`（`:3338`），与 `OhosTouchProcessor` 的投票路径（[`ohos_touch_processor.cpp:690`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L690)）重复。两条路径是否会导致同一次交互投两遍？需 FLOW-08 交叉确认。
14. **端到端帧率不可验证**：本树无 `out/`、无设备，`OHOSVsync` / `SetExpectedFrameRateRange` / `ChangeRefreshRate` 三条 TRACE_EVENT（`.cpp:160/161`、[`ohos_vsync_voting_mgr.cpp:443`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.cpp#L443)、`.cpp:83`）都无法实抓，「动画是否真的按 60/90/120 跑」只能靠代码推断。
15. **`-2ms` present 补偿与 4ms target 补偿叠加是否互相抵消？** [`ohos_surface_gl_skia.cpp:258-261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L258-L261) 把 present 时间戳减 2ms，注释明说理由是「vsync may get a perid of 7.1 ms when 120hz」；而 `VsyncWaiterOHOS` 在 frame cache 开启时把 `frame_target_time` 加 4ms（`.cpp:149-151`）。两者一减一加、量级接近，在 120Hz 下净效果是否为设计意图？本树无运行环境，只能标记待验证（这也修正了本文早期「二者无关」的判断）。
