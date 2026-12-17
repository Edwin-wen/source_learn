---
doc_id: FLOW-06
title: ArkUI 渲染与上屏
owner: flow-render
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "AceAbility::OnStart → AceContainer / AceViewOhos 的创建与初始化（adapter/ohos/entrance）"
  - "PipelineContext（旧管线 frameworks/core/pipeline 与 NG 管线 frameworks/core/pipeline_ng）的承载物与 SetupRootElement 建树"
  - "ArkTS 声明式 UI 进入 C++：declarative_frontend / arkts_frontend 的位置、JS 组件绑定到 FrameNode、与 NAPI 的边界"
  - "脏区标记与帧刷新：MarkDirtyNode/MarkNeedRender、AddDirtyLayoutNode/AddDirtyRenderNode、FlushPipelineWithoutAnimation/FlushPipelineImmediately、FlushVsync、vsync 的来源与回传"
  - "RenderService：render_service main、RSRenderService::Init/Run、RSRenderThread::Start（客户端渲染线程）/RSMainThread/RSUniRenderThread 的线程与进程模型"
  - "Surface 生产者/消费者、RSSurfaceNode 经 IPC 的创建、窗口启动（WindowScene::CreateWindow/GoForeground）与上屏合成链路"
scope_out:
  - "逐个 ArkUI 组件/布局/绘制算法的讲解（只沿 UI 描述→节点树→RS 主线）"
  - "Skia/Vulkan/Impeller 等 GPU 后端与 2D 图形库内部"
  - "ace_engine_lite（Lite 版 ArkUI）"
  - "显示驱动/HDI composer 与 HDF display 内部实现（仅到 CommitLayers 边界）"
entry_anchor: "OnStart @ foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp:212"
exit_anchor: "Start @ foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp:245"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-ABILITY-TO-RENDER"
    from: "OnStart @ foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp:163"
    to: "OnStart @ foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp:212"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-ABILITY-TO-RUNTIME"
    from: "CreateJSContext @ foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp:509"
    to: "LoadNativeModule @ foundation/arkui/napi/module_manager/native_module_manager.cpp:1423"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-RENDER-TO-SURFACE"
    from: "Start @ foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp:245"
    to: "CreateSurfaceAsProducer @ foundation/graphic/graphic_surface/surface/src/producer_surface.cpp:67"
unverifiable:
  - "本机无 out/、无 SDK，productdefine/common 已 checkout（2026-12-18）但其中未见 useNewPipe/UniRender 等开关覆盖，不能编译也不能运行；所有运行期分支（useNewPipe、UniRender 开关、RS 单/多进程、SceneBoard 开关、MultiInstance）只能由源码内嵌默认值/文件读取逻辑推断，无法确认目标产品取值"
  - "标准系统默认加载 libace_compatible.z.so：AceForwardCompatibility::GetAceLibName 在 persist.arkui.libace.og 默认 true 时选旧管线库；但该默认值能否被产品参数覆盖、以及该库是否定义 NG_BUILD 由编译配置决定，本机无 out/ 无法核对；文档同时给出旧/NG 两套 PipelineContext 的锚点"
  - "图形后端（GL/VK/Raster）选择依赖 RS_ENABLE_VK/RS_ENABLE_GL 与运行期属性 RSSystemProperties::GetGpuApiType；UniRender 编译开关 graphic_2d_feature_rs_enable_uni_render 默认 false，产品是否开启未查"
  - "vsync 硬件源头：本树只读到 VSyncGenerator::ThreadLoop/ListenerVsyncEventCB 与其由 VSyncManager 创建；硬件/HDI 提供 vsync 的具体调用（HdiOutput::SetPendingMode 之外）未展开"
  - "上屏最后一跳：CommitLayers 之后到 HDI composer/显示器的执行体（HDF composer_host、display DDK）未读，超出本流程边界"
  - "ArkUI-X/ArkTS 1.2（arkoala、arkts_frontend）目录存在（frameworks/bridge/arkts_frontend/koala_projects/arkoala-arkts），但标准 OpenHarmony 产品是否启用 ARK_TS 前端未确认"
open_questions:
  - "persist.arkui.libace.og 默认 true 指向 libace_compatible.z.so（含旧管线与 NG 管线代码）；产品是否会把它置 false 以改用 libace.z.so（NG_BUILD 单管线）？缺产品参数默认值文件无法确认"
  - "AceNewPipeJudgement::QueryAceNewPipeEnabledStage/FA 读取 /etc/acenewpipe.config，配合 apiTargetVersion>9 判定 useNewPipe；目标产品是否有该配置文件、内容为何，未验证"
  - "graphic_2d_feature_rs_enable_uni_render 在 graphic_config.gni 默认 false（此时 RS 走分片渲染，客户端有 RSRenderThread，服务端 CommitLayers 走 RSComposerAdapter）；手机等产品是否覆盖为 true（走 RSMainThread+RSUniRenderThread，客户端不启动 RSRenderThread）未确认"
  - "RS 单进程/多进程：RSRenderProcessManager::Create 依 RenderModeConfig 的 isMultiProcessModeEnabled_（默认 false）选择 RSSingleRenderProcessManager / RSMultiRenderProcessManager；该 XML 配置的路径与内容未读"
  - "SceneBoard（/etc/sceneboard.config）开启时 Surface 节点由 WMS 服务侧 Session::CreateSurfaceNode 创建并经 IPC 传给应用；关闭时由应用进程 WindowSessionImpl/WindowImpl 本地创建。具体产品取值未确认"
  - "旧管线（PipelineContext::FlushRender）中实际绘制命令与 RSUIDirector 的调用细节未逐行展开，只给出锚点与主干"
  - "ServiceAbility/正常应用渲染进程的实际线程名与优先级、以及 GPU 线程在标准 Rosen 后端的 gpuRunner_=uiRunner_ 行为只按 ThreadModelImpl 源码推断，未实机观测"
---

# FLOW-06 ArkUI 渲染与上屏

> 阅读对象：想知道「一段 ArkTS 页面描述是怎样变成屏幕像素」的人。
> 本文只沿 **UI 描述 → 节点树 → 脏区/帧调度 → RS 渲染 → Surface 上屏** 一条主线，跳过组件布局/绘制细节与 GPU 后端。
> 本文所有源码位置都是相对本文件的链接；行号已按 `plan/verify_anchors.py` 的机械规则复核。
> 先说一个贯穿全文的事实：本树里**同时存在两代 ArkUI 管线**——旧管线在 `frameworks/core/pipeline`，NG 管线在 `frameworks/core/pipeline_ng`，由运行期 `useNewPipe` 选择；`ace_engine` 的 `adapter/ohos/build/config_ng.gni` 勾选 `NG_BUILD` 时只编 NG 管线。所以文中出现同名 `PipelineContext` 时，一定看路径前缀。

---

## 1. 一句话总览

**应用进程里，`Ability::OnStart` → `AceAbility::OnStart` 建容器（`AceContainer`）与视图（`AceViewOhos`），由 `GetFrontendTypeFromManifest` 判出前端类型，再用 `DeclarativeFrontendNG` 的 JSI 引擎加载 ArkTS 页面 `.abc`；页面代码通过 `napi`/JSI 绑定（如 `JSColumn::Create` → `ColumnModelNG::Create`）创建 `FrameNode` 并挂到 `PipelineContext` 的根节点树上，每个 `FrameNode` 的 `RenderContext`（`RosenRenderContext`）持有一个 `RSNode`（根是 `RSRootNode`）；属性变化打脏 `AddDirtyLayoutNode`/`AddDirtyRenderNode` 并 `RequestFrame` → `RosenWindow::RequestFrame` 向 Window 要 vsync，vsync 回调在 UI 线程触发 `PipelineBase::OnVsyncEvent` → `PipelineContext::FlushVsync`（布局、动画、`FlushMessages`），把 RS 命令经 `RSUIDirector::SendMessages` 刷给 RenderService；分片渲染下，应用侧 `RSRenderThread` 把 `RSNode` 树渲染进 `Surface`（`RSSurfaceOhos*::FlushFrame`），RS 服务进程通过 `IConsumerSurface` 消费这些 buffer 并合成上屏；若开启 UniRender，则客户端不启动渲染线程，命令在 RS 服务进程的 `RSMainThread` + `RSUniRenderThread` 中执行并直接合成。**

---

## 2. 时序图（mermaid，真实符号名，标语言/进程）

下面按「应用进程（ArkTS/C++）→ 系统进程（RS/WMS）」画出首帧与一次刷新的主干。**节点名用真实符号/文件名**；`(ets)`/`(cpp)` 标语言来源。

```mermaid
sequenceDiagram
    autonumber
    participant A as "AbilityRuntime (cpp, app 进程)"
    participant UI as "AceAbility / AceContainer (cpp)"
    participant PF as "Frontend (ArkTS, UI 线程)"
    participant P as "PipelineContext (cpp, UI 线程)"
    participant W as "RosenWindow / Window (cpp)"
    participant RS as "RenderService 进程 (cpp)"
    participant WS as "WindowScene / WMS (cpp)"

    Note over A,WS: 阶段 A：窗口与 UI 管线创建
    A->>A: Ability::OnStart → InitFAWindow → AbilityWindow::InitWindow → WindowScene::Init
    WS->>WS: WindowScene::Init → StaticCall::CreateWindow → Window::Create
    Note over WS: CreateWindowWithSession 时 scene-board 下由 Session::CreateSurfaceNode 建 RSSurfaceNode
    A->>UI: AceAbility::OnStart (ace_ability.cpp:212)
    UI->>UI: QueryAceNewPipeEnabledFA + GetFrontendTypeFromManifest
    UI->>UI: AceContainer::CreateContainer（InitializeTask 建 platform 线程）
    UI->>UI: AceViewOhos::CreateView → ThreadModelImpl::CreateThreadModel（UI 线程；标准 Rosen 后端不建独立 GPU 线程）
    UI->>W: AceContainer::SetViewNew → new NG::RosenWindow + RosenWindow::Init（RSUIDirector::Create / GetSurfaceNode）
    UI->>UI: AceContainer::AttachView → InitializeFrontend（DeclarativeFrontendNG + JsiDeclarativeEngine）
    UI->>P: new NG::PipelineContext（window / taskExecutor / assetManager / frontend）
    P->>P: SetupRootElement（UI 线程任务）：FrameNode(ROOT_ETS_TAG) → Window::SetRootFrameNode → RSUIDirector::SetRSRootNode
    UI->>PF: AceContainer::RunPage → DeclarativeFrontendNG::RunPage（JS/UI 线程）

    Note over PF,RS: 阶段 B：ArkTS 页面代码 → 节点树
    PF->>PF: JsiDeclarativeEngine::LoadJs 执行页面 abc
    PF->>PF: JS 组件构造（JSColumn::Create → ColumnModelNG::Create）→ FrameNode::GetOrCreateFrameNode
    PF->>P: 属性变化 → FrameNode::MarkDirtyNode → AddDirtyLayoutNode / AddDirtyRenderNode → RequestFrame
    Note over P: 新 FrameNode 的 RosenRenderContext::InitContext 创建 RSNode（RSCanvasNode/RSRootNode/RSSurfaceNode）

    Note over W,RS: 阶段 C：vsync 与 Flush
    W->>WS: RosenWindow::RequestFrame → rsWindow_->RequestVsync(vsyncCallback_)
    WS-->>W: WindowImpl::RequestVsync / WindowSessionImpl::RequestVsync → VsyncStation::RequestVsync → VSyncReceiver
    WS-->>W: vsync 回调 → VsyncCallback::onCallback（投递到 UI 线程）
    W->>P: Window::OnVsync → PipelineBase::OnVsyncEvent → NG PipelineContext::FlushVsync
    P->>P: FlushBuild / FlushAnimation / taskScheduler_->FlushTask（Measure/Layout）
    P->>P: FlushMessages → RosenWindow::FlushTasks → RSUIDirector::SendMessages → 事务刷出

    Note over P,RS: 阶段 D：渲染与合成
    P-->>RS: 分片渲染：RSRenderThreadClient::CommitTransaction → RSRenderThread::RecvTransactionData（应用内 RSRenderThread）
    P-->>RS: UniRender：RSTransactionProxy::FlushImplicitTransaction → RSRenderPipelineClient::CommitTransaction（IPC）
    RS->>RS: RSRenderThread::OnVsync → mainFunc_（ProcessCommands → Animate → Render → SendCommands）或 RSMainThread::Render → RSDrawFrame::PostAndWait → RSUniRenderThread::Render
    RS->>RS: RSSurfaceOhos*::FlushFrame → ProducerSurface::FlushBuffer；RSRenderServiceListener::OnBufferAvailable
    RS->>RS: RSMainThread::UniRender → RSUniRenderProcessor::PostProcess → RSUniRenderComposerAdapter::CommitLayers
    RS-->>WS: composer 提交（HDI composer；显示驱动不在本文范围）
```

---

## 3. 分阶段正文

