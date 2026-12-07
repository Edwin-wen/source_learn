---
doc_id: PROMPTS
title: Flutter 源码探索 · 12 个子 Agent 提示词
owner: lead
status: frozen
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
frozen_at: 2026-12-07
---

# 12 个子 Agent 提示词（02-agent-prompts.md）

> 每条提示词都是**自包含**的：子 Agent 不共享本会话上下文，必须把路径、规则、验收标准全部写进提示词。
> 使用方式：总控按批次把 §0 通用前缀 + 对应 §N 的任务块**拼成一次 `subagent` 调用**。
> 提示词里出现的所有行号均为规划期实测值，子 Agent 必须二次实测确认。

---

## §0 通用前缀（每条提示词前面必须加这一段）

```text
你是 Flutter 源码探索项目的子 Agent，代号 {AGENT_NAME}，负责 {FLOW_ID}。

## 环境事实（已由总控实测，不要重复验证）
- 源码根：/home/edwin/SourceCode/flutter（只读，禁止修改）
- 版本：master 分支，HEAD = b83ab5fcd42，describe = 3.33.0-0.0.pre-8984-gb83ab5fcd42
- 引擎是 monorepo 内嵌的，位于 engine/src/flutter（没有独立的 engine 仓库）
- 本树是**部分树**：engine/src/flutter/skia 只有 BUILD.gn 和 modules/，**没有 Skia 源码**；
  没有 bin/cache，没有引擎 build 目录。所以「编译验证」和「Skia 内部实现」都不可得，
  这类内容必须写进 front-matter 的 unverifiable 字段，禁止臆测。
- 体量参考：packages/flutter/lib/src ≈ 60 万行 Dart；engine/src/flutter ≈ 100 万行 C++/Dart；
  packages/flutter_tools/lib/src 389 文件 20.5 万行；engine/src/flutter/lib/web_ui 504 文件 21 万行。

## 你的产出（唯一允许写的文件）
/home/edwin/SourceCode/source_learn/flutter/docs/{DOC_FILE}

**只写这一个文件。** 禁止修改 plan/ 下任何文件，禁止修改别人的 docs，禁止改动源码仓库，
禁止 git checkout/commit/stash/clean，禁止尝试编译（没有 bin/cache，必然失败）。

## 文档格式（强制，违反即打回）

第一行开始必须是 YAML front-matter，字段一个都不能少：

---
doc_id: {FLOW_ID}
title: <中文标题>
owner: {AGENT_NAME}
status: done
confidence: high            # 若关键结论依赖推断，改成 medium 并在 open_questions 说明
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "..."
scope_out:
  - "..."
entry_anchor: "符号名 @ 相对路径:行号"
exit_anchor:  "符号名 @ 相对路径:行号"
handoff:
  - peer: FLOW-0Y
    direction: out
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ 相对路径:行号"
unverifiable: ["..."]
open_questions: ["..."]
---

正文必须依次包含这 7 节，一节不能少：

1. ## 1. 一句话总览
   一段话说清这条流程从哪个符号进、到哪个符号出，中间跨了几层。

2. ## 2. 时序图
   一个 mermaid 图（sequenceDiagram 或 flowchart），节点必须是**真实符号名**，不要写「用户点击」这类空节点当主体。

3. ## 3. 分阶段正文
   按阶段分小节（每个阶段一个 ###）。每阶段固定四段式：
   - **做什么**：一段话
   - **关键锚点**：bullet 列表，格式 `符号 @ 路径:行号`
   - **为什么这么设计**：结合代码里的注释/提交说明/设计取舍，不要空泛
   - **常见误解**：写一条这条流程里最容易被人搞反的点

4. ## 4. 锚点表
   铁律格式，供脚本机械校验，**至少 {MIN_ANCHORS} 条**：

   | # | 符号 | 位置 | 说明 |
   |---|------|------|------|
   | 1 | `SchedulerBinding.handleBeginFrame` | `packages/flutter/lib/src/scheduler/binding.dart:1229` | vsync 回调入口 |

   规则：
   - 行号必须是你亲自 `grep -n` 出来的真实行号
   - 符号名必须出现在该行（或相邻一行）
   - 路径一律相对源码根，不带 ./ 前缀，不加 L 前缀
   - {ANCHOR_MIX}

5. ## 5. Dart ↔ C++ 边界
   {BOUNDARY_REQ}

6. ## 6. 与其他流程的衔接
   只允许用契约里冻结的 anchor_id（见下），逐个说明 from / to，并给 to 的实测行号：
   {HANDOFFS}

7. ## 7. open_questions
   查不到的、本树里没有的、需要跨仓库验证的，全部列在这里。禁止用「应该是」「通常」把不确定写成陈述。

## 工作方法（照做，别省）
1. 先 `grep -n` 定位，再按 offset 读文件片段。**不要整文件读**大文件：
   widgets/framework.dart(7502 行)、rendering/object.dart(6893 行)、semantics/semantics.dart(7503 行)、
   shell/common/shell.cc(2644 行)、ui/platform_dispatcher.dart(3371 行)。
2. 每写一个锚点前，跑一次 `grep -n "<符号>" <文件>` 确认行号。
3. 写完后必须自检：
   cd /home/edwin/SourceCode/source_learn/flutter/docs && python3 verify_anchors.py {DOC_FILE} --verbose
   要求 **失败 0 条**。失败就改到 0，不要留着交差。
4. 版本相关结论用 `git -C /home/edwin/SourceCode/flutter log -S` 或 `git blame -L` 佐证，
   并在正文注明「历史上曾是」。不要引用网上博客。

## 回报格式（≤200 字，直接给总控）
文档路径 / 锚点条数 / 通过率 / unverifiable 条数 / open_questions 条数 / 与契约不符之处
```

