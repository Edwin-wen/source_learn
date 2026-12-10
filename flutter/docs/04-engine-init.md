---
doc_id: FLOW-04
title: 引擎启动、隔离区与初始化
owner: flow-engine-init
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "Android 宿主进程侧：System.loadLibrary → JNI_OnLoad → FlutterMain::Register/Init 的 JNI 注册与 Settings 落盘"
  - "FlutterLoader.startInitialization/ensureInitializationComplete → FlutterJNI.nativeInit → FlutterMain::Init 的 VM 参数与 kernel 路径准备"
  - "FlutterEngine 构造 → FlutterJNI.attachToNative → nativeAttach → AndroidShellHolder 构造（线程宿主 + TaskRunners）"
  - "Shell::Create / Shell::CreateWithSnapshot / Shell::CreateShellOnPlatformThread 的四线程装配顺序与 Shell::Setup 的前置条件"
  - "Dart VM 启动时机（DartVMRef::Create/DartVM::DartVM/DartVMInitializer::Initialize）与 root isolate 创建时机（Engine::Run → LaunchRootIsolate）"
  - "DartIsolate 的 Phase 状态机：LoadLibraries → LibrariesSetup → Prepare → Ready → RunFromLibrary → Running"
  - "dart:ui 的原生绑定注册机制（Dart_SetFfiNativeResolver + FFI_FUNCTION_LIST + tonic::FfiDispatcher）"
  - "Dart PlatformDispatcher.scheduleFrame 到 C++ 的完整符号配对链路，以及 Animator → Rasterizer 的 layer tree 交接"
  - "框架侧 BindingBase 构造链、WidgetsFlutterBinding.ensureInitialized、runApp/_runWidget 的时序"
  - "线程模型专题：UI/raster/IO/platform 四个 task runner 的线程归属、Dart future 的执行线程、merged platform+UI thread"
scope_out:
  - "Impeller/Skia 后端选择与 GPU 后端初始化的实际行为（见 FLOW-11 及图形类流程）"
  - "首帧管线之后的 widget/element/render 树构建细节（见 FLOW-08）"
  - "文本排版内部（ParagraphBuilderSkia 之下）与 Skia/Impeller 的 shader 编译（见 FLOW-09）"
  - "热重载/热重启的 kernel 重载与 Engine::Restart 之后的状态迁移（见 FLOW-05 相关部分）"
  - "Android Gradle 打包、AOT 产物生成、libflutter.so 的实际分发与 ABI 选择（见 FLOW-01/FLOW-02）"
  - "iOS/macOS 逐行细节：只用一小节对比，不做逐锚点展开"
entry_anchor: "FlutterJNI.nativeInit @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194"
exit_anchor:  "void runApp @ packages/flutter/lib/src/widgets/binding.dart:1946"
handoff:
  - peer: FLOW-11
    direction: out
    anchor_id: "H-ENGINE-TO-EMBEDDER"
    from: "FlutterJNI.attachToNative 经 nativeAttach 进入 JNI 实现 AttachJNI，构造 AndroidShellHolder 并调用 Shell::Create"
    to:   "Shell::Create @ engine/src/flutter/shell/common/shell.cc:221"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-ENGINE-TO-FRAME"
    from: "Shell::Create 返回后 root isolate 处于 Phase::Ready 未运行，Shell::RunEngine 把 RunConfiguration 投递到 UI task runner 调用 Engine::Run"
    to:   "Engine::Run @ engine/src/flutter/shell/common/engine.cc:215"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-ENGINE-TO-TEXT"
    from: "dart:ui ParagraphBuilder.build（@Native platform 符号经 FfiDispatcher 解析）落到 C++ ParagraphBuilder::build"
    to:   "ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82"
unverifiable:
  - "本树没有 bin/cache、没有 bin/cache/dart-sdk，也没有 engine/src/out，引擎与 Dart VM 均不可编译、不可运行；所有「实际启动耗时 / 实际线程名 / 实际帧数」结论都无法实测"
  - "本树 engine/src/flutter/third_party 只有 tonic/boringssl/libjpeg-turbo 等少量目录，没有 skia、没有 dart（Dart SDK 源码）；因此 dart:isolate 的 _getStartMainIsolateFunction、Dart_SetFfiNativeResolver 的 VM 侧实现均无法核对，只能确认引擎侧调用点"
  - "DartVMInitializer::Initialize 的实际内容不在本树（属 Dart SDK 的 embedder API），只能确认 Dart_InitializeParams 的字段装配与调用时机"
  - "Android 上 merged platform+UI thread 为默认值时，主线程实际承担的排队延迟无法实测；AndroidShellHolder 的单测 android_shell_holder_unittests.cc 只能证明分支存在，不能证明线上时序"
  - "Impeller context 创建（Shell::CreateShellOnPlatformThread 中 100+ ms 的注释）与 Vulkan 后端实际耗时无法实测，本树无 Impeller 渲染后端依赖"
  - "FramePipeline 深度在 Android 上取 2 还是 1 取决于 platform task runner 与 raster task runner 是否为同一个（animator.cc 的编译期分支），本树无法运行判定；按代码 Android 上二者不同线程，应为 2"
  - "skwasm/canvaskit 与服务 isolate（Dart_CreateAndStartServiceIsolate）不在本篇范围内，未验证其初始化是否插入本篇时序"
open_questions:
  - "engine/src/flutter/shell/common/engine.h 的类注释称「engine 实例创建时 root isolate 就已被创建」，但当前代码里 root isolate 由 Engine::Run → RuntimeController::LaunchRootIsolate 创建；该注释疑为 stale doc。需要用 git log -S 追到引入 LaunchRootIsolate 的那次重构确认，本篇未完成这条考古"
  - "Settings::merged_platform_ui_thread 默认值为 kEnabled，但 Android 侧 FlutterLoader 并未默认追加 --merged-platform-ui-thread=mergeAfterLaunch；谁在什么条件下会选择 kMergeAfterLaunch（FlutterLoaderTest 里有断言，但那是测试）未确认"
  - "SettingsFromCommandLine(command_line, true) 在 Android 上把 require_merged_platform_ui_thread 置真，因此 --disable-merged-platform-ui-thread 会 FML_CHECK 崩溃；这是有意的产品约束还是过渡期防御，代码注释未说明"
  - "DartIsolate 用 is_root_isolate 标记 root isolate，代码里没有名为「UI isolate」的符号；把 UI isolate 等同于 root isolate 在 platform isolate（enable_platform_isolates）场景下是否仍成立，未验证"
  - "kMergeAfterLaunch 分支跳过 Dart_SetCurrentThreadOwnsIsolate，且把 UI task runner 并到 platform 线程；Dart VM 对「isolate 先在 A 线程创建、后在 B 线程运行」的容忍边界未在引擎侧文档化，未验证"
  - "PlatformConfiguration::BeginFrame 在一次 C++ 调用里先 DartInvoke(_beginFrame) 再 FlushMicrotasksNow 再 DartInvokeVoid(_drawFrame)，把 JS 风格的两段帧合成一次调用；这与 SchedulerBinding.handleBeginFrame/handleDrawFrame 的两段语义如何精确对应（尤其 midFrameMicrotasks 阶段）未逐行验证"
  - "Animator 的 FramePipeline 深度由 SHELL_ENABLE_METAL 与「platform runner 是否等于 raster runner」两个条件决定（animator.cc:30-40）；Android merged-platform+UI 但 raster 独立的默认配置下应为 2，但本树不可运行，无法实测确认实际取到的深度"
---

## 1. 一句话总览

宿主进程先 `System.loadLibrary("flutter")` 触发 `JNI_OnLoad`（[`library_loader.cc:12`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L12)）把 `nativeInit` 绑到 `FlutterMain::Init`；`FlutterLoader.ensureInitializationComplete` 在**主线程**调 `FlutterJNI.nativeInit`（[`FlutterJNI.java:228`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L228)）完成 Settings 与 kernel 路径落盘；`FlutterEngine` 构造里 `attachToNative` → `nativeAttach` → `AttachJNI` 新建 `AndroidShellHolder`，它在**当前线程（Android 主线程 = platform 线程）**上建好 `ThreadHost` 与 `TaskRunners` 后调 `Shell::Create`；`Shell::Create` 先在 platform 线程上 `DartVMRef::Create` **把 Dart VM 启动起来**，然后按 raster → IO → UI 的顺序把三个子系统分别投递到各自 task runner 上创建，最后 `Shell::Setup` 用四个 future 汇合，此时 **root isolate 还不存在**；真正创建 root isolate 的是稍后的 `Shell::RunEngine` → `Engine::Run` → `LaunchRootIsolate` → `DartIsolate::CreateRootIsolate`（`Phase::LibrariesSetup` → `Prepare` → `Ready`）→ `RunFromLibrary` 调 `dart:ui` 的 `_runMain`（`Phase::Running`），`_runMain` 再调用户 `main()`；用户 `main()` 里 `runApp` 才第一次 `WidgetsFlutterBinding.ensureInitialized()`，按 mixin 线性化逆序把 7 层 binding 的 `initInstances` 全部跑完，然后 `scheduleAttachRootWidget` + `scheduleWarmUpFrame` 交出首帧。

一句话的版本：**VM 在 `Shell::Create` 里起，isolate 在 `Engine::Run` 里起，`runApp` 在 isolate 里的 `main()` 里起**——三者是三段，不是一件。

---

## 2. 时序图（宿主进程到 runApp）

```mermaid
sequenceDiagram
    autonumber
    participant Java as Java 宿主 (Activity/FlutterActivity)
    participant JNI as FlutterJNI (Java)
    participant Loader as FlutterLoader (Java)
    participant Main as FlutterMain (C++)
    participant Holder as AndroidShellHolder (C++)
    participant Shell as Shell (C++)
    participant VM as DartVM / DartVMRef (C++)
    participant Engine as Engine (C++)
    participant RC as RuntimeController (C++)
    participant Iso as DartIsolate (C++)
    participant DartUI as dart:ui (_runMain/hooks.dart)
    participant FW as framework (binding.dart)

    Java->>JNI: System.loadLibrary("flutter") ⇒ JNI_OnLoad (library_loader.cc:12)
    JNI->>Main: FlutterMain::Register (library_loader.cc:20) 绑定 nativeInit
    Java->>Loader: startInitialization (FlutterLoader.java:159)
    Loader->>Loader: initTask: flutterJNI.loadLibrary (FlutterLoader.java:206)
    Loader->>JNI: ensureInitializationComplete (FlutterLoader.java:304) ⇒ flutterJNI.init (:604)
    JNI->>Main: nativeInit (FlutterJNI.java:194/228) ⇒ FlutterMain::Init (flutter_main.cc:89)
    Main->>Main: SettingsFromCommandLine(command_line, true) (flutter_main.cc:105) + g_flutter_main.reset (:205)

    Java->>JNI: new FlutterEngine(...) (FlutterEngine.java:205/327)
    JNI->>Loader: flutterLoader.ensureInitializationComplete (FlutterEngine.java:388)
    JNI->>JNI: attachToNative (FlutterJNI.java:433) ⇒ nativeAttach (:449)
    JNI->>Holder: AttachJNI (platform_view_android_jni_impl.cc:187) ⇒ new AndroidShellHolder (android_shell_holder.cc:82)
    Holder->>Holder: ThreadHostConfig(kRaster|kIo[|kUi]) + TaskRunners (:151)
    Holder->>Shell: Shell::Create (shell.cc:221) 【阻塞】
    Shell->>Shell: PerformInitializationTasks (:229)
    Shell->>VM: InferVmInitDataFromSettings (:204/:233) ⇒ DartVMRef::Create (dart_vm_lifecycle.cc:45)
    VM->>VM: DartVM::DartVM (dart_vm.cc:262) ⇒ DartVMInitializer::Initialize (dart_vm.cc:449)
    Note over Shell,VM: Dart VM 在这一刻启动 —— 早于 Engine::Run
    Shell->>Shell: CreateWithSnapshot (shell.cc:444) ⇒ 投递到 platform runner (:473)
    Shell->>Holder: CreateShellOnPlatformThread (:252) / Shell 构造 (:509)
    Shell->>Shell: on_create_platform_view 在 platform 线程 (:278)
    Shell->>Shell: 投递 raster 线程建 Rasterizer (:296/:303)
    Shell->>Shell: 投递 IO 线程建 ShellIOManager (:359/:375)
    Shell->>Shell: CreateVSyncWaiter (:340)
    Shell->>Engine: 投递 UI 线程建 Animator(:415)+Engine(:419)
    Shell->>Shell: Shell::Setup (:433/:870) 汇合四个 future，is_set_up_=true (:923)
    Shell-->>Holder: 返回 shell（root isolate 尚未创建）

    Holder->>Shell: AndroidShellHolder::Launch (:287) ⇒ shell_->RunEngine (:790)
    Shell->>Engine: UI task runner 上调用 Engine::Run (engine.cc:215)
    Engine->>Engine: IsRootIsolateRunning 检查 (:232) / UpdateAssetManager (:230)
    Engine->>RC: LaunchRootIsolate (engine.cc:259 ⇒ runtime_controller.cc:548)
    RC->>Iso: CreateRunningRootIsolate (runtime_controller.cc:563 ⇒ dart_isolate.cc:90)
    Iso->>Iso: CreateRootIsolate (dart_isolate.cc:200) ⇒ Dart_CreateIsolateGroup (:267)
    Iso->>Iso: LoadLibraries (:669) ⇒ DartUI::InitForIsolate (dart_ui.cc:350) ⇒ Phase::LibrariesSetup (:695)
    Iso->>Iso: PrepareForRunningFromPrecompiledCode (:699) / PrepareForRunningFromKernel (:758) ⇒ Phase::Ready (:727)
    Iso->>DartUI: RunFromLibrary (:912) ⇒ InvokeMainEntrypoint (:885) ⇒ _runMain (dart_isolate.cc:903)
    DartUI->>DartUI: _runMain (hooks.dart:424) 调 startMainIsolateFunction 包住用户 main()
    Iso->>Iso: Phase::Running (:946)
    DartUI->>FW: 用户 main() ⇒ runApp (binding.dart:1946)
    FW->>FW: WidgetsFlutterBinding.ensureInitialized (:2212) ⇒ 7 层 initInstances
    FW->>FW: scheduleAttachRootWidget (:1703) + scheduleWarmUpFrame (scheduler/binding.dart:1040)
    FW->>Shell: PlatformDispatcher.scheduleFrame (platform_dispatcher.dart:899) ⇒ ScheduleFrame (platform_configuration.cc:710)
```

