---
doc_id: 02-demux-and-io
title: 解复用与 I/O 层：从 URL 到 AVPacket（URLProtocol / AVIOContext / AVFormatContext 三层与 probe 机制）
owner: format-demux
status: done
confidence: high
generated_at: 2026-12-14
---

# 解复用与 I/O 层：从 URL 到 AVPacket

## 1. 一句话定位

讲清 **URL/本地文件如何变成一帧帧 `AVPacket`**：三层 I/O 抽象（`URLProtocol` → `AVIOContext` → `AVFormatContext`）、`avformat_open_input` 的 probe 打分、`avformat_find_stream_info` 的预读与 `codecpar` 补全、`av_read_frame` 的 read/parse 双队列主循环、时间基三角与 seek 回调。

**不讲**：解码细节（`avcodec_send_packet` 之后）、mux 对称流程（仅在 [mux.c:95](../../../ffmpeg/libavformat/mux.c#L95) 对比提及）、`AVPacket` 引用计数语义（见 `01-avutil-core`）、具体协议实现。

---

## 2. 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant App
    participant Fmt as AVFormatContext
    participant AVIO as AVIOContext
    participant UC as URLContext
    participant Prot as URLProtocol
    participant DMX as demuxer (mov)

    App->>Fmt: avformat_open_input(&s, url, NULL, &opts)
    Fmt->>AVIO: io_open_default → ffio_open_whitelist2
    AVIO->>UC: url_open_whitelist → url_find_protocol 选协议
    UC->>Prot: url_open2 / url_open
    AVIO->>AVIO: ffio_fdopen → avio_alloc_context(buffer, ffurl_read2…)
    Fmt->>AVIO: av_probe_input_buffer2(pb)
    AVIO->>Prot: avio_read → fill_buffer → ffurl_read2
    Fmt->>DMX: 各 read_probe 打分 → iformat
    Fmt->>DMX: read_header() → 建 AVStream / 填 codecpar

    App->>Fmt: avformat_find_stream_info()
    loop 直到 parameters 齐 或 超 probesize/analyzeduration
        Fmt->>DMX: read_frame_internal → ff_read_packet → read_packet()
        DMX-->>Fmt: AVPacket（stream time_base）
        Fmt->>Fmt: 存 packet_buffer + try_decode_frame 补参数
    end

    App->>Fmt: av_read_frame(&pkt)
    Fmt->>Fmt: 先取 packet_buffer，再 read_frame_internal
    Fmt->>DMX: read_packet()
    Fmt->>Fmt: parse_packet → parse_queue → 输出
    Fmt-->>App: AVPacket（pts/dts 为 AVStream.time_base 单位）
```

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `URLProtocol` | [url.h:54](../../../ffmpeg/libavformat/url.h#L54) | 协议**函数表**，无状态全局实例；extern 声明 [protocols.c:27-83](../../../ffmpeg/libavformat/protocols.c#L27-L83)，构建期生成的 `protocol_list.c` 在 [protocols.c:85](../../../ffmpeg/libavformat/protocols.c#L85) 被 include 成 `url_protocols[]` |
| `URLContext` | [url.h:35](../../../ffmpeg/libavformat/url.h#L35) | 一次已打开的连接实例（`priv_data`、`is_streamed`、`max_packet_size`） |
| `AVIOContext` | [avio.h:160](../../../ffmpeg/libavformat/avio.h#L160) | 带缓冲的字节流；`read_packet` [avio.h:234](../../../ffmpeg/libavformat/avio.h#L234)、`seek` [avio.h:236](../../../ffmpeg/libavformat/avio.h#L236) |
| `AVInputFormat` | [avformat.h:567](../../../ffmpeg/libavformat/avformat.h#L567) | demuxer 公开函数表（`extensions`/`mime_type` 等探测线索） |
| `FFInputFormat` | [demux.h:73](../../../ffmpeg/libavformat/demux.h#L73) | 内部扩展，**真正的回调在这**：`read_probe` [demux.h:108](../../../ffmpeg/libavformat/demux.h#L108)、`read_header` [demux.h:115](../../../ffmpeg/libavformat/demux.h#L115)、`read_packet` [demux.h:125](../../../ffmpeg/libavformat/demux.h#L125)、`read_seek` [demux.h:141](../../../ffmpeg/libavformat/demux.h#L141) |
| `AVFormatContext` | [avformat.h:1403](../../../ffmpeg/libavformat/avformat.h#L1403) | 总上下文；`pb` [avformat.h:1445](../../../ffmpeg/libavformat/avformat.h#L1445)、`nb_streams` [avformat.h:1459](../../../ffmpeg/libavformat/avformat.h#L1459)、`streams` [avformat.h:1471](../../../ffmpeg/libavformat/avformat.h#L1471)、`probesize` [avformat.h:1603](../../../ffmpeg/libavformat/avformat.h#L1603)、`max_analyze_duration` [avformat.h:1611](../../../ffmpeg/libavformat/avformat.h#L1611) |
| `FFFormatContext` | [internal.h:66](../../../ffmpeg/libavformat/internal.h#L66) | 内部扩展；`packet_buffer` [internal.h:88](../../../ffmpeg/libavformat/internal.h#L88)、`data_offset` [internal.h:91](../../../ffmpeg/libavformat/internal.h#L91) |
| `FormatContextInternal` | [avformat_internal.h:33](../../../ffmpeg/libavformat/avformat_internal.h#L33) | 再包一层，解复用队列在匿名 union 内：`raw_packet_buffer` [avformat_internal.h:75](../../../ffmpeg/libavformat/avformat_internal.h#L75)、`parse_queue` [avformat_internal.h:85](../../../ffmpeg/libavformat/avformat_internal.h#L85) |
| `FFStream` | [internal.h:158](../../../ffmpeg/libavformat/internal.h#L158) | `AVStream` 内部扩展；`avctx` [internal.h:186](../../../ffmpeg/libavformat/internal.h#L186)、`avctx_inited` [internal.h:190](../../../ffmpeg/libavformat/internal.h#L190) |
| `AVStream` | [avformat.h:770](../../../ffmpeg/libavformat/avformat.h#L770) | `codecpar` [avformat.h:793](../../../ffmpeg/libavformat/avformat.h#L793)、`time_base` [avformat.h:809](../../../ffmpeg/libavformat/avformat.h#L809) |
| `AVCodecParameters` | [codec_par.h:49](../../../ffmpeg/libavcodec/codec_par.h#L49) | 参数快照：`width` [codec_par.h:143](../../../ffmpeg/libavcodec/codec_par.h#L143)、`height` [codec_par.h:150](../../../ffmpeg/libavcodec/codec_par.h#L150)、`ch_layout` [codec_par.h:207](../../../ffmpeg/libavcodec/codec_par.h#L207)、`sample_rate` [codec_par.h:213](../../../ffmpeg/libavcodec/codec_par.h#L213) |
| `AVPacket` | [packet.h:587](../../../ffmpeg/libavcodec/packet.h#L587) | 交付物；`pts` [packet.h:603](../../../ffmpeg/libavcodec/packet.h#L603) / `dts` [packet.h:609](../../../ffmpeg/libavcodec/packet.h#L609) 单位是 **`AVStream.time_base`** |

---

## 4. 逐步走查

### 步骤 1：三层自下而上搭起来

选协议（`URLProtocol`，静态）→ 打开连接（`URLContext`，含 fd/socket）→ 包缓冲（`AVIOContext`）→ probe 出 `FFInputFormat` → `read_header` 建 `AVStream`。

demuxer **永远见不到 `URLContext`**，只调 `avio_read`/`avio_seek`。所以自定义 IO 只需塞一个 `AVIOContext`，不必碰协议层。

### 步骤 2：`avio_open2` 如何按协议名选 protocol

`avformat_open_input` 自己不开文件，走 `s->io_open` 指针：`io_open_default` [options.c:141](../../../ffmpeg/libavformat/options.c#L141) 在 [options.c:178](../../../ffmpeg/libavformat/options.c#L178) 被绑定 → 调 `ffio_open_whitelist2` [avio.c:537](../../../ffmpeg/libavformat/avio.c#L537) → `url_open_whitelist` [avio.c:403](../../../ffmpeg/libavformat/avio.c#L403) + `ffio_fdopen` [avio.c:476](../../../ffmpeg/libavformat/avio.c#L476)。

`avio_open2` [avio.c:567](../../../ffmpeg/libavformat/avio.c#L567) 只是 `ffio_open_whitelist(..., NULL, NULL)` 的薄壳（白名单为空）——**与 `avformat_open_input` 是同一条实现**，区别只是后者传了 `protocol_whitelist/blacklist`。

协议选择在 `url_find_protocol` [avio.c:319](../../../ffmpeg/libavformat/avio.c#L319)：

```c
size_t proto_len = strspn(filename, URL_SCHEME_CHARS);
if (filename[proto_len] != ':' && ... || is_dos_path(filename))
    strcpy(proto_str, "file");
```

- **没有 `scheme:` 就默认 `file`**，不报错。`C:\a.mkv` 由 `is_dos_path` 兜住。
- **支持嵌套 scheme**：取 `+` 前部分作 `proto_nested` [avio.c:334-336](../../../ffmpeg/libavformat/avio.c#L334-L336)，故 `crypto+file:` 选到 `crypto`。
- 找不到返回 `AVERROR_PROTOCOL_NOT_FOUND` [avio.c:373](../../../ffmpeg/libavformat/avio.c#L373)；https/tls 缺失时额外警告 [avio.c:354-358](../../../ffmpeg/libavformat/avio.c#L354-L358)。

### 步骤 3：`aviobuf.c` 的缓冲区与 `read_packet` 回调

`ffio_fdopen` 定 buffer 大小 [avio.c:482-493](../../../ffmpeg/libavformat/avio.c#L482-L493)：有 `max_packet_size` 就取它；网络只读用 `NETWORK_IO_BUFFER_SIZE`=262144 [avio.c:41](../../../ffmpeg/libavformat/avio.c#L41)；本地用 `IO_BUFFER_SIZE`=32768 [avio.c:40](../../../ffmpeg/libavformat/avio.c#L40)；只读且 `is_streamed` 再乘 2。

`avio_alloc_context` [avio.c:499](../../../ffmpeg/libavformat/avio.c#L499) 挂上 `ffurl_read2`/`ffurl_write2`/`ffurl_seek2`，`opaque` 即 `URLContext`。读路径可逐跳追到底：

```
avio_read (aviobuf.c:620) → fill_buffer (aviobuf.c:514)
  → read_packet_wrapper (aviobuf.c:501)
    → s->read_packet(s->opaque, buf, len)      # = ffurl_read2
      → retry_transfer_wrapper (avio.c:579)
        → h->prot->url_read(h, buf, size)      # 协议实现
```

`read_packet_wrapper` [aviobuf.c:501-509](../../../ffmpeg/libavformat/aviobuf.c#L501-L509) 只做两件事：无 `read_packet` 返回 `EINVAL`，以及 `av_assert2(ret || s->max_packet_size)`。**这就是自定义 IO 的全部契约**。

`retry_transfer_wrapper` [avio.c:579-622](../../../ffmpeg/libavformat/avio.c#L579-L622) 处理 `EINTR`（continue）、`EAGAIN`（前 5 次快重试，之后 `av_usleep(1000)` 并按 `rw_timeout` 判超时）、`AVERROR_EOF`（`len>0` 先返回已读字节）。**协议可以"读一点就返回"，凑够 size 是这一层的责任**——这是"协议要阻塞读满"这个误解的来源。

### 步骤 4：`avformat_open_input` 与 probe 机制

骨架 [demux.c:231](../../../ffmpeg/libavformat/demux.c#L231)：分配上下文 [demux.c:241](../../../ffmpeg/libavformat/demux.c#L241)；调用方已给 `pb` 则置 `AVFMT_FLAG_CUSTOM_IO` [demux.c:255-256](../../../ffmpeg/libavformat/demux.c#L255-L256)；`init_input` 返回 **probe score** 存入 `s->probe_score` [demux.c:266-268](../../../ffmpeg/libavformat/demux.c#L266-L268)；`avio_skip(skip_initial_bytes)` [demux.c:292](../../../ffmpeg/libavformat/demux.c#L292)；按 `priv_data_size` 分配私有数据并套 options [demux.c:305-316](../../../ffmpeg/libavformat/demux.c#L305-L316)；ID3v2 预读 [demux.c:320](../../../ffmpeg/libavformat/demux.c#L320)；`read_header` [demux.c:322-327](../../../ffmpeg/libavformat/demux.c#L322-L327)；记 `data_offset` [demux.c:350-351](../../../ffmpeg/libavformat/demux.c#L350-L351)；`update_stream_avctx` [demux.c:355](../../../ffmpeg/libavformat/demux.c#L355)。

`init_input` [demux.c:158](../../../ffmpeg/libavformat/demux.c#L158) 四条分支决定 probe 花费：

1. [demux.c:165-174](../../../ffmpeg/libavformat/demux.c#L165-L174)：给了 `pb` → 若同时给 `fmt` 且是 `AVFMT_NOFILE` 则警告"自定义 IO 无意义"返回 0，否则 `av_probe_input_buffer2`。**不打开任何文件。**
2. [demux.c:176-178](../../../ffmpeg/libavformat/demux.c#L176-L178)：`AVFMT_NOFILE` 或能从**纯文件名**猜（`pd.buf = NULL`）——此时 score 至多 `AVPROBE_SCORE_EXTENSION`=50，纯靠扩展名。
3. [demux.c:180-181](../../../ffmpeg/libavformat/demux.c#L180-L181)：`io_open` 打开 `s->pb`。
4. [demux.c:183-186](../../../ffmpeg/libavformat/demux.c#L183-L186)：已强制 `fmt` 返回 0，否则 `av_probe_input_buffer2(..., s->format_probesize)`。

**score 怎么算**——`av_probe_input_buffer2` [format.c:270](../../../ffmpeg/libavformat/format.c#L270)：

- `probe_size` 从 `PROBE_BUF_MIN`=2048 [internal.h:35](../../../ffmpeg/libavformat/internal.h#L35) 倍增，上限 `formatprobesize`（默认 `PROBE_BUF_MAX`=1MB [internal.h:36](../../../ffmpeg/libavformat/internal.h#L36)，选项 [options_table.h:40](../../../ffmpeg/libavformat/options_table.h#L40)），循环 [format.c:303-305](../../../ffmpeg/libavformat/format.c#L303-L305)。
- **每轮有 score 地板** [format.c:306](../../../ffmpeg/libavformat/format.c#L306)：`score = probe_size < max_probe_size ? AVPROBE_SCORE_RETRY : 0`，而 `AVPROBE_SCORE_RETRY` = 100/4 = 25 [avformat.h:480](../../../ffmpeg/libavformat/avformat.h#L480)。即"还有增长空间时 25 分也算可能，先认下"；最后一轮地板变 0，必须靠真实得分。**这就是短文件也能识别的原因。**
- 打分器 `probe_input_format_internal` [format.c:157](../../../ffmpeg/libavformat/format.c#L157) 遍历所有 demuxer [format.c:192-199](../../../ffmpeg/libavformat/format.c#L192-L199)：

```c
while ((fmt1 = av_demuxer_iterate(&i))) {
    if (fmt1->flags & AVFMT_EXPERIMENTAL) continue;
    if (!is_opened == !(fmt1->flags & AVFMT_NOFILE) && strcmp(fmt1->name, "image2"))
        continue;                 // is_opened 与 AVFMT_NOFILE 必须匹配
    score = ffifmt(fmt1)->read_probe(&lpd);
```

  双向约束：`is_opened=1` 只允许非 `AVFMT_NOFILE` 格式参与，`is_opened=0` 反之，`image2` 特赦。
- **叠分项**：扩展名 `FFMAX(score,1)`，ID3 超窗时给到 50 [format.c:208-221](../../../ffmpeg/libavformat/format.c#L208-L221)；无 `read_probe` 的格式直接 50 [format.c:222-225](../../../ffmpeg/libavformat/format.c#L222-L225)；MIME `+= AVPROBE_SCORE_MIME_BONUS`=30，上限 100 [format.c:226-231](../../../ffmpeg/libavformat/format.c#L226-L231)。
- `read_probe` 返回 `AVERROR(EAGAIN)` = "别让别人抢，给我更多字节"，置 `undecided` 并强制再长一轮 [format.c:200-205](../../../ffmpeg/libavformat/format.c#L200-L205) + [format.c:335-336](../../../ffmpeg/libavformat/format.c#L335-L336)。
- **平局即弃权**：`score > score_max` 才换人，`==` 时 `fmt = NULL` [format.c:232-236](../../../ffmpeg/libavformat/format.c#L232-L236)；只有 `score_new > score` 才采纳 [format.c:337-340](../../../ffmpeg/libavformat/format.c#L337-L340)。所以打平 → 本轮无赢家 → 继续翻倍读。
- 最终 ≤25 分打 "misdetection possible" 警告 [format.c:344-345](../../../ffmpeg/libavformat/format.c#L344-L345)；仍无赢家则 `AVERROR_INVALIDDATA` [format.c:360-361](../../../ffmpeg/libavformat/format.c#L360-L361)。
- 收尾 `ffio_rewind_with_probe_data` [format.c:365-368](../../../ffmpeg/libavformat/format.c#L365-L368) 把读掉的字节**塞回 AVIO 缓冲**（[aviobuf.c:1122](../../../ffmpeg/libavformat/aviobuf.c#L1122)），注释明写 "Rewind. Reuse probe buffer to avoid seeking."——**不可 seek 流也能回退**。

样例 `mov_probe` [mov.c:11624](../../../ffmpeg/libavformat/mov.c#L11624)：扫 box 链，遇 `moov/mdat/ftyp/pnot/udta` 给 `AVPROBE_SCORE_MAX` [mov.c:11653-11669](../../../ffmpeg/libavformat/mov.c#L11653-L11669)；`ediw/wide/free/junk/pict` 这种常见词只给 `MAX-5` [mov.c:11676](../../../ffmpeg/libavformat/mov.c#L11676)；只有 `skip/uuid/prfl` 时给 50 [mov.c:11685](../../../ffmpeg/libavformat/mov.c#L11685)。最妙的是末尾**反悔逻辑** [mov.c:11692-11713](../../../ffmpeg/libavformat/mov.c#L11692-L11713)：即使满分，只要在 `moov` 里扫到 `hdlr`+`mhlr`+`MPEG`，说明是 **MOV 封装的 MPEG-PS**，主动 `return 5` 逼外层扩大窗口好让 `mpegps_probe` 赢。

### 步骤 5：为什么扩展名不可信

三条可查证据：① 头文件自己写了 [avformat.h:590-593](../../../ffmpeg/libavformat/avformat.h#L590-L593) "You should usually not use extension format guessing because it is not reliable enough"；② 扩展名最多把分数补到 50，内容探测能到 100——`FFMAX(score, 1)` / `FFMAX(score, 50)` 是**下界补足**而非加分 [format.c:208-225](../../../ffmpeg/libavformat/format.c#L208-L225)；③ 反例就在 mov 自己身上：`.mov` 可能是 MOV-packed MPEG-PS，`mov_probe` 主动降分 [mov.c:11707](../../../ffmpeg/libavformat/mov.c#L11707)。

只靠扩展名决定的场合是**步骤 4 的第 2 条分支**（`AVFMT_NOFILE`，没有 `pb` 可读），那时上限就是 50。

### 步骤 6：`avformat_find_stream_info` 为什么要预读

因为容器头常常没有解码参数。`has_codec_parameters` [demux.c:2313](../../../ffmpeg/libavformat/demux.c#L2313) 逐项卡：`codec_id` [demux.c:2324-2326](../../../ffmpeg/libavformat/demux.c#L2324-L2326)、固定帧长 codec 的 `frame_size` [demux.c:2329-2330](../../../ffmpeg/libavformat/demux.c#L2329-L2330)、`sample_fmt` [demux.c:2331-2333](../../../ffmpeg/libavformat/demux.c#L2331-L2333)、**`sample_rate`** [demux.c:2334-2335](../../../ffmpeg/libavformat/demux.c#L2334-L2335)、**`ch_layout.nb_channels`** [demux.c:2336-2337](../../../ffmpeg/libavformat/demux.c#L2336-L2337)、**`width`** [demux.c:2342-2343](../../../ffmpeg/libavformat/demux.c#L2342-L2343)、`pix_fmt` [demux.c:2344-2345](../../../ffmpeg/libavformat/demux.c#L2344-L2345)。

`sample_rate`/`ch_layout`/`width`/`pix_fmt` **只有解码器吃到一帧才知道**（AAC 的 ASC 缺采样率、H.264 等 SPS、MPEG-4 要解一帧），所以分两步：先**只开解码器**不喂数据 [demux.c:2924-2930](../../../ffmpeg/libavformat/demux.c#L2924-L2930)；不够就边读边解，主循环 [demux.c:2936](../../../ffmpeg/libavformat/demux.c#L2936) 每包调 `try_decode_frame` [demux.c:3181-3182](../../../ffmpeg/libavformat/demux.c#L3181-L3182)，它默认 `threads=1`、`lowres=0`（H.264 多线程不解 SPS/PPS 进 extradata，[demux.c:2911-2917](../../../ffmpeg/libavformat/demux.c#L2911-L2917)）。

四种退出：全齐 [demux.c:3001-3011](../../../ffmpeg/libavformat/demux.c#L3001-L3011)；超 `probesize` [demux.c:3014-3030](../../../ffmpeg/libavformat/demux.c#L3014-L3030)（并对帧数不够估帧率的视频流警告）；超时长 [demux.c:3132-3138](../../../ffmpeg/libavformat/demux.c#L3132-L3138)；EOF [demux.c:3042-3046](../../../ffmpeg/libavformat/demux.c#L3042-L3046)。默认时长：无头 5s、字幕 30s、`flv` 90s、`mpeg/mpegts` 7s [demux.c:2862-2870](../../../ffmpeg/libavformat/demux.c#L2862-L2870)；`probesize` 默认 5,000,000 字节 [options_table.h:39](../../../ffmpeg/libavformat/options_table.h#L39)。

两个相关副作用：**建通用索引**（`AVFMT_GENERIC_INDEX` + keyframe → `av_add_index_entry`，[demux.c:1689-1694](../../../ffmpeg/libavformat/demux.c#L1689-L1694)、[demux.c:1894-1897](../../../ffmpeg/libavformat/demux.c#L1894-L1897)）；**估时长/帧率** `estimate_timings` [demux.c:3346-3347](../../../ffmpeg/libavformat/demux.c#L3346-L3347)。

### 步骤 7：`av_read_frame` 的主循环

三层队列，顺序不能乱：

| 队列 | 谁写 | 谁读 | 作用 |
| --- | --- | --- | --- |
| `raw_packet_buffer` | [demux.c:629](../../../ffmpeg/libavformat/demux.c#L629) | [demux.c:676](../../../ffmpeg/libavformat/demux.c#L676) | codec 未定时的原始包 |
| `parse_queue` | [demux.c:1479](../../../ffmpeg/libavformat/demux.c#L1479) | [demux.c:1729](../../../ffmpeg/libavformat/demux.c#L1729) | parser 切出的帧 |
| `packet_buffer` | [demux.c:1884](../../../ffmpeg/libavformat/demux.c#L1884) / [demux.c:3049](../../../ffmpeg/libavformat/demux.c#L3049) | [demux.c:1822](../../../ffmpeg/libavformat/demux.c#L1822) | GENPTS 重排 + find_stream_info 留底 |

调用链：

```
av_read_frame (demux.c:1812)
  ├─ 无 GENPTS：packet_buffer 有货先取，否则 read_frame_internal  (1820-1826)
  └─ 有 GENPTS：进 1829 的 for(;;)，为让 pts 能被后续 dts 反推而暂存

read_frame_internal (demux.c:1558)
  └─ ff_read_packet (demux.c:652)
       ├─ raw_packet_buffer 有货 → probe_codec 收尾 → 取出      (668-680)
       ├─ read_packet() 回调                                  (682)
       │    ├─ FFERROR_REDO → continue（"我吃掉了垃圾数据"）    (689-690)
       │    └─ 其它 <0 → 还有缓存包则先冲刷 probe 再 continue    (691-701)
       ├─ av_packet_make_refcounted                          (704)
       └─ handle_new_packet (demux.c:600)                    (710)
            ├─ CORRUPT + DISCARD_CORRUPT → 丢弃               (610-619)
            ├─ update_timestamps (624 → 568)
            ├─ 无需 probe 且无积压 → passthrough 返回 0        (626-627)
            └─ 否则入 raw_packet_buffer → probe_codec → 返回 1 (629-642)
```

**返回值三态是核心设计**：`0`=包已给你、`1`=包我扣下了、`<0`=错误；在 [demux.c:710-712](../../../ffmpeg/libavformat/demux.c#L710-L712) 翻成"`err <= 0` 就 return，否则继续循环"。

解析在 `read_frame_internal` 分岔 [demux.c:1686-1708](../../../ffmpeg/libavformat/demux.c#L1686-L1708)：不需要 parser → 补 `compute_pkt_fields` 后**原包直接输出**；需要且没被 `AVDISCARD_ALL` → `parse_packet` [demux.c:1697](../../../ffmpeg/libavformat/demux.c#L1697)，并把 parser 反推的 `sample_rate/bit_rate/ch_layout/codec_id` **回写 `st->codecpar`** [demux.c:1699-1704](../../../ffmpeg/libavformat/demux.c#L1699-L1704)。

`parse_packet` [demux.c:1337](../../../ffmpeg/libavformat/demux.c#L1337) 是"喂一段、切一帧、循环"的循环 [demux.c:1375-1417](../../../ffmpeg/libavformat/demux.c#L1375-L1417)，切分在 `parse_packet_data` [demux.c:1298](../../../ffmpeg/libavformat/demux.c#L1298)：

```c
*len = av_parser_parse2(parser, sti->avctx, &out_pkt->data, &out_pkt->size,
                        data, size, pkt->pts, pkt->dts, pkt->pos);
```

出帧后 `pts/dts/pos` **从 parser 拿而非原包** [demux.c:1459](../../../ffmpeg/libavformat/demux.c#L1459)，因为 parser 才知道这一帧在原包里的真实时间戳。音频 `duration` 用 `parser->duration`（采样数）从 `1/sample_rate` 换成 `st->time_base` [demux.c:1443-1450](../../../ffmpeg/libavformat/demux.c#L1443-L1450)。

#### 样例：`mov_read_packet` 怎么把 sample table 变成 AVPacket

`mov_read_packet` [mov.c:14096](../../../ffmpeg/libavformat/mov.c#L14096) 与上面流程图不同——它**不顺序读**，而是每包一次 seek：

| 行 | 动作 |
| --- | --- |
| [mov.c:14108](../../../ffmpeg/libavformat/mov.c#L14108) | `if (s->pb->pos == 0)` —— 位置回到 0 说明是 fragment 模式的新 root，丢弃旧 fragment index 并 `mov_switch_root` |
| [mov.c:14145](../../../ffmpeg/libavformat/mov.c#L14145) | `sample = mov_find_next_sample(s, &st)` —— **跨流挑 dts 最小的 sample**（多路复用在此完成） |
| [mov.c:14146](../../../ffmpeg/libavformat/mov.c#L14146) | `!sample` 或无下一个 root atom → `AVERROR_EOF`；否则 `mov_switch_root` 后 `goto retry` |
| [mov.c:14168](../../../ffmpeg/libavformat/mov.c#L14168) | `avio_seek(sc->pb, sample->pos, SEEK_SET)` —— 用到绝对字节偏移，`ret64 != sample->pos` 即判 partial file |
| [mov.c:14267](../../../ffmpeg/libavformat/mov.c#L14267) | `av_get_packet(sc->pb, pkt, sample->size)` 读 payload（`utils.c:98`）；HEIF 多 extent 走逐段 `av_append_packet` |
| [mov.c:14167](../../../ffmpeg/libavformat/mov.c#L14167) | `st->discard != AVDISCARD_ALL` 才真读，否则只推进 sample 计数 |

时间戳不是从码流里解析的，而是**从 `stbl` 表算出来的**——`mov_finalize_packet` [mov.c:13987](../../../ffmpeg/libavformat/mov.c#L13987)：

```c
pkt->stream_index = sc->ffindex;         // mov.c:13993
pkt->dts = sample->timestamp;            // mov.c:13994  来自 stts
if (sc->ctts_count && ...)               // mov.c:14000
    pkt->pts = av_sat_add64(pkt->dts, sc->dts_shift + ctts_offset);  // mov.c:14001
else
    pkt->pts = pkt->dts;                 // mov.c:14009
```

**这是理解 demuxer 分工的最佳样例**：`dts` 来自 `stts`（decode time-to-sample），`pts` = `dts` + `ctts` 偏移 + `dts_shift`（edit list 造成的整体位移）。整条时间轴在 `mov_read_header` [mov.c:13599](../../../ffmpeg/libavformat/mov.c#L13599) 就把 `stbl` 读完时已经确定，`read_packet` 只做"查表 + seek + 读字节"。对比 mpegts 那种边读边推时间戳的 demuxer，两种范式完全相反。

### 步骤 8：时间基三角

| 名字 | 定义 | 单位 | 谁用 |
| --- | --- | --- | --- |
| `AV_TIME_BASE` = 1000000 | [avutil.h:253](../../../ffmpeg/libavutil/avutil.h#L253) | 微秒 | `AVFormatContext.duration/start_time`、`av_seek_frame(-1)` 入参、`max_analyze_duration` |
| `AV_TIME_BASE_Q` | [avutil.h:261](../../../ffmpeg/libavutil/avutil.h#L261) | 同上，`AVRational` | `av_rescale_q(..., AV_TIME_BASE_Q, ...)` |
| `AVStream.time_base` | [avformat.h:809](../../../ffmpeg/libavformat/avformat.h#L809) | **每 stream 自定** | **`AVPacket.pts/dts/duration` 的单位** |
| `AVCodecContext.time_base` | [avcodec.h:547](../../../ffmpeg/libavcodec/avcodec.h#L547) | codec 内部 | 注释写明 decoding **unused** |
| `AVCodecContext.pkt_timebase` | [avcodec.h:554](../../../ffmpeg/libavcodec/avcodec.h#L554) | 同 stream | "Timebase in which pkt_dts/pts and AVPacket.dts/pts are expressed" |

**必须纠正一个流传很广的说法**：解码侧没有可用的 `codec->time_base`，[avcodec.h:545](../../../ffmpeg/libavcodec/avcodec.h#L545) 直接写 `- decoding: unused`。送进解码器的时间基是 **`pkt_timebase`**，libavformat 设 stream 时间基时顺手同步：

```c
st->time_base = new_tb;
if (sti->avctx)
    sti->avctx->pkt_timebase = new_tb;   // avformat.c:886-888
```

来源 `avpriv_set_pts_info` [avformat.c:865](../../../ffmpeg/libavformat/avformat.c#L865)，它还 `av_reduce` 掉公因子并设 `pts_wrap_bits` [avformat.c:889](../../../ffmpeg/libavformat/avformat.c#L889)。两个默认值：`avformat_new_stream` 给 MPEG 味儿的 **1/90000、wrap 33 bits** [options.c:296](../../../ffmpeg/libavformat/options.c#L296)；mov 用容器 timescale `avpriv_set_pts_info(st, 64, 1, sc->time_scale)` [mov.c:6343](../../../ffmpeg/libavformat/mov.c#L6343)（另一处 [mov.c:1156](../../../ffmpeg/libavformat/mov.c#L1156)）。

**所以 `pkt->pts` 永远是"第几个 stream 时间基单位"，不是微秒不是秒。** 要秒用 `av_q2d(st->time_base)`，要微秒用 `av_rescale_q(pkt->pts, st->time_base, AV_TIME_BASE_Q)`。跨 stream 直接比 pts 是经典 bug。

还有个隐藏层：**相对时间戳**。无头格式首包 dts 置 `RELATIVE_TS_BASE` [options.c:299-301](../../../ffmpeg/libavformat/options.c#L299-L301) + [avformat_internal.h:105](../../../ffmpeg/libavformat/avformat_internal.h#L105)，靠 `is_relative()` [avformat_internal.h:107-109](../../../ffmpeg/libavformat/avformat_internal.h#L107-L109) 判定，最后在 `av_read_frame` 出口减去 [demux.c:1899-1902](../../../ffmpeg/libavformat/demux.c#L1899-L1902)。**demuxer 内部看到的 dts 与调用方看到的不是一个数。**

### 步骤 9：索引与 seek

`av_seek_frame` [seek.c:714](../../../ffmpeg/libavformat/seek.c#L714) 的分派：有 `read_seek2` 而无 `read_seek` → 转 `avformat_seek_file` [seek.c:728-736](../../../ffmpeg/libavformat/seek.c#L728-L736)；否则进 `seek_frame_internal` [seek.c:597](../../../ffmpeg/libavformat/seek.c#L597) 依次试：`AVSEEK_FLAG_BYTE` [seek.c:603-608](../../../ffmpeg/libavformat/seek.c#L603-L608)（被 `AVFMT_NO_BYTE_SEEK` 挡，mov 就设了它，见 `ff_mov_demuxer` [mov.c:14812](../../../ffmpeg/libavformat/mov.c#L14812)）→ `read_seek` 回调 [seek.c:622-625](../../../ffmpeg/libavformat/seek.c#L622-L625)（mov 走这条，`mov_read_seek` [mov.c:14660](../../../ffmpeg/libavformat/mov.c#L14660) 在 `stbl` sample table 里二分）→ `read_timestamp` + 二分 [seek.c:630-633](../../../ffmpeg/libavformat/seek.c#L630-L633) → 兜底 `seek_frame_generic` [seek.c:526](../../../ffmpeg/libavformat/seek.c#L526)：查通用索引 → seek 到 pos → **循环 `av_read_frame` 直到 dts 越过目标且是 keyframe** [seek.c:559-578](../../../ffmpeg/libavformat/seek.c#L559-L578)，超 1000 个非关键帧报错 [seek.c:571-575](../../../ffmpeg/libavformat/seek.c#L571-L575)。

`stream_index < 0` 先 `av_find_default_stream_index`，再把入参从 `AV_TIME_BASE` 换成该 stream 时间基 [seek.c:610-618](../../../ffmpeg/libavformat/seek.c#L610-L618)：

```c
timestamp = av_rescale(timestamp, st->time_base.den,
                       AV_TIME_BASE * (int64_t) st->time_base.num);
```

**每次 seek 前都 `ff_read_frame_flush(s)`**（[seek.c:606](../../../ffmpeg/libavformat/seek.c#L606)、[seek.c:623](../../../ffmpeg/libavformat/seek.c#L623)、[seek.c:632](../../../ffmpeg/libavformat/seek.c#L632)、[seek.c:777](../../../ffmpeg/libavformat/seek.c#L777)），它调 `ff_flush_packet_queue` 清空三个队列 [avformat.c:154-163](../../../ffmpeg/libavformat/avformat.c#L154-L163)。这是 find_stream_info 预读成果被销毁的唯一常见路径。

---

## 5. 必答：`avformat_find_stream_info` 会吃掉前几帧吗？

**准确答案：默认不会，它把包存起来而不是扔掉；只有三条具体路径会真丢。**

### 5.1 默认是缓冲，不是丢弃

```c
if (!(ic->flags & AVFMT_FLAG_NOBUFFER)) {
    ret = ff_packet_list_put(&si->packet_buffer, pkt1, NULL, 0);
    pkt = &si->packet_buffer.tail->pkt;     // demux.c:3048-3054
} else {
    pkt = pkt1;                             // 不缓冲，用完即弃
}
```

包挂进 `si->packet_buffer`，`pkt` 只是指向链表尾；`try_decode_frame` 投喂这份数据，**不摘链**。所以返回后 `av_read_frame` 第一次会先从 `packet_buffer` 取 [demux.c:1821-1823](../../../ffmpeg/libavformat/demux.c#L1821-L1823)。公开文档也承诺 "The logical file position is not changed by this function" [avformat.h:2439](../../../ffmpeg/libavformat/avformat.h#L2439)。

### 5.2 三条真会丢的路径

| # | 条件 | 机制 | 锚点 |
| --- | --- | --- | --- |
| 1 | 设了 `AVFMT_FLAG_NOBUFFER` | `pkt = pkt1` 直接投喂，随后 `av_packet_unref(pkt1)` 销毁 | [demux.c:3048](../../../ffmpeg/libavformat/demux.c#L3048)、[demux.c:3136-3137](../../../ffmpeg/libavformat/demux.c#L3136-L3137)、[demux.c:3184-3185](../../../ffmpeg/libavformat/demux.c#L3184-L3185) |
| 2 | 预读后又调了 seek | `ff_read_frame_flush` 清空 `packet_buffer` | [avformat.c:154-163](../../../ffmpeg/libavformat/avformat.c#L154-L163) + [seek.c:623](../../../ffmpeg/libavformat/seek.c#L623) |
| 3 | `estimate_timings_from_pts` 触发 | 先 `ff_flush_packet_queue` 清队列，再 `avio_seek` 到尾部读时长，最后 seek 回来 | [demux.c:2111](../../../ffmpeg/libavformat/demux.c#L2111)、[demux.c:2144](../../../ffmpeg/libavformat/demux.c#L2144)、[demux.c:2226](../../../ffmpeg/libavformat/demux.c#L2226) |

路径 3 有**源码级自保护**：`estimate_timings` 只在 `(mpeg || mpegts) && file_size && (pb->seekable & AVIO_SEEKABLE_NORMAL)` 时才走 PTS 估算 [demux.c:2263-2268](../../../ffmpeg/libavformat/demux.c#L2263-L2268)。**不可 seek 的直播流进不来**，所以"尾读吃掉直播流字节"这个担心不成立。但对**可 seek 的 mpegts 文件**它确实读文件尾再 seek 回来——`packet_buffer` 已被清（2111），位置由 2226 还原，丢的是"已缓冲好的那几帧"，不是文件字节。

### 5.3 真正的不可逆消耗是字节，不是帧

对不可 seek 输入，`fill_buffer` [aviobuf.c:514](../../../ffmpeg/libavformat/aviobuf.c#L514) 读走的字节至多能被 `ffio_rewind_with_probe_data` [aviobuf.c:1122](../../../ffmpeg/libavformat/aviobuf.c#L1122) 塞回**当前缓冲区**，而 find_stream_info 可读远超一个 32KB 缓冲（`probesize` 默认 5MB）。但那条尾读分支本就被 seekable 挡住。**结论：对直播/管道输入，"吃掉"的是延迟，不是帧；帧丢不丢取决于有没有开 `nobuffer`。**

### 5.4 调用方怎么避免

1. **直播流别调 `avformat_find_stream_info`**。`read_header` 已给容器头，mov/mkv 通常够用。`has_codec_parameters` 是 `static`，可自查 `codecpar->width/sample_rate/ch_layout.nb_channels`。
2. **限预读量**：`max_analyze_duration`（`analyzeduration` [options_table.h:64](../../../ffmpeg/libavformat/options_table.h#L64)）与 `probesize`（[options_table.h:39](../../../ffmpeg/libavformat/options_table.h#L39)）。注意取 0 是"让 avformat 自己选启发式" [avformat.h:1606-1611](../../../ffmpeg/libavformat/avformat.h#L1606-L1611)，不是"0 秒"。
3. **关掉尾读估时长**：`skip_estimate_duration_from_pts` [options_table.h:115](../../../ffmpeg/libavformat/options_table.h#L115) → 直接 `goto skip_duration_calc` [demux.c:2129-2132](../../../ffmpeg/libavformat/demux.c#L2129-L2132)。
4. **别开 `AVFMT_FLAG_NOBUFFER` 还指望不丢帧**——它的语义就是"别缓冲"。
5. **预读后别紧跟着 seek**，否则 buffered 帧被 flush（路径 2）。

---

## 6. handoff：交给下游什么

| 方向 | 内容 | 对应符号 |
| --- | --- | --- |
| 上游给本篇 | 已打开的 `AVIOContext`（自定义 IO，用户自带 `read_packet/seek`） | `read_packet` [avio.h:234](../../../ffmpeg/libavformat/avio.h#L234)、`s->pb` [avformat.h:1445](../../../ffmpeg/libavformat/avformat.h#L1445)、`io_open` [avformat.h:2029](../../../ffmpeg/libavformat/avformat.h#L2029) |
| 上游给本篇 | 协议字节流 | `url_read` [url.h:78](../../../ffmpeg/libavformat/url.h#L78) |
| 本篇给解码器（**H2**） | **`AVPacket`**：`data/size/pts/dts/duration/flags/stream_index/side_data`，已 refcount | `av_read_frame` [demux.c:1812](../../../ffmpeg/libavformat/demux.c#L1812)、`av_packet_make_refcounted` [demux.c:704](../../../ffmpeg/libavformat/demux.c#L704) |
| 本篇给解码器（**H2**） | **`AVCodecParameters`**：`codec_id/type/width/height/pix_fmt/sample_rate/ch_layout/extradata` | `st->codecpar` [avformat.h:793](../../../ffmpeg/libavformat/avformat.h#L793)、`avcodec_parameters_to_context` [codec_par.c:206](../../../ffmpeg/libavcodec/codec_par.c#L206) |
| 本篇给解码器（**H2**） | **时间基是 `AVStream.time_base`**，已镜像到 `avctx->pkt_timebase` | `avpriv_set_pts_info` [avformat.c:865](../../../ffmpeg/libavformat/avformat.c#L865) |
| 本篇给 seek/索引 | 通用索引条目（`pos`/`timestamp`/`AVINDEX_KEYFRAME`） | `av_add_index_entry` [seek.c:122](../../../ffmpeg/libavformat/seek.c#L122)、`AVIndexEntry` [avformat.h:622](../../../ffmpeg/libavformat/avformat.h#L622) |
| 本篇给 mux 侧（对比） | 输出方向对称入口，**按文件名/扩展名猜 oformat，没有内容 probe** | [mux.c:95](../../../ffmpeg/libavformat/mux.c#L95) |

**H2 契约里最易踩的两条**：① `pkt->pts/dts` 是 stream 时间基整数，切到解码器后 `frame->pts` / `best_effort_timestamp` 沿用同一单位；② `st->codecpar` 在 `av_read_frame` 期间**还会被改写**（parser 回写 [demux.c:1699-1704](../../../ffmpeg/libavformat/demux.c#L1699-L1704)、新 extradata 触发 `need_context_update` [demux.c:1595-1611](../../../ffmpeg/libavformat/demux.c#L1595-L1611)），所以 `avcodec_parameters_to_context` 只做一次是不够的——直播中途换参数就靠 `AV_PKT_DATA_NEW_EXTRADATA` 走。

---

## 7. 读源码时的坑

**坑 1：`FFERROR_REDO` 不是错误，是"我吃掉了，你再叫一次"。** `if (err == FFERROR_REDO) continue;` [demux.c:689-690](../../../ffmpeg/libavformat/demux.c#L689-L690)，注释 [demux.c:686-688](../../../ffmpeg/libavformat/demux.c#L686-L688) 说明是给"消费并丢弃"（忽略的流、垃圾、extradata）用的，宏见 [demux.h:254](../../../ffmpeg/libavformat/demux.h#L254)。反直觉之处：**重试不幂等**——demuxer 返回它时可能已改了内部状态（mov 的 `current_sample` 已 inc），所以有配套的 `should_retry` + `mov_current_sample_dec` 反向补偿 [mov.c:14172-14173](../../../ffmpeg/libavformat/mov.c#L14172-L14173)。

**坑 2：`probe_codec` 用 `av_log2` 比较决定何时打分。**

```c
if (end || av_log2(pd->buf_size) != av_log2(pd->buf_size - pkt->size)) {
    int score = set_codec_from_probe_data(s, st, pd);   // demux.c:482-483
```

`pd->buf_size - pkt->size` 是**加这一包之前**的大小。比较"是否跨过 2 的幂"是为了在**对数尺度上采样**，避免每包都跑一遍全部 probe 函数。副作用：一包把 `buf_size` 从 3000 干到 5000 时若恰好没跨幂，**这一包就不参与打分**，所以结果对"包怎么切"敏感。另外 `pkt` 可能为 `NULL`（[demux.c:673](../../../ffmpeg/libavformat/demux.c#L673) 超 `probesize` 时传 NULL），`pkt->size` 的解引用全靠 `end` 短路保护，**`||` 两边顺序不能换**。

**坑 3：`avformat_find_stream_info` 的返回值不是成功/失败。** `if (ret >= 0 && ic->nb_streams) ret = -1;` [demux.c:3351-3353](../../../ffmpeg/libavformat/demux.c#L3351-L3353)：`ret` 初值是 `count`，"全齐返回 count、部分返回 -1、完全失败返回负错误码"。所以**别拿返回值当错误判断**，`>=0` 和 `-1` 都可能是可用，要看 `codecpar` 是否齐。文档也写 "isn't guaranteed to open all the codecs" [avformat.h:2449-2450](../../../ffmpeg/libavformat/avformat.h#L2449-L2450)。更迷惑的是 `-1` 不是任何 `AVERROR`，`av_strerror` 会给你一句无关的话。

**坑 4：`score == score_max` 时 probe 会主动放弃。**

```c
if (score > score_max) { score_max = score; fmt = fmt1; }
else if (score == score_max) fmt = NULL;      // format.c:232-236
```

打平就置 `NULL`（不是保留先到的），配合 `if (score_new > score)` [format.c:337](../../../ffmpeg/libavformat/format.c#L337) 意味着**打平 → 本轮无赢家 → 不采纳 → 继续翻倍读**。极端情况下读到 `max_probe_size` 仍打平，最后报的是 `AVERROR_INVALIDDATA` [format.c:360-361](../../../ffmpeg/libavformat/format.c#L360-L361) 而**不是"格式歧义"**——看到这个错误别只怀疑文件坏了。

**坑 5：`AVStream.time_base` 的默认值是 1/90000，不是 0。** `avformat_new_stream` 一创建就设了 MPEG 默认 [options.c:295-296](../../../ffmpeg/libavformat/options.c#L295-L296)。所以判断"demuxer 有没有设时间基"**不能看 `time_base.num == 0`**（永远是 1/90000 或 demuxer 的值），要看它有没有调过 `avpriv_set_pts_info`。很多 demuxer 依赖"默认 90kHz"这隐含约定（mpegts 真用 90kHz，不设也对）；mov 必须显式设 `1/time_scale` [mov.c:6343](../../../ffmpeg/libavformat/mov.c#L6343)，否则 `sample->timestamp` 单位对不上。

**坑 6：`estimate_timings_from_pts` 在函数最开头就关掉 parser。**

```c
if (sti->parser) { av_parser_close(sti->parser); sti->parser = NULL; }
```

[demux.c:2123-2126](../../../ffmpeg/libavformat/demux.c#L2123-L2126)，位置在"还没决定要不要算时长"处。之后 seek 回 `old_offset`，并把 `cur_dts` 复位成 `first_dts`、清空 `pts_buffer` [demux.c:2226-2236](../../../ffmpeg/libavformat/demux.c#L2226-L2236)。结果：**find_stream_info 返回后 parser 是空的**，第一次 `read_frame_internal` 要重新 `av_parser_init` [demux.c:1669-1671](../../../ffmpeg/libavformat/demux.c#L1669-L1671)。所以"parser 有状态"在 find_stream_info 边界上不成立，第一次读可能重新丢一个 sync 周期。

---

## 8. 未确认 / 边界

- **未确认**：`duration_probesize`（[options_table.h:117](../../../ffmpeg/libavformat/options_table.h#L117)、[avformat.h:2049](../../../ffmpeg/libavformat/avformat.h#L2049)）如何换算成重试次数与单次读取量。只读到 [demux.c:2103-2104](../../../ffmpeg/libavformat/demux.c#L2103-L2104) 的 `DURATION_MAX_RETRY` / `DURATION_DEFAULT_MAX_READ_SIZE` 用法，两宏取值未展开。
- **未确认**：`ctx->orig_buffer_size` 的具体赋值点，只知道 `fill_buffer` 会在 probe 扩大过缓冲后用它在 [aviobuf.c:543-554](../../../ffmpeg/libavformat/aviobuf.c#L543-L554) 缩回来。
- **边界**：`AVFMT_FLAG_GENPTS` 下 `av_read_frame` 的重排逻辑 [demux.c:1829-1890](../../../ffmpeg/libavformat/demux.c#L1829-L1890) 只提存在性；其 pts 反推算法（用后续包 dts 反推缺 pts 的包）值得单独一篇。
- **边界**：`avformat_seek_file` 的 min/ts/max 三参数语义与 `seek_frame_byte` 的 clamp [seek.c:505-524](../../../ffmpeg/libavformat/seek.c#L505-L524) 未展开。
