---
doc_id: FLOW-03
title: 编译、热重载与 Attach
owner: flow-hotreload
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "flutter_tools 侧的热重载会话：RunCommand 选 runner、ResidentRunner/HotRunner 生命周期、attach 差异"
  - "VM Service 连接与 tool 侧注册的 reloadSources/hotRestart/compileExpression 服务"
  - "DevFS 增量同步（stat 时间戳判脏、dirtyEntries、HTTP PUT 上传、asset 逐出）"
  - "ResidentCompiler 与 frontend_server 的 recompile 行协议（incremental 标志、产物体）"
  - "引擎侧 service protocol 端点集合与 Dart_LoadLibraryFromKernel 边界；框架侧 reassemble 传播到首帧"
scope_out:
  - "首次冷启动构建（归 FLOW-02），AOT/gen_snapshot 内部"
  - "DDS/DevTools 前端功能与 debugger 协议细节"
  - "Dart VM 内部真实的 isolate reload 实现（Dart SDK 源码不在本树，见 unverifiable）"
  - "一帧的完整渲染流水线细节（只到 drawFrame 入口，归 FLOW-05/FLOW-06）"
entry_anchor: "HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958"
exit_anchor:  "RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-CMD-TO-HOTRELOAD"
    from: "RunCommand.runCommand 完成参数解析与设备选择，把调试会话交给 ResidentRunner 持有"
    to:   "HotRunner @ packages/flutter_tools/lib/src/run_hot.dart:66"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BUILD-TO-HOTRELOAD"
    from: "首次构建产出 kernel + assets 并部署到设备，进程存活进入重载阶段"
    to:   "HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958"
unverifiable:
  - "真实热重载耗时（本树无 bin/cache、无引擎 out/，不可运行 flutter run）"
  - "Dart VM 内部 isolate reload 的真实实现：Dart SDK 由 DEPS 拉取（DEPS:58 dart_revision=b79f78a71ef8dd6adabeb30e1d820ea6d339ed06），engine/src/flutter/third_party/dart 在本树不存在且 0 个跟踪文件"
  - "Dart_ReloadSources / Dart_ReloadKernel 的调用点：引擎 C++ 侧全树 grep 'ReloadSources'/'ReloadKernel' 无命中，这两个 API 只能由 Dart SDK 自己（dart_tools_api.h 的实现方）承载"
  - "reassemble 后实际入屏效果与首帧时长"
  - "Skia/Impeller 在 reassemble 期间的光栅缓存复用行为"
open_questions:
  - "reloadSources 服务名在 tool 侧注册（vmservice.dart:205），引擎侧端点集合（service_protocol.cc:50）不含它；IDE 直接对 app 发 reloadSources 时究竟由谁应答，需在真机用 --verbose 抓 VM service 流量确认"
  - "Dart_ReloadSources 是 VM 内建 RPC 还是需 embedder 注册，取决于 Dart SDK 的 runtime/vm/service 实现，本树不可见"
  - "热重载期间热恢复（reassemble）与 Timer/Animation 触发的 build 之间存在时序竞争（Element.reassemble 文档已承认），实际竞态窗口无法在本树度量"
  - "DevFS 仅基于 mtime 判脏，mtime 精度问题在 Windows 用秒级截断规避（run_hot.dart:1483），但 NFS/容器 overlay 下的时钟回拨是否会造成漏判未验证"
---

# FLOW-03 编译、热重载与 Attach

> 源码根：`/home/edwin/SourceCode/flutter`　版本：`3.33.0-0.0.pre-8984-gb83ab5fcd42`（HEAD `b83ab5fcd42`）
> 本文所有行号均为本修订版 `grep -n` 实测，并由 `docs/verify_anchors.py` 机械校验。

## 1. 一句话总览

改一行 Dart 代码后，`flutter_tools` 用 **mtime 扫描**发现脏文件，把文件名列表喂给常驻的 **frontend_server** 做**增量 kernel 编译**，把产出的 `.dill` 和资源用 **HTTP PUT** 推到设备上的 DevFS 目录；随后通过 **VM Service** 让目标 isolate 用 `rootLibUri` 指向新 dill 做 **reload**（新代码进 VM，但**不重跑 `main`、不销毁 `State`**），再调 `ext.flutter.reassemble` 让框架**强制重跑 build/layout/paint**，最终由 `RendererBinding.drawFrame` 推出新帧。**attach 与 run 的唯一本质差别是：进程不是它启动的，它跳过 `startApp`、只接管已有的 VM Service 并补一次全量 dill。**

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant Dev as 开发者/编辑器
    participant Tool as flutter_tools (HotRunner)
    participant FS as 本地工程文件
    participant FES as frontend_server (常驻子进程)
    participant DevFS as DevFS (设备侧目录)
    participant VM as Dart VM / 目标 isolate
    participant FW as Flutter 框架 (binding)

    Dev->>FS: 保存 main.dart（mtime 变化）
    Note over Tool: 用户按 r → TerminalHandler → restart()<br/>run_hot.dart:1933 / :773
    Tool->>Tool: _reloadSources() 入口<br/>run_hot.dart:958
    Tool->>Tool: getFlutterViews() 校验 uiIsolate 非空<br/>run_hot.dart:962-970

    rect rgb(235,245,255)
    Note over Tool,FS: 阶段一：判脏（ProjectFileInvalidator）
    Tool->>FS: 对 devFS.sources 逐个 statSync()<br/>run_hot.dart:1486 / :1509
    FS-->>Tool: invalidatedFiles（mtime > lastCompiled）
    end

    rect rgb(240,255,240)
    Note over Tool,FES: 阶段二：增量编译（ResidentCompiler）
    Tool->>DevFS: DevFS.update() 传入 invalidatedFiles<br/>devfs.dart:580
    DevFS->>FES: 写 stdin: recompile <mainUri> <inputKey> + 脏文件名<br/>compile.dart:939
    FES-->>DevFS: stdout 回 CompilerOutput（outputFilename=dill）
    end

    rect rgb(255,250,235)
    Note over Tool,DevFS: 阶段三：同步到设备
    DevFS->>DevFS: dirtyEntries[entryUri] = dill 内容<br/>devfs.dart:686
    DevFS->>DevFS: HTTP PUT（dev_fs_name / dev_fs_uri_b64 头）<br/>devfs.dart:327
    Note over DevFS: 资源变更走 updateBundle + assetPathsToEvict<br/>devfs.dart:721 / run_hot.dart:1026
    end

    rect rgb(255,240,245)
    Note over Tool,VM: 阶段四：RPC 触发 isolate reload
    Tool->>VM: vmService.service.reloadSources(isolateId, rootLibUri)<br/>run_hot.dart:1261
    VM-->>Tool: ReloadReport（success/notices）
    Tool->>Tool: validateReloadReport()<br/>run_hot.dart:748
    Note over Tool: 失败 → reject + resetLastCompiled，提示 hot restart<br/>run_hot.dart:1589
    end

    rect rgb(245,240,255)
    Note over Tool,FW: 阶段五：reassemble
    Tool->>FW: ext.flutter.reassemble（flutterReassemble）<br/>run_hot.dart:1326 / vmservice.dart:693
    FW->>FW: reassembleApplication → lockEvents(performReassemble)<br/>foundation/binding.dart:855
    FW->>FW: BuildOwner.reassemble(rootElement)<br/>widgets/binding.dart:1754
    FW->>FW: Element.reassemble 递归 markNeedsBuild<br/>framework.dart:3789
    FW->>FW: RenderView.reassemble 递归 markNeedsLayout/Paint<br/>rendering/object.dart:2013
    FW->>FW: scheduleWarmUpFrame()<br/>scheduler/binding.dart:1040
    end

    rect rgb(240,240,240)
    Note over FW: 阶段六：新帧
    FW->>FW: drawFrame: flushLayout/flushPaint<br/>rendering/binding.dart:701
    FW->>FW: compositeFrame() → 上交 GPU
    end
    FW-->>Dev: 界面已刷新，State 保持
