# Flutter OHOS 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/flutter_ohos`
> 版本：`3.35.7+ohos-1.0.7-13-gcf811c87cd6`（分支 `oh-3.35.7-release`，HEAD `cf811c87cd6`，2026-12-07）
> 上游基线：Flutter 官方 `3.35.7`（README 声明，引擎 commit `adc901062556`）
> 规划时间：2026-12-07　编排方式：1 总控（lead） + 10 流程 Agent
> 产出目录：`source_learn/flutter_ohos/plan`（计划+提示词+契约）与 `source_learn/flutter_ohos/docs`（探索结果）

---

## 一、这个仓库到底特殊在哪（规划期的实测判据）

这个仓库**不是**一个普通的 Flutter 派生，它是「**Flutter 三件套 + 一套鸿蒙宿主实现**」的合体。
如果把上游 `flutter` 的流程照抄一遍，会漏掉它全部的价值。规划期实测到 6 条硬事实：

1. **一个仓库装了三层东西**：
   - 框架：`packages/flutter/lib/src`（≈60 万行 Dart，与上游同构，仅多了 `TargetPlatform.ohos` 的分支）
   - 工具链：`packages/flutter_tools/lib/src/ohos/`（**12 个文件 / 3661 行**，上游完全没有）
   - 引擎：`engine/src/flutter`（≈同上游），其中 **`shell/platform/ohos/` 是本仓库新增的宿主实现**
2. **鸿蒙宿主是三语言写的**，这是与 Android 版最大的结构差异：

   | 层 | 语言 | 体量（实测） | 入口 |
   | --- | --- | --- | --- |
   | ArkTS 应用侧（UIAbility / XComponent / 插件） | ArkTS(.ets) | **31729 行**（不含 `ohosTest`） | `FlutterAbility.ets:44` |
   | NAPI 桥（C++ ↔ ArkTS） | C++ | `napi/platform_view_ohos_napi.cpp` **3605 行** | [`library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) |
   | 原生嵌入（Shell/Surface/Vsync/语义） | C++ | **20366 行**（不含 unittests） | [`ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88) |

   > 这四处是**业务代码**落点。另有 6 个**支撑设施目录**亦属鸿蒙新增（详见 `03-run-log.md` §十）：
   > `engine/src/build/config/ohos`(5) 与 `engine/src/build/ohos`(2) —— **在 `engine/src/build/` 下，
   > 不在 `engine/src/flutter/` 下**；`fml/platform/ohos`(25)、`testing/ohos`(44)、
   > `impeller/renderer/backend/vulkan/ohos`(3)、`attachment/`(25)。

   对比 Android：只有 Java + JNI，**没有这么厚的 ArkTS 应用层**。
3. **运行时后端只有三条，且存在一套「未接线」的实现**：`OHOSRenderingAPI` 三值
   （`kSoftware`/`kOpenGLES`/`kImpellerVulkan`）对应三个分派分支
   （[`platform_view_ohos.cpp:51`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L51) 的 surface 工厂、`:73` 的 `CreateOHOSContext`）。
   但源码里有**四套** surface/context 文件 —— `ohos_surface_gl_impeller.*` 与
   `ohos_context_gl_impeller.*` **没有任何分派点引用**（非单测代码 grep 0 命中），
   即 OHOS 上不存在「GL + Impeller」运行时组合。
   **上游「Impeller 取代 Skia」的叙事在这里不成立**：OHOS 的 GL 路径走的是 Skia/Ganesh。
4. **应用层「延迟到 NAPI」的边界很宽**：XComponent 的 surface 生命周期、触摸事件、Vsync、无障碍，
   都是**先由 ArkTS 收到，再通过 NAPI 传给 C++**。所以任何一条跨层流程都必须成对给出
   「.ets 侧锚点 + .cpp 侧锚点」，只写一侧等于没写。
5. **本树是部分树**：`engine/src/flutter/skia` 只有 `BUILD.gn`/`flutter_defines.gni`/`modules`（**无 Skia 源码**）；
   `engine/src/flutter/third_party/dart` **目录不存在**；无 `bin/cache`、无引擎 `out/` 构建产物。
   **凡涉及 Skia 内部、Dart VM 内部、构建产物的结论一律标 `unverifiable`。**
