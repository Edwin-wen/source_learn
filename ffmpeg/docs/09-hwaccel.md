---
doc_id: 09-hwaccel
title: 硬件加速抽象：AVHWDeviceContext / AVHWFramesContext、hwaccel 解码回调、取回 CPU 与零拷贝滤镜链
owner: hwaccel
status: done
confidence: high
generated_at: 2026-12-14
---

# 硬件加速抽象（libavutil/hwcontext + libavcodec/hwaccel + libavfilter 硬件滤镜）

## 1. 一句话定位

讲清 FFmpeg 的硬件加速**抽象层**：一个「设备上下文」和「帧池上下文」怎么被后端 `hwcontext_*.c` 填出来，
解码器怎么通过 `ff_get_format` 选中硬件格式并挂上 `AVHWAccel` 回调，帧怎么在显存和内存之间搬（以及为什么贵），
以及 `hwupload` / `scale_vaapi` / `hwdownload` 这条链怎样做到零拷贝。

**不讲**：具体哪个 GPU 驱动有什么 bug（只举 VAAPI/CUDA 作为后端范式）、libavfilter 图协商的通用规则（见 05 篇）、
具体 codec 的码流语法（见 03 篇）。

---

## 2. 主时序图

VAAPI 硬解 → 取回 CPU 的完整路径（`-hwaccel vaapi` 不带 `-hwaccel_output_format`）：

