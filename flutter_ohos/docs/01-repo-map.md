---
doc_id: FLOW-01
title: 工程结构总览与三语言边界地图
owner: flow-map
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "仓库顶层目录职责：bin/ engine/ packages/ ci/ dev/ examples/ .ci_ohos.yaml 及其余根级条目"
  - "「上游同构」vs「鸿蒙新增」的可复用判定方法与实测清单（四处落点归类）"
  - "三语言（dart/cpp/ets）分工职责表与真实符号证据"
  - "一次 flutter run 的跨层全景（≤10 节点）与 FLOW-02~10 覆盖段"
  - "版本对账：bin/internal/engine.ohos.version、engine.ohos.har.version、engine.version、根 version"
  - "构建脚本入口：engine/ohos、engine/ohos.bat、engine/scripts/ohos.gclient、ci/*.sh"
  - "框架侧差异面抽样（TargetPlatform.ohos 193 处）"
  - ".ci.yaml 与 .ci_ohos.yaml 的关系"
scope_out:
  - "任何单条流程的内部机制（由 FLOW-02~10 展开，本文只给 anchor_id）"
  - "上游 Flutter 框架本身的设计原理（widget/render/engine 通用机制）"
  - "Skia、Dart VM、鸿蒙系统头文件内部实现（本树不可得，见 unverifiable）"
entry_anchor: "OhosMain @ engine/src/flutter/shell/platform/ohos/ohos_main.h:17"
exit_anchor: "OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-MAP-TO-TOOL"
    from: "三语言边界地图：工具链只碰 Dart + 模板，构建外包给 hvigor"
    to:   "OhosBuilder @ packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32"
unverifiable:
  - "engine/src/flutter/skia 只有 BUILD.gn / flutter_defines.gni / modules 三个条目，无 Skia 源码，任何 Skia 内部行为不可读"
  - "engine/src/flutter/third_party/dart 目录不存在，Dart VM 内部（isolate/snapshot/GC）不可读"
  - "本树无 bin/cache，无引擎 out/ 构建产物；引擎 ABI、so 体积、gn args 实际取值均无法核对"
  - "鸿蒙系统头文件（如 napi/native_api.h、arkui/native_interface_accessibility.h、multimedia/image_framework/*）不在本树，cpp 侧 #include 的真实声明只能按调用面反推"
  - "任务简报所述「engine/ohos 是 0 文件空目录」在本 checkout 中不成立：engine/ohos 是 337 字节 bash 脚本（git 已跟踪），整个 engine/ 树下空目录数为 0；同名副本另见 engine/src/flutter/attachment/repos/bootstrap/ohos"
  - "bin/internal/engine.ohos.version / engine.ohos.har.version / engine.version 三个 SHA 在本仓 git 对象库中均可解析为 commit，但其对应的 engine 产物内容（zip/har/so）不在本树，无法校验产物与 SHA 的一致性"
  - "无鸿蒙 SDK 与真机接入（无 DevEco / hdc server / 签名配置），hvigor 与 hdc 的真实执行结果、HAP 产物结构均无法验证"
  - "ci/ 的真实运行环境（OBS 云 archive、CIPD、gitcode 远端）不可达，CI 脚本只能做静态阅读"
  - "根目录 version 文件在本 checkout 中不存在（被 .gitignore:62 忽略），版本串 3.35.7+ohos-1.0.7-13-gcf811c87cd6 来自 git describe 而非文件内容"
  - "ohos_color_space.h 注释要求与 native_color_space_manager.h 保持数值同步，该头文件不在本树，映射正确性无法验证"
open_questions:
  - "bin/internal/engine.ohos.har.version 的 SHA 由谁、在何时写入？本树内没有任何脚本写这个文件，只有 ci/scripts/{publish,upload_to_cloud,check_build_mode,record_flutter_commit_id,restore_engine_mtimes}.sh 读它；写入方应在 engine 侧的 har 打包流程中，本树不可见。"
  - "三个 .version SHA 与 engine 分支的对应关系无法在本树确认，它们指向的是被 gclient 同步进来的上游 engine 历史，需与远端产物库对账。"
  - "ArkTS 侧 OhosTouchProcessor.ets 的 PointerChange / PointerDeviceKind 枚举（:33 / :49）与 cpp 侧 PointerData::Change（由 ohos_touch_processor.cpp:115 getPointerChangeForAction 生成）是两份手写常量表，是否存在运行时或 CI 的一致性校验，未找到证据。"
  - "engine/src/flutter/attachment/ 是独立注入目录（首次提交为「调整编译脚本的位置」），engine/ohos 依赖其中的 scripts/ohos.py；该目录与 engine 源码的版本配套约定没有文档。"
  - "packages/flutter_tools/templates/module/ohos 没有 .tmpl 后缀，而 app/plugin/plugin_ffi 三处都是 ohos.tmpl；project.dart:1334 用显式路径 _overwriteFromTemplate 引用它，绕过了 template.dart:277 的 startsWith('ohos.tmpl') 过滤。这是有意设计还是历史遗留，需模板维护者确认。"
  - "dev/bots/ohos_platform_config.dart 用 skippedShards/skippedIntegrationTests 白名单方式与上游 .ci.yaml 的 450 个 target 对齐，上游新增 shard 时的同步责任与检查机制未见。"
  - "ci/scripts/runner.py 的 stage 列表（prepare/compile/test/integration_gate/daily_*/customer/mac_*/windows_build）与 .ci_ohos.yaml 的 11 组 step 列表是否严格 1:1，未逐条核对（runner.py 另有 runIf 增量逻辑与 work_dir_levels 路径重写）。"
  - "engine/ohos 经 ohos.py 同时产出 local-engine 与 local-host-engine，但 --local-engine-host 的解析路径未在本文核实，属 FLOW-02 范围。"
---

## 1. 一句话总览

