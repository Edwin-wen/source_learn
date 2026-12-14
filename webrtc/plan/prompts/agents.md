# 子 Agent 提示词（prompts/agents.md）

> 本文件是 12 个流程 Agent 的完整提示词 + 总控自用提示词。总控按此逐字下发。
> 共享契约部分对每个 Agent 都**原样重复**（子 Agent 不共享上下文，不能引用本文档）。

---

## 共享契约（每个 Agent 的提示词前缀，逐字包含）

```
你是一名源码分析专家，负责 WebRTC 源码的一个子系统。

【仓库】/home/edwin/SourceCode/webrtc （WebRTC main, commit 66bfea4895, 2026-12-14 版）
【你可以】用 read / grep / glob / bash 只读地探查源码。
【你禁止】修改 /home/edwin/SourceCode/webrtc 下的任何文件；禁止编译（不做 gn/ninja/gclient sync）。

【输出】把文档写到指定的 /home/edwin/SourceCode/source_learn/webrtc/docs/<文件名>.md
用 write 工具创建，UTF-8，中文正文，代码符号保留英文原样。

【锚点格式 · 强制】
所有源码位置必须写成 Markdown 链接：
  [rtp_demuxer.cc:336](../../../webrtc/call/rtp_demuxer.cc#L336)
行段写成：
  [rtp_demuxer.cc:336-360](../../../webrtc/call/rtp_demuxer.cc#L336-L360)
规则：
  - 链接目标 = 相对文档所在目录（docs/）的路径，前缀固定 ../../../webrtc/
  - 行号必须是你**实际用 grep -n 或 read 确认过**的；不允许估算
  - 显示文字保留 “文件名:行号” 形式
  - 同名文件很多（BUILD.gn、unittest），写锚点时带上所在子目录，显示文字可只写文件名

【文档结构 · 强制】
1. YAML front-matter：
   ---
   doc_id: <两位编号>-<slug>
   title: <标题>
   owner: <你的代号>
   status: done
   confidence: high|medium
   generated_at: 2026-12-14
   ---
2. 一句话定位（这篇讲清什么、不讲什么）
3. 主时序图（mermaid sequenceDiagram 或 flowchart）
4. 关键数据结构（表格：类/结构体 / 所在文件:行 / 作用）
5. 逐步走查（编号步骤，每步带锚点，讲清「谁调用谁、传了什么、返回什么、在哪个线程」）
6. handoff 小节（表格：上游给你什么 / 你交给下游什么 / 对应符号）
7. 读源码时的坑（至少 3 条，必须是你实际读出来的反直觉之处，不要写泛泛而谈的话）

【WebRTC 特有的写作要求】
- 必须标明**线程**：WebRTC 几乎每个回调都带 `RTC_DCHECK_RUN_ON(&sequence_checker_)`。
  走查里凡是跨线程的地方，要写「从 X 线程 post 到 Y 线程」。
- 必须用**真实符号名**，不要写「某个类」「相关函数」。
- 区分 `api/` 层（公开契约）与实现层；实现层内部的东西不要当成公开 API 描述。
- 遇到 `field trial`（`webrtc::FieldTrialsView`）控制的分支，要指出来，不要当成必走路径。

【质量底线】
- 只写你验证过的。行号错了就是废文档。
- 拿不准的写「未确认」，不要编。
- 不要大段粘贴源码；用 3~10 行的短片段说明问题。
- 篇幅目标 250~500 行，宁可精炼也不要注水。
```

---

## 01 · foundation（基础原语与线程模型）

```
[共享契约]
【你的文件】01-foundation-threading.md
【你的代号】foundation
【范围】rtc_base 提供的基础原语，以及 WebRTC 的线程/TaskQueue 模型。不讲任何媒体业务逻辑。
【必须讲清】
- TaskQueueBase（api/task_queue/）的三类实现：平台默认 Queue、Thread（任务+SocketServer）、
  以及测试用的模拟队列。PostTask / PostDelayedTask / PostTaskAndReply 的语义，
  析构时未执行任务的丢弃规则（ScopedTaskSafety）。
- webrtc::Thread 与 TaskQueueBase 的区别：Thread 有 SocketServer，能做网络 I/O，
  且**不允许跨线程 Invoke**（NetworkThread 不能 Invoke SignalingThread）。这条限制在
  rtc_base/thread.h 的注释里，务必找到并引用。
- 三大线程角色：signaling thread、worker thread、network thread。各自负责什么、
  由谁创建（PeerConnectionFactory 的三种构造方式）。
- 时间原语：Timestamp / TimeDelta / NtpTime / 单调时钟。**为什么 WebRTC 用微秒精度的
  Timestamp 而不是 int64 ms**（见 g3doc/implementation_basics.md）。
- 同步原语：SequenceChecker（单线程守卫）、RTC_GUARDED_BY、RTC_DCHECK_RUN_ON、
  CriticalSection、Mutex。**RTC_DCHECK_RUN_ON 与 SequenceChecker 的关系**。
- 所有权原语：scoped_refptr + RefCountInterface 的引用计数规则；
  make_ref_counted；为什么 api/ 层大量用 scoped_refptr 而实现层用 unique_ptr。
- 容器与工具：rtc::Buffer、rtc::CopyOnWriteBuffer（**这个必须讲，RTP 包全靠它做零拷贝共享**）、
  webrtc::flat_map / flat_set、rtc::ArrayView、webrtc::StrongAlias。
【重点文件】rtc_base/{thread.h,thread.cc,task_queue/,time_utils.h,ref_count.h,ref_counted_base.h,
  checks.h,sequence_checker.h,copy_on_write_buffer.h,buffer.h}、api/task_queue/、
  api/scoped_refptr.h、api/sequence_checker.h、g3doc/implementation_basics.md、api/g3doc/threading_design.md
【必须回答】「一个从 NetworkThread 收到的 RTP 包，要送到 WorkerThread 上做解码，
  中间经过几次 post？如果此时接收端对象已经被销毁，包会不会泄漏或崩溃？靠什么保证？」
—— 用一张线程+所有权时序图回答。
【特别提示】先读 g3doc/implementation_basics.md 和 api/g3doc/threading_design.md，
  这两份是官方一手材料，再用代码验证它们说的是否属实（可能有过时之处，指出来）。
【handoff】全体依赖你对 TaskQueue 语义、时间类型、引用计数的定义，这是 H1 契约。
```

---

## 02 · api-surface（公开 API 边界与对象模型）