6. **`engine/ohos` 是一个 337 字节的 bash 脚本**，转发到
   `engine/src/flutter/attachment/scripts/ohos.py`（引擎构建启动器），配套 `engine/ohos.bat`。
   `engine/scripts/` 下是 gclient 配置。**注意此处曾被我误判为空目录**（见 run-log R3）。
   真正的 OHOS 引擎代码只有两处：`engine/src/flutter/shell/platform/ohos/`（宿主）
   与 `engine/src/flutter/lib/ui/painting/ohos_*.{h,cc}`（`dart:ui` 侧适配）。

### 1.1 哪些「上游流程」可以砍掉

`source_learn/flutter` 已经把 Widget/Element 树、渲染管线、文本排版、Web 引擎等**上游纯 Dart 部分**讲透了。
本仓库这些文件与上游基本一致（差异点已实测：`TargetPlatform.ohos` 只在 30 处 `switch`/判断里出现）。
**因此本计划刻意不重跑上游那 12 条流程**，只保留「鸿蒙化改动波及了上游流程」所必需的两条
（框架侧 OHOS 适配面、测试与 CI），其余 8 条全部投向**鸿蒙独有链路**。

---

## 二、10 条流程总览

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 工程结构总览与三语言边界地图 | `flow-map` | `01-repo-map.md` | 这个仓库里哪些是上游的、哪些是鸿蒙新增的？边界在哪？ |
| FLOW-02 | 工具链：`flutter create/build` 的鸿蒙分支 | `flow-tool` | `02-tool-build-pipeline.md` | `flutter build hap` 从 Dart 命令到 hvigor 到底调了什么？ |
| FLOW-03 | 设备：hdc 部署、启动与调试通道 | `flow-device` | `03-device-deploy.md` | HAP 怎么进设备、怎么起、怎么连 VM Service？ |
| FLOW-04 | 引擎启动：从 libflutter.so 加载到 Shell 创建 | `flow-engine-init` | `04-engine-init.md` | `nativeInit`/`nativeSpawn` 到 `Shell::Create` 之间发生了什么？ |
| FLOW-05 | ArkTS 宿主层：UIAbility → XComponent → FlutterView | `flow-arkts-host` | `05-arkts-embedding.md` | ArkTS 侧的 `FlutterEngine`/`FlutterView` 如何持有并驱动引擎？ |
| FLOW-06 | 渲染与上屏：XComponent Surface 到 GPU | `flow-render` | `06-render-and-surface.md` | 三个后端怎么分派？GL+Impeller 为何未接线？window 怎么变成 surface？ |
| FLOW-07 | Vsync 与帧调度 | `flow-vsync` | `07-vsync-and-frame.md` | 鸿蒙的 vsync 从哪来？`VsyncWaiterOHOS` 怎么驱动一帧？ |
| FLOW-08 | 输入：触摸/键鼠/轴事件 | `flow-input` | `08-input-events.md` | 手指按下到 `PointerDataPacket`，ArkTS 与 C++ 各做什么？ |
| FLOW-09 | 平台通道、插件与外部纹理 | `flow-channel` | `09-platform-channels.md` | MethodChannel 的字节怎么过 NAPI？插件注册在哪？纹理怎么共享？ |
| FLOW-10 | 无障碍语义树与测试/CI体系 | `flow-a11y-test` | `10-accessibility-and-ci.md` | 语义树怎么同步给 ArkUI？C++/ArkTS 测试与 `ci/` 怎么跑？ |

> **为什么把「无障碍」和「测试CI」合成一条**：本仓库无障碍实现（`accessibility/` 10 文件 120 KB + `multi_instance_xcomp_accessibility`）
> 与测试体系（`*_unittests.cpp` 25284 行 + `ohosTest` 27328 行（其中 `ets/test/` 27005 行） + `ci/*.sh` + `ci/scripts/` 脚本）
> 都服务于「验证宿主层是否按 ArkUI 契约工作」这一件事，且都**只改鸿蒙侧、不碰上游**。
> 合并可让该 Agent 集中回答「这个仓库怎么自证它能跑」，避免拆出一份纯测试清单式的空洞文档。

