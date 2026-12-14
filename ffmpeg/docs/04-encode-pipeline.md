---
doc_id: 04-encode-pipeline
title: libavcodec 编码框架：open2 的显式参数契约、send_frame/receive_packet 状态机与冲刷语义
owner: codec-encode
status: done
confidence: high
generated_at: 2026-12-14
---

# libavcodec 编码框架

## 1. 一句话定位

讲清 **`libavcodec` 的通用编码管道（框架层）**，不碰任何编码算法：
`avcodec_alloc_context3` → 调用方填参数 → `avcodec_open2` → `ff_encode_preinit` →
`avcodec_send_frame` / `avcodec_receive_packet` 这对状态机如何用
`buffer_frame` / `buffer_pkt` / `in_frame` 三个槽位驱动 codec 的 `encode` 回调，
以及编码相对解码在**参数契约、时间基、冲刷**三处的**结构性不对称**。

- 不讲：`AVCodec` 注册与 BSF/parser（见 03 解码篇）、具体码率控制算法
  （`ff_rate_estimate_qscale` 等）、muxer 的 interleave 逻辑（见 07 篇）、
  硬件编码器的队列模型（nvenc/vaapi 只作为「另一种回调风格」被提及）。
- 本文是 **H4 契约**的上游一半：这里交出的 `AVPacket` 的 `pts/dts/duration`
  单位是 `AVCodecContext.time_base`，**不是** `AVStream.time_base`。

---

## 2. 主时序图：一次 send 如何可能变成 0 个包

```mermaid
sequenceDiagram
 autonumber
 participant U as 调用方
 participant S as avcodec_send_frame
 participant SI as encode_send_frame_internal
 participant R as encode_receive_packet_internal
 participant C as codec->cb.encode
 participant Q as avcodec_receive_packet

 U->>S: send_frame(avctx, frame)  (encode.c:567)
 S->>S: 检查 is_open / is_encoder / draining / buffer_frame 占用
 S->>SI: 有 frame 时拷贝进 buffer_frame (encode.c:584)
 SI->>SI: 校验 pix_fmt/尺寸 或 nb_samples，必要时补静音 (encode.c:499-543)
 SI-->>S: av_frame_ref 到 avci->buffer_frame (encode.c:545)
 S->>R: 若 buffer_pkt 为空，顺手先产一个包 (encode.c:589-593)
 R->>C: encode_simple_internal → ff_encode_get_frame 取走 buffer_frame
 C-->>R: got_packet=0 或 1（编码器可能只吸收不进包）
 R-->>S: 0 / EAGAIN / EOF
 S->>S: avctx->frame_num++  (encode.c:595)
 S-->>U: 0（即使这次没产出包）

 U->>Q: receive_packet(avctx, pkt)  (encode.c:600)
 alt buffer_pkt 里已有
   Q->>Q: av_packet_move_ref (encode.c:611)
 else 没有
   Q->>R: 再跑一次内部循环
   R-->>Q: EAGAIN（需要更多输入）或 AVERROR_EOF（冲刷已尽）
 end
 Q-->>U: 0 或负值
```