```

## 3. 分阶段正文

### 3.1 阶段零：谁来跑热重载 —— `RunCommand` 的 runner 选择

**做什么**：`flutter run` 在 `runCommand` 里决定本次会话是「可热重载（HotRunner）」还是「一次性跑完（ColdRunner）」，或者走 web。判据是**构建模式 + 两个开关**，而不是设备类型。

- 判据一，模式必须是 debug：`shouldUseHotMode` 里 `return buildInfo.isDebug && shouldUseHotMode;`，且 `shouldUseHotMode = hotArg && !traceStartup`。也就是说 **release/profile 永远不热重载**，`--trace-startup` 也会强制关掉热模式（因为 trace 需要一次性确定性启动）。
- 判据二，`--hot` 默认值即 `kHotReloadDefault = true`，所以普通 `flutter run` 在 debug 下**默认就是热重载**。
- 选型三分支：`hotMode && !webMode` → `HotRunner`；否则 `webMode` → `_webRunnerFactory!.createWebRunner`；其余 → `ColdRunner`。

**关键锚点**：
- [`shouldUseHotMode @ packages/flutter_tools/lib/src/commands/run.dart:592`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L592)
- [`kHotReloadDefault @ packages/flutter_tools/lib/src/run_hot.dart:57`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L57)
- [`hotMode @ packages/flutter_tools/lib/src/commands/run.dart:782`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L782)
- [`createRunner @ packages/flutter_tools/lib/src/commands/run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675)
- [`HotRunner @ packages/flutter_tools/lib/src/commands/run.dart:690`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L690)（构造点，即 H-CMD-TO-HOTRELOAD）
- [`ColdRunner @ packages/flutter_tools/lib/src/commands/run.dart:727`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L727)
- [`canHotReload @ packages/flutter_tools/lib/src/resident_runner.dart:636`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L636)（`HotRunner` 返回 `hotMode`，`ColdRunner` 硬编码 `false`）

**为什么这么设计**：热重载的物理前提是「设备上跑的是 **JIT kernel**，且 VM Service 可达」。AOT（release/profile）里代码已编译成机器码，没有可替换的 kernel，isolate 也没有 reload 能力，所以模式判据放在最前面是最省的短路。`--trace-startup` 互斥同理：trace 要求启动路径可复现，而热重载会插入一次 reassemble。

**常见误解**：
- ❌「`--profile` 下按 r 能热重载」。不能，`canHotReload` 为 false，`TerminalHandler` 的 `case 'r'` 会直接 `return false` 忽略按键。
- ❌「`ColdRunner` 是给 release 用的，所以它包含 AOT 编译」。它不是编译路径，只是「启动后不驻留、不提供 reload」的 runner；编译早已由 FLOW-02 的构建流水线完成。
- ❌「`--fast-start` 能加速热重载」。该 flag 已在本树中**被整体移除**（见 3.9），`fastStart` 字段与 `supportsFastStart` 都不存在了。

### 3.2 阶段一：判脏 —— DevFS 凭什么判断一个文件"没变"

**做什么**：`ProjectFileInvalidator.findInvalidated` 拿到「上一步编译产出的依赖文件全集」`devFS.sources`，对每个文件做一次 `stat`，把 **mtime 晚于 `lastCompiled`** 的文件收进 `invalidatedFiles`。只做时间戳比较，**不做内容哈希**。

- `lastCompiled` 的推进点很关键：**只有编译成功才推进**。`DevFS.update` 里 `if (compilerOutput == null || compilerOutput.errorCount > 0) return UpdateFSReport();` 提前返回，后面才 `_previousCompiled = lastCompiled; lastCompiled = candidateCompileTime;`。所以编译失败时不会「吃掉」这次修改。
- 双时间戳设计：`_previousCompiled` 保存上一轮，`resetLastCompiled()` 把 `lastCompiled` 回退到 `_previousCompiled`。这是专门给「VM 拒绝了本次 reload」准备的 —— 让同一批文件在下次 reload 时**仍被判定为脏**，否则增量 dill 已被接受、文件却「看起来没变」，用户会陷入改不动代码的死局。
- Windows 秒级截断：`FileStat.modified` 在 Windows 上经 `GetFileAttributesExW` 只有秒精度，而 `lastCompiled` 是毫秒精度，直接比会漏判。代码把 `lastCompiled` 向下截断到秒，并把比较从 `isAfter` 放宽成 `!isBefore`（即 `>=`）。
- 顺带补一个「隐式输入」：`.dart_tool/package_config.json` 不在 `sources` 里（它不参与 kernel 编译），所以单独 stat 一次并加入脏列表。
- `asyncScanning` 只是把串行 stat 换成 `Pool(8)` 并发（注释说明 8 是经验值，避免打满 fd），**判据完全不变**。

**关键锚点**：
- [`findInvalidated @ packages/flutter_tools/lib/src/run_hot.dart:1455`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1455)
- [`isInvalidated @ packages/flutter_tools/lib/src/run_hot.dart:1486`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1486)
- [`lastCompiled @ packages/flutter_tools/lib/src/devfs.dart:672-673`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L672-L673)
- [`sources @ packages/flutter_tools/lib/src/devfs.dart:675`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L675)
- [`resetLastCompiled @ packages/flutter_tools/lib/src/devfs.dart:569`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L569)
- [`_previousCompiled @ packages/flutter_tools/lib/src/devfs.dart:672`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L672)

**为什么这么设计**：热重载的延迟预算通常在亚秒级，而一个中等工程 `sources` 有几千个文件。**全量哈希几千个文件是几十毫秒到几百毫秒的开销**，stat 只要几毫秒 —— 这是纯性能取舍，代价是「内容变了但 mtime 没变」时漏判（Git checkout 保留 mtime、`touch -d` 回拨时间等场景）。

**常见误解**：
- ❌「DevFS 用 MD5/hash 判断文件变没变」。在 FLOW-03 这条链路上**没有哈希**。要注意别和 FLOW-02 的 `build_system` 混了：那边 `FileStoreStrategy.hash` 是真按内容哈希做增量，两套机制**完全独立**。
- ❌「`_scanBundle` 是 DevFS 的扫描函数」。本树**没有** `_scanBundle` 这个方法名，资源侧是 `DevFS.updateBundle` 配合 `AssetBundle.needsBuild`。
- ❌「`lastCompiled` 每次 reload 都推进」。编译失败或 reload 被拒时不推进（甚至回退），否则会漏掉用户的修复。

### 3.3 阶段二：增量编译 —— frontend_server 的 `recompile` 行协议

**做什么**：`ResidentCompiler` 不是一个函数，而是**一个常驻子进程 + 一套 stdin/stdout 行协议**。首次编译时 `_compile` 用 `--incremental` 拉起 frontend_server 并写 `compile <scriptUri>`；后续每次热重载走 `_recompile`，写 `recompile <mainUri> <inputKey>`，随后**逐行写脏文件 URI**，最后再写一次 `<inputKey>` 作为结束哨兵。frontend_server 在 stdout 上回一段结构化输出，由 `StdoutHandler` 解析成 `CompilerOutput`。

- **串行化**：`_handleCompilationRequest` 用 `_compilationQueue` 保证「一次只有一个编译请求在飞」（"This effectively enforces one compilation request at a time"）。多个设备/多次连按 r 不会交错污染协议。
- **增量基线**：`recompile` 默认是增量的（相对上一次被 `accept` 的 dill）；`recompile-restart` 与 `initializeFromDill`/`--initialize-from-dill` 用于热重启和 attach 的首次全量，把已有 dill 当初始状态。
- **accept/reject 握手**：编译成功只是「产出待定」。tool 要等 VM 真的接受了这次 reload 才 `accept`（`_compileRequestNeedsConfirmation` 复位），失败则 `reject`，frontend_server 丢弃这份增量、下一次重新基于旧基线编译。attach 路径因为「VM 已接受 kernel、不会有 reload report」，所以显式补一次 `accept()`。
- **热重启的 reset**：`resetCompiler` 为 true 时先 `generator.reset()`（写 `reset` 行），让 frontend_server 丢掉增量状态、重新全量编译。

