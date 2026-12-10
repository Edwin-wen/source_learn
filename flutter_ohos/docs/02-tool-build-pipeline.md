---
doc_id: FLOW-02
title: 工具链：flutter create / build hap 的鸿蒙分支（Dart 如何驱动外部 hvigor）
owner: flow-tool
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in: ["TargetPlatform.ohos 系列在 build_info.dart 的登记与 ohos 名称/架构映射", "OhosWorkflow 实现 Workflow 接口的四个布尔量含义", "OhosSdk/HmosSdk 的 SDK 定位、_getHdcPath 候选顺序、initSdkVersionMap 的两种探测方式", "OhosValidator 检查的 4 个项目", "OhosBuilder / OhosDartBuilder / OhosHvigorBuilder 三者的继承与委托关系", "useHvigorTsBuilder / useHvigorDartBuilder 的判据与三个分派点", "hvigorwTask / assembleHap / assembleApp / assembleHar / assembleHsp 的命令行构造与 _appendCommands 注入的参数", "build_system 侧 OhosAot / OhosAotBundle / OhosAssetBundle / DebugOhosApplication 的产出与依赖链", "flutter create 的 4 处 ohos 模板各自生成什么", "HAP/HAR/HSP/APP 四种产物分别对应哪个 builder 方法与命令", "build_hap.dart 与 ohos_device.dart 两处 buildHap 调用者", "build_env.dart 与 ohos_plugins_manager.dart 在构建流水线中的角色"]
scope_out: ["hvigor 自身如何编译 ArkTS、如何签名打包（不在本树，未读）", "HAP 安装到设备与启动（FLOW-03）", "引擎侧 GN 的 is_ohos 编译配置（属于引擎构建，非工具链）", "Dart VM / gen_snapshot 内部实现", "ArkTS 运行时布局与 XComponent 上屏（FLOW-05 / FLOW-06）", "hdc 设备发现与端口转发细节（FLOW-03）"]
entry_anchor: "OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12"
exit_anchor:  "Future<int> assembleHap @ packages/flutter_tools/lib/src/ohos/hvigor.dart:138"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-MAP-TO-TOOL"
    from: "FLOW-01 给出 packages/flutter_tools/lib/src/ohos/ 13 文件地图与 templates/ 4 处 ohos 模板位置"
    to: "OhosWorkflow @ packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12 与 OhosBuilder 注册 @ packages/flutter_tools/lib/src/context_runner.dart:124"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-TOOL-TO-BUILD"
    from: "flutter run 在设备侧 startApp 内判断 prebuiltApplication == false 后直接调 ohosBuilder.buildHap，把 ohosBuildInfo 与 mainPath 交给构建器"
    to: "await ohosBuilder?.buildHap( @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:262"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BUILD-TO-DEPLOY"
    from: "buildHap 结束时由 OhosProject.getSignedFile 定位已签名产物并（TS 路径）复制到 build/ohos/hap/，返回的文件路径即安装输入"
    to: "static File getSignedFile @ packages/flutter_tools/lib/src/project.dart:1265"
unverifiable: ["无鸿蒙 SDK / 无 bin/cache / 无引擎 out，整条 hvigorw 进程链无法实跑，assembleHap 的真实退出码与产物名未经实测", "hvigor 本体（node_modules 里的 @ohos/hvigor）不在本树，assembleHap 任务内部如何产出 signed hap 无法读源码确认", "packages/flutter_tools/hvigor 的 TS 插件（flutter-hvigor-plugin）在正式发布包里是否随工具一起分发，未验证；installHvigorPlugin 硬依赖该目录存在", "DevEco Studio 生成的旧工程里 hvigorfile.ts 的真实内容无法枚举，只能依据 useHvigorTsBuilder 的字符串判据推断", "未在真机上验证 hdc 候选路径顺序在 HarmonyOS NEXT 布局下的命中情况"]
open_questions: ["installHvigorPlugin 每次构建都删除并重写 ohos/package.json 再 npm install，无存在性/时间戳缓存判断，重复构建的开销与离线场景表现未知", "OhosDartBuilder.buildHap 不把产物复制到 build/ohos/hap，只有 OhosHvigorBuilder 的 TS 分支复制；两分支输出目录语义不一致是否有意", "_getHdcPath 读的是模块级全局可变 sdkVersionMap，而 OhosSdk.initSdkVersionMap 与 HmosSdk.initSdkVersionMap 的填充语义不同（目录名 vs sdk-pkg.json 的 apiVersion），两者共用同一张表是否互相污染", "sdkVersionMap 是 SplayTreeMap 且只在定位 SDK 时填充；若 locateHarmonySdk 未被调用过就直接用 _getHdcPath，表为空会返回 null，真实调用顺序是否有保证", "buildHsp 在两套 builder 里都是 throw UnimplementedError，但 BuildHspCommand 已注册进 build 子命令表，flutter build hsp 必定失败——保留入口的意图", "OhosBuildData.hasEntryModule 在 :96 恒返回 false，而实际判定走 ModuleInfo.hasEntryModule，该字段是否残留", "BuildEnv（13 行，仅 ohpmHome/localEngine 两个字段）全仓无任何引用，是否为迁移遗留死代码", "templates/module/ohos 不带 .tmpl 后缀而其余三处模板都带，模板命名不一致是否影响 create --template=module 的路径解析", "两分支都以 hvigorw assembleHap 收尾，但 TS 分支在 hvigor 内部还会再次 execSync 调 flutter assemble，Dart 分支由工具自己调；同一工程切换形态时 build/ohos 中间产物是否会互相污染", "仓库根没有 version 文件（上游有），工具侧 flutterVersion 读版本走哪条分支、是否影响 cache stamp 判断，未验证"]
---

# FLOW-02 工具链：`flutter build hap` 到底做了什么

## 1. 一句话总览

`flutter build hap` 是**纯 Dart 侧的编排器**：它先把鸿蒙登记成一个 `TargetPlatform` 家族、定位 HarmonyOS SDK，然后**把 Dart 编译交给内部的 build_system（`flutter assemble`），把打包交给外部的 `hvigorw` 进程**；`hvigorw` 只被当成一个黑盒命令行工具调用（`assembleHap -p product=… -p buildMode=… --no-daemon`），工具链**不参与** ArkTS 编译与签名，只负责在 hvigor 跑完后按约定路径去捡产物（`build/ohos/hap/*.hap`）。

这里最关键、也最容易看错的一点是：**`OhosHvigorBuilder` 和 `OhosDartBuilder` 不是父子继承，而是「外壳 + 委托」**。上下文里注册的永远只有 `OhosHvigorBuilder` 一个实例，它在三个方法入口处用「工程里的 `hvigorfile.ts` / `include_flutter.ts` 是否 import 了 `flutter-hvigor-plugin`」这一条**字符串判据**决定：自己走 TS 插件路线，还是把整个调用**原样转发**给内部持有的 `OhosDartBuilder`。于是「谁先跑 `flutter assemble`」这个控制权方向，在两种工程形态下是相反的。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant Cmd as BuildHapCommand.runCommand (dart)
    participant HB as OhosHvigorBuilder.buildHap (dart)
    participant HU as hvigor_utils.dart (dart)
    participant DB as OhosDartBuilder.buildHap (dart)
    participant BS as BuildSystem.build (dart)
    participant HV as hvigorw 进程 (process)
    participant PL as flutter-hvigor-plugin (ts)

    Cmd->>Cmd: globals.hmosSdk == null ? exitWithNoSdkMessage()
    Cmd->>Cmd: getBuildInfo() + OhosBuildInfo(targetArchs, shouldCodesign)
    Cmd->>HB: ohosBuilder?.buildHap(project, ohosBuildInfo, target)

    HB->>HU: useHvigorDartBuilder(project.ohos)  // = !useHvigorTsBuilder
    HU->>HU: ohosRoot/hvigorfile.ts 或 include_flutter.ts 存在且含 'flutter-hvigor-plugin'?

    alt 判据为 false（旧工程 · 无插件）→ Dart 路线
        HB->>DB: _ohosDartBuilder.buildHap(...)  // 委托，不是继承
        DB->>DB: updateProjectVersion()  // 写 AppScope/app.json5 的 versionCode/versionName
        DB->>HU: flutterBuildPre()
        HU->>BS: flutterAssemble() → buildSystem.build(target, Environment)
        BS->>BS: debug_ohos_application / ohos_aot_bundle_release_ohos-arm64
        DB->>DB: cleanAndCopyFlutterAsset + cleanAndCopyFlutterRuntime
        DB->>HV: ohpm install --all → assembleHars / assembleHsps
        DB->>HV: assembleHap(hvigorw, product, buildMode, --no-daemon)
    else 判据为 true（模板新工程 · 有插件）→ TS 路线
        HB->>HU: installHvigorPlugin() → 重写 ohos/package.json + npm install
        HB->>HU: updateLocalProperties() → 写 hwsdk.dir / flutter.sdk / versionName
        HB->>HB: setImpellerEnableFlag() / assembleHsps()
        HB->>HV: getHvigorwPath(checkMod:true) → assembleHap(...)
        HV->>PL: 加载 hvigorfile.ts 的 flutterHvigorPlugin
        PL->>BS: execSync `flutter assemble -dTargetPlatform=ohos -dOhosArchs=... <target>`
        PL->>PL: copy flutter_assets + libs/<arch>/libapp.so 回 entry
        HV->>HV: hapTasks 打包（黑盒，本流程不覆盖）
    end

    HV-->>HB: exitCode
    HB->>HU: checkOhosSignedInfo()（shouldCodesign 为真时）
    HB->>HB: OhosProject.getSignedFile(throwOnMissing:true)
    HB->>HB: copySync → build/ohos/hap/<name>.hap，printStatus 'Built ...'
