---
doc_id: 08-ffmpeg-cli-scheduler
title: ffmpeg 命令行前端：Scheduler 多线程调度架构（demux/dec/filter/enc/mux 五类节点）
owner: fftools
status: done
confidence: high
generated_at: 2026-12-14
---

# ffmpeg CLI 的 Scheduler 调度架构

## 1. 一句话定位

讲清 **`fftools/` 里 5.1 之后重写的那套"节点 + 调度器"并发模型**：`main()` 如何经 `ffmpeg_parse_options()` 把所有 `-i`/`-map`/`-vf`/`-filter_complex` 变成一张 DAG，`Scheduler` 如何为每个 demux/dec/filtergraph/enc/mux 节点起一个线程，以及节点之间**只经由 `Scheduler` 的 `ThreadQueue`/`SyncQueue` 传数据**的所有权规则。

**不讲**：libavformat/libavcodec/libavfilter 内部实现；`ffprobe`/`ffplay`（第 8 节只给定位）；滤镜链的格式协商细节（见 filter 篇）。老的 `transcode_step()` / `transcode_init()` / `init_simple_filtergraph()` 在本版本**已全部不存在**（`grep` 全仓零命中），本文不按旧结构描述。

---

## 2. 主时序图：从 argv 到五个线程全部跑起来

```mermaid
sequenceDiagram
    autonumber
    participant M as main 线程
    participant S as Scheduler 对象
    participant O as ffmpeg_opt.c
    participant D as demux 线程
    participant C as dec 线程
    participant F as filter 线程
    participant E as enc 线程
    participant X as mux 线程

    M->>S: sch_alloc()
    M->>O: ffmpeg_parse_options(argc, argv, sch)
    O->>S: fg_create 注册 -filter_complex 的 filter 节点
    O->>S: ifile_open 注册 demux 节点
    O->>S: of_open 注册 mux 节点, create_streams
    O->>S: ost_bind_filter 注册 filter+enc 节点, 并 sch_connect 连边
    O->>O: fg_finalise_bindings 绑定剩余 complex 输入
    M->>M: transcode(sch)
    M->>S: sch_start()
    S->>S: start_prepare 校验 DAG 无环, 分配 mux queue
    S->>E: task_start 起 enc 线程
    S->>F: task_start 起 filter 线程
    S->>C: task_start 起 dec 线程
    S->>D: task_start 起 demux 线程
    Note over S,X: mux 线程此刻不启动, 等所有流 sch_mux_stream_ready
    D->>C: sch_demux_send 送 AVPacket
    C->>F: sch_dec_send 送 AVFrame
    F->>E: sch_filter_send 送 AVFrame
    E->>S: sch_enc_send 送 AVPacket
    E-->>X: 首帧触发 enc_open 写文件头, 此刻才起 mux 线程
    M->>S: sch_wait 循环, 每 500ms 取一次进度
    M->>S: sch_stop 按 demux→dec→filter→enc→mux 顺序 join
```

