# FFmpeg 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/ffmpeg`（FFmpeg **9.1.git** / commit `f77f966ed0`，`master` 分支）
> 的**核心链路**用多 Agent 并行拆解成 10 份互相衔接的流程文档，外加 1 份总览。
> 规则来源：`~/SourceCode/source_learn/prompt.md`（用户点名的 `rules.md` 在磁盘上不存在，见附录 A）。

---

## 一、先给硬数据（总控实测，非估计）

| 指标 | 数值 | 命令 |
| --- | --- | --- |
| 仓库 | FFmpeg 9.1.git，`master` @ `f77f966ed0` | `cat RELEASE` / `git log -1` |
| 顶层 C/H 总规模 | 约 **180 万行** | `find . -name '*.[ch]' -exec cat {} + \| wc -l` |

分模块（`*.c` + `*.h` 行数，这是切分粒度的唯一依据）：

| 模块 | 文件数 | 行数 | 占比 | 性质 |
| --- | ---: | ---: | ---: | --- |
| `libavcodec` | 2426 | **1,023,126** | ~57% | 编解码器 + 框架（含 300+ 具体 codec） |
| `libavformat` | 751 | 289,187 | ~16% | 容器格式 + I/O + 协议 |
| `libavfilter` | 717 | 288,245 | ~16% | 滤镜框架 + 200+ 滤镜 |
| `libavutil` | 423 | 111,160 | ~6% | 基础库：内存/像素/线程/硬件 |
| `libswscale` | 121 | 64,317 | ~4% | 图像缩放与像素格式转换 |
| `libavdevice` | 67 | 17,289 | ~1% | 采集设备 |
| `fftools` | 50 | 42,986 | ~2% | 命令行前端（ffmpeg/ffprobe/ffplay） |
| `libswresample` | 37 | 6,882 | <1% | 音频重采样 |

**关键观察：`libavcodec` 单独占一半以上，但它 99% 是「每个 codec 一个文件」的同构重复。**
真正需要读懂的是**框架层**：`decode.c`(2589) / `encode.c`(1134) / `avcodec.c`(887) / `packet.c`(701) / `bsf.c`。
所以切分**绝不能按目录**——按目录切，`libavcodec` 一个 Agent 必然写成流水账。

---

## 二、切分原则

1. **一个 Agent = 一条能独立画成时序图的链路**。
   FFmpeg 的主干是一条清晰的水流：`输入协议 → 解复用 → (解码) → (滤镜) → (编码) → 复用 → 输出协议`。
   每一段都是一个天然的、可验证的边界。
2. **框架 vs 实现要切开**。`libavcodec` 里「框架怎么调度 codec」和「H.264 怎么解」是两件事，
   前者是文档价值所在，后者是 30 万行同构代码。文档只写框架，具体 codec 只举 1~2 个样例点到为止。
3. **命令行的线程模型必须单独成篇**。FFmpeg 5.1 之后 `fftools` 被重写成基于
   `ffmpeg_sched.c` 的**多线程调度器**（2869 行），demux/dec/filter/enc/mux 各跑在自己的线程里。
   这是理解 `ffmpeg.c` 的钥匙，也是读源码时最容易误判的地方（`ffmpeg.c` 里已经没有 `transcode_step()` 了）。
4. **`libavutil` 必须最先讲**。`AVFrame`/`AVBufferRef`/`AVPacket` 的引用计数与所有权规则
   贯穿所有模块，不讲清楚，后面每篇都要重复解释。
5. **硬件加速单列**。`hwcontext` + `hwaccel` 横跨 decode/encode/filter/scale 四个库，
   切给任何单个模块都会丢信息。

---

## 三、Agent 编制：1 总控 + 10 流程 Agent

| # | Agent 代号 | 负责链路 | 主文档 | 主要源码 |
| --- | --- | --- | --- | --- |
| — | `lead`（总控） | 切分、契约、交叉校验、合并 | `docs/00-overview.md` + `docs/INDEX.md` | 全仓 |
| 01 | `util` | 基础对象与内存模型 | `01-avutil-core.md` | `libavutil/{frame,buffer,packet,pixfmt,channel_layout,thread}.*` |
| 02 | `format-demux` | 输入：协议 → 解复用 → AVPacket | `02-demux-and-io.md` | `libavformat/{demux,aviobuf,utils,options}.c`、`*proto*` |
| 03 | `codec-decode` | 解码链路 | `03-decode-pipeline.md` | `libavcodec/{decode,avcodec,parser,packet}.c` + 1 个样例 codec |
| 04 | `codec-encode` | 编码链路 | `04-encode-pipeline.md` | `libavcodec/{encode,avcodec}.c` + 1 个样例 encoder |
| 05 | `filter` | 滤镜图 | `05-filtergraph.md` | `libavfilter/{avfilter,avfiltergraph,graphparser,buffersrc,buffersink}.c` |
| 06 | `swscale-swr` | 像素/采样率转换 | `06-sws-swr.md` | `libswscale/{swscale,utils}.c`、`libswresample/swresample.c` |
| 07 | `format-mux` | 输出：复用 → 协议 | `07-mux-and-output.md` | `libavformat/{mux,format,options,aviobuf}.c` |
| 08 | `fftools` | 命令行与多线程调度 | `08-ffmpeg-cli-scheduler.md` | `fftools/{ffmpeg,ffmpeg_sched,ffmpeg_demux,ffmpeg_dec,ffmpeg_enc,ffmpeg_filter,ffmpeg_mux,ffmpeg_opt}.c` |
| 09 | `hwaccel` | 硬件加速 | `09-hwaccel.md` | `libavutil/hwcontext*.c`、`libavcodec/hwaccel*`、`libavfilter/hwupload` |
| 10 | `build-test` | 构建/配置/测试/ABI | `10-build-and-tests.md` | `configure`、`ffbuild/`、`tests/`、`doc/`、`libav*/version*` |

