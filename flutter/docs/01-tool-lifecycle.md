---
doc_id: FLOW-01
title: 工具链命令生命周期：flutter run 从 bash 到 device
owner: flow-tool
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "bin/flutter 与 bin/internal/shared.sh 的 shell 引导：FLUTTER_ROOT 定位、升级锁、Dart SDK 获取、flutter_tools.snapshot 失效判定"
  - "bin/internal/update_engine_version.sh 与 content_aware_hash.sh 的 engine 版本解析"
  - "packages/flutter_tools/bin/flutter_tools.dart → lib/runner.dart:run 的 bootstrap、runZonedGuarded、退出码映射"
  - "lib/executable.dart:main 的日志初始化、命令名预识别、ToolDependencies.bootstrap"
  - "FlutterCommandRunner.run / runCommand / parse / findCommandName 与 package:args 的解析和分发"
  - "FlutterCommand.run → verifyThenRunCommand → validateCommand → runCommand 模板方法"
  - "run/build/test/create/assemble 五条命令的 runCommand 落点与全局参数消费位置"
  - "ToolExit / ProcessExit / UsageException / exitWithHooks 的退出码语义与 -v 日志落点"
scope_out:
  - "BuildSystem 的 Target/Environment 调度、KernelSnapshot、asset bundling（见 FLOW-02）"
  - "ResidentRunner 建立 VM service 连接与 DevFS 增量同步（见 FLOW-03）"
  - "设备侧引擎初始化、Shell::Create、dart:ui 启动（见 FLOW-04）"
  - "Analyzer/Daemon/DevTools 协议细节与 Gradle/Xcode 自身构建逻辑"
entry_anchor: "main @ packages/flutter_tools/lib/executable.dart:67"
exit_anchor: "FlutterCommandRunner.run @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-CMD-TO-BUILD"
    from: "RunCommand.createRunner 之后的构建需求，最终以 --depfile/--output 参数回调 assemble"
    to: "AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-CMD-TO-HOTRELOAD"
    from: "RunCommand.runCommand 在 hotMode 为真时构造 hot runner 会话"
    to: "HotRunner @ packages/flutter_tools/lib/src/run_hot.dart:66"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-TOOL-TO-ENGINE"
    from: "AndroidDevice.startApp 把 applicationPackage/FlutterAssets 交给设备侧 Activity 启动"
    to: "FlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205"
unverifiable:
  - "无法实测「第一次运行很慢」的真实耗时：本树没有 bin/cache、没有 bin/cache/dart-sdk，无法执行 bin/flutter，也禁止编译验证"
  - "package:args 2.7.0（packages/flutter_tools/pubspec.yaml 声明的版本）源码不在本树，本树无 packages/flutter_tools/.dart_tool、无 pub cache，CommandRunner.run 内部如何从 parse 结果取出 command 并调用 command.run() 未逐行核对"
  - "app-jit 快照相对 JIT-from-source 的实际启动收益无法实测（无 dart-sdk、无快照产物）"
  - "Dart SDK 压缩包体积与下载耗时未实测（只有 bin/internal/update_dart_sdk.sh:124 的下载日志语句可证）"
  - "engine/src/flutter/skia 只有 BUILD.gn 与 modules/，无 Skia 源码；本篇不涉及 Skia，但任何「引擎如何栅格化」的结论都无法在本树验证"
open_questions:
  - "bin/flutter 与 bin/internal/shared.sh 都 set -e，但 shared.sh:144 的二次校验分支用 exit $? 提前退出；在不同 bash 版本下 $? 的取值是否始终为 0（用于让 flutter-dev 复用锁），未实测"
  - "bin/internal/content_aware_hash.sh:26 的 TRACKEDFILES 含 bin/internal/release-candidate-branch.version，该文件在本树不存在；git ls-tree 对不存在路径只是不输出条目，因此第三项对哈希无贡献。是否为发布分支专属文件，需跨分支核对"
  - "bin/internal/bootstrap.sh 在 shared.sh:200 被 source，但本树不存在该文件；这是可选的本地 hook 还是已废弃机制，未在 git 历史中确认"
  - "packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:712 对 --machine 的拒绝只检查全局解析结果，`flutter --machine run` 会 ToolExit(2) 而 `flutter run --machine` 正常；这种「同名 flag 两个作用域」是否会在未来统一，只能看 issue #145158 的后续改动"
  - "FlutterCommandResult 不带 exit code（只有 ExitStatus 四态），所以「命令返回值决定退出码」这一说法在本版本不成立；是否存在依赖 FlutterCommandResult.exitStatus 影响退出码的隐藏路径，未穷尽搜索"
---

## 1. 一句话总览

`flutter run` 的旅程是：`bin/flutter`（bash，64 行）先用 `follow_links` 定位自身真实路径算出 `FLUTTER_ROOT`，`source` 进 `bin/internal/shared.sh` 后由 `shared::execute` 调 `upgrade_flutter`（子 shell）做「快照是否失效」判定——失效就下载 Dart SDK、`pub upgrade`、用 app-jit 重新编译 `bin/cache/flutter_tools.snapshot` 并写 `flutter_tools.stamp`；随后 `exec "$DART" ... "$SNAPSHOT_PATH" "$@"` 把 bash 进程**原地替换**成 Dart VM 进程（PID 不变），快照里的 `main`（[`flutter_tools.dart:8`](../../../flutter/packages/flutter_tools/bin/flutter_tools.dart#L8)）转调 `executable.main`（[`executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67)），后者建 logger、`ToolDependencies.bootstrap`，再进 `runner.run`（[`runner.dart:48`](../../../flutter/packages/flutter_tools/lib/runner.dart#L48)）——它包了 `runZonedGuarded` 和错误映射，里面 `FlutterCommandRunner.run`（[`flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397)）→ `runCommand`（:568）消费全局选项，然后交回 `package:args` 分发到具体 `FlutterCommand.run`（[`flutter_command.dart:844`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L844)）→ `verifyThenRunCommand`（:1145，拿缓存锁、`validateCommand`、pub get）→ `RunCommand.runCommand`（[`commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769)）→ `createRunner` 选出 `HotRunner`（[`run_hot.dart:66`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L66)）→ `runner.run`（[`run.dart:896`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L896)）→ 设备侧 `AndroidDevice.startApp`（[`android_device.dart:520`](../../../flutter/packages/flutter_tools/lib/src/android/android_device.dart#L520)）。

一共跨 **5 层**：shell 引导层 → Dart bootstrap 层（runner.dart）→ 日志/装配层（executable.dart）→ runner 解析分发层（flutter_command_runner.dart）→ 命令模板与执行层（flutter_command.dart + commands/）。注意这条路**完全不经过 dart:ui、不经过 C++**：工具本身是跑在 `bin/cache/dart-sdk/bin/dart` 上的纯 Dart 程序，C++ 只在被构建出来的 App 启动后才出现（见第 5 节）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant User as UserShell
    participant Sh as BinFlutter
    participant Up as UpgradeFlutter
    participant DartSDK as UpdateDartSdk
    participant VM as DartVM
    participant Main as ExecutableMain
    participant Boot as RunnerDotRun
    participant FCR as CommandRunnerRun
    participant FC as FlutterCommandRun
    participant RC as RunCommandRun
    participant HR as HotRunner

    User->>Sh: flutter run -d linux
    Sh->>Sh: follow_links 得到 PROG_NAME 与 BIN_DIR 与 FLUTTER_ROOT
    Sh->>Sh: source internal/shared.sh
    Sh->>Up: upgrade_flutter 并让 fd 7 指向 shared.sh
    Up->>Up: update_engine_version.sh 生成 bin/cache/engine.stamp
    Up->>Up: compilekey 等于 revision 拼接 FLUTTER_TOOL_ARGS
    alt 快照缺失 或 stamp 不匹配 或 pubspec.yaml 比 pubspec.lock 新
        Up->>Up: _wait_for_lock 按 flock 或 shlock 或 mkdir 降级
        Up->>DartSDK: bin/internal/update_dart_sdk.sh
        DartSDK-->>Up: bin/cache/dart-sdk 下载并解压
        Up->>Up: pub_upgrade_with_retry 最多 10 次
        Up->>Up: snapshot-kind=app-jit 编译出 flutter_tools.snapshot
        Up->>Up: 把 compilekey 写入 flutter_tools.stamp
    end
    Up-->>Sh: 子 shell 退出 释放锁
    Sh->>VM: exec dart 加 packages 参数 跑 flutter_tools.snapshot
    VM->>Main: 进入 main
    Main->>Main: findCommandName 与 createLogger 与 ToolDependencies.bootstrap
    Main->>Boot: 调用 runner.run 并传入 generateCommands
    Boot->>Boot: runZonedGuarded 加 FlutterCommandRunner 构造 加 addCommand 若干次
    Boot->>FCR: 等待 runner.run 返回
    FCR->>FCR: _initializeDynamicOptions 然后 super.run 走到 parse
    FCR->>FCR: runCommand 消费全局选项
    FCR->>FCR: cache.lock 与 suppressTelemetry 与 specifiedDeviceId 与版本检查
    FCR->>FC: super.runCommand 调用 command.run
    FC->>FC: verifyThenRunCommand 调 _updateCacheAndValidate 调 validateCommand
    FC->>RC: 调用 runCommand
    RC->>RC: findAllTargetDevices 与 outputMachineFormat 分支
    RC->>HR: createRunner 按 hotMode 构造 HotRunner
    RC->>HR: 调用 runner.run 传入 completer 与 route
    HR-->>RC: 返回 exit code
    RC-->>Boot: 返回 FlutterCommandResult 且 ExitStatus.success
    Boot->>Boot: exitWithHooks 传 0 最终 exit
```

## 3. 分阶段正文

**贯穿全篇的三个结构性问题（先给结论，逐条依据见 3.1–3.7）**

**(1) 从 bash 到 Dart `main` 一共经过几个进程？谁负责快照的版本校验？**

正常路径只有 **1 个进程**：`bin/flutter` 的 bash 进程被 [`bin/internal/shared.sh:273`](../../../flutter/bin/internal/shared.sh#L273) 的 `exec "$DART" ... "$SNAPSHOT_PATH" "$@"` **原地替换**成 Dart VM 进程，PID 不变（`exec` 不 fork）。但在这个 exec 之前，`upgrade_flutter` 是**子 shell**（:118 的函数体是 `(...)` 而非 `{...}`），所以「首次运行/快照失效」时会出现短暂的父子两层 shell；子 shell 内还会 fork 出 `git rev-parse`、`update_engine_version.sh`、`update_dart_sdk.sh`（其内又有 `curl`、`unzip`）、`pub upgrade`、`dart --snapshot` 等外部进程。一句话：**稳态是 1 个进程（VM），冷启动是「父 bash + 子 shell + 若干工具进程」，最后父 bash 被 exec 掉**。

快照版本校验**不由 Dart 负责**，全在 shell：`upgrade_flutter`（[`bin/internal/shared.sh:118`](../../../flutter/bin/internal/shared.sh#L118)）用 `compilekey = "$revision:$FLUTTER_TOOL_ARGS"`（:125）与 `bin/cache/flutter_tools.stamp`（:207 / :180）比对，连同「快照存在」「stamp 非空」「pubspec.lock 不旧于 pubspec.yaml」共五个条件（:133-136）。Dart 侧另有一个版本动作 `flutterVersion.checkFlutterVersionFreshness()`（[`packages/flutter_tools/lib/src/version.dart:362`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L362)），但那是**检查 Flutter 渠道是否落后、要不要提示升级**，与「快照是否需要重编译」无关，两者不可混为一谈。

**(2) `verifyThenRunCommand` 和 `runCommand` 的职责边界在哪？为什么要有两层？**

边界是「**副作用准备**」对「**业务执行**」。`verifyThenRunCommand`（[`packages/flutter_tools/lib/src/runner/flutter_command.dart:1145`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1145)）独占所有需要全局状态的动作：`_preRunValidator.validate()`（:1146）、拿 `bin/cache/lockfile` 的锁、`cache.updateAll({universal})` 加 `updateAll(requiredArtifacts)`、`validateCommand()`（pubspec/target/设备校验）、`pub get`、平台 tooling 重生成；随后 `finally` 放锁（:1182）、`afterCacheLockReleased` 做锁外 tooling、发 analytics，最后 `return runCommand()`（:1191）。`runCommand`（抽象声明 :1236）只负责「这条命令该干的事」，不得再假设自己持有 cache 锁。

两层的必要性有三个可落地理由：(a) **锁的生命周期必须精确**——`flutter run` 会在设备上驻留数分钟，期间绝不能占着全局 cache 锁，否则并发的 `flutter pub get` 全被卡死；`Cache.releaseLock` 的 doc（[`packages/flutter_tools/lib/src/cache.dart:441`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L441)）直接指认「见 `FlutterCommand.verifyThenRunCommand`」。(b) **顺序有硬依赖**——cache 必须在 pub 之前（:1207-1209 注释：先要在 flutter cache 里备好 `sky_engine` 给 pub 找）；pub 必须在锁内；tooling 重生成必须在锁外。(c) **analytics 需要两个时点的数据**——`usagePath` 在 `run()` 里取，`FlutterCommandResult` 要等 `runCommand` 返回才有，这段跨度只有模板方法能持有。

**(3) 全局参数与命令参数在哪一步合并？冲突怎么处理？**

**合并不在「解析时」而在「读取时」，机制是 `OptionScope`**（[`packages/flutter_tools/lib/src/runner/options/option_descriptor.dart:10`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L10)）：`local` 只读子命令的 `argResults`；`global` 只读 runner 的 `globalResults`；`any` 先看本地且「本地确实解析过该选项」，否则退到 `globalResults ?? results`（`_resolveTargetResults`，:114）。所有读取都经 `FlutterCommand.getValue`/`wasParsed`/`hasOption`（[`packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart:13`](../../../flutter/packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart#L13)），命令代码因此从不直接触碰两个作用域。`package:args` 本身**不做**任何合并——它只知道每个 `ArgParser` 上有哪些 option，同名 option 同时出现在全局 parser 和子命令 parser 上完全合法、各解各的。这正是 `flutter run --machine` 正常、而 `flutter --machine run` 被 [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:712`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L712) 拒掉的原因：前者落进命令级 parser，后者落进全局 parser 后命中「只允许配 `--version` 或 `analyze`」的检查。

