---
doc_id: 03-decode-pipeline
title: libavcodec 解码框架：open2 → send/receive 状态机、内部缓冲、帧线程与 BSF
owner: codec-decode
status: done
confidence: high
generated_at: 2026-12-14
---

# libavcodec 解码框架

## 1. 一句话定位

讲清 **`libavcodec` 的通用解码管道**（框架层），不碰任何 codec 的算法：`AVCodec` 描述符 → `avcodec_alloc_context3` → `avcodec_open2`，然后 `avcodec_send_packet` / `avcodec_receive_frame` 这对状态机如何驱动 `buffer_pkt` / `buffer_frame` / `in_pkt` 三个缓冲，`decode_simple_internal` 如何把一个 packet 拆成 0~N 个 frame，帧线程与 slice 线程如何分派，以及 `AVCodecParser` 与 BSF 各自站在管道的哪一格。

**不讲**：H.264 等具体语法与 `decode_nal_units` 内部、hwaccel 后端实现、AVFrame/AVPacket 引用计数语义（见 01 篇）、滤镜协商（见下游篇）。本文产物是 **H3 契约**：解码器交给下游的 AVFrame，其 `format`/宽高决定滤镜的 buffer 参数。

---

## 2. 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant U as 调用方
    participant API as send_packet / receive_frame
    participant DC as decode.c 内部
    participant BSF as codec->bsfs 链
    participant CD as FFCodec.cb.decode
    participant FT as 帧线程 worker

    U->>API: avcodec_send_packet(avpkt)
    API->>API: buffer_pkt 非空 → EAGAIN；否则 av_packet_ref
    API->>DC: decode_receive_frame_internal(buffer_frame)
    DC->>FT: FF_THREAD_FRAME ? 分派 worker
    FT->>DC: worker: ff_decode_receive_frame_internal
    DC->>BSF: ff_decode_get_packet → av_bsf_receive_packet
    DC->>CD: cb.decode(avctx, frame, &got_frame, in_pkt)
    CD-->>DC: consumed / got_frame
    DC-->>API: 0 / EAGAIN / EOF
    API-->>U: 0（可能已顺手解出一帧）
    U->>API: avcodec_receive_frame(frame)
    API->>DC: ff_decode_receive_frame
    DC-->>U: 0 + AVFrame（buffer_frame 优先）
    U->>API: send_packet(NULL) 进入 draining
    U->>API: receive_frame 循环至 AVERROR_EOF
