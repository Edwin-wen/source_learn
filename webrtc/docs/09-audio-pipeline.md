---
doc_id: 09-audio-pipeline
title: 音频发送与接收链路（NetEq）
owner: audio-pipeline
status: done
confidence: high
generated_at: 2026-12-14
---

# 09 音频发送与接收链路（NetEq）

## 一句话定位

音频链路是一条被**音频设备以固定 10 ms 节拍硬驱动**的同步流水线：采集侧 `AudioTransportImpl::RecordedDataIsAvailable` 每 10 ms 被 ADM 推一帧 → `ChannelSend` 投递到独立编码队列 → ACM → `AudioEncoder` → `RTPSenderAudio`；接收侧由播放设备每 10 ms **拉**一次 `AudioMixer` → `ChannelReceive::GetAudioFrameWithInfo` → **NetEq** 产出 10 ms 音频。视频是事件驱动的（来一帧算一帧），音频是节拍驱动的（时钟到了必须交出 10 ms），这个结构性差异决定了 NetEq 必须能做 PLC 与时间伸缩——因为「没数据」时它不能等，只能编。

---

## 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant ADM as AudioDeviceModule
    participant AT as AudioTransportImpl
    participant APM as AudioProcessing
    participant ASS as AudioSendStream
    participant CS as ChannelSend
    participant EQ as AudioEncoderQueue
    participant ACM as AudioCodingModule
    participant ENC as AudioEncoder(Opus/RED/CNG)
    participant RTP as RTPSenderAudio

    Note over ADM,RTP: ── 发送：10 ms 节拍推 ──
    ADM->>AT: RecordedDataIsAvailable(10ms PCM)
    AT->>APM: ProcessCaptureFrame → ProcessAudioFrame
    AT->>ASS: SendProcessedData → SendAudioData(frame)
    ASS->>CS: ProcessAndEncodeAudio(frame)
    CS->>EQ: PostTask（跨队列，音频线程→编码线程）
    EQ->>ACM: Add10MsData(frame)
    ACM->>ENC: Encode(rtp_timestamp, pcm)
    ENC-->>ACM: EncodedInfo + payload
    ACM->>CS: SendData(...)（AudioPacketizationCallback）
    CS->>RTP: SendRtpAudio → SendAudio（network_thread）

    Note over ADM,RTP: ── 接收：10 ms 节拍拉 ──
    ADM->>AT: NeedMorePlayData(10ms)
    AT->>MIX: AudioMixerImpl::Mix
    MIX->>CR: GetAudioFrameWithInfo（每个 Source）
    CR->>NE: NetEq::GetAudio(10ms) ← 决策+解码+伸缩+PLC
    NE-->>CR: AudioFrame
    CR-->>MIX: kNormal/kMuted
    MIX->>AT: FrameCombiner::Combine
    AT->>APM: ProcessReverseAudioFrame
    AT-->>ADM: 10ms 混音 PCM