**为什么是 10 个而不是 8 或 15：**

- 不能再少：02/03/04/05/07 正好是流水线的 5 个物理阶段，少任何一个都会漏掉一段可画的时序图；
  01 是所有阶段共同的前置；08 是唯一讲清「谁在哪个线程」的地方；09/10 是横切关注点。
- 不建议再多：06（sws/swr）合计 7 万行但逻辑高度线性，拆两篇会互相抄；
  09 的独立性来自「横跨四个库」，再拆就碎了。
- **`libavdevice` 和 `ffplay` 不进本轮**：前者是平台相关的采集封装（Linux 下就 20 来个文件），
  后者是 SDL 播放器 demo，都不在主转换链路上。在 `00-overview.md` 里各写一段说明其定位即可。

---

## 四、流水线契约（Agent 之间对齐用）

本仓库是一条单向数据流。**每篇文档必须显式声明它吃进什么、吐出什么**，
并在「handoff」小节里指出下游该从哪个符号接手。契约如下：

```
                    ┌──────────────── fftools 多线程调度器 (Agent 08) ───────────────┐
                    │   demux线程 → dec线程 → filter线程 → enc线程 → mux线程        │
                    └───────────────────────────────────────────────────────────────┘
 AVIOContext ──► AVFormatContext ──► AVPacket ──► AVCodecContext ──► AVFrame ──► ...
   (02)              (02)              (02)          (03 解码)         (01)

 ... AVFrame ──► AVFilterGraph ──► AVFrame ──► sws/swr ──► AVFrame
       (01)          (05)              (01)       (06)         (01)

 ... AVFrame ──► AVCodecContext ──► AVPacket ──► AVFormatContext ──► AVIOContext
       (01)         (04 编码)           (01)          (07)              (07)
```

| handoff | 上游交付 | 下游接手 | 必须讲清的符号 |
| --- | --- | --- | --- |
| H1 | 01 → 全员 | 02/03/04/05/06/07 | `AVFrame`/`AVBufferRef` 引用计数语义、`av_frame_ref` vs `av_frame_move_ref` |
| H2 | 02 → 03 | 03 | `av_read_frame` 产出的 `AVPacket` 生命周期、时间基 `pkt->pts/dts` 是谁的时间基 |
| H3 | 03 → 05 | 05 | 解码输出的 `AVFrame->format`/`width/height`/`sample_rate` 如何映射到 buffer 参数 |
| H4 | 04 → 07 | 07 | `AVPacket` 交给 muxer 前是否需要 `av_packet_rescale_ts` |
| H5 | 05 ↔ 06 | 06/05 | 滤镜链尾部为何要 `format`/`scale` 滤镜而不是直接调 sws |
| H6 | 08 → 全员 | 全体 | 每个线程读的是哪份上下文拷贝；`Scheduler` 的 queue 边界即所有权边界 |

---

## 五、文档规范（强制）

1. **锚点格式**：所有源码位置写成
   `[文件名:行号](../../../ffmpeg/相对路径#L行号)`，行段用 `#L32-L45`。
   - 路径**相对当前 Markdown 文档**（文档在 `source_learn/ffmpeg/docs/`，源码在 `source_learn/ffmpeg` 同级的 `ffmpeg/`，
     故前缀固定为 `../../../ffmpeg/`）。
   - 显示文字保留 `文件名:行号`，便于肉眼阅读与机械校验。
2. **front-matter** 必需字段：`doc_id` / `title` / `owner` / `status` / `confidence` / `generated_at`。
3. **每篇必含**：① 一句话定位；② 时序图（mermaid）；③ 关键数据结构；④ 逐步走查（带锚点）；
   ⑤ handoff 小节；⑥ 读源码时的坑（至少 3 条）。
4. **禁止编造**：行号必须来自实际 `grep -n` / `read`。查不到的写「未确认」，不要猜。