```mermaid
sequenceDiagram
    participant App as 应用 / fftools
    participant Dec as libavcodec/decode.c
    participant Hw as AVHWAccel (vaapi_h264)
    participant FC as AVHWFramesContext (VAAPI)
    participant Dev as AVHWDeviceContext (VADisplay)
    participant VA as libva / 驱动

    App->>Dev: av_hwdevice_ctx_create(VAAPI)
    Dev->>VA: vaInitialize (vaapi_device_create)
    Dev->>VA: vaQueryImageFormats (vaapi_device_init)
    Note over Dev: 记下 formats[]，决定 transfer 能出哪些 sw_format

    App->>Dec: avcodec_send_packet → 首次 get_format
    Dec->>Dec: ff_get_format(fmt[]) —— 硬件格式排在前面
    Dec->>App: avctx->get_format(avctx, choices)
    App-->>Dec: 返回 AV_PIX_FMT_VAAPI
    Dec->>Hw: hwaccel_init → hwaccel->init = ff_vaapi_decode_init
    Hw->>Dec: ff_decode_get_hw_frames_ctx(VAAPI)
    Dec->>FC: avcodec_get_hw_frames_parameters → hwa->frame_params
    Dec->>FC: av_hwframe_ctx_init → vaapi_frames_init
    FC->>VA: vaCreateSurfaces × initial_pool_size（常数池）
    Hw->>VA: vaCreateContext(surface_ids, nb_surfaces)

    Dec->>Hw: FF_HW_CALL(start_frame)
    Dec->>Hw: FF_HW_CALL(decode_slice) × N
    Dec->>Hw: FF_HW_SIMPLE_CALL(end_frame) → vaEndPicture
    Note over Hw,VA: 输出 AVFrame.data[3] = VASurfaceID（整数句柄，非指针）

    App->>Dec: av_hwframe_transfer_data(dst_cpu, src_hw)
    Dec->>FC: transfer_data_from = vaapi_transfer_data_from
    FC->>VA: vaSyncSurface（强制等 GPU 解码完）
    FC->>VA: vaCreateImage + vaGetImage（surface → image，显存内拷贝）
    FC->>FC: av_frame_copy(dst, map) → memcpy 到系统内存
```

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVHWDeviceContext` | [hwcontext.h:63](../../../ffmpeg/libavutil/hwcontext.h#L63) | 公共设备句柄；`type` 标识后端，`hwctx` 指向后端私有结构 |
| `FFHWDeviceContext` | [hwcontext.c:96](../../../ffmpeg/libavutil/hwcontext.c#L96) | `AVHWDeviceContext` 的内层包装，多一个 `hw_type` 和派生来源 `source_device` |
| `HWContextType` | [hwcontext_internal.h:30](../../../ffmpeg/libavutil/hwcontext_internal.h#L30) | 后端 vtable：`device_create` / `frames_init` / `transfer_data_from` / `map_to` 等 |
| `AVHWFramesContext` | [hwcontext.h:118](../../../ffmpeg/libavutil/hwcontext.h#L118) | 帧池描述：`format`(硬件格式) + `sw_format`(真实内存布局) + `pool` + `initial_pool_size` |
| `FFHWFramesContext` | [hwcontext_internal.h:102](../../../ffmpeg/libavutil/hwcontext_internal.h#L102) | 帧池内层，含 `pool_internal`、`transfer_pool`、派生源 `source_frames` |
| `HWMapDescriptor` | [hwcontext_internal.h:137](../../../ffmpeg/libavutil/hwcontext_internal.h#L137) | 一次映射的凭据：`source` 帧 + `unmap` 回调，挂在 `dst->buf[0]` 上 |
| `AVVAAPIDeviceContext` | [hwcontext_vaapi.h:68](../../../ffmpeg/libavutil/hwcontext_vaapi.h#L68) | `VADisplay` + `driver_quirks`，即 `device_ctx->hwctx` |
| `AVVAAPIFramesContext` | [hwcontext_vaapi.h:88](../../../ffmpeg/libavutil/hwcontext_vaapi.h#L88) | `surface_ids[]` / `nb_surfaces`，即 `frames_ctx->hwctx` |
| `AVCUDADeviceContext` | [hwcontext_cuda.h:44](../../../ffmpeg/libavutil/hwcontext_cuda.h#L44) | `CUcontext` + `CUstream` |
| `FFHWAccel` | [hwaccel_internal.h:34](../../../ffmpeg/libavcodec/hwaccel_internal.h#L34) | 解码器侧 vtable：`start_frame` / `decode_slice` / `end_frame` / `init` / `frame_params` |
| `AVCodecHWConfigInternal` | [hwconfig.h:25](../../../ffmpeg/libavcodec/hwconfig.h#L25) | 把「某个硬件像素格式」绑定到「某个 FFHWAccel + 设备类型 + 配置方式」 |

要点：**`AVHWFramesContext` 的两个格式字段不是一回事**。`format` 是 `AV_PIX_FMT_VAAPI` 这类带
`AV_PIX_FMT_FLAG_HWACCEL` 标记的**句柄格式**（[pixdesc.c:1410](../../../ffmpeg/libavutil/pixdesc.c#L1410)），
`sw_format` 才描述数据真实布局（NV12/YUV420P/…）。所有做内存操作的代码只认 `sw_format` 或它的 CPU 镜像。

---

## 4. 逐步走查

### 4.1 建设备：`av_hwdevice_ctx_create`

1. **调用方**传 `&device_ref`、`AV_HWDEVICE_TYPE_VAAPI`、设备路径（可为 NULL）、opts。
   [hwcontext.c:673](../../../ffmpeg/libavutil/hwcontext.c#L673)。

2. 内部先 `av_hwdevice_ctx_alloc(type)`（[hwcontext.c:177](../../../ffmpeg/libavutil/hwcontext.c#L177)）。
   它在 [hwcontext.c:33](../../../ffmpeg/libavutil/hwcontext.c#L33) 的静态表 `hw_table[]` 里按 `type` 找后端，
   找到后**只分配 `sizeof(AVHWDeviceContext)`**，再按 `hw_type->device_hwctx_size` 单独给 `ctx->hwctx`
   开一块（[hwcontext.c:199](../../../ffmpeg/libavutil/hwcontext.c#L199)）。
   → 这就是「公共结构 + 后端私有结构」的分离方式：`ctx->hwctx` 由 libavutil 统一 `av_mallocz`，后端只管填内容。

3. 返回 `AVBufferRef`，`buf->data` 指向 `AVHWDeviceContext`，释放回调是 `hwdevice_ctx_free`，
   它先调 `device_uninit` 再调用户的 `free`（[hwcontext.c:158](../../../ffmpeg/libavutil/hwcontext.c#L158) 起）——
   顺序有讲究，见 §6。

4. `device_create` 由后端实现：VAAPI 的 `vaapi_device_create`（[hwcontext_vaapi.c:1714](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L1714)）
   按 `connection_type=drm|x11|win32` 顺序试打开 `/dev/dri/renderD128..`，最后 `vaInitialize`，
   把 `VADisplay` 写进 `AVVAAPIDeviceContext.display`。CUDA 的 `cuda_device_create`
   （[hwcontext_cuda.c:875](../../../ffmpeg/libavutil/hwcontext_cuda.c#L875)）则 `cuDeviceGet` + 建 context + 建 stream。

5. `av_hwdevice_ctx_init`（[hwcontext.c:224](../../../ffmpeg/libavutil/hwcontext.c#L224)）调 `device_init`。
   VAAPI 在这里 `vaQueryImageFormats` 填充 `ctx->formats[]`（[hwcontext_vaapi.c:417](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L417)），
   并识别驱动 quirk。**这一步决定了后面能 download 成哪些 sw_format**。
   CUDA 侧 `device_init` 做的是加载 `cuda_dl` 函数表。

### 4.2 建帧池：`av_hwframe_ctx_alloc` + `av_hwframe_ctx_init`

6. `av_hwframe_ctx_alloc(device_ref)`（[hwcontext.c:267](../../../ffmpeg/libavutil/hwcontext.c#L267)）
   从 device 上下文里取出 `hw_type`（[hwcontext.c:269](../../../ffmpeg/libavutil/hwcontext.c#L269)），
   按 `frames_hwctx_size` 分配 `ctx->hwctx`（[hwcontext.c:285](../../../ffmpeg/libavutil/hwcontext.c#L285)），
   然后 `av_buffer_ref(device_ref)` 挂在 `ctx->device_ref` 上（**帧池持有设备引用，设备比帧池活得久**）。
   出来时 `format`/`sw_format` 都是 `AV_PIX_FMT_NONE`（[hwcontext.c:301](../../../ffmpeg/libavutil/hwcontext.c#L301) 后两行）。

7. **调用方必须自己填四个字段**：`format`、`sw_format`、`width`、`height`
   （[hwcontext.h:200](../../../ffmpeg/libavutil/hwcontext.h#L200)、[hwcontext.h:213](../../../ffmpeg/libavutil/hwcontext.h#L213)、
   [hwcontext.h:220](../../../ffmpeg/libavutil/hwcontext.h#L220)）。可选填 `pool` 和 `initial_pool_size`
   （[hwcontext.h:181](../../../ffmpeg/libavutil/hwcontext.h#L181)、[hwcontext.h:190](../../../ffmpeg/libavutil/hwcontext.h#L190)）。

8. `av_hwframe_ctx_init`（[hwcontext.c:347](../../../ffmpeg/libavutil/hwcontext.c#L347)）做三件事：
   - 校验 `format` 是否在 `hw_type->pix_fmts` 白名单里（[hwcontext.c:360](../../../ffmpeg/libavutil/hwcontext.c#L360)）；
   - `av_image_check_size` 校验尺寸；
   - 调 `frames_init`（[hwcontext.c:377](../../../ffmpeg/libavutil/hwcontext.c#L377)），后端在此建真池。

9. VAAPI 的 `vaapi_frames_init`（[hwcontext_vaapi.c:575](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L575)）：
   拼 `VASurfaceAttrib`（memory type / pixel format）→ 若 `initial_pool_size > 0` 就分配
   `surface_ids[]` 数组（[hwcontext_vaapi.c:645](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L645)）→
   注册 `pool_internal`（[hwcontext_vaapi.c:663](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L663)）→
   最后**真的 alloc 一张 surface 去试 `vaDeriveImage`**（[hwcontext_vaapi.c:694](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L694)），
   得出 `derive_works`。这个探测结果直接决定 §5 的拷贝次数。
   CUDA 的 `cuda_frames_init`（[hwcontext_cuda.c:307](../../../ffmpeg/libavutil/hwcontext_cuda.c#L307)）算 `tex_alignment`、
   调 `av_image_get_buffer_size` 求设备缓冲大小、注册 `cuda_pool_alloc`（[hwcontext_cuda.c:421](../../../ffmpeg/libavutil/hwcontext_cuda.c#L421)）。

10. 若 `initial_pool_size > 0`，`av_hwframe_ctx_init` 末尾会 `hwframe_pool_prealloc`
    （[hwcontext.c:387](../../../ffmpeg/libavutil/hwcontext.c#L387) → [hwcontext.c:319](../../../ffmpeg/libavutil/hwcontext.c#L319)）
    先把整池 surface 都 alloc 出来。**这一步失败就直接返回错误，不会退化成动态池。**
    注意这个分支只在池被设成正数时才进——而 VAAPI 解码器在现代 libva 下反而把池设成 0
    （见 §7 坑 6），所以"硬解一定预分配"这个直觉是错的。

### 4.3 从池里拿一帧：`av_hwframe_get_buffer`

11. 入口 [hwcontext.c:564](../../../ffmpeg/libavutil/hwcontext.c#L564)。若 `ctx->pool` 为空返回 `EINVAL`；
    否则 `frame->hw_frames_ctx = av_buffer_ref(hwframe_ref)` 后调 `hw_type->frames_get_buffer`
    （[hwcontext.c:607](../../../ffmpeg/libavutil/hwcontext.c#L607)）。

12. VAAPI 的实现非常短（[hwcontext_vaapi.c:737](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L737)）：
    从池里取一个 `VASurfaceID`，**塞进 `frame->data[3]`**，`data[0..2]` 保持 NULL
    （[hwcontext_vaapi.c:743](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L743)）。
    真正的 `VASurfaceID` 是在 `vaapi_pool_alloc` 里 `vaCreateSurfaces`（[hwcontext_vaapi.c:545](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L545)）
    并把 ID 直接当指针存进 `AVBufferRef`（[hwcontext_vaapi.c:556](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L556)）。

    对照：D3D11 把 texture 放 `data[0]`、index 放 `data[1]`（[hwcontext_d3d11va.c:356-357](../../../ffmpeg/libavutil/hwcontext_d3d11va.c#L356-L357)）；
    CUDA 把 `CUdeviceptr` 放 `data[i]`（[hwcontext_cuda.c:436](../../../ffmpeg/libavutil/hwcontext_cuda.c#L436) 之后的
    `av_image_fill_arrays`）。**放置位置不统一**，这是通用代码的第一大坑。

### 4.4 解码路径：`ff_get_format` → `hwaccel_init` → 回调

13. codec 在自己的 `get_pixel_format` 里把候选格式列表交给 `ff_get_format`
    （如 [mpeg12dec.c:863](../../../ffmpeg/libavcodec/mpeg12dec.c#L863)）。列表约定：**硬件格式在前，软件格式在最后**
    （[decode.c:1284](../../../ffmpeg/libavcodec/decode.c#L1284) 就是拿 `fmt[n-1]` 判断末尾是不是软件格式）。

14. `ff_get_format`（[decode.c:1270](../../../ffmpeg/libavcodec/decode.c#L1270)）复制一份 `choices[]`，
    然后进入 `for(;;)`：**每次迭代先 `ff_hwaccel_uninit(avctx)`**（[decode.c:1297](../../../ffmpeg/libavcodec/decode.c#L1297)），
    再调用户的 `avctx->get_format`（[decode.c:1299](../../../ffmpeg/libavcodec/decode.c#L1299)）。
    → 返回值是用户选的像素格式；返回 `AV_PIX_FMT_NONE` 表示放弃。

15. 拿到 `user_choice` 后：校验它确实在候选表里（否则报错返回）；再在
    `ffcodec(avctx->codec)->hw_configs[]` 里按 `pix_fmt` 线性查找对应配置
    （[decode.c:1332](../../../ffmpeg/libavcodec/decode.c#L1332)）。找不到 → 说明是纯软件格式，直接返回。

16. 找到配置后按 `config->methods` 分四种情况校验（[decode.c:1346](../../../ffmpeg/libavcodec/decode.c#L1346)）：
    `HW_FRAMES_CTX` 要求 `avctx->hw_frames_ctx->format == user_choice`；
    `HW_DEVICE_CTX` 要求 `hw_device_ctx->type == config->device_type`；
    `INTERNAL` / `AD_HOC` 不校验。任一不符就 `goto try_again`。

17. `try_again`（[decode.c:1389](../../../ffmpeg/libavcodec/decode.c#L1389)）把这个格式从 `choices[]` 里删掉、`--n`，
    **回到 1299 重新问用户**。所以 `get_format` 回调可能被调用多次。

18. 校验通过且 `hw_config->hwaccel` 非空，就 `hwaccel_init`（[decode.c:1382](../../../ffmpeg/libavcodec/decode.c#L1382) → [decode.c:1223](../../../ffmpeg/libavcodec/decode.c#L1223)）：
    按 `priv_data_size` 分配 `avctx->internal->hwaccel_priv_data`（[decode.c:1235](../../../ffmpeg/libavcodec/decode.c#L1235)），
    设 `avctx->hwaccel = &hwaccel->p`（[decode.c:1242](../../../ffmpeg/libavcodec/decode.c#L1242)），
    再调 `hwaccel->init`。**init 失败会把 `hwaccel` 和私有数据都清掉并返回错误**，然后 `goto try_again`。

19. `ff_vaapi_decode_init`（[vaapi_decode.c:705](../../../ffmpeg/libavcodec/vaapi_decode.c#L705)）里：
    `ff_decode_get_hw_frames_ctx(avctx, AV_HWDEVICE_TYPE_VAAPI)`（[vaapi_decode.c:714](../../../ffmpeg/libavcodec/vaapi_decode.c#L714)）→
    若用户已给 `hw_frames_ctx` 就直接用；否则走
    `avcodec_get_hw_frames_parameters` + `av_hwframe_ctx_init`（[decode.c:1136](../../../ffmpeg/libavcodec/decode.c#L1136)、[decode.c:1152](../../../ffmpeg/libavcodec/decode.c#L1152)）
    自己造一个。最后 `vaCreateContext`，把 `surface_ids[]` 注册成 render target（[vaapi_decode.c:728](../../../ffmpeg/libavcodec/vaapi_decode.c#L728)）。

20. `avcodec_get_hw_frames_parameters`（[decode.c:1161](../../../ffmpeg/libavcodec/decode.c#L1161)）是「**让 codec 告诉框架池要多大**」的钩子：
    `av_hwframe_ctx_alloc`（[decode.c:1184](../../../ffmpeg/libavcodec/decode.c#L1184)）→ 填 `priv_data` →
    调 `hwa->frame_params`（[decode.c:1198](../../../ffmpeg/libavcodec/decode.c#L1198)）。
    VAAPI 的实现 `ff_vaapi_common_frame_params`（[vaapi_decode.c:681](../../../ffmpeg/libavcodec/vaapi_decode.c#L681)）
    里按 codec 给 `initial_pool_size`：H.264/HEVC/AV1 是 `1 + 16`、VP9 是 `1 + 8`
    （[vaapi_decode.c:644](../../../ffmpeg/libavcodec/vaapi_decode.c#L644) 起）。框架再额外补 `extra_hw_frames` 和帧线程数。

21. 真正解码时，codec 通过宏调回调（宏定义在 [hwaccel_internal.h:174](../../../ffmpeg/libavcodec/hwaccel_internal.h#L174)、
    [hwaccel_internal.h:180](../../../ffmpeg/libavcodec/hwaccel_internal.h#L180)）：
    `FF_HW_CALL(avctx, start_frame, buf_ref, buf, size)`（[h264dec.c:751](../../../ffmpeg/libavcodec/h264dec.c#L751)）→
    `FF_HW_CALL(avctx, decode_slice, ...)` 每片一次（[h264dec.c:759](../../../ffmpeg/libavcodec/h264dec.c#L759)）→
    `FF_HW_SIMPLE_CALL(avctx, end_frame)`（[h264_picture.c:208](../../../ffmpeg/libavcodec/h264_picture.c#L208)）。
    `decode_params` 是可选的（用 `FF_HW_HAS_CB` 判空，[h264dec.c:785](../../../ffmpeg/libavcodec/h264dec.c#L785)）。

22. `vaapi_h264_end_frame`（[vaapi_h264.c:319](../../../ffmpeg/libavcodec/vaapi_h264.c#L319)）→ `ff_vaapi_decode_issue`
    （[vaapi_h264.c:326](../../../ffmpeg/libavcodec/vaapi_h264.c#L326) → [vaapi_decode.c:176](../../../ffmpeg/libavcodec/vaapi_decode.c#L176)）：
    `vaBeginPicture(output_surface)`（[vaapi_decode.c:191](../../../ffmpeg/libavcodec/vaapi_decode.c#L191)）→
    两次 `vaRenderPicture`（参数缓冲 + slice 缓冲）→ `vaEndPicture`（[vaapi_decode.c:218](../../../ffmpeg/libavcodec/vaapi_decode.c#L218)）。
    **`vaEndPicture` 返回不代表解码完成**，只是提交；同步发生在别处（§5）。

23. `AVHWAccel` 的表达方式：一个 codec × 一个后端 = 一个 `const FFHWAccel` 静态常量，
    例如 [vaapi_h264.c:397](../../../ffmpeg/libavcodec/vaapi_h264.c#L397) 的 `ff_h264_vaapi_hwaccel`，
    里面 `.start_frame/.end_frame/.decode_slice/.init/.uninit/.frame_params/.priv_data_size`
    全是指针，没有虚函数表之外的运行时状态。所有实例在 [hwaccels.h:22](../../../ffmpeg/libavcodec/hwaccels.h#L22) 起
    以 `extern const struct FFHWAccel` 声明，再由 `hwconfig.h` 的 `HWACCEL_VAAPI(codec)` 宏
    （[hwconfig.h:72](../../../ffmpeg/libavcodec/hwconfig.h#L72)）绑到具体 codec 的 `hw_configs[]` 里。

### 4.5 取回 CPU：`av_hwframe_transfer_data`

24. 入口 [hwcontext.c:498](../../../ffmpeg/libavutil/hwcontext.c#L498) 按「谁有 `hw_frames_ctx`」三路分派：

    | 场景 | 走哪个回调 |
    | --- | --- |
    | src 有、dst 无（硬件→内存） | `src_ctx->hw_type->transfer_data_from`（[hwcontext.c:532](../../../ffmpeg/libavutil/hwcontext.c#L532)） |
    | src 无、dst 有（内存→硬件） | `dst_ctx->hw_type->transfer_data_to` |
    | 两边都有（硬件→硬件） | 先 src 的 `transfer_data_from`，`ENOSYS` 再 dst 的 `transfer_data_to`（[hwcontext.c:511](../../../ffmpeg/libavutil/hwcontext.c#L511) 起） |

25. 若 `dst->buf[0]` 为空（[hwcontext.c:502](../../../ffmpeg/libavutil/hwcontext.c#L502)），先转
    `transfer_data_alloc`（[hwcontext.c:448](../../../ffmpeg/libavutil/hwcontext.c#L448)）：
    问后端 `transfer_get_formats` 要支持的 CPU 格式、取第一个（或用户指定的 `dst->format`）、
    用 `av_hwframe_get_transfer_buffer`（[hwcontext.c:442](../../../ffmpeg/libavutil/hwcontext.c#L442)）从
    `transfer_pool` 分配缓冲，**再递归调回自己**。

26. VAAPI 的 `vaapi_transfer_data_from`（[hwcontext_vaapi.c:971](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L971)）：
    先 `vaapi_map_frame(..., AV_HWFRAME_MAP_READ)`，再 `av_frame_copy(dst, map)`
    （[hwcontext_vaapi.c:992](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L992)）。`vaapi_map_frame`
    （[hwcontext_vaapi.c:824](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L824)）内部：
    `vaSyncSurface`（[hwcontext_vaapi.c:866](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L866)）→
    因为带了 `MAP_READ`，**不走** `vaDeriveImage` 那条快路（判据在 [hwcontext_vaapi.c:881](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L881)），
    而是 `vaCreateImage` + `vaGetImage`（[hwcontext_vaapi.c:900](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L900)、
    [hwcontext_vaapi.c:910](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L910)）→ `vaMapBuffer2`
    （[hwcontext_vaapi.c:928](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L928)）→ `ff_hwframe_map_create`
    把 unmap 回调挂上（[hwcontext_vaapi.c:939](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L939)）。

    → **一次 API 调用里其实有两次数据搬运**（`vaGetImage` 表面→image，`av_frame_copy` image→系统内存），
    外加一次 `vaSyncSurface` 的同步等待。这是 §7 的性能重点。

27. 反方向 `vaapi_transfer_data_to`（[hwcontext_vaapi.c:1002](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L1002)）用
    `MAP_WRITE | MAP_OVERWRITE`：因为 OVERWRITE 声明了「整帧会重写」，所以省掉 `vaGetImage`，
    只 `av_frame_copy(map, src)`（[hwcontext_vaapi.c:1023](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L1023)），
    真正的写入发生在 unmap 时的 `vaPutImage`。

28. CUDA 走的是另一套：`cuda_transfer_data`（[hwcontext_cuda.c:561](../../../ffmpeg/libavutil/hwcontext_cuda.c#L561)）
    逐平面拼 `CUDA_MEMCPY2D`，`cuMemcpy2DAsync` 到 `hwctx->stream`（[hwcontext_cuda.c:707](../../../ffmpeg/libavutil/hwcontext_cuda.c#L707)），
    只要有一侧不是硬件帧就 `cuStreamSynchronize`（[hwcontext_cuda.c:716](../../../ffmpeg/libavutil/hwcontext_cuda.c#L716) 附近）。

### 4.6 零拷贝：`hwupload` / 硬件滤镜 / `hwdownload`

29. **`hwupload` 建池**：`hwupload_config_output`（[vf_hwupload.c:118](../../../ffmpeg/libavfilter/vf_hwupload.c#L118)）。
    若 `inlink->format == outlink->format`（输入本来就是硬件格式）→ 直接把输入的 `hw_frames_ctx` 引用过去，
    当作 pass-through（[vf_hwupload.c:129](../../../ffmpeg/libavfilter/vf_hwupload.c#L129)），**一次拷贝都不做**。
    否则 `av_hwframe_ctx_alloc`（[vf_hwupload.c:144](../../../ffmpeg/libavfilter/vf_hwupload.c#L144)），
    填 `format = outlink->format`、`sw_format = inlink->format`（或输入已有的 `sw_format`，[vf_hwupload.c:157](../../../ffmpeg/libavfilter/vf_hwupload.c#L157)），
    `initial_pool_size = 2 + extra_hw_frames`（[vf_hwupload.c:175](../../../ffmpeg/libavfilter/vf_hwupload.c#L175)），
    然后 `av_hwframe_ctx_init`（[vf_hwupload.c:177](../../../ffmpeg/libavfilter/vf_hwupload.c#L177)）。

30. **`hwupload` 搬数据**：`hwupload_filter_frame`（[vf_hwupload.c:194](../../../ffmpeg/libavfilter/vf_hwupload.c#L194)）：
    `ff_get_video_buffer(outlink,...)` 拿到一张硬件帧（[vf_hwupload.c:228](../../../ffmpeg/libavfilter/vf_hwupload.c#L228)，
    底层是 [video.c:63](../../../ffmpeg/libavfilter/video.c#L63) 发现链上有 `hw_frames_ctx` 就 `av_hwframe_get_buffer`），
    然后 `av_hwframe_transfer_data(output, input, 0)`（[vf_hwupload.c:238](../../../ffmpeg/libavfilter/vf_hwupload.c#L238)）
    ——就是一次**上行拷贝**。

31. **硬件滤镜**：`scale_vaapi` 的 `scale_vaapi_filter_frame`（[vf_scale_vaapi.c:143](../../../ffmpeg/libavfilter/vf_scale_vaapi.c#L143)）
    用 `ff_get_video_buffer(outlink, w, h)`（[vf_scale_vaapi.c:166](../../../ffmpeg/libavfilter/vf_scale_vaapi.c#L166)）
    申请**输出侧硬件帧**，再 `ff_vaapi_vpp_init_params` + `ff_vaapi_vpp_render_picture`
    （[vf_scale_vaapi.c:201](../../../ffmpeg/libavfilter/vf_scale_vaapi.c#L201)）让 GPU 的 VPP 直接做缩放。
    输出池在 `ff_vaapi_vpp_config_output` 里建（[vaapi_vpp.c:191](../../../ffmpeg/libavfilter/vaapi_vpp.c#L191)，
    `format=AV_PIX_FMT_VAAPI`，[vaapi_vpp.c:201](../../../ffmpeg/libavfilter/vaapi_vpp.c#L201)）。
    全程**没有 CPU 参与**。CUDA 侧同理：`init_hwframe_ctx`（[vf_scale_cuda.c:378](../../../ffmpeg/libavfilter/vf_scale_cuda.c#L378)）
    + 内核内缩放，`ff_filter_frame` 直接传（[vf_scale_cuda.c:1923](../../../ffmpeg/libavfilter/vf_scale_cuda.c#L1923)）。

32. **`hwdownload`**：`hwdownload_filter_frame`（[vf_hwdownload.c:114](../../../ffmpeg/libavfilter/vf_hwdownload.c#L114)）
    先检查输入帧的 `hw_frames_ctx` 与配置时那个是同一份（[vf_hwdownload.c:127](../../../ffmpeg/libavfilter/vf_hwdownload.c#L127)），
    然后 `ff_get_video_buffer` 拿普通内存帧、`av_hwframe_transfer_data`（[vf_hwdownload.c:141](../../../ffmpeg/libavfilter/vf_hwdownload.c#L141)）
    ——一次**下行拷贝**。能导出哪些格式由 `av_hwframe_transfer_get_formats` 在
    `config_output` 阶段问后端（[vf_hwdownload.c:87](../../../ffmpeg/libavfilter/vf_hwdownload.c#L87)）。

33. **`hwmap` 才是「不拷贝」的那条路**：`hwmap_filter_frame` 用 `av_hwframe_map`
    （[vf_hwmap.c:354](../../../ffmpeg/libavfilter/vf_hwmap.c#L354)）替代 transfer；`mode=direct`
    （[vf_hwmap.c:402](../../../ffmpeg/libavfilter/vf_hwmap.c#L402)）要求映射过程零拷贝。
    `av_hwframe_map`（[hwcontext.c:851](../../../ffmpeg/libavutil/hwcontext.c#L851)）优先用 src 的 `map_from`
    （[hwcontext.c:882](../../../ffmpeg/libavutil/hwcontext.c#L882)），失败再试 dst 的 `map_to`。
    VAAPI 的 `vaapi_map_from`（[hwcontext_vaapi.c:1638](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L1638)）
    对 `AV_PIX_FMT_DRM_PRIME` 走 DMA-BUF 导出，其它格式退回 `vaapi_map_to_memory`。**但见 §7 的坑 4。**

### 4.7 编码路径：帧池由谁准备

34. 硬件编码器**不接受**由内部偷偷下载的软件帧。`ff_hw_base_encode_init`
    （[hw_base_encode.c:793](../../../ffmpeg/libavcodec/hw_base_encode.c#L793)）一进来就要求 `avctx->hw_frames_ctx` 非空，
    否则 `EINVAL`；随后从它里面反推 `device_ref`（[hw_base_encode.c:799](../../../ffmpeg/libavcodec/hw_base_encode.c#L799)）。

35. 因此编码侧的准备顺序是：调用方 `av_hwframe_ctx_alloc(device)` → 填 `format`/`sw_format`/`width`/`height`
    → **`av_hwframe_ctx_init`** → 把 ref 赋给 `avctx->hw_frames_ctx` → 再 `avcodec_open2`。
    `encode_preinit_video` 会交叉校验 `avctx->pix_fmt` 与 `frames_ctx->format` 一致、
    `avctx->sw_pix_fmt` 与 `sw_format` 一致（[encode.c:799](../../../ffmpeg/libavcodec/encode.c#L799)）。

36. 编码器自己还需要一个**内部重建帧池**（DPB），跟输入池是两个东西：
    `vaapi_encode_create_recon_frames`（[vaapi_encode.c:2096](../../../ffmpeg/libavcodec/vaapi_encode.c#L2096)）
    先 `av_hwdevice_hwconfig_alloc` 拿 `AVVAAPIHWConfig` 问约束，再
    `av_hwframe_ctx_alloc`（[vaapi_encode.c:2115](../../../ffmpeg/libavcodec/vaapi_encode.c#L2115)）、
    填 `format=AV_PIX_FMT_VAAPI`（[vaapi_encode.c:2122](../../../ffmpeg/libavcodec/vaapi_encode.c#L2122)）、
    `av_hwframe_ctx_init`（[vaapi_encode.c:2127](../../../ffmpeg/libavcodec/vaapi_encode.c#L2127)）。

---

## 5. handoff

| 上游给你什么 | 你交给下游什么 | 对应符号 |
| --- | --- | --- |
| 03 篇：`avcodec_send_packet` 触发的 `get_format` 回调 | 一个**已经被选的硬件像素格式** + 已初始化的 `avctx->hwaccel` | `ff_get_format`（[decode.c:1270](../../../ffmpeg/libavcodec/decode.c#L1270)）、`hwaccel_init`（[decode.c:1223](../../../ffmpeg/libavcodec/decode.c#L1223)） |
| 03 篇：解码出的 `AVFrame` | `frame->format` 可能是 `AV_PIX_FMT_*` 硬件格式，`frame->data[]` 是**不透明句柄**，`frame->hw_frames_ctx` 非空 | [frame.h:779](../../../ffmpeg/libavutil/frame.h#L779) |
| 01 篇：`AVBufferRef` 引用计数规则 | 帧池/设备的生命周期靠 `device_ref` + `hw_frames_ctx` 双向持有，`av_buffer_unref` 顺序不能乱 | `AVHWFramesContext.device_ref`（[hwcontext.h:130](../../../ffmpeg/libavutil/hwcontext.h#L130)） |
| 05 篇：滤镜链格式协商 | 链路两端只要有 `hw_frames_ctx` 且格式一致，`ff_get_video_buffer` 就直接出硬件帧 | [video.c:63](../../../ffmpeg/libavfilter/video.c#L63)、[video.c:71](../../../ffmpeg/libavfilter/video.c#L71) |
| 06 篇：sws 只吃系统内存 | **硬件帧必须先 `av_hwframe_transfer_data` 或 `hwdownload` 才能进 sws**；`sws_scale` 无法读 `AV_PIX_FMT_VAAPI` | `av_image_fill_linesizes` 直接对 HWACCEL 格式返回 `EINVAL`（[imgutils.c:82](../../../ffmpeg/libavutil/imgutils.c#L82)） |
| 04 篇：编码器 `avcodec_open2` | 硬件编码器**强制要求** `avctx->hw_frames_ctx` 已 init，否则 `EINVAL` | [hw_base_encode.c:793](../../../ffmpeg/libavcodec/hw_base_encode.c#L793) |
| 07 篇：muxer 只吃 `AVPacket` | 硬件帧不落地到内存就进不了编码器→muxer；`-hwaccel_output_format` 决定在哪一层落地 | `hwaccel_retrieve_data`（[ffmpeg_dec.c:345](../../../ffmpeg/fftools/ffmpeg_dec.c#L345)） |
| 08 篇：fftools 线程模型 | 解码线程与滤镜线程各自持有 `hw_frames_ctx` 引用，跨线程只传 `AVFrame`（含 ref），不传裸句柄 | [ffmpeg_filter.c:2068](../../../ffmpeg/fftools/ffmpeg_filter.c#L2068) 附近对 HWACCEL 格式跳过 auto-insert |

**给 03/05/06/07 篇的一句话**：`AV_PIX_FMT_VAAPI`/`CUDA`/`D3D11` 这些帧的 `data[]` **不是可解引用的内存**，
`linesize`/`width` 之类字段在硬件帧上不可信；任何按像素读写的代码路径都必须先跨过
`av_hwframe_transfer_data` 或 `av_hwframe_map` 这道边界。

---

## 6. 必答：VAAPI 硬解 + CPU 侧 scale，每帧几次显存↔内存拷贝？

**结论：1 次 API 级 download，落到物理上是 2 次数据搬运 + 1 次同步等待。**

链路 `ffmpeg -hwaccel vaapi -i in.mp4 -vf scale=1280:720 -c:v libx264 out.mkv`：

| 阶段 | 数据在哪 | 拷贝 |
| --- | --- | --- |
| VAAPI 解码输出 | 显存 surface | 0（`data[3]` 只是 `VASurfaceID`） |
| 解码器把帧交给滤镜链 | — | **1 次 `av_hwframe_transfer_data`**：`vaSyncSurface` + `vaGetImage`（surface→image）+ `memcpy`（image→系统内存） |
| `vf_scale`（sws） | 系统内存 | CPU 运算，无硬件搬运 |
| libx264 编码 | 系统内存 | 0 |

之所以「1 次 API、2 次搬运」：`vaapi_transfer_data_from`（[hwcontext_vaapi.c:971](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L971)）
先 `vaapi_map_frame(MAP_READ)`，而 `MAP_READ` 恰好把 `vaDeriveImage` 的直映射分支排除掉
（判据 `!(flags & AV_HWFRAME_MAP_READ)`，[hwcontext_vaapi.c:881](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L881)），
于是走 `vaCreateImage` + `vaGetImage`（[hwcontext_vaapi.c:900](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L900)、[hwcontext_vaapi.c:910](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L910)），
再由 `av_frame_copy`（[hwcontext_vaapi.c:992](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L992)）从 image buffer 拷到用户帧。
额外还有 [hwcontext_vaapi.c:866](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L866) 的 `vaSyncSurface`——**它把异步解码变成同步**，流水线被掐断。

如果 `-hwaccel_output_format vaapi` 却仍用 CPU `scale`：滤镜图协商会失败（`scale` 只吃软件格式），
必须显式插 `hwdownload`，拷贝次数不变（仍是 1 次下行）；再让硬件编码器接手则还要
`hwupload` 一次上行（[vf_hwupload.c:238](../../../ffmpeg/libavfilter/vf_hwupload.c#L238)）——**上下行各一次，共 2 次**。

**改成零拷贝的做法**：让缩放留在显存里。

```text
ffmpeg -hwaccel vaapi -hwaccel_output_format vaapi \
       -i in.mp4 -vf scale_vaapi=w=1280:h=720 \
       -c:v h264_vaapi out.mkv