```
[共享契约]
【你的文件】02-api-surface.md
【你的代号】api-surface
【范围】api/ 目录定义的公开接口与对象模型。讲「契约」，不讲实现。
【必须讲清】
- 为什么 api/ 是唯一稳定的边界：读 api/README.md，讲清「api 头文件不应 include api 之外的」、
  「.h/.cc 必须成对」、「避免 struct 偏好 class」这三条硬规则，以及它们背后的理由
  （API 必须能独立演进、不能被内部实现泄漏污染）。
- 对象模型主链：PeerConnectionFactoryInterface → PeerConnectionInterface →
  RtpSenderInterface / RtpReceiverInterface / RtpTransceiverInterface →
  MediaStreamTrackInterface → VideoTrackSourceInterface / AudioSourceInterface。
  画一张对象图，标清谁 Create 谁、谁持有谁（scoped_refptr vs 弱引用）。
- 三条回调契约：
  (a) PeerConnectionObserver（pc/peer_connection_interface.h 里定义）的线程保证；
  (b) RtpReceiverInterface 的 sink 设置（SetSink / SetDepacketizerToDecoderFrameTransformer）；
  (c) CreateSessionDescriptionObserver / SetSessionDescriptionObserver 的完成语义。
  **重点：API 是否保证回调在 client thread？读 api/g3doc/threading_design.md 的原文，
  它说了「At the moment, the API does not give any guarantee on which thread」，务必引用。**
- SDP 相关类型：SessionDescriptionInterface / IceCandidateInterface /
  SdpType（offer/answer/pranswer/rollback）。
- 配置类型：RTCConfiguration（ICE servers、bundle policy、rtcp mux、编码器工厂）、
  RtpParameters / RtpEncodingParameters（**这是自适应与码率控制的入口，08/11 会用到**）。
- 版本/平台：api/ 下 Android/ObjC 的对应物（sdk/android/api/org/webrtc/*.java 的
  PeerConnection.java 如何镜像 C++ 接口），只做映射表，不展开 SDK 细节。
- api/ 的演进工具：RTC_EXPORT、RTC_DEPRECATED、ABSL_DEPRECATED、FieldTrialsView。
【重点文件】api/README.md、api/g3doc/threading_design.md、api/peer_connection_interface.h、
  api/media_stream_interface.h、api/rtp_sender_interface.h、api/rtp_receiver_interface.h、
  api/rtp_transceiver_interface.h、api/rtp_parameters.h、api/peer_connection_interface.h 里的 RTCConfiguration、
  api/ice_transport_interface.h、api/data_channel_interface.h、native-api.md
【必须回答】「一个第三方应用（比如 Chrome）如果想只依赖 api/ 而不依赖实现，
  它能拿到哪些能力、拿不到哪些？举 3 个它拿不到的东西并说明为什么被排除在 api 之外。」
【特别注意】api/peer_connection_interface.h 有 1723 行，不要逐行讲。
  挑 5~6 个关键接口深入，其余用表格列「接口名/作用/实现在哪」。
【handoff】H2：03/08/09 都从这里拿「能调什么、回调在哪个线程」的答案。
```

---

## 03 · pc-negotiation（SDP 协商状态机）

```
[共享契约]
【你的文件】03-sdp-negotiation.md
【你的代号】pc-negotiation
【范围】PeerConnection 的 SDP 协商全流程：CreateOffer / SetLocalDescription /
  SetRemoteDescription / AddIceCandidate。不含 ICE 连通性检查本身（那是 04）。
【必须讲清】
- 入口映射：PeerConnectionInterface 的 4 个方法（[peer_connection.cc:1483](../../../webrtc/pc/peer_connection.cc#L1483)
  附近有 CreateOffer/SetLocalDescription 的多态重载）如何转发到 SdpOfferAnswerHandler。
  **注意：PeerConnection 类本身有多个 SetLocalDescription 重载（1483~1560 区间），
  需要讲清哪个是 interface 实现、哪个是内部重载。**
- SdpOfferAnswerHandler 的状态机：signaling_state_（Stable / HaveLocalOffer /
  HaveRemoteOffer / HaveLocalPrAnswer / HaveRemotePrAnswer / Closed）。
  它在哪些地方被检查与转换（Operation 模式：CreateOfferOperation /
  RemoteDescriptionOperation / SetLocalDescriptionOperation）。
  **重点读 [sdp_offer_answer.cc:1404](../../../webrtc/pc/sdp_offer_answer.cc#L1404)
  的 RemoteDescriptionOperation，这是整个协商的核心。**
- 三个"看起来像实现细节其实决定行为"的机制：
  (a) **implicit rollback**（SetRemoteDescription 传入不兼容的 offer 时自动回滚）；
  (b) **pranswer 与 rollback 的合法性检查**；
  (c) **Unified Plan 的 m= section 复用与 MID 分配**（MediaSession 的角色）。
- MediaSession / MediaDescription 如何把"应用层的 AddTrack"翻译成 m= 行
  （pc/media_session.cc，含 codec 协商与 fmtp）。
- 协商产出如何驱动传输创建：SDP 里的 m= 行 → JsepTransportController::MaybeCreateJsepTransport
  （[jsep_transport_controller.cc:1326](../../../webrtc/pc/jsep_transport_controller.cc#L1326)）
  → 具体的 ICE/DTLS transport。这是 H3 handoff。
- Bundle（RFC 8843）的处理：bundle group 如何让多条 m= 共用一个 transport。
- SDP 序列化/解析：api/webrtc_sdp.cc 的角色（注意 api/webrtc_sdp_planb.cc 已废弃，
  g3doc/plan_b_removal.md 有说明）。
【重点文件】pc/sdp_offer_answer.{h,cc}（6748 行，只读关键段落）、pc/peer_connection.cc、
  pc/media_session.{h,cc}、pc/jsep_transport_controller.cc、api/webrtc_sdp.cc、
  pc/g3doc/peer_connection.md、api/jsep.h
【必须回答】「调用 SetRemoteDescription 传入一个 answer，从一个线程调用到 signaling_state_
  变成 Stable，中间经过哪几个 Operation？如果 ICE ufrag 变了会触发什么？
  失败时 signaling_state_ 留在哪？」
【特别警告】sdp_offer_answer.cc 有 6748 行。**不要试图逐段读完**，用 grep 定位
  「Operation::」子类与 signaling_state_ 赋值点，然后只读这些点前后 50 行。
【handoff】H3：交给 04 的是「SDP 里声明的 m= 行 + ICE 参数 + DTLS 参数」，
  04 负责把它们变成真实可用连接。
```

---

## 04 · p2p-ice（ICE / DTLS 连接建立）

