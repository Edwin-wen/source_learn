---
doc_id: PROMPTS
title: Flutter OHOS 源码探索 · 10 个子 Agent 提示词
owner: lead
status: frozen
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
frozen_at: 2026-12-07
---

# 10 个子 Agent 提示词（02-agent-prompts.md）

> 每条提示词都是**自包含**的：子 Agent 不共享本会话上下文，必须把路径、规则、验收标准全部写进提示词。
> 使用方式：总控按批次把 §0 通用前缀 + 对应 §N 的任务块**拼成一次 `subagent` 调用**。
> 提示词里出现的所有行号均为规划期实测值，子 Agent 必须二次实测确认。

---

## §0 通用前缀（每条提示词前面必须加这一段）

```text
你是 Flutter OHOS 源码探索项目的子 Agent，代号 {AGENT_NAME}，负责 {FLOW_ID}。

## 环境事实（已由总控实测，不要重复验证）
- 源码根：/home/edwin/SourceCode/flutter_ohos（只读，禁止修改）
- 版本：分支 oh-3.35.7-release，HEAD = cf811c87cd6，`git describe --tags` = 3.35.7+ohos-1.0.7-13-gcf811c87cd6。
  **注意：仓库根目录没有 `version` 文件**（上游 flutter 有，本 checkout 无）。版本串只能从 git tag 取。
  与引擎版本相关的三个文件是：bin/internal/engine.version、engine.ohos.version、engine.ohos.har.version。
- 上游基线：Flutter 官方 3.35.7
- 这是一个「Flutter SDK + Flutter Engine + 鸿蒙宿主实现」的单仓，不是普通派生分支。
- 鸿蒙新增代码只有四处落点，你只在其中找证据：
  1) packages/flutter_tools/lib/src/ohos/           （12 文件 / 3661 行 Dart，工具链）
  2) engine/src/flutter/shell/platform/ohos/        （宿主层，C++ 20366 行 + ArkTS 31729 行，均不含测试）
  3) engine/src/flutter/lib/ui/painting/ohos_*      （dart:ui 侧的图像/色彩适配）
  4) packages/flutter_tools/templates/*/ohos.tmpl   （工程模板）
- 本树是**部分树**，以下一律不可得，必须写进 unverifiable，禁止臆测：
  - engine/src/flutter/skia 只有 BUILD.gn / flutter_defines.gni / modules，**没有 Skia 源码**
  - engine/src/flutter/third_party/dart **目录不存在**（Dart VM 内部不可读）
  - 无 bin/cache，无引擎 out/ 构建产物，无鸿蒙 SDK 接入
  - 鸿蒙系统头文件（如 <arkui/native_interface_accessibility.h>、<native_image/native_image.h>）不在本树
- **engine/ohos 是一个 337 字节的 bash 脚本，不是目录**（也不是代码目录）。
  内容是 `python3 ./src/flutter/attachment/scripts/ohos.py "$@"`（引擎构建启动器）。
  另有 engine/ohos.bat（Windows 版）。别再写「空目录」。
- **CI 目录实测布局（勿臆测）**：没有 `ci/ohos/` 子目录。实际是
  `ci/compile.sh`、`ci/prepare.sh`、`ci/test.sh`、`ci/ohos_ci_runner.sh`（根下 4 个）
  + `ci/scripts/`（顶层 37 个 .sh/.py（递归 66 个，含平台子目录））+ `ci/resources/`（cipd 清单与 gclient 文件）。
  `.ci_ohos.yaml` 有 55 处 `name:`（≈55 个 step）。
- **测试工程实测数量**：`dev/integration_tests/*/ohos` 14 个、`dev/benchmarks/*/ohos` 5 个、
  `examples/*/ohos` 7 个。
- **模板实测**：`templates/app/ohos.tmpl`、`templates/module/ohos`（注意无 `.tmpl` 后缀）、
  `templates/plugin/ohos.tmpl`、`templates/plugin_ffi/ohos.tmpl` 共 4 处。
- **第 1 批已确认的 5 条平台事实（可直接引用，不必重复验证）**：
  1. **`--enable-software-rendering` 在真机不生效**：`ohos_main.cpp:150` 的 if 块写入 `kSoftware` 后，
     `:156` 的独立 if/else 在 `:157/:159` **无条件覆盖**它。`kSoftware` 仅单测可达。
     → 真机后端只有 `kOpenGLES`（Skia/Ganesh）与 `kImpellerVulkan` 两种。
  2. **`FML_CHECK` 在 OHOS 不 abort**：`fml/logging.cc:284-290` 的 `KillProcess` 在 `FML_OS_OHOS` 下
     只 `HILOG_ERROR`，不调 `abort()`（`fml/logging.h:71` 声明为非 noreturn）。
     → 断言在本平台是**日志级**，排障要搜 hilog。
  3. **OHOS 默认合并 UI/Platform 线程**：`merged_platform_ui_thread` 默认 `kEnabled`（`settings.h:388`），
     `ui_thread` 为 nullptr，`ui_runner == platform_runner`；且无 profiler 线程。
  4. **NAPI 导出表实测 78 条目 / 77 唯一名**：`nativeSetFontWeightScale` 在
     `library_loader.cpp:160` 与 `:203` 重复注册。
  5. **`nativeInit` 的 ets 形参 6 个、实参 7 个、cpp 取 7 个**；第 7 个 `productModel` 决定 `IsEmulator()`；
     `param[0]`（context）C++ 侧**从未读取**。
- **两棵 build 树**：鸿蒙 GN 配置在 `engine/src/build/config/ohos/`（5 文件）与
  `engine/src/build/ohos/`（2 文件）；`is_ohos` 定义于 `engine/src/build/config/BUILDCONFIG.gn:281`。
  不要找 `engine/src/flutter/build/config/ohos`（不存在）。
- 体量参考（防止整文件读崩上下文）：
  napi/platform_view_ohos_napi.cpp 3605 行、platform_view_ohos.cpp 1373 行、
  ohos_shell_holder.cpp 877 行、ohos_xcomponent_adapter.cpp 947 行、ohos_touch_processor.cpp 972 行、
  plugin/editing/TextInputPlugin.ets 1637 行、view/FlutterView.ets 1483 行、
  embedding/engine/FlutterNapi.ets 1261 行、plugin/platform/PlatformViewsController.ets 1117 行。

## 你的产出（唯一允许写的文件）
/home/edwin/SourceCode/source_learn/flutter_ohos/docs/{DOC_FILE}

**只写这一个文件。** 禁止修改 plan/ 下任何文件，禁止修改别人的 docs，禁止改动源码仓库，
禁止 git checkout/commit/stash/clean，禁止尝试编译（没有 SDK，必然失败）。

## 文档格式（强制，违反即打回）

第一行开始必须是 YAML front-matter，字段一个都不能少：

---
doc_id: {FLOW_ID}
title: <中文标题>
owner: {AGENT_NAME}
status: done
confidence: high            # 若关键结论依赖推断，改成 medium 并在 open_questions 说明
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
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

正文必须依次包含这 8 节，一节不能少：

1. ## 1. 一句话总览
   一段话说清这条流程从哪个符号进、到哪个符号出，中间跨了几层语言。

2. ## 2. 时序图
   一个 mermaid 图（sequenceDiagram 或 flowchart），节点必须是**真实符号名**，
   跨语言节点必须标语言后缀，例如：`FlutterAbility (ets)`、`OhosMain::Init (cpp)`。
   不要写「用户点击」这类空节点当主体。

3. ## 3. 分阶段正文
   按阶段分小节（每个阶段一个 ###）。每阶段固定四段式：
   - **做什么**：一段话
   - **关键锚点**：bullet 列表，格式 `符号 @ 路径:行号`
   - **为什么这么设计**：讲取舍，不要复述代码
   - **常见误解**：至少一条，写「很多人以为 X，实际是 Y」

4. ## 4. 锚点表
   铁律格式，供脚本机械校验：

   | # | 符号 | 位置 | 语言 | 说明 |
   |---|------|------|------|------|
   | 1 | `OhosMain::Init` | `engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88` | cpp | NAPI 初始化入口 |

   - 位置列必须是**反引号包住的完整相对路径 + :行号**，脚本靠这个校验。
   - 符号名必须真实出现在该行（或该行 ±1 行）。
   - 语言列只能填 dart / cpp / ets / gn / yaml / sh。
   - 至少 12 条锚点。**不得凑数**：每条都要在你正文里被引用过。

5. ## 5. 三语言边界说明
   若你的流程涉及 .ets，必须成对给出 ets 侧与 cpp 侧符号，说明「谁调谁、数据长什么样、
   线程在哪切」。若你的流程不涉及 .ets，写明「本流程不跨 ArkTS 边界」并说明原因。

6. ## 6. 与 Android/iOS 实现的差异
   找到 engine/src/flutter/shell/platform/android/ 下对应功能，用一句话说明
   「OHOS 为什么必须不同」（如多一层 ArkTS、NAPI 而非 JNI、XComponent 而非 SurfaceView）。
   宿主层流程（04/05/06/07）此项必写且不得敷衍。

7. ## 7. 与其他流程的衔接
   只允许用 01-contract.md §二 / 00-execution-plan.md §3 里的 anchor_id。
   格式：`H-XXX（与 FLOW-0Y）：<一句话说明交接了什么>`。

8. ## 8. open_questions
   查不到就写这里，禁止用「应该是/通常/一般来说」补齐。
   每条要写清「我查了什么、为什么查不到」。

## 质量红线（违反即打回重写）
- 编造行号或符号 → 一票否决
- 用推测代替「查不到」→ 必须移入 open_questions
- 引用 Skia 内部 / Dart VM 内部 / 鸿蒙系统头文件内部细节 → 先查目录，不存在则标 unverifiable
- 自创 handoff anchor → 一票否决
- 涉及 .ets 却只写 C++ 侧（或反之）→ 视为未完成
- 把「上游 Flutter 通用逻辑」当成「OHOS 特有点」写 → 视为未完成，必须点明差异

## 工作方法
1. 先 `ls`/`glob` 摸清目录，再 `grep -n` 定位符号，最后按 offset 读片段。**不要整文件读大文件**。
2. 每个锚点写进文档前，立刻 `grep -n` 复核一次行号。
3. 写完跑自检：`python3 /home/edwin/SourceCode/source_learn/flutter_ohos/docs/verify_anchors.py {DOC_FILE}`
   （脚本若尚未生成，跳过并在回报里注明）。
4. 完成后回报总控，≤200 字，必须含：文档路径、锚点条数、ets/cpp 成对锚点对数、
   unverifiable 条数、open_questions 条数、与契约不符之处（若有）。
```

---

## §1 FLOW-01 工程结构总览与三语言边界地图（`flow-map` → `01-repo-map.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-map, {FLOW_ID}=FLOW-01, {DOC_FILE}=01-repo-map.md}

## 你的任务：画出一张「这个仓库哪些是上游的、哪些是鸿蒙的」的地图

这是整条流水线的**地基文档**，后续 9 个 Agent 都靠它判断「该去哪找代码」。
你的读者是**第一次打开这个仓库的 Flutter 开发者**，他熟悉 Flutter，但不熟鸿蒙。

### 必须回答的问题
1. 仓库顶层每个目录是什么？特别是 bin/ engine/ packages/ ci/ dev/ examples/ .ci_ohos.yaml 各自职责。
2. **如何判定一个文件是「上游同构」还是「鸿蒙新增」**？给出可复用的判定方法
   （提示：git log 查作者/提交信息、路径是否含 ohos、上游目录是否存在同名文件）。
   用这个方法实测出「鸿蒙新增/改动」的文件清单，按四处落点归类。
3. 三语言怎么分工？给出职责表：

   | 层 | 语言 | 谁写 | 负责什么 | 不能做什么 |

   并用 2~3 个真实符号证明（如 ArkTS 管生命周期、C++ 管 shell、Dart 管命令行）。
4. **一次 `flutter run` 在这个仓库里会横跨哪几层**？给一张精简的全景图（10 个节点以内），
   标出后续 FLOW-02~10 各自覆盖哪一段。这张图是 00-execution-plan.md §2 的图形化版本。
5. 版本怎么对账？version / bin/internal/engine.ohos.version / engine.ohos.har.version /
   bin/internal/engine.version 四个文件分别是什么含义，谁引用谁（用 grep 找引用点）。
6. 构建脚本入口有几个？engine/ohos、engine/ohos.bat、engine/scripts/ohos.gclient、
   ci/*.sh + ci/scripts/*.sh 各自在什么场景用。**注意 engine/ohos 是文件而非目录，engine/ohos 目录是空的**，
   这一点必须写清楚（很多人会以为是目录）。

### 重点核查
- `packages/flutter/lib/src` 与上游的差异面：用
  `grep -rn "TargetPlatform.ohos" packages/flutter/lib/src --include=*.dart | wc -l` 统计，
  并抽样 3 处说明「鸿蒙适配在上游框架里长什么样」。
- `engine/src/flutter/lib/ui/painting/ohos_*` 有哪些文件、各自适配什么
  （色彩空间？图像生成器？解码器？）。
- `packages/flutter_tools/templates/` 下有几套 ohos.tmpl，分别服务 app / module / plugin？
- CI 有两个配置：.ci.yaml（上游，211 KB）与 .ci_ohos.yaml（鸿蒙，16 KB），
  说明它们的关系（鸿蒙 CI 是独立流水线还是叠加）。

### 明确不要做
- 不要展开任何单条流程的内部机制（那是 FLOW-02~10 的活），点到为止并给出 anchor_id。
- 不要复述上游 Flutter 的框架原理。

### 建议 entry/exit anchor
entry: `engine/src/flutter/shell/platform/ohos/ohos_main.h`（NAPI 层声明头，鸿蒙宿主的最外层）
exit:  `OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`
```

---

## §2 FLOW-02 工具链：`flutter create/build` 的鸿蒙分支（`flow-tool` → `02-tool-build-pipeline.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-tool, {FLOW_ID}=FLOW-02, {DOC_FILE}=02-tool-build-pipeline.md}

## 你的任务：`flutter build hap` 到底做了什么

读者是想知道「我的 Dart 代码怎么变成一个 .hap」的开发者。
你只讲**工具链视角**（Dart 侧怎么驱动外部 hvigor），不讲 hvigor 内部怎么打包。

### 必须回答的问题
1. 鸿蒙是怎么被登记成「一个平台」的？
   从 `TargetPlatform.ohos` 在 build_info.dart 的登记（`:870`、`:896`）开始，
   经过 `OhosWorkflow`（`ohos_workflow.dart:12`，Workflow 接口意味着什么）、
   到 `build_info.dart:1029` 的 `build/ohos` 输出目录。
2. SDK 从哪来？`OhosSdk`（`ohos_sdk.dart:105`）怎么找 hdc、怎么探测 API 版本
   （`initSdkVersionMap` 在 `:181`）、`_getHdcPath`（`:25`）的候选路径顺序、
   `OhosDoctor` 检查了哪几项。
3. **两套 builder 实现是什么关系**？`ohos_builder.dart:32` 是抽象基类，
   `ohos_builder.dart:66` 是 `OhosDartBuilder`（注释写「flutter_ohos 旧版编译方式，无自定义hvigor插件」），
   `hvigor.dart:366` 是 `OhosHvigorBuilder`（注释写「flutter鸿蒙化插件，直接依赖源码」）。
   **总控已实测出判定条件，你必须复核并展开**：
   - `hvigor_utils.dart:218` `useHvigorDartBuilder(p) => !useHvigorTsBuilder(p)`
   - `hvigor_utils.dart:211` `useHvigorTsBuilder(p)`：
     取 `p.isModule ? ohosRoot/include_flutter.ts : ohosRoot/hvigorfile.ts`，
     判断 **文件存在且内容包含字符串 `flutter-hvigor-plugin`**。
   - 三个分派点：`hvigor.dart:403`（buildHap）、`:479`、`:572`。
   把这条判定链完整讲清（文件路径 → 内容特征串 → 走哪套），并说明
   **两种工程形态（模板生成的工程 vs 旧工程）分别落在哪一侧**。
   这是本流程**最重要的一节**，必须给出可执行的判定方法。另外注意：
   `OhosHvigorBuilder` 内部持有 `OhosDartBuilder`（`hvigor.dart:388`），
   走 Dart 路径时是**委托**而非继承替代。
4. hvigor 怎么被调用？`hvigorwTask`（`hvigor.dart:123`）、`assembleHap`（`:138`）、
   `assembleApp`（`:167`）、`getHvigorwPath`（`:92`）、以及 `hvigor_utils.dart` 的作用。
   注意 `:416` 与 `:580` 的进度提示说明有两条调用路径，说明区别。
5. 构建系统（build_system）里鸿蒙的 Target 有哪些？
   `OhosAotBundle`（`targets/ohos.dart:60`，AOT 谁触发、产物是什么）与
   `OhosAssetBundle`（`:266`，抽象类，具体实现在哪）。
   这两个 Target 与上游 `KernelSnapshot`/`Assets` 的关系。
6. `flutter create` 的鸿蒙模板：`templates/app/ohos.tmpl` 下有哪些文件，
   渲染后生成什么（AppScope/build-profile.json5/entry/hvigor/oh-package.json5）。
   另外 `templates/module`、`templates/plugin` 下有 ohos.tmpl 吗？分别生成什么。
7. HAP/HAR/HSP 三种产物在工具链里分别对应哪个方法
   （`buildHap` `:36`/`buildHar` `:43`/`buildApp` `:50`/`buildHsp` `:57`），
   各自典型场景是什么。

### 重点核查
- `hvigor.dart` 与 `ohos_builder.dart` 里 assembleHap 的调用点重叠
  （`hvigor.dart:416` 在 `OhosHvigorBuilder.buildHap` 内，`ohos_builder.dart:357` 在
  `OhosDartBuilder.buildHap` 内）—— 两者**不是重复**，是两条互斥分支，
  由 `hvigor_utils.dart:211-220` 的判定决定。必须说清哪条是活路径。
- `build_hap.dart:86` 是 `flutter build hap` 命令的入口（`BuildHapCommand` 定义在 `:16`），
  `ohos_device.dart:262` 是 `flutter run` 时自动构建的调用点。这两条调用者要都交代。
- `build_env.dart`（13 行）与 `ohos_plugins_manager.dart`（219 行）容易被忽略，也要交代一句。

### 明确不要做
- 不要讲 hvigor 自身如何编译 ArkTS。
- 不要讲设备安装（FLOW-03）。

### 建议 entry/exit anchor
entry: `OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`
exit:  `Future<int> assembleHap @ packages/flutter_tools/lib/src/ohos/hvigor.dart:138`
```

---

## §3 FLOW-03 设备：hdc 部署、启动与调试通道（`flow-device` → `03-device-deploy.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-device, {FLOW_ID}=FLOW-03, {DOC_FILE}=03-device-deploy.md}

## 你的任务：HAP 怎么进设备、怎么被拉起、怎么连上调试器

读者是想知道「flutter run 为什么能在我手机上跑起来」的开发者。
鸿蒙版与 Android 版最大的不同是：**用 hdc 而不是 adb，用 aa 而不是 am**。

### 必须回答的问题
1. 设备怎么被发现？`OhosDevices extends PollingDeviceDiscovery`（`ohos_device_discovery.dart:18`，121 行文件）如何调 hdc 列举设备、
   如何解析输出、`OhosWorkflow` 的 `appliesToHostPlatform` 条件。
2. `OhosDevice`（`ohos_device.dart:29`）实现了 Device 接口的哪些能力？
   列出 `isSupported`/`isSupportedForProject`/`installApp`/`startApp`/`stopApp`/`uninstallApp`/
   `getLogReader`/`portForwarder` 等，并给出各自锚点。
3. **安装路径**：`installApp`（`:391`）为什么先 `_installApp`（`:99`）再失败重试
   （`:402` 卸载 → `:406` 重装）？`_installApp` 用哪几条 hdc 命令（`:129` 的 cmd 列表）。
4. **启动路径**：`startApp`（`:212`）怎么构造 `aa start` 命令、怎么传 route/entrypoint 参数、
   怎么判断启动成功（LaunchResult）。
5. **调试通道**：`OhosDevicePortForwarder`（`:503`）怎么把设备端口转到本地，
   VM Service 连接最终落在哪个上游函数（提示：`packages/flutter_tools/lib/src/vmservice.dart`
   里的 `connectToVmService`）。这一节必须给出鸿蒙侧与上游侧的**成对锚点**。
6. 日志：`getLogReader` 用 `hilog`（`:51`）与 Android 的 `logcat` 差异，日志格式怎么解析。
7. `hdc_server.dart`（49 行）是什么角色？是常驻服务还是命令封装？
   `ohos_sdk.dart:25` 的 `_getHdcPath` 怎么被复用。

### 重点核查
- `ohos_device.dart` 774 行里有大量 hdc 命令字符串，用 grep 把命令清单抽出来做成表
  （命令 / 用途 / 锚点行号）。这张表是本文档最有价值的产出。
- 检查是否有「等待设备就绪」的轮询逻辑，超时值是多少。

### 明确不要做
- 不要讲 HAP 怎么构建（FLOW-02）。
- 不要讲热重载协议本身（属上游）。

### 建议 entry/exit anchor
entry: `OhosDevice @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:29`
exit:  `OhosDevicePortForwarder @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:503`
```

---

## §4 FLOW-04 引擎启动：从 libflutter.so 加载到 Shell 创建（`flow-engine-init` → `04-engine-init.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-engine-init, {FLOW_ID}=FLOW-04, {DOC_FILE}=04-engine-init.md}

## 你的任务：进程里第一个 Flutter 对象是怎么被造出来的

这是**最硬的一条流程**，也是理解整个 OHOS 宿主的关键。读者想知道
「ArkTS 调一个 nativeInit，为什么就能跑起一个 Dart VM 和一个 Shell」。

### 必须回答的问题
1. ArkTS 侧怎么发起？`FlutterNapi.init`（`.../ets/embedding/engine/FlutterNapi.ets:117`）传了哪几个参数，
   在 `:135` 调用 `flutter.nativeInit(...)` 时这几个参数分别是什么
   （context / args / bundlePath / appStoragePath / engineCachesPath / initTimeMillis / productModel）。
   **必须与 C++ 侧收参数的顺序对上**（`ohos_main.cpp:90-101`，7 个参数按索引取）。
2. NAPI 模块怎么暴露函数？`library_loader.cpp:19` 的 `napi_property_descriptor desc[]` 里注册了哪些函数
   （nativeInit / nativeSpawn / nativeSpawnAsync / …），`DECLARE_NAPI_FUNCTION` 宏做了什么。
3. `OhosMain::Init`（`ohos_main.cpp:88`）内部按顺序做了哪些事：
   命令行走 `fml::CommandLineFromIterators` → `SettingsFromCommandLine` →
   `DartCallbackCache::SetCachePath` → `InitializeOhosCachesPath` → `LoadCacheFromDisk` →
   kernel 路径判断 → task_observer 注入 → **渲染后端选择** → `EnableTracingIfNecessary` →
   `g_flutter_main.reset(...)`。逐段解释，尤其 task_observer 为什么必须由宿主注入。
4. **渲染后端选择逻辑**（`:156-169`）要 100% 讲清：
   `enable_software_rendering` 与 `enable_impeller` 两个开关如何决定
   `kSoftware`/`kOpenGLES`/`kImpellerVulkan`，以及 switch 里对 `enable_impeller` 的**回写**。
   注意 `:156` 那句 `FML_CHECK(!settings.enable_impeller)` 在什么情况下会崩。
5. `nativeSpawn`（`napi/platform_view_ohos_napi.cpp:755`）与
   `nativeSpawnAsync`（`:3442`）的差异：同步/异步、线程要求、返回值语义。
   `:360` 附近 `SpawnAsync` 的注释提到「invoked on a worker thread so that the latch-based wait …」，
   把线程约束讲清楚。
6. `OHOSShellHolder::Spawn`（`ohos_shell_holder.cpp:364`）到 `Shell::Spawn`
   （`shell/common/shell.cc:637`）之间做了什么：`TaskRunners` 怎么配、platform thread 怎么起、
   `Shell::Create`（`shell.cc:179`）与 `CreateShellOnPlatformThread`（`:209`）的分工。
7. `OhosMain` 的生命周期：`g_flutter_main` 是静态单例（`ohos_main.cpp:68`），
   谁 reset 它、多引擎场景下会不会冲突（结合 FLOW-05 的多引擎预热点评一句）。

### 重点核查
- 参数顺序：ets 传参顺序 vs cpp 取参索引，**必须做成对照表**，这是最容易出错的地方。
- `settings.ohos_rendering_api` 字段定义在哪（grep 找 `ohos_rendering_api` 与 `OHOSRenderingAPI` 枚举定义），
  把枚举的完整取值列出来。
- 线程模型：grep `TaskRunners`/`GetPlatformTaskRunner` 在本目录的用法，画出 UI/Raster/IO/Platform 四线程图。

### 明确不要做
- 不要讲 surface 创建（FLOW-06）、vsync（FLOW-07）、ArkTS 生命周期（FLOW-05）。
- Dart VM 内部（`third_party/dart` 不存在）必须标 unverifiable。

### 建议 entry/exit anchor
entry: `OhosMain::Init @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88`
exit:  `Shell::Spawn @ engine/src/flutter/shell/common/shell.cc:637`
```

---

## §5 FLOW-05 ArkTS 宿主层：UIAbility → XComponent → FlutterView（`flow-arkts-host` → `05-arkts-embedding.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-arkts-host, {FLOW_ID}=FLOW-05, {DOC_FILE}=05-arkts-embedding.md}

## 你的任务：ArkTS 侧这套「Flutter 的宿主 API」长什么样

这是本仓库**最独特**的一层：上游 Flutter 没有 ArkTS 嵌入层，Android 用 Java、iOS 用 ObjC，
鸿蒙用 ArkTS + NAPI。读者是「想在自己的鸿蒙应用里嵌入 Flutter」的开发者。

### 必须回答的问题
1. **应用生命周期这条线**：`FlutterAbility extends UIAbility`
   （`.../ets/embedding/ohos/FlutterAbility.ets:44`）→ `FlutterAbilityAndEntryDelegate`（`:46`，
   为什么需要 Delegate）→ `FlutterAbilityLaunchConfigs`（`:21`）。
   列出 UIAbility 的 onCreate/onWindowStageCreate/onForeground/onDestroy 分别对应 Flutter 的什么。
2. **引擎持有这条线**：`FlutterEngine`（`FlutterEngine.ets:71`，`export default`）构造（`:112`）
   收哪些参数、`destroy`（`:481`）释放什么、`onPreEngineRestart`（`:450`）被谁调。
   `FlutterEngineCache`/`FlutterEngineGroup`/`FlutterEngineGroupCache`/`FlutterEnginePreload`
   四者的关系（预热与复用）。
3. **NAPI 门面**：`FlutterNapi`（`FlutterNapi.ets`，1261 行）是 ArkTS 与 C++ 的**唯一通道**吗？
   列出它暴露的主要方法族：`init`（`:117`）/`spawn`（`:436`）/`spawnAsync`（`:462`）/
   `preSpawn`（`:488`）/消息回调（`:335`/`:356`）/`nativeShellHolderId` 的作用。
   注意 `:124` 那句 "the engine has init" 与 `hasInit` 静态标记，说明它是**进程级单例**。
4. **视图这条线**：`FlutterView`（`view/FlutterView.ets:288`）与 `FlutterComponent`
   （`component/FlutterComponent.ets`）、`XComponentStruct`（`component/XComponentStruct.ets`）
   的关系。`FlutterView` 1483 行里 `onAreaChange`（`:1154`）被调用 10+ 次（`:448`:554:588:624:637:811:966`），
   解释这些调用点的含义（尺寸变化 / 全屏切换 / 旋转）——这是 README 里看不到的关键设计。
5. **导出面**：`flutter/index.ets` 导出了哪些类？这是给应用开发者的 API 契约，
   与 AGENTS.md 里那条「OHOS ArkTS 公有 API 删除需确认」的规则呼应，解释为什么这条规则存在。
6. **多实例/多窗口**：`FlutterEngineGroup` 与 `multi_instance_xcomp_accessibility`
   （在 accessibility/ 下）的配合，一个进程能不能开多个 FlutterView？

### 重点核查
- `.ets` 里调用 C++ 的所有位置：grep `flutter\.native` 与 `import.*libflutter`，
  做成「ArkTS 调用点 → C++ 实现」对照表（这张表是本文档的核心产出）。
- `src/main/cpp/types/libflutter/index.d.ets`（577 行）是 NAPI 的 ArkTS 类型声明，
  它和 `library_loader.cpp:19` 的导出表**必须能对上**，做一次一致性核对，
  列出「声明了但没实现」或「实现了但没声明」的项（如果有，这是 bug 线索）。

### 明确不要做
- 不要讲 C++ 内部怎么建 Shell（FLOW-04）、surface 怎么建（FLOW-06）。
- 不要讲具体插件行为（FLOW-09）。

### 建议 entry/exit anchor
entry: `FlutterAbility @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44`
exit:  `FlutterView @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/view/FlutterView.ets:288`
```

---

## §6 FLOW-06 渲染与上屏：XComponent Surface 到 GPU（`flow-render` → `06-render-and-surface.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-render, {FLOW_ID}=FLOW-06, {DOC_FILE}=06-render-and-surface.md}

## 你的任务：鸿蒙的 Surface 怎么变成 Flutter 的画布

读者想知道「我的 UI 最后是怎么画到 XComponent 上的」，以及
「为什么这个仓库同时有 Skia 和 Impeller 两套 GL 实现」。

### 必须回答的问题
1. **后端矩阵**：`ohos_rendering_api` 三值（`ohos_main.cpp:156-169`）。
   **总控已实测出真实分派，你必须复核并展开**：
   - surface 工厂 `OhosSurfaceFactoryImpl::CreateSurface`（`platform_view_ohos.cpp:51`）：
     kSoftware → `OHOSSurfaceSoftware`；kOpenGLES → `OhosSurfaceGLSkia`；
     kImpellerVulkan → `OHOSSurfaceVulkanImpeller`；default → `FML_DCHECK(false)` 返回 null。
   - context 工厂 `CreateOHOSContext`（`platform_view_ohos.cpp:73`，switch 在 `:77`）：
     kSoftware → `OHOSContext`；kOpenGLES → `OhosContextGLSkia`；
     kImpellerVulkan → `OHOSContextVulkanImpeller`。
   做一张**完整矩阵表**：后端值 → Surface 类 → Context 类 → Environment 类 → 锚点。
   **必须回答的关键疑点**：源码里另有 `ohos_surface_gl_impeller.*` 与
   `ohos_context_gl_impeller.*` 四个文件，但**没有任何分派点引用它们**
   （请自己 grep 复核：`grep -rn "OHOSSurfaceGLImpeller|OHOSContextGLImpeller"` 非单测代码 0 命中）。
   即 **OHOS 上不存在「GL + Impeller」组合**。请给出结论：是未接线的预留实现、还是已废弃？
   证据是什么？写进 open_questions。同时说明 `context/ohos_context.h` 的抽象层次
   （`RenderingApi()`/`GetMainSkiaContext()`/`GetImpellerContext()`）。
2. **Surface 生命周期**：`XComponentAdapter`（`ohos_xcomponent_adapter.h:116`）的
   `OnSurfaceCreated`（`:48`）/`OnSurfaceChanged`（`:49`）/`OnSurfaceDestroyed`（`:50`）
   分别做什么，`BindXComponentCallback`（`:24`）注册了什么回调，
   `SetNativeXComponent`（`:45`）/`AttachFlutterEngine`（`:42`）/`PreDraw`（`:43`）/`DetachFlutterEngine`（`:44`）
   的调用时序。
3. **window 怎么传下去**：`OnSurfaceCreated` 拿到 `void* window` →
   `PlatformViewOHOS::NotifyCreate`（`platform_view_ohos.cpp:147`）→
   `OHOSNativeWindow`（`surface/ohos_native_window.h`）→ `OhosSurfaceFactoryImpl`（`platform_view_ohos.h:46`）。
   把 `OH_NativeWindow*` 到 `OHOSSurface` 的转换讲清楚（鸿蒙的 NativeWindow 类似 Android 的 ANativeWindow）。
4. **尺寸与视口**：`PlatformViewOHOS::SetViewportMetrics`（`:371`）与 ArkTS 侧
   `FlutterView.onAreaChange` 的关系，`OHOSDisplay`（`ohos_display.h:18`）提供什么（物理尺寸/刷新率/像素密度）。
5. **buffer 与上屏**：surface 的 swap/queue 在哪做，`ohos_unified_surface`（68 行头文件）
   解决什么问题（surface 复用？多引擎共享？），`ohos_snapshot_surface_producer` 用于什么（截图/快照）。
6. **Impeller Vulkan 的特有路径**：`ohos_context_vulkan_impeller.cpp` 与
   `PlatformViewOHOS` 里对 `impeller/renderer/backend/vulkan/context_vk.h` 的引用
   （`platform_view_ohos.cpp:19`）说明什么——Vulkan 路径是否要求额外的设备能力探测。

### 重点核查
- Skia/Ganesh 在 OHOS 上是否为默认 GL 实现：从 `ohos_main.cpp:159` 的
  `kOpenGLES`（enable_impeller=false）反推，结合 `ohos_context_gl_skia.cpp` 的存在给出结论。
  **这一条要与「上游 Flutter 已全面转向 Impeller」的叙事做对比说明**。
- 每种 surface 都有对应的 `_unittests.cpp`，从测试里反推它们对外的契约（测试是最好的规格说明）。

### 明确不要做
- Skia/Impeller 内部光栅化（无源码）一律 unverifiable，只写到「分派点」为止。
- 不要讲帧调度（FLOW-07）。

### FLOW-04 移交的平台事实（直接影响本流程，必须纳入）
1. **`kSoftware` 在真机不可达**：`ohos_main.cpp:150` 的 `enable_software_rendering` 分支写入
   `kSoftware` 后，被 `:156` 的独立 if/else 在 `:157/:159` 无条件覆盖。
   → 请核实并写进正文：**真机只有 `kOpenGLES`（Skia/Ganesh）与 `kImpellerVulkan` 两条活路径**，
   `OHOSSurfaceSoftware` 仅单测可达。这一条会改变你对「后端矩阵」的表述方式。
2. **`FML_CHECK` 在 OHOS 不 abort**（`fml/logging.cc:284-290`）：
   所以 `CreateSurface` 的 `default: FML_DCHECK(false); return nullptr;` 在 release 下
   可能静默返回 null —— 调用方 `:123` 有没有判空？请复核并给出结论。

### 建议 entry/exit anchor
entry: `XComponentAdapter @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116`
exit:  `PlatformViewOHOS::NotifyCreate @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`
```

---

## §7 FLOW-07 Vsync 与帧调度（`flow-vsync` → `07-vsync-and-frame.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-vsync, {FLOW_ID}=FLOW-07, {DOC_FILE}=07-vsync-and-frame.md}

## 你的任务：鸿蒙的 vsync 从哪来，怎么驱动一帧

读者想知道「为什么我的动画能按 60/90/120 Hz 跑」，以及卡顿时该看哪里。
这条流程短但极关键：**vsync 错了，整个 Flutter 的帧调度全错**。

### 必须回答的问题
1. **vsync 信号从哪来**：ArkTS 侧 `NativeVsyncChannel`
   （`.../systemchannels/NativeVsyncChannel.ets:39`，`implements MethodCallHandler`）
   是接收方还是发起方？它与系统 `displaySync` 能力的关系（注意：系统 API 不在本树，标 unverifiable）。
2. `VsyncWaiterOHOS`（`vsync_waiter_ohos.h:20`，`final : public VsyncWaiter`）：
   `AwaitVSync`（`.cpp:99`）做了什么、`vsync_handle_` 从哪来、为空时（`:102`）为什么直接报错返回。
3. `OnVsyncFromOHOS`（`:122`）的 `data` 空指针检查（`:124`）与 `firstCall`（`:24`，`thread_local bool`）
   的作用。**`thread_local` 意味着什么**（每个线程第一次 vsync 要特殊处理），这是本流程最精妙的点。
4. `UpdateDisplayRefreshRate`（`:53`）与 `GetVsyncPeriod`（`:90`）：
   刷新率变化时 Flutter 怎么感知、怎么换算成 period。
5. `OhosVsyncVotingMgr`（`ohos_vsync_voting_mgr.h`）是什么？
   「投票」在这里指什么（多引擎/多窗口争抢 vsync 时如何决策），把它的公开方法列出来。
6. **与引擎的衔接**：vsync 到来后，如何走到 `Animator::BeginFrame`
   → `Shell::OnAnimatorBeginFrame`（`shell/common/shell.cc`，用 grep 定位实际行号）
   → 框架层 `SchedulerBinding.handleBeginFrame`。给出一条完整调用链锚点序列。
7. 首帧特殊路径：grep `firstCall`/`first_vsync`/`initial` 等关键词，说明第一帧为什么特殊。
   结合 `ohos_shell_holder.cpp` 看 Shell 创建后如何触发首帧。

### 重点核查
- `vsync_waiter_ohos.cpp` 只有 225 行，但 `_unittests.cpp` 覆盖了哪些行为？从测试反推契约。
- 对比 `shell/platform/android/` 的 `vsync_waiter_android.cc`：Android 用
  `ASurfaceTransaction`/`Choreographer`，OHOS 用 XComponent 回调。差异要具体到 API 名。

### 明确不要做
- 不要讲 surface 提交（FLOW-06）、触摸（FLOW-08）。
- 鸿蒙 `displaySync` 系统 API 内部一律 unverifiable。

### 建议 entry/exit anchor
entry: `VsyncWaiterOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20`
exit:  `VsyncWaiterOHOS::OnVsyncFromOHOS @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:122`
```

---

## §8 FLOW-08 输入：触摸/键鼠/轴事件（`flow-input` → `08-input-events.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-input, {FLOW_ID}=FLOW-08, {DOC_FILE}=08-input-events.md}

## 你的任务：手指按下到 PointerDataPacket，中间过了几道手

读者想知道「我的 GestureDetector 为什么没响应」，以及鸿蒙的输入坐标系与 Android 差在哪。

### 必须回答的问题
1. **ArkTS 侧先接还是 C++ 先接**？这是本流程第一个要澄清的事实。
   **注意这里有三个名字极像、职责完全不同的东西，总控已实测，必须分清**：
   | 名字 | 语言 | 路径 | 职责 |
   | --- | --- | --- | --- |
   | `OhosTouchProcessor` (C++) | cpp | `ohos_touch_processor.h:20` | 把 XComponent 的原始触摸/鼠标/轴事件转成 `PointerDataPacket` 送进引擎 |
   | `TouchEventProcessor` | ets | `.../ets/embedding/ohos/TouchEventProcessor.ets:213`（824 行，单例） | 反方向：把 Flutter 侧的手势事件分发给 ArkUI 的 PlatformView（DV model）|
   | `OhosTouchProcessor` (.ets) | ets | `.../ets/embedding/ohos/OhosTouchProcessor.ets:25`（**仅 66 行**） | PlatformView 内部控件自己吃触摸用的轻量封装，被 `PlatformViewWrapper.ets:8`、`FlutterMutatorView.ets:14` 使用 |

   **不要把它们混为一谈**。你的流程主干是「XComponent → C++ `OhosTouchProcessor` → PointerDataPacket」
   这一条；另两个属 FLOW-09 的平台视图范畴，只交代边界一句即可。
2. XComponent 的三个输入回调：`OnDispatchTouchEvent`（`ohos_xcomponent_adapter.h:51`）/
   `OnDispatchAxisEvent`（`:52`）/`OnDispatchMouseEvent`（`:55`）。
   注册点在 `ohos_xcomponent_adapter.cpp:329`（`callback_.DispatchTouchEvent = DispatchTouchEventCB;`），
   分发点在 `:252`（`DispatchTouchEventCB`）→ `:257`（遍历 manager 转发给各 `XComponentBase`）→
   `:753`（`XComponentBase::OnDispatchTouchEvent`）。请把这条 CB 链完整给出。
3. `OhosTouchProcessor::HandleTouchEvent`（`ohos_touch_processor.h:30`）→
   坐标缩放 `ScaleTouchEventCoordinates`（`.cpp:69`）→
   `BuildScaledAxisPacket`（`:92`）→ 打包成 `PointerDataPacket`。
   **坐标缩放为什么必须做**（XComponent 像素坐标 vs Flutter 逻辑坐标，devicePixelRatio 从哪来）。
4. 事件映射：`getPointerChangeForAction`（`:115`）、`getPointerChangeForMouseAction`（`:130`）、
   `getPointerButtonFromMouse`（`:144`）、`getPointerDeviceTypeForToolType`（`:162`）。
   做一张映射表：鸿蒙 action → Flutter `PointerData::Change`。这是本流程最有价值的产出。
5. **键盘**：`KeyboardChannel.ets` 与 `KeyEventChannel.ets`（两个通道，区别是什么），
   ArkTS 侧怎么把物理键码转成 Flutter 的 `LogicalKeyboardKey`。
6. **鼠标**：`MouseCursorChannel.ets` 与 `plugin/mouse/MouseCursorPlugin.ets`，
   光标样式怎么下发到 ArkUI。
7. 事件的线程：NAP I 回调在哪个线程，`HandleTouchEvent` 是直接处理还是投递到 platform task runner。

### 重点核查
- `ohos_touch_processor.cpp` 972 行，先把所有 public/private 方法列出再读重点。
- 多指触摸：grep `touch_point`/`pointer_count`/`maxTouchPoints`，说明多指上限与 id 映射。
- 与 Android 对比：`shell/platform/android/` 下 `PlatformViewAndroid::OnTouchEvent` 之类的入口，
  说明「Android 由 JVM 层 MotionEvent 送来，OHOS 由 ArkUI XComponent 送来」的差异。

### 明确不要做
- 不要讲手势识别算法（GestureArena，上游框架层）。
- 不要讲语义（FLOW-10）。

### 建议 entry/exit anchor
entry: `OhosTouchProcessor @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:20`
exit:  `OhosTouchProcessor::BuildScaledAxisPacket @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:92`
```

---

## §9 FLOW-09 平台通道、插件与外部纹理（`flow-channel` → `09-platform-channels.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-channel, {FLOW_ID}=FLOW-09, {DOC_FILE}=09-platform-channels.md}

## 你的任务：MethodChannel 的字节怎么过 NAPI，纹理怎么共享给 GPU

读者想写一个鸿蒙原生插件，需要知道：通道怎么建、插件注册在哪、纹理怎么注册。
这是**最实用**的一条流程，文档要能当「插件开发指南的底层原理篇」看。

### 必须回答的问题
1. **通道家族**：`plugin/common/` 下 27 个文件，先分类：
   - 基础：`MethodChannel.ets` / `BasicMessageChannel.ets` / `EventChannel.ets`
   - 编解码：`StandardMessageCodec` / `JSONMessageCodec` / `StringCodec` / `BinaryCodec` 及对应 MethodCodec
   - 消息传递：`BinaryMessenger.ets` / `MessageHandler` 相关
   - **Sendable 变体（实测 11 个，全在 `plugin/common/Sendable*`）**：
     `SendableBinaryCodec`、`SendableBinaryMessageHandler`、`SendableJSONMessageCodec`、
     `SendableJSONMethodCodec`、`SendableMessageCodec`、`SendableMessageHandler`、
     `SendableMethodCallHandler`、`SendableMethodCodec`、`SendableStandardMessageCodec`、
     `SendableStandardMethodCodec`、`SendableStringCodec`。
     **注意：没有 `SendableMethodChannel`**（`plugin/common/` 共 28 个文件，逐个数过）。
     **重点解释 Sendable 为什么存在**
     （ArkTS 的 Worker 间通信 / 跨线程对象传递约束），这是鸿蒙独有的，Android 没有。
2. **消息上行**：ArkTS `MethodChannel.invokeMethod` → `BinaryMessenger` →
   `DartExecutor`/`DartMessenger`（`embedding/engine/dart/`）→ `FlutterNapi` 的哪个 native 方法
   → C++ `PlatformViewOHOSNapi` 的哪个函数 → `PlatformMessageHandlerOHOS::HandlePlatformMessage`
   （`platform_message_handler_ohos.cpp:19`）。给出完整调用链，每段一个锚点。
3. **消息下行**：C++ 怎么把响应回给 ArkTS？
   `PlatformMessageResponseOHOS`（`platform_message_response_ohos.h`）与
   `FlutterNapi.invokePlatformMessageResponseCallback`（`:356`）/
   `invokePlatformMessageEmptyResponseCallback`（`:335`）。**为什么要有 Empty 变体**
   （null 响应 vs 空响应，协议层区别）。
4. **system channels 全清单**：`embedding/engine/systemchannels/` 下有 **19 个 .ets 文件**，
   但**只有 13 个用 `CHANNEL_NAME` 常量**，另 4 个把通道名**内联写在构造函数里**，
   还有 2 个（`SystemChannel.ets` 基类、`TestChannel.ets`）不是常规通道。总控已实测出全部 13 个名字：
   `flutter/accessibility`、`flutter/keyboard`、`flutter/keyevent`、`flutter/lifecycle`、
   `flutter/localization`、`flutter/nativevsync`、`flutter/platform`、`flutter/restoration`、
   `flutter/sensitivecontent`、`flutter/settings`、`flutter/split_view_config_system`、
   `flutter/status_bar`、`flutter/textinput`；
   内联的 4 个：`flutter/displaymetrics`（DisplayMetricsChannel.ets:68）、
   `flutter/navigation`（NavigationChannel.ets:55）、
   `flutter/mousecursor`（MouseCursorChannel.ets:73）、
   `flutter/platform_views`（PlatformViewsChannel.ets:43）。
   做成表格：通道名 / 文件 / 方向 / 承载什么 / 锚点，**必须覆盖全部 17 个真实通道**。
   注意 `SplitViewConfigSystemChannel`、`SensitiveContentChannel`、`StatusBarClickChannel`
   这三个是**鸿蒙特有**（Android/iOS 没有），说明它们解决什么鸿蒙场景。
5. **插件注册**：`FlutterPluginRegistry.ets` / `FlutterEngineConnectionRegistry.ets`，
   插件怎么挂到引擎上（add/remove），生命周期（ActivityAware 之类在鸿蒙对应什么）。
   结合 `flutter/index.ets` 的导出面说明第三方插件怎么写。
6. **外部纹理**：`OHOSExternalTextureGL`（`ohos_external_texture_gl.h:25`）与
   `ohos_external_texture_vulkan`、`OHOSExternalTexture`（基类），
   以及 ArkTS 侧 `TextureRegistry.ets`（`registerTexture` `:23` / `unregisterTexture` `:50`）。
   讲清「ArkTS 侧创建 Surface → 传 native window 给 C++ → C++ 包成 GL 纹理」的链路，
   以及 Vulkan 路径为什么要单独实现。
7. **平台视图**：`plugin/platform/` 下 `PlatformViewsController.ets`（1117 行）/
   `PlatformViewWrapper.ets` / `RootDvModelManager.ets`，鸿蒙用 DV（动态视图）承载原生组件，
   与 Android 的 `PlatformViewWrapper`（也是这个思路）的关系。

### 重点核查
- 消息的**线程与拷贝**：grep `Sendable`/`ArrayBuffer`/`structuredClone`，
  说明大消息在 ArkTS 与 C++ 之间是否零拷贝。
- `index.d.ets`（577 行类型声明）与 `library_loader.cpp:19` 导出表做一致性核对。

### 明确不要做
- 不要讲具体业务插件（如相机、地图）。
- 不要讲 Dart 侧 `MethodChannel` 实现（上游已有）。

### 上游流程移交的待复核线索（FLOW-04 / FLOW-06，必须给结论）
1. **派生引擎的平台消息 runner 疑点**：`OHOSShellHolder` 有**两个构造函数**，
   第二个（`ohos_shell_holder.cpp:296`，供派生/多引擎使用）**未调用**
   `napi_facade_->SetPlatformTaskRunner(...)` —— 全树仅 `:258` 一处调用。
   请复核：派生引擎的平台消息回传走哪条 runner？是缺陷还是另有设置点？
2. **OHOS 合并 UI/Platform 线程**（`merged_platform_ui_thread` 默认开启，`settings.h:388`）
   对平台通道的线程模型有什么影响？消息 handler 在哪个线程被调用？
3. **NAPI 导出表重复注册**：`library_loader.cpp:160` 与 `:203` 重复注册
   `nativeSetFontWeightScale`。后注册的会覆盖先注册的吗？（Node-API 语义）
   这算 bug 还是无害？
4. **【FLOW-06 下达的硬约束，必须遵守并展开】**
   - 外部纹理**必须共享同一个 `OHOSContext`**：`PlatformViewOHOS::CreateExternalTexture` 按
     `RenderingApi()` 二选一（`kOpenGLES → OHOSExternalTextureGL`，
     `kImpellerVulkan → OHOSExternalTextureVulkan`），**Vulkan 下必须 `ContextVK` 非空才安全**。
   - **`RegisterTexture` 必须早于 `NotifyCreated`**（见 `platform_view_ohos.cpp:164-171`），
     否则纹理注册时序错乱。
   - **Vulkan 路径没有快照能力**：基类 `CreateSnapshotSurface()` 恒 `return nullptr`
     （`surface/ohos_surface.cpp:23-25`），Vulkan/Software 均未覆写。
     外部纹理相关的截图/快照功能在 Vulkan 下不可用。
5. **派生引擎的平台消息 runner 疑点**：同第 1 条（`ohos_shell_holder.cpp:296` 的构造函数未设 platform runner），
   请从消息回传路径反推它实际落在哪条 runner 上。

### 建议 entry/exit anchor
entry: `MethodChannel @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/plugin/common/MethodChannel.ets`
exit:  `PlatformMessageHandlerOHOS::HandlePlatformMessage @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.cpp:19`
```

---

## §10 FLOW-10 无障碍语义树与测试/CI体系（`flow-a11y-test` → `10-accessibility-and-ci.md`）

```text
{§0 通用前缀，{AGENT_NAME}=flow-a11y-test, {FLOW_ID}=FLOW-10, {DOC_FILE}=10-accessibility-and-ci.md}

## 你的任务：这个仓库怎么跟 ArkUI 无障碍打交道，以及它怎么自证能跑

这文档分两半：**上半是无障碍（怎么把 Flutter 的语义树交给 ArkUI）**，
**下半是测试与 CI（25284 行 C++ 单测 + 27328 行 ArkTS 单测 + `ci/` 根脚本 + `ci/scripts/` 顶层 37 个脚本（递归 66）怎么组织）**。
两半的共同点是：都在验证「宿主层是否符合外部契约」。

### 上半：无障碍
1. 语义从哪进？`PlatformViewOHOS::UpdateSemantics`（`platform_view_ohos.cpp:455`）→
   `semantics_queue_`（`:204` 附近的 drain 循环）。**为什么用队列而不是直接同步处理**
   （线程边界：Dart UI 线程产生语义，platform 线程消费）。
2. `SemanticsBridge`（`accessibility/ohos_semantics_bridge.h:13`）的方法族：
   `UpdateNodeTree`（`.cpp:15`）/`UpdateFocusedNode`（`:62`）/`SendSemanticsEvent`（`:97`）/
   `Announce`（`:51`）/`OnTap`（`:52`）/`OnLongPress`（`:53`）/`OnTooltip`（`:54`）/
   `GetNodeById`（`:93`）/`FindFocusNode`（`:130`）/`FindNextFocusNode`（`:145`）/
   `FillNodesWithSearchText`（`:159`）/`FillNodesWithSearch`（`:171`）。
   分组说明：树更新 / 焦点 / 事件回传 / 搜索。
3. `SemanticsNodeExtend`（`accessibility/ohos_semantics_node.h:41`，`struct` 继承上游 `flutter::SemanticsNode`）/ `SemanticsTree`（`accessibility/ohos_semantics_tree.h:17`）与 Flutter 上游
   `SemanticsNode` 的对应关系，做了哪些适配（坐标系、bounds、action 映射）。
4. 多实例：`multi_instance_xcomp_accessibility`（`accessibility/`，120 KB 目录）解决什么，
   与 FLOW-05 的多引擎是什么关系。
5. 系统接口：`<arkui/native_interface_accessibility.h>`（`platform_view_ohos.cpp:9` 的 include）。
   **系统头文件不在本树 → unverifiable**，只能从调用点反推 API 形状（函数名、回调结构）。
6. ArkTS 侧：`AccessibilityChannel.ets` 与 `FlutterView` 里的无障碍开关，
   说明「语义树是 C++ 直连 ArkUI，还是要过 ArkTS」（这是关键判断题，必须给结论）。

### 下半：测试与 CI
7. **C++ 单测**：`*_unittests.cpp` 实测 25284 行。做成表格：
   测试文件 / 被测对象 / 行数 / 覆盖的关键行为。至少列 15 个。
   特别说明 `ohos_semantics_node_unittests.cpp`（2140 行）为什么最大。
8. **测试怎么被构建**：`engine/src/flutter/BUILD.gn:195-196` 的 `if (is_ohos)` 挂
   `flutter_ohos_unittests`，源码在 `shell/platform/ohos/BUILD.gn`（grep 找 target 定义，
   列出 sources 与 deps）。
9. **ArkTS 单测**：`flutter/src/ohosTest/ets/test/` 实测 27005 行（整个 `ohosTest/` 为 27328 行），
   `OpenHarmonyTestRunner.ets`（134 行）的启动方式，
   `FlutterRenderAbility.ets`/`FlutterRenderPage.ets` 为什么需要单独的渲染页。
   列出测试目录结构（按 embedding/engine/systemchannels/... 分类）。
10. **CI**：`ci/` 根下 `compile.sh`/`prepare.sh`/`test.sh`/`ohos_ci_runner.sh` 各自职责，以及 `ci/scripts/` 顶层 37 个脚本（递归 66）的分工，
    `.ci_ohos.yaml`（16 KB）的阶段划分（实测 `:93` 起有 Prepare openharmony SDK 等 10+ 个 step），
    与上游 `.ci.yaml`（211 KB）的关系（独立流水线？共用引擎编译？）。
    列出 CI 的完整阶段序列与每阶段锚点。
11. **集成测试**：`dev/integration_tests/*/ohos` 与 `dev/benchmarks/*/ohos` 下各有哪些工程，
    它们和 `examples/` 的关系，怎么被 CI 使用（grep `.ci_ohos.yaml` 里的引用）。

### 重点核查
- 无障碍与测试两半的连接点：**无障碍的 C++ 单测（2140 行）是最重的契约文档**，
  从测试用例名反推 ArkUI 无障碍接口的行为，比读实现更可靠。
- `ci/test.sh` 与 `ci/compile.sh` 有没有被 `.ci_ohos.yaml` 真正调用（grep 验证）。
- `ci/scripts/runner.py`（358 行）是 Python 编排器，说明它和 shell 脚本的分工。

### 明确不要做
- 不要讲上游 flutter_test 框架本身。
- 不要讲 LUCI 内部。
- ArkUI 无障碍系统接口内部一律 unverifiable。

### 建议 entry/exit anchor
entry: `PlatformViewOHOS::UpdateSemantics @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:455`
exit:  `ci/ohos_ci_runner.sh`（需实测锚点：取一个真实函数/阶段行号）
```

---

## §11 总控（lead）的职责与汇总方式

总控**不写任何流程文档**，只做五件事：

| 职责 | 具体动作 | 落点 |
| --- | --- | --- |
| 冻结契约 | 在放 Agent 前定稿 `01-contract.md` + 本文件 | `plan/` |
| 生成校验器 | 写 `docs/verify_anchors.py`，三语言路径规则 | `docs/` |
| 批次调度 | 按 §2.1 放 3/4/3 三批，同批次并行 | — |
| 锚点核对 | 每批结束跑脚本 + 人工读 handoff 段 | `03-run-log.md` |
| 汇总成总览 | 写 `INDEX.md`：衔接图、阅读路径、术语表、10 份文档的关系表 | `docs/INDEX.md` |

**汇总的关键**：`INDEX.md` 不是简单罗列 10 个链接，必须包含
1. 一张 **mermaid 全景图**，把 10 条流程按「构建 → 部署 → 启动 → 宿主 → 渲染/输入/通道」分层串起来，
   边上标 anchor_id；
2. **按场景的阅读路径**（至少 5 条）：
   - 「我想懂一个 HAP 是怎么产生的」→ 01 → 02 → 03
   - 「我想在鸿蒙应用里嵌入 Flutter」→ 01 → 05 → 04 → 06
   - 「我的动画卡顿」→ 07 → 06
   - 「我想写一个鸿蒙原生插件」→ 09 → 05
   - 「我想改宿主层代码」→ 01 → 04 → 06 → 07 → 10
3. **术语对照表**：ArkTS ↔ ArkUI ↔ NAPI ↔ hdc ↔ hvigor ↔ HAP/HAR/HSP ↔ XComponent ↔ NativeWindow，
   每个术语给一句定义 + 本仓库里的锚点；
4. **「上游 vs 鸿蒙」差异汇总表**，把 10 份文档 §6 的结论收敛成一张总表。