---

## 3. 分阶段正文

### 3.1 阶段一：so 加载与 JNI 方法注册（进程内第一段 C++ 代码）

**做什么**
`System.loadLibrary` 触发动态库的 `JNI_OnLoad`。引擎在这里做五项互不依赖的初始化：`fml::jni::InitJavaVM` 缓存 `JavaVM*`，然后依次 `FlutterMain::Register`、`PlatformViewAndroid::Register`、`VsyncWaiterAndroid::Register`、`AndroidImageGenerator::Register`，每一次失败都 `FML_CHECK` 直接崩。`FlutterMain::Register` 建的表只有两项：`nativeInit` → `Init`，以及 `nativePrefetchDefaultFontManager`。

**关键锚点**
- `JNI_OnLoad` @ [`engine/src/flutter/shell/platform/android/library_loader.cc:12`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L12)
- `FlutterMain::Register` @ [`engine/src/flutter/shell/platform/android/library_loader.cc:20`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L20)
- `PlatformViewAndroid::Register` @ [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1052`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1052)
- `FlutterMain::Register` @ [`engine/src/flutter/shell/platform/android/flutter_main.cc:243`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L243)（`RegisterNatives` 表本体）
- `nativeInit` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194)

**为什么这么设计**
`JNI_OnLoad` 是 JVM 保证只调用一次的钩子，把「Java 类 ↔ C++ 函数指针」的绑定集中在这里，后续所有 `nativeXxx` 调用就退化成一次函数指针跳转，不需要每次 `GetMethodID`。把 `FlutterMain::Register` 和 `PlatformViewAndroid::Register` 分成两个 TU，是因为前者只需要 `libflutter.so` 的 Settings 能力，后者要拉进整个 `PlatformView`（含 surface/GL 依赖），拆开后 unit test 可以只链前者。

**常见误解**
误解：「`nativeInit` 就是引擎启动/VM 启动」。实际上 `nativeInit` 只跑 `FlutterMain::Init`，做的事是**解析命令行、选渲染后端、写 `g_flutter_main` 单例、恢复 DartCallbackCache、按需记录 kernel 路径**——它连 `Shell` 都还没创建，更没起 VM。此时崩溃只会让进程挂，不会有任何 Dart 栈。

### 3.2 阶段二：Settings 落盘与 VM 参数准备

**做什么**
`FlutterLoader` 在后台线程做磁盘活（资源解压、`flutterJNI.loadLibrary`），回到主线程后 `ensureInitializationComplete` 组装 `shellArgs`（ICU 路径、manifest 里的 engine flags、`--resource-cache-max-bytes-threshold`、`--prefetched-default-font-manager`、`--leak-vm=true`），再调 `flutterJNI.init(...)`，后者进 `FlutterMain::Init`：`SettingsFromCommandLine(command_line, true)` 得到 `Settings`，按 API level 选 `AndroidRenderingAPI`，`settings.enable_platform_isolates = true`，debug 模式下把 `kPlatformStrongDill` 挂进 `settings.dart_library_sources_kernel`，最后 `g_flutter_main.reset(new FlutterMain(...))`。

注意 `SettingsFromCommandLine` 的第二个实参是 `require_merged_platform_ui_thread = true`：Android **不允许** `--disable-merged-platform-ui-thread`，一旦传了就 `FML_CHECK` 崩。这是 Android 侧的硬约束，不是默认值。

**关键锚点**
- `FlutterJNI.init` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:216`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L216)
- `FlutterJNI.nativeInit` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:228`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L228)
- `startInitialization` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:159`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L159)
- `flutterJNI.loadLibrary` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:206`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L206)
- `ensureInitializationComplete` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:304`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L304)
- `flutterJNI.init` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:604`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L604)
- `FlutterMain::Init` @ [`engine/src/flutter/shell/platform/android/flutter_main.cc:89`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L89)
- `SettingsFromCommandLine` @ [`engine/src/flutter/shell/platform/android/flutter_main.cc:105`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L105)
- `SettingsFromCommandLine` @ [`engine/src/flutter/shell/common/switches.cc:230`](../../../flutter/engine/src/flutter/shell/common/switches.cc#L230)
- `MergedPlatformUIThread` @ [`engine/src/flutter/common/settings.h:391`](../../../flutter/engine/src/flutter/common/settings.h#L391)

**为什么这么设计**
把「读 manifest / 读文件 / 解压 assets」放在后台 `initTask`、把「需要 Looper 的 JNI 初始化」钉在主线程（`ensureInitializationComplete` 里显式 `if (Looper.myLooper() != Looper.getMainLooper()) throw`），是为了在主线程尽量少做磁盘 IO，同时保证 JNI 注册发生在有 Looper 的线程上——后面 `DartServiceIsolate::AddServerStatusCallback` 需要往 platform task runner post 任务。

**常见误解**
误解：「`FlutterLoader` 是引擎的一部分」。`FlutterLoader` 是纯 Java 类，属于 Android embedding（`io.flutter.embedding.engine.loader`），它只负责「把 `libflutter.so` 装进来 + 拼命令行」。引擎的 C++ 侧对 `FlutterLoader` 一无所知。

### 3.3 阶段三：FlutterEngine 构造与 attachToNative → AndroidShellHolder

**做什么**
`FlutterEngine` 构造按顺序做：分配 `engineId`、取 `AssetManager`、`new DartExecutor(flutterJNI, assetManager, engineId)` 并 `onAttachedToJNI()`、建 15 个 platform channel、`flutterLoader.ensureInitializationComplete`（如果 `flutterJNI` 还没 attach）、设置 platform views/localization/settings channel、`attachToJni()`、建 `FlutterRenderer`、`FlutterEngineConnectionRegistry`、发 locale、按需注册插件。

`attachToJni()` 落到 `flutterJNI.attachToNative()` → `nativeAttach` → C++ 的 `AttachJNI`，后者 `new AndroidShellHolder(FlutterMain::Get().GetSettings(), jni_facade, rendering_api)` 并把它 `release()` 成一个 `jlong` 交回 Java（`nativeShellHolderId`）。

`AndroidShellHolder` 构造函数是**整条链的线程装配点**：算 `thread_label`、决定 `mask = kRaster | kIo`（merged 模式下再加 `kUi`）、建 `ThreadHost`、给 ui/raster/io 三线程分别设 `kDisplay` / `kRaster` / `kNormal` 优先级与名字（`<label>.ui` / `.raster` / `.io`）、`fml::MessageLoop::EnsureInitializedForCurrentThread()` 把**当前线程**当 platform 线程、组 `TaskRunners`、最后 `Shell::Create`。

**关键锚点**
- `FlutterEngine` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205)（其中一个公开构造重载，最终委托到 `:327` 的全参构造）
- `DartExecutor` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:354`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L354)
- `flutterLoader.startInitialization` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:388`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L388)
- `attachToJni` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:409`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L409)
- `attachToNative` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:433`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L433)
- `nativeAttach` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:449`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L449)
- `AttachJNI` @ [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:187`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L187)
- `AndroidShellHolder::AndroidShellHolder` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:82`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L82)
- `AndroidPlatformThreadConfigSetter` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:35`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L35)
- `TaskRunners` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:151`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L151)
- `Shell::Create` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:159`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L159)
- `TaskRunners` @ [`engine/src/flutter/common/task_runners.h:17`](../../../flutter/engine/src/flutter/common/task_runners.h#L17)
- `MakeThreadName` @ [`engine/src/flutter/shell/common/thread_host.cc:15`](../../../flutter/engine/src/flutter/shell/common/thread_host.cc#L15)

**为什么这么设计**
`Shell` 自己**不建线程**（[`shell.h:113`](../../../flutter/engine/src/flutter/shell/common/shell.h#L113) 类注释明说「shell does not create the threads its primary components run on… it is the embedder's responsibility」）。线程由 embedding 层通过 `ThreadHost` 建、以 `TaskRunners` 的形式注入。这样同一份 `Shell` 代码可以在 Android（三线程 + 主线程）、iOS（platform+UI 合并、raster/io 独立）、embedder API（宿主自定义 runner）上复用，甚至可以让四个 runner 全指向同一个 runner 把引擎变成单线程跑测试。

`AttachJNI` 返回 `jlong`（裸指针）而不是某种智能句柄，是为了让 Java 侧的生命周期可控：Java 拿 `nativeShellHolderId`，`destroy()` 时 `nativeDestroy` 把它 `delete` 掉。这是典型的「Java 持有 C++ 对象所有权」的 JNI 模式。

**常见误解**
误解一：「`new FlutterEngine()` 就是启动了 Flutter」。构造完只有 shell，**DST 还没跑**，`dartExecutor.executeDartEntrypoint` 还没调用。
误解二：「`attachToNative` 是新起一个线程」。`attachToNative` 跑在调用者线程上，并且 `ensureRunningOnMainThread()` 会硬性要求它是主线程；主线程就是之后的 platform 线程。

### 3.4 阶段四：Shell::Create —— VM 在这里起来，root isolate 还没

**做什么**
`Shell::Create` 的骨架是「先全局初始化 → 起 VM → 转交 `CreateWithSnapshot`」：

1. `PerformInitializationTasks(settings)`：日志级别、`tonic::SetLogHandler`、Skia 的 `SkGraphics::Init` + 注册 codec、ICU 初始化，全部包在 `std::call_once` 里（进程级一次）。
2. `InferVmInitDataFromSettings(settings)`：取 vm/isolate snapshot，然后 `DartVMRef::Create` —— **Dart VM 就在这一行启动**；若进程里已有 VM，`DartVMRef::Create` 会打印 warning 并复用旧 VM（[`dart_vm_lifecycle.cc:60`](../../../flutter/engine/src/flutter/runtime/dart_vm_lifecycle.cc#L60)）。
3. `CreateWithSnapshot(...)`：组一个 `fml::AutoResetWaitableEvent latch`，把 `CreateShellOnPlatformThread` 投递到 platform task runner 并 `latch.Wait()` —— 也就是说 `Shell::Create` 对调用者是**同步阻塞**的，但它内部的各子系统创建是**异步 + future 汇合**。

`CreateShellOnPlatformThread` 的顺序有强依赖：

| 顺序 | 动作 | 线程 | 为什么必须在这个位置 |
| --- | --- | --- | --- |
| 1 | `new Shell(...)` | platform | 只做纯内存构造（display manager、service protocol handler 表、raster 线程的 weak_factory_gpu_） |
| 2 | `on_create_platform_view(*shell)` | platform（同步） | platform view 必须在 platform 线程建，且后续要拿它的 `CreateVSyncWaiter` / `CreateResourceContext` |
| 3 | rasterizer（`on_create_rasterizer`） | raster（post） | rasterizer 只能在 raster 线程建；结果用 `std::promise` 送回 |
| 4 | impeller context + runtime stage backend | raster（post） | 注释明说 Vulkan 上可能 100+ ms，故意挪出启动关键路径 |
| 5 | `CreateVSyncWaiter()` | platform（同步） | 需要 3 已就绪的 platform view；结果马上要传给 7 的 Animator |
| 6 | `ShellIOManager` + resource context | IO（post） | IO manager 的 unref queue / resource context 必须先建，其它子系统依赖它 |
| 7 | `Animator` + `Engine`（`on_create_engine` = `CreateEngine`） | UI（post） | Animator「owned by the UI thread but gets its vsync pulses from the platform」 |
| 8 | `Shell::Setup(platform_view, engine, rasterizer, io_manager)` | platform | 四个 `future.get()` 在这里汇合；任一为空则返回 nullptr，Shell 创建失败 |

`Shell::Setup` 里还有两个容易被忽略的动作：`engine_->AddView(kFlutterImplicitViewId, ViewportMetrics{}, cb)`——此时 isolate 还没起来，`RuntimeController::AddView` 走的是「记到 `pending_add_view_callbacks_`，等 `FlushRuntimeStateToIsolate` 再补」的分支；以及 `is_set_up_ = true`。

**关键锚点**
- `Shell::Create` @ [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)
- `InferVmInitDataFromSettings` @ [`engine/src/flutter/shell/common/shell.cc:205`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L205)
- `DartVMRef::Create` @ [`engine/src/flutter/shell/common/shell.cc:211`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L211)
- `CreateWithSnapshot` @ [`engine/src/flutter/shell/common/shell.cc:444`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L444)
- `CreateShellOnPlatformThread` @ [`engine/src/flutter/shell/common/shell.cc:252`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L252)
- `Shell::Shell` @ [`engine/src/flutter/shell/common/shell.cc:509`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L509)
- `Rasterizer` @ [`engine/src/flutter/shell/common/shell.cc:303`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L303)（raster 线程上 `on_create_rasterizer`）
- `ShellIOManager` @ [`engine/src/flutter/shell/common/shell.cc:375`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L375)（IO 线程上建）
- `Animator` @ [`engine/src/flutter/shell/common/shell.cc:415`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L415)（UI 线程上建）
- `on_create_engine` @ [`engine/src/flutter/shell/common/shell.cc:419`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L419)
- `Shell::Setup` @ [`engine/src/flutter/shell/common/shell.cc:870`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L870)
- `AddView` @ [`engine/src/flutter/shell/common/shell.cc:909`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L909)
- `is_set_up_` @ [`engine/src/flutter/shell/common/shell.cc:923`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L923)
- `CreateEngine` @ [`engine/src/flutter/shell/common/shell.cc:60`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L60)
- `Shell::Delegate` 侧的 `Engine::Delegate` @ [`engine/src/flutter/shell/common/engine.h:135`](../../../flutter/engine/src/flutter/shell/common/engine.h#L135)；`Shell` 同时实现 `PlatformView::Delegate`/`Animator::Delegate`/`Engine::Delegate`/`Rasterizer::Delegate` @ [`engine/src/flutter/shell/common/shell.h:113`](../../../flutter/engine/src/flutter/shell/common/shell.h#L113)
- `RuntimeDelegate` @ [`engine/src/flutter/runtime/runtime_delegate.h:23`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L23)

**为什么这么设计**
`Shell` 用「多重委托」而不是互相持有指针：`Engine` 只知道 `Engine::Delegate`（一堆 `OnEngineXxx` 纯虚），`Animator` 只知道 `Animator::Delegate`，真正的 `Shell` 是唯一同时看见四个子系统的类。这样每个子组件都能在单线程上无锁工作，跨线程通信一律通过 `task_runners_` 显式 post。

`CreateShellOnPlatformThread` 必须整段跑在 platform 线程，是因为 `Shell` 的构造/Destruction 与 embedder 的线程绑定：[`shell.h:113`](../../../flutter/engine/src/flutter/shell/common/shell.h#L113) 注释「The shell must be created and destroyed on the same thread」「must be destroyed on the platform task runner」。

**常见误解**
误解一：「`Shell::Create` 之后就能收到 `main()` 的日志」。不能——root isolate 还没创建。
误解二：「四个 task runner 一定对应四个线程」。merged 模式下 `ui_runner = platform_runner`（同一线程两个队列），iOS 干脆 platform/UI 恒等，embedder 还可以让四个 runner 全等。
误解三：「`Shell::Setup` 里的 `AddView` 会立刻给 Dart 加 view」。isolate 未起时它只是登记 `pending_add_view_callbacks_`。

### 3.5 阶段五：Engine::Run 与 root isolate 的诞生

**做什么**
`AndroidShellHolder::Launch` 用 `BuildRunConfiguration` 选出 AOT 还是 JIT 的 `IsolateConfiguration`（`DartVM::IsRunningPrecompiledCode()` 为真 → `CreateForAppSnapshot`，否则读 `application_kernel_asset` → `CreateForKernel`），加 asset resolver、entrypoint/library/args、engine id，然后 `shell_->RunEngine(std::move(config))`。

`Shell::RunEngine` 把调用**投递到 UI task runner**，在闭包里 `weak_engine->Run(std::move(run_configuration))`，并通过 `result_callback` 把 `Engine::RunStatus` **再投回 platform 线程**（`platform_runner->PostTask`）——embedder 的回调永远在 platform 线程。

`Engine::Run` 的顺序：校验 `RunConfiguration` → 记 `last_entry_point_`/`last_engine_id_` → `UpdateAssetManager` → `if (IsRootIsolateRunning()) return FailureAlreadyRunning` → 准备 `root_isolate_create_callback` → （`kMergeAfterLaunch` 时先投一个「延后把 root isolate owner 设成当前线程」的任务）→ `runtime_controller_->LaunchRootIsolate(...)`。

`LaunchRootIsolate` 里：`DartIsolate::CreateRunningRootIsolate` → `CreateRootIsolate`（`Dart_CreateIsolateGroup`）→ 检查 `Phase::LibrariesSetup` → `isolate_configuration->PrepareIsolate` → 检查 `Phase::Ready` → `Dart_SetCurrentThreadOwnsIsolate`（`kMergeAfterLaunch` 时跳过）→ 两个 create callback → `RunFromLibrary`。之后 `LaunchRootIsolate` 再把 `root_isolate_`（weak）、`SetReturnCodeCallback`、`platform_configuration->DidCreateIsolate()`、`FlushRuntimeStateToIsolate()`（补发之前排队的 view / locale / semantics / lifecycle）、`SetEngineId`、`client_.OnRootIsolateCreated()` 做完。

`Engine::Run` 回到自己身上后：若 isolate 有 service id，构造一条 `flutter/isolate` 的 `PlatformMessage` 发给框架；`kMergeAfterLaunch` 时把 UI task queue `Merge` 进 platform queue。

**关键锚点**
- `AndroidShellHolder::Launch` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:287`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L287)
- `BuildRunConfiguration` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:326`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L326)
- `CreateForAppSnapshot` @ [`engine/src/flutter/runtime/isolate_configuration.cc:269`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L269)
- `CreateForKernel` @ [`engine/src/flutter/runtime/isolate_configuration.cc:273`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L273)
- `Shell::RunEngine` @ [`engine/src/flutter/shell/common/shell.cc:790`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L790)
- `Engine::Run` @ [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)
- `IsRootIsolateRunning` @ [`engine/src/flutter/shell/common/engine.cc:232`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L232)
- `UpdateAssetManager` @ [`engine/src/flutter/shell/common/engine.cc:230`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L230)
- `LaunchRootIsolate` @ [`engine/src/flutter/shell/common/engine.cc:259`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L259)
- `LaunchRootIsolate` @ [`engine/src/flutter/runtime/runtime_controller.cc:548`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L548)
- `CreateRunningRootIsolate` @ [`engine/src/flutter/runtime/runtime_controller.cc:563`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L563)
- `FlushRuntimeStateToIsolate` @ [`engine/src/flutter/runtime/runtime_controller.cc:126`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L126)
- `AddView` @ [`engine/src/flutter/runtime/runtime_controller.cc:163`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L163)
- `Merge` @ [`engine/src/flutter/shell/common/engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283)
- `Engine::Run` 声明 @ [`engine/src/flutter/shell/common/engine.h:481`](../../../flutter/engine/src/flutter/shell/common/engine.h#L481)

**为什么这么设计**
`Engine::Run` 只做「启动一个已存在的 engine」，`RunStatus`（`Success` / `FailureAlreadyRunning` / `Failure`）把「重复 run」显式建模成返回值而不是异常，因为 embedder（尤其 Android 的 `FlutterActivity` 重建路径）经常 fire-and-forget 地要求 run，重复请求不该炸。

`RunFromLibrary` 之前必须完成 `PrepareIsolate` 且 phase 必须是 `Ready`：AOT 走 `PrepareForRunningFromPrecompiledCode`，JIT 走 `PrepareForRunningFromKernel`（先 `LoadKernel` 再 mark runnable）。这条 phase 机保证「快照/内核是否加载成功」与「Dart 代码是否开始跑」是两件可分别观测的事。

**常见误解**
误解一：「`Engine::Run` 里会启动 VM」。VM 早在 `Shell::Create` 里就起好了；`Engine::Run` 只创建 root isolate。证据：`Engine::Run` 内部没有任何 `Dart_Initialize*`，只有 `LaunchRootIsolate`（[`engine.cc:259`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L259)）；`DartVMInitializer::Initialize` 只出现在 [`dart_vm.cc:449`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L449)。
误解二：「`Shell::Create` 和 `Engine::Run` 谁先谁后取决于平台」。两者在所有平台都是固定先后：`Shell::Create` 同步返回、`RunEngine` 之后才可能被调用（Android 在 `Launch`，iOS 在 `runWithEntrypoint` 之后的 `RunEngine`，embedder 在 `FlutterEngineRunInitialized` 的第 3 步 `RunRootIsolate`）。
误解三：「`RunConfiguration` 只是个壳」。它承载了 AOT/JIT 判定、asset resolver、entrypoint 与 args、`engine_id`，`BuildRunConfiguration` 里 `IsRunningPrecompiledCode()` 分支决定了后面 isolate 能否 `LoadKernel`。

### 3.6 阶段六：DartIsolate 的 phase 机与 `_runMain`

**做什么**
`CreateRootIsolate` 里分两条创建路径：`spawning_isolate` 非空 → `Dart_CreateIsolateInGroup`（同 group 复用已加载 kernel）；否则建 `DartIsolateGroupData`（携带 settings、isolate snapshot、advisory URI/entrypoint、create/shutdown callback）→ `Dart_CreateIsolateGroup`。VM 回调 `DartIsolateInitializeCallback` 再把这个 isolate 包成 embedder 侧的 `DartIsolate`（这里 `is_root_isolate=false`，因为 root 是 `CreateRootIsolate` 显式 `new DartIsolate(..., is_root_isolate=true, ...)`，VM 回调路径只处理子 isolate）。

phase 迁移链：
`Uninitialized` →（`DartIsolate::Initialize`）→ `Initialized` →（`LoadLibraries`：`DartIO::InitForIsolate`、`DartUI::InitForIsolate`、`DartRuntimeHooks::Install`、注册 `ui` class provider）→ `LibrariesSetup` →（`PrepareForRunningFromPrecompiledCode` 或 `PrepareForRunningFromKernel`）→ `Ready` →（`RunFromLibrary`）→ `Running`。

`RunFromLibrary` 的实际动作：`Dart_LookupLibrary(library_name)`（为空则 `Dart_RootLibrary()`）→ 解析 entrypoint 名（为空则 `"main"`）→ `FindAndInvokeDartPluginRegistrant()`（找不到则退回 `InvokeDartPluginRegistrantIfAvailable`）→ `Dart_GetField(library, "main")` → `InvokeMainEntrypoint`。

`InvokeMainEntrypoint` 是三段跳：取 `dart:isolate` 的 `_getStartMainIsolateFunction`（一个 trampoline 工厂）→ 取 `dart:ui` 的 `_runMain` → `DartInvokeField(dart:ui, "_runMain", {startMainIsolateFunction, user_entrypoint_function, args})`。Dart 侧 `_runMain` 只有 6 行：把 `userMainFunction`（可能接受 `List<String>` 也可能不接受）包进一个闭包交给 `startMainIsolateFunction`，后者负责在正确的 zone（带 native exception callback）里跑它。

**关键锚点**
- `CreateRunningRootIsolate` @ [`engine/src/flutter/runtime/dart_isolate.cc:90`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L90)
- `CreateRootIsolate` @ [`engine/src/flutter/runtime/dart_isolate.cc:200`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L200)
- `Dart_CreateIsolateGroup` @ [`engine/src/flutter/runtime/dart_isolate.cc:267`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L267)
- `DartIsolate::LoadLibraries` @ [`engine/src/flutter/runtime/dart_isolate.cc:669`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L669)
- `DartUI::InitForIsolate` @ [`engine/src/flutter/runtime/dart_isolate.cc:682`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L682)
- `DartRuntimeHooks::Install` @ [`engine/src/flutter/runtime/dart_isolate.cc:686`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L686)
- `Phase::LibrariesSetup` @ [`engine/src/flutter/runtime/dart_isolate.cc:695`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L695)
- `PrepareForRunningFromPrecompiledCode` @ [`engine/src/flutter/runtime/dart_isolate.cc:699`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L699)
- `PrepareForRunningFromKernel` @ [`engine/src/flutter/runtime/dart_isolate.cc:758`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L758)
- `Phase::Ready` @ [`engine/src/flutter/runtime/dart_isolate.cc:727`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L727)
- `InvokeMainEntrypoint` @ [`engine/src/flutter/runtime/dart_isolate.cc:885`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L885)
- `_runMain` @ [`engine/src/flutter/runtime/dart_isolate.cc:903`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L903)（`Dart_LookupLibrary("dart:ui")` + 符号名）
- `DartIsolate::RunFromLibrary` @ [`engine/src/flutter/runtime/dart_isolate.cc:912`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L912)
- `Phase::Running` @ [`engine/src/flutter/runtime/dart_isolate.cc:946`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L946)
- `_runMain` @ [`engine/src/flutter/lib/ui/hooks.dart:424`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L424)（Dart 实现）
- `GetMessageHandlingTaskRunner` @ [`engine/src/flutter/runtime/dart_isolate.cc:551`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L551)（root isolate 的消息处理 runner 绑定）

**为什么这么设计**
用 `dart:isolate` 的 `_getStartMainIsolateFunction` 而不是直接 `Dart_Invoke(main)`：用户 `main()` 需要在**带 `onError` 处理的 zone** 里跑，否则未捕获异常无法通过 `PlatformDispatcher.onError` 报告；把「建 zone / 装错误钩子」这段 Dart 逻辑留在 Dart 侧（`_runMain`），C++ 只负责传三个句柄，避免在 C++ 里手搓 zone 语义。

不直接用 `Dart_Invoke` 还有一个好处：`main` 的签名有两种（`void main()` / `void main(List<String> args)`），类型判断放在 Dart 里一行 `is _ListStringArgFunction` 就解决，C++ 侧完全不必知道。

**常见误解**
误解一：「`_runMain` 是方法通道」。它是 `Dart_GetField` + `DartInvokeField` 的**直接函数调用**，不经过任何 channel，也没有 JSON 编解码。
误解二：「AOT 和 JIT 的入口不同」。入口是同一个 `dart:ui::_runMain`，差别只在 phase 迁移用 `PrepareForRunningFromPrecompiledCode` 还是 `PrepareForRunningFromKernel`（后者要先 `LoadKernel`）。AOT 分支下 `Dart_LoadLibraryFromKernel` 根本不会被调用。
误解三：「root isolate 与 UI isolate 是两个对象」。代码里只有一个布尔 `is_root_isolate`（`UIDartState`），没有独立的「UI isolate」类型；root isolate 就是跑 `dart:ui` 的那个。

### 3.7 阶段七：dart:ui 的原生绑定注册（FFI Native，不是 dart_api_dl）

**做什么**
`DartUI::InitForIsolate(settings)` 在每个需要 `dart:ui` 的 isolate 的 `LoadLibraries` 阶段被调用，做四件事：

1. `std::call_once` → `InitDispatcherMap()`：把 `FFI_FUNCTION_LIST`（静态函数）和 `FFI_METHOD_LIST`（实例方法）两张宏表里每一个 `Symbol` 都 `tonic::FfiDispatcher<...>::Call` 包成 `void*`，塞进 `g_function_dispatchers`（`unordered_map<string_view, void*>`）。表里含 `PlatformConfigurationNativeApi::ScheduleFrame`、`::EndWarmUpFrame`、`::Render`、`::SendPlatformMessage`、`ParagraphBuilder::build`、`Canvas::drawRect` 等数百项。
2. `Dart_LookupLibrary("dart:ui")`。
3. `Dart_SetFfiNativeResolver(dart_ui, ResolveFfiNativeFunction)`：给这个 library 装一个「按名字查函数指针」的解析器，`ResolveFfiNativeFunction` 就是查 `g_function_dispatchers`。
4. `Dart_SetField` 写三个顶层字段：`_impellerEnabled`（true 才写）、`_platformIsolatesEnabled`（true 才写）、`_implicitViewId = kFlutterImplicitViewId`。

Dart 侧对应的是 `@Native<...>(symbol: 'PlatformConfigurationNativeApi::ScheduleFrame') external static void _scheduleFrame();` —— **`symbol` 字符串必须与 C++ 侧宏表里的字符串完全一致**，否则 `ResolveFfiNativeFunction` 返回 nullptr、调用时抛异常。`FFI_FUNCTION_LIST` 的注释明确说这个表的作用之一就是让名字/参数个数不匹配变成**编译期错误**（`FfiDispatcher` 模板实例化失败）。

**关键锚点**
- `DartUI::InitForIsolate` @ [`engine/src/flutter/lib/ui/dart_ui.cc:350`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L350)
- `Dart_SetFfiNativeResolver` @ [`engine/src/flutter/lib/ui/dart_ui.cc:360`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L360)
- `ResolveFfiNativeFunction` @ [`engine/src/flutter/lib/ui/dart_ui.cc:338`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L338)
- `InitDispatcherMap` @ [`engine/src/flutter/lib/ui/dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343)
- `PlatformConfigurationNativeApi::ScheduleFrame` @ [`engine/src/flutter/lib/ui/dart_ui.cc:101`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L101)（宏表条目）
- `PlatformConfigurationNativeApi::ScheduleFrame` @ [`engine/src/flutter/lib/ui/window/platform_configuration.h:661`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L661)（C++ 声明）
- `PlatformConfigurationNativeApi::ScheduleFrame` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:710`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L710)（C++ 实现）
- `_scheduleFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:902`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L902)（Dart `@Native` 声明）
- `ParagraphBuilder::build` @ [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549)
- `build` @ [`engine/src/flutter/lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823)（Dart 侧 `ParagraphBuilder.build`）

**为什么这么设计**
这套机制是 `dart:ui` 从「老式 `Dart_SetNativeResolver` + `tonic::DartLibraryNatives` 注册表」迁移到「FFI `@Native` + resolver」的结果（`git log -S "Dart_SetFfiNativeResolver"` 命中 `a41257c563d` Reland "dart:ui conversion from native to FfiNative"）。收益：调用点从「按索引查表 + 手写参数解析」变成「编译期绑定 + 编译器生成 trampoline」，Dart 侧能拿到真正的函数签名，参数个数错了在 C++ 编译期/实例化期就报错。

**常见误解**
误解一：「dart:ui 用 `Dart_InitializeApiDL` 注册」。**不成立**。`Dart_InitializeApiDL` 在本树只出现在 [`shell/platform/fuchsia/dart_pkg/zircon_ffi/dart_dl.cc:10`](../../../flutter/engine/src/flutter/shell/platform/fuchsia/dart_pkg/zircon_ffi/dart_dl.cc#L10)，那是 Fuchsia 上给 `zircon` FFI 用的 `dart_api_dl.h` 动态查表，与 `dart:ui` 无关。dart:ui 走的是 `Dart_SetFfiNativeResolver`。
误解二：「`@Native` 是 `external` 的语法糖」。`external` 只是声明；`@Native` 的 `symbol` 才是运行期查表的 key，两者缺一不可。
误解三：「`_implicitViewId` 是个普通常量」。它是引擎在 `InitForIsolate` 里**从 C++ 写进 Dart 的**顶层变量，多 view 场景下由 `kFlutterImplicitViewId` 决定，Dart 侧不能自己改。

### 3.8 阶段八：框架接管 —— `ensureInitialized` 与 `runApp` 的时序

**做什么**
`runApp(app)` 只有两行：`WidgetsFlutterBinding.ensureInitialized()`，然后 `_runWidget(binding.wrapWithDefaultView(app), binding, 'runApp')`。

`ensureInitialized` 是「没有就 new 一个」：`if (WidgetsBinding._instance == null) WidgetsFlutterBinding();`。`WidgetsFlutterBinding` 的声明是 `extends BindingBase with GestureBinding, SchedulerBinding, ServicesBinding, PaintingBinding, SemanticsBinding, RendererBinding, WidgetsBinding`。Dart 的 mixin 线性化使得 `super.initInstances()` 的调用顺序是**声明顺序的逆序**：

| 步 | `initInstances` 里的实际动作 | 锚点 |
| --- | --- | --- |
| 0 | `BindingBase()` 构造：`initInstances()` → `initServiceExtensions()`（最外层 finally） | [foundation/binding.dart:156](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L156) |
| 1 | `BindingBase.initInstances`：校验单例、`_debugBindingZone = Zone.current`、`_initListenable` | [foundation/binding.dart:310](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L310) |
| 2 | `GestureBinding`：挂 `platformDispatcher.onPointerDataPacket` / `onHitTest` | [gestures/binding.dart:278](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278) |
| 3 | `SchedulerBinding`：`_instance = this`；非 release 注册 timings 回调 | [scheduler/binding.dart:254](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L254) |
| 4 | `ServicesBinding`：`createBinaryMessenger`、`createRestorationManager`、`_initKeyboard`、`initLicenses`、4 个 SystemChannels handler、`TextInput.ensureInitialized`、读初始 lifecycle、`initializationComplete()` | [services/binding.dart:48](../../../flutter/packages/flutter/lib/src/services/binding.dart#L48) |
| 5 | `PaintingBinding`：`createImageCache`、`shaderWarmUp?.execute()` | [painting/binding.dart:26](../../../flutter/packages/flutter/lib/src/painting/binding.dart#L26) |
| 6 | `SemanticsBinding`：读 `accessibilityFeatures`、挂 3 个 semantics 回调 | [semantics/binding.dart:25](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L25) |
| 7 | `RendererBinding`：`createRootPipelineOwner`、挂 metrics/textScale/brightness/24h 回调、`addPersistentFrameCallback`、`initMouseTracker`、`rootPipelineOwner.attach(_manifold)` | [rendering/binding.dart:53](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53) |
| 8 | `WidgetsBinding`：`_buildOwner = BuildOwner()`、`buildOwner.onBuildScheduled = _handleBuildScheduled`、locale 回调、navigation/backGesture/statusBar channel handler、`platformMenuDelegate`、`createWindowingOwner()` | [widgets/binding.dart:477](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L477) |
| 9 | `BindingBase.initServiceExtensions`（各 binding 覆写，注册 VM service extension） | [foundation/binding.dart:173](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L173) |

注意第 4 步（ServicesBinding）必须在第 8 步（WidgetsBinding）之前，因为 `BuildOwner` 的构造依赖 `defaultBinaryMessenger` 已就绪——源码注释显式写了这一点。

`_runWidget` 只有两句：`scheduleAttachRootWidget(app)` 和 `scheduleWarmUpFrame()`。

- `scheduleAttachRootWidget` 用 `Timer.run` 把 `attachRootWidget` 推迟一个 microtask/事件循环，`attachRootWidget` → `attachToBuildOwner(RootWidget(...))`，后者建 `_rootElement` 并在首帧（`rootElement == null`）时 `SchedulerBinding.instance.ensureVisualUpdate()`。
- `scheduleWarmUpFrame` 走 `PlatformDispatcher.instance.scheduleWarmUpFrame(beginFrame:..., drawFrame:...)`，Dart 侧实现是**两个 `Timer.run`**：第一个 timer 里 `handleBeginFrame(null)`，第二个 timer 里 `handleDrawFrame()` 然后 `_endWarmUpFrame()`（`@Native EndWarmUpFrame`）。注释说明用 timer 是为了「让 microtask 在两者之间充分 flush」。

**关键锚点**
- `runApp` @ [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)
- `WidgetsFlutterBinding.ensureInitialized` @ [`packages/flutter/lib/src/widgets/binding.dart:2212`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2212)
- `WidgetsFlutterBinding` @ [`packages/flutter/lib/src/widgets/binding.dart:2191`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2191)
- `WidgetsBinding.initInstances` @ [`packages/flutter/lib/src/widgets/binding.dart:477`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L477)
- `BuildOwner` @ [`packages/flutter/lib/src/widgets/binding.dart:489`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L489)
- `wrapWithDefaultView` @ [`packages/flutter/lib/src/widgets/binding.dart:1674`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1674)
- `_runWidget` @ [`packages/flutter/lib/src/widgets/binding.dart:2011`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2011)
- `scheduleAttachRootWidget` @ [`packages/flutter/lib/src/widgets/binding.dart:1703`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1703)
- `attachRootWidget` @ [`packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718)
- `attachToBuildOwner` @ [`packages/flutter/lib/src/widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731)
- `ensureVisualUpdate` @ [`packages/flutter/lib/src/widgets/binding.dart:1736`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1736)
- `drawFrame` @ [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582)
- `BindingBase` @ [`packages/flutter/lib/src/foundation/binding.dart:149`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L149)
- `BindingBase` 构造 @ [`packages/flutter/lib/src/foundation/binding.dart:156`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L156)
- `initServiceExtensions` @ [`packages/flutter/lib/src/foundation/binding.dart:173`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L173)
- `initInstances` @ [`packages/flutter/lib/src/foundation/binding.dart:310`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L310)
- `ServicesBinding.initInstances` @ [`packages/flutter/lib/src/services/binding.dart:48`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L48)
- `PaintingBinding.initInstances` @ [`packages/flutter/lib/src/painting/binding.dart:26`](../../../flutter/packages/flutter/lib/src/painting/binding.dart#L26)
- `SemanticsBinding.initInstances` @ [`packages/flutter/lib/src/semantics/binding.dart:25`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L25)
- `RendererBinding.initInstances` @ [`packages/flutter/lib/src/rendering/binding.dart:53`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53)
- `addPersistentFrameCallback` @ [`packages/flutter/lib/src/rendering/binding.dart:62`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L62)
- `GestureBinding.initInstances` @ [`packages/flutter/lib/src/gestures/binding.dart:278`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278)
- `scheduleWarmUpFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040)
- `scheduleFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949)
- `platformDispatcher.scheduleFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:960`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L960)
- `handleBeginFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)
- `handleDrawFrame` @ [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341)
- `scheduleWarmUpFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926)
- `_beginFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434)
- `_drawFrame` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:452`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L452)

**为什么这么设计**
`BindingBase` 把 `initInstances` 和 `initServiceExtensions` 做成两段，是因为 service extension 注册需要先有 `binaryMessenger` 与 `SchedulerBinding`（要用 `addPostFrameCallback` 之类），所以放在所有 `initInstances` 完成后统一跑。

`scheduleAttachRootWidget` 用 `Timer.run` 而不是同步 `attachRootWidget`，是为了让 `runApp` 返回时 `rootElement` 可能还不存在、从而把「挂树」和「首帧」解耦：调用方（用户 `main`）可以继续做同步初始化而不触发 build；真正的 attach 发生在下一个事件循环 tick。

**常见误解**
误解一：「`runApp` 会立刻 build」。不会。`runApp` 同步返回时只完成了 binding 初始化 + 两个 schedule；`attachRootWidget` 在 `Timer.run` 里，`drawFrame` 在 warm-up frame 的第二个 timer 里。
误解二：「`ensureInitialized` 会重复初始化」。`ensureInitialized` 只在 `_instance == null` 时 new；重复 new 会在 `BindingBase` 的 assert 里炸（`'Binding is already initialized to ...'`）。
误解三：「warm-up frame 就是第一帧真正上屏」。`PlatformDispatcher.scheduleWarmUpFrame` 的文档明确说 warm-up frame「might or might not be actually rendered onto the screen」。

### 3.9 线程模型专题

**做什么**
这一节回答两个具体的线程问题，而不是罗列概念：① 一个 Dart `Future` / `Timer` / `scheduleMicrotask` 的 continuation 最终在哪个线程执行；② raster 线程如何在不共享可变树的前提下拿到 UI 线程刚构建完的 layer tree。前者靠「root isolate 的消息处理 task runner 绑定 + 线程私有 microtask 队列 + task observer 排空」三者组合，后者靠 `FramePipeline`（`Pipeline<FrameItem>`）的单生产者单消费者交接。

**四个 task runner 与它们的线程**

| runner | Android 默认线程 | 名字 | 优先级 | 承载什么 |
| --- | --- | --- | --- | --- |
| platform | **Android 主线程**（`fml::MessageLoop::EnsureInitializedForCurrentThread()` 绑当前线程） | `<label>.platform` | 继承主线程 | JNI 调用、`PlatformView`、`Shell::Setup`、`Shell` 生命周期、service protocol 的 platform 部分 |
| UI | merged 模式下**也是 Android 主线程**（`ui_runner = platform_runner`） | `<label>.ui`（runner 名，线程名仍是主线程） | `kDisplay`（`setpriority -1` + 绑非小核） | Dart 代码、`Engine`、`Animator`、`RuntimeController`、root isolate 的消息与 microtask |
| raster | 独立线程 `ThreadHost` 建 | `<label>.raster` | `kRaster`（`-5`，失败退 `-2`） | `Rasterizer`、`Surface`、GPU 提交、`FramePipeline` 消费端 |
| IO | 独立线程 | `<label>.io` | `kNormal` | `ShellIOManager`、resource context、图片解码、Skia unref queue |

关键点：**「四个 runner」不等于「四个线程」**。`Settings::merged_platform_ui_thread` 默认 `kEnabled`，Android 上 `AndroidShellHolder` 据此把 `kUi` 从 `ThreadHost` 的 mask 里去掉并把 `ui_runner` 指向 platform runner。iOS 更彻底：`FlutterShell.mm` 的注释直接写「The platform and UI threads are always merged on iOS」，`TaskRunners` 的 ui 参数就是 `platform_runner`。

**一个 Dart future 在哪个线程跑**

Dart 代码永远只在 UI isolate 的消息处理 runner 上跑。链路：

1. isolate 初始化时 `DartIsolate::Initialize` 调 `SetMessageHandlingTaskRunner(GetTaskRunners().GetUITaskRunner(), post_directly_to_runner)`（[`dart_isolate.cc:551`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L551) 是取值处，绑定发生在 `Initialize` 里）。
2. `scheduleMicrotask` / `Timer` 产生的回调，经 `DartRuntimeHooks::ScheduleMicrotask`（[`dart_runtime_hooks.cc:161`](../../../flutter/engine/src/flutter/lib/ui/dart_runtime_hooks.cc#L161)）→ `UIDartState::ScheduleMicrotask`（[`ui_dart_state.cc:153`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L153)）→ `tonic::DartMicrotaskQueue::ScheduleMicrotask`（`dart_microtask_queue.cc:66`）进**按线程私有**的队列（`thread_local`，iOS 用 `pthread_getspecific`）。
3. 排空时机有两类：① `UIDartState` 往 UI task runner 注册了 task observer（[`ui_dart_state.cc:181`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L181)），每个 UI 任务结束时 `FlushMicrotasksNow()`；② 帧内显式 `PlatformConfiguration::BeginFrame` 在 `_beginFrame` 与 `_drawFrame` 之间调一次 `FlushMicrotasksNow()`（[`platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489)）。

