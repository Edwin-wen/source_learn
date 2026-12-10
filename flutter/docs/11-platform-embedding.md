---
doc_id: FLOW-11
title: 平台通道与宿主嵌入
owner: flow-platform
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "Dart 侧通道层：MethodChannel / OptionalMethodChannel / EventChannel / BasicMessageChannel、StandardMethodCodec 与 StandardMessageCodec 的线上格式"
  - "Dart 侧发送入口：BinaryMessenger.send → _DefaultBinaryMessenger.send → PlatformDispatcher.sendPlatformMessage → __sendPlatformMessage 原生绑定"
  - "dart:ui 到 C++ 的第一跳：PlatformConfigurationNativeApi::SendPlatformMessage、PlatformMessageResponseDart、UIDartState::HandlePlatformMessage"
  - "引擎分发：Shell::OnEngineHandlePlatformMessage → PlatformMessageHandler（Android / iOS / embedder 三套实现）、Shell::OnPlatformViewDispatchPlatformMessage 的反向回流"
  - "Android 侧：JNI 注册（FlutterMain::Register）、FlutterJNI.dispatchPlatformMessage / handlePlatformMessage、DartMessenger、java MethodChannel / BasicMessageChannel / EventChannel / BinaryMessenger"
  - "iOS/macOS 侧：FlutterMethodChannel（ObjC）、FlutterStandardMethodCodec、PlatformMessageHandlerIos、FlutterEngine.sendOnChannel、FlutterPlatformPlugin、FlutterViewController"
  - "宿主嵌入：FlutterEngine / FlutterEngineCache / FlutterActivity / FlutterFragment / FlutterViewController 的生命周期与引擎归属（谁创建、谁销毁、谁来复用）"
  - "平台视图：Dart 侧 AndroidView / UiKitView / PlatformViewLink / PlatformViewLayer，Android 侧 PlatformViewsController 的三条渲染路径（TLHC / Hybrid Composition / VirtualDisplay）"
  - "线程约束：通道消息在哪条线程上被允许发出、断言/告警落在哪一行"
scope_out:
  - "具体插件的业务逻辑（camera / geolocator / shared_preferences 等如何实现自己的 MethodCallHandler）"
  - "Web 侧通道（dart2js / skwasm 的 platform message 实现，归 FLOW-10）"
  - "平台侧上屏细节（Android SurfaceFlinger / iOS CoreAnimation 合成，归 FLOW-05/06 的 scope_out）"
  - "Impeller/Skia 对平台视图纹理的实际采样（归 FLOW-06）"
  - "输入事件如何被解析成 PointerDataPacket 的内部细节（归 FLOW-07，本篇只给交接点）"
entry_anchor: "MethodChannel @ packages/flutter/lib/src/services/platform_channel.dart:291"
exit_anchor: "FlutterViewHandlePlatformMessage @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1376"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-ENGINE-TO-EMBEDDER"
    from: "FLOW-04 的 Engine::Run 完成、dart:ui 的 PlatformDispatcher 已可收发消息，Shell 已把 platform_message_handler_ 绑定为 platform_view_->GetPlatformMessageHandler()，宿主从此可以驱动引擎"
    to:   "Shell::Create @ engine/src/flutter/shell/common/shell.cc:221"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-PLATFORM-TO-INPUT"
    from: "平台侧的原始触摸/按键事件绕过平台通道，直接由引擎编码成 PointerDataPacket 后经 PlatformConfiguration::DispatchPointerDataPacket 送入 dart:ui，是本篇与输入流程的唯一交接面"
    to:   "PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-INPUT-TO-PLATFORM"
    from: "SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105"
    to:   "PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982"
unverifiable:
  - "任何运行期行为：本树无 bin/cache、无引擎 out/，引擎不可编译，所有「消息实际送达 / Future 实际完成 / 线程实际切换」的结论都来自代码阅读而非运行观测"
  - "JNI 符号在运行期的解析结果：FlutterMain::Register 注册的 JNINativeMethod 表只是声明，没有编译产物无法确认 RegisterNatives 是否成功"
  - "通道消息的大小上限：全树（Dart 侧 platform_channel.dart / message_codecs.dart、C++ 侧 platform_configuration.cc、Java 侧 MethodChannel.java / DartMessenger.java）均未找到显式的单条消息字节数检查，只有 ChannelBuffers 的「条数」容量（kDefaultBufferSize）与 resizeChannelBuffer。因此「有没有大小限制」只能结论为「代码里没有显式上限检查」，真实平台限制（如 JNI NewDirectByteBuffer / Binder 事务上限）不在本树可证范围"
  - "宿主销毁时正在等待的 Dart Future 的最终状态：Dart 侧 _DefaultBinaryMessenger.send 创建的 Completer 没有任何 engine-detach 兜底路径（binding.dart:626-652 只有 try/catch 包 completer.complete），C++ 侧 PlatformMessageResponseDart 的析构只负责 Clear 回调；Java 侧 DartMessenger.pendingReplies 全树无 clear，只有 remove(replyId)。因此「Future 是否永久挂起」只能从代码推断为「大概率永不完成」，无法运行验证"
  - "Darwin 真机/模拟器上的 dispatch_get_main_queue 投递时序：只能读到 platform_message_handler_ios.mm:86 的投递语句，无法观测实际队列延迟"
  - "Hybrid Composition 与 VirtualDisplay 的真实渲染效果差异（需要真机 GPU 与 SurfaceFlinger）"
  - "FlutterEngineCache 复用时的实际内存/首帧收益（需要真机测量）"
  - "本树未包含的部分：Android 的 PlatformViewsController2（HC++）只在 Java 侧可见其调用点，SurfaceControl 的原生实现（shell/platform/android/.../surface_control*）未逐一展开；Windows 侧仅确认 client_wrapper 与 platform_handler.cc 存在"
  - "darwin（iOS/macOS）源码经实测**确实存在于本树**（engine/src/flutter/shell/platform/darwin/{common,ios,macos}，含 FlutterChannels.mm、FlutterStandardCodec.mm、FlutterEngine.mm、FlutterViewController.mm、FlutterPlatformPlugin.mm、platform_message_handler_ios.mm），本篇 iOS 锚点均来自这些真实文件；但 iOS 的通道时序、主队列投递延迟与 FlutterEngine 复用收益仍需真机/模拟器，无法在本树验证"
  - "macOS 侧的通道实现只做了文件存在性与关键符号确认（FlutterViewController.mm、FlutterMenuPlugin.mm 等），未逐行展开；本篇 iOS 与 macOS 共享 darwin/common 下的 FlutterChannels/FlutterStandardCodec"
open_questions:
  - "ChannelBuffers.kDefaultBufferSize = 1 与 Dart 侧「先 push 再发」的顺序，是否会导致连续多次 invokeMethod 在 Dart 侧就丢消息？丢的是「排队」还是「覆盖」需要走 channel_buffers.dart 的 _dropOverflowMessages 语义逐行确认"
  - "Android 侧 DartMessenger.pendingReplies 在 FlutterEngine.destroy() 后没有清理路径，如果宿主在 await 期间销毁引擎，这些 BinaryReply 会泄漏且 Dart future 永不完成 —— 这是设计取舍还是待修 bug？仓内无对应 issue 引用"
  - "route_messages_through_platform_thread_ 只在 Shell 初始化窗口期（shell.cc:884 置 true，随后 PostTask 置 false）为 true，此后非 Android/iOS 平台（如 embedder）的 HandlePlatformMessage 会直接在 UI 线程执行；这个「临时兼容窗口」的边界条件是否有测试覆盖"
  - "iOS 的 PlatformMessageHandlerIos::DoesHandlePlatformMessageOnPlatformThread 返回 false（platform_message_handler_ios.mm:96），意味着 Shell 会先把消息 Post 到 platform task runner 再投 dispatch_get_main_queue()，这是一次多余跳转还是必要同步？注释未说明"
  - "PlatformViewLayer 与 TextureLayer 的选择在 Dart 侧（rendering/layer.dart:1005）与 Java 侧（PlatformViewsController.java:110-116 的注释）各自表述，两边的判定条件是否严格互为镜像，未找到单一真源"
  - "StandardMethodCodec 的线上格式在 Dart、Java、ObjC 三处各有一份实现（message_codecs.dart:600、StandardMethodCodec.java:35、FlutterStandardCodec.mm:81），是否有跨语言一致性测试？仓内未确认"
---

## 1. 一句话总览

