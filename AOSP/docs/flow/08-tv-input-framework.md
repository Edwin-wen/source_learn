---
doc_id: TIF-01
title: TV 输入源管理：TIF 从 TvInputService 扫描到 Session 播放
owner: tv-tif
status: done
confidence: high
scope_in:
  - "TvInputManagerService 的启动门控、初始化与 boot phase 分阶段动作"
  - "输入源列表来源：PackageManager 扫描 TvInputService + 硬件 TIS 的 ServiceCallback 回填"
  - "createSession 全流程：Binder 入口、InputChannel pair、SessionState 构造、失败回滚"
  - "TvInputInfo 元数据填充（type / tunerCount / HDMI port / parentId）与 updateTvInputInfo 更新路径"
  - "Session 生命周期状态机：create → setSurface → tune → video available → release"
  - "TvInputCallback / SessionCallback 两套跨进程回调与 binder death 监听"
  - "TvProvider 数据模型（6 张表）、EPG 写入/查询、watch log 归并、EPG 清理"
  - "多用户隔离：mCurrentUserId / mRunningProfiles / UserState / resolveCallingUserId"
  - "输入源权限模型：BIND_TV_INPUT / TV_INPUT_HARDWARE / TUNER_RESOURCE_ACCESS 的分层"
  - "TvInputHardwareManager 与 TIF 的接口边界（仅边界，细节归 TIF-03）"
scope_out:
  - "Tuner 硬件仲裁、优先级模型、Frontend/Demux/LNB 分配（TIF-02）"
  - "TvView 渲染链路、av/services/tuner、HAL 实现、EDID/HDCP 协商（TIF-03）"
  - "TvInteractiveAppManagerService / TvAdManager / TvRecordingClient 的完整链路"

entry_anchor: "TvInputManagerService @ frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:131"
exit_anchor:  "TvInputManagerService.BinderService.setSurface @ frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1726"

handoff:
  - peer: FLOW-03
    direction: in
    anchor_id: "H-FLOW03-TO-TIF"
    from: "TV App 的 Activity 完成 launch（onWindowsDrawn），TvView 已 attach 到窗口树并拿到 Surface"
    to:   "TvView.tune 调用 TvInputManager.createSession，Binder 进入 TvInputManagerService.BinderService.createSession，构造 SessionState 并向 TvInputService 申请会话"
  - peer: TIF-02
    direction: out
    anchor_id: "H-TIF-TO-TUNER"
    from: "Session 需要 Tuner 硬件资源时，由 Vendor TIS 侧发起：acquireTvInputHardware 用 ResourceClientProfile 做优先级比较，Tuner API 走 requestFrontend"
    to:   "TunerResourceManager.requestFrontend 请求 Frontend 句柄，优先级/抢占由 TunerResourceManagerService 裁决"
  - peer: TIF-03
    direction: out
    anchor_id: "H-TIF-TO-PLAYBACK"
    from: "Session 建立且 TvView 把 Surface 经 setSurface 下发（isVisible 状态随之更新，statsd 记 SURFACE_ATTACHED）"
    to:   "TvInputService.Session.onSetSurface 收到 Surface，TvView 侧开始渲染 Tuner/HDMI 输出"

open_questions:
  - "setSurface 里 `boolean isVisible = (surface == null)`（TvInputManagerService.java:1745）与 TunedInfo.isVisible 的文档语义（TunedInfo.java:154-159，宣称 surface 非 null 即可见）方向相反。静态阅读判断这是 AOSP 侧的既存不一致（会导致 TunedInfo 报告的可视性与实际相反），但未在设备上跑 CTS 验证，也未追该字段的消费方（TV Settings / TvSystemUI 不在本文范围）是否自行取反。"
  - "buildTvInputListLocked 里的 inputNumber 计数无效：tisInputCount 以 inputId 为 key（TvInputManagerService.java:402-405），而 inputId 本身已唯一，故每个 input 的 inputNumber 恒为 1。注释声称用于让 inputNumber 稳定，疑似设计残留；未追 statsd 侧 TifTuneStateChanged.input_id 字段对多 tuner 输入的统计口径。"
  - "HDCP 协商在本树 framework 的 tv/ 目录下没有任何实现（对 frameworks/base/services/core/java/com/android/server/tv/ 与 hdmi/ 全量大小写不敏感检索均零命中）。TIF 侧只能看到 CAS 的输出保护不足被降级成 VIDEO_UNAVAILABLE_REASON_CAS_INSUFFICIENT_OUTPUT_PROTECTION（TvInputManager.java:278）。真正的 HDCP 在 DRM HAL（hardware/interfaces/drm/aidl/.../HdcpLevel.aidl）与 SurfaceFlinger 的 hdcp_level_hal flag，属 TIF-03 边界，本文不下结论。"
  - "TvInputManagerService 只提供 dumpsys（TvInputManagerService.java:2940），本树未见对应的 `cmd tv_input` shell 命令实现（frameworks/base/cmds/ 下无 TV 相关 command），因此运行时注入/查询只能靠 dumpsys + logcat。"
  - "EPG 写入侧只追到 TvProvider 的 insert/bulkInsert 与权限判定，未逐一核对 in-tree 的 Vendor TIS 样例（packages/apps/TV/tuner/sampletunertvinput）实际往 channels/programs 写了哪些列；该样例偏 tuner 播放，EPG 写入路径未展开。"
  - "所有结论均来自静态阅读 android-14.0.0_r75 源码，未编译、未烧录、未在 ATV 设备上验证运行时行为。"
---

## 1. 一句话总览

`TvInputManagerService` 是 TIF 的中枢：它在 `SystemServer` 里由 `FEATURE_LIVE_TV || FEATURE_LEANBACK` 门控启动（[`SystemServer.java:2542-2548`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2542-L2548)），构造时先建好 `TvInputHardwareManager` 与一根跑在 `IoThread` 上的 `MessageHandler`（[`TvInputManagerService.java:191-193`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L191-L193)），到 `PHASE_THIRD_PARTY_APPS_CAN_START` 才用 `PackageManager.queryIntentServicesAsUser` 扫出所有声明了 `android.media.tv.TvInputService` 的 Service，把每个 Service 的 `android.media.tv.input` meta-data 解析成 `TvInputInfo`，按 userId 存进 `UserState.inputMap`（[`TvInputManagerService.java:349-395`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L349-L395)）——**输入源列表来自 PackageManager 扫描，不来自 TvProvider**；TvProvider 只管频道/节目/录制/观看记录这些内容数据（[`TvProvider.java:88`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L88)）。播放侧 `TvView.tune` 经 `TvInputManager.createSession` 跨 Binder 进 `BinderService.createSession`，服务端造一个 `Binder` token + `SessionState`，开一对 `InputChannel`，把一端交给 TIS 进程的 `TvInputService.Session`，TIS 在其主线程回调 `SessionCallback.onSessionCreated` 把 `ITvInputSession` 传回，服务端 `linkToDeath` 后把 token + 另一端 channel 回传给客户端，客户端 `TvInputManager` 包成 `Session` 对象交给 `TvView`，随后 `setSurface` / `tune` / `release` 都是拿着这个 token 直接转发给 TIS 的 `ITvInputSession`——**服务端只做鉴权、状态记账与回调分发，不做码流处理**。

## 2. 时序图