所以：**future 的 continuation 不落在「后台池」，也不落在 raster 线程，一定落在 UI 线程（Android merged 模式下就是主线程）**，与 frame 构建共享同一个事件循环。真正的并行只发生在：raster 线程（GPU 提交）、IO 线程（文件/解码）、以及 Dart VM 自己的 `ConcurrentMessageLoop` worker 池（`DartVM::DartVM` 里按 CPU 数的 1/2、clamp 到 [2,4] 建，用于 Skia 并发执行与 isolate 后台任务）。

**raster 线程怎么拿到 UI 线程的 layer tree**

不是共享内存、不是锁保护的树，而是**单生产者/单消费者管线**：

1. `Animator` 持有 `layer_tree_pipeline_`，类型是 `FramePipeline = Pipeline<FrameItem>`（[`rasterizer.h:99`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L99)），构造深度 2（若 platform runner == raster runner 则降为 1，[`animator.cc:32/37`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L32)）。
2. UI 线程 `Animator::BeginFrame` 里 `producer_continuation_ = layer_tree_pipeline_->Produce()`（[`animator.cc:119`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L119)）先「占位」；如果管线满就 `RequestFrame()` 下帧再来。
3. 帧构建期间 Dart 侧 `_drawFrame` → `RendererBinding.drawFrame` → `RenderView.compositeFrame` 建 `Scene` → `_view.render(scene, ...)` → C++ `PlatformConfigurationNativeApi::Render` → `RuntimeController::Render` → `client_.Render` → `Shell`/`Engine::Render`（[`engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522)）→ `animator_->Render(...)`（[`animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214)）把 `LayerTree` 收进 `layer_trees_tasks_`。
4. UI 线程 `Animator::EndFrame`（[`animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141)）里 `producer_continuation_.Complete(std::make_unique<FrameItem>(...))`（[`animator.cc:165`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L165)）把整批 layer tree 原子入队（`Pipeline::ProducerCommit` 加锁 push_back + `available_.Signal()`）；只有 `result.is_first_item` 时才 `delegate_.OnAnimatorDraw(layer_tree_pipeline_)`（[`animator.cc:175`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L175)）——避免重复唤醒 consumer。
5. `Shell::OnAnimatorDraw`（[`shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)）在 **UI 线程**里 `task_runners_.GetRasterTaskRunner()->PostTask(...)`，闭包里拿 `rasterizer_->GetWeakPtr()` 和 `std::weak_ptr<FramePipeline>`，raster 线程上 `rasterizer->Draw(pipeline)`。
6. raster 线程 `Rasterizer::Draw`（[`rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)）→ `pipeline->Consume(consumer)`（[`pipeline.h:183`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L183)）→ `DoDraw(frame_timings_recorder, layer_tree_tasks)`。`Consume` 里 `available_.TryWait()` + 锁内 `queue_.pop_front()`，然后 `empty_.Signal()` 归还一个深度槽。还有 `MoreAvailable` 时**再 post 一个 Draw 给自己**，用「yield 事件循环」而不是 `while` 循环消费，避免饿死 raster 线程上的其它任务。

线程安全边界就在 `Pipeline` 的 `empty_/available_` 两个 semaphore 加一个 `queue_mutex_`：UI 线程只碰 producer 侧，raster 线程只碰 consumer 侧，没有共享可变树。

**关键锚点**
- `TaskRunners` @ [`engine/src/flutter/common/task_runners.h:17`](../../../flutter/engine/src/flutter/common/task_runners.h#L17)
- `GetUITaskRunner` @ [`engine/src/flutter/common/task_runners.h:31`](../../../flutter/engine/src/flutter/common/task_runners.h#L31)
- `TaskRunners` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:151`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L151)
- `AndroidPlatformThreadConfigSetter` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:35`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L35)
- `MakeThreadName` @ [`engine/src/flutter/shell/common/thread_host.cc:15`](../../../flutter/engine/src/flutter/shell/common/thread_host.cc#L15)
- `MergedPlatformUIThread` @ [`engine/src/flutter/common/settings.h:391`](../../../flutter/engine/src/flutter/common/settings.h#L391)
- `Merge` @ [`engine/src/flutter/shell/common/engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283)（UI queue 并入 platform queue）
- `SetMessageHandlingTaskRunner` 取值处 `GetMessageHandlingTaskRunner` @ [`engine/src/flutter/runtime/dart_isolate.cc:551`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L551)
- `DartRuntimeHooks::ScheduleMicrotask` @ [`engine/src/flutter/lib/ui/dart_runtime_hooks.cc:161`](../../../flutter/engine/src/flutter/lib/ui/dart_runtime_hooks.cc#L161)
- `UIDartState::ScheduleMicrotask` @ [`engine/src/flutter/lib/ui/ui_dart_state.cc:153`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L153)
- `DartMicrotaskQueue::ScheduleMicrotask` @ [`engine/src/flutter/third_party/tonic/dart_microtask_queue.cc:66`](../../../flutter/engine/src/flutter/third_party/tonic/dart_microtask_queue.cc#L66)
- `DartMicrotaskQueue::RunMicrotasks` @ [`engine/src/flutter/third_party/tonic/dart_microtask_queue.cc:70`](../../../flutter/engine/src/flutter/third_party/tonic/dart_microtask_queue.cc#L70)
- `FlushMicrotasksNow` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489)
- `Animator::BeginFrame` @ [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81)（`Produce` 在 `:119`）
- `Animator::EndFrame` @ [`engine/src/flutter/shell/common/animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141)（`Complete` 在 `:165`）
- `Pipeline` @ [`engine/src/flutter/shell/common/pipeline.h:131`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L131)
- `Pipeline::Consume` @ [`engine/src/flutter/shell/common/pipeline.h:183`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L183)
- `FramePipeline` @ [`engine/src/flutter/shell/common/rasterizer.h:99`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L99)
- `Rasterizer::Draw` @ [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275)
- `OnAnimatorDraw` @ [`engine/src/flutter/shell/common/shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532)

**为什么这么设计**
管线深度 2 让「UI 线程构建第 N+1 帧」与「raster 线程提交第 N 帧」重叠，这是 Flutter 能稳定 60/120fps 的结构性原因。深度上限则提供背压：UI 线程太快时 `Produce()` 失败，`BeginFrame` 直接 `RequestFrame()` 跳过本帧，而不是无限堆积 layer tree 吃内存。microtask 用线程私有队列而不是全局队列，是因为一个进程可以有多个 shell、多个 root isolate，共享队列会让 A isolate 的 microtask 在 B isolate 的线程上跑。

**常见误解**
误解一：「`PlatformView` 在 UI 线程跑」。它明确在 platform 线程（所有 `OnPlatformViewXxx` 都有 `FML_DCHECK(task_runners_.GetPlatformTaskRunner()->RunsTasksOnCurrentThread())`）。UI 线程要碰 platform view 只能 post。
误解二：「layer tree 是 `std::shared_ptr` 共享给 raster 线程的」。是 `std::unique_ptr<FrameItem>` **移交**所有权，交替通过管线。
误解三：「merged 模式下没有 UI 线程了」。线程数少了，但 UI **task queue** 仍然独立存在（`MessageLoopTaskQueues` 支持一个线程多个队列），所以 [`engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283) 还会对 queue 做 `Merge`，[`shell.cc:683/704`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L683) 的析构路径还会 `Unmerge`。

### 3.10 iOS / macOS 对比（只到结构层）

**做什么**
拿同一套 `Shell` 在三个平台上的「外壳」做横向对照，只对齐可核对的符号与结构，不逐行展开 darwin 目录。

**关键锚点**
- `createShellWithSettings` @ [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm:199`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L199)
- `flutter::Shell::Create` @ [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm:243`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L243)
- `platform_runner`（UI 与 platform 同为该 runner） @ [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm:238`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L238)
- `EmbedderEngine::LaunchShell` @ [`engine/src/flutter/shell/platform/embedder/embedder_engine.cc:42`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder_engine.cc#L42)
- `EmbedderEngine::RunRootIsolate` @ [`engine/src/flutter/shell/platform/embedder/embedder_engine.cc:108`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder_engine.cc#L108)
- `FlutterEngineRunInitialized` @ [`engine/src/flutter/shell/platform/embedder/embedder.cc:2634`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L2634)
- `Shell::Create` @ [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)（三端共用同一签名）
- `MergedPlatformUIThread` @ [`engine/src/flutter/common/settings.h:391`](../../../flutter/engine/src/flutter/common/settings.h#L391)

| 维度 | Android | iOS | macOS |
| --- | --- | --- | --- |
| 谁调 `Shell::Create` | `AndroidShellHolder` 构造（[`android_shell_holder.cc:159`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L159)） | `FlutterShell createShellWithSettings:`（[`FlutterShell.mm:199/243`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L199)） | 走 embedder API：`FlutterEngineRunInitialized` → `EmbedderEngine::LaunchShell`（[`embedder_engine.cc:42`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder_engine.cc#L42)） |
| platform 与 UI 线程 | 默认 merged（可 manifest 改 `mergeAfterLaunch`，**禁止** `disabled`） | **恒等**（[`FlutterShell.mm:232`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L232) 注释 + `TaskRunners` 的 ui 参数就是 `platform_runner`） | 可配：`mergedPlatformUIThread` 为真时 ui runner = platform runner，否则两条；关闭时会打印「deprecated」警告 |
| raster / IO | `ThreadHost` 建 | `ThreadHost` 建（`_threadHost->raster_thread` / `io_thread`） | 由 embedder 的 `FlutterCustomTaskRunners` 提供，宿主可选 |
| 启动三步 | `Shell::Create` → `Shell::RunEngine`（`Launch`） | `Shell::Create` → 之后 `runWithEntrypoint` 内 `RunEngine` | `LaunchShell` → `NotifyCreated` → `RunRootIsolate`（[`embedder.cc:2634`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L2634) 的三步） |
| 入口符号 | `nativeInit` / `nativeAttach` / `nativeRunBundleAndSnapshotFromLibrary` | `createShellWithSettings:` / `FlutterEngine setUpShell:` | `FlutterEngineInitialize` / `FlutterEngineRunInitialized` |

结论：**三端的三段结构完全一致（Shell 创建 → isolate 创建 → Dart 入口）**，差别只在「谁持有线程」与「platform/UI 是否合并」。Android 的 JNI 层、iOS 的 `FlutterShell`、macOS 的 embedder API 是同一套 `Shell` 的三个不同外壳；`Shell::Create` 的签名在三端一模一样，正说明线程模型是**注入**的而非**内置**的。

**为什么这么设计**
iOS 强制合并 platform 与 UI 线程，是因为 UIKit 的所有调用都必须在主线程，而 Flutter 的 UI 线程要频繁回调 platform（输入、无障碍、纹理），合并后省掉一层跨线程 post 与延迟。macOS 把合并做成可配置并给出 deprecation 警告，是因为 macOS 的 AppKit 允许更多后台工作，历史上有宿主依赖分离线程。Android 通过 manifest flag 暴露 `mergeAfterLaunch`——先让引擎在独立 UI 线程完成初始化以缩短启动关键路径，再把 UI queue 并回主线程。

**常见误解**
误解一：「iOS 也用 `AndroidShellHolder` 那套 `ThreadHost` 三分支」。iOS 的 `ThreadHost` 只建 raster 与 IO，platform/UI 用同一个 `platform_runner`，`mask` 不同。
误解二：「macOS 走的是和 iOS 一样的 Objective-C++ 直连」。macOS 走的是 **embedder API**（`FlutterEngineInitialize` / `FlutterEngineRunInitialized`），`Shell::Create` 的调用发生在 `EmbedderEngine::LaunchShell` 里，离 AppKit 更远一层。
误解三：「三端的启动三步顺序不同」。都是 Shell → platform view → root isolate，`FlutterEngineRunInitialized` 的注释直接把这三步编号写出来了。

### 3.11 三个必答问题

**做什么**
把总控点名要求回答的三个问题集中回答，每条都给可核对的代码依据，而不是复述前面章节。

**关键锚点**
- `Shell::Create` @ [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)
- `DartVMRef::Create` @ [`engine/src/flutter/shell/common/shell.cc:211`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L211)
- `DartVMInitializer::Initialize` @ [`engine/src/flutter/runtime/dart_vm.cc:449`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L449)
- `Engine::Run` @ [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)
- `LaunchRootIsolate` @ [`engine/src/flutter/shell/common/engine.cc:259`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L259)
- `Shell::Setup` @ [`engine/src/flutter/shell/common/shell.cc:870`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L870)
- `AndroidShellHolder::Launch` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:287`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L287)
- `BuildRunConfiguration` @ [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:326`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L326)
- `BindingBase()` @ [`packages/flutter/lib/src/foundation/binding.dart:156`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L156)
- `WidgetsFlutterBinding.ensureInitialized` @ [`packages/flutter/lib/src/widgets/binding.dart:2212`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2212)
- `runApp` @ [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946)

**Q1：`Shell::Create` 和 `Engine::Run` 谁先谁后？中间必须准备好什么？**

`Shell::Create` 先，且是**同步阻塞返回**；`Engine::Run` 在其返回之后才可能被调用。中间必须准备好：

1. 合法且非空的 `TaskRunners`（`IsValid()` 检查在 `CreateShellOnPlatformThread` 开头）。
2. platform 线程上已建好的 `PlatformView`（否则 `Shell::Create` 返回 nullptr）。
3. raster 线程上已建好的 `Rasterizer`（`Rasterizer::Setup(surface)` 之后才有 surface）。
4. IO 线程上已建好的 `ShellIOManager` 及其 resource context。
5. UI 线程上已建好的 `Animator` + `Engine`（`CreateEngine`）。
6. `Shell::Setup` 四个 `future.get()` 全部非空 → `is_set_up_ = true`。
7. 已排队的 `AddView(kFlutterImplicitViewId)`（`Shell::Setup` 里登记，等 `FlushRuntimeStateToIsolate` 补发）。
8. 一份合法的 `RunConfiguration`（AOT `AppSnapshot` 或 JIT kernel），由 `BuildRunConfiguration` 生成。

**Q2：Dart VM 是什么时候启动的？在 `Engine::Run` 之前还是之中？给出代码依据。**

**在 `Shell::Create` 之中、`Engine::Run` 之前。**

证据链：`Shell::Create`（[`shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)）→ `InferVmInitDataFromSettings`（[`shell.cc:205`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L205)）→ `DartVMRef::Create`（[`shell.cc:211`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L211)）→ `DartVMRef::Create`（[`dart_vm_lifecycle.cc:45`](../../../flutter/engine/src/flutter/runtime/dart_vm_lifecycle.cc#L45)）→ `DartVM::Create`（[`dart_vm.cc:232`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L232)）→ `DartVM::DartVM`（[`dart_vm.cc:262`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L262)）→ 装 `Dart_InitializeParams`（[`dart_vm.cc:429`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L429)）→ `DartVMInitializer::Initialize`（[`dart_vm.cc:449`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L449)）。

反证：`Engine::Run`（[`engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)）内部只有 `LaunchRootIsolate`，没有任何 `Dart_Initialize*`；`Dart_Initialize` 的 TRACE 标签只出现在 [`dart_vm.cc:428`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L428)。

顺带一个推论：**VM 是进程级单例**——`DartVMRef::Create` 在 `gVM` 非空时打 warning 并**复用**旧 VM（[`dart_vm_lifecycle.cc:60`](../../../flutter/engine/src/flutter/runtime/dart_vm_lifecycle.cc#L60)），所以第二个 `Shell` 创建时传的 vm/isolate snapshot 会被忽略（`InferVmInitDataFromSettings` 的注释也写了「If the VM is already running, the snapshot arguments are ignored」）。

**Q3：`runApp` 之前框架已经做了哪些 binding 初始化？按顺序列出。**

严格说，`runApp` 里第一句就是 `ensureInitialized()`，所以「`runApp` 之前」= 「Dart 入口 `main()` 里、`runApp` 之前用户手写的 `WidgetsFlutterBinding.ensureInitialized()` 所能触发的全部初始化」；两者执行的是同一段代码。顺序为：

1. `BindingBase()` 构造（[`foundation/binding.dart:156`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L156)）：非 release 下 `FlutterTimeline.startSync('Framework initialization')`，然后 `initInstances()`。
2. `BindingBase.initInstances`（`:310`）：`_debugInitializedType`/`_debugBindingZone`、`_initListenable()`（装 `Listenable.onError`）。
3. `GestureBinding.initInstances`（[`gestures/binding.dart:278`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278)）：`onPointerDataPacket`、`onHitTest`。
4. `SchedulerBinding.initInstances`（`scheduler/binding.dart:254`）：`_instance`、timings 回调。
5. `ServicesBinding.initInstances`（[`services/binding.dart:48`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L48)）：`createBinaryMessenger`、`createRestorationManager`、`_initKeyboard`、`initLicenses`、`SystemChannels.system/accessibility/lifecycle/platform` 四个 handler、`TextInput.ensureInitialized`、`readInitialLifecycleStateFromNativeWindow`、`initializationComplete()`。
6. `PaintingBinding.initInstances`（[`painting/binding.dart:26`](../../../flutter/packages/flutter/lib/src/painting/binding.dart#L26)）：`createImageCache`、`shaderWarmUp?.execute()`。
7. `SemanticsBinding.initInstances`（[`semantics/binding.dart:25`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L25)）：`accessibilityFeatures`、`onSemanticsEnabledChanged`/`onSemanticsActionEvent`/`onAccessibilityFeaturesChanged`。
8. `RendererBinding.initInstances`（[`rendering/binding.dart:53`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53)）：`createRootPipelineOwner`、metrics/textScale/brightness/24h 回调、`addPersistentFrameCallback(_handlePersistentFrameCallback)`（[`rendering/binding.dart:62`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L62)）、`initMouseTracker`、`rootPipelineOwner.attach(_manifold)`。
9. `WidgetsBinding.initInstances`（[`widgets/binding.dart:477`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L477)）：`_buildOwner = BuildOwner()`、`onBuildScheduled = _handleBuildScheduled`、`onLocaleChanged`、navigation/backGesture/statusBar handler、`platformMenuDelegate`、`createWindowingOwner()`。
10. 回到 `BindingBase()`，`initServiceExtensions()`（`:173`）：各 binding 覆写，注册 VM service extension。
11. 然后是 `_runWidget` 的两句：`scheduleAttachRootWidget` + `scheduleWarmUpFrame`。

**为什么这么设计**
三个问题各自对应一个「容易混淆的边界」：Q1 混淆的是**对象创建**与**对象运行**，Q2 混淆的是**VM 启动**与**isolate 启动**，Q3 混淆的是 **binding 初始化**与**首帧渲染**。把三者分开回答，是为了让「谁负责什么」落在不同的类上：`Shell` 负责装配、`RuntimeController`/`DartIsolate` 负责 isolate 生命周期、`BindingBase` 负责框架状态。

**常见误解**
误解一：「VM 在 `Engine::Run` 里起」。已在 Q2 给出反证。
误解二：「`runApp` 之前什么都没初始化」。Q3 的 11 步说明框架状态（messenger、image cache、build owner、pipeline owner）在 `runApp` 第一句里就全部建好了，只是还没建 element 树。

---

## 4. 锚点表

> 全部行号由 `grep -n` / `sed -n Np` 在本树实测；`verify_anchors.py` 允许 ±1 行偏差。

| # | 符号 | 位置 | 所属阶段 / 说明 |
| --- | --- | --- | --- |
| 1 | `JNI_OnLoad` | [`engine/src/flutter/shell/platform/android/library_loader.cc:12`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L12) | so 加载入口，集中注册 4 个 JNI 类 |
| 2 | `FlutterMain::Register` | [`engine/src/flutter/shell/platform/android/library_loader.cc:20`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L20) | 注册 `nativeInit` → `FlutterMain::Init` |
| 3 | `PlatformViewAndroid::Register` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1052`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1052) | 注册 `nativeAttach`/`nativeSpawn`/surface 等 |
| 4 | `FlutterMain::Init` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:89`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L89) | Settings 落盘、渲染后端选择、写 `g_flutter_main` |
| 5 | `SettingsFromCommandLine` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:105`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L105) | 第二实参 `true` = 强制 merged thread |
| 6 | `FlutterMain::Register` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:243`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L243) | `JNINativeMethod` 表本体（只有两项） |
| 7 | `nativeInit` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194) | **本篇入口锚点**（Java 声明） |
| 8 | `FlutterJNI.init` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:216`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L216) | Java 侧 `init` 包装（防重复调用） |
| 9 | `FlutterJNI.nativeInit` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:228`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L228) | 真正跨 JNI 的那一行 |
| 10 | `attachToNative` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:433`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L433) | 要求主线程；建 native shell holder |
| 11 | `nativeAttach` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:449`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L449) | 返回 `jlong` 裸指针 |
| 12 | `runBundleAndSnapshotFromLibrary` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1072`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1072) | Java 侧启动 Dart 入口 |
| 13 | `nativeRunBundleAndSnapshotFromLibrary` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:1091`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L1091) | 对应 C++ `RunBundleAndSnapshotFromLibrary` |
| 14 | `startInitialization` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:159`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L159) | 后台 initTask 起点 |
| 15 | `flutterJNI.loadLibrary` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:206`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L206) | 触发 `JNI_OnLoad` |
| 16 | `ensureInitializationComplete` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:304`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L304) | 主线程；拼 shellArgs |
| 17 | `flutterJNI.init` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java:604`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterLoader.java#L604) | 调 `nativeInit` 的那一行 |
| 18 | `FlutterEngine` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205) | 构造链入口（委托到全参构造） |
| 19 | `DartExecutor` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:354`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L354) | 15 个 channel 之前先建 executor |
| 20 | `flutterLoader.startInitialization` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:388`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L388) | 未 attach 时补一次 loader 初始化 |
| 21 | `attachToJni` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:409`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L409) | 「fresh JNI 才 attach」分支 |
| 22 | `executeDartEntrypoint` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java:146`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/dart/DartExecutor.java#L146) | 真正发起 `runBundleAndSnapshot` |
| 23 | `MERGED_PLATFORM_UI_THREAD` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/flags/FlutterEngineFlags.java:198`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/flags/FlutterEngineFlags.java#L198) | 注释声明 `disabled` 在 Android 不支持 |
| 24 | `AttachJNI` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:187`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L187) | `new AndroidShellHolder` |
| 25 | `RunBundleAndSnapshotFromLibrary` | [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:300`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L300) | 造 `APKAssetProvider` 后 `Launch` |
| 26 | `AndroidShellHolder::AndroidShellHolder` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:82`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L82) | 线程装配点 |
| 27 | `AndroidPlatformThreadConfigSetter` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:35`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L35) | ui=-1 / raster=-5 的优先级设置 |
| 28 | `TaskRunners` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:151`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L151) | 四个 runner 组装的构造调用 |
| 29 | `Shell::Create` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:159`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L159) | **handoff H-ENGINE-TO-EMBEDDER 的调用点** |
| 30 | `AndroidShellHolder::Launch` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:287`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L287) | 由 JNI 调用，触发 `RunEngine` |
| 31 | `BuildRunConfiguration` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:326`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L326) | AOT/JIT 分支 + asset resolver |
| 32 | `Shell::Create` | [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221) | **H-ENGINE-TO-EMBEDDER 的 to 端** |
| 33 | `InferVmInitDataFromSettings` | [`engine/src/flutter/shell/common/shell.cc:205`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L205) | snapshot 选择 + VM 启动的前置 |
| 34 | `DartVMRef::Create` | [`engine/src/flutter/shell/common/shell.cc:211`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L211) | **VM 启动的那一行** |
| 35 | `CreateWithSnapshot` | [`engine/src/flutter/shell/common/shell.cc:444`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L444) | latch + 投递到 platform 线程 |
| 36 | `CreateShellOnPlatformThread` | [`engine/src/flutter/shell/common/shell.cc:252`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L252) | 四子系统装配主体 |
| 37 | `Shell::Shell` | [`engine/src/flutter/shell/common/shell.cc:509`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L509) | 纯内存构造 + service handler 表 |
| 38 | `Shell::Setup` | [`engine/src/flutter/shell/common/shell.cc:870`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L870) | 四 future 汇合；`is_set_up_` |
| 39 | `is_set_up_` | [`engine/src/flutter/shell/common/shell.cc:923`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L923) | Shell 创建完成的判据 |
| 40 | `AddView` | [`engine/src/flutter/shell/common/shell.cc:909`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L909) | 隐式 view 在 isolate 之前排队 |
| 41 | `Shell::RunEngine` | [`engine/src/flutter/shell/common/shell.cc:790`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L790) | 把 `Engine::Run` 投递到 UI runner |
| 42 | `OnPlatformViewScheduleFrame` | [`engine/src/flutter/shell/common/shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208) | platform → UI 的 scheduleFrame 中转 |
| 43 | `OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) | UI 线程回调 Engine::BeginFrame |
| 44 | `OnAnimatorDraw` | [`engine/src/flutter/shell/common/shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532) | UI → raster 的 layer tree 交接 |
| 45 | `Engine::Run` | [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) | **H-ENGINE-TO-FRAME 的 to 端** |
| 46 | `LaunchRootIsolate` | [`engine/src/flutter/shell/common/engine.cc:259`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L259) | Engine 侧创建 isolate 的调用 |
| 47 | `Engine::ScheduleFrame` | [`engine/src/flutter/shell/common/engine.cc:514`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L514) | 一行转发到 `Animator::RequestFrame` |
| 48 | `Engine::Render` | [`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) | 转发到 `Animator::Render` |
| 49 | `Engine::Delegate` | [`engine/src/flutter/shell/common/engine.h:135`](../../../flutter/engine/src/flutter/shell/common/engine.h#L135) | Engine 对 Shell 的唯一接口 |
| 50 | `RuntimeDelegate` | [`engine/src/flutter/runtime/runtime_delegate.h:23`](../../../flutter/engine/src/flutter/runtime/runtime_delegate.h#L23) | Engine 实现的 runtime 侧接口 |
| 51 | `DartVMRef::Create` | [`engine/src/flutter/runtime/dart_vm_lifecycle.cc:45`](../../../flutter/engine/src/flutter/runtime/dart_vm_lifecycle.cc#L45) | 进程级 VM 单例入口 |
| 52 | `DartVM::Create` | [`engine/src/flutter/runtime/dart_vm.cc:232`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L232) | 造 `DartVMData` + `DartVM` |
| 53 | `DartVM::DartVM` | [`engine/src/flutter/runtime/dart_vm.cc:262`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L262) | 并发 worker 池 + `dart::bin` bootstrap |
| 54 | `Dart_InitializeParams` | [`engine/src/flutter/runtime/dart_vm.cc:429`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L429) | isolate 回调族全部挂在这里 |
| 55 | `DartVMInitializer::Initialize` | [`engine/src/flutter/runtime/dart_vm.cc:449`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L449) | **VM 真正初始化的调用** |
| 56 | `LaunchRootIsolate` | [`engine/src/flutter/runtime/runtime_controller.cc:548`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L548) | `RuntimeController` 侧实现 |
| 57 | `CreateRunningRootIsolate` | [`engine/src/flutter/runtime/runtime_controller.cc:563`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L563) | 创建 + prepare + run 三段合一 |
| 58 | `FlushRuntimeStateToIsolate` | [`engine/src/flutter/runtime/runtime_controller.cc:126`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L126) | 补发 view/locale/semantics/lifecycle |
| 59 | `AddView` | [`engine/src/flutter/runtime/runtime_controller.cc:163`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L163) | 无 isolate 时进 pending 表 |
| 60 | `RuntimeController::ScheduleFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:413`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L413) | `PlatformConfigurationClient` 实现 |
| 61 | `RuntimeController::Render` | [`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) | `scene->takeLayerTree` 后转 client |
| 62 | `CreateRunningRootIsolate` | [`engine/src/flutter/runtime/dart_isolate.cc:90`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L90) | isolate 侧入口 |
| 63 | `CreateRootIsolate` | [`engine/src/flutter/runtime/dart_isolate.cc:200`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L200) | `is_root_isolate=true` |
| 64 | `Dart_CreateIsolateGroup` | [`engine/src/flutter/runtime/dart_isolate.cc:267`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L267) | root isolate 的 VM 调用 |
| 65 | `DartIsolate::LoadLibraries` | [`engine/src/flutter/runtime/dart_isolate.cc:669`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L669) | dart:io/dart:ui/runtime hooks 安装 |
| 66 | `DartUI::InitForIsolate` | [`engine/src/flutter/runtime/dart_isolate.cc:682`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L682) | 每 isolate 的 dart:ui 初始化 |
| 67 | `Phase::LibrariesSetup` | [`engine/src/flutter/runtime/dart_isolate.cc:695`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L695) | `LoadLibraries` 结束时的迁移 |
| 68 | `PrepareForRunningFromPrecompiledCode` | [`engine/src/flutter/runtime/dart_isolate.cc:699`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L699) | AOT 路径 |
| 69 | `PrepareForRunningFromKernel` | [`engine/src/flutter/runtime/dart_isolate.cc:758`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L758) | JIT 路径（先 `LoadKernel`） |
| 70 | `Phase::Ready` | [`engine/src/flutter/runtime/dart_isolate.cc:727`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L727) | 可运行判据 |
| 71 | `InvokeMainEntrypoint` | [`engine/src/flutter/runtime/dart_isolate.cc:885`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L885) | 三段跳取 `_runMain` |
| 72 | `_runMain` | [`engine/src/flutter/runtime/dart_isolate.cc:903`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L903) | C++ 侧按名字取 `dart:ui::_runMain` |
| 73 | `DartIsolate::RunFromLibrary` | [`engine/src/flutter/runtime/dart_isolate.cc:912`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L912) | 解析 library + entrypoint 后调用 |
| 74 | `Phase::Running` | [`engine/src/flutter/runtime/dart_isolate.cc:946`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L946) | isolate 进入运行态 |
| 75 | `DartUI::InitForIsolate` | [`engine/src/flutter/lib/ui/dart_ui.cc:350`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L350) | FFI dispatcher 表 + `@Native` resolver |
| 76 | `Dart_SetFfiNativeResolver` | [`engine/src/flutter/lib/ui/dart_ui.cc:360`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L360) | **dart:ui 绑定注册的真正机制** |
| 77 | `ResolveFfiNativeFunction` | [`engine/src/flutter/lib/ui/dart_ui.cc:338`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L338) | 按 `symbol` 字符串查函数指针 |
| 78 | `InitDispatcherMap` | [`engine/src/flutter/lib/ui/dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343) | 两张宏表 → `unordered_map` |
| 79 | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/dart_ui.cc:101`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L101) | 宏表条目（名字必须与 Dart `symbol` 一致） |
| 80 | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.h:661`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L661) | C++ 声明 |
| 81 | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:710`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L710) | C++ 实现，转 `client()->ScheduleFrame()` |
| 82 | `PlatformConfiguration::BeginFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454) | 一 C++ 调用里跑 Dart `_beginFrame`+`_drawFrame` |
| 83 | `FlushMicrotasksNow` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:489`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L489) | 两段帧之间的 microtask 排空 |
| 84 | `PlatformConfiguration::DidCreateIsolate` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:40`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L40) | 缓存 17 个 Dart 顶层函数句柄 |
| 85 | `PlatformConfigurationNativeApi::Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) | `Scene` → layer tree 的 C++ 入口 |
| 86 | `UIDartState::ThrowIfUIOperationsProhibited` | [`engine/src/flutter/lib/ui/ui_dart_state.cc:100`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L100) | 非 root isolate 不许调 UI 操作 |
| 87 | `UIDartState::ScheduleMicrotask` | [`engine/src/flutter/lib/ui/ui_dart_state.cc:153`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L153) | microtask 入队 |
| 88 | `DartRuntimeHooks::ScheduleMicrotask` | [`engine/src/flutter/lib/ui/dart_runtime_hooks.cc:161`](../../../flutter/engine/src/flutter/lib/ui/dart_runtime_hooks.cc#L161) | Dart 侧 native 钩子 |
| 89 | `DartMicrotaskQueue::ScheduleMicrotask` | [`engine/src/flutter/third_party/tonic/dart_microtask_queue.cc:66`](../../../flutter/engine/src/flutter/third_party/tonic/dart_microtask_queue.cc#L66) | 线程私有队列（`thread_local`） |
| 90 | `DartMicrotaskQueue::RunMicrotasks` | [`engine/src/flutter/third_party/tonic/dart_microtask_queue.cc:70`](../../../flutter/engine/src/flutter/third_party/tonic/dart_microtask_queue.cc#L70) | 排空实现 |
| 91 | `Animator::RequestFrame` | [`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265) | `pending_frame_semaphore_` + `AwaitVSync` |
| 92 | `Animator::BeginFrame` | [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) | UI 线程取 pipeline continuation |
| 93 | `Animator::EndFrame` | [`engine/src/flutter/shell/common/animator.cc:141`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L141) | 提交 FrameItem |
| 94 | `producer_continuation_.Complete` | [`engine/src/flutter/shell/common/animator.cc:165`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L165) | layer tree 原子入队 |
| 95 | `Pipeline` | [`engine/src/flutter/shell/common/pipeline.h:131`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L131) | 单生产者单消费者管线的构造 |
| 96 | `Pipeline::Consume` | [`engine/src/flutter/shell/common/pipeline.h:183`](../../../flutter/engine/src/flutter/shell/common/pipeline.h#L183) | raster 侧出队 + signal 背压槽 |
| 97 | `FramePipeline` | [`engine/src/flutter/shell/common/rasterizer.h:99`](../../../flutter/engine/src/flutter/shell/common/rasterizer.h#L99) | `Pipeline<FrameItem>` 别名 |
| 98 | `Rasterizer::Draw` | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) | raster 线程消费 + 重投递 |
| 99 | `Rasterizer::DrawLastLayerTrees` | [`engine/src/flutter/shell/common/rasterizer.cc:248`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L248) | 复用上次 layer tree 的快路径 |
| 100 | `MergedPlatformUIThread` | [`engine/src/flutter/common/settings.h:391`](../../../flutter/engine/src/flutter/common/settings.h#L391) | 三态枚举；默认 `kEnabled` |
| 101 | `TaskRunners` | [`engine/src/flutter/common/task_runners.h:17`](../../../flutter/engine/src/flutter/common/task_runners.h#L17) | 四个 runner 的唯一容器 |
| 102 | `GetUITaskRunner` | [`engine/src/flutter/common/task_runners.h:31`](../../../flutter/engine/src/flutter/common/task_runners.h#L31) | UI runner 取用处 |
| 103 | `MakeThreadName` | [`engine/src/flutter/shell/common/thread_host.cc:15`](../../../flutter/engine/src/flutter/shell/common/thread_host.cc#L15) | `.platform`/`.ui`/`.raster`/`.io` 命名规则 |
| 104 | `VsyncWaiterAndroid::AwaitVSync` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:29`](../../../flutter/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L29) | Android vsync 注册 |
| 105 | `PlatformViewAndroid::NotifyCreated` | [`engine/src/flutter/shell/platform/android/platform_view_android.cc:196`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android.cc#L196) | surface 创建 → `OnPlatformViewCreated` |
| 106 | `ParagraphBuilder::build` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549) | **H-ENGINE-TO-TEXT 的 from 端（C++）** |
| 107 | `ParagraphBuilderSkia::Build` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82) | **H-ENGINE-TO-TEXT 的 to 端** |
| 108 | `PlatformDispatcher` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:131`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L131) | Dart 侧 UI 线程的门面类 |
| 109 | `scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899) | 一行转发到 `_scheduleFrame` |
| 110 | `_scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:902`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L902) | `@Native` 声明，`symbol` 是 C++ 名 |
| 111 | `scheduleWarmUpFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926) | 两个 `Timer.run` 夹一次 `_endWarmUpFrame` |
| 112 | `_beginFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434) | C++ 回调进 Dart 的落点 |
| 113 | `_drawFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:452`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L452) | 同上，draw 侧 |
| 114 | `_runMain` | [`engine/src/flutter/lib/ui/hooks.dart:424`](../../../flutter/engine/src/flutter/lib/ui/hooks.dart#L424) | Dart 侧 `main()` 的真实调用点 |
| 115 | `render` | [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) | `FlutterView.render` → `@Native Render` |
| 116 | `scheduleFrame` | [`engine/src/flutter/lib/ui/window.dart:812`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L812) | `Window` 兼容层转发到 `platformDispatcher` |
| 117 | `build` | [`engine/src/flutter/lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823) | Dart 侧 `ParagraphBuilder.build` |
| 118 | `runApp` | [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946) | **本篇出口锚点** |
| 119 | `WidgetsFlutterBinding.ensureInitialized` | [`packages/flutter/lib/src/widgets/binding.dart:2212`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2212) | `runApp` 的第一句 |
| 120 | `WidgetsFlutterBinding` | [`packages/flutter/lib/src/widgets/binding.dart:2191`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2191) | 7 个 mixin 的声明顺序 |
| 121 | `WidgetsBinding.initInstances` | [`packages/flutter/lib/src/widgets/binding.dart:477`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L477) | initInstances 链的最外层 |
| 122 | `BuildOwner` | [`packages/flutter/lib/src/widgets/binding.dart:489`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L489) | 依赖 `defaultBinaryMessenger` 已就绪 |
| 123 | `wrapWithDefaultView` | [`packages/flutter/lib/src/widgets/binding.dart:1674`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1674) | `runApp` 把 app 包进默认 view |
| 124 | `_runWidget` | [`packages/flutter/lib/src/widgets/binding.dart:2011`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L2011) | 两句：attach + warmUpFrame |
| 125 | `scheduleAttachRootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:1703`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1703) | `Timer.run` 延迟挂树 |
| 126 | `attachRootWidget` | [`packages/flutter/lib/src/widgets/binding.dart:1718`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1718) | 包成 `RootWidget` |
| 127 | `attachToBuildOwner` | [`packages/flutter/lib/src/widgets/binding.dart:1731`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1731) | 建 `_rootElement` |
| 128 | `ensureVisualUpdate` | [`packages/flutter/lib/src/widgets/binding.dart:1736`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1736) | 首帧才 schedule |
| 129 | `drawFrame` | [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582) | build/layout/paint 三段 |
| 130 | `BindingBase` | [`packages/flutter/lib/src/foundation/binding.dart:149`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L149) | 所有 binding 的基类 |
| 131 | `BindingBase()` | [`packages/flutter/lib/src/foundation/binding.dart:156`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L156) | 构造里依次调 initInstances/initServiceExtensions |
| 132 | `initServiceExtensions` | [`packages/flutter/lib/src/foundation/binding.dart:173`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L173) | 第二段初始化 |
| 133 | `initInstances` | [`packages/flutter/lib/src/foundation/binding.dart:310`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L310) | 链尾实现 |
| 134 | `ServicesBinding.initInstances` | [`packages/flutter/lib/src/services/binding.dart:48`](../../../flutter/packages/flutter/lib/src/services/binding.dart#L48) | messenger/restoration/keyboard/licenses |
| 135 | `PaintingBinding.initInstances` | [`packages/flutter/lib/src/painting/binding.dart:26`](../../../flutter/packages/flutter/lib/src/painting/binding.dart#L26) | image cache + shader warm-up |
| 136 | `SemanticsBinding.initInstances` | [`packages/flutter/lib/src/semantics/binding.dart:25`](../../../flutter/packages/flutter/lib/src/semantics/binding.dart#L25) | accessibility features |
| 137 | `RendererBinding.initInstances` | [`packages/flutter/lib/src/rendering/binding.dart:53`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L53) | root pipeline owner + metrics 回调 |
| 138 | `addPersistentFrameCallback` | [`packages/flutter/lib/src/rendering/binding.dart:62`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L62) | 把 drawFrame 挂进持久帧回调 |
| 139 | `GestureBinding.initInstances` | [`packages/flutter/lib/src/gestures/binding.dart:278`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L278) | pointer/hitTest 回调 |
| 140 | `scheduleWarmUpFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040) | 框架侧 warm-up 入口 |
| 141 | `scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) | `_hasScheduledFrame` 去重 |
| 142 | `platformDispatcher.scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:960`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L960) | **Dart → C++ 的跨界调用点** |
| 143 | `handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) | transient callbacks 阶段 |
| 144 | `handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341) | persistent callbacks + post-frame |
| 145 | `compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) | `SceneBuilder` → `FlutterView.render` |
| 146 | `EmbedderEngine::LaunchShell` | [`engine/src/flutter/shell/platform/embedder/embedder_engine.cc:42`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder_engine.cc#L42) | macOS 等 embedder 的 Shell 创建 |
| 147 | `EmbedderEngine::RunRootIsolate` | [`engine/src/flutter/shell/platform/embedder/embedder_engine.cc:108`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder_engine.cc#L108) | embedder 的第三步 |
| 148 | `FlutterEngineRunInitialized` | [`engine/src/flutter/shell/platform/embedder/embedder.cc:2634`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L2634) | LaunchShell→NotifyCreated→RunRootIsolate |
| 149 | `createShellWithSettings` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm:199`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L199) | iOS 的 Shell 创建入口 |
| 150 | `flutter::Shell::Create` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm:243`](../../../flutter/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterShell.mm#L243) | iOS 的 `Shell::Create` 调用 |

---

## 5. Dart ↔ C++ 边界

### 5.1 绑定注册机制：不是 `Dart_InitializeApiDL`，而是 `Dart_SetFfiNativeResolver`

`dart:ui` 里所有 `external` 成员都带 `@Native<...>(symbol: '字符串')`。这个字符串就是跨边界的唯一 key。C++ 侧在**每个 isolate 的 `LoadLibraries` 阶段**（`DartUI::InitForIsolate`，[`dart_isolate.cc:682`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L682) → [`dart_ui.cc:350`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L350)）做一次注册：

```
Dart_LookupLibrary("dart:ui")                                  // dart_ui.cc:353
std::call_once(g_dispatchers_init_flag, InitDispatcherMap)     // dart_ui.cc:351
Dart_SetFfiNativeResolver(dart_ui, ResolveFfiNativeFunction)   // dart_ui.cc:360
Dart_SetField(dart_ui, "_impellerEnabled" / "_platformIsolatesEnabled" / "_implicitViewId")
```

`InitDispatcherMap`（[`dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343)）把两张 X-macro 表填进 `g_function_dispatchers`：

- `FFI_FUNCTION_LIST(V)`（[`dart_ui.cc:72`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L72) 起）：`V(PlatformConfigurationNativeApi::ScheduleFrame)` 等静态函数，键是 `"PlatformConfigurationNativeApi::ScheduleFrame"`，值是 `tonic::FfiDispatcher<void, decltype(&F), &F>::Call`。
- `FFI_METHOD_LIST(V)`（[`dart_ui.cc:145`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L145) 起）：`V(ParagraphBuilder, build)` 等实例方法，键是 `"ParagraphBuilder::build"`，第一参数是 `this`。

`ResolveFfiNativeFunction`（[`dart_ui.cc:338`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L338)）只做一次 hash 查表，查不到返回 nullptr。宏注释写明这张表的价值：名字或参数个数不匹配时 `FfiDispatcher` 模板**实例化失败**，把运行期崩溃提前成编译期错误。

> 澄清一个常见错误结论：`Dart_InitializeApiDL` 在本树**只**出现在 [`engine/src/flutter/shell/platform/fuchsia/dart_pkg/zircon_ffi/dart_dl.cc:10`](../../../flutter/engine/src/flutter/shell/platform/fuchsia/dart_pkg/zircon_ffi/dart_dl.cc#L10)，那是 Fuchsia 上 `zircon` FFI 用的 `dart_api_dl.h` 动态查表，与 `dart:ui` 的绑定无关。

### 5.2 「`PlatformDispatcher.scheduleFrame()` 之后落到哪个 C++ 函数」——成对符号

| # | Dart 侧符号 | 位置 | ↔ | C++ 侧符号 | 位置 |
| --- | --- | --- | --- | --- | --- |
| 1 | `scheduleFrame`（`SchedulerBinding`） | [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) | → | （无，纯 Dart 去重 + 转发） | — |
| 2 | `platformDispatcher.scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:960`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L960) | → | `PlatformDispatcher::scheduleFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:899`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L899) |
| 3 | `_scheduleFrame`（`@Native`） | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:902`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L902) | → | `ResolveFfiNativeFunction` 解析 `"PlatformConfigurationNativeApi::ScheduleFrame"` | [`engine/src/flutter/lib/ui/dart_ui.cc:338`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L338) |
| 4 | （resolver 命中） | — | → | `PlatformConfigurationNativeApi::ScheduleFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:710`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L710) |
| 5 | （`ThrowIfUIOperationsProhibited`） | [`engine/src/flutter/lib/ui/ui_dart_state.cc:100`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.cc#L100) | → | `PlatformConfigurationClient::ScheduleFrame`（纯虚） | [`engine/src/flutter/lib/ui/window/platform_configuration.h:80`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L80) |
| 6 | — | — | → | `RuntimeController::ScheduleFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:413`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L413) |
| 7 | — | — | → | `Engine::ScheduleFrame` | [`engine/src/flutter/shell/common/engine.cc:514`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L514) |
| 8 | — | — | → | `Animator::RequestFrame` | [`engine/src/flutter/shell/common/animator.cc:265`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L265) |
| 9 | — | — | → | `VsyncWaiterAndroid::AwaitVSync` | [`engine/src/flutter/shell/platform/android/vsync_waiter_android.cc:29`](../../../flutter/engine/src/flutter/shell/platform/android/vsync_waiter_android.cc#L29) |

第 3→4 步是真正的 Dart→C++ 跨界点：`@Native` 的 `symbol` 字符串经 resolver 查表得到函数指针，然后由 VM 生成的 trampoline 直接调用，**没有 channel、没有 JSON、没有 post 到别的线程**——调用发生在调用者线程，也就是 UI 线程。

调用完之后帧是这样回来的（同一套 `@Native` 机制的反向）：

| # | C++ 侧符号 | 位置 | ↔ | Dart 侧符号 | 位置 |
| --- | --- | --- | --- | --- | --- |
| 1 | `Animator::BeginFrame` | [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) | → | `Shell::OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) |
| 2 | `Engine::BeginFrame` | [`engine/src/flutter/shell/common/engine.cc:295`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L295) | → | `RuntimeController::BeginFrame` | [`engine/src/flutter/runtime/runtime_controller.cc:299`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L299) |
| 3 | `PlatformConfiguration::BeginFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454) | → | `Dart_Invoke(_beginFrame)` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:484`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L484) |
| 4 | `_beginFrame` 句柄 | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:86`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L86) | → | `_beginFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:434`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L434) |
| 5 | `tonic::DartInvokeVoid` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:491`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L491) | → | `_drawFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:452`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L452) |
| 6 | `PlatformConfigurationNativeApi::Render` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:559`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L559) | ← | `FlutterView.render` | [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) |
| 7 | `RuntimeController::Render` | [`engine/src/flutter/runtime/runtime_controller.cc:422`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L422) | ← | `RenderView.compositeFrame` | [`packages/flutter/lib/src/rendering/view.dart:352`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L352) |
| 8 | `Engine::Render` | [`engine/src/flutter/shell/common/engine.cc:522`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L522) | ← | `Animator::Render` | [`engine/src/flutter/shell/common/animator.cc:214`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L214) |
| 9 | `Shell::OnAnimatorDraw` | [`engine/src/flutter/shell/common/shell.cc:1532`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1532) | → | `Rasterizer::Draw`（raster 线程） | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) |