```

---

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AudioState` | [audio_state.h:35](../../../webrtc/audio/audio_state.h#L35) | 流的编排根：持有 `AudioTransportImpl`、`AudioProcessing`、`AudioMixer`，维护 `sending_streams_` / `receiving_streams_` |
| `AudioTransportImpl` | [audio_transport_impl.cc:98](../../../webrtc/audio/audio_transport_impl.cc#L98) | 采集/播放的唯一汇合点；**APM 在这里被调** |
| `ChannelSend` | [channel_send.cc:158](../../../webrtc/audio/channel_send.cc#L158) | 发送通道：ACM 宿主 + `AudioPacketizationCallback` 实现 + 编码队列 |
| `ChannelReceive` | [channel_receive.cc:142](../../../webrtc/audio/channel_receive.cc#L142) | 接收通道：NetEq 宿主，且自身就是 `AudioMixer::Source` |
| `NetEqImpl` | [neteq_impl.h:64](../../../webrtc/modules/audio_coding/neteq/neteq_impl.h#L64) | 抖动缓冲 + PLC + 时间伸缩的**全部实现**，2021 行 |
| `NetEq::Operation` | [neteq.h:146](../../../webrtc/api/neteq/neteq.h#L146) | 11 个「这次要做什么」的指令（kNormal/kMerge/kExpand/kAccelerate/kFastAccelerate/kPreemptiveExpand/kRfc3389Cng/...） |
| `NetEq::Mode` | [neteq.h:160](../../../webrtc/api/neteq/neteq.h#L160) | 15 个「上次实际做成了什么」，**与 Operation 不是一一对应**（有 `kAccelerateFail` 等） |
| `NetEqController` | [neteq_controller.h:58](../../../webrtc/api/neteq/neteq_controller.h#L58) | 决策层接口；实现是 `DecisionLogic` |
| `DecisionLogic` | [decision_logic.h:31](../../../webrtc/modules/audio_coding/neteq/decision_logic.h#L31) | 真正的决策树：`GetDecision` 输出 `Operation` |
| `DelayManager` | [delay_manager.h:26](../../../webrtc/modules/audio_coding/neteq/delay_manager.h#L26) | 目标延迟（target level）计算，内含两个优化器 |
| `UnderrunOptimizer` | [underrun_optimizer.cc:27](../../../webrtc/modules/audio_coding/neteq/underrun_optimizer.cc#L27) | 到达延迟直方图 → 分位数 → 目标延迟 |
| `ReorderOptimizer` | [reorder_optimizer.cc:28](../../../webrtc/modules/audio_coding/neteq/reorder_optimizer.cc#L28) | 乱序直方图 → 代价函数 → 额外延迟 |
| `BufferLevelFilter` | [buffer_level_filter.h:19](../../../webrtc/modules/audio_coding/neteq/buffer_level_filter.h#L19) | 64 行的一阶 IIR，把「瞬时 buffer 水位」平滑成「决策用的水位」 |
| `PacketArrivalHistory` | [packet_arrival_history.cc:25](../../../webrtc/modules/audio_coding/neteq/packet_arrival_history.cc#L25) | 以 GetAudio tick 为单位记录到达时刻，天然吸收时钟漂移 |
| `PacketBuffer` | [packet_buffer.cc:133](../../../webrtc/modules/audio_coding/neteq/packet_buffer.cc#L133) | 按 RTP timestamp 有序 + 按 `Priority` 去重/淘汰 |
| `SyncBuffer` | [sync_buffer.h:89](../../../webrtc/modules/audio_coding/neteq/sync_buffer.h#L89) | 解码后音频的滑动窗口；**保留 `overlap_length` 前瞻**供 Expand/Merge 用 |
| `Accelerate` / `PreemptiveExpand` | [accelerate.cc:23](../../../webrtc/modules/audio_coding/neteq/accelerate.cc#L23) / [preemptive_expand.cc:23](../../../webrtc/modules/audio_coding/neteq/preemptive_expand.cc#L23) | 时间压缩 / 时间拉伸，共用 `TimeStretch` 的基音搜索 |
| `Expand` | [expand.cc:77](../../../webrtc/modules/audio_coding/neteq/expand.cc#L77) | NetEq 自己的 PLC：基音周期重复 + LPC 噪声 + 渐隐 |
| `Merge` | [merge.cc:53](../../../webrtc/modules/audio_coding/neteq/merge.cc#L53) | 把 PLC 尾巴与真实解码数据**重叠相加**，消除切换爆音 |
| `RedPayloadSplitter` | [red_payload_splitter.cc:35](../../../webrtc/modules/audio_coding/neteq/red_payload_splitter.cc#L35) | 把 RED 包拆成多个 `Packet` 并赋 `red_level` |
| `AudioMixerImpl` / `FrameCombiner` | [audio_mixer_impl.cc:89](../../../webrtc/modules/audio_mixer/audio_mixer_impl.cc#L89) / [frame_combiner.cc:136](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L136) | 多路 → 一路：求和 + limiter 软限幅 |
| `Syncable` | [syncable.h:26](../../../webrtc/call/syncable.h#L26) | 音视频同步的抽象：`GetInfo` / `SetMinimumPlayoutDelay` |
| `RemoteNtpTimeEstimator` | [remote_ntp_time_estimator.cc:53](../../../webrtc/modules/rtp_rtcp/source/remote_ntp_time_estimator.cc#L53) | RTCP SR 的 (NTP, RTP) 对 → RTP 时刻的本地 NTP |

---

## 逐步走查

### A. 发送链路

**步骤 1 —— ADM 以 10 ms 为单位交付采集数据（audio device 线程）**

`AudioDeviceBuffer::DeliverRecordedData` 把 `rec_buffer_` 整块交给 transport（[audio_device_buffer.cc:318-330](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L318-L330)）。**关键约定**：`RecordedDataIsAvailable` 里有一条硬断言 `RTC_DCHECK_EQ(number_of_frames * 100, sample_rate)`（[audio_transport_impl.cc:137](../../../webrtc/audio/audio_transport_impl.cc#L137)）——**音频帧永远是 10 ms**。这是整条链路的时间基。

注意 `AudioSourceInterface` 本身**不参与**这条数据通路：`LocalAudioSource::AddSink` 是空实现（[local_audio_source.h:35](../../../webrtc/pc/local_audio_source.h#L35)），接口定义见 [media_stream_interface.h:259](../../../webrtc/api/media_stream_interface.h#L259)。它只是 `AudioOptions` 的容器 + 给上层 API 用的句柄；真正把音轨接进引擎的是 `AudioState::AddSendingStream`。

**步骤 2 —— AudioTransportImpl：重新采样 + APM 前处理（audio device 线程）**

`RecordedDataIsAvailable` 先 `voe::RemixAndResample` 再 `ProcessCaptureFrame`（[audio_transport_impl.cc:118-175](../../../webrtc/audio/audio_transport_impl.cc#L118-L175)），后者内部就是 APM 的调用点：

```cpp
// audio_transport_impl.cc:64-67
if (audio_processing) {
  audio_processing->set_stream_delay_ms(delay_ms);
  audio_processing->set_stream_key_pressed(key_pressed);
  int error = ProcessAudioFrame(audio_processing, audio_frame);
```

锚点：[audio_transport_impl.cc:58-75](../../../webrtc/audio/audio_transport_impl.cc#L58-L75)。

> **这是第 10 篇（APM）的边界**：APM 的**采集侧**（AEC/NS/AGC1/VAD）在 `AudioTransportImpl` 里被调，位置在「重采样之后、分发到各 send stream 之前」。`ChannelSend` / ACM 里**没有任何 APM 调用**。APM 的**渲染侧**在 `NeedMorePlayData` 里（见步骤 11）。

若配置了 `async_audio_processing_`，帧会先被扔进异步队列，处理完再回调 `SendProcessedData`（[audio_transport_impl.cc:169-172](../../../webrtc/audio/audio_transport_impl.cc#L169-L172)、[audio_transport_impl.cc:105-108](../../../webrtc/audio/audio_transport_impl.cc#L105-L108)）。**这会额外引入一个 10 ms 量级的排队延迟**，APM 内部会补偿，链路层不做补偿。

**步骤 3 —— 分发给所有 send stream（audio device 线程）**

`SendProcessedData` 对 N-1 路做深拷贝，最后一路直接 move（[audio_transport_impl.cc:185-192](../../../webrtc/audio/audio_transport_impl.cc#L185-L192)）。`audio_senders_` 由 `AudioState::UpdateAudioTransportWithSendingStreams` 在 **worker 线程**重建（[audio_state.cc:171-183](../../../webrtc/audio/audio_state.cc#L171-L183)），并用 `capture_lock_` 保护（[audio_transport_impl.cc:265-272](../../../webrtc/audio/audio_transport_impl.cc#L265-L272)）。`AudioSendStream::Start` 在 **network 线程**调 `AddSendingStream`（[audio_send_stream.cc:393](../../../webrtc/audio/audio_send_stream.cc#L393)），而 `AudioState` 的方法全部带 `RTC_DCHECK_RUN_ON(&worker_thread_checker_)`（[audio_state.cc:137](../../../webrtc/audio/audio_state.cc#L137)）——所以 `Start()` 是被 marshal 到 worker 线程执行的。

**步骤 4 —— AudioSendStream：算电平后立刻下传（audio device 线程）**

`SendAudioData` 只做两件事：`audio_level_.ComputeLevel(...)` 和 `channel_send_->ProcessAndEncodeAudio(...)`（[audio_send_stream.cc:409-428](../../../webrtc/audio/audio_send_stream.cc#L409-L428)）。这里用 `RTC_CHECK_RUNS_SERIALIZED`（而非 `DCHECK_RUN_ON`），因为多个 AudioSendStream 共享同一个采集线程，只需要「不并发」而不需要「特定线程」。

**步骤 5 —— ChannelSend：打时间戳 + 跨队列到编码线程**

这是**线程模型的第一个断点**：

```cpp
// channel_send.cc:912-945
RTC_DCHECK_RUNS_SERIALIZED(&audio_thread_race_checker_);
...
audio_frame->timestamp_ = timestamp_;
timestamp_ += audio_frame->samples_per_channel_;
...
encoder_queue_->PostTask([this, post_task_time, audio_frame = std::move(audio_frame)]() mutable {
  RTC_DCHECK_RUN_ON(&encoder_queue_checker_);
```

锚点：[channel_send.cc:908-989](../../../webrtc/audio/channel_send.cc#L908-L989)。编码队列在构造时创建，名为 `"AudioEncoderQueue"`、优先级 `kAudio`（[channel_send.cc:577-580](../../../webrtc/audio/channel_send.cc#L577-L580)），`encoder_queue_checker_` 绑定到它（[channel_send.cc:361](../../../webrtc/audio/channel_send.cc#L361)）。

时间戳的连续性靠 `timestamp_` 累加 `samples_per_channel_`（每帧 +480 @48k）。发送中断后恢复时，用 `absolute_capture_timestamp_ms` 的差值补齐 gap（[channel_send.cc:920-940](../../../webrtc/audio/channel_send.cc#L920-L940)）。

> **坑**：`ProcessAndEncodeAudio` **每次调用都新建一个 task**。正常 10 ms 一帧，队列里通常只有 0~1 个任务。若采集线程抖动导致积压，`WebRTC.Audio.EncodingTaskQueueLatencyMs` 直方图会上升（[channel_send.cc:955](../../../webrtc/audio/channel_send.cc#L955)）——但**没有丢帧机制**，只会线性增加端到端延迟。

**步骤 6 —— ACM：Add10MsData → Encode（编码线程，持 `acm_mutex_`）**

```cpp
// audio_coding_module.cc:350-358
int AudioCodingModuleImpl::Add10MsData(const AudioFrame& audio_frame) {
  MutexLock lock(&acm_mutex_);
  int r = Add10MsDataInternal(audio_frame, &input_data_);
  return r < 0 ? r
               : Encode(input_data_, audio_frame.absolute_capture_timestamp_ms());
}
```

`Add10MsDataInternal` 是**同步校验**：帧长必须 = `sample_rate_hz_ / 100`，通道数必须是 {1,2,4,6,8}（[audio_coding_module.cc:360-392](../../../webrtc/modules/audio_coding/acm2/audio_coding_module.cc#L360-L392)）——这就是「10 ms 帧」在 ACM 层的强制表达。`Encode` 把内部采样率时间戳换算成 codec 的 RTP 时钟域（[audio_coding_module.cc:243-255](../../../webrtc/modules/audio_coding/acm2/audio_coding_module.cc#L243-L255)），再调 `encoder_stack_->Encode`（[audio_coding_module.cc:263](../../../webrtc/modules/audio_coding/acm2/audio_coding_module.cc#L263)）。**编码器可能是三层包装**：`AudioEncoderCopyRed( AudioEncoderCng( Opus ) )`，见 [audio_send_stream.cc:636-660](../../../webrtc/audio/audio_send_stream.cc#L636-L660)。

**步骤 7 —— 编码完成即回调，跨回 network 线程**

`Encode` 在 `callback_mutex_` 下调 `packetization_callback_->SendData(...)`（[audio_coding_module.cc:301-311](../../../webrtc/modules/audio_coding/acm2/audio_coding_module.cc#L301-L311)）。这个 callback 就是 `ChannelSend` 自己（构造时注册：[channel_send.cc:607](../../../webrtc/audio/channel_send.cc#L607)；类继承 `AudioPacketizationCallback`：[channel_send.cc:158-161](../../../webrtc/audio/channel_send.cc#L158-L161)）。所以 `SendData` 在**编码线程**执行，它带 `RTC_DCHECK_RUN_ON(&encoder_queue_checker_)`（[channel_send.cc:424](../../../webrtc/audio/channel_send.cc#L424)），随后再 `network_thread_->PostTask` 一跳（[channel_send.cc:451-459](../../../webrtc/audio/channel_send.cc#L451-L459)）——**第二个线程断点**。

**步骤 8 —— SendRtpAudio：E2EE + 交给 RTP 模块（network 线程）**

`SendRtpAudio` 先做 SFrame / FrameEncryptor 加密（[channel_send.cc:463-519](../../../webrtc/audio/channel_send.cc#L463-L519)），再 `OnSendingRtpFrame` + 组装 `RTPSenderAudio::RtpAudioFrame`（[channel_send.cc:536-542](../../../webrtc/audio/channel_send.cc#L536-L542)）。真正的封包在 [rtp_sender_audio.cc:131](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_audio.cc#L131)，marker bit 规则（语音突发首包置位、CNG 不置位）在 [rtp_sender_audio.cc:88-120](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_audio.cc#L88-L120)。

### B. 接收链路

**步骤 9 —— 收包入 NetEq（network 线程）**

`ChannelReceive::OnRtpPacket` 带 `RTC_DCHECK_RUN_ON(network_thread_)`（[channel_receive.cc:707-708](../../../webrtc/audio/channel_receive.cc#L707-L708)），先喂 NACK 追踪器（[channel_receive.cc:726-735](../../../webrtc/audio/channel_receive.cc#L726-L735)），再 `ReceivePacket` 做**解密**（[channel_receive.cc:755-795](../../../webrtc/audio/channel_receive.cc#L755-L795)），最后：

```cpp
// channel_receive.cc:386-393
MutexLock lock(&neteq_mutex_);
if (neteq_->InsertPacket(header, payload,
                         RtpPacketInfo(header, receive_time)) != NetEq::kOK) {
```

> **H8 的答案就在这里**：SFrame/FrameDecryptor 的 `Decrypt` 发生在 `ReceivePacket` 里（[channel_receive.cc:768-790](../../../webrtc/audio/channel_receive.cc#L768-L790)），**早于** `neteq_->InsertPacket`。所以 NetEq 看到的永远是**明文 Ogg/Opus/RED 载荷**——NetEq 需要解析 RED 头、Opus TOC、FEC 位，加密数据无法解析。解密失败会被当作「静音帧」（`SetSize(0)`），仍然插入 NetEq，于是 NetEq 走 kExpand PLC，**听感上是丢包而不是错误**。

**步骤 10 —— NetEq::InsertPacket：RED 拆分 / 时间戳归一 / 更新延迟估计**

`InsertPacket` 全程**没有** `RTC_DCHECK_RUN_ON`——`neteq_impl.cc` 里一个 `SequenceChecker` 都没有（已 grep 确认）。NetEq 的线程安全完全由**调用方**的 `neteq_mutex_` 提供（[channel_receive.cc:287-288](../../../webrtc/audio/channel_receive.cc#L287-L288)）。

顺序（[neteq_impl.cc:183-435](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L183-L435)）：

1. **RED 判定 → 拆分**（[neteq_impl.cc:241-251](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L241-L251)）：`IsRed(payloadType)` 时用 `RedPayloadSplitter::SplitRed` 把一个 RTP 包拆成多个 `Packet`，并给每个赋 `red_level`（[red_payload_splitter.cc:132-133](../../../webrtc/modules/audio_coding/neteq/red_payload_splitter.cc#L132-L133)）。`CheckRedPayloads` 随后丢掉「不同类型」的冗余（[red_payload_splitter.cc:153-180](../../../webrtc/modules/audio_coding/neteq/red_payload_splitter.cc#L153-L180)）。
2. **时间戳归一**：非 RED 在拆分前做（[neteq_impl.cc:215-218](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L215-L218)），RED 必须在拆分后做（[neteq_impl.cc:263-266](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L263-L266)）——因为要按子包各自的 timestamp 缩放。
3. **Codec 内部分帧**：`ParsePayload` 把一包切成多个子帧（Opus 可以 60/120 ms 一包），主帧继承 `packet_info`（[neteq_impl.cc:324-345](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L324-L345)）。
4. **入 PacketBuffer**（[neteq_impl.cc:366-385](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L366-L385)），可能返回 `kFlushed` / `kPartialFlush`。
5. **喂到达历史**（[neteq_impl.cc:388-392](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L388-L392)）：`controller_->PacketArrived(fs_hz_, should_update_stats, info)`，返回的 `relative_delay` 记入 `stats_->RelativePacketArrivalDelay`。`DecisionLogic::PacketArrived` 里做真正的估计（[decision_logic.cc:170-195](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L170-L195)）：插 `PacketArrivalHistory`、算 `arrival_delay_ms`、判 `reordered`，然后 `delay_manager_->Update(...)`。

**步骤 11 —— GetAudio 的 10 ms 拉取（audio 线程 / 混音器线程）**

`ChannelReceive::GetAudioFrameWithInfo` 是 `AudioMixer::Source` 的实现，用 `RTC_DCHECK_RUNS_SERIALIZED(&audio_thread_race_checker_)`（[channel_receive.cc:418-423](../../../webrtc/audio/channel_receive.cc#L418-L423)），核心是在 `neteq_mutex_` 下调 `neteq_->GetAudio(audio_frame)`（[channel_receive.cc:435-454](../../../webrtc/audio/channel_receive.cc#L435-L454)）。

随后：`DecodedByNetEq` 统计（[channel_receive.cc:459-462](../../../webrtc/audio/channel_receive.cc#L459-L462)）→ `MaybeResample`（[channel_receive.cc:464](../../../webrtc/audio/channel_receive.cc#L464)）→ NTP 回填（[channel_receive.cc:504-523](../../../webrtc/audio/channel_receive.cc#L504-L523)）→ 可选 `AudioSinkInterface::OnData`（[channel_receive.cc:531-539](../../../webrtc/audio/channel_receive.cc#L531-L539)）→ 音量缩放 → `kNormal/kMuted`。

**步骤 12 —— NetEq::GetAudio 的内部结构**

`GetAudio` 只是薄壳：调 `GetAudioInternal`、记 `stats_->IncreaseCounter`、把 `last_mode_` 翻译成 `AudioFrame::speech_type_`（[neteq_impl.cc:437-464](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L437-L464)）。真正的骨架在 `GetAudioInternal`（[neteq_impl.cc:668-902](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L668-L902)）：

```cpp
// neteq_impl.cc:675 → 700 → 711
tick_timer_->Increment();
...
int return_value = GetDecision(&operation, &packet_list, &dtmf_event, &play_dtmf, action_override);
...
int decode_return_value = Decode(&packet_list, &operation, &length, &speech_type);
```

`tick_timer_->Increment()` 是**全局节拍**：所有「多少个 tick」的度量（到达延迟、CNG 超时、时间伸缩冷却）都以它为单位，而一个 tick 恰好是**一次 GetAudio = 10 ms**。这让 NetEq 天然免疫收发两端的晶振漂移——它比较的是「包到达时我拉了几次」而不是墙上时钟。

之后按 `operation` 分派到 7 个 `DoXxx`（[neteq_impl.cc:731-788](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L731-L788)），结果写入 `algorithm_buffer_`，再 `sync_buffer_->PushBack`（[neteq_impl.cc:807](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L807)），最后由 `GetNextAudioInterleaved` 取出正好 10 ms（[neteq_impl.cc:812-814](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L812-L814)、[sync_buffer.h:89](../../../webrtc/modules/audio_coding/neteq/sync_buffer.h#L89)）。

**步骤 13 —— 决策：DecisionLogic::GetDecision（五路分支）**

[decision_logic.cc:109-156](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L109-L156) 是决策主干：

```cpp
if (status.next_packet && status.next_packet->is_cng) return CngOperation(status);   // :129
if (!status.next_packet) return NoPacket(status);                                    // :134
if (PostponeDecode(status)) return NoPacket(status);                                 // :138
if (status.target_timestamp == status.next_packet->timestamp)
  return ExpectedPacketAvailable(status);                                            // :145
if (!PacketBuffer::IsObsoleteTimestamp(...)) return FuturePacketAvailable(status);   // :148
return NetEq::Operation::kUndefined;                                                 // :155
```

- **`ExpectedPacketAvailable`**（[:264-286](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L264-L286)）：包到了。看 `playout_delay_ms` 与 `[TargetLevelMs, TargetLevelMs + MaxDelay + 20ms]` 的关系决定 accelerate / preemptive_expand / normal。`>= high_limit * 4` 走 `kFastAccelerate`。
- **`FuturePacketAvailable`**（[:288-320](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L288-L320)）：下个包在「未来」——说明中间丢了。若上次是 `kExpand` → **`kMerge`**（把 PLC 接到真数据上）；若上次已是 CNG/CodecPlc → `kNormal`；否则继续 `kExpand`。
- **`NoPacket`**（[:247-262](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L247-L262)）：完全没包 → `kExpand`（或 DTMF，或延续 CNG）。CNG 有 1000 ms 超时（[decision_logic.cc:39](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L39)、[:253](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L253)）。
- **`CngOperation`**（[:215-245](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L215-L245)）：纯 CNG 包，可能 `noise_fast_forward_` 快进。

> **重要**：`GetDecision` 返回的 `Operation` 会被 NetEq 在 [neteq_impl.cc:1020-1026](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1020-L1026) **二次修正**——如果 `sync_buffer_` 里已经有 ≥10 ms 待播数据，且决策不是 merge/accelerate/preemptive，就强制改回 `kNormal`。所以「DecisionLogic 说不缺数据要加速」和「NetEq 真的加速了」是两件事。

另外 DTX 包会被降级（[neteq_impl.cc:1005-1011](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1005-L1011)）：DTX 期间 buffer level 不更新，伸缩决策基于过期信息，所以禁止伸缩。

**步骤 14 —— 五种输出模式到底在做什么**

| Operation | `DoXxx` | 听感 | 触发条件 |
| --- | --- | --- | --- |
| `kNormal` | [DoNormal:1391](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1391) | 原音 | 包按时到达，水位在 [target, target+window] 内 |
| `kExpand` | [DoExpand:1488](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1488) | 机械感、逐渐发闷（渐隐到背景噪声） | 无包可解 / 包在太远的未来 |
| `kMerge` | [DoMerge:1414](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1414) | PLC 尾巴被真数据「接上」，轻微拖音 | PLC 之后第一个包到达 |
| `kAccelerate` | [DoAccelerate:1526](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1526) | 语速略快、音调不变 | buffer 水位**高于**目标 |
| `kPreemptiveExpand` | [DoPreemptiveExpand:1599](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1599) | 语速略慢、音调不变 | buffer 水位**低于**目标（预防性，不是等饿了再补） |

**加速/拉伸的物理本质**是「基音周期级的重叠相加」（PSOLA 风格）。`Accelerate` 和 `PreemptiveExpand` 都先走 `TimeStretch::Process`（[time_stretch.cc:30](../../../webrtc/modules/audio_coding/neteq/time_stretch.cc#L30)）：降采样到 4 kHz → 自相关 → `PeakDetection` 找基音周期（[time_stretch.cc:66-85](../../../webrtc/modules/audio_coding/neteq/time_stretch.cc#L66-L85)）→ 归一化互相关得到 `best_correlation` → 由子类裁决：

- `Accelerate` 要求 `best_correlation > kCorrelationThreshold` 或非语音才动手（[accelerate.cc:49-99](../../../webrtc/modules/audio_coding/neteq/accelerate.cc#L49-L99)）；`fast_mode` 下阈值降到 8192（0.5 in Q14）并把 `peak_index` 取整到 15 ms 的整数倍（[accelerate.cc:59-72](../../../webrtc/modules/audio_coding/neteq/accelerate.cc#L59-L72)）。
- `PreemptiveExpand` 额外要求「新数据 ≥ 15 ms」（[preemptive_expand.cc:60-106](../../../webrtc/modules/audio_coding/neteq/preemptive_expand.cc#L60-L106)）。

两者都**必须拿到 30 ms 数据**才能工作：`DoAccelerate` 若解码结果不足 30 ms，会从 `sync_buffer_` **借**（`ReadInterleavedFromEnd`），处理完再 `ReplaceAtIndex` **还回去**（[neteq_impl.cc:1531-1545](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1531-L1545)、[:1568-1586](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1568-L1586)）。这是 NetEq 最反直觉的写法之一。

**步骤 15 —— Expand：NetEq 自己的 PLC**

[expand.cc:77-330](../../../webrtc/modules/audio_coding/neteq/expand.cc#L77-L330) 生成的信号 = **变调后的历史片段 + LPC 随机噪声**，三者加权：

1. **首次** Expand 调 `AnalyzeSignal` 估计基音周期与 LPC 系数（[expand.cc:91-95](../../../webrtc/modules/audio_coding/neteq/expand.cc#L91-L95)），后续只复用 + 生成随机向量。
2. 从 `expand_lags_` 轮流取 lag（`UpdateLagIndex`，[expand.cc:106](../../../webrtc/modules/audio_coding/neteq/expand.cc#L106)），避免长时间同一周期造成「嗡嗡」。
3. **渐隐**：`consecutive_expands_ == 3` 时把 mute_slope 提到 1049/fs_mult，`== 7` 时提到 2097/fs_mult（[expand.cc:265-276](../../../webrtc/modules/audio_coding/neteq/expand.cc#L265-L276)）；`> 3` 且 gain 不再下降时直接把 `mute_factor` 置 0（[expand.cc:294-300](../../../webrtc/modules/audio_coding/neteq/expand.cc#L294-L300)）。
4. **接背景噪声**：`background_noise_->GenerateBackgroundNoise(...)` 叠加（[expand.cc:304-307](../../../webrtc/modules/audio_coding/neteq/expand.cc#L304-L307)）。`TooManyExpands()`（连续 ≥ `kMaxConsecutiveExpands` = 200 次，[expand.h:78](../../../webrtc/modules/audio_coding/neteq/expand.h#L78)、[expand.cc:376](../../../webrtc/modules/audio_coding/neteq/expand.cc#L376)）会让背景噪声接管，输出变成「纯舒适噪声」。
5. `overlap_length_` = 5 ms（[expand.cc:51](../../../webrtc/modules/audio_coding/neteq/expand.cc#L51)）——这是 Expand/Merge 与 SyncBuffer 之间的交接长度。

**Codec 自带 PLC 优先**：`DoExpand` 之前先试 `DoCodecPlc()`（[neteq_impl.cc:743-747](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L743-L747)），它调 `decoder->GeneratePlc(...)`（[neteq_impl.cc:1456](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1456)）。Opus 的实现受 field trial `WebRTC-Audio-OpusGeneratePlc` 控制（[audio_decoder_opus.cc:34](../../../webrtc/modules/audio_coding/codecs/opus/audio_decoder_opus.cc#L34)、[:134-150](../../../webrtc/modules/audio_coding/codecs/opus/audio_decoder_opus.cc#L134-L150)）——**未开启时 `GeneratePlc` 直接 return，`concealment_audio_` 为空，回退到 NetEq 的 Expand**。这正是 `Mode::kCodecPlc` 与 `Mode::kExpand` 两个模式并存的原因。

**步骤 16 —— Merge：把 PLC 尾巴缝回真数据**

[Merge::Process:53-170](../../../webrtc/modules/audio_coding/neteq/merge.cc#L53-L170)：先在 `GetExpandedSignal` 里用 `expand_->Process` 多生成一段（[merge.cc:171-215](../../../webrtc/modules/audio_coding/neteq/merge.cc#L171-L215)），再对**解码后的真数据**做同样的自相关搜索，找到与 PLC 段最匹配的相位，然后**线性交叉淡化**：

```cpp
// merge.cc:115-131
int16_t mute_factor = std::max(expand_->MuteFactor(channel), new_mute_factor);
...
mute_factor = static_cast<int16_t>(DspHelper::RampSignal(
    input_channel.get(), interpolation_length, mute_factor, increment));
DspHelper::UnmuteSignal(&input_channel[interpolation_length], ...);
```

`mute_factor` 取 `max(PLC 的当前 mute, 新数据的 mute)` —— 保证「PLC 已经淡到多低，接续就从多低开始恢复」，不会突然变响。这就是 Merge 听感上「轻微拖音但不爆音」的原因。

### C. 必须回答：抖动 200 ms / 丢包 5% / 乱序 3% 下的完整决策链

设当前 `TargetLevelMs() == 160`（200 ms 抖动 + 3% 乱序会让 `UnderrunOptimizer` 的 95 分位落到 140~180 ms 桶）。

**第 0 步（稳态）** —— `BufferLevelFilter` 收敛到 ~160 ms，`DecisionLogic::ExpectedPacketAvailable` 算出 `playout_delay_ms ≈ 160`，落在 `[low=160, high=160+maxDelay+20]` 内 → `kNormal`。
文件：[decision_logic.cc:264-286](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L264-L286)。

**第 1 步（丢包发生）** —— 某包永久丢失（5% 丢包率下平均每 20 个包一次）。下一个到达的包 timestamp 跳过了缺失区间，于是 `status.target_timestamp != next_packet->timestamp`，且该包不是 obsolete → 走 `FuturePacketAvailable`。此时 `last_mode_ == kNormal`，switch 落到 default → **`kExpand`**。
文件：[decision_logic.cc:148-151](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L148-L151)、[decision_logic.cc:309-319](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L309-L319)。

**第 2 步（PLC 持续）** —— 只要缺的包还没到，`NoPacket` 或 `FuturePacketAvailable` 会持续返回 `kExpand`（或 `kCodecPlc`，若 Opus 开了 `WebRTC-Audio-OpusGeneratePlc`）。每次 `DoExpand` 产出 10 ms，`consecutive_expands_` 递增；第 4 次起开始加速渐隐（[expand.cc:265-276](../../../webrtc/modules/audio_coding/neteq/expand.cc#L265-L276)）。`stats_->ExpandedVoiceSamples/ExpandedNoiseSamples` 记账（[neteq_impl.cc:1497-1503](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1497-L1503)）。
**这段时间内 `sync_buffer_` 里的真数据在净减少** —— 但注意：Expand 期间 `FilterBufferLevel` **不被调用**（[decision_logic.cc:115-117](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L115-L117)：`if (!IsCng && !IsExpand) FilterBufferLevel(...)`）。也就是说 **NetEq 在 PLC 期间故意冻结水位观测**，否则一次 200 ms 的抖动会导致水位读数暴跌、触发过激的追赶。

**第 3 步（包到了，接缝）** —— 缺失包的**下一个**包终于到达。在 5% 丢包下最常见的「救兵」是 **RED 冗余副本**（同一 RTP 时刻的旧载荷落在正确 timestamp 上，见 D 节），而不是 NACK 重传——音频默认不开 NACK。`FuturePacketAvailable` 看到 `last_mode_ == kExpand` → 返回 **`kMerge`**。`DoMerge` 用 `Merge::Process` 做重叠相加。
文件：[decision_logic.cc:310-311](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L310-L311)、[neteq_impl.cc:1414-1444](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1414-L1444)。

**第 4 步（发现追不上）** —— 一次 200 ms 抖动可能造成连续 20 个 `kExpand`。恢复供包后，`sync_buffer_` 水位因为「Expand 期间一直输出但没输入」而**欠账**；同时 `packet_buffer_` 里积压了 200 ms 的包。此刻 `ExpectedPacketAvailable` 重新开始工作：

```cpp
// decision_logic.cc:268-283
const int playout_delay_ms = GetPlayoutDelayMs(status);
const int64_t low_limit = TargetLevelMs();
const int64_t high_limit = low_limit + packet_arrival_history_->GetMaxDelayMs()
                           + kDelayAdjustmentGranularityMs;
if (playout_delay_ms >= high_limit * 4) return NetEq::Operation::kFastAccelerate;
if (TimescaleAllowed()) {
  if (playout_delay_ms >= high_limit) return NetEq::Operation::kAccelerate;
  if (playout_delay_ms < low_limit) return NetEq::Operation::kPreemptiveExpand;
}
```

`GetPlayoutDelayMs` 用 **`packet_arrival_history_`**（[decision_logic.cc:361-366](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L361-L366)），即以「这个 RTP 时刻的音频本应何时播」与「它何时到」的差 —— 这就是「延迟」的真实定义，而不是 packet buffer 里的字节数。

**第 5 步（真正加速）** —— `kAccelerate` 进入 `GetDecision` 的 switch（[neteq_impl.cc:1098-1125](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1098-L1125)）。三条规则：
- `samples_left >= 30 ms` → 不用解码，直接 `set_sample_memory(samples_left); set_prev_time_scale(true); return 0;`（**本 tick 不解码**）；
- `samples_left ∈ [10,30) ms` 且 `decoder_frame_length_ >= 30 ms` → 放弃加速，改 `kNormal`；
- `samples_left < 20 ms` 且 `decoder_frame_length_ < 30 ms` → 解 20 ms 攒够料，本 tick 先 `kNormal`。

然后 `DoAccelerate` 用 `accelerate_->Process(...)` 从每 30 ms 里**删掉一个基音周期**（约 5~15 ms），`samples_removed` 记入 `stats_->AcceleratedSamples`（[neteq_impl.cc:1547-1551](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1547-L1551)）。

**第 6 步（频率限制）** —— 加速不能连发。`TimescaleAllowed()` 要求 `timescale_countdown_` 已走完，冷却期 `kMinTimescaleInterval = 5` 个 tick（[decision_logic.h:113](../../../webrtc/modules/audio_coding/neteq/decision_logic.h#L113)、[:138-140](../../../webrtc/modules/audio_coding/neteq/decision_logic.h#L138-L140)），即**每秒最多伸缩约 100 ms**（注释原文：`maximum time-stretch rate to about 100 ms/s`）。`prev_time_scale_` 会在每次伸缩后重置倒计时（[decision_logic.cc:111-114](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L111-L114)）。
> 这就是为什么**抖动能被吸收、但不会瞬间追平**：追上 200 ms 的欠账至少需要 ~2 秒。这是刻意的质量取舍——快速追赶会造成明显音调失真。

**第 7 步（水位记账）** —— 伸缩掉的样本必须从水位里扣除，否则「加速」会让滤波器以为水位没降：

```cpp
// buffer_level_filter.cc:37-44
const int64_t filtered_current_level =
    (level_factor_ * int64_t{filtered_current_level_} >> 8) +
    (256 - level_factor_) * dchecked_cast<int64_t>(buffer_size_samples);
filtered_current_level_ = saturated_cast<int>(std::max<int64_t>(
    0, filtered_current_level - int64_t{time_stretched_samples} * (1 << 8)));
```

`time_stretched_samples` 由 `FilterBufferLevel` 从 `time_stretched_cn_samples_` 与 `sample_memory_` 汇总（[decision_logic.cc:197-213](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L197-L213)）。**注意减法在滤波器之外**——时间伸缩的效果是**直通**的，不经过 IIR 平滑。

**第 8 步（水位偏低 → 预防性拉伸）** —— 追上之后如果滤波水位短暂低于 `low_limit`，`ExpectedPacketAvailable` 返回 `kPreemptiveExpand`，`DoPreemptiveExpand` 每 30 ms **插入**一个基音周期（[neteq_impl.cc:1599-1663](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1599-L1663)）。这是**预防**：不等饿了再补，而是提前把水位抬回目标。

**整条链的文件索引**：
`ChannelReceive::OnRtpPacket` → [channel_receive.cc:707](../../../webrtc/audio/channel_receive.cc#L707) ·
`NetEqImpl::InsertPacket` → [neteq_impl.cc:183](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L183) ·
`DecisionLogic::PacketArrived` → [decision_logic.cc:170](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L170) ·
`DelayManager::Update` → [delay_manager.cc:76](../../../webrtc/modules/audio_coding/neteq/delay_manager.cc#L76) ·
`NetEqImpl::GetAudio` → [neteq_impl.cc:437](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L437) ·
`DecisionLogic::GetDecision` → [decision_logic.cc:109](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L109) ·
`DoExpand` → [neteq_impl.cc:1488](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1488) ·
`DoMerge` → [neteq_impl.cc:1414](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1414) ·
`DoAccelerate` → [neteq_impl.cc:1526](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1526) ·
`DoPreemptiveExpand` → [neteq_impl.cc:1599](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1599) ·
`BufferLevelFilter::Update` → [buffer_level_filter.cc:30](../../../webrtc/modules/audio_coding/neteq/buffer_level_filter.cc#L30)。

**所以「NetEq 为什么能在丢包时还连续输出音频」的答案是三层叠加**：
1. **结构上**它永不返回「没有数据」——`GetAudio` 的 7 个分支里总有至少一个能填满 10 ms（`sync_buffer_` 里始终保留 `overlap_length` 前瞻，[neteq_impl.cc:823-832](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L823-L832)）；
2. **内容上** `Expand` 用「基音重复 + LPC 噪声 + 渐隐 + 背景噪声」合成出统计上连续的信号，长时间后自然退化为舒适噪声（`TooManyExpands`，[expand.cc:376](../../../webrtc/modules/audio_coding/neteq/expand.cc#L376)），避免合成音变成刺耳蜂鸣；
3. **时间基准上** `tick_timer_` 以「GetAudio 调用次数」计量，而不是墙上时钟，因此丢包/抖动不会污染「已经播了多久」的判断，时间轴永远连续。

### D. 编解码、RED 与 CNG

**Opus in-band FEC（LBRR）**：编码侧由 SDP fmtp `useinbandfec=1` 开启（默认参数表就在 [audio_encoder_opus.cc:228](../../../webrtc/modules/audio_coding/codecs/opus/audio_encoder_opus.cc#L228)，解析在 [:256](../../../webrtc/modules/audio_coding/codecs/opus/audio_encoder_opus.cc#L256)，运行时 `SetFec` 见 [:437-443](../../../webrtc/modules/audio_coding/codecs/opus/audio_encoder_opus.cc#L437-L443)），底层是 `OPUS_SET_INBAND_FEC(1)`（[opus_interface.cc:276-282](../../../webrtc/modules/audio_coding/codecs/opus/opus_interface.cc#L276-L282)）。**FEC 强度由丢包率驱动**：`SetProjectedPacketLossRate` → `WebRtcOpus_SetPacketLossRate`（[audio_encoder_opus.cc:706-712](../../../webrtc/modules/audio_coding/codecs/opus/audio_encoder_opus.cc#L706-L712)），而丢包率来自 REMB/RTCP 反馈 — **所以 FEC 是闭环的，不是静态配置**。

解码侧：`OpusFrame` 的 `is_primary_payload_` 决定走 `Decode` 还是 `DecodeRedundant`（[audio_coder_opus_common.h:63-82](../../../webrtc/modules/audio_coding/codecs/opus/audio_coder_opus_common.h#L63-L82)）。`DecodeRedundantInternal` 里先 `PacketHasFec` 判断——**如果是纯 RED 载荷（无 FEC 位）就退化为普通解码**（[audio_decoder_opus.cc:81-100](../../../webrtc/modules/audio_coding/codecs/opus/audio_decoder_opus.cc#L81-L100)），是 FEC 才走 `WebRtcOpus_DecodeFec`（[opus_interface.cc:596-618](../../../webrtc/modules/audio_coding/codecs/opus/opus_interface.cc#L596-L618)）。

**RED（RFC 2198）**：发送端包装在 [audio_send_stream.cc:649-660](../../../webrtc/audio/audio_send_stream.cc#L649-L660)，前提是 `spec.red_payload_type` 有值（即 SDP 协商了 red）。`AudioEncoderCopyRed::EncodeImpl` 把**之前**的编码结果作为冗余塞进当前包（[audio_encoder_copy_red.cc:107-190](../../../webrtc/modules/audio_coding/codecs/red/audio_encoder_copy_red.cc#L107-L190)），受两个硬约束：
- 单包 ≤ 1200 字节（`kAudioMaxRtpPacketLen`），主载荷 ≥ 1024 字节时**放弃冗余**（[audio_encoder_copy_red.cc:120-126](../../../webrtc/modules/audio_coding/codecs/red/audio_encoder_copy_red.cc#L120-L126)）；
- 时间戳差 ≤ 14 bit（`kRedMaxTimestampDelta`，[audio_encoder_copy_red.cc:144](../../../webrtc/modules/audio_coding/codecs/red/audio_encoder_copy_red.cc#L144)）——Opus DTX 的 400 ms 间隔会超限。
- 冗余层数由 **field trial `WebRTC-Audio-Red-For-Opus`** 控制，格式 `Enabled-N`，N ≤ 9，解析失败则回退为 1（[audio_encoder_copy_red.cc:53-62](../../../webrtc/modules/audio_coding/codecs/red/audio_encoder_copy_red.cc#L53-L62)）。

**RED 与 NetEq 的配合**是整个音频抗丢包的核心机制：RED 把一个 RTP 包变成**多个不同 timestamp 的 Packet**（`red_level` 递增表示越旧），NetEq 的 `PacketBuffer` 按 `Priority` 排序——`{codec_level, red_level}` 字典序，`{0,0}` 最高（[packet.h:37-54](../../../webrtc/modules/audio_coding/neteq/packet.h#L37-L54)）。于是**同一个 RTP 时刻可能有主载荷和冗余副本两份**，NetEq 优先用主载荷；主载荷丢了，冗余副本正好落在原来那个时刻，**不需要 PLC**。这就是为什么 RED 能把「丢包」变成「无损」——代价是带宽翻倍。

**CNG（舒适噪声）**：两条完全不同的路径。
- **RFC 3389 CNG**：独立的 payload type，编码侧由 `AudioEncoderCng` 用 VAD 判定（[audio_encoder_cng.cc:126-190](../../../webrtc/modules/audio_coding/codecs/cng/audio_encoder_cng.cc#L126-L190)，`switch (activity)` 在 [:169](../../../webrtc/modules/audio_coding/codecs/cng/audio_encoder_cng.cc#L169)），语音段发真包、静音段发 SID。接收侧 `DoRfc3389Cng` 用 `ComfortNoise::UpdateParameters` + `Generate` 合成（[neteq_impl.cc:1665-1695](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1665-L1695)、[comfort_noise.cc:33](../../../webrtc/modules/audio_coding/neteq/comfort_noise.cc#L33)、[:44](../../../webrtc/modules/audio_coding/neteq/comfort_noise.cc#L44)），全程 `last_mode_ = kRfc3389Cng`。
- **Codec 内部 CNG**：Opus 自己的 DTX/DTX-CNG，包本身就很小（`IsDtxPacket()` 判据是 `payload_.size() <= 2`，[audio_coder_opus_common.h:61](../../../webrtc/modules/audio_coding/codecs/opus/audio_coder_opus_common.h#L61)）。解码后 `speech_type == kComfortNoise` 就会把 `last_mode_` 改成 `kCodecInternalCng`（[neteq_impl.cc:1402-1407](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1402-L1407)）。
- **两者的切换条件**在 `NoPacket`：`kRfc3389Cng` 状态直接返回 `kRfc3389CngNoPacket`（继续用旧参数生成，不重读 SID）；`kCodecInternalCng` 状态超过 1000 ms 就退化到 `kExpand`（[decision_logic.cc:247-262](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L247-L262)、[:39](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L39)）。

**FEC/NACK 的取舍**：音频**默认不开 NACK**。`SetNACKStatus` 只在 `config_.rtp.nack.rtp_history_ms != 0` 时创建 `nack_tracker_`（[audio_receive_stream.cc:140-141](../../../webrtc/audio/audio_receive_stream.cc#L140-L141)、[channel_receive.cc:926-938](../../../webrtc/audio/channel_receive.cc#L926-L938)），而 `NackConfig` 默认 history 为 0。原因很直接：NACK 需要至少 1 个 RTT 的重传时间，音频包只有 20~60 ms 的播放窗口，一次 RTT 通常 50~200 ms——**重传回来时那个时刻早就播过去了**，只会浪费带宽。所以音频选**前向**冗余：in-band FEC（零额外包，只在有损带宽上多花码率）或 RED（额外头，但能跨包）。视频相反：帧大、解码依赖前帧、播放窗口宽松（有 jitter buffer 几十上百 ms），所以 NACK + retransmission 更划算。

### E. 音画同步（H7）

**音频是 master 的原因**：音频有**硬节拍**（10 ms 必须出声，不能等），视频有**软节拍**（可以晚渲染）。所以同步的做法必然是「**给音频加延迟去迁就视频**，或**给视频加延迟去迁就音频**」——而改变音频延迟要经过 NetEq 的时间伸缩（会损伤音质），改变视频延迟只是丢掉/重排渲染时刻（几乎无损）。因此 `StreamSynchronization::ComputeDelays` 的默认策略是**优先调视频延迟**：

```cpp
// stream_synchronization.cc:95-123
if (diff_ms > 0) {
  if (video_delay_.extra_ms > base_target_delay_ms_) {
    video_delay_.extra_ms -= diff_ms;          // 先减视频额外延迟
    audio_delay_.extra_ms = base_target_delay_ms_;
  } else {
    audio_delay_.extra_ms += diff_ms;          // 视频没得减了，才加音频延迟
    ...
```

锚点：[stream_synchronization.cc:65-172](../../../webrtc/video/stream_synchronization.cc#L65-L172)。约束：`kMinDeltaMs = 30`（不调小于 30 ms 的差）、`kMaxChangeMs = 80`（每秒最多调 80 ms）、`kMaxDeltaDelayMs = 10000`（[stream_synchronization.cc:22-26](../../../webrtc/video/stream_synchronization.cc#L22-L26)）。

**执行链**：`Call` 在音频流创建/销毁/改 sync_group 时调 `ConfigureSync`（[call.cc:950](../../../webrtc/call/call.cc#L950)、[:974](../../../webrtc/call/call.cc#L974)、[:1328](../../../webrtc/call/call.cc#L1328)），它在 video 侧建 `RtpStreamsSynchronizer` 并起一个 **1 秒周期**的 `RepeatingTaskHandle`（[rtp_streams_synchronizer2.cc:63-88](../../../webrtc/video/rtp_streams_synchronizer2.cc#L63-L88)）。任务内容 `UpdateDelay`（[rtp_streams_synchronizer2.cc:90-175](../../../webrtc/video/rtp_streams_synchronizer2.cc#L90-L175)）：

1. `syncable_audio_->GetInfo()` → `AudioReceiveStreamImpl::GetInfo` → `ChannelReceive::GetSyncInfo`（[audio_receive_stream.cc:394-397](../../../webrtc/audio/audio_receive_stream.cc#L394-L397)、[channel_receive.cc:1167-1192](../../../webrtc/audio/channel_receive.cc#L1167-L1192)）。`GetSyncInfo` 返回 **最近一个 RTCP SR 的 (NTP, RTP) 对** + **最近收到的 RTP 包的 (timestamp, 本地接收时刻)** + **当前延迟 = `neteq_->FilteredCurrentDelayMs() + ADM 播放延迟`**。
2. `StreamSynchronization::ComputeRelativeDelay` 把两路各自用 `RtpToNtpEstimator` 换算到 NTP，再相减（[stream_synchronization.cc:35-63](../../../webrtc/video/stream_synchronization.cc#L35-L63)）。
3. `ComputeDelays` 给出 `target_audio_delay_ms` / `target_video_delay_ms`。
4. 下发：`syncable_audio_->SetMinimumPlayoutDelay(...)` → `ChannelReceive::SetMinimumPlayoutDelay` → `neteq_->SetMinimumDelay`（[channel_receive.cc:1072-1085](../../../webrtc/audio/channel_receive.cc#L1072-L1085)）。**这就是「音频为同步让路」的唯一入口**——它不是改播放时刻，而是改 NetEq 的 `effective_minimum_delay_ms_`（[delay_constraints.cc:62-70](../../../webrtc/modules/audio_coding/neteq/delay_constraints.cc#L62-L70)），从而让 `TargetLevelMs()` 变大、buffer 多攒一点。若 `SetMinimumPlayoutDelay` 失败，回退 `ReduceAudioDelay()`（把额外延迟打九折，[stream_synchronization.cc:188-190](../../../webrtc/video/stream_synchronization.cc#L188-L190)）。

**NTP 回填（另一条独立路径）**：`RemoteNtpTimeEstimator` 从 RTCP SR 拿 (sender NTP send time, RTP timestamp)，用 RTP↔NTP 线性模型外推，并用「假设链路对称、单程延迟 = RTT/2」估算**收发端时钟偏移**，再插入 7 点平滑窗（[remote_ntp_time_estimator.cc:28-30](../../../webrtc/modules/rtp_rtcp/source/remote_ntp_time_estimator.cc#L28-L30)、[:57-80](../../../webrtc/modules/rtp_rtcp/source/remote_ntp_time_estimator.cc#L57-L80)、[:82-102](../../../webrtc/modules/rtp_rtcp/source/remote_ntp_time_estimator.cc#L82-L102)）。音频侧在 `ChannelReceive::GetAudioFrameWithInfo` 里调用：

```cpp
// channel_receive.cc:513-521
audio_frame->ntp_time_ms_ = ntp_estimator_.Estimate(audio_frame->timestamp_);
if (audio_frame->ntp_time_ms_ > 0) {
  capture_start_ntp_time_ms_ =
      audio_frame->ntp_time_ms_ - audio_frame->elapsed_time_ms_;
}
```

RTCP SR 的喂入在 [channel_receive.cc:833-836](../../../webrtc/audio/channel_receive.cc#L833-L836)（`UpdateRtcpTimestamp`）。注释明确写了「**至少要收到 2 个 RTCP SR 后 `ntp_time_ms_` 才有效**」（[channel_receive.cc:516](../../../webrtc/audio/channel_receive.cc#L516)）——所以通话刚开始几百毫秒内音画同步是不可靠的。

还有一条「反向查询」的路径：`GetStreamSyncOffsetInMs`（[rtp_streams_synchronizer2.cc:180-228](../../../webrtc/video/rtp_streams_synchronizer2.cc#L180-L228)）用 `GetPlayoutRtpTimestamp()`（[channel_receive.cc:1087-1124](../../../webrtc/audio/channel_receive.cc#L1087-L1124)）把 NetEq 的播放时刻换算成 NTP，用于统计/画中画对齐。注意它要**减去 ADM 的 `PlayoutDelay`**——NetEq 的输出时刻不是扬声器出声时刻（[channel_receive.cc:1118-1119](../../../webrtc/audio/channel_receive.cc#L1118-L1119)）。

### F. 混音

[audio_mixer_impl.cc:89-110](../../../webrtc/modules/audio_mixer/audio_mixer_impl.cc#L89-L110)：

```cpp
std::transform(audio_source_list_.begin(), audio_source_list_.end(),
               helper_containers_->preferred_rates.begin(),
               [&](std::unique_ptr<SourceStatus>& a) {
                 return a->audio_source->PreferredSampleRate();
               });
int output_frequency = output_rate_calculator_->CalculateOutputRateFromRange(...);
frame_combiner_.Combine(GetAudioFromSources(output_frequency), number_of_channels,
                        output_frequency, number_of_streams, audio_frame_for_mixing);
```

- **输出采样率由所有 Source 的最高 `PreferredSampleRate()` 决定**，`PreferredSampleRate` 一路回到 `ChannelReceive::PreferredSampleRate`（[channel_receive.cc:571-580](../../../webrtc/audio/channel_receive.cc#L571-L580)：取「最后解码采样率」与「NetEq 最后输出采样率」的较大者）。所以**只要有一条流是 48 kHz，整个混音就跑 48 kHz**。
- `GetAudioFromSources` 逐个拉帧，`kError` 丢弃、`kMuted` 跳过、`kNormal` 才进 mix_list（[audio_mixer_impl.cc:132-153](../../../webrtc/modules/audio_mixer/audio_mixer_impl.cc#L132-L153)）。`kError` 的语义就是「NetEq 这次 GetAudio 失败」，直接不参与混音。
- `FrameCombiner::Combine`：>1 路才走 limiter 路径；**单路直接拷贝**（[frame_combiner.cc:169-172](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L169-L172)）——所以「只有一个人说话的 1v1 通话」AudioMixer 几乎零成本。多路时 int16 → float 求和（[frame_combiner.cc:85-102](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L85-L102)）→ limiter 软限幅（[frame_combiner.cc:104-107](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L104-L107)）→ 回 int16。
- 上限 `kMaximumNumberOfChannels = 8`、`kMaximumChannelSize = 48*10`（[frame_combiner.h:43-44](../../../webrtc/modules/audio_mixer/frame_combiner.h#L43-L44)）——即**固定 10 ms 帧**，这是混音器唯一支持的时间粒度。
- 时间戳合并规则：`timestamp_` 取**最小**、`elapsed_time_ms_` 取**最大**（[frame_combiner.cc:54-64](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L54-L64)）。

> **与 APM 的交互**：混音器**不**做任何音频增强，limiter 只是防止多路叠加后削波（`use_limiter=true` 是 `AudioMixerImpl::Create` 的默认，[audio_mixer_impl.cc:76-80](../../../webrtc/modules/audio_mixer/audio_mixer_impl.cc#L76-L80)）。真正的多路处理（AGC2、残余回声）在 `AudioTransportImpl::NeedMorePlayData` 里对**混音后**的单帧做 `ProcessReverseAudioFrame`（[audio_transport_impl.cc:222-226](../../../webrtc/audio/audio_transport_impl.cc#L222-L226)）。**顺序是：先混、再 APM 渲染侧**——这意味着 AEC 的参考信号是混音结果，不是单条流。

### G. 播放侧出栈

`AudioTransportImpl::NeedMorePlayData`（[audio_transport_impl.cc:197-233](../../../webrtc/audio/audio_transport_impl.cc#L197-L233)）：`mixer_->Mix(nChannels, &mixed_frame_)` → `ProcessReverseAudioFrame` → `Resample` → 写回 ADM。`PullRenderData`（[audio_transport_impl.cc:237-263](../../../webrtc/audio/audio_transport_impl.cc#L237-L263)）是 Chromium 专用变体，**不调 APM**（因为 Chrome 有自己的 APM 实例）。

`AudioSinkInterface` 是旁路出口：`ChannelReceive::GetAudioFrameWithInfo` 在缩放/混音**之前**把裸帧交给 sink（[channel_receive.cc:526-539](../../../webrtc/audio/channel_receive.cc#L526-L539)），注释明确说明「外部接收者（如 AudioTrack）会自己做混音/动态处理」。这解释了为什么 `AudioSinkInterface::Data` 带 `packet_infos_`（[audio_sink.h:26](../../../webrtc/api/call/audio_sink.h#L26)）——sink 侧需要原始 RTP 元信息做自己的同步。

---

## handoff

### H7：音画同步的基准与换算

- **基准是音频，但延迟预算给视频**。视频侧持有同步器（`RtpStreamsSynchronizer`），音频侧只提供 `Syncable` 三件套：`GetInfo` / `GetPlayoutRtpTimestamp` / `SetMinimumPlayoutDelay`（[syncable.h:50-55](../../../webrtc/call/syncable.h#L50-L55)）。
- **两个不同的 NTP 来源不要混**：
  1. `RemoteNtpTimeEstimator`（在 `ChannelReceive` 内部）把「RTP 时刻」映射到「本地 NTP 时钟」，用于填 `AudioFrame::ntp_time_ms_`；
  2. `RtpToNtpEstimator`（在 `Syncable::Info` 里，来自 `rtp_rtcp_->GetSenderReportStats()`）把「RTP 时刻」映射到「**远端**发送端 NTP」，用于算相对延迟。两者都是「RTP→NTP」，但目标时钟不同。
- **同步只能加延迟，不能减延迟**（除了 `ReduceAudioDelay` 的 ×0.9 回退）。所以 A/V 一旦失步到「音频太晚」，只能靠 `kPreemptiveExpand`/`kAccelerate` 慢慢追，最多 100 ms/s。
- `RtpStreamsSynchronizer::UpdateDelay` 有**三重 early-return**（无新音频包 / 无新视频包 / 测量无效，[rtp_streams_synchronizer2.cc:112-126](../../../webrtc/video/rtp_streams_synchronizer2.cc#L112-L126)）——静音期（DTX）音频不发包，同步任务会空转，这是音频 CNG 与音画同步的耦合点，值得 06/07 篇交叉引用。

### H8：SFrame 解密在 NetEq 之前还是之后

**之前。** `ChannelReceive::ReceivePacket` 里 `frame_decryptor_->Decrypt(...)` 在 `OnReceivedPayloadData` → `neteq_->InsertPacket` 之前完成（[channel_receive.cc:768-795](../../../webrtc/audio/channel_receive.cc#L768-L795)、[:386-393](../../../webrtc/audio/channel_receive.cc#L386-L393)）。理由：NetEq 必须解析 RED 头（[red_payload_splitter.cc:35](../../../webrtc/modules/audio_coding/neteq/red_payload_splitter.cc#L35)）、Opus TOC 与 FEC 位（`PacketHasFec`，[audio_decoder_opus.cc:121-124](../../../webrtc/modules/audio_coding/codecs/opus/audio_decoder_opus.cc#L121-L124)），密文不可解析。**给第 12 篇的提醒**：SFrame 的 per-frame 加密粒度与 RED 的「一包多帧」是冲突的——加密发生在 RED 拆分之前，意味着 RED 头在密文里，接收端解密后才能拆。若将来把 SFrame 下沉到 NetEq 之内，RED/FEC 全部要重做。

---

## 读源码时的坑

**坑 1：`DelayPeakDetector` 在这个版本已经不存在了。**
任务书提到的 `delay_peak_detector.cc` 在 commit `66bfea4` 里**查无此文件**（`find . -iname "*delay_peak*"` 返回空）。它的职责被拆成了两个更专一的组件：`UnderrunOptimizer`（到达延迟直方图取 95 分位，[underrun_optimizer.cc:37-65](../../../webrtc/modules/audio_coding/neteq/underrun_optimizer.cc#L37-L65)）和 `ReorderOptimizer`（乱序直方图 + 代价函数，[reorder_optimizer.cc:34-75](../../../webrtc/modules/audio_coding/neteq/reorder_optimizer.cc#L34-L75)），由 `DelayManager` 组合并**取两者最大值**（[delay_manager.cc:76-90](../../../webrtc/modules/audio_coding/neteq/delay_manager.cc#L76-L90)）。
遗留证据：`NetEqController` 接口里还有 `PeakFound()`，而 `DecisionLogic` 的实现是**硬编码 `return false`**（[decision_logic.h:96](../../../webrtc/modules/audio_coding/neteq/decision_logic.h#L96)）——`NetEqNetworkStatistics::jitter_peaks_found` 因此**永远是 false**（[neteq_impl.cc:561](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L561)）。看统计代码时不要被这个字段误导。

**坑 2：`buffer_level_filter.cc` 不是直方图，尽管它决定一切。**
任务书的描述容易让人以为延迟直方图在那 64 行里。实际 `buffer_level_filter.cc` 只有**一个一阶 IIR**（[buffer_level_filter.cc:30-45](../../../webrtc/modules/audio_coding/neteq/buffer_level_filter.cc#L30-L45)）加一个系数选择表（[:52-62](../../../webrtc/modules/audio_coding/neteq/buffer_level_filter.cc#L52-L62)）。直方图在 `histogram.cc`（`Add` / `Quantile`，[histogram.cc:48](../../../webrtc/modules/audio_coding/neteq/histogram.cc#L48)、[:106](../../../webrtc/modules/audio_coding/neteq/histogram.cc#L106)）。
它「决定一切」的原因很微妙：`level_factor_` 随目标延迟变化（20 ms 以下 251、60 ms 以下 252、140 ms 以下 253、否则 254，即 Q8 下 0.980~0.992），**目标延迟越高、滤波越慢**。这是一个刻意的稳定化设计——高延迟场景本来就更不希望水位剧烈波动。反直觉之处：滤波系数是**目标延迟的函数**，不是网络状况的函数。

**坑 3：`Operation` 不是 `Mode`，而且 `Mode` 有「失败态」。**
`DecisionLogic::GetDecision` 返回 `Operation`（要做什么），`NetEqImpl` 执行后写 `last_mode_`（`Mode`，做成了什么）。两者数量不对等：`Operation` 11 个（[neteq.h:146-158](../../../webrtc/api/neteq/neteq.h#L146-L158)），`Mode` 15 个（[neteq.h:160-176](../../../webrtc/api/neteq/neteq.h#L160-L176)），因为 `kAccelerate` 可能落成 `kAccelerateSuccess` / `kAccelerateLowEnergy` / `kAccelerateFail`。
**关键**：`kAccelerateFail` 和 `kPreemptiveExpandFail` **不在** `IsTimestretch()` 的判定里（[decision_logic.cc:41-46](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L41-L46)），所以失败的伸缩不会重置 `timescale_countdown_`，也不会计入 `sample_memory_` 的扣除（[neteq_impl.cc:951-958](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L951-L958) 只匹配四个 Success/LowEnergy）。若网络很差导致伸缩频繁失败，冷却计时器会一直累加，**实际上网越差越难加速**——这是保护音质的设计，但排查「为什么追不上」时极易误判。

**坑 4：`PacketBuffer` 在满的时候**整个**清空（默认行为）。**
[packet_buffer.cc:162-179](../../../webrtc/modules/audio_coding/neteq/packet_buffer.cc#L162-L179)：超过 `max_number_of_packets_` 就 `Flush()` 并返回 `kFlushed`，`NetEqImpl` 收到后置 `new_codec_ = true`、`info.buffer_flush = true`（[neteq_impl.cc:369-372](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L369-L372)）→ 触发 `DecisionLogic::SoftReset`（重置延迟管理器和滤波器！）。也就是说**一次 buffer 溢出会把自适应延迟估计全部归零**，重新从 80 ms 起步（[delay_manager.cc:27](../../../webrtc/modules/audio_coding/neteq/delay_manager.cc#L27)）。
只有开了 field trial `WebRTC-Audio-NetEqSmartFlushing` 才会改走 `PartialFlush`（只丢到目标水位，[packet_buffer.cc:164-172](../../../webrtc/modules/audio_coding/neteq/packet_buffer.cc#L164-L172)）。默认 `max_packets_in_buffer` 来自 `jitter_buffer_max_packets = 200`（[call/audio_receive_stream.h:150](../../../webrtc/call/audio_receive_stream.h#L150)）。

**坑 5：`PacketArrivalHistory` 的「时间」是 GetAudio tick，不是毫秒。**
```cpp
// packet_arrival_history.cc:27-28
int64_t arrival_timestamp =
    tick_timer_->ticks() * tick_timer_->ms_per_tick() * sample_rate_khz_;
```
看起来像毫秒，实际是「**自 NetEq 创建以来被调用了多少次 GetAudio**」× 每 tick 毫秒 × 采样率。这带来两个后果：(a) 它天然吸收了收发两端的采样率漂移；(b) 但它**只在 GetAudio 被调用时前进**，所以如果播放设备暂停（`AudioState` 会启动 `NullAudioPoller` 空转，[audio_state.cc:185-216](../../../webrtc/audio/audio_state.cc#L185-L216)），时间轴靠 10 ms 定时器人为推动。`GetAudio` 里那句 `tick_timer_->Increment()`（[neteq_impl.cc:675](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L675)）是整个 NetEq 时间系统的唯一驱动点。

**坑 6：`FilterBufferLevel` 在 PLC 和 CNG 期间被跳过。**
```cpp
// decision_logic.cc:115-117
if (!IsCng(status.last_mode) && !IsExpand(status.last_mode)) {
  FilterBufferLevel(status.packet_buffer_info.span_samples);
}
```
初读会觉得这是 bug（水位明明在下降为什么不更新？）。实际是**故意的**：PLC 期间水位下降是「已知的、暂时的」，若让滤波器看到，会立刻触发 `kAccelerate`，而这时候恰恰不该加速（缺的是包，不是延迟）。`buffer_flush_` 时则相反，**直接跳过 IIR 硬置位**（[decision_logic.cc:205-207](../../../webrtc/modules/audio_coding/neteq/decision_logic.cc#L205-L207)、[buffer_level_filter.cc:47-50](../../../webrtc/modules/audio_coding/neteq/buffer_level_filter.cc#L47-L50)）。

**坑 7：`NetEq` 自己完全没有线程断言。**
整个 `neteq_impl.cc` / `neteq_impl.h` 里**零** `RTC_DCHECK_RUN_ON`、零 `SequenceChecker`（已 grep 确认）。这与 `audio/` 层满是 `RTC_DCHECK_RUN_ON(&sequence_checker_)` 的风格完全相反。线程安全全部由 `ChannelReceive::neteq_mutex_`（[channel_receive.cc:287-288](../../../webrtc/audio/channel_receive.cc#L287-L288)）提供——**`neteq_->InsertPacket` 在 network 线程、`neteq_->GetAudio` 在 audio 线程，两者靠这一把锁串行**（[channel_receive.cc:387](../../../webrtc/audio/channel_receive.cc#L387)、[:436](../../../webrtc/audio/channel_receive.cc#L436)）。`neteq_impl.h` 里唯一「看起来像线程标注」的东西是 `RTC_GUARDED_BY`，但一个都没有。想靠断言定位重入问题会白费功夫。

**坑 8：`Expand` 的 `kMaxConsecutiveExpands = 200` 是计数器上限，不是「停止 PLC」的开关。**
[expand.h:78](../../../webrtc/modules/audio_coding/neteq/expand.h#L78) 与 [expand.cc:321-324](../../../webrtc/modules/audio_coding/neteq/expand.cc#L321-L324)：计数器到 200 就**不再增长**（`min` 语义）。它影响的是 `TooManyExpands()`（[expand.cc:376-378](../../../webrtc/modules/audio_coding/neteq/expand.cc#L376-L378)），而 `TooManyExpands()` 唯一用途是传给 `GenerateBackgroundNoise(..., TooManyExpands(), ...)`（[expand.cc:305-307](../../../webrtc/modules/audio_coding/neteq/expand.cc#L305-L307)），让背景噪声在超长 PLC 时**接管**输出。所以 Expand 永远不会「停」——它只会从「合成语音」静默地转成「合成噪声」。这也是 `NetEq::Mode::kExpand` + `MuteFactor(0) == 0` 会被映射成 `kPLCCNG` 而不是 `kPLC` 的原因（[neteq_impl.cc:1984-1986](../../../webrtc/modules/audio_coding/neteq/neteq_impl.cc#L1984-L1986)）。
