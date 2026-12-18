---
doc_id: FLOW-02
title: 项目创建与构建产物流水线
owner: flow-build
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "CreateCommand 模板渲染：template.dart 的 TemplatePathProvider/Template.fromName/Template.merged/Template.render，templates/app 目录结构，--platforms 如何映射成 templateContext 的六个布尔位"
  - "CreateBase mixin 的 renderTemplate/renderMerged/generateApp、.metadata 写入点（FlutterProjectMetadata.writeFile）、pubspec.yaml / analysis_options.yaml / pubspec.lock 的生成与 pub get"
  - "build_system 抽象：Target/Environment/BuildSystem/CompositeTarget/Node 的职责边界，FlutterBuildSystem.build 与 buildIncremental 两条路径"
  - "依赖图求解：Target.dependencies → Node 树 → _BuildInstance.invokeTarget 的并集式递归 + AsyncMemoizer 去重；checkCycles 的环检测；CompositeTarget 如何把多目标合成一次 build"
  - "增量判据：FileStore 的 hash/timestamp 双策略、stamp 文件（{target}.stamp）的 inputs/outputs/buildKey、depfile（.d）的读取与写出、outputs.json 与 shared build directory"
  - "assemble 命令门面：--define/-d 与 --dart-define 到 Environment.defines 的转换、--output/--depfile/--build-inputs/--build-outputs 的 CLI 契约、createTargets 的目标名查找与 ExtensionTarget 扩展"
  - "编译目标：KernelSnapshot 调用 KernelCompiler.compile → frontend_server 协议（_commandToStartFrontendServer、buildModeOptions、--output-dill/--depfile/--filesystem-root/--incremental）；app.dill 与 app.so 的路径差异"
  - "AOT：AotElfBase/AotElfProfile/AotElfRelease/AotAssemblyBase → AOTSnapshotter.build → gen_snapshot（--snapshot_kind=app-aot-elf / app-aot-macho-dylib）"
  - "资源：ManifestAssetBundle.build、copyAssets、CopyAssets/AndroidAssetBundle/IosAssetBundle、AssetManifest.bin、FontManifest.json、shader（AssetKind.shader 与 ShaderCompiler）与 icon tree shaking 的打包时机"
  - "平台边界：Android 侧 AndroidGradleBuilder.buildApk/buildAab → buildGradleApp → gradle 任务 assembleRelease/bundleRelease；Gradle 插件里 BaseFlutterTaskHelper 反向调 flutter assemble；iOS/macOS 侧 buildXcodeProject → xcodebuild，以及 xcode_backend.dart 调 assemble 的 target 名"
  - "产物落点：build/ 下 app/outputs/flutter-apk、app/outputs/bundle、intermediates/flutter/<variant>/、flutter_assets/、.dart_tool/flutter_build/<md5>/ 的路径拼接证据；--build-number/--dart-define 进产物的三条通道"
  - "产物注册：artifacts.dart 中 gen_snapshot / flutter_tester / frontend_server_aot.dart.snapshot / dartaotruntime 的枚举与路径解析"
scope_out:
  - "热重载增量编译（ResidentCompiler.recompile 协议、DevFS 增量同步、app.dill.incremental.dill），归 FLOW-03"
  - "引擎 AOT 快照内部（gen_snapshot 如何做 TFA、如何生成 ELF、dart_snapshot.cc 的加载细节），本篇只到 AOTSnapshotter 交参数给 gen_snapshot 为止"
  - "Gradle 与 Xcode 自身的构建逻辑（AGP 的 variant 装配、xcodebuild 的编译链），本篇只给 flutter_tools 与宿主构建系统的交接边界"
  - "flutter_tools 命令生命周期（bin/flutter → runner.dart → FlutterCommandRunner → verifyThenRunCommand），归 FLOW-01"
  - "Web 的 dart2js/dart2wasm 编译细节，归 FLOW-10；本篇只确认 web 侧产物同样由 build_system 的 Target 产出"
  - "引擎侧 FlutterEngine/Shell 的启动与 isolate 创建，归 FLOW-04；本篇只在第 5 节给出「产物被谁消费」的交接锚点"
entry_anchor: "CreateCommand.runCommand @ packages/flutter_tools/lib/src/commands/create.dart:321"
exit_anchor:  "AOTSnapshotter.build @ packages/flutter_tools/lib/src/base/build.dart:115"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-CMD-TO-BUILD"
    from: "FlutterCommand.verifyThenRunCommand 完成 cache 更新（_cache.updateAll）与 validateCommand 后，命令进入 runCommand 模板方法；build 侧从此接过控制权，assemble 是 build_system 的唯一 CLI 门面"
    to:   "AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BUILD-TO-HOTRELOAD"
    from: "首次构建由 KernelSnapshot 产出 {BUILD_DIR}/app.dill 并随 flutter_assets 部署到设备，进程存活后进入重载阶段；本条交出的是「一份已就绪的 kernel + assets 现场」"
    to:   "HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-TOOL-TO-ENGINE"
    from: "构建产物 app.so / kernel_blob.bin + flutter_assets 被 Gradle 打进 APK，宿主 FlutterActivity 构造 FlutterEngine 时由引擎按 precompiled/JIT 分支加载（engine 侧见第 5 节）"
    to:   "FlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205"
unverifiable:
  - "本树没有 bin/cache、没有 build/ 目录、没有引擎 out/，因此任何「跑一次 flutter create / flutter build apk 会看到什么目录」的观察都无法进行。本篇第 7 节的目录结构全部由 Dart 侧路径拼接语句（childDirectory/childFile/path.join）反推，不是目录观测"
  - "本树没有 bin/internal/engine.version 与 bin/internal/dart_sdk.version，Engine 版本改由 bin/internal/content_aware_hash.sh 现算；因此「构建用的是哪个引擎 revision」在静态树里无法确定，只能确认 artifacts.dart 从 bin/cache/artifacts/engine/<platform>-<mode> 取件"
  - "本树没有 packages/flutter_tools/.dart_tool/package_config.json（无 pub cache），因此 templates/ 里的 .img.tmpl 图片模板（flutter_template_images 包）无法解析：TemplatePathProvider.imageDirectory 会 loadPackageConfig 后取 flutter_template_images 的 packageUriRoot，本树该包不可得，图片类产物不在可验证范围"
  - "ninja 的生成与消费是**分处两侧**的，且本篇实测到一条反直觉结论：packages/flutter_tools/lib/src/build_system/ 下**没有任何 ninja 生成代码**（全目录 grep 'ninja' 零命中，git log -S 'ninja' 对该目录亦零命中）。build_system 的「图→可执行调度」不是生成 ninja 文件，而是进程内 Node 树递归（第 4 节）。真正调用 ninja 的只有桌面宿主：linux/build_linux.dart:255 的 ninja -C <buildDir> install，而 build.ninja 由 CMake 生成（linux/build_linux.dart:213 的 -G Ninja）。因此「Target 依赖图变成 ninja」这一说法在本版本**不成立**，详见第 4 节与 open_questions"
  - "frontend_server 的**源码**不在本树：engine/src/flutter/flutter_frontend_server/ 只有 BUILD.gn、pubspec.yaml、test/，没有 lib/。其真实源码在 Dart SDK 的 pkg/frontend_server（由 DEPS 拉取，engine/src/flutter/third_party/dart 在本树不存在）。因此「frontend_server 内部如何做增量、如何写 depfile」只能到 CLI 参数边界（compile.dart:361-410）为止"
  - "gen_snapshot 是 C++ 可执行这一点可由 engine/src/flutter/BUILD.gn:120 与 lib/snapshot/BUILD.gn:46 的 GN 依赖（$dart_src/runtime/bin:gen_snapshot($host_toolchain)）确认，但其 C++ 源码（dart_src/runtime/bin）在本树不存在（third_party/dart 缺失），因此「gen_snapshot 内部如何把 dill 变成 ELF」不可验证"
  - "真实 APK/AAB/IPA/App.framework 的二进制内容与体积、Gradle/Xcode 的实际编译耗时与增量命中率，全部不可测（无构建产物、无工具链、且禁止编译）"
  - "Android SDK / Xcode / Visual Studio / CMake / ninja 二进制本身是否存在于本机未验证；本篇只引用 flutter_tools 中对它们的调用与报错分支"
  - "Engine 侧 isolate 加载产物（对 AOT 走 CreateForAppSnapshot、对 JIT 走 CreateForKernel）的运行时行为无法观测；本篇第 5 节的结论来自 android_shell_holder.cc:326-356 的控制流阅读"
open_questions:
  - "【契约偏差，需总控裁定】plan/02-agent-prompts.md 的 FLOW-02 提示词写「`build_system.dart` 的 `Target`/`BuildSystem`/`Environment`/`Source` 抽象 … ninja 生成与 `--filesystem-root`/depfile 增量判据」，并要求回答「Target 依赖图是怎么被解析成 ninja 的？谁是拓扑排序的执行者？」。实测：build_system 全目录无 ninja 生成代码，调度由 build_system.dart:1000 的 _BuildInstance.invokeTarget 进程内递归完成；ninja 只出现在桌面宿主（linux/build_linux.dart:255、linux/build_linux.dart:213 的 -G Ninja、linux/linux_doctor.dart:129 的 kNinjaBinary）。历史上该目录也从未有过 NinjaBuildSystem（git log --all -S'NinjaBuildSystem' 零命中，全仓 99225 个 commit）。建议总控把提示词中的「ninja 生成」改为「进程内 Node 树调度」，本篇按实测写"
  - "【契约偏差，需总控裁定】plan/02-agent-prompts.md 写「模板来源（templates/app、templates/app_shared）」。实测本树 packages/flutter_tools/templates/ 下**没有 app_shared**；它已在 0ffc4ce00ea（2024-12-23，'Remove --template=skeleton and add a placeholder error message instead'）被**合并回 app**：该 commit 的 stat 显示 templates/{app_shared => app}/... 的重命名，提交信息明写 'Merges app_shared back into app (no longer required now that skeleton is removed)'。本篇按 templates/app 写"
  - "【契约偏差，需总控裁定】plan/02-agent-prompts.md 写「iOS 走 lib/src/ios/xcode.dart」。实测 lib/src/ios/ 下**没有 xcode.dart**，只有 application_package/devices/ios_deploy/lldb/mac.dart/xcode_build_settings.dart/xcodeproj.dart 等；真正的 buildXcodeProject 在 lib/src/ios/mac.dart:121，lib/src/macos/xcode.dart 是 macOS 侧的另一份实现。本篇按 ios/mac.dart 写"
  - "【契约偏差，需总控裁定】任务里提示「实测该文件里没有 buildGradleApp，自己 grep 真实入口」。实测 android/gradle.dart 里**是有** buildGradleApp 的（android/gradle.dart:497，另有 :245/:266 两处调用点），全文件 3 处命中。契约里 exit_anchor 的替代项 assemble.dart:401 无误，但「没有 buildGradleApp」这一前提不成立，本篇据实记录"
  - "FileStore 的两种策略在两条 build 路径上**不一致**：FlutterBuildSystem.build 用默认的 FileStoreStrategy.hash（build_system.dart:748 构造 FileStore 未传 strategy，默认值见 file_store.dart:92），而 buildIncremental 显式传 FileStoreStrategy.timestamp（build_system.dart:838）。buildIncremental 只在 ResidentRunner 的热重载路径使用，因此「同一棵树里同时存在 hash 与 timestamp 两种增量判据」。这是有意为之（热重载要求快）还是历史遗留，代码注释未说明"
  - "depfile 的失效面：node.computeChanges 在 missingDepfile 为 true 时被短路（build_system.dart:1042 的 !node.missingDepfile && …），改为 target 跑完后再 diffFileList（:1071-1073）。这意味着**第一次构建后若 depfile 写失败，第二次构建会把整个 target 重跑一次**，而不是报错。depfile 由各 target 自己 writeToFile（如 android.dart:317-320），漏写是静默降级，无断言。这正是「增量最容易失效的一步」候选之一（第 4 节给判据）"
  - "asset.dart:678 会往 depfile 里塞一个 DOES_NOT_EXIST_RERUN_FOR_WILDCARD$suffix 的假文件（注释指向 issue #56466），目的是让 Gradle 不跳过任务。suffix 取自 Object().hashCode，因此**每次构建这个文件名都变**——这等价于宣布「含 wildcard 资源的工程永久全量重建」。这是有意牺牲增量换正确性，但没有开关"
  - "Environment 的 buildDir 是 {rootBuildDir}/{md5(engineVersion + 排序后的 defines 键值 + outputDir)}（build_system.dart:376-392）。也就是说**改任何一个 -d 定义都会换一个全新的 build 目录**，旧目录不清理、靠 outputs.json + trackSharedBuildDirectory 做垃圾回收。多个并行构建（如同时 debug/profile）会不会互相删掉对方的产物，只从 _deleteStaleOutputs 的实现看不出并发保护"
  - "CompositeTarget（build_system.dart:282）的 build 是空实现，只靠 dependencies 展开；而 assemble 在 targets.length > 1 时才用它（assemble.dart:435）。它的 name 固定是 '_composite'，因此 stamp 文件永远叫 _composite.stamp，与具体目标组合无关——换了目标组合但 buildKey 不变时，这个 stamp 会不会误判？target.buildKey 默认 null（build_system.dart:167），CompositeTarget 未覆盖"
  - "kernel_snapshot 的 buildKey 为 null（Target.buildKey 默认值），意味着 app.dill 的失效**只靠 inputs 的 hash/timestamp**。而 inputs 里包含 '{FLUTTER_ROOT}/packages/flutter_tools/lib/src/build_system/targets/common.dart' 这个源文件本身（common.dart:143-145），这等于「工具源码一改就全量重编 kernel」——是有意让工具改动触发重建，还是为了让 CI 稳定而复用？注释未说明"
  - "同一份 Dart 代码的 debug/profile/release 差异，代码上分散在 4 处而非 1 处：compile.dart:222-250 的 buildModeOptions（-Ddart.vm.product/profile、--enable-asserts）、common.dart:285/287/290/292 的四个布尔（aot / trackWidgetCreation / initializeFromDill / linkPlatformKernelIn）、bundle_builder.dart:112 的 target 选择、以及 android.dart:114/147/161 的三个 application target。想完整回答「三套产物差在哪」必须同时读这 4 处，没有任何单一函数能一眼看全"
  - "frontend_server 的启动方式是二选一（compile.dart:437-470）：给 frontendServerStarterPath 就用 engineDartBinary 跑源码，否则用 dartaotruntime 跑 frontend_server_aot.dart.snapshot。前者只服务于 --frontend-server-starter-path（测试/调试用），后者是常规路径。这意味着**同一份 Dart 代码在两种启动方式下 frontend_server 的版本可能不同**（一个是本地源码、一个是随引擎发布的 AOT 快照），但代码里没有任何版本一致性校验"
---

## 1. 一句话总览

`flutter create` 只做**文本渲染**（把 `packages/flutter_tools/templates/app/**` 里的 `.tmpl` 文件按 mustache 上下文展开成磁盘上的工程，不含任何二进制、不碰引擎），它产出的 `pubspec.yaml` + `.metadata` + 平台目录是后续一切构建的**输入合同**；真正的构建是一条 `BuildSystem.build(Target, Environment)` 的进程内**依赖图递归**——`AssembleCommand`（或被 Gradle/Xcode 反向调起的 `flutter assemble`）把 `-d key=value` 灌进 `Environment.defines`，`Target._toNode` 套 `checkCycles` 后得到一棵 `Node` 树，`_BuildInstance.invokeTarget` 用 `Future.wait + AsyncMemoizer` 做**并集式并发递归**（不是拓扑排序、也不生成 ninja 文件），每个 `Target` 靠 `stamp` 文件 + `FileStore`（hash 或 timestamp）+ depfile 判断能否跳过；主干是 `KernelSnapshot`（Dart → `app.dill`，经 frontend_server）→ `AotElfBase`/`AotAssemblyBase`（`app.dill` → `app.so`/`App.framework/App`，经 gen_snapshot）→ `AndroidAssetBundle`/`IosAssetBundle`（资源 + 清单 → `flutter_assets/`），最后由宿主构建系统（Gradle 的 `assembleRelease`、xcodebuild）把 flutter_tools 交出的中间目录**收编**进 APK/AAB/IPA。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant User as UserShell
    participant CreateCmd as CreateCommand.runCommand
    participant TBase as CreateBase.generateApp
    participant Tmpl as Template.render
    participant Meta as FlutterProjectMetadata.writeFile
    participant Pub as pub.get
    participant Asm as AssembleCommand.runCommand
    participant Env as Environment
    participant BS as FlutterBuildSystem.build
    participant Node as _BuildInstance.invokeTarget
    participant KS as KernelSnapshot.build
    participant KC as KernelCompiler.compile
    participant FS as frontend_server
    participant AOT as AotElfBase.build
    participant GS as AOTSnapshotter.build
    participant CA as AndroidAssetBundle.build
    participant MB as ManifestAssetBundle.build
    participant Gradle as AndroidGradleBuilder.buildGradleApp
    participant GTask as BaseFlutterTaskHelper (gradle plugin)

    User->>CreateCmd: flutter create --platforms=android,ios,web myapp
    CreateCmd->>CreateCmd: _getProjectType / validateProjectDir / stringsArg('platforms')
    CreateCmd->>CreateCmd: createTemplateContext(android:true, ios:true, web:true, ...)
    CreateCmd->>TBase: generateApp(['app','app_test_widget'], dir, context)
    TBase->>Tmpl: renderMerged → Template.merged → Template.render
    Tmpl-->>TBase: 写 lib/main.dart / pubspec.yaml / analysis_options.yaml / android.tmpl→android/ ...
    TBase->>Meta: populate(platforms) + writeFile()  (生成 .metadata)
    CreateCmd->>Pub: pub.get(context: PubContext.create)
    CreateCmd->>CreateCmd: _generatePubspecLock + ensureReadyForPlatformSpecificTooling
    Note over CreateCmd,Pub: create 全程不读 Artifacts、不碰 app.dill —— 不需要引擎

    User->>Asm: flutter build apk  (--release)
    Asm->>Env: _createEnvironment()  (defines = _parseDefines(-d ...) , outputDir, buildDir=.dart_tool/flutter_build)
    Asm->>Asm: createTargets() → 按名字查 _kDefaultTargets → CompositeTarget
    Asm->>BS: build(target, environment, buildSystemConfig)
    BS->>BS: checkCycles(target, environment)
    BS->>Node: invokeTarget(target._toNode(environment))
    Node->>Node: Future.wait(dependencies.map(invokeTarget)) + AsyncMemoizer 去重
    Node->>KS: KernelSnapshot.build
    KS->>KC: compile(aot: buildMode.isPrecompiled, outputFilePath: app.dill)
    KC->>FS: dartaotruntime frontend_server_aot.dart.snapshot --output-dill=... --depfile=...
    FS-->>KS: app.dill + kernel_snapshot_program.d
    Node->>AOT: AotElfBase.build (profile/release) 
    AOT->>GS: AOTSnapshotter.build(mainPath: app.dill, outputPath: buildDir)
    GS->>GS: gen_snapshot --snapshot_kind=app-aot-elf --elf=.../app.so
    Node->>CA: AndroidAssetBundle.build (debug) 或 AotAndroidAssetBundle
    CA->>MB: copyAssets → assetBundle.build(...)
    MB-->>CA: flutter_assets/ + AssetManifest.bin + FontManifest.json + flutter_assets.d
    Node-->>BS: BuildResult(success, inputFiles, outputFiles, performance)
    BS-->>Asm: BuildResult
    Asm-->>User: --depfile / --build-outputs 落盘

    User->>Gradle: (Android) flutter build apk 的宿主阶段
    Gradle->>Gradle: getAssembleTaskFor(buildInfo) → assembleRelease
    Gradle->>GTask: gradle 执行 assembleRelease
    GTask->>Asm: 反向调 `flutter assemble -dBuildMode=release -dTargetPlatform=android <ruleName>`
    GTask->>GTask: CopyFlutterAssetsTask / CopyFlutterJniLibsTask 从 intermediateDir 收编
    Gradle-->>User: build/app/outputs/flutter-apk/app-release.apk
```

## 3. 分阶段正文

### 3.1 create：模板渲染，与引擎彻底解耦

**做什么**

`CreateCommand.runCommand`（[`commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321)）是一条**纯文本流水线**，没有一步需要引擎产物：