---

## §1 FLOW-01 工具链命令生命周期

```text
{§0 通用前缀，替换：AGENT_NAME=flow-tool, FLOW_ID=FLOW-01,
 DOC_FILE=01-tool-lifecycle.md, MIN_ANCHORS=30}

## 你的具体任务
把 `flutter run` 这一条命令从敲下回车到交给设备/构建系统的完整生命周期讲清楚。

必查路径与要点：
1. bin/flutter（64 行 shell 脚本）→ bin/internal/shared.sh：
   注意它做缓存目录定位、git 版本解析、`flutter_tools.snapshot` 的失效判断。
   讲清「为什么第一次运行很慢」的代码依据。
2. packages/flutter_tools/bin/flutter_tools.dart → packages/flutter_tools/lib/runner.dart:48 `run`：
   这里是工具真正的 bootstrap，包含 VM 参数、`--enable-asserts`、异常包装、退出码。
3. packages/flutter_tools/lib/executable.dart:67 `main`：
   注意它对 `--suppress-analytics`、verbose 日志、`runner.run` 的调用顺序。
4. packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397 `run` 与 :568 `runCommand`：
   参数解析（args 包）、全局选项、`FlutterCommand.verifyThenRunCommand` 的校验链、
   命令查找（`findCommandName`）、未知命令的 fallback。
5. packages/flutter_tools/lib/src/runner/flutter_command.dart：
   讲清 `runCommand` 模板方法：`validateCommand` → `verifyThenRunCommand` → `runCommand`，
   以及 `FlutterCommandResult` 的退出码语义、`shouldUpdateCache`/`pub get` 的触发。
6. 命令分发：抽 run / build / test / create 四条，说明它们分别落到哪个 runCommand，
   以及 `--machine`/`--verbose`/`--device-id` 这类全局参数在哪里被消费。
7. 异常与退出：`ToolExit`、`exitCode`、`--verbose` 下日志写到哪。

必须回答的问题：
- 从 bash 到 Dart `main`，一共经过几个进程？哪个进程负责 Dart 快照的版本校验？
- `verifyThenRunCommand` 和 `runCommand` 的职责边界在哪？为什么要有两层？
- 全局参数与命令参数是在哪一步合并的？冲突怎么处理？

handoff：H-CMD-TO-BUILD（→FLOW-02，to = `AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401`）、
H-CMD-TO-HOTRELOAD（→FLOW-03，to = `HotRunner @ packages/flutter_tools/lib/src/run_hot.dart:66`）、
H-TOOL-TO-ENGINE（→FLOW-04，to = `FlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`）
```

---

## §2 FLOW-02 项目创建与构建产物流水线

```text
{§0 通用前缀，替换：AGENT_NAME=flow-build, FLOW_ID=FLOW-02,
 DOC_FILE=02-build-pipeline.md, MIN_ANCHORS=35}

## 你的具体任务
讲清「一个 Flutter 工程从 create 到可安装产物」的完整流水线，重点是 `build_system` 这层抽象。

必查路径与要点：
1. packages/flutter_tools/lib/src/commands/create.dart:321 `runCommand` + lib/src/template.dart：
   模板来源（templates/app、templates/app_shared）、`create_base.dart` 的 `CreateBase` mixin、
   平台目录（android/ios/web/linux/macos/windows）如何按 `--platforms` 生成、
   `.metadata`/`pubspec.yaml`/`analysis_options.yaml` 的写入点。
   讲清「create 为什么不需要引擎」。
2. packages/flutter_tools/lib/src/build_system/：
   `build_system.dart` 的 `Target`/`BuildSystem`/`Environment`/`Source` 抽象，
   `targets/` 下的 common.dart(137 `KernelSnapshot`)、assets.dart、android.dart、ios.dart、web.dart；
   ninja 生成与 `--filesystem-root`/depfile 增量判据。
3. packages/flutter_tools/lib/src/commands/assemble.dart:401 `runCommand`：
   assemble 是 build_system 的 CLI 门面，讲清它如何把 `--define` 转成 Environment。
4. 编译：`lib/src/compile.dart`（frontend_server 协议）→ `lib/src/build_system/targets/common.dart:137`：
   kernel_snapshot 产 `app.dill`，AOT 产 `app.so`（`--aot`），两者的产物路径差异。
5. 资源：`lib/src/asset.dart`、`lib/src/bundle.dart`：AssetManifest、字体、shader 的打包时机。
6. 平台产物：Android 走 `lib/src/android/gradle.dart`（Gradle AAR/APK 调用），
   iOS 走 `lib/src/ios/xcode.dart`/`macos`；讲清 Flutter 与宿主构建系统的边界在哪。
7. 产物落点：`build/` 下目录结构（app/、flutter_assets/、intermediates/），
   以及 `--build-number`/`--dart-define` 如何进产物。

必须回答的问题：
- `Target` 依赖图是怎么被解析成 ninja 的？谁是拓扑排序的执行者？
- 增量构建靠什么判据（时间戳 / depfile / 内容哈希）？哪一步最容易失效？
- 同一份 Dart 代码，debug/profile/release 三套产物的差异点分别在哪几行代码上？

handoff：H-CMD-TO-BUILD（←FLOW-01）、H-BUILD-TO-HOTRELOAD（→FLOW-03）、
H-TOOL-TO-ENGINE（→FLOW-04，说明产出的 flutter_assets 被谁消费）
```

