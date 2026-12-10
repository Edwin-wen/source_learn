---
doc_id: FLOW-05
title: ArkTS 宿主层——UIAbility → XComponent → FlutterView 的嵌入 API
owner: flow-arkts-host
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "FlutterAbility（extends UIAbility）的 onCreate/onWindowStageCreate/onForeground/onBackground/onDestroy 与 Flutter 生命周期的对应"
  - "FlutterAbilityAndEntryDelegate 为什么存在、Host 接口契约、FlutterAbilityLaunchConfigs 的 Want key"
  - "FlutterEngine 的构造参数 / init / destroy / destroyAsync / onPreEngineRestart 调用链"
  - "FlutterEngineCache、FlutterEngineGroup、FlutterEngineGroupCache、FlutterEnginePreload 四者的预热与复用关系"
  - "FlutterNapi 作为 ArkTS↔C++ 主门面的方法族：init/attachToNative/spawn/spawnAsync/preSpawn/消息回调/nativeShellHolderId"
  - "全部 .ets 里 import 'libflutter.so' 的文件清单与 flutter.native* 调用点 → C++ 实现对照"
  - "FlutterView / FlutterPage / FlutterSurface / XComponentStruct / FlutterComponent 的职责切分与 viewId 绑带"
  - "FlutterView.onAreaChange 的 9 个调用点（DPI/避让区/窗口尺寸/显示器/键盘/激活/首次挂载/padding）"
  - "flutter/index.ets 的导出面（83 个 export {default as} + 23 个 export *）与 OHOS ArkTS 公有 API 删除规则"
  - "library_loader.cpp 导出表 vs libflutter/index.d.ets 类型声明的完整一致性核对"
  - "多实例：FlutterEngineGroup + XComponentAdapter 的 xcomponentMap_ + 多实例无障碍回调"
scope_out:
  - "OhosMain::Init / OHOSShellHolder / Shell::Spawn 的 C++ 内部（FLOW-04）"
  - "XComponent Surface 创建、OHNativeWindow、GPU 上屏（FLOW-06）"
  - "vsync 与帧调度、LTPO 投票的 C++ 侧实现（FLOW-07）"
  - "触摸/键鼠/轴事件的 native 处理细节（FLOW-08）"
  - "具体插件行为、通道编解码、外部纹理（FLOW-09）"
  - "无障碍语义树的 C++ 实现（FLOW-10）"
entry_anchor: "FlutterAbility @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44"
exit_anchor:  "FlutterView @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:288"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-INIT-TO-ARKTS"
    from: "nativeInit 返回 0 → g_flutter_main 进程单例就绪；nativeAttach 以当前 ArkTS 线程为 platform thread 建出第一个 OHOSShellHolder"
    to:   "FlutterNapi.init @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117 / FlutterNapi.attachToNative @ .../FlutterNapi.ets:160"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-ARKTS-TO-SURFACE"
    from: "FlutterView.onSurfaceCreated 拿到 XComponent 的 onLoad，把 viewId + nativeShellHolderId 交给 NAPI"
    to:   "nativeXComponentAttachFlutterEngine @ engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2113 → XComponentAdapter::AttachFlutterEngine @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:96"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-ARKTS-TO-INPUT"
    from: "native 反向 InvokeJsMethod(\"onTouchEvent\"/\"onMouseEvent\"/\"onAxisEvent\") 打回 ArkTS，FlutterNapi 转给 TouchEventProcessor"
    to:   "FlutterNapi.onTouchEvent @ .../embedding/engine/FlutterNapi.ets:1074 / FlutterViewHandlePlatformMessage @ engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495"
unverifiable:
  - "无鸿蒙 SDK：@ohos.app.ability.UIAbility / @ohos.window / XComponent / @kit.AccessibilityKit 的真实签名与回调时序只能从调用点推断"
  - "无 bin/cache、无 out/、无法编译运行：libflutter.so 实际导出的符号表与 nm_modname 落盘行为无法实测"
  - "ArkTS 静态字段（FlutterNapi.hasInit）在 HAR 多实例 / 多 Ability 下的真实语义无法运行验证，只能按源码读作进程级单例"
  - "onAreaChange 各事件源的真实触发顺序与去重行为无法实测（ArkUI 内部实现不在本树）"
  - "多实例无障碍（OH_ArkUI_AccessibilityProviderRegisterCallbackWithInstance）依赖 SDK API 15，本树只有动态符号加载代码，无头文件"
  - "PlatformMessageHandlerOHOS 把 Dart 消息 PostTask 到 nativeAttach 记录的 uv loop；该 loop 与合并后的 UI/platform 线程是否始终为同一线程，无法运行确认"
open_questions:
  - "FlutterView.ets 里 grep onAreaChange 得 10 处，其中 :1154 是定义、其余 9 处是调用（:448 :554 :588 :624 :637 :811 :966 :1441 :1450）。任务书说的「10+ 次调用」应修正为「9 个调用点」"
  - "FlutterNapi.notifyLowMemoryWarning（:259）最终调 this.nativeNotifyLowMemoryWarning（:224），而该方法体为空 —— 内存压力永远到不了 native；同时 nativeNotifyLowMemoryWarning 在 library_loader.cpp:84 有导出但 index.d.ets 未声明。这是漏接线还是有意让 SystemChannel 承担？"
  - "FlutterNapi.dispatchSemanticsAction（:688）调 this.nativeDispatchSemanticsAction（:705，空方法体），且 nativeDispatchSemanticsAction 既不在 library_loader.cpp 导出表、也不在 index.d.ets。语义动作是否已改由 C++ 侧 ohos_semantics_bridge 直接接管（FLOW-10）？"
  - "FlutterNapi.setAccessibilityFeatures（:663）以 (flags, responseId) 两个实参调 flutter.nativeSetAccessibilityFeatures，但 C++ 实现 platform_view_ohos_napi.cpp:1384 是 argc=2 且把 args[0] 读成 shell_holder、args[1] 读成 flags；index.d.ets:470 也声明成 (accessibilityFeatureFlags, responseId)。三方签名不一致，一旦有调用者就会把 flags 当指针 reinterpret_cast。目前 AccessibilityChannel.onOhosAccessibilityFeatures 在本树无调用者，是否已被废弃？"
  - "FlutterAbility.ets:104 在 onCreate 里就调 delegate.onWindowStageCreate()，导致 doInitialFlutterViewRun（executeDartEntrypoint）发生在 onCreate 而不是真正的 onWindowStageCreate（:165）。真实 onWindowStageCreate 只做 createView + loadContent。Dart 入口在窗口就绪前执行，是否需要 app 侧自行防护？"
  - "library_loader.cpp 有 13 个已导出但 index.d.ets 未声明的 native（nativeCleanupMessageData / nativeDeferredComponentInstallFailure / nativeFlutterTextUtilsIsEmoji{,Modifier,ModifierBase} / nativeFlutterTextUtilsIsRegionalIndicator / nativeFlutterTextUtilsIsVariationSelector / nativeGetIsSoftwareRenderingEnabled / nativeGetPixelMap / nativeLoadDartDeferredLibrary / nativeMarkTextureFrameAvailable / nativeNotifyLowMemoryWarning / nativeUpdateOhosAssetManager），且 ArkTS 侧 0 处调用。其中 nativeFlutterTextUtils* 与 nativeUnicodeIs* 功能重复，是否有一组是旧接口残留？"
  - "FlutterEnginePreload（preloadEngine/preLoadFlutterNapi）在本树只有 ohosTest 引用，FlutterAbility / FlutterEntry 都没有调用它。生产路径上预热究竟由谁触发？"
  - "合并线程下 ArkTS 回调成本：OHOS 默认 merged_platform_ui_thread=kEnabled（FLOW-04 事实 3），PlatformMessageHandlerOHOS 又显式 PostTask 到 nativeAttach 记录的 ArkTS uv loop；二者是否恒为同一线程、ArkTS 侧 handlePlatformMessage 的同步耗时会否直接体现为 Dart 掉帧，本树无法运行验证"
  - "FlutterComponent.ets:12 是只渲染 Text(\"xxx\") 的占位 struct，却经 index.ets:5 对外导出且全树无引用；XComponentStruct 的 BuildXComponentStruct（:63）同样无人调用（渲染实际走 FlutterPage.ets:19 的 FlutterSurface）。删除它们受 AGENTS.md 的公有 API 规则约束，需产品决策"
---

# FLOW-05 ArkTS 宿主层：UIAbility → XComponent → FlutterView

## 1. 一句话总览

