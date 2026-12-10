# Flutter 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/flutter`
> 版本：`3.33.0-0.0.pre-8984-gb83ab5fcd42`（`master`，HEAD `b83ab5fcd42`，2026-12-07）
> 引擎：**monorepo 内嵌**，位于 `engine/src/flutter`（已合并进 flutter/flutter，非独立 engine 仓库）
> 规划时间：2026-12-07　编排方式：1 总控（lead） + 12 流程 Agent
> 产出目录：`source_learn/flutter/plan`（计划+提示词+契约）与 `source_learn/flutter/docs`（探索结果）

---

## 一、为什么是这 12 条流程

Flutter 的技术栈是「**Dart 框架 → dart:ui → 引擎 Shell → 平台宿主**」四层，再加两条侧翼
（工具链 `flutter_tools`、产物与集成验证）。本次规划不按目录罗列，而按**一次真实动作的完整跨层路径**
切分，保证每条流程都有明确的入口符号与出口符号，能机械校验、能互相咬合。

关键判据（均已在规划期实测）：

1. **框架层体量**：`packages/flutter/lib/src` 约 60 万行 Dart（material 21 万、widgets 16 万、rendering 5.3 万、services 3 万）。
2. **引擎层体量**：`engine/src/flutter` 约 100 万行 C++/Dart（shell 23M、impeller 13M、lib 15M、txt 6.3M、display_list 4M、flow 1.1M）。
3. **Web 引擎是第二实现**：`engine/src/flutter/lib/web_ui` 504 个 Dart 文件 / 21 万行，与 native 实现是**并列**关系，必须单开一条。
4. **工具链自成一极**：`packages/flutter_tools/lib/src` 389 文件 / 20.5 万行，是 `flutter run/build/test` 的全部实现。
5. **仓库是"部分树"**：`engine/src/flutter/skia` 只有 `BUILD.gn`/`modules`，无 Skia 源码（由 DEPS 拉取，`skia_revision=4d643caa...`）；
   无 `bin/cache`、无 `build/` 产物。**凡涉及 Skia 内部与构建产物的结论必须标 `unverifiable`，不得臆测。**

---

## 二、12 条流程总览

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 工具链命令生命周期 | `flow-tool` | `01-tool-lifecycle.md` | `flutter run` 这条命令从 bash 到 Dart 到设备，走了哪些阶段？ |
| FLOW-02 | 项目创建与构建产物流水线 | `flow-build` | `02-build-pipeline.md` | 从 `flutter create` 到 APK/iOS 包，谁生成什么、谁调谁？ |
| FLOW-03 | 编译、热重载与 Attach | `flow-hotreload` | `03-compile-hotreload.md` | 改一行 Dart，怎么变成新代码并保住状态？ |
| FLOW-04 | 引擎启动、隔离区与初始化 | `flow-engine-init` | `04-engine-init.md` | 进程起来 → VM 起来 → `main()` 被调，中间发生了什么？ |
| FLOW-05 | 一帧的完整生命周期 | `flow-frame` | `05-frame-lifecycle.md` | vsync → build/layout/paint → 光栅化 → 上屏，跨 4 层怎么串？ |
| FLOW-06 | 渲染管线：从 Widget 到 GPU | `flow-render` | `06-render-pipeline.md` | RenderObject、Layer、DisplayList、Impeller 之间是什么关系？ |
| FLOW-07 | 输入、手势与语义 | `flow-input` | `07-input-and-semantics.md` | 手指按下到 `onTap`，以及无障碍树如何同步？ |
| FLOW-08 | Widget/Element 树与状态 | `flow-widget` | `08-widget-element-tree.md` | build 如何被调度、复用与重建？Provider/InheritedWidget 为什么能冒泡？ |
| FLOW-09 | 文本排版与文字渲染 | `flow-text` | `09-text-layout.md` | `Text` 如何变成字形？txt 与 Impeller 的边界在哪？ |
| FLOW-10 | Web 引擎 | `flow-web` | `10-web-engine.md` | 同一份 Dart 代码在浏览器里怎么跑？CanvasKit/skwasm/DOM 如何选择？ |
| FLOW-11 | 平台通道与宿主嵌入 | `flow-platform` | `11-platform-embedding.md` | MethodChannel 的字节怎么过 JNI/ObjC，宿主如何持有引擎？ |
| FLOW-12 | 测试体系与 CI 产物 | `flow-test` | `12-test-and-ci.md` | 三层测试怎么跑？presubmit 都验什么？构建产物如何发布？ |

