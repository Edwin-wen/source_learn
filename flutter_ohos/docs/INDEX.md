---
doc_id: INDEX
title: Flutter OHOS 源码探索 · 总索引
owner: lead
status: done                    # planned | in-progress | done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
---

# Flutter OHOS 源码探索 · 总索引（INDEX.md）

> 本文件是 10 份流程文档的**唯一入口**。它回答三个问题：
> ① 这 10 份文档怎么串起来；② 我想搞懂某个具体问题该读哪几份；③ 哪些结论有前提条件。
>
> **当前状态：全部完成。** 10 份流程文档 + 983 条锚点，`verify_anchors.py` **983/983 通过**。

---

## 一、10 条流程清单

| ID | 流程 | 文档 | Agent | 状态 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 工程结构总览与三语言边界地图 | [01-repo-map.md](01-repo-map.md) | `flow-map` | ✅ **done**（65 锚点全过）|
| FLOW-02 | 工具链：`flutter create/build` 的鸿蒙分支 | [02-tool-build-pipeline.md](02-tool-build-pipeline.md) | `flow-tool` | ✅ **done**（64 锚点全过）|
| FLOW-03 | 设备：hdc 部署、启动与调试通道 | [03-device-deploy.md](03-device-deploy.md) | `flow-device` | ✅ **done**（64 锚点全过）|
| FLOW-04 | 引擎启动：从 libflutter.so 加载到 Shell 创建 | [04-engine-init.md](04-engine-init.md) | `flow-engine-init` | ✅ **done**（71 锚点全过）|
| FLOW-05 | ArkTS 宿主层：UIAbility → XComponent → FlutterView | [05-arkts-embedding.md](05-arkts-embedding.md) | `flow-arkts-host` | ✅ **done**（68 锚点全过）|
| FLOW-06 | 渲染与上屏：XComponent Surface 到 GPU | [06-render-and-surface.md](06-render-and-surface.md) | `flow-render` | ✅ **done**（128 锚点全过）|
| FLOW-07 | Vsync 与帧调度 | [07-vsync-and-frame.md](07-vsync-and-frame.md) | `flow-vsync` | ✅ **done**（163 锚点全过）|
| FLOW-08 | 输入：触摸/键鼠/轴事件 | [08-input-events.md](08-input-events.md) | `flow-input` | ✅ **done**（86 锚点全过）|
| FLOW-09 | 平台通道、插件与外部纹理 | [09-platform-channels.md](09-platform-channels.md) | `flow-channel` | ✅ **done**（183 锚点全过）|
| FLOW-10 | 无障碍语义树与测试/CI体系 | [10-accessibility-and-ci.md](10-accessibility-and-ci.md) | `flow-a11y-test` | ✅ **done**（91 锚点全过） |

配套文件：

- [plan/00-execution-plan.md](../plan/00-execution-plan.md) —— 执行计划（为什么是这 10 条、批次、验收标准）
- [plan/01-contract.md](../plan/01-contract.md) —— 流程契约（边界、handoff 锚点、文档格式）
- [plan/02-agent-prompts.md](../plan/02-agent-prompts.md) —— 10 个子 Agent 完整提示词
- [plan/03-run-log.md](../plan/03-run-log.md) —— 执行日志（批次、偏差、契约修订）
- `_audit.md` —— 锚点机械校验报告（S8 阶段生成）
- `verify_anchors.py` —— 锚点校验器（已可用）

---

## 二、全景衔接图

