---
doc_id: FLOW-06
title: 渲染与上屏：XComponent Surface 到 GPU
owner: flow-render
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "Backend matrix: OhosSurfaceFactoryImpl::CreateSurface / CreateOHOSContext 的三分支 + default，以及 Surface/Context/Environment 三者的配对关系"
  - "kSoftware 在真机不可达之后，后端矩阵实际只剩 kOpenGLES（Skia/Ganesh）与 kImpellerVulkan 两条活路径"
  - "GL + Impeller 四文件（ohos_surface_gl_impeller.* / ohos_context_gl_impeller.*）无分派点引用的证据链与 git 溯源"
  - "context/ohos_context.h 的抽象层次：RenderingApi() / GetMainSkiaContext() / GetImpellerContext() / SetImpellerContext()"
  - "XComponent 生命周期：BindXComponentCallback → OnSurfaceCreated / OnSurfaceChanged / OnSurfaceDestroyed，以及 SetNativeXComponent / AttachFlutterEngine / PreDraw / DetachFlutterEngine 的调用时序"
  - "window 传递链：void* window → OHOSNativeWindow → PlatformViewOHOS::NotifyCreate → OHOSSurface::SetDisplayWindow → 具体 surface 的 SetNativeWindow"
  - "尺寸与视口：OH_NativeXComponent_GetXComponentSize → UpdateDisplaySize → SetViewportMetrics 覆盖 ArkTS 侧 onAreaChange 的物理尺寸"
  - "上屏：GL 的 eglSwapBuffers/SET_DESIRED_PRESENT_TIMESTAMP、Vulkan 的 swapchain + SetPresentInfo、Software 的 RequestBuffer/mmap/FlushBuffer"
  - "缓冲预载与离屏：OHOSSurface::PrepareOffscreenWindow + OH_NativeImage 监听器 + SetDisplayWindow 的复用分支"
  - "快照：OHOSSnapshotSurfaceProducer 与各 surface 的 CreateSnapshotSurface 契约（含 Vulkan/Software 返回 nullptr）"
  - "Impeller Vulkan 的 OHOS 特有设备能力探测：VK_OHOS_surface / vkCreateSurfaceOHOS / libvulkan.so 动态加载"
scope_out:
  - "Skia/Ganesh 内部光栅化（engine/src/flutter/skia 只有 BUILD.gn，无源码）"
  - "Impeller 内部渲染管线与着色器编译（只写到 SurfaceContextVK/CapabilitiesVK 的边界调用）"
  - "vsync 与帧调度（FLOW-07）：VsyncWaiterOHOS、ohos_vsync_voting_mgr、Rasterizer 出帧节奏"
  - "外部纹理注册与平台通道（FLOW-09）：只引用 OHOSExternalTextureGL 作为交接点"
  - "ArkTS 应用生命周期 / UIAbility / 路由（FLOW-05）：只引用 XComponent 与 FlutterView 的触发面"
  - "无障碍（FLOW-10）：只说明 NotifyCreate 内的 semantics_queue_ drain 时机"
entry_anchor: "XComponentAdapter @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116"
exit_anchor:  "PlatformViewOHOS::NotifyCreate @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-INIT-TO-RENDER"
    from: "settings.ohos_rendering_api 在 ohos_main.cpp:150-169 定值，唯一被写入的三个值是 kSoftware/kImpellerVulkan/kOpenGLES（后者为 else 兜底）"
    to:   "CreateOHOSContext @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:69 读 delegate.OnPlatformViewGetSettings().ohos_rendering_api 建 context"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-ARKTS-TO-SURFACE"
    from: "FlutterPage.ets:45 声明 XComponent(libraryname:'flutter')，onLoad 里 FlutterView.onSurfaceCreated 调 xComponentAttachFlutterEngine"
    to:   "XComponentBase::OnSurfaceCreated @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:644 拿到 void* window 并转成 OHOSNativeWindow"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-RENDER-TO-TEXTURE"
    from: "PlatformViewOHOS::CreateExternalTexture 按 RenderingApi() 二选一：kOpenGLES→OHOSExternalTextureGL，kImpellerVulkan→OHOSExternalTextureVulkan"
    to:   "OHOSExternalTextureGL @ engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25 共用同一个 OHOSContext 的 GL/Vulkan 上下文"
unverifiable:
  - "Skia/Ganesh 内部：engine/src/flutter/skia 只有 BUILD.gn/flutter_defines.gni/modules，third_party/skia 目录不存在，GrDirectContext/GPUSurfaceGLSkia 的实际光栅化不可读，只能写到 shell/gpu/gpu_surface_gl_skia.h 的类边界"
  - "鸿蒙系统头文件：native_window/external_window.h、ace/xcomponent/native_interface_xcomponent.h、native_image/native_image.h 均不在本树，OHNativeWindow/OH_NativeXComponent 的结构体字段与 API 精确语义只能从调用点反推"
  - "真机驱动行为：EGL 配置协商结果、Vulkan 驱动是否暴露 VK_OHOS_surface、BufferQueue 的实际 buffer 数与 fence 时序，本树无法运行验证（无 SDK、无 out/、禁止编译）"
  - "FML_CHECK 在 OHOS 失败后的真实运行时表现，只能从 fml/logging.cc:284-290 与 fml/logging.h:71 的声明推断，无法实测"
  - "OH_NativeWindow_NativeWindowRequestBuffer / FlushBuffer / NativeWindowAttachBuffer 的 fence 所有权语义与 NATIVEBUFFER_USAGE_* 常量取值来自 SDK 头文件，本树只有调用点与常量名"
  - "所有 *_unittests.cpp 只作为对外契约的规格说明被引用，未执行任何测试"
open_questions:
  - "GL+Impeller 四文件是「未接线」还是「已废弃」：它们在 BUILD.gn:100/:120 里确实参与编译，头文件在 platform_view_ohos.cpp:26/:30 被 include，但全树非单测代码零实例化。git 证据是 commit cc1235737f0（2024-06-06, 'adjust for 3.22 app launch and implement ohos impeller suface/context'）把 kOpenGLES 分支从 `if (enable_impeller_) return OHOSSurfaceGLImpeller(...)` 改成无条件 OhosSurfaceGLSkia，同时把 CreateOHOSContext 的 impeller 分支从 OHOSContextGLImpeller 换成 OhosContextGLSkia/OHOSContextVulkanImpeller。结论：曾接过线、后被显式摘除，文件与单测作为残留保留。是否计划在 GLES 上恢复 Impeller 后端，需向维护者确认"
  - "OHOSContextGLImpeller 是空壳（ohos_context_gl_impeller.cpp:12-19，构造只传 kOpenGLES、IsValid 恒 true、不建任何 impeller::Context）。若有人把它接回 CreateOHOSContext，RenderingApi() 仍是 kOpenGLES，工厂会造出 OhosSurfaceGLSkia，而 OhosSurfaceGLSkia::GLContextPtr() 用 reinterpret_cast 把 OHOSContext* 当 OhosContextGLSkia*（ohos_surface_gl_skia.cpp:323-325），无任何运行时校验 → UB。谁来守住「kOpenGLES 的 context 必须是 OhosContextGLSkia」这条不变量？当前只有约定，无断言"
  - "ohos_unified_surface.h（68 行）声称统一 surface，但不在 BUILD.gn sources 里（grep 'unified' 对 BUILD.gn 零命中），且大量方法体为空、CreateSnapshotSurface 声明缺返回类型导致无法编译。它原本要解决什么（多引擎共享同一 OH_NativeWindow？GL/VK 统一抽象？）无注释、无 commit 说明，只能判为不可用的草案"
  - "platform_view_ohos.cpp:123 `ohos_surface_ = surface_factory_->CreateSurface();` 之后没有立即判空；唯一防线是 :134 的 `FML_CHECK(ohos_surface_ && ohos_surface_->IsValid())`，而 FML_CHECK 在 OHOS 不 abort（logging.cc:284-290 只 HILOG_ERROR）。更糟的是 :131-133 的 `PostDelayedTask` 已经把可能为空的 surface 捕获进 1ms 后执行的任务，`surface->PrepareGpuSurface()` 会解引用空指针。即崩溃点从 platform 线程被搬到 raster 线程，表现为 1ms 后的 SIGSEGV 而不是断言。这是已知风险还是未考虑？"
  - "platform_view_ohos.cpp:178 算出 set_window_result 后，:181-187 只打日志；:190-192 无条件进入 `PlatformView::NotifyCreated()`。也就是说 SetDisplayWindow 失败时引擎仍被通知「surface 就绪」并开始出帧，帧被画到不存在的 buffer。Vulkan 下是否会出现「黑屏但无错误帧」的静默失败？"
  - "快照路径在 Vulkan/Software 上恒为空：基类 OHOSSurface::CreateSnapshotSurface 直接 return nullptr（surface/ohos_surface.cpp:23-25），只有 OhosSurfaceGLSkia 覆写（ohos_surface_gl_skia.cpp:327）。Shell 在 shell.cc:831 无条件 `SetSnapshotSurfaceProducer`。Impeller Vulkan 下 snapshot/deferred image 是否本就未计划支持？"
  - "platform_view_ohos.cpp:525 `std::make_unique<OHOSSnapshotSurfaceProducer>(*(ohos_surface_.get()))` 直接解引用未判空。CreateOHOSContext 的 default 分支会返回 nullptr，此时 :119 的 `if (ohos_context_)` 整块被跳过，ohos_surface_ 保持 nullptr，随后 Shell::Create 无条件调用 CreateSnapshotSurfaceProducer → 空引用。当前 ohos_rendering_api 只有 3 个取值（settings.h:26-30），越界不可达，所以这是「契约上无保护但实际不可达」"
  - "XComponent 两种类型并存：FlutterPage.ets:23 默认 XComponentType.SURFACE，而 XComponentStruct.ets:33/:45 用 XComponentType.TEXTURE，且 BuildXComponentStruct（XComponentStruct.ets:63）在本树无调用方。TEXTURE 型与 SURFACE 型交给引擎的 window 语义是否一致（是否都可用 OH_NativeWindow_NativeWindowHandleOpt + eglCreateWindowSurface）？"
  - "emulator 被硬编码排除在 Impeller 之外（FlutterLoader.ets:319 `deviceInfo.productModel != \"emulator\"`），而 ohos_surface_gl_skia.cpp:23 又为模拟器准备 kEmulatorRendererPrefix='Mali-G78' 的 GL 版本串 workaround（:295-320）。这两处假定是否配套？真机 Mali-G78 会不会被误判为模拟器？"
  - "OHOSSurfaceSoftware 的 bytesPerPixel 硬写 1（ohos_surface_software.cpp:208 把 SkColorTypeBytesPerPixel 注释掉），RGBA8888 的 rowBytes 可能算错；相关单测因 stub BufferHandle 无 mappable fd 被 GTEST_SKIP（ohos_surface_software_unittests.cpp:220/:234），该路径从未被真正验证"
  - "CreateOHOSContext 的 default 分支只有 FML_DCHECK(false)（platform_view_ohos.cpp:85-87），release 下完全静默，后端值越界会以「返回 nullptr + 零日志」收场，与 ohos_main.cpp:161 无 default 的 switch 叠加"
  - "SetNativeWindowOpt 的 SET_USAGE 设 HW_TEXTURE|HW_RENDER|MEM_DMA 对所有后端无条件执行（ohos_xcomponent_adapter.cpp:180-181），Vulkan swapchain buffer 是否同样要求这组 usage 无注释、无校验代码"
---

## 1. 一句话总览

ArkUI 的 `XComponent` 在 `onLoad` 时把一块 `OHNativeWindow*` 交给 Flutter，这个裸指针被包成 `OHOSNativeWindow` 穿过 NAPI 边界送到 `PlatformViewOHOS::NotifyCreate`，再由 Raster 线程交给 `OHOSSurface` 的具体子类；具体是哪个子类由 `OHOSRenderingAPI` 三分支决定——而真机上只有两条路：`kOpenGLES` → **Skia/Ganesh**（EGL + `eglSwapBuffers`），`kImpellerVulkan` → **Impeller**（`vkCreateSurfaceOHOS` + swapchain）。

读者常问的「为什么同时有 Skia 和 Impeller 两套 GL 实现」有一个反直觉的答案：**OHOS 上只有一套 GL 实现（Skia/Ganesh）**。`ohos_surface_gl_impeller.*` / `ohos_context_gl_impeller.*` 这四文件确实存在、也参与编译，但没有任何分派点引用它们——GL+Impeller 这个组合在本树中不存在（见 §3.2 与 §8 第 1 条）。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant ETS as FlutterPage.ets / XComponentStruct.ets
    participant NAPI as PlatformViewOHOSNapi (cpp)
    participant XC as XComponentBase (cpp)
    participant PV as PlatformViewOHOS (cpp)
    participant FAC as OhosSurfaceFactoryImpl (cpp)
    participant CTX as OHOSContext 子类 (cpp)
    participant SURF as OHOSSurface 子类 (cpp)
    participant GPU as EGL / VkSwapchain (外部)

    Note over ETS,GPU: A. 模块装载期：libraryname:'flutter' 把 ArkUI 与 NAPI 模块接起来
    ETS->>NAPI: XComponent({libraryname:'flutter'}) 触发 napi_module Init
    NAPI->>XC: XComponentAdapter::Export → SetNativeXComponent (adapter.cpp:552)
    XC->>XC: BindXComponentCallback 注册 OnSurfaceCreated/Changed/Destroyed (adapter.cpp:325)

    Note over ETS,GPU: B. 引擎就绪期：先建 context，再建 surface（此时还没有 window）
    PV->>CTX: CreateOHOSContext(ohos_rendering_api) (platform_view_ohos.cpp:69)
    PV->>FAC: make_shared<OhosSurfaceFactoryImpl>(ohos_context_) (platform_view_ohos.cpp:122)
    PV->>SURF: surface_factory_->CreateSurface() (platform_view_ohos.cpp:123)
    PV->>SURF: PostDelayedTask 1ms → PrepareGpuSurface() (platform_view_ohos.cpp:131)

    Note over ETS,GPU: C. onLoad 与系统回调：两条独立通路，都会走到 SurfaceCreated
    ETS->>NAPI: FlutterView.onSurfaceCreated → xComponentAttachFlutterEngine (ets:1112 → 770)
    NAPI->>XC: nativeXComponentAttachFlutterEngine → AttachFlutterEngine (napi:2113 → adapter.cpp:494)
    XC->>NAPI: 若 window_ 非空则立即 SurfaceCreated (adapter.cpp:507)
    XC->>XC: 系统回调 OnSurfaceCreated：window_=window, GetXComponentSize, ObjectReference, SetNativeWindowOpt (adapter.cpp:644)
    XC->>NAPI: PlatformViewOHOSNapi::SurfaceCreated(shell_holder, window, w, h) (adapter.cpp:696 → napi:2060)

    Note over ETS,GPU: D. 上屏：window 落到 surface，Raster 线程 SetDisplayWindow
    NAPI->>NAPI: fml::MakeRefCounted<OHOSNativeWindow>(static_cast<OHNativeWindow*>(window)) (napi:2064)
    NAPI->>PV: UpdateDisplaySize(w,h) → NotifyCreate(native_window) (platform_view_ohos.cpp:300 → 147)
    PV->>SURF: [Raster] SetDisplayWindow(native_window) (platform_view_ohos.cpp:178 → ohos_surface.cpp:117)
    SURF->>SURF: SetNativeWindow → CreateOnscreenSurface / CreateOHOSSurface (gl_skia.cpp:123 / vulkan.cpp:101)
    SURF->>GPU: eglCreateWindowSurface (gl_skia 路径) 或 vkCreateSurfaceOHOS (vulkan 路径)
    PV->>PV: PlatformView::NotifyCreated() (platform_view_ohos.cpp:192)

    Note over ETS,GPU: E. 每帧 Present
    SURF->>GPU: GLContextPresent → eglSwapBuffers (gl_skia.cpp:244 → egl_surface.cpp:232)
    SURF->>GPU: SetPresentInfo → SET_DESIRED_PRESENT_TIMESTAMP (vulkan.cpp:178)

    Note over ETS,GPU: F. 销毁
    XC->>NAPI: OnSurfaceDestroyed → ObjectUnreference → SurfaceDestroyed (adapter.cpp:721 → napi:2092)
    NAPI->>PV: OnSurfaceDestroyed() + NotifyDestroyed() (platform_view_ohos.cpp:1061 → 313)
    PV->>SURF: [Raster] TeardownOnScreenContext() (platform_view_ohos.cpp:349)
