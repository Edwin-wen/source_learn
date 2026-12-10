---
doc_id: INDEX
title: Flutter 源码探索 · 总索引
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
---

# Flutter 源码探索 · 总索引（INDEX）

> 源码根：`/home/edwin/SourceCode/flutter`
> 版本：`master` · HEAD `b83ab5fcd42` · `git describe` = `3.33.0-0.0.pre-8984-gb83ab5fcd42`（2026-12-07）
> 引擎形态：**monorepo 内嵌**（`engine/src/flutter`），非独立 engine 仓库
> 产出：**1 总控 + 12 流程 Agent**，4 批并行　·　**12 份正文 / 9215 行 / 1922 条锚点，机械校验 1922 通过 · 0 失败**
> 校验方式：`docs/verify_anchors.py`（零依赖 Python，读第 N 行并匹配符号，允许 ±1 行），报告见 [_audit.md](./_audit.md)

---

## 一、12 条流程一览

| ID | 流程 | 文档 | 行数 | 锚点 | 进入锚点 | 退出锚点 |
| --- | --- | --- | ---: | ---: | --- | --- |
| FLOW-01 | 工具链命令生命周期 | [01-tool-lifecycle.md](./01-tool-lifecycle.md) | 569 | 117 | `main` [`packages/flutter_tools/lib/executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67) | `FlutterCommandRunner.run` [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397) |
| FLOW-02 | 项目创建与构建产物 | [02-build-pipeline.md](./02-build-pipeline.md) | 1171 | 233 | `CreateCommand.runCommand` [`packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) | `AOTSnapshotter.build` [`packages/flutter_tools/lib/src/base/build.dart:115`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L115) |
| FLOW-03 | 编译、热重载与 Attach | [03-compile-hotreload.md](./03-compile-hotreload.md) | 550 | 112 | `HotRunner._reloadSources` [`packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958) | `RendererBinding.drawFrame` [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) |
| FLOW-04 | 引擎启动与初始化 | [04-engine-init.md](./04-engine-init.md) | 882 | 157 | `FlutterJNI.nativeInit` [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194) | `void runApp` [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946) |
| **FLOW-05** | **一帧的完整生命周期** | [05-frame-lifecycle.md](./05-frame-lifecycle.md) | 1166 | 264 | `SchedulerBinding.scheduleFrame` [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) | `SurfaceFrame::Submit` [`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63) |
| FLOW-06 | 渲染管线：Widget→GPU | [06-render-pipeline.md](./06-render-pipeline.md) | 974 | 171 | `RenderView` [`packages/flutter/lib/src/rendering/view.dart:134`](../../../flutter/packages/flutter/lib/src/rendering/view.dart#L134) | `CompositorContext::ScopedFrame::PaintLayerTreeSkia` [`engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157) |
| FLOW-07 | 输入、手势与语义 | [07-input-and-semantics.md](./07-input-and-semantics.md) | 765 | 149 | `PlatformDispatcher.onPointerDataPacket` [`engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465) | `SemanticsOwner.sendSemanticsUpdate` [`packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105) |
| FLOW-08 | Widget/Element 树与状态 | [08-widget-element-tree.md](./08-widget-element-tree.md) | 867 | 185 | `void runApp` [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946) | `Element.updateChild` [`packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017) |
| FLOW-09 | 文本排版与文字渲染 | [09-text-layout.md](./09-text-layout.md) | 642 | 148 | `RenderParagraph` [`packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329) | `ParagraphBuilderSkia::Build` [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82) |
| FLOW-10 | Web 引擎 | [10-web-engine.md](./10-web-engine.md) | 474 | 166 | `FrameService` [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21) | `EnginePlatformDispatcher` [`engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart:30`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/platform_dispatcher.dart#L30) |
| FLOW-11 | 平台通道与宿主嵌入 | [11-platform-embedding.md](./11-platform-embedding.md) | 518 | 122 | `MethodChannel` [`packages/flutter/lib/src/services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291) | `FlutterViewHandlePlatformMessage` [`engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc:1376`](../../../flutter/engine/src/flutter/shell/platform/android/platform_view_android_jni_impl.cc#L1376) |
| FLOW-12 | 测试体系与 CI 产物 | [12-test-and-ci.md](./12-test-and-ci.md) | 612 | 98 | `TestWidgetsFlutterBinding` [`packages/flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157) | `_selectWeightedToolTests` [`dev/bots/test.dart:247`](../../../flutter/dev/bots/test.dart#L247) |

**未查实的显式登记**：`unverifiable` 合计 **86 条**，`open_questions` 合计 **88 条**（分布见 §五）。

---

## 二、四层架构地图

Flutter 不是「一层框架」，而是**四层栈 + 两个并列实现**。阅读任何一篇之前，先记住这张图：

```
╔══════════════════════════════════════════════════════════════════╗
║ L4  宿主 / 平台          Android  iOS  macOS  Linux  Windows     ║
║     嵌入层                FlutterActivity / FlutterViewController ║
║                          FLOW-11 ───────────────────────────────╫─┐
╠══════════════════════════════════════════════════════════════════╣ │
║ L3  引擎 Shell (C++)     shell/common/{engine,shell,animator,     ║ │
║                          rasterizer,pipeline}.cc                 ║ │
║                          FLOW-04 / FLOW-05 / FLOW-06 / FLOW-09   ║ │
╠══════════════════════════════════════════════════════════════════╣ │
║ L2  dart:ui (FFI 边界)   engine/src/flutter/lib/ui/              ║ │
║                          FlutterView / PlatformDispatcher        ║ │
║                          ★ 所有 Dart↔C++ 跳都在这层 ★            ║ │
╠══════════════════════════════════════════════════════════════════╣ │
║ L1  Dart 框架            packages/flutter/lib/src/               ║ │
║                          foundation → services → scheduler →     ║ │
║                          gestures → painting → rendering →       ║ │
║                          widgets → material / cupertino          ║ │
║                          FLOW-07 / FLOW-08                       ║ │
╠══════════════════════════════════════════════════════════════════╣ │
║ L0  工具链 (独立一极)    packages/flutter_tools/  dev/bots/      ║ │
║                          FLOW-01 / FLOW-02 / FLOW-03 / FLOW-12   ║ │
╚══════════════════════════════════════════════════════════════════╝ │
                                                                     │
   ┌─ 并列实现 ─────────────────────────────────────┐                │
   │ FLOW-10 Web 引擎：engine/src/flutter/lib/web_ui │◄───────────────┘
   │ （把 L2 的 dart:ui 换成浏览器实现，L3 换成 JS/WASM）│
   └────────────────────────────────────────────────┘
```

**关键认知**：`dart:ui`（L2）是整个体系里**唯一的稳定契约层**。
L1 的框架代码只依赖 L2，所以同一份 `packages/flutter/lib` 能同时跑在 native（L3）与 web（FLOW-10 的替代实现）上。
这也是为什么 FLOW-10 不是「native 的一个特例」，而是并列的第二套引擎。

---

## 三、流程衔接图（handoff）

```
                      ┌────────────────────────────────────┐
                      │  FLOW-01 工具链命令生命周期         │
                      │  bash → runner → FlutterCommand    │
                      └───┬────────────┬───────────────┬───┘
             H-CMD-TO-BUILD│            │H-CMD-TO-HOTRELOAD│H-TOOL-TO-ENGINE
                          ▼            ▼                 ▼
              ┌───────────────┐  ┌─────────────┐  ┌──────────────────┐
              │ FLOW-02 构建  │──►│ FLOW-03 热重载│  │ FLOW-04 引擎启动 │
              │ create/assemble│H-BUILD-TO- │ │  │ runApp 之前的一切 │
              │ kernel/AOT    │  HOTRELOAD  └──┘  └────┬────────┬────┘
              └───────────────┘                          │        │
                                  H-ENGINE-TO-FRAME ──────┘        │H-ENGINE-TO-TEXT
                                            │                     │
       ┌────────────────────────────────────▼──────┐              │
       │  FLOW-05 一帧的生命周期                    │              │
       │  vsync→build/layout/paint→raster→上屏     │              │
       └───┬──────────────▲───────────────┬────────┘              │
           │H-FRAME-TO-INPUT│H-RENDER-TO-FRAME│H-FRAME-TO-WEB       │
           │              │               ▼                       │
           │        ┌─────┴─────────┐  ┌──────────────┐           │
           │        │ FLOW-06 渲染  │  │ FLOW-10 Web  │           │
           │        │ Widget→Layer  │  │ 引擎（并列）  │           │
           │        │ →DisplayList  │  └──────────────┘           │
           │        │ →GPU          │──┬H-RENDER-TO-TEXT ─────────┤
           │        └─────┬─────────┘  │                          │
           │H-WIDGET-TO-RENDER         │                          ▼
           │        ▲                  └──────────────► ┌──────────────────┐
           │  ┌─────┴─────────┐                        │ FLOW-09 文本排版 │
           │  │ FLOW-08       │                        │ Text→Paragraph   │
           │  │ Widget/Element│                        │ →txt→Skia/Impeller│
           │  │ 三棵树        │                        └──────────────────┘
           │  └───────────────┘
           ▼
    ┌──────────────────┐    H-INPUT-TO-PLATFORM     ┌──────────────────┐
    │ FLOW-07 输入/语义│───────────────────────────►│ FLOW-11 平台通道 │
    │ 命中→竞技场→回调 │◄──── H-PLATFORM-TO-INPUT ──│ 通道/嵌入/平台视图│
    │ 语义树生成       │                            └──────────────────┘
    └──────────────────┘
                                ┌──────────────────┐
                                │ FLOW-12 测试与CI │
                                │ fake clock 驱动帧 │
                                └────────┬─────────┘
                                         │H-TEST-TO-FRAME
                                         ▼（回到 FLOW-05）
```

**冻结的 14 个 handoff 锚点**（定义见 [plan/00-execution-plan.md](../plan/00-execution-plan.md) §3）：

| anchor_id | 上游 → 下游 | 校验状态 |
| --- | --- | --- |
| `H-CMD-TO-BUILD` | 01 → 02 | ✅ 行号实测 |
| `H-CMD-TO-HOTRELOAD` | 01 → 03 | ✅ |
| `H-BUILD-TO-HOTRELOAD` | 02 → 03 | ✅ |
| `H-TOOL-TO-ENGINE` | 01 → 04 | ✅ |
| `H-ENGINE-TO-EMBEDDER` | 04 → 11 | ✅ |
| `H-ENGINE-TO-FRAME` | 04 → 05 | ✅ |
| `H-ENGINE-TO-TEXT` | 04 → 09 | ✅ |
| `H-WIDGET-TO-RENDER` | 08 → 06 | ✅ |
| `H-RENDER-TO-FRAME` | 06 → 05 | ✅（符号名已由 `Window.render` 更正为 `FlutterView.render`，行号 379 未变） |
| `H-RENDER-TO-TEXT` | 06 → 09 | ✅ |
| `H-FRAME-TO-INPUT` | 05 → 07 | ✅ |
| `H-PLATFORM-TO-INPUT` | 11 → 07 | ✅ |
| `H-INPUT-TO-PLATFORM` | 07 → 11 | ✅（v3 修订：语义树走 `updateSemantics`，不走 `sendPlatformMessage`） |
| `H-FRAME-TO-WEB` | 05 → 10 | ✅ |
| `H-TEST-TO-FRAME` | 12 → 05 | ✅ |

---

## 四、按目标选阅读路径

### 4.1 「我想搞懂 App 是怎么跑起来的」
```
FLOW-04（引擎启动与 runApp）
  → FLOW-08（Widget/Element 树，理解 build）
  → FLOW-05（一帧怎么走完）
  → FLOW-06（这一帧怎么画到屏幕上）
```

### 4.2 「我想做热重载 / 排查热重载不生效」
```
FLOW-03（整篇）→ 重点看 §5 Dart↔C++ 边界：reloadSources 是 VM Service RPC，不在引擎
其中「状态保住的边界」看 FLOW-08 的 Element 复用章节
```

### 4.3 「我想写自定义引擎 / 嵌入 Flutter」
```
FLOW-11（宿主嵌入 + 通道）
  → FLOW-04（Shell::Create / 四个 task runner）
  → FLOW-05（引擎侧怎么驱动帧，自定义 embedder 必须实现的接口）
```

### 4.4 「我遇到掉帧，想定位」
```
FLOW-05 §3.13（延迟上界推导 + 掉帧三段归因）
  → FLOW-06（repaint boundary / raster cache / Impeller 分派）
  → FLOW-09（文本排版是否在 UI 线程占了大头）
```

### 4.5 「我遇到手势冲突 / 点击不灵」
```
FLOW-07（命中测试 → 竞技场 → recognizer）
  → FLOW-06（RenderBox.hitTest 的树遍历语义）
```

### 4.6 「我要做无障碍适配」
```
FLOW-07（语义树生成与增量上报）
  → FLOW-11（Android AccessibilityBridge / iOS 桥接）
```

### 4.7 「我想懂 Flutter Web 为什么能跑同一份代码」
```
FLOW-10（整篇，重点是 native↔web 五项对照表）
  → FLOW-05（对照 native 的帧契约）
```

### 4.8 「我要给 Flutter 提 PR」
```
FLOW-12（presubmit 会拒掉什么、三层测试边界）
  → FLOW-01（工具链怎么起）
  → FLOW-02（构建流水线）
```

### 4.9 「我想了解 Flutter 的构建体系」
```
FLOW-02（create → assemble → kernel → AOT → 平台产物）
  → FLOW-03（增量这一支）
```

---

## 五、不确定项登记（诚实清单）

本树是**部分树**，有三类内容**无法在本仓库内查证**。全部登记在各文档的 `unverifiable` 字段，共 **86 条**；另有 **88 条** `open_questions`（查到了线索但结论未闭合）。

### 5.1 三类系统性不可得（全体文档共有）

| 类别 | 原因 | 影响流程 |
| --- | --- | --- |
| **Skia 内部实现** | `engine/src/flutter/skia` 只有 `BUILD.gn`/`flutter_defines.gni`/`modules/`，Skia 由 DEPS 拉取（`skia_revision=4d643caa4c109538b41e5ff54c5af25d0aef0164`） | 06、09 |
| **Dart SDK 内部** | `engine/src/flutter/third_party/dart` **目录不存在、0 跟踪文件**（`DEPS:58` pin `b79f78a71ef8dd6adabeb30e1d820ea6d339ed06`） | 03、04 |
| **构建与运行产物** | 无 `bin/cache`、无引擎 `out/`、无 `build/`，**任何编译/运行都不可执行** | 全部 |

### 5.2 各文档不确定项分布

| 文档 | unverifiable | open_questions |
| --- | ---: | ---: |
| 01-tool-lifecycle | 5 | 5 |
| 02-build-pipeline | 9 | 12 |
| 03-compile-hotreload | 5 | 4 |
| 04-engine-init | 7 | 7 |
| 05-frame-lifecycle | 7 | 10 |
| 06-render-pipeline | 8 | 9 |
| 07-input-and-semantics | 9 | 8 |
| 08-widget-element-tree | 5 | 7 |
| 09-text-layout | 8 | 6 |
| 10-web-engine | 5 | 6 |
| 11-platform-embedding | 10 | 6 |
| 12-test-and-ci | 8 | 8 |
| **合计** | **86** | **88** |

### 5.3 探索中纠正的 8 个常见错误（本套文档的价值所在）

这些不是「文档写得好」，而是**本次探索实测推翻的流行说法**。每条都能在对应文档里找到 `file:line`：

| # | 流行说法 | 实测结论 | 出处 |
| --- | --- | --- | --- |
| 1 | `dart:ui` 通过 `Dart_InitializeApiDL` 绑定 native | ❌ 该符号全树只在 Fuchsia [`zircon_ffi/dart_dl.cc:10`](../../../flutter/engine/src/flutter/shell/platform/fuchsia/dart_pkg/zircon_ffi/dart_dl.cc#L10)。实际走 `Dart_SetFfiNativeResolver`（[`lib/ui/dart_ui.cc:360`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L360)）+ `FFI_FUNCTION_LIST` 宏表 | FLOW-04 |
| 2 | Dart VM 在 `Engine::Run` 里启动 | ❌ 在 `Shell::Create` 内 `shell.dart` → [`shell.cc:211`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L211) 的 `DartVMRef::Create` 就已启动，**早于** `Engine::Run` | FLOW-04 |
| 3 | 构建系统把 `Target` 依赖图交给 ninja 做拓扑排序 | ❌ `build_system/` 全目录 `ninja` 零命中。实际是 `_BuildInstance.invokeTarget`（[`build_system.dart:1000`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1000)）用 `Future.wait` + `AsyncMemoizer` 做并发后序 DFS。ninja 只出现在桌面宿主的 CMake 路径 | FLOW-02 |
| 4 | 热重载的 `reloadSources` 由引擎 C++ 实现 | ❌ 引擎侧**从未存在**该实现（`git log -S` 在 93080 commits 上零命中）。它是 **Dart VM Service 标准 RPC**，实现在 Dart SDK（不在本树） | FLOW-03 |
| 5 | `SchedulerBinding` 会按优先级排序 transientCallbacks | ❌ 全文无 `sort()`。`_transientCallbacks` 是 Map，遍历序 = **注册序**（[`scheduler/binding.dart:565`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L565)/`:1264`）。只有 `flushCompositingBits` 按 depth 排序 | FLOW-05 |
| 6 | `dart:ui` 里还有 `Window` 类 | ❌ 本树已无 `Window` 类，只剩 `FlutterView`([`window.dart:87`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L87))、`SingletonFlutterWindow`(:436)、`window` 单例(:1131) | FLOW-05/06 |
| 7 | Flutter 自己做文本 shaping | ❌ 不做。`txt/src/txt/` 只是接口层（`paragraph_builder.cc` 全文 27 行），实现在 `txt/src/skia/`；「不可见边界」精确画在 [`paragraph_skia.cc:297`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L297) 的 `paragraph_->layout(width)` | FLOW-09 |
| 8 | Web 有 CanvasKit / skwasm / HTML 三种渲染后端 | ❌ HTML 后端已删除（提交 `6b5b468a601`）。本树 `configuration.dart` 无 `Renderer` 枚举，只有 `flutterWebUseSkwasm:194`、`useSkia:201` 两个环境变量开关；`enum Renderer` 只在测试工具 [`engine/src/flutter/lib/web_ui/dev/felt_config.dart:11`](../../../flutter/engine/src/flutter/lib/web_ui/dev/felt_config.dart#L11) | FLOW-10 |

---

## 六、核心事实速查

| 事实 | 值 / 位置 |
| --- | --- |
| 仓库体积 | 725 MB（`engine/` 77M、`packages/` 92M、`dev/` 32M） |
| Dart 文件数 | 6656 |
| 引擎 C++/头文件 | 3379（`engine/` 下 `.cc` + `.h`） |
| 引擎 Java/Kotlin | 277 |
| `packages/flutter/lib/src` | ≈ 60 万行（material 21 万 / widgets 16.1 万 / rendering 5.3 万 / cupertino 4.8 万） |
| `packages/flutter_tools/lib/src` | 389 文件 / 20.5 万行 |
| `engine/src/flutter/lib/web_ui` | 504 文件 / 20.9 万行（Web 第二实现） |
| `engine/src/flutter/impeller` | 906 文件 / 17.9 万行 |
| 引擎版本机制 | **`bin/internal/engine.version` 在本树不存在**；改由 `content_aware_hash.sh` 对 (DEPS + engine/ + release-candidate-branch.version) 现算对象哈希 |
| `last_engine_commit.sh` | **在本树已坏**（缺 `release-candidate-branch.version`，实测 exit 1） |
| 增量编译产物 | `main.dart.incremental.dill`（**不是** `app.dill.incremental.dill`），[`resident_runner.dart:1129`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1129) |
| Web 请求首帧 | **不用 rAF**，用 `Timer.run`（[`frame_service.dart:150`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L150)/`:166`）；稳态帧才用 `requestAnimationFrame`(:97) |
| Web 刷新率 | `EngineFlutterDisplay.refreshRate` 硬编码 60（[`display.dart:19`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/display.dart#L19)，带 TODO） |
| Impeller 分派粒度 | **整棵树**（`RenderToTarget` 里 Dispatch 给 `CanvasDlDispatcher`）；Skia 则是每个 DisplayList 立即回放 |
| 语义树传输 | `updateSemantics`([`platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982)) → `UpdateSemantics`([`platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720))；**不经** `sendPlatformMessage` |
| `--fast-start` | 已由提交 `33edd494217`（2025-09-02）整体移除 |

---

## 七、目录结构与工具

```
source_learn/flutter/
├── plan/
│   ├── 00-execution-plan.md      # 执行计划（12 流程、4 层架构、14 个 handoff、文档契约）
│   ├── 01-contract.md            # 流程契约（冻结，含 v1→v5 修订记录）
│   ├── 02-agent-prompts.md       # 12 个子 Agent 的完整提示词
│   └── 03-run-log.md             # 执行日志（批次、核对、修订、风险）
└── docs/
    ├── INDEX.md                  # ← 本文件
    ├── _audit.md                 # 锚点校验报告（脚本生成）
    ├── verify_anchors.py         # 锚点机械校验脚本（零依赖）
    └── 01 ~ 12                   # 12 份流程正文
```

### 校验脚本用法

```bash
cd /home/edwin/SourceCode/source_learn/flutter/docs

# 校验全部文档（只打印汇总）
python3 verify_anchors.py

# 只校验某一份，并打印失败明细
python3 verify_anchors.py 05-frame-lifecycle.md --verbose

# 重新生成 _audit.md
python3 verify_anchors.py --write-audit

# 指定源码根（默认自动探测 /home/edwin/SourceCode/flutter）
FLUTTER_ROOT=/path/to/flutter python3 verify_anchors.py
```

脚本原理：解析文档中的三种锚点写法（表格行 / 内联 `符号 @ 路径:行号` / front-matter），
读取该文件第 N 行（允许 ±1 行），检查是否含声明的符号标识符。
**不调用任何 LLM，零 token 成本**，可随时重跑。

---

## 八、验证与边界声明

**已做的验证**
- 1922 条锚点全部机械校验通过（100%），报告见 [_audit.md](./_audit.md)
- 每个 handoff 的 `to` 行号均由总控在批次核对时独立 `sed -n` 复核
- 8 条「纠正流行说法」的结论均已由总控逐条 `grep` / `sed` 复核
- 规划文档（`00-execution-plan.md` / `01-contract.md`）本身也过校验，共 70 条

**明确未做**
- ❌ 未编译、未运行任何 Flutter 代码（无 `bin/cache`，做不到）
- ❌ 未验证 Skia / Dart SDK 内部行为（源码不在本树）
- ❌ 未在真机/浏览器上观测运行期行为
- ✅ 凡属以上三类的结论，一律已登记在对应文档的 `unverifiable` 或 `open_questions` 中，**没有用推测填充**

---

## 九、如何继续扩展

对某个源码目录有新的提问时（rules.md 第 2 条），按以下流程：

1. 在 `docs/` 下新建文档，命名 `NN-<topic>.md`（NN 接着 13 起）或 `q-<主题>.md`
2. 复用同一套 front-matter 契约（见 [plan/01-contract.md](../plan/01-contract.md) §三）
3. 锚点用同样的 `符号 @ 路径:行号` 格式，写完后跑 `python3 verify_anchors.py <新文件> --verbose`
4. 在本 INDEX 的 §一 表格里追加一行，并在 §四 增加对应阅读路径

新增流程若要接入现有衔接图，需在 [plan/01-contract.md](../plan/01-contract.md) 的冻结表中新增 handoff anchor_id，
并走一次修订记录——**不要自创锚点绕过契约**，这是本套文档 1922/1922 全过的前提。