```

- `-hwaccel_output_format vaapi`：解码器输出保持 `AV_PIX_FMT_VAAPI`，`hwaccel_retrieve_data` 因为
  `input->format == output_format` 直接返回 0（[ffmpeg_dec.c:352](../../../ffmpeg/fftools/ffmpeg_dec.c#L352)）。
- `scale_vaapi` 在自己的输出池里申请硬件帧（[vaapi_vpp.c:191](../../../ffmpeg/libavfilter/vaapi_vpp.c#L191)），
  VPP 在 GPU 内完成缩放（[vf_scale_vaapi.c:201](../../../ffmpeg/libavfilter/vf_scale_vaapi.c#L201)）。
- `h264_vaapi` 直接吃这些 surface，重建帧池另建（[vaapi_encode.c:2115](../../../ffmpeg/libavcodec/vaapi_encode.c#L2115)）。

全程 **0 次**显存↔内存拷贝。若目标编码器没有硬件实现，退一步用 `hwdownload` 在链路**最后**做唯一一次下行，而不是在解码后立刻下行。

---

## 7. 读源码时的坑

**坑 1：`av_hwframe_transfer_data` 会自己分配目标缓冲，"目标帧必须已分配"是错的。**
`dst->buf[0]` 为空时它跳进 `transfer_data_alloc`（[hwcontext.c:502](../../../ffmpeg/libavutil/hwcontext.c#L502) →
[hwcontext.c:448](../../../ffmpeg/libavutil/hwcontext.c#L448)），从 `transfer_pool` 取内存再**递归调回自己**。
所以 `av_frame_alloc()` 之后直接传进去也能成功；反过来说，`dst->format` 若被预设成后端不支持的值，
错误会在 `transfer_get_formats` 那里才暴露。释放时这块内存回的是 `transfer_pool`，不是你 `av_free` 的东西。

**坑 2：`AV_HWFRAME_MAP_DIRECT` 名字叫"最快"，实际上可能更慢。**
VAAPI 的 `vaapi_map_frame` 里有一段很直白的注释（[hwcontext_vaapi.c:874](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L874) 起）：
`vaDeriveImage` 出来的内存在 Gen7–Gen9 Intel 上是**可映射但不可缓存**的，普通 `memcpy` 式读取极慢（写还行）。
所以代码在 [hwcontext_vaapi.c:881](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L881) 特意做了个反向选择：
**带 `MAP_READ` 时宁可不用 derive、多走一次 `vaGetImage`**。也就是说 `hwmap=mode=direct` 拿到的"零拷贝"指针，
读起来的代价可能超过一次完整下载。direct 适合"只写"（如 GPU 上传后立刻消费）。

**坑 3：`av_frame_copy` 不一定是 memcpy，它会偷偷变成硬件传输。**
`frame_copy_video`（[frame.c:673](../../../ffmpeg/libavutil/frame.c#L673)）里，只要
`src->hw_frames_ctx || dst->hw_frames_ctx` 成立就直接 `return av_hwframe_transfer_data(dst, src, 0)`
（[frame.c:681-682](../../../ffmpeg/libavutil/frame.c#L681-L682)）。
这就是为什么 `vaapi_transfer_data_from` 里的 `av_frame_copy`（[hwcontext_vaapi.c:992](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L992)）
本身不会递归——那个 `map` 帧是靠 `ff_hwframe_map_create` 挂在 `buf[0]` 上的，**`hw_frames_ctx` 字段是空的**
（[hwcontext.c:799](../../../ffmpeg/libavutil/hwcontext.c#L799) 只设 `dst->buf[0]`，不设 `hw_frames_ctx`）。
判断"这是不是硬件帧"时看 `hw_frames_ctx` 还是看 `buf[0]`，结论会不一样。

**坑 4：`hwupload` 的"输入格式列表"里包含硬件格式。**
`hwupload_query_formats` 先用 `valid_hw_formats` 初始化**输入**格式列表
（[vf_hwupload.c:92](../../../ffmpeg/libavfilter/vf_hwupload.c#L92)），再把 `valid_sw_formats` 加进去
（[vf_hwupload.c:97](../../../ffmpeg/libavfilter/vf_hwupload.c#L97) 起的循环），最后输出侧才发 `valid_hw_formats`。
看起来像 bug，其实是配合 `hwupload_config_output` 的 pass-through 分支
（[vf_hwupload.c:129](../../../ffmpeg/libavfilter/vf_hwupload.c#L129)）：输入已经是硬件帧时它不做任何拷贝，
直接把 `hw_frames_ctx` 传下去。所以 `hwupload` 既能上传也能当恒等滤镜用。

**坑 5：`av_hwframe_ctx_init` 对派生（derived）上下文是空操作，但文档说"不要再调"。**
`AVHWFramesContext` 头部注释写着 derived 之后不该再调 init（[hwcontext.h:596](../../../ffmpeg/libavutil/hwcontext.h#L596)），
而实现里 `if (ctxi->source_frames) return 0;`（[hwcontext.c:354](../../../ffmpeg/libavutil/hwcontext.c#L354)）。
两种说法不矛盾——它确实什么都不做，所以**调用不报错也不会初始化**。
`av_hwframe_ctx_create_derived`（[hwcontext.c:929](../../../ffmpeg/libavutil/hwcontext.c#L929)）内部已经替你把 source 和 flags 都设好了。
如果你在 derived ctx 上改了 `sw_format` 再调 init，改动会被静默忽略。

**坑 6：`initial_pool_size` 是硬上限，但它的取值取决于 `CONFIG_VAAPI_1`——同一个池两种活法。**
`vaapi_pool_alloc` 开头 `if (hwfc->initial_pool_size > 0 && avfc->nb_surfaces >= hwfc->initial_pool_size) return NULL;`
（[hwcontext_vaapi.c:541-543](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L541-L543)），池满即 `ENOMEM`，不扩容；
`av_hwframe_ctx_init` 还会在末尾一次性把整池预分配满（[hwcontext.c:387](../../../ffmpeg/libavutil/hwcontext.c#L387)）。
反直觉的是**现代构建里解码器反而用动态池**：`CONFIG_VAAPI_1`（= `VA_CHECK_VERSION(1,0,0)`，
[configure:7736](../../../ffmpeg/configure#L7736)）成立时 `vaapi_decode_make_config` 把
`frames->initial_pool_size` 设成 **0**（[vaapi_decode.c:641-642](../../../ffmpeg/libavcodec/vaapi_decode.c#L641-L642)），
只有老 libva 才走 `1 + 16/8/3/2` 的常数池分支（[vaapi_decode.c:644](../../../ffmpeg/libavcodec/vaapi_decode.c#L644)）。
`scale_vaapi` 的输出池同理（[vaapi_vpp.c:206-209](../../../ffmpeg/libavfilter/vaapi_vpp.c#L206-L209)）。

池为 0 时 `surface_ids` 保持 NULL（[hwcontext_vaapi.c:656-660](../../../ffmpeg/libavutil/hwcontext_vaapi.c#L656-L660)，
注释原文就是"will not be usable as a render target"），
但 `vaCreateContext` 照样被调用、只是把 `render_targets` 传成 `NULL` + `num=0`
（[vaapi_decode.c:728-733](../../../ffmpeg/libavcodec/vaapi_decode.c#L728-L733)；
[vaapi_vpp.c:227-232](../../../ffmpeg/libavfilter/vaapi_vpp.c#L227-L232)）。
VA-API 1.0 起输出 surface 是**逐帧**通过 `VASurfaceID output_surface` 指定的
（`ff_vaapi_get_surface_id(pic)` 取 `data[3]`，[vaapi_decode.h:31-34](../../../ffmpeg/libavcodec/vaapi_decode.h#L31-L34)），
所以不再需要预注册。[vaapi_vpp.c:225-226](../../../ffmpeg/libavfilter/vaapi_vpp.c#L225-L226) 那个断言守的就是这条不变量。
**结论**：别假设 `initial_pool_size > 0`；`avctx->extra_hw_frames` 默认还是 `-1`
（[options_table.h:416](../../../ffmpeg/libavcodec/options_table.h#L416)），会走"不额外加"的分支。

**坑 7：`ff_get_format` 每次重试都会先拆掉已有的 hwaccel。**
`for(;;)` 循环第一句就是 `ff_hwaccel_uninit(avctx)`（[decode.c:1297](../../../ffmpeg/libavcodec/decode.c#L1297)），
它会调 `uninit` 回调、`av_freep` 私有数据、并且 **`av_buffer_unref(&avctx->hw_frames_ctx)`**
（[decode.c:1267](../../../ffmpeg/libavcodec/decode.c#L1267)）。所以：
① 用户的 `get_format` 回调可能被调 N 次，每次都在一个被清空的状态上；
② 如果 `get_format` 里把 `hw_frames_ctx` 存下来准备下次用，会被无声 unref；
③ 一次解码过程中格式切换（分辨率变化）就会触发整条 hwaccel 重建，`vaCreateContext` 重来一遍。
