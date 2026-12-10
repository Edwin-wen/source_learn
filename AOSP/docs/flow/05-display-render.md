---
doc_id: FLOW-05
title: 显示与渲染链路：vsync → 应用绘制 → SurfaceFlinger 合成 → 上屏
owner: flow-render
status: done
confidence: high
scope_in:  ["vsync 采样/VsyncDispatch 调度/EventThread 分发", "Choreographer 注册 vsync 与 doFrame 回调排序", "performTraversals 的 measure/layout/draw", "UI 线程与 RenderThread 分工、CanvasContext::draw", "BufferQueue 状态机与 triple buffering", "SF commit/composite 与 HWC/GPU 合成选择", "frame timeline / vsync id 与掉帧判定", "addWindow 到首帧上屏的 buffer 流转", "sideband stream 通路（无 buffer，HWC 直通合成）与 tunnel mode"]
scope_out: ["输入事件读取与派发（FLOW-06）", "窗口管理策略与层级排序规则（WMS 文档覆盖）", "Binder 传输机制本身（FLOW-04）"]

entry_anchor: "Choreographer.doFrame @ frameworks/base/core/java/android/view/Choreographer.java:846"
exit_anchor: "SurfaceFlinger::composite @ frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2659"

handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-ACTIVITY-TO-RENDER"
    from: "FLOW-03 完成 onResume 与 relayout，WindowManager 已创建 SurfaceControl 并交回 ViewRootImpl"
    to:   "ViewRootImpl.setView → scheduleTraversals → 首次 performTraversals，本流程从 Choreographer.doFrame 起接管"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-RENDER-TO-INPUT"
    from: "本流程完成 commit 阶段后调用 updateInputFlinger，把 WindowInfo（含可见性、touchableRegion）同步给 InputFlinger"
    to:   "FLOW-06 InputDispatcher 将该窗口纳入触摸目标查找"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-BINDER-USED-BY-RENDER"
    from: "FLOW-04 提供的 Binder 事务能力（同步 transact / oneway / BitTube fd 传递）"
    to:   "本流程中 createDisplayEventConnection、requestNextVsync、IGraphicBufferProducer、setTransactionState 全部依赖它"

open_questions:
  - "本树未包含具体 vendor HWC HAL 实现，getDeviceCompositionChanges 里 Composer 对每种 layer 究竟给 DEVICE 还是 CLIENT 由 HAL 决定，代码层只能看到接口与回退路径（frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:455）。"
  - "VsyncConfiguration 的 phase offset 默认值来自 SurfaceFlingerProperties / 系统属性，本树 SurfaceFlingerProperties.cpp 只做取值封装，实际数值依赖设备 config，未能在此树内确定具体 ns 数值（frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp:163）。"
  - "maxFrameBufferAcquiredBuffers 默认 2（frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:445），但设备可通过 max_frame_buffer_acquired_buffers 属性覆盖；本树无法得知 barbet 实机取值。"
  - "FrameTimeline 的 TokenManager 保留窗口（120ms）与 kMaxTokens 容量在 frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h:116 附近以注释形式描述，未在本树找到对应常量定义处的确切数值来源。"
  - "Perfetto 抓取时 android.surfaceflinger.* 数据源的开启依赖于 trace config 显式列出，本树未见默认自动注册全部数据源的代码路径。"
---

## 1. 一句话总览

一次上屏 = **HWC 产生硬件 vsync 时间戳** → SF 的 VSyncDispatch 预测并唤醒 app 的 EventThread → 通过 BitTube 把 vsync 事件送到应用进程 → Choreographer 在 UI 线程按 INPUT/ANIMATION/TRAVERSAL/COMMIT 顺序回调 → ViewRootImpl 走 measure/layout/draw，draw 只把 DisplayList 同步给 RenderThread → RenderThread 在 CanvasContext::draw 里录命令、`eglSwapBuffersWithDamageKHR` 出队/入队 buffer → SF 主线程在同一个 vsync 周期内先 **commit**（latch buffer、应用 transaction、算可见区域）再 **composite**（问 HWC 要合成策略，GPU 兜底画 client target，最后 present）→ HWC 在下一个 vsync 把帧扫到屏幕，并通过 release fence 把 buffer 归还给应用。

整条链路的关键设计是**相位错开（phase offset）**与**三缓冲**：app 与 SF 在同一个 vsync 周期内被安排在两个不同的唤醒点，从而允许 app 的绘制与 SF 的合成在时间上重叠（pipelining），使一帧的总延迟压到 1~2 个 vsync 周期。

> **重要边界**：上面这条链路描述的是**普通应用 layer**（走 BufferQueue）。
> 还有一条完全不同的通路 —— **sideband stream**（§3.10），它没有 buffer、不进 BufferQueue、
> 不参与 latch 与掉帧判定，由 HWC 直接合成硬件码流。**HDMI 输入**走的就是这条。
> 如果你在排查 HDMI 显示问题，§3.1-3.9 的大部分机制都不适用，直接跳 §3.10。

## 2. 时序图

本流程有**三条上屏通路**，用三张图分别表达：

| 图 | 通路 | 有无 buffer | 典型场景 |
| --- | --- | --- | --- |
| 2.1 | **A：普通应用**（BufferQueue） | ✅ 有 | 绝大多数 App 界面 |
| 2.2 | **B：sideband**（HWC 直通） | ❌ 无 | HDMI 输入、相机直通 |
| 2.3 | A 与 B 在同一帧内的合成对比 | — | 排查「为什么两条路排查手段不同」 |

> Tuner 通路（`TvView` 播放直播）在数据面等同通路 A（应用解码后写 SurfaceView），
> 只是产帧者从 RenderThread 换成 MediaCodec，因此不单独画图，详见 `10-tv-playback-hdmi.md` §3.1-3.5。

### 2.1 通路 A：普通应用（BufferQueue + BLAST）

