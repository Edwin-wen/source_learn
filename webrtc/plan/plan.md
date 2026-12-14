# WebRTC 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/webrtc`（WebRTC **main** @ `66bfea4`，2026-12-14 版）的
> **核心链路**用多 Agent 并行拆解成 12 份互相衔接的流程文档，外加 1 份总览与 1 份索引。
> 规则来源：`~/SourceCode/source_learn/prompt.md`（用户前一轮点名的 `rules.md` 在磁盘上不存在，见附录 A）。

---

## 一、先给硬数据（总控实测，非估计）

| 指标 | 数值 | 命令 |
| --- | --- | --- |
| 仓库 | WebRTC `main`，shallow clone（depth=1）@ `66bfea4895` | `git log -1` |
| 提交时间 | 2026-12-13 20:57:57 -0800 | `git log -1 --format=%ci` |
| 顶层 C/H 规模 | **1,416,116 行**（5611 文件） | `find . -name '*.[ch]' \| xargs wc -l` |
| 全仓文件数 | 7925（含 3039 `.cc` / 2572 `.h`） | `find . -type f \| wc -l` |
| 磁盘占用 | 162 MB（含 `data/` 27 MB） | `du -sh .` |
| GN 构建目标 | 约 **2556** 个 `rtc_*` target / 169 个 `BUILD.gn` | `grep -rhoP '^\s*rtc_\w+\("\K[^"]+' --include=BUILD.gn` |
| 单元测试 | **956** 个 `*unittest.cc` | `find . -name '*unittest.cc' \| wc -l` |

分模块（`*.cc` + `*.h` 行数，这是切分粒度的唯一依据）：

| 模块 | 文件数 | 行数 | 占比 | 性质 |
| --- | ---: | ---: | ---: | --- |
| `modules/` | 1986 | **421,457** | ~30% | 功能模块：APM/rtp_rtcp/video_coding/audio_coding/congestion… |
| `pc/` | 273 | **154,056** | ~11% | PeerConnection、SDP、Channel、JSEP 传输 |
| `video/` | 291 | **103,221** | ~7% | 视频发送/接收流、适配、码率调节 |
| `api/` | 659 | **99,932** | ~7% | **唯一公开 API 边界** |
| `rtc_base/` | 498 | **89,765** | ~6% | 基础设施：线程/网络/缓冲区/加密 |
| `test/` | 469 | 76,229 | ~5% | 测试框架（含 e2e 质量分析器） |
| `p2p/` | 135 | **61,862** | ~4% | ICE/STUN/TURN/DTLS |
| `media/` | 76 | 44,331 | ~3% | 媒体引擎（编解码器工厂、Channel 实现） |
| `net/` | 242 | **38,287** | ~3% | dcsctp（SCTP 数据通道） |
| `sdk/` | 375 | 31,617 | ~2% | Android(220 java) / ObjC(367 m/mm/h) |
| `call/` | 115 | **30,622** | ~2% | Call 对象：一条 PC 对应一个 Call |
| `logging/` | 115 | 23,755 | ~2% | RTC event log |
| `audio/` | 61 | 18,225 | ~1% | AudioState / ChannelSend / ChannelReceive |
| `common_audio/` | 94 | 15,994 | ~1% | 信号处理原语（FFT/滤波器） |
| `common_video/` | 56 | 11,285 | ~1% | 帧缓冲、GenericFrameDescriptor |
| `stats/` | 4 | 793 | <1% | RTCStats 报告 |

`modules/` 内部再拆（行数排序）：

| 子模块 | 行数 | 说明 |
| --- | ---: | --- |
| `audio_processing` | 87,331 | APM：AEC3 / AGC2 / NS / HPF |
| `rtp_rtcp` | 76,959 | RTP/RTCP 收发、NACK/FEC、抖动缓冲 |
| `video_coding` | 71,966 | 视频编码/解码框架、帧依赖、JitterBuffer |
| `audio_coding` | 58,797 | 音频编解码框架 + **NetEq** |
| `desktop_capture` | 36,783 | 屏幕/窗口采集（含 PipeWire） |
| `audio_device` | 29,232 | ADM：平台音频设备 |
| `congestion_controller` | 26,653 | 拥塞控制：goog_cc / pcc / SCReAMv2 |
| `pacing` | 9,138 | 平滑发送 |
| `remote_bitrate_estimator` | 9,039 | 远端带宽估计 |
| `video_capture` | 8,392 | 摄像头采集 |
| `sframe` | 2,308 | SFrame 端到端帧加密 |
| 其余 | < 3,000 | audio_mixer / portal / utility / third_party |