`createSession` 全流程（含失败回滚分支）。注意两点：`ITvInputService.createSession` 是 `oneway`（[`ITvInputService.aidl:33`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputService.aidl#L33)），所以服务端不会阻塞等 TIS；`ITvInputClient.onSessionCreated` 才是真正的"创建完成"信号。

![08-tv-input-framework 流程图 1](./images/08-tv-input-framework-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant APP as TvView<br/>(TV App 主线程)
    participant TIM as TvInputManager<br/>(App 进程)
    participant SVC as BinderService<br/>(system_server)
    participant SS as ServiceState<br/>+ SessionState
    participant TIS as TvInputService<br/>ServiceStub
    participant SES as TvInputService.Session<br/>(TIS 进程主线程)
    participant WRAP as ITvInputSessionWrapper
    participant CB as SessionCallback<br/>(system_server)
    participant CLI as ITvInputClient.Stub<br/>(App 进程)

    Note over APP,TIM: ① 客户端发起
    APP->>TIM: tune(inputId, channelUri, params)<br/>TvView.java:352
    TIM->>TIM: 无同 inputId 的 callback → resetInternal()<br/>TvView.java:405 释放旧 Session
    TIM->>TIM: createSession(inputId, attributionSource, cb, handler)<br/>TvInputManager.java:2491
    TIM->>TIM: createSessionInternal: seq = mNextSeq++<br/>mSessionCallbackRecordMap.put(seq, record) :2578

    Note over TIM,SVC: ② 跨进程进入 system_server
    TIM->>SVC: ITvInputManager.createSession(client, inputId,<br/>attr, isRecording, seq, userId) :2583 / AIDL:68
    SVC->>SVC: resolveCallingUserId :758 → handleIncomingUser
    SVC->>SVC: uniqueSessionId = UUID.randomUUID() :1594
    SVC->>SVC: 用户校验：非当前用户且非 running profile<br/>且非录制 → 直接回 null token :1597-1603
    SVC->>SS: 查 inputState = userState.inputMap.get(inputId)<br/>查不到 → 回 null token :1605-1610
    SVC->>SS: serviceState = serviceStateMap.get(component)<br/>缺则新建（getApplicationInfoAsUserCached 取 uid）:1613-1619
    SVC->>SVC: serviceState.reconnecting ? → 回 null token :1621-1623

    Note over SS: ③ 记账（全部在 mLock 内）
    SVC->>SS: sessionToken = new Binder() :1627
    SVC->>SS: new SessionState(token, inputId, component,<br/>isRecording, client, seq, callingUid/Pid,<br/>userId, sessionId, attributionSource) :1628
    SVC->>SS: userState.sessionStateMap.put(token, state) :1633
    SVC->>SS: mSessionIdToSessionStateMap.put(sessionId, state) :1636
    SVC->>SS: serviceState.sessionTokens.add(token) :1639

    alt service 已连接
        SVC->>SS: createSessionInternalLocked(service, token, userId) :828
        SS->>SS: InputChannel.openInputChannelPair(token.toString()) :836
        SS->>CB: new SessionCallback(sessionState, channels) :839
        SS->>TIS: service.createSession(channels[1], callback,<br/>inputId, sessionId, attr) :843-846 （oneway）
        SS->>SS: channels[1].dispose() :857
    else service 未连接
        SVC->>SS: updateServiceConnectionLocked(component, userId) :1647
        SS->>TIS: bindService → onServiceConnected :3588<br/>（绑定成功后不自动重放 createSession，见 §3.2）
    end
    SVC->>SVC: logTuneStateChanged(CREATED) :1649

    Note over TIS,SES: ④ TIS 侧建会话
    TIS->>TIS: ServiceStub.handleMessage(DO_CREATE_SESSION) :2910
    TIS->>SES: onCreateSession(inputId, sessionId, attr) :2918 / :351
    alt sessionImpl == null
        TIS->>CB: cb.onSessionCreated(null, null) :2920-2926
    else 正常
        TIS->>WRAP: new ITvInputSessionWrapper(this, sessionImpl, channel)<br/>（HandlerCaller，asyncHandler）:43
        TIS->>CB: cb.onSessionCreated(stub, hardwareSessionToken) :2950
    end

    Note over CB,CLI: ⑤ 回传 token 与 channel
    CB->>CB: 持 mLock：mSessionState.session = session<br/>hardwareSessionToken 记下 :3802-3803
    CB->>CB: addSessionTokenToClientStateLocked(session) :3820
    CB->>CB: session.asBinder().linkToDeath(mSessionState) :3822
    CB->>CB: clientToken.linkToDeath(clientState)（首次）:3834
    alt 成功
        CB->>CLI: sendSessionTokenToClientLocked(client, inputId,<br/>sessionToken, channels[0], seq) :3807
    else session==null 或 linkToDeath 抛 RemoteException
        CB->>CB: removeSessionStateLocked(token, userId) :3810
        CB->>CLI: onSessionCreated(inputId, null, null, seq) :3812 （失败信号）
    end
    CB->>CB: mChannels[0].dispose() :3815

    Note over CLI,APP: ⑥ 客户端组装 Session
    CLI->>CLI: record = mSessionCallbackRecordMap.get(seq) :1678
    CLI->>CLI: session = new Session(token, channel, service,<br/>userId, seq, map) :1685
    CLI->>APP: record.postSessionCreated(session) →<br/>handler.post → MySessionCallback.onSessionCreated :1377
    APP->>SES: setSessionSurface(mSurface) :1421 →<br/>Session.setSurface :3070 → BinderService.setSurface :1726
    APP->>SES: mSession.tune(channelUri, params) :1423 →<br/>BinderService.tune :1829
    APP->>APP: 若 TvView 是 main 且持 CHANGE_HDMI_CEC_ACTIVE_SOURCE<br/>→ mSession.setMain() :1408-1412
```

</details>

## 3. 分阶段详解

### 3.1 启动与初始化：谁把 input 列表填出来

**门控**。`SystemServer` 里四段 TV 服务各用不同 feature：`StartTvInteractiveAppManager` 与 `StartTvInputManager` 共用 `FEATURE_LIVE_TV || FEATURE_LEANBACK`（[`SystemServer.java:2535-2548`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2535-L2548)），`StartTunerResourceManager` 用更严的 `FEATURE_TUNER`（`:2550-2553`），`StartHdmiControlService` 用 `FEATURE_HDMI_CEC`（`:2529-2533`）。因此**TV 手机（有 CEC 无 live_tv）会启 HDMI 控制却不启 TIF**；ATV 镜像（`sdk_atv_x86`/`aosp_tv_arm64`）三者齐备。TIF 与 TunerRM 门控不同源，"TIF 在而 TunerRM 不在"时 `getClientPriority` 的 `trm` 为 null 会 NPE（[`TvInputManagerService.java:2854-2856`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2854-L2856)），实际镜像不会踩到。

**构造**（[`TvInputManagerService.java:187-204`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L187-L204)）。三件事值得记：

1. `mMessageHandler` 绑定的是 `IoThread.get().getLooper()`（`:191-192`），不是 main looper。所有 DB 写（watch log）和 10 秒延迟的硬件 TIS 重绑都在 IO 线程，避免阻塞 system_server 主线程。
2. `mTvInputHardwareManager` 在构造里就 `new` 出来（`:193`），其构造函数会立刻 `mHal.init()`（[`TvInputHardwareManager.java:138-143`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L138-L143)），也就是 **TIF 还没 publish Binder 时 HAL 就已经开着了**。
3. 构造末尾 `getOrCreateUserStateLocked(mCurrentUserId)`（`:199-201`）为 `USER_SYSTEM` 预建 `UserState`，`mCurrentUserId` 初值是 `UserHandle.USER_SYSTEM`（`:159`）。

**publish**。`onStart`（`:207`）只有一行 `publishBinderService(Context.TV_INPUT_SERVICE, new BinderService())`（`:208`），服务名 `"tv_input"`（[`Context.java:5848`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/Context.java#L5848)）。客户端侧由 `SystemServiceRegistry` 注册的 `CachedServiceFetcher` 拿到后构 `new TvInputManager(service, ctx.getUserId())`（[`SystemServiceRegistry.java:995-1001`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/SystemServiceRegistry.java#L995-L1001)）。

**分阶段**。`onBootPhase`（`:212-222`）只有两个分支加一个无条件转发：

| phase | 动作 | 位置 |
| --- | --- | --- |
| `PHASE_SYSTEM_SERVICES_READY` | `registerBroadcastReceivers()` | `:213-214` |
| `PHASE_THIRD_PARTY_APPS_CAN_START` | `buildTvInputListLocked` + `buildTvContentRatingSystemListLocked` | `:215-219` |
| 任意 phase | `mTvInputHardwareManager.onBootPhase(phase)` | `:221` |

**为什么必须等到 `THIRD_PARTY_APPS_CAN_START` 才扫**：`buildTvInputListLocked` 要 `TvInputInfo.Builder.build()`，而 build 会 `si.loadXmlMetaData` 去读 TIS 包里的 XML 资源（[`TvInputInfo.java:995-1000`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L995-L1000)）。太早扫，第三方 APK 的资源还没挂载，meta-data 读不出来会抛 `IllegalStateException`。

**扫描本身**（`buildTvInputListLocked`，`:349`）：

1. `userState.packageSet.clear()`（`:351`）。
2. `pm.queryIntentServicesAsUser(new Intent(TvInputService.SERVICE_INTERFACE), GET_SERVICES|GET_META_DATA, userId)`（`:355-358`）。`SERVICE_INTERFACE` 是 `"android.media.tv.TvInputService"`（[`TvInputService.java:101`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L101)）。
3. 逐个校验 `si.permission` 必须等于 `BIND_TV_INPUT`，否则跳过并打 warning（`:362-367`）——这是**第一道准入闸**，声明了 intent-filter 但没给自己加权限的 Service 直接出局。
4. `hasHardwarePermission(pm, component)`（`:344-348`，判 `TV_INPUT_HARDWARE`）分流：
   - **有硬件权限**：不在这里造 `TvInputInfo`，而是确保 `ServiceState` 存在并 `updateServiceConnectionLocked`（`:369-378`），等 TIS 通过 `ServiceCallback.addHardwareInput` 反向把 input 报上来（见 §3.3）。这样做的原因是硬件 input 的 id 与 HDMI 端口/CEC 逻辑地址绑定，只有 TIS 自己知道。
   - **无硬件权限**：`new TvInputInfo.Builder(mContext, ri).build()`（`:380-382`），异常则跳过该条（`:383-385`）。这是普通（网络/虚拟）TIS 的路径。
5. `Collections.sort(inputList, comparing(TvInputInfo::getId))`（`:393`）——按 inputId 字典序，让下标稳定。
6. 遍历建 `inputMap`，同时用 `tisInputCount` 计 `inputNumber`（`:396-412`）。
7. 差集比对：新出现的 → `notifyInputAddedLocked`（`:415-417`）；`updatedPackages != null` 且属于该包 → `updateServiceConnectionLocked` + `notifyInputUpdatedLocked`（`:418-429`）；消失的 → 先 `abortPendingCreateSessionRequestsLocked` 再把等着的会话判失败，然后 `notifyInputRemovedLocked`（`:432-441`）。
8. `userState.inputMap = inputMap` 整体替换（`:443-444`）。

**动态刷新**靠 `registerBroadcastReceivers`（`:251`）：一个 `PackageMonitor` 覆盖 `onPackageUpdateFinished` / `onPackagesAvailable` / `onPackagesUnavailable` / `onSomePackagesChanged`（`:252-306`），全部收敛到内部 `buildTvInputList(packages)`，且先判 `mCurrentUserId == userId || mRunningProfiles.contains(userId)`（`:255-259`）——**只重建当前用户和运行中 profile 的列表**。另一路是 `Intent.ACTION_USER_SWITCHED/REMOVED/STARTED/STOPPED` 广播（`:308-338`），转给 `switchUser` / `removeUser` / `startUser` / `stopUser`。

**结论（问题 1）**：input 列表来自 **PackageManager 对 `android.media.tv.TvInputService` 的 intent 扫描**；TvProvider 完全不参与 input 注册，它只存内容（channel/program/…）。

### 3.2 createSession：入口、参数、SessionState、回滚

**谁调用**。唯一生产路径是 `TvView.tune(inputId, channelUri, params)`（[`TvView.java:352`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L352)）→ `mTvInputManager.createSession(...)`（[`TvView.java:384`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L384)）；另一处是 `timeShiftPlay` 的同一模式（[`TvView.java:587`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L587)）。录制侧走 `TvRecordingClient` → `createRecordingSession`（[`TvRecordingClient.java:171`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvRecordingClient.java#L171)）。客户端 API `TvInputManager.createSession`（`:2491`）→ `createSessionInternal`（`:2573`）。

**参数**（[`ITvInputManager.aidl:68`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputManager.aidl#L68)）：`(ITvInputClient client, String inputId, AttributionSource tvAppAttributionSource, boolean isRecordingSession, int seq, int userId)`。

- `client`：App 进程的 `ITvInputClient.Stub`，服务端用它回传 token/channel 与后续所有 session 事件。
- `seq`：`mNextSeq++`（[`TvInputManager.java:2578`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2578)），客户端用 `SparseArray<SessionCallbackRecord>` 按 seq 找回调（`:2579-2584`）。**因为 `onSessionCreated` 是异步的，快速连续 tune 到不同 inputId 时只有最后那个 callback 会被认领**——`TvView.onSessionCreated` 里 `if (this != mSessionCallback)` 就丢弃（[`TvView.java:1381-1389`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1381-L1389)）。
- `tvAppAttributionSource`：一路透传到 TIS 的 `onCreateSession`（[`TvInputService.java:2918`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2918)），给 TIS 做归因。
- `userId`：客户端传自己进程的 userId（[`SystemServiceRegistry.java:1000`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/SystemServiceRegistry.java#L1000)），服务端用 `resolveCallingUserId`（`:758-761`）→ `ActivityManager.handleIncomingUser` 再校正。

**SessionState 里存什么**（[`TvInputManagerService.java:3399-3449`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3399-L3449)）：

| 字段 | 含义 |
| --- | --- |
| `inputId` | 申请的输入源 id |
| `sessionId` | `UUID.randomUUID()` 生成的隐私安全 id，用于 statsd（`:1594`、`:1587-1593` 的长注释解释了为什么不能用 userId/deviceId） |
| `componentName` | 目标 TIS 组件 |
| `isRecordingSession` | 录制会话标记，影响用户校验与 watch log |
| `client` | 客户端 `ITvInputClient` 引用 |
| `tvAppAttributionSource` | 归因源 |
| `seq` | 客户端序号，回传时原样带回 |
| `callingUid` / `callingPid` | **鉴权依据**，见 `getSessionStateLocked`（`:735-738`） |
| `userId` | 解析后的用户 |
| `sessionToken` | 服务端 `new Binder()` 造的不透明句柄，客户端之后所有操作都拿它 |
| `session` | `ITvInputSession`，**未创建时为 null** |
| `hardwareSessionToken` | 非 null 表示这是"挂在硬件 input 上的 session"（`:3441-3442`），后续 setSurface/setMain 要转发给硬件 session |
| `isCurrent` / `currentChannel` | 是否当前在播、播的哪个频道，供 `TunedInfo` |
| `isVisible` | 见 §4.3 的语义问题 |
| `isMainSession` | 是否 HDMI-CEC 的 main session（`:972`） |

`SessionState` 同时 `implements IBinder.DeathRecipient`（`:3399`），`binderDied` 里把 `session` 置 null 并 `clearSessionAndNotifyClientLocked`（`:3467-3473`）。

**回滚路径**（四类，都是"给客户端一个 null token"）：

1. **用户不合法**：`userId != mCurrentUserId && !mRunningProfiles.contains(userId) && !isRecordingSession` → `sendSessionTokenToClientLocked(client, inputId, null, null, seq)` 后 return（`:1597-1603`）。注意判定用的是**入参 `userId` 而不是 `resolvedUserId`**，这是原样保留的行为。
2. **inputId 不存在**：`inputState == null` → 同样的 null token + return（`:1606-1610`）。
3. **TIS 正在重连**：`serviceState.reconnecting` → null token + return（`:1621-1623`），避免把请求投给一个已经断掉的 service。
4. **TIS 侧拒建或抛 RemoteException**：`createSessionInternalLocked` 返回 false 时 `removeSessionStateLocked(sessionToken, resolvedUserId)`（`:1642-1645`）；内部 `catch (RemoteException)` 先发 null token 再 `created = false`（`:849-856`），并且无论成败都 `channels[1].dispose()`（`:857`）。

第 5 类异步回滚在 `SessionCallback.onSessionCreated`：`session != null && addSessionTokenToClientStateLocked(session)` 不成立（含 `linkToDeath` 抛 `RemoteException`，即 TIS 已死）时 `removeSessionStateLocked` + 发 null token（`:3806-3814`）。

**一个容易踩的坑**：`service` 为 null 时走 `updateServiceConnectionLocked`（`:1647`），`bindService` 成功后在 `onServiceConnected` 里**并不会重放这次 createSession**（`:3588-3660` 只做 `service` 赋值、注册 `ServiceCallback`、补发 pending 的 hardware/hdmi 通知）。也就是说这一轮 createSession 会一直挂着，直到：
- TIS 主动经 `ServiceCallback` 加硬件 input 触发 `buildTvInputListLocked`，或
- 该 input 被移除时 `abortPendingCreateSessionRequestsLocked` 统一判失败（`:803-827`，只挑 `sessionState.session == null` 的那些）。

`abortPendingCreateSessionRequestsLocked` 是 IMPORTANT：它遍历 `serviceState.sessionTokens`，筛 `session == null` 且 inputId 匹配的，逐个 `removeSessionStateLocked` + 发 null token，之后 `updateServiceConnectionLocked`（非硬件）或 `updateHardwareServiceConnectionDelayed`（硬件，10 秒延迟，`UPDATE_HARDWARE_TIS_BINDING_DELAY_IN_MILLIS` 定义在 `:138`）。

### 3.3 TvInputInfo：元数据怎么填、怎么更

**填充**在 `TvInputInfo.Builder.build()`（[`TvInputInfo.java:927-961`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L927-L961)），三分支决定 `id` 与 `type`：

| 分支 | 条件 | id 形态 | type |
| --- | --- | --- | --- |
| HDMI 逻辑设备 | `mHdmiDeviceInfo != null` | `<component>/HDMI<物理地址4位><devId2位>` | 强制 `TYPE_HDMI`（1007） |
| 硬件设备 | `mTvInputHardwareInfo != null` | `<component>/HW<deviceId>` | `sHardwareTypeToTvInputType` 映射，缺省 `TYPE_TUNER` |
| 普通服务 | 都 null | `<component>`（`flattenToShortString`） | `TYPE_TUNER`（0） |

**HDMI 端口 ID** 就在硬件分支里补：若 `mTvInputHardwareInfo.getType() == TV_INPUT_TYPE_HDMI`，则 `mHdmiDeviceInfo = HdmiDeviceInfo.hardwarePort(PATH_INVALID, mTvInputHardwareInfo.getHdmiPortId())`（[`TvInputInfo.java:948-951`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L948-L951)）。之后 `getHdmiDeviceInfo()` 只在 `mType == TYPE_HDMI` 时返回非 null（[`TvInputInfo.java:410-413`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L410-L413)），调用方（含 TIF 的 statsd `hdmiPort` 字段，[`TvInputManagerService.java:3076-3078`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3076-L3078)）依赖这个判断。

**XML meta-data 解析**在 `parseServiceMetadata`（[`TvInputInfo.java:995-1045`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L995-L1045)）：`si.loadXmlMetaData(pm, "android.media.tv.input")`（常量见 [`TvInputService.java:109`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L109)），根标签必须是 `<tv-input>`，然后从 `com.android.internal.R.styleable.TvInputService` 取四项：

- `setupActivity`（`:1020-1021`）
- `canRecord`，缺省 false（`:1022-1026`）
- `tunerCount`，**仅当 `inputType == TYPE_TUNER` 时读，缺省 1**（`:1027-1030`）
- `canPauseRecording`，缺省 false（`:1031-1035`）

**关于"channel 数"**：`TvInputInfo` **没有** channel 计数字段——它只有 `tunerCount`（`getTunerCount`，[`TvInputInfo.java:379-381`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L379-L381)），语义是"能同时收 N 个不同频道"，不是"有 N 个频道"。真正的频道数由 TvProvider 侧算：`channels` 表查询支持 `Channels._COUNT` 投影，映射成 `count(*) as _id`（[`TvProvider.java:122`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L122)、`:182`）。这是本节最容易记错的一点。

**更新**有两条入口：

1. **TIS 自己改**：`BinderService.updateTvInputInfo`（`:1219`）先做归属校验——`inputInfo.getServiceInfo().packageName` 必须等于调用包名，或调用方持 `WRITE_SECURE_SETTINGS`，否则抛 `IllegalArgumentException`（`:1220-1228`）。然后 `updateTvInputInfoLocked`（`:1079`）。
2. **硬件事件驱动**：`ServiceCallback.addHardwareInput`（`:3718`）/`addHdmiInput`（`:3737`）→ `mTvInputHardwareManager.addHardwareInput`/`addHdmiInput` → `addHardwareInputLocked`（`:3545`）写进 `serviceState.hardwareInputMap` 并**整体重建列表**；`removeHardwareInput`（`:3769`）对称。

`updateTvInputInfoLocked`（`:1079-1113`）的动作顺序：查不到 inputState 就报错 return（`:1084-1088`）→ 先算 `isCurrentCecTvInputInfoUpdate`（`:1089`，比 displayName 与 vendorId，`:1116-1140`）→ 覆盖 `inputState.info` 与 `uid`（`:1090-1091`）→ 若属硬件 TIS 则同步 `hardwareInputMap` 与 `mTvInputHardwareManager.updateInputInfo`（`:1092-1096`）→ 若是当前屏上 CEC 设备的名称/厂商变化则补一条 `DEVICE_INFO_UPDATED` 外部输入日志（`:1098-1102`）→ 广播 `onTvInputInfoUpdated` 给所有注册回调（`:1104-1112`）。

**输入源连接态**另走 `setStateLocked`（`:1142`），`INPUT_STATE_CONNECTED=0` / `CONNECTED_STANDBY=1` / `DISCONNECTED=2`（[`TvInputManager.java:471-492`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L471-L492)），`TvInputState.state` 缺省 CONNECTED（`:3391`）。重连期间不通知态变（`:1155-1160`）。

### 3.4 Session 生命周期与状态机

服务端并不维护一个显式 enum 状态机，状态是 `SessionState` 上几个布尔/引用字段的组合。下面按阶段给"可观测状态"与"代码依据"。

**阶段 0：仅记账**。`sessionState.session == null`，`isCurrent=false`，`isVisible=false`。statsd 记 `CREATED`（[`TvInputManagerService.java:1649`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1649)；枚举 [`tif_enums.proto:28`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/enums/stats/tv/tif_enums.proto#L28)）。

**阶段 1：TIS 建好会话**。`SessionCallback.onSessionCreated` 把 `session` 与 `hardwareSessionToken` 填上（`:3802-3803`），`linkToDeath` 成功（`:3822`）后客户端拿到 token。此阶段客户端已有 `Session` 对象，但**还没有 Surface、也没 tune**。

**阶段 2：Surface 附着**。`TvView` 在 `surfaceCreated`（[`TvView.java:139`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L139)）或 `onSessionCreated` 时若 `mSurface != null` 就 `setSessionSurface`（[`TvView.java:1420-1425`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1420-L1425)）→ `Session.setSurface`（[`TvInputManager.java:3070-3080`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3070-L3080)）→ `BinderService.setSurface`（`:1726`）：

- 有 `hardwareSessionToken` 则转发给硬件 session，否则转发给本 session（`:1739-1743`）——**这是硬件 input 的双层 session 结构**。
- `finally` 里 `surface.release()`（`:1756-1759`），因为服务端只是过路，不持有 Surface。
- statsd 记 `SURFACE_ATTACHED`（`surface != null`）或 `SURFACE_DETACHED`（`surface == null`），见 `:1760-1763`。
- 同步更新 `isVisible` 并在变化时 `notifyCurrentChannelInfosUpdatedLocked`（`:1745-1749`）。
- TIS 侧最终落到 `TvInputService.Session.onSetSurface`（[`TvInputService.java:1368`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1368)，抽象方法），中间过 `Session.setSurface`（`:1925-1933`，会 release 旧 Surface 并记住新的）与 `ITvInputSessionWrapper.setSurface`（[`ITvInputSessionWrapper.java:147`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java#L147)）。

**阶段 3：tune**。`BinderService.tune`（`:1829`）先转发 `tune(channelUri, params)`（`:1841-1842`），再更新记账：`isCurrent=true`、`currentChannel=channelUri`、`notifyCurrentChannelInfosUpdatedLocked`（`:1843-1846`）。三个分流：

- **passthrough input**（`TvContract.isChannelUriForPassthroughInput`，[`TvContract.java:724`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvContract.java#L724)）→ 直接 return，**不记 watch history**（`:1859-1862`）。
- **录制会话** → return（`:1864-1866`）。
- **普通播放** → statsd `TUNE_STARTED`（`:1868-1871`）+ 投 `MSG_LOG_WATCH_START`（`:1873-1880`，参数 packageName / 时间戳 / channelId / params / sessionToken）。

TIS 侧落到 `onTune(Uri)`（[`TvInputService.java:1462`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1462)，抽象）或其重载 `onTune(Uri, Bundle)`（`:1476-1478`，缺省委托给前者），中间过 `ITvInputSessionWrapper.tune`（[`ITvInputSessionWrapper.java:165`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java#L165)）。

**阶段 4：出流**。TIS 主动回调 `notifyVideoAvailable()` / `notifyVideoUnavailable(reason)`（[`TvInputService.java:714`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L714)、`:746`），服务端在 `SessionCallback.onVideoAvailable`（`:3956`）记 `VIDEO_AVAILABLE`，在 `onVideoUnavailable`（`:3978`）经 `getVideoUnavailableReasonForStatsd`（`:4368-4381`）把 reason 平移成 `reason + 100` 的 statsd 枚举（即 [`tif_enums.proto:39-56`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/enums/stats/tv/tif_enums.proto#L39-L56) 那套 `VIDEO_UNAVAILABLE_REASON_*`）。

**阶段 5：release**。客户端 `Session.release`（[`TvInputManager.java:3030-3044`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3030-L3044)）→ `releaseSession` → `BinderService.releaseSession`（`:1658`）→ `releaseSessionLocked`（`:873`）：

- 若该 token 是 `mainSessionToken`，先 `setMainLocked(false)`（`:879-881`）。
- `session.asBinder().unlinkToDeath(sessionState, 0)` 再 `session.release()`（`:882-883`）。
- `currentChannel = null`；`isCurrent` 置 false 并按需 `notifyCurrentChannelInfosUpdatedLocked`（`:885-889`）。
- `finally` 里 `session = null`（`:891-894`）。
- 若释放的是屏上会话，补 `EXTERNAL_TV_INPUT_EVENT__RELEASED` 并清 `mOnScreenInputId`/`mOnScreenSessionState`（`:895-902`）。
- 最后 `removeSessionStateLocked`（`:904`）。

`removeSessionStateLocked`（`:909-955`）是收尾总汇：清 `mainSessionToken`（`:911-915`）→ 从 `sessionStateMap` 摘除（`:918`）→ 从 `ClientState.sessionTokens` 摘除，空了就整个删并 `unlinkToDeath(clientState)`（`:926-936`）→ 从 `mSessionIdToSessionStateMap` 摘除（`:938`）→ 从 `serviceState.sessionTokens` 摘除（`:940-943`）→ 按硬件/非硬件决定立即或延迟 `updateServiceConnectionLocked`（`:944-948`）→ 投 `MSG_LOG_WATCH_END`（`:950-953`）。外层 `releaseSession` 再记 statsd `RELEASED`（`:1676-1677`）。

**异常退出**。两条 death 路径都收敛到释放：
- TIS 进程死 → `SessionState.binderDied`（`:3467`）→ `session=null` + `clearSessionAndNotifyClientLocked`（`:607-628`，给客户端 `onSessionReleased`，并把挂在它下面的硬件 session 一起释放）。
- 客户端进程死 → `ClientState.binderDied`（`:3317`）→ 循环 `releaseSessionLocked` 直到 `sessionTokens` 空（`:3320-3340`）。注释明确要求**不要**在这个方法里删 `clientStateMap`，删的工作留给 `releaseSessionLocked`，否则会"death curculation"（死循环）。

### 3.5 回调体系：两套回调、各自怎么跨进程

TIF 有**两条完全独立的回调链**，服务端用两套不同的 AIDL。

**A. 管理器级（input 列表/状态）**——`ITvInputManagerCallback`，6 个方法：`onInputAdded`/`onInputRemoved`/`onInputUpdated`/`onInputStateChanged`/`onTvInputInfoUpdated`/`onCurrentTunedInfosUpdated`（[`ITvInputManagerCallback.aidl:27-32`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputManagerCallback.aidl#L27-L32)）。

注册：服务端 `registerCallback`（`:1422-1442`）拿 `resolveCallingUserId` 后进 `userState.mCallbacks.register(callback)`（`:1428`），同时把 `(pid, uid)` 记进 `userState.callbackPidUidMap`（`:1430-1431`）。`mCallbacks` 是 `RemoteCallbackList<ITvInputManagerCallback>`（`:3282-3283`）——**用 RemoteCallbackList 就自动获得了"客户端进程死掉时自动摘除"的语义**，所以这条链不需要自己 `linkToDeath`。

`callbackPidUidMap` 的唯一用途是 `notifyCurrentChannelInfosUpdatedLocked` 里逐个回调做 `ACCESS_TUNED_INFO` 权限检查（`:1063-1067`）：没权限的 callback 直接 `continue`，**不降级、不发空列表**。这是"按回调方权限裁剪内容"的少见写法。

分发：五个 `notify*Locked` 全是 `beginBroadcast()` / `getBroadcastItem(i)` / `finishBroadcast()` 模式（`onInputAdded` `:981-995`、`onInputRemoved` `:997-1011`、`onInputUpdated` `:1013-1027`、`onInputStateChanged` `:1029-1053`、`onCurrentTunedInfosUpdated` `:1055-1077`）。`onInputStateChanged` 额外支持 `targetCallback != null` 的单点定向通知（`:1046-1052`），用于 `onServiceConnected` 里补发断连态（`:3601-3606`）。

客户端侧：`TvInputManager` 构造里第一时间 `mService.registerCallback(managerCallback, mUserId)`（`:2125`），紧接着 `getTvInputList` 把初始态灌进 `mStateMap`（`:2126-2132`）。`managerCallback` 的每个方法在 `mLock` 下遍历 `mCallbackRecords` 调 `record.postInputAdded(...)`（`:2067-2070` 等），record 再 `handler.post` 到 App 指定线程。公共 API `registerCallback(TvInputCallback, Handler)`（`:2279-2288`）只是往 `mCallbackRecords` 加一条——**注意它不再往服务端注册**，因为构造时已经注册过一次全局的了。

**B. 会话级（tune/出流/元数据）**——`ITvInputSessionCallback`，服务端实现是 `SessionCallback`（[`TvInputManagerService.java:3789`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3789)），TIS 实现是 `TvInputService` 内部 stub。

关键设计是**用 `seq` 做多路复用**：客户端 `mSessionCallbackRecordMap` 是 `SparseArray<SessionCallbackRecord>`，`createSessionInternal` 里 `seq = mNextSeq++` 并存表（[`TvInputManager.java:2578-2580`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2578-L2580)），之后每个回包都带 seq，`ITvInputClient.Stub.onSessionCreated` 用 `mSessionCallbackRecordMap.get(seq)` 找回对应 record（`:1678-1684`），找不到就 `Log.e("Callback not found for " + token)` 丢弃。这让同一个 App 内的多个并发会话共享一个 `ITvInputClient` Binder。

`SessionCallback` 里几乎每个方法都是同一套壳：`synchronized (mLock)` → 查 `mSessionState.session == null || mSessionState.client == null` 则 return（**会话已释放**）→ 转发 `mSessionState.client.onXXX(..., mSessionState.seq)` → `catch (RemoteException)` 记日志。典型在 `onTracksChanged`（`:3922`）、`onTuned`（`:4224`）、`onVideoAvailable`（`:3956`）。`onChannelRetuned`（`:3865` 附近）例外：它除了转发还要更新 `isCurrent`/`currentChannel` 与屏上状态（`:3866-3876`）。

**死亡监听（问题 5 的核心）**。三处 `linkToDeath`：

| 对象 | 死谁 | 位置 | 后果 |
| --- | --- | --- | --- |
| `SessionState`（impl `DeathRecipient`） | TIS 进程 | `:3822` link，`:3467` 回调 | `session=null` + 通知客户端释放 + 连带释放硬件 sub-session |
| `ClientState`（impl `DeathRecipient`） | TV App 进程 | `:3834` link，`:3317` 回调 | 逐个 `releaseSessionLocked` 直到清空 |
| `Connection`（`TvInputHardwareManager` 内部） | 硬件回调方 | [`TvInputHardwareManager.java:498`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L498) | 释放硬件占用（属 TIF-03） |

`unlinkToDeath` 只在两处：`releaseSessionLocked` 里对 session（`:882`）、`removeSessionStateLocked` 里对 client 空了的时候（`:933`）。**漏 unlink 会泄漏 DeathRecipient**，所以这两处必须成对。

### 3.6 TvProvider：数据模型与 EPG 读写

**库**：`tv.db`，`DATABASE_VERSION = 40`（[`TvProvider.java:92`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L92)、`:105`），`onCreate` 建表（`:834-964`），`WAL` 打开（`:826`），外键约束显式启用（`:829-831`）。Authority `"android.media.tv"`（[`TvContract.java:67`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvContract.java#L67)；provider 声明见 [`packages/providers/TvProvider/AndroidManifest.xml:67`](../../../../../AOSP/aosp/packages/providers/TvProvider/AndroidManifest.xml#L67)）。

**6 张表**（Uris 见 `UriMatcher`，`:161-176`，14 个匹配码）：

| 表 | 常量 | 建表位置 | URI |
| --- | --- | --- | --- |
| `channels` | `CHANNELS_TABLE` | `:840-884` | `channel` / `channel/#` / `channel/#/logo` / `passthrough/*` |
| `programs` | `PROGRAMS_TABLE` | `:885-932` | `program` / `program/#` |
| `watched_programs` | `WATCHED_PROGRAMS_TABLE` | `:937-960` | `watched_program` / `#` |
| `recorded_programs` | `RECORDED_PROGRAMS_TABLE` | `:961`（SQL 常量 `:639`） | `recorded_program` / `#` |
| `preview_programs` | `PREVIEW_PROGRAMS_TABLE` | `:962`（SQL 常量 `:683`） | `preview_program` / `#` |
| `watch_next_programs` | `WATCH_NEXT_PROGRAMS_TABLE` | `:963`（SQL 常量 `:748`） | `watch_next_program` / `#` |

**外键是这个模型的核心约束**：

- `programs(channel_id, package_name) → channels(_id, package_name) ON UPDATE CASCADE ON DELETE CASCADE`（`:923-927`）。注意是**复合外键**，所以 `channels` 上才需要 `UNIQUE(_id, package_name)`（`:881-883`）。节目随频道删除级联消失。
- `recorded_programs(channel_id) → channels(_id) ON UPDATE CASCADE ON DELETE SET NULL`（`:678-681`）——录制内容比频道活得久，只解绑不删。
- `watched_programs(channel_id, package_name) → channels(...) ON UPDATE CASCADE ON DELETE CASCADE`（`:950-957`）。

**索引**：`programs` 上四个（package_name / channel_id / start_time / end_time，`:933-936`），`watched_programs` 上 channel_id（`:958-960`），preview/watch_next 各有 package_name + channel_id。

**EPG 写入**。`insert`（`:1528`）按 URI 分派到 `insertChannel`（`:1568`）/ `insertProgram`（`:1588`）/ `insertWatchedProgram`（`:1609`）/ `insertRecordedProgram`/`insertPreviewProgram`/`insertWatchNextProgram`。每一路都做两件固定动作：

1. **盖 owner 章**：`values.put(...COLUMN_PACKAGE_NAME, getCallingPackage_())`（channel `:1573`、program `:1591`，但 program 允许持 `ACCESS_ALL_EPG_DATA` 的调用方指定 owner，`:1588-1593`）。`package_name` 是后续所有隔离判定的基准。
2. **拦系统列**：`blockIllegalAccessToChannelsSystemColumns`（`:2226-2243`）——`COLUMN_LOCKED` 需 `MODIFY_PARENTAL_CONTROLS`，`COLUMN_BROWSABLE` 需 `ACCESS_ALL_EPG_DATA`，否则 `SecurityException`。
另外 `blockIllegalAccessToIdAndPackageName`（`:2206-2221`）禁止改 `_ID`（除非与 URI 末段一致）和改 `package_name`（除非持 `ACCESS_ALL_EPG_DATA`）。批量走 `bulkInsert`（`:2152`）与 `applyBatch`（`:2131`）。

**EPG 查询**。`query`（`:1473`）委托 `createSqlParams(OP_QUERY, ...)`（`:1884`），三个关键机制：

1. **子查询禁令**：`SqliteTokenFinder` 扫 selection，发现裸 `SELECT` 关键字就写 EventLog 并抛 `SecurityException`（`:1889-1897`，标注 bug id 135269669）。
2. **包级隔离**：无 `ACCESS_ALL_EPG_DATA` 时，**selection 必须为空**（否则 `SecurityException`，`:1906-1908`），然后强制 `package_name = 调用包`（`:1914-1916`）；若持 `READ_TV_LISTINGS` 且是 query，则放宽成 `package_name=? OR searchable=1`（`:1911-1913`）——这就是"频道可搜索即对第三方可见"的实现。
3. **URI 参数**：`PARAM_INPUT`（按 inputId 过滤频道，`:1946-1949`）、`PARAM_BROWSABLE_ONLY`（`:1950-1953`）、`PARAM_CANONICAL_GENRE`（改成 `channels INNER JOIN programs` 并加时段条件，`:1928-1944`）、`PARAM_CHANNEL`/`PARAM_START_TIME`/`PARAM_END_TIME`（节目时段重叠查询，`:1957-1971`）。

**watch log 的两段式写**。TIF 侧只往 `WatchedPrograms` 插两种"半条记录"：`MSG_LOG_WATCH_START` 只填 `WATCH_START_TIME_UTC_MILLIS`（`:4411-4437`），`MSG_LOG_WATCH_END` 只填 `WATCH_END_TIME_UTC_MILLIS` 与同一个 session token（`:4439-4456`），两条靠 `COLUMN_INTERNAL_SESSION_TOKEN` 关联。Provider 侧 `insertWatchedProgram`（`:1609-1641`）认出这是半条：start 型直接插并延迟 10s 触发 `MSG_TRY_CONSOLIDATE_ALL`（`:1622-1627`），end 型不插行、只投 `MSG_CONSOLIDATE`（`:1628-1636`）。`WatchLogHandler`（`:2421`）的 `onConsolidate`（`:2456` 起）按 session token 找出最后一条未归并行、补上 end time、把 `consolidated` 置 1（列名常量 `:108`）。查询 `watched_program` 时强制 `consolidated=1`（`:1985-1988`），所以半条记录对外不可见。

**EPG 清理**：`scheduleEpgDataCleanup`（`:1245`，由 `onCreate` 调，`:1214`）起 `EpgDataCleanupService`（[`EpgDataCleanupService.java:34`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/EpgDataCleanupService.java#L34)），按三个资源上限裁：`max_program_age_in_days` 删过期节目（按 `end_time`）、`max_watched_program_age_in_days` 删老观看记录（按 `watch_start_time`）、`max_watched_program_entry_count` 保留最近 N 条（[`EpgDataCleanupService.java:55-76`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/EpgDataCleanupService.java#L55-L76)）。另有 `TransientRowHelper.ensureOldTransientRowsDeleted` 在每次 CRUD 前清 transient 行（[`TransientRowHelper.java:74-92`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TransientRowHelper.java#L74-L92)）。

### 3.7 多用户隔离

**三层结构**：

1. `mUserStates: SparseArray<UserState>`（`:172`）——userId → 全部状态。
2. `mCurrentUserId`（`:159`，初值 `USER_SYSTEM`）与 `mRunningProfiles: Set<Integer>`（`:168`）——谁是"前台用户"、哪些 profile 在后台跑。
3. `UserState`（`:3257-3297`）——每用户独立的 `inputMap` / `packageSet` / `contentRatingSystemList` / `clientStateMap` / `serviceStateMap` / `sessionStateMap` / `mCallbacks` / `mainSessionToken` / `persistentDataStore`。**输入列表、Session、回调、甚至 RemoteCallbackList 都是 per-user 的**，这是隔离的实体基础。

**入口统一转换**：几乎所有 Binder 方法第一句都是 `resolveCallingUserId(Binder.getCallingPid(), Binder.getCallingUid(), userId, "<method>")`（`:758-761`），内部是 `ActivityManager.handleIncomingUser(...)`；`getTvInputList`（`:1185-1201`）因此天然按调用者所在用户返回不同列表。扫描也按用户：`queryIntentServicesAsUser(..., userId)`（`:355-358`）——同一设备上 profile 与 owner 可装不同 TIS 包。

**跨用户创建会话的唯一例外**：`createSession` 允许"非当前用户 + 非运行 profile"的情况**仅当** `isRecordingSession`（`:1597-1603`）。这是后台录制能跨用户工作的原因；普通播放会话在切换用户时会被强杀。

**用户切换**（`switchUser`，`:521-549`）：拒绝切到 profile（`:530-533`）→ 对每个 running profile 与旧 current user 做 `releaseSessionOfUserLocked` + `unbindServiceOfUserLocked`（`:535-541`）→ 更新 `mCurrentUserId` → 重建列表与分级列表（`:543-544`）→ 给 `MessageHandler` 发 `MSG_SWITCH_CONTENT_RESOLVER` 换 ContentResolver（`:545-547`，因为 watch log 要写到新用户的 provider）。`releaseSessionOfUserLocked`（`:551-582`）**跳过录制会话**（`:557`），与上面的例外对称。

**profile 生命周期**：`startUser`（`:484-500`）只允许"当前用户的子 profile"进 `mRunningProfiles`（`:489-497`）；`stopUser`（`:501-514`）若是当前用户则退回 `ActivityManager.getCurrentUser()`，否则释放会话、解绑、移出集合；`startProfileLocked`（`:515-520`）加集合 + 建列表。`removeUser`（`:630-688`）释放全部会话、注销 `ServiceCallback`、清空全部 per-user 容器、`mCallbacks.kill()`、`mUserStates.remove(userId)`，若是当前用户再 `switchUser(USER_SYSTEM)`（`:677-679`）。

**持久化也分用户**：`PersistentDataStore(context, userId)`（`:3294-3295`，类定义 [`PersistentDataStore.java:60`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/PersistentDataStore.java#L60)）——家长控制开关是 per-user 的，`isParentalControlsEnabled`（`:1460`）读的就是当前解析出来的用户的那份。

### 3.8 输入源权限模型

按"谁能成为 TIS"到"谁能碰硬件"分四层，全部是 `signature|privileged` 起步，**第三方 App 在正版 AOSP 上无法实现可用的 TvInputService**。

| 权限 | protectionLevel | 定义位置 | 作用 | 检查点 |
| --- | --- | --- | --- | --- |
| `BIND_TV_INPUT` | `signature\|privileged` | [`AndroidManifest.xml:5390-5391`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5390-L5391) | TIS 必须给自己 Service 加，否则不被扫描 | [`TvInputManagerService.java:362`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L362) |
| `TV_INPUT_HARDWARE` | `signature\|privileged\|vendorPrivileged` | [`AndroidManifest.xml:2757-2758`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L2757-L2758) | 区分"硬件 TIS"与普通 TIS，决定是否走 ServiceCallback 反向上报 | `:344`、`ServiceCallback.ensureHardwarePermission` `:3705-3710` |
| `TUNER_RESOURCE_ACCESS` | `signature\|privileged\|vendorPrivileged` | [`AndroidManifest.xml:5447-5448`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5447-L5448) | 查 client 优先级 | `:2921-2927` |
| `ACCESS_TV_TUNER` | `signature\|privileged\|vendorPrivileged` | [`AndroidManifest.xml:7598`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L7598) | Tuner HAL 侧（TIF-02 范围） | 不在本文件 |

其余与输入源相关的权限：`ACCESS_TUNED_INFO`（[`AndroidManifest.xml:7729`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L7729)）管 `getCurrentTunedInfos`（`:2863-2884`）与回调裁剪（`:1063-1067`）；`CAPTURE_TV_INPUT`（`:2764-2765`）管 `captureFrame`（`:2605`）/`getAvailableTvStreamConfigList`（`:2588`）；`MODIFY_PARENTAL_CONTROLS`（`:5426`）管 `unblockContent`（`:1560-1566`）与 `COLUMN_LOCKED` 写入；`CHANGE_HDMI_CEC_ACTIVE_SOURCE`（`:5420`）管 `setMainSession`（`:1685-1691`），客户端 `TvView` 也会先查一次再决定要不要 `setMain`（[`TvView.java:1408-1412`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1408-L1412)）；`DVB_DEVICE`（signature|privileged）管 `getDvbDeviceList`（`:2460-2462`）/`openDvbDevice`（`:2514-2518`）；`TIS_EXTENSION_INTERFACE` 见 `:2929-2935`。

**Session 级别的第二条防线**不靠权限而靠 UID 相等：`getSessionStateLocked` 里 `callingUid != Process.SYSTEM_UID && callingUid != sessionState.callingUid` 就抛 `SecurityException`（`:735-738`）。所以**拿到别人的 sessionToken 也没用**，token 只是索引，鉴权看 UID。

**三方 App 与系统 App 的实际差别**：三方拿不到 `BIND_TV_INPUT`，即便 manifest 里声明 intent-filter 也会在 `:362` 被跳过，只能当消费者（`TvView` + `getTvInputList()`，读 EPG 靠 `dangerous` 级的 `READ_TV_LISTINGS`，[`packages/providers/TvProvider/AndroidManifest.xml:23-25`](../../../../../AOSP/aosp/packages/providers/TvProvider/AndroidManifest.xml#L23-L25)）；系统/vendor App 加 `BIND_TV_INPUT` 后进列表，再加 `TV_INPUT_HARDWARE` 才能碰硬件并走 `ServiceCallback` 反向上报（[`ITvInputServiceCallback.aidl:27-29`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputServiceCallback.aidl#L27-L29)）。写 EPG 的 `WRITE_EPG_DATA`（`normal`，`:39-41`）挂在 provider 的 `android:writePermission`（`:70`），但行级隔离靠 `package_name` 强制覆盖（§3.6），跨包读写要 `ACCESS_ALL_EPG_DATA`（`signature|privileged`，`:46-48`）。

### 3.9 TvInputHardwareManager 的介入时机（接口边界）

TIF 与硬件的接缝只有 `TvInputHardwareManager`（[`TvInputHardwareManager.java:86`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L86)，`implements TvInputHal.Callback`）一个类，它在四个时机介入：

1. **构造即开 HAL**：`TvInputManagerService` 构造里 `new TvInputHardwareManager(context, new HardwareListener())`（`:193`），后者构造里 `mHal.init()`（[`TvInputHardwareManager.java:138-143`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L138-L143)）。`TvInputHal`（[`TvInputHal.java:34`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java#L34)）是 `Handler.Callback`，`nativeOpen` 挂到 `MessageQueue`（`:83`），事件常量见 `:43-49`，回调接口 `TvInputHal.Callback`（`:51-57`）五个方法：设备可用/不可用、流配置变化、首帧捕获、TV message。
2. **boot phase 转发**：`mTvInputHardwareManager.onBootPhase(phase)`（`:221`）在 `PHASE_SYSTEM_SERVICES_READY` 时去 `ServiceManager` 拿 `HDMI_CONTROL_SERVICE` 并注册 HDMI 监听（[`TvInputHardwareManager.java:145-160`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L145-L160)）。
3. **硬件 input 注册/注销**：只由 `ServiceCallback` 驱动——`addHardwareInput`（`:3718`）/`addHdmiInput`（`:3737`）→ `mTvInputHardwareManager.addHardwareInput`（[`TvInputHardwareManager.java:345`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L345)）/`addHdmiInput`（`:405`）；`removeHardwareInput`（`:3769`）→ `removeHardwareInputLocked`（`:3553`）。**TIF 自己不发现硬件**，硬件 input 永远是 TIS 告诉它的。
4. **HDMI/CEC 事件回流**：`HdmiHotplugEventListener`（[`TvInputHardwareManager.java:1453`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L1453)）与 `HdmiDeviceEventListener`（`:1479`）收到 CEC 事件后经 `ListenerHandler`（`:1350`）转到 `TIF.HardwareListener`（`:4511`）的 `onHardwareDeviceAdded`（`:4520`）/`onHdmiDeviceAdded`（`:4569`）/`onHdmiDeviceRemoved`（`:4591`）/`onHdmiDeviceUpdated`（`:4618`），后者广播给所有硬件 `ServiceState` 并触发延迟重绑（`:4530-4540` 附近）。

**交给 TIF-02/TIF-03 的边界**：

- `acquireTvInputHardware`（`:2417`）先查 `TV_INPUT_HARDWARE`，再 `mTvInputHardwareManager.acquireHardware`（[`TvInputHardwareManager.java:470`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L470)），后者**已经用上了 TunerRM 的优先级**：构造 `ResourceClientProfile`（`tvInputSessionId` + `useCase`），与当前 holder 比 `trm.isHigherPriority`，不高于就直接返回 null（`:485-493`）。这就是 `H-TIF-TO-TUNER` 的落点之一。
- `Tuner.java` 侧 `requestFrontend`（[`Tuner.java:1371-1383`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1371-L1383)）→ `TunerResourceManager.requestFrontend`（[`TunerResourceManager.java:409`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tunerresourcemanager/TunerResourceManager.java#L409)）→ `TunerResourceManagerService.requestFrontend`（[`TunerResourceManagerService.java:286`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L286)）。**TIF 不直接调这三个**——是 Vendor TIS 在自己的进程里调。TIF 只通过 `getClientPriority`（`:2837-2861`）把 sessionId 翻成 pid 再问 TunerRM 要优先级，供客户端决策。
- HDCP/EDID 在 TIF 侧**没有实现**（见 open_questions），`TvInputHal` 只做 stream 的 surface 绑定与首帧通知（[`com_android_server_tv_TvInputHal.cpp:31-38`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp#L31-L38) 的 `nativeOpen` 与 `tvinput/JTvInputHal.cpp`）。CEC 消息处理、HdmiControlService 交互全部归 TIF-03。

## 4. 关键数据结构 / 线程模型

### 4.1 五层对象的包含关系

```
TvInputManagerService
├── mLock (全局锁, :155)          ← 几乎所有状态都在它保护下
├── mMessageHandler (:191)        ← IoThread
├── mTvInputHardwareManager (:193)← 有独立 mLock
├── mCurrentUserId (:159) / mRunningProfiles (:168)
└── mUserStates: SparseArray<UserState> (:172)
    └── UserState (:3257)
        ├── inputMap: Map<inputId, TvInputState>       ← TvInputState 含 info/inputNumber/uid/state (:3366)
        ├── serviceStateMap: Map<ComponentName, ServiceState> (:3342)   ← 含 service/callback/bound/reconnecting/neverConnected/sessionTokens
        ├── sessionStateMap: Map<sessionToken, SessionState> (:3400)
        ├── clientStateMap: Map<clientToken, ClientState> (:3301)
        ├── mCallbacks: RemoteCallbackList<ITvInputManagerCallback> (:3282)
        ├── callbackPidUidMap (:3285)
        ├── packageSet / contentRatingSystemList / mainSessionToken
        └── persistentDataStore (per-user, :83)
```

`mSessionIdToSessionStateMap`（`:176`）是唯一挂在 Service 而非 UserState 上的 session 索引——因为 `getClientPriority` 只用 sessionId 查，且 sessionId 全局唯一。

### 4.2 线程模型

| 线程 | 跑什么 | 依据 |
| --- | --- | --- |
| system_server Binder 线程池 | 所有 `BinderService` 方法；进入后统一 `synchronized (mLock)` | `:1570` 等 |
| `IoThread` | `MessageHandler`：watch log 写 DB、`MSG_SWITCH_CONTENT_RESOLVER`、10s 延迟的硬件重绑 | `:191-192`、`:4387` |
| TIS 进程主线程 | `TvInputService.ServiceStub.handleMessage`（`DO_CREATE_SESSION` 等）、`ITvInputSessionWrapper`（`HandlerCaller`，`asyncHandler=true`）、`TvInputService.Session` 全部回调 | [`TvInputService.java:2910`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2910)、[`ITvInputSessionWrapper.java:99`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java#L99) |
| TV App 主线程 | `TvView` 的 Surface 回调、`MySessionCallback`、`TvInputCallbackRecord` 的 `handler.post` | [`TvView.java:124`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L124)、`:1377` |

**锁纪律**：`mLock` 是全局单锁，所有 `@GuardedBy("mLock")` 方法都要求调用方已持锁（`getOrCreateUserStateLocked` `:703`、`buildTvInputListLocked` `:348` 等）。**跨进程调用（`client.onXXX`、`session.XXX`）都在持锁状态下发出**——这是 TIF 的已知风险点：TIS 若在自己回调里同步回调 TIF，就会死锁。实践上 TIS 侧都走 `HandlerCaller` 异步化（[`ITvInputSessionWrapper.java:99`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java#L99)）来规避。

`TvInputHal` 与 `TvInputHardwareManager` 各自有独立 `mLock`，与 `TIF.mLock` 不同源，调用顺序始终是 `TIF.mLock` → `HALManager.mLock`（如 `:3743`）。

### 4.3 状态字段的语义陷阱

- **`isVisible` 方向**：`boolean isVisible = (surface == null)`（`:1745`）——surface 为 null 时置 `true`。而 `TunedInfo.isVisible()` 的文档说"系统检查 session 的 Surface 是否为 null，变不可见时 surface 被销毁并置 null"（[`TunedInfo.java:154-159`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TunedInfo.java#L154-L159)），即"可见 ⇔ surface 非 null"。两者相反。已列入 open_questions，未做运行时验证。
- **`hardwareSessionToken` 决定转发目标**：`setSurface`（`:1739-1743`）与 `setMain` 都会分叉。硬件 input 的会话是"逻辑 session + 硬件 session"两层，客户端只持逻辑那个 token。
- **`SessionState.session == null` 是"未就绪"的唯一判据**，`abortPendingCreateSessionRequestsLocked`（`:809-813`）与 `SessionCallback` 的各方法（`:3803`）都靠它。
- **`TvInputState.inputNumber`** 实际恒为 1（见 open_questions）。

## 5. 排查手段

### 5.1 dumpsys

`dumpsys tv_input` 走 `BinderService.dump`（`:2940`），需要 `DUMP` 权限（`:2942`）。输出结构（`:2944-3056`）：

每个 `UserState` 下依次打印 `inputMap`、`packageSet`、`clientStateMap`（含 `sessionTokens`/`clientTokens`/`userId`）、`serviceStateMap`（含 `service`/`callback`/`bound`/`reconnecting`）、`sessionStateMap`（含 `inputId`/`sessionId`/`seq`/`callingUid`/`session`/`hardwareSessionToken`）、`mCallbacks`、`mainSessionToken`（`:2944-3055`）。

重点看三处：`serviceStateMap` 里 `bound=false` 且 `reconnecting=true` 说明 TIS 崩了在重连；`sessionStateMap` 里 `session=null` 说明 createSession 挂着没回来；`inputMap` 为空说明扫描阶段就被 `BIND_TV_INPUT` 拦了。末尾 `mTvInputHardwareManager.dump`（`:3056`）打硬件列表。

**没有 `cmd tv_input`**（见 open_questions），运行中改状态只能靠 `settings put secure tv_input_hidden_inputs` / `tv_input_custom_labels`（[`Settings.java:10614`](../../../../../AOSP/aosp/frameworks/base/core/java/android/provider/Settings.java#L10614)、`:10623`）配合 `TvInputInfo.TvInputSettings` 读（[`TvInputInfo.java:1086-1114`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L1086-L1114)）。

### 5.2 日志特征

`TAG = "TvInputManagerService"`（`:133`），`DEBUG = false`（`:132`）——**默认 `Slog.d` 全部不输出**，要看得改源码或抓 `Slog.e/w`。几类稳定出现的：

| 日志 | 位置 | 含义 |
| --- | --- | --- |
| `Skipping TV input <name>: it does not require the permission android.permission.BIND_TV_INPUT` | `:363-365` | 扫描被拒，最常见 |
| `failed to load TV input <name>` | `:384` | meta-data 解析失败（XML 缺 `<tv-input>` 或资源不可读） |
| `Failed to find input state for inputId=<id>` | `:1607` | inputId 不在当前用户列表 |
| `error in createSession` | `:851` | TIS 侧 RemoteException |
| `client process has already died` / `session process has already died` | `:3824`、`:3833` | linkToDeath 失败，已死 |
| `Session not yet created for token` | `:751-753`（IllegalStateException 文案） | 在 session 就绪前调了转发类方法 |
| `Illegal access to the session with token ... from uid ...` | `:736-737` | UID 不匹配，跨 App 用 token |
| `error in insert db for MSG_LOG_WATCH_START/END` | `:4434`、`:4453` | watch log 写失败（常见于频道已被删，外键失败） |

TvProvider 侧 `TAG = "TvProvider"`，`DEBUG = false`（[`TvProvider.java:89-90`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L89-L90)），异常文案较有辨识度：`"Subquery is not allowed in selection"`（`:1895-1896`）、`"Selection not allowed for <uri>"`（`:1907`）、`"Not allowed to change package name."`（`:2219-2220`）。

### 5.3 常见症状与定位顺序

**症状 A：`TvInputManager.getTvInputList()` 里没有自己的 input** —— 依次确认：Service 的 `android:permission` 是 `BIND_TV_INPUT`（`:362` 只认字符串相等）；intent-filter action 是 `android.media.tv.TvInputService`（[`TvInputService.java:101`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L101)）；meta-data 名是 `android.media.tv.input`（`:109`）且资源根标签 `<tv-input>`（[`TvInputInfo.java:1013-1017`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L1013-L1017) 会校验）；logcat 有没有 `failed to load TV input`（`:384`）。

**症状 B：`tune()` 后黑屏，`onSessionCreated` 收到 null** —— 按 §3.2 的四类回滚逐一排：先看 `dumpsys tv_input` 的 `sessionStateMap` 里有没有这条。有 → 回滚在 TIS 侧（看 `:851` 的 `error in createSession`）；没有 → 回滚在 `:1602`/`:1609`/`:1622`（用户不合法 / inputId 不存在 / TIS 重连中）。

**症状 C：Session 泄漏，`dumpsys` 里 session 只增不减** —— 看 `clientStateMap` 的 `clientTokens` 是否为空但 `sessionTokens` 非空，说明 `ClientState.binderDied`（`:3317`）没跑到；通常是客户端进程死前没走 `Session.release`，且 `linkToDeath`（`:3834`）没生效。

**症状 D：EPG 查不到别的 App 写的频道** —— 按 §3.6 的隔离规则，确认查询方持不持 `ACCESS_ALL_EPG_DATA`（`:1904`）、有没有设 `READ_TV_LISTINGS`（`:1911-1913`，只有它才能看到 `searchable=1` 的他人频道）。注意**无 `ACCESS_ALL_EPG_DATA` 时写任何 selection 都直接 `SecurityException`**（`:1906-1908`），不是返回空。

**症状 E：切换用户后 input 列表为空** —— `buildTvInputListLocked` 只在 `onBootPhase`、`onUserUnlocking`、包变化、`switchUser`/`startProfileLocked` 时被调。若 `switchUser`（`:521`）因 `userInfo.isProfile()` 提前 return（`:530-533`），列表不会重建。

## 6. 与其他流程的衔接

### 6.1 ← FLOW-03（`H-FLOW03-TO-TIF`，in）

上游给的是"Activity 已就绪、`TvView` 已 attach、Surface 已创建"。落到 TIF 的具体接收点是 `TvView.tune`（[`TvView.java:352`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L352)）：此刻 `mTvInputManager` 已由 `SystemServiceRegistry` 提供（[`SystemServiceRegistry.java:995-1001`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/SystemServiceRegistry.java#L995-L1001)），`mSurface` 可能已就绪也可能还是 null（代码注释明说"应用刚启动时 Surface 未必就绪"，[`TvView.java:1418-1419`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1418-L1419)），所以**`createSession` 与 `setSurface` 的先后顺序不固定**：Surface 先到就在 `onSessionCreated` 里补 `setSessionSurface`（`:1420-1425`），后到就等 `surfaceCreated` 回调（`:139-160`）。TIF 侧对这两种顺序都无要求——`setSurface` 只更新字段与 statsd（`:1745-1763`），`tune` 只转发与记账（`:1841-1880`），**二者互不依赖**。这是 TIF 与渲染侧解耦的关键：TIF 不知道也不关心 Surface 何时到来。

此外 FLOW-03 里的 `onWindowsDrawn` 决定了 `TvView.hasWindowFocus()`，进而决定 `onSessionCreated` 里要不要 `setMain()`（`:1406-1413`，还要 `checkChangeHdmiCecActiveSourcePermission`）——**焦点与 main session 绑定**，这是 TV 上"谁决定 CEC active source"的入口。

### 6.2 → TIF-02（`H-TIF-TO-TUNER`，out）

交接点在 Session 需要 Tuner 硬件时。TIF 里能看到的只有两处接缝：

1. `getClientPriority(useCase, sessionId)`（`:2837-2861`）：把 sessionId 经 `getClientPidLocked`（`:2912-2919`）翻成 pid，再 `TunerResourceManager.getClientPriority`（`:2857-2858`）。**这是 TIF 唯一直接调 TunerRM 的地方**，且只读不申请。
2. `acquireTvInputHardware`（`:2417`）→ `TvInputHardwareManager.acquireHardware`（[`TvInputHardwareManager.java:470`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L470)）里用 `ResourceClientProfile` + `trm.isHigherPriority`（`:485-493`）做抢占判定。

真正的 `requestFrontend`（[`TunerResourceManagerService.java:286`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L286)）由 Vendor TIS 在自己的进程里经 `Tuner` API 发起（[`Tuner.java:1371-1383`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1371-L1383)），**不经过 TIF**。所以 TIF-02 需要接的"上游"其实有两类调用方：TIS 进程（主流）与 TIF 的硬件抢占判定（少数）。TIF-02 侧的 `UseCasePriorityHints` 与 `ClientProfile` 如何与该 `ResourceClientProfile` 对齐，属该文档范围。

### 6.3 → TIF-03（`H-TIF-TO-PLAYBACK`，out）

交接点是 `setSurface` 之后。TIF 做的事到 `BinderService.setSurface`（`:1726`）为止：

- 把 Surface 转给 `ITvInputSession.setSurface`（`:1740` 或 `:1742-1743`），**转完立刻 `surface.release()`**（`:1757`）——TIF 不持有渲染资源。
- 记 statsd `SURFACE_ATTACHED`（`:1763`），TIS 侧收到 `onSetSurface`（[`TvInputService.java:1368`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1368)）后自行决定怎么把 Tuner/HDMI 输出接到这个 Surface 上。

TIF-03 从 `TvInputService.Session.onSetSurface` 之后接：`TvInputHal` 的 `addOrUpdateStream`（[`com_android_server_tv_TvInputHal.cpp:38-50`](../../../../../AOSP/aosp/frameworks/base/services/core/jni/com_android_server_tv_TvInputHal.cpp#L38-L50)）、`TvInputHardwareImpl` 的 stream 管理、`av/services/tuner` 的 `TunerService.cpp`、HDMI/CEC 的 `HdmiControlService`。**TIF 与 TIF-03 的唯一契约就是"一个 Surface 的转交 + 一次 release"**，没有别的耦合——这也是为什么 `dispatchSurfaceChanged`（`:1772`）只是同一条通道上的补充通知（`:1786-1794` 会同时转给硬件 session）。

**反向依赖**：TIF-03 的 HDMI 事件要回流到 TIF 的 input 列表，走 `TvInputHardwareManager.Listener` → `TIF.HardwareListener`（`:4511`）→ `addHardwareInputLocked`/`removeHardwareInputLocked` → `buildTvInputListLocked` 全量重建。所以 **HDMI 插拔会导致 TIF 重扫整个 PackageManager 列表**，这是已知的性能特征（每次插拔一次 `queryIntentServicesAsUser`）。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `SystemServer` 门控 FEATURE_LIVE_TV/LEANBACK | [`frameworks/base/services/java/com/android/server/SystemServer.java:2543`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2543) | 决定 TV 服务是否启动 |
| `startService(TvInputManagerService.class)` | [`frameworks/base/services/java/com/android/server/SystemServer.java:2545`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2545) | TIF 服务实例化入口 |
| `TvInputManagerService` 类声明 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:131`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L131) | extends SystemService |
| `TvInputManagerService` 构造函数 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:187`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L187) | 建 MessageHandler/HardwareManager/UserState |
| `IoThread.get().getLooper()` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:191`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L191) | MessageHandler 绑 IO 线程 |
| `new TvInputHardwareManager(context, new HardwareListener())` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:193`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L193) | 硬件接缝对象创建即开 HAL |
| `publishBinderService`（onStart 内） | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:208`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L208) | 注册 "tv_input" 服务 |
| `onBootPhase` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:212`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L212) | 两阶段初始化 + 转发硬件 |
| `registerBroadcastReceivers` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:251`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L251) | PackageMonitor + 用户广播 |
| `buildTvInputListLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:349`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L349) | 输入源列表唯一构建点 |
| `queryIntentServicesAsUser(SERVICE_INTERFACE)` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:355`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L355) | 列表来自 PackageManager 扫描 |
| `BIND_TV_INPUT` 校验 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:362`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L362) | 第一道准入闸 |
| `hasHardwarePermission` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:344`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L344) | 硬件 TIS 分流判据 |
| `getInputUid` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:446`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L446) | 记录 TIS 的 kernel uid |
| `updateServiceConnectionLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:765`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L765) | bind/unbind 决策 |
| `createSession`（Binder 入口） | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1570`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1570) | 会话创建总入口 |
| `UUID.randomUUID()` 生成 sessionId | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1594`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1594) | statsd 用的隐私安全 id |
| `new Binder()` 生成 sessionToken | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1627`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1627) | 不透明会话句柄 |
| `createSessionInternalLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:828`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L828) | 开 channel pair 并调 TIS |
| `InputChannel.openInputChannelPair` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:836`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L836) | 服务端与 TIS 的事件通道 |
| `sendSessionTokenToClientLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:862`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L862) | 回传 token/channel（或 null 表示失败） |
| `abortPendingCreateSessionRequestsLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:803`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L803) | 批量判失败挂起的 createSession |
| `SessionState` 类 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3399`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3399) | 会话全部记账字段 |
| `SessionState.binderDied` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3467`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3467) | TIS 死亡回调 |
| `ClientState` 类 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3301`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3301) | 客户端进程的 token 集合 |
| `ClientState.binderDied` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3317`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3317) | App 死亡时释放全部会话 |
| `SessionCallback` 类 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3789`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3789) | ITvInputSessionCallback 实现 |
| `SessionCallback.onSessionCreated` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3799`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3799) | 会话就绪/失败的异步回执点 |
| `addSessionTokenToClientStateLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3820`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3820) | linkToDeath + 登记 client |
| `session.asBinder().linkToDeath` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3822`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3822) | 监听 TIS 进程死亡 |
| `clientToken.linkToDeath` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3834`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3834) | 监听 App 进程死亡 |
| `BinderService.setSurface` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1726`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1726) | Surface 转交（H-TIF-TO-PLAYBACK） |
| `isVisible = (surface == null)` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1745`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1745) | 可视性记账（语义存疑） |
| `BinderService.tune` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1829`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1829) | 转发 tune 并记 watch log |
| `logTuneStateChanged` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3166`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3166) | statsd TifTuneStateChanged 落点 |
| `releaseSession`（Binder） | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1658`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1658) | 会话释放入口 |
| `releaseSessionLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:873`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L873) | unlinkToDeath + 清 currentChannel |
| `removeSessionStateLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:909`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L909) | 会话收尾总汇 |
| `clearSessionAndNotifyClientLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:607`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L607) | 死亡后通知客户端 |
| `updateTvInputInfoLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1079`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1079) | 元数据覆盖与广播 |
| `BinderService.updateTvInputInfo` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1219`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1219) | 归属校验（owner 或 WRITE_SECURE_SETTINGS） |
| `setStateLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1142`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1142) | INPUT_STATE 变更 |
| `registerCallback` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1422`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1422) | 管理器级回调注册 |
| `notifyInputAddedLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:981`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L981) | RemoteCallbackList 广播范式 |
| `notifyCurrentChannelInfosUpdatedLocked` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1055`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L1055) | 按 ACCESS_TUNED_INFO 裁剪 |
| `UserState` 类 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3257`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3257) | 多用户隔离的实体 |
| `resolveCallingUserId` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:758`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L758) | handleIncomingUser 统一转换 |
| `getSessionStateLocked`（UID 鉴权） | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:729`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L729) | token 非凭证、UID 才是 |
| `switchUser` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:521`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L521) | 切用户释放会话并重建列表 |
| `startUser` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:484`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L484) | 仅当前用户的子 profile 可后台启动 |
| `removeUser` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:630`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L630) | 清空该用户全部状态 |
| `ServiceCallback.addHardwareInput` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:3718`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L3718) | 硬件 input 唯一注册入口 |
| `HardwareListener` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:4511`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L4511) | HDMI/HAL 事件回流 TIF |
| `BinderService.acquireTvInputHardware` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:2417`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2417) | 硬件占用入口（TV_INPUT_HARDWARE） |
| `MessageHandler` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:4387`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L4387) | IoThread 上的 DB/延迟任务 |
| `MSG_LOG_WATCH_START` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:4411`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L4411) | watch log 半条记录（start） |
| `BinderService.dump` | [`frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:2940`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java#L2940) | 唯一运行时观测面（dumpsys tv_input） |
| `TvInputInfo.Builder` | [`frameworks/base/media/java/android/media/tv/TvInputInfo.java:675`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L675) | 元数据构造器 |
| `TvInputInfo.build` | [`frameworks/base/media/java/android/media/tv/TvInputInfo.java:927`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L927) | id/type/isHardwareInput 三分支 |
| HDMI 端口 ID 回填 | [`frameworks/base/media/java/android/media/tv/TvInputInfo.java:948`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L948) | TvInputHardwareInfo → HdmiDeviceInfo.hardwarePort |
| `parseServiceMetadata` | [`frameworks/base/media/java/android/media/tv/TvInputInfo.java:995`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L995) | 读 XML meta-data |
| `getTunerCount` | [`frameworks/base/media/java/android/media/tv/TvInputInfo.java:379`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputInfo.java#L379) | 只有 tuner 数，没有 channel 数 |
| `TvInputService.SERVICE_INTERFACE` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:101`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L101) | "android.media.tv.TvInputService" |
| `TvInputService.SERVICE_META_DATA` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:109`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L109) | "android.media.tv.input" |
| `ServiceStub DO_CREATE_SESSION` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:2910`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L2910) | TIS 侧异步建会话 |
| `onCreateSession` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:351`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L351) | TIS 实现扩展点 |
| `Session.onSetSurface` | [`frameworks/base/media/java/android/media/tv/TvInputService.java:1368`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputService.java#L1368) | 渲染接管的抽象点 |
| `ITvInputSessionWrapper` | [`frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java:43`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/ITvInputSessionWrapper.java#L43) | HandlerCaller 异步化，规避死锁 |
| `TvInputManager.createSession` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:2491`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2491) | 客户端 API |
| `TvInputManager.createSessionInternal` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:2573`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2573) | seq 分配与 record 登记 |
| `TvInputManager.Session` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:2953`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2953) | 客户端会话句柄 |
| `Session.setSurface` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:3070`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3070) | 转发 setSurface |
| `Session.tune` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:3139`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L3139) | 清元数据后转发 tune |
| `Session.releaseInternal` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:4010`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L4010) | 客户端侧 channel dispose |
| `TvInputCallback` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:1508`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L1508) | 管理器级回调基类 |
| `TvInputManager.registerCallback` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:2279`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2279) | 加入 mCallbackRecords |
| `mService.registerCallback(managerCallback)` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:2125`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L2125) | 构造时一次性注册 |
| `ITvInputClient.Stub.onSessionCreated` | [`frameworks/base/media/java/android/media/tv/TvInputManager.java:1676`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvInputManager.java#L1676) | 按 seq 找回 record |
| `TvView.tune` | [`frameworks/base/media/java/android/media/tv/TvView.java:352`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L352) | H-FLOW03-TO-TIF 落点 |
| `mTvInputManager.createSession`（tune 分支） | [`frameworks/base/media/java/android/media/tv/TvView.java:384`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L384) | FLOW-03 → TIF 的唯一调用 |
| `MySessionCallback.onSessionCreated` | [`frameworks/base/media/java/android/media/tv/TvView.java:1377`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L1377) | 丢弃过期 callback |
| `TvView.surfaceCreated` | [`frameworks/base/media/java/android/media/tv/TvView.java:139`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/TvView.java#L139) | Surface 后到的补挂路径 |
| `TvProvider` 类 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:88`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L88) | ContentProvider 实现 |
| `DATABASE_VERSION = 40` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:92`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L92) | tv.db schema 版本 |
| `channels` 建表 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:840`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L840) | 频道表（含 UNIQUE 复合键） |
| `programs` 建表 + 复合外键 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:885`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L885) | EPG 主表，随频道级联删 |
| `watched_programs` 建表 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:937`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L937) | 观看记录表 |
| `recorded_programs` 建表 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:961`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L961) | 录制表，频道删除时 SET NULL |
| `insert`（URI 分派） | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1528`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1528) | EPG 写入入口 |
| `insertChannel` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1568`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1568) | 盖 owner + 拦系统列 |
| `insertProgram` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1588`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1588) | 允许 ACCESS_ALL_EPG_DATA 指定 owner |
| `insertWatchedProgram` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1609`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1609) | watch log 两段式写 |
| `query` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1473`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1473) | EPG 读取入口 |
| `createSqlParams` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1884`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1884) | 子查询禁令 + 包隔离 + URI 参数 |
| `Channels._COUNT` 投影 | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:182`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L182) | 频道数的真实来源 |
| `callerHasReadTvListingsPermission` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:2180`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L2180) | READ_TV_LISTINGS 放宽判据 |
| `callerHasAccessAllEpgDataPermission` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:2185`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L2185) | 跨包读写判据 |
| `blockIllegalAccessToChannelsSystemColumns` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:2226`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L2226) | LOCKED/BROWSABLE 系统列保护 |
| `WatchLogHandler` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:2421`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L2421) | 半条记录归并 |
| `scheduleEpgDataCleanup` | [`packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java:1245`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/TvProvider.java#L1245) | 起 EPG 清理服务 |
| `EpgDataCleanupService` | [`packages/providers/TvProvider/src/com/android/providers/tv/EpgDataCleanupService.java:34`](../../../../../AOSP/aosp/packages/providers/TvProvider/src/com/android/providers/tv/EpgDataCleanupService.java#L34) | 按资源上限裁剪历史 |
| `TvInputHardwareManager` 类 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:86`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L86) | implements TvInputHal.Callback |
| `TvInputHal.Callback` 接口 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java:51`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHal.java#L51) | HAL 事件五方法 |
| `acquireHardware` 优先级比较 | [`frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java:490`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/TvInputHardwareManager.java#L490) | isHigherPriority 抢占判定 |
| `Tuner.requestFrontend` | [`frameworks/base/media/java/android/media/tv/tuner/Tuner.java:1371`](../../../../../AOSP/aosp/frameworks/base/media/java/android/media/tv/tuner/Tuner.java#L1371) | TIS 进程侧发起（非 TIF） |
| `TunerResourceManagerService.requestFrontend` | [`frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java:286`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/tv/tunerresourcemanager/TunerResourceManagerService.java#L286) | TIF-02 的仲裁入口 |
| `BIND_TV_INPUT` 权限定义 | [`frameworks/base/core/res/AndroidManifest.xml:5390`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5390) | signature\|privileged |
| `TV_INPUT_HARDWARE` 权限定义 | [`frameworks/base/core/res/AndroidManifest.xml:2757`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L2757) | signature\|privileged\|vendorPrivileged |
| `ACCESS_TUNER_INFO`/`ACCESS_TUNED_INFO` 定义 | [`frameworks/base/core/res/AndroidManifest.xml:7729`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L7729) | 当前 tuned 信息可见性 |
| `TUNER_RESOURCE_ACCESS` 权限定义 | [`frameworks/base/core/res/AndroidManifest.xml:5447`](../../../../../AOSP/aosp/frameworks/base/core/res/AndroidManifest.xml#L5447) | 查 client 优先级所需 |
| `READ_TV_LISTINGS`（dangerous） | [`packages/providers/TvProvider/AndroidManifest.xml:23`](../../../../../AOSP/aosp/packages/providers/TvProvider/AndroidManifest.xml#L23) | 三方读 EPG 的唯一公开权限 |
| `provider writePermission` | [`packages/providers/TvProvider/AndroidManifest.xml:70`](../../../../../AOSP/aosp/packages/providers/TvProvider/AndroidManifest.xml#L70) | WRITE_EPG_DATA 挂载点 |
| `Context.TV_INPUT_SERVICE = "tv_input"` | [`frameworks/base/core/java/android/content/Context.java:5848`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/Context.java#L5848) | 服务名 |
| `SystemServiceRegistry` TV 服务注册 | [`frameworks/base/core/java/android/app/SystemServiceRegistry.java:995`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/SystemServiceRegistry.java#L995) | 客户端 TvInputManager 构造 |
| `TifTuneState` 枚举 | [`frameworks/proto_logging/stats/enums/stats/tv/tif_enums.proto:28`](../../../../../AOSP/aosp/frameworks/proto_logging/stats/enums/stats/tv/tif_enums.proto#L28) | CREATED/SURFACE_*/RELEASED 等 |
