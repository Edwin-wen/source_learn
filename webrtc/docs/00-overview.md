---
doc_id: 00-overview
title: WebRTC 源码总览
owner: lead
status: done
confidence: high
generated_at: 2026-12-14
---

# WebRTC 源码总览

> 仓库：`/home/edwin/SourceCode/webrtc`（WebRTC `main` @ `66bfea4895`，2026-12-14 版）
> 本目录 13 篇文档的总入口。每篇都经过机械锚点校验（2784 条全部通过）。

---

## 一、一句话定位

**WebRTC 不是一条流水线，而是一个「控制面 + 数据面 + 横切面」三维结构的多线程实时通信库。**
你无法像读 FFmpeg 那样找一个 `main` 循环读完；必须按「谁在哪个线程、被什么事件驱动」来读。

| 统计项 | 数值 |
| --- | ---: |
| C/C++ 规模 | 1,416,116 行 / 5611 文件 |
| 全仓文件 | 7925 |
| GN target | 约 2556（169 个 `BUILD.gn`） |
| 单元测试 | 956 个 `*unittest.cc` |
| 模块数 | 30 个顶层目录 |

---

## 二、必须最先纠正的 5 个前提（本仓库实测）

这 5 条是 13 个 agent 一致发现的、与「常见认知/旧文档」不符的事实。**先读这一节，能省掉几小时弯路。**

### 2.1 workthread 已被删除 —— 不是「signaling + worker + network 三线程」