鸿蒙侧没有上游的 Java/ObjC 嵌入层，取而代之的是一层 **ArkTS 宿主 API**：应用只继承 `FlutterAbility`（一个 `UIAbility` 子类）并在页面里放一个 `FlutterPage({ viewId })`，两者之间靠 `FlutterManager` 的 `oh_flutter_N` 字符串 id 与 `FlutterAbilityAndEntryDelegate` 缝合；真正的跨语言出口是 `FlutterNapi` 这个 NAPI 门面（`nativeShellHolderId` 就是 C++ `OHOSShellHolder*` 的十进制地址），它把生命周期、视口、消息、纹理、LTPO 全部下推给 `libflutter.so`。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as EntryAbility extends FlutterAbility (ets)
    participant Ab as FlutterAbility (ets)
    participant Dg as FlutterAbilityAndEntryDelegate (ets)
    participant Mgr as FlutterManager (ets)
    participant Eng as FlutterEngine (ets)
    participant Napi as FlutterNapi (ets)
    participant Cpp as PlatformViewOHOSNapi / OhosMain (cpp)
    participant XC as XComponentAdapter (cpp)
    participant Page as FlutterPage / FlutterSurface (ets)

    Note over App: 应用启动，UIAbility.onCreate
    Ab->>Ab: onCreate(want, launchParam) @ FlutterAbility.ets:85
    Ab->>Mgr: pushUIAbility(this) @ FlutterManager.ets:171
    Ab->>Dg: new FlutterAbilityAndEntryDelegate(this)
    Ab->>Dg: onAttach(context) @ FlutterAbilityAndEntryDelegate.ets:82
    Dg->>Dg: setupFlutterEngine() @ :207
    Note over Dg: ①FlutterEngineCache ②provideFlutterEngine<br/>③FlutterEngineGroupCache ④new FlutterEngineGroup().createAndRunEngineByOptions
    Dg->>Eng: new FlutterEngine(context,null,null,null) @ FlutterEngine.ets:112
    Eng->>Napi: new DartExecutor(flutterNapi, assetManager) + onAttachedToNAPI()
    Dg->>Eng: engine.init(context,null,waitForRestorationData) @ FlutterEngine.ets:145
    Eng->>Napi: init(...) @ FlutterNapi.ets:117
    Napi->>Cpp: flutter.nativeInit(context,args,bundlePath,appStorage,engineCaches,costTime,productModel) @ :135
    Cpp->>Cpp: OhosMain::NativeInit @ ohos_main.cpp:195
    Napi->>Cpp: FlutterNapi.hasInit = (code == 0) @ :137
    Eng->>Napi: attachToNative() @ FlutterNapi.ets:160
    Napi->>Cpp: flutter.nativeAttach(this) @ :166 → PlatformViewOHOSNapi::nativeAttach @ platform_view_ohos_napi.cpp:610
    Cpp-->>Napi: nativeShellHolderId (int64) @ FlutterNapi.ets:63
    Dg->>Eng: getAbilityControlSurface().attachToAbility(this)

    Ab->>Dg: onRestoreInstanceState(want)
    Ab->>Dg: onWindowStageCreate() @ FlutterAbility.ets:104（注意：在 onCreate 内）
    Dg->>Dg: doInitialFlutterViewRun() @ :117
    Dg->>Eng: getNavigationChannel().setInitialRoute(initialRoute)
    Dg->>Eng: dartExecutor.executeDartEntrypoint(DartEntrypoint)   %% DartExecutor.ets:113
    Eng->>Napi: runBundleAndSnapshotFromLibrary(...) @ FlutterNapi.ets:196

    Note over Ab: 真正的 UIAbility.onWindowStageCreate
    Ab->>Ab: onWindowStageCreate(windowStage) @ FlutterAbility.ets:165
    Ab->>Mgr: pushWindowStage(this, windowStage)
    Ab->>Dg: createView(context) @ :305
    Dg->>Mgr: createFlutterView(context) @ FlutterManager.ets:306 → new FlutterView(oh_flutter_N)
    Dg->>Eng: flutterView.attachToFlutterEngine(engine) @ FlutterView.ets:930
    Eng->>Napi: xComponentAttachFlutterEngine(viewId) @ FlutterNapi.ets:770
    Napi->>Cpp: flutter.nativeXComponentAttachFlutterEngine(id, shellHolderId)
    Cpp->>XC: XComponentAdapter::AttachFlutterEngine(id, shellHolderId) @ ohos_xcomponent_adapter.cpp:96
    Ab->>Page: windowStage.loadContent("pages/Index", {viewId})
    Page->>Napi: onLoad → FlutterManager.getFlutterView(viewId)
    Page->>Napi: flutterView.onSurfaceCreated() @ FlutterView.ets:1112

    Note over Cpp,Napi: 反向：Dart 平台消息
    Cpp->>Cpp: PlatformMessageHandlerOHOS::HandlePlatformMessage @ platform_message_handler_ohos.h:21
    Cpp->>Napi: PostTask(platform_task_runner) → InvokeJsMethod("handlePlatformMessage",4)
    Napi->>Napi: FlutterNapi.handlePlatformMessage @ FlutterNapi.ets:540 → DartMessenger

    Note over Ab: 前后台
    Ab->>Dg: onForeground() @ FlutterAbility.ets:214 → onShow() @ :435
    Dg->>Eng: flutterView.setActive(true) + onPageVisibilityChanged(true) → hostDidBecomeVisible() @ FlutterEngine.ets:300
    Eng->>Eng: lifecycleChannel.appIsResumed()
    Ab->>Dg: onBackground() @ FlutterAbility.ets:223 → onHide() @ :469
    Dg->>Eng: setActive(false) → hostDidBecomeHidden() @ FlutterEngine.ets:315 → appIsPaused()

    Note over Ab: 销毁
    Ab->>Ab: onDestroy() @ FlutterAbility.ets:130
    Ab->>Page: flutterView.onDestroy()
    Ab->>Dg: onDetach() @ FlutterAbilityAndEntryDelegate.ets:327
    Dg->>Eng: getAbilityControlSurface().detachFromAbility()
    Dg->>Eng: flutterView.detachFromFlutterEngine() @ FlutterView.ets:1023
    Dg->>Napi: engine.destroy() → detachFromNativeAndReleaseResources() @ FlutterNapi.ets:822
    Napi->>Cpp: flutter.nativeDestroy(nativeShellHolderId) @ :827
```

## 3. 分阶段正文

### 3.1 阶段 A：应用生命周期——`FlutterAbility` 是壳，`Delegate` 是脑

**做什么**

`FlutterAbility`（`FlutterAbility.ets:44`，`export class FlutterAbility extends UIAbility implements Host`）只做四件事：持有 `delegate` 与 `flutterView`；把每个 `UIAbility` 回调翻译成 delegate 调用；提供可在子类覆写的策略钩子（`pagePath()` :62、`isDefaultFullScreen()` :72、`provideFlutterEngine`、`providePlatformPlugin`、`configureFlutterEngine` :306、`getDartEntrypointFunctionName`、`shouldDestroyEngineWithHost`）；用 `stillAttachedForEvent`（:473）给每个转发加「delegate 已 detach 就丢弃」的闸门。

映射关系（逐条来自源码，不是类比）：

| UIAbility 回调 | 锚点 | → Flutter 侧语义 |
|---|---|---|
| `onCreate(want, launchParam)` | `FlutterAbility.ets:85` | 建 delegate → `onAttach` → `setupFlutterEngine`（**引擎与 VM 在这一步就建好**）→ `nativeInit`；同时还调了 `delegate.onWindowStageCreate()`（:104）跑 Dart 入口 |
| `onWindowStageCreate(windowStage)` | `:165` | `pushWindowStage` → `createView`（`FlutterView` + `attachToFlutterEngine`）→ `loadContent(pages/Index, {viewId})` → 回调里 `flutterView.onWindowCreated()`；非 2in1 设备自动全屏 |
| `onForeground()` | `:214` | `delegate.onShow()`（:435）→ `setActive(true)` + `onPageVisibilityChanged(true)` → `engine.hostDidBecomeVisible()` → `lifecycleChannel.appIsResumed()` |
| `onBackground()` | `:223` | `delegate.onHide()`（:469）→ `setActive(false)` → `hostDidBecomeHidden()` → `appIsPaused()`；count 到 0 才发 |
| `onDestroy()` | `:130` | `popUIAbility` → `flutterView.onDestroy()`（退订 6 类 window 事件）→ `delegate.onDetach()`（:327）→ `detachFromAbility` + `detachFromFlutterEngine` + 按 `shouldDestroyEngineWithHost()` 决定是否 `engine.destroy()` |
| `onWindowStageDestroy()` | `:204` | 仅 `popWindowStage`，delegate 侧 `onWindowStageDestroy()`（:381）是空实现 |
| `onConfigurationUpdate(config)` | `:522` | 实时重发 `SettingsChannel`（24 小时制/深色模式/fontSizeScale）+ `setFontWeightScale` + `sendLocaleToFlutter` + 重载字体 |
| `onMemoryLevel(level)` | `:510` | 仅 `MEMORY_LEVEL_CRITICAL` 时 `onLowMemory()`，并 `SetQosOnLowMemory(level)` |
| `onSaveState` / `onNewWant` | `:153` / `:197` | 直接转给 delegate（状态恢复、deep link） |

**为什么需要 Delegate**

因为宿主有两种形态，而引擎接线逻辑必须完全一致：

- `FlutterAbility`（ability 级，`FlutterAbility.ets:44`，实现 `Host`）
- `FlutterEntry`（页面级，`FlutterEntry.ets:35`，同样 `implements Host`，用 `aboutToAppear` 驱动 `createView` + `onAttach`）

`FlutterAbilityAndEntryDelegate`（`FlutterAbilityAndEntryDelegate.ets:46`，`implements ExclusiveAppComponent<UIAbility>`）把「找引擎 / 附着引擎 / 建 view / 分发生命周期 / 发 Dart 入口」全部收在一处，两种宿主只实现 `Host`（:657，`extends FlutterEngineProvider, FlutterEngineConfigurator, PlatformPluginDelegate`）的策略方法。这正是 Android `FlutterActivity`（[`FlutterActivity.java:211`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L211)）与 `FlutterActivityAndFragmentDelegate`（[`FlutterActivityAndFragmentDelegate.java:75`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L75)）的同一分工，鸿蒙版只是把 Activity/Fragment 换成 Ability/Entry。

`FlutterAbilityLaunchConfigs`（`FlutterAbilityLaunchConfigs.ets:21`）则是这套机制对外的**字符串契约**：`io.flutter.Entrypoint`、`route`、`cached_engine_id`、`cached_engine_group_id`、`dart_entrypoint_args`、`destroy_engine_with_activity`、`background_mode`、`viewport_metrics`。`FlutterAbility.getInitialRoute()`（:394）、`getDartEntrypointArgs()`、`getCachedEngineId()`（:456）都直接读 `launchWant.parameters![...]`。

**常见误解**

- ❌「Dart 在 `onWindowStageCreate` 里才跑」。实际 `FlutterAbility.ets:104`（在 `onCreate` 内）已调 `delegate.onWindowStageCreate()`，而 delegate 的这个方法（:373）就是 `doInitialFlutterViewRun()` → `executeDartEntrypoint`。真正的 UIAbility `onWindowStageCreate`（:165）只负责建 view 和 `loadContent`。所以 **Dart 代码在窗口就绪之前就已经开始执行**。
- ❌「`onCreate` 里调了 `setContentView` 类似物」。没有。ArkTS 侧没有 `setContentView`，视图由 `windowStage.loadContent(页面路径, LocalStorage{viewId})` 在稍后异步创建。
- ❌「`onForeground` 就等于 `appIsResumed`」。中间还有 `FlutterView` 的**两级可见性**（`pageVisible && areaVisible`，`FlutterView.ets:823`）。只有 `updateHostVisibility()` 判定变化才动 `visibleHostCount`，`FlutterEngine.ets:300` 的注释明确写了「第一个可见宿主才发 resumed」。

### 3.2 阶段 B：引擎持有——缓存、组、预热三层

**做什么**

`FlutterEngine`（`FlutterEngine.ets:71`，`export default class ... implements EngineLifecycleListener`）就是「一个 Dart 执行环境 + 一套通道 + 一个 NAPI」。构造函数（:112）收四个参数：

```
constructor(context: common.Context,
            flutterLoader: FlutterLoader | null,          // null → FlutterInjector.getInstance().getFlutterLoader()
            flutterNapi: FlutterNapi | null,               // null → FlutterInjector.getInstance().getFlutterNapi()
            platformViewsController: PlatformViewsController | null)  // null → new PlatformViewsController()