**关键锚点**：
- [`ResidentCompiler @ packages/flutter_tools/lib/src/compile.dart:664`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L664)
- [`DefaultResidentCompiler @ packages/flutter_tools/lib/src/compile.dart:761`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L761)
- [`recompile @ packages/flutter_tools/lib/src/compile.dart:857`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L857)
- [`_recompile @ packages/flutter_tools/lib/src/compile.dart:897`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L897)
- [`_compile @ packages/flutter_tools/lib/src/compile.dart:980`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L980)
- [`--incremental @ packages/flutter_tools/lib/src/compile.dart:1001`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1001)
- [`--initialize-from-dill @ packages/flutter_tools/lib/src/compile.dart:1022`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1022)
- [`accept @ packages/flutter_tools/lib/src/compile.dart:1236`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1236)
- [`reset @ packages/flutter_tools/lib/src/compile.dart:1267`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1267)

**为什么这么设计**：把 frontend_server 做成**长驻进程**是热重载能进亚秒的根本原因 —— 编译一个文件时，SDK 的 core 库、所有依赖库的 kernel 表示都已在进程内存里，不需要重新 parse/resolve。行协议（而非每次新起进程 + 传参）也是同一个动机：进程存活，状态就在。

**常见误解**：
- ❌「产物叫 `app.dill.incremental.dill`」。本树**不存在**这个名字。真实约定是：全量 dill 由 `dillOutputPath` 决定（默认 `app.dill`），而**推给设备**的增量 dill 在设备侧的相对路径恒为 `main.dart.incremental.dill`（`getReloadPath`），热重启时变成 `main.dart.dill` 或 `main.dart.swap.dill`（`_swap` 交替，避免覆盖 VM 正在惰性加载的那份）。
- ❌「每次热重载都重新编译整个 app」。只有 `invalidatedFiles` 里列出的文件及其依赖图受影响部分会被重算。
- ❌「`reject` 等于编译失败」。`reject` 是「编译成功了但 VM 不要这份增量」，语义完全不同。

### 3.4 阶段三：同步到设备 —— DevFS 的 dirtyEntries 与 HTTP PUT

**做什么**：`DevFS.update` 把「要写的内容」收集进 `dirtyEntries: Map<Uri, DevFSContent>`，然后交给 `DevFSWriter` 写到设备。设备侧不是 adb push，而是**通过 VM Service 暴露的 HTTP 端点做 PUT**，请求头带 `dev_fs_name`（文件系统实例名，通常是工程目录 basename）和 base64 的 `dev_fs_uri_b64`（设备侧目标路径）。

- **基础镜像不重传**：`if (!bundleFirstUpload)` 才把编译产物加进 dirtyEntries —— 注释明确写着「Don't send full kernel file that would overwrite what VM already started loading from」。首次上传时 VM 已从 `startApp` 的 kernel 启动，不能再覆盖。
- **并发与重试**：`kMaxInFlight = 3`，注释解释这个保守值是为了绕开 Dart 一个 `request.close()` 不总返回状态码的 bug；`close()` 还带 60s 超时。`_startWrite` 带 `retry: 10`。
- **压缩**：内容走 `contentsAsCompressedStream`（gzip level 1），并主动 `removeAll(acceptEncodingHeader)` 避免重复编码协商。
- **资源（asset）另走一路**：`updateBundle` 收集资源脏项，同时把要失效的路径记进 `assetPathsToEvict` / `shaderPathsToEvict`。reload 之后由 `evictDirtyAssets` 统一向 VM 发逐出请求（字体重载走 `reloadAssetFonts`，shader 走 `ext.ui.gpu.reinitializeShaderLibrary`）。
- **判断"资源要不要重做"是另一套**：`AssetBundle.needsBuild` 比的是 **pubspec 的 mtime** 与上次构建时间，以及 wildcard 目录是否存在。

**关键锚点**：
- [`DevFS @ packages/flutter_tools/lib/src/devfs.dart:427`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L427)
- [`update @ packages/flutter_tools/lib/src/devfs.dart:580`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L580)
- [`updateBundle @ packages/flutter_tools/lib/src/devfs.dart:721`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L721)
- [`DevFSWriter.write @ packages/flutter_tools/lib/src/devfs.dart:266`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L266)
- [`_DevFSHttpWriter @ packages/flutter_tools/lib/src/devfs.dart:269`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L269)
- [`_startWrite @ packages/flutter_tools/lib/src/devfs.dart:327`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L327)
- [`evictDirtyAssets @ packages/flutter_tools/lib/src/resident_runner.dart:1598`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1598)
- [`needsBuild @ packages/flutter_tools/lib/src/asset.dart:280`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L280)

**为什么这么设计**：走 VM Service 的 HTTP 而不是平台通道，是为了**一套实现覆盖 Android/iOS/desktop**（只要有 VM Service 就有 HTTP），并且能复用同一条已认证的连接。只传增量、且先 stat 后 PUT 的顺序也被刻意安排：注释说「先让 bundle 处理与文件 stat 在等待 frontend_server 响应期间并发进行」，把编译延迟藏在 IO 下面。

**常见误解**：
- ❌「DevFS 会删掉设备上已不存在的文件」。本树里 DevFS **没有做文件删除同步**；删除本地文件不会让设备上的旧 dill/资源消失（唯一显式删除是 `_cleanupDevFS` 里整体 `deleteDevFS`）。
- ❌「资源改动必须重启」。资源侧有独立的 dirty/evict 机制，多数资源改动能随 reload 生效；但 `pubspec.yaml` 里**新增**资源条目会触发 `needsBuild` 重做 bundle，这是另一条路径。
- ❌「PUT 是逐文件串行的」。最多 3 个在飞。

### 3.5 阶段四：RPC 让 isolate reload

**做什么**：DevFS 同步成功后，`_reloadDeviceSources` 取 `getVM().isolates` 里的每个 isolate，调 **VM Service 的 `reloadSources`**，关键参数是 `rootLibUri` —— 指向**设备上**刚推上去的 `main.dart.incremental.dill`。这一步是「新代码真正进 VM」的分界点。

- **服务名双向性**：`reloadSources` 是 VM Service 协议里的一个 RPC。`flutter_tools` 自己**也会注册**一个同名服务（`registerServiceCallback` + `registerService(kReloadSourcesServiceName, kFlutterToolAlias)`），目的是让 IDE 连上来时能通过 tool 触发热重载，而不是自己去戳 VM。`typedef ReloadSources` 的注释把这个意图写得很清楚：「Clients like VmService use external 'reloadSources' services, when available, instead of the VM internal one」。
- **结果校验**：`validateReloadReport` 检查 `reloadReport.success`，失败时遍历 `notices` 打印原因，并把每条原因包装成 `ReasonForCancelling`，`toString()` 追加「Try performing a hot restart instead.」。
- **拒绝后的复位**：`_resetDevFSCompileTime` 调 `resetLastCompiled()`，保证这批文件下次仍算脏。
- **致命错误码**：`kIsolateReloadBarred = 1005` 表示「源码里有不可恢复的结构性改动」，tool 把它翻译成「请修复后按 R 重启」。
- **暂停的 isolate 不 reload**：`_defaultReassembleHelper` 先查 pause event，跳过后再重组，避免和 debugger 抢。