```mermaid
flowchart TD
    subgraph 构建与部署["① 构建 → 部署"]
        F01["FLOW-01<br/>三语言边界地图"]
        F02["FLOW-02<br/>工具链 build hap"]
        F03["FLOW-03<br/>hdc 部署启动"]
        F01 -->|"H-MAP-TO-TOOL"| F02
        F02 -->|"H-TOOL-TO-BUILD / H-BUILD-TO-DEPLOY"| F03
    end

    subgraph 启动["② 引擎启动"]
        F04["FLOW-04<br/>nativeInit → Shell::Spawn"]
    end

    subgraph 宿主["③ ArkTS 宿主层"]
        F05["FLOW-05<br/>UIAbility/XComponent/FlutterView"]
        F04 -->|"H-INIT-TO-ARKTS"| F05
    end

    subgraph 运行时["④ 运行时三条动脉"]
        F06["FLOW-06<br/>Surface & GPU"]
        F07["FLOW-07<br/>Vsync & 帧调度"]
        F08["FLOW-08<br/>输入事件"]
        F09["FLOW-09<br/>平台通道/插件/纹理"]
        F06 -->|"H-SURFACE-TO-PLATFORMVIEW"| F05
        F05 -->|"H-ARKTS-TO-SURFACE"| F06
        F04 -->|"H-INIT-TO-RENDER"| F06
        F04 -->|"H-INIT-TO-VSYNC"| F07
        F04 -->|"H-INIT-TO-CHANNEL"| F09
        F05 -->|"H-ARKTS-TO-INPUT"| F08
        F07 -->|"H-VSYNC-TO-INPUT"| F08
        F06 -->|"H-RENDER-TO-TEXTURE"| F09
    end

    subgraph 验证["⑤ 验证"]
        F10["FLOW-10<br/>无障碍 + 测试/CI"]
    end

    F03 --> F04
    F08 -.-> F10
    F09 -.-> F10
    F06 -.-> F10

    classDef upstream fill:#eef,stroke:#66a
    classDef ohos fill:#ffe,stroke:#aa6
    class F01,F02,F03 upstream
    class F04,F05,F06,F07,F08,F09,F10 ohos
```

**读图要点**：
- 实线 = 有冻结的 handoff 锚点（可直接跳转定位）。
- 虚线 = 概念关联（FLOW-10 校验其余流程的外部契约，不反向依赖）。
- **FLOW-04 扇出最广**（4 条出边），说明「引擎启动」是理解整个宿主层的前提。

---

## 三、按场景的阅读路径

### 路径 A：我想懂一个 HAP 是怎么产生的
`01` → `02` → `03`
> 从 `flutter build hap` 命令到 `.hap` 落盘、再到 hdc 推进设备被拉起。
> 关键锚点：`OhosWorkflow` → `OhosBuilder.buildHap` → `assembleHap` → `OhosDevice.installApp`。

### 路径 B：我想在鸿蒙应用里嵌入 Flutter
`01` → `05` → `04` → `06`
> 先看 ArkTS 侧怎么用 `FlutterAbility`/`FlutterView`（应用开发者视角），
> 再往下看 `nativeInit`/`nativeSpawn` 建 Shell（宿主视角），最后看 XComponent 怎么承载画面。
> **顺序不能反**：先建立「我的代码长什么样」，再看「引擎怎么配合」。

### 路径 C：我的动画卡顿 / 掉帧
`07` → `06` → `04`
> vsync 从 ArkUI 来 → `VsyncWaiterOHOS` → 帧进 `Animator`；卡顿要么是 vsync 源问题，
> 要么是 surface 提交慢。`04` 用于确认渲染后端选的是 GL-Skia 还是 Vulkan-Impeller（决定走哪条排障路径）。

### 路径 D：我想写一个鸿蒙原生插件
`09` → `05`
> `09` 给出通道家族（含 **Sendable 变体**）、NAPI 消息链路、19 个 system channel 清单、外部纹理；
> `05` 给出插件注册与导出面（`flutter/index.ets`）。
> 注意本仓库有一条硬规则：删除已存在的 ArkTS `export` 符号必须先确认（见仓库 `AGENTS.md`）。

### 路径 E：我要改宿主层代码
`01` → `04` → `06` → `07` → `10`
> 宿主层改动风险最高。`01` 给边界，`04` 给线程模型与后端选择，`06` 给 surface 契约，
> `07` 给 vsync 契约，`10` 给「改完怎么验」（C++ 单测 + ArkTS 单测 + CI）。