![05-display-render 流程图 1](./images/05-display-render-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant HWC as HWC HAL (vendor)
    participant SFM as SF 主线程 (surfaceflinger)
    participant ET as EventThread (app / appSf)
    participant APP as 应用 UI 线程 (Choreographer)
    participant RT as 应用 RenderThread
    participant BBQ as BufferQueue (BLAST)
    participant CE as CompositionEngine

    HWC->>SFM: onComposerHalVsync(ts) [frameworks/native/services/surfaceflinger/DisplayHardware/AidlComposerHal.cpp:196]
    SFM->>SFM: addResyncSample → VSyncTracker 学习周期 [frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:623]
    Note over SFM: VSyncDispatchTimerQueue 按 phase offset 排两个唤醒点<br/>frameworks/native/services/surfaceflinger/Scheduler/VSyncDispatchTimerQueue.cpp:388
    SFM-->>ET: callback(vsyncTime, wakeupTime, readyTime)
    ET->>ET: onVsync 入 mPendingEvents [frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:423]
    ET->>APP: BitTube sendEvents DISPLAY_EVENT_VSYNC [frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:701]
    Note over APP: onVsync 用 msg.setAsynchronous(true)<br/>sendMessageAtTime 投递 [frameworks/base/core/java/android/view/Choreographer.java:1379]
    APP->>APP: doFrame 计算 jitter，必要时 resync [frameworks/base/core/java/android/view/Choreographer.java:872]
    APP->>APP: CALLBACK_INPUT → ANIMATION → TRAVERSAL → COMMIT [frameworks/base/core/java/android/view/Choreographer.java:938-947]
    APP->>APP: performTraversals: relayout → measure → layout
    APP->>RT: ThreadedRenderer.draw → syncAndDrawFrame (UI 线程阻塞等待 sync 完成)
    RT->>RT: DrawFrameTask::run → syncFrameState 上传纹理/录 DisplayList
    RT->>BBQ: dequeueBuffer [frameworks/native/libs/gui/Surface.cpp:587]
    BBQ-->>RT: slot + release fence (FREE → DEQUEUED)
    RT->>RT: CanvasContext::draw 录 draw op、flush GPU
    RT->>BBQ: queueBuffer + acquire fence [frameworks/native/libs/gui/Surface.cpp:1121]
    BBQ-->>SFM: onFrameAvailable → BBQ 收到后提交 transaction [frameworks/native/libs/gui/BLASTBufferQueue.cpp:714]
    Note over BBQ: DEQUEUED → QUEUED（生产者侧完成）
    SFM->>SFM: commit 阶段：latchBuffers [frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:4489]
    SFM->>BBQ: acquireBuffer（QUEUED → ACQUIRED）
    SFM->>CE: composite → Output::present [frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:433]
    CE->>HWC: getDeviceCompositionChanges / validate [frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:455]
    HWC-->>CE: 各 layer 的 DEVICE/CLIENT 决定
    CE->>CE: GPU 画 client target（若有 CLIENT 层）[frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1308]
    CE->>HWC: presentAndGetReleaseFences [frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:570]
    HWC-->>HWC: 下一个 vsync 扫描上屏
    HWC-->>BBQ: release fence 触发 → ACQUIRED → FREE
    BBQ-->>APP: releaseBufferCallback 放回 slot [frameworks/native/libs/gui/BLASTBufferQueue.cpp:444]
```

</details>

### 2.2 通路 B：sideband stream（无 buffer，HWC 直通）

**关键差异**：没有 `dequeueBuffer`/`queueBuffer`、没有 `latchBuffer`、没有 fence 等待、没有 frame timeline。
建立连接只在切换输入源时发生一次，此后每帧由 HWC 直接消费句柄。

![05-display-render 流程图 2](./images/05-display-render-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant APP as TvView 应用 / TIS
    participant TIH as TvInputHal (JNI)
    participant SUR as Surface (libgui)
    participant SFM as SF 主线程
    participant LAY as Layer
    participant CE as CompositionEngine
    participant HWC as HWC HAL (vendor)

    Note over APP,HWC: ① 一次性建立（切换 HDMI 输入源时）

    APP->>TIH: requestSurface → openStream(deviceId, streamId)
    TIH->>HWC: mTvInput->openStream(...) [frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:105]
    HWC-->>TIH: AidlNativeHandle（硬件码流句柄，不是像素）
    TIH->>TIH: NativeHandle::create(dupFromAidl(...)) [frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:111]
    TIH->>SUR: setSidebandStream(handle) [frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:115]
    SUR->>SUR: mGraphicBufferProducer->setSidebandStream [frameworks/native/libs/gui/Surface.cpp:155]
    SUR->>SFM: Transaction.setSidebandStream(...).apply()（BLAST 路径）[frameworks/native/libs/gui/BLASTBufferQueue.cpp:968]
    SFM->>SFM: 事务分发 eSidebandStreamChanged [frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:5499]
    SFM->>LAY: setSidebandStream(...) [frameworks/native/services/surfaceflinger/Layer.cpp:3439]
    LAY->>LAY: incrementTunnelModeCount + onLayerUpdate [frameworks/native/services/surfaceflinger/Layer.cpp:3460]
    Note over LAY: 记录 mDrawingState.sidebandStream<br/>标记 eTransactionNeeded

    Note over APP,HWC: ② 每次 SF 帧（无应用侧参与）

    HWC->>SFM: onComposerHalVsync(ts)（同通路 A）
    SFM->>LAY: commit → latchSidebandStream [frameworks/native/services/surfaceflinger/Layer.cpp:3575]
    Note over LAY: sidebandStreamHasFrame = hasFrameUpdate() && mSidebandStream<br/>无 buffer 就跳过 fence 等待
    LAY->>LAY: compositionType = Composition::SIDEBAND [frameworks/native/services/surfaceflinger/Layer.cpp:680]
    SFM->>CE: composite
    CE->>HWC: setLayerSidebandStream(handle) [frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:622]
    HWC->>HWC: setLayerSidebandStream 下发 composer [frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp:925]
    Note over HWC: 显示控制器直接合成外部信号<br/>CPU/GPU 零参与，无 release fence 回流

    Note over APP,HWC: ③ 关闭（切换走 / 释放）

    APP->>TIH: closeStream
    TIH->>SUR: setSidebandStream(nullptr) [frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:76]
    SUR->>SFM: Transaction（同上路径）
    SFM->>LAY: setSidebandStream(nullptr)
    LAY->>LAY: decrementTunnelModeCount [frameworks/native/services/surfaceflinger/Layer.cpp:3444]
```

</details>

### 2.3 同一帧内 A 与 B 的合成对比

这张图回答一个具体问题：**同一个 vsync 周期里，SF 对两种 layer 的处理有何不同**。

![05-display-render 流程图 3](./images/05-display-render-fig3.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant HWC as HWC
    participant SFM as SF 主线程
    participant LAYA as Layer A（普通应用）
    participant LAYB as Layer B（sideband）
    participant CE as CompositionEngine
    participant GPU as GPU (RenderEngine)

    HWC->>SFM: vsync
    SFM->>SFM: commit 开始

    rect rgb(240, 248, 255)
    Note over LAYA: 通路 A：有 buffer
    SFM->>LAYA: latchBufferImpl
    LAYA->>LAYA: fenceHasSignaled()? 未就绪则等下一轮
    LAYA-->>SFM: buffer 就绪，bufferInfo 更新
    end

    rect rgb(255, 248, 240)
    Note over LAYB: 通路 B：无 buffer
    SFM->>LAYB: latchSidebandStream
    LAYB->>LAYB: 只搬 sideband 引用，不等 fence
    LAYB-->>SFM: sidebandStream 就绪
    end

    SFM->>CE: composite
    CE->>CE: 逐 layer 决定 compositionType

    rect rgb(240, 248, 255)
    CE->>CE: Layer A → DEVICE 或 CLIENT
    opt 判定为 CLIENT
        CE->>GPU: 画进 client target
        GPU-->>CE: client target buffer
    end
    end

    rect rgb(255, 248, 240)
    CE->>CE: Layer B → SIDEBAND（条件：!sidebandStreamHasFrame）
    end

    CE->>HWC: present 全部 layer

    rect rgb(240, 248, 255)
    HWC-->>LAYA: release fence → buffer 回收 → ACQUIRED→FREE
    end
    rect rgb(255, 248, 240)
    Note over LAYB: 无 release fence，句柄归 HWC 管
    end
```

</details>

**从对比图能直接看出的三个排查差异**：

| 差异 | 通路 A | 通路 B | 排查含义 |
| --- | --- | --- | --- |
| 帧就绪判定 | 等 fence | 不等 fence | B 卡顿时「等 fence」不是原因 |
| 回收机制 | release fence 回流 | 无回流 | B 不会出现 buffer 泄漏 |
| 合成类型 | DEVICE / CLIENT | SIDEBAND | B 不参与 GPU 合成，调 GPU 无用 |

## 3. 分阶段详解

### 3.1 阶段一：vsync 采样与预测（SF 侧）

**做什么**：vendor HWC 在每个硬件 vsync 到来时回调 SF。SF 拿到时间戳后用 `VSyncReactor` 喂给 `VSyncTracker`（`VSyncPredictor`）学习真实周期，然后由 `VSyncDispatchTimerQueue` 按预测模型在两个相位点上分别唤醒 app 的 EventThread 和 SF 自己。

**关键代码**：
- [`frameworks/native/services/surfaceflinger/DisplayHardware/AidlComposerHal.cpp:196`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/AidlComposerHal.cpp#L196) — HAL 回调入口，转成 `onComposerHalVsync`；[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2124`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2124) — 它只做 `mScheduler->addResyncSample`，**不在 HAL 回调线程里做合成**
- [`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:623`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L623) — `addResyncSample` 转发到 `VsyncSchedule`；[`frameworks/native/services/surfaceflinger/Scheduler/VSyncReactor.cpp:189`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VSyncReactor.cpp#L189) — `addHwVsyncTimestamp`，做 `periodConfirmed` 判定（10% 容差，见同文件 `:178`）
- [`frameworks/native/services/surfaceflinger/Scheduler/VSyncDispatchTimerQueue.cpp:203`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VSyncDispatchTimerQueue.cpp#L203) — `VSyncDispatchTimerQueueEntry::callback`，定时器到点后在此调用注册的 callback（`:210` 即 `mCallback(vsyncTimestamp, wakeupTimestamp, deadlineTimestamp)`），这是**唯一**把 vsync 变成"唤醒动作"的地方；调度侧入口是 `:388` `VSyncDispatchTimerQueue::schedule` 与 `:394` `scheduleLocked`
- [`frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp:163`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp#L163) — `appOffsetToDuration` / `sfOffsetToDuration`，把 app/SF 两个 offset 折算成各自可用的工作时长

**为什么这样设计**：HWC 的 vsync 时间戳带抖动，直接用会让 app 的 deadline 抖动。因此 SF 不转发原始 vsync，而是用 `VSyncPredictor` 建相位模型再"提前"唤醒客户端。同时 app 与 SF 用不同的 offset（[`frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp:150`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp#L150) 的 `appOffsetToDuration` 体现了两者相差 `vsyncDuration + (sfOffset - appOffset)`），这正是 pipelining 的来源：app 在 SF 开始合成之前就完成了这一帧的入队。

### 3.2 阶段二：EventThread 分发与 app 注册 vsync

**做什么**：`EventThread`（线程名 `app` / `appSf`，[`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:347`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L347)）持有一组 `EventThreadConnection`，每个连接有自己的 `BitTube`。app 侧通过 `createDisplayEventConnection` 拿到连接，`stealReceiveChannel` 把 socket fd 偷到本地。

**关键代码**：
- [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2084`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2084) — `createDisplayEventConnection`，按 `VsyncSource` 选 `Cycle::Render`（app）或 `Cycle::LastComposite`（SF）；[`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:360`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L360) 真正 `createEventConnection`，并按 layerHandle 把 choreographer 挂到 layer 上（影响 per-uid 帧率）
- [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:326`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L326) — `createEventConnection`；同文件 `:211` — `stealReceiveChannel`，`moveReceiveFd` + `dup(sendFd)`，这是**跨进程 fd 传递**，之后 vsync 走 socket 而非 Binder
- [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:377`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L377) — `requestNextVsync`，把连接状态设为 `VSyncRequest::Single`；同文件 `:423` — `onVsync` 只是把事件塞进 `mPendingEvents` 并 `notify_all`
- [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:519`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L519) — 主循环里对每个 consumer 调 `dispatchEvent`；同文件 `:701` — 逐 consumer 单独算 `frameInterval` 并补 frame timeline 再 `postEvent`（`:246` 写 BitTube）
- [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:130`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L130) — `makeVSync`，此时 `vsyncId` 还是 `INVALID_VSYNC_ID`，真正的 id 在 dispatch 时才生成（同文件 `:644` `generateFrameTimeline`）

**app 侧注册链**：
- [`frameworks/base/core/java/android/view/Choreographer.java:282`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L282) — 构造时创建 `FrameDisplayEventReceiver`；[`frameworks/base/core/java/android/view/DisplayEventReceiver.java:130`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/DisplayEventReceiver.java#L130) — `nativeInit(...)` 把 Java MessageQueue 的 Looper 传下去
- [`frameworks/base/core/jni/android_view_DisplayEventReceiver.cpp:316`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_view_DisplayEventReceiver.cpp#L316) — JNI 建 `NativeDisplayEventReceiver`；同文件 `:109` — 构造基类 `DisplayEventDispatcher`，它持有 `gui::DisplayEventReceiver`
- [`frameworks/native/libs/gui/DisplayEventReceiver.cpp:43`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventReceiver.cpp#L43) — `sf->createDisplayEventConnection(...)`，**这是 app→SF 的一次同步 Binder 调用**
- [`frameworks/native/libs/gui/DisplayEventDispatcher.cpp:75`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventDispatcher.cpp#L75) — `scheduleVsync`，先去重 `mWaitingForVsync`，再 drain 旧事件，最后 `requestNextVsync`；`:89` — `mReceiver.requestNextVsync()`（对应 [`frameworks/native/libs/gui/DisplayEventReceiver.cpp:89`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventReceiver.cpp#L89)，又一次 Binder 调用）
- [`frameworks/native/libs/gui/DisplayEventDispatcher.cpp:109`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventDispatcher.cpp#L109) — `handleEvent` 被 Looper 的 fd 回调触发，`:166` 匹配 `DISPLAY_EVENT_VSYNC`
- [`frameworks/base/core/java/android/view/Choreographer.java:1347`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L1347) — Java 侧 `FrameDisplayEventReceiver.onVsync`；`:1379` — `msg.setAsynchronous(true)` + `sendMessageAtTime(msg, timestampNanos/1e6)`

**为什么这样设计**：
1. **vsync 走 BitTube 不走 Binder**：vsync 是高频事件（60~120Hz），走 Binder 每次都要一次 transact + 线程切换，代价过高；只有"注册/请求"这类低频操作才用 Binder。这就是 `H-BINDER-USED-BY-RENDER` 的典型用法——Binder 只用于控制面，数据面用共享 fd。
2. **异步消息 + 按 vsync 时间戳投递**：`setAsynchronous(true)` 让 vsync 消息能穿透 `postSyncBarrier`（ViewRootImpl 在 `scheduleTraversals` 里设的同步屏障，见 [`frameworks/base/core/java/android/view/ViewRootImpl.java:2691`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2691)），保证 traversal 不被普通消息挡住；而 `sendMessageAtTime` 用 vsync 时间戳而非 `now`，使得消息队列里早于 vsync 的消息先被处理，避免 vsync 饥饿。

### 3.3 阶段三：doFrame 与回调排序

**做什么**：`doFrame` 是 UI 线程一帧的总入口，做三件事：校验 vsync 是否过期（jitter 重同步）、按固定顺序跑四类回调、维护 FrameInfo 时间戳。

**关键代码**：
- [`frameworks/base/core/java/android/view/Choreographer.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L846) — `doFrame(frameTimeNanos, frame, vsyncEventData)`
- [`frameworks/base/core/java/android/view/Choreographer.java:852`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L852) — `mFrameData.update()` 取 preferred frame timeline
- [`frameworks/base/core/java/android/view/Choreographer.java:872`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L872) — `jitterNanos >= frameIntervalNanos` 时判定"错过了 vsync"，按 `jitterNanos % frameIntervalNanos` 把 frameTime 对齐回最近的 vsync 边界，并打 `Skipped N frames!` 日志（:881）
- [`frameworks/base/core/java/android/view/Choreographer.java:922`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L922) — `mFrameScheduled = false`（一帧只处理一次）
- [`frameworks/base/core/java/android/view/Choreographer.java:938`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L938) — `doCallbacks(CALLBACK_INPUT)`
- [`frameworks/base/core/java/android/view/Choreographer.java:941`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L941) — `doCallbacks(CALLBACK_ANIMATION)`
- [`frameworks/base/core/java/android/view/Choreographer.java:942`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L942) — `doCallbacks(CALLBACK_INSETS_ANIMATION)`
- [`frameworks/base/core/java/android/view/Choreographer.java:945`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L945) — `doCallbacks(CALLBACK_TRAVERSAL)`
- [`frameworks/base/core/java/android/view/Choreographer.java:947`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L947) — `doCallbacks(CALLBACK_COMMIT)`
- [`frameworks/base/core/java/android/view/Choreographer.java:964`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L964) — `doCallbacks` 本体
- 回调类型常量：[`frameworks/base/core/java/android/view/Choreographer.java:229`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L229)(INPUT=0) / :236(ANIMATION=1) / :252(INSETS_ANIMATION=2) / :259(TRAVERSAL=3) / :271(COMMIT=4)

**为什么这样设计**：顺序不可交换。输入必须先处理（否则本帧用的是上一帧的触摸状态）；动画在 traversal 之前跑，动画改的属性才能在这一次 measure/layout 里生效；`CALLBACK_COMMIT` 放在最后，用于在 traversal 完成后提交与帧相关的元数据（如 `ViewRootImpl` 的 `mFrameInfo` 收尾）。`AnimationUtils.lockAnimationClock`（:934）把动画时钟锁到 `expectedPresentationTimeNanos`，保证动画按"将要上屏的时间"而非"当前时间"取帧，避免抖帧。

### 3.4 阶段四：performTraversals 的 measure / layout / draw

**做什么**：`performTraversals` 是 ViewRootImpl 的核心，一帧内按 `relayoutWindow → measure → layout → draw` 推进，且在 draw 之前有一串"要不要画"的判断（可见性、预绘制监听器取消、同步请求）。

**关键代码**：
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:2689`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2689) — `scheduleTraversals`，:2691 置 `mTraversalScheduled`，:2693 `mChoreographer.postCallback(CALLBACK_TRAVERSAL, mTraversalRunnable, null)`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:2709`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2709) — `doTraversal`，先清 `mTraversalScheduled`、移除同步屏障，再调 `performTraversals`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:3159`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3159) — `performTraversals` 本体
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:3439`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3439) — 条件 `mFirst || windowShouldResize || viewVisibilityChanged || params != null || mForceNextWindowRelayout` 成立时进入窗口重排
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:3480`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3480) — `reportNextDraw("relayout")`（BLAST sync 请求）
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:3792`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3792) — `performMeasure(childWidthMeasureSpec, childHeightMeasureSpec)`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:3830`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3830) — `performLayout(lp, mWidth, mHeight)`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:4093`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4093) — `performDraw(mActiveSurfaceSyncGroup)`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:4480`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4480) — `performMeasure` 定义（`Trace.traceBegin(TRACE_TAG_VIEW, "measure")`）
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:4546`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4546) — `performLayout` 定义（同文件 :4554 `Trace` 打 "layout"）
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:4945`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4945) — `performDraw` 定义，:4973 打 `"draw-" + mTag`
- [`frameworks/base/core/java/android/view/ViewRootImpl.java:5154`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L5154) — `draw(...)`，:5313 `mAttachInfo.mThreadedRenderer.draw(mView, mAttachInfo, this)`

**耗时分布**（每段都有 FrameInfo 打点）：[`frameworks/base/core/java/android/view/Choreographer.java:937`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L937) `markInputHandlingStart` → INPUT 段；同文件 `:940` `markAnimationsStart` → ANIMATION 段；`:944` `markPerformTraversalsStart` → TRAVERSAL 段起点；[`frameworks/base/core/java/android/view/ThreadedRenderer.java:796`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ThreadedRenderer.java#L796) `markDrawStart()` → DRAW 段起点；进 RenderThread 后 [`frameworks/base/libs/hwui/renderthread/CanvasContext.cpp:616`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/CanvasContext.cpp#L616) `markIssueDrawCommandsStart`、`:662` `swapBuffers`、`:757` `markFrameCompleted`。

也就是 perfetto 上一条 app 帧的切片顺序固定为：
`Choreographer#doFrame` ⊃ {`input`} → {`animation`} → {`performTraversals` ⊃ `measure` → `layout` → `draw`} → `DrawFrames` ⊃ {`syncFrameState`} → `Drawing` → `swapBuffers`。