```

一句话读图：**上半段（decision）是这条流程的全部智慧，下半段只是构造命令行 + 捡产物**。

## 3. 分阶段正文

### 阶段 A：把鸿蒙登记成「一个平台」

**做什么。** 鸿蒙不是靠插件挂上去的，而是在四张内建表里各加一行：

1. `enum TargetPlatform` 里加 4 个值：`ohos`、`ohos_arm`、`ohos_arm64`、`ohos_x64`（[`build_info.dart:663-666`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L663-L666)）。
2. 名字映射：`getNameForTargetPlatform` 里 `TargetPlatform.ohos => 'ohos'` …（[`build_info.dart:870`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L870)，共 4 行 :870-873）；反查 `getTargetPlatformForName` 里 `'ohos' => TargetPlatform.ohos`（[`build_info.dart:896`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L896)，共 4 行 :896-899）。这两个方向都补齐，`-dTargetPlatform=ohos` 这类字符串才能往返。
3. 架构映射：`enum OhosArch { armeabi_v7a, arm64_v8a, x86_64 }`（[`build_info.dart:779`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L779)），配 `getOhosArchForName`（`:944`，`ohos-arm`→`armeabi_v7a` 等）与 `getNameForOhosArch`（`:956`）。**注意这里的三段命名互不同构**：命令行用 `ohos-arm64`，Dart 枚举用 `arm64_v8a`，落盘目录用 `arm64-v8a`。
4. 输出目录：`getOhosBuildDirectory()` = `getBuildDirectory()/ohos`（[`build_info.dart:1028`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L1028)），即 `build/ohos`。

**关键锚点。** [`build_info.dart:870`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L870)、`:896`、`:779`、`:944`、`:1028`；架构/模式打包成 `OhosBuildInfo`（[`build_info.dart:413`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L413)，字段 `buildInfo` / `targetArchs` / `enableImpellerFlag` / `shouldCodesign`）。

**为什么这么设计。** 上游 Flutter 用「平台名 ↔ 枚举 ↔ 架构名」一套三向映射把 CLI 参数、build_system 的 `kTargetPlatform` define、以及产物子目录统一起来。鸿蒙改造选择**复制安卓的形状**（`android-arm64` → `arm64_v8a`），所以 `OhosArch` 的枚举别名直接叫 `armeabi_v7a`/`arm64_v8a`/`x86_64`——这不是鸿蒙的 ABI 叫法（鸿蒙侧目录是 `arm64-v8a`），而是**沿用 Android 词表以减少改动面**。`ohos` 这个「无后缀」值主要是给 `TargetPlatform` 判空/默认兜底用的（真正构建只会出现三个带后缀的）。

**常见误解。** ① 以为 `TargetPlatform.ohos` 会参与构建——不会，`build hap` 的 `--target-platform` 只允许 `ohos-arm64|ohos-arm|ohos-x64`，`ohos` 只出现在 `copyAssets(targetPlatform: TargetPlatform.ohos)`（[`targets/ohos.dart:314`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L314)）这类「平台族」判断里。② 以为改了 `build/ohos` 就是 `build/`——`getBuildDirectory()` 已含 flavor/模式层级，`build/ohos` 下还有 `hap/`、`app/`、`har/<mode>/` 三个子目录。

### 阶段 B：Workflow 接口意味着什么

**做什么。** `OhosWorkflow implements Workflow`（[`ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)），只实现 4 个布尔量：`appliesToHostPlatform => isOhosEnabled`（`:21`）、`canListDevices`/`canLaunchDevices` 还额外要求 `_ohosSdk != null && _ohosSdk.hdcPath != null`（`:24`、`:27-28`）、`canListEmulators => canListDevices`（`:31`，后面跟一句被注释掉的 `emulatorPath` 判断）。

