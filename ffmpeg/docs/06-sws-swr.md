---
doc_id: 06-sws-swr
title: libswscale 与 libswresample：像素与采样点的格式/尺寸转换
owner: swscale-swr
status: done
confidence: high
generated_at: 2026-12-14
---

# libswscale 与 libswresample：像素与采样点的格式/尺寸转换

## 1. 一句话定位

讲清两个「转换器」库：**libswscale**（`SwsContext`，尺寸/像素格式/色彩空间/范围转换）与
**libswresample**（`SwrContext`，采样率/样本格式/声道布局转换与重混）——参数协商、内部后端选择、
切片并行、range/matrix 处理、延迟与输出样本数语义。**不讲** SIMD 内核、Vulkan/SPIR-V 后端细节、
`SwsOpList` 各 op 的数学推导、libavfilter 的帧同步与 buffer 管理。基于 commit `f77f966ed0`，
版本 `libswscale 10.6.100` / `libswresample 7.7.100`。

---

## 2. 主时序图

```mermaid
sequenceDiagram
    participant App
    participant U as utils.c
    participant G as graph.c
    participant S as swscale.c
    Note over App,S: 路径 A — 旧式 legacy（stateful）
    App->>U: sws_getContext(...) → alloc_set_opts() 仅填字段 → sws_init_context()
    U->>U: is_legacy_init=1 / handle_jpeg() 归一 YUVJ → full range
    U->>U: context_init_threaded() → slice_ctx[]（threads==1 时跳过）
    U->>U: ff_sws_init_single_context(): 选 unscaled / hScale+vScale
    App->>S: sws_scale(ctx, srcSlice[], srcStride[], 0, h, dst[], dstStride[])
    S->>S: scale_internal → ff_swscale() 或 convert_unscaled()
    S-->>App: 已写出行数
    Note over App,G: 路径 B — 新式 dynamic（ctx 未 init）
    App->>S: sws_scale_frame() → sws_frame_setup() → ff_sws_graph_reinit()
    S->>G: init_passes() → add_convert_pass()
    S->>S: frame_ref() 复用输入 plane 或 frame_alloc_buffers()
    S->>G: ff_sws_graph_run() 逐 field → pass->run() / slicethread
    S-->>App: 0 / 负 AVERROR
```

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `SwsContext` / `SwsInternal` | [swscale.h:227](../../../ffmpeg/libswscale/swscale.h#L227) / [swscale_internal.h:345](../../../ffmpeg/libswscale/swscale_internal.h#L345) | 前者是用户可见选项集（AVClass 主体），后者是真身：内嵌 `SwsContext opts` + 滤波系数 + slice_ctx + graph + frame_pool |
| `is_legacy_init` | [swscale_internal.h:712](../../../ffmpeg/libswscale/swscale_internal.h#L712) | 区分新旧两条 API 路径的唯一开关 |
| `SwsFormat` | [format.h:81](../../../ffmpeg/libswscale/format.h#L81) | 帧级描述：宽高/pix_fmt/range/csp/chroma_loc/prim/trc |
| `SwsGraph` / `SwsPass` | [graph.h:133](../../../ffmpeg/libswscale/graph.h#L133) / [graph.h:85](../../../ffmpeg/libswscale/graph.h#L85) | 执行图与其节点：`slicethread`、`num_threads`、`passes[]`、`plane_copy[]`、`noop`；pass 带 `run/setup/free`、`slice_h`、`num_slices`、`backend` |
| `SwrContext` / `AudioData` | [swresample_internal.h:97](../../../ffmpeg/libswresample/swresample_internal.h#L97) / [swresample_internal.h:47](../../../ffmpeg/libswresample/swresample_internal.h#L47) | 前者是重采样/重混全部状态（in/postin/midbuf/preout/in_buffer），后者是一段多声道音频（`ch[]`、`planar`、`bps`、`fmt`、`count`） |
| `ResampleContext` / `Resampler` | [resample.h:30](../../../ffmpeg/libswresample/resample.h#L30) / [resample.c:504](../../../ffmpeg/libswresample/resample.c#L504) | 前者是多相滤波器组（`filter_bank`、`index`、`frac`、`src_incr`/`dst_incr`），后者是 vtable（`init/multiple_resample/flush/get_delay/get_out_samples`） |

---

## 4. 逐步走查：libswscale 旧式路径

### 步骤 1 — 参数记录、格式归一与线程初始化

`sws_getContext`（[utils.c:2007](../../../ffmpeg/libswscale/utils.c#L2007)）先调 `alloc_set_opts`
（[utils.c:75](../../../ffmpeg/libswscale/utils.c#L75)），后者只做 `sws_alloc_context()` + 逐字段赋值
+ 拷贝 `scaler_params`，**宽高与像素格式一律不检查**（调用点
[utils.c:2014](../../../ffmpeg/libswscale/utils.c#L2014)）。归一化在 `sws_init_context`
（[utils.c:1972](../../../ffmpeg/libswscale/utils.c#L1972)）：[utils.c:1980](../../../ffmpeg/libswscale/utils.c#L1980)
置 `is_legacy_init = 1`；[utils.c:1991-1992](../../../ffmpeg/libswscale/utils.c#L1991-L1992) 用
`handle_jpeg()` 把 `AV_PIX_FMT_YUVJ420P` 等改写成 `AV_PIX_FMT_YUV420P` 并**返回 1**、`|=` 进
`src_range`/`dst_range` —— 这就是「YUVJ 自带 full range」的实现
（[utils.c:808-816](../../../ffmpeg/libswscale/utils.c#L808-L816)），真被改写时
[utils.c:1995](../../../ffmpeg/libswscale/utils.c#L1995) 打 warning：
`deprecated pixel format used, make sure you did set range correctly`。

线程部分：[utils.c:1998](../../../ffmpeg/libswscale/utils.c#L1998) 只有 `threads != 1` 才调
`context_init_threaded`（[utils.c:1925](../../../ffmpeg/libswscale/utils.c#L1925)）。`threads`
默认值就是 `1`（[options.c:100](../../../ffmpeg/libswscale/options.c#L100)），所以**裸用
libswscale 是单线程**，须显式设 `0`（auto）或 >1。`threads==0` 时取 `min(cpu+1, 16)`
（[slicethread.c:125-130](../../../ffmpeg/libavutil/slicethread.c#L125-L130)，`MAX_AUTO_THREADS`
见 [slicethread.c:27](../../../ffmpeg/libavutil/slicethread.c#L27)），返回值写回 `sws->threads`，
再为每线程 `sws_alloc_context()` 一个 `slice_ctx[i]`
（[utils.c:1947](../../../ffmpeg/libswscale/utils.c#L1947)）。**提前退出**：
[utils.c:1962](../../../ffmpeg/libswscale/utils.c#L1962) 若该 slice 的 `dither == SWS_DITHER_ED`
就 `break`，日志说「scaling will be single-threaded」。

### 步骤 2 — `ff_sws_init_single_context`：三条互斥路线与 scaler 选择

[utils.c:1187](../../../ffmpeg/libswscale/utils.c#L1187) 依次判定：

| 路线 | 判定与结果 |
| --- | --- |
| ① unscaled | [utils.c:1212](../../../ffmpeg/libswscale/utils.c#L1212) `unscaled = (srcW == dstW && srcH == dstH)`；chroma 位置不一致会打回 0 |
| ② 同尺寸特化 | alpha blendaway（[utils.c:1690](../../../ffmpeg/libswscale/utils.c#L1690)）→ 通用 unscaled（[utils.c:1706](../../../ffmpeg/libswscale/utils.c#L1706) → `ff_get_unscaled_swscale(c)` 在 [utils.c:1710](../../../ffmpeg/libswscale/utils.c#L1710)）；命中则 `c->convert_unscaled` 非空即返回 |
| ③ 通用缩放器 | 水平 [utils.c:1763](../../../ffmpeg/libswscale/utils.c#L1763)(luma) / [utils.c:1774](../../../ffmpeg/libswscale/utils.c#L1774)(chroma)，垂直 [utils.c:1794](../../../ffmpeg/libswscale/utils.c#L1794) / [utils.c:1804](../../../ffmpeg/libswscale/utils.c#L1804)，全由 `initFilter()`（[utils.c:215](../../../ffmpeg/libswscale/utils.c#L215)）算；返回 `RETCODE_USE_CASCADE`（[utils.c:1885](../../../ffmpeg/libswscale/utils.c#L1885)）则需级联 |

**scaler 从 flags 到 filter**：[utils.c:1246-1256](../../../ffmpeg/libswscale/utils.c#L1246-L1256)
用掩码取出 `SWS_POINT|AREA|BILINEAR|FAST_BILINEAR|BICUBIC|X|GAUSS|LANCZOS|SINC|SPLINE|BICUBLIN`，然后：

- **未指定** [utils.c:1258-1267](../../../ffmpeg/libswscale/utils.c#L1258-L1267)：缩小/放大/其它
  **三个分支全部赋 `SWS_BICUBIC`**，无任何差异。
- **给了多个** [utils.c:1268-1272](../../../ffmpeg/libswscale/utils.c#L1268-L1272)：`i & (i - 1)`
  判非 2 的幂 → `AVERROR(EINVAL)`。
- **FAST_BILINEAR 但宽度极端** [utils.c:1274](../../../ffmpeg/libswscale/utils.c#L1274)：
  `srcW < 8 || dstW <= 8 || srcW >= 65536` 降级为 `SWS_BILINEAR`（fast 版把源位置存 16.16 定点）。
- 最终 `scaler_flag()`（[utils.c:1171](../../../ffmpeg/libswscale/utils.c#L1171)）把 `SwsScaler`
  翻回 `SWS_*` 位，得 **luma 与 chroma 各一个** scaler
  （[utils.c:1284-1285](../../../ffmpeg/libswscale/utils.c#L1284-L1285)）：`SWS_BICUBLIN`
  拆成 luma=bicubic / chroma=bilinear。

### 步骤 3 — `sws_scale`：切片方向状态机

[swscale.c:1695](../../../ffmpeg/libswscale/swscale.c#L1695)。两道门禁：
[swscale.c:1702](../../../ffmpeg/libswscale/swscale.c#L1702) 非 legacy 直接 `EINVAL`；
[swscale.c:1706](../../../ffmpeg/libswscale/swscale.c#L1706) 有 `slice_ctx` 就换成 `slice_ctx[0]`
（**并行不在这里发生**）。进入 `scale_internal`
（[swscale.c:1048](../../../ffmpeg/libswscale/swscale.c#L1048)）
后，`c->sliceDir` 按首片 `srcSliceY` 定正负
（[swscale.c:1122-1130](../../../ffmpeg/libswscale/swscale.c#L1122-L1130)），负方向时 stride 取负
并翻转指针，最后 [swscale.c:1238-1240](../../../ffmpeg/libswscale/swscale.c#L1238-L1240) 复位。
分派到两条实现（[swscale.c:1189-1216](../../../ffmpeg/libswscale/swscale.c#L1189-L1216)）：
`c->convert_unscaled` 存在就调它，否则 `ff_swscale`
（[swscale.c:280](../../../ffmpeg/libswscale/swscale.c#L280)）。

---

## 5. 逐步走查：libswscale 新式路径

### 步骤 4 — `sws_scale_frame` 的分叉

[swscale.c:1438](../../../ffmpeg/libswscale/swscale.c#L1438)：

```c
if (c->is_legacy_init) {   /* 老 context 走新 API：整帧当一片，重放老状态机 */
    ret = sws_frame_start(sws, dst, src);       if (ret < 0) return ret;
    ret = sws_send_slice(sws, 0, src->height);
    if (ret >= 0) ret = sws_receive_slice(sws, 0, dst->height);
    sws_frame_end(sws);  return ret;
} else ret = sws_frame_setup(sws, dst, src);    /* 真正的 dynamic 路径 */
```

即**在 legacy context 上它并不「动态」**，只是把整帧当一片重放老状态机
（[swscale.c:1445-1457](../../../ffmpeg/libswscale/swscale.c#L1445-L1457)）。

### 步骤 5 — dynamic 模式：dst 的三种状态与图构建

[swscale.c:1475-1505](../../../ffmpeg/libswscale/swscale.c#L1475-L1505)：`dst->data[0]` 非空
（调用方已分配）→ `goto process_frame` 直接用；为空但 `src->buf[0]` 存在 →
[swscale.c:1493](../../../ffmpeg/libswscale/swscale.c#L1493) 用 `frame_ref`
（[swscale.c:1263](../../../ffmpeg/libswscale/swscale.c#L1263)）按 `plane_copy` 只**引用**输入
plane（零拷贝直通）；仍缺 buffer → [swscale.c:1499](../../../ffmpeg/libswscale/swscale.c#L1499)
`frame_alloc_buffers()`（[swscale.c:1299](../../../ffmpeg/libswscale/swscale.c#L1299)）从
`c->frame_pool` 取；若一个都没分配（全 ref 成功），
[swscale.c:1503](../../../ffmpeg/libswscale/swscale.c#L1503) 返回 0 且**不做任何转换**。也就是说
`dst` 可完全空白，库负责 ref 或分配；但自备 buffer 时 `dst->width/height/format` 必须与目标一致
—— `sws_frame_setup` 从 **frame 字段**读参数，不读 context 字段。

前置的 `sws_frame_setup`（[swscale.c:1544](../../../ffmpeg/libswscale/swscale.c#L1544)）负责建图：
`validate_params()`（[swscale.c:1520](../../../ffmpeg/libswscale/swscale.c#L1520)）检查
`threads ∈ [0, SWS_MAX_THREADS]`（8192，
[swscale_internal.h:58](../../../ffmpeg/libswscale/swscale_internal.h#L58)）及
`dither/alpha_blend/intent/scaler/scaler_sub` 枚举范围；逐场用 `ff_fmt_from_frame`
（[format.c:345](../../../ffmpeg/libswscale/format.c#L345)）把 `AVFrame` 翻成 `SwsFormat`、
`ff_test_fmt()`（[format.c:692](../../../ffmpeg/libswscale/format.c#L692)）判支持性；再
`ff_sws_graph_reinit()`（[graph.c:988](../../../ffmpeg/libswscale/graph.c#L988)）——格式与
`opts_equal()`（[graph.c:969](../../../ffmpeg/libswscale/graph.c#L969)）都没变则**只更新元数据**；
[swscale.c:1654](../../../ffmpeg/libswscale/swscale.c#L1654) 取最后 pass 的
`ff_sws_pass_aligned_width()`；最后
[swscale.c:1682](../../../ffmpeg/libswscale/swscale.c#L1682) `ff_frame_pool_video_reinit()`。

### 步骤 6 — `init_passes`：先色彩映射，再格式转换

[graph.c:809](../../../ffmpeg/libswscale/graph.c#L809)：`ff_infer_chroma_loc` →
`generate_3dlut` → 若 `!ff_fmt_equal(src,dst)` 或需要 LUT 则 `add_convert_pass` → 若一个 pass
都没加则 `graph->noop = 1`（[graph.c:834](../../../ffmpeg/libswscale/graph.c#L834)）只挂 memcpy。

`add_convert_pass`（[graph.c:745](../../../ffmpeg/libswscale/graph.c#L745)）在 legacy 与 ops 间选：
`prefer_ops_backend()`（[graph.c:736](../../../ffmpeg/libswscale/graph.c#L736)）只在 `SWS_UNSTABLE`
或输入/输出为浮点时优先 ops，**否则默认 legacy**（注释原文
「default to legacy for stability reasons」），互不支持时双向回退。legacy pass 由 `add_legacy_sws_pass`
（[graph.c:570](../../../ffmpeg/libswscale/graph.c#L570)）构造：把 `range == AVCOL_RANGE_JPEG` 翻成
布尔（[graph.c:613](../../../ffmpeg/libswscale/graph.c#L613) /
[graph.c:618](../../../ffmpeg/libswscale/graph.c#L618)），再以 `sws_getCoefficients(src->csp)` /
`(dst->csp)`（[graph.c:661-662](../../../ffmpeg/libswscale/graph.c#L661-L662)）设矩阵；
`csp == UNSPECIFIED` 只标 `graph->incomplete`（[graph.c:664](../../../ffmpeg/libswscale/graph.c#L664)），
仅 `SWS_STRICT` 才据此报错。

### 步骤 7 — 切片并行的真实规模与帧级提交语义

线程来自 `ff_sws_graph_init`（[graph.c:899](../../../ffmpeg/libswscale/graph.c#L899)）：
`threads == 1` 不建池；否则 `avpriv_slicethread_create2`，`ENOSYS` 退化为单线程
（[graph.c:916-929](../../../ffmpeg/libswscale/graph.c#L916-L929)）。粒度在
`ff_sws_graph_add_pass`（[graph.c:198](../../../ffmpeg/libswscale/graph.c#L198)）：

```c
if (!align) { pass->slice_h = pass->lines;  pass->num_slices = 1; }   /* 完全串行 */
else {  /* 切片数由「行数 ÷ 线程数」再按 align 上取整决定，无固定上界 */
    pass->slice_h    = FFALIGN((pass->lines + graph->num_threads - 1) / graph->num_threads, align);
    pass->num_slices = (pass->lines + pass->slice_h - 1) / pass->slice_h;
}
```

`align` 源于 `c->dst_slice_align = 1 << c->chrDstVSubSample`
（[utils.c:1328](../../../ffmpeg/libswscale/utils.c#L1328)），YUV420 目标为 2。另外
[graph.c:482-483](../../../ffmpeg/libswscale/graph.c#L482-L483)：`SWS_DITHER_ED` 且非 unscaled
时 `align = 0`，**主动关掉切片并行**（误差扩散有跨行依赖）。执行侧 `ff_sws_graph_run`
（[graph.c:1041](../../../ffmpeg/libswscale/graph.c#L1041)）逐 pass：`num_slices == 1` 同步调
`pass->run()`，否则 `avpriv_slicethread_execute2(..., pass->num_slices, 0)`
（[graph.c:1065-1068](../../../ffmpeg/libswscale/graph.c#L1065-L1068)）。启用门槛：
`threads >= 2` **且** `align != 0` **且** `slice_h < lines`；1080 行 / 4 线程 →
`slice_h` 对齐到 272 → 4 片。

帧级（slice）API：`sws_frame_start`（[swscale.c:1329](../../../ffmpeg/libswscale/swscale.c#L1329)）
把 src/dst 各 `av_frame_ref` 进 `c->frame_src`/`c->frame_dst`；`sws_send_slice`
（[swscale.c:1362](../../../ffmpeg/libswscale/swscale.c#L1362)）只把范围记进 `c->src_ranges`；
`sws_receive_slice`（[swscale.c:1386](../../../ffmpeg/libswscale/swscale.c#L1386)）**要求整帧收齐**
（[swscale.c:1396-1398](../../../ffmpeg/libswscale/swscale.c#L1396-L1398)），否则 `EAGAIN`；输出
切片起点/长度须为 `sws_receive_slice_alignment()`
（[swscale.c:1377](../../../ffmpeg/libswscale/swscale.c#L1377)）的倍数。并行执行在
[swscale.c:1410-1417](../../../ffmpeg/libswscale/swscale.c#L1410-L1417)，worker 为
`ff_sws_slice_worker`（[swscale.c:1714](../../../ffmpeg/libswscale/swscale.c#L1714)）。

---

## 6. 色彩空间与范围：为什么会「发灰 / 偏色」

### 6.1 range：灰

**legacy 路径**：`handle_jpeg` 归一 YUVJ 并返回 1，`|=` 进 `src_range`/`dst_range`
（[utils.c:1991-1992](../../../ffmpeg/libswscale/utils.c#L1991-L1992)）。
`sws_setColorspaceDetails` 里 [utils.c:921-928](../../../ffmpeg/libswscale/utils.c#L921-L928) 用
`range_override_needed()`（[utils.c:888](../../../ffmpeg/libswscale/utils.c#L888)）强制：
**非 YUV、非 Gray（即 RGB）range 一律 0**，浮点灰度一律 1；仅当 `src_range != dst_range` 才装
range 转换函数（[swscale.c:652](../../../ffmpeg/libswscale/swscale.c#L652) 起的
`ff_sws_init_range_convert`）。

**dynamic 路径**：`sanitize_fmt()`（[format.c:305-338](../../../ffmpeg/libswscale/format.c#L305-L338)）
对 RGB/PAL/BAYER 一律 `range = AVCOL_RANGE_JPEG`
（[format.c:310](../../../ffmpeg/libswscale/format.c#L310)）。数值矩阵在 `fmt_encode_range()`
（[format.c:1249](../../../ffmpeg/libswscale/format.c#L1249)）：JPEG 满量程，limited 用
`219<<(d-8)` 与 `16<<(d-8)` 偏置
（[format.c:1275-1297](../../../ffmpeg/libswscale/format.c#L1275-L1297)）。注意
**`range == UNSPECIFIED` 只标 `incomplete`、不报错**
（[format.c:1288](../../../ffmpeg/libswscale/format.c#L1288)），于是静默按 limited 处理。

**发灰成因**：输入 limited（16–235）却被当成 full（0–255），Y 不再被拉伸，黑变 16、白变
235，对比度压缩、呈雾状；反之 full 当 limited 会裁两端、暗部死黑。

### 6.2 csp：偏色

`SWS_CS_*` 是**独立枚举空间**，与 `AVColorSpace` 不是同一套值
（[swscale.h:458-465](../../../ffmpeg/libswscale/swscale.h#L458-L465)）：`SWS_CS_ITU709=1`、
`FCC=4`、`ITU601/ITU624/SMPTE170M=5`、`SMPTE240M=7`、`SWS_CS_DEFAULT=5`、`SWS_CS_BT2020=9`。
注意 **BT.2020 是 9**，而 `AVCOL_SPC_BT2020_CL` 是 10 —— 直接把 `AVColorSpace` 整数塞给
`sws_getCoefficients()` 会静默错位。该函数
（[yuv2rgb.c:61-66](../../../ffmpeg/libswscale/yuv2rgb.c#L61-L66)）对 `>10`、`<0` 或 `==8` 的输入
一律回退 `SWS_CS_DEFAULT`（=5，BT.601），其余直接取 `ff_yuv2rgb_coeffs[colorspace]`。
索引 8 是 YCgCo，表里为 `{0}`（[yuv2rgb.c:47](../../../ffmpeg/libswscale/yuv2rgb.c#L47) 起），
故被**特意排除并回退 601**。BT.709 在索引 1（`{117489,138438,13975,34925}`），BT.601 在索引 5
（`{104597,132201,25675,53279}`），差约 12% —— 用错即红绿色偏、肤色不正。

**默认值陷阱**：`ff_sws_init_single_context` 若发现 brightness/contrast/saturation 与
`dstFormatBpp` 全未设，就用 `ff_yuv2rgb_coeffs[SWS_CS_DEFAULT]` 初始化
（[utils.c:1214-1217](../../../ffmpeg/libswscale/utils.c#L1214-L1217)），即**不设置就是 BT.601**。
`ff_yuv2rgb_c_init_tables`（[yuv2rgb.c:816](../../../ffmpeg/libswscale/yuv2rgb.c#L816)）里
`fullRange ? 384 : 326`（[yuv2rgb.c:848](../../../ffmpeg/libswscale/yuv2rgb.c#L848)）与
`if (!fullRange) { cy = cy*255/219; oy = 16<<16; }`
（[yuv2rgb.c:859-863](../../../ffmpeg/libswscale/yuv2rgb.c#L859-L863)）是 range 与矩阵的耦合处：
**同一张系数表，range 不同得到完全不同的查找表**。

### 6.3 必答题答案

把 1080p BT.709 limited-range YUV420P 转 RGB24，以下参数错了会变色：

| 错的参数 | 现象 | 机制（锚点） |
| --- | --- | --- |
| 源 range 留 `UNSPECIFIED` | 发灰或对比度异常 | [utils.c:1991](../../../ffmpeg/libswscale/utils.c#L1991)、[format.c:1288](../../../ffmpeg/libswscale/format.c#L1288) 都只标记不报错 |
| 改用 `AV_PIX_FMT_YUVJ420P` 传入 | 反而不灰——被强制 full range | `handle_jpeg` 返回 1（[utils.c:811-816](../../../ffmpeg/libswscale/utils.c#L811-L816)） |
| 源矩阵留 `UNSPECIFIED`，走 legacy 默认 | 偏色（按 BT.601 解 BT.709） | [utils.c:1214-1217](../../../ffmpeg/libswscale/utils.c#L1214-L1217) 用 `SWS_CS_DEFAULT`=5 |
| 用 `AVColorSpace` 值直接当 `SWS_CS_*` | 多数对上，BT.2020(9/10) 与 YCgCo(8) 会错 | [swscale.h:458-465](../../../ffmpeg/libswscale/swscale.h#L458-L465)、[yuv2rgb.c:61-66](../../../ffmpeg/libswscale/yuv2rgb.c#L61-L66) |
| 目标 RGB24 的 range 未置 full | sws 内部会强制置；反填回帧元数据则误导下游 | [utils.c:921-928](../../../ffmpeg/libswscale/utils.c#L921-L928) |
| `chroma_location` 留 `UNSPECIFIED` | 不是偏色，是色度边缘错半像素 | [format.c:578-590](../../../ffmpeg/libswscale/format.c#L578-L590) 默认 CENTER 并标 `incomplete` |
| `flags` 里放了多个 scaler 位 | 初始化直接 `EINVAL`，与颜色无关 | [utils.c:1268-1272](../../../ffmpeg/libswscale/utils.c#L1268-L1272) |

最小正确写法：`src_range=MPEG` + 源 csp `BT709`（即 `SWS_CS_ITU709`）+ 目标 `RGB24`（range
自动 full）+ 明确的 `chroma_location`。**三者都要给；任何一个留 `UNSPECIFIED` 都不报错，
只会悄悄变色。**

---

## 7. 逐步走查：libswresample

### 步骤 8 — `swr_alloc_set_opts2` / `swr_init` / `swr_convert` 处理链

整体流水为 `in → postin → midbuf → preout → out`（依次 in_convert / rematrix / resample /
dither+out_convert，任一段可被指针别名跳过）。

**`swr_alloc_set_opts2`**（[swresample.c:54](../../../ffmpeg/libswresample/swresample.c#L54)）只是把
6 个参数依次写成 AVOption（`ochl`/`osf`/`osr` 再 `ichl`/`isf`/`isr`），并各自调
`swri_check_chlayout` 校验布局。**参数顺序极易搞错：先 output 四项再 input 四项**，写成 in 在前不会
编译失败只会静默反着配。采样率合法性则推迟到 `swr_init`
（[swresample.c:171-172](../../../ffmpeg/libswresample/swresample.c#L171-L172)，`<= 0` 报 `EINVAL`）。

**`swr_init`**（[swresample.c:156](../../../ffmpeg/libswresample/swresample.c#L156)）决定四件事：
① 是否需 rematrix（[swresample.c:248](../../../ffmpeg/libswresample/swresample.c#L248)）——
布局相同但 `rematrix_volume != 1.0` 也算；② 建矩阵
（[swresample.c:265](../../../ffmpeg/libswresample/swresample.c#L265) 调 `swri_rematrix_build`，
[rematrix.c:713](../../../ffmpeg/libswresample/rematrix.c#L713)），其返回值 `mixing` 语义微妙——
**1 表示「某输出声道是单源拷贝或静音」**（见
[rematrix.c:739-750](../../../ffmpeg/libswresample/rematrix.c#L739-L750)），后续用来限制内部格式并
禁止 DSD 混音；③ 选内部样本格式
（[swresample.c:274](../../../ffmpeg/libswresample/swresample.c#L274) 起：DSD→PCM 用 `FLTP`，
两端 ≤16bit 且同速率用 `S16P`，两端 S32P 无混音同速率用 `S32P`，再退 `FLTP`、`DBLP`）；
④ 建重采样器（[swresample.c:338](../../../ffmpeg/libswresample/swresample.c#L338)，仅当速率不同或
`SWR_FLAG_RESAMPLE` 置位；**只支持 s16p/s32p/fltp/dblp**，
[swresample.c:350](../../../ffmpeg/libswresample/swresample.c#L350)）。另
[swresample.c:378](../../../ffmpeg/libswresample/swresample.c#L378) 算 `resample_first`。

**`swr_convert`**（[swresample.c:776](../../../ffmpeg/libswresample/swresample.c#L776)）三条出口：
未初始化 → `EINVAL`；有重采样器（[swresample.c:829](../../../ffmpeg/libswresample/swresample.c#L829)）
→ 直接 `swr_convert_internal`，输出多少算多少，可能**远少于** `out_count`；无重采样器 → 先倒出
`in_buffer` 再多退少补，[swresample.c:858](../../../ffmpeg/libswresample/swresample.c#L858) 在
`in_count > out_count` 时重排/扩容，
[swresample.c:881](../../../ffmpeg/libswresample/swresample.c#L881) 把剩余输入缓存 ——
**这就是「输出帧数 ≠ 输入帧数」的直接原因之一**。`in_arg == NULL && in_count == 0` 是
**flush**：[swresample.c:814-822](../../../ffmpeg/libswresample/swresample.c#L814-L822) 调
`s->resampler->flush(s)` 并置 `flushed = 1`，吐出滤波器组尾音。

**`swr_convert_internal`**（[swresample.c:642](../../../ffmpeg/libswresample/swresample.c#L642)）先按需
`swri_realloc_audio` 分配 `postin/midbuf/preout`，再用指针别名判断「这步其实不需要」：

```c
if (s->int_sample_fmt == s->in_sample_fmt && s->in.planar && !s->channel_map) postin = in;
if (s->resample_first ? !s->rematrix : !s->resample)  midbuf = postin;
if (s->resample_first ? !s->resample : !s->rematrix)  preout = midbuf;
```

当 `int_sample_fmt == out_sample_fmt && out.planar` 时可能直接 `copy(out, in, out_count)` 返回
（[swresample.c:687-694](../../../ffmpeg/libswresample/swresample.c#L687-L694)），**完全不经过任何
转换函数**。四个真实阶段在
[swresample.c:704-716](../../../ffmpeg/libswresample/swresample.c#L704-L716)
（`swri_audio_convert` / `resample` / `swri_rematrix`）；若有 `dither.method` 再插噪声
（[swresample.c:720-735](../../../ffmpeg/libswresample/swresample.c#L720-L735)，
`dither_count = FFMAX(out_count, 1<<16)`），最后由
[swresample.c:767](../../../ffmpeg/libswresample/swresample.c#L767) 落成目标格式。

**抖动默认不开**：`swri_dither_init`（[dither.c:80](../../../ffmpeg/libswresample/dither.c#L80)）按 (in_fmt,out_fmt)
算 `scale`（浮点入 → S32/S16/U8 分别得 `1/(1<<31)`、`1/(1<<15)`、`1/(1<<7)`；S32→S16 得 `1<<16`），
`scale == 0` 时**直接关掉** `dither.method`
（[dither.c:106-109](../../../ffmpeg/libswresample/dither.c#L106-L109)）。`dither_method` 默认值 `0`
（[options.c:72](../../../ffmpeg/libswresample/options.c#L72)）而非 `auto`，所以**除非显式设置，
重采样与降位深都无抖动**；噪声整形另按输出采样率在 `filters[]` 查表
（[dither.c:116-125](../../../ffmpeg/libswresample/dither.c#L116-L125)）。

### 步骤 10 — 延迟与输出样本数

`swr_get_delay(s, base)`（[swresample.c:934](../../../ffmpeg/libswresample/swresample.c#L934)）：
有重采样器则转调 `resampler->get_delay`，否则用 `in_buffer_count` 折算。实现见
[resample.c:408-416](../../../ffmpeg/libswresample/resample.c#L408-L416)，把 `filter_length`、
`phase_count`、`index`、`frac` 都算进去，所以**延迟不是「半个滤波器长度」**而是精确到小数相位。
`swr_get_out_samples`（[swresample.c:942](../../../ffmpeg/libswresample/swresample.c#L942)）转调
[resample.c:418-435](../../../ffmpeg/libswresample/resample.c#L418-L435)：

```c
int64_t num = s->in_buffer_count + 2LL + in_samples;   /* +2 是上界余量 */
num = (num * c->phase_count - c->index);
num = av_rescale_rnd(num, out_rate, in_rate * phase_count, AV_ROUND_UP) + 2;
```

两个 `+2` 是**上界余量**（注释：「should not be needed currently」）。按它分配的理由：`out_count`
是「空间」不是「期望」，返回值才是真实产出；分配不足 → 输入被缓进 `in_buffer`
（[swresample.c:881](../../../ffmpeg/libswresample/swresample.c#L881)），本次输出变少，调用方若拿
「输入×比例」当下次预期就会累积漂移。ASSERT_LEVEL>1 时内部会校验 `ret <= max_output`
（[swresample.c:788](../../../ffmpeg/libswresample/swresample.c#L788)）。

**帧级封装** `swr_convert_frame`（[swresample_frame.c:139](../../../ffmpeg/libswresample/swresample_frame.c#L139)）：
未初始化会自动 `swr_config_frame` + `swr_init`，已初始化则用 `config_changed` 报
`AVERROR_INPUT_CHANGED`/`AVERROR_OUTPUT_CHANGED`；`out->linesize[0]` 为 0 时自动推算容量
（[swresample_frame.c:157-162](../../../ffmpeg/libswresample/swresample_frame.c#L157-L162)）：
`nb_samples = swr_get_delay(s, out_sample_rate) + 3`，若 `in` 存在再叠加
`in->nb_samples * out_sample_rate / in_sample_rate`（`+3` 与 `+2` 同性质，是保守余量）。

---

## 8. 反直觉之处（实测）

1. **默认 scaler 的三个分支完全相同**：缩小、放大、其它三支全部赋 `SWS_BICUBIC`
   （[utils.c:1258-1267](../../../ffmpeg/libswscale/utils.c#L1258-L1267)），第一眼会以为按方向选
   滤波器，实际是历史残留，三支等价。

2. **本仓库没有 `SWS_MAX_SLICES`**。全树 0 命中；只有 `SWS_MAX_THREADS 8192`
   （[swscale_internal.h:58](../../../ffmpeg/libswscale/swscale_internal.h#L58)）作为
   `validate_params` 钳位（[swscale.c:1529](../../../ffmpeg/libswscale/swscale.c#L1529)）。
   `num_slices` 是运行时算的（[graph.c:236-241](../../../ffmpeg/libswscale/graph.c#L236-L241)），
   无固定上限。另外 `sws_receive_slice` 在输入没收齐时返回 `EAGAIN` 而非部分结果
   （[swscale.c:1396-1398](../../../ffmpeg/libswscale/swscale.c#L1396-L1398)）：分片 `send_slice`
   的收益是「边解码边送入」，但**取输出必须等整帧**。

3. **`swr_convert` 输入不够时只是返回值变少，不报错**。无重采样器时剩余输入进 `in_buffer`
   （[swresample.c:881](../../../ffmpeg/libswresample/swresample.c#L881)）；有重采样器时由
   `consumed` 决定（[swresample.c:577-581](../../../ffmpeg/libswresample/swresample.c#L577-L581)）。
   两种情况都只表现为「本次产出少 + 延迟变大」。

4. **`swri_rematrix_build` 返回 1 表示「可以纯拷贝」，不是出错**
   （[rematrix.c:739-750](../../../ffmpeg/libswresample/rematrix.c#L739-L750)）。该值被赋给
   `mixing`，用来决定内部格式与 DSD 限制。

5. **直接循环调 `sws_scale` 是单线程的**，即使 `threads > 1` 且 `slice_ctx` 已建好 ——
   [swscale.c:1706](../../../ffmpeg/libswscale/swscale.c#L1706) 只换成 `slice_ctx[0]`，
   真正并行要经 `sws_receive_slice`。

---

## 9. Handoff：滤镜链与 sws/swr 的职责边界

`scale` 滤镜内部也在调 `sws` —— **滤镜负责「策略」与帧生命周期，sws/swr 只负责「这一次转换的
算法」**。

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| `vf_scale` 持有**未 init** 的 `sws_alloc_context()`，先把 `threads` 置 0 以便判断用户是否显式设置 | 一个跨帧复用的 `SwsContext` | [vf_scale.c:321](../../../ffmpeg/libavfilter/vf_scale.c#L321)、[vf_scale.c:326](../../../ffmpeg/libavfilter/vf_scale.c#L326) |
| `flags_str` 经 `av_opt_set(..., "sws_flags", ...)` 转成 `SWS_*` 位；用户未指定线程则用 `ff_filter_get_nb_threads(ctx)` | context 的 `flags` 与 `threads`（后者决定 graph 的 `num_threads`） | [vf_scale.c:417](../../../ffmpeg/libavfilter/vf_scale.c#L417)、[vf_scale.c:432-433](../../../ffmpeg/libavfilter/vf_scale.c#L432-L433) |
| 输入帧的 `colorspace`/`color_range`/`chroma_location`，可被 `in_color_matrix`/`in_range`/`in_chroma_loc` 覆盖 | 写回 `in->colorspace`、`in->color_range` 再交给 sws | [vf_scale.c:842-850](../../../ffmpeg/libavfilter/vf_scale.c#L842-L850) |
| 输出链路的 `colorspace`/`color_range`（`out_color_matrix`/`out_range` 决定，默认继承输入） | `out->colorspace`、`out->color_range`；**这是 sws 的输入参数** | [vf_scale.c:744-745](../../../ffmpeg/libavfilter/vf_scale.c#L744-L745)、[vf_scale.c:861-862](../../../ffmpeg/libavfilter/vf_scale.c#L861-L862) |
| 格式完全相同时提前短路，根本不进 sws | 原帧（转移所有权） | [vf_scale.c:892](../../../ffmpeg/libavfilter/vf_scale.c#L892) → `sws_is_noop`（[format.c:717](../../../ffmpeg/libswscale/format.c#L717)） |
| 已分配的 `out`（`ff_get_video_buffer`） | `sws_scale_frame` 见 `dst->data[0]` 非空就直接写，不再 ref/分配 | [vf_scale.c:835](../../../ffmpeg/libavfilter/vf_scale.c#L835) + [swscale.c:1475](../../../ffmpeg/libswscale/swscale.c#L1475) |
| `af_aresample` 的 in/out link 参数 | `swr_alloc_set_opts2` 的 out/in 各四项 | [af_aresample.c:141](../../../ffmpeg/libavfilter/af_aresample.c#L141) |
| 每帧 `n_in` 与 `ratio`，叠加 `swr_get_delay` 估容量 | `swr_convert` 的 `out_count`；返回值才是真实 `nb_samples` | [af_aresample.c:261](../../../ffmpeg/libavfilter/af_aresample.c#L261)、[af_aresample.c:267-269](../../../ffmpeg/libavfilter/af_aresample.c#L267-L269)、[af_aresample.c:296](../../../ffmpeg/libavfilter/af_aresample.c#L296) |
| flush 阶段（无输入） | `swr_convert(..., NULL, 0)` 吐出滤波器组尾音 | [af_aresample.c:328](../../../ffmpeg/libavfilter/af_aresample.c#L328) |

**边界原则**：该不该转、转到什么由滤镜/link 协商（`config_props`、`query_formats`）决定；怎么转
由 sws/swr 决定（后端选择、scaler、抖动、线程）。sws 会**静默修正**部分参数（RGB 的 range、
YUVJ 的 range、默认 BT.601 矩阵），依赖原始元数据的调用方需在调 sws 前自行保存。

---

## 10. 未确认项

- `libswscale/vulkan/` 的 pass 切分与 `SWS_BACKEND_SPIRV` 启用条件未展开（仅确认硬件帧只接受
  Vulkan，[swscale.c:1586-1588](../../../ffmpeg/libswscale/swscale.c#L1586-L1588)）；`SwsOpList`
  生成器在 range/matrix 组合上的完整正确性未逐条核对，本文只引用 `fmt_encode_range` 的
  limited/full 分支。
- soxr 引擎的 `get_delay`/`get_out_samples`
  （[soxr_resample.c:99](../../../ffmpeg/libswresample/soxr_resample.c#L99)、
  [soxr_resample.c:116](../../../ffmpeg/libswresample/soxr_resample.c#L116)）与内置 swr 引擎的数值
  差异未实测；`SWS_BITEXACT`/`SWS_ACCURATE_RND` 在各 SIMD 内核上的差异亦未验证（仅确认前者会与
  `SWS_DITHER_ED` 一起重置 `dither_error`，见
  [swscale.c:1110](../../../ffmpeg/libswscale/swscale.c#L1110)、
  [graph.c:372](../../../ffmpeg/libswscale/graph.c#L372)）。
