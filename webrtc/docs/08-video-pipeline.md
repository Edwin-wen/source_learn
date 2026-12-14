---
doc_id: 08-video-pipeline
title: 视频发送与接收链路
owner: video-pipeline
status: done
confidence: high
generated_at: 2026-12-14
---

## 一句话定位

本文按「一帧视频的生命周期」讲清 WebRTC 视频从 `VideoTrackSource` 到 RTP 的发送链路、从 RTP 到 `VideoFrame` 的接收链路，以及**帧数在哪些环节被削减**、**丢一个包为什么花屏几十帧**。

范围：`video/` 主链路 + `modules/video_coding/` 的帧依赖与 timing。不含自适应策略决策（见 11）、不含 RTP 协议层（见 06）、不含音频侧 NetEq（见 09）。

---

## 主时序图

发送侧（三个队列：worker / encoder / network）：

```mermaid
sequenceDiagram
    participant SRC as VideoTrackSource
    participant FCA as FrameCadenceAdapter
    participant VSE as VideoStreamEncoderImpl<br/>(encoder_queue_)
    participant FD as FrameDropper
    participant ENC as VideoEncoder
    participant VSS as VideoSendStreamImpl<br/>(network_queue_)
    participant RVS as RtpVideoSender
    participant RTP as RTPSenderVideo

    SRC->>FCA: AddOrUpdateSink(Wants) / OnFrame
    FCA->>VSE: CadenceCallback::OnFrame(post_time, queue_overload, frame)
    VSE->>VSE: OnFrame: 修 ntp/rtp 时间戳, 判坏时间戳
    VSE->>VSE: MaybePrepareVideoFrame → OnFramePrepared(保序)
    VSE->>VSE: MaybeEncodeVideoFrame: DropDueToSize / EncoderPaused
    VSE->>FD: Leak(fps) + Enable() + DropFrame()
    FD-->>VSE: true → ProcessDroppedFrame(kMediaOptimization)
    VSE->>ENC: Encode(out_frame, &next_frame_types_)
    ENC-->>VSE: OnEncodedImage (回调线程 = 编码器线程)
    VSE->>VSE: AugmentEncodedImage / QP / frame_id
    VSE->>VSS: AsyncInvokeSinkOnEncodedImage (post 到 worker_queue_)
    VSS->>RVS: OnEncodedImage
    RVS->>RTP: SendEncodedImage(payload_type, rtp_timestamp, ...)
```

接收侧（network_queue_ 收包，decode_queue_ 解码）：

```mermaid
sequenceDiagram
    participant NET as RtpVideoStreamReceiver2<br/>(network_queue_)
    participant PB as PacketBuffer
    participant RF as RtpFrameReferenceFinder
    participant VRS as VideoReceiveStream2<br/>(network_queue_)
    participant VSBC as VideoStreamBufferController<br/>(worker=network queue)
    participant FB as FrameBuffer
    participant FDS as FrameDecodeScheduler
    participant DEC as VideoDecoder<br/>(decode_queue_)

    NET->>PB: InsertDepacketizedPacket → InsertPacket
    PB-->>NET: InsertResult{packets | buffer_cleared}
    NET->>NET: OnInsertedPacket → depacketizer->AssembleFrame
    NET->>RF: OnAssembledFrame → ManageFrame
    RF-->>NET: ReturnVector<EncodedFrame> (依赖已确定)
    NET->>VRS: OnCompleteFrames → OnCompleteFrame
    VRS->>VSBC: InsertFrame
    VSBC->>FB: InsertFrame → PropagateContinuity
    VSBC->>FDS: MaybeScheduleFrameForRelease → ScheduleFrame
    FDS-->>VSBC: FrameReadyForDecode(rtp, render_time)
    VSBC->>VRS: OnEncodedFrame (decode_queue_->PostTask)
    VRS->>DEC: HandleEncodedFrameOnDecodeQueue
    DEC-->>VRS: OnFrameToRender → VideoStreamDecoder::OnFrameToRender
```