### 路径 F：我想知道这个仓库和上游 Flutter 到底差多少
`01` → 各文档 §6「与 Android/iOS 实现的差异」→ `INDEX.md §五 差异汇总表`

---

## 四、术语对照表

| 术语 | 一句话定义 | 本仓库锚点 |
| --- | --- | --- |
| **ArkTS (.ets)** | 鸿蒙应用的开发语言，TS 的超集，声明式 UI 框架叫 ArkUI | `FlutterAbility.ets:44` |
| **ArkUI** | 鸿蒙的 UI 框架与系统能力提供方（对应 Android 的 View 系统） | `FlutterComponent.ets` |
| **UIAbility** | 鸿蒙的应用组件，生命周期类似 Android 的 Activity（但不完全等价） | `FlutterAbility.ets:44` |
| **XComponent** | ArkUI 提供的原生渲染表面组件，可拿到 `OH_NativeXComponent*` 和 native window | [`ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116) |
| **NAPI** | Node-API，ArkTS 调 C++ 的 ABI 标准（对应 Android 的 JNI） | [`library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) |
| **hdc** | HarmonyOS Device Connector，设备调试桥（对应 Android 的 adb） | [`ohos_sdk.dart:25`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L25) |
| **hvigor** | 鸿蒙的构建工具（对应 Android 的 Gradle） | [`hvigor.dart:123`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L123) |
| **HAP** | HarmonyOS Ability Package，应用安装包（对应 Android 的 APK） | [`hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) |
| **HAR** | HarmonyOS Archive，静态共享包（对应 Android 的 AAR） | [`ohos_builder.dart:43`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L43) |
| **HSP** | HarmonyOS Shared Package，动态共享包 | [`ohos_builder.dart:57`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L57) |
| **NativeWindow** | 鸿蒙的原生图形缓冲句柄（对应 Android 的 ANativeWindow） | `surface/ohos_native_window.h` |
| **OHOSRenderingAPI** | 本仓库自定义的渲染后端枚举，三值 | [`ohos_main.cpp:156-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L169) |
| **Sendable** | ArkTS 的跨线程可传递对象约束；`plugin/common/` 下有 11 个 `Sendable*` 变体（Codec / MessageHandler / MethodCallHandler 等，**无 `SendableMethodChannel`**） | `plugin/common/SendableMethodCodec.ets:1` |
| **DV / RootDvModelManager** | 鸿蒙动态视图，用于承载 PlatformView 中的原生组件 | `plugin/platform/RootDvModelManager.ets` |

---

## 五、跨文档收敛结论（**本套文档最有价值的部分**）

> 单份文档只能看到一条流程；**只有把 10 份并读，才能看出根因**。以下结论均由 ≥2 份文档交叉印证。

### 5.1 一个根因串起四条流程：**线程合并**