```

---

## 3. 分阶段正文

### 3.1 阶段 A：模块装载——`libraryname:'flutter'` 是唯一的连接键

**做什么**：ArkTS 声明 `XComponent({ id, type, libraryname: 'flutter' })`。`libraryname` 不是任意字符串，它必须等于 C++ 侧 `napi_module.nm_modname`。本树的 `nm_modname = "flutter"`（[`library_loader.cpp:256-264`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256-L264)），所以 ArkUI 加载 `libflutter.so` 后调用 `Init`，`Init` 在注册完 78 个 NAPI 函数之后，最后一步调 `XComponentAdapter::GetInstance()->Export(env, exports)`（[`library_loader.cpp:246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L246)）。

**关键锚点**：
- `XComponent({ id: this.viewId ...` — `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:45`
- `napi_module flutterModule`（`nm_modname="flutter"`）— [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:256`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256)
- `XComponentAdapter::Export` — [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42)
- `XComponentBase::SetNativeXComponent` — [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:552`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L552)
- `XComponentBase::BindXComponentCallback` — [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:325`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L325)

`Export` 做的事是纯粹的「从 ArkUI 手里抢对象」：`napi_get_named_property(env, exports, OH_NATIVE_XCOMPONENT_OBJ, ...)` 取出 export 对象 → `napi_unwrap` 得到 `OH_NativeXComponent*` → `OH_NativeXComponent_GetXComponentId` 拿到 ArkTS 侧的 `id`（`adapter.cpp:64`）。id 是后续所有 map 查找的键：`XComponentAdapter::xcomponetMap_` 是 `map<string, XComponentBase*>`（[`ohos_xcomponent_adapter.h:136`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L136)），一个进程内可以有多个 XComponent（多引擎/多页面），靠 id 区分。

`BindXComponentCallback` 挂 3 个 surface 回调 + 触摸 + 鼠标/悬停，实现在 `SetNativeXComponent` 里通过 `OH_NativeXComponent_RegisterCallback` 与 `OH_NativeXComponent_RegisterMouseEventCallback` 注册（`adapter.cpp:556-568`）。

**为什么这么设计**：ArkUI 的 NativeXComponent 生命周期完全由系统驱动，C++ 侧没有主动查询接口，只能「注册回调 + 被动接」。导出期（`Export`）与注册期（`SetNativeXComponent`）被拆开，是因为 `Export` 时只知道 id，`SetNativeXComponent` 才拿到可注册的对象。

**常见误解**：以为 `OnSurfaceCreated`（C++ 系统回调）与 `AttachFlutterEngine`（ArkTS 主动 NAPI 调用）是同一件事。它们是**两条独立通路**：先到的那个负责建 surface，后到的那个发现 `window_` 已经非空就补发一次。`XComponentBase::AttachFlutterEngine`（`adapter.cpp:494`）里的 `if (window_ != nullptr) { PlatformViewOHOSNapi::SurfaceCreated(...) }` 就是这个补发逻辑；反之 `OnSurfaceCreated` 里的 `if (is_engine_attached_)` 是另一个方向的补发（`adapter.cpp:689`）。两边都靠 `is_engine_attached_` / `window_` 两个标志做幂等。

### 3.2 阶段 B：后端矩阵——三分支、两条活路径、一套 GL 实现

**做什么**：`PlatformViewOHOS` 的委托构造函数先 `CreateOHOSContext(...)`（[`platform_view_ohos.cpp:100-105`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L100-L105)），再在主构造函数里 `CreateSurface()`（`:123`）。两个工厂都按同一个枚举值 `OHOSContext::RenderingApi()` 分派。

**完整矩阵（核心产出）**：

| 后端值 | Surface 类 | Context 类 | Environment 类 | 锚点 |
|---|---|---|---|---|
| `kSoftware`（真机不可达） | `OHOSSurfaceSoftware` | `OHOSContext`（基类，不派生） | 无（不用 EGL） | [`platform_view_ohos.cpp:55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L55) / `:78` |
| `kOpenGLES`（默认，活路径①） | `OhosSurfaceGLSkia` → `GPUSurfaceGLSkia`（Ganesh） | `OhosContextGLSkia` | `OhosEnvironmentGL`（`eglGetDisplay` + `eglInitialize`） | [`platform_view_ohos.cpp:58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L58) / `:80` |
| `kImpellerVulkan`（活路径②） | `OHOSSurfaceVulkanImpeller` → `GPUSurfaceVulkanImpeller` | `OHOSContextVulkanImpeller` | 无 EGL env；用 `fml::NativeLibrary::Create("libvulkan.so")` | [`platform_view_ohos.cpp:62`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L62) / `:83` |
| 其它（越界值） | `default: FML_DCHECK(false); return nullptr;` | `default: FML_DCHECK(false); return nullptr;` | — | [`platform_view_ohos.cpp:63-65`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L63-L65) / `:85-87` |

三个 Environment 的差异值得单独点出：只有 GL 路径有真正意义上的「环境对象」。`OhosEnvironmentGL` 只管两件事——`eglGetDisplay(EGL_DEFAULT_DISPLAY)` 与 `eglInitialize`（[`ohos_environment_gl.cpp:18-31`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_environment_gl.cpp#L18-L31)），`IsValid()` 就是这两步是否成功。Vulkan 路径没有对应类，因为 Vulkan instance 的生命周期被 `impeller::ContextVK` 完全吃掉；Software 路径连 EGL 都不需要。

`CreateOHOSContext` 的签名里带 4 个开关（`enable_vulkan_validation` / `enable_opengl_gpu_tracing` / `enable_vulkan_gpu_tracing` + task_runners），但注意 **task_runners 只被 `OhosContextGLSkia` 用**（它在析构时 `RunNowOrPostTask` 到 raster 线程删 GrDirectContext，[`ohos_context_gl_skia.cpp:117-128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp#L117-L128)），Vulkan 分支完全忽略它。

**关键疑点：GL + Impeller 到底存不存在**

结论：**不存在**。证据链有三层，全部可复核。

1. **分派点零引用**。`grep -rn "OhosSurfaceGLImpeller\|OhosContextGLImpeller"` 在全树只命中它们自己的 4 个文件 + `ohos_surface_gl_impeller_unittests.cpp`。生产代码里唯一的痕迹是两个「只 include 不用」的头文件：[`platform_view_ohos.cpp:26`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L26)（`ohos_context_gl_impeller.h`）与 `:30`（`ohos_surface_gl_impeller.h`）。
2. **构建系统仍在编译它们**。[`BUILD.gn:100`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L100)（`ohos_context_gl_impeller.cpp`）与 [`BUILD.gn:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L120)（`ohos_surface_gl_impeller.cpp`），单测也留在 `:237`。所以它们不是「被排除出构建的废文件」，而是「编译进来但没人 new」。
3. **git 溯源指向「曾经接过、后来摘除」**。commit `cc1235737f0`（2024-06-06）的 diff 显示 `CreateSurface` 的 `kOpenGLES` 分支原来是：
   ```cpp
   if (enable_impeller_) {
     return std::make_unique<OHOSSurfaceGLImpeller>(ohos_context_, false);
   } else { ... OhosSurfaceGLSkia ... }
   ```
   该 commit 改成了无条件 `OhosSurfaceGLSkia`，并把工厂构造函数的 `enable_impeller` 参数整个删掉；同一 commit 里 `CreateOHOSContext` 的 impeller 分支也从 `OHOSContextGLImpeller` 换成了 `OhosContextGLSkia` + `OHOSContextVulkanImpeller`。

所以答案是：**未接线，且是主动摘除的，不是「预留接口」也不是「忘了删的废弃代码」**。残留的四文件目前没有任何调用者能触达，唯一的实际影响是给后来者造成「OHOS 有 GL+Impeller」的误读。`OHOSContextGLImpeller` 尤其是个空壳：构造只 `OHOSContext(OHOSRenderingAPI::kOpenGLES)`，`IsValid()` 恒 `true`（[`ohos_context_gl_impeller.cpp:12-19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.cpp#L12-L19)），不创建任何 `impeller::Context`，即使强塞进工厂也只能造出 Skia surface。

**`context/ohos_context.h` 的抽象层次**：这是本流程最容易被低估的一个类。它是纯基类，只有 5 个可用成员：

- `RenderingApi()`（[`ohos_context.h:24`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.h#L24)）—— 唯一的**分派依据**，在基类构造时就固定为 `const OHOSRenderingAPI rendering_api_`，三个子类各自传死值：`OhosContextGLSkia(OHOSRenderingAPI::kOpenGLES)`、`OHOSContextVulkanImpeller(OHOSRenderingAPI::kImpellerVulkan)`、`OHOSContextGLImpeller(OHOSRenderingAPI::kOpenGLES)`。这意味着 **backend 身份是编译期写死的，不是运行时探测出来的**。
- `IsValid()`（`:26`）—— 虚函数，基类默认 `true`。GL 看 EGL context 是否建成，Vulkan 看 `impeller::ContextVK::Create` 是否返回非空。
- `SetMainSkiaContext` / `GetMainSkiaContext`（`:28-30`）—— **只有 GL 路径有值**。Vulkan 路径永远是 `nullptr`，`CreateRenderingSurface` 把 `GetMainSkiaContext().get()` 当参数传给 `CreateGPUSurface`（[`platform_view_ohos.cpp:505-506`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L505-L506)），而 `OHOSSurfaceVulkanImpeller::CreateGPUSurface` 直接忽略这个参数（[`ohos_surface_vulkan_impeller.cpp:46-47`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L46-L47)）。这是上游 `PlatformView::CreateRenderingSurface` 接口遗留的「统一签名、分路径解释」。
- `GetImpellerContext` / `SetImpellerContext`（`:36` / `:47`）—— **只有 Vulkan 路径有值**，且存的是 `ContextVK` 本身（`OHOSContextVulkanImpeller` 构造里 `SetImpellerContext(impeller_context)`）。注意 `OHOSSurfaceVulkanImpeller` 覆写的 `GetImpellerContext()` 返回的是**另一个东西**——`surface_context_vk_`（[`ohos_surface_vulkan_impeller.cpp:173-176`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L173-L176)），即 `SurfaceContextVK`（`Context` 的子类）。所以「context 的 impeller context」与「surface 的 impeller context」在不同层，读代码时容易混。
- 基类析构里藏着一条 Vulkan 特有的顺序约束：`~OHOSContext` 先 `main_context_->releaseResourcesAndAbandonContext()`，再 `impeller_context_->Shutdown()`（[`ohos_context.cpp:15-23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp#L15-L23)），而 `vulkan_dylib_` 是 `protected` 成员（[`ohos_context.h:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.h#L45)），注释明确写了「如果 `vulkan_dylib_` 放在 `OHOSContextVulkanImpeller` 里，`~ContextVK()` 会在 `~NativeLibrary()` 之后跑，导致函数地址已 unmap 的崩溃」（[`ohos_context.h:42-45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.h#L42-L45)）。这是 OHOS 独有的、因为手工 `dlopen libvulkan.so` 才存在的生命周期坑。

**为什么这么设计**：把「backend 身份」与「backend 资源」放在同一个 const 成员上，让 surface 工厂只需要一次 `switch`，避免 `PlatformView` 里散落 `enable_impeller` 布尔判断。这是相对 Android `AndroidContext::IsDynamicSelection()`（动态后端选择，[`platform_view_android.cc:81`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android.cc#L81)）的简化——OHOS 没有实现动态选择。

**常见误解**：
- 以为 `default: FML_DCHECK(false)` 能兜住错误后端。在 OHOS 上它**不会 abort**（[`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290) 的 `KillProcess` 在 `FML_OS_OHOS` 下只 `HILOG_ERROR` 就返回，[`logging.h:71`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L71) 的声明也不是 `[[noreturn]]`），且 release 构建里 `FML_DCHECK` 直接展开成 `true || (cond) ? (void)0 : ...`（[`logging.h:92-96`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L92-L96)、`:125`），连日志都没有。所以 default 分支的真实语义是「静默返回 nullptr」。
- 以为 `createOHOSContext` 的 `default` 会返回 nullptr 然后被上层挡住。实际上 [`platform_view_ohos.cpp:119`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L119) 的 `if (ohos_context_)` 会静默跳过整块初始化，`ohos_surface_` 保持 nullptr，而 `CreateSnapshotSurfaceProducer`（`:525`）无条件解引用它——详见 §8。

### 3.3 阶段 C：Surface 生命周期——三个系统回调 + 四个主动方法

**做什么**：`XComponentBase` 对外暴露 3 个系统回调（`OnSurfaceCreated` / `OnSurfaceChanged` / `OnSurfaceDestroyed`）与 4 个主动方法（`SetNativeXComponent` / `AttachFlutterEngine` / `PreDraw` / `DetachFlutterEngine`）。它们的时序不是线性的，而是由 ArkUI 的 XComponent 与 Flutter 引擎两条时间线交织决定。

**关键锚点**：
- `OnSurfaceCreated`（声明）— [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:48`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L48)
- `OnSurfaceChanged`（声明）— 同一文件 `:49`
- `OnSurfaceDestroyed`（声明）— 同一文件 `:50`
- `XComponentBase::OnSurfaceCreated`（实现）— [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:644`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L644)
- `PlatformViewOHOSNapi::SurfaceCreated` — [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2060`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2060)

**逐方法说明**：

1. **`SetNativeXComponent`**（`adapter.cpp:552`）：`Export` 之后立刻调用。做三件事——存 `nativeXComponent_`、`BindXComponentCallback()` 填函数指针表、注册 callback 与 mouse callback。注意它**不碰 window**，此时还没有 surface。

2. **`AttachFlutterEngine(shellholderId)`**（`adapter.cpp:494`）：ArkTS 侧 `FlutterView.onSurfaceCreated`（`FlutterView.ets:1112`）在 `isAttachedToFlutterEngine() && !isXComponentAttachedToEngine` 时调 `xComponentAttachFlutterEngine`（`FlutterNapi.ets:770`）→ NAPI `nativeXComponentAttachFlutterEngine`（`napi:2113`）→ `XComponentAdapter::AttachFlutterEngine`（`adapter.cpp:96`）→ 找到 id 对应的 `XComponentBase` → `AttachFlutterEngine`。这里把 `shellholderId`（字符串化的 `OHOSShellHolder*` 指针，`adapter.cpp:500-501` 的 `reinterpret_cast`）存下来，并置 `is_engine_attached_ = true`。**如果此时 `window_` 已非空**（系统回调先到），立刻补发 `PlatformViewOHOSNapi::SurfaceCreated`（`adapter.cpp:507-509`）。

3. **`PreDraw(shellholderId, width, height)`**（`adapter.cpp:513`）：预载路径，只在引擎 attach 前就拿到尺寸时用。它**不复用 `window_`**，而是走 `PlatformViewOHOSNapi::SurfacePreload`（`adapter.cpp:525`）→ `PlatformViewOHOS::Preload`（[`platform_view_ohos.cpp:215`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L215)）→ Raster 线程 `surface->PrepareOffscreenWindow(width, height)` → 成功后 `PlatformView::NotifyCreated()` 并置 `window_is_preload_ = true`（[`platform_view_ohos.cpp:236-237`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L236-L237)）。`is_surface_preloaded_` 是幂等闸门（`adapter.cpp:522-524`）。

4. **`DetachFlutterEngine()`**（`adapter.cpp:530`）：清 `shellholderId_` / `shellholder_ptr_` / 3 个 bool，且在 `window_ != nullptr` 时调 `SurfaceDestroyed`（`adapter.cpp:536`）。

5. **`OnSurfaceCreated`**（`adapter.cpp:644`）：顺序非常关键，且和「谁先到」无关——
   - 若 `window_` 已非空就 `LOGE` 警告（重复 created），但仍覆盖；
   - `window_ = window`；
   - `OH_NativeXComponent_GetXComponentSize(component, window, &width_, &height_)`（`:656`）——**尺寸的唯一权威来源**；
   - `OH_NativeWindow_NativeObjectReference(window_)`（`:664`）——**加引用**，与 `OnSurfaceDestroyed` 里的 `OH_NativeWindow_NativeObjectUnreference`（`:728`）配对。这一步是 OHOS 特有的：window 的所有权在 ArkUI，引擎只是借用，必须显式加/减引用，否则 ArkUI 侧销毁后引擎手里是悬垂指针；
   - `OH_NativeXComponent_SetNeedSoftKeyboard(component, true)`（`:672`）——保证 XComponent 重新获焦时软键盘不被系统自动收起；
   - `SetNativeWindowOpt((OHNativeWindow*)window, width_, height_)`（`:680` → `:173`）：三次 `OH_NativeWindow_NativeWindowHandleOpt`，分别设 `SET_USAGE`（`NATIVEBUFFER_USAGE_HW_TEXTURE | HW_RENDER | MEM_DMA`）、`SET_BUFFER_GEOMETRY`、`SET_FORMAT = kPixelFmtRgba8888`（[`types.h:10`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/types.h#L10) 里 `constexpr int kPixelFmtRgba8888 = 12;`）。**这三步必须在把 window 交给 EGL/Vulkan 之前做**，否则驱动按默认 usage/format 分配 buffer；
   - 最后若 `is_engine_attached_` 才 `PlatformViewOHOSNapi::SurfaceCreated`（`:696`）。

6. **`OnSurfaceChanged`**（`adapter.cpp:704`）：只重取尺寸后调 `SurfaceChanged`（`napi:2080`），**不动 `window_`**。真正的工作在 `PlatformViewOHOS::NotifySurfaceWindowChanged`（`:244`）——先 `TeardownOnScreenContext()`，再 `native_window->SetSize(width, height)`，再 `SetDisplayWindow`（[`platform_view_ohos.cpp:263-266`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L263-L266)）。注释解释了为什么必须在这条路径上重设尺寸：Vulkan 可能在 raster 到达前就用旧尺寸请求 buffer，导致尺寸被「回滚」（`:256-262`）。这个函数用 `AutoResetWaitableEvent` **同步等待** raster 线程完成——与 `NotifyCreate` 的「投递即返回」形成对比。

7. **`OnSurfaceDestroyed`**（`adapter.cpp:721`）：`window_ != window` 时 `LOGE`（不 return）→ `ObjectUnreference` → `window_ = nullptr` → `SurfaceDestroyed`（`napi:2092`）→ 该函数里先 flush hiappevent，再 `PlatformViewOHOS::OnSurfaceDestroyed()`（更新回收状态为 `kAggressive`，[`platform_view_ohos.cpp:1061-1068`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L1061-L1068)），再 `NotifyDestroyed()`（`:313`）。

**为什么这么设计**：`window_` 是唯一的「surface 是否就绪」标志，`is_engine_attached_` 是唯一的「引擎是否就绪」标志，两个回调各自检查对方的标志再补发——这样无论 ArkUI 的 `onLoad`/`onSurfaceCreated` 与引擎的 `attach` 谁先到，最终都恰好建一次 surface。这是被多引擎/页面跳转场景逼出来的：跳转过程中 `detachEngine` 会带来一次 `NotifyDestroyed`（连带 unregister texture），回来时必须重新注册，这在 `NotifyCreate` 里有对应注释（[`platform_view_ohos.cpp:160-163`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L160-L163)）。

**常见误解**：
- 以为 `OnSurfaceChanged` 会新建一个 `OH_NativeWindow` 包装。它复用了 `XComponentBase::window_`，`PlatformViewOHOSNapi::SurfaceChanged` 只是把它重新 `MakeRefCounted` 一次（`napi:2085-2086`）。
- 以为 `PreDraw` 是 `AttachFlutterEngine` 的前置条件。恰恰相反：`PreDraw` 在 `is_surface_preloaded_` 为真时直接 `return`（`adapter.cpp:522`），它是「没有 window 也想先出第一帧」的旁路；`AttachFlutterEngine` 才是主路。

### 3.4 阶段 D：window 怎么传下去——`void*` 到 `OHOSSurface`

**做什么**：把 ArkUI 给的裸 `void* window` 变成 `OHOSSurface` 能用的句柄。这一路上有 4 次类型/所有权形态变化。

**关键锚点**：
- `OH_NativeWindow_NativeObjectReference` — [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:664`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L664)
- `fml::MakeRefCounted<OHOSNativeWindow>` — [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2064)
- `PlatformViewOHOS::NotifyCreate` — [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147)
- `OHOSSurface::SetDisplayWindow` — [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp:117`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L117)
- `class OHOSNativeWindow` — [`engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.h#L21)

**四步形态变化**：

- **形态 1｜`void* window`**，[`ohos_xcomponent_adapter.cpp:644`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L644)：ArkUI 传进来的不透明句柄，实际是 `OHNativeWindow*`。
- **形态 2｜`OH_NativeWindow*` 强转**，[`ohos_xcomponent_adapter.cpp:680`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L680) 的 `(OHNativeWindow*)window`：只用于 `OH_NativeWindow_NativeWindowHandleOpt` 设 usage/geometry/format。
- **形态 3｜`fml::RefPtr<OHOSNativeWindow>`**，`napi:2064-2065` 的 `static_cast<OHNativeWindow*>(window)` 加 `MakeRefCounted`：跨线程安全的关键——`OHOSNativeWindow` 继承 `fml::RefCountedThreadSafe`，可以安全地从 Platform 线程投递到 Raster 线程。
- **形态 4｜`OHOSNativeWindow::Handle`（即 `OHNativeWindow*`）**，各 surface 的 `SetNativeWindow` 入参：最终交给 `eglCreateWindowSurface` 或 `vkCreateOHOSSurface`。

`OHOSNativeWindow` 本身极薄（[`ohos_native_window.h:21-56`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.h#L21-L56)），只做 4 件事：
- 存 `Handle window_` + `is_preload_` + `is_fake_window_`；
- `IsValid()` = `window_ != nullptr`（[`ohos_native_window.cpp:27-29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp#L27-L29)）；
- `GetSize()` / `SetSize()` 都翻译成 `OH_NativeWindow_NativeWindowHandleOpt(GET_BUFFER_GEOMETRY / SET_BUFFER_GEOMETRY)`（[`ohos_native_window.cpp:31-55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp#L31-L55)）。注意 `GetSize` 的参数顺序是 `&height, &width` 再 `SkISize::Make(width, height)`（[`ohos_native_window.cpp:34-41`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp#L34-L41)）——SDK 该 opt 的输出顺序是 height 在前，这里做了交换，是个容易看漏的细节；
- **析构不做任何释放**（[`ohos_native_window.cpp:21-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp#L21-L25) 只把 `window_` 置空），真正的引用计数在 `XComponentBase::OnSurfaceDestroyed` 里的 `ObjectUnreference`。这是 OHOS 与 Android 的一个实质差异：Android 的 `AndroidNativeWindow` 析构会 `ANativeWindow_release`，OHOS 不会。

`NotifyCreate` 的关键结构是「Platform 线程准备 → Raster 线程落地」：

```cpp
// platform_view_ohos.cpp:154-200 摘要
cached_native_window_ = native_window;            // 供 reclaim 后重建
if (ohos_surface_) {
  InstallFirstFrameCallback();
  for (auto [id, tex] : all_external_texture_) { RegisterTexture(tex); ... }   // :164-171
  fml::TaskRunner::RunNowOrPostTask(raster, [&, surface = ohos_surface_.get(),
                                            native_window = std::move(native_window)] {
    bool set_window_result = surface->SetDisplayWindow(native_window);          // :178
    if (!window_is_preload_) { PlatformView::NotifyCreated(); }                  // :192
    else if (surface->NeedNewFrame()) { PlatformView::ScheduleFrame(); }         // :194
    else { ...FireFirstFrameCallback... }                                        // :198
  });
  { std::lock_guard lock(*bridge_mutex_); while (!semantics_queue_.empty()) ... } // :202-209
}
```

三个细节值得指出：

1. **`RegisterTexture` 必须在 `PlatformView::NotifyCreated()` 之前**（注释 `:165-167` 明说）：外部纹理的 `onGrContextCreate` 在 `NotifyCreated` 里回调，晚注册就拿不到 GrContext。
2. **`set_window_result` 只影响日志，不影响控制流**。`:181-187` 是 if/else 打日志，`:190` 的 `PlatformView::NotifyCreated()` 无条件执行。因此 `SetDisplayWindow` 失败时引擎仍认为 surface 就绪。这是 §8 第 5 条的依据。
3. **semantics 的 drain 点在 `NotifyCreate` 里**，不在 `UpdateSemantics`。这是 FLOW-10 依赖本流程的原因（`UpdateSemantics` 在 `bridge_->provider_ohos_ == nullptr` 时只入队，[`platform_view_ohos.cpp:460-464`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L460-L464)）。

`SetDisplayWindow`（[`ohos_surface.cpp:117-167`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L117-L167)）是「一个 window 三种处理」的分水岭，逻辑值得完整拆开：

- 先取 `window->GetSize()` 存进 `window_size_`，并 `need_schedule_frame_ = false`；
- **分支①：同一个 window 句柄**（`window->Gethandle() == native_window_->Gethandle()`）→ 只调 `OnScreenSurfaceResize(size)`，**不重建 surface**。注释解释了两个路径的差异（`:135-141`）：Vulkan 下用同一个 window 重建 swapchain 会 hang 在 `requestBuffer`；GL 下 `TeardownOnScreenContext` 之后 EGLSurface 已被销毁，所以 resize 必须真的重建。
- **分支②：尺寸与离屏 window 不一致**（或没有离屏 window）→ `SetNativeWindow(window)` 然后 `ReleaseOffscreenWindow()`。注释特别强调「旧 swapchain 必须先销毁再释放 window，否则 Vulkan 崩溃」（`:148-149`）。
- **分支③：尺寸一致且有离屏 window** → 复用：`SetNativeWindow` + `PaintOffscreenData(last_nativewindow_buffer_, last_fence_fd_)`，成功则清 buffer/fence，失败则置 `need_schedule_frame_ = true`（`:155-164`）。这是「预载那一帧」的落地路径——`Preload` 期间渲染到离屏 `OH_NativeImage`，窗口就绪后把这帧直接 attach+flush 上去，省掉一次完整重绘。

**为什么这么设计**：OHOS 的 `OH_NativeWindow` 既是「生产端句柄」也是「消费端句柄」，」同一个 handle 不能既当 swapchain 目标又当 BufferQueue 生产者。所以引入 `OH_NativeImage` 做离屏中介，`OnFrameAvailable`（[`ohos_surface.cpp:169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L169)）在 raster 线程里 `AcquireNativeWindowBuffer`，把 buffer 存进 `last_nativewindow_buffer_` 等 window 就绪。全局 `g_surface_is_alive` map + `g_surface_alive_mutex`（[`ohos_surface.cpp:14-15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L14-L15)）是为了让这个静态回调能判断 `this` 是否已析构——回调没有 weak_ptr 可用，只能靠外部存活表。

**常见误解**：以为 `NotifyCreate` 是同步的。它是 `RunNowOrPostTask` + 立即返回（捕获列表里 `surface` 是裸指针、`native_window` 被 move 进 lambda），所以 `NotifyCreate` 返回时 surface 还没拿到 window。只有 `NotifySurfaceWindowChanged`（`:249-279`）与 `NotifyChanged`（`:289-296`）用 `AutoResetWaitableEvent` 同步等待。

### 3.5 阶段 E：尺寸与视口——ArkTS 的 `onAreaChange` 为什么会被覆盖

**做什么**：ArkTS 侧有一套完整的 viewport metrics 计算，最终通过 NAPI 送到 `PlatformViewOHOS::SetViewportMetrics`；但 C++ 侧会用「window buffer 的实际尺寸」覆盖它的 `physical_width/height`。

**关键锚点**：
- `onAreaChange(newArea` — `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1154`
- `vp2px` — 同一文件 `:1157`
- `updateViewportMetrics` — 同一文件 `:1265`
- `setViewportMetrics`（ArkTS 包装）— `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:394`
- `nativeSetViewportMetrics` — [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:916`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L916)
- `PlatformViewOHOS::SetViewportMetrics` — [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:371`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L371)
- `PlatformViewOHOS::UpdateDisplaySize` — [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:300`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L300)

链路是：`onAreaChange(newArea)` → `viewportMetrics.physicalWidth = vp2px(newArea.width)`（`FlutterView.ets:1157`，**vp→px 的换算发生在 ArkTS**）→ 若 metrics 变化则 `updateViewportMetrics()`（`:1190-1196`）→ `setViewportMetrics(devicePixelRatio, physicalWidth, ...)` 共 20 个参数（`FlutterNapi.ets:394-400`）→ `nativeSetViewportMetrics`（`napi:916`，`argc = 20` 逐个 `napi_get_value_int64`）→ 拼成 `flutter::ViewportMetrics`（`napi:1124-1146`，`display_id` 硬编码 0）→ `SetViewportMetrics(kFlutterImplicitViewId, metrics)`（`napi:1148`）。

C++ 侧的覆盖逻辑在 [`platform_view_ohos.cpp:371-390`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L371-L390)：

```cpp
void PlatformViewOHOS::SetViewportMetrics(int64_t view_id, ViewportMetrics& metrics) {
  if (display_width_ != 0 && display_height_ != 0) {
    metrics.physical_width = display_width_;      // :381
    metrics.physical_height = display_height_;    // :382
  }
  ...
  viewport_metrics_ = metrics;
  PlatformView::SetViewportMetrics(view_id, metrics);
}
```

`display_width_/display_height_` 的唯一写入口是 `UpdateDisplaySize`（`:300-310`），而它被 `PlatformViewOHOSNapi::SurfaceCreated`（`napi:2067`）与 `SurfacePreload`（`napi:2076`）用 `OH_NativeXComponent_GetXComponentSize` 的结果调用。注释把理由写得很直白（`:374-380`）：ArkUI 的尺寸变更通知比 window 实际变化晚几十毫秒，用它会「视觉异常」；用先前设置的 window 尺寸当 `physical_size` 才能保证 viewport 与 buffer 尺寸一致，代价是**ArkUI 层的尺寸更新不会生效**。单测把这个契约钉死了：`SetViewportMetricsUsesDisplaySizeWhenSet`（[`platform_view_ohos_unittests.cpp:882-905`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L882-L905)）先设 100×200 生效，`UpdateDisplaySize(640,480)` 后变成 640×480，再传 100×200 仍被覆盖成 640。

另外注意 ArkTS 侧还有两个**不喂物理尺寸**的 `onAreaChange` 调用点：`FlutterPage.ets:77` 的 `.onAreaChange` 只在 `globalPosition.y` 变化时处理窗口装饰安全区；`FlutterView.ets:966` 的 `this.onAreaChange(newArea, true)` 用 `px2vp(displayInfo.width)` 反推，且当已有非零 metrics 时把 `newArea` 置 null（`:963-965`）——即「有 metrics 就不要用 displayInfo」。

`OHOSDisplay`（[`ohos_display.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.h#L18)）提供什么：它继承上游 `Display`，构造时把 4 个值塞进基类（[`ohos_display.cpp:12-18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.cpp#L12-L18)）——`id=0`、`refresh_rate`、`width`、`height`、`density_pixels`，四个 getter 全部直接读 `PlatformViewOHOSNapi` 的静态字段（`:20-34`）。这些静态字段由 NAPI 侧写入：`display_refresh_rate` 默认 60（`napi:45`）由 `nativeUpdateRefreshRate`（`:1186`，`:1208` 写入）更新；`display_width/height` 默认 0（`napi:43-44`）由 `nativeUpdateSize`（`:1222`，`:1253-1254` 写入）更新；`display_density_pixels` 默认 1.0 由 `nativeUpdateDensity`（`:1261`，`:1283` 写入）更新。`OHOSDisplay` 在 [`ohos_shell_holder.cpp:449`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L449) 被放进 `displays` 并 `shell_->OnDisplayUpdates(std::move(displays))`（`:452`）。

**注意一个容易搞混的分工**：`OHOSDisplay` 的 `GetWidth/GetHeight` 来自**屏幕**（`nativeUpdateSize`），而 `SetViewportMetrics` 的 `physical_width` 来自**XComponent 的 buffer 尺寸**（`GetXComponentSize`）。两者在多窗口/分屏下不相等。

**为什么这么设计**：`OHOSDisplay` 是「给引擎的 DisplayManager 查询用」（刷新率、屏幕密度、物理屏幕尺寸），而 viewport metrics 是「这一帧画到多大的 buffer 上」。把后者钉在 window 实际尺寸上，是 Vulkan swapchain 与 EGL surface 的唯一硬约束。

**常见误解**：以为 `onAreaChange` 是 viewport 的唯一来源。实际上 `devicePixelRatio` 也走同一条路（`FlutterView.ets:443-448` 检测 DPI 变化后 `onAreaChange(null)` 只更新 DPR），而 `physical_view_padding/inset` 全部由 ArkUI 安全区计算（`:1162-1189`）——**padding/inset 走 ArkTS，physical size 走 C++**。这个分裂是 §8 第 9 条的背景。

### 3.6 阶段 F：buffer 与上屏——三条路径三种 swap

**做什么**：把渲染结果交给系统合成器。三条路径的「flush」原语完全不同。

**关键锚点**：
- `OhosSurfaceGLSkia::GLContextPresent` — [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:244`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L244)
- `OhosEGLSurface::SwapBuffers` — [`engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp:232`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L232)
- `OHOSSurfaceVulkanImpeller::SetPresentInfo` — [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:178`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L178)
- `OHOSSurfaceSoftware::PresentBackingStore` — [`engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp:135`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L135)
- `OH_NativeWindow_NativeWindowRequestBuffer` — [`engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L161)

**GL 路径（活路径①）**：`GLContextPresent`（`gl_skia.cpp:244-267`）先做 PTS 上报，再 swap。

```cpp
if (native_window_ && native_window_->IsValid() && present_info.presentation_time) {
  onscreen_surface_->SetPresentationTime(*present_info.presentation_time);      // :255
  uint64_t present_time = ...ToNanoseconds();
  present_time -= fml::TimeDelta::FromMilliseconds(2).ToNanoseconds();          // :261
  OH_NativeWindow_NativeWindowHandleOpt(handle, SET_DESIRED_PRESENT_TIMESTAMP, present_time); // :262
}
return onscreen_surface_->SwapBuffers(present_info.frame_damage);               // :266
```

两个 OHOS 特有细节：(a) 走两条不同的 PTS 通路——`SetPresentationTime` 用 EGL 扩展 `eglPresentationTimeANDROID`（[`ohos_egl_surface.h:115`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.h#L115) 的 `PFNEGLPRESENTATIONTIMEANDROIDPROC`，[`ohos_egl_surface.cpp:222-230`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L222-L230)），而 `SET_DESIRED_PRESENT_TIMESTAMP` 是 OHOS 的 NativeWindow opt（原生 buffer 层）；(b) 时间戳要**减 2ms**，注释说明是躲「ui_timestamp 略大于 now_time 导致该帧被跳过」以及 120Hz 下 vsync 周期 7.1ms 的抖动（`gl_skia.cpp:258-261`）。

`SwapBuffers` 本身（[`ohos_egl_surface.cpp:232-235`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L232-L235)）落到 `OhosEGLSurfaceDamage::SwapBuffersWithDamage`，该函数按扩展探测结果选择：`eglSwapBuffersWithDamageEXT` / `eglSwapBuffersWithDamageKHR` / 退回 `eglSwapBuffers`（[`ohos_egl_surface.cpp:74-82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L74-L82)、`:124-135`）。扩展探测在 `init()` 里用 `eglQueryString(display, EGL_EXTENSIONS)` + `HasExtension` 完成（`:68-84`），且 `partial_redraw_supported_` 被硬置 false（`:84`）——**部分重绘在本树里实际未启用**，`SupportsPartialRepaint()` 恒 false。聚合层还有一个保护：`GLContextPresent` 先判 `onscreen_surface_` 非空（`:248`），因为 `TeardownOnScreenContext` 会把它置 nullptr。

**Vulkan 路径（活路径②）**：swapchain 的 Acquire/Present 完全在 `impeller::SurfaceContextVK` 内部，`OHOSSurfaceVulkanImpeller` 只提供两样东西：(a) 通过 `CreateOHOSSurface` 把 window 变成 `VkSurfaceKHR`（[`ohos_surface_vulkan_impeller.cpp:114`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L114)）；(b) 通过 `SetPresentInfo`（`:178-208`）在 present 前把 `SET_DESIRED_PRESENT_TIMESTAMP` 写进 window（`:204-206`）。注意 `SetPresentInfo` 在 `present_info.presentation_time` 为空时**返回 false**（`:198-200`），即不使用默认时间戳。`GPUSurfaceVulkanImpeller` 会在 present 流程里调 `ohos_delegate->SetPresentInfo(present_info)`（[`engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc:137`](../../../flutter_ohos/engine/src/flutter/shell/gpu/gpu_surface_vulkan_impeller.cc#L137)）。

**Software 路径（单测可达）**：`PresentBackingStore`（[`ohos_surface_software.cpp:135-258`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L135-L258)）是三条里唯一手工管理 buffer 的：`OH_NativeWindow_NativeWindowRequestBuffer`（`:161`）→ `OH_NativeWindow_GetBufferHandleFromNative`（`:172`）→ `mmap` bufferHandle->fd（`:190`）→ `SkCanvas::MakeRasterDirect` 直接画进映射内存（`:211`）→ `munmap`（`:242`）→ `OH_NativeWindow_NativeWindowFlushBuffer`（`:246`）→ `OH_NativeWindow_DestroyNativeWindowBuffer`（`:256`）。注意 `bytesPerPixel` 被硬写成 1（`:208`，原本的 `SkColorTypeBytesPerPixel` 被注释掉），stride 计算 `bufferHandle->stride * bytesPerPixel` 因此等于 stride 本身——这是个可疑点，只在单测的 stub buffer 下验证过（多个用例因「no mappable fd source for the stub BufferHandle」直接 `GTEST_SKIP`，见 [`ohos_surface_software_unittests.cpp:220`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software_unittests.cpp#L220)、`:234`）。

**`ohos_unified_surface` 解决什么问题——答案：目前什么也没解决**

`ohos_unified_surface.h`（68 行）声明了一个 `OHOSUnifiedSurface : public GPUSurfaceGLDelegate, public OHOSSurface`，看起来是要把 GL 路径的 delegate 职责与 OHOSSurface 的生命周期合并成一个类。但实测：

- **不在构建里**：`grep -rn "unified" BUILD.gn` 零命中，`ohos_unified_surface.cpp`（只有 12 行，一个空构造函数）也没有被任何 target 引用；
- **不可编译**：`IsValid()`、`TeardownOnScreenContext()`、`OnScreenSurfaceResize` 等大量方法 `{}` 空体却要返回 `bool`；`CreateSnapshotSurface()` 声明缺返回类型（[`ohos_unified_surface.h:34-36`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_unified_surface.h#L34-L36)），直接语法错误；
- **无引用**：全树唯一提到 `OHOSUnifiedSurface` 的地方就是它自己的 `.h/.cpp`。

所以「surface 复用」与「多引擎共享」这两个猜想都**没有源码证据**。能确定的是：它是一个**未完成的草案，且当前处于不可用状态**。真正的「surface 复用」逻辑在别处——`SetDisplayWindow` 的同 handle 分支（[`ohos_surface.cpp:129-144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L129-L144)）与离屏 `OH_NativeImage` 复用（`:146-166`）。

**`ohos_snapshot_surface_producer` 用于什么**：截图/快照（`SnapshotSurfaceProducer` 是上游 rasterizer 用来创建「不依赖屏幕 surface 的离屏 surface」的接口，典型场景是 `Scene.toImage` / deferred image / 平台视图快照）。OHOS 的实现是一个纯转发器：`CreateSnapshotSurface()` 直接调 `ohos_surface_.CreateSnapshotSurface()`（[`ohos_snapshot_surface_producer.cpp:18-21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.cpp#L18-L21)）。但**基类和 Vulkan 都不提供实现**：

- `OHOSSurface::CreateSnapshotSurface()` 基类 `return nullptr;`（[`ohos_surface.cpp:23-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23-L25)）；
- `OHOSSurfaceVulkanImpeller` 没有覆写 → Vulkan 下走基类 → nullptr；
- `OHOSSurfaceSoftware` 没有覆写 → nullptr；
- 只有 `OhosSurfaceGLSkia::CreateSnapshotSurface()`（[`ohos_surface_gl_skia.cpp:327-342`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L327-L342)）真的建了 pbuffer + GrContext 并返回 `GPUSurfaceGLSkia`。

也就是说：**快照能力只在 Skia/GL 路径存在**。这个结论对 FLOW-09（截图/纹理）有直接影响。

**为什么这么设计**：三条后端的上屏原语本来就是三套（EGL / VkSwapchain / 手工 BufferQueue），`OHOSSurface` 的抽象只能到「给我一个 window，我给你一个 `Surface`」，再往下就分叉。`PaintOffscreenData` 这个虚函数（[`ohos_surface.h:49-51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h#L49-L51)，默认 `return false`）就是为 GL 路径的「把离屏 buffer attach 到屏幕 window」准备的，Vulkan 覆写成自己的 swapchain 复用（[`ohos_surface_vulkan_impeller.cpp:135-162`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L135-L162) 的注释解释了为什么 Vulkan 不能直接搬这套：干净的 NativeWindow 才能建 swapchain，任何 flush 都会让 swapchain 创建 stall）。

**常见误解**：
- 以为 `OHOSSurface::OnFrameAvailable` 是「新帧可以上屏了」的通知。它是**离屏生产者**的回调（注释 [`ohos_surface.cpp:171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L171)：这个回调在 raster 线程被调用，因为我们是 producer），做的是 `ReleaseNativeWindowBuffer` + `AcquireNativeWindowBuffer`，把 buffer 存起来等 window。
- 以为 `g_surface_is_alive` 是线程安全的引用计数。它只是个 `map<uint64_t,bool>`（key 是 `this` 指针），在 `PrepareOffscreenWindow` 里置 true、在 `~OHOSSurface` 里 erase，全靠 `g_surface_alive_mutex` 保护。函数指针回调没有 weak_ptr，所以只能用这种「存活表」模式。

### 3.7 阶段 G：Impeller Vulkan 特有能力探测

**做什么**：`kImpellerVulkan` 路径要求三件系统能力，缺一即静默降级。

**关键锚点**：
- `flutter/impeller/renderer/backend/vulkan/context_vk.h`（include）— [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:16`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L16)
- `fml::NativeLibrary::Create("libvulkan.so")` — [`engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L82)
- `impeller::ContextVK::Create` — [`engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp:60`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L60)
- `CreateOHOSSurface` — [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:114`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L114)（实现 [`engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc:159`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L159)）
- `vkCreateSurfaceOHOS` — [`engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc:165`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L165)
- `VK_OHOS_surface` — [`engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc:133`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc#L133)
- `std::static_pointer_cast<impeller::ContextVK>` — [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:631`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L631)

**为什么 [`platform_view_ohos.cpp:16`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L16) 要 include `context_vk.h`**：因为这个文件里有两处需要**具体到 `ContextVK` 类型**的操作，而 `impeller::Context` 抽象基类不够用：

1. `CreateExternalTexture`（[`platform_view_ohos.cpp:630-633`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L630-L633)）：`OHOSExternalTextureVulkan` 的构造函数要 `std::shared_ptr<impeller::ContextVK>`，所以必须 `static_pointer_cast` 下来；
2. Vulkan surface 的构造（[`ohos_surface_vulkan_impeller.cpp:26-28`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L26-L28)）：`impeller::ContextVK::Cast(*ohos_context->GetImpellerContext()).CreateSurfaceContext()`。

`ContextVK::Cast` 来自 `impeller::BackendCast`，实现是**纯 `reinterpret_cast`**（[`engine/src/flutter/impeller/base/backend_cast.h:13`](../../../flutter_ohos/engine/src/flutter/impeller/base/backend_cast.h#L13)）：

```cpp
static Sub& Cast(Base& base) { return reinterpret_cast<Sub&>(base); }
```

没有任何 `dynamic_cast`、没有 type tag 校验。所以「`GetImpellerContext()` 返回的一定是 `ContextVK`」这条不变量完全靠 `RenderingApi() == kImpellerVulkan` 来保证——这也是 §3.2 里 `OHOSContextGLImpeller` 那个空壳危险的原因（它的 `RenderingApi()` 也是 `kOpenGLES`，一旦接错就是 reinterpret_cast 到错误类型）。

**三项系统能力探测**：

| 能力 | 探测点 | 失败后果 |
|---|---|---|
| `libvulkan.so` 可加载 | [`ohos_context_vulkan_impeller.cpp:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L82) `fml::NativeLibrary::Create("libvulkan.so")` | `vulkan_dylib` 为空 → `CreateImpellerContext` 直接 `VALIDATION_LOG << "Could not open the Vulkan dylib."` 返回 nullptr（`:25-27`）→ `is_valid_ = false` |
| `vkGetInstanceProcAddr` 可解析 | [`ohos_context_vulkan_impeller.cpp:44-51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L44-L51) | 返回 nullptr → 同上 |
| `VK_OHOS_surface` 扩展存在 | [`capabilities_vk.cc:133-136`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc#L133-L136) 把它 push 进 `required`；[`surface_context_vk.cc:165-171`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L165-L171) 用 `getProcAddr("vkCreateSurfaceOHOS")` 二次确认 | `CreateOHOSSurface` 返回 `VK_NULL_HANDLE` → `SetNativeWindow` 返回 false（[`ohos_surface_vulkan_impeller.cpp:116-119`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L116-L119)）→ `SetDisplayWindow` false → **但 `NotifyCreated` 仍被调用**（见 §3.4 第 2 点） |

单测把这个契约固化成了规格：`SetNativeWindowFailsWithoutVkExtension`（[`ohos_surface_vulkan_impeller_unittests.cpp:184-191`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller_unittests.cpp#L184-L191)）用一个 fake window 断言 `SetNativeWindow` 返回 false 且 `native_window_` 被保留（`EXPECT_EQ(surface_->native_window().get(), window.get())`——注意这里 window 被保留了，和「`!window` 时置空」不同）。

[`capabilities_vk.cc:133`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc#L133) 的写法也值得注意：`VK_OHOS_surface` 是**「有就加进 required」而不是「必须有」**，与 `VK_KHR_android_surface`（`:128`）、`VK_EXT_metal_surface`（`:113`）并列——说明 Impeller 的设备能力探测是跨平台统一的，OHOS 只是其中一个 WSI 分支。`has_wsi` 标志在这一串 if 里被反复置 true，最终决定 context 是否可用（具体判定在后续代码，属 Impeller 内部，本文不展开）。

**为什么这么设计**：OHOS 的 Vulkan WSI 不是标准扩展（`VK_OHOS_surface` 是 OHOS 自有），所以既不能用 `VK_KHR_surface` 的通用流程，也不能假设驱动一定支持。更关键的是 `libvulkan.so` 是**运行时才确定存在**的（低端设备可能完全没有 Vulkan 驱动），所以必须 `dlopen` 而不是链接期依赖——这也是 `vulkan_dylib_` 要放在 `OHOSContext` 基类里的原因（§3.2 的生命周期坑）。

**常见误解**：以为 `settings.enable_impeller` 为 true 就走 Vulkan。实际上 OHOS 侧 `enable_impeller` 只是 [`ohos_main.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156) 的**输入**，真正决定路径的是 `ohos_rendering_api`；而 ArkTS 侧还要过一道 `deviceInfo.productModel != "emulator"`（`FlutterLoader.ets:319`）。模式机（emulator）永远走 Skia/GL 这条路，这也是 `OhosSurfaceGLSkia::GetGLInterface` 里那个 `Mali-G78` 模拟器 workaround（[`ohos_surface_gl_skia.cpp:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L23)、`:295-320`）存在的理由。

### 3.8 阶段 H：与上游「已全面转向 Impeller」叙事的对比

这是本流程最需要说清的一个判断。

**本树的实际事实**：

| 平台 | 后端枚举 | GL 路径的实现 | 是否有 GL+Impeller |
|---|---|---|---|
| OHOS | `kSoftware` / `kOpenGLES` / `kImpellerVulkan`（[`common/settings.h:26-30`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26-L30)） | **Skia/Ganesh**：`kOpenGLES` → `OhosSurfaceGLSkia` → `GPUSurfaceGLSkia` | **无**（四文件未接线） |
| Android | `kSoftware` / `kSkiaOpenGLES` / `kImpellerOpenGLES` / `kImpellerVulkan` / `kImpellerAutoselect`（[`android_rendering_selector.h:11-19`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_rendering_selector.h#L11-L19)） | `kSkiaOpenGLES` → `AndroidSurfaceGLSkia`；`kImpellerOpenGLES` → `AndroidSurfaceGLImpeller` | **有**（[`platform_view_android.cc:90-96`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android.cc#L90-L96)） |
| iOS | `kSoftware` / `kMetal`（[`rendering_api_selection.h:14-17`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/rendering_api_selection.h#L14-L17)）+ `IOSRenderingBackend::kSkia/kImpeller` | **没有 Skia**：`kSkia` 直接 `logFatal:@"Impeller opt-out unavailable."` 并返回 nullptr（[`ios_surface.mm:26-28`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/ios_surface.mm#L26-L28)） | 不适用（Impeller only） |

三条结论：

1. **OHOS 的 GL 路径就是 Skia/Ganesh，不是 Impeller**。反推链条是闭合的：[`settings.h:236`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L236) 对非 Android/iOS 平台 `enable_impeller = false`（OHOS 落在 `#else` 分支）→ [`ohos_main.cpp:156-159`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L159) 的 `if (enable_impeller) ... else kOpenGLES` → 工厂 `kOpenGLES` 分支无条件 `OhosSurfaceGLSkia`（[`platform_view_ohos.cpp:56-58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L56-L58)，`enable_impeller_` 参数在 `cc1235737f0` 已被删除）→ `OhosSurfaceGLSkia::CreateGPUSurface` 造 `GPUSurfaceGLSkia` 并管 `sk_sp<GrDirectContext>`（[`ohos_surface_gl_skia.cpp:64-82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L64-L82)）。整条链上没有任何 Impeller 类型。
2. **`kOpenGLES` 这个命名本身是个陷阱**。它叫「OpenGLES」而不是「SkiaOpenGLES」（Android 用后者），名字里不含后端信息；再叠加 `OHOSRenderingAPI::kOpenGLES` 被 `OHOSContextGLImpeller` 也用了一次（[`ohos_context_gl_impeller.cpp:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.cpp#L13)），就会自然产生「OHOS 有 GL+Impeller」的误读。这是命名遗留问题，不是功能。
3. **「上游已全面转向 Impeller」这个叙事对 OHOS 不成立，而且本树的 OHOS 是相对上游的「滞后分支」**。iOS 已经硬性禁止 Skia；Android 保留 Skia 但已经并列出 `kImpellerOpenGLES`、`kImpellerAutoselect`、`kImpellerVulkan` 三档；OHOS 只有 `kImpellerVulkan` 一档 Impeller，且 GL 侧完全冻结在 Skia/Ganesh。考虑到目标设备是鸿蒙手机/平板，而 Vulkan 驱动质量参差（`VK_OHOS_surface` 不是必备扩展），这个选择是保守但可解释的：**把 Impeller 限定在 Vulkan 上，能保证 GL 侧永远有一条成熟的 Skia 兜底路径**。

至于「为什么要两套（甚至三套）surface 实现」——答案是这是一个 **N×M 兼容矩阵的必然产物**，不是设计冗余：

- N = `Surface` 与 `GPU 后端` 的组合：Skia+GL（`OhosSurfaceGLSkia`）、Impeller+Vulkan（`OHOSSurfaceVulkanImpeller`）、Software（`OHOSSurfaceSoftware`），以及未接线的 Impeller+GL（`OHOSSurfaceGLImpeller`）；
- M = `Context` 与 `Buffer 交换原语` 的组合：EGL（`OhosContextGLSkia`）、VkSwapchain（`OHOSContextVulkanImpeller`）、无（`OHOSContext` 基类）。

`OHOSSurface` 的抽象（[`ohos_surface.h:23-88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h#L23-L88)）只统一了「生命周期 + window 注入 + GPU surface 创建」，把「怎么 present」留给 `GPUSurfaceGLDelegate` / `GPUSurfaceVulkanDelegate` / `GPUSurfaceSoftwareDelegate` 三套上游接口。所以新增一个后端 = 新增一对 `(Surface, Context)`，而不需要改抽象——这是这套设计真正的价值，也是四文件残留能被「编译但不用」而无害的原因。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `OhosSurfaceFactoryImpl::CreateSurface` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51) | cpp | 表面工厂分派，三分支 + default，后端矩阵的唯一入口 |
| 2 | `std::make_unique<OHOSSurfaceSoftware>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:55`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L55) | cpp | `kSoftware` → 软件 surface（真机不可达） |
| 3 | `std::make_unique<OhosSurfaceGLSkia>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L58) | cpp | `kOpenGLES` → Skia/Ganesh surface，**无 enable_impeller 判断** |
| 4 | `std::make_unique<OHOSSurfaceVulkanImpeller>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:62`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L62) | cpp | `kImpellerVulkan` → Impeller surface |
| 5 | `FML_DCHECK(false)` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:64`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L64) | cpp | default 分支；OHOS 上不 abort，等价于静默 return nullptr |
| 6 | `CreateOHOSContext` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L69) | cpp | context 工厂，5 个形参里 task_runners 只被 GL 分支使用 |
| 7 | `switch (rendering_api)` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:76`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L76) | cpp | context 分派的 switch 起点 |
| 8 | `std::make_unique<OHOSContext>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:78`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L78) | cpp | `kSoftware` → 基类实例（不派生），无 EGL |
| 9 | `std::make_unique<OhosContextGLSkia>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:80`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L80) | cpp | `kOpenGLES` → EGL context + resource context |
| 10 | `std::make_unique<OHOSContextVulkanImpeller>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:83`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L83) | cpp | `kImpellerVulkan` → dlopen libvulkan + ContextVK |
| 11 | `ohos_surface_ = surface_factory_->CreateSurface()` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:123`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L123) | cpp | 表面创建点，**此处不判空** |
| 12 | `PostDelayedTask` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:131`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L131) | cpp | 1ms 延迟预载 GPU surface（lambda 内调 PrepareGpuSurface）；空指针在此被捕获 |
| 13 | `FML_CHECK(ohos_surface_ && ohos_surface_->IsValid())` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:134`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L134) | cpp | 唯一的判空防线，OHOS 下失败不中止 |
| 14 | `PlatformViewOHOS::NotifyCreate` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) | cpp | 本文 exit_anchor：window 进入渲染体系的唯一入口 |
| 15 | `SetDisplayWindow` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:178`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L178) | cpp | Raster 线程落地 window，返回值只影响日志 |
| 16 | `PlatformView::NotifyCreated()` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:192`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L192) | cpp | 无条件调用，即使上一步 SetDisplayWindow 失败 |
| 17 | `PlatformViewOHOS::NotifySurfaceWindowChanged` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:244`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L244) | cpp | 尺寸变更路径，同步等待 raster，先 Teardown 再 SetSize |
| 18 | `PlatformViewOHOS::UpdateDisplaySize` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:300`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L300) | cpp | `display_width_/height_` 的唯一写入口，同时刷新 viewport |
| 19 | `PlatformViewOHOS::SetViewportMetrics` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:371`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L371) | cpp | 用 window 尺寸覆盖 ArkTS 传来的 physical size |
| 20 | `PlatformViewOHOS::CreateRenderingSurface` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:496`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L496) | cpp | 把 `GetMainSkiaContext().get()` 传给所有后端（Vulkan 忽略） |
| 21 | `ohos_surface_->CreateGPUSurface` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:505`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L505) | cpp | 每帧渲染用的 Surface 创建点 |
| 22 | `CreateSnapshotSurfaceProducer` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:523`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L523) | cpp | 快照生产者工厂，直接解引用可能为空的 ohos_surface_ |
| 23 | `PlatformViewOHOS::GetImpellerContext` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:563`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L563) | cpp | 转发到 surface（返回 SurfaceContextVK），不是 context 的 ContextVK |
| 24 | `std::static_pointer_cast<impeller::ContextVK>` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:631`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L631) | cpp | 外部纹理需要具体 ContextVK 类型，故 platform_view 要 include context_vk.h |
| 25 | `PlatformViewOHOS::OnSurfaceCreated()` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:1029`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L1029) | cpp | GPU 回收策略：surface 创建时强制回到 kRestore |
| 26 | `PlatformViewOHOS::OnSurfaceDestroyed()` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:1061`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L1061) | cpp | GPU 回收策略：置 kAggressive，真正 teardown 交给 NotifyDestroyed |
| 27 | `flutter/impeller/renderer/backend/vulkan/context_vk.h` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:16`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L16) | cpp | Vulkan 路径必须见到具体 ContextVK 的证据（include） |
| 28 | `ohos_context_gl_impeller.h` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:26`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L26) | cpp | 仅 include 行，无任何使用：GL+Impeller 未接线的直接痕迹 |
| 29 | `ohos_surface_gl_impeller.h` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L30) | cpp | 同上，第二个「仅 include 不使用」的头文件 |
| 30 | `OHOSSurface::PrepareOffscreenWindow` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L37) | cpp | 建 OH_NativeImage + 离屏 window + frame available 监听 |
| 31 | `OHOSSurface::SetDisplayWindow` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp:117`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L117) | cpp | 三路分支：同 handle resize / 尺寸不符重建 / 尺寸一致复用离屏帧 |
| 32 | `OHOSSurface::OnFrameAvailable` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp:169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L169) | cpp | 离屏生产者回调，在 raster 线程 Release+Acquire buffer |
| 33 | `class OHOSNativeWindow` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.h#L21) | cpp | 跨线程安全的 OHNativeWindow 包装，析构不释放 |
| 34 | `OHOSNativeWindow::GetSize` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp:31`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_native_window.cpp#L31) | cpp | 走 GET_BUFFER_GEOMETRY，注意 height/width 输出顺序要交换 |
| 35 | `class OhosSurfaceGLSkia` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.h:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.h#L22) | cpp | Skia/Ganesh 的 GL surface，同时实现 GPUSurfaceGLDelegate |
| 36 | `OhosSurfaceGLSkia::CreateGPUSurface` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:64`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L64) | cpp | 造 GPUSurfaceGLSkia，首次调用时 MakeGLContext 并缓存到 context |
| 37 | `OhosSurfaceGLSkia::SetNativeWindow` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:123`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L123) | cpp | 先销毁旧 EGLSurface 再建新的，必要时恢复 current |
| 38 | `OhosSurfaceGLSkia::GLContextPresent` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:244`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L244) | cpp | PTS（含 -2ms 补偿）+ SwapBuffers，GL 路径的上屏终点 |
| 39 | `OH_NativeWindow_NativeWindowHandleOpt` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp:262`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L262) | cpp | 以 SET_DESIRED_PRESENT_TIMESTAMP 上报 PTS，与 EGL 扩展构成两条腿 |
| 40 | `class OHOSSurfaceVulkanImpeller` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.h:29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.h#L29) | cpp | Vulkan surface，实现 GPUSurfaceVulkanDelegate |
| 41 | `OHOSSurfaceVulkanImpeller::OHOSSurfaceVulkanImpeller` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L22) | cpp | 构造里 ContextVK::Cast + CreateSurfaceContext |
| 42 | `OHOSSurfaceVulkanImpeller::SetNativeWindow` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:101`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L101) | cpp | CreateOHOSSurface → SetWindowSurface，失败即返回 false |
| 43 | `CreateOHOSSurface` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:114`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L114) | cpp | OH_NativeWindow* → VkSurfaceKHR 的调用点 |
| 44 | `OHOSSurfaceVulkanImpeller::SetPresentInfo` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp:178`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_vulkan_impeller.cpp#L178) | cpp | Vulkan present 前的 PTS 写入，缺时间戳直接返回 false |
| 45 | `class OHOSSurfaceSoftware` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_software.h:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.h#L19) | cpp | 软件 surface，仅单测可达 |
| 46 | `OHOSSurfaceSoftware::PresentBackingStore` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp:135`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L135) | cpp | 手工 RequestBuffer + mmap + 画 + FlushBuffer 的完整上屏 |
| 47 | `OH_NativeWindow_NativeWindowRequestBuffer` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L161) | cpp | 软件路径从 BufferQueue 取 buffer 的起点 |
| 48 | `class OHOSSurfaceGLImpeller` | [`engine/src/flutter/shell/platform/ohos/ohos_surface_gl_impeller.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_impeller.h#L20) | cpp | 存在且编译，但零分派引用：OHOS 无 GL+Impeller |
| 49 | `class OHOSContextGLImpeller` | [`engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.h:14`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.h#L14) | cpp | 空壳 context，构造只传 kOpenGLES |
| 50 | `OHOSContextGLImpeller::IsValid` | [`engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.cpp:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.cpp#L17) | cpp | 恒返回 true，不校验任何资源 |
| 51 | `class OhosContextGLSkia` | [`engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.h:31`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.h#L31) | cpp | EGL context + resource context 的持有者 |
| 52 | `OhosContextGLSkia::CreateOnscreenSurface` | [`engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp#L144) | cpp | 造 window surface；fake window 时退化成 pbuffer |
| 53 | `eglCreateWindowSurface` | [`engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp:153`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp#L153) | cpp | OHNativeWindow 进入 EGL 的唯一转换点 |
| 54 | `class OHOSContextVulkanImpeller` | [`engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.h:14`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.h#L14) | cpp | Vulkan context，持有 vulkan_dylib_（继承自基类） |
| 55 | `fml::NativeLibrary::Create("libvulkan.so")` | [`engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L82) | cpp | Vulkan 运行时可用的第一道探测 |
| 56 | `impeller::ContextVK::Create` | [`engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp:60`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L60) | cpp | 真正建 Vulkan context，失败则 IsValid 为 false |
| 57 | `class OhosEnvironmentGL` | [`engine/src/flutter/shell/platform/ohos/ohos_environment_gl.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_environment_gl.h#L18) | cpp | 只有 GL 路径才有的「环境」对象 |
| 58 | `eglInitialize` | [`engine/src/flutter/shell/platform/ohos/ohos_environment_gl.cpp:26`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_environment_gl.cpp#L26) | cpp | GL 环境有效性的判据之一 |
| 59 | `class OHOSContext` | [`engine/src/flutter/shell/platform/ohos/context/ohos_context.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.h#L18) | cpp | 抽象基类：backend 身份 + 两种 context 槽位 |
| 60 | `OHOSContext::RenderingApi` | [`engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp#L25) | cpp | 返回构造期固定的 const 枚举，唯一分派依据 |
| 61 | `OHOSContext::GetMainSkiaContext` | [`engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp:38`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp#L38) | cpp | 只有 GL 路径有值，Vulkan 恒 nullptr |
| 62 | `OHOSContext::GetImpellerContext` | [`engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp#L42) | cpp | 只有 Vulkan 路径有值，存的是 ContextVK |
| 63 | `OhosEGLSurface::SwapBuffers` | [`engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp:232`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L232) | cpp | 按扩展选择 SwapBuffersWithDamageKHR/EXT 或退化为 eglSwapBuffers |
| 64 | `OhosEGLSurface::SetPresentationTime` | [`engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp:222`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L222) | cpp | 走 eglPresentationTimeANDROID 扩展 |
| 65 | `class OHOSDisplay` | [`engine/src/flutter/shell/platform/ohos/ohos_display.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.h#L18) | cpp | 刷新率/宽高/像素密度，全部读 NAPI 静态字段 |
| 66 | `OHOSDisplay::OHOSDisplay` | [`engine/src/flutter/shell/platform/ohos/ohos_display.cpp:12`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.cpp#L12) | cpp | id 硬编码 0，其余四个值来自 PlatformViewOHOSNapi |
| 67 | `displays.push_back` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:449`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L449) | cpp | 构造 OHOSDisplay 并放入 displays，Display 对象进入 Shell 的唯一位置 |
| 68 | `class OHOSSnapshotSurfaceProducer` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.h:14`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.h#L14) | cpp | 快照生产者，纯转发 |
| 69 | `OHOSSnapshotSurfaceProducer::CreateSnapshotSurface` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.cpp:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.cpp#L18) | cpp | 转发到 OHOSSurface::CreateSnapshotSurface（Vulkan/Software 得 nullptr） |
| 70 | `class OHOSUnifiedSurface` | [`engine/src/flutter/shell/platform/ohos/ohos_unified_surface.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_unified_surface.h#L20) | cpp | 不在 BUILD.gn、不可编译、零引用的草案 |
| 71 | `class XComponentAdapter` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116) | cpp | 本文 entry_anchor：id → XComponentBase 的多实例注册表 |
| 72 | `BindXComponentCallback` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:24`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L24) | cpp | 挂 3 个 surface 回调 + 触摸 + 鼠标的私有方法声明 |
| 73 | `OnSurfaceCreated` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:48`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L48) | cpp | XComponentBase 的系统回调声明；ArkUI 交出 window 的第一个接触点（H-ARKTS-TO-SURFACE） |
| 74 | `XComponentBase::BindXComponentCallback` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:325`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L325) | cpp | 填 OnSurfaceCreatedCB/ChangedCB/DestroyedCB + DispatchTouchEvent |
| 75 | `XComponentBase::AttachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494) | cpp | 存 shellholderId，window 已就绪则补发 SurfaceCreated |
| 76 | `XComponentBase::PreDraw` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:513`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L513) | cpp | 预载旁路，走 SurfacePreload 而非 SurfaceCreated |
| 77 | `XComponentBase::DetachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:530`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L530) | cpp | 清 shellholder 并（若有 window）发 SurfaceDestroyed |
| 78 | `XComponentBase::SetNativeXComponent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:552`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L552) | cpp | 注册 OH_NativeXComponent_RegisterCallback + 鼠标 + UIInput |
| 79 | `XComponentBase::OnSurfaceCreated` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:644`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L644) | cpp | 取尺寸、加 window 引用、设 usage/geometry/format、转交 SurfaceCreated |
| 80 | `OH_NativeXComponent_GetXComponentSize` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:656`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L656) | cpp | buffer 尺寸的唯一权威来源（喂给 UpdateDisplaySize） |
| 81 | `OH_NativeWindow_NativeObjectReference` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:664`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L664) | cpp | 加 window 引用，与 OnSurfaceDestroyed 的 Unreference 配对 |
| 82 | `XComponentBase::OnSurfaceChanged` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:704`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L704) | cpp | 重取尺寸 → SurfaceChanged，不动 window_ |
| 83 | `XComponentBase::OnSurfaceDestroyed` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:721`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L721) | cpp | 减引用、清 window_、转交 SurfaceDestroyed |
| 84 | `SetNativeWindowOpt` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:173`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L173) | cpp | SET_USAGE（HW_TEXTURE/HW_RENDER/MEM_DMA）+ GEOMETRY + FORMAT |
| 85 | `XComponentAdapter::Export` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42) | cpp | 从 exports 里 napi_unwrap 出 NativeXComponent 并取 id |
| 86 | `XComponentAdapter::SetNativeXComponent` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:80`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L80) | cpp | 按 id 找 XComponentBase 并注入 NativeXComponent |
| 87 | `napi_module flutterModule` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:256`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256) | cpp | `nm_modname="flutter"`，对应 ArkTS 侧 libraryname:'flutter' |
| 88 | `XComponentAdapter::GetInstance()->Export` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L246) | cpp | NAPI 注册表的最后一步：把 XComponent 通道挂上去 |
| 89 | `nativeXComponentAttachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:105`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L105) | cpp | NAPI 注册项，暴露给 ArkTS 的 attach 函数名（属已发布公共 API，禁改） |
| 90 | `PlatformViewOHOSNapi::SurfaceCreated` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2060`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2060) | cpp | void* window → OHOSNativeWindow 的转换点，随后 UpdateDisplaySize + NotifyCreate |
| 91 | `fml::MakeRefCounted<OHOSNativeWindow>` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2064) | cpp | 把裸指针变成可跨线程的 RefPtr |
| 92 | `PlatformViewOHOSNapi::SurfaceChanged` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2080`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2080) | cpp | 尺寸变更入口，转 NotifySurfaceWindowChanged |
| 93 | `PlatformViewOHOSNapi::SurfaceDestroyed` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2092`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2092) | cpp | OnSurfaceDestroyed + NotifyDestroyed 的组合调用点 |
| 94 | `nativeSetViewportMetrics` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:916`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L916) | cpp | 20 个 int64/double 参数拼成 ViewportMetrics |
| 95 | `GetPlatformView()->SetViewportMetrics` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1148`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1148) | cpp | metrics 交给 PlatformView，display_id 硬编码 0 |
| 96 | `nativeUpdateSize` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1222`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1222) | cpp | 写 display_width/height（屏幕尺寸，非 buffer 尺寸） |
| 97 | `nativeUpdateDensity` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1261) | cpp | 写 display_density_pixels，供 OHOSDisplay 与平台视图坐标换算 |
| 98 | `if (settings.enable_software_rendering)` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:150`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150) | cpp | 写 kSoftware，但随后被 :156 的平级 if/else 覆盖 |
| 99 | `if (settings.enable_impeller)` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156) | cpp | 真正决定后端的分支，与 :150 平级 |
| 100 | `OHOSRenderingAPI::kOpenGLES` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:159`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L159) | cpp | enable_impeller 为假时的 else 分支；默认后端 = kOpenGLES = Skia/Ganesh |
| 101 | `enum class OHOSRenderingAPI` | [`engine/src/flutter/common/settings.h:26`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26) | cpp | 三个后端值，OHOS 独有枚举 |
| 102 | `bool enable_impeller = false;` | [`engine/src/flutter/common/settings.h:236`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L236) | cpp | 非 Android/iOS 平台默认 false（OHOS 落此分支） |
| 103 | `OHOSRenderingAPI ohos_rendering_api` | [`engine/src/flutter/common/settings.h:254`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L254) | cpp | settings 里的默认值 kOpenGLES |
| 104 | `void KillProcess();` | [`engine/src/flutter/fml/logging.h:71`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L71) | cpp | 声明不带 [[noreturn]]，为 OHOS 不中止埋下伏笔 |
| 105 | `#define FML_DCHECK(condition) FML_CHECK(condition)` | [`engine/src/flutter/fml/logging.h:122`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L122) | cpp | debug 下 DCHECK 即 CHECK |
| 106 | `#define FML_DCHECK(condition) FML_EAT_STREAM_PARAMETERS(condition)` | [`engine/src/flutter/fml/logging.h:125`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L125) | cpp | release 下 DCHECK 完全消失，连日志都没有 |
| 107 | `KillProcess` | [`engine/src/flutter/fml/logging.cc:284`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284) | cpp | 进程终止入口 |
| 108 | `HILOG_ERROR` | [`engine/src/flutter/fml/logging.cc:286`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L286) | cpp | FML_OS_OHOS 下替代 abort 的唯一动作 |
| 109 | `class BackendCast` | [`engine/src/flutter/impeller/base/backend_cast.h:11`](../../../flutter_ohos/engine/src/flutter/impeller/base/backend_cast.h#L11) | cpp | ContextVK::Cast 的实现，纯 reinterpret_cast 无校验 |
| 110 | `CreateOHOSSurface` | [`engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc:159`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L159) | cpp | SurfaceContextVK 的实现：OHNativeWindow* → VkSurfaceKHR |
| 111 | `vkCreateSurfaceOHOS` | [`engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc:165`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L165) | cpp | 用 getProcAddr 动态取，取不到就返回空 surface |
| 112 | `VK_OHOS_surface` | [`engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc:133`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc#L133) | cpp | 设备扩展探测：有则加进 required 并置 has_wsi |
| 113 | `XComponent({ id: this.viewId` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:45` | ets | ArkTS 侧 XComponent 声明，libraryname:'flutter' 是连 C++ 的键 |
| 114 | `XComponentType.SURFACE` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:23` | ets | FlutterPage 默认用 SURFACE 型（与 XComponentStruct 的 TEXTURE 型不同） |
| 115 | `this.flutterView?.onSurfaceCreated()` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:51` | ets | onLoad 里取 generation token，用于防 stale destroy |
| 116 | `onSurfaceCreated` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1112` | ets | attach 引擎的 ArkTS 起点，内含 generation token 逻辑 |
| 117 | `xComponentAttachFlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:770` | ets | 跨语言调用：nativeXComponentAttachFlutterEngine |
| 118 | `onAreaChange(newArea` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1154` | ets | viewport metrics 的 ArkTS 入口 |
| 119 | `vp2px` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1157` | ets | vp→px 换算发生在 ArkTS 侧，物理像素在此确定 |
| 120 | `updateViewportMetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1265` | ets | 组装 20 个参数并下发 |
| 121 | `setViewportMetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:394` | ets | 20 参的 ArkTS 包装（与 cpp argc=20 一一对应） |
| 122 | `updateSize` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:95` | ets | 更新屏幕尺寸（喂 display_width/height） |
| 123 | `--enable-impeller` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/loader/FlutterLoader.ets:320` | ets | 仅当 isEnableImpeller 且 productModel != 'emulator' 才推 |
| 124 | `XComponentType.TEXTURE` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/component/XComponentStruct.ets:33` | ets | 另一条 XComponent 声明路径用 TEXTURE 型 |
| 125 | `.onAreaChange(` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:77` | ets | FlutterPage 侧的 XComponent 区域回调，只处理 globalPosition.y 变化（窗口装饰安全区），不喂物理尺寸 |
| 126 | `ohos_context_gl_skia.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:109`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L109) | gn | sources 列表项：GL Skia context 参与编译 |
| 127 | `ohos_context_gl_impeller.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:100`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L100) | gn | sources 列表项：GL Impeller context 也参与编译（但零引用） |
| 128 | `ohos_surface_gl_impeller.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L120) | gn | sources 列表项：GL Impeller surface 也参与编译（但零引用） |

---

## 5. 三语言边界说明

本流程的语言接缝只有两处：**ets ⇄ cpp（NAPI）**，以及 cpp ⇄ 系统 C API（`OH_NativeXComponent` / `OH_NativeWindow`，不算语言边界但同样跨进程语义）。没有 dart 参与。

### 5.1 第一对：`XComponent` 的 `libraryname` ⇄ `napi_module.nm_modname`

| 侧 | 锚点 | 内容 |
|---|---|---|
| ets | `XComponent({ id: this.viewId, type: this.xComponentType, libraryname: 'flutter' })` @ `.../ets/embedding/ohos/FlutterPage.ets:45` | 声明渲染载体，`libraryname` 决定 ArkUI 去加载哪个 .so 并调它的 napi Init |
| ets | `XComponentType.SURFACE` @ `.../ets/embedding/ohos/FlutterPage.ets:23` | 默认类型 SURFACE（另一路径 `XComponentStruct.ets:33` 用 TEXTURE） |
| cpp | `napi_module flutterModule` @ [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:256`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256) | `nm_modname = "flutter"`，与上面的字符串必须逐字相同 |
| cpp | `XComponentAdapter::GetInstance()->Export` @ [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L246) | Init 的最后一步，把 XComponent 通道挂到 exports |
| cpp | `XComponentAdapter::Export` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42) | `napi_unwrap` 出 `OH_NativeXComponent*`，`GetXComponentId` 取回 ets 侧的 `id` |

