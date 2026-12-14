---
doc_id: 03-sdp-negotiation
title: SDP 协商状态机
owner: pc-negotiation
status: done
confidence: high
generated_at: 2026-12-14
---

# SDP 协商状态机

## 一句话定位

`SdpOfferAnswerHandler` 是 PeerConnection 上唯一负责「把 JS/应用层的 offer/answer 意图翻译成 SDP 结构化对象、推进 `signaling_state_`、并把 m= 行推给传输层」的对象；它自己不做连通性检查，只负责把"声明"变成"配置"。

## 主时序图

下图是「收到一个 answer」的完整路径，也就是本节任务里要求回答的那条链。线程标注：`[S]` = signaling thread，`[N]` = network thread，`[S→N 阻塞]` = `network_thread_->BlockingCall()`。

```mermaid
sequenceDiagram
    participant App as 应用线程
    participant PC as PeerConnection
    participant SOAH as SdpOfferAnswerHandler
    participant OC as OperationsChain
    participant RDO as RemoteDescriptionOperation
    participant JTC as JsepTransportController
    participant T as JsepTransport / ICE

    App->>PC: SetRemoteDescription(desc, observer)
    Note over PC: CheckValidSetDescription<br/>desc->RelinquishThreadOwnership()
    PC->>PC: RunOnSignalingThread(...)  [S]
    PC->>SOAH: SetRemoteDescription(desc, observer)  [S]
    SOAH->>OC: ChainOperation(lambda)  [S]
    OC-->>SOAH: 若链空则立即执行 lambda
    SOAH->>SOAH: DoSetRemoteDescription(make_unique<RemoteDescriptionOperation>)
    Note over SOAH: HaveSessionError → MaybeRollback → ReportOfferAnswerUma<br/>→ FillInMissingRemoteMids → IsDescriptionValid
    SOAH->>SOAH: ApplyRemoteDescription(operation)
    SOAH->>RDO: ReplaceRemoteDescriptionAndCheckError()
    RDO->>SOAH: ReplaceRemoteDescription()  [S]
    SOAH->>JTC: SetRemoteDescription(type, local, remote)  [S→N 阻塞]
    Note over JTC: ApplyDescription_n → ValidateAndMaybeUpdateBundleGroups<br/>→ MaybeCreateJsepTransport → HandleBundledContent<br/>→ SetRemoteJsepTransportDescription
    JTC->>T: SetRemoteIceParameters / NegotiateAndSetDtlsParameters  [N]
    JTC-->>SOAH: TransportStateSnapshot
    SOAH->>RDO: UpdateChannels()  (UpdateTransceiversAndDataChannels)
    SOAH->>RDO: UpdateSessionState()  (PushdownMediaDescription)
    SOAH->>SOAH: ChangeSignalingState(kAnswer, CS_REMOTE) ⇒ kStable  [S]
    SOAH->>SOAH: SetRemoteDescriptionPostProcess(was_answer=true)
    SOAH-->>App: observer->OnSetRemoteDescriptionComplete(error)
    Note over RDO: ~RemoteDescriptionOperation 也调用<br/>operations_chain_callback_() 推进队列
```

## 关键数据结构

下表所有行号均为本 commit（`66bfea4895`）实测。