---

## §3 FLOW-03 编译、热重载与 Attach

```text
{§0 通用前缀，替换：AGENT_NAME=flow-hotreload, FLOW_ID=FLOW-03,
 DOC_FILE=03-compile-hotreload.md, MIN_ANCHORS=32}

## 你的具体任务
讲清「改一行 Dart 代码 → 新代码进设备 → 状态保住 → 界面刷新」的完整链路，以及 attach 的差异。

必查路径与要点：
1. packages/flutter_tools/lib/src/commands/run.dart:769 `runCommand`：
   `RunCommand` 如何选择 `HotRunner`/`ColdRunner`（debug vs release/profile）。
2. packages/flutter_tools/lib/src/run_hot.dart:66 `HotRunner`：
   会话建立、`attach`、`_reloadSources`(:958) 的整体流程、`reloadSources` service extension 注册、
   `_evictDirtyAssets`、`--hot`/`--no-hot`、`--fast-start` 的影响。
3. VM 连接：lib/src/vmservice.dart:342 `connectToVmService`、
   lib/src/resident_runner.dart（`ResidentRunner` 基类、`FlutterDevice`）、
   `lib/src/devfs.dart`：DevFS 的增量同步算法（`update` 的 diff、`_scanBundle`、删除/新增文件的处理）。
4. 增量编译：`lib/src/compile.dart` 里 `ResidentCompiler` 的 `recompile` 协议、
   `_CompilerRequest` 的 incremental 标志、`--incremental` 的产物（`app.dill.incremental.dill`）。
5. 引擎侧：`engine/src/flutter/runtime/dart_isolate.cc` 中 `ReloadSources` 相关函数、
   `engine/src/flutter/lib/ui/` 里 `reassemble` 的暴露点（`Window`/`PlatformDispatcher`）。
6. 框架侧：`packages/flutter/lib/src/foundation/binding.dart` 的 `reassembleApplication`
   与 `packages/flutter/lib/src/widgets/binding.dart` 的 `performReassemble`，
   讲清 `State.reassemble`、`Element.reassemble` 的传播路径，以及为什么 build/layout 会被强制重跑。
7. attach：`lib/src/commands/attach.dart` 与 `run.dart` 的差异（不重启进程、只接管 VM service）。

必须回答的问题：
- 热重载期间「状态保住」的边界在哪？哪些东西会被重建（Element 树、RenderObject、Layer）？
- DevFS 凭什么判断一个文件"没变"？
- 为什么热重载不支持新增/删除 `main` 入口或改 `pubspec`？代码依据在哪？

handoff：H-CMD-TO-HOTRELOAD（←FLOW-01）、H-BUILD-TO-HOTRELOAD（←FLOW-02）、
与 FLOW-05 衔接（重载后的首帧回到 `RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`，
此条不在冻结表内，写在正文「衔接」里但**不要自创 anchor_id**）
```

---

## §4 FLOW-04 引擎启动、隔离区与初始化

```text
{§0 通用前缀，替换：AGENT_NAME=flow-engine-init, FLOW_ID=FLOW-04,
 DOC_FILE=04-engine-init.md, MIN_ANCHORS=40}

## 你的具体任务
讲清「宿主进程起来 → Flutter 引擎起来 → Dart VM 起来 → runApp 被调用」的全过程，重点是线程模型。

必查路径与要点：
1. Android 侧：engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205（构造）、
   FlutterJNI.java:194 `nativeInit`、`library_loader.cc:20` `FlutterMain::Register`、
   `shell/platform/android/flutter_main.cc`（`FlutterMain::Init`、`JNI_OnLoad`）。
2. Shell 创建：`shell/common/shell.cc:221` `Shell::Create`、`:252` `CreateShellOnPlatformThread`、
   `shell/common/shell.h` 的 `Shell::Delegate`；讲清 Platform/UI/Raster/IO 四个 task runner
   分别跑在哪个线程（Android 上是 `android_task_runner`）。
3. 引擎运行：`shell/common/engine.cc:215` `Engine::Run(RunConfiguration)`、
   `shell/common/engine.h` 的 `Engine::Delegate`、`shell/common/runtime_delegate.h`。
4. Isolate：`runtime/dart_isolate.cc:912` `DartIsolate::RunFromLibrary`、
   `runtime/runtime_controller.cc`、`runtime/dart_vm.cc`；
   讲清 UI isolate 与 root isolate 的关系、`_runMain` 如何被调用、AOT 与 JIT 的入口差异。
5. dart:ui 初始化：`engine/src/flutter/lib/ui/window.dart`、`platform_dispatcher.dart`、
   `engine/src/flutter/lib/ui/dart_ui.cc`（native 绑定注册）。
6. 框架接管：`packages/flutter/lib/src/widgets/binding.dart:1946` `runApp`、
   `packages/flutter/lib/src/foundation/binding.dart` 的 `BindingBase`/`initInstances` 顺序，
   讲清 `WidgetsFlutterBinding.ensureInitialized` 与 `runApp` 的时序。
7. 线程模型专题：写一节专门讲「一个 Dart future 在哪个线程跑」「raster 线程怎么拿到 UI 线程的 layer tree」
   （`shell/common/pipeline.h`、`Animator` 到 `Rasterizer` 的交接）。
8. iOS/macOS 侧只用一小节对比（`shell/platform/darwin`），不要求逐行。

必须回答的问题：
- `Shell::Create` 和 `Engine::Run` 谁先谁后？中间必须准备好什么？
- Dart VM 是什么时候启动的？`Engine::Run` 之前还是之中？
- `runApp` 之前框架已经做了哪些 binding 初始化？

handoff：H-TOOL-TO-ENGINE（←FLOW-01）、H-ENGINE-TO-EMBEDDER（→FLOW-11）、
H-ENGINE-TO-FRAME（→FLOW-05）、H-ENGINE-TO-TEXT（→FLOW-09）
```