**边界契约**：`id` 是唯一的跨语言标识，ets 用它做 `XComponent` 的 id，cpp 用它做 `xcomponetMap_` 的 key。`libraryname` 是本流程唯一一个「拼错就完全静默」的字符串——拼错不会报错，只是 NAPI 模块不被加载，`Export` 不执行，于是 `OnSurfaceCreated` 永不触发，表现为「Flutter 页面全黑但没有任何错误日志」。

### 5.2 第二对：`onSurfaceCreated` ⇄ `nativeXComponentAttachFlutterEngine`

| 侧 | 锚点 | 内容 |
|---|---|---|
| ets | `onSurfaceCreated(): number` @ `.../ets/view/FlutterView.ets:1112` | 递增 generation token，`isXComponentAttachedToEngine` 为假时调 attach |
| ets | `xComponentAttachFlutterEngine` @ `.../ets/embedding/engine/FlutterNapi.ets:770` | 两实参：`xcomponentId`（字符串）+ `nativeShellHolderId`（number） |
| cpp | `nativeXComponentAttachFlutterEngine` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2113) | `argc = 2`，args[0] 用 `fml::napi::GetString` 取 id，args[1] 用 `napi_get_value_int64` 取 shell_holder |
| cpp | `XComponentBase::AttachFlutterEngine` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494) | `std::stoll` 把 id 还原成 `OHOSShellHolder*`，置 `is_engine_attached_` |