```

关键点：**`send_packet` 不是纯入队**，它在 [decode.c:784-788](../../../ffmpeg/libavcodec/decode.c#L784-L788) 会顺手跑一次内部解码；而 `receive_frame` 优先吐出 [decode.c:852-858](../../../ffmpeg/libavcodec/decode.c#L852-L858) 里已解好的 `buffer_frame`。

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVCodec` / `FFCodec` | [codec_internal.h:131-325](../../../ffmpeg/libavcodec/codec_internal.h#L131-L325) | **只读单例描述符**。`AVCodec` 是公开壳，`FFCodec` 在其头部再挂 `cb_type`、`cb` 联合体、`caps_internal`、`update_thread_context`、`bsfs` |
| `AVCodecContext` | [options.c:90-147](../../../ffmpeg/libavcodec/options.c#L90-L147)（初始化） | 每实例可变状态；`internal != NULL` 即「已打开」 |
| `AVCodecInternal` | [internal.h:49-157](../../../ffmpeg/libavcodec/internal.h#L49-L157) | 框架私有区：`in_pkt`、`last_pkt_props`、`bsf`、`buffer_pkt`、`buffer_frame`、`draining`/`draining_done`、`thread_ctx` |
| `DecodeContext` | [decode.c:63-111](../../../ffmpeg/libavcodec/decode.c#L63-L111) | 在 `AVCodecInternal` **前面**套一层（首成员即 `avci`），放 `draining_started`、`nb_draining_errors`、PTS 纠错、`side_data_pref_mask` |
| `FrameDecodeData` | [decode.h:33-56](../../../ffmpeg/libavcodec/decode.h#L33-L56) | 挂 `AVFrame.private_ref`，携带 `post_process` / `hwaccel_priv_post_process` |
| `PerThreadContext` | [pthread_frame.c:78-115](../../../ffmpeg/libavcodec/pthread_frame.c#L78-L115) | 帧线程 worker：自己的 `AVCodecContext`、输入 `avpkt`、输出队列 `df`、`result` |
| `FrameThreadContext` | [pthread_frame.c:120-152](../../../ffmpeg/libavcodec/pthread_frame.c#L120-L152) | 全局调度：`threads[]`、`next_decoding`/`next_finished` 双指针、`next_pkt`、`stash_hwaccel*` |
| `DecodedFrames` | [pthread_frame.c:65-69](../../../ffmpeg/libavcodec/pthread_frame.c#L65-L69) | worker 一次迭代可能产出的**多帧**暂存队列（`f[]` + `nb_f`） |
| `AVCodecParserContext` | [parser.c:35-87](../../../ffmpeg/libavcodec/parser.c#L35-L87)（创建） | 字节流拼帧状态机；**不在解码管道里**，由 libavformat 驱动 |
| `AVBSFContext` | [bsf.c:99-145](../../../ffmpeg/libavcodec/bsf.c#L99-L145)（分配） | BSF 实例；解码器自带链由 `AVCodecInternal.bsf` 持有 |

---

## 4. 逐步走查

### 步骤 1 — 找描述符 → `avcodec_alloc_context3`

`avcodec_find_decoder()` 遍历 `codec_list` 后按 `ff_codec_is_decoder` 过滤（[allcodecs.c:999-1002](../../../ffmpeg/libavcodec/allcodecs.c#L999-L1002)）。返回的 `const AVCodec *` 是**全局单例，绝不能改写**；可变状态都在 `AVCodecContext`，框架内部一律 `ffcodec(codec)` 强转成 `FFCodec*`（[codec_internal.h:327](../../../ffmpeg/libavcodec/codec_internal.h#L327)）。

`avcodec_alloc_context3`（[options.c:149-166](../../../ffmpeg/libavcodec/options.c#L149-L166)）实际分配 `FFCodecContext` 并返回首成员 `pub`，再交给 `init_context_defaults`（[options.c:90-147](../../../ffmpeg/libavcodec/options.c#L90-L147)）：清零点、按 `codec->type` 灌 `AV_OPT_FLAG_*_PARAM` 默认值、把 `get_buffer2`/`get_format`/`execute`/`execute2` 指到默认实现、分配并默认化 `priv_data`。此时 `avctx->internal == NULL`，所以 `avcodec_is_open()` 返回 0（[avcodec.c:700-703](../../../ffmpeg/libavcodec/avcodec.c#L700-L703)）——**alloc 完还没打开**。

### 步骤 2 — `avcodec_open2`：校验 → 内部区 → preinit → 线程 → codec init

[avcodec.c:142](../../../ffmpeg/libavcodec/avcodec.c#L142)，按序：

1. **幂等早退**：已开返回 0（[avcodec.c:149-150](../../../ffmpeg/libavcodec/avcodec.c#L149-L150)）。
2. **codec 决议与校验**（[avcodec.c:152-173](../../../ffmpeg/libavcodec/avcodec.c#L152-L173)）：两个来源都空、都给了但不是同一指针、或 `codec_type`/`codec_id` 冲突 → 均 `EINVAL`。
3. **分配内部区**（[avcodec.c:192-199](../../../ffmpeg/libavcodec/avcodec.c#L192-L199)）：解码器走 `ff_decode_internal_alloc()` = `av_mallocz(sizeof(DecodeContext))`（[decode.c:2458-2461](../../../ffmpeg/libavcodec/decode.c#L2458-L2461)）。**`avctx->internal` 被赋值这一刻 `avcodec_is_open()` 就变真了**，即使后续失败。
4. **两个外壳缓冲**（[avcodec.c:201-206](../../../ffmpeg/libavcodec/avcodec.c#L201-L206)）：`buffer_frame`、`buffer_pkt`——send/receive 的「一个槽」。
5. priv_data/options（[avcodec.c:208-226](../../../ffmpeg/libavcodec/avcodec.c#L208-L226)），尺寸/SAR/采样率校验（[avcodec.c:228-289](../../../ffmpeg/libavcodec/avcodec.c#L228-L289)）。
6. **`ff_decode_preinit`**（[avcodec.c:316-321](../../../ffmpeg/libavcodec/avcodec.c#L316-L321) → [decode.c:2088-2228](../../../ffmpeg/libavcodec/decode.c#L2088-L2228)）：置 `intra_only_flag`（[decode.c:2095-2099](../../../ffmpeg/libavcodec/decode.c#L2095-L2099)）、分配 `in_pkt`/`last_pkt_props`（[decode.c:2196-2199](../../../ffmpeg/libavcodec/decode.c#L2196-L2199)）、**并在此建解码器内建 BSF 链**（[decode.c:2211](../../../ffmpeg/libavcodec/decode.c#L2211)）。
7. **线程初始化**（[avcodec.c:323-331](../../../ffmpeg/libavcodec/avcodec.c#L323-L331)）→ `ff_thread_init()`（[pthread.c:72-82](../../../ffmpeg/libavcodec/pthread.c#L72-L82)），先 `validate_thread_parameters()` 定 `active_thread_type`，再分派 slice/frame 初始化。
8. **codec 的 `init`**（[avcodec.c:335-347](../../../ffmpeg/libavcodec/avcodec.c#L335-L347)）：**只在不用帧线程时在此调**，帧线程下由每个 worker context 各调（[pthread_frame.c:892-899](../../../ffmpeg/libavcodec/pthread_frame.c#L892-L899)）。
9. 后置校验（[avcodec.c:351-375](../../../ffmpeg/libavcodec/avcodec.c#L351-L375)）：补 `bit_rate`、`avci->skip_samples = avctx->delay`、校验 `ch_layout`。

失败统一走 `free_and_end:` → `ff_codec_close()`（[avcodec.c:382-385](../../../ffmpeg/libavcodec/avcodec.c#L382-L385)）。

### 步骤 3 — `avcodec_send_packet`：入队 + 顺手解码

[decode.c:760-791](../../../ffmpeg/libavcodec/decode.c#L760-L791)：

```c
if (dc->draining_started) return AVERROR_EOF;               // 769
if (avpkt && !avpkt->size && avpkt->data) return EINVAL;     // 772
if (avpkt && (avpkt->data || avpkt->side_data_elems)) {
    if (!AVPACKET_IS_EMPTY(avci->buffer_pkt)) return EAGAIN;  // 776-777
    ret = av_packet_ref(avci->buffer_pkt, avpkt);             // 778
} else dc->draining_started = 1;                              // 781-782
if (!avci->buffer_frame->buf[0] && !dc->draining_started)     // 784
    ret = decode_receive_frame_internal(avctx, avci->buffer_frame, 0);
```

传 `NULL`（或 data/side_data 都空）→ **只置 `draining_started`**；正常包 → `av_packet_ref` 一份到 `buffer_pkt`（**ref 不是 move**，调用方仍拥有）；`buffer_pkt` 已有货 → `EAGAIN`（第 5 节）。随后顺手解码一次放进 `buffer_frame`，`EAGAIN`/`EOF` 被吞掉，故**正常路径 send 只返回 0**。

### 步骤 4 — `receive_frame`：分派 → 校验 → 裁剪

公开入口 [avcodec.c:718-721](../../../ffmpeg/libavcodec/avcodec.c#L718-L721) 只是 `avcodec_receive_frame_flags(avctx, frame, 0)`，后者先 `av_frame_unref(frame)`（[avcodec.c:708](../../../ffmpeg/libavcodec/avcodec.c#L708)）再进 `ff_decode_receive_frame`（[decode.c:847-876](../../../ffmpeg/libavcodec/decode.c#L847-L876)）：`buffer_frame` 有帧就 `av_frame_move_ref` 零开销取走（[decode.c:852-858](../../../ffmpeg/libavcodec/decode.c#L852-L858)），否则调 `decode_receive_frame_internal`——**这里就是线程分派点**（[decode.c:691-758](../../../ffmpeg/libavcodec/decode.c#L691-L758)）：`FF_THREAD_FRAME` 走 `ff_thread_receive_frame`（[decode.c:698-699](../../../ffmpeg/libavcodec/decode.c#L698-L699)），否则走 `ff_decode_receive_frame_internal`（[decode.c:700-701](../../../ffmpeg/libavcodec/decode.c#L700-L701)），slice 线程与无线程共用这条同步路径。

回到主线程后统一补：视频宽高兜底（[decode.c:711-716](../../../ffmpeg/libavcodec/decode.c#L711-L716)）、`fill_frame_props`（[decode.c:718](../../../ffmpeg/libavcodec/decode.c#L718)）、`best_effort_timestamp = guess_correct_pts(...)`（[decode.c:724-726](../../../ffmpeg/libavcodec/decode.c#L724-L726)）、`FrameDecodeData` 的两个 post-process 回调（[decode.c:733-751](../../../ffmpeg/libavcodec/decode.c#L733-L751)），最后 `av_refstruct_unref(&frame->private_ref)`（[decode.c:755](../../../ffmpeg/libavcodec/decode.c#L755)）——**`private_ref` 不跟着帧交给调用方**。再往上，`frame_validate`（[decode.c:821-845](../../../ffmpeg/libavcodec/decode.c#L821-L845)）做**交出前最后一道闸**：`buf[0]` 空、`format < 0`、视频宽高 ≤ 0、音频 `ch_layout` 非法或 `sample_rate ≤ 0` 一律 `AVERROR_BUG` + `unref`；视频再过 `apply_cropping`（[decode.c:864-865](../../../ffmpeg/libavcodec/decode.c#L864-L865)），最后 `avctx->frame_num++`。**校验与裁剪都不在帧线程 worker 里**（见坑 3）。

### 步骤 5 — 回调类型分派：`decode` vs `receive_frame`

[decode.c:655-689](../../../ffmpeg/libavcodec/decode.c#L655-L689)：`cb_type == FF_CODEC_CB_TYPE_RECEIVE_FRAME` 时（[decode.c:664-681](../../../ffmpeg/libavcodec/decode.c#L664-L681)）直接 `codec->cb.receive_frame(avctx, frame)`，把「要不要更多输入」交给 codec，返回 `EAGAIN` 或帧带 `AV_FRAME_FLAG_DISCARD` 就 `unref` 重试；否则走**简单 API 包装** `decode_simple_receive_frame`（[decode.c:636-653](../../../ffmpeg/libavcodec/decode.c#L636-L653)）。`cb_type` 由 `FF_CODEC_DECODE_CB()` / `FF_CODEC_RECEIVE_FRAME_CB()` 宏写死（[codec_internal.h:384-395](../../../ffmpeg/libavcodec/codec_internal.h#L384-L395)），枚举在 [codec_internal.h:110-129](../../../ffmpeg/libavcodec/codec_internal.h#L110-L129)。

### 步骤 6 — `decode_simple_internal`：一个 packet → 0..N 个 frame

[decode.c:437-549](../../../ffmpeg/libavcodec/decode.c#L437-L549)。函数头注释就是答案（[decode.c:431-436](../../../ffmpeg/libavcodec/decode.c#L431-L436)）：「某些解码器会吃下部分 packet 却不产输出，所以必须在循环里调用直到返回 EAGAIN」。

```c
if (!pkt->data && !avci->draining)                  // 446
    ret = ff_decode_get_packet(avctx, pkt);         // 448
if (avci->draining_done) return AVERROR_EOF;        // 455-456
if (!pkt->data && !(codec->capabilities & AV_CODEC_CAP_DELAY))
    return AVERROR_EOF;                             // 458-460
consumed = codec->cb.decode(avctx, frame, &got_frame, pkt);  // 466
```

- **没有 `AV_CODEC_CAP_DELAY` 的解码器永远收不到空包**（[codec.h:56-79](../../../ffmpeg/libavcodec/codec.h#L56-L79) 的官方说明）。
- `got_frame == 0` 时视频分支先置 `EAGAIN`（[decode.c:472-475](../../../ffmpeg/libavcodec/decode.c#L472-L475)），几十行后又改回 0（[decode.c:510-511](../../../ffmpeg/libavcodec/decode.c#L510-L511)）——所以它的 `EAGAIN` **从不冒泡给调用方**，真正决定报不报 `EAGAIN` 的是外层 `while (!frame->buf[0])` 循环（[decode.c:641-650](../../../ffmpeg/libavcodec/decode.c#L641-L650)）。
- **包是原地缩减的**（[decode.c:532-546](../../../ffmpeg/libavcodec/decode.c#L532-L546)）：`consumed >= pkt->size` 才 `av_packet_unref`；否则 `data += consumed; size -= consumed;` 并抹掉 `pts`/`dts`。这就是「一个 packet 出多帧」的机制。
- draining 期间连续出错上限 `20 + thread_count`，超了强制 `draining_done = 1` 并返回 `AVERROR_BUG`（[decode.c:513-530](../../../ffmpeg/libavcodec/decode.c#L513-L530)）。

### 步骤 7 — 取包：BSF 在框架内部，不在调用方

`ff_decode_get_packet`（[decode.c:255-285](../../../ffmpeg/libavcodec/decode.c#L255-L285)）先看 `is_frame_mt` 转 `ff_thread_get_packet`（[decode.c:267-268](../../../ffmpeg/libavcodec/decode.c#L267-L268)），否则循环：`decode_get_packet` 返回 `EAGAIN` 且 `buffer_pkt` 有货（或已 `draining_started`）时 `av_bsf_send_packet(avci->bsf, avci->buffer_pkt)`（[decode.c:274](../../../ffmpeg/libavcodec/decode.c#L274)）；拿到 `EOF` 置 `avci->draining = 1`（[decode.c:281-282](../../../ffmpeg/libavcodec/decode.c#L281-L282)）。`decode_get_packet`（[decode.c:230-253](../../../ffmpeg/libavcodec/decode.c#L230-L253)）从 `av_bsf_receive_packet` 拿包，再 `extract_packet_props` 把时间戳/side data 抄进 `last_pkt_props`、`apply_param_change` 处理 `AV_PKT_DATA_PARAM_CHANGE`（改 `sample_rate` / 宽高，[decode.c:118-177](../../../ffmpeg/libavcodec/decode.c#L118-L177)）。

**解码器自带 BSF 链**在 `decode_bsfs_init`（[decode.c:190-223](../../../ffmpeg/libavcodec/decode.c#L190-L223)）用 `av_bsf_list_parse_str(codec->bsfs, &avci->bsf)` 建立，并把 `time_base_in` 硬设为 `{1, 90000}`（[decode.c:207-210](../../../ffmpeg/libavcodec/decode.c#L207-L210)，注释自承是编的）。字段见 [codec_internal.h:276-280](../../../ffmpeg/libavcodec/codec_internal.h#L276-L280)。实例：`vp9` → `"vp9_superframe_split"`（[vp9.c:1976](../../../ffmpeg/libavcodec/vp9.c#L1976)）、`mjpegb` → `"media100_to_mjpegb"`（[mjpegbdec.c:179](../../../ffmpeg/libavcodec/mjpegbdec.c#L179)）、`libopenh264` → `"h264_mp4toannexb"`（[libopenh264dec.c:189](../../../ffmpeg/libavcodec/libopenh264dec.c#L189)）。

### 步骤 8 — 帧线程与 slice 线程

`validate_thread_parameters`（[pthread.c:49-70](../../../ffmpeg/libavcodec/pthread.c#L49-L70)）优先级 **帧线程 > slice 线程 > 关掉**；帧线程有三个否决条件：不支持 `AV_CODEC_CAP_FRAME_THREADS`、`AV_CODEC_FLAG_LOW_DELAY`、`AV_CODEC_FLAG2_CHUNKS`。

**帧线程**（[pthread_frame.c:929-990](../../../ffmpeg/libavcodec/pthread_frame.c#L929-L990)）为每个 worker 复制一个 `AVCodecContext`（`is_frame_mt = 1`，非首线程再置 `is_copy = 1`，[pthread_frame.c:880-882](../../../ffmpeg/libavcodec/pthread_frame.c#L880-L882)），**在 worker context 上重跑 `codec->init`**，再 `pthread_create`；视频还置 `avctx->delay = thread_count - 1`（[pthread_frame.c:967-968](../../../ffmpeg/libavcodec/pthread_frame.c#L967-L968)）——帧线程**天然引入延迟**，这就是 `low_delay` 互斥的原因。worker 主循环（[pthread_frame.c:277-295](../../../ffmpeg/libavcodec/pthread_frame.c#L277-L295)）把 `ff_decode_receive_frame_internal`（[pthread_frame.c:288](../../../ffmpeg/libavcodec/pthread_frame.c#L288)）循环到 `EAGAIN` 并转成 0（[pthread_frame.c:294](../../../ffmpeg/libavcodec/pthread_frame.c#L294)），所以**一次 submit 可能产出多帧**，`DecodedFrames` 队列正为此存在。主线程侧 `ff_thread_receive_frame`（[pthread_frame.c:560-629](../../../ffmpeg/libavcodec/pthread_frame.c#L560-L629)）拿包 → `submit_packet` 交给 `threads[next_decoding]`（[pthread_frame.c:588-589](../../../ffmpeg/libavcodec/pthread_frame.c#L588-L589)）→ 等 `threads[next_finished]` 到 `STATE_INPUT_READY`（[pthread_frame.c:598-614](../../../ffmpeg/libavcodec/pthread_frame.c#L598-L614)）→ `update_context_from_thread(avctx, p->avctx, 1)` 把 worker 的宽高、pix_fmt、`has_b_frames` 等**回灌到用户 context**，这是用户能看到分辨率变化的原因；帧与错误并存时**先吐完所有帧再吐错误**（[pthread_frame.c:616-624](../../../ffmpeg/libavcodec/pthread_frame.c#L616-L624)）。worker 取包走 `ff_thread_get_packet`（[pthread_frame.c:1114-1124](../../../ffmpeg/libavcodec/pthread_frame.c#L1114-L1124)）。

**slice 线程**（[pthread_slice.c:115-154](../../../ffmpeg/libavcodec/pthread_slice.c#L115-L154)）建一个 `AVSliceThread` 后**覆盖 `avctx->execute` / `avctx->execute2`**（[pthread_slice.c:151-152](../../../ffmpeg/libavcodec/pthread_slice.c#L151-L152)）；codec 自己在 `decode_frame` 里调 `avctx->execute(...)` 分发 slice，例如 [h264_slice.c:3004-3005](../../../ffmpeg/libavcodec/h264_slice.c#L3004-L3005)，自动线程数按高度截断 `FFMIN(nb_cpus, (height+15)/16)`（[pthread_slice.c:123-124](../../../ffmpeg/libavcodec/pthread_slice.c#L123-L124)）。**区别**：帧线程改的是「谁调 `decode_frame`、在哪个 context 上调、何时交出帧」（管道结构变化，引入 delay）；slice 线程只改「`decode_frame` 内部怎么并行」（管道不变，无 delay）。二者在 `ff_thread_init` 处互斥（[pthread.c:76-79](../../../ffmpeg/libavcodec/pthread.c#L76-L79)）。

### 步骤 9 — 具体 decoder：`h264_decode_frame` 如何被调到

描述符 [h264dec.c:1199-1251](../../../ffmpeg/libavcodec/h264dec.c#L1199-L1251) 里 `FF_CODEC_DECODE_CB(h264_decode_frame)`（[h264dec.c:1207](../../../ffmpeg/libavcodec/h264dec.c#L1207)）展开成 `.cb_type = FF_CODEC_CB_TYPE_DECODE; .cb.decode = h264_decode_frame`（[codec_internal.h:384-387](../../../ffmpeg/libavcodec/codec_internal.h#L384-L387)），所以它走**步骤 6 的简单 API 路径**，`decode_simple_internal` 在 [decode.c:466](../../../ffmpeg/libavcodec/decode.c#L466) 按 `(avctx, frame, &got_frame, pkt)` 调它。

回调契约（只看框架侧）：

- 返回值 = **从 `avpkt` 消费掉的字节数**，`return buf_size;`（[h264dec.c:1176](../../../ffmpeg/libavcodec/h264dec.c#L1176)）表示整包吃完；`got_frame` 由 codec 置位，`av_assert0(pict->buf[0] || !*got_frame)`（[h264dec.c:1172](../../../ffmpeg/libavcodec/h264dec.c#L1172)）是两侧硬约定。
- `buf_size == 0` 走到 `send_next_delayed_frame()`（[h264dec.c:1124-1126](../../../ffmpeg/libavcodec/h264dec.c#L1124-L1126)），一次调用**只吐一帧**就 `break`（[h264dec.c:1101-1102](../../../ffmpeg/libavcodec/h264dec.c#L1101-L1102)），剩下由 `decode_simple_receive_frame` 的循环再来要——这就是「一个空包刷出 N 帧」。
- 申请缓冲用 `ff_thread_get_ext_buffer`（[h264_slice.c:202](../../../ffmpeg/libavcodec/h264_slice.c#L202)）；它提供 `UPDATE_THREAD_CONTEXT(...)` / `UPDATE_THREAD_CONTEXT_FOR_USER(...)`（[h264dec.c:1247-1248](../../../ffmpeg/libavcodec/h264dec.c#L1247-L1248)），对应 `FFCodec.update_thread_context` / `update_thread_context_for_user`（[codec_internal.h:186-191](../../../ffmpeg/libavcodec/codec_internal.h#L186-L191)）。
- `h264_decode_init` 里 `if (!avctx->internal->is_copy)` 才解析 extradata（[h264dec.c:399-403](../../../ffmpeg/libavcodec/h264dec.c#L399-L403)），帧线程下 extradata **只解一次**（[internal.h:50-54](../../../ffmpeg/libavcodec/internal.h#L50-L54)）。

### 步骤 10 — 解析器（`AVCodecParser`）站在哪里

**它不在 libavcodec 的解码管道里**。我在 `libavcodec/*.c` 里搜 `av_parser_parse2` / `av_parser_init` 的调用点，除 `parser.c` 自身与 [avcodec.h:2806-2856](../../../ffmpeg/libavcodec/avcodec.h#L2806-L2856) 的文档外**没有命中**：libavcodec 只提供 `libavcodec/*_parser.c` 这套实现，驱动方是 libavformat。

`av_parser_init(codec_id)`（[parser.c:35-87](../../../ffmpeg/libavcodec/parser.c#L35-L87)）按 `parser->codec_ids[0..6]` 匹配并分配上下文；`av_parser_parse2()`（[parser.c:120-201](../../../ffmpeg/libavcodec/parser.c#L120-L201)）返回**消费的输入字节数**，`*poutbuf_size == 0` 表示还没拼出完整帧；`buf_size == 0` 是 EOF 冲刷（[parser.c:148-152](../../../ffmpeg/libavcodec/parser.c#L148-L152)），拼帧缓冲由 `ff_combine_frame()` 维护（[parser.c:213-240](../../../ffmpeg/libavcodec/parser.c#L213-L240)）。返回的 `index` **可以为负**（[parser.c:170](../../../ffmpeg/libavcodec/parser.c#L170)），末尾夹到 0（[parser.c:197-198](../../../ffmpeg/libavcodec/parser.c#L197-L198)）。

**何时用**：由 `need_parsing` 决定。裸流 demuxer 明确设 `AVSTREAM_PARSE_FULL_RAW`——音频 [rawdec.c:61](../../../ffmpeg/libavformat/rawdec.c#L61)、视频 [rawdec.c:86](../../../ffmpeg/libavformat/rawdec.c#L86)；真正建 parser 在 [demux.c:1669-1684](../../../ffmpeg/libavformat/demux.c#L1669-L1684)，其中 `AVSTREAM_PARSE_HEADERS` 会给 `PARSER_FLAG_COMPLETE_FRAMES`（[demux.c:1678-1679](../../../ffmpeg/libavformat/demux.c#L1678-L1679)）让 parser **只抓头不改切分**。`avformat_find_stream_info` 里也会预建一个（[demux.c:2887-2901](../../../ffmpeg/libavformat/demux.c#L2887-L2901)），切片点是 `parse_packet_data` → [demux.c:1310-1311](../../../ffmpeg/libavformat/demux.c#L1310-L1311)。

一句话：**parser 属 demux 侧，把字节流切成「一帧一包」；libavcodec 假定收到的 AVPacket 已是它能吃的单位**（`AV_CODEC_FLAG2_CHUNKS` 之外）。

### 步骤 11 — BSF 的两套用法

**(a) 解码器内建链**（步骤 7）：`AVCodec.bsfs` 逗号串 → `avci->bsf`，对调用方透明。

**(b) 调用方显式建图**：`av_bsf_get_by_name` → `av_bsf_alloc` → 填 `par_in`/`time_base_in` → `av_bsf_init` → 循环 `av_bsf_send_packet` / `av_bsf_receive_packet`。`av_bsf_send_packet`（[bsf.c:200-226](../../../ffmpeg/libavcodec/bsf.c#L200-L226)）在 `!pkt || AVPACKET_IS_EMPTY(pkt)` 时置 `eof` 并返回 0（[bsf.c:205-210](../../../ffmpeg/libavcodec/bsf.c#L205-L210)）、`eof` 后再送非空包返回 `EINVAL`（[bsf.c:212-215](../../../ffmpeg/libavcodec/bsf.c#L212-L215)）、内部槽已满返回 `EAGAIN`（[bsf.c:217-218](../../../ffmpeg/libavcodec/bsf.c#L217-L218)）、最后 `av_packet_make_refcounted` + `av_packet_move_ref`（[bsf.c:220-223](../../../ffmpeg/libavcodec/bsf.c#L220-L223)）。与 `avcodec_send_packet` 的三点差异：**这里是 `move` 不是 `ref`**（入参被搬空）、**EOF 后再送非空包返回 `EINVAL`**、**`EAGAIN` 条件同样是内部槽已满**。`av_bsf_receive_packet` 只是一层转发（[bsf.c:228-231](../../../ffmpeg/libavcodec/bsf.c#L228-L231)）。

| 用途 | 例子 | 位置 |
| --- | --- | --- |
| extradata 从码流里抠出来 | `extract_extradata` | [extract_extradata.c:690-698](../../../ffmpeg/libavcodec/bsf/extract_extradata.c#L690-L698) |
| AV1 多 OBU 合并成一帧 | `av1_frame_merge` | [av1_frame_merge.c:46](../../../ffmpeg/libavcodec/bsf/av1_frame_merge.c#L46)、[av1_frame_merge.c:172-180](../../../ffmpeg/libavcodec/bsf/av1_frame_merge.c#L172-L180)；调用方 [av1dec.c:64](../../../ffmpeg/libavformat/av1dec.c#L64) |
| mp4 长度前缀 → annexb | `h264_mp4toannexb` | [h264_mp4toannexb.c:471](../../../ffmpeg/libavcodec/bsf/h264_mp4toannexb.c#L471) |
| superframe 拆分 | `vp9_superframe_split` | [vp9_superframe_split.c:162](../../../ffmpeg/libavcodec/bsf/vp9_superframe_split.c#L162) |

`codec->bsfs == NULL` 时 `av_bsf_list_parse_str`（[bsf.c:524](../../../ffmpeg/libavcodec/bsf.c#L524) 起）退化成 null 过滤器（`av_bsf_get_null_filter`，[bsf.c:551-559](../../../ffmpeg/libavcodec/bsf.c#L551-L559)），所以 `avci->bsf` **永远非 NULL**，调用方不用判空。

### 步骤 12 — 冲刷与复位

`avcodec_flush_buffers`（[avcodec.c:387-417](../../../ffmpeg/libavcodec/avcodec.c#L387-L417)）：解码器路径调 `ff_decode_flush_buffers`（[decode.c:2433-2456](../../../ffmpeg/libavcodec/decode.c#L2433-L2456)，清 `last_pkt_props`/`in_pkt`/PTS 纠错/`av_bsf_flush`/`draining_started`），随后统一清 `draining`、`draining_done`、`buffer_frame`、`buffer_pkt`；帧线程还要 `ff_thread_flush()`（[pthread_frame.c:992-1019](../../../ffmpeg/libavcodec/pthread_frame.c#L992-L1019)）。

顺序上很关键：**`draining_started` 在 `ff_decode_flush_buffers` 里清，`draining`/`draining_done` 在 `avcodec_flush_buffers` 里清**，分属两层。想从 EOF 状态恢复解码，只有 `avcodec_flush_buffers()` 一条路（[avcodec.h:146-147](../../../ffmpeg/libavcodec/avcodec.h#L146-L147) 明说）。

### 步骤 13 — 为什么必须「冲刷直到 EOF」

`send_packet(NULL)` **只是把 `draining_started` 置 1**（[decode.c:781-782](../../../ffmpeg/libavcodec/decode.c#L781-L782)），它既不排空 codec，也不返回任何帧。真正的冲刷发生在 **`receive_frame` 一侧的循环**里：`decode_simple_internal` 在 `!pkt->data && !avci->draining` 时回头向 BSF 要包（[decode.c:446-451](../../../ffmpeg/libavcodec/decode.c#L446-L451)），BSF 早已 `eof` 就返回 `EOF`，于是 `ff_decode_get_packet` 把 `avci->draining` 置 1（[decode.c:281-282](../../../ffmpeg/libavcodec/decode.c#L281-L282)）；之后每轮都带着**空 packet** 调 `codec->cb.decode`，让 codec 吐出内部缓存的帧。

三个必须知道的边界：

- **没有 `AV_CODEC_CAP_DELAY` 的解码器根本不会被喂空包**（[decode.c:458-460](../../../ffmpeg/libavcodec/decode.c#L458-L460)）——对它们发 `NULL` 后 `receive_frame` 会直接给 `EOF`，中间没有帧。
- **draining 没结束前 `receive_frame` 不会返回 `EAGAIN`**（[avcodec.h:143-145](../../../ffmpeg/libavcodec/avcodec.h#L143-L145) 的契约）。所以「读到 `EAGAIN` 就停」在这里是错的判断条件：`EAGAIN` 意味着你**还没进 draining**，必须继续送包。
- 只要 `ret == AVERROR_EOF` 就会置 `draining_done`（[decode.c:685-686](../../../ffmpeg/libavcodec/decode.c#L685-L686)），此后 `decode_simple_internal` 直接早退（[decode.c:455-456](../../../ffmpeg/libavcodec/decode.c#L455-L456)）。**`EOF` 才是终止信号，且它是粘性的**——之后不 flush 就再也出不了帧。

这就是「冲刷到 `EOF`」而不是「发一个 `NULL` 就算完」的原因：延迟帧的条数由 codec 内部状态决定（B 帧重排、多 slice 聚合），框架只能一轮一轮地问，直到 codec 自己说 `EOF`。

---

## 5. 必须回答：`send_packet` 返回 `EAGAIN` 时该怎么办？

**行为**：立刻停止送包，改调 `avcodec_receive_frame()` 把输出读干（读到它返回 `EAGAIN` 为止），**然后把同一个包原封不动地重送一次**。依据 [avcodec.h:2399-2406](../../../ffmpeg/libavcodec/avcodec.h#L2399-L2406)：

> `AVERROR(EAGAIN)` input is not accepted in the current state - user must read output with `avcodec_receive_frame()` (once all output is read, the packet should be resent, **and the call will not fail with EAGAIN**).

**为什么不能直接丢包**：

1. **`EAGAIN` 的触发点是「内部槽被占」，不是「这个包有问题」**。全代码只有一处（[decode.c:776-777](../../../ffmpeg/libavcodec/decode.c#L776-L777)）：`if (!AVPACKET_IS_EMPTY(avci->buffer_pkt)) return AVERROR(EAGAIN);`。这行**根本没读 `avpkt` 的内容**。被拒的包是合法压缩数据，丢掉就是丢真实码流。
2. **上一个包还没被 BSF 取走**。`buffer_pkt` 只在 `ff_decode_get_packet` → `av_bsf_send_packet` 成功时腾空（[decode.c:274-279](../../../ffmpeg/libavcodec/decode.c#L274-L279)），而那需要解码器在 `decode_simple_internal` 里把 `in_pkt` 吃完。丢包不能加速，只会让后续 PTS 链断掉（`guess_correct_pts` 依赖连续性，[decode.c:297-306](../../../ffmpeg/libavcodec/decode.c#L297-L306)）。
3. **状态机会自相矛盾**。API 保证「一端 `EAGAIN` ⟹ 另一端不会 `EAGAIN`」（[avcodec.h:158-162](../../../ffmpeg/libavcodec/avcodec.h#L158-L162)）。丢包后送下一个，下一个大概率还是 `EAGAIN`——槽还是满的，于是变成连锁丢失。
4. **没有替代路径**。被拒的包框架不留任何引用（`av_packet_ref` 在 `EAGAIN` 分支之前就 return 了，[decode.c:775-779](../../../ffmpeg/libavcodec/decode.c#L775-L779)），**只有调用方手里还有那份数据**。

正确写法参照 CLI 标准环路（[ffmpeg_dec.c:719-765](../../../ffmpeg/fftools/ffmpeg_dec.c#L719-L765)）：它把 `EAGAIN` 视作 **bug**（[ffmpeg_dec.c:723-726](../../../ffmpeg/fftools/ffmpeg_dec.c#L723-L726)），因为它**每送一个包就把 `receive_frame` 读到 `EAGAIN`**，槽在下次送包前必然已空。按这个不变量写，`send` 的 `EAGAIN` 就永远不会出现。

---

## 6. handoff 小节

| 方向 | 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- | --- |
| H1 → H3（入） | 引用计数 `AVPacket`，`data`/`size`/`pts`/`dts`/`pos`/`flags`/side data 齐全，且 `data` 后带 `AV_INPUT_BUFFER_PADDING_SIZE` 零填充 | — | `avcodec_send_packet(avctx, const AVPacket *)`（[avcodec.h:2373-2375](../../../ffmpeg/libavcodec/avcodec.h#L2373-L2375) 的 warning） |
| H2（demux/parser）→ H3 | 已被 parser 切成「一帧一包」的 AVPacket；或 `AV_CODEC_FLAG2_CHUNKS` 下的任意切分 | — | `av_parser_parse2` 输出（[parser.c:186-196](../../../ffmpeg/libavcodec/parser.c#L186-L196)） |
| codec → 框架 | `decode()` 返回 consumed 字节数 + `got_frame` 置位 + `frame->buf[0]` 有效 | — | `FFCodec.cb.decode`（[codec_internal.h:214-215](../../../ffmpeg/libavcodec/codec_internal.h#L214-L215)） |
| 框架 → 调用方 | — | **`AVFrame`**：`format`、`width`/`height`、`sample_aspect_ratio`、`color_*`、`ch_layout`/`sample_rate`、`pts` + `best_effort_timestamp`、side data | `ff_decode_receive_frame`（[decode.c:847-876](../../../ffmpeg/libavcodec/decode.c#L847-L876)）、`fill_frame_props`（[decode.c:601-634](../../../ffmpeg/libavcodec/decode.c#L601-L634)） |
| **H3 → 滤镜（核心契约）** | — | **`frame->format` 与 `width`/`height` 就是下游 `AVFilterLink` 协商 buffer 的输入**：`avfilter_graph_config` 用它们定 `w`/`h`/`format`，滤镜链 `query_formats` 在此之后才能收敛。宽高在 `ff_get_buffer`（[decode.c:1852-1856](../../../ffmpeg/libavcodec/decode.c#L1852-L1856)）写入 frame，`apply_cropping`（[decode.c:793-818](../../../ffmpeg/libavcodec/decode.c#L793-L818)）**可能再次缩小**可见区域 → 下游必须用 crop 后的宽高 | `AVFrame.format` / `.width` / `.height` / `.crop_*` |
| H3 → 滤镜（像素格式 / 时间基） | — | 软解时 `format == avctx->pix_fmt`，硬解时是 hwaccel 的 `AV_PIX_FMT_*` 族，下游需协商 `AVHWDeviceType`；`frame->pts` 在 `avctx->pkt_timebase` 单位下，`best_effort_timestamp` 可能被 `guess_correct_pts` 修正过 | `ff_get_format`（[decode.c:1270-1349](../../../ffmpeg/libavcodec/decode.c#L1270-L1349)）、`avctx->sw_pix_fmt`（[decode.c:1880](../../../ffmpeg/libavcodec/decode.c#L1880)）、[decode.c:724-726](../../../ffmpeg/libavcodec/decode.c#L724-L726) |
| 生命周期 | — | `private_ref` **不带出去**；`frame` 每次进 `receive_frame` 前都被 `av_frame_unref` | [decode.c:755](../../../ffmpeg/libavcodec/decode.c#L755)、[avcodec.c:708](../../../ffmpeg/libavcodec/avcodec.c#L708) |

---

## 7. 读源码时的坑（实际读到、反直觉的）

### 坑 1：`decode_simple_internal` 会把 `EAGAIN` **自己吃掉**

`got_frame == 0` 时视频分支先置 `ret = AVERROR(EAGAIN)`（[decode.c:472-475](../../../ffmpeg/libavcodec/decode.c#L472-L475)），几十行后又改回 0（[decode.c:510-511](../../../ffmpeg/libavcodec/decode.c#L510-L511)）。结果是**「这个 packet 没解出帧」对上层根本不是错误**。真正决定报不报 `EAGAIN` 的是外层 `while (!frame->buf[0])`（[decode.c:641-650](../../../ffmpeg/libavcodec/decode.c#L641-L650)），它一直循环到拿到帧或内层返回真正的负值。所以 `receive_frame` 上的 `EAGAIN` 语义是「这一轮没有可用输出」，**不是**「解码器拒绝了这个包」。

### 坑 2：`send_packet` 的 `EAGAIN` 与包内容**完全无关**

[decode.c:776-777](../../../ffmpeg/libavcodec/decode.c#L776-L777) 只判断 `avci->buffer_pkt` 是否为空，**从不检查 `avpkt` 是否可解**。所以同一个包第一次 `EAGAIN`、第二次成功是正常现象。反过来说：用「故意损坏」的包去测 `EAGAIN` 是测不出区别的——`EAGAIN` 与 `AVERROR_INVALIDDATA` 完全在不同的层，真正的解码错误要等 `receive_frame` 才浮出来。

### 坑 3：帧线程下 worker **跳过**了校验和 cropping

主线程 `ff_decode_receive_frame` 做 `frame_validate` + `apply_cropping`（[decode.c:860-868](../../../ffmpeg/libavcodec/decode.c#L860-L868)）；worker 直接 `ff_decode_receive_frame_internal`（[pthread_frame.c:288](../../../ffmpeg/libavcodec/pthread_frame.c#L288)），**没有** `frame_validate`、**没有** `apply_cropping`、**没有** `frame_num++`。也就是说 `FF_CODEC_CAP_EXPORTS_CROPPING`（H.264 就带，[h264dec.c:1244](../../../ffmpeg/libavcodec/h264dec.c#L1244)）的裁剪是在主线程拿到 worker 的帧之后才做的。调试「帧尺寸不对」只跟到 worker 里会看不到裁剪那一步。

### 坑 4：`codec->init` 在帧线程模式下**被调用 N+1 次**

`avcodec_open2` 里那段 `codec2->init(avctx)` 是有条件的（[avcodec.c:335-347](../../../ffmpeg/libavcodec/avcodec.c#L335-L347)）：帧线程解码时**用户 context 上不调**，而 `ff_frame_thread_init` 在**每个** worker context 上各调一次（[pthread_frame.c:892-899](../../../ffmpeg/libavcodec/pthread_frame.c#L892-L899)）。所以 `h264_decode_init` 才有 `if (!avctx->internal->is_copy)`（[h264dec.c:399-403](../../../ffmpeg/libavcodec/h264dec.c#L399-L403)）保证 extradata 只解一次。写新 decoder 时把「只需做一次的重活」无条件放进 `init`，帧线程一开就会重复 N 次。

### 坑 5：`draining` / `draining_started` / `draining_done` 是**三个不同的东西**

- `draining_started`（`DecodeContext`，[decode.c:83-86](../../../ffmpeg/libavcodec/decode.c#L83-L86)）：**调用方**发过 `NULL` 包了。`avcodec_send_packet` 检查它（[decode.c:769-770](../../../ffmpeg/libavcodec/decode.c#L769-L770)），为真就永远返回 `EOF`。
- `draining`（`AVCodecInternal`，[internal.h:132-139](../../../ffmpeg/libavcodec/internal.h#L132-L139)）：**框架**已从 BSF 拿到 `EOF`，码流真被抽干（[decode.c:281-282](../../../ffmpeg/libavcodec/decode.c#L281-L282)）。其注释明确写着「使用 `decode()` 回调的解码器不能用它，因为这些解码器不直接调 `ff_decode_get_packet()`」。
- `draining_done`：**解码器**已吐完所有延迟帧（[decode.c:685-686](../../../ffmpeg/libavcodec/decode.c#L685-L686)、[decode.c:528](../../../ffmpeg/libavcodec/decode.c#L528)）。

三者分属三层（调用方 / 框架 / codec），名字高度相似，清空位置也不同（步骤 12）。混用会得到「明明 flush 过却一直返回 `EOF`」这类症状。

### 坑 6：`av_bsf_send_packet` 是 `move`，`avcodec_send_packet` 是 `ref`

[bsf.c:223](../../../ffmpeg/libavcodec/bsf.c#L223) 是 `av_packet_move_ref(bsfi->buffer_pkt, pkt);`——**调用方的包被搬空**；而 [decode.c:778](../../../ffmpeg/libavcodec/decode.c#L778) 是 `av_packet_ref(avci->buffer_pkt, avpkt);`——调用方的包保持完好。写「自己接 BSF」的代码若沿用 `avcodec_send_packet` 的习惯，会在 `av_bsf_receive_packet` 之后拿到空包。

### 坑 7：`AVPACKET_IS_EMPTY` **不看 `size`**，而 `ff_combine_frame` 的 `index` 可为负

`#define AVPACKET_IS_EMPTY(pkt) (!(pkt)->data && !(pkt)->side_data_elems)`（[packet_internal.h:26](../../../ffmpeg/libavcodec/packet_internal.h#L26)）——**只看 `data` 和 side data，不看 `size`**。所以 `data != NULL && size == 0` 的包既不算空包（不触发 draining），又会在 `avcodec_send_packet` 里直接 `EINVAL`（[decode.c:772-773](../../../ffmpeg/libavcodec/decode.c#L772-L773)）。造冲刷包时必须把 `data` 和 `size` **同时**置空。另外 `av_parser_parse2` 的返回值注释写着 `/* WARNING: the returned index can be negative */`（[parser.c:170](../../../ffmpeg/libavcodec/parser.c#L170)），末尾才夹到 0（[parser.c:197-198](../../../ffmpeg/libavcodec/parser.c#L197-L198)）。

---

## 8. 未确认 / 留给后续

- `avci->frame_thread_encoder` 相关分支（[avcodec.c:323-336](../../../ffmpeg/libavcodec/avcodec.c#L323-L336)）属编码侧，本文只为分支完整性提及，**未展开验证**。
- LCEVC 增强层（`#if CONFIG_LIBLCEVC_DEC`，[decode.c:99-110](../../../ffmpeg/libavcodec/decode.c#L99-L110)、[decode.c:1721-1736](../../../ffmpeg/libavcodec/decode.c#L1721-L1736)）在默认配置下未编译进来，**行为未确认**。
- 各 hwaccel 的 `alloc_frame` / `update_thread_context` 语义见 hwaccel 专篇；本文只指出 `ff_get_format`（[decode.c:1270](../../../ffmpeg/libavcodec/decode.c#L1270)）是格式协商的唯一入口，`avctx->sw_pix_fmt` 是软解回退格式。