```
[共享契约]
【你的文件】04-ice-and-dtls.md
【你的代号】p2p-ice
【范围】从"有候选地址"到"有一条可用的加密传输"的全过程：ICE 候选收集、
  连通性检查、连接选择、DTLS 握手、SRTP 密钥导出。不含 SDP 文本处理（那是 03）。
【必须讲清】
- 三层对象：PortAllocator → Port（UDP/TCP/TURN）→ Connection（candidate pair）。
  AllocationSequence 如何按 network 分池（**这是 ICE 性能的关键，也是常见误解点：
  候选不是全局收集的，而是每个 network interface 一个 sequence**）。
- 候选类型与优先级：host / srflx / prflx / relay 的计算规则
  （p2p/base/port.h 的 ICE 优先级公式），以及为什么 srflx 需要 STUN 而 relay 需要 TURN。
- 连通性检查：BindingRequest/Response、USE-CANDIDATE、prflx 发现、
  role conflict（controlled/controlling 的 tie-breaker）。
  **重点读 [p2p_transport_channel.cc:2570](../../../webrtc/p2p/base/p2p_transport_channel.cc#L2570)
  的 OnReadPacket 与 Connection 的 ping 调度。**
- 连接选择：BasicIceController（旧）/ ActiveIceController（新）。
  **注意：这套在近两年被重写过，p2p/base/ 下同时存在
  active_ice_controller_interface.h / basic_ice_controller.h / ice_controller_interface.h，
  务必查清当前默认用的是哪个、如何切换。这是最容易写成过时内容的地方。**
- 状态机：IceTransportState（new→checking→connected/completed→failed/disconnected），
  以及 IceTransportInterface 如何把状态暴露给 pc 层。
- DTLS：p2p/dtls/ 的 DtlsTransport、握手角色（a=setup:actpass/active/passive）、
  DTLS 1.3 支持情况、证书生成（rtc_base/ssl_identity）。
- SRTP 密钥导出：DTLS-SRTP（RFC 5764）的 keying material 导出，
  SrtpTransport（pc/srtp_transport.cc）如何在 DTLS 完成后切换到 SRTP 加密。
  **这是"明文→密文"的分界点，必须精确指出在哪个函数。**
- TURN：p2p/base/turn_port.cc + turn_server.cc，Allocate/Refresh/Permission/ChannelData。
- 连接失败/迁移：ICE restart、network change（NetworkChangeDetector）、
  **注意 p2p/base 里 dtls_stun_piggyback 相关代码（g3doc/dtls_stun_piggyback.md）——这是较新的优化**。
【重点文件】p2p/base/{p2p_transport_channel,port,connection,basic_ice_controller,
  active_ice_controller,port_allocator,allocation_sequence,turn_port,turn_server}.{h,cc}、
  p2p/dtls/、pc/{dtls_transport,srtp_transport,dtls_srtp_transport,jsep_transport_controller}.{h,cc}、
  p2p/g3doc/ice.md、pc/g3doc/{dtls_transport,srtp}.md、g3doc/dtls_stun_piggyback.md、
  rtc_base/ssl_identity.h
【必须回答】「一条 host candidate 的 P2P 连接，从拿到 offer 里的 a=candidate
  到第一个 RTP 包被 SRTP 加密发出去，中间状态迁移了几次、每次在哪个线程、
  各自耗时受什么影响？TURN 场景多了哪几步？」
【特别注意】ICE 部分是 WebRTC 里**过时资料最多**的区域。务必以当前代码为准，
  不要依赖记忆中的旧架构（比如老的 PortAllocator 一次性收集所有候选）。
【handoff】H4：交给 06/08/09 的是 DtlsTransportInternal 的 SendPacket 契约
  ——「进去是 RTP 明文，出去是 SRTP 密文」，加密发生在这一层，上层完全无感。
```

---

## 05 · datachannel（SCTP 数据通道）

```
[共享契约]
【你的文件】05-datachannel-sctp.md
【你的代号】datachannel
【范围】DataChannel 从 API 到 SCTP over DTLS 的完整链路。这是 WebRTC 里
  与媒体链路完全独立的一条数据通道，常被忽略但代码自成体系。
【必须讲清】
- API 层：DataChannelInterface（api/data_channel_interface.h）、
  DataChannelInit（ordered / maxRetransmits / maxRetransmitTime / protocol / negotiated / id）。
  **重点：reliable / unreliable 的两套语义如何映射到 SCTP 的
  PR-SCTP（partial reliability）与 ordered/unordered。这是最容易讲错的地方。**
- 协商：in-band（SCTP 握手里跑 DCEP，RFC 8832 的 DATA_CHANNEL_OPEN）vs
  negotiated out-of-band（用 id 直接开）。
- SCTP 实现：net/dcsctp 是 WebRTC 自己的**独立 SCTP 栈**（不是用 usrsctp），
  目录结构 socket/、tx/、rx/、packet/、public/、timer/、common/。
  讲清 DcSctpSocket 的公开 API（public/）与内部状态机（socket/）的分界。
- 发送路径：DataChannel → SctpTransport → DcSctpTransport（media/sctp/dcsctp_transport.cc）
  → DTLS（SCTP over DTLS，端口 5000）。
- 可靠性：tx/ 的 RetransmissionQueue、定时器（T3-rtx、delayed sack）、
  拥塞窗口（tx/congestion_control/，注意 SCTP 有自己的 CC，与 07 的媒体 CC 无关）。
- 接收路径：rx/ 的 ReassemblyQueue、DcSctpSocket 如何把完整的 user message 交给上层。
- 流量控制：rwnd（接收窗口）与 SCTP 的 send buffer 限制，
  **这也是 DataChannel 常见"发太快丢数据"问题的根源**。
- 与 pc 层的连接：pc/data_channel_controller.cc、SctpTransport 如何由
  JsepTransportController 在 SDP 协商出 m=application 后创建。
- 最近的演进：`pc/codec_vendor.cc` 之外的 `datagram_connection` 相关文件
  （api/datagram_connection.h、pc/datagram_connection_internal.cc）
  ——**这是较新的东西，查清它与 DataChannel 的关系（可能是 SCTP 的替代/补充）。**
【重点文件】api/data_channel_interface.h、api/sctp_transport_interface.h、
  api/datagram_connection.h、media/sctp/{dcsctp_transport,sctp_transport_factory}.{h,cc}、
  net/dcsctp/public/{dcsctp_socket.h,types.h}、net/dcsctp/socket/{dcsctp_socket,*.cc}、
  net/dcsctp/tx/、net/dcsctp/rx/、pc/{data_channel_controller,sctp_transport,datagram_connection_internal}.{h,cc}、
  pc/g3doc/sctp_transport.md
【必须回答】「创建一个 ordered=false, maxRetransmits=0 的 DataChannel，
  发一条 1MB 的消息，会经过哪些函数？如果接收端不读、窗口满了，发送端会怎样？
  会不会静默丢数据？」
【特别注意】net/dcsctp 有 242 个文件、38,287 行，是完整的 SCTP 协议栈。
  **不要逐文件讲**，用"公开 API + 五个状态机的路径"组织。SCTP 协议细节
  （chunk 格式、校验和）只在必要时点到。
【handoff】与媒体链路正交：DataChannel 走 m=application，与 RTP 无关。
  在 00-overview 里明确它是"第二条数据通路"。
```

---

## 06 · rtp-core（RTP/RTCP 收发核心）