关键点：**`send_frame` 返回 0 只代表「帧被接收了」，不代表「产生了包」**；
`receive_packet` 返回 `EAGAIN` 才代表「当前没有包可拿，请继续喂帧」。

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVCodecContext` | [avcodec.h:493](../../../ffmpeg/libavcodec/avcodec.h#L493) 起（`bit_rate`），[avcodec.h:543-547](../../../ffmpeg/libavcodec/avcodec.h#L543-L547) 为 `time_base` | 编码参数的唯一入口；编码侧的必填项比解码多得多 |
| `AVCodecInternal` | [internal.h:49](../../../ffmpeg/libavcodec/internal.h#L49) | 框架私有槽位：`in_frame`(106)、`draining`(139)、`buffer_pkt`/`buffer_frame`/`draining_done`(144-146) |
| `EncodeContext` | [encode.c:41-56](../../../ffmpeg/libavcodec/encode.c#L41-L56) | 内嵌 `AVCodecInternal` 的编码专用扩展：`intra_only_flag`、`last_audio_frame` |
| `FFCodec` 的 `cb.encode` | [codec_internal.h:243-244](../../../ffmpeg/libavcodec/codec_internal.h#L243-L244) | 编码回调签名 `(avctx, avpkt, frame, got_packet_ptr)` |
| `FFCodec` 的 `cb.receive_packet` | [codec_internal.h:258](../../../ffmpeg/libavcodec/codec_internal.h#L258) | 另一种风格：编码器自己调 `ff_encode_get_frame()` 拉输入 |
| `AVPacket` | [packet.h:648-654](../../../ffmpeg/libavcodec/packet.h#L648-L654) | 输出容器；`time_base` 字段目前**没人替你填**（见 §6 handoff 与 §8） |
| `AudioFrameQueue` | [audio_frame_queue.c:29-36](../../../ffmpeg/libavcodec/audio_frame_queue.c#L29-L36) | 音频延迟记账：`initial_padding` 同时进 `remaining_delay`/`remaining_samples`/`output_delay` |
| `AVCodecInternal.frame_thread_encoder` | [frame_thread_encoder.c:182](../../../ffmpeg/libavcodec/frame_thread_encoder.c#L182) | 非空即表示「帧级多线程」，编码走队列而非直调（见坑 4） |

---

## 4. 逐步走查

### 4.1 建上下文：`avcodec_alloc_context3` 只给默认值，不给可用值

1. [options.c:149-166](../../../ffmpeg/libavcodec/options.c#L149-L166) 分配 `FFCodecContext`
   （public 部分在前），交给 `init_context_defaults()`。
2. [options.c:90-110](../../../ffmpeg/libavcodec/options.c#L90-L110) 先 `memset` 清零，
   用 `av_opt_set_defaults2(s, flags, flags)` 按 `codec_type` 掩码灌 `options_table.h` 的默认值。
   注意掩码带 `AV_OPT_FLAG_ENCODING_PARAM`，所以 `{"b",...}`、`{"g",...}` 这类
   `V|E` 选项才会生效（[options_table.h:56](../../../ffmpeg/libavcodec/options_table.h#L56)、
   [options_table.h:102](../../../ffmpeg/libavcodec/options_table.h#L102)）。
3. [options.c:114-126](../../../ffmpeg/libavcodec/options.c#L114-L126) 显式覆盖：
   `time_base = {0,1}`、`pix_fmt = AV_PIX_FMT_NONE`、`sample_fmt = AV_SAMPLE_FMT_NONE`、
   `get_encode_buffer = avcodec_default_get_encode_buffer`。
   **这三个字段就是后面 `open2` 失败的主因**——`{0,1}` 和 `NONE` 都不是有效编码参数。
4. [options.c:137-145](../../../ffmpeg/libavcodec/options.c#L137-L145) 再叠一层 codec 私有默认值
   （`FFCodec.defaults`）。例如 AAC 把自己的 `b` 默认值改成 0：
   [aacenc.c:2069-2072](../../../ffmpeg/libavcodec/aacenc.c#L2069-L2072)。
   所以「`bit_rate` 默认 200000」这条对 AAC 不成立——它默认 0，进 init 后自己猜。

### 4.2 `avcodec_open2`：编码与解码在这里开始分叉

5. [avcodec.c:142](../../../ffmpeg/libavcodec/avcodec.c#L142) 入口。先 `avcodec_is_open()`
   幂等返回 0（[avcodec.c:149-150](../../../ffmpeg/libavcodec/avcodec.c#L149-L150)），
   再校验 `codec`/`avctx->codec`/`codec_type`/`codec_id` 一致。
6. [avcodec.c:192-199](../../../ffmpeg/libavcodec/avcodec.c#L192-L199) 按 `ff_codec_is_decoder()`
   选择 `ff_decode_internal_alloc()` 或 `ff_encode_internal_alloc()`
   （后者就是 `av_mallocz(sizeof(EncodeContext))`，[encode.c:1056-1059](../../../ffmpeg/libavcodec/encode.c#L1056-L1059)）。
   **同一份 `AVCodecInternal` 结构，编码多出的字段靠"尾部扩展"实现**。
7. [avcodec.c:201-206](../../../ffmpeg/libavcodec/avcodec.c#L201-L206) 无条件分配
   `buffer_frame` 与 `buffer_pkt`——编解码两侧都有，但填充方向相反：
   解码填 frame，编码填 packet。
8. [avcodec.c:224](../../../ffmpeg/libavcodec/avcodec.c#L224) `av_opt_set_dict2(avctx, options, AV_OPT_SEARCH_CHILDREN)`
   应用用户字典；此时 `priv_data` 已在 [avcodec.c:208-222](../../../ffmpeg/libavcodec/avcodec.c#L208-L222) 建好。
9. [avcodec.c:258-264](../../../ffmpeg/libavcodec/avcodec.c#L258-L264)
   `sample_rate == 0 && audio && !CAP_CHANNEL_CONF` → `EINVAL`。
   注释写得很直白：`AV_CODEC_CAP_CHANNEL_CONF` 是**解码器专用**旗标，
   这条检查"顺便保证了所有音频编码器的 sample_rate 都被设置了"。
10. [avcodec.c:273-279](../../../ffmpeg/libavcodec/avcodec.c#L273-L279) 音频还要求 `ch_layout.nb_channels` 非 0，
    报错文案按 decoder/encoder 切换。
11. [avcodec.c:291](../../../ffmpeg/libavcodec/avcodec.c#L291) `avctx->frame_num = 0`——
    在 `init` 之前清零，所以 codec `init` 看到的 `frame_num` 一定是 0。
12. [avcodec.c:310-314](../../../ffmpeg/libavcodec/avcodec.c#L310-L314) **音频独有的宽容**：
    `time_base` 为 0 时自动填 `{1, sample_rate}`。视频没有这段——见下一步。
13. [avcodec.c:316-321](../../../ffmpeg/libavcodec/avcodec.c#L316-L321) 分流到
    `ff_encode_preinit()` 或 `ff_decode_preinit()`。
14. [encode.c:920-934](../../../ffmpeg/libavcodec/encode.c#L920-L934) `ff_encode_preinit` 的头两件事就是拒绝：
    `time_base.num/den <= 0` → "The encoder timebase is not set."；
    `bit_rate < 0` → "The encoder bitrate is negative."。
    **视频编码器没有第 12 步的兜底，所以 `time_base` 是硬性必填**
    （`avcodec.h` 也写明 `- encoding: MUST be set by user`，
    [avcodec.h:544](../../../ffmpeg/libavcodec/avcodec.h#L544)）。
15. [encode.c:958-959](../../../ffmpeg/libavcodec/encode.c#L958-L959) 若 codec 描述符带
    `AV_CODEC_PROP_INTRA_ONLY`，预置 `intra_only_flag = AV_PKT_FLAG_KEY`；
    出口在 [encode.c:429-430](../../../ffmpeg/libavcodec/encode.c#L429-L430) 统一打旗标，
    codec 自己不用管。
16. [encode.c:961-965](../../../ffmpeg/libavcodec/encode.c#L961-L965) 只有
    `FF_CODEC_CB_TYPE_ENCODE` 这种"简单风格"才分配 `avci->in_frame`；
    `FF_CODEC_CB_TYPE_RECEIVE_PACKET` 风格（nvenc/librav1e 等）不用，它们自己存帧。
17. [avcodec.c:323-347](../../../ffmpeg/libavcodec/avcodec.c#L323-L347) 线程初始化
    （`ff_thread_init`，只有非帧级编码器才走）→ 再调 `codec2->init(avctx)`。
    注意 [avcodec.c:335-336](../../../ffmpeg/libavcodec/avcodec.c#L335-L336) 的条件：
    `!(active_thread_type & FF_THREAD_FRAME) || avci->frame_thread_encoder`，
    所以帧级多线程时父上下文的 `init` **也会**被调一次。
18. [avcodec.c:351-375](../../../ffmpeg/libavcodec/avcodec.c#L351-L375) 整段是 `if (ff_codec_is_decoder())`：
    解码器猜 `bit_rate`、用 `avctx->delay` 初始化 `skip_samples`、校验解码器回填的 `ch_layout`。
    **编码器完全没有这段**，因为参数是用户给的，不需要"事后修正"。
19. [encode.c:718-819](../../../ffmpeg/libavcodec/encode.c#L718-L819) `encode_preinit_video` 逐项校验：
    `pix_fmt` 必须能取到 descriptor（[encode.c:725-729](../../../ffmpeg/libavcodec/encode.c#L725-L729)，
    `AV_PIX_FMT_NONE == -1` 时 `av_pix_fmt_desc_get` 直接返回 NULL）、
    必须在 `CODEC_PIXFMTS()` 列表里（[encode.c:731-752](../../../ffmpeg/libavcodec/encode.c#L731-L752)）、
    `width/height > 0`（[encode.c:794-797](../../../ffmpeg/libavcodec/encode.c#L794-L797)，
    报错文案就是 `"dimensions not set"`）。
    顺带一个副作用：[encode.c:753-758](../../../ffmpeg/libavcodec/encode.c#L753-L758) 若选中的是
    YUVJ 系列，会**反手改写** `avctx->color_range = AVCOL_RANGE_JPEG`。
20. [encode.c:821-918](../../../ffmpeg/libavcodec/encode.c#L821-L918) `encode_preinit_audio` 校验
    `sample_fmt`（829-833）、`sample_rate`（866-886）、`ch_layout`（887-910），
    单声道允许 planar/interleaved 互相替换（[encode.c:844-849](../../../ffmpeg/libavcodec/encode.c#L844-L849)）。

### 4.3 `avcodec_send_frame`：先存帧，再"顺手"产包

21. [encode.c:567](../../../ffmpeg/libavcodec/encode.c#L567) 入口，四道闸门：
    `!is_open || !is_encoder` → `EINVAL`（572-573）；
    `avci->draining` → `EOF`（575-576，**一旦冲刷过就再也进不去**）；
    `buffer_frame` 还占着 → `EAGAIN`（578-579，上一帧还没被 codec 取走）。
22. [encode.c:581-582](../../../ffmpeg/libavcodec/encode.c#L581-L582) `frame == NULL` → `avci->draining = 1`，
    这就是"冲刷"的唯一实现方式。
23. [encode.c:485-565](../../../ffmpeg/libavcodec/encode.c#L485-L565) `encode_send_frame_internal`：
    音频先判 `nb_samples` 与 `frame_size`——超了直接 `EINVAL`（[encode.c:505-508](../../../ffmpeg/libavcodec/encode.c#L505-L508)），
    少了则用 `pad_last_frame()` 补静音并在帧上挂 `AV_FRAME_DATA_SKIP_SAMPLES`
    （[encode.c:509-524](../../../ffmpeg/libavcodec/encode.c#L509-L524)、
    [encode.c:158-203](../../../ffmpeg/libavcodec/encode.c#L158-L203)），同时置
    `ec->last_audio_frame = 1`，之后再送短帧会被拒（[encode.c:501-503](../../../ffmpeg/libavcodec/encode.c#L501-L503)）。
24. [encode.c:526-543](../../../ffmpeg/libavcodec/encode.c#L526-L543) 视频则比对 `src->format/width/height`
    与 `avctx->pix_fmt/width/height`（除非 codec 支持 `AV_CODEC_CAP_PARAM_CHANGE`），
    不匹配 → `"Frame size or pixel format does not match the encoder"`。
    **框架在送帧时才做这个检查，`open2` 时不比**——参数不对可能要到第一帧才炸。
25. [encode.c:545](../../../ffmpeg/libavcodec/encode.c#L545) `av_frame_ref(dst, src)`：只加引用，
    调用方仍然拥有自己的 frame（`avcodec.h` 的 `send_frame` 文档也是这么承诺的）。
26. [encode.c:557-562](../../../ffmpeg/libavcodec/encode.c#L557-L562) **把 `dst->duration` 清零**，
    除非设了 `AV_CODEC_FLAG_FRAME_DURATION`。注释理由是：不确定用户给的 duration
    是什么时间基，"错的比没有更糟"。ffmpeg CLI 因此显式打开了这个 flag
    （[ffmpeg_enc.c:392](../../../ffmpeg/fftools/ffmpeg_enc.c#L392)）。
27. [encode.c:589-593](../../../ffmpeg/libavcodec/encode.c#L589-L593) 若 `buffer_pkt` 空，
    **立即**调 `encode_receive_packet_internal()` 试着产一个包，`EAGAIN`/`EOF` 都吞掉。
    然后 [encode.c:595](../../../ffmpeg/libavcodec/encode.c#L595) `frame_num++`——
    注意**送 `NULL` 冲刷也照样 +1**，与 `avcodec.h` 里"total number of frames passed
    to the encoder"（[avcodec.h:1897](../../../ffmpeg/libavcodec/avcodec.h#L1897)）的字面意思有出入。

### 4.4 内部取帧与回调调用点

28. [encode.c:346-389](../../../ffmpeg/libavcodec/encode.c#L346-L389) `encode_simple_internal`：
    `draining_done` 直接 `EOF`（354-355）；`in_frame` 空且未冲刷时用
    `ff_encode_get_frame()` 从 `buffer_frame` 搬一帧过来（357-362）；
    搬不到且 codec 有 `AV_CODEC_CAP_DELAY` 就把 `frame = NULL` 当冲刷信号（364-371），
    没 DELAY 就直接 `EOF`（365-367）。
29. [encode.c:297-344](../../../ffmpeg/libavcodec/encode.c#L297-L344) `ff_encode_encode_cb` 是**唯一**的直调点：
    `ret = codec->cb.encode(avctx, avpkt, frame, got_packet);`（[encode.c:303](../../../ffmpeg/libavcodec/encode.c#L303)），
    之后 `av_assert0(ret <= 0)`、必要时 `encode_make_refcounted()` 把裸 buffer 换成 ref-counted
    （[encode.c:138-153](../../../ffmpeg/libavcodec/encode.c#L138-L153)）。
30. **时间戳归属权按 DELAY 旗标划分**：[encode.c:316-327](../../../ffmpeg/libavcodec/encode.c#L316-L327) 只有
    "无 DELAY" 或 "有 `FF_CODEC_CAP_EOF_FLUSH`" 时才由框架调
    `encode_set_packet_props()` 抄 `frame->pts/duration`；
    有 DELAY 的编码器**必须自己写 pts**（`codec.h` 的注释也是这个约定，
    [codec.h:74-77](../../../ffmpeg/libavcodec/codec.h#L74-L77)）。
31. [encode.c:329-334](../../../ffmpeg/libavcodec/encode.c#L329-L334) `dts = pts` 的条件是
    "描述符无 `AV_CODEC_PROP_REORDER`" **或** "无 DELAY" 或 "EOF_FLUSH"；
    其余情况 dts 必须由编码器给。
32. [encode.c:340-341](../../../ffmpeg/libavcodec/encode.c#L340-L341) 无论成败都
    `av_frame_unref(frame)` —— unref 的是 `in_frame` 这份内部引用，不是调用方的帧。
33. [encode.c:377-383](../../../ffmpeg/libavcodec/encode.c#L377-L383) 帧级多线程时改走
    `ff_thread_video_encode_frame()`，它把帧 `av_frame_move_ref` 进任务槽
    （[frame_thread_encoder.c:313](../../../ffmpeg/libavcodec/frame_thread_encoder.c#L313)）再由 worker 调 `cb.encode`。
34. [encode.c:391-402](../../../ffmpeg/libavcodec/encode.c#L391-L402) `encode_simple_receive_packet`
    是 `while (!avpkt->data && !avpkt->side_data)`：**空包不算包**，循环继续；
    一旦内部返回 `EAGAIN`（`ff_encode_get_frame` 在 [encode.c:227-228](../../../ffmpeg/libavcodec/encode.c#L227-L228) 返回的），
    整个 receive 就以 `EAGAIN` 结束。
35. [encode.c:404-436](../../../ffmpeg/libavcodec/encode.c#L404-L436) 按 `cb_type` 二选一：
    `FF_CODEC_CB_TYPE_RECEIVE_PACKET` 直调 `cb.receive_packet`（419-426），
    否则走上面的 simple 路径（427-428）；`EOF` 时置 `draining_done = 1`（432-433）。

### 4.5 `avcodec_receive_packet`

36. [encode.c:600-619](../../../ffmpeg/libavcodec/encode.c#L600-L619) 入口第一件事是
    `av_packet_unref(avpkt)`（[encode.c:605](../../../ffmpeg/libavcodec/encode.c#L605)）——
    **调用方传进来的包会被无条件清空**，文档里也写了（[avcodec.h:2483](../../../ffmpeg/libavcodec/avcodec.h#L2483)）。
37. [encode.c:610-616](../../../ffmpeg/libavcodec/encode.c#L610-L616) 优先把 `buffer_pkt`
    （上一步 27 里"顺手"产出的）`move_ref` 出去；没有才再跑一次内部路径。

### 4.6 样例编码器 A：`ff_mpv_encode_picture`（B 帧延迟的最佳教材）

38. 注册：`FF_CODEC_ENCODE_CB(ff_mpv_encode_picture)`
    （[mpeg12enc.c:1324](../../../ffmpeg/libavcodec/mpeg12enc.c#L1324)），
    能力位含 `AV_CODEC_CAP_DELAY`（[mpeg12enc.c:1330-1332](../../../ffmpeg/libavcodec/mpeg12enc.c#L1330-L1332)），
    所以时间戳归它自己管。
39. init 里定延迟：[mpegvideo_enc.c:691](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L691) →
    `max_b_frames` 上限 `MPVENC_MAX_B_FRAMES == 16`
    （[mpegvideo_enc.c:731-740](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L731-L740)、
    [mpegvideoenc.h:44](../../../ffmpeg/libavcodec/mpegvideoenc.h#L44)）；
    B 帧必须配 DELAY，否则 `EINVAL`（[mpegvideo_enc.c:742-745](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L742-L745)）；
    `avctx->delay = max_b_frames + 1`（MPEG-1/2 在
    [mpegvideo_enc.c:991-994](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L991-L994)，
    MPEG-4 在 [mpegvideo_enc.c:1085-1086](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1085-L1086)），
    与 `avcodec.h` 的 "delayed by max_b_frames+1"（[avcodec.h:780-781](../../../ffmpeg/libavcodec/avcodec.h#L780-L781)）对得上。
40. 主函数 [mpegvideo_enc.c:2094-2359](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2094-L2359)：
    `load_input_picture()`（[mpegvideo_enc.c:2109](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2109)）把输入塞进
    `m->input_picture[]`，`select_input_picture()`（[mpegvideo_enc.c:2113](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2113)）
    从重排队列取一帧到 `s->new_pic`。
41. 延迟就藏在 [mpegvideo_enc.c:1474-1476](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1474-L1476)：
    `encoding_delay = max_b_frames ? max_b_frames : (low_delay ? 0 : 1)`，
    最终 `m->input_picture[encoding_delay] = pic`
    （[mpegvideo_enc.c:1607](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1607)）。
    **所以前 `encoding_delay` 次调用时 `select_input_picture` 找不到"已重排"的帧，
    `s->new_pic` 是空的，于是根本不进编码分支**（[mpegvideo_enc.c:2122](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2122)
    的 `if (s->new_pic->data[0])` 为假）→ `m->frame_bits = 0` →
    `*got_packet = !!pkt->size == 0`（[mpegvideo_enc.c:2348-2357](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2348-L2357)）。
42. 冲刷时走另一支：[mpegvideo_enc.c:1588-1599](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1588-L1599)
    用 `flush_offset` 扫描剩余 `input_picture[]` 并把 `encoding_delay` 临时减小，
    把滞留帧逐次推出去；`seq_end` 序列结束码在
    [mpegvideo_enc.c:2269-2274](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2269-L2274) 写入。
    只有 `m->seq_end` 选项打开才写（[mpeg12enc.c:1281](../../../ffmpeg/libavcodec/mpeg12enc.c#L1281)）。
43. 时间戳：[mpegvideo_enc.c:2326-2334](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2326-L2334)
    `pkt->pts = 帧的 pts`，非 B 帧时按重排历史算 `dts`
    （`dts = pts - dts_delta` 或 `m->reordered_pts`），B 帧直接 `dts = pts`。
    这也是"为什么编码器内部把 `frame->pts` 当帧序号用"的证据：
    [mpegvideo_enc.c:3924-3931](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L3924-L3931) 用
    `pts * time_base.num` 算帧间时间。

### 4.7 样例编码器 B：`aac_encode_frame`（音频的"1 帧延迟 + 首包负 pts"）

44. 注册 [aacenc.c:2074-2087](../../../ffmpeg/libavcodec/aacenc.c#L2074-L2087)，能力位含 DELAY 与 SMALL_LAST_FRAME
    （[aacenc.c:2079-2080](../../../ffmpeg/libavcodec/aacenc.c#L2079-L2080)）。
    init 里写死 `frame_size = 1024`、`initial_padding = 1024`
    （[aacenc.c:1860-1861](../../../ffmpeg/libavcodec/aacenc.c#L1860-L1861)），
    并用 `ff_af_queue_init()` 把 `initial_padding` 灌进队列
    （[aacenc.c:2037](../../../ffmpeg/libavcodec/aacenc.c#L2037)、
    [audio_frame_queue.c:29-36](../../../ffmpeg/libavcodec/audio_frame_queue.c#L29-L36)）。
45. 每帧先入队：[aacenc.c:1299-1306](../../../ffmpeg/libavcodec/aacenc.c#L1299-L1306)，
    冲刷路径（`frame == NULL`）在队列真的空时直接 `return 0`（不产包，配合
    [encode.c:385-386](../../../ffmpeg/libavcodec/encode.c#L385-L386) 收尾）。
46. **首帧不出包**：[aacenc.c:1310-1311](../../../ffmpeg/libavcodec/aacenc.c#L1310-L1311)
    `if (!avctx->frame_num) return 0;`——MDCT 重叠需要前一帧，而 `frame_num` 在回调返回后才 +1
    （[encode.c:595](../../../ffmpeg/libavcodec/encode.c#L595)），所以第一帧只"存"不"编"。
47. 出包：[aacenc.c:1762-1768](../../../ffmpeg/libavcodec/aacenc.c#L1762-L1768)
    `ff_af_queue_remove(&s->afq, avctx->frame_size, avpkt)` 一次性写 `pts`/`duration`/
    `AV_PKT_DATA_SKIP_SAMPLES`（[audio_frame_queue.c:87-152](../../../ffmpeg/libavcodec/audio_frame_queue.c#L87-L152)）。
    首包 `pts` 会是**负值**（`-initial_padding` 换算到 `time_base`），
    正是 `avcodec.h` 里 `initial_padding` 文档描述的行为（[avcodec.h:1114-1120](../../../ffmpeg/libavcodec/avcodec.h#L1114-L1120)）。
48. 记账结论（按 `initial_padding = frame_size = 1024` 手算验证）：
    `remaining_samples` 初值 1024，每 `ff_af_queue_add` +1024、每 `ff_af_queue_remove` -1024
    （[audio_frame_queue.c:80](../../../ffmpeg/libavcodec/audio_frame_queue.c#L80)、
    [audio_frame_queue.c:111](../../../ffmpeg/libavcodec/audio_frame_queue.c#L111)）。
    喂 N 帧后正常路径只出 **N-1** 个包，`remaining_samples` 剩 **2048**；
    冲刷时每调一次 `receive_packet` 才减 1024，所以要冲 **2 次**才归零
    （第 3 次走 [aacenc.c:1304-1305](../../../ffmpeg/libavcodec/aacenc.c#L1304-L1305) 返回 0 且不出包，
    进而由 [encode.c:385-386](../../../ffmpeg/libavcodec/encode.c#L385-L386) 置 `draining_done`）。
    总量 N+1 个包——**比帧数多一个**，多出来的正是 priming 那帧。

---

## 5. 必须回答：为什么包数会少于帧数，漏掉冲刷会怎样？

**为什么少**，三条独立机制：

| 机制 | 位置 | 少多少 |
| --- | --- | --- |
| B 帧重排（视频） | [mpegvideo_enc.c:1474-1476](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1474-L1476) | 前 `max_b_frames`（无 B 帧时 1）次 send 全不出包 |
| 音频 MDCT 重叠 + priming（AAC） | [aacenc.c:1310-1311](../../../ffmpeg/libavcodec/aacenc.c#L1310-L1311) | 首次 send 不出包；延迟期结束前少 1 个，冲刷多出 2 个，总量 N+1 |
| lookahead/码控 | 各编码器内部队列 | 不定，但 `*got_packet == 0` 时框架只是继续循环 |

**漏掉冲刷的后果**（按严重度）：

1. **静默截断**。滞留帧永远留在 `input_picture[]` / `afq` 里，
   `receive_packet` 只会返回 `EAGAIN`，不报错。MPEG-1/2 尾部丢最多
   `max_b_frames+1` 帧；AAC 丢 **2** 个包 = 2048 样本（48 kHz 下 ≈ 42.7 ms），
   因为 `remaining_samples` 冲刷前还剩 2048（见 4.7 第 48 步的记账）。
2. **序列结束码丢失**。[mpegvideo_enc.c:2269-2274](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L2269-L2274)
   只在"队列已空 + 冲刷"时写 `sequence_end_code`（`seq_end` 选项打开的前提下）。
3. **`draining_done` 永远不置位**，`receive_packet` 无法用 `AVERROR_EOF` 作为"流结束"信号，
   上层容易把 `EAGAIN` 误判成"再喂点数据就好"，造成死循环或空转。
4. **不能反悔**。`avcodec_flush_buffers()` 对编码器在缺少
   `AV_CODEC_CAP_ENCODER_FLUSH` 时是**空操作**（[avcodec.c:391-400](../../../ffmpeg/libavcodec/avcodec.c#L391-L400)
   直接 `return`，连 `draining` 都不清）；而 aac（[aacenc.c:2079-2080](../../../ffmpeg/libavcodec/aacenc.c#L2079-L2080)）
   和 mpegvideo 系（[mpeg12enc.c:1330-1332](../../../ffmpeg/libavcodec/mpeg12enc.c#L1330-L1332)）都**没有**这个旗标。
   也就是说 `send_frame(NULL)` 之后上下文就锁死在冲刷态，无法"冲一半再继续编码"。

正确的收尾姿势（ffmpeg CLI 的做法）：主循环里 `send_frame` 后立刻
`while (receive_packet == 0) 处理; if (EAGAIN) 继续喂`（[ffmpeg_enc.c:727-752](../../../ffmpeg/fftools/ffmpeg_enc.c#L727-L752)），
输入结束后单独调 `flush_encoder()` → `frame_encode(ost, NULL, pkt)`
（[ffmpeg_enc.c:942-953](../../../ffmpeg/fftools/ffmpeg_enc.c#L942-L953)），
并且断言"冲刷阶段绝不该再出现 `EAGAIN`"
（[ffmpeg_enc.c:749-751](../../../ffmpeg/fftools/ffmpeg_enc.c#L749-L751)）——
因为 `NULL` 之后 `buffer_frame` 已空，内部路径只会返回 0、`EOF` 或真错误。

---

## 6. handoff 小节

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| `AVCodecContext` + 用户显式设置的 `time_base`（视频必填）、`bit_rate`、`gop_size`、`max_b_frames`、`pix_fmt`/`sample_fmt`、`width/height`、`sample_rate`/`ch_layout`、`thread_count` | 一个 open 好的编码器 + `codec->extradata` | [avcodec.c:142](../../../ffmpeg/libavcodec/avcodec.c#L142)、[encode.c:920](../../../ffmpeg/libavcodec/encode.c#L920) |
| 原始 `AVFrame`，`pts` 为 `AVCodecContext.time_base` 单位、单调递增（mpegvideo 会校验：`pts <= last` → `EINVAL`，[mpegvideo_enc.c:1493-1506](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L1493-L1506)） | `AVPacket`，`pts/dts/duration` **仍是 `avctx->time_base` 单位** | [encode.c:600](../../../ffmpeg/libavcodec/encode.c#L600)、[encode.c:316-334](../../../ffmpeg/libavcodec/encode.c#L316-L334) |
| 帧可能带 `AV_FRAME_DATA_SKIP_SAMPLES`（补静音时框架自建） | 包上对应的 `AV_PKT_DATA_SKIP_SAMPLES`、`AV_PKT_DATA_CPB_PROPERTIES` | [encode.c:235-282](../../../ffmpeg/libavcodec/encode.c#L235-L282)、[audio_frame_queue.c:138-149](../../../ffmpeg/libavcodec/audio_frame_queue.c#L138-L149) |
| —（`AVPacket.time_base` 默认为 `{0,1}`，libavcodec 侧几乎没人填） | **H4：交给 muxer 前必须 `av_packet_rescale_ts(pkt, enc->time_base, st->time_base)`** | [packet.c:539-547](../../../ffmpeg/libavcodec/packet.c#L539-L547)、[packet.c:60](../../../ffmpeg/libavcodec/packet.c#L60)、[ffmpeg_mux.c:159-160](../../../ffmpeg/fftools/ffmpeg_mux.c#L159-L160) |
| —（无） | `send_frame(NULL)` + 反复 `receive_packet` 直到 `EOF`，把尾巴全部拿完 | [encode.c:581-582](../../../ffmpeg/libavcodec/encode.c#L581-L582)、[encode.c:432-433](../../../ffmpeg/libavcodec/encode.c#L432-L433) |

> H4 的落地细节：libavcodec 侧唯一给 `pkt->time_base` 赋值的编码器是 libxeve
> （[libxeve.c:478-479](../../../ffmpeg/libavcodec/libxeve.c#L478-L479)），其余全部留空。所以"包的时间基"这个信息
> **只存在于调用方自己的 `enc->time_base` 里**；ffmpeg CLI 是先补
> `pkt->time_base = enc->time_base`（[ffmpeg_enc.c:743](../../../ffmpeg/fftools/ffmpeg_enc.c#L743)）
> 再让 muxer 用 `pkt->time_base` 去 rescale 的（[ffmpeg_mux.c:159](../../../ffmpeg/fftools/ffmpeg_mux.c#L159)）。
> `av_write_frame()` 本身**不做** rescale，只有走 BSF 的分支才在
> [mux.c:1187](../../../ffmpeg/libavformat/mux.c#L1187) 按 `bsfc->time_base_out` 重缩。

---

## 7. 读源码时的坑（都是实际读出来的）

**坑 1：`send_frame` 成功 ≠ 出了包，`frame_num` 也不等于"编码了多少帧"。**
[encode.c:589-597](../../../ffmpeg/libavcodec/encode.c#L589-L597)：函数先把包偷跑一次塞进
`buffer_pkt`，然后无条件 `frame_num++`。而 `frame_num++` 在**冲刷那次（`frame == NULL`）也执行**。
所以 `frame_num` 的真实语义是"`send_frame` 被成功调用了几次"，
不能拿来当"已编码帧数"做进度条；AAC 里 `!avctx->frame_num` 这个判断
（[aacenc.c:1310](../../../ffmpeg/libavcodec/aacenc.c#L1310)）也因此是在数"调用次数"。

**坑 2：有 DELAY 的编码器如果不自己写 `pkt->pts`，包上就没有时间戳，而且不报错。**
[encode.c:316-320](../../../ffmpeg/libavcodec/encode.c#L316-L320) 的 `encode_set_packet_props()`
只在无 DELAY（或 `FF_CODEC_CAP_EOF_FLUSH`）时才调。`AVPacket` 的 `pts` 初值是
`AV_NOPTS_VALUE`（[packet.c:53-61](../../../ffmpeg/libavcodec/packet.c#L53-L61)），
漏写就是一路 `NOPTS` 流到 muxer，往往到 mux 阶段才因为"非单调 DTS"被发现。

**坑 3：`avcodec_flush_buffers()` 对编码器基本是装饰品，而且冲刷不可逆。**
[avcodec.c:391-400](../../../ffmpeg/libavcodec/avcodec.c#L391-L400)：没有
`AV_CODEC_CAP_ENCODER_FLUSH` 就 `return`，连 `avci->draining` 都不复位
（复位代码在后面的 [avcodec.c:405-406](../../../ffmpeg/libavcodec/avcodec.c#L405-L406)，根本走不到）。
对比解码器：解码的 `avcodec_flush_buffers()` 是常规 seek 操作。这是编码/解码最容易踩错的差异。

**坑 4：帧级多线程下 codec `init` 会被调用 `thread_count + 1` 次，但 mpegvideo/AAC 走不到这条路。**
`ff_thread_init()` 先做 `validate_thread_parameters()`
（[pthread.c:49-70](../../../ffmpeg/libavcodec/pthread.c#L49-L70)），帧级线程要求
codec 声明 `AV_CODEC_CAP_FRAME_THREADS`；而 `ff_frame_thread_encoder_init()`
会为每个 worker 建一个子 `AVCodecContext` 各自 `avcodec_open2()`
（[frame_thread_encoder.c:212-231](../../../ffmpeg/libavcodec/frame_thread_encoder.c#L212-L231)），
父上下文随后**还会再 init 一次**（[avcodec.c:335-346](../../../ffmpeg/libavcodec/avcodec.c#L335-L346)）。
H.264/MPEG 系的 `ff_mpv_encode_init` 与 AAC 的 `aac_encode_init` **都没有**
`AV_CODEC_CAP_FRAME_THREADS`（[mpeg12enc.c:1330-1332](../../../ffmpeg/libavcodec/mpeg12enc.c#L1330-L1332)、
[aacenc.c:2079-2080](../../../ffmpeg/libavcodec/aacenc.c#L2079-L2080)），
它们只可能拿到 `FF_THREAD_SLICE` 或干脆单线程，init 只跑一次；
真正会多次 init 的是 huffyuv / dnxhd / dv 这类声明了帧级线程的编码器
（如 [huffyuvenc.c:1026](../../../ffmpeg/libavcodec/huffyuvenc.c#L1026)）。
连带的反直觉点：`ff_mpv_encode_init` 会**原地约分** `avctx->time_base`
（[mpegvideo_enc.c:961-967](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L961-L967)，`gcd > 1` 就除），
所以同一个上下文重复 open 时看到的 `time_base` 已经不是用户填的那个值。
默认 `thread_count == 1`（[options_table.h:224](../../../ffmpeg/libavcodec/options_table.h#L224)），
`avctx->active_thread_type` 直接是 0。

**坑 5：`avcodec_receive_packet()` 会先 `av_packet_unref(avpkt)`。**
[encode.c:605](../../../ffmpeg/libavcodec/encode.c#L605)。很多人写成
"复用同一个 `AVPacket` 累积多个包"——第一个包之后内容就没了。
另外 `encode_simple_receive_packet` 的循环条件是
`!avpkt->data && !avpkt->side_data`（[encode.c:395](../../../ffmpeg/libavcodec/encode.c#L395)），
所以**只有 side data 没有 data 的包也算"有包"**，会以 `size == 0` 返回。

**坑 6：`send_frame` 的 `EAGAIN` 和 `receive_packet` 的 `EAGAIN` 是两件事，方向相反。**
[encode.c:578-579](../../../ffmpeg/libavcodec/encode.c#L578-L579) 的 `EAGAIN` 是"`buffer_frame` 还被占着，
上一帧没被取走"；[encode.c:610-616](../../../ffmpeg/libavcodec/encode.c#L610-L616) 的 `EAGAIN`
是"本轮没产包，请喂输入"。两个码一样，应对却相反。
前者只在 `FF_CODEC_CB_TYPE_RECEIVE_PACKET` 风格里出现：librav1e 在外部队列满时
保留 `ctx->rframe` 并**跳过** `ff_encode_get_frame()`
（[librav1e.c:451-456](../../../ffmpeg/libavcodec/librav1e.c#L451-L456) 的 `if (!rframe)`、
[librav1e.c:497-502](../../../ffmpeg/libavcodec/librav1e.c#L497-L502) 的 requeue），
于是 `buffer_frame` 一直占着，下一次 `send_frame` 立刻 `EAGAIN`。
反例是 nvenc/svtav1：它们**每轮都先取帧**（[nvenc.c:3151-3155](../../../ffmpeg/libavcodec/nvenc.c#L3151-L3155)、
[libsvtav1.c:1006-1010](../../../ffmpeg/libavcodec/libsvtav1.c#L1006-L1010)），
把"没法送"的重试状态存在自己私有字段里（`ctx->frame` / `svt_enc->frame`），
所以 `buffer_frame` 永远是空的，`send_frame` 不会因此 `EAGAIN`。

**坑 7：音频 `nb_samples` 不对会在 `send_frame` 里被"惩罚性"改写状态。**
[encode.c:509-524](../../../ffmpeg/libavcodec/encode.c#L509-L524)：短帧会被补静音成 `frame_size` 的整数倍，
并置 `ec->last_audio_frame = 1`；此后任何再次 `send_frame` 都会在
[encode.c:501-503](../../../ffmpeg/libavcodec/encode.c#L501-L503) 报
"frame_size was not respected for a non-last frame"。
也就是说**一个意外的短帧会把编码器永久推进"最后一帧"状态**，
中间那次 `send_frame` 却返回 0（成功），错误延迟到下一次才暴露。

---

## 8. 未确认 / 留给后续

- `AVPacket.time_base` 在 `AVPacket` 文档里写的是"未来可能由编码器设置"
  （[packet.h:648-653](../../../ffmpeg/libavcodec/packet.h#L648-L653)），
  目前除 [libxeve.c:478-479](../../../ffmpeg/libavcodec/libxeve.c#L478-L479) 外确实没人设置；
  但这是"当前实现"而非"接口保证"，
  下游代码若依赖 `pkt->time_base == {0,1}` 会有隐患。**未确认**未来是否统一。
- `ff_mpv_encode_init` 里对 `avctx->time_base` 的原地约分
  （[mpegvideo_enc.c:961-967](../../../ffmpeg/libavcodec/mpegvideo_enc.c#L961-L967)）
  会**改写用户传进来的上下文**；如果同一 `AVCodecContext` 被复用做多次 open，
  第二次看到的 `time_base` 已经是约分后的值。这算 bug 还是约定，**未确认**（注释里只留了 `//return -1;`）。
- 硬件编码器（nvenc/vaapi/amf）的队列深度与 `AV_CODEC_CAP_DELAY` 的交互
  本文只做了"另一种回调风格"的定位，具体延迟帧数没有逐个数，**未确认**。