**为什么这样设计**：measure/layout 只有在"窗口尺寸或可见性变了"时才跑（[`frameworks/base/core/java/android/view/ViewRootImpl.java:3792`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3792) 外层有 `mWidth != host.getMeasuredWidth() || ...` 的判断），而 draw 每帧都可能跑。这是 Android 能在纯动画场景下把一帧压到 2~3ms 的原因：动画只触发 draw，不触发 measure/layout。

### 3.5 阶段五：UI 线程与 RenderThread 的分工边界

**边界很清楚**：UI 线程只做"记录要画什么"（构建/更新 DisplayList、RenderNode 树），RenderThread 做"真正画"（上传纹理、录 draw op、提交 GPU、swap buffer）。

**UI 线程侧**：[`frameworks/base/core/java/android/view/ThreadedRenderer.java:795`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ThreadedRenderer.java#L795) `draw()` → `:798` `updateRootDisplayList(view, callbacks)`（View 的 `onDraw` 真正执行处，经 `RenderNode` 录制）→ `:814` `getUpdatedFrameInfo()` 打包 FrameInfo → `:816` `syncAndDrawFrame(frameInfo)` → [`frameworks/base/libs/hwui/renderthread/RenderProxy.cpp:175`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderProxy.cpp#L175) `syncAndDrawFrame()` → [`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:72`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L72) `drawFrame()` 的 `postAndWait()`，**UI 线程在此阻塞**直到 RenderThread 完成 sync（`:82` `mSignal.wait`）。

**RenderThread 侧**：[`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:89`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L89) `run()` → `:106` 调 `syncFrameState(info)`（`:167` 本体，`:195` `mContext->prepareTree(...)`）→ 视 `canUnblockUiThread` 在 `:126` `unblockUiThread()` **提前放行 UI 线程** → `:141` `context->draw(solelyTextureViewUpdates)`。随后 [`frameworks/base/libs/hwui/renderthread/CanvasContext.cpp:562`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/CanvasContext.cpp#L562) `CanvasContext::draw` 内部依次：`:628` `mRenderPipeline->draw(...)` 录 draw op；`:654` `native_window_set_frame_timeline_info` 把 vsyncId 挂到 buffer（FrameTimeline 关联 app/SF 两侧的关键）；`:662` `swapBuffers` → [`frameworks/base/libs/hwui/pipeline/skia/SkiaOpenGLPipeline.cpp:194`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/pipeline/skia/SkiaOpenGLPipeline.cpp#L194)（`:209` 转 `mEglManager.swapBuffers`）→ [`frameworks/base/libs/hwui/renderthread/EglManager.cpp:613`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/EglManager.cpp#L613) 真正的 `eglSwapBuffersWithDamageKHR`（`:621`）。

**RenderThread 自己的 vsync**：RenderThread 有独立的 native Choreographer（[`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:169`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L169) `requestNextVsync` 调 `AChoreographer_postVsyncCallback`），对应 [`frameworks/native/libs/gui/Choreographer.cpp:107`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Choreographer.cpp#L107) 构造的 `DisplayEventDispatcher`，即**第二个 DisplayEventConnection**。[`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:132`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L132) `frameCallback` 收到 vsync 并不立刻跑，而是把任务 `postAt(frameTime + (deadline-frameTime)/4)`（`:151`），故意延后 1/4 帧以对齐 GPU 提交时机。

**为什么这样设计**：把 UI 线程从 GPU 同步中解耦。`canUnblockUiThread`（[`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:106`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L106) 的返回值）为真时 UI 线程可以在 GPU 还在画的时候就去处理下一个 vsync，这就是 pipelining 的线程级实现。代价是必须用 fence 而非 `glFinish` 做同步，所以 `CanvasContext::waitOnFences`（[`frameworks/base/libs/hwui/renderthread/CanvasContext.cpp:1025`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/CanvasContext.cpp#L1025)，在 :635 :938 被调）成了正确性关键点。

### 3.6 阶段六：BufferQueue 状态机与 triple buffering

**五个状态**（[`frameworks/native/libs/gui/include/gui/BufferSlot.h:32`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/BufferSlot.h#L32) 起的注释给了完整状态表）：

| 状态 | mShared | mDequeueCount | mQueueCount | mAcquireCount | 谁拥有 |
| --- | --- | --- | --- | --- | --- |
| FREE | false | 0 | 0 | 0 | BufferQueue |
| DEQUEUED | false | 1 | 0 | 0 | 生产者 |
| QUEUED | false | 0 | 1 | 0 | BufferQueue |
| ACQUIRED | false | 0 | 0 | 1 | 消费者 |
| SHARED | true | any | any | any | 双方 |

**流转代码**：
- 出队：[`frameworks/native/libs/gui/Surface.cpp:587`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L587) `Surface::dequeueBuffer` → [`frameworks/native/libs/gui/BufferQueueProducer.cpp:391`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L391) 入口 → `:285` `waitForFreeSlotThenRelock`（`:296-305` 统计 `dequeuedCount`/`acquiredCount`，`:310` 判 `mMaxDequeuedBufferCount`，无 slot 则 `:377`/`:383` 阻塞等待）→ `:506` `mBufferState.dequeue()` 完成 **FREE → DEQUEUED**
- 入队：[`frameworks/native/libs/gui/Surface.cpp:1121`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L1121) `Surface::queueBuffer` → [`frameworks/native/libs/gui/BufferQueueProducer.cpp:847`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L847) 入口 → `:951` `mBufferState.queue()` 完成 **DEQUEUED → QUEUED** → `:1099` `frameAvailableListener->onFrameAvailable(item)` 跨到消费者
- 消费与归还：[`frameworks/native/libs/gui/BufferQueueConsumer.cpp:279`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueConsumer.cpp#L279) `acquire()`/`acquireNotInQueue()` 完成 **QUEUED → ACQUIRED**；`:487` `mBufferState.release()` 完成 **ACQUIRED → FREE**

**triple buffering 怎么体现**：不是某个常量写死"3"，而是 `maxAcquired + maxDequeued (+ 1 若 async/不可阻塞)` 的和（[`frameworks/native/libs/gui/BufferQueueCore.cpp:237`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueCore.cpp#L237) `getMaxBufferCountLocked`）。默认 `mMaxAcquiredBufferCount(1)`、`mMaxDequeuedBufferCount(1)`（[`frameworks/native/libs/gui/BufferQueueCore.cpp:114-115`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueCore.cpp#L114-L115)），即双缓冲。

真正让应用侧变三缓冲的是 BLAST 的两处：
- [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:183`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L183) — `mProducer->setMaxDequeuedBufferCount(2)`，**生产者可同时持有 2 个 dequeued**
- [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:196`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L196) — `getMaxAcquiredBufferCount(&mMaxAcquiredBuffers)`，值由 SF 按刷新率与 present latency 算出来（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:8762`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8762) → `:8789` → `:8753` `calculateMaxAcquiredBufferCount`，公式 `pipelineDepth = ceil(presentLatency/vsyncPeriod)`，结果 `max(minAcquiredBuffers, pipelineDepth-1)`，`minAcquiredBuffers` 默认 1 见 `:384`）

所以 buffercount = `1 + 2 + 0 = 3`（BLAST 场景），这就是"三缓冲"的代码来源。queueBuffer 末尾还有一层隐式流控：[`frameworks/native/libs/gui/BufferQueueProducer.cpp:1113`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L1113) 对 `NATIVE_WINDOW_API_EGL` 的生产者 `lastQueuedFence->waitForever("Throttling EGL Production")`，保证最多 2 个 buffer 在飞、第 3 个必须等上一帧的 acquire fence。

**为什么这样设计**：三缓冲是**延迟换吞吐**。双缓冲下 app 必须等 SF 把上一帧 release 才能再 dequeue，一旦某一帧超时就直接掉帧；三缓冲让 app 多一个 slot 可用，超时帧不至于立刻卡住，代价是队列里可能堆积，表现为输入延迟略增。[`frameworks/native/libs/gui/BLASTBufferQueue.cpp:534`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L534) 的 `mNumAcquired >= mMaxAcquiredBuffers + 2` 是防堆积的硬上限。

### 3.7 阶段七：SF 的 commit 与 composite

SF 主线程由 `mScheduler->run()` 驱动（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:572`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L572)），`Scheduler::run` 是 `while(true) waitMessage()`（[`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:181`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L181)），`MessageQueue::waitMessage` 用 `mLooper->pollOnce(-1)`（[`frameworks/native/services/surfaceflinger/Scheduler/MessageQueue.cpp:148`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/MessageQueue.cpp#L148)）。vsync 唤醒后 `MessageQueue::vsyncCallback`（[`frameworks/native/services/surfaceflinger/Scheduler/MessageQueue.cpp:59`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/MessageQueue.cpp#L59)）生成 vsyncId（:72 `generateTokenForPredictions`）并 `dispatchFrame`（:32）→ `handleMessage`（:44）→ `Scheduler::onFrameSignal`（[`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:187`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L187)）。

`onFrameSignal` 是**两阶段的调度者**：[`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:197`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L197) `beginFrame` 算出 `expectedPresentTime`（[`frameworks/native/services/surfaceflinger/Scheduler/src/FrameTargeter.cpp:55`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/src/FrameTargeter.cpp#L55)，`:73-79` 有"目标 vsync 已过则推后"的逻辑）→ [`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:220`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L220) `compositor.commit(...)`（返回 false 直接 return，不合成）→ [`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:265`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L265) `compositor.composite(...)`。

**commit 阶段（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2507`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2507)）做什么**：
1. `:2514` `didMissFrame()` → `mTimeStats->incrementMissedFrames()`（掉帧统计入口）
2. `:2518` 起：模式切换未完成则 `:2529` `scheduleFrame()` 并 `:2530` 返回 false（延后一帧）
3. `:2553` 若 `didMissHwcFrame` 且开启了 backpressure，调 `tracker.onFrameMissed`
4. `:2596` `mFrameTimeline->setSfWakeUp(vsyncId, frameBeginTime, ...)` — 记录 SF 侧唤醒时刻
5. `:2605`/`:2610` `updateLayerSnapshotsLegacy` / `updateLayerSnapshots`，内部会 flush transaction + `applyTransactions` + **`latchBuffers()`（:4489）**
6. `latchBuffers` 里对每个 layer 判 `hasReadyFrame()`（:4515），命中就加进 `mLayersWithQueuedFrames`，随后 `Layer::latchBufferImpl`（[`frameworks/native/services/surfaceflinger/Layer.cpp:4195`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L4195)）→ `updateTexImage`（[`frameworks/native/services/surfaceflinger/Layer.cpp:3602`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3602)）完成 acquire
7. `:2625` 调 `sendCallbacks(true /* onCommitOnly */)` 通知 transaction 提交回调
8. `:2638` `chooseRefreshRateForContent` — 用本帧的 layer 情况决定刷新率
9. `:2646` 若 `!mustComposite`，提前调 `updateInputFlinger`；否则在 composite 末尾（`:2872`）再调
10. `:2652` `mLastCommittedVsyncId = vsyncId`

**composite 阶段（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2659`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2659)）做什么**：
1. 组装 `CompositionRefreshArgs`（outputs、frameTargets、layersWithQueuedFrames、colorSetting…）
2. `:2787` `mCompositionEngine->present(refreshArgs)`
3. `CompositionEngine::present`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/CompositionEngine.cpp:130`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/CompositionEngine.cpp#L130)）→ `preComposition` → 每个 output `prepare`（:143）→ 每个 output `present`（:154）
4. `Output::present`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:433`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L433)）的固定流水线：
   - `:459` `updateColorProfile`
   - `:460` `updateCompositionState`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:800`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L800)）
   - `:461` `planComposition`（Planner/Flattener 决定能否把多个 layer 压成一个 client target）
   - `:462` `writeCompositionState`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:872`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L872)），逐 layer `writeStateToHWC`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:374`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L374)）
   - `:463` `setColorTransform`
   - `:464` `beginFrame`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1086`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1086)，算 `mMustRecompose`）
   - `:466-470` `canPredictCompositionStrategy`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1695`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1695)）为真走 `prepareFrameAsync`（`:1150`），否则同步 `prepareFrame`（`:1115`）
   - `:475` `finishFrame`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1220`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1220)）→ `composeSurfaces`（`:1308`）→ `RenderSurface::queueBuffer`（`:1257`）
   - `:486` `presentFrameAndReleaseLayers`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1587`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1587)）：`presentFrame()` 拿 present fence 与每层 release fence，逐层 `onLayerDisplayed`（[`frameworks/native/services/surfaceflinger/Layer.cpp:2915`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2915)）把 release fence 交回
5. `Display::presentFrame`（[`CompositionEngine/src/Display.cpp:369`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp#L369)）→ `:384` `hwc.presentAndGetReleaseFences`
6. `HWComposer::presentAndGetReleaseFences`（[`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:570`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L570)）→ `:593` `hwcDisplay->present()`

**HWC 还是 GPU：选择逻辑**：
- 每个 layer 在 `Layer::preparePerFrameBufferCompositionState`（[`frameworks/native/services/surfaceflinger/Layer.cpp:676`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L676)）里得到初始 `compositionType`：普通 buffer 层是 `DEVICE`（[`frameworks/native/services/surfaceflinger/Layer.cpp:695`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L695)），cursor 是 `CURSOR`，sideband 是 `SIDEBAND`，无 buffer 是 `SOLID_COLOR`
- `OutputLayer::updateCompositionState`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:283`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L283)）会根据这些条件把 `forceClientComposition` 置真：受保护内容与输出安全级别不匹配、旋转非法（`:310`）、dataspace 不被 display profile 支持、`forceClientComposition` 显式请求（`:368`）
- 强制的 client 判定在 `OutputLayer::isClientCompositionForced`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:808`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L808)），含圆角
- 最终由 HAL 定：`Display::chooseCompositionStrategy`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp:236`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp#L236)）→ `hwc.getDeviceCompositionChanges`（[`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:455`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L455)）。这里有个重要优化：`canSkipValidate`（[`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:480`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L480)）为真时一次 `presentOrValidate` 同时完成 validate 和 present，跳过一轮 HAL 往返
- HAL 回填的 `changedTypes` 由 `applyCompositionStrategy` 落到 layer 上（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp:281`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp#L281) 起），`OutputLayer::requiresClientComposition`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:770`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L770)）最终读 `hwcCompositionType == CLIENT`
- 只要有一个 layer 是 CLIENT，`Output::composeSurfaces`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1308`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1308)）就走 RenderEngine：`RenderEngine::drawLayers`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1387`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1387) → [`frameworks/native/libs/renderengine/RenderEngine.cpp:68`](../../../../../AOSP/aosp/frameworks/native/libs/renderengine/RenderEngine.cpp#L68)）

**为什么这样设计**：commit 与 composite 分开是为了**尽早释放生产者的 buffer**。commit 阶段结算完 transaction 就 `mLastCommittedVsyncId`，让 client 的 transaction callback 能早触发；composite 阶段再慢慢做 GPU 合成。`prepareFrameAsync` / `offloadPresentNextFrame`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:493`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L493)）则是把 HWC 的阻塞调用丢到异步 worker（`HwcAsyncWorker.cpp`）上，多显示器场景可以并行 present。

### 3.8 阶段八：frame timeline 与掉帧判定

**解决什么问题**：一次上屏横跨 app 与 SF 两个进程、四个线程。没有统一 id 就无法回答"这一帧究竟慢在哪"。`vsyncId` 是 SF 在 `EventThread::dispatchEvent` 时生成并随 vsync 事件发给 app 的（[`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:644`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L644) `generateFrameTimeline`），app 把它写进 buffer 元数据（[`frameworks/base/libs/hwui/renderthread/CanvasContext.cpp:654`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/CanvasContext.cpp#L654)），SF latch 时再读回来（[`frameworks/native/libs/gui/BLASTBufferQueue.cpp:959`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L959) `setFrameTimelineInfo` → :657 `t->setFrameTimelineInfo(...)` → [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:5651`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L5651) `layer->setBuffer(...)`），于是两侧的预测值与实际值能按同一 token 对齐（[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:851`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L851) `createSurfaceFrameForToken`）。

**预测内容**（[`frameworks/native/libs/gui/include/gui/VsyncEventData.h:39`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/VsyncEventData.h#L39)）：每条 `FrameTimeline` 有 `vsyncId` / `deadlineTimestamp`（app 必须完成的时刻）/ `expectedPresentationTime`（预计上屏时刻），容量 7 条（`:28`），app 可从中挑一条更晚的 timeline 来"降一帧换准时"。

**掉帧判定分三层**：

1. **SF 帧级（frame missed）**：`FrameTargeter::beginFrame`（[`Scheduler/src/FrameTargeter.cpp:55`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/src/FrameTargeter.cpp#L55)）里 `:105` `mFramePending`（上一帧 present fence 还没 signal）与 `:113` `mFrameMissed`（上一帧实际 present 时间晚于预测值超过 `vsyncPeriod/2` 的 slop）。`:120` 再分 `mHwcFrameMissed` / `mGpuFrameMissed`。
2. **app 帧级（jank type）**：`SurfaceFrame::classifyJankLocked`（[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:545`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L545)）。核心是 `deadlineDelta = endTime - predictions.endTime`（:571）与 `presentDelta = presentTime - predictions.presentTime`（:572），阈值 `2ms` / `0ms` / `2ms`（[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h:104`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h#L104) 起）。判定结果是 [`frameworks/native/libs/gui/include/gui/JankInfo.h:22`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/JankInfo.h#L22) 起的 bitmask：`AppDeadlineMissed`(0x8, app 没画完)、`SurfaceFlingerCpuDeadlineMissed`(0x2)/`SurfaceFlingerGpuDeadlineMissed`(0x4)（SF 侧慢）、`DisplayHAL`(0x1, HAL 以下慢)、`PredictionError`(0x10, 预测偏了)、`SurfaceFlingerScheduling`(0x20, SF 醒得太早/太晚)、`BufferStuffing`(0x40, 队列堆积把本可早 present 的帧推后)、`Dropped`(0x200, 被新帧替换)。
   严重度 `Partial`/`Full` 由 `presentDelta` 是否小于一个 render period 决定（[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:588`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L588)）。
