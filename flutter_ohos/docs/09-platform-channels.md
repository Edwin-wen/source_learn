---
doc_id: FLOW-09
title: 平台通道、插件与外部纹理——字节怎么过 NAPI，纹理怎么共享给 GPU
owner: flow-channel
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "plugin/common/ 全家族：MethodChannel / BasicMessageChannel / EventChannel 三条基础通道 + BackgroundMethodChannel / BackgroundBasicMessageChannel 后台变体"
  - "编解码层：StandardMessageCodec / JSONMessageCodec / StringCodec / BinaryCodec / MessageCodec 接口，以及 StandardMethodCodec / JSONMethodCodec / MethodCodec 的 envelope 语义"
  - "Sendable 变体 11 个文件的存在理由（ArkTS Worker / taskpool 的跨线程对象约束）与 @Sendable 装饰器落点"
  - "消息上行链路：MethodChannel.invokeMethod → BinaryMessenger.send → DartExecutor/DefaultBinaryMessenger → DartMessenger.send → FlutterNapi.dispatchPlatformMessage → nativeDispatchPlatformMessage → PlatformViewOHOS::DispatchPlatformMessage → PlatformMessage 进 Dart"
  - "消息下行链路：PlatformMessageHandlerOHOS::HandlePlatformMessage → PlatformViewOHOSNapi::FlutterViewHandlePlatformMessage → FlutterNapi.handlePlatformMessage → DartMessenger.handleMessageFromDart；以及响应回程 PlatformMessageResponseOHOS::Complete/CompleteEmpty → invokePlatformMessage{Response,EmptyResponse}Callback"
  - "Empty 响应变体的协议层意义（null envelope vs 空 envelope，MissingPluginException 的产生点）"
  - "19 个 systemchannels 文件对应的真实通道清单（13 个用 CHANNEL_NAME 常量 + 4 个内联 + SystemChannel/TestChannel）与方向/编解码/锚点"
  - "鸿蒙增量通道：SplitViewConfigSystemChannel / StatusBarClickChannel / NativeVsyncChannel / DisplayMetricsChannel 解决什么场景，以及 SensitiveContentChannel 的真实跨平台归属"
  - "插件注册：FlutterEngineConnectionRegistry（PluginRegistry + AbilityControlSurface 双实现）的 add/remove/attachToAbility，AbilityAware 与 Android ActivityAware 的对应"
  - "flutter/index.ets 导出面对第三方插件的可见性边界；app/FlutterPluginRegistry.ets 的真实职责（不是 PluginRegistry 实现）"
  - "外部纹理：TextureRegistry（接口）→ FlutterRenderer（实现）→ FlutterNapi → nativeRegisterTexture → PlatformViewOHOS::CreateExternalTexture 的 GL/Vulkan 二选一，以及 OH_NativeImage 生产者 surface 的建立与 frame available 回调"
  - "FLOW-06 三条硬约束在本流程的落点：共用同一个 OHOSContext、RegisterTexture 早于 NotifyCreated、Vulkan/Software 无快照"
  - "平台视图：PlatformViewsController（1117 行）/ PlatformViewWrapper / EmbeddingNodeController / RootDvModeManager 的 DV（DynamicView）承载方式，hybrid composition 的 stub 事实"
  - "大消息的线程与拷贝：Encode 分配、fml::MallocMapping::Copy、napi CreateArrayBuffer 的 memcpy、以及 Worker 路径的 transfer list"
scope_out:
  - "具体业务插件的实现（相机、地图、支付等）一律不谈"
  - "Dart 侧 MethodChannel / BinaryMessenger 的实现（packages/flutter/lib/src/services/*，上游已有），本文只引用它的协议契约（envelope 格式、MissingPluginException 触发条件）"
  - "C++ Shell 内部的 Engine/PlatformConfiguration 与 tonic Dart 绑定细节（FLOW-04）"
  - "XComponent Surface 创建与上屏、OHOSContext 内部构造与 Vulkan 设备探测（FLOW-06）"
  - "vsync 与帧调度、LTPO 投票的 C++ 侧实现（FLOW-07）；本文只讲 NativeVsyncChannel 作为通道的一面"
  - "触摸/键鼠/轴事件的 native 处理细节（FLOW-08）；本文只讲它们走哪条通道、什么方向"
  - "无障碍语义树的 C++ 实现与 OhosSemanticsTree（FLOW-10）；本文只讲 flutter/accessibility 通道的两端锚点与三处签名断裂"
  - "Skia / Impeller 内部：DlImage、EGLImageKHR、TextureVK 的实际采样与光栅化不可读（本树无 Skia 源码）"
entry_anchor: "MethodChannel @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:34"
exit_anchor:  "PlatformMessageHandlerOHOS::HandlePlatformMessage @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-INIT-TO-CHANNEL"
    from: "Shell 就绪：PlatformViewOHOS 构造时以 napi_facade + task_runners_.GetPlatformTaskRunner() 建出平台消息处理器，napi_facade_->SetPlatformTaskRunner 已在 ohos_shell_holder.cpp:258 完成"
    to:   "PlatformMessageHandlerOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21（构造点与唯一实例化点：platform_view_ohos.cpp:116）"
  - peer: FLOW-06
    direction: in
    anchor_id: "H-RENDER-TO-TEXTURE"
    from: "OHOSContext 已按 RenderingApi() 定型（kOpenGLES → OhosContextGLSkia，kImpellerVulkan → OHOSContextVulkanImpeller 并在构造末尾 SetImpellerContext）；外部纹理必须复用同一个 context"
    to:   "OHOSExternalTextureGL @ engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25（Vulkan 侧对应 OHOSExternalTextureVulkan @ ohos_external_texture_vulkan.h:19），二选一发生在 platform_view_ohos.cpp:625"
unverifiable:
  - "无鸿蒙 SDK：napi/native_api.h、native_image/native_image.h、native_window/external_window.h、@ohos.multimedia.image、@kit.ArkTS（worker/taskpool）均不在本树，OH_NativeImage_* / OH_NativeWindow_* / napi_* 的精确语义只能从调用点与单测反推"
  - "无 bin/cache、无 out/、禁止编译：libflutter.so 的实际导出符号表、ArkTS 侧 `import flutter from 'libflutter.so'` 的运行时绑定解析顺序、以及 index.d.ets 与真实 native 表不一致时 tsc 的行为都无法实测"
  - "ArkTS Worker / taskpool 的真实序列化行为：Sendable 对象能否跨 worker、postMessageWithSharedSendable 的 transfer list 是否真的零拷贝、@Sendable 类被裁剪后 module-scope import 是否真的不可用，全部只能按注释与调用点推断"
  - "@ohos.window 隐私模式（setWindowPrivacyMode）的真实能力与返回值不可读：plugin/view/SensitiveContentPlugin.ets 是唯一的消费点，SDK 侧实现不在本树"
  - "所有 *_unittests.cpp（含 ohos_external_texture_vulkan_unittests.cpp 与 platform_view_ohos_napi_unittests.cpp）只作为对外契约的规格说明被引用，未执行任何测试"
  - "FML_CHECK / FML_DCHECK 在 OHOS 的实际运行时表现：前者不 abort（fml/logging.cc:284-290，前批结论），后者在 release 下被编译掉；因此本文多处「不变量」实际只有日志"
open_questions:
  - "派生引擎的平台消息 runner 到底走谁：`PlatformViewOHOSNapi::platform_task_runner_` 全树只有两处出现——声明 napi/platform_view_ohos_napi.h:314 与唯一赋值 napi/platform_view_ohos_napi.cpp:2103，**没有任何读取点**，是纯 write-only 字段。而派生引擎的 PlatformMessageHandlerOHOS 是在 PlatformViewOHOS 构造（platform_view_ohos.cpp:116-118）里用 `task_runners_.GetPlatformTaskRunner()` 建的，该 runner 来自 Shell::Spawn 传下去的 `task_runners_`（shell.cc:659 → CreateWithSnapshot），即**父引擎的 runners 被派生引擎共用**。所以结论是：派生引擎的消息回传走父引擎的 platform runner，与第二个构造函数（ohos_shell_holder.cpp:296）漏掉的 `SetPlatformTaskRunner` **当前无因果关系**，不是缺陷。但它是明确的潜在陷阱：一旦有人开始读 `platform_task_runner_` 去 PostTask，派生引擎会拿到空 RefPtr。是否应该在第二个构造函数补齐，或干脆删掉这个字段？"
  - "合并 UI/Platform 线程的可观测后果：`merged_platform_ui_thread` 默认 kEnabled（common/settings.h:388），ohos_shell_holder.cpp:223-228 令 ui_runner == platform_runner，于是 ArkUI 主线程 == Flutter platform thread == UI thread 是同一个线程。Shell::OnEngineHandlePlatformMessage 在 UI 线程被调（shell.cc:1412-1415 的 DCHECK），PlatformMessageHandlerOHOS::HandlePlatformMessage 再 PostTask 到同一个 runner（platform_message_handler_ohos.cpp:27）——等于原地排队。后果是**任何一个 ArkTS 通道 handler 阻塞都会同时冻结 ArkUI 与 Dart UI/raster 投递**；而 Android 上 handler 默认跑在主线程、UI 线程是另一个线程，两者可并行。这个差异是有意为之（省一次跨线程切换）还是代价被低估了？"
  - "`DoesHandlePlatformMessageOnPlatformThread()` 返回 true（platform_message_handler_ohos.h:27-29）在合并线程下是恒真命题；若将来把 merged_platform_ui_thread 关掉（ohos_shell_holder.cpp:162-165 支持），该函数的语义会变成立即出错：HandlePlatformMessage 里的 PostTask 会从「同线程」变成真实跨线程，而 `route_messages_through_platform_thread_` 逻辑（shell.cc:1423-1425）会因此被短路。有没有测试覆盖非合并模式？"
  - "NAPI 导出表重复注册 `nativeSetFontWeightScale`（library_loader.cpp:160 与 :203，78 条目 / 77 唯一名）：两条 DECLARE_NAPI_FUNCTION 指向**同一个函数指针** `flutter::PlatformViewOHOSNapi::nativeSetFontWeightScale`，所以「后注册覆盖先注册」与「先注册保留」在行为上完全等价，判为**无害**；`sizeof(desc)/sizeof(desc[0])` 只用于 napi_define_properties 的条目数（:245），没有任何代码依赖 77 这个数字。真正需要确认的是 Node-API 对同名属性重复定义会不会返回错误码而被忽略——napi_define_properties 的返回值在此处未检查，若返回 napi_invalid_arg，整张表是否会部分失效？"
  - "上游派给的线索里「与纹理相关的 5 个 native 方法实现了但没声明」经实测**只成立 1 个**：`nativeRegisterTexture`（index.d.ets:319）、`nativeUnregisterTexture`（:286）、`nativeGetTextureWindowId`（:329）、`nativeSetExternalNativeImage`（:348）都在 index.d.ets 里**有**声明；13 项「实现了没声明」中唯一的纹理相关项是 `nativeMarkTextureFrameAvailable`（library_loader.cpp:144 注册，platform_view_ohos_napi.cpp:1928 实现）。而它在全部 .ets 里**零调用点**（`grep -rn 'flutter.nativeMarkTextureFrameAvailable'` 无命中）。那么这个导出是给谁用的？只能是「直接 import libflutter.so 的越轨代码」或将来预留。是否应当补声明或删除？"
  - "谁在触发纹理的 frame available：ArkTS 侧完全没有 `markTextureFrameAvailable` 的任何调用；真实链路是 C++ 内部——OH_NativeImage_SetOnFrameAvailableListener 注册 `PlatformViewOHOS::OnNativeImageFrameAvailable`（ohos_external_texture.cpp:109-110 / platform_view_ohos.cpp:620），回调再 PostTask 到 platform runner 后调 `MarkTextureFrameAvailable`（platform_view_ohos.cpp:710）。也就是说 ArkTS 插件**不需要**也不**应该**自己调 mark。那 nativeMarkTextureFrameAvailable 存在的历史原因是什么（对齐 Android 的 FlutterJNI.markTextureFrameAvailable？）"
  - "三处签名断裂的复核结论：(a) `nativeSetAccessibilityFeatures` 的 index.d.ets 声明是 `(accessibilityFeatureFlags, responseId)`（index.d.ets:470），ets 调用也只传 2 参（FlutterNapi.ets:663-665），而 cpp 把 args[0] 读成 shell_holder、args[1] 读成 flags（platform_view_ohos_napi.cpp:1399/1407）——**同一个 int64 被当成两种含义**，flags 实际收到的是 responseId，shell_holder 收到的是 flags（随后被 `OHOS_SHELL_HOLDER` 宏 reinterpret_cast 成指针但从未解引用，故不崩）。这是明确的 bug 还是「argv 约定本来就要自己前置 shellHolderId」？对照 Android 的同名 JNI 路径看不出结论。(b) `FlutterNapi.nativeNotifyLowMemoryWarning` 是空方法体（FlutterNapi.ets:224-226），但它的 public 包装 `notifyLowMemoryWarning()`（:259-266）调的是这个空方法而不是 `flutter.nativeNotifyLowMemoryWarning`，于是 flutter/ability 的 onLowMemory 里那条 `notifyLowMemoryWarning()`（FlutterAbilityAndEntryDelegate.ets:365）**不会到 native**；真正生效的只有同一行的 `SystemChannel.sendMemoryPressureWarning()`。(c) `nativeDispatchSemanticsAction` 空体（FlutterNapi.ets:705-706）且不在导出表，因此 `AccessibilityChannel.dispatchSemanticsAction`（:126-129）全程静默丢弃。三处是否都在已知缺陷清单里？"
  - "`app/FlutterPluginRegistry.ets` 名字叫 Registry 但**不是** PluginRegistry 的实现：它只持有 PlatformViewsController 与 FlutterView/Context，暴露 attach/detach/destroy/onPreEngineRestart（:36/:45/:56/:64），全树没有任何地方 import 它。真正的插件注册表是 embedding/engine/FlutterEngineConnectionRegistry.ets（:41 `implements PluginRegistry, AbilityControlSurface`）。这个同名类为什么还留在 flutter/index.ets 的导出面里（index.ets:4）？会不会误导第三方插件作者？"
  - "`RootDvModeManager`（plugin/platform/RootDvModelManager.ets:20）是一个静态单例 Stack 容器，但全树除了它自己没有任何引用；PlatformViewsController 自建 `rootDVModel`（:115-116）并由 FlutterView 取用（FlutterView.ets:955），走的是完全另一条路。所以 RootDvModeManager 是死代码。它原本要解决的「全局根容器」问题是被 rootDVModel 取代了，还是永远没接线？"
  - "hybrid composition 在 OHOS 上是显式 stub：`createForPlatformViewLayer`（PlatformViewsController.ets:134）最后调 `configureForHybridComposition`（:809-813），后者函数体只有一行 Log 加注释「This path is not implemented yet on OHOS」。这意味着 Dart 侧 `PlatformViewLink`/`AndroidView` 风格的 displayMode 在鸿蒙上完全不可用，只有 `TextureLayer` 一条路。是永久不支持还是待办？"
  - "`flutter/status_bar` 的跨平台归属存疑：framework 注释声称「receiving status bar related events from iOS and OHOS」（packages/flutter/lib/src/services/system_channels.dart:192-199），但本树 iOS 侧对 `status_bar` / `handleScrollToTop` **零命中**，iOS 的「点状态栏回顶」是在 FlutterViewController.mm:575 直接发两次假触摸实现的；Android 侧同样零命中。所以该通道在本树里只有 OHOS 实现。是 framework 注释写错，还是 iOS 的实现随版本迁移了？"
  - "`SensitiveContentChannel` 并非鸿蒙特有：Android 侧存在 engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SensitiveContentChannel.java（通道名同为 flutter/sensitivecontent，见 :147），git 溯源到 `6c15c4587f3 [Android] Implement setting sensitive content, take 2 (#167815)`；OHOS 版是后续适配（`afee5f1f91a 【oh-3.35.7-dev】SensitiveContentChannel适配`）。真正 OHOS-only 的是 SplitViewConfigSystemChannel / StatusBarClickChannel / NativeVsyncChannel / DisplayMetricsChannel 四个。上游线索需要据此修正。"
  - "systemchannels 目录不是 19 个「真实通道里的 17 个」：实测 19 个 .ets 全部都会构造通道，`SystemChannel.ets:32` 建的是 `flutter/system`（JSONMessageCodec，与 Android SystemChannel.java:23 完全同名同码，是 memoryPressure 通道），`TestChannel.ets:26` 建的是 `flutter/test`（JSONMessageCodec + 回显 handler）；两者都**不是**基类/空壳。另有两个不落在本目录的通道：`flutter/isolate`（DartExecutor 构造里 setMessageHandler，DartExecutor.ets:63）与缓冲控制通道 `dev.flutter/channel-buffers`（BasicMessageChannel.CHANNEL_BUFFERS_CHANNEL @ BasicMessageChannel.ets:35，由 MessageChannelUtils.resizeChannelBuffer 发送）。本文按 19 个覆盖，契约里的 17 需订正。"
  - "`plugin/common/` 实测 **28** 个 .ets（不是 27）：`Any.ets` 是被额外计入的那一个（8 行，只做 `export default Any` 类型别名）。Sendable* 恰好 11 个，与线索一致。"
  - "外部纹理的 `flutter/test` 与 `dev.flutter/channel-buffers` 在 ets 侧都无 handler 侧消费（前者只有回显），后者 Dart 侧 `resizeChannelBuffer` 的实现在 packages/flutter/lib 里，但 OHOS 的 `MessageChannelUtils.resizeChannelBuffer`（util/MessageChannelUtils.ets:21-24）发的是 `resize\r<channel>\r<size>` 这段自定义文本格式——Dart 侧期望的是同样格式吗？本树无法验证，属跨语言协议一致性风险。"
---

## 1. 一句话总览

ArkTS 侧的 `MethodChannel.invokeMethod` 先把 `MethodCall` 编成一段 `ArrayBuffer`，交给 `BinaryMessenger`；`DartExecutor` 内层的 `DartMessenger` 把它连同一个自增 `replyId` 交给 `FlutterNapi.dispatchPlatformMessage`，后者调 `nativeDispatchPlatformMessage`（NAPI 导出表里的一个 `napi_value` 函数）——**C++ 在这里把 ArkTS 堆里的字节 `memcpy` 进 `fml::MallocMapping`，从此 ArkTS 的 `ArrayBuffer` 与 Dart 的 `ByteData` 再无关系**；`PlatformMessage` 经 `Shell::OnPlatformViewDispatchPlatformMessage` 被 `RunNowAndFlushMessages` 投到 UI 线程，最终由 `PlatformConfiguration::DispatchPlatformMessage` 再拷一次进 Dart 堆。回程走另一条路：Dart 的响应在 UI 线程被 `PlatformMessageHandlerOHOS::HandlePlatformMessage` 记进 `pending_responses_` 表，然后 PostTask 到 platform 线程，用 `fml::napi::CreateArrayBuffer` 把 C++ 的 mapping 再 `memcpy` 回一个新的 ArkTS `ArrayBuffer`，`InvokeJsMethod(..., "handlePlatformMessageResponse", ...)` 打回 `FlutterNapi`。