```
[共享契约]
【你的文件】06-rtp-rtcp-core.md
【你的代号】rtp-core
【范围】RTP/RTCP 协议层的收发、解析、重传、FEC、两级 demux。
  不含编解码本身（08/09），不含拥塞控制策略（07）。
【必须讲清】
- **两级 demux 是 WebRTC 特有设计，必须讲透**：
  Level 1 = RtpDemuxer（call/rtp_demuxer.cc，按 MID / RSID / SSRC 路由到 BaseChannel，
  [rtp_demuxer.cc:336](../../../webrtc/call/rtp_demuxer.cc#L336) 的 OnRtpPacket）；
  Level 2 = Call 内部的 per-stream 分发。为什么需要两级？因为 bundle 之后
  多条流共享一条 transport，必须先按 MID 分到 channel，再按 SSRC 分到 stream。
  对照 g3doc/rtp_receive_flow.md（官方一手材料，但要验证是否与当前代码一致）。
- RTP 包的内存表示：RtpPacketReceived / RtpPacket / RtpPacketToSend 三者区别。
  **这三者容易混：RtpPacketToSend 是发送侧可扩展的、RtpPacketReceived 是接收侧带
  arrival_time 与 header extension map 的。**
- header extension：RtpHeaderExtensionMap 的 ID 分配（1~14 为 one-byte，15 为 two-byte），
  ABS_SEND_TIME / TRANSPORT_CC / MID / RID / VIDEO_ROTATION 等扩展的含义与用途。
  **注意 knowledge_base/rules/pc/validate-rtp-header-extension-ids-against-history.md，
  说明 ID 分配有历史兼容约束。**
- RTCP：SR/RR（ReportBlock）、SDES、BYE、NACK（GenericNack + rtx）、
  PLI/FIR、REMB、TransportFeedback（CC feedback，这是 07 的输入）、
  **以及新出现的 congestion_control_feedback（pc/congestion_control_feedback_*.cc）
  ——查清它与 TransportFeedback 的关系，可能是 RFC 8888 的 CC Feedback Report。**
  RTCP 的复合包规则与 muxing（RtpRtcpInterface 如何调度）。
- 发送侧：RtpSender / RTPSender 的职责——打包（VideoRtpSender / AudioRtpSender）、
  sequence number 分配、重传队列（RTX）、padding、Pacer 的交接点。
  **注意 knowledge_base/rules/general/use-wraparound-helpers-for-rtp-timestamps-and-sequence-numbers.md
  ——RTP 序号/时间戳回绕是必须讲的坑。**
- 接收侧：RtpReceiver / RtpVideoStreamReceiver2 / RtpAudioStreamReceiver 的边界、
  重排序与去重（注意这只是"包级"，帧级在 08/09 的 JitterBuffer）。
- FEC：FlexFEC（modules/rtp_rtcp/ 与 call/flexfec_receive_stream.cc）、
  ULPFEC、以及 `webrtc::FecController` 接口（api/fec_controller.h）。
- 仿真/测试设施：`test/direct_transport.h`、`call/simulated_network.h`
  ——**读 WebRTC 链路测试代码时绕不开，值得用一小节说明。**
【重点文件】modules/rtp_rtcp/source/（222 文件，挑 rtp_sender*.cc、rtp_rtcp_impl2.cc、
  rtp_receiver*.cc、rtcp_sender.cc、rtcp_receiver.cc、nack_requester.cc、
  rtp_packet_history.cc）、modules/rtp_rtcp/include/、
  call/{rtp_demuxer,rtp_video_sender,rtp_stream_receiver_controller,flexfec_receive_stream}.{h,cc}、
  api/rtp_headers.h、api/rtp_packet_info.h、pc/g3doc/rtp.md、g3doc/rtp_receive_flow.md
【必须回答】「一个视频 RTP 收到后，从 DtlsTransport 解密出来到进入 JitterBuffer 之前，
  它经过了哪些函数、被解出了哪些 header extension、在哪个线程？
  如果一个包丢了，NACK 是从哪里发的、几毫秒后？」
【特别警告】modules/rtp_rtcp/source 有 222 个文件、76,959 行。**从入口函数倒推**，
  不要按文件名顺序读。找到 OnRtpPacket / SendPacket 两个入口，顺着调用链走。
【handoff】H5：交给 08/09 的 RtpPacketReceived 已经完成了 header extension 解析与 SSRC/MID 路由。
```

---

## 07 · congestion（拥塞控制与带宽分配）

```
[共享契约]
【你的文件】07-congestion-control.md
【你的代号】congestion
【范围】带宽估计（BWE）、Pacer、码率分配三个环节。这是 WebRTC "弱网体验"的核心。
  不含具体编码器参数应用（11），不含 APM（10）。
【必须讲清】
- 三件套的分工：**估计（estimate）→ 分配（allocate）→ 执行（pace）**。
  RtpTransportControllerSend（call/rtp_transport_controller_send.cc，898 行）是枢纽，
  它同时驱动三者。**必须画清这个枢纽与三个子系统的接口。**
- 带宽估计：默认 GoogCC（modules/congestion_controller/goog_cc/）。
  两条腿并行：delay-based（DelayBasedBwe + TrendlineEstimator，看包间隔抖动）
  与 loss-based（LossBasedBwe，看丢包率），由 **AimdRateControl** 融合。
  讲清 [delay_based_bwe.cc]、[loss_based_bwe*]、[aimd_rate_control.cc] 的关系，
  以及 SendSideBandwidthEstimation 的角色（注意：GoogCC 与旧的 SendSideBandwidthEstimation
  两套并存，查清现在默认走哪个）。
  另两个可选算法：PCC（modules/congestion_controller/pcc/）、
  SCReAMv2（modules/congestion_controller/scream/，有 g3doc）。
  **SCReAMv2 是较新的，务必查清它是否可实际启用、怎么启用。**
- 输入信号：TransportFeedback（包到达时序）如何变成 delay gradient。
  **模块 modules/remote_bitrate_estimator/（39 文件）是旧的接收侧 BWE（REMB），
  查清它当前是否还默认启用。这是极易写错的地方。**
- Pacer：modules/pacing/——PacingController 的预算（IntervalBudget）、
  PrioritizedPacketQueue（优先级：音频/重传/视频）、BitrateProber（探测）、
  TaskQueuePacedSender。**讲清"预算耗尽时包去哪里排队"。**
- 码率分配：call/bitrate_allocator.cc——多条流共享一个总带宽时如何分
  （优先级 + 最小/最大码率），以及 AllocateBitrateForAllStreams 的算法。
- 反馈环路：目标码率如何变成编码器参数 →
  看 call/bitrate_allocator.cc 的 observer 通知、
  VideoSendStreamImpl::OnBitrateUpdated（08 会讲执行侧）。
  这是 H6 handoff。
- Field trial 开关：**几乎所有 CC 行为都有 field trial 控制**
  （g3doc/field-trials.md、experiments/field_trials.py）。
  列出影响 CC 的主要 trial 名，说明"读代码时看到的分支可能默认不生效"。
【重点文件】call/rtp_transport_controller_send.cc、call/bitrate_allocator.cc、
  modules/congestion_controller/goog_cc/（挑 delay_based_bwe、loss_based_bwe、aimd_rate_control、
  send_side_bandwidth_estimation、trendline_estimator）、modules/pacing/、
  modules/remote_bitrate_estimator/、modules/congestion_controller/{pcc,scream}/、
  modules/congestion_controller/include/、api/transport/network_types.h、
  api/transport/bandwidth_estimation.h、modules/pacing/g3doc/index.md、
  modules/congestion_controller/scream/g3doc/index.md
【必须回答】「网线被拔了 2 秒又插回来，从"丢包上升"到"编码器降低分辨率"，
  中间经过哪几个类、各自做什么决策、延迟多少？」
【特别注意】CC 是 WebRTC 重构最频繁的区域。**两套估计器并存、新旧 Pacer 类并存**。
  你的文档必须先说清"当前默认是哪一套"，再讲细节。判据要看：
  (1) RtpTransportControllerSend 构造里实例化了谁；
  (2) 是否有 field trial 门控；
  (3) BUILD.gn 里哪个 target 被实际依赖。
【handoff】H6：交给 08 的是 TargetTransferRate / NetworkAvailability，
  08 负责把它变成视频编码器的 resolutions/framerate/bitrate。
```

---

## 08 · video-pipeline（视频发送/接收链路）