```

构造体内只做「接线」不做「启动」：`new DartExecutor(flutterNapi, assetManager)` + `onAttachedToNAPI()`（`DartExecutor.ets:80`，其内部 `setPlatformMessageHandler(this.dartMessenger)`）、`new FlutterRenderer(flutterNapi)`、`platformViewsController.attach(...)`。真正的启动在 `init(context, dartVmArgs, waitForRestorationData)`（:145）：建 15 个 Channel、`addEngineLifecycleListener(this)`、`new LocalizationPlugin`、`PiPVisibilityBridge.register`，最后如果 NAPI 还没 attach 就 `attachToNapi()`（:188 → `nativeAttach`）。注释明确写了 spawn 出来的引擎「NAPI 已带着 native shell 进来，此时 Java/ArkTS 的 FlutterEngine 是围着既有 shell 建的」。

`destroy()`（:481）按固定顺序走 9 步：`setPipVisible(false)` → 注销 PiP 监听 → 通知 `onEngineWillDestroy` → `removeEngineLifecycleListener` → `pluginRegistry.detachFromAbility()` → `platformViewsController.onDetachedFromNapi()` → `pluginRegistry.destroy()` → `dartExecutor.onDetachedFromNAPI()` → `flutterNapi.detachFromNativeAndReleaseResources()`（`FlutterNapi.ets:822` → `nativeDestroy`）。`destroyAsync()`（:498）同序但最后一步换成 `detachFromNativeAndReleaseResourcesAsync()`（:838，**先把 `nativeShellHolderId` 置 null 再发异步 destroy**，注释说明这是为了让并发 `isAttached()` 短路，避免和 worker 线程拆壳竞争）。

`onPreEngineRestart()`（:450）不是自己发起的，调用链是：

```
C++ PlatformViewOHOSNapi::FlutterViewOnPreEngineRestart (platform_view_ohos_napi.cpp:413)
  → InvokeJsMethod(ref_napi_obj_, "onPreEngineRestart", 0)
    → FlutterNapi.onPreEngineRestart (FlutterNapi.ets:610)
      → engineLifecycleListeners.forEach(...)
        → FlutterEngine.onPreEngineRestart (FlutterEngine.ets:450)
          → 各自 listener（如 FlutterEngineGroup 的 EngineLifecycleListenerImpl → platformViewsController.onPreEngineRestart）
```

**四者的关系（预热与复用）**

| 类 | 锚点 | 作用 | 与谁配合 |
|---|---|---|---|
| `FlutterEngineCache` | `FlutterEngineCache.ets:24` | `Map<String, FlutterEngine>`，按 id 复用**已建好的引擎**（含已跑的 isolate） | `setupFlutterEngine` 第 ① 优先级；`FlutterAbility.getCachedEngineId()` |
| `FlutterEngineGroup` | `FlutterEngineGroup.ets:37` | 一组共享资源的引擎。`createAndRunEngineByOptions`（:66）：组内**第一个**走 `new FlutterEngine` + `init` + `executeDartEntrypoint` + `prefetchFramesCfg`，**后续**走 `activeEngines[0].spawn(...)`（共享 VM/GPU 资源） | `getDefaultEngine()`（:188）返回第一个，供 preSpawn 用 |
| `FlutterEngineGroupCache` | `FlutterEngineGroupCache.ets:20` | `Map<String, FlutterEngineGroup>`，按 id 复用**组** | `setupFlutterEngine` 第 ③ 优先级；`FlutterEnginePreload` |
| `FlutterEnginePreload` | `FlutterEnginePreload.ets:29` | 纯静态工具：`preloadEngine`（:36）建 NAPI → `setPreloading()` → `xComponentPreDraw(viewId,w,h)` → `setViewportMetrics`；`preLoadFlutterNapi`（:148）优先从 Cache/GroupCache 取，否则 `FlutterInjector.getPreloadFlutterNapi()` 并 `runBundleAndSnapshotFromLibrary`；`predrawEngine`（:96）对已有引擎补预绘 | 只碰 NAPI 和 Cache，不建 FlutterEngine |

`setupFlutterEngine`（`FlutterAbilityAndEntryDelegate.ets:207`）的四级优先级必须在文档里说清，因为它是「为什么我的 app 冷启动慢/热启动快」的唯一答案：**① `cached_engine_id` → ② `host.provideFlutterEngine()` → ③ `cached_engine_group_id` → ④ 自建 group 再 `createAndRunEngineByOptions`**。前两者命中时置 `isFlutterEngineFromHostOrCache = true`（影响 `shouldDestroyEngineWithHost()`，从而在 `onDetach` 时不销毁引擎）。

**常见误解**

- ❌「`FlutterEngine` 构造函数会启动 Dart」。不会。构造只接线，`init` 才建通道，`executeDartEntrypoint` 才跑 Dart。
- ❌「`destroy()` 就是 `nativeDestroy`」。它前面还有 7 步 ArkTS 侧清理（插件注册表、PlatformView、DartExecutor、PiP），少一步就会留下悬空回调。
- ❌「缓存的引擎会被 Ability 销毁连带销毁」。`FlutterAbility.shouldDestroyEngineWithHost()` 对 cache/host 来源的引擎返回 `false`，`onDetach` 里只有 `true` 才 `destroy()`。

### 3.3 阶段 C：NAPI 门面——`FlutterNapi` 是主通道，但**不是唯一通道**

**做什么**

`FlutterNapi`（`FlutterNapi.ets:58`，1261 行）把 `libflutter.so` 的 64 个 `native*` 函数包成有状态对象。方法族：

| 族 | 方法（锚点） | 说明 |
|---|---|---|
| 进程初始化 | `init` :117 | 6 形参 + `deviceInfo.productModel` = 7 实参 → `nativeInit`（:135）。**`if (FlutterNapi.hasInit) { Log.e(TAG,"the engine has init"); return; }`（:124）** |
| 附着 | `attachToNative` :160 | `nativeAttach(this)` → 拿回 `nativeShellHolderId` |
| 派生引擎 | `spawn` :436 / `spawnAsync` :462 / `preSpawn` :488 | 都走 `nativeSpawn`/`nativeSpawnAsync`，把新 NAPI 对象作为最后一个实参传下去，C++ 侧对它 `napi_create_reference`，之后所有回调都打回**那个**实例 |
| 预热队列 | `nextSpawnNapi`（:77 声明、:436/:488 消费） | `preSpawn` 预先建好挂在 `nextSpawnNapi`，下一次 `spawn` 直接取走不再原生调用 |
| 上行消息（ArkTS→Dart） | `dispatchEmptyPlatformMessage` :288 / `dispatchPlatformMessage` :313 / `invokePlatformMessageEmptyResponseCallback` :335 / `invokePlatformMessageResponseCallback` :356 | 都先 `ensureRunningOnMainThread()` + `isAttached()` 双检 |
| 下行消息（Dart→ArkTS） | `handlePlatformMessage` :540 / `handlePlatformMessageResponse` :526 | **由 C++ `InvokeJsMethod` 反向调用**，非 ArkTS 主动 |
| 下行生命周期 | `onFirstFrame` :588 / `onPreEngineRestart` :610 | 同样是 C++ 反向调用（[`platform_view_ohos_napi.cpp:394`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L394) / `:413`） |
| 视口 | `setViewportMetrics` :394（19 实参 → `nativeSetViewportMetrics`） | 每帧尺寸变化的唯一出口 |
| 视图绑定 | `xComponentAttachFlutterEngine` :770 / `xComponentPreDraw` :780 / `xComponentDetachFlutterEngine` :788 / `xComponentDisPatchMouseWheel` :798 | 传 `(xcomponentId, nativeShellHolderId)` |
| 纹理 | `registerTexture` / `unregisterTexture` / `setTextureBufferSize` / `notifyTextureResizing` / `registerPixelMap` / `setTextureBackGroundPixelMap` / `setTextureBackGroundColor` / `getTextureWindowId` / `getTextureWindowPtr` / `setExternalNativeImage{,Ptr}` / `resetExternalTexture` / `enableFrameCache` | 外部纹理与帧缓存 |
| 无障碍 | `setSemanticsEnabled` :647 / `accessibilityStateChange` :728 / `setAccessibilityFeatures` :663 / `dispatchSemanticsAction` :688 | 见 §4 bug 线索 |
| 系统 | `setFontWeightScale` :1149 / `getSystemLanguages` :752 / `setPipVisible` :1059 / `SetQosOnLowMemory` :1228 / `SetAnimationStatus` :1232 / `NotifyPageChanged` :1236 / LTPO 五连（`LTPODispatchHighFrameRate` :1246 等） | |

`nativeShellHolderId`（:63）的作用是**跨语言句柄**：它是 `nativeAttach` 返回的 int64，本质是 C++ 侧 `OHOSShellHolder*` 的地址。证据在 [`ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494)，`XComponentBase::AttachFlutterEngine` 收到的是**字符串**形式的 id，然后 `shellholder_ptr_ = reinterpret_cast<OHOSShellHolder*>(std::stoll(shellholderId_));`。因此 ArkTS 侧每个 `FlutterNapi` 实例 = 一个 native shell；`isAttached()`（:272）就是 `nativeShellHolderId != null`。

