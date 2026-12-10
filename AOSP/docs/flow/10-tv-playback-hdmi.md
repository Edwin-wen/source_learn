---
doc_id: TIF-03
title: TV 播放链路与 HDMI/CEC 控制：从 Tuner 硬件与 HDMI 输入到屏幕
owner: tv-playback
status: done
confidence: medium
scope_in:
  - "av/services/tuner（mediatuner 进程）：TunerService/Frontend/Demux/Filter/Dvr/Descrambler/Lnb 的 AIDL 服务壳"
  - "Tuner HAL 接口契约（tv/tuner 1.0 + 1.1 HIDL、aidl/）与 FMQ / AV 共享内存的数据出口"
  - "media/jni/tuner 与 android_media_tv_Tuner.cpp：Java Tuner/Filter/Demux/Descrambler 到 native 的绑定"
  - "TvView → TvInputManager.Session → TvInputManagerService → TvInputService.Session 的 Surface 传递"
  - "TvInputHardwareManager / TvInputHal / JTvInputHal：HDMI 输入以 sideband stream 进入 SurfaceFlinger"
  - "HdmiControlService 与 hdmi/ 包：CEC 逻辑地址分配、消息路由、TV/Playback 角色差异"
  - "HPD 热插拔、EDID 在 framework 的可见边界、HDCP 等级变化在显示栈的落点"
  - "CEC User Control → Android KeyEvent 的注入路径"
scope_out:
  - "输入源注册与 TvProvider 数据模型（TIF-01，08-tv-input-framework.md）"
  - "TunerResourceManagerService 优先级模型与资源仲裁/抢占（TIF-02，09-tv-tuner-resource.md）"
  - "vendor Tuner HAL / HDMI RX / CEC 控制器固件实现（不在本树）"
  - "BufferQueue、SurfaceFlinger 合成主循环、Choreographer（FLOW-05，05-display-render.md）"
  - "InputDispatcher 派发与焦点窗口（FLOW-06，06-input.md）"

entry_anchor: "TunerService::TunerService @ frameworks/av/services/tuner/TunerService.cpp:55"
exit_anchor:  "HdmiCecLocalDevice::injectKeyEvent @ frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java:826"

handoff:
  - peer: TIF-02
    direction: in
    anchor_id: "H-TUNER-TO-HAL"
    from: "TIF-02 仲裁通过，TRM 授予 frontendHandle/demuxHandle，TunerResourceManager.requestFrontend 返回 true 并写回句柄"
    to:   "Tuner.requestFrontend 用该 handle 调 nativeOpenFrontendByHandle → TunerService::openFrontend 经 ITuner::openFrontendById 打开硬件"
  - peer: TIF-01
    direction: in
    anchor_id: "H-TIF-TO-PLAYBACK"
    from: "TIF-01 中 Session 建立完成，TvView 的 SurfaceView 已 surfaceCreated 并拿到 Surface"
    to:   "TvView.setSessionSurface → Session.setSurface → TvInputManagerService.setSurface → TvInputService.Session.onSetSurface 开始渲染"
  - peer: TIF-03
    direction: both
    anchor_id: "H-PLAYBACK-TO-HDMI"
    from: "播放中用户切到 HDMI 输入，或 CEC <Active Source>/<Routing Change> 到达，需要 HdmiControlService 介入"
    to:   "HdmiControlService.handleCecCommand 分发给 HdmiCecLocalDeviceTv/Playback，并驱动 TvInputHardwareManager 的 hotplug 状态"

open_questions:
  - "vendor Tuner HAL 实现不在本树：hardware/interfaces/tv/tuner/1.0/default/ 与 aidl/default/ 是参考实现，AIDL default 通过 dtv_plugin.cpp:23 的 dlopen 加载厂商插件，真正的调谐/解复用逻辑在插件 so 里，本树看不到。"
  - "HDMI RX 侧的 EDID 读取不在 Android framework：tv/hdmi/connection HAL 只有 getPortInfo/isConnected/setHpdSignal（IHdmiConnection.aidl:33/42/73），没有任何 EDID 传输方法；TV 输入口 EDID 由 HDMI RX 驱动/vendor HAL 自行处理，本树无法追。"
  - "HDCP 协商本体在 HWC/composer 与 sink 之间，SurfaceFlinger 只收到结果（SurfaceFlinger.cpp:2143 用负 vsync timestamp 编码传递），composer HAL 实现不在本树，故密钥交换与重认证细节未查实。"
  - "HDMI 输入的 TvInputService 实现（HdmiInputService）不在 AOSP 主干：全树 grep 不到 HardwareSession 的 HDMI 子类，只有 cts 的 HardwareSessionTest 与 frameworks 的抽象类；厂商 TV 上该服务由 vendor 提供。"
  - "CEC <User Control Pressed> 的按键重复由 FOLLOWER_SAFETY_TIMEOUT=550ms 兜底松键（HdmiCecLocalDevice.java:68），但真实松键依赖对端发 <User Control Released>，若对端不发则表现为长按后自动断开，未在设备上验证。"
  - "TunerService 没有实现 dump()，dumpsys media.tuner 拿不到内部状态；只能靠 logcat 的 TunerService/TunerFilter 等 TAG 与 dumpsys tv_tuner_resource_mgr 间接观察。"
---

## 1. 一句话总览

TV 播放有两条物理上完全不同的通路，但最终都汇到同一个 SurfaceFlinger layer：**Tuner 通路**是 `mediatuner` 进程把 `ITuner` → `IFrontend.tune` → `IDemux.openFilter(tpid)` 的硬件解复用结果，通过 **FMQ 环形队列**（SECTION/PES/TS filter）或 **AV 共享内存句柄**（AUDIO/VIDEO media filter）交给应用进程的 `Tuner`/`Filter`，应用再自己解码并写进 `TvView` 的 SurfaceView 的 BufferQueue；**HDMI 通路**则完全不经过 BufferQueue——`TvInputHal` 把 HAL `openStream` 返回的 `NativeHandle` 直接 `Surface::setSidebandStream`，SurfaceFlinger 把整块硬件码流作为 sideband 交给 HWC 合成。控制面由 `HdmiControlService` 统一承担：CEC 逻辑地址经「Polling Message 抢占」分配，消息按目的逻辑地址路由到 `HdmiCecLocalDeviceTv`（ADDR_TV=0）或 `HdmiCecLocalDevicePlayback`（属性指定），`<User Control Pressed>` 被翻译成 Android KeyEvent 并带 `SOURCE_HDMI` 注入输入系统。

## 2. 时序图

![10-tv-playback-hdmi 流程图 1](./images/10-tv-playback-hdmi-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant APP as TV App<br/>(TvView + Tuner API)
    participant TIF as TvInputManagerService<br/>(system_server)
    participant TIM as media.tuner<br/>(TunerService)
    participant HAL as Tuner/HDMI HAL<br/>(vendor)
    participant SF as SurfaceFlinger / HWC
    participant HCS as HdmiControlService<br/>(system_server)

    Note over TIF,TIM: ① 服务起点：TRM 写 tuner.server.enable 拉起 media.tuner
    TIF->>TIM: mediatuner.rc:14 属性触发 → main_tunerservice.cpp:32
    TIM->>HAL: waitForService("ITuner/default") + getFrontendIds/getDemuxIds
    TIM->>TIF: setFrontendInfoList / setDemuxInfoList（回填 TRM）

    Note over APP,HAL: ② 打开与锁频（H-TUNER-TO-HAL）
    APP->>TIF: TRM.requestFrontend → frontendHandle
    APP->>TIM: nativeOpenFrontendByHandle(handle)
    TIM->>HAL: ITuner::openFrontendById(id) → IFrontend
    APP->>TIM: nativeTune(type, settings)
    TIM->>HAL: IFrontend::tune(FrontendSettings) → 硬件锁频

    Note over APP,HAL: ③ 建 Demux 与 Filter
    APP->>TIF: TRM.requestDemux → demuxHandle
    APP->>TIM: nativeOpenDemuxByhandle → ITuner::openDemuxById
    APP->>TIM: nativeOpenFilter → IDemux::openFilter → IFilter
    APP->>TIM: IFilter::getQueueDesc（FMQ 描述符）
    APP->>TIM: IFilter::configure{ts, tpid=PID} → 硬件写 PID 表
    APP->>TIM: IFilter::start()

    Note over HAL,APP: ④ 数据出口两条
    HAL-->>TIM: onFilterEvent(DATA_READY)
    TIM-->>APP: FilterCallback.onFilterEvent
    APP->>TIM: Filter.read() → copyData 从 FMQ 拷出（出口 A）
    TIM-->>APP: MediaEvent.getLinearBlock/getAvDataId（出口 B，免拷贝）
    APP->>APP: MediaCodec 解码 → 写 TvView 的 Surface

    Note over APP,SF: ⑤ Surface 传递（H-TIF-TO-PLAYBACK）
    APP->>APP: SurfaceView.surfaceCreated → holder.getSurface()
    APP->>TIF: Session.setSurface → onSetSurface（或转 hardware session）
    APP-->>SF: 解码输出 queueBuffer → BufferQueue → 合成上屏

    Note over HCS,SF: ⑥ HDMI 输入（sideband，不经 BufferQueue）
    HAL-->>HCS: onHotplugEvent(port, connected)
    HCS->>HCS: initPortInfo + 逻辑地址重分配 + announceHotplugEvent
    HCS-->>TIF: IHdmiHotplugEventListener → input state 变化
    APP->>TIF: acquireTvInputHardware → ITvInputHardware.setSurface
    TIF->>HAL: ITvInput::openStream → NativeHandle
    TIF->>SF: Surface::setSidebandStream(handle) → HWC 直通

    Note over HCS,APP: ⑦ CEC 控制与按键（H-PLAYBACK-TO-HDMI）
    HAL-->>HCS: onCecMessage(src, dst, body)
    HCS->>HCS: handleCecCommand 校验 → dispatchMessageToLocalDevice
    HCS->>APP: <Active Source> → deviceSelect 切输入
    HCS->>APP: <User Control Pressed> → injectKeyEvent(SOURCE_HDMI)
```

</details>

## 3. 分阶段详解

### 3.1 阶段零：谁把 `mediatuner` 拉起来

服务在 rc 里是 `disabled`+`oneshot`，靠属性点火：[`mediatuner.rc:14`](../../../../../AOSP/aosp/frameworks/av/services/tuner/mediatuner.rc#L14) `on property:tuner.server.enable=true`；写属性的是 TRM —— [`TunerResourceManagerService.java:154`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L154) 在 `onStart` 里判 `ro.tuner.lazyhal`，非 lazy 就 `SystemProperties.set("tuner.server.enable","true")`。[`main_tunerservice.cpp:32`](../../../../../AOSP/aosp/frameworks/av/services/tuner/main_tunerservice.cpp#L32) `main()` 再校验一次（`:35-36`），不满足直接退出；`:47-51` **先试 HIDL 再退 AIDL**（`TunerHidlService::instantiate()` 失败才 `TunerService::instantiate()`）。

**为什么这样设计**：Tuner 是可选硬件，属性门控 + lazy HAL 保证无 Tuner 设备连进程都不起；有 Tuner 时 TRM 是唯一知道本机 frontend/demux 数量的组件，由它点火最自然（[`TunerService.cpp:75`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L75) 的 lazy 分支 `:77-81`，HAL 侧对应 `aidl/default/service.cpp` 的 `LAZY_HAL`）。

### 3.2 阶段一：打开硬件 —— `ITuner`

`TunerService` 构造函数（[`TunerService.cpp:55`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L55)）先连 HAL：`:57` `AServiceManager_waitForService("...ITuner/default")`，`:61-65` 问 `getInterfaceVersion` 并把 AIDL 版本折算成内部版本号（AIDL v1 == 老 HIDL 2.0），`:68` 调 `updateTunerResources()`。

资源回填分三路：`getTRMFrontendInfos`（`:298`）、`getTRMDemuxInfos`（`:323`，仅 ≥2.0 有输出）、`getTRMLnbHandles`（`:349`），汇总在 `:292` → [`TunerHelper.cpp:86`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L86) binder 调 `tv_tuner_resource_mgr` 的三个 `set*InfoList`。

**句柄即票据**：Java 只传一个 int，[`TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108) 把 `type` 塞最高字节、`id` 塞次高字节、低 16 位自增序号；反解在 `:104` `(h & 0x00ff0000) >> 16`。所以 Java 传下来的 handle 不是 HAL id。