### 2.1 依赖与阅读顺序（含并行度建议）

```
第 1 批（无依赖，可并行 3 个）—— 打地基
  FLOW-01 结构地图       ← 全部后续流程的前置（三语言边界、目录判据）
  FLOW-04 引擎启动       ← 独立（NAPI 入口，不依赖工具链）
  FLOW-10 无障碍+CI      ← 独立（只读宿主契约与验证手段）

第 2 批（依赖第 1 批）—— 两条主干
  FLOW-02 工具链构建   ← FLOW-01（H-MAP-TO-TOOL）
  FLOW-05 ArkTS 宿主层 ← FLOW-04（H-INIT-TO-ARKTS）
  FLOW-06 渲染上屏     ← FLOW-04（H-INIT-TO-RENDER）、FLOW-05（H-ARKTS-TO-SURFACE）
  FLOW-07 Vsync        ← FLOW-04（H-INIT-TO-VSYNC）

第 3 批（依赖前两批）
  FLOW-03 设备部署     ← FLOW-02（H-BUILD-TO-DEPLOY）
  FLOW-08 输入         ← FLOW-05（H-ARKTS-TO-INPUT）、FLOW-07（H-VSYNC-TO-INPUT）
  FLOW-09 通道与纹理   ← FLOW-04（H-INIT-TO-CHANNEL）、FLOW-06（H-RENDER-TO-TEXTURE）
```

**并行度建议**：总控一次最多同时放 **3 个**子 Agent；每批结束做一次 handoff 锚点核对 + 契约修订。
10 条流程 3 批跑完（3 + 4 + 3），总控核对点 2 个。
**理由**：本仓库跨层证据要求成对（.ets + .cpp），同批 Agent 越多，锚点冲突越难统一。

### 2.2 与 `source_learn/flutter` 项目的差异

| 维度 | Flutter 上游版 | 本计划（OHOS 版） |
| --- | --- | --- |
| 流程数 | 12 | **10**（砍掉纯上游的 Widget/渲染/文本/Web） |
| 语言 | Dart + C++ + Java/ObjC + TS | **Dart + C++ + ArkTS(.ets)**，无 Java/ObjC |
| 关键边界 | `dart:ui` ↔ C++（FFI） | **三处**：ArkTS ↔ NAPI(C++)、C++ ↔ `dart:ui`、ArkUI 系统能力 ↔ 宿主 |
| 树完整性 | 无 Skia、无 bin/cache | 同上，**另加**：无 `third_party/dart` |
| 可验证性 | `dart analyze` 可用 | 同上；ArkTS/C++ 均不可编（无 SDK/无 out/） |
| 双实现 | native vs web_ui | native(OHOS) vs **Android/iOS**（同目录并列，需显式对比） |

---

## 三、冻结的跨流程接口锚点（handoff anchor）

> **任何子 Agent 只能引用下表中的 anchor_id，不得自创。** 发现缺失按 §4.4 提修订，由总控补入。
> 所有行号均为**规划期实测**（2026-12-07，HEAD `cf811c87cd6`，`grep -n` 取得）。