**边界契约**：`nativeShellHolderId` 是 `OHOSShellHolder*` 指针的十进制字符串/整数形式。cpp 侧 `reinterpret_cast<OHOSShellHolder*>(std::stoll(shellholderId_))`（`adapter.cpp:500-501`）把它转回指针——也就是说**跨语言传了一个裸指针**。这要求 ets 侧必须原样回传、不能做任何数值运算；同时也解释了为什么 `PreDraw` 与 `DetachFlutterEngine` 都要再传一次 id（每个入口都独立还原指针）。

### 5.3 第三对：`onAreaChange` ⇄ `nativeSetViewportMetrics`（以及它为何在 cpp 侧被覆盖）

| 侧 | 锚点 | 内容 |
|---|---|---|
| ets | `onAreaChange(newArea` @ `.../ets/view/FlutterView.ets:1154` | 计算 viewport metrics（padding/inset 来自安全区，物理尺寸来自 `vp2px`） |
| ets | `vp2px` @ `.../ets/view/FlutterView.ets:1157` | 唯一做 vp→px 的地方 |
| ets | `setViewportMetrics` @ `.../ets/embedding/engine/FlutterNapi.ets:394` | 20 个实参的扁平化传递 |
| cpp | `nativeSetViewportMetrics` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:916`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L916) | `argc = 20`，逐个 `napi_get_value_int64/double`，数组参数单独 `napi_get_array_length` |
| cpp | `PlatformViewOHOS::SetViewportMetrics` @ [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:371`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L371) | **用 `display_width_/height_` 覆盖 physical_width/height** |

