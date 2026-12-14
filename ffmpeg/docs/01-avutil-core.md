---
doc_id: 01-avutil-core
title: libavutil 基础对象层：引用计数、AVFrame/AVPacket 所有权与选项/日志原语
owner: util
status: done
confidence: high
generated_at: 2026-12-14
---

# libavutil 基础对象层

## 1. 一句话定位

只讲 **`libavutil` 的引用计数与基础对象层**：`AVBuffer`/`AVBufferRef` 的所有权铁律、`AVFrame` 的 alloc/ref/move/unref/COW 五行语义、`AVPacket` 的引用计数，以及 `AVDictionary`/`AVClass`/`AVOption`/`AVRational`/`thread.h` 五个"到处当胶水用"的小机制。

**不讲**：pixfmt 描述符、channel_layout 布局算法、hwcontext 设计、具体 codec 实现、滤镜协商逻辑（分别见 03/05/09 篇）。本文产物是 **H1 契约**：后续每一篇说"ref 一份帧""谁 unref"时，语义都锚定在这里。

---

## 2. 主时序图：一个 buffer 的完整生命

```mermaid
sequenceDiagram
    autonumber
    participant C as 调用方
    participant R as AVBufferRef (壳)
    participant B as AVBuffer (共享实体)
    participant F as free 回调 b->free

    C->>B: av_buffer_create() / av_buffer_alloc()
    Note over B: refcount = 1 (buffer.c:41)
    B-->>C: 返回 AVBufferRef*
    C->>R: av_buffer_ref(buf)
    Note over B: refcount = 2 (buffer.c:113)
    R-->>C: 新壳（*ret = *buf 浅拷贝）
    C->>R: av_buffer_unref(&ref1)
    Note over B: refcount = 1，不释放
    C->>R: av_buffer_unref(&ref2)
    Note over B: 1 -> 0 (buffer.c:130)
    B->>F: b->free(b->opaque, b->data) ← 铁律
```