**它是不是唯一通道？不是。** 全树 `import flutter from 'libflutter.so'` 有 5 个文件：

```
embedding/engine/FlutterNapi.ets            （主门面，54 个调用点）
embedding/engine/systemchannels/PlatformChannel.ets:23
embedding/engine/systemchannels/AccessibilityChannel.ets:19
util/StringUtils.ets:7
embedding/ohos/FlutterPage.ets:13
```

后四个绕过 `FlutterNapi` 直接调 `flutter.native*`：`StringUtils.ets:24/36/48` 用 `nativeEncodeUtf8`/`nativeDecodeUtf8`（**不需要 shell 句柄**的纯函数）；`AccessibilityChannel.ets:194/203/212/221` 用 `nativeAccessibilityAnnounce`/`OnTap`/`OnLongPress`/`OnTooltip`（自己拼 `this.flutterNapi.nativeShellHolderId!`）；`FlutterPage.ets:61` 用 `nativeUpdateCurrentXComponentId(viewId)`（API<15 的可视区切换）。这是**架构上没有收敛**的地方——`FlutterNapi` 是「主门面」而非「唯一门面」。

**线程模型（与第 1 批平台事实 3 结合）**

- `PlatformMessageHandlerOHOS`（[`platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21)）重写了 `DoesHandlePlatformMessageOnPlatformThread() { return true; }`，`HandlePlatformMessage`（`.cpp:19`）里 `platform_task_runner_->PostTask(...)` 再 `napi_facade->FlutterViewHandlePlatformMessage(...)`。
- 那个 `platform_task_runner` 就是 `nativeAttach` 时 `napi_get_uv_event_loop(env, &platform_loop)` 拿到的 **ArkTS 线程**的事件循环（[`platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610) 附近）。
- OHOS 默认 `merged_platform_ui_thread = kEnabled`（FLOW-04 已确认），ui_runner == platform_runner。所以 Dart 的 UI 任务与打回 ArkTS 的平台消息**共享同一个消息循环**：ArkTS 侧 `handlePlatformMessage` 里做长耗时同步工作，会直接顶住 Dart UI 线程出帧。这也是 `FlutterNapi` 到处 `ensureRunningOnMainThread()`（:279，本树为空实现）+ `isAttached()` 双检的原因——防的是 attach/detach 竞争，而不是防跨线程。

**常见误解**

- ❌「`FlutterNapi` 是单例」。类本身不是，`flutterNapi` 每次 `new`；**但 `hasInit` 是 `private static`（:59）**，`init` 第二次调用直接 return。所以「VM 初始化」是进程级一次性，而「NAPI 对象 ↔ shell」是多实例。
- ❌「`init` 的 context 有用途」。`nativeInit` 的 `param[0]` 在 C++ 侧从未读取（FLOW-04 已确认），ArkTS 侧也只用它拿 `bundleCodeDir` 之外的路径由 `FlutterLoader` 算。
- ❌「`spawn` 会新建 VM」。不会，只新建 isolate；共享资源由 group 持有到最后一个引擎销毁。

### 3.4 阶段 D：视图这条线——`FlutterView` 是控制器，ArkUI struct 只是壳

**做什么**

| 类型 | 锚点 | 本质 | 职责 |
|---|---|---|---|
| `FlutterView` | `view/FlutterView.ets:288`（1483 行） | **普通 class**（不是 struct，无 `build()`） | 引擎侧控制器：视口指标、6 类 window 监听、surface 生命周期、键鼠、TextInputPlugin、MouseCursorPlugin、KeyboardManager、DVModel 根、首帧监听 |
| `FlutterPage` | `embedding/ohos/FlutterPage.ets:92` | `@Component export struct` | 页面级容器：`Stack{DynamicView 列表 + 空焦点 Text + FlutterSurface + splash}`，挂 `onKeyPreIme/onKeyEvent/onDrag*` |
| `FlutterSurface` | `FlutterPage.ets:19` | `@Component struct` | 真正创建 `XComponent({id: viewId, type, libraryname:'flutter'})`，`onLoad → onSurfaceCreated`、`onDestroy → onSurfaceDestroyed(token)`、`onAreaChange → handleWindowDecorSafeArea` |
| `XComponentStruct` | `component/XComponentStruct.ets:17` + `BuildXComponentStruct` :63 | `@Component struct` + `@Builder` | 另一份 XComponent 封装（`XComponentType.TEXTURE`，debug 下白底），**全树无调用者** |
| `FlutterComponent` | `component/FlutterComponent.ets:12` | `@Component export default struct` | 占位组件，只渲染 `Text("xxx")`，**全树无调用者**，却经 `index.ets:5` 对外导出 |

三者的缝合线是**一个字符串**：`FlutterManager.createFlutterView`（`FlutterManager.ets:306`）生成 `oh_flutter_${index++}`（注释明确要求保留 `oh_flutter_` 前缀否则影响性能），`FlutterAbility.onWindowStageCreate` 把它塞进 `LocalStorage` 的 `viewId`，页面用 `@LocalStorageLink('viewId')` 取出传给 `FlutterPage({viewId})`，`FlutterSurface.onLoad` 再 `FlutterManager.getFlutterView(viewId)`（:274）反查回 `FlutterView`。`FlutterView` 自己不知道 UI 存在，UI 也不知道引擎存在——只有 `viewId` 连接两者。

**`onAreaChange` 的 9 个调用点才是这套设计的关键**

先纠正一个数字：`grep -n onAreaChange view/FlutterView.ets` 得 **10 处**，其中 `:1154` 是定义，**9 处是调用**（`:448 :554 :588 :624 :637 :811 :966 :1441 :1450`）。逐点含义：

| 调用点 | 所在成员（锚点） | 触发源 | 语义 |
|---|---|---|---|
| `:448` | `onDevicePixelRatioChange`（:412） | `eventHub.on('changeDevicePixelRatio')` | 应用改了 DPI 缩放（`DPI_SCALE_RESET=-1` 表示复位）；改完 `devicePixelRatio` 后 `needSetViewport=true` 再重算 |
| `:554` | `avoidAreaChangeCallback`（:526） | `window.on('avoidAreaChange')` | 状态栏 / 导航条 / **系统栏折叠**变化，同时写 `systemAvoidArea`/`navigationAvoidArea`/`gestureAvoidArea`/`keyboardAvoidArea` |
| `:588` | `windowSizeChangeCallback`（:557） | `window.on('windowSizeChange')` | 窗口尺寸变（分屏、悬浮窗、折叠展开）；只有 `lastHeight` 变化才处理，还顺带 `updateDensity` + `setDevicePixelRatio` |
| `:624` | `displayChangeCallback`（:601） | `display.on('change')` | 显示器/分辨率变化；自定义 DPI 时跳过 viewport 更新但**仍然**刷新 density 快照（指针映射不能用到旧密度） |
| `:637` | `keyboardHeightChangeCallback`（:628） | `window.on('keyboardHeightChange')` | 软键盘高度变化，写 `keyboardAvoidArea.bottomRect.height` |
| `:811` | `setActive`（:806） | delegate `onShow` / 页面 `onPageShow` | 从后台回前台且第一次激活，重新取 display 再重算 |
| `:966` | `attachToFlutterEngine`（:930） | `createView` 后立即执行 | **唯一带 `setFullScreen=true` 的调用**；若 `physicalWidth/Height` 还是 0 就用整个 display 尺寸构造 `Area` 兜底 |
| `:1441` / `:1450` | `setPaddingTop`（:1439）/ `setPaddingBottom`（:1448） | 应用自定义安全区 | 业务想自己控制上下留白 |

9 个入口全部收敛到同一个**幂等**函数 `onAreaChange(newArea, setFullScreen)`（:1154）：

```
clone 旧 metrics → 若 newArea!=null 则 vp2px 宽高
→ 全屏判定 checkFullScreen && (setFullScreen || FullScreenListener.useFullScreen())
   全屏: paddingTop 优先用 this.paddingTop，否则 systemAvoidArea.topRect.height
   非全屏: paddingTop/paddingBottom 直接取业务值或 0
→ 左右 padding 取 systemAvoidArea
→ onKeyboardAreaChange / onAiBarAreaChange / onGestureAreaChange 三个子步骤
→ if (!isEqual(original) || needSetViewport) updateViewportMetrics()
     失败则 needSetViewport = true（下次重试）
```

`updateViewportMetrics`（:1265）是唯一出口，把 19 个标量 + 3 个 displayFeature 数组摊平成 `nativeSetViewportMetrics` 的 20 个实参（`index.d.ets:202` 的声明也是 20 个）。

**为什么这么设计**

ArkUI 没有 Android `View.onSizeChanged` + `OnApplyWindowInsets` 那种单一入口，它把「尺寸 / 安全区 / 键盘 / 折叠 / DPI / 激活」拆成 6 个独立事件源，再加上「首次挂载」和「业务自定义 padding」2 个主动入口。若不全部收敛到一个幂等函数，就会出现「键盘弹起后旋转，padding 被旧值覆盖」这类典型 bug。`isEqual` 差分 + `needSetViewport` 重试就是为这 9 个入口的去重兜底。

**常见误解**

- ❌「`onAreaChange(null)` 是把尺寸改成 null」。`null` 表示**沿用当前 `viewportMetrics` 的物理宽高，只重算 padding/inset/gesture**，只有 `:966` 会传真实 `Area`。
- ❌「`FlutterView` 是 ArkUI 组件」。它是纯 class；`@Component` 的是 `FlutterPage`/`FlutterSurface`。`getDVModel()`（:901）返回的 `DVModel` 才是递给 ArkUI 渲染的数据模型。
- ❌「`FlutterComponent` 就是 Flutter 视图」。它只画 `Text("xxx")`，是未完成的占位物，真正的渲染在 `FlutterSurface`。

