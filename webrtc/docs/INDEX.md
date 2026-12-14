---
doc_id: INDEX
title: WebRTC 源码探索文档索引
owner: lead
status: done
confidence: high
generated_at: 2026-12-14
---

# WebRTC 源码探索文档索引

> 仓库：`/home/edwin/SourceCode/webrtc`（WebRTC `main` @ `66bfea4895`，2026-12-14 版）
> 13 篇文档 + 1 篇总览，2784 条源码锚点全部机械校验通过。

**从这里开始** → [00-overview.md](00-overview.md)（含「必须先纠正的 5 个前提」）

---

## 文档清单

| # | 文档 | 主题 | 行数 | 锚点 | confidence |
| --- | --- | --- | ---: | ---: | --- |
| 00 | [00-overview.md](00-overview.md) | 总览：三平面架构、纠正前提、术语表 | 320 | 4 | high |
| 01 | [01-foundation-threading.md](01-foundation-threading.md) | TaskQueue / 线程模型 / 时间 / 引用计数 | 499 | 125 | high |
| 02 | [02-api-surface.md](02-api-surface.md) | 公开 API 边界与对象模型 | 417 | 177 | high |
| 03 | [03-sdp-negotiation.md](03-sdp-negotiation.md) | SDP 协商状态机 | 263 | 117 | high |
| 04 | [04-ice-and-dtls.md](04-ice-and-dtls.md) | ICE 连通性 + DTLS/SRTP | 498 | 134 | high |
| 05 | [05-datachannel-sctp.md](05-datachannel-sctp.md) | DataChannel 与 SCTP | 615 | 154 | high |
| 06 | [06-rtp-rtcp-core.md](06-rtp-rtcp-core.md) | RTP/RTCP 收发与两级 demux | 618 | 159 | high |
| 07 | [07-congestion-control.md](07-congestion-control.md) | 拥塞控制、Pacer、带宽分配 | 497 | 111 | high |
| 08 | [08-video-pipeline.md](08-video-pipeline.md) | 视频发送/接收链路 | 403 | 148 | high |
| 09 | [09-audio-pipeline.md](09-audio-pipeline.md) | 音频链路与 NetEq | 507 | 139 | high |
| 10 | [10-audio-processing.md](10-audio-processing.md) | APM：AEC3 / NS / AGC2 | 497 | 152 | high |
| 11 | [11-video-adaptation.md](11-video-adaptation.md) | 视频自适应与质量调控 | 494 | 85 | high |
| 12 | [12-e2ee-sframe.md](12-e2ee-sframe.md) | SFrame 端到端加密 | 450 | 155 | high |
| 13 | [13-build-and-sdk.md](13-build-and-sdk.md) | 构建 / 测试 / SDK / 仓库规则 | 566 | 138 | high |

---

## 按问题找文档

| 你想知道 | 看这篇 |
| --- | --- |
| 为什么回调不在我预期的线程上 | [01](01-foundation-threading.md)、[02](02-api-surface.md) |
| API 能做什么、不能做什么 | [02](02-api-surface.md) |
| SetRemoteDescription 之后发生了什么 | [03](03-sdp-negotiation.md) |
| 连接建不起来 / ICE 失败 | [04](04-ice-and-dtls.md) |
| 媒体为什么是加密的、在哪加密的 | [04](04-ice-and-dtls.md) |
| DataChannel 可靠性怎么配 | [05](05-datachannel-sctp.md) |
| 包丢了谁负责重传 | [06](06-rtp-rtcp-core.md) |
| 为什么码率上不去 | [07](07-congestion-control.md)、[11](11-video-adaptation.md) |
| 为什么画面卡 / 花屏 | [08](08-video-pipeline.md) |
| 为什么声音断续 / 有回声 | [09](09-audio-pipeline.md)、[10](10-audio-processing.md) |
| 弱网下为什么自动降分辨率 | [11](11-video-adaptation.md) |
| 怎么给会议加端到端加密 | [12](12-e2ee-sframe.md) |
| 怎么编译、怎么跑测试 | [13](13-build-and-sdk.md) |
| 怎么用 AI 辅助改这个仓库 | [13](13-build-and-sdk.md) |

---

## 计划与工具

| 文件 | 用途 |
| --- | --- |
| [plan/plan.md](../plan/plan.md) | 探索计划：切分原则、Agent 编制、契约定义 |
| [plan/prompts/agents.md](../plan/prompts/agents.md) | 13 个 Agent 的完整提示词 + 共享契约 |
| [plan/verify_anchors.py](../plan/verify_anchors.py) | 锚点机械校验脚本（非 LLM） |

**重新校验全部锚点**：

```bash
cd /home/edwin/SourceCode/source_learn/webrtc
python3 plan/verify_anchors.py
```

输出应为 `2784 通过 / 0 失败`。若仓库 commit 变更导致行号漂移，该脚本会精确列出哪些锚点失效。

---

## 校验状态

```
扫描文档: 14 篇
源码锚点: 2789 条
通过    : 2789 条
失败    : 0 条
```

## 源码树状态

| 项 | 值 |
| --- | --- |
| 仓库 | WebRTC `main` @ `66bfea4895`（2026-12-14） |
| 大小 | 17 GB（完整依赖，原为 162 MB shallow clone） |
| `gn` / `ninja` | `2669` / `1.12.1` |
| `gn gen` 产出 | 8211 个 target / 1228 个 executable |
| 构建验证 | ✅ `api:scoped_refptr_unittest_bin` 编译并运行通过（5 tests PASSED） |

> 注：00-overview 与 INDEX 自身的锚点数不计入此统计的文档级明细，但同样经过校验。
