---
doc_id: FLOW-04
title: 引擎启动：从 libflutter.so 加载到 Shell 创建
owner: flow-engine-init
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "ArkTS 侧 ensureInitializationComplete / FlutterNapi.init 的 7 参与 C++ 侧 napi_get_cb_info 取参顺序对照"
  - "NAPI 模块暴露：library_loader.cpp 的 napi_property_descriptor[] / DECLARE_NAPI_FUNCTION / napi_module / __attribute__((constructor))"
  - "OhosMain::Init 内部按序：CommandLineFromIterators → SettingsFromCommandLine → SetCachePath → InitializeOhosCachesPath → LoadCacheFromDisk → kernel 判断 → task_observer 注入 → 渲染后端选择 → EnableTracingIfNecessary → g_flutter_main.reset"
  - "渲染后端选择：enable_software_rendering / enable_impeller → kSoftware/kOpenGLES/kImpellerVulkan 及 switch 回写"
  - "nativeAttach / nativeSpawn / nativeSpawnAsync 的参数、同步异步语义与线程约束"
  - "OHOSShellHolder 构造（ThreadHost/TaskRunners/平台线程）与 OHOSShellHolder::Spawn → Shell::Spawn"
  - "Shell::Create / CreateWithSnapshot / CreateShellOnPlatformThread 的分工"
  - "g_flutter_main 单例的生命周期与多引擎场景下的边界"
scope_out:
  - "surface 创建与上屏（FLOW-06）"
  - "vsync 与帧调度（FLOW-07）"
  - "ArkTS 应用生命周期、UIAbility/XComponent/FlutterView（FLOW-05）"
  - "平台通道与插件（FLOW-09）"
  - "Dart VM 内部（目录不存在，不可读）"
entry_anchor: "OhosMain::Init @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88"
exit_anchor: "Shell::Spawn @ engine/src/flutter/shell/common/shell.cc:637"
handoff:
  - peer: FLOW-05
    direction: out
    anchor_id: "H-INIT-TO-ARKTS"
    from: "nativeInit 返回 0，g_flutter_main 单例就绪，OhosMain::Get() 可取到 Settings"
    to: "FlutterNapi.init @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-INIT-TO-RENDER"
    from: "settings.ohos_rendering_api 已定，PlatformViewOHOS 据此建 OHOSContext"
    to: "OHOSRenderingAPI 分支 @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:161"
  - peer: FLOW-07
    direction: out
    anchor_id: "H-INIT-TO-VSYNC"
    from: "Shell 创建时注入 TaskRunners，PlatformViewOHOS 由 Shell 调 CreateVSyncWaiter"
    to: "OHOSShellHolder::Spawn @ engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-INIT-TO-CHANNEL"
    from: "Shell 就绪，PlatformViewOHOS 构造时以 napi facade + platform task runner 建平台消息处理器"
    to: "PlatformMessageHandlerOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21"
unverifiable:
  - "Skia 内部实现：engine/src/flutter/skia 仅有 BUILD.gn/flutter_defines.gni/modules，无 Skia 源码，SkFontMgr_OHOS 等实现不可读"
  - "Dart VM 内部：engine/src/flutter/third_party/dart 目录不存在，Dart_IsPrecompiledRuntime / Dart_NotifyLowMemory 等只有调用点"
  - "鸿蒙 SDK 头文件：napi/native_api.h、node_api.h、ace/xcomponent/native_interface_xcomponent.h、uv.h、hilog/log.h、qos/qos.h 均不在本树"
  - "napi_default / napi_property_descriptor 各字段的语义定义来自 SDK 头文件，本树只能看到宏展开后的位置顺序"
  - "引擎构建产物：无 bin/cache、无 out/，libflutter.so 的实际符号表与 nm_modname 落盘行为无法实测"
  - "OHOS 上 FML_CHECK 失败后的真实运行时表现，只能从 fml/logging.cc 源码推断；无法运行验证"
open_questions:
  - "ohos_main.cpp:156-160 的 if/else 无条件覆盖了 :154 的 kSoftware，导致 --enable-software-rendering 在真机上无法真正选中 kSoftware（仅单测直接赋值可达）。这是有意为之（软件渲染已废弃）还是回归？本树无 commit 说明，须向维护者确认"
  - "PlatformViewOHOS 的 use_software_rendering 形参（platform_view_ohos.cpp:95）在委托构造函数体内完全未被使用，是否遗留参数？"
  - "OHOS 未设置 settings.enable_platform_isolates（Android/iOS 均设为 true，flutter_main.cc:187 / FlutterDartProject.mm:81），是否意味着 runOnPlatformThread 在 OHOS 不可用？"
  - "settings.leak_vm 在 OHOS 由 FlutterLoader 显式推 --leak-vm=true（FlutterLoader.ets:317），与默认值 true 一致；多引擎销毁后 VM 是否真的泄漏，本树无法运行验证"
  - "OHOS 没有 profiler thread（ThreadHost mask 只含 kRaster/kIo/可选 kUi），性能 profiling 走哪条路径？"
  - "merged_platform_ui_thread 默认 kEnabled（settings.h:388），FlutterLoader 从不传 --merged-platform-ui-thread，所以 OHOS 默认 UI 线程即平台线程；但 Shell::Spawn 对 kMergeAfterLaunch 会直接返回 nullptr，该组合在 OHOS 上是否可达？"
---

# FLOW-04 引擎启动：从 libflutter.so 加载到 Shell 创建

## 1. 一句话总览

ArkTS 侧 `import flutter from 'libflutter.so'` 触发 NAPI 模块注册，`FlutterNapi.init` 把 7 个参数交给 `OhosMain::Init`，后者在 **当前 JS 线程**上解析命令行、注入 task observer、选定渲染后端并构造进程级单例 `g_flutter_main`；随后 `attachToNative` 以该线程为 **platform thread** 建出第一个 `OHOSShellHolder` 与 `Shell`，`nativeSpawn`/`nativeSpawnAsync` 再由此 Shell 派生更多 Shell。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant ArkTS as FlutterLoader/FlutterNapi (ets)
    participant Loader as Init@library_loader.cpp (cpp)
    participant Main as OhosMain::Init (cpp)
    participant Sess as PlatformViewOHOSNapi::nativeAttach (cpp)
    participant Holder as OHOSShellHolder (cpp)
    participant Shell as Shell::Create/Spawn (cpp)
    participant Thr as ThreadHost 三线程 (cpp)

    ArkTS->>Loader: import flutter from 'libflutter.so'
    Note over Loader: __attribute__((constructor)) RegisterEntryModule<br/>napi_module_register(nm_modname="flutter")
    Loader->>Loader: napi_define_properties(desc[78]) + XComponentAdapter::Export

    ArkTS->>ArkTS: FlutterLoader.startInitialization(context)
    ArkTS->>ArkTS: ensureInitializationComplete(shellArgs)
    Note over ArkTS: push --icu-* / --enable-checked-mode<br/>--enable-impeller（非 emulator 且 tag 为真）
    ArkTS->>ArkTS: FlutterNapi.init(context,args,kernelPath,appStorage,engineCaches,costTime)
    ArkTS->>Main: flutter.nativeInit(context,args,bundlePath,appStorage,engineCaches,initTimeMillis,productModel)
    Note over Main: argc=7; param[0] 不读<br/>param[1]=args param[2]=kernelPath param[3]=appStorage<br/>param[4]=engineCaches param[5]=initTimeMillis param[6]=productModel
    Main->>Main: CommandLineFromIterators → SettingsFromCommandLine
    Main->>Main: DartCallbackCache::SetCachePath / InitializeOhosCachesPath / LoadCacheFromDisk
    Main->>Main: 非 AOT 且 kernel 可读 → settings.application_kernel_asset
    Main->>Main: settings.task_observer_add/remove + log_message_callback
    Main->>Main: enable_software_rendering? → FML_CHECK(!enable_impeller)
    Main->>Main: enable_impeller ? kImpellerVulkan : kOpenGLES（覆盖上一行）
    Main->>Main: switch 回写 settings.enable_impeller
    Main->>Main: EnableTracingIfNecessary(settings)
    Main->>Main: g_flutter_main.reset(new OhosMain(settings))
    Main-->>ArkTS: napi int64 0
    ArkTS->>ArkTS: FlutterNapi.hasInit = (code == 0)

    ArkTS->>Sess: flutter.nativeAttach(this)
    Sess->>Sess: napi_get_uv_event_loop(env,&platform_loop)
    Sess->>Main: OhosMain::Get().GetSettings()
    Sess->>Holder: make_unique<OHOSShellHolder>(settings,facade,platform_loop)
    Holder->>Thr: ThreadHostConfig(mask=kRaster|kIo[,kUi]) + QoS setter
    Holder->>Holder: MessageLoop::EnsureInitializedForCurrentThread(platform_loop)
    Holder->>Holder: TaskRunners(label,platform,raster,ui,io)
    Holder->>Shell: Shell::Create(platform_data,task_runners,settings,...)
    Shell->>Thr: RunNowOrPostTask(raster) 建 Rasterizer
    Shell->>Thr: RunNowOrPostTask(io) 建 ShellIOManager
    Shell->>Thr: RunNowOrPostTask(ui) 建 Engine
    Shell->>Shell: platform_view->CreateVSyncWaiter()
    Shell->>Shell: shell->Setup(platform_view,engine,rasterizer,io_manager)
    Holder-->>ArkTS: int64 = (int64_t)shell_holder.release()

    ArkTS->>ArkTS: spawn()/spawnAsync() → new FlutterNapi
    ArkTS->>Sess: flutter.nativeSpawn(...6 args) / flutter.nativeSpawnAsync(...6 args)
    alt 同步 nativeSpawn（JS 线程 = platform thread）
        Sess->>Holder: OHOS_SHELL_HOLDER->Spawn(facade,entrypoint,lib,route,args)
    else 异步 nativeSpawnAsync
        Sess->>Sess: napi_create_async_work + napi_queue_async_work_with_qos(user_initiated)
        Note over Sess: SpawnAsyncExecuteWork 在 NAPI worker 线程<br/>CompleteWork 回 JS 线程 resolve promise
        Sess->>Holder: OHOS_SHELL_HOLDER->SpawnAsync(...)
        Holder->>Thr: RunNowOrPostTask(父Shell UI runner)+ui_latch.Wait()
    end
    Holder->>Shell: BuildRunConfiguration → shell_->Spawn(config,initial_route,...)
    Shell->>Shell: CreateWithSnapshot → post platform → CreateShellOnPlatformThread → latch.Wait
    Shell->>Shell: result->RunEngine(run_configuration)
```

## 3. 分阶段正文

### 阶段 A：.so 加载与 NAPI 模块注册（cpp，无 ArkTS 调用参与）

**做什么**：`libflutter.so` 被 `import flutter from 'libflutter.so'`（`engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:7`）加载时，动态链接器的 constructor 在 `dlopen` 返回前跑完：

1. `RegisterEntryModule`（[`engine/src/flutter/shell/platform/ohos/library_loader.cpp:266`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L266)，带 `__attribute__((constructor))`）调 `napi_module_register(&flutterModule)`。
2. `flutterModule`（[`library_loader.cpp:256`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256)）的字段：`nm_version=1`、`nm_register_func=Init`、`nm_modname="flutter"`。`nm_modname` 就是 ArkTS 侧 `import ... from 'libflutter.so'` 之后拿到的命名空间名。
3. NAPI 运行时随后回调 `Init(env, exports)`（[`library_loader.cpp:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L17)），它做两件事：
   - `napi_define_properties(env, exports, 78, desc)`（[`library_loader.cpp:245`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L245)）；
   - `XComponentAdapter::GetInstance()->Export(env, exports)`（[`library_loader.cpp:246`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L246)，实现于 [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42)，从 exports 上 `napi_get_named_property(OH_NATIVE_XCOMPONENT_OBJ)` 再 `napi_unwrap` 拿 `OH_NativeXComponent*`）。