### 3.5 阶段 E：导出面——`index.ets` 就是 API 契约

**做什么**

`flutter/index.ets`（108 行，106 条 export）是 HAR `@ohos/flutter_ohos` 的 `main`（`oh-package.json5`: `"main": "index.ets"`）。构成：**83 条 `export { default as X } from './src/main/ets/...'` + 23 条 `export * from ...'`**。分层看：

- 宿主层：`FlutterAbility`（`index.ets:46`，`export *`）、`FlutterAbilityAndEntryDelegate`（:47）、`FlutterAbilityLaunchConfigs`、`FlutterEngineConfigurator`/`Provider`、`FlutterEntry`、`FlutterManager`、`ExclusiveAppComponent`
- 视图层：`FlutterView`（:99，`export *`，同时导出 `ViewportMetrics`、`FirstFrameListener`、`FirstPreloadFrameListener`）、`FlutterComponent`（:5）、`FlutterPage`（:52）、`FlutterCallbackInformation`、`FlutterRunArguments`、`TextureRegistry`
- 引擎层：`FlutterEngine`（:6）、`FlutterEngineCache`、`FlutterEngineConnectionRegistry`、`FlutterEngineGroup`、`FlutterEnginePreload`、`FlutterEngineGroupCache`、`FlutterNapi`（:12）、`FlutterShellArgs`、`DartExecutor`/`DartCallback`、`FlutterLoader`/`ApplicationInfoLoader`/`FlutterApplicationInfo`
- 通道层：19 个 `systemchannels/*`（`PlatformChannel`、`NavigationChannel`、`AccessibilityChannel`、`TextInputChannel`、`NativeVsyncChannel`、`SplitViewConfigSystemChannel`、`StatusBarClickChannel`…）
- 插件层：`PlatformPlugin`、`TextInputPlugin`、`LocalizationPlugin`、`MouseCursorPlugin`、`PlatformView*`、`Sendable*` 全套
- 工具层：`Log`、`StringUtils`、`PathUtils`、`ToolUtils`、`TraceSection`、`ByteBuffer`

**为什么 AGENTS.md 有「OHOS ArkTS 公有 API 删除需用户确认」这条规则**

`.agents/rules/ohos-arkts-native-public-api-deletion.md` 规定：删除已存在的 `export` 符号前必须问用户。原因完全由本仓结构决定：

1. `index.ets` 是 **HAR 门面**，不是内部模块。删一条 `export *` 等于同时删掉该文件里所有具名导出（例如删 `:46` 会连带 `FlutterAbility`、`FlutterManager` 相关符号），爆炸半径远大于「删一个类」。
2. **下游应用代码不在本仓库**。`flutter create` 生成的模板（`packages/flutter_tools/templates/app/ohos.tmpl/entry/src/main/ets/entryability/EntryAbility.ets.tmpl`）就是 `extends FlutterAbility` + `configureFlutterEngine`；`pages/Index.ets.tmpl` 就是 `FlutterPage({viewId})`。这些是**每个使用者本地**的文件，删符号无法靠 grep 在本树发现调用点。
3. ArkTS/HAR 没有 Java 那套 `@Deprecated` + 二进制兼容的渐进弃用实践，删就是编译期硬失败。
4. 该规则同时留了口子「签名不变的实现修改、未提交的重构不适用」——因为它防的是**契约破坏**，不是防改动。

### 3.6 阶段 F：多实例与多窗口

**一个进程能开多个 FlutterView 吗？能，而且有两级并行。**

1. **多视图（可共享一个引擎）**：`FlutterManager.flutterViewList`（`FlutterManager.ets:38` 的 `Map<String, FlutterView>`，读取用 `:282`）以 `oh_flutter_N` 为 key。一个 `FlutterEngine` 可以被多个 `FlutterView` 附着（`FlutterView.attachToFlutterEngine`（:930）在已附着到**别的**引擎时会先 `detachFromFlutterEngine`（:1023））；`FlutterEngine.visibleHostCount`（:74）+ `hostDidBecomeVisible/Hidden`（:300/:315）就是为「多宿主共享一引擎」设计的引用计数，最后一个宿主隐藏才发 `appIsPaused`。
2. **多引擎（各自独立 isolate）**：`FlutterEngineGroup.createAndRunEngineByOptions`（:66）第一次建引擎，之后 `activeEngines[0].spawn(...)`。`FlutterAbilityLaunchConfigs.EXTRA_CACHED_ENGINE_GROUP_ID` 让不同 Ability 挂到同一个组上。

**`FlutterEngineGroup` 与 `accessibility/multi_instance_xcomp_accessibility` 的配合**

`XComponentAdapter` 持有 `xcomponentMap_`（`ohos_xcomponent_adapter.h`，`std::recursive_mutex xcomponentMap_mutex_`），key 是 `xcomponentId`。`nativeXComponentAttachFlutterEngine(id, shellHolderId)` → `XComponentAdapter::AttachFlutterEngine`（[`ohos_xcomponent_adapter.cpp:96`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L96)）在 map 里按 id 建/取 `XComponentBase`，再 `XComponentBase::AttachFlutterEngine(shellholderId)`（:494）把 **view id ↔ shell holder** 绑死，并 `SetAccessibilityProvider(provider_)`。

无障碍的多实例就在这一层：

