---
doc_id: CONTRACT
title: Flutter OHOS 源码探索流程契约
owner: lead
status: frozen                    # frozen | revised
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
frozen_at: 2026-12-07
revision: 1
---

# 流程梳理契约（01-contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订必须在本文件末尾追加「修订记录」并在
> `03-run-log.md` 留痕。

---

## 一、10 条流程的边界（scope_in / scope_out）

### FLOW-01 工程结构总览与三语言边界地图（`flow-map` → `01-repo-map.md`）

- **scope_in**：仓库顶层布局（`bin/`、`packages/`、`engine/`、`ci/`、`dev/`、`.ci_ohos.yaml`）→
  「上游同构部分 vs 鸿蒙新增部分」的判定方法与实测清单 →
  鸿蒙新增代码的四处落点（`packages/flutter_tools/lib/src/ohos/`、`engine/src/flutter/shell/platform/ohos/`、
  `engine/src/flutter/lib/ui/painting/ohos_*`、`packages/flutter_tools/templates/*/ohos.tmpl`）→
  三语言职责划分（`ets` 应用层 / `cpp` 宿主层 / `dart` 工具与框架层）→
  版本与引擎产物对账（`bin/internal/engine.ohos.version`、`engine.ohos.har.version`、`version`）→
  构建脚本入口（`engine/ohos`、`engine/ohos.bat`、`engine/scripts/ohos.gclient`、`ci/*.sh + ci/scripts/*.sh`）。
- **scope_out**：任何单条流程的内部机制（由 FLOW-02~10 展开）；上游 Flutter 本身的框架原理。
- **entry_anchor**：[`OhosBuilder @ packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32)（作为"鸿蒙新增代码"的锚点样例，非流程入口）
  - **说明**：本流程是**地图型**流程，无严格单入口；entry_anchor 取 `engine/src/flutter/shell/platform/ohos/ohos_main.h`（NAPI 层声明头）。
- **exit_anchor**：[`OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)（工具链侧"鸿蒙是一门平台"的登记点）

### FLOW-02 工具链：`flutter create/build` 的鸿蒙分支（`flow-tool` → `02-tool-build-pipeline.md`）

- **scope_in**：`TargetPlatform.ohos` 在 `packages/flutter_tools/lib/src/build_info.dart` 的登记（`:870`/`:896`）→
  `OhosWorkflow`（[`ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)）与 `OhosDoctor`（`ohos_doctor.dart`，129 行）→
  `OhosSdk`（[`ohos_sdk.dart:105`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L105)）解析鸿蒙 SDK → `OhosBuilder` 抽象（[`ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32)）与两套实现
  （`OhosDartBuilder` [`ohos_builder.dart:66`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L66)「旧版，无自定义 hvigor 插件」/ `OhosHvigorBuilder` [`hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366)；
  分派条件见 [`hvigor_utils.dart:211-220`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211-L220)，以 `hvigorfile.ts`(或 module 的 `include_flutter.ts`) 是否含
  `flutter-hvigor-plugin` 为判据；分派点 [`hvigor.dart:403/:479/:572`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403)）→
  `hvigorwTask`/`assembleHap`/`assembleApp`（[`hvigor.dart:123`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L123)/`:138`/`:167`）→
  `build_system` 的 `OhosAotBundle`（[`targets/ohos.dart:60`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L60)）与 `OhosAssetBundle`（`:266`）→
  `flutter create` 的 4 处 ohos 模板 → 产物落 `build/ohos/`（[`build_info.dart:1029`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L1029)）。
  调用者两处：`BuildHapCommand.runCommand`（[`commands/build_hap.dart:86`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L86)，命令入口）与
  `OhosDevice.startApp` 前的自动构建（[`ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262)，run 入口）。
- **scope_out**：hvigor 自身构建逻辑（外部工具）、设备端安装（FLOW-03）、引擎 AOT 编译细节。
- **entry_anchor**：[`OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)
- **exit_anchor**：[`Future<int> assembleHap @ packages/flutter_tools/lib/src/ohos/hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138)

### FLOW-03 设备：hdc 部署、启动与调试通道（`flow-device` → `03-device-deploy.md`）

