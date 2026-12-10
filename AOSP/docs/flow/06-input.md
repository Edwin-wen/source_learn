---
doc_id: FLOW-06
title: 输入子系统：触摸硬件 → 应用收到事件
owner: flow-input
status: done
confidence: high
scope_in:
  - "/dev/input/event* 读取循环与 EventHub epoll 模型"
  - "InputReader 线程模型与 raw event 加工（坐标映射、按键映射、多指 ID）"
  - "InputDispatcher 焦点窗口 / 触摸目标查找与派发队列"
  - "InputChannel socketpair 跨进程传递与 ViewRootImpl 侧接收"
  - "ANR 输入超时判定、阈值与日志特征"
  - "输入事件与 vsync 的同步关系、输入延迟组成"
  - "手势导航（spy window + pilferPointers）、多指、injectInputEvent 路径"
scope_out:
  - "渲染管线（vsync 分发、Choreographer 内部、BufferQueue、SurfaceFlinger 合成）"
  - "窗口可见性策略（WMS 的窗口层级与可见性计算）"

entry_anchor: "InputManager::InputManager @ frameworks/native/services/inputflinger/InputManager.cpp:128"
exit_anchor:  "WindowInputEventReceiver.onInputEvent @ frameworks/base/core/java/android/view/ViewRootImpl.java:9948"

handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-RENDER-TO-INPUT"
    from: "窗口可见且 BufferQueue 有已提交帧，SurfaceFlinger 在 Layer::fillInputInfo 中清掉 NOT_VISIBLE，窗口可接收输入"
    to:   "InputDispatcher::onWindowInfosChanged 收到 WindowInfosUpdate，写入 mWindowHandlesByDisplay，该窗口纳入 findTouchedWindowAtLocked 的目标查找"

open_questions:
  - "PointerChoreographer / InputFilter / InputDeviceMetricsCollector 三个 listener 由 aconfig flag（enable_pointer_choreographer、enable_input_filter_rust_impl）与 sysprop（enable_input_device_usage_metrics，默认 true）控制，本树未见 aconfig 的 per-release 取值文件，故默认是否启用未查实；不影响主链路结论。"
  - "TfLiteMotionPredictor 的模型文件与 MotionClassification 具体推理结果未追，只确认 frameworks/native/libs/input/TfLiteMotionPredictor.cpp:36 的 ATRACE tag。"
  - "手写笔低延迟（resample/预测）在 InputConsumer 侧的分支未逐行读完，只确认 RESAMPLE_LATENCY=5ms 常量与 consumeBatch 中的调用点。"
  - "游戏手柄 / 摇杆（JoystickInputMapper）与传感器（SensorInputMapper）路径未展开，本文只覆盖触摸与按键主链路。"
---

## 1. 一句话总览

触摸屏驱动把中断变成 `/dev/input/eventN` 上的 `input_event` 记录，`EventHub` 用一条 `epoll` 线程把它们捞成 `RawEvent`，`InputReader` 的映射器把原始坐标经 `mRawToDisplay` 变换成显示坐标、把扫描码映射成按键码，再经 listener 链交给 `InputDispatcher`；`InputDispatcher` 在自己的 looper 线程上按「焦点窗口（按键）」或「触摸点命中窗口（指针）」算出目标，把事件 publish 进一对 `socketpair(AF_UNIX, SOCK_SEQPACKET)` 的一端，应用进程的 `NativeInputEventReceiver` 把另一端 fd 挂到主线程 Looper，回调 `ViewRootImpl.WindowInputEventReceiver.onInputEvent`，最终在 `Choreographer` 的 `CALLBACK_INPUT` 阶段处理；处理完经同一 socket 回 ack，ack 迟到超过 5s 判 ANR。

## 2. 时序图