**关键锚点**：
- [`_reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)
- [`defaultReloadSourcesHelper @ packages/flutter_tools/lib/src/run_hot.dart:1172`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1172)
- [`_reloadDeviceSources @ packages/flutter_tools/lib/src/run_hot.dart:1252`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1252)
- [`reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:1261`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1261)
- [`rootLibUri @ packages/flutter_tools/lib/src/run_hot.dart:1264`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1264)
- [`validateReloadReport @ packages/flutter_tools/lib/src/run_hot.dart:748`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L748)
- [`kIsolateReloadBarred @ packages/flutter_tools/lib/src/vmservice.dart:42`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L42)
- [`ReasonForCancelling @ packages/flutter_tools/lib/src/run_hot.dart:1582`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1582)
- [`setUpVmService @ packages/flutter_tools/lib/src/vmservice.dart:176`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L176)
- [`connectToVmService @ packages/flutter_tools/lib/src/vmservice.dart:342`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L342)

**为什么这么设计**：把「reload」与「reassemble」拆成**两个独立 RPC**，是因为它们分属两个执行主体：reload 是 VM 的活儿（换代码），reassemble 是框架的活儿（让 widget 树接纳新代码）。拆开之后，IDE 可以在不 reload 的情况下单独触发 reassemble（比如只改调试开关），工具也能判断「reload 成功但 reassemble 超时」这类部分失败。

**常见误解**：
- ❌「reload 会重新执行 `main()`」。不会。这正是热重载与热重启的分界。热重启才走 `_restartFromSources` + 重新跑入口。
- ❌「reload 会重建所有 `State` 对象」。不会，见 3.7 的状态边界。
- ❌「`reloadSources` 由引擎 C++ 注册」。**不是**。见第 5 节 —— 这是个重要更正。

### 3.6 阶段五：reassemble —— 让框架接纳新代码

**做什么**：reload 只换了代码，**没有任何 widget 会主动重建** —— 因为框架并不知道「方法体变了」。`ext.flutter.reassemble` 就是那个显式通知。

1. tool 侧 `flutterReassemble` 发 `ext.flutter.reassemble`（空参数的反向 RPC）。
2. 框架侧该扩展在 `initServiceExtensions` 里注册，回调是 `reassembleApplication`。
3. `reassembleApplication` = `lockEvents(performReassemble)` —— 先**锁住事件队列**（期间指针事件不派发），防止重建到一半被输入打断。
4. `WidgetsBinding.performReassemble` 先给 `WidgetInspectorService` 一次机会，然后 `buildOwner!.reassemble(rootElement!)`。
5. `BuildOwner.reassemble` 断言 root 无父、owner 是自己，然后 `root.reassemble()`。
6. `Element.reassemble` = `markNeedsBuild()` + 递归 `visitChildren(child.reassemble)`。`StatefulElement.reassemble` 的 override 是**先调 `state.reassemble()` 再 `super.reassemble()`**，所以每个 `State.reassemble()` 都会被调到。
7. `RendererBinding.performReassemble` 遍历 `renderViews` 调 `renderView.reassemble()`；`RenderObject.reassemble` 同时 `markNeedsLayout` + `markNeedsCompositingBitsUpdate` + `markNeedsPaint` + `markNeedsSemanticsUpdate`，并递归子节点。
8. 最后 `scheduleWarmUpFrame()`，并 `await endOfFrame` —— 让 tool 的 RPC 在**新帧出来之后**才返回，这样「reload 完成」的语义包含了一次可见刷新。

**关键锚点**：
- [`flutterReassemble @ packages/flutter_tools/lib/src/vmservice.dart:693`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L693)
- [`_defaultReassembleHelper @ packages/flutter_tools/lib/src/run_hot.dart:1290`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1290)
- [`flutterReassemble @ packages/flutter_tools/lib/src/run_hot.dart:1326`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1326)（tool 侧调用点）
- [`reassembleApplication @ packages/flutter/lib/src/foundation/binding.dart:855`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L855)
- [`lockEvents @ packages/flutter/lib/src/foundation/binding.dart:797`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L797)
- [`performReassemble @ packages/flutter/lib/src/foundation/binding.dart:871`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L871)
- [`initServiceExtensions @ packages/flutter/lib/src/foundation/binding.dart:596`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L596)
- [`FoundationServiceExtensions.reassemble @ packages/flutter/lib/src/foundation/binding.dart:601`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L601)
- [`performReassemble @ packages/flutter/lib/src/widgets/binding.dart:1747`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1747)
- [`BuildOwner.reassemble @ packages/flutter/lib/src/widgets/framework.dart:3488`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3488)
- [`Element.reassemble @ packages/flutter/lib/src/widgets/framework.dart:3789`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3789)
- [`StatefulElement.reassemble @ packages/flutter/lib/src/widgets/framework.dart:5977`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5977)
- [`State.reassemble @ packages/flutter/lib/src/widgets/framework.dart:1055`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1055)
- [`performReassemble @ packages/flutter/lib/src/rendering/binding.dart:715`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L715)
- [`RenderObject.reassemble @ packages/flutter/lib/src/rendering/object.dart:2013`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2013)
- [`scheduleWarmUpFrame @ packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040)

**为什么这么设计**：`markNeedsBuild` 而不是直接 `build()`，是因为 build 必须回到**帧调度**里按 dirty 顺序统一 flush（一次帧内合并，避免 N 次重建触发 N 次 layout）。`markNeedsLayout/Paint` 也是同一思路：只标脏，让 pipeline owner 在帧里统一 flush。**"重建"不是 reassemble 完成的，是下一帧 flush 时完成的。**

**常见误解**：
- ❌「存在 `Element.performReassemble` 这个方法」。**不存在**。`performReassemble` 只出现在 binding 层；Element 层的方法是 `reassemble()`。
- ❌「reassemble 直接触发 build」。它只 `markNeedsBuild`；真正的 build 在 `drawFrame` 的 `flushLayout`→`buildScope` 流程里。
- ❌「`State.reassemble` 是给用户重启逻辑用的」。文档明确说它「should rerun any initialization logic that depends on global state」，典型用法是重新 resolve 图片（`_ImageState.reassemble` → `_resolveImage()`），**不是**恢复业务状态。

### 3.7 阶段六：新帧 —— 回到 `RendererBinding.drawFrame`

reassemble 里 `scheduleWarmUpFrame()` 会用一个 warm-up 帧把「prepare 阶段的活」提前做掉：`platform_dispatcher.dart` 里用两个 `Timer.run` 分别跑 `beginFrame` 与 `drawFrame`（注释：用 timer 是为了让 microtask 在两者之间 flush），drawFrame 完再 `_endWarmUpFrame()`（native 侧 `PlatformConfigurationNativeApi::EndWarmUpFrame`）。

之后常规帧进入 `RendererBinding.drawFrame`：

```
rootPipelineOwner.flushLayout();
rootPipelineOwner.flushCompositingBits();
rootPipelineOwner.flushPaint();
→ renderView.compositeFrame()   // 上交 GPU
→ rootPipelineOwner.flushSemantics();
```

**重载后的首帧回到 [`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)**，这一条只作普通引用（不在冻结 anchor 表内）。因为 reassemble 已把整棵 RenderObject 树标了 needsLayout/needsPaint，这次 flush 必然是**全量重算**，而不是增量 —— 这也是热重载后第一帧明显偏「贵」的原因。

**关键锚点**：
- [`drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)
- [`scheduleWarmUpFrame @ packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040)
- [`scheduleWarmUpFrame @ engine/src/flutter/lib/ui/platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926)
- [`EndWarmUpFrame @ engine/src/flutter/lib/ui/window/platform_configuration.cc:715`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L715)

### 3.8 「状态保住」的边界在哪

这是热重载最容易被误解的部分。**保住的不是"状态整体"，而是"挂在 Element 上的 State 对象实例"。**

**会保住（同一实例原地复用）**：
- 所有 `State` 对象及其字段（`StatefulElement._state` 不变，`_firstBuild`/`initState` 不会被再调）。
- `Element` 树本身（除非 widget 类型/位置变了导致 `canUpdate` 失败、Element 被替换）。
- `RenderObject` 及其布局缓存字段（但布局结果会被重算）。
- `GlobalKey` 持有的 State。
- `InheritedWidget` 及其 `dependents` 注册关系。

**不会被保住 / 会被重建**：
- **顶层 `main()` 不会重跑**，所以 `main` 里创建的东西（比如 `runApp` 之外的自定义全局初始化）不会重新执行。
- **`initState`/`initState` 里的初始化不会重跑** —— 这是「状态保住」的直接后果，也可能是"改了初始化逻辑却不生效"的坑。
- **`build` 一定会重跑**（至少一次）：reassemble 保证了「once reassemble is called, build will be called after it at least once」。
- **`const` 与静态字段**：静态/全局变量的**初始值**不会重跑（除非类被重新加载），所以静态状态可能"卡在旧值"。
- **闭包持有的旧代码**：这是 binding 文档强调必须 `performReassemble` 的原因 —— 绑定层要重新注册持有闭包的东西，否则闭包还指向旧代码。`State.reassemble` 存在的意义之一就是让用户重新 resolve 这类东西。
- **图片缓存**：会被 flush，然后由 `_ImageState.reassemble` 重新 resolve。
- **结构性改动**：增删字段、改继承、改泛型等会让 VM 判定 `reload-barred`（1005），此时**整个 reload 被拒**，什么都没换成，需要 hot restart。
- **`main` 入口与 `pubspec` 的改动**：见下节。

**边界的一句话总结**：热重载保住的是**「对象图」**，丢掉的是**「构造/初始化过程的副作用」**。凡是「只在启动时执行一次」的逻辑，热重载后都不会重跑。