**关键观察：`modules/` 独占 30%，但它 90% 是「每个功能一个子系统」的正交集合。
真正需要读懂的是「链路」，不是「目录」。**
按目录切分，`modules/` 一个 Agent 必然写成 17 个模块的流水账。

---

## 二、切分原则

**WebRTC 和 FFmpeg 的根本区别：FFmpeg 是一条单向数据流水线，WebRTC 是
「控制面 + 数据面 + 多线程」的三维结构。** 因此不能照搬 FFmpeg 的「按流水线阶段切」，
必须先把三个维度拆开：

1. **控制面（控制）**：`PeerConnection` → SDP 协商 → ICE 连接建立 → 传输创建。
   这条链的核心是**状态机**，入口在 `pc/`，终点是「一条可用的 DTLS/SRTP 传输」。
   它只在呼叫建立/变更时运行，但决定了后续一切。
2. **数据面（媒体）**：采集 → 编码 → RTP 封装 → 发送 → 网络 → 接收 → 抖动缓冲 → 解码 → 渲染。
   这是真正的「流水线」，但**音频和视频的链路实现完全不同**（`audio/` vs `video/`），必须分开。
3. **横切面（全局）**：线程模型、拥塞控制、带宽分配、End-to-End 加密、统计。
   这些**不属于任何单一阶段**，切给谁都会丢信息。

**由此得出四条切分铁律：**

1. **一条链路 = 一个可独立画成时序图的单元**。控制面的「协商」和「连接建立」是两条，
   因为 SDP 阶段（`sdp_offer_answer.cc` 6748 行）和 ICE 阶段（`p2p_transport_channel.cc` 2722 行）
   的入口、线程、失败模式完全不同。
2. **音频/视频必须分开**。`ari`：`video/video_send_stream_impl.cc` 与 `audio/audio_send_stream.cc`
   的抽象层次都不一样——视频有 `VideoStreamEncoder` 近 2000 行的自适应逻辑，音频没有。
   合写一篇必然是一半讲视频一半讲音频的缝合怪。
3. **`rtc_base/` 必须最先讲**。它提供 `Timestamp`/`TaskQueue`/`Thread`/`RefCount`/
   `RTC_GUARDED_BY` 等原语，`g3doc/implementation_basics.md` 明说「所有执行都发生在 TaskQueue 上」。
   不讲清楚，后面每篇都要重复解释线程模型。
4. **`api/` 单独成篇，因为它是契约不是实现**。`api/` 有 99,932 行，但它的价值在于
   **「什么是稳定的公开接口、什么是内部实现」**这条边界。`api/README.md` 明确要求
   「api 头文件不应 include api 之外的」——这是理解整个代码库分层的第一把钥匙。

**特别注意（与 FFmpeg 对比的反直觉点）：**

- **没有单一 `main` 数据循环**。WebRTC 由 TaskQueue 驱动，没有 `while (av_read_frame(...))`。
  文档必须画**线程/队列图**而不是单纯的数据流图。
- **`pc/` 不是「薄封装」**。`sdp_offer_answer.cc` 6748 行、`sdp_offer_answer.h` 单独定义
  `SdpOfferAnswerHandler` 类，是整个协议栈最复杂的状态机。绝不能按「pc 只是胶水」对待。
- **RTP/RTCP 收发在 `modules/rtp_rtcp/`，但「哪个包发给谁」在 `call/rtp_demuxer.cc`**。
  两层 demux 是 WebRTC 特有设计，必须讲清（`g3doc/rtp_receive_flow.md` 已有一手材料可对照）。