- **scope_in**：`OhosDevices`（[`ohos_device_discovery.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L18)，extends `PollingDeviceDiscovery`）→
  `OhosDevice`（[`ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29)）→ `hdc` 命令封装（`hdc_server.dart`，49 行）→
  `installApp`（[`ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391)）与 `_installApp`（`:99`）→ `startApp`（`:212`）→
  `uninstallApp`（`:445`）→ `OhosDevicePortForwarder`（`:503`）与端口转发 → VM Service 连接
  （与上游 `vmservice.dart` 的衔接点）→ `ohos_workflow.dart` 的设备发现条件。
- **scope_out**：HAP 如何构建（FLOW-02）、热重载协议细节（属上游 `flutter` 项目 FLOW-03）。
- **entry_anchor**：[`OhosDevice @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29)
- **exit_anchor**：[`OhosDevicePortForwarder @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:503`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L503)

### FLOW-04 引擎启动：从 libflutter.so 加载到 Shell 创建（`flow-engine-init` → `04-engine-init.md`）

- **scope_in**：ArkTS 侧 `flutter.nativeInit(...)` 调用点（`FlutterNapi.ets:135`）→
  NAPI 导出表（[`library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19)）→ `OhosMain::Init`（[`ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88)）参数解码、`SettingsFromCommandLine`、
  渲染后端选择（`:156-169`）、`g_flutter_main` 静态单例 → `OhosMain::NativeInit`（`:195`）→
  `nativeSpawn`/`nativeSpawnAsync`（[`napi/platform_view_ohos_napi.cpp:755`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L755)/`:3442`）→
  `OHOSShellHolder::Spawn`（[`ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364)）/`SpawnAsync`（`:343`）→
  `Shell::Create`（[`shell/common/shell.cc:179`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L179)）/`Shell::CreateShellOnPlatformThread`（`:209`）/`Shell::Spawn`（`:637`）→
  `TaskRunners` 与平台线程配置 → `OhosMain` 的生命周期（`g_flutter_main` 何时释放）。
- **scope_out**：ArkTS 应用生命周期（FLOW-05）、surface 创建（FLOW-06）、vsync 细节（FLOW-07）。
- **entry_anchor**：[`OhosMain::Init @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88)
- **exit_anchor**：[`Shell::Spawn @ engine/src/flutter/shell/common/shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637)

### FLOW-05 ArkTS 宿主层：UIAbility → XComponent → FlutterView（`flow-arkts-host` → `05-arkts-embedding.md`）

- **scope_in**：`FlutterAbility extends UIAbility`（`FlutterAbility.ets:44`）→
  `FlutterAbilityAndEntryDelegate`（`:46`）与 launch configs →
  `FlutterEngine`（`FlutterEngine.ets:71`）构造（`:112`）与 `destroy`（`:481`）→
  `FlutterNapi`（`FlutterNapi.ets`，1261 行）的 `init`（`:117`）/`spawn`（`:436`）/`spawnAsync`（`:462`）/`preSpawn`（`:488`）→
  `FlutterView`（`FlutterView.ets:288`）与 `FlutterComponent`/`XComponentStruct` →
  `FlutterEngineConnectionRegistry`/`FlutterEngineCache`/`FlutterEngineGroup` →
  平台消息回调（`invokePlatformMessageResponseCallback` `FlutterNapi.ets:356`）→
  引擎复用与预热（`FlutterEnginePreload`）。
- **scope_out**：C++ 内部（FLOW-04/06）、具体插件的行为（FLOW-09）。
- **entry_anchor**：`FlutterAbility @ .../ets/embedding/ohos/FlutterAbility.ets:44`
- **exit_anchor**：`FlutterView @ .../ets/view/FlutterView.ets:288`

### FLOW-06 渲染与上屏：XComponent Surface 到 GPU（`flow-render` → `06-render-and-surface.md`）

- **scope_in**：`ohos_rendering_api` 的三值语义（[`ohos_main.cpp:156-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L169)）→
  **实际分派只有三个分支**（总控已实测，勿写错）：
  - 表面工厂 `OhosSurfaceFactoryImpl::CreateSurface`（[`platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51)）：
    `kSoftware → OHOSSurfaceSoftware`、`kOpenGLES → OhosSurfaceGLSkia`、
    `kImpellerVulkan → OHOSSurfaceVulkanImpeller`，`default → FML_DCHECK(false)`。
  - 上下文工厂 `CreateOHOSContext`（[`platform_view_ohos.cpp:73`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L73)，switch 在 `:77` 起）：
    `kSoftware → OHOSContext`、`kOpenGLES → OhosContextGLSkia`、
    `kImpellerVulkan → OHOSContextVulkanImpeller`。
  - **重要反直觉事实**：`ohos_surface_gl_impeller.*` 与 `ohos_context_gl_impeller.*` 四个文件存在，
    但**没有任何分派点引用它们**（`grep -rn "OHOSSurfaceGLImpeller|OHOSContextGLImpeller"` 在
    非单测代码里 0 命中）。即 **OHOS 上不存在「GL + Impeller」运行时组合**，
    这两套类目前是未被接线的实现（可能为将来预留）。FLOW-06 必须把这个结论写清楚，
    并列入 open_questions 追问「是否有计划接线 / 是否已废弃」。
- 其余 scope_in：`XComponentAdapter`（[`ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116)）的
  `OnSurfaceCreated/Changed/Destroyed`（`:48`/`:49`/`:50`）→
  `PlatformViewOHOS::NotifyCreate`（[`platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147)）→
  `OHOSNativeWindow`（`surface/ohos_native_window.h`）→ `OhosSurfaceFactoryImpl`（[`platform_view_ohos.h:46`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L46)）→
  `OHOSDisplay`（[`ohos_display.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.h#L18)）→ 上屏与 buffer 交换 →
  `ohos_unified_surface`（surface 复用）与 `ohos_snapshot_surface_producer`（截图）。
- **scope_out**：Skia/Impeller 内部光栅化（**本树无 Skia 源码，标 `unverifiable`**）、帧调度（FLOW-07）。
- **entry_anchor**：[`XComponentAdapter @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116)
- **exit_anchor**：[`PlatformViewOHOS::NotifyCreate @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147)

### FLOW-07 Vsync 与帧调度（`flow-vsync` → `07-vsync-and-frame.md`）

- **scope_in**：**注意 vsync 源不在 ArkTS 侧**（此点经过 FLOW-07 实证纠正）：
  真正的 vsync 是 **C++ 直调 NDK** 的 pull 模型 —— `OH_NativeVSync_Create`（[`vsync_waiter_ohos.cpp:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L30)）
  + `OH_NativeVSync_RequestFrameWithMultiCallback`（`:114`）。
  `NativeVsyncChannel`（ArkTS，`NativeVsyncChannel.ets:39`）**只接收 Dart 的 MethodCall**
  （`flutter/nativevsync` 控制面），全程不产生 vsync。故模型是「热路径直连 NDK、冷路径走通道」。
  → `VsyncWaiterOHOS`（[`vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20)）`AwaitVSync`（`.cpp:99`）→
  `OnVsyncFromOHOS`（`:122`）与 `firstCall`（`:24`）→ `UpdateDisplayRefreshRate`（`:53`）与 `GetVsyncPeriod`（`:90`）→
  `OhosVsyncVotingMgr`（`ohos_vsync_voting_mgr.h`）→ 刷新率变化如何影响帧率 →
  与引擎 `Animator::BeginFrame`/`Shell::OnAnimatorBeginFrame` 的衔接 →
  `OHOSDisplay` 的刷新率上报。
- **必查的未接线项（FLOW-07 发现）**：
  1. `SetDvsyncSwitch`（`.cpp:183`）**全树零调用者**；`nativeSetDVsyncSwitch`
     （[`napi/platform_view_ohos_napi.cpp:2980-2991`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2980-L2991)）取到 waiter 后只 `LOGD`，从未调用它
     → DVsync 配置实际不生效。
  2. `OhosVsyncVotingMgr::AttachNativeVsync` 的 key 硬编码 `"VsyncWaiterOHOS"`（`.cpp:37`）
     + `map::insert`（同 key 不覆盖）→ 多引擎下第二个 handle 进不了表。
  3. `VoteVideoValue` 写入 `video_voting_`，但 `VoteFinalFrameRateByPriority` 从不读。
- **scope_out**：触摸输入（FLOW-08）、surface 提交（FLOW-06）。
- **entry_anchor**：[`VsyncWaiterOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20)
- **exit_anchor**：[`VsyncWaiterOHOS::OnVsyncFromOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:122`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L122)

### FLOW-08 输入：触摸/键鼠/轴事件（`flow-input` → `08-input-events.md`）

- **scope_in**：`OH_NativeXComponent` 的输入回调注册与分发（[`ohos_xcomponent_adapter.cpp:329`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L329) 注册
  `callback_.DispatchTouchEvent = DispatchTouchEventCB`，`:252` 的 `DispatchTouchEventCB`，
  `:753` 的 `XComponentBase::OnDispatchTouchEvent`）→ 头文件接口 `OnDispatchTouchEvent`
  （[`ohos_xcomponent_adapter.h:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L51)）/`OnDispatchAxisEvent`（`:52`）/`OnDispatchMouseEvent`（`:55`）→
  **注意三个易混名字**：C++ `OhosTouchProcessor`（[`ohos_touch_processor.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L20)，本流程主干）、
  ArkTS `TouchEventProcessor`（`embedding/ohos/TouchEventProcessor.ets:213`，反方向把 Flutter 手势
  分发给 ArkUI PlatformView，属 FLOW-09）、ArkTS `OhosTouchProcessor`（`embedding/ohos/OhosTouchProcessor.ets:25`，
  仅 66 行，PlatformView 内部控件自用）→
  `OhosTouchProcessor::HandleTouchEvent`（[`ohos_touch_processor.h:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L30)）坐标缩放（`.cpp:69`）与
  `BuildScaledAxisPacket`（`:92`）→ `PointerData::Change` 映射（`:115`/`:130`）与按键映射（`:144`）→
  `PlatformViewOHOS` 的 `DispatchPointerDataPacket` 路径 → 键盘（`KeyboardChannel.ets`/`KeyEventChannel.ets`）→
  鼠标光标（`MouseCursorChannel.ets` + `plugin/mouse/MouseCursorPlugin.ets`）。
- **scope_out**：手势识别与语义（上游框架层，FLOW-10 只给边界）、渲染（FLOW-06）。
- **entry_anchor**：[`OhosTouchProcessor @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L20)
- **exit_anchor**：[`OhosTouchProcessor::BuildScaledAxisPacket @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92)

### FLOW-09 平台通道、插件与外部纹理（`flow-channel` → `09-platform-channels.md`）

- **scope_in**：ArkTS `MethodChannel`/`BasicMessageChannel`/`EventChannel` 家族
  （`plugin/common/`，27 个文件，含 `Sendable*` 变体）→ `BinaryMessenger` →
  `DartExecutor`/`DartMessenger`（`embedding/engine/dart/`）→
  `FlutterNapi` 的消息回调（`invokePlatformMessageResponseCallback` `:356`、
  `invokePlatformMessageEmptyResponseCallback` `:335`）→
  C++ `PlatformMessageHandlerOHOS`（[`platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21)）`HandlePlatformMessage`（`.cpp:19`）→
  `PlatformMessageResponseOHOS`（`platform_message_response_ohos.h`）→
  `PlatformViewOHOSNapi` 的消息下发 → 19 个 system channel（`embedding/engine/systemchannels/`，
  `PlatformChannel.ets`/`AccessibilityChannel.ets`/`TextInputChannel.ets` 等）→
  插件注册（`FlutterPluginRegistry.ets`、`flutter/index.ets` 导出面）→
  外部纹理（`OHOSExternalTextureGL` [`ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25)、`TextureRegistry.ets`）→
  平台视图（`plugin/platform/`，`PlatformViewsController.ets` 1117 行）。
- **scope_out**：具体插件的业务逻辑、上游 `MethodChannel` Dart 侧实现（上游已有）。
- **entry_anchor**：`MethodChannel @ .../ets/plugin/common/MethodChannel.ets`
- **exit_anchor**：[`PlatformMessageHandlerOHOS::HandlePlatformMessage @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L19)

### FLOW-10 无障碍语义树与测试/CI体系（`flow-a11y-test` → `10-accessibility-and-ci.md`）

- **scope_in**：**无障碍**：`PlatformViewOHOS::UpdateSemantics`（[`platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455)）→
  `SemanticsBridge`（[`accessibility/ohos_semantics_bridge.h:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L13)）`UpdateNodeTree`（`.cpp:15`）/
  `UpdateFocusedNode`（`:62`）/`SendSemanticsEvent`（`:97`）/`Announce`（`:51`）/
  `OnTap`（`:52`）/`OnLongPress`（`:53`）/`OnTooltip`（`:54`）→
  `SemanticsNodeExtend`（[`ohos_semantics_node.h:41`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_node.h#L41)）/ `SemanticsTree`（[`ohos_semantics_tree.h:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_tree.h#L17)）→
  `multi_instance_xcomp_accessibility`（多实例/多窗口）→ ArkUI 无障碍接口 `arkui/native_interface_accessibility.h`
  （**系统头文件，本树不可得 → unverifiable**）→ ArkTS 侧 `AccessibilityChannel.ets` 与 `FlutterView` 的无障碍设置。
  **测试/CI**：C++ 单测（`*_unittests.cpp`，实测 25284 行，含 `ohos_semantics_node_unittests.cpp` 2140 行）→
  单测构建目标（[`engine/src/flutter/BUILD.gn:195-196`](../../../flutter_ohos/engine/src/flutter/BUILD.gn#L195-L196)，`is_ohos` 时挂 `flutter_ohos_unittests`）→
  ArkTS 单测（`flutter/src/ohosTest/ets/test/`，实测 27005 行（整个 `ohosTest/` 为 27328 行））与 `OpenHarmonyTestRunner.ets` →
  `ci/`（`compile.sh`/`prepare.sh`/`test.sh`/`ohos_ci_runner.sh`）与 `ci/scripts/`（顶层 37 个脚本）与 `.ci_ohos.yaml`（55 个 step） →
  `dev/integration_tests/*/ohos` 与 `dev/benchmarks/*/ohos` 的真实测试入口。
- **scope_out**：上游 `flutter_test` 框架本身、LUCI 平台配置内部。
- **entry_anchor**：[`PlatformViewOHOS::UpdateSemantics @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455)
- **exit_anchor**：`ci/ohos_ci_runner.sh`（需实测锚点）

---

## 二、冻结的跨流程接口锚点

见 `00-execution-plan.md` §3（同一张表，此处不重复；以该表为准）。
**补充规则**：子 Agent 若发现某 handoff 的 `to` 行号失效，**不要自行改契约**，
在回报中标注「契约行号偏移，实测为 X」，由总控统一修订。

---

## 三、文档 front-matter 与正文骨架

见 `00-execution-plan.md` §4.2 / §4.3 / §4.4。三者效力等同本契约。

---

## 四、路径书写规范（本仓库特有，必须遵守）

1. **一律相对 `source_root`**：`packages/flutter_tools/lib/src/ohos/...`、
   `engine/src/flutter/shell/platform/ohos/...`、`engine/src/flutter/lib/ui/...`。
   禁止绝对路径、禁止 `./` 前缀。
2. **行号用 `:N`**（单个）或 `:N-M`（跨行），不加 `L` 前缀、不加 `#`。
   正文表格里写成 `` `符号 @ 路径:行号` ``。
3. **`.ets` 路径很长**，正文里有两种允许的简写方式：
   - **首次出现必须写全路径**，之后可用 `.../` 省略前缀（仅限 `.ets`）；
   - 或直接用文件名简写（如 [`ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88)、`FlutterView.ets:1154`），
     但**同一段落内必须至少出现一次可唯一定位的全路径或唯一文件名**。
   - **锚点表（第 4 节）里一律写全路径**，不接受任何简写 —— 脚本要机械校验。

   全路径示例：`engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44`
   - `.ets` 根前缀恒为 `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/`。
   - `cpp` 根前缀恒为 `engine/src/flutter/shell/platform/ohos/`。
4. **符号必须带语言后缀**：`FlutterAbility (ets)`、`OhosMain::Init (cpp)`、`OhosBuilder (dart)`。
5. **引擎路径统一前缀 `engine/src/flutter/`**，不要写成 `engine/flutter` 或 `src/flutter`。
6. **`engine/ohos` 是脚本不是目录**：337 字节 bash，转发到
   `engine/src/flutter/attachment/scripts/ohos.py`；Windows 用 `engine/ohos.bat`。
   `engine/scripts/` 下是 gclient 配置（`ohos.gclient`/`rbe.gclient`/`standard.gclient`）。

---

## 五、禁止事项

- 禁止修改 `/home/edwin/SourceCode/flutter_ohos` 下任何文件（只读）。
- 禁止 `git checkout` / `git commit` / `git stash` / `git clean`。
- 禁止尝试编译（无鸿蒙 SDK 接入、无 `bin/cache`、无引擎 `out/`，必然失败且浪费时间）。
- 禁止引用网上博客/官方文档结论作为锚点；一切以本树代码为准。
- 禁止把 `unverifiable` 的内容写成陈述句。
- 禁止只写一侧语言就宣称跨层完成。

---

## 六、修订记录

| 版本 | 日期 | 修订人 | 内容 |
| --- | --- | --- | --- |
| v1 | 2026-12-07 | lead | 首版冻结：10 条流程、12 个 handoff 锚点、三语言文档契约 |