**关键锚点**：
- [`State.reassemble @ packages/flutter/lib/src/widgets/framework.dart:1055`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L1055)
- [`Element.reassemble @ packages/flutter/lib/src/widgets/framework.dart:3789`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3789)
- [`canUpdate @ packages/flutter/lib/src/widgets/framework.dart:384`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L384)
- [`updateChild @ packages/flutter/lib/src/widgets/framework.dart:4017`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L4017)
- [`_ImageState.reassemble @ packages/flutter/lib/src/widgets/image.dart:1257`](../../../flutter/packages/flutter/lib/src/widgets/image.dart#L1257)（其内 `_resolveImage()` 在 :1258）

### 3.9 为什么热重载不支持改 `main` 入口 / 改 `pubspec`

这不是「没实现」，而是**架构上被排除**，代码里有三处直接依据：

**（1）入口不变是被硬编码的假设**。`DevFS.update` 调 `recompile` 时写死 `checkDartPluginRegistry: true, // The entry point is assumed not to have changed.` —— 注释就是证据：整个增量编译链路**假设入口文件不变**，只有 `dart_plugin_registrant` 这一个附加 source 可能变。reload 用的 `rootLibUri` 也始终指向同一份 `main.dart.incremental.dill`。

**（2）入口文件消失会被显式警告**。`_updateDevFS` 里检查 `entrypointFile.existsSync()`，不存在就打印「The entrypoint file (i.e. the file with main()) ... cannot be found. Moving or renaming this file will prevent changes to its contents from being discovered during hot reload/restart until flutter is restarted」—— 说明工具的设计里**没有"换入口"这条路径**，只能重启。

**（3）`pubspec` 不属于 kernel 增量输入**。kernel 编译的输入是 `.dart` 源码 + `package_config.json`，`pubspec.yaml` 只是 `AssetBundle` 的 manifest（`defaultManifestPath = 'pubspec.yaml'`）。改 `pubspec` 的依赖会影响 `package_config.json`，而后者虽然被 `findInvalidated` 单独 stat 并加入脏列表，但**它不参与 kernel 编译**（注释原话："We need to check the .dart_tool/package_config.json file too since it is not used in compilation"）。真要生效必须重新 `pub get` + 重新构建，而 `pub get` 是命令生命周期里的事（`shouldRunPub`），发生在 `run` 启动之前，热重载期间不会重跑。若 `pubspec` 改了依赖但没 `pub get`，asset 侧会直接 `throwToolExit('Could not locate package:$packageName. Try running \`flutter pub get\`.')`。

**（4）`--fast-start` 已彻底移除**。任务书里提到要看它，但本树已经没有：commit `33edd494217`（2025-09-02，"Remove support for experimental `--fast-start` feature"）删掉了 `run.dart` 的 flag、`DebuggingOptions.fastStart`、`Device.supportsFastStart` 与 `run_hot.dart` 里的相关分支。现在 daemon 协议里 `'fastStart': false` 仍作为**兼容占位**保留。

**关键锚点**：
- [`checkDartPluginRegistry @ packages/flutter_tools/lib/src/devfs.dart:624`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L624)
- [`entrypointFile @ packages/flutter_tools/lib/src/run_hot.dart:516`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L516)
- [`packageFile @ packages/flutter_tools/lib/src/run_hot.dart:1527`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1527)
- [`defaultManifestPath @ packages/flutter_tools/lib/src/asset.dart:104`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L104)
- [`needsBuild @ packages/flutter_tools/lib/src/asset.dart:280`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L280)
- [`shouldRunPub @ packages/flutter_tools/lib/src/commands/run.dart:583`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L583)

**常见误解**：
- ❌「改 `pubspec` 只要按 R 就行」。热重启也是复用同一进程的 frontend_server 状态，`pub get` 依旧不会跑；要靠 `flutter pub get` 或重新 `flutter run`。
- ❌「改 `main` 里的代码不影响热重载」。改 `main` 的**函数体**是能热重载的（它是普通函数）；不能的是**换入口文件本身**（路径/文件名），以及指望 `main()` 被重新执行。

### 3.10 attach 与 run 的差异

**做什么**：`flutter attach` 接管一个**已经在跑**的应用，不负责启动它。

- 不启动进程：`_attach` 里**没有 `startApp`**，第一步是 `_discoverVmService` 找到已存在的 VM Service URI，再据此建 `FlutterDevice`。
- 全量首次 dill：`runner.attach(appStartedCompleter:)` → `HotRunner.attach`（:246）→ `_attach`，其中 `needsFullRestart` **默认 true**。`_attach` 里第一次 `_updateDevFS(fullRestart: needsFullRestart)` 因此走全量编译（`resetCompiler` 让 frontend_server 重新出全量 dill），因为 tool 完全不知道设备上那份 kernel 是什么状态。
- VM 已接受 kernel → 补 `accept()`：`_attach` 里明确注释「VM must have accepted the kernel binary, there will be no reload report, so we let incremental compiler know that source code was accepted」，随后对每个 device 调 `generator!.accept()`。
- 需要全量 dock：attach 后 `_calculateTargetPlatform()` + `devFS.setAssetDirectory`（走 `confirmAssetDirectory`），把 asset 目录指到 tool 侧构建产物。
- `--no-hot` 与 release/profile：`attach.dart` 的工厂是 `buildInfo.isDebug ? _hotRunnerFactory.build(...) : ColdRunner(...)`，非 debug 也给 ColdRunner（只能看日志/断开，没有 reload）。
- 会话退出语义：`attach` 里 `stopAppDuringCleanup = false`（run 路径不动它），所以 detach 时**不会杀掉应用**。

**关键锚点**：
- [`AttachCommand @ packages/flutter_tools/lib/src/commands/attach.dart:68`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L68)
- [`_attach @ packages/flutter_tools/lib/src/commands/attach.dart:279`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L279)
- [`runner.attach @ packages/flutter_tools/lib/src/commands/attach.dart:306`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L306)
- [`_discoverVmServiceAndCreateResidentRunner @ packages/flutter_tools/lib/src/commands/attach.dart:367`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L367)
- [`HotRunnerFactory.build @ packages/flutter_tools/lib/src/commands/attach.dart:400`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L400)
- [`_discoverVmService @ packages/flutter_tools/lib/src/commands/attach.dart:433`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L433)
- [`HotRunnerFactory @ packages/flutter_tools/lib/src/commands/attach.dart:504`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L504)
- [`HotRunner.attach @ packages/flutter_tools/lib/src/run_hot.dart:246`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L246)
- [`HotRunner._attach @ packages/flutter_tools/lib/src/run_hot.dart:259`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L259)
- [`ResidentRunner.attach @ packages/flutter_tools/lib/src/resident_runner.dart:1205`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1205)
- [`accept @ packages/flutter_tools/lib/src/run_hot.dart:322`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L322)
- [`stopAppDuringCleanup @ packages/flutter_tools/lib/src/run_hot.dart:251`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L251)

**为什么这么设计**：`run` 与 `attach` 共享**全部**热重载逻辑（`_reloadSources` 是同一个方法），只在「谁来启动进程、首次 dill 是全量还是增量」上有差别。所以 `needsFullRestart` 这个参数是整条差异的核心开关：run 首次构建已产出 dill，故传 `false`；attach 什么都不知道，故默认 `true`。

**常见误解**：
- ❌「attach 会重启应用」。不会，它连 `startApp` 都没调。
- ❌「attach 后首次 reload 是增量的」。首次是**全量**（`needsFullRestart: true`），之后才转增量。
- ❌「attach 退出等于关掉应用」。`stopAppDuringCleanup = false`，detach 后应用继续跑。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 1 | `shouldUseHotMode` | [`packages/flutter_tools/lib/src/commands/run.dart:592`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L592) | debug + --hot + 非 trace-startup 才热重载 |
| 2 | `createRunner` | [`packages/flutter_tools/lib/src/commands/run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675) | HotRunner/WebRunner/ColdRunner 三分支 |
| 3 | `HotRunner` | [`packages/flutter_tools/lib/src/commands/run.dart:690`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L690) | run 侧构造点（H-CMD-TO-HOTRELOAD） |
| 4 | `ColdRunner` | [`packages/flutter_tools/lib/src/commands/run.dart:727`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L727) | 非热路径 runner |
| 5 | `HotRunner` | [`packages/flutter_tools/lib/src/run_hot.dart:66`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L66) | class 声明，热重载会话主体 |
| 6 | `HotRunner.attach` | [`packages/flutter_tools/lib/src/run_hot.dart:246`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L246) | 接管已有进程的入口 |
| 7 | `HotRunner._attach` | [`packages/flutter_tools/lib/src/run_hot.dart:259`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L259) | 连接 + DevFS 初始化 + 首次同步 |
| 8 | `HotRunner.run` | [`packages/flutter_tools/lib/src/run_hot.dart:372`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L372) | 启动 + 首次编译（run 专用） |
| 9 | `_initDevFS` | [`packages/flutter_tools/lib/src/run_hot.dart:472`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L472) | 每个 device 建 DevFS |
| 10 | `_updateDevFS` | [`packages/flutter_tools/lib/src/run_hot.dart:480`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L480) | 判脏 + asset + update 的编排 |
| 11 | `_reloadSources` | [`packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958) | 全流程主函数（entry anchor / H-BUILD-TO-HOTRELOAD） |
| 12 | `_reloadSourcesService` | [`packages/flutter_tools/lib/src/run_hot.dart:179`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L179) | tool 侧同名服务的回调 |
| 13 | `defaultReloadSourcesHelper` | [`packages/flutter_tools/lib/src/run_hot.dart:1172`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1172) | 逐 device 发 reload 并校验报告 |
| 14 | `_reloadDeviceSources` | [`packages/flutter_tools/lib/src/run_hot.dart:1252`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1252) | 取 isolates 并构造 reload 调用 |
| 15 | `_defaultReassembleHelper` | [`packages/flutter_tools/lib/src/run_hot.dart:1290`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1290) | 跳过暂停 isolate，发 reassemble |
| 16 | `validateReloadReport` | [`packages/flutter_tools/lib/src/run_hot.dart:748`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L748) | success + notices 判定 |
| 17 | `ReasonForCancelling` | [`packages/flutter_tools/lib/src/run_hot.dart:1582`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1582) | 追加「Try performing a hot restart instead.」 |
| 18 | `ProjectFileInvalidator` | [`packages/flutter_tools/lib/src/run_hot.dart:1433`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1433) | 判脏器 |
| 19 | `findInvalidated` | [`packages/flutter_tools/lib/src/run_hot.dart:1455`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1455) | stat 扫描 + package_config 补检 |
| 20 | `connectToVmService` | [`packages/flutter_tools/lib/src/vmservice.dart:342`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L342) | 建 WS 连接并注册 tool 服务 |
| 21 | `setUpVmService` | [`packages/flutter_tools/lib/src/vmservice.dart:176`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L176) | 注册 reloadSources/hotRestart 等回调 |
| 22 | `kReloadSourcesServiceName` | [`packages/flutter_tools/lib/src/vmservice.dart:35`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L35) | 服务名字面量 'reloadSources' |
| 23 | `flutterReassemble` | [`packages/flutter_tools/lib/src/vmservice.dart:693`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L693) | 发 ext.flutter.reassemble |
| 24 | `kIsolateReloadBarred` | [`packages/flutter_tools/lib/src/vmservice.dart:42`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L42) | 错误码 1005，需 hot restart |
| 25 | `ResidentRunner` | [`packages/flutter_tools/lib/src/resident_runner.dart:986`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L986) | 抽象基类，热/冷共享 |
| 26 | `ResidentRunner.attach` | [`packages/flutter_tools/lib/src/resident_runner.dart:1205`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1205) | needsFullRestart 语义声明处 |
| 27 | `getReloadPath` | [`packages/flutter_tools/lib/src/resident_runner.dart:1127`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1127) | 产出 main.dart.incremental.dill |
| 28 | `evictDirtyAssets` | [`packages/flutter_tools/lib/src/resident_runner.dart:1598`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1598) | reload 后逐出脏 asset/shader |
| 29 | `TerminalHandler` | [`packages/flutter_tools/lib/src/resident_runner.dart:1733`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1733) | r/R 按键路由 |
| 30 | `runHot` | [`packages/flutter_tools/lib/src/resident_runner.dart:411`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L411) | device 侧启动 + 建 DevFSWriter |
| 31 | `DevFS` | [`packages/flutter_tools/lib/src/devfs.dart:427`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L427) | 设备侧虚拟文件系统 |
| 32 | `DevFS.update` | [`packages/flutter_tools/lib/src/devfs.dart:580`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L580) | 编译 + 打包 dirtyEntries + 上传 |
| 33 | `DevFS.updateBundle` | [`packages/flutter_tools/lib/src/devfs.dart:721`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L721) | 资源脏项收集与逐出登记 |
| 34 | `_DevFSHttpWriter` | [`packages/flutter_tools/lib/src/devfs.dart:269`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L269) | HTTP PUT 实现 |
| 35 | `_startWrite` | [`packages/flutter_tools/lib/src/devfs.dart:327`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L327) | 带重试与超时的单文件写 |
| 36 | `DevFSFileContent` | [`packages/flutter_tools/lib/src/devfs.dart:56`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L56) | 文件内容包装 + isModified |
| 37 | `resetLastCompiled` | [`packages/flutter_tools/lib/src/devfs.dart:569`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L569) | reload 被拒后回退编译时间 |
| 38 | `ResidentCompiler` | [`packages/flutter_tools/lib/src/compile.dart:664`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L664) | 增量编译接口 |
| 39 | `DefaultResidentCompiler` | [`packages/flutter_tools/lib/src/compile.dart:761`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L761) | frontend_server 常驻进程实现 |
| 40 | `recompile` | [`packages/flutter_tools/lib/src/compile.dart:857`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L857) | 入队一次增量编译请求 |
| 41 | `_recompile` | [`packages/flutter_tools/lib/src/compile.dart:897`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L897) | 写 recompile 行协议 |
| 42 | `_compile` | [`packages/flutter_tools/lib/src/compile.dart:980`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L980) | 首编译，拉进程 + 组装参数 |
| 43 | `accept` | [`packages/flutter_tools/lib/src/compile.dart:1236`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1236) | 确认增量基线推进 |
| 44 | `AssetBundle.needsBuild` | [`packages/flutter_tools/lib/src/asset.dart:280`](../../../flutter/packages/flutter_tools/lib/src/asset.dart#L280) | 比 pubspec mtime 决定是否重做资源 |
| 45 | `_discoverVmServiceAndCreateResidentRunner` | [`packages/flutter_tools/lib/src/commands/attach.dart:367`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L367) | attach 侧选 runner |
| 46 | `HotRunnerFactory` | [`packages/flutter_tools/lib/src/commands/attach.dart:504`](../../../flutter/packages/flutter_tools/lib/src/commands/attach.dart#L504) | attach 用的 HotRunner 工厂 |
| 47 | `reassembleApplication` | [`packages/flutter/lib/src/foundation/binding.dart:855`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L855) | lockEvents(performReassemble) |
| 48 | `performReassemble` | [`packages/flutter/lib/src/foundation/binding.dart:871`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L871) | 基类实现，resetErrorCount |
| 49 | `initServiceExtensions` | [`packages/flutter/lib/src/foundation/binding.dart:596`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L596) | 注册 ext.flutter.reassemble |
| 50 | `BuildOwner.reassemble` | [`packages/flutter/lib/src/widgets/framework.dart:3488`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3488) | 断言后 root.reassemble() |
| 51 | `Element.reassemble` | [`packages/flutter/lib/src/widgets/framework.dart:3789`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L3789) | markNeedsBuild + 递归 |
| 52 | `StatefulElement.reassemble` | [`packages/flutter/lib/src/widgets/framework.dart:5977`](../../../flutter/packages/flutter/lib/src/widgets/framework.dart#L5977) | 先 state.reassemble 再 super |
| 53 | `WidgetsBinding.performReassemble` | [`packages/flutter/lib/src/widgets/binding.dart:1747`](../../../flutter/packages/flutter/lib/src/widgets/binding.dart#L1747) | 调 buildOwner.reassemble |
| 54 | `RendererBinding.performReassemble` | [`packages/flutter/lib/src/rendering/binding.dart:715`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L715) | renderView.reassemble + warmUp |
| 55 | `RendererBinding.drawFrame` | [`packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701) | 重载后首帧（exit anchor） |
| 56 | `RenderObject.reassemble` | [`packages/flutter/lib/src/rendering/object.dart:2013`](../../../flutter/packages/flutter/lib/src/rendering/object.dart#L2013) | markNeedsLayout/Paint/Semantics |
| 57 | `SchedulerBinding.scheduleWarmUpFrame` | [`packages/flutter/lib/src/scheduler/binding.dart:1040`](../../../flutter/packages/flutter/lib/src/scheduler/binding.dart#L1040) | 预热帧 |
| 58 | `PlatformDispatcher.scheduleWarmUpFrame` | [`engine/src/flutter/lib/ui/platform_dispatcher.dart:926`](../../../flutter/engine/src/flutter/lib/ui/platform_dispatcher.dart#L926) | dart:ui 侧 timer 双段执行 |
| 59 | `EndWarmUpFrame` | [`engine/src/flutter/lib/ui/window/platform_configuration.cc:715`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.cc#L715) | native 收尾 |
| 60 | `ServiceProtocol` | [`engine/src/flutter/runtime/service_protocol.cc:49`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L49) | 引擎自有端点集合（不含 reloadSources） |
| 61 | `ToggleHooks` | [`engine/src/flutter/runtime/service_protocol.cc:92`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L92) | Dart_RegisterIsolateServiceRequestCallback |
| 62 | `ServiceProtocol::HandleMessage` | [`engine/src/flutter/runtime/service_protocol.cc:187`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L187) | 分发到 Handler |
| 63 | `Shell::HandleServiceProtocolMessage` | [`engine/src/flutter/shell/common/shell.cc:1999`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1999) | shell 侧查表分发 |
| 64 | `Shell::OnRootIsolateCreated` | [`engine/src/flutter/shell/common/shell.cc:1757`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1757) | 把 Shell 注册为 Handler |
| 65 | `OnServiceProtocolReloadAssetFonts` | [`engine/src/flutter/shell/common/shell.cc:2392`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L2392) | 字体重载（引擎侧真实存在的 hot-reload 端点） |
| 66 | `DartIsolate::LoadKernel` | [`engine/src/flutter/runtime/dart_isolate.cc:731`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L731) | Dart_LoadLibraryFromKernel + FinalizeLoading |
| 67 | `DartIsolate::LoadLibraryFromKernel` | [`engine/src/flutter/runtime/dart_isolate.cc:1538`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L1538) | 延迟加载库的 kernel 入口 |
| 68 | `UpdateAssetManager` | [`engine/src/flutter/shell/common/engine.h:543`](../../../flutter/engine/src/flutter/shell/common/engine.h#L543) | 换 asset manager，注释明说为 hot-reload 新增资源服务 |

> 表中共 68 条锚点，覆盖 flutter_tools(Dart) / 框架(Dart) / 引擎(C++) 三层；全部行号由 `verify_anchors.py` 机械校验通过。

## 5. Dart ↔ C++ 边界 —— 热重载的服务协议落在引擎哪一层

这一节要**更正任务书里的一个前提**。任务书要求「在 `engine/src/flutter/runtime/` 下 grep `ReloadSources`，给出 `reloadSources` service extension 在引擎侧的注册/处理函数」以及 `Dart_ReloadSources`/`Dart_ReloadKernel` 的调用点。实测结论是：

**（A）引擎 C++ 侧没有 `reloadSources` 这个端点，也没有 `ReloadSources`/`ReloadKernel` 这两个符号。**

证据（全部可复现）：
- `grep -rn "ReloadSources\|ReloadKernel" engine/` 全树只命中一个**单元测试名** `SpawningAnIsolateDoesNotReloadKernel`（[`engine/src/flutter/runtime/dart_isolate_unittests.cc:607`](../../../flutter/engine/src/flutter/runtime/dart_isolate_unittests.cc#L607)），不是实现。
- 引擎自有的 service protocol 端点集合是**硬编码枚举**的（[`service_protocol.cc:49`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L49) 的 `endpoints_`）：`_flutter.listViews`、`_flutter.screenshot`、`_flutter.screenshotSkp`、`_flutter.runInView`、`_flutter.flushUIThreadTasks`、`_flutter.setAssetBundlePath`、`_flutter.getDisplayRefreshRate`、`_flutter.getSkSLs`、`_flutter.estimateRasterCacheMemory`、`_flutter.reloadAssetFonts`、`_flutter.getPipelineUsage`。**`reloadSources` 不在其中**，也不带 `ext.`/`_flutter.` 前缀。
- `git log -S "reloadSources" -- engine/src/flutter/` 与 `git log -S "Dart_ReloadSources" -- .` 均**无输出**（本仓库非浅克隆，93,080 个 commit 全在），说明这不是「最近被删掉」，而是从来没有过引擎侧实现。

**（B）那 `reloadSources` 究竟在哪一层？——在 Dart VM 自己的 service 实现里，本树看不到。**

- `reloadSources` 是 **Dart VM Service Protocol** 的标准 RPC（面向 VM，不是 Flutter 引擎的 `_flutter.*` 扩展）。它的实现属于 Dart SDK 的 `runtime/vm/service`，而 Dart SDK 在本树**根本不存在**：
  - `DEPS:318` 把 `engine/src/flutter/third_party/dart` 声明为 `Var('dart_git') + '/sdk.git' + '@' + Var('dart_revision')`，`DEPS:58` 固定 `dart_revision = b79f78a71ef8dd6adabeb30e1d820ea6d339ed06`。
  - `git ls-files engine/src/flutter/third_party/dart | wc -l` = **0**；该目录在磁盘上也不存在。
  - 因此 `Dart_ReloadSources` / `Dart_ReloadKernel` 这两个 `dart_tools_api.h` 里声明的 API，其**实现方（Dart SDK）与调用方（VM service 的 RPC 处理）都在树外**。`dart_tools_api.h` 本身也不在树内（[`runtime/service_protocol.cc:19`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L19) 只是 `#include` 它）。

**（C）引擎在这条链路上真正负责的、成对的锚点。**

不是「处理 reload」，而是**两件别的事**：暴露端点注册机制，以及在 reload 之后**换掉资源**。

| 侧 | 符号 | 位置 | 职责 |
| --- | --- | --- | --- |
| 引擎 | `ServiceProtocol` | [`engine/src/flutter/runtime/service_protocol.cc:49`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L49) | 端点白名单（不含 reloadSources） |
| 引擎 | `ToggleHooks` | [`engine/src/flutter/runtime/service_protocol.cc:92`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L92) | 用 `Dart_RegisterIsolateServiceRequestCallback` 把每个端点挂到 isolate |
| 引擎 | `Shell::HandleServiceProtocolMessage` | [`engine/src/flutter/shell/common/shell.cc:1999`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1999) | 收到消息后查 `service_protocol_handlers_` 并分发 |
| 引擎 | `Shell::OnRootIsolateCreated` | [`engine/src/flutter/shell/common/shell.cc:1757`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L1757) | 把 Shell 自己注册成 Handler |
| 引擎 | `OnServiceProtocolReloadAssetFonts` | [`engine/src/flutter/shell/common/shell.cc:2392`](../../../flutter/engine/src/flutter/shell/common/shell.cc#L2392) | **唯一**与热重载直接相关的引擎端点 |
| 引擎 | `Engine::UpdateAssetManager` | [`engine/src/flutter/shell/common/engine.h:543`](../../../flutter/engine/src/flutter/shell/common/engine.h#L543) | 换 asset manager（注释明说为 hot-reload 新增资源服务） |
| 引擎 | `DartIsolate::LoadKernel` | [`engine/src/flutter/runtime/dart_isolate.cc:731`](../../../flutter/engine/src/flutter/runtime/dart_isolate.cc#L731) | `Dart_LoadLibraryFromKernel` + `Dart_FinalizeLoading`，**只用于启动/重启，不用于 reload** |
| 引擎 | `Engine::Restart` | [`engine/src/flutter/shell/common/engine.cc:203`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L203) | 热重启走的路径（重跑 kernel），与 reload 互斥 |

**（D）对照 Dart 侧**：tool 侧注册同名服务与真正调用 VM 的 RPC，成对出现：

| 方向 | 锚点 |
| --- | --- |
| tool 注册 `reloadSources` 供 IDE 调用 | [`setUpVmService @ packages/flutter_tools/lib/src/vmservice.dart:176`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L176)（`registerServiceCallback`），[`kReloadSourcesServiceName @ packages/flutter_tools/lib/src/vmservice.dart:35`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L35) |
| tool 向 VM 发起 `reloadSources` | [`_reloadDeviceSources @ packages/flutter_tools/lib/src/run_hot.dart:1252`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1252) → [`reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:1261`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1261)（带 `rootLibUri`） |
| tool 发 reassemble 扩展 | [`flutterReassemble @ packages/flutter_tools/lib/src/vmservice.dart:693`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L693) |
| 框架注册 reassemble 扩展 | [`initServiceExtensions @ packages/flutter/lib/src/foundation/binding.dart:596`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L596) |
| 框架执行 reassemble | [`reassembleApplication @ packages/flutter/lib/src/foundation/binding.dart:855`](../../../flutter/packages/flutter/lib/src/foundation/binding.dart#L855) |

**结论一句话**：热重载的服务协议**落在 Dart VM Service 层，不落在 Flutter 引擎 C++ 层**。引擎只提供「端点注册机制 + 资源/字体重载」；代码热替换是 VM 自己的能力。把它说成「引擎的 `ReloadSources` 函数」是错的。

> 旁证：web 引擎因为**没有** Dart VM 的 reload 能力，只能自己实现 `ext.flutter.disassemble` 并在 hot restart 时清理资源（[`engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart:149`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/initialization.dart#L149)）—— 这恰好反证 native 侧的 reload 不在引擎里。另可参考 [`engine/src/flutter/lib/ui/natives.dart:90`](../../../flutter/engine/src/flutter/lib/ui/natives.dart#L90)：引擎确实会用 `developer.registerExtension` 注册自己的 `ext.*` 扩展（`ext.ui.window.scheduleFrame`），但那个列表里没有 `ext.flutter.reassemble` —— 后者由**框架**注册。

## 6. 与其他流程的衔接

### 6.1 `H-CMD-TO-HOTRELOAD`（← FLOW-01，direction: in）

- **from（FLOW-01 交出什么）**：`RunCommand.runCommand` 完成全局选项消费、`getBuildInfo()`、设备选择与 `pub get` 之后，把「目标设备 + 调试选项 + 构建模式」交给 `createRunner`。
- **to（本文接入点）**：[`HotRunner @ packages/flutter_tools/lib/src/run_hot.dart:66`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L66)（实测该行即 `class HotRunner extends ResidentRunner {`）。
- **实测行号**：[`runCommand @ packages/flutter_tools/lib/src/commands/run.dart:769`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L769)；[`createRunner @ packages/flutter_tools/lib/src/commands/run.dart:675`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L675)；构造 `HotRunner` 在 [`packages/flutter_tools/lib/src/commands/run.dart:690`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L690)；随后 `runner.run` 在 [`packages/flutter_tools/lib/src/commands/run.dart:860`](../../../flutter/packages/flutter_tools/lib/src/commands/run.dart#L860)。
- **给 FLOW-01 的边界信息**：热模式的判定在 `shouldUseHotMode`（:592），**不看设备能力**，只看 `buildInfo.isDebug`、`--hot`（默认 true）、`--trace-startup`。所以「命令生命周期决定了后面能不能热重载」这句话是成立的，但判据全在 run 命令内部。

### 6.2 `H-BUILD-TO-HOTRELOAD`（← FLOW-02，direction: in）

- **from（FLOW-02 交出什么）**：首次构建产出 kernel（`app.dill`）+ 整套 `flutter_assets/`，并被部署到设备；进程存活，进入驻留阶段。
- **to（本文接入点）**：[`HotRunner._reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)（实测该行即 `Future<OperationResult> _reloadSources({`）。
- **实测行号**：[`_reloadSources @ packages/flutter_tools/lib/src/run_hot.dart:958`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L958)；其内部 `_updateDevFS` 调用在 [`packages/flutter_tools/lib/src/run_hot.dart:985`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L985)；[`DevFS.update @ packages/flutter_tools/lib/src/devfs.dart:580`](../../../flutter/packages/flutter_tools/lib/src/devfs.dart#L580)。
- **给 FLOW-02 的回执（三条边界）**：① 本文的判脏是 **mtime**（`findInvalidated`，:1455），与 FLOW-02 `build_system` 的 **FileStoreStrategy.hash** 是两套独立机制，不要混写；② 热重载复用 dill 走 `--incremental` + 可选 `--initialize-from-dill`（[`compile.dart:1001`](../../../flutter/packages/flutter_tools/lib/src/compile.dart#L1001)/`:1022`），与 `KernelSnapshot` 的 AOT 路径互斥；③ 推给设备的增量产物名是 `main.dart.incremental.dill`（`getReloadPath`，[`resident_runner.dart:1127`](../../../flutter/packages/flutter_tools/lib/src/resident_runner.dart#L1127)），**不是** `app.dill.incremental.dill`，且它不由 build_system 的 Target 图管理。

### 6.3 向后衔接（普通引用，不新增 anchor_id）

- **重载后的首帧**：reassemble 把整棵 RenderObject 树标脏并 `scheduleWarmUpFrame()`，帧最终回到 [`RendererBinding.drawFrame @ packages/flutter/lib/src/rendering/binding.dart:701`](../../../flutter/packages/flutter/lib/src/rendering/binding.dart#L701)（`flushLayout`/`flushCompositingBits`/`flushPaint` → `compositeFrame` → `flushSemantics`）。此处只作普通引用，**不在冻结 anchor 表内**。
- **与 FLOW-05/FLOW-06 的分界**：本文交付到 `drawFrame` 入口与「全量重算」这一事实；`flushLayout`/`flushPaint` 内部、Layer/DisplayList 生成、Impeller 光栅化均属 FLOW-05/FLOW-06。
- **与 FLOW-08 的分界**：`Element.reassemble` 的递归传播属本文；`canUpdate`/`updateChild` 的复用判定细节属 FLOW-08。

## 7. open_questions

1. **`reloadSources` 到底谁应答**：tool 注册了同名服务（[`vmservice.dart:176`](../../../flutter/packages/flutter_tools/lib/src/vmservice.dart#L176)），引擎端点集合不含它（[`service_protocol.cc:49`](../../../flutter/engine/src/flutter/runtime/service_protocol.cc#L49)），VM Service 协议里它又是 VM 标准 RPC。当 IDE 直接对 app 发 `reloadSources` 时，是 VM 应答还是被 tool 的注册覆盖？本树无法运行验证，需要在真机上 `--verbose` 抓 VM service 流量确认。**这是本文 confidence 的唯一软肋。**
2. **`Dart_ReloadSources` 的真实签名与语义**：声明在 `dart_tools_api.h`（树外），实现随 Dart SDK（`DEPS:58`）。它是否等价于 `Dart_ReloadKernel`、是否支持 partial reload，均无法在本树确认。
3. **reassemble 与并发 build 的竞态窗口**：`Element.reassemble` 的文档明确承认「a Timer or a debugging session could trigger a build with reloaded code *before* reassemble is called」，并要求用户代码「resilient」。实际窗口大小与触发概率无法在本树度量。
4. **mtime 判脏的失效场景**：Windows 秒级截断有专门处理（[`run_hot.dart:1483`](../../../flutter/packages/flutter_tools/lib/src/run_hot.dart#L1483) 附近），但 NFS / 容器 overlay / 系统时钟回拨下是否会漏判，需要实测。git checkout 保留 mtime 导致的漏判是已知理论风险。
5. **热重载后 State 保留的精确边界**：本文给出的是「对象图保住、初始化副作用丢失」这一定性结论；若要给出「哪些字段一定不变」的精确清单，需要结合 Dart VM 的 hot reload 语义（树外）才能定论。
6. **`--fast-start` 移除后是否有替代路径**：commit `33edd494217` 删除了实现，daemon 协议仍留 `'fastStart': false` 占位（[`daemon.dart:1731`](../../../flutter/packages/flutter_tools/lib/src/commands/daemon.dart#L1731)）。是否有新机制替代它的「最小化启动」意图，未在本树找到。