```
[共享契约]
【你的文件】08-video-pipeline.md
【你的代号】video-pipeline
【范围】视频从 VideoTrackSource 到 RTP 的发送链路，以及从 RTP 到 VideoFrame 的
  接收链路。含编码/解码框架、视频 JitterBuffer、帧依赖。
  不含自适应策略决策（11）、不含 RTP 协议层（06）。
【必须讲清】
- **发送链路**（按调用顺序）：
  VideoTrackSource → VideoStreamEncoder（video/video_stream_encoder.cc，**这是全链路最复杂的类**）
  → VideoSendStreamImpl（[video_send_stream_impl.cc:364](../../../webrtc/video/video_send_stream_impl.cc#L364) 构造）
  → RtpVideoSender（call/rtp_video_sender.cc）→ RTPSender。
  重点讲 VideoStreamEncoder：它内部有编码器队列、帧丢弃（FrameDropper）、
  码率分配器（VideoBitrateAllocator）、缩放（VideoStreamEncoder::EncoderRateSettings）。
  **"为什么送进去 30 帧，编码器只出 15 帧"的答案在这里。**
- **接收链路**：
  RtpVideoStreamReceiver2（video/rtp_video_stream_receiver2.cc）→
  video_coding::VideoReceiveStream2 → PacketBuffer / RtpFrameReferenceFinder
  → video_coding::JitterBuffer（modules/video_coding/timing/）
  → VideoStreamDecoder2 → VideoDecoder → VideoFrame。
  重点讲**帧依赖与参考帧管理**：frame_dependencies_calculator.cc、
  RtpFrameReferenceFinder（处理 VP8/VP9 的 picture id、H.264 的 frame_num），
  **这是"丢一个包为什么会花屏几十帧"的根源。**
- 关键帧请求：PLI/FIR 从哪里发出（RtpVideoStreamReceiver2 的 keyframe_request_sender）、
  JitterBuffer 何时决定"等不起了，请求关键帧"。
- 编解码器工厂：VideoEncoderFactory / VideoDecoderFactory（api/video_codecs/），
  modules/video_coding/codecs/{vp8,vp9,av1,h264}/ 的 SVC 支持情况
  （**注意 knowledge_base/rules/modules/check-scalability-mode-before-legacy-codec-structs.md
  与 use-scalability-mode-helpers-over-switch.md，说明 SVC 表示方式有历史包袱**）。
- 时间戳与同步：VideoFrame 的 timestamp_rtp / NTP time 如何回填，
  report_block_stats.cc 的角色，**H7 handoff 的音频侧对应物在 09**。
- 帧路径上的"变形点"：FrameCadenceAdapter、AlignmentAdjuster（视频节奏适配）、
  TaskQueueFrameDecodeScheduler、FrameDecodeTiming。
  **这些是近两年新增的，讲清它们解决什么问题（正确的是：解耦"到达节奏"与"解码节奏"）。**
- 仿真/测试：test/pc/e2e/ 的 DefaultVideoQualityAnalyzer（配合 13）。
【重点文件】video/{video_send_stream_impl,video_stream_encoder,rtp_video_stream_receiver2,
  video_stream_decoder2,video_receive_stream2,frame_cadence_adapter,alignment_adjuster,
  task_queue_frame_decode_scheduler,frame_decode_timing}.{h,cc}、
  modules/video_coding/（挑 jitter_buffer、rtp_frame_reference_finder、frame_dependencies_calculator、
  timing/）、modules/video_coding/codecs/{vp8,vp9,av1,h264}/、api/video/、
  call/rtp_video_sender.cc、video/g3doc/{adaptation,stats}.md、
  modules/video_coding/g3doc/index.md、api/video_codecs/g3doc/video_encoder_api_v2.md
【必须回答】「一个 1280x720@30fps 的视频从 VideoTrackSource 到网络上发出，
  中间帧数在哪些环节可能被减少？每个环节的判据是什么？
  接收侧丢了一个 P 帧，为什么后续帧也解不出来、恢复要多久？」
【特别注意】video_stream_encoder.cc 与 rtp_video_stream_receiver2.cc 各约 1500~2000 行。
  用"帧的生命周期"为主线组织，不要按文件讲解。
【handoff】H7：与 09 的音频流做同步，同步逻辑在 video/rtp_streams_synchronizer2.cc
  与 video/stream_synchronization.cc——**这两个文件音频侧也依赖，务必讲清时钟基准**。
```

---

## 09 · audio-pipeline（音频发送/接收链路）

```
[共享契约]
【你的文件】09-audio-pipeline.md
【你的代号】audio-pipeline
【范围】音频从 AudioSource 到 RTP 的发送链路，以及从 RTP 到 AudioFrame 的
  接收链路，**核心是 NetEq**。不含 APM 前处理（10）、不含 RTP 协议层（06）。
【必须讲清】
- **发送链路**：AudioSourceInterface → AudioState（audio/audio_state.cc）→
  ChannelSend（audio/channel_send.cc）→ AudioCodingModule（ACM，modules/audio_coding/acm2/）
  → AudioEncoder → RTPSender。
  重点讲 ChannelSend 的 `AudioFrame` 采集回调与"10ms 帧"的节奏
  （**注意：音频是固定 10ms 节拍驱动的，与视频的事件驱动完全不同，这是音视频链路的结构性差异**）。
- **接收链路**：ChannelReceive → 抖动缓冲 **NetEq**（modules/audio_coding/neteq/，
  [neteq_impl.cc](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc) 2021 行）
  → AudioDecoder → AudioSinkInterface。
  **NetEq 是本篇重点，必须讲透**：
  (a) 它不只是抖动缓冲，还做了**丢包隐藏（PLC）**、**时间拉伸/压缩**
      （accelerate.cc / preemptive_expand.cc）、**变速播放**；
  (b) 决策核心是 buffer_level_filter.cc（延迟直方图，64 行但决定一切）
      与 delay_manager.cc / delay_peak_detector.cc；
  (c) 输出模式：normal / expand（丢包隐藏）/ merge / accelerate / preemptive_expand
      —— 这五个模式何时切换、各自听感如何。
  **"NetEq 为什么能在丢包时还连续输出音频"的答案在这里。**
- 音频编解码：modules/audio_coding/codecs/ 的 opus / g711 / g722 / isac / cng / red。
  **重点讲 RED（冗余编码，抗丢包）与 CNG（舒适噪声）在 NetEq 里怎么配合。**
- 音频的 FEC/NACK：与视频不同——音频通常用 in-band FEC（Opus 的 LBRR）
  或 RED，而不是 NACK（因为音频包小、延迟敏感）。讲清这个取舍。
- 音画同步（H7）：video/rtp_streams_synchronizer2.cc、
  audio/audio_receive_stream.cc 的 NTP 时间回填，
  modules/rtp_rtcp/source/remote_ntp_time_estimator.cc 的 RTCP SR 换算。
  **音频侧通常作为同步基准（master），讲清为什么。**
- 混音：modules/audio_mixer/（2,066 行）——多路音频如何混成一路
  （AudioMixerImpl 的 FrameCombiner，以及它依赖的 APM/AGC 交互）。
- 音频处理的插入点：**AudioProcessing 在发送链路的哪一步被调用**
  （audio/audio_state.cc 或 ChannelSend 里）——这决定 10 的边界，必须明确指出来。
【重点文件】audio/{audio_state,channel_send,channel_receive,audio_send_stream,
  audio_receive_stream,audio_transport_impl}.{h,cc}、modules/audio_coding/neteq/
  （挑 neteq_impl、buffer_level_filter、delay_manager、accelerate、expand、merge、
  decision_logic）、modules/audio_coding/acm2/、modules/audio_coding/codecs/{opus,red,cng}/、
  modules/audio_mixer/、video/{rtp_streams_synchronizer2,stream_synchronization}.cc、
  modules/rtp_rtcp/source/remote_ntp_time_estimator.cc、
  modules/audio_coding/neteq/g3doc/index.md、modules/audio_coding/g3doc/index.md、
  modules/audio_mixer/g3doc/index.md
【必须回答】「网络抖动 200ms、丢包 5%、乱序 3% 的情况下，NetEq 如何做到
  连续输出音频？展示一次"buffer 变空 → PLC → 请求加速 → 追上"的完整决策链，
  并指出每个决策在哪个文件。」
【特别注意】audio/ 目录（61 文件、18,225 行）与 modules/audio_coding/（58,797 行）
  是**两个不同的层**：audio/ 是"流的编排"，modules/audio_coding/ 是"编码与 NetEq"。
  不要把两者混为一谈。
【handoff】H7：音画同步的基准与换算；H8：SFrame 解密发生在 NetEq 之前还是之后（见 12）。
```