`PeerConnectionFactoryDependencies` 只有 `network_thread` 与 `signaling_thread` 两个字段，
注释明说 "The network thread is also used as the worker thread. Support for a separate
worker thread has been removed"
（[peer_connection_interface.h:1472-1477](../../../webrtc/api/peer_connection_interface.h#L1472-L1477)），
同处还有 `#define WEBRTC_REMOVED_WORKER_THREAD 1`
（[peer_connection_interface.h:1457](../../../webrtc/api/peer_connection_interface.h#L1457)）。

**陷阱**：代码里到处是 `worker_queue` / `worker_sequence_checker_` 这类命名，
但它们**都不是 worker 线程**——`VideoStreamBufferController` 的 `worker_queue` 实参其实是
`call->network_thread()`；`NackRequester` 的 `RTC_DCHECK_RUN_ON(worker_thread_)` 里
`worker_thread_` 也是 network thread。官方 `g3doc/implementation_basics.md` 与
`api/g3doc/threading_design.md` 的三线程描述**均已过时**。

### 2.2 NetEq 不只是抖动缓冲

它同时做**丢包隐藏（PLC）**、**时间拉伸/压缩**、**变速播放**，且在结构上**永不返回空**
（内部 `sync_buffer` 保留 overlap 前瞻，靠 `tick_timer` 以 `GetAudio` 次数计量时间）。
详见 [09-audio-pipeline.md](09-audio-pipeline.md)。

### 2.3 SFrame 不替代 SRTP，而是在它之外再加一层

SRTP 是**逐跳**加密（SFU 必须解密再加密，因为它自己是 SRTP 端点）；
SFrame 是**端到端**加密（SFU 只转发密文，`key_id` 明文可见所以能观察轮换时机，但解不开内容）。
两者在链路上**叠加**而非二选一。详见 [12-e2ee-sframe.md](12-e2ee-sframe.md)。

### 2.4 `modules/` 不是一个模块，是 17 个正交子系统

最大的五个：`audio_processing`（87,331 行）、`rtp_rtcp`（76,959）、`video_coding`（71,966）、
`audio_coding`（58,797）、`desktop_capture`（36,783）。按目录切文档必然写成流水账，
所以本套文档按**链路**切。

### 2.5 `api/` 层的回调线程**没有保证**

`api/g3doc/threading_design.md:37-39` 原文：
"At the moment, the API does not give any guarantee on which thread the callbacks
and events are called on"。但 `api/peer_connection_interface.h:1238-1243` 又说「都在 signaling thread」。
**两者不矛盾但指的不是一回事**：前者是契约（不承诺），后者是实现现状（当前确实都在）。
写应用代码必须按前者防御。详见 [02-api-surface.md](02-api-surface.md)。

---

## 三、三平面架构总图

```
┌───────────────────────────── 应用层 ──────────────────────────────┐
│  examples/ (253)  ·  sdk/android (220 java)  ·  sdk/objc (367)     │
└────────────────────────────────┬──────────────────────────────────┘
                                 │  只依赖 api/
┌────────────────────────────────▼──────────────────────────────────┐
│                      api/  (99,932 行) —— 唯一稳定边界             │
│  PeerConnectionFactoryInterface → PeerConnectionInterface         │
│  → RtpSender/RtpReceiver/RtpTransceiver → MediaStreamTrack         │
└────────────────────────────────┬──────────────────────────────────┘
                                 │
    ┌────────────────────────────┼────────────────────────────┐
    │       控制面（低频、状态机）  │      数据面（高频、流水线）   │
    ▼                            ▼                            ▼
┌──────────────┐        ┌──────────────────┐        ┌──────────────┐
│ pc/ 154,056  │        │ video/ 103,221   │        │ audio/ 18,225│
│ SDP 协商(03) │        │ 视频收发 (08)     │        │ 音频收发 (09) │
│ JSEP/传输(04)│        │ 自适应 (11)       │        │ APM (10)     │
│ DataChannel  │        │                  │        │              │
│    (05)      │        │                  │        │              │
└──────┬───────┘        └────────┬─────────┘        └──────┬───────┘
       │                         │                          │
       ▼                         ▼                          ▼
┌──────────────┐        ┌──────────────────────────────────────────┐
│ p2p/ 61,862  │        │  modules/ 421,457 —— 17 个正交子系统      │
│ ICE/DTLS (04)│        │  rtp_rtcp(06) · video_coding · audio_coding│
│ net/ 38,287  │        │  congestion_controller(07) · pacing ·      │
│ dcsctp  (05) │        │  sframe(12) · audio_processing(10) ...     │
└──────────────┘        └──────────────────────────────────────────┘
                                 │
┌────────────────────────────────▼──────────────────────────────────┐
│   call/ (30,622) —— Call 对象：一条 PeerConnection 对应一个 Call    │
│   带宽分配、RTP 二级 demux、音视频流工厂、抖动缓冲调度               │
└────────────────────────────────┬──────────────────────────────────┘
                                 │
┌────────────────────────────────▼──────────────────────────────────┐
│  rtc_base/ (89,765) —— 基础设施：TaskQueue / Timestamp / 引用计数    │
│  common_audio (15,994) · common_video (11,285) · logging (23,755)   │
└───────────────────────────────────────────────────────────────────┘
```

**读代码的主线不是目录，而是「Call 对象」**（[call.h:58](../../../webrtc/call/call.h#L58)）：
它是一条 `PeerConnection` 的运行时化身，持有所有 send/receive stream、共享带宽估计。

---

## 四、13 篇文档导读

### 推荐阅读顺序

**第一层（必读，建立地基）** → **第二层（按角色选读）** → **第三层（专题深挖）**

| 顺序 | 文档 | 一句话 | 行数 |
| ---: | --- | --- | ---: |
| 1 | [01-foundation-threading](01-foundation-threading.md) | TaskQueue / Timestamp / 引用计数，全局地基 | 499 |
| 2 | [02-api-surface](02-api-surface.md) | 公开 API 边界与对象模型 | 417 |
| 3 | [03-sdp-negotiation](03-sdp-negotiation.md) | SDP 协商状态机（控制面入口） | 263 |
| 4 | [04-ice-and-dtls](04-ice-and-dtls.md) | ICE 连通性 + DTLS/SRTP 密钥 | 498 |
| 5 | [05-datachannel-sctp](05-datachannel-sctp.md) | 第二条数据通路（SCTP） | 615 |
| 6 | [06-rtp-rtcp-core](06-rtp-rtcp-core.md) | RTP/RTCP 与两级 demux | 618 |
| 7 | [07-congestion-control](07-congestion-control.md) | 带宽估计 / Pacer / 分配 | 497 |
| 8 | [08-video-pipeline](08-video-pipeline.md) | 视频收发链路 | 403 |
| 9 | [09-audio-pipeline](09-audio-pipeline.md) | 音频收发 + NetEq | 507 |
| 10 | [10-audio-processing](10-audio-processing.md) | AEC3 / NS / AGC2（APM） | 497 |
| 11 | [11-video-adaptation](11-video-adaptation.md) | 弱网自适应决策 | 494 |
| 12 | [12-e2ee-sframe](12-e2ee-sframe.md) | 端到端加密 | 450 |
| 13 | [13-build-and-sdk](13-build-and-sdk.md) | 构建 / 测试 / SDK / 仓库规则 | 566 |

### 按角色的最短路径

| 你是 | 读这些就够 |
| --- | --- |
| **应用开发者**（只想用 API） | 02 → 03 → 08/09（按需） |
| **弱网优化** | 01 → 06 → 07 → 11 → 08 |
| **音质问题** | 09 → 10 → 06 |
| **画质问题** | 08 → 11 → 06 → 07 |
| **连接失败排查** | 03 → 04 |
| **数据通道** | 05 → 04 |
| **安全 / E2EE** | 04 → 12 |
| **要改 WebRTC 代码** | 01 → 13（规则体系）→ 你改的那篇 |

---

## 五、跨文档 handoff 汇总

| # | 上游 → 下游 | 交付物 | 关键符号 |
| --- | --- | --- | --- |
| H1 | 01 → 全员 | 线程/时间/所有权语义 | `TaskQueueBase`、`Timestamp`、`scoped_refptr`、`RTC_GUARDED_BY` |
| H2 | 02 → 03/08/09 | API 契约与回调线程 | `PeerConnectionInterface`、回调不保证线程 |
| H3 | 03 → 04 | m= 行 + ICE/DTLS 参数 | `TransportStateSnapshot`（**不要回头解析 SDP**） |
| H4 | 04 → 06/08/09 | 加密传输契约 | `PF_SRTP_BYPASS` → `SrtpTransport::ProtectRtp` |
| H5 | 06 → 08/09 | 已解析的 RTP 包 | `RtpPacketReceived`（扩展已解、SSRC/MID 已路由） |
| H6 | 07 → 08/11 | 目标码率 | `TargetTransferRate`（`target_bitrate=0` 表示该流暂停） |
| H7 | 08 ↔ 09 | 音画同步 | RTCP SR 的 RTP↔NTP 线性映射；**音频是 master** |
| H8 | 12 ↔ 08/09 | 帧解密插入点 | 解密在 JitterBuffer **之前**、NACK 记账**之前** |

---

## 六、术语表

| 术语 | 含义 | 详见 |
| --- | --- | --- |
| **TaskQueue** | 顺序执行单元，WebRTC 所有执行的载体（不一定是真线程） | [01](01-foundation-threading.md) |
| **SequenceChecker** | 单线程守卫，配合 `RTC_GUARDED_BY` 做编译期标注 | [01](01-foundation-threading.md) |
| **Timestamp / TimeDelta** | 微秒精度强类型时间；**不要用 `int64_t` ms** | [01](01-foundation-threading.md) |
| **scoped_refptr** | 侵入式引用计数，`api/` 层主力，`make_ref_counted` 创建 | [01](01-foundation-threading.md) |
| **CopyOnWriteBuffer** | RTP 包零拷贝共享的基础 | [01](01-foundation-threading.md) |
| **MID** | Media ID，SDP `a=mid`，用于 bundle 后区分多路流 | [06](06-rtp-rtcp-core.md) |
| **SSRC** | RTP 流标识，一条轨道一个 | [06](06-rtp-rtcp-core.md) |
| **两级 demux** | Level 1 按 MID→BaseChannel；Level 2 按 SSRC→stream | [06](06-rtp-rtcp-core.md) |
| **TWCC / TransportFeedback** | 传输层拥塞控制反馈（RFC 8888 是另一套，二者互斥） | [06](06-rtp-rtcp-core.md)、[07](07-congestion-control.md) |
| **GoogCC** | 默认拥塞控制（delay + loss 两腿，融合点在 `SendSideBandwidthEstimation`） | [07](07-congestion-control.md) |
| **NetEq** | 音频抖动缓冲 + PLC + 变速，结构上永不返回空 | [09](09-audio-pipeline.md) |
| **APM** | 音频前处理：AEC3 / NS / AGC | [10](10-audio-processing.md) |
| **Simulcast** | 同内容多分辨率编码，各层独立自适应 | [11](11-video-adaptation.md) |
| **SVC** | 分层编码（时间/空间层），按层丢弃 | [11](11-video-adaptation.md) |
| **SRTP** | 逐跳媒体加密（SFU 是端点） | [04](04-ice-and-dtls.md) |
| **SFrame** | 端到端帧加密（SFU 只转发密文） | [12](12-e2ee-sframe.md) |
| **SCTP** | DataChannel 的传输层，独立的拥塞控制 | [05](05-datachannel-sctp.md) |
| **field trial** | 运行时开关，`WebRTC-XXX/.../`，**大量分支默认不生效** | [13](13-build-and-sdk.md) |

---

## 七、全局「未确认」与问题清单

汇总各篇如实标注的不确定项。**这些不是文档缺陷，是代码本身的边界。**

| 来源 | 未确认项 | 原因 |
| --- | --- | --- |
| 01 | `peer_connection.cc` 的 `signaling_thread_safety_` 回调保证 | 仅局部抽查，未逐行验证 |
| 07 | `LossBasedBweV2` 默认是否启用 | 静态推断为启用，但无法排除 FieldTrials 实现差异 |
| 07 | 断网恰好 2s 是否触发 `kStreamTimeOut` | 边界条件，取决于精确时间戳 |
| 08 | H.264 依赖退化为 `RtpSeqNumOnlyRefFinder` 后，恢复时间的精确上界 | 受 NACK 重试/包数上限与 200ms/3s 等待预算共同约束 |
| 10 | 关 AEC3 的精确 CPU 节省比例 | 需实测 `audioproc_f`，文档给的是结构性分析 |
| 12 | `third_party/sframe/` 的 `max_overhead` 与位布局 | **该目录不在当前 checkout**（DEPS 仅 import 规则） |
| 12 | `kPerFrame` 视频接收 | 代码里是 TODO + `break`，**能发不能收** |
| 13 | `COMMON_METADATA` 的 `agentic_review` 消费方 | 本仓内无任何代码引用，推测是 Google 内部工具 |
| 13 | GN 构建命令 | **依赖未就绪，未经实测**（见第八节） |

---

## 八、源码下载状态（✅ 已完成，构建已实测通过）

本仓库原始检出为 **shallow clone（depth=1）**，缺 `build/`、`third_party/`、`tools/` 等
DEPS 管理目录，导致：

- `.gn` 引用的 `//build/config/BUILDCONFIG.gn` 缺失 → `gn gen` 不可能成功
- 138 个源文件 `#include "third_party/..."` → 编译必然失败

**现状：已修复并验证。** 仓库从 162 MB 增长到 **17 GB**，
`third_party/`（316 个条目）与 `tools/` 已就位。

| 验证项 | 结果 |
| --- | --- |
| `gn --version` | `2669 (8bd5f7a61c5b)` |
| `ninja --version` | `1.12.1` |
| `gn gen out/Default` | ✅ `Done. Made 8211 targets from 451 files in 607ms` |
| `autoninja ... api:scoped_refptr_unittest_bin` | ✅ 1559 steps 编译链接成功 |
| 运行该测试二进制 | ✅ `[ PASSED ] 5 tests` |

**踩过的四个坑**（写在这里避免重复）：

1. **solution 名必须是 `src`**。WebRTC 的 `DEPS` 里路径写成 `src/build`、`src/third_party`，
   若 `.gclient` 里 `"name": "webrtc"`，gclient 会去找 `webrtc/build` 而失败。
2. **gclient 拒绝 solution 路径经过 symlink**。必须让 `src` 是真实目录。
3. **必须加 `--no-history`**。默认 `gclient sync` 会拉 chromium `third_party` 的**完整 git 历史**
   （实测 2 小时只到 7.4 GB 且未完成）；加 `--no-history` 后约 40 分钟完成。
4. **`--nohooks` 会跳过两件必要的事**，之后要手动补：
   (a) **sysroot** —— `Missing sysroot (//build/linux/debian_bullseye_amd64-sysroot)`，
       跑 `python3 build/linux/sysroot_scripts/install-sysroot.py --arch=amd64`（216 MB）；
   (b) **hermetic Python** —— `.gn:24` 的 `script_executable` 指向
       `third_party/cpython3/host/bin/python3`，由 CIPD 步骤落地。

当前布局：`/home/edwin/SourceCode/webrtc_deps/src` 是真实目录（仓库实体），
`/home/edwin/SourceCode/webrtc` 是指向它的符号链接（保持你的原始路径可用）。
**所有文档的锚点都写成 `../../../webrtc/...`，经符号链接解析正常，校验全部通过。**

> ✅ **探索与构建现在都可用**。完整构建命令、gn args 取舍、测试跑法见
> [13-build-and-sdk.md](13-build-and-sdk.md)。
> 注：`src/ios` 仍缺（`target_os` 未含 `ios`），iOS 构建未实测。


## 九、怎么用这套文档

1. **每个锚点都可 Ctrl/Cmd+点击跳转**，格式为「方括号内写 `文件名:行号`，
   圆括号内写相对路径加 `#L行号`」，例如
   [call.h:58](../../../webrtc/call/call.h#L58) 指向 `call.h` 第 58 行；
   行段写成 `#L58-L70`。
2. **行号对 commit `66bfea4895` 有效**。若仓库更新，行号会漂移——
   用 `plan/verify_anchors.py` 批量检查，失败的行号需要重新定位。
3. **看到「未确认」就当真**：那些地方作者也没有验证，不要当事实引用。
4. **改代码前先读 [13](13-build-and-sdk.md) 的规则体系**：仓库自带 63 条代码规范
   （`knowledge_base/rules/`）+ agent 工作流（`agents/prompts/`），能显著降低返工。

---

## 十、校验状态

```
扫描文档: 13 篇
源码锚点: 2784 条
通过    : 2784 条
失败    : 0 条
```

校验脚本：[`plan/verify_anchors.py`](../plan/verify_anchors.py)
（检查文件存在、行号在范围内、行段有序、前缀正确）。