### 3.1 阶段 A：AceAbility::OnStart 做什么

**做什么**

`AceAbility::OnStart`（[ace_ability.cpp:212](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L212)）是 FLOW-05 交接进来的入口，内部分为五步：

1. **公共运行时准备**：先调 `Ability::OnStart`（[ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163)）。对 FA 的 PAGE 类型，后者会经 `InitFAWindow`（[ability.cpp:2125](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L2125)）→ `AbilityWindow::InitWindow`（[ability_window.cpp:43](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_window.cpp#L43)）→ `WindowScene::Init`（[window_scene.cpp:58](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L58)）走 `StaticCall::CreateWindow` → `Window::Create`（[window.cpp:79](../../../openharmony/foundation/window/window_manager/wm/src/window.cpp#L79)）完成窗口创建，并把 `Ability::GetWindow()` 填好。所以进到 `AceAbility::OnStart` 时窗口对象已经存在（`CHECK_NULL_VOID(window)`）。
   随后 `std::call_once` 里做进程内一次性初始化：`Container::UpdateCurrent(INSTANCE_ID_PLATFORM)`、`CapabilityRegistry::Register`、把 `AceApplicationInfo` 的包名/API 版本/uid/pid 写好、`ImageFileCache` 路径、`AceEngine::InitJsDumpHeadSignal`。
2. **判定管线代际与前端类型**：`AceNewPipeJudgement::QueryAceNewPipeEnabledFA`（[ace_new_pipe_judgement.cpp:55](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_new_pipe_judgement.cpp#L55)）给出 `useNewPipe`；再读 HAP 的 `moduleInfo`，用 `GetFrontendTypeFromManifest`（[ace_ability.cpp:79](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L79)）判出 `FrontendType`，并强制 `useNewPipe = useNewPipe && (ETS_CARD || DECLARATIVE_JS)`（[ace_ability.cpp:326](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L326)）。这就是同进程里新旧管线共存的选择点。
3. **注册窗口回调**：拿到 `OHOS::sptr<Rosen::Window> window = Ability::GetWindow()` 后，`window->RegisterWindowChangeListener`、`RegisterDragListener`、`RegisterOccupiedAreaChangeListener`、`SetAceAbilityHandler`、`SetInputEventConsumer` 全都挂到 `AceWindowListener`（[ace_ability.cpp:255](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L255)）。之后 `window->GetRect()` 触发 `OnSizeChange`，最终回调 `AceViewOhos::SurfaceChanged`（[ace_view_ohos.cpp:74](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_view_ohos.cpp#L74)）。
4. **分辨率/资源/语言**：从默认显示器取 density 与宽高（`DisplayManager::GetDefaultDisplay()`），`SystemProperties::InitDeviceInfo(...)`；读 `ResourceManager` 的 `ResConfig` 设 locale、colorMode 与 deviceAccess。
5. **建容器、建视图、设视图、跑页面**：
   - `Platform::AceContainer::CreateContainer(...)`（[ace_ability.cpp:375](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L375)）→ 容器构造后做 `InitializeTask`（[ace_container.cpp:566](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L566)）建平台线程；`DECLARATIVE_JS` 等前端设 `useUIAsJSThread = true`（[ace_container.cpp:580](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L580)），非声明式则 `InitJsThread()`；
   - `Platform::AceViewOhos::CreateView(abilityId_)`（[ace_ability.cpp:408](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L408)）→ 定义在 [ace_view_ohos.cpp:46](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_view_ohos.cpp#L46)，内部 `AceType::MakeRefPtr<AceViewOhos>(instanceId, ThreadModelImpl::CreateThreadModel(useCurrentEventRunner, !usePlatformThread, !SystemProperties::GetRosenBackendEnabled()))`；标准系统 `ENABLE_ROSEN_BACKEND` 为真、默认 `usePlatformThread=false`，于是 `hasUiThread=true`、`hasGpuThread=false`（`ThreadModelImpl::CreateThreadModel`，[thread_model_impl.cpp:21](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/thread_model_impl.cpp#L21)），GPU runner 复用 UI runner；
   - `Platform::AceContainer::SetViewNew(aceView, density_, 0, 0, window)`（[ace_ability.cpp:454](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L454)）→ 定义在 [ace_container.cpp:1822](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L1822)，内部 `new NG::RosenWindow(rsWindow, taskExecutor, view->GetInstanceId())` 并 `window->Init()`，随后 `AttachView`；
   - `Platform::AceContainer::RunPage(abilityId_, parsedPageUrl, ...)`（[ace_ability.cpp:538](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L538)）→ [ace_container.cpp:1903](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L1903) 转发给前端 `RunPage`。

**关键锚点**：见上；另 `AceContainer::AttachView`（[ace_container.cpp:2937](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L2937)）、`InitializeFrontend`（[ace_container.cpp:691](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L691)）、`GetDeclarativeSharedLibrary`（[ace_container.cpp:279](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L279)）、`RosenWindow` 构造（[rosen_window.cpp:89](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L89)）与 `RosenWindow::RequestFrame`（[rosen_window.cpp:293](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L293)）。

**SetViewNew 背后的 ROS 接缝**：`AceContainer::SetViewNew` 创建 `NG::RosenWindow` 时，[rosen_window.cpp:89](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L89) 的构造器会：① 建 `OHOS::Rosen::VsyncCallback`，其 `onCallback` 把回调投递到 UI 线程（[rosen_window.cpp:139](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L139)）；② 从 `Rosen::Window` 取 `RSUIDirector`，没有则 `RSUIDirector::Create(nullptr)`（[rosen_window.cpp:151](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L151)），再 `SetRSSurfaceNode(window->GetSurfaceNode())`；③ `RSUIDirector::SetUITaskRunner` 后台任务投递回 UI task runner；④ `Init()` 注册 `rsUIDirector_->SetRequestVsyncCallback([weak]{ self->RequestFrame(); })`（[rosen_window.cpp:188](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L188)）。`RSUIDirector::Init`（[rs_ui_director.cpp:87](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L87)）在 UniRender 关闭时才启动 `RSRenderThread::Instance().Start()` 并把 `RSRenderThreadClient` 设给事务对象；UniRender 关闭时客户端就多出一个渲染线程。

**为什么这么设计**

- **窗口先于容器/视图**：Ability 框架先经 `WindowScene` 把窗口与 SurfaceNode 建好，`AceAbility::OnStart` 只拿到现成 `Rosen::Window` 并往上传给 ACE 容器；这样 UI 框架不直接和 WMS 的窗口会话打交道，窗口生命周期由 Ability 侧统一管理。
- **AceContainer 与 AceViewOhos 分离**：`AceContainer` 管「逻辑实例」（前端、管线、任务执行器、事件分发），`AceViewOhos` 只承载「线程模型 + 输入回调注册」。两者在 `AttachView` 处汇合，`AceContainer` 通过 `AceViewOhos::GetThreadModelImpl()` 取到 UI/GPU runner（`InitOtherThreads`，[task_executor_impl.cpp:161](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/task_executor_impl.cpp#L161)），并通知前端挂载管线。
- **`useNewPipe` 运行期判定**：让同一份 `libace_compatible.z.so` 同时承载旧（Fa 兼容）与新（NG）两套前端/管线，老应用不因 API 升级而崩溃；代价是代码里 `#ifndef NG_BUILD` 与 `useNewPipe` 两个维度叠加。

**常见误解**

- ❌「标准系统只编 NG 管线，`frameworks/core/pipeline` 用不到」。实际上 `persist.arkui.libace.og` 默认 true，默认加载 `libace_compatible.z.so`（[ace_forward_compatibility.cpp:54](../../../openharmony/foundation/arkui/ace_engine/interfaces/inner_api/ace/ace_forward_compatibility.cpp#L54)、[GetAceLibName:92](../../../openharmony/foundation/arkui/ace_engine/interfaces/inner_api/ace/ace_forward_compatibility.cpp#L92)），该库同时含旧/NG 代码（`useNewPipeline_` 分支见 [ace_container.cpp:2966](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L2966)）。真正只编 NG 的是 `NG_BUILD`（[config_ng.gni:19](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/build/config_ng.gni#L19)）的 `libace.z.so`。本机无 out/，不能确认运行时加载哪个。
- ❌「`AceViewOhos` 会创建一个独立 GPU 线程」。`CreateView` 第三参是 `!SystemProperties::GetRosenBackendEnabled()`；标准系统走后端渲染，结果为 `false`，`gpuRunner` 复用 UI runner（[thread_model_impl.cpp:47](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/thread_model_impl.cpp#L47)）。真正独立的 GPU/渲染线程在 RS 侧（`RSUniRenderThread`）或分片渲染时应用侧的 `RSRenderThread`。
- ❌「`AceAbility::OnStart` 里先建 view 再建 container」。顺序是 container（:375）→ view（:408）→ `SetViewNew`（:454）→ `RunPage`（:538）；`SetViewNew` 内部才把 `RosenWindow`、线程与 `PipelineContext` 拼起来。

---

### 3.2 阶段 B：PipelineContext 承载什么，SetupRootElement 怎么建树

**做什么**

`PipelineContext` 有两套实现，职责一致：

- **旧管线**：`frameworks/core/pipeline/pipeline_context.cpp` 的构造（[pipeline_context.cpp:124](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L124)）。基类 `PipelineBase`（[pipeline_base.cpp:60](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_base.cpp#L60)）持有 `window_`、`taskExecutor_`、`assetManager_`、`weakFrontend_`、`instanceId_`、`eventManager_`、`windowManager_`、`imageCache_`、`fontManager_` 等，并在构造时把 `vsyncCallback` 注册给 `window_->SetVsyncCallback(...)`（[pipeline_base.cpp:83](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_base.cpp#L83)）；`PipelineContext` 自身再挂 `frontend` 事件处理器、`focusAnimationManager_`、`sharedTransitionController_`、`renderFactory_`（`FlutterRenderFactory`）、`textOverlayManager_`。
  `SetupRootElement`（[pipeline_context.cpp:859](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L859)）建的是**旧组件树**：`StageComponent` + `StackComponent` + `OverlayComponent` + 按窗口模式包装的 `RootComponent`（semi-modal/dialog/container modal），然后 `rootComponent->SetupElementTree(this)` 得到 `rootElement_`，取其 `GetRenderNode()`（类型是 `RenderRoot`）并 `window_->SetRootRenderNode(rootRenderNode)`；在 Rosen 后端下还会 `rsUIDirector_->SetRSRootNode(ReinterpretCast<RSRootNode>(rootRenderNode->GetRSNode()))`。也就是说旧管线里「Element / RenderNode / RSNode」三层都在，`RenderRenderNode` 树由 `RenderContext`/`RSNode` 桥接到 RS。
- **NG 管线**：`frameworks/core/pipeline_ng/pipeline_context.cpp` 的构造（[pipeline_context.cpp:472](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L472)）。它同样继承 `PipelineBase`，额外持有 `taskScheduler_`（`std::unique_ptr<UITaskScheduler>`，见 `pipeline_context.h` 声明）、安全区/导航/强分屏/可恢复/避让/UIExtension 管理器、`taskScheduler_`、回收器、触摸/点击优化器、`contentChangeMgr_`、`dynamicComponentSafeManager_` 等；构造时执行 `window_->OnHide()` 并 `InitManagers()`。注意 `PipelineBase` 构造已把 vsync 回调挂到 `window_`，所以 vsync 是「Window 层统一入口、管线层各自处理」的。
  NG 的 `SetupRootElement`（[pipeline_context.cpp:2202](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2202)）建的是**FrameNode 树**：
  1. `ViewAdvancedRegister::GeneratePattern(V2::ROOT_ETS_TAG)`（缺省 `RootPattern`）→ `FrameNode::CreateFrameNodeWithTree(ROOT_ETS_TAG, MakeUniqueId(), rootPattern)`；
  2. 设置 `hostRootId/hostPageId/active`，`UpdateLayoutConstraint(idealSize)`，焦点 scope；`window_->SetRootFrameNode(rootNode_)`（→ `RosenWindow::SetRootFrameNode`，[rosen_window.cpp:406](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L406)，取 `RosenRenderContext` 的 `GetRSNode()` 并 `rsUIDirector_->SetRSRootNode(...)`）；
  3. `rootNode_->AttachToMainTree(false, this)`；生成 `STAGE_ETS_TAG` 的 `stageNode`（或 container-modal 包装、原子服务 appBar），挂为 root 子节点；
  4. 建 `stageManager_`、`overlayManager_`、`fullScreenManager_`、`selectOverlayManager_`、`focusManager_`、`dragDropManager_` 等；`RSTransactionBeginAndCommit(rsUIDirector)`（[pipeline_context.cpp:2319](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2319)，设置 `surfaceNode->SetAbilityBGAlpha`）。
  节点本身的构造见 `FrameNode::FrameNode`（[frame_node.cpp:698](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L698)）：`renderContext_(RenderContext::Create())`（[frame_node.cpp:702](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L702)）→ `RenderContext::Create`（[render_context_creator.cpp:24](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/render_context_creator.cpp#L24)）在 Rosen 后端下返回 `RosenRenderContext`；随后 `renderContext_->InitContext(...)` → `RosenRenderContext::InitContext`（[rosen_render_context.cpp:745](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_render_context.cpp#L745)）按 `isRoot` / `ContextType` 创建 `RSRootNode`、`RSCanvasNode`、`RSSurfaceNode` 等（[rosen_render_context.cpp:762](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_render_context.cpp#L762) 等）。所以 **NG 的「节点树」是 FrameNode 树，每个 FrameNode 经 RosenRenderContext 持有一个 RSNode；不存在单独的 NG RenderNode 类**（旧管线才有 `RenderNode`）。

`PipelineContext` 被创建的位置在 `AceContainer::AttachView`（[ace_container.cpp:2966](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L2966) 起）：NG 路径 `MakeRefPtr<NG::PipelineContext>(window, taskExecutor_, assetManager_, resRegister_, frontend_, instanceId)`，旧路径 `MakeRefPtr<PipelineContext>(...)`。随后 `InitializeCallback()` 把触摸/鼠标/轴/键盘回调注册到 `aceView_`（在 `AceContainer::InitializeCallback`，行 1384 附近），`setupRootElementTask` 投递给 UI 线程（[ace_container.cpp:3231](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L3231)），最后 `frontend_->AttachPipelineContext(pipelineContext_)`。

**关键锚点**：上文内嵌；另 `PipelineContext::AddDirtyLayoutNode`（[pipeline_context.cpp:840](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L840)）、`AddDirtyRenderNode`（:905）。

**为什么这么设计**

- 管线对象成为「窗口 + 线程 + 前端 + 资源」的汇聚点：所有绘制相关对象都在 UI 线程上，`CHECK_RUN_ON(UI)` 在 `SetupRootElement`、`FlushVsync`、`FlushPipelineImmediately` 等处反复校验，避免跨线程改树。
- NG 用 FrameNode 扁平化：UINode 既是布局节点又是渲染上下文宿主，声明式 diff 时只需标记 FrameNode 脏，再把 `RenderContext`/`RSNode` 作为属性命令批量提交，省掉旧组件树「Component→Element→RenderNode」的中间层。
- 根节点自建 `STAGE/ROOT` 两层：ROOT 负责窗口尺寸与全局几何，STAGE 承承接页面/导航栈与 overlay，`window_->SetRootFrameNode` 把它们接到 RS 的 `RSRootNode` 上。

**常见误解**

- ❌「`SetupRootElement`（:859）就是 NG 的建树函数」。`:859` 在 `frameworks/core/pipeline/pipeline_context.cpp`，建的是旧 `StageComponent/RootElement/RenderRoot`；NG 建树在 `frameworks/core/pipeline_ng/pipeline_context.cpp:2202`，建的是 `FrameNode(ROOT_ETS_TAG)` + `FrameNode(STAGE_ETS_TAG)`。
- ❌「FrameNode 自己画像素」。FrameNode 只保存布局/绘制属性与 `RenderContext`；真正的绘制在 RS 侧（或分片渲染的应用侧 `RSRenderThread`），FrameNode 在 RS 里对应的是 `RSNode`（`RSRootNode`/`RSCanvasNode`/`RSSurfaceNode` 等）。
- ❌「`PipelineContext` 构造时就建好根节点」。NG 构造里有 `window_->OnHide()`，根节点由 `SetupRootElement` 在 UI 线程任务中建（见 [ace_container.cpp:3231](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L3231)）；首帧 vsync 可能早于根节点建好，`FlushVsync` 里有注释与空判断。

---

### 3.3 阶段 C：声明式 UI（ArkTS）怎么进到 C++

**做什么**

三层目录，别混：

| 目录 | 角色 | 是否本树存在 |
| --- | --- | --- |
| `foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend` | **ArkTS/TS 声明式桥**：JS 组件绑定（`jsview/`）、NG 前端（`ng/declarative_frontend_ng.*`）、JSI 引擎（`engine/jsi/jsi_declarative_engine.*`）、`declarative_frontend.cpp` | 存在 |
| `foundation/arkui/ace_engine/frameworks/bridge/arkts_frontend` | 新 ArkTS 前端（arkoala/koala_projects，`arkts_frontend.cpp`、`arkoala`） | 存在；是否用于标准产品未确认 |
| `foundation/arkui/ace_engine/frameworks/bridge/js_frontend`、`card_frontend`、`cj_frontend` | JS FA 前端、卡片、CJ 前端；不在本文主线 | 存在 |

链路分两段：

1. **Ability 的 ArkTS 侧先经 NAPI 进入 C++**：`JsUIAbility::OnStart`（[js_ui_ability.cpp:526](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L526)）拿到 `napi_env`，把 Want 包成 JS 对象；`CreateJSContext`（[js_ui_ability.cpp:509](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L509)）→ `JsRuntime::LoadSystemModuleByEngine`（[js_runtime.cpp:600](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L600)），后者在 JS 全局对象上取 `requireNapi`（[js_runtime.cpp:612](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L612)）并调用它，最终落到 `NativeModuleManager::LoadNativeModule`（[native_module_manager.cpp:1423](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423)）。这就是 **H-ABILITY-TO-RUNTIME** 的出口：`ability_runtime` 的 JS 运行时经由 `napi` 的模块管理器加载 `@ohos.*` 等原生模块；`ark_native_engine.cpp` 的 `RequireNapi`（[ark_native_engine.cpp:1024](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024)）即 `requireNapi` 的 C++ 实现。
   `JsUIAbility::DoOnForegroundForSceneIsNull`（[js_ui_ability.cpp:1372](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L1372)）创建/初始化 `Rosen::WindowScene` 后 `scene_->GoForeground`（[js_ui_ability.cpp:1366](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L1366)）推进窗口到前台。
2. **页面代码加载与组件绑定在 ACE 的 bridge 里**：`AceContainer::InitializeFrontend` 对 `DECLARATIVE_JS` 创建 `DeclarativeFrontendNG`，`JsEngineLoader::GetDeclarative("libace_engine_declarative_ark.z.so")`（`GetDeclarativeSharedLibrary`，[ace_container.cpp:279](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L279)）`CreateJsEngine(instanceId)`（[declarative_engine_loader.cpp:31](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/engine/declarative_engine_loader.cpp#L31)）。`DeclarativeFrontendNG::AttachPipelineContext`（[declarative_frontend_ng.cpp:70](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/ng/declarative_frontend_ng.cpp#L70)）挂管线；`DeclarativeFrontendNG::RunPage`（[declarative_frontend_ng.cpp:442](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/ng/declarative_frontend_ng.cpp#L442)）把 URL 交给 `delegate_`；`JsiDeclarativeEngine::LoadJs`（[jsi_declarative_engine.cpp:2227](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/engine/jsi/jsi_declarative_engine.cpp#L2227)）在 JS 线程执行页面 `.abc`。
   页面里 `Column()` 的编译产物会调用 JS 绑定 `JSColumn::Create`（[js_column.cpp:44](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/jsview/js_column.cpp#L44)）→ `ColumnModelNG::Create`（[column_model_ng.cpp:24](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/pattern/linear_layout/column_model_ng.cpp#L24)）→ `FrameNode::GetOrCreateFrameNode(COLUMN_ETS_TAG, nodeId, ...)`（[frame_node.cpp:868](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L868)），并 `ViewStackProcessor::Push(frameNode)` 等。状态更新由 partial update 收尾：`JSViewPartialUpdate::JsFinishUpdateFunc`（[js_view.cpp:1963](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/jsview/js_view.cpp#L1963)）→ `ViewPartialUpdateModelNG::FinishUpdate`（[view_partial_update_model_ng.cpp:120](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/view_partial_update_model_ng.cpp#L120)）把增量更新交给 UI 线程并打脏。
   动态分包/路由加载页面的路径还用 `napi_load_module_with_module_request`（[declarative_frontend.cpp:628](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/declarative_frontend.cpp#L628)，实现在 [native_node_hybrid_api.cpp:50](../../../openharmony/foundation/arkui/napi/native_engine/native_node_hybrid_api.cpp#L50)；另有 `napi_load_module`，[native_api.cpp:3537](../../../openharmony/foundation/arkui/napi/native_engine/native_api.cpp#L3537)）。
   另：Stage 模型的窗口内容入口在 `JsWindowStage::LoadContent`（[js_window_stage.cpp:152](../../../openharmony/foundation/window/window_manager/interfaces/kits/napi/window_runtime/window_stage_napi/js_window_stage.cpp#L152)）→ `LoadContentTask`（[js_window_stage.cpp:515](../../../openharmony/foundation/window/window_manager/interfaces/kits/napi/window_runtime/window_stage_napi/js_window_stage.cpp#L515)）→ `WindowImpl::NapiSetUIContent`（[window_impl.cpp:713](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L713)）→ `SetUIContentInner`（[window_impl.cpp:808](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L808)）→ `Ace::UIContent` → `UIContentImpl::InitializeInner`（[ui_content_impl.cpp:1455](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L1455)）→ `UIContentImpl::CommonInitialize`（[ui_content_impl.cpp:2510](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L2510)）→ `UIContentImpl::CreateContainer`（[ui_content_impl.cpp:2479](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L2479)）；其中 `AceContainer::CreateContainer` 见 [ui_content_impl.cpp:2801](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L2801)，`SetViewNew` 见 [ui_content_impl.cpp:3030](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L3030)，`RunPage` 见 [ui_content_impl.cpp:1487](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L1487)。Stage 模型的 `WindowSessionImpl` 也实现了同名方法（`NapiSetUIContent`，[window_session_impl.cpp:2739](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L2739)；`SetUIContentInner`，[window_session_impl.cpp:3470](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L3470)）。

**bridge 与 NAPI 的关系**

- **NAPI 是「JS 引擎 ↔ C++」的 ABI 层**，由 `foundation/arkui/napi` 提供（`napi_env`、`napi_value`、`NativeEngine`、`NativeModuleManager`）；`requireNapi("...")` 与 `napi_load_module*` 都从 JS 侧按模块名定位并 `dlopen` 原生模块（`NativeModuleManager::LoadNativeModule` 缓存/路径解析）。
- **ACE bridge 是「UI 语义 ↔ C++ UI 对象」的层**：`declarative_frontend/jsview/js_*.cpp` 用 JS 绑定（JSI/NAPI 两种风格）接收属性调用，翻译成 Model 层调用（`ColumnModelNG` 等），再改 FrameNode。`jsview` 绑定内部会用到 NAPI（如 `napi_load_module_with_module_request` 加载动态模块）。
- 所以**不是一条「ArkTS → NAPI → 渲染」的直线**，而是两条并行的接触面：Ability 侧（`js_ui_ability`）经 NAPI 加载 `@ohos.*` 与 WindowStage；ACE 侧（`declarative_frontend`）经 JSI/NAPI 执行页面并驱动 FrameNode。FLOW-07 负责 NAPI 内部（模块注册、`napi_env`、`NativeEngine`）；本文只到调用点。

**为什么这么设计**

- 页面 `.abc` 由 ArkCompiler 预编译，执行在 ACE 进程内的 JSI 引擎里；bridge 只做「名字→Model」的薄翻译，布局算法留给 C++（`frameworks/core/components_ng`），保证 ArkTS 与 C++ 组件模型一致，可复用 C-API/JSI 之外的输入与无障碍等设施。
- 动态加载走 `napi_load_module_with_module_request` 而不是 `dlopen` 裸调，是为了让模块解析遵守 OHM URL、沙箱与白名单校验（`NativeModuleManager::LoadNativeModuleWithErrorInfo` 内有 blocklist 检查）。

**常见误解**

- ❌「ArkTS 页面编译成 JS 后直接调 RenderService」。页面代码只调 ACE 的 JS 绑定/Model，产生 FrameNode 与属性变更；RS 命令是在 UI 线程的 Flush 之后由 `RSUIDirector` 批出的。
- ❌「declarative_frontend 是 NAPI 的一部分」。`declarative_frontend` 在 `ace_engine` 内（bridge），`napi` 是独立子仓 `foundation/arkui/napi`；两者是调用关系，不是同层。
- ❌「arkts_frontend 与 declarative_frontend 是同一回事」。前者是 ArkTS 1.2/arkoala 新前端目录（`arkts_frontend.cpp`、`arkoala`），后者是当前声明式 ArkTS 的 JSI 桥；本机无法确认新前端在产品上的启用情况。

---

### 3.4 阶段 D：脏区刷新、Flush 与 vsync 来源

**做什么（1）脏区标记**

- NG：`FrameNode::MarkDirtyNode`（[frame_node.cpp:4028](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L4028)）判断是否只需属性 diff（`AddDirtyPropertyNode`）或走 `MarkDirtyNode(isMeasureBoundary, isRenderBoundary, extraFlag)`（:4191）：需要 measure/layout 时 `context->AddDirtyLayoutNode(Claim(this))`；不需要布局时 `MarkNeedRender(isRenderBoundary)`。`MarkNeedRender`（[frame_node.cpp:4147](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L4147)）设 `PROPERTY_UPDATE_RENDER`，若节点是 render boundary 调 `context->AddDirtyRenderNode(Claim(this))`，否则向上 `parent->MarkDirtyNode(PROPERTY_UPDATE_RENDER_BY_CHILD_REQUEST)`。
- `PipelineContext::AddDirtyLayoutNode`（[pipeline_context.cpp:840](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L840)）→ `taskScheduler_->AddDirtyLayoutNode(dirty)` → `RequestFrame()`；`AddDirtyRenderNode`（:905）→ `taskScheduler_->AddDirtyRenderNode(dirty)` → `RequestFrame()`。`RequestFrame` 是 `PipelineBase::RequestFrame`（[pipeline_base.cpp:254](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_base.cpp#L254)）→ `window_->RequestFrame()`（[window.cpp:33](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/window.cpp#L33)；NG 的 `RosenWindow::RequestFrame` 覆写见 :293，内含 `SET` onShow 判断与 `rsWindow_->RequestVsync(vsyncCallback_)`）。
- 旧管线对应 `PipelineContext::AddDirtyElement`（[pipeline_context.cpp:1461](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L1461)）与 `dirtyRenderNodes_`（`AddDirtyRenderNode` 在同文件 :1483 附近），由 `FlushRender`（:591）遍历重绘。

**做什么（2）Flush 的几种入口**

- **NG**：`FlushPipelineWithoutAnimation`（[pipeline_context.cpp:2094](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2094)）依次 `window_->Lock(); FlushBuild(); FlushTouchEvents(); taskScheduler_->FlushTask(); FlushAnimationClosure(); window_->FlushModifier(); FlushMessages(); FlushFocus(); window_->Unlock()`。`FlushBuild`（:2135）先调 `vsyncListener_`（arkoala/ArkUI 1.2 的 build 钩子），再 `FlushOnceVsyncTask`、`FlushDirtyNodeUpdate`、完成回调。`FlushPipelineImmediately`（:2071）是非布局期同步刷新的快捷入口：`CHECK_RUN_ON(UI)`，若 `!taskScheduler_->IsLayouting()` 直接 `FlushPipelineWithoutAnimation()`，否则 `AddAfterLayoutTask` 延后。`FlushVsync`（:1292）是 vsync 主入口：`SetVsyncTime` → 处理延迟任务/DisplaySync → `FlushRebuildRenderTree`/`FlushAnimation`/`FlushFrameCallback`/`FlushModifierAnimation` → 触摸/拖拽事件 → `FlushBuild` → `taskScheduler_->FlushTask()` → 尾部 `window_->FlushVsync()`。NG 的 `FlushMessages`（:1794）最终 `window_->FlushTasks(callback)`。
- **旧管线**：`FlushPipelineWithoutAnimation`（[pipeline_context.cpp:165](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L165)）按序 `FlushBuild → FlushPostAnimation → FlushLayout → FlushRender → FlushRenderFinish → FlushWindowBlur → FlushFocus → FireVisibleChangeEvent → ProcessPostFlush → ClearDeactivateElements → FlushMessages`；`FlushPipelineImmediately`（:2199）仅当 `isSurfaceReady_` 时调它；`FlushVsync`（:2081）在 `isSurfaceReady_` 时做 `FlushTouchEvents/FlushAnimation/FlushPipelineWithoutAnimation/FlushAnimationTasks/window_->FlushVsync()`，并把 `rsUIDirector_->SetTimeStamp(nanoTimestamp, abilityName)`。

**做什么（3）vsync 从哪来、回哪去**

- **应用请求**：`RosenWindow::RequestFrame`（[rosen_window.cpp:293](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L293)）调用 `rsWindow_->RequestVsync(vsyncCallback_)`。`Rosen::Window` 的实现是 `WindowImpl::RequestVsync`（[window_impl.cpp:3910](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L3910)）/`WindowSessionImpl::RequestVsync`（[window_session_impl.cpp:9300](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L9300)）→ `vsyncStation_->RequestVsync(vsyncCallback)`，`VsyncStation::RequestVsync`（[vsync_station.cpp:116](../../../openharmony/foundation/window/window_manager/utils/src/vsync_station.cpp#L116)）内部 `GetOrCreateVsyncReceiverLocked`（[vsync_station.cpp:98](../../../openharmony/foundation/window/window_manager/utils/src/vsync_station.cpp#L98)）通过 `RSInterfaces::GetInstance().CreateVSyncReceiver(...)` 建立 `VSyncReceiver`，再 `receiver->RequestNextVSync(...)`。`VSyncReceiver` 在 `foundation/graphic/graphic_2d/interfaces/inner_api/composer/vsync_receiver.h`，由 RS 的 vsync 服务端分发（`RSVsyncManager::CreateRSVSyncConnection`，`vsync_manager.cpp`；`VSyncGenerator` 在 `rosen/modules/composer/vsync/`，其 `ThreadLoop`（[vsync_generator.cpp:226](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/composer/vsync/src/vsync_generator.cpp#L226)）与 `ListenerVsyncEventCB`（:195）产生/分发脉冲，`VSyncManager` 创建它见 [vsync_manager.cpp:49](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/vsync/vsync_manager.cpp#L49)）。
- **回调上 UI 线程**：`RosenWindow` 构造器里的 `vsyncCallback_->onCallback`（[rosen_window.cpp:89](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L89)）把「取 container → window→OnVsync → pipeline→OnIdle(deadline)」包成任务，若当前不在 UI 线程则 `uiTaskRunner.PostTask(...)`（:139）。`Window::OnVsync`（[window.cpp:50](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/window.cpp#L50)）清 `isRequestVsync_` 并回调 `callbacks_` 里注册的 `PipelineBase::` 回调 → `PipelineBase::OnVsyncEvent`（[pipeline_base.cpp:812](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_base.cpp#L812)）→ 虚函数 `FlushVsync`（NG :1292 / 旧 :2081）。
- **特殊说明**：`frameworks/core/common/rosen/rosen_window.cpp` 的 `RSWindow` 构造了一个 `VsyncThreadMain` 线程（[rosen_window.cpp:64](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/rosen/rosen_window.cpp#L64)），每收到请求 sleep 1ms 后回调时间戳。那是 `PlatformWindow::Create` 路径（`!ENABLE_ROSEN_BACKEND` 或非 OHOS 平台）的模拟 vsync，**不是标准 OHOS 的 vsync 来源**（标准是上述 `Rosen::Window`+`VsyncStation`+RS vsync 服务）。
- **时间语义**：`OnVsyncEvent` 里算 `compensationValue_`、驱动 `subWindowVsyncCallbacks_`、`FlushVsync`；`RosenWindow` 回调里调用 `pipeline->OnIdle(deadline)`，deadline = `min(now, vsyncTimestamp) + refreshPeriod`，用于预测布局/空闲任务。

**关键锚点**：`Window::SetVsyncCallback`（[window.cpp:62](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/window.cpp#L62)）、`RosenWindow::FlushTasks`（[rosen_window.cpp:425](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L425)）、`RSUIDirector::SetRequestVsyncCallback`（[rs_ui_director.cpp:618](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L618)）。

**为什么这么设计**

- 「脏标记 + vsync 驱动」而不是「每次属性改动立即绘制」：合并同一帧内的 N 次修改成一次 layout/draw，省 CPU/GPU，且与显示器刷新同拍；`RequestFrame` 幂等（`Window::RequestFrame` 有 `isRequestVsync_` 防重，见 [window.cpp:33](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/window.cpp#L33)）。
- vsync 统一由 WMS 侧 `VsyncStation` 向 RS 申请：ACE 不直接持有 vsync 源，窗口隐藏/销毁时只需停回调；`RSUIDirector::GoBackground` 还会 `UpdateWindowStatus(false)` 通知渲染线程停止出帧。
- `FlushPipelineWithoutAnimation` 与 `FlushVsync` 分开：前者是「无动画、同步刷一遍」的公共体（`FlushPipelineImmediately`、子窗口、生命周期切换复用），后者是「整帧（含动画/事件/预测布局）」的入口；前者不会推进动画时钟。

**常见误解**

- ❌「`FlushPipelineWithoutAnimation` 只在旧管线有」。NG 的 [pipeline_context.cpp:2094](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2094) 也有同名函数，且 NG 的 `FlushPipelineImmediately`（:2071）调用它。
- ❌「vsync 由 ACE 自己定时产生」。ACE 只是 `RequestFrame` → WMS → RS vsync 服务；唯一的自产时间是非 OHOS-Rosen 后端的 `RSWindow::VsyncThreadMain`。
- ❌「每次 `FlushVsync` 都会真的合成上屏」。无脏区时 `FlushBuild`/`FlushTask` 可能快速返回；是否出帧还受 `onShow_`、是否正在动画、`RequestFrame` 幂等抑制影响。

---

### 3.5 阶段 E：RenderService——main、初始化、线程模型

**做什么**

- **进程入口**：`foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/main.cpp:30` 的 `main`（[main.cpp:30](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/main.cpp#L30)）：忽略 `SIGPIPE`、`setpriority(-8)`、尽量 `SCHED_FIFO`，`sptr<RSRenderService>::MakeSptr()` → `Init()` → `Run()`。进程由 init 按 `graphic.cfg` 的 `render_service` 服务拉起（[graphic.cfg:42](../../../openharmony/foundation/graphic/graphic_2d/graphic.cfg#L42)），可执行 `render_service`（[render_service/BUILD.gn:763](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/BUILD.gn#L763)）。
- **`RSRenderService::Init`**（[rs_render_service.cpp:85](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L85)）：建 `EventRunner`/`EventHandler` 与 watchdog（[rs_render_service.cpp:97](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L97) 一带）→ `InitRenderServerConfig`/`InitCCMConfig` → `CoreComponentsInit`（[rs_render_service.cpp:157](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L157)：screenManager、vsyncManager、renderComposerManager、Hgm、feature）→ `RenderProcessManagerInit`（[rs_render_service.cpp:242](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L242)，`RSRenderProcessManager::Create`，[rs_render_process_manager.cpp:27](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_process_manager.cpp#L27)）→ `SAMgrRegister`（[rs_render_service.cpp:264](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L264)，等 `bootevent.samgr.ready` 后 `AddSystemAbility(RENDER_SERVICE, this)`）。
- **`RSRenderService::Run`**（[rs_render_service.cpp:279](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L279)）：`runner_->Run()` 跑服务事件循环。
- **渲染管线与渲染线程**：单进程模式下 `RSSingleRenderProcessManager` 构造（[rs_render_single_process_manager.cpp:38](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_single_process_manager.cpp#L38)）里 `renderService.renderPipeline_ = RSRenderPipeline::Create(...)`（[rs_render_single_process_manager.cpp:60](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_single_process_manager.cpp#L60)）；`RSRenderPipeline::Init`（[rs_render_pipeline.cpp:80](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline.cpp#L80)）先 `InitUniRenderThread()`（[rs_render_pipeline.cpp:294](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline.cpp#L294)）再 `InitMainThread`（:285）。`InitUniRenderThread` 里 `uniRenderThread_->Start(composerClientManager_)`（[rs_render_pipeline.cpp:317](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline.cpp#L317)）；`RSUniRenderThread::Start`（[rs_uni_render_thread.cpp:277](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_thread.cpp#L277)）建一个带名字的 EventRunner 并 `runner_->Run()`，再在同步任务里初始化 GPU context 等。`InitMainThread` 把单例 `RSMainThread::Instance()` 初始化（`RSMainThread::Init`，[rs_main_thread.cpp:656](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/main_thread/rs_main_thread.cpp#L656)）。
- **RS 的渲染循环（UniRender 路径）**：`RSMainThread::Render`（[rs_main_thread.cpp:3649](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/main_thread/rs_main_thread.cpp#L3649)）在 `isUniRender_` 时组装 `renderThreadParams_` → `UniRender(rootNode)`（:3126）；`RSDrawFrame::PostAndWait`（[rs_draw_frame.cpp:199](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_draw_frame.cpp#L199)）把 `RenderFrame()`（[rs_draw_frame.cpp:92](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_draw_frame.cpp#L92)）投到 UniRender 线程（`RS_PARALLEL_TYPE_SYNC` 同步、`SINGLE_THREAD` 同线程、默认异步+条件变量）。`RSUniRenderThread::Render`（[rs_uni_render_thread.cpp:476](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_thread.cpp#L476)）实际执行；`RSUniRenderProcessor::PostProcess`（[rs_uni_render_processor.cpp:106](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_processor.cpp#L106)）里 `uniComposerAdapter_->CommitLayers()`（:145），最终 `RSUniRenderComposerAdapter::CommitLayers`（[rs_uni_render_composer_adapter.cpp:81](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_composer_adapter.cpp#L81)）→ `composerClient_->CommitLayers(composerInfo)`（:86）→ `RSComposerClient::CommitLayers`（[rs_composer_client.cpp:67](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/composer/composer_client/pipeline/rs_composer_client.cpp#L67)）。非 UniRender（分片）路径则 `RSMainThread::Render` 走 `RSRenderServiceVisitor` 画进各 `RSSurface` 的 buffer，再由 `RSComposerAdapter::CommitLayers`（[rs_composer_adapter.cpp:70](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_composer_adapter.cpp#L70)）合成。
- **客户端渲染线程 `RSRenderThread`**：位于 `rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp`，是**应用进程内**的渲染线程（分片渲染时用）。`RSRenderThread::Start`（[rs_render_thread.cpp:245](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L245)）置 `running_=true` 并建 `std::thread(RenderLoop)`；`RenderLoop`（:364）建 `EventRunner`/`Handler`、`RSRenderServiceClient::CreateVSyncReceiver("RSRenderThread_<pid>")`、`receiver_->Init()`、设 Overdraw 回调、`runner_->Run()`；`OnVsync`（:426）检查 `activeWindowCnt_>0` 后调 `mainFunc_`（构造时绑定的 lambda：[rs_render_thread.cpp:134](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L134)）：`ProcessCommands → Animate → Render → SendCommands`。`ProcessCommands`（:456）把 `cmds_` 里的 `RSTransactionData` 应用到 `RSContext`；`Render`（:589）用 `RSRenderThreadVisitor` 跑根节点把内容画到各 `RSSurface`；`SendCommands`（:619）调 `RSUIDirector::RecvMessages()`。启动时机：`RSUIDirector::Init` 里当 `!isUniRenderEnabled_` 才 `RSRenderThread::Instance().Start()`（[rs_ui_director.cpp:124](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L124)）；`RSUIDirector::StartTextureExport`（:171 起）在 UniRender 时也为纹理导出启动它（:193）。
- **事务流向**：`RSUIDirector::SendMessages`（[rs_ui_director.cpp:773](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L773)）→ `RSTransactionProxy::FlushImplicitTransaction`（[rs_transaction_proxy.cpp:154](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/transaction/rs_transaction_proxy.cpp#L154)）：一半（`implicitCommonTransactionData_`，非渲染服务命令）交给 `renderThreadClient_->CommitTransaction`（分片渲染，`RSRenderThreadClient::CommitTransaction`，[rs_render_thread_client.cpp:30](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/transaction/rs_render_thread_client.cpp#L30) → `RSRenderThread::RecvTransactionData`，[rs_render_thread.cpp:289](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L289)）；另一半（`implicitRemoteTransactionData_`，渲染服务命令）交给 `renderPipelineClient_->CommitTransaction`（`RSRenderPipelineClient::CommitTransaction`，[rs_render_pipeline_client.cpp:90](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/rs_render_pipeline_client.cpp#L90) → `RSClientToRenderConnectionProxy::CommitTransaction` 的 IPC；UniRender 下由 RS 主线程消费）。命令由 `RSNode` 上的 `AddCommand` 攒入事务（`RSTransactionProxy::AddCommand`，[rs_transaction_proxy.cpp:84](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/transaction/rs_transaction_proxy.cpp#L84)），而 `RSUIDirector::SetUITaskRunner` 确保 `RSNode` 命令的回投也在 UI 线程。

**线程模型小结**

| 进程 | 线程 | 来源/锚点 | 职责 |
| --- | --- | --- | --- |
| 应用进程 | Platform/Main 线程 | `TaskExecutorImpl::InitPlatformThread`（`TaskExecutor::TaskType::PLATFORM`） | Ability 回调、窗口/生命周期事件、`ContainerScope` 外层入口 |
| 应用进程 | UI 线程（声明式下兼 JS 线程） | `ThreadModelImpl::CreateThreadModel`（[thread_model_impl.cpp:21](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/thread_model_impl.cpp#L21)）创建，`useUIAsJSThread=true`（[ace_container.cpp:580](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L580)），`InitJsThread(false)`（[task_executor_impl.cpp:141](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/task_executor_impl.cpp#L141)）把 `jsRunner_` 指向 `uiRunner_` | ArkTS 页面执行、FrameNode 建树、Layout、Flush、vsync 回调、提交 RS 命令 |
| 应用进程 | IO 线程 | `ThreadContainer`/`TaskRunners`（`InitOtherThreads` 装 `ioRunner_`，[task_executor_impl.cpp:161](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/task_executor_impl.cpp#L161)） | 异步 IO、图片等 |
| 应用进程 | GPU 线程（可选） | 标准 Rosen 后端下 `hasGpuThread=false`，`gpuRunner = uiRunner` | 无独立线程；非 Rosen 后端才有 |
| 应用进程（分片渲染） | `RSRenderThread_<pid>` | `RSRenderThread::Start`（[rs_render_thread.cpp:245](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L245)）→ `RenderLoop` | 消费 RS 命令、动画、把 RSNode 树画进 Surface；UniRender 下不启（除纹理导出） |
| `render_service` 进程 | 主线程（RSMainThread） | `RSRenderService::Init` 建 EventRunner（[rs_render_service.cpp:97](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L97) 附近），`RSMainThread::Init` 绑定 vsync receiver | 接收各客户端 IPC、执行 RS 命令、组织帧 |
| `render_service` 进程 | RSUniRenderThread | `RSRenderPipeline::InitUniRenderThread`（[rs_render_pipeline.cpp:294](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline.cpp#L294)）→ `RSUniRenderThread::Start`（[rs_uni_render_thread.cpp:277](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_thread.cpp#L277)） | GPU 渲染/合成指令执行，`PostAndWait` 等待 |
| `render_service` 进程 | composer 线程（多进程模式为 `render_process`） | `RSRenderProcessManager::Create`（[rs_render_process_manager.cpp:27](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_process_manager.cpp#L27)）/`render_process` 可执行 | 提交合成层到 HDI composer |

**为什么这么设计**

- **UI 线程与渲染线程分离**：UI 线程卡在 JS 布局也不应阻塞 GPU 提交；RS 渲染线程/RSUniRenderThread 负责把命令重放与绘制分开（`RSDrawFrame::PostAndWait` 的三种并行类型允许按产品选择同步/异步/单线程）。
- **分片渲染 vs UniRender 的取舍**：分片渲染每个应用进程自带 `RSRenderThread`，客户端的 Surface 就是它渲染的目标，RS 服务端只做合成，隔离好但多线程/多进程开销；UniRender 把渲染统一到 RS 服务进程（`RSMainThread` 收集命令 + `RSUniRenderThread` 画），客户端不再起渲染线程、只发命令，节省内存但服务进程负载更高。编译开关与运行期 `unirender.config` 控制（`RSUniRenderJudgement`，[rs_uni_render_judgement.cpp:42](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/pipeline/rs_uni_render_judgement.cpp#L42)；默认宏定义见 `rs_uni_render_judgement.h`，编译侧见 [graphic_config.gni:27](../../../openharmony/foundation/graphic/graphic_2d/graphic_config.gni#L27)）。
- **RS 单/多进程**：默认 `isMultiProcessModeEnabled_=false`（`rs_render_mode_config.h`），走 `RSSingleRenderProcessManager`，RS 服务进程内同时有主线程与 UniRender 线程；多进程配置时把渲染拆到 `render_process` 进程（`rs_render_process.cpp` 的 `RSRenderProcess::Init`，本流程只点到）。

**常见误解**

- ❌「`RSRenderThread::Start` 在 RS 服务进程里」。它在 `render_service_client`，是**应用侧**客户端渲染线程，由 `RSUIDirector` 启动（[rs_ui_director.cpp:124](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L124)）。服务进程内的对应物是 `RSUniRenderThread` 与 `RSMainThread`。
- ❌「所有设备都走 UniRender，因此客户端没有渲染线程」。`graphic_2d_feature_rs_enable_uni_render` 默认 false（[graphic_config.gni:27](../../../openharmony/foundation/graphic/graphic_2d/graphic_config.gni#L27)），此时 `RSUniRenderJudgement` 为 `UNI_RENDER_DISABLED`，客户端走 `RSRenderThread`；`RSUIDirector::Init` 的 `if (!isUniRenderEnabled_)` 分支才会 `Start()` 它。产品是否覆盖该开关本机不可核对。
- ❌「`main.cpp` 里 `setpriority(-8)`/`SCHED_FIFO` 就代表渲染线程已就绪」。`main` 只建服务对象并 `Run()`；管线与线程是在 `Init`→`RenderProcessManagerInit`→`RSRenderPipeline`/`RSSingleRenderProcessManager` 里才开始启动的。
- ❌「应用和 RS 共享同一个渲染线程」。两者跨进程，各有一套线程；`RSRenderThreadClient::CommitTransaction` 是进程内入队，`RSRenderPipelineClient::CommitTransaction` 才是跨进程 IPC。

---

### 3.6 阶段 F：Surface 与上屏——Producer/Consumer 与 WindowManager 的衔接

**做什么**

1. **窗口侧创建 Surface 节点**：
   - SceneBoard 开启时，窗口会话在 WMS 服务侧由 `Session::CreateSurfaceNode`（[session.cpp:1740](../../../openharmony/foundation/window/window_manager/window_scene/session/host/src/session.cpp#L1740)）建 `RSSurfaceNode::Create(..., true, ..., GetRSUIContext())`（内部 `RSSurfaceNode::Create`，[rs_surface_node.cpp:183](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_surface_node.cpp#L183)），`ConnectInner`（:1780 附近）里 `surfaceNode = CreateSurfaceNode(nodeId, property)` 并经 IPC 把节点/渲染会话交给应用侧 `WindowSceneSessionImpl`；应用侧 `WindowSceneSessionImpl` 继承 `WindowSessionImpl`，其 `rsUIDirector_` 由 `RSAdapterUtil::InitRSUIDirector(rsUIDirector_, renderSession, rsUIContext_)`（[window_session_impl.cpp:961](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L961)）用 IPC 传来的 renderSession 建；`RosenWindow` 再从 `window->GetRSUIDirector()` 拿到它并用 `window->GetSurfaceNode()` 设给 `RSUIDirector`（[rosen_window.cpp:142](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L142)）。
   - SceneBoard 关闭（传统 `WindowImpl` 路径）时，`WindowImpl::WindowImpl`（[window_impl.cpp:134](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L134)）里 `RSAdapterUtil::InitRSUIDirector(rsUIDirector_, nullptr, nullptr)` 与 `surfaceNode_ = CreateSurfaceNode(...)`（:155 起，定义在 [window_impl.cpp:195](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L195)）由应用进程本地建 `RSSurfaceNode`。`WindowSessionImpl` 则在构造器里按 `IsSceneBoardEnabled()` 分支（[window_session_impl.cpp:437](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L437) 附近）；非 SceneBoard 走 `CreateSurfaceNode`（[window_session_impl.cpp:438](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L438)、实现 [window_session_impl.cpp:648](../../../openharmony/foundation/window/window_manager/wm/src/window_session_impl.cpp#L648)）。
2. **RSSurfaceNode 真正建 RS 节点与 Surface**：`RSSurfaceNode::CreateNodeAndSurface`（[rs_surface_node.cpp:741](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_surface_node.cpp#L741)）在 `surfaceId==0` 时经 `RSUIContext::GetRSRenderInterface()->CreateNodeAndSurface` → `RSRenderInterface::CreateNodeAndSurface`（[rs_render_interface.cpp:442](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/transaction/rs_render_interface.cpp#L442)）→ `RSRenderPipelineClient::CreateNodeAndSurface`（[rs_render_pipeline_client.cpp:169](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/rs_render_pipeline_client.cpp#L169)）发同步 IPC：`RSClientToRenderConnectionProxy::CreateNodeAndSurface`（[rs_client_to_render_connection_proxy.cpp:342](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/transaction/zidl/rs_client_to_render_connection_proxy.cpp#L342)）。RS 服务端 `RSRenderPipelineAgent::CreateNodeAndSurface`（[rs_render_pipeline_agent.cpp:1513](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline_agent.cpp#L1513)）：
   - `IConsumerSurface::Create(config.name)`（[rs_render_pipeline_agent.cpp:1532](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline_agent.cpp#L1532)；实现 `IConsumerSurface::Create`，[consumer_surface.cpp:35](../../../openharmony/foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp#L35)，内部 `ConsumerSurface::Init`，[consumer_surface.cpp:66](../../../openharmony/foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp#L66)：`new BufferQueue` + `BufferQueueProducer` + `BufferQueueConsumer`）；
   - 创建 RSSurfaceRenderNode、把 consumer 交给 `RSSurfaceHandler`、注册 `RSRenderServiceListener` 监听 buffer 到达（`OnBufferAvailable`，[rs_render_service_listener.cpp:45](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/main_thread/rs_render_service_listener.cpp#L45)，`IncreaseAvailableBuffer` 在 :60、`ForceRefreshForUni` 在 :65 附近）；
   - 取 `surface->GetProducer()`，`Surface::CreateSurfaceAsProducer(producer)`（[rs_render_pipeline_agent.cpp:1592](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline_agent.cpp#L1592)），并把 producer 的远程对象回给客户端。
   - 客户端 proxy 收到 `IBufferProducer` 后本地也是 `Surface::CreateSurfaceAsProducer(bp)`（[rs_client_to_render_connection_proxy.cpp:397](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/transaction/zidl/rs_client_to_render_connection_proxy.cpp#L397)）——所以**ProducerSurface 在客户端表示「对端 BufferQueueProducer 的本地代理」**，而 RS 服务端也持有一个服务端本地 ProducerSurface（同一 queue 的另一端），Consumer 永远在 RS 服务端。
   - 两个工厂函数：`Surface::CreateSurfaceAsConsumer(std::string name)`（[consumer_surface.cpp:25](../../../openharmony/foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp#L25)）建 `ConsumerSurface`（创建 BufferQueue 的消费端）；`Surface::CreateSurfaceAsProducer(producer)`（[producer_surface.cpp:67](../../../openharmony/foundation/graphic/graphic_surface/surface/src/producer_surface.cpp#L67)）建 `ProducerSurface` 并 `Init()`，注册到 `SurfaceUtils`。注意本仓里 `Surface::CreateSurfaceAsConsumer` 的调用点主要在相机/媒体（如 `image_effect`、`camera_framework`），RS 主线用的是 `IConsumerSurface::Create`（也会走 `ConsumerSurface`）。
3. **应用侧渲染进 Surface**：分片渲染时 `RSRenderThread::Render` → `RSRenderThreadVisitor::ProcessRootRenderNode`（[rs_render_thread_visitor.cpp:404](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/render_thread/rs_render_thread_visitor.cpp#L404)）：`RSSurfaceExtractor::ExtractRSSurface(ptr)`（:445）→ `rsSurface->RequestFrame(bufferWidth, bufferHeight, uiTimestamp_)`（如 `RSSurfaceOhosRaster::RequestFrame`，[rs_surface_ohos_raster.cpp:39](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/backend/rs_surface_ohos_raster.cpp#L39)）→ 绘制 → `rsSurface->FlushFrame(surfaceFrame, uiTimestamp_)`（[rs_render_thread_visitor.cpp:619](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/render_thread/rs_render_thread_visitor.cpp#L619)）；`RSSurfaceOhosRaster::FlushFrame`（[rs_surface_ohos_raster.cpp:89](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/backend/rs_surface_ohos_raster.cpp#L89)）调用 `producer_->FlushBuffer(...)`，`ProducerSurface::FlushBuffer`（[producer_surface.cpp:530](../../../openharmony/foundation/graphic/graphic_surface/surface/src/producer_surface.cpp#L530)）把 buffer 放进 BufferQueue 并通知消费端。
4. **RS 消费与合成**：Buffer 就绪触发 `RSRenderServiceListener::OnBufferAvailable` → `IncreaseAvailableBuffer` → 必要时 `RSMainThread::Instance()->ForceRefreshForUni()` / `RequestNextVSync`；UniRender 下由 `RSMainThread::Render`→`RSDrawFrame`→`RSUniRenderThread::Render` 消费各 surface 的 buffer，`RSUniRenderProcessor::PostProcess`→`RSUniRenderComposerAdapter::CommitLayers`→`composerClient_->CommitLayers`；`RSComposerClient::CommitLayers`（[rs_composer_client.cpp:67](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/composer/composer_client/pipeline/rs_composer_client.cpp#L67)）等 composer 线程/服务执行，再到 HDI composer 上屏（HDI/显示驱动不在本文范围）。
5. **窗口可见性**：`WindowScene::GoForeground`（[window_scene.cpp:182](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L182)）→ `mainWindow->Show(...)`；`Ability::DoOnForeground` 走 `abilityWindow_->OnPostAbilityForeground` → `windowScene_->GoForeground(sceneFlag)`（[ability_window.cpp:120](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_window.cpp#L120)）；JS Ability 侧 `JsUIAbility::DoOnForeground`（[js_ui_ability.cpp:1324](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L1324)）在 `scene_==nullptr` 时 `DoOnForegroundForSceneIsNull`（:1372）建 scene 并 `GoForeground`（:1366）。应用侧能画帧的条件由 ACE 侧 `PipelineContext::OnShow`（NG [pipeline_context.cpp:6017](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L6017)）→ `window_->OnShow()`（:6022）→ `RosenWindow::OnShow`（[rosen_window.cpp:330](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L330)）→ `rsUIDirector_->GoForeground()` 驱动（`RSUIDirector::GoForeground`，[rs_ui_director.cpp:304](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L304)）；`WindowScene::CreateWindow`（[window_scene.cpp:135](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L135)）用于在已有 main window 下建子窗口（设 `ParentId`、`WindowTag::SUB_WINDOW`），最终也是 `StaticCall::CreateWindow` → `Window::Create`（[window.cpp:79](../../../openharmony/foundation/window/window_manager/wm/src/window.cpp#L79)）。

**关键锚点**：`Window::Create` 的 SceneBoard 分支 `CreateWindowWithSession`（[window.cpp:108](../../../openharmony/foundation/window/window_manager/wm/src/window.cpp#L108)）、`WindowImpl::Show`（[window_impl.cpp:2085](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L2085)）、`WindowSceneSessionImpl::Show`（[window_scene_session_impl.cpp:2453](../../../openharmony/foundation/window/window_manager/wm/src/window_scene_session_impl.cpp#L2453)）、`WindowScene::Init` 内 `CreateWindow`（[window_scene.cpp:72](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L72)）。

**为什么这么设计**

- **BufferQueue 生产者/消费者分离**：Producer 在客户端（或 RS 内部再包装一个 producer），Consumer 在 RS 服务进程，buffer 通过 dma-buf fence 传递（`SyncFence`），避免拷贝；RS 通过异步 listener 知道新帧，不必在绘制侧同步等待。
- **SurfaceNode 的创建放在 RS 服务端**：Surface 本质是 RS 进程里的 BufferQueue，客户端拿到的只是 producer 代理；`CreateNodeAndSurface` 同步 IPC 一次完成「建 RSSurfaceRenderNode + 建 ConsumerSurface + 注册 listener + 把 producer 句柄回传」，避免客户端各自建 queue 再注册。
- **窗口与 SurfaceNode 的耦合在 WMS 层**：WMS 负责窗口层级/位置/生命周期（`WindowScene`/`Session`/`WindowImpl`），ACE 只负责往这个 `RSSurfaceNode` 里画；`RSUIDirector` 是两者之间的黏合：它同时持有 `surfaceNode_`（窗口给的）与 `rootNode_`（ACE 给的），把 RS 树挂到窗口 Surface 下。

**常见误解**

- ❌「`Surface::CreateSurfaceAsConsumer` 是 RS 消费应用内容的主入口」。RS 主线用 `IConsumerSurface::Create`（[rs_render_pipeline_agent.cpp:1532](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline_agent.cpp#L1532)）；`Surface::CreateSurfaceAsConsumer` 更多被相机等媒体模块调用（它内部也是建 `ConsumerSurface`，与 `IConsumerSurface::Create` 同族）。
- ❌「应用进程里也建了一个 ConsumerSurface」。客户端拿到的是 `IBufferProducer`，用 `CreateSurfaceAsProducer` 包装（[rs_client_to_render_connection_proxy.cpp:397](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/transaction/zidl/rs_client_to_render_connection_proxy.cpp#L397)）；真正的 `ConsumerSurface` 在 RS 服务端。
- ❌「`WindowScene::CreateWindow` 是主窗口创建的唯一入口/主入口」。它主要给子窗口用（[window_scene.cpp:141](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L141) 设 `ParentId`）；主窗口是 `WindowScene::Init`（[window_scene.cpp:58](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L58)）里的 `StaticCall::CreateWindow`（[window_scene.cpp:72](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L72)）。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `OnStart` | [ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163) | cpp | FLOW-05 入口；FA PAGE 会在此经 InitFAWindow 创建窗口 |
| 2 | `OnStart` | [ace_ability.cpp:212](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L212) | cpp | AceAbility 入口：建容器/视图、设前端、跑页面 |
| 3 | `CreateView` | [ace_view_ohos.cpp:46](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_view_ohos.cpp#L46) | cpp | 建 AceViewOhos 并创建 ThreadModelImpl（UI/GPU 线程判定） |
| 4 | `CreateContainer` | [ace_ability.cpp:375](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L375) | cpp | FA 路径的 AceContainer 创建调用点 |
| 5 | `CreateContainer` | [ace_container.cpp:1729](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L1729) | cpp | AceContainer 静态工厂：构造 + Initialize + ON_CREATE |
| 6 | `SetViewNew` | [ace_container.cpp:1822](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L1822) | cpp | 建 NG::RosenWindow、Init()、AttachView |
| 7 | `AttachView` | [ace_container.cpp:2937](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L2937) | cpp | 线程装配、初始化前端、创建 PipelineContext、投递 SetupRootElement |
| 8 | `InitializeFrontend` | [ace_container.cpp:691](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L691) | cpp | 按 FrontendType 创建 DeclarativeFrontendNG 与 JSI 引擎 |
| 9 | `GetDeclarativeSharedLibrary` | [ace_container.cpp:279](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_container.cpp#L279) | cpp | 声明式 JS 引擎共享库：libace_engine_declarative_ark.z.so |
| 10 | `OnStart` | [js_ui_ability.cpp:526](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L526) | cpp | Ability 的 JS 侧 OnStart（NAPI 对象与 Want 传递） |
| 11 | `CreateJSContext` | [js_ui_ability.cpp:509](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L509) | cpp | H-ABILITY-TO-RUNTIME 的 from：经 LoadSystemModuleByEngine 调 requireNapi |
| 12 | `LoadSystemModuleByEngine` | [js_runtime.cpp:600](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L600) | cpp | 取全局 requireNapi 并 new 系统模块 |
| 13 | `LoadNativeModule` | [native_module_manager.cpp:1423](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423) | cpp | H-ABILITY-TO-RUNTIME 的 to：NAPI 原生模块加载入口 |
| 14 | `napi_load_module_with_module_request` | [declarative_frontend.cpp:628](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/declarative_frontend.cpp#L628) | cpp | 动态页面/模块加载走 NAPI 模块解析 |
| 15 | `RunPage` | [declarative_frontend_ng.cpp:442](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/ng/declarative_frontend_ng.cpp#L442) | cpp | NG 前端入口：交给 delegate 去加载页面 |
| 16 | `LoadJs` | [jsi_declarative_engine.cpp:2227](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/engine/jsi/jsi_declarative_engine.cpp#L2227) | cpp | 声明式 JS 引擎执行页面 abc |
| 17 | `Create` | [js_column.cpp:44](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/jsview/js_column.cpp#L44) | cpp | ArkTS Column 的 JS 绑定 → ColumnModelNG |
| 18 | `Create` | [column_model_ng.cpp:24](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/pattern/linear_layout/column_model_ng.cpp#L24) | cpp | Model 层建 FrameNode（GetOrCreateFrameNode）并压入 ViewStackProcessor |
| 19 | `JsFinishUpdateFunc` | [js_view.cpp:1963](../../../openharmony/foundation/arkui/ace_engine/frameworks/bridge/declarative_frontend/jsview/js_view.cpp#L1963) | cpp | partial update 收尾：把增量更新交给 UI 线程 |
| 20 | `FinishUpdate` | [view_partial_update_model_ng.cpp:120](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/view_partial_update_model_ng.cpp#L120) | cpp | 增量更新的 Model 实现 |
| 21 | `PipelineContext` | [pipeline_context.cpp:124](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L124) | cpp | 旧管线 PipelineContext 构造（Element/RenderNode 树） |
| 22 | `SetupRootElement` | [pipeline_context.cpp:859](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L859) | cpp | 旧管线建根组件树并 SetRootRenderNode/SetRSRootNode |
| 23 | `PipelineContext` | [pipeline_context.cpp:472](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L472) | cpp | NG 管线构造（FrameNode 树 + taskScheduler_） |
| 24 | `SetupRootElement` | [pipeline_context.cpp:2202](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2202) | cpp | NG 建 ROOT/STAGE FrameNode，SetRootFrameNode→SetRSRootNode |
| 25 | `FrameNode` | [frame_node.cpp:698](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L698) | cpp | FrameNode 构造：RenderContext::Create + InitContext |
| 26 | `Create` | [render_context_creator.cpp:24](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/render_context_creator.cpp#L24) | cpp | Rosen 后端下创建 RosenRenderContext |
| 27 | `InitContext` | [rosen_render_context.cpp:745](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_render_context.cpp#L745) | cpp | 按 root/ContextType 创建 RSRootNode/RSCanvasNode/RSSurfaceNode |
| 28 | `GetOrCreateFrameNode` | [frame_node.cpp:868](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L868) | cpp | ArkTS 组件建/复用 FrameNode |
| 29 | `MarkDirtyNode` | [frame_node.cpp:4028](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L4028) | cpp | 属性变化打脏（property diff / layout / render） |
| 30 | `MarkNeedRender` | [frame_node.cpp:4147](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L4147) | cpp | 向或向上标记渲染脏，到底则 AddDirtyRenderNode |
| 31 | `AddDirtyLayoutNode` | [pipeline_context.cpp:840](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L840) | cpp | 收脏布局节点 + RequestFrame |
| 32 | `AddDirtyRenderNode` | [pipeline_context.cpp:905](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L905) | cpp | 收脏渲染节点 + RequestFrame |
| 33 | `OnVsyncEvent` | [pipeline_base.cpp:812](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_base.cpp#L812) | cpp | Window 回调进入管线的统一入口，虚拟分发 FlushVsync |
| 34 | `FlushVsync` | [pipeline_context.cpp:1292](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L1292) | cpp | NG 整帧入口：build/动画/事件/布局/FlushMessages |
| 35 | `FlushPipelineWithoutAnimation` | [pipeline_context.cpp:2094](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2094) | cpp | NG 无动画同步刷新（build/task/flush modifier/messages/focus） |
| 36 | `FlushPipelineImmediately` | [pipeline_context.cpp:2071](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline_ng/pipeline_context.cpp#L2071) | cpp | 非布局期立即 Flush；布局中则 AddAfterLayoutTask |
| 37 | `FlushVsync` | [pipeline_context.cpp:2081](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L2081) | cpp | 旧管线整帧入口（isSurfaceReady_ 条件） |
| 38 | `FlushPipelineWithoutAnimation` | [pipeline_context.cpp:165](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L165) | cpp | 旧管线无动画刷新（含 FlushRender） |
| 39 | `SetVsyncCallback` | [window.cpp:62](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/window.cpp#L62) | cpp | PipelineBase 把 vsync 回调挂到 Window |
| 40 | `RosenWindow` | [rosen_window.cpp:89](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L89) | cpp | NG Window 适配：vsyncCallback、RSUIDirector、SetUITaskRunner |
| 41 | `RequestFrame` | [rosen_window.cpp:293](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L293) | cpp | 请求 vsync：rsWindow_->RequestVsync(vsyncCallback_) |
| 42 | `FlushTasks` | [rosen_window.cpp:425](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/render/adapter/rosen_window.cpp#L425) | cpp | FlushMessages 的终点：RSUIDirector::SendMessages |
| 43 | `Init` | [rs_ui_director.cpp:87](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L87) | cpp | 分片渲染下启动 RSRenderThread；创建 RSUIContext |
| 44 | `SendMessages` | [rs_ui_director.cpp:773](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L773) | cpp | FlushImplicitTransaction 把命令事务发给客户端 |
| 45 | `GoForeground` | [rs_ui_director.cpp:304](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_ui_director.cpp#L304) | cpp | 前台：唤醒根节点/标记 surface 状态 |
| 46 | `FlushImplicitTransaction` | [rs_transaction_proxy.cpp:154](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/transaction/rs_transaction_proxy.cpp#L154) | cpp | 事务分流：renderThreadClient（分片）/renderPipelineClient（IPC/UniRender） |
| 47 | `Start` | [rs_render_thread.cpp:245](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L245) | cpp | 客户端 RSRenderThread 启动（exit_anchor 语义） |
| 48 | `RenderLoop` | [rs_render_thread.cpp:364](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L364) | cpp | 建 EventRunner/VSyncReceiver，进入事件循环 |
| 49 | `OnVsync` | [rs_render_thread.cpp:426](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L426) | cpp | 有活动窗口则 mainFunc_（ProcessCommands/Animate/Render/SendCommands） |
| 50 | `Render` | [rs_render_thread.cpp:589](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L589) | cpp | 用 RSRenderThreadVisitor 画 RSNode 树到各 Surface |
| 51 | `SendCommands` | [rs_render_thread.cpp:619](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L619) | cpp | RSUIDirector::RecvMessages 处理 RT 命令 |
| 52 | `main` | [main.cpp:30](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/main.cpp#L30) | cpp | render_service 进程入口：优先级、RSRenderService::Init/Run |
| 53 | `Init` | [rs_render_service.cpp:85](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L85) | cpp | 配置、CoreComponents、RenderProcessManager、SAMgr 注册 |
| 54 | `Run` | [rs_render_service.cpp:279](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_service.cpp#L279) | cpp | runner_->Run() 跑服务主事件循环 |
| 55 | `Create` | [rs_render_process_manager.cpp:27](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/rs_render_process_manager.cpp#L27) | cpp | 单进程/多进程模式选择 RSSingle/RSMultiRenderProcessManager |
| 56 | `InitUniRenderThread` | [rs_render_pipeline.cpp:294](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline.cpp#L294) | cpp | 创建并 Start RSUniRenderThread |
| 57 | `Start` | [rs_uni_render_thread.cpp:277](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_thread.cpp#L277) | cpp | RSUniRenderThread 事件循环与 GPU 初始化 |
| 58 | `Render` | [rs_main_thread.cpp:3649](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/main_thread/rs_main_thread.cpp#L3649) | cpp | RS 主线程组织帧：UniRender 或分片渲染 |
| 59 | `PostAndWait` | [rs_draw_frame.cpp:199](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_draw_frame.cpp#L199) | cpp | 主线程把 RenderFrame 投给 UniRender 线程（sync/async/单线程） |
| 60 | `CommitLayers` | [rs_uni_render_composer_adapter.cpp:81](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_uni_render_composer_adapter.cpp#L81) | cpp | UniRender 的合成层提交 |
| 61 | `CreateNodeAndSurface` | [rs_render_pipeline_agent.cpp:1513](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/rs_render_pipeline_agent.cpp#L1513) | cpp | RS 服务端建 RSSurfaceRenderNode + ConsumerSurface + listener |
| 62 | `OnBufferAvailable` | [rs_render_service_listener.cpp:45](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/main_thread/rs_render_service_listener.cpp#L45) | cpp | 消费端收到新 buffer，请求下一次 vsync/刷新 |
| 63 | `CreateSurfaceAsProducer` | [producer_surface.cpp:67](../../../openharmony/foundation/graphic/graphic_surface/surface/src/producer_surface.cpp#L67) | cpp | ProducerSurface 工厂（H-RENDER-TO-SURFACE 的 to） |
| 64 | `CreateSurfaceAsConsumer` | [consumer_surface.cpp:25](../../../openharmony/foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp#L25) | cpp | ConsumerSurface 工厂 |
| 65 | `Create` | [consumer_surface.cpp:35](../../../openharmony/foundation/graphic/graphic_surface/surface/src/consumer_surface.cpp#L35) | cpp | IConsumerSurface::Create（RS 主线实际用的） |
| 66 | `CreateNodeAndSurface` | [rs_render_pipeline_client.cpp:169](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/rs_render_pipeline_client.cpp#L169) | cpp | 客户端经 IPC 请服务端建节点与 surface |
| 67 | `CreateWindow` | [window_scene.cpp:135](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L135) | cpp | 在 main window 下建子窗口 |
| 68 | `GoForeground` | [window_scene.cpp:182](../../../openharmony/foundation/window/window_manager/wm/src/window_scene.cpp#L182) | cpp | 窗口场景到前台：mainWindow->Show |
| 69 | `WindowImpl` | [window_impl.cpp:134](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L134) | cpp | 传统窗口构造：InitRSUIDirector + CreateSurfaceNode |
| 70 | `CreateSurfaceNode` | [window_impl.cpp:195](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L195) | cpp | 应用侧建 RSSurfaceNode（非 SceneBoard 路径） |
| 71 | `CreateSurfaceNode` | [session.cpp:1740](../../../openharmony/foundation/window/window_manager/window_scene/session/host/src/session.cpp#L1740) | cpp | SceneBoard 下 WMS 服务侧建 RSSurfaceNode |
| 72 | `RequestVsync` | [vsync_station.cpp:116](../../../openharmony/foundation/window/window_manager/utils/src/vsync_station.cpp#L116) | cpp | WMS 侧向 RS 申请 vsync 并回投 |
| 73 | `ThreadLoop` | [vsync_generator.cpp:226](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/composer/vsync/src/vsync_generator.cpp#L226) | cpp | vsync 脉冲生成循环 |
| 74 | `NapiSetUIContent` | [window_impl.cpp:713](../../../openharmony/foundation/window/window_manager/wm/src/window_impl.cpp#L713) | cpp | Stage 模型 loadContent 的窗口入口 |
| 75 | `CommonInitialize` | [ui_content_impl.cpp:2510](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L2510) | cpp | UIContent 初始化：建容器/视图、SetViewNew |
| 76 | `CreateContainer` | [ui_content_impl.cpp:2479](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ui_content_impl.cpp#L2479) | cpp | Stage 模型容器创建 |
| 77 | `Create` | [rs_surface_node.cpp:183](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/ui/rs_surface_node.cpp#L183) | cpp | RSSurfaceNode 创建并触发 CreateNodeAndSurface |
| 78 | `Create` | [window.cpp:79](../../../openharmony/foundation/window/window_manager/wm/src/window.cpp#L79) | cpp | Window::Create：SceneBoard 走会话，否则 WindowImpl |
| 79 | `RequireNapi` | [ark_native_engine.cpp:1024](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024) | cpp | 全局 requireNapi 的 C++ 实现，调 LoadNativeModule |
| 80 | `Init` | [ace_forward_compatibility.cpp:54](../../../openharmony/foundation/arkui/ace_engine/interfaces/inner_api/ace/ace_forward_compatibility.cpp#L54) | cpp | 新旧管线与 libace/libace_compatible 选择依据 |
| 81 | `QueryAceNewPipeEnabledStage` | [ace_new_pipe_judgement.cpp:78](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_new_pipe_judgement.cpp#L78) | cpp | Stage 模型 useNewPipe 判定（读 /etc/acenewpipe.config） |
| 82 | `CreateThreadModel` | [thread_model_impl.cpp:21](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/thread_model_impl.cpp#L21) | cpp | 线程模型：UI/GPU 线程与 TaskRunners 装配 |
| 83 | `InitOtherThreads` | [task_executor_impl.cpp:161](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/common/task_executor_impl.cpp#L161) | cpp | 把 ThreadModelImpl 的 ui/io/gpu runner 接到 TaskExecutor |
| 84 | `InitWindow` | [ability_window.cpp:43](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_window.cpp#L43) | cpp | AbilityWindow 初始化 WindowScene（窗口创建） |

（共 84 条锚点，全部由 `verify_anchors.py` 机械校验。）

---

## 5. 多语言/多进程边界说明

**语言边界**

- **ArkTS/TS → C++（JSI/NAPI 两套）**：页面 `.abc` 由 `JsiDeclarativeEngine` 执行；组件调用走 `jsview/js_*.cpp` 绑定（JSI/NAPI 风格），转成 `*ModelNG` 与 `FrameNode` 操作。Ability 侧 `JsUIAbility`/`JsRuntime` 用 NAPI（`napi_env`/`napi_value`）处理 JS 对象、`requireNapi` 与模块加载；`napi` 子仓是两者的 ABI 基座。与 FLOW-07 的分工：本文只用调用点，NAPI 内部（模块注册/`NativeEngine`/`NativeModuleManager` 细节）由 FLOW-07 展开。
- **C++（ACE）→ C++（Rosen/graphic_surface）**：通过 `RSUIDirector`/`RSTransactionProxy`/`RSRenderPipelineClient`/`RSRenderServiceClient` 等 C++ 接口与 `Surface`/`RSNode` 类直接调用；跨仓编译依赖在 `BUILD.gn` 的 `external_deps`（如 `graphic_2d:librender_service_client`、`graphic_surface`）。
- **配置读取**：`/etc/acenewpipe.config`（`AceNewPipeJudgement`）、`/etc/unirender.config`（`RSUniRenderJudgement`）、`/etc/sceneboard.config`（`SceneBoardJudgement`）都是运行期文本/参数；缺产品配置无法判断取值。
- **C/C++ 宏开关**：`NG_BUILD`（[config_ng.gni:19](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/build/config_ng.gni#L19)）、`ENABLE_ROSEN_BACKEND`（[common.gni:196](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/build/common.gni#L196)）、`RS_ENABLE_UNI_RENDER`（由 `graphic_2d_feature_rs_enable_uni_render` 决定，[graphic_config.gni:27](../../../openharmony/foundation/graphic/graphic_2d/graphic_config.gni#L27)）。

**进程边界**

| 进程 | 谁创建 | 入口/锚点 | 职责 | 与谁通信 |
| --- | --- | --- | --- | --- |
| 应用进程（FA UIAbility 等） | appspawn（见 FLOW-02） | `AceAbility::OnStart`（[ace_ability.cpp:212](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L212)）或 Stage 的 `WindowStage.loadContent` 路径 | ArkTS 执行、FrameNode/RSNode 树、UI 线程 Flush、分片渲染时 `RSRenderThread` | 对 WMS：Window/RSUIDirector/SurfaceNode 的 IPC；对 RS：`RSRenderPipelineClient`/`RSRenderPipelineAgent` 的 IPC 与 buffer fence |
| `render_service` 进程 | init（`graphic.cfg` 的 `render_service` 服务，[graphic.cfg:42](../../../openharmony/foundation/graphic/graphic_2d/graphic.cfg#L42)） | [main.cpp:30](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/main/render_server/main.cpp#L30) | 接收命令、RSNode 树、Surface 消费、合成、vsync 服务、HDI composer 提交 | 对应用：RS IPC；对 WMS：窗口/屏幕回调；对 HDI composer：层提交 |
| `render_process`（多进程 RS 模式） | RS 服务进程按配置拉起 | `rs_render_process.cpp` 的 `RSRenderProcess::Init`（本流程未展开） | 托管 `RSRenderPipeline`/渲染线程 | 对 `render_service`：服务-渲染双连接 |
| WMS 进程/组件 | system 进程内或独立服务 | `WindowScene`/`WindowSceneSessionImpl`/`WindowImpl` | 窗口生命周期、层级、`RSSurfaceNode` 创建（SceneBoard 路径）、`VsyncStation` | 应用 `Rosen::Window` 代理；RS 的 screen/vsync 服务 |

**关键跨进程点**

1. 应用 → WMS：`Window::Create`、`Show`、`RequestVsync` 等窗口接口（`WindowSceneSessionImpl`/`WindowImpl` 经 IPC 到 WMS 会话/场景）。
2. 应用 → RS：`RSClientToRenderConnectionProxy::CreateNodeAndSurface`/`CommitTransaction` 等（[rs_client_to_render_connection_proxy.cpp:342](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/transaction/zidl/rs_client_to_render_connection_proxy.cpp#L342)），服务端对应 `RSRenderPipelineAgent`、`RSClientToRenderConnectionStub`。
3. RS ↔ HDI composer：`RSComposerClient::CommitLayers`（[rs_composer_client.cpp:67](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/composer/composer_client/pipeline/rs_composer_client.cpp#L67)）之后；后续显示/HDI 由 FLOW 外的图形显示链路描述。
4. 应用内跨线程：UI 线程 ↔ Platform 线程（Ability 回调常用 `TaskType::PLATFORM`）、UI 线程 ↔ JS 线程（声明式下 `useUIAsJSThread=true`，`jsRunner_==uiRunner_`）、分片渲染下 UI 线程 ↔ `RSRenderThread`（`RSRenderThreadClient::CommitTransaction`，[rs_render_thread_client.cpp:30](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/transaction/rs_render_thread_client.cpp#L30)）；UniRender 下 UI 线程只做 IPC 提交（`RSRenderPipelineClient::CommitTransaction`，[rs_render_pipeline_client.cpp:90](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/rs_render_pipeline_client.cpp#L90)）。
5. RS 进程内：`RSMainThread`（主事件循环）↔ `RSUniRenderThread`（`RSDrawFrame::PostAndWait`，[rs_draw_frame.cpp:199](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service/core/pipeline/render_thread/rs_draw_frame.cpp#L199)）↔ composer 连接。

---

## 6. 跨子系统协作与设计取舍

- **跨仓库链**：`foundation/ability/ability_runtime`（Ability 生命周期、窗口初始化、JS Ability）、`foundation/arkui/ace_engine`（容器/管线/前端/节点树）、`foundation/arkui/napi`（NAPI ABI）、`foundation/window/window_manager`（窗口、窗口场景、vsync 申请站点）、`foundation/graphic/graphic_2d`（Rosen/RS/SurfaceNode/VSync/composer）、`foundation/graphic/graphic_surface`（BufferQueue、Producer/Consumer Surface）。它们不是编译期强耦合，而是靠四类稳定契约连接：① `Rosen::Window`/`RSUIDirector`/`RSSurfaceNode` 的 C++ 接口；② RS 的 IPC（`RSClientToRenderConnection` 等）；③ Surface 的 `IBufferProducer`/`IConsumerSurface` 接口 + `BufferQueue`；④ 运行期配置文件（`acenewpipe.config`/`unirender.config`/`sceneboard.config`）与系统参数（`persist.arkui.libace.og` 等）。
- **取舍 1：同一树两代管线**。旧管线（Element/RenderNode）为了兼容 API<9 的 FA 应用与新应用共用 `libace_compatible`；NG 用 FrameNode + RenderContext 减层。代价是 `useNewPipe` 分支散布在 `AceAbility::OnStart`、`AceContainer::AttachView`、`SetView`/`SetViewNew`、`WindowScene` 等；选择逻辑见 [ace_new_pipe_judgement.cpp:78](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_new_pipe_judgement.cpp#L78)。
- **取舍 2：脏区 vs 整树重绘**。NG 与旧管线都做脏区（`AddDirtyLayoutNode`/`AddDirtyRenderNode` vs `AddDirtyElement`），但 NG 额外用 `PROPERTY_UPDATE_RENDER`/partial update 与 `UITaskScheduler` 切分布局/渲染；换来复杂的状态位（`isLayoutDirtyMarked_`/`isRenderDirtyMarked_`/`isPropertyDiffMarked_`，[frame_node.cpp:4028](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/components_ng/base/frame_node.cpp#L4028) 附近）与多线程安全检查（`CHECK_RUN_ON(UI)`、`IsolatedThread` 日志）。
- **取舍 3：分片渲染 vs UniRender**。分片渲染把渲染线程放在应用进程（`RSRenderThread`），隔离性好、单应用卡顿不影响别人，但每个应用都要加载渲染引擎/持 GPU 资源；UniRender 把渲染集中到 RS 服务进程（`RSMainThread` + `RSUniRenderThread`），省内存、便于统一合成，但 RS 服务进程成为资源/性能热点。由编译宏（默认关闭）+ `/etc/unirender.config` 决定；客户端 `RSUIDirector::Init`、服务端 `RSUniRenderJudgement` 两侧一致读取。
- **取舍 4：同步 IPC 建 Surface vs 异步创建**。`CreateNodeAndSurface` 用 `MessageOption::TF_SYNC`（proxy 的 `SendRequest`，见 [rs_client_to_render_connection_proxy.cpp:342](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_base/src/platform/ohos/transaction/zidl/rs_client_to_render_connection_proxy.cpp#L342) 中 `option.SetFlags(TF_SYNC)`）保证窗口首帧前拿到 Surface；命令（`CommitTransaction`）则异步批量提交，避免每改一次属性一次 IPC。
- **取舍 5：帧调度统一用 `RequestFrame` + `vsync`**。`RequestFrame` 幂等、窗口者（`Window`）决定是否真正向 WMS 申请 vsync；`PipelineBase::RequestFrame` 只做转发，`RosenWindow::RequestFrame` 还检查 `onShow_`/`forceVsync_`（隐藏窗口不白耗电）。代价是 iframe 节流逻辑分散在 `Window`/`RosenWindow`/`RSUIDirector`/`RSRenderThread` 多处状态里。
- **取舍 6：Surface 的 producer 代理**。客户端用 `CreateSurfaceAsProducer(remote producer)` 得到本地 `ProducerSurface`，通过 `BufferQueueProducer` 的代理写 buffer；RS 服务端自己持有 `ConsumerSurface` 与本地 producer（用于释放/监听）。这拉开了「谁拥有 BufferQueue」与「谁在画」的边界：应用只写，RS 只读+合成，qos/fence 由 `SyncFence` 传。
- **与 Lite 版的差异**：`ace_engine_lite` 是另一套实现（`foundation/arkui/ace_engine_lite`），没有 `Rosen`/RS/Surface；本文只写 standard。

---

## 7. 与其他流程的衔接

- **H-ABILITY-TO-RENDER（与 FLOW-05，in）**：FLOW-05 的 `Ability::OnStart`（[ability.cpp:163](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability.cpp#L163)）会先创建窗口（`InitFAWindow` → `AbilityWindow::InitWindow` → `WindowScene::Init`/`CreateWindow`），再调用到本文的 `AceAbility::OnStart`（[ace_ability.cpp:212](../../../openharmony/foundation/arkui/ace_engine/adapter/ohos/entrance/ace_ability.cpp#L212)）；应用窗口的创建由此触发 UI 管线。容器/视图创建与 SetViewNew 见 3.1。
- **H-ABILITY-TO-RUNTIME（与 FLOW-07，out）**：`JsUIAbility::CreateJSContext`（[js_ui_ability.cpp:509](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/ability/native/ability_runtime/js_ui_ability.cpp#L509)）经 `JsRuntime::LoadSystemModuleByEngine`（[js_runtime.cpp:600](../../../openharmony/foundation/ability/ability_runtime/frameworks/native/runtime/js_runtime.cpp#L600)）调用全局 `requireNapi`，`requireNapi` 的 C++ 实现（`ArkNativeEngine::RequireNapi`，[ark_native_engine.cpp:1024](../../../openharmony/foundation/arkui/napi/native_engine/impl/ark/ark_native_engine.cpp#L1024)）落到 `NativeModuleManager::LoadNativeModule`（[native_module_manager.cpp:1423](../../../openharmony/foundation/arkui/napi/module_manager/native_module_manager.cpp#L1423)）；FLOW-07 从这里继续讲模块注册、`napi_env`、ArkNativeEngine 与 `requireNapi` 解析。
- **H-RENDER-TO-SURFACE（FLOW-06 内部，out）**：`RSRenderThread::Start`（[rs_render_thread.cpp:245](../../../openharmony/foundation/graphic/graphic_2d/rosen/modules/render_service_client/core/pipeline/rs_render_thread.cpp#L245)）启动的渲染线程把 RSNode 树画进 `RSSurface`，`RSSurfaceOhosRaster::FlushFrame` 最终调用 `ProducerSurface::FlushBuffer`；`Surface::CreateSurfaceAsProducer`（[producer_surface.cpp:67](../../../openharmony/foundation/graphic/graphic_surface/surface/src/producer_surface.cpp#L67)）则是客户端取得 producer 代理、向 RS 服务端 BufferQueue 写入的边界（见 3.6）。

---

## 8. open_questions

1. **`persist.arkui.libace.og` 默认值的产品覆盖**：`AceForwardCompatibility::Init` 默认 `true`（选 `libace_compatible.z.so`，含旧/NG 双管线），但产品是否会在参数表里置 `false`（改用 `libace.z.so`/`NG_BUILD` 单管线）？本机无产品配置与 out/ 无法核对。
2. **`/etc/acenewpipe.config` 与 `/etc/unirender.config` 的真实内容**：`useNewPipe` 与 UniRender 都受这两个文件（以及 `apiTargetVersion`）影响；本机只有读取逻辑，无文件本身。
3. **`graphic_2d_feature_rs_enable_uni_render` 的产品取值**：`graphic_config.gni` 默认 false；手机/平板产品是否覆盖为 true，决定了 RS 是否走 `RSMainThread`+`RSUniRenderThread` 以及客户端是否启动 `RSRenderThread`。
4. **RS 单进程/多进程配置（`RenderModeConfig` 的 XML 路径与内容）**：默认 `isMultiProcessModeEnabled_=false`（`rs_render_mode_config.h`）；`RSRenderProcessManager::Create` 据此选择 `RSSingleRenderProcessManager`/`RSMultiRenderProcessManager`，但该配置文件的搜索路径与内容未读。
5. **SceneBoard 开关的真实取值**：`SceneBoardJudgement::IsSceneBoardEnabled` 读 `/etc/sceneboard.config`；它决定 `RSSurfaceNode` 是在 WMS 服务侧（`Session::CreateSurfaceNode`）还是应用侧（`WindowImpl::CreateSurfaceNode`）创建，以及 `Window::Create` 走 `CreateWindowWithSession` 还是 `WindowImpl`。
6. **GPU 线程在标准系统是否真的不独立**：本文按 `ThreadModelImpl::CreateThreadModel(useCurrentEventRunner, !usePlatformThread, !GetRosenBackendEnabled())` 推断标准 Rosen 后端下 `hasGpuThread=false`（`gpuRunner=uiRunner`）；但 `gpuRunner_` 还可能在别的初始化路径被赋值，未实机观测线程列表/优先级。
7. **旧管线 `FlushRender` 的绘制细节与 `RSUIDirector` 的交互**：旧管线在 `isSurfaceReady_` 时 `FlushPipelineWithoutAnimation`→`FlushRender`（[pipeline_context.cpp:591](../../../openharmony/foundation/arkui/ace_engine/frameworks/core/pipeline/pipeline_context.cpp#L591)）；其与 `RSNode` 桥接、动画与 `FlushRenderFinish` 未逐行展开。
8. **arkts_frontend/arkoala（ArkTS 1.2）是否在标准产品启用**：目录与 `arkts_frontend.cpp` 存在；`FrontendType::ARK_TS` 在 `AceContainer::InitializeFrontend` 有分支但依赖 `vmType_` 与 `arkTSMode`，本机无法确认运行时是否用它。

---

（锚点与结构已通过 `verify_anchors.py --doc 06` 机械校验。）