### 2.1 依赖与阅读顺序（含并行度建议）

```
第 1 批（无依赖，可并行 4 个）
  FLOW-01 工具链命令生命周期 ──┐
  FLOW-08 Widget/Element 树   │   （框架核心，是 05/06/09 的前置认知，但不产出硬锚点依赖）
  FLOW-12 测试与 CI            │
  FLOW-10 Web 引擎             ┘   （与 native 并列，可完全独立开展）

第 2 批（依赖第 1 批的入口锚点）
  FLOW-02 构建流水线   ← FLOW-01（H-CMD-TO-BUILD）
  FLOW-04 引擎启动     ← FLOW-01（H-TOOL-TO-ENGINE）
  FLOW-11 平台嵌入     ← FLOW-04（H-ENGINE-TO-EMBEDDER）
  FLOW-06 渲染管线     ← FLOW-08（H-WIDGET-TO-RENDER）
  FLOW-09 文本排版     ← FLOW-06（H-RENDER-TO-TEXT）、FLOW-04（H-ENGINE-TO-TEXT）

第 3 批（依赖前两批）
  FLOW-03 编译/热重载  ← FLOW-01（H-CMD-TO-HOTRELOAD）、FLOW-02（H-BUILD-TO-HOTRELOAD）
  FLOW-05 一帧生命周期 ← FLOW-04（H-ENGINE-TO-FRAME）、FLOW-06（H-RENDER-TO-FRAME）
  FLOW-07 输入与语义   ← FLOW-06（H-FRAME-TO-INPUT）、FLOW-11（H-PLATFORM-TO-INPUT）

第 4 批
  FLOW-12 回填 CI 视图 ← 全部（只读 handoff，不反向依赖）
```

**并行度建议**：总控一次最多同时放 **4 个**子 Agent（同批内互不依赖），每批结束后总控做一次
handoff 锚点核对 + 契约修订，再放下一批。12 条流程按 4 批跑完，总控的核对点是 3 个。

### 2.2 与 AOSP 项目的差异（本项目的特殊约束）

| 维度 | AOSP 版 | Flutter 版（本计划） |
| --- | --- | --- |
| 语言 | Java / C++ / C | **Dart + C++ + Java/ObjC + TS** 四种 |
| 树完整性 | 完整（96 GB） | **部分树**：无 Skia 源码、无 `bin/cache`；涉及处必须标 `unverifiable` |
| 跨层证据 | 同进程为主 | 大量 **Dart↔C++ FFI 边界**（`dart:ui` native 绑定），锚点要成对给（Dart 侧 + C++ 侧） |
| 可选验证 | 无法编译 | **部分可验证**：`flutter analyze`/`dart analyze` 可用；引擎 C++ 不可编（无 build 目录与完整 third_party） |
| 双实现 | 无 | native 与 **web_ui** 是两套实现，FLOW-10 必须显式声明"哪些结论不适用于 web" |

---

## 三、冻结的跨流程接口锚点（handoff anchor）

> **任何子 Agent 只能引用下表中的 anchor_id，不得自创。** 发现缺失按 §4.4 提修订，由总控补入。
> 所有行号均为**规划期实测**（2026-12-07，HEAD `b83ab5fcd42`）。