**`desc[]` 注册了什么**：`napi_property_descriptor desc[]` 从 [`library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) 开始，共 **78 个 `DECLARE_NAPI_FUNCTION`，去重后 77 个函数名**（`nativeSetFontWeightScale` 在 `:160` 与 `:203` 注册了两次，两个条目指向同一个 cpp 符号，属冗余而非功能差异）。第一个是 `nativeInit` → `flutter::OhosMain::NativeInit`（[`library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20)）。其余按用途分组：视口/密度（`nativeUpdateSize`/`nativeUpdateDensity`/`nativeSetViewportMetrics`）、启停（`nativeAttach`/`nativeSpawn`/`nativeSpawnAsync`/`nativeDestroy`/`nativeDestroyAsync`/`nativeRunBundleAndSnapshotFromLibrary`）、消息（`nativeDispatchPlatformMessage` 及其回调、`nativeCleanupMessageData`）、纹理与 PixelMap（`nativeRegisterTexture`/`nativeSetTextureBufferSize`/`nativeGetPixelMap`/`nativeSetExternalNativeImage` 等）、XComponent（`nativeXComponentAttachFlutterEngine`/`nativeXComponentPreDraw`/`nativeXComponentDetachFlutterEngine`）、无障碍（`nativeAccessibilityStateChange`/`nativeAccessibilityOnTap` 等）、以及一批鸿蒙特有的调度开关（`nativeSetDVsyncSwitch`/`nativeAnimationVoting`/`nativeVideoVoting`/`nativePrefetchFramesCfg`/`nativeCheckLTPOSwitchState`/`nativeLTPODispatchHighFrameRate`）。