---

## 10 · audio-processing（音频前处理 APM）

```
[共享契约]
【你的文件】10-audio-processing.md
【你的代号】audio-processing
【范围】modules/audio_processing（87,331 行，占 modules 的 21%）——回声消除、降噪、
  自动增益、以及 ADM。**这是 WebRTC 里最"重 DSP"的模块，也是理解音频质量的核心。**
【必须讲清】
- APM 的整体管线：audio_processing_impl.cc 里 ProcessCaptureStream /
  ProcessRenderStream 的调用顺序——**这个顺序就是 APM 的全部秘密，必须精确列出并给出锚点**。
  典型顺序：AEC3 → 高通滤波 → 噪声抑制（NS）→ AGC2 → 语音检测（VAD）。
  **注意：顺序实际上是可配置的（AudioProcessing::Config），且 render 与 capture 两条腿不对称。
  不要凭记忆写，从 ProcessCaptureStream 的实际代码里逐条读。**
- **AEC3**（modules/audio_processing/aec3/，**这是 APM 里最大的一块**）：
  自适应滤波器（AdaptiveFir）、延迟估计（DelayEstimation，用 matched filter）、
  ERLE 估计、residual echo suppression（RES）、舒适噪声生成（CNG）。
  **讲清"为什么要估计延迟"——网络/设备延迟不确定，不估计就无法对齐参考信号。
  这是初学者最不理解的一点。**
- **AGC2**（modules/audio_processing/agc2/）：固定数字增益 + 自适应模拟增益 +
  输入音量分析，以及它与老 AGC1（agc/）的区别。
  **注意：agc/ 与 agc2/ 并存，查清当前默认哪个。**
- **NS（噪声抑制）**：noise_suppressor.cc 的 Wiener 滤波 + VAD，
  以及不同 level 的配置（Low/Moderate/High/VeryHigh）。
- **其他**：高通滤波（HighPassFilter）、残余回声检测（echo_detector/）、
  瞬态抑制（transient/）、增益控制（gain_control_impl）、
  capture_levels_adjuster、capture_mixer。
- **ADM（Audio Device Module）**：modules/audio_device/（29,232 行）——
  这是音频设备抽象层，与 APM 是**两件事**。
  ADM 提供 PCM 采集/播放回调，APM 做信号处理。讲清两者的接口
  （AudioDeviceModule 与 AudioProcessing 的对接点在 audio/audio_state.cc 或 ChannelSend）。
  ADM 的平台实现：Linux 用 PulseAudio/ALSA，Android 用 OpenSLES/AAudio，iOS 用 CoreAudio。
  **不需要深入每个平台，但要说清"哪个是默认的、如何选"。**
- 测试设施：**APM 有一个非常完整的 bit-exact 测试体系**——
  `audio_processing_unittest.cc`、`modules/audio_processing/test/` 的
  `process_test_data` 工具、`data/audio_processing/` 的参考输入输出。
  **这是 WebRTC 里少见的"可逐样本验证"的模块，值得讲一段"怎么自己跑一次 APM 对比"。**
  注意：`resources/` 下大量 `.sha1` 占位文件就是这些测试数据，
  真实数据需 `gclient sync` 或 `download_from_google_storage` 获取。
- 性能：APM 是全链路 CPU 大户（AEC3 尤甚）。讲清
  `audio_processing_performance_unittest.cc` 怎么测，以及哪些参数影响性能。
【重点文件】modules/audio_processing/audio_processing_impl.{h,cc}、
  modules/audio_processing/include/audio_processing.h（**公开接口，先读这个**）、
  modules/audio_processing/{aec3,agc2,agc,noise_suppressor,high_pass_filter,echo_detector}/、
  modules/audio_processing/g3doc/audio_processing_module.md、
  modules/audio_device/g3doc/audio_device_module.md、modules/audio_device/、
  api/audio/audio_processing.h、data/audio_processing/
【必须回答】「麦克风采集到一帧 10ms 音频，到它被编码发送，APM 依次对它做了哪些处理？
  AEC3 需要远端参考信号，那远端信号是从哪条路径进来的、怎么对齐的？
  如果用耳机（无回声），AEC 会浪费多少 CPU，能否关掉？」
【特别注意】87,331 行不可能逐文件讲。**主线是 audio_processing_impl.cc 的
  ProcessCaptureStream / ProcessRenderStream 两个函数**，其余模块按"被谁调用"挂上去。
  AEC3 内部算法（自适应滤波的数学）点到为止，重点讲**结构**（有哪些子组件、怎么串起来）。
【handoff】APM 在发送链路的位置由 09 界定；本片讲 APM 内部与 ADM。
```

---

## 11 · video-adaptation（视频自适应与质量调控）

