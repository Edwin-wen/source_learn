---
doc_id: 06-rtp-rtcp-core
title: RTP/RTCP 收发核心
owner: rtp-core
status: done
confidence: high
generated_at: 2026-12-14
---

# RTP/RTCP 收发核心

## 一句话定位

RTP/RTCP 核心负责「把字节变成包、把包送到正确的流、把流的状态反馈回对端」：接收侧从 `RtpTransport` 解密后的字节一路解析、两级 demux、够包、丢 NACK/PLI 所需的 RTCP 反馈；发送侧从编码帧打包、分配序号、进 Pacer、进重传队列，并周期性产出 SR/RR/REMB/TWCC 复合包。它**不含编解码**（08/09），也**不含拥塞控制策略**（07）。

---

## 主时序图

### 接收路径（全程 network thread）

```mermaid
sequenceDiagram
    autonumber
    participant Sock as AsyncUDPSocket / P2PTransportChannel
    participant Srtp as SrtpTransport
    participant RtpT as RtpTransport
    participant Demux1 as RtpDemuxer (Level 1)
    participant Ch as BaseChannel / WebRtcVideoReceiveChannel
    participant Call as Call::DeliverRtpPacket
    participant Demux2 as RtpStreamReceiverController (Level 2)
    participant VRS as RtpVideoStreamReceiver2
    participant PB as video_coding::PacketBuffer
    participant NACK as NackRequester

    Sock->>Srtp: ReceivedIpPacket (kSrtpEncrypted)
    Srtp->>Srtp: UnprotectRtp(payload)
    Srtp->>RtpT: DemuxPacket(payload, arrival_time, ecn)
    RtpT->>RtpT: RtpPacketReceived.Parse() (用 header_extension_map_)
    RtpT->>Demux1: OnRtpPacket(parsed_packet)
    Demux1->>Demux1: ResolveSink() 按 MID / RSID / SSRC / PT
    Demux1->>Ch: sink->OnRtpPacket(packet)
    Ch->>Call: DeliverRtpPacket(MediaType::VIDEO, packet, handler)
    Call->>Demux2: ResolveSink(packet)
    Demux2->>VRS: sink->OnRtpPacket(packet)
    VRS->>VRS: ParsePacketHeaderExtensions() 解出 rotation/playout_delay/DD
    VRS->>NACK: ReportPacketToNackModule(seq)
    NACK-->>VRS: times_nacked
    VRS->>PB: InsertPacket(PacketBuffer::Packet)
    PB-->>VRS: InsertResult (完整帧)
    VRS->>VRS: OnInsertedPacket -> OnCompleteFrames -> 回调 08/09
```

### 发送路径（worker / pacer thread）

```mermaid
sequenceDiagram
    autonumber
    participant Enc as RtpVideoSender::OnEncodedImage
    participant SV as RTPSenderVideo::SendEncodedImage
    participant RS as RTPSender::EnqueuePackets
    participant Pacer as RtpPacketSender (TaskQueuePacedSender)
    participant PR as PacketRouter::SendPacket
    participant Impl as ModuleRtpRtcpImpl2
    participant Egress as RtpSenderEgress::SendPacket
    participant Hist as RtpPacketHistory
    participant Tx as Transport::SendRtp

    Enc->>SV: SendEncodedImage(pt, codec, rtp_ts, image, header)
    SV->>RS: EnqueuePackets(packets)
    RS->>Pacer: paced_sender_->EnqueuePackets()
    Pacer->>PR: SendPacket(packet, cluster_info)
    PR->>PR: 分配 transport_seq / AssignSequenceNumber
    PR->>Impl: SendPacket(packet, cluster_info)
    Impl->>Egress: packet_sender.SendPacket()
    Egress->>Egress: 写 abs-send-time / toffset / 生成 FEC
    Egress->>Tx: SendPacketToNetwork() -> transport_->SendRtp()
    Egress->>Hist: OnPacketSent(packet) (Seal + 存历史)
```