---

## §5 FLOW-05 一帧的完整生命周期

```text
{§0 通用前缀，替换：AGENT_NAME=flow-frame, FLOW_ID=FLOW-05,
 DOC_FILE=05-frame-lifecycle.md, MIN_ANCHORS=45}

## 你的具体任务
这是全项目**最核心**的一篇：把「一帧」从 vsync 到上屏拆成 8 个阶段，每阶段都要有框架侧和引擎侧锚点。

必查路径与要点：
1. 请求帧：`packages/flutter/lib/src/scheduler/binding.dart:949` `scheduleFrame` →
   `engine/src/flutter/lib/ui/window.dart:812` → `platform_dispatcher.dart` 的 `scheduleFrame` →
   `engine/src/flutter/shell/common/engine.cc:514` `Engine::ScheduleFrame` →
   `shell.cc:1208` `Shell::OnPlatformViewScheduleFrame` → `Animator::RequestFrame`。
2. vsync：`shell/common/animator.cc:81` `Animator::BeginFrame`（讲 `FrameTimingsRecorder`、
   `waiter_`（单数，`animator.h:121`））→ `shell.cc:1480` `Shell::OnAnimatorBeginFrame`。
3. 框架侧帧开始：`scheduler/binding.dart:1229` `handleBeginFrame`（`_handleBeginFrame`、
   transientCallbacks **按注册序遍历**（`LinkedHashMap` 语义，无 sort）、`_hasScheduledFrame` 状态机）。
4. build/layout/paint：`scheduler/binding.dart:1341` `handleDrawFrame` →
   `rendering/binding.dart:701` `RendererBinding.drawFrame` →
   `rendering/object.dart:1139/1241/1295` `flushLayout`/`flushCompositingBits`/`flushPaint`。
   注意 `drawFrame` 里 build → layout → paint 的先后与 `WidgetsBinding.drawFrame`(:1582) 的覆盖关系。
5. 提交：`engine/src/flutter/lib/ui/window.dart:379` `FlutterView.render` →
   `platform_dispatcher.dart` 的 `render` → `shell/common/engine.cc` 的 `Render` →
   `RuntimeController::Render`（`runtime_controller.cc:422`）→ `Engine::Render`（`engine.cc:522`）→ `Animator::Render`（`animator.cc:214`）。**注意：本树没有 `Shell::OnPlatformViewRender`。**
6. 光栅化：`shell/common/rasterizer.cc:275` `Rasterizer::Draw`、`:536` `DoDraw`、
   `flow/compositor_context.cc:157/183` `PaintLayerTreeSkia/Impeller`。
7. 上屏：`flow/surface.h:40` `Surface::AcquireFrame`、`flow/surface_frame.cc:63` `SurfaceFrame::Submit`、
   `shell/common/rasterizer.cc` 的 `DrawToSurfaces`(:644)。
8. 帧时间与统计：`flow/frame_timings.cc`、`FrameTimingsRecorder`、
   `--trace-skia`/`--profile` 下的 Timeline 事件名（`TRACE_EVENT0("flutter", ...)`）。

必须回答的问题：
- 哪些阶段在 UI 线程、哪些在 raster 线程？layer tree 是拷贝还是共享（`std::shared_ptr` 语义在哪一行）？
- `scheduleFrame` 被调用后，一帧最多可能被延迟多久？`waiter_`（`VsyncWaiter`）的作用是什么？
- 掉帧时，是哪一个阶段超时？框架有没有兜底（`FrameTimings` 的起止点在哪）？

handoff：H-ENGINE-TO-FRAME（←FLOW-04）、H-RENDER-TO-FRAME（←FLOW-06）、
H-FRAME-TO-INPUT（→FLOW-07）、H-FRAME-TO-WEB（→FLOW-10）、H-TEST-TO-FRAME（←FLOW-12）
```

---

## §6 FLOW-06 渲染管线：Widget → Layer → DisplayList → GPU