**`DECLARE_NAPI_FUNCTION` 做了什么**：定义在 [`engine/src/flutter/shell/platform/ohos/napi_common.h:66`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi_common.h#L66)，展开为

```
{ (name), nullptr, (func), nullptr, nullptr, nullptr, napi_default, nullptr }
```

即按位置初始化 `napi_property_descriptor` 的 8 个字段：`utf8name` / `name`(napi_value) / `method` / `getter` / `setter` / `value` / `attributes` / `data`。所以它注册的是一个**方法**（`method` 位非空、`getter`/`setter`/`value` 全空），属性标志取 `napi_default`，`data` 为空。对比同头文件的 `DECLARE_NAPI_PROPERTY`（放 `value` 位，注册值属性）与 `DECLARE_NAPI_STATIC_FUNCTION`（`attributes=napi_static`）。`napi_default` 的具体数值语义来自 SDK 头文件，本树不可得（见 unverifiable），能确认的只有「位置顺序与字段归属」。

**为什么这么设计**：这是 Node-API 的标准模块模式，鸿蒙的 ArkTS 运行时直接支持，因此不需要 JNI 那样的 `RegisterNatives` + 方法签名串（Android 走的是那条路，见 §6）。用 `__attribute__((constructor))` 而不是显式 `napi_module_register` 调用点，是为了让「加载 .so」这一个动作同时完成注册，ArkTS 侧无需任何初始化 API。

**常见误解**：
- 误以为 `nm_modname="flutter"` 决定 ArkTS 侧的 import 路径。实际 ArkTS 写的是 `'libflutter.so'`，`flutter` 是 `.so` 内部注册的模块名，两者不同层。
- 误以为这 78 个函数里含渲染/输入逻辑。这里只是**函数指针表**，每个符号的实现在 `napi/platform_view_ohos_napi.cpp`（3605 行）里，本流程只碰其中 4 个（`nativeAttach`/`nativeSpawn`/`nativeSpawnAsync`/`nativeGetIsSoftwareRenderingEnabled`）。
- 误以为 `desc[]` 是 ArkTS 类型定义的来源。类型声明在 `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:72`，与 cpp 表**各自维护**，两边不一致编译器不会报错（对照表见 §5）。

### 阶段 B：参数传入（ets → cpp，本流程第一大坑）

**做什么**：`FlutterEngine.init`（`engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:145`）在未 attach 时先 `startInitialization(context)`（`.../loader/FlutterLoader.ets:154`）再 `ensureInitializationComplete(dartVmArgs)`（`FlutterEngine.ets:148` → `FlutterLoader.ets:263`）。后者把 shell 参数拼进数组（`--icu-symbol-prefix`、`--icu-native-lib-path`、debug 下 `--enable-checked-mode`、AOT 下 `--aot-shared-library-name` 两次、`--cache-dir-path`、`--resource-cache-max-bytes-threshold`、`--prefetched-default-font-manager`、`--leak-vm=true`，以及条件性的 `--enable-impeller`，见 `FlutterLoader.ets:320`），最后调用 `this.flutterNapi.init(context, shellArgs, kernelPath, appStoragePath, engineCachesPath, costTime)`（`FlutterLoader.ets:328`）。

`FlutterNapi.init` 的形参是 **6 个**（`FlutterNapi.ets:117`：`context, args, bundlePath, appStoragePath, engineCachesPath, initTimeMillis`），但它在 `FlutterNapi.ets:135` 调 `flutter.nativeInit(...)` 时传了 **7 个**——第 7 个是 `deviceInfo.productModel`（`import deviceInfo from '@ohos.deviceInfo'`，`FlutterNapi.ets:20`）。C++ 侧 `OhosMain::Init` 取 `argc = 7`、`napi_value param[7]`（[`ohos_main.cpp:89`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L89)），随后按下表索引取值。

**关键锚点**：`FlutterNapi.ets:117`（签名 6 参）、`FlutterNapi.ets:135`（调用 7 参）、`index.d.ets:72`（类型声明 7 参）、[`ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88)/`:94`（`argc=7` 与 `napi_get_cb_info`）、[`ohos_main.cpp:96-99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L96-L99)（索引 2/3/4/6）、[`ohos_main.cpp:95`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L95)（索引 5）、[`ohos_main.cpp:110`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L110)（索引 1）。

#### ets 传参顺序 vs cpp 取参索引对照表（**最容易出错的地方**）

| 索引 | ets 实参（`FlutterNapi.ets:135-136`） | 声明类型（`index.d.ets:72-80`） | cpp 读取语句 | cpp 落地变量 | 去向 |
|---|---|---|---|---|---|
| `param[0]` | `context`（`common.Context`） | `context: common.Context` | **从未读取**（无任何 `napi_get_*` 作用于 `param[0]`） | — | 丢弃；资源管理走 `OHOSAssetProvider`，见 [`ohos_shell_holder.cpp:514`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L514) |
| `param[1]` | `args`（`Array<string>`） | `args: Array<string>` | `fml::napi::GetArrayString(env, param[1], args)`（[`ohos_main.cpp:110`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L110)） | `std::vector<std::string> args`（已先 `push_back("flutter")`，`:109`） | `CommandLineFromIterators` |
| `param[2]` | `bundlePath`（此处实为 **kernelPath**） | `bundlePath: string` | `fml::napi::GetString(env, param[2], kernelPath)`（`:96`） | `kernelPath` | 仅非 AOT 且 `fml::IsFile` 为真时赋 `settings.application_kernel_asset`（`:121-127`） |
| `param[3]` | `appStoragePath`（`${context.filesDir}/`） | `appStoragePath: string` | `GetString(env, param[3], appStoragePath)`（`:97`） | `appStoragePath` | `DartCallbackCache::SetCachePath`（`:117`） |
| `param[4]` | `engineCachesPath`（`${context.cacheDir}/`） | `engineCachesPath: string` | `GetString(env, param[4], engineCachesPath)`（`:98`） | `engineCachesPath` | `fml::paths::InitializeOhosCachesPath`（`:118`） |
| `param[5]` | `initTimeMillis`（`number`，= `Date.now()-initStartTimestampMillis`） | `initTimeMillis: number` | `napi_get_value_int64(env, param[5], &initTimeMillis)`（`:95`） | `int64_t initTimeMillis` | **只打印**（`:105`），不参与任何决策 |
| `param[6]` | `deviceInfo.productModel`（`string`） | `productModel: string` | `GetString(env, param[6], productModel)`（`:99`） | `productModel` → 静态 `productModel_`（`:100`） | `OhosMain::IsEmulator()`（`:200`），被 [`ohos_external_texture_gl.cpp:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.cpp#L45) 消费 |

由该表可读出三个必须记住的陷阱：

1. **名字与语义错位**：ets 第 3 个形参叫 `bundlePath`，cpp 变量叫 `kernelPath`，而它既不是 HAP 路径也不是资源目录，而是 `.../flutter_assets/kernel_blob.bin` 的绝对路径（debug 下由 `FlutterLoader` 拼出）。release 下它是空串，`kernelPath[0]` 为 `'\0'`，`:121` 的短路判断成立。
2. **`param[5]` 是唯一的数值参数**，用 `napi_get_value_int64`；其余 4 个字符串用 `fml::napi::GetString`（[`engine/src/flutter/fml/platform/ohos/napi_util.cc:24`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/napi_util.cc#L24) 声明）。`initTimeMillis` 读出来只为打日志，属纯诊断字段。
3. **`param[0]` 完全未被读取**。这是与 Android 最直观的差异：Android 的 `FlutterMain::Init` 第 3 个 JNI 参数就是 `jobject context`，用于后续 asset 管理；OHOS 虽同样接收 `common.Context`，但 C++ 侧不看它（代码里没有任何 `param[0]` 的引用）。

**为什么这么设计**：`NativeInit` 是 `OhosMain::NativeInit`（[`ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195)）的一层薄转发，保持 `napi_callback` 签名（`napi_env, napi_callback_info`），而 `Init` 才是真正实现；这样 `SetCachePath` 之前的解析逻辑与 NAPI 解耦，单测可直接调 `OhosMain::NativeInit`（[`napi/platform_view_ohos_napi_unittests.cpp:1918`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi_unittests.cpp#L1918) 的 `NativeInitImpellerSelectsVulkan` 就是这么测的）。

**常见误解**：
- 误以为「ets 6 参 = cpp 6 参」。实际 cpp 是 7，多出的 `productModel` 决定 `IsEmulator()`，进而影响外部纹理路径。
- 误以为 `args` 数组是「用户静态配置」。它由 `FlutterLoader` 在运行时拼装（debug/release 分支差异很大），`FlutterShellArgs.fromWant`（`.../engine/FlutterShellArgs.ets:65`）只在 `FlutterAbility`/`FlutterEntry` 场景把 Want 里的开关（如 `enable-software-rendering`、`enable-impeller`，`:127` 的 `checkArg`）追加进来。
- 误以为「参数错了会报错」。`GetString` 失败只 `LOGE` 不返回错误码（[`ohos_main.cpp:96-99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L96-L99) 的返回值全部被忽略），`argc` 不足时 NAPI 会把缺的参数填成 `undefined`，`GetString` 拿到空串——**静默降级**，这是排障时最先要看日志的原因。

### 阶段 C：`OhosMain::Init` 内部按序做了什么

逐段说明（行号均指 `engine/src/flutter/shell/platform/ohos/ohos_main.cpp`）：

1. **`fml::CommandLineFromIterators`（`:115`）**。`args` 第 0 个元素被硬编码为 `"flutter"`（`:109`），作为 argv0。这一步把 `--foo=bar` 形式的字符串数组解析成 `CommandLine`（`switch`/`option` 两类，[`engine/src/flutter/fml/command_line.h:204`](../../../flutter_ohos/engine/src/flutter/fml/command_line.h#L204)）。
2. **`SettingsFromCommandLine`（`:116`）**。返回 `Settings` 值对象（[`engine/src/flutter/shell/common/switches.cc:227`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L227)），把 `command_line.h` 里声明的开关（实测 67 个 `DEF_SWITCH`）映射到字段：`enable_software_rendering` 来自 `HasOption(EnableSoftwareRendering)`（[`switches.cc:294`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L294)），`enable_impeller` 来自 `GetOptionValue(EnableImpeller)` 且「空值或 `"true"` 即真」（[`switches.cc:433-436`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L433-L436)），`merged_platform_ui_thread` 来自 `--merged-platform-ui-thread=` 的三值解析（[`switches.cc:515-530`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L515-L530)）。注意 `SettingsFromCommandLine` 是**上游通用函数**，OHOS 没有自定义版本，所以它的默认值（如 `merged_platform_ui_thread = kEnabled`，[`common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)）对 OHOS 同样生效。
3. **`DartCallbackCache::SetCachePath(appStoragePath)`（`:117`）**。把 Dart 侧 `PluginUtilities.getCallbackHandle` 落盘目录设到 HAP 的 `filesDir`（实现 [`engine/src/flutter/lib/ui/plugins/callback_cache.cc:35`](../../../flutter_ohos/engine/src/flutter/lib/ui/plugins/callback_cache.cc#L35)）。
4. **`fml::paths::InitializeOhosCachesPath(engineCachesPath)`（`:118`）**。写 `fml::paths` 的进程级 `gCachesPath`（[`engine/src/flutter/fml/platform/ohos/paths_ohos.cc:20`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/paths_ohos.cc#L20)），后续 `GetCachesDirectory()` 用它开目录；未初始化时返回无效 FD，全系统缓存自动关闭。这是 OHOS 特有的（Android 对应 `InitializeAndroidCachesPath`）。
5. **`DartCallbackCache::LoadCacheFromDisk()`（`:119`）**。把上一步目录里的回调缓存读回内存。
6. **kernel 路径判断（`:121-127`）**：
   ```
   if (!flutter::DartVM::IsRunningPrecompiledCode() && kernelPath[0]) { ... fml::IsFile(...) → settings.application_kernel_asset }
   ```
   三重条件：非 AOT（`Dart_IsPrecompiledRuntime()`，[`runtime/dart_vm.cc:176`](../../../flutter_ohos/engine/src/flutter/runtime/dart_vm.cc#L176)）**且** 路径非空 **且** 文件确实存在。任一不满足就保持 `settings.application_kernel_asset` 为空——注意该字段在 [`common/settings.h:147`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L147) 上标着 `// deprecated`，OHOS 仍在用。
7. **task_observer 注入（`:129-141`）**：两个 lambda 分别赋给 `settings.task_observer_add` / `task_observer_remove`（类型见 [`common/settings.h:80-84`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L80-L84)，字段在 `:290-291`）。add 的语义是「在当前线程的 task queue 上挂一个 key→callback 观察者，返回 queue_id」，实现为 `GetCurrentTaskQueueId()` + `MessageLoopTaskQueues::AddTaskObserver`。
8. **`settings.log_message_callback`（`:142-148`）**：把 Dart VM 的日志转到 `LOGW`，注释明确写了「cannot be deleted or blocked」（Dart VM 关键日志）。
9. **渲染后端选择（`:150-169`）**：见阶段 D。
10. **`EnableTracingIfNecessary(settings)`（`:171`）**：失败则打印「Cannot create a FlutterEngine instance in debug mode without Flutter tooling」并 `return nullptr`（`:180`）。OHOS 在 `runtime/ptrace_check.h` 里把 `TRACING_CHECKS_NECESSARY` 定义为 `(FML_OS_IOS || FML_OS_OHOS) && !TARGET_OS_SIMULATOR && DEBUG`（[`ptrace_check.h:13`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.h#L13)），所以**只有 debug 构建才会真正做到检查**；release 下 `inline` 版本直接 `return true`（[`ptrace_check.h:45`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.h#L45) 起）。OHOS 的判定极简：`IsLaunchedByFlutterCLI` 等价于 `vm_settings.enable_checked_mode`（[`runtime/ptrace_check.cc:171`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.cc#L171)），即「命令行里有没有 `--enable-checked-mode`」——而 `FlutterLoader` 只在 `isDebugMode` 时推这个开关（`FlutterLoader.ets:287`），所以「debug 包但被从桌面直接拉起」会在这里被拦下并返回 `nullptr`。
11. **`g_flutter_main.reset(new OhosMain(settings))`（`:183`）**：构造单例（构造函数 `:63` 只存 `settings_` 与空 `observatory_uri_callback_`）。随后 `napi_create_int64(env, 0, &result)`（`:190`）返回 0，ets 侧以 `code == 0` 置 `hasInit`（`FlutterNapi.ets:137`）。**返回 0 是唯一的成功信号**，失败路径返回的是 `nullptr`（`:180`），此时 ets 的 `code` 为 `null`，`null == 0` 为 false，`hasInit` 保持 false。

**为什么 task_observer 必须由宿主注入**（本节重点）：

- `Settings::task_observer_add/remove` 是**两个未初始化的 `std::function`**（[`common/settings.h:290-291`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L290-L291)），引擎内部没有默认实现。唯一的消费者是 `UIDartState::AddOrRemoveTaskObserver`（[`engine/src/flutter/lib/ui/ui_dart_state.cc:169`](../../../flutter_ohos/engine/src/flutter/lib/ui/ui_dart_state.cc#L169)）：它在 UI Dart state 构造时调 `add_callback_`，把 `FlushMicrotasksNow` 挂到 **UI task runner 的 task queue** 上；析构时调 `remove_callback_`。
- 该函数拿不到 queue_id 的原因在 fml 的设计：`fml::MessageLoop::GetCurrentTaskQueueId()`（[`engine/src/flutter/fml/message_loop.cc:84`](../../../flutter_ohos/engine/src/flutter/fml/message_loop.cc#L84) 起）读的是**线程局部 TLS** `tls_message_loop`，而这个 TLS 只能由「拥有该线程的一方」初始化。OHOS 上初始化它的是宿主：`OHOSShellHolder` 构造函数里的 `fml::MessageLoop::EnsureInitializedForCurrentThread(platform_loop)`（[`ohos_shell_holder.cpp:216`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L216)），且传入的是 `napi_get_uv_event_loop` 拿到的 **ArkTS 事件循环**（[`napi/platform_view_ohos_napi.cpp:630`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L630)）。引擎不知道这个线程存在，也就不可能自己注册。
- 缺失的后果是双重的：(a) [`ui_dart_state.cc:176`](../../../flutter_ohos/engine/src/flutter/lib/ui/ui_dart_state.cc#L176) 的 `FML_DCHECK(add_callback_ && remove_callback_)` 失败；(b) 即使 DCHECK 在 release 下被编译掉（[`fml/logging.h:125`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L125)），`FlushMicrotasksNow` 也永不注册，Dart 的 microtask（`Future` 链、`scheduleMicrotask`）只能在 Dart API 边界被动冲刷，表现为「`await` 之后迟迟不继续」。
- 因此这段代码在 Android（[`shell/platform/android/flutter_main.cc:169`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L169)）、iOS（[`shell/platform/darwin/ios/framework/Source/FlutterDartProject.mm:61`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject.mm#L61)）、embedder（[`shell/platform/embedder/embedder.cc:2136`](../../../flutter_ohos/engine/src/flutter/shell/platform/embedder/embedder.cc#L2136)）里是**逐字相同**的三份拷贝。它不是 OHOS 特有逻辑，而是「每个 embedder 都必须交的税」；OHOS 的差异只在于 lambda 里多了 `FML_DLOG`。

**常见误解**：
- 误以为 `g_flutter_main.reset(...)` 会「启动引擎」。此时**一行 Dart 代码都没跑**：没有 Shell、没有 isolate、没有 GPU 上下文。它只是把 `Settings` 存起来。
- 误以为 `EnableTracingIfNecessary` 在 release 也生效。`TRACING_CHECKS_NECESSARY` 含 `FLUTTER_RUNTIME_MODE == DEBUG`（[`ptrace_check.h:13-15`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.h#L13-L15)），release 下整个 `ptrace_check.cc` 的 OHOS 段都被 `#if` 掉（[`ptrace_check.cc:152-201`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.cc#L152-L201)）。
- 误以为 `settings.application_kernel_asset` 一定被设上。`kernelPath` 在 release/AOT 下是空串，此时走的是 `BuildRunConfiguration` 里的 `IsolateConfiguration::CreateForAppSnapshot()`（[`ohos_shell_holder.cpp:493`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L493)）。

### 阶段 D：渲染后端选择（[`ohos_main.cpp:150-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150-L169)）—— 必须逐行读

四段代码，语义完全不同：

```cpp
150  if (settings.enable_software_rendering) {
151    FML_CHECK(!settings.enable_impeller) << "...";   // 两开关同真 → 失败
154    settings.ohos_rendering_api = OHOSRenderingAPI::kSoftware;
155  }
156  if (settings.enable_impeller) {
157    settings.ohos_rendering_api = OHOSRenderingAPI::kImpellerVulkan;
158  } else {
159    settings.ohos_rendering_api = OHOSRenderingAPI::kOpenGLES;
160  }
161  switch (settings.ohos_rendering_api) {
162    case OHOSRenderingAPI::kSoftware:
163    case OHOSRenderingAPI::kOpenGLES:
164      settings.enable_impeller = false;  break;
166    case OHOSRenderingAPI::kImpellerVulkan:
167      settings.enable_impeller = true;   break;
169  }
```

**（1）`kSoftware` 在真机路径上不可达（本树实测结论）**。`:156-160` 是一个**独立的 `if/else`，不是 `:150` 那个 `if` 的 `else`**。因此当 `enable_software_rendering=true` 且 `enable_impeller=false` 时，执行序列是 `:154` 赋 `kSoftware` → `:156` 判假 → `:159` **覆盖**为 `kOpenGLES`。全树 `ohos_rendering_api = ` 的赋值点只有 [`common/settings.h:254`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L254)（默认 `kOpenGLES`）与 [`ohos_main.cpp:154/157/159`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L154) 三处，`kSoftware` 只在单测里被直接赋过（如 [`napi/platform_view_ohos_napi_unittests.cpp:868`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi_unittests.cpp#L868)、[`platform_view_ohos_unittests.cpp:84`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L84)）。所以经 `nativeInit` 进入的路径**只能产出 `kOpenGLES` 或 `kImpellerVulkan`**。这是代码字面事实，不是推测；其意图（软件渲染是否已被废弃）记入 open_questions。

**（2）真值表**（`S` = `enable_software_rendering`，`I` = `enable_impeller`，取自命令行）：

| S | I | `:151` FML_CHECK | 最终 `ohos_rendering_api` | 最终 `enable_impeller` | 说明 |
|---|---|---|---|---|---|
| false | false | 不执行 | `kOpenGLES` | false | 默认（Skia GLES） |
| false | true | 不执行 | `kImpellerVulkan` | true | 推了 `--enable-impeller` |
| true | false | 通过 | **`kOpenGLES`**（`:159` 覆盖 `:154`） | false | 「软件渲染」实际不生效 |
| true | true | **失败** | 继续执行 → `:154` 写 `kSoftware` → `:157` 写 `kImpellerVulkan` | true | 见 (3) |

**（3）`:151` 的 `FML_CHECK(!settings.enable_impeller)` 在什么情况下会崩**：当**同时**存在 `--enable-software-rendering` 与 `--enable-impeller` 时。触发组合非常现实：`FlutterLoader` 在 `isEnableImpeller == true && deviceInfo.productModel != "emulator"` 时无条件推 `--enable-impeller`（`FlutterLoader.ets:319-320`，`isEnableImpeller` 由 buildInfo 的 `enable_impeller` tag 决定，`FlutterLoader.ets:164-167`），而应用只要在 Want/ShellArgs 里加 `enable-software-rendering`（`FlutterShellArgs.ets:31-32`）就会两开关同真。**在模拟器上不会崩**（`productModel == "emulator"` 时 impeller 开关不会被推），这是典型的「真机必崩、模拟器正常」。

**（4）OHOS 特有的 `FML_CHECK` 语义偏差（极易误读为「没崩所以没事」）**。`FML_CHECK` 展开为 `kLogFatal` 级日志（[`fml/logging.h:104`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L104)），`~LogMessage` 在 `severity_ >= kLogFatal` 时调 `KillProcess()`（[`fml/logging.cc:271`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L271)）。而 OHOS 分支的 `KillProcess` 只打一条 `HILOG_ERROR("FML KILL PROCESS")` 就**返回**，没有 `abort()`（[`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)；非 OHOS 平台才 `abort()`）。`KillProcess` 的声明也是普通 `void`（[`fml/logging.h:71`](../../../flutter_ohos/engine/src/flutter/fml/logging.h#L71)）而非 `[[noreturn]]`。所以在这个平台上，`:151` 的检查失败**不会终止进程**，代码会继续往下走到 `:154`、`:157`，最终以 `kImpellerVulkan`+`enable_impeller=true` 建 Shell，而 `settings.enable_software_rendering` 仍是 `true`——这个矛盾状态会在下游 `Shell::Shell` 的守卫 `FML_CHECK(!settings.enable_software_rendering || !settings.enable_impeller)`（[`shell.cc:485`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L485)）再撞一次，同样只留日志。**结论：在 OHOS 上这条红线是「日志级」的，不是「崩溃级」的**（该推断只基于源码，无法运行验证，已标 unverifiable）。

**（5）`switch` 对 `enable_impeller` 的**回写**为什么必须存在**：`switch` 是把「枚举」投影回「布尔」——`enable_impeller` 是引擎各处的通用开关（`Settings::enable_impeller`，[`common/settings.h:236`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L236)），而 `ohos_rendering_api` 是 OHOS 私有的三值枚举（[`common/settings.h:26-30`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26-L30)：`kSoftware`、`kOpenGLES`、`kImpellerVulkan`，**完整取值就这三个**）。回写保证二者一致：选了 Vulkan 就必须让引擎认为 impeller 开着，否则 `Rasterizer`/`Engine` 走 Skia 代码路径却拿着 Vulkan context。注意回写是**单向且不可逆**的：若某条路径把 `kSoftware` 写进枚举，`enable_impeller` 会被强制 false，反推不出原来的意图。

**（6）枚举的消费方**（一条链，验证「选择」真的生效）：`PlatformViewOHOS` 构造 → 委托构造函数读 `delegate.OnPlatformViewGetSettings().ohos_rendering_api`（[`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:102`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L102)）→ `CreateOHOSContext`（[`platform_view_ohos.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L69)）按三值分别造 `OHOSContext`/`OhosContextGLSkia`/`OHOSContextVulkanImpeller` → `OhosSurfaceFactoryImpl::CreateSurface`（[`platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51)）按三值造 `OHOSSurfaceSoftware`/`OhosSurfaceGLSkia`/`OHOSSurfaceVulkanImpeller`。这条链的细节属 FLOW-06。

**常见误解**：
- 误以为 `--enable-software-rendering` 在 OHOS 能切到软件渲染。按本树代码，它只改 `settings.enable_software_rendering` 这个布尔，枚举被覆盖回 `kOpenGLES`。
- 误以为 `PlatformViewOHOS` 的那个 `bool use_software_rendering` 形参（[`platform_view_ohos.cpp:95`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L95)，由 [`ohos_shell_holder.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L195) 传入）在起作用。委托构造函数体（`:96-105`）只把 `ohos_rendering_api` 等传给 `CreateOHOSContext`，**该形参未被使用**（全树仅 `.cpp:95` 与 `.h:63` 两处出现）。
- 误以为 impeller 后端可用 `--impeller-backend` 换成 GLES。OHOS 的 `switch` 只认三值，`kImpellerVulkan` 是唯一 impeller 分支，`requested_rendering_backend` 在 OHOS 侧无消费点（Android 才有，见 §6）。

### 阶段 E：`nativeAttach` —— 第一个 Shell 诞生（`OHOSShellHolder` 构造函数）

**做什么**：`nativeAttach`（[`napi/platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610)）收 1 个参数（ets 传 `this`，`FlutterNapi.ets:166`），做四件事：

1. `std::make_shared<PlatformViewOHOSNapi>(env)` + `napi_create_reference(argv[0], 1, &ref_napi_obj_)`（`:626-627`）——把 ArkTS 对象钉住，后续所有回调都靠这个引用回到 JS。
2. `napi_get_uv_event_loop(env, &platform_loop)`（`:630`）——**取出 ArkTS 线程自己的 uv 事件循环**，这是整条线程模型的根。
3. `OhosMain::Get().GetSettings()`（`:640`）——取阶段 C 存下的 `Settings`；若 `nativeInit` 没成功，这里 `FML_CHECK(g_flutter_main)`（[`ohos_main.cpp:72`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L72)）失败。
4. `std::make_unique<OHOSShellHolder>(settings, napi_facade, platform_loop)`，成功则把裸指针 `reinterpret_cast<int64_t>` 交给 ets 当句柄（`:646-647`）；失败返回 `0`（`:651-655`）——**0 是唯一的无效句柄值**，所有 `native*` 函数都用 `OHOS_SHELL_HOLDER` 宏（[`platform_view_ohos_napi.cpp:40`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L40)：`reinterpret_cast<OHOSShellHolder*>(shell_holder)`）把这个 int64 还原成指针。

`OHOSShellHolder` 构造函数（[`ohos_shell_holder.cpp:152`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L152)）是**整条流程最密的一段**，按序：

- **线程标签**：`static size_t thread_host_count = 1` 递增（`:158-159`），生成 `"1"`、`"2"`…，用于 `MakeThreadName(label, type)` 拼出 `1.ui`/`1.raster`/`1.io`（[`common/thread_host.cc:15-30`](../../../flutter_ohos/engine/src/flutter/shell/common/thread_host.cc#L15-L30)）。
- **线程掩码**：`mask = kRaster | kIo`，仅当 `merged_platform_ui_thread != kEnabled` 时再加 `kUi`（`:161-165`）。**默认 `kEnabled`（[`common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)），所以 OHOS 默认不建独立 UI 线程**。
- **线程配置**：`ThreadHostConfig(thread_label, mask, OHOSPlatformThreadConfigSetter)`（`:167-168`），UI `kDisplay`、Raster `kRaster`、IO `kNormal`（`:169-181`）。`OHOSPlatformThreadConfigSetter`（`:32`）在设线程名之后调 `OH_QoS_SetThreadQoS`：`kBackground→QOS_BACKGROUND`、`kDisplay/kRaster→QOS_USER_INTERACTIVE`、其余 `QOS_DEFAULT`——这是鸿蒙特有的 QoS 接入。
- **`thread_host_ = std::make_shared<ThreadHost>(host_config)`（`:182`）**：`ThreadHost` 构造函数按 mask 逐个 `CreateThread`（[`common/thread_host.cc:79-103`](../../../flutter_ohos/engine/src/flutter/shell/common/thread_host.cc#L79-L103)，其中 `kPlatform` 分支不会被触发，因为 mask 里没有 `kPlatform`）。
- **平台线程 = 当前线程**：`fml::MessageLoop::EnsureInitializedForCurrentThread(platform_loop)`（`:216`），紧接着 `platform_runner = fml::MessageLoop::GetCurrent().GetTaskRunner()`（`:220-221`）。带 `platform_loop` 的重载走 `MessageLoopOhos(void* platform_loop)`（[`fml/platform/ohos/message_loop_ohos.cc:38`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L38)），在 ArkTS 的 uv loop 上 `uv_async_init`（`:48-52`，注释写明 API12 之后不允许 `uv_poll`），并另起 `timerhandle_thread_` 跑 `TimerFdWatcher`——**这意味着 OHOS 的 platform 线程不是一个自旋的 Flutter 消息循环，而是寄居在 ArkTS 事件循环上**。
- **UI runner 归并**：`if (merged == kEnabled) ui_runner = platform_runner; else ui_runner = thread_host_->ui_thread->GetTaskRunner()`（`:223-228`）。默认分支下 UI 即 Platform。
- **`TaskRunners task_runners(label, platform, raster, ui, io)`（`:231`）**：注意构造参数顺序是 `label/platform/raster/ui/io`（[`common/task_runners.h:17-21`](../../../flutter_ohos/engine/src/flutter/common/task_runners.h#L17-L21)），而**不是** `platform/ui/raster/io`——写错顺序不会有编译错误（全是 `RefPtr<TaskRunner>`）。
- **`napi_facade_->SetPlatformTaskRunner(platform_runner)`（`:258`）**：把 platform runner 存进 NAPI facade（实现 [`napi/platform_view_ohos_napi.cpp:2101`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2101)），供消息回传时切线程。
- **`Shell::Create(...)`（`:261`）**：见阶段 F。
- **建完之后**：`GetDartVM()->GetConcurrentMessageLoop()->PostTaskToAllWorkers(setpriority 1)`（`:269-274`）、`RegisterImageDecoder(OHOSImageGenerator::MakeFromData)`（`:276-284`，注释说明鸿蒙 PixelMap 支持硬解，优先级 1 表示硬解优先）。
- **HiCollie watchdog**：非 debug 且 `merged_platform_ui_thread == kDisabled` 时才在 UI runner 上注册（`:238-256`），默认合并模式下显式跳过并打 WARNING——注释解释 HiCollie 会把 `BUSSINESS_THREAD_BLOCK` 归因到注册线程，且拒绝 platform 线程。

**为什么这么设计**：把「当前线程」当 platform thread 是 iOS/Android/OHOS 一致的做法（[`android_shell_holder.cc:136`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L136) 的 `EnsureInitializedForCurrentThread()` 无参版；OHOS 这里带 uv loop 参数是差异点）。差别在于鸿蒙的 UI 事件循环由 ArkTS 运行时持有，Flutter 不能自己起一个 `ALooper` 或 `CFRunLoop`，只能挂上去。

**常见误解**：
- 误以为 OHOS 有 4 条线程。默认配置下只有 **3 条**：platform(=ui, ArkTS 线程) + raster + io；`thread_host_->ui_thread` 是 `nullptr`。
- 误以为 `nativeAttach` 可以调多次建多个 Shell。ets 侧靠 `if (this.nativeShellHolderId == null)`（`FlutterNapi.ets:165`）避免重复；但 C++ 侧不拦，重复调用会**泄漏**前一个 holder（裸指针直接丢弃）。
- 误以为 `napi_get_uv_event_loop` 失败会中止。失败只 `FML_DLOG(ERROR)`（[`platform_view_ohos_napi.cpp:631-633`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L631-L633)），`platform_loop` 保持 `nullptr`，于是 `MessageLoopOhos` 走 `else` 分支（[`message_loop_ohos.cc:57-62`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L57-L62)）自建 uv loop——**能跑，但和 ArkTS 事件循环断开**，输入/回调的线程假设随即不成立。

### 阶段 F：`Shell::Create` / `CreateWithSnapshot` / `CreateShellOnPlatformThread` 的分工

| 函数 | 位置 | 职责 | 是否阻塞 |
|---|---|---|---|
| `Shell::Create` | [`engine/src/flutter/shell/common/shell.cc:179`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L179) | 对外入口。`PerformInitializationTasks(settings)`（`:187`，初始化 tracing）→ `InferVmInitDataFromSettings` 拿到 `DartVMRef` + isolate snapshot（`:191`）→ 建 `ResourceCacheLimitCalculator` → 转发给 `CreateWithSnapshot` | 是（同步等 latch） |
| `Shell::CreateWithSnapshot` | [`shell.cc:408`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L408) | **线程切换层**。建 `fml::AutoResetWaitableEvent latch`（`:426`）→ `RunNowOrPostTask(task_runners.GetPlatformTaskRunner(), ...)`（`:437`）→ lambda 里调 `CreateShellOnPlatformThread`（`:452`）后 `latch.Signal()`（`:464`）→ 本线程 `latch.Wait()`（`:466`） | 是：若调用方不在 platform 线程，就阻塞在 `Wait()` |
| `Shell::CreateShellOnPlatformThread` | [`shell.cc:209`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L209) | **真正装配**。校验 `task_runners.IsValid()`；`new Shell(...)`；**在 platform 线程上**跑 `on_create_platform_view`（`:232`）；用 `RunNowOrPostTask(raster)` 建 `Rasterizer` 并 `SetImpellerContext`（`:252-263`）；再排一个 raster 任务做 `SetupImpellerContext`（`:273-292`）；`platform_view->CreateVSyncWaiter()`（`:296`，`vsync_waiter` 为 null 则返回 null）；`RunNowOrPostTask(io)` 建 `ShellIOManager` + `CreateResourceContext`（`:315-349`）；`RunNowOrPostTask(ui)` 建 `Engine`+`Animator`（`:358-393`）；最后 `shell->Setup(platform_view, engine, rasterizer, io_manager)`（`:396`） | 是：内部多处 `.get()` 等待各线程 future |
| `Shell::Spawn` | [`shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637) | 派生新 Shell（阶段 G） | 是 |

`Shell::Shell` 构造函数里还有一条硬约束：`FML_DCHECK(task_runners_.GetPlatformTaskRunner()->RunsTasksOnCurrentThread())`（[`shell.cc:497`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L497)）——**Shell 对象必须在 platform 线程上构造**，这正是 `CreateWithSnapshot` 必须切线程的原因。

**为什么这么设计**：引擎各子系统有明确的线程亲和性（platform 建 view、raster 建 GPU 上下文、io 建 unref queue、ui 建 Engine/Animator），而调用 `Shell::Create` 的 embedder 可能站在任意线程。`RunNowOrPostTask`（[`fml/task_runner.cc:56`](../../../flutter_ohos/engine/src/flutter/fml/task_runner.cc#L56)：已在目标线程则**内联执行**，否则 `PostTask`）+ latch 是「就地或投递」的通用解法，代价是阻塞等待。

**常见误解**：
- 误以为 `Shell::Create` 会启动 Dart isolate。它只装配，`RunEngine` 才跑 Dart——而 `Create` 路径**不调** `RunEngine`，是随后的 `OHOSShellHolder::Launch` 里 `shell_->RunEngine(...)`（[`ohos_shell_holder.cpp:456`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L456)）才启动。但 `Shell::Spawn` 路径在 [`shell.cc:687`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L687) **会**调 `RunEngine`——这是两条路径最容易混的地方。
- 误以为 `CreateWithSnapshot` 总能成功。`FML_DCHECK(task_runners_.IsValid())` + `callbacks_valid` 检查（`:427-430`）任一不满足直接 `return nullptr`。

### 阶段 G：`nativeSpawn` vs `nativeSpawnAsync`（同步/异步、线程要求、返回值语义）

两者**参数完全相同**（6 个，ets 侧 `FlutterNapi.ets:445` 与 `:470` 传的是同一组）：

| 索引 | 含义 | 消费点 |
|---|---|---|
| `args[0]` | 父 shell holder 的 int64 | 宏 `OHOS_SHELL_HOLDER`（[`napi/platform_view_ohos_napi.cpp:40`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L40)）还原为父 `OHOSShellHolder*` |
| `args[1]` | `entrypoint`（Dart 入口函数名） | `BuildRunConfiguration` → `config.SetEntrypoint` |
| `args[2]` | `libraryUrl`（Dart 库 URI） | `config.SetEntrypointAndLibrary` |
| `args[3]` | `initial_route` | `Shell::Spawn` 第 2 参 |
| `args[4]` | `entrypoint_args`（`Array<string>`） | `config.SetEntrypointArgs` |
| `args[5]` | `flutterNapi`（ArkTS 对象） | `napi_create_reference(..., 1, &ref_napi_obj_)` |

差异矩阵：

| 维度 | `nativeSpawn`（`:755`） | `nativeSpawnAsync`（`:3442`） |
|---|---|---|
| 返回 | `napi_value` int64（holder 裸指针）；失败 `nullptr` | `napi_value` **Promise**；失败时 `RejectDeferredWithUndefined`，成功后 resolve 成 int64 |
| 执行线程 | **调用者线程**，即 ArkTS/JS 线程；而 JS 线程此时就是 platform 线程 | execute 阶段在 **NAPI worker 线程**（`napi_create_async_work`，`:3509`）；complete 阶段回 JS 线程 |
| QoS | 无 | `napi_queue_async_work_with_qos(..., napi_qos_user_initiated)`（`:3512`） |
| 内部调用 | `OHOS_SHELL_HOLDER->Spawn(...)`（`:809`） | `OHOS_SHELL_HOLDER->SpawnAsync(...)`（`:3408`，在 `SpawnAsyncExecuteWork` 里） |
| 失败语义 | 返回 `nullptr`（ets 侧 `nativeShellHolderId = null`） | reject（ets 侧 `.then` 不执行，promise 泄漏给调用方处理） |
| ets 包装 | `spawn()`（`FlutterNapi.ets:436`） | `spawnAsync()`（`:462`），返回 `Promise<FlutterNapi>` |

**线程约束讲清楚**（[`ohos_shell_holder.cpp:349`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L349) 的注释是钥匙）：

```
349  // SpawnAsync is invoked on a worker thread so that the latch-based wait
350  // happens off the platform thread. The subsequent call chain
351  // Spawn -> CreateWithSnapshot -> CreateShellOnPlatformThread internally
352  // blocks on the parent engine's UI task runner to drain pending work;
353  // draining that queue here first avoids pinning the platform thread on a
354  // long UI-thread wait during shell spawn.
```

逐句翻译成机制：

1. `SpawnAsync` 开头自己先做一次 drain：`fml::AutoResetWaitableEvent ui_latch`（`:355`）+ `RunNowOrPostTask(shell_->GetTaskRunners().GetUITaskRunner(), [&ui_latch]{ ui_latch.Signal(); })`（`:356-357`）+ `ui_latch.Wait()`（`:358`）。这一步把「父 Shell 的 UI 队列空转一圈」当作屏障，`RunNowOrPostTask` 在「已在 UI 线程」时会内联，所以不会自锁。
2. 然后才 `return Spawn(...)`（`:360`）→ 进 `CreateWithSnapshot`，它会把 `CreateShellOnPlatformThread` **投递到 platform task runner** 并 `latch.Wait()`。
3. 关键：**新的 Shell 复用父 Shell 的 `task_runners_`**（`Shell::Spawn` 把 `task_runners_` 传给 `CreateWithSnapshot`），所以新 Shell 的 UI 任务排到**父引擎的 UI 线程**上。若此时调用方正占着 platform 线程并阻塞等待 UI 队列，而 UI 队列里又有需要 platform 线程配合的活，就会互等——注释说的「pinning the platform thread」。
4. 因此异步版本的设计意图是：**把「等 UI 队列 + 等 platform 队列」这件事整体挪到 worker 线程**，让 ArkTS 线程（platform）保持可响应。前置 drain（第 1 步）确保等的时候队列已经通畅，缩短等待。
5. 反过来说，**同步 `nativeSpawn` 是允许占用 platform 线程的**：因为 `CreateWithSnapshot` 的 `RunNowOrPostTask(platform_runner, ...)` 在「已在 platform 线程」时**内联执行**（[`fml/task_runner.cc:59-61`](../../../flutter_ohos/engine/src/flutter/fml/task_runner.cc#L59-L61)），压根不投递、不等 platform，只等 raster/io/ui 三条别的线程——不会自锁。这就是为什么 `nativeSpawn` 能同步返回，而它要求**必须在 platform 线程调用**（ets 侧在 ArkTS 主线程调，天然满足）。

**返回值语义的三个坑**：
- `release()` 转移所有权（[`napi/platform_view_ohos_napi.cpp:820`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L820)）：返回的 int64 一旦被 ArkTS 侧丢弃，那个 `OHOSShellHolder`（连同 `Shell`、`thread_host_`）**永久泄漏**，因为 C++ 侧没有任何注册表能找回它。唯一的回收路径是 `nativeDestroy`（`:1377` 的 `delete OHOS_SHELL_HOLDER`）或 `nativeDestroyAsync`。
- `nativeDestroy` 在 `delete` 前先 `WaitRasterTasksFinished()`（`:1376`），后者用同样的 latch 手法在 raster runner 上做屏障（[`ohos_shell_holder.cpp:813-820`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L813-L820)）——因为 `~Shell` 会 `std::move(rasterizer_)`，此时若有 raster 任务在跑就是 UAF。
- `nativeSpawnAsync` 的 reject 值是 `undefined`（`RejectDeferredWithUndefined`，`:3369`），不是 `Error`。ets 的 `.then` 拿不到原因，只能靠日志。

**常见误解**：
- 误以为 `nativeSpawnAsync` 是「多线程并行建 Shell」。它只是把阻塞搬走；真正装配仍在 platform 线程（`CreateShellOnPlatformThread`）。
- 误以为异步版可以在任意线程调。`napi_create_async_work` 本身必须在 JS 线程调（NAPI 约束），只是 execute 回调换线程。
- 误以为 `nativeSpawn` 里的 `shell_holder` 是「新 holder 的 id」。它是**父** holder 的 id，新 id 由 `spawned_shell_holder.release()` 生成（`:820`）。

### 阶段 H：`OHOSShellHolder::Spawn` → `Shell::Spawn`（派生 Shell 的全链）

`OHOSShellHolder::Spawn`（[`ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364)）做五件事：

1. **守卫**：`if (!IsValid()) { FML_LOG(ERROR) << "A new Shell can only be spawned if the current Shell is properly constructed"; return nullptr; }`（`:371-375`）。`IsValid()` 就是 `shell_ != nullptr`（`:334`）。
2. **复用父的 GPU context**：从父 `platform_view_` 取 `GetOHOSContext()`（`:379-380`）。这是「同进程多引擎共享一个 GL/Vulkan 上下文」的关键，也是 FLOW-06 的入口。
3. **两个创建回调**：`on_create_platform_view` 用**父的 `ohos_context`** 造 `PlatformViewOHOS`（`:385-398`，注意 lambda 捕获 `ohos_context`、`napi_facade`，`weak_platform_view` 按引用回写）；`on_create_rasterizer` 直接 `make_unique<Rasterizer>(shell)`（`:400-402`）。
4. **`BuildRunConfiguration(entrypoint, libraryUrl, entrypoint_args)`（`:404`，实现 `:484`）**：AOT 下 `IsolateConfiguration::CreateForAppSnapshot()`（`:493`）；非 AOT 下 `fml::FileMapping::CreateReadOnly(settings.application_kernel_asset)`，读不到就 `return std::nullopt` → `Spawn` 也返回 `nullptr`（`:405-409`）。随后 `OhosVsyncVotingMgr::GetInstance()->SetAssetProvider(...)`（`:507-511`，vsync 投票配置，属 FLOW-07）、`config.AddAssetResolver(asset_provider_->Clone())`（`:514`）、按需 `SetEntrypoint`/`SetEntrypointAndLibrary`/`SetEntrypointArgs`（`:517-527`）。
5. **`shell_->Spawn(config, initial_route, on_create_platform_view, on_create_rasterizer)`（`:408`）** 然后包成新的 `OHOSShellHolder`（`:411-413`，注意传入**同一个** `thread_host_` 与 `asset_provider_->Clone()`）。

`Shell::Spawn`（[`shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637)）内部：
- `FML_DCHECK(task_runners_.IsValid())`；
- **`merged_platform_ui_thread == kMergeAfterLaunch` 直接 `return nullptr`**（`:644-651`），理由写在注释里：该模式下 UI runner 会被搬到 platform 线程，共享 task runners 的多个引擎会死锁；
- 从 `GetIsGpuDisabledSyncSwitch()` 读 `is_gpu_disabled`（`:653-661`，本树便于比较的是它用 `Execute` 的 `SetIfTrue/SetIfFalse` 双分支）；
- `CreateWithSnapshot(PlatformData{}, task_runners_, rasterizer_->GetRasterThreadMerger(), io_manager_, resource_cache_limit_calculator_, GetSettings(), vm_, vm_->GetVMData()->GetIsolateSnapshot(), ...)`——**复用父的 raster thread merger / io manager / 资源缓存计算器 / DartVMRef**，最后一项 `on_create_engine` 是 `engine->Spawn(...)` 的转发 lambda（`:668-685`）；
- **`result->RunEngine(std::move(run_configuration))`（`:687`）**——派生路径会自动启动 Dart，与 `Create` 路径不同。

**为什么这么设计**：spawn 的语义是「同 OS 进程内的第二个 Flutter 实例」，共享 VM、GPU 上下文、线程池、资源缓存，只隔离 isolate 与渲染目标。这解释了为什么 `OHOSShellHolder` 的**第一个**构造函数（`:152`，建线程与 `Shell::Create`）和**第二个**构造函数（`:296`，只接管现成的 `shell` + 共享 `thread_host`）要分开——前者是"根引擎"，后者是"派生引擎"。

**常见误解**：
- 误以为 spawn 会创建新线程。`thread_host_` 直接复制父的 `shared_ptr`（`:412`），派生引擎**没有自己的 raster/io 线程**。
- 误以为 spawn 会重新初始化 Dart VM。`vm_` 成员（已 move）直接传给 `CreateWithSnapshot`，`CreateWithSnapshot` 里 `InferVmInitDataFromSettings` 不再执行。
- 误以为 `BuildRunConfiguration` 失败会抛异常。返回 `std::optional`，失败路径是 `std::nullopt` → `nullptr`。

### 阶段 I：`g_flutter_main` 单例的生命周期与多引擎

- 定义：`static std::unique_ptr<OhosMain> g_flutter_main;`（[`ohos_main.cpp:68`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L68)），**文件级 static，进程生命周期，无显式销毁**。
- 写入：只有一处 `g_flutter_main.reset(new OhosMain(settings))`（[`ohos_main.cpp:183`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L183)）。
- 读取：`OhosMain::Get()`（`:71`，带 `FML_CHECK(g_flutter_main)` 守卫），调用点三处：`nativeAttach`（[`napi/platform_view_ohos_napi.cpp:640`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L640)）、`nativeGetIsSoftwareRenderingEnabled`（`:1336`）、以及外部纹理的 `IsEmulator()`（[`ohos_main.cpp:200`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L200)，被 [`ohos_external_texture_gl.cpp:45`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.cpp#L45) 调）。
- **谁 reset 它**：只有 `OhosMain::Init`。它**从不被置回 null**，所以一个进程里第一次 `nativeInit` 之后 `Get()` 永久有效。
- **多引擎会不会冲突**：不会走「二次 reset」这条路，因为三重闸门把 `Init` 卡死成「一次性」：
  1. ets `FlutterNapi.hasInit`（`FlutterNapi.ets:59` 声明，`:123` 早退并打 `"the engine has init"`）；
  2. `FlutterLoader.initialized`（`FlutterLoader.ets:264` 早退）；
  3. `FlutterEngineGroup.checkLoader` 只在 `!loader.initialized` 时才 `startInitialization + ensureInitializationComplete`（`FlutterEngineGroup.ets:52-58`）。
  所以进程内第 2 个及以后的引擎**必然**走 `spawn`/`spawnAsync` 路径，共享 `g_flutter_main` 里的同一份 `Settings`（`OHOSShellHolder` 拷贝 `OhosMain::Get().GetSettings()`，[`napi/platform_view_ohos_napi.cpp:640`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L640)）。
- **真正的隐患**：如果 ArkTS 侧绕过上述闸门、带着**不同**参数第二次调 `nativeInit`，`g_flutter_main.reset` 会用新 `Settings` 覆盖旧对象，而**已存在的 `OHOSShellHolder` 各自持有一份 `const Settings settings_` 拷贝**（[`ohos_shell_holder.h:120`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L120)），于是新旧引擎会出现「同一进程、两套渲染后端/两套缓存路径」的割裂状态。本树没有防这条路径的机制。
- **FLOW-05 的多引擎预热点评**：`FlutterEnginePreload.preloadEngine`（`.../engine/FlutterEnginePreload.ets:36`）也是先 `if (!loader.initialized)` 再 init（`:44-47`），因此预热与正常启动共用同一次 `nativeInit`；预热产出的 `FlutterNapi` 交给 `preSpawn`/`nextSpawnNapi`（`FlutterNapi.ets:488-502`）复用。**结论：单例本身不是多引擎的瓶颈，瓶颈在 `Settings` 只有一份——即「一个进程只能有一种渲染后端与一套缓存路径」**，这与 Android（`FlutterMain::Get()` 同类单例）一致，不是 OHOS 独有缺陷。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `init(` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117` | ets | `FlutterNapi.init` 签名，形参 6 个 |
| 2 | `flutter.nativeInit` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:135` | ets | 实参 7 个，第 7 个是 `deviceInfo.productModel` |
| 3 | `nativeInit` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:72` | ets | NAPI 类型声明，7 参（与 cpp 取参索引对照） |
| 4 | `ensureInitializationComplete` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/loader/FlutterLoader.ets:263` | ets | 拼装 shellArgs 的唯一入口 |
| 5 | `--enable-impeller` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/loader/FlutterLoader.ets:320` | ets | 非 emulator 且 buildInfo tag 为真才推 |
| 6 | `this.flutterNapi.init(` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/loader/FlutterLoader.ets:328` | ets | 6 实参跨语言调用点 |
| 7 | `nativeAttach` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:166` | ets | 取 shell holder id（0 表示失败） |
| 8 | `spawn(` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:436` | ets | 同步派生的 ArkTS 包装 |
| 9 | `nativeSpawn` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:445` | ets | 6 实参，返回 int64 |
| 10 | `nativeSpawnAsync` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:470` | ets | 6 实参，返回 Promise |
| 11 | `checkLoader` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineGroup.ets:52` | ets | 多引擎共用一次 init 的闸门 |
| 12 | `napi_property_descriptor desc[]` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) | cpp | 78 个条目的 NAPI 导出表起点 |
| 13 | `OhosMain::NativeInit` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20) | cpp | 表中第一个注册项 `nativeInit` |
| 14 | `DECLARE_NAPI_FUNCTION` | [`engine/src/flutter/shell/platform/ohos/napi_common.h:66`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi_common.h#L66) | cpp | 展开为 8 字段聚合初始化，填 `method` 位 |
| 15 | `napi_define_properties` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:245`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L245) | cpp | 把 desc[] 挂到 exports 上 |
| 16 | `napi_module flutterModule` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:256`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L256) | cpp | `nm_modname="flutter"`、`nm_register_func=Init` |
| 17 | `RegisterEntryModule` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:266`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L266) | cpp | `__attribute__((constructor))` 触发模块注册 |
| 18 | `OhosMain::Init` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88) | cpp | NAPI 初始化入口，`argc=7` |
| 19 | `napi_get_cb_info` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:94`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L94) | cpp | 一次性取 7 个参数到 `param[7]` |
| 20 | `CommandLineFromIterators` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:115`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L115) | cpp | argv0 硬编码为 `"flutter"` |
| 21 | `SettingsFromCommandLine` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L116) | cpp | 上游通用函数，OHOS 无定制版本 |
| 22 | `DartCallbackCache::SetCachePath` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:117`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L117) | cpp | 回调缓存目录 = `appStoragePath` |
| 23 | `InitializeOhosCachesPath` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:118`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L118) | cpp | OHOS 特有的 caches 路径登记 |
| 24 | `IsRunningPrecompiledCode` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:121`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L121) | cpp | kernel 路径判定的第一重条件 |
| 25 | `task_observer_add` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:129`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L129) | cpp | 宿主注入的 microtask 观察者 |
| 26 | `FML_CHECK` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:151`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L151) | cpp | 软件渲染 + Impeller 同真时的红线 |
| 27 | `ohos_rendering_api` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L161) | cpp | switch 回写 `enable_impeller` |
| 28 | `EnableTracingIfNecessary` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:171`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L171) | cpp | 仅 debug 构建真正生效 |
| 29 | `g_flutter_main.reset` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:183`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L183) | cpp | 唯一写入单例的位置 |
| 30 | `g_flutter_main` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:68`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L68) | cpp | 文件级 static 单例定义 |
| 31 | `OHOSRenderingAPI` | [`engine/src/flutter/common/settings.h:26`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26) | cpp | 三值枚举定义：kSoftware/kOpenGLES/kImpellerVulkan |
| 32 | `ohos_rendering_api` | [`engine/src/flutter/common/settings.h:254`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L254) | cpp | 字段默认 `kOpenGLES` |
| 33 | `task_observer_add` | [`engine/src/flutter/common/settings.h:290`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L290) | cpp | 无默认实现的 `std::function`，必须宿主注入 |
| 34 | `merged_platform_ui_thread` | [`engine/src/flutter/common/settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388) | cpp | 默认 `kEnabled`，决定 OHOS 只有 3 线程 |
| 35 | `InitializeOhosCachesPath` | [`engine/src/flutter/fml/platform/ohos/paths_ohos.cc:20`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/paths_ohos.cc#L20) | cpp | 写进程级 `gCachesPath` |
| 36 | `EnableTracingIfNecessary` | [`engine/src/flutter/runtime/ptrace_check.h:45`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.h#L45) | cpp | `TRACING_CHECKS_NECESSARY` 的 inline 版本 |
| 37 | `nativeAttach` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610) | cpp | 建第一个 OHOSShellHolder |
| 38 | `OhosMain::Get` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:640`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L640) | cpp | 从单例取 Settings 交给 holder |
| 39 | `nativeSpawn` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:755`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L755) | cpp | 同步派生，6 参，返回裸指针 int64 |
| 40 | `OHOS_SHELL_HOLDER->Spawn` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:809`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L809) | cpp | int64→指针宏 + 同步 Spawn |
| 41 | `nativeGetIsSoftwareRenderingEnabled` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1329`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1329) | cpp | 唯一对外暴露软件渲染布尔值的出口 |
| 42 | `SpawnAsyncExecuteWork` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3404`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3404) | cpp | 在 NAPI worker 线程执行派生 |
| 43 | `nativeSpawnAsync` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3442`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3442) | cpp | 异步派生，返回 Promise |
| 44 | `napi_create_async_work` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3509`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3509) | cpp | 异步工作项 + `qos_user_initiated` 入队 |
| 45 | `OHOSShellHolder::OHOSShellHolder` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:152`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L152) | cpp | 根引擎构造：建线程 + `Shell::Create` |
| 46 | `ThreadHostConfig` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:167`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L167) | cpp | mask=kRaster\|kIo（默认不含 kUi） |
| 47 | `EnsureInitializedForCurrentThread` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:216`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L216) | cpp | 把 ArkTS 线程定为 platform 线程并挂 uv loop |
| 48 | `TaskRunners` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:231`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L231) | cpp | 注意顺序 label/platform/raster/ui/io |
| 49 | `Shell::Create` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:261`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L261) | cpp | 根引擎装配入口 |
| 50 | `OHOSShellHolder::SpawnAsync` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:343`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L343) | cpp | 先 drain 父 UI 队列再 Spawn |
| 51 | `worker thread` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:349`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L349) | cpp | 线程约束的唯一书面依据（注释） |
| 52 | `OHOSShellHolder::Spawn` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) | cpp | 派生 Shell 的宿主侧装配 |
| 53 | `shell_->Spawn` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:408`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L408) | cpp | 进入通用 Shell::Spawn |
| 54 | `Shell::Create` | [`engine/src/flutter/shell/common/shell.cc:179`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L179) | cpp | 对外入口，转发 CreateWithSnapshot |
| 55 | `CreateShellOnPlatformThread` | [`engine/src/flutter/shell/common/shell.cc:209`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L209) | cpp | 在 platform 线程真正装配四个子系统 |
| 56 | `CreateWithSnapshot` | [`engine/src/flutter/shell/common/shell.cc:408`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L408) | cpp | 线程切换层 + latch 等待 |
| 57 | `latch.Wait` | [`engine/src/flutter/shell/common/shell.cc:466`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L466) | cpp | 非 platform 线程调用时在此阻塞 |
| 58 | `enable_software_rendering` | [`engine/src/flutter/shell/common/shell.cc:485`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L485) | cpp | Shell 构造的二次守卫（与 impeller 互斥） |
| 59 | `Shell::Spawn` | [`engine/src/flutter/shell/common/shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637) | cpp | 本流程出口；`kMergeAfterLaunch` 直接返回 null |
| 60 | `RunEngine` | [`engine/src/flutter/shell/common/shell.cc:687`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L687) | cpp | 派生路径自动启动 Dart（Create 路径不调） |
| 61 | `CreateSurface` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51) | cpp | 三值枚举 → 三种 OHOSSurface |
| 62 | `CreateOHOSContext` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L69) | cpp | 三值枚举 → 三种 OHOSContext |
| 63 | `ohos_rendering_api` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:102`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L102) | cpp | 枚举的唯一消费点（经 delegate 取 Settings） |
| 64 | `PlatformMessageHandlerOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) | cpp | H-INIT-TO-CHANNEL 的下游落点 |
| 65 | `library_loader.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:98`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L98) | gn | NAPI 注册单元被编进 libflutter.so |
| 66 | `ohos_main.cpp` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:118`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L118) | gn | 初始化单元被编进 libflutter.so |
| 67 | `FlutterMain::Init` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:89`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L89) | cpp | 对照组：Android 的等价入口（JNI，8 参） |
| 68 | `AndroidRenderingAPI` | [`engine/src/flutter/shell/platform/android/android_rendering_selector.h:11`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_rendering_selector.h#L11) | cpp | 对照组：Android 五值枚举（含 Autoselect） |
| 69 | `AndroidShellHolder::Spawn` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:222`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L222) | cpp | 对照组：Android 只有同步 Spawn |
| 70 | `FLTDefaultSettingsForBundle` | [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject_Internal.h:16`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject_Internal.h#L16) | cpp | 对照组：iOS 无 init 调用，直接返回 Settings 值 |
| 71 | `ThreadHost::Type::kRaster` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L92) | cpp | 对照组：Android 的线程掩码，同样不含 profiler |