3. **Choreographer 级（app 侧 vsync 丢失）**：[`frameworks/base/core/java/android/view/Choreographer.java:872`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L872) 的 jitter 判定，`skippedFrames >= SKIPPED_FRAME_WARNING_LIMIT`（:880，阈值从 `:152` 的属性读）时打 `Skipped N frames!` 日志。

**记录点**：[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2596`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2596)（SF 唤醒）、`:3026`（SF present）、[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:895`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L895) `setSfWakeUp`、[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:903`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L903) `setSfPresent`。

### 3.9 阶段九：addWindow → 首帧上屏

**环节与 buffer 状态**：

1. **WMS 建 SurfaceControl**：[`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:1448`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L1448) `addWindow` 里 `:2413` 调 `createSurfaceControl`（:2651 定义）。此时 SF 侧创建一个 `Layer`，但还没有 buffer。
2. **ViewRootImpl.setView**：[`frameworks/base/core/java/android/view/ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362)。先 `:1450` `requestLayout()`（注释明确说"要在 addToDisplay 之前安排首次 layout"），再 `:1476` `mWindowSession.addToDisplayAsUser(...)` 把窗口注册进 WMS，并拿到 InputChannel。
3. **首次 traversal**：`Choreographer` 在首个 vsync 上回调 `CALLBACK_TRAVERSAL` → `doTraversal` → `performTraversals`。此时 `mFirst` 为真，走 `:3439` 分支 → `:3480` `reportNextDraw("relayout")` 请求 BLAST sync。
4. **relayoutWindow**：[`frameworks/base/core/java/android/view/ViewRootImpl.java:8827`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L8827)（在 `:3463` 被调用）→ `mWindowSession.relayout(...)`（[`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2188`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2188)）→ WMS 计算 frame、下发 SurfaceControl。`RELAYOUT_RES_FIRST_TIME` 置位时 `performTraversals` 里 `:4024` `reportNextDraw("first_relayout")`。
5. **首帧 draw**：`performMeasure`(:3792) → `performLayout`(:3830) → `performDraw`(:4093) → `draw`(:5154) → `ThreadedRenderer.draw` → RenderThread。
6. **buffer 状态**：buffer 首次 `dequeueBuffer`（[`frameworks/native/libs/gui/Surface.cpp:587`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L587)）时 slot 是 **FREE**，dequeue 后变 **DEQUEUED**（[`frameworks/native/libs/gui/BufferQueueProducer.cpp:506`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L506)）；`eglSwapBuffersWithDamageKHR`（[`frameworks/base/libs/hwui/renderthread/EglManager.cpp:621`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/EglManager.cpp#L621)）走 `queueBuffer` 变 **QUEUED**（[`frameworks/native/libs/gui/BufferQueueProducer.cpp:951`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L951)）。
7. **BBQ 转 transaction**：`BLASTBufferQueue::onFrameAvailable`（[`frameworks/native/libs/gui/BLASTBufferQueue.cpp:714`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L714)）→ `acquireNextBufferLocked`（:523）→ `mBufferItemConsumer->acquireBuffer` 让 buffer 变 **ACQUIRED**，同时把 buffer 塞进 `mSyncTransaction` 交给 SF。
8. **SF latch**：[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:4489`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L4489) `latchBuffers` → `Layer::latchBufferImpl`(:4195) 检查 `fenceHasSignaled()`，未 signal 就 `onLayerUpdate()`（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:8633`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8633)，即 `scheduleCommit(FrameHint::kActive)`）等下一轮。latch 成功后 layer 首次有 buffer，会置 `recomputeVisibleRegions = true`（[`frameworks/native/services/surfaceflinger/Layer.cpp:4233`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L4233) 附近，因 `oldBufferInfo.mBuffer == nullptr`）。
9. **首帧合成上屏**：composite → HWC present。之后 `Layer::onLayerDisplayed`(:2915) 交 release fence，SF 通过 transaction callback 回调 `BLASTBufferQueue::releaseBufferCallbackLocked`(:444) 把 buffer 还回 **FREE**。
10. **报告绘制完成**：[`frameworks/base/core/java/android/view/ViewRootImpl.java:4852`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4852) `reportDrawFinished` → `mWindowSession.finishDrawing`（[`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2694`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2694) `finishDrawingWindow`），WMS 认为窗口"已画出"，此后窗口才真正参与布局与输入。

**关键点**：首帧比后续帧多两个等待——等 `relayout` 返回 SurfaceControl、等 `first_relayout` 的 BLAST sync 完成。所以"冷启动慢"经常不是绘制慢，而是这两个 round-trip 慢，对应 `reportNextDraw` 的 reason 字段（`first_relayout` / `relayout` / `resized` / `rebuilt`）。

### 3.10 阶段十：sideband stream —— 绕开 BufferQueue 的第三条通路

> 本节补记一条与 §3.6-3.8 完全不同的上屏路径。**它没有 buffer、不走 queueBuffer、不参与 latch**，
> 却仍能被 HWC 合成。HDMI 输入（`TvView` 显示外部信号源）走的就是这条。
> 如果只看 §3.6-3.9，排查「HDMI 输入黑屏」会完全找错方向。

#### 3.10.1 三种通路对比

| 通路 | 数据载体 | 谁产帧 | 是否进 BufferQueue | 合成方式 |
| --- | --- | --- | --- | --- |
| **普通应用**（§3.6） | `GraphicBuffer` | RenderThread 绘制 | ✅ 是 | HWC `DEVICE` 或 GPU `CLIENT` |
| **视频 overlay** | `GraphicBuffer` | MediaCodec | ✅ 是（经 SurfaceView） | 同上，可能被标为 `SOLID_COLOR`/`DEVICE` |
| **sideband**（本节） | `NativeHandle`（硬件码流句柄） | **HWC/硬件直通** | ❌ **否** | HWC `SIDEBAND`（专用类型） |

**关键区别**：sideband 的「内容」根本不是内存里的像素，而是一个**指向硬件解码器的句柄**。SF 只负责把这个句柄转交给 HWC，HWC 直接让显示控制器合成外部信号——中间没有任何一帧被 CPU/GPU 碰过。

#### 3.10.2 完整链路（producer 侧 → HWC）

```
TvInputService（应用/系统进程）
  │
  ├─ TvInputSession.requestSurface / setSurface
  │
  ▼
TvInputHal.openStream(deviceId, streamId)                  ① 向 HAL 要流
  └─ JTvInputHal.cpp:105  mTvInput->openStream(...)
       返回 AidlNativeHandle sidebandStream
  └─ JTvInputHal.cpp:111  NativeHandle::create(dupFromAidl(...), true)
  └─ JTvInputHal.cpp:115  connection.mSurface->setSidebandStream(...)  ② 交给 Surface
  │
  ▼
Surface::setSidebandStream                                 ③ libgui 转发
  └─ frameworks/native/libs/gui/Surface.cpp:155
       mGraphicBufferProducer->setSidebandStream(stream)
  │
  ├─【非 BLAST 路径】BufferQueueProducer::setSidebandStream  ④a
  │   └─ BufferQueueProducer.cpp:1439
  │        mCore->mSidebandStream = stream
  │        listener->onSidebandStreamChanged()
  │
  └─【BLAST 路径】BLASTBufferQueue::setSidebandStream       ④b
      └─ BLASTBufferQueue.cpp:968
           SurfaceComposerClient::Transaction t
           t.setSidebandStream(mSurfaceControl, stream).apply()
  │
  ▼
SurfaceFlinger 收到 layer_state_t::eSidebandStreamChanged   ⑤ 事务
  └─ SurfaceFlinger.cpp:5499
       layer->setSidebandStream(s.sidebandStream, frameTimelineInfo, postTime)
  │
  ▼
Layer::setSidebandStream                                    ⑥ 记录状态
  └─ Layer.cpp:3439
       ├─ :3441  相同则直接返回 false（幂等）
       ├─ :3443  被清空 → mTunnelModeEnabledReporter->decrementTunnelModeCount()
       ├─ :3445  有新流 → incrementTunnelModeCount()   ← 见 3.10.4
       ├─ :3449  mDrawingState.sidebandStream = sidebandStream
       ├─ :3451  若同时有 buffer → releasePreviousBuffer() 等清理
       └─ :3461  mSidebandStreamChanged.exchange(true) → onLayerUpdate()
  │
  ▼
Layer::latchSidebandStream                                  ⑦ latch（与 latchBuffer 并列）
  └─ Layer.cpp:3575
       snapshot->sidebandStreamHasFrame = hasFrameUpdate() && mSidebandStream.get()
       mSidebandStream = s.sidebandStream
       recomputeVisibleRegions = true
  │
  ▼
Layer::preparePerFrameBufferCompositionState                ⑧ 决定合成类型
  └─ Layer.cpp:680
       if (sidebandStream && !sidebandStreamHasFrame)
           compositionType = Composition::SIDEBAND      ← 关键分支
       else ... DEVICE / CURSOR / DISPLAY_DECORATION
  │
  ▼
OutputLayer::writeSidebandStateToHWC                        ⑨ 下发给 HWC
  └─ CompositionEngine/src/OutputLayer.cpp:622
       hwcLayer->setSidebandStream(outputIndependentState.sidebandStream->handle())
  │
  ▼
HWC2::Layer::setSidebandStream                              ⑩ 能力检查 + 调用 composer
  └─ DisplayHardware/HWC2.cpp:914
       if (mCapabilities.count(AidlCapability::SIDEBAND_STREAM) == 0)
           → Error::UNSUPPORTED + ALOGE("...without checking that the device supports")
       mComposer.setLayerSidebandStream(displayId, layerId, stream)   :925
  │
  ▼
HWC HAL → 显示控制器直接合成外部信号
```

#### 3.10.3 为什么 sideband 跳过了 latch buffer

普通 layer 的上屏必须等 **buffer 到齐**（`latchBufferImpl` 检查 `fenceHasSignaled()`）。sideband layer 没有 buffer，所以：

- `hasBufferOrSidebandStream()`（[`FrontEnd/LayerSnapshot.cpp:162`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrontEnd/LayerSnapshot.cpp#L162)）= `sidebandStream != nullptr || externalTexture != nullptr`
- **有 sideband 就算「有内容」**，不需要等 fence
- 因此 §3.8 的「掉帧判定」（基于 frame timeline 的 buffer 时间戳）**对 sideband layer 完全不适用**

**这解释了一个常见困惑**：HDMI 输入画面上有卡顿，但 `dumpsys SurfaceFlinger --frametimeline` 里看不到掉帧记录——因为这条通路根本不产生 frame timeline token。

#### 3.10.4 反直觉点：layer 可以同时有 buffer 和 sideband

`Layer::latchSidebandStream`（[`Layer.cpp:3575`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3575)）开头的注释写得很明确：

```cpp
// We need to update the sideband stream if the layer has both a buffer and a sideband stream.
snapshot->sidebandStreamHasFrame = hasFrameUpdate() && mSidebandStream.get();
```

**`sidebandStreamHasFrame` 的语义**：layer 既设了 sideband、又收到了 buffer 帧。此时：

- `preparePerFrameBufferCompositionState`（[`Layer.cpp:680`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L680)）的 `compositionType` **不会**是 `SIDEBAND`
- 因为条件要求 `!sidebandStreamHasFrame`
- 而是走正常 buffer 合成路径（`DEVICE`）

**什么时候会这样**：`TvView` 叠了一层 overlay UI（如信息条）、或平台同时支持 sideband 与 buffer producer 模式时。此时**画面内容来自 buffer，sideband 被旁路**——排查时容易误判成「sideband 没生效」。

#### 3.10.5 tunnel mode：sideband 的副作用

`Layer::setSidebandStream` 在 `:3443/:3445` 维护一个计数器 `mTunnelModeEnabledReporter`：

```cpp
if (mDrawingState.sidebandStream != nullptr && sidebandStream == nullptr) {
    mFlinger->mTunnelModeEnabledReporter->decrementTunnelModeCount();   // :3444
} else if (sidebandStream != nullptr) {
    mFlinger->mTunnelModeEnabledReporter->incrementTunnelModeCount();   // :3446
}
```

`TunnelModeEnabledReporter`（[`frameworks/native/services/surfaceflinger/TunnelModeEnabledReporter.cpp:31`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/TunnelModeEnabledReporter.cpp#L31)）把「当前有 sideband 层」这个状态通过 `ITunnelModeEnabledListener` 广播给注册者（`SurfaceComposerClient::addTunnelModeEnabledListener`，[`libgui/SurfaceComposerClient.cpp:3018`](../../../../../AOSP/aosp/frameworks/native/libs/gui/SurfaceComposerClient.cpp#L3018)）。

**谁在听**：主要是音视频路径（tunnel mode 指「媒体数据绕过正常合成管线，直接进硬件」）。应用/系统可据此调整策略——比如检测到 tunnel mode 时改用硬件直通播放。

**排查价值**：`dumpsys SurfaceFlinger` 里如果 tunnel mode 状态与预期不符，说明 sideband 层的增删没有按预期发生。

#### 3.10.6 常见失败模式

| 现象 | 原因 | 判据 |
| --- | --- | --- |
| HDMI 输入黑屏，但 `tv_input` 里设备在 | sideband 未挂上 | `dumpsys SurfaceFlinger` 看该 layer 有无 sidebandStream 字段 |
| 黑屏 + `ALOGE: Attempted to call setSidebandStream without checking...` | HWC 不支持 sideband | [`HWC2.cpp:921-923`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L921-L923) 打出的错误；查 HWC capability |
| 有画面但不刷新 | 硬件未持续产帧 / HDCP 认证失败 | HDCP 在 vendor 侧，看 kernel log |
| 画面被 UI 覆盖 | layer 同时有 buffer，合成类型变 DEVICE | `sidebandStreamHasFrame` 为 true |
| 掉帧统计查不到 | 该通路无 frame timeline | 属正常，改用 HWC 侧统计 |

#### 3.10.7 与 Tuner 通路的区别

TV 播放还有一条**完全不同的**通路：Tuner。对比见下表（细节在 `10-tv-playback-hdmi.md` §3.1-3.5）：

| | Tuner 通路 | HDMI sideband 通路 |
| --- | --- | --- |
| 数据形态 | FMQ 环形队列 / AV 共享内存句柄 | 硬件码流句柄（`NativeHandle`） |
| 谁解码 | **应用进程**（MediaCodec） | **HWC 硬件** |
| 是否进 BufferQueue | ✅ 应用解完写进 SurfaceView | ❌ 完全不进 |
| 应用能否拿像素 | ✅ 能 | ❌ 不能（只有句柄） |
| 合成类型 | `DEVICE` | `SIDEBAND` |

**这条对比解释了一个设计取舍**：Tuner 让应用拿到裸流、可以录制/转码/叠加，代价是 CPU/GPU 参与；HDMI 输入为最低延迟放弃了这些能力。

## 4. 关键数据结构 / 线程模型

### 4.1 线程模型

![05-display-render 流程图 4](./images/05-display-render-fig4.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
flowchart LR
    subgraph APP["应用进程 (uid)"]
        direction TB
        UI["UI 线程 (main)<br/>Choreographer / ViewRootImpl<br/>measure·layout·录 DisplayList"]
        RT["RenderThread<br/>PRIORITY_DISPLAY<br/>纹理上传·录 draw op·GPU 提交"]
        NC["native Choreographer<br/>(第二个 DisplayEventConnection)"]
        BBQc["BLASTBufferQueue<br/>生产者侧 + 事务代理"]
        UI -- "syncAndDrawFrame<br/>阻塞等 sync 完成" --> RT
        NC -. "vsync 回调<br/>postAt(1/4 帧)" .-> RT
        RT -- "dequeue/queue<br/>(本进程内 BufferQueue)" --> BBQc
        UI -- "Transaction" --> BBQc
    end

    subgraph SF["surfaceflinger 进程"]
        direction TB
        ETa["EventThread 'app'<br/>SCHED_FIFO prio 2"]
        ETs["EventThread 'appSf'"]
        VD["VSyncDispatchTimerQueue<br/>+ VSyncPredictor"]
        SFM["SF 主线程<br/>MessageQueue::waitMessage<br/>commit / composite"]
        BGs["BackgroundExecutor<br/>updateInputFlinger"]
        SFM --> BGs
    end

    subgraph HWC["HWC / vendor composer"]
        HAL["Composer HAL 线程<br/>onVsync 回调"]
        DISP["Display 硬件<br/>扫描输出"]
    end

    HAL -- "onComposerHalVsync" --> VD
    VD -- "callback(app 相位)" --> ETa
    VD -- "callback(SF 相位)" --> ETs
    ETa -- "BitTube: DISPLAY_EVENT_VSYNC" --> UI
    ETs -- "vsync" --> SFM
    BBQc -- "queueBuffer → onFrameAvailable<br/>(binder oneway)" --> SFM
    SFM -- "acquireBuffer (ACQUIRED)" --> BBQc
    SFM -- "presentAndGetReleaseFences" --> HAL
    HAL -- "present fence / release fence" --> SFM
    SFM -- "releaseBufferCallback" --> BBQc
    HAL --> DISP
```

</details>

**四条线程的关键约束**：

| 线程 | 优先级设置 | 职责 | 阻塞风险 |
| --- | --- | --- | --- |
| 应用 UI 线程 | 默认（nice 0） | 输入、动画、measure/layout、录 DisplayList | `syncAndDrawFrame` 等 RenderThread sync（[`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:86`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L86)） |
| RenderThread | `PRIORITY_DISPLAY`（[`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:452`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L452)） | 纹理上传、GPU 录制与提交、swap buffer | `dequeueBuffer` 无空闲 slot（[`frameworks/native/libs/gui/BufferQueueProducer.cpp:377`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L377)）、`eglSwapBuffers` 隐式流控（[`frameworks/native/libs/gui/BufferQueueProducer.cpp:1113`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L1113)） |
| EventThread | `SCHED_FIFO` prio 2（[`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:296`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L296)） | 把 vsync 分发给所有连接 | BitTube 写满（[`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:716`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L716) 打 `-EAGAIN` 告警） |
| SF 主线程 | `SCHED_FIFO` prio 2（[`frameworks/native/services/surfaceflinger/main_surfaceflinger.cpp:161`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/main_surfaceflinger.cpp#L161) → [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:7694`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L7694) `setSchedFifo`） | commit + composite + present | HWC `validate`/`present`（[`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:593`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L593)）、等 `earliestPresentTime`（[`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:590`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L590) `sleep_until`） |

### 4.2 核心数据结构

| 结构 | 位置 | 作用 |
| --- | --- | --- |
| `BufferState` | [`frameworks/native/libs/gui/include/gui/BufferSlot.h:32`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/BufferSlot.h#L32) | 用三个计数器表达五态，`isFree()` 是三者皆零 |
| `BufferQueueCore` | [`frameworks/native/libs/gui/BufferQueueCore.cpp:87`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueCore.cpp#L87) | 队列本体，`mQueue` 是 `BufferItem` 的 `Vector`，`mSlots[64]`（[`frameworks/native/libs/ui/include/ui/BufferQueueDefs.h:25`](../../../../../AOSP/aosp/frameworks/native/libs/ui/include/ui/BufferQueueDefs.h#L25)） |
| `VsyncEventData` | [`frameworks/native/libs/gui/include/gui/VsyncEventData.h:26`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/VsyncEventData.h#L26) | 携带 7 条候选 `FrameTimeline`（vsyncId/deadline/expectedPresentationTime）+ `frameInterval` |
| `FrameInfoIndex` | [`frameworks/base/libs/hwui/FrameInfo.h:35`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/FrameInfo.h#L35) | app 帧的时间戳枚举，从 `FrameTimelineVsyncId` 到 `CommandSubmissionCompleted` 共 23 项（对应 [`frameworks/base/core/java/android/view/FrameMetrics.java:261`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/FrameMetrics.java#L261) `FRAME_STATS_COUNT = 23`） |
| `JankType` / `JankSeverityType` | [`frameworks/native/libs/gui/include/gui/JankInfo.h:22`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/JankInfo.h#L22) | 掉帧归因 bitmask |
| `CompositionRefreshArgs` | `frameworks/native/services/surfaceflinger/CompositionEngine/include/compositionengine/CompositionRefreshArgs.h` | composite 阶段的输入集合（outputs / frameTargets / layersWithQueuedFrames） |
| `DeviceRequestedChanges` | `frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.h` | HAL 回填的 changedTypes / displayRequests / layerRequests / clientTargetProperty |

### 4.3 一帧的 buffer 数量关系

```
maxBufferCount = mMaxAcquiredBufferCount + mMaxDequeuedBufferCount
                 + (mAsyncMode || mDequeueBufferCannotBlock ? 1 : 0)     // frameworks/native/libs/gui/BufferQueueCore.cpp:237
```

BLAST 场景代入：`1（consumer 默认，[frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:8759](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8759) minAcquiredBuffers 兜底） + 2（[frameworks/native/libs/gui/BLASTBufferQueue.cpp:183](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L183)） + 0 = 3`。

**sideband layer 不适用这个公式**：它没有 buffer，`mMaxAcquiredBufferCount` / `mMaxDequeuedBufferCount` 都是 0，§3.10 的位置由 HWC 直接消费句柄。所以在 `dumpsys SurfaceFlinger` 里看到某个 layer 的 buffer 计数为 0 但有内容，先确认它是不是 sideband。

## 5. 排查手段

### 5.1 dumpsys SurfaceFlinger

入口在 [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:6228`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6228) 起的 dumper 表，可用参数（全部来自该表）：

| 命令 | 实现 | 看什么 |
| --- | --- | --- |
| `dumpsys SurfaceFlinger` | 默认 dump | layer 列表、每个 layer 的 buffer 状态、composition type、显示模式 |
| `dumpsys SurfaceFlinger --latency <layerName>` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:6278`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6278) `dumpStatsLocked` → `Layer::dumpFrameStats`([`frameworks/native/services/surfaceflinger/Layer.cpp:1747`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L1747)) → `FrameTracker::dumpStats`([`frameworks/native/services/surfaceflinger/FrameTracker.cpp:236`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTracker.cpp#L236)) | 三列：`desiredPresentTime` / `actualPresentTime` / `frameReadyTime`，逐帧可算 app 延迟与 SF 延迟 |
| `dumpsys SurfaceFlinger --latency-clear` | `:6289` `clearStatsLocked` | 清计数后重新测 |
| `dumpsys SurfaceFlinger --frametimeline` | `:6305` `dumpFrameTimeline` | 按 vsyncId 列出 app/SF 的预测 vs 实际、jankType |
| `dumpsys SurfaceFlinger --timestats` | `:6301` `dumpTimeStats` → `TimeStats::parseArgs`([`frameworks/native/services/surfaceflinger/TimeStats/TimeStats.cpp:273`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/TimeStats/TimeStats.cpp#L273)) | 聚合的 jank 统计、present 延迟直方图 |
| `dumpsys SurfaceFlinger --vsync` | `:6350` `dumpVsync` | 相位 offset、app/SF 工作时长（对应 [`frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp:57`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp#L57) 的 dump 格式） |
| `dumpsys SurfaceFlinger --scheduler` | `:6331` `dumpScheduler` | 刷新率选择、pacesetter |
| `dumpsys SurfaceFlinger --hwclayers` | `:6237` | HWC 侧看到的 layer 与合成类型，可直接对比"SF 认为的" vs "HWC 实际用的" |
| `dumpsys SurfaceFlinger --comp-displays` | `:6229` | display 的合成状态 |
| `dumpsys SurfaceFlinger --frontend` | `:6232` | LayerLifecycleManager 的 snapshot 状态 |
| `dumpsys SurfaceFlinger --planner` | `:6354` | Planner 的缓存/预测命中情况 |

### 5.2 perfetto / atrace tag

atrace 的 category 定义在 [`frameworks/native/cmds/atrace/atrace.cpp:104`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L104) 起的 `k_categories`。渲染相关必抓：

| tag | 定义行 | 覆盖范围 |
| --- | --- | --- |
| `gfx` | [`frameworks/native/cmds/atrace/atrace.cpp:105`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L105) | SurfaceFlinger 全部 ATRACE（commit/composite/present 都在这） |
| `view` | [`frameworks/native/cmds/atrace/atrace.cpp:109`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L109) | `Choreographer#doFrame`、`Choreographer#onVsync`、`measure`/`layout`/`draw-*`、`relayoutWindow#...` |
| `wm` | [`frameworks/native/cmds/atrace/atrace.cpp:111`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L111) | WMS 的 addWindow/relayout/finishDrawing |
| `input` | [`frameworks/native/cmds/atrace/atrace.cpp:108`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L108) | 输入分发（定位"是输入慢还是绘制慢"） |
| `sched` | [`frameworks/native/cmds/atrace/atrace.cpp:134`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L134) | `sched_switch`/`sched_wakeup`，判断是否被抢占/未调度 |
| `freq` | [`frameworks/native/cmds/atrace/atrace.cpp:170`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L170) | CPU 频率，判断是否降频 |
| `sync` | [`frameworks/native/cmds/atrace/atrace.cpp:211`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L211) | dma_fence，看 fence 等待 |

对应 Java 常量：[`frameworks/base/core/java/android/os/Trace.java:55`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Trace.java#L55)(GRAPHICS)、`:57`(INPUT)、`:60`(VIEW)、`:64`(WINDOW_MANAGER)。

**关键 trace 切片**（按顺序找）：
1. `VSYNC-app` / `VSYNC-appSf`（[`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:279`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L279) 的 `mVsyncTracer` 名字前缀 `VSYNC-`）
2. `Choreographer#onVsync <vsyncId>`（[`frameworks/base/core/java/android/view/Choreographer.java:1351`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L1351)）
3. `Choreographer#doFrame <vsyncId>`（[`frameworks/base/core/java/android/view/Choreographer.java:854`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L854)）
4. `measure` / `layout` / `draw-<windowTag>`（[`frameworks/base/core/java/android/view/ViewRootImpl.java:4484/4560/4968`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4484)）
5. `DrawFrames <vsyncId>`（[`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:91`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L91)）
6. `syncFrameState` / `Drawing` / `swapBuffers`
7. `commit <vsyncId>`（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2511`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2511)）/ `composite <vsyncId>`（`:2665`）
8. `Output::present for <display> vsyncIn X.XXms`（[`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:455`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L455) 的 ATRACE_FORMAT，直接告诉你还剩多少时间到 vsync，**定位 SF 是否来得及最有效的一行**）
9. `latchBuffer <layer> - <frameNumber>`（[`frameworks/native/services/surfaceflinger/Layer.cpp:4196`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L4196)）
10. `queue mFrameCallbackTask to run after X.XXms`（[`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:151`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L151)）

**perfetto 数据源**：
- `android.surfaceflinger.frame`（[`frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h:68`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h#L68)）— 逐 buffer 的 queue/acquire/latch/present 时间线
- `android.surfaceflinger.frametimeline`（[`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h:489`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h#L489)）— 帧级 jank 归因
- `android.surfaceflinger.layers`（[`frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.h:64`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.h#L64)）— layer snapshot 快照
- `android.surfaceflinger.transactions`（[`frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.h:62`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/TransactionDataSource.h#L62)）— transaction 内容

### 5.3 其他手段

- `dumpsys gfxinfo <pkg> framestats`：服务注册在 [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:2087`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L2087)，数据来自 `GraphicsStatsService`（[`frameworks/base/graphics/java/android/graphics/GraphicsStatsService.java:77`](../../../../../AOSP/aosp/frameworks/base/graphics/java/android/graphics/GraphicsStatsService.java#L77)），输出每帧 23 列时间戳（对应 `FrameInfoIndex`）
- `dumpsys gfxinfo <pkg>`：聚合 jank 百分比，来自 `JankTracker`（[`frameworks/base/libs/hwui/JankTracker.cpp:102`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/JankTracker.cpp#L102) `calculateLegacyJank`，:136 `totalDuration > mFrameIntervalLegacy` 判 jank）
- `adb shell dumpsys SurfaceFlinger --latency` 连续抓若干次可算"掉帧率"：`actualPresentTime` 相邻差若为 2 个 vsync 周期即掉一帧
- 打开 `debug.choreographer.vsync=false`（[`frameworks/base/core/java/android/view/Choreographer.java:143`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L143)）可绕开 vsync 直接跑，用于区分"是 vsync 分发问题还是绘制问题"

## 6. 与其他流程的衔接

### 6.1 H-ACTIVITY-TO-RENDER（FLOW-03 → 本流程，direction: in）

FLOW-03 结束时，`ActivityThread` 已完成 `onResume`，`ViewRootImpl.setView`（[`frameworks/base/core/java/android/view/ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362)）已被调用，`mWindowSession.addToDisplayAsUser`（`:1476`）返回了有效的 `SurfaceControl` 与 `InputChannel`。**本流程从这里接**：

- 上游给的"就绪信号"是 `mAdded = true` + `requestLayout()`（`:1450`）
- 本流程第一个动作是 `scheduleTraversals`（`:2689`）→ `postCallback(CALLBACK_TRAVERSAL)`，然后在下一个 vsync 上由 `Choreographer.doFrame`（[`frameworks/base/core/java/android/view/Choreographer.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L846)）驱动首次 `performTraversals`
- 反向的"我画完了"信号是 `reportDrawFinished`（`:4852`）→ `mWindowSession.finishDrawing`（[`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2694`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2694)），WMS 据此把窗口从"未绘制"转为"已布局"

注意时序陷阱：`requestLayout()` 在 `addToDisplay` **之前**（`:1444-1476`），注释明确说明目的是保证首次 relayout 先于任何系统事件。这意味着 `scheduleTraversals` 可能在 SurfaceControl 还不存在时就执行，`draw()` 里 `!surface.isValid()` 会直接返回 false（[`frameworks/base/core/java/android/view/ViewRootImpl.java:5158`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L5158) 附近），直到 relayout 返回后才真正出帧。

### 6.2 H-RENDER-TO-INPUT（本流程 → FLOW-06，direction: out）

本流程 commit 阶段完成后，通过 `updateInputFlinger(vsyncId, frameBeginTime)`（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:3997`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L3997)）把窗口信息推给 InputFlinger：

- 数据来源：`buildWindowInfos`（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:4088`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L4088)），逐 layer 调 `Layer::fillInputInfo`（[`frameworks/native/services/surfaceflinger/Layer.cpp:2536`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2536)）
- 可见性判定：`WindowInfo::InputConfig::NOT_VISIBLE` 由 `!isVisibleForInput()` 决定（[`frameworks/native/services/surfaceflinger/Layer.cpp:2560`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2560)）
- 投递方式：`BackgroundExecutor` 异步执行（[`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:4024`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L4024) 起），最终 `mWindowInfosListenerInvoker->windowInfosChanged(...)`
- 时机有两处：`mustComposite == false` 时在 commit 尾部（`:2647`），否则在 composite 尾部（`:2872`）

**这条边界的语义**：只有"本帧被 commit 并且 buffer 已被 latch"的窗口才会以可见状态进入 InputDispatcher 的目标查找。这解释了为什么"窗口已显示但点不到"通常不是输入问题，而是 SF 侧 `isVisibleForInput` 还是 false（比如 buffer 还没 latch 上来）。

### 6.3 H-BINDER-USED-BY-RENDER（FLOW-04 → 本流程，direction: in）

FLOW-04 提供的 Binder 能力在本流程里的四处使用，性质完全不同：

| 用途 | 调用点 | 类型 | 频率 |
| --- | --- | --- | --- |
| 建 vsync 连接 | [`frameworks/native/libs/gui/DisplayEventReceiver.cpp:43`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventReceiver.cpp#L43) → [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2084`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2084) | 同步 transact，且传递 fd（`stealReceiveChannel`，[`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:211`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L211)） | 每个 Choreographer 一次（UI 线程 + RenderThread 各一次） |
| 请求下个 vsync | [`frameworks/native/libs/gui/DisplayEventReceiver.cpp:89`](../../../../../AOSP/aosp/frameworks/native/libs/gui/DisplayEventReceiver.cpp#L89) → [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:377`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L377) | 同步 transact（AIDL oneway 语义由实现决定） | 每帧一次 |
| BufferQueue 出队/入队 | [`frameworks/native/libs/gui/Surface.cpp:587`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L587) / `:1121` | 走 `IGraphicBufferProducer`，但**BLAST 下 BBQ 在应用进程内**（[`frameworks/native/libs/gui/BLASTBufferQueue.cpp:169`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L169) 注释："since the adapter is in the client process"），所以这两次实际是**进程内调用**，不是 Binder | 每帧两次 |
| 提交 transaction | `BLASTBufferQueue::onFrameAvailable`(:714) → `SurfaceComposerClient::Transaction::apply` → [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:5019`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L5019) | oneway transact | 每帧一次 |

**最关键的设计点**：BLAST 把 BufferQueue 搬到了应用进程，于是 `dequeueBuffer`/`queueBuffer` 不再有 Binder 开销（这是 Android 10 之后 BLAST 相对 ASurface 的主要收益）。真正跨进程的只剩"提交 transaction"这一次 oneway，以及每次请求 vsync 的一次同步调用。`H-BINDER-USED-BY-RENDER` 在本流程中的实际重量远小于 FLOW-04 的通用描述，排查渲染性能时**不应**把 dequeue/queue 当作 Binder 热点。

**sideband 通路的 Binder 开销更低**：`Surface::setSidebandStream`（[`libgui/Surface.cpp:155`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L155)）只在**建立/切换**时调一次（走 Transaction 或 `IGraphicBufferProducer`），此后每帧由 HWC 直接消费句柄，应用进程与 SF 之间**没有任何每帧调用**。所以 sideband 的 IPC 成本是「一次性」的，与普通 layer 的每帧 transaction 完全不同。

### 6.4 sideband 与 TIF-03 的衔接

§3.10 补记的 sideband 路径，其**上游**在 `10-tv-playback-hdmi.md` §3.7。两份文档的分工：

| 关注点 | 本文档（FLOW-05） | TIF-03 |
| --- | --- | --- |
| `openStream` 之前（HAL、TV 服务） | — | ✅ |
| `setSidebandStream` 之后（SF、Layer、HWC） | ✅ §3.10 | 只给结论 |
| 合成类型与 buffer 关系 | ✅ 深入 | 一句带过 |

读法建议：想搞清「HDMI 信号怎么进来的」看 TIF-03 §3.7；想搞清「进来之后 SF 怎么处理」看本文档 §3.10。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `Choreographer.doFrame` | [`frameworks/base/core/java/android/view/Choreographer.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L846) | UI 线程一帧总入口，按序跑四类回调 |
| `Choreographer.postCallbackDelayedInternal` | [`frameworks/base/core/java/android/view/Choreographer.java:521`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L521) | 把回调插入 queue 并触发 `scheduleFrameLocked` |
| `Choreographer.scheduleFrameLocked` | [`frameworks/base/core/java/android/view/Choreographer.java:781`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L781) | 决定立即 vs 投递 `MSG_DO_SCHEDULE_VSYNC` |
| `Choreographer.scheduleVsyncLocked` | [`frameworks/base/core/java/android/view/Choreographer.java:1050`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L1050) | 调 `mDisplayEventReceiver.scheduleVsync()` |
| `FrameDisplayEventReceiver.onVsync` | [`frameworks/base/core/java/android/view/Choreographer.java:1347`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L1347) | 异步消息按 vsync 时间戳投递（:1379 `setAsynchronous`） |
| `Choreographer.doCallbacks` | [`frameworks/base/core/java/android/view/Choreographer.java:964`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L964) | 按 dueTime 取回调逐个执行 |
| `ViewRootImpl.setView` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362) | 窗口就绪，`requestLayout` + `addToDisplayAsUser` |
| `ViewRootImpl.scheduleTraversals` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:2689`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2689) | 置同步屏障 + post `CALLBACK_TRAVERSAL` |
| `ViewRootImpl.doTraversal` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:2709`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2709) | 移除屏障后调 `performTraversals` |
| `ViewRootImpl.performTraversals` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:3159`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3159) | relayout → measure → layout → draw 主流程 |
| `ViewRootImpl.performMeasure` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:4480`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4480) | 打 `measure` trace 并调 `mView.measure` |
| `ViewRootImpl.performLayout` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:4546`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4546) | 打 `layout` trace 并 `host.layout` |
| `ViewRootImpl.performDraw` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:4945`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4945) | 打 `draw-<tag>` trace，调 `draw(...)` |
| `ViewRootImpl.draw` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:5154`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L5154) | 分配 dirty、走硬件渲染分支 |
| `ThreadedRenderer.draw` | [`frameworks/base/core/java/android/view/ThreadedRenderer.java:795`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ThreadedRenderer.java#L795) | 录 DisplayList 后 `syncAndDrawFrame` |
| `RenderProxy.syncAndDrawFrame` | [`frameworks/base/libs/hwui/renderthread/RenderProxy.cpp:175`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderProxy.cpp#L175) | 转发到 `DrawFrameTask::drawFrame` |
| `DrawFrameTask.drawFrame` | [`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:72`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L72) | `postAndWait`，UI 线程在此阻塞 |
| `DrawFrameTask.run` | [`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:89`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L89) | RenderThread 侧：sync → draw |
| `DrawFrameTask.syncFrameState` | [`frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp:167`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/DrawFrameTask.cpp#L167) | 上传纹理、`prepareTree`，决定能否放行 UI 线程 |
| `RenderThread.frameCallback` | [`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:132`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L132) | RenderThread 自己的 vsync 入口，延后 1/4 帧执行 |
| `RenderThread.dispatchFrameCallbacks` | [`frameworks/base/libs/hwui/renderthread/RenderThread.cpp:426`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/RenderThread.cpp#L426) | 执行帧回调并提前 `requestVsync` |
| `CanvasContext.draw` | [`frameworks/base/libs/hwui/renderthread/CanvasContext.cpp:562`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/CanvasContext.cpp#L562) | 录 draw op、设 frame timeline、swap |
| `EglManager.swapBuffers` | [`frameworks/base/libs/hwui/renderthread/EglManager.cpp:613`](../../../../../AOSP/aosp/frameworks/base/libs/hwui/renderthread/EglManager.cpp#L613) | 真正的 `eglSwapBuffersWithDamageKHR`（:621） |
| `Surface.dequeueBuffer` | [`frameworks/native/libs/gui/Surface.cpp:587`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L587) | 应用侧出队，转 `IGraphicBufferProducer` |
| `Surface.queueBuffer` | [`frameworks/native/libs/gui/Surface.cpp:1121`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L1121) | 应用侧入队，带 acquire fence |
| `BufferQueueProducer.dequeueBuffer` | [`frameworks/native/libs/gui/BufferQueueProducer.cpp:391`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L391) | 出队主逻辑 |
| `BufferQueueProducer.waitForFreeSlotThenRelock` | [`frameworks/native/libs/gui/BufferQueueProducer.cpp:285`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L285) | 五态计数与 `mMaxDequeuedBufferCount` 校验 |
| `BufferQueueProducer.queueBuffer` | [`frameworks/native/libs/gui/BufferQueueProducer.cpp:847`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L847) | 入队主逻辑，:951 `mBufferState.queue()` |
| `BufferQueueProducer.dequeue`（状态迁移） | [`frameworks/native/libs/gui/BufferQueueProducer.cpp:506`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L506) | FREE → DEQUEUED |
| `BufferState` | [`frameworks/native/libs/gui/include/gui/BufferSlot.h:32`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/BufferSlot.h#L32) | 五态定义与状态表注释 |
| `BufferQueueCore.getMaxBufferCountLocked` | [`frameworks/native/libs/gui/BufferQueueCore.cpp:237`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueCore.cpp#L237) | buffer 总数 = acquired + dequeued (+1) |
| `BLASTBufferQueue`（构造） | [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:169`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L169) | :183 `setMaxDequeuedBufferCount(2)` 造成三缓冲 |
| `BLASTBufferQueue.acquireNextBufferLocked` | [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:523`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L523) | QUEUED → ACQUIRED，并写入 sync transaction |
| `BLASTBufferQueue.onFrameAvailable` | [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:714`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L714) | 生产者入队后的消费者回调，提交 transaction |
| `SurfaceFlinger.createDisplayEventConnection` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2084`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2084) | app 建 vsync 连接的 SF 入口 |
| `Scheduler.createDisplayEventConnection` | [`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:360`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L360) | 按 cycle 取 EventThread 并挂 choreographer |
| `EventThreadConnection.stealReceiveChannel` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:211`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L211) | 把 BitTube 的读端 fd 交给 app |
| `EventThread.requestNextVsync` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:377`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L377) | 把连接置为 `VSyncRequest::Single` |
| `EventThread.getLatestVsyncEventData` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:390`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L390) | 同步取预测（Choreographer 用它算 `getFrameDelay`） |
| `EventThread.onVsync` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:423`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L423) | 把 vsync 塞进 `mPendingEvents` |
| `EventThread.dispatchEvent` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:701`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L701) | 逐 consumer 补 frame timeline 并写 BitTube |
| `EventThread.generateFrameTimeline` | [`frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp:644`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/EventThread.cpp#L644) | 生成 vsyncId 与多个候选 timeline |
| `VSyncDispatchTimerQueueEntry::callback` | [`frameworks/native/services/surfaceflinger/Scheduler/VSyncDispatchTimerQueue.cpp:203`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/VSyncDispatchTimerQueue.cpp#L203) | 定时器到点后调用 `mCallback(vsync, wakeup, deadline)`（:210），vsync 变唤醒动作的唯一出口 |
| `Scheduler.onFrameSignal` | [`frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp:187`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/Scheduler.cpp#L187) | 一帧的调度者：先 commit（:220）再 composite（:265） |
| `FrameTargeter.beginFrame` | [`frameworks/native/services/surfaceflinger/Scheduler/src/FrameTargeter.cpp:55`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Scheduler/src/FrameTargeter.cpp#L55) | 算 expectedPresentTime；:113 判 `mFrameMissed` |
| `SurfaceFlinger.onComposerHalVsync` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2124`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2124) | HWC vsync 回调节点，只喂 `addResyncSample` |
| `SurfaceFlinger.commit` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2507`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2507) | commit 阶段：latch、transaction、刷刷新率 |
| `SurfaceFlinger.latchBuffers` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:4489`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L4489) | 遍历 layer 判 `hasReadyFrame` 并 latch |
| `Layer.latchBufferImpl` | [`frameworks/native/services/surfaceflinger/Layer.cpp:4195`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L4195) | 检查 acquire fence 后 `updateTexImage` |
| `Layer.updateTexImage` | [`frameworks/native/services/surfaceflinger/Layer.cpp:3602`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3602) | 记录 acquire/latch 时间到 TimeStats 与 FrameTracer |
| `SurfaceFlinger.composite` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:2659`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2659) | composite 阶段：组装 refreshArgs 后调 CE |
| `CompositionEngine.present` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/CompositionEngine.cpp:130`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/CompositionEngine.cpp#L130) | 逐 output `prepare` 再 `present` |
| `Output.present` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:433`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L433) | 合成固定流水线（:459-:481） |
| `Output::prepareFrame` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1115`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1115) | 同步准备帧；:1125 调 `chooseCompositionStrategy` 问 HWC 要策略（异步包装见 :1144 `chooseCompositionStrategyAsync`） |
| `Output.composeSurfaces` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1308`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1308) | GPU client composition，:1387 调 RenderEngine |
| `Output.presentFrameAndReleaseLayers` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp:1587`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Output.cpp#L1587) | present 并逐层交 release fence |
| `Display.chooseCompositionStrategy` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp:236`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/Display.cpp#L236) | 调 `getDeviceCompositionChanges` |
| `HWComposer.getDeviceCompositionChanges` | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:455`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L455) | HWC validate / presentOrValidate，回填 changedTypes |
| `HWComposer.presentAndGetReleaseFences` | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:570`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L570) | 真正 present，取 present/release fence |
| `OutputLayer.updateCompositionState` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:283`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L283) | 决定 `forceClientComposition` 的各类条件（:310/:368） |
| `OutputLayer.requiresClientComposition` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:770`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L770) | 最终判定该层是否 GPU 合成 |
| `SurfaceFrame.classifyJankLocked` | [`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:545`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L545) | 掉帧归因核心，:571 算 deadlineDelta |
| `TokenManager.generateTokenForPredictions` | [`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp:807`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.cpp#L807) | 生成 vsyncId 并保存预测 |
| `JankType` | [`frameworks/native/libs/gui/include/gui/JankInfo.h:22`](../../../../../AOSP/aosp/frameworks/native/libs/gui/include/gui/JankInfo.h#L22) | 掉帧类型 bitmask 定义 |
| `SurfaceFlinger.updateInputFlinger` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:3997`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L3997) | 把 WindowInfo 推给 InputFlinger（H-RENDER-TO-INPUT） |
| `Layer.fillInputInfo` | [`frameworks/native/services/surfaceflinger/Layer.cpp:2536`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L2536) | 构造单窗口的输入信息，:2560 置 NOT_VISIBLE |
| `WindowManagerService.addWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:1448`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L1448) | 窗口注册，:2651 `createSurfaceControl` |
| `WindowManagerService.relayoutWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2188`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2188) | 计算 frame 并下发 SurfaceControl |
| `WindowManagerService.finishDrawingWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2694`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2694) | 首帧绘制完成的上报落点 |
| `SurfaceFlinger.dumpStatsLocked` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:6278`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6278) | `--latency` 的实现入口 |
| `SurfaceFlinger.dumpFrameTimeline` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:6305`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6305) | `--frametimeline` 的实现入口 |
| `atrace k_categories` | [`frameworks/native/cmds/atrace/atrace.cpp:104`](../../../../../AOSP/aosp/frameworks/native/cmds/atrace/atrace.cpp#L104) | trace category 定义（gfx/view/input/wm/sched） |
| `FrameTracer.kFrameTracerDataSource` | [`frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h:68`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTracer/FrameTracer.h#L68) | perfetto 数据源 `android.surfaceflinger.frame` |
| `FrameTimeline.kFrameTimelineDataSource` | [`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h:489`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h#L489) | perfetto 数据源 `android.surfaceflinger.frametimeline` |
| `JTvInputHal` openStream | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:105`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L105) | HAL 返回 `AidlNativeHandle` sideband 流 |
| `JTvInputHal` NativeHandle | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:111`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L111) | `NativeHandle::create(dupFromAidl(...))` |
| `JTvInputHal` setSidebandStream | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:115`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L115) | 把句柄交给 Surface（**sideband 链路起点**） |
| `Surface::setSidebandStream` | [`frameworks/native/libs/gui/Surface.cpp:155`](../../../../../AOSP/aosp/frameworks/native/libs/gui/Surface.cpp#L155) | libgui 转发到 IGraphicBufferProducer |
| `BufferQueueProducer::setSidebandStream` | [`frameworks/native/libs/gui/BufferQueueProducer.cpp:1439`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BufferQueueProducer.cpp#L1439) | 非 BLAST 路径：写 mCore->mSidebandStream + 通知监听者 |
| `BLASTBufferQueue::setSidebandStream` | [`frameworks/native/libs/gui/BLASTBufferQueue.cpp:968`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L968) | BLAST 路径：走 Transaction |
| `eSidebandStreamChanged` 处理 | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:5499`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L5499) | 事务里分派到 Layer |
| `Layer::setSidebandStream` | [`frameworks/native/services/surfaceflinger/Layer.cpp:3439`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3439) | 记录 sideband 状态 + 维护 tunnel mode 计数 |
| `Layer::latchSidebandStream` | [`frameworks/native/services/surfaceflinger/Layer.cpp:3575`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3575) | 与 latchBuffer 并列的 latch 路径 |
| `Composition::SIDEBAND` 分支 | [`frameworks/native/services/surfaceflinger/Layer.cpp:680`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L680) | 决定合成类型为 SIDEBAND（条件含 !hasFrame） |
| `hasBufferOrSidebandStream` | [`frameworks/native/services/surfaceflinger/FrontEnd/LayerSnapshot.cpp:162`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/FrontEnd/LayerSnapshot.cpp#L162) | sideband 视同有内容，不等 fence |
| `writeSidebandStateToHWC` | [`frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp:622`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/CompositionEngine/src/OutputLayer.cpp#L622) | composite 阶段把句柄交给 HWC |
| `HWC2::Layer::setSidebandStream` | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp:914`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L914) | 能力检查入口 |
| `SIDEBAND_STREAM` 能力检查 | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp:920`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L920) | 不支持则 `Error::UNSUPPORTED` |
| `setLayerSidebandStream` 调用 | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp:925`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L925) | 真正下发到 composer HAL |
| `TunnelModeEnabledReporter` | [`frameworks/native/services/surfaceflinger/TunnelModeEnabledReporter.cpp:31`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/TunnelModeEnabledReporter.cpp#L31) | tunnel mode 状态广播 |
| `addTunnelModeEnabledListener` | [`frameworks/native/libs/gui/SurfaceComposerClient.cpp:3018`](../../../../../AOSP/aosp/frameworks/native/libs/gui/SurfaceComposerClient.cpp#L3018) | 客户端注册 tunnel mode 监听 |
| `Composition::SIDEBAND` 定义 | [`hardware/interfaces/graphics/composer/aidl/android/hardware/graphics/composer3/Composition.aidl:75`](../../../../../AOSP/aosp/hardware/interfaces/graphics/composer/aidl/android/hardware/graphics/composer3/Composition.aidl#L75) | 合成类型常量 = 5 |