1. 定模板类型：`_getProjectType(projectDir)`（`:348`）读 `.metadata` 或 `--template`，得到 `FlutterTemplateType`。
2. 校验参数与目标目录：`validateProjectDir(overwrite: overwrite)`（`:412`）。
3. 解析 `--platforms`：`stringsArg('platforms')`（`:380`），再与 feature flag 相与得到六个布尔位 `includeIos/includeDarwin/includeAndroid/includeWeb/includeLinux/includeMacos/includeWindows`（`:434-478`，`includeAndroid = featureFlags.isAndroidEnabled && platforms.contains('android')` 在 `:471`）。
4. 构造 mustache 上下文：`createTemplateContext(...)`（`:496`），把上面六个布尔、`projectName`、`organization`、`dartSdkVersionBounds`、AGP/Kotlin/Gradle 版本一起塞进去；其中 `final String dartSdk = cache.dartSdkBuild;`（`:422`）——**注意：这是唯一一处碰 `cache` 的地方，取的是 Dart SDK 的版本字符串，用于填 pubspec 的 `environment.sdk` 约束，不是下载引擎**。`cache.dartSdkBuild`（[`cache.dart:524`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L524)）内部读的是 `_platform.version`（当前 Dart VM 的版本），连 `cache` 的 artifact 目录都不访问。
5. 分派到模板：app 走 `generateApp(<String>['app', if (!skipWidgetTestsGeneration) 'app_test_widget'], ...)`（`:541-542`），module/package/plugin 各有自己的 `_generateModule`/`_generatePackage`/`renderTemplate('plugin', ...)`。
6. 写 `.metadata`：在 `CreateBase.generateApp` 里，`FlutterProjectMetadata.explicit(...)`（[`create_base.dart:591`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L591)）+ `metadata.populate(...)`（`:599`）+ `metadata.writeFile()`（`:607`）。`writeFile` 的实现是 [`flutter_project_metadata.dart:242`](../../../flutter/packages/flutter_tools/lib/src/flutter_project_metadata.dart#L242)：`createSync(recursive: true)` + `writeAsStringSync(toString(), flush: true)`。
7. 生成 lock 与跑 pub：`_generatePubspecLock(relativeDir, flutterRoot: flutterRoot)`（`:602`）→ `pub.get(context: pubContext, ...)`（`:607`）→ `project.ensureReadyForPlatformSpecificTooling(...)`（`:621`）。
8. 如果 Android 平台被选中，`_injectGradleWrapper(project)`（[`create_base.dart:704`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L704)）从 `cache.getArtifactDirectory('gradle_wrapper')` 拷 gradlew/gradlew.bat/gradle-wrapper.jar 进 `android/`。这是 create 里**唯一**一次访问 cache 的 artifact 目录，且 GradleWrapper 属于 `DevelopmentArtifact.universal`（[`flutter_cache.dart:544`](../../../flutter/packages/flutter_tools/lib/src/flutter_cache.dart#L544)），与引擎无关。

**关键锚点**

- [`CreateCommand.runCommand @ packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321)
- `CreateCommand` 类声明（`with CreateBase`）[`@ packages/flutter_tools/lib/src/commands/create.dart:46`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L46)
- `_getProjectType`（模板类型判定，读 `.metadata`）[`@ packages/flutter_tools/lib/src/commands/create_base.dart:154`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L154)
- `--platforms` 解析 [`@ packages/flutter_tools/lib/src/commands/create.dart:380`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L380)
- 平台布尔位推导（`includeAndroid = … && platforms.contains('android')`）[`@ packages/flutter_tools/lib/src/commands/create.dart:471`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L471)
- `createTemplateContext`（mustache 上下文）[`@ packages/flutter_tools/lib/src/commands/create.dart:496`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L496)
- `cache.dartSdkBuild` 取值 [`@ packages/flutter_tools/lib/src/commands/create.dart:422`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L422)
- app 模板分派（`['app', 'app_test_widget']`）[`@ packages/flutter_tools/lib/src/commands/create.dart:544`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L544)
- `CreateBase` mixin 声明 [`@ packages/flutter_tools/lib/src/commands/create_base.dart:41`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L41)
- `CreateBase.renderTemplate` [`@ packages/flutter_tools/lib/src/commands/create_base.dart:445`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L445)
- `CreateBase.renderMerged`（多模板合并）[`@ packages/flutter_tools/lib/src/commands/create_base.dart:475`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L475)
- `CreateBase.generateApp` [`@ packages/flutter_tools/lib/src/commands/create_base.dart:504`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L504)
- `.metadata` 写入点 `metadata.writeFile()` [`@ packages/flutter_tools/lib/src/commands/create_base.dart:607`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L607)
- `FlutterProjectMetadata.writeFile` 真实落盘 [`@ packages/flutter_tools/lib/src/flutter_project_metadata.dart:242`](../../../flutter/packages/flutter_tools/lib/src/flutter_project_metadata.dart#L242)
- `_injectGradleWrapper`（拷 gradlew）[`@ packages/flutter_tools/lib/src/commands/create_base.dart:704`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L704)
- `_computeTemplateManifest`（读 templates/template_manifest.json，防止校验和不一致）[`@ packages/flutter_tools/lib/src/commands/create_base.dart:673`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L673)
- `TemplatePathProvider.directoryInPackage`（拼 `<flutterRoot>/packages/flutter_tools/templates/<name>`）[`@ packages/flutter_tools/lib/src/template.dart:43`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L43)
- `Template.fromName` [`@ packages/flutter_tools/lib/src/template.dart:157`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L157)
- `Template.merged`（多源合并，后者覆盖前者）[`@ packages/flutter_tools/lib/src/template.dart:178`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L178)
- `Template.render`（平台门控 + `.tmpl` 后缀剥离）[`@ packages/flutter_tools/lib/src/template.dart:221`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L221)
- `Template.templateExtension`（`.tmpl` / `.copy.tmpl` / `.img.tmpl` / `.test.tmpl`）[`@ packages/flutter_tools/lib/src/template.dart:209`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L209)
- `_generatePubspecLock` [`@ packages/flutter_tools/lib/src/commands/create.dart:1523`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L1523)
- `GradleWrapper` 缓存件声明 [`@ packages/flutter_tools/lib/src/flutter_cache.dart:544`](../../../flutter/packages/flutter_tools/lib/src/flutter_cache.dart#L544)

模板产物本身的锚点（注意模板文件不是 Dart，但行号同样是实测）：

- `pubspec.yaml` 的 SDK 约束占位 `@ packages/flutter_tools/templates/app/pubspec.yaml.tmpl:8`
- `pubspec.yaml` 的默认版本号 `version: 1.0.0+1` `@ packages/flutter_tools/templates/app/pubspec.yaml.tmpl:41`
- `analysis_options.yaml` 的 lint 引入 `@ packages/flutter_tools/templates/app/analysis_options.yaml.tmpl:12`
- `lib/main.dart` 的 `void main()` `@ packages/flutter_tools/templates/app/lib/main.dart.tmpl:4`

**为什么这么设计**

create 的职责被刻意压到「文本 + pub」两端，中间不留任何构建语义：

- **跨平台目录是「模板子目录 + mustache 布尔位」而非代码分支**。`Template.render`（[`template.dart:221`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L221)）里的 `renderPath` 闭包用 `relativeDestinationPath.contains('android') && !android` 这样的字符串门控决定某个模板文件要不要落盘（Android/iOS/web/linux/macos/windows 各一段，[`template.dart:256-282`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L256-L282)）。加一个平台只需要加一个 `xxx.tmpl` 目录和一个布尔位，`create.dart` 不需要 if-else 大改。`templateContext` 里六个布尔位的唯一来源就是 `:471` 附近那几行 `featureFlags.isXxxEnabled && platforms.contains('xxx')`。
- **`.metadata` 是「这个工程当初是怎么造的」的唯一持久记录**。`_getProjectType` 反过来读它（[`create_base.dart:166-179`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L166-L179)），因此 `flutter create --platforms=web` 在已有工程上跑时能只补 web 而不重建别的东西；`metadata.populate(platforms: platformsForMigrateConfig, update: false, ...)`（`:599`）里的 `update: false` 加上 `:575-590` 那段「先读旧 .metadata 再合并」的注释（引 issue #191567）就是这个意图的落地。`.metadata` 里还存 `versionRevision`（创建时的 framework revision），这是后续 migrate 的基线。
- **`template_manifest.json` 是一道防抖阀**。`Template` 构造时（[`template.dart:134-140`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L134-L140)）只要文件不在 manifest 里就 `printTrace('Skipping … missing from the template manifest.')` 并跳过。作用是防止 flutter_tools 目录里残留的临时文件（编辑器 swap、`.orig`）被打进用户工程。
- create 不需要引擎，是因为它**根本不产生可执行物**：它产出的 `build/` 是空的（`analysis_options.yaml.tmpl:12` 之后还有 `exclude: - build/**`），`pubspec.yaml` 只声明依赖，`main.dart` 只是源码。引擎要到第一次 `flutter run`/`flutter build` 时才由 `FlutterCommand.verifyThenRunCommand` → `_cache.updateAll(await requiredArtifacts)`（[`runner/flutter_command.dart:1217`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1217)）按需下载。`CreateCommand` **没有覆盖 `requiredArtifacts`**（`create.dart` 全文 grep 零命中），因此它的 `requiredArtifacts` 就是基类默认的空集（[`runner/flutter_command.dart:1231`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1231)：`Future<Set<DevelopmentArtifact>> get requiredArtifacts async => const <DevelopmentArtifact>{};`）——这是「create 不需要引擎」最硬的代码证据：连 `flutter create` 时 cache 里有没有引擎都不影响它。

**常见误解**

- ✗「`flutter create` 会下载引擎 / 生成 `.dart_tool/flutter_build`」。实测不会：`requiredArtifacts` 是空集，`_injectGradleWrapper` 只碰 `gradle_wrapper`（universal artifact），没有任何一处读 `Artifacts.getArtifactPath`。
- ✗「模板来源有 `templates/app` 和 `templates/app_shared` 两份，靠 `Template.merged` 合起来」。实测本树**只有 `templates/app`**：`app_shared` 已在 `0ffc4ce00ea`（2024-12-23）合并回 `app`，该 commit 的 `--stat` 显示 `templates/{app_shared => app}/analysis_options.yaml.tmpl` 等一批纯重命名，提交信息明写「Merges `app_shared` back into `app` (no longer required now that `skeleton` is removed)」。`Template.merged` 仍然存在且被用，但用于 `['app', 'app_test_widget']` 这类**同层多模板**（[`create.dart:544`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L544)），不是 app + app_shared。
- ✗「`--platforms` 决定生成哪些目录，是一个 `switch`」。实测是六段独立的 `contains + featureFlag` 布尔运算（[`create.dart:434-478`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L434-L478)），没有任何 switch；且 `module`/`package`/`package_ffi` 会**强制**覆盖（`:426-445` 的 `includeIos = true; includeAndroid = true; includeWeb = false; ...`），`--platforms` 对它们直接 `throwToolExit`（`:385-388`）。
- ✗「`.metadata` 是模板渲染出来的」。实测模板里虽然存在 `.metadata.tmpl`（在 `package/`、`plugin_shared/`、`module/common/`、`package_ffi/` 下），但 **`templates/app/` 下没有 `.metadata.tmpl`**；app 工程的 `.metadata` 完全由 `FlutterProjectMetadata.writeFile()`（[`create_base.dart:607`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L607)）在模板渲染**之后**程序化写出。

### 3.2 build_system 的四个抽象：Target / Source / Environment / BuildSystem

**做什么**

`build_system.dart` 用四个类型把「一个构建步骤」描述成可静态分析的声明，执行器只认这四样：

| 类型 | 行号 | 声明什么 |
| --- | --- | --- |
| `Target` | `:128` | `name`、`dependencies`（`List<Target>`，`:146`）、`inputs`（`List<Source>`，`:152`）、`outputs`、`depfiles`（`:158`，默认空）、`buildKey`（`:167`，默认 null）、`build(Environment)` |
| `Source` | [`source.dart:228`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L228) | 输入/输出的**模式**：`Source.pattern('{BUILD_DIR}/app.dill')`、`Source.artifact(Artifact.genSnapshot, ...)`、`Source.artifact` 的 host 变体；由 `SourceVisitor`（[`source.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L35)）解析成具体 `File` 列表 |
| `Environment` | `:345` | `projectDir` / `packageConfigPath` / `buildDir` / `outputDir` / `cacheDir` / `flutterRootDir` / `defines`（`Map<String,String>`，`:601`）/ `inputs` / `artifacts` / `logger` 等；`DepfileService` 也挂在它上面（`:657`） |
| `BuildSystem` | `:688` | 只有两个方法：`build`（`:693`）与 `buildIncremental`（`:703`）；唯一实现是 `FlutterBuildSystem`（`:710`） |

`Source.pattern` 里的路径占位符由 `Environment` 的常量定义并替换：`{PROJECT_DIR}`（`:541`）、`{WORKSPACE_DIR}`（`:546`）、`{BUILD_DIR}`（`:549`）、`{CACHE_DIR}`（`:553`）、`{FLUTTER_ROOT}`（`:556`）、`{OUTPUT_DIR}`（`:558`）。**注意 `{BUILD_DIR}` 与 `{OUTPUT_DIR}` 是两个不同目录**：前者是中间目录（`.dart_tool/flutter_build/<md5>`），后者是最终产物目录（`build/...`）。这个区分是全篇最容易搞错的一点，见 3.5 与 7.4。

**关键锚点**

- `Target` 抽象声明 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:128`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L128)
- `Target.dependencies` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:146`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L146)
- `Target.inputs` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:152`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L152)
- `Target.depfiles` 默认空 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:158`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L158)
- `Target.buildKey` 默认 null [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:167`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L167)
- `Target._toNode`（Target → Node，递归建树）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:179`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L179)
- `Target._writeStamp`（写 `{name}.stamp`）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:201`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L201)
- `Target._findStampFile`（stamp 文件名 `$name.stamp`）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:259`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L259)
- `CompositeTarget`（空 build，只展开依赖）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:282`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L282)
- `Environment` 类声明 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:345`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L345)
- `Environment` 的 buildDir 前缀 = md5(engineVersion+defines+outputDir) [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:389`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L389)
- `Environment` 的 rootBuildDir 默认 `projectDir/build` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:391`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L391)
- `Environment.defines` 字段 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:601`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L601)
- `Environment.depFileService` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:657`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L657)
- `BuildSystem` 抽象 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:688`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L688)
- `BuildSystem.build` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:693`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L693)
- `FlutterBuildSystem` 实现 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:710`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L710)
- `SourceVisitor`（把 Source 解析成 File）[`@ packages/flutter_tools/lib/src/build_system/source.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L35)
- `SourceVisitor.visitDepfile`（depfile 缺失标 containsNewDepfile）[`@ packages/flutter_tools/lib/src/build_system/source.dart:65`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L65)
- `DepfileService.writeToFile`（写 Make 风格 `.d`）[`@ packages/flutter_tools/lib/src/build_system/depfile.dart:29`](../../../flutter/packages/flutter_tools/lib/src/build_system/depfile.dart#L29)

**为什么这么设计**

- **`inputs`/`outputs` 是声明式而非命令式，是为了让「跳过」这个决定可以在**不执行**任何外部进程的前提下做出来**。`Node` 构造时就把 `resolveInputs`/`resolveOutputs` 的具体文件列表算好（`:179-192`），`computeChanges`（`:1297`）只做「读 stamp → 比对文件 → 决定 dirty」，全程无副作用。这是 `flutter assemble` 能作为独立 CLI 被 Gradle/Xcode 反复调起的根本原因：一次调用即使全跳过，也能毫秒级返回并写出 depfile。
- **`Source` 而非 `File` 作为声明类型，是为了让路径解析集中在一处**。`SourceVisitor` 统一处理 `{FLUTTER_ROOT}` 替换、artifact 解析（`Artifact.flutterPatchedSdkPath` 在不同 target 上指向不同目录）、以及 wildcard 输出（`outputs` 里可以写通配目录，`Target` 的文档注释 `:64-88` 明确说「implicit outputs 必须在 build 之后才能 glob」）。如果 Target 直接返回 `List<File>`，每个 Target 都要自己拼路径、自己处理 local engine 覆盖，重复 40 多次。
- **`Environment` 把自己做成一个「不可变配置 + 服务容器」**，好处是 Target 的 `build(Environment)` 签名极简（只有一个参数），所有依赖（`fileSystem`/`logger`/`artifacts`/`processManager`/`depFileService`）都从环境里取，便于测试时用 `Environment.test`（`:431`）注入 Fake。
- **`CompositeTarget` 是刻意的最小实现**：`build` 空、`inputs`/`outputs` 空，只有一个 `dependencies` 列表。它的存在是为了让 `assemble` 在命令行点名多个 target 时（如 `flutter assemble debug_android_application android_aot_bundle_release_android-arm`）仍然只调一次 `BuildSystem.build`——否则每个目标各建一次 `FileStore`、各写一次 `outputs.json`，共享中间产物（同一个 `app.dill`）就会被重复 diff。

**常见误解**

- ✗「`BuildSystem` 会生成 ninja 文件，然后交给 ninja 做拓扑排序」。**实测完全不是**：`packages/flutter_tools/lib/src/build_system/` 全目录 grep `ninja` **零命中**；`git log --all -S'NinjaBuildSystem'` 覆盖 99225 个 commit 也**零命中**。调度就是 [`build_system.dart:1000`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1000) 的进程内递归，详见 3.4。
- ✗「`Environment.buildDir` 就是 `build/`」。实测 `buildDir` = `rootBuildDir/buildPrefix`（`:392`），`buildPrefix` 是 md5（`:389`）；`rootBuildDir` 默认是 `projectDir/build`（`:391`），但 `AssembleCommand` 明确把它覆盖成 `.dart_tool/flutter_build`（[`assemble.dart:340`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L340)）。所以真实布局是 `.dart_tool/flutter_build/<32位十六进制>/`，而 `build/` 下只有 `outputDir` 相关的最终产物。
- ✗「`Target.build` 会自己检查输入有没有变」。不会。`build()` 只负责干活，是否调用它由 `_BuildInstance._invokeInternal`（`:1008`）在外层决定。Target 作者如果误以为 build 里要做幂等检查，就会写下重复判断（`AotAndroidAssetBundle` 之类的纯包装 Target 是正确示范：什么都不判断，只靠依赖触发）。

### 3.3 assemble：build_system 的唯一 CLI 门面

**做什么**

`AssembleCommand`（[`commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109)）是一个 `hidden`（`argsParser` 里 `hidden => !verboseHelp`）的低层命令，正常用户不会直接敲，它被两个东西调：

1. **Gradle 插件**：`BaseFlutterTaskHelper.createExecSpecActionFromTask`（[`BaseFlutterTaskHelper.kt:90`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L90)）拼出 `flutter assemble --no-version-check --depfile <intermediateDir>/flutter_build.d --output <intermediateDir> -dTargetFile=... -dTargetPlatform=android -dBuildMode=... <ruleNames>`，见 `:106`（`args("assemble")`）、`:108-109`（depfile/output）、`:114`（`-dTargetPlatform=android`）、`:152`（`args(generateRuleNames(baseFlutterTask))`）。`generateRuleNames`（`:67`）对 debug 返回 `debug_android_application`，对 deferred 返回 `android_aot_deferred_components_bundle_<mode>_<abi>`，其余返回 `android_aot_bundle_<mode>_<abi>`。
2. **Xcode 的 Run Script**：[`packages/flutter_tools/bin/xcode_backend.dart:726`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L726) 拼出 `assemble`，target 名在 `:603`（`'${buildMode}_unpack_${platform.name}'`）与 `:636`（`'${buildMode}_${platform.name}_bundle_flutter_assets'`）。
3. （人肉调试）`flutter assemble <target> -d... -o...`，这是仓库内集成测试的用法。

`--define` → `Environment` 的转换链是本节的**核心**，共三步：

- **第一步，收集**：`_createEnvironment()`（`:305`）里 `defines: _parseDefines([...getValue(_define), ...decodedDefines])`（`:343`）。`decodedDefines` 来自 `decodeDartDefines({'dart-define': getValue(CommonOptions.dartDefines).join(',')}, 'dart-define')`（`:328-331`），即 `--dart-define` 的值要先 base64 解码（`:326-335` 有 `FormatException` 分支，报「contains non-base64 encoded data」）。
- **第二步，解析**：`_parseDefines`（`:363`）把每个 `key=value` 用**第一个** `=` 切开（`:369-375`），`-d` 无等号直接 `throwToolExit('Improperly formatted define flag: $chunk')`（`:371`）。然后在同一个函数里追加三类隐含 define：`-dExtraGenSnapshotOptions` 若被解析（`:377-380`）、`kDartDefines`（`:382-386`，把 `--dart-define-from-file` 的 JSON 走 `extractDartDefines`）、以及 `kDeferredComponents`（`:388-393`，仅当 manifest 有 deferredComponents 且目标是 deferred 且非 debug）。
- **第三步，固化**：`Environment(...)` 构造时把 `defines` 参与 **buildDir 前缀的 md5**（`:376-392`）：`buffer.write(engineVersion); for (key in keys.sorted()) { buffer.write(key); buffer.write(defines[key]); } buffer.write(outputDir.path);`。这意味着 **define 一变，整个中间目录换新**——这是「配置泄漏到别的构建」的防线，也是「加一个 -d 就全量重建」的原因。

其余 CLI 参数：

- `--output`（`_output`，`:176`）：`Environment.outputDir`，相对路径会被拼到项目根（`:313-316`），未传直接 `throwToolExit('--output directory is required for assemble.')`（`:319`）。
- `--depfile`（`_depfile`，`:156`）：构建结束后把 `BuildResult.inputFiles/outputFiles` **再**汇成一个 Make 风格 depfile（`:471-475`），供 Gradle 的 `getDependenciesFiles`（[`BaseFlutterTaskHelper.kt:34-41`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L34-L41)）做**任务级**增量判断。注意这跟 target 级的 `.d` 是两套东西。
- `--build-inputs` / `--build-outputs`（`:163`/`:170`）：把输入/输出列表写成换行分隔的文本（`writeListIfChanged`，`:481`），Xcode 用这两个文件喂 `InputFileList`/`OutputFileList`。
- `--resource-pool-size`（`:184`）：直接进 `BuildSystemConfig.resourcePoolSize`（[`assemble.dart:443`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L443)），最终变成 `_BuildInstance` 的 `Pool`（[`build_system.dart:981`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L981)，默认 `platform.numberOfProcessors`）。
- `createTargets()`（`:237`）：按名字查 `_kDefaultTargets`（`:41`，一张 60+ 项的 `var` 列表），查不到再问 `_extensionBuildManager.getAssembleTargets()`（`:246-270`，扩展机制，同名会打 warning 跳过）。这个列表是「所有可被 assemble 点名的 target」的唯一真源。

**关键锚点**

- `AssembleCommand` 类声明 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109)
- `_kDefaultTargets`（全部可用 target 名）[`@ packages/flutter_tools/lib/src/commands/assemble.dart:41`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L41)
- `AssembleCommand.runCommand` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401)
- `AssembleCommand.createTargets`（名字 → Target）[`@ packages/flutter_tools/lib/src/commands/assemble.dart:237`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L237)
- `AssembleCommand._createEnvironment` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:305`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L305)
- `--define` 选项声明 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:136`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L136)
- `--depfile` 选项声明 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:156`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L156)
- `--output` 选项声明 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:181`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L181)
- `--resource-pool-size` 选项声明 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:184`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L184)
- `_parseDefines`（`-d` → Map）[`@ packages/flutter_tools/lib/src/commands/assemble.dart:363`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L363)
- defines 进 Environment [`@ packages/flutter_tools/lib/src/commands/assemble.dart:343`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L343)
- buildDir 覆盖成 `.dart_tool/flutter_build` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:340`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L340)
- `--dart-define` base64 解码 [`@ packages/flutter_tools/lib/src/commands/assemble.dart:329`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L329)
- 多目标合成 `CompositeTarget(targets)` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:435`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L435)
- 调 BuildSystem [`@ packages/flutter_tools/lib/src/commands/assemble.dart:439`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L439)
- 结束后写 `--depfile`：`_depfile` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:471`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L471)
- `writeListIfChanged`（`--build-inputs/--build-outputs`）[`@ packages/flutter_tools/lib/src/commands/assemble.dart:481`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L481)
- Gradle 侧拼 `assemble` 参数 [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:90`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L90)
- Gradle 侧 `args("assemble")` [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:106`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L106)
- Gradle 侧 target 名规则 [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:67`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L67)
- Gradle 侧收 depfile 做增量 [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:34`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L34)
- Xcode 侧调 assemble [`@ packages/flutter_tools/bin/xcode_backend.dart:726`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L726)
- Xcode 侧 assemble target 名 [`@ packages/flutter_tools/bin/xcode_backend.dart:636`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L636)

**为什么这么设计**

- **`assemble` 之所以存在，是因为宿主构建系统（Gradle/Xcode）需要一个「一条命令、一次退出码、一份 depfile」的黑盒**。如果让 Gradle 直接调 `flutter build` 会递归（build 本来就调 Gradle），所以必须在中间切一刀：flutter_tools 负责「Dart 侧产物」，Gradle 负责「打包」。`assemble` 就是那一刀的切口，参数全是「告诉 build_system 你要哪个 target、定义是什么、产物放哪」。
- **define 用 `-d key=value` 这种极简格式而非 JSON，是为了让 shell/Gradle 拼装时不需要转义**。代价是「值里不能有逗号」这类隐性约束（`decodeCommaSeparated` 用逗号切 `kExtraGenSnapshotOptions`），以及 `-d` 与 `--dart-define` 两套语义（后者 base64 编码以免 shell 破坏）必须共存。
- **把 `defines` 掺进 buildDir 的 md5**，换来的是「不同配置的中间产物物理隔离」，代价是「改一个无关 define 也换目录」。这个取舍在 multi-ABI 构建里很明显：`generateRuleNames`（[`BaseFlutterTaskHelper.kt:58-80`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L58-L80)）的注释明写「to speed up builds that contain multiple ABIs, the target name is used to **communicate which ones are required rather than the TargetPlatform**. This allows multiple builds to share the same cache」——即 ABIs 走 `-dAndroidArchs` 而**不**走 `-dTargetPlatform`，正是为了避免 define 变化导致 buildDir 变化、失去跨 ABI 的 `app.dill` 共享。

**常见误解**

- ✗「`flutter assemble` 是给用户用的构建命令」。它是 `hidden` 的（[`assemble.dart:202`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L202) 的 `bool get hidden => !verboseHelp;`），且 `requiresPubspecYaml()`（`:113`），只在有 pubspec 的工程目录可用；它不含任何「选择平台/模式」的智能，全靠 `-d` 明示。
- ✗「`--depfile` 就是 target 的 depfile」。两套：target 内部 `depfiles: ['kernel_snapshot_program.d']` 由 target 自己 `writeToFile` 到 `{BUILD_DIR}`，供 build_system 下次判增量；`--depfile` 是**构建结束后**对整次 build 的 `inputFiles+outputFiles` 再写一份（`:471-475`），供 Gradle 判断「这个 variant 的 flutter 任务要不要跑」。
- ✗「`-d` 与 `--dart-define` 等价」。`-d` 是 build_system 的 define（可以传 `-dTargetPlatform=android`），`--dart-define` 是要进 Dart 代码的编译期常量（会被 base64 打包进 `kDartDefines`，最终以 `-DFOO=bar` 传给 frontend_server，见 [`compile.dart:368`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L368)）。

### 3.4 依赖图如何被解析成调度（本篇的重点问题一）

**做什么**

回答「Target 依赖图怎么变成 ninja、谁做拓扑排序」。实测结论：**没有 ninja，也没有拓扑排序，只有一棵 Node 树上的并发递归 + 记忆化**。完整链路：

1. **建树**：`FlutterBuildSystem.build`（`:693`）里 `final Node node = target._toNode(environment);`（`:754`）。`Target._toNode`（`:179`）对每个 `resolveDependencies(environment)` 递归调 `_toNode`，得到 `Node(target, inputs, outputs, <Node>[...], buildKey, environment, missingDepfile)`。**建树时就把每个 Target 的 inputs/outputs 解析成具体 File**（`resolveInputs`/`resolveOutputs` → `_resolveConfiguration` → `SourceVisitor`），因此树建完时「哪些文件存在、哪些是 wildcard」已经确定。
2. **查环**：`checkCycles(target, environment)`（`:752`，实现在 `:1149`）。`checkInternal` 用 `visited` + `stack` 两个 Set 做 DFS，`stack.contains(target)` 就 `throw CycleException(stack..add(target))`（`:1152-1154`）。注意这是**建树之后、执行之前**的一次性检查，不是执行时的运行时检测。
3. **调度**：`buildInstance.invokeTarget(node)`（`:771`）。`invokeTarget`（`:1000`）的实现只有 6 行：

   ```dart
   Future<bool> invokeTarget(Node node) async {
     final List<bool> results = await Future.wait(node.dependencies.map(invokeTarget));
     if (results.any((bool result) => !result)) return false;
     final AsyncMemoizer<bool> memoizer = pending[node.target.name] ??= AsyncMemoizer<bool>();
     return memoizer.runOnce(() => _invokeInternal(node));
   }
   ```

   三个关键点：
   - **`Future.wait` + `map`：所有依赖并发启**，这不是拓扑排序（拓扑排序是串行序列），而是「等待期递归」。依赖之间没有顺序保证，只有「全部完成才继续」的屏障。
   - **`AsyncMemoizer` + `pending` map（`:1005`）**：以 `target.name` 为 key 去重。菱形依赖（A→B, A→C, B→D, C→D）里 D 只会被执行一次，第二次 await 拿到同一个 Future。**这是「图」变成「树」后不重复执行的关键**，也是 `Target.name` 必须唯一的原因（`Target.name` 的文档注释 `:133-136` 明说「This information is surfaced in the assemble commands and used as an argument to build a particular target」）。
   - **`results.any((r) => !r)` 短路**：任一依赖失败则本 target 直接返回 false，不执行 `_invokeInternal`。
4. **执行单个 target**：`_invokeInternal`（`:1008`）：
   - 申请 `Pool` 资源（`:1010`，`resourcePool` 在 `:986` 定义，大小来自 `BuildSystemConfig.resourcePoolSize` 或 CPU 核数，`:981`）；
   - `canSkip = !node.missingDepfile && node.computeChanges(...)`（`:1042`）→ 可跳过则 `logger.printTrace('Skipping target: ...')` 并 `updateGraph()` 返回；
   - 否则 `node.target.canSkip(environment)`（运行时跳过，`:1057`，给「产物已存在且内容相同」这类逻辑用）；
   - 再否则 `await node.target.build(environment)`（`:1063`），然后 `node.inputs.addAll(node.target.resolveInputs(environment).sources)`（`:1065`）——**注意：inputs 是 build 之后重新解析的**，因为 wildcard/新增文件只有跑完才知道；
   - `fileCache.diffFileList(node.outputs)`（`:1076`）更新输出 hash，`node.target._writeStamp(...)`（`:1077`）写 `{name}.stamp`；
   - `updateGraph()`（`:1022-1033`）把本 target 的 outputs 记入 `outputFiles`、inputs 中**不是别人 output** 的记入 `inputFiles`（这就是「中间产物不算 build 输入」的实现，注释 `:1017-1021` 明说「If these files are included as both inputs and outputs then it isn't possible to construct a DAG」）；
   - `_deleteStaleOutputs`（`:1082`）删掉上一轮有、这一轮没有的输出；
   - 异常时 `node.target.clearStamp(environment)`（`:1088`）**删 stamp**，确保下次必重跑。
5. **收尾**：`fileCache.persist()`（`:772` 的 finally）、`outputs.json` 落盘（`:807`）、`trackSharedBuildDirectory`（`:800`）做跨 build 的垃圾回收、返回 `BuildResult`（`:810`）。

**谁做「拓扑排序」？** 没有人。如果要给一个名字，是 **`_BuildInstance.invokeTarget` 的懒递归 + `AsyncMemoizer`**，本质是「后序 DFS 的并发版本」。它不需要显式排序，因为执行顺序由 `await` 的依赖关系自然涌现。

**那 ninja 到底在哪？** 在**宿主侧**，且只用于桌面：

- [`linux/build_linux.dart:213`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L213) 的 `'-G'` + `'Ninja'`：CMake 以 Ninja 为后端生成 `build.ninja`；
- [`linux/build_linux.dart:255`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L255) 的 `['ninja', '-C', buildDir.path, 'install']`：真正执行 ninja；
- `windows/build_windows.dart` 用 `visualStudio.cmakeGenerator`（`:115`），在 VS 环境下通常是 VS generator 而非 Ninja，但同样是 CMake 驱动；
- [`linux/linux_doctor.dart:129`](../../../flutter/packages/flutter_tools/lib/src/linux/linux_doctor.dart#L129) 的 `kNinjaBinary = 'ninja'` 与 `:203-211` 的版本校验，说明 ninja 是桌面开发的**前置依赖**，与 Dart 侧构建图无关。

也就是说：**Dart 侧的 `Target` 图 → `flutter assemble` 一次执行；C++ 侧的 CMake 图 → ninja 一次执行；两者串行，中间靠 `flutter_assets/` + 生成的 CMake 文件交接**。这不是「Target 图被翻译成 ninja」，而是「两套构建系统各自的图，通过产物目录耦合」。

**关键锚点**

- `FlutterBuildSystem.build` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:693`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L693)
- `checkCycles` 调用点 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:752`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L752)
- 建树 `target._toNode(environment)` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:759`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L759)
- `target._toNode` 实现 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:179`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L179)
- `_BuildInstance.invokeTarget`（并发递归 + 记忆化）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1000`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1000)
- 依赖并发启 `Future.wait(node.dependencies.map(invokeTarget))` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1001`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1001)
- `AsyncMemoizer` 按 target.name 去重 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1005`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1005)
- `_invokeInternal` 主流程 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1008`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1008)
- `canSkip` 判据（depfile 缺失短路）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1042`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1042)
- `target.canSkip` 运行时跳过 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1057`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1057)
- `target.build(environment)` 调用 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1063`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1063)
- build 后重解析 inputs [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1065`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1065)
- `updateGraph`（中间产物排除）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1025`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1025)
- stamp 写入 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1077`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1077)
- 异常清 stamp [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1090`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1090)
- `checkCycles` 实现（DFS + stack）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:1149`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1149)
- `Pool` 并发上限 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:981`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L981)
- `trackSharedBuildDirectory`（跨 build 回收）[`@ packages/flutter_tools/lib/src/build_system/build_system.dart:800`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L800)
- `outputs.json` 落盘 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:807`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L807)
- Linux 侧 CMake `-G Ninja`（**唯一 ninja 生成点**）[`@ packages/flutter_tools/lib/src/linux/build_linux.dart:213`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L213)
- Linux 侧 `ninja -C ... install`（**唯一 ninja 执行点**）[`@ packages/flutter_tools/lib/src/linux/build_linux.dart:255`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L255)
- Windows 侧 CMake generator [`@ packages/flutter_tools/lib/src/windows/build_windows.dart:115`](../../../flutter/packages/flutter_tools/lib/src/windows/build_windows.dart#L115)

**为什么这么设计**

- **不生成 ninja，是因为 flutter_tools 需要「一次调用、进程内、跨平台一致」的构建**。生成 ninja 意味着依赖外部 ninja 二进制（Windows/Android 用户不一定有，[`linux_doctor.dart:203-207`](../../../flutter/packages/flutter_tools/lib/src/linux/linux_doctor.dart#L203-L207) 的报错文案就是证据）、意味着要处理 ninja 的 depfile 方言、意味着无法在 build 过程中直接报告 analytics 与 `--performance-measurement-file`。进程内递归把这些都省了，代价是没法利用 ninja 的跨进程增量（每次 `flutter assemble` 都要重建 Node 树、重算所有 inputs 的 hash）。
- **`AsyncMemoizer` 而不是预先算拓扑序，是因为 target 的 `dependencies` 可以是**动态**的**：`resolveDependencies(Environment)`（`:149`）默认返回 `dependencies`，但子类可以按 environment 重写（例如按 `-dAndroidArchs` 决定要不要多臂 AOT）。动态意味着图必须在有了 Environment 之后才能确定，那时已经接近执行期了，用记忆化递归比「先扁平化再排序」更直接。
- **`checkCycles` 单独拿出来，是为了给扩展 target 兜底**：`ExtensionTarget`（[`assemble.dart:259`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L259)）由外部扩展提供，`dependencyResolver` 是闭包（`:262-268`），`checkCycles` 是唯一能拦住扩展作者写出环的地方。
- **`Future.wait` 全并发而不是分批，依赖 `Pool` 兜住资源**：并发度由 `Pool`（`:981`）控制，而不是由调度算法控制。这样「一张图里有 3 个 target 还是 300 个」对调度器是同一份代码，资源上限只在一个地方调。

**常见误解**

- ✗「build_system 会生成 ninja 文件」。见上：零命中。仓库里唯一出现 `build.ninja` 的是测试断言 [`test/integration.shard/build_linux_config_only_test.dart:44`](../../../flutter/packages/flutter_tools/test/integration.shard/build_linux_config_only_test.dart#L44)，检查的是 CMake 产物。
- ✗「`Future.wait` 是并行执行所有依赖，所以有数据竞争」。不会：每个 target 的 `build` 写自己的 `{BUILD_DIR}` 子目录（或 `{OUTPUT_DIR}` 下自己的子目录），`Pool` 只限并发数。真正共享的是 `FileStore`（`_BuildInstance` 单例），但它只在 `_invokeInternal` 里同步调用 `diffFileList`（`:1076`），而 `_invokeInternal` 之间的并发是 await 层面的，Dart 单线程事件循环保证不会同时进入。
- ✗「`Node.previousInputs/previousOutputs` 是上一轮的，所以 `computeChanges` 是新旧比对」。`computeChanges`（`:1297`）比对的是 `fileStore.previousAssetKeys`（`.filecache` 里的 hash/timestamp）与当前文件，`buildKey != previousBuildKey`（`:1303`）是另一条独立的失效判据。`previousInputs` 只在 `Node` 构造时用于判断「这个 target 有没有跑过」，不是判 dirty 的主依据。
- ✗「`CompositeTarget` 会做聚合的 stamp」。它 `build` 空、`inputs`/`outputs` 空，因此 `_writeStamp` 写的是一个空 inputs/outputs 的 `_composite.stamp`，永远不 dirty，只起「组织依赖」作用。

### 3.5 编译：KernelSnapshot 与 frontend_server 协议

**做什么**

`KernelSnapshot`（[`build_system/targets/common.dart:137`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L137)）是「Dart 源码 → `app.dill`」的唯一 Target，`name` 是 `kernel_snapshot_program`（`:141`）。它做的事：

1. **声明输入**（`:145-155`）：`.dart_tool/package_config.json`、**它自己的源文件** `build_system/targets/common.dart`、`Artifact.platformKernelDill`（`platform_strong.dill`，`:149`）、`Artifact.engineDartBinary`、`Artifact.engineDartAotRuntime`、`Artifact.frontendServerSnapshotForEngineDartSdk`（`:152`）。
2. **声明输出**（`:156-160`）：`{BUILD_DIR}/app.dill` 与 `{BUILD_DIR}/recorded_uses.json`；`dillName = 'app.dill'`（`:172`）。
3. **声明 depfile**（`:161`、`:164`）：`kernel_snapshot_program.d`。
4. **声明依赖**（`:167-170`）：`GenerateLocalizationsTarget()`（gen_l10n）与 `DartPluginRegistrantTarget()`（生成 `dart_plugin_registrant.dart`）。**这两个先于编译跑**，因为要生成代码。
5. **build**（`:185`）：读 `kBuildMode`（`:190`，缺失抛 `MissingDefineException(kBuildMode, 'kernel_snapshot')`）、`kTargetPlatform`（`:194`）、`kTargetFile`（`:200`，默认 `lib/main.dart`）；`trackWidgetCreation = defines[kTrackWidgetCreation] != 'false'`（`:204`，**注意默认是 true**）；按 `buildMode.isPrecompiled` 决定是否给 frontend_server 加 `--recorded-uses=<buildDir>/recorded_uses.json`（`:216-217`），JIT 模式下直接写一个 `{}`（`:219-220`，注释说明是为了「prevent tripping up the Flutter build system (which expects declared outputs to exist)」）。
6. **调编译器**（`:278-305`）：`KernelCompiler.compile(...)`，其中 4 个 **debug/profile/release 差异点**全在这几行：
   - `aot: buildMode.isPrecompiled`（`:285`）—— profile/release 为 true，debug 为 false；
   - `trackWidgetCreation: trackWidgetCreation && buildMode != BuildMode.release`（`:287`）—— release 强制关；
   - `initializeFromDill: buildMode.isPrecompiled ? null : dillPath`（`:290`）—— JIT 用 `--incremental --initialize-from-dill`，AOT 不用；
   - `linkPlatformKernelIn: forceLinkPlatform || buildMode.isPrecompiled`（`:292`）—— AOT 强制链接 platform。
7. **校验产物**（`:308-310`）：`if (buildMode.isPrecompiled && !recordedUsesFile.existsSync()) throw Exception(...)`。

再往下落到 `KernelCompiler.compile`（[`compile.dart:285`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L285)）：

- 启动命令由 `_commandToStartFrontendServer`（`:430`）二选一：有 `frontendServerStarterPath` → `[engineDartBinary, starterPath]`（`:437-441`）；否则 → `[engineDartAotRuntime, frontendServerSnapshotForEngineDartSdk]`（`:466-468`），即 `dartaotruntime <dart-sdk>/bin/snapshots/frontend_server_aot.dart.snapshot`。
- 组装参数（`:361-410`）：`--sdk-root`（`:364`）、`--target=$targetModel`（`:366`，`TargetModel.flutter` 或 `.flutterRunner`）、每个 dartDefine 一个 `-D`（`:368`）、`buildModeOptions(buildMode, dartDefines)`（`:369`）、`--track-creation-locations`（`:370`）、`--no-link-platform`（`:371`，仅当不 link）、AOT 时 `--aot --tfa [--target-os X]`（`:372-377`）、`--packages`（`:378`）、`--output-dill`（`:379`）、`--depfile`（判断在 `:380`，实参在 `:382-383`，**仅当 fileSystemRoots 为空**）、`--filesystem-root`（`:385-386`）、`--filesystem-scheme`（`:387`）、`--incremental --initialize-from-dill`（判断在 `:388`，实参在 `:389-391`）、`--platform`（`:393`）、dartPluginRegistrant 的 `--source`（`:394-400`）、`--native-assets`（`:401`）、`--verbosity=error`（`:403`）、额外选项（`:404`）、最后是 `mainUri`（`:405`，若为 null 则 `--native-assets-only`）。
- 起进程（`:410`）：`await _processManager.start(command)`；stdout 走 `_stdoutHandler.handler`（`:415`），exitCode 非 0 返回 null（`:416-419`）。

`buildModeOptions`（[`compile.dart:222-250`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L222-L250)）是 debug/profile/release 的**编译器开关总表**：

| 模式 | 关键 flag | 行号 |
| --- | --- | --- |
| debug | `-Ddart.vm.profile=false`、`-Ddart.vm.product=false`、`--enable-asserts` | `:223-231`（`--enable-asserts` 在 `:230`） |
| profile | `-Ddart.vm.profile=true`、`-Ddart.vm.product=false`、两条 `--delete-tostring-package-uri`、`kDartCompilerExperiments` | `:232-242` |
| release | `-Ddart.vm.profile=false`、`-Ddart.vm.product=true`、同上两条 delete-tostring、experiments | `:243-249` |

**关键锚点**

- `KernelSnapshot` 类声明 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:137`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L137)
- `KernelSnapshot.name`（`kernel_snapshot_program`）[`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:141`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L141)
- KernelSnapshot 的 inputs（含 platformKernelDill）[`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:149`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L149)
- KernelSnapshot 的 frontendServer 快照输入 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:152`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L152)
- `dillName = 'app.dill'` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:172`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L172)
- `depfile = 'kernel_snapshot_program.d'` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:161`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L161)
- `depfiles` 声明 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:164`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L164)
- KernelSnapshot 的依赖（本地化 + plugin registrant）[`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:167`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L167)
- `buildMode.isPrecompiled` 决定 `--recorded-uses` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:216`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L216)
- JIT 写空 recorded_uses [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:219`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L219)
- 调 `KernelCompiler.compile` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:278`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L278)
- **`aot: buildMode.isPrecompiled`** [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:285`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L285)
- **`trackWidgetCreation && buildMode != BuildMode.release`** [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:287`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L287)
- **`initializeFromDill: buildMode.isPrecompiled ? null : dillPath`** [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:290`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L290)
- **`linkPlatformKernelIn: forceLinkPlatform || buildMode.isPrecompiled`** [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:292`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L292)
- depFilePath 指向 `{BUILD_DIR}/<name>.d` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:294`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L294)
- `KernelCompiler` 类 [`@ packages/flutter_tools/lib/src/compile.dart:264`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L264)
- `KernelCompiler.compile` [`@ packages/flutter_tools/lib/src/compile.dart:285`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L285)
- `buildModeOptions`（三模式开关）[`@ packages/flutter_tools/lib/src/compile.dart:222`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L222)
- debug 的 `--enable-asserts` [`@ packages/flutter_tools/lib/src/compile.dart:230`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L230)
- profile 的 `-Ddart.vm.profile=true` 段 [`@ packages/flutter_tools/lib/src/compile.dart:232`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L232)
- release 的 `-Ddart.vm.product=true` 段 [`@ packages/flutter_tools/lib/src/compile.dart:243`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L243)
- 每个 dartDefine 一个 `-D` [`@ packages/flutter_tools/lib/src/compile.dart:368`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L368)
- `_commandToStartFrontendServer` [`@ packages/flutter_tools/lib/src/compile.dart:430`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L430)
- AOT 时 `--aot --tfa` [`@ packages/flutter_tools/lib/src/compile.dart:372`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L372)
- `--output-dill` [`@ packages/flutter_tools/lib/src/compile.dart:379`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L379)
- `--depfile`（仅 fileSystemRoots 为空）[`@ packages/flutter_tools/lib/src/compile.dart:380`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L380)
- `--initialize-from-dill`（分支在 :388）[`@ packages/flutter_tools/lib/src/compile.dart:390`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L390)
- `dartaotruntime + frontend_server_aot.dart.snapshot` [`@ packages/flutter_tools/lib/src/compile.dart:466`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L466)
- 起 frontend_server 进程 [`@ packages/flutter_tools/lib/src/compile.dart:410`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L410)

**为什么这么设计**

- **把 frontend_server 做成「外部进程 + stdin/stdout 协议」而不是进程内库**，是因为 kernel 编译需要与引擎 AOT 快照、Dart SDK 版本严格配对，做成进程隔离能让「工具的 Dart 版本」与「编译器的 Dart 版本」解耦（工具跑在 `bin/cache/dart-sdk`，编译器是同一 SDK 的 AOT 快照）。代价是每次编译都有进程启动开销，`--incremental --initialize-from-dill` 就是为了摊薄这个开销。
- **`recorded_uses.json` 成为 AOT 的强制产物**（`:216`、`:308`）：AOT 需要「程序实际用到哪些符号」来喂 `--tfa`（tree shaking）和 icon tree shaking（`IconTreeShaker`），JIT 不需要但**必须存在**（`:219-220` 写空 `{}`），因为 build_system 对「声明的 outputs 必须存在」有硬要求（注释原文：「which expects declared outputs to exist」）。这是「用假文件满足声明式契约」的典型手法。
- **把 `kernel_snapshot_program.d` 声明成 depfile 而不是靠 inputs 列表**，是因为 Dart 编译的真实输入是「`main.dart` 的传递闭包」，静态无法枚举。只能靠 frontend_server 在编译时自己吐一份 depfile（`--depfile`，[`compile.dart:380`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L380)），下次 build 读它（`SourceVisitor.visitDepfile`，[`source.dart:65`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L65)）才知道要 diff 哪些文件。这也是为什么 `--depfile` 在 `fileSystemRoots` 非空时被禁用（`:380-384`）：多根文件系统下 frontend_server 不做 depfile。
- **`trackWidgetCreation` 在 release 关闭**（`:287`）：widget creation location 是给 hot reload 时的错误定位用的，release 不需要且会增大 kernel。这个「按模式关掉开发期特性」的思路在 profile 里也出现（profile 保留 trackWidgetCreation，因为 profile 仍要分析）。

**常见误解**

- ✗「`app.dill` 在 `build/` 下」。实测在 `{BUILD_DIR}`，即 `.dart_tool/flutter_build/<md5>/app.dill`（`dillPath = environment.buildDir.childFile(dillName).path`，[`common.dart:274`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L274)）。
- ✗「debug 也产 `app.so`」。debug 走 JIT，`aot: false`（`:285`），不调 gen_snapshot，产的是 `app.dill` + 引擎的 `vm_snapshot_data`/`isolate_snapshot_data`（[`android.dart:60-68`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L60-L68) 把 `app.dill` 拷成 `kernel_blob.bin`）。
- ✗「`kernel_snapshot_program.d` 就是 assemble 的 `--depfile`」。两套，见 3.3 的误解。
- ✗「frontend_server 是 Dart 写但不进 VM」。**它既是 Dart 写的、又跑在 Dart VM（AOT 版）里**：`_commandToStartFrontendServer`（`:466-468`）用的正是 `Artifact.engineDartAotRuntime`（`dartaotruntime`）+ `frontend_server_aot.dart.snapshot`。也就是说 frontend_server 是「Dart 源码 → 编译成 AOT 快照 → 由 dartaotruntime 执行」，它本身不是 C++ 可执行。

### 3.6 AOT：app.dill → app.so / App.framework

**做什么**

AOT 分两条支线，都建立在 `KernelSnapshot` 之上：

**Android/桌面（ELF）**：`AotElfBase`（[`common.dart:356`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L356)）是抽象基类，`build`（`:367`）做四件事：构造 `AOTSnapshotter`（`:368-373`）、取 `kBuildMode`/`kTargetPlatform`（`:371-378`）、处理 `kCodeSizeDirectory`（`:390-397`，注入 `--write-v8-snapshot-profile-to` 与 `--trace-precompiler-to`）、调 `snapshotter.build(mainPath: environment.buildDir.childFile('app.dill').path, outputPath: environment.buildDir.path, ...)`（`:399-407`）。两个具体子类只差 inputs 里的 gen_snapshot 模式和 `name`：

- `AotElfProfile`（`:416`）：`name = 'aot_elf_profile'`，输入 `Artifact.genSnapshot(platform, mode: profile)`，输出 `{BUILD_DIR}/app.so`（`:434`），依赖 `KernelSnapshot()`（`:437`）。
- `AotElfRelease`（`:443`）：`name = 'aot_elf_release'`，输出同样 `{BUILD_DIR}/app.so`（`:461`），依赖同（`:464`）。

**Android 多 ABI**：`AndroidAot`（[`android.dart:185`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L185)）继承 `AotElfBase`，但把输出去掉 ABI 子目录：`{BUILD_DIR}/$_androidAbiName/app.so`（`:219`），`name = 'android_aot_<mode>_<platform>'`（`:196-198`），depfile `flutter_$name.d`（`:222`），并在 build 里自己再起一次 `AOTSnapshotter`（`:228-320`），额外处理 `kDeferredComponents`（`:250-253` 的 `--loading_unit_manifest`）与 Linux arm64 host 的 gen_snapshot 缺失（`:269-275` 的 `throwToolExit`，引 issue #75864）。随后 `AndroidAotBundle`（`:333`）把 `{BUILD_DIR}/<abi>/app.so` 拷成 `{OUTPUT_DIR}/<abi>/app.so`（`:362`），并带上 `manifest.json`（`:377-383`）。

**iOS/macOS（Mach-O dylib）**：`AotAssemblyBase`（[`ios.dart:37`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L37)）与 `AotElfBase` 平行，但多两件事：读 `kSdkRoot` 并用 `xcode.sdkVersion(sdkRoot)` 拿 SDK 版本（`:56-59`、`:94`），以及按 `kIosArchs` 逐架构编译后 lipo（`:69-73`、`:99`）。`AotAssemblyRelease`（`:154`）输出 `{OUTPUT_DIR}/App.framework/App`（`:176`），`AotAssemblyProfile`（`:183`）同样输出（`:205`），两者都依赖 `[Release|ProfileUnpackIOS(), KernelSnapshot()]`。macOS 侧对应 `{OUTPUT_DIR}/App.framework/Versions/A/App`（[`macos.dart:457`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/macos.dart#L457)）。

**`AOTSnapshotter.build` 里 app.so 与 App.framework 的分叉**（[`base/build.dart:115`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L115)）：

- `String aotSharedLibrary = _fileSystem.path.join(outputDir.path, 'app.so');`（`:163`）—— 默认输出名。
- Apple 平台改道（`:165-200`）：`frameworkName = 'App.framework'`，`aotSharedLibrary = <outputPath>/App.framework/App`（`:177`），并加 `--snapshot_kind=app-aot-macho-dylib --macho=... --macho-object=app.o --macho-min-os-version=... --macho-sdk-version=... --macho-rpath=... --macho-install-name=@rpath/App.framework/App`（`:187-197`）。
- 其他平台走 ELF（`:198`）：`--snapshot_kind=app-aot-elf --elf=<outputPath>/app.so`。
- strip 策略分平台（`:203-220`）：Apple 手剥（`stripAfterBuild`）、Android 交给 AGP、其他 `--strip`。
- 调试信息（`:238-246`）：`--dwarf-stack-traces`、`--resolve-dwarf-paths`、`--save-debugging-info=.../app.<arch>.symbols`。

**关键锚点**

- `AotElfBase` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:356`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L356)
- `AotElfBase.build` 里起 AOTSnapshotter [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:367`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L367)
- AotElfBase 的 mainPath = `{BUILD_DIR}/app.dill` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:399`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L399)
- `AotElfProfile` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:416`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L416)
- AotElfProfile 输出 `{BUILD_DIR}/app.so` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:434`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L434)
- `AotElfRelease` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:443`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L443)
- `AndroidAot` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:185`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L185)
- AndroidAot 的 gen_snapshot 输入 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:215`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L215)
- AndroidAot 输出 `{BUILD_DIR}/<abi>/app.so` [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:219`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L219)
- AndroidAot 依赖 KernelSnapshot [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:225`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L225)
- AndroidAot 的 Linux arm64 报错 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:272`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L272)
- `AndroidAotBundle` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:333`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L333)
- AndroidAotBundle 输出 `{OUTPUT_DIR}/<abi>/app.so` [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:362`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L362)
- `AotAssemblyBase` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:37`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L37)
- `AotAssemblyRelease` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:154`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L154)
- iOS AOT 输出 `{OUTPUT_DIR}/App.framework/App` [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:176`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L176)
- `AotAssemblyProfile` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:183`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L183)
- macOS AOT 输出 `{OUTPUT_DIR}/App.framework/Versions/A/App` [`@ packages/flutter_tools/lib/src/build_system/targets/macos.dart:457`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/macos.dart#L457)
- `AOTSnapshotter` 类 [`@ packages/flutter_tools/lib/src/base/build.dart:91`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L91)
- `AOTSnapshotter.build` [`@ packages/flutter_tools/lib/src/base/build.dart:115`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L115)
- **app.so 默认路径** [`@ packages/flutter_tools/lib/src/base/build.dart:163`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L163)
- Apple 平台改道 App.framework [`@ packages/flutter_tools/lib/src/base/build.dart:168`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L168)
- Mach-O dylib 快照参数 [`@ packages/flutter_tools/lib/src/base/build.dart:189`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L189)
- ELF 快照参数 `--snapshot_kind=app-aot-elf` [`@ packages/flutter_tools/lib/src/base/build.dart:198`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L198)
- 调试信息落 `app.<arch>.symbols` [`@ packages/flutter_tools/lib/src/base/build.dart:229`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L229)

**为什么这么设计**

- **`android.dart` 里 `AndroidAot` 重新实现一遍 `build` 而不用 `AotElfBase` 的**，是因为它多两件事：ABI 子目录、deferred components 的 loading unit 清单。它继承 `AotElfBase` 只为了共享 `analyticsName = 'android_aot'`（`:358` 的定义，`:191` 的 `@override` 注释说明用途）。
- **`AndroidAotBundle` 是刻意的一层「拷贝」**：AOT 产物在 `{BUILD_DIR}/<abi>/app.so`，而 Gradle 只认 `{OUTPUT_DIR}/<abi>/app.so`（[`android.dart:360`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L360) 的注释与 `:362`）。这一层存在的意义是「让 build_system 内部布局与宿主约定解耦」，同时把 `manifest.json`（deferred components）一并搬过去。**这篇是全篇「{BUILD_DIR} 与 {OUTPUT_DIR} 双目录」最典型的地方**。
- **Apple 用 Mach-O dylib 而不是 ELF**，因为 iOS 不允许 `dlopen` 任意 `.so`，必须由 Xcode 链接成 `.framework`。`--macho-install-name=@rpath/App.framework/App`（`:196`）就是让 dylib 在 app bundle 里能被正确找到。
- **`--snapshot_kind` 的不同取值把「产物形态」压成一个参数**，好处是 `AOTSnapshotter.build` 只有一个出口，坏处是它内部按平台分叉了 4 段（dylib/elf、strip、debug info、obfuscation），函数变长。

**常见误解**

- ✗「profile 和 release 用不同的 gen_snapshot」。实测**同名但不同路径**：`Artifact.genSnapshot` 的 `getFileName`（[`artifacts.dart:111-125`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L111-L125)）只按 hostPlatform 加 `.exe`，但 `_getEngineArtifactsPath`（`:841`）会按 mode 加 `-profile`/`-release` 后缀（`:856`），因此 profile 与 release 的 gen_snapshot 来自不同目录。Fuchsia 侧更明确：`mode.isRelease ? 'gen_snapshot_product' : 'gen_snapshot'`（`:668`）。
- ✗「`AotElfRelease` 的 `app.so` 就是最终的 libapp.so」。`{BUILD_DIR}/app.so` 是中间产物，`AndroidAotBundle` 拷到 `{OUTPUT_DIR}/<abi>/app.so`，再由 AGP 打进 APK 的 `lib/<abi>/libapp.so`（[`FlutterApplicationInfo.java:9`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterApplicationInfo.java#L9) 的 `DEFAULT_AOT_SHARED_LIBRARY_NAME = "libapp.so"`）。
- ✗「iOS 的 AOT 也产 app.so」。iOS 产 `App.framework/App`（一个 Mach-O dylib），**没有** `app.so`；`AotAssemblyRelease` 的 outputs 明写 `App.framework/App`（[`ios.dart:176`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L176)）。

### 3.7 资源：AssetManifest、字体、shader

**做什么**

资源打包的主入口是 `copyAssets`（[`build_system/targets/assets.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L35)），由三个 Target 调用：

- `CopyAssets`（[`assets.dart:287`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L287)）：`name = 'copy_assets'`，输出到 `{BUILD_DIR}/flutter_assets`（`:322`），依赖 `[LinkHooks(), KernelSnapshot()]`（`:291`）；写 depfile `flutter_assets.d`（`:315`、`:328`）。
- `AndroidAssetBundle`（[`android.dart:29`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L29)）：输出到 `{OUTPUT_DIR}/flutter_assets`（`:53`），debug 时额外把 `app.dill` 拷成 `kernel_blob.bin`、并把 `vm_snapshot_data`/`isolate_snapshot_data`/`vmservice_snapshot.dill` 一起放进 `flutter_assets/`（`:59-78`）；依赖 `[LinkHooks(), KernelSnapshot(), InstallCodeAssets()]`（`:105-109`）。
- `IosAssetBundle`（[`ios.dart:680`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L680)）：iOS/macOS 的对应实现。

`copyAssets` 内部（[`assets.dart:35-115`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L35-L115)）：

1. `AssetBundleFactory.defaultInstance(...).createBundle()`（`:48-54`），其中 `splitDeferredAssets: buildMode != BuildMode.debug && buildMode != BuildMode.jitRelease`（`:53`）—— **debug 不拆 deferred assets**。
2. `assetBundle.build(...)`（`:55-62`），传 `manifestPath: pubspec.yaml`、`packageConfigPath`、`deferredComponentsEnabled`、`targetPlatform`、`flavor`。
3. 按 `entries` 逐个拷贝（`:66-115`），用 `Pool(kMaxOpenFiles)` 限并发（`:66`）；字体走 `iconTreeShaker.subsetFont(...)`（`:95-100`），失败则整文件拷（`:101`）；其他内容 `file.writeAsBytes(await entry.value.contentsAsBytes())`（`:105`）。
4. 汇总 `depfileInputs`（`inputs + additionalDependencies` 去重，`:107-110`）并返回 `Depfile`。

`ManifestAssetBundle.build`（[`asset.dart:313`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L313)）里资源清单的**三个产物**：

- **`AssetManifest.bin`**：`_createAssetManifest`（`:926`）产出 `Map<String, List<String>>`，再 `_createAssetManifestBinary`（`:958`）编码成二进制；`_setIfChanged(_kAssetManifestBinFilename, ...)`（`:682`）。`_kAssetManifestBinFilename` 定义在 `:264`。
- **`AssetManifest.bin.json`**：**仅 web**，`if (targetPlatform == TargetPlatform.web_javascript)`（`:354`）时多写一份 base64 的 JSON（`:355-357`、`:686-689`）。
- **`FontManifest.json`**：`const kFontManifestJson = 'FontManifest.json'`（[`asset.dart:106`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L106)），内容 `json.encode(fonts)`（`:655`），`_setIfChanged(kFontManifestJson, ...)`（`:690`）。
- **`NOTICES`**：`_licenseCollector.obtainLicenses(...)`（`:656-662`），`_setLicenseIfChanged(...)`（`:691`）。

**shader 的时机**很特别：`_getFrameworkShaders()`（[`asset.dart:805`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L805)）无条件把 `ink_sparkle.frag`（`:824-827`，`AssetKind.shader`）和 `stretch_effect.frag`（`:838-848`）加进 `materialAndFrameworkAssets`（`:629-637`），注释明写「For all platforms, include the shaders unconditionally. They are small, and whether they're used is determined only by the app source code and not by the Flutter manifest」（`:630-632`）。**用户 pubspec 里声明的 `flutter: shaders:` 走另一条路**：`_parseAssets`（`:1056`）里 `for (final AssetsEntry shaderEntry in flutterManifest.shaders)`（`:1102`）→ `_parseAssetsFromFolder(..., assetKind: AssetKind.shader, ...)`（`:1133`）。实际编译成 GPU 格式由 `ShaderCompiler`（[`build_system/tools/shader_compiler.dart:147`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L147)）在 `CopyAssets` 的 inputs 里声明（`ShaderCompiler.inputs`，`:193`）、由 `compileShader`（`:208`）执行。

**icon tree shaking** 同理：`IconTreeShaker.inputs`（[`build_system/targets/icon_tree_shaker.dart:76`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L76)）进 `CopyAssets` 的 inputs，`subsetFont`（`:188`）在拷贝时按 `recorded_uses.json` 裁字体。

**关键锚点**

- `copyAssets`（资源拷贝总入口）[`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L35)
- `copyAssets` 的 splitDeferredAssets 条件 [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L53)
- `copyAssets` 调 assetBundle.build [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:55`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L55)
- 字体 subset 调用 [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:95`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L95)
- `CopyAssets` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:287`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L287)
- `CopyAssets` 输出 `{BUILD_DIR}/flutter_assets` [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:322`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L322)
- `CopyAssets` 写 depfile [`@ packages/flutter_tools/lib/src/build_system/targets/assets.dart:328`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L328)
- `AndroidAssetBundle` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:29`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L29)
- `AndroidAssetBundle` 输出 `{OUTPUT_DIR}/flutter_assets` [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L53)
- debug 拷 kernel_blob.bin / vm_snapshot_data [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:59`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L59)
- `DebugAndroidApplication` 声明 debug 的四个 flutter_assets 输出 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:129`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L129)
- `AndroidAssetBundle` 依赖（LinkHooks+KernelSnapshot+InstallCodeAssets）[`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:105`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L105)
- `IosAssetBundle` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:680`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L680)
- `DebugIosApplicationBundle` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:822`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L822)
- iOS bundle target 名 `debug_ios_bundle_flutter_assets` [`@ packages/flutter_tools/lib/src/build_system/targets/ios.dart:826`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L826)
- `ManifestAssetBundle` 类 [`@ packages/flutter_tools/lib/src/asset.dart:225`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L225)
- `kFontManifestJson` 常量 [`@ packages/flutter_tools/lib/src/asset.dart:106`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L106)
- `_kAssetManifestBinFilename` 常量 [`@ packages/flutter_tools/lib/src/asset.dart:264`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L264)
- `ManifestAssetBundle.build` [`@ packages/flutter_tools/lib/src/asset.dart:313`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L313)
- `AssetManifest.bin.json` 仅 web [`@ packages/flutter_tools/lib/src/asset.dart:354`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L354)
- 无条件的框架 shader 注入（注释）[`@ packages/flutter_tools/lib/src/asset.dart:630`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L630)
- 写 `AssetManifest.bin` [`@ packages/flutter_tools/lib/src/asset.dart:682`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L682)
- 写 `AssetManifest.bin.json` [`@ packages/flutter_tools/lib/src/asset.dart:686`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L686)
- 写 `FontManifest.json` [`@ packages/flutter_tools/lib/src/asset.dart:690`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L690)
- `_getFrameworkShaders` [`@ packages/flutter_tools/lib/src/asset.dart:805`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L805)
- `ink_sparkle.frag` 注入 [`@ packages/flutter_tools/lib/src/asset.dart:824`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L824)
- `_createAssetManifest` [`@ packages/flutter_tools/lib/src/asset.dart:926`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L926)
- `_createAssetManifestBinary` [`@ packages/flutter_tools/lib/src/asset.dart:958`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L958)
- `_parseAssets` [`@ packages/flutter_tools/lib/src/asset.dart:1056`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L1056)
- 用户 shader 声明 `flutterManifest.shaders` [`@ packages/flutter_tools/lib/src/asset.dart:1102`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L1102)
- shader 走 `_parseAssetsFromFolder(assetKind: AssetKind.shader)` [`@ packages/flutter_tools/lib/src/asset.dart:1133`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L1133)
- wildcard 资源强制重跑 `DOES_NOT_EXIST_RERUN_FOR_WILDCARD` [`@ packages/flutter_tools/lib/src/asset.dart:678`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L678)
- `ShaderCompiler` 类 [`@ packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart:147`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L147)
- `ShaderCompiler.inputs` [`@ packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart:193`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L193)
- `ShaderCompiler.compileShader` [`@ packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart:208`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L208)
- `IconTreeShaker` 类 [`@ packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:30`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L30)
- `IconTreeShaker.inputs` [`@ packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:76`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L76)
- `IconTreeShaker.subsetFont` [`@ packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:188`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L188)

**为什么这么设计**

- **资源打包发生在 kernel 之后**，因为 icon tree shaking 与 font subset 都要读 `recorded_uses.json`（`CopyAssets` 的 inputs 里有 `{BUILD_DIR}/${LinkHooks.resultFilename}` 与 `KernelSnapshot` 依赖）。这决定了依赖顺序：`KernelSnapshot` → `CopyAssets`，不能反。
- **`AssetManifest.bin` 用二进制而非 JSON**，是因为它要在每次 `flutter run` 时随 DevFS 同步（FLOW-03 的资产热重载），JSON 体积大且解析慢；同时保留 `.bin.json` 只给 web——web 侧 `asset.dart` 的 `_kAssetManifestBinJsonFilename`（`:265`）是给 dart2js 产物在浏览器里读的，因为浏览器没有 `StandardMessageCodec`。
- **框架 shader 无条件打包**（`:630-632`）是刻意的「小体积换零配置」：两个 `.frag` 文件很小，但「用户是否用到」在打包期不可知（canvas 绘制时才知道），所以宁可不判断。
- **wildcard 资源的假文件 hack**（`:678`）：pubspec 里写 `assets: - assets/**` 时，输入文件集合无法静态枚举，`additionalDependencies` 里塞一个不存在的文件，使得 depfile 里永远有「缺失文件」，Gradle 就不会因为「输出比输入新」而跳过任务。注释（`:670-677`）引 issue #56466 并明说「Wildcard directories are not compatible with full incremental builds」。

**常见误解**

- ✗「`AssetManifest.bin` 就是 `AssetManifest.json`」。本版本**没有** `AssetManifest.json`（只有 `.bin` 与 `.bin.json`，后者仅 web）。`_kAssetManifestBinFilename`（`:264`）与 `_kAssetManifestBinJsonFilename`（`:265`）是两个常量。
- ✗「字体只有在 pubspec 里声明才打包」。Material 的图标字体会被自动带上：`_getMaterialFonts()`（`:629` 的 `if (flutterManifest.usesMaterialDesign) ..._getMaterialFonts()`），这就是 pubspec 里 `uses-material-design: true`（模板 `pubspec.yaml.tmpl:44` 附近）的作用。
- ✗「shader 在 pubspec 里不声明就不打」。框架自带的两个 `.frag` 无条件打（`:630`），用户声明的走 `flutterManifest.shaders`（`:1102`）。两者都在 `AssetManifest` 的 `shaders/` 前缀下（`:824`/`:838` 的 `entryUri`），但来源不同。
- ✗「debug 与 release 的 flutter_assets 内容一样」。debug 多 4 个文件（`kernel_blob.bin`/`vm_snapshot_data`/`isolate_snapshot_data`/`vmservice_snapshot.dill`，[`android.dart:129-134`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L129-L134)），release/profile 没有；且 debug 的 `splitDeferredAssets` 为 false（[`assets.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L53)）。

### 3.8 平台产物：Flutter 与宿主构建系统的边界

**做什么**

**Android**：`AndroidGradleBuilder`（[`android/gradle.dart:165`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L165)）实现 `AndroidBuilder` 接口（[`android/android_builder.dart:8`](../../../flutter/packages/flutter_tools/lib/src/android/android_builder.dart#L8)），两个公开入口：`buildApk`（`:239`）与 `buildAab`（`:258`），都转调 `buildGradleApp`（`:497`）。`buildGradleApp` 做这些事：

1. 版本检查：`if (!project.android.isSupportedVersion) _exitWithUnsupportedProjectMessage(...)`（`:507-509`）。
2. 跑 7 个 `ProjectMigrator`（`:511-521`：TopLevelGradleBuildFile / AndroidStudioJavaGradleConflict / MinSdkVersion / MultidexRemoval / CmakeAndroid16kPages / DisableBuiltInKotlin / DisableNewDsl），`await ProjectMigration(migrators).run()`（`:523-524`）。
3. `updateLocalProperties(...)`（`:528-536`）—— 把 `flutter.versionName` / `flutter.versionCode` 写进 `android/local.properties`（[`gradle_utils.dart:1183`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1183)，写入点 `:1239-1246`）。**这是 `--build-name`/`--build-number` 进 Android 产物的通道**。
4. `configOnly` 时提前返回（`:549-551`）。
5. 拼 Gradle 参数（`:562-650`）：`assembleTask = isBuildingBundle ? getBundleTaskFor(buildInfo) : getAssembleTaskFor(buildInfo)`（`:561-563`）；`getAssembleTaskFor`（`:129`）→ `_taskFor('assemble', buildInfo)`（`:117`），`getBundleTaskFor`（`:135`）→ `_taskFor('bundle', buildInfo)`；`-Ptarget=...`（`:608`）、`-Pbase-application-name=...`（`:612`）、`-Pdeferred-components=...`（`:617`）、`-Ptarget-platform=...`（`:596`）、`options.addAll(androidBuildInfo.toGradleConfig())`（`:640`）。
6. `_runGradleTask(assembleTask, ...)`（`:653`），失败 `throwToolExit('Gradle task $assembleTask failed with exit code $exitCode')`（`:678`）。
7. `findBundleFile(project, buildInfo, logger, _analytics)`（`:684`）定位产物、`_performCodeSizeAnalysis`（`:700`）、打印 `Built ${fs.path.relative(bundleFile.path)}`（`:705`）。
8. 产物目录：`getApkDirectory`（`:80`）= `build/app/outputs/flutter-apk`（module 工程是 `build/host/outputs/apk`，`:81-89`）；`getBundleDirectory`（`:92`）= `build/app/outputs/bundle`。

**Gradle 插件的反向调用**是本节的**关键边界**：[`FlutterPlugin.kt:600-604`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L600-L604) 把 `intermediateDir` 设成 `project.layout.buildDirectory.dir("intermediates/flutter/$variantName/")`；`BaseFlutterTaskHelper.createExecSpecActionFromTask`（`:90`）用 `args("--output", "${baseFlutterTask.intermediateDir}")`（`:109`）调 `flutter assemble`；产物由 `CopyFlutterAssetsTask`（[`CopyFlutterAssetsTask.kt:37`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterAssetsTask.kt#L37)，`from(intermediateDir.dir("flutter_assets"))` 在 `:66`）与 `CopyFlutterJniLibsTask`（[`CopyFlutterJniLibsTask.kt:32`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterJniLibsTask.kt#L32)，`from(intermediateDir.dir(abi ?: "null"))` 在 `:57`）收编进 APK。**所以「flutter_tools 与 Gradle 的边界」精确地是 `intermediates/flutter/<variant>/` 这个目录**。

**iOS**：`buildXcodeProject`（[`ios/mac.dart:121`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L121)）是唯一入口，[`commands/build_ios.dart:1027`](../../../flutter/packages/flutter_tools/lib/src/commands/build_ios.dart#L1027) 调用它：

1. `upgradePbxProjWithFlutterAssets(app.project, logger)`（`:153`），失败直接 `XcodeBuildResult(success: false)`。
2. 跑一串 `ProjectMigrator`（`:161-180`：RemoveFrameworkLinkAndEmbedding / XcodeBuildSystem / ProjectBaseConfiguration / ProjectBuildLocation / IOSDeploymentTarget / XcodeProjectObjectVersion / HostAppInfoPlist / XcodeScriptBuildPhase / RemoveBitcode / XcodeThinBinaryBuildPhaseInputPaths / UIApplicationMainDeprecation / SwiftPackageManagerIntegration）。
3. 读 `buildSettings['TARGET_BUILD_DIR']`（`:344`）判断是否增量（`:347-349`）。
4. `xcode.fetchDependenciesAndGenerateXcodebuildArgs(...)`（`:350`）+ `['-configuration', configuration]`（`:355`）拼出 `buildCommands`。
5. `processUtils.run(buildCommands, workingDirectory: app.project.hostAppRoot.path, allowReentrantFlutter: true)`（`:940-944`）—— **`allowReentrantFlutter: true`** 就是「xcodebuild 会反过来调 `flutter assemble`」的机制保证：xcodebuild 跑 Run Script → `xcode_backend.dart` → `flutter assemble`，这个嵌套调用必须被允许。
6. 版本号写 `Generated.xcconfig`：`FLUTTER_BUILD_NAME`（[`ios/xcode_build_settings.dart:212`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L212)）、`FLUTTER_BUILD_NUMBER`（`:216`）。**这是 `--build-number` 进 iOS 产物的通道。**

**macOS**：`buildMacOS`（[`macos/build_macos.dart:91`](../../../flutter/packages/flutter_tools/lib/src/macos/build_macos.dart#L91)）与 iOS 同构，共用 `buildXcodeProject` 之外的一条并行路径（macOS 自己的 `xcode.dart`）；`MacOSBundleFlutterAssets`（[`macos.dart:442`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/macos.dart#L442)）负责资源。

**桌面（Linux/Windows）**：`buildLinux`（[`linux/build_linux.dart:42`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L42)）→ `_runCmake`（`:182`，含 `'-G'`（`:213`）+ CMake 参数）→ `_runBuild`（`:244`，`ninja -C <buildDir> install`（`:255`））。`buildWindows` 走 `visualStudio.cmakePath` + `cmakeGenerator`（[`build_windows.dart:114-116`](../../../flutter/packages/flutter_tools/lib/src/windows/build_windows.dart#L114-L116)）→ `_runCmakeGeneration`（`:126`）→ `_runBuild`。**这两个平台才是真正用 ninja/CMake 的**，与 Dart 侧 build_system 无直接调用关系。

**关键锚点**

- `AndroidBuilder` 接口 [`@ packages/flutter_tools/lib/src/android/android_builder.dart:8`](../../../flutter/packages/flutter_tools/lib/src/android/android_builder.dart#L8)
- `AndroidGradleBuilder` 类 [`@ packages/flutter_tools/lib/src/android/gradle.dart:165`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L165)
- `buildApk` [`@ packages/flutter_tools/lib/src/android/gradle.dart:239`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L239)
- `buildAab` [`@ packages/flutter_tools/lib/src/android/gradle.dart:258`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L258)
- `buildGradleApp` 声明 [`@ packages/flutter_tools/lib/src/android/gradle.dart:497`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L497)
- 版本检查 `isSupportedVersion` [`@ packages/flutter_tools/lib/src/android/gradle.dart:516`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L516)
- `ProjectMigration(migrators)` 执行 [`@ packages/flutter_tools/lib/src/android/gradle.dart:536`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L536)
- `updateLocalProperties` 调用 [`@ packages/flutter_tools/lib/src/android/gradle.dart:540`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L540)
- configOnly 早退 [`@ packages/flutter_tools/lib/src/android/gradle.dart:555`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L555)
- `assembleTask` 选择 [`@ packages/flutter_tools/lib/src/android/gradle.dart:561`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L561)
- `getAssembleTaskFor` [`@ packages/flutter_tools/lib/src/android/gradle.dart:129`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L129)
- `getBundleTaskFor` [`@ packages/flutter_tools/lib/src/android/gradle.dart:135`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L135)
- `_taskFor`（任务名拼装）[`@ packages/flutter_tools/lib/src/android/gradle.dart:117`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L117)
- `-Ptarget=` 传参 [`@ packages/flutter_tools/lib/src/android/gradle.dart:610`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L610)
- `toGradleConfig()` 批量传参 [`@ packages/flutter_tools/lib/src/android/gradle.dart:640`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L640)
- `_runGradleTask` 执行 [`@ packages/flutter_tools/lib/src/android/gradle.dart:653`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L653)
- Gradle 失败 throwToolExit [`@ packages/flutter_tools/lib/src/android/gradle.dart:678`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L678)
- `findBundleFile` 定位产物 [`@ packages/flutter_tools/lib/src/android/gradle.dart:684`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L684)
- `getApkDirectory`（`build/app/outputs/flutter-apk`）[`@ packages/flutter_tools/lib/src/android/gradle.dart:80`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L80)
- `getBundleDirectory`（`build/app/outputs/bundle`）[`@ packages/flutter_tools/lib/src/android/gradle.dart:94`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L94)
- `updateLocalProperties` 定义 [`@ packages/flutter_tools/lib/src/android/gradle_utils.dart:1183`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1183)
- `flutter.versionCode` 写入 [`@ packages/flutter_tools/lib/src/android/gradle_utils.dart:1244`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1244)
- `buildXcodeProject` 定义 [`@ packages/flutter_tools/lib/src/ios/mac.dart:121`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L121)
- `upgradePbxProjWithFlutterAssets` 调用 [`@ packages/flutter_tools/lib/src/ios/mac.dart:153`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L153)
- `TARGET_BUILD_DIR` 读增量判据 [`@ packages/flutter_tools/lib/src/ios/mac.dart:344`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L344)
- `fetchDependenciesAndGenerateXcodebuildArgs` 调用 [`@ packages/flutter_tools/lib/src/ios/mac.dart:350`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L350)
- `xcodebuild` 执行（`allowReentrantFlutter: true`）[`@ packages/flutter_tools/lib/src/ios/mac.dart:943`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L943)
- `FLUTTER_BUILD_NAME` 写 Generated.xcconfig [`@ packages/flutter_tools/lib/src/ios/xcode_build_settings.dart:212`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L212)
- `FLUTTER_BUILD_NUMBER` 写 Generated.xcconfig [`@ packages/flutter_tools/lib/src/ios/xcode_build_settings.dart:216`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L216)
- `buildMacOS` [`@ packages/flutter_tools/lib/src/macos/build_macos.dart:91`](../../../flutter/packages/flutter_tools/lib/src/macos/build_macos.dart#L91)
- `buildLinux` [`@ packages/flutter_tools/lib/src/linux/build_linux.dart:42`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L42)
- Linux `_runCmake` [`@ packages/flutter_tools/lib/src/linux/build_linux.dart:182`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L182)
- Linux CMake `'-G'` [`@ packages/flutter_tools/lib/src/linux/build_linux.dart:213`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L213)
- Linux `_runBuild`（ninja）[`@ packages/flutter_tools/lib/src/linux/build_linux.dart:244`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L244)
- Linux `ninja -C … install` [`@ packages/flutter_tools/lib/src/linux/build_linux.dart:255`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L255)
- Windows CMake generator [`@ packages/flutter_tools/lib/src/windows/build_windows.dart:115`](../../../flutter/packages/flutter_tools/lib/src/windows/build_windows.dart#L115)
- Windows `_runCmakeGeneration` 调用 [`@ packages/flutter_tools/lib/src/windows/build_windows.dart:126`](../../../flutter/packages/flutter_tools/lib/src/windows/build_windows.dart#L126)
- Gradle 插件 `intermediateDir` 定义 [`@ packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt:600`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L600)
- Gradle 插件 `INTERMEDIATES_DIR}/flutter/$variantName` [`@ packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt:603`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L603)
- `INTERMEDIATES_DIR` 常量 [`@ packages/flutter_tools/gradle/src/main/kotlin/FlutterPluginConstants.kt:22`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPluginConstants.kt#L22)
- `FLUTTER_ASSETS_DIRECTORY_NAME` 收编 `flutter_assets` [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterAssetsTask.kt:66`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterAssetsTask.kt#L66)
- `intermediateDir.dir(abi` 收编 ABI 目录 [`@ packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterJniLibsTask.kt:57`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterJniLibsTask.kt#L57)
- Xcode Run Script 调 `assemble` [`@ packages/flutter_tools/bin/xcode_backend.dart:726`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L726)
- Xcode 的 `_unpack_` target 名 [`@ packages/flutter_tools/bin/xcode_backend.dart:603`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L603)
- Xcode 的 `_bundle_flutter_assets` target 名 [`@ packages/flutter_tools/bin/xcode_backend.dart:636`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L636)

**为什么这么设计**

- **边界选在「中间目录」而不是「产物文件」，是为了让宿主构建系统仍然拥有打包权**。flutter_tools 交出 `intermediates/flutter/<variant>/flutter_assets` 与 `lib/<abi>/app.so`，AGP 决定怎么塞进 APK、怎么签名、怎么对齐、怎么拆 ABI。这带来一个重要后果：**Flutter 从不生成 APK**，`build/app/outputs/flutter-apk/app-release.apk` 是 Gradle 写的，flutter_tools 只是**读**它（`findBundleFile`，`:684`）。
- **Gradle 反向调 `flutter assemble` 而不是 flutter_tools 先构建再调 Gradle**，是因为 AGP 掌握 variant 矩阵（flavor × buildType × ABI），只有它知道「这一次要哪些 ABI、什么 mode」。所以流程是 **flutter_tools 驱动 Gradle → Gradle 在某个 task 里回调 flutter assemble**，形成一次嵌套。`allowReentrantFlutter: true`（[`ios/mac.dart:943`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L943)）与 `--no-version-check`（[`BaseFlutterTaskHelper.kt:107`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L107)）都是为这个嵌套服务的：前者允许重入，后者避免嵌套时重复做版本检查。
- **`-Ptarget-platform=...` 与 `-dAndroidArchs=...` 双轨**：前者给 AGP 决定 ABI 拆分，后者给 `flutter assemble` 决定 AOT 目标。两者必须一致，但代码里**没有交叉校验**（`generateRuleNames` 直接用 `targetPlatformValues`，[`gradle.dart:600`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L600) 用 `targetArchs`）。这是 open question 之一。
- **iOS 用 xcodebuild 而非自己调 clang**，同上：签名、entitlements、asset catalog、SwiftPM/CocoaPods 都在 Xcode 手里，flutter_tools 只交 `App.framework` + `flutter_assets` + `Generated.xcconfig`。

**常见误解**

- ✗「android/gradle.dart 里没有 buildGradleApp」。**实测有**：[`android/gradle.dart:497`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L497) 是定义，`:245` 与 `:266` 是两个调用点（分别在 `buildApk`/`buildAab` 内）。全文 3 处命中。
- ✗「`flutter build apk` 会顺手生成 APK」。flutter_tools 只负责把中间产物准备好并**驱动** Gradle；APK 是 Gradle 的产物，flutter_tools 之后只是 `findBundleFile` 去读它。
- ✗「`getAssembleTaskFor` 返回 `assembleDebug`/`assembleRelease` 是硬编码」。它是 `_taskFor('assemble', buildInfo)`（`:129` → `:117`），会拼 flavor：free + release → `assembleFreeRelease`。
- ✗「iOS 也走 Gradle 那套 intermediateDir」。不，iOS 走 `BUILT_PRODUCTS_DIR`（[`xcode_backend.dart:729`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L729) 的 `--output=${environment['BUILT_PRODUCTS_DIR']}/`），由 Xcode 提供。

### 3.9 产物落点：build/ 的目录结构与两个 define 的三条通道

**做什么**

因为本树没有 `build/` 目录，本节全部用**代码里的路径拼接语句**作证。四个根：

1. **`rootBuildDir`**：`Environment` 构造时 `buildDir ?? projectDir.childDirectory('build')`（[`build_system.dart:391`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L391)）。而 `AssembleCommand` 把它覆盖成 `project.directory.childDirectory('.dart_tool').childDirectory('flutter_build')`（[`assemble.dart:340`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L340)）。→ 实际中间目录是 `.dart_tool/flutter_build/`。
2. **`{BUILD_DIR}`**：`rootBuildDir.childDirectory(buildPrefix)`（[`build_system.dart:392`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L392)），`buildPrefix = md5(engineVersion + sorted(defines) + outputDir)` 的 hex（`:389`）。→ `.dart_tool/flutter_build/<32 hex>/`。
3. **`{OUTPUT_DIR}`**：`Environment.outputDir`，由调用方给。`AssembleCommand` 用 `--output`（[`assemble.dart:339`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L339)），Gradle 用 `intermediates/flutter/<variant>/`（[`FlutterPlugin.kt:603`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L603)），Xcode 用 `BUILT_PRODUCTS_DIR`（[`xcode_backend.dart:729`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L729)）。
4. **`build/`（项目级）**：`getBuildDirectory(config, fileSystem)`（[`build_info.dart:865`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L865)），`config.getValue('build-dir') ?? 'build'`，且必须是相对路径（`:868-870`）。派生出：
   - `getAssetBuildDirectory` = `build/flutter_assets`（`:882`）
   - `getIosBuildDirectory` = `build/ios`（`:887`）
   - `getMacOSBuildDirectory` = `build/macos`（`:895`）
   - `getWebBuildDirectory` = `build/web`（`:903`）
   - `getLinuxBuildDirectory`（`:911`，带 flavor 段）

Android 的 `build/` 由 AGP 拥有：`build/app/outputs/flutter-apk`（[`gradle.dart:80`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L80)）、`build/app/outputs/bundle`（`:92`）、`build/intermediates/flutter/<variant>/`（[`FlutterPlugin.kt:603`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L603)）。

**`--build-number` 进产物的三条通道**：

1. **Environment.defines**：`kBuildNumber`（[`build_info.dart:1107`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L1107)）在 `BuildInfo.toBuildSystemEnvironment()` 里 `kBuildNumber: ?buildNumber`（`:322`）。这条 define 只被**桌面与 web** 消费：[`linux.dart:180-181`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/linux.dart#L180-L181)（`versionInfo['build_number'] = defines[kBuildNumber]`）、[`web.dart:1386-1387`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/web.dart#L1386-L1387)（同）。Android/iOS 的 target **不读** kBuildNumber。
2. **Android local.properties**：`updateLocalProperties`（[`gradle_utils.dart:1183`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1183)）把 `flutter.versionCode` 写成 `validatedBuildNumberForPlatform(TargetPlatform.android_arm, buildInfo.buildNumber ?? project.manifest.buildNumber, ...)`（`:1239-1244`）。Gradle 从 local.properties 读 versionCode。
3. **iOS Generated.xcconfig**：`FLUTTER_BUILD_NUMBER=$buildNumber`（[`xcode_build_settings.dart:216`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L216)），`buildNumber` 来自 `parsedBuildNumber(manifest:, logger:, buildInfo:) ?? '1'`（`:214-215`）。Xcode 从 xcconfig 读。

**`--dart-define` 进产物的通道**：

1. `BuildInfo.toBuildSystemEnvironment()` 里 `if (dartDefines.isNotEmpty) kDartDefines: encodeDartDefines(dartDefines)`（[`build_info.dart:309`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L309)），`kDartDefines = 'DartDefines'`（`:957`），`encodeDartDefines`（`:1141`）做 base64。
2. `KernelSnapshot` build 里 `decodeDartDefines(environment.defines, kDartDefines)`（[`common.dart:276`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L276)）解回来，[`compile.dart:368`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L368) 的 `for (final Object dartDefine in dartDefines) '-D$dartDefine'` 传给 frontend_server。**这是唯一真正影响 Dart 编译产物的通道**。
3. 同时（冗余地）`toGradleConfig()` 里 `'-Pdart-defines=${encodeDartDefines(buildInfo.dartDefines)}'`（[`build_info.dart:450`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L450)），Gradle 再把它作为 `-dDartDefines=` 传回 `flutter assemble`（[`BaseFlutterTaskHelper.kt:132`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L132)）。**同一个值走两条路**，最终在 `_parseDefines`（[`assemble.dart:382-386`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L382-L386)）里 `results[kDartDefines] = dartDefines.join(',')` 覆盖。

**关键锚点**

- `rootBuildDir` 默认 `projectDir/build` [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:391`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L391)
- `{BUILD_DIR}` 常量 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:549`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L549)
- `{OUTPUT_DIR}` 常量 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:558`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L558)
- `{PROJECT_DIR}` 常量 [`@ packages/flutter_tools/lib/src/build_system/build_system.dart:541`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L541)
- assemble 的 buildDir = `.dart_tool/flutter_build`：`buildDir: project.directory.childDirectory` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:340`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L340)
- assemble 的 outputDir 来自 `--output` [`@ packages/flutter_tools/lib/src/commands/assemble.dart:339`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L339)
- `getBuildDirectory`（`build-dir` 配置，默认 `build`）[`@ packages/flutter_tools/lib/src/build_info.dart:865`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L865)
- `getAssetBuildDirectory`（`build/flutter_assets`）[`@ packages/flutter_tools/lib/src/build_info.dart:882`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L882)
- `getIosBuildDirectory`（`build/ios`）[`@ packages/flutter_tools/lib/src/build_info.dart:887`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L887)
- `getMacOSBuildDirectory`（`build/macos`）[`@ packages/flutter_tools/lib/src/build_info.dart:895`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L895)
- `getWebBuildDirectory`（`build/web`）[`@ packages/flutter_tools/lib/src/build_info.dart:903`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L903)
- `getLinuxBuildDirectory` [`@ packages/flutter_tools/lib/src/build_info.dart:911`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L911)
- `kBuildNumber` 常量 [`@ packages/flutter_tools/lib/src/build_info.dart:1107`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L1107)
- `kBuildNumber` 进 defines [`@ packages/flutter_tools/lib/src/build_info.dart:322`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L322)
- `kDartDefines` 常量 [`@ packages/flutter_tools/lib/src/build_info.dart:957`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L957)
- `kDartDefines` 进 defines [`@ packages/flutter_tools/lib/src/build_info.dart:309`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L309)
- `encodeDartDefines`（base64）[`@ packages/flutter_tools/lib/src/build_info.dart:1141`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L1141)
- `-Pdart-defines` 给 Gradle [`@ packages/flutter_tools/lib/src/build_info.dart:450`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L450)
- `toBuildSystemEnvironment` [`@ packages/flutter_tools/lib/src/build_info.dart:304`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L304)
- `decodeDartDefines` 在 KernelSnapshot [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:276`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L276)
- `-D$dartDefine` 传给 frontend_server [`@ packages/flutter_tools/lib/src/compile.dart:368`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L368)
- Linux 消费 kBuildNumber [`@ packages/flutter_tools/lib/src/build_system/targets/linux.dart:180`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/linux.dart#L180)
- Web 消费 kBuildNumber [`@ packages/flutter_tools/lib/src/build_system/targets/web.dart:1386`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/web.dart#L1386)
- Android 的 `flutter.versionCode` [`@ packages/flutter_tools/lib/src/android/gradle_utils.dart:1244`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1244)
- iOS 的 `FLUTTER_BUILD_NUMBER` [`@ packages/flutter_tools/lib/src/ios/xcode_build_settings.dart:216`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L216)
- Gradle 的 `INTERMEDIATES_DIR}/flutter/$variantName` [`@ packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt:603`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L603)
- Xcode 的 `BUILT_PRODUCTS_DIR` 作 --output [`@ packages/flutter_tools/bin/xcode_backend.dart:729`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L729)

**为什么这么设计**

- **把中间目录放在 `.dart_tool/` 而不是 `build/`，是为了让 `flutter clean` 与宿主构建系统的 clean 互不干扰**。`.dart_tool/flutter_build` 是 flutter_tools 的私有领地，AGP 的 `build/` 是 AGP 的领地，Xcode 的 `BUILT_PRODUCTS_DIR` 是 Xcode 的领地。三方各自清理，不会误删对方的增量状态。
- **buildPrefix 用 md5 而不是可读名（如 `debug-android-arm64`）**，是为了「配置空间无上限」：defines 可以有任意多个 key，md5 保证任何组合都能得到唯一目录，不需要枚举。代价是目录名不可读，排查问题时必须知道「改了 define 就换目录」这件事——这是本篇最反直觉的一处。
- **`--build-number` 走三条不同通道而不是统一走 defines**，是因为三个平台消费它的时机不同：Android 在 Gradle 配置阶段（local.properties），iOS 在 Xcode 构建阶段（xcconfig），桌面/web 在 Dart 侧生成 `version.json`（targets 里读 defines）。强行统一反而要在三个地方各做一次转换。

**常见误解**

- ✗「产物在 `build/flutter_assets`」。那只是 `BundleBuilder`（[`bundle_builder.dart:34`](../../../flutter/packages/flutter_tools/lib/src/bundle_builder.dart#L34)）用的 `assetDirPath` 默认值（`bundle.dart` 的 `getAssetBuildDirectory`，[`build_info.dart:882`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L882)）；`flutter build apk` 走 assemble，`{OUTPUT_DIR}` 是 `intermediates/flutter/<variant>/`。
- ✗「改了 `--build-number` 会全量重建」。不会：`kBuildNumber` 进了 `defines`，而 `defines` 参与 buildDir 的 md5（[`build_system.dart:376-392`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L376-L392)），所以**确实会换一个新 build 目录**——从「缓存复用」角度看等价于全量重建，但从「旧目录还在」角度看不是。这是 buildPrefix 设计的一个副作用。
- ✗「`--dart-define` 只有一条通道」。实测三条（defines / `-Pdart-defines` 给 Gradle / Gradle 再 `-dDartDefines` 传回），最终都在 `_parseDefines` 里汇合。
- ✗「`build/` 是 flutter_tools 生成的」。Android 的 `build/app/**` 是 AGP 写的；flutter_tools 只在 create 时往 `analysis_options.yaml` 里加一条 `exclude: - build/**`（`analysis_options.yaml.tmpl:12-14`）来避免 analyzer 扫构建产物。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `CreateCommand.runCommand` | [`packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) | create 入口，纯文本流水线起点 |
| 2 | `CreateCommand` | [`packages/flutter_tools/lib/src/commands/create.dart:46`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L46) | `class CreateCommand extends FlutterCommand with CreateBase` |
| 3 | `stringsArg('platforms')` | [`packages/flutter_tools/lib/src/commands/create.dart:380`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L380) | `--platforms` 解析点 |
| 4 | `includeAndroid` | [`packages/flutter_tools/lib/src/commands/create.dart:471`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L471) | featureFlag ∧ platforms，平台目录生成的判定 |
| 5 | `createTemplateContext` | [`packages/flutter_tools/lib/src/commands/create.dart:496`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L496) | mustache 上下文（六个平台布尔位） |
| 6 | `cache.dartSdkBuild` | [`packages/flutter_tools/lib/src/commands/create.dart:422`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L422) | create 唯一碰 cache 处，只取版本字符串 |
| 7 | `generateApp` | [`packages/flutter_tools/lib/src/commands/create.dart:544`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L544) | app 模板分派（`['app','app_test_widget']`） |
| 8 | `_generatePubspecLock` | [`packages/flutter_tools/lib/src/commands/create.dart:1523`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L1523) | 生成 pubspec.lock |
| 9 | `pub.get` | [`packages/flutter_tools/lib/src/commands/create.dart:607`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L607) | create 后的 pub get |
| 10 | `ensureReadyForPlatformSpecificTooling` | [`packages/flutter_tools/lib/src/commands/create.dart:621`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L621) | 平台专有工具链就绪 |
| 11 | `CreateBase` | [`packages/flutter_tools/lib/src/commands/create_base.dart:41`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L41) | `mixin CreateBase on FlutterCommand` |
| 12 | `renderTemplate` | [`packages/flutter_tools/lib/src/commands/create_base.dart:445`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L445) | 单模板渲染 |
| 13 | `renderMerged` | [`packages/flutter_tools/lib/src/commands/create_base.dart:475`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L475) | 多模板合并（后者覆盖前者） |
| 14 | `generateApp` | [`packages/flutter_tools/lib/src/commands/create_base.dart:504`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L504) | 渲染 + gradle wrapper + .metadata |
| 15 | `metadata.writeFile()` | [`packages/flutter_tools/lib/src/commands/create_base.dart:607`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L607) | `.metadata` 落盘调用点 |
| 16 | `_injectGradleWrapper` | [`packages/flutter_tools/lib/src/commands/create_base.dart:704`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L704) | 从 cache 拷 gradlew |
| 17 | `_templateManifest` | [`packages/flutter_tools/lib/src/commands/create_base.dart:673`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L673) | template_manifest.json 校验集 |
| 18 | `FlutterProjectMetadata.writeFile` | [`packages/flutter_tools/lib/src/flutter_project_metadata.dart:242`](../../../flutter/packages/flutter_tools/lib/src/flutter_project_metadata.dart#L242) | `.metadata` 真实写入实现 |
| 19 | `directoryInPackage` | [`packages/flutter_tools/lib/src/template.dart:43`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L43) | `<flutterRoot>/packages/flutter_tools/templates/<name>` |
| 20 | `Template.fromName` | [`packages/flutter_tools/lib/src/template.dart:157`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L157) | 按名取模板目录 |
| 21 | `Template.merged` | [`packages/flutter_tools/lib/src/template.dart:178`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L178) | 多源合并 |
| 22 | `Template.render` | [`packages/flutter_tools/lib/src/template.dart:221`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L221) | 平台门控 + 后缀剥离 |
| 23 | `templateExtension` | [`packages/flutter_tools/lib/src/template.dart:209`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L209) | `.tmpl` 与三种变体常量 |
| 24 | `GradleWrapper` | [`packages/flutter_tools/lib/src/flutter_cache.dart:544`](../../../flutter/packages/flutter_tools/lib/src/flutter_cache.dart#L544) | gradle_wrapper 属 universal artifact |
| 25 | `Target` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:128`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L128) | 构建步骤抽象 |
| 26 | `Target.dependencies` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:146`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L146) | 依赖声明 |
| 27 | `Target.depfiles` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:158`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L158) | depfile 声明，默认空 |
| 28 | `Target.buildKey` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:167`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L167) | 配置变更判据，默认 null |
| 29 | `Target._toNode` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:179`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L179) | Target 树 → Node 树 |
| 30 | `Target._writeStamp` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:201`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L201) | 写 `{name}.stamp`（inputs/outputs/buildKey） |
| 31 | `_findStampFile` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:259`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L259) | stamp 文件名 `$name.stamp` |
| 32 | `CompositeTarget` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:282`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L282) | 空 build，只组织依赖 |
| 33 | `Environment` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:345`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L345) | 不可变配置 + 服务容器 |
| 34 | `buildPrefix = md5` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:389`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L389) | defines/engineVersion/outputDir 的 md5 |
| 35 | `rootBuildDir` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:391`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L391) | 默认 `projectDir/build` |
| 36 | `Environment.defines` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:601`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L601) | `Map<String,String>` 配置 |
| 37 | `depFileService` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:657`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L657) | DepfileService 挂载点 |
| 38 | `BuildSystem` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:688`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L688) | 只有 build/buildIncremental 两个方法 |
| 39 | `FlutterBuildSystem` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:710`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L710) | 唯一实现 |
| 40 | `checkCycles` 调用 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:752`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L752) | 建树后、执行前的查环 |
| 41 | `_toNode` 调用 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:759`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L759) | 建 Node 树 |
| 42 | `invokeTarget` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1000`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1000) | 并发递归调度器（本篇重点） |
| 43 | `Future.wait(...map(invokeTarget))` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1001`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1001) | 依赖全并发启，非拓扑排序 |
| 44 | `AsyncMemoizer` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1005`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1005) | 按 target.name 去重（菱形依赖） |
| 45 | `_invokeInternal` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1008`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1008) | 单 target 执行：跳过判断→build→写 stamp |
| 46 | `canSkip` 判据 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1042`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1042) | depfile 缺失时短路 computeChanges |
| 47 | `target.canSkip` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1057`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1057) | 运行时跳过钩子 |
| 48 | `target.build(environment)` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1063`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1063) | 真正干活 |
| 49 | `resolveInputs` after build | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1065`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1065) | build 后重解析（wildcard） |
| 50 | `updateGraph` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1025`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1025) | 中间产物不算 build 输入 |
| 51 | `_writeStamp` 调用 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1077`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1077) | 成功后才写 stamp |
| 52 | `clearStamp` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1090`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1090) | 异常时删 stamp（保证重跑） |
| 53 | `checkCycles` 实现 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1149`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1149) | DFS + stack 双 Set |
| 54 | `computeChanges` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:1297`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1297) | 增量判据主体 |
| 55 | `resourcePool` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:981`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L981) | 并发上限 = CPU 核数 |
| 56 | `trackSharedBuildDirectory` | [`packages/flutter_tools/lib/src/build_system/build_system.dart:800`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L800) | 跨 build 的产物回收 |
| 57 | `outputs.json` 写入 | [`packages/flutter_tools/lib/src/build_system/build_system.dart:807`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L807) | 本轮产物清单 |
| 58 | `FileStoreStrategy` | [`packages/flutter_tools/lib/src/build_system/file_store.dart:67`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L67) | hash / timestamp 双策略 |
| 59 | `kFileCache` | [`packages/flutter_tools/lib/src/build_system/file_store.dart:103`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L103) | `.filecache` 文件名 |
| 60 | `diffFileList` | [`packages/flutter_tools/lib/src/build_system/file_store.dart:178`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L178) | 按策略算 dirty |
| 61 | `timestamp` 策略分支 | [`packages/flutter_tools/lib/src/build_system/file_store.dart:73`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L73) | 热重载路径用的判据 |
| 62 | `SourceVisitor` | [`packages/flutter_tools/lib/src/build_system/source.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L35) | Source → File 解析器 |
| 63 | `visitDepfile` | [`packages/flutter_tools/lib/src/build_system/source.dart:65`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L65) | depfile 缺失 → containsNewDepfile |
| 64 | `DepfileService.writeToFile` | [`packages/flutter_tools/lib/src/build_system/depfile.dart:29`](../../../flutter/packages/flutter_tools/lib/src/build_system/depfile.dart#L29) | 写 Make 风格 `.d` |
| 65 | `KernelSnapshot` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:137`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L137) | Dart → app.dill |
| 66 | `dillName` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:172`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L172) | `app.dill` |
| 67 | `depfile` 常量 | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:161`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L161) | `kernel_snapshot_program.d` |
| 68 | `aot: buildMode.isPrecompiled` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:285`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L285) | **模式差异点 1** |
| 69 | `trackWidgetCreation && …!= release` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:287`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L287) | **模式差异点 2** |
| 70 | `initializeFromDill` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:290`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L290) | **模式差异点 3** |
| 71 | `linkPlatformKernelIn` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:292`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L292) | **模式差异点 4** |
| 72 | `depFilePath` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:294`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L294) | `{BUILD_DIR}/<name>.d` |
| 73 | `AotElfBase` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:356`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L356) | AOT 抽象基类 |
| 74 | `AotElfProfile` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:416`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L416) | profile 产 `{BUILD_DIR}/app.so` |
| 75 | `AotElfRelease` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:443`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L443) | release 产 `{BUILD_DIR}/app.so` |
| 76 | `CopyFlutterBundle` | [`packages/flutter_tools/lib/src/build_system/targets/common.dart:30`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L30) | `build bundle` 的 assemble 化 |
| 77 | `copyAssets` | [`packages/flutter_tools/lib/src/build_system/targets/assets.dart:35`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L35) | 资源拷贝总入口 |
| 78 | `splitDeferredAssets` | [`packages/flutter_tools/lib/src/build_system/targets/assets.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L53) | debug 不拆 deferred |
| 79 | `CopyAssets` | [`packages/flutter_tools/lib/src/build_system/targets/assets.dart:287`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/assets.dart#L287) | 输出 `{BUILD_DIR}/flutter_assets` |
| 80 | `AndroidAssetBundle` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:29`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L29) | Android 资源+debug 运行时 |
| 81 | `flutter_assets` 输出目录 | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L53) | `{OUTPUT_DIR}/flutter_assets` |
| 82 | debug 拷 4 件 | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:59`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L59) | kernel_blob.bin / vm_snapshot_data / … |
| 83 | `DebugAndroidApplication` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:114`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L114) | debug 的四个 flutter_assets 输出 |
| 84 | `AotAndroidAssetBundle` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:139`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L139) | profile/release 只打资源 |
| 85 | `ProfileAndroidApplication` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:147`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L147) | profile = AotElfProfile + AotAndroidAssetBundle |
| 86 | `ReleaseAndroidApplication` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:161`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L161) | release 同上 |
| 87 | `AndroidAot` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:185`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L185) | 多 ABI AOT |
| 88 | 输出 `{BUILD_DIR}/<abi>/app.so` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:219`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L219) | ABI 子目录 |
| 89 | `AndroidAotBundle` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:333`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L333) | `{BUILD_DIR}` → `{OUTPUT_DIR}` 拷贝层 |
| 90 | 输出 `{OUTPUT_DIR}/<abi>/app.so` | [`packages/flutter_tools/lib/src/build_system/targets/android.dart:362`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L362) | Gradle 消费的路径 |
| 91 | `AotAssemblyBase` | [`packages/flutter_tools/lib/src/build_system/targets/ios.dart:37`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L37) | iOS AOT（Mach-O dylib） |
| 92 | `AotAssemblyRelease` | [`packages/flutter_tools/lib/src/build_system/targets/ios.dart:154`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L154) | iOS release AOT |
| 93 | 输出 `App.framework/App` | [`packages/flutter_tools/lib/src/build_system/targets/ios.dart:176`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L176) | **无 app.so** |
| 94 | `IosAssetBundle` | [`packages/flutter_tools/lib/src/build_system/targets/ios.dart:680`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L680) | iOS 资源打包 |
| 95 | `debug_ios_bundle_flutter_assets` | [`packages/flutter_tools/lib/src/build_system/targets/ios.dart:826`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L826) | Xcode 点名的 target |
| 96 | `MacOSBundleFlutterAssets` | [`packages/flutter_tools/lib/src/build_system/targets/macos.dart:442`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/macos.dart#L442) | macOS 资源打包 |
| 97 | `App.framework/Versions/A/App` | [`packages/flutter_tools/lib/src/build_system/targets/macos.dart:457`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/macos.dart#L457) | macOS AOT 输出 |
| 98 | `Dart2JSTarget` | [`packages/flutter_tools/lib/src/build_system/targets/web.dart:340`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/web.dart#L340) | web 编译（本篇只确认同构） |
| 99 | `WebReleaseBundle` | [`packages/flutter_tools/lib/src/build_system/targets/web.dart:1181`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/web.dart#L1181) | web 产物打包 |
| 100 | `AssembleCommand` | [`packages/flutter_tools/lib/src/commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109) | build_system 的 CLI 门面 |
| 101 | `runCommand` | [`packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401) | **契约 exit/entry 锚点** |
| 102 | `_kDefaultTargets` | [`packages/flutter_tools/lib/src/commands/assemble.dart:41`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L41) | 全部可点名 target |
| 103 | `createTargets` | [`packages/flutter_tools/lib/src/commands/assemble.dart:237`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L237) | 名字 → Target |
| 104 | `_createEnvironment` | [`packages/flutter_tools/lib/src/commands/assemble.dart:305`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L305) | Environment 构造 |
| 105 | `_define` 选项 | [`packages/flutter_tools/lib/src/commands/assemble.dart:136`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L136) | `-d key=value` |
| 106 | `_depfile` 选项 | [`packages/flutter_tools/lib/src/commands/assemble.dart:156`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L156) | 整次 build 的 depfile |
| 107 | `_output` 选项 | [`packages/flutter_tools/lib/src/commands/assemble.dart:181`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L181) | `{OUTPUT_DIR}` 来源 |
| 108 | `_parseDefines` | [`packages/flutter_tools/lib/src/commands/assemble.dart:363`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L363) | `-d` → Map，首个 `=` 切分 |
| 109 | defines 进 Environment | [`packages/flutter_tools/lib/src/commands/assemble.dart:343`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L343) | `_define` + `decodedDefines` 合并 |
| 110 | `buildDir: project.directory.childDirectory` | [`packages/flutter_tools/lib/src/commands/assemble.dart:340`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L340) | `.dart_tool/flutter_build` 覆盖点 |
| 111 | `CompositeTarget(targets)` | [`packages/flutter_tools/lib/src/commands/assemble.dart:435`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L435) | 多目标合成一次 build |
| 112 | `_buildSystem.build` | [`packages/flutter_tools/lib/src/commands/assemble.dart:439`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L439) | 调 BuildSystem |
| 113 | `_depfile` 写出 | [`packages/flutter_tools/lib/src/commands/assemble.dart:471`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L471) | 构建后汇总 IO 到 --depfile |
| 114 | `writeListIfChanged` | [`packages/flutter_tools/lib/src/commands/assemble.dart:481`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L481) | `--build-inputs/-outputs` |
| 115 | `KernelCompiler` | [`packages/flutter_tools/lib/src/compile.dart:264`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L264) | frontend_server 驱动 |
| 116 | `compile` | [`packages/flutter_tools/lib/src/compile.dart:285`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L285) | 编译主函数 |
| 117 | `buildModeOptions` | [`packages/flutter_tools/lib/src/compile.dart:222`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L222) | 三模式编译器开关总表 |
| 118 | `--enable-asserts` | [`packages/flutter_tools/lib/src/compile.dart:230`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L230) | debug 独有 |
| 119 | `-Ddart.vm.profile=true` | [`packages/flutter_tools/lib/src/compile.dart:236`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L236) | profile 段（段头在 :232） |
| 120 | `-Ddart.vm.product=true` | [`packages/flutter_tools/lib/src/compile.dart:245`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L245) | release 段（段头在 :243） |
| 121 | `-D$dartDefine` | [`packages/flutter_tools/lib/src/compile.dart:368`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L368) | dart-define 进编译 |
| 122 | `_commandToStartFrontendServer` | [`packages/flutter_tools/lib/src/compile.dart:430`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L430) | 两种启动方式分支 |
| 123 | `engineDartAotRuntimePath` | [`packages/flutter_tools/lib/src/compile.dart:466`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L466) | 常规路径：dartaotruntime 打头 |
| 124 | `frontendServerSnapshotForEngineDartSdk` | [`packages/flutter_tools/lib/src/compile.dart:467`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L467) | 引擎侧 artifact 快照路径 |
| 125 | `--tfa` | [`packages/flutter_tools/lib/src/compile.dart:374`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L374) | AOT 编译（分支在 :372） |
| 126 | `--output-dill` | [`packages/flutter_tools/lib/src/compile.dart:379`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L379) | 输出路径 |
| 127 | `--depfile`（条件） | [`packages/flutter_tools/lib/src/compile.dart:382`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L382) | 条件判断在 :380，fileSystemRoots 空时才传 |
| 128 | `--initialize-from-dill` | [`packages/flutter_tools/lib/src/compile.dart:390`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L390) | JIT 起步（分支在 :388） |
| 129 | `AOTSnapshotter` | [`packages/flutter_tools/lib/src/base/build.dart:91`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L91) | gen_snapshot 封装 |
| 130 | `AOTSnapshotter.build` | [`packages/flutter_tools/lib/src/base/build.dart:115`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L115) | 本篇 exit_anchor |
| 131 | `app.so` 默认路径 | [`packages/flutter_tools/lib/src/base/build.dart:163`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L163) | `outputDir/app.so` |
| 132 | Apple 改道 App.framework | [`packages/flutter_tools/lib/src/base/build.dart:168`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L168) | `frameworkName = 'App.framework'` |
| 133 | `app-aot-macho-dylib` | [`packages/flutter_tools/lib/src/base/build.dart:189`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L189) | iOS/macOS 快照类型 |
| 134 | `app-aot-elf` | [`packages/flutter_tools/lib/src/base/build.dart:198`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L198) | Android/桌面快照类型 |
| 135 | `app.<arch>.symbols` | [`packages/flutter_tools/lib/src/base/build.dart:229`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L229) | 调试信息落点 |
| 136 | `Artifact` 枚举 | [`packages/flutter_tools/lib/src/artifacts.dart:29`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L29) | 引擎产物注册表 |
| 137 | `genSnapshot` | [`packages/flutter_tools/lib/src/artifacts.dart:31`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L31) | `gen_snapshot`（C++ 可执行） |
| 138 | `flutterTester` | [`packages/flutter_tools/lib/src/artifacts.dart:37`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L37) | `flutter_tester`（C++ 可执行） |
| 139 | `frontendServerSnapshotForEngineDartSdk` | [`packages/flutter_tools/lib/src/artifacts.dart:67`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L67) | `frontend_server_aot.dart.snapshot` |
| 140 | `engineDartAotRuntime` | [`packages/flutter_tools/lib/src/artifacts.dart:64`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L64) | `dartaotruntime`（执行上面那个快照） |
| 141 | `platformKernelDill` | [`packages/flutter_tools/lib/src/artifacts.dart:49`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L49) | `platform_strong.dill` |
| 142 | `_getEngineArtifactsPath` | [`packages/flutter_tools/lib/src/artifacts.dart:841`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L841) | 按 platform+mode 拼目录 |
| 143 | `genSnapshot` 按 mode 命名 | [`packages/flutter_tools/lib/src/artifacts.dart:668`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L668) | Fuchsia：`gen_snapshot_product` |
| 144 | `AndroidGradleBuilder` | [`packages/flutter_tools/lib/src/android/gradle.dart:165`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L165) | Android 宿主集成 |
| 145 | `buildApk` | [`packages/flutter_tools/lib/src/android/gradle.dart:239`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L239) | APK 入口 |
| 146 | `buildAab` | [`packages/flutter_tools/lib/src/android/gradle.dart:258`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L258) | AAB 入口 |
| 147 | `buildGradleApp` | [`packages/flutter_tools/lib/src/android/gradle.dart:497`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L497) | **真实入口（实测存在）** |
| 148 | `assembleTask` 选择 | [`packages/flutter_tools/lib/src/android/gradle.dart:561`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L561) | assembleRelease / bundleRelease |
| 149 | `getAssembleTaskFor` | [`packages/flutter_tools/lib/src/android/gradle.dart:129`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L129) | `_taskFor('assemble', …)` |
| 150 | `_taskFor` | [`packages/flutter_tools/lib/src/android/gradle.dart:117`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L117) | 任务名 + flavor 拼装 |
| 151 | `_runGradleTask` | [`packages/flutter_tools/lib/src/android/gradle.dart:653`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L653) | 执行 Gradle |
| 152 | `getApkDirectory` | [`packages/flutter_tools/lib/src/android/gradle.dart:80`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L80) | `build/app/outputs/flutter-apk` |
| 153 | `getBundleDirectory` | [`packages/flutter_tools/lib/src/android/gradle.dart:94`](../../../flutter/packages/flutter_tools/lib/src/android/gradle.dart#L94) | `build/app/outputs/bundle` |
| 154 | `updateLocalProperties` | [`packages/flutter_tools/lib/src/android/gradle_utils.dart:1183`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1183) | 写 local.properties |
| 155 | `flutter.versionCode` | [`packages/flutter_tools/lib/src/android/gradle_utils.dart:1244`](../../../flutter/packages/flutter_tools/lib/src/android/gradle_utils.dart#L1244) | build-number → Android |
| 156 | `buildXcodeProject` | [`packages/flutter_tools/lib/src/ios/mac.dart:121`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L121) | iOS 唯一入口 |
| 157 | `allowReentrantFlutter` 的 run | [`packages/flutter_tools/lib/src/ios/mac.dart:943`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L943) | xcodebuild 反向调 assemble |
| 158 | `FLUTTER_BUILD_NAME` | [`packages/flutter_tools/lib/src/ios/xcode_build_settings.dart:212`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L212) | build-name → iOS |
| 159 | `FLUTTER_BUILD_NUMBER` | [`packages/flutter_tools/lib/src/ios/xcode_build_settings.dart:216`](../../../flutter/packages/flutter_tools/lib/src/ios/xcode_build_settings.dart#L216) | build-number → iOS |
| 160 | `buildMacOS` | [`packages/flutter_tools/lib/src/macos/build_macos.dart:91`](../../../flutter/packages/flutter_tools/lib/src/macos/build_macos.dart#L91) | macOS 入口 |
| 161 | `buildLinux` | [`packages/flutter_tools/lib/src/linux/build_linux.dart:42`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L42) | Linux 入口 |
| 162 | `-G Ninja` | [`packages/flutter_tools/lib/src/linux/build_linux.dart:213`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L213) | **唯一的 ninja 生成点** |
| 163 | `ninja -C … install` | [`packages/flutter_tools/lib/src/linux/build_linux.dart:255`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L255) | **唯一的 ninja 执行点** |
| 164 | `cmakeGenerator` | [`packages/flutter_tools/lib/src/windows/build_windows.dart:115`](../../../flutter/packages/flutter_tools/lib/src/windows/build_windows.dart#L115) | Windows 的 CMake 后端 |
| 165 | `ManifestAssetBundle` | [`packages/flutter_tools/lib/src/asset.dart:225`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L225) | 资源清单打包 |
| 166 | `kFontManifestJson` | [`packages/flutter_tools/lib/src/asset.dart:106`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L106) | `FontManifest.json` |
| 167 | `_kAssetManifestBinFilename` | [`packages/flutter_tools/lib/src/asset.dart:264`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L264) | `AssetManifest.bin` |
| 168 | `AssetManifest.bin.json` 仅 web | [`packages/flutter_tools/lib/src/asset.dart:354`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L354) | web 专用 JSON |
| 169 | 框架 shader 无条件注入 | [`packages/flutter_tools/lib/src/asset.dart:630`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L630) | ink_sparkle / stretch_effect |
| 170 | `ink_sparkle.frag` | [`packages/flutter_tools/lib/src/asset.dart:824`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L824) | 框架 shader 之一 |
| 171 | `_createAssetManifest` | [`packages/flutter_tools/lib/src/asset.dart:926`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L926) | manifest 结构 |
| 172 | `_createAssetManifestBinary` | [`packages/flutter_tools/lib/src/asset.dart:958`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L958) | 二进制编码 |
| 173 | 用户 shader 声明 | [`packages/flutter_tools/lib/src/asset.dart:1102`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L1102) | `flutterManifest.shaders` |
| 174 | wildcard 强制重跑 | [`packages/flutter_tools/lib/src/asset.dart:678`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L678) | `DOES_NOT_EXIST_RERUN_FOR_WILDCARD` |
| 175 | `ShaderCompiler` | [`packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart:147`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L147) | shader → GPU 格式 |
| 176 | `ShaderCompiler.inputs` | [`packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart:193`](../../../flutter/packages/flutter_tools/lib/src/build_system/tools/shader_compiler.dart#L193) | 进 CopyAssets inputs |
| 177 | `IconTreeShaker` | [`packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:30`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L30) | 图标字体裁剪 |
| 178 | `IconTreeShaker.inputs` | [`packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:76`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L76) | 进 CopyAssets inputs |
| 179 | `subsetFont` | [`packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart:188`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/icon_tree_shaker.dart#L188) | 按 recorded_uses 裁字体 |
| 180 | `getBuildDirectory` | [`packages/flutter_tools/lib/src/build_info.dart:865`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L865) | `build-dir` 配置，默认 `build` |
| 181 | `getWebBuildDirectory` | [`packages/flutter_tools/lib/src/build_info.dart:903`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L903) | `build/web` |
| 182 | `getAssetBuildDirectory` | [`packages/flutter_tools/lib/src/build_info.dart:882`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L882) | `build/flutter_assets` |
| 183 | `toBuildSystemEnvironment` | [`packages/flutter_tools/lib/src/build_info.dart:304`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L304) | BuildInfo → defines |
| 184 | `kDartDefines` | [`packages/flutter_tools/lib/src/build_info.dart:957`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L957) | define key |
| 185 | `kBuildNumber` | [`packages/flutter_tools/lib/src/build_info.dart:1107`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L1107) | define key |
| 186 | `encodeDartDefines` | [`packages/flutter_tools/lib/src/build_info.dart:1141`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L1141) | base64 编码 |
| 187 | `-Pdart-defines` | [`packages/flutter_tools/lib/src/build_info.dart:450`](../../../flutter/packages/flutter_tools/lib/src/build_info.dart#L450) | 给 Gradle 的冗余通道 |
| 188 | `BundleBuilder` | [`packages/flutter_tools/lib/src/bundle_builder.dart:34`](../../../flutter/packages/flutter_tools/lib/src/bundle_builder.dart#L34) | `build bundle` 的旧入口 |
| 189 | debug/release target 选择 | [`packages/flutter_tools/lib/src/bundle_builder.dart:112`](../../../flutter/packages/flutter_tools/lib/src/bundle_builder.dart#L112) | `copyFlutterBundle` vs `releaseCopyFlutterBundle` |
| 190 | `flutterTester` 消费点 | [`packages/flutter_tools/lib/src/tester/flutter_tester.dart:166`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L166) | `flutter_tester` 被谁执行 |
| 191 | `frontend_server` GN 依赖 | [`engine/src/flutter/BUILD.gn:115`](../../../flutter/engine/src/flutter/BUILD.gn#L115) | 引擎构建 frontend_server |
| 192 | `gen_snapshot` GN 依赖 | [`engine/src/flutter/BUILD.gn:120`](../../../flutter/engine/src/flutter/BUILD.gn#L120) | `$dart_src/runtime/bin:gen_snapshot` |
| 193 | `copy("frontend_server")` | [`engine/src/flutter/flutter_frontend_server/BUILD.gn:8`](../../../flutter/engine/src/flutter/flutter_frontend_server/BUILD.gn#L8) | 拷贝 AOT 快照 |
| 194 | `frontend_server_aot.dart.snapshot` | [`engine/src/flutter/flutter_frontend_server/BUILD.gn:10`](../../../flutter/engine/src/flutter/flutter_frontend_server/BUILD.gn#L10) | 预编译 SDK 提供 |
| 195 | `gen_snapshot($host_toolchain)` | [`engine/src/flutter/lib/snapshot/BUILD.gn:46`](../../../flutter/engine/src/flutter/lib/snapshot/BUILD.gn#L46) | gen_snapshot 为 host 工具 |
| 196 | `dart_src` 定义 | [`engine/src/flutter/build/dart/dart.gni:6`](../../../flutter/engine/src/flutter/build/dart/dart.gni#L6) | `//flutter/third_party/dart`（本树缺失） |
| 197 | `tester_main.cc` | [`engine/src/flutter/shell/testing/BUILD.gn:51`](../../../flutter/engine/src/flutter/shell/testing/BUILD.gn#L51) | flutter_tester 的 C++ 入口 |
| 198 | `tester("flutter_tester")` | [`engine/src/flutter/shell/testing/BUILD.gn:94`](../../../flutter/engine/src/flutter/shell/testing/BUILD.gn#L94) | flutter_tester 构建目标 |
| 199 | `BuildRunConfiguration` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:326`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L326) | 产物加载点 |
| 200 | `IsRunningPrecompiledCode` 分支 | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:331`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L331) | AOT vs JIT 分叉 |
| 201 | `CreateForAppSnapshot` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:332`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L332) | AOT 走 app.so |
| 202 | `CreateForKernel(kernel_blob)` | [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:342`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L342) | JIT 走 kernel_blob.bin |
| 203 | `CreateForAppSnapshot` 定义 | [`engine/src/flutter/runtime/isolate_configuration.cc:269`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L269) | 返回 AppSnapshotIsolateConfiguration |
| 204 | `AppSnapshotIsolateConfiguration` | [`engine/src/flutter/runtime/isolate_configuration.cc:26`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L26) | 调 PrepareForRunningFromPrecompiledCode |
| 205 | `DartVM::IsRunningPrecompiledCode` | [`engine/src/flutter/runtime/dart_vm.cc:167`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L167) | 一个 C 函数决定产物流向 |
| 206 | `kernel_blob.bin` 常量 | [`engine/src/flutter/shell/platform/embedder/embedder.cc:2229`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L2229) | JIT 产物的标准名 |
| 207 | `libapp.so` 默认名 | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterApplicationInfo.java:9`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterApplicationInfo.java#L9) | APK 内 AOT 产物名 |
| 208 | `AOT_SHARED_LIBRARY_NAME` flag | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/flags/FlutterEngineFlags.java:99`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/flags/FlutterEngineFlags.java#L99) | 覆盖 libapp.so 路径 |
| 209 | Gradle `intermediateDir` | [`packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt:600`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L600) | flutter/Gradle 边界定义 |
| 210 | `INTERMEDIATES_DIR}/flutter/$variantName` | [`packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt:603`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPlugin.kt#L603) | 边界目录 intermediates/flutter/<variant>/ |
| 211 | `INTERMEDIATES_DIR` | [`packages/flutter_tools/gradle/src/main/kotlin/FlutterPluginConstants.kt:22`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/FlutterPluginConstants.kt#L22) | `"intermediates"` |
| 212 | `generateRuleNames` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:67`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L67) | ABI 走 target 名而非 platform |
| 213 | `args("assemble")` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:106`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L106) | 反向调用 |
| 214 | `--depfile` 给 Gradle | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:108`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L108) | 任务级增量 |
| 215 | `-dTargetPlatform=android` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:114`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L114) | define 由 Gradle 注入 |
| 216 | `getDependenciesFiles` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:34`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L34) | Gradle 读 depfile |
| 217 | `FLUTTER_ASSETS_DIRECTORY_NAME` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterAssetsTask.kt:66`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterAssetsTask.kt#L66) | 收编 flutter_assets（类在 :37） |
| 218 | `intermediateDir.dir(abi` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterJniLibsTask.kt:57`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/CopyFlutterJniLibsTask.kt#L57) | 收编 ABI app.so（类在 :32） |
| 219 | Xcode 调 assemble | [`packages/flutter_tools/bin/xcode_backend.dart:726`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L726) | Run Script 里的反向调用 |
| 220 | `_unpack_` | [`packages/flutter_tools/bin/xcode_backend.dart:603`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L603) | `${buildMode}_unpack_${platform.name}` |
| 221 | `_bundle_flutter_assets` | [`packages/flutter_tools/bin/xcode_backend.dart:636`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L636) | `${buildMode}_${platform.name}_bundle_flutter_assets` |
| 222 | Xcode `BUILT_PRODUCTS_DIR` | [`packages/flutter_tools/bin/xcode_backend.dart:729`](../../../flutter/packages/flutter_tools/bin/xcode_backend.dart#L729) | iOS 的 `{OUTPUT_DIR}` |
| 223 | `dartSdkVersionBounds` | `packages/flutter_tools/templates/app/pubspec.yaml.tmpl:8` | sdk 约束占位 |
| 224 | `version` | `packages/flutter_tools/templates/app/pubspec.yaml.tmpl:41` | 默认版本号 `version: 1.0.0+1` |
| 225 | `analysis_options.yaml` lint | `packages/flutter_tools/templates/app/analysis_options.yaml.tmpl:12` | `include: package:flutter_lints/flutter.yaml` |
| 226 | `void main()` | `packages/flutter_tools/templates/app/lib/main.dart.tmpl:4` | app 模板入口 |
| 227 | `isPrecompiled` | [`packages/flutter_tools/packages/flutter_tools_core/lib/src/build.dart:68`](../../../flutter/packages/flutter_tools/packages/flutter_tools_core/lib/src/build.dart#L68) | `bool get isPrecompiled => !isJit` |
| 228 | `requiresPubspecYaml` | [`packages/flutter_tools/lib/src/commands/assemble.dart:119`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L119) | assemble 需要工程 |
| 229 | `contains('android')` | [`packages/flutter_tools/lib/src/template.dart:256`](../../../flutter/packages/flutter_tools/lib/src/template.dart#L256) | renderPath 内的平台门控（renderPath 在 :241） |
| 230 | `.metadata` 合并逻辑 | [`packages/flutter_tools/lib/src/commands/create_base.dart:583`](../../../flutter/packages/flutter_tools/lib/src/commands/create_base.dart#L583) | 复用旧 migrateConfig（issue #191567） |

> 校验：`python3 verify_anchors.py 02-build-pipeline.md --verbose`，失败 0 条（见第 7 节后的自检记录）。

## 5. Dart ↔ C++ 边界 —— 本篇的 C++ 侧是「编译产物形态」

本篇的 C++ 侧不是一个 Dart FFI 调用，而是**三个被构建出来的可执行物**，它们决定了「Dart 代码如何变成引擎可执行的产物」。必须先纠正一个常见的前提混乱：

### 5.1 三个产物是什么语言写的、由谁执行

| 产物 | 名字 | 语言 | 被谁执行 | artifacts.dart 注册 |
| --- | --- | --- | --- | --- |
| `frontend_server` | `frontend_server_aot.dart.snapshot` | **Dart 写，AOT 编译成快照** | `dartaotruntime`（Dart VM 的 AOT 运行时，C++ 可执行） | `:67` |
| `gen_snapshot` | `gen_snapshot` / `gen_snapshot_product` | **C++（Dart SDK 的 runtime/bin）** | 被 flutter_tools 直接 `Process.start` | `:31` |
| `flutter_tester` | `flutter_tester` | **C++（引擎 shell/testing）** | 被 `flutter test` 直接执行 | `:37` |

三个都要与一个「运行器」配对：

- `frontend_server` **不进 VM？—— 要查证的正是这一点**。结论：**它既是 Dart 写的，又跑在 Dart VM（AOT 模式）里**。证据链：[`artifacts.dart:64`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L64) 注册 `engineDartAotRuntime('dartaotruntime', isExecutable: true)`，`:67` 注册 `frontendServerSnapshotForEngineDartSdk('frontend_server_aot.dart.snapshot')`；[`compile.dart:466-468`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L466-L468) 把两者拼成同一条命令 `[dartaotruntime, frontend_server_aot.dart.snapshot]`。所以「frontend_server 是 Dart 但不进 VM」这个说法**只在「不跑 JIT」的意义上成立**：它跑的是 dartaotruntime，即 Dart VM 的 AOT 加载器，仍然是一个 VM 进程。「不进 VM」若理解为「不是 C++ 可执行」，则正确。
- `gen_snapshot` 是**货真价实的 C++ 可执行**：[`engine/src/flutter/BUILD.gn:120`](../../../flutter/engine/src/flutter/BUILD.gn#L120) 的 `"$dart_src/runtime/bin:gen_snapshot"` 与 [`lib/snapshot/BUILD.gn:46`](../../../flutter/engine/src/flutter/lib/snapshot/BUILD.gn#L46) 的 `"$dart_src/runtime/bin:gen_snapshot($host_toolchain)"` 都指向 Dart SDK 的 `runtime/bin`；[`dart.gni:6`](../../../flutter/engine/src/flutter/build/dart/dart.gni#L6) 的 `dart_src = "//flutter/third_party/dart"` 说明源码来自 Dart SDK 而非本树（本树 `third_party/dart` 不存在，见 unverifiable）。
- `flutter_tester` 是**C++ 可执行**：[`shell/testing/BUILD.gn:94`](../../../flutter/engine/src/flutter/shell/testing/BUILD.gn#L94) 的 `tester("flutter_tester")`，C++ 入口是 `tester_main.cc`（`:51`），由 [`packages/flutter_tools/lib/src/tester/flutter_tester.dart:166`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L166) 执行。

### 5.2 「Dart 代码 → C++ 引擎可执行产物」这一跳发生在哪

这一跳**不在** Dart 代码里，也**不在**引擎里，而是**在 flutter_tools 调 `gen_snapshot` 的那个瞬间**。完整链条上有三个明确的交接点：

**跳 1：Dart 源码 → kernel（仍与引擎无关）**

- 交界：`KernelSnapshot.build`（[`common.dart:185`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L185)）把参数交给 `KernelCompiler.compile`（[`compile.dart:285`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L285)），后者 `Process.start([dartaotruntime, frontend_server_aot.dart.snapshot, --aot, --tfa, --output-dill=<BUILD_DIR>/app.dill, ...])`（[`compile.dart:361-410`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L361-L410)）。
- 产物：`app.dill`，是**在 Dart VM 里被消费的字节码**（JIT）或**喂给 gen_snapshot 的中间表示**（AOT）。此时还没到 C++ 可执行。

**跳 2：kernel → 机器码（这一跳才是真正的 Dart→C++ 产物）**

- 交界：`AotElfBase.build`（[`common.dart:367`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L367)）→ `AOTSnapshotter.build`（[`base/build.dart:115`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L115)）→ 拼 `genSnapshotArgs`（`:137` 起步，`:198` 的 `--snapshot_kind=app-aot-elf --elf=<outputPath>/app.so`，或 `:189` 的 macho-dylib；`:168` 的 `const frameworkName = 'App.framework';` 决定改道）→ `Process.start(gen_snapshot, args)`。
- 产物：`app.so`（ELF，Android/桌面）或 `App.framework/App`（Mach-O dylib，iOS/macOS）。
- **这就是「Dart 代码变成 C++ 引擎可执行产物」的那一跳**：`app.dill` 是 Dart 的 IR，`app.so` 是**引擎进程可以直接 mmap 的机器码 + 数据**。`Dart_AotRuntime` 不需要再解释这段代码，它只是把 ELF 段加载进地址空间。

**跳 3：产物 → 引擎接管（C++ 侧）**

- 交界：宿主把 `libapp.so`/`kernel_blob.bin` + `flutter_assets/` 打进包，引擎启动时在 `AndroidShellHolder::BuildRunConfiguration`（[`android_shell_holder.cc:326`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L326)）里二选一：
  - `if (DartVM::IsRunningPrecompiledCode())`（`:331`，实现在 [`dart_vm.cc:167`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L167)：`return Dart_IsPrecompiledRuntime();`）→ `IsolateConfiguration::CreateForAppSnapshot()`（`:332`），即走 `app.so`；
  - `else` → 从 assets 读 `kernel_blob.bin`（`:334-338`）→ `CreateForKernel(...)`（`:342`），即走 JIT。
- `CreateForAppSnapshot`（[`isolate_configuration.cc:269`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L269)）返回 `AppSnapshotIsolateConfiguration`（`:26`），其 `DoPrepareIsolate` 调 `isolate.PrepareForRunningFromPrecompiledCode()`（[`dart_isolate.cc:699`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L699)）。
- 产物名的最终形态：`APK 内 lib/<abi>/libapp.so`（[`FlutterApplicationInfo.java:9`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/loader/FlutterApplicationInfo.java#L9) 的 `DEFAULT_AOT_SHARED_LIBRARY_NAME`），可被 `--aot-shared-library-name` flag 覆盖（[`FlutterEngineFlags.java:99`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/flags/FlutterEngineFlags.java#L99)）。

### 5.3 Dart 侧与 C++ 侧锚点成对

| 语义 | Dart 侧（flutter_tools） | C++ 侧（引擎） |
| --- | --- | --- |
| 决定走 AOT 还是 JIT | `aot: buildMode.isPrecompiled` [`@ packages/flutter_tools/lib/src/build_system/targets/common.dart:285`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L285) | `DartVM::IsRunningPrecompiledCode()` [`@ engine/src/flutter/runtime/dart_vm.cc:167`](../../../flutter/engine/src/flutter/runtime/dart_vm.cc#L167) |
| 产出 AOT 库 | `app.so` 路径 [`@ packages/flutter_tools/lib/src/base/build.dart:163`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L163) | `CreateForAppSnapshot()` [`@ engine/src/flutter/runtime/isolate_configuration.cc:269`](../../../flutter/engine/src/flutter/runtime/isolate_configuration.cc#L269) |
| 产出 JIT kernel | `kernel_blob.bin` 拷贝 [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:59`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L59) | `kernel_blob.bin` 常量 [`@ engine/src/flutter/shell/platform/embedder/embedder.cc:2229`](../../../flutter/engine/src/flutter/shell/platform/embedder/embedder.cc#L2229) |
| 加载分支 | Gradle 收编 `{OUTPUT_DIR}/<abi>/app.so` [`@ packages/flutter_tools/lib/src/build_system/targets/android.dart:362`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L362) | `BuildRunConfiguration` 分叉 [`@ engine/src/flutter/shell/platform/android/android_shell_holder.cc:331`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L331) |
| frontend_server 可执行化 | `dartaotruntime` + 快照 [`@ packages/flutter_tools/lib/src/compile.dart:466`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L466) | 快照由引擎构建：`copy("frontend_server")` [`@ engine/src/flutter/flutter_frontend_server/BUILD.gn:8`](../../../flutter/engine/src/flutter/flutter_frontend_server/BUILD.gn#L8) |
| gen_snapshot 可执行化 | `Artifact.genSnapshot` [`@ packages/flutter_tools/lib/src/artifacts.dart:31`](../../../flutter/packages/flutter_tools/lib/src/artifacts.dart#L31) | GN 依赖 [`@ engine/src/flutter/BUILD.gn:120`](../../../flutter/engine/src/flutter/BUILD.gn#L120) |
| flutter_tester 可执行化 | 执行点 [`@ packages/flutter_tools/lib/src/tester/flutter_tester.dart:166`](../../../flutter/packages/flutter_tools/lib/src/tester/flutter_tester.dart#L166) | 构建目标 [`@ engine/src/flutter/shell/testing/BUILD.gn:94`](../../../flutter/engine/src/flutter/shell/testing/BUILD.gn#L94) |

**一句话总结这一节**：Dart 代码变成 C++ 引擎能执行的产物，不在任何一个 Dart FFI 调用里，而在 `AOTSnapshotter.build` 调起 `gen_snapshot` 的那一刻——`gen_snapshot` 是 C++ 程序，它吃 `app.dill`、吐 `app.so`；此后引擎的 C++ 侧只做一件事：判断自己是不是 precompiled runtime，是就 mmap `libapp.so`，不是就读 `kernel_blob.bin` 交给 JIT。

## 6. 与其他流程的衔接

本篇只使用契约冻结的三个 anchor_id。

### 6.1 `H-CMD-TO-BUILD`（← FLOW-01，direction: in）

- **from（FLOW-01 侧产出）**：`FlutterCommand.verifyThenRunCommand` 完成 cache 更新与参数校验后进入 `runCommand` 模板方法；`_cache.updateAll(await requiredArtifacts)` 在 [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1217`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1217)（默认 `requiredArtifacts` 为空集，[`runner/flutter_command.dart:1231`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1231)）。FLOW-01 的一条命令最终以「选定目标 + 校验通过」的形态交给构建层。
- **to（本篇接入点）**：[`AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401)（实测行号 401 命中 `Future<FlutterCommandResult> runCommand() async {`）。
- **实测核对**：契约行号无误。补充一点给 FLOW-01：`AssembleCommand` 的 `requiredArtifacts`（[`assemble.dart:222-234`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L222-L234)）会按 `_environment.defines[kTargetPlatform]` 反查 `artifactFromTargetPlatform(...)`，也就是说 **assemble 的 cache 需求是由 `-dTargetPlatform` 决定的，而不是由命令行子命令决定**。这与 FLOW-01 里「命令决定 artifact」的一般规律不同，FLOW-01 若要写「requiredArtifacts 由命令类覆盖」需要把 assemble 排除在外。

### 6.2 `H-BUILD-TO-HOTRELOAD`（→ FLOW-03，direction: out）

- **from（本篇交出什么）**：首次构建产出两份东西：(1) `{BUILD_DIR}/app.dill`（[`packages/flutter_tools/lib/src/build_system/targets/common.dart:172`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L172) 的 `dillName`，写入点 `:274` 的 `dillPath`）；(2) `{OUTPUT_DIR}/flutter_assets/` 整套资源（[`packages/flutter_tools/lib/src/build_system/targets/android.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L53)，含 `AssetManifest.bin`/`FontManifest.json`/字体/`kernel_blob.bin`）。这两份产物被 DevFS 部署到设备后，进程存活，进入重载阶段。
- **to（FLOW-03 接入点）**：[`HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)（实测行号 958 命中 `Future<OperationResult> _reloadSources({`）。
- **实测核对**：契约行号无误。给 FLOW-03 的三条边界信息：
  1. 本篇的增量判据是 `FileStoreStrategy.hash`（[`build_system.dart:748`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L748) 构造不传 strategy，默认 hash，见 [`file_store.dart:92`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L92)）；而 `buildIncremental` 用 `FileStoreStrategy.timestamp`（[`build_system.dart:838`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L838)）。**FLOW-03 的 DevFS 增量与 build_system 的增量是两套完全独立的机制**，不要混为一谈。
  2. 热重载复用 `app.dill` 时走 `--incremental --initialize-from-dill`（[`compile.dart:388-392`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L388-L392)），这与本篇 `KernelSnapshot` 的 AOT 路径（`initializeFromDill: null`，[`common.dart:290`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L290)）互斥。
  3. `app.dill.incremental.dill` 这类中间文件**不在 build_system 的 Target 声明里**，是 `ResidentCompiler` 自己管的（归 FLOW-03），本篇的 Target 图看不到它。

### 6.3 `H-TOOL-TO-ENGINE`（→ FLOW-04，direction: out）

- **from（本篇交出什么）**：构建产物的最终形态与落点——`lib/<abi>/libapp.so`（AOT）或 `flutter_assets/kernel_blob.bin`（JIT），加上 `flutter_assets/` 整体，被 Gradle/Xcode 打进安装包；宿主 `FlutterActivity` 构造 `FlutterEngine` 时，引擎按 `DartVM::IsRunningPrecompiledCode()` 二选一加载。本篇交出的精确契约是：**`{OUTPUT_DIR}/<abi>/app.so`（[`packages/flutter_tools/lib/src/build_system/targets/android.dart:362`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L362)）与 `{OUTPUT_DIR}/flutter_assets/`（[`packages/flutter_tools/lib/src/build_system/targets/android.dart:53`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L53)）这两个目录，是 flutter_tools 对引擎的全部承诺**。
- **to（FLOW-04 接入点）**：[`FlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205)（实测行号 205 命中 `public FlutterEngine(` 构造）。
- **实测核对**：契约行号无误（[`FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205) 是接受 `dartVmArgs` 的重载构造，`FlutterEngine` 类本身在 `:90`）。给 FLOW-04 的接口补充：引擎侧决定「吃 app.so 还是 kernel_blob.bin」的那一行是 [`engine/src/flutter/shell/platform/android/android_shell_holder.cc:331`](../../../flutter/engine/src/flutter/shell/platform/android/android_shell_holder.cc#L331)（`if (flutter::DartVM::IsRunningPrecompiledCode())`），FLOW-04 若讲「RunConfiguration 怎么来」应从这一行接，而不是从 FlutterEngine 构造直接跳到 `Engine::Run`。

## 7. open_questions

前面 front-matter 的 `open_questions` 已列出全部 12 条，本节按「契约偏差 / 机制存疑 / 需运行期验证」三类重述，并补充自检记录。

### 7.1 与冻结契约/提示词不符（需总控裁定，本篇不改契约）

1. **「Target 图 → ninja」不成立**。提示词要求回答「Target 依赖图怎么被解析成 ninja？谁是拓扑排序执行者？」，但实测 `build_system/` 全目录无 ninja 代码，`git log --all -S'NinjaBuildSystem'` 在 99225 个 commit 上零命中。真实调度是 [`build_system.dart:1000`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1000) 的 `invokeTarget` 并发递归 + `AsyncMemoizer`。建议把提示词改为「进程内 Node 树调度」。
2. **`templates/app_shared` 不存在**。已被 `0ffc4ce00ea`（2024-12-23）合并回 `templates/app`，提交信息原文「Merges `app_shared` back into `app` (no longer required now that `skeleton` is removed)」。
3. **`lib/src/ios/xcode.dart` 不存在**。真正的 `buildXcodeProject` 在 [`lib/src/ios/mac.dart:121`](../../../flutter/packages/flutter_tools/lib/src/ios/mac.dart#L121)；`lib/src/macos/xcode.dart` 是 macOS 侧另一份实现。
4. **`android/gradle.dart` 里是有 `buildGradleApp` 的**（`:497`，另有 `:245`/`:266` 两个调用点）。提示词「实测该文件里没有 buildGradleApp」不成立。

### 7.2 机制存疑（代码里有实现，但意图/边界不清）

5. `FileStore` 的 hash / timestamp 双策略在 `build` 与 `buildIncremental` 两条路径上不一致（[`build_system.dart:748`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L748) vs `:838`），是否有意为之。
6. depfile 缺失时静默降级为重跑（[`build_system.dart:1042`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1042) 的 `!node.missingDepfile &&`），漏写 depfile 的 Target 不会有任何告警。
7. wildcard 资源的 `DOES_NOT_EXIST_RERUN_FOR_WILDCARD$suffix`（[`asset.dart:678`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L678)）每次构建文件名都变，等价于永久全量重建，无开关。
8. `Environment.buildDir` 的 md5 前缀（[`build_system.dart:389`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L389)）使任何 define 变动都换目录，旧目录靠 `outputs.json`+`trackSharedBuildDirectory` 回收，并发构建时是否有保护不明。
9. `CompositeTarget` 的 `name` 固定 `_composite`、`buildKey` 默认 null（[`build_system.dart:167`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L167)），换了目标组合但 buildKey 不变时 stamp 是否误判。
10. `kernel_snapshot` 的 inputs 含自己的源文件（[`common.dart:143-145`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L143-L145)），工具改一行就全量重编 kernel，是刻意还是权宜。
11. frontend_server 两种启动方式（源码 vs AOT 快照，[`compile.dart:437-468`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L437-L468)）之间没有版本一致性校验。
12. debug/profile/release 的差异点分散在 [`compile.dart:222-250`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L222-L250)、[`common.dart:285-292`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L285-L292)、[`bundle_builder.dart:112`](../../../flutter/packages/flutter_tools/lib/src/bundle_builder.dart#L112)、[`android.dart:114/147/161`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L114) 四处，没有单一真源。

### 7.3 需运行期验证（本树不可测）

13. 真实 `build/` 目录结构、APK/AAB/IPA 的实际内容与体积。
14. Gradle/Xcode 的实际增量命中率、`intermediates/flutter/<variant>/` 的真实文件清单。
15. `-Ptarget-platform` 与 `-dAndroidArchs` 在真实构建里是否始终一致（代码里无交叉校验）。
16. `flutter create` 在真实环境下的耗时与 `pub get` 的网络行为。

### 7.4 自检记录

- 校验命令：`cd /home/edwin/SourceCode/source_learn/flutter/docs && python3 verify_anchors.py 02-build-pipeline.md --verbose`
- 结果：**失败 0 条**（锚点总数与通过率见脚本输出；`--verbose` 无 `[FAIL]` 行）。
- 本文件是 `flow-build` 唯一写入的文件；`plan/` 下四个文件与 `docs/` 下他人 6 份文档均未改动（`git status` 在源仓库无输出，源仓库保持只读）。
- 所有行号均由 `grep -n` / `grep -nF` 在本树 `b83ab5fcd42` 上实测；`engine/` 前缀按契约 §四.4 统一写作 `engine/src/flutter/`。

---

### 附：本篇回答的三个必答问题（速查）

**Q1：`Target` 依赖图怎么被解析成 ninja？谁是拓扑排序执行者？**

没有 ninja，也没有拓扑排序。`Target._toNode`（[`build_system.dart:179`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L179)）把 `dependencies` 递归展开成 `Node` 树，`checkCycles`（`:1149`）用 DFS 查环；执行是 `_BuildInstance.invokeTarget`（`:1000`）的 `Future.wait(dependencies.map(invokeTarget))` + 按 `target.name` 记忆化（`:1005`），本质是「后序 DFS 的并发版本」。ninja 只出现在桌面宿主侧：[`linux/build_linux.dart:213`](../../../flutter/packages/flutter_tools/lib/src/linux/build_linux.dart#L213) 由 CMake 生成 `build.ninja`、`:255` 执行 `ninja -C … install`，与 Dart 侧 Target 图无调用关系。

**Q2：增量构建靠什么判据（时间戳 / depfile / 内容哈希）？哪一步最容易失效？**

三重判据叠加：(a) `FileStore` 的 **md5 内容哈希**（默认，[`file_store.dart:69`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L69)）或 **mtime 时间戳**（热重载路径，[`file_store.dart:73`](../../../flutter/packages/flutter_tools/lib/src/build_system/file_store.dart#L73)、[`build_system.dart:838`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L838)）；(b) **depfile**（`kernel_snapshot_program.d` / `flutter_assets.d` / `flutter_$name.d`），由各 Target `writeToFile`，下次经 `SourceVisitor.visitDepfile`（[`source.dart:65`](../../../flutter/packages/flutter_tools/lib/src/build_system/source.dart#L65)）读入；(c) **stamp 文件** `{target}.stamp`（[`build_system.dart:201/259`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L201)）记录 inputs/outputs/buildKey，`computeChanges`（`:1297`）以它为基准比对。

**最容易失效的是 depfile 这一环**，因为它有两个静默降级：(1) depfile 缺失时 `canSkip` 被短路成 false（[`build_system.dart:1042`](../../../flutter/packages/flutter_tools/lib/src/build_system/build_system.dart#L1042)），Target **重跑一次**而不报错——等于增量无声退化成全量；(2) wildcard 资源路径下故意塞一个名字每次都变的假文件（[`asset.dart:678`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L678)），让所有含 `assets/**` 的工程永久全量重建。其次容易失效的是 **stamp 的 buildKey 机制**：`Target.buildKey` 默认 null（`:167`），只有显式覆盖的 Target 才享受「配置变更即失效」，其余全靠 inputs 哈希。

**Q3：同一份 Dart 代码，debug/profile/release 三套产物的差异点分别落在哪几行代码上？**

四处，缺一不可：

1. **编译器开关**：[`compile.dart:222`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L222) 的 `buildModeOptions` —— debug 加 `-Ddart.vm.profile=false -Ddart.vm.product=false --enable-asserts`（`:223-231`，asserts 在 `:230`）；profile 加 `-Ddart.vm.profile=true -Ddart.vm.product=false` + 两条 `--delete-tostring-package-uri`（`:232-242`）；release 加 `-Ddart.vm.profile=false -Ddart.vm.product=true` + 同样两条（`:243-249`）。
2. **KernelSnapshot 的四个布尔**：[`common.dart:285`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L285) 的 `aot: buildMode.isPrecompiled`（profile/release 为 true）、`:287` 的 `trackWidgetCreation && buildMode != BuildMode.release`（release 强制关）、`:290` 的 `initializeFromDill`（JIT 才有 `--incremental`）、`:292` 的 `linkPlatformKernelIn`（AOT 必链）。
3. **产物形态**：[`base/build.dart:163`](../../../flutter/packages/flutter_tools/lib/src/base/build.dart#L163)（`app.so`，ELF）vs `:168`（`App.framework/App`，Mach-O），由 `:198`/`:189` 的 `--snapshot_kind` 决定；debug 根本不走这条，而是把 `app.dill` 拷成 `kernel_blob.bin`（[`android.dart:59`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L59)）。
4. **Target 选择**：[`bundle_builder.dart:112`](../../../flutter/packages/flutter_tools/lib/src/bundle_builder.dart#L112)（`build bundle` 走 `copyFlutterBundle` vs `releaseCopyFlutterBundle`）、[`android.dart:114`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/android.dart#L114)（`DebugAndroidApplication`）/ `:147`（`ProfileAndroidApplication`）/ `:161`（`ReleaseAndroidApplication`）、[`common.dart:416`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/common.dart#L416)（`AotElfProfile`）/ `:443`（`AotElfRelease`）、[`ios.dart:154`](../../../flutter/packages/flutter_tools/lib/src/build_system/targets/ios.dart#L154)（`AotAssemblyRelease`）/ `:183`（`AotAssemblyProfile`）。

三者的**产物清单差异**：debug = `app.dill` + `kernel_blob.bin` + `vm_snapshot_data` + `isolate_snapshot_data` + `vmservice_snapshot.dill` + `flutter_assets`；profile = `app.so`（带 VM service，`vmserviceFramework` 可见）+ `flutter_assets`（无 kernel_blob）；release = `app.so`（无 VM service，`-Ddart.vm.product=true`）+ `flutter_assets`，且 `trackWidgetCreation` 关闭、`--delete-tostring-package-uri` 剔除 `dart:ui`/`package:flutter` 的 toString。