---

## 六、执行批次与验证

| 批次 | Agent | 并行度 | 说明 |
| --- | --- | --- | --- |
| B1 | 01 | 1 | 先出 01，因为它是其余 9 篇的共同前置 |
| B2 | 02, 03, 04, 05, 07 | 5 | 主干五段，契约已由 01 固定 |
| B3 | 06, 08, 09, 10 | 4 | 横切与工具链 |
| B4 | 总控 | 1 | 写 00-overview + INDEX，机械校验全部锚点 |

**机械校验**（`plan/verify_anchors.py`，非 LLM）：逐条解析文档里的链接，
断言目标文件存在、行号 ≤ 文件行数、行段有序。任何一条失败即视为该文档未完成。

---

## 七、执行结果（已回填）

**全部完成。** 11 篇，共 4301 行，**1669 个锚点，0 失败**。

| 批次 | Agent | 状态 | 行数 | 锚点 |
| --- | --- | --- | ---: | ---: |
| B1 | util | ✅ | 272 | 175 |
| B2 | format-demux | ✅ | 378 | 229 |
| B2 | codec-decode | ✅ | 280 | 190 |
| B2 | codec-encode | ✅ | 441 | 163 |
| B2 | filter | ✅ | 448 | 94 |
| B2 | format-mux | ✅ | 446 | 169 |
| B3 | swscale-swr | ✅ | 450 | 178 |
| B3 | fftools | ✅ | 395 | 144 |
| B3 | hwaccel | ✅ | 450 | 187 |
| B3 | build-test | ✅ | 451 | 126 |
| B4 | lead（总控） | ✅ | 290 | 12 |

> 执行中实际踩到的**并发上限是 8 个活跃子 Agent**（含总控自身），所以 10 个流程 Agent
> 无法一次全放，改为「B1 完成 → 放 B2 五个 → 有完成者即补 B3」的滚动放行。

### 执行中纠正的 4 处（总控下发的假设本身有误）

多 Agent 的价值不只是「并行写」，还在于**交叉纠错**。本轮有 4 处是子 Agent 推翻总控预设：

| 预设 | 实际 | 谁纠正 |
| --- | --- | --- |
| 解码侧存在 `codec->time_base` 有效 | **不存在**，是 `pkt_timebase` | format-demux |
| `ff_thread_decode_frame` 是分派点 | 已改名 `ff_thread_receive_frame` | codec-decode |
| `SWS_MAX_SLICES` 限制切片并行 | **全仓零命中**；`threads` 默认 1 | swscale-swr |
| VAAPI 硬解用常数池 | VA-API 1.0 下 `initial_pool_size=0`，动态池 | hwaccel |

### 总控独立复核的 3 处跨篇结论

1. `AVFMT_GLOBALHEADER` 的读取点全仓唯一（`ffmpeg_mux_init.c:1540`）——已实测确认。
2. `sink_links` 确为大顶堆而 `request_oldest` 取 `[0]`——已读 `heap_bubble_up/down` 确认。
3. `#if CONFIG_` 计数文档原写 1685，总控实测为 **1906**（`--include=*.c --include=*.h` 递归全仓），
   已把该数字改成可复现的准确值并附上命令。

### 仍未确认的项（如实保留）

各篇的「未确认」小节共记录了约 12 项，集中在：LCEVC 行为、`AVPacket.time_base` 未来是否由编码器统一填、
`duration_probesize` 换算、Vulkan/SPIRV pass 切分、`--help` 与真实选项的差集等。
这些均已在对应文档中标注，未编造结论。

---

## 附录 A：关于用户点名的 `rules.md`

用户以 `@/home/edwin/SourceCode/rules.md` 指定规则文件，但该路径**在磁盘上不存在**
（`find /home/edwin -maxdepth 5 -iname 'rules.md'` 无结果）。

实际生效的规则在 [`prompt.md`](../../prompt.md)，内容为：

1. 源码探索文档放 `source_learn/<仓库名>/`，至少含 `plan/`（计划与子 Agent 提示词）与 `docs/`（结果）；
2. 对某源码目录的提问，文档也放对应仓库的 `docs/`；
3. Markdown 中源码位置统一写 `[文件名:行号](相对路径#L行号)` 以便 VSCode 跳转。

本计划完全按这份规则执行。若用户本意是另一份 `rules.md`，需补上文件或其内容。

## 附录 B：与既有仓库文档的一致性

`source_learn/` 下已有 7 个仓库（AOSP/claude-code-main/deepseek-harness/flutter/flutter_ohos/v8/vue），
统一采用 `plan/plan.md` + `docs/NN-*.md` + `docs/INDEX.md` 结构，本计划沿用同一结构，
锚点写法与 [`ANCHOR-LINKS.md`](../../ANCHOR-LINKS.md) 记录的一致。