---

## 三、Agent 编制：1 总控 + 12 流程 Agent

| # | Agent 代号 | 负责链路 | 主文档 | 主要源码 |
| --- | --- | --- | --- | --- |
| — | `lead`（总控） | 切分、契约、交叉校验、合并 | `docs/00-overview.md` + `docs/INDEX.md` | 全仓 |
| 01 | `foundation` | 基础原语与线程模型 | `01-foundation-threading.md` | `rtc_base/{thread,task_queue,time_utils,ref_count,checks}.h`、`api/task_queue/`、`g3doc/implementation_basics.md` |
| 02 | `api-surface` | 公开 API 边界与对象模型 | `02-api-surface.md` | `api/peer_connection_interface.h`、`api/media_stream_interface.h`、`api/rtp_sender_interface.h`、`api/README.md` |
| 03 | `pc-negotiation` | SDP 协商状态机 | `03-sdp-negotiation.md` | `pc/sdp_offer_answer.{h,cc}`、`pc/peer_connection.cc`、`api/webrtc_sdp.cc`、`pc/media_session.cc` |
| 04 | `p2p-ice` | ICE/DTLS 连接建立 | `04-ice-and-dtls.md` | `p2p/base/{p2p_transport_channel,port,connection}.cc`、`p2p/dtls/`、`pc/jsep_transport_controller.cc` |
| 05 | `datachannel` | SCTP 数据通道 | `05-datachannel-sctp.md` | `net/dcsctp/{socket,tx,rx,packet}/`、`media/sctp/dcsctp_transport.cc`、`pc/data_channel_controller.cc` |
| 06 | `rtp-core` | RTP/RTCP 收发核心 | `06-rtp-rtcp-core.md` | `modules/rtp_rtcp/source/`、`call/rtp_demuxer.cc`、`modules/rtp_rtcp/include/` |
| 07 | `congestion` | 拥塞控制与带宽分配 | `07-congestion-control.md` | `modules/congestion_controller/{goog_cc,pcc,scream}/`、`modules/pacing/`、`modules/remote_bitrate_estimator/`、`call/bitrate_allocator.cc` |
| 08 | `video-pipeline` | 视频发送/接收链路 | `08-video-pipeline.md` | `video/video_send_stream_impl.cc`、`video/video_stream_encoder.cc`、`video/rtp_video_stream_receiver2.cc`、`video/video_stream_decoder2.cc`、`modules/video_coding/` |
| 09 | `audio-pipeline` | 音频发送/接收链路 | `09-audio-pipeline.md` | `audio/{audio_send_stream,audio_receive_stream,channel_send,channel_receive}.cc`、`modules/audio_coding/neteq/`、`modules/audio_coding/acm2/` |
| 10 | `audio-processing` | 音频前处理（APM） | `10-audio-processing.md` | `modules/audio_processing/{aec3,agc2,ns}/`、`modules/audio_processing/audio_processing_impl.cc`、`modules/audio_device/` |
| 11 | `video-adaptation` | 视频自适应与质量调控 | `11-video-adaptation.md` | `video/adaptation/`、`api/adaptation/`、`video/encoder_bitrate_adjuster.cc`、`video/quality_scaling_tests.cc`、`modules/congestion_controller/` 中的带宽消费侧 |
| 12 | `e2ee-sframe` | SFrame 端到端加密 | `12-e2ee-sframe.md` | `modules/sframe/`、`api/sframe/`、`video/sframe_video_receive_delegate.cc` |
| 13 | `build-test` | 构建/测试/SDK 绑定 | `13-build-and-sdk.md` | `BUILD.gn`、`.gn`、`DEPS`、`agents/`、`knowledge_base/`、`sdk/android/`、`sdk/objc/`、`test/pc/e2e/` |

> 编号说明：表中 Agent 代号按领域命名，文档编号 `01`~`13` 与 Agent 一一对应（总控为 `00`）。

**为什么是 12 个流程 Agent（不是 8 或 16）：**