**冲突处理分两种，都不是「args 包报错」**：

- **同一个 parser 上重复注册同一个名字** → `OptionDescriptor._isAlreadyRegistered`（:126）发现 `parser.options` 已有该名且 registry 里的 descriptor 不是同一对象，就 `_throwConflictError`（:142）抛 `ArgumentError`，消息里带 existing 的 runtimeType 与 help 便于定位。这是**开发期**错误，不是用户错误。
- **同名选项注册在两个 parser 上** → 不冲突，靠 `scope` 决定读哪个。真正会咬人的是 `--machine` 这种「同一语义两处作用域」：`FlutterCommandRunner.run` 因此要用 `_machineFlagPresentInAnyCliArg = args.contains('--machine')`（:414）在**整个 args** 里搜一遍，只为让 `_shouldCheckForUpdates`（:552）在用户以任何形式给了 `--machine` 时都跳过版本检查。代码注释（:545-551）承认这是绕路：「更好的方案是让这个 flag 只存在于顶层命令，但那需要更大的重构与现有行为的 deprecation，见 issue #145158」。


### 3.1 shell 引导：定位 FLUTTER_ROOT、判定快照是否失效

**做什么**
`bin/flutter` 只做四件事：`follow_links` 顺着软链把自己解析成真实绝对路径（`/usr/local/bin/flutter` 这类 symlink 也能正确算出 `BIN_DIR`），据此得到 `FLUTTER_ROOT`；在 Windows 的 MINGW/CYGWIN/MSYS 下 `exec` 给 `flutter.bat`（拿正确的文件锁）；`source` `bin/internal/shared.sh` 只为取到 `shared::execute` 函数，然后调它。`shared::execute` 里做的是：`FLUTTER_ROOT` 归一化（:197）→ 可选 source `bin/internal/bootstrap.sh` → 定义 `FLUTTER_TOOLS_DIR` / `SNAPSHOT_PATH` / `STAMP_PATH` / `SCRIPT_PATH` / `DART`（:205-211）→ 拒绝 root（Docker/CI 除外）→ 检查 `git` 与 `.git` 存在（:230-242）→ `upgrade_flutter 7< "$SHARED_NAME"`（:262）→ 按 `BIN_NAME` 分派 `exec`。

`upgrade_flutter`（:118，注意函数体是 `()` 而非 `{}`，**必定跑在子 shell 里**）是「第一次为什么慢」的全部答案。它先 `mkdir -p bin/cache`，调 `bin/internal/update_engine_version.sh` 生成 `bin/cache/engine.stamp`（:122），再取 `git -C "$FLUTTER_ROOT" rev-parse HEAD` 拼出 `compilekey="$revision:$FLUTTER_TOOL_ARGS"`（:125），随后用**五个条件**判断是否需要重编译（:133-136）：

1. `$SNAPSHOT_PATH` 不是普通文件；2. `$STAMP_PATH` 为空；3. stamp 内容 ≠ `compilekey`；4. `pubspec.yaml` 比 `pubspec.lock` 新。

任一成立就进重编译分支：`_wait_for_lock`（:93，flock→shlock→mkdir 三级降级，`FLUTTER_UPGRADE_LOCK` 在 `bin/cache/.upgrade_lock`）→ 加锁后**再校验一次**（:144，因为可能别的 flutter 进程刚做完）→ 删 `version`、删 `flutter.version.json`、`touch .dartignore` → `update_dart_sdk.sh`（:152）→ `pub_upgrade_with_retry`（:19，最多 10 次、每次隔 5 秒，最后 `touch pubspec.lock` 保证它比 pubspec.yaml 新，见注释里的 issue 171024）→ 把旧快照 `mv` 成 `.old`（:173-176，注释解释了为什么不能直接覆盖：VM 可能正 mmap 着它，`flutter upgrade` 时会踩到）→ `dart --snapshot-kind="app-jit" ... "$SCRIPT_PATH"`（:179）→ `echo "$compilekey" > "$STAMP_PATH"`（:180）→ 删 `.old`。

`update_dart_sdk.sh` 自己也有 stamp：`bin/cache/engine-dart-sdk.stamp` 与 `engine.stamp` 比对（:28），不一致才 `Downloading $OS $ARCH Dart SDK from Flutter engine $ENGINE_VERSION...`（:124）并 `curl` + `unzip` 到 `bin/cache/dart-sdk`。`engine.stamp` 本身来自 `update_engine_version.sh`：`FLUTTER_PREBUILT_ENGINE_VERSION` > 被 git 跟踪的 `bin/internal/engine.version` > `content_aware_hash.sh`（:63）。而 `content_aware_hash.sh` 只哈希 `DEPS engine bin/internal/release-candidate-branch.version` 三项（:26）的 `ls-tree` 输出（:74）——不是整个仓库的 HEAD，所以「改一个 Dart 文件不会触发引擎重下」。