```
[共享契约]
【你的文件】11-video-adaptation.md
【你的代号】video-adaptation
【范围】WebRTC 的"自适应"体系：当带宽不够、CPU 不够、或对端反馈质量差时，
  如何降分辨率/降帧率/降码率/丢帧。这是 07（算出可用带宽）与 08（实际编码）之间的决策层。
【必须讲清】
- **自适应的三种触发源，必须严格区分**：
  (a) **带宽受限**（bandwidth）：带宽估计下降 → 降码率 → 降分辨率/帧率；
  (b) **CPU 受限**（cpu）：编码器过载 → 降帧率或降分辨率；
  (c) **质量受限**（quality）：接收端质量监控发现画面差 → 请求提升。
  **三者的类、路径、优先级完全不同，混在一起写是这篇最常见的失败模式。**
- **核心抽象：Resource 与 AdaptReason**（api/adaptation/resource.h）——
  任何"限制因素"都实现成 Resource，VideoStreamEncoder 监听它们。
  读 api/adaptation/（resource.h、resource_adaptation.h、video_source_restrictions.h 等）。
- **VideoAdaptationProcessing / VideoStreamAdapter**（video/adaptation/）：
  它维护当前的"限制原因栈"（限制的优先级），并决定使用哪套限制器。
  读 video/adaptation/ 下 video_stream_adapter.cc、resource_adaptation_processor 等。
- **三个限制器**（video/adaptation/）：
  BandwidthQualityScaler（基于带宽）、OveruseFrameDetector（基于 CPU/编码耗时）、
  QualityScaler（基于接收端质量报告）。**讲清各自何时触发、降多少（step）、
  能否恢复（hysteresis / 防抖）。**
- **码率→参数的具体执行**：VideoStreamEncoder::OnBitrateUpdated 如何调用
  VideoBitrateAllocator → 得到 resolutions/framerate/bitrate →
  再喂给 VideoStreamEncoder 的 EncoderRateSettings。
  以及 encoder_bitrate_adjuster.cc（防止编码器超发）、
  encoder_overshoot_detector.cc（检测超发）。
- **丢帧**：FrameDropper（在 VideoStreamEncoder 内）什么条件下丢帧、
  丢的是哪一帧（**不是随便丢，必须考虑参考帧依赖**）。
- **Simulcast 与 SVC**：
  (a) Simulcast 的三层流如何各自独立自适应（`SimulcastEncoderAdapter`，
      media/engine/simulcast_encoder_adapter.cc）；
  (b) SVC（VP9/AV1 的 temporal/spatial layers）如何按层丢弃。
  **注意 knowledge_base/rules/modules/check-scalability-mode-before-legacy-codec-structs.md
  与 use-scalability-mode-helpers-over-switch.md —— SVC 表示方式有历史包袱，
  现在的 ScalabilityMode 字符串 vs 老的 codec 专用结构体。**
- **质量反馈回路**：接收端 → RTCP → 发送端 → QualityScaler 的完整闭环。
  接 06 的 RTCP 与 08 的接收链路。
- 观察与调试：video/g3doc/adaptation.md、video/g3doc/stats.md、
  quality_limitation_reason_tracker.cc（如何记录"为什么被限制"）。
【重点文件】api/adaptation/（全部）、video/adaptation/（全部）、
  video/{video_stream_encoder,encoder_bitrate_adjuster,encoder_overshoot_detector,
  quality_limitation_reason_tracker,quality_convergence_monitor}.{h,cc}、
  media/engine/simulcast_encoder_adapter.cc、api/video/video_source_restrictions.h、
  api/video/video_adaptation_reason.h、video/g3doc/{adaptation,stats}.md
【必须回答】「同一时刻带宽下降且 CPU 过载，视频会先降什么、后降什么？
  如果只听声音的会议（视频关闭），这套逻辑还会跑吗？
  画出从 Resource 触发 → VideoStreamAdapter 决策 → 编码器参数变更 的完整链。」
【特别注意】自适应在近三年被大幅重构：
  老的 `VideoStreamEncoder::OnResourceUnderuse` / `OveruseFrameDetector`
  与新的 `Resource` + `VideoStreamAdapter` 体系**并存**。
  务必查清当前走哪条路、老代码是否还在被调用（看 VideoStreamEncoder 里的实际调用点）。
【handoff】往下接 08 的编码器参数；往上接 07 的带宽估计。
  与 12（E2EE）无直接关系，但 SFrame 会影响帧大小进而影响带宽——在 handoff 里提一句。
```

---

## 12 · e2ee-sframe（SFrame 端到端加密）

```
[共享契约]
【你的文件】12-e2ee-sframe.md
【你的代号】e2ee-sframe
【范围】SFrame（Secure Frame）端到端帧加密体系：modules/sframe（2,308 行）+
  api/sframe（3 个头文件）。这是"在 DTLS/SRTP 之上再加一层"的端到端加密，
  常被误解为与 SRTP 重复，实际用途完全不同。
【必须讲清】
- **SFrame 与 SRTP 的本质区别（本篇最重要的一节）**：
  SRTP 是**逐跳（hop-by-hop）**加密——经过 SFU/MCU 转发的服务器必须解密再加密；
  SFrame 是**端到端（end-to-end）**——SFU 只转发密文，无法解密。
  **画一张"两人 + 一个 SFU"的图，标清哪一层谁能看到明文。这是理解为什么需要 SFrame 的关键。**
- API 层：api/sframe/{sframe_encryptor_interface.h,sframe_decryptor_interface.h,sframe_types.h}
  ——注意它有 SframeEncryptorInterface（媒体帧）与底层 KeyProvider 的概念。
- 实现层：modules/sframe/ 的
  (a) SframeEncryptor / SframeDecryptor（无状态单帧处理）；
  (b) SframeEncryptorHandle / SframeDecryptorHandle（带状态的、管理 key id 与重放保护）；
  (c) SframeContextFactory（如何创建）。
  **讲清 Handle 存在的理由：key rotation 与 replay protection 需要状态。**
- key 管理与轮换：SFrame 的 key id、如何识别一帧用的是哪把 key、
  轮换时如何避免丢帧或乱序解密失败（sframe_decrypt_error_reporter.cc 的作用）。
- **在音视频链路中的插入点（这是本篇必须给出的精确答案）**：
  (a) 视频接收侧：video/sframe_video_receive_delegate.cc —— 解密发生在
      JitterBuffer **之前还是之后**？（读代码确认，不要猜）
  (b) 视频发送侧：查 VideoStreamEncoder 或 RtpVideoSender 里的 sframe 钩子；
  (c) 音频：modules/sframe 有 synchronized_sframe_encryptor.cc，
      它解决什么并发问题（多个线程同时加密/解密时的 key 状态竞争）。
  (d) 通用机制：`SetDepacketizerToDecoderFrameTransformer`
      / `SetEncoderToPacketizerFrameTransformer`（api/ 里有），
      **这是 WebRTC 的"帧变换器"插入点，SFrame 靠它挂进链路。必须讲清这个机制。**
- 与 API 的对接：`RtpSenderInterface::SetFrameEncryptor` /
  `RtpReceiverInterface::SetFrameDecryptor`。这是应用启用 E2EE 的唯一入口。
- 限制与代价：
  (a) 加密后帧变大 → 影响带宽与 padding；
  (b) SFU 无法做媒体处理（转码、混合、录制）；
  (c) 密钥分发的责任在应用侧（WebRTC 只提供机制不提供 key server）。
- 测试：sframe_encryptor_decryptor_unittest.cc、
  sframe_encryptor_handle_unittest.cc、sframe_decryptor_handle_unittest.cc。
【重点文件】api/sframe/{sframe_encryptor_interface.h,sframe_decryptor_interface.h,sframe_types.h}、
  modules/sframe/（全部 27 文件，但主要读 sframe_encryptor、sframe_decryptor、
  sframe_encryptor_handle、sframe_decryptor_handle、sframe_context_factory、
  synchronized_sframe_encryptor、sframe_decrypt_error_reporter）、
  video/sframe_video_receive_delegate.cc、api/frame_transformer_interface.h、
  api/frame_transformer_factory.h、api/rtp_sender_interface.h（SetFrameEncryptor）、
  api/rtp_receiver_interface.h（SetFrameDecryptor）、pc/g3doc/ 下相关文档
【必须回答】「一个视频会议用 SFU 转发，开启 SFrame 后：
  (1) SFU 能不能做带宽自适应（07）？它对密文能做什么观察？
  (2) 接收端一个包丢了，SFrame 解密会失败还是成功？
  (3) 解密发生在 JitterBuffer 前还是后，为什么这个位置很重要（影响重传/NACK 能否工作）？」
【特别注意】SFrame 相对较新，可能伴随 field trial 或 flag 门控。
  查清默认是否启用、启用需要哪些条件（否则文档会误导读者以为"默认就加密"）。
  另外：`modules/sframe` 只有 2,308 行，**这篇可以写得很精确**，
  不要为了篇幅注水——把插入点和 key 生命周期讲清楚即可。
【handoff】H8：与 08/09 的帧变换器插入点对接；影响 07 的带宽计算（密文更大）。
```