注意第 3/4 步的方向与第 1/2 步相反：C++ 主动 `Dart_Invoke` Dart 函数，靠的是 `DidCreateIsolate`（[`platform_configuration.cc:40`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L40)）里提前 `Dart_GetField` 缓存下来的 17 个 `tonic::DartPersistentValue` 句柄。

### 5.3 为什么 `PlatformDispatcher` 是「门面」而不是「通道」

`PlatformDispatcher`（[`platform_dispatcher.dart:131`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L131)）是 Dart 侧唯一的 UI 线程门面，它的 `external` 方法全部指向 `PlatformConfigurationNativeApi` 的静态方法；C++ 侧 `RuntimeController` 实现了 `PlatformConfigurationClient`（[`runtime_controller.h:52`](../../../flutter/engine/src/flutter/runtime/runtime_controller.h#L52)），把 `PlatformConfiguration` 的「Dart 请求」转成 `RuntimeDelegate`（`Engine` 实现）的「引擎动作」。三层是：

```
Dart PlatformDispatcher  --@Native/FFI-->  PlatformConfigurationNativeApi (C++ 静态)
        ^                                          |
        | Dart_Invoke(_beginFrame/_drawFrame)      v
PlatformConfiguration (tonic 句柄) <---- PlatformConfigurationClient (RuntimeController)
                                                   |
                                                   v
                                          RuntimeDelegate (Engine)
                                                   |
                                                   v
                                    Shell (PlatformView/Animator/Rasterizer delegate)
```

---

## 6. 与其他流程的衔接

只用三个冻结的 `anchor_id`。

### 6.1 `H-ENGINE-TO-EMBEDDER`（peer: FLOW-11）

- **direction**：out（本篇 → FLOW-11）
- **from**：`FlutterJNI.attachToNative`（[`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:433`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L433)）→ `nativeAttach`（`:449`）→ `AttachJNI`（[`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:187`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L187)）→ `new AndroidShellHolder`（[`engine/src/flutter/shell/platform/android/android_shell_holder.cc:82`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L82)）
- **to**：`Shell::Create` @ [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221)（实测行号 221，声明在 [`engine/src/flutter/shell/common/shell.h:169`](../../../flutter/engine/src/flutter/shell/common/shell.h#L169)）
- **交接内容**：`PlatformData`、`TaskRunners`（[`android_shell_holder.cc:151`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L151)）、`Settings`、两个 `CreateCallback<PlatformView>`/`<Rasterizer>`、`is_gpu_disabled`。**FLOW-11 从这一端接手「embedder 如何描述平台能力」**（surface、vsync、platform views、外部纹理）。

### 6.2 `H-ENGINE-TO-FRAME`（peer: FLOW-05）

- **direction**：out（本篇 → FLOW-05）
- **from**：`Shell::Create` 同步返回时 root isolate 仅到 `Phase::Ready`（[`engine/src/flutter/runtime/dart_isolate.cc:727`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L727)），随后 `AndroidShellHolder::Launch`（[`engine/src/flutter/shell/platform/android/android_shell_holder.cc:287`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L287)）→ `Shell::RunEngine`（[`engine/src/flutter/shell/common/shell.cc:790`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L790)）把 `RunConfiguration` 投递到 UI task runner
- **to**：`Engine::Run` @ [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215)（实测行号 215，声明在 [`engine/src/flutter/shell/common/engine.h:481`](../../../flutter/engine/src/flutter/shell/common/engine.h#L481)）
- **交接内容**：`RunConfiguration`（entrypoint / library / args / isolate configuration / engine id / asset manager）、`Engine::RunStatus` 语义。**FLOW-05 从这一端接手「首帧如何被驱动」**：`Engine::Run` 成功 → `_runMain` → `runApp` → `scheduleFrame` → `Animator::RequestFrame` → `OnAnimatorBeginFrame` → `drawFrame`。

### 6.3 `H-ENGINE-TO-TEXT`（peer: FLOW-09）

- **direction**：out（本篇 → FLOW-09）
- **from**：Dart `ParagraphBuilder.build`（[`engine/src/flutter/lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823)）经 `@Native` resolver 命中 C++ `ParagraphBuilder::build`（[`engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549)）
- **to**：`ParagraphBuilderSkia::Build` @ [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)（实测行号 82）
- **交接内容**：`ParagraphStyle`/`TextStyle`/placeholder 已全部落到 `txt` 层，`builder_->Build()` 交出 `skt::Paragraph`。**FLOW-09 从这一端接手字形选择、shaping、行布局与实际绘制**（`dl_paints_` 与 `impeller_enabled_` 也在这里注入 `ParagraphSkia`）。

---

## 7. open_questions

1. `engine/src/flutter/shell/common/engine.h` 的类注释（第 52–54 行附近）声称「engine 实例创建时 root isolate 已经被创建，只是不在 Running phase」，但当前代码里 root isolate 完全由 `Engine::Run` → `RuntimeController::LaunchRootIsolate`（[`engine.cc:259`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L259) / [`runtime_controller.cc:548`](../../../flutter/engine/src/flutter/runtime/runtime_controller.cc#L548)）创建，`Shell::Create` 期间 `RuntimeController` 只是被构造出来（[`engine.cc:81`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L81) 附近）。该注释疑为 stale doc；要用 `git log -S "LaunchRootIsolate"` 加 `git blame` 追到引入 `LaunchRootIsolate` 的那次重构才能确认。本篇未完成这条考古。
2. `Settings::merged_platform_ui_thread` 的默认值是 `kEnabled`（[`common/settings.h:403`](../../../flutter/engine/src/flutter/common/settings.h#L403)），`--merged-platform-ui-thread=mergeAfterLaunch` 只能由显式 flag 或 manifest 设置；Android 的 `FlutterLoader` 并没有默认追加它，但 `FlutterLoaderTest` 里有 `mergeAfterLaunch` 相关断言。谁在真实产品路径上会选择 `kMergeAfterLaunch`（以及它是给 Android 还是给其它 embedder 用的）未确认。
3. `SettingsFromCommandLine(command_line, true)` 在 Android 上把 `require_merged_platform_ui_thread` 置真，于是 `--disable-merged-platform-ui-thread` 会 `FML_CHECK` **崩溃**而不是忽略。这是有意的产品约束（Android 不支持非合并线程）还是过渡期防御，[`switches.cc:534`](../../../flutter/engine/src/flutter/shell/common/switches.cc#L534) 附近只有 `FML_CHECK` 消息没有 rationale。
4. `DartIsolate` 只用布尔 `is_root_isolate` 标记 root isolate（[`lib/ui/ui_dart_state.h:119`](../../../flutter/engine/src/flutter/lib/ui/ui_dart_state.h#L119)），全树没有名为「UI isolate」的符号。把「UI isolate」等同「root isolate」在 `settings.enable_platform_isolates = true`（`PlatformIsolateNativeApi::Spawn`，`lib/ui/window/platform_isolate.cc`）的平台上是否仍然成立，未验证。
5. `kMergeAfterLaunch` 分支在 `CreateRunningRootIsolate` 里**跳过** `Dart_SetCurrentThreadOwnsIsolate()`（`dart_isolate.cc` 中 `if (settings.merged_platform_ui_thread != kMergeAfterLaunch)` 分支），随后又在 `Engine::Run` 里把 UI task queue `Merge` 进 platform queue（[`engine.cc:283`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L283)）。「isolate 在 A 线程创建、在 B 线程首次运行」对 Dart VM 的合法性边界在引擎侧没有任何注释说明，未验证。
6. `PlatformConfiguration::BeginFrame`（[`platform_configuration.cc:454`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L454)）在**一次 C++ 调用**里顺序执行 `Dart_Invoke(_beginFrame)` → `FlushMicrotasksNow()` → `Dart_InvokeVoid(_drawFrame)`（`:484` / `:489` / `:491`），而框架侧 `SchedulerBinding` 的语义是 `handleBeginFrame` 与 `handleDrawFrame` 两个独立阶段（中间还有 `SchedulerPhase.midFrameMicrotasks`）。这两套阶段划分如何精确对应（特别是 `midFrameMicrotasks` 是否等价于那次 `FlushMicrotasksNow`）未逐行验证。
7. `Animator` 的 `FramePipeline` 深度由 `SHELL_ENABLE_METAL` 与「platform runner 是否等于 raster runner」两个编译期/运行期条件决定（[`animator.cc:30-40`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L30-L40)）。在 Android merged-platform+UI 但 raster 独立的默认配置下应为 2，但本树不可运行，无法实测确认实际取到的深度。
