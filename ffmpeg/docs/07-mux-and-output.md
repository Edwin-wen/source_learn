---
doc_id: 07-mux-and-output
title: libavformat 复用与输出侧：从 AVPacket 到字节流
owner: format-mux
status: done
confidence: high
generated_at: 2026-12-14
---

# libavformat 复用与输出侧：从 AVPacket 到字节流

## 1. 一句话定位

只讲 **`AVPacket` 进入 libavformat 之后如何变成容器字节流**：猜 muxer、建流、写头、写包
（含 interleave 队列与 dts 排序）、收尾，一直下探到 `avio_write` 的缓冲与 `avio_open2` 的 flags。

**不讲**：编码器一侧（`AVFrame` → `AVPacket`，见 02 篇）、demuxer/probe、具体 codec 的 extradata
语义、mpegts/mov 的完整 box 语法。本文产物是 **H4 契约**：muxer 消费的 `AVPacket` 必须**已在
`AVStream.time_base` 下**；而这个 time_base **要等 `avformat_write_header` 之后才最终确定**。

---

## 2. 主时序图：一个 packet 的完整下潜

```mermaid
sequenceDiagram
    autonumber
    participant App as 调用方
    participant Mux as mux.c 通用层
    participant Muxer as movenc.c / mpegtsenc.c
    participant AIO as aviobuf.c
    participant Proto as AVIOContext.write_packet
    App->>Mux: avformat_alloc_output_context2(NULL,NULL,"mp4")
    Note over Mux: av_guess_format 按扩展名打分<br/>按 oformat->priv_data_size 分配私有上下文
    App->>Mux: avformat_new_stream() → 填 codecpar / time_base(hint)
    App->>AIO: avio_open2(url, AVIO_FLAG_WRITE) → s->pb
    App->>Mux: avformat_write_header(s,&opts)
    Mux->>Mux: init_muxer(): 校验 codecpar, 选 interleave_packet
    Mux->>Muxer: of->init(s)   (mov_init / mpegts_init)
    Mux->>Muxer: of->write_header(s)  (mov_write_header / TS 无此回调)
    Muxer-->>App: 覆写 st->time_base ← 契约转折点
    App->>Mux: av_packet_rescale_ts(pkt, enc_tb, st->time_base)
    App->>Mux: av_interleaved_write_frame(s, pkt)
    Mux->>Mux: prepare_input_packet / compute_muxer_pkt_fields
    Mux->>Mux: ff_interleave_packet_per_dts（按 dts 插入 packet_buffer）
    Mux->>Mux: write_packet(): output_ts_offset + avoid_negative_ts
    Mux->>Muxer: of->write_packet(s, pkt)
    Muxer->>AIO: avio_write(pb, buf, size)
    AIO->>Proto: flush_buffer → writeout（buf_ptr 满 buf_end 时）
    App->>Mux: av_write_trailer(s)
    Mux->>Mux: 排空 interleave 队列 (flush=1) ← 最后一批包在这里才出去
    Mux->>Muxer: of->write_trailer(s) ← moov / 索引回填
    Mux->>AIO: avio_flush(pb)
```

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVOutputFormat` | [avformat.h:528-558](../../../ffmpeg/libavformat/avformat.h#L528-L558) | 公开 muxer 描述：name/extensions/flags/codec_tag/priv_class |
| `FFOutputFormat` | [mux.h:63-167](../../../ffmpeg/libavformat/mux.h#L63-L167) | 内部壳，包住 `AVOutputFormat p`，加 `priv_data_size`/`flags_internal` 与全部回调 |
| `AVStream` | [avformat.h:770-914](../../../ffmpeg/libavformat/avformat.h#L770-L914) | `codecpar` + `time_base`（[avformat.h:798-809](../../../ffmpeg/libavformat/avformat.h#L798-L809)） |
| `AVFormatContext.pb` | [avformat.h:1438-1445](../../../ffmpeg/libavformat/avformat.h#L1438-L1445) | AVFMT_NOFILE 时**必须为 NULL** |
| `FFFormatContext` | [internal.h:66-151](../../../ffmpeg/libavformat/internal.h#L66-L151) | `packet_buffer`（交织队列）、`parse_pkt`、`pkt`、`avoid_negative_ts_status` |
| `FFStream` | [internal.h:158](../../../ffmpeg/libavformat/internal.h#L158) | `last_in_packet_buffer`（该流在队列的尾节点）、`mux_ts_offset`、`cur_dts`、`bsfc` |
| `PacketList` / `PacketListEntry` | [packet_internal.h:24-31](../../../ffmpeg/libavformat/packet_internal.h#L24-L31) | 单向链表，交织队列的物理载体 |
| `AVIOContext` | [avio.h:148-307](../../../ffmpeg/libavformat/avio.h#L148-L307) | `buffer`/`buf_ptr`/`buf_end`/`write_packet`/`min_packet_size` |

---

## 4. 逐步走查

### Step 1 — 猜 muxer：`avformat_alloc_output_context2`

[mux.c:95-151](../../../ffmpeg/libavformat/mux.c#L95-L151)。两条猜测路径：显式 format 名走
`av_guess_format(format, NULL, NULL)`（[mux.c:107](../../../ffmpeg/libavformat/mux.c#L107)），只给
filename 走 `av_guess_format(NULL, filename, NULL)`（[mux.c:114](../../../ffmpeg/libavformat/mux.c#L114)）。
`av_guess_format` 本体在 [format.c:79-115](../../../ffmpeg/libavformat/format.c#L79-L115)，打分规则：
**short_name 命中 +100 / mime 命中 +10 / 扩展名命中 +5**
（[format.c:100-108](../../../ffmpeg/libavformat/format.c#L100-L108)）。所以 `-f mp4` 一定压过 `.mp4`
后缀。注意 [format.c:98](../../../ffmpeg/libavformat/format.c#L98)：未指定 short_name 时
`AVFMT_EXPERIMENTAL` 的 muxer 直接跳过——这就是实验格式必须 `-f` 指定的原因。

选完 oformat 后 [mux.c:126-136](../../../ffmpeg/libavformat/mux.c#L126-L136) 按 `priv_data_size`
分配私有上下文并 `av_opt_set_defaults`；[mux.c:138-142](../../../ffmpeg/libavformat/mux.c#L138-L142)
把 filename 存进 `s->url`。**这一步不开文件**，`pb` 仍为 NULL。

### Step 2 — 建流：`avformat_new_stream`

[options.c:247-328](../../../ffmpeg/libavformat/options.c#L247-L328)。`if (s->iformat)` 是 demuxer 路径
（[options.c:280-301](../../../ffmpeg/libavformat/options.c#L280-L301)），`else` 才是 muxer 路径，走
[options.c:303](../../../ffmpeg/libavformat/options.c#L303) `sti->cur_dts = AV_NOPTS_VALUE`。流数上限在 [options.c:253-258](../../../ffmpeg/libavformat/options.c#L253-L258) 由 `s->max_streams`
（默认 1000，[options_table.h:114](../../../ffmpeg/libavformat/options_table.h#L114)）卡住，超限返回 NULL。
注册进数组在 [options.c:323](../../../ffmpeg/libavformat/options.c#L323)
`s->streams[s->nb_streams++] = st;`，所以 `st->index` 就是加入顺序——**这是包路由的唯一依据**。

### Step 3 — 设置 codecpar 与 time_base（调用方职责）

[avformat.h:798-809](../../../ffmpeg/libavformat/avformat.h#L798-L809) 写明：调用方设的只是 **hint**，
"the muxer will overwrite this field with the timebase that will actually be used"。若 `num == 0`，
[mux.c:228-234](../../../ffmpeg/libavformat/mux.c#L228-L234) 兜底：音频 `1/sample_rate`，其余 `1/90000`。
codecpar 必填项检查在 `init_muxer`：[mux.c:215-220](../../../ffmpeg/libavformat/mux.c#L215-L220)
（无流 → `AVERROR(EINVAL)`，除非 `AVFMT_NOSTREAMS`）、音频 `sample_rate <= 0`、视频
`width/height <= 0`（除非 `AVFMT_NODIMENSIONS`）。**这些错误要等 write_header 才报**，不是
new_stream 时。

### Step 4 — 开协议：`avio_open2`

[avio.c:567-571](../../../ffmpeg/libavformat/avio.c#L567-L571) 只是薄封装，实际路径 `avio_open2` →
`ffio_open_whitelist` → `ffio_open_whitelist2`（[avio.c:537-557](../../../ffmpeg/libavformat/avio.c#L537-L557)）
→ `url_open_whitelist` → `ffio_fdopen`（[avio.c:476-535](../../../ffmpeg/libavformat/avio.c#L476-L535)）。
flags 常用两个：[avio.h:630-632](../../../ffmpeg/libavformat/avio.h#L630-L632) `AVIO_FLAG_READ=1` /
`AVIO_FLAG_WRITE=2`，写出永远传后者。注意 [avio.h:661-663](../../../ffmpeg/libavformat/avio.h#L661-L663)：
read+write 模式下 AVIOContext **只能用于写**。

缓冲区大小由 `ffio_fdopen` 决定（[avio.c:482-489](../../../ffmpeg/libavformat/avio.c#L482-L489)）：
有 `max_packet_size` 就用它；否则网络读 262144、其余 32768
（常量见 [avio.c:40-41](../../../ffmpeg/libavformat/avio.c#L40-L41)）。而 `file` 协议在
[file.c:333-344](../../../ffmpeg/libavformat/file.c#L333-L344) 把普通写文件设成
`max_packet_size = min_packet_size = 262144`——**这是流式输出与落盘行为分叉的根源**，见坑 4。

### Step 5 — 写头：`avformat_write_header`

[mux.c:512-546](../../../ffmpeg/libavformat/mux.c#L512-L546)，四件事：①
[mux.c:519-521](../../../ffmpeg/libavformat/mux.c#L519-L521) 未初始化过则调 `avformat_init_output`；②
[mux.c:523-532](../../../ffmpeg/libavformat/mux.c#L523-L532) 打 `AVIO_DATA_MARKER_HEADER` → 调
`of->write_header(s)` → 若 `pb->error < 0` 把 IO 错误升级成返回值 → `flush_if_needed`；③
[mux.c:533-534](../../../ffmpeg/libavformat/mux.c#L533-L534) 打 `AVIO_DATA_MARKER_UNKNOWN` 标记头结束；
④ [mux.c:536-539](../../../ffmpeg/libavformat/mux.c#L536-L539) `init_pts(s)`
（[mux.c:428-469](../../../ffmpeg/libavformat/mux.c#L428-L469)）初始化 PTS 生成器。

`avformat_init_output`（[mux.c:491-510](../../../ffmpeg/libavformat/mux.c#L491-L510)）跑完 `init_muxer`
后设 `fci->initialized = 1`，再按 `of->init` 是否返回真决定 `AVSTREAM_INIT_IN_INIT_OUTPUT`(1) 或
`AVSTREAM_INIT_IN_WRITE_HEADER`(0)。**`of->init` 的返回值被当布尔用**：[mux.c:412-419](../../../ffmpeg/libavformat/mux.c#L412-L419)
`of->init(s) < 0` 才算失败，否则 `return ret == 0`——即 **init 返回 0 = "参数还没定，等
write_header"**。`mov_init`（[movenc.c:9780](../../../ffmpeg/libavformat/movenc.c#L9780)）与
`mpegts_init`（[mpegtsenc.c:1412](../../../ffmpeg/libavformat/mpegtsenc.c#L1412)）都返回 0。

**`of->write_header` 可以是 NULL**：[mpegtsenc.c:2558-2565](../../../ffmpeg/libavformat/mpegtsenc.c#L2558-L2565)
的 `ff_mpegts_muxer` 只有 `.init` 和 `.write_packet`。于是
[mux.c:523](../../../ffmpeg/libavformat/mux.c#L523) 整个头阶段被跳过——TS 的 PAT/PMT 是**懒发射**的，
靠 [mpegtsenc.c:1631](../../../ffmpeg/libavformat/mpegtsenc.c#L1631) 每写一个 PES 前调
`retransmit_si_info`。

### Step 6 — global header vs per-stream header

| 概念 | 标志 | 谁设置 | 谁消费 |
| --- | --- | --- | --- |
| 容器要"头里带参数集" | `AVFMT_GLOBALHEADER`（[avformat.h:499](../../../ffmpeg/libavformat/avformat.h#L499)） | muxer 在 `.p.flags` 写死 | **只有 fftools**（[ffmpeg_mux_init.c:1540-1541](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1540-L1541)） |
| 编码器把参数集放进 extradata | `AV_CODEC_FLAG_GLOBAL_HEADER` | 上面那行 `ost->enc->flags \|=` | 各 encoder |
| 头阶段真的写每流私有头 | 无统一标志 | muxer 的 `write_header` 自己循环 | 无 |

关键事实：**`AVFMT_GLOBALHEADER` 在 libavformat 内部没有任何消费点**。
`grep -rn AVFMT_GLOBALHEADER libavformat/` 除 `.p.flags =` 赋值、`avformat.h` 注释、
[whip.c:159](../../../ffmpeg/libavformat/whip.c#L159) 的一句注释外，没有读取它的代码。它唯一的作用
是把信息传给 fftools，由 fftools 打开编码器的 `AV_CODEC_FLAG_GLOBAL_HEADER`。**直接写 API 而不经
fftools 时，这个 flag 对你是纯信息量。**

per-stream header 的真实写法看 FLV：`flv_write_header`
（[flvenc.c:1083-1118](../../../ffmpeg/libavformat/flvenc.c#L1083-L1118)）在
[flvenc.c:1112-1114](../../../ffmpeg/libavformat/flvenc.c#L1112-L1114) 对每流调
`flv_write_codec_header`，把 AVCDecoderConfigurationRecord 当独立 tag 写进流里；中途换 extradata 时
[flvenc.c:1255-1265](../../../ffmpeg/libavformat/flvenc.c#L1255-L1265) 还会**重发** codec header。

### Step 7 — `AVFMT_NOFILE`：muxer 自己管 IO

标志定义 [avformat.h:490](../../../ffmpeg/libavformat/avformat.h#L490)，`pb` 契约在
[avformat.h:1441-1443](../../../ffmpeg/libavformat/avformat.h#L1441-L1443)：**AVFMT_NOFILE 时
`pb` 必须为 NULL**。segment 是标准样例：[segment.c:1126](../../../ffmpeg/libavformat/segment.c#L1126)
`.p.flags = AVFMT_NOFILE|AVFMT_GLOBALHEADER`。它在 `segment_mux_init`
（[segment.c:149-196](../../../ffmpeg/libavformat/segment.c#L149-L196)）里
`avformat_alloc_output_context2(&seg->avf, ...)` 造**子 muxer 上下文**，克隆流，再在
[segment.c:268](../../../ffmpeg/libavformat/segment.c#L268)
`s->io_open(s, &oc->pb, oc->url, AVIO_FLAG_WRITE, NULL)` 自己开子文件。

**反直觉点**：[segment.c:785-789](../../../ffmpeg/libavformat/segment.c#L785-L789) 会拒绝
`seg->oformat` 又是 NOFILE 的情况（如 `-f segment -segment_format hls`），报
`"format %s not supported."` + `AVERROR(EINVAL)`。**外层 NOFILE 不能再套 NOFILE。**
另外 `avformat_write_header` 只对"非 NOFILE 且有 pb"打 marker
（[mux.c:524-525](../../../ffmpeg/libavformat/mux.c#L524-L525)、
[mux.c:1305-1306](../../../ffmpeg/libavformat/mux.c#L1305-L1306)），NOFILE 的 muxer 拿不到
header/trailer 边界标记，只能自己调子 muxer 划界（[segment.c:282](../../../ffmpeg/libavformat/segment.c#L282)、
[segment.c:389](../../../ffmpeg/libavformat/segment.c#L389)）。

### Step 8 — 写包主链：`av_interleaved_write_frame` 的七层

`av_interleaved_write_frame`（[mux.c:1268-1281](../../../ffmpeg/libavformat/mux.c#L1268-L1281)）只有
十几行，重量全在被调方：

**① `write_packets_common`**（[mux.c:1196-1219](../../../ffmpeg/libavformat/mux.c#L1196-L1219)）：
`check_packet`（越界 / attachment 流拒绝，[mux.c:806-820](../../../ffmpeg/libavformat/mux.c#L806-L820)）
→ `prepare_input_packet` → `check_bitstream` → 有 bsfc 走 BSF 路径。
**② `prepare_input_packet`**（[mux.c:822-876](../../../ffmpeg/libavformat/mux.c#L822-L876)）：
`is_intra_only` 的流强制打 `AV_PKT_FLAG_KEY`（[mux.c:864-866](../../../ffmpeg/libavformat/mux.c#L864-L866)）；
空包补成 0 长度 refcounted 包以便 BSF 识别 EOS（[mux.c:868-873](../../../ffmpeg/libavformat/mux.c#L868-L873)）。
**③ `write_packet_common`**（[mux.c:1139-1161](../../../ffmpeg/libavformat/mux.c#L1139-L1161)）：
`guess_pkt_duration`（[mux.c:650-679](../../../ffmpeg/libavformat/mux.c#L650-L679)，`duration==0` 时按
avg_frame_rate / audio frame_size 反推）→ `compute_muxer_pkt_fields`
（[mux.c:551-646](../../../ffmpeg/libavformat/mux.c#L551-L646)，见坑 3）→ interleaved 分支要求
`dts != AV_NOPTS_VALUE`（[mux.c:1155-1156](../../../ffmpeg/libavformat/mux.c#L1155-L1156)）。
**④ `interleaved_write_packet`**（[mux.c:1120-1137](../../../ffmpeg/libavformat/mux.c#L1120-L1137)）：
`for(;;)` 循环，`fci->interleave_packet` 返回 1 = 吐出一个包 → `write_packet` + `av_packet_unref`。
**⑤ `ff_interleave_packet_per_dts`**（[mux.c:984-1064](../../../ffmpeg/libavformat/mux.c#L984-L1064)）：
新包经 `ff_interleave_add_packet`（[mux.c:880-952](../../../ffmpeg/libavformat/mux.c#L880-L952)）按
`interleave_compare_dts`（[mux.c:954-982](../../../ffmpeg/libavformat/mux.c#L954-L982)）插入链表，比较键是
`av_compare_ts(next->dts, st2->time_base, pkt->dts, st->time_base)`——**两边各用自己的 time_base，
所以不同流 time_base 不同也能正确排序**。放行（`flush=1`）的判据两处：
[mux.c:1012-1013](../../../ffmpeg/libavformat/mux.c#L1012-L1013) **所有**参与交织的流都已有包在队列
（每个流的"下一个 dts"都已知，可安全取队头）；[mux.c:1015-1049](../../../ffmpeg/libavformat/mux.c#L1015-L1049)
队头与各流队尾 dts 差超过 `max_interleave_delta`
（[avformat.h:1743](../../../ffmpeg/libavformat/avformat.h#L1743)，默认 10000000 µs = 10 s，
[options_table.h:95](../../../ffmpeg/libavformat/options_table.h#L95)）→ 强制放行，日志
`"forcing output"`（[mux.c:1042-1048](../../../ffmpeg/libavformat/mux.c#L1042-L1048)）。

**⑥ `write_packet`**（[mux.c:767-804](../../../ffmpeg/libavformat/mux.c#L767-L804)）：`output_ts_offset`
换算（[mux.c:776-783](../../../ffmpeg/libavformat/mux.c#L776-L783)）→ `handle_avoid_negative_ts`
（[mux.c:681-757](../../../ffmpeg/libavformat/mux.c#L681-L757)）→ `of->write_packet(s, pkt)`
（[mux.c:791](../../../ffmpeg/libavformat/mux.c#L791)）→ `flush_if_needed` → `st->nb_frames++`
（[mux.c:800-801](../../../ffmpeg/libavformat/mux.c#L800-L801)）。**⑦ muxer 回调**：
`mov_write_packet`（[movenc.c:8479](../../../ffmpeg/libavformat/movenc.c#L8479)）→
`mov_write_single_packet`（[movenc.c:8265](../../../ffmpeg/libavformat/movenc.c#L8265)）→ 各
`mov_write_*_tag` → `avio_write`（[aviobuf.c:206-226](../../../ffmpeg/libavformat/aviobuf.c#L206-L226)）。

### Step 9 — `av_write_frame` vs `av_interleaved_write_frame`

差别只在最后一个实参：[mux.c:1260](../../../ffmpeg/libavformat/mux.c#L1260) 传 `0`，
[mux.c:1273](../../../ffmpeg/libavformat/mux.c#L1273) 传 `1`，由此在
[mux.c:1154-1160](../../../ffmpeg/libavformat/mux.c#L1154-L1160) 分成"直接下发"与"进队列"两条路。

**为什么默认必须用 interleaved**：[avformat.h:2833-2837](../../../ffmpeg/libavformat/avformat.h#L2833-L2837)
直说 `av_write_frame` "passes the packet directly to the muxer, without any buffering or reordering.
The caller is responsible for correctly interleaving"。乱序的后果：MP4 的 chunk 布局按写入顺序生成，
同一 track 的样本散布全文件，seek 反复大幅跳跃（能播但体验差）；TS 的 PES 打包与 PCR 假定 dts 单调
（[mpegtsenc.c:2020-2023](../../../ffmpeg/libavformat/mpegtsenc.c#L2020-L2023) 只在首包锁 `first_pcr`），
乱序 dts 写出无法解码的流。`compute_muxer_pkt_fields` 也会拒：非 `AVFMT_TS_NONSTRICT` 且
`cur_dts >= pkt->dts` → `"non monotonically increasing dts"` + `AVERROR(EINVAL)`
（[mux.c:602-611](../../../ffmpeg/libavformat/mux.c#L602-L611)）。**隐藏差异是所有权**：interleaved 版**接管** packet（`av_packet_move_ref`，
[mux.c:901](../../../ffmpeg/libavformat/mux.c#L901)），失败也 unref
（[mux.c:1274-1275](../../../ffmpeg/libavformat/mux.c#L1274-L1275)）；非 interleaved 版**不接管**，只做
`data/size` 浅赋值 + `av_packet_copy_props` + `av_buffer_ref`
（[mux.c:1246-1257](../../../ffmpeg/libavformat/mux.c#L1246-L1257)），因为 `ff_write_chained`
要靠它回填字段（[mux.c:1396-1406](../../../ffmpeg/libavformat/mux.c#L1396-L1406)）。

### Step 10 — 时间基转换：`av_packet_rescale_ts`

[packet.c:539-547](../../../ffmpeg/libavcodec/packet.c#L539-L547) 全部内容就是三个 `av_rescale_q`：

```c
if (pkt->pts      != AV_NOPTS_VALUE) pkt->pts      = av_rescale_q(pkt->pts,      src_tb, dst_tb);
if (pkt->dts      != AV_NOPTS_VALUE) pkt->dts      = av_rescale_q(pkt->dts,      src_tb, dst_tb);
if (pkt->duration > 0)               pkt->duration = av_rescale_q(pkt->duration, src_tb, dst_tb);
```

`src_tb` 是**编码器/上游时间基**，`dst_tb` 必须是 `st->time_base`。**它不改 `pkt->time_base`**，
需要就自己赋。调用方模板（[ffmpeg_mux.c:159-160](../../../ffmpeg/fftools/ffmpeg_mux.c#L159-L160)）：
`av_packet_rescale_ts(pkt, pkt->time_base, ost->st->time_base); pkt->time_base = ost->st->time_base;`

### Step 11 — 收尾：`av_write_trailer`

[mux.c:1283-1327](../../../ffmpeg/libavformat/mux.c#L1283-L1327)，顺序有讲究：

① [mux.c:1289-1299](../../../ffmpeg/libavformat/mux.c#L1289-L1299) 对各流 BSF 做 flush，吐出残留包；
② [mux.c:1300-1302](../../../ffmpeg/libavformat/mux.c#L1300-L1302)
`interleaved_write_packet(s, pkt, 1/*flush*/, 0)`——**排空交织队列**（见坑 2）；③
[mux.c:1304-1310](../../../ffmpeg/libavformat/mux.c#L1304-L1310) 打 `AVIO_DATA_MARKER_TRAILER` →
调 `of->write_trailer(s)`；④ [mux.c:1312](../../../ffmpeg/libavformat/mux.c#L1312) `deinit_muxer`
（清 `initialized`）；⑤ [mux.c:1314-1315](../../../ffmpeg/libavformat/mux.c#L1314-L1315)
`avio_flush(s->pb)`；⑥ [mux.c:1318-1324](../../../ffmpeg/libavformat/mux.c#L1318-L1324) 释放
`priv_data` 与 `index_entries`。

### Step 12 — muxer 样例：MP4 的 moov 与 mdat

`mov_write_header`（[movenc.c:9783-9963](../../../ffmpeg/libavformat/movenc.c#L9783-L9963)）在
[movenc.c:9902](../../../ffmpeg/libavformat/movenc.c#L9902) 调 `mov_write_mdat_tag`
（[movenc.c:6644-6653](../../../ffmpeg/libavformat/movenc.c#L6644-L6653)），后者只写占位：

```c
avio_wb32(pb, 8);  ffio_wfourcc(pb, mov->mode == MODE_MOV ? "wide" : "free");
mov->mdat_pos = avio_tell(pb);
avio_wb32(pb, 0);  /* size placeholder */   ffio_wfourcc(pb, "mdat");
```

**mdat 的 size 字段此刻是 0**，`moov` 一个字节都还没写。真实内容全在 `mov_write_trailer`
（[movenc.c:10074-10225](../../../ffmpeg/libavformat/movenc.c#L10074-L10225)）里：

[movenc.c:10157-10158](../../../ffmpeg/libavformat/movenc.c#L10157-L10158) 用 `moov_pos = avio_tell(pb)`
记下 moov 该放的位置；[movenc.c:10159-10160](../../../ffmpeg/libavformat/movenc.c#L10159-L10160) 非 hybrid 时
`mov_write_mdat_size` 回填 mdat 长度（[movenc.c:10052-10072](../../../ffmpeg/libavformat/movenc.c#L10052-L10072)）；
[movenc.c:10162](../../../ffmpeg/libavformat/movenc.c#L10162) `avio_seek` 回到 moov 位置；
[movenc.c:10164-10188](../../../ffmpeg/libavformat/movenc.c#L10164-L10188) 三种情况：faststart 则
`shift_data` 搬移再重写；预留空间则写 moov 再补 `free`；否则就地 `mov_write_moov_tag`。

`mov_write_moov_tag`（[movenc.c:5734-5741](../../../ffmpeg/libavformat/movenc.c#L5734-L5741)）同样先
`avio_wb32(pb, 0)` 占位 + `moov`，最后 `update_size` 回填。**结论：MP4 的 moov——真正的样本索引
——只存在于 trailer 里。**

---

## 5. handoff 小节

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| `AVCodecParameters`（type/id/extradata/w/h/sample_rate…） | 容器头的 stream 描述（mp4 `stsd`、ts `PMT`） | `st->codecpar`（[avformat.h:793](../../../ffmpeg/libavformat/avformat.h#L793)） |
| **编码器时间基**下的 pts/dts/duration | **`AVStream.time_base`** 下的同名字段 | `av_packet_rescale_ts`（[packet.c:539-547](../../../ffmpeg/libavcodec/packet.c#L539-L547)） |
| 只设了 hint 的 `st->time_base` | muxer 覆写后的最终 `st->time_base` | [movenc.c:9686](../../../ffmpeg/libavformat/movenc.c#L9686)、[mpegtsenc.c:1250](../../../ffmpeg/libavformat/mpegtsenc.c#L1250) |
| `AVPacket`（data/size/flags/side_data） | muxer 回调入参 | `of->write_packet(s, pkt)`（[mux.c:791](../../../ffmpeg/libavformat/mux.c#L791)） |
| 单调递增的 dts | 交织队列的有序链表 | `ff_interleave_add_packet`（[mux.c:880](../../../ffmpeg/libavformat/mux.c#L880)） |
| `AV_PKT_DATA_NEW_EXTRADATA` side data | 流内重发的 codec header | [flvenc.c:1255-1265](../../../ffmpeg/libavformat/flvenc.c#L1255-L1265) |
| 队列中的包 + 头部占位符 | 完整可播文件（moov / mdat size / 索引） | `of->write_trailer(s)`（[mux.c:1307](../../../ffmpeg/libavformat/mux.c#L1307)） |
| muxer 的 `avio_write` 调用 | 协议层 `write_packet` 回调 | `flush_buffer`→`writeout`（[aviobuf.c:136-182](../../../ffmpeg/libavformat/aviobuf.c#L136-L182)） |

**H4 契约的落地形式**：`av_interleaved_write_frame` / `av_write_frame` **都不检查
`pkt->time_base`，也不做任何 enc_tb → stream_tb 换算**。全文 `grep -n time_base libavformat/mux.c`
只有 4 处 rescale，且都不是给调用方的包做转换：[mux.c:1187](../../../ffmpeg/libavformat/mux.c#L1187)
（BSF 输出→stream）、[mux.c:1392-1394](../../../ffmpeg/libavformat/mux.c#L1392-L1394)
（`ff_write_chained` 的 src→dst 流）、[mux.c:722-724](../../../ffmpeg/libavformat/mux.c#L722-L724)
（avoid_negative_ts 偏移）、[mux.c:777](../../../ffmpeg/libavformat/mux.c#L777)（`output_ts_offset`）。
**时间基转换是调用方的强制义务。**

---

## 6. 读源码时的坑

### 坑 1 — `avformat_write_header` 的返回值不是"0=成功"

文档说 retval 是 `AVSTREAM_INIT_IN_WRITE_HEADER`(0) 或 `AVSTREAM_INIT_IN_INIT_OUTPUT`(1)
（[avformat.h:2773-2774](../../../ffmpeg/libavformat/avformat.h#L2773-L2774)）。实现是
[mux.c:541](../../../ffmpeg/libavformat/mux.c#L541) `return streams_already_initialized;`——返回的是
**进入函数时**保存的 `fci->streams_initialized`（[mux.c:516](../../../ffmpeg/libavformat/mux.c#L516)），
不是本次 init 的结果。所以 `if (avformat_write_header(s, NULL) < 0) fail;` 是**唯一安全**写法；写成
`== 0` 会在 `avformat_init_output` 已提前调用过时误判失败（那时返回 1）。
[mux.h:80-86](../../../ffmpeg/libavformat/mux.h#L80-L86) 里 `write_packet` 也用 1 表"已 flush 完"
——这套 API 里 **1 是成功语义**。

### 坑 2 — `av_write_trailer` 不只是"写尾部"，它还会吐出还在队列里的包

[mux.c:1300-1302](../../../ffmpeg/libavformat/mux.c#L1300-L1302) 在调 `of->write_trailer` **之前**
先做一次 `interleaved_write_packet(..., flush=1, has_packet=0)`。而放行条件是"所有流都各有包在队列"
（[mux.c:1012-1013](../../../ffmpeg/libavformat/mux.c#L1012-L1013)）或 delta 超限
（[mux.c:1042-1048](../../../ffmpeg/libavformat/mux.c#L1042-L1048)），所以**流末尾总会有一批包卡在
`packet_buffer` 里**，只由 trailer 的 flush 放出。漏调 trailer 的后果因此是**双重**的：索引没写
**+** 最后一段媒体没写。

### 坑 3 — 时间戳校验的位置和你想的不一样，`prepare_input_packet` 里那段是死代码

[mux.c:825](../../../ffmpeg/libavformat/mux.c#L825) 的 `#if !FF_API_COMPUTE_PKT_FIELDS2` 包住了整个
"pts/dts 已设置、dts 单调、pts >= dts"的检查块（[mux.c:825-863](../../../ffmpeg/libavformat/mux.c#L825-L863)）。
而 `FF_API_COMPUTE_PKT_FIELDS2` 在 [version_major.h:44](../../../ffmpeg/libavformat/version_major.h#L44)
定义为 `(LIBAVFORMAT_VERSION_MAJOR < 64)`，当前 major 是 63
（[version_major.h:32](../../../ffmpeg/libavformat/version_major.h#L32)），所以
**`!FF_API_COMPUTE_PKT_FIELDS2` = 0，那段根本不参与编译**。真正生效的校验在 `compute_muxer_pkt_fields`（[mux.c:551-646](../../../ffmpeg/libavformat/mux.c#L551-L646)，
由 [mux.c:1149-1152](../../../ffmpeg/libavformat/mux.c#L1149-L1152) 调用），而且**宽松得多**：dts
单调检查（[mux.c:602-611](../../../ffmpeg/libavformat/mux.c#L602-L611)）放过了 `SUBTITLE` 和 `DATA`
类型，dts 缺失时还会用 `pts_buffer` 反推
（[mux.c:591-600](../../../ffmpeg/libavformat/mux.c#L591-L600)）。只看 `prepare_input_packet` 会得出
"字幕流也要求严格单调"的错误结论。

### 坑 4 — `flush_packets` 默认 `-1` 不是"不 flush"，而是"按协议决定"

[mux.c:471-479](../../../ffmpeg/libavformat/mux.c#L471-L479)：`flush_packets == 1` 或
`AVFMT_FLAG_FLUSH_PACKETS` 时直接 `avio_flush(s->pb)`；否则若 `flush_packets` 非 0 且非 NOFILE，发一个
`AVIO_DATA_MARKER_FLUSH_POINT` 标记。默认 `-1`（[options_table.h:92](../../../ffmpeg/libavformat/options_table.h#L92)）。`-1 == 1` 是假，
但 `-1` 在 C 里是**真值**，所以走第二个分支发 `FLUSH_POINT` 标记。标记是否真 flush 取决于
`min_packet_size`（[aviobuf.c:464-471](../../../ffmpeg/libavformat/aviobuf.c#L464-L471)）：
`if (s->buf_ptr - s->buffer >= s->min_packet_size) avio_flush(s);`

**普通文件**下 `min_packet_size = max_packet_size = 262144`
（[file.c:333-344](../../../ffmpeg/libavformat/file.c#L333-L344)），32 KB 默认缓冲永远填不满 →
**默认根本不 flush**，这就是落盘吞吐高的原因；**管道/网络/`is_streamed`** 下
`min_packet_size = 0` → **每个包都真 flush**；显式 `-flush_packets 1` 才是无条件 `avio_flush`，
用于低延迟推流。所以"默认被 flush 拖慢"和"默认攒着不发"两种说法都能在特定场景成立，取决于输出是否 seekable。

### 坑 5 — 单流时根本没有 interleave 队列

[mux.c:376-380](../../../ffmpeg/libavformat/mux.c#L376-L380)：先取 `of->interleave_packet`，为空则按
`fci->nb_interleaved_streams > 1` 在 `ff_interleave_packet_per_dts` 与
`ff_interleave_packet_passthrough` 之间二选一。单流走 `ff_interleave_packet_passthrough`（[mux.c:1066-1070](../../../ffmpeg/libavformat/mux.c#L1066-L1070)，
就一句 `return has_packet;`）——**包立即下发，零缓冲**。这解释了单流 ts 没有 10 秒延迟，以及单流
不怕 `max_interleave_delta`。`nb_interleaved_streams` 统计时
（[mux.c:334-336](../../../ffmpeg/libavformat/mux.c#L334-L336)）**排除了 attachment 流和 SMPTE 2038
流**，所以"1 视频 + 1 附件字幕"仍算单流、仍 passthrough。

### 坑 6 — muxer 会在 write_header 里改掉你的 `st->time_base`

[avformat.h:802-807](../../../ffmpeg/libavformat/avformat.h#L802-L807) 已警告。具体：`mov_init`
在 [movenc.c:9686](../../../ffmpeg/libavformat/movenc.c#L9686) 无条件执行
`avpriv_set_pts_info(st, 64, 1, track->timescale)`（视频常见 1/15360、1/30000，音频
1/sample_rate）；`mpegts_init` 在 [mpegtsenc.c:1250](../../../ffmpeg/libavformat/mpegtsenc.c#L1250)
强制 `1/90000`。正确顺序是：**先 `avformat_write_header`，再读 `st->time_base`，再 rescale**。反过来不会报错，只会
写出系统性偏移的时间戳——文件能播，只是时间轴错了，最难查。`mov_write_single_packet` 里还有
`av_assert0(st->time_base.num == 1)`（[movenc.c:8457](../../../ffmpeg/libavformat/movenc.c#L8457)），
给这个契约加了道硬闸。

---

## 7. 「漏调 `av_write_trailer` 会得到什么损坏的文件？」

### 具体容器：MP4 / MOV

非 fragment、非 `empty_moov`、非 `faststart` 的普通 `.mp4`，`mov_write_header` 只写了 `ftyp` +
`mdat` 头（size 占位 0），**`moov` 一个字节都没有**——全部样本索引
（`stbl`/`stco`/`stsz`/`stts`/`stss`）都在 `mov_write_trailer` 的 `mov_write_moov_tag` 里生成
（[movenc.c:10185-10188](../../../ffmpeg/libavformat/movenc.c#L10185-L10188)）。漏调 trailer 后：

| 部分 | 状态 |
| --- | --- |
| `ftyp` | 正常 |
| `mdat` 的 size 字段 | **0**（占位符没回填，[movenc.c:6650](../../../ffmpeg/libavformat/movenc.c#L6650)） |
| `moov` | **完全缺失** |
| 媒体数据 | 在，但没人知道它在哪、有多少、什么时长 |

demuxer 的反应是硬失败（[mov.c:13627-13629](../../../ffmpeg/libavformat/mov.c#L13627-L13629)）：

```c
if (!mov->found_moov && !mov->found_iloc && !mov->found_iinf) {
    av_log(s, AV_LOG_ERROR, "moov atom not found\n");   return AVERROR_INVALIDDATA;
}
```

`avformat_open_input` 直接错误返回，**一个字节都读不出来**。这不是"部分损坏"而是**整个文件不可读**
——即使 mdat 里的 H.264 数据完整无缺；恢复只能靠外部工具扫描 NAL startcode 重建。

### 第二个例子：FLV（损坏轻，但同样不对）

`flv_write_trailer`（[flvenc.c:1120-1208](../../../ffmpeg/libavformat/flvenc.c#L1120-L1208)）回填三处
写在头里的占位符：`duration`（头里是猜测值
[flvenc.c:331-335](../../../ffmpeg/libavformat/flvenc.c#L331-L335)，真实值在
[flvenc.c:1194-1198](../../../ffmpeg/libavformat/flvenc.c#L1194-L1198) 回填）、`filesize`（头里占位 0
[flvenc.c:412-415](../../../ffmpeg/libavformat/flvenc.c#L412-L415)，在
[flvenc.c:1199-1203](../../../ffmpeg/libavformat/flvenc.c#L1199-L1203) 回填）、视频 EOS tag
（[flvenc.c:1171-1182](../../../ffmpeg/libavformat/flvenc.c#L1171-L1182)）。

漏调的 FLV **仍然能播**（FLV tag 自带长度，可顺序解析），但 metadata 里 `filesize=0`、`duration`
是错的，进度条和时长显示都不对，末尾也没有 EOS。这就是"轻损坏"——能播，但索引/元信息全是谎话。

### 为什么 `av_write_trailer` 之后还要 `avio_closep`

`av_write_trailer` 只 `avio_flush`（[mux.c:1314-1315](../../../ffmpeg/libavformat/mux.c#L1314-L1315)），
**不关文件**。真正的 `close(2)` 在 `avio_close`
（[avio.c:692-723](../../../ffmpeg/libavformat/avio.c#L692-L723)，开头还有一次 `avio_flush`）。
完整收尾是三步：`av_write_trailer(s)`（队列排空 + moov + avio_flush）→ `avio_closep(&s->pb)`
（flush + close(2)）→ `avformat_free_context(s)`（释放 priv_data / streams）。只调前者而漏
`avio_closep`：进程正常退出时内核会兜底 flush，但若缓冲里还有未写出的字节且进程
异常终止，尾部照样丢。