```text
{§0 通用前缀，替换：AGENT_NAME=flow-render, FLOW_ID=FLOW-06,
 DOC_FILE=06-render-pipeline.md, MIN_ANCHORS=42}

## 你的具体任务
讲清「RenderObject 怎么变成 Layer 树，Layer 怎么变成 DisplayList，DisplayList 怎么被 GPU 画出来」，
并说明 Skia 与 Impeller 两条路径的分派点。

必查路径与要点：
1. 布局契约：`packages/flutter/lib/src/rendering/object.dart:3004` `performLayout`、
   `rendering/box.dart` 的 `RenderBox.performLayout`、
   constraints/size 的不可变性（讲清「约束向下、尺寸向上」的代码位置）。
2. RenderView：`rendering/view.dart:134` `RenderView`、`:1582` `drawFrame`（`CompositeFrame`）、
   `rendering/binding.dart:701` 里 `RenderView` 的创建与 `child` 挂载。
3. Layer 树：`packages/flutter/lib/src/rendering/layer.dart`（`ContainerLayer`/`PictureLayer`/
   `TransformLayer`/`ClipRectLayer`/`OpacityLayer`）、`rendering/object.dart:251` `paintChild`、
   `RenderObject.paint` 广播 `needsCompositing` 的判断（`alwaysNeedsCompositing`）。
   重点：什么时候会新建 Layer（`isRepaintBoundary`）、`OffsetLayer` 与 `PictureLayer` 的关系。
4. Scene 构建：`engine/src/flutter/lib/ui/compositing.dart:1073` `SceneBuilder.build` →
   `engine/src/flutter/lib/ui/compositing/scene_builder.cc`（native）→ `layer_tree.cc`。
5. DisplayList：`engine/src/flutter/display_list/dl_builder.cc:161` `DisplayListBuilder::Build`、
   `display_list/dl_op_flags.h`、`display_list/display_list.h`；
   讲清「为什么要有 DisplayList 而不是直接录 SkCanvas」（retained rendering / raster cache 复用）。
6. 光栅化分派：`flow/compositor_context.cc:157` `PaintLayerTreeSkia` / `:183` `PaintLayerTreeImpeller`、
   `flow/layers/layer_tree.cc:96` `LayerTree::Paint`、
   `shell/platform/android/android_surface_*.cc` 里后端选择（GL/Vulkan）。
7. Impeller：`engine/src/flutter/impeller/` 的 `renderer/`（`EntityPass`、`RenderPass`）、
   `compiler/`（shader 编译）、`core/`（`Allocation`、`Context`）；
   讲清 Impeller 与 Skia 的接口差异（`DisplayList` 的 dispatcher 模式）。
8. 缓存：`flow/raster_cache.cc`、`flow/layers/layer_tree` 的 diff（`flow/diff_context.cc`）；
   讲清「为什么滚动列表能复用上一帧的图片」。

必须回答的问题：
- `RenderObject` 树与 `Layer` 树是一一对应的吗？不对应时靠什么机制隔离重绘？
- repaint boundary 的代价与收益分别落在哪几行代码？
- Impeller 路径下，哪一步替换了 Skia 的 `SkCanvas`？分派发生在什么粒度（每个 Layer 还是整棵树）？

handoff：H-WIDGET-TO-RENDER（←FLOW-08）、H-RENDER-TO-FRAME（→FLOW-05）、
H-RENDER-TO-TEXT（→FLOW-09）
```

---

## §7 FLOW-07 输入、手势与语义

```text
{§0 通用前缀，替换：AGENT_NAME=flow-input, FLOW_ID=FLOW-07,
 DOC_FILE=07-input-and-semantics.md, MIN_ANCHORS=32}

## 你的具体任务
讲清「一根手指按下 → 命中测试 → 手势竞技场 → 回调」以及「语义树如何生成并上报无障碍服务」。

必查路径与要点：
1. 入口：`engine/src/flutter/lib/ui/platform_dispatcher.dart:465` `onPointerDataPacket` →
   `engine/src/flutter/lib/ui/_callbacks.dart` 的 `_dispatchPointerDataPacket` →
   `packages/flutter/lib/src/gestures/binding.dart:392` `GestureBinding.handlePointerEvent`。
2. 命中测试：`gestures/binding.dart` 的 `hitTest`/`dispatchEvent`、
   `rendering/box.dart:2921` `RenderBox.hitTest`、
   `rendering/object.dart` 的 `RenderObject.hitTest`、`HitTestResult` 的 path 语义。
3. 手势竞技场：`gestures/arena.dart:117` `GestureArenaManager`、`:54` `resolve`、
   `gestures/recognizer.dart` 的 `addPointerToArena`/`sweep`；
   讲清 tap 与 drag 的竞争、`PointerDownEvent` 到 `onTap` 的判定顺序。
4. 具体识别器：`gestures/tap.dart`（`TapGestureRecognizer`）、`gestures/drag.dart`、
   `gestures/scale.dart`、`gestures/long_press.dart`；讲清 deadline 与 `Timer` 的作用。
5. 键鼠与焦点：`services/hardware_keyboard.dart`（`HardwareKeyboard`、`KeyboardKey`）、
   `widgets/focus_manager.dart`（`FocusManager`、焦点遍历）、`widgets/shortcuts.dart`。
6. 语义：`packages/flutter/lib/src/semantics/semantics.dart:5065` `SemanticsOwner`、
   `:5105` `sendSemanticsUpdate`、`rendering/object.dart` 的 `describeSemanticsConfiguration`、
   `semantics/binding.dart` 的 `SemanticsBinding`、引擎侧 `lib/ui/semantics.dart` 与
   `shell/platform/android/.../SemanticsChannel`。
7. 无障碍桥接：Android 的 `AccessibilityBridge`/`SemanticsNode` 转换点（`shell/platform/android/`）。

必须回答的问题：
- 一次点击最多会触发几个 recognizer？竞技场是怎么保证只有一个赢的？
- 语义树是每帧全量重建还是增量？代码依据在哪？
- 事件从引擎进到框架，中间是否跨线程？

handoff：H-FRAME-TO-INPUT（←FLOW-05）、H-PLATFORM-TO-INPUT（←FLOW-11）、
H-INPUT-TO-PLATFORM（→FLOW-11）
```