## 5. 三语言边界说明（ets ↔ cpp 成对）

本流程**必然**跨 ArkTS：入口是 `.ets`，落点是 `.cpp`，中间隔着 NAPI 与一份独立维护的 `.d.ets` 类型声明。以下六对是本流程的跨层证据（每对「ArkTS 侧做什么」↔「C++ 侧收什么」）：

| 对 | ArkTS 侧（ets） | C++ 侧（cpp） | 边界物 | 不一致时的表现 |
|---|---|---|---|---|
| ① | `FlutterNapi.init` 6 形参（`FlutterNapi.ets:117`） | `OhosMain::Init` 取 7 个（[`ohos_main.cpp:88-89`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88-L89)） | 第 7 个 `deviceInfo.productModel` 只在 ets 加，cpp 侧 `param[6]` 收 | 少传 → `param[6]` 为 undefined → `GetString` 得空串 → `IsEmulator()` 恒 false |
| ② | `flutter.nativeInit(...)` 7 实参（`FlutterNapi.ets:135`） | `napi_get_cb_info` + 索引 1..6（[`ohos_main.cpp:94-99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L94-L99)） | 位置即协议，无名字校验 | 顺序错位会**静默**把 kernel 路径当 app 目录用，日志里才看得出 |
| ③ | `index.d.ets:72` 的 7 参类型声明 | `DECLARE_NAPI_FUNCTION("nativeInit", OhosMain::NativeInit)`（[`library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20)） | 函数名字符串 `"nativeInit"` | 名字拼错 → 运行时 `flutter.nativeInit is not a function`，编译期不报 |
| ④ | `ensureInitializationComplete`（`FlutterLoader.ets:263`） | `SettingsFromCommandLine`（[`ohos_main.cpp:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L116)） | 字符串数组 → `CommandLine` | 开关名拼错 → 该 `Settings` 字段保持默认，静默 |
| ⑤ | `--enable-impeller`（`FlutterLoader.ets:320`） | `settings.enable_impeller` 分支（[`ohos_main.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156)） | 开关名 + `"true"`/空值语义 | ets 只要出现该 key 即真，cpp 侧还接受 `=false`（[`switches.cc:435-436`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L435-L436)） |
| ⑥ | `nativeAttach` 结果 `nativeShellHolderId`（`FlutterNapi.ets:166`） | `reinterpret_cast<int64_t>(shell_holder.release())`（[`platform_view_ohos_napi.cpp:646-647`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L646-L647)） | int64 裸指针 | `0` = 失败（`FlutterNapi.isAttached()` 只判 `!= null`，**会把 0 当成已 attach**） |