**边界契约（本流程最重要的语言分工）**：padding / inset / displayFeature 由 ArkTS 决定，**physical size 最终由 C++ 决定**。ets 算出的 `physicalWidth/Height` 会在 [`platform_view_ohos.cpp:381-382`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L381-L382) 被覆盖，所以修改 ets 侧的 `onAreaChange` 对窗口 buffer 尺寸没有影响——想改尺寸必须改 `UpdateDisplaySize` 的调用方（即 `OH_NativeXComponent_GetXComponentSize` 的返回值，本质上是改 XComponent 在 ArkUI 里的布局）。

### 5.4 第四对（负向）：`XComponent.onLoad` ⇄ `OnSurfaceCreated` 不是同一条通路

这两者最容易混。`onLoad`（`FlutterPage.ets:49`）走的是 **NAPI 主动调用**（attach 引擎）；`OnSurfaceCreated`（`adapter.cpp:644`）走的是 **ArkUI 系统回调**。两者都会导致 `PlatformViewOHOSNapi::SurfaceCreated` 被调用一次，靠 `window_` 与 `is_engine_attached_` 两个标志互斥。读代码时若只看其中一条，会得出「surface 创建时机由 ets 决定」或「由系统决定」两种互斥结论——**两者都对，取决于谁先到**。

