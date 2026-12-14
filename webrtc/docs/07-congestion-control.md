---
doc_id: 07-congestion-control
title: 拥塞控制与带宽分配
owner: congestion
status: done
confidence: high
generated_at: 2026-12-14
---

# 拥塞控制与带宽分配

## 一句话定位

`RtpTransportControllerSend` 是网络线程上的枢纽，它把「估计（estimate）→ 分配（allocate）→ 执行（pace）」三件套串成一个 25ms 周期的闭环：GoogCC 看反馈算出 `TargetTransferRate`，`BitrateAllocator` 在多条流之间切分带宽，`TaskQueuePacedSender` 按预算把包匀速挤上网线。

## 0. 先定基线：当前默认是哪一套

CC 是 WebRTC 重构最频繁的区域，本仓库（commit `66bfea4895`）里并存着新旧两代东西。**先看判据，再读细节**。

| 位置 | 事实 | 结论 |
| --- | --- | --- |
| [rtp_transport_controller_send.cc:752](../../../webrtc/call/rtp_transport_controller_send.cc#L752) | `GoogCcNetworkControllerFactory factory(...)` 硬编码创建 | 默认后端是 GoogCC |
| [goog_cc_factory.cc:39-50](../../../webrtc/api/transport/goog_cc_factory.cc#L39-L50) | `ParseMode` 默认返回 `Mode::kGoogCc` | 无 trial 时走 GoogCC |
| [rtp_transport_controller_send.h:199](../../../webrtc/call/rtp_transport_controller_send.h#L199) | `TaskQueuePacedSender pacer_;` 是**值成员** | 新 Pacer 已完全取代旧 `PacedSender` |
| [rtp_transport_controller_send.h:213](../../../webrtc/call/rtp_transport_controller_send.h#L213) | `std::unique_ptr<NetworkControllerInterface> controller_` | 面向接口，可换后端 |

三句话总结：

1. **带宽估计**：默认 `GoogCcNetworkController`，不是 `SendSideBandwidthEstimation`（后者只是 GoogCC *内部*的一个组件，见 §B）。
2. **Pacer**：`TaskQueuePacedSender`（内含 `PacingController`），旧的 `PacedSender` + `IntervalBudget` 组合已不在生产路径上。
3. **`modules/remote_bitrate_estimator/`**：**不是**默认的发送侧 BWE。它现在是接收侧 REMB 估计器 + `AimdRateControl` 的宿主，只在没有 transport-cc 时兜底（详见坑 #1）。

> ⚠️ 任务书里说的「AimdRateControl 融合 delay-based 与 loss-based」在当前代码里**不成立**，这是一个必须纠正的前提，见坑 #1。

## 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant Net as network thread
    participant RTCS as RtpTransportControllerSend
    participant P as TaskQueuePacedSender<br/>(PacingController)
    participant R as PacketRouter
    participant CC as GoogCcNetworkController
    participant BA as BitrateAllocator
    participant VS as VideoSendStreamImpl

    Note over Net: 稳态：25ms 周期任务
    RTCS->>RTCS: controller_task_ → UpdateControllerWithTimeInterval()
    RTCS->>P: pacer_.QueueSizeData()
    RTCS->>CC: OnProcessInterval({at_time, pacer_queue})
    CC->>CC: bandwidth_estimation_.UpdateEstimate(at_time)
    CC-->>RTCS: NetworkControlUpdate{pacer_config, target_rate, probe_clusters}
    RTCS->>P: SetConfig(pacer_config)
    RTCS->>RTCS: PostUpdates() → control_handler_->SetTargetRate()
    RTCS->>BA: observer_(Call) → OnTargetTransferRate → OnNetworkEstimateChanged(msg)
    BA->>BA: AllocateBitrates() → ReallocateAndNotifyObservers()
    BA->>VS: OnBitrateUpdated(BitrateAllocationUpdate)
    VS->>VS: video_stream_encoder_->OnBitrateUpdated(...)  [H6→08]

    Note over Net: 反馈回路：包到达时序
    RTCS->>P: EnqueuePackets() (发包)
    P->>R: SendPacket(packet, PacedPacketInfo)
    R->>RTCS: OnSentPacket() → transport_feedback_adapter_.AddPacket()
    Note over RTCS: 远端回 TransportFeedback
    RTCS->>RTCS: HandleTransportPacketsFeedback(feedback)
    RTCS->>CC: OnTransportPacketsFeedback(report)
    CC->>CC: delay_based_bwe_->IncomingPacketFeedbackVector()
    CC->>CC: bandwidth_estimation_.UpdateLossBasedEstimator()
    CC-->>RTCS: NetworkControlUpdate (闭环重新开始)
```

## 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `RtpTransportControllerSend` | [rtp_transport_controller_send.cc:94](../../../webrtc/call/rtp_transport_controller_send.cc#L94) | 枢纽。持有 pacer、controller、control_handler，全部 `RTC_DCHECK_RUN_ON(network_thread_)` |
| `TaskQueuePacedSender` | [task_queue_paced_sender.h:40](../../../webrtc/modules/pacing/task_queue_paced_sender.h#L40) | 新 Pacer 外壳，把线程安全 + 延迟任务调度包给 task queue |
| `PacingController` | [pacing_controller.h:44](../../../webrtc/modules/pacing/pacing_controller.h#L44) | 真正的节流逻辑：预算、优先级、探测 |
| `PrioritizedPacketQueue` | [prioritized_packet_queue.h:110](../../../webrtc/modules/pacing/prioritized_packet_queue.h#L110) | 5 级优先级队列（`kNumPriorityLevels = 5`），预算耗尽时包在这里排队 |
| `IntervalBudget` | [interval_budget.h:21](../../../webrtc/modules/pacing/interval_budget.h#L21) | leaky bucket 预算。**注意：已不在 PacingController 内使用**（坑 #2） |
| `BitrateProber` | [bitrate_prober.h:49](../../../webrtc/modules/pacing/bitrate_prober.h#L49) | 探测：主动发高码率包串测链路容量 |
| `BitrateAllocator` | [bitrate_allocator.cc:422](../../../webrtc/call/bitrate_allocator.cc#L422) | 多流共享总带宽的切分（`AllocateBitrates` 是自由函数） |
| `MediaStreamAllocationConfig` | [bitrate_allocator.h:57](../../../webrtc/call/bitrate_allocator.h#L57) | 每条流的能力声明：min/max/pad/priority/enforce_min |
| `GoogCcNetworkController` | [goog_cc_network_control.cc:93](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L93) | GoogCC 总装：持有下面三个估计器 |
| `DelayBasedBwe` | [delay_based_bwe.cc:71](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L71) | 延迟梯度腿，内含两个 `TrendlineEstimator`（音/视频分开） |
| `TrendlineEstimator` | [trendline_estimator.cc:247](../../../webrtc/modules/congestion_controller/goog_cc/trendline_estimator.cc#L247) | 对到达延迟做线性回归，判 overuse |
| `SendSideBandwidthEstimation` | [send_side_bandwidth_estimation.cc:413](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L413) | **融合点**：把 delay limit 与 loss 结论合成 `current_target_` |
| `LossBasedBweV2` | [loss_based_bwe_v2.cc:83](../../../webrtc/modules/congestion_controller/goog_cc/loss_based_bwe_v2.cc#L83) | 新 loss-based 腿（`IsEnabled()` 取决于 trial，见坑 #1） |
| `AimdRateControl` | [aimd_rate_control.cc:149](../../../webrtc/modules/remote_bitrate_estimator/aimd_rate_control.cc#L149) | **只在旧接收侧路径**（`remote_bitrate_estimator_*`）里用 |
| `CongestionControlHandler` | [control_handler.h:29](../../../webrtc/modules/congestion_controller/rtp/control_handler.h#L29) | 去重/暂存 `TargetTransferRate`，避免重复下发编码器 |
| `TransportFeedbackAdapter` | [transport_feedback_adapter.h:68](../../../webrtc/modules/congestion_controller/rtp/transport_feedback_adapter.h#L68) | 记录发送历史，生成 `SentPacket`、算 in-flight |

## 逐步走查

### A. 三件套的枢纽接口

**第 1 步 · 构造：Pacer 先于 Controller 存在。**
[rtp_transport_controller_send.cc:94-128](../../../webrtc/call/rtp_transport_controller_send.cc#L94-L128) 的初始化列表里 `pacer_(...)` 在第 100 行就以 `&packet_router_` 为 `PacketSender` 构造好了，而 `controller_` 此刻还是空的。原因：pacer 要能被随时暂停/配置，且 `MaybeCreateControllers()` 里有 `RTC_DCHECK(!controller_)`，说明控制器是**延迟创建**的。

初始 `PacerConfig` 由 `ConvertConstraints(...).starting_rate` 推出（第 106-111 行），即"先按起始码率起跑，等 BWE 收敛再修正"。

**第 2 步 · 延迟创建控制器：网络必须先可用。**
[rtp_transport_controller_send.cc:735-762](../../../webrtc/call/rtp_transport_controller_send.cc#L735-L762)：

```cpp
if (!network_available_ || !observer_)
  return;                                    // 双重门：网通 + 有 observer
control_handler_ = std::make_unique<CongestionControlHandler>();
...
GoogCcNetworkControllerFactory factory({.feedback_type = preferred_rtcp_cc_ack_type_});
controller_ = factory.Create(initial_config_);
process_interval_ = factory.GetProcessInterval();   // 25ms
```

`GetProcessInterval()` 在 [goog_cc_factory.cc:90-93](../../../webrtc/api/transport/goog_cc_factory.cc#L90-L93) 返回 `TimeDelta::Millis(25)`。**这个 25ms 是整条 CC 环路的心跳**，后面算延迟时要用到。

**第 3 步 · 两条周期任务。**
[rtp_transport_controller_send.cc:784-805](../../../webrtc/call/rtp_transport_controller_send.cc#L784-L805) 起了两个 `RepeatingTaskHandle`：

- `pacer_queue_update_task_`，周期 `kPacerQueueUpdateInterval = 25ms`（[第 66 行](../../../webrtc/call/rtp_transport_controller_send.cc#L66)）：把 `pacer_.ExpectedQueueTime()` 塞进 `control_handler_->SetPacerQueue()`，然后 `UpdateControlState()`。**这是"pacer 队列长度"反馈回 CC 的通路**——拥塞窗口 pushback 靠它。
- `controller_task_`，周期 = `process_interval_`：调 `UpdateControllerWithTimeInterval()`。

**第 4 步 · 把时钟脉冲喂给估计器。**
[rtp_transport_controller_send.cc:807-813](../../../webrtc/call/rtp_transport_controller_send.cc#L807-L813)：

```cpp
ProcessInterval msg;
msg.at_time = env_.clock().CurrentTime();
msg.pacer_queue = pacer_.QueueSizeData();
PostUpdates(controller_->OnProcessInterval(msg));
```

注意这里传的是 `QueueSizeData()`（字节），而第 3 步传的是 `ExpectedQueueTime()`（时间）。两个不同量的同名函数容易看混。

**第 5 步 · 回写的四路分发（枢纽的核心）。**
[rtp_transport_controller_send.cc:821-836](../../../webrtc/call/rtp_transport_controller_send.cc#L821-L836) 是**整个子系统最重要的 15 行**：

```cpp
if (update.congestion_window) { congestion_window_size_ = *update.congestion_window; UpdateCongestedState(); }
if (update.pacer_config)      { pacer_.SetConfig(*update.pacer_config); }
if (!update.probe_cluster_configs.empty()) { pacer_.CreateProbeClusters(std::move(...)); }
if (update.target_rate)       { control_handler_->SetTargetRate(*update.target_rate); UpdateControlState(); }
```

四路分别去：拥塞窗口（→ pacer 的 `SetCongested`）、pacer 速率、探测簇、目标码率（→ 编码器）。`NetworkControlUpdate` 的字段定义在 [network_types.h:301-315](../../../webrtc/api/transport/network_types.h#L301-L315)。

### B. 带宽估计：delay-based 与 loss-based

**第 6 步 · 反馈进入估计器。**
[rtp_transport_controller_send.cc:713-725](../../../webrtc/call/rtp_transport_controller_send.cc#L713-L725)：

```cpp
feedback_demuxer_.OnTransportFeedback(feedback);        // 先分发给各 stream
if (controller_) PostUpdates(controller_->OnTransportPacketsFeedback(feedback));
ect1_policy_.OnPacketsFeedback(...);
UpdateCongestedState();
```

`feedback_demuxer_` 先走一遍是为了让 `RtpVideoSender` 也能看到反馈（它要算丢包/重传），然后才给 CC。顺序不能反。

**第 7 步 · delay gradient 是怎么算出来的。**
`GoogCcNetworkController::OnTransportPacketsFeedback`（[goog_cc_network_control.cc:416](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L416)）先调 `delay_based_bwe_->IncomingPacketFeedbackVector(...)`（[第 516 行](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L516)）。进到 [delay_based_bwe.cc:153-215](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L153-L215)：

1. `msg.SortedByReceiveTime()` 重排反馈（[第 103 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L103)）——**乱序反馈必须重排，否则 delta 是负的**。
2. 超时重置：`at_time - last_seen_packet_ > kStreamTimeOut`（2 秒，[第 42 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L42)）就重建 `InterArrivalDelta` 和两个 `TrendlineEstimator`（[第 151-162 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L151-L162)）。**这就是"拔网线 2 秒"的那条线**。
3. `InterArrivalDelta::ComputeDeltas(...)`（[第 204-208 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L204-L208)）把"包间隔"变成 `(send_delta, recv_delta)` 二元组，再交给 `TrendlineEstimator`。

关键点：**delay gradient = recv_delta − send_delta 的累积趋势**。发送方按 5ms 一组发包（`kSendTimeGroupLength`，[第 43 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L43)），接收间隔持续大于发送间隔即说明链路在积压 → overuse。

**第 8 步 · Trendline 判 overuse 的三个条件。**
[trendline_estimator.cc:279-295](../../../webrtc/modules/congestion_controller/goog_cc/trendline_estimator.cc#L279-L295)：

```cpp
const double modified_trend = std::min(num_of_deltas_, kMinNumDeltas) * trend * threshold_gain_;
if (modified_trend > threshold_) {
  ... overuse_counter_++;
  if (time_over_using_ > overusing_time_threshold_ && overuse_counter_ > 1) {
    if (trend >= prev_trend_) { hypothesis_ = BandwidthUsage::kBwOverusing; }
```

三个条件缺一不可：斜率超阈值、持续时间够长（`kOverUsingTimeThreshold = 10`ms，[第 113 行](../../../webrtc/modules/congestion_controller/goog_cc/trendline_estimator.cc#L113)）、斜率还在恶化（`trend >= prev_trend_`）。`threshold_` 自适应漂移（[第 306-322 行](../../../webrtc/modules/congestion_controller/goog_cc/trendline_estimator.cc#L306-L322)，clamp 到 `[6, 600]`），**不能用固定阈值推演行为**。`State()` 返回 `hypothesis_predicted_`（若有 `NetworkStatePredictor`，[第 261-263 行](../../../webrtc/modules/congestion_controller/goog_cc/trendline_estimator.cc#L261-L263)）——又一个 trial 门控点。

**第 9 步 · delay 结论 → `AimdRateControl`（仅 delay 腿内部）。**
[delay_based_bwe.cc:269-275](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L269-L275)：

```cpp
const RateControlInput input(active_delay_detector_->State(), acked_bitrate);
*target_rate = rate_control_.Update(input, at_time);
return rate_control_.ValidEstimate();
```

`rate_control_` 类型是 `AimdRateControl`（include 见 [delay_based_bwe.h:31](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.h#L31)），构造时 `/*send_side=*/true`（[delay_based_bwe.cc:87](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L87)）。

**这里必须精确**：`AimdRateControl` 在 GoogCC 路径里**只处理 delay-based 这一条腿**（输入是 `BandwidthUsage`），它**不融合 loss**。`kRcDecrease` 里的 `beta_`（[aimd_rate_control.cc:277](../../../webrtc/modules/remote_bitrate_estimator/aimd_rate_control.cc#L277)）是 delay overuse 的回退系数。

**第 10 步 · 真正的融合点：`SendSideBandwidthEstimation::UpdateEstimate`。**
[goog_cc_network_control.cc:520-533](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L520-L533) 是枢纽级三连调用：`SetSendBitrate`（探测命中时）、`UpdateDelayBasedEstimate`、`UpdateLossBasedEstimator`。前者只是把结果存成 `delay_based_limit_`（[send_side_bandwidth_estimation.cc:300-306](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L300-L306)），**不直接改目标**；真正决策在 [send_side_bandwidth_estimation.cc:413-519](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L413-L519) 的 `UpdateEstimate(at_time)`，优先级顺序就是"融合"的实现：

1. **RTT 兜底优先**（[第 414-426 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L414-L426)）：RTT 超限就每 `drop_interval_`（1s）乘 `drop_fraction_`（0.8）后直接 `return`——**唯一能压过其它所有判断的路径**。
2. **启动期保护**（[第 431-446 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L431-L446)）：`IsInStartPhase`（前 2 秒，[第 41 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L41)）且无丢包时取 `max(receiver_limit_, delay_based_limit_)`。
3. **LossBasedBweV2 若就绪则一票决定**（[第 450-456 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L450-L456)）：`GetLossBasedResult()` 直接 `UpdateTargetBitrate` 并 `return`。
4. **否则走经典 AIMD loss 逻辑**（[第 466-518 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L466-L518)）：`loss <= 2%` 每秒 ×1.08（[第 472 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L472)）；`2%~10%` 不动；`>10%` 按 `(512 - loss_q8) / 512` 衰减，且**限速**为每 `kBweDecreaseInterval(300ms) + RTT` 一次。阈值默认 `0.02f` / `0.1f` / `DataRate::Zero()`（[第 50-52 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L50-L52)）。

`GetUpperLimit()`（[第 557-563 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L557-L563)）在每次 `UpdateTargetBitrate` 里夹一次 `min(delay_based_limit_, max_bitrate_configured_)`。**所以 loss 逻辑永远不可能把目标推到 delay 估计之上**——两条腿的合成是一个 min，而非加权。

**第 11 步 · 丢包信号的另一条入口（RTCP RR）。**
`OnReport`（[rtp_transport_controller_send.cc:838-883](../../../webrtc/call/rtp_transport_controller_send.cc#L838-L883)）从 RTCP report block 算 `cumulative_lost` 增量，构造 `TransportLossReport` 送 `controller_->OnTransportLossReport()`。第 872 行有个门：

```cpp
if (packets_received_delta < 1) return;   // 一个包都没收到，不更新
```

这是 `VideoSendStreamTest.SuspendBelowMinBitrate` 留下的，防止"完全收不到"被误判成"100% 丢包"。

`OnTransportLossReport`（[goog_cc_network_control.cc:387-395](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L387-L395)）→ `UpdatePacketsLost`（[send_side_bandwidth_estimation.cc:333-370](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L333-L370)），内有**积累门限** `kLimitNumPackets = 20`（[第 43 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L43)）：攒够 20 个包才算一次丢包率，然后才 `UpdateEstimate(at_time)`。

### C. 码率分配

**第 12 步 · 从 CC 到 allocator 的跳板。**
`Call::OnTargetTransferRate`（[call.cc:1361-1375](../../../webrtc/call/call.cc#L1361-L1375)）：

```cpp
RTC_DCHECK_RUN_ON(network_thread_);
last_bandwidth_bps_ = msg.target_rate.bps();
receive_side_cc_.OnBitrateChanged(msg.target_rate, msg.is_bandwidth_limited, ...);
bitrate_allocator_->OnNetworkEstimateChanged(msg);
```

`RtpTransportControllerSend` 是通过 `observer_` 回调到这里的（[rtp_transport_controller_send.cc:207-213](../../../webrtc/call/rtp_transport_controller_send.cc#L207-L213)），`observer_` 就是 `Call`。**注意仍然在 network thread**，所以 allocator 的 `sequenced_checker_` 是在这条线程上 Detach 的。

**第 13 步 · allocator 更新三个数 + 重分配。**
[bitrate_allocator.cc:485-505](../../../webrtc/call/bitrate_allocator.cc#L485-L505) 在 `RTC_DCHECK_RUN_ON(&sequenced_checker_)` 下设 `last_target_bps_`、`last_fraction_loss_`、`last_rtt_`，再 `ReallocateAndNotifyObservers(msg.cwnd_reduce_ratio)`。`last_non_zero_bitrate_bps_` 用 `last_target_bps_ > 0 ? ... :` 保留旧值，为了 BWE 瞬间归零（网络断）时还有参考值。

**第 14 步 · `AllocateBitrates` 的三档分级（算法核心）。**
[bitrate_allocator.cc:422-458](../../../webrtc/call/bitrate_allocator.cc#L422-L458)：

```cpp
if (bitrate == 0) return ZeroRateAllocation(...);
if (!EnoughBitrateForAllObservers(tracks, bitrate, sum_min_bitrates))
  return LowRateAllocation(...);            // 档 1：不够发 min
if (bitrate <= sum_max_bitrates) {          // 档 2：够 min，不够 max
  auto allocation = NormalRateAllocation(...);
  return MaybeApplySurplus(...).value_or(allocation);
}
return MaxRateAllocation(...);              // 档 3：够所有 max
```

- **档 1 `LowRateAllocation`**（[第 198-250 行](../../../webrtc/call/bitrate_allocator.cc#L198-L250)）：先给 `enforce_min_bitrate` 的流强制分 min（`remaining_bitrate` 可为负）；再给"上轮有分配"的流分 `MinBitrateWithHysteresis()`；再给"上轮被暂停"的流；最后余数 `DistributeBitrateEvenly`。**顺序即"保住已有流、最后才恢复暂停流"**。
- **档 2 `NormalRateAllocation`**（[第 264-300 行](../../../webrtc/call/bitrate_allocator.cc#L264-L300)）：先每人发 min；再按 `priority_bitrate_bps` 补到"优先码率"（first-come-first-serve，源码 TODO 明说此处不公平）；余下按 `bitrate_priority` **相对**分配（[第 128 行](../../../webrtc/call/bitrate_allocator.cc#L128)）。`bitrate_priority = 2.0` 的流在 min 之上拿两倍。
- **档 3 `MaxRateAllocation`**（[第 304-318 行](../../../webrtc/call/bitrate_allocator.cc#L304-L318)）：全给 max，多余平均分但不超过 `kTransmissionMaxBitrateMultiplier` 倍。

`MaybeApplySurplus`（[第 340 行起](../../../webrtc/call/bitrate_allocator.cc#L340)）只在 elastic 模式介入，默认 `upper_elastic_limit_` 为 `DataRate::Zero()`（[第 747-748 行](../../../webrtc/call/bitrate_allocator.cc#L747-L748)），故**默认返回 `std::nullopt`，`value_or` 拿回原值**。

**第 15 步 · 通知 observer（= 交给 08 的地方）。**
[bitrate_allocator.cc:598-648](../../../webrtc/call/bitrate_allocator.cc#L598-L648) 对每条 track 组一个 `BitrateAllocationUpdate`（`target_bitrate` / `packet_loss_ratio` / `round_trip_time` / `cwnd_reduce_ratio` / `packet_overhead`），调 `track.observer->OnBitrateUpdated(update)`。**返回值是 protection bitrate**，allocator 用它更新 `media_ratio`（[第 641 行](../../../webrtc/call/bitrate_allocator.cc#L641)），下一轮算 min 时再计入。最后 `UpdateAllocationLimits()`。

**第 16 步 · 分配结果反哺 CC（闭环）。**
`UpdateAllocationLimits()`（[第 649-680 行](../../../webrtc/call/bitrate_allocator.cc#L649-L680)）汇总 `min_allocatable_rate / max_padding_rate / max_allocatable_rate`，调 `limit_observer_->OnAllocationLimitsChanged(limits)`。`limit_observer_` 就是 `Call`（[call.cc:1377-1385](../../../webrtc/call/call.cc#L1377-L1385)），再调 `transport_send_->SetAllocatedSendBitrateLimits(limits)`（[rtp_transport_controller_send.cc:243-250](../../../webrtc/call/rtp_transport_controller_send.cc#L243-L250)）写回 `streams_config_`，最终成为影响 BWE 下限的 `TargetRateConstraints`。**分配会回头约束估计器**，这是易忽略的反向边。

### D. Pacer 执行

**第 17 步 · 入队是可能跨线程的。**
`TaskQueuePacedSender::EnqueuePackets`（[task_queue_paced_sender.cc:133-152](../../../webrtc/modules/pacing/task_queue_paced_sender.cc#L133-L152)）先判 `task_queue_->IsCurrent()`：是 pacer 线程且不在 `processing_packets_` 中就**同步发**（减少延迟），否则 `PostTask` 跳线程。`processing_packets_` 是防重入标志——若当前正在 `ProcessPackets()` 调用栈里（如发一个包触发重传），不再递归进入。

**第 18 步 · 优先级队列的 5 级。**
`PrioritizedPacketQueue::kNumPriorityLevels = 5`（[prioritized_packet_queue.h:110](../../../webrtc/modules/pacing/prioritized_packet_queue.h#L110)），映射规则在 [prioritized_packet_queue.cc:37-65](../../../webrtc/modules/pacing/prioritized_packet_queue.cc#L37-L65)：

| 优先级 | 包类型 | 代码 |
| --- | --- | --- |
| 0 | Audio | `kAudioPrioLevel` |
| 1 | 音频重传 / 一般重传 | `kAudioPrioLevel + 1` |
| 2 | 视频重传 | `kAudioPrioLevel + 2` |
| 3 | Video + FEC | `kAudioPrioLevel + 3` |
| 4 | Padding | `kAudioPrioLevel + 4` |

源码注释是 "Lower number takes priority over higher"。**FEC 与视频同优先级**，注释解释了原因：FEC 延迟发送就没用了。

**第 19 步 · 预算耗尽时包去哪里 —— 关键澄清。**
这是最容易写错的地方。`PacingController` **没有** `IntervalBudget` 成员，它用的是**债务（debt）模型**：[pacing_controller.cc:678-684](../../../webrtc/modules/pacing/pacing_controller.cc#L678-L684) 里 `media_debt_ -= min(media_debt_, adjusted_media_rate_ * delta)` 随时间还债；[第 686-694 行](../../../webrtc/modules/pacing/pacing_controller.cc#L686-L694) 里 `media_debt_ += size` 发包欠债，上限 `kMaxDebtInTime = 500ms`（[第 43 行](../../../webrtc/modules/pacing/pacing_controller.cc#L43)）。发送时刻由 `NextSendTime()`（[第 344-408 行](../../../webrtc/modules/pacing/pacing_controller.cc#L344-L408)）算：`drain_time = media_debt_ / adjusted_media_rate_`，叠加 `send_burst_interval_` 允许的突发。

**所以准确答案是**：预算（债务）耗尽**不会**把包"挪到别处"，包**一直留在 `PrioritizedPacketQueue` 里**（`GetPendingPacket` 返回 `nullptr`，`ProcessPackets` 直接 break，[第 480-510 行](../../../webrtc/modules/pacing/pacing_controller.cc#L480-L510)）。下一个 `NextSendTime()` 时刻由 task queue 唤醒再取。真正让包**离开**队列只有三种：被 `Pop()` 发走、TTL 过期被 `PurgeOldPacketsAtPriorityLevel` 丢弃（[第 180 行](../../../webrtc/modules/pacing/prioritized_packet_queue.cc#L180)）、`RemovePacketsForSsrc` 显式清掉。

**第 20 步 · 拥塞时整个 pacer 停摆。**
[rtp_transport_controller_send.cc:216-227](../../../webrtc/call/rtp_transport_controller_send.cc#L216-L227) 用 `transport_feedback_adapter_.GetOutstandingData() >= congestion_window_size_` 判拥塞；`congestion_window_size_` 来自 `NetworkControlUpdate::congestion_window`。一旦成立，`pacer_.SetCongested(true)` → `packet_queue_.SetPauseState(true, ...)`（[pacing_controller.cc:135-141](../../../webrtc/modules/pacing/pacing_controller.cc#L135-L141)），队列整体暂停。但 [第 332-338 行](../../../webrtc/modules/pacing/pacing_controller.cc#L332-L338) 保留 500ms 一次的 keepalive padding，避免"完全静默 → 收不到反馈 → 永远卡在 congested"的死锁。

**第 21 步 · 探测（probing）。**
`BitrateProber` 收到 `CreateProbeCluster`（[bitrate_prober.cc:100-136](../../../webrtc/modules/pacing/bitrate_prober.cc#L100-L136)）后进入 `kActive`，`NextSendTime()` 里探测**优先于一切**（[pacing_controller.cc:350-357](../../../webrtc/modules/pacing/pacing_controller.cc#L350-L357)）：

```cpp
if (prober_.is_probing() && !probing_send_failure_) {
  Timestamp probe_time = prober_.NextProbeTime(now);
  if (!probe_time.IsPlusInfinity()) return probe_time.IsMinusInfinity() ? now : probe_time;
}
```

探测包串速率由 `ProbeClusterConfig` 指定，通常远高于当前目标码率；`ProbeBitrateEstimator` 从反馈量出实际到达速率，回灌 `DelayBasedBwe` 作为 `probe_bitrate`（[goog_cc_network_control.cc:243-248](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L243-L248) 附近）。`kMaxPendingProbeClusters = 5`、`kProbeClusterTimeout = 5s`（[bitrate_prober.cc:30-31](../../../webrtc/modules/pacing/bitrate_prober.cc#L30-L31)）。

**第 22 步 · 队列过长时反压 pacing rate。**
`MaybeUpdateMediaRateDueToLongQueue`（[pacing_controller.cc:705-727](../../../webrtc/modules/pacing/pacing_controller.cc#L705-L727)）先把 `adjusted_media_rate_` 复位为 `pacing_rate_`；若 `drain_large_queues_` 且队列积压时间超过 `queue_time_limit_`，则 `adjusted_media_rate_ = min_rate_needed`。**即 pacer 会主动超频发送把队列排空**——与直觉相反（拥塞时反而加速），目的是避免排队延迟无限增长。`queue_time_limit` 默认 `kMaxExpectedQueueLength`（[pacing_controller.h:104](../../../webrtc/modules/pacing/pacing_controller.h#L104)），且被 `drain_large_queues_` 门控。

## 必答：拔网线 2 秒再插回来

「网线被拔了 2 秒又插回来」，从"丢包上升"到"编码器降低分辨率"的完整链路。**分三段，延迟量级不同**。

### 阶段 1：断网期间（0 ~ 2s）—— 丢包先上升

1. 发送端继续按旧码率发包，`transport_feedback_adapter_` 的 in-flight 不断累积。超过 60s 窗口的发送记录会被清（`kSendTimeHistoryWindow`，[transport_feedback_adapter.cc:39](../../../webrtc/modules/congestion_controller/rtp/transport_feedback_adapter.cc#L39)），但 2 秒内不会触发。
2. 拿不到 transport-cc 反馈 → `OnTransportPacketsFeedback` 不被调用 → **delay-based 这条腿完全没输入**。
3. 若有 RTCP RR 到达并报告丢包，走 `OnReport`（[rtp_transport_controller_send.cc:838](../../../webrtc/call/rtp_transport_controller_send.cc#L838)）→ `UpdatePacketsLost`。但**断网时 RR 也回不来**，所以实际上要等到网络恢复后才有 RR。
4. 此时 `SendSideBandwidthEstimation` 的 `UpdateEstimate` 仍在被 25ms 的 `OnProcessInterval` 调用（`bandwidth_estimation_.UpdateEstimate(msg.at_time)`，[goog_cc_network_control.cc:226](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L226)），但 `last_loss_packet_report_` 是 Infinite → 走 [第 459-463 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L459-L463) 的 "No feedback received" 分支，**只 `ApplyTargetLimits` 不降码率**。
5. **所以断网期间 BWE 基本不会主动降** —— 这是一个反直觉但正确的结论。真正先动的是 pacer 的拥塞窗口：in-flight 累积会让 `GetOutstandingData() >= congestion_window_size_` 成立，`SetCongested(true)`，pacer 停发（[第 216-227 行](../../../webrtc/call/rtp_transport_controller_send.cc#L216-L227)）。

### 阶段 2：恢复瞬间（T+0 ~ T+几十 ms）—— 反馈涌回

6. 网络恢复后，积压的包和反馈一起涌回。`OnNetworkAvailability(true)`（[rtp_transport_controller_send.cc:400-419](../../../webrtc/call/rtp_transport_controller_send.cc#L400-L419)）会 `pacer_.Resume()` 并 `pacer_.SetCongested(false)`，然后 `controller_->OnNetworkAvailability(msg)`。
7. `GoogCcNetworkController::OnNetworkAvailability`（[goog_cc_network_control.cc:152-157](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L152-L157)）只是 `probe_controller_->OnNetworkAvailability(msg)`，**并不重置估计器**。
8. `HandleTransportPacketsFeedback` 收到一大批陈旧反馈。`DelayBasedBwe::IncomingPacketFeedbackVector` 里 `packet_feedback.ambiguous_receive_time` 的会被 `continue` 跳过（[第 126-128 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L126-L128)）；若整批都太晚，`packet_feedback_vector.empty()` → 打 "Very late feedback received." 并返回空 `Result`（[第 105-110 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L105-L110)）——**这一帧什么都不做**。
9. 因为断了 2 秒 ≥ `kStreamTimeOut`（2s，[第 42 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L42)），`IncomingPacketFeedback` 里 `at_time - last_seen_packet_ > kStreamTimeOut` **恰好可能触发**，重建 `InterArrivalDelta` 和两个 `TrendlineEstimator`（[第 151-162 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L151-L162)）。这是**边界条件**：正好 2 秒时行为不确定，取决于精确时间戳。

### 阶段 3：丢包生效 → 码率下降（T+0.3s ~ T+1s+）

10. RTCP RR 恢复后，`OnReport` 算出 `total_packets_lost_delta`。**注意 [第 872 行](../../../webrtc/call/rtp_transport_controller_send.cc#L872) 的门**：`packets_received_delta < 1` 直接 return，所以必须有包收到才算。
11. `UpdatePacketsLost` 需要攒够 `kLimitNumPackets = 20` 个包（[第 43 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L43)）才计算丢包率，然后 `last_fraction_loss_` 落地并立刻 `UpdateEstimate(at_time)`（[第 365 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L365)）。
12. `UpdateEstimate` 走 loss 分支。断网 2 秒的丢包率必然远超 10% → 命中 [第 496-513 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L496-L513)：

    ```cpp
    if (!has_decreased_since_last_fraction_loss_ &&
        (at_time - time_last_decrease_) >= (kBweDecreaseInterval + last_round_trip_time_)) {
      DataRate new_bitrate = DataRate::BitsPerSec(
          (current_target_.bps() * static_cast<double>(512 - last_fraction_loss_)) / 512.0);
    ```

    **衰减系数是 `(512 - loss_q8)/512`**：`loss = 100%`（`loss_q8 = 255`）时约剩 50%；`loss = 10%` 时剩约 95%。所以**一次最多砍一半**，不是归零。且受 `kBweDecreaseInterval(300ms) + RTT` 限速（[第 500 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L500)）。
13. `UpdateTargetBitrate`（[第 587-596 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L587-L596)）先 `min(new_bitrate, GetUpperLimit())`，再夹 `min_bitrate_configured_`（默认 `kCongestionControllerMinBitrate = 5kbps`，[bwe_defines.h:24](../../../webrtc/modules/remote_bitrate_estimator/include/bwe_defines.h#L24)）。
14. `MaybeTriggerOnNetworkChanged`（[goog_cc_network_control.cc:597](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L597)）发现 `loss_based_target_rate != last_loss_based_target_rate_`，构造 `TargetTransferRate`，**同时**重算 `pacer_config = GetPacingRates(at_time)`（[第 662 行](../../../webrtc/modules/congestion_controller/goog_cc/goog_cc_network_control.cc#L662)）。
15. `PostUpdates` 分发 → `pacer_.SetConfig(pacer_config)` **立刻**改发包速率（[第 826-828 行](../../../webrtc/call/rtp_transport_controller_send.cc#L826-L828)）；`control_handler_->SetTargetRate()` + `UpdateControlState()` → `observer_->OnTargetTransferRate()`。
16. `Call::OnTargetTransferRate`（[call.cc:1361](../../../webrtc/call/call.cc#L1361)）→ `bitrate_allocator_->OnNetworkEstimateChanged(msg)`。
17. `AllocateBitrates` 重新切分（[bitrate_allocator.cc:422](../../../webrtc/call/bitrate_allocator.cc#L422)）。总带宽骤降时通常落到**档 1 `LowRateAllocation`**，`remaining_bitrate` 为负，视频流可能被分到 0（即"暂停"）。
18. `OnBitrateUpdated` 通知每条流（[bitrate_allocator.cc:611-622](../../../webrtc/call/bitrate_allocator.cc#L611-L622)）→ `VideoSendStreamImpl::OnBitrateUpdated`（[video_send_stream_impl.cc:889](../../../webrtc/video/video_send_stream_impl.cc#L889)）→ `video_stream_encoder_->OnBitrateUpdated(...)`（[video_send_stream_impl.cc:734](../../../webrtc/video/video_send_stream_impl.cc#L734)）。**这就是 H6 handoff 的终点，分辨率/framerate 的具体决策属于 08。**

### 延迟小结

| 环节 | 延迟 | 依据 |
| --- | --- | --- |
| 断网 → pacer 停发 | < 25ms | 拥塞窗口在每次 `PostUpdates`/`UpdateCongestedState` 检查 |
| 恢复 → pacer 复跑 | 立即 | `pacer_.Resume()` 同步调用，[第 406 行](../../../webrtc/call/rtp_transport_controller_send.cc#L406) |
| 丢包 → 算出丢包率 | 攒 20 包 + 一个 RR 周期（通常 1s 量级） | `kLimitNumPackets`，[send_side_bandwidth_estimation.cc:43](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L43) |
| 丢包率 → 目标码率 | 受 `300ms + RTT` 限速 | [第 500 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L500) |
| 目标码率 → allocator → 编码器 | 同一调用栈，**0ms**（同步） | `OnTargetTransferRate` 直接调 `OnNetworkEstimateChanged` |
| 编码器真正改变输出 | 取决于编码器，通常 1 帧以上 | 属 08 范围 |

**总延迟经验值：恢复后 0.5 ~ 2 秒**看到码率下降。注意其中最大的一块是"攒够 20 个包的丢包样本"，而不是计算本身。

## handoff

**H6 → 08（视频发送/编码器）**。交给 08 的是三个结构体：

1. **`TargetTransferRate`**（[network_types.h:286-299](../../../webrtc/api/transport/network_types.h#L286-L299)）：`target_rate`（本端认为可用的总带宽，**已含 cwnd pushback**，见 `last_pushback_target_rate_`）、`network_estimate.loss_rate_ratio`（0~1）、`network_estimate.round_trip_time`、`cwnd_reduce_ratio`（**仅当 `UseCongestionWindowDropFrameOnly()` 时非零**，含义是"这一帧该丢掉的字节比例"）、`is_bandwidth_limited`（是否在 ALR 应用受限区）。
2. **`BitrateAllocationUpdate`**（每条流一份，经 `OnBitrateUpdated` 传入）：`target_bitrate`（**可能为 0 = 该流被暂停**）、`packet_loss_ratio`、`round_trip_time`、`cwnd_reduce_ratio`、`packet_overhead`。
3. **`BitrateAllocationLimits`**（[network_types.h:33](../../../webrtc/api/transport/network_types.h#L33)）：经 `UpdateAllocationLimits` 反向喂回 CC，是"分配约束估计"的回路。

08 的职责边界：把 `target_bitrate` 变成 `resolutions / framerate / bitrate`，并处理 `cwnd_reduce_ratio` 的丢帧语义。**07 不涉及任何编码器参数应用。** `pacer_config` 已在 07 内部消化（`pacer_.SetConfig`），08 不需关心。

## 可选算法：PCC 与 SCReAMv2

| 算法 | 能否实际启用 | 怎么启用 | 证据 |
| --- | --- | --- | --- |
| **GoogCC**（默认） | ✅ 默认 | 无需配置 | [rtp_transport_controller_send.cc:752](../../../webrtc/call/rtp_transport_controller_send.cc#L752) |
| **SCReAMv2** | ✅ **可以** | field trial `WebRTC-Bwe-ScreamV2` | 见下 |
| **PCC** | ❌ **生产不可达** | 只能通过 `RtpTransportConfig::network_controller_factory` 注入 | 见下 |

### SCReAMv2 —— 确实可以启用

关键发现：SCReAM **不是**通过替换 `MaybeCreateControllers` 接入的，而是藏在 `GoogCcNetworkControllerFactory::Create` 里面。名字叫 `GoogCc*Factory`，实际可能返回 SCReAM——极易漏掉。

[goog_cc_factory.cc:36-50](../../../webrtc/api/transport/goog_cc_factory.cc#L36-L50) 的 `ParseMode` 决定模式，[第 78-87 行](../../../webrtc/api/transport/goog_cc_factory.cc#L78-L87) 据此返回 `std::make_unique<ScreamNetworkController>(config)`：

```cpp
if (field_trials.IsEnabled(kScreamFieldTrial)) return Mode::kScreamWithRfc8888;
...
if (mode->empty()) return Mode::kGoogCc;              // 未设置 → GoogCC
if (mode.Get() == "always") return Mode::kScreamWithTwccOrRfc8888;
```

`kScreamFieldTrial = "WebRTC-Bwe-ScreamV2"`（[第 33 行](../../../webrtc/api/transport/goog_cc_factory.cc#L33)）。三种启用法：

| trial 字符串 | 生效条件 |
| --- | --- |
| `WebRTC-Bwe-ScreamV2/Enabled/` | 仅当协商的是 **RFC 8888**（`RtcpFeedbackType::CCFB`） |
| `WebRTC-Bwe-ScreamV2/mode:always/` | 不管反馈类型，一律用 SCReAM |
| 不设置 | GoogCC |

[trial 注册表](../../../webrtc/experiments/field_trials.py#L83-L85) 里该 trial 的 `end_date` 是 `date(2026, 12, 30)`，bug id `447037083`。组件边界见 [scream/g3doc/index.md:20-45](../../../webrtc/modules/congestion_controller/scream/g3doc/index.md#L20-L45)：`ScreamNetworkController` 做 WebRTC 集成，`ScreamV2` 是核心算法，下拆 `ScreamFeedback` / `DelayBasedCongestionControl` / `LossEstimator`。参数由 [scream_v2_parameters.cc:167](../../../webrtc/modules/congestion_controller/scream/scream_v2_parameters.cc#L167) 从同一 trial 字符串解析，入口在同文件 [第 104 行](../../../webrtc/modules/congestion_controller/scream/scream_v2_parameters.cc#L104)。

⚠️ **启用 SCReAM 后，本文描述的 GoogCC 行为（`SendSideBandwidthEstimation`、`DelayBasedBwe`、`LossBasedBweV2`）全部不生效**——它们根本不会被构造。

### PCC —— 生产路径不可达

`PccNetworkControllerFactory` 只有它自己的 unittest 引用（`pcc_network_controller_unittest.cc:69`），**没有任何生产代码构造它**。唯一注入点是 `RtpTransportConfig::network_controller_factory`（[rtp_transport_controller_send.cc:746-749](../../../webrtc/call/rtp_transport_controller_send.cc#L746-L749)），要求 embedding 应用自己塞工厂进来，**没有 field trial 能打开它**。结论：PCC 在 WebRTC 自身是实验/研究代码。

## Field trial 开关对 CC 的影响

CC 几乎每个分支都有 trial 门控。**读代码时看到的分支可能默认不生效**，这是本子系统最大的认知陷阱。主要 trial 名（从代码里 grep 出来的真实字符串）：

| Trial 名 | 影响 | 默认 |
| --- | --- | --- |
| `WebRTC-Bwe-ScreamV2` | 换整个 CC 后端为 SCReAM | 关闭（GoogCC） |
| `WebRTC-Bwe-LossBasedBweV2` | 详见坑 #1 | 见坑 #1 |
| `WebRTC-Bwe-MaxRttLimit` | `RttBasedBackoff` 的 `limit/fraction/interval/floor`，默认 `3s / 0.8 / 1s / 5kbps` | **默认启用**（`disabled_` 默认为 false） |
| `WebRTC-Bwe-SeparateAudioPackets` | 音视频分开做 overuse 检测（`separate_audio_`） | 关闭 |
| `WebRTC-Bwe-TrendlineEstimatorSettings` | `TrendlineEstimator` 的窗口/阈值 | 默认参数 |
| `WebRTC-Bwe-ProbingConfiguration` | 探测簇的参数（代码里出现 25 次，是最"碎"的 trial） | 默认参数 |
| `WebRTC-Bwe-ProbingBehavior` | 探测触发时机 | 默认 |
| `WebRTC-Bwe-RobustThroughputEstimatorSettings` | `RobustThroughputEstimator` | 默认 |
| `WebRTC-Bwe-AllocationProbing` | 分配触发的探测 | 关闭 |
| `WebRTC-Bwe-MinAllocAsLowerBound` | 用最小分配额作为 BWE 下界 | **默认启用**（`!IsDisabled`） |
| `WebRTC-Bwe-SafeResetOnRouteChange` | 换路时安全重置 | 默认 `Enabled`，且 `safe_reset_acknowledged_rate_("ack")` |
| `WebRTC-Bwe-ResetOnAdapterIdChange` | 网卡变化时重置 BWE | 关闭 |
| `WebRTC-Bwe-LimitPacingFactorByUpperLinkCapacityEstimate` | 用链路容量上限夹 pacing factor | 关闭 |
| `WebRTC-Bwe-IgnoreProbesLowerThanNetworkStateEstimate` | 忽略过低的探测 | **默认启用**（`!IsDisabled`） |
| `WebRTC-Bwe-LimitProbesLowerThanThroughputEstimate` | 同上 | **默认启用** |
| `WebRTC-Bwe-ReceiverLimitCapsOnly` | `disable_receiver_limit_caps_only_` | 默认 `Disabled` |

注意 `IsEnabled` / `IsDisabled` 的语义差异（[field_trials_view.h:39-45](../../../webrtc/api/field_trials_view.h#L39-L45)）：`IsEnabled` 只匹配以 `"Enabled"` 开头的值，`IsDisabled` 只匹配 `"Disabled"` 开头。**两者都不匹配时都返回 false**——所以 `!IsDisabled("X")` 形式的判断**默认是 true（启用）**，而 `IsEnabled("X")` 形式**默认是 false（关闭）**。这个不对称必须记住。

Trial 清单的权威来源是 [field_trials.py:42](../../../webrtc/experiments/field_trials.py#L42) 里的 `ACTIVE_FIELD_TRIALS`（每个 trial 有 bug id 和 `end_date`），策略与增删流程见 [field-trials.md:33](../../../webrtc/g3doc/field-trials.md#L33)。

## 读源码时的坑

### 坑 #1：`AimdRateControl` 不在 GoogCC 的融合路径上，而且它的物理位置很奇怪

任务书说"AimdRateControl 融合 delay-based 与 loss-based"。**这在当前代码里不成立**，而且有三层反直觉：

**(a) 文件位置**。`AimdRateControl` 在 [modules/remote_bitrate_estimator/aimd_rate_control.h:33](../../../webrtc/modules/remote_bitrate_estimator/aimd_rate_control.h#L33)，**不在** `goog_cc/` 下。第一次找会找不到。

**(b) 它的用户**。grep 全仓库（排除 unittest）：

```
modules/remote_bitrate_estimator/remote_bitrate_estimator_abs_send_time.h:115:  AimdRateControl remote_rate_;
modules/remote_bitrate_estimator/remote_bitrate_estimator_single_stream.h:76:  AimdRateControl remote_rate_;
```

即**只有旧的接收侧 REMB 估计器**用它。GoogCC 里唯一另一个用户是 `DelayBasedBwe::rate_control_`（[delay_based_bwe.cc:87](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L87)，`/*send_side=*/true`）。

**(c) 因此它不是融合点**。`DelayBasedBwe` 里 `AimdRateControl` 的输入是 `RateControlInput(active_delay_detector_->State(), acked_bitrate)`（[第 270 行](../../../webrtc/modules/congestion_controller/goog_cc/delay_based_bwe.cc#L270)）——**只有 `BandwidthUsage`，没有 loss 字段**。loss 是另一条完全独立的腿。

**真正的融合点是 `SendSideBandwidthEstimation::UpdateEstimate`**，它用 `min(delay_based_limit_, ...)` 夹住 loss 结论（[第 557-563 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L557-L563)），并在 LossBasedBweV2 就绪时用 V2 一票决定（[第 450-456 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L450-L456)）。

**关于 LossBasedBweV2 的默认状态**：`CreateConfig` 里 `FieldTrialParameter<bool> enabled("Enabled", true)`（[loss_based_bwe_v2.cc:408](../../../webrtc/modules/congestion_controller/goog_cc/loss_based_bwe_v2.cc#L408)），**默认值写的是 true**。但 `IsEnabled()` 的实现是 `return config_.has_value()`（[第 109-111 行](../../../webrtc/modules/congestion_controller/goog_cc/loss_based_bwe_v2.cc#L109-L111)），而 `CreateConfig` 只在 `key_value_config` 非空时解析，且末尾 `if (!enabled.Get()) return std::nullopt;`（[第 522-524 行](../../../webrtc/modules/congestion_controller/goog_cc/loss_based_bwe_v2.cc#L522-L524)）。

`FieldTrialsView::Lookup` 的契约是"未配置时返回空字符串"（[field_trials_view.h:35-37](../../../webrtc/api/field_trials_view.h#L35-L37)）。空串进 `ParseFieldTrial` 时循环体一次都不执行，于是**所有参数保持构造时的默认值**，包括 `enabled = true`。据此推断：**当 embedding 应用没有显式设置该 trial 时，`LossBasedBweV2` 的 `config_` 是有值的，即处于启用状态**，并且随 `min_num_observations`（默认 3）满足后接管 loss 决策。

> ⚠️ **此处标记为「推断，需实测确认」**。静态读代码无法 100% 排除 `FieldTrials` 实现层对未注册 key 返回空串之外的行为，也无法确认 `IsConfigValid()`（[第 588 行起](../../../webrtc/modules/congestion_controller/goog_cc/loss_based_bwe_v2.cc#L588)，约 40 项检查）在默认参数下全部通过。若要在生产判断，请用 `--force-fieldtrials` 或日志确认。**保守说法：默认很可能已启用 V2；显式写 `WebRTC-Bwe-LossBasedBweV2/Enabled:false/` 可确定关闭。**

### 坑 #2：`IntervalBudget` 还在，但 PacingController 已经不用它了

`modules/pacing/interval_budget.h` 依然存在且编译，很容易让人以为 pacing 是"预算-扣减"模型。实际全仓库**唯一的非测试用户是 `AlrDetector`**（`modules/congestion_controller/goog_cc/alr_detector.h:70` 的 `IntervalBudget alr_budget_;`），跟 pacer 无关。`PacingController` 用的是 `media_debt_` / `padding_debt_` 债务模型（[pacing_controller.cc:678-694](../../../webrtc/modules/pacing/pacing_controller.cc#L678-L694)），语义是"欠了多少字节还没发"，随时间按速率线性偿还。两者数学上等价（都是 leaky bucket），但**找 `IntervalBudget` 会找错地方**。

### 坑 #3：`modules/pacing/` 里那些"经典"类名已经不是生产路径

- `packet_router.h` 里的 `PacketRouter` 是**在用**的（pacer 的 `PacketSender` 实现）。
- 但 `pacing_controller.h` 里 `SetPacingRates(DataRate, DataRate)` 已被标注 `[[deprecated("Use SetPacerConfig")]]`（[pacing_controller.h:144-145](../../../webrtc/modules/pacing/pacing_controller.h#L144-L145)），现代码走 `SetPacerConfig(PacerConfig)`（[第 146 行](../../../webrtc/modules/pacing/pacing_controller.h#L146)）。`PacerConfig` 比旧的 `(data_rate, pad_rate)` 二元组多了 `time_window`（即 `send_burst_interval`）。
- 旧文档 [pacing/g3doc/index.md:76-79](../../../webrtc/modules/pacing/g3doc/index.md#L76-L79) 提到的 `RoundRobinPacketQueue` **已经不存在**，现在是 `PrioritizedPacketQueue`。g3doc 的 freshness 是 `2021-04-12`，**不能当作当前实现的依据**。

### 坑 #4：`OnReport` 的丢包增量算法会静默丢弃第一份报告

[rtp_transport_controller_send.cc:849-866](../../../webrtc/call/rtp_transport_controller_send.cc#L849-L866)：

```cpp
auto [it, inserted] = last_report_blocks_.try_emplace(report_block.source_ssrc());
if (!inserted) {
  total_packets_delta += report_block.extended_highest_sequence_number() - last_loss_report.extended_highest_sequence_number;
  ...
}
```

**第一份 report block 只用来建立基线，不产生任何 delta**（`inserted == true` 时跳过累加）。随后 `if (!total_packets_delta) return;`（[第 865 行](../../../webrtc/call/rtp_transport_controller_send.cc#L865)）。所以每次新建 SSRC 后，**第一份 RTCP RR 完全不会触发 BWE 更新**。如果只发很短时间就断，可能一份有效丢包样本都没有。

### 坑 #5：`GetUpperLimit` 里 `disable_receiver_limit_caps_only_` 的方向是反的

[send_side_bandwidth_estimation.cc:557-563](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L557-L563)：

```cpp
DataRate upper_limit = delay_based_limit_;
if (disable_receiver_limit_caps_only_)
  upper_limit = std::min(upper_limit, receiver_limit_);
return std::min(upper_limit, max_bitrate_configured_);
```

变量名是 `disable_..._caps_only`，但**它的值为 true 时反而是去应用 receiver_limit 的 cap**。`ParseFieldTrial` 从 `WebRTC-Bwe-ReceiverLimitCapsOnly` 读，默认 `"Disabled"`（[第 184 行](../../../webrtc/modules/congestion_controller/goog_cc/send_side_bandwidth_estimation.cc#L184)）。默认（`disable=false`）时 **`receiver_limit_` 完全不生效**——即默认忽略 REMB 的 cap。名字和语义完全对不上，只能逐行读。

### 坑 #6：pacer 拥塞时不是"降速"而是"停发 + keepalive"

直觉上拥塞了应该减速发送。实际 `SetCongested(true)` 会让整个队列 `SetPauseState(true)`（[pacing_controller.cc:135-141](../../../webrtc/modules/pacing/pacing_controller.cc#L135-L141)），**一个包都不发**，只保留 500ms 一次的 keepalive padding（[第 332-338 行](../../../webrtc/modules/pacing/pacing_controller.cc#L332-L338)）。

反过来，队列积压过长时 pacer 会**超频**（`adjusted_media_rate_ = min_rate_needed`，[第 720-724 行](../../../webrtc/modules/pacing/pacing_controller.cc#L720-L724)）把队列排空。**"拥塞时停发、积压时加速"** 是两条方向相反但不矛盾的规则：前者针对网络拥塞（避免加剧），后者针对自建队列（避免延迟膨胀）。