- **不能再少**：
  - 03/04 必须分开：SDP 协商（6748 行状态机）与 ICE（2722 行 + DTLS）的线程、失败模式、
    时序完全不同，合成一篇会变成 1200 行的怪物且两类读者都不满意。
  - 08/09 必须分开：音视频链路实现差异极大（见切分原则 2）。
  - 10 必须单列：APM 87,331 行，占 `modules/` 的 21%。它是**唯一在采集侧就做重度 DSP 的模块**，
    且与 09 的边界（APM 在 ACM 之前还是之后）是读代码时最常见的困惑点。
  - 11 必须单列：自适应逻辑横跨 `video/adaptation/`、`api/adaptation/`、
    `modules/congestion_controller/` 三处，且是 WebRTC「弱网体验」的核心，切给 08 会让 08 超载。
- **不建议再多**：
  - 06（rtp_rtcp 76,959 行）内部虽然大，但它是高度同构的「包处理」，再拆会互相抄。
  - `modules/desktop_capture`（36,783 行）和 `modules/video_capture`（8,392 行）**不进本轮**：
    它们是平台相关的采集封装（Linux 下主要是 PipeWire/V4L2），不在主链路上。
    在 `00-overview.md` 里各写一段说明定位即可。
  - `stats/`（793 行）和 `logging/`（23,755 行）**不进本轮**：前者太小，后者的 RTC event log
    是独立序列化议题，可在 13 里带一段。
  - `media/`（44,331 行）不单列：它是「引擎」层，职责是**把 api 接口接到 modules 实现上**，
    内容会分散在 08/09 的 handoff 里讲。

---

## 四、契约（Agent 之间对齐用）

WebRTC 没有单向流水线，所以契约分**三个平面**声明。每篇文档必须在 handoff 小节
明确指出「我在哪个平面、上游给我什么、下游从哪个符号接手」。

### 4.1 控制面时序

```
                           ┌──────────── pc/ (Agent 03) ────────────┐
 AddTrack ──► CreateOffer ──► SetLocalDescription ──► [信令通道] ──► SetRemoteDescription
                (03)              (03)                                  (03)
                                    │
                                    ▼
                          JsepTransportController (04)
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
              IceTransport    DtlsTransport    SctpTransport
                 (04)             (04)             (05)
```

### 4.2 数据面：发送侧

```
 VideoTrackSource ──► VideoStreamEncoder ──► VideoSendStreamImpl ──► RtpVideoSender
      (api)               (08)                    (08)                  (08)
                                                                          │
     RTPSender (06) ◄──────────────────────────────────────────────────────┘
          │
          ├──► PacedSender (07) ──► PacketRouter ──► Transport (04)
          └──► RTCP (06) ──► RtpTransportControllerSend (07)
```

### 4.3 数据面：接收侧

```
 Transport (04) ──► RtpTransport::OnRtpPacket ──► RtpDemuxer(level1) (06)
                                                          │
                              ┌───────────────────────────┴──────────┐
                              ▼                                      ▼
                   RtpVideoStreamReceiver2 (08)            ChannelReceive (09)
                              │                                      │
                   video_coding::JitterBuffer              NetEq (09)
                              │                                      │
                   VideoStreamDecoder2 (08)              AudioDecoder (09)
                              │                                      │
                        VideoFrame                              AudioFrame
```

### 4.4 handoff 表

| handoff | 上游交付 | 下游接手 | 必须讲清的符号 |
| --- | --- | --- | --- |
| H1 | 01 → 全员 | 02~13 | `TaskQueueBase` 语义、`Timestamp`/`TimeDelta` 不变量、`RTC_GUARDED_BY` 与 `SequenceChecker`、`scoped_refptr` 所有权 |
| H2 | 02 → 03/08/09 | 03/08/09 | `PeerConnectionInterface` 的回调线程保证、`MediaStreamTrackInterface` 的 source/sink 链 |
| H3 | 03 → 04 | 04 | `SessionDescriptionInterface` 里 `m=` 行的 MID 如何映射到 `JsepTransport` |
| H4 | 04 → 06/08/09 | 06/08/09 | `DtlsTransportInternal` 的 `SendPacket` 契约、SRTP 加解密的边界在哪一层 |
| H5 | 06 → 08/09 | 08/09 | `RtpPacketReceived` 的 header extension 已解出、SSRC/MID 已 demux |
| H6 | 07 → 06/08 | 06/08 | `TargetTransferRate` 如何变成 `RtpSenderInterface::SetParameters` 的编码目标 |
| H7 | 08 ↔ 09 | 08/09 | 音画同步：`RtpStreamsSynchronizer` 用的是哪个时钟、`stream_synchronization.cc` 的 NTP 换算 |
| H8 | 12 → 08/09 | 08/09 | SFrame 解密发生在抖动缓冲之前还是之后（这决定了 `frame_transformer` 的插入点） |

