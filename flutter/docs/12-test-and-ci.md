---
doc_id: FLOW-12
title: 测试体系与 CI 产物：三层测试、presubmit 与版本发布
owner: flow-test
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "flutter_test 的绑定层：TestWidgetsFlutterBinding / AutomatedTestWidgetsFlutterBinding / LiveTestWidgetsFlutterBinding 与 fake clock、pump 语义"
  - "测试如何驱动一帧：AutomatedTestWidgetsFlutterBinding.pump → SchedulerBinding.handleBeginFrame/handleDrawFrame 的直连路径"
  - "integration_test（LiveBinding + driver 回传）与 dev/devicelab（真机 task）的定位与调用链"
  - "dev/bots 静态检查（analyze.dart 的 26 条 Validation、format、cross-imports、code-samples）与 presubmit 拒绝规则"
  - "dev/bots/test.dart 的 shard/subshard 分发模型、.ci.yaml 的 target→shard 映射、tool 测试的按时长加权分片"
  - "引擎侧测试入口：shell/testing/tester_main.cc（flutter_tester）、testing/ 的 TestGLSurface/RunConfiguration、engine/src/flutter/.ci.yaml"
  - "版本与产物：bin/internal/*.version 实测清单、content_aware_hash.sh、update_engine_version.sh、last_engine_commit.sh、engine_stamp.json 消费链"
  - "发布通道：docs/releases/Release-versioning.md、docs/tool/Engine-artifacts.md、channel/upgrade 命令的版本消费"
scope_out:
  - "单个测试用例的具体写法（matcher/finder 用法、某个 widget 的测试技巧）"
  - "LUCI recipe 内部实现（recipes 仓库不在本树，只有 .ci.yaml 的 target 声明）"
  - "dev/benchmarks 各 benchmark 的指标含义与阈值判定"
  - "Impeller/Skia 光栅化细节（归 FLOW-06）与帧调度内部（归 FLOW-05）"
  - "Web 侧测试执行器（felt/skwasm）的实现细节"
entry_anchor: "TestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:1157"
exit_anchor: "_selectWeightedToolTests @ dev/bots/test.dart:247"
handoff:
  - peer: FLOW-05
    direction: out
    anchor_id: "H-TEST-TO-FRAME"
    from: "AutomatedTestWidgetsFlutterBinding.pump 直接调用 handleBeginFrame/handleDrawFrame，绕开 platformDispatcher 回调，是「无 vsync 也能跑帧」的注入点"
    to:   "SchedulerBinding.handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229"
unverifiable:
  - "任何真实构建/测试输出：本树无 bin/cache、无 out/，无法运行 flutter test、flutter_tester、analyze.dart（按任务约束也未尝试）"
  - "analyze.dart / test.dart 各 shard 的真实耗时：只能读到 .ci.yaml 的 timeout 上限，测不到墙钟时间"
  - "LUCI recipe（flutter/flutter_drone、devicelab/devicelab_drone）内部行为：recipes 不在本树，只能确认 .ci.yaml 传了 shard/subshard/task_name"
  - "stable/beta 发布分支上 bin/internal/engine.version 是否存在：本检出只有 master，无法验证其它分支的文件状态"
  - "engine_stamp.json 的真实内容（build_time_ms/git_revision/content_hash）：本树无 bin/cache，文件不存在"
  - "devicelab 真机测试的实际结果与性能指标（需要 lab 设备）"
  - "engine/src/flutter/testing/run_tests.sh 与 ci/analyze.sh 的实际执行结果（需要 out/host_debug_unopt 构建产物）"
  - "内容哈希 a1b929ed02c1e5b2b91b9f1806723be0278e0f93 是本地按 HEAD 计算的结果，是否与 CI 上传的产物目录对应无法在本树确认"
open_questions:
  - "bin/internal/engine.version 在 master 上不存在是设计使然（monorepo 后由 content_aware_hash.sh 现算）；但在 stable/beta 上它应是受版本控制的固定文件。release 分支的分叉点在哪一步写入该文件？本树无法看到分支，只能从 update_engine_version.sh 的三分支逻辑反推。"
  - "bin/internal/release-candidate-branch.version 在本树同样缺失，导致 bin/internal/last_engine_commit.sh 直接 exit 1（实测：'No file ... release-candidate-branch.version found'）。这是「部分树」的裁剪结果，还是 master 上本就没有该文件？若 master 上没有，last_engine_commit.sh 在 master 上是否已是死代码？"
  - "dev/tools/lib/check_engine_version.dart:27 在 engine.version 缺失时直接返回 true（源码注释与实现一致），因此 analyze.dart:331 的 'release-branch' 校验在 master 上是恒真空转。这是有意的降级，还是 monorepo 迁移遗留的盲区？"
  - "version.dart:254 注释声称 monorepo 合入后 master 上 engineRevision 与 frameworkRevision 相同；本树无 engine_stamp.json，无法验证二者在本检出中是否真的一致（cache.dart:541 会 fallback 读 bin/cache/engine.stamp，该文件同样不存在）。"
  - ".ci.yaml 中 176 个 presubmit 生效 target 里有 58 个 devicelab 形态的 target，但它们多是 analyzer_benchmark / android_view_scroll_perf 之类的轻量或命名沿用项；devicelab/README.md:241 明确说 lab 容量有限。到底哪些真机 task 真的在 presubmit 跑，需要看 recipe 而不是 .ci.yaml。"
  - "engine/src/flutter/tools/api_check 的入口在 run_tests.py:1219 被列出，但其判定逻辑（apicheck.dart）依赖构建产物；本树无法确认它在 presubmit 的哪个 target 上强制执行。"
  - "docs/contributing/testing/How-to-write-a-memory-test-for-Flutter.md 仍链接 dev/devicelab/manifest.yaml，而该文件已不存在（task 注册改为 .ci.yaml 的 task_name）。是文档滞后，还是 manifest 在某个分支仍存在？未验证。"
  - "dev/bots/tool_test_durations.json 由 update_tool_test_durations.dart 从 ResultDB 历史数据再生成，但没有自动化保证它不腐化；_loadToolTestDurations 在文件缺失/格式错时 foundError 并提示重跑脚本（dev/bots/test.dart:277 起），是一处需人工维护的耦合点。更新频率与责任人未知。"
---

## 1. 一句话总览

Flutter 用**一个分片调度器（`dev/bots/test.dart`）驱动三类执行器**——`flutter_tester` 里的 `flutter_test`（假时钟 + 软件光栅，占绝大多数）、`integration_test`（真机/真窗口的 LiveBinding + driver 回传）、`dev/devicelab` 的真机 task——再由 `dev/bots/analyze.dart` 的 26 条静态校验兜住「不跑代码也能发现的错」，最后由 `bin/internal/` 的版本文件把「这次提交对应哪份引擎产物」钉死；而 monorepo 之后那个「引擎版本」不再是某个引擎仓库的 git SHA，而是对 `DEPS` + `engine/` 目录现算的**内容哈希**——`bin/internal/engine.version` 这个文件在 master 上已经不存在了。

---

## 2. 时序图

### 2.1 一个 widget 测试从 `flutter test` 到断言失败

```mermaid
sequenceDiagram
    autonumber
    participant Dev as 开发者 / CI
    participant Tool as flutter_tools<br/>TestCommand
    participant Plat as FlutterPlatform<br/>（test 平台插件）
    participant Proc as flutter_tester 进程<br/>（C++ shell，软件光栅）
    participant FT as flutter_test<br/>AutomatedTestWidgetsFlutterBinding
    participant Sched as SchedulerBinding
    participant R as Renderer/WidgetsBinding
    participant Pkg as package:test<br/>Reporter

    Dev->>Tool: flutter test test/foo_test.dart
    Tool->>Tool: _shouldRunAsIntegrationTests() 判定（不在 integration_test/ 下 → Widget 测试）
    Tool->>Tool: 组装命令：--enable-software-rendering --skia-deterministic-rendering --use-test-fonts --non-interactive
    Tool->>Plat: 起 WebSocket 服务端 + 拉起子进程
    Plat->>Proc: Process.start(flutter_tester, entrypoint)
    Proc->>Proc: RunTester(): 建 platform/ui/raster/io 四个 TaskRunner
    Proc->>Proc: TesterPlatformView::CreateRenderingSurface → TesterGPUSurfaceSoftware（SkSurfaces::Raster）
    Proc->>FT: 加载 kernel，跑 main() → testWidgets(...)
    FT->>FT: ensureInitialized() → FLUTTER_TEST=true → AutomatedTestWidgetsFlutterBinding
    FT->>FT: runTest(): FakeAsync() + getClock(DateTime.utc(2015))
    FT->>FT: _runTestBody(): _resetTestTree + pump()（首帧）
    FT->>Sched: testBody 里 pumpWidget()/pump() → binding.pump(duration)
    FT->>FT: _currentFakeAsync.elapse(duration) ← 时间是假的，只是计数器
    FT->>Sched: handleBeginFrame(fakeClock.now) ← 直接调用，不走 platformDispatcher.onBeginFrame
    Sched->>Sched: _hasScheduledFrame=false；跑 transientCallbacks（Ticker/动画）
    FT->>Sched: handleDrawFrame()
    Sched->>R: persistentCallbacks → WidgetsBinding.drawFrame
    R->>R: buildScope → flushLayout → flushCompositingBits → flushPaint（EnginePhase 逐级短路）
    R->>R: compositeFrame()（把 layer tree 交给软件 surface）
    R-->>FT: 返回，_phase 之外不再推进
    FT->>FT: flushMicrotasks；pump 结束
    alt 断言失败
        FT->>FT: expect() 抛 TestFailure → _pendingExceptionDetails
        FT->>FT: postTest(): _verifyInvariants()（未 dispose 的 Element、pending Timer、微任务残留）
        FT-->>Pkg: 异常 + 堆栈上报，退出码非 0
    else 断言通过
        FT->>FT: postTest() 仍要过 _verifyInvariants 与「无 pending Timer」断言
        FT-->>Pkg: 成功
    end
    Proc-->>Dev: 进程退出码（ScriptCompletionTaskObserver 汇总 Dart 错误码）
```