要点：**`AVBuffer` 是共享实体，`AVBufferRef` 是壳**。壳可以有多个，实体只有一个；`data` 存在壳里，所以两个壳能指向同一实体的不同偏移（[buffer.h:66-67](../../../ffmpeg/libavutil/buffer.h#L66-L67) 的注释明确说明）。

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVBuffer`（不透明） | [buffer_internal.h:38-66](../../../ffmpeg/libavutil/buffer_internal.h#L38-L66) | 共享实体：data/size/`atomic_uint refcount`/free/opaque/flags |
| `AVBufferRef` | [buffer.h:82-95](../../../ffmpeg/libavutil/buffer.h#L82-L95) | 单个引用壳，API 唯一可见句柄 |
| `BufferPoolEntry` | [buffer_internal.h:68-86](../../../ffmpeg/libavutil/buffer_internal.h#L68-L86) | 池条目，内嵌 `AVBuffer` 复用，备份原始 opaque/free |
| `AVBufferPool` | [buffer_internal.h:88-108](../../../ffmpeg/libavutil/buffer_internal.h#L88-L108) | 池：mutex + 空闲链 + 自身 `refcount` |
| `AVFrame` | [frame.h:479-...](../../../ffmpeg/libavutil/frame.h#L479) | 帧，`data[]`/`buf[]`/`extended_data`/`side_data` 四件套 |
| `AVFrameSideData` | [frame.h:334-340](../../../ffmpeg/libavutil/frame.h#L334-L340) | 附属数据：`data`/`size`/`type`/`metadata`/`buf` |
| `AVPacket` | [packet.h:587-656](../../../ffmpeg/libavcodec/packet.h#L587-L656) | 压缩包，`buf` 决定数据是否引用计数 |
| `AVPacketSideData` | [packet.h:431-435](../../../ffmpeg/libavcodec/packet.h#L431-L435) | 包附属数据，**裸 av_malloc，无 buffer ref** |
| `AVDictionary` | [dict.c:32-36](../../../ffmpeg/libavutil/dict.c#L32-L36) | 字符串 KV **有序数组**，非哈希 |
| `AVDictionaryEntry` | [dict.h:90-93](../../../ffmpeg/libavutil/dict.h#L90-L93) | `key`/`value` 裸指针，**每次 add 都失效** |
| `AVClass` | [log.h:76-177](../../../ffmpeg/libavutil/log.h#L76-L177) | 类描述符：option 数组 + 日志/option 子对象回调 |
| `AVOption` | [opt.h:428-...](../../../ffmpeg/libavutil/opt.h#L428) | 选项：name/offset/type/default_val/min/max/unit |
| `AVRational` | [rational.h:58-61](../../../ffmpeg/libavutil/rational.h#L58-L61) | 时间基，`int num; int den;` |
| `AVMutex`/`AVCond`/`AVOnce` | [thread.h:160-180](../../../ffmpeg/libavutil/thread.h#L160-L180) | 线程原语宏别名（pthreads 或 Win32 兼容层） |

---

## 4. 逐步走查

### 4.1 AVBuffer：创建与"归零必须调 free"铁律

1. `av_buffer_create()` 先 `av_mallocz` 一个实体再交给 `buffer_create()`（[buffer.c:56-71](../../../ffmpeg/libavutil/buffer.c#L56-L71)）。
2. `buffer_create()` 设 `buf->free = free ? free : av_buffer_default_free`、**`atomic_init(&buf->refcount, 1)`**，再 `av_mallocz` 一个壳做浅拷贝（[buffer.c:30-54](../../../ffmpeg/libavutil/buffer.c#L30-L54)，refcount 在第 41 行）。**返回时 refcount 恒为 1**。
3. `av_buffer_alloc()` = `av_malloc` + `av_buffer_create(..., av_buffer_default_free, ...)`，默认释放就是 `av_free(data)`（[buffer.c:73-92](../../../ffmpeg/libavutil/buffer.c#L73-L92)）。
4. **加引用** `av_buffer_ref()`：新壳 + `*ret = *buf` + refcount 原子 +1（[buffer.c:104-116](../../../ffmpeg/libavutil/buffer.c#L104-L116)，第 113 行），除 OOM 外不会失败。**减引用** `av_buffer_unref()` 转调静态 `buffer_replace(buf, NULL)`（[buffer.c:140-146](../../../ffmpeg/libavutil/buffer.c#L140-L146)）。铁律本体：

```c
// buffer.c:130-137
if (atomic_fetch_sub_explicit(&b->refcount, 1, memory_order_acq_rel) == 1) {
    int free_avbuffer = !(b->flags_internal & BUFFER_FLAG_NO_FREE);
    b->free(b->opaque, b->data);
    if (free_avbuffer)
        av_free(b);
}
```

即**最后一个引用消失时，数据只由 `b->free` 释放，绝不 `av_free(b->data)`**；`b->free` 收到 `opaque` + `data`，可顺带释放自己的外层结构。而 `AVBuffer` **结构体本身**是否 `av_free` 取决于 `BUFFER_FLAG_NO_FREE`（[buffer_internal.h:32-36](../../../ffmpeg/libavutil/buffer_internal.h#L32-L36)），因为它可能内嵌在更大结构里（[buffer.c:131-133](../../../ffmpeg/libavutil/buffer.c#L131-L133)）。

### 4.2 写权限与 COW 最小单元

- `av_buffer_is_writable()`：先看 `AV_BUFFER_FLAG_READONLY`（[buffer.h:114](../../../ffmpeg/libavutil/buffer.h#L114)），再要求 `refcount == 1`（[buffer.c:148-154](../../../ffmpeg/libavutil/buffer.c#L148-L154)）。
- `av_buffer_make_writable()`：可写返回 0；否则新分配 + `memcpy` + `buffer_replace`（[buffer.c:166-182](../../../ffmpeg/libavutil/buffer.c#L166-L182)）。
- `av_buffer_realloc()` 只在"REALLOCATABLE + 可写 + `buf->data == buf->buffer->data`"三者同时成立时才真 `av_realloc`，否则退化成新分配 + 拷贝 + 替换（[buffer.c:184-232](../../../ffmpeg/libavutil/buffer.c#L184-L232)，第 210-222 行）。
- `av_buffer_replace()` 有同实体短路：`dst->buffer == src->buffer` 时只同步 data/size 后返回，不增不减引用（[buffer.c:234-258](../../../ffmpeg/libavutil/buffer.c#L234-L258)，第 244-249 行）。

### 4.3 AVBufferPool：归零"不释放而是回池"

`av_buffer_pool_init`/`_init2` 建池并 `atomic_init(&pool->refcount, 1)`（[buffer.c:260-282](../../../ffmpeg/libavutil/buffer.c#L260-L282)、[buffer.c:284-301](../../../ffmpeg/libavutil/buffer.c#L284-L301)）。`pool_alloc_buffer()` 把真实 free 换成 `pool_release_buffer`（第 390-391 行），于是"归零"在这里的语义是**把 data 挂回 `pool->pool` 空闲链表**而非 `free(data)`（[buffer.c:348-363](../../../ffmpeg/libavutil/buffer.c#L348-L363)）。`av_buffer_pool_get()` 无论走复用还是新分配，最后都 `pool->refcount++`（[buffer.c:396-429](../../../ffmpeg/libavutil/buffer.c#L396-L429)，第 426 行）；`av_buffer_pool_uninit()` 里 `refcount--` 等于 1 才真销毁（[buffer.c:331-346](../../../ffmpeg/libavutil/buffer.c#L331-L346)，第 344-345 行）——所以**池的生命周期长于调用方手里的指针**。

### 4.4 AVFrame 的五个动作

**(a) `av_frame_alloc`**：只 `av_malloc` 结构体 + `get_frame_defaults()`（[frame.c:53-63](../../../ffmpeg/libavutil/frame.c#L53-L63)）。默认值里两条最关键：`format = -1` 与 **`extended_data = frame->data`**（[frame.c:32-51](../../../ffmpeg/libavutil/frame.c#L32-L51)，第 42-43 行）。**不分配数据缓冲**。

**(b) `av_frame_get_buffer`**：按 `width/height` 或 `nb_samples/ch_layout` 分流（[frame.c:210-222](../../../ffmpeg/libavutil/frame.c#L210-L222)）。分配粒度有重要不对称：

| 类型 | 粒度 | 锚点 |
| --- | --- | --- |
| video | **所有平面塞进 `buf[0]` 一个 AVBuffer**，再切 data[] | [frame.c:76-148](../../../ffmpeg/libavutil/frame.c#L76-L148)（125 建 buf[0]，131-140 切指针） |
| audio | **每平面一个 AVBuffer**，超 8 个的进 `extended_buf` | [frame.c:150-208](../../../ffmpeg/libavutil/frame.c#L150-L208)（188-205） |

**(c) `av_frame_ref`（浅拷贝 + 每 buffer 各加一次引用）**（[frame.c:282-378](../../../ffmpeg/libavutil/frame.c#L282-L378)）：

① 两个 `av_assert1` 强制 dst 为空（宽高 0、ch_layout 未指定，第 286-288 行）——这是"调用前必须先 unref 或刚 alloc"的机检版；② `frame_copy_props(dst, src, 0)`（第 295 行，**force_copy=0**）+ `av_channel_layout_copy`（第 299 行）；③ **src 不是引用计数帧（`!src->buf[0]`）时退化为完整深拷贝** `av_frame_get_buffer` + `av_frame_copy`（第 304-314 行），故它可能很贵、可能 OOM；④ 正常情况逐个 `av_buffer_ref(src->buf[i])`（第 317-325 行），`extended_buf` 另行 `av_calloc` 后逐个 ref（第 327-343 行），`hw_frames_ctx` 也 ref（第 345-351 行）；⑤ `extended_data` 若 `!= src->data` 就 `av_memdup` **一份指针数组**（不是数据），否则让 dst 的指回自己的 `data`（第 354-368 行）；⑥ `memcpy` 复制 `data[]`/`linesize[]`（第 370-371 行）——至此 dst 与 src 共享同一批 `AVBuffer`。

**(d) `av_frame_move_ref`**：`*dst = *src` 整体赋值 → **修正 `extended_data` 自指** → `get_frame_defaults(src)` 清空源（[frame.c:528-538](../../../ffmpeg/libavutil/frame.c#L528-L538)，第 534-537 行）。它**不 unref dst、不增不减任何 refcount**，纯粹所有权搬家。

**(e) `av_frame_unref`** 按依赖顺序拆（[frame.c:501-526](../../../ffmpeg/libavutil/frame.c#L501-L526)）：`side_data`(506) → `buf[i]`(508-509) → `extended_buf`(510-512) → `metadata`(513) → `hw_frames_ctx`(515) → `opaque_ref`(517) → `private_ref`(518) → `extended_data != data` 才 free(520-521) → `ch_layout_uninit`(523) → `get_frame_defaults(frame)`(525)。最后一步使 **unref 后 format 变回 -1、宽高归零**。

**(f) `av_frame_make_writable`（COW 触发点）**（[frame.c:557-602](../../../ffmpeg/libavutil/frame.c#L557-L602)）：

① `av_frame_is_writable` 为真直接返回 0（第 562 行）；该判断要求 `buf[0]` 存在且**每一个** `buf[i]`/`extended_buf[i]` 都可写，**非引用计数帧一律视为不可写**（[frame.c:540-555](../../../ffmpeg/libavutil/frame.c#L540-L555)，第 544-546 行）；② 栈上建 `tmp` 拷 format/尺寸/ch_layout（第 565-574 行）；③ 有 `hw_frames_ctx` 走 `av_hwframe_get_buffer`，否则 `av_frame_get_buffer`（第 576-579 行）；④ `av_frame_copy`（第 583 行）→ `av_frame_copy_props`，**force_copy=1**（第 589 行）；⑤ `av_frame_unref(frame)` 后 `*frame = tmp`，再修 `extended_data` 自指（第 595-599 行）。

### 4.5 为什么"解码器输出帧后不能直接改像素"

三条独立理由，任一条都足以禁止写入：

1. **解码器 DPB 握着同一批 `AVBuffer`**：H.264 的 `output_frame()` 直接 `av_frame_ref(dst, srcp->f)`（[h264dec.c:945-...](../../../ffmpeg/libavcodec/h264dec.c#L945)，第 949 行），`srcp->f` 是参考帧列表对象，此时 `refcount >= 2`、`av_buffer_is_writable` 为假。写像素 = 改掉后续帧做运动补偿用的参考图。
2. **缓冲可能被池化复用**：默认 `get_buffer2` 用 `av_buffer_pool_get` 出帧（[get_buffer.c:217-251](../../../ffmpeg/libavcodec/get_buffer.c#L217-L251)，第 233 行），归还后同一块内存会被下一帧复用。
3. **`get_buffer2` 契约自带 `AV_GET_BUFFER_FLAG_REF`**（表示"frame 之后可能被 libavcodec 读/写复用"，[avcodec.h:1194-1196](../../../ffmpeg/libavcodec/avcodec.h#L1194-L1196)，宏见 [avcodec.h:415](../../../ffmpeg/libavcodec/avcodec.h#L415)），`ff_get_buffer` 只是透传（[decode.c:1836-1907](../../../ffmpeg/libavcodec/decode.c#L1836-L1907)，第 1883 行）。

正确做法一律先 `av_frame_make_writable()`。滤镜框架也如此：pad 带 `AVFILTERPAD_FLAG_NEEDS_WRITABLE`（[filters.h:59](../../../ffmpeg/libavfilter/filters.h#L59)）时，`filter_frame_framed()` 会在调用具体滤镜前先 `ff_inlink_make_frame_writable()`（[avfilter.c:1080-1110](../../../ffmpeg/libavfilter/avfilter.c#L1080-L1110)，第 1091-1095 行）。

### 4.6 `buf[]` / `extended_data` / side data

- **`data[8]`**（[frame.h:500](../../../ffmpeg/libavutil/frame.h#L500)）与 **`extended_data`**（[frame.h:540](../../../ffmpeg/libavutil/frame.h#L540)）：video 与 packed audio 下二者**同址**；只有平面音频声道数 > 8 时 `extended_data` 才单独 `av_calloc`——这就是 `extended_data != data` 判断在 ref/unref/move_ref 里反复出现的原因（[frame.c:354](../../../ffmpeg/libavutil/frame.c#L354)、[frame.c:520](../../../ffmpeg/libavutil/frame.c#L520)、[frame.c:535](../../../ffmpeg/libavutil/frame.c#L535)）。
- **`buf[8]`**（[frame.h:656](../../../ffmpeg/libavutil/frame.h#L656)）装前 8 个平面的引用，**`extended_buf` + `nb_extended_buf`**（[frame.h:670](../../../ffmpeg/libavutil/frame.h#L670)、[frame.h:674](../../../ffmpeg/libavutil/frame.h#L674)）只装装不下的多余引用，且 `buf[]` **必须连续填充**。
- **`data[]` 里的指针不保证等于 `buf[i]->data`**：视频路径做了 `FF_PTR_ALIGN` 与 `i * plane_padding` 偏移（[frame.c:131-140](../../../ffmpeg/libavutil/frame.c#L131-L140)），且允许负 linesize 时指向图像末尾（[frame.h:497-498](../../../ffmpeg/libavutil/frame.h#L497-L498)）。要反查"某块 data 属于哪个 buf"，用 `av_frame_get_plane_buffer()`（[frame.c:609-641](../../../ffmpeg/libavutil/frame.c#L609-L641)）。
- **side data**：`AVFrameSideData` 内既有 `data`/`size`，也有自己的 **`buf`（AVBufferRef）** 和 `metadata`（[frame.h:334-340](../../../ffmpeg/libavutil/frame.h#L334-L340)）。释放一个条目要三步：unref buf → free metadata → free 结构体（[side_data.c:83-90](../../../ffmpeg/libavutil/side_data.c#L83-L90)）；整个数组由 `av_frame_side_data_free` 清空并置 NULL（[side_data.c:140-147](../../../ffmpeg/libavutil/side_data.c#L140-L147)）。
- **side data 在 ref 时是"加引用"还是"深拷贝"取决于 `force_copy`**：`av_frame_ref` 传 0，走 `av_buffer_ref(sd_src->buf)`（[frame.c:267-273](../../../ffmpeg/libavutil/frame.c#L267-L273)）；`av_frame_copy_props` 传 1，走 `av_frame_new_side_data` + `memcpy`（[frame.c:258-265](../../../ffmpeg/libavutil/frame.c#L258-L265)）。这条差异使 `av_frame_make_writable()`（内部调 `av_frame_copy_props`）会让 side data 换成本帧独占的新 buffer。

### 4.7 AVPacket：数据可能引用计数，side data 永远深拷贝

规则写在 [packet.h:567-576](../../../ffmpeg/libavcodec/packet.h#L567-L576)：`buf` 非空则数据引用计数；`buf` 为空则 `av_packet_ref()` **退化为拷贝**；side data **总是 `av_malloc` + 拷贝 + free**。

- `av_packet_alloc`/`av_packet_free`：alloc 只 memset + 默认值（`pts/dts = AV_NOPTS_VALUE`、`pos = -1`、`time_base = 0/1`，[packet.c:53-61](../../../ffmpeg/libavcodec/packet.c#L53-L61)），free = unref + `av_freep`（[packet.c:63-81](../../../ffmpeg/libavcodec/packet.c#L63-L81)）。
- `av_packet_ref`（[packet.c:443-477](../../../ffmpeg/libavcodec/packet.c#L443-L477)）：① 先 `copy_props`，它**无条件深拷贝 side data**（第 418-430 行）并对 `opaque_ref` 做 `av_buffer_replace`（第 414 行）；② `!src->buf` 时新分配 + `memcpy`（第 453-461 行），否则 `av_buffer_ref` 且 **`dst->data = src->data` 直接共享指针**（第 463-469 行）；③ 失败走 `av_packet_unref(dst)` 回滚（第 475 行）。
- `av_packet_unref` = free side data → unref `opaque_ref` → unref `buf` → 重置默认值（[packet.c:435-441](../../../ffmpeg/libavcodec/packet.c#L435-L441)），故 **unref 后 `pkt->data` 不再指向任何东西**。
- `av_packet_move_ref`：`*dst = *src` + 重置 src（[packet.c:492-496](../../../ffmpeg/libavcodec/packet.c#L492-L496)），同样**不 unref dst**。COW 入口是 `av_packet_make_refcounted`/`make_writable`（[packet.c:498-537](../../../ffmpeg/libavcodec/packet.c#L498-L537)）；`packet_alloc` 会多留 `AV_INPUT_BUFFER_PADDING_SIZE` 并清零（[packet.c:83-96](../../../ffmpeg/libavcodec/packet.c#L83-L96)，第 93 行；常量见 [defs.h:40](../../../ffmpeg/libavcodec/defs.h#L40)）。

### 4.8 AVDictionary：给 options/metadata 用的 KV 数组

结构是 `int count; AVDictionaryEntry *elems; int duplicate_keys;`（[dict.c:32-36](../../../ffmpeg/libavutil/dict.c#L32-L36)）——**有序数组**。`av_dict_set` 命中同名 key 时先 free 旧 key/value，再 **`*tag = m->elems[--m->count];`** 把末元素搬来填坑（[dict.c:87-178](../../../ffmpeg/libavutil/dict.c#L87-L178)，第 144-146 行），这直接导致"新增/覆盖会让此前取到的条目指针失效"（[dict.h:155-156](../../../ffmpeg/libavutil/dict.h#L155-L156) 明确警告）。flag 语义见 [dict.h:74-85](../../../ffmpeg/libavutil/dict.h#L74-L85)：`AV_DICT_MULTIKEY` 允许多条；`AV_DICT_DONT_STRDUP_KEY/VAL` 表示**接管所有权**、由 `av_strdup` 变成裸存（[dict.c:95-106](../../../ffmpeg/libavutil/dict.c#L95-L106)）；`AV_DICT_IGNORE_SUFFIX` 让 get 变**前缀匹配**（[dict.c:70-82](../../../ffmpeg/libavutil/dict.c#L70-L82)）。`value == NULL` 是删除（[dict.h:162](../../../ffmpeg/libavutil/dict.h#L162)），删空时 `av_dict_set` 会**连 `*pm` 一起 free**（[dict.c:172-175](../../../ffmpeg/libavutil/dict.c#L172-L175)）。`av_dict_copy` 有"快路径"：`*dst` 空、src 无重复 key、无 IGNORE_SUFFIX 时一次性 calloc 整个数组（[dict.c:250-284](../../../ffmpeg/libavutil/dict.c#L250-L284)，第 254-275 行）；`av_dict_free` 逆序释放（[dict.c:236-248](../../../ffmpeg/libavutil/dict.c#L236-L248)）。**与 opt 的交界**：`av_opt_set_dict2` 逐条 `av_opt_set`，不认识的 key 用 `AV_DICT_MULTIKEY` 搬进 `tmp` 后原地替换 `*options`（[opt.c:2096-2118](../../../ffmpeg/libavutil/opt.c#L2096-L2118)）——"多余 options 被退回"是设计行为。

### 4.9 AVClass + AVOption：偏移驱动的"反射"

`AVClass` 全是**偏移量 + 回调**：`option`、`log_level_offset_offset`、`parent_log_context_offset`、`child_next`/`child_class_iterate`、`category`/`get_category`、`state_flags_offset`（[log.h:76-177](../../../ffmpeg/libavutil/log.h#L76-L177)）。实例结构体**第一个字段必须是指向 AVClass 的指针**，`av_opt_next` 正是靠 `*(const AVClass**)obj` 取类再读 `class->option`，并以 `name == NULL` 作数组结束哨兵（[opt.c:47-58](../../../ffmpeg/libavutil/opt.c#L47-L58)，第 53-56 行）。`av_opt_find2` 先按 `AV_OPT_SEARCH_CHILDREN` 递归子对象（`child_class_iterate`/`child_next` 两套迭代器）再线性扫 `av_opt_next`；匹配条件是 name 相同 + `(o->flags & opt_flags) == opt_flags` + unit/常量类型一致（[opt.c:2131-2174](../../../ffmpeg/libavutil/opt.c#L2131-L2174)，第 2160-2172 行）。`av_opt_set` = `opt_set_init` + (`opt_set_array` | `opt_set_elem`)（[opt.c:945-957](../../../ffmpeg/libavutil/opt.c#L945-L957)）；`opt_set_init` 做四件事：READONLY 拒绝、类型校验、**"初始化后不可改"检查**、算出 `*pdst = (uint8_t*)tgt + o->offset`（[opt.c:165-224](../../../ffmpeg/libavutil/opt.c#L165-L224)，第 221 行）。`av_opt_set_defaults2` 按 type 分派写默认值，READONLY 跳过、`AV_OPT_TYPE_CONST` 什么都不做（[opt.c:1817-1898](../../../ffmpeg/libavutil/opt.c#L1817-L1898)，第 1826-1847 行）。`av_opt_free`/`av_opt_copy` 都按偏移遍历，后者要求 `*(AVClass**)dst == *(AVClass**)src` 才允许逐字段拷贝（[opt.c:2083-2094](../../../ffmpeg/libavutil/opt.c#L2083-L2094)、[opt.c:2280-2304](../../../ffmpeg/libavutil/opt.c#L2280-L2304)，第 2290-2291 行）。

### 4.10 AVClass 与日志：`av_log` 的两次过滤

1. `av_log` 只是 `va_start` + `av_vlog`（[log.c:448-454](../../../ffmpeg/libavutil/log.c#L448-L454)）。
2. `av_vlog` 先做一次**级别偏移**，但仅当 `avc->version` 够新、`log_level_offset_offset` 非 0、**且 `level >= AV_LOG_FATAL`**（[log.c:465-475](../../../ffmpeg/libavutil/log.c#L465-L475)，第 470-472 行）；门槛是 FATAL，所以**该偏移无法静音 WARNING/INFO**。
3. 真正过滤在默认回调：`level > av_log_level` 直接 return（[log.c:385-444](../../../ffmpeg/libavutil/log.c#L385-L444)，第 401-402 行）；`av_log_level` 是 `atomic_int`，初值 `AV_LOG_INFO`（[log.c:59](../../../ffmpeg/libavutil/log.c#L59)，级别常量见 [log.h:192-236](../../../ffmpeg/libavutil/log.h#L192-L236)）。
4. 前缀拼装在 `format_line`：父对象 → 本对象 → 可选时间/级别 → 正文（[log.c:326-365](../../../ffmpeg/libavutil/log.c#L326-L365)，第 338-357 行）；对象名走 `item_name()` → `cls->item_name` 或默认 `class_name`（[log.c:247-250](../../../ffmpeg/libavutil/log.c#L247-L250)、[log.c:304-307](../../../ffmpeg/libavutil/log.c#L304-L307)）。
5. 回调指针本身是 `_Atomic`（[log.c:446](../../../ffmpeg/libavutil/log.c#L446)），set_callback/set_level 都是原子写（[log.c:482-500](../../../ffmpeg/libavutil/log.c#L482-L500)）。`AV_LOG_SKIP_REPEATED` 的去重状态是回调内 `static`，只在默认回调路径生效。

### 4.11 AVRational：时间基就是两个 int

`AVRational{num, den}`（[rational.h:58-61](../../../ffmpeg/libavutil/rational.h#L58-L61)）；`av_make_q` **不做约分**、`av_q2d` 直接除、`av_inv_q` 只交换分子分母（[rational.h:71-75](../../../ffmpeg/libavutil/rational.h#L71-L75)、[rational.h:104-106](../../../ffmpeg/libavutil/rational.h#L104-L106)、[rational.h:159-163](../../../ffmpeg/libavutil/rational.h#L159-L163)）；`av_cmp_q` 用 int64 交叉相乘，`0/0` 返回 `INT_MIN`（[rational.h:89-97](../../../ffmpeg/libavutil/rational.h#L89-L97)）。`av_reduce` 是连分数逼近 + 分母上限裁剪，返回 1 表示"精确"（[rational.c:35-78](../../../ffmpeg/libavutil/rational.c#L35-L78)）；四则运算全部经它把结果压回 `INT_MAX` 内（[rational.c:80-108](../../../ffmpeg/libavutil/rational.c#L80-L108)）。真正换时间基用 `av_rescale_q` → `av_rescale_q_rnd` → `av_rescale_rnd`，默认 `AV_ROUND_NEAR_INF`（[mathematics.c:142-145](../../../ffmpeg/libavutil/mathematics.c#L142-L145)）；微秒基准 `AV_TIME_BASE = 1000000`（[avutil.h:253](../../../ffmpeg/libavutil/avutil.h#L253)、[avutil.h:261](../../../ffmpeg/libavutil/avutil.h#L261)）。

### 4.12 thread.h：不是 C11 threads，是"pthreads 或 Win32 兼容层"

先纠正一个常见误解：**`libavutil/thread.h` 里没有任何 C11 `<threads.h>` 分支**。本仓库除 `thread.h` 自身的 `#include` 与少量注释文本外搜不到 `thrd_create`/`mtx_t` 一类符号；configure 里也只有 `pthreads`/`w32threads`/`os2threads` 三档（[configure:136-138](../../../ffmpeg/configure#L136-L138)）。

1. 顶层判据 `#if HAVE_PTHREADS || HAVE_W32THREADS || HAVE_OS2THREADS`（[thread.h:35](../../../ffmpeg/libavutil/thread.h#L35)）。**pthreads 分支**引入 `<pthread.h>`，并在 `ASSERT_LEVEL > 1` 时把 `pthread_*` 全部 `#define` 到 `strict_pthread_*` 包装（[thread.h:37-152](../../../ffmpeg/libavutil/thread.h#L37-L152)，重定义列表在第 140-151 行），其中 `strict_pthread_mutex_init` 默认设 `PTHREAD_MUTEX_ERRORCHECK`（第 72-84 行）。
2. **非 pthreads 分支**：OS2 走 `compat/os2threads.h`，其余走 `compat/w32pthreads.h`（[thread.h:154-158](../../../ffmpeg/libavutil/thread.h#L154-L158)）。Win32 兼容层**用原生 API 伪造 pthread 接口**，连类型都直接 typedef，如 `typedef SRWLOCK pthread_mutex_t`（[w32pthreads.h:57](../../../ffmpeg/compat/w32pthreads.h#L57)）。
3. 统一别名：`AVMutex`/`AVCond`/`AVOnce` + `ff_mutex_*`/`ff_cond_*`/`ff_thread_once`（[thread.h:160-180](../../../ffmpeg/libavutil/thread.h#L160-L180)）。
4. **无线程构建**：整套退化为空实现，`AVMutex` 变 `char`，每个 `ff_mutex_*` 都是 `return 0` 的 inline（[thread.h:182-214](../../../ffmpeg/libavutil/thread.h#L182-L214)）——这就是很多调用点写 `ff_mutex_lock(&x)` 却不查返回值的原因，该配置下它没有返回值可用。
5. `ff_thread_setname` 是唯一"平台差异大但语义统一"的函数，按 `HAVE_PRCTL` / `HAVE_PTHREAD_SETNAME_NP` / `HAVE_PTHREAD_SET_NAME_NP` / `HAVE_W32THREADS` 四级回退，都不可用返回 `AVERROR(ENOSYS)`（[thread.h:216-239](../../../ffmpeg/libavutil/thread.h#L216-L239)）。

底层分配来自 `mem.c`：`av_malloc` 先查 `max_alloc_size` 上限（[mem.c:193-251](../../../ffmpeg/libavutil/mem.c#L193-L251)，第 197 行），对齐走 `posix_memalign(ALIGN, ...)`（[mem.c:66](../../../ffmpeg/libavutil/mem.c#L66)）；`av_freep` 是"读指针 → 写 NULL → free"（[mem.c:353-360](../../../ffmpeg/libavutil/mem.c#L353-L360)），这就是所有 unref 系列都要传 `**` 而非 `*` 的原因。

---

## 5. 必须回答：一帧从解码器到编码器被 ref 几次？谁 unref？

以 `ffmpeg` CLI（多线程调度器）跑 `decode → filter(scale) → encode` 为例，**一帧最多同时存在 5 个 AVFrame 壳**，`av_frame_ref` 的调用点**最多 4 次**（不含池内部的 buffer ref），且**每一次 ref 都有明确的对称 unref 责任方**。

```mermaid
sequenceDiagram
    autonumber
    participant DPB as 解码器 DPB (srcp->f)
    participant DEC as ff_decode_receive_frame
    participant SCH as fftools 调度器
    participant SRC as buffersrc
    participant SC as vf_scale / sws
    participant SNK as buffersink
    participant ENC as avcodec_send_frame

    DPB->>DEC: av_frame_ref(dst, srcp->f) ← ref #1 (h264dec.c:949)
    Note over DPB: DPB 仍持原引用 refcount>=2<br/>→ 调用方绝不能直接写像素
    DEC->>DEC: av_frame_move_ref(frame, avci->buffer_frame) ← 转移无 ref (decode.c:853)
    DEC->>SCH: 交付输出 frame（所有权转移）
    opt 一路多发（tee）
        SCH->>SCH: av_frame_ref(to_send, frame) ← ref #2 (ffmpeg_sched.c:2443)
    end
    SCH->>SRC: av_buffersrc_add_frame_flags（默认 move_ref；KEEP_REF 才 clone）(buffersrc.c:263-271)
    SRC->>SC: ff_filter_frame → ff_framequeue_add（只存指针，无 ref）(avfilter.c:1151)
    opt 滤镜需写且帧不可写
        SC->>SC: ff_inlink_make_frame_writable → av_frame_make_writable（换新 buffer，ref 不增）(avfilter.c:1623-1663)
    end
    opt sws 需平面重映射（非 legacy 路径）
        SC->>SC: frame_ref(dst, src, plane_copy) ← ref #3 (swscale.c:1493)
    end
    SC->>SNK: ff_filter_frame(outlink, out)（out 是新分配的帧）
    SNK->>SCH: av_frame_move_ref(out, in) ← 转移无 ref (buffersink.c:90)
    SCH->>ENC: avcodec_send_frame(enc, frame)
    ENC->>ENC: av_frame_ref(dst, src) ← ref #4 (encode.c:545)
    ENC->>ENC: move_ref → in_frame（无 ref）(encode.c:230)；编码完 av_frame_unref(frame) (encode.c:341-343)
```

| # | ref 发生处 | 谁负责对应的 unref |
| --- | --- | --- |
| 1 | [h264dec.c:945-...](../../../ffmpeg/libavcodec/h264dec.c#L945)（第 949 行） | 输出帧的最终持有者（本例是调度器/滤镜链末端）。DPB 侧那份由解码器在参考帧移出 DPB 时 unref |
| 2 | [ffmpeg_sched.c:2437-2447](../../../ffmpeg/fftools/ffmpeg_sched.c#L2437-L2447) | 调度器自己：临时引用只给"除最后一个目的外"的每一路，`tq_send` 成功后所有权随队列；失败路径显式 `av_frame_unref(to_send)`（第 2451 行） |
| 2' | [buffersrc.c:263-271](../../../ffmpeg/libavfilter/buffersrc.c#L263-L271) | `KEEP_REF` 时走 `av_frame_clone`（内部 ref），归滤镜图；不带该 flag 时是 move，调用方**之后不得再碰 frame** |
| 3 | [swscale.c:1483-1498](../../../ffmpeg/libswscale/swscale.c#L1483-L1498)（调用在 1493 行） | sws 自己：写的是 `dst->buf[]`，由 dst 帧（滤镜输出帧）的 unref 回收；legacy 路径由 `sws_frame_end()` 统一 unref（[swscale.c:1245-1252](../../../ffmpeg/libswscale/swscale.c#L1245-L1252)） |
| 4 | [encode.c:545](../../../ffmpeg/libavcodec/encode.c#L545) | 编码器：`buffer_frame` 经 `ff_encode_get_frame` move 进 `in_frame`，编码完 `av_frame_unref(frame)`（[encode.c:341-343](../../../ffmpeg/libavcodec/encode.c#L341-L343)）；`in_frame` 由 `ff_encode_flush_buffers` 兜底（[encode.c:1046-1054](../../../ffmpeg/libavcodec/encode.c#L1046-L1054)） |

三条边界规则：**API 入口会先清空你的帧**——`avcodec_receive_frame_flags` 第一句就是 `av_frame_unref(frame)`（[avcodec.c:705-716](../../../ffmpeg/libavcodec/avcodec.c#L705-L716)，第 708 行），所以同一个 AVFrame 可反复传给 `receive_frame`，不必自己清。**`avcodec_send_frame` 不 unref 你的帧，只 ref 一份进 `buffer_frame`**，已有内容时返回 `EAGAIN`（[encode.c:567-598](../../../ffmpeg/libavcodec/encode.c#L567-L598)，第 578-579 行），故"send 后立刻改帧"是错的——二者共享 `buf[]`。**队列只存指针不存引用**：`ff_framequeue_add` 收的就是那个指针，`take` 原样返回（[framequeue.c:67-120](../../../ffmpeg/libavfilter/framequeue.c#L67-L120)），入队后调用方立即失去所有权；`ff_filter_frame` 在参数校验失败和入队失败时都会 `av_frame_free(&frame)`（[avfilter.c:1112-1165](../../../ffmpeg/libavfilter/avfilter.c#L1112-L1165)，第 1123、1156 行），调用方不要重复 free。

---

## 6. handoff 小节（H1 契约）

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| 裸内存 + 自定义释放回调 | refcount=1 的壳；**归零时只调 `free` 回调** | `av_buffer_create`/`av_buffer_unref`/`buffer_replace`（[buffer.c:56](../../../ffmpeg/libavutil/buffer.c#L56)、[buffer.c:118](../../../ffmpeg/libavutil/buffer.c#L118)） |
| 一个 `AVBufferRef` | 同一实体的新壳，refcount+1 | `av_buffer_ref`（[buffer.c:104](../../../ffmpeg/libavutil/buffer.c#L104)） |
| "我想写这块数据" | 保证 `refcount==1`（必要时换 buffer） | `av_buffer_make_writable`（[buffer.c:166](../../../ffmpeg/libavutil/buffer.c#L166)） |
| 空 `AVFrame` + 格式/尺寸 | 装满 `data[]`/`buf[]`/`extended_data` 的帧 | `av_frame_get_buffer`（[frame.c:210](../../../ffmpeg/libavutil/frame.c#L210)） |
| 待共享的 `AVFrame` | 共享 `buf[]`、独立属性/side data 引用的新帧（**dst 必须先为空**） | `av_frame_ref`（[frame.c:282](../../../ffmpeg/libavutil/frame.c#L282)） |
| 待交出的 `AVFrame` | 所有权整体搬家，源被重置（**dst 不会被 unref**） | `av_frame_move_ref`（[frame.c:528](../../../ffmpeg/libavutil/frame.c#L528)） |
| 可能被共享的帧 | 一块独占可写数据（COW 唯一合法入口） | `av_frame_make_writable`（[frame.c:557](../../../ffmpeg/libavutil/frame.c#L557)） |
| 帧里某块 plane 的归属 | 对应的 `AVBufferRef*`（地址区间反查） | `av_frame_get_plane_buffer`（[frame.c:609](../../../ffmpeg/libavutil/frame.c#L609)） |
| 类型 + 尺寸 | 挂好 `AVBufferRef` 的 side data 条目 | `av_frame_new_side_data(_from_buf)`/`av_frame_side_data_free`（[frame.c:643](../../../ffmpeg/libavutil/frame.c#L643)、[side_data.c:140](../../../ffmpeg/libavutil/side_data.c#L140)） |
| 压缩数据 + 是否引用计数 | 可独立 unref 的 `AVPacket`（side data 恒深拷贝） | `av_packet_ref`/`move_ref`/`unref`（[packet.c:443](../../../ffmpeg/libavcodec/packet.c#L443)、[packet.c:492](../../../ffmpeg/libavcodec/packet.c#L492)、[packet.c:435](../../../ffmpeg/libavcodec/packet.c#L435)） |
| 字符串 KV（命令行/元数据） | 已解析进各字段、未识别键退回字典 | `av_opt_set_dict2`（[opt.c:2096](../../../ffmpeg/libavutil/opt.c#L2096)） |
| 带 `AVClass` 首字段的实例 | 按 `offset` 读写的强类型字段 + 统一日志 | `av_opt_find2`/`av_opt_set`/`av_log`（[opt.c:2131](../../../ffmpeg/libavutil/opt.c#L2131)、[opt.c:945](../../../ffmpeg/libavutil/opt.c#L945)、[log.c:448](../../../ffmpeg/libavutil/log.c#L448)） |
| 两个 `AVRational` | 换算后的时间戳（不在 int 里静默溢出） | `av_rescale_q`（[mathematics.c:142](../../../ffmpeg/libavutil/mathematics.c#L142)） |
| 平台线程能力 | `AVMutex`/`AVCond`/`AVOnce` + `ff_mutex_*`/`ff_cond_*` | [thread.h:160-214](../../../ffmpeg/libavutil/thread.h#L160-L214) |

---

## 7. 读源码时的坑

1. **`av_frame_ref`/`av_frame_move_ref`/`av_packet_move_ref` 都不 unref 目标**。`av_frame_ref` 用 `av_assert1(dst->width == 0 && dst->height == 0)` 硬拦（[frame.c:286-288](../../../ffmpeg/libavutil/frame.c#L286-L288)），但 `av_frame_move_ref` 只是 `*dst = *src` 把 dst 原有内容**直接覆盖**（[frame.c:534](../../../ffmpeg/libavutil/frame.c#L534)），头文件在 [frame.h:908-912](../../../ffmpeg/libavutil/frame.h#L908-L912) 承认"会泄漏"。要"替换"语义请用 `av_frame_replace`（[frame.c:380-486](../../../ffmpeg/libavutil/frame.c#L380-L486)），它内部才用 `av_buffer_replace` 逐个换引用。

2. **`av_frame_move_ref` 还在偷偷修指针**：源里 `extended_data == data` 的自指关系会被原样搬过去、指向**已作废的源地址**，所以第 535-536 行必须重新指回 `dst->data`（[frame.c:528-538](../../../ffmpeg/libavutil/frame.c#L528-L538)）。同样的修正也出现在 `av_frame_make_writable` 结尾（[frame.c:598-599](../../../ffmpeg/libavutil/frame.c#L598-L599)）——任何手写 `*dst = *src` 都必须补这一步。

3. **"归零调 free 回调"是真的，但"释放 AVBuffer 结构体"有条件**。`buffer_replace` 先读 `BUFFER_FLAG_NO_FREE` 再决定是否 `av_free(b)`，注释明说 `b->free` 可能已把包含 `*b` 的外层结构释放掉（[buffer.c:130-137](../../../ffmpeg/libavutil/buffer.c#L130-L137)）；池化路径正是靠 `flags_internal |= BUFFER_FLAG_NO_FREE`（[buffer.c:410](../../../ffmpeg/libavutil/buffer.c#L410)）避免 double free。**不要假设 `b->free` 只释放 `data`**。

4. **`av_buffer_pool_get` 出的帧，其"释放"是回池不是 free**。`b->free` 被换成 `pool_release_buffer`（[buffer.c:367-394](../../../ffmpeg/libavutil/buffer.c#L367-L394)），归零时执行"挂回空闲链表 + `pool->refcount--`"（[buffer.c:348-363](../../../ffmpeg/libavutil/buffer.c#L348-L363)）。后果：`av_frame_unref` 后内存不归还系统、RSS 看不出下降，且**复用 data 的内容是不确定的**（第 411-417 行只对特定 alloc 做 `FF_MEM_UNDEFINED`）。要"新帧全零"必须自己分配 + 清零。

5. **`av_frame_unref` 会把帧重置成"未知格式"**：最后一行 `get_frame_defaults(frame)`（[frame.c:525](../../../ffmpeg/libavutil/frame.c#L525)）把 `format` 设回 -1、宽高归 0，所以"unref 完再读 `frame->format`"必然读到 -1；同理 `av_packet_unref` 把 `pts` 变回 `AV_NOPTS_VALUE`、`pos` 变回 -1（[packet.c:53-61](../../../ffmpeg/libavcodec/packet.c#L53-L61)）。

6. **`frame->data[i]` 不等于 `frame->buf[i]->data`，甚至可能指向图像尾部**：视频路径对每平面做了 `FF_PTR_ALIGN` 和 `i * plane_padding` 偏移（[frame.c:131-140](../../../ffmpeg/libavutil/frame.c#L131-L140)），且允许负 linesize 时指向末尾（[frame.h:497-498](../../../ffmpeg/libavutil/frame.h#L497-L498)）。用 `data[0] == buf[0]->data` 判断"同一块"是错的，要按地址区间用 `av_frame_get_plane_buffer` 查（[frame.c:626-639](../../../ffmpeg/libavutil/frame.c#L626-L639)）。

7. **`av_dict_set` 可能把你手里的 `*pm` 整个 free 掉**：删掉最后一条时 `if (m && !m->count)` 分支会 `av_freep(&m->elems); av_freep(pm);`（[dict.c:172-175](../../../ffmpeg/libavutil/dict.c#L172-L175)）。覆盖已有 key 时用"末元素填坑"式删除（[dict.c:146](../../../ffmpeg/libavutil/dict.c#L146)），故**之前拿到的 `AVDictionaryEntry*` 全部失效**（[dict.h:155-156](../../../ffmpeg/libavutil/dict.h#L155-L156)）。

8. **`av_opt_set` 会在"对象已初始化"后拒绝非 RUNTIME 选项**：该检查在 `opt_set_init` 里读 `state_flags_offset` 指向的 `AV_CLASS_STATE_INITIALIZED` 位并返回 `AVERROR(EINVAL)`（[opt.c:190-211](../../../ffmpeg/libavutil/opt.c#L190-L211)），而 `av_opt_set` 的文档完全没提——同一个调用在 `avcodec_open2` 前后行为不同。

9. **`av_log` 的级别偏移只对 `level >= AV_LOG_FATAL` 生效**（[log.c:470-472](../../../ffmpeg/libavutil/log.c#L470-L472)）：用它压低某对象的 WARNING/INFO 完全没用，真正的开关是全局 `av_log_level`（[log.c:401-402](../../../ffmpeg/libavutil/log.c#L401-L402)）。而 `thread.h` 也不是 C11 抽象层——`--disable-pthreads --disable-w32threads` 时**整套原语变成空实现**、`AVMutex` 退化成 `char`（[thread.h:182-214](../../../ffmpeg/libavutil/thread.h#L182-L214)），`ASSERT_LEVEL > 1` 时 pthreads 版还会把 mutex 设为 ERRORCHECK、调试构建递归加锁直接 abort（[thread.h:72-84](../../../ffmpeg/libavutil/thread.h#L72-L84)）。
