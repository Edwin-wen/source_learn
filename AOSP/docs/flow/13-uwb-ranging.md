---
doc_id: CONN-UWB
title: Android UWB 模块与 Ranging 测距流程
owner: conn-uwb
status: done
confidence: medium
scope_in:
  - UWB Mainline 模块结构（packages/modules/Uwb，450 个 .java）
  - Ranging 会话生命周期：open → start → report → stop → close
  - Controller / Controlee 角色语义与实际支持情况
  - FiRa 测距参数（FiraOpenSessionParams / FiraParams）与 TLV 编码
  - 测距原理入口（ToF / TDoA / AoA）在数据结构上的体现
  - UwbServiceCore 的两个同名实现与 indev_uwb_adaptation 的真实地位
  - 多会话并发调度、优先级与抢占
  - 排查手段（dumpsys / log tag / statsd / shell）
scope_out:
  - BLE 协议栈（见 11-ble-connectivity.md）
  - Thread / OpenThread（见 12-thread-openthread.md）
  - UWB 厂商 HAL 实现（不在本树）
  - UCI 规范正文（FiRa 联盟文档，非 AOSP 源码）
  - Matter / 智能家居应用层实现（不在本树）
entry_anchor: "UwbManager @ packages/modules/Uwb/framework/java/android/uwb/UwbManager.java:66"
exit_anchor: "processRangeData @ packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:839"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder 机制就绪，SystemService 可发布 Binder 服务并跨进程调 HAL"
    to: "UwbService 经 publishBinderService 发布 IUwbAdapter，并经 IUwbChip AIDL 下发 UCI 字节流"
  - peer: CONN-THREAD
    direction: out
    anchor_id: "H-CONN-TO-SMARTHOME"
    from: "UWB 测距可用（Thread 网络就绪为并列条件）"
    to: "上层智能家居应用（Matter，不在本树）"
open_questions:
  - "UWB 厂商 HAL 实现（android.hardware.uwb.IUwbChip 的 service 端）不在本树，UCI 命令真实下发时序无法从源码验证"
  - "libuwb_uci_jni_rust（service/uci/jni/src/*.rs，7 个）如何把 Java 层 TLV 字节流封装为 IUwbChip.sendUciMessage，未逐行追踪 Rust 侧"
  - "PacsControllerSession 已实现但 ProfileManager.activateProfile 只实例化 PacsControleeSession，Controller 侧 profile 是否可达未在本树找到调用方"
  - "UwbServiceCore 的 OEM 扩展回调（IUwbOemExtensionCallback）由哪个厂商 APK 实现，本树内只有 framework 侧 AIDL"
  - "indev_uwb_adaptation 的 unused_Android.bp 全文件被注释，其 rust lib（libuwb_core）是否在别处被引用未验证"
  - "AoA 角度解算与 ToF 飞行时间计算在 UWBS 固件内完成，Android 侧只做单位转换与 FOM 透传，固件算法不可见"
  - "UwbSessionManager 的 TAG 常量值未逐字确认，log 过滤建议先按类名试探"
---

## 1. 一句话总览

Android UWB 是一个**完整的 Mainline APEX 模块**（`com.android.uwb`），自身实现从 `UwbManager` 公共 API 到 `IUwbAdapter` Binder 服务、再到 UCI TLV 编解码与 HAL 字节流下发的**全部软件栈**，只把最底层射频收发留给厂商 HAL；一次 Ranging 会话的生命周期是 `openRanging` → `startRanging` → `onRangingResult` 循环 → `stopRanging` → `closeRanging`，由 `UwbSessionManager` 用「单 UwbService 线程 + 每会话 WaitObj 阻塞等待」串行化，并通过会话优先级实现多会话抢占。

模块规模（实测）：`packages/modules/Uwb/` 下 **450 个 .java + 14 个 cpp/rs**，`service/java` 独占 378 个，`UwbSessionManager.java` 3206 行为全模块最大文件。

---

## 2. 时序图

一次 FiRa Controller ↔ Controlee 的完整 Ranging 会话（应用主动开 Controller 会话）：