![06-input 流程图 1](./images/06-input-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant K as 内核 evdev
    participant EH as EventHub<br/>(InputReader 线程)
    participant IR as InputReader + Mapper
    participant ID as InputDispatcher<br/>(自己线程)
    participant WMS as WMS / SurfaceFlinger
    participant IC as InputChannel<br/>socketpair
    participant APP as App 主线程<br/>NativeInputEventReceiver
    participant VRI as ViewRootImpl
    participant CH as Choreographer

    Note over K,EH: ① 设备发现
    K->>EH: inotify /dev/input IN_CREATE
    EH->>EH: openDeviceLocked(O_RDWR|O_NONBLOCK) + EPOLLIN|EPOLLWAKEUP
    EH-->>IR: RawEvent{DEVICE_ADDED} → createDeviceLocked

    Note over K,IR: ② 读取循环（InputReader 线程，URGENT_DISPLAY）
    loop loopOnce()
        IR->>EH: getEvents(timeoutMillis)
        EH->>EH: epoll_wait → read(device->fd, 256 条)
        EH->>EH: processEventTimestamp() 取内核时间戳
        EH-->>IR: vector<RawEvent>
        IR->>IR: processEventsLocked → InputDevice::process
        IR->>IR: mapper.process（SYN_REPORT → sync）
        IR->>IR: cookPointerData(): mRawToDisplay.transform
        IR->>ID: mNextListener.notify(args)（锁外）
    end

    Note over ID: ③ 入队与派发决策
    ID->>ID: notifyMotion/notifyKey → intercept*BeforeQueueing
    ID->>ID: enqueueInboundEventLocked + Looper::wake
    ID->>ID: dispatchOnceInnerLocked 取出 mPendingEvent
    alt 指针类事件
        ID->>ID: findTouchedWindowTargetsLocked → findTouchedWindowAtLocked（前→后）
        ID->>ID: windowAcceptsTouchAt（NOT_VISIBLE/NOT_TOUCHABLE/touchableRegion）
    else 按键类事件
        ID->>ID: findFocusedWindowTargetLocked（FocusResolver）
    end

    Note over WMS,ID: ④ 窗口信息来自渲染侧（H-RENDER-TO-INPUT）
    WMS->>WMS: buildWindowInfos → fillInputInfo
    WMS->>WMS: setInputConfig(NOT_VISIBLE, !isVisibleForInput())
    WMS-->>ID: onWindowInfosChanged(WindowInfosUpdate)
    ID->>ID: setInputWindowsLocked → mFocusResolver.setInputWindows

    Note over ID,IC: ⑤ 跨进程投递
    ID->>ID: prepareDispatchCycleLocked / enqueueDispatchEntryLocked
    ID->>IC: publishMotionEvent(seq,...) → ::send(fd, MSG_DONTWAIT)
    IC-->>APP: EPOLLIN on client fd
    APP->>APP: handleEvent → consumeEvents → InputConsumer.consume
    APP->>VRI: onInputEvent(event) → enqueueInputEvent → doProcessInputEvents
    VRI->>CH: scheduleConsumeBatchedInput → postCallback(CALLBACK_INPUT)
    CH->>VRI: doFrame()：CALLBACK_INPUT 先于 ANIMATION/TRAVERSAL
    VRI->>VRI: deliverInputEvent → InputStage 链 → View.onTouchEvent
    VRI->>IC: finishInputEvent(seq, handled) → sendFinishedSignal
    IC-->>ID: handleReceiveCallback → finishDispatchCycleLocked（waitQueue 出队）

    Note over ID,APP: ⑥ 超时判定
    ID->>ID: processAnrsLocked 比较 mAnrTracker.firstTimeout()
    ID->>ID: onAnrLocked → notifyWindowUnresponsive → AMS appNotResponding
```

</details>

## 3. 分阶段详解

### 3.1 服务启动与两条线程

**做什么**：`system_server` 启动时 `InputManagerService` 构造 `NativeInputManager`，后者 `new InputManager(...)`；`InputManager` 构造函数按 listener 链从后往前建对象，最后 `start()` 拉起两条线程。

**关键代码**：
- `InputManager* im = new InputManager(this, *this, *this, *this);` — [`frameworks/base/services/core/jni/com_android_server_input_InputManagerService.cpp:480`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_input_InputManagerService.cpp#L480)
- `InputManager::InputManager(...)` — [`frameworks/native/services/inputflinger/InputManager.cpp:128`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L128)
- `mDispatcher = createInputDispatcher(dispatcherPolicy);` — [`InputManager.cpp:134`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L134)；`mReader = createInputReader(...)` — [`InputManager.cpp:166`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L166)
- `status_t InputManager::start()` — [`InputManager.cpp:173`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L173)（先起 Dispatcher，再起 Reader）
- `InputThread::InputThread(...)` — [`frameworks/native/services/inputflinger/InputThread.cpp:42`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputThread.cpp#L42)
- `mThread->run(mName.c_str(), ANDROID_PRIORITY_URGENT_DISPLAY);` — [`InputThread.cpp:45`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputThread.cpp#L45)

**为什么这样设计**：Reader 会阻塞在 `epoll_wait` 上（可能数秒），若与 Dispatcher 同线程，派发就被读取阻塞。两线程优先级都是 `ANDROID_PRIORITY_URGENT_DISPLAY`（-8），保证输入路径不被普通应用线程抢占。

listener 链顺序写在注释里（[`InputManager.cpp:119-126`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L119-L126)）：`InputReader → UnwantedInteractionBlocker → InputFilter → PointerChoreographer → InputProcessor → InputDeviceMetricsCollector → InputDispatcher`。注意构造顺序与注释相反——构造函数从 Dispatcher 开始 `emplace_back`，最后建 Reader 并把 `*mTracingStages.back()` 传给它，所以链头是 Reader、链尾是 Dispatcher。`ENABLE_POINTER_CHOREOGRAPHER`（[`InputManager.cpp:44`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L44)）与 `ENABLE_INPUT_FILTER_RUST`、`ENABLE_INPUT_DEVICE_USAGE_METRICS` 决定中间几节是否存在。

### 3.2 EventHub：从 /dev/input 到 RawEvent

**做什么**：打开 `/dev/input/eventN`，注册进 `epoll`，循环 `epoll_wait` + `read`，把 `input_event` 数组转成 `RawEvent`。

**关键代码**：
- `static const char* DEVICE_INPUT_PATH = "/dev/input";` — [`frameworks/native/services/inputflinger/reader/EventHub.cpp:73`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L73)
- `static constexpr size_t EVENT_BUFFER_SIZE = 256;` — [`EventHub.cpp:82`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L82)（一次 `read` 最多 256 条）
- `eventItem.events = EPOLLIN | EPOLLWAKEUP;` — [`EventHub.cpp:921`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L921)
- `EventHub::openDeviceLocked(...)` — [`EventHub.cpp:2244`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2244)；`open(devicePath, O_RDWR|O_CLOEXEC|O_NONBLOCK)` — [`EventHub.cpp:2259`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2259)
- `std::vector<RawEvent> EventHub::getEvents(int timeoutMillis)` — [`EventHub.cpp:1847`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1847)
- `int pollResult = epoll_wait(mEpollFd, mPendingEventItems, EPOLL_MAX_EVENTS, timeoutMillis);` — [`EventHub.cpp:2081`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2081)
- `read(device->fd, readBuffer.data(), ...)` — [`EventHub.cpp:1995`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1995)
- `static nsecs_t processEventTimestamp(const struct input_event& event)` — [`EventHub.cpp:221`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L221)

**为什么这样设计**：
1. **`EPOLLWAKEUP` 是省电关键**：内核 evdev 在有未读事件时持 wake lock，读完释放；但 `epoll` 自己也持锁，只有下一次对同一 fd 调用 `epoll_wait` 才释放（[`EventHub.cpp:2064-2071`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2064-L2071) 注释）。这保证「事件已产生但未读走」的窗口内系统不睡。
2. **时间戳用内核的**：`processEventTimestamp` 不调 `systemTime()`，直接取 `event.input_event_sec/usec`。注释（[`EventHub.cpp:222-233`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L222-L233)）解释：内核 `drivers/input/evdev.c` 用 `ktime_get_ts()`，与 `CLOCK_MONOTONIC` 同基，所以能精确测量「事件进入 evdev 缓冲」到「派发完成」的延迟，这是输入延迟统计的起点。
3. **inotify 而非轮询**：`handleNotifyEventLocked` 收 `/dev/input` 的 `IN_CREATE/IN_DELETE`，热插拔不需重启输入服务。
4. **`SYN_DROPPED` 恢复**：[`InputDevice.cpp:366`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputDevice.cpp#L366) 附近检测到 `SYN_DROPPED` 置 `mDropUntilNextSync`，丢弃到下一个 `SYN_REPORT`，避免事件流错位。

### 3.3 InputReader 的加工：原始坐标 → 显示坐标

**做什么**：每个设备有一组 mapper（Touch/Keyboard/Joystick/...）。触摸 mapper 在 `SYN_REPORT` 时把累积的原始轴值封成 `RawState`，cook 成显示坐标，再 dispatch。

**关键代码**：
- `TouchInputMapper::process(const RawEvent* rawEvent)` — [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:1439`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L1439)（只有 `EV_SYN/SYN_REPORT` 才 `sync()`）
- `TouchInputMapper::sync(...)` — `:1451`；`processRawTouches(bool timeout)` — `:1510`
- `void TouchInputMapper::computeInputTransform(...)` — `:850`；`mRawToDisplay = (undoRotateInDisplay * mRawToRotatedDisplay);` — `:915`
- `void TouchInputMapper::cookPointerData()` — `:2286`；`transformed = mRawToDisplay.transform(transformed);` — `:2451`
- `NotifyMotionArgs TouchInputMapper::dispatchMotion(...)` — `:3785`
- `KeyboardInputMapper::processKey(...)` — [`frameworks/native/services/inputflinger/reader/mapper/KeyboardInputMapper.cpp:257`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/KeyboardInputMapper.cpp#L257)
- `status_t EventHub::mapKey(...)` — [`frameworks/native/services/inputflinger/reader/EventHub.cpp:1194`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1194)

**坐标变换的五步**（[`TouchInputMapper.cpp:850-916`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L850-L916)）：
1. 撤掉平移偏移 `undoOffsetInRaw`，把轴值归零；
2. `orientInRaw` 按 `orientationAware` 做定向；
3. 若 viewport 有旋转，`rotateInRaw` 在原始空间旋转；
4. `scaleRawToDisplay`：`DIRECT` 模式（触摸屏）用 `xScale/yScale` 分别缩放，`POINTER` 模式（外接画板）用 `max(xScale,yScale)` 统一缩放以免拉伸手势；
5. `undoRotateInDisplay` 把旋转撤回——InputReader 输出的是**未旋转的显示坐标系**，旋转由 WMS 侧的 `displayTransform` 再补。

这就是为什么 `windowAcceptsTouchAt`（[`InputDispatcher.cpp:549`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L549)）里要用 `displayTransform.transform(touchableRegion)`：WMS 的 bounds 在逻辑显示坐标，InputReader 的坐标在未旋转显示坐标，两边必须用同一 transform 对齐。

**按键映射**：`KeyboardInputMapper::processKey` 调 `EventHub::mapKey`（[`EventHub.cpp:1194`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1194)），顺序是 先查 `KeyCharacterMap`，再查 `KeyLayoutMap`，然后 `applyKeyRemapping`（用户自定义重映射）和 `applyKeyBehavior`；`mParameters.orientationAware` 为真时还会 `rotateKeyCode`。

**多指 ID 分配**：`void TouchInputMapper::assignPointerIds(const RawState& last, RawState& current)` — [`TouchInputMapper.cpp:3898`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L3898)。设备不报稳定 tracking id 时（`!mHavePointerIds`），用「上一个状态与当前状态各指针的欧氏距离」建最小堆做最优匹配，保持同一根手指 id 不变——这是 `ACTION_POINTER_DOWN/UP` 能正确带 index 的前提。上限由 `static constexpr size_t MAX_POINTERS = 16;` 约束（[`frameworks/native/include/input/Input.h:165`](../../../../../AOSP/aosp/frameworks/native/include/input/Input.h#L165)）。

**动作合成**：`TouchInputMapper::dispatchTouches(...)` — `:2034`，比较 `currentIdBits` 与 `lastIdBits`：相同则发 `ACTION_MOVE`，不同则拆成 up/down/move 三组分别发；单指时把 `POINTER_DOWN/POINTER_UP` 降级成 `DOWN/UP`（`dispatchMotion` 内 `changedId >= 0 && pointerCount == 1` 分支，`:3813` 附近）。

**手势识别**：`frameworks/native/services/inputflinger/reader/` 里没有通用手势识别器。多指手势（pinch/swipe/fling）在 `TouchpadInputMapper` 里交给 `GestureConverter`：`mGestureConverter.handleGesture(...)`（[`frameworks/native/services/inputflinger/reader/mapper/TouchpadInputMapper.cpp:524`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchpadInputMapper.cpp#L524)；实现见 [`GestureConverter.cpp:471`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/gestures/GestureConverter.cpp#L471) 的 `handleMultiFingerSwipe`、`:562` 的 `handlePinch`）。触摸屏本身不做手势识别，手势由应用侧（`ScaleGestureDetector` 等）或 SystemUI 的 `EdgeBackGestureHandler` 完成。

### 3.4 事件进入 Dispatcher：两条 notify 入口

**做什么**：Reader 在锁外把 `NotifyArgs` 沿链推给 Dispatcher，Dispatcher 做 policy 拦截、入 `mInboundQueue`，然后 `wake()` 自己的 looper。

**关键代码**：
- `for (const NotifyArgs& args : notifyArgs) { mNextListener.notify(args); }` — [`frameworks/native/services/inputflinger/reader/InputReader.cpp:174`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L174)（`:167-173` 注释：必须在锁外 flush，否则可能死锁）
- `void InputDispatcher::notifyKey(const NotifyKeyArgs& args)` — [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:4393`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4393)
- `void InputDispatcher::notifyMotion(const NotifyMotionArgs& args)` — `:4474`
- `bool InputDispatcher::enqueueInboundEventLocked(...)` — `:1266`
- `mLatencyTracker.trackListener(...)` — `:4595`

**为什么这样设计**：`notifyKey/notifyMotion` 在 **InputReader 线程**上被调用，但只做「拦截 + 入队 + 唤醒」，真正的派发决策在 **InputDispatcher 线程**的 `dispatchOnce` 里。这样派发决策的临界区（`mLock` 保护的 `mInboundQueue`、`mTouchStatesByDisplay`、`mConnectionsByToken`）只被一条线程写，几乎不用考虑并发。

`POLICY_FLAG_PASS_TO_USER` 由 `interceptKeyBeforeQueueing`（`:4434` 调用）决定；`notifyMotion` 还有补偿逻辑（`:4521` 附近）：即使 policy 没给 `PASS_TO_USER`，只要该设备当前有 touching/hovering 指针就强制补上，保证一笔手势不会半路断掉。

### 3.5 触摸目标查找算法（必答问题 3）

**做什么**：指针类事件走 `findTouchedWindowTargetsLocked`，非指针（轨迹球等）和按键走 `findFocusedWindowTargetLocked`。

**关键代码**：
- `bool InputDispatcher::dispatchMotionLocked(...)` — [`InputDispatcher.cpp:1938`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1938)（`isPointerEvent` 分流）
- `InputDispatcher::findTouchedWindowTargetsLocked(...)` — `:2309`；`findTouchedWindowAtLocked(...)` — `:1355`
- `bool windowAcceptsTouchAt(...)` — `:549`；`bool shouldSplitTouch(...)` — `:752`；`resolveTouchedPosition(...)` — `:626`
- `bool InputDispatcher::isWindowObscuredAtPointLocked(...)` — `:3142`
- `sp<WindowInfoHandle> InputDispatcher::findFocusedWindowTargetLocked(...)` — `:2194`
- `FocusResolver::isTokenFocusable(...)` — [`frameworks/native/services/inputflinger/dispatcher/FocusResolver.cpp:158`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/FocusResolver.cpp#L158)

**算法**（触摸）：
1. `resolveTouchedPosition` 取动作指针的 `(x, y)`；鼠标取 `xCursorPosition/yCursorPosition`（鼠标永远发给光标位置）。
2. `isDown = DOWN || (POINTER_DOWN && !wasDown)`，`newGesture = isDown || SCROLL || HOVER_ENTER || HOVER_MOVE`。
3. 仅新手势做命中测试：`findTouchedWindowAtLocked` **按窗口 Z 序从前往后**遍历 `getWindowHandlesLocked(displayId)`，第一个满足 `windowAcceptsTouchAt` 的就是目标。
4. `windowAcceptsTouchAt` 四条件全过才算命中：`displayId` 匹配、非 `NOT_VISIBLE`、非 `NOT_TOUCHABLE`（stylus 拦截窗例外）、点落在 `touchableRegion` 内（region 与点都用 `displayTransform` 变换后比较，并用 `std::floor` 处理右/下边界开区间）。
5. 没命中：退化为 `tempTouchState.getFirstForegroundWindowHandle()`（`:2387` 附近），即「本 display 第一个前台窗口」；仍没有就 `InputEventInjectionResult::FAILED` 并打 `Dropping event because there is no touchable window at (x, y)`。
6. 命中后按 `isSplit` 决定是否加 `InputTarget::Flags::SPLIT`；`isWindowObscuredAtPointLocked` 决定 `WINDOW_IS_OBSCURED` / `WINDOW_IS_PARTIALLY_OBSCURED`（影响 `MotionEvent.FLAG_WINDOW_IS_OBSCURED`，用于防点击劫持）。
7. `addWindowTargetLocked`（`:2897`）按 token 去重后加入 `inputTargets`；`addGlobalMonitoringTargetsLocked`（`:2988`）追加全局 monitor。

**焦点（按键）**：
- `findFocusedWindowTargetLocked` 先取 `getFocusedWindowHandleLocked(displayId)` 与 `mFocusedApplicationHandlesByDisplay`。
- 两者都空 → 丢事件（`Dropping %s event because there is no focused window or focused application`）。
- 有 app 无 window → 启动「无焦点窗口 ANR 计时」`mNoFocusedWindowTimeoutTime` 并返回 `PENDING`；超时后 `processNoFocusedWindowAnrLocked`（`:954`）。
- 有 window 且带 `PAUSE_DISPATCHING` → `PENDING`（paused 窗口）。
- 按键还要 `shouldWaitToSendKeyLocked`（`:2163`）：若 `mAnrTracker` 非空说明还有前序 motion 未 ack，等最多 `KEY_WAITING_FOR_EVENTS_TIMEOUT`（500ms，[`InputDispatcherPolicyInterface.h:143`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/include/InputDispatcherPolicyInterface.h#L143)）——防止「点按钮开新窗口后立刻打键盘，按键落到旧窗口」。

`FocusResolver::isTokenFocusable`（[`FocusResolver.cpp:158`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/FocusResolver.cpp#L158)）返回四态：`OK` / `NO_WINDOW` / `NOT_FOCUSABLE` / `NOT_VISIBLE`。同一 token 下所有窗口都 `NOT_VISIBLE` 时不能持焦点。

### 3.6 跨进程投递：socketpair 与谁持有 fd（必答问题 4）

**做什么**：窗口创建时 WMS 向 InputDispatcher 要一对 channel，服务端留在 system_server，客户端 fd 经 Binder 传给应用。

**关键代码**：
- `win.openInputChannel(outInputChannel);` — [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:1682`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L1682)
- `void WindowState.openInputChannel(...)` — [`frameworks/base/services/core/java/com/android/server/wm/WindowState.java:2597`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowState.java#L2597)
- `InputDispatcher::createInputChannel(const std::string& name)` — [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:5951`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L5951)
- `InputChannel::openInputChannelPair(...)` — [`frameworks/native/libs/input/InputTransport.cpp:432`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L432)；`if (socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sockets))` — `:436`
- `static const size_t SOCKET_BUFFER_SIZE = 32 * 1024;` — `:124`；`void InputChannel::copyTo(...)` — `:581`；`dupChannelFd(int fd)` — `:98`
- `InputChannel::sendMessage(...)` — `:463`；`receiveMessage(...)` — `:502`

**fd 归属**：
- `socketpair` 得到 `sockets[0]`（server）+ `sockets[1]`（client），共享同一个 `BBinder` token。
- **server 端 fd 由 InputDispatcher 持有**：`createInputChannel` 把 server channel 包进 `Connection`，并 `mLooper->addFd(fd, 0, ALOOPER_EVENT_INPUT, ...)` 挂到 Dispatcher 的 looper 上（[`InputDispatcher.cpp:5974`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L5974) 附近），用来收 ack。
- **client 端 fd 经 Binder 传给应用**：`WindowState.openInputChannel` 拿到后 `mInputChannel.copyTo(outInputChannel)`，`copyTo` 里 `outChannel.fd.reset(dupChannelFd(fd.get()))` 做了一次 `dup`——所以是**跨进程 dup 后的两个 fd**，不是共享同一 fd 号。
- 缓冲区刻意调到 32KB（[`InputTransport.cpp:117-123`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L117-L123) 注释：默认 128KB 太大，32KB 够放几十个大号多指事件），这样「应用卡住」时 pipe 更快写满，更早触发 `WOULD_BLOCK` → waitQueue 堆积 → ANR 计时。

**应用侧接收**：
- `public InputEventReceiver(InputChannel inputChannel, Looper looper)` — [`frameworks/base/core/java/android/view/InputEventReceiver.java:70`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/InputEventReceiver.java#L70)
- `static jlong nativeInit(...)` — [`frameworks/base/core/jni/android_view_InputEventReceiver.cpp:516`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_view_InputEventReceiver.cpp#L516)
- `status_t NativeInputEventReceiver::initialize()` — `:155`；`setFdEvents(int events)` — `:201`（`mMessageQueue->getLooper()->addFd(fd, 0, events, this, nullptr)`）
- `int NativeInputEventReceiver::handleEvent(...)` — `:280`；`consumeEvents(...)` — `:317`；`InputConsumer::consume(...)` — [`InputTransport.cpp:857`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L857)
- `status_t NativeInputEventReceiver::finishInputEvent(uint32_t seq, bool handled)` — `:168`
- `final class WindowInputEventReceiver extends InputEventReceiver` — [`frameworks/base/core/java/android/view/ViewRootImpl.java:9942`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9942)；`onInputEvent(InputEvent event)` — `:9948`

关键点：**fd 挂在应用主线程 Looper 上**（`Looper.myLooper()`，[`ViewRootImpl.java:1591`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1591) 构造时传入），所以 `onInputEvent` 天然在主线程执行，应用不需自己做线程切换。ack 走反方向：`finishInputEvent` 把 `Finish{seq, handled}` 推进 `mOutboundQueue`，由 `processOutboundEvents()`（`:230`）批量 `send` 回去，避免每次 ack 一次系统调用。

### 3.7 应用侧处理与 vsync 同步（必答问题 6）

**做什么**：`onInputEvent` 只是入队，真正处理在 `doProcessInputEvents`，而「什么时候处理」由 `Choreographer` 的 `CALLBACK_INPUT` 决定。

**关键代码**：
- `public void enqueueInputEvent(InputEvent event)` — [`ViewRootImpl.java:9707`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9707)；`scheduleProcessInputEvents()` — `:9753`；`doProcessInputEvents()` — `:9762`
- `private void deliverInputEvent(QueuedInputEvent q)` — `:9789`；`public final void deliver(QueuedInputEvent q)` — `:6714`（InputStage 链）；`finishInputEvent(QueuedInputEvent q)` — `:9836`
- `void scheduleConsumeBatchedInput()` — `:9894`；`boolean doConsumeBatchedInput(long frameTimeNanos)` — `:9923`
- `public static final int CALLBACK_INPUT = 0;` — [`frameworks/base/core/java/android/view/Choreographer.java:229`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L229)
- `void doFrame(long frameTimeNanos, int frame, ...)` — [`Choreographer.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L846)；`doCallbacks(Choreographer.CALLBACK_INPUT, frameIntervalNanos);` — `:938`

**InputStage 链**（[`ViewRootImpl.java:1619-1631`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1619-L1631)）：`NativePreImeInputStage → ViewPreImeInputStage → ImeInputStage → EarlyPostImeInputStage → NativePostImeInputStage → ViewPostImeInputStage → SyntheticInputStage → finishInputEvent`。`mFirstPostImeInputStage = earlyPostImeStage` 用于跳过 IME 的事件（`q.shouldSkipIme()`）。

**为什么要卡在 vsync 前**：
1. **一帧只做一次布局/绘制**。120Hz 屏每秒 120 个 MOVE，但屏幕只有 60/120Hz。若每个 MOVE 都立刻 `performTraversals`，UI 线程会被输入淹没。把 MOVE 攒进 batch，在 `CALLBACK_INPUT` 里一次性消费（`doConsumeBatchedInput`），同一帧的 `CALLBACK_ANIMATION`/`CALLBACK_TRAVERSAL` 紧接着跑，一次 traversal 就把新位置画出来。
2. **`CALLBACK_INPUT` 在 `CALLBACK_ANIMATION` 与 `CALLBACK_TRAVERSAL` 之前**（[`Choreographer.java:938-945`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L938-L945)），保证「处理输入 → 动画用上新状态 → 绘制」的顺序。若输入在 traversal 之后到，只能等下一帧，多一帧延迟。
3. **`RESAMPLE_LATENCY = 5ms`**（[`InputTransport.cpp:131`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L131)）：`InputConsumer::consumeBatch`（`:1030`）里 `sampleTime = frameTime - 5ms`，再用 `resampleTouchState` 在相邻采样点间插值/外推。故意「回退 5ms」是为了拿到「vsync 时刻应有的位置」而非「最近一个采样点」，让画面与手指同步，减少位置抖动。

**input latency 的组成**：`FrameInfo` 的 `HANDLE_INPUT_START`、`ANIMATION_START`、`PERFORM_TRAVERSALS_START`、`DRAW_START` 四个时间戳（[`frameworks/base/graphics/java/android/graphics/FrameInfo.java:76`](../../../../../AOSP/aosp/frameworks/base/graphics/java/android/graphics/FrameInfo.java#L76) 起）配合 `INPUT_EVENT_ID`，可算出「内核时间戳 → 派发 → 应用消费 → 处理 → 绘制 → 上屏」每段耗时。Dispatcher 侧对应 `LatencyTracker`：`trackListener`（[`LatencyTracker.cpp:70`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/LatencyTracker.cpp#L70)）、`trackFinishedEvent`（`:110`）、`trackGraphicsLatency`（`:141`）拼成完整时间线；`ViewRootImpl.InputMetricsListener`（`:10022`）在帧呈现后回报。

### 3.8 ANR 输入超时（必答问题 5）

**做什么**：事件 publish 后进 `Connection::waitQueue`，同时把 `timeoutTime` 插进 `AnrTracker`；`dispatchOnce` 每轮都问 `processAnrsLocked` 下次该醒的时间。

**关键代码**：
- `const std::chrono::duration DEFAULT_INPUT_DISPATCHING_TIMEOUT = ...` — [`InputDispatcher.cpp:119`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L119)
- `constexpr nsecs_t SLOW_EVENT_PROCESSING_WARNING_TIMEOUT = 2000 * 1000000LL; // 2sec` — `:129`
- `InputDispatcher::getDispatchingTimeoutLocked(...)` — `:1015`；`nsecs_t InputDispatcher::processAnrsLocked()` — `:980`；`processNoFocusedWindowAnrLocked()` — `:954`
- `mAnrTracker.insert(timeoutTime, connection->getToken());` — `:3831`
- `void InputDispatcher::onAnrLocked(const std::shared_ptr<Connection>& connection)` — `:6327`；`processConnectionUnresponsiveLocked(...)` — `:6450`；`updateLastAnrStateLocked(...)` — `:6386`
- `std::multiset<std::pair<nsecs_t, sp<IBinder>>> mAnrTimeouts;` — [`AnrTracker.h:54`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/AnrTracker.h#L54)
- `bool InputDispatcherPolicyInterface::isStaleEvent(...)` — [`InputDispatcherPolicyInterface.h:128`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/include/InputDispatcherPolicyInterface.h#L128)

**阈值**：
- 主阈值 **5000ms**：`UNMULTIPLIED_DEFAULT_DISPATCHING_TIMEOUT_MILLIS = 5000`（[`frameworks/native/libs/input/android/os/IInputConstants.aidl:26`](../../../../../AOSP/aosp/frameworks/native/libs/input/android/os/IInputConstants.aidl#L26)）× `HwTimeoutMultiplier()`（[`system/libbase/include/android-base/properties.h:161`](../../../../../AOSP/aosp/system/libbase/include/android-base/properties.h#L161)，读 `ro.hw_timeout_multiplier`，默认 1）。
- 窗口可覆盖：`getDispatchingTimeoutLocked` 优先用 `window->getDispatchingTimeout(DEFAULT_INPUT_DISPATCHING_TIMEOUT)`，即 WMS 下发的 `dispatchingTimeoutMillis`（由 `InputMonitor.populateInputWindowHandle` 里的 `setDispatchingTimeoutMillis` 设置，[`frameworks/base/services/core/java/com/android/server/wm/InputMonitor.java:256`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/InputMonitor.java#L256)）。Monitor 用 `mMonitorDispatchingTimeout`（构造时等于默认值，[`InputDispatcher.cpp:855`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L855)）。
- **stale 阈值 10s**：`isStaleEvent` 里 `10s * HwTimeoutMultiplier()`，超过就丢（调用点 `:1213`）。motion 有例外：正在进行的笔画不丢（`:1160-1170`）。
- **慢事件告警 2s**：`SLOW_EVENT_PROCESSING_WARNING_TIMEOUT`，只打日志不 ANR（`:6253` 附近 `"%s spent %dms processing %s"`）。

**日志特征**（按出现顺序）：
1. `Window <name> is unresponsive: <channel> is not responding. Waited <N>ms for <event>`（reason 拼装在 `:6349`，打印在 `:6460`）。Monitor 版本是 `Monitor <name> is unresponsive: ...`（`:6455`）。
2. `Canceling events for <channel> because it is unresponsive`（`:2101` 附近，`cancelEventsForAnrLocked`）。
3. WMS：`ANR in <activity>.  Reason: <reason>`（[`frameworks/base/services/core/java/com/android/server/wm/AnrController.java:117`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/AnrController.java#L117) 附近）。
4. 最终 reason：`Input dispatching timed out (<reason>).`（[`frameworks/base/services/core/java/com/android/server/wm/InputManagerCallback.java:365`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/InputManagerCallback.java#L365)，由 `timeoutMessage` 生成）。若 surface 卡在 fence 上会追加 `... stuck due to an unsignaled fence ... potentially indicates a GPU hang`（同文件 `:372` 附近）。
5. AMS：走 `boolean inputDispatchingTimedOut(ProcessRecord proc, ...)`（[`ActivityManagerService.java:19528`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L19528)）→ `mAnrHelper.appNotResponding(...)` → `ProcessErrorStateRecord` 打 `ANR in <proc>`（[`ProcessErrorStateRecord.java:436`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessErrorStateRecord.java#L436)）。
6. 另一条独立路径：「有 focused app 但无 focused window」→ `onAnrLocked(application)`，reason `<app> does not have a focused window`（`:6362` 附近），日志 `Waiting because no window has focus but <app> may eventually add a window ...`（`:2229` 附近）。

**为什么用 multiset**：`AnrTracker` 用 `std::multiset<pair<timeoutTime, token>>`，`firstTimeout()`（[`AnrTracker.cpp:58`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/AnrTracker.cpp#L58)）O(1) 取最早到期者。同一 connection 可能有多条事件排队，每条 `timeoutTime` 不同（`dispatchEntry->timeoutTime = currentTime + timeout`，`:3708`），故允许重复 key。`dispatchOnce` 里 `nextWakeupTime = std::min(nextWakeupTime, nextAnrCheck)`（`:930`），保证 looper 一定在 ANR 到期时醒来。ack 回来时 `doDispatchCycleFinishedCommand`（`:6235`）从 `waitQueue` 找 seq 对应条目，算 `eventDuration = finishTime - deliveryTime`，超 2s 打慢事件日志，然后 `trackFinishedEvent(...)`，并把 connection 标记回 responsive。

### 3.9 手势导航 / 多指 / 注入事件（必答问题 7）

**手势导航（三段式）**：
1. **建 spy window**：`monitorGestureInput`（[`InputManagerService.java:769`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L769)）→ `createSpyWindowGestureMonitor`（`:729`），后者 `createInputChannel(name)`（`:809`）再 `monitorToken.linkToDeath(...)`。名字前缀固定 `"[Gesture Monitor] "`。SystemUI 侧：`mInputMonitor = new InputMonitorCompat("edge-swipe", mDisplayId);`（[`EdgeBackGestureHandler.java:669`](../../../../../AOSP/aosp/frameworks/base/packages/SystemUI/src/com/android/systemui/navigationbar/gestural/EdgeBackGestureHandler.java#L669)）。
2. **并行收事件**：spy window 在 `findTouchedWindowAtLocked` 里不是「第一个命中就返回」，而是被 `findTouchedSpyWindowsAtLocked`（[`InputDispatcher.cpp:1396`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1396)）单独收集。所以边缘滑动时，手势区内的 spy window 与下面的应用窗口**同时**收到事件。`shouldSplitTouch`（`:752`）显式 `continue` 掉 spy 窗口，避免 spy 影响手势拆分判定。
3. **抢指针（pilfer）**：确认是返回手势后 `mInputMonitor.pilferPointers();`（[`EdgeBackGestureHandler.java:1114`](../../../../../AOSP/aosp/frameworks/base/packages/SystemUI/src/com/android/systemui/navigationbar/gestural/EdgeBackGestureHandler.java#L1114)）→ `InputManagerService.pilferPointers`（`:2167`）→ `InputDispatcher::pilferPointersLocked`（`:6091`）。它对**其他**所有 touched window 合成 `ACTION_CANCEL`（reason `"input channel stole pointer stream"`），然后把这根指针的后续事件只发给请求者。应用会收到 CANCEL，手势不会「泄漏」成应用内滑动。

**多指**：
- Reader 侧：`assignPointerIds`（`:3898`）保证 id 稳定；`dispatchTouches`（`:2034`）把一次 `SYN_REPORT` 内的多指变化拆成多个 `NotifyMotionArgs`。
- Dispatcher 侧：`TouchState`（`std::vector<TouchedWindow> windows`，[`TouchState.h:33`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/TouchState.h#L33)）记录「哪个窗口持有哪些 pointerId」。`isSplit` 为真时给 target 加 `SPLIT` flag，`prepareDispatchCycleLocked`（`:3275`）发现 `inputTarget.getPointerIds().count() != originalMotionEntry.getPointerCount()` 就调 `splitMotionEvent` 拆事件——这就是「`FLAG_SPLIT_TOUCH` 窗口只收到落在自己区域内的那根手指」的实现。
- 一个 `ACTION_POINTER_DOWN` 可能因初始指针都没落在可触摸窗口而降级成 `ACTION_DOWN`（`:2345` 附近注释）。

**注入事件**：
- Java：`injectInputEventToTarget(InputEvent event, int mode, int targetUid)`（[`InputManagerService.java:897`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L897)），需 `INJECT_EVENTS` 权限；超时 `INJECTION_TIMEOUT_MILLIS = 30 * 1000`（`:329`）。`adb shell input tap/swipe/text/keyevent` 走 `InputShellCommand.injectInputEvent`（[`InputShellCommand.java:137`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputShellCommand.java#L137)）→ `InputManagerGlobal.injectInputEvent`。
- Native：`InputEventInjectionResult InputDispatcher::injectInputEvent(...)` — [`InputDispatcher.cpp:4702`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4702)。
  - **不经过 InputReader**：直接构造 `KeyEntry`/`MotionEntry`，`policyFlags |= POLICY_FLAG_INJECTED | POLICY_FLAG_TRUSTED`（`:4722`）。
  - **deviceId 强制为 `VIRTUAL_KEYBOARD_ID`**，除非带 `POLICY_FLAG_FILTERED`（过了 InputFilter）才保留原 deviceId（`:4728` 附近注释）。
  - 仍会调 `interceptKeyBeforeQueueing` / `interceptMotionBeforeQueueing`（除非已被 filter 过），所以注入的 HOME 键照样被 policy 拦。
  - 仍走完整的 `findTouchedWindowTargetsLocked` / 焦点查找，受「窗口存在性」约束；`verifyTargetedInjection` 校验 `targetUid` 与窗口 owner 是否一致，不一致返回 `TARGET_MISMATCH`。
  - `syncMode`：`NONE`（异步，立即返回 SUCCEEDED）、`WAIT_FOR_RESULT`（等到算出目标窗口）、`WAIT_FOR_FINISHED`（等到应用 ack）。等待用 `mInjectionResultAvailable` / `mInjectionSyncFinished` 条件变量，超时 `TIMED_OUT`（`:4895-4925`）。
  - 一次注入的 history samples 被拆成多条 `MotionEntry`（`:4840` 附近），保证应用侧看到完整轨迹。

### 3.10 事件与窗口信息的解耦（H-RENDER-TO-INPUT 的落点）

**做什么**：InputDispatcher 自己不算窗口可见性，完全信任 SurfaceFlinger 推来的 `WindowInfosUpdate`。

**关键代码**：
- `void SurfaceFlinger::updateInputFlinger(VsyncId vsyncId, TimePoint frameTime)` — [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:3997`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L3997)；`buildWindowInfos(...)` — `:4088`
- `WindowInfo Layer::fillInputInfo(const InputDisplayArgs& displayArgs)` — [`frameworks/native/services/surfaceflinger/Layer.cpp:2536`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2536)
- `info.setInputConfig(WindowInfo::InputConfig::NOT_VISIBLE, !isVisibleForInput());` — [`Layer.cpp:2560`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2560)；`virtual bool isVisibleForInput() const` — [`Layer.h:384`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.h#L384)
- `NOT_VISIBLE = 1 << 1` — [`frameworks/native/libs/input/android/os/InputConfig.aidl:42`](../../../../../AOSP/aosp/frameworks/native/libs/input/android/os/InputConfig.aidl#L42)
- `void InputDispatcher::onWindowInfosChanged(const gui::WindowInfosUpdate& update)` — [`InputDispatcher.cpp:6857`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6857)；`setInputWindowsLocked(...)` — `:5238`；`addWindowInfosListener` — `:869`

**链路**：`updateInputFlinger` 在 **vsync 之后、合成的帧时间点**收集 `windowInfos`，用 `BackgroundExecutor` 异步投给 `WindowInfosListenerInvoker::windowInfosChanged`，最终到 `InputDispatcher::onWindowInfosChanged`。带 `vsyncId` 与 `frameTime`，dispatcher 记录 `mWindowInfosVsyncId`（[`InputDispatcher.h:214`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.h#L214)），并检查 `if (update.vsyncId < mWindowInfosVsyncId)` 报 `Received out of order window infos update`（`:6893`）。

`isVisibleForInput()` 语义很关键（[`Layer.h:384`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.h#L384) 注释）：对**有 input info 的 layer** 用 `canReceiveInput()`（策略可见性），对**仅用于遮挡检测的 layer** 用真实 `isVisible()`。注释说明这是兼容性考虑——允许「还没提交 buffer」的窗口先收输入，否则冷启动时第一批点击会丢。

handoff 就在这里：FLOW-05 保证「窗口可见 + 有已提交帧」，FLOW-06 从 `onWindowInfosChanged` 接住，此后该窗口才可能被 `findTouchedWindowAtLocked` 命中。

## 4. 关键数据结构 / 线程模型

### 4.1 线程模型

| 线程 | 创建位置 | 优先级 | 主循环 | 阻塞在 |
| --- | --- | --- | --- | --- |
| **InputReader** | `InputReader::start()`（[`InputReader.cpp:94`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L94)）→ `InputThread`（[`InputThread.cpp:42`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputThread.cpp#L42)） | `ANDROID_PRIORITY_URGENT_DISPLAY`（[`InputThread.cpp:45`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputThread.cpp#L45)） | `InputReader::loopOnce()`（[`InputReader.cpp:112`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L112)） | `epoll_wait`（[`EventHub.cpp:2081`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2081)） |
| **InputDispatcher** | `InputDispatcher::start()`（[`InputDispatcher.cpp:894`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L894)）→ `InputThread` | 同上 | `InputDispatcher::dispatchOnce()`（[`InputDispatcher.cpp:912`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L912)） | `mLooper->pollOnce(timeoutMillis)` |
| **App UI 线程** | 应用进程 `ActivityThread.main` 建 Looper | 普通 | `Looper.loop()` | `epoll_wait` on MessageQueue，输入 fd 由 `setFdEvents` 挂上（[`frameworks/base/core/jni/android_view_InputEventReceiver.cpp:201`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_view_InputEventReceiver.cpp#L201)） |

**锁与临界区**：
- `InputReader::mLock`：保护 `mDevices`、`mPendingArgs`、`mNextTimeout`。`loopOnce` 里**三进三出**：算 timeout 时拿一次、处理事件时拿一次、flush 时**必须不持有**（[`InputReader.cpp:167-173`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L167-L173) 注释解释原因：listener 会回调 WMS，WMS 又可能回调 reader，持锁必死锁）。
- `InputDispatcher::mLock`：保护几乎全部状态（`mInboundQueue`、`mConnectionsByToken`、`mTouchStatesByDisplay`、`mAnrTracker`）。`notifyKey/notifyMotion` 在 Reader 线程上也要拿这把锁，但只做入队。
- `EventHub::mLock`：保护 `mDevices` 与 epoll 状态。`getEvents` 在 `epoll_wait` 前**主动 unlock**（[`EventHub.cpp:2079`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2079)），因为 `epoll_wait` 可能阻塞很久。

### 4.2 关键数据结构

| 结构 | 位置 | 作用 |
| --- | --- | --- |
| `RawEvent{when, readTime, deviceId, type, code, value}` | `EventHub::getEvents` 产出 | 内核事件的直接投影，`when` 来自内核时间戳 |
| `InputDevice` + `mMappers` | [`InputDevice.cpp:342`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputDevice.cpp#L342) 的 `for_each_mapper_in_subdevice` | 一个物理设备可能对应多个 eventN，每个 mapper 处理自己能识别的 code |
| `RawPointerData` / `CookedPointerData` | `TouchInputMapper` | raw 是设备坐标 + tracking id，cooked 是显示坐标 + 全轴 `PointerCoords` |
| `NotifyMotionArgs` | [`TouchInputMapper.cpp:3785`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L3785) 构造 | Reader→Dispatcher 的 motion 载体 |
| `EventEntry`（`KeyEntry`/`MotionEntry`/`FocusEntry`/`DragEntry`） | `Entry.h` | Dispatcher 内部事件表示，带 `dispatchInProgress`、`injectionState`、`traceTracker` |
| `Connection` | `Connection.h` | dispatcher 侧通道状态：`InputPublisher inputPublisher`（`:46`）、`outboundQueue`（`:55`）、`waitQueue`（`:59`）、`responsive` |
| `TouchState` | [`TouchState.h:33`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/TouchState.h#L33) | 每 display 一份，`windows` 记录每个 `TouchedWindow` 持有的 pointerId 与 target flags |
| `AnrTracker` | [`AnrTracker.h:54`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/AnrTracker.h#L54) | `multiset<(timeoutTime, token)>`，`firstTimeout()` 取最近到期 |
| `FocusResolver` | `FocusResolver.cpp` | 维护每 display 的焦点窗口与请求栈 |
| `LatencyTracker` | `LatencyTracker.cpp` | 按 `inputEventId` 汇总三段时间线 |
| `InputChannel` | `InputTransport.cpp` | 持有一个 fd + 一个 `BBinder` token，`sendMessage`/`receiveMessage` 是唯一出入口 |
| `InputConsumer` / `InputPublisher` | `InputTransport.cpp` | client / server 侧编解码器，`consumeBatch` 做重采样 |

### 4.3 队列模型（为什么需要三个队列）

`Connection` 上有**两个**队列：`outboundQueue`（待 publish）和 `waitQueue`（已 publish、等 ack）。`prepareDispatchCycleLocked`（`:3275`）→ `enqueueDispatchEntryLocked`（`:3362`）入 `outboundQueue`；`startDispatchCycleLocked`（`:3695`）循环 publish，成功一个就移到 `waitQueue` 并在 `:3831` 插 ANR 计时，遇 `WOULD_BLOCK` 就停（pipe 满）；ack 回来走 `finishDispatchCycleLocked`（`:3876`）→ `doDispatchCycleFinishedCommand`（`:6235`）出队。第三个是 `mInboundQueue`（`:1266`），Reader→Dispatcher 的解耦缓冲；`shouldPruneInboundQueueLocked`（`:1221`）在「焦点应用无响应、用户点了别的应用」时把该 DOWN 之前的事件标记为 `mNextUnblockedEvent` 快速丢弃。

## 5. 排查手段

### 5.1 看原始事件
```bash
adb shell getevent -lt /dev/input/event2      # -l 打标签, -t 打时间戳
adb shell getevent -p                          # 列设备能力（ABS_MT_* 范围）
```
`getevent` 源码在 `system/core/toolbox/getevent.c`，`print_event`（`:210`）把 `type/code/value` 翻成 `EV_ABS/ABS_MT_POSITION_X` 这种可读标签。**这是判断「硬件有没有报点」的唯一可靠手段**——`getevent` 没有就说明问题在驱动/硬件，不用往下查。`getevent` 看到的 `ABS_MT_POSITION_X` 原始范围（如 0~4095）就是 `TouchInputMapper` 做 `mRawToDisplay` 变换的输入域。

### 5.2 看子系统状态
```bash
adb shell dumpsys input
```
入口 `public void dump(FileDescriptor fd, PrintWriter pw, String[] args)`（[`InputManagerService.java:2198`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L2198)）→ `mNative.dump()` → `void InputManager::dump(std::string& dump)`（[`InputManager.cpp:243`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L243)），依次 dump reader / blocker / choreographer / processor / collector / dispatcher。

重点看：
- `Input Reader State (Nums of device: N):` — [`InputReader.cpp:932`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L932) 起，含每设备 mapper 配置（`Touch Input Mapper (mode - DIRECT):`）与 `RawToDisplay Transform`。
- `Input Dispatcher State:` — [`InputDispatcher.cpp:6701`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6701) → `dumpDispatchStateLocked`（`:5759`）：`FocusedApplications`（含 `dispatchingTimeout`）、`FocusedWindows`、`TouchStatesByDisplay`、`Windows` 列表（每个窗口的 `inputConfig`、`touchableRegion`、`frame`）、`Global monitors`。
- **`Input Dispatcher State at time of last ANR:`**（`:6708`）——ANR 现场快照，由 `updateLastAnrStateLocked`（`:6386`）在 ANR 时抓取，含 `Time / Reason / Window` 与完整 dispatch 状态。

### 5.3 trace 与日志开关
```bash
adb shell atrace -t 10 input view wm gfx sched -b 32768 > /tmp/trace
```
`input` 类别对应 `ATRACE_TAG_INPUT`（[`frameworks/native/cmds/atrace/atrace.cpp:108`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L108)），值为 `(1<<2)`（[`system/core/include/cutils/trace.h:53`](../../../../../AOSP/aosp/system/core/include/cutils/trace.h#L53)）。Dispatcher 与 InputTransport 都 `#define ATRACE_TAG ATRACE_TAG_INPUT`，所以能看到 `dispatchOnceInnerLocked`、`prepareDispatchCycleLocked(...)`、`sendMessage(inputChannel=..., seq=...)`、`receiveMessage(...)` 等切片。应用侧用 `view` 类别看 `deliverInputEvent src=0x... eventTimeNano=... id=0x...`（[`ViewRootImpl.java:9791`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9791) 附近）与 `Choreographer#doFrame <vsyncId>`（[`Choreographer.java:855`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L855)）。

Perfetto 侧还有更细的输入事件流（`InputTracer` + `PerfettoBackend`，`frameworks/native/services/inputflinger/dispatcher/trace/`），但受 `isInputTracingEnabled()` 限制——只在 `ro.build.type` 为 `userdebug`/`eng` 且 `enable_input_event_tracing` flag 打开时可用（[`InputDispatcher.cpp:83`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L83)）。

日志开关：
```bash
adb shell setprop log.tag.InputDispatcherInboundEvent DEBUG
adb shell setprop log.tag.InputDispatcherOutboundEvent DEBUG
adb shell setprop log.tag.InputDispatcher DEBUG
adb shell setprop log.tag.InputTransport DEBUG
```
`debugInboundEventDetails()`（[`DebugConfig.cpp:30`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/DebugConfig.cpp#L30)）读 `log.tag.InputDispatcherInboundEvent`；user 版本需重启才生效。

### 5.4 结构化事件日志（event log）
`frameworks/native/services/inputflinger/dispatcher/EventLogTags.logtags:38` 定义 `62000 input_interaction (windows|4)`、`62001 input_focus (window|3),(reason|3)`、`62003 input_cancel (window|3),(reason|3)`。用 `adb logcat -b events | grep input_` 看。`input_focus` 直接回答「焦点何时、因何而换」，比读代码猜 `FocusResolver` 快。`input_cancel` 的 reason 会写明是 `input channel stole pointer stream`（被 pilfer）、`application not responding`（ANR）还是 `touched window was removed`。

### 5.5 常见症状对照

| 症状 | 先查什么 | 判据 |
| --- | --- | --- |
| 完全不响应 | `getevent` | 有事件 → 问题在 Reader 之后；无事件 → 驱动/硬件 |
| 点击位置偏 | `dumpsys input` 的 `RawToDisplay Transform` + `Viewport` | 变换矩阵或 viewport 旋转不对 |
| 点击被别的窗口吃掉 | `dumpsys input` 的 `Windows:` 列表 | 看 Z 序靠前窗口的 `touchableRegion` 与 `inputConfig` |
| 点击被拒（防劫持） | logcat 搜 `Untrusted touch due to occlusion` | `isTouchTrustedLocked`（[`InputDispatcher.cpp:3125`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L3125) 附近）判定 |
| 滑动被中途 CANCEL | `logcat -b events \| grep input_cancel` | reason 是 `stole pointer stream` = 手势导航 pilfer |
| ANR | `dumpsys input` 末尾的 `State at time of last ANR` | 看 `waitQueue` 堆了哪些事件、窗口是谁 |
| 按键丢 | `logcat \| grep "Dropping.*event"` | 可能是 `no focused window or focused application` |
| 事件延迟高 | `atrace input view` + FrameInfo | 对比 `eventTimeNano` 与 `Choreographer#doFrame` 的 vsync 时间 |
| `SYN_DROPPED` | logcat 搜 `Detected input event buffer overrun` | 读得太慢，内核环形缓冲溢出 |

## 6. 与其他流程的衔接

### 6.1 与 FLOW-05（渲染）的衔接 — `H-RENDER-TO-INPUT`（direction: in）

**上游给什么**：FLOW-05 负责让窗口「可见且有已提交帧」。具体到代码，SurfaceFlinger 在每个 vsync 的 `updateInputFlinger`（[`SurfaceFlinger.cpp:3997`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L3997)）里调 `buildWindowInfos`（`:4088`），对每个 layer 调 `Layer::fillInputInfo`（[`Layer.cpp:2536`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2536)），其中 `info.setInputConfig(WindowInfo::InputConfig::NOT_VISIBLE, !isVisibleForInput());`（[`Layer.cpp:2560`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2560)）是「可见性 → 可接收输入」的最终判定。

**我从哪接**：`InputDispatcher::onWindowInfosChanged`（[`InputDispatcher.cpp:6857`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6857)）。它把扁平的 `windowInfos` 按 `displayId` 分组，对每个 display 调 `setInputWindowsLocked`（`:5238`），后者：① 校验 `NO_INPUT_CHANNEL` 窗口 token 必须为空、spy 窗口必须是 `TRUSTED_OVERLAY`；② `updateWindowHandlesForDisplayLocked` 更新 `mWindowHandlesByDisplay`；③ `mFocusResolver.setInputWindows(displayId, windowHandles)` 重算焦点，有变化就 `onFocusChangedLocked`；④ 检查 `mTouchStatesByDisplay` 里是否有已被移除的窗口，有就合成 `ACTION_CANCEL`（reason `"touched window was removed"`）。

**关键约束**：`onWindowInfosChanged` 在 **BackgroundExecutor 线程**上被调用（[`SurfaceFlinger.cpp:4022`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L4022) 的 lambda），不是 InputDispatcher 线程。它拿 `mLock` 后直接改 `mWindowHandlesByDisplay`，再 `mLooper->wake()` 让 Dispatcher 线程重新决策。所以「窗口更新」与「事件派发」之间没有显式同步点，靠同一把 `mLock` + `mWindowInfosVsyncId` 的单调性检查。

**边界**：本文不解释 vsync 怎么分发、BufferQueue 怎么 dequeue、HWC 怎么合成——那些是 FLOW-05 的 scope。本文只保证：一旦 `NOT_VISIBLE` 被清掉且窗口进了 `mWindowHandlesByDisplay`，`findTouchedWindowAtLocked`（`:1355`）就会把它纳入候选。

### 6.2 与其他流程的（非 handoff）依赖

- **FLOW-03（Activity 启动）**：`ViewRootImpl.setView`（[`ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362)）里 `inputChannel = new InputChannel();`（`:1454`）随 `addWindow` 传给 WMS，WMS 在 [`WindowManagerService.java:1682`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L1682) 调 `win.openInputChannel(outInputChannel)`。没有窗口就没有 InputChannel，也就没有输入。
- **FLOW-04（Binder）**：`InputChannel` 的 fd **经 Binder 的 `ParcelFileDescriptor` 传**（`InputChannel::copyTo` 里 `dupChannelFd`，[`InputTransport.cpp:581`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L581)），窗口添加本身也是 Binder 调用。但**输入事件本身不走 Binder**——走 socketpair，这是刻意的：Binder 一次事务有 1MB 上限且有线程池调度开销，高频触摸事件不能承受。
- **FLOW-01/02**：InputReader/Dispatcher 线程由 `system_server`（zygote fork 出来的第一个 Java 进程）在 `InputManagerService.start()`（[`InputManagerService.java:523`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L523)）里拉起，早于任何应用进程。

### 6.3 反向依赖（本文影响谁）

应用的 `onTouchEvent` / `dispatchTouchEvent` 全部由本文链路驱动；`View.onTouchEvent` 的返回值决定 `InputStage` 走 `finish(q, true)` 还是 `finish(q, false)`，最终反映为 ack 的 `handled` 位——但 Dispatcher 不会因此丢事件，`inputDispatchingTimeout` 照常计时。ANR 判定是 AMS 的输入，本文的 `notifyWindowUnresponsive` 是触发源之一。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `DEVICE_INPUT_PATH` | [`frameworks/native/services/inputflinger/reader/EventHub.cpp:73`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L73) | `/dev/input` 常量，inotify 监听目标 |
| `processEventTimestamp` | [`frameworks/native/services/inputflinger/reader/EventHub.cpp:221`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L221) | 用内核时间戳作为延迟统计起点 |
| `EventHub::getEvents` | [`frameworks/native/services/inputflinger/reader/EventHub.cpp:1847`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1847) | 读循环主体，产出 `vector<RawEvent>` |
| `epoll_wait` | [`frameworks/native/services/inputflinger/reader/EventHub.cpp:2081`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L2081) | 阻塞点，poll 前主动放锁 |
| `EventHub::mapKey` | [`frameworks/native/services/inputflinger/reader/EventHub.cpp:1194`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/EventHub.cpp#L1194) | 扫描码 → 按键码（KCM 优先，KeyLayout 兜底） |
| `InputReader::start` | [`frameworks/native/services/inputflinger/reader/InputReader.cpp:94`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L94) | 创建 InputThread，绑定 `loopOnce` |
| `InputReader::loopOnce` | [`frameworks/native/services/inputflinger/reader/InputReader.cpp:112`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L112) | 算 timeout → getEvents → process → 锁外 flush |
| `mNextListener.notify(args)` | [`frameworks/native/services/inputflinger/reader/InputReader.cpp:174`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/InputReader.cpp#L174) | 锁外沿链下推（防死锁的关键） |
| `TouchInputMapper::computeInputTransform` | [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:850`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L850) | 五步坐标变换的总装 |
| `TouchInputMapper::process` | [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:1439`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L1439) | 仅 `SYN_REPORT` 触发 sync |
| `TouchInputMapper::cookPointerData` | [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:2286`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L2286) | 原始轴值 → 显示坐标 + 全轴 `PointerCoords` |
| `transformed = mRawToDisplay.transform(transformed)` | [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:2451`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L2451) | 坐标变换的实际执行点 |
| `TouchInputMapper::assignPointerIds` | [`frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp:3898`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/reader/mapper/TouchInputMapper.cpp#L3898) | 无 tracking id 设备的最小距离匹配 |
| `InputDispatcher::dispatchOnce` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:912`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L912) | 派发主循环：处理 → 跑命令 → 查 ANR → pollOnce |
| `dispatchOnceInnerLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:1027`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1027) | 取 `mPendingEvent`，按类型分派，判 stale |
| `notifyKey` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:4393`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4393) | 按键入队入口（policy 拦截 → filter → enqueue） |
| `notifyMotion` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:4474`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4474) | 触摸入队入口（含 PASS_TO_USER 补偿） |
| `enqueueInboundEventLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:1266`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1266) | 入 `mInboundQueue` |
| `findTouchedWindowTargetsLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:2309`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L2309) | 触摸目标查找总入口（维护 TouchState） |
| `findTouchedWindowAtLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:1355`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1355) | 前→后遍历窗口做命中测试 |
| `windowAcceptsTouchAt` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:549`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L549) | 可见/可触摸/touchableRegion 四条件判定 |
| `dispatchKeyLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:1761`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1761) | 按键派发：key repeat、policy 拦截、焦点查找 |
| `dispatchMotionLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:1938`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L1938) | 指针/非指针对 target 分流的入口 |
| `findFocusedWindowTargetLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:2194`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L2194) | 焦点窗口查找 + 无焦点 ANR 计时启动 |
| `prepareDispatchCycleLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:3275`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L3275) | 必要时拆分事件，然后入 outboundQueue |
| `mAnrTracker.insert(timeoutTime, token)` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:3831`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L3831) | 事件进 waitQueue 时启动 ANR 计时 |
| `doDispatchCycleFinishedCommand` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:6235`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6235) | waitQueue 出队、慢事件日志、latency 上报 |
| `injectInputEvent` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:4702`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4702) | 注入路径总入口，绕过 InputReader |
| `setInputWindowsLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:5238`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L5238) | 应用窗口更新，触发焦点重算与 touch 取消 |
| `createInputChannel` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:5951`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L5951) | 建 socketpair，server 端挂 looper |
| `pilferPointersLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:6091`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6091) | 抢指针：给其他窗口发 CANCEL |
| `onAnrLocked(Connection)` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:6327`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6327) | 构造 reason、抓现场、通知 policy |
| `updateLastAnrStateLocked` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:6386`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6386) | 保存 ANR 快照供 `dumpsys input` 回看 |
| `onWindowInfosChanged` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:6857`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L6857) | **H-RENDER-TO-INPUT 的接收点** |
| `DEFAULT_INPUT_DISPATCHING_TIMEOUT` | [`frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp:119`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L119) | 5000ms × `HwTimeoutMultiplier()` |
| `InputChannel::openInputChannelPair` | [`frameworks/native/libs/input/InputTransport.cpp:432`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L432) | 建 socketpair 并切成 server/client |
| `socketpair(AF_UNIX, SOCK_SEQPACKET)` | [`frameworks/native/libs/input/InputTransport.cpp:436`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L436) | 输入通道底层机制（非 Binder） |
| `InputChannel::sendMessage` | [`frameworks/native/libs/input/InputTransport.cpp:463`](../../../../../AOSP/aosp/frameworks/native/libs/input/InputTransport.cpp#L463) | `::send(MSG_DONTWAIT\|MSG_NOSIGNAL)`，`EAGAIN` → WOULD_BLOCK |
| `NOT_VISIBLE` | [`frameworks/native/libs/input/android/os/InputConfig.aidl:42`](../../../../../AOSP/aosp/frameworks/native/libs/input/android/os/InputConfig.aidl#L42) | 可见性 → 输入资格的 flag 位 |
| `UNMULTIPLIED_DEFAULT_DISPATCHING_TIMEOUT_MILLIS` | [`frameworks/native/libs/input/android/os/IInputConstants.aidl:26`](../../../../../AOSP/aosp/frameworks/native/libs/input/android/os/IInputConstants.aidl#L26) | 5000ms 原始常量 |
| `NativeInputEventReceiver::setFdEvents` | [`frameworks/base/core/jni/android_view_InputEventReceiver.cpp:201`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_view_InputEventReceiver.cpp#L201) | `addFd`/`removeFd` 的实际调用点 |
| `mInputEventReceiver = new WindowInputEventReceiver(...)` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:1591`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1591) | 用主线程 Looper 建 receiver |
| `enqueueInputEvent` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:9707`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9707) | 事件入队（带 Trace 计数器） |
| `doProcessInputEvents` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:9762`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9762) | 排空队列，设置 `mViewFrameInfo.setInputEvent` |
| `WindowInputEventReceiver.onInputEvent` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:9948`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9948) | **exit_anchor**：应用收到事件的第一现场 |
| `InputManagerService.start` | [`frameworks/base/services/core/java/com/android/server/input/InputManagerService.java:523`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L523) | `system_server` 拉起输入线程 |
| `injectInputEventToTarget` | [`frameworks/base/services/core/java/com/android/server/input/InputManagerService.java:897`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/input/InputManagerService.java#L897) | 注入的权限校验与参数校验 |