外部纹理是同一套 NAPI 门面的另一半：ArkTS 只说「给我一个 textureId 对应的生产者 surface」，C++ 用 `OH_NativeImage_Create` + `OH_NativeImage_AcquireNativeWindow` 造出 `OHNativeWindow*`，再把 `surfaceId` 与 window 指针回传给 ArkTS；ArkTS 侧把这个 surface 当成一个普通的「画画的地方」，而 Flutter 在 raster 线程上通过 EGLImage（GL）或 `OHBTextureSourceVK`（Vulkan）**零拷贝**地把同一块 `OH_NativeBuffer` 变成 GPU 纹理。这里唯一的硬约束是：纹理必须和渲染用的是**同一个 `OHOSContext`**，否则 GL 的 `eglCreateImageKHR` 或 Vulkan 的 `ContextVK` 会指向另一个 GPU 世界。

---

## 2. 时序图

### 2.1 上行：ArkTS → Dart（`invokeMethod` 的字节怎么过 NAPI）

```mermaid
sequenceDiagram
    autonumber
    participant PLG as 插件代码 (ets)
    participant MC as MethodChannel (ets)
    participant DXM as DartMessenger (ets)
    participant FN as FlutterNapi (ets)
    participant NAPI as PlatformViewOHOSNapi (cpp)
    participant PV as PlatformViewOHOS (cpp)
    participant SH as Shell (cpp)
    participant PC as PlatformConfiguration (cpp)
    participant DART as Dart isolate

    PLG->>MC: invokeMethod(method, args, callback)
    MC->>MC: codec.encodeMethodCall(new MethodCall(...))
    Note over MC: StandardMethodCodec.encodeMethodCall (ets:45)<br/>StandardMessageCodec.encodeMessage (ets:71)<br/>ByteBuffer 起始 1024 字节，checkWriteCapacity 1.5x 扩容
    MC->>DXM: messenger.send(name, ArrayBuffer, IncomingResultHandler)
    Note over DXM: DartMessenger.send (ets:107)<br/>replyId = nextReplyId++；callback 存 pendingReplies
    alt message == null
        DXM->>FN: dispatchEmptyPlatformMessage(channel, replyId)
        FN->>NAPI: flutter.nativeDispatchEmptyPlatformMessage
        NAPI->>PV: DispatchEmptyPlatformMessage(name, responseId)
    else message != null
        DXM->>FN: dispatchPlatformMessage(channel, message, byteLength, replyId)
        FN->>NAPI: flutter.nativeDispatchPlatformMessage (ets:313 → cpp:128)
        Note over NAPI: fml::napi::GetArrayBuffer 只拿到指针与长度<br/>不拷贝，指针生命周期到本次调用结束
        NAPI->>PV: DispatchPlatformMessage(name, ptr, len, responseId)
    end
    Note over PV: fml::MallocMapping::Copy(ptr, len) (cpp:401)<br/>★ 第 1 次拷贝：ArkTS 堆 → C++ malloc
    PV->>PV: HandleLifecyclePlatformMessage 旁路拦截 flutter/lifecycle (cpp:1017)
    PV->>PV: new PlatformMessageResponseOHOS(replyId, napi, platform_runner) (cpp:405)
    PV->>SH: PlatformView::DispatchPlatformMessage (cpp:408)
    SH->>SH: OnPlatformViewDispatchPlatformMessage (shell.cc:1127)<br/>debug 下检查是否在 platform 线程
    SH->>PC: RunNowAndFlushMessages(UITaskRunner, ...) (shell.cc:1156)
    Note over SH,PC: OHOS 合并 UI/Platform 线程 ⇒ ui_runner == platform_runner<br/>实际是「原地执行 + 补一个空任务冲刷 microtask」
    PC->>PC: ToByteData(message->data()) (platform_configuration.cc:29)
    Note over PC: tonic::DartByteData::Create ⇒ ★ 第 2 次拷贝：C++ malloc → Dart 堆
    PC->>DART: DartInvoke(dispatch_platform_message_, channel, data, responseId)
```

### 2.2 下行：Dart → ArkTS，以及响应回程（`Complete` / `CompleteEmpty`）

```mermaid
sequenceDiagram
    autonumber
    participant DART as Dart isolate
    participant SH as Shell (cpp)
    participant PMH as PlatformMessageHandlerOHOS (cpp)
    participant PVN as PlatformViewOHOSNapi (cpp)
    participant FN as FlutterNapi (ets)
    participant DXM as DartMessenger (ets)
    participant H as 通道 handler (ets)
    participant PMR as PlatformMessageResponseOHOS (cpp)

    Note over DART,H: A. Dart 发起一次平台调用
    DART->>SH: PlatformConfiguration 把 message 交给 Engine::Delegate
    SH->>SH: OnEngineHandlePlatformMessage (shell.cc:1412)<br/>DCHECK 当前在 UI 线程
    SH->>PMH: HandlePlatformMessage(unique_ptr<PlatformMessage>) (cpp:19)
    PMH->>PMH: response_id = next_response_id_.fetch_add(1)
    PMH->>PMH: pending_responses_[response_id] = message->response()  ← 持锁
    PMH->>PMH: platform_task_runner_->PostTask(...) (cpp:27)
    Note over PMH: 合并线程下这个 PostTask 就是「同线程排队」<br/>非合并线程下才是真跨线程
    PMH->>PVN: FlutterViewHandlePlatformMessage(response_id, message) (cpp:338)
    PVN->>PVN: napi_open_handle_scope
    PVN->>PVN: napi_create_string_utf8(channel)<br/>fml::napi::CreateArrayBuffer(data) ← ★ memcpy 回 ArkTS 堆
    PVN->>FN: InvokeJsMethod(ref_napi_obj_, "handlePlatformMessage", 4) (cpp:386)
    FN->>FN: handlePlatformMessage(channel, message, replyId, messageData) (ets:540)
    alt readyForHandleMessage == false（预热中）
        FN->>FN: pendingMessages.push(...)<br/>等 onFirstFrame → processPendingMessages (ets:568)
    else 就绪
        FN->>DXM: platformMessageHandler.handleMessageFromDart (ets:166)
        DXM->>DXM: 查 messageHandlers；有 taskQueue 走异步，否则同步
        DXM->>H: handler.onMessage(message, new Reply(flutterNapi, replyId))
        H-->>DXM: reply.reply(encodedArrayBuffer) 或 reply.reply(null)
    end

    Note over DART,H: B. 响应回程：两条互斥的 NAPI 路径
    DXM->>FN: Reply.reply() (ets:270)
    alt reply != null
        FN->>PVN: flutter.nativeInvokePlatformMessageResponseCallback<br/>(ets:356 → cpp:240)
        PVN->>PVN: GetArrayBuffer + MallocMapping::Copy(ptr, position) (cpp:281)
        PVN->>PMH: InvokePlatformMessageResponseCallback(id, mapping) (cpp:35)
        PMH->>PMR: message_response->Complete(std::move(mapping)) (cpp:54)
        PMR->>SH: PostTask 到 platform runner (cpp:27)
        SH->>FN: FlutterViewHandlePlatformMessageResponse(id, data) (cpp:308)
        FN->>DXM: handlePlatformMessageResponse(id, reply) (ets:526)
        DXM->>DXM: pendingReplies.delete(id) → callback.reply(reply) (ets:182)
    else reply == null
        FN->>PVN: flutter.nativeInvokePlatformMessageEmptyResponseCallback<br/>(ets:335 → cpp:206)
        PVN->>PMH: InvokePlatformMessageEmptyResponseCallback(id) (cpp:57)
        PMH->>PMR: message_response->CompleteEmpty() (cpp:72)
        PMR->>FN: FlutterViewHandlePlatformMessageResponse(id, nullptr) (cpp:41)
        Note over FN: callbackParam[1] = NULL ⇒ ArkTS 收到 null 而不是空 buffer
    end
    Note over PMH: 两条路径都在 pending_responses_ 里 find + erase<br/>找不到就静默 return（幂等，防重复 Complete）
```

---

## 3. 分阶段正文

### 3.1 阶段 A：通道家族分类——`plugin/common/` 的 28 个文件怎么分工

**做什么**　`plugin/common/` 实测 **28** 个 `.ets`（契约写 27，`Any.ets` 是第 28 个，8 行，只有 `export default Any`）。按职责分四层：

| 层 | 文件 | 职责 |
|---|---|---|
| 基础通道 | `MethodChannel.ets`（239 行）、`BasicMessageChannel.ets`（201 行）、`EventChannel.ets`（336 行） | 三种语义：方法调用（有 method 名 + envelope）、裸消息（任意编解码）、事件流（onListen/onCancel 双向） |
| 后台变体 | `BackgroundMethodChannel.ets`（195 行）、`BackgroundBasicMessageChannel.ets`（165 行） | 同上，但 handler 与 codec 都换成 Sendable 版本，可跑在 Worker/taskpool |
| 消息传递 | `BinaryMessenger.ets`（197 行，只有接口 + TaskQueue/TaskQueueOptions/TaskPriority） | 通道的宿主契约：send / setMessageHandler / makeBackgroundTaskQueue |
| 编解码 | `MessageCodec.ets`、`StandardMessageCodec.ets`、`JSONMessageCodec.ets`、`StringCodec.ets`、`BinaryCodec.ets`、`MethodCodec.ets`、`StandardMethodCodec.ets`、`JSONMethodCodec.ets` | 5 个 MessageCodec 实现 + 2 个 MethodCodec 实现（MethodCodec 的 envelope 就是「再包一层 MethodCodec 私有格式」） |
| 值类型 | `Any.ets`、`MethodCall.ets`、`FlutterException.ets` | 类型别名、method+args 载体、错误载体 |
| **Sendable 变体 11 个** | `Sendable{Binary,Standard,JSON,String}MessageCodec` / `Sendable{Standard,JSON}MethodCodec` / `Sendable{Binary,Method}Codec(接口)` / `SendableBinaryMessageHandler` / `SendableMessageHandler` / `SendableMethodCallHandler` | 见下 |

Sendable 11 个拆开是：4 个可实例化的编解码器（`SendableBinaryCodec.ets:27`、`SendableStandardMessageCodec.ets:64`、`SendableJSONMessageCodec.ets:35`、`SendableStringCodec.ets:25`）+ 2 个 MethodCodec（`SendableStandardMethodCodec.ets:31`、`SendableJSONMethodCodec.ets:30`）+ 2 个接口（`SendableMessageCodec.ets:19`、`SendableMethodCodec.ets:25`）+ 3 个 handler 接口（`SendableBinaryMessageHandler.ets:15`、`SendableMessageHandler.ets:16`、`SendableMethodCallHandler.ets:17`）。

**关键锚点**
- `MethodChannel` 类与三个方法：`engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:34`（类）、`:62`（`invokeMethod`）、`:78`（`setMethodCallHandler`）
- 两个内部 handler：`IncomingResultHandler @ .../MethodChannel.ets:152`（收 Dart 的响应，`reply(null)` 走 `notImplemented()`）、`IncomingMethodCallHandler @ .../MethodChannel.ets:195`（收 Dart 的调用，`notImplemented` 时 `reply.reply(null)`）
- 编解码：`StandardMessageCodec @ .../StandardMessageCodec.ets:61` / `encodeMessage @ :71`；`StandardMethodCodec.encodeMethodCall @ .../StandardMethodCodec.ets:45`；`MessageCodec @ .../MessageCodec.ets:15`
- 缓冲扩容：`ByteBuffer.checkWriteCapacity @ .../util/ByteBuffer.ets:107`（1.5x 或 +slen+512）；`ByteBuffer.buffer @ :78` 用 `slice(0, mByteOffset)` 截断——**这一步一定产生新 ArrayBuffer**

**为什么这么设计**　把「通道语义」与「字节搬运」彻底解耦：`MethodChannel` 完全不知道 NAPI 存在，它只依赖 `BinaryMessenger` 接口；`BinaryMessenger` 的 OHOS 唯一实现是 `DartMessenger`（`.../embedding/engine/dart/DartMessenger.ets:36`），它才持有 `FlutterNapi`。好处是插件作者可以自己实现一个 `BinaryMessenger`（比如 mock、或纯 ArkTS 的本地总线）而不碰 native。`DartExecutor` 自己也 `implements BinaryMessenger`（`.../dart/DartExecutor.ets:41`），把 `send`/`setMessageHandler` 直接转发给内层 `DefaultBinaryMessenger @ :351`，所以「通道构造参数到底是 DartExecutor 还是 BinaryMessenger」在类型上都成立——这也是为什么三个 systemchannels 文件签名不一致（`AccessibilityChannel` 收 `DartExecutor`，`StatusBarClickChannel` 收 `BinaryMessenger`）。