---

## 6. 与 Android / iOS 实现的差异

### 6.1 渲染载体：`SurfaceView`/`TextureView` vs `XComponent`

| 维度 | Android | OHOS | iOS |
|---|---|---|---|
| 载体组件 | `SurfaceView` / `TextureView`（Java/Kotlin 侧） | `XComponent`（ArkTS 侧，`XComponentType.SURFACE` 或 `.TEXTURE`） | `UIView` 的 backing `CALayer` / `CAMetalLayer` |
| 跨语言机制 | **JNI**（`platform_view_android_jni_impl.cc`） | **NAPI**（`napi_module` + `napi_unwrap`） | 纯 Objective-C++（同进程，无跨语言边界） |
| 句柄获取 API | `ANativeWindow_fromSurface(env, jsurface)`（[`platform_view_android_jni_impl.cc:263`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L263)） | `OH_NativeXComponent` 系统回调直接给 `void* window`，再 `static_cast<OHNativeWindow*>`（[`platform_view_ohos_napi.cpp:2065`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2065)） | `CAMetalLayer*`（[`ios_surface.mm:31`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/ios_surface.mm#L31)） |
| 引用管理 | `AndroidNativeWindow` 析构调 `ANativeWindow_release` | `OH_NativeWindow_NativeObjectReference`（`adapter.cpp:664`）/ `ObjectUnreference`（`:728`）成对，**包装类析构不释放** | ARC |
| 尺寸来源 | `SurfaceChanged` 传 `jint width, jint height` | `OH_NativeXComponent_GetXComponentSize(component, window, &w, &h)`（`adapter.cpp:656`） | layer 的 `bounds`/`drawableSize` |

最关键的一条差异：**Android 的 window 是「从 Java Surface 转出来的」，OHOS 的 window 是「系统直接塞进来的」**。Android 需要 `ANativeWindow_fromSurface` 做一次 Java→Native 句柄转换（并在 `ScopedJavaLocalFrame` 里防止 JNI 局部引用泄漏，[`platform_view_android_jni_impl.cc:258-261`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L258-L261)）；OHOS 的 `OnSurfaceCreated` 回调签名就是 `(OH_NativeXComponent*, void* window)`，不需要转换，但**必须自己做引用计数**，因为所有权仍在 ArkUI。

### 6.2 缓冲与上屏：`ANativeWindow` + BufferQueue vs `OH_NativeWindow` + BufferQueue

两者都是「BufferQueue 生产者」模型，但配置面不同：

| 维度 | Android | OHOS |
|---|---|---|
| 缓冲配置 | 通过 `ANativeWindow_setBuffersGeometry` 等 | 通过 `OH_NativeWindow_NativeWindowHandleOpt(window, SET_USAGE/SET_BUFFER_GEOMETRY/SET_FORMAT, ...)`（[`ohos_xcomponent_adapter.cpp:173-210`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L173-L210)） |
| usage 语义 | `ANativeWindow_setUsage`（`AHARDWAREBUFFER_USAGE_*`） | `NATIVEBUFFER_USAGE_HW_TEXTURE \| HW_RENDER \| MEM_DMA`（`adapter.cpp:180-181`）——**DMA 是 OHOS 特有的要求**，图形 buffer 必须可 DMA |
| 像素格式 | `WINDOW_FORMAT_RGBA_8888` 等 | `kPixelFmtRgba8888 = 12`（[`types.h:10`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/types.h#L10)），整条链只支持这一种 |
| GL 缓冲交换 | `eglSwapBuffers` / `eglSwapBuffersWithDamageKHR` | 同左（[`ohos_egl_surface.cpp:124-135`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L124-L135)），但 `partial_redraw_supported_` 硬置 false（`:84`）→ 实际退化为 `eglSwapBuffers` |
| 呈现时间戳 | `eglPresentationTimeANDROID` | **两条腿**：`eglPresentationTimeANDROID`（[`ohos_egl_surface.cpp:222`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_egl_surface.cpp#L222)）+ `SET_DESIRED_PRESENT_TIMESTAMP`（[`ohos_surface_gl_skia.cpp:262`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L262)） |
| Vulkan WSI | `VK_KHR_android_surface` + `vkCreateAndroidSurfaceKHR` | `VK_OHOS_surface` + `vkCreateSurfaceOHOS`（[`surface_context_vk.cc:165`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L165)） |
| Vulkan 库 | 链接期可见 | 运行时 `dlopen("libvulkan.so")`（[`ohos_context_vulkan_impeller.cpp:82`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L82)） |

`MEM_DMA` 这一条是实质性的架构差异：Android 的 GraphicBuffer 可以走 ION/DMA-BUF，也可以走普通内存；OHOS 强制要求 DMA 可映射，这也是为什么软件路径要 `mmap(bufferHandle->fd)`（[`ohos_surface_software.cpp:190`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L190)）而不是拿 `virAddr` 直接用——`BufferHandle` 里虽然有 `virAddr` 字段（`:187` 的日志打了它），但代码仍然自己 `mmap`。

### 6.3 后端矩阵：OHOS 是三者中最窄的

| 维度 | Android | OHOS | iOS |
|---|---|---|---|
| 后端枚举数 | 5（含 `kImpellerAutoselect` 动态选择） | **3（实际 2 条活路径）** | 2（`kSoftware`/`kMetal`）+ 独立的后端轴 `kSkia`/`kImpeller` |
| Skia/GL 是否可用 | 是（`kSkiaOpenGLES`） | **是，且是 GL 的唯一实现** | **否**，`logFatal:@"Impeller opt-out unavailable."`（[`ios_surface.mm:27`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/ios_surface.mm#L27)） |
| GL + Impeller 是否可用 | 是（`kImpellerOpenGLES` → `AndroidSurfaceGLImpeller`，[`platform_view_android.cc:94-96`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android.cc#L94-L96)） | **否**（`OHOSSurfaceGLImpeller` 未接线） | 不适用（无 GL 后端） |
| 动态后端选择 | 有（`AndroidContextDynamicImpeller` / `IsDynamicSelection()`，[`platform_view_android.cc:81-85`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android.cc#L81-L85)） | **无** | 无（Impeller 唯一） |
| 软件渲染 | 可达（`kSoftware`，受 `!SLIMPELLER` 保护） | **不可达**（[`ohos_main.cpp:150-160`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150-L160) 被覆盖） | 仅模拟器/无 Metal 环境（[`rendering_api_selection.mm:34-55`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/rendering_api_selection.mm#L34-L55)） |
| 快照能力 | Skia/Impeller 各有实现 | **仅 GL/Skia 有**（[`ohos_surface_gl_skia.cpp:327`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L327)） | Impeller Metal |
| Surface 类数 | 5（Software / GLSkia / GLImpeller / VKImpeller / DynamicImpeller） | 4 编译 + 1 草案（Software / GLSkia / VulkanImpeller / GLImpeller + UnifiedSurface） | 3（MetalImpeller / Noop / Software 已废） |

这张表解释了为什么「OHOS 抄 Android 但少了 GL Impeller」不是遗漏而是**主动裁剪**：Android 的 `kImpellerOpenGLES` 是为「设备有 GL 但 Vulkan 驱动差」准备的中间档；OHOS 把这一档整个去掉，意味着「Vulkan 不可用就永远走 Skia」。考虑到 `VK_OHOS_surface` 不是必备扩展（[`capabilities_vk.cc:133`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/capabilities_vk.cc#L133) 的「有才加」写法），这个裁剪让绝大多数设备落在 Skia 上——这解释了为什么 OHOS 保持 Skia/Ganesh 而不是像 iOS 那样硬切 Impeller。

### 6.4 与 Android 的另一处结构差异：`NotifyCreate` 的阻塞性

Android 的 `SurfaceCreated`（[`platform_view_android_jni_impl.cc:254-265`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L254-L265)）在 JNI 调用栈上直接 `NotifyCreated(std::move(window))`，同步完成；OHOS 的 `NotifyCreate`（[`platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147)）把 `SetDisplayWindow` 投递到 raster 线程后立刻返回，只有 `NotifySurfaceWindowChanged` 才同步等待。结果就是 OHOS 的 surface 就绪时刻比「`NotifyCreate` 返回」晚 1 个 raster 任务，这也是 `window_is_preload_` / `NeedNewFrame()` / `FireFirstFrameCallback` 这套复杂分支存在的原因（`:190-199`）。

---

## 7. 与其他流程的衔接

### 7.1 FLOW-04 → 本文：`H-INIT-TO-RENDER`（in）

**接点**：`settings.ohos_rendering_api` 在 [`ohos_main.cpp:150-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150-L169) 定值，`CreateOHOSContext`（[`platform_view_ohos.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L69)）读 `delegate.OnPlatformViewGetSettings().ohos_rendering_api` 建 context。

**本流程对 FLOW-04 结论的确认与加强**：

- 确认 `kSoftware` 在真机不可达。本流程据此把后端矩阵压成 2 条活路径，并在 §3.6 说明 `OHOSSurfaceSoftware` 只靠单测可达（`SurfaceFactoryCreatesSoftwareSurface`，[`platform_view_ohos_unittests.cpp:828-838`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L828-L838) 直接 `make_shared<OHOSContext>(kSoftware)` 绕过 ohos_main）。
- **加强一点 FLOW-04 没覆盖的**：`ohos_rendering_api` 与 `enable_impeller` 的一致性由 [`ohos_main.cpp:161-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L161-L169) 的 switch 回写保证，但那个 switch **没有 default 分支**。若 `ohos_rendering_api` 出现第 4 个值（枚举扩展但忘了改 switch），`enable_impeller` 会保留命令行原值，导致「kOpenGLES + enable_impeller=true」这种矛盾组合传到下游。当前因为枚举只有 3 值而不可达，但这是一处没有编译期保护的地方。
- 另一个补充：ArkTS 侧的 `--enable-impeller`（`FlutterLoader.ets:320`）与 `--enable-software-rendering` 是**不同优先级**的——前者是 settings 的输入，后者即使传给 `ohos_main` 也会被覆盖。FLOW-04 已记录前者，本文补充后者在 ets 侧没有任何调用点（`grep "enable-software-rendering"` 在 FlutterLoader.ets 零命中）。

### 7.2 FLOW-05 → 本文：`H-ARKTS-TO-SURFACE`（in）

**接点**：`FlutterPage.ets:45` 声明 `XComponent(libraryname:'flutter')`，`onLoad` 里 `FlutterView.onSurfaceCreated`（`FlutterView.ets:1112`）调 `xComponentAttachFlutterEngine`（`FlutterNapi.ets:770`）；cpp 侧 `XComponentBase::OnSurfaceCreated`（[`ohos_xcomponent_adapter.cpp:644`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L644)）拿到 `void* window` 并转成 `OHOSNativeWindow`。

**本文对 FLOW-05 的补充**：

- `onSurfaceCreated` 返回的 `surfaceLifecycleToken` 是一个**代际号**（`FlutterView.ets:1116` 的 `++this.surfaceLifecycleToken`），`onSurfaceDestroyed` 用它丢弃 stale destroy（`:1131-1133`）。这个机制的存在说明 ArkUI 的 `onDestroy` 可能晚于替换组件的 `onLoad` 到达（注释 `:1113-1115` 明说「fast ArkUI route changes」）。FLOW-05 讲 ArkTS 生命周期时若不提这个 token，会误以为 destroy 一定后到。
- `FlutterPage.ets:23` 默认 `XComponentType.SURFACE`，但 `XComponentStruct.ets:33/45` 用 `XComponentType.TEXTURE`。两条路径在 cpp 侧看不出区别（都走 `OnSurfaceCreatedCB` 拿 window），但 TEXTURE 型的 window 语义是否等价于 SURFACE 型（能否 `eglCreateWindowSurface`）本树无法验证，见 §8 第 8 条。

### 7.3 FLOW-05 ← 本文：`H-SURFACE-TO-PLATFORMVIEW`（out，反向）

**接点**：`PlatformViewOHOS::NotifyCreate`（[`platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147)）是 window 进入渲染体系的唯一入口。对 FLOW-05 的意义是：`FlutterView.onSurfaceCreated` 的「attach 成功」**不等于**「surface 已就绪」——attach 只是把 shellholderId 登记进去，真正的 `SetDisplayWindow` 要等 raster 线程跑完 `NotifyCreate` 投递的 lambda。若 FLOW-05 需要在 attach 之后立刻做尺寸/首帧相关操作，必须考虑这个异步间隙。

### 7.4 本文 → FLOW-09：`H-RENDER-TO-TEXTURE`（out）

**接点**：`PlatformViewOHOS::CreateExternalTexture`（[`platform_view_ohos.cpp:615`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L615)）按 `RenderingApi()` 二选一：`kOpenGLES` → `OHOSExternalTextureGL`（[`ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25)），`kImpellerVulkan` → `OHOSExternalTextureVulkan`（`ohos_external_texture_vulkan.h`），后者需要 `std::static_pointer_cast<impeller::ContextVK>`（[`platform_view_ohos.cpp:631`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L631)）。

**本文交给 FLOW-09 的三条约束**：

1. **外部纹理与屏幕 surface 共享同一个 `OHOSContext`**。所以 Vulkan 路径下 `GetImpellerContext()` 必须非空，否则 `static_pointer_cast` 会拿到空指针然后被 `OHOSExternalTextureVulkan` 构造解引用。`CreateOHOSContext` 的 `kImpellerVulkan` 分支在 `ContextVK::Create` 失败时会返回一个 `IsValid() == false` 的 context，此时 [`platform_view_ohos.cpp:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L120) 的 `FML_CHECK` 不会中止（OHOS 特性），于是后续注册外部纹理会踩空。
2. **`NotifyCreate` 里的 `RegisterTexture` 早于 `PlatformView::NotifyCreated()`**（[`platform_view_ohos.cpp:164-171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L164-L171)，注释 `:165-167`）：外部纹理的 `onGrContextCreate` 在 `NotifyCreated` 里回调，所以纹理对象必须先注册。FLOW-09 若新增纹理类型，必须遵守这个顺序。
3. **快照能力只在 GL/Skia 路径存在**（[`ohos_surface_gl_skia.cpp:327`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L327) vs 基类 [`ohos_surface.cpp:23-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23-L25) 的 `return nullptr`）。若 FLOW-09 的截图/纹理功能依赖 `SnapshotSurfaceProducer`，Vulkan 下会拿到 nullptr。

### 7.5 本文 → FLOW-07（无专属 anchor，仅边界说明）

帧调度不在本文范围，但有两处**必须由 FLOW-07 接手**的语义：

- `PlatformView::ScheduleFrame()` 在 `NotifyCreate` 的 preload 分支被调用（[`platform_view_ohos.cpp:194`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L194)，条件是 `window_is_preload_ && surface->NeedNewFrame()`）；`need_schedule_frame_` 由 `SetDisplayWindow` 在离屏帧 attach 失败时置 true（[`ohos_surface.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L161)）。这是一次「因为 buffer 没送上屏而补一帧」的调度，与 vsync 无关。
- `SET_DESIRED_PRESENT_TIMESTAMP` 的 -2ms 补偿（[`ohos_surface_gl_skia.cpp:261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L261)）本质是在与 vsync 时间戳对齐，具体补偿量是否与 `VsyncWaiterOHOS` 的 period 有关，需 FLOW-07 判断。

---

## 8. open_questions

1. **GL+Impeller 四文件的去留**：`ohos_surface_gl_impeller.*` 与 `ohos_context_gl_impeller.*` 在 [`BUILD.gn:100/:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L100) 参与编译，头文件被 [`platform_view_ohos.cpp:26/:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L26) include，但全树非单测代码零实例化；git 证据（`cc1235737f0`，2024-06-06）显示这条分支是被**显式摘除**而非从未存在。它们算「计划恢复的预留」还是「待清理的死代码」？`OHOSContextGLImpeller` 是空壳（`IsValid()` 恒 true、不建 impeller context），保留它的成本是一个持续的误导源。

2. **`OHOSContextGLImpeller` 的类型安全陷阱**：它的 `RenderingApi()` 返回 `kOpenGLES`（[`ohos_context_gl_impeller.cpp:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_impeller.cpp#L13)）。若有人把它接回 `CreateOHOSContext`，工厂会造 `OhosSurfaceGLSkia`，而 `OhosSurfaceGLSkia::GLContextPtr()` 用 `reinterpret_cast<OhosContextGLSkia*>`（[`ohos_surface_gl_skia.cpp:323-325`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L323-L325)）——没有 `dynamic_cast`、没有 type tag、没有断言。同理 `impeller::BackendCast::Cast` 也是纯 `reinterpret_cast`（[`backend_cast.h:13`](../../../flutter_ohos/engine/src/flutter/impeller/base/backend_cast.h#L13)）。谁来守住「`kOpenGLES` 的 context 必须是 `OhosContextGLSkia`」与「`kImpellerVulkan` 的 context 必须是 `ContextVK`」这两条不变量？当前只有约定。

3. **`ohos_unified_surface` 的意图**：`ohos_unified_surface.h`（68 行）声明了 `OHOSUnifiedSurface`，但不在 `BUILD.gn`（grep "unified" 零命中）、方法体大量为空、`CreateSnapshotSurface()` 缺返回类型导致不可编译、全树零引用。它是想统一 GL/VK 的 surface 抽象，还是想做多引擎共享同一 `OH_NativeWindow`？没有注释、没有 commit 说明，无法从代码反推。

4. **`CreateSurface` 返回 nullptr 后的实际行为**：[`platform_view_ohos.cpp:123`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L123) 不判空，唯一防线是 `:134` 的 `FML_CHECK`，而它在 OHOS 下只 `HILOG_ERROR` 就继续（[`logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)）；更严重的是 `:131-133` 已经把可能为空的 `surface` 捕获进 1ms 延迟任务，`surface->PrepareGpuSurface()` 会解引用空指针。所以真实故障形态是「raster 线程 1ms 后 SIGSEGV」，不是断言失败。这是已知取舍还是遗漏？

5. **`SetDisplayWindow` 失败被吞掉**：[`platform_view_ohos.cpp:178`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L178) 的返回值只进日志（`:181-187`），`:190` 无条件 `PlatformView::NotifyCreated()`。Vulkan 下若 `vkCreateSurfaceOHOS` 因缺 `VK_OHOS_surface` 返回空（[`surface_context_vk.cc:168-171`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L168-L171)），引擎仍会开始出帧到无效 surface。是否会出现「黑屏但无错误帧、无崩溃」的静默失败？

6. **Vulkan/Software 无快照能力**：`OHOSSurface::CreateSnapshotSurface` 基类 `return nullptr`（[`ohos_surface.cpp:23-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23-L25)），只有 `OhosSurfaceGLSkia` 覆写（`:327`）。而 `CreateSnapshotSurfaceProducer`（[`platform_view_ohos.cpp:523`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L523)）无条件构造，Shell 在 [`shell.cc:831`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L831) 无条件注入。Impeller Vulkan 下 snapshot/deferred image 是「未实现」还是「本就不需要」？

7. **`CreateSnapshotSurfaceProducer` 的空引用**：[`platform_view_ohos.cpp:525`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L525) 直接 `*(ohos_surface_.get())`。当 `CreateOHOSContext` 走 default 返回 nullptr 时，`:119` 的 `if (ohos_context_)` 整块跳过，`ohos_surface_` 为 nullptr，随后 Shell 无条件调用本函数 → 空引用。当前 `ohos_rendering_api` 只有 3 个取值（[`settings.h:26-30`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26-L30)）所以不可达，但契约上没有断言保护，且 [`ohos_main.cpp:161-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L161-L169) 的 switch 也没有 default 兜底。

8. **两种 XComponent 类型的 window 语义是否等价**：`FlutterPage.ets:23` 默认 `XComponentType.SURFACE`，`XComponentStruct.ets:33/45` 用 `XComponentType.TEXTURE`，`BuildXComponentStruct`（`XComponentStruct.ets:63`）在本树无调用方。cpp 侧两条路都走 `OnSurfaceCreatedCB` → `void* window`，但 TEXTURE 型交给引擎的句柄能否直接 `eglCreateWindowSurface`（[`ohos_context_gl_skia.cpp:153`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_gl_skia.cpp#L153)）或 `vkCreateSurfaceOHOS`（[`surface_context_vk.cc:176`](../../../flutter_ohos/engine/src/flutter/impeller/renderer/backend/vulkan/surface_context_vk.cc#L176)）？本树只有 SURFACE 型的实际使用痕迹。

9. **emulator 的两处假定是否配套**：`FlutterLoader.ets:319` 用 `deviceInfo.productModel != "emulator"` 硬排除模拟器（永远 Skia/GL），而 [`ohos_surface_gl_skia.cpp:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L23) 又为模拟器准备 `kEmulatorRendererPrefix = "Mali-G78"` 的 GL 版本串 workaround（`:295-320`，先建新 context 强制刷新 GL version 再切回）。若真机 GPU 恰好是 Mali-G78，会不会被误判进 workaround 分支？反之模拟器的 `productModel` 是否一定等于字符串 `"emulator"`？

10. **`OHOSSurfaceSoftware` 的 `bytesPerPixel = 1`**：[`ohos_surface_software.cpp:208`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software.cpp#L208) 把 `SkColorTypeBytesPerPixel(color_type)` 注释掉并硬写 1，导致 `SkCanvas::MakeRasterDirect(info, virAddr, bufferHandle->stride * 1)` 的 rowBytes 可能算错（RGBA8888 应乘 4）。多个单测因「no mappable fd source for the stub BufferHandle」被 `GTEST_SKIP`（[`ohos_surface_software_unittests.cpp:220`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_software_unittests.cpp#L220)、`:234`），所以这条路径**从未被真正验证过**。虽然软件渲染在真机不可达，但这个错误会误导任何以该文件为参考实现的人。

11. **`CreateOHOSContext` 的 `default` 分支无日志**：[`platform_view_ohos.cpp:85-87`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L85-L87) 是 `FML_DCHECK(false); return nullptr;`，release 下 `FML_DCHECK` 完全消失（[`logging.h:125`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L125)），于是「后端值越界」会以「返回 nullptr 且零日志」的形式出现，最终表现为 §8 第 7 条的空引用。是否值得加一条 `FML_LOG(ERROR)`？

12. **`SetNativeWindowOpt` 的 `SET_USAGE` 是否对所有后端都必要**：它在 `OnSurfaceCreated` 里无条件执行（`adapter.cpp:680`），设置 `HW_TEXTURE | HW_RENDER | MEM_DMA`。Vulkan 路径下 `HW_RENDER` 与 `HW_TEXTURE` 的组合是否仍是正确 usage？`MEM_DMA` 对 `vkCreateSurfaceOHOS` 拿到的 swapchain buffer 是否强制要求？本树没有 Vulkan 侧的 usage 校验代码，也没有任何注释说明。