![13-uwb-ranging 流程图 1](./images/13-uwb-ranging-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant App as 应用 / androidx.core.uwb
    participant UM as UwbManager<br/>(framework)
    participant RM as RangingManager<br/>(framework)
    participant RS as RangingSession<br/>(framework)
    participant SVC as UwbServiceImpl<br/>(Binder, system_server)
    participant Core as UwbServiceCore<br/>(service/)
    participant SM as UwbSessionManager
    participant UCM as UwbConfigurationManager<br/>+ FiraEncoder
    participant JNI as NativeUwbManager<br/>(JNI → Rust UCI)
    participant HAL as IUwbChip<br/>(vendor HAL)
    participant Peer as 对端 Controlee

    App->>UM: openRangingSession(params, executor, cb)
    UM->>RM: openSession(attributionSource, params, ...)
    RM->>RM: 分配 SessionHandle, 建 RangingSession
    RM->>SVC: openRanging(attr, handle, IUwbRangingCallbacks, params, chipId)
    SVC->>Core: openRanging(...)（先 enforceUwbPrivilegedPermission）
    Note over Core: isUwbEnabled() + FiraParams.isCorrectProtocol<br/>→ FiraOpenSessionParams.fromBundle
    Core->>SM: initSession(attr, handle, sessionId, sessionType, "fira", params, cb, chipId)
    SM->>SM: 四道闸门；mEventTask.execute(SESSION_OPEN_RANGING)
    Note over SM: 切到 UwbService 线程
    SM->>JNI: initSession(sessionId, sessionType, chipId)
    JNI->>HAL: SESSION_INIT_CMD (UCI)
    HAL-->>JNI: SESSION_STATUS_NTF (state=INIT)
    SM->>SM: WaitObj.blockingWait() 被唤醒
    SM->>UCM: setAppConfigurations(sessionId, params, ...)
    UCM->>UCM: FiraEncoder.getTlvBuffer() → TlvBuffer
    UCM->>JNI: setAppConfigurations(sessionId, numTlv, len, tlvBytes, chipId)
    JNI->>HAL: SESSION_SET_APP_CONFIG_CMD
    HAL-->>JNI: SESSION_SET_APP_CONFIG_RSP (STATUS_OK)
    HAL-->>JNI: SESSION_STATUS_NTF (state=IDLE)
    SM->>SM: onRangingOpened(uwbSession)
    SM-->>RS: callback.onOpened(RangingSession)

    App->>RS: start(params)
    RS->>SVC: startRanging(handle, params)
    SVC->>Core: startRanging(handle, params)
    Core->>SM: startRanging(handle, params)
    SM->>SM: 校验 state==IDLE, 更新协议 start 参数
    SM->>JNI: startRanging(sessionId, chipId)
    JNI->>HAL: RANGE_START_CMD
    HAL-->>JNI: SESSION_STATUS_NTF (state=ACTIVE)
    SM->>SM: onRangingStarted(uwbSession)

    loop 每个 ranging round（Controller ↔ Controlee 物理交互）
        HAL->>Peer: 测距帧 (Poll / Ranging Control)
        Peer-->>HAL: 响应帧 (Response / Final)
        Note over HAL,Peer: ToF 解算在 UWBS 固件内完成<br/>Android 只收结果
        HAL-->>JNI: RANGE_DATA_NTF (UwbRangingData)
        JNI-->>SM: onRangeDataNotificationReceived(rangingData)
        Note over SM: processRangeData() 仅 OWR_AoA 旁路<br/>getRangingReport() 按 3 种类型转换
        SM-->>RS: IUwbRangingCallbacks.onRangingResult(handle, report)
        RS-->>App: Callback.onReport(RangingReport)
    end

    App->>RS: stop() → close()
    RS->>SVC: stopRanging / closeRanging(handle)
    SVC->>Core: stopRanging / closeRanging(handle)
    Core->>SM: stopRanging / deInitSession(handle)
    SM->>JNI: stopRanging / deInitSession(sessionId, chipId)
    JNI->>HAL: RANGE_STOP_CMD / SESSION_DEINIT_CMD
    HAL-->>JNI: SESSION_STATUS_NTF (state=IDLE)
    SM-->>RS: callback.onStopped / onClosed(reason)
```

</details>

**三条关键事实**（可源码复核）：

1. **`open` 是「两步握手」**：先 `SESSION_INIT` 拿到 `INIT`，再 `SET_APP_CONFIG` 拿到 `IDLE`，两步都成功才回调 `onRangingOpened`（[`UwbSessionManager.java:1603-1619`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1603-L1619)）。
2. **每步都是异步消息 + 同步等待**：`mEventTask.execute(...)` 只投递消息（[`UwbSessionManager.java:658`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L658)），动作在 `EventTask.handleMessage` 跑（[`UwbSessionManager.java:1497`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1497)），用 `getWaitObj().blockingWait()` 等 UCI 通知（[`UwbSessionManager.java:1601`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1601)）。
3. **回调回 App 过两层 Binder**：UWBS → `IUwbRangingCallbacks`（system_server）→ `RangingManager`（`IUwbRangingCallbacks.Stub` 在 App 进程，[`RangingManager.java:35`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingManager.java#L35)）→ `RangingSession.Callback`。

---

## 3. 分阶段详解

### 3.1 阶段零：分层与目录对应（第 1 问）

| 层 | 职责 | 目录 / 证据 |
| --- | --- | --- |
| L1 Framework API | `UwbManager`/`RangingSession`/测量数据类，编入 bootclasspath | `framework/java/android/uwb/`（16 个）；[`UwbManager.java:66`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L66)、[`RangingSession.java:55`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingSession.java#L55) |
| L2 Framework 初始化 | 注册进 `SystemServiceRegistry` | [`UwbFrameworkInitializer.java:28`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbFrameworkInitializer.java#L28) |
| L3 Binder 服务壳 | `IUwbAdapter.Stub`，权限校验、按 chipId 路由 | [`UwbServiceImpl.java:67`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L67) |
| L4 会话编排（核心） | 状态机、线程模型、参数装配、结果转换、抢占 | [`UwbSessionManager.java:140`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L140) |
| L5 协议参数层 | FiRa/CCC/Aliro/Radar 四套 TLV 编解码 | `support_lib/.../support/` + `params/`；[`FiraEncoder.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L49) |
| L6 厂商适配（**两套并存**） | `service/` 版与 `indev_uwb_adaptation/` 版同名类，见 3.7 | — |
| L7 JNI / UCI | Java native → **Rust** UCI 栈 → HAL 字节流 | `service/java/.../jni/`（3 个 .java）+ `service/uci/jni/src/`（7 个 .rs） |
| L8 HAL 契约 | AIDL 定义，**实现不在本树** | `hardware/interfaces/uwb/aidl/.../`；[`IUwbChip.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbChip.aidl#L28) |
| — AndroidX 后端 | 独立进程兼容层 | `androidx_backend/`（33 个）；`UwbService.java:31` |

**两处必须点明的偏差**：

- L7 的 UCI 栈**不是 Java 而是 Rust**（`service/uci/jni/src/`，7 个 .rs）。APEX 只打包一个 JNI 库 `libuwb_uci_jni_rust`（[`packages/modules/Uwb/apex/Android.bp:29`](../../../../../AOSP/aosp/packages/modules/Uwb/apex/Android.bp#L29)），**不含** indev 的 `uwb_adaptation_jni`。
- **HAL 极窄**：`IUwb` 只有 `getChips()/getChip(name)`（[`IUwb.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwb.aidl#L28)）；`IUwbChip` 只有 `open/close/coreInit/sessionInit/getSupportedAndroidUciVersion/sendUciMessage`（[`IUwbChip.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbChip.aidl#L28)）。**start/stop/reconfigure 全走 `sendUciMessage(byte[])` 裸字节流**——HAL 不解析 UCI 语义，只是字节搬运工；真正语义在 Rust 栈与 `FiraEncoder`。厂商实现不在本树。

### 3.2 阶段一：初始化（open）

- App 入口 `UwbManager.openRangingSession`（[`UwbManager.java:651`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L651)），要求 `UWB_PRIVILEGED` + `UWB_RANGING` 双权限（[`UwbManager.java:647`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L647)），委托 `RangingManager.openSession`（[`RangingManager.java:61`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingManager.java#L61)）。`RangingManager` 继承 `IUwbRangingCallbacks.Stub`（[`RangingManager.java:35`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingManager.java#L35)）——**回调接收端就在 App 进程**，服务回调 App 是真实跨进程调用。
- `UwbServiceImpl.openRanging`（[`UwbServiceImpl.java:292`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L292)）只做 `enforceUwbPrivilegedPermission()`（[`UwbServiceImpl.java:297`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L297)）与 `validateChipId`（[`UwbServiceImpl.java:298`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L298)）后转 `UwbServiceCore`；后者 `openRanging`（[`UwbServiceCore.java:637`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L637)）是**协议分派点**：UUID bundle → `ProfileManager.activateProfile`，否则依次判断 FiRa/CCC/Aliro/Radar（[`UwbServiceCore.java:649-700`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L649-L700)），FiRa 分支按 UCI 版本与 capability 决定是否开 RSSI 上报与 diagnostics（[`UwbServiceCore.java:661-671`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L661-L671)）。
- `UwbSessionManager.initSession`（[`UwbSessionManager.java:570`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L570)）是**准入控制点**，四道闸门：① 前台策略——attribution 内有非特权第三方 App 且不在前台、`isBackgroundRangingEnabled()` 为假 → `onRangingOpenFailed(SYSTEM_POLICY)`（[`UwbSessionManager.java:586-595`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L586-L595)）；② 重复会话 → `STATUS_CODE_ERROR_SESSION_DUPLICATE`（[`UwbSessionManager.java:601-609`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L601-L609)）；③ 会话数上限，FiRa 超限先试 `tryMakeSpaceForFiraSession` 抢占（[`UwbSessionManager.java:612-640`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L612-L640)）；④ 死亡通知 `linkToDeath`（[`UwbSessionManager.java:643`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L643)）。
- 通过后入表并投递 `SESSION_OPEN_RANGING`（[`UwbSessionManager.java:656-658`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L656-L658)）。

**为什么这样设计**：准入集中一处，保证「所有会话走同一道闸」。权限在 Binder 层校验（可信边界），业务策略在 `UwbSessionManager` 校验（可演进）。`linkToDeath` 放这里而非 `RangingSession`，因为 system_server 不该信任客户端会主动 close。

### 3.3 阶段二：配置参数下发

- `setAppConfigurations`（[`UwbSessionManager.java:539`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L539)）先处理**时间基准继承**：若本会话引用另一会话 handle，则 `updateFiraParamsForSessionTimeBase`（[`UwbSessionManager.java:543-546`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L543-L546)），再调 `mConfigurationManager.setAppConfigurations(...)`（[`UwbSessionManager.java:549`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L549)）。
- `UwbConfigurationManager.setAppConfigurations`（[`UwbConfigurationManager.java:48`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L48)）经 `TlvEncoder.getEncoder(...)`（[`TlvEncoder.java:32`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/TlvEncoder.java#L32)）取 encoder，再 `getTlvBuffer(params, protocolVersion)`（[`UwbConfigurationManager.java:60`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L60)）。FiRa 用 `FiraEncoder`（[`FiraEncoder.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L41)），`getTlvBuffer`（[`FiraEncoder.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L49)）分派到 `getTlvBufferFromFiraOpenSessionParams`（[`FiraEncoder.java:72`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L72)）；**参数清单在 [`FiraEncoder.java:80-176`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L80-L176)**，逐项见 3.8。
- TLV 为空视为成功（[`UwbConfigurationManager.java:81-84`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L81-L84)），因为 `FiraRangingReconfigureParams` 的 TLV 数可能为 0；成功且注册 OEM 回调时，额外通知 `onSessionConfigurationReceived` 并允许 OEM 改写 status（[`UwbSessionManager.java:552-566`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L552-L566)）。

**为什么用 TLV**：UCI 规范本身用 TLV，且 FiRa 1.0/1.1/2.0 字段增减频繁。链式 `putByte/putShort` 让版本差异写成 if 分支（如 2.0+ 才下发 8 字节 `UWB_INITIATION_TIME`，[`FiraEncoder.java:154`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L154)），无需多套结构体。

### 3.4 阶段三：开始测距（start）

- `RangingSession.start` 要求状态 `IDLE`，否则抛 `IllegalStateException`（[`RangingSession.java:527`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingSession.java#L527)），然后 `mAdapter.startRanging`（[`RangingSession.java:533`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingSession.java#L533)）；`UwbServiceImpl.startRanging`（[`UwbServiceImpl.java:308`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L308)）→ `UwbServiceCore` → `UwbSessionManager.startRanging`（[`UwbSessionManager.java:718`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L718)）。
- 按**当前状态**三路分支（[`UwbSessionManager.java:730-763`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L730-L763)）：`IDLE` → 先按协议更新 start 时才定的参数（Aliro RAN multiplier / STS index，[`UwbSessionManager.java:732-748`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L732-L748)；FiRa `updateFiraParamsOnStartIfChanged`，[`UwbSessionManager.java:749`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L749)），再投递 `SESSION_START_RANGING`；`ACTIVE` → 回 `onRangingStartFailed(STATUS_CODE_REJECTED)`（[`UwbSessionManager.java:754`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L754)）；其他 → `STATUS_CODE_FAILED`（[`UwbSessionManager.java:758`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L758)）。
- `handleStartRanging`（[`UwbSessionManager.java:1653`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1653)）中若 `getNeedsAppConfigUpdate()` 为真，**先补一次配置下发**（[`UwbSessionManager.java:1661-1673`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1661-L1673)），再 `mNativeUwbManager.startRanging`（[`UwbSessionManager.java:1676`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1676)）。

**为什么 start 要补配置**：start 时才定的参数（Aliro/CCC 的 scrambling、FiRa 的 absolute initiation time）不能放 open——open 到 start 可能隔很久，时间基准会漂。代价是 start 多一个 UCI 往返。会话状态常量见 [`UwbUciConstants.java:54-58`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java#L54-L58)（`INIT=0x00`/`DEINIT=0x01`/`ACTIVE=0x02`/`IDLE=0x03`/`ERROR=0xFF`）。

### 3.5 阶段四：数据回调

- **native → Java**：`onRangeDataNotificationReceived`（[`UwbSessionManager.java:273`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L273)）。它**不校验权限**，权限在通知管理器做。
- **两条并行处理**：`onRangingResult(...)`（[`UwbSessionManager.java:279`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L279)，主路径）与 `processRangeData(...)`（[`UwbSessionManager.java:280`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L280)，旁路，**只处理 OWR_AOA**，见 [`UwbSessionManager.java:840`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L840)，用于指向判定，详见 3.10）。
- **错误连击检测**：若开启 error streak timer，连续全错会启动超时计时器（[`UwbSessionManager.java:281-289`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L281-L289)；`hasAllRangingResultError` 在 [`UwbSessionManager.java:247`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L247)）。
- **转 report**：`UwbSessionNotificationManager.onRangingResult`（[`UwbSessionNotificationManager.java:69`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L69)）调 `getRangingReport`（[`UwbSessionNotificationManager.java:584`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L584)）。**首次投递前做一次性权限检查**（[`UwbSessionNotificationManager.java:72-81`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L72-L81)），用 `isDataDeliveryPermissionCheckNeeded()` 做开关，避免每条测量都查权限；按 `getRangingMeasuresType()` 三路分派 `TWO_WAY`/`OWR_AOA`/`DL_TDOA`（[`UwbSessionNotificationManager.java:587-593`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L587-L593)）；**AoA 是否输出由 open 参数决定**，`getAoaResultRequest()` 五档分别控制方位角/俯仰角（[`UwbSessionNotificationManager.java:604-624`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L604-L624)）。
- **OEM 可改写 report**：`onRangingReportReceived`（[`UwbSessionNotificationManager.java:106`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L106)）返回的 report 会替换原值——厂商定制测量结果的合法钩子。
- **跨进程**：`uwbRangingCallbacks.onRangingResult(...)`（[`UwbSessionNotificationManager.java:114`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L114)）。

**单条测量的构造**（TWR 为例，[`UwbSessionNotificationManager.java:645-700`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L645-L700)）：距离**必填**（[`UwbSessionNotificationManager.java:662`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L662)），本端 AoA **可选**（[`UwbSessionNotificationManager.java:666`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L666)），目的端 AoA 又一个可选字段（[`UwbSessionNotificationManager.java:679`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L679)）；若该 controlee 配了滤波引擎，再走 `filterMeasurement`（[`UwbSessionNotificationManager.java:697`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L697)）。**为什么权限只查一次**：UWB 测量频率可达每秒数十次，每条都查会成为瓶颈，而权限在会话生命周期内不变——典型「会话级缓存换吞吐」。

### 3.6 阶段五：结束（stop / close）

- **stop 与 close 是两件事**：`stop` 只把 `ACTIVE` → `IDLE`，资源保留、可再 `start`——`stopRangingInternal`（[`UwbSessionManager.java:766`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L766)）在 `ACTIVE` 时投递 `SESSION_STOP_RANGING`（[`UwbSessionManager.java:780`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L780)），已是 `IDLE` 则直接回调成功（[`UwbSessionManager.java:781`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L781)），即**幂等**；`close` 才真正 `deInitSession`。
- `UwbServiceImpl.stopRanging`（[`UwbServiceImpl.java:322`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L322)）与 `closeRanging`（[`UwbServiceImpl.java:328`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L328)）分别对应。stop 有 `triggeredBySystemPolicy` 变体（[`UwbSessionManager.java:766`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L766)），系统策略触发的 stop 走同一路径但带标志位，便于区分「用户主动停」与「系统强制停」；会话销毁时清 `mControleeList`（[`UwbSessionManager.java:3121-3125`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L3121-L3125)）。

**为什么 stop 必须幂等**：系统策略、应用主动、错误恢复三条路径都可能触发 stop；若不幂等会出现「已经停了还报错」，上层无法区分真失败与重复停。

### 3.7 第 7 问专答：`UwbServiceCore` 的两个实现

树里有**两个同名类**，分属不同包、性质完全不同，这是本模块最易误读处：

| | `service/` 版 | `indev_uwb_adaptation/` 版 |
| --- | --- | --- |
| 全限定名 | `com.android.server.uwb.UwbServiceCore` | `com.android.server.uwb.indev.UwbServiceCore` |
| 行数 | 1417 | 272 |
| 声明 | `UwbServiceCore.java:99` | `.../indev/UwbServiceCore.java:34` |
| 构造 | 8 参 | **无参**，构造里 `loadLibrary("uwb_adaptation_jni")`（`.../indev/UwbServiceCore.java:41`） |
| 依赖 | `NativeUwbManager`（标准 UCI JNI） | 一整套 `native*`（`.../indev/UwbServiceCore.java:242-270`） |
| 注释 | 无 placeholder 字样 | **自标 "Uwb Service Core placeholder"**（`.../indev/UwbServiceCore.java:32`） |
| 编译 | `java/**/*.java` 通配包含（[`packages/modules/Uwb/service/Android.bp:31`](../../../../../AOSP/aosp/packages/modules/Uwb/service/Android.bp#L31)） | 构建文件名 `unused_Android.bp` 且**全文件被注释**（[`packages/modules/Uwb/indev_uwb_adaptation/unused_Android.bp:19`](../../../../../AOSP/aosp/packages/modules/Uwb/indev_uwb_adaptation/unused_Android.bp#L19)） |
| 进 APEX | 是（`standalone_contents: ["service-uwb"]`） | 否（apex 只打包 `libuwb_uci_jni_rust`） |
| 被引用 | 是，`UwbInjector` 字段与 `getUwbServiceCore()` 类型（[`UwbInjector.java:109`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L109)、[`UwbInjector.java:220`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L220)） | **否**：`service/` 下 378 个 .java 无一处 `import ...indev`（grep 无命中） |

**结论**：`indev_uwb_adaptation` 是「用 Rust 重写服务核心」留下的**骨架**，当前**不编译、不被引用、不进 APEX**；其 272 行 100% 是 `native*` 声明与转发，唯一 Java 逻辑是把 native 回调原样转给 `IUwbServiceListener`（`.../indev/UwbServiceCore.java:58`）。真正生效的 `service/` 版职责为：

- **适配器状态机**：`updateState(int, String)`（[`UwbServiceCore.java:335`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L335)），维护 `DISABLED`/`ENABLED_INACTIVE`/`ENABLED_ACTIVE`/`ENABLED_HW_IDLE`。
- **多客户端 HW 使能仲裁**：内部类 `UwbClientHwState`（[`UwbServiceCore.java:216`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L216)）按 `AttributionSourceHolder` 记录每个客户端的使能意愿，`shouldHwBeEnabled()`（[`UwbServiceCore.java:260`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L260)）汇总决定硬件是否上电——**这是「多个 App 同时想用 UWB 时不要互相关掉硬件」的仲裁器**。
- **通知汇总**：`implements INativeUwbManager.DeviceNotification, VendorNotification, CountryCodeChangedListener`（`UwbServiceCore.java:99`），处理 `onDeviceStatusNotificationReceived`（[`UwbServiceCore.java:385`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L385)）、`onCoreGenericErrorNotificationReceived`（[`UwbServiceCore.java:496`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L496)）、`onCountryCodeChanged`（[`UwbServiceCore.java:507`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L507)）。
- **协议分派**（[`UwbServiceCore.java:637`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L637)）、**能力缓存**（`getCachedSpecificationParams`，[`UwbServiceCore.java:569`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L569)）、**看门狗** `WATCHDOG_MS = 10000`（[`UwbServiceCore.java:117`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L117)）、**OEM 回调持有者**（`isOemExtensionCbRegistered`，[`UwbServiceCore.java:327`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L327)）。

**与标准 service 的关系一句话**：`UwbServiceImpl`（Binder 壳，权限）→ `UwbServiceCore`（服务级：适配器/电源/状态/分派）→ `UwbSessionManager`（会话级：编排）→ `NativeUwbManager`（UCI）。两者关注点不重叠。

### 3.8 第 5 问专答：FiRa 到底定义了哪些测距参数

**先纠正一个常见误判**：`hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/` 里**没有** session ID、device role、ranging round、slot。该目录是「Android 对 UCI 的**厂商扩展**」，README 明确只放 Android 特定增补（`fira_android/README.md:1-12`）。它实际包含：Android 专用 GID `0xC`（[`fira_android/UwbVendorGids.aidl:35`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorGids.aidl#L35)）；`UwbVendorGidAndroidOids.aidl` 的三个 OID `ANDROID_GET_POWER_STATS=0x0`/`SET_COUNTRY_CODE=0x1`/`RANGE_DIAGNOSTICS=0x2`（`fira_android/UwbVendorGidAndroidOids.aidl:30-39`）；**只加两种 session type** 的 `UwbVendorSessionInitSessionType.aidl`（`CCC=0xA0`、`RADAR=0xA1`，[`fira_android/UwbVendorSessionInitSessionType.aidl:31`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorSessionInitSessionType.aidl#L31)）；`UwbVendorReasonCodes.aidl`（如 `REASON_ERROR_INVALID_CHANNEL_WITH_AOA=0x80`、`STOPPED_DUE_TO_OTHER_SESSION_CONFLICT=0x81`，`fira_android/UwbVendorReasonCodes.aidl:33-35`）；以及 CCC app config TLV、status codes、capability、Radar 两个。

**真正的测距参数在这里**：`service/support_lib/src/com/google/uwb/support/fira/`（14 个 .java，6306 行）。`FiraOpenSessionParams` 用 bundle key 承载 60+ 参数（[`FiraOpenSessionParams.java:160-263`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L160-L263)）。核心：

| 参数（bundle key） | 语义 | 证据 |
| --- | --- | --- |
| `session_id` | 4 字节会话 ID，App 生成 | [`FiraOpenSessionParams.java:161`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L161) |
| `session_type` | 0x00 测距 / 0x01 数据传输 / 私有段 | [`FiraOpenSessionParams.java:162`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L162) |
| `device_type` | Controlee(0)/Controller(1)/DT_Tag(2) | [`FiraParams.java:144-148`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L144-L148) |
| `device_role` | Responder(0)/Initiator(1)/UT_Tag(4)/Advertiser(5)/Observer(6)/DT_Anchor(7)/DT_Tag(8) | [`FiraParams.java:163-175`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L163-L175) |
| `ranging_round_usage` | 决定测距原理（见 3.9） | [`FiraParams.java:192-213`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L192-L213) |
| `multi_node_mode` | Unicast(0)/OneToMany(1)/ManyToMany(2) | [`FiraParams.java:224-229`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L224-L229) |
| `slot_duration_rstu` / `slots_per_ranging_round` | slot 时长 / 每 round slot 数（UCI 默认 25） | [`FiraOpenSessionParams.java:171-172`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L171-L172)、[`FiraParams.java:452`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L452) |
| `ranging_interval_ms` | round 间隔 | [`FiraOpenSessionParams.java:173`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L173) |
| `block_stride_length` / `hopping_mode` | 跳频块步长 / 开关 | [`FiraOpenSessionParams.java:174-175`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L174-L175)、[`FiraParams.java:454`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L454) |
| `max_ranging_round_retries` / `session_priority` | 单 round 重试上限 / 抢占优先级 | [`FiraOpenSessionParams.java:176-177`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L176-L177) |
| `mac_address_mode` | 2 字节 / 8 字节 MAC | [`FiraOpenSessionParams.java:178`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L178) |
| `channel_number` / `preamble_code_index` | 射频信道 / 前导码索引 | [`FiraOpenSessionParams.java:181-182`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L181-L182) |
| `rframe_config` | 测距帧格式（带/不带 STS） | [`FiraOpenSessionParams.java:183`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L183)、[`FiraParams.java:126`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L126) |
| `sts_config` / `sts_length` / `sts_segment_count` | 安全测距核心 | [`FiraOpenSessionParams.java:189-190`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L189-L190)、[`FiraParams.java:466`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L466) |
| `aoa_result_request` | AoA 输出模式（5 档） | [`FiraOpenSessionParams.java:208`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L208) |
| `range_data_ntf_config` / `proximity_near` / `proximity_far` | 上报策略与近/远门限 | [`FiraOpenSessionParams.java:209-211`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L209-L211) |
| `dest_address_list` | Controller 的对端列表 | [`FiraOpenSessionParams.java:168`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L168) |
| `absolute_initiation_time_us` | FiRa 2.0 的 8 字节绝对起始时间 | [`FiraOpenSessionParams.java:170`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L170) |

这些 key 最终在 `getTlvBufferFromFiraOpenSessionParams`（[`FiraEncoder.java:72`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L72)）里逐个 `putByte/putShort/putInt` 成 UCI TLV（[`FiraEncoder.java:80-176`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L80-L176)）。**编码顺序不是 bundle 声明顺序，而是 UCI Config ID 顺序**（`RANGING_ROUND_USAGE` 首个，[`FiraEncoder.java:81`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L81)；`DEVICE_ROLE` 居中，[`FiraEncoder.java:97`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L97)）。**易漏细节**：`RANGING_INTERVAL` 在 `deviceRole != RANGING_DEVICE_UT_TAG` 时才发（[`FiraEncoder.java:128`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L128)），`DEVICE_TYPE` 在 `deviceRole != RANGING_DEVICE_DT_TAG` 时才发（[`FiraEncoder.java:131`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L131)）。不同 role 的合法 UCI 参数集不同，编码器在替 UWBS 做合法性过滤。

### 3.9 第 6 问专答：测距原理在代码里如何体现

**核心结论：Android 侧不做 ToF / TDoA / AoA 解算，只做「选模式 + 搬数据 + 单位换算」。**

**模式选择靠一个字段** `ranging_round_usage`（[`FiraParams.java:192-213`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L192-L213)）：`UL_TDOA`=0（上行到达时间差）、`SS_TWR_DEFERRED`=1、`DS_TWR_DEFERRED`=2、`SS_TWR_NON_DEFERRED`=3、`DS_TWR_NON_DEFERRED`=4（这四者为双向测距 ToF，分单/双边、延迟/非延迟）、`DL_TDOA`=5（下行到达时间差）、`OWR_AOA_MEASUREMENT`=6（单向测距 + 到达角）、`DATA_TRANSFER_MODE`=9（不测距只传数据）。**ToF 在代码里的痕迹（最有说服力的对比）**：`UwbTwoWayMeasurement`（[`UwbTwoWayMeasurement.java:22`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L22)）只有 `mDistance` 一个距离字段（[`UwbTwoWayMeasurement.java:26`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L26)），**没有任何发送/接收/回复时间戳**；而 `UwbDlTDoAMeasurement`（[`UwbDlTDoAMeasurement.java:23`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbDlTDoAMeasurement.java#L23)）有全套 `mTxTimestamp`、`mRxTimestamp`、`mInitiatorReplyTime`、`mResponderReplyTime`、`mInitiatorResponderTof`（[`UwbDlTDoAMeasurement.java:36-42`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbDlTDoAMeasurement.java#L36-L42)）。这说明：**TWR 的 ToF 已在 UWBS 固件内解算完，只上报一个 `distance`（厘米）；DL-TDoA 因需多锚点协同，必须把原始时间戳全部上抛给主机侧算**。

**AoA 的体现**：`UwbTwoWayMeasurement` 有 8 个 AoA 字段（[`UwbTwoWayMeasurement.java:27-34`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L27-L34)）——本端方位角/俯仰角 + 各自 FOM，以及目的端同名四项；FOM（Figure of Merit）是置信度，Android 原样透传。`UwbOwrAoaMeasurement`（[`UwbOwrAoaMeasurement.java:20`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbOwrAoaMeasurement.java#L20)）**只有角度没有距离**（[`UwbOwrAoaMeasurement.java:26-29`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbOwrAoaMeasurement.java#L26-L29)）——OWR_AOA 是纯角度模式。

**Android 侧唯一的「计算」是单位换算**：`computeAngleOfArrivalMeasurement(...)` 把原始 AoA 与 FOM 转成 `AngleOfArrivalMeasurement`（[`UwbSessionNotificationManager.java:666`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L666)），最终暴露为 `AngleMeasurement`（[`AngleMeasurement.java:36`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/AngleMeasurement.java#L36)）；距离侧 `DistanceMeasurement`（[`DistanceMeasurement.java:37`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/DistanceMeasurement.java#L37)）封装厘米整数，无浮点——这**不是解算**。控制 AoA 输出的开关是 `aoa_result_request` 五档（不要 AoA / 要 / 要且交织 / 只要方位 / 只要俯仰，[`UwbSessionNotificationManager.java:604-624`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L604-L624)），它直接决定 report 里**是否构造**角度对象，而非填空值。

### 3.10 第 9 问专答：智能家居「靠近开锁/开灯」的能力支撑

代码里有一条**与主测距路径平行的专门链路**：

- **前提**：`ranging_round_usage` 必须是 `OWR_AOA_MEASUREMENT`（=6）。`processRangeData` 首行就过滤其他类型（[`UwbSessionManager.java:840`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L840)）。
- **目标跟踪**：`updateAdvertiseTarget(...)`（[`UwbSessionManager.java:851`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L851)）。`UwbAdvertiseManager`（[`UwbAdvertiseManager.java:31`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L31)）为每个 MAC 维护 `UwbAdvertiseTarget`（[`UwbAdvertiseManager.java:167`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L167)），保存最近若干次 AoA 方位/俯仰样本（[`UwbAdvertiseManager.java:169-170`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L169-L170)）。
- **指向判定不是「看一眼就开」**：`isPointedTarget(macAddressBytes)`（[`UwbAdvertiseManager.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L49)）要求同时满足：① **角度方差在阈值内**——`calculateAoaVariance`（[`UwbAdvertiseManager.java:181`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L181)）、`isWithinCriterionAngle`（[`UwbAdvertiseManager.java:218`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L218)）、`getVarianceOfAzimuth`/`getVarianceOfElevation`（[`UwbAdvertiseManager.java:245`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L245)、[`UwbAdvertiseManager.java:249`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L249)），用方差而非单次角度是为滤掉噪声误触发；② **时间窗内**——`isWithinTimeThreshold`（[`UwbAdvertiseManager.java:115`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L115)）、`isWithinCriterionVariance`（[`UwbAdvertiseManager.java:87`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L87)），过期目标由 `checkAndRemoveStaleAdvertiseTarget`（[`UwbAdvertiseManager.java:103`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L103)）清掉。
- **OEM 可否决**：即使判定为真，仍调 `onCheckPointedTarget(...)`（[`UwbSessionManager.java:869`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L869)），OEM 返回 false 即不算指向——给厂商留「加严判定」钩子。
- **只有判定为「指向」才投递数据**：`if (advertisePointingResult)`（[`UwbSessionManager.java:878`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L878)）成立后，才把该 MAC 缓存的应用层 payload 按 sequence number 顺序回调（[`UwbSessionManager.java:884-894`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L884-L894)），随后 `removeAdvertiseTarget` 清理（[`UwbSessionManager.java:896`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L896)）。

**这条链路的语义**：门锁/灯具作为 Controlee 周期发 OWR_AOA 帧并捎带一小段应用数据（如开锁令牌）；手机作为 Controller 持续测角，**只有「角度稳定指向某目标」且「缓存里有该 MAC 的 payload」时，才把 payload 交给上层去开锁**。这样防的是「路过偶然扫到」——必须稳定指向，且按 MAC 匹配不会串号。**还缺的一环（必须标注）**：`ProfileManager.activateProfile` 目前**只实例化 `PacsControleeSession`**（[`ProfileManager.java:345`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L345)），注释明写 "Only PACS controlee/responder is supported now"（[`ProfileManager.java:355`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L355)）；`PacsControllerSession`（[`PacsControllerSession.java:56`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControllerSession.java#L56)）虽已实现扫描状态机（[`PacsControllerSession.java:207`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControllerSession.java#L207)），却未被 `ProfileManager` 引用。**「手机作为 Controller 去开锁」这条 profile 路径在本树内不可达**，只能走非 profile 的裸 FiRa OWR_AOA 会话 + `processRangeData` 旁路。

### 3.11 第 8 问专答：多设备并发调度与冲突处理

**第一层：会话数硬上限 + 按协议分桶**。`initSession` 按协议分别检查（[`UwbSessionManager.java:614-631`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L614-L631)），计数见 `getAliroSessionCount`（[`UwbSessionManager.java:981`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L981)）、`getCccSessionCount`（[`UwbSessionManager.java:985`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L985)）、`getFiraSessionCount`（[`UwbSessionManager.java:989`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L989)），底层 `getProtocolSessionCount`（[`UwbSessionManager.java:993`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L993)）。**为什么分桶**：不同协议对时隙要求不同，混算会让 CCC 吃光 FiRa 名额。**第二层：优先级抢占（仅 FiRa）**。FiRa 超限时调 `tryMakeSpaceForFiraSession(priorityThreshold)`（[`UwbSessionManager.java:662`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L662)），找同协议最低优先级会话（`getSessionWithLowestPriorityByProtocol`，[`UwbSessionManager.java:1035`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1035)），若低于阈值就踢掉腾位（[`UwbSessionManager.java:671`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L671)）。**为什么 Aliro/CCC 不抢占**：注释给了理由——"All ALIRO sessions have the same priority so there's no point in trying to make space"（[`UwbSessionManager.java:617`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L617)、[`UwbSessionManager.java:623`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L623)）；同优先级互踢只会抖动。

**优先级怎么算**（`calculateSessionPriority`，[`UwbSessionManager.java:2382`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2382)）：Aliro/CCC=80（[`UwbSessionManager.java:2234`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2234)、[`UwbSessionManager.java:2236`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2236)）> 系统 App=70（[`UwbSessionManager.java:2238`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2238)）> 前台第三方 App=60（[`UwbSessionManager.java:2240`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2240)）> 默认 50（[`UwbSessionManager.java:2244`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2244)）> 后台第三方 App=40（[`UwbSessionManager.java:2246`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2246)）。数值越大越优先；「前台」判定靠 `isForegroundAppOrService`（[`UwbSessionManager.java:2392`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2392)）。**FiRa 参数里的 `session_priority` 可覆盖默认 50**（[`UwbSessionManager.java:2354`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2354)）——给系统级应用留的逃生门。

**第三层：状态变更时重算**。App 前后台切换时 `onUidImportance`（[`UwbSessionManager.java:207`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L207)）会重算优先级（`registerUidImportanceTransitions` 在 [`UwbSessionManager.java:242`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L242)，重算在 [`UwbSessionManager.java:231`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L231)）。后台会话切前台会「升权」，反之降权。

**冲突的实际表现**（不止「拒绝新会话」一种）：`STATUS_CODE_ERROR_MAX_SESSIONS_EXCEEDED` → 回调 `MAX_SESSIONS_REACHED`（[`UwbSessionManager.java:633`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L633)）；`REASON_ERROR_STOPPED_DUE_TO_OTHER_SESSION_CONFLICT`（0x81，[`fira_android/UwbVendorReasonCodes.aidl:35`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorReasonCodes.aidl#L35)）→ 已有会话被停；`STATE_CHANGE_REASON_CODE_ERROR_INSUFFICIENT_SLOTS_PER_RR`（0x21，[`FiraParams.java:663`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L663)）/ `INVALID_RANGING_INTERVAL`（0x23，[`FiraParams.java:665`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L665)）→ 参数层面就放不下，UWBS 直接拒。

---

## 4. 关键数据结构 / 线程模型

### 4.1 第 4 问专答：Controller 与 Controlee

![13-uwb-ranging 流程图 2](./images/13-uwb-ranging-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
graph TB
    subgraph "FiRa 会话角色（ranging_round_usage 决定物理原理）"
        C["Controller / Initiator<br/>device_type=1, device_role=1<br/>发起测距、编排 round、管理 controlee 列表"]
        E["Controlee / Responder<br/>device_type=0, device_role=0<br/>响应测距、被动上报测量"]
        A["Advertiser<br/>device_role=5<br/>单向广播 AoA 帧（OWR_AOA 场景）"]
        O["Observer<br/>device_role=6<br/>只收不发"]
        DT["DT_Anchor(7) / DT_Tag(8)<br/>DL-TDoA 下行定位锚点与标签"]
    end
    C -->|"DST_MAC_ADDRESS + NUMBER_OF_CONTROLEES<br/>下发对端列表"| E
    C -->|"controllerMulticastListUpdate<br/>ADD/DELETE"| E
    E -->|"RANGE_DATA_NTF<br/>距离 + AoA + FOM"| C
    A -->|"OWR_AOA 帧 + 应用 payload"| C
    C -.->|"isPointedTarget 方差判定"| A
    DT -->|"TxTimestamp/RxTimestamp<br/>原始时间戳"| C
```

</details>

**核心区别一句话**：**Controller 是「编排者」，Controlee 是「应答者」**——Controller 决定这轮和谁测、何时开始、用几个 slot；Controlee 只按编排时序回应并上报自己的测量。

| 维度 | Controller | Controlee |
| --- | --- | --- |
| device_type | `RANGING_DEVICE_TYPE_CONTROLLER = 1`（[`FiraParams.java:146`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L146)） | `RANGING_DEVICE_TYPE_CONTROLEE = 0`（[`FiraParams.java:144`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L144)） |
| 典型 device_role | `RANGING_DEVICE_ROLE_INITIATOR = 1`（[`FiraParams.java:165`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L165)） | `RANGING_DEVICE_ROLE_RESPONDER = 0`（[`FiraParams.java:163`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L163)） |
| 对端列表 | 须下发 `NUMBER_OF_CONTROLEES` + `DST_MAC_ADDRESS`（[`FiraEncoder.java:137`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L137)），**仅 time-scheduled TWR** | 不需要，只认自己的 `DEVICE_MAC_ADDRESS`（[`FiraEncoder.java:85`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L85)） |
| 动态增删对端 | `addControlee`/`removeControlee` → `controllerMulticastListUpdate`（[`UwbSessionManager.java:1928`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1928)） | 无此能力 |
| 会话内对象 | `mControleeList`，每项一个 `UwbControlee`（[`UwbSessionManager.java:2302`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2302)） | 无 |
| 测量滤波 | 每个 controlee 分别滤波（[`UwbSessionNotificationManager.java:697`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L697)） | 不需要 |
| profile 实现 | `PacsControllerSession`（**已实现未接通**，[`PacsControllerSession.java:56`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControllerSession.java#L56)） | `PacsControleeSession`（**唯一接通**，[`ProfileManager.java:357`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L357)） |

**对端列表构造**：`mControleeList` 从 `getDestAddressList()` stream 出 `UwbControlee`（[`UwbSessionManager.java:2341`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2341)）；`addControlee`（[`UwbSessionManager.java:2538`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2538)）有 `noneMatch` 去重，`removeControlee`（[`UwbSessionManager.java:2572`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2572)）按地址移除。**「必须有主动方和被动方」的强制点**：`DST_MAC_ADDRESS` 只在 `isTimeScheduledTwrSession(scheduledMode, rangingRoundUsage)` 为真且列表非空时下发（[`FiraEncoder.java:135`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L135)）。即**竞争（contention-based）会话不需要静态对端列表**，靠 MAC 层竞争接入；**时隙调度（time-scheduled）才必须显式列出对端**。这解释了为何某些配置下 Controller/Controlee 边界模糊——竞争模式下人人可发。

**`UwbControlee` 是什么**：不是「对端设备代理」，而是「**Controller 侧对某对端的测量后处理器**」——持有地址、`UwbFilterEngine`（[`UwbControlee.java:37`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java#L37)）、上次测量时刻（[`UwbControlee.java:40`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java#L40)）、预测超时（默认 3000ms，[`UwbControlee.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java#L41)）。`filterMeasurement`（[`UwbControlee.java:86`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java#L86)）在 [`UwbSessionNotificationManager.java:699`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L699) 被调用，可平滑/预测结果。

### 4.2 核心数据结构

| 结构 | 位置 | 作用 |
| --- | --- | --- |
| `UwbSessionManager.UwbSession` | [`UwbSessionManager.java:2224`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2224) | 单会话全上下文，`implements IBinder.DeathRecipient, Closeable` |
| `UwbRangingData` | [`UwbRangingData.java:20`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbRangingData.java#L20) | 一次 `RANGE_DATA_NTF` 的原始载荷 |
| `UwbTwoWayMeasurement` | [`UwbTwoWayMeasurement.java:22`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L22) | TWR：距离 + 8 个 AoA 字段 + RSSI + slotIndex |
| `UwbOwrAoaMeasurement` | [`UwbOwrAoaMeasurement.java:20`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbOwrAoaMeasurement.java#L20) | OWR_AoA：只有角度，无距离 |
| `UwbDlTDoAMeasurement` | [`UwbDlTDoAMeasurement.java:23`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbDlTDoAMeasurement.java#L23) | DL-TDoA：全套时间戳 + 锚点坐标 |
| `RangingReport` | [`RangingReport.java:37`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingReport.java#L37) | App 可见的一次测量集合 |
| `RangingMeasurement` | [`RangingMeasurement.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingMeasurement.java#L41) | App 可见单条测量（Parcelable） |
| `UwbAddress` | `UwbAddress.java:33` | 设备地址，2/8 字节（`EXTENDED_ADDRESS_BYTE_LENGTH = 8`，[`UwbAddress.java:35`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbAddress.java#L35)） |
| `SessionHandle` | [`SessionHandle.java:28`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/SessionHandle.java#L28) | 跨进程会话句柄（Parcelable） |

**三种测量并存**（[`UwbRangingData.java:28-31`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbRangingData.java#L28-L31)）：TWR 与 DL-TDoA 是**数组**，OWR_AOA 是**单个**（`mRangingOwrAoaMeasure`）——因为 OWR_AOA 一次通知只有一个目标，TWR/DL-TDoA 一次可能含多个对端或锚点。

### 4.3 线程模型

| 线程 | 创建处 | 职责 |
| --- | --- | --- |
| `UwbService`（HandlerThread） | [`UwbInjector.java:124`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L124) | **唯一业务线程**，所有会话操作、状态机、UCI 回调 |
| Binder 线程池 | system_server 默认 | `UwbServiceImpl` 的 AIDL 入口（权限校验在此） |
| 一次性单线程 Executor | [`UwbInjector.java:491`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L491)（`newSingleThreadExecutor`） | `runTaskOnSingleThreadExecutor` 跑带超时的 open/start |
| App 侧 Executor | `openRangingSession` 的 `executor` 参数 | 回调最终在 App 指定线程执行 |

**同步模型：消息 + WaitObj 阻塞等待**：

![13-uwb-ranging 流程图 3](./images/13-uwb-ranging-fig3.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
graph TD
    B["Binder 线程<br/>UwbServiceImpl.openRanging"] -->|"initSession() 同步方法"| M["UwbSessionManager<br/>（synchronized）"]
    M -->|"mEventTask.execute()<br/>投递消息"| Q["MessageQueue<br/>(UwbService 线程)"]
    Q --> E["EventTask.handleMessage<br/>handleOpenRanging"]
    E -->|"mNativeUwbManager.initSession()"| N["Native / Rust UCI"]
    E -->|"getWaitObj().blockingWait()"| W["WaitObj<br/>（阻塞 UwbService 线程）"]
    N -->|"异步 SESSION_STATUS_NTF"| CB["UwbSessionManager<br/>onSessionStatusNotificationReceived"]
    CB -->|"notifyAll()"| W
    W --> E2["继续 setAppConfigurations"]
    E2 -->|"再次 blockingWait()"| W
```

</details>

- `mEventTask` 是绑定 `UwbService` 线程 Looper 的 `Handler`（`EventTask` 在 [`UwbSessionManager.java:1490`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1490)，`handleMessage` 在 [`UwbSessionManager.java:1497`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1497)）。
- `handleOpenRanging` 在**这个线程自己身上**调 `blockingWait()`（[`UwbSessionManager.java:1601`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1601)），即把唯一业务线程阻塞住，等 UCI 通知（由 Binder 线程投递到 `onSessionStatusNotificationReceived`，[`UwbSessionManager.java:468`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L468)）才能继续。因此 **open 全程串行、不可并发**；两个 App 同时 open，第二个必须等第一个。这是刻意的：UCI 命令本身是串行协议。超时保护：`runTaskOnSingleThreadExecutor(initSessionTask, RANGING_SESSION_OPEN_THRESHOLD_MS)`（[`UwbSessionManager.java:1631`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1631)），超时抛 `TimeoutException` 后走失败清理（[`UwbSessionManager.java:1633`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1633)、[`UwbSessionManager.java:1642`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1642)）。

**这个模型的问题（客观记录）**：源码有三处 `TODO(b/211445008)`——"Consolidate to a single uwb thread"（[`UwbSessionManager.java:1585`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1585)、[`UwbSessionManager.java:1655`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1655)）、"Move this operation to uwb thread"（[`UwbSessionManager.java:585`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L585)）。Google 自己也知道「业务线程 + 一次性 Executor + Binder 线程」三处混跑尚未收敛。

**dumpsys 也会撞锁**：`UwbSessionManager.dump` 是 `synchronized`（[`UwbSessionManager.java:3177`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L3177)），若业务线程卡在 `blockingWait`，dump 会等锁。**排查时若 `dumpsys uwb` 卡住，第一反应应是「有会话卡在 UCI 等待」**。

---

## 5. 排查手段

### 5.1 dumpsys

入口 `UwbServiceImpl.dump`（[`UwbServiceImpl.java:145`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L145)），需 `DUMP` 权限（[`UwbServiceImpl.java:146`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L146)）。按固定顺序输出**六段**：`UwbSettingsStore`（[`UwbServiceImpl.java:153`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L153)）→ `UwbMetrics`（[`UwbServiceImpl.java:155`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L155)）→ `UwbServiceCore`（[`UwbServiceImpl.java:157`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L157)）→ **`UwbSessionManager`（[`UwbServiceImpl.java:159`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L159)，所有会话完整状态，最有用）** → `UwbCountryCode`（[`UwbServiceImpl.java:161`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L161)）→ `UwbConfigStore`（[`UwbServiceImpl.java:163`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L163)），条件性追加 PowerStats（[`UwbServiceImpl.java:165`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L165)、[`UwbServiceImpl.java:170`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L170)）。三个 dump 本体在 [`UwbMetrics.java:767`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L767)、[`UwbServiceCore.java:1358`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L1358)、[`UwbSessionManager.java:3177`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L3177)。**实操建议**：若怀疑卡死，先看第 4 段，确认 `mSessionState` 是否停在 `INIT`（说明 open 卡在配置下发）。

### 5.2 log tag

| TAG | 类 | 何时看 |
| --- | --- | --- |
| `UwbService` | [`UwbService.java:30`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java#L30) | 服务启动、`publishBinderService` |
| `UwbServiceCore` | [`UwbServiceCore.java:101`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L101) | 适配器状态、电源仲裁、协议分派 |
| `UwbSessionNotiManager` | [`UwbSessionNotificationManager.java:62`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L62) | 测量上报、权限拒绝（"Not delivering ranging result because of permission denial"，[`UwbSessionNotificationManager.java:76`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L76)） |
| `UwbConfManager` | [`UwbConfigurationManager.java:35`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L35) | TLV 下发与编码器选择 |
| `UwbAdvertiseManager` | [`UwbAdvertiseManager.java:32`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L32) | 指向判定、目标增删 |
| `PacsControleeSession` | [`PacsControleeSession.java:61`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControleeSession.java#L61) | profile 会话状态机流转 |

关键日志点：`"initSession() - sessionId: ..."`（[`UwbSessionManager.java:574`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L574)）、`"sessionInit() : finish - sessionId : ..."`（[`UwbSessionManager.java:1649`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1649)）、`"startRanging() - sessionId: ..."`（[`UwbSessionManager.java:725`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L725)）、`"session is already ranging"`（[`UwbSessionManager.java:755`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L755)）、`"session can't start ranging"`（[`UwbSessionManager.java:759`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L759)）、`"Failed to initialize session - status : ..."`（[`UwbSessionManager.java:1643`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1643)）、`"Unable to update controller multicast list."`（[`UwbSessionManager.java:1938`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1938)）、`"openRanging - System policy disallows for non fg 3p apps"`（[`UwbSessionManager.java:592`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L592)）。

### 5.3 shell 命令

`UwbShellCommand`（[`UwbShellCommand.java:140`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L140)）继承 `BasicShellCommandHandler`，入口 `onCommand`（[`UwbShellCommand.java:1174`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1174)）。**这是排查 UWB 最强的工具**，能绕过 App 直接开会话。

| 命令 | 行号 | 用途 |
| --- | --- | --- |
| `force-country-code` / `get-country-code` | [`UwbShellCommand.java:1192`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1192) / [`UwbShellCommand.java:1215`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1215) | 强制/查询国家码（验证管制相关失败） |
| `set-log-mode` / `get-log-mode` | [`UwbShellCommand.java:1239`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1239) / [`UwbShellCommand.java:1255`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1255) | **UCI 日志模式，抓原始帧必须** |
| `status` | [`UwbShellCommand.java:1258`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1258) | 总状态 |
| `enable-uwb` / `disable-uwb` | [`UwbShellCommand.java:1261`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1261) / [`UwbShellCommand.java:1264`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1264) | 软开关 |
| `enable-uwb-hw` / `disable-uwb-hw` | [`UwbShellCommand.java:1267`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1267) / [`UwbShellCommand.java:1275`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1275) | **硬件级**开关（区分软/硬状态） |
| `start-fira-ranging-session` | [`UwbShellCommand.java:1286`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1286) | 直接起 FiRa 会话 |
| `start-dl-tdoa-ranging-session` / `start-ccc-ranging-session` / `start-radar-session` | [`UwbShellCommand.java:1283`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1283) / [`UwbShellCommand.java:1289`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1289) / [`UwbShellCommand.java:1292`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1292) | DL-TDoA / CCC / 雷达 |
| `reconfigure-fira-ranging-session` | [`UwbShellCommand.java:1295`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1295) | 改参数 |
| `get-ranging-session-reports` / `get-all-ranging-session-reports` | [`UwbShellCommand.java:1298`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1298) / [`UwbShellCommand.java:1311`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1311) | **取测量（单会话 / 全部）** |
| `stop-ranging-session` / `stop-all-ranging-sessions` | [`UwbShellCommand.java:1321`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1321) / [`UwbShellCommand.java:1325`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1325) | 停会话 |
| `stop-radar-session` / `stop-all-radar-sessions` | [`UwbShellCommand.java:1322`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1322) / [`UwbShellCommand.java:1333`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1333) | 停雷达 |
| `get-specification-info` | [`UwbShellCommand.java:1341`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1341) | 查能力（AoA/RSSI/diagnostics 是否支持） |
| `get-power-stats` / `enable-diagnostics-notification` | [`UwbShellCommand.java:1346`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1346) / [`UwbShellCommand.java:1361`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1361) | 功耗 / 诊断通知 |

短选项解析在 [`UwbShellCommand.java:1069-1108`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1069-L1108)。**推荐顺序**：`status` → `get-specification-info`（确认硬件能力）→ `enable-uwb-hw`（排除硬件未上电）→ `set-log-mode` → `start-fira-ranging-session` → `get-all-ranging-session-reports`。

### 5.4 stats / metrics

**statsd 原子极少**：`frameworks/proto_logging/stats/atoms/uwb/` 下**只有一个 proto**，只定义 `UwbActivityInfo`（atom id **10188**，[`uwb_extension_atoms.proto:28`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto#L28)），字段 `tx_time_ms`/`rx_time_ms`/`idle_time_ms`/`wake_count`（[`uwb_extension_atoms.proto:34`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto#L34)）。**只有功耗维度，没有测距质量维度**。

**测距统计在 `UwbStatsLog`（自动生成）+ `UwbMetrics`**：`UwbMetrics`（[`UwbMetrics.java:46`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L46)）是实际打点处，用到 `UWB_SESSION_INITED`（[`UwbMetrics.java:427`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L427)）、`UWB_RANGING_START`（[`UwbMetrics.java:449`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L449)）、`UWB_SESSION_CLOSED`（[`UwbMetrics.java:514`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L514)）、`UWB_RANGING_MEASUREMENT_RECEIVED`（[`UwbMetrics.java:308`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L308) 起按类型分）。

- **STS 类型进统计**：`STATIC`/`DYNAMIC`/`PROVISIONED`（[`UwbMetrics.java:168-172`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L168-L172)）——安全测距的合规审计点。
- **失败原因细分到 PHY/MAC 层**：`UWB_START_RANGING__STATUS__` 含 `TX_FAILED`、`RX_PHY_DEC_FAILED`、`RX_PHY_TOA_FAILED`、`RX_PHY_STS_FAILED`、`RX_MAC_DEC_FAILED`、`RX_MAC_IE_DEC_FAILED`、`RX_MAC_IE_MISSING`（[`UwbMetrics.java:217-235`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L217-L235)）。**这是区分「射频问题」还是「参数问题」的关键**：`RX_PHY_*` 基本可判射频链路，`RANGING_BAD_PARAMS` 则是配置。
- 会话时长与测距次数分桶：`UWB_SESSION_CLOSED__DURATION_BUCKET__*`（[`UwbMetrics.java:532`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L532)）、`UWB_SESSION_CLOSED__RANGING_COUNT_BUCKET__*`（[`UwbMetrics.java:548`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L548)）；`UwbMetrics.dump`（[`UwbMetrics.java:767`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L767)）把这些计数打到 dumpsys 第 2 段。**功耗查询路径**：`UwbManager.getUwbActivityEnergyInfoAsync`（[`UwbManager.java:1206`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L1206)）→ `UwbActivityEnergyInfo` → atom 10188。

---

## 6. 与其他流程的衔接

### 6.1 上游 `H-FLOW04-TO-CONN`（FLOW-04 Binder 机制）

三处实际依赖：

- **服务发布**：`UwbService.onStart()` 调 `publishBinderService(Context.UWB_SERVICE, mImpl)`（[`UwbService.java:42`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java#L42)），`mImpl` 是 `IUwbAdapter.Stub`（[`UwbServiceImpl.java:67`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L67)）。**没有 FLOW-04 的 `ServiceManager` + `publishBinderService`，UWB 无法被 App 看见。**
- **HAL 调用**：[`IUwb.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwb.aidl#L28) 的 `getChips()/getChip()` 与 [`IUwbChip.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbChip.aidl#L28) 的 `sendUciMessage(byte[])` 均为 `@VintfStability` AIDL。**HAL 只用 6 个方法，UCI 语义全在字节流里**——Binder 大块数据传递（`byte[]` 走 ashmem 阈值）会直接影响 UCI 吞吐。**回调反向调用**用 **`oneway`** 的 `IUwbClientCallback`（[`IUwbClientCallback.aidl:25`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbClientCallback.aidl#L25)，`onUciMessage`/`onHalEvent` 见 [`IUwbClientCallback.aidl:26-28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbClientCallback.aidl#L26-L28)）；`UwbEvent` 只有 4 值 `OPEN_CPLT`/`CLOSE_CPLT`/`POST_INIT_CPLT`/`ERROR`（[`UwbEvent.aidl:26`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/UwbEvent.aidl#L26)）。**`oneway` 是刻意的**：UCI 通知频繁，同步 Binder 会拖死 HAL 线程。

**衔接处的取舍**：把 UCI 语义放 Java/Rust、HAL 只做字节流，好处是 UCI 规范升级不必改 HAL（改 `FiraEncoder` 即可）；代价是 HAL 无法做语义级优化或校验，且**排查时必须同时看 Java TLV 与 UCI 原始帧**（这正是 `set-log-mode` 存在的原因）。

### 6.2 下游 `H-CONN-TO-SMARTHOME`（终止于智能家居，不在本树）

实际交付的能力（对应第 9 问）：① **稳定距离测量**（TWR，[`UwbTwoWayMeasurement.java:22`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L22)）支撑「离门 2 米内才唤醒」；② **稳定角度测量 + 置信度**（AoA + FOM，[`UwbTwoWayMeasurement.java:27-34`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L27-L34)）支撑「朝向门锁」；③ **指向判定去抖**（`isPointedTarget`，[`UwbAdvertiseManager.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L49)）支撑「不要路过就开」；④ **测量帧捎带应用数据**（[`UwbSessionManager.java:884-894`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L884-L894)）支撑「测距帧同时传开锁令牌」，免去额外 BLE 连接；⑤ **OEM 否决钩子**（`onCheckPointedTarget`，[`UwbSessionManager.java:869`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L869)）允许加严；⑥ **会话优先级**（`calculateSessionPriority`，[`UwbSessionManager.java:2382`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2382)）保证门锁场景不被后台测距挤掉。

**闭源边界与链路陷阱（必须标注）**：

- **Matter 协议栈、智能家居 App、门锁固件全部不在本树**。本流程能证明的只到「Android 侧把测距数据与指向判定交出去了」为止。**`androidx_backend` 是可选兼容层**（`UwbService.java:31`），自身是 `:remote` 进程的 Service（`AndroidManifest.xml` 的 `android:process=":remote"`），持 `UWB_PRIVILEGED` + `UWB_RANGING` 权限，把 `androidx.core.uwb` 的 `RangingController`/`RangingControlee`（[`RangingController.java:53`](../../../../../AOSP/aosp/packages/modules/Uwb/androidx_backend/src/androidx/core/uwb/backend/impl/internal/RangingController.java#L53)、[`RangingControlee.java:33`](../../../../../AOSP/aosp/packages/modules/Uwb/androidx_backend/src/androidx/core/uwb/backend/impl/internal/RangingControlee.java#L33)，均继承 [`RangingDevice.java:58`](../../../../../AOSP/aosp/packages/modules/Uwb/androidx_backend/src/androidx/core/uwb/backend/impl/internal/RangingDevice.java#L58)）翻译成系统 `UwbManager` 调用。**若智能家居 App 用 androidx API，链路多一跳**：App → `androidx.core.uwb` → `androidx_backend`（:remote）→ `UwbManager` → UWB 服务。**`dumpsys uwb` 看不到 App 包名时，要想到这一跳。**
- **`PacsControllerSession` 未接通**（[`ProfileManager.java:357`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L357) 只建 controlee），故「手机主动开锁」在当前树走非 profile 的裸 FiRa OWR_AOA 路径。

### 6.3 与兄弟文档的关系

| 文档 | 关系 |
| --- | --- |
| `11-ble-connectivity.md`（CONN-BLE） | **互补且可选**。OOB 发现可用 BLE：`openRangingSession` 注释明确 FiRa profile 会话会触发 "OOB discovery using service UUID"、"OOB connection establishment"，并要求 `BLUETOOTH_ADVERTISE/SCAN/CONNECT` 权限（[`UwbManager.java:616-624`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L616-L624)）。实现侧是 `service/java/.../discovery/ble/`（6 个 .java）。 |
| `12-thread-openthread.md`（CONN-THREAD） | **无直接依赖**。UWB 与 Thread 是并列技术，代码无交叉引用。Matter 同时用两者（Thread 做控制通道、UWB 做近距触发），但那是 Matter 层的事。 |

**一个容易说错的点**：`UwbManager` 注释说 OOB 用 BLE，但**不是所有会话都必须**。`UwbServiceCore.openRanging` 对裸 FiRa 参数（`FiraParams.isCorrectProtocol(params)` 为真）直接 `initSession`，完全没碰 BLE（[`UwbServiceCore.java:658-677`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L658-L677)）；只有 UUID bundle 走 `ProfileManager.activateProfile` 时才进 `PacsControleeSession` 的 discovery 状态机（[`PacsControleeSession.java:228`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControleeSession.java#L228)）。**「UWB 一定要配 BLE」是常见误解，代码不支持这个说法。**

---

### 6.4 关键数字与闭源边界备忘

- 模块 .java **450** 个；cpp/rs **14** 个；`service/java` 独占 **378**，`framework/java` **16**，`androidx_backend` **33**（实测 `find`/`wc` 统计）。最大文件 `UwbSessionManager.java` **3206 行**。
- APEX 名 `com.android.uwb`（[`packages/modules/Uwb/apex/Android.bp:43`](../../../../../AOSP/aosp/packages/modules/Uwb/apex/Android.bp#L43)）；唯一打包 JNI 为 `libuwb_uci_jni_rust`（[`packages/modules/Uwb/apex/Android.bp:29`](../../../../../AOSP/aosp/packages/modules/Uwb/apex/Android.bp#L29)）。`UwbService` 本体仅 **61 行**；会话状态 **5** 种（[`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java:54`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java#L54)）；测量类型 **3** 种（[`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java:175`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java#L175)）。
- 优先级 **5** 档 80/70/60/50/40（[`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:2234`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2234)）；看门狗 **10000 ms**（[`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java:117`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L117)）。
- UWB statsd 原子仅 **1** 个且只有功耗维度（[`frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto:28`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto#L28)）。

**闭源/缺失边界汇总**（不编造，明确标注）：

1. UWB 厂商 HAL 实现（`IUwbChip` 服务端）**不在本树**。
2. `libuwb_uci_jni_rust` 的 Rust 实现（`service/uci/jni/src/` 7 个 .rs）只确认存在与清单，**未逐行追踪**其 UCI 组帧逻辑。
3. Matter 协议栈、智能家居 App、门锁固件**不在本树**。
4. `indev_uwb_adaptation` 依赖的 `libuwb_core`、`libuwb_uci_packets` 等 Rust 库**不在本模块内**，构建文件已注释，现存性未验证。
5. OEM 扩展回调（`IUwbOemExtensionCallback`）的**实现方**（厂商 APK）不在本树，本树只有 framework 侧 AIDL 与调用点。
6. AoA 角度解算、ToF 飞行时间计算、DL-TDoA 定位解算**均在 UWBS 固件内完成**，Android 侧只做单位换算与 FOM 透传。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `UwbManager` | [`packages/modules/Uwb/framework/java/android/uwb/UwbManager.java:66`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L66) | Framework 层唯一公开入口类 |
| `openRangingSession` | [`packages/modules/Uwb/framework/java/android/uwb/UwbManager.java:651`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/UwbManager.java#L651) | App 开启测距会话的公共 API |
| `RangingManager` | [`packages/modules/Uwb/framework/java/android/uwb/RangingManager.java:35`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingManager.java#L35) | 继承 `IUwbRangingCallbacks.Stub`，App 侧回调接收端 |
| `openSession` | [`packages/modules/Uwb/framework/java/android/uwb/RangingManager.java:61`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingManager.java#L61) | 分配 SessionHandle 并建 RangingSession |
| `RangingSession` | [`packages/modules/Uwb/framework/java/android/uwb/RangingSession.java:55`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingSession.java#L55) | 开发者持有的会话对象 |
| `start` | [`packages/modules/Uwb/framework/java/android/uwb/RangingSession.java:526`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingSession.java#L526) | 要求 IDLE 状态，否则抛异常 |
| `RangingMeasurement` | [`packages/modules/Uwb/framework/java/android/uwb/RangingMeasurement.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/framework/java/android/uwb/RangingMeasurement.java#L41) | App 可见单条测量 |
| `UwbService` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java:29`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java#L29) | SystemService 壳，仅 61 行 |
| `publishBinderService` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java:42`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbService.java#L42) | 把 IUwbAdapter 发布给 Binder |
| `UwbServiceImpl` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java:67`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L67) | `IUwbAdapter.Stub` 实现，权限边界 |
| `dump` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java:145`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L145) | dumpsys 入口，串起六大块 |
| `openRanging` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java:292`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceImpl.java#L292) | Binder 层 open，先校验权限与 chipId |
| `UwbServiceCore` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java:99`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L99) | **真正生效的**服务核心（适配器/电源/分派） |
| `openRanging`（协议分派） | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java:637`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L637) | FiRa/CCC/Aliro/Radar/Profile 分派点 |
| `UwbClientHwState` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java:216`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L216) | 每客户端 HW 使能意愿，多 App 仲裁 |
| `shouldHwBeEnabled` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java:260`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbServiceCore.java#L260) | 汇总决定硬件是否上电 |
| `UwbServiceCore`（indev，**未编译**） | [`packages/modules/Uwb/indev_uwb_adaptation/java/com/android/server/uwb/indev/UwbServiceCore.java:34`](../../../../../AOSP/aosp/packages/modules/Uwb/indev_uwb_adaptation/java/com/android/server/uwb/indev/UwbServiceCore.java#L34) | 标注 "placeholder"，无参构造，不参与构建 |
| `loadLibrary`（uwb_adaptation_jni） | [`packages/modules/Uwb/indev_uwb_adaptation/java/com/android/server/uwb/indev/UwbServiceCore.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/indev_uwb_adaptation/java/com/android/server/uwb/indev/UwbServiceCore.java#L41) | 依赖一个不在 APEX 内的 JNI 库 |
| `UwbSessionManager` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:140`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L140) | 会话编排核心，3206 行 |
| `initSession` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:570`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L570) | 四道准入闸门 |
| `startRanging` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:718`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L718) | 按会话状态三路分支 |
| `stopRangingInternal` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:766`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L766) | 幂等 stop，带系统策略标志 |
| `onRangeDataNotificationReceived` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:273`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L273) | 测量上报总入口 |
| `processRangeData` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:839`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L839) | OWR_AoA 旁路：指向判定 + payload 投递 |
| `handleOpenRanging` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:1583`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1583) | open 两步握手 + WaitObj 阻塞 |
| `handleStartRanging` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:1653`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1653) | start 前可能补一次配置 |
| `tryMakeSpaceForFiraSession` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:662`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L662) | FiRa 超限时抢占低优先级会话 |
| `calculateSessionPriority` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:2382`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2382) | 优先级 80/70/60/50/40 的来源 |
| `UwbSession` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:2224`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L2224) | 单会话上下文，含 DeathRecipient |
| `EventTask` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java:1490`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionManager.java#L1490) | 绑定 UwbService 线程的 Handler |
| `UwbSessionNotificationManager` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java:61`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L61) | 测量转 report + 权限一次性校验 |
| `onRangingResult` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java:69`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L69) | 主上报路径 |
| `getRangingReport` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java:584`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbSessionNotificationManager.java#L584) | 三种测量类型转换分派 |
| `UwbConfigurationManager` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java:34`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L34) | TLV 编解码调度者 |
| `setAppConfigurations` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java:48`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbConfigurationManager.java#L48) | 参数下发的实际执行处 |
| `TlvEncoder` | [`packages/modules/Uwb/service/java/com/android/server/uwb/params/TlvEncoder.java:32`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/TlvEncoder.java#L32) | 协议 → encoder 工厂 |
| `FiraEncoder` | [`packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java:41`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L41) | FiRa TLV 编码器 |
| `getTlvBuffer` | [`packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L49) | open/reconfigure 参数分派 |
| `getTlvBufferFromFiraOpenSessionParams` | [`packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java:72`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/params/FiraEncoder.java#L72) | **测距参数 TLV 的完整清单** |
| `UwbUciConstants` | [`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java:28`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbUciConstants.java#L28) | UCI 常量总表 |
| `RANGING_DEVICE_TYPE_CONTROLEE` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:144`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L144) | Controlee = 0 |
| `RANGING_DEVICE_TYPE_CONTROLLER` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:146`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L146) | Controller = 1 |
| `RANGING_DEVICE_ROLE_RESPONDER` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:163`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L163) | Responder = 0 |
| `RANGING_DEVICE_ROLE_INITIATOR` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:165`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L165) | Initiator = 1 |
| `RANGING_ROUND_USAGE_DS_TWR_DEFERRED_MODE` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:198`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L198) | 双边双向 ToF |
| `RANGING_ROUND_USAGE_OWR_AOA_MEASUREMENT` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:210`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L210) | 单向测距 + AoA（智能家居场景） |
| `SLOTS_PER_RR` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java:452`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraParams.java#L452) | UCI 默认 25 slot/round |
| `FiraOpenSessionParams` | [`packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java:44`](../../../../../AOSP/aosp/packages/modules/Uwb/service/support_lib/src/com/google/uwb/support/fira/FiraOpenSessionParams.java#L44) | 测距参数载体（60+ bundle key） |
| `UwbRangingData` | [`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbRangingData.java:20`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbRangingData.java#L20) | 一次 RANGE_DATA_NTF 的原始载荷 |
| `UwbTwoWayMeasurement` | [`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java:22`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbTwoWayMeasurement.java#L22) | TWR 测量（距离必填，AoA 可选） |
| `UwbDlTDoAMeasurement` | [`packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbDlTDoAMeasurement.java:23`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/data/UwbDlTDoAMeasurement.java#L23) | DL-TDoA（全套原始时间戳） |
| `UwbControlee` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java:33`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbControlee.java#L33) | Controller 侧对端测量后处理器 |
| `UwbAdvertiseManager` | [`packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java:31`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L31) | 指向目标管理与判定 |
| `isPointedTarget` | [`packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java:49`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/advertisement/UwbAdvertiseManager.java#L49) | 角度方差 + 时间窗双重判定 |
| `ProfileManager` | [`packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java:53`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L53) | PACS profile 会话管理 |
| `activateProfile` | [`packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java:345`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/ProfileManager.java#L345) | **只实例化 controlee**，controller 未接通 |
| `PacsControllerSession` | [`packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControllerSession.java:56`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/PacsControllerSession.java#L56) | Controller 侧 profile（已实现未引用） |
| `RangingSessionController` | [`packages/modules/Uwb/service/java/com/android/server/uwb/pm/RangingSessionController.java:48`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/pm/RangingSessionController.java#L48) | profile 状态机基类 |
| `UwbInjector` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java:122`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L122) | 依赖注入与 UwbService 线程创建 |
| `getUwbServiceCore` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java:220`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbInjector.java#L220) | 返回 service 版 UwbServiceCore，证明 indev 未被用 |
| `UwbMetrics` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java:46`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L46) | stats 打点实现 |
| `UwbMetrics.dump` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java:767`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbMetrics.java#L767) | dumpsys 第 2 段来源 |
| `UwbShellCommand` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java:140`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L140) | shell 调试入口 |
| `onCommand` | [`packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java:1174`](../../../../../AOSP/aosp/packages/modules/Uwb/service/java/com/android/server/uwb/UwbShellCommand.java#L1174) | 20+ 条调试命令的分派 |
| `IUwb` | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwb.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwb.aidl#L28) | HAL 入口：仅 getChips/getChip |
| `IUwbChip` | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbChip.aidl:28`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbChip.aidl#L28) | HAL 芯片接口：6 方法，UCI 走裸字节 |
| `IUwbClientCallback` | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbClientCallback.aidl:25`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/IUwbClientCallback.aidl#L25) | oneway 回调，避免拖死 HAL 线程 |
| `UwbEvent` | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/UwbEvent.aidl:26`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/UwbEvent.aidl#L26) | HAL 事件仅 4 种 |
| `ANDROID`（GID 0xC） | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorGids.aidl:35`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorGids.aidl#L35) | Android 厂商扩展 GID |
| `UwbVendorSessionInitSessionType` | [`hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorSessionInitSessionType.aidl:29`](../../../../../AOSP/aosp/hardware/interfaces/uwb/aidl/android/hardware/uwb/fira_android/UwbVendorSessionInitSessionType.aidl#L29) | 仅加 CCC/RADAR 两种 session type |
| `UwbActivityInfo` | [`frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto:34`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/atoms/uwb/uwb_extension_atoms.proto#L34) | 唯一的 UWB statsd 原子（10188） |
| `UwbService`（androidx） | [`packages/modules/Uwb/androidx_backend/src/androidx/core/uwb/backend/impl/UwbService.java:31`](../../../../../AOSP/aosp/packages/modules/Uwb/androidx_backend/src/androidx/core/uwb/backend/impl/UwbService.java#L31) | androidx 兼容层的 :remote 进程 Service |

---