---

## §8 FLOW-08 Widget/Element 树与状态

```text
{§0 通用前缀，替换：AGENT_NAME=flow-widget, FLOW_ID=FLOW-08,
 DOC_FILE=08-widget-element-tree.md, MIN_ANCHORS=38}

## 你的具体任务
讲清「Widget 是不可变配置、Element 才是树节点、RenderObject 才是布局绘制者」这套三棵树的机制，
重点是 build 的调度与复用算法。

必查路径与要点：
1. 起点：`packages/flutter/lib/src/widgets/binding.dart:1946` `runApp`、
   `widgets/binding.dart` 的 `WidgetsFlutterBinding`/`scheduleAttachRootWidget`+`attachRootWidget`
   （`RenderObjectToWidgetAdapter`）。
2. 三棵树定义：`widgets/framework.dart` 里 `Widget`、`Element`（`ComponentElement`、
   `RenderObjectElement`、`StatefulElement`、`ProxyElement`）、`RenderObjectWidget` 的对照。
3. 构建调度：`widgets/framework.dart:3091` `BuildOwner.buildScope`、
   `Element.markNeedsBuild`、`_dirtyElements` 的深度排序（`_sort`）、`scheduleBuildFor`。
4. 更新算法：`widgets/framework.dart:4017` `Element.updateChild`（canUpdate → update / inflateWidget）、
   `Element.update`、`StatelessElement.update`/`StatefulElement.update`、
   `:4363` `Element.mount`、`Element.deactivate`/`activate`/`unmount`。
5. 依赖传播：`InheritedWidget` / `InheritedElement` 的 `dependOnInheritedWidgetOfExactType`、
   `_dependencies`、`notifyClients`、`notifyDependent`；
   讲清「为什么 InheritedWidget 变了只有依赖者重建」。
6. 状态：`State.setState` → `_element.markNeedsBuild`、`StatefulElement._firstBuild`、
   `didUpdateWidget` 的触发条件。
7. Key：`Key`/`GlobalKey`/`LocalKey` 的 `canUpdate` 语义、`GlobalKey` 的 `_retakeInactiveElement`、
   重父级（reparent）时的 Element 迁移。
8. 布局触发：`RenderObjectElement.update` 里 `markNeedsLayout` 的条件。
9. 常见反模式：`BuildContext` 跨 async gap 使用、在 build 里 `setState` 的后果——
   都要给出对应的代码位置（断言在哪一行）。

必须回答的问题：
- 一次 `setState` 到界面变化，最少经过几个阶段？哪一步是 O(dirty) 而不是 O(tree)？
- `Element` 复用靠什么匹配？key 相同但类型不同会怎样？
- `InheritedWidget` 的依赖是怎么被记录的？为什么不需要显式订阅？

handoff：H-WIDGET-TO-RENDER（→FLOW-06）
```

---

## §9 FLOW-09 文本排版与文字渲染

```text
{§0 通用前缀，替换：AGENT_NAME=flow-text, FLOW_ID=FLOW-09,
 DOC_FILE=09-text-layout.md, MIN_ANCHORS=30}

## 你的具体任务
讲清「一个 Text widget 变成一个字形序列并画到屏幕上」的完整链路，重点是 Flutter 与 Skia/Impeller 的边界。

必查路径与要点：
1. 框架侧：`packages/flutter/lib/src/widgets/text.dart`（`Text`、`RichText`、`DefaultTextStyle`）、
   `packages/flutter/lib/src/rendering/paragraph.dart`（`RenderParagraph`、`performLayout`、
   `_layoutTextWithConstraints`、`TextPainter` 使用）。
2. 绘制侧：`packages/flutter/lib/src/painting/text_painter.dart`（`layout`、`paint`、
   `computeLineMetrics`）、`painting/text_style.dart`、`painting/text_span.dart`。
3. dart:ui 边界：`engine/src/flutter/lib/ui/text.dart` 的 `ParagraphBuilder`/`Paragraph`/`TextStyle`/
   `FontWeight`/`TextHeightBehavior`，以及 native 绑定在 `lib/ui/text.dart` 的 `_ParagraphBuilder`
   与 `engine/src/flutter/lib/ui/painting/text_style.cc`。
4. 引擎 txt 层：`engine/src/flutter/txt/src/txt/paragraph_builder.cc`（`ParagraphBuilder::Build`）、
   `paragraph.cc`、`font_collection.cc`（`RegisterFonts`、fallback）、`font_asset_provider.cc`、
   `asset_font_manager.cc`、`font_features.cc`、`placeholder_run.cc`（inline widget 占位）。
5. 字体加载与回退：`txt/src/txt/font_collection.cc` 的 fallback 链、
   `engine/src/flutter/lib/ui/text.dart` 的 `FontFallbackManager`、
   `engine/src/flutter/shell/platform/android/.../FlutterFontRegistry`（Android 系统字体）。
6. 绘制后端：`engine/src/flutter/txt/src/skia/`（Skia 排版）与 Impeller 文本
   （`impeller/` 下的 `text`/`typographer` 相关目录，自行 grep 定位）；
   讲清「谁是 shaping 的执行者」（**本树无 Skia 源码，shape 内部标 unverifiable**）。
7. 特殊能力：emoji（COLR/CBDT）、`TextOverflow.ellipsis`、`strutStyle`、
   `TextHeightBehavior`、双向文本（bidi）的处理位置。

必须回答的问题：
- 文本尺寸是在哪一步算出来的？为什么 `Text` 的布局需要两次（测量 + 绘制）？
- Flutter 自己做 shaping 吗？如果不是，边界在哪一行代码？
- `Paragraph` 与 `TextPainter` 的生命周期谁管？缓存失效发生在什么时候？

handoff：H-ENGINE-TO-TEXT（←FLOW-04）、H-RENDER-TO-TEXT（←FLOW-06）
```