---

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `VideoStreamEncoderImpl` | [video_stream_encoder.h:86](../../../webrtc/video/video_stream_encoder.h#L86) | 全链路最复杂的类：帧队列、丢帧、码率分配、缩放、编码器生命周期 |
| `VideoStreamEncoder` | [video_stream_encoder.h:593](../../../webrtc/video/video_stream_encoder.h#L593) | 对外的门面，只做 `worker_queue_` 校验后转调 `impl_`，并支持异步 Stop |
| `VideoStreamEncoderImpl::EncoderRateSettings` | [video_stream_encoder.h:214-231](../../../webrtc/video/video_stream_encoder.h#L214-L231) | `rate_control`（含 `target_bitrate`/`bitrate`/`framerate_fps`）+ 分配前的 `encoder_target` |
| `FrameCadenceAdapterInterface` | [frame_cadence_adapter.h:34](../../../webrtc/video/frame_cadence_adapter.h#L34) | 解耦「到达节奏」与「编码节奏」，三种模式：passthrough / VSync / zero-hertz |
| `AlignmentAdjuster` | [alignment_adjuster.h:22](../../../webrtc/video/alignment_adjuster.h#L22) | 把 `scale_resolution_down_by` 调到 `alignment/j` 形式，满足编码器分辨率对齐要求 |
| `FrameDropper` | [frame_dropper.h:24](../../../webrtc/modules/video_coding/utility/frame_dropper.h#L24) | 漏桶算法，按码率预算决定丢不丢当前帧 |
| `VideoSendStreamImpl` | [video_send_stream_impl.h:80](../../../webrtc/video/video_send_stream_impl.h#L80) | `EncoderSink` 的实现者，把编码结果转给 `RtpVideoSender`，并向 `BitrateAllocator` 注册 |
| `RtpVideoSender` | [rtp_video_sender.h:78](../../../webrtc/call/rtp_video_sender.h#L78) | 为每个 simulcast 流维护一个 `RTPSender`+`RTPSenderVideo`，负责时间戳偏移与 RTP header |
| `RtpVideoStreamReceiver2` | [rtp_video_stream_receiver2.h:87](../../../webrtc/video/rtp_video_stream_receiver2.h#L87) | 收包、去重排序、组帧、帧依赖解析、PLI/FIR 发起 |
| `video_coding::PacketBuffer` | [packet_buffer.h:32](../../../webrtc/modules/video_coding/packet_buffer.h#L32) | 按未回绕序号存包；满则整体 clear 并置 `buffer_cleared` |
| `RtpFrameReferenceFinder` | [rtp_frame_reference_finder.h:27](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.h#L27) | 按 codec 选 ref finder，算出 `FrameId` + `references`，并可能的 stash |
| `FrameDependenciesCalculator` | [frame_dependencies_calculator.h:25](../../../webrtc/modules/video_coding/frame_dependencies_calculator.h#L25) | **发送侧**：由编码器 buffer 使用情况反推通用帧依赖 |
| `FrameBuffer` | [frame_buffer.h:33](../../../webrtc/api/video/frame_buffer.h#L33) | **接收侧的 JitterBuffer 核心**：连续性传播 + 可解码 temporal unit |
| `VideoStreamBufferController` | [video_stream_buffer_controller.h:74](../../../webrtc/video/video_stream_buffer_controller.h#L74) | 把 `FrameBuffer`、`VCMTiming`、`FrameDecodeScheduler` 缝在一起 |
| `FrameDecodeTiming` | [frame_decode_timing.h:25](../../../webrtc/video/frame_decode_timing.h#L25) | 算「最晚什么时候必须把帧送进解码器」 |
| `TaskQueueFrameDecodeScheduler` | [task_queue_frame_decode_scheduler.h:27](../../../webrtc/video/task_queue_frame_decode_scheduler.h#L27) | 用 `PostDelayedHighPrecisionTask` 把解码动作钉在时间点上 |
| `VCMTiming` | [timing.h:34](../../../webrtc/modules/video_coding/timing/timing.h#L34) | 播放延迟、jitter 估计、`RenderTime()` |
| `VideoJitterTimingInterface` | [video_jitter_timing_interface.h:25](../../../webrtc/api/video/timing/video_jitter_timing_interface.h#L25) | 2026 新增的 timing 抽象，把 jitter 模型从 `VCMTiming` 里剥出来 |
| `H264SpsPpsTracker` | [h264_sps_pps_tracker.h:27](../../../webrtc/modules/video_coding/h264_sps_pps_tracker.h#L27) | 缓存 SPS/PPS 并回填；缺参数集时返回 `kRequestKeyframe` |
| `ReportBlockStats` | [report_block_stats.h:27](../../../webrtc/video/report_block_stats.h#L27) | 发送侧把 RTCP report block 的累计计数转成区间丢包率 |
| `RtpStreamsSynchronizer` | [rtp_streams_synchronizer2.h:31](../../../webrtc/video/rtp_streams_synchronizer2.h#L31) | H7 音画同步的执行者（音频侧也依赖） |
| `StreamSynchronization` | [stream_synchronization.h:20](../../../webrtc/video/stream_synchronization.h#L20) | 纯算法：由相对延迟算出目标音/视频延迟 |

---

## 逐步走查

### 发送链路

**① `VideoSendStreamImpl` 构造：一切从这里接线** [call.cc:981-1006](../../../webrtc/call/call.cc#L981-L1006) 在 `network_thread_` 上（`RTC_DCHECK_RUN_ON(network_thread_)` 在 [call.cc:987](../../../webrtc/call/call.cc#L987)） `new VideoSendStreamImpl(...)`。构造函数 [video_send_stream_impl.cc:364-473](../../../webrtc/video/video_send_stream_impl.cc#L364-L473) 依次做四件事：

1. `CreateVideoStreamEncoder(...)` 造编码器（[video_send_stream_impl.cc:311-335](../../../webrtc/video/video_send_stream_impl.cc#L311-L335)）。它在内部新建名为 `"VideoEncoderQueue"`、优先级 `kVideo` 的任务队列（[video_send_stream_impl.cc:322-324](../../../webrtc/video/video_send_stream_impl.cc#L322-L324)），并把 `TaskQueueBase::Current()` 记为 `worker_queue` —— **`worker_queue` 就是 Call 的 network thread**。
2. 构造 `encoder_feedback_`（`EncoderRtcpFeedback`），用于接 PLI/FIR 后触发关键帧。
3. `transport->CreateRtpVideoSender(...)` 造 `rtp_video_sender_`（[:407](../../../webrtc/video/video_send_stream_impl.cc#L407)）。
4. `video_stream_encoder_->SetSink(this, rotation_applied)` + `SetStartBitrate(...)` + `SetFecControllerOverride(rtp_video_sender_)` + `ReconfigureVideoEncoder(...)` （[:468-472](../../../webrtc/video/video_send_stream_impl.cc#L468-L472)）。

注意 `network_queue_(TaskQueueBase::Current())`（[:425](../../../webrtc/video/video_send_stream_impl.cc#L425)）： `VideoSendStreamImpl`、`RtpVideoSender`、编码器回调**都在同一个 network thread 上**，所以 `OnEncodedImage` 链路是「编码器线程 → post 到 worker_queue_ → 同线程一路到底」。

**② `SetSource`：把 source 接到 cadence adapter 上**

[video/video_stream_encoder.cc:1062-1087](../../../webrtc/video/video_stream_encoder.cc#L1062-L1087)（`worker_queue_`）→ `video_source_sink_controller_->SetSource(source)`。真正挂 sink 的是 [video_source_sink_controller.cc:41-55](../../../webrtc/video/video_source_sink_controller.cc#L41-L55)： `sink_` 在构造时就固定为 `frame_cadence_adapter_.get()` （[video_stream_encoder.cc:874-876](../../../webrtc/video/video_stream_encoder.cc#L874-L876)）， `source->AddOrUpdateSink(cadence_adapter_, CurrentSettingsToSinkWants())`。

`CurrentSettingsToSinkWants()`（[video_source_sink_controller.cc:167-197](../../../webrtc/video/video_source_sink_controller.cc#L167-L197)）把 `VideoSourceRestrictions` + `frame_rate_upper_limit_` + `pixels_per_frame_upper_limit_` 翻译成 `max_framerate_fps` / `max_pixel_count` / `resolution_alignment` / `requested_resolution`。 **这就是第一处帧率削减点：source 端限帧（`wants.max_framerate_fps`）。**

**③ `FrameCadenceAdapter`：解耦「到达节奏」与「编码节奏」**

`OnFrame` 有三个实现（[frame_cadence_adapter.cc](../../../webrtc/video/frame_cadence_adapter.cc)）：

- `PassthroughAdapterMode`（[:67](../../../webrtc/video/frame_cadence_adapter.cc#L67)）：一帧进一帧出。
- `VSyncEncodeAdapterMode`（[:260](../../../webrtc/video/frame_cadence_adapter.cc#L260)）： **当 `metronome_ != nullptr` 时启用**（[:864-869](../../../webrtc/video/frame_cadence_adapter.cc#L864-L869)）。它把帧压进 `input_queue_`，然后等 metronome 的 VSync tick 一次性 `EncodeAllEnqueuedFrames()` （[:769-800](../../../webrtc/video/frame_cadence_adapter.cc#L769-L800)、[:802](../../../webrtc/video/frame_cadence_adapter.cc#L802)）。目的：让编码动作对齐显示刷新，降低编码抖动。注意它的 `queue_overload` 恒为 `false`（[frame_cadence_adapter.cc:829](../../../webrtc/video/frame_cadence_adapter.cc#L829)）。
- `ZeroHertzAdapterMode`（[:105](../../../webrtc/video/frame_cadence_adapter.cc#L105)）：**屏幕共享专用**。只有当 `source_constraints_.max_fps > 0 && min_fps == 0 && zero_hertz_params_ 有值` 同时成立才启用（`IsZeroHertzScreenshareEnabled()`，[:993-999](../../../webrtc/video/frame_cadence_adapter.cc#L993-L999)）。屏幕静止时它会**自发重复上一帧**（idle repeat），而不是等 source 出新帧。

`FrameCadenceAdapterImpl::OnFrame`（[:932-951](../../../webrtc/video/frame_cadence_adapter.cc#L932-L951)）先用 `frames_scheduled_for_processing_.fetch_add` 计数，再 post 到 `queue_`（= `encoder_queue_`），在任务里 `fetch_sub` 后把 `frames_scheduled_for_processing > 1` 当作 `queue_overload` 传下去（[:945-949](../../../webrtc/video/frame_cadence_adapter.cc#L945-L949)）。 **这是 `VideoStreamEncoderImpl::OnFrame` 那个 `queue_overload` 参数的唯一来源。**

**④ `VideoStreamEncoderImpl::OnFrame`：时间戳归一 + 第一道丢帧闸**

[video_stream_encoder.cc:1912-2006](../../../webrtc/video/video_stream_encoder.cc#L1912-L2006)，线程：`RTC_DCHECK_RUN_ON(&encoder_queue_)`（[:1915](../../../webrtc/video/video_stream_encoder.cc#L1915)）。

- 若 `timestamp_us() > post_time.us()`，强制回退成 `post_time`（[:1923-1924](../../../webrtc/video/video_stream_encoder.cc#L1923-L1924)）—— 解码回灌（loopback）场景专用。
- NTP 优先级：`ntp_time_ms > 0` → 用；否则 `render_time_ms + delta_ntp_internal_ms_`；否则 `post_time + delta`（[:1928-1935](../../../webrtc/video/video_stream_encoder.cc#L1928-L1935)）。
- RTP 时间戳：**`rtp_timestamp = 90 * ntp_time_ms`**（[:1938-1940](../../../webrtc/video/video_stream_encoder.cc#L1938-L1940)），这里是 90kHz 硬编码常量。**发送侧没有用 SR 的 NTP 映射，直接由采集 NTP 线性生成。**
- 时间戳不递增 → `ProcessDroppedFrame(kBadTimestamp)` 后 return（[:1947-1956](../../../webrtc/video/video_stream_encoder.cc#L1947-L1956)）。
- `queue_overload` 或 `cwnd_frame_drop` → 丢，原因分别 `kEncoderQueue` / `kCongestionWindow`（[:1969-1994](../../../webrtc/video/video_stream_encoder.cc#L1969-L1994)）。

**⑤ `MaybePrepareVideoFrame` / `OnFramePrepared`：异步 buffer 映射的保序队列**

[video_stream_encoder.cc:2154-2189](../../../webrtc/video/video_stream_encoder.cc#L2154-L2189)：帧被 push 进 `pending_mapped_frames_`，若编码器声明了 `mapped_resolution`，就调 `PrepareMappedBufferAsync(...)`（可能异步完成），否则直接 `OnFramePrepared`。 `pending_mapped_frames_.size() > kMaxFramesInPreparation`（=10，[:131](../../../webrtc/video/video_stream_encoder.cc#L131)）时丢帧。 [video_stream_encoder.cc:2191-2214](../../../webrtc/video/video_stream_encoder.cc#L2191-L2214) 用 `can_send` 标记做**严格的 FIFO 放行**：只有队头连续就绪才会依次 `MaybeEncodeVideoFrame`。**没有这道保序，硬件编码器的异步映射会让帧序错乱。**

**⑥ `MaybeEncodeVideoFrame`：所有「按帧」丢帧判据集中地**

[video_stream_encoder.cc:2216-2345](../../../webrtc/video/video_stream_encoder.cc#L2216-L2345)，`RTC_DCHECK_RUN_ON(&encoder_queue_)`。

| 判据 | 行 | DropReason |
| --- | --- | --- |
| 分辨率/纹理类型变化触发重配 | [:2223-2249](../../../webrtc/video/video_stream_encoder.cc#L2223-L2249) | 不丢帧，但会 `ReconfigureEncoder()` |
| 上一帧还挂在 `pending_frame_` | [:2280-2283](../../../webrtc/video/video_stream_encoder.cc#L2280-L2283) | `kEncoderQueue` |
| `DropDueToSize(pixels)` | [:2285-2300](../../../webrtc/video/video_stream_encoder.cc#L2285-L2300) | `kEncoderQueue` |
| `EncoderPaused()`（target==0） | [:2303-2319](../../../webrtc/video/video_stream_encoder.cc#L2303-L2319) | `kEncoderQueue`（存 pending 不丢） |
| `FrameDropper::DropFrame()` | [:2323-2342](../../../webrtc/video/video_stream_encoder.cc#L2323-L2342) | `kMediaOptimization` |

`DropDueToSize` 的实现（[:2910-2941](../../../webrtc/video/video_stream_encoder.cc#L2910-L2941)）：优先用编码器的 `ResolutionBitrateLimits::min_start_bitrate_bps`；没有则退化到硬编码门槛 —— `< 300kbps 时像素 > 320x240`、`< 500kbps 时像素 > 640x480` 一律丢。

`Wrapper` 决定 frame dropper 是否启用（[:2326-2329](../../../webrtc/video/video_stream_encoder.cc#L2326-L2329)）： `!force_disable_frame_dropper_ && !encoder_info_.has_trusted_rate_controller`。 `force_disable_frame_dropper_` 在 `ReconfigureEncoder` 里算： field trial `"WebRTC-FrameDropper"` 被 Disabled，**或**（`num_layers > 1` 且 screen share）（[video_stream_encoder.cc:1684-1689](../../../webrtc/video/video_stream_encoder.cc#L1684-L1689)，常量定义在 [:109](../../../webrtc/video/video_stream_encoder.cc#L109)）。

`FrameDropper::DropFrame()`（[frame_dropper.cc:176-245](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L176-L245)）是漏桶：`Leak(fps)` 每帧扣掉 `target_bitrate/fps`，`Fill()` 在编码完成后累加真实帧大小（[frame_dropper.cc:127](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L127) / [:82](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L82)，调用点 [video_stream_encoder.cc:3016](../../../webrtc/video/video_stream_encoder.cc#L3016)）。 `UpdateRatio()` 把 `drop_ratio_` 滤波后，`DropFrame()` 用 `1/denom - 1` 算出「每保留一帧前先丢几帧」。 **它不保证一帧一帧地等比，而是把丢帧摊平到连续区间，所以看起来像「成串地丢」。**

**⑦ `EncodeVideoFrame`：真正的裁剪与编码调用**

[video_stream_encoder.cc:2347-2530](../../../webrtc/video/video_stream_encoder.cc#L2347-L2530)：

1. `encoder_fallback_requested_ || !encoder_initialized_` → 直接 return（[:2358-2360](../../../webrtc/video/video_stream_encoder.cc#L2358-L2360)）。
2. 刷新 `encoder_info_`，若实现变了则 `bitrate_adjuster_->Reset()` 并 `OnEncoderSettingsChanged()`（[:2371-2412](../../../webrtc/video/video_stream_encoder.cc#L2371-L2412)）。
3. 按 `crop_width_/crop_height_` 裁剪或缩放（[:2417-2478](../../../webrtc/video/video_stream_encoder.cc#L2417-L2478)）： `crop < 4` 走 `CropAndScale`（不真正缩放），否则走 `Scale`。
4. `frame_encode_metadata_writer_.OnEncodeStarted(out_frame)`，可选 corruption detection 采样（[:2511-2515](../../../webrtc/video/video_stream_encoder.cc#L2511-L2515)）。
5. **`encoder_->Encode(out_frame, &next_frame_types_)`**（[:2517](../../../webrtc/video/video_stream_encoder.cc#L2517)）。 `next_frame_types_` 在 `InitEncode` 成功后初始化为全 `kVideoFrameKey`（[:1620-1622](../../../webrtc/video/video_stream_encoder.cc#L1620-L1622)），编码完成后统一重置为 `kVideoFrameDelta`（[:2527-2529](../../../webrtc/video/video_stream_encoder.cc#L2527-L2529)）。 **`SendKeyFrame()` 并不立刻编码，只是把这个数组改掉，等下一帧生效。**
6. `encode_status < 0` → `RequestEncoderSwitch()`（[:2520-2525](../../../webrtc/video/video_stream_encoder.cc#L2520-L2525)）。

**⑧ `OnEncodedImage`：编码器回调，注意它不是 encoder_queue_ 线程**

[video_stream_encoder.cc:2616-2772](../../../webrtc/video/video_stream_encoder.cc#L2616-L2772)。注释（[:2697-2702](../../../webrtc/video/video_stream_encoder.cc#L2697-L2702)）明确指出：「Encoded 在真实编码器所在线程被调用，硬件编码器可能有多个编码器并行在各自线程上」。所以这里**只做不依赖 `encoder_queue_` 的事**：

- 拷贝 payload（[:2639-2643](../../../webrtc/video/video_stream_encoder.cc#L2639-L2643)），因为编码器可能持有 buffer 直到 `Release()`。
- 质量收敛检查、`UpdateLayerQualityConvergence` **post 到 `encoder_queue_`**（[:2649-2695](../../../webrtc/video/video_stream_encoder.cc#L2649-L2695)）。
- `frame_id = RtpTimestamp() + rtp_timestamp_offsets_[simulcast_index]`（[:2723-2730](../../../webrtc/video/video_stream_encoder.cc#L2723-L2730)）。
- `AsyncInvokeSinkOnEncodedImage`（[:1863-1878](../../../webrtc/video/video_stream_encoder.cc#L1863-L1878)）post 到 `worker_queue_` 再调 `sink_->OnEncodedImage`。
- `pending_frame_drops_` 原子量兜底：编码器内部异步丢帧只能「晚一帧」通过 `result.drop_next_frame` 上报（[:2764-2768](../../../webrtc/video/video_stream_encoder.cc#L2764-L2768)）。

**⑨ `VideoSendStreamImpl::OnEncodedImage` → `RtpVideoSender::OnEncodedImage`**

[video_send_stream_impl.cc:858-871](../../../webrtc/video/video_send_stream_impl.cc#L858-L871)（`RTC_DCHECK_RUN_ON(&thread_checker_)`，即 network thread）把 `activity_ = true`，并在第一次编码成功时 `SignalEncoderActive()` 向 `BitrateAllocator` 注册观察者，然后转发。

[rtp_video_sender.cc:607-703](../../../webrtc/call/rtp_video_sender.cc#L607-L703)（`RTC_DCHECK_RUN_ON(&network_queue_checker_)`）：

- `shared_frame_id_++`，`params_[simulcast_index].GetRtpVideoHeader(...)`（[:634-635](../../../webrtc/call/rtp_video_sender.cc#L634-L635)）。
- **RTP 时间戳 = `encoded_image.RtpTimestamp() + rtp_rtcp->StartTimestamp()`**（[:637-639](../../../webrtc/call/rtp_video_sender.cc#L637-L639)）。每个 SSRC 有独立随机起点，`GetRtpTimestampOffsets()`（[:921-929](../../../webrtc/call/rtp_video_sender.cc#L921-L929)）就是把这个偏移回灌给编码器用于算 `frame_id`。
- `OnSendingRtpFrame(...)` 返回 false 表示该 module 未在发送 → `ERROR_SEND_FAILED`（[:645-651](../../../webrtc/call/rtp_video_sender.cc#L645-L651)）。
- 关键帧序列首帧时设置 `FrameDependencyStructure` 模板（[:659-678](../../../webrtc/call/rtp_video_sender.cc#L659-L678)）。
- `sender_video->SendEncodedImage(...)`（[:680-686](../../../webrtc/call/rtp_video_sender.cc#L680-L686)），实现在 [rtp_sender_video.cc:976](../../../webrtc/modules/rtp_rtcp/source/rtp_sender_video.cc#L976)。

发送侧帧依赖的推导在 [rtp_payload_params.cc:300-312](../../../webrtc/call/rtp_payload_params.cc#L300-L312)： `dependencies_calculator_.FromBuffersUsage(frame_id, frame_info.encoder_buffers)`。 `FrameDependenciesCalculator::FromBuffersUsage` （[frame_dependencies_calculator.cc:27-72](../../../webrtc/modules/video_coding/frame_dependencies_calculator.cc#L27-L72)）用「帧引用了哪些 buffer / 更新了哪些 buffer」推依赖，并做一层**冗余依赖消除**： `direct - indirect`（[:60-63](../../../webrtc/modules/video_coding/frame_dependencies_calculator.cc#L60-L63)）。注释承认只消一层间接，但对现有结构够用。

**⑩ 码率回流**

`BitrateAllocator` → `VideoSendStreamImpl::OnBitrateUpdated` （[video_send_stream_impl.cc:889-914](../../../webrtc/video/video_send_stream_impl.cc#L889-L914)）→ `rtp_video_sender_->OnBitrateUpdated(...)`（[:812](../../../webrtc/call/rtp_video_sender.cc#L812)）得到 payload/protection 码率，算出 `link_allocation = target - protection`，再 `ForwardOrDeferBitrateUpdate(...)` （[:718-737](../../../webrtc/video/video_send_stream_impl.cc#L718-L737)；有 retiring encoder 时先缓存）。

`VideoStreamEncoderImpl::OnBitrateUpdated`（[video_stream_encoder.cc:2831-2908](../../../webrtc/video/video_stream_encoder.cc#L2831-L2908)）先 `UpdateTargetBitrate(target, cwnd_reduce_ratio)`（[:2804-2829](../../../webrtc/video/video_stream_encoder.cc#L2804-L2829)）算出 cwnd 丢帧间隔，再 `frame_dropper_.SetRates(...)`（[:2875](../../../webrtc/video/video_stream_encoder.cc#L2875)），最后 `SetEncoderRates(UpdateBitrateAllocation(...))`（[:2880](../../../webrtc/video/video_stream_encoder.cc#L2880)）。

`UpdateBitrateAllocation`（[:2044-2079](../../../webrtc/video/video_stream_encoder.cc#L2044-L2079)）：先 `rate_allocator_->Allocate(...)`，再 `bitrate_adjuster_->AdjustRateAllocation(...)`，并把 `bandwidth_allocation` 抬到至少等于实际分配值。 `SetEncoderRates`（[:2096-2152](../../../webrtc/video/video_stream_encoder.cc#L2096-L2152)）只有 `rate_control` 真的变了才调 `encoder_->SetRates(...)`，并且会先 `frame_cadence_adapter_->UpdateLayerStatus` 告知哪些空间层被关掉。

### 接收链路

**⑪ 收包 → 组帧**

[video/rtp_video_stream_receiver2.cc:935-963](../../../webrtc/video/rtp_video_stream_receiver2.cc#L935-L963) （`RTC_DCHECK_RUN_ON(network_queue_)`）→ `ReceivePacket`（[:1356-1406](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1356-L1406)）： RED 解封装、查 payload type、`VideoRtpDepacketizer::Parse`、`UnwrapSequenceNumberOrRecover`、 `ReportPacketToNackModule`，最后 `InsertDepacketizedPacket`（[:1568-1617](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1568-L1617)）。

`InsertDepacketizedPacket` 里有一个 stash 机制：若 `OnReceivedPayloadData` 返回 `kStash` （依赖描述符还没解析出来），包先攒在 `stashed_packets_`（上限 100，满了整体清空），后续收到 `kNewVideoStructure` 时再全部重试。

`OnInsertedPacket`（[:985-1036](../../../webrtc/video/rtp_video_stream_receiver2.cc#L985-L1036)）从 `PacketBuffer::InsertResult.packets` 里按 `is_first_packet_in_frame` / `is_last_packet_in_frame` 切出一帧的所有包，`depacketizer->AssembleFrame(payloads)` 拼成一整帧 bitstream，然后 `CreateRtpFrameObject(...)`（[:1038-1095](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1038-L1095)）。 **NTP 时间在这里被回填**： `ntp_estimator_.Estimate(first_packet.timestamp)`（[:1084](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1084)），即 `RemoteNtpTimeEstimator`（[remote_ntp_time_estimator.h:32](../../../webrtc/modules/rtp_rtcp/include/remote_ntp_time_estimator.h#L32)）用 RTCP SR 训练出的 RTP→NTP 映射。它有 field trial 旁路 `"WebRTC-UseAbsCapTimeForG2gMetric"`（[:1064](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1064)）。

`result.buffer_cleared` 为真时（[:1030-1035](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1030-L1035)）清掉收包时间状态并 **立即 `RequestKeyFrame()`**。这是内存型的硬失败，不是「等不起」。

**⑫ `RtpFrameReferenceFinder`：帧依赖的主战场**

`OnAssembledFrame`（[:1097-1147](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1097-L1147)）先补一刀：第一次收到帧且不是关键帧 → `RequestKeyFrame()`（[:1104-1109](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1104-L1109)），因为前面没有参考帧，解不出来。然后（若 codec 换了且新帧更新）重建 `reference_finder_`，并把 `picture_id` 起点设成 `last_completed_picture_id_ + 65535` 以避免新旧 picture id 重叠（[:1122-1125](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1122-L1125)）。最后 `OnCompleteFrames(reference_finder_->ManageFrame(std::move(frame)))`（[:1145](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1145)）。

`RtpFrameReferenceFinder::ManageFrame`（[rtp_frame_reference_finder.cc:177-193](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L177-L193)）先做「已清理过」过滤 —— 且**同时校验 32 位 RTP 时间戳**，注释说明 16 位 `AheadOf` 在长时间解码停顿后跨 seq wrap 会误判（issues.webrtc.org/516639936）。这是 2026 年版本的实质修复，不是历史遗留。

选哪个 ref finder 在 [rtp_frame_reference_finder.cc:62-119](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L62-L119)：

- 有 generic descriptor（`video_header.generic`）→ `RtpGenericFrameRefFinder`（[:66-69](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L66-L69)）。
- VP8：`temporalIdx`/`tl0PicIdx` 缺失时，有 pictureId 走 `RtpFrameIdOnlyRefFinder`，否则 `RtpSeqNumOnlyRefFinder`；齐全则 `RtpVp8RefFinder`（[:72-88](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L72-L88)）。
- VP9 同构（[:89-104](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L89-L104)）。
- **H.264 落入 `default:` 分支 → `RtpSeqNumOnlyRefFinder`**（[:115-118](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L115-L118)）。也就是说 **H.264 根本不用 `frame_num` 推依赖**：它只按 RTP 序号判断 GoP，一帧的参考就是「同一 GoP 里所有更早的帧」。

`RtpVp8RefFinder`（[rtp_vp8_ref_finder.cc:29-72](../../../webrtc/modules/video_coding/rtp_vp8_ref_finder.cc#L29-L72)）：用 `pictureId & 0x7FFF` 作 `FrameId`，`tl0PicIdx` unwrap 后作时间层基准。拿不到 base layer（`layer_info_` 里找不到对应 `tl0PicIdx`）就 `kStash`， stash 上限 `kMaxStashedFrames = 100`（[rtp_vp8_ref_finder.h:42](../../../webrtc/modules/video_coding/rtp_vp8_ref_finder.h#L42)），超了 `pop_back()` 丢掉最老的 —— **静默丢帧，不上报。** `not_yet_received_frames_` 只保留最近 `kMaxNotYetReceivedFrames = 100` 个 picture id（[:41](../../../webrtc/modules/video_coding/rtp_vp8_ref_finder.h#L41)）。

`RtpSeqNumOnlyRefFinder`（[rtp_seq_num_only_ref_finder.cc:35-56](../../../webrtc/modules/video_coding/rtp_seq_num_only_ref_finder.cc#L35-L56)、 [:58](../../../webrtc/modules/video_coding/rtp_seq_num_only_ref_finder.cc#L58)）：以「关键帧的 `last_seq_num`」为 GoP 边界，GoP 内所有 delta 帧都依赖该关键帧。里面有一处 2026 年新增的防御：关键帧到达时清理「远在未来」的陈旧 GoP （距离阈值 `kMaxGopReorderingDistance = 0x2000`），否则跨 seq wrap 后旧 GoP 会遮蔽查找，导致 delta 帧被丢 60~150 秒（[:60-77](../../../webrtc/modules/video_coding/rtp_seq_num_only_ref_finder.cc#L60-L77) 附近的注释与循环）。

**⑬ `VideoReceiveStream2::OnCompleteFrame` → `VideoStreamBufferController::InsertFrame`**

[video_receive_stream2.cc:912-928](../../../webrtc/video/video_receive_stream2.cc#L912-L928)：先取 playout delay，再 `buffer_->InsertFrame(std::move(frame))`；若有 `last_continuous_pid` 则 `rtp_video_stream_receiver_.FrameContinuous(...)` —— **解码进度的反馈闭环就是这一行。**

`VideoStreamBufferController::InsertFrame` （[video_stream_buffer_controller.cc:153-177](../../../webrtc/video/video_stream_buffer_controller.cc#L153-L177)）：

1. `buffer_->InsertFrame(...)`（`FrameBuffer`）。
2. 插入成功就 `timing_->OnCompleteFrame({rtp_timestamp, receive_time, last_spatial_layer, was_retransmitted})`。
3. **只有当 `GetTotalNumberOfContinuousTemporalUnits()` 增加时**，才 `timing_->OnContinuousTemporalUnits(...)` 并 `MaybeScheduleFrameForRelease()`。 **这就是「必须等齐依赖」的物理位置。**

`FrameBuffer::InsertFrame`（[frame_buffer.cc:76-125](../../../webrtc/api/video/frame_buffer.cc#L76-L125)）： `ValidReferences` 失败（有前向引用或重复引用）直接丢；`frame->Id() <= 已解码最大 id` 时，只有「关键帧且 RTP 时间戳更新」才 `Clear()`，否则丢弃；缓冲满（`kMaxFramesBuffered = 800`， [video_stream_buffer_controller.cc:46](../../../webrtc/video/video_stream_buffer_controller.cc#L46)）时只有关键帧能进且在进之前 `Clear()`。

**⑭ 为什么丢一个 P 帧，后面几十帧都解不出来**

三段代码串起来就是答案：

1. `FrameBuffer::IsContinuous`（[frame_buffer.cc:187-203](../../../webrtc/api/video/frame_buffer.cc#L187-L203)）：一帧可解码 ⇔ 它的**每个** reference 要么已被解码（`decoded_frame_history_.WasDecoded`），要么在缓冲区里且已被标为 `continuous`。**自己的 `continuous` 完全取决于参考帧。**
2. `FrameBuffer::PropagateContinuity`（[frame_buffer.cc:205-223](../../../webrtc/api/video/frame_buffer.cc#L205-L223)）：从新插入的帧往后单向传播 `continuous`。 **丢了一个 P 帧，链就在那一帧断掉，之后所有引用它的帧永久不连续。**
3. `FrameBuffer::FindNextAndLastDecodableTemporalUnit`（[frame_buffer.cc:225-282](../../../webrtc/api/video/frame_buffer.cc#L225-L282)）：一个 temporal unit 内任一帧的 reference 既不在本 unit、又没被解码过，整个 unit 就 `temporal_unit_decodable = false`。 **temporal unit 是原子单位，一帧不可解则整组不可解**（SVC 下会连累其它空间层）。

所以「花屏几十帧」的机制是：单个包丢失 → NACK 最多重试 `kMaxNackRetries = 100` 次（[nack_requester.cc:39](../../../webrtc/modules/video_coding/nack_requester.cc#L39)、[:253](../../../webrtc/modules/video_coding/nack_requester.cc#L253)）或 NACK 列表超过 `kMaxNackPackets = 1000` 被清空并直接请求关键帧（[:35](../../../webrtc/modules/video_coding/nack_requester.cc#L35)、 [:214-219](../../../webrtc/modules/video_coding/nack_requester.cc#L214-L219)）；在这期间该帧之后的帧全部滞留在 `FrameBuffer` 里，`continuous` 传不下去。等到超时（下面 ⑮）才发 PLI，再等一个关键帧 —— 期间堆积的帧即使后来参考齐了，超过 `kMaxFramesBuffered` 也会被关键帧插入时的 `Clear()` 一次性丢掉。

**恢复需要多久**：下限是「检测超时 + 一个 RTT + 关键帧到达」。超时由 `VideoReceiveStreamTimeoutTracker` 决定，默认值 `kMaxWaitForKeyFrame = 200ms`、 `kMaxWaitForFrame = 3s`（[video_receive_stream2.h:74-75](../../../webrtc/video/video_receive_stream2.h#L74-L75)），并按 `nack.rtp_history_ms` 缩放（`×3` 给 delta 帧，关键帧不缩放），见 `DetermineMaxWaitForFrame`（[video_receive_stream2.cc:218-229](../../../webrtc/video/video_receive_stream2.cc#L218-L229)）。发送侧还有最小关键帧间隔 `kMinKeyframeSendIntervalMs = 300ms` （[encoder_rtcp_feedback.cc:32](../../../webrtc/video/encoder_rtcp_feedback.cc#L32)、限流在 [:64-70](../../../webrtc/video/encoder_rtcp_feedback.cc#L64-L70)）。所以**实测恢复时间约等于 `300ms + RTT + 关键帧编码与传输时间`**；若 PLI 在 300ms 窗口内被吞掉，还要再等一个窗口。

**⑮ 关键帧请求的发出路径**

- 接收侧决定「等不起」：`VideoStreamBufferController::OnTimeout`（[video_stream_buffer_controller.cc:273-285](../../../webrtc/video/video_stream_buffer_controller.cc#L273-L285)） → `receiver_->OnDecodableFrameTimeout(delay)` → `VideoReceiveStream2::OnDecodableFrameTimeout`（[video_receive_stream2.cc:1022-1053](../../../webrtc/video/video_receive_stream2.cc#L1022-L1053)）。它会先过滤：最近 5 秒没包 → `OnStreamInactive()` 不发；已经在收关键帧（`IsReceivingKeyFrame(now)`，[:1214-1225](../../../webrtc/video/video_receive_stream2.cc#L1214-L1225)）不发；有 frame encryption 且不可解密也不发。
- `VideoReceiveStream2::RequestKeyFrame(now)`（[:904-911](../../../webrtc/video/video_receive_stream2.cc#L904-L911)）转发给 `rtp_video_stream_receiver_.RequestKeyFrame()`。
- `RtpVideoStreamReceiver2::RequestKeyFrame()`（[rtp_video_stream_receiver2.cc:965-972](../../../webrtc/video/rtp_video_stream_receiver2.cc#L965-L972)）：按 `config_.rtp.keyframe_method` 选 `rtp_rtcp_->SendPictureLossIndication()`（PLI）或 `SendFullIntraRequest()`（FIR）。枚举定义在 [rtp_rtcp_defines.h:112-115](../../../webrtc/modules/rtp_rtcp/include/rtp_rtcp_defines.h#L112-L115)。
- 大量中间路径会**先缓冲、后统一发**：`RtcpFeedbackBuffer` （[rtp_video_stream_receiver2.cc:210-256](../../../webrtc/video/rtp_video_stream_receiver2.cc#L210-L256)）。 `SendBufferedRtcpFeedback()`（[:242-256](../../../webrtc/video/rtp_video_stream_receiver2.cc#L242-L256)）里 **关键帧请求优先于 NACK**：`if (request_key_frame) {...} else if (!nack_...) {...}` —— 二者互斥，PLI 会吃掉 NACK。
- 发送侧接收：`RTCPReceiver` 触发 `OnReceivedIntraFrameRequest` （[encoder_rtcp_feedback.cc:54-84](../../../webrtc/video/encoder_rtcp_feedback.cc#L54-L84)）→ `video_stream_encoder_->SendKeyFrame()` 或按层 `SendKeyFrame(layers)`（per-layer 需要 field trial `"WebRTC-Video-PerSsrcKeyframes"`，见 [video_send_stream_impl.cc:404](../../../webrtc/video/video_send_stream_impl.cc#L404)）。

**⑯ `FrameDecodeTiming` + `FrameDecodeScheduler`：解耦到达节奏与解码节奏**

`MaybeScheduleFrameForRelease`（[video_stream_buffer_controller.cc:380-423](../../../webrtc/video/video_stream_buffer_controller.cc#L380-L423)）：

- 需要关键帧时走 `ForceKeyFrameReleaseImmediately()`（[:358-378](../../../webrtc/video/video_stream_buffer_controller.cc#L358-L378)）：直接遍历丢到第一个关键帧，**立刻解码，不排期**。
- 否则算 `max_wait = timeout_tracker_.TimeUntilTimeout() - 1ms`（[:397-400](../../../webrtc/video/video_stream_buffer_controller.cc#L397-L400)），保证排期一定早于超时（注释说这是为了消除竞态）。
- 循环调 `decode_timing_.OnFrameBufferUpdated(next_rtp, last_rtp, max_wait, too_many_queued)`；返回 `nullopt` 表示这帧已经太晚 → `DropNextDecodableTemporalUnit()` 后重试（[:402-422](../../../webrtc/video/video_stream_buffer_controller.cc#L402-L422)）。

`FrameDecodeTiming::OnFrameBufferUpdated` （[frame_decode_timing.cc:33-61](../../../webrtc/video/frame_decode_timing.cc#L33-L61)）： `render_time = timing_->RenderTime(rtp, now)`，若 `max_wait <= -kMaxAllowedFrameDelay` 且不是最后一个可解帧 → 返回 `nullopt`（快进丢弃）。返回 `FrameSchedule{latest_decode_time, render_time}`。

`MaxWaitingTime`（[frame_decode_timing.cc:68-91](../../../webrtc/video/frame_decode_timing.cc#L68-L91)）：零播放延迟模式下用 `kZeroPlayoutDelayMinPacing` 做帧间节流（避免把解码器灌爆），否则 `render_time - now - estimated_max_decode_time - render_delay`。 `too_many_frames_queued` 来自 `buffer_->CurrentSize() > kZeroPlayoutDelayMaxDecodeQueueSize`（=8， [video_stream_buffer_controller.cc:54](../../../webrtc/video/video_stream_buffer_controller.cc#L54)、[:353-356](../../../webrtc/video/video_stream_buffer_controller.cc#L353-L356)）。

`TaskQueueFrameDecodeScheduler::ScheduleFrame` （[task_queue_frame_decode_scheduler.cc:42-62](../../../webrtc/video/task_queue_frame_decode_scheduler.cc#L42-L62)）： `PostDelayedHighPrecisionTask`，等待 `latest_decode_time - now`；触发时若 `scheduled_rtp_ != rtp` 说明已被新排期取代 → 跳过。这是**唯一允许「一帧被静默跳过」却不算丢帧的地方**。 `DecodeSynchronizer`（[decode_synchronizer.h:54](../../../webrtc/video/decode_synchronizer.h#L54)，工厂在 [:63](../../../webrtc/video/decode_synchronizer.h#L63)）提供另一种实现：多个接收流的解码排期对齐到同一个 metronome tick，用于音视频/多流同步渲染。

**⑰ 解码：从 `EncodedFrame` 到 `VideoFrame`**

`VideoStreamBufferController::OnFrameReady`（[video_stream_buffer_controller.cc:208-271](../../../webrtc/video/video_stream_buffer_controller.cc#L208-L271)）：坏 render timing 时 `timing_->Reset()` 重算（[:228-235](../../../webrtc/video/video_stream_buffer_controller.cc#L228-L235)）；给每个 frame `SetRenderTime(render_time.ms())`；`timing_->OnDecodableTemporalUnit(...)`； `decode_timing_.SetLastDecodeScheduledTimestamp(now)`； `CombineAndDeleteFrames` 合并 superframe 后 `receiver_->OnEncodedFrame(...)`（[:266](../../../webrtc/video/video_stream_buffer_controller.cc#L266)）。

`VideoReceiveStream2::OnEncodedFrame`（[video_receive_stream2.cc:972-1019](../../../webrtc/video/video_receive_stream2.cc#L972-L1019)）在 `network_sequence_checker_` 上算好 `keyframe_request_is_due`、VP8 QP，然后 `decode_queue_->PostTask(...)`（[video_receive_stream2.cc:990](../../../webrtc/video/video_receive_stream2.cc#L990)）切到 decode 线程（`RTC_DCHECK_RUN_ON(&decode_sequence_checker_)`）。

`HandleEncodedFrameOnDecodeQueue`（[video_receive_stream2.cc:1058-1108](../../../webrtc/video/video_receive_stream2.cc#L1058-L1108)）：必要时创建/注销 external decoder，`DecodeAndMaybeDispatchEncodedFrame` （[:1110](../../../webrtc/video/video_receive_stream2.cc#L1110)）， `WEBRTC_VIDEO_CODEC_OK_REQUEST_KEYFRAME` 会置 `force_request_key_frame`（[video_receive_stream2.cc:1086-1095](../../../webrtc/video/video_receive_stream2.cc#L1086-L1095)）。

`VideoReceiver2::Decode`（[video_receiver2.cc:113-123](../../../webrtc/modules/video_coding/video_receiver2.cc#L113-L123)）按 payload type 取 `VCMGenericDecoder` 后 `decoder->Decode(*frame, clock_->CurrentTime())`。 `VCMGenericDecoder::Decode`（[generic_decoder.cc:324-372](../../../webrtc/modules/video_coding/generic_decoder.cc#L324-L372)）先把 `FrameInfo`（含 `ntp_time_ms`、`packet_infos`、`render_time`、`decode_start`） `callback_->Map(std::move(frame_info))` 存进一个**只有 10 个槽**的队列（`kDecoderFrameMemoryLength = 10`，[:50](../../../webrtc/modules/video_coding/generic_decoder.cc#L50)、[:262-277](../../../webrtc/modules/video_coding/generic_decoder.cc#L262-L277)），再调 `decoder_->Decode(frame, render_time_ms)`。

`VCMDecodedFrameCallback::Decoded`（[generic_decoder.cc:118-255](../../../webrtc/modules/video_coding/generic_decoder.cc#L118-L255)）用 `decodedImage.rtp_timestamp()` 把 `FrameInfo` 找回来，然后**逐项回填**： `set_ntp_time_ms`（[:147](../../../webrtc/modules/video_coding/generic_decoder.cc#L147)）、 `set_packet_infos`、`set_rotation`、`set_color_space`、`set_render_parameters`、 `set_processing_time`、`set_timestamp_us = render_time`、`set_content_type`。最后 `receive_callback_->OnFrameToRender(...)`（[:242-247](../../../webrtc/modules/video_coding/generic_decoder.cc#L242-L247)）。

`VideoStreamDecoder::OnFrameToRender`（[video_stream_decoder2.cc:52-59](../../../webrtc/video/video_stream_decoder2.cc#L52-L59)）只做两件事：更新统计 + `incoming_video_stream_->OnFrame(arguments.video_frame)`。 `incoming_video_stream_` 要么是 `IncomingVideoStream`（prerenderer smoothing，开启条件 `config_.enable_prerenderer_smoothing`，[video_receive_stream2.cc:399-405](../../../webrtc/video/video_receive_stream2.cc#L399-L405)），要么直接是 `VideoReceiveStream2` 自己（`OnFrame` 在 [:830](../../../webrtc/video/video_receive_stream2.cc#L830)）。

**⑱ `VCMTiming`：时钟基准在哪里**

`RenderTime(rtp_timestamp, now)`（[timing.cc:197-212](../../../webrtc/modules/video_coding/timing/timing.cc#L197-L212)）：低延迟渲染模式直接返回 `Timestamp::Zero()`（表示「尽快」）；否则 `video_jitter_timing_->LocalTime(rtp)` + `clamp(current_delay, min_playout_delay, max_playout_delay)`。 **注意 `LocalTime()` 返回的是本地时钟基准下的时间**，由 `TimestampExtrapolator` 从「RTP 时间戳 + 本地收包时刻」拟合得到（[video/timing/default_video_jitter_timing.h:28](../../../webrtc/video/timing/default_video_jitter_timing.h#L28)）。 **接收侧的 render time 用本地时钟，不依赖发送侧 NTP。** 发送侧的 NTP 只在 `ntp_time_ms` 与 `VideoSendTiming` 里作为「端到端时延统计」使用 —— `VCMDecodedFrameCallback` 用 `ntp_offset_` 把远端时间戳折成本地时间（[generic_decoder.cc:60](../../../webrtc/modules/video_coding/generic_decoder.cc#L60)、[:175-183](../../../webrtc/modules/video_coding/generic_decoder.cc#L175-L183)）。

---

## handoff

### H7：音画同步的时钟基准

同步逻辑在 `RtpStreamsSynchronizer`（视频侧持有，音频侧被注册进来）与 `StreamSynchronization`（纯算法）。

**共同的时钟基准是「RTP 时间戳 ↔ NTP」的线性映射，不是本地时钟。**

1. 每个 `Syncable` 交出 `Syncable::Info` （结构在 [call/syncable.h](../../../webrtc/call/syncable.h)）： `capture_time_ntp` / `capture_time_rtp`（来自**最近一个 RTCP SR**）、 `latest_received_capture_rtp_timestamp`、`latest_receive_time`（本地收包时刻）、`current_delay`。视频侧实现在 [video_receive_stream2.cc:943-951](../../../webrtc/video/video_receive_stream2.cc#L943-L951)：它转调 [rtp_video_stream_receiver2.cc:478-497](../../../webrtc/video/rtp_video_stream_receiver2.cc#L478-L497)，后者从 `rtp_rtcp_->GetSenderReportStats()` 取 SR，**没有 SR 就返回 `nullopt`**（同步直接不可用）。音频侧对应物在 `AudioReceiveStreamImpl::GetInfo()` （[audio_receive_stream.cc:394](../../../webrtc/audio/audio_receive_stream.cc#L394)）。
2. 两条流各自维护一个 `RtpToNtpEstimator` （[stream_synchronization.h](../../../webrtc/video/stream_synchronization.h) 的 `Measurements::rtp_to_ntp`），由 `UpdateMeasurements`（[rtp_streams_synchronizer2.cc:37-44](../../../webrtc/video/rtp_streams_synchronizer2.cc#L37-L44)）逐次喂 SR。
3. `ComputeRelativeDelay`（[stream_synchronization.cc:35-63](../../../webrtc/video/stream_synchronization.cc#L35-L63)）：

   ```
   relative_delay_ms = video.latest_receive_time_ms - audio.latest_receive_time_ms
                     - (video_last_capture_ms - audio_last_capture_ms)
   ```

   **`latest_receive_time` 是本地的，`capture_time` 是 NTP 域换算出来的**—— 一个式子里混了两个时钟域，这是理解这段代码最容易卡住的地方。绝对值超过 `kMaxDeltaDelayMs = 10000` 直接判失败（[:22-26](../../../webrtc/video/stream_synchronization.cc#L22-L26)）。
4. `ComputeDelays`（[stream_synchronization.cc:65-172](../../../webrtc/video/stream_synchronization.cc#L65-L172)）： `current_diff = current_video_delay - current_audio_delay + relative_delay_ms`，经 `kFilterLength = 4` 滑动平均，`< kMinDeltaMs = 30` 不动，步长 `diff/2` 再 clamp 到 `kMaxChangeMs = 80`。规则是「优先调延迟小的那一侧」「一次只改一个」「视频延迟不得低于 `base_target_delay_ms_`」。
5. 结果落到 `SetMinimumPlayoutDelay`（[rtp_streams_synchronizer2.cc:167-174](../../../webrtc/video/rtp_streams_synchronizer2.cc#L167-L174)）；设置失败就 `ReduceAudioDelay()` / `ReduceVideoDelay()`（各降 10%， [stream_synchronization.cc:188-194](../../../webrtc/video/stream_synchronization.cc#L188-L194)）。视频侧落地在 `UpdatePlayoutDelays`（[video_receive_stream2.cc:1227-1276](../../../webrtc/video/video_receive_stream2.cc#L1227-L1276)）： `frame_minimum_playout_delay_` / `base_minimum_playout_delay_` / `syncable_minimum_playout_delay_` **取最大值**，且 `frame_maximum_playout_delay_` 可以反过来压制它。

**给 09 的契约**：09 只需保证 `AudioReceiveStreamImpl::GetInfo()` 填对 `capture_time_ntp/rtp` 与 `latest_receive_time`，并实现 `SetMinimumPlayoutDelay`。 `GetPlayoutRtpTimestamp()` / `SetEstimatedPlayoutNtpTimestamp()` 在视频侧是 `RTC_DCHECK_NOTREACHED()`（[video_receive_stream2.cc:956](../../../webrtc/video/video_receive_stream2.cc#L956)、 [video_receive_stream2.cc:960-962](../../../webrtc/video/video_receive_stream2.cc#L960-L962)）—— 视频只做「被同步」，不做「主导同步」。

### H5 / H6 / H8 接口点

| handoff | 上游给的 | 本文接手的符号 | 注意 |
| --- | --- | --- | --- |
| H5（06→08） | 已 demux 的 `RtpPacketReceived`、header extension 已解出 | `RtpVideoStreamReceiver2::OnRtpPacket`（[:935](../../../webrtc/video/rtp_video_stream_receiver2.cc#L935)） | SSRC→stream 的映射在 `RtpDemuxer` 完成，本类只认单流 |
| H6（07→08） | `BitrateAllocationUpdate` | `VideoSendStreamImpl::OnBitrateUpdated`（[:889](../../../webrtc/video/video_send_stream_impl.cc#L889)）→ `VideoStreamEncoderImpl::OnBitrateUpdated` | `target == 0` 表示挂起，不是「0 码率编码」 |
| H8（12→08） | `frame_transformer` | `OnAssembledFrame` 里的 `frame_transformer_delegate_->TransformFrame`（[:1142-1143](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1142-L1143)） | **解密在 `RtpFrameReferenceFinder` 之前**（`buffered_frame_decryptor_` 分支在 [:1140-1141](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1140-L1141)），所以解密后的帧才会进 ref finder |

---

## 读源码时的坑

**坑 1：`video_coding::JitterBuffer` 这个名字在 2026 的 main 上已经不存在了。**

任务书与很多旧文档都提 `modules/video_coding/jitter_buffer.cc` 与「JitterBuffer 何时决定请求关键帧」。实际 `find . -name '*jitter*'` 只能找到 `pc/jitter_buffer_delay.{h,cc}`（那只是 API 层的延迟设置）， `modules/video_coding/timing/` 下只有 `timing.{h,cc}` 和 `decode_time_percentile_filter.{h,cc}`。现在的「抖动缓冲」是三件套拼起来的： `PacketBuffer`（包级，[packet_buffer.h:32](../../../webrtc/modules/video_coding/packet_buffer.h#L32)）+ `FrameBuffer`（帧级依赖与连续性，[frame_buffer.h:33](../../../webrtc/api/video/frame_buffer.h#L33)）+ `VCMTiming`/`FrameDecodeTiming`（延迟与排期）。 `FrameBuffer` 甚至搬到了 `api/video/` 下面。**按老文件名找代码会一无所获。**

**坑 2：`SendKeyFrame()` 不会立刻产生关键帧，`ReconfigureEncoder()` 也不在主线程。**

`VideoStreamEncoderImpl::SendKeyFrame`（[video_stream_encoder.cc:2540-2580](../../../webrtc/video/video_stream_encoder.cc#L2540-L2580)）如果不在 `encoder_queue_` 上，做的就是 `PostTask`；真正的动作只是把 `next_frame_types_` 里对应项改成 `kVideoFrameKey`。**下一帧 `EncodeVideoFrame` 把它当参数传给 `encoder_->Encode`，编码完再统一清回 `kVideoFrameDelta`**（[:2527-2529](../../../webrtc/video/video_stream_encoder.cc#L2527-L2529)）。所以从收到 PLI 到真正出关键帧，中间还要等一帧，且这一帧可能被 `FrameDropper` 丢掉 —— 丢了就再等一帧。同理 `ReconfigureEncoder()` 里既有 `encoder_queue_` 上的逻辑（`InitEncode`、`rate_allocator_`），也有 `worker_queue_->PostTask` 回写 `VideoSourceSinkController` 的段落（[video_stream_encoder.cc:1534-1553](../../../webrtc/video/video_stream_encoder.cc#L1534-L1553)）， **两个线程的写入顺序不受同一个锁保护。**

**坑 3：`OnEncodedImage` 不在 `encoder_queue_` 上，而它调用的 `sink_->OnEncodedImage` 却要求 network thread。**

`VCMEncodedFrameCallback` 的回调线程由编码器实现决定（`EncodeVideoFrame` 的注释在 [video_stream_encoder.cc:2697-2702](../../../webrtc/video/video_stream_encoder.cc#L2697-L2702) 讲得很直白）。 `VideoStreamEncoderImpl::OnEncodedImage` 因此**不能**假设自己在任何一条 WebRTC 队列上，它把所有需要 `encoder_queue_` 的事都 post 到 `encoder_queue_`（[:2649-2655](../../../webrtc/video/video_stream_encoder.cc#L2649-L2655)），把 `sink_->OnEncodedImage` post 到 `worker_queue_`（[:1869-1877](../../../webrtc/video/video_stream_encoder.cc#L1869-L1877)）。 `VideoSendStreamImpl::OnEncodedImage` 那里的 `RTC_DCHECK_RUN_ON(&thread_checker_)`（[:861](../../../webrtc/video/video_send_stream_impl.cc#L861)）只有靠这次 post 才成立。**在 `OnEncodedImage` 里直接读 `send_codec_`/`encoder_` 就是数据竞争**—— 代码里唯一直接的证据是注释本身（[:2645-2646](../../../webrtc/video/video_stream_encoder.cc#L2645-L2646)）：「Post a task because `send_codec_` requires `encoder_queue_` lock」。

**坑 4：H.264 的帧依赖根本不来自 `frame_num`。**

任务直觉是「`RtpFrameReferenceFinder` 处理 VP8/VP9 的 picture id、H.264 的 frame_num」。但 [rtp_frame_reference_finder.cc:71-118](../../../webrtc/modules/video_coding/rtp_frame_reference_finder.cc#L71-L118) 的 switch 只显式处理 VP8/VP9/Generic，**`kVideoCodecH264` 落到 `default:` 走 `RtpSeqNumOnlyRefFinder`**。 H.264 的「帧依赖」在这里被简化成「同一 GoP 内所有更早的帧」， GoP 边界由关键帧的 `last_seq_num` 决定（[rtp_seq_num_only_ref_finder.cc:58-90](../../../webrtc/modules/video_coding/rtp_seq_num_only_ref_finder.cc#L58-L90) 附近）。这就是为什么 H.264 丢包后的恢复比 VP8 更「成片」：**一个 GoP 就是一个原子单位。** H.264 真正需要额外处理的是参数集：`H264SpsPpsTracker::CopyAndFixBitstream` 缺 SPS/PPS 时返回 `kRequestKeyframe`（[h264_sps_pps_tracker.h:29](../../../webrtc/modules/video_coding/h264_sps_pps_tracker.h#L29)、调用点 [rtp_video_stream_receiver2.cc:892-909](../../../webrtc/video/rtp_video_stream_receiver2.cc#L892-L909)）。

**坑 5：SVC 的表示方式有两套，且新旧混用至今。**

`VideoCodec`（[video_codec.h:122-128](../../../webrtc/api/video_codecs/video_codec.h#L122-L128)）现在同时有 `GetScalabilityMode()/SetScalabilityMode()` 和传统的 `VP8().numberOfTemporalLayers` / `VP9().numberOfSpatialLayers`。 `VideoStreamEncoderImpl::ReconfigureEncoder` 里算 `num_layers` 的代码就是混用的活化石（[video_stream_encoder.cc:1661-1680](../../../webrtc/video/video_stream_encoder.cc#L1661-L1680)）： VP8/VP9/H264 读 legacy 字段，AV1/H265 读 `ScalabilityMode`。仓库自己的 rules 明确要求「先查 `GetScalabilityMode()` 再回退 legacy 字段」，并且改空间层数时必须同步 `SetScalabilityMode(LimitNumSpatialLayers(...))` （[check-scalability-mode-before-legacy-codec-structs.md:8](../../../webrtc/knowledge_base/rules/modules/check-scalability-mode-before-legacy-codec-structs.md#L8)、 [use-scalability-mode-helpers-over-switch.md:8](../../../webrtc/knowledge_base/rules/modules/use-scalability-mode-helpers-over-switch.md#L8)）。工具函数都在 [scalability_mode_util.h:34-57](../../../webrtc/modules/video_coding/svc/scalability_mode_util.h#L34-L57)。各 codec 的 SVC 能力差别很大：

| codec | SVC 支持 | 证据 |
| --- | --- | --- |
| VP8 | 只有 `L1T1 / L1T2 / L1T3`（**仅时间层，无空间层**） | [vp8_scalability.h:18-20](../../../webrtc/modules/video_coding/codecs/vp8/vp8_scalability.h#L18-L20) |
| VP9 | 完整空间+时间层，配置由 `GetVp9SvcConfig` 生成并在超限时 `LimitNumSpatialLayers` | [svc_config.cc:175-215](../../../webrtc/modules/video_coding/codecs/vp9/svc_config.cc#L175-L215) |
| AV1 | `SetAv1SvcConfig`，同样先读 `GetScalabilityMode()` 再限制层数 | [av1_svc_config.cc:77-114](../../../webrtc/modules/video_coding/codecs/av1/av1_svc_config.cc#L77-L114) |
| H.264 | **只有时间层**，`ScalabilityModeFromTemporalLayers` 只产出 `L1T1/T2/T3` | [h264_encoder_impl.cc:136-147](../../../webrtc/modules/video_coding/codecs/h264/h264_encoder_impl.cc#L136-L147) |

工厂侧：`VideoEncoderFactory` 的 `GetSupportedFormats` / `QueryCodecSupport` / `Create` （[video_encoder_factory.h:75-108](../../../webrtc/api/video_codecs/video_encoder_factory.h#L75-L108)）， `VideoDecoderFactory` 对应在 [video_decoder_factory.h:39-67](../../../webrtc/api/video_codecs/video_decoder_factory.h#L39-L67)。「v2」编码器 API（buffer 抽象）见 [video_encoder_api_v2.md:9](../../../webrtc/api/video_codecs/g3doc/video_encoder_api_v2.md#L9)， **它与 legacy `VideoEncoder` 并存，`VideoStreamEncoder` 目前用的仍是 legacy 接口** （`encoder_->Encode/InitEncode/SetRates`）。

**坑 6：`RTC_DCHECK_RUN_ON` 在 release 构建里是空操作，「哪条线程」只能靠读构造函数。**

本链路的关键线程事实都得从构造处反推：

- `VideoSendStreamImpl`、`RtpVideoSender`、`VideoReceiveStream2` 的 `network_queue_` 都是 `TaskQueueBase::Current()`（[video_send_stream_impl.cc:425](../../../webrtc/video/video_send_stream_impl.cc#L425)），而 `Call::CreateVideoSendStream` 断言自己在 `network_thread_`（[call.cc:987](../../../webrtc/call/call.cc#L987)），所以三者共用 **Call 的 network thread**。
- `VideoStreamEncoderImpl` 的 `worker_queue` 也是同一个 network thread，`encoder_queue_` 是新建的 `"VideoEncoderQueue"`（[video_send_stream_impl.cc:322-325](../../../webrtc/video/video_send_stream_impl.cc#L322-L325)）。
- 接收侧 `decode_sequence_checker_` 是 `SequenceChecker::kDetached`（[video_receive_stream2.cc:242](../../../webrtc/video/video_receive_stream2.cc#L242)），真正的线程是 `decode_queue_`（`"VideoDecoderQueue"`，[:298-300](../../../webrtc/video/video_receive_stream2.cc#L298-L300)）。
- `VideoStreamBufferController` 的名字叫 worker，但传进去的是 `call->network_thread()` （[video_receive_stream2.cc:201](../../../webrtc/video/video_receive_stream2.cc#L201)）， **名字和线程对不上**。

**坑 7：`FrameCadenceAdapter` 的 `queue_overload` 在 VSync 模式下永远是 `false`。**

零赫兹模式与 VSync 模式对 `queue_overload` 的处理不一样： `VSyncEncodeAdapterMode` 明确写 `callback_->OnFrame(post_time, /*queue_overload=*/false, frame)` （[frame_cadence_adapter.cc:829](../../../webrtc/video/frame_cadence_adapter.cc#L829)），而 `FrameCadenceAdapterImpl::OnFrame` 的计数判断（[:945-949](../../../webrtc/video/frame_cadence_adapter.cc#L945-L949)）在 passthrough / zero-hertz 下才起作用。所以「打开 metronome 之后 `frames_dropped_by_encoder_queue` 突然归零」不是 bug，是这条路径根本不会置位。相应地 `VideoStreamEncoderImpl::OnFrame` 里 `last_captured_timestamp_` 的更新被挪到了「真的往下传」的分支（注释在 [video_stream_encoder.cc:1972-1976](../../../webrtc/video/video_stream_encoder.cc#L1972-L1976)），否则同一毫秒内排队的第二帧会被误判成重复时间戳丢掉。

---

## 必答题：30 帧进、15 帧出，帧在哪几层消失

一个 1280x720@30fps 的流，源端开始 30 帧/秒，最终编码器只产出约 15 帧/秒，削减点按链路顺序：

| # | 环节 | 判据 | DropReason / 上报字段 |
| --- | --- | --- | --- |
| 1 | source 端限帧 | `VideoSinkWants::max_framerate_fps = min(restrictions.max_frame_rate, frame_rate_upper_limit_)`（[video_source_sink_controller.cc:179-192](../../../webrtc/video/video_source_sink_controller.cc#L179-L192)） | 不计入编码器统计，camera 层自己丢 |
| 2 | cadence adapter | zero-hertz 模式只对 screen share 生效；VSync 模式按 metronome tick 批量下发，**不丢只改节奏** | — |
| 3 | 坏时间戳 | `ntp_time_ms <= last_captured_timestamp_`（[video_stream_encoder.cc:1947](../../../webrtc/video/video_stream_encoder.cc#L1947)） | `frames_dropped_by_bad_timestamp`（[stats.md:93](../../../webrtc/video/g3doc/stats.md#L93)） |
| 4 | 队列过载 / cwnd 推回 | `queue_overload` 或 `cwnd_frame_drop_interval_` 命中（[:1969-1971](../../../webrtc/video/video_stream_encoder.cc#L1969-L1971)） | `frames_dropped_by_encoder_queue` / `frames_dropped_by_congestion_window`（[stats.md:95-99](../../../webrtc/video/g3doc/stats.md#L95-L99)） |
| 5 | 映射队列过深 | `pending_mapped_frames_.size() > 10`（[:2158-2163](../../../webrtc/video/video_stream_encoder.cc#L2158-L2163)） | `kEncoderQueue` |
| 6 | 像素/码率不匹配 | `DropDueToSize`：低于编码器 `min_start_bitrate_bps`，或 <300kbps 且 >QVGA、<500kbps 且 >VGA（[:2910-2941](../../../webrtc/video/video_stream_encoder.cc#L2910-L2941)） | `kEncoderQueue` |
| 7 | 编码器挂起 | `EncoderPaused()`：`encoder_target == 0`（[:2014-2022](../../../webrtc/video/video_stream_encoder.cc#L2014-L2022)、[:2303](../../../webrtc/video/video_stream_encoder.cc#L2303)） | `kEncoderQueue`（只留一帧 pending） |
| 8 | **漏桶丢帧** | `FrameDropper::DropFrame()`，前提 `!force_disable_frame_dropper_ && !has_trusted_rate_controller`（[:2326-2330](../../../webrtc/video/video_stream_encoder.cc#L2326-L2330)） | `frames_dropped_by_rate_limiter`（[stats.md:108](../../../webrtc/video/g3doc/stats.md#L108)） |
| 9 | 编码器内部丢 | 编码器通过 `OnFrameDropped` 回调上报，`pending_frame_drops_` 只能晚一帧生效（[:2774-2793](../../../webrtc/video/video_stream_encoder.cc#L2774-L2793)、[:2764-2768](../../../webrtc/video/video_stream_encoder.cc#L2764-L2768)） | `frames_dropped_by_encoder` |

30 → 15 最典型的组合是 **#8 漏桶**：`DropFrame()` 的 `drop_ratio_` 收敛后「每保留一帧前先连丢一帧」（[frame_dropper.cc:176-245](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L176-L245)），正好把 30fps 压到 15fps 而保持码率不超。所以**「送进去 30 帧只出 15 帧」不是某个单一开关，而是漏桶按 `target_bitrate / input_framerate` 的预算主动降帧；上限由 `max_framerate_` 与 source 端 Wants 兜住。** `frames_dropped_by_rate_limiter` 与 `frames_encoded` 的比值就是最直接的证据。

注意 #8 会被两个条件整体关掉：`"WebRTC-FrameDropper"` field trial 为 `Disabled`，或（多时间层 + 屏幕共享）（[video_stream_encoder.cc:1684-1689](../../../webrtc/video/video_stream_encoder.cc#L1684-L1689)）；以及硬件编码器声明 `has_trusted_rate_controller`（[video_encoder.h:219](../../../webrtc/api/video_codecs/video_encoder.h#L219)）时由编码器自己管。
