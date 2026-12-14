---
doc_id: 00-overview
title: FFmpeg 9.1 源码总览：七个库的分层、数据流水线与 10 篇文档导读
owner: lead
status: done
confidence: high
generated_at: 2026-12-14
---

# FFmpeg 9.1 源码总览

## 1. 一句话定位

本文是 `source_learn/ffmpeg/docs/` 的**入口**：给出仓库的版本事实、七个库的分层关系、
一条转码命令的端到端数据流水线、10 篇专题文档的阅读顺序与交叉结论。

**不讲**：任何单个子系统的内部实现细节——那些在 01~10 篇里，本文只做索引与串联。

---

## 2. 仓库事实（全部实测）

| 项 | 值 | 来源 |
| --- | --- | --- |
| 版本 | **FFmpeg 9.1.git** | [`RELEASE`](../../../ffmpeg/RELEASE) |
| 分支 / commit | `master` @ `f77f966ed0` | `git log -1` |
| 远端 | `https://github.com/FFmpeg/FFmpeg.git` | `git remote -v` |
| 顶层 C/H 规模 | 约 **180 万行** | `find . -name '*.[ch]' \| xargs cat \| wc -l` |
| 许可证 | LGPL 2.1+ / GPL 2+ 双轨 | [`LICENSE.md`](../../../ffmpeg/LICENSE.md) |

七个库的版本号（注意 **MAJOR 拆在 `version_major.h`**，只有 `version.h` 时说明该库三者同处一个文件）：