| anchor_id | 上游 → 下游 | from（上游产出什么） | to（下游从哪接，含实测行号） |
| --- | --- | --- | --- |
| `H-MAP-TO-TOOL` | 01 → 02 | 三语言边界地图标出工具链只碰 Dart + 模板 | [`OhosBuilder @ packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) |
| `H-TOOL-TO-BUILD` | 02 → 03 | `assembleHap` 产出 `.hap` 并给出产物路径 | [`Future<int> assembleHap @ packages/flutter_tools/lib/src/ohos/hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) |
| `H-BUILD-TO-DEPLOY` | 02 → 03 | HAP 路径 + 包名交给设备层 | [`OhosDevice.installApp @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391) |
| `H-INIT-TO-ARKTS` | 04 → 05 | `nativeInit` 完成，`OhosMain` 单例就绪 | `FlutterNapi.init @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117` |
| `H-INIT-TO-RENDER` | 04 → 06 | `OhosMain` 依 `ohos_rendering_api` 选定后端 | [`OHOSRenderingAPI 分支 @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:156-169`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156-L169) |
| `H-INIT-TO-VSYNC` | 04 → 07 | Shell 创建时注入 `TaskRunners` 与 vsync waiter | [`OHOSShellHolder::Spawn @ engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) |
| `H-INIT-TO-CHANNEL` | 04 → 09 | Shell 就绪，平台消息处理器可挂载 | [`PlatformMessageHandlerOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) |
| `H-ARKTS-TO-SURFACE` | 05 → 06 | ArkTS 侧 `XComponent` 拿到 `OH_NativeXComponent` 与 window | [`XComponentAdapter::OnSurfaceCreated @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:48`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L48) |
| `H-ARKTS-TO-INPUT` | 05 → 08 | ArkTS 收到触摸事件并转交 NativeXComponent | [`OhosTouchProcessor::HandleTouchEvent @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L30) |
| `H-VSYNC-TO-INPUT` | 07 → 08 | 一帧开始的时间基准 | [`VsyncWaiterOHOS::AwaitVSync @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L99) |
| `H-RENDER-TO-TEXTURE` | 06 → 09 | 渲染后端已就绪，可承载外部纹理 | [`OHOSExternalTextureGL @ engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) |
| `H-SURFACE-TO-PLATFORMVIEW` | 06 → 05 | 原生 window 交给 `PlatformView` 建 surface | [`PlatformViewOHOS::NotifyCreate @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) |

**运行期已实测的补充锚点（供各 Agent 直接引用，避免重复找行号）**

| 符号 | 位置 |
| --- | --- |
| `napi_property_descriptor desc[]`（NAPI 导出表，`nativeInit` 在此注册） | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L19) |
| `OhosMain::Init`（读 7 个参数、选后端、建单例） | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88) |
| `OhosMain::NativeInit` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195) |
| `class OHOSShellHolder` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L37) |
| `OHOSShellHolder::SpawnAsync` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:343`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L343) |
| `OHOSShellHolder::Spawn` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) |
| `PlatformViewOHOSNapi::nativeSpawn` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:755`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L755) |
| `PlatformViewOHOSNapi::nativeSpawnAsync` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:3442`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L3442) |
| `class PlatformViewOHOS final` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.h:58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L58) |
| `PlatformViewOHOS::SetViewportMetrics` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:371`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L371) |
| `PlatformViewOHOS::UpdateSemantics` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:455`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L455) |
| `PlatformMessageHandlerOHOS::HandlePlatformMessage` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp#L19) |
| `class VsyncWaiterOHOS final` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20) |
| `VsyncWaiterOHOS::OnVsyncFromOHOS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:122`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L122) |
| `class OhosTouchProcessor` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L20) |
| `class XComponentAdapter` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116) |
| `class OHOSDisplay : public Display` | [`engine/src/flutter/shell/platform/ohos/ohos_display.h:18`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_display.h#L18) |
| `class SemanticsBridge` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L13) |
| `SemanticsBridge::UpdateNodeTree` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp:15`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.cpp#L15) |
| `class OHOSExternalTextureGL` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) |
| `export class FlutterAbility extends UIAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44` |
| `export default class FlutterEngine` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterEngine.ets:71` |
| `export class FlutterView` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:288` |
| `export default class NativeVsyncChannel` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/systemchannels/NativeVsyncChannel.ets:39` |
| `abstract class OhosBuilder` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) |
| `class OhosDevice extends Device` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29) |
| `class OhosDevicePortForwarder` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:503`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L503) |
| `class OhosSdk implements HarmonySdk` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:105`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L105) |
| `class OhosAotBundle extends Target` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:60`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L60) |
| `abstract class OhosAssetBundle extends Target` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:266`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L266) |
| `Shell::Create`（引擎通用，OHOS 复用） | [`engine/src/flutter/shell/common/shell.cc:179`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L179) |
| `Shell::CreateShellOnPlatformThread` | [`engine/src/flutter/shell/common/shell.cc:209`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L209) |
| `Shell::Spawn` | [`engine/src/flutter/shell/common/shell.cc:637`](../../../flutter_ohos/engine/src/flutter/shell/common/shell.cc#L637) |

---

## 四、文档契约（**强制**，所有子 Agent 必须遵守）

### 4.1 目录与文件命名

```
source_learn/flutter_ohos/
├── plan/
│   ├── 00-execution-plan.md        # 本文件（总控维护）
│   ├── 01-contract.md              # 流程契约 + handoff 锚点（冻结，总控维护）
│   ├── 02-agent-prompts.md         # 10 个子 Agent 的完整提示词（总控维护）
│   └── 03-run-log.md               # 执行日志：批次、耗时、偏差、修订（总控维护）
└── docs/
    ├── INDEX.md                    # 总索引 + 阅读路径 + 衔接图（总控在全部完成后写）
    ├── _audit.md                   # 锚点校验报告（脚本生成）
    ├── verify_anchors.py           # 锚点机械校验脚本（零依赖，总控写）
    └── NN-<topic>.md               # 10 份流程文档，命名严格对应 §2 表格
```

- 文档编号 `NN` 与流程 ID 一一对应，**不允许改号**；新增流程只能占用 11 之后。
- 子 Agent **只写 `docs/` 下自己的那一份文件**，不得改 `plan/`、不得改他人文档。
- 对某个源码目录的追加提问（rules.md 第 2 条），结果一律落到 `docs/` 下的新文件，
  命名 `q-<主题>.md`，并在 `INDEX.md` 追加一行。

### 4.2 文档 front-matter（第一行开始，字段一个不能少）

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6          # 必须与实测 HEAD 一致
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号名 @ 相对路径:行号"
exit_anchor:  "符号名 @ 相对路径:行号"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ 相对路径:行号"
  - peer: FLOW-0Z
    direction: in
    anchor_id: "H-YYY"
    from: "..."
    to:   "符号 @ 相对路径:行号"

unverifiable: ["..."]
open_questions: ["..."]
---
```

### 4.3 文档正文骨架（每份必须齐这几节）

1. **一句话总览** —— 用一句话说清这条流程从哪里到哪里。
2. **时序图** —— mermaid `sequenceDiagram` 或 `flowchart`，节点用**真实符号名**，
   跨语言节点必须标语言：`FlutterAbility (ets)`、`OhosMain::Init (c++)`。
3. **分阶段正文** —— 每阶段：做什么 / 关键代码锚点 / 为什么这么设计 / 常见误解。
4. **锚点表** —— 铁律格式，供脚本机械校验：

   ```
   | # | 符号 | 位置 | 语言 | 说明 |
   |---|------|------|------|------|
   | 1 | `OhosMain::Init` | `engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88` | cpp | NAPI 初始化入口 |
   ```

   **行号规则**：必须是 `grep -n` 得到的真实行号；符号名必须出现在该行（或该行±1）。
   **语言列必填**（`dart` / `cpp` / `ets` / `gn`），用于统计跨层覆盖。
5. **三语言边界说明**（涉及 .ets 的流程必写）—— `ets` 侧与 `cpp` 侧符号**成对**给出。
6. **与 Android/iOS 实现的差异**（宿主层流程必写）—— 同功能在 `shell/platform/android` 里怎么做，
   一句话点明「OHOS 为什么不同」。
7. **与其他流程的衔接** —— 只允许用 §3 的 anchor_id。
8. **open_questions** —— 查不到就写这里，**禁止用"应该是/通常"补齐**。

### 4.4 质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 会列出失败项 |
| 用推测代替「查不到」 | 必须移入 `open_questions` |
| 引用 Skia 内部 / Dart VM 内部细节 | 先查目录，不存在则标 `unverifiable` |
| 自创 handoff anchor | 一票否决 |
| 改动 `plan/` 或他人文档 | 一票否决 |
| 涉及 `.ets` 的流程只写 C++ 侧（或反之） | 视为未完成（没有跨层证据） |
| 把「上游 Flutter 通用逻辑」当成「OHOS 特有点」写 | 视为未完成（必须点明差异） |

---

## 五、子 Agent 通用约束（每条提示词都会重复一遍）

1. **只读源码，只在 `docs/` 写自己的那一份文件。** 不得 `git checkout/commit/stash`，不得修改源仓库任何文件。
2. **不要编译/构建**：本树无鸿蒙 SDK 接入、无 `bin/cache`、无引擎 `out/`。
   可以用 `grep`/`rg`、`read`、`git log`、`git show`。
3. **行号必须实测**：给每个锚点前先跑 `grep -n` 确认；写完后用
   `python3 ../plan/verify_anchors.py` 自检（脚本支持按文档过滤）。
4. **大文件用法**：`napi/platform_view_ohos_napi.cpp`(3605 行)、
   `ohos_shell_holder.cpp`(877 行)、`plugin/editing/TextInputPlugin.ets`(1637 行)、
   `view/FlutterView.ets`(1483 行)、`embedding/engine/FlutterNapi.ets`(1261 行) 等，
   必须先用 `grep -n` 定位再按 offset 读片段，**不要整文件读**。
5. **版本口径**：所有结论以 HEAD `cf811c87cd6`（`oh-3.35.7-release`）为准；
   引用历史行为时用 `git log -S`/`git blame`，并注明"历史上曾是"。
6. **完成标志**：写完后回报给总控一段 ≤200 字的摘要，含：文档路径、锚点条数、
   跨语言锚点对数、`unverifiable` 条数、`open_questions` 条数、与契约不符之处（若有）。

---

## 六、执行步骤（总控操作手册）

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| S0 | 摸底：目录体量、版本、三语言边界、可行落点（**已完成**，见 §一） | 本计划 §一/§二/§三 |
| S1 | 冻结 `01-contract.md` 与 `02-agent-prompts.md` | 两份 plan 文档 |
| S2 | 写 `docs/verify_anchors.py`（适配本仓库三语言路径规则） | 校验脚本 |
| S3 | 第 1 批：并发 3 个 Agent（FLOW-01/04/10） | 3 份 docs |
| S4 | 总控核对：脚本跑这 3 份，读 handoff，补契约（修订写 `03-run-log.md`） | 核对记录 |
| S5 | 第 2 批：并发 4 个 Agent（FLOW-02/05/06/07） | 4 份 docs |
| S6 | 第 3 批：并发 3 个 Agent（FLOW-03/08/09） | 3 份 docs |
| S7 | 总控写 `docs/INDEX.md`（含 mermaid 衔接图与按场景阅读路径） | 总索引 |
| S8 | 全量校验：`verify_anchors.py` 全跑，生成 `_audit.md`；差异项回退给对应 Agent 修 | 校验报告 |
| S9 | 交付：`docs/` 10 份 + INDEX + _audit，按 rules.md 要求汇报 | 最终产出 |

**回退策略**：某 Agent 产出的锚点失败率 > 5%，或跨层证据缺失（只写一层），
总控打回该 Agent 重写对应章节，**不新增 Agent、不拆分**，避免编号漂移。

---

## 七、验收标准

- [ ] `docs/` 下 10 份流程文档齐全，编号与 §2 表格严格一致
- [ ] 每份 front-matter 字段齐全，`source_rev` 均为 `cf811c87cd6`
- [ ] `verify_anchors.py` 全量通过率 100%（失败项必须修到 0）
- [ ] 至少 5 条流程（04/05/06/08/09）同时给出 `.ets` 侧与 `.cpp` 侧锚点
- [ ] `unverifiable` 项全部显式列出，集中在 Skia 内部、Dart VM 内部、鸿蒙 SDK 头文件、构建产物四处
- [ ] 宿主层流程（04/05/06/07）均给出与 `shell/platform/android` 的差异说明
- [ ] `docs/INDEX.md` 含衔接图、按场景阅读路径（"我想懂 HAP 怎么产生"/"我想加一个系统通道"/…）
- [ ] `plan/03-run-log.md` 记录了批次、每个 Agent 的偏差与契约修订