---

## §10 FLOW-10 Web 引擎

```text
{§0 通用前缀，替换：AGENT_NAME=flow-web, FLOW_ID=FLOW-10,
 DOC_FILE=10-web-engine.md, MIN_ANCHORS=30}

## 你的具体任务
讲清 Flutter Web 是**第二套引擎实现**：同一份 Dart 框架代码，在浏览器里怎么跑起来、怎么画出来。

必查路径与要点：
1. 目录全貌：`engine/src/flutter/lib/web_ui/lib/src/engine/`（59 个顶层条目），
   先给出分层地图：`app_bootstrap.dart`（入口）、`initialization.dart`、`configuration.dart`、
   `platform_dispatcher.dart`、`display.dart`、`frame_service.dart`、`compositing/`、`canvaskit/`、
   `skwasm/`、`layer/`、`pointer_binding/`、`platform_views/`、`navigation/`、`js_interop/`。
2. 启动：`app_bootstrap.dart` 的 bootstrap 流程 → `initialization.dart` 的 `initializeEngineServices`
   → 主入口注册（`web_ui/lib/` 下的 `dart:ui` 替代实现）。
3. 渲染后端选择：`configuration.dart` 的 `Renderer` 枚举（canvaskit / skwasm / html）、
   `display.dart` 的 `Display` 抽象、`canvas.dart`；
   讲清三种后端的差异与当前默认值（**以本树代码为准，不要照抄文档**）。
4. 帧循环：`frame_service.dart:21` `FrameService`（`scheduleFrame`、`onBeginFrame`、`onDrawFrame`、
   `_handleAnimationFrame`），与 native 的 `Animator::BeginFrame` 做对照。
5. `dart:ui` 的 web 实现：`engine/src/flutter/lib/web_ui/lib/` 下的 `ui.dart`/`window.dart`/
   `platform_dispatcher.dart`/`compositing.dart`/`text.dart`，
   讲清「为什么框架层不用改就能跑在 web 上」。
6. 事件与输入：`pointer_binding/`（`_PointerAdapter`）、`keyboard_binding.dart`、
   `mouse/`、`platform_views/`（HTML element 嵌入）。
7. 文本：`fonts.dart`、`font_fallbacks.dart`、`canvaskit/` 里的字体加载；
   讲清 web 上没有系统字体时怎么办。
8. 构建：`engine/src/flutter/lib/web_ui/` 的 BUILD.gn 目标、
   `skwasm/`（WASM 版 skia）、`bin/` 里的打包脚本；`flutter_web_plugins` 的角色。
9. 与 native 的差异表：写一张表，列「帧调度、光栅化、字体、平台通道、语义」五项在 native 与 web 的对应实现。

必须回答的问题：
- Web 上 `runApp` 之后，第一帧是谁驱动的？跟 native 的 vsync 有什么不同？
- CanvasKit 与 skwasm 的本质区别是什么（同一份 Skia，不同编译目标？）代码依据在哪？
- 哪些框架 API 在 web 上是降级的/不支持的？代码里怎么表达（`UnimplementedError`/assert）？

handoff：H-FRAME-TO-WEB（←FLOW-05）
```

---

## §11 FLOW-11 平台通道与宿主嵌入

```text
{§0 通用前缀，替换：AGENT_NAME=flow-platform, FLOW_ID=FLOW-11,
 DOC_FILE=11-platform-embedding.md, MIN_ANCHORS=32}

## 你的具体任务
讲清「Dart 侧 MethodChannel 的一次调用，怎么变成 Java/ObjC 的方法调用」，以及宿主如何持有并驱动引擎。

必查路径与要点：
1. Dart 侧：`packages/flutter/lib/src/services/platform_channel.dart:291` `MethodChannel`
   （`invokeMethod`、`_invokeMethod`、编解码）、`services/message_codec.dart`（StandardMethodCodec）、
   `services/binary_messenger.dart`、`services/platform_channel.dart` 的 `OptionalMethodChannel`。
2. 到引擎：`engine/src/flutter/lib/ui/platform_dispatcher.dart:678` `sendPlatformMessage` →
   `platform_dispatcher.dart` 的 `_sendPlatformMessage` → native
   `engine/src/flutter/lib/ui/platform_dispatcher.cc`。
3. 引擎侧分发：`engine/src/flutter/shell/common/platform_message_handler.h`、
   `shell/common/shell.cc` 的 `OnPlatformMessage`、`shell/common/engine.cc` 的注册点、
   `runtime/platform_message_response_dart_state` / `runtime/platform_message_handler_dart_state`。
4. Android：`shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java`（`dispatchPlatformMessage`）、
   `shell/platform/android/platform_view_android_jni_impl.cc`、
   `shell/platform/android/io/flutter/plugin/common/MethodChannel.java`、
   `shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java`（嵌入与 attach）。
5. iOS/macOS：`shell/platform/darwin/ios/framework/Source/FlutterPlatformPlugin.mm`、
   `FlutterMethodChannel.mm`、`FlutterViewController`；
   Linux/Windows/GLFW 只用一节带过（`shell/platform/linux`、`shell/platform/windows`）。
6. 平台视图：`shell/platform/android/.../PlatformView` 与 `widgets/platform_view.dart`、
   `rendering/platform_view.dart`，讲清 hybrid composition 与 virtual display 两条路径。
7. 宿主嵌入生命周期：`FlutterActivity`/`FlutterFragment`/`FlutterViewController` 的
   `onCreate`→`onResume`→`onDestroy` 与 `FlutterEngine` 的对应关系，
   以及 `FlutterEngineCache` 的复用。
8. 线程约束：通道调用必须在 platform thread 还是 UI thread？代码里的断言在哪一行。

必须回答的问题：
- 一次 `invokeMethod` 跨了几次线程切换？在哪一行发生？
- 通道名和参数是怎么编码的？大小有限制吗（代码依据）？
- 宿主销毁时，正在等待的 Dart future 会怎样？代码里有没有兜底？

handoff：H-ENGINE-TO-EMBEDDER（←FLOW-04）、H-PLATFORM-TO-INPUT（→FLOW-07）、
H-INPUT-TO-PLATFORM（←FLOW-07）
```