这是一个把「Flutter 官方 3.35.7 的 SDK（`packages/`）+ 引擎（`engine/src/flutter/`）+ 一套自建 CI（`ci/` + `.ci_ohos.yaml`）」放进同一个 git 仓的**单仓三合一**工程：上游代码原样保留（连 `.ci.yaml` 的 450 个 target 都一字未改，`grep -ci ohos .ci.yaml` 结果为 0），鸿蒙新增的内容只从四个落点长出来 —— 工具链 `packages/flutter_tools/lib/src/ohos/`、宿主层 `engine/src/flutter/shell/platform/ohos/`、`dart:ui` 侧的 `engine/src/flutter/lib/ui/painting/ohos_*`、以及工程模板 `packages/flutter_tools/templates/*/ohos*`；此外还有一层**被就地打了补丁的上游文件**（典型是 `TargetPlatform` 枚举新增 4 个值后扩散出的 193 处引用）。读懂这个「四落点 + 一层补丁」的形状，就拿到了后续 9 条流程的寻址地图。本文的入口是 NAPI 层声明头里的引擎单例 `OhosMain`（[#1]），出口是工具链把「鸿蒙」登记为一门平台的 `OhosWorkflow`（[#21]）。

## 2. 时序图

下图是「`flutter run` 一个鸿蒙应用」的跨语言主干，只保留各流程的接缝；括号后缀标语言（`dart` / `ets` / `cpp`）。

```mermaid
sequenceDiagram
    autonumber
    participant Dev as 开发者
    participant Tool as flutter_tools (dart)
    participant Ext as hvigor / hdc (外部工具)
    participant Ark as FlutterAbility + FlutterNapi (ets)
    participant Napi as library_loader + PlatformViewOHOSNapi (cpp)
    participant Shell as OHOSShellHolder (cpp)

    Dev->>Tool: flutter run（bin/flutter）
    Tool->>Tool: OhosWorkflow.appliesToHostPlatform（dart）
    Tool->>Ext: OhosHvigorBuilder.buildHap → assembleHap（dart）
    Ext-->>Tool: app.hap
    Tool->>Ext: OhosDevice.installApp → startApp（dart）
    Ext-->>Ark: 拉起 UIAbility
    Ark->>Napi: FlutterNapi.init → flutter.nativeInit（ets→cpp）
    Napi->>Napi: OhosMain::NativeInit → OhosMain::Init（cpp）
    Napi->>Shell: new OHOSShellHolder(settings)（cpp）
    Shell->>Shell: PlatformViewOHOS / OHOSSurface / VsyncWaiterOHOS（cpp）
    Ark->>Napi: attachToNative → flutter.nativeAttach（ets→cpp）
    Napi-->>Ark: shellHolderId（cpp→ets）
    Ark->>Napi: XComponent onLoad → SetNativeXComponent（ets→cpp）
    Shell-->>Ark: first frame callback（cpp→ets）
```

三处**跨语言跳变**是整条流水线的关键缝：`FlutterNapi.init`（[#49]）→ `nativeInit`（[#5] 注册、[#3] 实现）、`attachToNative` → `nativeAttach`（[#10]，拿到 `shellHolderId`，把 ArkTS 对象句柄交给 cpp）、`XComponent.onLoad` → `SetNativeXComponent`（由 [#12] `XComponentAdapter` 承接、经 [#13] `XComponentAdapter::Export` 导出为 NAPI 模块，ArkTS 组件把原生窗口交给 cpp）。任何一层改签名，另一侧会静默失败（NAPI 是运行时按名字查表，编译期不报错）。

## 3. 分阶段正文

### 阶段 0：先把「仓库形状」看清

**做什么**：认清顶层每个目录是谁的地盘 —— 哪些是上游原封不动搬来的，哪些是鸿蒙自己加的。

| 顶层条目 | 归属 | 职责 | 判定依据 |
|---|---|---|---|
| `bin/` | 上游为主 + 鸿蒙补丁 | `flutter` / `dart` 启动脚本；`bin/internal/*.version` 钉引擎与产物版本 | 目录结构 100% 上游；`bin/internal/engine.ohos.version`、`engine.ohos.har.version` 是新增文件（见 [#41]、[#34]） |
| `engine/` | **鸿蒙新增的外壳** + 上游 engine 树 | 外壳：`engine/ohos`（337 B 脚本）、`engine/ohos.bat`、`engine/scripts/ohos.gclient`、`engine/setup.sh`；内核：`engine/src/flutter/` 即上游 engine 目录树，其内另有 6 个含 ohos 的支撑目录（见阶段 A 补充行，gn 开关为 [#65]） | 上游 `flutter/flutter` 仓**没有** `engine/ohos` 这个文件；`engine/src/build/config/ohos/` 也是新增 |
| `packages/` | 上游为主 + 鸿蒙补丁 | 10 个 Dart 包（`flutter`、`flutter_tools`、`flutter_test`……）；`lib/src/ohos/` 是新增目录 | 12 个 `.dart` / 3661 行全部新增（[#21]~[#32]） |
| `ci/` | **鸿蒙新增** | 自建 CI：4 个根脚本（[#43] 是其中三个的公共转发目标）+ `ci/scripts/`（直接 37 个 `.sh/.py`，递归 66 个）+ `ci/resources/` | 文件头为 `LICENSE_HW`（Huawei），上游 CI 走 `.ci.yaml` + `dev/bots/test.dart` |
| `dev/` | 上游为主 + 鸿蒙补丁 | 上游开发/测试基建（`bots/`、`integration_tests/`、`benchmarks/`、`devicelab/`）；鸿蒙追加 26 个 `*/ohos` 子工程与 `dev/bots/ohos_platform_config.dart`（[#52]） | `ohos_platform_config.dart` 头为 `LICENSE_HW`，被 `analyze.dart` / `test.dart` import |
| `examples/` | 上游为主 + 鸿蒙补丁 | 示例应用，7 个带 `ohos/`（`flutter_view`、`hello_world`、`image_list`、`layers`、`platform_channel`、`platform_view`、`texture`） | 上游同名目录只有 `android/` `ios/` 等 |
| `.ci_ohos.yaml` | **鸿蒙新增** | 鸿蒙 CI 的 step 清单（430 行 / 16 498 B / 55 个 `name:`），由 `ci/scripts/runner.py`（[#43]）读取 | `.ci.yaml` 中 `ohos` 出现次数 = **0** |
| `.ci.yaml` | 纯上游 | LUCI/cocoon 的 target 清单（7104 行 / 211 512 B / 450 个 target） | 零处 ohos，鸿蒙不动它，改用 [#52] 做 shard 差集 |
| `DEPS_ohos` | **鸿蒙新增** | gclient 依赖清单（38 619 B，与上游 `DEPS` 同量级），被 `ohos.gclient` 引用，也被 [#45] 的增量构建判定读取 | 含 `ohos_git` 变量与 `libcxx_ohos`/`libcxxabi_ohos` 等条目 |
| `CHANGELOG_OHOS.md`、`release-notes/`(12 份)、`LICENSE_HW`、`LICENSE_KHZG`、`OAT.xml` | **鸿蒙新增** | 鸿蒙发版说明与合规文件 | 文件名/头信息 |
| `app_build/`、`buildtools/`、`agent-artifacts/`、`.agents/` | 混合/工具 | `app_build/` 是鸿蒙的 dill 构建脚本集；`buildtools/` 只有 README（骨架）；`.agents/` 是仓库内的 AI 规则与技能 | 与运行时不构成调用链，本文不展开 |

**关键锚点**：[#41] `ENGINE_OHOS_VERSION`（[`bin/internal/update_engine_version.sh:85`](../../../flutter_ohos/bin/internal/update_engine_version.sh#L85)）、[#45] `DEPS_ohos`（[`ci/scripts/check_build_mode.sh:81`](../../../flutter_ohos/ci/scripts/check_build_mode.sh#L81)）、[#46] `target_branch`（`.ci_ohos.yaml:12`）。

**为什么这么设计**：把 engine 直接合进 SDK 仓（`engine/src/flutter/`），开发者 `flutter build hap --local-engine=...` 时不需要另一个 checkout；代价是这个仓同时承担两种发布节奏（框架 tag 与引擎 SHA），于是不得不同时钉三个 `.version` 文件（见阶段 D）。

**常见误解**：
- ❌「`engine/` 是鸿蒙加的引擎目录」。事实：`engine/` 是上游单仓化后的 engine 落点，鸿蒙只在外壳上加了 `engine/ohos`、`engine/ohos.bat`、`engine/scripts/ohos.gclient`、`engine/setup.sh` 和 `engine/src/build/config/ohos/`。
- ❌「`.ci_ohos.yaml` 是 `.ci.yaml` 的分支/子集」。两者**互不引用**：前者给自建 `runner.py` 用（`script:` 直连 `ci/scripts/*.sh`），后者给上游 LUCI 用（`shard:` 交给 `dev/bots/test.dart`）。
- ❌「`engine/ohos` 是目录」。它是 **337 字节的 bash 脚本**，`engine/ohos.bat` 是它的 Windows 版，两者都只是一行转发到 `src/flutter/attachment/scripts/ohos.py`；CI 侧由 [#44] 调它。

### 阶段 A：判定「上游同构」还是「鸿蒙新增」—— 四条可复用方法

**做什么**：给出可重复执行的判定流程，而不是靠肉眼认「ohos」字样。

**方法 1（最强）：路径指纹。**
鸿蒙新增代码的路径必然命中以下之一：目录名 `ohos`/`ohos_*`，或文件名 `*_ohos.*`。反向也成立 —— 记为「四处落点」。例外需要单独处理：**上游文件被就地打补丁**的情况路径里没有 ohos（见方法 4）。

**方法 2：`git log --diff-filter=A` 看首个提交的作者域与日期。**
- 鸿蒙新增文件的**首个提交**落在两个窗口：2023-09-13（`xuchang@openvalley.net`，提交信息 `IssueNo: #I80QTO OpenHarmony兼容适配 ... 新增 shell/platform/ohos`）或 2024-08-07（`harmonycommando`，提交信息 `Adaptation of Flutter 3.22 for the OHOS platform`）。
- 上游文件的首个提交是 2013–2019 的 Google/GitHub 作者（例：`semantics.dart` 首提交 2017-11-02 `amirh@users.noreply.github.com`）。
- 作者域的粗分（`engine/src/flutter/shell/platform/ohos/` 最近 200 次提交）：`noreply.gitcode.com` 65、`h-partners.com` 43、`qq.com` 28、`huawei.com` 27、`hoperun.com` 27、`163.com` 8。**注意**：华为域也可能改上游文件，所以作者域只能证「近期谁动过」，不能证「文件属谁」。

**方法 3：上游是否存在同名兄弟目录。**
`engine/src/flutter/shell/platform/` 下有 `android/` `darwin/` `fuchsia/` `glfw/` `linux/` `windows/` `embeddings/` `common/` 与 `ohos/`；`packages/flutter_tools/lib/src/` 下有 `android/` `ios/` `ohos/`。若一个 `ohos` 目录在上游能找到**结构对应骨架**（如 `ohos_context_gl_skia` ↔ `android_context_gl_skia`、`ohos_image_generator` ↔ `android_image_generator`），说明它是「照着既有平台实现的移植」，不是新架构。

**方法 4（补丁层）：`git log -S <符号>` 看是谁把这个平台特有的符号塞进上游文件。**
例：`git log -S "TargetPlatform.ohos" -- packages/flutter/lib/src/semantics/semantics.dart` 只返回一条 `zhaohang14@huawei.com`（2025-02-24，「Avoid sortedWithinKnot temporarily」）。这条命令能精确区分「上游原有逻辑」与「鸿蒙为绕过某平台缺陷插入的分支」——这是**最容易误判的一类**：文件是上游的，行是鸿蒙加的。

**实测清单（按四处落点归类）**

| 落点 | 规模 | 内容要点 | 是否上游同构 |
|---|---|---|---|
| 落点一：`packages/flutter_tools/lib/src/ohos/` | 12 `.dart` / 3661 行 | `ohos_sdk.dart`(411，[#25] `HarmonySdk`) `hvigor.dart`(767，[#23] `OhosHvigorBuilder`) `ohos_builder.dart`(619，[#22] `OhosBuilder`) `ohos_device.dart`(774，[#26] `OhosDevice`) `application_package.dart`(306) `hvigor_utils.dart`(220) `ohos_plugins_manager.dart`(219) `ohos_doctor.dart`(129) `ohos_device_discovery.dart`(121，[#27] `OhosDevices`) `hdc_server.dart`(49) `ohos_workflow.dart`(33，[#21] `OhosWorkflow`) `build_env.dart`(13) | 否，纯新增。对照 `lib/src/android/` 25 个 `.dart`：鸿蒙工具层**更薄**，因为构建全权交给 hvigor |
| 落点二：`engine/src/flutter/shell/platform/ohos/` | 426 个受版本控制文件；`.cpp` 36 个 16 263 行 + `.h` 43 个 4 103 行 = **20 366 行**（另有 `ohos_logger.c` 30 行）；`.ets` 137 个 / **31 729 行**（不含 `ohosTest/`） | 子目录 `napi/`（NAPI 方法表 1 个 cpp 3605 行，[#9] `PlatformViewOHOSNapi`）、`accessibility/`（语义桥 4 个，[#18] `SemanticsBridge`）、`surface/`（原生窗口/快照/surface 4 个，[#15] `OHOSSurface`）、`context/`、`config/`、`flutter_embedding/`（ArkTS HAR 工程：`entry/`+`flutter/`+`flutter_native/`）、`test_stubs/`、`testing/`；构建入口是 [#6] `flutter_ohos_sources` | 否，但**强同构**：子目录划分对应 `platform/android/` 的 `context/ surface/ accessibility/ io/` |
| 落点三：`engine/src/flutter/lib/ui/painting/ohos_*` | **只有 1 个文件** `ohos_color_space.h`（79 行，[#20]） | 把 ArkUI 的 `native_color_space_manager` 数值（AdobeRGB=1、DciP3=2、DisplayP3=3、BT2020HLG=9、BT2020PQ=10、P3HLG=11、P3PQ=12、LinearP3=23、LinearBT2020=25 ……）映射成 `impeller::TextureColorSpace` | 否。`lib/ui/painting/` 下**没有** `android_*` / `ios_*` 同类文件，这是 OHOS 独有的「色彩空间在 dart:ui 里做常量对齐」做法 |
| 落点四：`packages/flutter_tools/templates/*/ohos*` | 4 处：`app/ohos.tmpl`（33 文件 / 264 K）、`module/ohos`（41 文件 / 328 K，**无 .tmpl 后缀**，内含 `host_app_common/` `host_config/` `hvigor_plugin/` `module_library/`）、`plugin/ohos.tmpl`（7 文件 / 52 K）、`plugin_ffi/ohos.tmpl`（6 文件 / 36 K） | 生成 DevEco 工程骨架：`build-profile.json5`、`oh-package.json5`、`hvigorfile.ts`、`module.json5`、`EntryAbility.ets`、`Index.ets`、`include_flutter.ts`（注入 `flutter-hvigor-plugin`）；生成开关见 [#36] `includeOhos` 与 [#37] `ohos.tmpl` 过滤，module 模板的引用点见 [#38] `host_app_common` | 否。对应上游 `app/android.tmpl` `app/ios.tmpl` 等 |
| 落点外的补充：**另有 6 个含 ohos 的目录**（简报未列，但确实是鸿蒙新增） | `fml/platform/ohos` 25 文件（动态库加载、hiappevent、hisysevent、watchdog）、`build/config/ohos` 5 文件（gn 配置，[#65]）、`build/ohos` 2 文件、`testing/ohos` 44 文件（unittest_ohos 工程）、`impeller/renderer/backend/vulkan/ohos` 3 文件（`ohb_texture_source_vk`）、`attachment/` 25 文件（编译脚本注入目录，`engine/ohos` 依赖它） | 这些都是「支撑四处落点」的基础设施：fml 提供平台抽象、build/config 提供 gn、impeller 提供 Vulkan 纹理源、attachment 提供编译脚本 | 全部为鸿蒙新增（首个提交 2023-09-13 或 2024-06-22） |
| 第五类（不计入四处落点）：**被补丁的上游文件** | `packages/flutter/lib/src` 中 `TargetPlatform.ohos` 出现 **193 次 / 79 个文件**（该目录共 669 个 `.dart`），`git log -S` 命中 28 个提交；`packages/flutter_tools/lib` 中（不含 `src/ohos/`）高频为 `build_info.dart`(72，[#30])、`build_system/targets/ohos.dart`(57，[#35])、`flutter_cache.dart`(50，[#33]/[#34])、`project.dart`(48，[#38])、`artifacts.dart`(30)、`cache.dart`(23，[#31]/[#32])、`context_runner.dart`(14，[#29])、`version.dart`(13，[#39]/[#40]) | 框架里唯一以 ohos 命名的文件是 `packages/flutter/lib/src/services/raw_keyboard_ohos.dart` | 文件属上游、行属鸿蒙。**必须用方法 4 才能判定** |

**关键锚点**：[#28] `flutterOhosFeature`（[`features.dart:144`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L144)）、[#29] `OhosWorkflow:`（[`context_runner.dart:160`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L160)）、[#30] `TargetPlatform`（[`build_info.dart:643`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L643)）、[#39] `ohosTagPattern`（[`version.dart:1061`](../../../flutter_ohos/packages/flutter_tools/lib/src/version.dart#L1061)）。

**为什么这么设计**：忽然新增一个平台枚举值，Dart 的穷尽 `switch` 会**编译期报错**，这反而是好事 —— 编译器把「所有需要决策的地方」全指出来了，于是 193 处修改是被 `TargetPlatform` 枚举驱动的、而非随意撒的。这也解释了为什么 OHOS 分支 rebase 成本高：每合一次上游，这 193 处都要重新对齐。

**常见误解**：
- ❌「路径里有 ohos 才是鸿蒙代码」。反例：[`build_info.dart:663`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L663) 的 `ohos, ohos_arm, ohos_arm64, ohos_x64` 四行是鸿蒙加的，但文件是上游的。
- ❌「版权头写着 The Flutter Authors 就是上游代码」。落点二里三种头并存：`LICENSE_KHZG` 133 个、`LICENSE_HW` 98 个、`The Flutter Authors` 119 个。第三种只说明「沿用了 Apache 头」，不能作为归属判据；**唯一可靠的是方法 2/4 的 git 证据**。
- ❌「`TargetPlatform.ohos` 193 处说明鸿蒙大改了框架」。多数是 `switch` 里加一个 `case` 后透传，语义改动集中在少数文件（见阶段 F）。

### 阶段 B：三语言分工职责表

**做什么**：把「谁能做什么、谁绝对不能做什么」定死，避免后续流程把边界搞混。

| 层 | 语言 | 谁写 | 负责什么 | 不能做什么 |
|---|---|---|---|---|
| **应用/宿主层** | `ets`（ArkTS） | 鸿蒙应用开发者；`flutter_ohos` embedding 维护者 | `UIAbility` 生命周期（[#50]）、`XComponent(TEXTURE)` 承载（[#51]）、`FlutterPlugin` 注册、`@ohos.*` 系统 API（窗口/键盘/无障碍/剪贴板）、触摸采集与指针包拼装 | 不能直接创建 Shell / 不能碰 GPU 与 Skia / 不能决定一帧何时开始；所有能力必须经 `FlutterNapi`（[#48]）暴露的 NAPI 方法 |
| **引擎宿主层** | `cpp` | 引擎（embedder）维护者 | NAPI 方法表与参数编解码（[#4]/[#5]）、`OhosMain` 设置解析（[#2]）、`OHOSShellHolder` 创建 Shell（[#7]）、`OHOSSurface`/EGL/Vulkan（[#15]）、`VsyncWaiterOHOS`（[#16]）、输入指针编码（[#14]）、语义桥（[#18]）、外部纹理（[#19]） | 不能持有 ArkTS 组件树、不能直接调 `@ohos.*`（只能回调 ArkTS 侧函数）、不能假设有 JVM/JNI |
| **工具与框架层** | `dart` | `flutter_tools` 维护者 + 框架维护者 | 命令路由（[#24]/[#26]）、SDK 探测（[#25]）、hvigor 调用（[#23]）、hdc 设备管理（[#27]）、artifact 下载与版本（[#31]/[#32]/[#33]/[#34]）、`TargetPlatform` 语义（[#30]）、widget/render 行为 | 不能跨进程直接渲染、不能跳过 hvigor 直接产 HAP、不能在设备上执行（只有宿主能） |

**为什么这么设计**：这是「最小改动嵌入」—— 鸿蒙把 `@ohos.*` 的能力全部留在 ets，引擎只认 NAPI 接口，于是引擎侧可以像 `android/` `darwin/` 一样保持「平台无关的 Shell + 平台相关的 embedder」结构。反过来说，**任何需要系统能力的特性都得先在 ets 侧包一层，再由 cpp 通过 NAPI 回调**，这是 OHOS 上做插件比 Android 多一道手续的根因。

**三个真实符号作为证明**

1. `ets` 的职责边界：[#48] `FlutterNapi`（`FlutterNapi.ets:58`）里第 7 行就是 `import flutter from 'libflutter.so'` —— ArkTS 通过**动态库导入**拿到全部原生方法，没有任何 `#include` 关系，签名错了只在运行时炸。它在 `init` 里调 `flutter.nativeInit(...)`（[#49]，`FlutterNapi.ets:135`）。
2. `cpp` 的职责边界：[#4] `Init`（[`library_loader.cpp:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L17)）用一张 `napi_property_descriptor desc[]` 表把约 30 个 `nativeXxx` 名字绑到 cpp 静态函数上，第一项就是 [#5] `nativeInit` → `flutter::OhosMain::NativeInit`（[`library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20)）。**这张表就是 ets↔cpp 的唯一契约**；方法集合类本身是 [#9] `PlatformViewOHOSNapi`。
3. `dart` 的职责边界：[#21] `OhosWorkflow`（[`ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)）只回答四个布尔问题（`appliesToHostPlatform` / `canListDevices` / `canLaunchDevices` / `canListEmulators`），其中 `appliesToHostPlatform => _featureFlags.isOhosEnabled`，而 `isOhosEnabled` 恒为 `true`（[#28] 定义的 `flutterOhosFeature`，[`features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30)）—— 也就是说「鸿蒙是一门平台」在工具层是**编译期常量**，不是运行时探测的；DI 注入点在 [#29]。

**常见误解**：
- ❌「ets 只是 UI 壳，逻辑都在 cpp」。相反：[#50] `FlutterAbility`（`FlutterAbility.ets:44`）持有 `delegate`，`onCreate` 里创建 delegate、`onAttach` context、设置字体缩放、注入 `UIAbilityContext`（`FlutterAbility.ets:95-102`），生命周期与插件装配全在 ets。
- ❌「dart 可以直接调 cpp」。dart 与 cpp 之间**没有直接调用**，只有 `MethodChannel` 字符串通道；`dart:ui` 侧唯一的 ohos 文件是 [#20] `ohos_color_space.h`（纯头文件常量映射），被 [`image_decoder_impeller.cc:19`](../../../flutter_ohos/engine/src/flutter/lib/ui/painting/image_decoder_impeller.cc#L19) include，与 ArkTS 无关。

### 阶段 C：一次 `flutter run` 横跨哪几层（≤10 节点全景）

**做什么**：把 FLOW-02~10 各自负责的段标在同一张图上。

```mermaid
flowchart LR
    N1["① bin/flutter<br/>flutter run (dart)"]
    N2["② OhosWorkflow / TargetPlatform.ohos<br/>(dart)"]
    N3["③ OhosHvigorBuilder.buildHap<br/>→ assembleHap (dart)"]
    N4["④ OhosDevice installApp/startApp<br/>hdc (dart)"]
    N5["⑤ FlutterAbility / XComponentStruct<br/>(ets)"]
    N6["⑥ FlutterNapi.init → nativeInit<br/>OhosMain::Init (ets→cpp)"]
    N7["⑦ OHOSShellHolder + PlatformViewOHOS<br/>(cpp)"]
    N8["⑧ VsyncWaiterOHOS / OHOSSurface<br/>(cpp)"]
    N9["⑨ 上屏 + PlatformMessageHandlerOHOS<br/>通道回流 (cpp↔ets↔dart)"]
    N1 --> N2 --> N3 --> N4 --> N5 --> N6 --> N7 --> N8 --> N9
```

| 段 | 覆盖流程 | 主要落点 |
|---|---|---|
| ①→② | FLOW-01（本文）、FLOW-02 | `bin/flutter`、[#28]、[#30]、[#21] |
| ②→③ | FLOW-02 | `lib/src/ohos/`（[#22]/[#23]/[#24]/[#25]）、[#35] |
| ③→④ | FLOW-03 | [#26]、[#27]、`hdc_server.dart` |
| ⑤ | FLOW-05 | `flutter_embedding/**`（137 个 ets），[#48]/[#50]/[#51] |
| ⑥→⑦ | FLOW-04 | [#1]/[#2]/[#3]/[#5]、[#9]、[#7]、[#8] |
| ⑦→⑧ | FLOW-06（Surface）、FLOW-07（Vsync） | [#15]、[#16]、[#17] |
| ⑧→⑨ | FLOW-08（输入）、FLOW-09（通道/纹理） | [#14]、[#11]、[#19] |
| 横向 | FLOW-10 | `accessibility/`（[#18]）+ [#52]/[#53] + `ci/` |

**关键锚点**：[#26] `OhosDevice`（[`ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29)）、[#24] `assembleHap`（[`hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138)）、[#7] `OHOSShellHolder`（[`ohos_shell_holder.h:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L37)）、[#8] `PlatformViewOHOS`（[`platform_view_ohos.h:58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L58)）、[#15] `OHOSSurface`（[`surface/ohos_surface.h:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h#L23)）、[#16] `VsyncWaiterOHOS`（[`vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20)）。

**为什么这么设计**：`build` 与 `run` 在工具层是**同一个构建函数**被两处调用 —— 显式命令 `build hap` 与 `run` 里的隐式构建（[`ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262) 调 `ohosBuilder?.buildHap`）。这样保证「命令行能编出来的，run 一定编得出来」，避免出现 Android 上常见的两套构建路径分叉。

**常见误解**：
- ❌「`flutter run` 会自己 hdc install」。安装确实在 [#26]，但**构建由 hvigor 完成**（[#24] 与实现类 [#23]），工具只是拼参数、读退出码、把 `errorCode != 0` 转成 `throwToolExit('assembleHap error! please check log.')`（[`ohos_builder.dart:374`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L374)）。
- ❌「ets 侧启动引擎」。ets 只是**调用** `nativeInit`；真正的 Settings 解析、`OhosMain` 单例、渲染 API 决策（`kSoftware`/`kOpenGLES`/`kImpellerVulkan`）全在 [#2] `OhosMain::Init` 里完成，并在 Impeller 与 software rendering 冲突时 `FML_CHECK` 直接崩。

### 阶段 D：版本对账 —— 四个文件、三条链路

**做什么**：搞清「这个 checkout 到底是什么版本」，以及 4 个版本载体各自被谁读。

| 文件 | 当前值 | 谁读它 | 语义 |
|---|---|---|---|
| `bin/internal/engine.ohos.version` | `447a12ed763386db2f1a036b7d807b681bc633b5` | [`bin/internal/update_engine_version.sh:85`](../../../flutter_ohos/bin/internal/update_engine_version.sh#L85)（[#41]）→ 写 `bin/cache/engine.ohos.stamp`（[#42]）；[`update_dart_sdk.sh:27`](../../../flutter_ohos/bin/internal/update_dart_sdk.sh#L27) 再读 stamp 拼下载 URL | **鸿蒙 SDK/artifact 的引擎 SHA**：决定 `sky_engine.zip`、`flutter_patched_sdk*.zip`、`dart-sdk` 从哪个目录下载 |
| `bin/internal/engine.ohos.har.version` | `3605dc51e4a37064c77b7c71371df36b03c49e94` | Dart 侧仅 [#34]（[`flutter_cache.dart:599`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L599)）；CI 侧 `ci/scripts/{publish,upload_to_cloud,check_build_mode,record_flutter_commit_id,restore_engine_mtimes}.sh` | **HAR 产物的引擎 SHA**：[#33] `OHOSInternalBuildArtifacts`（[`flutter_cache.dart:578`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L578)）用它下载 `ohos-internal-build-artifacts`，即 `flutter.har` / `flutter_embedding_*.har` |
| `bin/internal/engine.version` | `035316565ad77281a75305515e4682e6c4c6f7ca` | [`update_engine_version.sh:53-54`](../../../flutter_ohos/bin/internal/update_engine_version.sh#L53-L54) → `bin/cache/engine.stamp` | **上游引擎 SHA**（纯上游机制，`.gitignore:42` 说明它默认不入版本控制，可 force add 钉死） |
| `version`（仓库根） | **本 checkout 不存在** | `.gitignore:62` 忽略；[#40] `legacyVersionFile`（[`version.dart:695`](../../../flutter_ohos/packages/flutter_tools/lib/src/version.dart#L695)）在需要时懒生成 | **人类可读版本串**。`3.35.7+ohos-1.0.7-13-gcf811c87cd6` 来自 `git describe`，由 [#39] `ohosTagPattern`（`^\d+\.\d+\.\d+(?:-ohos|\+ohos)(-\d+\.\d+\.\d+)?(-[a-zA-Z0-9.]+)?$`）识别 `+ohos` 标签 |

三条链路：

1. **Dart SDK / 引擎 artifact 链**：`engine.ohos.version` → `bin/cache/engine.ohos.stamp`（[#42]）→ `update_dart_sdk.sh` 拼 `$ohosStorageBaseUrl/flutter_infra_release/flutter/$ENGINE_OHOS_VERSION/`；Dart 侧 [#32] `getVersionFor`（[`cache.dart:707`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L707)）就是读 `bin/internal/engine.ohos.version`（`$artifactName.version`），[`cache.dart:1016`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L1016) 用它拼 `sky_engine.zip` 的 URL；`FlutterSdkOhos` 与 `OHOSGenSnapshotArtifacts`（对应 [#31] `ohosGenSnapshot`，[`cache.dart:78`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L78)）也共用这个 SHA。
2. **HAR 链**：`engine.ohos.har.version` → 只被 [#33] 用 [#34] `getVersionFor('engine.ohos.har')` 读；CI 发布/上传/回滚脚本也读它，用来判断「产物是否已存在、是否需要重建」。**没有任何 `bin/internal/update_*.sh` 处理它** —— 它是被 engine 侧写、被 SDK 侧读的单向钉。
3. **人类版本链**：`git describe` → [#39] → `frameworkVersion`；若需要落盘，才写根 `version`（[#40]）。

**关键锚点**：[#41]、[#42]、[#32]、[#33]、[#34]、[#39]、[#40]。

**为什么这么设计**：鸿蒙发版需要「框架版本」与「引擎能力」解耦 —— 一个 `3.35.7+ohos-1.0.7` 框架 tag 可能对应多个引擎 SHA（不同 HAR/so 产物），所以必须两个 SHA 并存。`engine.version` 保留给上游机制（bootstrap/roll），不动它才能继续和上游对账。

**常见误解**：
- ❌「根 `version` 文件里写着版本号」。本 checkout 没有这个文件；`ls` 看不到根 `version`，`git show HEAD:version` 会报「路径不在 HEAD 中」。版本串只能从 `git describe`（`3.35.7+ohos-1.0.7-13-gcf811c87cd6`，`release-candidate-branch.version` = `flutter-3.35-candidate.0`）或跑 `flutter --version` 生成。
- ❌「三个 SHA 是本仓的 commit」。它们都能被 `git cat-file -t` 解析成 `commit`，是因为上游 engine 历史被合进了本仓；但它们代表的是**engine 产物**，不是「这个 SDK 的提交」。
- ❌「改了 `engine.ohos.version` 就换了引擎」。还要配套 `engine.ohos.har.version`（HAR 产物）与 `--local-engine` / `--local-engine-host`（本地编译产物，见 `engine/README.md:77` 的示例），只改一个会出现「Dart SDK 与 so 不匹配」。

### 阶段 E：构建脚本入口 —— 三个入口、两种场景

**做什么**：区分「我要编引擎」和「我要跑 CI」。

| 入口 | 类型 | 场景 | 实际动作 |
|---|---|---|---|
| `engine/ohos`（337 B，bash） | 本地编引擎（Linux/macOS） | 在 `engine/` 目录下执行，产出 `engine/src/out/ohos_{release,profile,debug}_{arm64,x64,arm}/` | 一行转发：`python3 ./src/flutter/attachment/scripts/ohos.py "$@"`（`engine/ohos:9`）；`ohos.py` 提供 `-n/--name`、`-t/--type`、`-b/--branch`、`-g/--gn-extra-param`、`--ohos-cpu`、`--host-cpu`、`--unoptimized`、`--unuse-bisheng`、`--use-ccache` |
| `engine/ohos.bat` | 本地编引擎（Windows） | 同上 | `python3 .\src\flutter\attachment\scripts\ohos.py %*`（`engine/ohos.bat:8`） |
| `engine/scripts/ohos.gclient` | 引导代码同步 | 复制成**仓库根**的 `.gclient` 后跑 `gclient sync` | `deps_file: "DEPS_ohos"`（`ohos.gclient:6`），`url: https://gitcode.com/openharmony-tpc/flutter_flutter.git`（`:13`）；`DEPS_ohos` 会顺带执行 `ohos_setup`；CI 里 [#45] 靠它判断是否需要全量构建 |
| `engine/setup.sh` | 环境修补 | gclient sync 后修 `.vpython*` 符号链接 | 重写 vpython 软链、清 `~/.vpython-root` |
| `ci/prepare.sh` / `ci/compile.sh` / `ci/test.sh` | CI 单 stage | CI 三步（preCompile / compile / test） | 三个脚本骨架相同：定位 `ci/scripts/runner.py`（[#43]，[`ci/compile.sh:11`](../../../flutter_ohos/ci/compile.sh#L11)），检查 python3 + PyYAML，然后 `python3 runner.py <stage>` |
| `ci/ohos_ci_runner.sh` | CI 全 stage 入口 | 统一入口，11 个 stage：`prepare/compile/test/integration_gate/daily_integration/daily_memory/daily_perf/customer/mac_arm64_build/mac_x86_build/windows_build`（[`ci/ohos_ci_runner.sh:11`](../../../flutter_ohos/ci/ohos_ci_runner.sh#L11) 的 usage，`case` 分支如 `:44` 的 `STAGE="compilation"`） | `case "$STAGE"` 映射到 `runner.py` 的 stage 名 |
| `ci/scripts/runner.py`（[#43]） | CI 引擎 | 读 `.ci_ohos.yaml`（[#46]/[#47]）执行 step | `self.config_file = ... self.root_dir / '.ci_ohos.yaml'`（[`runner.py:32`](../../../flutter_ohos/ci/scripts/runner.py#L32)），`work_dir_levels: 2` 决定向上找仓库根的层数 |
| `ci/scripts/compile_engine.sh`（[#44]） | CI 编引擎 | daily/full 构建时调 engine 脚本 | `compile_engine` 函数里 `run_cmd "./ohos && ./ohos --ohos-cpu x64"`（[`compile_engine.sh:20`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L20)），把 `engine/ohos` 接进 CI |
| `ci/resources/` | CI 输入 | — | `cipd_manifest.txt`、`cipd_manifest.versions`、`.gclient`、`pubspec_ohos.yaml` |

**关键锚点**：[#43] `runner.py`（[`ci/compile.sh:11`](../../../flutter_ohos/ci/compile.sh#L11)）、[#44] `compile_engine`（[`ci/scripts/compile_engine.sh:9`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L9)）、[#45] `DEPS_ohos`（[`ci/scripts/check_build_mode.sh:81`](../../../flutter_ohos/ci/scripts/check_build_mode.sh#L81)）。

**为什么这么设计**：`engine/ohos` 与 `engine/ohos.bat` 只有一行，把全部复杂度沉到 `attachment/scripts/ohos.py`（这是**可独立更新的注入目录**，首次提交就是「调整编译脚本的位置」）。好处是编译脚本能随 engine 分支单独换代而不动 SDK；代价是 `engine/ohos` 本身不告诉你任何构建细节，CI 侧还得靠 [#44] 再包一层。

**常见误解**：
- ❌「`engine/ohos` 能用来编 App」。不能，它只编**引擎**；编 App 走 `flutter build hap`（内部 `--local-engine` 指向 `engine/src/out/...`）。
- ❌「`ci/*.sh` 是上游 CI 的一部分」。上游 CI 入口是 `.ci.yaml` + `dev/bots/test.dart`；`ci/` 是鸿蒙自建的**另一套**，通过 [#52] 与上游做 shard 差集。
- ❌「`ohos.gclient` 放在 `engine/scripts/` 就在 `engine/` 下用」。它要复制到**仓库根**（`flutter_flutter/`）再用，`name: "."` 指的就是仓库根。

### 阶段 F：框架侧差异面 —— `TargetPlatform.ohos` 抽样 3 处

**做什么**：193 处引用里，抽出 3 种**不同性质**的适配，说明「鸿蒙适配长什么样」。

- **抽样 1（无障碍：功能降级 + FIXME）** [`packages/flutter/lib/src/semantics/semantics.dart:4028`](../../../flutter_ohos/packages/flutter/lib/src/semantics/semantics.dart#L4028)：`case TargetPlatform.ohos:` 让 `horizontalGroups` 直接 `expand(...)` 而不调 `sortedWithinKnot()`，注释写着「OHOS 的无障碍服务按 `childrenInTraversalOrder` 的**逆序**选择组件，不支持按 `childrenInHitTestOrder` 命中」并带 `FIXME: Remove it when OHOS support childrenInHitTestOrder`。这是**平台能力缺失导致的算法降级**，也是唯一带明确「等平台修好就删」标记的适配。
- **抽样 2（文本编辑：光标/输入法行为）** [`packages/flutter/lib/src/rendering/editable.dart:758`](../../../flutter_ohos/packages/flutter/lib/src/rendering/editable.dart#L758)：`if (defaultTargetPlatform == TargetPlatform.ohos && cause == SelectionChangedCause.drag && value.composing.isValid && value.composing.isNormalized)` 后把选区夹到 composition 区间内。这是**输入法组合态与拖拽选区的交互差异**，属行为补丁，不是崩溃修复。
- **抽样 3（动画：与系统「翻译」能力联动）** [`packages/flutter/lib/src/animation/animation_controller.dart:970`](../../../flutter_ohos/packages/flutter/lib/src/animation/animation_controller.dart#L970)：在 `defaultTargetPlatform == TargetPlatform.ohos` 时调 `WidgetsBinding.instance.recordTranslateVelocity(...)`，把动画速度上报给系统的「翻译/转场」动效通道。这是**新增平台能力接入**，上游没有对应概念。

**为什么这么设计**：鸿蒙侧明显采取「**不改架构、只改分支点**」的策略：能用 `if (platform == ohos)` 补的绝不开子类，能透传的绝不分叉。这让上游 rebase 时冲突集中且可机械解决，但也意味着**平台差异散落在框架各处**，没有单一入口。

**常见误解**：
- ❌「193 处都是新增功能」。抽样 1 是降级、抽样 2 是修 bug、抽样 3 才是新增能力，三种混在一起，读代码时必须先看有没有 `FIXME`/注释说明动机。
- ❌「[`flex_overflow_strategy.dart:191`](../../../flutter_ohos/packages/flutter/lib/src/rendering/flex_overflow_strategy.dart#L191) 这种 `kReleaseMode && ... == TargetPlatform.ohos` 是 bug」。这是**只在 release 打开的鸿蒙特有布局策略**（`_kEnableFlexOverflow`），debug 下行为与上游一致 —— 这类「release-only 平台分支」是本仓最容易踩的坑：本地 debug 复现不出。

### 阶段 G：`.ci.yaml` 与 `.ci_ohos.yaml` 的关系

**做什么**：确认两套 CI 是**并存且互不引用**，鸿蒙靠「差集配置」而不是「改上游文件」来共存。

| 维度 | `.ci.yaml` | `.ci_ohos.yaml` |
|---|---|---|
| 大小 | 7104 行 / 211 512 B | 430 行 / 16 498 B |
| 顶层键 | `enabled_branches`、`platform_properties`、`targets` | 13 个：`work_dir_levels`、`target_branch`（[#46]）、`env_vars`、`publish_files`、`preparation_steps`（[#47]）、`compilation_steps`、`test_steps`、`integration_gate_steps`、`daily_integration_steps`、`daily_memory_steps`、`daily_perf_steps`、`customer_steps`、`windows_build_steps` |
| 条目数 | 450 个 target（上游 LUCI/cocoon） | 55 个 `name:`；其中 52 个 `script:` 直连 `ci/scripts/*.sh` |
| 执行者 | 上游 `dev/bots/test.dart`（`shard:` 语义） | 自建 [#43]（`script:` 语义，顺带支持 `runIf` 增量与 `required`） |
| 是否提及 ohos | **0 次**（`grep -ci ohos .ci.yaml` = 0） | 全部 |
| 与上游的关系 | 原样保留 | 用 [#52] 的 `skippedShards` / `skippedIntegrationTests` 做**减集**，并在 [#53] 里 `export OHOS_CI=true` 让 `test.dart` 走分支 |

**关键锚点**：[#46] `target_branch`（`.ci_ohos.yaml:12`，值 `oh-3.35.7-release`，用于 `runIf` 增量 diff）、[#47] `preparation_steps`（`.ci_ohos.yaml:92`）、[#52] `isOhosCi`（[`dev/bots/ohos_platform_config.dart:21`](../../../flutter_ohos/dev/bots/ohos_platform_config.dart#L21)）、[#53] `OHOS_CI`（[`ci/scripts/run_parallel_shards.sh:19`](../../../flutter_ohos/ci/scripts/run_parallel_shards.sh#L19)）。

**为什么这么设计**：上游 `.ci.yaml` 被 LUCI 直接消费，任何格式偏离都会让上游 rebase 冲突；因此鸿蒙**另起一个 YAML + 一个 runner**，只在 Dart 侧留一个 `ohos_platform_config.dart` 当「差集表」。这是本仓里「与上游共存」做法最干净的一处。

**常见误解**：
- ❌「鸿蒙 CI 是 `.ci.yaml` 的子集」。两套 step 模型不同（LUCI shard vs 顺序 script），不能互相转换。
- ❌「`ci/ohos_ci_runner.sh` 与 `ci/prepare.sh` 二选一」。前者是**统一入口**（11 个 stage），后三个是**单 stage 便捷脚本**（各自写死一个 stage 名）；CI 配置里实际调用的是 `ci/scripts/*.sh`（[#43] 与 [#44] 就是被它们调起来的）。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `OhosMain` | [`engine/src/flutter/shell/platform/ohos/ohos_main.h:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.h#L17) | cpp | NAPI 层声明头里的引擎单例类，本文 entry_anchor |
| 2 | `OhosMain::Init` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:88`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L88) | cpp | 解析 7 个 NAPI 参数、建 Settings、定渲染 API（software/GLES/ImpellerVulkan） |
| 3 | `OhosMain::NativeInit` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195) | cpp | `nativeInit` 的 cpp 实现入口，转调 `OhosMain::Init` |
| 4 | `Init` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:17`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L17) | cpp | 注册约 30 个 NAPI 方法的表函数，ets↔cpp 唯一契约 |
| 5 | `nativeInit` | [`engine/src/flutter/shell/platform/ohos/library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20) | cpp | NAPI 方法表第一项，绑定到 `OhosMain::NativeInit` |
| 6 | `flutter_ohos_sources` | [`engine/src/flutter/shell/platform/ohos/BUILD.gn:64`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/BUILD.gn#L64) | gn | 宿主层 source_set，ohos 平台全部 cpp 的构建入口 |
| 7 | `OHOSShellHolder` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L37) | cpp | 持有 Shell、ThreadHost、PlatformView、语义桥的宿主对象 |
| 8 | `PlatformViewOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.h:58`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.h#L58) | cpp | 引擎侧平台视图实现（Surface 生命周期、首帧回调） |
| 9 | `PlatformViewOHOSNapi` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.h#L37) | cpp | NAPI 方法集合类（3605 行 cpp 的声明头） |
| 10 | `nativeAttach` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610) | cpp | ets 对象句柄 → cpp，返回 shellHolderId，建立双向引用 |
| 11 | `nativeDispatchPlatformMessage` | [`engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L128) | cpp | 平台通道消息从 ets 进引擎的入口 |
| 12 | `XComponentAdapter` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116) | cpp | XComponent 原生适配单例（窗口、触摸、AttachEngine） |
| 13 | `XComponentAdapter::Export` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42) | cpp | 把 XComponent 适配器导出成 NAPI 模块 |
| 14 | `OhosTouchProcessor::ScaleTouchEventCoordinates` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L69) | cpp | 触摸坐标 DPI 缩放，cpp 侧指针包生成起点 |
| 15 | `OHOSSurface` | [`engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h#L23) | cpp | 渲染目标抽象（GL/软件/Vulkan 三种实现的上层） |
| 16 | `VsyncWaiterOHOS` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.h#L20) | cpp | 帧调度等待者，`AwaitVSync` 对应 [`vsync_waiter_ohos.cpp:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L99) |
| 17 | `OhosVsyncVotingMgr` | [`engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h:59`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_vsync_voting_mgr.h#L59) | cpp | vsync 投票管理器（多实例/刷新率切换） |
| 18 | `SemanticsBridge` | [`engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h:13`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/accessibility/ohos_semantics_bridge.h#L13) | cpp | 无障碍语义桥，把语义树交给 ArkUI |
| 19 | `OHOSImageGenerator` | [`engine/src/flutter/shell/platform/ohos/ohos_image_generator.h:29`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_image_generator.h#L29) | cpp | 用鸿蒙 `image_framework` 的 Pixelmap 解码图片（外部纹理/图像来源） |
| 20 | `OhosColorSpaceToTextureColorSpace` | [`engine/src/flutter/lib/ui/painting/ohos_color_space.h:68`](../../../flutter_ohos/engine/src/flutter/lib/ui/painting/ohos_color_space.h#L68) | cpp | ArkUI 色彩空间枚举 → Impeller TextureColorSpace，落点三唯一文件 |
| 21 | `OhosWorkflow` | [`packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12) | dart | 工具链侧「鸿蒙是一门平台」的登记点，本文 exit_anchor |
| 22 | `OhosBuilder` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) | dart | 构建抽象（`buildHap`/`buildHar`/`buildApp`/`buildHsp` 四种产物） |
| 23 | `OhosHvigorBuilder` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366) | dart | 带 hvigor 插件的构建实现（另一实现为旧版 `OhosDartBuilder`） |
| 24 | `assembleHap` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) | dart | 真正调 hvigorw 的 HAP 构建函数 |
| 25 | `HarmonySdk` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:74`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L74) | dart | 鸿蒙 SDK 抽象（`hdcPath`、`locateHarmonySdk`） |
| 26 | `OhosDevice` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29) | dart | 设备实现：安装、启动、端口转发 |
| 27 | `OhosDevices` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L18) | dart | 设备发现，注册进 [`flutter_device_manager.dart:70`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_device_manager.dart#L70) |
| 28 | `flutterOhosFeature` | [`packages/flutter_tools/lib/src/features.dart:144`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L144) | dart | 鸿蒙特性开关（`enable-ohos`，三渠道 enabledByDefault） |
| 29 | `OhosWorkflow:` | [`packages/flutter_tools/lib/src/context_runner.dart:160`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L160) | dart | DI 注册：把 `OhosWorkflow` 注入全局 context |
| 30 | `TargetPlatform` | [`packages/flutter_tools/lib/src/build_info.dart:643`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L643) | dart | 平台枚举；`:663-666` 新增 `ohos/ohos_arm/ohos_arm64/ohos_x64`，是 193 处扩散的源头 |
| 31 | `ohosGenSnapshot` | [`packages/flutter_tools/lib/src/cache.dart:78`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L78) | dart | 新增的 `DevelopmentArtifact`，标识鸿蒙 gen_snapshot 产物 |
| 32 | `getVersionFor` | [`packages/flutter_tools/lib/src/cache.dart:707`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L707) | dart | 读 `bin/internal/$artifactName.version` 的唯一函数 |
| 33 | `OHOSInternalBuildArtifacts` | [`packages/flutter_tools/lib/src/flutter_cache.dart:578`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L578) | dart | HAR/HSP 产物缓存项 |
| 34 | `engine.ohos.har` | [`packages/flutter_tools/lib/src/flutter_cache.dart:599`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L599) | dart | HAR 产物的版本键，指向 `engine.ohos.har.version` |
| 35 | `OhosAotBundle` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:60`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L60) | dart | flutter assemble 的 AOT 目标，把 so/manifest 拷进产物目录 |
| 36 | `includeOhos` | [`packages/flutter_tools/lib/src/commands/create.dart:401`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/create.dart#L401) | dart | `flutter create` 是否生成 ohos 工程的判定 |
| 37 | `ohos.tmpl` | [`packages/flutter_tools/lib/src/template.dart:277`](../../../flutter_ohos/packages/flutter_tools/lib/src/template.dart#L277) | dart | 模板渲染时按 `ohos.tmpl` 前缀过滤（未显式要求则不生成） |
| 38 | `host_app_common` | [`packages/flutter_tools/lib/src/project.dart:1334`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1334) | dart | module 工程用 `templates/module/ohos/host_app_common` 生成宿主 App |
| 39 | `ohosTagPattern` | [`packages/flutter_tools/lib/src/version.dart:1061`](../../../flutter_ohos/packages/flutter_tools/lib/src/version.dart#L1061) | dart | 识别 `x.y.z+ohos-...` 标签，决定框架版本串 |
| 40 | `legacyVersionFile` | [`packages/flutter_tools/lib/src/version.dart:695`](../../../flutter_ohos/packages/flutter_tools/lib/src/version.dart#L695) | dart | 根 `version` 文件的懒生成（本 checkout 中不存在该文件） |
| 41 | `ENGINE_OHOS_VERSION` | [`bin/internal/update_engine_version.sh:85`](../../../flutter_ohos/bin/internal/update_engine_version.sh#L85) | sh | 读 `engine.ohos.version` 到变量 |
| 42 | `engine.ohos.stamp` | [`bin/internal/update_engine_version.sh:87`](../../../flutter_ohos/bin/internal/update_engine_version.sh#L87) | sh | 写 `bin/cache/engine.ohos.stamp`，供 [`update_dart_sdk.sh:27`](../../../flutter_ohos/bin/internal/update_dart_sdk.sh#L27) 读 |
| 43 | `runner.py` | [`ci/compile.sh:11`](../../../flutter_ohos/ci/compile.sh#L11) | sh | CI 单 stage 脚本转发到的 Python runner，也是 `.ci_ohos.yaml` 的执行者 |
| 44 | `compile_engine` | [`ci/scripts/compile_engine.sh:9`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L9) | sh | CI 侧编引擎入口，内部调 `./ohos`（[`compile_engine.sh:20`](../../../flutter_ohos/ci/scripts/compile_engine.sh#L20)） |
| 45 | `DEPS_ohos` | [`ci/scripts/check_build_mode.sh:81`](../../../flutter_ohos/ci/scripts/check_build_mode.sh#L81) | sh | 增量/全量构建判定：`DEPS` 或 `DEPS_ohos` 变动即全量 |
| 46 | `target_branch` | `.ci_ohos.yaml:12` | yaml | 增量 diff 的基准分支 `oh-3.35.7-release` |
| 47 | `preparation_steps` | `.ci_ohos.yaml:92` | yaml | 11 组 stage step 列表的第一组 |
| 48 | `FlutterNapi` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:58` | ets | ets↔cpp 桥的核心类，第 7 行 `import flutter from 'libflutter.so'` |
| 49 | `nativeInit` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:135` | ets | ets 侧发起引擎初始化的调用点 |
| 50 | `FlutterAbility` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:44` | ets | `UIAbility` + `Host` 实现，ArkTS 宿主生命周期根 |
| 51 | `XComponentStruct` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/component/XComponentStruct.ets:17` | ets | 承载渲染的 `@Component`（`XComponent(TEXTURE)`，`build()` 在 :28） |
| 52 | `isOhosCi` | [`dev/bots/ohos_platform_config.dart:21`](../../../flutter_ohos/dev/bots/ohos_platform_config.dart#L21) | dart | 用 `OHOS_CI` 环境变量区分是否跑在鸿蒙 CI 上 |
| 53 | `OHOS_CI` | [`ci/scripts/run_parallel_shards.sh:19`](../../../flutter_ohos/ci/scripts/run_parallel_shards.sh#L19) | sh | 分片测试导出 `OHOS_CI=true`，让 `test.dart` 走差集分支 |
| 54 | `OhosTouchProcessor` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/OhosTouchProcessor.ets:14` | ets | ArkTS 侧触摸处理器（`onTouchEvent` 在 `:25`），与 cpp 侧同名类构成一对 |
| 55 | `installApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391) | dart | 设备安装入口，`H-BUILD-TO-DEPLOY` 的接点 |
| 56 | `OHOSRenderingAPI` | [`engine/src/flutter/shell/platform/ohos/ohos_main.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156) | cpp | 渲染后端三选一分支（`:156-169`），`H-INIT-TO-RENDER` 的接点 |
| 57 | `OHOSShellHolder::Spawn` | [`engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) | cpp | 创建 Shell 并注入 TaskRunners/vsync waiter，`H-INIT-TO-VSYNC` 的接点 |
| 58 | `PlatformMessageHandlerOHOS` | [`engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) | cpp | 平台消息处理器，`H-INIT-TO-CHANNEL` 的接点 |
| 59 | `OnSurfaceCreated` | [`engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:48`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L48) | cpp | ArkTS `XComponent` 交出 `OH_NativeXComponent*` 与 window，`H-ARKTS-TO-SURFACE` 的接点 |
| 60 | `HandleTouchEvent` | [`engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L30) | cpp | cpp 侧触摸入口，`H-ARKTS-TO-INPUT` 的接点 |
| 61 | `VsyncWaiterOHOS::AwaitVSync` | [`engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L99) | cpp | 一帧开始的时间基准，`H-VSYNC-TO-INPUT` 的接点 |
| 62 | `OHOSExternalTextureGL` | [`engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) | cpp | GL 外部纹理实现，`H-RENDER-TO-TEXTURE` 的接点 |
| 63 | `PlatformViewOHOS::NotifyCreate` | [`engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) | cpp | 原生 window 交给 PlatformView 建 surface，`H-SURFACE-TO-PLATFORMVIEW` 的接点 |
| 64 | `init` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117` | ets | `FlutterNapi.init` 方法声明处（调用 `nativeInit` 在 `:135`），`H-INIT-TO-ARKTS` 的接点 |
| 65 | `is_ohos` | [`engine/src/build/config/BUILDCONFIG.gn:281`](../../../flutter_ohos/engine/src/build/config/BUILDCONFIG.gn#L281) | gn | `current_os == "ohos"` 分支（`:274`）把 `is_ohos` 置 true，落点外补充目录的 gn 开关 |

## 5. 三语言边界说明

OHOS 是本仓里**唯一跨三种语言**的平台（Android 是 dart+java+cpp，iOS 是 dart+objc++，OHOS 是 dart+ets+cpp）。因此「成对给锚点」这件事在 OHOS 上不是形式，而是唯一能验证接缝的方式。

**成对锚点（ets ↔ cpp），每一对都是一次真实的跨语言调用**

| 语义 | ets 侧 | cpp 侧 | 接缝性质 |
|---|---|---|---|
| 初始化引擎 | [#48] `FlutterNapi`（类在 `FlutterNapi.ets:58`，调用点在 [#49] `:135`） | [#3] `OhosMain::NativeInit`（[`ohos_main.cpp:195`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L195)）→ [#2] `OhosMain::Init`（`:88`） | 方法名由 NAPI 表项 [#5] `nativeInit`（[`library_loader.cpp:20`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/library_loader.cpp#L20)）绑定；**参数个数固定 7 个**，cpp 里 `size_t argc = 7` 一处不符就崩 |
| 绑定实例 | `attachToNative`（`FlutterNapi.ets:160-166`，`flutter.nativeAttach(this)`） | [#10] `nativeAttach`（[`platform_view_ohos_napi.cpp:610`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L610)）→ [#12] `XComponentAdapter`（[`ohos_xcomponent_adapter.h:116`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L116)）的 `AttachFlutterEngine`（[`ohos_xcomponent_adapter.cpp:96`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L96)） | 双向：ets 传 `this`（napi object）给 cpp，cpp 回一个 int64 `shellHolderId`；此后所有方法第一个参数都是这个 id |
| 平台通道 | `dispatchPlatformMessage`（`FlutterNapi.ets:320`） | [#11] `nativeDispatchPlatformMessage`（[`platform_view_ohos_napi.cpp:128`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L128)）→ `PlatformMessageHandlerOHOS` | 单向发、异步回：响应走 `nativeInvokePlatformMessageResponseCallback` 回 ets |
| 渲染载体 | [#51] `XComponentStruct`（struct 在 `XComponentStruct.ets:17`，`build()` 在 `:28`，内部 `XComponent({type: XComponentType.TEXTURE, libraryname: 'flutter'})`） | [#13] `XComponentAdapter::Export`（[`ohos_xcomponent_adapter.cpp:42`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.cpp#L42)）/ `SetNativeXComponent`（`:80`）→ [#15] `OHOSSurface`（[`ohos_surface.h:23`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/surface/ohos_surface.h#L23)） | ArkTS 组件系统把 `OH_NativeXComponent*` 交给 cpp，cpp 用它换出原生窗口，再建 Surface |
| 输入 | [#54] `OhosTouchProcessor`（`OhosTouchProcessor.ets:14`，`onTouchEvent` 在 `:25`） | [#14] `OhosTouchProcessor::ScaleTouchEventCoordinates`（[`ohos_touch_processor.cpp:69`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L69)） | **同名不同语言的两份实现**：ets 拼 `PointerData` 字节包，cpp 做 DPI 缩放与事件类型映射 |
| 生命周期 | [#50] `FlutterAbility`（`FlutterAbility.ets:44`） | [#7] `OHOSShellHolder`（[`ohos_shell_holder.h:37`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.h#L37)）持有 Shell 与 PlatformView | ets 的 `onCreate`/`onAttach`/`onDestroy` 与 Shell 的 create/detach/destroy 一对一，中间靠 shellHolderId |

**不跨的情况及原因**

1. **dart ↔ cpp 不直接跨**。dart 侧唯一与 ohos 相关的 `dart:ui` 文件是 [#20] `ohos_color_space.h`，它是**纯头文件常量映射**（`constexpr uint32_t kAdobeRGB = 1; ...` + `inline` 函数），由 [`image_decoder_impeller.cc:19`](../../../flutter_ohos/engine/src/flutter/lib/ui/painting/image_decoder_impeller.cc#L19) include，只在 cpp 编译单元内生效，对 Dart 不可见。Dart 想影响引擎只能走 `MethodChannel`（字符串通道）。
2. **dart ↔ ets 不直接跨**。ets 侧不 import 任何 Dart；工具链 [#26] `OhosDevice` 与设备上 ArkTS 的唯一联系是 **hdc 命令行 + VM Service 端口转发**。
3. **为什么不设计成「dart 直接调到 cpp 函数」**：NAPI 的调用面是「名字 + 动态库」，编译期无类型检查，因此 cpp 侧必须自己把 `napi_value` 手动转成 `std::string`/`int64`（见 [#2] 里连续的 `fml::napi::GetString` / `napi_get_value_int64`）。这是 OHOS 比 Android JNI 更脆弱的一层：**JNI 有头文件与签名，NAPI 只有字符串**。

**一处必须知道的耦合风险**：ets 的 `PointerChange` / `PointerDeviceKind` / `PointerSignalKind`（`OhosTouchProcessor.ets:33/:49/:61`）与 cpp 的 `PointerData::Change` / `DeviceKind`（[`ohos_touch_processor.cpp:115 getPointerChangeForAction`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L115)、`:162 getPointerDeviceTypeForToolType`）是**两份手写枚举表**，没有共享头文件可校验。

## 6. 与 Android/iOS 实现的差异

| 维度 | Android | iOS | **OHOS** |
|---|---|---|---|
| 嵌入语言 | Java/Kotlin（`platform/android/` 236 个 `.java`）+ JNI | Objective-C++（`darwin/` 147 个 `.mm`） | **ArkTS（137 个非测试 `.ets`）+ NAPI；目录内 `.java`/`.kt` 数量为 0** |
| 通道机制 | JNI（`JNIEnv`、`RegisterNatives`、线程 Attach） | ObjC 消息 / C++ 混编 | **NAPI（`napi_env` + uv event loop），无类型头文件**（[#4]/[#5]） |
| 渲染载体 | `Surface` / `SurfaceTexture` + `ANativeWindow` | `CAEAGLLayer` / `MetalLayer` | **`XComponent(TEXTURE)`（[#51]）+ `OHOSNativeWindow` + `OHOSSurface`（[#15]）** |
| 构建产物 | Gradle → AAR / APK | Xcode → `.app` / `.framework` | **hvigor（[#23]）→ HAP / HAR / HSP 三种**；多一层 HAR 就多一个 `engine.ohos.har.version`（[#34]） |
| 工具层厚度 | 25 个 `.dart`（`lib/src/android/`） | 25 个 `.dart`（`lib/src/ios/`） | **12 个 `.dart`** —— 最薄，因为构建全权交给 hvigor |
| 引擎产物基址 | `storageBaseUrl` | `storageBaseUrl` | **`ohosStorageBaseUrl`**（[`cache.dart:573`](../../../flutter_ohos/packages/flutter_tools/lib/src/cache.dart#L573)，可用 `FLUTTER_OHOS_STORAGE_BASE_URL` 覆盖） |
| 平台枚举侵入 | 上游原生就有 | 上游原生就有 | **新增 4 个枚举值（[#30]）→ 193 处框架改动**（Android/iOS 无需改上游） |
| 目录同构度 | 基线 | 基线 | 强同构：`context/` `surface/` `accessibility/` 可与 android 一一对应（`ohos_context_gl_skia` ↔ `android_context_gl_skia`、`ohos_image_generator` ↔ `android_image_generator`） |

**最关键的一条差异（也是后续流程最容易踩的）**：Android/iOS 是「上游已有的平台」，OHOS 是「往枚举里新增的平台」。所以 Android/iOS 的适配代码几乎全在自己的目录里，而 **OHOS 必须改 `TargetPlatform`（[#30]）以及所有穷尽 `switch`**，这部分改动没有任何 `ohos` 字样，`grep ohos` 找不到，是最容易漏读的一块（见阶段 A 方法 4）。

另外两个细节差异：

- **没有 JVM 意味着没有「线程附着」问题，但有「uv loop」问题**：[#10] `nativeAttach` 里显式 `napi_get_uv_event_loop`（[`platform_view_ohos_napi.cpp:632`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/napi/platform_view_ohos_napi.cpp#L632) 附近的错误分支），因为 NAPI 回调必须在正确的 loop 线程上。
- **色彩空间在 `dart:ui` 做常量对齐**：[#20] 把 ArkUI 的 `native_color_space_manager` 数值硬编码成 `constexpr`，注释写「Keep these values in sync with native_color_space_manager.h」—— 而该头文件不在本树，因此**这份映射的正确性在本仓内无法验证**（已列 unverifiable）。

## 7. 与其他流程的衔接

| anchor_id | 上游 → 下游 | 从本文的哪一段出去 | 落点（与 `plan/00-execution-plan.md:119-132` 契约一致） |
|---|---|---|---|
| `H-MAP-TO-TOOL` | **01 → 02（本文唯一的 out 边）** | 阶段 B「工具与框架层」+ 阶段 A 落点一 | [#22] [`OhosBuilder @ packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) |
| `H-TOOL-TO-BUILD` | 02 → 03 | 阶段 C ②→③、阶段 E | [#24] [`assembleHap @ packages/flutter_tools/lib/src/ohos/hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) |
| `H-BUILD-TO-DEPLOY` | 02 → 03 | 阶段 C ③→④ | [#55] [`installApp @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391) |
| `H-INIT-TO-ARKTS` | 04 → 05 | 阶段 C ⑥、第 5 节 | [#64] `init @ engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterNapi.ets:117`（即 `FlutterNapi.init`） |
| `H-INIT-TO-RENDER` | 04 → 06 | 阶段 C ⑦→⑧、阶段 F 抽样 3 | [#56] [`OHOSRenderingAPI @ engine/src/flutter/shell/platform/ohos/ohos_main.cpp:156`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_main.cpp#L156)（分支区间 `:156-169`） |
| `H-INIT-TO-VSYNC` | 04 → 07 | 阶段 C ⑦→⑧ | [#57] [`OHOSShellHolder::Spawn @ engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp:364`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_shell_holder.cpp#L364) |
| `H-INIT-TO-CHANNEL` | 04 → 09 | 阶段 C ⑧→⑨ | [#58] [`PlatformMessageHandlerOHOS @ engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h:21`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_message_handler_ohos.h#L21) |
| `H-ARKTS-TO-SURFACE` | 05 → 06 | 第 5 节渲染载体成对锚点 | [#59] [`OnSurfaceCreated @ engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h:48`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_xcomponent_adapter.h#L48) |
| `H-ARKTS-TO-INPUT` | 05 → 08 | 第 5 节输入成对锚点 | [#60] [`HandleTouchEvent @ engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h:30`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.h#L30) |
| `H-VSYNC-TO-INPUT` | 07 → 08 | 阶段 C ⑧→⑨ | [#61] [`VsyncWaiterOHOS::AwaitVSync @ engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp:99`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/vsync_waiter_ohos.cpp#L99) |
| `H-RENDER-TO-TEXTURE` | 06 → 09 | 第 6 节色彩空间/纹理 | [#62] [`OHOSExternalTextureGL @ engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h:25`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_external_texture_gl.h#L25) |
| `H-SURFACE-TO-PLATFORMVIEW` | 06 → 05 | 阶段 C ⑦ | [#63] [`PlatformViewOHOS::NotifyCreate @ engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp:147`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/platform_view_ohos.cpp#L147) |

> 本流程是**地图型**流程：真正的 out 边只有 `H-MAP-TO-TOOL` 一条（已写入 front-matter）。
> 上表其余 11 条是「这些接点在本文的哪一节被指到、下游该从哪接」的**导航表**，
> 其 `to` 落点与 `plan/00-execution-plan.md` 契约逐字一致，供 FLOW-02~09 直接引用，避免各行号重复查找。

**本文对下游的三条硬约束**（源自地图，不来自实现细节）：

1. 任何「鸿蒙特有行为」的溯源，先用阶段 A 的方法 2/4 判定归属，再看代码 —— 否则会把上游逻辑当鸿蒙特有（或反之）。
2. 跨语言问题必须同时看 ets 与 cpp 两侧锚点（第 5 节的成对表）；只看一侧无法判断是「调用没发出」还是「cpp 没收对参数」。
3. `version` / `engine.ohos.version` / `engine.ohos.har.version` 三者不要混用：分别对应「人读版本」（[#39]/[#40]）、「Dart SDK+so」（[#41]/[#42]）、「HAR 产物」（[#33]/[#34]）。

## 8. open_questions

1. **[#34] `engine.ohos.har.version` 的写入方是谁？** 本树内只有读方（[`flutter_cache.dart:599`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L599) 与 5 个 `ci/scripts/*.sh`），没有任何脚本写它。同目录存在 `attachment/scripts/ohos_har_version.py`，但全仓 grep 不到调用它写 `bin/internal/` 的代码，需与引擎构建线确认。
2. **三个 `.version` SHA 与 engine 分支的对应关系**无法在本树确认。三者均可在本地 git 对象库解析为 commit，说明上游 engine 历史已并入，但哪个 SHA 属于哪条 engine 分支、对应哪次产物发布，需要远端产物库对账。
3. **ArkTS 与 cpp 的指针枚举是否有一致性校验？** `OhosTouchProcessor.ets:33/:49/:61` 与 [`ohos_touch_processor.cpp:115/:162`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_touch_processor.cpp#L115) 是两份手写常量表，未找到共享头文件、生成脚本或 CI 校验。这是输入流程（FLOW-08）最可能的静默 bug 源。
4. **`engine/src/flutter/attachment/` 与 engine 源码的版本配套约定**没有文档。该目录可独立更新（首提交「调整编译脚本的位置」），`engine/ohos` 完全依赖其中的 `scripts/ohos.py`，但没有任何版本钉或校验。
5. **[#38] 引用的 `templates/module/ohos` 缺少 `.tmpl` 后缀是否有意？** `app`/`plugin`/`plugin_ffi` 三处都是 `ohos.tmpl`，唯独 module 是 `ohos`（其**内部**子目录才带 `.tmpl`）。[`project.dart:1334/1346/1350`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1334) 用显式路径 `_overwriteFromTemplate` 引用它，绕过了 [#37] 的 `startsWith('ohos.tmpl')` 过滤，所以功能上成立；但这是设计还是历史遗留，需模板维护者确认。
6. **[#52] 与上游 450 个 target 的同步责任未定义。** 它用 `skippedShards`（`:27`）与 `skippedIntegrationTests`（`:99`）做减集，注释自认「When upstream adds or renames a shard, this file should be updated accordingly」，但没有自动检查（例如在 CI 里 diff 上游 target 列表）。
7. **[#43] 的 stage 与 `.ci_ohos.yaml` 的 11 组 step 是否严格 1:1？** runner 另有 `runIf` 增量、`work_dir_levels` 路径重写、`required` 语义，未逐条核对；若不一致，CI 会出现「配了但没跑」的静默跳过。
8. **[#44] 与 `--local-engine-host` 的衔接未核实。** `engine/README.md:77` 要求 `flutter build hap` 同时传 `--local-engine` 与 `--local-engine-host`，但该参数的解析路径不在本文范围，属 FLOW-02。
