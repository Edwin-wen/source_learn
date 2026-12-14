---
doc_id: 11-video-adaptation
title: 视频自适应与质量调控
owner: video-adaptation
status: done
confidence: high
generated_at: 2026-12-14
---

## 一句话定位

WebRTC 的发送端"降级决策层"：把**编码器耗时（CPU）**、**码率与分辨率的匹配关系（带宽）**、**编码后的 QP/丢帧率（质量）**三类压力统一抽象成 `Resource` 上报的 `kOveruse`/`kUnderuse` 信号，由 `ResourceAdaptationProcessor` 汇总成"当前最受限资源"，再让 `VideoStreamAdapter` 按 `DegradationPreference` 算出下一步是**降分辨率（×3/5）**还是**降帧率（×2/3）**，最终落成 `VideoSourceRestrictions` → `VideoSinkWants`（改采集侧）与 `VideoEncoder::SetRates`（改编码侧）。

**注意本仓库的实际目录与常见传闻不同**：自适应核心在 [`call/adaptation/`](../../../webrtc/call/adaptation/)，**不在** `video/adaptation/`。`video/adaptation/` 只放"资源实现"（3 个 scaler + overuse detector + constraint）。`VideoStreamAdapter` 的头文件是 [video_stream_adapter.h:124](../../../webrtc/call/adaptation/video_stream_adapter.h#L124)，`api/adaptation/` 只有 `resource.h` 与 `resource.cc` 两个文件（`resource_adaptation.h`、`api/video/video_source_restrictions.h` **在当前 commit 都不存在**）。

---

## 主时序图

下图是**带宽受限**（`BandwidthQualityScalerResource`）与 **CPU 受限**（`EncodeUsageResource`）共用的一条主干。三个触发源的区别只在最左边"谁上报 Overuse"，汇合点之后完全一致。

```mermaid
sequenceDiagram
    participant Enc as 编码器/GCC
    participant Res as Resource实现<br/>(EncodeUsage / QualityScaler /<br/>BandwidthQualityScaler)
    participant P as ResourceAdaptationProcessor<br/>(task_queue_, call/adaptation)
    participant A as VideoStreamAdapter<br/>(sequence_checker_, call/adaptation)
    participant RSM as VideoStreamEncoderResourceManager<br/>(encoder_queue_)
    participant VSE as VideoStreamEncoderImpl<br/>(encoder_queue_)

    Note over Enc,Res: 触发源各不相同，见正文第 1 节
    Enc->>Res: ReportQp(qp) / OnEncodeCompleted(encode_duration) /<br/>ReportEncodeInfo(bytes)
    Res->>Res: 阈值判定 + 防抖
    Res->>P: OnResourceUsageStateMeasured(kOveruse / kUnderuse)<br/>（经 VideoStreamEncoderResource::OnResourceUsageStateMeasured<br/>→ ResourceListenerDelegate::PostTask 跨到 adaptation queue）
    P->>A: GetAdaptationDown() / GetAdaptationUp()
    A->>A: 读 InputState()（帧尺寸/输入fps/codec）<br/>按 DegradationPreference 选 DecreaseResolution(×3/5)<br/>或 DecreaseFramerate(×2/3)
    A-->>P: Adaptation{status, restrictions, counters}
    P->>P: 过 AdaptationConstraint（仅 adapt up 方向）<br/>UpdateResourceLimitations / FindMostLimitedResources
    P->>A: ApplyAdaptation(adaptation, resource)
    A->>RSM: OnVideoSourceRestrictionsUpdated(filtered, counters, reason, unfiltered)
    A->>VSE: OnVideoSourceRestrictionsUpdated(...)
    Note over VSE: 同一个 VideoSourceRestrictions 有两个消费者
    VSE->>VSE: ① encoder_queue_: frame_cadence_adapter_-><br/>UpdateVideoSourceRestrictions(max_fps)
    VSE->>VSE: ② worker_queue_ (PostTask):<br/>video_source_sink_controller_->PushSourceSinkSettings()
    VSE->>Enc: VideoEncoder::SetRates(rate_control)<br/>（经 UpdateBitrateAllocation + EncoderBitrateAdjuster）
```

---

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
|---|---|---|
| `ResourceUsageState` | [resource.h:24](../../../webrtc/api/adaptation/resource.h#L24) | 只有两个值：`kOveruse` / `kUnderuse`。**没有 "bandwidth" 这个枚举**，触发源靠具体 Resource 子类区分 |
| `Resource` | [resource.h:52](../../../webrtc/api/adaptation/resource.h#L52) | 限制因素抽象基类，`RefCountInterface`；`Name()` + `SetResourceListener()` |
| `ResourceListener` | [resource.h:34](../../../webrtc/api/adaptation/resource.h#L34) | 单方法接口 `OnResourceUsageStateMeasured(resource, state)` |
| `VideoAdaptationReason` | [video_adaptation_reason.h:16](../../../webrtc/api/video/video_adaptation_reason.h#L16) | **只有 `{kQuality, kCpu}`**。带宽不走这里，它为 legacy getStats 服务 |
| `VideoAdaptationCounters` | [video_adaptation_counters.h:22](../../../webrtc/api/video/video_adaptation_counters.h#L22) | `{resolution_adaptations, fps_adaptations}`，`Total()` 用于**比较谁更受限** |
| `VideoSourceRestrictions` | [video_source_restrictions.h:22](../../../webrtc/call/adaptation/video_source_restrictions.h#L22) | 三字段：`max_pixels_per_frame` / `target_pixels_per_frame` / `max_frame_rate` |
| `Adaptation` | [video_stream_adapter.h:67](../../../webrtc/call/adaptation/video_stream_adapter.h#L67) | 提案对象，带 `Status`（`kValid`/`kLimitReached`/`kAwaitingPreviousAdaptation`/`kInsufficientInput`/`kAdaptationDisabled`/`kRejectedByConstraint`）与 `validation_id_` 防过期 |
| `VideoStreamAdapter` | [video_stream_adapter.h:124](../../../webrtc/call/adaptation/video_stream_adapter.h#L124) | 决策核心；持有 `DegradationPreference`、`current_restrictions_`、`awaiting_frame_size_change_` |
| `ResourceAdaptationProcessor` | [resource_adaptation_processor.h:51](../../../webrtc/call/adaptation/resource_adaptation_processor.h#L51) | 维护 `adaptation_limits_by_resources_`（每资源各自的限制程度），实现"最受限者说了算" |
| `AdaptationConstraint` | [adaptation_constraint.h:23](../../../webrtc/call/adaptation/adaptation_constraint.h#L23) | 只拦 **adapt up**：`IsAdaptationUpAllowed()` |
| `BalancedConstraint` | [balanced_constraint.cc:43](../../../webrtc/video/adaptation/balanced_constraint.cc#L43) | 用 `BalancedDegradationSettings::CanAdaptUp` 阻止"带宽没涨就升分辨率" |
| `BitrateConstraint` | [bitrate_constraint.cc:50](../../../webrtc/video/adaptation/bitrate_constraint.cc#L50) | 用 `ResolutionBitrateLimits::min_start_bitrate_bps` 阻止升分辨率；**仅单流生效** |
| `CpuOveruseOptions` | [overuse_frame_detector.h:32](../../../webrtc/video/adaptation/overuse_frame_detector.h#L32) | 阈值结构，默认 high=85%、low=42% |
| `VideoStreamEncoderResourceManager` | [video_stream_encoder_resource_manager.h:70](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.h#L70) | 实现层胶水：建 Resource、配阈值、把 restrictions 转成 sink wants 与 fps 限制 |
| `FrameDropper` | [frame_dropper.h:24](../../../webrtc/modules/video_coding/utility/frame_dropper.h#L24) | 漏桶 + 平滑 drop_ratio，决定"这一帧还编不编" |
| `EncoderBitrateAdjuster` | [encoder_bitrate_adjuster.h:33](../../../webrtc/video/encoder_bitrate_adjuster.h#L33) | 按实测超发比把目标码率压低 1.0/1.2 |
| `EncoderOvershootDetector` | [encoder_overshoot_detector.h:24](../../../webrtc/video/encoder_overshoot_detector.h#L24) | 单 (spatial,temporal) 层的超发比测量 |
| `QualityLimitationReasonTracker` | [quality_limitation_reason_tracker.cc:36](../../../webrtc/video/quality_limitation_reason_tracker.cc#L36) | 记录 `kNone/kCpu/kBandwidth/kOther` 各停留多久，供 getStats |

---

## 逐步走查

### 第 0 步：三个触发源必须先分清

这是全文最容易写错的地方。**WebRTC 里"带宽受限"不是一个 Resource 类，也不是一个 `VideoAdaptationReason`**。真实映射如下：

| | (a) 带宽受限 | (b) CPU 受限 | (c) 质量受限 |
|---|---|---|---|
| 观测信号 | 编码输出码率 vs 该分辨率的 min/max bitrate 区间 | 编码耗时占目标帧间隔的比例 | 编码后 QP 均值（+ 丢帧率） |
| Resource 类 | `BandwidthQualityScalerResource` | `EncodeUsageResource` | `QualityScalerResource` |
| 内层检测器 | `BandwidthQualityScaler`（modules/…/utility） | `OveruseFrameDetector` | `QualityScaler`（modules/…/utility） |
| 注册时 `VideoAdaptationReason` | **`kQuality`** | `kCpu` | `kQuality` |
| 在 `VideoStreamAdapter` 里的优先级 | 与 quality 完全相同（同一根栈） | 与 quality 完全相同 | 与 bandwidth 完全相同 |
| 默认是否启用 | 仅 `is_qp_trusted == false` 时 | `enable_cpu_overuse_detection` 且支持分辨率缩放 | `thresholds` 存在且 `is_qp_trusted != false` |
| 生效条件 | `IsResolutionScalingEnabled(pref)` | 同左 | 同左 |

关键结论：**带宽受限与质量受限在决策层完全不可区分**——两者都被压成 `kQuality`，都走同一个 `VideoStreamAdapter`。只有 CPU 因为被注册成 `kCpu`，才在 getStats 的 `cpu_limited_*` 里单独可见。所以"先降什么后降什么"**不由触发源决定**，而由 `DegradationPreference` + "谁先报到 + 谁限制得更深"决定（详见第 6 步的必答问题）。

### 第 1 步：Resource 上报（三条例行路径，线程各不相同）

三个 Resource 都是 `VideoStreamEncoderResource` 子类，上报都收敛到同一个函数，但**触发它们的检测任务跑在不同队列上**：

**(a) 带宽受限** —— `BandwidthQualityScaler` 每 **5 秒**自查一次：

```cpp
// modules/video_coding/utility/bandwidth_quality_scaler.h:46
static constexpr TimeDelta kBitrateStateUpdateInterval =
    TimeDelta::Seconds(5);
```

判定在 [`bandwidth_quality_scaler.cc:106`](../../../webrtc/modules/video_coding/utility/bandwidth_quality_scaler.cc#L106) 的 `CheckBitrate()`：把最近 5 秒编码码率与该 `frame_size_pixels` 对应的 `ResolutionBitrateLimits` 比：

```cpp
// modules/video_coding/utility/bandwidth_quality_scaler.cc:131
if (current_bitrate_bps > suitable_bitrate_limit->max_bitrate_bps *
                              kHigherMaxBitrateTolerationFactor) {
  return BandwidthQualityScaler::CheckBitrateResult::kLowBitRate;
} else if (current_bitrate_bps <
           suitable_bitrate_limit->min_start_bitrate_bps *
               kLowerMinBitrateTolerationFactor) {
  return BandwidthQualityScaler::CheckBitrateResult::kHighBitRate;
}
```

⚠️ **命名是反的，极易读错**：结果叫 `kLowBitRate` 表示"当前码率对该分辨率偏高 → 说明分辨率太小了" → 回调 `OnReportUsageBandwidthLow()` → 发 `kUnderuse` → **要升分辨率**；`kHighBitRate` 表示"码率对该分辨率偏低 → 分辨率太大" → `OnReportUsageBandwidthHigh()` → 发 `kOveruse` → **降分辨率**。见 [bandwidth_quality_scaler_resource.cc:71-77](../../../webrtc/video/adaptation/bandwidth_quality_scaler_resource.cc#L71-L77)。防抖靠两个容差常数 0.95 / 0.8（[bandwidth_quality_scaler.cc:31-32](../../../webrtc/modules/video_coding/utility/bandwidth_quality_scaler.cc#L31-L32)），注释原话是 "Multiply by toleration factor to solve the frequent adaptation due to critical value"。

**(b) CPU 受限** —— `EncodeUsageResource` 把编码起止时间喂给 `OveruseFrameDetector`，后者用 `RepeatingTaskHandle` 每 **5 秒**跑一次 `CheckForOveruse`：

```cpp
// video/adaptation/overuse_frame_detector.cc:503
void OveruseFrameDetector::StartCheckForOveruse(
    ...
  check_overuse_task_ = RepeatingTaskHandle::DelayedStart(
      task_queue_base, TimeDelta::Millis(kTimeToFirstCheckForOveruseMs),
      [this, overuse_observer] {
        CheckForOveruse(overuse_observer);
        return TimeDelta::Millis(kCheckForOveruseIntervalMs);
      });
```

任务队列来自 `TaskQueueBase::Current()`（[encode_usage_resource.cc:56](../../../webrtc/video/adaptation/encode_usage_resource.cc#L56)），也就是 **encoder queue**。`AdaptUp()`/`AdaptDown()` 明确 `RTC_DCHECK_RUN_ON(encoder_queue())`（[encode_usage_resource.cc:98-106](../../../webrtc/video/adaptation/encode_usage_resource.cc#L98-L106)）。

**(c) 质量受限** —— `QualityScaler` 用 `CheckQpTask` 周期采样（默认 `kMeasureMs = 2000`，[quality_scaler.cc:34](../../../webrtc/modules/video_coding/utility/quality_scaler.cc#L34)），两条判定：

```cpp
// modules/video_coding/utility/quality_scaler.cc:287
if (drop_rate && *drop_rate >= kFramedropPercentThreshold) {   // 60%
  ... return CheckQpResult::kHighQp;
}
// modules/video_coding/utility/quality_scaler.cc:302
if (*avg_qp_high > thresholds_.high) {
  return CheckQpResult::kHighQp;
}
if (*avg_qp_low <= thresholds_.low) {   // :305
  return CheckQpResult::kLowQp;
}
```

同时至少要看 `min_frames_needed_` 帧（默认 `kMinFramesNeededToScale = 2*30`，[quality_scaler.cc:37](../../../webrtc/modules/video_coding/utility/quality_scaler.cc#L37)）才敢下结论。

### 第 2 步：跨队列到 adaptation queue

`VideoStreamEncoderResource::OnResourceUsageStateMeasured` 不在上报线程直接决策，而是 post 到 processor 的 `task_queue_`（[resource_adaptation_processor.cc:51-63](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L51-L63) 的 `ResourceListenerDelegate`）。所以**所有自适应决策串行在 adaptation queue 上**，与 encoder queue 解耦。`ResourceAdaptationProcessor` 构造时捕获 `TaskQueueBase::Current()`（[resource_adaptation_processor.cc:76-87](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L76-L87)），并且 `stream_adapter_` 被 `RTC_GUARDED_BY(task_queue_)` 标注（[resource_adaptation_processor.h:151](../../../webrtc/call/adaptation/resource_adaptation_processor.h#L151)）。

### 第 3 步：ResourceAdaptationProcessor 分派

```cpp
// call/adaptation/resource_adaptation_processor.cc:189
void ResourceAdaptationProcessor::OnResourceUsageStateMeasured(
    scoped_refptr<Resource> resource,
    ResourceUsageState usage_state) {
  RTC_DCHECK_RUN_ON(task_queue_);
```

先查 `resources_` 表丢弃已移除资源的信号，再 `switch`：`kOveruse → OnResourceOveruse`（[resource_adaptation_processor.cc:288](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L288)）、`kUnderuse → OnResourceUnderuse`（[resource_adaptation_processor.cc:232](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L232)）。另有一套 `previous_mitigation_results_` 日志去重（[resource_adaptation_processor.cc:213-228](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L213-L228)），失败原因相同就不重复打日志。

### 第 4 步：VideoStreamAdapter 算下一步（step 的数学）

`GetAdaptationDown()`（[video_stream_adapter.cc:405](../../../webrtc/call/adaptation/video_stream_adapter.cc#L405)）→ `GetAdaptationDownStep()`（[video_stream_adapter.cc:445](../../../webrtc/call/adaptation/video_stream_adapter.cc#L445)）。**降多少是写死的比例，不是"降 100kbps"这类码率量**：

```cpp
// call/adaptation/video_stream_adapter.cc:44
// For frame rate, the steps we take are 2/3 (down) and 3/2 (up).
// call/adaptation/video_stream_adapter.cc:150
int GetLowerResolutionThan(int pixel_count) {   // 3/5
  return (pixel_count * 3) / 5;
}
```

- 分辨率：`DecreaseResolution`（[video_stream_adapter.cc:485](../../../webrtc/call/adaptation/video_stream_adapter.cc#L485)）把 `max_pixels_per_frame` 设为当前 **3/5** 像素数（面积，不是边长），并 `set_target_pixels_per_frame(std::nullopt)`，`++counters.resolution_adaptations`。
- 帧率：`DecreaseFramerate`（[video_stream_adapter.cc:509](../../../webrtc/call/adaptation/video_stream_adapter.cc#L509)）把 `max_frame_rate` 设为 **2/3**，下限 `kMinFrameRateFps = 2`（[video_stream_adapter.cc:40](../../../webrtc/call/adaptation/video_stream_adapter.cc#L40)），`++counters.fps_adaptations`。
- 上行不对称：`IncreaseResolution` 用 `GetHigherResolutionThan` = 5/3，但 `max_pixels_per_frame` 要设成 **12/5** 才够（[video_stream_adapter.cc:56-70](../../../webrtc/call/adaptation/video_stream_adapter.cc#L56-L70) 解释了原因：源的原生分辨率不一定刚好匹配目标）。

选哪个维度由 `DegradationPreference` 决定（[video_stream_adapter.cc:461](../../../webrtc/call/adaptation/video_stream_adapter.cc#L461)）：

| `DegradationPreference` | 降 | 升 | 枚举位置 |
|---|---|---|---|
| `BALANCED` | 先试**降帧率**，不行再降分辨率 | 先试**升帧率**，不行再升分辨率 | [rtp_parameters.h:195](../../../webrtc/api/rtp_parameters.h#L195) |
| `MAINTAIN_FRAMERATE` | 只降分辨率 | 只升分辨率 | [rtp_parameters.h:191](../../../webrtc/api/rtp_parameters.h#L191) |
| `MAINTAIN_RESOLUTION` | 只降帧率 | 只升帧率 | [rtp_parameters.h:193](../../../webrtc/api/rtp_parameters.h#L193) |
| `MAINTAIN_FRAMERATE_AND_RESOLUTION` | `kAdaptationDisabled` | `kAdaptationDisabled` | [rtp_parameters.h:186](../../../webrtc/api/rtp_parameters.h#L186) |

⚠️ 注意 `DISABLED` 是 `MAINTAIN_FRAMERATE_AND_RESOLUTION` 的**别名**（[rtp_parameters.h:189](../../../webrtc/api/rtp_parameters.h#L189)），不是独立值。

### 第 5 步：ApplyAdaptation 与"防重复自适应"

```cpp
// call/adaptation/video_stream_adapter.cc:661
void VideoStreamAdapter::ApplyAdaptation(const Adaptation& adaptation,
                                         scoped_refptr<Resource> resource) {
  RTC_DCHECK_RUN_ON(&sequence_checker_);
  RTC_DCHECK_EQ(adaptation.validation_id_, adaptation_validation_id_);
  if (adaptation.status() != Adaptation::Status::kValid)
    return;
```

`validation_id_` 机制：每次 `GetAdaptationUp/Down` 都 `++adaptation_validation_id_`，所以"拿到提案后又被别的资源插队"会导致 id 不匹配而在 `RTC_DCHECK_EQ` 处暴露逻辑错误（release 下 DCHECK 不生效，但 `BroadcastVideoRestrictionsUpdate` 之前就已 return，状态不会错乱）。

随后记录 `awaiting_frame_size_change_`（[video_stream_adapter.cc:669-679](../../../webrtc/call/adaptation/video_stream_adapter.cc#L669-L679)），再 `BroadcastVideoRestrictionsUpdate`（[video_stream_adapter.cc:695](../../../webrtc/call/adaptation/video_stream_adapter.cc#L695)）。该函数做两件重要的事：

1. 用 `FilterRestrictionsByDegradationPreference`（[video_stream_adapter.cc:121](../../../webrtc/call/adaptation/video_stream_adapter.cc#L121)）**过滤**——例如 `MAINTAIN_FRAMERATE` 下会把 `max_frame_rate` 清成 `nullopt`，于是"降帧率"这个限制根本传不出去。
2. `if (last_filtered_restrictions_ == filtered) return;`（[video_stream_adapter.cc:701](../../../webrtc/call/adaptation/video_stream_adapter.cc#L701)）——**过滤后没变化就不广播**。这是 `MAINTAIN_FRAMERATE` 下 `fps_adaptations` 计数器会涨、但 sink 侧毫无动静的原因。

### 第 6 步：restrictions 的两个消费者（线程分叉点）

```cpp
// video/video_stream_encoder.cc:2943
void VideoStreamEncoderImpl::OnVideoSourceRestrictionsUpdated(...) {
  RTC_DCHECK_RUN_ON(&encoder_queue_);
  if (frame_cadence_adapter_) {
    frame_cadence_adapter_->UpdateVideoSourceRestrictions(
        restrictions.max_frame_rate());
  }
  ...
  worker_queue_->PostTask(SafeTask(..., [this, restrictions]() mutable {
        RTC_DCHECK_RUN_ON(worker_queue_);
        video_source_sink_controller_->SetRestrictions(std::move(restrictions));
        video_source_sink_controller_->PushSourceSinkSettings();
      }));
}
```

- **降帧率**在 encoder queue 立即生效（`FrameCadenceAdapter` 控制帧节奏）。
- **降分辨率**必须 post 到 worker queue，再经 `PushSourceSinkSettings()`（[video_source_sink_controller.cc:68](../../../webrtc/video/video_source_sink_controller.cc#L68)）→ `source_->AddOrUpdateSink(sink, wants)` 反向压给**采集源**。也就是说 WebRTC 的"降分辨率"默认是**让摄像头/采集器改输出尺寸**，不是让编码器缩放。

`OnVideoSourceRestrictionsUpdated` 有两个实现：`VideoStreamEncoderResourceManager`（[video_stream_encoder_resource_manager.cc:678](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L678)，只更新 `video_source_restrictions_` 并喂 `encode_usage_resource_->SetTargetFrameRate`）和 `VideoStreamEncoderImpl`（必须实现在 encoder queue 且额外 `RTC_DCHECK_RUN_ON(worker_queue_)` 的 lambda 里改 sink）。两者都在 [video_stream_encoder.cc:919-921](../../../webrtc/video/video_stream_encoder.cc#L919-L921) 注册到**同一个** `VideoStreamAdapter`。

### 第 7 步：码率→参数（`OnBitrateUpdated`）

```cpp
// video/video_stream_encoder.cc:2831
void VideoStreamEncoderImpl::OnBitrateUpdated(DataRate target_bitrate,
                                              DataRate link_allocation, ...) {
  RTC_DCHECK_GE(link_allocation, target_bitrate);
  if (!encoder_queue_.IsCurrent()) {  // 跨队列，PostTask 后重入
```

进入 encoder queue 后：
1. `frame_dropper_.SetRates((target_bitrate.bps() + 500) / 1000, framerate_fps)`（[video_stream_encoder.cc:2875](../../../webrtc/video/video_stream_encoder.cc#L2875)）——注意是 **kbps 整数**，`+500` 是四舍五入。
2. 构造 `EncoderRateSettings{VideoBitrateAllocation(), framerate_fps, link_allocation, target_bitrate}`，交给 `UpdateBitrateAllocation`（[video_stream_encoder.cc:2044](../../../webrtc/video/video_stream_encoder.cc#L2044)）。

`UpdateBitrateAllocation` 里才是 `VideoBitrateAllocator` 的调用点：

```cpp
// video/video_stream_encoder.cc:2050
if (rate_allocator_ && rate_settings.encoder_target > DataRate::Zero()) {
  new_allocation = rate_allocator_->Allocate(VideoBitrateAllocationParameters(
      rate_settings.encoder_target,
      rate_settings.rate_control.framerate_fps));
}
```

**注意：`VideoBitrateAllocator` 分配的是"码率如何在 simulcast/spatial/temporal 层间切分"，它不决定分辨率，也不决定帧率。** 分辨率/帧率早在第 4 步就由 `VideoStreamAdapter` 定好了（通过 sink wants 与 cadence adapter）。把这两件事混起来是另一个常见错误。

之后 `bitrate_adjuster_->AdjustRateAllocation`（[video_stream_encoder.cc:2068-2076](../../../webrtc/video/video_stream_encoder.cc#L2068-L2076)）按实测超发比压低分配，`SetEncoderRates`（[video_stream_encoder.cc:2096](../../../webrtc/video/video_stream_encoder.cc#L2096)）内部 `encoder_->SetRates(rate_control)`（[video_stream_encoder.cc:2137](../../../webrtc/video/video_stream_encoder.cc#L2137)）。`SetEncoderRates` 还顺手做两件事：通知 `frame_cadence_adapter_->UpdateLayerStatus(spatial_index, enabled)`（[video_stream_encoder.cc:2119-2125](../../../webrtc/video/video_stream_encoder.cc#L2119-L2125)），以及在 `bitrate.get_sum_bps() == 0` 时**直接 return 不调 encoder**（[video_stream_encoder.cc:2133-2134](../../../webrtc/video/video_stream_encoder.cc#L2133-L2134)，注释说明是担心编码器处理不了 0 码率）。

超发防护两端：`EncoderOvershootDetector` 用 3 秒滑窗算 `GetNetworkRateUtilizationFactor`，`EncoderBitrateAdjuster` 在统计不可信时（`frames_since_layout_change_ < 30`）按 **`kDefaultUtilizationFactor = 1.2`** 保守起步（[encoder_bitrate_adjuster.cc:193-195](../../../webrtc/video/encoder_bitrate_adjuster.cc#L193-L195)）。

这个 factor 的方向容易搞反，值得单独点明：它的定义是 **`utilization_factor = actual_bitrate / target_bitrate`**（[encoder_bitrate_adjuster.cc:295-296](../../../webrtc/video/encoder_bitrate_adjuster.cc#L295-L296) 的注释原文），所以是**除**而不是乘：

```cpp
// video/encoder_bitrate_adjuster.cc:338
uint32_t adjusted_layer_bitrate_bps = std::min(
    static_cast<uint32_t>(
        rates.bitrate.GetBitrate(si, ti) / utilization_factor + 0.5),
    rates.bitrate.GetBitrate(si, ti));
```

即"实测超发 20% → 把目标码率除以 1.2"= 压低 16.7%。两道夹紧：`link_utilization_factor` 下限 1.0（[encoder_bitrate_adjuster.cc:260-262](../../../webrtc/video/encoder_bitrate_adjuster.cc#L260-L262)，编码器没吃满就不许上调码率）、上限 2.0（[encoder_bitrate_adjuster.cc:263-266](../../../webrtc/video/encoder_bitrate_adjuster.cc#L263-L266)，注释明说"不要再往下降超过 50%，那种情况该让 `FrameDropper` 接手"）；`std::min(..., GetBitrate(si,ti))` 保证只会往下调。这个 50% 的交接点正是"码率控制"与"丢帧"两个机制的分界线。

### 第 8 步：丢帧（`FrameDropper`）

丢帧发生在**编码之前**，且与 `VideoStreamAdapter` 是两条独立通路：`VideoStreamAdapter` 决定"目标分辨率/帧率"，`FrameDropper` 决定"这一帧要不要真的扔掉"。

```cpp
// video/video_stream_encoder.cc:2323
frame_dropper_.Leak(framerate_fps);
const bool frame_dropping_enabled =
    !force_disable_frame_dropper_ &&
    !encoder_info_.has_trusted_rate_controller;
frame_dropper_.Enable(frame_dropping_enabled);
if (frame_dropping_enabled && frame_dropper_.DropFrame()) {
  ...
  ProcessDroppedFrame(video_frame,
      VideoStreamEncoderObserver::DropReason::kMediaOptimization);
  return;
}
```

漏桶机制：`Fill()` 在编码完成后累加实际帧大小（[video_stream_encoder.cc:3016](../../../webrtc/video/video_stream_encoder.cc#L3016)，`!keyframe` 作为 `delta_frame` 参数），`Leak()` 每帧减去 `target_bitrate_/input_framerate`（[frame_dropper.cc:127](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L127)），`UpdateRatio()` 在 `accumulator_ > accumulator_max_` 时把 `drop_ratio_` 推向 1（[frame_dropper.cc:152](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L152)）。`DropFrame()`（[frame_dropper.cc:176](../../../webrtc/modules/video_coding/utility/frame_dropper.cc#L176)）用平滑后的 `drop_ratio_` 算出"每保留 1 帧该丢几帧"，上限 `incoming_frame_rate_ * max_drop_duration_secs_`（默认 4 秒）。

**关键帧不会被丢**：`force_disable_frame_dropper_` 在屏幕共享多 temporal layer 时强制为 true（[video_stream_encoder.cc:1684-1689](../../../webrtc/video/video_stream_encoder.cc#L1684-L1689)，field trial `WebRTC-FrameDropper` 也能关掉），而更根本的是**丢帧点在 `EncodeVideoFrame` 之前**，一旦决定丢帧就 `return`，根本不会进编码器——所以不存在"丢了 I 帧导致花屏"的问题。

丢帧的**参考帧依赖**处理方式不是"选帧"，而是"把信息搬运到下一帧"：`ProcessDroppedFrame`（[video_stream_encoder.cc:3043](../../../webrtc/video/video_stream_encoder.cc#L3043)）把被丢帧的 `update_rect` 累加进 `accumulated_update_rect_`，下一帧编码时在 [video_stream_encoder.cc:2480-2493](../../../webrtc/video/video_stream_encoder.cc#L2480-L2493) 合并到 `out_frame`，保证屏幕共享的脏区不丢；若脏区与裁剪冲突则 `accumulated_update_rect_is_valid_ = false` 并 `clear_update_rect()`（保守降级为整帧）。

### 第 9 步：Simulcast 与 SVC

**Simulcast**：给多个独立编码器的同一个 `RateControlParameters`，由 `SimulcastEncoderAdapter::SetRates` 按 spatial index 切片：

```cpp
// media/engine/simulcast_encoder_adapter.cc:766
uint32_t stream_bitrate_kbps =
    parameters.bitrate.GetSpatialLayerSum(stream_idx) / 1000;
if (stream_bitrate_kbps > 0 && layer_context.is_paused()) {
  layer_context.set_is_keyframe_needed();
}
layer_context.set_is_paused(stream_bitrate_kbps == 0);
```

**每层独立自适应主要体现在码率分配上**（某层被分到 0 就 pause + 下次恢复时补关键帧），以及 `stream_parameters.framerate_fps = min(global_fps, layer_context.target_fps())`（[simulcast_encoder_adapter.cc:801-803](../../../webrtc/media/engine/simulcast_encoder_adapter.cc#L801-L803)）。但**分辨率/帧率的降级决策对整条流是全局的**——`VideoStreamAdapter` 只有一个 `current_restrictions_`，`GetSingleActiveLayerPixels` 在多 active 层时直接返回 `nullopt`（[video_stream_adapter.cc:749](../../../webrtc/call/adaptation/video_stream_adapter.cc#L749)），即**多流场景下 `VideoStreamAdapter` 主动放弃精细控制**，退化为按总像素处理。

**SVC**：SVC 的层结构看 `ScalabilityMode`，不看老结构体。`IsSimulcastOrMultipleSpatialLayers` 就是范例：

```cpp
// video/adaptation/video_stream_encoder_resource_manager.cc:792
if (simulcast_layers[0].scalability_mode.has_value() &&
    video_codec.numberOfSimulcastStreams == 1) {
  num_spatial_layers = ScalabilityModeToNumSpatialLayers(
      *simulcast_layers[0].scalability_mode);
}
```

这正是知识库规则 `check-scalability-mode-before-legacy-codec-structs` 与 `use-scalability-mode-helpers-over-switch`（位于 [knowledge_base/rules/modules/](../../../webrtc/knowledge_base/rules/modules/)）要求的形式：**先查 `GetScalabilityMode()` / `simulcast_layers[i].scalability_mode`，再回退到 `VP8()->numberOfTemporalLayers` 之类的老结构体**。反例就在同仓库里：[video_stream_encoder.cc:1662-1680](../../../webrtc/video/video_stream_encoder.cc#L1662-L1680) 为了算 `num_layers` 手工 switch 了 `VP8()`/`VP9()`/`H264()`，只对 AV1/H265 用了 `ScalabilityModeToNumTemporalLayers`——这是历史包袱，读代码时要意识到两条表示路径并存。

**按层丢弃**由分配结果驱动，不由 `VideoStreamAdapter` 驱动：`SetEncoderRates` 里 `UpdateLayerStatus(spatial_index, target_bitrate.GetSpatialLayerSum(spatial_index) > 0)` 告诉 `FrameCadenceAdapter` 哪层还活着；`SimulcastEncoderAdapter` 里 `set_is_paused(true)` 且码率归零后，该层不再出帧。

### 第 10 步：观察与调试

- `video/g3doc/adaptation.md` 是官方概览，但**已过时**：[adaptation.md:22](../../../webrtc/video/g3doc/adaptation.md#L22) 说 Resource "calls `SetUsageState(kOveruse)`"，而当前 API 是 `SetResourceListener` + `OnResourceUsageStateMeasured`；`SetUsageState` 只存在于 `call/adaptation/test/fake_resource.cc` 这类测试替身里。`Call::AddAdaptationResource` 那段仍然有效。
- `video/g3doc/stats.md:135` 起列出了 `bw_limited_resolution` / `cpu_limited_resolution` / `quality_limitation_reason` 等字段。
- 这些字段的填充在 `SendStatisticsProxy::OnAdaptationChanged`（[send_statistics_proxy.cc:1303](../../../webrtc/video/send_statistics_proxy.cc#L1303)）→ `UpdateAdaptationStats`（[send_statistics_proxy.cc:1327](../../../webrtc/video/send_statistics_proxy.cc#L1327)）。**`quality_limitation_reason` 的三选一有明确的偏袒**：

```cpp
// video/send_statistics_proxy.cc:1347
if (is_bandwidth_limited) {
  // We may be both CPU limited and bandwidth limited at the same time but
  // there is no way to express this in standardized stats. Heuristically,
  // bandwidth is more likely to be a limiting factor than CPU ...
  quality_limitation_reason_tracker_.SetReason(QualityLimitationReason::kBandwidth);
} else if (is_cpu_limited) {
```

即 getStats 里**永远不会同时报告 CPU 和带宽受限**，带宽优先。看到 `qualityLimitationReason == "bandwidth"` 不代表 CPU 没问题。
- `QualityLimitationReasonTracker::SetReason`（[quality_limitation_reason_tracker.cc:36](../../../webrtc/video/quality_limitation_reason_tracker.cc#L36)）做的是"状态机计时"：换原因时把时长累加到旧原因上，`DurationsMs()` 再把当前原因已停留的时间补上。
- 日志上看：`ResourceAdaptationProcessor` 会打 `Resource "X" signalled kOveruse. Adapted down successfully. Unfiltered adaptations: ...`（[resource_adaptation_processor.cc:220-222](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L220-L222)），`VideoStreamAdapter` 打 `Scaling down resolution, max pixels: N` / `Scaling down framerate: N`。

### 第 11 步：控制自适应的 field trial 清单

自适应是被 field trial 重度控制的子系统。以下每个都在本 commit 里 grep 确认过：

| Field trial | 影响 | 锚点 |
|---|---|---|
| `WebRTC-Video-BalancedDegradationSettings` | 提供 `pixels/fps/kbps/fps_diff/qp_low/qp_high` 配置表，决定 BALANCED 下的 `MinFps`/`MaxFps`/`CanAdaptUp`；**没配就等于用硬编码默认** | [balanced_degradation_settings.cc:29](../../../webrtc/rtc_base/experiments/balanced_degradation_settings.cc#L29) |
| `WebRTC-FrameDropper` | 设为 `Disabled` 则 `force_disable_frame_dropper_ = true`，**整个 `FrameDropper` 失效** | [video_stream_encoder.cc:109](../../../webrtc/video/video_stream_encoder.cc#L109)、[video_stream_encoder.cc:1688](../../../webrtc/video/video_stream_encoder.cc#L1688) |
| `WebRTC-PixelLimitResource` | 唯一启用 `PixelLimitResource` 的开关（`target_pixels/interval/reason/toggle`），用于测试"按像素数强行限制"；`reason` 可指定 `cpu` 或 `quality` | [pixel_limit_resource.cc:58](../../../webrtc/video/adaptation/pixel_limit_resource.cc#L58) |
| `WebRTC-CpuLoadEstimator` | 解析 `tau` 覆盖 `CpuOveruseOptions::filter_time_ms`，切换编码耗时估计器的平滑时间常数 | [overuse_frame_detector.cc:498](../../../webrtc/video/adaptation/overuse_frame_detector.cc#L498)、[overuse_frame_detector.h:173](../../../webrtc/video/adaptation/overuse_frame_detector.h#L173) |
| `WebRTC-QpParsingKillSwitch` | 启用后 `qp_parsing_allowed_ = false`，编码器不自带 QP 时就不再解析码流 QP → **QualityScaler 收不到样本，静默失效** | [video_stream_encoder.cc:878](../../../webrtc/video/video_stream_encoder.cc#L878)、[video_stream_encoder.cc:2600](../../../webrtc/video/video_stream_encoder.cc#L2600) |

另外 `experiment_cpu_load_estimator`（来自 `VideoStreamEncoderSettings`，不是 field trial 字符串）会走 [video_stream_encoder_resource_manager.cc:663-665](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L663-L665) 把 `filter_time_ms` 设成 5 秒。

**`WebRTC-QpParsingKillSwitch` 这条最阴**：它不是"降低"质量自适应的灵敏度，而是让 `QualityScalerResource::OnEncodeCompleted` 的 `if (quality_scaler_ && encoded_image.qp_ >= 0)` 条件（[quality_scaler_resource.cc:76](../../../webrtc/video/adaptation/quality_scaler_resource.cc#L76)）永远为假。此时 Resource 仍然 `is_started()`、仍然注册在 processor 里、getStats 里 `quality_settings` 仍然显示"支持缩放"（[video_stream_encoder_resource_manager.cc:752-756](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L752-L756)），**但永远不会上报任何 overuse/underuse**。排查"质量自适应不工作"时必须先看这里。

---

## 必答问题

### Q1：同一时刻带宽下降且 CPU 过载，先降什么、后降什么？

**代码里没有"带宽优先于 CPU"或反之的排序**。真实规则在 `ResourceAdaptationProcessor`：

```cpp
// call/adaptation/resource_adaptation_processor.cc:288
ResourceAdaptationProcessor::OnResourceOveruse(reason_resource) {
  Adaptation adaptation = stream_adapter_->GetAdaptationDown();
  if (adaptation.status() == Adaptation::Status::kLimitReached) { ... }
  if (adaptation.status() != Adaptation::Status::kValid) { ...return kRejectedByAdapter; }
  UpdateResourceLimitations(reason_resource, adaptation.restrictions(),
                            adaptation.counters());
  stream_adapter_->ApplyAdaptation(adaptation, reason_resource);
```

**结论是"先到先降，逐级加深，一次只降一步"**：

1. 两个 Resource 各自在**不同时间点**越阈值（`EncodeUsageResource` 每 5 秒查一次编码耗时；`BandwidthQualityScaler` 每 5 秒查一次码率-分辨率匹配）。谁的信号先到 adaptation queue，谁就消耗掉"这一步"。
2. **一步只走一个维度一次 ×3/5 或 ×2/3**，降完 `awaiting_frame_size_change_` 被置上（[video_stream_adapter.cc:669-679](../../../webrtc/call/adaptation/video_stream_adapter.cc#L669-L679)），后续 `GetAdaptationDownStep` 会对 `MAINTAIN_FRAMERATE` 返回 `kAwaitingPreviousAdaptation`（[video_stream_adapter.cc:453-459](../../../webrtc/call/adaptation/video_stream_adapter.cc#L453-L459)）——**必须等采集侧真的把分辨率降下来**，才允许下一步。这是硬性的串行化。
3. 两个资源都降过之后，各自在 `adaptation_limits_by_resources_` 里有一条记录；`FindMostLimitedResources()`（[resource_adaptation_processor.cc:320](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L320)）用 `counters.Total()` 比较，**取限制最深的那一个作为全局限制**。注意 § 里存的**不是"该资源自己降了几步"，而是该资源最后一次触发那一刻的全局层级**——`OnResourceOveruse` 把 `adaptation.restrictions()/counters()`（即 `current_restrictions_` 再加一步的全局值）直接塞进去（[resource_adaptation_processor.cc:308-309](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L308-L309) → `UpdateResourceLimitations` 的 `adaptation_limits = {...}` 覆盖式赋值，[resource_adaptation_processor.cc:353](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L353)）。所以 `counters` 在上行时会随全局降级一起**递减**，不是单调递增的"罪状计数"。
4. **上行（恢复）方向 CPU/带宽差别很大**：`OnResourceUnderuse` 要求调用者是 `most_limited_resources` 之一（[resource_adaptation_processor.cc:257-264](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L257-L264)），且若最受限资源不唯一，**必须所有资源都报 underuse 才允许升**（[resource_adaptation_processor.cc:266-276](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L266-L276)）。所以"带宽恢复了但 CPU 还在过载"不会升分辨率——这一侧确实有优先级，且是"最受限者一票否决"。
5. 维度选择与触发源**无关**，只看 `DegradationPreference`。默认值在 [video_stream_encoder_resource_manager.cc:287-288](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L287-L288) 是 `MAINTAIN_FRAMERATE_AND_RESOLUTION`——**默认什么都不降**，必须由上层（`SetSource(source, degradation_preference)`）显式设置。

所以准确回答是：**先降"谁先报"的那一个，维度由 degradation preference 决定，一次一步且必须等生效；恢复时以"限制最深的资源"为准，且多资源并列时需全体同意。**

### Q2：只听声音的会议（视频关闭），这套逻辑还会跑吗？

**不会跑，但有前提**。逐条验证：

1. `VideoStreamAdapter` / `ResourceAdaptationProcessor` / 三个 Resource 全部由 `VideoStreamEncoderImpl` 构造并持有（[video_stream_encoder.h:508](../../../webrtc/video/video_stream_encoder.h#L508) 的 `video_stream_adapter_`、[video_stream_encoder.cc:911-913](../../../webrtc/video/video_stream_encoder.cc#L911-L913) 的 `resource_adaptation_processor_`）。这些对象生命周期绑在 `VideoStreamEncoder` 上。
2. `VideoStreamEncoder` 由 `VideoSendStreamImpl` 持有（[video_send_stream_impl.cc:386-406](../../../webrtc/video/video_send_stream_impl.cc#L386-L406)）。纯音频会话不协商 video m-line → 不创建 `VideoSendStream` → 不创建 `VideoStreamEncoder` → **整套对象根本不存在**。
3. 反证：`ResourceAdaptationProcessor` 析构时 `RTC_DCHECK(resources_.empty())`（[resource_adaptation_processor.cc:91-93](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L91-L93)），Resource 由 `StopManagedResources()` 在 `ShutdownOnEncoderQueue()` 里移除（[video_stream_encoder_resource_manager.cc:374-393](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L374-L393)、[video_stream_encoder.cc:990](../../../webrtc/video/video_stream_encoder.cc#L990)）——这种成对的生命周期管理本身就说明它附着在视频发送流上。
4. 但**"视频 m-line 存在、只是暂时停发"不等于视频关闭**：`OnBitrateUpdated(DataRate::Zero())` 只会让 `EncoderPaused()` 为真（[video_stream_encoder.cc:2014-2022](../../../webrtc/video/video_stream_encoder.cc#L2014-L2022)），encoder 对象、Resource、`OveruseFrameDetector` 的周期任务**都还活着**。此时 `CheckForOveruse` 因为没有新样本，`encode_usage_percent_` 保持旧值，仍可能周期性触发。所以"静音/暂停视频"与"没协商视频"是两种完全不同的状态。
5. 另外 CPU 检测还有两道关闭开关：`encoder_info().enable_cpu_overuse_detection == false` 时 `ConfigureEncodeUsageResource` 会 `StopCheckForOveruse` 并移除资源（[video_stream_encoder_resource_manager.cc:344-352](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L344-L352)）；`is_hardware_accelerated` 的编码器阈值被抬到 high=200 / low=150（[video_stream_encoder_resource_manager.cc:659-662](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L659-L662)），实际上等于**基本不会触发 CPU 自适应**（利用率很难超 200%）。

### Q3：完整链路图（Resource → VideoStreamAdapter → 编码器参数）

```mermaid
flowchart TD
    subgraph 触发["① 三个触发源（互斥的类，不同队列）"]
        BW["BandwidthQualityScalerResource<br/>BandwidthQualityScaler::CheckBitrate()<br/>每5s，容差0.95/0.8"]
        CPU["EncodeUsageResource<br/>OveruseFrameDetector::CheckForOveruse()<br/>每5s，high85%/low42%，连续2次"]
        QP["QualityScalerResource<br/>QualityScaler::CheckQp()<br/>每2s，QP>high 或 丢帧≥60%"]
    end
    subgraph 决策["② adaptation queue（串行）"]
        P1["ResourceAdaptationProcessor::<br/>OnResourceUsageStateMeasured<br/>RTC_DCHECK_RUN_ON(task_queue_)"]
        P2["OnResourceOveruse / OnResourceUnderuse"]
        A1["VideoStreamAdapter::GetAdaptationDown/Up<br/>RTC_DCHECK_RUN_ON(&sequence_checker_)"]
        A2["DecreaseResolution(×3/5) 或 DecreaseFramerate(×2/3)<br/>按 DegradationPreference 选"]
        A3["AdaptationConstraint::IsAdaptationUpAllowed<br/>（仅 up 方向）"]
        A4["UpdateResourceLimitations + FindMostLimitedResources<br/>按 counters.Total() 比大小"]
        A5["ApplyAdaptation → BroadcastVideoRestrictionsUpdate<br/>FilterRestrictionsByDegradationPreference 过滤"]
    end
    subgraph 执行["③ encoder_queue_ 生效"]
        E1["VideoStreamEncoderImpl::<br/>OnVideoSourceRestrictionsUpdated"]
        E2["FrameCadenceAdapter::<br/>UpdateVideoSourceRestrictions(max_fps)"]
        E3["worker_queue_ PostTask →<br/>VideoSourceSinkController::PushSourceSinkSettings<br/>→ source->AddOrUpdateSink(wants)"]
        E4["OnBitrateUpdated → UpdateBitrateAllocation<br/>VideoBitrateAllocator::Allocate<br/>→ EncoderBitrateAdjuster<br/>→ encoder->SetRates(rate_control)"]
        E5["FrameDropper::DropFrame()<br/>编码前丢帧，不可丢关键帧"]
    end
    BW --> P1
    CPU --> P1
    QP --> P1
    P1 --> P2 --> A1 --> A2 --> A3 --> A4 --> A5
    A5 --> E1
    E1 --> E2
    E1 --> E3
    E4 --> E5
```

注意图中的**两个平行出口**：`A5` 只影响"采集什么尺寸/帧率"（E2/E3），**不直接改码率**；`E4` 的码率来自 07 的带宽估计（`VideoSendStreamImpl::OnBitrateUpdated` → `video_stream_encoder_->OnBitrateUpdated`），不由 `VideoStreamAdapter` 产生。这是把本文与 07/08 接起来的关键。

---

## handoff

- **向上（07 带宽估计）**：`OnBitrateUpdated(target_bitrate, link_allocation, fraction_lost, rtt, cwnd_reduce_ratio)` 是 07 的唯一入口（[video_stream_encoder.cc:3214](../../../webrtc/video/video_stream_encoder.cc#L3214) 的门面 → 2831 的实现）。`link_allocation` 一定 ≥ `target_bitrate`。带宽估计本身**不直接调 VideoStreamAdapter**；它通过 ①`frame_dropper_.SetRates` ②`VideoBitrateAllocator` ③注册在 `kQuality` 下的 `BandwidthQualityScalerResource` 三条路间接影响画质。
- **向下（08 实际编码）**：自适应只通过三种方式碰到编码器 —— `encoder_->SetRates(RateControlParameters)`（[video_stream_encoder.cc:2137](../../../webrtc/video/video_stream_encoder.cc#L2137)）、编码前的 `FrameDropper` 丢帧、以及让采集源改尺寸。**编码器自己不做分辨率决策**。08 侧观察 `SetRates` 收到的 `bitrate`（已过 `EncoderBitrateAdjuster` 压低）与 `framerate_fps`（`GetInputFramerateFps`，[video_stream_encoder.cc:2081](../../../webrtc/video/video_stream_encoder.cc#L2081)）即可。
- **与 12（E2EE / SFrame）**：无直接代码耦合，但 SFrame 加密带来的每帧固定开销（header + per-frame tag）会抬升实际线上码率，而 `BandwidthQualityScaler` 只看到**加密前**的 `encoded_image_size_bytes`（[bandwidth_quality_scaler_resource.cc:79-90](../../../webrtc/video/adaptation/bandwidth_quality_scaler_resource.cc#L79-L90) 传入的是编码输出大小）。所以开 SFrame 后 `CheckBitrate` 会低估真实占用，自适应会**偏晚**才降分辨率。这是一条值得在 12 里交叉验证的推断，本文未在 SFrame 路径上实测。
- **未确认**：本次未编译、未运行单测，全部结论来自静态阅读；`RTC_DCHECK` 在 release 构建下不生效，因此"防重复自适应"在 release 下的实际时序强度未验证。

---

## 读源码时的坑

1. **目录名是陷阱：自适应核心在 `call/adaptation/`，不在 `video/adaptation/`。**
   `video/adaptation/` 里只有 Resource 实现和 constraint（`encode_usage_resource`、`quality_scaler_resource`、`bandwidth_quality_scaler_resource`、`overuse_frame_detector`、`bitrate_constraint`、`balanced_constraint`、`pixel_limit_resource`），**没有** `video_stream_adapter.cc`。同时 `api/adaptation/` 只有 `resource.h` + `resource.cc`；`resource_adaptation.h` 与 `api/video/video_source_restrictions.h` **在这个 commit 不存在**（`VideoSourceRestrictions` 在 [call/adaptation/video_source_restrictions.h](../../../webrtc/call/adaptation/video_source_restrictions.h)）。按直觉找文件会全部扑空。

2. **`VideoAdaptationReason` 里没有 "bandwidth"。**
   [video_adaptation_reason.h:16](../../../webrtc/api/video/video_adaptation_reason.h#L16) 只有 `{kQuality, kCpu}`。带宽受限被注册成 `kQuality`（[video_stream_encoder_resource_manager.cc:570](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L570)），和 QP 质量受限**共用同一个 reason bucket**。想看"带宽 vs 质量"的区分只能看 `Resource::Name()` 字符串，或者去 `SendStatisticsProxy` 里看 `bw_limited_layers_` / `internal_encoder_scaler_` 这些旁路标志（[send_statistics_proxy.cc:1334-1336](../../../webrtc/video/send_statistics_proxy.cc#L1334-L1336)）。**"getStats 报了 bandwidth limited 就是带宽触发的自适应"这个推断是错的。**

3. **`BandwidthQualityScaler` 的返回值命名与实际语义相反。**
   `kLowBitRate` 表示"码率相对该分辨率偏低"→ 分辨率该降 → 但它调用的是 `OnReportUsageBandwidthLow()` → `kUnderuse`；`kHighBitRate` 才是"码率相对偏高 → 分辨率太小" → `OnReportUsageBandwidthHigh()` → `kOveruse`。见 [bandwidth_quality_scaler.cc:131-138](../../../webrtc/modules/video_coding/utility/bandwidth_quality_scaler.cc#L131-L138) 与 [bandwidth_quality_scaler_resource.cc:71-77](../../../webrtc/video/adaptation/bandwidth_quality_scaler_resource.cc#L71-L77) 对照。凭名字直觉读会把自适应方向搞反。

4. **`FilterRestrictionsByDegradationPreference` 会静默吞掉限制，但计数器照样涨。**
   `MAINTAIN_FRAMERATE` 下 `max_frame_rate` 被清成 `nullopt`（[video_stream_adapter.cc:127-128](../../../webrtc/call/adaptation/video_stream_adapter.cc#L127-L128)），于是 `BroadcastVideoRestrictionsUpdate` 的 `if (last_filtered_restrictions_ == filtered) return;`（[video_stream_adapter.cc:701](../../../webrtc/call/adaptation/video_stream_adapter.cc#L701)）直接返回，sink 侧毫无变化——但 `DecreaseFramerate` 已经把 `fps_adaptations` 加了 1（[video_stream_adapter.cc:535](../../../webrtc/call/adaptation/video_stream_adapter.cc#L535)）。结果：**counters 显示"降过帧率"，实际画面帧率没变**。看 `num_framerate_reductions` 判断实际行为会被骗。

5. **硬件编码器几乎不会触发 CPU 自适应。**
   `is_hardware_accelerated` 时阈值被改成 low=150 / high=200（[video_stream_encoder_resource_manager.cc:659-662](../../../webrtc/video/adaptation/video_stream_encoder_resource_manager.cc#L659-L662)），而 `encode_usage_percent` 是"编码耗时 / 目标帧间隔"的百分比，要连续 2 次超过 200% 才 `AdaptDown`（[overuse_frame_detector.h:53](../../../webrtc/video/adaptation/overuse_frame_detector.h#L53) 的 `high_threshold_consecutive_count = 2`）。在 `MAINTAIN_FRAMERATE_AND_RESOLUTION`（默认）下还会被 `kAdaptationDisabled` 全部拦掉（[video_stream_adapter.cc:479-480](../../../webrtc/call/adaptation/video_stream_adapter.cc#L479-L480)）。所以"CPU 高就自动降分辨率"在默认配置下**不成立**。

6. **`CpuOveruseOptions` 的 low 阈值是"由 high 算出来的"，不是独立配置。**
   [overuse_frame_detector.h:39-40](../../../webrtc/video/adaptation/overuse_frame_detector.h#L39-L40)：`low = (high - 1) / 2`。所以硬编下 high=200 时 low=99——注释解释这个 2 倍宽的区间是为了让 libyuv 的缩放步长不会一次跨过整个区间（"when squared"）。手改 high 会隐式改 low。

7. **恢复（adapt up）被指数退避卡住，不是"带宽回来就立刻升"。**
   `kStandardRampUpDelayMs = 40s`、`kQuickRampUpDelayMs = 10s`、`kMaxRampUpDelayMs = 240s`、`kRampUpBackoffFactor = 2.0`（[overuse_frame_detector.cc:51-56](../../../webrtc/video/adaptation/overuse_frame_detector.cc#L51-L56)）。如果上次升完没多久又开始过载，`current_rampup_delay_ms_` 会翻倍（[overuse_frame_detector.cc:610-622](../../../webrtc/video/adaptation/overuse_frame_detector.cc#L610-L622)），最多退到 4 分钟。此外 `OnResourceUnderuse` 还有"多资源并列需全体同意"的门槛（[resource_adaptation_processor.cc:266-276](../../../webrtc/call/adaptation/resource_adaptation_processor.cc#L266-L276)）。**"降容易升极难"是设计意图，不是 bug。**

8. **官方 `video/g3doc/adaptation.md` 已经过时，不要照抄。**
   [adaptation.md:22](../../../webrtc/video/g3doc/adaptation.md#L22) 写 Resource "calls `SetUsageState(kOveruse)`"——当前 `Resource` 接口是 `SetResourceListener()`，`SetUsageState` 只出现在测试替身 [fake_resource.cc:32](../../../webrtc/call/adaptation/test/fake_resource.cc#L32) 和集成测试里。文档还提到 `AdaptedVideoTrackSource` 作为推荐基类，但**实际上 `VideoStreamEncoderImpl::OnVideoSourceRestrictionsUpdated` 是直接操作 `VideoSourceSinkController`**，不经过 `AdaptedVideoTrackSource`。文档的"Overview / Degradation Preference / Resources 三类"部分仍然准确，实现细节部分要打折。

9. **`FrameDropper` 丢帧点决定了它不可能破坏参考帧结构，但会丢屏幕共享脏区。**
   丢帧发生在 `EncodeVideoFrame` 之前（[video_stream_encoder.cc:2330-2342](../../../webrtc/video/video_stream_encoder.cc#L2330-L2342)），被丢的帧从未进编码器，所以不存在"P 帧参考了被丢帧"的问题。代价是 `update_rect` 必须靠 `accumulated_update_rect_` 搬运（[video_stream_encoder.cc:3046-3047](../../../webrtc/video/video_stream_encoder.cc#L3046-L3047)）；当脏区与裁剪尺寸冲突时会 `accumulated_update_rect_is_valid_ = false` 并退化为整帧刷新（[video_stream_encoder.cc:2470-2477](../../../webrtc/video/video_stream_encoder.cc#L2470-L2477)）——屏幕共享场景下丢帧会导致**整帧带宽尖峰**。

10. **"老体系"其实已经被完全替换，别再找 `OnResourceUnderuse` 的旧签名。**
    任务背景里提到的"老的 `VideoStreamEncoder::OnResourceUnderuse` 与新的 Resource 体系并存"——按当前 commit 验证：`VideoStreamEncoder` 上**没有** `OnResourceUnderuse`/`OnResourceOveruse` 公有方法，`VideoAdaptationReason` 只剩 `{kQuality, kCpu}` 两个值（历史上有过 `kBandwidth`）。唯一残留的是 `VideoStreamEncoderImpl::AddAdaptationResource` 把外部资源一律映射成 `kCpu`（[video_stream_encoder.cc:1044-1058](../../../webrtc/video/video_stream_encoder.cc#L1044-L1058)，注释明说 "Map any externally added resources as kCpu for the sake of stats reporting"）。所以**只剩一条路**，但资源→reason 的映射仍是上的历史妥协。