- `XComponentBase` 构造（[`ohos_xcomponent_adapter.cpp:476`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L476) 起）在 `OHOS_API_VERSION >= 15` 时用 `dlsym` 加载 `OH_ArkUI_AccessibilityProviderRegisterCallbackWithInstance_` 并 `make_unique<MultiInstanceXCompAccessibility>()`（[`accessibility/multi_instance_xcomp_accessibility.h:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.h#L15)）。
- `BindAccessibilityCallbackWithInstance()`（`.cpp:153`）装配 7 个带 `instanceId` 的回调；注册时（[`ohos_xcomponent_adapter.cpp:631`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L631)）把 `id_.c_str()` 作为 instance 传进去。
- 每个回调第一件事都是 `XComponentAdapter::GetInstance()->GetXcomponentBase(instanceId)`，即**用 xcomponent id 反查是哪个 FlutterView**。
- API < 15 退化为单实例：`AttachFlutterEngine` 里 `if (OHOS_API_VERSION < 15) SetCurrentXcomponentId(id);`，配合 ArkTS 侧 `FlutterPage.ets:61` 的 `flutter.nativeUpdateCurrentXComponentId(this.viewId)` 在可视区变化时手动切「当前实例」。

所以「多窗口」在鸿蒙侧的真正约束不是 Dart isolate，而是 **XComponentAdapter 的 map 是否被正确按 id 注册**：一个进程 N 个 XComponent ↔ N 个 shell holder，靠 id 路由触摸、鼠标滚轮（`nativeXComponentDispatchMouseWheel` 8 参里的 `xcomponentId`）、无障碍与 surface。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `FlutterAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44` | ets | 应用入口，`extends UIAbility implements Host` |
| 2 | `FlutterAbilityAndEntryDelegate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:46` | ets | 宿主与被引擎之间的唯一缝合层 |
| 3 | `FlutterAbilityLaunchConfigs` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityLaunchConfigs.ets:21` | ets | Want key / 默认值契约 |
| 4 | `onCreate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:85` | ets | 建 delegate、setupFlutterEngine、并在 :104 提前跑 Dart 入口 |
| 5 | `onWindowStageCreate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:165` | ets | createView + loadContent(pages/Index, {viewId}) |
| 6 | `onForeground` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:214` | ets | → delegate.onShow → hostDidBecomeVisible → appIsResumed |
| 7 | `onDestroy` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:130` | ets | flutterView.onDestroy + delegate.onDetach + release |
| 8 | `onConfigurationUpdate` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:522` | ets | 热更新 SettingsChannel / fontWeightScale / locale |
| 9 | `Host` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:657` | ets | Ability 与 Entry 共用的策略接口 |
| 10 | `setupFlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:207` | ets | 引擎来源四级优先级（cache→host→group→新建） |
| 11 | `doInitialFlutterViewRun` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:117` | ets | setInitialRoute + executeDartEntrypoint |
| 12 | `onDetach` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityAndEntryDelegate.ets:327` | ets | detachFromAbility / detachFromFlutterEngine / 条件 destroy |
| 13 | `FlutterEntry` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterEntry.ets:35` | ets | 页面级宿主，`aboutToAppear` 驱动同一 delegate |
| 14 | `FlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:71` | ets | 一个 Dart 执行环境 + 通道 + NAPI |
| 15 | `constructor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:112` | ets | 4 参：context / flutterLoader / flutterNapi / platformViewsController，只接线不启动 |
| 16 | `init` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:145` | ets | 建 14 个 channel、注册 lifecycle listener、attachToNapi |
| 17 | `destroy` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:481` | ets | 8 步有序释放，末步 nativeDestroy |
| 18 | `onPreEngineRestart` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:450` | ets | 由 C++ 触发，转发给全部 EngineLifecycleListener |
| 19 | `FlutterEngineGroup` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineGroup.ets:37` | ets | 组内首个新建、其后 spawn 共享资源 |
| 20 | `createAndRunEngineByOptions` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineGroup.ets:66` | ets | activeEngines.length==0 建引擎，否则 activeEngines[0].spawn |
| 21 | `FlutterEngineCache` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineCache.ets:24` | ets | 按 id 复用已建引擎 |
| 22 | `FlutterEngineGroupCache` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngineGroupCache.ets:20` | ets | 按 id 复用引擎组 |
| 23 | `FlutterEnginePreload` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEnginePreload.ets:29` | ets | 静态预热：NAPI + xComponentPreDraw + setViewportMetrics |
| 24 | `preLoadFlutterNapi` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEnginePreload.ets:148` | ets | 优先复用 Cache/GroupCache，否则 getPreloadFlutterNapi |
| 25 | `FlutterNapi` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:58` | ets | ArkTS↔C++ 主门面（非唯一） |
| 26 | `hasInit` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:59` | ets | `private static`，使 VM 初始化成为进程级一次性 |
| 27 | `init` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117` | ets | 6 形参 + productModel → nativeInit；:124 二次调用告警 |
| 28 | `nativeShellHolderId` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:63` | ets | C++ OHOSShellHolder* 的 int64 形态，跨语言句柄 |
| 29 | `attachToNative` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:160` | ets | nativeAttach(this) 取回 shell 句柄 |
| 30 | `spawn` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:436` | ets | 消费 nextSpawnNapi 或 nativeSpawn 派生新 NAPI |
| 31 | `preSpawn` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:488` | ets | 预建并挂 nextSpawnNapi，供下次 spawn 取走 |
| 32 | `handlePlatformMessage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:540` | ets | C++ 反向调用的下行入口；未 ready 时进 pendingMessages |
| 33 | `onFirstFrame` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:588` | ets | 首帧/预载首帧回调，按 shellHolderId 分发给各 FlutterView |
| 34 | `onTouchEvent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074` | ets | 触摸下行入口，转 TouchEventProcessor（FLOW-08） |
| 35 | `FlutterView` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:288` | ets | 1483 行控制器：视口/window 监听/surface/输入插件 |
| 36 | `attachToFlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:930` | ets | 唯一的全屏 onAreaChange 调用点（:966）与 xComponent 附着 |
| 37 | `onSurfaceCreated` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1112` | ets | 用 generation token 防陈旧 onDestroy 解绑当前 surface |
| 38 | `onAreaChange` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1154` | ets | 9 个入口收敛的幂等视口重算函数 |
| 39 | `updateViewportMetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:1265` | ets | 唯一出口，摊平成 nativeSetViewportMetrics 的 20 参 |
| 40 | `onDevicePixelRatioChange` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:412` | ets | DPI 缩放事件源（onAreaChange 调用点 :448） |
| 41 | `avoidAreaChangeCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:526` | ets | 安全区/系统栏事件源（调用点 :554） |
| 42 | `windowSizeChangeCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:557` | ets | 窗口尺寸事件源（调用点 :588） |
| 43 | `displayChangeCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:601` | ets | 显示器/折叠事件源（调用点 :624） |
| 44 | `keyboardHeightChangeCallback` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:628` | ets | 软键盘事件源（调用点 :637） |
| 45 | `setActive` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:806` | ets | 回前台首次激活重算（调用点 :811） |
| 46 | `FlutterPage` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:92` | ets | 页面级 ArkUI 容器，开发者唯一需要写的视图 |
| 47 | `FlutterSurface` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:19` | ets | 真正创建 XComponent，onLoad/onDestroy 接 surface 生命周期 |
| 48 | `XComponentStruct` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/component/XComponentStruct.ets:17` | ets | TEXTURE 型 XComponent 封装，全树无调用者 |
| 49 | `FlutterComponent` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/component/FlutterComponent.ets:12` | ets | 占位组件（只画 Text("xxx")），导出但无引用 |
| 50 | `createFlutterView` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterManager.ets:306` | ets | 生成 oh_flutter_N 并注册进 flutterViewList |
| 51 | `FlutterAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/index.ets:46` | ets | 公有导出面：`export *` 于宿主层 |
| 52 | `FlutterView` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/index.ets:99` | ets | 公有导出面：连 ViewportMetrics/FirstFrameListener 一起导出 |
| 53 | `nativeInit` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20) | cpp | 导出表首条，`OhosMain::NativeInit` |
| 54 | `nativeSetFontWeightScale` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:203`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L203) | cpp | 重复注册点（:160 已有一次），77 唯一名/78 条目 |
| 55 | `OhosMain::NativeInit` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195) | cpp | nativeInit 的真实实现，7 参 |
| 56 | `nativeAttach` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610) | cpp | 以 argv[0] 建引用、取 uv loop、建第一个 OHOSShellHolder |
| 57 | `nativeSetViewportMetrics` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:916`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L916) | cpp | argc=20，与 ArkTS 19 实参 + shellHolderId 对齐 |
| 58 | `nativeXComponentAttachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2113) | cpp | 参数顺序 (xcomponentId, shellHolderId) |
| 59 | `XComponentAdapter::AttachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:96`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L96) | cpp | 按 id 在 xcomponentMap_ 建/取节点，API<15 时 SetCurrentXcomponentId |
| 60 | `XComponentBase::AttachFlutterEngine` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494) | cpp | `std::stoll(shellholderId_)` → OHOSShellHolder*，绑定 view↔shell |
| 61 | `FlutterViewHandlePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:338`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L338) | cpp | InvokeJsMethod("handlePlatformMessage",4) 的发出者 |
| 62 | `FlutterViewOnPreEngineRestart` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:413`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L413) | cpp | 热重载/引擎重启时反向调用 ArkTS |
| 63 | `PlatformMessageHandlerOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) | cpp | DoesHandlePlatformMessageOnPlatformThread()=true，PostTask 到 ArkTS 线程 |
| 64 | `MultiInstanceXCompAccessibility` | [`engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.h:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.h#L15) | cpp | API 15 起按 instanceId 路由无障碍回调 |
| 65 | `BindAccessibilityCallbackWithInstance` | [`engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp:153`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/multi_instance_xcomp_accessibility.cpp#L153) | cpp | 装配 7 个带 instanceId 的回调 |
| 66 | `nativeInit` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:72` | ets | NAPI 类型声明（7 参，与 [library_loader.cpp:20](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20) 对应） |
| 67 | `nativeSetViewportMetrics` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:202` | ets | 声明 20 参，与 cpp argc=20 一致 |
| 68 | `nativeXComponentAttachFlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets:222` | ets | 声明 (xcomponentId, nativeShellHolderId)，与 cpp 读参顺序一致 |

## 5. 三语言边界说明

本流程是 ets 主场，但每个 ets 动作都必须落到一个 cpp 符号上。**成对的 ets/cpp 锚点**：

逐对列出（每对给 ets 与 cpp 两个锚点，均为完整相对路径）：

**对 1 · init**　ets `FlutterNapi.init` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117`
→ cpp `OhosMain::NativeInit` @ [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195)（注册于 [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20)）。
同步 NAPI 调用。ets 6 形参 + `deviceInfo.productModel` = 7 实参；cpp `napi_get_cb_info` 取 7，`param[0]`(context) 不读。

**对 2 · attach**　ets `FlutterNapi.attachToNative` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:160`
→ cpp `nativeAttach` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610)。
传 `this` 作 argv[0]，cpp `napi_create_reference` 持有该 ArkTS 对象，之后所有反向回调都打到它；返回 int64 shell 句柄。

**对 3 · spawn**　ets `FlutterNapi.spawn` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:436`
→ cpp `nativeSpawn` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:755`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L755)。
6 参，最后一个是新建的 ArkTS `FlutterNapi` 对象；cpp 同样对它建引用，实现「一个 shell 一个 JS 门面」。

**对 4 · spawnAsync**　ets `FlutterNapi.spawnAsync` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:462`
→ cpp `nativeSpawnAsync` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3442`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3442)（argc=6，返回 Promise，ets `.then(shellHolderId => ...)` 回填句柄）。

**对 5 · 视口**　ets `FlutterNapi.setViewportMetrics` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:394`
→ cpp `nativeSetViewportMetrics` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:916`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L916)。
ets 19 实参（无 shellHolderId 形参，调用时前置 `this.nativeShellHolderId!`）= 20；cpp argc=20；`index.d.ets` 声明 20 参，三方一致。

**对 6 · 视图绑定**　ets `FlutterNapi.xComponentAttachFlutterEngine` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:770`
→ cpp `nativeXComponentAttachFlutterEngine` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2113)
→ cpp `XComponentAdapter::AttachFlutterEngine` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:96`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L96)。
两者都是 `(xcomponentId, shellHolderId)` 顺序，`index.d.ets` 一致。

**对 7 · 预绘**　ets `FlutterNapi.xComponentPreDraw` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:780`
→ cpp `nativeXComponentPreDraw` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2159`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2159)。
4 参 `(xcomponentId, shellHolderId, width, height)`；注意 cpp 函数头注释写「nativeShellHolderId 在前」是**错的注释**，代码读 args[0] 为 id。

**对 8 · 下行平台消息**　ets `FlutterNapi.handlePlatformMessage` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:540`
→ cpp `FlutterViewHandlePlatformMessage` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:338`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L338)。
反向：cpp `InvokeJsMethod(ref_napi_obj_, "handlePlatformMessage", 4)`；经 `PlatformMessageHandlerOHOS` PostTask 到 ArkTS 线程。

**对 9 · 首帧**　ets `FlutterNapi.onFirstFrame` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:588`
→ cpp `FlutterViewOnFirstFrame` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:394`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L394)。
反向，1 参 `is_preload`；ets 里据此置 `isPreloadedFlutterUi` / `isDisplayingFlutterUi` 并分发到各 FlutterView。

**对 10 · 引擎重启**　ets `FlutterNapi.onPreEngineRestart` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:610`
→ cpp `FlutterViewOnPreEngineRestart` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:413`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L413)。
反向，0 参；ets → EngineLifecycleListener → PlatformViewsController。

**对 11 · 触摸**　ets `FlutterNapi.onTouchEvent` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:1074`
→ cpp `FlutterViewOnTouchEvent` @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:495`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L495)。
反向，1 参 `Array<string>`（cpp 逐项 `napi_create_string_utf8` 拼数组）；实际触摸原始采集在 `XComponentBase::OnDispatchTouchEvent`（[`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:753`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L753)），FLOW-08 接手。