| 库 | 版本 | MAJOR 位置 | 角色 |
| --- | --- | --- | --- |
| `libavcodec` | 63.31.100 | [version_major.h:28](../../../ffmpeg/libavcodec/version_major.h#L28) | 编解码器 + 编解码框架 |
| `libavformat` | 63.21.102 | [version_major.h:32](../../../ffmpeg/libavformat/version_major.h#L32) | 容器格式 + I/O + 协议 |
| `libavfilter` | 12.12.101 | [version_major.h:30](../../../ffmpeg/libavfilter/version_major.h#L30) | 滤镜图 |
| `libavutil` | 61.21.102 | [version.h:81](../../../ffmpeg/libavutil/version.h#L81) | 基础库（**三者在同一文件**）|
| `libavdevice` | 63.6.100 | [version_major.h:28](../../../ffmpeg/libavdevice/version_major.h#L28) | 采集/输出设备 |
| `libswscale` | 10.6.100 | [version_major.h:27](../../../ffmpeg/libswscale/version_major.h#L27) | 图像缩放 |
| `libswresample` | 7.7.100 | [version_major.h:29](../../../ffmpeg/libswresample/version_major.h#L29) | 音频重采样 |

> `libavutil` 的 MAJOR **63 vs 61** 是最容易看错的地方：`libavcodec`/`libavformat`/`libavdevice`
> 的 MAJOR 都是 63，但 `libavutil` 是 61（三个版本号都在 `version.h`，没有 `version_major.h` 可查）。
> 详见 [10-build-and-tests.md](10-build-and-tests.md)。

各模块代码量（`*.c` + `*.h` 行数，这决定了为什么 `libavcodec` 必须只讲框架）：

| 模块 | 文件数 | 行数 | 占比 |
| --- | ---: | ---: | ---: |
| `libavcodec` | 2426 | 1,023,126 | ~57% |
| `libavformat` | 751 | 289,187 | ~16% |
| `libavfilter` | 717 | 288,245 | ~16% |
| `libavutil` | 423 | 111,160 | ~6% |
| `libswscale` | 121 | 64,317 | ~4% |
| `fftools` | 50 | 42,986 | ~2% |
| `libavdevice` | 67 | 17,289 | ~1% |
| `libswresample` | 37 | 6,882 | <1% |

**注册表规模**（这些数字解释「为什么不能读完所有 codec」）：

| 实体 | 数量 | 注册点 |
| --- | ---: | --- |
| 解码器 | 164 个 `*dec.c` | [`libavcodec/allcodecs.c`](../../../ffmpeg/libavcodec/allcodecs.c) |
| 编码器 | 137 个 `*enc.c` | 同上 |
| demuxer | 373 | [`libavformat/allformats.c`](../../../ffmpeg/libavformat/allformats.c) |
| muxer | 190 | 同上 |
| 滤镜 | 597 | [`libavfilter/allfilters.c`](../../../ffmpeg/libavfilter/allfilters.c) |
| BSF | 55 | [`libavcodec/bitstream_filters.c`](../../../ffmpeg/libavcodec/bitstream_filters.c) |
| 解析器 | 70 | [`libavcodec/parsers.c`](../../../ffmpeg/libavcodec/parsers.c) |
| 协议 | 57 | [`libavformat/protocols.c`](../../../ffmpeg/libavformat/protocols.c) |
| 硬件后端 | 16 个 `hwcontext_*.c` | [`libavutil/hwcontext.c`](../../../ffmpeg/libavutil/hwcontext.c) |
| 像素格式 | 388 个 `AV_PIX_FMT_*` | [`libavutil/pixfmt.h`](../../../ffmpeg/libavutil/pixfmt.h) |

---

## 3. 分层关系

```mermaid
flowchart TB
    subgraph APP["应用层"]
        CLI["fftools/ ffmpeg · ffprobe · ffplay"]
        USER["你自己的程序"]
    end

    subgraph HIGH["高层 API"]
        AF["libavformat<br/>容器 · 协议 · I/O"]
        AC["libavcodec<br/>编解码框架 + 具体 codec"]
        AFL["libavfilter<br/>滤镜图"]
        AD["libavdevice<br/>采集设备"]
    end

    subgraph LOW["底层转换"]
        SWS["libswscale<br/>图像缩放/色彩转换"]
        SWR["libswresample<br/>音频重采样"]
    end

    subgraph BASE["基础设施"]
        AU["libavutil<br/>AVFrame · AVPacket · AVBuffer<br/>AVDictionary · AVClass · hwcontext · 线程"]
    end

    CLI --> AF
    CLI --> AC
    CLI --> AFL
    USER --> AF
    USER --> AC
    USER --> AFL
    AF --> AC
    AC --> AU
    AF --> AU
    AFL --> AU
    AD --> AF
    SWS --> AU
    SWR --> AU
    AFL --> SWS
    AFL --> SWR
    AC --> SWS
```

**依赖方向是严格的单向向下**：`libavutil` 不依赖任何其它 FFmpeg 库。
这条铁律决定了阅读顺序——先 `libavutil`，否则每篇都要重复解释 `AVFrame` 的所有权。

---

## 4. 端到端数据流水线

一条 `ffmpeg -i in.mp4 -vf scale=640:-1 out.webm` 的实际路径：

```mermaid
flowchart LR
    URL["URL / 文件"] -->|URLProtocol| AVIO["AVIOContext"]
    AVIO -->|read_packet 回调| DEM["demuxer<br/>AVFormatContext"]
    DEM -->|AVPacket| DEC["解码器<br/>AVCodecContext"]
    DEC -->|AVFrame| FIL["滤镜图<br/>AVFilterGraph"]
    FIL -->|AVFrame| CONV["sws / swr<br/>（若需转换）"]
    CONV -->|AVFrame| ENC["编码器<br/>AVCodecContext"]
    ENC -->|AVPacket| MUX["muxer<br/>AVFormatContext"]
    MUX -->|write_packet 回调| OUTIO["AVIOContext"]
    OUTIO -->|URLProtocol| OUT["URL / 文件"]
```

对应到文档与线程：

| 阶段 | 库 | 文档 | Scheduler 节点 |
| --- | --- | --- | --- |
| 协议 + 解复用 | libavformat | [02](02-demux-and-io.md) | `sch_add_demux` |
| 解码 | libavcodec | [03](03-decode-pipeline.md) | `sch_add_dec` |
| 滤镜 | libavfilter | [05](05-filtergraph.md) | `sch_add_filtergraph` |
| 缩放/重采样 | libswscale / libswresample | [06](06-sws-swr.md) | （在滤镜线程内） |
| 编码 | libavcodec | [04](04-encode-pipeline.md) | `sch_add_enc` |
| 复用 + 协议 | libavformat | [07](07-mux-and-output.md) | `sch_add_mux` |
| 对象/内存语义 | libavutil | [01](01-avutil-core.md) | —（贯穿全程） |

**关键认知**：上表 6 个阶段在 FFmpeg 5.1 之后**各自跑在独立线程**里，由 `ffmpeg_sched.c` 的
`Scheduler` 编排。所以读 `ffmpeg.c` 想找「转码主循环」是找不到的——
主循环被拆成了 5~8 个线程各自的 `*_thread` 函数。详见 [08](08-ffmpeg-cli-scheduler.md)。

---

## 5. 10 篇文档与阅读顺序

| # | 文档 | 讲什么 | 建议 |
| --- | --- | --- | --- |
| 01 | [avutil 基础对象层](01-avutil-core.md) | `AVBuffer`/`AVFrame`/`AVPacket` 引用计数 | **必先读** |
| 02 | [解复用与 I/O](02-demux-and-io.md) | URL→`AVPacket`，probe，时间基三角 | 主干① |
| 03 | [解码框架](03-decode-pipeline.md) | send/receive 状态机、帧线程、BSF | 主干② |
| 04 | [编码框架](04-encode-pipeline.md) | 编码侧契约、冲刷、比解码多的三个契约 | 主干③ |
| 05 | [滤镜图](05-filtergraph.md) | 对象模型、格式协商、激活调度 | 主干④ |
| 06 | [sws / swr](06-sws-swr.md) | 像素/采样转换、色彩范围 | 按需 |
| 07 | [复用与输出](07-mux-and-output.md) | `AVPacket`→字节流，交织、trailer | 主干⑤ |
| 08 | [fftools 调度器](08-ffmpeg-cli-scheduler.md) | 多线程 DAG、节点与队列 | 读 CLI 前必读 |
| 09 | [硬件加速](09-hwaccel.md) | 设备/帧池、取回 CPU、零拷贝 | 按需 |
| 10 | [构建与测试](10-build-and-tests.md) | configure、`CONFIG_*`、FATE、ABI | 想编译时读 |

**推荐两条路径：**

- **理解转码链路**：01 → 02 → 03 → 05 → 04 → 07 → 08（先理解单线程语义，再看并发编排）。
- **排查线上问题**：08（先知道谁在哪个线程）→ 对应阶段的那一篇 → 09（若涉及硬件）。

---

## 6. 跨文档契约（H1~H6）

每篇文档都声明了 handoff。汇总如下，**这是各篇之间唯一的一致性约束**：

| 契约 | 内容 | 由谁定义 | 由谁消费 |
| --- | --- | --- | --- |
| **H1** | `AVFrame`/`AVBufferRef` 引用计数语义：`av_frame_ref` 加引用、`move_ref` 转移、`make_writable` 触发 COW | [01](01-avutil-core.md) | 全部 |
| **H2** | 交给解码器的是 `AVPacket` + `AVCodecParameters`，时间基是 **stream 时间基** | [02](02-demux-and-io.md) | 03 |
| **H3** | 解码输出的 `frame->format`/`width`/`height` 决定下游 buffer 参数（且已 apply cropping） | [03](03-decode-pipeline.md) | 05 |
| **H4** | 交给 muxer 的 `AVPacket` 必须已 rescale 到 output stream 时间基 | [04](04-encode-pipeline.md) | 07 |
| **H5** | 滤镜链尾部用 `format`/`scale` 滤镜，而非直接调 sws | [05](05-filtergraph.md) ↔ [06](06-sws-swr.md) | — |
| **H6** | Scheduler 的队列边界即上下文所有权边界——`tq_send` 成功后发送方对象已清空 | [08](08-ffmpeg-cli-scheduler.md) | 全部 |

---

## 7. 交叉校验结论（总控实测，跨篇一致性的硬证据）

多 Agent 并行最容易出的错是「各篇各说各话」。以下 4 条是总控**独立复核**过的交叉结论：

### 7.1 `codec->time_base` 在解码侧不存在

`02` 提出、总控复核：[avcodec.h:545](../../../ffmpeg/libavcodec/avcodec.h#L545) 明写 `- decoding: unused`。
解码器实际使用 [avcodec.h:554](../../../ffmpeg/libavcodec/avcodec.h#L554) 的 `pkt_timebase`，
由 libavformat 在设 stream 时间基时同步。**这条推翻了「时间基三角包含 codec->time_base」的流传说法。**

### 7.2 `AVFMT_GLOBALHEADER` 的唯一消费者在 fftools

`07` 发现、总控复核：`AVFMT_GLOBALHEADER` 在全仓只被各 muxer **置位**，
唯一的**读取者**是 [ffmpeg_mux_init.c:1540](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1540)。
它在此被翻译成编码器侧的 `AV_CODEC_FLAG_GLOBAL_HEADER`，再由各 encoder 自行消费
（例如 [libx264.c:1451](../../../ffmpeg/libavcodec/libx264.c#L1451)）。

```
AVOutputFormat.flags & AVFMT_GLOBALHEADER    ← muxer 声明「我要全局头」
        │  fftools/ffmpeg_mux_init.c:1540（全仓唯一读取点）
        ▼
AVCodecContext.flags |= AV_CODEC_FLAG_GLOBAL_HEADER
        │  各 encoder 读取
        ▼
码流 extradata 放进容器头部，而不是每帧重复
```

这条链路解释了为什么「直接用 libavformat + libavcodec 写程序」时**必须自己搬这个标志**，
否则 mp4 会缺 `avcC`——fftools 帮你做的事，库本身不做。

### 7.3 取消的旧符号：`transcode_step` / `ff_thread_decode_frame`

| 旧符号 | 现状 | 现名 |
| --- | --- | --- |
| `transcode_step()` | **不存在**（`08` 实测 grep 零命中） | `transcode(Scheduler*)` |
| `ff_thread_decode_frame` | **不存在**（`03` 实测） | `ff_thread_receive_frame()` |

写文档或回答问题时若引用旧符号，会直接被源码打脸。FFmpeg 的 API/内部实现变动很大，
**任何二手资料都必须回到当前 `master` 核对。**

### 7.4 线程数不是固定值

`08` 实测：`ffmpeg -i in.mp4 -vf scale=640:-1 out.webm`（含音频）启动 **8 个调度线程**：
1 demux + 2 dec（音视频各一）+ **2 filter** + 2 enc + 1 mux。
「2 filter」是因为 `-vf` 只作用于视频，但音频在无 `-af` 时仍会默认建一个 `anull` 简单图
（[ffmpeg_mux_init.c:443-447](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L443-L447)），因此也有自己的线程。

> 该结论依赖 webm 默认选到 VP9/VP8 + Opus/Vorbis，且受构建配置影响——**是前提假设下的结论，不是常量**。

---

## 8. 术语表

| 术语 | 含义 | 详见 |
| --- | --- | --- |
| **时间基** `AVRational` | 分数 `1/den`，时间戳以它为单位的整数 | [02](02-demux-and-io.md) |
| **stream 时间基** | `AVStream.time_base`，demuxer/muxer 交换时间戳的单位 | 02 / 07 |
| **`AV_TIME_BASE`** | 1000000，即微秒；`AV_TIME_BASE_Q` = 1/1000000 | 02 |
| **引用计数** | `AVBuffer.refcount`，归零时调 `free` 回调释放 | [01](01-avutil-core.md) |
| **COW** | `av_frame_make_writable` 在引用数 >1 时复制 | 01 |
| **冲刷 / drain** | 送 NULL 让编码器/解码器吐出内部缓冲的剩余帧 | 03 / 04 |
| **`EAGAIN`** | 非错误：表示「当前方向暂时不能推进」，须换方向重试 | 03 / 04 |
| **全局头** | extradata 写在容器头部而非每帧重复 | 07 / 本文章 7.2 |
| **交织 interleave** | 多流按 dts 排序写出，保证播放器顺序读取 | 07 |
| **硬件帧** | `AV_PIX_FMT_VAAPI` 等，`data[]` 是不透明句柄，不可 CPU 解引用 | [09](09-hwaccel.md) |
| **零拷贝** | 帧全程留在显存/设备侧，用硬件滤镜代替 CPU 滤镜 | 09 |

---

## 9. 如何验证本套文档

所有 10 篇的源码锚点由机械脚本校验，规则见 [prompt.md](../../prompt.md) 第 3 条：

```bash
cd /home/edwin/SourceCode/source_learn/ffmpeg
python3 plan/verify_anchors.py
```

校验四项：**目标文件存在**、**行号在文件行数内**、**行段起止有序**、
**显示文字的行号与链接 `#L` 一致**（防止只改一边）。

---

## 10. 本轮未覆盖的范围（如实声明）

| 未覆盖 | 原因 |
| --- | --- |
| `libavdevice` | 平台相关采集封装（Linux 下仅 20 余文件），不在主转换链路 |
| `ffplay` | SDL 播放器 demo，自带 read/video/audio 三线程，不用 Scheduler |
| 具体 codec 算法（H.264 语法、AAC 量化等） | 30 万行同构代码，文档价值在框架而非逐个算法 |
| 各 `hwcontext_*` 后端逐一展开 | 只以 VAAPI 为代表，其余 15 个后端结构同构 |
| 网络协议细节（RTMP/SRT/RTP） | 属 `libavformat` 的协议层，02 只讲抽象 |

这些若后续需要，可按 `plan/prompts/agents.md` 的模板继续追加 11、12 篇。