---

## 13 · build-test（构建 / 测试 / SDK 绑定 / 仓库规则）

```
[共享契约]
【你的文件】13-build-and-sdk.md
【你的代号】build-test
【范围】让读者能自己编译、跑测试、找到 SDK 绑定、并理解这个仓库自带的 AI/代码规范体系。
  这是全组唯一讲"工程实践"而非"运行时链路"的文档。
【必须讲清】
- **构建系统**：GN + Ninja（注意 .gn 里 `use_siso = true`，Siso 是 Google 内部构建系统，
  开源环境可能回退到 ninja）。读 .gn、BUILD.gn、build_overrides/build.gni。
  关键 gn args：is_debug、target_os、rtc_use_h264、rtc_build_examples、
  rtc_enable_protobuf、is_component_build=false（**WebRTC 不支持组件构建，见 .gn 注释**）。
  **必须给出可实际执行的命令序列**（gn gen / autoninja / -C out/Default 具体 target）。
- **依赖模型（本篇最实用的一节）**：DEPS 文件 + gclient sync。
  **本仓库原本是 shallow clone，缺 build/ 与 third_party/，导致 gn gen 无法运行。
  必须讲清：gclient 的 solution 名必须是 `src`（因为 DEPS 里路径写成 src/build），
  且 gclient 拒绝 solution 路径经过 symlink。这是实际踩过的坑。**
  讲清 `--nohooks` vs 默认、`--revision` 固定版本的好处、以及
  `checkout_*` 变量如何控制下载量。
- **BUILD.gn 的组织**：rtc_library / rtc_source_set / rtc_static_library /
  rtc_shared_library 的区别（**rtc_source_set 不产生产物但传递依赖，这是常见困惑点**）；
  `visibility` 如何限制谁能依赖。约 2556 个 target。
  **注意 knowledge_base/rules/general/explicit-deps-for-included-headers-in-build-gn.md
  与 omit-redundant-gn-target-names.md —— 这是 WebRTC 对 BUILD.gn 的强制规则。**
- **测试体系**：
  (a) 单元测试：956 个 *unittest.cc，用 `rtc_test` 模板；
  (b) 集成测试：pc/*_integrationtest.cc、test/pc/e2e/（端到端，带
      DefaultVideoQualityAnalyzer）、video/full_stack_tests.cc、call/call_perf_tests.cc；
  (c) 测试基础设施：test/（469 文件）的 fake_encoder/fake_decoder、
      SimulatedNetwork、DirectTransport、CreateTestEnvironment；
  (d) 如何跑：autoninja -C out/Default <target> &&
      `out/Default/<target>`；gtest filter 的用法；
      以及 tools_webrtc/gtest-parallel-wrapper.py。
  **注意 resources/ 里 416 个 .sha1 是测试数据占位符，真实数据要下载。
  讲清这个"测试跑不起来但代码是对的"的常见困惑。**
- **SDK 绑定**：
  (a) Android：sdk/android/api/org/webrtc/*.java（220 个 java 文件）如何镜像 C++ api/；
      JNI 层在 sdk/android/src/jni/；**注意 place-public-android-sdk-classes-under-api.md
      规则（公开类必须放 api/ 下）**；
  (b) ObjC：sdk/objc/（367 个 m/mm/h），RTCPeerConnectionFactory 的 ObjC 封装。
  **两套 SDK 都大量遵循 knowledge_base/rules/sdk/ 下的 12 条规则
  （nullability、respondsToSelector、block 命名等），值得用一张表列出来。**
- **仓库自带的 AI/规则体系（本仓库特色，必须介绍）**：
  (a) `agents/` —— README.md 说明目录结构；prompts/{common.md,common.minimal.md,knowledge_base.md}
      是给 AI agent 的工作流（"先搜再建文件"、"禁止未经询问删文件"、"读全文再改"）；
      10 个 skills（pre-reviewer、api-compat-reviewer、cl-description、git-cl、
      include-cleaner、gn-check-autofix、hta-reviewer、chromium-roll、webrtc-changelog、gtest-parallel）；
  (b) `knowledge_base/` —— 63 条代码规范（rules/{general,api,audio,modules,net,pc,sdk,build-gn}/*.md），
      每条带 front-matter（name/description/rubric/severity）+ 好坏例；
      以及 **COMMON_METADATA（556 行）用正则把规则映射到文件路径**
      ——这是"按文件路径自动匹配该遵守哪些规则"的机制，很有意思，值得讲清；
  (c) `GEMINI.md` —— 入口，聚合 agents/prompts/common.md 与 g3doc 知识。
  **这一节的价值：读者可以用这套规则让 AI 辅助改 WebRTC 代码，而不是瞎改。**
- **代码质量门禁**：PRESUBMIT.py（61 KB！）、.clang-format、.clang-tidy、
  .git-blame-ignore-revs、codereview.settings、presubmit_test.py。
  **PRESUBMIT.py 61KB 值得点出它检查什么（头文件顺序、licence、TODO 格式、GN 格式等）。**
- **文档体系**：g3doc/（24 篇，官方一手材料）+ docs/（26 篇）+
  g3doc/sitemap.md（总目录）。**列出最值得读的 6~8 篇并说明为什么**，
  这能帮读者少走弯路。
【重点文件】.gn、BUILD.gn、DEPS、build_overrides/build.gni、AUTHORS、
  agents/{README.md,prompts/,skills/}、knowledge_base/{COMMON_METADATA,rules/}、
  GEMINI.md、PRESUBMIT.py、.clang-format、.clang-tidy、native-api.md、README.md、
  g3doc/sitemap.md、g3doc/testing.md、g3doc/style-guide.md、
  sdk/android/BUILD.gn、sdk/objc/、test/、tools_webrtc/
【必须回答】「(1) 从零到这个仓库能跑起第一个单元测试，完整命令是什么（含依赖下载）？
  (2) 我只想要 H.264 视频 + Opus 音频 + DataChannel，哪些 gn args 该关掉以减小体积？
  (3) 仓库自带的 knowledge_base 规则，怎么让我在改这个仓库的代码时自动用上？」
【特别注意】构建部分**必须在 gclient sync 完成后实测**。
  如果 sync 还没完成或失败，如实写"依赖未就绪，以下命令未经实测"并给出预期输出。
  不要编造 gn/ninja 的成功输出。
```

---

## 总控（lead）自用提示词

```
[共享契约 中除「你的文件」外的部分]
【你的文件】00-overview.md（总览）+ INDEX.md（索引）+ plan/verify_anchors.py
【职责】
- 不写新的流程细节，只做：架构总图（控制面/数据面/横切三平面）、模块职责矩阵、
  13 篇的导读与推荐阅读顺序、跨文档 handoff 汇总、术语表
  （TaskQueue/SequenceChecker/Timestamp/scoped_refptr/SRTP/SFrame/MID/SSRC/SVC/Simulcast）、
  以及"常见误解澄清"（至少 5 条，例如：pc 不是薄封装、NetEq 不只是抖动缓冲、
  SFrame 不替代 SRTP、modules/ 不是一个模块、api 层回调线程无保证）。
- 机械校验所有 docs/*.md 的锚点：文件存在、行号 ≤ 行数、行段有序。
- 汇总每篇的 confidence 与「未确认」项，形成问题清单。
```