---

## 五、文档规范（强制）

1. **锚点格式**：所有源码位置写成
   `[文件名:行号](../../../webrtc/相对路径#L行号)`，行段用 `#L32-L45`。
   - 路径**相对当前 Markdown 文档**。文档在 `source_learn/webrtc/docs/`，
     源码在 `source_learn/webrtc/docs/../../../webrtc/`，故前缀固定 `../../../webrtc/`。
   - 已实测验证：`realpath --relative-to=source_learn/webrtc/docs webrtc/pc/peer_connection.cc`
     → `../../../webrtc/pc/peer_connection.cc`。
   - 显示文字保留 `文件名:行号`，便于肉眼阅读与机械校验。
2. **front-matter** 必需字段：`doc_id` / `title` / `owner` / `status` / `confidence` / `generated_at`。
3. **每篇必含**：① 一句话定位；② 时序图（mermaid）；③ 关键数据结构（表格：类/结构体、文件:行、作用）；
   ④ 逐步走查（带锚点，讲清「谁调用谁、传了什么、返回什么」）；
   ⑤ handoff 小节；⑥ 读源码时的坑（至少 3 条，必须是实际读出来的反直觉之处）。
4. **禁止编造**：行号必须来自实际 `grep -n` / `read`。查不到的写「未确认」，不要猜。
5. **篇幅目标**：250~500 行。宁可精炼也不要注水。

---

## 六、执行批次与验证

| 批次 | Agent | 并行度 | 说明 |
| --- | --- | --- | --- |
| B0 | 源码下载 | — | `gclient sync` 补齐 `build/`、`third_party/`（并行进行，不阻塞文档） |
| B1 | 01 | 1 | 先出 01，它是其余 12 篇的共同前置（H1 契约） |
| B2 | 02 | 1 | 02 定义 API 边界，是 03/08/09 的共同前置（H2 契约） |
| B3 | 03, 04, 05, 06 | 4 | 传输与控制面主干 |
| B4 | 07, 08, 09, 10 | 4 | 媒体数据面 + 拥塞控制 |
| B5 | 11, 12, 13 | 3 | 横切关注点 |
| B6 | 总控 | 1 | 写 00-overview + INDEX，机械校验全部锚点 |

**机械校验**（`plan/verify_anchors.py`，非 LLM）：逐条解析文档里的链接，
断言目标文件存在、行号 ≤ 文件行数、行段有序。任何一条失败即视为该文档未完成。

---

## 附录 A：关于用户点名的 `rules.md`

用户第一轮以 `@/home/edwin/SourceCode/rules.md` 指定规则文件，但该路径**在磁盘上不存在**
（`find / -maxdepth 6 -iname 'rules.md'` 无结果）。

实际生效的规则是 [`prompt.md`](../../prompt.md)：

1. 源码探索文档放 `source_learn/<仓库名>/`，至少含 `plan/` 与 `docs/`；
2. 对某源码目录的提问，文档也放对应仓库的 `docs/`；
3. Markdown 中源码位置统一写 `[文件名:行号](相对路径#L行号)` 以便 VSCode 跳转。

本计划完全按这份规则执行。另注：WebRTC 仓库自身也有规则体系
（`knowledge_base/rules/` 下 63 条代码规范、`agents/prompts/` 下 agent 工作流），
那是**给改 WebRTC 代码的人**用的，与本轮「探索源码」的文档规则无关，但 13 号 Agent 会单独介绍它们。