---

## §12 FLOW-12 测试体系与 CI 产物

```text
{§0 通用前缀，替换：AGENT_NAME=flow-test, FLOW_ID=FLOW-12,
 DOC_FILE=12-test-and-ci.md, MIN_ANCHORS=28}

## 你的具体任务
讲清「Flutter 自己的代码怎么被验证、产物怎么被发布」，这是理解仓库工程化的入口。

必查路径与要点：
1. 三层测试：
   - 单元/Widget：`packages/flutter_test/lib/src/binding.dart:1157` `TestWidgetsFlutterBinding`、
     `:2404` `AutomatedTestWidgetsFlutterBinding`（fake clock、`pump`、`pumpWidget`）、
     `packages/flutter_test/lib/src/widget_tester.dart`、`controller.dart`。
   - 集成：`packages/integration_test/lib/integration_test.dart`、
     `integration_test_driver.dart`、`dev/integration_tests/`。
   - 真机性能：`dev/devicelab/`（`lib/tasks/`、`bin/run.dart`、`manifest.yaml`）。
2. 测试如何驱动帧：`AutomatedTestWidgetsFlutterBinding.pump` 与
   `SchedulerBinding.handleBeginFrame/handleDrawFrame`（:1229/:1341）的关系，
   讲清「测试里时间是真的还是假的」。
3. 静态检查：`dev/bots/analyze.dart`、`analysis_options.yaml`、`dev/bots/` 下
   `check_code_samples.dart`、`check_tests_cross_imports.dart`、`format.dart`；
   讲清 presubmit 会拒掉什么。
4. CI 脚本：`dev/bots/test.dart`（`--shard`/`--type`）、`dev/bots/bot.sh`、
   `.ci.yaml`（根目录，若存在）的 shard 定义。
5. 引擎侧：`engine/src/flutter/tools/`（`engine_tool`、`api_check`、`clang_tidy`）、
   `engine/src/flutter/ci/`、`engine/src/flutter/testing/`（`TestGLSurface`、`RunConfiguration`）。
6. 产物与版本：`bin/internal/*.version`（`engine.version`/`canvaskit.version`/`dart_sdk` 等）、
   `bin/internal/update_engine_version.sh`、`bin/internal/last_engine_commit.sh`；
   讲清 monorepo 之后「引擎版本」这一概念变成了什么。
7. 发布：`release/`（若存在）、`docs/releases/` 的发布流程文档，
   以及 `packages/flutter_tools/lib/src/commands/` 里的 `channel`/`upgrade` 如何消费版本信息。

必须回答的问题：
- 一个 PR 合入前，机器上到底跑了哪些检查？按耗时从短到长排序。
- `flutter test` 与 `flutter drive` 与 `devicelab` 三者的边界在哪？各自能抓到什么 bug？
- 本树里「引擎版本」和「框架版本」是怎么关联的？monorepo 之后还有 engine.version 这个文件吗？

handoff：H-TEST-TO-FRAME（→FLOW-05）
```

---

## §13 批次与调用清单（总控用）

| 批次 | 并发 Agent | 提示词来源 | 前置核对 |
| --- | --- | --- | --- |
| B1 | flow-tool / flow-widget / flow-web / flow-test | §1 / §8 / §10 / §12 | 无 |
| B2 | flow-build / flow-engine-init / flow-render / flow-platform | §2 / §4 / §6 / §11 | B1 的 handoff `to` 行号 |
| B3 | flow-hotreload / flow-frame / flow-input / flow-text | §3 / §5 / §7 / §9 | B2 的 handoff `to` 行号 |
| B4 | （总控自己） | INDEX + _audit | 全部 |

调用模板：

```text
subagent(
  name="flow-frame",
  description="探索 Flutter 帧生命周期",
  prompt=<§0 通用前缀 + §5 任务块，全部展开>
)
```

> 注意：`subagent` 的 `description` 必须是 3-5 个词的中文短语；`name` 用小写连字符。
> 同一批次的多个 `subagent` 调用必须放在**同一条消息**里并发发起，否则退化为串行。