**关键锚点。** `Workflow` 是 [`doctor_validator.dart:20`](../../../flutter_ohos/packages/flutter_tools/lib/src/doctor_validator.dart#L20) 的抽象类，只有这 4 个 getter，没有任何方法；`OhosWorkflow` 在 [`context_runner.dart:160`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L160) 注册。

**为什么这么设计。** `Workflow` 的语义不是「怎么构建」，而是「**这台机器上这个平台能不能用**」。工具在决定 `flutter devices` 要不要列鸿蒙设备、`flutter run` 要不要尝试鸿蒙目标之前，先问 Workflow 这四个问题。`canLaunchDevices` 依赖 `hdcPath` 而不是 `sdkPath`，是因为**列设备/启动设备的唯一硬依赖是 hdc 可执行文件**；SDK 目录存在但 `hdc` 找不到（比如只装了 DevEco 的 IDE 部分）时，应当判定为不可用。`isOhosEnabled` 在基类里直接 `=> true`（[`features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30)），[`flutter_features.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_features.dart#L18) 才用 `flutterOhosFeature`（[`features.dart:144`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L144)）去查开关——**基类默认开、实现类走 feature flag**，所以 `ohos_workflow` 拿到的 `_featureFlags` 是后者。

**常见误解。** ① 把 Workflow 当构建入口——它一个字节的构建逻辑都没有。② 以为 `OhosWorkflow` 是单例常量——它是 `context.get<OhosWorkflow>()` 的懒构造（[`ohos_workflow.dart:10`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L10)）。③ 因为 `canListEmulators => canListDevices` 就以为支持模拟器：`:32` 那行注释掉的 `_ohosSdk?.emulatorPath != null` 说明模拟器支持是**留白**，实际是「没有模拟器概念」。

### 阶段 C：SDK 从哪来

**做什么。** 三层：

1. **定位根目录**（`HarmonySdk.locateHarmonySdk()`，[`ohos_sdk.dart:88`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L88)）：先试 `OhosSdk.localOhosSdk()`（`:128`），再试 `HmosSdk.localHmosSdk()`（`:297`），**OpenHarmony SDK 优先**。
   - OhosSdk 的来源优先级：`config['ohos-sdk']` → 环境变量 `OHOS_HOME`（`kOhosHome`）→ `OHOS_SDK_HOME`（`kOhosSdkRoot`）→ 兜底用 `whichAll('hdc')` 找到 hdc 后**上跳 3 级**（`hdcBin.parent.parent.parent`，`:157`）当 SDK 根。
   - HmosSdk 的来源优先级：`config['ohos-sdk']` → `DEVECO_SDK_HOME`（`kDevecoSdk`）→ `HOS_SDK_HOME`（`kHmosHome`）→ hdc **上跳 4 级**（`:322`，因为 NEXT 布局多一层 `sdk/HarmonyOS-NEXT-DP1/base/toolchains/hdc`）。
   - 注意 `OhosSdk` 多一步：若根目录无效则再试 `<root>/sdk`（`:145`）。
2. **探测 API 版本 → 填 `sdkVersionMap`**。这是两个类**语义完全不同**的同名方法：
   - `OhosSdk.initSdkVersionMap`（`:181`）：遍历子目录，**子目录名是数字且含 `toolchains/`** → `{int(basename): basename}`。即 API 号 = 目录名。
   - `HmosSdk.initSdkVersionMap`（`:346`）：遍历子目录，读每个子目录里的 **`sdk-pkg.json` 的 `data.apiVersion`** → `{apiVersion: basename}`。即 API 号 ≠ 目录名（目录名形如 `HarmonyOS-NEXT-DP1`）。
3. **找 `hdc`**（`_getHdcPath`，`:25`）：对 `sdkVersionMap` 的每个 API（`SplayTreeMap` 反转比较器，**从高 API 到低 API**）依次试**三个**候选：
   ```
   <sdkPath>/<sdkVersion>/openharmony/toolchains/hdc[.exe]
   <sdkPath>/<sdkVersion>/base/toolchains/hdc[.exe]
   <sdkPath>/<api数字>/toolchains/hdc[.exe]
   ```
   第一个存在的即返回；全都不在返回 `null`。`validSdkDirectory` 的唯一判据就是 `hdcExists`（`:195-200`），也就是说**「SDK 有效」=「能找到一个 hdc」**。

**关键锚点。** [`ohos_sdk.dart:25`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L25)（`_getHdcPath`）、`:105`（`class OhosSdk`）、`:181`、`:346`、`:369`（HmosSdk 有效性 = `hmscore`+`openharmony` 存在 **或** api11 布局成立）。

**为什么这么设计。** 鸿蒙 SDK 有三代目录布局（OpenHarmony 数字目录 / HarmonyOS api10 的 `hmscore`+`openharmony` / NEXT 的带 `sdk-pkg.json`），三代并存且没有统一清单文件，所以只能**用 hdc 当锚点文件**来判定「这是一个 SDK 根」。三个候选路径正是三代布局的 hdc 落点。用 `whichAll` 兜底上跳，是为了支持「用户只把 hdc 加进了 PATH、没设环境变量」这种常见配置。

**常见误解。** ① 以为 `_getHdcPath` 会去扫盘——它**只查 `sdkVersionMap` 里已登记的版本**；表空则直接返回 null。② 以为 `hdcPath` 是做设备操作时才用——`Workflow.canLaunchDevices` 在**任何构建之前**就要它。③ 以为两个 SDK 类只是命名不同——`initSdkVersionMap` 的探测方式根本不同，这是本文件最容易读错的地方。

### 阶段 D：OhosDoctor 检查了哪 4 项

**做什么。** `OhosValidator extends DoctorValidator`（[`ohos_doctor.dart:38`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_doctor.dart#L38)），`validateImpl`（`:58`）**顺序检查 4 项**，任一失败即把 `ValidationType` 降为 `missing`：

1. **HarmonyOS SDK** —— 判据 `HarmonySdk.locateHarmonySdk() != null`（`:63`）；失败加「SDK 缺失」+「安装指引」两条 error。
2. **`ohpm`** —— 实跑 `ohpm --version`，用正则从**首行**抠版本号（`:74`）；拿不到即 missing。
3. **`node`** —— 实跑 `node --version`（`:84`），同上。
4. **`hvigorw`** —— Windows 用 `where hvigorw`、其余用 `which hvigorw`（`:95-99`），取首行路径文本。

**关键锚点。** [`ohos_doctor.dart:38`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_doctor.dart#L38)、`:58`、`:63`、`:74`、`:84`、`:95`。

**为什么这么设计。** 这四项恰好是「跑 hvigor 所需的最小外部依赖集」：SDK（提供签名/编译工具链）、`ohpm`（包管理，`ohpmInstall` 直接调）、`node`（hvigor 是 Node 程序）、`hvigorw`（构建驱动器）。第 4 项用的是 `which`/`where` 而不是版本号解析，`_getBinaryVersion`（`:114`）对 `where`/`which` 的输出照样能取到首行路径文本，所以复用同一个 helper 图省事——**这也意味着它只验证了 hvigorw 在 PATH 上，不验证版本**。

**常见误解。** ① 以为 doctor 会检查 `JDK`/`cmake`——那是 Android 的。② 以为 `hvigorw` 检查失败会导致构建失败——`getHvigorwPath`（[`hvigor.dart:91`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L91)）在工程目录找不到 `hvigorw` 时会**降级返回裸字符串 `'hvigorw'`**，根本不做 doctor 式拦截，两者是独立路径。

### 阶段 E：两套 builder 是什么关系（本条最重要）

**做什么。** 三个类，两种关系：

```
OhosBuilder (abstract, ohos_builder.dart:32)
│   4 个方法：buildHap :36 / buildHar :43 / buildApp :50 / buildHsp :57
├── OhosDartBuilder  implements (ohos_builder.dart:66)   ← 「旧版编译方式，无自定义 hvigor 插件」
└── OhosHvigorBuilder implements (hvigor.dart:366)       ← 「flutter 鸿蒙化插件，直接依赖源码」
        └─ 内部字段 _ohosDartBuilder (hvigor.dart:388)   ← 组合，同时 new 一个 OhosDartBuilder
```

**`abstract class OhosBuilder`（[`ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32)）的作用**：给「同一个 `flutter build hap` 命令」留一个可替换的实现点，`ohosBuilder` getter 从 `context` 取（[`ohos_builder.dart:28`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L28)），命令层只写 `ohosBuilder?.buildHap(...)`，完全不知道下面是谁。

**判据（可执行，必须记住这一条）**：

```dart
// hvigor_utils.dart:211
bool useHvigorTsBuilder(OhosProject ohosProject) {
  final File file = ohosProject.isModule
      ? ohosProject.ohosRoot.childFile('include_flutter.ts')
      : ohosProject.ohosRoot.childFile('hvigorfile.ts');
  return file.existsSync() && file.readAsStringSync().contains('flutter-hvigor-plugin');
}

// hvigor_utils.dart:218
bool useHvigorDartBuilder(OhosProject ohosProject) => !useHvigorTsBuilder(ohosProject);
```

即：**取工程级（module 工程取 `include_flutter.ts`，其余取 `hvigorfile.ts`）这个文件，判「文件存在」且「内容含字符串 `flutter-hvigor-plugin`」。** 两个条件同时成立 → TS 路线；否则 → Dart 路线。判据是**纯文本 contains**，不看 TS 语义、不解析 AST、不看 npm 是否装成功。

**三个分派点**（全部在 `OhosHvigorBuilder` 内，形态完全一致）：

| 方法 | 分派行 | 转发目标 |
|---|---|---|
| `buildHap` | [`hvigor.dart:403`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403) | `_ohosDartBuilder.buildHap`（[`ohos_builder.dart:347`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L347)） |
| `buildHar` | [`hvigor.dart:479`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L479) | `_ohosDartBuilder.buildHar`（[`ohos_builder.dart:437`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L437)） |
| `buildApp` | [`hvigor.dart:572`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L572) | `_ohosDartBuilder.buildApp`（[`ohos_builder.dart:489`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L489)） |

`buildHsp` **没有分派点**——两边都是 `throw UnimplementedError()`（[`hvigor.dart:563`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L563)、[`ohos_builder.dart:485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L485)）。

**「委托不是继承」的证据**：`OhosHvigorBuilder` 在构造函数里自己 `new` 了一个 `OhosDartBuilder` 并存在 `final OhosDartBuilder _ohosDartBuilder`（[`hvigor.dart:374-378`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L374-L378) 构造、`:388` 声明）。它并不 `extends OhosDartBuilder`；两者的 `parseData`、`ohosProject`、`ohosBuildData` 字段是**各自独立的两份**。这意味着走进 Dart 路线后，外层 `OhosHvigorBuilder` 的 `ohosProject` / `ohosRootPath` 仍然是 `late` 未初始化状态——**只有内层那份被 `parseData` 填过**。

**两种工程形态分别落在哪侧：**

| 工程形态 | 工程级 hvigorfile | 判据 | 走哪条 |
|---|---|---|---|
| `flutter create --platforms=ohos` 生成的**新工程** | `templates/app/ohos.tmpl/hvigorfile.ts.tmpl:3` 明写 `import { flutterHvigorPlugin } from 'flutter-hvigor-plugin';` | true | **TS 路线**（`OhosHvigorBuilder` 主体） |
| `flutter create --template=module` 生成的**新 module 工程** | `templates/module/ohos/hvigor_plugin/hvigorfile.ts.tmpl:2` 从 `./include_flutter` 导入，而 `include_flutter.ts.tmpl:3` 是 `export { flutterHvigorPlugin, ... } from 'flutter-hvigor-plugin'` | true（判据查的是 `include_flutter.ts`，该文件含标记字符串） | **TS 路线** |
| **旧工程**（hvigorfile 是 DevEco 原生 `appTasks`/`hapTasks`，无插件 import） | 无标记 | false | **Dart 路线**（委托给 `OhosDartBuilder`） |

注意 `templates/app/ohos.tmpl/entry/hvigorfile.ts.tmpl` 只有 `hapTasks`、`templates/plugin/ohos.tmpl/hvigorfile.ts.tmpl` 只有 `harTasks`——**entry 与 plugin 这两层刻意不带插件**，只有工程级（app）或 module 的 `include_flutter.ts` 带。所以判据只看工程级那一个文件是自洽的。

**为什么这么设计。** 这是**向后兼容的妥协**：鸿蒙化早期（"旧版"）是「工具自己 `flutter assemble` → 把 assets/app.so/har 拷进工程 → 调 hvigorw 打包」，工具知道所有细节；后来改成「把逻辑下沉进 hvigor 插件」，由 hvigor 在合适的构建阶段回调 `flutter assemble`，工具只需调 hvigorw。老工程不可能被强制改写 hvigorfile，于是保留 Dart 路线，并用**文件内容探测**做无感切换——不需要用户在命令上加 flag，也不需要版本号。

**常见误解。**
① **「两处 `startProgress('Running Hvigor task assembleHap...')` 是重复代码」——不是。** [`hvigor.dart:416`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L416) 在 `OhosHvigorBuilder.buildHap` 体内、[`ohos_builder.dart:357`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L357) 在 `OhosDartBuilder.buildHap` 体内，**两条互斥分支各有一份**，同一次调用只可能命中一处。
② 以为 `OhosDartBuilder` 会被注册进 context——不会。[`context_runner.dart:124`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L124) 只注册 `OhosHvigorBuilder`，`OhosDartBuilder` 只能作为它的内部字段存在。
③ 以为判据看的是「有没有装 `flutter-hvigor-plugin` 这个 npm 包」——不是，只看 hvigorfile **文本里有没有这个字符串**；`oh_modules` 缺失但 hvigorfile 有 import 时判据为 true。
④ 以为 Dart 路线是「更旧的、要淘汰的」——注释写的是「旧版编译方式」，但它仍然被 `buildHar`/`buildApp` 完整支持，只是 `buildHap` 的产物处理少一步复制。

### 阶段 F：hvigor 怎么被调用

**做什么。** 三层薄封装，层层都是「拼 argv」：

1. `getHvigorwPath(ohosRootPath, {checkMod})`（[`hvigor.dart:91`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L91)）：`<ohosRoot>/hvigorw`（Windows `<ohosRoot>/hvigorw.bat`，由 `getHvigorwFile()` `:45` 决定）存在则用它，`checkMod: true` 时顺便 `chmod 755`；**不存在则返回裸字符串 `'hvigorw'`**（依赖 PATH）。
2. `hvigorwTask(taskCommand, {processUtils, workPath, hvigorwPath, logger})`（[`hvigor.dart:123`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L123)）：唯一真正执行的地方——`processUtils.runSync(taskCommand, workingDirectory: workPath, throwOnError: true)`，返回 `result.exitCode`。**注意 `throwOnError: true`，所以非零退出多半会先抛异常而不是走返回值判断**；后面各处的 `if (errorCode != 0) throwToolExit(...)` 是防御性冗余。
3. 四个产物对应的命令构造函数：

| 函数 | 行 | 任务名 | 关键参数 | 用途 |
|---|---|---|---|---|
| `assembleHap` | [`hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) | `assembleHap` | `-p product=<flavor>`、`-p buildMode=<mode>`、`--no-daemon` | 单模块 HAP |
| `assembleApp` | [`hvigor.dart:167`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L167) | `assembleApp` | 同上 | 整个 APP 包（多 HAP 聚合） |
| `assembleHar` | [`hvigor.dart:196`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L196) | `assembleHar` | `--mode module`、`-p module=<name@flavor,...>`、`-p product=` | 插件/模块的 HAR |
| `assembleHsp` | [`hvigor.dart:230`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L230) | `assembleHsp` | `--mode module`、`-p module=`、`-p product=` | 共享包 HSP |

四个都调 `_appendCommands`（[`hvigor.dart:725`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L725)）追加：`-p FLUTTER_TARGET=<target>`、verbose 时 `-p VERBOSE_SCRIPT_LOGGING=true`、local engine 时 `-p FLUTTER_ENGINE/LOCAL_ENGINE/LOCAL_ENGINE_HOST/TARGET_PLATFORM`、否则 `-p TARGET_PLATFORM=ohos-arm64,ohos-arm,...`，最后把 `buildInfo.toEnvironmentConfig()`（[`build_info.dart:336`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L336)，含 `DART_DEFINES`/`TREE_SHAKE_ICONS`/`SPLIT_DEBUG_INFO`/`CODE_SIZE_DIRECTORY`/`FLAVOR` 等）逐项转成 `-p KEY=VALUE`。

**为什么这么设计。** hvigor 没有稳定的编程接口，只有 CLI；而它接受 `-p` 形式的「项目参数」，所以工具把 Flutter 侧所有需要传下去的构建参数（target 文件、ABI、dart-define、混淆开关…）统一编码成 `-p` 对。TS 插件那边再用 `getParameter('FLUTTER_TARGET', 'lib/main.dart')` 原样读回来（[`packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts:311`](../../../flutter_ohos/packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts#L311)）——**`-p` 就是工具链与 hvigor 插件之间的私有 ABI**。`--no-daemon` 是刻意关掉 hvigor 守护进程，避免 CI 里残留进程与跨次构建的状态污染。

**`hvigor_utils.dart` 的作用（容易被当成工具函数堆）。** 它其实承担 6 件事，且**与 builder 选择紧密耦合**：
- `updateLocalProperties`（`:32`）——写 `ohos/local.properties` 的 `hwsdk.dir`/`nodejs.dir`/`flutter.sdk`/`flutter.versionName`/`flutter.versionCode`；SDK 缺失时 `exitWithNoSdkMessage`（`:110`）。
- `getFlavor`（`:123`）——把 `--flavor` 对照 `build-profile.json5` 的 `app.products[].name` 或 `targets[].name` 校验，不存在则告警并回落 `default`。
- `updateProjectVersion`（`:155`）——Dart 路线用，直接改 `AppScope/app.json5` 的 `versionCode`/`versionName`（TS 路线改由插件在 `afterNodeEvaluate` 里设 `appJsonOpt`）。
- `installHvigorPlugin`（`:184`）——**只在 TS 路线跑**：先 `useHvigorTsBuilder` 自检，然后删除并重写 `<ohosRoot>/package.json` 为 `{"dependencies":{"flutter-hvigor-plugin":"file:<flutterRoot>/packages/flutter_tools/hvigor"}}`，再 `npm install`。
- `useHvigorTsBuilder` / `useHvigorDartBuilder`（`:211`/`:218`）—— 就是阶段 E 的判据本体。

**常见误解。** ① 以为 `getHvigorwPath` 找不到会报错——它静默降级成 PATH 查找，真正的失败要等 `hvigorwTask` 的进程异常。② 以为 `ohpm` 与 `npm` 是一回事——`ohpmInstall`（[`hvigor.dart:113`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L113)）是 `ohpm install --all` 给鸿蒙工程装依赖，`installHvigorPlugin` 里的 `npm install` 是给 hvigorfile 装 TS 插件，**两个包管理器两套依赖树**。③ 以为 `ohpmInstall` 跑一次——Dart 路线里 `flutterBuildPre` 前后各跑一次（[`ohos_builder.dart:424`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L424) 与 `:433`），中间夹着 plugins 的增删。

### 阶段 G：build_system 里鸿蒙的 Target

**做什么。** `packages/flutter_tools/lib/src/build_system/targets/ohos.dart` 共 327 行，注册进全局 target 表（[`assemble.dart:91`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/assemble.dart#L91) 的 `...ohosTargets`），三个层次：

```
OhosAssetBundle (abstract, :266)
├── DebugOhosApplication (:19)  name='debug_ohos_application'
└── AotOhosAssetBundle  (:253)  name='aot_ohos_asset_bundle'

OhosAot (extends AotElfBase, :134)   name='ohos_aot_<mode>_<platform>'
└── dependencies: [KernelSnapshot()]

OhosAotBundle (:60)                  name='ohos_aot_bundle_<mode>_<platform>'
└── dependencies: [OhosAot, AotOhosAssetBundle]

ohosTargets (:49) = 6 个 OhosAotBundle + DebugOhosApplication()
```

- **`OhosAssetBundle`（`:266`）是抽象类**，且 `build()` **已实现**：debug 模式下把 `app.dill` 复制成 `kernel_blob.bin` 并拷 `vm_snapshot_data`/`isolate_snapshot_data`；然后统一调 `copyAssets(..., targetPlatform: TargetPlatform.ohos)` 落 `flutter_assets/`。具体实现在两个子类里——`DebugOhosApplication`（`name` 覆盖 + 额外声明三个输出 pattern）与 `AotOhosAssetBundle`（只覆盖 `name`）。依赖 `[KernelSnapshot(), InstallCodeAssets()]`。
- **`OhosAot`（`:134`）是真正的 AOT 触发点**：`dependencies => [KernelSnapshot()]`，`inputs` 含 `{BUILD_DIR}/app.dill`、`Artifact.skyEnginePath`、`Artifact.genSnapshot`；`build()`（`:176`）里构造 `AOTSnapshotter` 并 `snapshotter.build(platform: targetPlatform, buildMode, mainPath: app.dill, outputPath: build/<abi>)`，产物是 `{BUILD_DIR}/<abi>/app.so`。deferred components 打开时额外写 `--loading_unit_manifest`。
- **`OhosAotBundle`（`:60`）只是搬运工**：`inputs = {BUILD_DIR}/<abi>/app.so`，`outputs = {OUTPUT_DIR}/<abi>/app.so`，`build()`（`:100`）一次 `copySync` 加可选 `manifest.json`，再写 depfile。**它不编译任何东西**。
- **debug 路径不经过 AOT**：`debug_ohos_application` 直接继承 `OhosAssetBundle`，`inputs` 加 `vmSnapshotData`/`isolateSnapshotData`（`:28-29`），产物是 `kernel_blob.bin`（JIT）。

**与上游 `KernelSnapshot`/`Assets` 的关系。** 完全复用，没有分叉：`OhosAssetBundle.inputs` 第一条就是 `{BUILD_DIR}/app.dill`（`:271`）——`app.dill` 由上游 `KernelSnapshot`（[`targets/common.dart:129`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/common.dart#L129)）产出；`copyAssets` 也是上游 `targets/assets.dart` 的通用实现，只是把 `targetPlatform` 传成 `TargetPlatform.ohos` 以便挑对变体。`OhosAot extends AotElfBase`（[`targets/common.dart:332`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/common.dart#L332)）也是上游的 ELF AOT 基类，鸿蒙只是换平台枚举。**鸿蒙独有的只有 `ohos.dart` 这一个文件**，其余全是复用。

**谁触发 AOT（两条路各不同）：**

| 路线 | 触发者 | target 名 |
|---|---|---|
| Dart 路线 | 工具自己：`OhosDartBuilder.flutterAssemble`（[`ohos_builder.dart:179`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L179)）按模式拼名字，在 `ohosTargets` 里 `where((e) => targetName == e.name)` 选出唯一 target，再 `buildSystem.build(...)`（`:215`） | debug → `debug_ohos_application`；profile/release → `ohos_aot_bundle_<mode>_<platform>`（`:186-195`） |
| TS 路线 | hvigor 插件：`registerFlutterTask` 里 `execSync('flutter assemble ... <targetNames>')`（[`flutter-hvigor-plugin.ts:302-359`](../../../flutter_ohos/packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts#L302-L359)），`targetNames` 同样是 `debug_ohos_application` 或 `ohos_aot_bundle_profile|release_<platform>`（`:280-285`） | 同上 |

两条路**用的 target 名一模一样**，这是有意的对齐——否则同一工程切换形态会产出不同中间物。

**常见误解。** ① 以为 `OhosAotBundle` 会调 gen_snapshot——调它的是它依赖的 `OhosAot`。② 以为 debug 也产 `app.so`——debug 产 `kernel_blob.bin`；`cleanAndCopyFlutterAsset` 在非 release/profile 时反而会**删掉** `libs/**/libapp.so`（[`ohos_builder.dart:306-316`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L306-L316)）。③ 以为 `AotOhosAssetBundle` 是独立 target 被单独调度——它只作为 `OhosAotBundle.dependencies` 的一员被拉起。

### 阶段 H：`flutter create` 的 4 处 ohos 模板

**做什么。** 四处模板，形态各不相同（**这是本流程唯一跨到 ets 的地方**）：

| 模板目录 | 后缀 | 生成什么 | 关键文件 |
|---|---|---|---|
| `templates/app/ohos.tmpl` | 有 `.tmpl` | 完整鸿蒙**应用工程**：`AppScope/`（app.json5）、工程级 `build-profile.json5`、`hvigorfile.ts`（**带 flutter-hvigor-plugin import**）、`hvigor/`、`entry/` 模块（EntryAbility.ets / Index.ets / module.json5 / resources / ohosTest） | `hvigorfile.ts.tmpl:3`、`entry/src/main/ets/entryability/EntryAbility.ets.tmpl:5`、`entry/src/main/ets/pages/Index.ets.tmpl:16` |
| `templates/module/ohos` | **无 `.tmpl`** | module 工程的 4 个片段目录：`module_library/`（flutter_module 的 har 模块）、`hvigor_plugin/`（`hvigorfile.ts` + `include_flutter.ts`，插件接线）、`host_app_common/`（临时宿主 entry）、`host_config/`（AppScope + oh-package） | `module/ohos/hvigor_plugin/include_flutter.ts.tmpl:3`、`module_library/flutter_module.tmpl/index.ets:1` |
| `templates/plugin/ohos.tmpl` | 有 `.tmpl` | 插件 HAR 骨架：`harTasks` + 空 plugins、`index.ets`（`export default {{pluginClass}}`）、`src/main/ets/components/plugin/pluginClass.ets.tmpl`（`implements FlutterPlugin, MethodCallHandler`） | `plugin/ohos.tmpl/index.ets.tmpl:3`、`src/main/ets/components/plugin/pluginClass.ets.tmpl:11` |
| `templates/plugin_ffi/ohos.tmpl` | 有 `.tmpl` | FFI 插件 HAR 骨架：同 plugin 但**无 `index.ets.tmpl`**，另带 `src/main/cpp/index.d.ets`（**实测 0 字节空文件**） | `plugin_ffi/ohos.tmpl/src/main/cpp/index.d.ets` |

生成开关：[`create.dart:401`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/create.dart#L401) `includeOhos = featureFlags.isOhosEnabled && platforms.contains('ohos')`，塞进 templateContext（`:441`），模板渲染时 `template.dart:277` 用 `relativeDestinationPath.startsWith('ohos.tmpl')` 过滤（所以**目录名必须以 `ohos.tmpl` 开头**，这正是 `module/ohos` 走另一条 `_overwriteFromTemplate` 路径的原因）。module 工程走 [`project.dart:1343 _regenerateLibrary()`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1343)，分别渲染 `module/ohos/module_library`、`hvigor_plugin`、`host_config`（`:1346`、`:1350`、`:1354`），再用 `host_app_common` 铺一个临时宿主（`:1334`）。

**为什么这么设计。** app 模板产出的工程必须**开箱即判据为 true**（hvigorfile 里有插件 import），否则 `flutter create` 出来的新工程会掉进 Dart 旧路线。plugin/module 的 hvigorfile 只有 `harTasks`，是因为插件本身不负责「组装 HAP」，只需要被上层 override 成 har 依赖（见 `addFlutterModuleAndPluginsSrcOverrides`）。

**常见误解。** ① 以为 `module/ohos` 也按 `ohos.tmpl` 规则过滤——它的子目录自己带 `.tmpl` 后缀（`host_config/AppScope.tmpl`、`entry.tmpl`），靠 `Template.fromName` 直接渲染。② 以为 plugin 的 ohos 目录里有 Dart 桥接代码——**没有**，只有 ets 骨架。③ 以为 `plugin_ffi` 有 C++ 实现模板——`index.d.ets` 是空文件，cpp 目录里没有 `.cpp`。

### 阶段 I：HAP / HAR / HSP / APP 对应哪个方法

| CLI 命令 | 命令类 | builder 方法 | hvigor 任务 | 产物 | 典型场景 |
|---|---|---|---|---|---|
| `flutter build hap` | `BuildHapCommand`（[`build_hap.dart:16`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L16)） | `buildHap`（[`ohos_builder.dart:36`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L36)） | `assembleHap` | `*.hap` | 日常调试/发布单个应用模块 |
| `flutter build har` | `BuildHarCommand`（[`build_har.dart:15`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_har.dart#L15)） | `buildHar`（`:43`） | `assembleHar`（`--mode module`） | `*.har` | Flutter module 供**已有鸿蒙工程**依赖 |
| `flutter build app` | `BuildAppCommand`（[`build_app.dart:16`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_app.dart#L16)） | `buildApp`（`:50`） | `assembleApp` | `*.app` | 上架 AppGallery 的聚合包（多 HAP 打成一个 app） |
| `flutter build hsp` | `BuildHspCommand`（[`build_hsp.dart:15`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hsp.dart#L15)） | `buildHsp`（`:57`） | `assembleHsp`（`--mode module`） | `*.hsp` | 动态共享包（**当前未实现**） |

四个命令类都注册在 `build.dart:71-74` 的 `BuildCommand` 构造里，`_addSubcommand` 再按 `supported`（[`build.dart:106`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build.dart#L106) 恒 true）挂上去。四者的 `runCommand` 形状一致：`hmosSdk == null → exitWithNoSdkMessage()` → `getBuildInfo()` → `OhosBuildInfo(...)` → `ohosBuilder?.buildXxx(...)`。四个的 `requiredArtifacts` 都是 `{ohosGenSnapshot, ohosInternalBuild}`（[`build_hap.dart:63-64`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L63-L64) 等），对应 [`flutter_cache.dart:542`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_cache.dart#L542) 的 `ohos-sdk` 与 `:580` 的 `ohos-internal-build-artifacts` 两个缓存条目。

**HAP vs HAR vs HSP 的本质区别**：HAP 是可安装/可启动的**应用**产物；HAR 是**编译期静态依赖**（被 `overrides` 引用的 `file:./har/x.har`）；HSP 是**运行时动态共享**包（多 HAP 共用一份代码）。工具链层面的差别只体现在 hvigorw 的 `--mode module` 与任务名上——**打包语义完全交给 hvigor**。

**常见误解。** ① 以为 `build app` 会重新编一遍 Dart——它走同样的 `flutterBuildPre`/`assembleHsps` 再 `assembleApp`，**Dart 编译只发生一次**。② 以为 `build hsp` 能用——[`hvigor.dart:562-563`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L562-L563) 与 [`ohos_builder.dart:484-485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L484-L485) 都是 `// TODO(ohos): implement buildHsp` + `throw UnimplementedError()`，两条分支都必然抛。

### 阶段 J：两处调用者，以及两个易被忽略的文件

**调用者 1：命令入口。** `BuildHapCommand.runCommand`（[`build_hap.dart:68`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L68)）→ 第 86 行 `await ohosBuilder?.buildHap(project: FlutterProject.current(), ohosBuildInfo: ohosBuildInfo, target: targetFile)`。`OhosBuildInfo` 在此构造，`targetArchs` 来自 `--target-platform`（默认 `['ohos-arm64']`，[`build_hap.dart:41`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L41)），`shouldCodesign` 来自 `--codesign`（默认 true，`:48`）。

**调用者 2：`flutter run` 的自动构建。** `OhosDevice.startApp`（[`ohos_device.dart:212`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L212)）内，把 `devicePlatform` 映射成 `OhosArch`（`:233-238`）后，在 `if (!prebuiltApplication)` 分支里调 `await ohosBuilder?.buildHap(...)`（`:262`），`target: mainPath ?? 'lib/main.dart'`，并额外传 `enableImpellerFlag: debuggingOptions.enableImpeller.asBool` 与 `shouldCodesign: true`。**这是 `flutter run` 与 `flutter build hap` 唯一的构建共用点**——同一个 builder、同一个方法，差别只在 `OhosBuildInfo` 的构造参数与「跑完还要不要装」。

**容易被忽略的文件 1：`build_env.dart`（13 行）。** 只有一个 `class BuildEnv`（`:8`）带两个 `final String` 字段 `ohpmHome` / `localEngine`。**全仓 `grep BuildEnv` 只有它自己的定义，没有任何引用**——是迁移遗留的死代码。读这条流程时看到它不要以为有隐藏的「环境注入」步骤。

**容易被忽略的文件 2：`ohos_plugins_manager.dart`（219 行）。** 它是**只有 Dart 路线才调**的插件接线器（[`ohos_builder.dart:410-412`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L410-L412)、`:427-431`），四个成对的「加/删」操作：
- `checkOhosPluginsDependencies`（`:21`）——把 `@ohos/flutter_ohos` 固定成 `har/flutter.har`，逐个插件写 `dependencies[plugin.name] = 'file:<相对或绝对 har 路径>'`，并清掉形如 `@ohos*<plugin>` 的废弃键。
- `addPluginsModules`（`:70`）——往工程级 `build-profile.json5` 的 `modules[]` 插插件。
- `addFlutterModuleAndPluginsSrcOverrides`（`:110`）/ `addFlutterModuleAndPluginsOverrides`（`:178`）——写 `overrides`：`@ohos/flutter_module` 指 `file:./<flutter_module 相对路径>`、`@ohos/flutter_ohos` 指 `file:./har/flutter.har`，插件指 har。
- `removePluginsModules`（`:145`）——构建后把插件模块从 `modules[]` 摘掉，**让工程回到干净状态**。

即：Dart 路线用「临时改 `build-profile.json5` / `oh-package.json5` → 构建 → 改回去」实现插件接入，而 TS 路线由 hvigor 插件在 `afterNodeEvaluate` 里 `setFlutterHarInOverrides`（[`flutter-hvigor-plugin.ts:162`](../../../flutter_ohos/packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts#L162)）动态完成——**同一件事的两代做法**。

**常见误解。** ① 以为 [`ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262) 是「重复调了一次 buildHap」——它在 `!prebuiltApplication` 分支内，与命令入口互不重叠。② 以为 `ohos_plugins_manager` 是 TS 路线的一部分——TS 路线只调 `installHvigorPlugin`，不碰这个文件。

### 阶段 K：一次 `flutter build hap` 的完整清单（TS 路线，模板新工程）

1. `hmosSdk == null` → `exitWithNoSdkMessage()`（[`build_hap.dart:69`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L69)）。
2. `getBuildInfo()` + `OhosBuildInfo`（`:72-77`）。
3. `ohosBuilder.buildHap` → `OhosHvigorBuilder.buildHap`（[`hvigor.dart:398`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L398)）。
4. `useHvigorDartBuilder` → false（[`hvigor.dart:403`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403)）。
5. `installHvigorPlugin`（[`hvigor_utils.dart:184`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L184)）：重写 `ohos/package.json` + `npm install`。
6. `hasEntryModule` 检查（[`hvigor.dart:413`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L413)），无 entry → `throwToolExit`。
7. `updateLocalProperties`（`:417`）写 `hwsdk.dir`/`flutter.sdk`/`versionName`/`versionCode`。
8. `parseData`（`:419`）→ `OhosBuildData.parseOhosBuildData`（[`application_package.dart:106`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/application_package.dart#L106)）读 `app.json5`/`module.json5`/`build-profile.json5`。
9. `setImpellerEnableFlag`（`:422`，仅 `enableImpellerFlag != null`）改 `buildinfo.json5` 的 `enable_impeller`。
10. `assembleHsps`（`:425`）先打共享包。
11. `getHvigorwPath(checkMod: true)`（`:426`）。
12. `assembleHap`（`:429` → [`hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138)）→ `hvigorwTask` → `hvigorw assembleHap -p product=<flavor> -p buildMode=<mode> --no-daemon -p FLUTTER_TARGET=... -p TARGET_PLATFORM=... -p DART_DEFINES=...`。
13. **hvigor 内部**：加载 `flutter-hvigor-plugin` → 注册 `<target>@FlutterTask` → `execSync('flutter assemble …')` → 拷 assets/`libapp.so` → v2 签名 → 产 HAP（黑盒）。
14. 回工具：`errorCode != 0` → `throwToolExit('assembleHap error!…')`（[`hvigor.dart:439-441`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L439-L441)）。
15. `shouldCodesign` 时 `checkOhosSignedInfo`（`:443-445` → `:336`）检查 `build-profile.json5` 或 `.sign/sign-config.json5` 里有没有 `signingConfigs`，没有就抛「请通过 DevEco Studio 配置调试签名」。
16. `OhosProject.getSignedFile(throwOnMissing: true)`（[`hvigor.dart:448`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L448) → [`project.dart:1265`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1265)）按 `module/build/<flavor>/outputs/<flavor>/<name>.hap` 规则拼路径；找不到就报「Hvigor build failed to produce an hap file」。
17. 复制到 `build/ohos/hap/<basename>`（[`hvigor.dart:456-462`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L456-L462)），`printStatus('✓ Built …')`（`:467`）。

Dart 路线的差异（对照）：第 5/9 步换成 `updateProjectVersion`（`:359`）+ `flutterBuildPre`（`:360`）；`flutter assemble` 由**工具**在 `flutterAssemble`（[`ohos_builder.dart:179`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L179)）里跑；assets/so/har 由工具自己拷（`:418`、`:420`）；`ohpm install` 跑两次；最后**不复制到 `build/ohos/hap`**，只打印 `entry/build/...` 下的原始路径（`:392-395`）。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `OhosWorkflow` | [`packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12) | dart | 平台登记：实现 Workflow 的 4 个可用性布尔量 |
| 2 | `Workflow` | [`packages/flutter_tools/lib/src/doctor_validator.dart:20`](../../../flutter_ohos/packages/flutter_tools/lib/src/doctor_validator.dart#L20) | dart | 抽象基类，只有 4 个 getter，无构建方法 |
| 3 | `OhosWorkflow: () => OhosWorkflow(` | [`packages/flutter_tools/lib/src/context_runner.dart:160`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L160) | dart | Workflow 注入点，Sdk 取自 globals.harmonySdk |
| 4 | `TargetPlatform.ohos => 'ohos',` | [`packages/flutter_tools/lib/src/build_info.dart:870`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L870) | dart | 枚举→平台名（4 行 :870-873） |
| 5 | `'ohos' => TargetPlatform.ohos,` | [`packages/flutter_tools/lib/src/build_info.dart:896`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L896) | dart | 平台名→枚举（4 行 :896-899） |
| 6 | `class OhosBuildInfo {` | [`packages/flutter_tools/lib/src/build_info.dart:413`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L413) | dart | buildInfo + targetArchs + impeller + codesign 的打包 |
| 7 | `enum OhosArch {` | [`packages/flutter_tools/lib/src/build_info.dart:779`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L779) | dart | 三个 ABI 枚举，沿用 Android 词表 |
| 8 | `getOhosArchForName` | [`packages/flutter_tools/lib/src/build_info.dart:944`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L944) | dart | `ohos-arm64` → `arm64_v8a` |
| 9 | `getOhosBuildDirectory` | [`packages/flutter_tools/lib/src/build_info.dart:1028`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_info.dart#L1028) | dart | `build/ohos` 输出根 |
| 10 | `isOhosEnabled` | [`packages/flutter_tools/lib/src/features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30) | dart | 基类默认 true；实现类在 [flutter_features.dart:18](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_features.dart#L18) 走 feature flag |
| 11 | `flutterOhosFeature` | [`packages/flutter_tools/lib/src/features.dart:144`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L144) | dart | `enable-ohos` 配置项，cache 条目的 feature 归属 |
| 12 | `_getHdcPath` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:25`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L25) | dart | hdc 三候选路径，按 API 从高到低 |
| 13 | `class OhosSdk implements HarmonySdk {` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:105`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L105) | dart | OpenHarmony SDK，API 号=数字目录名 |
| 14 | `initSdkVersionMap` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:181`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L181) | dart | OhosSdk：目录名数字 + 有 toolchains/ 才登记 |
| 15 | `initSdkVersionMap` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:346`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L346) | dart | HmosSdk：读 sdk-pkg.json 的 data.apiVersion（语义不同） |
| 16 | `class OhosValidator extends DoctorValidator {` | [`packages/flutter_tools/lib/src/ohos/ohos_doctor.dart:38`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_doctor.dart#L38) | dart | doctor 检查 SDK/ohpm/node/hvigorw 四项 |
| 17 | `class BuildEnv {` | [`packages/flutter_tools/lib/src/ohos/build_env.dart:8`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/build_env.dart#L8) | dart | 仅 ohpmHome/localEngine 两字段，全仓无引用 |
| 18 | `useHvigorTsBuilder` | [`packages/flutter_tools/lib/src/ohos/hvigor_utils.dart:211`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211) | dart | 判据：hvigorfile/include_flutter.ts 存在且含 flutter-hvigor-plugin |
| 19 | `useHvigorDartBuilder` | [`packages/flutter_tools/lib/src/ohos/hvigor_utils.dart:218`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L218) | dart | 判据取反，两套 builder 的唯一开关 |
| 20 | `installHvigorPlugin` | [`packages/flutter_tools/lib/src/ohos/hvigor_utils.dart:184`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L184) | dart | 重写 ohos/package.json 指向 packages/flutter_tools/hvigor + npm install |
| 21 | `updateLocalProperties` | [`packages/flutter_tools/lib/src/ohos/hvigor_utils.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L32) | dart | 写 hwsdk.dir/nodejs.dir/flutter.sdk/versionName/versionCode |
| 22 | `getFlavor` | [`packages/flutter_tools/lib/src/ohos/hvigor_utils.dart:123`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L123) | dart | 对照 build-profile.json5 校验 flavor，缺失回落 default |
| 23 | `abstract class OhosBuilder {` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32) | dart | 4 方法接口：hap/har/app/hsp |
| 24 | `buildHap` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:36`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L36) | dart | 接口方法 1/4 |
| 25 | `buildHar` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:43`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L43) | dart | 接口方法 2/4 |
| 26 | `buildApp` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:50`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L50) | dart | 接口方法 3/4 |
| 27 | `buildHsp` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:57`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L57) | dart | 接口方法 4/4（两实现均 UnimplementedError） |
| 28 | `class OhosDartBuilder implements OhosBuilder {` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:66`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L66) | dart | 旧版路线：工具自己 assemble + 拷贝 + ohpm |
| 29 | `flutterAssemble` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:179`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L179) | dart | 按模式选 target 名并调 buildSystem.build |
| 30 | `Future<void> buildHap({` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:347`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L347) | dart | Dart 路线 buildHap 实现 |
| 31 | `_logger.startProgress` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:357`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L357) | dart | Dart 路线进度条，与 [hvigor.dart:416](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L416) 互斥 |
| 32 | `flutterBuildPre` | [`packages/flutter_tools/lib/src/ohos/ohos_builder.dart:398`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L398) | dart | 插件接线 → assemble → 拷产物 → ohpm → hars/hsps 的总编排 |
| 33 | `class OhosHvigorBuilder implements OhosBuilder {` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:366`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L366) | dart | 外壳 builder，context 里注册的就是它 |
| 34 | `final OhosDartBuilder _ohosDartBuilder;` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:388`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L388) | dart | 组合而非继承的证据 |
| 35 | `useHvigorDartBuilder(project.ohos)` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:403`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L403) | dart | 分派点 1：buildHap |
| 36 | `useHvigorDartBuilder(project.ohos)` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:479`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L479) | dart | 分派点 2：buildHar |
| 37 | `useHvigorDartBuilder(project.ohos)` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:572`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L572) | dart | 分派点 3：buildApp |
| 38 | `_logger.startProgress` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:416`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L416) | dart | TS 路线进度条，与 [ohos_builder.dart:357](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L357) 互斥 |
| 39 | `getHvigorwPath` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:91`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L91) | dart | 工程内 hvigorw 优先，否则降级裸 'hvigorw' |
| 40 | `hvigorwTask` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:123`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L123) | dart | 唯一真正 spawn 进程处，throwOnError: true |
| 41 | `assembleHap` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:138`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L138) | dart | `hvigorw assembleHap -p product -p buildMode --no-daemon` |
| 42 | `assembleApp` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:167`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L167) | dart | `hvigorw assembleApp` |
| 43 | `assembleHar` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:196`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L196) | dart | `--mode module -p module=<name@flavor> assembleHar` |
| 44 | `assembleHsp` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:230`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L230) | dart | `--mode module -p module= assembleHsp` |
| 45 | `checkOhosSignedInfo` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:336`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L336) | dart | 无 signingConfigs 时提示去 DevEco 勾自动签名 |
| 46 | `_appendCommands` | [`packages/flutter_tools/lib/src/ohos/hvigor.dart:725`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L725) | dart | FLUTTER_TARGET/TARGET_PLATFORM/env config 统一转 -p |
| 47 | `ohosBuilder?.buildHap` | [`packages/flutter_tools/lib/src/commands/build_hap.dart:86`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L86) | dart | 调用者 1：命令入口 |
| 48 | `class BuildHapCommand extends BuildSubCommand {` | [`packages/flutter_tools/lib/src/commands/build_hap.dart:16`](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build_hap.dart#L16) | dart | `flutter build hap` 命令类，注册于 [build.dart:71](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/build.dart#L71) |
| 49 | `await ohosBuilder?.buildHap(` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262) | dart | 调用者 2：flutter run 的 startApp 自动构建 |
| 50 | `checkOhosPluginsDependencies` | [`packages/flutter_tools/lib/src/ohos/ohos_plugins_manager.dart:21`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_plugins_manager.dart#L21) | dart | 写 @ohos/flutter_ohos=har/flutter.har 与插件 har 依赖 |
| 51 | `class OhosBuildData {` | [`packages/flutter_tools/lib/src/ohos/application_package.dart:88`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/application_package.dart#L88) | dart | 解析 app.json5/module.json5/build-profile.json5 |
| 52 | `Directory get ohosRoot {` | [`packages/flutter_tools/lib/src/project.dart:1188`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1188) | dart | module 工程取 .ohos，否则取 ohos |
| 53 | `static File getSignedFile({` | [`packages/flutter_tools/lib/src/project.dart:1265`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1265) | dart | 按 flavor/shouldCodesign 拼产物路径，throwOnMissing 可抛 |
| 54 | `class OhosAotBundle extends Target {` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:60`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L60) | dart | 只搬运 {BUILD_DIR}/<abi>/app.so |
| 55 | `class OhosAot extends AotElfBase {` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:134`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L134) | dart | AOT 真正触发点，依赖 KernelSnapshot |
| 56 | `AotOhosAssetBundle` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:253`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L253) | dart | 只改 name 的 asset bundle 子类 |
| 57 | `abstract class OhosAssetBundle extends Target {` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:266`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L266) | dart | 抽象基类，build() 已实现（debug 三件套 + copyAssets） |
| 58 | `DebugOhosApplication` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:19`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L19) | dart | debug 目标 `debug_ohos_application` |
| 59 | `var ohosTargets = <Target>[` | [`packages/flutter_tools/lib/src/build_system/targets/ohos.dart:49`](../../../flutter_ohos/packages/flutter_tools/lib/src/build_system/targets/ohos.dart#L49) | dart | 7 个 target 汇总，被 [assemble.dart:91](../../../flutter_ohos/packages/flutter_tools/lib/src/commands/assemble.dart#L91) 展开注册 |
| 60 | `EntryAbility` | `packages/flutter_tools/templates/app/ohos.tmpl/entry/src/main/ets/entryability/EntryAbility.ets.tmpl:5` | ets | app 模板产出的 UIAbility，extends FlutterAbility |
| 61 | `FlutterPage` | `packages/flutter_tools/templates/app/ohos.tmpl/entry/src/main/ets/pages/Index.ets.tmpl:16` | ets | app 模板首页把 FlutterPage 塞进 XComponent 宿主 |
| 62 | `FlutterPlugin` | `packages/flutter_tools/templates/plugin/ohos.tmpl/src/main/ets/components/plugin/pluginClass.ets.tmpl:11` | ets | plugin 模板骨架 implements FlutterPlugin, MethodCallHandler |
| 63 | `GeneratedPluginRegistrant` | `packages/flutter_tools/templates/module/ohos/module_library/flutter_module.tmpl/index.ets:1` | ets | module 模板导出的总注册入口 |
| 64 | `_writeOhosPluginRegistrant` | [`packages/flutter_tools/lib/src/flutter_plugins.dart:937`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_plugins.dart#L937) | dart | 生成 entry/src/main/ets/plugins/GeneratedPluginRegistrant.ets |

## 5. 三语言边界说明

**本流程主体 100% 在 Dart 侧，运行期不跨 ArkTS 边界。** 理由逐条：

1. **`flutter build hap` 的执行期没有 ets 参与。** 工具链做的全部事情是：读 json5（`app.json5`/`module.json5`/`build-profile.json5`/`oh-package.json5`）、拼 `-p KEY=VALUE`、spawn `hvigorw` 与 `ohpm`/`npm`、复制文件、读产出路径。ArkTS 编译在 hvigor 进程内部，**本流程不进入**（明确 scope_out）。
2. **ets 只出现在「生成」方向，不在「执行」方向。** 四处模板里的 `.ets.tmpl`（锚点 60-63）是 `flutter create` 的**输出文本**，工具只是变量替换，不解析 ArkTS。唯一的「已知结构」是 `GeneratedPluginRegistrant.ets` 的生成（[`flutter_plugins.dart:937`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_plugins.dart#L937)）——按插件列表拼 import 与 `registerWith`，仍是字符串模板级别。
3. **与 C++ 的边界同样不跨越。** 本流程涉及的 `.cpp`/`.h` 只有 engine 侧（`copyFlutterRuntime` 拷的是预编译 `.har`，`Artifact.flutterEngineHar` → `flutter.har`），工具链**不编译引擎**，也不读 engine 源码。因此本流程**没有 ets↔cpp 成对锚点**：一条 ets 运行时调用链（`EntryAbility` → `FlutterPage` → `libflutter.so`）属于 FLOW-04/FLOW-05。
4. **唯一的「跨语言契约」是 `-p` 参数表。** 工具写（[`hvigor.dart:725`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L725) `_appendCommands`），TS 插件读（`packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts` 的 `getParameter('FLUTTER_TARGET', …)` 等）。这是一条 **Dart ↔ TypeScript** 的隐式 ABI，不是 Dart ↔ ArkTS。它没有 schema、没有版本号，改一侧必须同步改另一侧——**这是本流程最脆的接缝**。
5. **另一条跨语言契约是「文件内容判据」。** `useHvigorTsBuilder` 用 `contains('flutter-hvigor-plugin')`（[`hvigor_utils.dart:215`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L215)）去读 TypeScript 文件内容。工具不懂 TS 语法，只做子串匹配；把 hvigorfile 里的 import 注释掉仍会命中。

## 6. 与 Android/iOS 实现的差异

| 维度 | Android | iOS | OHOS |
|---|---|---|---|
| Builder 抽象 | `abstract class AndroidBuilder`（[`android/android_builder.dart:14`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_builder.dart#L14)），5 个方法 | **无 builder 抽象**，直接 `buildXcodeProject(...)`（[`ios/mac.dart:131`](../../../flutter_ohos/packages/flutter_tools/lib/src/ios/mac.dart#L131)） | `abstract class OhosBuilder`（[`ohos_builder.dart:32`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L32)），4 个方法 |
| 实现数量 | 1 个：`AndroidGradleBuilder`（[`android/gradle.dart:160`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/gradle.dart#L160)），[`context_runner.dart:100`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L100) 注册 | 函数式 | **2 个**：`OhosDartBuilder` + `OhosHvigorBuilder`，但 context 只注册后者（[`context_runner.dart:124`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L124)） |
| 路线选择 | 无（只有一套） | 无 | **运行期按工程文件内容判据切换**（[`hvigor_utils.dart:211/218`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L211)），3 个分派点 |
| 构建驱动 | `gradlew`，`GradleUtils.getExecutable` 会 `injectGradleWrapperIfNeeded`（[`gradle_utils.dart:209-211`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/gradle_utils.dart#L209-L211)）**自动补 wrapper** | `xcodebuild` | `hvigorw`，**不注入**；找不到就降级裸名（[`hvigor.dart:100-102`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L100-L102)） |
| `flutter assemble` 由谁跑 | 工具先跑 assemble，Gradle 消费产物 | 工具先跑 assemble | **两条路**：Dart 路线工具跑（[`ohos_builder.dart:416`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L416)）；TS 路线 hvigor 插件跑（[`flutter-hvigor-plugin.ts:302`](../../../flutter_ohos/packages/flutter_tools/hvigor/src/plugin/flutter-hvigor-plugin.ts#L302)）——**控制权反转** |
| 产物定位 | `outputs/apk/...`，配合 `buildGradleApp` 的重试与 gradle 错误映射 | `Runner.app` / `.xcarchive` | `getSignedFile` 按 `build/<flavor>/outputs/<flavor>/` 拼，**只做 `existsSync` + throwToolExit**，无重试、无错误分类 |
| 版本号写入 | Gradle 属性 / `local.properties` | `Info.plist` / xcconfig | 直接改 `AppScope/app.json5` 的 `versionCode`/`versionName`（[`hvigor_utils.dart:155`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L155)）；TS 路线由插件改 `appJsonOpt` |
| 签名检查 | Gradle 内 | 有 `getCodeSigningIdentityDevelopmentTeam` 交互 | `checkOhosSignedInfo`（[`hvigor.dart:336`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L336)）只**检查配置是否存在**，缺失时让用户去 DevEco 勾「Automatically generate signature」——工具**不代签** |
| 包管理器 | Gradle + Maven | CocoaPods/SPM | **两套**：`ohpm install --all`（依赖）+ `npm install`（hvigor 插件） |
| 平台名 | `android-arm64` 等 | `ios` | `ohos-arm64` 等 + 无后缀 `ohos` |
| 命令数 | `build apk` / `build appbundle` / `build aar` | `build ios` / `build ipa` / `build ios-framework` | `build hap` / `build app` / `build har` / `build hsp`（后者未实现） |
| 插件接入 | Gradle 依赖 + `GeneratedPluginRegistrant.java` | Podfile + `.m` 注册 | Dart 路线：临时改 `build-profile.json5`/`oh-package.json5` 再改回（`ohos_plugins_manager.dart`）；TS 路线：插件 `setFlutterHarInOverrides` 动态注入 |

**一句话总结差异**：Android/iOS 是「**一套构建系统 + 工具单向驱动**」；OHOS 是「**两代构建方式并存 + 工具与 hvigor 插件双向驱动**」，并且用一条脆弱的文件内容判据在两者间自动切换。`OhosBuilder` 抽象的存在理由与 `AndroidBuilder` 不同：后者为了测试替身，前者为了**兼容两代工程**。

## 7. 与其他流程的衔接

- **来自 FLOW-01（H-MAP-TO-TOOL）**：地图给出 `packages/flutter_tools/lib/src/ohos/` 13 文件与 `templates/` 4 处模板位置，本流程从 `OhosWorkflow`（[`ohos_workflow.dart:12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L12)）与 `OhosBuilder` 注册点（[`context_runner.dart:124`](../../../flutter_ohos/packages/flutter_tools/lib/src/context_runner.dart#L124)）接手。
- **去 FLOW-03（H-TOOL-TO-BUILD）**：`flutter run` 在设备侧 `startApp` 内发现 `!prebuiltApplication` 时，直接调 `ohosBuilder.buildHap`（[`ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262)），把 `OhosBuildInfo`（含单架构 `OhosArch`、`enableImpellerFlag`、`shouldCodesign: true`）与 `mainPath` 交给本流程。**这条边说明「构建」在 run 流程里是被设备层的 `startApp` 反向调起的**，不是 run 的前置步骤。
- **去 FLOW-03（H-BUILD-TO-DEPLOY）**：本流程的出口是 `OhosProject.getSignedFile`（[`project.dart:1265`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1265)）返回的已签名 HAP 文件路径（TS 路线还会复制到 `build/ohos/hap/`）；FLOW-03 的 hdc 安装直接消费这个路径。**契约是「路径 + 文件已存在」**，内容是 hvigor 的黑盒产物。
- **不涉及的边**：`H-INIT-*`（引擎启动）、`H-ARKTS-*`（宿主层）、`H-VSYNC-*`、`H-RENDER-*`、`H-SURFACE-*` 均属运行期，与本流程无调用关系。

## 8. open_questions

1. **`installHvigorPlugin` 每次都删包重装。** [`hvigor_utils.dart:197-208`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor_utils.dart#L197-L208) 无条件 `deleteSync` + 重写 `package.json` + `npm install`，没有「已安装则跳过」的判断。重复 `flutter build hap` 的成本、离线环境下的表现、以及并发构建时对 `ohos/package.json` 的写竞争，都未验证。
2. **两条路线的输出目录语义不一致。** TS 路线把 HAP 复制到 `build/ohos/hap/`（[`hvigor.dart:456-462`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L456-L462)），Dart 路线只打印 `entry/build/<flavor>/outputs/...` 的原始路径（[`ohos_builder.dart:392-395`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L392-L395)），**不复制**。同一台机器上切换工程形态后，`build/ohos/hap/` 可能残留旧产物。是否有意为之（Dart 路线视为 legacy，不再保证统一出口）？
3. **`sdkVersionMap` 是模块级全局可变状态，被两个语义不同的 `initSdkVersionMap` 共用。** `OhosSdk`（`:181`）按目录名登记、`HmosSdk`（`:346`）按 `sdk-pkg.json` 登记，两者写同一张 `SplayTreeMap`（`:22`）。`locateHarmonySdk` 会**依次调用两者**（`OhosSdk.localOhosSdk()` 里已 `initSdkVersionMap`，随后 `HmosSdk.localHmosSdk()` 又填一遍），后者的条目可能污染前者的 `_getHdcPath` 查找。真实命中顺序未实测。
4. **`_getHdcPath` 依赖「表已填充」这一前置条件。** 它只遍历 `sdkVersionMap`，不自己扫盘。若某个调用路径在没有先 `locateHarmonySdk()` 的情况下取 `hdcPath`（getter 是 lazy 的，见 [`ohos_sdk.dart:117`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L117)），表为空会静默返回 `null`。调用顺序是否有全局保证，未能证明。
5. **`buildHsp` 已注册但未实现。** `build.dart:73` 把 `BuildHspCommand` 挂进了 `build` 子命令，而 [`hvigor.dart:562-563`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hvigor.dart#L562-L563) 与 [`ohos_builder.dart:484-485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_builder.dart#L484-L485) 都是 `throw UnimplementedError()`。`flutter build hsp` 必然崩溃并打印未捕获异常。保留入口（而非隐藏命令）的意图不明。
6. **`OhosBuildData.hasEntryModule` 恒 false**（[`application_package.dart:96`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/application_package.dart#L96)），而实际判定走 `moduleInfo.hasEntryModule`（`:192`）。该字段是否为残留、有无外部调用者，未穷尽。
7. **`BuildEnv`（[`build_env.dart:8`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/build_env.dart#L8)）全仓零引用。** 13 行、两个字段，`grep BuildEnv` 只有定义本身。迁移遗留？
8. **模板命名不一致。** `app/ohos.tmpl`、`plugin/ohos.tmpl`、`plugin_ffi/ohos.tmpl` 带 `.tmpl` 后缀，而 `module/ohos` 不带；[`template.dart:277`](../../../flutter_ohos/packages/flutter_tools/lib/src/template.dart#L277) 的过滤条件是 `startsWith('ohos.tmpl')`。`module/ohos` 走的是 [`project.dart:1343`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1343) 的 `_overwriteFromTemplate` 另一条路，所以现在能工作；但如果有人把 `module/ohos` 改名成 `module/ohos.tmpl`，`_overwriteFromTemplate` 里 `Template.fromName('module/ohos')` 的路径就会失配。这个耦合是否有测试保护，未知。
9. **同一工程反复切换形态时的中间产物污染。** 两分支都落 `build/ohos/`（`getOhosBuildDirectory`），且都用同名 target（`debug_ohos_application` / `ohos_aot_bundle_*`），但 Dart 路线额外把 `app.so` 拷进 `entry/libs/<abi>/libapp.so` 并拷 `har/flutter.har`，TS 路线则由插件拷 `libs/<arch>/libapp.so`。`build/ohos/intermediates/flutter/<product><Mode>`（插件侧 `:304`）与工具侧 `getOhosBuildDirectory()` 是否是同一目录，未比对。
10. **版本串来源。** 本 checkout 仓库根**没有 `version` 文件**（上游有），`git describe --tags` 为 `3.35.7+ohos-1.0.7-13-gcf811c87cd6`。工具侧读版本的地方（`flutterVersion`）在当前树下会走哪条分支、是否影响 `flutter --version` 与 cache stamp 判断，未验证。