节点启动顺序在 `sch_start()` 里是**反数据流方向**的（先 enc，最后 demux），见 [ffmpeg_sched.c:1788-1821](../../../ffmpeg/fftools/ffmpeg_sched.c#L1788-L1821)。

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `Scheduler` | [ffmpeg_sched.c:283-322](../../../ffmpeg/fftools/ffmpeg_sched.c#L283-L322) | 全局唯一调度器：各类节点数组、`schedule_lock`、`finish_lock/cond`、`terminate`、`last_dts` |
| `SchedulerNode` | [ffmpeg_sched.h:103-107](../../../ffmpeg/fftools/ffmpeg_sched.h#L103-L107) | 节点句柄 = `(type, idx, idx_stream)`，全部连边/收发 API 的参数 |
| `SchTask` | [ffmpeg_sched.c:63-72](../../../ffmpeg/fftools/ffmpeg_sched.c#L63-L72) | 一线程一节点：`pthread_t` + `SchThreadFunc func` + `func_arg` |
| `SchDemux` / `SchDemuxStream` | [ffmpeg_sched.c:150-170](../../../ffmpeg/fftools/ffmpeg_sched.c#L150-L170) | demux 节点；每条流记 `dst[]` 扇出表和 `dst_finished[]` |
| `SchDec` / `SchDecOutput` | [ffmpeg_sched.c:74-98](../../../ffmpeg/fftools/ffmpeg_sched.c#L74-L98) | dec 节点；`src` 单源、`outputs[]` 多出口（multiview）、`queue` 收包 |
| `SchEnc` | [ffmpeg_sched.c:109-148](../../../ffmpeg/fftools/ffmpeg_sched.c#L109-L148) | enc 节点；含 `open_cb`/`opened` 惰性打开、可选 `sq_idx[2]` 指向编码前同步队列 |
| `SchFilterGraph` | [ffmpeg_sched.c:245-275](../../../ffmpeg/fftools/ffmpeg_sched.c#L245-L275) | filter 节点；`queue` 有 `nb_inputs + 1` 条流，**最后一条是控制流** |
| `SchMux` / `SchMuxStream` | [ffmpeg_sched.c:190-243](../../../ffmpeg/fftools/ffmpeg_sched.c#L190-L243) | mux 节点；`streams[].pre_mux_queue` 是线程启动前的缓冲，`mux_started` 原子标志 |
| `PreMuxQueue` | [ffmpeg_sched.c:172-188](../../../ffmpeg/fftools/ffmpeg_sched.c#L172-L188) | 启动前按包大小/包数双阈值限流的 `AVFifo` |
| `SchWaiter` | [ffmpeg_sched.c:52-61](../../../ffmpeg/fftools/ffmpeg_sched.c#L52-L61) | demux/filter 的"节流阀"，由 `schedule_update_locked()` 统一开关 |
| `SchSyncQueue` | [ffmpeg_sched.c:100-107](../../../ffmpeg/fftools/ffmpeg_sched.c#L100-L107) | 编码前 A/V 同步队列的外壳（带 `pthread_mutex_t`，因为多线程共享） |
| `ThreadQueue` | [thread_queue.c:40-56](../../../ffmpeg/fftools/thread_queue.c#L40-L56) | 多流 FIFO + 每流独立 EOF 状态 + `choked` 标志 |
| `SyncQueue` | [sync_queue.c:92-114](../../../ffmpeg/fftools/sync_queue.c#L92-L114) | 时间戳同步队列，头部流（head stream）决定谁能出队 |
| `Muxer` / `MuxStream` | [ffmpeg_mux.h:95-123](../../../ffmpeg/fftools/ffmpeg_mux.h#L95-L123) / [ffmpeg_mux.h:36-93](../../../ffmpeg/fftools/ffmpeg_mux.h#L36-L93) | mux 线程的宿主对象；`sch_stream_idx[]` 做调度流号→输出流号映射 |
| `Demuxer` / `DemuxStream` | [ffmpeg_demux.c:120-167](../../../ffmpeg/fftools/ffmpeg_demux.c#L120-L167) / [ffmpeg_demux.c:57-118](../../../ffmpeg/fftools/ffmpeg_demux.c#L57-L118) | demux 线程宿主；`sch_idx_stream` / `sch_idx_dec` 是它持有的节点号 |
| `FilterGraph` / `InputFilter` / `OutputFilter` | [ffmpeg.h:402-418](../../../ffmpeg/fftools/ffmpeg.h#L402-L418) / [ffmpeg.h:361-376](../../../ffmpeg/fftools/ffmpeg.h#L361-L376) / [ffmpeg.h:378-400](../../../ffmpeg/fftools/ffmpeg.h#L378-L400) | CLI 侧的图模型：`inputs[]`/`outputs[]` 与 `linklabel` 绑定状态 |
| `Encoder` / `OutputStream` | [ffmpeg.h:611-629](../../../ffmpeg/fftools/ffmpeg.h#L611-L629) / [ffmpeg.h:638-688](../../../ffmpeg/fftools/ffmpeg.h#L638-L688) | 编码器与输出流；`fg_simple`/`filter` 指向喂它的滤镜输出 |

---

## 4. 逐步走查

### 步骤 1：入口与 Scheduler 的诞生

`main()` 在 [ffmpeg.c:995](../../../ffmpeg/fftools/ffmpeg.c#L995) 处先 `sch = sch_alloc()`（[ffmpeg.c:1016](../../../ffmpeg/fftools/ffmpeg.c#L1016)），把调度器对象**在解析命令行之前**就建好——因为解析过程本身要往调度器里注册节点。`sch_alloc()` 只初始化锁和条件变量，节点数组为空（[ffmpeg_sched.c:625-658](../../../ffmpeg/fftools/ffmpeg_sched.c#L625-L658)）。

随后 `ffmpeg_parse_options(argc, argv, sch)`（[ffmpeg.c:1023](../../../ffmpeg/fftools/ffmpeg.c#L1023)），最后 `transcode(sch)`（[ffmpeg.c:1045](../../../ffmpeg/fftools/ffmpeg.c#L1045)）。

### 步骤 2：`ffmpeg_parse_options()` —— 五步建图

函数体 [ffmpeg_opt.c:1460-1539](../../../ffmpeg/fftools/ffmpeg_opt.c#L1460-L1539) 的顺序是硬约束：

1. `split_commandline()` 把 argv 切成 global/input/output 组（[ffmpeg_opt.c:1470](../../../ffmpeg/fftools/ffmpeg_opt.c#L1470)）；
2. `parse_optgroup()` 应用 global 选项（[ffmpeg_opt.c:1478](../../../ffmpeg/fftools/ffmpeg_opt.c#L1478)）；
3. **先建 `-filter_complex` 图**：`fg_create(NULL, &go.filtergraphs[i], sch, NULL)`（[ffmpeg_opt.c:1488-1493](../../../ffmpeg/fftools/ffmpeg_opt.c#L1488-L1493)）——此时只知道图的形状（有几个输入/输出 pad），不知道谁来喂；
4. 开输入文件 `open_files(..., ifile_open)`（[ffmpeg_opt.c:1496](../../../ffmpeg/fftools/ffmpeg_opt.c#L1496)）；
5. 开输出文件 `open_files(..., of_open)`（[ffmpeg_opt.c:1503](../../../ffmpeg/fftools/ffmpeg_opt.c#L1503)）；
6. 最后 `fg_finalise_bindings()` 把 complex 图里还没绑定的输入绑到具体输入流（[ffmpeg_opt.c:1517](../../../ffmpeg/fftools/ffmpeg_opt.c#L1517)）。

`open_files()` 是"每组选项一次 `parse_optgroup` + 一次 `open_file`"（[ffmpeg_opt.c:1424-1458](../../../ffmpeg/fftools/ffmpeg_opt.c#L1424-L1458)），所以 `-i` 和输出文件是**逐个**注册节点的，顺序即命令行顺序。

### 步骤 3：`-vf` 是怎么变成 `OutputFilter` 的

`-vf`、`-af` 都是**别名**，落到同一个 `filter` 选项上：
`opt_video_filters()` 直接把 `-vf X` 改写成 `filter:v X`（[ffmpeg_opt.c:1236-1240](../../../ffmpeg/fftools/ffmpeg_opt.c#L1236-L1240)），而 `filter` 选项的定义是 `OPT_PERSTREAM | OPT_OUTPUT`，写进 `OptionsContext.filters`（[ffmpeg_opt.c:1778-1781](../../../ffmpeg/fftools/ffmpeg_opt.c#L1778-L1781)）。

真正取值在 `ost_get_filters()`（[ffmpeg_mux_init.c:417-448](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L417-L448)）：

```c
if (filters)
    *dst = av_strdup(filters);
else
    *dst = av_strdup(ost->type == AVMEDIA_TYPE_VIDEO ? "null" : "anull");
```

**没有 `-vf` 也照样有滤镜图**——默认图是 `null` / `anull`。这是理解线程数时最容易翻车的点。

### 步骤 4：`of_open()` / `ost_add()` —— 输出侧一次性连好四条边

`of_open()` 先 `sch_add_mux(sch, muxer_thread, mux_check_init, mux, is_rtp, o->thread_queue_size)` 拿到 mux 节点号并回填 `mux->sch_idx`（[ffmpeg_mux_init.c:3729-3734](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L3729-L3734)），再 `create_streams()` 逐流 `ost_add()`。

`ost_add()`（[ffmpeg_mux_init.c:1178](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1178)）里，凡是"有源"的流（`ist || ofilter`）先 `sch_add_mux_stream()` 拿到 mux 流号（[ffmpeg_mux_init.c:1207-1219](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1207-L1219)）；需要编码的流再 `sch_add_enc(mux->sch, encoder_thread, ost, enc_open)`（[ffmpeg_mux_init.c:1271-1275](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1271-L1275)）。附件流没有源，`ms->sch_idx < 0`，**完全不进调度器**。

然后 `ost_bind_filter()`（[ffmpeg_mux_init.c:899](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L899)）分两条路：

- 流来自 complex 图（`ofilter != NULL`）：只做 `ofilter_bind_enc(ofilter, ms->sch_idx_enc, &opts)`，即 `SCH_FILTER_OUT → SCH_ENC`（[ffmpeg_mux_init.c:1009-1012](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1009-L1012)、[ffmpeg_filter.c:1036-1039](../../../ffmpeg/fftools/ffmpeg_filter.c#L1036-L1039)）；
- 流来自输入（走 `-vf`/默认图）：`fg_create_simple()` 现建一张简单图（[ffmpeg_mux_init.c:1013-1017](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L1013-L1017)）。

`fg_create_simple()` 只是 `fg_create()` + 断言 1 进 1 出 + 打 `is_simple` 标记（[ffmpeg_filter.c:1363-1412](../../../ffmpeg/fftools/ffmpeg_filter.c#L1363-L1412)）。`fg_create()` 解析图、为每个 pad 建 `InputFilter`/`OutputFilter`，最后 `sch_add_filtergraph(sch, nb_inputs, nb_outputs, filter_thread, fgp)` 注册节点并回填 `fgp->sch_idx`（[ffmpeg_filter.c:1346-1350](../../../ffmpeg/fftools/ffmpeg_filter.c#L1346-L1350)）。

流的另一端在 `ifilter_bind_ist()`：先 `ist_filter_add()` → `ist_use()`（可能顺手创建 decoder），再 `sch_connect(src, SCH_FILTER_IN(...))`（[ffmpeg_filter.c:716-752](../../../ffmpeg/fftools/ffmpeg_filter.c#L716-L752)）。

### 步骤 5：`ist_use()` —— 同一个输入流被复用时只建一次 decoder

`ist_use(ist, decoding_needed, vs, &src)`（[ffmpeg_demux.c:1062-1213](../../../ffmpeg/fftools/ffmpeg_demux.c#L1062-L1213)）是幂等的：

- `sch_add_demux_stream()` 只在 `ds->sch_idx_stream < 0` 时调用一次（[ffmpeg_demux.c:1082-1087](../../../ffmpeg/fftools/ffmpeg_demux.c#L1082-L1087)）；
- `dec_init()` 只在 `decoding_needed && ds->sch_idx_dec < 0` 时调用（[ffmpeg_demux.c:1145-1192](../../../ffmpeg/fftools/ffmpeg_demux.c#L1145-L1192)），内部 `dec_alloc()` → `sch_add_dec(sch, decoder_thread, dp, send_end_ts)`（[ffmpeg_dec.c:191](../../../ffmpeg/fftools/ffmpeg_dec.c#L191)）；
- 新建的 decoder 立刻 `sch_connect(SCH_DSTREAM(...), SCH_DEC_IN(...))`（[ffmpeg_demux.c:1194-1197](../../../ffmpeg/fftools/ffmpeg_demux.c#L1194-L1197)）。

返回的 `src` 是"下游该接哪个节点"：要解码就是 `SCH_DEC_OUT(dec, 0)`，纯 streamcopy 就是 `SCH_DSTREAM`（[ffmpeg_demux.c:1206-1210](../../../ffmpeg/fftools/ffmpeg_demux.c#L1206-L1210)）。**一条输入流可以同时被多个输出复用**：`ist_use` 只是把 `decoding_needed` / `streamcopy_needed` 按位或上去，decoder 仍只有一个，靠 `SchDec.output` 的多 `dst` 扇出。

### 步骤 6：`sch_connect()` —— 只认 8 种合法边

`sch_connect(src, dst)`（[ffmpeg_sched.c:968-1144](../../../ffmpeg/fftools/ffmpeg_sched.c#L968-L1144)）用 `switch(src.type)` 分支，逐个 `GROW_ARRAY` 目标数组，并顺手把 `dst` 记到接收端的 `src` 字段。合法组合：

| 源 | 目标 |
| --- | --- |
| `DEMUX` 流 | `DEC` 或 `MUX`（streamcopy） |
| `DEC` 输出 | `FILTER_IN` 或 `ENC`（字幕） |
| `FILTER_OUT` | `ENC` 或另一个 `FILTER_IN`（图嵌套） |
| `ENC` | `MUX` 或 `DEC`（loopback 解码） |

`av_assert0(!dec->src.type)` 这类断言说明：**每个消费者只有一个源，每个生产者可以有多个消费者**。

### 步骤 7：`setup_sync_queues()` —— 谁需要 SyncQueue

在 `of_open()` 尾部调用（[ffmpeg_mux_init.c:3812](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L3812)），函数体 [ffmpeg_mux_init.c:2220-2321](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2220-L2321)。触发条件（[ffmpeg_mux_init.c:2248-2251](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2248-L2251)）：

```c
if (!((nb_interleaved > 1 && shortest) ||
      (nb_interleaved > 0 && limit_frames) ||
      nb_audio_fs))
    return 0;
```

- `nb_audio_fs`：音频编码器不支持变长帧（没有 `AV_CODEC_CAP_VARIABLE_FRAME_SIZE`）或显式 `+fixed_frame_size`，需要把帧切成固定 `frame_size`；
- 满足则 `sch_add_sq_enc()` 建**编码前**同步队列，并对每个音视频编码流 `sch_sq_add_enc(..., shortest || max_frames<INT64_MAX, max_frames)`（[ffmpeg_mux_init.c:2264-2286](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2264-L2286)）；
- 若 interleaved 流比音视频编码流多（例如混了 streamcopy 流），再建一个**封装前**的 `mux->sq_mux = sq_alloc(SYNC_QUEUE_PACKETS, ...)`，在 mux 线程内部用（[ffmpeg_mux_init.c:2290-2315](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2290-L2315)、[ffmpeg_mux.c:244-276](../../../ffmpeg/fftools/ffmpeg_mux.c#L244-L276)）。

关键区别写在注释里：**编码前同步队列必须由 Scheduler 管理**（不同 encoder 在不同线程），**封装前同步队列可以藏在 mux 线程内部**（[ffmpeg_mux_init.c:2260-2263](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2260-L2263)）。

### 步骤 8：`sch_start()` —— 校验 + 分配 + 起线程

`start_prepare()`（[ffmpeg_sched.c:1651-1765](../../../ffmpeg/fftools/ffmpeg_sched.c#L1651-L1765)）做四件事：
1. 每个 demux 流必须有 sink、每个 dec/enc/filter 必须既有源又有 sink，否则 `AVERROR(EINVAL)`；
2. 为每个节点的 `dst_finished[]` 分配位图；
3. `queue_alloc(&mux->queue, mux->nb_streams, mux->queue_size, QUEUE_PACKETS)`（[ffmpeg_sched.c:1729-1732](../../../ffmpeg/fftools/ffmpeg_sched.c#L1729-L1732)）；
4. `check_acyclic()` 深度优先验图无环。

然后 `sch_start()`（[ffmpeg_sched.c:1767-1831](../../../ffmpeg/fftools/ffmpeg_sched.c#L1767-L1831)）：

- 先把**已经全部 ready 的 mux** 初始化（streamcopy-only 的 mux 会在这里就起线程）：`mux_init()` → `mux->init()` 写文件头 → `mux_task_start()`；
- 再按 enc → filter → dec → demux 顺序 `task_start()`（[ffmpeg_sched.c:414-434](../../../ffmpeg/fftools/ffmpeg_sched.c#L414-L434) 的 `pthread_create(task_wrapper)`）；
- 最后 `schedule_update_locked()` 放出第一批 token。

### 步骤 9：五个线程的循环

| 线程 | 入口 | 收 | 干 | 发 |
| --- | --- | --- | --- | --- |
| demux | [ffmpeg_demux.c:843](../../../ffmpeg/fftools/ffmpeg_demux.c#L843) `input_thread` | `av_read_frame` | 时间戳/BSF/心跳 | `sch_demux_send`（[ffmpeg_demux.c:941](../../../ffmpeg/fftools/ffmpeg_demux.c#L941)） |
| dec | [ffmpeg_dec.c:909](../../../ffmpeg/fftools/ffmpeg_dec.c#L909) `decoder_thread` | `sch_dec_receive`（[ffmpeg_dec.c:924](../../../ffmpeg/fftools/ffmpeg_dec.c#L924)） | `packet_decode`（[ffmpeg_dec.c:950](../../../ffmpeg/fftools/ffmpeg_dec.c#L950)） | `sch_dec_send`（[ffmpeg_dec.c:999](../../../ffmpeg/fftools/ffmpeg_dec.c#L999)） |
| filter | [ffmpeg_filter.c:3573](../../../ffmpeg/fftools/ffmpeg_filter.c#L3573) `filter_thread` | `sch_filter_receive`（[ffmpeg_filter.c:3603](../../../ffmpeg/fftools/ffmpeg_filter.c#L3603)） | `send_frame` + `read_frames`（[ffmpeg_filter.c:3658](../../../ffmpeg/fftools/ffmpeg_filter.c#L3658)） | `sch_filter_send`（[ffmpeg_filter.c:2895](../../../ffmpeg/fftools/ffmpeg_filter.c#L2895)） |
| enc | [ffmpeg_enc.c:1003](../../../ffmpeg/fftools/ffmpeg_enc.c#L1003) `encoder_thread` | `sch_enc_receive`（[ffmpeg_enc.c:1031](../../../ffmpeg/fftools/ffmpeg_enc.c#L1031)） | `frame_encode`（[ffmpeg_enc.c:1063](../../../ffmpeg/fftools/ffmpeg_enc.c#L1063)） | `sch_enc_send`（[ffmpeg_enc.c:813](../../../ffmpeg/fftools/ffmpeg_enc.c#L813)） |
| mux | [ffmpeg_mux.c:401](../../../ffmpeg/fftools/ffmpeg_mux.c#L401) `muxer_thread` | `sch_mux_receive`（[ffmpeg_mux.c:420](../../../ffmpeg/fftools/ffmpeg_mux.c#L420)） | `mux_packet_filter` + `sync_queue_process`（[ffmpeg_mux.c:244](../../../ffmpeg/fftools/ffmpeg_mux.c#L244)） | `av_interleaved_write_frame` |

五个线程都是"阻塞收 → 处理 → 发"的同步循环，没有任何回调式异步；**唯一例外是 encoder 的 `open_cb`**（步骤 10）。

### 步骤 10：mux 线程为什么晚于其他四个

`SchMux` 的 `nb_streams_ready` 只有在编码器**第一次拿到帧并成功打开**后才凑齐：`enc_open()`（[ffmpeg_enc.c:418-444](../../../ffmpeg/fftools/ffmpeg_enc.c#L418-L444)）→ `of_stream_init()`（[ffmpeg_mux.c:605](../../../ffmpeg/fftools/ffmpeg_mux.c#L605)）→ `sch_mux_stream_ready()`（[ffmpeg_mux.c:679-681](../../../ffmpeg/fftools/ffmpeg_mux.c#L679-L681)）→ 计数满则 `mux_init()`（[ffmpeg_sched.c:1277-1300](../../../ffmpeg/fftools/ffmpeg_sched.c#L1277-L1300)）。

而 `enc_open()` 是**生产线程**（filter 或 dec 线程）在 `send_to_enc()` 里调的：

```c
if (enc->open_cb && frame && !enc->opened) {
    int ret = enc_open(sch, enc, frame);   // 在生产者线程里执行
```

[ffmpeg_sched.c:1979-1997](../../../ffmpeg/fftools/ffmpeg_sched.c#L1979-L1997)。所以 **mux 线程实际是被 filter/dec 线程的调用栈创建的**，`avformat_write_header()` 也在那个线程里跑。这就是 header 需要 `mux_ready_lock` 串行化的原因（[ffmpeg_sched.c:1287-1297](../../../ffmpeg/fftools/ffmpeg_sched.c#L1287-L1297)）。

启动前到达的包进 `PreMuxQueue`（`send_to_mux()` 的 `!mux_started` 分支，[ffmpeg_sched.c:2043-2062](../../../ffmpeg/fftools/ffmpeg_sched.c#L2043-L2062)），线程起来后 `mux_task_start()` 按 dts 归并回放到 `ThreadQueue`（[ffmpeg_sched.c:1154-1203](../../../ffmpeg/fftools/ffmpeg_sched.c#L1154-L1203)）。

### 步骤 11：A/V 节流 —— `schedule_update_locked()`

调度器唯一的"策略"函数（[ffmpeg_sched.c:1448-1539](../../../ffmpeg/fftools/ffmpeg_sched.c#L1448-L1539)），被 10 处调用：

1. `trailing_dts()` 取所有未结束 mux 流里**最落后的** `last_dts_paced`（[ffmpeg_sched.c:448-468](../../../ffmpeg/fftools/ffmpeg_sched.c#L448-L468)）；
2. 任何 `last_dts_paced - trailing >= SCHEDULE_TOLERANCE`（100ms，[ffmpeg_sched.c:45](../../../ffmpeg/fftools/ffmpeg_sched.c#L45)）的流，其源**不被 unchoke**；
3. `RESET_WAITER` 先把所有 waiter 置 `choked_next = 1`，再逐个放开，最后 `UPDATE_WAITER` 真正 `waiter_set()` + `choke_demux()` 关阀门。

`choke_demux()` 只关 demux 下游的 `dec->queue` / `enc->queue`，以及 **`nb_inputs == 1` 的 filter 队列**（[ffmpeg_sched.c:1418-1446](../../../ffmpeg/fftools/ffmpeg_sched.c#L1418-L1446)）——多输入图靠 `best_input` 机制在 `sch_filter_receive()` 内部调（[ffmpeg_sched.c:2596-2603](../../../ffmpeg/fftools/ffmpeg_sched.c#L2596-L2603)）。

### 步骤 12：收尾

`transcode()` 的循环条件是 `while (!sch_wait(sch, stats_period, &transcode_ts))`（[ffmpeg.c:920](../../../ffmpeg/fftools/ffmpeg.c#L920)），`sch_wait()` 在 `finish_cond` 上等 `nb_mux_done == nb_mux` 或 `task_failed`（[ffmpeg_sched.c:1833-1856](../../../ffmpeg/fftools/ffmpeg_sched.c#L1833-L1856)）。之后 `sch_stop()`（[ffmpeg_sched.c:2805-2869](../../../ffmpeg/fftools/ffmpeg_sched.c#L2805-L2869)）置 `terminate=1`、choke 所有 waiter、再按 **demux→dec→filter→enc→mux** 顺序 `pthread_join`。trailer 在 `sch_stop()` 之后写（[ffmpeg.c:935-941](../../../ffmpeg/fftools/ffmpeg.c#L935-L941)）。

注意 `sch_free()` 里又调了一次 `sch_stop()`（[ffmpeg_sched.c:514](../../../ffmpeg/fftools/ffmpeg_sched.c#L514)），靠 `state != SCH_STATE_STARTED` 提前返回做幂等。

---

## 5. handoff

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| libavformat 给 `AVFormatContext` 与解出的 `AVPacket`（引用计数所有权随包走） | 把 `AVPacket` 移交给 dec 或 mux 的 `ThreadQueue`，**交出后本线程不再引用** | `sch_demux_send` / `demux_send_for_stream`（[ffmpeg_sched.c:2209](../../../ffmpeg/fftools/ffmpeg_sched.c#L2209)、[ffmpeg_sched.c:2133](../../../ffmpeg/fftools/ffmpeg_sched.c#L2133)） |
| libavcodec 给解码后的 `AVFrame`（可能还要 `av_frame_ref` 给多出口） | 把帧移交给 filter 的输入流或字幕 enc；`sch_dec_send` 成功即"消费并清空" | `sch_dec_send`（[ffmpeg_sched.c:2419](../../../ffmpeg/fftools/ffmpeg_sched.c#L2419)） |
| libavcodec 的 `AVCodecContext`（编码器惰性打开，参数来自首帧） | 编码器打开后把 `frame_size` 回灌给同步队列 | `enc_open` / `sch_frame_samples` 路径（[ffmpeg_sched.c:1858-1882](../../../ffmpeg/fftools/ffmpeg_sched.c#L1858-L1882)） |
| libavfilter 的 `AVFilterGraph`（只在 filter 线程内可访问） | 过滤后的 `AVFrame` 或"结束"信号（NULL）交给 enc / 下一张图 | `sch_filter_send`（[ffmpeg_sched.c:2659](../../../ffmpeg/fftools/ffmpeg_sched.c#L2659)） |
| 命令行的 `-map` / `-vf` / `-filter_complex`（文本） | 一张已注册、已连边、无环的 DAG + 一堆 `sch_*` 节点号 | `sch_connect`（[ffmpeg_sched.c:968](../../../ffmpeg/fftools/ffmpeg_sched.c#L968)） |
| 编码器产出的 `AVPacket` | 先 `PreMuxQueue`（启动前）再 `mux->queue`，mux 线程 `sch_mux_receive` 取走 | `send_to_mux` / `sch_mux_receive`（[ffmpeg_sched.c:2035](../../../ffmpeg/fftools/ffmpeg_sched.c#L2035)、[ffmpeg_sched.c:2253](../../../ffmpeg/fftools/ffmpeg_sched.c#L2253)） |
| CLI 主线程的 500ms 心跳 | 进度时间戳 `last_dts` / 结束时间戳 `finish_ts` | `sch_wait` / `sch_stop`（[ffmpeg_sched.c:1833](../../../ffmpeg/fftools/ffmpeg_sched.c#L1833)、[ffmpeg_sched.c:2863-2864](../../../ffmpeg/fftools/ffmpeg_sched.c#L2863-L2864)） |

**H6：队列边界 = 上下文所有权边界。** `tq_send()` 成功即表示数据被搬进 FIFO（[thread_queue.c:170-179](../../../ffmpeg/fftools/thread_queue.c#L170-L179)），此后发送方的 `AVFrame`/`AVPacket` 已被清空；接收方 `tq_receive()` 拿到的才是自己的。因此**任何跨节点共享的可变状态都必须先被搬进队列或被锁保护**——Scheduler 里所有 `Sch*` 结构体都是"每个节点独占字段 + 少数 `schedule_lock` 保护字段"的混合体，注释里专门标了 `// The following are protected by Scheduler.schedule_lock`（[ffmpeg_sched.c:206-219](../../../ffmpeg/fftools/ffmpeg_sched.c#L206-L219)）。

---

## 6. 必须回答：`ffmpeg -i in.mp4 -vf scale=640:-1 out.webm` 起几个线程

假设 `in.mp4` 含 1 路视频 + 1 路音频，且构建里 webm 默认编码器可用（`av_guess_codec` 取到 VP9/VP8 + Opus/Vorbis，见 [matroskaenc.c:3803-3815](../../../ffmpeg/libavformat/matroskaenc.c#L3803-L3815)）。

**8 个调度线程**（另有 1 个 main 线程）：

| # | 线程 | 名字（`ff_thread_setname`） | 为什么存在 | 启动点 |
| --- | --- | --- | --- | --- |
| 1 | demux | `dmx0:mov,mp4,...` | 1 个 `-i` | [ffmpeg_demux.c:813-818](../../../ffmpeg/fftools/ffmpeg_demux.c#L813-L818) |
| 2 | dec（视频） | `dec0:h264` 之类 | `-vf` 需要解码帧 | [ffmpeg_dec.c:867-878](../../../ffmpeg/fftools/ffmpeg_dec.c#L867-L878) |
| 3 | dec（音频） | `dec1:aac` 之类 | 音频要转 Opus | 同上 |
| 4 | filter（视频） | `vf...` | `scale=640:-1` 这张简单图 | [ffmpeg_filter.c:3477-3490](../../../ffmpeg/fftools/ffmpeg_filter.c#L3477-L3490) |
| 5 | filter（音频） | `af...` | **没人写 `-af`，默认图是 `anull`** | 同上 |
| 6 | enc（视频） | `enc0:0:libvpx-vp9` | webm 要 VP9/VP8 | [ffmpeg_enc.c:907-913](../../../ffmpeg/fftools/ffmpeg_enc.c#L907-L913) |
| 7 | enc（音频） | `enc0:1:libopus` | webm 要 Opus/Vorbis | 同上 |
| 8 | mux | `mux0:webm` | 1 个输出 | [ffmpeg_mux.c:366-372](../../../ffmpeg/fftools/ffmpeg_mux.c#L366-L372) |

音频那条链没有 `-vf`/`-af` 也照样有 filter 线程，原因见步骤 3 的 `"anull"` 默认值。反过来，**如果 in.mp4 只有视频就是 5 个线程**（1 demux + 1 dec + 1 filter + 1 enc + 1 mux）；加 `-c copy` 则是 2 个（demux + mux，dec/filter/enc 全部不存在，走 `SCH_DSTREAM → SCH_MSTREAM` 直连）。

**数据流图**：

```mermaid
flowchart LR
    subgraph T1[线程 1: demux]
        A[av_read_frame]
    end
    subgraph T2[线程 2: dec 视频]
        B[packet_decode]
    end
    subgraph T3[线程 3: dec 音频]
        C[packet_decode]
    end
    subgraph T4[线程 4: filter 视频]
        D["scale=640:-1<br/>(+自动格式转换)"]
    end
    subgraph T5[线程 5: filter 音频]
        E["anull 默认图"]
    end
    subgraph T6[线程 6: enc 视频]
        F[libvpx-vp9]
    end
    subgraph T7[线程 7: enc 音频]
        G[libopus]
    end
    subgraph T8[线程 8: mux]
        H["avformat_write_header<br/>av_interleaved_write_frame"]
    end

    A -->|"ThreadQueue PACKETS<br/>sch_demux_send"| B
    A -->|"ThreadQueue PACKETS"| C
    B -->|"ThreadQueue FRAMES<br/>sch_dec_send"| D
    C -->|"ThreadQueue FRAMES"| E
    D -->|"ThreadQueue FRAMES<br/>sch_filter_send"| F
    E -->|"ThreadQueue FRAMES"| G
    F -->|"PreMuxQueue 启动前<br/>然后 mux queue PACKETS"| H
    G -->|"同上"| H
    G -.->|"SchSyncQueue FRAMES<br/>(音频固定帧长时)"| G
```

数据形状在每一跳都变一次：`AVPacket`（解复用包）→ `AVFrame`（解码帧）→ `AVFrame`（过滤帧）→ `AVPacket`（编码包）。**队列里永远只有当前跳那一种形状**，这是节点边界带来的直接好处。

补充：本例的 Opus 编码器没有 `AV_CODEC_CAP_VARIABLE_FRAME_SIZE`（[libopusenc.c:588-590](../../../ffmpeg/libavcodec/libopusenc.c#L588-L590)、[opus/enc.c:742-744](../../../ffmpeg/libavcodec/opus/enc.c#L742-L744) 均只有 `SMALL_LAST_FRAME`），所以 `nb_audio_fs > 0`，`setup_sync_queues()` 会额外建一个**编码前** `SchSyncQueue`（[ffmpeg_mux_init.c:2264-2286](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L2264-L2286)）。但 **`SyncQueue` 不占线程**——它只是被 filter 线程持锁调用的数据结构，`sq_send`/`sq_receive` 都在调用者线程里跑（[ffmpeg_sched.c:1903-1977](../../../ffmpeg/fftools/ffmpeg_sched.c#L1903-L1977)）。

---

## 7. 顺带：`ffprobe` 与 `ffplay` 的定位

两者都**不在**这套调度器里：

- `ffprobe`（[ffprobe.c:3581](../../../ffmpeg/fftools/ffprobe.c#L3581)）纯粹单线程：打开输入 → 打印信息 / 逐包读，`grep -n "Scheduler\|sch_" fftools/ffprobe.c` 零命中；
- `ffplay`（[ffplay.c:4556](../../../ffmpeg/fftools/ffplay.c#L4556)）自带老三线程模型（read_thread / video_thread / audio_thread）+ SDL 回调，同样零命中。

所以 `fftools/` 实际上是**两套完全不同的并发模型**：`ffmpeg` 走 Scheduler DAG，`ffplay` 走手写线程 + 时钟同步。读代码时不要把 `ffplay` 的 `is->vidclk` 之类套到 `ffmpeg` 上。

---

## 8. 读源码时的坑

### 坑 1：每个 `dst` 只有一个 `src`，但一个 `src` 可以有多个 `dst`——扇出靠 `av_*_ref` 而不是拷贝

`demux_send_for_stream()` 里，只有当 `i < ds->nb_dst - 1` 时才 `av_packet_ref` 出临时引用，**最后一个目标直接吃掉原包**：

```c
if (pkt && i < ds->nb_dst - 1) {
    to_send = d->send_pkt;
    ret = av_packet_ref(to_send, pkt);
}
```

[ffmpeg_sched.c:2144-2155](../../../ffmpeg/fftools/ffmpeg_sched.c#L2144-L2155)；`sch_dec_send()` 同构（[ffmpeg_sched.c:2433-2447](../../../ffmpeg/fftools/ffmpeg_sched.c#L2433-L2447)）。也就是说 `nb_dst == 1` 时**一帧都不 ref**，直接移交。反直觉点：你以为"扇出必然复制"，实际是"最后一个不复制"，所以谁最后被遍历到是由 `GROW_ARRAY` 的注册顺序决定的，不是固定的。

### 坑 2：`sch_wait()` 的超时用的是**绝对时间戳**，但入参是**相对微秒**

```c
timeout_us += av_gettime();                 // relative -> absolute
struct timespec tv = { .tv_sec  =  timeout_us / 1000000,
                       .tv_nsec = (timeout_us % 1000000) * 1000 };
pthread_cond_timedwait(&sch->finish_cond, &sch->finish_lock, &tv);
```

[ffmpeg_sched.c:1837-1845](../../../ffmpeg/fftools/ffmpeg_sched.c#L1837-L1845)。`av_gettime()` 是 wall-clock（不是 `av_gettime_relative()`），所以**系统时间被 NTP 往回调时这个 `timedwait` 会提前/延后返回**。这不是 bug（反正只是刷新统计），但如果你照着它自己写定时逻辑就会踩。

### 坑 3：filter 节点的 `task.node.type` 是 `FILTER_IN`，一个节点两种语义

`sch_add_filtergraph()` 里 `task_init(..., SCH_NODE_TYPE_FILTER_IN, idx, func, ctx)`（[ffmpeg_sched.c:885](../../../ffmpeg/fftools/ffmpeg_sched.c#L885)），而节点类型枚举里同时有 `FILTER_IN` 和 `FILTER_OUT`（[ffmpeg_sched.h:93-101](../../../ffmpeg/fftools/ffmpeg_sched.h#L93-L101)）。`FILTER_IN` 是**线程的身份**（一张图一个线程），`FILTER_OUT` 只是**连边用的 pad 地址**。于是 `task_cleanup()` 里只能出现 `FILTER_IN` 分支（[ffmpeg_sched.c:2734-2744](../../../ffmpeg/fftools/ffmpeg_sched.c#L2734-L2744)），`filter_done()` 收到的是图号而不是 pad 号。

### 坑 4：`sch_mux_stream_ready()` 既可能在 `sch_start()` 之前调用，也可能之后

`of_open()` 尾部会给 streamcopy 流补一次 `of_stream_init(of, ost, NULL)`（[ffmpeg_mux_init.c:3822-3833](../../../ffmpeg/fftools/ffmpeg_mux_init.c#L3822-L3833)），此时 `sch->state == SCH_STATE_UNINIT`，只累加计数不起线程；而对编码流，`ready` 是在**运行时**由首帧触发。函数里那句判断就是为此：

```c
if (++mux->nb_streams_ready == mux->nb_streams &&
    sch->state >= SCH_STATE_STARTED)
    ret = mux_init(sch, mux);
```

[ffmpeg_sched.c:1293-1295](../../../ffmpeg/fftools/ffmpeg_sched.c#L1293-L1295)。如果只看 `if (ready == total)` 会以为所有 mux 都在 `sch_start` 里启动，实际上**只有全 streamcopy 的 mux 是**。

### 坑 5：帧队列长度被硬编码为 2，且和 libavcodec 的帧池容量耦合

```c
if (type == QUEUE_FRAMES)
    av_assert0(queue_size <= DEFAULT_FRAME_THREAD_QUEUE_SIZE);
```

[ffmpeg_sched.c:394-401](../../../ffmpeg/fftools/ffmpeg_sched.c#L394-L401)，`DEFAULT_FRAME_THREAD_QUEUE_SIZE == 2`（[ffmpeg_sched.h:263](../../../ffmpeg/fftools/ffmpeg_sched.h#L263)）。注释明说：decoder 侧的 fixed-size frame pool 大小是按这个上限算的，**改这里必须同步改解码代码**。所以 `-thread_queue_size` 只影响 mux（`QUEUE_PACKETS`），对 dec/enc/filter 的帧队列无效——很多人以为它能治"帧积压"，其实治不了。

### 坑 6：EOF 是"带标记的空帧/空包"走正常队列，不是关队列

decoder 正常结束时发的是一个 **`opaque = FRAME_OPAQUE_EOF` 的帧**（可能没有 `buf[0]`，只带 `pts`/`time_base`）：

```c
dt.frame->opaque    = (void*)(intptr_t)FRAME_OPAQUE_EOF;
dt.frame->pts       = dp->last_frame_pts == AV_NOPTS_VALUE ? AV_NOPTS_VALUE :
                      dp->last_frame_pts + dp->last_frame_duration_est;
ret = sch_dec_send(dp->sch, dp->sch_idx, 0, dt.frame);
```

[ffmpeg_dec.c:988-999](../../../ffmpeg/fftools/ffmpeg_dec.c#L988-L999)。队列层面的 `tq_send_finish()` 要等**接收侧**也处理完才关（`SCH_FILTER_IN` 的 `nb_inputs_finished_send` / `nb_inputs_finished_receive` 两套计数，[ffmpeg_sched.c:2372-2386](../../../ffmpeg/fftools/ffmpeg_sched.c#L2372-L2386)、[ffmpeg_sched.c:2643-2657](../../../ffmpeg/fftools/ffmpeg_sched.c#L2643-L2657)）。因此**"收到 EOF 帧"和"队列 EOF"是两个层次的事件**，混为一谈会看不懂 `sch_filter_receive()` 里那个 `while (1)` 为什么"忽略单流 EOF 继续转"（[ffmpeg_sched.c:2618-2629](../../../ffmpeg/fftools/ffmpeg_sched.c#L2618-L2629)）。

### 坑 7：`av_assert0(!task->parent) return 0` 是"已删除的图"的静默通道

`task_start()` 第一句是 `if (!task->parent) return 0;`（[ffmpeg_sched.c:418-419](../../../ffmpeg/fftools/ffmpeg_sched.c#L418-L419)）。`sch_remove_filtergraph()` 把整个 `task` 字段 `memset` 成 0（[ffmpeg_sched.c:490-505](../../../ffmpeg/fftools/ffmpeg_sched.c#L490-L505)），于是"被删掉的图"在 `sch_start()` 的循环里仍然占着一个数组槽位，但**不会起线程、也不报错**。`fg_finalise_bindings()` 里删完图还要 `memmove` 压缩 `filtergraphs[]`（[ffmpeg_filter.c:1644-1651](../../../ffmpeg/fftools/ffmpeg_filter.c#L1644-L1651)），两套下标就此分家——`FilterGraph.index` 是 CLI 数组下标，`fgp->sch_idx` 是 Scheduler 槽位，**不是一回事**。
