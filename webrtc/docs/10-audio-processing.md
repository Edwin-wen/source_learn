---
doc_id: 10-audio-processing
title: 音频前处理（APM）
owner: audio-processing
status: done
confidence: high
generated_at: 2026-12-14
---

# 音频前处理（APM）

> 仓库 `/home/edwin/SourceCode/webrtc`（main, commit 66bfea4895）。
> 范围：`modules/audio_processing/`（87,331 行，占 modules 的 21%）+ `modules/audio_device/`（29,232 行）。
> 所有行号经 `grep -n` / `read` 确认。

## 一句话定位

APM 把 ADM 送上来的 10 ms PCM 变成可编码的语音：**HPF → 电平调整 → AEC3（含延迟对齐）→ NS → AGC → 后滤波**。
它还需要一路**远端参考信号**（render/reverse stream）喂 AEC3。**ADM 搬 PCM，APM 算 PCM，两件事。**

## 主时序图

```mermaid
sequenceDiagram
    participant HAL as 声卡（Pulse/ALSA/CoreAudio）
    participant ADM as AudioDeviceModule
    participant BUF as AudioDeviceBuffer
    participant AT as AudioTransportImpl
    participant APM as AudioProcessingImpl
    participant AEC3 as EchoCanceller3

    Note over HAL,AEC3: 线程A = ADM 录音线程
    HAL->>ADM: 10ms PCM(int16 交织)
    ADM->>BUF: DeliverRecordedData()
    BUF->>AT: RecordedDataIsAvailable(total_delay_ms)
    AT->>APM: set_stream_delay_ms() → ProcessStream()
    Note over APM: mutex_capture_ → ProcessCaptureStreamLocked
    APM->>AEC3: AnalyzeCapture(仅饱和检测)
    APM->>APM: HPF→分带→NS-Analyze→AGC1-Analyze
    APM->>AEC3: ProcessCapture(真正消回声)
    APM->>APM: NS-Process→AGC1→合带→AGC2
    APM-->>AT: 处理完 PCM

    Note over HAL,AEC3: 线程B = ADM 放音线程
    HAL->>ADM: 要 10ms 播放数据
    ADM->>BUF: RequestPlayoutData()
    BUF->>AT: NeedMorePlayData()
    AT->>AT: mixer_->Mix(混所有接收流)
    AT->>APM: ProcessReverseStream()
    Note over APM: mutex_render_ → ProcessRenderStreamLocked
    APM->>AEC3: AnalyzeRender(只写队列)
```

**`AnalyzeRender` 与 `ProcessCapture` 在两个线程跑，无直接调用**，只通过 AEC3 内部 `SwapQueue` 通信。这是理解 AEC3 的第一道坎。

## 关键数据结构