关键点：**`pump` 不是「等一帧」，而是「把假时钟拨过去 + 手工调两个帧回调」**。真实设备上 `handleBeginFrame` 由引擎的 vsync 回调触发（[`packages/flutter/lib/src/scheduler/binding.dart:893`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L893) 把 `platformDispatcher.onBeginFrame` 绑到 `_handleBeginFrame`），测试里则由 [`binding.dart:2476`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2476) 直接调 —— 这是「测试里时间是真的还是假的」的准确答案：**时钟是假的，帧回调是真的**。

### 2.2 presubmit 的检查顺序（同一份代码在不同 target 上并行）

```mermaid
flowchart LR
    PR[PR 提交] --> CI{.ci.yaml<br/>475 个 target}
    CI -->|presubmit: false 的 298 个| POST[postsubmit / devicelab]
    CI -->|presubmit 生效的 176 个| P1[Linux analyze<br/>shard: analyze]
    CI -->|shard: framework_tests<br/>subshard: libraries/slow/misc/widgets/impeller| P2[14 个 framework target]
    CI -->|shard: tool_tests / tool_tests_commands<br/>tool_integration_tests ×34| P3[工具链测试]
    CI -->|shard: build_tests ×19<br/>web_canvaskit_tests ×8| P4[构建/Web]
    P1 --> A1[analyze.dart 的 26 条 Validation<br/>format → 空白/许可 → dart-analysis<br/>→ code-samples/cross-imports]
    P2 --> T1[test.dart → selectSubshard → runFrameworkTests]
    P3 --> T1
    P4 --> T1
    T1 --> R[test.dart 汇总 hasError<br/>退出码 1]
    A1 --> R
```