三个打开入口：**frontend** [`TunerService.cpp:172`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L172) → `openFrontendById` → 包 `TunerFrontend`（[`TunerFrontend.cpp:34`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFrontend.cpp#L34)）；**demux** `:85`，≤2.0 时 HAL 只有无参 `openDemux()`，走 `:101-107` 回退，否则 `:108-116` 按 id（AIDL 侧 [`ITuner.aidl:66`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/ITuner.aidl#L66) vs `:181`，这是多 demux 支持的分水岭）；**descrambler/lnb** `:207`/`:184`/`:195`，descrambler 的 handle 参数被注释掉（`:210`）因为 HAL 不需要 id。

HAL 契约：`ITuner.hal:28` `interface ITuner`、`:53` `openFrontendById`、`:66` `openDemux`；1.1 版 `ITuner.hal:27` 仅加 DTMB 能力与 `setMaxNumberOfFrontends`。

### 3.3 阶段二：锁频 —— `IFrontend.tune`

Java 入口 `Tuner.tune(settings)`（[`Tuner.java:1199`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1199)）做三件事：类型一致性检查（`:1201-1209`，同一实例不能换 frontend 类型）、版本门控（`:1211-1224`，DTMB ≥1.1、IPTV ≥3.0）、资源请求 + 下发。

资源路径是 `H-TUNER-TO-HAL` 的物理落点：[`Tuner.java:2711`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2711) `checkResource` → `requestResource`（`:2749`）→ `requestFrontend`（`:1371`），其中 `:1381` 调 TRM 拿句柄，**同一函数体内 `:1387` 立刻 `nativeOpenFrontendByHandle(mFrontendHandle)`** —— TRM 给票据，native 拿票据开硬件。真正下发在 `:1233` `nativeTune`。

JNI 到 HAL 共 6 跳，全在本树可查：

```
Tuner.nativeTune                       Tuner.java:1233
 → android_media_tv_Tuner_tune         android_media_tv_Tuner.cpp:3814
 → JTuner::tune                        android_media_tv_Tuner.cpp:1888
 → FrontendClient::tune                FrontendClient.cpp:50
 → ITunerFrontend::tune（binder）
 → TunerFrontend::tune                 TunerFrontend.cpp:57
 → IFrontend::tune（binder）           IFrontend.hal:61
```

`TunerFrontend::tune` 本体只有 `return mFrontend->tune(settings);` —— 服务壳不做加工，**比 HIDL 时代的 `TunerHidlFrontend` 薄得多**（`av/services/tuner/hidl/` 那套还要做类型转换）。锁频结果异步回来：`IFrontend::setCallback`（`IFrontend.hal:43`）注册回调，经 [`TunerFrontend.cpp:120`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFrontend.cpp#L120) `FrontendCallback::onEvent` 转成 `ITunerFrontendCallback`。状态查询用 `IFrontend::getStatus`（`IFrontend.hal:132`），可批量问信号强度/SNR/BER/锁定符。

### 3.4 阶段三：Demux + Filter —— PID 过滤在硬件里

`Tuner.openFilter(...)`（[`Tuner.java:2265`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2265)）：≥3.0 先 `configureDemuxInternal` 确认 demux 支持该 mainType（`:2268-2275`）；`checkResource(DEMUX)` → `requestDemux`（`:2664`）→ `:2672` `nativeOpenDemuxByhandle`（JNI `:4698` → `JTuner::openDemux` `:1950` → `TunerClient::openDemux` `:97` → `TunerService::openDemux` `:85`）；`:2282` `nativeOpenFilter` → `JTuner::openFilter`（`:2078`）→ `DemuxClient::openFilter`（[`DemuxClient.cpp:61`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/DemuxClient.cpp#L61)）→ `TunerDemux::openFilter`（[`TunerDemux.cpp:70`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDemux.cpp#L70)）→ `IDemux::openFilter`（`IDemux.hal:59`）。

**四个对象的分工**（必答问题 4）：

| 对象 | 一句话职责 | 关键证据 | 是否在数据路径上 |
| --- | --- | --- | --- |
| **Demux** | 把选定的 frontend 码流按 filter 类型分流；本身不产出数据，只做「分发器 + 资源容器」 | `IDemux.hal:41` `setFrontendDataSource`（**必调，漏了 filter 收不到任何数据**）；`openFilter`:59 / `openDvr`:134 / `openTimeFilter` | 是（硬件内部分发） |
| **Filter** | 真正的**硬件 PID 过滤**：按 tpid + 子类型把目标流抽出来，写进 FMQ 或 AV 共享内存 | `IDemux.hal:59` 建 + `IFilter.hal:61` configure + `types.hal:2200` `tpid` + `IFilter.hal:47` FMQ | 是（产出点） |
| **Descrambler** | 按 PID 注册解扰，密钥由 keyToken 关联到 CAS 会话；**不搬数据，只改硬件解扰开关** | `IDescrambler.aidl:48` `setKeyToken`、`:61` `addPid`；服务壳 [`TunerDescrambler.cpp:53`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDescrambler.cpp#L53)/`:57` | 否（旁路控制面） |
| **DVR** | 把 filter 输出重定向到「录制（落盘）/回放（从盘读）」两种相反方向 | [`IDvr.aidl:59`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IDvr.aidl#L59) `attachFilter`（挂数据源）、`:77` `start`、`:49` `configure(DvrSettings)` | 是（但方向由 DvrType 决定） |

**Filter 的 PID 过滤位置明确在硬件**，四步证据链：① `IDemux.hal:59` 把 `DemuxFilterType`（TS/MMTP/IP/TLV/ALP × SECTION/PES/TS/AUDIO/VIDEO/PCR/RECORD，`types.hal:1705` 起）交给 HAL；② PID 在 `types.hal:2199` `DemuxTsFilterSettings` 的 `:2200` `DemuxTpid tpid`（uint16）；③ 经 `IFilter::configure`（`IFilter.hal:61`）下发，服务壳 `TunerFilter::configure`（[`TunerFilter.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L104)）原样透传；④ 出去时 HAL 只回该 PID 载荷，写进 `getQueueDesc`（`IFilter.hal:47`）返回的 `fmq_sync<uint8_t>`。

Java 侧构造 tpid 在 `TsFilterConfiguration.Builder.setTpid`（`:75`），demo 见 [`SampleTunerTvInputUtils.java:134`](../../../../../AOSP/aosp/packages/apps/TV/tuner/sampletunertvinput/src/com/android/tv/samples/sampletunertvinput/SampleTunerTvInputUtils.java#L134)。`IFilter` 动作序列（AIDL）：`getQueueDesc`:52 → `configure`:70 → `start`:107 → 读数据 → `stop`:116 → `flush`:124 → `close`:60；服务壳对应 `TunerFilter.cpp` `:59`/`:104`/`:189`/`:208`/`:226`/`:241`，**每个方法先判 `mShared` 再判调用 pid** —— 共享 filter 有归属进程，非属主只能 getQueueDesc。

### 3.5 阶段四：数据怎么从 IFilter 到 Surface

**Tuner 数据不会自动进 Surface**，中间必须有消费者。两条出口由 filter 类型决定：

**出口 A：FMQ 拷贝（SECTION/PES/TS/passthrough）** —— `getQueueDesc` 拿描述符 → `FilterClient::getFilterMq`（[`FilterClient.cpp:254`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L254)）建 `AidlMQ`+`EventFlag`（`:267-268`）→ HAL 填一批就 `onFilterEvent(DATA_READY)` → 应用 `Filter.read()`（[`Filter.java:572`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java#L572)）→ `nativeRead`（`:256`）→ `FilterClient::copyData`（`:277`）：`availableToRead()` 夹 size，`mFilterMQ->read()`，读完 `wake(DATA_CONSUMED)`（`:284`）通知 HAL 腾空间。

**出口 B：AV 共享内存（AUDIO/VIDEO media filter）** —— `checkIsMediaFilter`（`:292`）判 TS/MMTP 的 AV 子类型；`checkIsPassthroughFilter`（`:314`）判 `isPassthrough`，**passthrough 不用共享内存**（数据走 FMQ 原样送 decoder）；非 passthrough 时 `handleAvShareMemory`（`:341`）调 `IFilter::getAvSharedHandle`（[`IFilter.aidl:146`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IFilter.aidl#L146)）拿 `NativeHandle`（`data[0]` 通常是 ION fd）。每个 `MediaEvent` 只带元数据：`getLinearBlock()`（`:146`，按需 map）、`getAvDataId()`（`:170`，安全音频时是 AudioTrack handle）、offset/dataLength。**安全内存（`isSecureMemory()==true`）不能 map**，只能把 avDataId 直喂 MediaCodec/AudioTrack —— 这是 DRM 要求。

**最后一公里**：解码由应用自己做（AOSP 无内建 Tuner 播放器）。demo 见 [`SampleTunerTvInputService.java:273`](../../../../../AOSP/aosp/packages/apps/TV/tuner/sampletunertvinput/src/com/android/tv/samples/sampletunertvinput/SampleTunerTvInputService.java#L273)；生产实现（`packages/apps/TV/tuner/`）走 ExoPlayer 的 `MpegTsPlayer`。

**A/V 同步**：`Tuner.getAvSyncHwId`（[`Tuner.java:1491`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1491)）→ `IDemux::getAvSyncHwId`（[`IDemux.aidl:76`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IDemux.aidl#L76)），id 填进 `MediaFormat.KEY_HARDWARE_AV_SYNC_ID`（[`MediaFormat.java:536`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaFormat.java#L536)），配合 `AudioTrack` 的 `FLAG_HW_AV_SYNC` 共用一个硬件时钟；时间戳问 `IDemux::getAvSyncTime`（[`IDemux.aidl:89`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IDemux.aidl#L89)）。

### 3.6 阶段五：`TvView` 的 Surface 怎么到 TvInputSession

`H-TIF-TO-PLAYBACK` 的实现，五跳全部可查：

```
TvView.resetSurfaceView()                       TvView.java:969
  └─ new SurfaceView(); setSecure(true)         TvView.java:975, 982
surfaceCreated(holder)                          TvView.java:139
  └─ mSurface = holder.getSurface()             TvView.java:140
  └─ setSessionSurface(mSurface)                TvView.java:992
       └─ mSession.setSurface(surface)          TvView.java:996
TvInputManager.Session.setSurface               TvInputManager.java:3070
  └─ mService.setSurface(mToken, surface, uid)  TvInputManager.java:3077
TvInputManagerService.setSurface                TvInputManagerService.java:1726
  └─ getSessionLocked(...).setSurface(...)      TvInputManagerService.java:1740
TvInputService.Session.setSurface               TvInputService.java:1925
  └─ onSetSurface(surface)                      TvInputService.java:1368
```

四个坑：① **`setSecure(true)`（[`TvView.java:982`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L982)）** —— 画面一律按 secure 处理，防截屏录屏，TV 场景硬要求；② **hardware session 分流**（[`TvInputManagerService.java:1739-1743`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1739-L1743)）—— 若 session 带 `hardwareSessionToken`，Surface 转给 hardware 端，**普通 session 的 `onSetSurface` 根本不被调用**（[`TvInputService.java:2804`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2804) 的 `HardwareSession.onSetSurface` 是 `final` 且报错返回 false）；③ **时序竞态**（[`TvView.java:1406-1414`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1406-L1414)）—— session 建好但 surface 未 ready 时**不发 `setSurface(null)`**，等 `surfaceCreated` 补，排查"黑屏但 session 正常"先看这个顺序；④ **服务侧 `surface.release()`**（[`TvInputManagerService.java:1755-1759`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1755-L1759)）—— 跨进程副本由 system_server 释放，防 fd 泄漏。

与 FLOW-05 的接点：SurfaceView 的 Surface 是 BufferQueue **生产者端**句柄，消费端由 WMS 在 `addWindow` 时创建的 SurfaceControl 决定；Tuner 通路里往这个 BufferQueue `queueBuffer` 的是应用进程的 MediaCodec。HDMI 通路没有 buffer 生产者（见 3.7）。另：`dispatchSurfaceChanged`（[`TvView.java:999`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L999) → [`TvInputManager.java:3091`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3091)）走独立一路，服务侧在 `:1772` 处理，hardware session 会额外再收一次。

### 3.7 阶段六：HDMI 输入 —— sideband stream，不经过 BufferQueue

这是 HDMI 和 Tuner 最本质的区别。HDMI RX 芯片解出来的已经是 YUV 帧，硬件能直接扫描输出，所以 Android 不做"拷贝进 buffer"这件事，而是把**整个硬件流**挂到 layer 上。

**`TvInputHardwareManager` 干的事**（[`TvInputHardwareManager.java:86`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L86)）：

| 职责 | 位置 | 说明 |
| --- | --- | --- |
| 持有 HAL 并监听设备增删 | `:91` `new TvInputHal(this)`，`:142` `mHal.init()` | 构造时就建 native 通道 |
| 注册 HDMI 事件监听 | `:145` `onBootPhase` | `:151-154` 向 HdmiControlService 注册 hotplug/device/audio 三个 listener |
| 设备上线建 Connection | `:173` `onDeviceAvailable` | 每个 deviceId 一个 `Connection`（`:770`），存 configs 和 cable 状态 |
| 硬件输入 ↔ inputId 映射 | `:345` `addHardwareInput` | `mHardwareInputIdMap`（deviceId→inputId） |
| 逻辑 HDMI 输入映射 | `:405` `addHdmiInput` | CEC 逻辑地址 → inputId，`mHdmiInputIdMap`；必须挂在物理父输入下（`:410-414`） |
| 抢占式授权 | `:470` `acquireHardware` | 走 TRM `isHigherPriority` 比较（`:487-492`），低优先级直接返回 null |
| 设 Surface（关键） | `:1051` `TvInputHardwareImpl.setSurface` | `:1082` `mHal.addOrUpdateStream(deviceId, surface, config)` |
| 抓帧 | `:602` `captureFrame` | 只允许 `STREAM_TYPE_BUFFER_PRODUCER`（`:1252`） |

**native 侧如何把流挂上去**（`JTvInputHal.cpp`）：

- `:39` `createInstance`：**先 HIDL 后 AIDL**，和 Tuner 一样双栈兼容（`:40-58`）
- `:61` `addOrUpdateStream`：`getStreamConfigurations` 找到 streamId 对应的 config（`:85-101`），置 `TV_STREAM_TYPE_INDEPENDENT_VIDEO_SOURCE`（`:102`）
- `:105` `mTvInput->openStream(deviceId, streamId, &sidebandStream)` —— HAL 返回 `NativeHandle`
- `:111` `NativeHandle::create(dupFromAidl(...))`，`:115` **`connection.mSurface->setSidebandStream(connection.mSourceHandle)`**

一次 `setSidebandStream` 之后，SurfaceFlinger 侧：

```
Surface::setSidebandStream                     （libgui，producer 侧）
Transaction eSidebandStreamChanged             SurfaceFlinger.cpp:5499
Layer::setSidebandStream                       Layer.cpp:3439
  └─ mDrawingState.sidebandStream = ...        Layer.cpp:3449
  └─ tunnelModeEnabledReporter->increment      Layer.cpp:3446
HWC2::Layer::setSidebandStream                 HWC2.cpp:914
  └─ composer.setLayerSidebandStream           HWC2.cpp:923
```

所以 **HDMI 画面本质上是 HWC 的 overlay plane 直接扫描输出**，连 GPU 合成都不一定参与。`STREAM_TYPE_INDEPENDENT_VIDEO_SOURCE`（[`TvStreamConfig.java:33`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvStreamConfig.java#L33)）这个名字就是这个意思：stream 独立于 Android 的图形栈。

**另一条 `STREAM_TYPE_BUFFER_PRODUCER`（`:34`）** 走的是传统路径：`JTvInputHal` 起一个 `BufferProducerThread`（[`BufferProducerThread.cpp:102`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/BufferProducerThread.cpp#L102) threadLoop），把 HAL 交付的帧 copy 进 Surface 的 BufferQueue。这条用于抓帧（`captureFrame`）、画中画、以及部分不支持 sideband 的平台。

HAL 契约：[`ITvInput.aidl:55`](../../../../../AOSP/aosp/hardware/interfaces/tv/input/aidl/android/hardware/tv/input/ITvInput.aidl#L55) `getStreamConfigurations`、`:66` `openStream`（返回 `NativeHandle`）、`:43` `closeStream`、`:78` `setCallback`；HIDL 老接口在 `ITvInput.hal:48/65/78`。回调是 `ITvInputCallback.aidl:30` `notify(TvInputEvent)`。

### 3.8 阶段七：native TunerService 与 Java 层的对应关系

这是必答问题 3 的完整表。**要点：Java 层没有直接对应 `TunerService` 的类，只有 `Tuner` 一个入口对象，所有资源都挂在它下面。**

| Java 侧 | native JNI | media.tuner 服务方法 | HAL 方法 |
| --- | --- | --- | --- |
| `Tuner.nativeGetFrontendIds` [`Tuner.java:1006`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1006) | `TunerClient::getFrontendIds` [`TunerClient.cpp:49`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/TunerClient.cpp#L49) | `TunerService::getFrontendIds` [`TunerService.cpp:164`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L164) | `ITuner::getFrontendIds` |
| `Tuner.nativeOpenFrontendByHandle` [`Tuner.java:1011`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1011) | `JTuner::openFrontendByHandle` [`android_media_tv_Tuner.cpp:1451`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L1451) → `TunerClient::openFrontend` [`TunerClient.cpp:59`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/TunerClient.cpp#L59) | `TunerService::openFrontend` [`TunerService.cpp:172`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L172) | `ITuner::openFrontendById` `ITuner.hal:53` |
| `Tuner.nativeTune` [`Tuner.java:1233`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1233) | `android_media_tv_Tuner_tune` `:3814` → `JTuner::tune` `:1888` → `FrontendClient::tune` [`FrontendClient.cpp:50`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FrontendClient.cpp#L50) | `TunerFrontend::tune` [`TunerFrontend.cpp:57`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFrontend.cpp#L57) | `IFrontend::tune` `IFrontend.hal:61` |
| `Tuner.nativeOpenDemuxByhandle` [`Tuner.java:1045`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1045) | `android_media_tv_Tuner_open_demux` `:4698` → `JTuner::openDemux` `:1950` → `TunerClient::openDemux` [`TunerClient.cpp:97`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/TunerClient.cpp#L97) | `TunerService::openDemux` [`TunerService.cpp:85`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L85) | `ITuner::openDemux` `ITuner.hal:66` / `openDemuxById` [`ITuner.aidl:181`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/ITuner.aidl#L181) |
| `Tuner.nativeOpenFilter` [`Tuner.java:1034`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1034) | `JTuner::openFilter` `:2078` → `DemuxClient::openFilter` [`DemuxClient.cpp:61`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/DemuxClient.cpp#L61) | `TunerDemux::openFilter` [`TunerDemux.cpp:70`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDemux.cpp#L70) | `IDemux::openFilter` `IDemux.hal:59` |
| `Filter.nativeConfigureFilter` [`Filter.java:247`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java#L247) | `FilterClient::configure` [`FilterClient.cpp:74`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L74) | `TunerFilter::configure` [`TunerFilter.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L104) | `IFilter::configure` `IFilter.hal:61` |
| `Filter.nativeStartFilter` [`Filter.java:253`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java#L253) | `FilterClient::start` [`FilterClient.cpp:121`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L121) | `TunerFilter::start` [`TunerFilter.cpp:189`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L189) | `IFilter::start` `IFilter.hal:73` |
| `Filter.nativeRead` [`Filter.java:256`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java#L256) | `FilterClient::copyData` [`FilterClient.cpp:275`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L275) | （无服务方法，纯 FMQ） | FMQ 直读 |
| `Descrambler.nativeSetKeyToken` [`Descrambler.java:65`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Descrambler.java#L65) | `DescramblerClient::setKeyToken` [`DescramblerClient.cpp:50`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/DescramblerClient.cpp#L50) | `TunerDescrambler::setKeyToken` [`TunerDescrambler.cpp:53`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDescrambler.cpp#L53) | `IDescrambler::setKeyToken` [`IDescrambler.aidl:48`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IDescrambler.aidl#L48) |
| `DvrRecorder.attachFilter` | `DvrClient::attachFilter` [`DvrClient.cpp:235`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/DvrClient.cpp#L235) | `TunerDvr::attachFilter` [`TunerDvr.cpp:52`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDvr.cpp#L52) | `IDvr::attachFilter` `IDvr.hal:65` |
| `Tuner.getAvSyncHwId` [`Tuner.java:1491`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1491) | `android_media_tv_Tuner_get_av_sync_hw_id` | `TunerDemux::getAvSyncHwId` [`TunerDemux.cpp:96`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDemux.cpp#L96) | `IDemux::getAvSyncHwId` [`IDemux.aidl:76`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IDemux.aidl#L76) |

**设计意图**：服务壳存在的唯一理由是**权限与生命周期**。`openSharedFilter`（[`TunerService.cpp:224`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L224)）要查 `ACCESS_TV_SHARED_FILTER`（`:227`），共享 filter 用对象地址当 token（`:276-283` `addFilterToShared`），并按 pid 判属主（`:244` `isSharedFilterAllowed`）—— 这些跨进程的账只能由常驻服务记。数据面反而被刻意绕开服务进程（FMQ 直连 HAL），避免两次拷贝。

### 3.9 阶段八：CEC 栈 —— 逻辑地址、路由、角色

栈层次：`HdmiControlService`（系统服务）→ `HdmiCecController`（协议 + HAL 封装）→ `HdmiCecNetwork`（拓扑/设备表）→ `HdmiCecLocalDevice` 子类（按角色分派）→ `HdmiCecFeatureAction`（每特性一个状态机）。门控在 [`SystemServer.java:2529`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2529)：只有 `hasSystemFeature(FEATURE_HDMI_CEC)` 才 `:2530` 起服务。

**初始化**（[`HdmiControlService.java:700`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L700) `initService`）：`:701-704` 起 IO 线程（CEC 慢速总线必须与 service 线程分离）→ `:738` `HdmiCecController.create`，[`HdmiCecController.java:185`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L185) 三级回退（AIDL HAL+connection AIDL → cec@1.1 → cec@1.0）→ `:767` `initPortInfo()`（端口表来自 CEC HAL，[`HdmiCecNetwork.java:427`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecNetwork.java#L427)，底层 [`IHdmiConnection.aidl:33`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl#L33)）→ `:1270` `initializeCec` → `:1304` `initializeCecLocalDevices` 按 `getCecLocalDeviceTypes()`（`:1293`）建设备 → `:1322` `allocateLogicalAddress`。

**逻辑地址分配**：① 候选地址 [`HdmiCecController.java:258`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L258) `handleAllocateLogicalAddress`，顺序为「首选地址 → 该类型专用地址 → 备用地址」，用 `HdmiUtils.isEligibleAddressForDevice`（[`HdmiUtils.java:128`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiUtils.java#L128)）过滤；② 对每个候选发 `<Polling Message>`（`:277`），最多 `HdmiConfig.ADDRESS_ALLOCATION_RETRY` 次（[`HdmiConfig.java:40`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiConfig.java#L40)，值 3）—— **对端 ACK 说明被占，没 ACK 就是我的**；③ 落地 [`HdmiControlService.java:1337`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1337) → [`HdmiCecController.java:326`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L326) → HAL `IHdmiCec.addLogicalAddress`（`IHdmiCec.hal:40` / AIDL [`IHdmiCec.aidl:44`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/cec/aidl/android/hardware/tv/hdmi/cec/IHdmiCec.aidl#L44)），HAL 据此配硬件过滤，只收发给该地址的帧；④ 失败返回 `ADDR_UNREGISTERED`（15）时 `removeLocalDeviceWithType`（`:1341-1343`），该角色彻底不可用。

**角色差异**（`ro.hdmi.cec_device_types` 或 `ro.hdmi.device_type`，[`HdmiControlService.java:607`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L607) `readDeviceTypes`）：

| 维度 | TV（`HdmiCecLocalDeviceTv`） | Playback（`HdmiCecLocalDevicePlayback`） |
| --- | --- | --- |
| 首选地址 | `ADDR_TV`=0 硬编码（[`HdmiCecLocalDeviceTv.java:239`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java#L239)） | 属性 `PROPERTY_PREFERRED_ADDRESS_PLAYBACK`（[`HdmiCecLocalDevicePlayback.java:161`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevicePlayback.java#L161)），未设则未注册 |
| 基类 | 直接继承 `HdmiCecLocalDevice` | 继承 `HdmiCecLocalDeviceSource`（`:37`），有 `<Active Source>` 上报能力 |
| 消息入口 | `dispatchMessage`（`:252`）先过 `HdmiCecStandbyModeHandler`，待机态只处理唤醒类 | 走 source 逻辑，`handleUserControlPressed` 有覆写（`:399`） |
| 关键职责 | active source、ARC/eARC、设备发现、`<Routing Change>`、system audio mode | One Touch Play、`<Standby>` 响应、上报物理地址 |
| 主动切源 | `deviceSelect`（`:268`） | `oneTouchPlay` |

**消息路由**（[`HdmiControlService.java:1721`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1721) `handleCecCommand`）：① 取 `getValidationResult()`（`HdmiCecMessageValidator` 在 [`HdmiCecMessage.java:76`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecMessage.java#L76) `build` 时算好）；② 参数非法 或 `verifyPhysicalAddresses`（`:1642`）失败 → `ABORT_INVALID_OPERAND`；③ 其它非法 或 **源地址是本机**（`sourceAddressIsLocal` `:1706`，防自发自收死循环）→ `HANDLED`；④ `:1735` `handleCecMessage` 更新设备表；⑤ `:1738` `dispatchMessageToLocalDevice`（`:1761`）遍历 local device 问 `dispatchMessage`，**非广播有人处理就返回**，广播即使没人处理也返回 `HANDLED`（CEC 规范禁止对广播回 `<Feature Abort>`）；⑥ `:1741-1743` 地址未分配完（`mAddressAllocated==false`）则进 `CecMessageBuffer`（[`CecMessageBuffer.java:39`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/CecMessageBuffer.java#L39)），等分配完成后 `:1392` `processMessages()`。

**为什么必须异步**：CEC 总线一次只能一个发送者，poll 一个地址要等 ACK 超时（百毫秒级），十几个候选串行即秒级。故 `allocateLogicalAddress` 一开始就 `postDelayed` 到 IO 线程（[`HdmiCecController.java:236-243`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L236-L243)），service 线程继续跑，期间消息全进 buffer。

**发送侧**：`sendCecCommandWithoutRetries`（[`HdmiControlService.java:1613`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1613)）→ [`HdmiCecController.java:741`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L741) `sendCommand`，在 IO 线程带重试调 `nativeSendCecCommand`，结果（ACK/NACK/BUSY/FAIL）回 service 线程做 stats+callback。方法名里的 `WithoutRetries` 指 **framework 不重发，HAL 必须按 CEC 1.4b §7.1 至少重传一次**（`IHdmiCec.hal:78-80` 注释明确要求）。

### 3.10 阶段九：HPD 热插拔与 EDID 读取

**HPD 五跳**：HAL `IHdmiConnectionCallback.onHotplugEvent(connected, portId)`（[`IHdmiConnectionCallback.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnectionCallback.aidl#L28)）→ [`HdmiCecController.java:1622`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L1622) `onHotplugEvent` → `:847` `handleHotplug` → [`HdmiControlService.java:1787`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1787) `onHotplug` → `:3475` `announceHotplugEvent` → [`TvInputHardwareManager.java:1453`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1453) `HdmiHotplugEventListener`。

`onHotplug` 做三件事：`:1790` **每次 HPD 都重读端口表**（eARC/ARC 能力可能随对端变化）；`:1792-1805` 仅在「非 TV + OUTPUT 口 + 插上」时重分配逻辑地址（TV 地址固定为 0）；`:1807-1809` 转发各 local device（TV 侧 [`HdmiCecLocalDeviceTv.java:1317`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java#L1317)：拔掉清 CEC switch、维护 ARC）。

**语义坑**：[`TvInputHardwareManager.java:1467-1472`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1467-L1472) 注释明确「没有 hotplug 不代表断开，老设备可能不上报」，所以 `connected==false` 映射成 `INPUT_STATE_CONNECTED_STANDBY` 而非 `DISCONNECTED`。

**EDID**：TV 输入口（HDMI IN）的 EDID **完全不在 framework** —— `IHdmiConnection.aidl` 只有 `getPortInfo`:33、`isConnected`:42、`setHpdSignal`:73、`getHpdSignal`:85，**没有任何 EDID 传输方法**（该 HAL 目录 grep `edid` 只命中 `setHpdSignal` 的注释），读 EDID 与协商时序是驱动/vendor HAL 的私事。显示输出口（HDMI OUT）的 EDID 走显示栈不经 TV 服务：`HWComposer::getDisplayIdentificationData`（[`HWComposer.cpp:119`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L119)）→ `parseEdid`（[`DisplayIdentification.cpp:212`](../../../../../AOSP/aosp/frameworks/native/libs/ui/DisplayIdentification.cpp#L212)），调试命令 `dumpsys SurfaceFlinger --edid`（[`SurfaceFlinger.cpp:6429`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6429)）。eARC 场景可用 `setHpdSignal`（`:73`）让 HAL 改用 HPD status bit 而非物理 HPD 来通知 EDID 更新，framework 入口 `HdmiCecController.setHpdSignalType`（`:428`）。

### 3.11 阶段十：HDCP 何时协商、失败什么样

**协商主体不是 framework**：HDCP 是 HWC/composer 与 sink 之间的链路加密，密钥交换在显示驱动/composer HAL 里，本树看不到。framework 只做两件事：接收等级变化 + 决定该 display 能否显示 secure buffer。

**传递链（历史包袱，很绕）**：

```
composer 回调：负 vsync timestamp 编码       SurfaceFlinger.cpp:2140-2145
  value = -(maxLevel<<8 | connectedLevel)
SurfaceFlinger::updateHdcpLevels             SurfaceFlinger.cpp:8926
  └─ display->setSecure(connectedLevel >= 2) SurfaceFlinger.cpp:8954
  └─ mScheduler->onHdcpLevelsChanged         SurfaceFlinger.cpp:8956
EventThread: DISPLAY_EVENT_HDCP_LEVELS_CHANGE EventThread.cpp:103
DisplayEventReceiver.onHdcpLevelsChanged      DisplayEventReceiver.java:296
LocalDisplayAdapter.onHdcpLevelsChangedLocked LocalDisplayAdapter.java:1104
  └─ updateHdcpLevelsLocked                   LocalDisplayAdapter.java:1135
       └─ secure = (connectedLevel >= HDCP_V1) LocalDisplayAdapter.java:686
       └─ flags |= FLAG_SECURE                LocalDisplayAdapter.java:689
```

**为什么用负 vsync timestamp**：[`SurfaceFlinger.cpp:2136-2141`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2136-L2141) 注释说明这是复用已有 vsync 回调通道、避免新增 HWC 接口；同机制还传 hotplug 错误（`:2126-2134`）。看到「负 timestamp」不要误判成时钟问题。等级取值：[`MediaDrm.java:2045`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaDrm.java#L2045) `HDCP_V1=2`、`HDCP_NONE=1`、`HDCP_V2=3`；`FLAG_SECURE` 在 [`DisplayDeviceInfo.java:67`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/DisplayDeviceInfo.java#L67)。

**失败表现**：

| 现象 | 原因 | 证据 |
| --- | --- | --- |
| UI 正常，DRM 视频黑屏/只有声音 | `connectedLevel < HDCP_V1` → display 无 `FLAG_SECURE` → secure buffer 无法上屏 | [`LocalDisplayAdapter.java:686`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java#L686) 的赋值条件 |
| 播放器报 `ERROR_DRM_CANNOT_HANDLE` | secure decoder 找不到 secure display | 上一条的下游 |
| 整屏黑（连 UI 都没有） | 协商卡在重认证，或 sink 拒绝 | 需看 kernel/composer 日志，本树无 |
| logcat `HDCP connected level: N is larger than max level: M` | HAL 报自相矛盾的等级，被直接丢弃 | [`LocalDisplayAdapter.java:1137-1139`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java#L1137-L1139) |

**Tuner 通路没有 HDCP**：HDMI **输入侧** HDCP（源设备→本机 RX）由 RX 硬件+vendor HAL 负责，解出的帧已明文。「HDMI 输入黑屏但 UI 正常」先疑 vendor 侧认证，再看 sideband 是否挂上。

### 3.12 阶段十一：CEC 消息如何变成 Android KeyEvent

CEC 与 FLOW-06 的唯一交点。入口是 `HdmiCecLocalDevice.onMessage`（`:303`）的大 switch，`:373` 命中 `MESSAGE_USER_CONTROL_PRESSED`（opcode 0x44，[`Constants.java:194`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/Constants.java#L194)）→ `handleUserControlPressed`（`:746`）。

**四段逻辑**：① `:749-753` 电源类优先 —— 开机态收 `<Standby>`/`<Toggle>` 直接 `mService.standby()`，不翻译；② `:755-758` 音量控制被禁（`VOLUME_CONTROL_DISABLED`）时对音量/静音键回 `ABORT_REFUSED`；③ `:761-766` 电源键到此为止，**不造 KeyEvent**（功能已执行，注释明说）；④ `:768-789` 真正翻译：`:771` `cecKeycodeAndParamsToAndroidKey`（[`HdmiCecKeycode.java:428`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecKeycode.java#L428)，遍历 `KEYCODE_ENTRIES` `:245` 查表）→ `:773-781` **重复键处理**（与 `mLastKeycode` 比，相同则 repeat+1，不同先补 `ACTION_UP`）→ `:784` 注入 DOWN → `:785` 启 `MSG_USER_CONTROL_RELEASE_TIMEOUT`，超时 `FOLLOWER_SAFETY_TIMEOUT`（`:68`，**550ms**）；翻译不出来走 `:789` `handleUnmappedCecKeycode`。

**注入本体**（[`HdmiCecLocalDevice.java:826`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java#L826)）：`KeyEvent.obtain(..., KeyEvent.FLAG_FROM_SYSTEM, InputDevice.SOURCE_HDMI, null)` → `InputManagerGlobal.getInstance().injectInputEvent(..., INJECT_INPUT_EVENT_MODE_ASYNC)`。三个属性各有用途：`SOURCE_HDMI`（[`InputDevice.java:347`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/InputDevice.java#L347)，值 `0x02000000|SOURCE_CLASS_BUTTON`）让应用区分 CEC 遥控器与本机遥控器；`FLAG_FROM_SYSTEM` 走系统注入通道免受普通权限限制；`ASYNC` 避免阻塞 CEC service 线程等派发结果。

注入之后完全属于 FLOW-06：`InputDispatcher.notifyKey`（[`InputDispatcher.cpp:4393`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4393)）→ 焦点窗口派发 → 应用 `dispatchKeyEvent`。**由此派生一个回路**：`TvView.dispatchKeyEvent`（[`TvView.java:822`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L822)）把未消费的按键交给 `mSession.dispatchInputEvent`（[`TvInputManager.java:3864`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3864)），于是 CEC 按键能「TV App → 输入源」继续转发。

**松键两条路**：正常是 `<User Control Released>`（0x45）→ `:814` `handleUserControlReleased` 补 `ACTION_UP`；兜底是 550ms 超时（`:169`）自动补。**没有兜底就会"按键卡住"**（连击、无法输入）。

**别混淆 `UinputBridge`**：[`UinputBridge.java:138`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/UinputBridge.java#L138) `sendKeyDown` 服务的是 `TvRemoteServiceInput`（手机 App 当遥控器），它 `open("/dev/uinput")`（[`com_android_server_tv_TvUinputBridge.cpp:194`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_tv_TvUinputBridge.cpp#L194)）创建**虚拟输入设备**，走内核 uinput 而非 `injectInputEvent`。CEC 完全不用它。

## 4. 关键数据结构 / 线程模型

### 4.1 进程与线程分布

![10-tv-playback-hdmi 流程图 2](./images/10-tv-playback-hdmi-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
flowchart LR
    subgraph SYS["system_server"]
        TIFS["TvInputManagerService<br/>mLock 全局锁"] --> HWM["TvInputHardwareManager<br/>mLock + ListenerHandler"]
        HCS["HdmiControlService<br/>ServiceThread + IoThread"] --> CEC["HdmiCecController<br/>mControlHandler / mIoHandler"]
        TRMS["TunerResourceManagerService"]
    end
    subgraph TUN["media.tuner（root, ioprio rt 4）"]
        TS["TunerService<br/>binder 池 16 线程"] --> TF["Frontend/Demux/Filter/Dvr 服务壳"]
    end
    subgraph APP["TV App 进程"]
        AT["Tuner + Filter 回调<br/>（executor 线程）"]
        MC["MediaCodec 解码线程"]
        TV["TvView / SurfaceView<br/>UI 线程"]
    end
    HAL["HAL 进程（vendor）<br/>Tuner / CEC / HDMI connection"]
    SF["surfaceflinger<br/>主线程 + EventThread"]
    AT -- "AIDL binder" --> TS
    TS -- "AIDL binder" --> HAL
    AT -- "FMQ 直连（数据面绕过服务）" --> HAL
    MC -- "queueBuffer" --> SF
    HWM -- "sideband NativeHandle" --> SF
    CEC -- "AIDL/HIDL" --> HAL
```

</details>

四个必须记住的边界：

1. **`media.tuner` 是 root 进程**（`mediatuner.rc`），`ioprio rt 4`。Tuner 寄存器访问与 CI+ CAM 需要高权限。
2. **数据面绕过服务进程**：FMQ 是 HAL 与 App 的共享内存队列，`TunerService` 只在建立时递描述符。`dumpsys` 看不到吞吐，perfetto 里也没有 binder 流量。
3. **`HdmiControlService` 两条线程**：`ServiceThread`（所有 `@ServiceThreadOnly` 方法带 `assertRunOnServiceThread`）与 `IoThread`（`mIoLooper`，[`HdmiCecController.java:217`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L217)）。可能阻塞的 CEC 总线操作（poll/send）一律 `runOnIoThread`。
4. **`TvInputHal` 的 native 回调走 Java Handler**：[`TvInputHal.java:83`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java#L83) 把 Java looper 的 fd 传给 native，native 侧 [`JTvInputHal.cpp:188`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L188) 通过 JNI 回到 Handler，**不占 binder 线程**。

### 4.2 核心数据结构

| 结构 | 位置 | 说明 |
| --- | --- | --- |
| `mConnections` | [`TvInputHardwareManager.java:96`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L96) | `SparseArray<Connection>`，key 是 deviceId |
| `Connection` | [`TvInputHardwareManager.java:770`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L770) | 每设备的 config + 当前 holder + callback，实现 `DeathRecipient` |
| `mActiveConfig` | [`TvInputHardwareManager.java:984`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L984) | **一个设备只能有一个 active stream**（`:1047-1049`） |
| `mHardwareInputIdMap`/`mHdmiInputIdMap` | [`TvInputHardwareManager.java:103`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L103)/`:106` | 物理 deviceId→inputId 与 CEC 逻辑地址→inputId，两套映射并存 |
| `mSharedFilters` | [`TunerService.cpp:276`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L276) | `map<string, shared_ptr<TunerFilter>>`，**key 是对象地址字符串** |
| `mFilterMQ` | [`FilterClient.cpp:267`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L267) | `AidlMQ` + `EventFlag`，数据面唯一通道 |
| `mAvSharedHandle` | [`FilterClient.cpp:350`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L350) | AV 共享内存 `native_handle_t*`，仅 media 且非 passthrough |
| `mPortInfoMap` | [`HdmiCecNetwork.java:449`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecNetwork.java#L449) | portId→`HdmiPortInfo`，每 HPD 重建 |
| `mAddressAllocated` | [`HdmiControlService.java:1330`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1330) | 地址分配是否完成，未完成时消息全 buffer |
| `hardwareSessionToken` | [`TvInputManagerService.java:3442`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3442) | 非 null 表示 session 是 hardware 代理，Surface 要转给对端 |

### 4.3 Tuner 通路的耗时构成

```
HAL 解复用（硬件）→ FMQ 写入 → EventFlag 唤醒 → App read()
  → MediaCodec queueInputBuffer → 解码 → releaseOutputBuffer
  → BufferQueue queueBuffer → SF latch → HWC 合成 → 上屏
```

可优化点只有两个：**FMQ 拷贝**（出口 A 每帧 memcpy）与**解码**。出口 B（AV 共享内存）就是为省掉第一个拷贝而生 —— 这也是 media filter 默认走共享内存、passthrough 才回退 FMQ 的原因。

## 5. 排查手段

### 5.1 dumpsys 清单

| 命令 | 能看什么 | 关键字段 |
| --- | --- | --- |
| `dumpsys tv_input` | TIF 全量：inputMap、sessionStateMap、mCallbacks、mainSessionToken | `sessionStateMap` 里每个 session 的 `inputId`/`hardwareSessionToken`（[`TvInputManagerService.java:3038`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3038)）；末尾 `mTvInputHardwareManager.dump`（`:3056`） |
| `dumpsys tv_input`（后半段） | `TvInputHardwareManager` 详情 | `mConnections`（deviceId→Connection）、`mHardwareList`、`mHdmiDeviceList`（[`TvInputHardwareManager.java:711-741`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L711-L741)） |
| `dumpsys hdmi_control` | CEC 全量：电源态、CEC 版本、所有 setting、端口表、local device、**CEC 消息历史** | [`HdmiControlService.java:2858`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L2858)；消息历史在 [`HdmiCecController.java:901`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L901) `dump`，格式 `[R]`/`[S]` + 时间 + 消息（`:1741`） |
| `dumpsys hdmi_control --help` / `hdmi_control` 子命令 | 主动发 CEC 命令 | [`HdmiControlShellCommand.java:58`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlShellCommand.java#L58)：`otp`/`vendorcommand`/`cec_setting`/`setsam`/`setarc`/`deviceselect`/`history_size` |
| `dumpsys tv_tuner_resource_mgr` | TRM 资源分配与优先级 | [`TunerResourceManagerService.java:650`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L650) |
| `dumpsys SurfaceFlinger --edid` | **HDMI OUT 的 EDID 原始字节** | [`SurfaceFlinger.cpp:6429`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6429) |
| `dumpsys SurfaceFlinger --display-id` | 解析后的显示标识 | [`SurfaceFlinger.cpp:6230`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6230) |
| `dumpsys media.tuner` | **无输出** —— TunerService 没实现 dump() | 只能靠 logcat |
| `dumpsys display` | HDCP 等级、display flags | 看 `FLAG_SECURE` 是否置位 |

### 5.2 logcat 关键 TAG

```bash
# Tuner 全链路（服务壳 + JNI 层）
adb logcat -s TunerService TunerFilter TunerFrontend TunerDemux TunerDescrambler
adb logcat -s TunerClient FilterClient DemuxClient FrontendClient
# TV 输入 / 硬件桥 / HDMI / CEC（HdmiLogger 统一用 "HDMI" TAG）/ 显示侧
adb logcat -s TvInputManagerService TvInputHardwareManager JTvInputHal
adb logcat -s HDMI HdmiControlService HdmiCecController SurfaceFlinger LocalDisplayAdapter
```

`HdmiLogger` 前缀约定（[`HdmiLogger.java:30-35`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiLogger.java#L30-L35)）：`[T]` 超时、`[R]` 收到、`[S]` 发出、`[P]` poll 结果。`HDMI` TAG 默认只打 warning/error，debug 级需 `setprop log.tag.HDMI DEBUG`（[`HdmiLogger.java:45`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiLogger.java#L45) `Log.isLoggable`）。

### 5.3 常见症状对照表

| 症状 | 优先怀疑 | 怎么确认 |
| --- | --- | --- |
| `Tuner()` 构造失败 / HAL 拿不到 | HAL 没起、属性没置、TRM 没点火 | `getprop tuner.server.enable`；`logcat -s TunerService` 找 `Failed to get Tuner HAL Service` |
| `tune()` 返回 `RESULT_UNAVAILABLE` | **TRM 拒绝**（被抢占），非硬件问题 | [`Tuner.java:1236`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1236) 的 `checkResource` 分支；`dumpsys tv_tuner_resource_mgr` 看 holder |
| tune 成功但无 `<locked>` 事件 | 信号/参数/vendor HAL | `getStatus([SIGNAL_STRENGTH, SNR])`；`logcat -s TunerFrontend` |
| Filter 建好但 `read()` 恒为 0 | PID 错、没 `start()`、或 demux 未绑 frontend | 核对 `TsFilterConfiguration.getTpid`；`JTuner::openDemux`（`:1950`）里 `:1961` 会自动绑 |
| 有事件但 `getLinearBlock()` 为 null | 是 passthrough filter，数据在 FMQ | `checkIsPassthroughFilter`（[`FilterClient.cpp:314`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L314)）判定 |
| `isSecureMemory()==true` 却 map 失败 | 正常，安全内存不可 map | 改用 `getAvDataId()` 喂 codec |
| `setSurface` 后画面不出 | 时序（surface 早于 session）或 hardware 分流 | [`TvView.java:1406-1414`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1406-L1414) 的时序；`dumpsys tv_input` 看 `hardwareSessionToken` |
| HDMI 输入黑屏、`tv_input` 里设备在 | sideband 未挂上 / HDCP 认证失败 | `dumpsys SurfaceFlinger` 看该 layer 有无 sideband；HDCP 在 vendor 侧看 kernel log |
| HDMI 花屏/绿屏 | HWC 不支持该色彩格式或 config 不匹配 | `dumpsys tv_input` 里 `TvStreamConfig` 的 format/width/height |
| CEC 按键无反应 | 逻辑地址未分到 / CEC 关闭 / PROHIBIT_MODE | `dumpsys hdmi_control` 看 local device 地址与 `mProhibitMode`（`:2863`） |
| CEC 按键卡住/连击 | 对端不发 `<User Control Released>` | 消息历史里找 0x45；看是否每 550ms 补一次 UP |
| `dumpsys hdmi_control` 全空 | `FEATURE_HDMI_CEC` 未声明 / CEC HAL 起不来 | [`HdmiCecController.java:209`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L209) 的 `Couldn't get tv.cec service.` |
| DRM 视频黑屏、UI 正常 | HDCP 等级不足 → display 无 `FLAG_SECURE` | `dumpsys display` 找 `FLAG_SECURE`；`logcat -s LocalDisplayAdapter` |
| 切 HDMI 后音频仍在 TV 喇叭 | ARC / system audio mode 状态不一致 | `dumpsys hdmi_control` 看 `mSystemAudioActivated`；`hdmi_control setsam off` |

### 5.4 trace 与事件日志

- **perfetto/atrace**：`gfx`、`input`、`binder_driver` 覆盖渲染与注入；Tuner 数据面（FMQ）无 trace point，只能靠应用侧埋点。
- **FrameworkStatsLog**：`TV_TUNER_STATE_CHANGED`（[`Tuner.java:1231`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1231)，TUNING/LOCKED）、`TIF_TUNE_STATE_CHANGED`（[`TvInputManagerService.java:1763`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1763)，SURFACE_ATTACHED/DETACHED）、`HDMI_CEC_MESSAGE_REPORTED`（[`HdmiCecController.java:812`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L812)，带方向与结果）。
- **`history_size`**：`adb shell cmd hdmi_control history_size set 500` 加大 CEC 环形缓冲（[`HdmiControlShellCommand.java:294`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlShellCommand.java#L294)），复现 CEC 间歇故障必备。

## 6. 与其他流程的衔接

### 6.1 `H-TUNER-TO-HAL`（TIF-02 → 本流程，direction: in）

TIF-02 的终点是「仲裁通过、拿到 frontend/demux 句柄」，本流程的起点紧接其后：`Tuner.requestFrontend`（[`Tuner.java:1371`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1371)）调 `TunerResourceManager.requestFrontend`（`:1381`）拿 `feHandle`，**同一函数体内** `:1387` 立刻 `nativeOpenFrontendByHandle(mFrontendHandle)`。

设计要点是**句柄即票据**：TRM 不返回 HAL 裸 id，而是 [`TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108) 打包过的 handle（类型在最高字节、id 在次高字节、低 16 位序号），服务侧 `:104` 反解。副作用是 handle 不能跨进程复用，每次 request 都拿新号。

本流程对 TIF-02 的反向约束：`updateTunerResources`（[`TunerService.cpp:292`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L292)）在 `mediatuner` 启动时就回填资源表，**早于任何 request**。若 TRM 在 `media.tuner` 起来前收到 `requestFrontend`，会因无资源记录而拒绝 —— 这是「开机后第一次 tune 失败、重试即好」的常见原因。

### 6.2 `H-TIF-TO-PLAYBACK`（TIF-01 → 本流程，direction: in）

TIF-01 负责 `createSession`（[`TvInputManagerService.java:1570`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1570)）与 `SessionState`（`:3399`）生命周期；本流程从「Surface 已提供」接住，做三件事：

1. **建 Surface 通路**（3.6 节五跳），终点 `TvInputService.Session.onSetSurface`（[`TvInputService.java:1368`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1368)）。
2. **hardware session 分流**（[`TvInputManagerService.java:1739-1743`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1739-L1743)）：若 session 带 `hardwareSessionToken`，Surface 转给 hardware 端，普通 session 的 `onSetSurface` 是死代码（[`TvInputService.java:2804`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2804) 明确 `final` 并报错）。
3. **回写可见性**（`:1745-1749`）：`surface == null` 即 `isVisible=false`，触发 `notifyCurrentChannelInfosUpdatedLocked`，这是 TIF-01「当前频道」查询的数据源。

反向约束：[`TvView.java:1406-1414`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1406-L1414) 的时序假设是**session 建立时 surface 可能还没 ready**，故 TIF-01 的 `onSessionCreated`（[`TvInputManagerService.java:3799`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3799)）不能假设 `onSetSurface` 会立刻被调用。

### 6.3 `H-PLAYBACK-TO-HDMI`（自环，direction: both）

标 both 是因为它描述本流程内两条子链路互相驱动：

**正向（播放 → HDMI 控制）**：应用或系统要切 HDMI 输入时，`HdmiControlService` 发 `<Active Source>`（Playback 角色）或处理收到的 `<Active Source>`（TV 角色，[`HdmiCecLocalDeviceTv.java:459`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java#L459) → [`ActiveSourceHandler.java:62`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/ActiveSourceHandler.java#L62) `process`），最终让 TIF 切 input，`TvInputHardwareManager` 用新 deviceId 走 3.7 的 sideband 通路。

**反向（HDMI → 播放）**：`onHotplug`（`:1787`）→ `announceHotplugEvent`（`:3475`）→ `HdmiHotplugEventListener`（[`TvInputHardwareManager.java:1453`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1453)）→ input state 变化被 TvView 感知；同时 `<User Control Pressed>` 转 KeyEvent 注入（3.12）驱动 TV App UI。

**为什么无法拆成两个 anchor**：切源既可能由应用请求发起（正向），也可能由对端设备发起（用户按机顶盒遥控器的 HDMI 键 → 机顶盒发 `<Active Source>` → 本机切换）。两个方向共用同一套 `HdmiCecLocalDevice` 状态机。

### 6.4 与 FLOW-05（渲染）的接点

- **Tuner 通路**：[`TvView.java:982`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L982) `setSecure(true)` 的 SurfaceView，其 BufferQueue 生产者是应用进程的 MediaCodec；渲染主循环、BufferQueue 状态机、HWC 合成全在 FLOW-05。本文只负责「数据进入该 BufferQueue 之前」。
- **HDMI 通路**：`Layer::setSidebandStream`（[`Layer.cpp:3439`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3439)）之后该层**没有 buffer**，走 `eSidebandStreamChanged` 事务（[`SurfaceFlinger.cpp:5499`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L5499)）→ HWC `setLayerSidebandStream`（[`HWC2.cpp:925`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L925)）。FLOW-05 的「latch buffer → composite」对 sideband layer 是跳过的 —— 这是排查 HDMI 输入时最容易踩的认知偏差。
- **HDCP**：[`SurfaceFlinger.cpp:8954`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8954) 的 `display->setSecure()` 决定 HWC 是否允许 secure layer 上屏，属 FLOW-05 的显示能力范畴。

### 6.5 与 FLOW-06（输入）的接点

唯一交点是 3.12 的 `injectKeyEvent`：`InputManagerGlobal.injectInputEvent` 之后即进入 FLOW-06 的 `InputDispatcher.notifyKey`（[`InputDispatcher.cpp:4393`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/dispatcher/InputDispatcher.cpp#L4393)）。本文负责到「造出带 `SOURCE_HDMI` 的 KeyEvent 并塞进注入通道」为止，其后的焦点窗口查找、派发队列、ANR 判定全属 FLOW-06。反向依赖是 `TvView.dispatchKeyEvent`（[`TvView.java:822`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L822)）→ `Session.dispatchInputEvent`（[`TvInputManager.java:3864`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3864)），这条回路让 CEC 按键能穿透到输入源。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `TunerService::TunerService` | [`frameworks/av/services/tuner/TunerService.cpp:55`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L55) | 服务构造：连 `ITuner/default`、探版本、回填 TRM |
| `AServiceManager_waitForService` | [`frameworks/av/services/tuner/TunerService.cpp:57`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L57) | 阻塞等 Tuner HAL 上线（启动期唯一硬等待） |
| `TunerService::openFrontend` | [`frameworks/av/services/tuner/TunerService.cpp:172`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L172) | 解包 handle → `openFrontendById` → 包 `TunerFrontend` |
| `TunerService::openDemux` | [`frameworks/av/services/tuner/TunerService.cpp:85`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L85) | Tuner≤2.0 回退无参 `openDemux`，否则按 id |
| `TunerService::openSharedFilter` | [`frameworks/av/services/tuner/TunerService.cpp:224`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L224) | 共享 filter 的权限校验 + 属主 pid 判定 |
| `TunerService::updateTunerResources` | [`frameworks/av/services/tuner/TunerService.cpp:292`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerService.cpp#L292) | 启动时把 frontend/demux/lnb 清单灌给 TRM |
| `TunerHelper::updateTunerResources` | [`frameworks/av/services/tuner/TunerHelper.cpp:86`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L86) | 实际 binder 调 `tv_tuner_resource_mgr` 的三个 set 接口 |
| `TunerHelper::getResourceHandleFromId` | [`frameworks/av/services/tuner/TunerHelper.cpp:108`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L108) | handle 打包：类型<<24 \| id<<16 \| 序号 |
| `TunerHelper::getResourceIdFromHandle` | [`frameworks/av/services/tuner/TunerHelper.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerHelper.cpp#L104) | handle 反解：`(h & 0x00ff0000) >> 16` |
| `TunerFrontend::tune` | [`frameworks/av/services/tuner/TunerFrontend.cpp:57`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFrontend.cpp#L57) | 服务壳透传，无任何加工（对比 HIDL 时代） |
| `TunerDemux::openFilter` | [`frameworks/av/services/tuner/TunerDemux.cpp:70`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDemux.cpp#L70) | 建 `FilterCallback` 并包 `TunerFilter` |
| `TunerFilter::getQueueDesc` | [`frameworks/av/services/tuner/TunerFilter.cpp:59`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L59) | 返回 FMQ 描述符；共享 filter 校验调用进程 |
| `TunerFilter::configure` | [`frameworks/av/services/tuner/TunerFilter.cpp:104`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L104) | 下发 `DemuxFilterSettings`（含 tpid） |
| `TunerFilter::start` | [`frameworks/av/services/tuner/TunerFilter.cpp:189`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerFilter.cpp#L189) | 启动过滤，置 `mStarted` |
| `TunerDvr::attachFilter` | [`frameworks/av/services/tuner/TunerDvr.cpp:52`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDvr.cpp#L52) | DVR 录制/回放挂 filter |
| `TunerDescrambler::addPid` | [`frameworks/av/services/tuner/TunerDescrambler.cpp:57`](../../../../../AOSP/aosp/frameworks/av/services/tuner/TunerDescrambler.cpp#L57) | 解扰 PID 注册（加密业务） |
| `main` | [`frameworks/av/services/tuner/main_tunerservice.cpp:32`](../../../../../AOSP/aosp/frameworks/av/services/tuner/main_tunerservice.cpp#L32) | 属性门控 + HIDL/AIDL 双栈选择 |
| `on property:tuner.server.enable` | [`frameworks/av/services/tuner/mediatuner.rc:14`](../../../../../AOSP/aosp/frameworks/av/services/tuner/mediatuner.rc#L14) | rc 触发点，服务默认 disabled |
| `interface ITuner` | `hardware/interfaces/tv/tuner/1.0/ITuner.hal:28` | Tuner HAL 入口（HIDL 1.0） |
| `interface ITuner extends` | `hardware/interfaces/tv/tuner/1.1/ITuner.hal:27` | 1.1 扩展：DTMB、`setMaxNumberOfFrontends` |
| `openFrontendById` | `hardware/interfaces/tv/tuner/1.0/ITuner.hal:53` | 按 id 打开 frontend |
| `openDemux` | `hardware/interfaces/tv/tuner/1.0/ITuner.hal:66` | 无参打开 demux（≤2.0 语义） |
| `openDemuxById` | [`hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/ITuner.aidl:181`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/ITuner.aidl#L181) | Tuner 3.0 多 demux 入口 |
| `tune` | `hardware/interfaces/tv/tuner/1.0/IFrontend.hal:61` | 锁频：下 `FrontendSettings` |
| `setFrontendDataSource` | `hardware/interfaces/tv/tuner/1.0/IDemux.hal:41` | **把 demux 绑到 frontend，漏调则无数据** |
| `openFilter` | `hardware/interfaces/tv/tuner/1.0/IDemux.hal:59` | 按 `DemuxFilterType` 建 filter |
| `openDvr` | `hardware/interfaces/tv/tuner/1.0/IDemux.hal:134` | 建 DVR 通道（PLAYBACK/RECORD） |
| `getQueueDesc` | `hardware/interfaces/tv/tuner/1.0/IFilter.hal:47` | 返回 `fmq_sync<uint8_t>`，数据面起点 |
| `configure` | `hardware/interfaces/tv/tuner/1.0/IFilter.hal:61` | 下发 PID 等过滤条件 |
| `start` | `hardware/interfaces/tv/tuner/1.0/IFilter.hal:73` | 启动硬件过滤 |
| `getAvSharedHandle` | [`hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IFilter.aidl:146`](../../../../../AOSP/aosp/hardware/interfaces/tv/tuner/aidl/android/hardware/tv/tuner/IFilter.aidl#L146) | AV 共享内存 fd（media filter 免拷贝出口） |
| `attachFilter` | `hardware/interfaces/tv/tuner/1.0/IDvr.hal:65` | 把 filter 挂到 DVR |
| `addPid` | `hardware/interfaces/tv/tuner/1.0/IDescrambler.hal:71` | 解扰器绑 PID |
| `sendDiseqcMessage` | `hardware/interfaces/tv/tuner/1.0/ILnb.hal:93` | 卫星 DiSEqC 控制 |
| `struct DemuxTsFilterSettings` | `hardware/interfaces/tv/tuner/1.0/types.hal:2199` | TS filter 设置容器 |
| `DemuxTpid tpid` | `hardware/interfaces/tv/tuner/1.0/types.hal:2200` | **PID 过滤在硬件：这就是那个 PID** |
| `Tuner.tune` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1199`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1199) | Java 侧锁频入口（类型/版本检查） |
| `Tuner.checkResource` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:2711`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2711) | 资源懒申请，TRM 拒绝时返回 UNAVAILABLE |
| `Tuner.requestFrontend` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1371`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1371) | **H-TUNER-TO-HAL 落点**：拿 handle 即开硬件 |
| `Tuner.openFilter` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:2265`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2265) | 建 filter（先确认 demux 支持该 mainType） |
| `Tuner.requestDemux` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:2664`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L2664) | demux 资源申请 + `nativeOpenDemuxByhandle` |
| `JTuner::tune` | [`frameworks/base/media/jni/android_media_tv_Tuner.cpp:1888`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L1888) | JNI 层 tune，转 `FrontendClient` |
| `JTuner::openFilter` | [`frameworks/base/media/jni/android_media_tv_Tuner.cpp:2078`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L2078) | 建 `Filter` Java 对象并绑 native context |
| `JTuner::openDemux` | [`frameworks/base/media/jni/android_media_tv_Tuner.cpp:1950`](../../../../../AOSP/aosp/frameworks/base/media/jni/android_media_tv_Tuner.cpp#L1950) | 建 demux 并**自动绑 frontend 数据源** |
| `TunerClient::openFrontend` | [`frameworks/base/media/jni/tuner/TunerClient.cpp:59`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/TunerClient.cpp#L59) | 调 `ITunerService.openFrontend` |
| `TunerClient::openDemux` | [`frameworks/base/media/jni/tuner/TunerClient.cpp:97`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/TunerClient.cpp#L97) | 调 `ITunerService.openDemux` |
| `DemuxClient::openFilter` | [`frameworks/base/media/jni/tuner/DemuxClient.cpp:61`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/DemuxClient.cpp#L61) | 调 `ITunerDemux.openFilter` |
| `FilterClient::getFilterMq` | [`frameworks/base/media/jni/tuner/FilterClient.cpp:254`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L254) | 建 `AidlMQ` + `EventFlag`（FMQ 客户端） |
| `FilterClient::copyData` | [`frameworks/base/media/jni/tuner/FilterClient.cpp:275`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L275) | 从 FMQ 拷数据并 `wake(DATA_CONSUMED)` |
| `FilterClient::handleAvShareMemory` | [`frameworks/base/media/jni/tuner/FilterClient.cpp:341`](../../../../../AOSP/aosp/frameworks/base/media/jni/tuner/FilterClient.cpp#L341) | 取 AV 共享内存句柄（media 且非 passthrough） |
| `Filter.read` | [`frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java:572`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/Filter.java#L572) | 应用读 filter 数据（共享 filter 直接返回 0） |
| `MediaEvent.getLinearBlock` | [`frameworks/base/media/java/android/media/tv/tuner/filter/MediaEvent.java:146`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/MediaEvent.java#L146) | 按需 map AV 共享内存（安全内存不可 map） |
| `MediaEvent.getAvDataId` | [`frameworks/base/media/java/android/media/tv/tuner/filter/MediaEvent.java:170`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/filter/MediaEvent.java#L170) | 安全音频时是 AudioTrack handle |
| `TvView.resetSurfaceView` | [`frameworks/base/media/java/android/media/tv/TvView.java:969`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L969) | 每次 tune 新建 SurfaceView |
| `setSecure(true)` | [`frameworks/base/media/java/android/media/tv/TvView.java:982`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L982) | TV 画面一律按 secure 处理，防截屏 |
| `surfaceCreated` | [`frameworks/base/media/java/android/media/tv/TvView.java:139`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L139) | Surface 就绪入口 |
| `setSessionSurface` | [`frameworks/base/media/java/android/media/tv/TvView.java:992`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L992) | `H-TIF-TO-PLAYBACK` 起点 |
| `onSessionCreated` | [`frameworks/base/media/java/android/media/tv/TvView.java:1377`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1377) | session 就绪后补发 Surface（时序竞态处理） |
| `Session.setSurface` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:3070`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3070) | 应用侧 API |
| `mService.setSurface` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:3077`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3077) | binder 跨进 system_server |
| `TvInputManagerService.setSurface` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1726`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1726) | 服务侧分发 |
| `getSessionLocked(...).setSurface` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1740`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1740) | **无 hardware session 时走这里** |
| `Session.setSurface`（服务实现） | [`frameworks/base/media/java/android/media/tv/TvInputService.java:1925`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1925) | 调 `onSetSurface` 并接管 Surface 生命周期 |
| `onSetSurface` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:1368`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1368) | 厂商 TIF 实现渲染的抽象点 |
| `HardwareSession.onSetSurface` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:2804`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2804) | `final` 且拒绝 —— Surface 由 framework 直转硬件 |
| `class TvInputHardwareManager` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:86`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L86) | HDMI/硬件输入的总管 |
| `onDeviceAvailable` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:173`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L173) | HAL 报设备上线，建 `Connection` |
| `acquireHardware` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:470`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L470) | 抢占式授权，走 TRM `isHigherPriority` |
| `TvInputHardwareImpl.setSurface` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:1051`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1051) | **HDMI 通路 `H-PLAYBACK-TO-HDMI` 关键点** |
| `mHal.addOrUpdateStream` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:1082`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1082) | 把 Surface 交给 JNI |
| `HdmiHotplugEventListener` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:1453`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1453) | CEC HPD → TIF input state |
| `HdmiDeviceEventListener` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:1479`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1479) | CEC 设备增删 → TvInputInfo |
| `class TvInputHal` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java:89`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java#L89) | Java 侧 HAL 封装（`addOrUpdateStream`） |
| `nativeAddOrUpdateStream` | [`frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp:37`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp#L37) | Java Surface → `sp<Surface>` |
| `android_view_Surface_getSurface` | [`frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp:43`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp#L43) | JNI 取 native Surface |
| `JTvInputHal::addOrUpdateStream` | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:61`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L61) | 建 config、开 stream |
| `mTvInput->openStream` | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:105`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L105) | HAL 返回 sideband `NativeHandle` |
| `setSidebandStream` | [`frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp:115`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/tvinput/JTvInputHal.cpp#L115) | **HDMI 帧不进 BufferQueue 的分水岭** |
| `Layer::setSidebandStream` | [`frameworks/native/services/surfaceflinger/Layer.cpp:3439`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Layer.cpp#L3439) | SF 侧挂 sideband，无 buffer |
| `HWC2::Layer::setSidebandStream` | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp:914`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWC2.cpp#L914) | 交给 HWC 硬件直通合成 |
| `public class HdmiControlService` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:142`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L142) | CEC 总控（TV/Playback 共用） |
| `initService` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:700`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L700) | 起 IO 线程、建 controller/network、初始化 CEC |
| `readDeviceTypes` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:607`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L607) | 从 `ro.hdmi.cec_device_types` 定角色 |
| `initializeCecLocalDevices` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1304`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1304) | 按角色建 local device |
| `allocateLogicalAddress` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1322`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1322) | 逻辑地址分配总入口（可重入） |
| `handleCecCommand` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1721`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1721) | 入站消息校验 + 路由总入口 |
| `dispatchMessageToLocalDevice` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1761`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1761) | 按角色分派；广播不回 Feature Abort |
| `verifyPhysicalAddresses` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1642`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1642) | 物理地址合法性校验（防伪造拓扑） |
| `onHotplug` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:1787`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L1787) | HPD 总入口：刷端口表 + 重分地址 |
| `announceHotplugEvent` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:3475`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L3475) | 广播给 `IHdmiHotplugEventListener`（TIF 在这收） |
| `isTvDevice` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:3568`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L3568) | TV/Playback 分支判定依据 |
| `dump(FileDescriptor...)` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java:2858`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiControlService.java#L2858) | `dumpsys hdmi_control` 输出（含 setting 与消息历史） |
| `HdmiCecController.create` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:185`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L185) | AIDL → cec@1.1 → cec@1.0 三级回退 |
| `handleAllocateLogicalAddress` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:258`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L258) | Polling Message 抢占算法本体 |
| `addLogicalAddress` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:326`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L326) | 把分配结果写进 HAL（硬件过滤） |
| `sendCommand` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:741`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L741) | IO 线程发送 + framework 侧重试计数 |
| `handleIncomingCecCommand` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:794`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L794) | 入站帧 → `HdmiCecMessage`，记历史 |
| `handleHotplug` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:847`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L847) | HAL 回调 → service 线程 `onHotplug` |
| `onHotplugEvent`（AIDL 回调） | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:1622`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L1622) | HPD 从 HAL 进 framework 的第一跳 |
| `setHpdSignalType` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:428`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L428) | eARC 场景切换 HPD 信号源（物理/状态位） |
| `dump(IndentingPrintWriter)` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java:901`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecController.java#L901) | CEC 消息历史 `[R]`/`[S]` 输出 |
| `handleUserControlPressed` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java:746`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java#L746) | CEC 按键 → KeyEvent 的翻译点 |
| `injectKeyEvent` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java:826`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java#L826) | `SOURCE_HDMI` + `FLAG_FROM_SYSTEM` 注入 |
| `FOLLOWER_SAFETY_TIMEOUT` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java:68`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java#L68) | 550ms 兜底松键，防"按键卡住" |
| `onMessage` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java:303`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevice.java#L303) | opcode 大 switch（含 0x44 分派） |
| `cecKeycodeAndParamsToAndroidKey` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecKeycode.java:428`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecKeycode.java#L428) | CEC UI command → Android keycode 查表 |
| `handleActiveSource` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java:459`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java#L459) | TV 收 `<Active Source>` 切输入 |
| `getPreferredAddress`（TV） | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java:239`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDeviceTv.java#L239) | TV 首选 ADDR_TV=0 |
| `getPreferredAddress`（Playback） | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevicePlayback.java:161`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecLocalDevicePlayback.java#L161) | Playback 从系统属性取首选地址 |
| `initPortInfo` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecNetwork.java:427`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiCecNetwork.java#L427) | 端口表来自 CEC HAL，每 HPD 重建 |
| `ActiveSourceHandler.process` | [`frameworks/base/services/core/java/com/android/server/hdmi/ActiveSourceHandler.java:62`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/ActiveSourceHandler.java#L62) | 处理 active source 变更（TV 侧） |
| `bufferMessage` | [`frameworks/base/services/core/java/com/android/server/hdmi/CecMessageBuffer.java:39`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/CecMessageBuffer.java#L39) | 地址未分配时缓冲消息 |
| `ADDRESS_ALLOCATION_RETRY` | [`frameworks/base/services/core/java/com/android/server/hdmi/HdmiConfig.java:40`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/HdmiConfig.java#L40) | 抢占 retry = 3 |
| `ADDR_TV` | [`frameworks/base/services/core/java/com/android/server/hdmi/Constants.java:35`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/hdmi/Constants.java#L35) | TV 逻辑地址 0 |
| `IHdmiConnection` | [`hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl:27`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl#L27) | HDMI connection HAL（端口/连接态/HPD） |
| `IHdmiConnectionCallback.onHotplugEvent` | [`hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnectionCallback.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnectionCallback.aidl#L28) | HPD 硬件回调（含 EDID 更新语义） |
| `setHpdSignal` | [`hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl:73`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/connection/aidl/android/hardware/tv/hdmi/connection/IHdmiConnection.aidl#L73) | eARC TX 时切 HPD 信号源 |
| `interface IHdmiCec`（HIDL 1.0） | `hardware/interfaces/tv/cec/1.0/IHdmiCec.hal:24` | CEC HAL 老接口 |
| `interface IHdmiCec extends`（HIDL 1.1） | `hardware/interfaces/tv/cec/1.1/IHdmiCec.hal:28` | 1.1 扩展（含 `addLogicalAddress_1_1`） |
| `addLogicalAddress`（HIDL） | `hardware/interfaces/tv/cec/1.0/IHdmiCec.hal:40` | 让 HAL 只在指定逻辑地址收帧 |
| `sendMessage`（HIDL） | `hardware/interfaces/tv/cec/1.0/IHdmiCec.hal:85` | 发 CEC 帧，HAL 必须至少重传一次 |
| `getPhysicalAddress` | `hardware/interfaces/tv/cec/1.0/IHdmiCec.hal:67` | 读本机物理地址（拓扑定位） |
| `addLogicalAddress`（AIDL） | [`hardware/interfaces/tv/hdmi/cec/aidl/android/hardware/tv/hdmi/cec/IHdmiCec.aidl:44`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/cec/aidl/android/hardware/tv/hdmi/cec/IHdmiCec.aidl#L44) | 新 AIDL CEC HAL 同语义接口 |
| `sendMessage`（AIDL） | [`hardware/interfaces/tv/hdmi/cec/aidl/android/hardware/tv/hdmi/cec/IHdmiCec.aidl:109`](../../../../../AOSP/aosp/hardware/interfaces/tv/hdmi/cec/aidl/android/hardware/tv/hdmi/cec/IHdmiCec.aidl#L109) | 同上，AIDL 版 |
| `getStreamConfigurations` | [`hardware/interfaces/tv/input/aidl/android/hardware/tv/input/ITvInput.aidl:55`](../../../../../AOSP/aosp/hardware/interfaces/tv/input/aidl/android/hardware/tv/input/ITvInput.aidl#L55) | HDMI 输入流能力枚举 |
| `openStream` | [`hardware/interfaces/tv/input/aidl/android/hardware/tv/input/ITvInput.aidl:66`](../../../../../AOSP/aosp/hardware/interfaces/tv/input/aidl/android/hardware/tv/input/ITvInput.aidl#L66) | **返回 sideband `NativeHandle`** |
| `FLAG_SECURE` | [`frameworks/base/services/core/java/com/android/server/display/DisplayDeviceInfo.java:67`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/DisplayDeviceInfo.java#L67) | 有 secure 输出（HDCP）的 display 标志 |
| `mStaticDisplayInfo.secure =` | [`frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java:686`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java#L686) | HDCP 等级 ≥ V1 才置 secure |
| `updateHdcpLevelsLocked` | [`frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java:1135`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/display/LocalDisplayAdapter.java#L1135) | 等级去重 + 拒绝 connected>max 的矛盾值 |
| `updateHdcpLevels` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:8926`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8926) | SF 收 HDCP 等级变化并改 display secure |
| `setSecure(connectedLevel >= 2)` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:8954`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L8954) | **secure buffer 能否上屏的最终判定** |
| `HDCP_V1` | [`frameworks/base/media/java/android/media/MediaDrm.java:2045`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/MediaDrm.java#L2045) | HDCP 等级常量 2（与上面硬编码的 2 对应） |
| `parseEdid` | [`frameworks/native/libs/ui/DisplayIdentification.cpp:212`](../../../../../AOSP/aosp/frameworks/native/libs/ui/DisplayIdentification.cpp#L212) | HDMI **OUT** 的 EDID 解析（输入口不在此） |
| `getDisplayIdentificationData` | [`frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp:119`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/DisplayHardware/HWComposer.cpp#L119) | 从 HWC 取 EDID 原始字节 |
| `dumpRawDisplayIdentificationData` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:6429`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L6429) | `dumpsys SurfaceFlinger --edid` 实现 |
| `eSidebandStreamChanged` | [`frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp:5499`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L5499) | sideband 事务（无 buffer 的 layer 更新） |
| `tuner.server.enable` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:154`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L154) | TRM 点火 `media.tuner` |
| `FEATURE_HDMI_CEC` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2529`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2529) | CEC 服务门控 |
| `SOURCE_HDMI` | [`frameworks/base/core/java/android/view/InputDevice.java:347`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/InputDevice.java#L347) | 注入事件的来源标识，供 TV App 区分 |
| `sendKeyDown` | [`frameworks/base/services/core/java/com/android/server/tv/UinputBridge.java:138`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/UinputBridge.java#L138) | **与 CEC 无关**：远程遥控器走 `/dev/uinput` 虚拟设备 |