---

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `RtpPacket` | [rtp_packet.h:30](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.h#L30) | 收发共用的纯 RTP 包视图：持有 `CopyOnWriteBuffer`、header 字段、扩展 offset/length 表 |
| `RtpPacketReceived` | [rtp_packet_received.h:28](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_received.h#L28) | 接收侧包装：额外带 `arrival_time`、`ecn`、`payload_type_frequency`、`recovered`、`additional_data` |
| `RtpPacketToSend` | [rtp_packet_to_send.h:33](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_to_send.h#L33) | 发送侧包装：额外带 `capture_time`、`packet_type`、`allow_retransmission`、`transport_sequence_number`、`retransmitted_sequence_number` |
| `RtpHeaderExtensionMap` | [rtp_header_extension_map.h:25](../../../webrtc/modules/rtp_rtcp/include/rtp_header_extension_map.h#L25) | type ⇄ id 双向表，`ids_` 是长度 `kRtpExtensionNumberOfExtensions` 的数组 |
| `RtpHeaderExtensionId` | [rtp_header_extension_id.h:29](../../../webrtc/api/rtp_header_extension_id.h#L29) | 强类型的 1~255 扩展 ID，`kOneByteHeaderExtensionMaxId = 14` |
| `RtpDemuxer` | [rtp_demuxer.h:131](../../../webrtc/call/rtp_demuxer.h#L131) | Level 1 demuxer，BUNDLE 语义，线程无感知（由调用者保证） |
| `RtpStreamReceiverController` | [rtp_stream_receiver_controller.h:31](../../../webrtc/call/rtp_stream_receiver_controller.h#L31) | Level 2 demuxer 宿主，持有一个 `use_mid=false` 的 `RtpDemuxer` |
| `RtpPacketInfo` | [rtp_packet_info.h:33](../../../webrtc/api/rtp_packet_info.h#L33) | 每包元信息（ssrc/csrcs/rtp_timestamp/receive_time/absolute_capture_time），交给 08/09 |
| `RtcpMode` | [rtp_headers.h:199](../../../webrtc/api/rtp_headers.h#L199) | `kOff / kCompound / kReducedSize`，决定 RTCP 复合包规则 |
| `NackRequester` | [nack_requester.h:70](../../../webrtc/modules/video_coding/nack_requester.h#L70) | 接收侧 NACK 决策状态机，跑在 worker queue |
| `RtpPacketHistory` | [rtp_packet_history.h:35](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.h#L35) | 发送侧重传历史，`kStoreAndCull` 模式 |
| `FecController` | [fec_controller.h:53](../../../webrtc/api/fec_controller.h#L53) | api/ 层 FEC 速率决策接口，实现是 `FecControllerDefault` |

---

## 逐步走查 · 接收侧

### 步骤 1 — 从 DTLS 出来的字节（network thread）

`SrtpTransport` 是 `RtpTransport` 的子类（[srtp_transport.h:40](../../../webrtc/pc/srtp_transport.h#L40)）。入口是 `OnRtpPacketReceived`：

- [srtp_transport.cc:88-115](../../../webrtc/pc/srtp_transport.cc#L88-L115)：先 `IsSrtpActive()` 判断，再 `UnprotectRtp(payload)`（[srtp_transport.cc:97](../../../webrtc/pc/srtp_transport.cc#L97)）；解密失败只计数并丢包，不抛异常。
- 解密成功后**不自己解析**，直接调 `DemuxPacket(std::move(payload), arrival_time, ecn)`（[srtp_transport.cc:112](../../../webrtc/pc/srtp_transport.cc#L112)）。

非 SRTP 路径（测试 / 明文）走基类 `RtpTransport::OnReadPacket`（[rtp_transport.cc:434-466](../../../webrtc/pc/rtp_transport.cc#L434-L466)）：先用 `received_packet.decryption_info()` 排除 `kDtlsDecrypted`（[rtp_transport.cc:440](../../../webrtc/pc/rtp_transport.cc#L440)，DTLS 应用数据不是 RTP/RTCP），再用 `InferRtpPacketType` 分流到 `OnRtcpPacketReceived` 或 `OnRtpPacketReceived`（[rtp_transport.cc:461](../../../webrtc/pc/rtp_transport.cc#L461)）。

### 步骤 2 — 解析成 `RtpPacketReceived`（network thread）

`RtpTransport::DemuxPacket`（[rtp_transport.cc:369-388](../../../webrtc/pc/rtp_transport.cc#L369-L388)）是「字节 → 对象」的唯一位置：

```cpp
RtpPacketReceived parsed_packet(&header_extension_map_);
parsed_packet.set_arrival_time(arrival_time);
parsed_packet.set_ecn(ecn);
if (!parsed_packet.Parse(std::move(packet))) { /* 丢包 */ }
```

注意**扩展 map 是 transport 级的合并 map**（[rtp_transport.h:177](../../../webrtc/pc/rtp_transport.h#L177)），不是 per-channel 的；它由 `RebuildMergedMap`（[rtp_transport.cc:305-339](../../../webrtc/pc/rtp_transport.cc#L305-L339)）在各 m-section 注册时重建，冲突时**新的 MID 优先**。

`RtpPacket::ParseBuffer` 在这里完成 one-byte / two-byte 扩展的**长度与 offset 建档**（[rtp_packet.cc:523](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.cc#L523)、解析循环在 [rtp_packet.cc:570-600](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.cc#L570-L600)）。此时**并不解码扩展语义**，只记录 `id → (offset, length)`。

### 步骤 3 — Level 1 demux：`RtpDemuxer::OnRtpPacket`（network thread）

[rtp_demuxer.cc:336-343](../../../webrtc/call/rtp_demuxer.cc#L336-L343)：

```cpp
RtpPacketSinkInterface* sink = ResolveSink(packet);
if (sink != nullptr) { sink->OnRtpPacket(packet); return true; }
return false;
```

`ResolveSink`（[rtp_demuxer.cc:345-444](../../../webrtc/call/rtp_demuxer.cc#L345-L444)）严格按 `rtp_demuxer.h` 里写死的 7 条规则（[rtp_demuxer.h:99-130](../../../webrtc/call/rtp_demuxer.h#L99-L130)）执行，顺序是：

1. `match_any_sink_` 直接命中（测试用）。
2. 取 MID（`RtpMid`）与 RSID（先 `RepairedRtpStreamId` 再 `RtpStreamId`）。**未知 MID 直接丢包**，即使 SSRC 已经 latch 过（[rtp_demuxer.cc:366](../../../webrtc/call/rtp_demuxer.cc#L366)）。
3. `latch_ssrc_id` 缓存 SSRC↔MID/RSID 关联，上限 `kMaxSsrcBindings = 1000`（[rtp_demuxer.h:138](../../../webrtc/call/rtp_demuxer.h#L138)）。
4. 有 MID → `ResolveSinkByMid`；MID+RSID 都在 → 再试 `ResolveSinkByMidRsid`；有 MID 但都对不上 → **返回 nullptr 丢包**（[rtp_demuxer.cc:401-420](../../../webrtc/call/rtp_demuxer.cc#L401-L420)）。
5. 只有 RSID → `ResolveSinkByRsid`（[rtp_demuxer.cc:424](../../../webrtc/call/rtp_demuxer.cc#L424)）。
6. 已 latch 的 SSRC 直连（[rtp_demuxer.cc:432](../../../webrtc/call/rtp_demuxer.cc#L432)）。
7. 兜底才是 payload type（[rtp_demuxer.cc:437-441](../../../webrtc/call/rtp_demuxer.cc#L437-L441)），且要求该 PT **只映射到一个 sink**。

每次成功命中都会 `AddSsrcSinkBinding`（[rtp_demuxer.cc:500-520](../../../webrtc/call/rtp_demuxer.cc#L500-L520)），把这次 SSRC→sink 记住，后续包不需要再看 MID。

### 步骤 4 — sink 是 `BaseChannel`（network thread）

`BaseChannel` 实现了 `RtpPacketSinkInterface`（[channel.h:138](../../../webrtc/pc/channel.h#L138)）。`OnRtpPacket`（[channel.cc:442-467](../../../webrtc/pc/channel.cc#L442-L467)）：

- 先查 `!srtp_active() && srtp_required_`，此时**把包吃掉**（注释解释是等 DTLS/SDES 密钥就绪）。
- 再 `media_receive_channel()->OnPacketReceived(parsed_packet)`（[channel.cc:466](../../../webrtc/pc/channel.cc#L466)）。

配准关系是：`BaseChannel::demuxer_criteria()`（[channel.cc:564-570](../../../webrtc/pc/channel.cc#L564-L570)）用 `mid_ + payload_types_ + ssrcs_` 构造 `RtpDemuxerCriteria`，经 `RegisterRtpDemuxerSink` 注册到 transport（[channel.cc:503](../../../webrtc/pc/channel.cc#L503)）。同时在 `MaybeUpdateDemuxerAndRtpExtensions_n` 里把本 m-section 的扩展表注册进 transport（[channel.cc:478](../../../webrtc/pc/channel.cc#L478)）。

### 步骤 5 — 进 `Call`（仍是 network thread，无跳线程）

`WebRtcVideoReceiveChannel::OnPacketReceived`（[webrtc_video_engine.cc:3424-3439](../../../webrtc/media/engine/webrtc_video_engine.cc#L3424-L3439)）做两件补全动作后调 `Call`：

```cpp
packet.set_payload_type_frequency(kVideoPayloadTypeFrequency);   // 90000
if (!packet.arrival_time().IsFinite())
  packet.set_arrival_time(env_.clock().CurrentTime());
call_->Receiver()->DeliverRtpPacket(MediaType::VIDEO, std::move(packet), handler);
```

音频对称（[webrtc_voice_engine.cc:2755-2767](../../../webrtc/media/engine/webrtc_voice_engine.cc#L2755-L2767)），只是不设 `payload_type_frequency`（音频频率在解码器映射里查）。

`Call::DeliverRtpPacket`（[call.cc:1457-1503](../../../webrtc/call/call.cc#L1457-L1503)）：
- 记账 + `NotifyBweOfReceivedPacket`（[call.cc:1472](../../../webrtc/call/call.cc#L1472)）——**这是拥塞控制的输入点**，见步骤 6。
- 然后才做 Level 2 的 `ResolveSink`（[call.cc:1484](../../../webrtc/call/call.cc#L1484)）。
- demux 失败时给一次「补救」机会：`undemuxable_packet_handler`，成功后**重试一次** `ResolveSink`（[call.cc:1496-1500](../../../webrtc/call/call.cc#L1496-L1500)）。这个 handler 是 `PeerConnection` 注入的（[peer_connection.cc:3311-3322](../../../webrtc/pc/peer_connection.cc#L3311-L3322)），用于「未知 SSRC 时补建默认接收流」。

### 步骤 6 — BWE 旁路

`NotifyBweOfReceivedPacket`（[call.cc:1505-1519](../../../webrtc/call/call.cc#L1505-L1519)）：

```cpp
if (packet.GetExtension<AbsoluteSendTime>(&time_24))
  packet_msg.send_time = AbsoluteSendTime::ToTimestamp(time_24);
transport_send_->OnReceivedPacket(packet_msg);
receive_side_cc_.OnReceivedPacket(packet, media_type);
```

即 **ABS_SEND_TIME 在这里被解出**（第一次），用来喂发送侧 BWE；`receive_side_cc_` 只关心 `TransportSequenceNumber`。注意这两行在 Level 2 demux **之前**执行，所以「demux 不出来的包也参与 BWE」。

### 步骤 7 — Level 2 demux：`RtpStreamReceiverController`（network thread）

[rtp_stream_receiver_controller.cc:75-78](../../../webrtc/call/rtp_stream_receiver_controller.cc#L75-L78)：

```cpp
bool RtpStreamReceiverController::OnRtpPacket(const RtpPacketReceived& packet) {
  RTC_DCHECK_RUN_ON(network_thread_);
  return demuxer_.OnRtpPacket(packet);
}
```

关键点：**它内部又是一个 `RtpDemuxer`，但用 `use_mid=false` 构造**（[rtp_stream_receiver_controller.h:76](../../../webrtc/call/rtp_stream_receiver_controller.h#L76)）：

```cpp
RtpDemuxer demuxer_ RTC_GUARDED_BY(network_thread_){false /*use_mid*/};
```

也就是 Level 2 **只看 SSRC**（RSID/PT 规则在这里没有注册 sink，实际退化为 SSRC 精确匹配）。`Call` 有两个这样的 controller 实例：`audio_receiver_controller_` 与 `video_receiver_controller_`（[call.cc:463-464](../../../webrtc/call/call.cc#L463-L464)）。

注册发生在 `VideoReceiveStream2::RegisterWithTransport`（[video_receive_stream2.cc:328-345](../../../webrtc/video/video_receive_stream2.cc#L328-L345)）：媒体 SSRC → `rtp_video_stream_receiver_`，RTX SSRC → `rtx_receive_stream_`。

**为什么必须两级**：BUNDLE 之后所有 m-line 共用一条 transport，MID 是唯一的 m-line 归属标识，只有 `BaseChannel` 知道自己的 MID；而「同一 m-line 内的多个 SSRC」属于 `Call` 的领域（一个 m-line 可以有多个 receive stream / simulcast / RTX / FEC）。第一级回答「这条流属于哪个 m-section」，第二级回答「这个 SSRC 属于哪个 stream」。这也解释了为什么第二级要 `use_mid=false`——MID 已经在第一级被消费掉了。

### 步骤 8 — `RtpVideoStreamReceiver2::OnRtpPacket`（network thread）

[rtp_video_stream_receiver2.cc:935-963](../../../webrtc/video/rtp_video_stream_receiver2.cc#L935-L963)：

```cpp
if (!packet.recovered())
  env_.event_log().Log(...RtcEventRtpPacketIncoming(packet));
if (!receiving_) return;
ReceivePacket(packet);
if (!packet.recovered())
  rtp_receive_statistics_->OnRtpPacket(packet);   // RR 统计：丢在这里就只用于 BWE
if (packet_sink_) packet_sink_->OnRtpPacket(packet);
```

线程约束是 `RTC_DCHECK_RUN_ON(network_queue_)`，且 `network_queue_` 就是 `Call` 的 network thread（`VideoReceiveStream2` 构造时传 `call->network_thread()`，[video_receive_stream2.cc:266](../../../webrtc/video/video_receive_stream2.cc#L266)）。**全程不跳线程**——这正是 `g3doc/rtp_receive_flow.md` 说的 webrtc:11993 设计。

### 步骤 9 — `ReceivePacket`：解 payload、喂 NACK、够帧

[rtp_video_stream_receiver2.cc:1356-1406](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1356-L1406) 的顺序很重要：

1. `payload_size() == 0` → padding/keep-alive，只 `NotifyReceiverOfEmptyPacket` 然后 return。
2. PT 是 RED（`red_payload_type_`）→ `ParseAndHandleEncapsulatingHeader`。
3. PT 不在 `payload_type_map_` → **直接丢**（这是「未知 PT」的静默丢包）。
4. `type_it->second->Parse(rtp_packet.PayloadBuffer())` → `VideoRtpDepacketizer::ParsedRtpPayload`（编码相关的 payload header，属于 08/09 边界，但**在这里发生**）。
5. `UnwrapSequenceNumberOrRecover`（[rtp_video_stream_receiver2.cc:626](../../../webrtc/video/rtp_video_stream_receiver2.cc#L626)）把 16 位序号解成 64 位。
6. `ReportPacketToNackModule(rtp_packet)`（[rtp_video_stream_receiver2.cc:1559-1566](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1559-L1566)）→ `nack_module_->OnReceivedPacket(seq, recovered)`，返回 `times_nacked`。
7. `InsertDepacketizedPacket(...)` → `packet_buffer_.InsertPacket(std::move(packet))`（[rtp_video_stream_receiver2.cc:917](../../../webrtc/video/rtp_video_stream_receiver2.cc#L917)）。

**注意第 6 步在够帧之前**：NACK 决策是纯「包级」的，不等帧。而丢帧判断（`PacketBuffer` 满、序号大跳变）在 `packet_buffer_.InsertPacket` 里（[packet_buffer.cc:65-120](../../../webrtc/modules/video_coding/packet_buffer.cc#L65-L120)）。

### 步骤 10 — header extension 在这一层才被解成语义

`ParsePacketHeaderExtensions`（[rtp_video_stream_receiver2.cc:745-857](../../../webrtc/video/rtp_video_stream_receiver2.cc#L745-L857)）是「扩展 offset/length → 有类型值」的地方。它解出（顺序即代码顺序）：

| 扩展 | 代码 | 用途 |
| --- | --- | --- |
| `AbsoluteCaptureTimeExtension` | [rtp_video_stream_receiver2.cc:760](../../../webrtc/video/rtp_video_stream_receiver2.cc#L760) | 采集时间戳，缺失时用 `AbsoluteCaptureTimeInterpolator` 外推 |
| `VideoOrientation` | [rtp_video_stream_receiver2.cc:774](../../../webrtc/video/rtp_video_stream_receiver2.cc#L774) | 旋转角（0/90/180/270），写进 `video_header.rotation` |
| `VideoContentTypeExtension` | [rtp_video_stream_receiver2.cc:775](../../../webrtc/video/rtp_video_stream_receiver2.cc#L775) | 默认 / 屏幕共享 |
| `VideoTimingExtension` | [rtp_video_stream_receiver2.cc:777](../../../webrtc/video/rtp_video_stream_receiver2.cc#L777) | 分阶段耗时，统计用 |
| `PlayoutDelayLimits` | [rtp_video_stream_receiver2.cc:785](../../../webrtc/video/rtp_video_stream_receiver2.cc#L785) | min/max 播放延迟，可被 field trial 覆盖 |
| `RtpDependencyDescriptorExtension` | 经 `ParseGenericDependenciesExtension`（[rtp_video_stream_receiver2.cc:793](../../../webrtc/video/rtp_video_stream_receiver2.cc#L793)） | AV1/VP9 通用帧依赖，可能要求 stash 整包 |
| `ColorSpaceExtension` | [rtp_video_stream_receiver2.cc:821](../../../webrtc/video/rtp_video_stream_receiver2.cc#L821) | 只在帧的最后一个包解 |
| `CorruptionDetectionExtension` | [rtp_video_stream_receiver2.cc:845](../../../webrtc/video/rtp_video_stream_receiver2.cc#L845) | 逐空间层的完整性检测 |
| `VideoFrameTrackingIdExtension` | [rtp_video_stream_receiver2.cc:854](../../../webrtc/video/rtp_video_stream_receiver2.cc#L854) | 端到端帧追踪 |

`RtpMid` / `RtpStreamId` **不在这里解**——它们在步骤 3 的 Level 1 就被消费了（`DescribePacket` 里也会读一次，见 [rtp_demuxer.cc:112-125](../../../webrtc/call/rtp_demuxer.cc#L112-L125)）。`TransportSequenceNumber` 与 `AbsoluteSendTime` 在步骤 6 被解。

### 步骤 11 — 交给 08/09

`OnInsertedPacket`（[rtp_video_stream_receiver2.cc:985](../../../webrtc/video/rtp_video_stream_receiver2.cc#L985)）把够好的帧拼起来，经 `RtpFrameReferenceFinder` 后到 `OnCompleteFrames`（[rtp_video_stream_receiver2.cc:1149-1162](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1149-L1162)），最后 `complete_frame_callback_->OnCompleteFrame(std::move(frame))`（[rtp_video_stream_receiver2.cc:1158](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1158)）。

---

## 逐步走查 · 「一个包丢了，NACK 从哪发、几毫秒后」

这是必答问题，答案分散在四个文件里：

**1) 丢包被感知**（network thread）：`NackRequester::OnReceivedPacket`（[nack_requester.cc:131-184](../../../webrtc/modules/video_coding/nack_requester.cc#L131-L184)）。

```cpp
AddPacketsToNack(newest_seq_num_ + 1, seq_num);   // L175
newest_seq_num_ = seq_num;
std::vector<uint16_t> nack_batch = GetNackBatch(kSeqNumOnly);  // L179
if (!nack_batch.empty()) nack_sender_->SendNack(nack_batch, /*buffering_allowed=*/true);  // L183
```

**2) 何时真正发**——两条独立触发：

- **序号触发（内联，同一包处理内）**：`GetNackBatch(kSeqNumOnly)` 要求 `sent_at_time.IsInfinite() && AheadOrAt(newest_seq_num_, send_at_seq_num)`（[nack_requester.cc:245-247](../../../webrtc/modules/video_coding/nack_requester.cc#L245-L247)）。`send_at_seq_num` 由 `AddPacketsToNack` 定为 `seq_num + WaitNumberOfPackets(0.5)`（[nack_requester.cc:228-229](../../../webrtc/modules/video_coding/nack_requester.cc#L228-L229)），即「等 50% 概率的重排序窗口」。**无重排序历史时 `WaitNumberOfPackets` 返回 0**，所以首个报告缺口的后续包到达时就立即发。
- **时间触发（周期任务）**：`NackPeriodicProcessor` 每 **20 ms** 跑一次（[nack_requester.h:44](../../../webrtc/modules/video_coding/nack_requester.h#L44)），调 `ProcessNacks` → `GetNackBatch(kTimeOnly)`（[nack_requester.cc:116-125](../../../webrtc/modules/video_coding/nack_requester.cc#L116-L125)）。时间条件是 `now - sent_at_time >= rtt_`（[nack_requester.cc:244](../../../webrtc/modules/video_coding/nack_requester.cc#L244)）。

所以「几毫秒」不是一个常数，取决于哪条触发先满足：
- 首次 NACK：**近似立即**（序号触发，重排序窗口为 0 时），或最多 **20 ms**（周期任务，未收到后续包时）；
- 重传 NACK：**每 `rtt_` 一次**，`rtt_` 初值 `kDefaultRtt = 100 ms`（[nack_requester.cc:36](../../../webrtc/modules/video_coding/nack_requester.cc#L36)），由 `UpdateRtt` 更新（[nack_requester.cc:201-204](../../../webrtc/modules/video_coding/nack_requester.cc#L201-L204)），上游是 `VideoReceiveStream2::OnRttUpdate`（[video_receive_stream2.cc:930-935](../../../webrtc/video/video_receive_stream2.cc#L930-L935)）→ `RtpVideoStreamReceiver2::UpdateRtt`（[rtp_video_stream_receiver2.cc:1226-1230](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1226-L1230)）；
- 上限 `kMaxNackRetries = 100`（[nack_requester.cc:39](../../../webrtc/modules/video_coding/nack_requester.cc#L39)）。

**3) 缓冲与合批**（network thread）：`NackSender` 实际是 `RtpVideoStreamReceiver2::RtcpFeedbackBuffer`。`SendNack(buffering_allowed=true)` 只入队（[rtp_video_stream_receiver2.cc:227-240](../../../webrtc/video/rtp_video_stream_receiver2.cc#L227-L240)），由 `SendBufferedRtcpFeedback`（[rtp_video_stream_receiver2.cc:242-257](../../../webrtc/video/rtp_video_stream_receiver2.cc#L242-L257)）在 `OnReceivedPayloadData` 末尾统一 flush（[rtp_video_stream_receiver2.cc:911](../../../webrtc/video/rtp_video_stream_receiver2.cc#L911)）。注意 **keyframe 请求会抢占 NACK**：`if (request_key_frame) {...} else if (!nack_sequence_numbers.empty()) {...}` —— 同一批次里两者互斥。

**4) 变成 RTCP**：`RtpVideoStreamReceiver2::SendNack`（[rtp_video_stream_receiver2.cc:974-978](../../../webrtc/video/rtp_video_stream_receiver2.cc#L974-L978)）→ `rtp_rtcp_->SendNack(seqs)` → `ModuleRtpRtcpImpl2::SendNack`（[rtp_rtcp_impl2.cc:612-615](../../../webrtc/modules/rtp_rtcp/source/rtp_rtcp_impl2.cc#L612-L615)）→ `RTCPSender::SendRTCP(..., kRtcpNack, seqs)` → `BuildNACK`（[rtcp_sender.cc:468-486](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L468-L486)），产出 `rtcp::Nack`（`Rtpfb` PT=205，FMT=1，[rtpfb.h:27](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/rtpfb.h#L27) / [nack.h:26](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/nack.h#L26)）。

**对端收到后**：`RTCPReceiver::ParseCompoundPacket` → `HandleNack`，置 `kRtcpNack`，`TriggerCallbacksFromRtcpPacket` 调 `rtp_rtcp_->OnReceivedNack(...)`（[rtcp_receiver.cc:960-966](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L960-L966)）→ `ModuleRtpRtcpImpl2::OnReceivedNack`（[rtp_rtcp_impl2.cc:671-689](../../../webrtc/modules/rtp_rtcp/source/rtp_rtcp_impl2.cc#L671-L689)）→ `RTPSender::OnReceivedNack`，先 `packet_history_->SetRtt(5 + avg_rtt)`（[rtp_sender.cc:390](../../../webrtc/modules/rtp_rtcp/source/rtp_sender.cc#L390)）再逐个 `ReSendPacket`。

---

## 逐步走查 · 发送侧

### 步骤 S1 — 打包

`RtpVideoSender::OnEncodedImage`（[rtp_video_sender.cc:607-700](../../../webrtc/call/rtp_video_sender.cc#L607-L700)）：`RTC_DCHECK_RUN_ON(&network_queue_checker_)`，先 `fec_controller_->UpdateWithEncodedData(...)`，再用 `params_[simulcast_index].GetRtpVideoHeader(...)` 生成 `RTPVideoHeader`，然后 `SendEncodedImage`（[rtp_video_sender.cc:681](../../../webrtc/call/rtp_video_sender.cc#L681)）。

`RTPSenderVideo::SendEncodedImage`（[rtp_sender_video.cc:976](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L976)）做 packetization，最后 `rtp_sender_->EnqueuePackets(std::move(packets))`（[rtp_sender_video.cc:255](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L255)）。

> 注意 `RtpVideoSender` 构造里 **`network_queue_checker_.Detach()`**（[rtp_video_sender.cc:534](../../../webrtc/call/rtp_video_sender.cc#L534)），注释说明后续调用会来自 pacer 线程或 transport 线程，所以 thread checker 是关掉的——**这是个刻意的坑**，见「坑」章节。

### 步骤 S2 — Pacer 交接点

`RTPSender::EnqueuePackets`（[rtp_sender.cc:516-529](../../../webrtc/modules/rtp_rtcp/source/rtp_sender.cc#L516-L529)）只补 `capture_time`，然后 `paced_sender_->EnqueuePackets(...)`。**这是媒体包与 Pacer 的分界**：`RTPSender` 不知道 pacing，Pacer 才决定何时发。

Pacer 回调进 `PacketRouter::SendPacket`（[packet_router.cc:174-242](../../../webrtc/modules/pacing/packet_router.cc#L174-L242)）：

- 按 `packet->Ssrc()` 找 `RtpRtcpInterface`（`send_modules_map_`）。
- `if (!packet->is_sealed())`（[packet_router.cc:201](../../../webrtc/modules/pacing/packet_router.cc#L201)）：分配 transport sequence number（[packet_router.cc:220-224](../../../webrtc/modules/pacing/packet_router.cc#L220-L224)）并 `AssignSequenceNumber`（[packet_router.cc:225](../../../webrtc/modules/pacing/packet_router.cc#L225)）。**已 sealed 的包（非 RTX 重传）保留原序号**，这样 RFC 8888 不会产生孤立历史条目。

`AssignSequenceNumber`（[rtp_rtcp_impl2.cc:356-363](../../../webrtc/modules/rtp_rtcp/source/rtp_rtcp_impl2.cc#L356-L363)）跳过 FlexFEC（它有自己的序号序列），其余交给 `PacketSequencer::Sequence`（[packet_sequencer.cc:59-78](../../../webrtc/modules/rtp_rtcp/source/packet_sequencer.cc#L59-L78)）：

```cpp
if (packet.Ssrc() == media_ssrc_) {
  if (packet.packet_type() == kRetransmission) return;     // 重传不重新编号
  else if (kPadding) PopulatePaddingFields(packet);
  packet.SetSequenceNumber(media_sequence_number_++);
}
```

**RTX 走 `rtx_sequence_number_++`**，与媒体序号独立——这是 RTX 的核心。

### 步骤 S3 — `RtpSenderEgress::SendPacket`：最后一站

[rtp_sender_egress.cc:152-273](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L152-L273) 在 `RTC_DCHECK_RUN_ON(worker_queue_)` 下：

1. 断言媒体 SSRC 的序号必须严格 `last_sent_seq_ + 1`（[rtp_sender_egress.cc:159-163](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L159-L163)）——**发现序号跳变会 DCHECK 崩**。
2. 若 `fec_generator_ && packet->fec_protect_packet()`，把包喂给 `AddPacketAndGenerateFec`（[rtp_sender_egress.cc:189-219](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L189-L219)）。RED 包会先剥掉 RED 头再喂。
3. `if (!packet->allow_sending())`（[rtp_sender_egress.cc:221-230](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L221-L230)）：**只进历史不发网**。
4. 写 send-time 扩展（[rtp_sender_egress.cc:240-264](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L240-L264)）：`TransmissionOffset`、`AbsoluteSendTime`（24 bit，[rtp_sender_egress.cc:247-250](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L247-L250)）、`TransportSequenceNumber`（& 0xFFFF）。

`CompleteSendPacket`（[rtp_sender_egress.cc:284-341](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L284-L341)）把 `transport_sequence_number()` 映射到 `PacketOptions::packet_id`（[rtp_sender_egress.cc:301-309](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L301-L309)），`SendPacketToNetwork`（[rtp_sender_egress.cc:456-467](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L456-L467)）最终 `transport_->SendRtp(packet.buffer(), options)`，最后无论如何 `packet_history_->OnPacketSent(std::move(packet), now)`（[rtp_sender_egress.cc:340](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L340)）。

### 步骤 S4 — 重传与 RTX

`RtpPacketHistory::OnPacketSent` 在 `keep_plain_retransmission_extensions_` 时 `packet->Seal()`（[rtp_packet_history.cc:111-118](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L111-L118)），然后 `PutRtpPacket`（[rtp_packet_history.cc:151](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L151)）。

收到 NACK 后 `RTPSender::ReSendPacket`（[rtp_sender.cc:319-365](../../../webrtc/modules/rtp_rtcp/source/rtp_sender.cc#L319-L365)）：

```cpp
packet_history_->GetPacketAndMarkAsPending(packet_id, [&](const RtpPacketToSend& stored) {
  if (retransmission_rate_limiter_ && !retransmission_rate_limiter_->TryUseRate(size))
    return nullptr;                                  // 超重传码率上限就放弃
  retransmit_packet = rtx ? BuildRtxPacket(stored) : make_unique(stored);
  ...
});
packet->set_packet_type(kRetransmission);            // L358
paced_sender_->EnqueuePackets(std::move(packets));   // 仍走 Pacer
```

**RTX 的接收端还原**在 `RtxReceiveStream::OnRtpPacket`（[rtx_receive_stream.cc:76-117](../../../webrtc/call/rtx_receive_stream.cc#L76-L117)）：读 2 字节 osn（[rtx_receive_stream.cc:101](../../../webrtc/call/rtx_receive_stream.cc#L101)），`SetSsrc(media_ssrc_)`、`SetSequenceNumber(osn)`、`SetPayloadType(it->second)`、**`set_recovered(true)`**（[rtx_receive_stream.cc:110](../../../webrtc/call/rtx_receive_stream.cc#L110)），再喂给媒体 sink。注意它**没有解 MID/RSID**，只在 `CopyHeaderFrom` 里继承——`recovered=true` 的包在步骤 8 会被跳过 event log 与 RTCP RR 统计。

### 步骤 S5 — Padding

`PacketRouter::GeneratePadding`（[packet_router.cc:264](../../../webrtc/modules/pacing/packet_router.cc#L264)）→ `RTPSender::GeneratePadding`（[rtp_sender.h:106](../../../webrtc/modules/rtp_rtcp/source/rtp_sender.h#L106)）。优先用「最近未确认的媒体包做 RTX probe」，否则用纯 padding（原因见 [pc/g3doc/rtp.md:56-100](../../../webrtc/pc/g3doc/rtp.md#L56-L100)：padding probe 受 256 字节上限限制、包数更多）。

---

## RTCP

### 发送：复合包规则

`RTCPSender::SendRTCP`（[rtcp_sender.cc:513-537](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L513-L537)）→ `ComputeCompoundRTCPPacket`（[rtcp_sender.cc:548-620](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L548-L620)）。调度用的是 `builders_` 表（[rtcp_sender.cc:159-170](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L159-L170)）：

```cpp
builders_[kRtcpSr] = &RTCPSender::BuildSR;      builders_[kRtcpRr] = &RTCPSender::BuildRR;
builders_[kRtcpSdes] = &RTCPSender::BuildSDES;  builders_[kRtcpBye] = &RTCPSender::BuildBYE;
builders_[kRtcpPli] = &RTCPSender::BuildPLI;    builders_[kRtcpFir] = &RTCPSender::BuildFIR;
builders_[kRtcpRemb] = &RTCPSender::BuildREMB;  builders_[kRtcpNack] = &RTCPSender::BuildNACK;
```

复合规则的关键分支：
- `method_ == kOff` → 直接拒发（[rtcp_sender.cc:553-556](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L553-L556)）。
- 没发过媒体（`last_frame_capture_time_` 为空）时不允许发 SR；若只是要 SR 且没别的 flag，返回 0；`sending_ && kCompound` 时**不允许发任何不带 SR 的 RTCP**（[rtcp_sender.cc:562-575](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L562-L575)）。
- BYE 被特殊抽出，**最后追加**（[rtcp_sender.cc:594-599](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L594-L599)）。

各 builder：`BuildSR`（[rtcp_sender.cc:309](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L309)）用 `last_rtp_timestamp_ + 经过时间×rate` 外推 RTP 时间戳并 `CreateReportBlocks`；`BuildRR`（[rtcp_sender.cc:348](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L348)）在 `kCompound` 下即使没有 report block 也发；`BuildPLI`（[rtcp_sender.cc:357](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L357)）/ `BuildFIR`（[rtcp_sender.cc:369](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L369)）都要求 `remote_ssrc_` 已设；`BuildREMB`（[rtcp_sender.cc:383](../../../webrtc/modules/rtp_rtcp/source/rtcp_sender.cc#L383)）。

周期：视频默认 1 s、音频默认 5 s（[rtcp_receiver.cc:83-84](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L83-L84)），视频还会按 RFC 3550 的 `360 / send_bitrate_kbps` 收紧（`ComputeTimeUntilNextReport`）。

### 接收：`RTCPReceiver`

`IncomingPacket`（[rtcp_receiver.cc:183-193](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L183-L193)）→ `ParseCompoundPacket`（[rtcp_receiver.cc:332-412](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L332-L412)）按 `type()` + `fmt()` 双重分派：

| RTCP | PT | FMT | 处理 |
| --- | --- | --- | --- |
| SR | 200 | — | `HandleSenderReport` → `report_block_datas` |
| RR | 201 | — | `HandleReceiverReport` → `report_block_datas` |
| SDES | 202 | — | `HandleSdes` → CNAME |
| BYE | 203 | — | `HandleBye` |
| APP | 204 | — | `HandleApp` |
| RTPFB | 205 | 1 | `HandleNack`（[nack.h:26](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/nack.h#L26)） |
| RTPFB | 205 | 3/4 | TMMBR / TMMBN |
| RTPFB | 205 | 5 | RapidResyncRequest |
| RTPFB | 205 | **15** | `HandleTransportFeedback`（[transport_feedback.h:47](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/transport_feedback.h#L47)） |
| RTPFB | 205 | **11** | `HandleCongestionControlFeedback` |
| PSFB | 206 | 1 | `HandlePli`（[pli.h:24](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/pli.h#L24)） |
| PSFB | 206 | 4 | `HandleFir`（[fir.h:26](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/fir.h#L26)） |
| PSFB | 206 | 15 | REMB |

分派完成后 `TriggerCallbacksFromRtcpPacket`（[rtcp_receiver.cc:948](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L948)）统一回调，顺序是「先 TMMBR/REMB，再 NACK，再 report block，再 transport feedback」——见 [rtcp_receiver.cc:1008-1019](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L1008-L1019)。

### `congestion_control_feedback` 与 TransportFeedback 的关系（重点）

**结论：两者是同一件事的两代格式，不是叠加关系。**

- `rtcp::TransportFeedback`：PT=205、**FMT=15**，draft-holmer-rmcat-transport-wide-cc-extensions-01（TWCC）。类声明 [transport_feedback.h:29](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/transport_feedback.h#L29)，tick = 0.25 ms。
- `rtcp::CongestionControlFeedback`：PT=205、**FMT=11**，**RFC 8888**。类声明 [congestion_control_feedback.h:28](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/congestion_control_feedback.h#L28)，`kFeedbackMessageType = 11`（[congestion_control_feedback.h:42](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/congestion_control_feedback.h#L42)）。

差异在载荷表达：TWCC 用「base seq + delta 位图」；RFC 8888 用「每个包显式给 SSRC + 到达时间偏移 + ECN」，因此**一个报文可以同时回报多个 SSRC**（`PacketInfo` 里带 `ssrc`，[congestion_control_feedback.h:30-40](../../../webrtc/modules/rtp_rtcp/source/rtcp_packet/congestion_control_feedback.h#L30-L40)）。

接收侧的选择在 `ReceiveSideCongestionController::OnReceivedPacket`（[receive_side_congestion_controller.cc:124-152](../../../webrtc/modules/congestion_controller/receive_side_congestion_controller.cc#L124-L152)）：

```cpp
if (send_rfc8888_congestion_feedback_) {
  congestion_control_feedback_generator_.OnReceivedPacket(packet);  // 独占，不留 TWCC
  return;
}
```

`send_rfc8888_congestion_feedback_` 由 `SetPreferredRtcpCcAckType`（[receive_side_congestion_controller.cc:113-121](../../../webrtc/modules/congestion_controller/receive_side_congestion_controller.cc#L113-L121)）设置，值来自 SDP 协商（`NegotiatedRtcpCcAckType`，[sdp_offer_answer.cc:1358](../../../webrtc/pc/sdp_offer_answer.cc#L1358)）。**所以它是二选一：协商到 CCFB 就完全改用 RFC 8888，TWCC 生成器不再被喂包。**

Field trial：`WebRTC-RFC8888CongestionControlFeedback`（[rfc8888_congestion_control_feedback_experiment.h:21-33](../../../webrtc/rtc_base/experiments/rfc8888_congestion_control_feedback_experiment.h#L21-L33)）——**默认开启**，只有显式设 `Disabled` 才关；`offer` 参数单独控制是否主动 offer。接收侧也受它门控（[rtcp_receiver.cc:161](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L161)）：关掉时 FMT=11 会 `[[fallthrough]]` 到 `num_skipped_packets_`（[rtcp_receiver.cc:402-410](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L402-L410)）。

生成器 `CongestionControlFeedbackGenerator`（[congestion_control_feedback_generator.h:59](../../../webrtc/modules/remote_bitrate_estimator/congestion_control_feedback_generator.h#L59)）默认 25 ms~250 ms 一个反馈区间，收齐一帧（marker bit）就提前发。

> **`pc/congestion_control_feedback_*.{h,cc}` 是另一条产品线**：`WireProtocol::kDtlsWithFeedback` 下 **不带 RTCP framing** 的同构报告（[congestion_control_feedback_report.h:24-38](../../../webrtc/pc/congestion_control_feedback_report.h#L24-L38)、[congestion_control_feedback_reporter.h:25-31](../../../webrtc/pc/congestion_control_feedback_reporter.h#L25-L31)）。复用同一个 RFC 8888 布局（`CongestionControlFeedbackBlock`），但由 `DtlsPacketProcessor` 层收发，**与 `rtcp::CongestionControlFeedback` 不共享代码路径**。读代码时不要把它当成 RTCP 的一个新包类型。

### `RtpRtcpInterface` 的调度面

发送/接收侧都只通过接口（[rtp_rtcp_interface.h:207](../../../webrtc/modules/rtp_rtcp/source/rtp_rtcp_interface.h#L207) 起）：

- `IncomingRtcpPacket(...)`（L207）
- `AssignSequenceNumber(RtpPacketToSend&)`（L318）
- `SendPacket(unique_ptr<RtpPacketToSend>, PacedPacketInfo)`（L324）
- `SendNack(const std::vector<uint16_t>&)`（L429）
- `SendPictureLossIndication()` / `SendFullIntraRequest()`（L441 / L443），实现只是 `SendRTCP(kRtcpPli)` / `SendRTCP(kRtcpFir)`

接收侧的 RTCP 入口是 `RtpVideoStreamReceiver2::DeliverRtcp`（[rtp_video_stream_receiver2.cc:1663-1671](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1663-L1671)），而 `Call::DeliverRtcpPacket`（[call.cc:1424-1455](../../../webrtc/call/call.cc#L1424-L1455)）是**广播式**：把同一个 RTCP 复合包喂给所有收/发流的 `DeliverRtcp`，谁认 `media_ssrc` 谁处理。**没有 RTCP demuxer**——这点和 RTP 完全不同。

---

## FEC

### FlexFEC

解耦设计：`FlexfecReceiveStreamImpl` 是独立 stream，注册到 **Level 2** controller（[flexfec_receive_stream_impl.cc:153-167](../../../webrtc/call/flexfec_receive_stream_impl.cc#L153-L167)），`OnRtpPacket` 只做转发（[flexfec_receive_stream_impl.cc:174-186](../../../webrtc/call/flexfec_receive_stream_impl.cc#L174-L186)）。

`FlexfecReceiver::OnRtpPacket`（[flexfec_receiver.cc:68-85](../../../webrtc/modules/rtp_rtcp/source/flexfec_receiver.cc#L68-L85)）**先挡掉 `packet.recovered()`**（[flexfec_receiver.cc:74](../../../webrtc/modules/rtp_rtcp/source/flexfec_receiver.cc#L74)），避免与自己的 `ProcessReceivedPacket` 形成递归。

恢复路径：`ProcessReceivedPacket`（[flexfec_receiver.cc:154-206](../../../webrtc/modules/rtp_rtcp/source/flexfec_receiver.cc#L154-L206)）调 `erasure_code_->DecodeFec`，对每个新恢复包 `parsed_packet.set_recovered(true)` 后 `recovered_packet_receiver_->OnRecoveredPacket(parsed_packet)`（[flexfec_receiver.cc:186](../../../webrtc/modules/rtp_rtcp/source/flexfec_receiver.cc#L186)）。

因为 controller 本身就实现了 `RecoveredPacketReceiver`（`RtpStreamReceiverController::OnRecoveredPacket`，[rtp_stream_receiver_controller.cc:80-84](../../../webrtc/call/rtp_stream_receiver_controller.cc#L80-L84)），恢复包**又回到 Level 2 demux**，按 SSRC 送到媒体 `RtpVideoStreamReceiver2::OnRecoveredPacket`（[rtp_video_stream_receiver2.cc:923-931](../../../webrtc/video/rtp_video_stream_receiver2.cc#L923-L931)）——**绕过 `OnRtpPacket`，不写 event log、不重复计入 RR**。

### ULPFEC

ULPFEC 是 `RtpVideoStreamReceiver2` 自己的成员（`ulpfec_receiver_`），回调目标是 `this`。`UlpfecReceiver::ProcessReceivedFec`（[ulpfec_receiver.cc:192](../../../webrtc/modules/rtp_rtcp/source/ulpfec_receiver.cc#L192)）会把**收到的媒体包**也回吐一遍 `OnRecoveredPacket`（[ulpfec_receiver.cc:218](../../../webrtc/modules/rtp_rtcp/source/ulpfec_receiver.cc#L218)），恢复出来的包同样走 [ulpfec_receiver.cc:259](../../../webrtc/modules/rtp_rtcp/source/ulpfec_receiver.cc#L259)。这就是 `OnRecoveredPacket` 里要判 `PayloadType() == red_payload_type_` 的原因（RED 包裹的恢复包无法正确处理）。

### `FecController`（api/ 层）

[api/fec_controller.h:53-86](../../../webrtc/api/fec_controller.h#L53-L86) 只有 5 个纯虚函数：`SetProtectionCallback`、`SetProtectionMethod`、`SetEncodingData`、`UpdateFecRates`、`UpdateWithEncodedData`、`UseLossVectorMask`。实现是 `FecControllerDefault`（`modules/video_coding/fec_controller_default.h:29`）。

接线点：`RtpVideoSender` 构造时 `SetProtectionMethod(fec_enabled, NackEnabled())` 与 `SetProtectionCallback(this)`（[rtp_video_sender.cc:545](../../../webrtc/call/rtp_video_sender.cc#L545)）。`OnPacketFeedbackVector`（[rtp_video_sender.cc:957-1016](../../../webrtc/call/rtp_video_sender.cc#L957-L1016)）把每个包的收/丢转成 `loss_mask_vector_`（只在 `UseLossVectorMask()` 为真时），并把 `early_loss_detected_per_ssrc` 直接转成 `ReSendPacket` 调用——**这是「反馈驱动的提前重传」，与 NACK 是两条独立的重传来源。**

---

## 仿真 / 测试设施

读 WebRTC 链路测试绕不开这一套：

| 设施 | 位置 | 说明 |
| --- | --- | --- |
| `Transport` | [api/call/transport.h:42](../../../webrtc/api/call/transport.h#L42) | 发送侧唯一出口：`SendRtp` / `SendRtcp` |
| `DirectTransport` | [test/direct_transport.h:53](../../../webrtc/test/direct_transport.h#L53) | 测试用 `Transport` 实现。`SendRtp`（[direct_transport.h:69](../../../webrtc/test/direct_transport.h#L69)）把字节直接构造成 `RtpPacketReceived` 并 `fake_network_->DeliverRtpPacket(...)`（[direct_transport.cc:134](../../../webrtc/test/direct_transport.cc#L134)）——**不经过 SrtpTransport，也不经过 packet_router** |
| `Demuxer`（test 内部） | [test/direct_transport.h:38](../../../webrtc/test/direct_transport.h#L38) | 按 payload type → MediaType 的映射，模拟 Level 1 的「这条流是音频还是视频」 |
| `SimulatedPacketReceiverInterface` | [call/simulated_packet_receiver.h:23](../../../webrtc/call/simulated_packet_receiver.h#L23) | `DirectTransport` 与网络模拟之间的私有接口 |
| `SimulatedNetwork` | [test/network/simulated_network.h:45](../../../webrtc/test/network/simulated_network.h#L45) | 链路模型：丢包 / 容量 / 额外时延 / 重排序 / 包开销 / ECN 转发 |
| `BuiltInNetworkBehaviorConfig` | [api/test/simulated_network.h:83-103](../../../webrtc/api/test/simulated_network.h#L83-L103) | 上面那些参数的具体字段：`queue_length_packets`、`queue_delay_ms`、`link_capacity`、`loss_percent`、`allow_reordering`、`avg_burst_loss_length`、`forward_ecn` |
| `call/simulated_network.h` | [call/simulated_network.h:15](../../../webrtc/call/simulated_network.h#L15) | **只是转发头**，真的实现在 `test/network/simulated_network.h`（依 bugs.webrtc.org/14525 保留的兼容壳） |

`PacketReceiver` 接口（[call/packet_receiver.h:24-40](../../../webrtc/call/packet_receiver.h#L24-L40)）是这段的注入点：`DeliverRtpPacket(MediaType, RtpPacketReceived, undemuxable_handler)` 与 `DeliverRtcpPacket(CopyOnWriteBuffer)`。生产环境的实现是 `Call`（经 `PeerConnection` 注入的 lambda，[peer_connection.cc:3306](../../../webrtc/pc/peer_connection.cc#L3306) / [peer_connection.cc:3317](../../../webrtc/pc/peer_connection.cc#L3317)）；测试里是 `SimulatedPacketReceiverInterface`。

**注意 `DeliverRtcpPacket` 的注释说「Must be called on the worker thread」，而 `DeliverRtpPacket` 说「network thread or worker thread」**——这是 `packet_receiver.h` 里遗留的过时注释，实际两者都在 network thread 上跑（`Call::DeliverRtcpPacket` 开头就是 `RTC_DCHECK_RUN_ON(network_thread_)`，[call.cc:1426](../../../webrtc/call/call.cc#L1426)）。

---

## handoff

**H5 → 08/09（视频/音频接收）**

交给 `complete_frame_callback_->OnCompleteFrame(VideoFrame)` 的东西已经具备：

1. **header extension 已全部解析**：`VideoOrientation`、`PlayoutDelayLimits`、`ColorSpaceExtension`、`VideoTimingExtension`、`DependencyDescriptor`/`GenericFrameDescriptor`、`CorruptionDetectionExtension`、`VideoFrameTrackingIdExtension` 都已落到 `RTPVideoHeader` / `RtpPacketInfo`。
2. **SSRC 与 MID 路由已完成**：Level 1 定了 m-section，Level 2 定了 receive stream，`RtpPacketInfo` 里带正确的 `ssrc` / `csrcs` / `rtp_timestamp` / `receive_time` / `absolute_capture_time`。
3. **序号已 unwrap**：`int64_t unwrapped_seq_num` 已经随 `PacketBuffer::Packet` 走完。
4. **接收统计与 NACK 已记账**：`rtp_receive_statistics_->OnRtpPacket` 与 `nack_module_->OnReceivedPacket` 都已调用过（且 `recovered` 包被正确排除）。
5. **音频侧不同**：音频走 `ChannelReceive::OnRtpPacket`（[channel_receive.cc:707-753](../../../webrtc/audio/channel_receive.cc#L707-L753)），扩展是以旧的 `RTPHeader` 结构交给 NetEq 的，且仍有 `packet.GetHeader(&header)` 这条 legacy 桥（`RtpPacketReceived::GetHeader` 标了 `TODO(bugs.webrtc.org/15054)`）。

**H5 → 07（拥塞控制）** 的输入已明确为两条：
- `Call::NotifyBweOfReceivedPacket`（[call.cc:1505](../../../webrtc/call/call.cc#L1505)）→ `receive_side_cc_.OnReceivedPacket`，产出 TWCC 或 RFC 8888 反馈；
- `RTCPReceiver::TriggerCallbacksFromRtcpPacket`（[rtcp_receiver.cc:1008-1019](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L1008-L1019)）→ `network_link_rtcp_observer_->OnTransportFeedback` / `OnCongestionControlFeedback` / `OnReport` / `OnRttUpdate`。

---

## 读源码时的坑

### 坑 1 — `RtpPacketReceived` / `RtpPacket` / `RtpPacketToSend` 只有一层继承，字段完全不对称

三者是 `RtpPacket` 的两个**平行子类**，不是三层继承：

- `RtpPacket`（[rtp_packet.h:30](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.h#L30)）：只有 header + `CopyOnWriteBuffer` + `extensions_`。
- `RtpPacketReceived : public RtpPacket`（[rtp_packet_received.h:28](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_received.h#L28)）：加 `arrival_time_`、`ecn_`、`payload_type_frequency_`、`recovered_`。
- `RtpPacketToSend : public RtpPacket`（[rtp_packet_to_send.h:33](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_to_send.h#L33)）：加 `capture_time`、`packet_type`、`allow_retransmission`、`allow_sending`、`transport_sequence_number`、`retransmitted_sequence_number`。

反直觉之处：
- **`RtpPacketReceived` 有 `arrival_time()`，`RtpPacketToSend` 有 `capture_time()`，两者语义都在「本机时钟」，但方向相反**。`RtpPacketToSend::capture_time()` 在 `RTPSender::EnqueuePackets` 里被兜底设为 `now`（[rtp_sender.cc:524-526](../../../webrtc/modules/rtp_rtcp/source/rtp_sender.cc#L524-L526)），所以它可能不是真正的采集时间。
- **两者都能被 `Seal()`**（[rtp_packet.h:110](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.h#L110)），但只有发送侧会用。sealed 之后 `AllocateExtension` 会 `RTC_DCHECK_NOTREACHED()`（[rtp_packet.cc:677-682](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.cc#L677-L682)）。
- `RtpPacketReceived` 的 `arrival_time` 默认为 **`Timestamp::MinusInfinity()`**（[rtp_packet_received.h:75](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_received.h#L75)），不是 0。任何「有没有时间」的判断必须用 `IsFinite()`；用 `> Timestamp::Zero()` 会把「无时间」误判为「无时间戳」以外的语义。

### 坑 2 — 两级 demux 用的是**同一个类**，但构造参数不同，且第二级几乎只按 SSRC

`RtpDemuxer` 的默认构造是 `use_mid = true`（[rtp_demuxer.h:144](../../../webrtc/call/rtp_demuxer.h#L144)），`RtpTransport` 用的是默认（[rtp_transport.h:174](../../../webrtc/pc/rtp_transport.h#L174)）；而 `RtpStreamReceiverController` 显式传 `false`（[rtp_stream_receiver_controller.h:76](../../../webrtc/call/rtp_stream_receiver_controller.h#L76)）。

后果：**在 Level 2 里 `use_mid_ == false`，`ResolveSink` 的 `has_mid` 恒为 false，那条「未知 MID 直接丢包」的规则（[rtp_demuxer.cc:366](../../../webrtc/call/rtp_demuxer.cc#L366)）在这一级永远不会触发。** 同时 `latch_ssrc_id` 对 `mid_by_ssrc_` 也不会写入。

所以「两级 demux」在代码上不是两个不同的算法，而是**同一个算法的两次退化实例**：第一级有 MID/RSID/PT 全套规则，第二级退化成 SSRC 精确匹配 + RSID 兜底。读 `rtp_demuxer.cc` 时很容易以为两处都在做 BUNDLE 解析。

另外 `RtpDemuxer` 明确声明「isn't thread aware」（[rtp_demuxer.h:96-98](../../../webrtc/call/rtp_demuxer.h#L96-L98)），它内部**一个 `SequenceChecker` 都没有**；线程保证全靠外层（`RtpTransport::network_thread_checker_` / `RtpStreamReceiverController::network_thread_`）。

### 坑 3 — header extension ID 的 15 既是「two-byte 起点」又是「one-byte 保留值」

- `kOneByteHeaderExtensionMaxId = 14`（[rtp_header_extension_id.h:92-94](../../../webrtc/api/rtp_header_extension_id.h#L92-L94)），所以 one-byte 可用 1~14。
- 但解析 one-byte 时 **id == 15 是保留值，遇到就 `break` 终止整个扩展解析**（[rtp_packet.cc:579-601](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.cc#L579-L601)）。
- 自动分配时：先在 **14→1 倒序**找空闲 ID（[payload_type_picker.cc:477-486](../../../webrtc/call/payload_type_picker.cc#L477-L486)），只有 `id_domain == kTwoByteAllowed` 才从 **16** 开始往上找，**跳过 15**（[payload_type_picker.cc:488-497](../../../webrtc/call/payload_type_picker.cc#L488-L497)）；`AddMapping` 遇到 15 会 `RTC_LOG(LS_WARNING)`（[payload_type_picker.cc:508-510](../../../webrtc/call/payload_type_picker.cc#L508-L510)）。
- `extmap-allow-mixed` 在 WebRTC 里的语义**被借用**了：注释直说「为向后兼容，它被用来表示支持 two-byte 扩展」（[media_session.cc:1183-1189](../../../webrtc/pc/media_session.cc#L1183-L1189)）。
- `AllocateExtension` 在**没有** `extmap_allow_mixed` 时，id > 14 或长度 > 16 的扩展**直接返回空 span**（[rtp_packet.cc:683-700](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.cc#L683-L700)）——即扩展会被静默丢掉，不报错。

**历史兼容约束（rules 强制点）**：`knowledge_base/rules/pc/validate-rtp-header-extension-ids-against-history.md`（[validate-rtp-header-extension-ids-against-history.md:1](../../../webrtc/knowledge_base/rules/pc/validate-rtp-header-extension-ids-against-history.md#L1)）要求按 RFC 8285 §4.1「同一 RTP session 内一个 ID 不得改绑到另一个 URI」。**当前代码只做到了「对当前活跃 MID 生效」这一半**——`RtpTransport::VerifyRtpHeaderExtensionMap` 只遍历 `header_extensions_by_mid_`（活跃表），并且留了明确的 TODO 承认做不到历史检查（[rtp_transport.cc:250-254](../../../webrtc/pc/rtp_transport.cc#L250-L254)）：

```cpp
// TODO: bugs.webrtc.org/503013383 - Introduce checking against IDs that are
// currently not present in the SDP, but have been used in previous
// negotiation rounds.
```

也就是说：**这条规则在代码里是「已知未实现」状态**。写文档或评审时不要声称 WebRTC 已完整校验。

### 坑 4 — `RtpPacketHistory` 的「seal」逻辑决定重传字节完全一致，但也意味着 `TransportSequenceNumber` 不会再变

[rtp_packet_history.cc:111-118](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L111-L118)：

```cpp
if (keep_plain_retransmission_extensions_) {
  packet->Seal();
}
```

**⚠️ 这里有 field trial 门控**：`keep_plain_retransmission_extensions_` 在构造时由 `!field_trials.IsDisabled("WebRTC-KeepPlainRetransmissionExtensions")` 决定（[rtp_packet_history.cc:70-73](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L70-L73)），即**默认开启**、只有显式 `Disabled` 才关。关掉之后非 RTX 重传不再 seal，`PacketRouter` 会重新给它分配 transport sequence number——「重传复用原始字节」这个结论就**不再成立**。读这段代码时不要假设 seal 是绝对的。

配合 `PacketRouter::SendPacket` 的 `if (!packet->is_sealed())`（[packet_router.cc:201](../../../webrtc/modules/pacing/packet_router.cc#L201)），非 RTX 重传会**复用原始 RTP 序号与原始 transport sequence number**，只有 RTX 重传（新建对象、未 sealed）才拿新序号（注释在 [packet_router.cc:211-216](../../../webrtc/modules/pacing/packet_router.cc#L211-L216)）。

反直觉的地方：**同一份逻辑还负责「flush 包」**。`!allow_sending()` 的包通过 `PutRtpPacket` 以未 sealed 状态进历史（[rtp_sender_egress.cc:221-229](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L221-L229)），首次真实发送时会被替换成 sealed 版本（[rtp_packet_history.cc:126-140](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L126-L140)）。所以「历史里存的包」和「网线上发的包」不保证同一份字节，取决于它走没走过真实发送。

### 坑 5 — 序号/时间戳回绕无处不在，且有些地方用的是非标准位宽

`knowledge_base/rules/general/use-wraparound-helpers-for-rtp-timestamps-and-sequence-numbers.md`（[use-wraparound-helpers-for-rtp-timestamps-and-sequence-numbers.md:1](../../../webrtc/knowledge_base/rules/general/use-wraparound-helpers-for-rtp-timestamps-and-sequence-numbers.md#L1)）。

代码里已经正确使用的地方：
- `NackRequester`：`ForwardDiff(seq_num_start, seq_num_end)`、`AheadOf`、`AheadOrAt`、`ReverseDiff`（[nack_requester.cc:206-233](../../../webrtc/modules/video_coding/nack_requester.cc#L206-L233)、[nack_requester.cc:244-248](../../../webrtc/modules/video_coding/nack_requester.cc#L244-L248)）。
- `PacketSequencer`：`media_sequence_number_++` 是 `uint16_t`，靠整数回绕，`RtpSenderEgress` 的连续性断言写成 `static_cast<uint16_t>(*last_sent_seq_ + 1)`（[rtp_sender_egress.cc:160-161](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L160-L161)）——**必须先截到 uint16 再比较**，直接 `*last_sent_seq_ + 1` 会得到 int。
- `RtpVideoStreamReceiver2::UnwrapSequenceNumberOrRecover` 用 `rtp_seq_num_unwrapper_` 的 `Unwrap` / `PeekUnwrap`（[rtp_video_stream_receiver2.cc:626-640](../../../webrtc/video/rtp_video_stream_receiver2.cc#L626-L640)），并用 `kPacketBufferMaxSize` 判定「大幅回退」并要求关键帧。

**非标准位宽**的坑：`AbsoluteSendTime` 是 **24 bit**（[rtp_header_extensions.h:48-58](../../../webrtc/modules/rtp_rtcp/source/rtp_header_extensions.h#L48-L58)），但发送时写成 `*packet->transport_sequence_number() & 0xFFFF` 那样的显式掩码（[rtp_sender_egress.cc:247-255](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_egress.cc#L247-L255)）；值本身由 `AbsoluteSendTime::To24Bits(...)` 产生。任何对 24 bit 值做裸减法的代码都会在 2^24 边界翻成约 `0xFFFFFFFF`。

另外 `RtpHeaderExtensionId` 的 `<=>` 是**默认生成的字典序比较**（[rtp_header_extension_id.h:64-65](../../../webrtc/api/rtp_header_extension_id.h#L64-L65)），在 `SuggestMapping` 的 `for (id = 14; id >= kMinId; id = id - 1)` 循环里是安全的（因为到 1 就停），但**如果循环下界写成 `kMinId - 1` 就会因为 `uint8_t` 回绕成 255 而死循环**——这是这种手写倒序循环的固有风险。

### 坑 6 — `NackRequester` 的 `RTC_DCHECK_RUN_ON(worker_thread_)` 与实际调用线程不一致

`NackRequester` 构造时拿到的 `current_queue` 是 `RtpVideoStreamReceiver2` 的 `network_queue_`（[rtp_video_stream_receiver2.cc:308-313](../../../webrtc/video/rtp_video_stream_receiver2.cc#L308-L313)），所以 `worker_thread_` 在这里**实际上就是 network thread**——命名完全误导。

而 `ClearUpTo` 留了注释承认：「本方法实际被 worker 线程调用，但调用栈上的 thread checker 声称属于 network thread」（[nack_requester.cc:190-195](../../../webrtc/modules/video_coding/nack_requester.cc#L190-L195)）。`OnReceivedPacket` 的 `is_retransmitted` 也被硬编码为 `true`，导致**重排序统计永远不更新**（[nack_requester.cc:137-140](../../../webrtc/modules/video_coding/nack_requester.cc#L137-L140) 的 TODO）——这意味着 `WaitNumberOfPackets(0.5)` 在实践中基本恒返回 0，首次 NACK 是「立即」而不是「等重排序窗口」。

### 坑 7 — `RtcpFeedbackBuffer` 让 PLI 和 NACK 互斥

[rtp_video_stream_receiver2.cc:242-257](../../../webrtc/video/rtp_video_stream_receiver2.cc#L242-L257)：

```cpp
if (request_key_frame) {
  key_frame_request_sender_->RequestKeyFrame();
} else if (!nack_sequence_numbers.empty()) {
  nack_sender_->SendNack(nack_sequence_numbers, true);
}
```

**同一批次里只要有待发的关键帧请求，这一批 NACK 就被整个丢弃**（`std::swap` 已经把 `nack_sequence_numbers_` 清空）。这在「丢包 + 需要关键帧」同时发生时是刻意设计（关键帧到了就不用重传了），但如果关键帧请求本身被对端忽略，这段时间的 NACK 就永久丢了。读 `RtcpFeedbackBuffer` 的调用点 `OnReceivedPayloadData` 时容易漏掉这一点。

### 坑 8 — `Call::DeliverRtcpPacket` 是广播，没有 RTCP demuxer

[call.cc:1424-1455](../../../webrtc/call/call.cc#L1424-L1455) 把**同一个复合包**依次喂给所有 `video_receive_streams_` → `audio_receive_streams_` → `video_send_streams_` → `audio_send_ssrcs_`。

后果：
- 每个流自己 `RTCPReceiver::ParseCompoundPacket` 一遍，**同一个 RTCP 包被解析 N 次**。
- `HandleNack` 里有 `if (receiver_only_ || local_media_ssrc() != nack.media_ssrc()) return true;` 这样的过滤（[rtcp_receiver.cc:616-618](../../../webrtc/modules/rtp_rtcp/source/rtcp_receiver.cc#L616-L618)），正确性靠每个流自己判断，而不是靠路由。
- 这也是为什么 RTP 有两级 demux 而 RTCP 一级都没有——**对称性在这里不成立**。

---

## 未确认项

- `RtpPacketHistory::GetPacketAndMarkAsPending`（[rtp_packet_history.cc:210-240](../../../webrtc/modules/rtp_rtcp/source/rtp_packet_history.cc#L210-L240)）内部对 `pending_transmission_` 的完整状态机只读了前 30 行，其「同一包被多次 NACK 时是否重发」的精确时序**未完整确认**。
- `video/timing/` 下 `rtt_simulator.cc` / `assembler.cc` 这套「离线重放」链路与生产路径的差异**未逐行比对**（本文只覆盖生产路径）。
- `Sframe` 相关分支（`sframe_required_by_negotiation_`，[rtp_video_stream_receiver2.cc:1383-1386](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1383-L1386)）在 2026-12 这个版本是新增的整条并行路径，本文未展开。