三处必须记住的边界事实：

1. **类型声明与实现是两套东西**。`index.d.ets` 是 ArkTS 编译器看的，`data[]` 表是运行时看的，二者都没有交叉校验。改签名必须同时改三处：`.ets` 调用点、`index.d.ets`、`ohos_main.cpp` 的索引。
2. **字符串是唯一的开关协议**。ets 侧把所有配置压成 `Array<string>`，cpp 侧用上游 `SettingsFromCommandLine` 解析——所以「加一个 OHOS 特有开关」不需要改 NAPI 签名，只需要两边约定同一个字符串。
3. **句柄是裸指针，不是 id 表**。`int64_t` 直接存 `OHOSShellHolder*`（[`platform_view_ohos_napi.cpp:40`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L40) 的宏），没有注册表、没有引用计数、没有有效性校验（除了 `IsValid()` 查 `shell_ != nullptr`）。ArkTS 侧丢掉这个数字，C++ 侧就永远回收不了。

## 6. 与 Android/iOS 实现的差异

| 维度 | OHOS（本树） | Android | iOS |
|---|---|---|---|
| 初始化入口 | `OhosMain::Init`（[`ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88)），NAPI 回调 | `FlutterMain::Init`（[`flutter_main.cc:89`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L89)），JNI 静态方法 | **无 init 调用**：`FLTDefaultSettingsForBundle`（[`FlutterDartProject.mm:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject.mm#L42)）从 `NSProcessInfo` 直接构造 `Settings` |
| 绑定机制 | `napi_property_descriptor desc[]`（78 项）+ `napi_module` + `__attribute__((constructor))`（[`library_loader.cpp:19/256/266`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19)） | `JNINativeMethod methods[]` + `RegisterNatives`，带 JNI 签名串（[`flutter_main.cc:242-263`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L242-L263)） | ObjC 方法直接调 C++，无绑定层 |
| 参数个数 | 7：`context,args,bundlePath,appStoragePath,engineCachesPath,initTimeMillis,productModel` | 7：同上但最后一个是 **`apiLevel`(int)** | 无参数（读 plist/NSProcessInfo） |
| 用不用 context | **不用**（`param[0]` 从未读取） | 用（`jobject context` → asset 管理） | 不用 |
| 渲染后端枚举 | `OHOSRenderingAPI` **3 值**（[`settings.h:26`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L26)）：kSoftware / kOpenGLES / kImpellerVulkan | `AndroidRenderingAPI` **5 值**（[`android_rendering_selector.h:11`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_rendering_selector.h#L11)）：kSoftware / kSkiaOpenGLES / kImpellerOpenGLES / kImpellerVulkan / kImpellerAutoselect | 无枚举；`enable_impeller` 在 iOS 上是 `static constexpr` 恒 true（[`settings.h:231-234`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L231-L234)） |
| 后端选择依据 | 只看两个布尔（[`ohos_main.cpp:150-160`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150-L160)），**无运行时探测** | `SelectedRenderingAPI(settings, api_level)`：软件渲染 → `api_level >= 某阈值 && !IsVivante()` → Autoselect，还认 `--impeller-backend`（[`flutter_main.cc:267-298`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L267-L298)） | 编译期决定 |
| `SLIMPELLER` 裁剪 | 无 | 有：`#if !SLIMPELLER` 把 kSoftware/kSkiaOpenGLES 编掉，整段选择退化为 Autoselect（[`flutter_main.cc:270/299-300`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L270)） | 有 |
| 平台隔离（`enable_platform_isolates`） | **未设置**（保持默认 false，[`settings.h:374`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L374)） | 设为 true（[`flutter_main.cc:187`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L187)） | 设为 true（[`FlutterDartProject.mm:81`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject.mm#L81)） |
| tracing | 只有 debug 且含 `--enable-checked-mode` 才通过（[`ptrace_check.cc:171-179`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.cc#L171-L179)） | systrace：读 ATrace 是否开启（[`flutter_main.cc:103-115`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L103-L115)），并据此设 `enable_timeline_event_handler`（`:144`） | `IsLaunchedByFlutterCLI / IsLaunchedByXcode / EnableTracingManually` 三条路（[`ptrace_check.cc:118-130`](../../../flutter_ohos/engine/src/flutter/runtime/ptrace_check.cc#L118-L130)） |
| 线程掩码 | `kRaster\|kIo`（+`kUi` if not merged），**无 profiler**（[`ohos_shell_holder.cpp:161-165`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L161-L165)） | 同款逻辑（[`android_shell_holder.cc:92-96`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L92-L96)），无 profiler | 同款 + `kProfiler`（`FlutterEngine.mm:749-756`） |
| 平台消息循环 | `MessageLoopOhos(void* platform_loop)` 挂在 **ArkTS uv loop** 上（[`message_loop_ohos.cc:38-62`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L38-L62)），API12+ 用 `uv_async` | `MessageLoopAndroid` 用 `ALooper` + `timerfd`（[`fml/platform/android/message_loop_android.h:28`](../../../flutter_ohos/engine/src/flutter/fml/platform/android/message_loop_android.h#L28)） | `CFRunLoop` |
| 派生 Shell | 同步 `Spawn` **和** 异步 `SpawnAsync` + NAPI async work（[`platform_view_ohos_napi.cpp:3442`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3442)） | 只有同步 `Spawn`（[`android_shell_holder.cc:222`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L222)） | 只有同步 `Spawn`（[`FlutterEngine.mm:1477`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L1477)） |
| 派生时的 RunConfiguration | 不设 engine id（[`ohos_shell_holder.cpp:513`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L513)） | 额外 `config->SetEngineId(engine_id)`（[`android_shell_holder.cc:275`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L275)） | 无 |
| QoS / 优先级 | `OH_QoS_SetThreadQoS`（[`ohos_shell_holder.cpp:32-57`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L32-L57)） | `AndroidPlatformThreadConfigSetter`（[`android_shell_holder.cc:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L99)） | `IOSPlatformThreadConfigSetter`（[`FlutterEngine.mm:759`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterEngine.mm#L759)） |
| asset 来源 | `OHOSAssetProvider`（[`ohos_shell_holder.cpp:514`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L514)） | `APKAssetProvider`（从 Java context 拿） | `NSBundle` |

四条 OHOS 为什么不同的实质原因：

1. **为什么是 NAPI 而不是 JNI**：ArkTS 运行时不是 JVM，没有 `JNIEnv`/方法签名。鸿蒙提供 Node-API 兼容层，于是「注册一批函数」这件事从 `RegisterNatives` 变成了 `napi_define_properties`，且能用 `__attribute__((constructor))` 把注册时机提前到 `dlopen`——比 Android 必须在 `JNI_OnLoad`/显式 `Register` 里做更省一次握手。
2. **为什么没有 Autoselect**：Android 的 Autoselect 存在的理由是「同一份 APK 要跑在 GLES 与 Vulkan 能力差异极大的设备群上」；鸿蒙侧本树的策略是「Impeller 只走 Vulkan，且由构建期 tag（`enable_impeller`）+ 机型（`productModel != "emulator"`）决定」，运行时不再探测。代价是模拟器永远拿不到 Impeller（`FlutterLoader.ets:319` 的显式排除），好处是没有 Android 那套 `IsVivante()` 之类的机型黑名单。
3. **为什么 OHOS 需要异步 Spawn**：Android 的 `nativeSpawn` 跑在 JNI 线程（一个普通线程，不是 UI 线程），阻塞它无副作用；OHOS 的 JS 线程**就是** ArkTS UI 线程，同步 Spawn 期间 ArkUI 无法响应（首帧前的白屏/卡顿会被用户感知）。异步版本把等待搬到 NAPI worker 线程，是宿主模型的必然产物，不是可选优化。
4. **为什么 OHOS 的 `FML_CHECK` 不 abort**（[`fml/logging.cc:284-290`](../../../flutter_ohos/engine/src/flutter/fml/logging.cc#L284-L290)）：`KillProcess` 在 `FML_OS_OHOS` 下只打 `HILOG_ERROR`。后果是「断言失败 = 记一条日志然后继续跑」，与 Android/iOS 的 `abort()` 有本质区别。排障时必须**搜日志**而不是等崩溃——这也是本文 §3 阶段 D 里 `:151` 那条红线在本平台上「看起来没崩」的原因。

## 7. 与其他流程的衔接

| anchor_id | 方向 | 本流程交出什么 | 下游从哪接 |
|---|---|---|---|
| `H-INIT-TO-ARKTS` | → FLOW-05 | `nativeInit` 返回 0，`g_flutter_main` 单例就绪，`OhosMain::Get().GetSettings()` 可用；`hasInit` 置真后 `attachToNative`/`runBundleAndSnapshotFromLibrary` 才有意义 | `FlutterNapi.init @ .../engine/FlutterNapi.ets:117` |
| `H-INIT-TO-RENDER` | → FLOW-06 | `settings.ohos_rendering_api` 已定（实际只有 kOpenGLES / kImpellerVulkan 两种可达值），`PlatformViewOHOS` 构造时据此建 context 与 surface | [`OHOSRenderingAPI 分支 @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L161) |
| `H-INIT-TO-VSYNC` | → FLOW-07 | Shell 创建时注入 `TaskRunners`（platform/raster/ui/io），`CreateShellOnPlatformThread` 会调 `platform_view->CreateVSyncWaiter()` 并把 waiter 交给 `Animator`；`BuildRunConfiguration` 里已 `SetAssetProvider` 给 `OhosVsyncVotingMgr` | [`OHOSShellHolder::Spawn @ engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) |
| `H-INIT-TO-CHANNEL` | → FLOW-09 | Shell 就绪；`PlatformViewOHOS` 构造时以 `napi_facade` + `GetPlatformTaskRunner()` 建出平台消息处理器，`napi_facade_->SetPlatformTaskRunner` 已完成 | [`PlatformMessageHandlerOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) |

衔接处的三个硬前提（下游若违反会直接崩）：

1. **`H-INIT-TO-RENDER` 的前提**：`ohos_rendering_api` 与 `enable_impeller` 必须一致（阶段 D 的 switch 保证）。下游若自行改其中一个而不改另一个，`Rasterizer` 会拿 Skia 路径跑 Vulkan context（或反之）。
2. **`H-INIT-TO-VSYNC` 的前提**：`CreateVSyncWaiter()` 返回 null 会让 `CreateShellOnPlatformThread` 整体返回 null（[`shell.cc:296-299`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L296-L299)），此时 `nativeAttach` 拿到 0，ets 侧表现为「引擎起不来但没报错」。
3. **`H-INIT-TO-CHANNEL` 的前提**：消息回传依赖 `platform_task_runner_`，它只在 `OHOSShellHolder` 构造函数里被设一次（[`ohos_shell_holder.cpp:258`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L258)）；派生引擎走第二个构造函数（`:296`），**不会重设**——所以派生引擎的 NAPI facade 是新对象、其 `platform_task_runner_` 需另行确认（本树第二个构造函数未调用 `SetPlatformTaskRunner`，记入 open_questions 供 FLOW-09 复核）。

## 8. open_questions

1. [`ohos_main.cpp:156-160`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L160) 的 `if/else` 无条件覆盖了 `:154` 的 `kSoftware`，使 `--enable-software-rendering` 在真机上无法真正选中 `kSoftware`（只有单测直接赋值可达）。是有意废弃软件渲染，还是漏了 `else if`？本树 `git log -S kSoftware` 只追到 `cc1235737f0 adjust for 3.22 app launch and implement ohos impeller suface/context`，无进一步说明。
2. `PlatformViewOHOS` 的 `use_software_rendering` 形参（[`platform_view_ohos.cpp:95`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L95)）在委托构造函数体内完全未使用（全树仅 `.cpp:95` 与 `.h:63` 两处），是否为遗留参数？
3. OHOS 未设置 `settings.enable_platform_isolates`（Android [`flutter_main.cc:187`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L187) 与 iOS [`FlutterDartProject.mm:81`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterDartProject.mm#L81) 都设为 true）。是否意味着 `runOnPlatformThread` 在 OHOS 不可用？本树无消费点可验证。
4. 派生引擎的 `PlatformViewOHOSNapi` 在新 holder 里由 `nativeSpawn` 新建（[`platform_view_ohos_napi.cpp:805-807`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L805-L807)），但 `OHOSShellHolder` 的第二个构造函数（[`ohos_shell_holder.cpp:296`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L296)）**没有**调用 `napi_facade_->SetPlatformTaskRunner(...)`（第一个构造函数在 `:258` 调了）。派生引擎的平台消息回传走哪条 runner？留给 FLOW-09 复核。
5. `settings.leak_vm`：`FlutterLoader` 显式推 `--leak-vm=true`（`FlutterLoader.ets:317`），与 [`settings.h:287`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L287) 的默认值 true 一致。多引擎全部销毁后 Dart VM 是否真的不释放？本树无法运行验证。
6. OHOS 不建 profiler 线程（[`ohos_shell_holder.cpp:161`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L161) 的 mask 只有 kRaster/kIo），也不设 `enable_timeline_event_handler`（Android 在 [`flutter_main.cc:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/flutter_main.cc#L144) 设）。性能采样在 OHOS 上走哪条路径？
7. `merged_platform_ui_thread` 默认 `kEnabled`（[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)），而 `Shell::Spawn` 对 `kMergeAfterLaunch` 硬性返回 nullptr（[`shell.cc:644-651`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L644-L651)）。OHOS 侧没有任何代码能把它设成 `kMergeAfterLaunch`（只有 [`switches.cc:515-530`](../../../flutter_ohos/engine/src/flutter/shell/common/switches.cc#L515-L530) 的 `--merged-platform-ui-thread=mergeAfterLaunch`），那么 `Shell::Spawn` 里那段防御在 OHOS 上是否永远不可达？
8. `napi_get_uv_event_loop` 失败时 `platform_loop` 为 nullptr，`MessageLoopOhos` 会自建 uv loop（[`message_loop_ohos.cc:57-62`](../../../flutter_ohos/engine/src/flutter/fml/platform/ohos/message_loop_ohos.cc#L57-L62)），此时 ArkTS 线程不再是真正的 platform 线程，`Shell::Shell` 的 `FML_DCHECK(RunsTasksOnCurrentThread())`（[`shell.cc:497`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L497)）是否仍成立？取决于 `GetCurrent()` 用的是自建 loop 的 runner，理论上仍成立，但事件分发与 ArkUI 脱钩的后果无法静态判定。
9. `library_loader.cpp` 中 `nativeSetFontWeightScale` 在 `:160` 与 `:203` 重复注册（78 条目 / 77 唯一名）。NAPI 对同名重复注册的行为（后者覆盖前者还是报错）依赖 SDK 实现，本树不可验证。