| anchor_id | 上游 → 下游 | from（上游产出什么） | to（下游从哪接，含实测行号） |
| --- | --- | --- | --- |
| `H-CMD-TO-BUILD` | 01 → 02 | `runCommand` 完成参数解析、环境校验，决定走 `assemble` | `AssembleCommand.runCommand` @ [`packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401) |
| `H-CMD-TO-HOTRELOAD` | 01 → 03 | 命令选定目标设备并交由 `ResidentRunner` 持有会话 | `HotRunner` 构造 @ [`packages/flutter_tools/lib/src/run_hot.dart:66`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L66) |
| `H-BUILD-TO-HOTRELOAD` | 02 → 03 | 首次构建产出 kernel + assets，并部署到设备 | `HotRunner._reloadSources` @ [`packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958) 之前的首次 `start` |
| `H-TOOL-TO-ENGINE` | 01 → 04 | 工具把启动参数（入口文件、AOT/JIT、asset 目录）交给宿主 | `FlutterEngine` 构造 @ [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205) |
| `H-ENGINE-TO-EMBEDDER` | 04 → 11 | Engine 创建完成，`Shell` 持平台线程任务运行器，准备被嵌入 | `Shell::Create` @ [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221) |
| `H-ENGINE-TO-FRAME` | 04 → 05 | 引擎 `Run` 后 Isolate 就绪，可接收 vsync 并驱动 frame | `Engine::Run` @ [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) |
| `H-ENGINE-TO-TEXT` | 04 → 09 | 引擎初始化字体管理器并注入 `dart:ui` | `FontCollection` / `TextShaper` 注册（`engine/src/flutter/txt/src/txt/font_collection.cc`） |
| `H-WIDGET-TO-RENDER` | 08 → 06 | build 产出 Element 树，flush 阶段生成 RenderObject 树 | `void WidgetsBinding.drawFrame` @ [`packages/flutter/lib/src/widgets/binding.dart:1582`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1582) |
| `H-RENDER-TO-FRAME` | 06 → 05 | `render` 把 `Scene` 交给引擎，帧进入光栅化 | `void FlutterView.render` @ [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) |
| `H-RENDER-TO-TEXT` | 06 → 09 | 绘制阶段遇到文本，需要 Paragraph 提供尺寸与绘制 | `RenderParagraph` 及其 `TextPainter` 布局（`packages/flutter/lib/src/rendering/paragraph.dart`） |
| `H-FRAME-TO-INPUT` | 05 → 07 | 帧提交后窗口可接收输入事件 | `void GestureBinding.handlePointerEvent` @ [`packages/flutter/lib/src/gestures/binding.dart:392`](../../../flutter/packages/flutter/lib/src/gestures/binding.dart#L392) |
| `H-PLATFORM-TO-INPUT` | 11 → 07 | 宿主把平台原始触摸/按键数据打包成 `PointerDataPacket` 送进引擎 | `PlatformDispatcher.onPointerDataPacket` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465) |
| `H-INPUT-TO-PLATFORM` | 07 → 11 | 语义树更新与文本输入需要回传平台 | **语义树**：`PlatformDispatcher.updateSemantics` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:982`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L982) → `PlatformConfigurationNativeApi::UpdateSemantics` @ [`engine/src/flutter/lib/ui/window/platform_configuration.cc:720`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L720)；**语义事件/通道消息**：`PlatformDispatcher.sendPlatformMessage` @ [`engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678)。上游发起点为 `SemanticsOwner.sendSemanticsUpdate` @ [`packages/flutter/lib/src/semantics/semantics.dart:5105`](../../../flutter/packages/flutter/lib/src/semantics/semantics.dart#L5105) |
| `H-FRAME-TO-WEB` | 05 → 10 | native 帧契约（beginFrame/drawFrame/render）是 web 要对齐的基准 | `FrameService` @ [`engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart:21`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/frame_service.dart#L21) |
| `H-TEST-TO-FRAME` | 12 → 05 | 测试用 fake 时钟同步驱动帧，需要与真实帧调度同构 | `AutomatedTestWidgetsFlutterBinding` @ [`packages/flutter_test/lib/src/binding.dart:2404`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2404) |

**运行期已实测的补充锚点（供各 Agent 直接引用，避免重复找行号）**

| 符号 | 位置 |
| --- | --- |
| `Future<void> main` | [`packages/flutter_tools/lib/executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67) |
| `FlutterCommandRunner.run` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397) |
| `Future<int> run`（工具引导） | [`packages/flutter_tools/lib/runner.dart:48`](../../../flutter/packages/flutter_tools/lib/runner.dart#L48) |
| `CreateCommand.runCommand` | [`packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) |
| `RunCommand.runCommand` | [`packages/flutter_tools/lib/src/commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769) |
| `KernelSnapshot` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:137`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L137) |
| `connectToVmService` | [`packages/flutter_tools/lib/src/vmservice.dart:342`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L342) |
| `SchedulerBinding.handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) |
| `SchedulerBinding.handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341) |
| `SchedulerBinding.scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) |
| `RendererBinding.drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) |
| `PipelineOwner.flushLayout` / `flushCompositingBits` / `flushPaint` | [`packages/flutter/lib/src/rendering/object.dart:1139`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L1139) / `:1241` / `:1295` |
| `RenderObject.paintChild` | [`packages/flutter/lib/src/rendering/object.dart:251`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L251) |
| `Element.updateChild` | [`packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017) |
| `BuildOwner.buildScope` | [`packages/flutter/lib/src/widgets/framework.dart:3091`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3091) |
| `void runApp` | [`packages/flutter/lib/src/widgets/binding.dart:1946`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1946) |
| `GestureArenaManager.resolve` | [`packages/flutter/lib/src/gestures/arena.dart:54`](../../../flutter/packages/flutter/lib/src/gestures/arena.dart#L54) |
| `MethodChannel` | [`packages/flutter/lib/src/services/platform_channel.dart:291`](../../../flutter/packages/flutter/lib/src/services/platform_channel.dart#L291) |
| `PlatformDispatcher.onPointerDataPacket` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:465`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L465) |
| `PlatformDispatcher.sendPlatformMessage` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:678`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L678) |
| `FlutterView.render`（本树已无 `Window` 类；`window` 单例类型为 `SingletonFlutterWindow`） | [`engine/src/flutter/lib/ui/window.dart:379`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L379) |
| `PlatformDispatcher.scheduleFrame` | [`engine/src/flutter/lib/ui/window.dart:812`](../../../flutter/engine/src/flutter/lib/ui/window.dart#L812)（转发到 dispatcher） |
| `Engine::Run` | [`engine/src/flutter/shell/common/engine.cc:215`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L215) |
| `Shell::Create` | [`engine/src/flutter/shell/common/shell.cc:221`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L221) |
| `Shell::OnPlatformViewScheduleFrame` | [`engine/src/flutter/shell/common/shell.cc:1208`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1208) |
| `Shell::OnAnimatorBeginFrame` | [`engine/src/flutter/shell/common/shell.cc:1480`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1480) |
| `Animator::BeginFrame` | [`engine/src/flutter/shell/common/animator.cc:81`](../../../flutter/engine/src/flutter/shell/common/animator.cc#L81) |
| `Rasterizer::Draw` | [`engine/src/flutter/shell/common/rasterizer.cc:275`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L275) |
| `Rasterizer::DoDraw` | [`engine/src/flutter/shell/common/rasterizer.cc:536`](../../../flutter/engine/src/flutter/shell/common/rasterizer.cc#L536) |
| `CompositorContext::ScopedFrame::PaintLayerTreeSkia` | [`engine/src/flutter/flow/compositor_context.cc:157`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L157) |
| `ParagraphBuilderSkia::Build`（FLOW-09 出口；`ParagraphBuilder::Build` 仅为纯虚声明 [`txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69)） | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82) |
| `CompositorContext::ScopedFrame::PaintLayerTreeImpeller` | [`engine/src/flutter/flow/compositor_context.cc:183`](../../../flutter/engine/src/flutter/flow/compositor_context.cc#L183) |
| `LayerTree::Paint` | [`engine/src/flutter/flow/layers/layer_tree.cc:96`](../../../flutter/engine/src/flutter/flow/layers/layer_tree.cc#L96) |
| `Surface::AcquireFrame` | [`engine/src/flutter/flow/surface.h:40`](../../../flutter/engine/src/flutter/flow/surface.h#L40) |
| `SurfaceFrame::Submit` | [`engine/src/flutter/flow/surface_frame.cc:63`](../../../flutter/engine/src/flutter/flow/surface_frame.cc#L63) |
| `DisplayListBuilder::Build` | [`engine/src/flutter/display_list/dl_builder.cc:161`](../../../flutter/engine/src/flutter/display_list/dl_builder.cc#L161) |
| `DartIsolate::RunFromLibrary` | [`engine/src/flutter/runtime/dart_isolate.cc:912`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L912) |
| `FlutterJNI.nativeInit` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:194`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L194) |
| `FlutterMain::Register` 调用点 | [`engine/src/flutter/shell/platform/android/library_loader.cc:20`](../../../flutter/engine/src/flutter/shell/platform/android/library_loader.cc#L20) |

---

## 四、文档契约（**强制**，所有子 Agent 必须遵守）

### 4.1 目录与文件命名

```
source_learn/flutter/
├── plan/
│   ├── 00-execution-plan.md        # 本文件（总控维护）
│   ├── 01-contract.md              # 流程契约 + handoff 锚点（冻结，总控维护）
│   ├── 02-agent-prompts.md         # 12 个子 Agent 的完整提示词（总控维护）
│   └── 03-run-log.md               # 执行日志：批次、耗时、偏差、修订（总控维护）
└── docs/
    ├── INDEX.md                    # 总索引 + 阅读路径 + 衔接图（总控在全部完成后写）
    ├── _audit.md                   # 锚点校验报告（脚本生成）
    ├── verify_anchors.py           # 锚点机械校验脚本（零依赖，总控写）
    └── NN-<topic>.md               # 12 份流程文档，命名严格对应 §2 表格
```

- 文档编号 `NN` 与流程 ID 一一对应，**不允许改号**；新增流程只能占用 13 之后。
- 子 Agent **只写 `docs/` 下自己的那一份文件**，不得改 `plan/`、不得改他人文档。
- 对某个源码目录的追加提问（rules.md 第 2 条），结果一律落到 `docs/` 下的新文件，
  命名 `NN-<topic>.md` 或 `q-<主题>.md`，并在 `INDEX.md` 追加一行。

### 4.2 文档 front-matter（第一行开始，字段一个不能少）

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42          # 必须与实测 HEAD 一致
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号名 @ packages/flutter/lib/src/xxx.dart:123"
exit_anchor:  "符号名 @ engine/src/flutter/xxx.cc:456"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ 路径:行号"
  - peer: FLOW-0Z
    direction: in
    anchor_id: "H-YYY"
    from: "..."
    to:   "符号 @ 路径:行号"

unverifiable: ["skia 内部实现（本树无 skia 源码）", "构建产物（本树无 bin/cache）"]
open_questions: ["未查实的写这里，不要猜"]
---
```

### 4.3 文档正文骨架（每份必须齐这几节）

1. **一句话总览** —— 用一句话说清这条流程从哪里到哪里。
2. **时序图** —— mermaid `sequenceDiagram` 或 `flowchart`，节点用**真实符号名**。
3. **分阶段正文** —— 每阶段：做什么 / 关键代码锚点 / 为什么这么设计 / 常见误解。
4. **锚点表** —— 铁律格式，供脚本机械校验：

   ```
   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `SchedulerBinding.handleBeginFrame` | `packages/flutter/lib/src/scheduler/binding.dart:1229` | vsync 回调入口 |
   ```

   **行号规则**：必须是 `grep -n` 得到的真实行号；符号名必须出现在该行（或该行±1）。
   只写「大概在这个文件」的一律视为不合格。
5. **Dart ↔ C++ 边界说明**（涉及 `dart:ui` 的流程必写）—— 两侧符号成对给出。
6. **与其他流程的衔接** —— 只允许用 §3 的 anchor_id。
7. **open_questions** —— 查不到就写这里，**禁止用"应该是/通常"补齐**。

### 4.4 质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 会列出失败项 |
| 用推测代替「查不到」 | 必须移入 `open_questions` |
| 引用 Skia / 构建产物内部细节 | 先查 `engine/src/flutter/skia`，只有 `BUILD.gn` 则标 `unverifiable` |
| 自创 handoff anchor | 一票否决 |
| 改动 `plan/` 或他人文档 | 一票否决 |
| 只写"框架层"不写"引擎层"（FLOW-05/06/09 尤其） | 视为未完成（没有跨层证据） |

---

## 五、子 Agent 通用约束（每条提示词都会重复一遍）

1. **只读源码，只在 `docs/` 写自己的那一份文件。** 不得 `git checkout/commit/stash`，不得修改源仓库任何文件。
2. **不要编译/构建**：本树无 `bin/cache`、无引擎 build 目录；不要尝试 `flutter build`。
   可以用 `grep`/`rg`、`read`、`git log`、`git show`、`dart analyze`（仅在需要确认 API 存在性时）。
3. **行号必须实测**：给每个锚点前先跑 `grep -n` 确认；写完后用
   `python3 ../plan/verify_anchors.py` 自检（脚本支持按文档过滤）。
4. **大文件用法**：`packages/flutter/lib/src/widgets/framework.dart`(7502 行)、
   `rendering/object.dart`(6893 行)、`semantics/semantics.dart`(7503 行)、
   `shell/common/shell.cc`(2644 行) 等，必须先用 `grep -n` 定位再按 offset 读片段，
   **不要整文件读**。
5. **版本口径**：所有结论以 HEAD `b83ab5fcd42` 为准；引用历史行为时用 `git log -S`/`git blame`，
   并注明"历史上曾是"。
6. **完成标志**：写完后回报给总控一段 ≤200 字的摘要，含：文档路径、锚点条数、
   `unverifiable` 条数、`open_questions` 条数、与契约不符之处（若有）。

---

## 六、执行步骤（总控操作手册）

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| S0 | 摸底：目录体量、版本、可行落点（**已完成**，见 §一） | 本计划 §一/§二/§三 |
| S1 | 冻结 `01-contract.md` 与 `02-agent-prompts.md` | 两份 plan 文档 |
| S2 | 写 `docs/verify_anchors.py`（适配本仓库路径规则） | 校验脚本 |
| S3 | 第 1 批：并发 4 个 Agent（FLOW-01/08/10/12） | 4 份 docs |
| S4 | 总控核对：脚本跑这 4 份，读 handoff，补契约（如有修订写 `03-run-log.md`） | 核对记录 |
| S5 | 第 2 批：并发 4 个 Agent（FLOW-02/04/06/11，先补 09 的前置） | 4 份 docs |
| S6 | 第 3 批：并发 4 个 Agent（FLOW-03/05/07/09） | 4 份 docs |
| S7 | 第三批后总控写 `docs/INDEX.md`（含 mermaid 衔接图与按场景阅读路径） | 总索引 |
| S8 | 全量校验：`verify_anchors.py` 全跑，生成 `_audit.md`；差异项回退给对应 Agent 修 | 校验报告 |
| S9 | 交付：`docs/` 12 份 + INDEX + _audit，按 rules.md 要求汇报 | 最终产出 |

**回退策略**：某 Agent 产出的锚点失败率 > 5%，或跨层证据缺失（只写一层），
总`控`打回该 Agent 重写对应章节，**不新增 Agent、不拆分**，避免编号漂移。

---

## 七、验收标准

- [ ] `docs/` 下 12 份流程文档齐全，编号与 §2 表格严格一致
- [ ] 每份 front-matter 字段齐全，`source_rev` 均为 `b83ab5fcd42`
- [ ] `verify_anchors.py` 全量通过率 100%（失败项必须修到 0，不接受"另 N 条需人工复核"这种含糊项）
- [ ] 至少 6 条流程（01/03/04/05/06/11）同时给出 Dart 侧与 C++ 侧锚点
- [ ] `unverifiable` 项全部显式列出，集中在 Skia 内部、构建产物、平台专有 SDK 三处
- [ ] `docs/INDEX.md` 含衔接图、按场景阅读路径（"我想懂热重载"/"我想做自定义引擎"…）
- [ ] `plan/03-run-log.md` 记录了批次、每个 Agent 的偏差与契约修订
