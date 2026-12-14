---
doc_id: 02-api-surface
title: 公开 API 边界与对象模型
owner: api-surface
status: done
confidence: high
generated_at: 2026-12-14
---

# 02 公开 API 边界与对象模型

## 一句话定位

`api/` 是 WebRTC 唯一承诺「不兼容变更需提前公告」的边界：它是**纯契约层**（抽象基类 + 参数结构 + 观察者），真正的实现全部落在 `pc/`、`call/`、`video/`、`media/` 里，两者之间靠 `xxxProxy` 做线程跳转；本篇只讲契约，不讲实现。

---

## 主时序图

一次典型的「建 PC → 加轨 → 协商 → 设描述」在 API 边界的完整路径。注意 `PROXY` 那一跳是**同步阻塞**的，而 observer 回调是**异步**的，且文档不保证回到 client thread。

```mermaid
sequenceDiagram
    autonumber
    participant App as 客户端(Chrome)
    participant F as PeerConnectionFactoryInterface
    participant P as PeerConnectionProxy
    participant I as PeerConnection(实现)
    participant O as PeerConnectionObserver

    App->>F: CreatePeerConnectionOrError(config, deps)
    F-->>App: RTCErrorOr<scoped_refptr<PeerConnectionInterface>>
    Note over F,P: 返回的是 Proxy，不是实现对象
    App->>P: AddTrack(track, stream_ids)
    P->>P: MethodCall::Marshal(signaling_thread)
    alt 不在 signaling thread
        P->>I: PostTask + event_.Wait(kForever)
    else 已在 signaling thread
        P->>I: 直接调用
    end
    I-->>App: RTCErrorOr<scoped_refptr<RtpSenderInterface>>

    App->>P: CreateOffer(observer, options)
    P->>I: 同步转发到 signaling thread
    I->>I: operations_chain_->ChainOperation(...)
    Note over I,O: 之后异步发生
    I-->>App: observer->OnSuccess(desc)（线程不保证）

    App->>P: SetLocalDescription(desc, observer)
    P->>I: 转发
    I-->>App: observer->OnSetLocalDescriptionComplete(err)
    I->>O: OnSignalingChange(kHaveLocalOffer)（signaling thread）
```

---

## 关键数据结构