`dev/bots/README.md:12` 说明了这套机制："LUCI-based bots run the `test.dart` script for each PR and submission"；`dev/bots/test.dart` 自己则通过环境变量 `SHARD`/`SUBSHARD` 决定只跑自己那一片（[`dev/bots/utils.dart:71`](../../../flutter/dev/bots/utils.dart#L71) 的 `kShardKey`，[`dev/bots/utils.dart:646`](../../../flutter/dev/bots/utils.dart#L646) 的 `selectShard`）。

---

## 3. 分阶段正文

### 阶段 A：`flutter test` —— 不是「不启引擎」，而是「启一个软件光栅的无头引擎」

**做什么**
`flutter test` 把测试代码编成 kernel，然后拉起 `flutter_tester` 这个 C++ 可执行文件（[`packages/flutter_tools/lib/src/tester/flutter_tester.dart:49`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L49) 的 `FlutterTesterDevice`，二进制名在 [`packages/flutter_tools/lib/src/artifacts.dart:37`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L37) 注册为 `flutter_tester`）。子进程跑的是真实的 engine shell（[`engine/src/flutter/shell/testing/tester_main.cc:567`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L567) 的 `main` → `:285` 的 `RunTester`），只是渲染后端被换成 CPU 软件光栅。

**关键锚点**
- [`flutterTester @ packages/flutter_tools/lib/src/artifacts.dart:37`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L37)
- [`FlutterTesterDevice @ packages/flutter_tools/lib/src/tester/flutter_tester.dart:49`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L49)
- [`FlutterPlatform @ packages/flutter_tools/lib/src/test/flutter_platform.dart:305`](../../../flutter/packages/flutter_tools/lib/src/test/flutter_platform.dart#L305)
- [`RunTester @ engine/src/flutter/shell/testing/tester_main.cc:285`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L285)
- [`TesterGPUSurfaceSoftware @ engine/src/flutter/shell/testing/tester_main.cc:131`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L131)
- [`CreateRenderingSurface @ engine/src/flutter/shell/testing/tester_main.cc:162`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L162)
- [`AcquireBackingStore @ engine/src/flutter/shell/testing/tester_main.cc:174`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L174)（内部 `SkSurfaces::Raster`，见 `:184`）

命令行参数是这条链的「证据」：[`packages/flutter_tools/lib/src/test/flutter_tester_device.dart:112`](../../../flutter/packages/flutter_tools/lib/src/test/flutter_tester_device.dart#L112) 传 `--verify-entry-points`，`:115` 在非 Impeller 时传 `--enable-software-rendering` 和 `--skia-deterministic-rendering`，`:119` 传 `--use-test-fonts`。所以 widget 测试里**文字排版是真的引擎排版**，只是字体被替换成 FlutterTest/Ahem 以保证跨平台确定性。

**为什么这么设计**
纯 `dart test` 跑不了 `dart:ui`（`dart:ui` 是引擎的 `engine/src/flutter/lib/ui/`，不是 pub 包）。要让框架代码（依赖 `dart:ui` 的 `RenderObject`/`Canvas`/`PlatformDispatcher`）在 CI 的普通 Linux 容器里可测，只有两条路：给 `dart:ui` 打一层纯 Dart 假实现（维护成本极高且立刻与引擎脱节），或者跑一个真引擎但砍掉 GPU/窗口。Flutter 选了后者：**软件光栅 + 无窗口 + 假时钟**，代价是「单元测试也能测到真 engine 行为」，收益是 `tests` 与真机行为偏差小。

**常见误解**
- ❌「`flutter test` 不启动引擎」。它启动了一个完整的 `flutter_tester` 进程含 Dart VM；只是没有 GPU、没有真实 vsync、没有平台窗口。
- ❌「widget 测试是纯 Dart」。`dart:ui` 的 `Canvas`/`Picture`/`SemanticsUpdate` 全是引擎实现，`compositeFrame` 真的把 DisplayList 交给了 Skia（软件模式）。
- ✅ 真正「不启引擎」的是 `dart test` 跑的那批：`dev/bots/*.dart`、`dev/tools/*`（纯 Dart，import 里没有 `dart:ui`）。这两类不能混为一谈。

---

### 阶段 B：`flutter_test` 的绑定层与「假时钟」

**做什么**
`TestWidgetsFlutterBinding` 是一个把 `SchedulerBinding`/`RendererBinding`/`WidgetsBinding` 全部 mixin 进来的抽象基类；`AutomatedTestWidgetsFlutterBinding` 在其上叠 `FakeAsync`，让 `pump(duration)` 变成「时钟计数器 + 手动跑帧」。

**关键锚点**
- [`TestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157)（mixin 列表就在紧随的 1158-1166 行）
- [`AutomatedTestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:2404`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2404)
- [`FakeAsync @ packages/flutter_test/lib/src/binding.dart:2436`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2436)（`_currentFakeAsync`，注释写明 "set in runTest; cleared in postTest"）
- [`runTest @ packages/flutter_test/lib/src/binding.dart:2691`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2691)
- [`getClock @ packages/flutter_test/lib/src/binding.dart:2702`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2702)（`getClock(DateTime.utc(2015))` —— 测试纪元固定为 2015-01-01）
- [`pump @ packages/flutter_test/lib/src/binding.dart:2466`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2466)
- [`handleBeginFrame @ packages/flutter_test/lib/src/binding.dart:2476`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2476)
- [`handleDrawFrame @ packages/flutter_test/lib/src/binding.dart:2478`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2478)
- [`EnginePhase @ packages/flutter_test/lib/src/binding.dart:52`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L52)
- [`drawFrame @ packages/flutter_test/lib/src/binding.dart:2645`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2645)（注释自称 "Cloned from RendererBinding.drawFrame() but with early-exit semantics"）
- [`sendFramesToEngine @ packages/flutter_test/lib/src/binding.dart:2620`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2620)
- [`LiveTestWidgetsFlutterBinding @ packages/flutter_test/lib/src/binding.dart:2909`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2909)
- [`LiveTestWidgetsFlutterBindingFramePolicy @ packages/flutter_test/lib/src/binding.dart:2807`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2807)
- [`_verifyInvariants @ packages/flutter_test/lib/src/binding.dart:2747`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2747)
- [`pumpWidget @ packages/flutter_test/lib/src/widget_tester.dart:592`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L592)
- [`pumpAndSettle @ packages/flutter_test/lib/src/widget_tester.dart:695`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L695)
- [`WidgetController @ packages/flutter_test/lib/src/controller.dart:708`](../../../flutter/packages/flutter_test/lib/src/controller.dart#L708)

**`pump` 到底做了什么**（按 [`binding.dart:2466-2483`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2466-L2483) 的语句顺序）：
1. `_currentFakeAsync!.elapse(duration)` —— 若给了 duration，**只推进假时钟并触发到期 timer**，不 sleep；
2. `_phase = newPhase` —— 设定本次要跑到哪个 `EnginePhase`；
3. `if (hasScheduledFrame)` —— 只有「有帧被 schedule 过」才真跑帧。否则 `pump` 只是空转（这就是 `pumpAndSettle` 能在静止后停下来的原因）；
4. `flushMicrotasks()` → `handleBeginFrame(fakeNow)` → `flushMicrotasks()` → `handleDrawFrame()` → `flushMicrotasks()`。

`handleBeginFrame` 的时间戳来源是 `_clock!.now().microsecondsSinceEpoch`，即**假时钟**；而 `SchedulerBinding.handleBeginFrame` 唯一的入口契约是「phase 必须是 idle，进来就把 `_hasScheduledFrame` 置 false」（[`packages/flutter/lib/src/scheduler/binding.dart:1257`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1257)）。测试绕开了 `scheduleFrame` → platformDispatcher → vsync 的整条链路，直接注入时间戳。

**`EnginePhase` 的短路**：`drawFrame`（[`binding.dart:2645`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2645)）依次 `buildScope` → `flushLayout` → `flushCompositingBits` → `flushPaint` → `compositeFrame` → `flushSemantics`，每层前都有 `if (_phase != EnginePhase.xxx)`。所以 `pump(duration, EnginePhase.layout)` 可以在 paint 之前就停下——这是调试布局问题时只看 layout 的手段，也是「测试可以只跑到半帧」的机制。

**为什么这么设计**
真实 vsync 由硬件驱动（约 60/120Hz），一个动画测试若真等 300ms 就会让 1000 个测试多花几分钟，且结果不可复现（CI 机器负载不同）。FakeAsync 把「时间」变成可编程变量：`pumpAndSettle` 用 `binding.clock.fromNowBy(timeout)` 造出一个假截止时间（[`widget_tester.dart:716`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L716)），超时抛 `FlutterError('pumpAndSettle timed out')`——**这个超时判断也是假时钟上的**，因此永远不会因为机器慢而误报。

**常见误解**
- ❌「`pump(1s)` 会等 1 秒」。它把假时钟拨 1 秒，毫秒级返回。
- ❌「`await Future.delayed()` 在测试里能用」。在 `AutomatedTestWidgetsFlutterBinding` 里它只会挂住，必须用 `tester.pump(duration)` 或 `runAsync`。`postTest` 的 `_verifyInvariants`（[`binding.dart:2747`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2747)，检查 `periodicTimerCount`/`nonPeriodicTimerCount`，见 `:2753`）会在测试结束时把残留 Timer 打印出来并断言失败——这是「漏了一个 `pump`」最常见的报错来源。
- ❌「`LiveTestWidgetsFlutterBinding` 也是假时钟」。它在 [`binding.dart:2947`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2947) 返回 `const Clock()`，即**真实系统时钟**，帧也是真的从引擎来的；它只用于 `integration_test` / `flutter run` 场景。
- ⚠️ `pumpAndSettle` 在 `benchmark` frame policy 下会直接 `fail`（[`widget_tester.dart:706`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L706)），因为那种策略下 `hasScheduledFrame` 永远为 false，循环会立刻退出而误判「已稳定」。

---

### 阶段 C：`integration_test` —— 把测试装进真设备

**做什么**
`IntegrationTestWidgetsFlutterBinding` 继承 **Live** 绑定，测试跑在真设备（Android instrumentation / iOS XCTest / 桌面）上；结果通过 platform channel 回传给宿主，再由 host 侧 `integrationDriver()` 用 `FlutterDriver.connect()` 取回 JSON 并断言。

**关键锚点**
- [`IntegrationTestWidgetsFlutterBinding @ packages/integration_test/lib/integration_test.dart:46`](../../../flutter/packages/integration_test/lib/integration_test.dart#L46)
- [`integrationTestChannel @ packages/integration_test/lib/integration_test.dart:64`](../../../flutter/packages/integration_test/lib/integration_test.dart#L64)（`allTestsFinished` 就在这里发出，带 `results` map）
- [`writeResponseData @ packages/integration_test/lib/integration_test_driver.dart:27`](../../../flutter/packages/integration_test/lib/integration_test_driver.dart#L27)
- [`integrationDriver @ packages/integration_test/lib/integration_test_driver.dart:65`](../../../flutter/packages/integration_test/lib/integration_test_driver.dart#L65)（`FlutterDriver.connect()` → `requestData` → `Response.fromJson` → `exit(0/1)`）
- [`_kIntegrationTestDirectory @ packages/flutter_tools/lib/src/commands/test.dart:41`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L41)（值为 `'integration_test'`）
- [`_shouldRunAsIntegrationTests @ packages/flutter_tools/lib/src/commands/test.dart:1008`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L1008)
- [`integrationTestDevice @ packages/flutter_tools/lib/src/commands/test.dart:724`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L724)

注意 [`packages/flutter_tools/lib/src/commands/test.dart:513`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L513) 起：同一条 `flutter test` 命令会**根据路径自动切换语义**——测试文件都在 `integration_test/` 下才走 `DeviceBasedDevelopmentArtifacts` 与 `findTargetDevice()`（`:726`）；否则走 `flutter_tester`。这就是「`flutter test integration_test/` 与 `flutter drive` 都能跑集成测试」的原因，也是新手最容易混淆的一处。

**为什么这么设计**
widget 测试拿不到真 GPU、真输入法、真平台视图、真 vsync。`integration_test` 的定位是「跨进程/跨平台集成」：它需要一个真实 app 包、一个真实设备，因此**必须能跑在设备农场上**，也必须在没有 Dart VM service 的 instrumentation 环境下工作（所以结果既要能走 channel 回传，也要能走 driver 回传，两条路并存）。

**常见误解**
- ❌「`integration_test` 是新版的 `flutter_driver`，二者等价」。`flutter_driver` 是 host 侧驱动协议（`requestData`），`integration_test` 是 device 侧绑定；`integration_test` 可以用 driver 取数据，但也可以被 `flutter test` 直接跑。`dev/integration_tests/` 下 45 个目录同时存在两种用法。
- ❌「集成测试能测性能」。不能——它没有稳定帧率采样。性能归 `devicelab`。

---

### 阶段 D：`devicelab` —— 真机性能与「task」模型

**做什么**
每个 task 是一个 `bin/tasks/<name>.dart` 文件，`main()` 里调 `task(TaskFunction)` 注册；runner 通过 VM service 等外部请求再执行，结果打包成 `TaskResult` 上报（含 benchmark 分数）。

**关键锚点**
- [`TaskFunction @ dev/devicelab/lib/framework/framework.dart:34`](../../../flutter/dev/devicelab/lib/framework/framework.dart#L34)
- [`task @ dev/devicelab/lib/framework/framework.dart:76`](../../../flutter/dev/devicelab/lib/framework/framework.dart#L76)（注释说明：不立即运行，等 VM service 请求；一个 VM 只能注册一个 task）
- [`runTask @ dev/devicelab/lib/framework/runner.dart:169`](../../../flutter/dev/devicelab/lib/framework/runner.dart#L169)
- [`taskExecutable @ dev/devicelab/lib/framework/runner.dart:183`](../../../flutter/dev/devicelab/lib/framework/runner.dart#L183)（`'bin/tasks/$taskName.dart'` —— task 名即文件名）
- [`analyzerBenchmarkTask @ dev/devicelab/bin/tasks/analyzer_benchmark.dart:9`](../../../flutter/dev/devicelab/bin/tasks/analyzer_benchmark.dart#L9)
- [`main @ dev/devicelab/bin/test_runner.dart:18`](../../../flutter/dev/devicelab/bin/test_runner.dart#L18)（CommandRunner 只注册 `test` / `upload_metrics` 两个子命令）

**`.ci.yaml` 与 devicelab 的接口**：不是 `manifest.yaml`，而是 target 的 `task_name` 字段，例如 `.ci.yaml:2432` 的 `Linux_pixel_7pro android_semantics_integration_test` 配 `recipe: devicelab/devicelab_drone` + `task_name: android_semantics_integration_test`（`:2439`）。**本树没有 `dev/devicelab/manifest.yaml`**（`git ls-files` 与 `find` 均为空），虽然 `docs/contributing/testing/How-to-write-a-memory-test-for-Flutter.md` 里仍链到它——文档滞后于实现。

**为什么这么设计**
性能数据对机器噪声极敏感，不能和普通单测跑在同一台 VM 上（`.ci.yaml:354` 的 `Linux analyzer_benchmark` 注释明确写着"intentionally running it in the devicelab to ensure that it does not run on a VM"）。devicelab 因此是一个「物理设备池 + 抢占式调度」的系统：task 声明自己需要哪类设备（`tags`），有空闲设备就领走。

**常见误解**
- ❌「devicelab 是 presubmit 的一部分」。`dev/devicelab/README.md:241` 直说 "Flutter's DeviceLab has a limited capacity in presubmit. File a `team-infra` issue..."。`.ci.yaml` 里 298/475 个 target 标了 `presubmit: false`，其中就包括几乎全部 `*_perf__timeline_summary`。
- ❌「task 失败就是 bug」。README 说明了失败会自动重跑，重跑成功会标 flake 并仍然报成功——这是性能测试噪声大的妥协。

---

### 阶段 E：静态检查 —— `dev/bots/analyze.dart` 的 26 条校验

**做什么**
一个 `Validation` 列表，每条是一个 `name` + `description` + `callback`；支持 `--only=` / `--skip=` 过滤，汇总错误后统一 `reportErrorsAndExit`。全部 26 条按声明顺序执行（[`dev/bots/analyze.dart:193`](../../../flutter/dev/bots/analyze.dart#L193) 起）。

**关键锚点（节选，按声明顺序）**
- [`Validation @ dev/bots/analyze.dart:193`](../../../flutter/dev/bots/analyze.dart#L193)（`_getValidations`）
- [`verifyReleaseBranchState @ dev/bots/analyze.dart:331`](../../../flutter/dev/bots/analyze.dart#L331)（调 `bin/check_engine_version.dart`）
- [`verifyNoBinaries @ dev/bots/analyze.dart:1317`](../../../flutter/dev/bots/analyze.dart#L1317)
- [`verifyNoTrailingSpaces @ dev/bots/analyze.dart:831`](../../../flutter/dev/bots/analyze.dart#L831)
- [`verifySpacesAfterFlowControlStatements @ dev/bots/analyze.dart:866`](../../../flutter/dev/bots/analyze.dart#L866)
- [`verifyNoMissingLicense @ dev/bots/analyze.dart:474`](../../../flutter/dev/bots/analyze.dart#L474)
- [`verifyNoBadImportsInFlutter @ dev/bots/analyze.dart:618`](../../../flutter/dev/bots/analyze.dart#L618)
- [`_runFlutterAnalyze @ dev/bots/analyze.dart:1795`](../../../flutter/dev/bots/analyze.dart#L1795)
- [`checkEngineVersion @ dev/tools/lib/check_engine_version.dart:27`](../../../flutter/dev/tools/lib/check_engine_version.dart#L27)
- [`DartFormatChecker @ dev/tools/bin/format.dart:58`](../../../flutter/dev/tools/bin/format.dart#L58)
- [`checkCodeSamples @ dev/bots/check_code_samples.dart:141`](../../../flutter/dev/bots/check_code_samples.dart#L141)
- [`analyzeRunner @ dev/bots/suite_runners/run_analyze_tests.dart:10`](../../../flutter/dev/bots/suite_runners/run_analyze_tests.dart#L10)

**这 26 条按「拒掉什么」分类**（name 均取自源码字面量）：

| 分类 | 校验名 | 拒掉的具体东西 |
| --- | --- | --- |
| 版本/发布 | `release-branch`(:200) | `bin/internal/engine.version` 与 `last_engine_commit.sh` 输出不一致 |
| 结构一致性 | `target-platform`(:205)、`tool-end-to-end`(:210) | TargetPlatform 枚举在 tool/framework 不一致；tool 测试文件不以 `_test.dart` 结尾 |
| 文本卫生 | `no-trailing-spaces`(:221)、`spaces-after-flow`(:226) | 行尾空格/制表符/文件末尾空行；`.java/.kt/.swift/.c/.cc/.h` 里 `if(` 这种紧贴写法 |
| 许可/二进制 | `no-missing-license`(:232)、`no-binaries`(:215) | 缺 license 头的新文件；被 git 跟踪的非 UTF-8 二进制（用 sha256 白名单比对，`_legacyBinaries` 还带一个异或自校验常量） |
| 依赖/导入 | `no-bad-imports-flutter`(:237)、`package-allowlist`(:253)、`cross-imports`(:311)、`cross-imports-examples`(:319) | 框架内部跨层 import；新增未批准依赖；`packages/flutter/test` 里 material 交叉 import cupertino 以外的组合 |
| 代码模式 | `no-checked-mode`(:215) | 注释/文档里出现 "checked mode"（旧概念） |
| i18n | `internationalization`(:237)、`stock-app-localizations`(:242) | 生成的 localizations 与模板不同步 |
| Kotlin/模板 | `lint-kotlin`(:248)、`lint-kotlin-templates`(:248 附近的 `_kKotlinExtList`) | ktlint 失败；`.tmpl` 里 `{{projectName}}` 未替换 |
| 真正跑分析 | `dart-analysis`(:258)、`dart-analysis-watch`(:275)、`update-packages`(:255)、`format`(:266) | 分析器报错；pub 依赖解析变化；`dart format` 不合规（实际脚本是 `dev/tools/bin/format.dart`，默认只检查变更文件） |
| 文档样例 | `snippets`(:284)、`code-samples`(:293)、`mega-gallery`(:301)、`integration-templates`(:306) | `{@tool sample}` 引用不存在；`examples/api` 里有未被任何 API 文档链接的样例或缺测试（[`check_code_samples.dart:141`](../../../flutter/dev/bots/check_code_samples.dart#L141) 的 `checkCodeSamples` 同时查这四类） |

**为什么这么设计**
`analyze` 是一个「单 target、串行、失败即全红」的 shard（`.ci.yaml:338` 的 `Linux analyze`，`shard: analyze` 在 `:342`），所以它必须便宜且确定。因此大量规则被写成**纯文本/git 层面**的检查（行尾空格、二进制、license），只有 `dart-analysis` 和 `format` 真正启动 Dart 进程。反过来，需要语义的检查（比如「这个 example 有没有被链接」）就只能写正则+文件扫描，误报靠 `_knownUnlinkedExamples` 白名单压住。

**常见误解**
- ❌「`dart format` 由 `dev/bots/format.dart` 执行」。本树**没有**这个文件；[`analyze.dart:266`](../../../flutter/dev/bots/analyze.dart#L266) 的 `format` 校验实际执行 `dev/tools/bin/format.dart`（`DartFormatChecker` 在 `:58`），且默认只查变更文件，`--all-files` 才全量。
- ❌「analyze 挂了就是代码有错」。很多规则是「文件级」的：新增一个不带 license 头的文件、把一张 png 提进仓库、行尾多了个空格，都会让 `Linux analyze` 红。
- ⚠️ `release-branch` 这条在 master 上**恒真**：[`check_engine_version.dart:27`](../../../flutter/dev/tools/lib/check_engine_version.dart#L27) 的实现是「文件不存在 → 直接返回 true」（源码注释 "If the file described at [versionPath] does not exist, this check returns `true`."），而本树确实没有 `bin/internal/engine.version`。见 open_questions。

---

### 阶段 F：CI 脚本与 shard 模型

**做什么**
一个 31 项的 `Map<String, ShardRunner>` 把 shard 名映射到函数（[`dev/bots/test.dart:124`](../../../flutter/dev/bots/test.dart#L124)），由环境变量选中一片执行。`.ci.yaml` 的每个 target 只声明「我要哪片」，recipe 负责把 `SHARD`/`SUBSHARD` 注进去。

**关键锚点**
- [`kShardKey @ dev/bots/utils.dart:71`](../../../flutter/dev/bots/utils.dart#L71)（`'SHARD'`；`SUBSHARD` 在 `:72`）
- [`selectShard @ dev/bots/utils.dart:646`](../../../flutter/dev/bots/utils.dart#L646)
- [`selectSubshard @ dev/bots/utils.dart:648`](../../../flutter/dev/bots/utils.dart#L648)
- [`selectIndexOfTotalSubshard @ dev/bots/utils.dart:668`](../../../flutter/dev/bots/utils.dart#L668)（解析 `SUBSHARD=1_3` 这种「第 1 片 / 共 3 片」格式）
- [`runFlutterTest @ dev/bots/utils.dart:494`](../../../flutter/dev/bots/utils.dart#L494)（内部对 `REDUCED_TEST_SET=True` 追加 `-t reduced-test-set`）
- [`_selectWeightedToolTests @ dev/bots/test.dart:247`](../../../flutter/dev/bots/test.dart#L247)
- [`_loadToolTestDurations @ dev/bots/test.dart:277`](../../../flutter/dev/bots/test.dart#L277)
- [`frameworkTestsRunner @ dev/bots/suite_runners/run_framework_tests.dart:16`](../../../flutter/dev/bots/suite_runners/run_framework_tests.dart#L16)
- [`selectSubshard @ dev/bots/suite_runners/run_framework_tests.dart:347`](../../../flutter/dev/bots/suite_runners/run_framework_tests.dart#L347)（`widgets`/`libraries`/`slow`/`misc`/`impeller` 五个子片）
- `.ci.yaml:342` 的 `shard: analyze`；`.ci.yaml:818` 的 `Linux framework_tests_libraries`

**实测结构（`git ls-files` 后解析 `.ci.yaml`）**

| 指标 | 数值 |
| --- | --- |
| `.ci.yaml` 中的 target 总数 | 475 |
| `presubmit: false` 的 target | 298 |
| presubmit 生效（含 `bringup: true` 排除） | 176 |
| `dev/bots/test.dart` 中声明的 shard 数 | 31 |
| `framework_tests` 的 target 数（按平台 × subshard） | 14 |
| `tool_integration_tests` 的 target 数 | 34 |
| `build_tests` 的 target 数 | 19 |

**工具链测试的「按时长加权分片」**是一个容易被忽略的精巧设计：`_selectWeightedToolTests`（[`test.dart:247`](../../../flutter/dev/bots/test.dart#L247)）读 `dev/bots/tool_test_durations.json`（由 `dev/bots/update_tool_test_durations.dart` 从 ResultDB 历史数据再生成），把 `packages/flutter_tools/test/<shard>.shard` 下的文件按秒数装桶，使各 subshard 负载均衡。本树该文件的实测统计：linux 220 个文件、中位数 6s、最大 399s、总计 7938s；macos 中位 9s / 最大 649s；windows 中位 15s / 最大 642s。**测试文件数不是负载指标，秒数才是。**

**另一个配套机制**：`runFlutterTest`/`runDartTest` 默认 `shuffleTests: true`，随机顺序以暴露「测试间隐式依赖」；`--test-randomize-ordering-seed=` 用于复现（[`test.dart:103`](../../../flutter/dev/bots/test.dart#L103)）。

**为什么这么设计**
Flutter 一个 PR 要跑 ~176 个 target。若全部串行，任何一个 PR 都要小时级反馈。分片把「同一份检查」摊到多台机器上；`SUBSHARD=n_m` 这种「第 n 片共 m 片」的写法允许**不改代码就调整分片数**（`utils.dart` 注释明说 "The scheduler can change the number of total shards without needing an additional commit in this repository"）。

**常见误解**
- ❌「`dev/bots/test.dart` 支持 `--shard` / `--type` 参数」。**没有**。它只认 `--local-engine*`、`--test-randomize-ordering-seed=`、`--verbose`、`--abort-on-error`、`--dry-run`（[`test.dart:92-121`](../../../flutter/dev/bots/test.dart#L92-L121)），其余参数透传给 `flutter test`。分片完全靠环境变量 `SHARD`/`SUBSHARD`。
- ❌「`dev/bots/bot.sh` 是入口」。本树没有这个文件；CI 入口是 `.ci.yaml` 的 `recipe` + `dev/bots/test.dart`。
- ⚠️ 新增/重命名 shard 代价很高：`docs/infra/Ci-Best-Practices.md:140` 要求新 shard 先 `bringup: true`（不跑 presubmit、不关树），第二个 PR 再转正；删除 shard 会让所有 release candidate 分支静默失去覆盖。

---

### 阶段 G：引擎侧测试与 `flutter_tester` 的 C++ 骨架

**做什么**
引擎自己的单测是 gtest + 一个可复用的 `Shell` 测试夹具；`flutter_tester` 是同一套 shell 代码的一个「无窗口 + 软件光栅」embedder。

**关键锚点**
- [`main @ engine/src/flutter/shell/testing/tester_main.cc:567`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L567)（解析参数 → `RunTester`）
- [`RunTester @ engine/src/flutter/shell/testing/tester_main.cc:285`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L285)（建 `ThreadHost`：platform/io/ui/raster；`multithreaded=false` 时四个 runner 合并到当前线程）
- [`TesterContext @ engine/src/flutter/shell/testing/tester_context.h:15`](../../../flutter/engine/src/flutter/shell/testing/tester_context.h#L15)、[`CreateRenderingSurface @ engine/src/flutter/shell/testing/tester_context.h:21`](../../../flutter/engine/src/flutter/shell/testing/tester_context.h#L21)
- [`RunConfiguration @ engine/src/flutter/shell/common/run_configuration.h:29`](../../../flutter/engine/src/flutter/shell/common/run_configuration.h#L29)、[`InferFromSettings @ engine/src/flutter/shell/common/run_configuration.h:60`](../../../flutter/engine/src/flutter/shell/common/run_configuration.h#L60)（从 `Settings` 推 snapshot/entrypoint，JIT 找 assets 里的 kernel，AOT 找进程内符号）
- [`TestGLSurface @ engine/src/flutter/testing/test_gl_surface.h:61`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L61)、[`TestGLOnscreenOnlySurface @ engine/src/flutter/testing/test_gl_surface.h:18`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L18)、[`MakeResourceCurrent @ engine/src/flutter/testing/test_gl_surface.h:70`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L70)
- [`ShellTestPlatformViewGL @ engine/src/flutter/shell/common/shell_test_platform_view_gl.h:17`](../../../flutter/engine/src/flutter/shell/common/shell_test_platform_view_gl.h#L17)
- [`DartFixture @ engine/src/flutter/testing/dart_fixture.h:19`](../../../flutter/engine/src/flutter/testing/dart_fixture.h#L19)（在 C++ 单测里起一个真 Dart isolate 跑脚本）
- [`DisplayListsEQ_Verbose @ engine/src/flutter/testing/display_list_testing.h:16`](../../../flutter/engine/src/flutter/testing/display_list_testing.h#L16)（DisplayList 的逐 op 比较）
- [`tester @ engine/src/flutter/shell/testing/BUILD.gn:94`](../../../flutter/engine/src/flutter/shell/testing/BUILD.gn#L94)（`tester("flutter_tester")` target）
- [`--type=engine,dart,benchmarks @ engine/src/flutter/testing/run_tests.sh:11`](../../../flutter/engine/src/flutter/testing/run_tests.sh#L11)（`run_tests.sh` 只是薄壳，真正分三类的是 `run_tests.py`）

**为什么这么设计**
引擎测试必须在「有真 GL/Vulkan/Metal 上下文」和「完全无 GPU」两种环境下都能跑。`TestGLSurface` 用 EGL/离屏 surface 提供前者（`TestGLOnscreenOnlySurface` 提供 onscreen 变体），`TesterGPUSurfaceSoftware` 提供后者。同一份 `Shell` 代码通过 `PlatformView` 子类切换 surface 即可，所以引擎的渲染单测与 `flutter test` 共享绝大部分代码路径——这也是为什么 `flutter test` 能抓到真实的 DisplayList/Skia 层 bug。

**常见误解**
- ❌「`flutter_tester` 是模拟器」。它是原生可执行文件，只是没有窗口和 GPU。
- ❌「`RunConfiguration` 是测试专用」。它是 shell 的通用「怎么启动一个 isolate」描述，`flutter_tester`、`flutter run`、embedder 示例都走它（AOT/JIT 两种模式在 `InferFromSettings` 里分派）。

---

### 阶段 H：产物与版本 —— monorepo 之后「引擎版本」变成了什么

**这是本篇最重要的证据点。**

**实测：`bin/internal/` 下到底有什么**

| 文件 | 是否存在 | 内容（实测） |
| --- | --- | --- |
| `engine.version` | **不存在** | `ls` 报错；`git ls-files bin/internal/` 无此项 |
| `release-candidate-branch.version` | **不存在** | `git log -- <path>` 为空 |
| `canvaskit.version` | 存在 | `61aeJQ9laGfEFF_Vlc_u0MCkqB6xb2hAYHRBxKH-Uw4C` |
| `flutter_packages.version` | 存在 | `1c37984f588afbebd027b58fe7d45094b97779c8` |
| `fuchsia-linux.version` | 存在 | `zvsXvTuk-Z1Mgtn34lhXHPbQAAPOVrHYuEZZJqa6N9oC` |
| `gradle_wrapper.version` | 存在 | `flutter_infra_release/gradle-wrapper/fd5c1f2c.../gradle-wrapper.tgz` |
| `ios-deploy.version` | 存在 | `7a29ab0b6d611f2bf5de4b6f929a82a091866307` |
| `libimobiledevice.version` / `libimobiledeviceglue.version` / `libplist.version` / `libusbmuxd.version` / `libzip.version` | 均存在 | 各为一串 SHA-1 |
| `material_fonts.version` | 存在 | `flutter_infra_release/flutter/fonts/3012db47.../fonts.zip` |
| `openssl.version` | 存在 | `22dbb176deef7d9a80f5c94f57a4b518ea935f50` |
| `dart_sdk.version` | **不存在** | Dart SDK 不单独钉版本，随引擎产物走 |

共 12 个 `.version` 文件，**没有 `engine.version`，也没有 `dart_sdk.version`**。

**`engine.version` 怎么被取代的**（`bin/internal/update_engine_version.sh` 的三分支）

```
if   FLUTTER_PREBUILT_ENGINE_VERSION 已设  → 用它（CI/临时指定）
elif git ls-files bin/internal/engine.version 非空 → 用文件内容（发布版）
else                                        → bin/internal/content_aware_hash.sh 现算（开发/master）
```

- 分支 1：[`ENGINE_VERSION @ bin/internal/update_engine_version.sh:48`](../../../flutter/bin/internal/update_engine_version.sh#L48)
- 分支 2：[`ENGINE_VERSION @ bin/internal/update_engine_version.sh:56`](../../../flutter/bin/internal/update_engine_version.sh#L56)（注意判据是 **`git ls-files`**，即「受版本控制」才算数——一个未提交的本地文件不会生效）
- 分支 3：[`ENGINE_VERSION @ bin/internal/update_engine_version.sh:63`](../../../flutter/bin/internal/update_engine_version.sh#L63)

**内容哈希算什么**（`bin/internal/content_aware_hash.sh`）

[`TRACKEDFILES @ bin/internal/content_aware_hash.sh:26`](../../../flutter/bin/internal/content_aware_hash.sh#L26) = `(DEPS engine bin/internal/release-candidate-branch.version)`，然后对 `git ls-tree $BASEREF -- <这三个路径>` 的输出做 `git hash-object`。`BASEREF` 默认 HEAD；**只有「开发分支」才退到 origin/master 的 merge-base**，而 main/master/stable/beta/merge-queue 分支、release candidate 分支、shallow clone、无分支的 CI 一律用 HEAD（脚本 44-70 行的条件链）。

本树实测（只读，未改任何文件）：

```
$ git ls-tree HEAD -- DEPS engine bin/internal/release-candidate-branch.version | git hash-object --stdin
a1b929ed02c1e5b2b91b9f1806723be0278e0f93
$ bash bin/internal/content_aware_hash.sh
a1b929ed02c1e5b2b91b9f1806723be0278e0f93
```

注意 `release-candidate-branch.version` 不存在，所以 `ls-tree` 只返回 2 行——哈希仍然稳定，只是语义上少了一个「这是不是发布构建」的信号位。

**`last_engine_commit.sh` 在本树是坏的**：它以 `bin/internal/release-candidate-branch.version` 的最后一次提交作为 `REFERENCE_COMMIT`（[`bin/internal/last_engine_commit.sh:31`](../../../flutter/bin/internal/last_engine_commit.sh#L31)），该文件不存在时直接报错退出：

```
$ bash bin/internal/last_engine_commit.sh
Error: Could not determine a suitable engine commit.
Current branch: master
No file ./bin/internal/release-candidate-branch.version found
[exit 1]
```

这与脚本头注释「`last_engine_commit.sh > bin/internal/engine.version` 用于生成 engine.version」形成矛盾：**在 master 上这条生成路径已经不通了**，engine.version 由内容哈希取代。

**版本怎么被消费**

- 落盘：[`bin/internal/shared.sh:122`](../../../flutter/bin/internal/shared.sh#L122) 在每次 `flutter` 启动时调 `update_engine_version.sh`，写出 `bin/cache/engine.stamp`（+ 可选 `engine.realm`）。
- Dart SDK 下载：[`bin/internal/update_dart_sdk.sh:24`](../../../flutter/bin/internal/update_dart_sdk.sh#L24) 读 `bin/cache/engine.stamp`，`:134` 拼出 `.../flutter_infra_release/flutter/$ENGINE_VERSION/dart-sdk-*.zip`——**Dart SDK 是引擎产物的一部分，所以它没有独立 `.version`**。
- 工具侧：[`packages/flutter_tools/lib/src/cache.dart:541`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L541) 的 `engineRevision` 走 `getStampFor('engine')`；[`packages/flutter_tools/lib/src/version.dart:771`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L771) 优先读 `bin/cache/engine_stamp.json`（[`FlutterEngineStampFromFile @ packages/flutter_tools/lib/src/version.dart:1446`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1446)，含 `build_time_ms`/`git_revision`/`git_revision_date`/`content_hash`），读不到再退回 `engine.stamp`。
- 展示：[`packages/flutter_tools/lib/src/version.dart:305`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L305) 在 `engineContentHash != null` 时打印 `Engine • hash <content_hash> (revision <sha>)`——**`flutter --version` 的输出形态本身就是「内容哈希 + git 修订」双轨制**的证据。

**框架版本怎么来**：[`GitTagVersion @ packages/flutter_tools/lib/src/version.dart:1060`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1060)、[`parseVersion @ packages/flutter_tools/lib/src/version.dart:1207`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1207)（正则 `^(\d+)\.(\d+)\.(\d+)(-\d+\.\d+\.pre)?(?:[-\.](\d+)(?:-g([a-f0-9]+))?)?$`，见 `:1208`）、[`frameworkVersionFor @ packages/flutter_tools/lib/src/version.dart:1258`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1258)。本树 `git describe --tags` = `3.33.0-0.0.pre-8984-gb83ab5fcd42`，正是「最近 tag 3.33.0-0.0.pre + 落后 8984 个提交 + g<sha>」的形态。

**两者怎么关联**：[`engineRevision @ packages/flutter_tools/lib/src/version.dart:254`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L254) 的文档注释给出了官方说法——"When using a standard release build, or master channel, [engineRevision] will be identical to [frameworkRevision] since the monorepository merge (as of 2025); however when modifying the framework (or engine) locally, or using a flag such as `FLUTTER_PREBUILT_ENGINE_VERSION=...`, the engine SHA will be _different_"。

也就是说：
- **发布版**：`engine.version`（受版本控制的固定 SHA）→ 下载对应的预构建产物；
- **master/开发**：内容哈希 → 查找「同一份 DEPS+engine 内容」构建出的产物；内容没变就复用，变了才需要新构建；
- **monorepo 之前**：engine.version 是另一个仓库（flutter/engine）的提交号，两者天然不同源；
- **monorepo 之后**：engine 代码就在 `engine/` 子目录里，同一次提交既改框架也改引擎，所以「引擎版本」退化为「这份提交里引擎相关内容的指纹」。

**发布流程文档**：`docs/tool/Engine-artifacts.md:15` 描述发布版行为（"`bin/internal/engine.version` is set to the content hash SHA for a merged commit"），`:42-43` 给出三分支状态图（CheckEnvVar → CheckReleaseFile → UseContentAwareHash），`:67-71` 给出生成命令（`./bin/internal/content_aware_hash.sh > ./bin/internal/engine.version`，注意是**重定向生成**而非原地维护），`:73-74` 明确「打包发布流程会拒绝发布过期 engine.version」。`docs/releases/Release-versioning.md` 只讲 CalVer 版本号规则（X.Y.Z + `-M.N.pre`），完全没提 engine.version——说明版本号与产物定位是两套独立机制。

**channel/upgrade 的消费**：[`ChannelCommand @ packages/flutter_tools/lib/src/commands/channel.dart:17`](../../../flutter/packages/flutter_tools/lib/src/commands/channel.dart#L17) 只切分支 + 触发 precache；[`UpgradeCommand @ packages/flutter_tools/lib/src/commands/upgrade.dart:30`](../../../flutter/packages/flutter_tools/lib/src/commands/upgrade.dart#L30) 比较本地与 upstream 的 `frameworkVersion`/`frameworkRevisionShort`，并在第二次 half 里「Regenerate the version file based on the latest branch state」（`:276` 注释）。产物下载不在这些命令里，而在 `bin/internal/shared.sh` 的 `upgrade_flutter` 与 `update_dart_sdk.sh`。

**常见误解**
- ❌「monorepo 之后 engine.version 还在，只是内容变了」。**文件本身在 master 上没了。** 它只在发布分支上以受版本控制的形式出现（这一点本树无法验证，见 open_questions）。
- ❌「engineRevision 现在等于 frameworkRevision，所以两者没区别」。注释说的是「标准发布构建或 master 上相同」；一旦 `FLUTTER_PREBUILT_ENGINE_VERSION` 介入（CI 常这么干，见 `docs/tool/Engine-artifacts.md` 的 Flutter CI/CD Testing 表格），两者会分叉，而 `flutter --version` 会把 hash 和 revision 分别打出来。
- ❌「内容哈希是 git commit」。它是一个**对象哈希**（对 `ls-tree` 文本再 hash），不等于任何 commit SHA；`a1b929ed...` 这样的值在 git 里不是一个可达对象。

---

## 4. 锚点表

> 行号均为在本树 `grep -n` / `sed -n` 实测所得（source_rev = b83ab5fcd42）。

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `TestWidgetsFlutterBinding` | [`packages/flutter_test/lib/src/binding.dart:1157`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L1157) | 抽象基类，mixin 了 Scheduler/Renderer/Widgets/Gesture/Semantics/Painting/TestDefaultBinaryMessenger |
| 2 | `AutomatedTestWidgetsFlutterBinding` | [`packages/flutter_test/lib/src/binding.dart:2404`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2404) | `flutter test` 默认绑定，叠 FakeAsync |
| 3 | `pump` | [`packages/flutter_test/lib/src/binding.dart:2466`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2466) | 假时钟 + 手工 `handleBeginFrame`/`handleDrawFrame` |
| 4 | `handleBeginFrame` | [`packages/flutter_test/lib/src/binding.dart:2476`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2476) | 用 `_clock.now()` 造假时间戳（真实设备由 vsync 提供） |
| 5 | `handleDrawFrame` | [`packages/flutter_test/lib/src/binding.dart:2478`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2478) | 测试里紧接着 begin 调用，无 vsync 间隔 |
| 6 | `FakeAsync` | [`packages/flutter_test/lib/src/binding.dart:2436`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2436) | `_currentFakeAsync`，runTest 设置、postTest 清空 |
| 7 | `getClock` | [`packages/flutter_test/lib/src/binding.dart:2702`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2702) | 测试纪元固定 `DateTime.utc(2015)` |
| 8 | `runTest` | [`packages/flutter_test/lib/src/binding.dart:2691`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2691) | 整个测试体的 FakeAsync 作用域入口 |
| 9 | `EnginePhase` | [`packages/flutter_test/lib/src/binding.dart:52`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L52) | build/layout/compositingBits/paint/composite/…/sendSemanticsUpdate |
| 10 | `drawFrame` | [`packages/flutter_test/lib/src/binding.dart:2645`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2645) | 克隆 RendererBinding.drawFrame 并加 EnginePhase 短路 |
| 11 | `sendFramesToEngine` | [`packages/flutter_test/lib/src/binding.dart:2620`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2620) | 首帧是否已发；影响 compositeFrame 是否执行 |
| 12 | `LiveTestWidgetsFlutterBinding` | [`packages/flutter_test/lib/src/binding.dart:2909`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2909) | 真时钟 + 真帧，integration_test 的父类 |
| 13 | `LiveTestWidgetsFlutterBindingFramePolicy` | [`packages/flutter_test/lib/src/binding.dart:2807`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2807) | fadePointers/fullyLive/benchmark/benchmarkLive/onlyPumps |
| 14 | `_verifyInvariants` | [`packages/flutter_test/lib/src/binding.dart:2747`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2747) | 断言无残留 Timer，泄漏的 pump 会在这里爆 |
| 15 | `pumpWidget` | [`packages/flutter_test/lib/src/widget_tester.dart:592`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L592) | `attachRootWidget` + `scheduleFrame` + `pump` |
| 16 | `pumpAndSettle` | [`packages/flutter_test/lib/src/widget_tester.dart:695`](../../../flutter/packages/flutter_test/lib/src/widget_tester.dart#L695) | 循环 pump 直到 `hasScheduledFrame` 为假，超时用假时钟判 |
| 17 | `WidgetController` | [`packages/flutter_test/lib/src/controller.dart:708`](../../../flutter/packages/flutter_test/lib/src/controller.dart#L708) | finder/点击/拖拽等控制器的抽象层 |
| 18 | `scheduleFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:949`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L949) | 设 `_hasScheduledFrame=true`；测试里被绕过 |
| 19 | `handleBeginFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) | 帧开始：置 idle 断言、清 flag、跑 transientCallbacks |
| 20 | `handleDrawFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1341`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1341) | persistentCallbacks（含 drawFrame）→ postFrameCallbacks |
| 21 | `_hasScheduledFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1257`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1257) | 进 handleBeginFrame 就置 false，pumpAndSettle 依赖它 |
| 22 | `SchedulerPhase` | [`packages/flutter/lib/src/scheduler/binding.dart:162`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L162) | idle/transientCallbacks/midFrameMicrotasks/persistentCallbacks/postFrameCallbacks |
| 23 | `TestPlatformDispatcher` | [`packages/flutter_test/lib/src/window.dart:179`](../../../flutter/packages/flutter_test/lib/src/window.dart#L179) | 包住真 dispatcher，可覆写 metrics/locale/brightness |
| 24 | `flutterTester` | [`packages/flutter_tools/lib/src/artifacts.dart:37`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L37) | `flutter_tester` 作为可执行产物的注册点 |
| 25 | `FlutterTesterDevice` | [`packages/flutter_tools/lib/src/tester/flutter_tester.dart:49`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L49) | 「设备」抽象下的无头测试设备 |
| 26 | `FlutterPlatform` | [`packages/flutter_tools/lib/src/test/flutter_platform.dart:305`](../../../flutter/packages/flutter_tools/lib/src/test/flutter_platform.dart#L305) | test 包与子进程之间的平台插件 |
| 27 | `TestCommand` | [`packages/flutter_tools/lib/src/commands/test.dart:73`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L73) | 命令入口，决定 Widget/Integration 两种语义 |
| 28 | `_shouldRunAsIntegrationTests` | [`packages/flutter_tools/lib/src/commands/test.dart:1008`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L1008) | 按路径是否在 `integration_test/` 判定 |
| 29 | `integrationTestDevice` | [`packages/flutter_tools/lib/src/commands/test.dart:724`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L724) | 集成测试才 `findTargetDevice()` |
| 30 | `DriveCommand` | [`packages/flutter_tools/lib/src/commands/drive.dart:53`](../../../flutter/packages/flutter_tools/lib/src/commands/drive.dart#L53) | host 侧驱动 + `test_driver/` 约定 |
| 31 | `IntegrationTestWidgetsFlutterBinding` | [`packages/integration_test/lib/integration_test.dart:46`](../../../flutter/packages/integration_test/lib/integration_test.dart#L46) | 继承 LiveBinding，向原生上报结果 |
| 32 | `integrationTestChannel` | [`packages/integration_test/lib/integration_test.dart:64`](../../../flutter/packages/integration_test/lib/integration_test.dart#L64) | `allTestsFinished` 携带 results map |
| 33 | `integrationDriver` | [`packages/integration_test/lib/integration_test_driver.dart:65`](../../../flutter/packages/integration_test/lib/integration_test_driver.dart#L65) | `FlutterDriver.connect` → `requestData` → `exit(0/1)` |
| 34 | `writeResponseData` | [`packages/integration_test/lib/integration_test_driver.dart:27`](../../../flutter/packages/integration_test/lib/integration_test_driver.dart#L27) | 把 Response.data 落成 JSON |
| 35 | `TaskFunction` | [`dev/devicelab/lib/framework/framework.dart:34`](../../../flutter/dev/devicelab/lib/framework/framework.dart#L34) | devicelab task 的类型别名 |
| 36 | `task` | [`dev/devicelab/lib/framework/framework.dart:76`](../../../flutter/dev/devicelab/lib/framework/framework.dart#L76) | 注册 task，等 VM service 请求才跑；一 VM 一个 |
| 37 | `runTask` | [`dev/devicelab/lib/framework/runner.dart:169`](../../../flutter/dev/devicelab/lib/framework/runner.dart#L169) | runner 侧拉起 `bin/tasks/<name>.dart` |
| 38 | `analyzerBenchmarkTask` | [`dev/devicelab/bin/tasks/analyzer_benchmark.dart:9`](../../../flutter/dev/devicelab/bin/tasks/analyzer_benchmark.dart#L9) | 最小 task 样板：`await task(...)` |
| 39 | `Validation` | [`dev/bots/analyze.dart:193`](../../../flutter/dev/bots/analyze.dart#L193) | 校验项的类型与列表构造点 |
| 40 | `verifyReleaseBranchState` | [`dev/bots/analyze.dart:331`](../../../flutter/dev/bots/analyze.dart#L331) | 转发到 `check_engine_version.dart`（engine.version 缺失时恒真） |
| 41 | `verifyNoBinaries` | [`dev/bots/analyze.dart:1317`](../../../flutter/dev/bots/analyze.dart#L1317) | 非 UTF-8 文件 + sha256 白名单（含异或自校验常量） |
| 42 | `verifyNoTrailingSpaces` | [`dev/bots/analyze.dart:831`](../../../flutter/dev/bots/analyze.dart#L831) | 行尾空格/制表符/末尾空行，`minimumMatches: 4000` 防「扫了个空目录」 |
| 43 | `verifyNoMissingLicense` | [`dev/bots/analyze.dart:474`](../../../flutter/dev/bots/analyze.dart#L474) | 新文件必须有 license 头 |
| 44 | `verifyNoBadImportsInFlutter` | [`dev/bots/analyze.dart:618`](../../../flutter/dev/bots/analyze.dart#L618) | 框架内部禁止跨层 import |
| 45 | `verifySpacesAfterFlowControlStatements` | [`dev/bots/analyze.dart:866`](../../../flutter/dev/bots/analyze.dart#L866) | `.java/.kt/.swift/.c/.cc/.h` 里 `if(` 之类 |
| 46 | `_runFlutterAnalyze` | [`dev/bots/analyze.dart:1795`](../../../flutter/dev/bots/analyze.dart#L1795) | `flutter analyze --flutter-repo` 的实际调用 |
| 47 | `checkEngineVersion` | [`dev/tools/lib/check_engine_version.dart:27`](../../../flutter/dev/tools/lib/check_engine_version.dart#L27) | 文件缺失即返回 true；变更为空则跳过 |
| 48 | `DartFormatChecker` | [`dev/tools/bin/format.dart:58`](../../../flutter/dev/tools/bin/format.dart#L58) | `format` 校验的真身，默认只查变更文件 |
| 49 | `checkCodeSamples` | [`dev/bots/check_code_samples.dart:141`](../../../flutter/dev/bots/check_code_samples.dart#L141) | 示例必须被 API 文档链接且自带测试 |
| 50 | `analyzeRunner` | [`dev/bots/suite_runners/run_analyze_tests.dart:10`](../../../flutter/dev/bots/suite_runners/run_analyze_tests.dart#L10) | analyze shard 的执行体 |
| 51 | `kShardKey` | [`dev/bots/utils.dart:71`](../../../flutter/dev/bots/utils.dart#L71) | 分片靠环境变量 `SHARD`，没有 `--shard` 参数 |
| 52 | `selectShard` | [`dev/bots/utils.dart:646`](../../../flutter/dev/bots/utils.dart#L646) | 按 SHARD 从 31 项 map 里挑一个 runner |
| 53 | `selectIndexOfTotalSubshard` | [`dev/bots/utils.dart:668`](../../../flutter/dev/bots/utils.dart#L668) | 解析 `n_m` 格式，支持不改代码调整分片数 |
| 54 | `runFlutterTest` | [`dev/bots/utils.dart:494`](../../../flutter/dev/bots/utils.dart#L494) | 统一封装 + `REDUCED_TEST_SET` 标签机制 |
| 55 | `_selectWeightedToolTests` | [`dev/bots/test.dart:247`](../../../flutter/dev/bots/test.dart#L247) | 按历史秒数装桶，均衡 tool 测试 subshard |
| 56 | `_loadToolTestDurations` | [`dev/bots/test.dart:277`](../../../flutter/dev/bots/test.dart#L277) | 读 `dev/bots/tool_test_durations.json`（实测 linux 220 文件） |
| 57 | `frameworkTestsRunner` | [`dev/bots/suite_runners/run_framework_tests.dart:16`](../../../flutter/dev/bots/suite_runners/run_framework_tests.dart#L16) | 框架测试主 runner，含 track-widget-creation 双跑 |
| 58 | `selectSubshard` | [`dev/bots/suite_runners/run_framework_tests.dart:347`](../../../flutter/dev/bots/suite_runners/run_framework_tests.dart#L347) | widgets/libraries/slow/misc/impeller 五子片 |
| 59 | `engine.version` 判据 | [`bin/internal/update_engine_version.sh:56`](../../../flutter/bin/internal/update_engine_version.sh#L56) | 用 `git ls-files` 判断「受版本控制才生效」 |
| 60 | `TRACKEDFILES` | [`bin/internal/content_aware_hash.sh:26`](../../../flutter/bin/internal/content_aware_hash.sh#L26) | 内容哈希只覆盖 `DEPS engine release-candidate-branch.version` |
| 61 | `REFERENCE_COMMIT` | [`bin/internal/last_engine_commit.sh:31`](../../../flutter/bin/internal/last_engine_commit.sh#L31) | 依赖缺失的 `release-candidate-branch.version`，本树 exit 1 |
| 62 | `TestGLSurface` | [`engine/src/flutter/testing/test_gl_surface.h:61`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L61) | 引擎单测的离屏 GL surface |
| 63 | `MakeResourceCurrent` | [`engine/src/flutter/testing/test_gl_surface.h:70`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L70) | 切换上下文，真 GPU 单测的必需步骤 |
| 64 | `RunConfiguration` | [`engine/src/flutter/shell/common/run_configuration.h:29`](../../../flutter/engine/src/flutter/shell/common/run_configuration.h#L29) | shell 的「怎么起 isolate」描述 |
| 65 | `TesterContext` | [`engine/src/flutter/shell/testing/tester_context.h:15`](../../../flutter/engine/src/flutter/shell/testing/tester_context.h#L15) | 抽象出 GL/Vulkan/Metal 三种 tester 上下文 |
| 66 | `ShellTestPlatformViewGL` | [`engine/src/flutter/shell/common/shell_test_platform_view_gl.h:17`](../../../flutter/engine/src/flutter/shell/common/shell_test_platform_view_gl.h#L17) | 引擎 GL 单测的 PlatformView 变体 |
| 67 | `DartFixture` | [`engine/src/flutter/testing/dart_fixture.h:19`](../../../flutter/engine/src/flutter/testing/dart_fixture.h#L19) | 在 C++ 单测里跑真 Dart isolate |
| 68 | `DisplayListsEQ_Verbose` | [`engine/src/flutter/testing/display_list_testing.h:16`](../../../flutter/engine/src/flutter/testing/display_list_testing.h#L16) | DisplayList 逐 op 比较，渲染单测的断言基础 |
| 69 | `GitTagVersion` | [`packages/flutter_tools/lib/src/version.dart:1060`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1060) | 框架版本号的解析载体 |
| 70 | `frameworkVersionFor` | [`packages/flutter_tools/lib/src/version.dart:1258`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1258) | 由 tag + commit 数生成 `x.y.z-N.pre` |
| 71 | `engineRevision` | [`packages/flutter_tools/lib/src/version.dart:254`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L254) | 注释声明 monorepo 后与 frameworkRevision 相同 |
| 72 | `engineContentHash` | [`packages/flutter_tools/lib/src/version.dart:807`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L807) | 从 `engine_stamp.json` 读 content_hash |
| 73 | `FlutterEngineStampFromFile` | [`packages/flutter_tools/lib/src/version.dart:1446`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L1446) | `engine_stamp.json` 的四个字段 |
| 74 | `ChannelCommand` | [`packages/flutter_tools/lib/src/commands/channel.dart:17`](../../../flutter/packages/flutter_tools/lib/src/commands/channel.dart#L17) | 切分支 + precache，不直接管产物 URL |
| 75 | `UpgradeCommand` | [`packages/flutter_tools/lib/src/commands/upgrade.dart:30`](../../../flutter/packages/flutter_tools/lib/src/commands/upgrade.dart#L30) | 比较 frameworkVersion/revision 后重生成版本文件 |

**锚点统计：75 条。**

---

## 5. Dart ↔ C++ 边界

### 5.1 测试里哪里有 C++

| 层次 | C++ 参与点 | 位置 |
| --- | --- | --- |
| `flutter test` 进程 | 整个 `flutter_tester` 就是一个 C++ embedder：建 `ThreadHost`（platform/io/ui/raster 四线程）、创建 `Shell`、加载 kernel | [`RunTester @ engine/src/flutter/shell/testing/tester_main.cc:285`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L285) |
| 渲染后端 | 无 GPU 时走 `TesterGPUSurfaceSoftware`，backing store 是 `SkSurfaces::Raster` 生成的 CPU SkSurface | [`AcquireBackingStore @ engine/src/flutter/shell/testing/tester_main.cc:174`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L174) |
| `dart:ui` 本身 | `Canvas`/`Picture`/`Paragraph`/`PlatformDispatcher`/`SemanticsUpdate` 的实现在引擎里，dart 侧只是 `external` 声明 | [`PlatformDispatcher @ engine/src/flutter/lib/ui/platform_dispatcher.dart:131`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L131) |
| 引擎单测 | `TestGLSurface`/`TestGLContext` 提供真 EGL 上下文；`DartFixture` 起真 isolate；`DisplayListsEQ_Verbose` 做 DisplayList 比对 | `engine/src/flutter/testing/` 下各头文件 |
| 引擎 CI | `engine/src/flutter/.ci.yaml` 的 45 个 target（`linux_host_engine_test`、`linux_clang_tidy` 等），`testing/run_tests.sh` 分 `engine,dart,benchmarks` 三类 | [`run_tests.sh:11`](../../../flutter/engine/src/flutter/testing/run_tests.sh#L11) |

### 5.2 `flutter_test` 如何做到「不启引擎也能跑」

**先纠正前提**：它并没有「不启引擎」。准确的表述是**「启一个真引擎，但砍掉 GPU、窗口、真 vsync 和真时钟」**。之所以体感像「纯 Dart 单测」，是因为下面这些层被替换掉了：

| 被替换的部分 | 测试替身 | 位置 |
| --- | --- | --- |
| 帧的来源（vsync 回调） | 直接调 `handleBeginFrame`/`handleDrawFrame` | [`binding.dart:2476`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2476)/`:2478` |
| 时间 | `FakeAsync.getClock(DateTime.utc(2015))` | [`binding.dart:2702`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2702) |
| `PlatformDispatcher` 的 metrics/locale/brightness | `TestPlatformDispatcher` 包一层，测试值优先 | [`window.dart:179`](../../../flutter/packages/flutter_test/lib/src/window.dart#L179) |
| `FlutterView` | `TestFlutterView` | [`window.dart:1195`](../../../flutter/packages/flutter_test/lib/src/window.dart#L1195) |
| 平台通道 | `TestDefaultBinaryMessenger*`（binding 的 mixin） | `binding.dart:1166` |
| 网络 | `HttpOverrides` 恒返回 400（`_binding_io.dart` 里的 `_MockHttpOverrides`） | [`packages/flutter_test/lib/src/_binding_io.dart:26`](../../../flutter/packages/flutter_test/lib/src/_binding_io.dart#L26) |
| 资源 | `UNIT_TEST_ASSETS` 时 mock `flutter/assets` 通道 | [`packages/flutter_test/lib/src/_binding_io.dart:31`](../../../flutter/packages/flutter_test/lib/src/_binding_io.dart#L31) |
| 绘制结果 | `TestRecordingCanvas` 记录 op 序列供 matcher 断言，或 golden 比对 | [`packages/flutter_test/lib/src/recording_canvas.dart:65`](../../../flutter/packages/flutter_test/lib/src/recording_canvas.dart#L65) |
| 字体 | `--use-test-fonts` 用 FlutterTest/Ahem，排版仍是真引擎 | [`packages/flutter_tools/lib/src/test/flutter_tester_device.dart:119`](../../../flutter/packages/flutter_tools/lib/src/test/flutter_tester_device.dart#L119) |

**唯一真正「无引擎」的一层**是纯 Dart 包：`dev/bots/*`、`dev/tools/*`、`packages/flutter_tools/test/general.shard` 用 `dart test` 跑，import 里没有 `dart:ui`。[`dev/bots/test.dart:304`](../../../flutter/dev/bots/test.dart#L304) 的 `_runToolTests` 与 [`dev/bots/utils.dart:395`](../../../flutter/dev/bots/utils.dart#L395) 的 `runDartTest` 就是这条路径。

### 5.3 两侧锚点对照

| 关注点 | Dart 侧 | C++ 侧 |
| --- | --- | --- |
| 帧驱动 | [`handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229) | [`tester_main.cc:567`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L567) 的 `main` 起消息循环，vsync 由 platform task runner 派发 |
| 渲染 surface | `compositeFrame()`（[`binding.dart:2656`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2656) 附近） | [`CreateRenderingSurface @ engine/src/flutter/shell/testing/tester_main.cc:162`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L162) |
| 光栅输出 | `Canvas` 调用（引擎实现） | `SkSurfaces::Raster`（[`tester_main.cc:184`](../../../flutter/engine/src/flutter/shell/testing/tester_main.cc#L184)） |
| 起 isolate | `main()` 由 kernel 提供 | [`RunConfiguration @ engine/src/flutter/shell/common/run_configuration.h:29`](../../../flutter/engine/src/flutter/shell/common/run_configuration.h#L29) |
| GL 单测 | —（引擎测试不走 Dart） | [`TestGLSurface @ engine/src/flutter/testing/test_gl_surface.h:61`](../../../flutter/engine/src/flutter/testing/test_gl_surface.h#L61) |

---

## 6. 与其他流程的衔接

本篇只对外提供一个冻结锚点。

**H-TEST-TO-FRAME → FLOW-05**

- `anchor_id`: `H-TEST-TO-FRAME`
- `direction`: out
- `from`: `AutomatedTestWidgetsFlutterBinding.pump`（[`packages/flutter_test/lib/src/binding.dart:2466`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2466)）在 `hasScheduledFrame` 为真时，**跳过 `SchedulerBinding.scheduleFrame` 与 `platformDispatcher.onBeginFrame` 的整条 vsync 链路**，直接用假时钟的时间戳调用 `handleBeginFrame`（`:2476`），紧接着无条件调用 `handleDrawFrame`（`:2478`）。
- `to`: [`SchedulerBinding.handleBeginFrame @ packages/flutter/lib/src/scheduler/binding.dart:1229`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1229)（**实测行号确认：该行内容为 `void handleBeginFrame(Duration? rawTimeStamp) {`**）

**这个衔接点对 FLOW-05 的意义**（三条，均可在本树复核）：

1. `handleBeginFrame` 的入口断言 `assert(schedulerPhase == SchedulerPhase.idle)`（[`scheduler/binding.dart:1256`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1256)）与紧随的 `_hasScheduledFrame = false`（`:1257`）说明：它假定「一帧只能从 idle 开始」。测试直接调用它，等于**替引擎履行了「上一个 DrawFrame 已经结束」的契约**；若测试里出现 `pump` 嵌套（Reentrant），这条断言会先炸。
2. 真实路径是 `platformDispatcher.onBeginFrame = _handleBeginFrame`（[`scheduler/binding.dart:893`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L893)）→ `_handleBeginFrame`（`:1171`）→ `handleBeginFrame`；测试路径**跳过了 `_handleBeginFrame`**，所以 `_handleBeginFrame` 里与「取消帧/推迟帧」相关的逻辑（`:1183` 起的 `_handleDrawFrame` 配对检查）在 Automated 绑定下不参与。这正是为什么 `LiveTestWidgetsFlutterBinding` 必须重写 `handleBeginFrame`/`handleDrawFrame`（[`binding.dart:3011`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L3011)/`:3037`）来手工维护 begin/draw 配对——它在真帧路径上。
3. `rawTimeStamp` 为 `null` 表示「warm-up frame」（[`scheduler/binding.dart:1245`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1245) 的分支），[`binding.dart:2573`](../../../flutter/packages/flutter_test/lib/src/binding.dart#L2573) 的 `handleBeginFrame(null)` 就是主动制造 warm-up 帧；测试里 `pump` 传的是假时钟的非空 Duration，因此**不会**走 warm-up 分支——这是测试与真机首帧行为的一处已知差异。

除上述一条外，本篇不与其它流程交换锚点：三层测试的分工、presubmit 的静态规则、以及版本/产物链路都是自洽闭环，不需要 FLOW-05 之外的输入。

---

## 7. open_questions

1. **`bin/internal/engine.version` 在发布分支上的生命周期**。master 上它不存在（已实测）；[`update_engine_version.sh:56`](../../../flutter/bin/internal/update_engine_version.sh#L56) 的分支与 `docs/tool/Engine-artifacts.md:15` 都假定它在发布版里存在。那么「stable 分支从 candidate 分支切出来时，是哪一步把它写进去的」？本树只有 master，无法验证。
2. **`bin/internal/release-candidate-branch.version` 在 master 上是否本就该缺失**。实测 `last_engine_commit.sh` 因它缺失而 exit 1。若 master 上一直没有该文件，那这个脚本在 master 上已是死代码，只有 candidate 分支才可用；若它本应存在，则本树是「被裁剪过的部分树」。二者对结论影响不同，需确认。
3. **`analyze.dart` 的 `release-branch` 校验在 master 上是空转**。[`check_engine_version.dart:27`](../../../flutter/dev/tools/lib/check_engine_version.dart#L27) 在文件缺失时返回 `true`（与源码注释一致）。这是有意的「monorepo 降级」，还是迁移遗留的盲区？若是前者，presubmit 现在**没有任何一条规则**在检查「提交后的产物是否与源码匹配」。
4. **`engineRevision == frameworkRevision` 是否在本检出成立**。[`version.dart:254`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L254) 的注释是权威说法，但它依赖 `bin/cache/engine_stamp.json` 或 `bin/cache/engine.stamp`，两者本树均无，无法实测。
5. **presubmit 里到底有多少真机测试**。`.ci.yaml` 有 176 个 presubmit 生效 target，其中 58 个用 `devicelab/devicelab_drone` recipe，但 `dev/devicelab/README.md:241` 说 lab 容量有限、需申请。判定必须读 recipe（不在本树），`.ci.yaml` 的 `presubmit: false` 只是必要条件。
6. **`engine/src/flutter/tools/api_check` 的强制执行点**。[`testing/run_tests.py:1219`](../../../flutter/engine/src/flutter/testing/run_tests.py#L1219) 列出了它，但 `apicheck.dart` 依赖 `out/host_debug_unopt` 构建产物；它在 presubmit 的哪个 target 上跑、失败是否关树，本树无法确认。
7. **`docs/contributing/testing/How-to-write-a-memory-test-for-Flutter.md` 仍链接 `dev/devicelab/manifest.yaml`**，而该文件已不存在（task 注册改为 `.ci.yaml` 的 `task_name`）。这是文档滞后，还是 manifest 在某个分支仍存在？未验证。
8. **`tool_test_durations.json` 的更新频率**。它由 `dev/bots/update_tool_test_durations.dart` 从 ResultDB 历史数据再生成，但没有自动化保证它不腐化；`_loadToolTestDurations` 在文件缺失/格式错时会 `foundError` 并提示重跑脚本（[`dev/bots/test.dart:277`](../../../flutter/dev/bots/test.dart#L277) 起），说明这是一处需要人工维护的耦合点。