Dart 侧的 `MethodChannel.invokeMethod` 把「方法名 + 参数」用 `StandardMethodCodec` 编成一串字节，交给 `BinaryMessenger`，后者落到 `dart:ui` 的 `PlatformDispatcher.sendPlatformMessage`，通过 `@Native` 绑定进入 C++ 的 `PlatformConfigurationNativeApi::SendPlatformMessage`；C++ 侧把回调包成 `PlatformMessageResponseDart`、把消息包成 `PlatformMessage`，经 `UIDartState → Engine → Shell::OnEngineHandlePlatformMessage` 分派给平台专属的 `PlatformMessageHandler`（Android 走 JNI 到 `DartMessenger`，iOS 走 `dispatch_get_main_queue`），最终在**平台主线程**上调用 Java 的 `MethodChannel.IncomingMethodCallHandler.onMessage` 或 ObjC 的 `FlutterMethodChannel` 消息处理块，回包沿原路反向回到 Dart 的 `Completer`；而「宿主」这一侧则由 `FlutterEngine` 持有 native shell、由 `FlutterActivity`/`FlutterViewController` 负责把引擎 attach 到视图并驱动生命周期。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as Dart 业务代码
    participant MC as MethodChannel (Dart)
    participant Codec as StandardMethodCodec
    participant BM as _DefaultBinaryMessenger
    participant PD as PlatformDispatcher (dart:ui)
    participant NAPI as PlatformConfigurationNativeApi (C++)
    participant DartState as UIDartState / Engine
    participant Shell as Shell (UI thread)
    participant PMH as PlatformMessageHandler
    participant JNI as FlutterJNI / DartMessenger (Java)
    participant JMC as MethodChannel (Java/ObjC)

    App->>MC: invokeMethod("foo", args)
    MC->>MC: _invokeMethod(missingOk:false)
    MC->>Codec: encodeMethodCall(MethodCall)
    Codec-->>MC: ByteData(方法名 + 参数)
    MC->>BM: send(channelName, input)
    BM->>PD: sendPlatformMessage(name, data, replyCb)
    PD->>NAPI: __sendPlatformMessage (PlatformConfigurationNativeApi::SendPlatformMessage)
    NAPI->>NAPI: new PlatformMessageResponseDart(callback, ui_task_runner)
    NAPI->>DartState: UIDartState::HandlePlatformMessage(PlatformMessage)
    DartState->>DartState: platform_configuration->client()->HandlePlatformMessage
    DartState->>DartState: Engine::HandlePlatformMessage（拦截 flutter/assets）
    DartState->>Shell: OnEngineHandlePlatformMessage（UI 线程，FML_DCHECK）
    Shell->>PMH: HandlePlatformMessage（先 Post 到 platform task runner）
    PMH->>JNI: FlutterViewHandlePlatformMessage（JNI CallVoidMethod）
    JNI->>JNI: DartMessenger.handleMessageFromDart → dispatchMessageToQueue
    JNI->>JMC: IncomingMethodCallHandler.onMessage（平台主线程）
    JMC->>JMC: codec.decodeMethodCall → handler.onMethodCall
    JMC-->>JNI: Result.success → reply.reply(encodeSuccessEnvelope)
    JNI-->>PMH: invokePlatformMessageResponseCallback(replyId)
    PMH-->>Shell: message_response->Complete(mapping)
    Shell-->>DartState: PlatformMessageResponseDart::Complete
    DartState-->>PD: ui_task_runner->PostTask → Dart_Invoke(callback)
    PD-->>BM: reply ByteData
    BM-->>MC: completer.complete(reply)
    MC->>Codec: decodeEnvelope(result)
    Codec-->>App: T? 或 PlatformException