**常见误解**
1. ❌「通道名相同就能互通」——错。同名通道会**互相覆盖 handler**：`DartMessenger.setMessageHandler` 是 `Map.set`，后注册者赢（`.../DartMessenger.ets:98`），而 `MethodChannel.setMethodCallHandler(null)` 会 `delete`。
2. ❌「`plugin/common` 里都是通用逻辑」——`Sendable*` 与 `TaskQueue/TaskPriority` 是鸿蒙独有（Android 的 `BinaryMessenger.TaskQueueOptions` 只有一个 `isSerial` 字段，见 [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/BinaryMessenger.java:40-59`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/BinaryMessenger.java#L40-L59)，没有 priority、没有 singleThread）。详见 3.2。
3. ❌「`EventChannel` 用的是 MethodChannel」——它是 `BinaryMessenger` + `MethodCodec` 直接手搓信封（`.../EventChannel.ets:268` 发成功信封、`:287` 发 null 表示 endOfStream），不建 MethodChannel 对象。
4. ⚠️ `BasicMessageChannel` 还偷偷开了一条全局控制通道：`CHANNEL_BUFFERS_CHANNEL = "dev.flutter/channel-buffers"`（`:35`），`resizeChannelBuffer` 就往这里发。

### 3.2 阶段 B：Sendable 为什么存在——ArkTS 的跨线程对象约束

**做什么**　鸿蒙的并发模型是 **Worker（actor 式线程）+ taskpool（任务池）**，二者与 Dart isolate 的最大区别是：**普通 ArkTS 对象不能跨线程共享**，跨线程传消息要么深拷贝（结构化克隆），要么传「标注为 Sendable 的对象 + 可转移的 ArrayBuffer」。`Sendable` 是 ArkTS 的关键字级约束：只有 `@Sendable` 装饰的 **class** 或 `extends lang.ISendable` 的 **interface** 才能被放进 `postMessage`/`taskpool.execute` 的参数里，且其字段必须递归 Sendable。

这就是 11 个 Sendable 变体的全部理由——它们不是「另一套 API」，而是**同一套 API 在跨线程约束下的影子副本**：

- **接口层**：`SendableBinaryMessageHandler extends ISendable`（`.../SendableBinaryMessageHandler.ets:15`，`ISendable` 来自 `import { lang } from '@kit.ArkTS'`），`SendableMethodCallHandler @ :17`，`SendableMessageHandler @ :16`
- **实现层**：`IncomingSendableMethodCallHandler` 被显式标 `@Sendable`（`.../BackgroundMethodChannel.ets:151`），因为它要作为参数被扔进 Worker
- **编解码层**：`SendableStandardMessageCodec` 被标 `@Sendable`（`.../SendableStandardMessageCodec.ets:63`），比 `StandardMessageCodec` 少了一处「循环引用检测」（非 Sendable 版在 `.../StandardMessageCodec.ets:243` 有 `throw new Error("Circular reference detected (HashMap)")`，Sendable 版没有）——因为 Sendable 图本身不允许环
- **一个真实的坑**：`@Sendable` 类的 **module-scope import 在 Worker 里不可见**，所以 `IncomingSendableMethodCallHandler.onMessage` 的 catch 块里不能 `instanceof FlutterException`，只能鸭子类型取 `e.message` / `e.stack`（`.../BackgroundMethodChannel.ets:186-194` 的注释与实现就是这么写的）

**关键锚点**
- `SendableBinaryMessageHandler @ .../plugin/common/SendableBinaryMessageHandler.ets:15`、`SendableMethodCodec @ .../SendableMethodCodec.ets:25`、`SendableStandardMessageCodec @ .../SendableStandardMessageCodec.ets:63`
- `BackgroundMethodChannel @ .../BackgroundMethodChannel.ets:33`、`IncomingSendableMethodCallHandler(@Sendable) @ .../BackgroundMethodChannel.ets:152`
- 三档 TaskQueue 的真实实现：`ConcurrentTaskQueue @ .../DartMessenger.ets:340`（`taskpool.execute` 并发）、`SerialTaskQueueWithTaskPool @ :411`（自己的 `Queue<Runnable>` 串行化 taskpool）、`SerialTaskQueueWithWorker @ :374`（`new worker.ThreadWorker('../workers/PlatformChannelWorker.ets')`）
- 零拷贝点：`postMessageWithSharedSendable(taskState, [taskState.message]) @ .../DartMessenger.ets:403`（第二个参数是 transfer list，转移所有权）；Worker 侧回程 `workerPort.postMessage(result, [result]) @ .../workers/PlatformChannelWorker.ets:30`

**为什么这么设计**　`TaskQueueOptions` 在 OHOS 比 Android 多两个旋钮：`setPriority(TaskPriority)`（HIGH/MEDIUM/LOW/IDLE，直接对齐 `taskpool` 的 priority 枚举）、`setSingleThreadMode(true)`（强制落到 Worker 而不是 taskpool）。原因是 taskpool 的线程**不保证是同一个**，而有些插件（如相机/传感器）需要 `ThreadLocal` 式的线程亲和性；`sinks` 也想精确控制优先级避免抢占 UI。`DefaultTaskQueueFactory @ .../DartMessenger.ets:468` 的三分支就是这套策略的落点：`isSingleThreadMode → Worker`、`getIsSerial() → SerialTaskQueueWithTaskPool`、否则 `ConcurrentTaskQueue`。

**常见误解**
1. ❌「Sendable = 更快的普通 codec」——不。默认路径（`MethodChannel` + `DartExecutor.setMessageHandler` 不传 taskQueue）**用不到任何 Sendable 类型**，handler 在 platform 线程同步执行。
2. ❌「传了 taskQueue 就自动零拷贝」——只有 `SerialTaskQueueWithWorker` 那条路用 transfer list（`DartMessenger.ets:403`）；`ConcurrentTaskQueue`/`SerialTaskQueueWithTaskPool` 走 `taskpool.execute(task, handler, message, ...)`（`:357`/`:430`），`message` 是按结构化克隆拷过去的。也就是说 **`isSingleThreadMode` 既换线程模型又顺带换了拷贝策略**，这是一个隐蔽的耦合。
3. ⚠️ `TaskState` 本身不是 `@Sendable` 类，只是字段都是 Sendable 形状（`handler: SendableBinaryMessageHandler` + `message: ArrayBuffer` + `args`），能过编译是靠 `as ESObject` 强转（`DartMessenger.ets:134`）——**类型系统在这里是被绕过去的**。

### 3.3 阶段 C：System channel 全清单（19 个文件 / 19 条通道）

**做什么**　`embedding/engine/systemchannels/` 实测 19 个 `.ets`，**全部**都会 `new MethodChannel` 或 `new BasicMessageChannel`。契约说「17 个真实通道 + 2 个非通道（SystemChannel 是基类、TestChannel 是空壳）」经实测**不成立**：`SystemChannel.ets:32` 建的是 `flutter/system`（JSONMessageCodec，与 Android [`SystemChannel.java:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SystemChannel.java#L23) 同名同码，承载 memoryPressure），`TestChannel.ets:26` 建的是 `flutter/test`（JSONMessageCodec + 回显 handler）。两者都不是基类、也不是空壳。另有两个不在此目录的通道：`flutter/isolate`（`DartExecutor.ets:63` 在构造里直接 setMessageHandler）与 `dev.flutter/channel-buffers`。

**方向约定**（本文统一）：**上行 = ArkTS 先发起（ets 调 `send`/`invokeMethod`）；下行 = Dart 先发起（ets 装 handler）**。

| # | 通道名 | 文件 | 方向 | 承载什么 | 编解码 | 锚点 |
|---|---|---|---|---|---|---|
| 1 | `flutter/accessibility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:28` | 下行 + ets 越轨直连 | 语义树动作回执、announce、onTap/onLongPress/onTooltip | StandardMessageCodec |
| 2 | `flutter/keyboard` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyboardChannel.ets:20` | 下行 | Dart 请求 `getKeyboardState`（物理键按下位图） | StandardMethodCodec |
| 3 | `flutter/keyevent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:27` | 上行 | 原始按键事件（`encodeKeyEvent` / `encodeSimulatedKeyEvent`） | StandardMessageCodec |
| 4 | `flutter/lifecycle` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/LifecycleChannel.ets:23` | 上行 | `AppLifecycleState.{resumed,inactive,paused,detached}` + 窗口焦点 | StringCodec |
| 5 | `flutter/localization` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/LocalizationChannel.ets:27` | 双向 | Dart→ets 注册 locale 回调；ets→Dart `setLocale` | JSONMethodCodec |
| 6 | `flutter/nativevsync` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:41` | 下行 | **鸿蒙增量**：DVsync 开关、动画速度投票、LTPO 开关状态 | StandardMethodCodec |
| 7 | `flutter/platform` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/PlatformChannel.ets:31` | 双向 | `SystemChrome.*`（状态栏/方向/亮度）、`Clipboard.*`、`HapticFeedback.*` | JSONMethodCodec |
| 8 | `flutter/restoration` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/RestorationChannel.ets:37` | 双向 | 状态恢复数据（可被 `waitForRestorationData` 挂起） | StandardMethodCodec |
| 9 | `flutter/sensitivecontent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SensitiveContentChannel.ets:20` | 下行 | 内容敏感级（隐私模式）设置/查询/是否支持 | StandardMethodCodec |
| 10 | `flutter/settings` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SettingsChannel.ets:36` | 上行 | textScaleFactor、平台亮度、24h 制、快照降级等 | JSONMessageCodec |
| 11 | `flutter/split_view_config_system` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SplitViewConfigSystemChannel.ets:15` | 上行 | **鸿蒙增量**：分屏/悬浮窗配置 JSON + 应用图标 base64 | StringCodec |
| 12 | `flutter/status_bar` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/StatusBarClickChannel.ets:13` | 上行 | **鸿蒙增量**：状态栏点击 → `handleScrollToTop`（回顶） | JSONMethodCodec |
| 13 | `flutter/textinput` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/TextInputChannel.ets:45` | 双向 | IME 全协议：`TextInputClient.*` 14 个 invokeMethod + 1 个 handler | JSONMethodCodec |
| 14 | `flutter/displaymetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/DisplayMetricsChannel.ets:68` | 下行 | **鸿蒙增量**：按页面 `updateDpiScale` 自定义 DPI | StandardMethodCodec |
| 15 | `flutter/navigation` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NavigationChannel.ets:55` | 双向 | `setInitialRoute` / `pushRoute` / `pushRouteInformation` / `popRoute` | JSONMethodCodec |
| 16 | `flutter/mousecursor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/MouseCursorChannel.ets:73` | 下行 | 光标类型切换（`activateSystemCursor`） | StandardMethodCodec |
| 17 | `flutter/platform_views` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/PlatformViewsChannel.ets:43` | 双向 | 平台视图 create/dispose/resize/touch/`viewFocused` | StandardMethodCodec |
| 18 | `flutter/system` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SystemChannel.ets:32` | 上行 | memoryPressure 警告（与 Android 同名通道） | JSONMessageCodec |
| 19 | `flutter/test` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/TestChannel.ets:26` | 下行 | 测试回显（`reply("收到消息啦：" + message)`） | JSONMessageCodec |

**关键锚点**
- 13 个 `CHANNEL_NAME` 常量与 4 个内联名的分裂本身：`PlatformChannel.ets:31` vs `DisplayMetricsChannel.ets:68`（内联）、`NavigationChannel.ets:55`（内联）、`MouseCursorChannel.ets:73`（内联）、`PlatformViewsChannel.ets:43`（内联）
- 通道装配总表：`FlutterEngine.init` 里 16 行 `new XxxChannel(...)`（`.../embedding/engine/FlutterEngine.ets:151` 起，到 `:167` 的 NativeVsyncChannel）
- 两个不在本目录的通道：`DartExecutor.ets:63`（`flutter/isolate`）、`BasicMessageChannel.ets:35`（`dev.flutter/channel-buffers`）

**鸿蒙增量通道解决什么场景**
1. **`SplitViewConfigSystemChannel`**：鸿蒙的分屏/悬浮窗（`UIAbility` 可被拖成半屏）需要 Flutter 侧知道「当前是什么形态、可用区域多大、桌面图标长什么样」。它从 rawfile `split_config.json` 读配置（`SplitViewConfigSystemChannel.ets:61`），再把应用图标转 base64 塞进 `placeholderIconData`（`:87-91` 用 `resourceManager.getMediaContentBase64Sync`），最后 `resizeChannelBuffer(1)` 后 `send`。Dart 侧消费点是 [`packages/flutter/lib/src/services/split_view_config_loader.dart:25`](../../../flutter_ohos/packages/flutter/lib/src/services/split_view_config_loader.dart#L25)。**Android/iOS 没有对应通道**。
2. **`StatusBarClickChannel`**：鸿蒙系统状态栏点击（`usual.event.CLICK_STATUSBAR`）要映射成「点状态栏回到顶部」，这是 iOS 的既有交互；鸿蒙选择复用 `flutter/status_bar` 这条通道、发 `handleScrollToTop`（`StatusBarClickChannel.ets:20`），Dart 侧 `_handleStatusBarActions` 派发给 `WidgetsBindingObserver.handleStatusBarTap`（[`packages/flutter/lib/src/widgets/binding.dart:1197`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1197)）。触发点在 `FlutterView.ets:1310`。**Android 无此通道**；iOS 在本树里也不用这条通道（它直接发两次假触摸，`FlutterViewController.mm:575-587`）。
3. **`NativeVsyncChannel`**：LTPO 屏（1–120Hz 自适应）需要把「当前动画速度」反馈给系统调频，并允许 Dart 开关 DVsync。三个方法 `isEnable`/`sendVelocity`/`checkLTPOSwitchStatus` 全部转调 `FlutterNapi`（`NativeVsyncChannel.ets:57-69`）。git 溯源 `52136945fb8 功能同步：3.32新增LTPO功能`。**Android/iOS 无此通道**。
4. **`DisplayMetricsChannel`**：鸿蒙允许**按页面**改 DPI（`dpiScale`），Dart 发 `updateDpiScale`，ets 通过 `context.eventHub.emit('changeDevicePixelRatio', ...)` 通知宿主（`DisplayMetricsChannel.ets:43`）。Android 的 DPI 是 `SettingsChannel` 里的全局 `displayMetrics`，没有按页粒度。
5. **`SensitiveContentChannel`** 不是鸿蒙特有：Android 侧有同名同通道名的实现（[`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SensitiveContentChannel.java:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SensitiveContentChannel.java#L147)），iOS 侧本树无。OHOS 的落地是 `plugin/view/SensitiveContentPlugin.ets:25`，用 `@ohos.window` 的隐私模式实现。

**为什么这么设计**　systemchannels 的存在是为了让「框架（Dart）只认通道名与信封格式」，各平台用自己的系统 API 实现同一语义。所以判断一个通道是否「平台特有」的唯一标准是**Dart 侧有没有声明**：`flutter/status_bar`（[`system_channels.dart:211`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L211)）、`flutter/sensitivecontent`（`:629`）、`flutter/displaymetrics`（`:463`）、`flutter/nativevsync`（`:632`）在 Dart 侧都有，说明它们是**框架认可的平台扩展点**，不是鸿蒙私货；`flutter/split_view_config_system` 只在 [`split_view_config_loader.dart:25`](../../../flutter_ohos/packages/flutter/lib/src/services/split_view_config_loader.dart#L25) 出现，且该文件是鸿蒙定制的 loader。

**常见误解**
1. ❌「通道名写成常量是为了可测」——真实原因是 13 个文件里 `CHANNEL_NAME` 都是 `private static`，外部根本读不到（`private` 在 ArkTS 里只是编译期可见性），测试要拿通道名只能硬编码字符串。4 个内联的（displaymetrics/navigation/mousecursor/platform_views）恰好是**最需要被测试覆盖**的四个。
2. ❌「`flutter/keyboard` 与 `flutter/keyevent` 是一回事」——方向相反：`keyboard` 是 Dart 主动问「现在哪些键按着」（下行、MethodChannel），`keyevent` 是 ets 主动报「发生了一个按键」（上行、BasicMessageChannel、StandardMessageCodec 编码成 map）。
3. ⚠️ `SystemChannel` 的 `sendMemoryPressureWarning`（`:38`）是低内存时**唯一真正到达 native 之外**的通知路径（见 3.7 关于 `nativeNotifyLowMemoryWarning` 空体的讨论）。

### 3.4 阶段 D：消息上行——ArkTS 的字节怎么过 NAPI

**做什么**　全链路 8 段，每段一个锚点：

| 段 | 动作 | 锚点 |
|---|---|---|
| ① | `MethodChannel.invokeMethod` 把 `MethodCall` 编码 | `.../plugin/common/MethodChannel.ets:62` |
| ② | `StandardMethodCodec.encodeMethodCall` → `StandardMessageCodec.encodeMessage` 出 `ArrayBuffer` | `.../StandardMethodCodec.ets:45`、`.../StandardMessageCodec.ets:71` |
| ③ | `BinaryMessenger.send(channel, message, callback)`（接口只有声明） | `.../BinaryMessenger.ets:177` |
| ④ | `DartExecutor`/`DefaultBinaryMessenger` 转发到 `DartMessenger.send` | `.../dart/DartExecutor.ets:41`、`.../dart/DartMessenger.ets:107` |
| ⑤ | `DartMessenger` 分配 `replyId`、登记 `pendingReplies`、调 `FlutterNapi` | `.../dart/DartMessenger.ets:112-119` |
| ⑥ | `FlutterNapi.dispatchPlatformMessage` → `flutter.nativeDispatchPlatformMessage` | `.../FlutterNapi.ets:313` |
| ⑦ | `PlatformViewOHOSNapi::nativeDispatchPlatformMessage` 取 `GetArrayBuffer` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L128) |
| ⑧ | `PlatformViewOHOS::DispatchPlatformMessage` → `MallocMapping::Copy` → `PlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:394`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L394) |
| ⑨ | `Shell::OnPlatformViewDispatchPlatformMessage` → UI 线程 → Dart | [`engine/src/flutter/shell/common/shell.cc:1127`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1127) |

**关键锚点**（除上表外）
- `GetArrayBuffer` 的实现：[`engine/src/flutter/fml/platform/ohos/napi_util.cc:191`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L191)——它只做三件事：拒 null、验类型、`napi_get_arraybuffer_info` 拿 `(void**, size_t*)`。**不拷贝**，指针有效到本次 NAPI 调用返回。
- 第 1 次拷贝的确切位置：`fml::MallocMapping::Copy(message, messageLenth)`（[`platform_view_ohos.cpp:401-402`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L401-L402)）。
- 一个容易漏的**同步旁路**：`DispatchPlatformMessage` 进来第一件事是 `HandleLifecyclePlatformMessage(name, message, messageLenth)`（[`platform_view_ohos.cpp:400`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L400) → 实现 `:1017`），它用 `name == "flutter/lifecycle"` 判定（常量在 [`platform_view_ohos.cpp:41`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L41)），命中就调 `OnApplicationStateChange`，用于 GPU 资源回收策略。**它不拦截消息本身**，消息照样往下走。
- 第 2 次拷贝：`PlatformConfiguration::DispatchPlatformMessage` → `ToByteData` → `tonic::DartByteData::Create(buffer.GetMapping(), buffer.GetSize())`（[`engine/src/flutter/lib/ui/window/platform_configuration.cc:29`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L29)、`:334-346`）。

**为什么这么设计**　NAPI 的边界决定了必须有一次拷贝：`napi_get_arraybuffer_info` 拿到的指针属于 ArkTS VM 的堆，NAPI 调用返回后随时可能被 GC 移动/回收；而 `PlatformMessage` 要跨越「platform 线程 → UI 线程 → Dart VM」三段生命周期，所以必须在边界处 `MallocMapping::Copy` 出来一份自持的内存。这是**正确性驱动**，不是偷懒。同理进 Dart 时也必须拷进 Dart heap（`DartByteData::Create`）。

**常见误解**
1. ❌「ArrayBuffer 过去是零拷贝」——上行最少 **2 次**完整拷贝（ArkTS→C++ malloc、C++ malloc→Dart heap）。真正的零拷贝只出现在 Worker 那条侧路（`DartMessenger.ets:403` 的 transfer list）。
2. ❌「`Sendable` 能让大消息变快」——`Sendable` 解决的是**能不能跨线程**，不是**快不快**；`ArrayBuffer` 本身是可转移对象，与 Sendable 无关。
3. ⚠️ `dispatchEmptyPlatformMessage` 走的是**完全不同的 cpp 分支**：`nativeDispatchEmptyPlatformMessage`（[`napi/platform_view_ohos_napi.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L92)）→ `PlatformViewOHOS::DispatchEmptyPlatformMessage`（[`platform_view_ohos.cpp:413`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L413)）→ 造一个 `has_data_ == false` 的 `PlatformMessage`（[`engine/src/flutter/lib/ui/window/platform_message.cc:18-23`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message.cc#L18-L23)）。它的作用是「通知 Dart 去重新拉一次」，不是「发个空消息」。
4. ⚠️ 从 **非 platform 线程**发消息在 debug 下会被 `Shell::OnPlatformViewDispatchPlatformMessage` 抓住并打 ERROR（[`shell.cc:1130-1147`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1130-L1147)，`misbehaving_message_channels_`）；release 下**静默放过**。ArkTS 侧 `FlutterNapi.dispatchPlatformMessage` 有 `ensureRunningOnMainThread()` 兜底，但该函数体是**空的**（`FlutterNapi.ets:279-281`），纯装饰。

### 3.5 阶段 E：消息下行与响应回程——`Complete` vs `CompleteEmpty`

**做什么**　Dart 主动发起的调用（`setMethodCallHandler` 那一半）从 `Shell::OnEngineHandlePlatformMessage`（[`shell.cc:1412`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1412)）开始，它已经在 UI 线程上（`:1415` 的 DCHECK），于是：

1. `PlatformMessageHandlerOHOS::HandlePlatformMessage`（[`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L19)）分配 `response_id`，把 `message->response()` 存进 `pending_responses_`（带 `pending_responses_mutex_`），然后 `platform_task_runner_->PostTask`（`:27`）。
2. `PlatformViewOHOSNapi::FlutterViewHandlePlatformMessage`（[`napi/platform_view_ohos_napi.cpp:338`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L338)）开 handle scope，`napi_create_string_utf8(channel)` + `fml::napi::CreateArrayBuffer(data)`（**这里是回程的 memcpy**，实现 [`napi_util.cc:219-234`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L219-L234)），再 `InvokeJsMethod(ref_napi_obj_, "handlePlatformMessage", 4)`。
3. ArkTS 侧 `FlutterNapi.handlePlatformMessage`（`.../FlutterNapi.ets:540`）判 `readyForHandleMessage`：预热期间入 `pendingMessages`，等 `onFirstFrame` 调 `processPendingMessages`（`:568`）再放出来。
4. `DartMessenger.handleMessageFromDart`（`.../DartMessenger.ets:166`）查 `messageHandlers`，有 `taskQueue` 就 `dispatchMessageToQueue`（`:133`），否则同步 `invokeHandler`（`:144`）。**找不到 handler 时走 `invokePlatformMessageEmptyResponseCallback`**（`:155`）。

响应回程两条互斥路径，判断点只有一个：`Reply.reply(reply: ArrayBuffer | null)`（`.../DartMessenger.ets:270`）：

| 分支 | ArkTS 调用 | NAPI 入口 | C++ 落地 | Dart 侧收到 |
|---|---|---|---|---|
| 有数据 | `invokePlatformMessageResponseCallback(id, reply, byteLength)`（`FlutterNapi.ets:356`） | `nativeInvokePlatformMessageResponseCallback`（`napi:240`）→ `MallocMapping::Copy(response_data, response_data + position)`（`napi:281`） | `InvokePlatformMessageResponseCallback`（[`platform_message_handler_ohos.cpp:35`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L35)）→ `message_response->Complete(mapping)`（`:54`） | `ByteData`（非 null） |
| 空 | `invokePlatformMessageEmptyResponseCallback(id)`（`FlutterNapi.ets:335`） | `nativeInvokePlatformMessageEmptyResponseCallback`（`napi:206`） | `InvokePlatformMessageEmptyResponseCallback`（`:57`）→ `message_response->CompleteEmpty()`（`:72`） | `null` |

`Complete` 与 `CompleteEmpty` 在 `PlatformMessageResponseOHOS` 里最终都收敛到同一个 NAPI 方法，区别只在 `data` 是不是 `nullptr`：

- `Complete`：`platform_task_runner_->PostTask` 携带 `std::move(data)`（[`engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp:24-33`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp#L24-L33)）
- `CompleteEmpty`：`platform_task_runner_->PostTask` 传 `nullptr`（`:35-44`）

而 `FlutterViewHandlePlatformMessageResponse` 里 `if (data == nullptr) callbackParam[1] = NULL;`（`napi:323-324`）——所以 ArkTS 收到的是**真正的 JS `null`**，不是长度为 0 的 ArrayBuffer。

**为什么要有 Empty 变体（null 响应 vs 空响应，协议层区别）**　这不是「省一个字节」，而是**两种完全不同的语义**：

- **`null`（CompleteEmpty）** = 「这个通道**没有**平台实现」。Dart 侧 `_invokeMethod` 收到 `result == null` 时，`missingOk` 为 false 就抛 `MissingPluginException('No implementation found for method $method on channel $name')`（[`packages/flutter/lib/src/services/platform_channel.dart:365`](../../../flutter_ohos/packages/flutter/lib/src/services/platform_channel.dart#L365)）。这也正是 `MethodChannel.IncomingMethodCallHandler` 在 `notImplemented` 时 **`reply.reply(null)`**（`.../MethodChannel.ets:229`）的原因——它必须让 Dart 抛 MissingPlugin，而不能成功返回空。
- **空 `ByteData`（Complete）** = 「有实现，但信封里没内容」。`StandardMethodCodec.decodeEnvelope` 遇到 `lengthInBytes == 0` 会抛 `FormatException('Expected envelope, got nothing')`（[`packages/flutter/lib/src/services/message_codecs.dart:637-639`](../../../flutter_ohos/packages/flutter/lib/src/services/message_codecs.dart#L637-L639)），所以**空 buffer 不是合法的成功信封**——真要有「成功的空结果」必须编码成 `0x00` + value。

也就是说：`null` 与空 buffer 在协议上**不可互换**，前者触发缺失插件异常，后者触发格式异常。这就是为什么 NAPI 层要开两个入口，也是为什么 `BackgroundMethodChannel` 在 `notImplemented` 时选择 `reply.reply(StringUtils.stringToArrayBuffer(""))`（`.../BackgroundMethodChannel.ets:184`）——它发的是**空 ArrayBuffer**，语义上等价于「格式错误」，与前台版的 `null` **行为不一致**，属实现差异（见 open_questions 外的备注）。

**关键锚点**
- [`PlatformMessageResponseOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.h#L20)、`Complete @ .cpp:24`、`CompleteEmpty @ .cpp:35`
- `DoesHandlePlatformMessageOnPlatformThread @ .../platform_message_handler_ohos.h:27`（恒 `true`）
- 接口契约：[`engine/src/flutter/shell/common/platform_message_handler.h:32`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_message_handler.h#L32)；`Complete`/`CompleteEmpty` 的纯虚声明在 [`engine/src/flutter/lib/ui/window/platform_message_response.h:22-23`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message_response.h#L22-L23)

**常见误解**
1. ❌「`CompleteEmpty` 是 `Complete(nullptr)` 的语法糖」——在 C++ 里它确实传 `nullptr`，但两者是**两个纯虚函数**，基类 `PlatformMessageResponseDart` 的实现完全不同：`Complete` 走 `DartByteData` 包装（大 buffer 用 `Dart_NewUnmodifiableExternalTypedDataWithFinalizer`，阈值 `tonic::DartByteData::kExternalSizeThreshold`，[`platform_message_response_dart.cc:76`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L76)），`CompleteEmpty` 只 `return Dart_Null()`（[`platform_message_response_dart.cc:103-107`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L103-L107)）。
2. ❌「响应 ID 是全局唯一的」——`PlatformMessageHandlerOHOS::next_response_id_` 是**每个 handler 实例**的原子计数器（[`platform_message_handler_ohos.h:39`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L39)），起点 1；而 ArkTS 侧 `DartMessenger.nextReplyId` 也是每实例从 1 开始（`DartMessenger.ets:44`）。**两套 ID 空间方向相反、互不相干**：ets 的 replyId 走 `nativeDispatchPlatformMessage` 的 arg[4]，cpp 的 response_id 是 `HandlePlatformMessage` 自己分配的。混淆这两者是最常见的读源码翻车点。
3. ⚠️ `pending_responses_` 的锁只保护 map，不保护 `message_response->Complete()` 之后的 Dart 调用；`InvokePlatformMessageResponseCallback` 里唯一的并发保护是「find + erase 是原子的」（[`platform_message_handler_ohos.cpp:44-52`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L44-L52)），找不到就静默 return——所以**重复 Complete 是无害的，但会静默吞掉**。

### 3.6 阶段 F：插件注册——`add` / `remove` / `attachToAbility`

**做什么**　OHOS 有**两个名字里带 Registry 的类，职责完全不同**：

| 类 | 是不是 PluginRegistry | 真实职责 | 锚点 |
|---|---|---|---|
| `FlutterEngineConnectionRegistry` | ✅ `implements PluginRegistry, AbilityControlSurface` | 插件生命周期唯一实现：`plugins: Map<string, FlutterPlugin>` + `abilityAwarePlugins` + `exclusiveAbility` | `.../embedding/engine/FlutterEngineConnectionRegistry.ets:41` |
| `FlutterPluginRegistry` | ❌ 不是 | 只持有 `PlatformViewsController` + `FlutterView/Context`，暴露 `attach`/`detach`/`destroy`/`onPreEngineRestart`；**全树零引用** | `.../app/FlutterPluginRegistry.ets:16`（`attach @ :36`、`detach @ :45`、`destroy @ :56`） |

插件挂载链路：`FlutterAbility.addPlugin`（`.../ohos/FlutterAbility.ets:490`）或 `FlutterEntry.addPlugin`（`.../ohos/FlutterEntry.ets:480`）→ `FlutterAbilityAndEntryDelegate.addPlugin`（`.../ohos/FlutterAbilityAndEntryDelegate.ets:608`）→ `flutterEngine.getPlugins()?.add(plugin)`（`FlutterEngine.ets:418`）→ `FlutterEngineConnectionRegistry.add`（`:67`）：

1. `if (this.has(plugin.getUniqueClassName()))` → 打警告后 **return**（重复挂载是幂等的，但静默）
2. `this.plugins.set(name, plugin)`
3. `plugin.onAttachedToEngine(this.pluginBinding)`（`FlutterPlugin.ets:73`）——binding 里给 `applicationContext` / `binaryMessenger` / `flutterAssets` / `textureRegistry` / `platformViewRegistry`（`getBinaryMessenger @ :140`）
4. **鸭子类型检测**：`ToolUtils.implementsInterface(plugin, "onAttachedToAbility")`（`FlutterEngineConnectionRegistry.ets:90`）——注意不是 `instanceof`，因为 ArkTS 没有 Java 的 `Class<?>`；命中就登记进 `abilityAwarePlugins`，且**若引擎当前已挂在 Ability 上，立刻回调** `onAttachedToAbility(binding)`（`:94`）

移除（`:132-148`）顺序相反：先 `onDetachedFromAbility()`（若已挂 Ability），再 `plugin.onDetachedFromEngine(binding)`，最后 `plugins.delete`。

Ability 绑定：`attachToAbility(exclusiveAbility)`（`:174`）先 detach 旧的（`exclusiveAbility.detachFromFlutterEngine()`）、再 `detachFromAppComponent()`、再 `attachToAbilityInternal(ability)`（`:242`）——后者 `new FlutterEngineAbilityPluginBinding(ability)` 并对**所有** `abilityAwarePlugins` 逐个 `onAttachedToAbility`。`detachFromAbility()`（`:187`）反向。

**生命周期对应关系**（Android → OHOS）：

| Android | OHOS | 差异 |
|---|---|---|
| `FlutterPlugin.getUniqueClassName` 等价物 `Class<? extends FlutterPlugin>` | `getUniqueClassName(): string`（**手写字符串**） | 无反射，靠约定 |
| `onAttachedToEngine` / `onDetachedFromEngine` | 同名同签名（`FlutterPlugin.ets:73`/`:86`） | 同 |
| `ActivityAware.onAttachedToActivity(ActivityPluginBinding)` | `AbilityAware.onAttachedToAbility(AbilityPluginBinding)`（`.../ability/AbilityAware.ets:32`） | UIAbility 替代 Activity |
| `onDetachedFromActivity()` | `onDetachedFromAbility()`（`:51`） | 同 |
| `onAttachedToActivityForConfigChanges` / `onReattachedToActivityForConfigChanges` | **无对应** | OHOS 的配置变更由 `onConfigurationUpdate` 直接走，不重建 Ability |
| 无 | `AbilityControlSurface.onRestoreInstanceState?(wantParam)`（`.../ability/AbilityControlSurface.ets:55`） | 鸿蒙独有（可选方法，`?`） |
| `ActivityPluginBinding.addOnNewIntentListener` | `AbilityPluginBinding.addOnNewWantListener`（`.../AbilityPluginBinding.ets`） | Want 替代 Intent |
| `onSaveInstanceState` | `AbilityControlSurface.onSaveState(reason, wantParam)`（`:47`） | 返回 `AbilityConstant.OnSaveResult` |

`AbilityPluginBinding` 暴露 `getAbility(): UIAbility`（`.../ability/AbilityPluginBinding.ets:20`），是插件拿到 UIAbility 的唯一官方入口。

**第三方插件怎么写**（`flutter/index.ets` 导出面 = 106 行 export：83 个 `export { default as }` + 23 个 `export *`）：
- 能拿到：`FlutterPlugin`/`FlutterPluginBinding`（`index.ets:23`）、`PluginRegistry`（`:24`）、`AbilityAware`/`AbilityControlSurface`/`AbilityPluginBinding`（`:25-27`）、`BinaryMessenger` 全家族（`:62`）、`MethodChannel`/`MethodCall`/`MethodCodec`（`:68-71`）、`BasicMessageChannel`/`EventChannel`（`:60`/`:63`）、全部编解码器（`:65-67`/`:83-85`）、`Sendable*` 8 个（`:74-82`）、`TextureRegistry` 全家族（`:100`）、`PlatformView*` 与 `PlatformViewsController`（`:91-96`）、`FlutterEngine`/`FlutterEngineGroup`/`FlutterEngineCache`（`:6`/`:9`/`:7`）、`FlutterEngineConnectionRegistry`（`:8`）
- **拿不到**：`KeyboardChannel`、`SensitiveContentChannel`、`SplitViewConfigSystemChannel`、`StatusBarClickChannel` 四个通道类（grep `index.ets` 计数为 0），以及 `BackgroundMethodChannel` 之外的 `Background*`（只有 `:72`/`:73` 两个）
- 所以第三方插件的标准写法是：`class MyPlugin implements FlutterPlugin, AbilityAware` → 在 `onAttachedToEngine(binding)` 里 `new MethodChannel(binding.getBinaryMessenger(), "my/channel")` + `setMethodCallHandler` → 在 `onAttachedToAbility(binding)` 里 `binding.getAbility()` 拿 UIAbility 注册监听 → 由宿主 `FlutterAbility.addPlugin(new MyPlugin())`

**常见误解**
1. ❌「`FlutterPluginRegistry` 是插件注册表」——它名字骗人，见上表。真正的注册表是 `FlutterEngineConnectionRegistry`，而第三方插件通常**不需要**碰它（`FlutterEngine.getPlugins()` 已经返回 `PluginRegistry` 接口）。
2. ❌「`add` 是线程安全的」——`add`/`remove` 没有任何锁，`abilityAwarePlugins.forEach` 在遍历期间被 `remove` 修改会行为未定义（`:190` 的 `try/catch` 只兜异常不兜迭代器失效）。
3. ⚠️ `add` 的 `try { ... } finally { }`（`:68`/`:97-99`）是空 finally——异常被**静默吞掉**，`onAttachedToEngine` 抛错时插件已进 `plugins` 但可能半初始化。

### 3.7 阶段 G：外部纹理——ArkTS 造 Surface，C++ 包成 GL/Vulkan 纹理

**做什么**　链路分两半：**生产者（插件）** 与 **消费者（Flutter raster 线程）**。

**A. 生产者建立（ArkTS 侧一条 `registerTexture` 就够）**

```
插件/平台视图 → TextureRegistry.registerTexture(textureId)        [接口，view/TextureRegistry.ets:23]
  → FlutterRenderer.registerTexture(textureId)                     [.../renderer/FlutterRenderer.ets:57]
      ① flutterNapi.registerTexture(textureId)  → surfaceId        [.../FlutterNapi.ets:919]
      ② flutterNapi.getTextureNativeWindowId    → uint64 window   [.../FlutterNapi.ets:932]
      ③ flutterNapi.getTextureNativeWindowPtr   → bigint ptr      [.../FlutterNapi.ets:950]
  → SurfaceTextureRegistryEntry(nextTextureId, flutterNapi)        [.../FlutterRenderer.ets:193]
      插件拿到 entry 后可 getTextureId()/getSurfaceId()/getNativeWindowId()/getNativeWindowPtr()/release()
```

`release()`（`.../FlutterRenderer.ets:270-278`）最终调 `flutterNapi.unregisterTexture`（`.../FlutterNapi.ets:860`）。

C++ 侧 `nativeRegisterTexture`（[`napi/platform_view_ohos_napi.cpp:1723`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1723)）只做一件事：`RegisterExternalTexture(texture_id)` 并把返回的 surfaceId 编成 int64 回去。`PlatformViewOHOS::RegisterExternalTexture`（[`platform_view_ohos.cpp:645`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L645)）→ `CreateExternalTexture`（`:615`）：

```cpp
if (ohos_context_->RenderingApi() == OHOSRenderingAPI::kOpenGLES) {
  extrenal_texture = std::make_shared<OHOSExternalTextureGL>(texture_id, listener);      // :627
} else if (ohos_context_->RenderingApi() == OHOSRenderingAPI::kImpellerVulkan) {
  extrenal_texture = std::make_shared<OHOSExternalTextureVulkan>(
      std::static_pointer_cast<impeller::ContextVK>(ohos_context_->GetImpellerContext()), // :631-632
      texture_id, listener);
}
if (extrenal_texture && extrenal_texture->GetProducerSurfaceId() != 0 &&
    extrenal_texture->GetProducerWindowId() != 0) {
  g_texture_platformview_map[context_frame_data] = this;
  all_external_texture_[texture_id] = extrenal_texture;
  RegisterTexture(extrenal_texture);                                                    // :640
}
return extrenal_texture;
```

基类构造（[`ohos_external_texture.cpp:86-127`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L86-L127)）才是真正「造 Surface」的地方：

1. `native_image_source_ = OH_NativeImage_Create(0, GL_TEXTURE_EXTERNAL_OES)`（`:89`）
2. `producer_nativewindow_ = OH_NativeImage_AcquireNativeWindow(native_image_source_)`（`:95-96`）——**这个 `OHNativeWindow*` 就是交给插件的「画画的地方」**
3. `SetNativeWindowFrameworkType(producer_nativewindow_)` 打上 `"Flutter-Input"` 标记（`:103`）
4. `OH_NativeImage_SetOnFrameAvailableListener(native_image_source_, frame_listener_)`（`:109-110`）
5. 若是 VIDEO/GAME/CAMERA 之外的 source，置 `need_120_fps_`（`:121-126`）

`GetProducerSurfaceId()`（`:336`）调 `OH_NativeImage_GetSurfaceId`；`GetProducerWindowId()`（`:350`）**直接把 `producer_nativewindow_` 指针当 ID 返回**（`return (uint64_t)producer_nativewindow_;`）——这就是为什么 `getTextureNativeWindowId` 与 `getTextureNativeWindowPtr` 两个 NAPI 方法（`napi:1759` 与 `:1781`）**实现几乎一模一样**：前者 `napi_create_int64`，后者 `napi_create_bigint_uint64`，两者都调 `GetExternalTextureWindowId`。后者是 3.22 之后为 64 位指针补齐的。

**B. 消费者（raster 线程怎么把它变成纹理）**

- GL：`OHOSExternalTextureGL::CreateDlImage` 里 `CreateEGLImage(nw_buffer)`（[`ohos_external_texture_gl.cpp:182-199`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.cpp#L182-L199)）用 `eglCreateImageKHR_(disp, EGL_NO_CONTEXT, EGL_NATIVE_BUFFER_OHOS, nw_buffer, ...)`，再 `glEGLImageTargetTexture2DOES_(GL_TEXTURE_EXTERNAL_OES, ...)`（`:148-150`），最后 `SkImages::BorrowTextureFrom(...)` 包成 `DlImage`（`:165-168`）。**全程没有像素拷贝**。
- Vulkan：`OHOSExternalTextureVulkan::CreateDlImage`（[`ohos_external_texture_vulkan.cpp:268-290`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.cpp#L268-L290)）`make_shared<impeller::OHBTextureSourceVK>(impeller_context_, nw_buffer)` → `make_shared<impeller::TextureVK>(impeller_context_, texture_source)` → `impeller::DlImageImpeller::Make(texture)`。同样是零拷贝的 `VkImage` 包装。
- 两条路都用同一个 `ImageLRU image_lru_`（[`ohos_external_texture.h:102`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.h#L102)）做 buffer key → DlImage 的缓存，`DeleteBufferGPUResource` 负责淘汰。

**C. 帧可用通知**（ArkTS 完全不参与）

`OH_NativeImage` 的 frame-available 回调注册的是 `PlatformViewOHOS::OnNativeImageFrameAvailable`（[`platform_view_ohos.cpp:620`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L620)，实现 `:663`），它从 `g_texture_platformview_map` 反查 `PlatformViewOHOS*`，然后 `RunNowOrPostTask(platform_runner, ...)` 里调 `MarkTextureFrameAvailable(texture_id)`（`:710`）。注释解释了为什么用 `recursive_mutex`：PostTask 可能与已排队的 render 任务互相等锁（`:678-681`）。若 `IsFrameGateEnabled()`（[`platform_view_ohos.h:219`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L219)）为真（后台省电），则只 drain 生产者队列、只调 `MarkNewFrameAvailable` 不调度 UI 帧（`:694-707`）。

**关键锚点**
- `OHOSExternalTexture`（基类）@ [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.h#L25)；构造 @ `.cpp:86`；`GetProducerSurfaceId` @ `.cpp:336`；`GetProducerWindowId` @ `.cpp:350`
- `OHOSExternalTextureGL` @ `.../ohos_external_texture_gl.h:25`；`gl_resources_: Map<NativeBufferKey, GlResource>` @ `.h:56`；`CreateEGLImage` @ `.cpp:182`
- `OHOSExternalTextureVulkan` @ `.../ohos_external_texture_vulkan.h:19`；`vk_resources_` @ `.h:29`；`CreateDlImage` @ `.cpp:268`
- `TextureRegistry.registerTexture` @ `.../view/TextureRegistry.ets:23`；`unregisterTexture` @ `:50`；`SurfaceTextureEntry.getNativeWindowId` @ `:68`（注释明确写「This return value is OHNativeWindow* in native code」）
- `RegisterTexture` 的引擎入口：`PlatformView::RegisterTexture`（[`engine/src/flutter/shell/common/platform_view.cc:146`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L146)）→ `Shell::OnPlatformViewRegisterTexture`（[`shell.cc:1228`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1228)）→ `rasterizer->GetTextureRegistry()->RegisterTexture` 在 **raster 线程**

**FLOW-06 下达的 3 条硬约束，逐条落地**（第 1 条拆成「共享 context」与「ContextVK 非空」两点，故下为 4 点）

1. **必须共享同一个 `OHOSContext`**：`CreateExternalTexture` 的判定与构造都读 `ohos_context_`（同一对象，[`platform_view_ohos.cpp:623`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L623)/`:625`/`:631`），`OHOSContext` 由 `PlatformViewOHOS` 构造时 `CreateOHOSContext(rendering_api, ...)` 一次建好（`:69`，分派在 `:77-92`），派生引擎则从父引擎 `GetOHOSContext()` 直接复用（[`ohos_shell_holder.cpp:379-380`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L379-L380)）而**不重建**。所以「共用」在代码上是**结构性保证**，不是约定。
2. **Vulkan 下必须 `ContextVK` 非空才安全**：`std::static_pointer_cast<impeller::ContextVK>(ohos_context_->GetImpellerContext())`（[`platform_view_ohos.cpp:631-632`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L631-L632)）——`static_pointer_cast` 对空指针返回空指针、对**类型不符**的指针返回一个非空但错误的 `shared_ptr`。`GetImpellerContext()` 的实现在 [`context/ohos_context.cpp:42-44`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/context/ohos_context.cpp#L42-L44) 只 `return impeller_context_`，而 `impeller_context_` 只在 `OHOSContextVulkanImpeller` 构造末尾被 `SetImpellerContext(impeller_context)`（[`ohos_context_vulkan_impeller.cpp:85`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_context_vulkan_impeller.cpp#L85)）设置，且失败时 `is_valid_ = !!impeller_context`（`:86`）。唯一的守卫是 `PlatformViewOHOS` 构造里的 `FML_CHECK(ohos_context_->IsValid())`（[`platform_view_ohos.cpp:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L120)）——**而 FML_CHECK 在 OHOS 不 abort**（前批结论，[`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)）。后果：`impeller_context_` 为空时 `OHOSExternalTextureVulkan` 会以空 `ContextVK` 构造，`CreateDlImage` 里 `make_shared<OHBTextureSourceVK>(impeller_context_, nw_buffer)`（[`ohos_external_texture_vulkan.cpp:274`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.cpp#L274)）用空 ctx，`IsValid()` 返回 false 后 `return nullptr`（`:276-278`）→ 表现为「纹理注册成功但永远黑屏」，不是崩溃。这是**静默失败**，需要在 RVCT 或日志里找 `ContextVK::Create returned null`。
3. **`RegisterTexture` 必须早于 `NotifyCreated`**：注释就写在代码里——[`platform_view_ohos.cpp:164-171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L164-L171)，`for (auto [texture_id, external_texture] : all_external_texture_) { RegisterTexture(external_texture); ... }` 在 `PlatformView::NotifyCreated()`（`:192`，在 raster 任务里）**之前**执行。原因（注释原文）：「the onGrContextCreate method of the external texture will be called in PlatformView::NotifyCreated」——若顺序颠倒，`OnGrContextCreated`（[`ohos_external_texture.cpp:292`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L292)）会在纹理还没进 registry 时被调，`OH_NativeImage_SetOnFrameAvailableListener` 的重注册落在无效对象上。同样的循环在 `Preload` 里又出现一次（`:220`）。
4. **Vulkan 路径没有快照能力**：基类 `OHOSSurface::CreateSnapshotSurface` 恒 `return nullptr`（[`surface/ohos_surface.cpp:23-25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23-L25)），唯一覆写是 `OhosSurfaceGLSkia::CreateSnapshotSurface`（[`ohos_surface_gl_skia.cpp:327`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_surface_gl_skia.cpp#L327)）。`OHOSSnapshotSurfaceProducer::CreateSnapshotSurface`（[`surface/ohos_snapshot_surface_producer.cpp:18-21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_snapshot_surface_producer.cpp#L18-L21)）只是转发给 `ohos_surface_`，所以 Vulkan/Software 下 `PlatformViewOHOS::CreateSnapshotSurfaceProducer`（[`platform_view_ohos.cpp:523`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L523)）建出来的 producer 永远返回 nullptr → deferred image / 截图在 Vulkan 上不可用。

**为什么这么设计**　外部纹理的本质是「**surface 由 Flutter 造、由插件画、由 GPU 直接采样**」。Flutter 不能把 `OHNativeWindow*` 的生命周期交给插件（插件可能提前释放、或跨进程），所以由 `OH_NativeImage` 持有生产者端，Flutter 只借出一个 window 指针；消费端则用 `EGLImageKHR`/`VkImage` 直接引用同一块 `OH_NativeBuffer`，从而做到**一次拷贝都没有**。这也是唯一能在鸿蒙上把相机/视频/地图高效喂给 Flutter 的路径。

**常见误解**
1. ❌「`registerTexture` 会创建 GL 纹理」——不会。`registerTexture` 只建 `OH_NativeImage` + 生产者 window，并把纹理对象登记进 `rasterizer` 的 registry（[`shell.cc:1228-1241`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1228-L1241) 是 `PostTask` 到 raster 线程才真正 `RegisterTexture`）。GPU 资源要等 `OnGrContextCreated`（[`ohos_external_texture.cpp:292`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L292)）或第一次 `Paint`（`:136`）才分配。
2. ❌「Vulkan 与 GL 的纹理对象能互换」——不能，`OHOSExternalTextureGL::gl_resources_`（`.h:56`）与 `OHOSExternalTextureVulkan::vk_resources_`（`.h:29`）是两套完全独立的资源表，`CreateDlImage` 一个是 `SkImages::BorrowTextureFrom`、一个是 `impeller::DlImageImpeller::Make`。
3. ⚠️ `getTextureNativeWindowId` 返回的「windowId」**其实就是指针**（`GetProducerWindowId` 就是 `(uint64_t)producer_nativewindow_`），在 32 位/64 位截断上曾经是坑，所以才有 `getTextureNativeWindowPtr` 的 `bigint` 版本；`SurfaceTextureRegistryEntry.getNativeWindowId()` 已标 `@deprecated since 3.22`（`.../FlutterRenderer.ets:228-233`）。
4. ⚠️ `g_texture_platformview_map` 是**文件级全局 map**（`platform_view_ohos.cpp` 内，配 `g_map_mutex` 递归锁），不是 per-platform-view 成员；多引擎/多 PlatformView 共用一张表，靠 texture_id 区分。`UnRegisterExternalTexture`（`:714-729`）必须把它清掉，否则 `OnNativeImageFrameAvailable` 会 use-after-free（注释在 `:333-336`）。

### 3.8 阶段 H：平台视图——用 DV（DynamicView）承载原生组件

**做什么**　Dart 的 `PlatformView` widget 通过 `flutter/platform_views` 通道发 `create`，落地到 `PlatformViewsController.createForTextureLayer`（`.../plugin/platform/PlatformViewsController.ets:744`）：

1. `ensureValidRequest(request)`（`:760`）只校验 `direction`
2. `createPlatformView(request)`（`:777`）：`registry.getFactory(request.viewType)`（`PlatformViewRegistryImpl.getFactory`，`.../PlatformViewRegistryImpl.ets:49`）→ 用 `viewFactory.getCreateArgsCodec().decodeMessage(params.buffer)` 解参数（`:787`）→ `viewFactory.create(context, viewId, createParams)`（`:793`）→ 拿 `platformView.getView(): WrappedBuilder<[Params]>`（`PlatformView.ets:47` 抽象方法）
3. `configureForTextureLayerComposition`（`:822`）：
   - `textureId = textureRegistry.getTextureId()`（`:829`）
   - `surfaceId = textureRegistry.registerTexture(textureId).getSurfaceId().toString()`（`:830`）——**平台视图复用外部纹理那套 Surface**
   - `new PlatformViewWrapper()` + `setSurfaceId` + `setView`（`:825`/`:832`/`:835`）
   - `new EmbeddingNodeController()` + `nodeController.setRenderOption(platformView, surfaceId, NodeRenderType.RENDER_TYPE_TEXTURE, direction)`（`:840-841`）
   - 造一个 `DVModel("NodeContainer", ..., {width, height, nodeController, left, top})`（`:846-856`），`events.onBlur = () => textInputPlugin?.clearPlatformViewClient(viewId)`（`:864-866`）
   - `rootDVModel.children.push(viewWrapper.getDvModel())`（`:869`）+ `platformView.onFlutterViewAttached(this.rootDVModel)`（`:870`）
4. `FlutterView` 侧把 `dvModel` 接上：`this.dVModel = flutterEngine.getPlatformViewsController()?.getRootDvModel()`（`.../view/FlutterView.ets:955`），由 ArkUI 的 `DynamicView({...})` 渲染（`.../view/DynamicView/dynamicView.ets:238`）

`EmbeddingNodeController`（`.../embedding/ohos/EmbeddingNodeController.ets:30`）`extends NodeController`，内部用 `BuilderNode<[Params]>` + `WrappedBuilder` 把插件提供的 ArkUI 组件树挂到原生节点上，`NodeRenderType.RENDER_TYPE_TEXTURE` 表示「这个节点的内容通过 surfaceId 交给 Flutter 合成」。它还管可见面积事件（`setPlatformViewVisibleAreaEventCallback @ :75`）与失效/激活通知（`notifyPlatformViewInvisible @ :63`）。

**关键锚点**
- `PlatformViewsController` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:102`（1117 行，`implements PlatformViewsHandler`）
- `createForTextureLayer @ :744`、`createPlatformView @ :777`、`configureForTextureLayerComposition @ :822`、`attach @ :885`、`getRootDvModel @ :875`、`dispose @ :279`、`onTouch @ :590`、`onDetachedFromNapi @ :940`
- `PlatformViewWrapper @ .../PlatformViewWrapper.ets:24`；`PlatformView @ .../PlatformView.ets:36`；`EmbeddingNodeController @ .../EmbeddingNodeController.ets:30`
- 装配点：`FlutterEngine` 构造里 `platformViewsController.attach(context, renderer, dartExecutor)`（`.../embedding/engine/FlutterEngine.ets:135`），若外部传 null 则 `new PlatformViewsController()`（`:131`）

**为什么这么设计**　鸿蒙没有 Android 的 `SurfaceView`/`TextureView` 二分，也没有 iOS 的 `UIView` 子视图直嵌。ArkUI 给的唯一机制是 **NodeController + BuilderNode**（把一棵 ArkUI 组件树挂成一个可嵌入的原生节点）与 **DynamicView**（把节点树描述成数据）。于是 Flutter 的平台视图策略变成：**插件提供 ArkUI 组件（`WrappedBuilder`），Flutter 提供 `surfaceId`，由 `NodeRenderType.RENDER_TYPE_TEXTURE` 把节点内容渲进 surface，再由 Flutter 的纹理合成管线统一合成**。这样键盘、无障碍、手势都还是 ArkUI 原生的（因为节点真的在视图树里），而像素走纹理。注释也是这么写的：`PlatformViewWrapper.ets:14-23`「The view is embedded in the OHOS view hierarchy like a normal DynamicView, but it's projected onto a rendering target」。

**常见误解**
1. ❌「OHOS 有 hybrid composition」——`createForPlatformViewLayer`（`:134`）最后调 `configureForHybridComposition`（`:809-813`），函数体只有一行 Log 加注释「This path is not implemented yet on OHOS」。**只有 `TextureLayer` 一条路**。
2. ❌「`RootDvModelManager` 是平台视图的根容器」——不是。`PlatformViewsController` 自建 `rootDVModel`（`:115-116`），`FlutterView` 取它（`FlutterView.ets:955`）；`RootDvModeManager`（`.../RootDvModelManager.ets:20`）全树**零引用**，是死代码。
3. ⚠️ `onDetachedFromNapi`（`:940`）与 `onPreEngineRestart`（`:948`）都调 `diposeAllViews()`（注意源码里拼写就是 `dipose`，`:996`），后者遍历 `viewWrappers.keys()` 逐个 `dispose`；但 `dispose` 只清 wrapper/nodeController，**不会** unregister 那次 `registerTexture` 拿到的纹理——纹理的回收依赖 `release()` 或引擎侧的 `UnregisterTexture`。
4. ⚠️ `createForTextureLayer` 返回的是 `textureId`（`:751` 存进 `viewIdWithTextureId`），不是 surfaceId；Dart 侧用它建 `Texture` widget。

### 3.9 阶段 I：大消息的线程与拷贝——实测结论

**做什么**　把「一次平台调用」的全部拷贝点列清楚（`grep Sendable` / `ArrayBuffer` / `structuredClone` 的实测结果）：

| 段 | 是否拷贝 | 证据 |
|---|---|---|
| ArkTS `encodeMessage` 出 `ArrayBuffer` | 必然分配（初始 1024B，1.5x 扩容） | `.../StandardMessageCodec.ets:72`、`.../util/ByteBuffer.ets:107-120` |
| `ByteBuffer.buffer` 截断 | **多一次**（`slice(0, mByteOffset)`） | `.../util/ByteBuffer.ets:78-80` |
| NAPI 取参 `GetArrayBuffer` | 不拷贝（只取指针） | [`engine/src/flutter/fml/platform/ohos/napi_util.cc:191-217`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L191-L217) |
| C++ `MallocMapping::Copy` | **拷贝 1** | [`platform_view_ohos.cpp:401-402`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L401-L402) |
| C++ → Dart `DartByteData::Create` | **拷贝 2** | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:29`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L29) |
| 回程 `napi::CreateArrayBuffer` | **拷贝 3**（`memcpy(data, inputData, dataSize)`） | [`napi_util.cc:232`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L232) |
| 回程 `MallocMapping::Copy(response_data, +position)` | **拷贝 4** | [`napi/platform_view_ohos_napi.cpp:281-282`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L281-L282) |
| Worker 路径 `postMessageWithSharedSendable(taskState, [taskState.message])` | **零拷贝**（transfer list 转移所有权） | `.../dart/DartMessenger.ets:403` |
| Worker 回程 `workerPort.postMessage(result, [result])` | **零拷贝**（同上） | `.../workers/PlatformChannelWorker.ets:30` |
| taskpool 路径 `taskpool.execute(task, handler, message, ...)` | **结构化克隆**（ArkTS 运行时行为，本树不可验） | `.../dart/DartMessenger.ets:357`/`:430` |
| `structuredClone` 显式调用 | **全树 0 处** | 实测 grep 无命中 |

**结论**：**主链路（MethodChannel/BasicMessageChannel/EventChannel 的默认路径）不是零拷贝，一次往返至少 4 次整包拷贝**；零拷贝只在 `isSingleThreadMode(true)` 强制 Worker 时出现，且只在 ArkTS↔ArkTS 那一段。

**线程**：
- 上行：`invokeMethod` 在调用者线程（插件通常就是 ArkUI 主线程）→ NAPI 同步执行 → `MallocMapping::Copy` 在该线程 → `Shell::OnPlatformViewDispatchPlatformMessage` 判线程（debug 下打警告）→ `RunNowAndFlushMessages(UITaskRunner, ...)`。
- 下行：`Shell::OnEngineHandlePlatformMessage` 在 UI 线程 → `PostTask(platform_runner)`。**因为 `merged_platform_ui_thread` 默认 kEnabled（[`common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)），`ui_runner == platform_runner`（[`ohos_shell_holder.cpp:223-228`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L223-L228)），所以这一次 PostTask 是「同线程排队」而不是真的跨线程**——`fml::TaskRunner::RunNowOrPostTask` 与 `PostTask` 的区别在这里被抹平了。
- 所以 **ArkTS 通道 handler 永远在 ArkUI 主线程执行**，除非显式传 `taskQueue`（此时落到 Worker 或 taskpool 线程）。

**为什么这么设计**　合并线程的收益是省掉 platform↔UI 的两次跨线程切换与一次队列往返（鸿蒙的 ArkTS 线程与 native 线程本来就是同一个，强行分离只会增加 hop）；代价是**通道 handler 阻塞会直接冻结 ArkUI 渲染**，且 Dart UI 线程的排空（`RunNowAndFlushMessages` 那个「补一个空任务」的技巧，[`engine/src/flutter/fml/task_runner.cc:67-79`](../../../flutter_ohos/engine/src/flutter/fml/task_runner.cc#L67-L79)）与 handler 在同一线程上争时间片。

**常见误解**
1. ❌「`PostTask` 到 platform runner 一定是异步的」——合并线程下 `RunsTasksOnCurrentThread()` 为真，任务要么立即跑要么排在当前线程队列尾，`fml::AutoResetWaitableEvent` 之类的等待在同线程会**立即返回**（`UnRegisterExternalTexture` 里 `:722-725` 的 latch 就是靠这个不死的）。
2. ❌「`ensureRunningOnMainThread()` 保证了线程」——`FlutterNapi.ets:279-281` 的 `private ensureRunningOnMainThread(): void {}` **是空函数**；Android 的 `FlutterJNI.ensureRunningOnMainThread()` 会真的检查并抛错。所以 OHOS 上「线程断言」全部不存在，误用只会静默。
3. ⚠️ Android 侧对 direct ByteBuffer 有强约束：`invokePlatformMessageResponseCallback` 里 `if (!message.isDirect()) throw new IllegalArgumentException("Expected a direct ByteBuffer.")`（[`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1163`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1163)）。OHOS 没有这个检查（`GetArrayBuffer` 只验类型），因为 ArkTS 的 `ArrayBuffer` 没有 direct/heap 之分——这是**平台能力差异导致的契约放宽**，不是漏写。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `MethodChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:34` | ets | 方法通道类，本流程 entry_anchor |
| 2 | `invokeMethod` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:62` | ets | 上行起点：encodeMethodCall + messenger.send |
| 3 | `setMethodCallHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:78` | ets | 下行注册点，null 表示注销 |
| 4 | `IncomingResultHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:152` | ets | 收 Dart 响应；reply==null → notImplemented |
| 5 | `IncomingMethodCallHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets:195` | ets | 收 Dart 调用；notImplemented 时 reply(null) |
| 6 | `BinaryMessenger` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/BinaryMessenger.ets:151` | ets | 通道宿主接口，只有 send/setMessageHandler/makeBackgroundTaskQueue |
| 7 | `send` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/BinaryMessenger.ets:177` | ets | 带 callback 的重载，上行实际走的签名 |
| 8 | `setMessageHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/BinaryMessenger.ets:195` | ets | 可传 SendableBinaryMessageHandler + taskQueue + args |
| 9 | `SendableBinaryMessageHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/SendableBinaryMessageHandler.ets:15` | ets | extends lang.ISendable，跨 Worker 的唯一 handler 形状 |
| 10 | `BasicMessageChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/BasicMessageChannel.ets:31` | ets | 裸消息通道；CHANNEL_BUFFERS_CHANNEL 在 :35 |
| 11 | `EventChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/EventChannel.ets:32` | ets | 事件流通道，onListen/onCancel 双向 |
| 12 | `MessageCodec` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MessageCodec.ets:15` | ets | 编解码接口：encodeMessage/decodeMessage |
| 13 | `StandardMessageCodec` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/StandardMessageCodec.ets:61` | ets | 默认二进制格式，与 Dart 侧逐字节兼容 |
| 14 | `encodeMessage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/StandardMessageCodec.ets:71` | ets | 从 1024B 起步，writeValue 后 slice 出结果 |
| 15 | `encodeMethodCall` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/StandardMethodCodec.ets:45` | ets | 把 MethodCall 编成 0x00 成功信封的 method 调用体 |
| 16 | `decodeEnvelope` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/StandardMethodCodec.ets:131` | ets | flag 0=成功 1=错误；信封损坏抛 Error |
| 17 | `SendableStandardMessageCodec` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/SendableStandardMessageCodec.ets:64` | ets | @Sendable 标注（:63），比非 Sendable 版少了环检测 |
| 18 | `BackgroundMethodChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/BackgroundMethodChannel.ets:33` | ets | 后台变体；notImplemented 发空 buffer 而非 null |
| 19 | `SendableMethodCodec` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/SendableMethodCodec.ets:25` | ets | extends ISendable 的 MethodCodec 接口 |
| 20 | `checkWriteCapacity` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/util/ByteBuffer.ets:107` | ets | 1.5x 或 +slen+512 扩容，大消息必走 |
| 21 | `DartExecutor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartExecutor.ets:41` | ets | implements BinaryMessenger；构造时注册 flutter/isolate（:63） |
| 22 | `onAttachedToNAPI` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartExecutor.ets:80` | ets | 把 DartMessenger 装成 FlutterNapi 的 platformMessageHandler |
| 23 | `DartMessenger` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:36` | ets | implements BinaryMessenger + PlatformMessageHandler，唯一持有 FlutterNapi |
| 24 | `send` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:107` | ets | 分配 replyId、登记 pendingReplies、调 FlutterNapi |
| 25 | `dispatchMessageToQueue` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:133` | ets | 有 taskQueue 时走异步；TaskState 用 as ESObject 绕过类型 |
| 26 | `invokeHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:144` | ets | 同步执行 handler；无 handler 时回 EmptyResponse |
| 27 | `handleMessageFromDart` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:166` | ets | 下行分发点，按 channel 查 Map |
| 28 | `handlePlatformMessageResponse` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:182` | ets | 回程终点：pendingReplies 取 callback 并调用 |
| 29 | `postMessageWithSharedSendable` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/DartMessenger.ets:403` | ets | 唯一零拷贝路径：transfer list 转移 message 所有权 |
| 30 | `PlatformMessageHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/dart/PlatformMessageHandler.ets:15` | ets | ets 侧接口：handleMessageFromDart + handlePlatformMessageResponse |
| 31 | `setPlatformMessageHandler` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:219` | ets | 挂载/卸载 DartMessenger 的唯一入口 |
| 32 | `dispatchPlatformMessage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:313` | ets | 上行第 6 段：调 nativeDispatchPlatformMessage |
| 33 | `invokePlatformMessageResponseCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:356` | ets | 有数据响应；对应 C++ Complete |
| 34 | `invokePlatformMessageEmptyResponseCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:335` | ets | 空响应；对应 C++ CompleteEmpty（Dart 收到 null） |
| 35 | `handlePlatformMessage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:540` | ets | C++ 反向 InvokeJsMethod 的落点，预热期入队 |
| 36 | `processPendingMessages` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:568` | ets | 首帧后把预热期积压的消息放出来 |
| 37 | `FlutterNapi` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:58` | ets | ArkTS↔C++ 主门面；`import flutter from 'libflutter.so'`（:7） |
| 38 | `ensureRunningOnMainThread` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:279` | ets | 空函数体——OHOS 不做线程断言 |
| 39 | `registerTexture` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/TextureRegistry.ets:23` | ets | 纹理注册接口；与 SurfaceTextureEntry 配对 |
| 40 | `unregisterTexture` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/TextureRegistry.ets:50` | ets | 注销；release() 的最终落点 |
| 41 | `getNativeWindowId` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/TextureRegistry.ets:68` | ets | 注释明确：返回值就是 native 的 OHNativeWindow* |
| 42 | `FlutterRenderer` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/renderer/FlutterRenderer.ets:21` | ets | TextureRegistry 的唯一实现 |
| 43 | `registerTexture` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/renderer/FlutterRenderer.ets:57` | ets | 一次调用拿 surfaceId + windowId + windowPtr 三件套 |
| 44 | `SurfaceTextureRegistryEntry` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/renderer/FlutterRenderer.ets:193` | ets | 插件持有的句柄；release 调 unregisterTexture（:276） |
| 45 | `FlutterEngineConnectionRegistry` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineConnectionRegistry.ets:41` | ets | 真正的插件注册表：PluginRegistry + AbilityControlSurface |
| 46 | `add` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineConnectionRegistry.ets:67` | ets | 幂等 add + onAttachedToEngine + 鸭子类型探测 AbilityAware |
| 47 | `attachToAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineConnectionRegistry.ets:174` | ets | 换 Ability 时先 detach 旧的再回调所有 AbilityAware |
| 48 | `PluginRegistry` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/plugins/PluginRegistry.ets:17` | ets | 接口：add/addList/has/get/remove/removeList/removeAll |
| 49 | `FlutterPlugin` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/plugins/FlutterPlugin.ets:58` | ets | getUniqueClassName + onAttachedToEngine/onDetachedFromEngine |
| 50 | `getBinaryMessenger` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/plugins/FlutterPlugin.ets:140` | ets | 插件拿 BinaryMessenger 的官方入口 |
| 51 | `onAttachedToAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/plugins/ability/AbilityAware.ets:32` | ets | 对应 Android ActivityAware.onAttachedToActivity |
| 52 | `getAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/plugins/ability/AbilityPluginBinding.ets:20` | ets | 插件拿 UIAbility 的唯一官方入口 |
| 53 | `PlatformViewsController` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:102` | ets | implements PlatformViewsHandler，1117 行 |
| 54 | `createForTextureLayer` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:744` | ets | 唯一可用的平台视图路径（hybrid 是 stub） |
| 55 | `configureForTextureLayerComposition` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:822` | ets | registerTexture 拿 surfaceId → NodeContainer DVModel |
| 56 | `configureForHybridComposition` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:809` | ets | 显式 stub：只有一行 Log |
| 57 | `attach` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:885` | ets | 注入 context/textureRegistry/dartExecutor 并建 PlatformViewsChannel |
| 58 | `PlatformViewWrapper` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewWrapper.ets:24` | ets | 持 dvModel/surfaceId/direction/touchProcessor |
| 59 | `PlatformView` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformView.ets:36` | ets | 抽象类，getView() 返回 WrappedBuilder<[Params]> |
| 60 | `registerViewFactory` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewRegistryImpl.ets:35` | ets | viewType → factory 的唯一注册点 |
| 61 | `EmbeddingNodeController` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/EmbeddingNodeController.ets:30` | ets | extends NodeController，BuilderNode + RENDER_TYPE_TEXTURE |
| 62 | `addDvModel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/RootDvModelManager.ets:37` | ets | 静态单例根容器，全树零引用（死代码） |
| 63 | `flutter/accessibility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:28` | ets | CHANNEL_NAME；BasicMessageChannel + StandardMessageCodec |
| 64 | `flutter/keyboard` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyboardChannel.ets:20` | ets | CHANNEL_NAME；下行 getKeyboardState |
| 65 | `flutter/keyevent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/KeyEventChannel.ets:27` | ets | CHANNEL_NAME；上行按键事件 |
| 66 | `flutter/lifecycle` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/LifecycleChannel.ets:23` | ets | CHANNEL_NAME；StringCodec；C++ 侧还有 GPU 回收旁路 |
| 67 | `flutter/localization` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/LocalizationChannel.ets:27` | ets | CHANNEL_NAME；JSONMethodCodec |
| 68 | `flutter/nativevsync` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:41` | ets | CHANNEL_NAME；鸿蒙 LTPO 增量通道 |
| 69 | `flutter/platform` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/PlatformChannel.ets:31` | ets | CHANNEL_NAME；SystemChrome 全家 |
| 70 | `flutter/restoration` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/RestorationChannel.ets:37` | ets | CHANNEL_NAME；可被 waitForRestorationData 挂起 |
| 71 | `flutter/sensitivecontent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SensitiveContentChannel.ets:20` | ets | CHANNEL_NAME；Android 侧也存在同名通道 |
| 72 | `flutter/settings` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SettingsChannel.ets:36` | ets | CHANNEL_NAME；JSONMessageCodec 单向上行 |
| 73 | `flutter/split_view_config_system` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SplitViewConfigSystemChannel.ets:15` | ets | 鸿蒙增量：分屏配置 + 图标 base64 |
| 74 | `flutter/status_bar` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/StatusBarClickChannel.ets:13` | ets | 鸿蒙增量：状态栏点击 → handleScrollToTop |
| 75 | `flutter/textinput` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/TextInputChannel.ets:45` | ets | CHANNEL_NAME；1068 行，IMU/IME 全协议 |
| 76 | `flutter/displaymetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/DisplayMetricsChannel.ets:68` | ets | 内联通道名；按页 DPI |
| 77 | `flutter/navigation` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NavigationChannel.ets:55` | ets | 内联通道名；JSONMethodCodec |
| 78 | `flutter/mousecursor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/MouseCursorChannel.ets:73` | ets | 内联通道名；activateSystemCursor |
| 79 | `flutter/platform_views` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/PlatformViewsChannel.ets:43` | ets | 内联通道名；平台视图全协议 |
| 80 | `flutter/system` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/SystemChannel.ets:32` | ets | memoryPressure；与 Android 同名同码，**不是基类** |
| 81 | `flutter/test` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/TestChannel.ets:26` | ets | 测试回显，**不是空壳** |
| 82 | `TextureRegistry` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/index.ets:100` | ets | 公开导出面：纹理接口对第三方插件可见 |
| 83 | `FlutterPlugin` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/index.ets:23` | ets | 公开导出面：插件接口（export \*） |
| 84 | `nativeRegisterTexture` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:319` | ets | 纹理注册的 ArkTS 类型声明（(id,textureId)=>number） |
| 85 | `nativeSetAccessibilityFeatures` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:470` | ets | 声明为 (flags,responseId)，与 cpp 读参语义不符 |
| 86 | `PlatformMessageHandlerOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) | cpp | 平台消息处理器，本流程 exit_anchor |
| 87 | `DoesHandlePlatformMessageOnPlatformThread` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:27`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L27) | cpp | 恒 true（Android 为 false），合并线程下恒真 |
| 88 | `HandlePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L19) | cpp | 分配 response_id、存 pending_responses_、PostTask |
| 89 | `InvokePlatformMessageResponseCallback` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:35`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L35) | cpp | 找 response → Complete(mapping) |
| 90 | `InvokePlatformMessageEmptyResponseCallback` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:57`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L57) | cpp | 找 response → CompleteEmpty() |
| 91 | `PlatformMessageResponseOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.h#L20) | cpp | 持 response_id + napi_facade + platform_runner |
| 92 | `Complete` | [`engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp:24`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp#L24) | cpp | PostTask 携带 mapping，最终 napi CreateArrayBuffer |
| 93 | `CompleteEmpty` | [`engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp:35`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_response_ohos.cpp#L35) | cpp | PostTask 传 nullptr → ArkTS 收到 null |
| 94 | `nativeDispatchPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L128) | cpp | argc=5；GetArrayBuffer 不拷贝，只取指针 |
| 95 | `nativeDispatchEmptyPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L92) | cpp | argc=3；走 PlatformMessage 的 has_data_=false 构造 |
| 96 | `nativeInvokePlatformMessageEmptyResponseCallback` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:206`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L206) | cpp | argc=2；直接转 PlatformMessageHandlerOHOS |
| 97 | `nativeInvokePlatformMessageResponseCallback` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:240`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L240) | cpp | argc=4；MallocMapping::Copy(ptr, +position) 在 :281 |
| 98 | `FlutterViewHandlePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:338`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L338) | cpp | InvokeJsMethod(ref, "handlePlatformMessage", 4) 在 :386 |
| 99 | `FlutterViewHandlePlatformMessageResponse` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:308`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L308) | cpp | data==nullptr 时 callbackParam[1]=NULL（:323） |
| 100 | `nativeRegisterTexture` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1723`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1723) | cpp | 纹理注册入口（index.d.ets:319 已有声明，三方一致） |
| 101 | `nativeUnregisterTexture` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1744`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1744) | cpp | → UnRegisterExternalTexture |
| 102 | `nativeGetTextureWindowId` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1759`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1759) | cpp | int64 版本（指针截断风险） |
| 103 | `nativeGetTextureWindowPtr` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1781`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1781) | cpp | bigint 版本，3.22 后的正确形态 |
| 104 | `nativeSetExternalNativeImage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1843`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1843) | cpp | 已有声明（index.d.ets:348），@deprecated |
| 105 | `nativeMarkTextureFrameAvailable` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1928`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1928) | cpp | 实现+注册但零 ArkTS 调用点 |
| 106 | `SetPlatformTaskRunner` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2101`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2101) | cpp | 唯一写入 platform_task_runner_ 的点；全树无读取 |
| 107 | `platform_task_runner_` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h:314`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L314) | cpp | write-only 字段，派生引擎未设 |
| 108 | `DispatchPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:394`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L394) | cpp | 第 1 次拷贝 MallocMapping::Copy 在 :401；lifecycle 旁路在 :400 |
| 109 | `DispatchEmptyPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:413`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L413) | cpp | 造无 data 的 PlatformMessage，response 相同 |
| 110 | `HandlePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:474`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L474) | cpp | 直接转 platform_message_handler_ |
| 111 | `HandleLifecyclePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:1017`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L1017) | cpp | 按 channel 名拦 flutter/lifecycle 做 GPU 回收 |
| 112 | `CreateExternalTexture` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:615`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L615) | cpp | RenderingApi 二选一：kOpenGLES→GL，kImpellerVulkan→Vulkan |
| 113 | `RegisterExternalTexture` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:645`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L645) | cpp | 返回 producer surfaceId；null 则返回 0 |
| 114 | `OnNativeImageFrameAvailable` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:663`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L663) | cpp | OH_NativeImage 回调入口，PostTask 后 MarkTextureFrameAvailable |
| 115 | `UnRegisterExternalTexture` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:714`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L714) | cpp | 清 map + UnregisterTexture + 等 raster latch |
| 116 | `platform_message_handler_` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L116) | cpp | 唯一构造点，注入 napi facade + platform runner |
| 117 | `NotifyCreate` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) | cpp | RegisterTexture 循环在 :164-171，早于 :192 的 NotifyCreated |
| 118 | `OHOSExternalTexture` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.h#L25) | cpp | 基类，继承 flutter::Texture；纯虚钩子 CreateDlImage/SetGPUFence |
| 119 | `OHOSExternalTexture::OHOSExternalTexture` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:86`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L86) | cpp | OH_NativeImage_Create（:89）+ AcquireNativeWindow（:95） |
| 120 | `GetProducerSurfaceId` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:336`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L336) | cpp | OH_NativeImage_GetSurfaceId，返回给 ArkTS 建 EGLSurface |
| 121 | `GetProducerWindowId` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:350`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L350) | cpp | 直接 (uint64_t)producer_nativewindow_，即指针值 |
| 122 | `MarkNewFrameAvailable` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:213`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L213) | cpp | frame gate 打开时只 drain 不调度帧 |
| 123 | `OnGrContextCreated` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp:292`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L292) | cpp | NotifyCreated 内被调，故必须先 RegisterTexture |
| 124 | `OHOSExternalTextureGL` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) | cpp | GL 实现，gl_resources_ 在 :56 |
| 125 | `CreateEGLImage` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.cpp:182`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.cpp#L182) | cpp | eglCreateImageKHR + EGL_NATIVE_BUFFER_OHOS（:197） |
| 126 | `OHOSExternalTextureVulkan` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.h:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.h#L19) | cpp | Vulkan 实现，vk_resources_ 在 :29 |
| 127 | `CreateDlImage` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.cpp:268`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.cpp#L268) | cpp | OHBTextureSourceVK + TextureVK，空 ctx 时静默返回 nullptr |
| 128 | `nativeDispatchPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:63`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L63) | cpp | 导出表条目；78 条目 / 77 唯一名 |
| 129 | `nativeSetFontWeightScale` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:160`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L160) | cpp | 重复注册第一处（同函数指针，行为等价） |
| 130 | `nativeSetFontWeightScale` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:203`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L203) | cpp | 重复注册第二处 |
| 131 | `SetPlatformTaskRunner` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:258`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L258) | cpp | 主构造函数唯一设置点 |
| 132 | `OHOSShellHolder` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:296`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L296) | cpp | 派生引擎构造函数，未调 SetPlatformTaskRunner |
| 133 | `GetPlatformMessageHandler` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h:71`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L71) | cpp | 转 shell_->GetPlatformMessageHandler() |
| 134 | `BuildScaledAxisPacket` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L92) | cpp | 轴事件打包（FLOW-08 边界，仅作对照） |
| 135 | `CreateSnapshotSurface` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.cpp#L23) | cpp | 恒 return nullptr：Vulkan/Software 无快照 |
| 136 | `GetArrayBuffer` | [`engine/src/flutter/fml/platform/ohos/napi_util.cc:191`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L191) | cpp | 只取指针 + 长度，不拷贝 |
| 137 | `CreateArrayBuffer` | [`engine/src/flutter/fml/platform/ohos/napi_util.cc:219`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L219) | cpp | memcpy（:232）：回程的拷贝点 |
| 138 | `InvokeJsMethod` | [`engine/src/flutter/fml/platform/ohos/napi_util.cc:236`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L236) | cpp | 所有 C++→ArkTS 回调的统一出口 |
| 139 | `OnEngineHandlePlatformMessage` | [`engine/src/flutter/shell/common/shell.cc:1412`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1412) | cpp | UI 线程入口，DCHECK 在 :1415 |
| 140 | `OnPlatformViewDispatchPlatformMessage` | [`engine/src/flutter/shell/common/shell.cc:1127`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1127) | cpp | debug 下检查非 platform 线程；RunNowAndFlushMessages 在 :1156 |
| 141 | `OnPlatformViewRegisterTexture` | [`engine/src/flutter/shell/common/shell.cc:1228`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1228) | cpp | PostTask 到 raster 线程才真正 RegisterTexture |
| 142 | `OnPlatformViewMarkTextureFrameAvailable` | [`engine/src/flutter/shell/common/shell.cc:1259`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1259) | cpp | 帧可用 → raster 线程 |
| 143 | `Shell::Spawn` | [`engine/src/flutter/shell/common/shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637) | cpp | 派生引擎共用父 runners（:659） |
| 144 | `DoesHandlePlatformMessageOnPlatformThread` | [`engine/src/flutter/shell/common/platform_message_handler.h:32`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_message_handler.h#L32) | cpp | 基类纯虚；「是否总在 platform 线程」 |
| 145 | `RegisterTexture` | [`engine/src/flutter/shell/common/platform_view.cc:146`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_view.cc#L146) | cpp | 转 delegate_.OnPlatformViewRegisterTexture |
| 146 | `PlatformMessageResponse` | [`engine/src/flutter/lib/ui/window/platform_message_response.h:16`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message_response.h#L16) | cpp | Complete/CompleteEmpty 两个纯虚（:22/:23） |
| 147 | `CompleteEmpty` | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:103`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L103) | cpp | Dart 侧实现只 `return Dart_Null()` |
| 148 | `ToByteData` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:29`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_configuration.cc#L29) | cpp | DartByteData::Create = 第 2 次拷贝 |
| 149 | `merged_platform_ui_thread` | [`engine/src/flutter/common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) | cpp | 默认 kEnabled：UI 线程 == Platform 线程 |
| 150 | `PlatformMessageHandlerAndroid` | [`engine/src/flutter/shell/platform/android/platform_message_handler_android.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_message_handler_android.h#L18) | cpp | Android 对照：DoesHandle... 返回 false（:23） |
| 151 | `FlutterViewHandlePlatformMessage` | [`engine/src/flutter/shell/platform/android/jni/platform_view_android_jni.h:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/jni/platform_view_android_jni.h#L45) | cpp | Android JNI facade：直接调用而非 PostTask |
| 152 | `PlatformMessageResponseAndroid` | [`engine/src/flutter/shell/platform/android/platform_message_response_android.h:16`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_message_response_android.h#L16) | cpp | Android 对照：Complete/CompleteEmpty 两个覆写，无 NAPI/NewArrayBuffer 步骤 |
| 153 | `DoesHandlePlatformMessageOnPlatformThread` | [`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.h:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.h#L22) | cpp | iOS 对照：非 inline，有独立定义 |
| 154 | `statusBar` | [`packages/flutter/lib/src/services/system_channels.dart:211`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L211) | dart | Dart 侧声明 flutter/status_bar（OptionalMethodChannel + JSONMethodCodec） |
| 155 | `sensitiveContent` | [`packages/flutter/lib/src/services/system_channels.dart:629`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L629) | dart | Dart 侧声明 flutter/sensitivecontent |
| 156 | `displayMetrics` | [`packages/flutter/lib/src/services/system_channels.dart:463`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L463) | dart | Dart 侧声明 flutter/displaymetrics |
| 157 | `nativeVsync` | [`packages/flutter/lib/src/services/system_channels.dart:632`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L632) | dart | Dart 侧声明 flutter/nativevsync |
| 158 | `system` | [`packages/flutter/lib/src/services/system_channels.dart:405`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L405) | dart | Dart 侧声明 flutter/system（memoryPressure） |
| 159 | `_systemChannelName` | [`packages/flutter/lib/src/services/split_view_config_loader.dart:25`](../../../flutter_ohos/packages/flutter/lib/src/services/split_view_config_loader.dart#L25) | dart | 鸿蒙定制 loader 声明 split_view_config_system |
| 160 | `_handleStatusBarActions` | [`packages/flutter/lib/src/widgets/binding.dart:1197`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1197) | dart | handleScrollToTop 的框架侧消费点（注册在 :653） |
| 161 | `MissingPluginException` | [`packages/flutter/lib/src/services/platform_channel.dart:365`](../../../flutter_ohos/packages/flutter/lib/src/services/platform_channel.dart#L365) | dart | result==null ⇒ MissingPluginException，Empty 变体的协议依据 |
| 162 | `decodeEnvelope` | [`packages/flutter/lib/src/services/message_codecs.dart:635`](../../../flutter_ohos/packages/flutter/lib/src/services/message_codecs.dart#L635) | dart | 空信封抛 FormatException（:637-639），故空 buffer 不是合法成功 |
| 163 | `getPlugins` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:418` | ets | 插件挂载的公开入口 |
| 164 | `addPlugin` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:608` | ets | 宿主侧 addPlugin 最终落到 getPlugins().add |

---

## 5. 三语言边界说明

本流程是 **ets ↔ cpp 主战场**。下面 **12 对**成对锚点，每对给 ets 侧与 cpp 侧各一个（均为完整相对路径）。

**对 1 · 上行派发（有数据）**　ets `FlutterNapi.dispatchPlatformMessage` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:313`
→ cpp `nativeDispatchPlatformMessage` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L128)。
ets 4 形参 + 前置 `nativeShellHolderId` = 5 实参，cpp `argc=5`，`index.d.ets:169` 声明 5 参，三方一致。cpp 侧 `GetArrayBuffer` 只取指针（[`napi_util.cc:191`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L191)），拷贝发生在 `MallocMapping::Copy`。

**对 2 · 上行派发（空消息）**　ets `FlutterNapi.dispatchEmptyPlatformMessage` @ `.../FlutterNapi.ets:288`
→ cpp `nativeDispatchEmptyPlatformMessage` @ `.../napi/platform_view_ohos_napi.cpp:92`。
3 实参，cpp `argc=3`，`index.d.ets:177` 一致。注意它构造的是 `has_data_ == false` 的 `PlatformMessage`（[`engine/src/flutter/lib/ui/window/platform_message.cc:18-23`](../../../flutter_ohos/engine/src/flutter/lib/ui/window/platform_message.cc#L18-L23)），语义是「请 Dart 重拉」而非「发空包」。

**对 3 · 响应回程（有数据）**　ets `FlutterNapi.invokePlatformMessageResponseCallback` @ `.../FlutterNapi.ets:356`
→ cpp `nativeInvokePlatformMessageResponseCallback` @ `.../napi/platform_view_ohos_napi.cpp:240`。
4 实参，`argc=4`，`index.d.ets:152` 一致。cpp 用 `position` 而不是 `message_lenth` 决定拷贝长度（`napi:281-282`）——ArkTS 侧传的是 `reply.byteLength`（`DartMessenger.ets:278`），两者一致；若将来有人改成传 buffer 容量会静默越界。

**对 4 · 响应回程（空）**　ets `FlutterNapi.invokePlatformMessageEmptyResponseCallback` @ `.../FlutterNapi.ets:335`
→ cpp `nativeInvokePlatformMessageEmptyResponseCallback` @ `.../napi/platform_view_ohos_napi.cpp:206`。
2 实参，`argc=2`，`index.d.ets:159` 一致。这条路径的终点是 `CompleteEmpty()` → ArkTS 收到 JS `null`（`napi:323-324`），而 `null` 在 Dart 侧等于 `MissingPluginException`（[`platform_channel.dart:365`](../../../flutter_ohos/packages/flutter/lib/src/services/platform_channel.dart#L365)）。

**对 5 · 下行消息（C++ 反向调 ArkTS）**　ets `FlutterNapi.handlePlatformMessage` @ `.../FlutterNapi.ets:540`
→ cpp `FlutterViewHandlePlatformMessage` @ `.../napi/platform_view_ohos_napi.cpp:338`。
反向，`InvokeJsMethod(ref_napi_obj_, "handlePlatformMessage", 4)`（`napi:386`），方法名字符串是唯一的耦合点——**没有类型检查，改名即静默断链**。回程对应 `handlePlatformMessageResponse`（`.../FlutterNapi.ets:526`）↔ `FlutterViewHandlePlatformMessageResponse`（`napi:308`）。

**对 6 · 纹理注册**　ets `FlutterNapi.registerTexture` @ `.../FlutterNapi.ets:919`
→ cpp `nativeRegisterTexture` @ `.../napi/platform_view_ohos_napi.cpp:1723`。
ets 1 形参 + 前置 shellHolderId = 2 实参，`argc=2`；`index.d.ets:319` 声明返回 `number`（surfaceId），cpp `napi_create_int64(env, surfaceId, &res)`。注意：它**不是** 13 项「实现了没声明」之一——`index.d.ets:319` 有声明。13 项里唯一的纹理相关项是 `nativeMarkTextureFrameAvailable`（见 §3.7 与 §8 第 5 条）。

**对 7 · 纹理注销**　ets `FlutterNapi.unregisterTexture` @ `.../FlutterNapi.ets:860`
→ cpp `nativeUnregisterTexture` @ `.../napi/platform_view_ohos_napi.cpp:1744`。
→ `PlatformViewOHOS::UnRegisterExternalTexture`（[`platform_view_ohos.cpp:714`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L714)）。注意 cpp 侧会 `AutoResetWaitableEvent` 等一次 raster 线程（`:722-725`）——这是**真正的跨线程等待**（platform → raster），与消息回传那次「同线程 PostTask」不同，合并线程模型并不消除它。

**对 8 · 取生产者 window 指针**　ets `FlutterNapi.getTextureNativeWindowPtr` @ `.../FlutterNapi.ets:950`
→ cpp `nativeGetTextureWindowPtr` @ `.../napi/platform_view_ohos_napi.cpp:1781`。
bigint 版本；`index.d.ets:337` 声明返回 `bigint`，cpp 用 `napi_create_bigint_uint64`。旧版 `getTextureNativeWindowId`（ets `:932` ↔ cpp `:1759`）是 int64，指针高 32 位会丢，故 3.22 后被 deprecate（`TextureRegistry.ets:63-68` 的注释）。

**对 9 · 像素图纹理**　ets `FlutterNapi.registerPixelMap` @ `.../FlutterNapi.ets:874`
→ cpp `nativeRegisterPixelMap` @ `.../napi/platform_view_ohos_napi.cpp:1957`。
3 实参（像素图对象直接过 NAPI）；cpp 用 `OH_PixelMap_InitNativePixelMap` + `OH_PixelmapNative_GetNativeBuffer`（`napi:1942-1955`）把 ArkTS 的 `PixelMap` 变成 `NativePixelMap*` + `OH_NativeBuffer*`，再走 `RegisterExternalTextureByPixelMap`（[`platform_view_ohos.cpp:731`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L731)）。**这条路径不需要插件自建 surface**。

**对 10 · 平台视图开关**　ets `PlatformViewsController.createForTextureLayer` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/platform/PlatformViewsController.ets:744`
→ cpp `PlatformViewOHOS::CreateExternalTexture` @ [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:615`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L615)。
ets 侧 `registerTexture(textureId).getSurfaceId()`（`:830`）与 cpp 侧 `GetProducerSurfaceId()`（[`ohos_external_texture.cpp:336`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L336)）是同一个 surfaceId 的两端；ets 拿它去 `EmbeddingNodeController.setRenderOption`，cpp 拿它去做 EGLImage/VkImage。

**对 11 · 插件绑定里的 messenger ↔ 平台消息处理器**　ets `FlutterPluginBinding.getBinaryMessenger` @ `.../plugins/FlutterPlugin.ets:140`
→ cpp `PlatformMessageHandlerOHOS` @ [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21)。
这是一对**方向互补**的接口：ArkTS 的 `BinaryMessenger`（上行 send + 下行 setMessageHandler 合一）在 cpp 侧被拆成**两组**——4 个 static NAPI 函数（`nativeDispatchPlatformMessage` / `nativeDispatchEmptyPlatformMessage` / `nativeInvokePlatformMessageResponseCallback` / `nativeInvokePlatformMessageEmptyResponseCallback`，见 [`library_loader.cpp:63`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L63)/`:60`/`:69`/`:66`）负责「ArkTS 主动」，4 个虚函数（`HandlePlatformMessage` / `DoesHandlePlatformMessageOnPlatformThread` / `InvokePlatformMessageResponseCallback` / `InvokePlatformMessageEmptyResponseCallback`，见 [`common/platform_message_handler.h:24`](../../../flutter_ohos/engine/src/flutter/shell/common/platform_message_handler.h#L24)/`:32`/`:37`/`:44`）负责「引擎主动」。**名字不同、数量不同（1 vs 8）、方向相反**，是读这份代码最容易对不上的地方。

**对 12 · 无障碍特征（签名断裂现场）**　ets `FlutterNapi.setAccessibilityFeatures` @ `.../FlutterNapi.ets:663`
→ cpp `nativeSetAccessibilityFeatures` @ `.../napi/platform_view_ohos_napi.cpp:1384`。
ets 传 `(accessibilityFeatureFlags, responseId)` 两参（`index.d.ets:470` 也这么声明），cpp `argc=2` 但把 `args[0]` 读成 `shell_holder`、`args[1]` 读成 `flags`（`:1399`/`:1407`）。**同一个 int64 被赋予两种含义**：`flags` 实际收到 responseId，`shell_holder` 实际收到 flags（随后 `OHOS_SHELL_HOLDER` 宏 `reinterpret_cast` 成指针但从未解引用，所以不崩）。这是三处签名断裂中最隐蔽的一处，因为「能跑、只是行为错」。

**跨语言边界的三个结构性事实**（比任何单对锚点都重要）：

1. **`import flutter from 'libflutter.so'` 不是唯一 NAPI 通道**：全树 5 个文件直接 import（`FlutterNapi.ets:7`、`PlatformChannel.ets:23`、`AccessibilityChannel.ets:19`、`FlutterPage.ets:13`、`StringUtils.ets:7`），其中 `PlatformChannel.ets` 是**只 import 不调用**（全文只有 `:23` 那一行 import，零 `flutter.` 调用，属无用依赖）；`FlutterPage.ets` 只有 `:61` 一处 `nativeUpdateCurrentXComponentId`，是真正的直连。`AccessibilityChannel` 与 `StringUtils` 是真正的越轨直连（前者 4 处 `nativeAccessibility*`，后者 `nativeEncodeUtf8`/`nativeDecodeUtf8`）。
2. **`index.d.ets` 是「类型声明」而非「契约真相」**：64 条 `export const` 对 78 条 NAPI 注册（77 唯一），13 项实现了没声明、0 项声明了没实现。ArkTS 编译器只校验「声明过的」调用；未声明的方法（如 `nativeMarkTextureFrameAvailable`）在 ArkTS 里**根本写不出来**（除非 `as ESObject` 强转），所以它们的唯一可能消费者是「直接 import libflutter.so 且自己维护 .d.ts 的外部模块」。
3. **一条没有类型保护的入参顺序约定**：NAPI 导出表里所有函数都把 `nativeShellHolderId` 当 `args[0]`（`OHOS_SHELL_HOLDER` 宏就依赖这个，`napi:40`），而 ets 侧的 `FlutterNapi` 方法签名**都不含** shellHolderId 形参，调用时前置 `this.nativeShellHolderId!`。**这份「隐式前置」没有任何类型保护**——`nativeSetAccessibilityFeatures` 就是唯一一处 ets 忘了前置的（见对 12）。

---

## 6. 与 Android/iOS 实现的差异

### 6.1 消息处理器：JNI vs NAPI

| 维度 | Android | OHOS | 证据 |
|---|---|---|---|
| 处理器类 | `PlatformMessageHandlerAndroid` | `PlatformMessageHandlerOHOS` | 各自 `.h:18` / `.h:21` |
| facade 类型 | `std::shared_ptr<PlatformViewAndroidJNI>` | `std::shared_ptr<PlatformViewOHOSNapi>` | |
| `DoesHandlePlatformMessageOnPlatformThread()` | **`false`**（inline） | **`true`**（inline） | [`platform_message_handler_android.h:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_message_handler_android.h#L23) vs [`platform_message_handler_ohos.h:27`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L27) |
| `HandlePlatformMessage` 的动作 | 直接 `jni_facade_->FlutterViewHandlePlatformMessage(...)`（**无 PostTask**） | `platform_task_runner_->PostTask(...)` 到 ArkTS 线程 | [`platform_message_handler_android.cc:65-66`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/platform_message_handler_android.cc#L65-L66) vs [`platform_message_handler_ohos.cpp:27-32`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L27-L32) |
| 线程模型含义 | 消息靠 JNI 直调到 Java 侧，Java 侧再决定落哪个线程（`DartMessenger` 里 `dispatchMessageToQueue` 到 `platformTaskQueue`） | 消息必须先 PostTask 到「ArkTS 所在的那个线程」才能碰 JS 对象 | |
| 响应的载体 | `std::unique_ptr<fml::Mapping>` + JNI `ByteBuffer`（**必须 direct**） | 同样 mapping，但过 NAPI 时必须 `memcpy` 进新 `ArrayBuffer` | [`FlutterJNI.java:1163`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1163) 的 direct 校验 vs [`napi_util.cc:219-234`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L219-L234) 的 memcpy |
| ArkTS/Java 侧的处理器接口 | `DartMessenger implements BinaryMessenger, PlatformMessageHandler`（Java） | `DartMessenger implements BinaryMessenger, PlatformMessageHandler`（ets），同名同职责 | |
| 主门面 | `FlutterJNI`（一个 Java 类，`nativeShellHolderId` 是 `long`） | `FlutterNapi`（ets 类 + `PlatformViewOHOSNapi`（cpp）两面） | |

**具体到 API 名**：Android 的 4 个关键 JNI 方法是 `nativeDispatchPlatformMessage` / `nativeDispatchEmptyPlatformMessage` / `nativeInvokePlatformMessageResponseCallback` / `nativeInvokePlatformMessageEmptyResponseCallback`（[`FlutterJNI.java:1131`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1131)/`:1109`/`:1182`/`:1172`），OHOS 的 4 个 NAPI 函数**名字完全一样**（[`library_loader.cpp:63`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L63)/`:60`/`:69`/`:66` 附近），参数也几乎一样（`(shell_holder, channel, message, position, responseId)`）。差异只在：
- JNI 的 `message` 是 `ByteBuffer`（有 position/limit，`position` 参数是冗余校验）；NAPI 的 `message` 是 `ArrayBuffer` + 显式 `position`（长度必须外部传，因为 `ArrayBuffer` 的「有效长度」就是全部）
- JNI 反向调 Java 用 `Java_io_flutter_FlutterJNI_...` 符号 + `GetMethodID`；NAPI 反向调用 `fml::napi::InvokeJsMethod(ref_napi_obj_, "handlePlatformMessage", 4)`（`napi:386`）——**字符串方法名**，改 Java 方法名编译器会报错，改 ArkTS 方法名编译器**不会**报错
- JNI 有 `cleanupMessageData(long)` + `nativeCleanupMessageData` 的显式释放协议（[`FlutterJNI.java:1053`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1053)/`:1062`），因为 JNI 侧拿的是 `GetDirectBufferAddress` 的裸指针需要外部释放；NAPI 侧 `nativeCleanupMessageData` 也在表里（[`library_loader.cpp:57`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L57)，且是 13 项未声明之一），但 ArkTS 侧零调用——**因为 ArrayBuffer 由 GC 管，不需要手动释放**

### 6.2 iOS 对照

`PlatformMessageHandlerIos`（[`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.h:22`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.h#L22)）是**非 inline** 的 `DoesHandlePlatformMessageOnPlatformThread()`（有独立 .mm 定义），且它持有一个 `std::unordered_map<std::string, HandlerInfo>` 自己做 handler 表（`message_handlers_`），handler 里还带 `NSObject<FlutterTaskQueue>*`。OHOS 把 handler 表完全放在 ArkTS 侧的 `DartMessenger.messageHandlers`（`DartMessenger.ets:40`），C++ 侧只有一张 `pending_responses_`。

### 6.3 纹理：三方对照

| 维度 | Android | OHOS (GL) | OHOS (Vulkan) |
|---|---|---|---|
| 注册 API | `FlutterJNI.registerTexture(long id, SurfaceTextureWrapper wrapper)`（`:908`） | `nativeRegisterTexture(id)` → 返回 surfaceId | 同左 |
| 生产者对象 | `SurfaceTexture`（Java 侧创建后 `detachFromGLContext`） | `OH_NativeImage` + `OH_NativeImage_AcquireNativeWindow`（**C++ 侧创建**） | 同左 |
| ArkTS/Java 拿到什么 | `SurfaceTexture`（可直接 `createSurfaceTextureEntry`） | `surfaceId: number` + `OHNativeWindow*`（`getNativeWindowId`/`getNativeWindowPtr`） | 同左 |
| 消费成纹理的 API | `SurfaceTextureWrapper`（内部 `updateTexImage` + `attachToGLContext`） | `eglCreateImageKHR` + `glEGLImageTargetTexture2DOES` | `OHBTextureSourceVK` + `TextureVK` |
| 是否有 wrapper 对象 | 有（`SurfaceTextureWrapper`，Java 类） | **无**——`OH_NativeImage` 直接持有，C++ 侧只有 `OHOSExternalTexture` 子类 | 同左 |
| 帧可用回调 | `SurfaceTexture.OnFrameAvailableListener` → `markTextureFrameAvailable`（Java→JNI） | `OH_NativeImage_SetOnFrameAvailableListener`（**纯 C++ 内部**，[`ohos_external_texture.cpp:109`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L109)） | 同左 |

**关键结构差异**：Android 的纹理是「Java 侧造 SurfaceTexture、native 只管用」，所以 `registerTexture` 必须传一个 Java 对象引用（`WeakReference<SurfaceTextureWrapper>`）；OHOS 反过来是「native 造 OH_NativeImage、ArkTS 只管拿 surfaceId 去画」，所以 `nativeRegisterTexture` 只需要一个 id。这直接导致 OHOS 的 `nativeMarkTextureFrameAvailable` 变成**没人调的死函数**——Android 因为 Java 侧必须主动通知，OHOS 因为 native 自己就注册了回调。

### 6.4 插件生命周期：Activity vs UIAbility

| Android | OHOS |
|---|---|
| `ActivityAware`（4 方法：`onAttachedToActivity` / `onDetachedFromActivityForConfigChanges` / `onReattachedToActivityForConfigChanges` / `onDetachedFromActivity`） | `AbilityAware`（**2 方法**：`onAttachedToAbility` / `onDetachedFromAbility`） |
| `ActivityPluginBinding`（`getActivity()` / `addOnNewIntentListener` / `addOnRequestPermissionsResultListener` / `addOnUserLeaveHintListener` / `addOnWindowFocusChangedListener` / `addOnSaveStateListener`） | `AbilityPluginBinding`（`getAbility()` + `addOnNewWantListener` / `addOnWindowFocusChangedListener` / `addOnSaveStateListener`，见 `AbilityPluginBinding.ets`） |
| 类型识别靠 `plugin instanceof ActivityAware` | 鸭子类型 `ToolUtils.implementsInterface(plugin, "onAttachedToAbility")`（`FlutterEngineConnectionRegistry.ets:90`） |
| `FlutterEngineConnectionRegistry` 有 `activity`/`activityPluginBinding` 字段 | 对应 `exclusiveAbility: ExclusiveAppComponent<UIAbility>` + `abilityPluginBinding`（`:47-48`） |

**为什么鸿蒙砍掉 config-change 两个方法**：Android 的 `Activity` 在配置变更（旋转/字体缩放）时会被销毁重建，插件必须跟着 detach/reattach；鸿蒙的 `UIAbility` 默认**不重建**（`onConfigurationUpdate` 就地通知），所以只要「挂上」与「摘下」两态就够。

---

## 7. 与其他流程的衔接

| anchor_id | 方向 | 衔接内容 | 落点 |
|---|---|---|---|
| `H-MAP-TO-TOOL` | — | 本流程不直接消费（三语言边界地图已在 FLOW-01 冻结） | — |
| `H-TOOL-TO-BUILD` | — | 本流程不直接消费 | — |
| `H-BUILD-TO-DEPLOY` | — | 本流程不直接消费 | — |
| `H-INIT-TO-ARKTS` | FLOW-04 → FLOW-05 | `nativeInit` 返回值与 `hasInit` 决定 `FlutterNapi` 是否可 attach；本流程只依赖其结果（`isAttached()` 为真才能发消息） | `FlutterNapi.isAttached` @ `.../FlutterNapi.ets:272` |
| `H-INIT-TO-RENDER` | FLOW-04 → FLOW-06 | `ohos_rendering_api` 定值后才有 `OHOSContext`；本流程的纹理二选一**完全依赖**这个值 | `CreateOHOSContext` @ [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L69) |
| `H-INIT-TO-VSYNC` | FLOW-04 → FLOW-07 | `TaskRunners` 注入后才有 `platform_task_runner_`；`PlatformMessageHandlerOHOS` 的 PostTask 目标就是它 | `OHOSShellHolder::Spawn` @ [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) |
| `H-INIT-TO-CHANNEL` | FLOW-04 → 本文（in） | Shell 就绪 → `PlatformViewOHOS` 构造时以 `napi_facade` + `GetPlatformTaskRunner()` 建出消息处理器；`napi_facade_->SetPlatformTaskRunner` 已在 [`ohos_shell_holder.cpp:258`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L258) 完成（但该字段全树无读取，见 open_questions 第 1 条） | `PlatformMessageHandlerOHOS` @ [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) |
| `H-ARKTS-TO-SURFACE` | FLOW-05 → FLOW-06 | 本流程只间接消费：平台视图的 `surfaceId` 与 XComponent 的 `OHNativeWindow` 是**两套不同的 surface**，不要混为一谈 | `PlatformViewOHOS::NotifyCreate` @ [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) |
| `H-ARKTS-TO-INPUT` | FLOW-05 → FLOW-08 | 本流程只讲通道：`flutter/keyevent`（上行，`KeyEventChannel.ets:50` 的 `send`）与 `flutter/keyboard`（下行，`KeyboardChannel.ets:55` 的 handler） | `KeyEventChannel` @ `.../systemchannels/KeyEventChannel.ets:27` |
| `H-VSYNC-TO-INPUT` | FLOW-07 → FLOW-08 | 本流程不消费 | — |
| `H-RENDER-TO-TEXTURE` | FLOW-06 → 本文（in） | 渲染后端已定型（`OHOSContext` 的 `RenderingApi()`），外部纹理必须复用**同一个 context**：GL 走 `eglCreateImageKHR`、Vulkan 走 `static_pointer_cast<ContextVK>(GetImpellerContext())`（Vulkan 下 `ContextVK` 为空则静默黑屏）；且 `RegisterTexture` 必须早于 `NotifyCreated`（[`platform_view_ohos.cpp:164-171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L164-L171)） | `OHOSExternalTextureGL` @ [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) / `OHOSExternalTextureVulkan` @ [`ohos_external_texture_vulkan.h:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_vulkan.h#L19) |
| `H-SURFACE-TO-PLATFORMVIEW` | FLOW-06 → FLOW-05 | 本流程只声明边界：平台视图**不走** XComponent，它走「注册一个额外纹理 + 把 ArkUI 节点渲进该纹理」 | `PlatformViewOHOS::NotifyCreate` @ [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) |

**三条下游必须知道的硬前提**：

1. **`H-INIT-TO-CHANNEL` 的前提**：`PlatformMessageHandlerOHOS` 的 PostTask 目标 `platform_task_runner_` 来自 `shell.GetTaskRunners()`（[`platform_view_ohos.cpp:116-118`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L116-L118)）。合并线程下它就是 ArkTS 线程的 runner，所以**任何在非 ArkTS 线程创建的消息处理器都会把回调打到错误线程**。派生引擎复用的是父引擎 runners（[`shell.cc:659`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L659)），因此安全；若将来给派生引擎单独的 ThreadHost，这条会立刻失效。
2. **`H-RENDER-TO-TEXTURE` 的前提**：`OHOSExternalTextureVulkan` 的安全性完全依赖 `ohos_context_->GetImpellerContext()` 非空**且**类型是 `ContextVK`。唯一的守卫 `FML_CHECK(ohos_context_->IsValid())`（[`platform_view_ohos.cpp:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L120)）在 OHOS 不 abort。所以「Vulkan 下纹理黑屏但无错误」是一个**已知可达**的失败模式。
3. **`H-ARKTS-TO-SURFACE` 的区分**：Flutter 在 OHOS 上同时存在三类 surface —— ① XComponent 给的 `OHNativeWindow`（上屏用，FLOW-06）；② 外部纹理的 producer window（`OH_NativeImage_AcquireNativeWindow`）；③ 平台视图的 `surfaceId`（由 ② 派生，`PlatformViewsController.ets:830`）。三者生命周期完全独立，混用会崩。

---

## 8. open_questions

1. **派生引擎的平台消息 runner 到底走谁**：`PlatformViewOHOSNapi::platform_task_runner_` 全树只有两处出现——声明（[`napi/platform_view_ohos_napi.h:314`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L314)）与唯一赋值（[`napi/platform_view_ohos_napi.cpp:2103`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2103)），**没有任何读取点**，是纯 write-only 字段。派生引擎的 `PlatformMessageHandlerOHOS` 是在 `PlatformViewOHOS` 构造（[`platform_view_ohos.cpp:116-118`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L116-L118)）里用 `task_runners_.GetPlatformTaskRunner()` 建的，该 runner 来自 `Shell::Spawn` 传下去的 `task_runners_`（[`shell.cc:659`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L659) → `CreateWithSnapshot`），即**父引擎的 runners 被派生引擎共用**。结论：派生引擎走父引擎的 platform runner，与第二个构造函数（[`ohos_shell_holder.cpp:296`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L296)）漏掉的 `SetPlatformTaskRunner` **当前无因果关系**，不是缺陷。但它是明确的潜在陷阱：一旦有人开始读 `platform_task_runner_` 去 PostTask，派生引擎会拿到空 `RefPtr`。应在第二个构造函数补齐，还是干脆删掉这个字段？
2. **合并 UI/Platform 线程的可观测后果**：`merged_platform_ui_thread` 默认 kEnabled（[`common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)），[`ohos_shell_holder.cpp:223-228`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L223-L228) 令 `ui_runner == platform_runner`，于是 **ArkUI 主线程 == Flutter platform thread == UI thread 是同一个线程**。`Shell::OnEngineHandlePlatformMessage` 在 UI 线程被调（[`shell.cc:1412-1415`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1412-L1415) 的 DCHECK），`PlatformMessageHandlerOHOS::HandlePlatformMessage` 再 PostTask 到同一个 runner（[`platform_message_handler_ohos.cpp:27`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L27)）——等于原地排队。后果是**任何一个 ArkTS 通道 handler 阻塞都会同时冻结 ArkUI 与 Dart UI/raster 投递**；Android 上 handler 默认跑在主线程、UI 线程是另一个线程，两者可并行。这个差异是有意为之（省一次跨线程切换）还是代价被低估了？
3. **`DoesHandlePlatformMessageOnPlatformThread()` 返回 true 在非合并模式下会怎样**：该函数在 [`platform_message_handler_ohos.h:27-29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L27-L29) 恒真，在合并线程下是恒真命题；若将来把 `merged_platform_ui_thread` 关掉（[`ohos_shell_holder.cpp:162-165`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L162-L165) 支持），`HandlePlatformMessage` 里的 PostTask 会从「同线程」变成真实跨线程，而 `route_messages_through_platform_thread_` 的判据（[`shell.cc:1423-1425`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1423-L1425)）会因此被短路。有没有测试覆盖非合并模式？
4. **NAPI 导出表重复注册 `nativeSetFontWeightScale`**（[`library_loader.cpp:160`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L160) 与 `:203`，78 条目 / 77 唯一名）：两条 `DECLARE_NAPI_FUNCTION` 指向**同一个函数指针** `flutter::PlatformViewOHOSNapi::nativeSetFontWeightScale`，所以「后注册覆盖先注册」与「先注册保留」在行为上完全等价，判为**无害**；`sizeof(desc)/sizeof(desc[0])` 只用作 `napi_define_properties` 的条目数（`:245`），没有任何代码依赖 77 这个数字。真正需要确认的是 Node-API 对同名属性重复定义会不会返回错误码而被忽略——`napi_define_properties` 的返回值在此处**未检查**，若返回 `napi_invalid_arg`，整张表是否会部分失效？
5. **「与纹理相关的 5 个 native 方法实现了但没声明」经实测只成立 1 个**：`nativeRegisterTexture`（`index.d.ets:319`）、`nativeUnregisterTexture`（`:286`）、`nativeGetTextureWindowId`（`:329`）、`nativeSetExternalNativeImage`（`:348`）都有声明；13 项未声明里唯一的纹理相关项是 `nativeMarkTextureFrameAvailable`（注册于 [`library_loader.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L144)，实现于 `napi:1928`）。而它在全部 `.ets` 里**零调用点**（`grep -rn 'flutter.nativeMarkTextureFrameAvailable'` 无命中）。这个导出是给「直接 import libflutter.so 的外部模块」还是将来预留？应补声明还是删除？
6. **谁触发纹理 frame available**：ArkTS 侧完全没有 `markTextureFrameAvailable` 调用；真实链路是 C++ 内部——`OH_NativeImage_SetOnFrameAvailableListener` 注册 `PlatformViewOHOS::OnNativeImageFrameAvailable`（[`ohos_external_texture.cpp:109-110`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture.cpp#L109-L110) / [`platform_view_ohos.cpp:620`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L620)），回调 PostTask 到 platform runner 后调 `MarkTextureFrameAvailable`（[`platform_view_ohos.cpp:710`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L710)）。也就是说 ArkTS 插件**不需要也不应该**自己调 mark。那 `nativeMarkTextureFrameAvailable` 存在的历史原因是什么（对齐 Android 的 `FlutterJNI.markTextureFrameAvailable`）？
7. **三处签名断裂的复核结论**：(a) `nativeSetAccessibilityFeatures` 的 `index.d.ets:470` 声明 `(flags, responseId)`，ets 也只传 2 参（`FlutterNapi.ets:663-665`），而 cpp 把 `args[0]` 读成 `shell_holder`、`args[1]` 读成 `flags`（`napi:1399`/`:1407`）——**同一个 int64 被当成两种含义**，`flags` 实际收到 responseId，`shell_holder` 收到 flags（随后被 `OHOS_SHELL_HOLDER` 宏 `reinterpret_cast` 但从未解引用，故不崩）。这是明确 bug 还是「argv 约定本来就要自己前置 shellHolderId」？(b) `FlutterNapi.nativeNotifyLowMemoryWarning` 是空方法体（`FlutterNapi.ets:224-226`），而 public 包装 `notifyLowMemoryWarning()`（`:259-266`）调的正是这个空方法，于是 `onLowMemory` 里那条 `notifyLowMemoryWarning()`（`FlutterAbilityAndEntryDelegate.ets:365`）**不会到 native**；真正生效的只有同一行的 `SystemChannel.sendMemoryPressureWarning()`。(c) `nativeDispatchSemanticsAction` 空体（`FlutterNapi.ets:705-706`）且不在导出表，所以 `AccessibilityChannel.dispatchSemanticsAction`（`:126-129`）全程静默丢弃。三处是否都在已知缺陷清单里？
8. **`app/FlutterPluginRegistry.ets` 名不副实**：它只持有 `PlatformViewsController` + `FlutterView/Context`，暴露 `attach`/`detach`/`destroy`/`onPreEngineRestart`（`:36`/`:45`/`:56`/`:64`），**全树零引用**；真正的注册表是 `FlutterEngineConnectionRegistry`。这个同名类为什么还留在 `flutter/index.ets` 的导出面里（`index.ets:4`）？会不会误导第三方插件作者？
9. **`RootDvModeManager` 是死代码**：`plugin/platform/RootDvModelManager.ets:20` 的静态单例 Stack 容器全树只有自引用；`PlatformViewsController` 自建 `rootDVModel`（`:115-116`）并由 `FlutterView` 取用（`FlutterView.ets:955`）。它原本要解决的「全局根容器」问题是被 `rootDVModel` 取代了，还是永远没接线？
10. **hybrid composition 在 OHOS 上是显式 stub**：`createForPlatformViewLayer`（`PlatformViewsController.ets:134`）最后调 `configureForHybridComposition`（`:809-813`），函数体只有一行 Log 加注释「This path is not implemented yet on OHOS」。这意味着 Dart 侧以 `displayMode` 请求 hybrid 的平台视图在鸿蒙上完全不可用，只有 `TextureLayer` 一条路。是永久不支持还是待办？
11. **`flutter/status_bar` 的跨平台归属存疑**：framework 注释声称「receiving status bar related events from iOS and OHOS」（[`packages/flutter/lib/src/services/system_channels.dart:192-199`](../../../flutter_ohos/packages/flutter/lib/src/services/system_channels.dart#L192-L199)），但本树 iOS 侧对 `status_bar` / `handleScrollToTop` **零命中**，iOS 的「点状态栏回顶」是在 `FlutterViewController.mm:575-587` 直接发两次假触摸实现的；Android 侧同样零命中。所以该通道在本树里只有 OHOS 实现。是 framework 注释写错，还是 iOS 的实现随版本迁移了？
12. **`SensitiveContentChannel` 并非鸿蒙特有**：Android 侧存在 `engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SensitiveContentChannel.java`（通道名同为 `flutter/sensitivecontent`，见 `:147`），git 溯源到 `6c15c4587f3 [Android] Implement setting sensitive content, take 2 (#167815)`；OHOS 版是后续适配（`afee5f1f91a 【oh-3.35.7-dev】SensitiveContentChannel适配`）。真正 OHOS-only 的是 `SplitViewConfigSystemChannel` / `StatusBarClickChannel` / `NativeVsyncChannel` / `DisplayMetricsChannel` 四个。上游线索需要据此修正。
13. **systemchannels 不是「19 个文件里的 17 个真实通道」**：19 个 `.ets` 全部都会构造通道——`SystemChannel.ets:32` 建的是 `flutter/system`（JSONMessageCodec，与 Android [`SystemChannel.java:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/systemchannels/SystemChannel.java#L23) 同名同码，承载 memoryPressure），`TestChannel.ets:26` 建的是 `flutter/test`（JSONMessageCodec + 回显 handler）；两者都**不是**基类/空壳。另有两个不落在此目录的通道：`flutter/isolate`（`DartExecutor.ets:63`）与缓冲控制通道 `dev.flutter/channel-buffers`（`BasicMessageChannel.ets:35`，由 `MessageChannelUtils.resizeChannelBuffer` 发送）。本文按 19 覆盖，契约里的 17 需订正。
14. **`plugin/common/` 实测 28 个 .ets（不是 27）**：`Any.ets`（8 行，只有 `export default Any`）是被额外计入的那一个；`Sendable*` 恰好 11 个，与线索一致。
15. **`BackgroundMethodChannel` 与 `MethodChannel` 的 `notImplemented` 语义不一致**：前台版 `reply.reply(null)`（`MethodChannel.ets:229`）→ Dart 抛 `MissingPluginException`；后台版 `reply.reply(StringUtils.stringToArrayBuffer(""))`（`BackgroundMethodChannel.ets:184`）→ Dart 抛 `FormatException('Expected envelope, got nothing')`。同一个「方法没实现」在两条路径上产生两种异常，是刻意（后台不能传 null？）还是遗漏？
16. **`MessageChannelUtils.resizeChannelBuffer` 的跨语言协议一致性**：OHOS 侧发的是自定义文本 `resize\r<channel>\r<size>`（`util/MessageChannelUtils.ets:21-24`）到 `dev.flutter/channel-buffers`；Dart 侧同名字符串协议在 `packages/flutter/lib/src/services/` 里，但本树无 OHOS 定制记录，无法确认格式是否与 Dart 侧实现严格一致。这段文本协议格式一旦不匹配，`resizeChannelBuffer` 会**静默无效**（发到一个没人收的通道）。
17. **`_handleStatusBarActions` 的 `assert(call.method == 'handleScrollToTop')`**（[`packages/flutter/lib/src/widgets/binding.dart:1198`](../../../flutter_ohos/packages/flutter/lib/src/widgets/binding.dart#L1198)）在 debug 下会因任何其它方法名而崩溃；`StatusBarClickChannel` 目前只发这一个方法（`StatusBarClickChannel.ets:20`），但鸿蒙将来若扩展状态栏语义（如长按、双击），这个 assert 会成为硬约束。