| 环节 | 事实 | 出处 |
| --- | --- | --- |
| 配置 | `merged_platform_ui_thread` 默认 `kEnabled`（[`settings.h:388`](../../../flutter_ohos/engine/src/flutter/common/settings.h#L388)） | 04 |
| 结果 | `ui_runner == platform_runner`（[`ohos_shell_holder.cpp:225`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L225)）；`ThreadHost` mask 不含 kUi（`:161-165`），**物理上没有 UI 线程** | 04 07 09 |
| 后果 1 | [`shell.cc:1172`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1172) 的 `PostTask(GetUITaskRunner())` 变成**同线程自我投递** | 08 |
| 后果 2 | `host_config.ui_config` 的 `kDisplay→QOS_USER_INTERACTIVE` **永远没有线程可施**；`OnVsyncFromOHOS` 的 `firstCall` 成了**唯一一次** QoS 提升 | 07 |
| 后果 3 | 平台通道 handler **恒在 ArkUI 主线程**，阻塞会同时冻结 ArkUI 与 Dart 投递 | 09 |
| 后果 4 | [`shell.cc:1170`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L1170) 的 DCHECK 因 `FML_CHECK` 不 abort 而**形同虚设** | 08 |

**一句话**：OHOS 省掉了一条 UI 线程，代价是「QoS 调控失效 + 断言失效 + 阻塞放大」三处隐性成本，
它们分散在 4 条流程里，单独读任何一份都看不出来。

### 5.2 「看着能用、实际不能用」的功能清单

| 功能 | 真实状态 | 出处 |
| --- | --- | --- |
| `--enable-software-rendering` | 真机不生效，`kSoftware` 仅单测可达（被 `:156` 覆盖） | 04 06 |
| `flutter build hsp` | 子命令已注册，实现 `throw UnimplementedError()` | 02 |
| `flutter screenshot` | `file recv` 笔误（单 argv 含空格），命令必失败 | 03 |
| `stopApp` 的 force-stop | `aa detach` 用 throwOnError，失败即抛，**永不执行** | 03 |
| DVsync 配置 | `SetDvsyncSwitch` 全树零调用者，napi 层只 `LOGD` | 07 |
| 无障碍自定义动作 | 五个 action 是空分支；`AccessibilityChannel` 的 4 个树同步方法零调用者 | 10 |
| 快照/截图（Vulkan） | `CreateSnapshotSurface()` 基类恒 `return nullptr` | 06 09 |
| `build_env.dart` | 13 行死代码，全仓零引用 | 02 |

### 5.3 「名字/结构会骗人」清单（读代码时的陷阱）

| 陷阱 | 真相 | 出处 |
| --- | --- | --- |
| `engine/ohos` 像目录 | 是 337 B bash 脚本 | 01 |
| `SystemChannel` / `TestChannel` 像基类/空壳 | 都是真实通道（`flutter/system`、`flutter/test`） | 09 |
| `TouchEventProcessor` / `OhosTouchProcessor`(ets) / `OhosTouchProcessor`(cpp) | **三个同名近似的不同东西**，方向还相反 | 05 08 09 |
| `FlutterComponent` / `XComponentStruct` 像视图链一环 | **全树无引用**（仅 `index.ets` 导出）；真渲染在 `FlutterPage.ets` | 05 |
| `OhosSurfaceGLSkia` vs `OHOSSurfaceVulkanImpeller` | 同一目录下**大小写风格不统一**（前者 `Ohos`，后者 `OHOS`） | 06 |
| `FlutterNapi` 像唯一 NAPI 通道 | 不是；3 个文件直接 import libflutter.so | 05 |
| 测试名像规格说明 | `UpdateSemanticsDrainsQueueWhenProviderSet` 与断言不符 | 10 |
| `ci/test.sh` / `compile.sh` / `prepare.sh` 像 CI 入口 | **本仓库内无人调用**（外部厂商 CI 兼容壳） | 10 |

### 5.4 架构级结论（对照上游）

| 结论 | 证据 | 出处 |
| --- | --- | --- |
| OHOS 是三种平台中**后端最窄**的 | 只有 kOpenGLES(Skia/Ganesh) + kImpellerVulkan 两条活路径；iOS 是「Impeller opt-out unavailable」（[`ios_surface.mm:27`](../../../flutter_ohos/engine/src/flutter/shell/platform/darwin/ios/ios_surface.mm#L27)） | 06 |
| GL+Impeller 是**主动摘除**，非预留 | `git log cc1235737f0`（2024-06-06）把 `kOpenGLES` 分支改为无条件 GLSkia 并删掉 `enable_impeller` 参数 | 06 |
| 语义树是 **C++ 直连 ArkUI**，不过 ArkTS | provider 由 `OH_NativeXComponent_GetNativeAccessibilityProvider` 直接取（[`ohos_xcomponent_adapter.cpp:582`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L582)），7 个回调全在 C++ | 10 |
| 通道主链路**一次往返 4 次拷贝** | 零拷贝仅 `isSingleThreadMode` 的 Worker 路径 | 09 |
| 两套 builder 是**组合委托**，控制权方向相反 | Dart 路线工具主导；TS 路线 hvigor 插件 `execSync` 回调 | 02 |

### 5.5 「上游 vs 鸿蒙」差异一览

> 以下由各文档 §6 收敛；详细论证见对应文档。

| 维度 | 上游 Flutter（Android） | 本仓库（OHOS） | 详见 |
| --- | --- | --- | --- |
| 宿主语言 | Java + JNI | **ArkTS + NAPI**，多一层应用侧 | FLOW-05 |
| 渲染表面 | `SurfaceView` / `TextureView` | **`XComponent`** | FLOW-06 |
| 图形缓冲 | `ANativeWindow` | **`OH_NativeWindow`** | FLOW-06 |
| 构建工具 | Gradle | **hvigor** | FLOW-02 |
| 安装包 | APK | **HAP**（另有 HAR/HSP） | FLOW-02 |
| 设备桥 | adb | **hdc** | FLOW-03 |
| 日志 | logcat | **hilog** | FLOW-03 |
| 渲染后端 | Impeller 为主，Skia 退场中 | **GL 路径仍是 Skia/Ganesh**，Impeller 走 Vulkan | FLOW-06 |
| 跨线程通道 | 无对应概念 | **Sendable 系列通道** | FLOW-09 |
| 系统通道 | 16 个左右 | **19 个**；其中真正 OHOS-only 的是 SplitView / StatusBar / NativeVsync / DisplayMetrics **四个**（`SensitiveContent` Android 也有同名实现） | FLOW-09 |
| 无障碍接口 | `AccessibilityNodeInfo`（JVM） | **ArkUI `native_interface_accessibility.h`**（C API） | FLOW-10 |

---

## 六、全局前提与不可验证项

阅读任何一份文档前，请先接受这四条前提（它们决定了哪些结论**必然**带有 `unverifiable` 标记）：

| # | 前提 | 影响 |
| --- | --- | --- |
| 1 | 本树**无 Skia 源码**（`engine/src/flutter/skia` 仅 BUILD.gn） | FLOW-06 只能写到「分派到 Surface」，光栅化内部不可验证 |
| 2 | 本树**无 Dart VM 源码**（`third_party/dart` 不存在） | 涉及 Dart VM 内部（如 isolate 调度）的结论不可验证 |
| 3 | 本树**无鸿蒙 SDK / 系统头文件** | FLOW-06/08/10 涉及 `OH_NativeXComponent`、`arkui/native_interface_accessibility.h` 等只能从调用点反推 |
| 4 | 本树**无构建产物**（无 `bin/cache`、无引擎 `out/`） | 无法通过运行验证任何结论，全部为静态阅读 |

**因此**：本套文档是「**代码事实地图**」，不是「运行时行为报告」。
凡文档里出现「应该会」「通常会」的表述，都是缺陷，应回退给对应 Agent 修正。

---

## 七、阅读须知（第 1 批实测得出，**先读再读文档**）

### 7.1 「从测试名反推行为」在本仓库并非普适

FLOW-10 实测发现反例：[`platform_view_ohos_unittests.cpp:2064`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos_unittests.cpp#L2064) 的用例名
`UpdateSemanticsDrainsQueueWhenProviderSet` 与断言**不符**（末尾无断言，只断言初始队列为空）。
**可信的契约源**是 `accessibility/ohos_semantics_node_unittests.cpp`
（166 个 `TEST_F`，在文件内自造 ArkUI setter 桩截获入参）。
凡文档中引用测试作为证据，请确认它引用的是**有断言**的测试。

### 7.2 部分「看起来是入口」的脚本其实是死链

`ci/test.sh`、`ci/compile.sh`、`ci/prepare.sh` 在本仓库 CI 中**无人调用**：
`.ci_ohos.yaml` 的 55 处 `script:` 全部指向 `ci/scripts/*.sh` 或 `engine/src/flutter/ci/*.sh`。
这三个是外部厂商 CI 的 `preCompile/compileCMD/testCMD` 兼容壳。
真正的编排链是 `.ci_ohos.yaml` → `ci/ohos_ci_runner.sh` → `ci/scripts/runner.py`。

### 7.3 仓库里有**两棵 build 树**，别找错

- `engine/src/build/` —— Chromium 风格 build 配置。**鸿蒙的 GN 开关在这里**：
  `engine/src/build/config/ohos/`（5 文件）、`engine/src/build/ohos/`（2 文件）；
  `is_ohos` 定义于 [`engine/src/build/config/BUILDCONFIG.gn:281`](../../../flutter_ohos/engine/src/build/config/BUILDCONFIG.gn#L281)。
- `engine/src/flutter/build/` —— Flutter 自己的 build 规则（`secondary/`、`archives/` 等）。

找 GN 配置时先分清是哪一棵。

### 7.4 两套 builder 是「组合委托」，控制权方向相反

这是理解 `flutter build hap` 的关键，别当成继承或重复实现：

| | Dart 路线（`OhosDartBuilder`） | TS 路线（`OhosHvigorBuilder`） |
| --- | --- | --- |
| 判据 | `hvigorfile.ts`（module 取 `include_flutter.ts`）**不含** `flutter-hvigor-plugin` | 同上，**含** `flutter-hvigor-plugin` |
| 谁主导 | 工具自己跑 `flutter assemble` | hvigor 插件 `execSync` 回调 `flutter assemble` |
| 典型工程 | 旧 DevEco 工程 | 模板新建工程（app / module 均命中） |
| 锚点 | [`ohos_builder.dart:66`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L66) | [`hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366)，内部持有 `OhosDartBuilder` 字段（[`hvigor.dart:388`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L388)） |

注册点只有一处：[`context_runner.dart:124`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L124) 注册 `OhosHvigorBuilder`；
三个分派点 [`hvigor.dart:403/:479/:572`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403)；判据 [`hvigor_utils.dart:211-220`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211-L220)。
两条路**复用同一组 target 名**：`debug_ohos_application`、`ohos_aot_bundle_<mode>_<platform>`。

### 7.5 三个「看着能用其实不能用」的坑

| 坑 | 事实 | 锚点 |
| --- | --- | --- |
| `--enable-software-rendering` | 真机不生效，被后续 if/else 覆盖；`kSoftware` 仅单测可达 | [`ohos_main.cpp:150`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L150) vs `:156` |
| `flutter build hsp` | 子命令已注册，但两套实现都 `throw UnimplementedError()` | [`commands/build.dart:73`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build.dart#L73)；[`hvigor.dart:563`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L563) / [`ohos_builder.dart:485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L485) |
| `build_env.dart` | 13 行，全仓零引用，死代码 | `packages/flutter_tools/lib/src/ohos/build_env.dart` |

### 7.6 `engine/ohos` 是脚本不是目录

337 字节 bash，转发到 `engine/src/flutter/attachment/scripts/ohos.py`；Windows 版 `engine/ohos.bat`。

---

## 八、待办修订（总控跟踪）

| # | 待办 | 触发来源 | 计划处理时机 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | 新增 `H-RENDER-TO-A11Y`（06→10）锚点，替换 FLOW-10 现借用的 `H-RENDER-TO-TEXTURE` | FLOW-10 回报第 9 条 | 第 2 批 FLOW-06 完成后统一改（此时 06/10 均已完成，改锚点成本最低） | ⬜ |
| 2 | 拆分 FLOW-10 为「无障碍」+「测试/CI」两份 | 00-plan §2.1 预留条件：超 800 行则拆 | **不触发**（实测 549 行） | ✅ 已否决 |

---

## 九、如何追加提问（对应 rules.md 第 2 条）

对某个源码目录的新提问，**不要新建目录**，一律落到本 `docs/` 下：

- 文件命名：`q-<主题>.md`（如 `q-hvigor-plugin-mechanism.md`）
- 必须复用 [plan/01-contract.md](../plan/01-contract.md) §三 的 front-matter 与正文骨架
- 必须在本文件 §一 的清单表下方追加一行索引
- 必须跑 `python3 verify_anchors.py q-<主题>.md` 并通过