```

反向（平台 → Dart，即 `setMethodCallHandler` 注册的 handler 被调用）沿同一管道相反方向：平台侧 `BasicMessageChannel.send` → `DartMessenger.send` → `FlutterJNI.dispatchPlatformMessage` → `PlatformViewAndroid::DispatchPlatformMessage` → `Shell::OnPlatformViewDispatchPlatformMessage` → `PlatformConfiguration::DispatchPlatformMessage` → Dart 的 `_dispatchPlatformMessage` → `channelBuffers.push`。

## 3. 分阶段正文

### 3.1 阶段一：Dart 侧的编码与出站

**做什么**：`invokeMethod` 只是 `_invokeMethod(missingOk: false, …)` 的薄包装；`_invokeMethod` 做三件事：用 codec 把 `MethodCall(method, arguments)` 编码为 `ByteData`、调用 `binaryMessenger.send(name, input)` 并 await、把回包交给 `codec.decodeEnvelope`。若回包为 `null` 且 `missingOk == false`，抛 `MissingPluginException`。`OptionalMethodChannel` 唯一的差别就是把 `missingOk` 传 `true`（[`platform_channel.dart:631`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L631)），因此「平台没实现」不会抛异常而是返回 `null`。

**关键锚点**：
- [`MethodChannel @ packages/flutter/lib/src/services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291)
- [`MethodChannel.invokeMethod @ packages/flutter/lib/src/services/platform_channel.dart:537`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L537)
- [`MethodChannel._invokeMethod @ packages/flutter/lib/src/services/platform_channel.dart:350`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L350)
- [`OptionalMethodChannel @ packages/flutter/lib/src/services/platform_channel.dart:626`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L626)
- [`MethodCodec.encodeMethodCall @ packages/flutter/lib/src/services/message_codec.dart:68`](../../../flutter/packages/flutter/lib/src/services/message_codec.dart#L68)
- [`StandardMethodCodec @ packages/flutter/lib/src/services/message_codecs.dart:580`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L580)
- [`StandardMethodCodec.encodeMethodCall @ packages/flutter/lib/src/services/message_codecs.dart:600`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L600)
- [`StandardMethodCodec.decodeEnvelope @ packages/flutter/lib/src/services/message_codecs.dart:638`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L638)

**为什么这么设计**：codec 与 messenger 是两个正交维度 —— codec 决定「字节怎么排」，messenger 决定「字节怎么送到对岸」。所以 `MethodChannel` 的构造函数同时接受 `MethodCodec` 与 `BinaryMessenger`，测试里可以只换 messenger（`TestDefaultBinaryMessenger`）就截获整条通道，不需要跑引擎。`_invokeMethod` 用 `missingOk` 而不是用子类覆写来区分「缺实现是否报错」，是为了让 `OptionalMethodChannel` 只改一个布尔值、复用全部逻辑。

**常见误解**：以为 `invokeMethod` 是同步的。它返回 `Future`，且在 [`binding.dart:637`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L637) 里 `sendPlatformMessage` 的回调是**同步可能被调用**的，但 `_invokeMethod` 用了 `await`，因此即使对端立刻回包，`invokeMethod` 也会让出一个 microtask；不要在 `invokeMethod` 之后假设「下一行执行时消息还没到对岸」。

### 3.2 阶段二：BinaryMessenger 与 ChannelBuffers

**做什么**：`BinaryMessenger` 是抽象接口，生产实现是 `_DefaultBinaryMessenger`。它的 `send` 建一个 `Completer<ByteData?>`，把 `completer.future` 返回，在 `sendPlatformMessage` 的 reply 回调里 `completer.complete(reply)`；回调本身被 `try/catch` 包住，异常走 `FlutterError.reportError`。反方向的 `setMessageHandler` 不是直接调引擎，而是把 handler 注册进 `ui.channelBuffers`（[`binding.dart:656`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L656) 起）。

**关键锚点**：
- [`BinaryMessenger @ packages/flutter/lib/src/services/binary_messenger.dart:23`](../../../flutter/packages/flutter/lib/src/services/binary_messenger.dart#L23)
- [`BinaryMessenger.send @ packages/flutter/lib/src/services/binary_messenger.dart:70`](../../../flutter/packages/flutter/lib/src/services/binary_messenger.dart#L70)
- [`_DefaultBinaryMessenger @ packages/flutter/lib/src/services/binding.dart:613`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L613)
- [`_DefaultBinaryMessenger.send @ packages/flutter/lib/src/services/binding.dart:626`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L626)
- [`_DefaultBinaryMessenger.handlePlatformMessage @ packages/flutter/lib/src/services/binding.dart:616`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L616)
- [`ChannelBuffers @ engine/src/flutter/lib/ui/channel_buffers.dart:313`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L313)
- [`ChannelBuffers.kDefaultBufferSize @ engine/src/flutter/lib/ui/channel_buffers.dart:321`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L321)

**为什么这么设计**：`ChannelBuffers` 是「平台→Dart」方向的**解耦缓冲区**，理由写在 [`channel_buffers.dart:257`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L257) 起的注释里：平台插件可能在 Dart 侧 handler 还没注册时就发消息（典型场景是引擎刚起、`runApp` 还没跑到插件注册），缓冲一层可以让这些消息等 handler 就位。默认容量 `kDefaultBufferSize = 1` 且溢出时丢**最旧**的消息（`_dropOverflowMessages`，[`channel_buffers.dart:162`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L162)），这是有意的「宁可丢也不无限涨内存」。

**常见误解**：以为 `ChannelBuffers.kDefaultBufferSize` 是「字节数上限」。它是**消息条数**容量，与单条消息大小无关；调 `resizeChannelBuffer` 改的也是条数。

### 3.3 阶段三：dart:ui 到 C++ 的绑定跳

**做什么**：`PlatformDispatcher.sendPlatformMessage` 先调 `_zonedPlatformMessageResponseCallback(callback)` 把回调包进当前 zone，再调 `_sendPlatformMessage`，后者一行 `=> __sendPlatformMessage(name, callback, data)`。`__sendPlatformMessage` 是 `external static`，`@Native<Handle Function(Handle, Handle, Handle)>(symbol: 'PlatformConfigurationNativeApi::SendPlatformMessage')` —— 这就是 Dart→C++ 的绑定声明。C++ 侧 `SendPlatformMessage` 检查是否 root isolate（否则返回错误串，提示改用 `SendPortPlatformMessage`），用 `tonic::DartPersistentValue` 把 Dart 回调钉住、包成 `PlatformMessageResponseDart`（带 `ui_task_runner` 与 channel 名），再走文件内静态 `HandlePlatformMessage`：把 `data_handle` 的字节 `fml::MallocMapping::Copy` 成 `PlatformMessage`，调 `UIDartState::HandlePlatformMessage`。

**关键锚点**：
- [`PlatformDispatcher.sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)
- [`PlatformDispatcher._sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:689`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L689)
- [`PlatformDispatcher.__sendPlatformMessage @ engine/src/flutter/lib/ui/platform_dispatcher.dart:698`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L698)
- [`PlatformConfigurationNativeApi::SendPlatformMessage @ engine/src/flutter/lib/ui/window/platform_configuration.cc:603`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L603)
- [`PlatformConfigurationNativeApi::SendPlatformMessage (声明) @ engine/src/flutter/lib/ui/window/platform_configuration.h:687`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L687)
- [`UIDartState::HandlePlatformMessage @ engine/src/flutter/lib/ui/ui_dart_state.cc:223`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L223)
- [`PlatformMessageResponseDart @ engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:55`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L55)
- [`PlatformConfigurationNativeApi::SendPlatformMessage @ engine/src/flutter/lib/ui/dart_ui.cc:113`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L113)

**为什么这么设计**：`@Native` 的 symbol 是字符串，注册发生在 `dart_ui.cc` 的 `FLUTTER_FOR_EACH_NATIVE_API` 宏表（[`dart_ui.cc:113`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L113) / `:114`），这样 dart:ui 的 native 入口集中在一张表里，加/删 API 只改一处。消息体强制 `MallocMapping::Copy` 而不是持有 Dart 的 external typed data，是因为 C++ 侧要跨线程、跨 isolate 使用这块内存，不能依赖 Dart GC 的生命周期。

**常见误解**：以为 `SendPlatformMessage` 在 UI 线程上就完成了「送到平台」。它只完成「送到 Shell」，真正跨到平台线程是在 `Shell::OnEngineHandlePlatformMessage` 里 Post 的。

### 3.4 阶段四：Shell 与 PlatformMessageHandler 的分发

**做什么**：`UIDartState::HandlePlatformMessage` 有两条路：有 `platform_configuration_` 时走 `platform_configuration_->client()->HandlePlatformMessage`（client 就是 `RuntimeController`），否则走后台 isolate 的 `platform_message_handler_`。`RuntimeController::HandlePlatformMessage` 直接转给 `client_`（即 Engine）。`Engine::HandlePlatformMessage` 先拦截 `flutter/assets` 走 asset 专用路径，其余交给 `delegate_.OnEngineHandlePlatformMessage`，delegate 就是 `Shell`。`Shell::OnEngineHandlePlatformMessage` 以两条 `FML_DCHECK` 开头（已 setup、当前在 UI 线程），再拦 `flutter/skia`，然后看 `route_messages_through_platform_thread_`：为 true 且 handler 自称不保证平台线程时，先 Post 到 platform task runner、再 Post 回 UI task runner 执行；否则直接调 `platform_message_handler_->HandlePlatformMessage`。若连 handler 都没注册，退化为把消息 Post 给 `platform_view_`。

**关键锚点**：
- [`RuntimeController::HandlePlatformMessage @ engine/src/flutter/runtime/runtime_controller.cc:467`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L467)
- [`Engine::HandlePlatformMessage @ engine/src/flutter/shell/common/engine.cc:552`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L552)
- [`Shell::OnEngineHandlePlatformMessage @ engine/src/flutter/shell/common/shell.cc:1631`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1631)
- [`Shell 中 route_messages_through_platform_thread_ 置 true @ engine/src/flutter/shell/common/shell.cc:884`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L884)
- [`PlatformMessageHandler @ engine/src/flutter/shell/common/platform_message_handler.h:18`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L18)
- [`PlatformMessageHandler::HandlePlatformMessage @ engine/src/flutter/shell/common/platform_message_handler.h:24`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L24)
- [`PlatformMessageHandler::DoesHandlePlatformMessageOnPlatformThread @ engine/src/flutter/shell/common/platform_message_handler.h:32`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L32)
- [`PlatformMessageHandler::InvokePlatformMessageResponseCallback @ engine/src/flutter/shell/common/platform_message_handler.h:37`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L37)
- [`Shell::OnPlatformViewDispatchPlatformMessage @ engine/src/flutter/shell/common/shell.cc:1266`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1266)

**为什么这么设计**：`route_messages_through_platform_thread_` 是一段**有意的临时兼容**。[`shell.cc:884`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L884) 在 shell setup 时把它置 true，随即 Post 一个任务把它置回 false；注释（[`shell.cc:1652-1654`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1652-L1654)）解释：shell 初始化期间要兼容「在启动 isolate 的同一个事件里就注册消息 handler」的老写法。iOS/Android 的 handler 都自报 `false`（不保证平台线程），所以窗口期内消息会绕一圈平台线程。

**常见误解**：以为 `PlatformMessageHandler::HandlePlatformMessage` 的注释「invoked on the ui thread」意味着实现方可以在 UI 线程干活。Android/iOS 的实现都在里面立刻 Post 出去，`handlePlatformMessage` 自身几乎不做业务。

### 3.5 阶段五：Android — JNI 到 Java MethodChannel

**做什么**：`PlatformMessageHandlerAndroid::HandlePlatformMessage` 分配 `response_id`，把 `PlatformMessageResponse` 存进 `pending_responses_`（带 mutex），然后 `jni_facade_->FlutterViewHandlePlatformMessage`。JNI 侧 `PlatformViewAndroidJNIImpl::FlutterViewHandlePlatformMessage` 用 `fml::jni::AttachCurrentThread()` 拿 env，把 channel 转 jstring，有数据时 `NewDirectByteBuffer` + `releaseData()` 把裸指针当 jlong 传过去，调 `g_handle_platform_message_method`（即 Java 的 `handlePlatformMessage`）。Java `FlutterJNI.handlePlatformMessage` 转给 `platformMessageHandler`（注册于 `DartExecutor` 构造后的 `setPlatformMessageHandler(dartMessenger)`），即 `DartMessenger.handleMessageFromDart`：查 handler 表、未注册且允许缓冲就入 `bufferedMessages`，否则 `dispatchMessageToQueue` → `PlatformTaskQueue.dispatch`（`Handler(Looper.getMainLooper()).post`）。到了主线程，`invokeHandler` 调 `handler.onMessage(message, new Reply(flutterJNI, replyId))`；`MethodChannel.IncomingMethodCallHandler.onMessage` 做 `codec.decodeMethodCall`、调业务 handler、用 `Result.success/error/notImplemented` 回 `reply.reply(codec.encodeSuccessEnvelope(...))`。

**关键锚点**：
- [`FlutterMain::Register @ engine/src/flutter/shell/platform/android/library_loader.cc:20`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L20)（JNI 注册入口）
- [`PlatformMessageHandlerAndroid::HandlePlatformMessage @ engine/src/flutter/shell/platform/android/platform_message_handler_android.cc:56`](../../../flutter/engine/src/flutter/shell/platform/android/platform_message_handler_android.cc#L56)
- [`PlatformViewAndroidJNIImpl::FlutterViewHandlePlatformMessage @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1376`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1376)
- [`g_handle_platform_message_method @ engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:66`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L66)
- [`FlutterJNI.handlePlatformMessage @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1149)
- [`DartExecutor.setPlatformMessageHandler @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java:99`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java#L99)
- [`DartMessenger @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:32`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L32)
- [`DartMessenger.handleMessageFromDart @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:330`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L330)
- [`DartMessenger.dispatchMessageToQueue @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:299`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L299)
- [`PlatformTaskQueue @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java:13`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java#L13)
- [`MethodChannel (java) @ engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java:29`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java#L29)
- [`MethodChannel.IncomingMethodCallHandler.onMessage @ engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java:264`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java#L264)
- [`StandardMethodCodec.encodeMethodCall (java) @ engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java:35`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java#L35)

**为什么这么设计**：`NewDirectByteBuffer` + `releaseData()` 的组合是为了**零拷贝且明确所有权**：direct buffer 让 Java 直接读 native 内存，`releaseData()` 把 `MallocMapping` 的所有权交给 Java，最后由 `cleanupMessageData(messageData)`（[`DartMessenger.java:322`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L322) 的 finally）归还 —— 这也解释了为什么 `dispatchMessageToQueue` 的 `finally` 里一定要调它，少调就泄漏。`Reply` 用 `AtomicBoolean done`（[`DartMessenger.java:411`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L411) 起）保证「只能回一次」，重复 reply 直接抛 `IllegalStateException`。

**常见误解**：以为 `FlutterJNI.handlePlatformMessage` 在主线程被调用。它带 `@SuppressWarnings("unused")` 且注释明确写「Called by native on any thread」，真正的线程切换发生在 `DartMessenger.dispatchMessageToQueue`。

### 3.6 阶段六：iOS/macOS — ObjC 通道

**做什么**：`PlatformMessageHandlerIos::HandlePlatformMessage` 在锁内查 `message_handlers_[channel]`，取出 handler 与 task_queue，把 `releaseData()` 转成 `NSData`，构造 `run_handler` 块；有 task_queue 走 `[task_queue dispatch:]`，否则 `dispatch_async(dispatch_get_main_queue(), run_handler)`。块内调 `handler(data, ^(NSData* reply){ completer->Complete/CompleteEmpty })`。回包方向由 `PlatformMessageResponseDarwin::Complete` 做 `platform_task_runner_->PostTask` 再调 ObjC callback。出站方向：`FlutterMethodChannel.invokeMethod:arguments:result:` 用 `[_codec encodeMethodCall:]` 编码后 `[_messenger sendOnChannel:message:binaryReply:]`；`FlutterEngine` 的 `sendOnChannel:message:binaryReply:` 先查 `self.destroyed`（销毁后直接 drop），再用 `NSAssert` 断言 shell 在跑，包 `PlatformMessageResponseDarwin` 与 `PlatformMessage`，最后 `self.shell.GetPlatformView()->DispatchPlatformMessage(...)`。

**关键锚点**：
- [`PlatformMessageHandlerIos::HandlePlatformMessage @ engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:44`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L44)
- [`PlatformMessageHandlerIos::DoesHandlePlatformMessageOnPlatformThread @ engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:96`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L96)
- [`dispatch_async(dispatch_get_main_queue()) @ engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:86`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L86)
- [`PlatformMessageResponseDarwin::Complete @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/platform_message_response_darwin.mm:20`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/platform_message_response_darwin.mm#L20)
- [`FlutterMethodChannel (声明) @ engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterChannels.h:220`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterChannels.h#L220)
- [`FlutterMethodChannel.invokeMethod @ engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:287`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L287)
- [`FlutterMethodChannel.setMethodCallHandler @ engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:299`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L299)
- [`FlutterStandardMethodCodec.encodeMethodCall @ engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm:81`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm#L81)
- [`FlutterStandardMethodCodec.decodeEnvelope @ engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm:116`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm#L116)
- [`FlutterBinaryMessenger.sendOnChannel @ engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterBinaryMessenger.h:67`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterBinaryMessenger.h#L67)
- [`FlutterEngine.sendOnChannel @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:1252`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1252)
- `self.destroyed` 早返回 @ [engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:1256](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1256)
- [`self.shell.GetPlatformView()->DispatchPlatformMessage @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:1274`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1274)
- [`FlutterPlatformPlugin.handleMethodCall @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterPlatformPlugin.mm:113`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterPlatformPlugin.mm#L113)

**为什么这么设计**：iOS 的通道 handler 注册不是「引擎知道所有 channel」，而是反向的：`PlatformMessageHandlerIos` 维护 `channel → handler` 表，由 `setMessageHandlerOnChannel:` 填入。这样插件（包括 App 自己）可以在任意时刻注册/注销，引擎不需要预置名单。`FlutterEngine.destroyed` 的早返回是一种**防御性**设计：`destroyContext` 之后 shell 已不可用，此时再发消息只会崩。

**常见误解**：以为 `FlutterPlatformPlugin.mm` 里会找到 `FlutterMethodChannel` 的创建代码。它只实现 `handleMethodCall:result:`（一个巨大的 if-else 方法名分派），channel 实例由 `FlutterEngine` 持有并在 `maybeSetupPlatformViewChannels` 里 `setMethodCallHandler:` 挂上去（[`FlutterEngine.mm:734`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L734) / `:738`）。

### 3.7 阶段七：宿主如何持有并驱动引擎

**做什么**（Android）：`FlutterActivity.onCreate`（[`FlutterActivity.java:633`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L633)）里通过 `delegate.onCreate` 走到 `FlutterActivityAndFragmentDelegate.setUpFlutterEngine`（`:283`）——先看 `host.getCachedEngineId()`，非空就从 `FlutterEngineCache.getInstance().get(id)` 取（取不到抛 `IllegalStateException`），否则让 host 提供或新建。`onCreateView`（`:373`）创建 `FlutterView`，`host.attachToEngineAutomatically()` 为 true 时 `flutterView.attachToFlutterEngine(flutterEngine)`（`:407-409`）。`onResume`/`onPause` 转发给 delegate，delegate 再通知引擎的 `LifecycleChannel`（`appIsResumed`/`appIsInactive`）。`onDestroy`（[`FlutterActivity.java:914`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L914)）→ `delegate.onDestroyView()` + `delegate.onDetach()`（`:748`）：先 `host.cleanUpFlutterEngine`，再按 `shouldAttachEngineToActivity()` 走 `detachFromActivity` 或 `detachFromActivityForConfigChanges`，销毁 `PlatformPlugin`，`appIsDetached`，最后**只有** `host.shouldDestroyEngineWithHost()` 为 true 才 `flutterEngine.destroy()` 并从 cache 移除。

**做什么**（iOS）：`FlutterViewController.viewDidLoad`（[`FlutterViewController.mm:774`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L774)）在 `engineNeedsLaunch` 时 `launchEngine` 并 `setViewController:self`，否则若 `engine.viewController == self` 则 `attachView`；随后 `addInternalPlugins`。它的 `setMessageHandlerOnChannel:` 只是转发给 `self.engine.binaryMessenger`（`:2015-2019`）。

**关键锚点**：
- [`FlutterEngine (java) @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205)
- [`FlutterEngine.attachToJni @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:437`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L437)
- [`FlutterJNI.attachToNative @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:433`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L433)
- [`FlutterEngine.destroy @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:505`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L505)
- [`FlutterJNI.detachFromNativeAndReleaseResources @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:511`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L511)
- [`FlutterEngineCache @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java:29`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java#L29)
- [`FlutterEngineCache.get @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java:64`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java#L64)
- [`FlutterActivityAndFragmentDelegate.setUpFlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java:283`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L283)
- [`FlutterActivityAndFragmentDelegate.onCreateView @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java:373`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L373)
- [`FlutterActivityAndFragmentDelegate.onDetach @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java:748`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L748)
- [`FlutterActivity.onCreate @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java:633`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L633)
- [`FlutterActivity.onDestroy @ engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java:914`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L914)
- [`FlutterViewController.viewDidLoad @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm:774`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L774)
- [`FlutterViewController.setMessageHandlerOnChannel @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm:2015`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L2015)
- [`FlutterEngine.maybeSetupPlatformViewChannels @ engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:734`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L734)

**为什么这么设计**：「引擎归属」与「视图归属」被刻意拆开。`FlutterEngine` 拥有 native shell 与所有 plugin；`FlutterActivity`/`FlutterFragment` 只是**附着**（attach）到引擎上。`shouldDestroyEngineWithHost()` 与 `FlutterEngineCache` 的组合让「配置变更（旋转）」和「跨 Activity 复用」都不必重启引擎，代价是必须显式管理生命周期 —— 忘记 `remove` 就会泄漏一个活着的 shell。

**常见误解**：以为「Activity 销毁 = 引擎销毁」。默认 `shouldDestroyEngineWithHost()` 常与 cached engine 逻辑相反；用 cache 时引擎活得比 Activity 久。

### 3.8 阶段八：平台视图与三条渲染路径

**做什么**：Dart 侧 `AndroidView` / `UiKitView` 是 `StatefulWidget`，真正创建在 `_PlatformViewLinkState` / `PlatformViewSurface`（[`widgets/platform_view.dart:1265`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L1265) / `:1390`），渲染交给 `RenderAndroidView`（[`rendering/platform_view.dart:77`](../../../flutter/packages/flutter/lib/src/rendering/platform_view.dart#L77)）。当该平台视图被判定为「独立图层」时，Dart 侧画 `PlatformViewLayer(rect:, viewId:)`（[`rendering/layer.dart:1005`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1005)）而不是 `TextureLayer`。Android 侧 `PlatformViewsController` 有三条路径：`createForPlatformViewLayer`（`:168`，实为复用 Hybrid Composition，注释说「New code should be added to configureForHybridComposition」）、`createForTextureLayer`（`:194`，TLHC/Texture Layer Hybrid Composition，回一个 texture id 给 Dart 当 `TextureLayer`）、`configureForVirtualDisplay`（`:590`，把 view 塞进 `VirtualDisplay` 并绑到 GL texture）。TLHC 不可用时（`ViewUtils.hasChildViewOfType(embeddedView, VIEW_TYPES_REQUIRE_NON_TLHC)` 命中 `SurfaceView`、API < 23、或请求显式要求 fallback）按 `RequestedDisplayMode.TEXTURE_WITH_HYBRID_FALLBACK` 决定退到 HC 还是 VD（`:223-240`）。

**关键锚点**：
- [`AndroidView @ packages/flutter/lib/src/widgets/platform_view.dart:70`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L70)
- [`UiKitView @ packages/flutter/lib/src/widgets/platform_view.dart:313`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L313)
- [`PlatformViewLink @ packages/flutter/lib/src/widgets/platform_view.dart:1239`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L1239)
- [`_PlatformViewLinkState @ packages/flutter/lib/src/widgets/platform_view.dart:1265`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L1265)
- [`PlatformViewSurface @ packages/flutter/lib/src/widgets/platform_view.dart:1390`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L1390)
- [`RenderAndroidView @ packages/flutter/lib/src/rendering/platform_view.dart:77`](../../../flutter/packages/flutter/lib/src/rendering/platform_view.dart#L77)
- [`PlatformViewLayer @ packages/flutter/lib/src/rendering/layer.dart:1005`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1005)
- [`PlatformViewsController @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:54`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L54)
- [`createForPlatformViewLayer @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:168`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L168)
- [`createForTextureLayer @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L194)
- [`configureForHybridComposition @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:576`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L576)
- [`configureForVirtualDisplay @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:590`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L590)
- [`PlatformView (java 接口) @ engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformView.java:13`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformView.java#L13)

**为什么这么设计**：`TextureLayer` 走的是「先把 view 画进一个纹理，再像贴图一样合成」，性能好但与 Flutter 的合成顺序解耦，`SurfaceView` 这类自带 surface 的控件做不到；`PlatformViewLayer` 走的是「合成器把平台 view 当独立层叠上去」，能容纳 `SurfaceView` 但失去了与 Flutter 内容的正确交叠（只能用 `Overlay` 之类的 workaround）。`VirtualDisplay` 是最老、最稳、也最贵的路径。三条路径的选择逻辑集中在 [`PlatformViewsController.java:223-240`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L223-L240) 一处。

**常见误解**：把「Hybrid Composition」与「TLHC」混为一谈。TLHC 仍产出纹理 id（`createForTextureLayer` 返回 `long`），只是生成方式不同；HC 走 `PlatformViewLayer`，Dart 侧根本不拿纹理。

### 3.9 阶段九：桌面（Linux / Windows / GLFW）带过

**做什么**：Linux 嵌入层有自己的 `FlBasicMessageChannel`（`G_MODULE_EXPORT void fl_basic_message_channel_send`，[`fl_basic_message_channel.cc:226`](../../../flutter/engine/src/flutter/shell/platform/linux/fl_basic_message_channel.cc#L226)）；GLFW 外壳把引擎侧的 `FlutterPlatformMessage` 转成 `FlutterDesktopMessage`（`EngineOnFlutterPlatformMessage`，[`flutter_glfw.cc:567`](../../../flutter/engine/src/flutter/shell/platform/glfw/flutter_glfw.cc#L567)），出站走 `FlutterDesktopMessengerSendWithReply`（`:1125`）→ `FlutterEngineSendPlatformMessage`（`:1150`）。也就是说桌面侧不在 engine 内部实现通道语义，而是把消息透传给 **embedder API**（[`FlutterEngineSendPlatformMessage @ engine/src/flutter/shell/platform/embedder/embedder.cc:3155`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L3155)），由宿主进程自己决定怎么处理。

**关键锚点**：
- [`fl_basic_message_channel_send @ engine/src/flutter/shell/platform/linux/fl_basic_message_channel.cc:226`](../../../flutter/engine/src/flutter/shell/platform/linux/fl_basic_message_channel.cc#L226)
- [`EngineOnFlutterPlatformMessage @ engine/src/flutter/shell/platform/glfw/flutter_glfw.cc:567`](../../../flutter/engine/src/flutter/shell/platform/glfw/flutter_glfw.cc#L567)
- [`FlutterDesktopMessengerSendWithReply @ engine/src/flutter/shell/platform/glfw/flutter_glfw.cc:1125`](../../../flutter/engine/src/flutter/shell/platform/glfw/flutter_glfw.cc#L1125)
- [`FlutterEngineSendPlatformMessage @ engine/src/flutter/shell/platform/embedder/embedder.cc:3155`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L3155)

**为什么这么设计**：桌面平台没有「系统级 UI 工具包必须由引擎驱动」的约束，宿主可能用 GTK、Win32 或自绘，所以引擎只暴露 embedder C API，把通道的最终落点交给宿主。

**常见误解**：以为 Linux/Windows 也会像 Android 一样有 `PlatformMessageHandler` 的具体实现。它们更多是把 embedder 回调接上，语义在宿主侧。

## 4. 锚点表

| # | 符号 | 位置 | 侧 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `MethodChannel` | [`packages/flutter/lib/src/services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291) | Dart | 通道入口类 |
| 2 | `MethodChannel.invokeMethod` | [`packages/flutter/lib/src/services/platform_channel.dart:537`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L537) | Dart | 业务最常调的 API |
| 3 | `MethodChannel._invokeMethod` | [`packages/flutter/lib/src/services/platform_channel.dart:350`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L350) | Dart | 编码 + send + decode 的真实实现 |
| 4 | `MethodChannel.setMethodCallHandler` | [`packages/flutter/lib/src/services/platform_channel.dart:586`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L586) | Dart | 反向：注册 Dart 侧 handler |
| 5 | `OptionalMethodChannel` | [`packages/flutter/lib/src/services/platform_channel.dart:626`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L626) | Dart | missingOk=true 的变体 |
| 6 | `MethodCodec.encodeMethodCall` | [`packages/flutter/lib/src/services/message_codec.dart:68`](../../../flutter/packages/flutter/lib/src/services/message_codec.dart#L68) | Dart | codec 接口 |
| 7 | `StandardMethodCodec.encodeMethodCall` | [`packages/flutter/lib/src/services/message_codecs.dart:600`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L600) | Dart | 方法名 + 参数顺序写入 |
| 8 | `StandardMethodCodec.decodeEnvelope` | [`packages/flutter/lib/src/services/message_codecs.dart:638`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L638) | Dart | 首字节 0/1 区分成功与错误 |
| 9 | `BinaryMessenger.send` | [`packages/flutter/lib/src/services/binary_messenger.dart:70`](../../../flutter/packages/flutter/lib/src/services/binary_messenger.dart#L70) | Dart | messenger 抽象 |
| 10 | `_DefaultBinaryMessenger.send` | [`packages/flutter/lib/src/services/binding.dart:626`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L626) | Dart | Completer 包装处 |
| 11 | `_DefaultBinaryMessenger.handlePlatformMessage` | [`packages/flutter/lib/src/services/binding.dart:616`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L616) | Dart | 平台→Dart 的 push 入口 |
| 12 | `PlatformDispatcher.sendPlatformMessage` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678) | Dart(dart:ui) | 出站总闸 |
| 13 | `PlatformDispatcher.__sendPlatformMessage` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:698`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L698) | Dart(dart:ui) | `@Native` 绑定声明 |
| 14 | `PlatformDispatcher._dispatchPlatformMessage` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:825`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L825) | Dart(dart:ui) | 入站：平台→Dart |
| 15 | `ChannelBuffers` | [`engine/src/flutter/lib/ui/channel_buffers.dart:313`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L313) | Dart(dart:ui) | 入站缓冲 |
| 16 | `ChannelBuffers.kDefaultBufferSize` | [`engine/src/flutter/lib/ui/channel_buffers.dart:321`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L321) | Dart(dart:ui) | 默认容量 = 1 条 |
| 17 | `PlatformConfigurationNativeApi::SendPlatformMessage` | [`engine/src/flutter/lib/ui/dart_ui.cc:113`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L113) | C++ | dart_ui.cc 的 native 符号表条目 |
| 18 | `PlatformConfigurationNativeApi::SendPlatformMessage` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:603`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L603) | C++ | Dart→C++ 落地 |
| 19 | `PlatformConfigurationNativeApi::SendPlatformMessage` | [`engine/src/flutter/lib/ui/window/platform_configuration.h:687`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L687) | C++ | 头文件声明 |
| 20 | `UIDartState::HandlePlatformMessage` | [`engine/src/flutter/lib/ui/ui_dart_state.cc:223`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L223) | C++ | root isolate 与后台 isolate 分叉 |
| 21 | `PlatformMessageResponseDart` | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:55`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L55) | C++ | 回包对象，钉住 Dart 回调 |
| 22 | `PostCompletion` | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:26`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L26) | C++ | 回包 Post 回 UI 线程 |
| 23 | `RuntimeController::HandlePlatformMessage` | [`engine/src/flutter/runtime/runtime_controller.cc:467`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L467) | C++ | 转发给 Engine |
| 24 | `Engine::HandlePlatformMessage` | [`engine/src/flutter/shell/common/engine.cc:552`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L552) | C++ | 拦截 flutter/assets |
| 25 | `Shell::OnEngineHandlePlatformMessage` | [`engine/src/flutter/shell/common/shell.cc:1631`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1631) | C++ | 主分发点，含两条 DCHECK |
| 26 | `PlatformMessageHandler` | [`engine/src/flutter/shell/common/platform_message_handler.h:18`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L18) | C++ | 平台无关接口 |
| 27 | `PlatformMessageHandler::DoesHandlePlatformMessageOnPlatformThread` | [`engine/src/flutter/shell/common/platform_message_handler.h:32`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L32) | C++ | 线程承诺的查询 |
| 28 | `PlatformMessageHandler::InvokePlatformMessageResponseCallback` | [`engine/src/flutter/shell/common/platform_message_handler.h:37`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L37) | C++ | 回包接口（要求线程安全） |
| 29 | `PlatformView::DispatchPlatformMessage` | [`engine/src/flutter/shell/common/platform_view.cc:28`](../../../flutter/engine/src/flutter/shell/common/platform_view.cc#L28) | C++ | 平台→Dart 的出站 |
| 30 | `Shell::OnPlatformViewDispatchPlatformMessage` | [`engine/src/flutter/shell/common/shell.cc:1266`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1266) | C++ | 平台线程告警所在处 |
| 31 | `Shell::Create` | [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221) | C++ | 宿主能驱动引擎的前提 |
| 32 | `AndroidShellHolder → Shell::Create` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:159`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L159) | C++ | Android 侧真正建 shell |
| 33 | `FlutterMain::Register` | [`engine/src/flutter/shell/platform/android/library_loader.cc:20`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L20) | C++ | JNI 注册入口 |
| 34 | `PlatformMessageHandlerAndroid::HandlePlatformMessage` | [`engine/src/flutter/shell/platform/android/platform_message_handler_android.cc:56`](../../../flutter/engine/src/flutter/shell/platform/android/platform_message_handler_android.cc#L56) | C++ | Android handler 实现 |
| 35 | `PlatformViewAndroidJNIImpl::FlutterViewHandlePlatformMessage` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1376`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1376) | C++ | 跨 JNI 到 Java |
| 36 | `g_handle_platform_message_method` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:66`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L66) | C++ | JNI 方法签名表 |
| 37 | `FlutterJNI.dispatchPlatformMessage` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1194) | Java | Java→native 出站 |
| 38 | `FlutterJNI.handlePlatformMessage` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1149) | Java | native→Java 入站 |
| 39 | `FlutterJNI.ensureRunningOnMainThread` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1726`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1726) | Java | 线程断言实体 |
| 40 | `FlutterJNI.nativeInit` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194) | Java | 引擎起点（FLOW-04 入口） |
| 41 | `DartExecutor.setPlatformMessageHandler` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java:99`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java#L99) | Java | handler 注册点 |
| 42 | `DartMessenger.handleMessageFromDart` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:330`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L330) | Java | 查表 + 缓冲 |
| 43 | `DartMessenger.dispatchMessageToQueue` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:299`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L299) | Java | 切到平台主线程 |
| 44 | `PlatformTaskQueue` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java:13`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java#L13) | Java | Looper.getMainLooper().post |
| 45 | `MethodChannel (java)` | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java:29`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java#L29) | Java | 平台侧通道类 |
| 46 | `MethodChannel.IncomingMethodCallHandler.onMessage` | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java:264`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java#L264) | Java | 业务方法被调用的确切位置 |
| 47 | `StandardMethodCodec.encodeMethodCall (java)` | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java:35`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java#L35) | Java | Java 侧编码，须与 Dart 对齐 |
| 48 | `PlatformMessageHandlerIos::HandlePlatformMessage` | [`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:44`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L44) | C++ | iOS handler 实现 |
| 49 | `dispatch_async(dispatch_get_main_queue(), run_handler)` | [`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:86`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L86) | ObjC | 切到主线程的一行 |
| 50 | `PlatformMessageResponseDarwin::Complete` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/platform_message_response_darwin.mm:20`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/platform_message_response_darwin.mm#L20) | C++ | iOS 回包 |
| 51 | `FlutterMethodChannel (声明)` | [`engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterChannels.h:220`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterChannels.h#L220) | ObjC | 平台侧通道类 |
| 52 | `FlutterMethodChannel.invokeMethod` | [`engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:287`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L287) | ObjC | 编码 + sendOnChannel |
| 53 | `FlutterMethodChannel.setMethodCallHandler` | [`engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:299`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L299) | ObjC | 注册 + 回包封套 |
| 54 | `FlutterStandardMethodCodec.encodeMethodCall` | [`engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm:81`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm#L81) | ObjC | 与 Dart 对齐的编码 |
| 55 | `FlutterBinaryMessenger.sendOnChannel` | [`engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterBinaryMessenger.h:67`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Headers/FlutterBinaryMessenger.h#L67) | ObjC | messenger 抽象 |
| 56 | `FlutterEngine.sendOnChannel` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:1252`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1252) | ObjC | destroyed 检查 + 组包 |
| 57 | `FlutterPlatformPlugin.handleMethodCall` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterPlatformPlugin.mm:113`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterPlatformPlugin.mm#L113) | ObjC | flutter/platform 的方法分派 |
| 58 | `FlutterEngine.maybeSetupPlatformViewChannels` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:734`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L734) | ObjC | 内置 channel 注册 |
| 59 | `FlutterViewController.viewDidLoad` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm:774`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L774) | ObjC | 宿主 attach 引擎 |
| 60 | `FlutterViewController.setMessageHandlerOnChannel` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm:2015`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L2015) | ObjC | 转发给 engine.binaryMessenger |
| 61 | `FlutterEngine (java)` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205) | Java | 宿主持有的引擎对象 |
| 62 | `FlutterEngine.attachToJni` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:437`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L437) | Java | 引擎↔native 绑定 |
| 63 | `FlutterEngine.destroy` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:505`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L505) | Java | 销毁顺序（含 dartExecutor 解绑） |
| 64 | `FlutterJNI.detachFromNativeAndReleaseResources` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:511`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L511) | Java | nativeDestroy |
| 65 | `FlutterEngineCache` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java:29`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngineCache.java#L29) | Java | 跨 Activity 复用 |
| 66 | `FlutterActivityAndFragmentDelegate.setUpFlutterEngine` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java:283`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L283) | Java | 缓存引擎优先 |
| 67 | `FlutterActivityAndFragmentDelegate.onDetach` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java:748`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L748) | Java | 是否销毁引擎的判定处 |
| 68 | `FlutterActivity.onCreate` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java:633`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L633) | Java | Activity 生命周期起点 |
| 69 | `PlatformViewsController.createForTextureLayer` | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L194) | Java | TLHC 路径 |
| 70 | `PlatformViewsController.configureForVirtualDisplay` | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java:590`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L590) | Java | VirtualDisplay 路径 |
| 71 | `PlatformViewLayer` | [`packages/flutter/lib/src/rendering/layer.dart:1005`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1005) | Dart | HC 在 Dart 侧的图层 |
| 72 | `RenderAndroidView` | [`packages/flutter/lib/src/rendering/platform_view.dart:77`](../../../flutter/packages/flutter/lib/src/rendering/platform_view.dart#L77) | Dart | 平台视图的 render object |
| 73 | `AndroidView` | [`packages/flutter/lib/src/widgets/platform_view.dart:70`](../../../flutter/packages/flutter/lib/src/widgets/platform_view.dart#L70) | Dart | 平台视图 widget |
| 74 | `FlutterDesktopMessengerSendWithReply` | [`engine/src/flutter/shell/platform/glfw/flutter_glfw.cc:1125`](../../../flutter/engine/src/flutter/shell/platform/glfw/flutter_glfw.cc#L1125) | C++ | 桌面透传 |
| 75 | `FlutterEngineSendPlatformMessage` | [`engine/src/flutter/shell/platform/embedder/embedder.cc:3155`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L3155) | C++ | embedder C API |

## 5. Dart ↔ C++ ↔ 平台 三段边界

本篇核心。三段各给「符号 + 相对路径:行号」，每一跳都可在本树打开对应行核对。

### 5.1 第一段：Dart 侧 —— `_sendPlatformMessage` 到 native 绑定函数

| 跳 | 符号 | 位置 |
| --- | --- | --- |
| 1 | `MethodChannel._invokeMethod` 编码后调 `binaryMessenger.send` | [`packages/flutter/lib/src/services/platform_channel.dart:350`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L350) |
| 2 | `_DefaultBinaryMessenger.send` 建 Completer | [`packages/flutter/lib/src/services/binding.dart:626`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L626) |
| 3 | `PlatformDispatcher.sendPlatformMessage`（zone 包装） | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678) |
| 4 | `PlatformDispatcher._sendPlatformMessage`（一行转发） | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:689`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L689) |
| 5 | `PlatformDispatcher.__sendPlatformMessage`（`@Native` 符号 `PlatformConfigurationNativeApi::SendPlatformMessage`） | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:698`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L698) |

第一次线程「无切换」：这一段全部在 Dart UI isolate 上同步执行，只产生一个 `Future`。真正的跨语言发生在第 5 跳的 `external` 调用。

### 5.2 第二段：C++ 侧 —— native 绑定函数到 `PlatformMessageHandler`

| 跳 | 符号 | 位置 |
| --- | --- | --- |
| 6 | `PlatformConfigurationNativeApi::SendPlatformMessage`（dart_ui.cc 的 native 符号表条目） | [`engine/src/flutter/lib/ui/dart_ui.cc:113`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L113) |
| 7 | `PlatformConfigurationNativeApi::SendPlatformMessage` 实现（root isolate 校验 + 包 response） | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:603`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L603) |
| 8 | `PlatformMessageResponseDart` 构造（钉住 Dart 回调 + ui_task_runner） | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:55`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L55) |
| 9 | 文件内 `HandlePlatformMessage`：`MallocMapping::Copy` 成 `PlatformMessage` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:585`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L585) |
| 10 | `UIDartState::HandlePlatformMessage`（分叉 root / background isolate） | [`engine/src/flutter/lib/ui/ui_dart_state.cc:223`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L223) |
| 11 | `RuntimeController::HandlePlatformMessage`（转 client_） | [`engine/src/flutter/runtime/runtime_controller.cc:467`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L467) |
| 12 | `Engine::HandlePlatformMessage`（拦 `flutter/assets`） | [`engine/src/flutter/shell/common/engine.cc:552`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L552) |
| 13 | `Shell::OnEngineHandlePlatformMessage`（UI 线程 DCHECK + route 判断） | [`engine/src/flutter/shell/common/shell.cc:1631`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1631) |
| 14 | `PlatformMessageHandler::HandlePlatformMessage`（纯虚，平台实现接棒） | [`engine/src/flutter/shell/common/platform_message_handler.h:24`](../../../flutter/engine/src/flutter/shell/common/platform_message_handler.h#L24) |

**第一次线程切换**在 [`shell.cc:1642-1668`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1642-L1668) 的 `route_messages_through_platform_thread_` 分支：`task_runners_.GetPlatformTaskRunner()->PostTask(...)` 内又 `ui_task_runner->PostTask(...)`，即 UI → Platform → UI。窗口期结束后（[`shell.cc:888`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L888) 已把标志置 false），这一跳变成同线程直接调用，不再切换。

### 5.3 第三段：平台侧 —— JNI/ObjC 到 `MethodChannel`

| 跳 | 符号 | 位置 |
| --- | --- | --- |
| 15 | `PlatformMessageHandlerAndroid::HandlePlatformMessage`（分配 response_id） | [`engine/src/flutter/shell/platform/android/platform_message_handler_android.cc:56`](../../../flutter/engine/src/flutter/shell/platform/android/platform_message_handler_android.cc#L56) |
| 16 | `PlatformViewAndroidJNIImpl::FlutterViewHandlePlatformMessage`（`AttachCurrentThread` + `NewDirectByteBuffer`） | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1376`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1376) |
| 17 | JNI 方法名/签名表 `g_handle_platform_message_method` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:66`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L66) |
| 18 | `FlutterJNI.handlePlatformMessage`（转给 platformMessageHandler） | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1149`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1149) |
| 19 | `DartMessenger.handleMessageFromDart`（查表 / 入缓冲） | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:330`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L330) |
| 20 | `nonnullTaskQueue.dispatch`（`dispatchMessageToQueue` 内） | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:326`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L326) |
| 21 | `PlatformTaskQueue.dispatch`（`Handler(Looper.getMainLooper()).post`） | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java:19`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/PlatformTaskQueue.java#L19) |
| 22 | `MethodChannel.IncomingMethodCallHandler.onMessage`（decode + 调 handler） | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java:264`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/MethodChannel.java#L264) |
| 23 | `StandardMethodCodec.decodeMethodCall`（Java 侧对称解码） | [`engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java:46`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java#L46) |

**第二次线程切换**在第 20→21 跳：`dispatchMessageToQueue` 里按 `handlerInfo.taskQueue`（默认 `platformTaskQueue`）投递，落到 Android 主线程（platform thread）。此后 `onMessage` 及其业务代码都在主线程执行。

iOS 侧的对应三段（同样是「C++ → 平台」再「平台内切主线程」）：

| 跳 | 符号 | 位置 |
| --- | --- | --- |
| 15' | `PlatformMessageHandlerIos::HandlePlatformMessage`（锁内查 handler 表） | [`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:44`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L44) |
| 16' | `dispatch_async(dispatch_get_main_queue(), run_handler)` | [`engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm:86`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L86) |
| 17' | `FlutterMethodChannel.setMethodCallHandler` 的 messageHandler 块（decode + 业务 + 回包） | [`engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:299`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L299) |
| 18' | `FlutterMethodChannel.invokeMethod`（反方向：ObjC → Dart） | [`engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm:287`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterChannels.mm#L287) |
| 19' | `FlutterEngine.sendOnChannel`（组 `PlatformMessage` 后 `DispatchPlatformMessage`） | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm:1252`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1252) |

### 5.4 回包：三段反向

| 跳 | 符号 | 位置 |
| --- | --- | --- |
| R1 | `DartMessenger.Reply.reply`（`AtomicBoolean` 防重复） | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java:423`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L423) |
| R2 | `FlutterJNI.invokePlatformMessageResponseCallback` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1238`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1238) |
| R3 | `PlatformMessageHandlerAndroid::InvokePlatformMessageResponseCallback`（从 pending_responses_ 取回） | [`engine/src/flutter/shell/platform/android/platform_message_handler_android.cc:13`](../../../flutter/engine/src/flutter/shell/platform/android/platform_message_handler_android.cc#L13) |
| R4 | `PlatformMessageResponseDart::Complete` → `PostCompletion` | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:70`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L70) |
| R5 | `ui_task_runner->PostTask`（`PostCompletion` 内，随后 `Dart_Invoke`） | [`engine/src/flutter/lib/ui/window/platform_message_response_dart.cc:39`](../../../flutter/engine/src/flutter/lib/ui/window/platform_message_response_dart.cc#L39) |
| R6 | Dart 侧 `completer.complete(reply)` | [`packages/flutter/lib/src/services/binding.dart:638`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L638) |

### 5.5 必须回答的三个问题

**Q1：一次 `invokeMethod` 跨了几次线程切换？在哪一行发生？**

出站方向**两次**（在默认配置下，Android）：

1. **UI 线程 → Platform 线程**：[`Shell::OnEngineHandlePlatformMessage @ engine/src/flutter/shell/common/shell.cc:1631`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1631)，在 [`shell.cc:1655`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1655) 附近的 `task_runners_.GetPlatformTaskRunner()->PostTask(...)`。注意这一跳**只在 `route_messages_through_platform_thread_ == true` 的 shell 启动窗口期内发生**（标志在 [`shell.cc:884`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L884) 置 true、[`shell.cc:888`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L888) 的 PostTask 里置回 false），窗口期外同线程直通。
2. **任意线程 → Android 主线程**：`DartMessenger.dispatchMessageToQueue @ .../dart/DartMessenger.java:299` 里的 `nonnullTaskQueue.dispatch(myRunnable)`（[`DartMessenger.java:326`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L326)），实际投递动作在 `PlatformTaskQueue.dispatch @ .../dart/PlatformTaskQueue.java:19` 的 `handler.post(runnable)`。

回程**再一次**：`PlatformMessageResponseDart::Complete` 的 `PostCompletion` 里 `ui_task_runner->PostTask`（`.../platform_message_response_dart.cc:39`）把回调从平台线程送回 UI 线程 —— 加上 `PlatformMessageResponseDarwin::Complete` 在 iOS 上还有一次 `platform_task_runner_->PostTask`（`.../platform_message_response_darwin.mm:20`）。

**结论**：一次往返最少 2 次线程切换（出站 1 次进平台线程 + 回站 1 次回 UI 线程），启动窗口期与 iOS 上各多一次，最多 4 次。

**Q2：通道名和参数怎么编码？大小有限制吗（代码依据）？**

编码格式写在 `StandardMethodCodec` 的类注释里（[`packages/flutter/lib/src/services/message_codecs.dart:580`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L580) 起的注释块），实现是：
- **方法调用**：`messageCodec.writeValue(buffer, methodCall.method)` 再 `writeValue(buffer, methodCall.arguments)` —— 即「方法名字符串的 StandardMessageCodec 编码」+「参数的 StandardMessageCodec 编码」拼接（[`message_codecs.dart:600-605`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L600-L605)）。**通道名不在这段字节里**，它是 `sendPlatformMessage` 的独立 `name` 参数、作为 C++ 的 `std::string` 与 JNI 的 `jstring` 单独传递（[`platform_view_android_jni_impl.cc:1397`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1397) 的 `java_channel` 实参）。
- **成功回包**：首字节 `0` + 结果值的编码（[`message_codecs.dart:621`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L621)）。
- **错误回包**：首字节 `1` + 错误码 + 错误消息 + 详细信息三段编码（[`message_codecs.dart:628`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L628)）。
- **单个值**的编码由 `StandardMessageCodec`（[`message_codecs.dart:263`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L263)）负责，它用一个类型标记字节区分 null/bool/int/double/String/Uint8List/Int32List/Int64List/Float64List/List/Map。

**大小限制**：本树**没有**找到针对单条消息字节数的显式上限检查。可查到的相关约束只有三个，都不等价于「消息大小上限」：
1. `ChannelBuffers.kDefaultBufferSize = 1`（[`engine/src/flutter/lib/ui/channel_buffers.dart:321`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L321)）—— 这是**条数**容量，不是字节数。
2. `resizeChannelBuffer` / `BasicMessageChannel.resizeChannelBuffer`（`.../common/MethodChannel.java:157` 附近）—— 改的也是条数。
3. `WriteBuffer(startCapacity: 64)`（[`message_codecs.dart:18`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L18) 的 `_writeBufferStartCapacity`）—— 只是初始容量，会增长。

因此正确表述是：**代码层面无显式大小上限**；真实上限来自平台（JNI direct buffer、Binder 事务、NSData 大小）与内存，这些不在本树可证范围，已计入 `unverifiable`。

**Q3：宿主销毁时正在等待的 Dart future 会怎样？代码里有没有兜底？**

逐段看：

- **Dart 侧**：`_DefaultBinaryMessenger.send`（[`binding.dart:626`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L626)）只创建 `Completer<ByteData?>`，唯一的 complete 路径是 `sendPlatformMessage` 的 reply 回调（[`binding.dart:637-651`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L637-L651)）。回调里只有 `try/catch` 包 `completer.complete`，**没有任何 engine-detach / timeout / cancel 分支**。所以只要回包不来，`completer.future` 永不完成。
- **C++ 侧**：`PlatformMessageResponseDart` 的析构（`.../platform_message_response_dart.cc:63`）只做 `ui_task_runner_->PostTask(... callback.Clear())`，即「把持久化引用清掉」，**不会**给 Dart 侧发一个空回包。`PostCompletion` 开头有 `if (callback.is_empty()) return;`（`.../platform_message_response_dart.cc:31-33`），也只是早退。
- **Android 侧**：`DartMessenger.pendingReplies`（[`DartMessenger.java:55`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L55)）全树只有 `put`（`:270`）与 `remove(replyId)`（`:366`），**没有 `clear()`**；`FlutterEngine.destroy()`（[`FlutterEngine.java:505`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L505)）的销毁顺序里也没有清理 pendingReplies 的语句。`DartExecutor.onDetachedFromJNI`（[`DartExecutor.java:109-115`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java#L109-L115)）只把 `platformMessageHandler` 置 null。
- **iOS 侧**：`FlutterEngine.sendOnChannel` 在 `self.destroyed` 时**直接 return**（[`FlutterEngine.mm:1256-1258`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1256-L1258)，注释写「Drop any messages after the engine has been destroyed」），此时连 `PlatformMessageResponseDarwin` 都没建，ObjC 的 completion 回调永远不会被调用。

**结论**：宿主销毁时正在等待的 `invokeMethod` future **没有兜底，会永久挂起**（Dart 侧 Completer 无超时/无取消；native 侧不补发空回包；Java 侧 pendingReplies 不清理）。调用方必须自己加 `.timeout(...)`。这是代码事实，不是推测；但「实际是否表现为挂起」属于运行期行为，已计入 `unverifiable`。

## 6. 与其他流程的衔接

只用三个冻结 anchor_id，from/to 都带实测行号。

### 6.1 `H-ENGINE-TO-EMBEDDER`（FLOW-04 → FLOW-11，方向 in）

- **from**：FLOW-04 的终点是 `Engine::Run` 之后 dart:ui 的 `PlatformDispatcher` 已可用、`Shell` 已 setup 并把 `platform_message_handler_` 绑成 `platform_view_->GetPlatformMessageHandler()`（[`engine/src/flutter/shell/common/shell.cc:883`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L883)）。此后宿主（`FlutterEngine`/`FlutterViewController`）才能通过 `attachToNative`/`launchEngine` 驱动引擎收发消息。
- **to**：[`Shell::Create @ engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)
- **本篇用到的延伸**：[`AndroidShellHolder → Shell::Create @ engine/src/flutter/shell/platform/android/android_shell_holder.cc:159`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L159)；[`FlutterJNI.attachToNative @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:433`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L433)。

### 6.2 `H-PLATFORM-TO-INPUT`（FLOW-11 → FLOW-07，方向 out）

- **from**：平台侧触摸/按键**不走**通道，由引擎编码成 `PointerDataPacket` 后经 [`PlatformConfiguration::DispatchPointerDataPacket @ engine/src/flutter/lib/ui/window/platform_configuration.cc:385`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L385) 送入 dart:ui，再进 Dart 的 [`_dispatchPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:474`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L474)。
- **to**：[`PlatformDispatcher.onPointerDataPacket @ engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465)
- **说明**：这是一条与平台通道并行的独立通路 —— 通道传「方法调用」，输入传「原始事件」。两者的共同点只有「都从平台线程发起、都由引擎在 UI 线程消费」。

### 6.3 `H-INPUT-TO-PLATFORM`（FLOW-07 → FLOW-11，方向 in）

- **from**：[`SemanticsOwner.sendSemanticsUpdate @ packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105)
- **to**：[`PlatformDispatcher.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)（契约 v3 修订值）
- **实际链路**：语义树更新在 [`FlutterView.updateSemantics @ engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982) 通过 `@Native` 的 [`PlatformConfigurationNativeApi::UpdateSemantics @ engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720) 直接进 C++，**不经过** `sendPlatformMessage`；而语义**事件**（如 `SemanticsNode.sendEvent`）才走 `flutter/accessibility` 通道（[`SystemChannels.accessibility @ packages/flutter/lib/src/services/system_channels.dart:413`](../../../flutter/packages/flutter/lib/src/services/system_channels.dart#L413)）落到下面的 `sendPlatformMessage`。也就是说 `H-INPUT-TO-PLATFORM` 的主路径（语义**树**）是 `updateSemantics`，而语义**事件** / 文本输入才走 `sendPlatformMessage`。
**契约已按本发现修订为 v3**：`to` 从 `sendPlatformMessage`(:678) 改为 `updateSemantics`(:982)，
FLOW-07 文档亦已按同一口径书写，两侧一致。

## 7. open_questions

1. `ChannelBuffers.kDefaultBufferSize = 1` 配「先 push 再发」的语义（[`channel_buffers.dart:80-145`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L80-L145)），连续多次平台→Dart 消息是否会丢？丢的是最旧还是最新？需要逐行读 `_dropOverflowMessages`（[`channel_buffers.dart:162`](../../../flutter/engine/src/flutter/lib/ui/channel_buffers.dart#L162)）确认。
2. `DartMessenger.pendingReplies` 在 `FlutterEngine.destroy()` 后无清理路径（[`DartMessenger.java:55`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartMessenger.java#L55) / `:270` / `:366`），若宿主在 `await` 期间销毁引擎，`BinaryReply` 泄漏且 Dart future 永不完成 —— 是有意取舍还是待修？
3. `route_messages_through_platform_thread_` 的启动窗口期（[`shell.cc:884`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L884) 置 true、`:888` 置 false）边界条件是否有测试覆盖？窗口期内消息绕行平台线程是否可能与首帧竞争？
4. iOS 的 `DoesHandlePlatformMessageOnPlatformThread` 返回 `false`（[`platform_message_handler_ios.mm:96`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/platform_message_handler_ios.mm#L96)），导致 Shell 先把消息 Post 到 platform task runner、再 `dispatch_async(dispatch_get_main_queue())`，这是必要同步还是多余一跳？注释未说明。
5. `PlatformViewLayer` 与 `TextureLayer` 的判定条件在 Dart 侧（[`rendering/layer.dart:1005`](../../../flutter/packages/flutter/lib/src/rendering/layer.dart#L1005)）与 Java 侧（[`PlatformViewsController.java:110-116`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/platform/PlatformViewsController.java#L110-L116) 的注释）各自表述，两边是否严格互为镜像？未找到单一真源。
6. `StandardMethodCodec` 的线上格式在 Dart、Java、ObjC 三处各有一份实现（[`message_codecs.dart:600`](../../../flutter/packages/flutter/lib/src/services/message_codecs.dart#L600)、[`StandardMethodCodec.java:35`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/plugin/common/StandardMethodCodec.java#L35)、[`FlutterStandardCodec.mm:81`](../../../flutter/engine/src/flutter/shell/platform/darwin/common/framework/Source/FlutterStandardCodec.mm#L81)），是否有跨语言一致性测试？仓内未确认。