## 附录 B：与既有仓库文档的一致性

`source_learn/` 下已有 7 个仓库（AOSP / claude-code-main / deepseek-harness / flutter /
flutter_ohos / v8 / vue）+ ffmpeg，统一采用 `plan/plan.md` + `plan/prompts/agents.md`
+ `docs/NN-*.md` + `docs/INDEX.md` 结构，本计划沿用同一结构，
锚点写法与 [`ANCHOR-LINKS.md`](../../ANCHOR-LINKS.md) 记录的一致。

## 附录 C：源码下载状态（B0 批次）

原始检出为 **shallow clone（depth=1）**，缺 `build/` 与 `third_party/`（DEPS 管理），
导致 `gn gen` 无法运行（`.gn` 引用 `//build/config/BUILDCONFIG.gn`，138 个源文件
`#include "third_party/..."`）。

**探索文档的可行性不依赖该下载**：所有锚点指向的是源码树里已有的 7925 个文件，
`third_party/` 只影响「能否编译」，不影响「能否阅读」。

### 实际踩过的两个 gclient 坑（重要，避免重复）

1. **solution 名必须是 `src`**。WebRTC 的 `DEPS` 里路径写成 `src/build`、`src/third_party`。
   若 `.gclient` 里写 `"name": "webrtc"`，gclient 会去找 `webrtc/build` 并在
   `configure_third_party_exclude.py` 处直接失败。
2. **gclient 拒绝 solution 路径经过 symlink**，报
   `Dependency path 'src' goes through a symlink, which may look outside the gclient root`。
   必须让 `src` 是真实目录。

### 最终布局

```
/home/edwin/SourceCode/webrtc_deps/
├── .gclient                 # solution name = "src"
└── src/                     # 真实目录（仓库实体）
/home/edwin/SourceCode/webrtc -> webrtc_deps/src   # 符号链接，保持原路径可用
```

**关键：所有文档锚点都写成 `../../../webrtc/...`，经符号链接解析正常，校验全部通过。**
用户原有的 `/home/edwin/SourceCode/webrtc` 路径完全不受影响。

### 下载进度（✅ 已完成）

| 目录 | 状态 |
| --- | --- |
| `build/` | ✅ 已就位（含 `config/BUILDCONFIG.gn`） |
| `testing/` | ✅ 已就位 |
| `buildtools/` | ✅ 已就位（含 `gn` 2669） |
| `third_party/` | ✅ 已就位（316 个条目，13 GB） |
| `tools/` | ✅ 已就位 |
| `ios/` | ❌ 未下载（`target_os` 未含 `ios`） |

仓库总大小从 162 MB 增长到 **17 GB**。

**关键经验：必须加 `--no-history`。** 第一次不带该参数，拉了 2 小时只到 7.4 GB
且仍未完成（chromium `third_party` 的完整 git 历史有数十 GB）。
加 `--no-history` 后同一仓库约 40 分钟完成。

### 构建已实测通过

```
$ gn --version
2669 (8bd5f7a61c5b)

$ gn gen out/Default
Generating compile_commands took 188ms
Done. Made 8211 targets from 451 files in 607ms

$ autoninja -C out/Default api:scoped_refptr_unittest_bin
[1558/1559] LINK ./api_scoped_refptr_unittest_bin

$ ./out/Default/api_scoped_refptr_unittest_bin
[==========] 5 tests from 1 test suite ran. (0 ms total)
[  PASSED  ] 5 tests.
```

**`--nohooks` 会跳过两件必要的事**，需手动补（否则 `gn gen` 会失败）：

1. **sysroot**：`Missing sysroot (//build/linux/debian_bullseye_amd64-sysroot)`
   → `python3 build/linux/sysroot_scripts/install-sysroot.py --arch=amd64`（216 MB）
2. **hermetic Python**：`.gn:24` 的 `script_executable` 指向
   `third_party/cpython3/host/bin/python3`，由 CIPD 步骤落地

产出：**8211 个 target**、**1228 个 executable**。`ninja` 版本 `1.12.1`。