| 类/结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `SdpOfferAnswerHandler` | [sdp_offer_answer.h:90](../../../webrtc/pc/sdp_offer_answer.h#L90) | 协商总控；实现 `SdpStateProvider`，持有 `signaling_state_` |
| `signaling_state_` | [sdp_offer_answer.h:709-710](../../../webrtc/pc/sdp_offer_answer.h#L709-L710) | 唯一的状态机字段，初始 `kStable`，`RTC_GUARDED_BY(signaling_thread())` |
| `SdpStateProvider` | [sdp_state_provider.h:28](../../../webrtc/pc/sdp_state_provider.h#L28) | handler 对外暴露状态的接口（给 `WebRtcSessionDescriptionFactory` 用） |
| `PeerConnectionSdpMethods` | [peer_connection_internal.h:64](../../../webrtc/pc/peer_connection_internal.h#L64) | handler 反向调用 PeerConnection 的内部接口（`pc_` 成员） |
| `SdpOfferAnswerHandler::RemoteDescriptionOperation` | [sdp_offer_answer.cc:1404-1651](../../../webrtc/pc/sdp_offer_answer.cc#L1404-L1651) | 一次 SRD 的状态载体 + 错误收集器 + observer 通知器 |
| `RemoteDescriptionOperation::MaybeRollback` | [sdp_offer_answer.cc:1460-1483](../../../webrtc/pc/sdp_offer_answer.cc#L1460-L1483) | implicit rollback 与显式 rollback 的判定入口 |
| `CreateSessionDescriptionObserverOperationWrapper` | [sdp_offer_answer.cc:1719](../../../webrtc/pc/sdp_offer_answer.cc#L1719) | 把 CreateOffer/CreateAnswer 的异步回调转成 Operation 完成 |
| `ImplicitCreateSessionDescriptionObserver` | [sdp_offer_answer.cc:1655](../../../webrtc/pc/sdp_offer_answer.cc#L1655) | 无参 `SetLocalDescription()` 的内部 CreateOffer/CreateAnswer |
| `SetSessionDescriptionObserverAdapter` | [sdp_offer_answer.cc:1827](../../../webrtc/pc/sdp_offer_answer.cc#L1827) | 老 API（`SetSessionDescriptionObserver`）→ 新 API 的桥 |
| `LocalIceCredentialsToReplace` | [sdp_offer_answer.cc:1863-1910](../../../webrtc/pc/sdp_offer_answer.cc#L1863-L1910) | 实现规范里的 `[[LocalIceCredentialsToReplace]]` slot |
| `OperationsChain` | [operations_chain.h:114](../../../webrtc/rtc_base/operations_chain.h#L114) | 串行化 CreateOffer/SLD/SRD/AddIceCandidate |
| `SdpType` | [jsep.h:188](../../../webrtc/api/jsep.h#L188) | `kOffer / kPrAnswer / kAnswer / kRollback` |
| `SessionDescriptionInterface` | [jsep.h:224](../../../webrtc/api/jsep.h#L224) | SDP 的 API 层句柄，带 `SequenceChecker` 归属 |
| `SessionDescription` | [session_description.h:592](../../../webrtc/pc/session_description.h#L592) | 结构化 SDP：`contents()` / `transport_infos()` / `groups()` |
| `ContentInfo` | [session_description.h:498](../../../webrtc/pc/session_description.h#L498) | 一条 m= 行（`mid` / `rejected` / `media_description`） |
| `MediaContentDescription` | [session_description.h:55](../../../webrtc/pc/session_description.h#L55) | m= 行的媒体部分（codecs、direction、rtp_header_extensions） |
| `ContentGroup` | [session_description.h:542](../../../webrtc/pc/session_description.h#L542) | `a=group:BUNDLE` 的载体 |
| `MediaSessionDescriptionFactory` | [media_session.h:41](../../../webrtc/pc/media_session.h#L41) | 唯一真正生成 SDP 的工厂（**注意：本版本没有 `MediaSession` 类**） |
| `MediaSessionOptions` | [media_options.h:95](../../../webrtc/pc/media_options.h#L95) | 一次 offer/answer 的全局选项 + 逐 m= 的 options 列表 |
| `MediaDescriptionOptions` | [media_options.h:49](../../../webrtc/pc/media_options.h#L49) | 单条 m= 的配方（mid / direction / stopped / sender_options） |
| `WebRtcSessionDescriptionFactory` | [webrtc_session_description_factory.cc:201](../../../webrtc/pc/webrtc_session_description_factory.cc#L201) | 加证书/`o=` 版本号，调 `MediaSessionDescriptionFactory` |
| `BundleManager` | [jsep_transport_collection.h:45](../../../webrtc/pc/jsep_transport_collection.h#L45) | BUNDLE 组状态 + rollback（`stable_bundle_groups_`） |
| `JsepTransportController` | [jsep_transport_controller.h:73](../../../webrtc/pc/jsep_transport_controller.h#L73) | SDP → JsepTransport 的落地层 |
| `JsepTransport` | [jsep_transport.h:74](../../../webrtc/pc/jsep_transport.h#L74) | 一条（或一 BUNDLE 组）ICE+DTLS+RTP 的容器 |

## 逐步走查

### A. 入口映射：4 个 API 方法怎么落到 handler

1. **api 层契约**。`PeerConnectionInterface` 声明 `SignalingState` 六个值的顺序见 [peer_connection_interface.h:199-207](../../../webrtc/api/peer_connection_interface.h#L199-L207)；四个方法分别声明在 [peer_connection_interface.h:1017](../../../webrtc/api/peer_connection_interface.h#L1017)（`CreateOffer`）、[peer_connection_interface.h:1036](../../../webrtc/api/peer_connection_interface.h#L1036) 与 [peer_connection_interface.h:1053](../../../webrtc/api/peer_connection_interface.h#L1053)（两组 `SetLocalDescription`）、[peer_connection_interface.h:1065](../../../webrtc/api/peer_connection_interface.h#L1065)（`SetRemoteDescription`）、[peer_connection_interface.h:1119](../../../webrtc/api/peer_connection_interface.h#L1119)（`AddIceCandidate`）。注意 `SetLocalDescription`/`SetRemoteDescription` 每个都有**两组**：一组吃 `absl::AnyInvocable`/`scoped_refptr<XxxObserverInterface>`（新、同步通知），一组吃 `SetSessionDescriptionObserver*`（老、post 通知）。

2. **`SetLocalDescription` 的四个重载（[peer_connection.cc:1495](../../../webrtc/pc/peer_connection.cc#L1495) ~ [peer_connection.cc:1535](../../../webrtc/pc/peer_connection.cc#L1535)）**，这里必须分清哪个是 interface 实现、哪个只是内部转发：

   - [peer_connection.cc:1495-1508](../../../webrtc/pc/peer_connection.cc#L1495-L1508)：`SetLocalDescription(SetSessionDescriptionObserver*, SessionDescriptionInterface*)`，**这是 interface override**（老 API）。它先 `CheckValidSetDescription`，再 `RunOnSignalingThread` 跳到 signaling thread，然后调 handler 的「observer + desc」重载。
   - [peer_connection.cc:1511-1522](../../../webrtc/pc/peer_connection.cc#L1511-L1522)：`SetLocalDescription(unique_ptr<SessionDescriptionInterface>, scoped_refptr<SetLocalDescriptionObserverInterface>)`，**这也是 interface override**（新 API）。源码注释明写 `// This method bypasses the proxy, so can be called from any thread.`，所以它必须自己 `RunOnSignalingThread`。
   - [peer_connection.cc:1524-1529](../../../webrtc/pc/peer_connection.cc#L1524-L1529)：`SetLocalDescription(SetSessionDescriptionObserver*)`，**interface override**，但它**不做线程跳转**，直接 `RTC_DCHECK_RUN_ON(signaling_thread())`。
   - [peer_connection.cc:1531-1535](../../../webrtc/pc/peer_connection.cc#L1531-L1535)：`SetLocalDescription(scoped_refptr<SetLocalDescriptionObserverInterface>)`，同上，无 desc 的自推导版本。
   - 关键点：**PeerConnection 上并没有"内部重载"**，四个全是 override（[peer_connection.h:219-228](../../../webrtc/pc/peer_connection.h#L219-L228) 全部标 `override`）。真正的「内部重载」在 handler 侧：[sdp_offer_answer.cc:2166](../../../webrtc/pc/sdp_offer_answer.cc#L2166)（observer+desc）、[sdp_offer_answer.cc:2206](../../../webrtc/pc/sdp_offer_answer.cc#L2206)（desc+observer）、[sdp_offer_answer.cc:2236](../../../webrtc/pc/sdp_offer_answer.cc#L2236)（仅老 observer，转成 adapter）、[sdp_offer_answer.cc:2246](../../../webrtc/pc/sdp_offer_answer.cc#L2246)（仅新 observer，自己 CreateOffer/CreateAnswer）。**这一层才是重载归一化发生的地方。**

3. **`RunOnSignalingThread` 的语义**决定了「从哪个线程调用」：见 [peer_connection.cc:3329-3336](../../../webrtc/pc/peer_connection.cc#L3329-L3336)，当前线程是 signaling thread 就**同步执行**，否则 `PostTask` 异步。所以老 API 从别的线程调 = 异步；新 API 从 signaling thread 调 = 同步。

4. **`CheckValidSetDescription`** 见 [peer_connection.cc:418-434](../../../webrtc/pc/peer_connection.cc#L418-L434)：observer 为空 → 直接返回 false；desc 为空 → post 一个失败；最后调 `desc->RelinquishThreadOwnership()` 把 `SessionDescriptionInterface` 的 `SequenceChecker` 解开（实现见 [jsep.cc:207](../../../webrtc/api/jsep.cc#L207)）。**这就是为什么 desc 可以跨线程传。**

5. **`CreateOffer`** 没有 desc 参数，直接转发：[peer_connection.cc:1483-1487](../../../webrtc/pc/peer_connection.cc#L1483-L1487) → [sdp_offer_answer.cc:2112-2164](../../../webrtc/pc/sdp_offer_answer.cc#L2112-L2164)。

6. **`AddIceCandidate`** 三个重载在 [peer_connection.cc:1674-1723](../../../webrtc/pc/peer_connection.cc#L1674-L1723)。只有 `bool AddIceCandidate(const IceCandidate*)` 是**同步、不经 OperationsChain** 的（走 [sdp_offer_answer.cc:3726-3733](../../../webrtc/pc/sdp_offer_answer.cc#L3726-L3733)）；另外两个都 `ChainOperation`（[sdp_offer_answer.cc:3781-3840](../../../webrtc/pc/sdp_offer_answer.cc#L3781-L3840)）。API 层自己也承认旧签名不合规，见 [peer_connection_interface.h:1115-1119](../../../webrtc/api/peer_connection_interface.h#L1115-L1119) 的 TODO。

### B. `signaling_state_` 到底在哪里被改

7. 全文件只有**一处**真正写 `signaling_state_`：[sdp_offer_answer.cc:3932](../../../webrtc/pc/sdp_offer_answer.cc#L3932)，在 `ChangeSignalingState(SignalingState)` 里（[sdp_offer_answer.cc:3921-3940](../../../webrtc/pc/sdp_offer_answer.cc#L3921-L3940)）。它先比较旧值（[sdp_offer_answer.cc:3925-3927](../../../webrtc/pc/sdp_offer_answer.cc#L3925-L3927) 相同就直接 return true），写完后同步 tracer（[sdp_offer_answer.cc:3933-3935](../../../webrtc/pc/sdp_offer_answer.cc#L3933-L3935)）再 `pc_->RunWithObserver` 发 `OnSignalingChange`（[sdp_offer_answer.cc:3936-3939](../../../webrtc/pc/sdp_offer_answer.cc#L3936-L3939)）。

8. 类型→状态映射在 `ChangeSignalingState(SdpType, ContentSource)`（[sdp_offer_answer.cc:3942-3962](../../../webrtc/pc/sdp_offer_answer.cc#L3942-L3962)）：
   - `kOffer + CS_LOCAL → kHaveLocalOffer`；`kOffer + CS_REMOTE → kHaveRemoteOffer`
   - `kPrAnswer + CS_LOCAL → kHaveLocalPrAnswer`；`kPrAnswer + CS_REMOTE → kHaveRemotePrAnswer`
   - `kAnswer → kStable`（不区分 local/remote）
   - `kRollback` 落到 `RTC_DCHECK_NOTREACHED()`（[sdp_offer_answer.cc:3957-3961](../../../webrtc/pc/sdp_offer_answer.cc#L3957-L3961)）——**rollback 必须走 `ChangeSignalingState(kStable)` 直调**，不能走这个重载。

9. 所有调用点（grep 实证，共 5 处有效）：
   - [sdp_offer_answer.cc:2093](../../../webrtc/pc/sdp_offer_answer.cc#L2093) `Close()` → `kClosed`
   - [sdp_offer_answer.cc:2524](../../../webrtc/pc/sdp_offer_answer.cc#L2524) `ApplyLocalDescription` 末尾
   - [sdp_offer_answer.cc:2772](../../../webrtc/pc/sdp_offer_answer.cc#L2772) `ApplyRemoteDescription` 中部
   - [sdp_offer_answer.cc:3989](../../../webrtc/pc/sdp_offer_answer.cc#L3989) `UpdateSessionState` 的**错误分支**
   - [sdp_offer_answer.cc:4268](../../../webrtc/pc/sdp_offer_answer.cc#L4268) `Rollback` 末尾 → `kStable`

10. 合法性检查在 `ExpectSetLocalDescription`（[sdp_offer_answer.cc:5157-5167](../../../webrtc/pc/sdp_offer_answer.cc#L5157-L5167)）与 `ExpectSetRemoteDescription`（[sdp_offer_answer.cc:5169-5179](../../../webrtc/pc/sdp_offer_answer.cc#L5169-L5179)），由 `ValidateSessionDescription` 开头调用（[sdp_offer_answer.cc:4680-4686](../../../webrtc/pc/sdp_offer_answer.cc#L4680-L4686)）。这两张表就是 JSEP 的状态表：local offer 只允许 `kStable`/`kHaveLocalOffer`；local answer 只允许 `kHaveRemoteOffer`/`kHaveLocalPrAnswer`；remote offer 只允许 `kStable`/`kHaveRemoteOffer`；remote answer 只允许 `kHaveLocalOffer`/`kHaveRemotePrAnswer`。

### C. 三个"看起来像实现细节其实决定行为"的机制

**(a) implicit rollback** — 在 `RemoteDescriptionOperation::MaybeRollback`：

11. [sdp_offer_answer.cc:1460-1483](../../../webrtc/pc/sdp_offer_answer.cc#L1460-L1483)。触发条件四个必须同时成立：`type_ == kOffer`、`unified_plan_`、`configuration()->enable_implicit_rollback`、`signaling_state() == kHaveLocalOffer`。此时它对**新的 remote offer** 先做一次 `Rollback(type_)`（[peer_connection_interface.h:1470](../../../webrtc/api/peer_connection_interface.h#L1470)），把本地那个还没发出去的 offer 撤掉，然后**继续**用新 offer 往下走（`return !ok()`，成功时返回 false 表示"不是终态"）。配置项默认 false，见 [peer_connection_interface.h:672-673](../../../webrtc/api/peer_connection_interface.h#L672-L673)。
12. 显式 rollback 走 `type_ == kRollback` 分支（[peer_connection_interface.h:1476-1482](../../../webrtc/api/peer_connection_interface.h#L1476-L1482)）：Unified Plan 调 `Rollback`，Plan B 直接 `Unsupported("Rollback not supported in Plan B")`。
13. `Rollback` 本体在 [sdp_offer_answer.cc:4120-4307](../../../webrtc/pc/sdp_offer_answer.cc#L4120-L4307)。它**第一件事就是查状态**（[sdp_offer_answer.cc:4122-4129](../../../webrtc/pc/sdp_offer_answer.cc#L4122-L4129)）：只有 `kHaveLocalOffer`/`kHaveRemoteOffer` 合法，否则返回 `INVALID_STATE`——这条错误**不会**变成 session error。
14. Rollback 的实质：遍历 `transceivers()->StableStates()`（[sdp_offer_answer.cc:4148](../../../webrtc/pc/sdp_offer_answer.cc#L4148)）反向恢复 `fired_direction`/`remote_stream_ids`/`mid`/`mline_index`，把网络线程任务（拆 channel、`SetSsrcTask(nullopt)`）批量塞进 `ScopedOperationsBatcher`（[sdp_offer_answer.cc:4146](../../../webrtc/pc/sdp_offer_answer.cc#L4146)），最后 `transport_controller_s()->MakeRollbackTask()`（[sdp_offer_answer.cc:4248](../../../webrtc/pc/sdp_offer_answer.cc#L4248)）**放在最后一个**——注释 [sdp_offer_answer.cc:4241-4247](../../../webrtc/pc/sdp_offer_answer.cc#L4241-L4247) 说明了原因：它可能销毁别的任务还要用的 transport。
15. 收尾：`DiscardStableStates()`、清空 pending 描述（[sdp_offer_answer.cc:4265-4267](../../../webrtc/pc/sdp_offer_answer.cc#L4265-L4267)）、`ChangeSignalingState(kStable)`（[sdp_offer_answer.cc:4268](../../../webrtc/pc/sdp_offer_answer.cc#L4268)）；只有 `desc_type == kRollback`（显式）才补发 negotiationneeded（[sdp_offer_answer.cc:4301-4305](../../../webrtc/pc/sdp_offer_answer.cc#L4301-L4305)），implicit 的情况依赖 SRD 后续自己触发。传输层侧是 `RollbackTransports_n`（[jsep_transport_controller.cc:616-631](../../../webrtc/pc/jsep_transport_controller.cc#L616-L631)），里面 `bundles_.Rollback()` + `transports_.RollbackTransports()`，并且如果没有活着的 transport 就把 `ice_role_initialized_` 复位（[jsep_transport_controller.cc:627-630](../../../webrtc/pc/jsep_transport_controller.cc#L627-L630)）。

**(b) pranswer / rollback 的合法性检查**：

16. pranswer 与 answer 在 `ValidateSessionDescription` 里**共用**同一套 m= 数量/顺序校验（[sdp_offer_answer.cc:4754-4765](../../../webrtc/pc/sdp_offer_answer.cc#L4754-L4765)）：`MediaSectionsHaveSameCount` + `MediaSectionsInSameOrder`，失败即 `kMlineMismatchInAnswer`。subsequent offer 则只校验顺序（[sdp_offer_answer.cc:4766-4790](../../../webrtc/pc/sdp_offer_answer.cc#L4766-L4790)）。
17. Unified Plan 下额外校验 direction（[sdp_offer_answer.cc:4818-4827](../../../webrtc/pc/sdp_offer_answer.cc#L4818-L4827) `VerifyDirectionsInAnswer`），但这**受 field trial 控制**：只有 `WebRTC-EnforceTransceiverDirection` 没被 disable 时才真的抛错（[sdp_offer_answer.cc:4823-4826](../../../webrtc/pc/sdp_offer_answer.cc#L4823-L4826)）。也就是说默认行为下 direction 不匹配只是被容忍。
18. 还有一条专门的 remote answer 校验：`VerifySframeInAnswer`（[sdp_offer_answer.cc:4832-4840](../../../webrtc/pc/sdp_offer_answer.cc#L4832-L4840)），remote answer 不许在 local offer 没写 `a=sframe` 的 m= 上新引入它。

**(c) Unified Plan 的 m= 复用与 MID 分配**：

19. **生成的 offer 侧**：`GetOptionsForUnifiedPlanOffer`（[sdp_offer_answer.cc:5410-5551](../../../webrtc/pc/sdp_offer_answer.cc#L5410-L5551)）。它先用 `recycleable_mline_indices` 收集可复用的槽位（[sdp_offer_answer.cc:5425](../../../webrtc/pc/sdp_offer_answer.cc#L5425)、[sdp_offer_answer.cc:5455](../../../webrtc/pc/sdp_offer_answer.cc#L5455)、[sdp_offer_answer.cc:5469](../../../webrtc/pc/sdp_offer_answer.cc#L5469)），第一轮按 index 对齐 `local_contents`/`remote_contents` 生成占位 m=，第二轮（[sdp_offer_answer.cc:5521-5545](../../../webrtc/pc/sdp_offer_answer.cc#L5521-L5545)）才把「新加且未关联」的 transceiver 塞进复用槽或追加到末尾，MID 由 `mid_generator_.GenerateString()` 产生。这里有个反直觉的副作用：**CreateOffer 会改 transceiver 状态**——`set_mline_index(i)`（[sdp_offer_answer.cc:5480](../../../webrtc/pc/sdp_offer_answer.cc#L5480)、[sdp_offer_answer.cc:5542](../../../webrtc/pc/sdp_offer_answer.cc#L5542)），注释 [sdp_offer_answer.cc:5475-5479](../../../webrtc/pc/sdp_offer_answer.cc#L5475-L5479) 承认这是不得已。
20. MID 分配器是 `UniqueStringGenerator mid_generator_`（[sdp_offer_answer.h:734-736](../../../webrtc/pc/sdp_offer_answer.h#L734-L736)），它在 `UpdateTransceiversAndDataChannels` 里用 `AddKnownId` 学习所有见过的 mid（[sdp_offer_answer.cc:4882](../../../webrtc/pc/sdp_offer_answer.cc#L4882)），保证不复用旧 MID。
21. **解析进来的 offer 缺 `a=mid`**：`FillInMissingRemoteMids`（[sdp_offer_answer.cc:5181-5223](../../../webrtc/pc/sdp_offer_answer.cc#L5181-L5223)）按三级兜底：本地同位 m= 的 mid → 上一版远端同位 m= 的 mid → 现生成一个（[sdp_offer_answer.cc:5199-5209](../../../webrtc/pc/sdp_offer_answer.cc#L5199-L5209)）。**这是在 `IsDescriptionValid` 之前**调用的（[sdp_offer_answer.cc:3646](../../../webrtc/pc/sdp_offer_answer.cc#L3646)），否则 mid 校验必挂。
22. **transceiver 与 m= 的绑定**：`UpdateTransceiversAndDataChannels`（[sdp_offer_answer.cc:4845-4964](../../../webrtc/pc/sdp_offer_answer.cc#L4845-L4964)）逐 m= 调 `AssociateTransceiver`，然后 `MaybeCreateTransceiverChannel`（[sdp_offer_answer.cc:5113-5135](../../../webrtc/pc/sdp_offer_answer.cc#L5113-L5135)）在 network 线程建 Voice/VideoChannel，`transport_lookup` 回调就是 `GetRtpTransport(mid)`。注意 `UpdateTransceiversAndDataChannels` 第一件事是检查 max-bundle 却没有 BUNDLE 组就报错（[sdp_offer_answer.cc:4857-4869](../../../webrtc/pc/sdp_offer_answer.cc#L4857-L4869)）。
23. `GetMediaDescriptionOptionsForTransceiver`（[sdp_offer_answer.cc:1076-1149](../../../webrtc/pc/sdp_offer_answer.cc#L1076-L1149)）是「应用层 transceiver → m= 配方」的真正翻译层：direction、`codec_preferences`、header extensions、sender track_id/stream_ids、RID/Simulcast 全在这里进 `MediaDescriptionOptions`。MSID 的取舍规则写在注释 [sdp_offer_answer.cc:1093-1099](../../../webrtc/pc/sdp_offer_answer.cc#L1093-L1099)：**只有 send 方向（或曾经发过）才带 MSID**。

### D. `MediaSessionDescriptionFactory`：配方 → 真正的 SDP

24. 入口 `CreateOfferOrError`（[media_session.cc:806-931](../../../webrtc/pc/media_session.cc#L806-L931)）：按 `media_description_options` 逐条 `AddRtpContentForOffer`（[media_session.cc:1299 起](../../../webrtc/pc/media_session.cc#L1299)）/`AddDataContentForOffer`（[media_session.cc:1369](../../../webrtc/pc/media_session.cc#L1369)）/`AddUnsupportedContentForOffer`，最后在同函数里拼 `a=group:BUNDLE`（[media_session.cc:877-909](../../../webrtc/pc/media_session.cc#L877-L909)）并调 `UpdateTransportInfoForBundle`，然后设 `msid_signaling` 位（Unified Plan 同时发 `a=msid` 和 `a=ssrc`，[media_session.cc:911-924](../../../webrtc/pc/media_session.cc#L911-L924)）。
25. codec 协商在 `CodecVendor`（[codec_vendor.h:56](../../../webrtc/pc/codec_vendor.h#L56)）里做：`GetNegotiatedCodecsForOffer` / `GetNegotiatedCodecsForAnswer`。`AddRtpContentForOffer` 调前者（[media_session.cc:1322](../../../webrtc/pc/media_session.cc#L1322)），`AddRtpContentForAnswer`（[media_session.cc:1448](../../../webrtc/pc/media_session.cc#L1448)）调后者（[media_session.cc:1494](../../../webrtc/pc/media_session.cc#L1494)）并把 `offer_rtd`/`answer_rtd` 一起传进去。**SDP 生成阶段只决定「哪些 codec 上 m= 行」，真正 `a=fmtp` 的参数字典来自 `Codec::params`**。
26. `a=fmtp` 的序列化/解析都在 `api/webrtc_sdp.cc`：写是 `AddFmtpLine`（[webrtc_sdp.cc:1072-1083](../../../webrtc/api/webrtc_sdp.cc#L1072-L1083)）+ `WriteFmtpHeader`（[webrtc_sdp.cc:1042](../../../webrtc/api/webrtc_sdp.cc#L1042)）；读是 `ParseFmtpAttributes`（[webrtc_sdp.cc:2095](../../../webrtc/api/webrtc_sdp.cc#L2095)），直接把参数灌进 `codec.params`。
27. answer 侧的 rejected 判定在 `AddRtpContentForAnswer` 里集中一次算完：`stopped || offer 里就 rejected || 没有可用媒体 codec || 协议不支持`（[media_session.cc:1557-1560](../../../webrtc/pc/media_session.cc#L1557-L1560)）。这解释了为什么 answer 里出现 `m=... 0`。
28. 证书就绪是异步的：`WebRtcSessionDescriptionFactory::CreateOffer`（[webrtc_session_description_factory.cc:201-231](../../../webrtc/pc/webrtc_session_description_factory.cc#L201-L231)）在 `CERTIFICATE_WAITING` 时把请求**排队**，就绪后由 `FailPendingRequests`/内部流程统一放行。这就是 `CreateOffer` 的 observer 可能晚于返回才被调用的原因。
29. ICE 重启用例从这一层注入：`InternalCreateOffer` 会看 `sdp_info_->NeedsIceRestart(mid)`（[webrtc_session_description_factory.cc:282](../../../webrtc/pc/webrtc_session_description_factory.cc#L282)）置 `transport_options.ice_restart`；`InternalCreateAnswer` 看 `IceRestartPending(mid)`（[webrtc_session_description_factory.cc:336](../../../webrtc/pc/webrtc_session_description_factory.cc#L336)）。两者分别对应 [sdp_offer_answer.cc:4343-4345](../../../webrtc/pc/sdp_offer_answer.cc#L4343-L4345) 和 [sdp_offer_answer.cc:4336-4341](../../../webrtc/pc/sdp_offer_answer.cc#L4336-L4341)。

### E. 协商产出如何驱动传输创建（→ H3）

30. **local 方向**：`ApplyLocalDescription` 一开始就 `PushdownTransportDescription(CS_LOCAL, type)`（[sdp_offer_answer.cc:2384-2387](../../../webrtc/pc/sdp_offer_answer.cc#L2384-L2387)），该函数（[sdp_offer_answer.cc:6133-6156](../../../webrtc/pc/sdp_offer_answer.cc#L6133-L6156)）先 `pt_suggester_.Update(..., local=true, type)`，再 `transport_controller_s()->SetLocalDescription(type, sdesc, remote)`。
31. **remote 方向**：不走 `PushdownTransportDescription`，而是在 `ReplaceRemoteDescription` 里直接 `transport_controller_s()->SetRemoteDescription(...)`（[sdp_offer_answer.cc:2743-2744](../../../webrtc/pc/sdp_offer_answer.cc#L2743-L2744)），注释 [sdp_offer_answer.cc:2742](../../../webrtc/pc/sdp_offer_answer.cc#L2742) 明写 `// NOTE: This will perform a BlockingCall() to the network thread.`
32. `JsepTransportController::SetLocalDescription`（[jsep_transport_controller.cc:165-182](../../../webrtc/pc/jsep_transport_controller.cc#L165-L182)）与 `SetRemoteDescription`（[jsep_transport_controller.cc:233-250](../../../webrtc/pc/jsep_transport_controller.cc#L233-L250)）都是 `network_thread_->BlockingCall(...)` 包一层 `*_n`，拿回 `TransportStateSnapshot` 后在 signaling thread 缓存（`SetTransportStates`，[jsep_transport_controller.cc:371](../../../webrtc/pc/jsep_transport_controller.cc#L371)）。**所以 SRD/SLD 在 signaling thread 上是阻塞 network thread 的。**
33. 落地总入口 `ApplyDescription_n`（[jsep_transport_controller.cc:847-973](../../../webrtc/pc/jsep_transport_controller.cc#L847-L973)）顺序是：`ValidateAndMaybeUpdateBundleGroups`（[jsep_transport_controller.cc:862](../../../webrtc/pc/jsep_transport_controller.cc#L862)）→ 对「非 rejected 且是本 bundle 组首 mid」的 m= 调 `MaybeCreateJsepTransport`（[jsep_transport_controller.cc:874-884](../../../webrtc/pc/jsep_transport_controller.cc#L874-L884)）→ 逐 m= 处理 rejected / bundled / 首 mid 三态（[jsep_transport_controller.cc:888-963](../../../webrtc/pc/jsep_transport_controller.cc#L888-L963)）→ 若 `type == kAnswer` 则 `transports_.CommitTransports(); bundles_.Commit();`（[jsep_transport_controller.cc:968-971](../../../webrtc/pc/jsep_transport_controller.cc#L968-L971)）。
34. `MaybeCreateJsepTransport`（[jsep_transport_controller.cc:1326-1395](../../../webrtc/pc/jsep_transport_controller.cc#L1326-L1395)）：`GetJsepTransportByName(mid)` 已存在就直接返回（[jsep_transport_controller.cc:1330-1333](../../../webrtc/pc/jsep_transport_controller.cc#L1330-L1333)）——**这是 m= 复用时不会重复建 transport 的原因**；否则 `CreateDtlsTransport`（[jsep_transport_controller.cc:700](../../../webrtc/pc/jsep_transport_controller.cc#L700)）→ 可选 rtcp 那路（[jsep_transport_controller.cc:1341-1345](../../../webrtc/pc/jsep_transport_controller.cc#L1341-L1345)）→ `CreateRtpTransport`（[jsep_transport_controller.cc:780](../../../webrtc/pc/jsep_transport_controller.cc#L780)）→ 可选 `sctp_factory->CreateSctpTransport`（[jsep_transport_controller.cc:1350-1354](../../../webrtc/pc/jsep_transport_controller.cc#L1350-L1354)）→ `make_ref_counted<DtlsTransport>`（[jsep_transport_controller.cc:1356-1357](../../../webrtc/pc/jsep_transport_controller.cc#L1356-L1357)）→ `JsepTransport` → `transports_.RegisterTransport`（[jsep_transport_controller.cc:1393](../../../webrtc/pc/jsep_transport_controller.cc#L1393)）。注释 [jsep_transport_controller.cc:1369-1386](../../../webrtc/pc/jsep_transport_controller.cc#L1369-L1386) 画了对象所有权树。
35. 具体参数下发在 `JsepTransport::SetLocalJsepTransportDescription`（[jsep_transport.cc:127-198](../../../webrtc/pc/jsep_transport.cc#L127-L198)）/`SetRemoteJsepTransportDescription`（[jsep_transport.cc:200-249](../../../webrtc/pc/jsep_transport.cc#L200-L249)）：前者 `SetIceParameters`（[jsep_transport.cc:176](../../../webrtc/pc/jsep_transport.cc#L176)，只是存起来，"下次 MaybeStartGathering 才生效"，见 [p2p_transport_channel.cc:612-619](../../../webrtc/p2p/base/p2p_transport_channel.cc#L612-L619)）；后者 `SetRemoteIceParameters`（[jsep_transport.cc:233](../../../webrtc/pc/jsep_transport.cc#L233)）；两者在 pranswer/answer 时都调 `NegotiateAndSetDtlsParameters`（[jsep_transport.cc:183-185](../../../webrtc/pc/jsep_transport.cc#L183-L185) / [jsep_transport.cc:241-243](../../../webrtc/pc/jsep_transport.cc#L241-L243)，实现在 [jsep_transport.cc:415](../../../webrtc/pc/jsep_transport.cc#L415)）。
36. 真正开始收集候选不在 SRD，而在本地描述成功之后：`DoSetLocalDescription` 末尾调 `transport_controller_s()->MaybeStartGathering(...)`（[sdp_offer_answer.cc:3439-3448](../../../webrtc/pc/sdp_offer_answer.cc#L3439-L3448)），它是 `PostTask`（[jsep_transport_controller.cc:466-493](../../../webrtc/pc/jsep_transport_controller.cc#L466-L493)）而非阻塞，`discard_candidate_pool` 只在 answer 时为 true。

### F. Bundle（RFC 8843）

37. 组状态的唯一持有者是 `BundleManager`（[jsep_transport_collection.h:45-83](../../../webrtc/pc/jsep_transport_collection.h#L45-L83)），两份拷贝：当前 `bundle_groups_` 与稳定态 `stable_bundle_groups_`——**这就是 BUNDLE 也能 rollback 的原因**。
38. `Update`（[jsep_transport_collection.cc:34](../../../webrtc/pc/jsep_transport_collection.cc#L34)）的策略是分情况：`kBundlePolicyMaxBundle` 或 type 是 answer/pranswer 时**整体替换**组集合；否则（普通 offer）保守地只改增量。`Rollback`（[jsep_transport_collection.cc:137](../../../webrtc/pc/jsep_transport_collection.cc#L137)）从 stable 拷回，`Commit`（[jsep_transport_collection.cc:146](../../../webrtc/pc/jsep_transport_collection.cc#L146)）反向固化。
39. 合法性校验在 `ValidateAndMaybeUpdateBundleGroups`（[jsep_transport_controller.cc:995-1180](../../../webrtc/pc/jsep_transport_controller.cc#L995-L1180)）：同一 MID 不能出现在两个组、组内 MID 必须有对应 m=（[jsep_transport_controller.cc:1009-1027](../../../webrtc/pc/jsep_transport_controller.cc#L1009-L1027)）、offer 不能重排已有组（[jsep_transport_controller.cc:1028-1031](../../../webrtc/pc/jsep_transport_controller.cc#L1028-L1031) 引 RFC 8843 §7.5.2）、answer 不能把已建立的组里的 m= 静默移出（[jsep_transport_controller.cc:1119-1134](../../../webrtc/pc/jsep_transport_controller.cc#L1119-L1134)）、max-bundle 且多 m= 却无 group 直接报错（[jsep_transport_controller.cc:1138-1144](../../../webrtc/pc/jsep_transport_controller.cc#L1138-L1144)）。最后才 `bundles_.Update(description, type)`（[jsep_transport_controller.cc:1146](../../../webrtc/pc/jsep_transport_controller.cc#L1146)）。
40. 「多条 m= 共用一个 transport」的落地点：`ApplyDescription_n` 里非首 mid 走 `HandleBundledContent`（[jsep_transport_controller.cc:1221](../../../webrtc/pc/jsep_transport_controller.cc#L1221)）→ 把它映射到 `FirstContentName()` 那个 transport；首 mid 之后的 `continue`（[jsep_transport_controller.cc:921-924](../../../webrtc/pc/jsep_transport_controller.cc#L921-L924)）保证**后续 header extension / ICE / DTLS 参数只对组首生效**。组首判定是 `IsFirstMidInGroup`（[jsep_transport_collection.cc:88-94](../../../webrtc/pc/jsep_transport_collection.cc#L88-L94)），注意它把**不在任何组里的 MID 也视为组首**。
41. SDP 层生成 BUNDLE 组在 `CreateOfferOrError` 里，且会把"上次 answer 选中的 tagged m=" 排到组首（[media_session.cc:881-889](../../../webrtc/pc/media_session.cc#L881-L889)），保证组的 transport 不漂移。

### G. SDP 序列化/解析（`api/webrtc_sdp.cc`）

42. 序列化唯一入口 `SdpSerialize`（[webrtc_sdp.cc:3258-3360](../../../webrtc/api/webrtc_sdp.cc#L3258-L3360)），由 `SessionDescriptionInterface::ToString()` 调用（[jsep.cc:321-323](../../../webrtc/api/jsep.cc#L321-L323)）。
43. 解析唯一入口 `SdpDeserialize`（[webrtc_sdp.cc:3362-3392](../../../webrtc/api/webrtc_sdp.cc#L3362-L3392)），由 `CreateSessionDescription(type, sdp[, error])` 调用（[jsep.cc:163-171](../../../webrtc/api/jsep.cc#L163-L171)）。
44. **`api/webrtc_sdp_planb.{h,cc}` 并没有被删除**，但已被降级为 `:jsep` 的私有依赖：BUILD 里注释写明 "Internal to the SDP implementation in :jsep; not part of the public API."，且 `visibility = [ ":jsep" ]`（[BUILD.gn:404-407](../../../webrtc/api/BUILD.gn#L404-L407)）。废弃路线见 [plan_b_removal.md:5](../../../webrtc/g3doc/plan_b_removal.md#L5)、GN 开关 `deprecate_plan_b`（[plan_b_removal.md:15](../../../webrtc/g3doc/plan_b_removal.md#L15)）、宏 `PLAN_B_ONLY`（[plan_b_removal.md:31](../../../webrtc/g3doc/plan_b_removal.md#L31)）。代码里用 `RTC_ALLOW_PLAN_B_DEPRECATION_BEGIN/END` 包裹 Plan B 调用，例如 [sdp_offer_answer.cc:2456-2458](../../../webrtc/pc/sdp_offer_answer.cc#L2456-L2458)。

### H. 必答问题：传一个 answer 进来的完整链路

45. **操作链上只有一个 Operation。** `SetRemoteDescription(new API)` 在 [sdp_offer_answer.cc:2687-2717](../../../webrtc/pc/sdp_offer_answer.cc#L2687-L2717) 里 `ChainOperation` 一个 lambda；lambda 里构造 `RemoteDescriptionOperation` 并交给 `DoSetRemoteDescription`。因此答案是：**OperationsChain 上 1 个 op；其内部由 `RemoteDescriptionOperation` 的成员函数序列承担"多个步骤"**。
46. `DoSetRemoteDescription`（[sdp_offer_answer.cc:3627-3651](../../../webrtc/pc/sdp_offer_answer.cc#L3627-L3651)）的步骤顺序是：`HaveSessionError`（[sdp_offer_answer.cc:3636](../../../webrtc/pc/sdp_offer_answer.cc#L3636)）→ `MaybeRollback`（[sdp_offer_answer.cc:3639](../../../webrtc/pc/sdp_offer_answer.cc#L3639)，answer 直接 false）→ `ReportOfferAnswerUma`（[sdp_offer_answer.cc:3642](../../../webrtc/pc/sdp_offer_answer.cc#L3642)）→ `FillInMissingRemoteMids`（[sdp_offer_answer.cc:3646](../../../webrtc/pc/sdp_offer_answer.cc#L3646)）→ `IsDescriptionValid`（[sdp_offer_answer.cc:3647](../../../webrtc/pc/sdp_offer_answer.cc#L3647)，内部就是 `ValidateSessionDescription(CS_REMOTE)`）→ `ApplyRemoteDescription`（[sdp_offer_answer.cc:3650](../../../webrtc/pc/sdp_offer_answer.cc#L3650)）。
47. `ApplyRemoteDescription`（[sdp_offer_answer.cc:2747-2895](../../../webrtc/pc/sdp_offer_answer.cc#L2747-L2895)）再分五段：`ReplaceRemoteDescriptionAndCheckError`（[sdp_offer_answer.cc:2759](../../../webrtc/pc/sdp_offer_answer.cc#L2759)）→ `UpdateChannels`（[sdp_offer_answer.cc:2762](../../../webrtc/pc/sdp_offer_answer.cc#L2762)）→ `UpdateSessionState`（[sdp_offer_answer.cc:2767](../../../webrtc/pc/sdp_offer_answer.cc#L2767)）→ `ChangeSignalingState(type, CS_REMOTE)`（[sdp_offer_answer.cc:2772](../../../webrtc/pc/sdp_offer_answer.cc#L2772)）→ `UseCandidatesInRemoteDescription`（[sdp_offer_answer.cc:2777](../../../webrtc/pc/sdp_offer_answer.cc#L2777)），之后是 ICE restart 检测（[sdp_offer_answer.cc:2780-2806](../../../webrtc/pc/sdp_offer_answer.cc#L2780-L2806)）、`ApplyRemoteDescriptionUpdateTransceiverState`（[sdp_offer_answer.cc:2834-2839](../../../webrtc/pc/sdp_offer_answer.cc#L2834-L2839)）、`SignalCompletion`（[sdp_offer_answer.cc:2885](../../../webrtc/pc/sdp_offer_answer.cc#L2885)）、`SetRemoteDescriptionPostProcess`（[sdp_offer_answer.cc:2894](../../../webrtc/pc/sdp_offer_answer.cc#L2894)）。
48. **状态变 Stable 的确切位置**：[sdp_offer_answer.cc:2772](../../../webrtc/pc/sdp_offer_answer.cc#L2772)。`type=kAnswer` 经 [sdp_offer_answer.cc:3955-3956](../../../webrtc/pc/sdp_offer_answer.cc#L3955-L3956) 映射成 `kStable`。注意它发生在 `UpdateSessionState`（内含 media 下发）**之后**。
49. **如果 ICE ufrag 变了会怎样**：`CheckForRemoteIceRestart`（[sdp_offer_answer.cc:300-329](../../../webrtc/pc/sdp_offer_answer.cc#L300-L329)）只在 `operation->type() == kOffer` 时把 mid 塞进 `pending_ice_restarts_`（[sdp_offer_answer.cc:2790-2792](../../../webrtc/pc/sdp_offer_answer.cc#L2790-L2792)）。**answer 里的 ufrag 变化不会被记成 ICE restart**；相反，由于 `CheckForRemoteIceRestart` 返回 false，代码走 [sdp_offer_answer.cc:2793-2804](../../../webrtc/pc/sdp_offer_answer.cc#L2793-L2804) 的 else 分支，把旧描述里的候选**拷贝**到新描述上。这是规范与实现的已知偏差，源码 TODO [sdp_offer_answer.cc:2797-2800](../../../webrtc/pc/sdp_offer_answer.cc#L2797-L2800) 明确承认。传输层那一侧照旧执行：`SetRemoteIceParameters` → `P2PTransportChannel::SetRemoteIceParameters`（[p2p_transport_channel.cc:622-659](../../../webrtc/p2p/base/p2p_transport_channel.cc#L622-L659)）把新凭据 **append** 到 `remote_ice_parameters_` 并推进 generation（[connection.cc:637-641](../../../webrtc/p2p/base/connection.cc#L637-L641)），再对已存在 Connection 调 `MaybeSetRemoteIceParametersAndGeneration`（[connection.cc:1677](../../../webrtc/p2p/base/connection.cc#L1677)），最后触发重排序（[connection.cc:657-658](../../../webrtc/p2p/base/connection.cc#L657-L658)）。
50. ufrag **变化方向相反（本地）** 的处理在 `JsepTransportController::SetLocalDescription_n`：`redetermine_role_on_ice_restart && HasIceRestart_n(local_desc)` 成立时把 `ice_role_initialized_` 清掉（[jsep_transport_controller.cc:197-199](../../../webrtc/pc/jsep_transport_controller.cc#L197-L199)），于是重定 ICE 角色。`HasIceRestart_n` 的实现见 [jsep_transport_controller.cc:210-231](../../../webrtc/pc/jsep_transport_controller.cc#L210-L231)，判据是 `IceCredentialsChanged`（[p2p_transport_channel.cc:116-125](../../../webrtc/p2p/base/p2p_transport_channel.cc#L116-L125)，ufrag **或** pwd 任一变化即算重启）。
51. **失败时 `signaling_state_` 留在哪**——分四种失败点，行为**不一致**：
    - `IsDescriptionValid` 失败（[sdp_offer_answer.cc:3647](../../../webrtc/pc/sdp_offer_answer.cc#L3647)）：直接 return，不设 session error，状态**留在 `kHaveLocalOffer`**（answer 的合法前置态）。
    - `ReplaceRemoteDescription` 失败（[sdp_offer_answer.cc:2759](../../../webrtc/pc/sdp_offer_answer.cc#L2759) → [sdp_offer_answer.cc:1520-1532](../../../webrtc/pc/sdp_offer_answer.cc#L1520-L1532)）：调 `SetAsSessionError()`，状态**不变**，且 `session_error_ = kContent`，此后所有 SLD/SRD 在 `HaveSessionError`（[sdp_offer_answer.cc:1450-1455](../../../webrtc/pc/sdp_offer_answer.cc#L1450-L1455) / [sdp_offer_answer.cc:3220-3227](../../../webrtc/pc/sdp_offer_answer.cc#L3220-L3227)）处直接失败。
    - `UpdateChannels` 失败（[sdp_offer_answer.cc:2762](../../../webrtc/pc/sdp_offer_answer.cc#L2762)）：仅 return，**既不设 session error 也不改状态**（`UpdateChannels` 内没有 `SetAsSessionError` 调用）——这是三处里最不保守的一处。
    - `UpdateSessionState` 失败（[sdp_offer_answer.cc:2767](../../../webrtc/pc/sdp_offer_answer.cc#L2767)）：`RemoteDescriptionOperation::UpdateSessionState` 先 `SetAsSessionError`（[sdp_offer_answer.cc:1572-1573](../../../webrtc/pc/sdp_offer_answer.cc#L1572-L1573)），而 `UpdateSessionState` 内部在 media 下发失败时**仍会** `ChangeSignalingState(type, source)`（[sdp_offer_answer.cc:3987-3990](../../../webrtc/pc/sdp_offer_answer.cc#L3987-L3990)，注释 `// Still change the state because the description is already set.`）。所以这条路上状态**已经变成 `kStable`**，只是操作以错误收尾。
52. `pc_->IsClosed()` / `Close()` 时是 `kClosed`（[sdp_offer_answer.cc:2091-2094](../../../webrtc/pc/sdp_offer_answer.cc#L2091-L2094)），此时 `CreateOffer` 在 chained lambda 里直接 `INVALID_STATE` 失败（[sdp_offer_answer.cc:2142-2149](../../../webrtc/pc/sdp_offer_answer.cc#L2142-L2149)），无参 `SetLocalDescription` 在 switch 里命中 `kClosed` 分支失败（[sdp_offer_answer.cc:2325-2329](../../../webrtc/pc/sdp_offer_answer.cc#L2325-L2329)）。

### I. AddIceCandidate 的线程与就绪判定

53. `AddIceCandidateInternal`（[sdp_offer_answer.cc:3735-3779](../../../webrtc/pc/sdp_offer_answer.cc#L3735-L3779)）在 signaling thread 上：先查 closed / 无 remote description / null candidate（[sdp_offer_answer.cc:3739-3753](../../../webrtc/pc/sdp_offer_answer.cc#L3739-L3753)），再 `ReadyToUseRemoteCandidate`（[sdp_offer_answer.cc:3756](../../../webrtc/pc/sdp_offer_answer.cc#L3756)）拿 `valid`，`mutable_remote_description()->AddCandidate`（[sdp_offer_answer.cc:3762](../../../webrtc/pc/sdp_offer_answer.cc#L3762)），`ready` 为假就返回 `kAddIceCandidateFailNotReady`（[sdp_offer_answer.cc:3767-3770](../../../webrtc/pc/sdp_offer_answer.cc#L3767-L3770)，**仍算成功**，见 [sdp_offer_answer.cc:3726-3733](../../../webrtc/pc/sdp_offer_answer.cc#L3726-L3733) 的注释），最后 `UseCandidate`（[sdp_offer_answer.cc:3772](../../../webrtc/pc/sdp_offer_answer.cc#L3772)）。
54. `UseCandidate`（[sdp_offer_answer.cc:6298-6318](../../../webrtc/pc/sdp_offer_answer.cc#L6298-L6318)）用 `Thread::ScopedDisallowBlockingCalls` 保护，然后 `pc_->AddRemoteCandidate(mid, c)`；后者在 [peer_connection.cc:2928-2947](../../../webrtc/pc/peer_connection.cc#L2928-L2947) 里 `PostTask` 到 network thread，最终落到 `JsepTransportController::AddRemoteCandidates`（[jsep_transport_controller.cc:510-522](../../../webrtc/pc/jsep_transport_controller.cc#L510-L522)）→ `JsepTransport::AddRemoteCandidates`（[jsep_transport.cc:251-277](../../../webrtc/pc/jsep_transport.cc#L251-L277)）。**所以 AddIceCandidate 的返回成功 ≠ 候选已在 ICE agent 里生效。**
55. `ReadyToUseRemoteCandidate`（[sdp_offer_answer.cc:6325-6357](../../../webrtc/pc/sdp_offer_answer.cc#L6325-L6357)）除了查 mid 存在，还会在 `has_sdp_munged_ufrag_` 时拒绝受限地址（[sdp_offer_answer.cc:6347-6352](../../../webrtc/pc/sdp_offer_answer.cc#L6347-L6352)）；这个标志正是 `DoSetLocalDescription` 里检测到本地 ufrag 被 munge 后设的（[sdp_offer_answer.cc:3310-3315](../../../webrtc/pc/sdp_offer_answer.cc#L3310-L3315)）。

2. **ICE 参数**：每条 transport 的 `ice_ufrag`/`ice_pwd`/`ice_mode`，来自 `TransportDescription`，通过 `SetLocalJsepTransportDescription` → `IceTransportInternal::SetIceParameters`（[jsep_transport.cc:176-181](../../../webrtc/pc/jsep_transport.cc#L176-L181)）和 `SetRemoteJsepTransportDescription` → `SetRemoteIceParameters`（[jsep_transport.cc:233-238](../../../webrtc/pc/jsep_transport.cc#L233-L238)）。
3. **DTLS 参数**：`identity_fingerprint`、`connection_role`，由 `NegotiateAndSetDtlsParameters`（[jsep_transport.cc:415-516](../../../webrtc/pc/jsep_transport.cc#L415-L516)）算出 `SSLRole` 后交给 `DtlsTransportInternal::SetRemoteParameters`（[dtls_transport.cc:405](../../../webrtc/p2p/dtls/dtls_transport.cc#L405)）。

**04 不应该再回头读 SDP**；它要读的是 `JsepTransportController::TransportStateSnapshot`（[jsep_transport_controller.h:171](../../../webrtc/pc/jsep_transport_controller.h#L171)）——`dtls_role` / `needs_ice_restart` / `dtls_transport` / `transport_name` 四个字段，缓存在 signaling thread（[jsep_transport_controller.h:555](../../../webrtc/pc/jsep_transport_controller.h#L555)），由 `GetTransportState(mid)` 读取。

**反向 handoff（04 → 本文）**：`JsepTransport::SetNeedsIceRestartFlag`（[jsep_transport.cc:279-286](../../../webrtc/pc/jsep_transport.cc#L279-L286)）设置的 `needs_ice_restart_` 会经 `TransportStateSnapshot` 回到 signaling thread，最终喂给 `SdpStateProvider::NeedsIceRestart`，让下一次 `CreateOffer` 自动带上新 ufrag。

### 补充：CreateOffer 侧的执行链（对称走查）

前面 C/H 两节重心在 SRD。这里补齐 offer 方向的同等细节，便于对照「CreateOffer 为什么是异步的」。

1. `CreateOffer`（[sdp_offer_answer.cc:2112-2164](../../../webrtc/pc/sdp_offer_answer.cc#L2112-L2164)）先做 tracer（[sdp_offer_answer.cc:2117-2119](../../../webrtc/pc/sdp_offer_answer.cc#L2117-L2119)），然后 `ChainOperation`。lambda 内先查弱指针（[sdp_offer_answer.cc:2129-2135](../../../webrtc/pc/sdp_offer_answer.cc#L2129-L2135)），构造 `CreateSessionDescriptionObserverOperationWrapper`（[sdp_offer_answer.cc:2137-2141](../../../webrtc/pc/sdp_offer_answer.cc#L2137-L2141)），再查 closed（[sdp_offer_answer.cc:2142-2149](../../../webrtc/pc/sdp_offer_answer.cc#L2142-L2149)），再查 `restrict_offer_to_stable_or_have_local_offer` 是否允许当前状态（[sdp_offer_answer.cc:2151-2161](../../../webrtc/pc/sdp_offer_answer.cc#L2151-L2161)，该 option 定义在 [peer_connection_interface.h:746](../../../webrtc/api/peer_connection_interface.h#L746)），最后 `DoCreateOffer`（[sdp_offer_answer.cc:2162](../../../webrtc/pc/sdp_offer_answer.cc#L2162)）。

2. `DoCreateOffer`（[sdp_offer_answer.cc:3451-3512](../../../webrtc/pc/sdp_offer_answer.cc#L3451-L3512)）：session error 检查（[sdp_offer_answer.cc:3465-3472](../../../webrtc/pc/sdp_offer_answer.cc#L3465-L3472)）→ `ValidateOfferAnswerOptions`（[sdp_offer_answer.cc:3474-3481](../../../webrtc/pc/sdp_offer_answer.cc#L3474-L3481)）→ Unified Plan 下的 legacy option 处理 `HandleLegacyOfferOptions`（[sdp_offer_answer.cc:3485-3492](../../../webrtc/pc/sdp_offer_answer.cc#L3485-L3492)）→ `GetOptionsForOffer`（[sdp_offer_answer.cc:3495](../../../webrtc/pc/sdp_offer_answer.cc#L3495)）→ 用 `CreateDescriptionObserverWrapperWithCreationCallback` 包 observer，**目的是把生成结果偷偷存进 `last_created_offer_` 并记录 `state_version_`**（[sdp_offer_answer.cc:3496-3509](../../../webrtc/pc/sdp_offer_answer.cc#L3496-L3509)）→ `webrtc_session_desc_factory_->CreateOffer`（[sdp_offer_answer.cc:3510-3511](../../../webrtc/pc/sdp_offer_answer.cc#L3510-L3511)）。

3. 那个 wrapper 的 `OnSuccess` 有个值得注意的细节（[sdp_offer_answer.cc:1795-1811](../../../webrtc/pc/sdp_offer_answer.cc#L1795-L1811)）：它把 `desc` 的所有权交给 handler 的 callback（存成 `last_created_offer_`），然后给外部 observer 一个 `Clone()`（[sdp_offer_answer.cc:1804-1806](../../../webrtc/pc/sdp_offer_answer.cc#L1804-L1806)）。注释 [sdp_offer_answer.cc:1796-1803](../../../webrtc/pc/sdp_offer_answer.cc#L1796-L1803) 解释了原因——`Clone()` 会触碰 desc 的内部状态、语义上把它的 `SequenceChecker` 绑到当前线程，所以不能让 handler 和 observer 共享同一个对象。

4. `GetOptionsForAnswer`（[sdp_offer_answer.cc:5573-5599](../../../webrtc/pc/sdp_offer_answer.cc#L5573-L5599)）与 `GetOptionsForOffer`（[sdp_offer_answer.cc:5265-5313](../../../webrtc/pc/sdp_offer_answer.cc#L5265-L5313)）的差别：answer 侧**不设** `ice_restart`（那由 `WebRtcSessionDescriptionFactory::InternalCreateAnswer` 从 `IceRestartPending` 填，见第 29 条），只设 `enable_ice_renomination` 和 `dtls_handshake_in_stun`（[sdp_offer_answer.cc:5587-5593](../../../webrtc/pc/sdp_offer_answer.cc#L5587-L5593)）。

5. **SCTP / DataChannel 是协商的另一半**，容易被忽略：`MaybeNegotiateSctp`（[sdp_offer_answer.cc:5553-5571](../../../webrtc/pc/sdp_offer_answer.cc#L5553-L5571)）在需要时复用已 stopped 的 data m= 或新生成一个；真正的启动在 `PushdownMediaDescription` 里，条件是 `sctp_mid() && local_description() && remote_description()`（[sdp_offer_answer.cc:6092-6121](../../../webrtc/pc/sdp_offer_answer.cc#L6092-L6121)），并且 `max_message_size` 取两边较小值、`0` 视为"不限"（[sdp_offer_answer.cc:6101-6109](../../../webrtc/pc/sdp_offer_answer.cc#L6101-L6109)）。这个启动任务**故意排在 batch 最后**，因为启动 SCTP 会失败从而中断整批（注释 [sdp_offer_answer.cc:6110-6111](../../../webrtc/pc/sdp_offer_answer.cc#L6110-L6111)），实现见 `PeerConnection::StartSctpTransport`（[peer_connection.cc:3234-3253](../../../webrtc/pc/peer_connection.cc#L3234-L3253)）。

### 补充：observer 通知的三种时序（同一操作三种「何时知道结果」）

这直接影响应用层能不能在回调里安全地继续发起协商。

1. **同步（新 API，`SetLocalDescriptionObserverInterface` / `SetRemoteDescriptionObserverInterface`）**：在 `DoSetLocalDescription`/`DoSetRemoteDescription` 返回前就调 `OnSetLocalDescriptionComplete` / `OnSetRemoteDescriptionComplete`。接口注释见 [set_local_description_observer_interface.h:25-36](../../../webrtc/api/set_local_description_observer_interface.h#L25-L36) 与 [set_remote_description_observer_interface.h:23-27](../../../webrtc/api/set_remote_description_observer_interface.h#L23-L27)，都强调"操作完成即调用，让调用方能立刻检查效果"。

2. **延迟 post（老 API，`SetSessionDescriptionObserver`）**：经 `SetSessionDescriptionObserverAdapter`（[sdp_offer_answer.cc:1827-1861](../../../webrtc/pc/sdp_offer_answer.cc#L1827-L1861)）转成 `PostSetSessionDescriptionSuccess` / `PostSetSessionDescriptionFailure`（[sdp_offer_answer.cc:1850-1856](../../../webrtc/pc/sdp_offer_answer.cc#L1850-L1856)），最终走 `PeerConnectionMessageHandler::PostSetSessionDescriptionSuccess`（[peer_connection_message_handler.cc:37-42](../../../webrtc/pc/peer_connection_message_handler.cc#L37-L42)）。注释 [sdp_offer_answer.cc:1819-1823](../../../webrtc/pc/sdp_offer_answer.cc#L1819-L1823) 直说这条路径"也许会让 PeerConnection 在 observer 看到结果前被修改"，不利于状态同步。

3. **经 Operation 完成回调（`OnOperationComplete`）**：新接口上还有个 `OnOperationComplete(absl::AnyInvocable<void()&&>)`（[set_local_description_observer_interface.h:33-35](../../../webrtc/api/set_local_description_observer_interface.h#L33-L35)），用于"应用异步投递结果时，延迟告诉操作链这个 op 完成"。`CreateSessionDescriptionObserverOperationWrapper` 正是先在 `OnSuccess` 里调 `observer->OnOperationComplete(...)` 再调 `observer->OnSuccess(desc)`（[sdp_offer_answer.cc:1739-1755](../../../webrtc/pc/sdp_offer_answer.cc#L1739-L1755)）——**顺序是"先放链、后通知"**，这样 observer 里同步发起下一个协商不会被死锁。

4. 对照之下 `SetLocalDescription(observer, desc)` 那条路径反其道而行：它在 `DoSetLocalDescription` 之后**立刻**调 `operations_chain_callback()`（[sdp_offer_answer.cc:2197-2202](../../../webrtc/pc/sdp_offer_answer.cc#L2197-L2202)），注释明说这是为了向后兼容——让 observer 能同步触发后续操作。


## handoff

**H3（交给 04 的输入）**：本文的终点是 `JsepTransportController::ApplyDescription_n` 把每条 m= 落成 `JsepTransport` 的那一刻。交给 04（ICE 连通性检查）的是三样**已经确定下来、不会再被 SDP 协商改动的声明**：

1. **m= 行清单**：`SessionDescription::contents()`（[session_description.h:600-601](../../../webrtc/pc/session_description.h#L600-L601)）里的 mid、rejected、`MediaProtocolType`（`kRtp`/`kSctp`/`kOther`）。
2. **ICE 参数**：每条 transport 的 `ice_ufrag`/`ice_pwd`/`ice_mode`，来自 `TransportDescription`，通过 `SetLocalJsepTransportDescription` → `IceTransportInternal::SetIceParameters`（[jsep_transport.cc:176-181](../../../webrtc/pc/jsep_transport.cc#L176-L181)）和 `SetRemoteJsepTransportDescription` → `SetRemoteIceParameters`（[jsep_transport.cc:233-238](../../../webrtc/pc/jsep_transport.cc#L233-L238)）。
3. **DTLS 参数**：`identity_fingerprint`、`connection_role`，由 `NegotiateAndSetDtlsParameters`（[jsep_transport.cc:415-516](../../../webrtc/pc/jsep_transport.cc#L415-L516)）算出 `SSLRole` 后交给 `DtlsTransportInternal::SetRemoteParameters`（[dtls_transport.cc:405](../../../webrtc/p2p/dtls/dtls_transport.cc#L405)）。

## 读源码时的坑

1. **`CreateOfferOperation` / `SetLocalDescriptionOperation` 这两个类不存在。** 任务书里提到的 Operation 模式，在本 commit 里只有 `RemoteDescriptionOperation` 是具名类（[sdp_offer_answer.cc:1404](../../../webrtc/pc/sdp_offer_answer.cc#L1404)）；`CreateOffer`/`CreateAnswer`/`SetLocalDescription` 全都用**裸 lambda + 包装 observer**（`CreateSessionDescriptionObserverOperationWrapper` [sdp_offer_answer.cc:1719](../../../webrtc/pc/sdp_offer_answer.cc#L1719)、`ImplicitCreateSessionDescriptionObserver` [sdp_offer_answer.cc:1655](../../../webrtc/pc/sdp_offer_answer.cc#L1655)）。全仓库 grep `CreateOfferOperation` 零命中。按类名去找会白跑。

2. **`MediaSession` 类也不存在。** `pc/media_session.{h,cc}` 里只有 `MediaSessionDescriptionFactory`（[media_session.h:41](../../../webrtc/pc/media_session.h#L41)）这一个类；`MediaSession` 已被拆成 `MediaSessionOptions`/`MediaDescriptionOptions`（[media_options.h:49](../../../webrtc/pc/media_options.h#L49)、[media_options.h:95](../../../webrtc/pc/media_options.h#L95)）两个纯结构 + 工厂。`DeleteMid`/`Commit`/`Rollback` 之类的组管理逻辑搬去了 `BundleManager`。仍在注释里出现的 "MediaSession" 是历史残留（例如 [peer_connection_jsep_unittest.cc:473](../../../webrtc/pc/peer_connection_jsep_unittest.cc#L473)）。**并且 `AddTrack` 根本不在 media_session 里**：[peer_connection.cc:843-900](../../../webrtc/pc/peer_connection.cc#L843-L900) → `rtp_manager()->AddTrackUnifiedPlan(...)` → 只创建 transceiver，**完全不碰 SDP**；直到下一次 `CreateOffer` 才由 `GetMediaDescriptionOptionsForTransceiver`（[sdp_offer_answer.cc:1076](../../../webrtc/pc/sdp_offer_answer.cc#L1076)）翻译成 m=。

3. **`PushdownTransportDescription` 的 `CS_REMOTE` 分支是死代码。** 函数里 [sdp_offer_answer.cc:6147-6155](../../../webrtc/pc/sdp_offer_answer.cc#L6147-L6155) 那段 `else` 分支（remote 方向 `transport_controller_s()->SetRemoteDescription`）在本 commit 里**没有任何调用者**——grep 全仓库 `PushdownTransportDescription(CS_REMOTE` 零命中，唯一调用点是 [sdp_offer_answer.cc:2384](../../../webrtc/pc/sdp_offer_answer.cc#L2384) 的 `CS_LOCAL`。remote 方向的 transport 下发实际发生在 `ReplaceRemoteDescription`（[sdp_offer_answer.cc:2743](../../../webrtc/pc/sdp_offer_answer.cc#L2743)）。读这段很容易误以为「local/remote 对称」。

4. **状态转换有两个作者，而且失败时也会转。** `signaling_state_` 只在 [sdp_offer_answer.cc:3932](../../../webrtc/pc/sdp_offer_answer.cc#L3932) 被写，但触发点里 [sdp_offer_answer.cc:3989](../../../webrtc/pc/sdp_offer_answer.cc#L3989) 是**错误分支**：`UpdateSessionState` 里 media 下发失败时仍调 `ChangeSignalingState(type, source)`，注释理由是 "the description is already set"（[sdp_offer_answer.cc:3987-3990](../../../webrtc/pc/sdp_offer_answer.cc#L3987-L3990)）。也就是说：**操作失败了，状态却前进了**。相比之下 `UpdateChannels` 失败（[sdp_offer_answer.cc:2762](../../../webrtc/pc/sdp_offer_answer.cc#L2762)）既不前进也不设 session error。三处失败点三种行为，不能一概而论。

5. **`CreateOffer` 会改状态**（transceiver 的 `mline_index`）。见 `GetOptionsForUnifiedPlanOffer` 里 [sdp_offer_answer.cc:5475-5480](../../../webrtc/pc/sdp_offer_answer.cc#L5475-L5480) 的注释与 `set_mline_index(i)`。API 层普遍认为 CreateOffer 是纯函数式的"看一看"，这里不是。

6. **`CheckForRemoteIceRestart` 只对 offer 生效。** answer 里 ufrag 变了不会被识别为 ICE restart，反而会走"保留旧候选"的 else 分支（[sdp_offer_answer.cc:2793-2804](../../../webrtc/pc/sdp_offer_answer.cc#L2793-L2804)），源码 TODO 自己承认与 W3C 规范不符。

7. **field trial 静默改变协商合法性**。`ValidateSessionDescription` 里三处开关：`WebRTC-SdpBundlePayloadTypeCollisionCheck`（[sdp_offer_answer.cc:4721-4725](../../../webrtc/pc/sdp_offer_answer.cc#L4721-L4725)，默认只上报 histogram 不报错）、`WebRTC-EnforceTransceiverDirection`（[sdp_offer_answer.cc:4823-4826](../../../webrtc/pc/sdp_offer_answer.cc#L4823-L4826)，默认不强制）、以及 `DoSetLocalDescription` 里的 `WebRTC-NoSdpMangleUfrag`（[sdp_offer_answer.cc:3285-3288](../../../webrtc/pc/sdp_offer_answer.cc#L3285-L3288)）。再加 `IsSdpMungingAllowed` 的两级试验 `WebRTC-NoSdpMangleReject` / `WebRTC-NoSdpMangleAllowForTesting`（[sdp_munging_detector.cc:803-816](../../../webrtc/pc/sdp_munging_detector.cc#L803-L816)）。同一份 SDP 在不同试验下"合法/非法"结论相反。

8. **同一线程标注下藏着一次阻塞调用。** `SdpOfferAnswerHandler` 的方法几乎全是 `RTC_DCHECK_RUN_ON(signaling_thread())`（全文件 101 处 `RTC_DCHECK_RUN_ON`/`RTC_RUN_ON`），但在 signaling thread 上，`ReplaceRemoteDescription`（[sdp_offer_answer.cc:2742-2744](../../../webrtc/pc/sdp_offer_answer.cc#L2742-L2744)）和 `PushdownTransportDescription` 会经由 `JsepTransportController` 做 `network_thread_->BlockingCall`（[jsep_transport_controller.cc:172-179](../../../webrtc/pc/jsep_transport_controller.cc#L172-L179)、[jsep_transport_controller.cc:240-247](../../../webrtc/pc/jsep_transport_controller.cc#L240-L247)）。而 `UseCandidate` 又用 `Thread::ScopedDisallowBlockingCalls` 明令禁止阻塞（[sdp_offer_answer.cc:6301](../../../webrtc/pc/sdp_offer_answer.cc#L6301)）——**同一个 handler 内，有的路径允许阻塞 network thread，有的路径直接崩**。

9. **`signaling_state_` 的位置不代表"描述已生效"。** `ApplyLocalDescription` 里是先 `UpdateSessionState`（[sdp_offer_answer.cc:2499](../../../webrtc/pc/sdp_offer_answer.cc#L2499)）后 `ChangeSignalingState`（[sdp_offer_answer.cc:2524](../../../webrtc/pc/sdp_offer_answer.cc#L2524)），而 `ApplyRemoteDescription` 里是先 `UpdateSessionState`（[sdp_offer_answer.cc:2767](../../../webrtc/pc/sdp_offer_answer.cc#L2767)）后 `ChangeSignalingState`（[sdp_offer_answer.cc:2772](../../../webrtc/pc/sdp_offer_answer.cc#L2772)）；但 `pending_local_description_` 在**更早**就被 `std::move` 掉了（local [sdp_offer_answer.cc:2357-2366](../../../webrtc/pc/sdp_offer_answer.cc#L2357-L2366)、remote [sdp_offer_answer.cc:2724-2734](../../../webrtc/pc/sdp_offer_answer.cc#L2724-L2734)）。所以 `local_description()`/`remote_description()` 已经指向新值、`signaling_state_` 却还是旧值的时间窗是真实存在的——observer 回调里做这个假设会读到中间态。