| 类/结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `RefCountInterface` | [ref_count.h:54](../../../webrtc/api/ref_count.h#L54) | 所有 API 对象的引用计数基类，`AddRef/Release` 纯虚 |
| `scoped_refptr<T>` | [scoped_refptr.h:74](../../../webrtc/api/scoped_refptr.h#L74) | API 里唯一的所有权表达方式，禁用裸 `new/delete` |
| `PeerConnectionFactoryInterface` | [peer_connection_interface.h:1540](../../../webrtc/api/peer_connection_interface.h#L1540) | 顶层工厂，Create PC / Stream / Track / Source |
| `PeerConnectionInterface` | [peer_connection_interface.h:196](../../../webrtc/api/peer_connection_interface.h#L196) | 会话句柄，状态机 + 协商 + 统计 |
| `PeerConnectionObserver` | [peer_connection_interface.h:1281](../../../webrtc/api/peer_connection_interface.h#L1281) | 事件回调接口，**非** refcounted，裸指针持有 |
| `RTCConfiguration` | [peer_connection_interface.h:343](../../../webrtc/api/peer_connection_interface.h#L343) | 单 PC 配置：ICE/bundle/rtcp-mux/编码器 |
| `PeerConnectionDependencies` | [peer_connection_interface.h:1407](../../../webrtc/api/peer_connection_interface.h#L1407) | 依赖注入（allocator / cert / field trials / tracer） |
| `PeerConnectionFactoryDependencies` | [peer_connection_interface.h:1458](../../../webrtc/api/peer_connection_interface.h#L1458) | 进程级依赖（线程 / 编解码器工厂 / ADM） |
| `RtpSenderInterface` | [rtp_sender_interface.h:55](../../../webrtc/api/rtp_sender_interface.h#L55) | 发送侧：track、parameters、encoder selector |
| `RtpReceiverInterface` | [rtp_receiver_interface.h:66](../../../webrtc/api/rtp_receiver_interface.h#L66) | 接收侧：track、jitter buffer delay、frame transformer |
| `RtpTransceiverInterface` | [rtp_transceiver_interface.h:62](../../../webrtc/api/rtp_transceiver_interface.h#L62) | sender+receiver+mid 的组合，Unified Plan 的原子单位 |
| `RtpTransceiverInit` | [rtp_transceiver_interface.h:35](../../../webrtc/api/rtp_transceiver_interface.h#L35) | `AddTransceiver` 的入参：direction / stream_ids / send_encodings |
| `MediaStreamTrackInterface` | [media_stream_interface.h:76](../../../webrtc/api/media_stream_interface.h#L76) | 轨道抽象，`kind()` 决定能否安全 `static_cast` |
| `VideoTrackSourceInterface` | [media_stream_interface.h:115](../../../webrtc/api/media_stream_interface.h#L115) | 视频源，一源多轨 |
| `AudioSourceInterface` | [media_stream_interface.h:259](../../../webrtc/api/media_stream_interface.h#L259) | 音频源，一源多轨 |
| `SessionDescriptionInterface` | [jsep.h:224](../../../webrtc/api/jsep.h#L224) | SDP 容器，`final` 类，带自己的 `SequenceChecker` |
| `IceCandidate` | [jsep.h:56](../../../webrtc/api/jsep.h#L56) | ICE 候选，`sdp_mid` + `sdp_mline_index` + `Candidate` |
| `SdpType` | [jsep.h:188](../../../webrtc/api/jsep.h#L188) | offer / pranswer / answer / rollback |
| `CreateSessionDescriptionObserver` | [jsep.h:384](../../../webrtc/api/jsep.h#L384) | CreateOffer/CreateAnswer 的完成回调 |
| `SetSessionDescriptionObserver` | [jsep.h:411](../../../webrtc/api/jsep.h#L411) | SetLocal/RemoteDescription 的旧式完成回调 |
| `SetLocalDescriptionObserverInterface` | [set_local_description_observer_interface.h:25](../../../webrtc/api/set_local_description_observer_interface.h#L25) | 新式 SLD 回调，「操作一完成立刻调用」 |
| `SetRemoteDescriptionObserverInterface` | [set_remote_description_observer_interface.h:23](../../../webrtc/api/set_remote_description_observer_interface.h#L23) | 新式 SRD 回调 |
| `RtpParameters` | [rtp_parameters.h:855](../../../webrtc/api/rtp_parameters.h#L855) | Get/SetParameters 的载体，自适应/码控入口 |
| `RtpEncodingParameters` | [rtp_parameters.h:597](../../../webrtc/api/rtp_parameters.h#L597) | 单层编码参数：ssrc / bitrate / framerate / scalability_mode |
| `RtpCapabilities` | [rtp_parameters.h:787](../../../webrtc/api/rtp_parameters.h#L787) | 工厂查询「这个 codec 支不支持」的返回 |
| `DegradationPreference` | [rtp_parameters.h:182](../../../webrtc/api/rtp_parameters.h#L182) | 降级偏好（保帧率 / 保分辨率 / 平衡） |
| `DataChannelInterface` | [data_channel_interface.h:124](../../../webrtc/api/data_channel_interface.h#L124) | SCTP 数据通道，状态机 + Send |
| `IceTransportInterface` | [ice_transport_interface.h:34](../../../webrtc/api/ice_transport_interface.h#L34) | ICE 传输，对外只有 `internal()` 一个方法 |
| `FieldTrialsView` | [field_trials_view.h:31](../../../webrtc/api/field_trials_view.h#L31) | 不可变 field trial 查询器，贯穿整个 API |
| `RTCError` / `RTCErrorOr<T>` | [rtc_error.h:124](../../../webrtc/api/rtc_error.h#L124) / [rtc_error.h:305](../../../webrtc/api/rtc_error.h#L305) | 统一错误类型，取代 `bool + string*` |

---

## 逐步走查

### 步骤 1：先搞清 `api/` 凭什么算「唯一稳定边界」

[native-api.md:10-12](../../../webrtc/native-api.md#L10-L12) 给了官方白名单：只有 `api` 及其子目录（这些头文件构成对外 API），加上一批 legacy 目录（`pc`、`rtc_base`、`media/base` 等）。但 [native-api.md:44-45](../../../webrtc/native-api.md#L44-L45) 把话说死了——不在这两张表里的目录，「不兼容变更是随时可能发生的，且不公告」。

三条硬规则写在 [api/README.md](../../../webrtc/api/README.md) 里，每条背后都有具体动机：

**规则一：头文件不应 include `api/` 之外的**（[README.md:12-14](../../../webrtc/api/README.md#L12-L14)）
理由是**传递性泄漏**：`.h` 的 include 会传染给所有使用者，`.cc` 不会。所以 [README.md:15-16](../../../webrtc/api/README.md#L15-L16) 对 `.cc` 完全放开，[README.md:19-21](../../../webrtc/api/README.md#L19-L21) 给出了首选做法——「在 `.cc` 里调非 api 代码」。这条规则有机械保障：`api/DEPS` 里 `.*\.h` 只放行四个 rtc_base 头（[api/DEPS:51-56](../../../webrtc/api/DEPS#L51-L56)），其余要逐个文件白名单，而 `.*\.cc` 重新放开了所有顶层目录（[api/DEPS:317-321](../../../webrtc/api/DEPS#L317-L321)，注释原文「.cc files in api/ should not be restricted」）。

**规则二：`.h` 与 `.cc` 必须成对**（[README.md:9-11](../../../webrtc/api/README.md#L9-L11)）
因为 declare 在 `api/path/to/foo.h` 就必须 define 在 `api/path/to/foo.cc`，否则声明浮在头文件里、定义跑到 `pc/` 去，链接期就绑定到了实现层。

**规则三：api 里少用 struct，优先 class**（[README.md:17](../../../webrtc/api/README.md#L17)）
理由在 [README.md:31-37](../../../webrtc/api/README.md#L31-L37)：struct 无法演进——它可能长出不变量、或改变数据表示方式，而 api 的消费者是独立代码库、更新节奏不同步；带 accessor 的 class 能安全迁移。所以 [README.md:39-40](../../../webrtc/api/README.md#L39-L40) 明确要求「要演进一个 struct，先把它转成 class」。

这条规则的**例外就堂而皇之地存在**：`RTCConfiguration` 仍是 struct（[peer_connection_interface.h:343](../../../webrtc/api/peer_connection_interface.h#L343)），文件里还留着自我吐槽的注释——「This struct is subject to reorganization」、要迁就 Chrome 所以必须提供 getter/setter（[peer_connection_interface.h:340-348](../../../webrtc/api/peer_connection_interface.h#L340-L348)）。`RtpParameters`/`RtpEncodingParameters` 也还是 struct（[rtp_parameters.h:855](../../../webrtc/api/rtp_parameters.h#L855)、[rtp_parameters.h:597](../../../webrtc/api/rtp_parameters.h#L597)）。所以这条规则是**存量债，不是既成事实**。

### 步骤 2：对象模型主链——谁 Create 谁，谁持有谁

```
PeerConnectionFactoryInterface  (工厂，唯一入口)
   ├─ CreatePeerConnectionOrError ──► PeerConnectionInterface
   │       ├─ AddTrack / AddTransceiver ──► RtpSenderInterface
   │       │                                  └─ track() ──► MediaStreamTrackInterface
   │       ├─ GetReceivers / OnTrack    ──► RtpReceiverInterface
   │       │                                  └─ track() ──► MediaStreamTrackInterface
   │       ├─ GetTransceivers           ──► RtpTransceiverInterface
   │       │                                  ├─ sender() ──► RtpSenderInterface
   │       │                                  ├─ receiver() ─► RtpReceiverInterface
   │       │                                  └─ mid()
   │       └─ CreateDataChannelOrError ──► DataChannelInterface
   ├─ CreateLocalMediaStream ──────────► MediaStreamInterface
   ├─ CreateAudioSource ───────────────► AudioSourceInterface
   ├─ CreateVideoTrack(source, label) ─► VideoTrackInterface ─┐
   └─ CreateAudioTrack(label, source) ─► AudioTrackInterface  │
                                                              ▼
                                    MediaStreamTrackInterface (共同基类)
```

全部是**强引用**：`scoped_refptr`（[scoped_refptr.h:74](../../../webrtc/api/scoped_refptr.h#L74)），底层是 `RefCountInterface`（[ref_count.h:54](../../../webrtc/api/ref_count.h#L54)）。

工厂侧五个 Create（[peer_connection_interface.h:1574-1609](../../../webrtc/api/peer_connection_interface.h#L1574-L1609)）：
- `CreatePeerConnectionOrError` → `RTCErrorOr<scoped_refptr<PeerConnectionInterface>>`（[:1574](../../../webrtc/api/peer_connection_interface.h#L1574)）
- `CreateLocalMediaStream`（[:1589](../../../webrtc/api/peer_connection_interface.h#L1589)）
- `CreateAudioSource`（[:1597](../../../webrtc/api/peer_connection_interface.h#L1597)）
- `CreateVideoTrack`（[:1602](../../../webrtc/api/peer_connection_interface.h#L1602)）
- `CreateAudioTrack`（[:1607](../../../webrtc/api/peer_connection_interface.h#L1607)）

**唯一的弱引用是 observer**：`PeerConnectionDependencies` 里 `PeerConnectionObserver* observer` 是裸指针并标注为 mandatory（[peer_connection_interface.h:1418](../../../webrtc/api/peer_connection_interface.h#L1418)），PC 不拥有它。这就是为什么 `Close()` 的注释特意写「此方法完成后 PC 不再使用传入的 observer，因此可以安全销毁 observer 对象」（[peer_connection_interface.h:1230-1236](../../../webrtc/api/peer_connection_interface.h#L1230-L1236)）。

继承层次（`media_stream_interface.h`）：

| 层 | 符号 | 锚点 |
| --- | --- | --- |
| 最底 | `ObserverInterface`（`OnChanged`） | [media_stream_interface.h:43](../../../webrtc/api/media_stream_interface.h#L43) |
| 最底 | `NotifierInterface`（Register/Unregister） | [media_stream_interface.h:51](../../../webrtc/api/media_stream_interface.h#L51) |
| 源 | `MediaSourceInterface`（`state()` + `remote()`） | [media_stream_interface.h:61](../../../webrtc/api/media_stream_interface.h#L61) |
| 源 | `SourceState{kInitializing,kLive,kEnded,kMuted}` | [media_stream_interface.h:64](../../../webrtc/api/media_stream_interface.h#L64) |
| 轨 | `MediaStreamTrackInterface` | [media_stream_interface.h:76](../../../webrtc/api/media_stream_interface.h#L76) |
| 轨 | `TrackState{kLive,kEnded}` | [media_stream_interface.h:79](../../../webrtc/api/media_stream_interface.h#L79) |
| 视频 | `VideoTrackSourceInterface`（+`VideoSourceInterface<VideoFrame>`） | [media_stream_interface.h:115](../../../webrtc/api/media_stream_interface.h#L115) |
| 视频 | `VideoTrackInterface` | [media_stream_interface.h:182](../../../webrtc/api/media_stream_interface.h#L182) |
| 音频 | `AudioSourceInterface`（+内嵌 `AudioObserver`） | [media_stream_interface.h:259](../../../webrtc/api/media_stream_interface.h#L259) |
| 音频 | `AudioTrackInterface` | [media_stream_interface.h:311](../../../webrtc/api/media_stream_interface.h#L311) |
| 容器 | `MediaStreamInterface`（只是 track 容器） | [media_stream_interface.h:347](../../../webrtc/api/media_stream_interface.h#L347) |

`sender()`/`receiver()` 都是「永远存在」的语义，与 direction 无关（[rtp_transceiver_interface.h:74-84](../../../webrtc/api/rtp_transceiver_interface.h#L74-L84)）——这点和 Plan B 时代一个 m= 段共享多个 sender 的设计完全不同。

### 步骤 3：契约 (a)——`PeerConnectionObserver` 到底在哪个线程

先看 `api/g3doc/threading_design.md` 怎么定义「client thread」：API 函数设计为**从单个线程调用**（[threading_design.md:12-16](../../../webrtc/api/g3doc/threading_design.md#L12-L16)），并明确此处的 "thread" 泛指任何保证串行执行的构造——task runner / sequenced task queue 都算（[threading_design.md:31-33](../../../webrtc/api/g3doc/threading_design.md#L31-L33)）。

然后是这几篇文档里**最需要背诵的一段**（原文）：

> At the moment, the API does not give any guarantee on which thread\* the callbacks and events are called on.

见 [threading_design.md:37-39](../../../webrtc/api/g3doc/threading_design.md#L37-L39)。同一节给的应对范式是：handler 开头先判断 `called_on_client_thread()`，不是就 `dispatch_to_client_thread` 再返回；并且强调**在回调里调 WebRTC 库函数通常是危险的**，未来实现可能因此崩溃或返回错误（[threading_design.md:51-56](../../../webrtc/api/g3doc/threading_design.md#L51-L56)）；再往后表明未来可能**改成永远在 client thread 回调**（[threading_design.md:58-59](../../../webrtc/api/g3doc/threading_design.md#L58-L59)）。

这里有一个**必须点破的张力**：头文件里 `signaling_thread()` 的注释写的是「所有 `PeerConnectionObserver` 回调以及 `DataChannelObserver` 回调都会在这个线程上被调用」（[peer_connection_interface.h:1238-1243](../../../webrtc/api/peer_connection_interface.h#L1238-L1243)），而 g3doc 说不保证。要这么读：

- **`signaling_thread()` 保证**的是「回调被投递到哪个线程」，这是**实现承诺**（注释放这里是「强于」g3doc 的）；读实现可以确认这一点——`PeerConnection::RunWithObserver` 的签名带 `RTC_RUN_ON(signaling_thread())`（[peer_connection.h:324-326](../../../webrtc/pc/peer_connection.h#L324-L326)），定义处第一行就是 `RTC_DCHECK_RUN_ON(signaling_thread())`（[peer_connection.cc:3214-3216](../../../webrtc/pc/peer_connection.cc#L3214-L3216)）。
- 事件派发点确实都在 signaling thread 上打 check，例如 `OnIceGatheringChange`（[peer_connection.cc:2324-2326](../../../webrtc/pc/peer_connection.cc#L2324-L2326)）、`OnIceCandidate`（[peer_connection.cc:2339-2340](../../../webrtc/pc/peer_connection.cc#L2339-L2340)）、`OnSignalingChange`（[sdp_offer_answer.cc:3934-3938](../../../webrtc/pc/sdp_offer_answer.cc#L3934-L3938)，注释与 `RTC_DCHECK_RUN_ON` 都在闭包内）。
- **g3doc 不保证**的是「这个 signaling thread 就是你的 client thread」。如果你创建工厂时传了自己的 signaling thread，两者同一是你的选择、不是契约；如果你用了不传线程的 `CreatePeerConnectionFactory`，signaling thread 是库自己造的（[threading_design.md:12-16](../../../webrtc/api/g3doc/threading_design.md#L12-L16)、[create_peerconnection_factory.h:36-48](../../../webrtc/api/create_peerconnection_factory.h#L36-L48) 里线程是显式入参）。

**给 03/08/09 的结论**：读 `PeerConnectionObserver` 的任何回调，都按「会在 signaling thread 上、但不保证是你的线程」来写；跨线程状态同步一律自己 post。

### 步骤 4：契约 (b)——接收侧 sink 与 frame transformer

**关键反直觉点：`RtpReceiverInterface` 上没有 `SetSink`。** 全 `api/` 搜 `SetSink` 只有 `api/audio/audio_frame_processor.h:38`，与接收链无关；`grep SetSink api/rtp_receiver_interface.h api/media_stream_interface.h` 为空。

接收侧真正的挂点分两条：

1. **`RtpReceiverObserverInterface`** —— 只通知「收到第一个包」（[:40-52](../../../webrtc/api/rtp_receiver_interface.h#L40-L52)），挂载用 `SetObserver`（[:105](../../../webrtc/api/rtp_receiver_interface.h#L105)），并且明确「不取所有权，销毁前必须 `SetObserver(nullptr)`」。它有个**线程例外**：`OnSourceChanged` 的注释直接写「在 signaling thread 上触发」「从 media thread 异步 post 到 signaling thread」，且**可能在 `SetObserver()` 里同步调用**（[:54-60](../../../webrtc/api/rtp_receiver_interface.h#L54-L60)）。这是全 API 里少数敢把线程写进注释的地方。
2. **`FrameTransformerHost::SetFrameTransformer`** —— 真正的「depacketizer 之后、decoder 之前」注入口。`RtpReceiverInterface` 继承自 `FrameTransformerHost`（[:66-67](../../../webrtc/api/rtp_receiver_interface.h#L66-L67)），`SetFrameTransformer` 在接收接口上是普通虚函数（[:143-144](../../../webrtc/api/rtp_receiver_interface.h#L143-L144)），默认实现是空（[rtp_receiver_interface.cc:51-52](../../../webrtc/api/rtp_receiver_interface.cc#L51-L52)）。

老名字 `SetDepacketizerToDecoderFrameTransformer` 已被标 `[[deprecated("Use SetFrameTransformer")]]`，且默认实现直接转发（[:135-139](../../../webrtc/api/rtp_receiver_interface.h#L135-L139)）。发送侧对称：`SetEncoderToPacketizerFrameTransformer` 同样废弃并转发（[rtp_sender_interface.h:132-136](../../../webrtc/api/rtp_sender_interface.h#L132-L136)）。`FrameTransformerHost` 定义本身在 [frame_transformer_interface.h:218-222](../../../webrtc/api/frame_transformer_interface.h#L218-L222)。

**这两个 API 的线程语义不一致**，必须分开记：`SetFrameTransformer` 在实现层第一行是 `RTC_DCHECK_RUN_ON(network_thread_)`（[rtp_receiver.cc:180-183](../../../webrtc/pc/rtp_receiver.cc#L180-L183)），而 `SetObserver` 与 `GetSources` 走 signaling thread（[rtp_receiver.cc:188-194](../../../webrtc/pc/rtp_receiver.cc#L188-L194) 附近）。api 文档对此**只字未提**。

视频 sink 的挂点则完全不在 receiver 上，而在轨/源上：`VideoTrackInterface::AddOrUpdateSink`（[media_stream_interface.h:192-193](../../../webrtc/api/media_stream_interface.h#L192-L193)）与 `VideoSourceInterface::AddOrUpdateSink/RemoveSink`（[video_source_interface.h:124-128](../../../webrtc/api/video/video_source_interface.h#L124-L128)）。`RemoveSink` 的注释给了个硬保证：返回时必须保证当前和将来都不会再有 `OnFrame`。

### 步骤 5：契约 (c)——三种「完成语义」，不要混用

API 里同时存在**三套**描述协商结果的方式，语义差别很大：

**(1) `CreateSessionDescriptionObserver`**（[jsep.h:384-408](../../../webrtc/api/jsep.h#L384-L408)）
- `OnSuccess(SessionDescriptionInterface* desc)`：**转移 desc 的所有权**，注释还留着 TODO 说该改成 `unique_ptr`（[:386-389](../../../webrtc/api/jsep.h#L386-L389)）。
- `OnFailure(RTCError)`：`RTCError` 不可拷贝，必须 move（[:390-396](../../../webrtc/api/jsep.h#L390-L396)）。
- `OnOperationComplete(absl::AnyInvocable<void()&&>)`：**新增的第三段语义**——在 OnSuccess/OnFailure 之后调用，必须恰好调用一次，「on the operation's sequence」（[:398-404](../../../webrtc/api/jsep.h#L398-L404)）。
- 实现层有一个 `CreateSessionDescriptionObserverOperationWrapper` 专门保证顺序：先 `OnOperationComplete`，再 `desc->RelinquishThreadOwnership()`，最后 `OnSuccess(desc)`（[sdp_offer_answer.cc:1739-1755](../../../webrtc/pc/sdp_offer_answer.cc#L1739-L1755)）。注意顺序是**先解除 SDP 的线程绑定再交给你**——这是你能在任意线程读 `desc` 的前提。

**(2) `SetSessionDescriptionObserver`**（旧式，[jsep.h:411-419](../../../webrtc/api/jsep.h#L411-L419)）
只有 `OnSuccess()/OnFailure()`。头文件明确警告：observer 是**延迟**调用的，「有助于避免递归调用，但也使得状态可能在操作完成与 observer 被调之间变化，因此用它们同步 PC 状态是有竞态的」（[peer_connection_interface.h:1046-1053](../../../webrtc/api/peer_connection_interface.h#L1046-L1053)）。实现就是 `SetSessionDescriptionObserverAdapter`：拿到结果后走 `PostSetSessionDescriptionSuccess/Failure`（[sdp_offer_answer.cc:1845-1866](../../../webrtc/pc/sdp_offer_answer.cc#L1845-L1866)），类注释把这个 post 的代价说得很清楚（[sdp_offer_answer.cc:1819-1825](../../../webrtc/pc/sdp_offer_answer.cc#L1819-L1825)）。

**(3) `SetLocalDescriptionObserverInterface` / `SetRemoteDescriptionObserverInterface`**（新式）
`OnSetLocalDescriptionComplete(RTCError)`，「操作一完成就立刻调用，让 observer 能不加延迟地检查操作效果」（[set_local_description_observer_interface.h:22-26](../../../webrtc/api/set_local_description_observer_interface.h#L22-L26)）。对应 `SetLocalDescription(unique_ptr<desc>, scoped_refptr<observer>)`（[peer_connection_interface.h:1036-1038](../../../webrtc/api/peer_connection_interface.h#L1036-L1038)）与 `SetRemoteDescription(...)`（[peer_connection_interface.h:1065-1067](../../../webrtc/api/peer_connection_interface.h#L1065-L1067)），注释都强调「可能在方法返回之前或之后调用」（[:1034-1035](../../../webrtc/api/peer_connection_interface.h#L1034-L1035)、[:1063-1064](../../../webrtc/api/peer_connection_interface.h#L1063-L1064)）。旧式签名带着 TODO 要被删掉（[:1051-1053](../../../webrtc/api/peer_connection_interface.h#L1051-L1053)）。

**一句话区分**：新式 `Set*DescriptionObserverInterface` = 「立刻知道结果」；旧式 `SetSessionDescriptionObserver` = 「晚一点知道、避免递归但可能过期」；`CreateSessionDescriptionObserver` = 「收到一个 SDP 对象，且已经解除线程绑定」。

### 步骤 6：六个必须深入的关键接口

**(1) `AddTrack` / `AddTransceiver` —— 两种语义的选择**
`AddTrack(track, stream_ids)` 返回新 sender，错误码写明：`INVALID_PARAMETER`（track 为空 / kind 非法 / 该 track 已有 sender）、`INVALID_STATE`（PC 已关闭）——[peer_connection_interface.h:802-812](../../../webrtc/api/peer_connection_interface.h#L802-L812)。带 `init_send_encodings` 的重载会**总是新建 transceiver**（[:814-822](../../../webrtc/api/peer_connection_interface.h#L814-L822)）。
`AddTransceiver` 四兄弟（track / track+init / MediaType / MediaType+init）：[:864-883](../../../webrtc/api/peer_connection_interface.h#L864-L883)。注意注释明确「返回的 transceiver 初始 `mid` 为 null，只有设了新描述才可能变非 null」（[:848-849](../../../webrtc/api/peer_connection_interface.h#L848-L849)），且**只在 Unified Plan 下可用**（[:857-862](../../../webrtc/api/peer_connection_interface.h#L857-L862)）。
`RemoveTrackOrError` 的默认实现直接 `RTC_CHECK_NOTREACHED()`（[:838-842](../../../webrtc/api/peer_connection_interface.h#L838-L842)）——这是个「看起来有默认实现、实际上调用就崩」的接口。

**(2) 三个 Getter —— Plan B 与 Unified Plan 语义不同**
`GetSenders`（[:905-911](../../../webrtc/api/peer_connection_interface.h#L905-L911)）、`GetReceivers`（[:913-922](../../../webrtc/api/peer_connection_interface.h#L913-L922)）、`GetTransceivers`（[:924-930](../../../webrtc/api/peer_connection_interface.h#L924-L930)）。前两个在 Plan B 下返回「同媒体类型共享一个 m= 段」的集合，在 Unified Plan 下返回「每个 transceiver 一个」；`GetTransceivers` **只在 Unified Plan 可用**。

**(3) 协商四件套 + Operations Chain**
`CreateOffer`（[:1015-1018](../../../webrtc/api/peer_connection_interface.h#L1015-L1018)）、`CreateAnswer`（[:1020-1023](../../../webrtc/api/peer_connection_interface.h#L1020-L1023)）、`SetLocal/RemoteDescription`（见步骤 5）、`RestartIce`（[:1009-1013](../../../webrtc/api/peer_connection_interface.h#L1009-L1013)）。
配套有 `ShouldFireNegotiationNeededEvent(event_id)`（[:1079-1085](../../../webrtc/api/peer_connection_interface.h#L1079-L1085)）：因为 negotiationneeded 允许延迟投递，发射前要回头问 PC「这个 event_id 还有效吗」。这是 API 层把「事件去重」责任显式交回给实现的一个漂亮设计。

**(4) `SetBitrate` / `ReconfigureBandwidthEstimation` —— 码控的两个入口**
`SetBitrate(const BitrateSettings&)`（[:1144-1150](../../../webrtc/api/peer_connection_interface.h#L1144-L1150)）限制「本 PC 所有发出 RTP 流」的总带宽，注释点明与其他限制（如 SDP 的 `b=AS`）会叠加；`BitrateSettings` 只有 `min/start/max` 三个 `optional<int>`，且要求 `0 <= min <= start <= max`（[bitrate_settings.h:25-32](../../../webrtc/api/transport/bitrate_settings.h#L25-L32)）。设 `start_bitrate_bps` 会把当前码率估计**重置**为该值。
`ReconfigureBandwidthEstimation(const BandwidthEstimationSettings&)`（[:1152-1157](../../../webrtc/api/peer_connection_interface.h#L1152-L1157)）可在估计开始前/后调，已开始则重启。这一对是 07/11 的入口——**注意它们控制的是「PC 级总带宽」，per-encoding 的控制在 `RtpEncodingParameters`，见步骤 7**。

**(5) `Close` / `signaling_thread` —— 生命周期的唯一出口**
`Close()` 不可逆，且明确「之后不再使用 observer，因此 observer 可安全销毁」（[:1230-1236](../../../webrtc/api/peer_connection_interface.h#L1230-L1236)）。`signaling_thread()` 返回 `Thread*`（[:1238-1243](../../../webrtc/api/peer_connection_interface.h#L1238-L1243)），并且是同一条注释里唯一被点名「只有在这个线程上解引用 `SessionDescriptionInterface` 指针才安全」的地方（[:1241-1242](../../../webrtc/api/peer_connection_interface.h#L1241-L1242)）。

**(6) `AddIceCandidate` 的三个重载 —— 新旧世界观并存**
- `bool AddIceCandidate(const IceCandidate*)`：最老，同步返回 bool，`TODO(hbos)` 说要废弃（[:1112-1119](../../../webrtc/api/peer_connection_interface.h#L1112-L1119)）。
- `void AddIceCandidate(unique_ptr<IceCandidate>, std::function<void(RTCError)>)`：纯回调。
- `void AddIceCandidate(unique_ptr<IceCandidate>, absl::AnyInvocable<void(RTCError, absl::AnyInvocable<void()&&>)&&>)`：**双回调**——第一个带结果，第二个是「操作完成」信号。注释写得很硬：「必须恰好在操作的 sequence 上被调用一次」（[:1124-1131](../../../webrtc/api/peer_connection_interface.h#L1124-L1131)），默认实现用 `shared_ptr` 包一层转发到两参数版本（[:1133-1140](../../../webrtc/api/peer_connection_interface.h#L1133-L1140)）。

**其余接口速查表**（作用 + 实现在哪）：

| 接口 | 作用 | api 锚点 | 实现在哪 |
| --- | --- | --- | --- |
| `GetStats(callback)` | 标准 getStats | [peer_connection_interface.h:960](../../../webrtc/api/peer_connection_interface.h#L960) | `pc/rtc_stats_collector` |
| `GetStats(sender/receiver, cb)` | 选中式 getStats | [:963-968](../../../webrtc/api/peer_connection_interface.h#L963-L968) | 同上 |
| `CreateDataChannelOrError` | 建数据通道，**唯一产生 data m= 段的方式** | [:972-982](../../../webrtc/api/peer_connection_interface.h#L972-L982) | `pc/data_channel_controller` |
| `local/remote_description` | 拿最近应用的 SDP，**只能在 signaling thread 解引用** | [:985-1007](../../../webrtc/api/peer_connection_interface.h#L985-L1007) | `pc/sdp_offer_answer` |
| `SetConfiguration` | 改 ICE servers 等；bundle/rtcp-mux **不可改** | [:1089-1110](../../../webrtc/api/peer_connection_interface.h#L1089-L1110) | `pc/peer_connection` |
| `SetAudioPlayout/Recording` | 开关播发/录制 | [:1159-1170](../../../webrtc/api/peer_connection_interface.h#L1159-L1170) | `pc/peer_connection` |
| `LookupDtlsTransportByMid` | 按 mid 找 DTLS | [:1172-1177](../../../webrtc/api/peer_connection_interface.h#L1172-L1177) | `pc/jsep_transport_controller` |
| `GetSctpTransport` | 拿 SCTP 传输 | [:1179-1180](../../../webrtc/api/peer_connection_interface.h#L1179-L1180) | `pc/sctp_transport` |
| `signaling_state` 等 5 个状态 | 状态查询 | [:1182-1201](../../../webrtc/api/peer_connection_interface.h#L1182-L1201) | `pc/peer_connection` |
| `AddAdaptationResource` | 注入平台负载信号（CPU 等） | [:1203-1208](../../../webrtc/api/peer_connection_interface.h#L1203-L1208) | `video/adaptation` |
| `Start/StopRtcEventLog` | RTC 事件日志 | [:1210-1225](../../../webrtc/api/peer_connection_interface.h#L1210-L1225) | `logging/` |
| `SetDataChannelEventObserver` | 数据通道生命周期观察者 | [:1227-1228](../../../webrtc/api/peer_connection_interface.h#L1227-L1228) | `pc/data_channel_controller` |

### 步骤 7：配置类型——`RTCConfiguration` 与 `RtpParameters` 的分工

**`RTCConfiguration`**（[peer_connection_interface.h:343-717](../../../webrtc/api/peer_connection_interface.h#L343-L717)）是**单 PC** 的配置。核心字段：

| 字段 | 锚点 | 说明 |
| --- | --- | --- |
| `IceServers servers` | [:441](../../../webrtc/api/peer_connection_interface.h#L441) | TODO 说要改名 `ice_servers` |
| `IceTransportsType type` | [:444](../../../webrtc/api/peer_connection_interface.h#L444) | kAll / kRelay … |
| `BundlePolicy bundle_policy` | [:445](../../../webrtc/api/peer_connection_interface.h#L445) | 默认 `kBundlePolicyBalanced` |
| `RtcpMuxPolicy rtcp_mux_policy` | [:446](../../../webrtc/api/peer_connection_interface.h#L446) | 默认 `kRtcpMuxPolicyRequire` |
| `certificates` / `ice_candidate_pool_size` | [:447-448](../../../webrtc/api/peer_connection_interface.h#L447-L448) | |
| `screencast_min_bitrate` | [:475-478](../../../webrtc/api/peer_connection_interface.h#L475-L478) | 录屏保底码率，靠 padding 实现 |
| `MediaConfig media_config` | [:530-533](../../../webrtc/api/peer_connection_interface.h#L530-L533) | **应用不得直接访问**，只能走 accessor |
| `SdpSemantics sdp_semantics` | [:656](../../../webrtc/api/peer_connection_interface.h#L656) | 默认 `kUnifiedPlan` |
| `PortAllocatorConfig port_allocator_config` | [:694](../../../webrtc/api/peer_connection_interface.h#L694) | 含 min/max port、vpn_list |
| `enable_sctp_snap` | [:710-712](../../../webrtc/api/peer_connection_interface.h#L710-L712) | 注释直说「Option for origin trial / rollout」 |

`MediaConfig` 这个字段是「struct 规则的代价」的活样本：它是 public 成员但注释写着「public 只是为了让实现用，应用必须走 accessor，比如 `set_cpu_adaptation`」（[:530-533](../../../webrtc/api/peer_connection_interface.h#L530-L533)），于是才有了 `dscp()`、`cpu_adaptation()`、`suspend_below_min_bitrate()`、`audio_rtcp_report_interval_ms()` 这一大票 getter/setter（[:358-410](../../../webrtc/api/peer_connection_interface.h#L358-L410)）。**编码器工厂不在 `RTCConfiguration` 里**——它在 `PeerConnectionFactoryDependencies::video_encoder_factory`（[peer_connection_interface.h:1516](../../../webrtc/api/peer_connection_interface.h#L1516)）与 `audio_encoder_factory`（[:1511](../../../webrtc/api/peer_connection_interface.h#L1511)）。这是个高频误解点。

**`RtpParameters` / `RtpEncodingParameters`**（[rtp_parameters.h:855-912](../../../webrtc/api/rtp_parameters.h#L855-L912)、[:597-762](../../../webrtc/api/rtp_parameters.h#L597-L762)）是**per-sender** 的媒体参数，也是**自适应与码率控制的唯一合法入口**（08/11 会用）：

`RtpParameters` 骨架：`transaction_id`（[rtp_parameters.h:863](../../../webrtc/api/rtp_parameters.h#L863)，防止过期参数被误应用）、`mid`（[:867](../../../webrtc/api/rtp_parameters.h#L867)，注释标 TODO 未实现）、`codecs`（[:869](../../../webrtc/api/rtp_parameters.h#L869)）、`header_extensions`（[:871](../../../webrtc/api/rtp_parameters.h#L871)）、`encodings`（[:873](../../../webrtc/api/rtp_parameters.h#L873)）、`rtcp`（[:875](../../../webrtc/api/rtp_parameters.h#L875)）、`degradation_preference`（[:877-880](../../../webrtc/api/rtp_parameters.h#L877-L880)）。

`RtpEncodingParameters` 里真正驱动码控的字段：

| 字段 | 锚点 | 备注 |
| --- | --- | --- |
| `std::optional<uint32_t> ssrc` | [:608](../../../webrtc/api/rtp_parameters.h#L608) | 未设 = wildcard，且**不会**被 GetParameters 回读 |
| `double bitrate_priority` | [:630](../../../webrtc/api/rtp_parameters.h#L630) | 注释承认「目前整个 sender 用第一个 encoding 的值」 |
| `Priority network_priority` | [:638](../../../webrtc/api/rtp_parameters.h#L638) | DSCP 相关，尚未 per-encoding 生效 |
| `max_bitrate_bps` | [:649](../../../webrtc/api/rtp_parameters.h#L649) | 注释自曝「实际设的是 audio+video 总带宽」 |
| `min_bitrate_bps` | [:652](../../../webrtc/api/rtp_parameters.h#L652) | 仅视频 |
| `max_framerate` | [:655](../../../webrtc/api/rtp_parameters.h#L655) | 仅视频 |
| `num_temporal_layers` | [:660](../../../webrtc/api/rtp_parameters.h#L660) | |
| `scale_resolution_down_by` | [:663](../../../webrtc/api/rtp_parameters.h#L663) | 相对缩放 |
| `scalability_mode` | [:666](../../../webrtc/api/rtp_parameters.h#L666) | SVC 模式字符串 |
| `scale_resolution_down_to` | [:677](../../../webrtc/api/rtp_parameters.h#L677) | 绝对尺寸，**与 down_by 同时设置时后者被忽略** |
| `bool active` | [:685](../../../webrtc/api/rtp_parameters.h#L685) | simulcast 层开关，注释说会触发 encoder reset |
| `std::string rid` | [:688](../../../webrtc/api/rtp_parameters.h#L688) | |

`DegradationPreference`（[:182-195](../../../webrtc/api/rtp_parameters.h#L182-L195)）有 `MAINTAIN_FRAMERATE_AND_RESOLUTION` / `MAINTAIN_FRAMERATE` / `MAINTAIN_RESOLUTION` / `BALANCED`，还有个别名 `DISABLED = MAINTAIN_FRAMERATE_AND_RESOLUTION`。

获取-修改-写回的**线程/事务语义**值得单列：`GetParameters()` 会开启新事务（更新 `last_transaction_id_`），`GetParametersReadOnly()` 不会（[rtp_sender_interface.h:97-104](../../../webrtc/api/rtp_sender_interface.h#L97-L104)）；`SetParameters` 同步返回 `RTCError`（[:105-108](../../../webrtc/api/rtp_sender_interface.h#L105-L108)），另有异步版 `SetParametersAsync`（[:109-110](../../../webrtc/api/rtp_sender_interface.h#L109-L110)，默认实现直接 `RTC_DCHECK_NOTREACHED()`，见 [rtp_sender_interface.cc:18-22](../../../webrtc/api/rtp_sender_interface.cc#L18-L22)）。接收侧 `SetParameters` 默认返回 false 且注释「Currently, doesn't support changing any parameters」（[rtp_receiver_interface.h:97-101](../../../webrtc/api/rtp_receiver_interface.h#L97-L101)）。

### 步骤 8：SDP 相关类型的三个细节

`SessionDescriptionInterface` 是 **`final` class**（[jsep.h:224](../../../webrtc/api/jsep.h#L224)），不是 interface；注释明说「同一时刻只被一个类拥有，因此不预期线程安全」（[:214-219](../../../webrtc/api/jsep.h#L214-L219)）。它内部真的带一个 `SequenceChecker`（[:352-356](../../../webrtc/api/jsep.h#L352-L356)），`AddCandidate`/`RemoveCandidate`/`candidates()`/`Clone()` 都 `RTC_DCHECK_RUN_ON(&sequence_checker_)`（[jsep.h:298-299](../../../webrtc/api/jsep.h#L298-L299)、[jsep.cc:248](../../../webrtc/api/jsep.cc#L248)、[jsep.cc:299](../../../webrtc/api/jsep.cc#L299)、[jsep.cc:315](../../../webrtc/api/jsep.cc#L315)），初始状态是 `kDetached`。跨线程移交必须显式调 `RelinquishThreadOwnership()`（[:327-331](../../../webrtc/api/jsep.h#L327-L331)）——这正是步骤 5 里 wrapper 在 `OnSuccess` 之前做的事。

`IceCandidateInterface` 已经不是独立类型，而是 `using IceCandidateInterface = IceCandidate;` 的别名（[jsep.h:115-118](../../../webrtc/api/jsep.h#L115-L118)），`JsepIceCandidate` 同理。接口消费方写 `IceCandidateInterface*` 还能编，但实际指向 `final` 的 `IceCandidate`（[:56](../../../webrtc/api/jsep.h#L56)）。

`SdpType`（[:188-197](../../../webrtc/api/jsep.h#L188-L197)）四个值：`kOffer` / `kPrAnswer` / `kAnswer` / `kRollback`，与 W3C `RTCSdpType` 对应。`kRollback` 在实现里走单独分支（[sdp_offer_answer.cc:3230-3243](../../../webrtc/pc/sdp_offer_answer.cc#L3230-L3243)），Plan B 下直接返回 `UNSUPPORTED_OPERATION`。

### 步骤 9：第三方只依赖 `api/` 能拿到什么、拿不到什么

**能拿到**：完整的 PeerConnection 生命周期（建/加轨/协商/ICE/DTLS/SCTP/统计/事件日志）、编解码器工厂注入、自定义 `VideoTrackSourceInterface` 采集源、field trial 注入、`FrameTransformer` 端到端处理、SFrame 加解密句柄、`Resource` 自适应信号、网络组件注入（`PacketSocketFactory` / `NetworkManager` / 三个 transport factory）。

**拿不到的三样**（这是本题的正面回答）：

**① `Call` 对象与「一 PC 一 Call」的结构**
`Call` 定义在 [call/call.h:58](../../../webrtc/call/call.h#L58)，不在 api。原因：它是**媒体引擎的会话语义**（一条 Call 对应一路 send/receive stream 集合 + 一个 bitrate allocator），而 API 的对象是 **PeerConnection**（信令语义）。Chrome 侧确实想要 `Call` 级复用（多 PC 共享一个 Call 以共享带宽估计），但这属于实现策略。api 层只暴露了 `MediaFactory::CreateCall` 这个**钩子**——而 `MediaFactory` 的类定义本身就被判定为「not part of the api」，在 api 头里只做前向声明（[peer_connection_interface.h:155-157](../../../webrtc/api/peer_connection_interface.h#L155-L157)、[pc/media_factory.h:33](../../../webrtc/pc/media_factory.h#L33)）。所以你能替换 Call 的**创建方式**，却拿不到 Call 的**类型**。

**② 带宽分配与拥塞控制的具体实现**
`BitrateAllocator`（[call/bitrate_allocator.h:112](../../../webrtc/call/bitrate_allocator.h#L112)）、`BitrateAllocatorObserver`（[:36](../../../webrtc/call/bitrate_allocator.h#L36)）、`MediaEngineInterface`（[media/base/media_engine.h:285](../../../webrtc/media/base/media_engine.h#L285)）全部在 api 之外。api 只给两个「接口位」：`NetworkControllerFactoryInterface`（[network_control.h:111](../../../webrtc/api/transport/network_control.h#L111)，可以换掉整个 CC 算法）和 `RtpTransportFactory`。原因：**带宽在 Call 内部被跨流复用**，把 allocator 暴露出去等于把「多流共享一个估计器」的内部算法冻结成契约；而换算法用工厂注入就够，不需要看到 allocator。

**③ `IceTransportInterface` 的内部**
`IceTransportInterface` 在 api 里只有一个方法 `internal()`，返回 `IceTransportInternal*`（[ice_transport_interface.h:31-41](../../../webrtc/api/ice_transport_interface.h#L31-L41)），并且注释直白写「TODO: 加 API 把需要暴露的函数暴露出来，别再让客户端访问 `IceTransportInternal` API」（[:36-40](../../../webrtc/api/ice_transport_interface.h#L36-L40)）；`IceTransportInternal` 本身在 `p2p/`，不在 api。原因：ICE 的候选对管理、连接切换、renomination 全是**状态机内部细节**，一暴露就被下游实现依赖死。这是 api 里少见的「明知不优雅的妥协」——它在 `api/` 里，却把真正的类型漏在了外面。

补充一条**取证规则**：[native-api.md:60-63](../../../webrtc/native-api.md#L60-L63) 说，即使在 API 头里（或被 API 头 include 的文件里），凡是名字带 `impl` 或 `internal` 的类型/函数/命名空间，**都不属于 API**，可随时不兼容变更。`IceTransportInternal` 正好撞在枪口上。

### 步骤 10：平台镜像（只做映射，不展开）

| C++ (api/) | Android (`sdk/android/api/org/webrtc/`) | ObjC (`sdk/objc/api/peerconnection/`) |
| --- | --- | --- |
| `PeerConnectionFactoryInterface` [peer_connection_interface.h:1540](../../../webrtc/api/peer_connection_interface.h#L1540) | `PeerConnectionFactory` ([:25](../../../webrtc/sdk/android/api/org/webrtc/PeerConnectionFactory.java#L25)) | — |
| `PeerConnectionInterface` [peer_connection_interface.h:196](../../../webrtc/api/peer_connection_interface.h#L196) | `PeerConnection` ([:31](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L31)) | `RTCPeerConnection` ([:180](../../../webrtc/sdk/objc/api/peerconnection/RTCPeerConnection.h#L180)) |
| `PeerConnectionObserver` [peer_connection_interface.h:1281](../../../webrtc/api/peer_connection_interface.h#L1281) | `PeerConnection.Observer` ([:97](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L97)) | `RTCPeerConnectionDelegate` ([:96](../../../webrtc/sdk/objc/api/peerconnection/RTCPeerConnection.h#L96)) |
| `RTCConfiguration` [peer_connection_interface.h:343](../../../webrtc/api/peer_connection_interface.h#L343) | `PeerConnection.RTCConfiguration` | `RTCConfiguration` ([:77](../../../webrtc/sdk/objc/api/peerconnection/RTCConfiguration.h#L77)) |
| `RtpSenderInterface` [rtp_sender_interface.h:55](../../../webrtc/api/rtp_sender_interface.h#L55) | `RtpSender` ([:18](../../../webrtc/sdk/android/api/org/webrtc/RtpSender.java#L18)) | `RTCRtpSender` ([:49](../../../webrtc/sdk/objc/api/peerconnection/RTCRtpSender.h#L49)) |
| `RtpReceiverInterface` [rtp_receiver_interface.h:66](../../../webrtc/api/rtp_receiver_interface.h#L66) | `RtpReceiver` ([:17](../../../webrtc/sdk/android/api/org/webrtc/RtpReceiver.java#L17)) | `RTCRtpReceiver` |
| `RtpTransceiverInterface` [rtp_transceiver_interface.h:62](../../../webrtc/api/rtp_transceiver_interface.h#L62) | `RtpTransceiver` ([:34](../../../webrtc/sdk/android/api/org/webrtc/RtpTransceiver.java#L34)) | `RTCRtpTransceiver` |
| `MediaStreamTrackInterface` [media_stream_interface.h:76](../../../webrtc/api/media_stream_interface.h#L76) | `MediaStreamTrack` ([:17](../../../webrtc/sdk/android/api/org/webrtc/MediaStreamTrack.java#L17)) | `RTCMediaStreamTrack` ([:29](../../../webrtc/sdk/objc/api/peerconnection/RTCMediaStreamTrack.h#L29)) |
| `VideoTrackSourceInterface` [media_stream_interface.h:115](../../../webrtc/api/media_stream_interface.h#L115) | `VideoSource` ([:18](../../../webrtc/sdk/android/api/org/webrtc/VideoSource.java#L18)) | `RTCVideoSource` |
| `VideoTrackInterface` / `AudioTrackInterface` [media_stream_interface.h:182](../../../webrtc/api/media_stream_interface.h#L182) / [:311](../../../webrtc/api/media_stream_interface.h#L311) | `VideoTrack` ([:17](../../../webrtc/sdk/android/api/org/webrtc/VideoTrack.java#L17)) / `AudioTrack` ([:16](../../../webrtc/sdk/android/api/org/webrtc/AudioTrack.java#L16)) | `RTCVideoTrack` / `RTCAudioTrack` |
| `SessionDescriptionInterface` [jsep.h:224](../../../webrtc/api/jsep.h#L224) | `SessionDescription` ([:20](../../../webrtc/sdk/android/api/org/webrtc/SessionDescription.java#L20)) | `RTCSessionDescription` |
| `IceCandidate` [jsep.h:56](../../../webrtc/api/jsep.h#L56) | `IceCandidate` ([:21](../../../webrtc/sdk/android/api/org/webrtc/IceCandidate.java#L21)) | `RTCIceCandidate` |

Android 侧方法级对应可直接对照：`createOffer`（[:890](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L890)）、`createAnswer`（[:894](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L894)）、`setConfiguration`（[:939](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L939)）、`addIceCandidate`（[:951](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L951)）、`getSenders`（[:966](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L966)）、`addTrack`（[:1021](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L1021)）、`addTransceiver`（[:1084](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L1084)）、`close`（[:1231](../../../webrtc/sdk/android/api/org/webrtc/PeerConnection.java#L1231)）。**注意 Android 早于 C++ 一个世代**：`createOffer` 还收 `MediaConstraints`（Plan B 遗产），而 C++ 早已换成 `RTCOfferAnswerOptions`。

### 步骤 11：API 的演进工具

| 工具 | 语义 | 锚点 |
| --- | --- | --- |
| `RTC_EXPORT` | 共享库符号导出。静态库下展开为空；`WEBRTC_ENABLE_SYMBOL_EXPORT` 未定义时也为空 | [rtc_export.h:14-40](../../../webrtc/rtc_base/system/rtc_export.h#L14-L40) |
| `[[deprecated("...")]]` | 实际使用的废弃机制（本仓 **16 处**在 api/*.h） | 例：[rtp_sender_interface.h:71](../../../webrtc/api/rtp_sender_interface.h#L71)、[rtp_transceiver_interface.h:114](../../../webrtc/api/rtp_transceiver_interface.h#L114)、[rtp_transceiver_interface.h:149](../../../webrtc/api/rtp_transceiver_interface.h#L149) |
| `PLAN_B_ONLY` | 条件废弃宏，仅当 `WEBRTC_DEPRECATE_PLAN_B` 定义时才展开为 `[[deprecated]]` | [plan_b_only.h:15](../../../webrtc/rtc_base/system/plan_b_only.h#L15)；用例 [peer_connection_interface.h:798](../../../webrtc/api/peer_connection_interface.h#L798)、[:899](../../../webrtc/api/peer_connection_interface.h#L899) |
| `ABSL_DEPRECATE_AND_INLINE` | Abseil 的「废弃 + 转发」宏 | [array_view.h:24](../../../webrtc/api/array_view.h#L24) |
| `FieldTrialsView` | 不可变 field trial 查询，`Lookup` 纯虚 + `IsEnabled/IsDisabled` 基于前缀匹配 | [field_trials_view.h:31-45](../../../webrtc/api/field_trials_view.h#L31-L45) |
| `RTC_DCHECK_RUN_ON` | 线程断言，DCHECK 关闭时展开为空 | [sequence_checker.h:148](../../../webrtc/api/sequence_checker.h#L148) |
| `RTC_DCHECK_NOTREACHED` | 「这个默认实现不该被调到」，release 下同样可能静默 | [rtp_sender_interface.cc:21](../../../webrtc/api/rtp_sender_interface.cc#L21) |

**关于 `RTC_DEPRECATED` 与 `ABSL_DEPRECATED`：本仓里都不存在。** 全仓 `grep -rn "RTC_DEPRECATED" .` 只命中一份知识库文档 `knowledge_base/rules/general/todo-make-interface-methods-pure-virtual.md`（它是规则说明，不是定义）；`grep -rn "ABSL_DEPRECATED\b" api/` 无命中，api 里实际用的是 `ABSL_DEPRECATE_AND_INLINE`。任务描述里提到的这两个宏在 66bfea4 这个提交上**未确认存在**，写代码时不要用。ObjC 侧另有 `RTC_OBJC_DEPRECATED`（`sdk/objc`，如 `RTCFieldTrials.h:31`），那是 SDK 层的独立宏。

`FieldTrialsView` 的注入点有两处，且优先级明确：`PeerConnectionFactoryDependencies` 级别（影响所有 PC），以及 `PeerConnectionDependencies::trials` —— 后者**覆盖**前者（[peer_connection_interface.h:1437-1439](../../../webrtc/api/peer_connection_interface.h#L1437-L1439)）。`FieldTrialsView` 本身「保证不可变」（[field_trials_view.h:23-30](../../../webrtc/api/field_trials_view.h#L23-L30)），且注释明确「不保证 key-value 语义随时间保持，变更也不公告」——所以 field trial 是**比 api 更弱**的契约。

实际被 field trial 控制的分支（api 层看不到，实现层才有）：`WebRTC-FlexFEC-03`（[media_session.cc:165](../../../webrtc/pc/media_session.cc#L165)）、`WebRTC-PayloadTypesInTransport`（[codec_vendor.cc:1628](../../../webrtc/pc/codec_vendor.cc#L1628)）、`WebRTC-SynchronousDestructors`（[connection_context.cc:172](../../../webrtc/pc/connection_context.cc#L172)）。**API 头文件里没有任何 `IsEnabled` 调用**——这是好事，说明契约不随 trial 变化；但反过来意味着「同一个 API 调用在不同 trial 下行为不同」，文档里查不到。

---

## handoff

**H2（02 → 03/08/09）：能调什么、回调在哪个线程。**

给 **03（SDP 协商）**：
- 协商四件套的签名与完成语义：`CreateOffer` [peer_connection_interface.h:1017](../../../webrtc/api/peer_connection_interface.h#L1017)、`CreateAnswer` [:1022](../../../webrtc/api/peer_connection_interface.h#L1022)、新式 `SetLocalDescription` [:1036](../../../webrtc/api/peer_connection_interface.h#L1036)、新式 `SetRemoteDescription` [:1065](../../../webrtc/api/peer_connection_interface.h#L1065)；旧式签名 [:1053](../../../webrtc/api/peer_connection_interface.h#L1053)、[:1075](../../../webrtc/api/peer_connection_interface.h#L1075)。
- **三套 observer 不要混**：见步骤 5。要给下游说清「新式是立刻、旧式是 posted（有竞态）」。
- `SdpType` 在 [jsep.h:188](../../../webrtc/api/jsep.h#L188)；`kRollback` 的实现分叉在 [sdp_offer_answer.cc:3230](../../../webrtc/pc/sdp_offer_answer.cc#L3230)。
- `SessionDescriptionInterface` 有 `SequenceChecker`，交接前必须 `RelinquishThreadOwnership()`（[jsep.h:331](../../../webrtc/api/jsep.h#L331)）。
- 状态机回调入口：`OnSignalingChange` [peer_connection_interface.h:1286](../../../webrtc/api/peer_connection_interface.h#L1286)、`OnIceGatheringChange` [:1334](../../../webrtc/api/peer_connection_interface.h#L1334)、`OnIceCandidate` [:1338](../../../webrtc/api/peer_connection_interface.h#L1338)、`OnTrack` [:1377](../../../webrtc/api/peer_connection_interface.h#L1377)、`OnAddTrack` [:1364](../../../webrtc/api/peer_connection_interface.h#L1364)、`OnNegotiationNeededEvent` [:1312](../../../webrtc/api/peer_connection_interface.h#L1312)。

给 **08（视频链路）**：
- 发送侧入口 `RtpSenderInterface`（[rtp_sender_interface.h:55](../../../webrtc/api/rtp_sender_interface.h#L55)）：`SetTrack`（[:60](../../../webrtc/api/rtp_sender_interface.h#L60)）、`init_send_encodings`（[:95](../../../webrtc/api/rtp_sender_interface.h#L95)）、`GetParameters/SetParameters`（[:97](../../../webrtc/api/rtp_sender_interface.h#L97)/[:108](../../../webrtc/api/rtp_sender_interface.h#L108)）、`SetEncoderSelector`（[:150](../../../webrtc/api/rtp_sender_interface.h#L150)）、`GenerateKeyFrame`（[:172-175](../../../webrtc/api/rtp_sender_interface.h#L172-L175)）、`CreateEncodedVideoFrameInjector`（[:186-190](../../../webrtc/api/rtp_sender_interface.h#L186-L190)）。
- 采集侧：`VideoTrackSourceInterface`（[media_stream_interface.h:115](../../../webrtc/api/media_stream_interface.h#L115)），**注意线程分裂**——接口本身在 signaling thread，但 `VideoSourceInterface<VideoFrame>` 的方法在 network thread（[media_stream_interface.h:110-114](../../../webrtc/api/media_stream_interface.h#L110-L114)）；实现侧 `VideoTrack::AddOrUpdateSink` 打的是 `worker_thread_` 的 check（[video_track.cc:55-59](../../../webrtc/pc/video_track.cc#L55-L59)），而 worker thread 已并入 network thread（见坑 3）。
- 每编码参数是 11 的输入：`RtpEncodingParameters`（[rtp_parameters.h:597](../../../webrtc/api/rtp_parameters.h#L597)）+ `DegradationPreference`（[:182](../../../webrtc/api/rtp_parameters.h#L182)）。
- 注入点：`FrameTransformerHost::SetFrameTransformer`（[frame_transformer_interface.h:218-222](../../../webrtc/api/frame_transformer_interface.h#L218-L222)），实现侧 check 在 network thread（[rtp_receiver.cc:180-183](../../../webrtc/pc/rtp_receiver.cc#L180-L183)）。

给 **09（音频链路）**：
- 接收侧：`RtpReceiverInterface`（[rtp_receiver_interface.h:66](../../../webrtc/api/rtp_receiver_interface.h#L66)），`SetJitterBufferMinimumDelay`（[:111](../../../webrtc/api/rtp_receiver_interface.h#L111)）是音频抖动缓冲延迟的唯一 API 入口。
- 音频 sink **不在 receiver 上**：`AudioTrackInterface::AddSink/RemoveSink`（[media_stream_interface.h:318-319](../../../webrtc/api/media_stream_interface.h#L318-L319)）、`AudioSourceInterface::AddSink/RemoveSink`（[:282-283](../../../webrtc/api/media_stream_interface.h#L282-L283)）、sink 接口 `AudioTrackSinkInterface`（[:206-255](../../../webrtc/api/media_stream_interface.h#L206-L255)，三个 `OnData` 重载逐层降级调用）。
- 采集参数：`AudioSourceInterface::options()`（[:288](../../../webrtc/api/media_stream_interface.h#L288)），`CreateAudioSource(options)` 的 options 会**提升到 media engine 全局**（[peer_connection_interface.h:1592-1598](../../../webrtc/api/peer_connection_interface.h#L1592-L1598)）。
- 全局开关：`SetAudioPlayout` / `SetAudioRecording`（[:1165](../../../webrtc/api/peer_connection_interface.h#L1165)、[:1170](../../../webrtc/api/peer_connection_interface.h#L1170)）。

**上游 H1 已给的**：`scoped_refptr` 所有权、`SequenceChecker` 语义——本篇只用不重述。

---

## 读源码时的坑

**坑 1：`api/g3doc/threading_design.md` 说「不保证回调线程」，但头文件注释说「都在 signaling thread」——两句都对，指的是不同东西。**
g3doc 的原文在 [threading_design.md:37-39](../../../webrtc/api/g3doc/threading_design.md#L37-L39)；头文件的承诺在 [peer_connection_interface.h:1238-1243](../../../webrtc/api/peer_connection_interface.h#L1238-L1243)。差别在于「signaling thread」是一个**你传进去的**线程（[peer_connection_interface.h:1475-1476](../../../webrtc/api/peer_connection_interface.h#L1475-L1476)），API 保证回调落在它上面、但**不保证它就是你以为的 client thread**（尤其用不带线程参数的工厂时，线程是库造的）。实现在 `RunWithObserver` 里用 `RTC_DCHECK_RUN_ON(signaling_thread())` 双重确认（[peer_connection.cc:3214-3216](../../../webrtc/pc/peer_connection.cc#L3214-L3216)、[peer_connection.h:324-326](../../../webrtc/pc/peer_connection.h#L324-L326)）。**结论：按「会在 signaling thread、但不是你的线程」写代码，两边都不违背。**

**坑 2：`PROXY_METHOD` 全部是同步阻塞的，而你根本没在代码里看到 Event。**
`ApiFunction`/`MethodCall` 的 `Marshal(Thread* t)` 逻辑是：`t->IsCurrent()` 就直接 invoke，否则 `t->PostTask(...)` 然后 `event_.Wait(Event::kForever)`（[proxy.h:110-121](../../../webrtc/pc/proxy.h#L110-L121)、Const 版在 [:147-158](../../../webrtc/pc/proxy.h#L147-L158)）。所以你在 client thread 上调 `GetSenders()` 会被**阻塞**到 signaling thread 处理完。这正是 g3doc 警告「看起来像查询的函数其实会跳线程」的落地方式（[threading_design.md:23-29](../../../webrtc/api/g3doc/threading_design.md#L23-L29)）：两次 `increment(x)` 之间可能插入了整个队列的活动。`BEGIN_PROXY_MAP` 宏在 [proxy.h:287](../../../webrtc/pc/proxy.h#L287)，`PeerConnection` 的具体展开在 [peer_connection_proxy.h:57](../../../webrtc/pc/peer_connection_proxy.h#L57)。

**坑 3：`worker thread` 已经从 API 里被删除，但实现层还在到处 check 它。**
[peer_connection_interface.h:1472-1475](../../../webrtc/api/peer_connection_interface.h#L1472-L1475) 明说「network thread 同时用作 worker thread，对独立 worker thread 的支持已移除」，并且留了个标记宏 `WEBRTC_REMOVED_WORKER_THREAD`（[:1457](../../../webrtc/api/peer_connection_interface.h#L1457)）。但 `pc/video_track.cc` 的注释仍然写「AddOrUpdateSink 和 RemoveSink 应该在 worker thread 上调用」、check 也仍是 `RTC_DCHECK_RUN_ON(worker_thread_)`（[video_track.cc:55-59](../../../webrtc/pc/video_track.cc#L55-L59)），`VideoTrack` 成员就叫 `worker_thread_`（[video_track.h:73](../../../webrtc/pc/video_track.h#L73)）。**读到 "worker thread" 时一律往 network thread 上翻**，否则会去找一个不存在的线程对象。

**坑 4：`RTC_DCHECK_NOTREACHED` 藏在默认实现里，函数看起来「可选实现」，实际一调就崩。**
`RemoveTrackOrError` 的默认实现是 `RTC_CHECK_NOTREACHED()`（[peer_connection_interface.h:838-842](../../../webrtc/api/peer_connection_interface.h#L838-L842)）；`SetParametersAsync` 默认实现 `RTC_DCHECK_NOTREACHED()`（[rtp_sender_interface.cc:18-22](../../../webrtc/api/rtp_sender_interface.cc#L18-L22)）；`RtpSenderInterface::SetEncoderSelector(scoped_refptr<...>)` 默认也是 `RTC_DCHECK_NOTREACHED()`（[rtp_sender_interface.h:150-154](../../../webrtc/api/rtp_sender_interface.h#L150-L154)）；`RtpReceiverInterface::CreateSframeDecryptorOrError` 同样（[rtp_receiver_interface.h:151-157](../../../webrtc/api/rtp_receiver_interface.h#L151-L157)）；`RtpTransceiverInterface::SframeEnabled` 也是（[rtp_transceiver_interface.h:184-187](../../../webrtc/api/rtp_transceiver_interface.h#L184-L187)）。这些默认实现的存在理由是「下游 mock 还没更新」（注释里的 TODO 都这么说），**不代表接口可选**。判据：默认体里出现 `RTC_DCHECK_NOTREACHED` / `RTC_CHECK_NOTREACHED` 的，一律视为纯虚。

**坑 5：`RtpEncodingParameters` 里有一堆「注释承认没按它说的实现」的字段。**
`bitrate_priority` 说「每个 encoding 一个值」，但注释紧接着承认「目前整个 sender 只用第一个 encoding 的值」（[rtp_parameters.h:618-630](../../../webrtc/api/rtp_parameters.h#L618-L630)）；`max_bitrate_bps` 注释自曝「实际设的是 audio+video 的总带宽，这是从 `b=AS` 继承来的错误」（[:640-649](../../../webrtc/api/rtp_parameters.h#L640-L649)）；`ssrc` 未设时是 wildcard，但**选的什么值不会从 `GetParameters` 回读**（[:602-608](../../../webrtc/api/rtp_parameters.h#L602-L608)）。做自适应（08/11）时不能照字段名推行为，必须回实现层确认。

**坑 6：`SessionDescriptionInterface` 是 `final` class 而不是 interface，而且它会自己锁线程。**
名字带 `Interface` 却 `final`（[jsep.h:224](../../../webrtc/api/jsep.h#L224)），构造是 protected、靠 `Create()` 静态工厂（[:230-236](../../../webrtc/api/jsep.h#L230-L236)）。内部 `SequenceChecker` 初始 `kDetached`（[:352-353](../../../webrtc/api/jsep.h#L352-L353)），任何 `AddCandidate` 之类都会 attach 到当前线程；**跨线程传它必须显式 `RelinquishThreadOwnership()`**（[:327-331](../../../webrtc/api/jsep.h#L327-L331)），否则下一个线程上的 `RTC_DCHECK_RUN_ON` 直接炸。`IceCandidateInterface` 现在只是 `using` 别名（[:115-118](../../../webrtc/api/jsep.h#L115-L118)），想继承它做 mock 会失败。

**坑 7：`api/README.md` 的「少用 struct」是方向，不是现状。**
[README.md:17](../../../webrtc/api/README.md#L17) 要求优先 class，但 `RTCConfiguration`（[peer_connection_interface.h:343](../../../webrtc/api/peer_connection_interface.h#L343)）、`RtpParameters`（[rtp_parameters.h:855](../../../webrtc/api/rtp_parameters.h#L855)）、`RtpEncodingParameters`（[:597](../../../webrtc/api/rtp_parameters.h#L597)）、`RtpTransceiverInit`（[rtp_transceiver_interface.h:35](../../../webrtc/api/rtp_transceiver_interface.h#L35)）、`BitrateSettings`（[bitrate_settings.h:25](../../../webrtc/api/transport/bitrate_settings.h#L25)）、`PeerConnectionDependencies`（[peer_connection_interface.h:1407](../../../webrtc/api/peer_connection_interface.h#L1407)）都还是 struct。这些 struct 的共同特征是：手写拷贝构造 + 手写 `operator==`（如 [peer_connection_interface.cc:76](../../../webrtc/api/peer_connection_interface.cc#L76)），而且 `RTCConfiguration` 里专门留了注释「加字段别忘了更新 operator==」（[peer_connection_interface.h:714-717](../../../webrtc/api/peer_connection_interface.h#L714-L717)）——这就是 struct 难以演进的直接代价。

**坑 8：`api/` 自己也破了「不 include 外部头」的规则，白名单就写在 `api/DEPS` 里。**
[README.md:12-14](../../../webrtc/api/README.md#L12-L14) 说的是「如果可能的话」，实际 `api/peer_connection_interface.h` 就 include 了 `media/base/media_config.h`（[peer_connection_interface.h:131](../../../webrtc/api/peer_connection_interface.h#L131)），并靠 `api/DEPS` 里的单文件白名单放行（[api/DEPS:156](../../../webrtc/api/DEPS#L156)，同一段还放行了 `p2p/base/port_allocator.h`、`rtc_base/thread.h` 等）。所以「api 只依赖 api」是**有账可查的技术债**，不是既成事实。看到 api 头里 include 非 api 头时，去 `api/DEPS` 找对应的 `specific_include_rules`，那里记录了谁批的、为什么（多数带 bug 号或 TODO）。