| 类/结构体 | 所在文件:行 | 作用 |
|---|---|---|
| `AudioProcessing::Config` | [audio_processing.h:136](../../../webrtc/api/audio/audio_processing.h#L136) | 全部子模块开关，**默认全关** |
| `AudioProcessing` | [audio_processing.h:120](../../../webrtc/api/audio/audio_processing.h#L120) | 纯虚接口（api/ 层） |
| `AudioProcessingImpl` | [audio_processing_impl.h:61](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L61) | 唯一实现，持两把锁 |
| `Submodules` | [audio_processing_impl.h:375](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L375) | 子模块 `unique_ptr` 集合 |
| `SubmoduleStates` | [audio_processing_impl.h:200](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L200) | 决定要不要分带/合带 |
| `ApmConstants` | [audio_processing_impl.h:422](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L422) | field trial 决定的常量 |
| `AudioBuffer` | [audio_buffer.h:36](../../../webrtc/modules/audio_processing/audio_buffer.h#L36) | 帧容器，全带/分带双视图 |
| `HighPassFilter` | [high_pass_filter.h:24](../../../webrtc/modules/audio_processing/high_pass_filter.h#L24) | 三级级联双二阶高通 |
| `EchoCanceller3` | [echo_canceller3.h:94](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.h#L94) | AEC3 门面，实现 `EchoControl` |
| `BlockProcessor` | [block_processor.cc:239](../../../webrtc/modules/audio_processing/aec3/block_processor.cc#L239) | AEC3 调度中枢 |
| `RenderDelayBuffer` | [render_delay_buffer.h:26](../../../webrtc/modules/audio_processing/aec3/render_delay_buffer.h#L26) | 环形缓冲，按延迟读参考 |
| `EchoPathDelayEstimator` | [echo_path_delay_estimator.h:32](../../../webrtc/modules/audio_processing/aec3/echo_path_delay_estimator.h#L32) | 匹配滤波出 `DelayEstimate` |
| `MatchedFilter` | [matched_filter.h:92](../../../webrtc/modules/audio_processing/aec3/matched_filter.h#L92) | 多滞后互相关 |
| `Subtractor` | [subtractor.h:40](../../../webrtc/modules/audio_processing/aec3/subtractor.h#L40) | coarse+refined 两级自适应 FIR |
| `AdaptiveFirFilter` | [adaptive_fir_filter.h:98](../../../webrtc/modules/audio_processing/aec3/adaptive_fir_filter.h#L98) | 分块频域自适应滤波 |
| `EchoRemover` | [echo_remover.cc:150](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L150) | 线性输出接管为非线性抑制 |
| `SuppressionGain` | [suppression_gain.cc:385](../../../webrtc/modules/audio_processing/aec3/suppression_gain.cc#L385) | 算抑制增益 `G` |
| `ComfortNoiseGenerator` | [comfort_noise_generator.cc:152](../../../webrtc/modules/audio_processing/aec3/comfort_noise_generator.cc#L152) | 抑制后补舒适噪声 |
| `AecState` | [aec_state.h:45](../../../webrtc/modules/audio_processing/aec3/aec_state.h#L45) | 收敛判决 |
| `GainController2` | [gain_controller2.h:37](../../../webrtc/modules/audio_processing/gain_controller2.h#L37) | AGC2 门面 |
| `AgcManagerDirect` | [agc_manager_direct.h:42](../../../webrtc/modules/audio_processing/agc/agc_manager_direct.h#L42) | AGC1 模拟增益 |
| `NoiseSuppressor` | [noise_suppressor.h:33](../../../webrtc/modules/audio_processing/ns/noise_suppressor.h#L33) | NS，每通道一个 `ChannelState` |
| `CaptureLevelsAdjuster` | [capture_levels_adjuster.cc:61](../../../webrtc/modules/audio_processing/capture_levels_adjuster/capture_levels_adjuster.cc#L61) | AEC 前后电平缩放 |
| `AudioDeviceModuleImpl` | [audio_device_impl.h:30](../../../webrtc/modules/audio_device/audio_device_impl.h#L30) | ADM 门面+平台选择 |
| `AudioTransportImpl` | [audio_transport_impl.h:33](../../../webrtc/audio/audio_transport_impl.h#L33) | **ADM↔APM 接缝** |

## 逐步走查

### 0. 先读公开接口

`modules/audio_processing/include/audio_processing.h` 只有 18 行，是纯转发（[audio_processing.h:18](../../../webrtc/modules/audio_processing/include/audio_processing.h#L18)）。真正要读 `api/audio/audio_processing.h`。

**APM 出厂全关**（[audio_processing_unittest.cc:1225-1231](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L1225-L1231)）：

```cpp
TEST_F(ApmTest, AllProcessingDisabledByDefault) {
  EXPECT_FALSE(config.echo_canceller.enabled);
  EXPECT_FALSE(config.high_pass_filter.enabled);
  EXPECT_FALSE(config.gain_controller1.enabled);
  EXPECT_FALSE(config.noise_suppression.enabled);
}
```

所以"APM 做了什么"取决于谁 `ApplyConfig`——原生链路里是 `WebRtcVoiceEngine::ApplyOptions`（[webrtc_voice_engine.cc:631](../../../webrtc/media/engine/webrtc_voice_engine.cc#L631)）。

### 1. render 腿：只写队列，不做 DSP

入口在放音线程：`RequestPlayoutData`（[audio_device_buffer.cc:337](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L337)）→ `NeedMorePlayData`（[audio_transport_impl.cc:197](../../../webrtc/audio/audio_transport_impl.cc#L197)）：

```cpp
  mixer_->Mix(nChannels, &mixed_frame_);   // 混所有接收流
  if (audio_processing_) {
    const auto error = ProcessReverseAudioFrame(audio_processing_, &mixed_frame_);
```

**AEC3 拿到的参考 = 扬声器实际会播放的混音结果**，不是某一路独立接收流。

`ProcessReverseStream`（[audio_processing_impl.cc:1532](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1532)）加 `mutex_render_`。注意 `mutex_render_` 声明为 `RTC_ACQUIRED_BEFORE(mutex_capture_)`（[audio_processing_impl.h:361](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L361)），锁序固定，防死锁。

`ProcessRenderStreamLocked`（[audio_processing_impl.cc:1605](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1605)）只有 5 步：`HandleRenderRuntimeSettings`（[audio_processing_impl.cc:1608](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1608)）→ `render_pre_processor`（[audio_processing_impl.cc:1611](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1611)）→ `QueueNonbandedRenderAudio`（[audio_processing_impl.cc:1615](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1615)）→ 分带+`QueueBandedRenderAudio`（[audio_processing_impl.cc:1617](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1617)）→ **`AnalyzeRender`**（[audio_processing_impl.cc:1628](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1628)）→ 合带（[audio_processing_impl.cc:1632](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1632)）。

`AnalyzeRender` 只有一行 `render_writer_->Insert(render)`（[echo_canceller3.cc:816](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L816)）。`Insert`（[echo_canceller3.cc:689](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L689)）末尾是 `render_transfer_queue_->Insert(...)`——**两个线程唯一的耦合点**。

### 2. capture 腿入口

ADM 先算好总延迟（[audio_device_buffer.cc:326-330](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L326-L330)）：

```cpp
  uint32_t total_delay_ms = play_delay_ms_ + rec_delay_ms_;
  int32_t res = audio_transport_cb_->RecordedDataIsAvailable(
      rec_buffer_.data(), frames, bytes_per_frame, rec_channels_,
      rec_sample_rate_, total_delay_ms, 0, 0, typing_status_,
```

`ProcessCaptureFrame`（[audio_transport_impl.cc:58](../../../webrtc/audio/audio_transport_impl.cc#L58)）调 `set_stream_delay_ms` + `ProcessAudioFrame`。`ProcessStream` float 版在 [audio_processing_impl.cc:926](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L926)。

### 3. 【核心】`ProcessCaptureStreamLocked` 精确顺序

位置 [audio_processing_impl.cc:1237-1513](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1237-L1513)。capture 线程，持 `mutex_capture_`。

> **没有 `RTC_DCHECK_RUN_ON(&sequence_checker_)`**。全目录 `grep -rn sequence_checker_ modules/audio_processing/` **零命中**。APM 用互斥锁而非序列检查，线程约束写在头文件注解 `RTC_EXCLUSIVE_LOCKS_REQUIRED(mutex_capture_)`（[audio_processing_impl.h:305](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L305)）。

| # | 行号 | 调用 |
|---|---|---|
| 1 | [audio_processing_impl.cc:1238](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1238) | `EmptyQueuedRenderAudioLocked()` |
| 2 | [audio_processing_impl.cc:1239](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1239) | `HandleCaptureRuntimeSettings()` |
| 3 | [audio_processing_impl.cc:1240](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1240) | `DenormalDisabler`（关 FTZ/DAZ） |
| 4 | [audio_processing_impl.cc:1249-1254](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1249-L1254) | `high_pass_filter->Process(buf,false)` **全带** |
| 5 | [audio_processing_impl.cc:1256-1266](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1256-L1266) | `capture_levels_adjuster->ApplyPreLevelAdjustment()` |
| 6 | [audio_processing_impl.cc:1268-1279](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1268-L1279) | `capture_input_rms_.Analyze()` + 直方图 |
| 7 | [audio_processing_impl.cc:1286-1310](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1286-L1310) | 算 `echo_path_gain_change` |
| 8 | [audio_processing_impl.cc:1309](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1309) | **`echo_controller->AnalyzeCapture()`**（只饱和检测） |
| 9 | [audio_processing_impl.cc:1313](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1313) | `agc_manager->AnalyzePreProcess()` |
| 10 | [audio_processing_impl.cc:1321](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1321) | `gain_controller2->Analyze()` |
| 11 | [audio_processing_impl.cc:1329](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1329) | `SplitIntoFrequencyBands()` |
| 12 | [audio_processing_impl.cc:1339](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1339) | `set_num_channels(1)`（非多声道 AEC 时） |
| 13 | [audio_processing_impl.cc:1345](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1345) | `high_pass_filter->Process(buf,true)` **分带**（与 4 二选一） |
| 14 | [audio_processing_impl.cc:1351](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1351) | `gain_control->AnalyzeCaptureAudio()` |
| 15 | [audio_processing_impl.cc:1357](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1357) | **`noise_suppressor->Analyze()`**（AEC 之前！） |
| 16 | [audio_processing_impl.cc:1367](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1367) | **`echo_controller->ProcessCapture()`**（真正消回声） |
| 17 | [audio_processing_impl.cc:1373](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1373) | `noise_suppressor->Analyze(linear_aec_buffer)`（可选） |
| 18 | [audio_processing_impl.cc:1377](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1377) | **`noise_suppressor->Process()`**（AEC 之后施加增益） |
| 19 | [audio_processing_impl.cc:1381](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1381) | `agc_manager->Process()` + 回写压缩增益 |
| 20 | [audio_processing_impl.cc:1392](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1392) | `gain_control->ProcessCaptureAudio()` |
| 21 | [audio_processing_impl.cc:1399](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1399) | `MergeFrequencyBands()` |
| 22 | [audio_processing_impl.cc:1402](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1402) | **以下仅当 `capture_output_used`** ↓ |
| 22a | [audio_processing_impl.cc:1415](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1415) | `echo_detector->AnalyzeCaptureAudio()`（默认跳过） |
| 22b | [audio_processing_impl.cc:1427](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1427) | **`gain_controller2->Process()`** |
| 22c | [audio_processing_impl.cc:1432](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1432) | `post_filter->Process()`（仅 48 kHz） |
| 23 | [audio_processing_impl.cc:1472](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1472) | `UpdateRecommendedInputVolumeLocked()` |
| 24 | [audio_processing_impl.cc:1479](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1479) | `ApplyPostLevelAdjustment()` |
| 25 | [audio_processing_impl.cc:1496-1503](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1496-L1503) | 解除静音时先输出一帧全零 |

**实际顺序不是"典型顺序"**，三处关键偏差：

1. **NS 的 `Analyze` 在 AEC 之前，`Process` 在 AEC 之后**。设计意图：在含回声的原始信号上估噪声谱和语音概率，但增益只在回声消掉后才施加。
2. **HPF 调用点两个、互斥**：`:1249` 全带（`apply_in_full_band && !enforce_split_band_hpf`），`:1342` 分带（取反）。
3. **AGC2 在合带之后**（全带域），AGC1 在分带域。

### 4. HPF：AEC 会强制打开它

`InitializeHighPassFilter`（[audio_processing_impl.cc:1834](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1834)）：

```cpp
  bool high_pass_filter_needed_by_aec =
      config_.echo_canceller.enabled &&
      config_.echo_canceller.enforce_high_pass_filtering;
```

`enforce_high_pass_filtering` 默认 `true`（[audio_processing.h:203](../../../webrtc/api/audio/audio_processing.h#L203)）。**即使 `high_pass_filter.enabled=false`，开 AEC 就照样跑 HPF**——AEC3 滤波器怕 DC/低频，直流会让自适应跑偏。

`HighPassFilteringRequired()`（[audio_processing_impl.cc:418-421](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L418-L421)）说明 NS 也要求 HPF。

field trial `WebRTC-FullBandHpfKillSwitch` 反直觉：名字像"关 HPF"，实际是**禁用全带 HPF、强制回分带**（[audio_processing_impl.cc:85-87](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L85-L87)）。

### 5. AEC3：为什么要估计延迟

`EchoCanceller3::ProcessCapture`（[echo_canceller3.cc:844](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L844)）先 `EmptyRenderQueue()`（[echo_canceller3.cc:933](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L933)）把队列搬进来，再把 160 样本切成两个 80 子帧、重组成 `kBlockSize=64` 的块（[aec3_common.h:47](../../../webrtc/modules/audio_processing/aec3/aec3_common.h#L47)）。**AEC3 内部以 4 ms 为粒度**，APM 外部是 10 ms。

`BlockProcessorImpl::ProcessCapture`（[block_processor.cc:104](../../../webrtc/modules/audio_processing/aec3/block_processor.cc#L104)）关键段 [block_processor.cc:162-195](../../../webrtc/modules/audio_processing/aec3/block_processor.cc#L162-L195)：

```cpp
  bool has_delay_estimator = !config_.delay.use_external_delay_estimator;
  if (has_delay_estimator) {
    estimated_delay_ = delay_controller_->GetDelay(
        render_buffer_->GetDownsampledRenderBuffer(), render_buffer_->Delay(),
        *capture_block);
    if (estimated_delay_) {
      bool delay_change = render_buffer_->AlignFromDelay(estimated_delay_->delay);
```

**为什么必须估延迟**：AEC 要从 `x[n]` 预测 `y[n] = h * x[n-D]`，自适应滤波器学 `h` 和 `D`。

- `D` 对齐好时，滤波器只覆盖混响尾部 ≈ 13 block（默认 `length_blocks = 13`，[echo_canceller3_config.h:92](../../../webrtc/api/audio/echo_canceller3_config.h#L92)）= 52 ms。
- `D` 未知时，滤波器要**同时**覆盖 `D` 和 `h`。设备/网络延迟从几十到几百 ms 不等（USB 耳麦、蓝牙、PulseAudio 缓冲、jitter buffer），长度爆炸 → 收敛慢、算力高、易发散。

**延迟估计链路**：

1. `RenderDelayControllerImpl::GetDelay`（[render_delay_controller.cc:111](../../../webrtc/modules/audio_processing/aec3/render_delay_controller.cc#L111)）
2. `EchoPathDelayEstimator::EstimateDelay`（[echo_path_delay_estimator.cc:66](../../../webrtc/modules/audio_processing/aec3/echo_path_delay_estimator.cc#L66)）：先降采样（默认 `down_sampling_factor=4`，16k→4k，省算力），再 `matched_filter_.Update()` + `Aggregate()`
3. `MatchedFilter`（[matched_filter.h:92](../../../webrtc/modules/audio_processing/aec3/matched_filter.h#L92)）维护 `num_filters=5` 路不同滞后并行算互相关
4. `ComputeBufferDelay`（[render_delay_controller.cc:64](../../../webrtc/modules/audio_processing/aec3/render_delay_controller.cc#L64)）样本延迟 → block 延迟，加 hysteresis（默认 1 block，[echo_canceller3_config.h:46](../../../webrtc/api/audio/echo_canceller3_config.h#L46)）：**延迟只单调增长慢慢跟，不跳变**
5. `AlignFromDelay`（[render_delay_buffer.cc:304](../../../webrtc/modules/audio_processing/aec3/render_delay_buffer.cc#L304)）改读指针；延迟没变直接 `return false`（不重置滤波器）

**外部延迟只作初始值**：`set_stream_delay_ms` → `SetAudioBufferDelay`（[echo_canceller3.cc:912](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L912)）只在 `Reset()` 时用作初值（[render_delay_buffer.cc:171-188](../../../webrtc/modules/audio_processing/aec3/render_delay_buffer.cc#L171-L188)），之后仍由 matched filter 校正，不一致时会打日志（[render_delay_buffer.cc:306-314](../../../webrtc/modules/audio_processing/aec3/render_delay_buffer.cc#L306-L314)）。

**`AlignFromDelay` 本质**：`render_buffer_` 存多个延迟版本的环形缓冲，只改"从哪读"，参考信号采样点一个没动。

### 6. AEC3 内部结构

`BlockProcessor::Create`（[block_processor.cc:239](../../../webrtc/modules/audio_processing/aec3/block_processor.cc#L239)）建三样：`render_buffer`（环形缓冲）、`delay_controller`（决定从哪读）、`echo_remover`（自适应+非线性抑制）。

`EchoRemoverImpl::ProcessCapture`（[echo_remover.cc:294](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L294)）内部顺序：

| 行号 | 动作 |
|---|---|
| [echo_remover.cc:424](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L424) | **`subtractor_.Process()`** 线性自适应滤波 |
| [echo_remover.cc:445-449](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L445-L449) | FFT 求 `Y`/`E`/`Y2`/`E2` |
| [echo_remover.cc:470](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L470) | `aec_state_.Update()` 更新收敛判据 |
| [echo_remover.cc:482](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L482) | **`cng_.Compute()`** 舒适噪声 |
| [echo_remover.cc:490](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L490) | `residual_echo_estimator_.Estimate()` |
| [echo_remover.cc:524](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L524) | **`suppression_gain_.GetGain()`** 算 `G` |
| [echo_remover.cc:529](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L529) | `suppression_filter_.ApplyGain()` 施加 `G`+CNG |

**两级滤波器**：`refined_filters_`（精确，主用）+ `coarse_filter_`（快收敛）。选哪个由 `UseRefinedOutput()`（[echo_remover.cc:112](../../../webrtc/modules/audio_processing/aec3/echo_remover.cc#L112)）决定——"粗的明显更好才用粗的"（`e2_coarse < 0.9f * e2_refined`）。

`AdaptiveFirFilter` 只有两个关键方法：`Filter()`（[adaptive_fir_filter.h:113](../../../webrtc/modules/audio_processing/aec3/adaptive_fir_filter.h#L113)）和 `Adapt()`（[adaptive_fir_filter.h:117](../../../webrtc/modules/audio_processing/aec3/adaptive_fir_filter.h#L117)），另有 `Constrain()`（[adaptive_fir_filter.h:163](../../../webrtc/modules/audio_processing/aec3/adaptive_fir_filter.h#L163)）做时域约束防循环卷积伪影。

**ERLE**（[erle_estimator.cc:29](../../../webrtc/modules/audio_processing/aec3/erle_estimator.cc#L29)）决定"这个频带敢压多少"：ERLE 高说明线性滤波好，非线性抑制可少做。

**CNG** 在 `echo_remover.cc:482` 调用。抑制把背景噪声压没后通话会"像在真空中说话"，CNG 注入匹配噪声底。

**AEC3 的 field trial 极多**：`AdjustConfig`（[echo_canceller3.cc:279](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L279)）一个函数几十个开关，如 `WebRTC-Aec3StereoContentDetectionKillSwitch`（[echo_canceller3.cc:283](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L283)）、`WebRTC-Aec3AntiHowlingMinimizationKillSwitch`（[echo_canceller3.cc:287](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L287)）。**别试图穷举，先抓默认值。**

另有自动配置切换：`ConfigSelector`（[config_selector.cc:66](../../../webrtc/modules/audio_processing/aec3/config_selector.cc#L66)）检测到真立体声时切 multichannel config，`Initialize()`（[echo_canceller3.cc:791](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L791)）会**整体重建** `block_processor_`。

### 7. NS：Wiener + 语音概率

每通道一个 `ChannelState`（[noise_suppressor.cc:247](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L247)）。

`Analyze`（[noise_suppressor.cc:295](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L295)）：全零帧早退（[noise_suppressor.cc:314](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L314)，否则噪声模型被"教坏"）→ `PreUpdate`（[noise_suppressor.cc:364](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L364)）→ `ComputeSnr`（[noise_suppressor.cc:369](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L369)）→ `speech_probability_estimator.Update`（[noise_suppressor.cc:374](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L374)）→ `PostUpdate`（[noise_suppressor.cc:379](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L379)）。

`Process`（[noise_suppressor.cc:389](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L389)）：`wiener_filter.Update`（[noise_suppressor.cc:439](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L439)）→ `AggregateWienerFilters`（[noise_suppressor.cc:470](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L470)）→ 频域相乘（[noise_suppressor.cc:476](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L476)）→ IFFT → overlap-add（[noise_suppressor.cc:520](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L520)）。

多通道取**各通道最小值**（[noise_suppressor.cc:279-292](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L279-L292)）——"最吵的通道说了算"。

Level 映射在 `InitializeNoiseSuppressor`（[audio_processing_impl.cc:2001](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L2001)）：

| Config level | NsConfig | `minimum_attenuating_gain` |
|---|---|---|
| `kLow` | `k6dB` | 0.5 (-6 dB) |
| `kModerate` | `k12dB` | 0.25 (-12 dB) |
| `kHigh` | `k18dB` | 0.125 (-18 dB) |
| `kVeryHigh` | `k21dB` | 0.09 (**≈-20.9 dB**) |

具体值见 [suppression_params.cc:20-45](../../../webrtc/modules/audio_processing/ns/suppression_params.cc#L20-L45)。注意 `k21dB` 注释写的是 20.9 dB——**名字和实际值不一致**。产品默认 `kHigh`（[webrtc_voice_engine.cc:759-760](../../../webrtc/media/engine/webrtc_voice_engine.cc#L759-L760)）。

### 8. AGC：`agc/` 与 `agc2/` 并存，默认是 AGC1

**两者不是"新旧自动切换"，是两个独立开关**，各自有独立 `unique_ptr`（[audio_processing_impl.h:393-395](../../../webrtc/modules/audio_processing/audio_processing_impl.h#L393-L395)），创建代码也独立：`InitializeGainController1`（[audio_processing_impl.cc:1913](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1913)）与 `InitializeGainController2`（[audio_processing_impl.cc:1983](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1983)）。

AGC1：`analog_gain_controller.enabled` 默认 `true`（[audio_processing.h:275](../../../webrtc/api/audio/audio_processing.h#L275)）→ 建 `AgcManagerDirect`（[audio_processing_impl.cc:1963-1976](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1963-L1976)）管模拟增益，并把 `GainControlImpl` 降级为纯固定数字压缩；否则只用 `GainControlImpl`（[audio_processing_impl.cc:1940-1961](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1940-L1961)）。底层是 legacy C：`WebRtcAgc_AddFarend`（[gain_control_impl.cc:117](../../../webrtc/modules/audio_processing/gain_control_impl.cc#L117)）。

AGC2 `Process`（[gain_controller2.cc:183](../../../webrtc/modules/audio_processing/gain_controller2.cc#L183)）链：VAD（[gain_controller2.cc:204](../../../webrtc/modules/audio_processing/gain_controller2.cc#L204)）→ `ComputeAudioLevels`（[gain_controller2.cc:211](../../../webrtc/modules/audio_processing/gain_controller2.cc#L211)）→ 噪声级（[gain_controller2.cc:216](../../../webrtc/modules/audio_processing/gain_controller2.cc#L216)）→ 语音级（[gain_controller2.cc:221](../../../webrtc/modules/audio_processing/gain_controller2.cc#L221)）→ 推荐音量（[gain_controller2.cc:233](../../../webrtc/modules/audio_processing/gain_controller2.cc#L233)）→ 饱和保护（[gain_controller2.cc:243](../../../webrtc/modules/audio_processing/gain_controller2.cc#L243)）→ 自适应数字（[gain_controller2.cc:251](../../../webrtc/modules/audio_processing/gain_controller2.cc#L251)）→ **`fixed_gain_applier_`（[gain_controller2.cc:263](../../../webrtc/modules/audio_processing/gain_controller2.cc#L263)）→ `limiter_`（[gain_controller2.cc:265](../../../webrtc/modules/audio_processing/gain_controller2.cc#L265)）**。

后两步即"固定数字增益"：即使 `adaptive_digital.enabled=false`，只要 `gain_controller2.enabled=true`，`fixed_digital.gain_db` 和 limiter 仍生效。

**默认是谁**：生产代码只设 `gain_controller1`（[webrtc_voice_engine.cc:743-753](../../../webrtc/media/engine/webrtc_voice_engine.cc#L743-L753)）。全仓库搜 `gain_controller2.enabled =` 在非 test/fuzzer **零命中**。**默认生效是 AGC1**。

但 AGC2 的 `limiter_` 被混音器复用：`modules/audio_mixer/frame_combiner.cc:28` 也 include 了它（[frame_combiner.cc:28](../../../webrtc/modules/audio_mixer/frame_combiner.cc#L28)）。

AGC2 的 VAD 是 RNN（24 kHz）：`VoiceActivityDetectorWrapper`（[vad_wrapper.h:27](../../../webrtc/modules/audio_processing/agc2/vad_wrapper.h#L27)），`use_internal_vad=true` 由 `InitializeGainController2` 传入（[audio_processing_impl.cc:1993-1998](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1993-L1998)）。

### 9. 其他子模块

**`CaptureLevelsAdjuster`**：`ApplyPreLevelAdjustment`（[capture_levels_adjuster.cc:61](../../../webrtc/modules/audio_processing/capture_levels_adjuster/capture_levels_adjuster.cc#L61)）+ `ApplyPostLevelAdjustment`（[capture_levels_adjuster.cc:65](../../../webrtc/modules/audio_processing/capture_levels_adjuster/capture_levels_adjuster.cc#L65)）。pre 增益叠了"模拟麦克风增益仿真"（[capture_levels_adjuster.cc:89-94](../../../webrtc/modules/audio_processing/capture_levels_adjuster/capture_levels_adjuster.cc#L89-L94)），给没有硬件 AGC 的平台用。

**`PostFilter`** 只在 48 kHz 存在（[post_filter.cc:44-52](../../../webrtc/modules/audio_processing/post_filter.cc#L44-L52)），受 `WebRTC-PostFilterKillSwitch` 控制（[audio_processing_impl.cc:1902](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1902)）。

**`ResidualEchoDetector`** 不消回声，只输出 `echo_likelihood`。`AnalyzeRenderAudio`（[residual_echo_detector.cc:60](../../../webrtc/modules/audio_processing/residual_echo_detector.cc#L60)）/ `AnalyzeCaptureAudio`（[residual_echo_detector.cc:81](../../../webrtc/modules/audio_processing/residual_echo_detector.cc#L81)）。**默认没注入**：`BuiltinAudioProcessingBuilder::echo_detector_` 默认 null，产品路径用裸 builder（[create_peerconnection_factory.cc:67](../../../webrtc/api/create_peerconnection_factory.cc#L67)），只有 fuzzer 和 `audioproc_f` 才 `SetEchoDetector`。**原生链路 RED 整段跳过。**

**`capture_mixer`** 不是独立阶段，是 `AudioBuffer` 内部成员（[audio_buffer.h:187](../../../webrtc/modules/audio_processing/audio_buffer.h#L187)），在 `CopyFrom` 里下混（[audio_buffer.cc:176](../../../webrtc/modules/audio_processing/audio_buffer.cc#L176)）。策略被 adaptive 逻辑覆盖（[audio_processing_impl.cc:576](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L576)）。

**瞬态抑制已名存实亡**：`modules/audio_processing/` 下**没有 `transient/` 目录**（只有 `resources/` 里的测试数据）。`Config::TransientSuppression` 标了 deprecated（[audio_processing.h:214-218](../../../webrtc/api/audio/audio_processing.h#L214-L218)），且有测试证明**打开它对输出毫无影响**（[audio_processing_impl_unittest.cc:961-966](../../../webrtc/modules/audio_processing/audio_processing_impl_unittest.cc#L961-L966)）。

**`vad/`** 目录仍在，但 **APM 已无独立 VAD 阶段**——`Config` 里没有 VAD 字段，全仓库搜 `stream_has_voice` 只命中注释（[audio_processing.h:111](../../../webrtc/api/audio/audio_processing.h#L111)）。语音概率现在由 AGC2 的 RNN VAD 提供。

### 10. ADM：与 APM 是两件事

接口 `AudioDeviceModule`（[audio_device.h:24](../../../webrtc/api/audio/audio_device.h#L24)），工厂 `CreateAudioDeviceModule`（[create_audio_device_module.cc:20](../../../webrtc/api/audio/create_audio_device_module.cc#L20)）。默认 ADM 在 `EnsureAudioDeviceModule`（[webrtc_voice_engine.cc:472-481](../../../webrtc/media/engine/webrtc_voice_engine.cc#L472-L481)）用 `kPlatformDefaultAudio`。

平台选择在 `CreatePlatformSpecificObjects`（[audio_device_impl.cc:157](../../../webrtc/modules/audio_device/audio_device_impl.cc#L157)）：

| 平台 | 默认实现 | 行号 |
|---|---|---|
| Linux（pulse 默认开） | `AudioDeviceLinuxPulse` | [audio_device_impl.cc:220-221](../../../webrtc/modules/audio_device/audio_device_impl.cc#L220-L221) |
| Linux（pulse 关） | `AudioDeviceLinuxALSA` | [audio_device_impl.cc:206-208](../../../webrtc/modules/audio_device/audio_device_impl.cc#L206-L208) |
| Windows | `AudioDeviceWindowsCore` | [audio_device_impl.cc:186-187](../../../webrtc/modules/audio_device/audio_device_impl.cc#L186-L187) |
| macOS | `AudioDeviceMac` | [audio_device_impl.cc:244-245](../../../webrtc/modules/audio_device/audio_device_impl.cc#L244-L245) |
| iOS | `ios_adm::AudioDeviceIOS` | [audio_device_impl.cc:232-236](../../../webrtc/modules/audio_device/audio_device_impl.cc#L232-L236) |
| Android | **不在此处**，走 `CreateAndroidAudioDeviceModule` | [audio_device_impl.cc:80-84](../../../webrtc/modules/audio_device/audio_device_impl.cc#L80-L84) 明确报错 |

Linux 分支注释自己承认是坑（[audio_device_impl.cc:196-197](../../../webrtc/modules/audio_device/audio_device_impl.cc#L196-L197)）。Android 最新实现在 `sdk/android/native_api/audio_device_module/`。

**ADM↔APM 接缝**：

```
平台录音线程 → audio_device_pulse_linux.cc:1984  _ptrAudioBuffer->DeliverRecordedData()
  → AudioDeviceBuffer::DeliverRecordedData()   audio_device_buffer.cc:318
  → AudioTransportImpl::RecordedDataIsAvailable()   audio_transport_impl.cc:118
  → ProcessCaptureFrame() → apm->set_stream_delay_ms() + ProcessAudioFrame()
```

回调经 `RegisterAudioCallback`（[audio_device_buffer.cc:103](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L103)）注册。**`AudioState` 是唯一同时知道 ADM 和 APM 的对象**（[audio_state.cc:54](../../../webrtc/audio/audio_state.cc#L54) 拿 APM，[audio_state.cc:58](../../../webrtc/audio/audio_state.cc#L58) 拿 transport）。

线程：`DeliverRecordedData`（[audio_device_buffer.cc:318](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L318)）**没有** `RTC_DCHECK_RUN_ON`——故意允许平台线程调用；只有统计方法才有（[audio_device_buffer.cc:419](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L419)、[audio_device_buffer.cc:526](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L526)）。`AudioState` 多数方法有 `RTC_DCHECK_RUN_ON(&worker_thread_checker_)`（[audio_state.cc:48](../../../webrtc/audio/audio_state.cc#L48)）。

**平台内建 AEC/AGC/NS 会顶掉 APM**（[webrtc_voice_engine.cc:687-702](../../../webrtc/media/engine/webrtc_voice_engine.cc#L687-L702)）：

```cpp
      if (adm()->EnableBuiltInAEC(enable_built_in_aec) == 0 &&
          enable_built_in_aec) {
        options.echo_cancellation = false;   // 关掉软件 EC
```

**所以 Android/iOS 真机上很可能根本没跑 AEC3**，跑的是平台 DSP。这解释了为什么"关 AEC3 省 CPU"在手机上往往无效。

### 11. 测试设施：bit-exact 怎么跑

三层：

**(a) 单模块 bit-exact**：`RunBitexactnessTest`（[high_pass_filter_unittest.cc:77](../../../webrtc/modules/audio_processing/high_pass_filter_unittest.cc#L77)）只比对**最后一帧**，因为算法有记忆（[high_pass_filter_unittest.cc:104-107](../../../webrtc/modules/audio_processing/high_pass_filter_unittest.cc#L104-L107)）。

**(b) 整机参照**：`ApmTest.Process`（[audio_processing_unittest.cc:1655](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L1655)）读 protobuf 参考文件。[audio_processing_unittest.cc:268-273](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L268-L273)：

```cpp
std::string GetReferenceFilename() {
  if (cpu_info::Supports(cpu_info::ISA::kAVX2)) {
    return test::ResourcePath("audio_processing/output_data_float_avx2", "pb");
  }
  return test::ResourcePath("audio_processing/output_data_float", "pb");
}
```

**AVX2 与普通路径用不同参考文件**——说明向量化版本不是 bit-exact 兼容。重生成加 `--write_apm_ref_data`（[audio_processing_unittest.cc:1818-1819](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L1818-L1819)）。输入 PCM 命名见 `ResourceFilePath`（[audio_processing_unittest.cc:172-180](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L172-L180)）。

**(c) `audioproc_f`**：入口 `rtc_tools/audioproc_f/audioproc_float_main.cc`，只调 `AudioprocFloat`（[audioproc_float_main.cc:13-15](../../../webrtc/rtc_tools/audioproc_f/audioproc_float_main.cc#L13-L15)）。GN target 在 [BUILD.gn:676](../../../webrtc/rtc_tools/BUILD.gn#L676)，需 `rtc_enable_protobuf`。常用 flag（[audioproc_float_impl.cc:49-130](../../../webrtc/modules/audio_processing/test/audioproc_float_impl.cc#L49-L130)）：`--i`/`--o`（capture 输入输出）、`--ri`/`--ro`（render）、`--aec`、`--ns`、`--agc`、`--agc2`、`--hpf`、`--ed`。

**自己跑一次对比**（需先有构建环境；本任务禁止编译，仅作说明）：

```bash
autoninja -C out/Default audioproc_f
# 有回声输入，看 AEC 效果
out/Default/audioproc_f --i=near.pcm --ri=far.pcm --o=/tmp/out.pcm --aec=1 --ns=1 --agc=1
# 全关，输出应逐样本等于输入
out/Default/audioproc_f --i=in.pcm --o=noop.pcm --aec=0 --ns=0 --agc=0
cmp in.pcm noop.pcm && echo "bit-exact passthrough OK"
```

后者对应 `NoProcessingWhenAllComponentsDisabledInt`（[audio_processing_unittest.cc:1233](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L1233)）验证的性质。

**数据现状（本 checkout 实测）**：`resources/audio_processing/` 上传 112 个文件、261 个 `.sha1`，**没有 `.pcm`/`.wav` 实体**；`data/audio_processing/` 只有 3 个文件。**所以 bit-exact 测试在本 checkout 跑不起来**，必须先 `gclient sync` 或 `download_from_google_storage`。

### 12. 性能

`audio_processing_performance_unittest.cc` 用**双线程真实模拟**：render 线程跑 `ProcessReverseStream`、capture 跑 `ProcessStream`，`FrameCounters` 保持同步（`kMaxCallDifference=10`，[audio_processing_performance_unittest.cc:227](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L227)）。每帧计 `TimeInMicroseconds`（[audio_processing_performance_unittest.cc:236-240](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L236-L240)），跳过前 5 帧（[audio_processing_performance_unittest.cc:229](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L229)），至少 150 帧（[audio_processing_performance_unittest.cc:390](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L390)），超时 4500 ms（[audio_processing_performance_unittest.cc:391](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L391)）。结果走 `LogMetric`（[audio_processing_performance_unittest.cc:212-214](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L212-L214)）。

**它不做任何耗时断言**——`EXPECT_TRUE(Run())` 只查超时（[audio_processing_performance_unittest.cc:533-536](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L533-L536)）。

矩阵 4 采样率 × 4 配置（[audio_processing_performance_unittest.cc:85-100](../../../webrtc/modules/audio_processing/audio_processing_performance_unittest.cc#L85-L100)）。

**影响 CPU 的参数**：

| 参数 | 影响 | 锚点 |
|---|---|---|
| AEC3 开关 | 最大。`aec3/` 30,951 行，是 `agc2/`(16,032) 的近 2 倍 | [audio_processing.h:199](../../../webrtc/api/audio/audio_processing.h#L199) |
| `filter.refined.length_blocks` | 滤波长度→FFT 数与乘加量，默认 13 | [echo_canceller3_config.h:92](../../../webrtc/api/audio/echo_canceller3_config.h#L92) |
| `delay.down_sampling_factor` | 延迟估计降采样，默认 4 | [echo_canceller3_config.h:43](../../../webrtc/api/audio/echo_canceller3_config.h#L43) |
| `delay.num_filters` | matched filter 并行路数，默认 5 | [echo_canceller3_config.h:44](../../../webrtc/api/audio/echo_canceller3_config.h#L44) |
| `pipeline.maximum_internal_processing_rate` | 48k=3 band vs 32k=2 band | [audio_processing.h:148](../../../webrtc/api/audio/audio_processing.h#L148) |

`maximum_internal_processing_rate` 还有 field trial 强制拉 48 kHz：`WebRTC-ApmEnforce48kHzProcessingRate`（[audio_processing_impl.cc:477](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L477)）。

## 必须回答的三个问题

**Q1：一帧 10 ms 从麦克风到编码，APM 做了什么？**
ADM 录音线程算 `total_delay_ms`（[audio_device_buffer.cc:326](../../../webrtc/modules/audio_device/audio_device_buffer.cc#L326)）→ `RecordedDataIsAvailable`（[audio_transport_impl.cc:118](../../../webrtc/audio/audio_transport_impl.cc#L118)）→ `ProcessStream`（[audio_processing_impl.cc:926](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L926)）→ `ProcessCaptureStreamLocked`（[audio_processing_impl.cc:1237](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1237)）按第 3 节表格顺序处理 → `SendProcessedData`（[audio_transport_impl.cc:177](../../../webrtc/audio/audio_transport_impl.cc#L177)）→ `SendAudioData`（[audio_send_stream.cc:409](../../../webrtc/audio/audio_send_stream.cc#L409)）。

**Q2：AEC3 的参考信号从哪来、怎么对齐？**
从**放音线程**来：`RequestPlayoutData` → `NeedMorePlayData` → `mixer_->Mix()` → `ProcessReverseStream`（[audio_processing_impl.cc:1532](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1532)）→ `ProcessRenderStreamLocked`（[audio_processing_impl.cc:1605](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1605)）→ `AnalyzeRender` → `RenderWriter::Insert` 写入 `SwapQueue`。capture 侧 `EmptyRenderQueue()` 取出。对齐靠 matched filter 估延迟 → `AlignFromDelay` 改读指针。

**Q3：戴耳机（无回声），AEC 浪费多少 CPU，能关吗？**
**能关，最划算的优化。** `Config::echo_canceller.enabled=false` 即可（`NeedEchoController`，[audio_processing_impl.cc:323-327](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L323-L327)）。之后 `echo_controller` 为 null，`AnalyzeCapture`/`ProcessCapture`/`GetMetrics` 全跳过（[audio_processing_impl.cc:1286](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1286)、[audio_processing_impl.cc:1360](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1360)、[audio_processing_impl.cc:1461](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1461)）。

成本量级：`aec3/` 30,951 行 = `modules/audio_processing/` 的 35%，每帧要做降采样+5 路匹配滤波、2 个 13-partition 自适应 FIR、每通道 2 次 padding FFT、RES+抑制增益+CNG。

**两个限制**：
1. 关 AEC 会**连带失去强制 HPF**（[audio_processing_impl.cc:1836-1838](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1836-L1838)），需自己开 `high_pass_filter.enabled`。
2. `ActiveProcessing()` 对 AEC3 硬编码 `true`（[echo_canceller3.cc:922](../../../webrtc/modules/audio_processing/aec3/echo_canceller3.cc#L922)），**没法让它空转**——要么建要么不建。

精确节省百分比**未确认**，需实测；用 `audioproc_f` 对拉 `--aec=1` 与 `--aec=0` 可得到比值。

## handoff

**本片**：APM 内部结构、两条腿的精确顺序、AEC3 延迟估计与子组件编排、AGC1/AGC2 选择、NS level 映射、ADM↔APM 接缝、bit-exact 体系、性能因素。

**邻接分片**：
- **09** 负责 APM 在发送链路的位置。本片只讲到 `SendAudioData` → `ProcessAndEncodeAudio`（[audio_send_stream.cc:427](../../../webrtc/audio/audio_send_stream.cc#L427)），之后编码/RTP/ pacing 在 09。
- **接收侧混音**（`AudioMixerImpl` 内部）不在本片；本片只说明"进 APM 的参考是混音结果"。
- **`AudioState` 完整生命周期**（stream 增删、null audio poller）建议归 09。
- **ADM 平台内部细节**（pa_threaded_mainloop、ALSA period、CoreAudio AudioUnit 拓扑）本片只讲"哪个是默认、如何选"。
- **AEC3 数学**（NLMS 更新式、partition 推导、抑制感知模型）按要求点到为止。

**三条留给后续的线索**：`NeuralResidualEchoEstimator` 已接进 AEC3（[residual_echo_estimator.cc:210](../../../webrtc/modules/audio_processing/aec3/residual_echo_estimator.cc#L210)）但生产默认不注入，是 AEC 的 ML 化入口；`AudioProcessingImplLockTest` 是理解线程安全边界最好的活文档；`AsyncAudioProcessing`（[audio_transport_impl.cc:169](../../../webrtc/audio/audio_transport_impl.cc#L169)）可把 APM 挪出录音线程，本片按默认同步路径描述。

## 读源码时的坑

### 坑 1：`ProcessCaptureStreamLocked` 的缩进是错的

第 1360-1378 行整体多缩进 4 空格（[audio_processing_impl.cc:1360-1378](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1360-L1378)），看起来像被 `if` 包住，实际与上面的 `if` **同级**。我一开始按缩进理解错了，读花括号配对才确认。

**这个文件里只信花括号，不信缩进。**

### 坑 2：NS 的 `Analyze` 与 `Process` 被整个 AEC 隔开

`Analyze`（[audio_processing_impl.cc:1357](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1357)）→ `AEC3::ProcessCapture`（[audio_processing_impl.cc:1367](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1367)）→ `Process`（[audio_processing_impl.cc:1377](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1377)）。NS 内部专门维护"分析时的谱"作对比（[noise_suppressor.cc:214-228](../../../webrtc/modules/audio_processing/ns/noise_suppressor.cc#L214-L228)）：

```cpp
  // If the speech was suppressed by a component between Analyze and Process, an
  // example being by an AEC, it should not be considered speech ...
```

它用 `sum_processing_spectrum / sum_analysis_spectrum` 感知"AEC 削掉多少"再调高带增益。**这就是 AEC 与 NS 之间隐式的、无函数调用的耦合。**

### 坑 3：`capture_output_used=false` 时一大段处理被静默跳过

[audio_processing_impl.cc:1402](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1402) 的 `if` 包住 **AGC2 的 `Process`**（[audio_processing_impl.cc:1427](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1427)）、PostFilter、RED 和全部输出 RMS 统计。

它由 `set_output_will_be_muted` 控制（[audio_processing_impl.cc:812-820](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L812-L820)）：

```cpp
  capture_.capture_output_used =
      capture_output_used || !constants_.minimize_processing_for_unused_output;
```

`minimize_processing_for_unused_output` 来自 `WebRTC-MutedStateKillSwitch` 的**取反**（[audio_processing_impl.cc:122-124](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L122-L124)）——trial 名叫 KillSwitch，打开效果却是**关闭"省 CPU"**，双重否定套娃。

更阴的：**AGC2 的 `Process` 被跳过，但 `Analyze` 仍执行**（[audio_processing_impl.cc:1321](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1321) 在 `if` 之外）。所以静音期 AGC2 状态机仍在更新，只是不产生输出。看到"AGC2 没生效"先查 `capture_output_used`。

另 [audio_processing_impl.cc:1496-1503](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1496-L1503) 解静音后第一帧被**强行清零**防咔哒声——头 10 ms 一定是静音，设计如此。

### 坑 4：两套 AGC 能同时跑，代码只打日志不阻止

[audio_processing_impl.cc:1913-1922](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L1913-L1922) 的检查条件**很窄**——只有 AGC2 的 `input_volume_controller` 与 AGC1 的模拟增益同时开才算冲突，且只 `RTC_LOG(LS_ERROR)`：

```cpp
      RTC_LOG(LS_ERROR) << "APM configuration not valid: "
                        << "Multiple input volume controllers enabled.";
```

**两个数字增益同时开是允许的（会叠加）。** 收到"AGC 行为奇怪"先确认是不是两套都在跑。

### 坑 5：`ApmTest` 的配置和产品不一样

`EnableAllComponents`（[audio_processing_unittest.cc:500-502](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L500-L502)）全开，包括产品不用的 RED；`ApmTest.Process` 还注入 echo detector（[audio_processing_unittest.cc:1694-1696](../../../webrtc/modules/audio_processing/audio_processing_unittest.cc#L1694-L1696)）。产品用裸 builder（[create_peerconnection_factory.cc:67](../../../webrtc/api/create_peerconnection_factory.cc#L67)）。**unittest 通过 ≠ 产品行为一致。**

### 坑 6：AGC2 配错会静默关掉它

[audio_processing_impl.cc:749-754](../../../webrtc/modules/audio_processing/audio_processing_impl.cc#L749-L754)：

```cpp
  const bool config_ok = GainController2::Validate(config_.gain_controller2);
  if (!config_ok) {
    RTC_LOG(LS_ERROR) << "Invalid Gain Controller 2 config; using the default config.";
    config_.gain_controller2 = AudioProcessing::Config::GainController2();
```

默认 `GainController2` 是 `enabled=false`——**配错等于把 AGC2 关了**，只留一条 LS_ERROR。