**对 12 · 句柄语义对账**　ets `FlutterNapi.isAttached` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:272`
→ cpp `XComponentBase::AttachFlutterEngine` @ [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494)。
ets 视为不透明 int64，cpp `std::stoll` + `reinterpret_cast<OHOSShellHolder*>` —— 这就是「句柄即指针」的硬证据。

**对 13 · 无障碍四连（越轨）**　ets `AccessibilityChannel.announce` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/AccessibilityChannel.ets:194`
→ cpp `nativeAccessibilityAnnounce` @ [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:188`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L188)。
同族还有 onTap/onLongPress/onTooltip（ets `:203/:212/:221`，cpp [`library_loader.cpp:191/194/197`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L191)）。**绕过 FlutterNapi** 直接调 `flutter.native*`，自己拼 shell 句柄。

**对 14 · 当前实例切换（越轨）**　ets `flutter.nativeUpdateCurrentXComponentId` 调用点 @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterPage.ets:61`
→ cpp 同名实现 @ [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:2926`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2926)（导出注册于 [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:214`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L214)）。
UI 文件直接 import libflutter，用于 API<15 的可视区切换；`index.d.ets:539` 声明 `(xcomponent_id)` 1 参，一致。

**对 15 · 无句柄纯函数**　ets `StringUtils` @ `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/util/StringUtils.ets:24`
→ cpp `nativeEncodeUtf8` @ [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:149`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L149)（`nativeDecodeUtf8` 在 `:151`，ets 侧 `:36/:48`）。
唯一**不需要 shell 句柄**的原生族，纯函数，供所有通道编解码用。

**语言边界的三种形态**（这是本流程最值得记住的结构）：

1. **ArkTS 主调、C++ 被调**（同步 NAPI）：init / attach / spawn / setViewportMetrics / 纹理族。返回 int 或 Promise。
2. **C++ 主调、ArkTS 被调**（`InvokeJsMethod` 打回）：`handlePlatformMessage` / `handlePlatformMessageResponse` / `onFirstFrame` / `onPreEngineRestart` / `onTouchEvent` / `onMouseEvent` / `onAxisEvent`。C++ 侧全部靠 `nativeAttach` 时保存的 `ref_napi_obj_`（`napi_create_reference`）找到目标对象，所以**句柄与会话必须一一对应**，这也是 `nativeShellHolderId` 必须随 view 走的原因。
3. **ArkTS 越轨直连**：`AccessibilityChannel` / `StringUtils` / `FlutterPage` 三处不走门面。它们能工作，但绕过了 `isAttached()` 与 `ensureRunningOnMainThread()` 的守卫。

### 5.1 NAPI 导出表 ↔ 类型声明的完整一致性核对

三方数据（脚本机械比对，非目测）：

- **A = 实现导出表**：[`library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) 的 `napi_property_descriptor desc[]`，78 条目 / **77 唯一名**（`nativeSetFontWeightScale` 在 :160 与 :203 各注册一次）。
- **B = 类型声明**：`flutter_embedding/flutter/src/main/cpp/types/libflutter/index.d.ets`（577 行），**64 条** `export const native*`。
- **C = ArkTS 实际调用点**：全树 `grep flutter.native*`，**67 处 / 64 唯一名**。

比对结果：

| 关系 | 数量 | 结论 |
|---|---|---|
| B 有、A 无（声明了但没实现） | **0** | 无悬空声明 ✅ |
| C 有、A 无（调用了但没实现） | **0** | 不会运行期 undefined ✅ |
| C 有、B 无（调用但缺声明） | **0** | 见下「结构性原因」 |
| A 有、B 无（实现了但没声明） | **13** | 见下表，bug 线索 |
| A 有、C 无（实现了但 ArkTS 从不调用） | **13**（与上同一批） | 这批 native 在本仓是「只导不调」 |

**「实现了但没声明」的 13 项**（同时也就是「ArkTS 从不调用」的 13 项）：

逐项（导出锚点均指 `engine/src/flutter/shell/platform/ohos/library_loader.cpp` 的对应行）：

1. `nativeCleanupMessageData` — [`library_loader.cpp:57`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L57)（cpp 有实现 [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:1157`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1157)，argc=1）
2. `nativeDeferredComponentInstallFailure` — [`library_loader.cpp:79`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L79)（argc=3，延迟组件失败通知）
3. `nativeFlutterTextUtilsIsEmoji` — [`library_loader.cpp:87`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L87)（与 `nativeUnicodeIsEmoji`（`:170`）功能重叠）
4. `nativeFlutterTextUtilsIsEmojiModifier` — [`library_loader.cpp:90`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L90)（重叠 `:173`）
5. `nativeFlutterTextUtilsIsEmojiModifierBase` — [`library_loader.cpp:92`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L92)（重叠 `:176`）
6. `nativeFlutterTextUtilsIsVariationSelector` — [`library_loader.cpp:95`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L95)（重叠 `:179`）
7. `nativeFlutterTextUtilsIsRegionalIndicator` — [`library_loader.cpp:98`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L98)（重叠 `:181`）
8. `nativeGetIsSoftwareRenderingEnabled` — [`library_loader.cpp:38`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L38)（无 ArkTS 消费者）
9. `nativeGetPixelMap` — [`library_loader.cpp:81`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L81)（cpp 实现直接 `return nullptr`，形同空壳）
10. `nativeLoadDartDeferredLibrary` — [`library_loader.cpp:73`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L73)（argc=3，动态库加载）
11. `nativeMarkTextureFrameAvailable` — [`library_loader.cpp:144`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L144)（argc=2，**外部纹理路径未见使用**，需 FLOW-09 确认）
12. `nativeNotifyLowMemoryWarning` — [`library_loader.cpp:84`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L84)（见 open_questions：ArkTS 侧同名方法体为空，内存压力断链）
13. `nativeUpdateOhosAssetManager` — [`library_loader.cpp:76`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L76)（无 ArkTS 消费者）

**为什么「C 有、B 无」是 0**：因为 `FlutterNapi.ets:7` 的 `import flutter from 'libflutter.so'` 走的是 `oh-package.json5` 里 `"@types/libflutter.so": "file:./src/main/cpp/types/libflutter"` 这条**类型桩**，ArkTS 编译器只认 `index.d.ets`。任何调用未声明成员的代码都过不了编译，所以这一项结构上必然为 0 —— 反过来也说明**那 13 个未声明项在 ArkTS 侧永远调不到**，只能用别的手段（比如 `AccessibilityChannel` 那样也走类型桩，同样调不到）。

**另一类不一致（签名级，非名字级）**：

- `nativeSetAccessibilityFeatures`：`index.d.ets:470` 声明 `(accessibilityFeatureFlags, responseId)`；`FlutterNapi.ets:663` 按此调用；但 cpp 实现（[`platform_view_ohos_napi.cpp:1384`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L1384)）argc=2 却把 `args[0]` 读成 `shell_holder`、`args[1]` 读成 `flags`。**名字对得上、语义对不上**，一旦有调用者就会把 flags 当指针 `reinterpret_cast`。目前 `AccessibilityChannel.onOhosAccessibilityFeatures`（:115）在本树无调用者，属于休眠 bug。
- `nativeXComponentPreDraw`：cpp 函数头注释（`platform_view_ohos_napi.cpp` 内「@param nativeShellHolderId / @param xcomponentId」）与实现读参顺序（args[0]=id）相反；`index.d.ets:231` 与 ets 调用点都是 `(id, shellHolderId, w, h)`，**实现与声明一致、注释错**。

## 6. 与 Android/iOS 实现的差异

| 维度 | Android | iOS | OHOS（本树） |
|---|---|---|---|
| 应用入口 | `FlutterActivity extends Activity` @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java:211`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivity.java#L211) | `FlutterViewController` @ [`engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm:162`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/framework/Source/FlutterViewController.mm#L162)（`initWithEngine:` @ :178） | `FlutterAbility extends UIAbility` @ `.../ets/embedding/ohos/FlutterAbility.ets:44` |
| 语言 | Java（部分 Kotlin） | Objective-C++ | **ArkTS**（`.ets`，TypeScript 方言 + ArkUI 装饰器） |
| 缝合层 | `FlutterActivityAndFragmentDelegate` @ [`FlutterActivityAndFragmentDelegate.java:75`](../../../flutter_ohos/engine/src/flutter/shell/platform/android/io/flutter/embedding/android/FlutterActivityAndFragmentDelegate.java#L75) | VC 自身承担（无独立 delegate） | `FlutterAbilityAndEntryDelegate` @ `.../FlutterAbilityAndEntryDelegate.ets:46`（Ability 与 Entry 两种宿主共用） |
| 视图载体 | `FlutterView extends FrameLayout` @ `.../android/FlutterView.java:109`，内部选 SurfaceView/TextureView | `FlutterView`（UIView 子类）+ `FlutterMetalView`/`FlutterOpenGLView` | **`FlutterView` 是纯 class**（`view/FlutterView.ets:288`），实际像素由 ArkUI `XComponent({type: SURFACE\|TEXTURE, libraryname:'flutter'})`（`FlutterPage.ets:19` 的 `FlutterSurface`）承载 |
| 跨语言机制 | JNI（`flutter/platform_view_android_jni_impl.cc` + `@JNI` 注解） | 直接 C++（同一进程同一语言，无 FFI 层） | **NAPI**（`library_loader.cpp` 导出 78 条 + `index.d.ets` 类型桩） |
| 引擎句柄形态 | `long nativeShellHolderId`（JNI 里 `reinterpret_cast`） | 直接持有 C++ 对象指针 | `nativeShellHolderId: number`，cpp 侧 `std::stoll` 后 `reinterpret_cast<OHOSShellHolder*>`（[`ohos_xcomponent_adapter.cpp:494`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L494)） |
| 视图尺寸/安全区 | `View.onSizeChanged` + `OnApplyWindowInsetsListener` 单一入口 | `viewDidLayoutSubviews` + safeAreaInsets | **9 个 `onAreaChange` 调用点**收敛到 `FlutterView.ets:1154`（ArkUI 把尺寸/安全区/键盘/折叠/DPI 拆成 6 个事件源） |
| 线程模型 | UI 线程 + platform 线程 + raster/io（独立） | platform 线程即主线程，UI 线程独立 | **默认合并 UI/Platform**（`merged_platform_ui_thread`，FLOW-04 已确认），`PlatformMessageHandlerOHOS` 还显式声明在 platform 线程处理 |
| 预热 | `FlutterEngineCache` + `FlutterEngineGroup` | `FlutterEngineGroup` | 同样两者，**外加 `FlutterEnginePreload`（静态、可 `xComponentPreDraw` 预绘到指定 viewId）** |
| 多实例无障碍 | Android AccessibilityNodeInfo（单进程单 provider） | UIAccessibility（单进程） | API 15 起 `MultiInstanceXCompAccessibility` **按 xcomponent instanceId 路由**，因为一个进程可能有 N 个 XComponent |

**为什么 OHOS 会比 Android 多一层 ArkTS（而不是「照抄 Java」）**

1. **语言不可选**。鸿蒙应用层只跑 ArkTS/ArkUI（`UIAbility`、`XComponent` 都是 ArkTS 声明式 API），C++ 无法直接操作 ArkUI 组件树；`UIAbility` 的生命周期回调只能写在 `.ets` 里。iOS 能省掉这层是因为 ObjC 与 C++ 可直接互调；Android 需要 JNI 但至少 UI 层是 JVM 语言；OHOS 的 UI 层是**声明式框架 + 独立运行时**，必须有一个「把 ArkUI 事件翻译成引擎调用」的宿主层。
2. **声明式 UI 的代价**。Android 用命令式 `View` 可以 `addView`/`setLayoutParams`；ArkUI 里 view 由 `build()` 描述，父组件无法命令式改子组件。因此鸿蒙版必须发明 `DVModel`（`view/DynamicView/dynamicView.ets:166` 的 `DynamicView` + `PlatformViewsController.getRootDvModel()` @ `:875`）这个**数据模型桥**，让 C++ 的 PlatformView 通过改模型驱动 ArkUI 重绘——这在 Android 是 `PlatformViewWrapper.addView` 直接搞定的事。
3. **两种宿主粒度**。Android 有 Activity 和 Fragment 两级（`FlutterActivity` / `FlutterFragment`），iOS 只有 VC。鸿蒙对应 Ability 和「页面/Entry」两级（`FlutterAbility` :44 / `FlutterEntry` :35），两者都要能持引擎，所以 delegate 必须独立于宿主存在——这一点和 Android 的 `FlutterActivityAndFragmentDelegate` 同构，是**跨平台共性而非 OHOS 特有**。
4. **NAPI 只有函数、没有对象模型**。JNI 能 `GetObjectClass`+`CallVoidMethod` 得到丰富的对象交互，NAPI 侧 `library_loader.cpp` 只导出扁平函数表（78 条），因此所有「对象」语义（引擎、view、纹理、通道）都必须在 ArkTS 侧用 `FlutterNapi` 实例 + `nativeShellHolderId` 手工建模。这是 `FlutterNapi` 变成 1261 行巨型门面的根本原因。

## 7. 与其他流程的衔接

| 方向 | anchor_id | 衔接内容 | 对端锚点 |
|---|---|---|---|
| in | `H-INIT-TO-ARKTS` | FLOW-04 建好 `g_flutter_main` 单例与第一个 `OHOSShellHolder`，本流程拿到 `nativeInit` 返回值 0 后置 `hasInit`，再由 `nativeAttach` 换取 shell 句柄 | `FlutterNapi.init` @ `.../embedding/engine/FlutterNapi.ets:117`；`attachToNative` @ `:160` |
| out | `H-ARKTS-TO-SURFACE` | `FlutterSurface.onLoad` → `FlutterView.onSurfaceCreated`（:1112）→ `xComponentAttachFlutterEngine(viewId)`，把「哪个 XComponent」与「哪个 shell」绑定；此后 surface 的 `OHNativeWindow` 由 C++ 侧接走 | `nativeXComponentAttachFlutterEngine` @ [`napi/platform_view_ohos_napi.cpp:2113`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2113) → `XComponentAdapter::AttachFlutterEngine` @ [`ohos_xcomponent_adapter.cpp:96`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L96) → `XComponentBase::AttachFlutterEngine` @ `:494` |
| out | `H-ARKTS-TO-INPUT` | C++ 用 `InvokeJsMethod("onTouchEvent"/"onMouseEvent"/"onAxisEvent")` 把原始事件打回 ArkTS，`FlutterNapi` 转 `TouchEventProcessor`，再按 `DVModel` 的 platform view 命中测试分发给 ArkUI 节点 | `FlutterNapi.onTouchEvent` @ `.../embedding/engine/FlutterNapi.ets:1074`；发出方 `FlutterViewOnTouchEvent` @ [`napi/platform_view_ohos_napi.cpp:495`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L495)（采集在 `XComponentBase::OnDispatchTouchEvent` @ [`ohos_xcomponent_adapter.cpp:753`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L753)） |
| out | `H-ARKTS-TO-SURFACE`（补充，surface 生命周期回收侧） | `FlutterSurface.onDestroy` → `FlutterView.onSurfaceDestroyed(token)`（:1130）→ `xComponentDetachFlutterEngine` 与 `platformViewsController.detachFromView()`；generation token 防陈旧回调解绑新 surface | `nativeXComponentDetachFlutterEngine` @ [`napi/platform_view_ohos_napi.cpp:2219`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L2219) |

> 本流程与 `H-INIT-TO-RENDER` / `H-INIT-TO-VSYNC` / `H-INIT-TO-CHANNEL` 只是消费方（引擎对象由 FLOW-04 交出后，本层通过 `FlutterEngine.getFlutterRenderer()` / `getNativeVsyncChannel()` / 各 systemchannel 使用），不产生新的 handoff。`H-SURFACE-TO-PLATFORMVIEW` 属于 FLOW-06 → FLOW-09，本流程只在 `PlatformViewsController.getRootDvModel()`（`plugin/platform/PlatformViewsController.ets:875`）处被调用，不越界。

## 8. open_questions

1. **`onAreaChange` 调用点数**：任务书说「10+ 次」，实测 `grep -n onAreaChange view/FlutterView.ets` = 10 行，其中 `:1154` 为定义，**9 个调用点**。已在 §3.4 按 9 点逐个解释。
2. **低内存链路断开**：`FlutterNapi.notifyLowMemoryWarning`（:259）→ `this.nativeNotifyLowMemoryWarning`（:224，**空方法体**）；而 C++ 侧 `nativeNotifyLowMemoryWarning` 在 [`library_loader.cpp:84`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L84) 确实导出、`index.d.ets` 却未声明。结果：`FlutterAbility.onMemoryLevel`（:510）→ delegate `onLowMemory`（:364）→ 只剩 `SystemChannel.sendMemoryPressureWarning()` 一条有效路径，native 侧的 `Dart_NotifyLowMemory` 永远收不到。是有意简化还是漏接线？
3. **语义动作链路断开**：`FlutterNapi.dispatchSemanticsAction`（:688）→ `this.nativeDispatchSemanticsAction`（:705，**空方法体**），且该名字既不在导出表也不在 `index.d.ets`。是否已由 C++ 的 `ohos_semantics_bridge` 直接接管（需 FLOW-10 交叉确认）？若否，ArkUI 无障碍的点击动作永远到不了 Flutter。
4. **`nativeSetAccessibilityFeatures` 三方签名不一致**：声明/调用是 `(flags, responseId)`，实现读 `args[0]=shell_holder, args[1]=flags`。当前无调用者（`AccessibilityChannel.onOhosAccessibilityFeatures` :115 无引用），属休眠 bug；一旦启用会 `reinterpret_cast` 一个 flags 值当指针。
5. **Dart 入口早于窗口**：`FlutterAbility.ets:104` 在 `onCreate` 内调 `delegate.onWindowStageCreate()`，使 `doInitialFlutterViewRun`（delegate :117）在真正的 `onWindowStageCreate`（:165）之前执行 `executeDartEntrypoint`。此时尚无 `FlutterView`、无 surface。Dart 侧若在首帧前读 `MediaQuery`/`window` 会不会拿到零值？需真机验证。
6. **13 个「只导不调」native**：见 §5.1 表。其中 5 个 `nativeFlutterTextUtils*` 与 5 个 `nativeUnicodeIs*` 功能重叠，疑似旧接口残留；`nativeGetPixelMap` 实现直接 `return nullptr`；`nativeMarkTextureFrameAvailable` 在外部纹理路径未见使用（需 FLOW-09 确认是否走别的函数）。这批是否应清理？清理受 AGENTS.md「OHOS ArkTS 公有 API 删除需用户确认」约束（虽然它们不在 `index.ets` 导出面，但在 `library_loader.cpp` 的 ABI 面上）。
7. **预热入口悬空**：`FlutterEnginePreload.preloadEngine/preLoadFlutterNapi` 在本树只有 `src/ohosTest/ets/test/embedding/engine/FlutterEnginePreload.test.ets` 引用；`FlutterAbility` / `FlutterEntry` / `FlutterManager` 都不调用。生产路径上「预热」到底由谁触发——由应用自行调用静态方法，还是靠 `cached_engine_id` 走 Cache 就算预热？
8. **死导出**：`FlutterComponent`（`component/FlutterComponent.ets:12`，只画 `Text("xxx")`）与 `XComponentStruct` / `BuildXComponentStruct`（`component/XComponentStruct.ets:17/:63`）全树无引用，却前者经 `index.ets:5` 对外导出。是给未来留位，还是可以删？
9. **合并线程下的 ArkTS 回调成本**：OHOS 默认 `merged_platform_ui_thread`（FLOW-04 事实 3），`PlatformMessageHandlerOHOS` 又显式 `PostTask` 到 `nativeAttach` 记录的 ArkTS uv loop。二者是否恒为同一线程、以及 ArkTS 侧 `handlePlatformMessage` 的同步耗时会否直接体现为 Dart 掉帧，本树无法运行验证。
