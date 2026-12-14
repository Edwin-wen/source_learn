# FFmpeg 源码探索 · 文档索引

> 仓库：`/home/edwin/SourceCode/ffmpeg` — FFmpeg **9.1.git**，`master` @ `f77f966ed0`
> 产出：**11 篇**，共 **4301 行**，**1667** 个源码锚点，机械校验 **0 失败**。

## 怎么读

| 你的目的 | 读这些 |
| --- | --- |
| 第一次接触 FFmpeg 源码 | [00 总览](00-overview.md) → [01 libavutil](01-avutil-core.md) |
| 理解「一条转码命令发生了什么」 | 01 → 02 → 03 → 05 → 04 → 07 → 08 |
| 排查线上问题 | [08 调度器](08-ffmpeg-cli-scheduler.md)（先知道谁在哪个线程）→ 对应阶段 → [09 硬件](09-hwaccel.md) |
| 自己要编译 FFmpeg | [10 构建与测试](10-build-and-tests.md) |

## 文档清单

| # | 文档 | 行数 | 锚点 | 一句话 |
| --- | --- | ---: | ---: | --- |
| 00 | [总览](00-overview.md) | 290 | 12 | 版本事实、分层、端到端流水线、术语表 |
| 01 | [libavutil 基础对象层](01-avutil-core.md) | 272 | 175 | 引用计数铁律、AVFrame 五动作、COW |
| 02 | [解复用与 I/O](02-demux-and-io.md) | 378 | 229 | URL→AVPacket、probe 打分、时间基三角 |
| 03 | [解码框架](03-decode-pipeline.md) | 280 | 190 | send/receive 状态机、帧线程、BSF |
| 04 | [编码框架](04-encode-pipeline.md) | 441 | 163 | 编码侧多出的三个契约、冲刷语义 |
| 05 | [滤镜图](05-filtergraph.md) | 448 | 94 | 对象模型、格式协商、激活调度 |
| 06 | [sws / swr](06-sws-swr.md) | 450 | 178 | 像素/采样转换、色彩范围陷阱 |
| 07 | [复用与输出](07-mux-and-output.md) | 446 | 169 | 交织、trailer、时间基转换义务 |
| 08 | [fftools 调度器](08-ffmpeg-cli-scheduler.md) | 395 | 144 | 多线程 DAG、8 线程实测 |
| 09 | [硬件加速](09-hwaccel.md) | 450 | 187 | 设备/帧池、取回 CPU、零拷贝 |
| 10 | [构建与测试](10-build-and-tests.md) | 451 | 126 | configure、CONFIG_*、FATE、ABI |

## 十句最值得记住的结论

1. **解码侧没有 `codec->time_base`**——[avcodec.h:545](../../../ffmpeg/libavcodec/avcodec.h#L545) 写着 `decoding: unused`，实际用的是 `pkt_timebase`。
2. **`av_frame_ref` 不总是廉价**：`!src->buf[0]` 时会退化成深拷贝，可能返回 `ENOMEM`。
3. **`avformat_find_stream_info` 默认不吃掉数据**——它把包挂进 `packet_buffer`，`av_read_frame` 会先从那取。
4. **`send_packet` 的 `EAGAIN` 与包内容无关**：唯一触发点是「槽已满」，丢包就是丢真实码流。
5. **编码器漏冲刷 = 静默截断**：不报错，但 AAC 会丢约 42.7ms 音频、B 帧编码器最后若干帧丢失。
6. **`AVFMT_GLOBALHEADER` 全仓唯一读取者在 fftools**（[ffmpeg_mux_init.c:1540](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1540)），库本身不帮你搬这个标志。
7. **`av_write_frame` 不做时间基 rescale**——这是调用方的强制义务，漏了音画同步全错。
8. **`request_oldest` 名不副实**：`sink_links` 是大顶堆，它取的是**最大** pts，不是最小。
9. **裸用 libswscale 默认单线程**（`threads` 默认 1），要并行必须显式设 0 或 >1。
10. **`--enable-demuxer=mp4` 只警告不报错**：mp4 的注册名是 `mov`，最小构建最常见的静默失败。

## 文件结构

```
source_learn/ffmpeg/
├── plan/
│   ├── plan.md              切分依据、契约、批次（含执行回填）
│   ├── prompts/agents.md    10 个 Agent 的完整提示词
│   └── verify_anchors.py    锚点机械校验脚本
└── docs/
    ├── INDEX.md             本文件
    └── 00~10 共 11 篇
```

## 校验方式

```bash
cd /home/edwin/SourceCode/source_learn/ffmpeg
python3 plan/verify_anchors.py
```

校验四项：目标文件存在、行号在文件行数内、行段起止有序、显示文字的行号与链接 `#L` 一致。