**关键锚点**
- `follow_links @ bin/flutter:39`
- `PROG_NAME @ bin/flutter:51`
- `shared::execute @ bin/flutter:64`
- [`shared::execute @ bin/internal/shared.sh:196`](../../../flutter/bin/internal/shared.sh#L196)（shell 侧真正的主函数）
- [`upgrade_flutter @ bin/internal/shared.sh:118`](../../../flutter/bin/internal/shared.sh#L118)（子 shell 定义）
- [`upgrade_flutter @ bin/internal/shared.sh:262`](../../../flutter/bin/internal/shared.sh#L262)（调用处，`7< "$SHARED_NAME"`）
- [`compilekey @ bin/internal/shared.sh:125`](../../../flutter/bin/internal/shared.sh#L125)
- [`SNAPSHOT_PATH @ bin/internal/shared.sh:133`](../../../flutter/bin/internal/shared.sh#L133)
- [`STAMP_PATH @ bin/internal/shared.sh:180`](../../../flutter/bin/internal/shared.sh#L180)
- [`_wait_for_lock @ bin/internal/shared.sh:93`](../../../flutter/bin/internal/shared.sh#L93)
- [`update_dart_sdk.sh @ bin/internal/shared.sh:152`](../../../flutter/bin/internal/shared.sh#L152)
- [`pub_upgrade_with_retry @ bin/internal/shared.sh:19`](../../../flutter/bin/internal/shared.sh#L19)
- [`snapshot-kind @ bin/internal/shared.sh:179`](../../../flutter/bin/internal/shared.sh#L179)
- [`ENGINE_STAMP @ bin/internal/update_dart_sdk.sh:28`](../../../flutter/bin/internal/update_dart_sdk.sh#L28)
- [`ENGINE_VERSION @ bin/internal/update_engine_version.sh:63`](../../../flutter/bin/internal/update_engine_version.sh#L63)
- [`TRACKEDFILES @ bin/internal/content_aware_hash.sh:26`](../../../flutter/bin/internal/content_aware_hash.sh#L26)

**为什么这么设计**
四个决策都能在代码注释里找到理由。(a) **锁放在条件里面**：:137-140 的注释写明「把检查放在条件内让大多数安装完全绕过锁，代价是必须做第二次校验」——所以 :144 那次重复检查不是冗余，是买性能的代价。(b) **锁文件用 `$SHARED_NAME` 而不是 `$PROG_NAME`**：:255-258 注释说明如果按 prog name 取，`flutter` 和 `dart` 并发会用不同锁文件互相覆盖下载。(c) **`compilekey` 含 `FLUTTER_TOOL_ARGS`**：这是 `git log -S 'FLUTTER_TOOL_ARGS' -- bin/internal/shared.sh` 能追到的 `2835c3f1161`（2022-01-10，*Consider the FLUTTER_TOOL_ARGS as part of the compilation stamp*，#94951）改的——不带它的话，你改了工具启动参数（比如加 `--enable-asserts`）却复用旧快照，行为与参数不符。(d) **`pubspec.lock` 的 mtime 当判据、且末尾 `touch`**：:34-36 注释直接指向 issue 171024，说明曾经出现过「pub upgrade 是 NOP 但 lock 仍比 yaml 旧 → 无限重编译」的坑。

`app-jit` 而不是 `kernel`：`git log -S 'snapshot-kind="app-jit"'` 指向 `0abb98d8aa6`（2022-09-19，*Use app-jit snapshot for flutter tools*，#111459）。app-jit 快照带训练后的 JIT profile，冷启动比每次从源码 JIT 快，代价是首次编译更慢——这正是「第一次很慢、之后很快」的机制来源。

**常见误解**
「第一次慢是因为 Flutter 要下载引擎」。不准确：`bin/flutter` 这条路径上下载的是 **Dart SDK**（`update_dart_sdk.sh`，判据是 `engine-dart-sdk.stamp`），引擎产物（gen_snapshot、flutter.jar、iOS artifacts 等）是**之后**由 Dart 侧的 `Cache.updateAll` 在 `runCommand`/`verifyThenRunCommand` 里按 `DevelopmentArtifact` 拉的。两处下载、两套 stamp，别混。

### 3.2 Dart bootstrap：`runner.run` 的异常包装与退出码

**做什么**
快照被 `exec` 起来后，[`flutter_tools.dart:8`](../../../flutter/packages/flutter_tools/bin/flutter_tools.dart#L8) 调 `executable.main`。`executable.main` 是薄壳，真正的 bootstrap 在 `runner.run`（:48）。它依次：`muteCommandLogging` 时从 args 里**删掉** `-v/-vv/--verbose`（:58-63，注释：help 和 doctor 不需要 verbose 日志）；重置 `_alreadyHandlingToolError` 防测试间状态泄漏；用 `args.any((a) => a.startsWith('--local-engine'))` 预判 `usingLocalEngine`（:68，决定崩溃要不要上报）；解构 `ToolDependencies` 与 `ToolContext`；`terminal.applyFeatureFlags`；构造 `FlutterCommandRunner`（:100）+ `commands(toolDependencies).forEach(runner.addCommand)`（:117）；`findSystemLocale` + `Intl.verifiedLocale`（:120-125）；然后整体套进 `runZonedGuarded<Future<int>>`（:146）。

zone 里先处理 `--disable-analytics` / `--enable-analytics`（互斥则 `throwToolExit(..., exitCode: 1)`；若 `DASH__SUPPRESS_ANALYTICS=true` 则只 warn，:161-189），再 `await runner.run(args)`（:191），成功后 `return await exitWithHooks(0, ...)`（:196）。catch 分支把首错存进 `firstError`/`firstStackTrace` 再交给 `handleError`，`handleError` 转发到 `_handleToolError`，后者用 `_alreadyHandlingToolError ??=` 做**单飞**（:248），保证崩溃处理里再抛异常不会无限递归。

`_handleToolErrorImpl` 的错误分类就是退出码表：`UsageException` → 打 usage 提示 → `exitWithHooks(64, ...)`（:298）；`ToolExit` → 打 message，verbose 时把 stackTrace 也打出来 → `exitWithHooks(error.exitCode ?? 1, ...)`（:299-311）；`ProcessExit` → `immediate` 为真就直接 `exit(error.exitCode)`，否则走 hooks；`ProcessException` 且确认 git 不可用 → 定制提示 + 1；其余当崩溃：verbose 无关，`reportCrashes` 为假就打印 error+stackTrace+feature flags 后退出 1，为真则发 analytics、`CrashReportSender.sendReport`、跑 `doctor -v` 生成 `CrashDetails`、写本地 `flutter_*.log` 再 1。

**关键锚点**
- [`executable.main @ packages/flutter_tools/bin/flutter_tools.dart:8`](../../../flutter/packages/flutter_tools/bin/flutter_tools.dart#L8)
- [`Future<int> run @ packages/flutter_tools/lib/runner.dart:48`](../../../flutter/packages/flutter_tools/lib/runner.dart#L48)
- [`muteCommandLogging @ packages/flutter_tools/lib/runner.dart:58`](../../../flutter/packages/flutter_tools/lib/runner.dart#L58)
- [`runZonedGuarded @ packages/flutter_tools/lib/runner.dart:146`](../../../flutter/packages/flutter_tools/lib/runner.dart#L146)
- [`runner.run @ packages/flutter_tools/lib/runner.dart:191`](../../../flutter/packages/flutter_tools/lib/runner.dart#L191)
- [`exitWithHooks @ packages/flutter_tools/lib/runner.dart:196`](../../../flutter/packages/flutter_tools/lib/runner.dart#L196)
- [`_handleToolError @ packages/flutter_tools/lib/runner.dart:233`](../../../flutter/packages/flutter_tools/lib/runner.dart#L233)
- [`UsageException @ packages/flutter_tools/lib/runner.dart:292`](../../../flutter/packages/flutter_tools/lib/runner.dart#L292)
- [`ToolExit @ packages/flutter_tools/lib/runner.dart:299`](../../../flutter/packages/flutter_tools/lib/runner.dart#L299)
- [`ProcessExit @ packages/flutter_tools/lib/runner.dart:312`](../../../flutter/packages/flutter_tools/lib/runner.dart#L312)

**为什么这么设计**
`runner.run` 返回 `Future<int>` 而不是自己 `exit()`，是为了**可测试**：`flutter_tools` 的测试可以 `await run([...])` 直接断言返回码，不必杀进程；真正落盘退出的动作集中在 `exitWithHooks`（[`base/process.dart:677`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L677)），它先打 analytics 同意提示、跑 `shutdownHooks.runShutdownHooks`、`analytics.close()`，再 `Timer.run(() { exit(code); })`（:704）——注释 :700 说「给 task/timer 队列一个周期再硬退」，避免 `exit()` 抢在日志 flush 前面。`exit` 本身也在 [`base/exit.dart:15`](../../../flutter/packages/flutter_tools/lib/src/base/exit.dart#L15) 做了可替换（`setExitFunctionForTests`），测试里会抛 `ProcessExit(immediate: true)` 而不是真退出。

崩溃处理为什么先 `doctor -v`：`_createLocalCrashReport` 把 command、exception、stackTrace、`doctor -v` 输出一起写进 `flutter_*.log`，这样 issue 里贴一个文件就够。`usingLocalEngine` 时跳过上报（:355），因为本地引擎的栈对官方 triage 无意义。

**常见误解**
「`runner.run` 返回的 int 就是 `flutter` 进程的退出码，所以命令只要 `return 1` 就能让用户看到非零退出」。反了：`runner.run` 里的 `runner.run(args)` 是 `Future<void>`（`FlutterCommandRunner.run` 签名就是 `Future<void>`），普通命令**根本没法用返回值表达失败**。想非零退出必须抛 `ToolExit`/`ProcessExit`，或者显式走 `exitWithHooks`（[`run.dart:902`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L902) 就是这么干的：`throwToolExit(null, exitCode: result)`）。

### 3.3 `executable.main`：日志初始化与命令名预识别

**做什么**
`main`（[`executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67)）在拿到 `args` 的第一时间就算出 `veryVerbose = args.contains('-vv')`、`verbose = -v || --verbose || veryVerbose`、`prefixedErrors`；把 Windows PowerShell 风格的 `-?` / `/?` 归一成 `-h`；然后调 `FlutterCommandRunner.findCommandName(args)`（:81）得到 `commandName`——这一步**早于任何 ArgParser 解析**，因为它要决定 logger 形态。

派生出的布尔量决定了后面的一切：`doctor = commandName == 'doctor'`、`help = -h || --help || commandName == 'help' || (args.length == 1 && verbose)`、`muteCommandLogging = (help || doctor) && !veryVerbose`（:88）、`verboseHelp = help && verbose`、`daemon`、`widgetPreviews`、`runMachine = args.contains('--machine')`。接着造 `LocalPlatform`、`Stdio`、`LocalSignals.instance.shutdownHooks`、`AnsiTerminal`（`defaultCliAnimationEnabled: false`，注释说 applyFeatureFlags 之前先不animate）、`OutputPreferences`（`wrapText: stdio.hasTerminal && AiAgent.detectAgentName(...) == null`，:107-111，给 AI agent 关掉换行以免切碎错误信息），再用 `LoggerFactory(...).createLogger(...)`（:112-124）产出最终 logger。

`createLogger`（:364 起）是装饰器链：先 `WindowsStdoutLogger` 或 `StdoutLogger`，`verbose` 时套 `VerboseLogger`，`prefixedErrors` 时套 `PrefixedErrorLogger`，`widgetPreviews` 返回专用 logger，`daemon` 返回 `NotifyingLogger`，`machine` 返回 `MachineOutputLogger`。

最后 `ToolDependencies.bootstrap(...)`（:126）一次性装配 20 多个依赖（`BuildTargetsImpl`、`FlutterHookRunnerNative`、`MustacheTemplateRenderer`、`DwdsWebRunnerFactory`…），再 `await runner.run(args, (deps) => generateCommands(...), ...)`（:143），把 `muteCommandLogging`/`verbose`/`verboseHelp` 透传下去。`generateCommands`（:157）返回一个**固定顺序**的 `List<FlutterCommand>`，每个命令在构造时就把自己的 option 注册进自己的 `argParser`。

**关键锚点**
- [`main @ packages/flutter_tools/lib/executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67)
- [`veryVerbose @ packages/flutter_tools/lib/executable.dart:68`](../../../flutter/packages/flutter_tools/lib/executable.dart#L68)
- [`findCommandName @ packages/flutter_tools/lib/executable.dart:81`](../../../flutter/packages/flutter_tools/lib/executable.dart#L81)
- [`muteCommandLogging @ packages/flutter_tools/lib/executable.dart:88`](../../../flutter/packages/flutter_tools/lib/executable.dart#L88)
- [`runMachine @ packages/flutter_tools/lib/executable.dart:92`](../../../flutter/packages/flutter_tools/lib/executable.dart#L92)
- [`createLogger @ packages/flutter_tools/lib/executable.dart:117`](../../../flutter/packages/flutter_tools/lib/executable.dart#L117)
- [`ToolDependencies.bootstrap @ packages/flutter_tools/lib/executable.dart:126`](../../../flutter/packages/flutter_tools/lib/executable.dart#L126)
- [`runner.run @ packages/flutter_tools/lib/executable.dart:143`](../../../flutter/packages/flutter_tools/lib/executable.dart#L143)
- [`generateCommands @ packages/flutter_tools/lib/executable.dart:157`](../../../flutter/packages/flutter_tools/lib/executable.dart#L157)
- [`RunCommand @ packages/flutter_tools/lib/executable.dart:315`](../../../flutter/packages/flutter_tools/lib/executable.dart#L315)
- [`LoggerFactory @ packages/flutter_tools/lib/executable.dart:364`](../../../flutter/packages/flutter_tools/lib/executable.dart#L364)

**为什么这么设计**
`findCommandName` 的存在本身就是一次修 bug 的结果。它的 doc comment（[`flutter_command_runner.dart:128-134`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L128-L134)）写得很清楚：「global options 可以出现在 command 之前，所以不能按位置找；用一个一次性的 parser 走过去，因为 `allowTrailingOptions: false`，解析会在 command 处停下并把它留在 `ArgResults.rest` 头部；`help` 是例外，因为它被注册在 parser 上，会被报成已解析 command。」`git log -S findCommandName` 指向 `d8dd11d9c21`（2026-08-18，#191155），提交信息里的反例正是 `flutter --no-version-check doctor -v`：旧实现按 `args.first`/`args.length == 2` 判断 doctor，前面插一个全局选项就失效，doctor 的完整日志没被静音。同一函数后来又被 `2483da25236`（#191442，daemon）和 `9d23f8bf6c7`（#196331，抽成 static + DI）修过。

`muteCommandLogging` 用「删参数」而不是「设标志」也很讲究：`runner.run` :61-62 是 `args.removeWhere(...)`，因为后面 `runner.run(args)` 的解析必须看到**已净化**的 args，否则 `-v` 又会被 args 包解出来。

**常见误解**
「`-vv` 只是 `-v` 加强版」。不是：`-vv` 是**穿透静音**的开关。`doctor -v` 和 `--help -v` 会静音 verbose（你不想让 help 输出里混满 trace），只有 `-vv` 能强行打开（`muteCommandLogging = (help || doctor) && !veryVerbose`）。而且 `executable.dart` 与 `flutter_command_runner.dart` 各自定义了一份 `verbose` 判断，两处都必须认 `-vv`。

### 3.4 解析与分发：`FlutterCommandRunner.run` / `runCommand`

**做什么**
`FlutterCommandRunner.run`（:397）先做了一个小兼容：只传一个 `build` / `custom-devices` / `pub` 时自动补 `-h`（并把 `build` 的情况记成 `exitWithCodeOne`，因为父命令 `BuildCommand.runCommand` 直接 `FlutterCommandResult.fail()`）。然后记下 `_machineFlagPresentInAnyCliArg = args.contains('--machine')`（:414）——注意是**在整个 args 里搜**，不是搜全局解析结果。接着 `_initializeDynamicOptions(args)`（:415）：用 `_findTargetCommand`（:460）手工扫 args，跳过以 `-` 开头的选项（用 `_optionTokenCount`（:499）判断这个选项吃 1 个还是 2 个 token：`--opt=val` 算 1、非 flag 的 `--opt val` 算 2、未知算 1），遇到 `--` 就停，命中命令表就一路往下找子命令；再对命中的 `FlutterCommand` 链从叶到根调 `initializeDynamicOptions()`。最后由 `await super.run(args)`（:416）交回 `package:args`。

本类覆盖了 `parse`（:330）：不再直接用 `argParser.parse`，而是 `tryArgsCompletion(args.toList(), argParser)`（:336，注释说明这是为了 shell completion 包能反过来查询 parser）；`ArgParserException` 被转成 `usageException`，并且会沿着 `error.commands` 找到最深的子命令再抛，让 usage 输出落在正确的命令上。

`super.run` 内部（`package:args` 源码不在本树，见 unverifiable）走的是「parse → 找命令 → `command.run()`」。本类覆盖的 `runCommand`（:568）就是在 `command.run()` **之前**消费所有全局选项：`--disable-analytics`/`--enable-analytics` 直接 `return`（:585-588，因为 `runner.run` 已经在 zone 里处理过）；`--wrap-column` 解析失败 → `throwToolExit`；算 `useWrapping`/`showColor` 并 `outputPreferences.configure`；`_updateArgParser(...)`（:629，**重建** parser 并按新宽度重挂全部子命令）；`--show-test-device` / `-d flutter-tester` / `-d web-server` 打开隐藏设备；`localEngineLocator.findEnginePath` 解析 `--local-engine*` 并在 `DeferredArtifacts` 上 `resolve`；`logger.quiet`；`cache.lock()`（:664，`FLUTTER_ALREADY_LOCKED != 'true'` 时）；`--suppress-analytics` → `analytics.suppressTelemetry()`（:668）；`--no-extensions` → `_extensionManager.disable()`；`cache.updateAll({informative})`（:676，注释：为了让 `flutter --version` 在 artifacts 缓存前也能用）；`flutterVersion.ensureVersionFile()` + `_shouldCheckForUpdates` 时 `checkFlutterVersionFreshness()`；`--device-id` → `deviceManager.specifiedDeviceId = specifiedDeviceId`（:686）；`--version` 分支（可配 `--machine` 输出 JSON）后 `return`；`topLevelMachineFlag && command != analyze` → `throwToolExit(..., exitCode: 2)`（:712-717）；`--print-dtd` → `devtoolsLauncher.printDtdUri`；最后 `await super.runCommand(topLevelResults)`（:726）。

`_shouldCheckForUpdates`（:527）是一串短路：显式 `--version-check` 才返回 true；`upgrade`/`daemon` 直接 false；`_machineFlagPresentInAnyCliArg` 为真 false（:552，注释引 issue #145158）；无终端且命令名以 `-completion` 结尾、或跑在 bot 上 false；否则取 `--version-check` 默认值 true。

**关键锚点**
- [`Future<void> run @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397)
- [`_machineFlagPresentInAnyCliArg @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:414`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L414)
- [`_initializeDynamicOptions @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:415`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L415)
- [`super.run @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:416`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L416)
- [`_findTargetCommand @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:460`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L460)
- [`_optionTokenCount @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:499`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L499)
- [`_shouldCheckForUpdates @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:527`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L527)
- [`ArgResults parse @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:330`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L330)
- [`tryArgsCompletion @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:336`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L336)
- [`runCommand @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:568`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L568)
- [`cache.lock @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:664`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L664)
- [`suppressTelemetry @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:668`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L668)
- [`specifiedDeviceId @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:686`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L686)
- [`topLevelMachineFlag @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:712`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L712)
- [`super.runCommand @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:726`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L726)
- [`_updateArgParser @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:295`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L295)
- [`kDeviceIdOption @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:50`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L50)
- [`kMachineFlag @ packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:57`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L57)

**为什么这么设计**
三层 `run` 看着冗余其实各管一段：`FlutterCommandRunner.run` 管「解析前」的一次性工作（动态选项、machine 特判、单命令补 help），`FlutterCommandRunner.runCommand` 管「全局选项」的副作用（缓存锁、analytics、设备 ID、版本检查），`FlutterCommand.run` 管「单个命令」的校验与执行。`runCommand` 里那个 `return`（:587）比 `throwToolExit` 更合适，因为 `--enable-analytics` 是**成功**操作。

`_updateArgParser` 重建 parser 是个不得不然的取舍：`usageLineLength` 只能在 `ArgParser` 构造时定，而 wrapColumn 要等解析完才能知道。重建代价是必须重挂所有子命令（:302-304），所以它被放在 `runCommand` 里、`super.runCommand` 之前。

`cache.lock()` 被放在 `FlutterCommandRunner.runCommand` 而不是 `FlutterCommand.verifyThenRunCommand`，是为了**覆盖 `--version` 这类不走命令的路径**；而 `verifyThenRunCommand` 里的 `_cache.releaseLock()` 在 `finally`（[`flutter_command.dart:1182`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1182)），保证校验失败也放锁。`Cache.lock` 的 doc comment（[`cache.dart:388-392`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L388-L392)）和 `releaseLock` 的（:437-440）两头互相指认，这是刻意成对的。

**常见误解**
「全局参数和命令参数由 args 包自动合并，冲突由 args 包报错」。不对。args 包**不认识**「全局 vs 命令」这回事，它只管「每个 parser 上有哪些 option」，同名 option 出现在两个 parser 上完全合法。真正的合并规则是 Flutter 自己的 `OptionScope`（见 3.5），而冲突检查发生在**同一个 parser** 上重复注册同一个名字时：`OptionDescriptor._isAlreadyRegistered` → `_throwConflictError` 抛 `ArgumentError`（[`option_descriptor.dart:142`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L142)）。所以「`flutter run --machine` 能用、`flutter --machine run` 报错」不是冲突，是两个作用域各解各的。

### 3.5 `FlutterCommand` 的模板方法：`run` → `verifyThenRunCommand` → `runCommand`

**做什么**
`FlutterCommand.run`（:844）是模板方法，注释（:837-842）明确要求子类**不要**覆盖它，而是覆盖 `verifyThenRunCommand` 和 `runCommand`，理由是「这样本方法才能记录并上报整体耗时」。它做：记 `startTime`；`--fatal-warnings` 时设 `_logger.fatalWarnings`；打 deprecation 警告；`usagePath`（:818，`RunCommand` 覆盖了它，把 `/linux`、`/all` 拼进 analytics 的 workflow 名）；`_registerSignalHandlers`（:1073，SIGTERM/SIGINT 时 `_cache.releaseLock()` + 上报 `ExitStatus.killed`）；然后 `try { commandResult = await verifyThenRunCommand(commandPath); } finally { ... }`，`finally` 里打 `flutterElapsedTime` trace、`_sendPostUsage`（发 `Event.flutterCommandResult` 和 `Event.timing`，label 形如 `success-hot-debug-linux-emulator`）、`checkForFatalLogs`。

`verifyThenRunCommand`（:1145）是**校验链**：`_preRunValidator.validate()`（:1146）；`--enable-impeller` 在 release 下只 warn；darwin_x64 弃用 warn；`refreshWirelessDevices` 时启动无线设备扩展发现；核心是

```
project = await _updateCacheAndValidate();      // :1179
await afterCacheUpdateInsideLock(project);      // :1180  锁内
finally { _cache.releaseLock(); }               // :1182
await afterCacheLockReleased(project);          // :1185  锁外
if (commandPath != null) analytics.send(await unifiedAnalyticsUsageValues(commandPath));
return runCommand();                            // :1191
```

`_updateCacheAndValidate`（:1206）顺序很关键：`shouldUpdateCache`（:289，默认 true）为真时先 `cache.updateAll({universal})` 再 `updateAll(await requiredArtifacts)`（注释：universal 里有 ios-deploy 之类，决定 `requiredArtifacts` 需要它先到位），**然后**才 `validateCommand()`（:1219），再 `projectFactory.fromDirectory` + `checkForDeprecation`。`validateCommand`（:1284）基类只做两件事：`_requiresPubspecYaml` 且没传 `--packages` 时向上找 `pubspec.yaml` 找不到就 `throwToolExit(flutterNoPubspec)` 并自动 `cd` 到项目根；`--target` 文件不存在就 `throwToolExit`。

pub get 不在 `verifyThenRunCommand` 里，在 `PubAndToolingCommandMixin`（:1362）：`afterCacheUpdateInsideLock` 里 `if (shouldRunPub)`（:1379）才 `runner!.pub.get(...)`，`afterCacheLockReleased` 里才 `regeneratePlatformSpecificToolingIfApplicable`。所以 pub get **在锁内、在 cache 之后、在 validateCommand 之后**——注释 :1207-1209 解释了为什么 cache 必须在 pub 之前：要在 flutter cache 里准备好 `sky_engine` 给 pub 找。

`--machine` 的读取口是 `outputMachineFormat`（:287，`getValue(CommonOptions.machine)`）；`shouldUpdateCache`（:289）默认 true 但可被命令覆盖。

**关键锚点**
- [`Future<void> run @ packages/flutter_tools/lib/src/runner/flutter_command.dart:844`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L844)
- [`verifyThenRunCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:857`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L857)
- [`_preRunValidator @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1146`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1146)
- [`verifyThenRunCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1145`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1145)
- [`_updateCacheAndValidate @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1179`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1179)
- [`releaseLock @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1182`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1182)
- [`runCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1191`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1191)
- [`_updateCacheAndValidate @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1206`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1206)
- [`shouldUpdateCache @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1210`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1210)
- [`validateCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1219`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1219)
- [`validateCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1284`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1284)
- [`runCommand @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1236`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1236)
- [`outputMachineFormat @ packages/flutter_tools/lib/src/runner/flutter_command.dart:287`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L287)
- [`shouldUpdateCache @ packages/flutter_tools/lib/src/runner/flutter_command.dart:289`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L289)
- [`shouldRunPub @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1379`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1379)
- [`usagePath @ packages/flutter_tools/lib/src/runner/flutter_command.dart:818`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L818)
- [`_registerSignalHandlers @ packages/flutter_tools/lib/src/runner/flutter_command.dart:1073`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1073)
- [`ExitStatus @ packages/flutter_tools/lib/src/runner/flutter_command.dart:94`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L94)
- [`FlutterCommandResult @ packages/flutter_tools/lib/src/runner/flutter_command.dart:99`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L99)
- [`OptionScope @ packages/flutter_tools/lib/src/runner/options/option_descriptor.dart:10`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L10)
- [`_resolveTargetResults @ packages/flutter_tools/lib/src/runner/options/option_descriptor.dart:114`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L114)
- [`getValue @ packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart:13`](../../../flutter/packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart#L13)

**为什么这么设计**
**两层是为了让「有多重副作用的准备」和「纯执行」分开**，每一层都有硬理由：
1. **锁的作用域必须包住 cache 更新与 pub get，但不能包住命令执行**（`flutter run` 要持有设备会话几分钟，不能一直占着全局 cache 锁）。`verifyThenRunCommand` 就是这把锁的生命周期边界，`Cache.releaseLock` 的 doc（[`cache.dart:437-440`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L437-L440)）直接写「这会在 startup 之后自动发生，见 `FlutterCommand.verifyThenRunCommand`」。
2. **analytics 必须在执行前拿到 commandPath、执行后拿到 result**，所以 `usagePath` 在 `run()` 里取、`_sendPostUsage` 在 `finally` 里发；`FlutterCommandResult` 的三种 `timingLabelParts`/`endTimeOverride` 只有在 `runCommand` 返回后才存在。
3. **子类能在这里插入自己的校验**：`RunCommand.validateCommand`（[`run.dart:606`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L606)）把**设备解析**放进校验阶段，于是「没有可用设备」在 pub get / 构建之前就以 `throwToolExit(null)` 失败，不浪费一次构建。

这个形状有历史：`git log -S verifyThenRunCommand` 指向 `1821238279d`（2016-09-16，#5892 *Refactor flutter command execution*），提交信息里逐条列出改名过程——`_run → runCmd`、`requiresProjectRoot` 被 commandValidator 取代、`requiresDevice` 被 findTargetDevice 取代、最终 `rename methods to verifyThenRunCommand and runCommand`。所以这套命名是「把散落在各命令里的 `requiresDevice`/`requiresProjectRoot` 布尔开关收敛成可覆盖的校验钩子」的产物。

**常见误解**
「`FlutterCommandResult` 决定退出码」。它**不带 exit code**：`class FlutterCommandResult`（:99）只有 `exitStatus`（`ExitStatus.success/warning/fail/killed` 四态，:94/:117）、`timingLabelParts`、`endTimeOverride`，全部服务于 analytics 的 label 与计时。用户看到的退出码来自三条路：正常返回 → [`runner.dart:196`](../../../flutter/packages/flutter_tools/lib/runner.dart#L196) 的 `exitWithHooks(0)`；抛 `ToolExit` → `error.exitCode ?? 1`；抛 `ProcessExit` → 它自己的 code。`flutter run` 拿到非零 runner 结果时是**显式转抛**（[`run.dart:902`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L902) `throwToolExit(null, exitCode: result)`），不是靠返回值。

### 3.6 四条（实为五条）命令的落点

**做什么**
所有命令在 `generateCommands`（[`executable.dart:157`](../../../flutter/packages/flutter_tools/lib/executable.dart#L157)）里一次性构造并 `addCommand`。落到哪个 `runCommand`：

| 命令 | 类 | `runCommand` 落点 | 执行体做什么 |
|---|---|---|---|
| `flutter run` | `RunCommand`（[`run.dart:343`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L343)）| [`commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769) | `getBuildInfo` → `shouldUseHotMode` → `--machine` 走 daemon 分支（:786）→ 否则逐设备查 `supportsRuntimeMode`/`supportsHotReload` → `createFlutterDevice` → `createRunner`（:675，hot/web/cold 三选一）→ `runner.run`（:896）→ 非 0 转 `ToolExit` |
| `flutter build` | `BuildCommand`（[`build.dart:43`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L43)）| [`commands/build.dart:242`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L242) | 父命令**故意**只 `FlutterCommandResult.fail()`；真正的子命令是 `BuildSubCommand`（:251）的子类，如 `BuildApkCommand.runCommand`（[`build_apk.dart:147`](../../../flutter/packages/flutter_tools/lib/src/commands/build_apk.dart#L147)） |
| `flutter test` | `TestCommand`（[`test.dart:73`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L73)）| [`commands/test.dart:535`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L535) | 先自查 `pubspec.yaml` 与 `flutter_test`/`test` 依赖，再走 `TestCompiler` |
| `flutter create` | `CreateCommand`（[`create.dart:46`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L46)）| [`commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) | 模板渲染 + 平台目录生成 |
| `flutter assemble` | `AssembleCommand`（[`assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109)）| [`commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401) | 只吃 `-dKey=Value` 定义与 `--output/--depfile`，供 Gradle 回调 |

`flutter run` 的特别之处是它**覆盖了 `validateCommand`**（[`run.dart:606`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L606)）：`findAllTargetDevices()`（:615）在这里解析设备，`devices == null` 就 `throwToolExit(null)`；`-d all` 配 `--use-application-binary`、`--device-user` 用在非 Android、`--wasm` 非 web、`skwasm` 缺 `--wasm`、`--build/--no-build` 弃用，全部在这一阶段拦。设备 ID 由 `DeviceManager.specifiedDeviceId`（[`device.dart:61/68`](../../../flutter/packages/flutter_tools/lib/src/device.dart#L61)）承接，`'all'` 是特殊值（`hasSpecifiedAllDevices`）。

`--machine` 在 `RunCommand` 里是**命令级**注册（[`run.dart:371`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L371) 的 `CommonOptions.machine`），消费点是 `outputMachineFormat`（[`run.dart:786`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L786)）：真则建 `Daemon`、`daemon.appDomain.startApp`、`waitForAppToFinish`，非 0 转 `ToolExit`，返回 `FlutterCommandResult(ExitStatus.success, timingLabelParts: ['daemon'], ...)`。`--verbose` 在 [`executable.dart:69`](../../../flutter/packages/flutter_tools/lib/executable.dart#L69) 决定 logger 形态，命令内部读 `logger.isVerbose`；少数命令还会回头看 `globalResults[kVerboseFlag]`（如 [`build_macos.dart:103`](../../../flutter/packages/flutter_tools/lib/src/commands/build_macos.dart#L103)）。`-d/--device-id` **只**注册在全局 parser（`kDeviceIdOption`，[`flutter_command_runner.dart:50`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L50)/`184`），由 `runCommand:686` 灌进 `DeviceManager`。

**关键锚点**
- [`RunCommand @ packages/flutter_tools/lib/src/commands/run.dart:343`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L343)
- [`validateCommand @ packages/flutter_tools/lib/src/commands/run.dart:606`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L606)
- [`findAllTargetDevices @ packages/flutter_tools/lib/src/commands/run.dart:615`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L615)
- [`createRunner @ packages/flutter_tools/lib/src/commands/run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675)
- [`runCommand @ packages/flutter_tools/lib/src/commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769)
- [`outputMachineFormat @ packages/flutter_tools/lib/src/commands/run.dart:786`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L786)
- [`runner.run @ packages/flutter_tools/lib/src/commands/run.dart:896`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L896)
- [`throwToolExit @ packages/flutter_tools/lib/src/commands/run.dart:902`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L902)
- [`BuildCommand @ packages/flutter_tools/lib/src/commands/build.dart:43`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L43)
- [`runCommand @ packages/flutter_tools/lib/src/commands/build.dart:242`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L242)
- [`BuildSubCommand @ packages/flutter_tools/lib/src/commands/build.dart:251`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L251)
- [`runCommand @ packages/flutter_tools/lib/src/commands/build_apk.dart:147`](../../../flutter/packages/flutter_tools/lib/src/commands/build_apk.dart#L147)
- [`TestCommand @ packages/flutter_tools/lib/src/commands/test.dart:73`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L73)
- [`runCommand @ packages/flutter_tools/lib/src/commands/test.dart:535`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L535)
- [`CreateCommand @ packages/flutter_tools/lib/src/commands/create.dart:46`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L46)
- [`runCommand @ packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321)
- [`AssembleCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109)
- [`AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401)
- [`specifiedDeviceId @ packages/flutter_tools/lib/src/device.dart:68`](../../../flutter/packages/flutter_tools/lib/src/device.dart#L68)

**为什么这么设计**
`flutter build` 单独跑时打印子命令列表然后退 1，这个「故意失败」由 `FlutterCommandRunner.run` 的 `exitWithCodeOne` 收尾（:403-406 把 `args` 改写成 `['build','-h']` 并置标志，:417-421 再 `exitWithHooks(1)`）——这样既复用了 help 渲染，又能给出非零码让脚本感知「你少写了子命令」。

`assemble` 之所以是独立命令而不是内部函数：它要被 Gradle 以**子进程**方式回调。[`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:106`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L106) 直接 `args("assemble")` 加 `--no-version-check`、`--depfile`、`--output`、一串 `-dKey=Value`。所以 `AssembleCommand` 的入参是「键值定义 + 输出目录」而不是「人类可读选项」，它也不做设备解析、不需要 pubspec（不算典型用户命令）。

`RunCommand.validateCommand` 把设备解析提前，收益在错误时延：设备不存在时不用先 `pub get`、先构建；代价是 `validateCommand` 里出现了 `devices` 副作用赋值，`usagePath`（[`run.dart:463`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L463)）必须容忍 `devices == null`。

**常见误解**
「`flutter build apk` 会先走 `BuildCommand.runCommand`，再走 `BuildApkCommand.runCommand`」。不会。`BuildCommand` 只是**容器**，它的 `runCommand`（[`build.dart:242`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L242)）是个返回 `fail()` 的桩；`apk` 是它 `addSubcommand` 进来的子命令，args 包直接分流到 `BuildApkCommand.runCommand`，父命令的 `runCommand` 根本不执行。所以别在 `BuildCommand.runCommand` 里找构建逻辑。

### 3.7 异常、退出码与 `--verbose` 日志落点

**做什么**
异常体系只有三类是「正常失败」：`ToolExit`（[`base/common.dart:42`](../../../flutter/packages/flutter_tools/lib/src/base/common.dart#L42)，两个字段 `message`/`exitCode`，`throwToolExit` 封装）、`ProcessExit`（[`base/process.dart:113`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L113)，带 `immediate`）、`UsageException`（args 抛出，被 `FlutterCommandRunner.parse` 或 args 内部转成）。其余都是崩溃。

退出码就是 `_handleToolErrorImpl` 的 if-else 链：`UsageException` → 64（[`runner.dart:298`](../../../flutter/packages/flutter_tools/lib/runner.dart#L298)，注释写着 "Argument error exit code"）；`ToolExit` → `exitCode ?? 1`（:307）；`ProcessExit` → 自己的 code，`immediate` 时直接 `exit`（:315）；`ProcessException`+git 缺失 → 1；崩溃 → 1。最终都落到 `exitWithHooks`（[`base/process.dart:677`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L677)）→ analytics 提示 → `shutdownHooks.runShutdownHooks` → `analytics.close()` → `Timer.run(() { exit(code); })`（:704）→ [`base/exit.dart:15`](../../../flutter/packages/flutter_tools/lib/src/base/exit.dart#L15) 的 `io.exit`。下级进程若带 `FLUTTER_ALREADY_LOCKED=true` 会被 [`base/process.dart:658`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L658) 注入，让子 flutter 不再抢锁（[`flutter_command_runner.dart:663`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L663) / [`precache.dart:165`](../../../flutter/packages/flutter_tools/lib/src/commands/precache.dart#L165) / [`cache.dart:454`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L454) 都认这个变量）。

`--verbose` 的落点完全是 logger 装饰器：`VerboseLogger`（[`base/logger.dart:931`](../../../flutter/packages/flutter_tools/lib/src/base/logger.dart#L931)）在每条消息前加 `[+123 ms] ` 前缀，并且**关键点**——它的 `_emit` 里 `case _LogType.trace`（:1093）是走 `super.printStatus` 而不是 `printTrace`（注释自嘲「这看起来是错的，但这正是本 logger 的全部意义：比平时更啰嗦」）。所以普通 logger 下被丢掉的 `printTrace`（`StdoutLogger.printTrace` 是空实现），在 `-v` 下会变成正常输出。命令耗时那条 trace 在 [`flutter_command.dart:860`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L860)（`flutterElapsedTime`）。

**关键锚点**
- [`ToolExit @ packages/flutter_tools/lib/src/base/common.dart:42`](../../../flutter/packages/flutter_tools/lib/src/base/common.dart#L42)
- [`ProcessExit @ packages/flutter_tools/lib/src/base/process.dart:113`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L113)
- [`exitWithHooks @ packages/flutter_tools/lib/src/base/process.dart:677`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L677)
- [`exit @ packages/flutter_tools/lib/src/base/process.dart:704`](../../../flutter/packages/flutter_tools/lib/src/base/process.dart#L704)
- [`io.exit @ packages/flutter_tools/lib/src/base/exit.dart:15`](../../../flutter/packages/flutter_tools/lib/src/base/exit.dart#L15)
- [`VerboseLogger @ packages/flutter_tools/lib/src/base/logger.dart:931`](../../../flutter/packages/flutter_tools/lib/src/base/logger.dart#L931)
- [`_LogType.trace @ packages/flutter_tools/lib/src/base/logger.dart:1093`](../../../flutter/packages/flutter_tools/lib/src/base/logger.dart#L1093)
- [`Future<void> lock @ packages/flutter_tools/lib/src/cache.dart:394`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L394)
- [`releaseLock @ packages/flutter_tools/lib/src/cache.dart:441`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L441)
- [`checkFlutterVersionFreshness @ packages/flutter_tools/lib/src/version.dart:362`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L362)
- [`PreRunValidator @ packages/flutter_tools/lib/src/pre_run_validator.dart:10`](../../../flutter/packages/flutter_tools/lib/src/pre_run_validator.dart#L10)

**为什么这么设计**
把「退出」集中到 `exitWithHooks` 而不是各处 `exit()`，是为了保证 analytics、shutdown hooks、日志 flush 顺序正确；`Timer.run` 那一层是为了让上面所有 `print` 先出队。`ToolExit` 用 `Never` 返回类型（`throwToolExit`）是刻意的：它让「先 `logger.error` 再 `throwToolExit(null)`」这种两步写法在分析器层面失效（[`common.dart:20-35`](../../../flutter/packages/flutter_tools/lib/src/base/common.dart#L20-L35) 的 doc 就是这个 migration 提示）。

`ToolExit.exitCode` 可空，是给「默认 1」留后门：绝大多数失败不需要区分码，少数需要（`--machine` 误用 = 2、`flutter run` 转发 runner 结果 = 任意、参数错 = 64）。

**常见误解**
「`-v` 只是把日志阈值调低」。不是：它换掉了整个 logger 实现（`VerboseLogger` 包一层），并且改变了 `printTrace` 的**语义**（从「丢弃」变成「写 stdout」）。所以 `-v` 下 stdout 会混入 trace，依赖 stdout 解析的脚本必须避开 `-v`——这也是 `--machine`/`daemon` 为什么用独立 logger（`MachineOutputLogger`/`NotifyingLogger`）而不是 `-v`。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `follow_links` | `bin/flutter:39` | 跟随软链解析自身真实路径（子 shell 内，不改调用者 cwd） |
| 2 | `PROG_NAME` | `bin/flutter:51` | 入口脚本绝对路径 |
| 3 | `shared::execute` | `bin/flutter:64` | shell 入口对 shared.sh 的唯一调用 |
| 4 | `upgrade_flutter` | [`bin/internal/shared.sh:118`](../../../flutter/bin/internal/shared.sh#L118) | 函数体是 `()`，必定跑在子 shell，锁/trap 才有意义 |
| 5 | `_wait_for_lock` | [`bin/internal/shared.sh:93`](../../../flutter/bin/internal/shared.sh#L93) | flock→shlock→mkdir 三级降级的升级锁 |
| 6 | `compilekey` | [`bin/internal/shared.sh:125`](../../../flutter/bin/internal/shared.sh#L125) | 快照失效键：revision + FLUTTER_TOOL_ARGS |
| 7 | `SNAPSHOT_PATH` | [`bin/internal/shared.sh:133`](../../../flutter/bin/internal/shared.sh#L133) | 失效判定第 1 项：快照文件不存在 |
| 8 | `STAMP_PATH` | [`bin/internal/shared.sh:180`](../../../flutter/bin/internal/shared.sh#L180) | 编译成功后回写 compilekey |
| 9 | `update_dart_sdk.sh` | [`bin/internal/shared.sh:152`](../../../flutter/bin/internal/shared.sh#L152) | 首次运行拉 Dart SDK |
| 10 | `pub_upgrade_with_retry` | [`bin/internal/shared.sh:19`](../../../flutter/bin/internal/shared.sh#L19) | 最多 10 次重试，末尾 touch pubspec.lock |
| 11 | `snapshot-kind` | [`bin/internal/shared.sh:179`](../../../flutter/bin/internal/shared.sh#L179) | app-jit 快照编译命令 |
| 12 | `DART` | [`bin/internal/shared.sh:273`](../../../flutter/bin/internal/shared.sh#L273) | `exec` 把 bash 进程原地换成 Dart VM |
| 13 | `ENGINE_STAMP` | [`bin/internal/update_dart_sdk.sh:28`](../../../flutter/bin/internal/update_dart_sdk.sh#L28) | Dart SDK 版本 stamp 比对 |
| 14 | `ENGINE_VERSION` | [`bin/internal/update_engine_version.sh:63`](../../../flutter/bin/internal/update_engine_version.sh#L63) | engine 版本来源：content-aware hash |
| 15 | `TRACKEDFILES` | [`bin/internal/content_aware_hash.sh:26`](../../../flutter/bin/internal/content_aware_hash.sh#L26) | 哈希只覆盖 DEPS/engine/release marker |
| 16 | `executable.main` | [`packages/flutter_tools/bin/flutter_tools.dart:8`](../../../flutter/packages/flutter_tools/bin/flutter_tools.dart#L8) | 快照里真正的 main |
| 17 | `Future<int> run` | [`packages/flutter_tools/lib/runner.dart:48`](../../../flutter/packages/flutter_tools/lib/runner.dart#L48) | 工具 bootstrap，返回码而自己不退出 |
| 18 | `muteCommandLogging` | [`packages/flutter_tools/lib/runner.dart:58`](../../../flutter/packages/flutter_tools/lib/runner.dart#L58) | 从 args 里删掉 -v/-vv/--verbose |
| 19 | `FlutterCommandRunner` | [`packages/flutter_tools/lib/runner.dart:100`](../../../flutter/packages/flutter_tools/lib/runner.dart#L100) | 构造 runner |
| 20 | `addCommand` | [`packages/flutter_tools/lib/runner.dart:117`](../../../flutter/packages/flutter_tools/lib/runner.dart#L117) | 注册 generateCommands 返回的全部命令 |
| 21 | `runZonedGuarded` | [`packages/flutter_tools/lib/runner.dart:146`](../../../flutter/packages/flutter_tools/lib/runner.dart#L146) | 全局异步异常兜底 |
| 22 | `runner.run` | [`packages/flutter_tools/lib/runner.dart:191`](../../../flutter/packages/flutter_tools/lib/runner.dart#L191) | 进入 runner |
| 23 | `exitWithHooks` | [`packages/flutter_tools/lib/runner.dart:196`](../../../flutter/packages/flutter_tools/lib/runner.dart#L196) | 正常路径统一退 0 |
| 24 | `UsageException` | [`packages/flutter_tools/lib/runner.dart:292`](../../../flutter/packages/flutter_tools/lib/runner.dart#L292) | 参数错误 → 64 |
| 25 | `ToolExit` | [`packages/flutter_tools/lib/runner.dart:299`](../../../flutter/packages/flutter_tools/lib/runner.dart#L299) | 业务失败 → exitCode ?? 1 |
| 26 | `ProcessExit` | [`packages/flutter_tools/lib/runner.dart:312`](../../../flutter/packages/flutter_tools/lib/runner.dart#L312) | immediate 时直接 exit |
| 27 | `main` | [`packages/flutter_tools/lib/executable.dart:67`](../../../flutter/packages/flutter_tools/lib/executable.dart#L67) | 工具 main |
| 28 | `veryVerbose` | [`packages/flutter_tools/lib/executable.dart:68`](../../../flutter/packages/flutter_tools/lib/executable.dart#L68) | `-vv` 可穿透 doctor/help 的静音 |
| 29 | `findCommandName` | [`packages/flutter_tools/lib/executable.dart:81`](../../../flutter/packages/flutter_tools/lib/executable.dart#L81) | 日志初始化前先认命令名 |
| 30 | `muteCommandLogging` | [`packages/flutter_tools/lib/executable.dart:88`](../../../flutter/packages/flutter_tools/lib/executable.dart#L88) | help/doctor 静音 verbose |
| 31 | `runMachine` | [`packages/flutter_tools/lib/executable.dart:92`](../../../flutter/packages/flutter_tools/lib/executable.dart#L92) | `--machine` 决定 logger 形态 |
| 32 | `createLogger` | [`packages/flutter_tools/lib/executable.dart:117`](../../../flutter/packages/flutter_tools/lib/executable.dart#L117) | 装饰器链产出最终 logger |
| 33 | `ToolDependencies.bootstrap` | [`packages/flutter_tools/lib/executable.dart:126`](../../../flutter/packages/flutter_tools/lib/executable.dart#L126) | 依赖图一次性装配 |
| 34 | `runner.run` | [`packages/flutter_tools/lib/executable.dart:143`](../../../flutter/packages/flutter_tools/lib/executable.dart#L143) | 唯一调用 runner.run 处 |
| 35 | `generateCommands` | [`packages/flutter_tools/lib/executable.dart:157`](../../../flutter/packages/flutter_tools/lib/executable.dart#L157) | 固定顺序的命令列表 |
| 36 | `RunCommand` | [`packages/flutter_tools/lib/executable.dart:315`](../../../flutter/packages/flutter_tools/lib/executable.dart#L315) | `flutter run` 在列表中注册 |
| 37 | `findCommandName` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:135`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L135) | 一次性 parser 找命令名（含 help 例外） |
| 38 | `ArgParserException` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:139`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L139) | 解析失败返回 null，交给真 parser 报错 |
| 39 | `_populateOptions` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:146`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L146) | 全局选项注册处 |
| 40 | `kDeviceIdOption` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:50`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L50) | `-d/--device-id` 只注册在全局 |
| 41 | `kMachineFlag` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:57`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L57) | `--machine` 常量 |
| 42 | `_updateArgParser` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:295`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L295) | 按 wrapColumn 重建 parser 并重挂子命令 |
| 43 | `ArgResults parse` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:330`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L330) | 覆盖 parse，接管补全 |
| 44 | `tryArgsCompletion` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:336`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L336) | 实际解析入口 |
| 45 | `Future<void> run` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:397`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L397) | 解析前的一次性工作 |
| 46 | `_machineFlagPresentInAnyCliArg` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:414`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L414) | 同名 flag 双作用域特判 |
| 47 | `_initializeDynamicOptions` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:415`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L415) | 解析前跑动态选项 |
| 48 | `_findTargetCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:460`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L460) | 手工跳过选项找目标命令 |
| 49 | `_optionTokenCount` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:499`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L499) | 选项吃 1 还是 2 个 token |
| 50 | `_shouldCheckForUpdates` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:527`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L527) | 版本检查的短路链 |
| 51 | `runCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:568`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L568) | 全局选项副作用集中处 |
| 52 | `cache.lock` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:664`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L664) | 全局缓存锁获取 |
| 53 | `suppressTelemetry` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:668`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L668) | `--suppress-analytics` 消费点 |
| 54 | `specifiedDeviceId` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:686`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L686) | `--device-id` → DeviceManager |
| 55 | `topLevelMachineFlag` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:712`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L712) | 与 analyze/version 之外组合时报 2 |
| 56 | `super.runCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command_runner.dart:726`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L726) | 交回 package:args 分发 |
| 57 | `ExitStatus` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:94`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L94) | success/warning/fail/killed 四态 |
| 58 | `FlutterCommandResult` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:99`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L99) | 只带 analytics 语义，不带 exit code |
| 59 | `outputMachineFormat` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:287`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L287) | `--machine` 的读取口 |
| 60 | `shouldUpdateCache` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:289`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L289) | 默认 true，可被命令覆盖 |
| 61 | `Future<void> run` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:844`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L844) | 模板方法：计时 + 信号 + 调 verify |
| 62 | `verifyThenRunCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:857`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L857) | 模板方法内的调用点 |
| 63 | `_preRunValidator` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1146`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1146) | 校验链第一站 |
| 64 | `verifyThenRunCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1145`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1145) | 缓存锁边界 + 校验链定义 |
| 65 | `releaseLock` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1182`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1182) | finally 里放锁 |
| 66 | `runCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1191`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1191) | 校验后进入执行 |
| 67 | `_updateCacheAndValidate` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1206`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1206) | cache → validateCommand 顺序 |
| 68 | `shouldUpdateCache` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1210`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1210) | 条件化 cache 更新 |
| 69 | `validateCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1219`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1219) | 校验调用点 |
| 70 | `runCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1236`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1236) | 抽象执行点 |
| 71 | `validateCommand` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1284`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1284) | 基类只查 pubspec/target |
| 72 | `shouldRunPub` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1379`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1379) | pub get 触发条件（锁内） |
| 73 | `usagePath` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:818`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L818) | analytics workflow 名来源 |
| 74 | `_registerSignalHandlers` | [`packages/flutter_tools/lib/src/runner/flutter_command.dart:1073`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command.dart#L1073) | SIGTERM/SIGINT 时放锁并上报 killed |
| 75 | `RunCommand` | [`packages/flutter_tools/lib/src/commands/run.dart:343`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L343) | `flutter run` 落地类 |
| 76 | `validateCommand` | [`packages/flutter_tools/lib/src/commands/run.dart:606`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L606) | 设备解析放在校验阶段 |
| 77 | `findAllTargetDevices` | [`packages/flutter_tools/lib/src/commands/run.dart:615`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L615) | 设备选择入口 |
| 78 | `createRunner` | [`packages/flutter_tools/lib/src/commands/run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675) | hot/web/cold 三选一 |
| 79 | `runCommand` | [`packages/flutter_tools/lib/src/commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769) | run 的执行体 |
| 80 | `outputMachineFormat` | [`packages/flutter_tools/lib/src/commands/run.dart:786`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L786) | `--machine` 走 daemon 分支 |
| 81 | `runner.run` | [`packages/flutter_tools/lib/src/commands/run.dart:896`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L896) | 交给 ResidentRunner |
| 82 | `BuildCommand` | [`packages/flutter_tools/lib/src/commands/build.dart:43`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L43) | 父命令容器 |
| 83 | `runCommand` | [`packages/flutter_tools/lib/src/commands/build.dart:242`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L242) | 父命令故意 fail() |
| 84 | `BuildSubCommand` | [`packages/flutter_tools/lib/src/commands/build.dart:251`](../../../flutter/packages/flutter_tools/lib/src/commands/build.dart#L251) | 子命令基类，带 pub/tooling mixin |
| 85 | `runCommand` | [`packages/flutter_tools/lib/src/commands/build_apk.dart:147`](../../../flutter/packages/flutter_tools/lib/src/commands/build_apk.dart#L147) | `build apk` 真实执行体 |
| 86 | `TestCommand` | [`packages/flutter_tools/lib/src/commands/test.dart:73`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L73) | `flutter test` 落地类 |
| 87 | `runCommand` | [`packages/flutter_tools/lib/src/commands/test.dart:535`](../../../flutter/packages/flutter_tools/lib/src/commands/test.dart#L535) | test 执行体 |
| 88 | `CreateCommand` | [`packages/flutter_tools/lib/src/commands/create.dart:46`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L46) | `flutter create` 落地类 |
| 89 | `runCommand` | [`packages/flutter_tools/lib/src/commands/create.dart:321`](../../../flutter/packages/flutter_tools/lib/src/commands/create.dart#L321) | 模板渲染执行体 |
| 90 | `AssembleCommand` | [`packages/flutter_tools/lib/src/commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109) | Gradle 回调的命令 |
| 91 | `AssembleCommand.runCommand` | [`packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401) | 构建流水线入口（→ FLOW-02） |
| 92 | `assemble` | [`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:106`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L106) | Gradle 以子进程回调 `flutter assemble` |
| 93 | `OptionScope` | [`packages/flutter_tools/lib/src/runner/options/option_descriptor.dart:10`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L10) | local/global/any 三个作用域 |
| 94 | `_resolveTargetResults` | [`packages/flutter_tools/lib/src/runner/options/option_descriptor.dart:114`](../../../flutter/packages/flutter_tools/lib/src/runner/options/option_descriptor.dart#L114) | 全局/命令参数的实际合并规则 |
| 95 | `getValue` | [`packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart:13`](../../../flutter/packages/flutter_tools/lib/src/runner/options/safe_arg_results.dart#L13) | FormatException 统一转 ToolExit |
| 96 | `VerboseLogger` | [`packages/flutter_tools/lib/src/base/logger.dart:931`](../../../flutter/packages/flutter_tools/lib/src/base/logger.dart#L931) | `-v` 的实现（装饰器） |
| 97 | `_LogType.trace` | [`packages/flutter_tools/lib/src/base/logger.dart:1093`](../../../flutter/packages/flutter_tools/lib/src/base/logger.dart#L1093) | trace 在 -v 下走 printStatus |
| 98 | `checkFlutterVersionFreshness` | [`packages/flutter_tools/lib/src/version.dart:362`](../../../flutter/packages/flutter_tools/lib/src/version.dart#L362) | Dart 侧查的是版本新旧，不是快照校验 |
| 99 | `Future<void> lock` | [`packages/flutter_tools/lib/src/cache.dart:394`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L394) | 缓存锁用 POSIX flock 语义 |
| 100 | `releaseLock` | [`packages/flutter_tools/lib/src/cache.dart:441`](../../../flutter/packages/flutter_tools/lib/src/cache.dart#L441) | doc 直接指认 verifyThenRunCommand 放锁 |
| 101 | `PreRunValidator` | [`packages/flutter_tools/lib/src/pre_run_validator.dart:10`](../../../flutter/packages/flutter_tools/lib/src/pre_run_validator.dart#L10) | 校验链第一站的类型 |
| 102 | `ToolExit` | [`packages/flutter_tools/lib/src/base/common.dart:42`](../../../flutter/packages/flutter_tools/lib/src/base/common.dart#L42) | 可空 exitCode 的业务失败载体 |

## 5. Dart ↔ C++ 边界

**本篇所讲的工具链不经过 `dart:ui`，也没有 C++ 边界。**

理由是结构性的，不是「没找到」：

1. `flutter_tools` 是**纯 Dart pub 包**，不是 Flutter 应用。[`packages/flutter_tools/pubspec.yaml:8`](../../../flutter/packages/flutter_tools/pubspec.yaml#L8) 只声明 `environment: sdk: ^3.13.0-0`，依赖全是 pub 包（`args: 2.7.0`、`analyzer`、`dds`、`dwds`…）和 path 依赖的 `flutter_tools_core` / `flutter_tools_extension`，**没有 `flutter:` sdk 依赖**，也没有 `dart:ui` 的 import。整个 `packages/flutter_tools/lib/` 下 `import 'dart:ui'` 出现 0 次；文本里的 `dart:ui` 全是字符串或注释（如 [`lib/src/compile.dart:239`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L239) 的 `--delete-tostring-package-uri=dart:ui`、[`lib/src/flutter_cache.dart:162`](../../../flutter/packages/flutter_tools/lib/src/flutter_cache.dart#L162) 的注释），是**传给前端编译器**的参数，不是工具自己链接的东西。
2. 工具的运行形态是「Dart VM + app-jit 快照」，不是「引擎 + isolate」。[`bin/internal/shared.sh:206`](../../../flutter/bin/internal/shared.sh#L206) 定死 `SNAPSHOT_PATH="$FLUTTER_ROOT/bin/cache/flutter_tools.snapshot"`，[`bin/internal/shared.sh:273`](../../../flutter/bin/internal/shared.sh#L273) 是唯一的正常启动命令：

   `exec "$DART" --packages="$FLUTTER_TOOLS_DIR/.dart_tool/package_config.json" $FLUTTER_TOOL_ARGS "$SNAPSHOT_PATH" "$@"`

   即：VM 可执行文件 = `bin/cache/dart-sdk/bin/dart`（[`shared.sh:211`](../../../flutter/bin/internal/shared.sh#L211) 的 `DART`）；包解析 = `packages/flutter_tools/.dart_tool/package_config.json`；程序 = 快照；VM 额外参数 = `$FLUTTER_TOOL_ARGS`（**不加引号，故意按空格分词**，:271-272 的注释写明了这一点）。整条命令里没有 embedder、没有 `libflutter.so`、没有 `gen_snapshot`。
3. 所以 `bin/cache/flutter_tools.snapshot` 与 VM 参数的位置是明确的：**快照路径**在 `packages/flutter_tools/lib/runner.dart` 的上一层 [`bin/internal/shared.sh:206`](../../../flutter/bin/internal/shared.sh#L206)（Dart 代码不感知自己的快照路径，它只看到 `main(List<String> args)`）；**VM 参数**在 [`bin/internal/shared.sh:179`](../../../flutter/bin/internal/shared.sh#L179)（编译期）与 `:273`（运行期）两处，编译期和运行期共享同一个 `$FLUTTER_TOOL_ARGS`，这正是 `compilekey` 把它算进去的原因（[`shared.sh:125`](../../../flutter/bin/internal/shared.sh#L125)）。

关于 `--enable-asserts` 需要更正一个常见预设：**本版本默认不给工具开断言**。`bin/flutter:18` 里那行 `# FLUTTER_TOOL_ARGS="--enable-asserts $FLUTTER_TOOL_ARGS"` 是**注释掉的调试开关**，紧邻的 :16-17 注释写着「To debug the tool, you can uncomment the following lines to enable debug mode」。`git blame -L 16,20 bin/flutter` 显示这几行来自 `2835c3f1161`（2022-01-10，Ian Hickson），也就是把 `FLUTTER_TOOL_ARGS` 纳入 compilekey 的同一个提交——先有「可以注入工具 VM 参数」的需求，才有「注入的参数必须影响快照有效期」的修正。要开断言只能自己 `export FLUTTER_TOOL_ARGS=--enable-asserts`，代价是快照重编译（stamp 变了）。

**那 C++ 在哪里？** 在**下游**，而且不是被工具调用，是被设备调用：工具把 kernel/AOT 产物和 `flutter_assets` 交出去，设备侧 Activity 再 `new FlutterEngine(...)`（[`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205)）从 `libflutter.so` 进 C++。这条边界的形态是**产物交接 + 进程创建**，不是 FFI、不是 JNI 调用、不是 `dart:ui`。所以 `H-TOOL-TO-ENGINE` 这个 handoff 是「文件与命令行参数的契约」，FLOW-04 接的是产物，不是调用栈。

## 6. 与其他流程的衔接

三个 handoff 全部使用契约里冻结的 anchor_id，`to` 的行号均已实测。

### H-CMD-TO-BUILD → FLOW-02

- **from**：`RunCommand.createRunner` 之后的构建需求。`flutter run` 自己不实现任何构建规则，它把「要什么产物」翻译成 `assemble` 的入参。真正把这件事做成外部契约的是 Gradle 侧：[`packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt:106`](../../../flutter/packages/flutter_tools/gradle/src/main/kotlin/tasks/BaseFlutterTaskHelper.kt#L106) 以子进程方式执行 `flutter assemble`，并带上 `--depfile`、`--output`、`-dTargetFile=...`、`-dTargetPlatform=...`、`-dBuildMode=...` 等一串 `-dKey=Value`。也就是说这条边界的**实际载体是命令行参数**，而 `AssembleCommand` 是唯一入口（[`AssembleCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:109`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L109)）。
- **to**：[`AssembleCommand.runCommand @ packages/flutter_tools/lib/src/commands/assemble.dart:401`](../../../flutter/packages/flutter_tools/lib/src/commands/assemble.dart#L401)（实测：该行即 `Future<FlutterCommandResult> runCommand() async {`）。
- 衔接注意：`assemble` 走的是 `FlutterCommand` 同一套模板方法，因此它也会经过 `verifyThenRunCommand` → `_updateCacheAndValidate`；Gradle 传 `--no-version-check` 是为了跳过 `_shouldCheckForUpdates` 的 git 操作，避免每次构建都跑一次版本检查。

### H-CMD-TO-HOTRELOAD → FLOW-03

- **from**：`RunCommand.runCommand`（[`packages/flutter_tools/lib/src/commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769)）在算出 `hotMode = shouldUseHotMode(buildInfo)`（debug 且未被 `--no-hot`/`--trace-startup` 关掉）后，由 `createRunner`（[`run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675)）在三个分支里选一个：`hotMode && !webMode` → `HotRunner`；`webMode` → `webRunnerFactory.createWebRunner`；否则 `ColdRunner`。选定后 `runner.run(...)`（[`run.dart:896`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L896)）进入 `ResidentRunner.run`（[`packages/flutter_tools/lib/src/resident_runner.dart:1195`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1195)）。
- **to**：[`HotRunner @ packages/flutter_tools/lib/src/run_hot.dart:66`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L66)（实测：该行即 `class HotRunner extends ResidentRunner {`）。
- 衔接注意：`HotRunner.run`（[`run_hot.dart:372`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L372)）的第一件事是把 `runSourceGenerators()` 与 `device.generator!.recompile(...)`、`device.runHot(...)` 并发塞进 `startupTasks`（:395-431），注释（:391-394）说明这是为了让 frontend_server 初始化与平台构建并行——这就是 FLOW-03 的起点，FLOW-01 到此交棒。

### H-TOOL-TO-ENGINE → FLOW-04

- **from**：`AndroidDevice.startApp`（[`packages/flutter_tools/lib/src/android/android_device.dart:520`](../../../flutter/packages/flutter_tools/lib/src/android/android_device.dart#L520)）。它先按需 `_androidBuilder!.buildApk(...)`（:562），再把 `ApplicationPackage`/`FlutterAssets` 与 `DebuggingOptions` 一起交给 `am start`（Activity 启动组合）。工具这一侧的职责在**发出启动命令**时就结束了。
- **to**：[`FlutterEngine @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java:205`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterEngine.java#L205)（实测：该行是 `public FlutterEngine(` 的续行位置，构造函数签名从这里展开）。
- 衔接注意：这是**跨进程、跨语言、跨构建产物**的一跳，没有函数调用关系。工具传的是「命令行 + 磁盘上的产物」，引擎侧看到的是「assets 目录 + kernel/AOT 快照 + Activity Intent」。所以 FLOW-04 里任何「工具传了什么」的问题，答案都应回到 `assemble` 的输出布局与 `AndroidDevice.startApp` 的 Intent 组装，而不是回到本篇的 runner 代码。

## 7. open_questions

1. **[`shared.sh:144`](../../../flutter/bin/internal/shared.sh#L144) 的 `exit $?`**：这一行在「另一个进程刚做完升级」的二次校验分支里，注释只说「A different shell process might have updated the tool/SDK」，但用 `$?` 而不是显式 `exit 0`。在 `set -e` 下 `[[ ... ]]` 成功时 `$?` 应为 0（让 `flutter-dev` 分支继续复用锁），我未能在没有 dart-sdk 的情况下实测这条路。
2. **[`content_aware_hash.sh:26`](../../../flutter/bin/internal/content_aware_hash.sh#L26) 的第三个 tracked 文件**：`bin/internal/release-candidate-branch.version` 在本树不存在（`ls` 确认），而 `git ls-tree` 对不存在路径只是不输出条目、不报错，所以第三项对哈希无贡献。它是发布分支专属文件还是已被移除，需要跨分支（如 `flutter-3.33-candidate.0`）核对，我只有 `master` 这一棵树。
3. **`bin/internal/bootstrap.sh`**：[`shared.sh:200-203`](../../../flutter/bin/internal/shared.sh#L200-L203) 会「If present, run the bootstrap script first」并 `source` 它，但本树没有这个文件。这是留给本地/CI 的注入点还是历史遗留，未在 `git log` 中确认（`bin/internal/` 列表里也没有对应的 `.ps1`，说明它不是成对维护的跨平台机制）。
4. **`--machine` 的双作用域**：`flutter run --machine` 走 `RunCommand` 的 daemon 分支（[`run.dart:786`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L786)），而 `flutter --machine run` 会命中 [`flutter_command_runner.dart:712`](../../../flutter/packages/flutter_tools/lib/src/runner/flutter_command_runner.dart#L712) 的 `throwToolExit(..., exitCode: 2)`。这个不对称是刻意的（注释引 issue #145158，并承认「更好的方案是 flag 只存在于顶层，但那需要更大的重构和 deprecation」），但是否会在未来统一，本树看不到计划。
5. **`FlutterCommandResult` 与退出码的关系**：我确认它没有 `exitCode` 字段（:99-133 只有 `exitStatus`/`timingLabelParts`/`endTimeOverride`），因此「返回值决定退出码」在本版本不成立。但我没有穷尽搜索是否存在「读 `commandResult.exitStatus` 再转成退出码」的隐藏路径（例如某个命令自己在 `finally` 里判断）；若要下定论需要 grep 全部 `exitStatus` 使用点，本篇未做。
6. **`package:args` 内部的分发细节**：`CommandRunner.run` 如何从 `parse` 结果取出 command、在无命令时是否 `printUsage` 后退 64、未知命令的 `Could not find a command named` 具体由哪一行抛，我只有 [`packages/flutter_tools/test/commands.shard/permeable/script_test.dart:35`](../../../flutter/packages/flutter_tools/test/commands.shard/permeable/script_test.dart#L35) 这条断言「`flutter !` 退出 64 且 stderr 含该消息」作为行为证据；args 2.7.0 源码不在本树（无 `.dart_tool`、无 pub cache），故未逐行核对。
