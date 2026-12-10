---
doc_id: FLOW-03
title: 设备：hdc 部署、启动与调试通道（HAP 怎么进设备、怎么被拉起、怎么连上调试器）
owner: flow-device
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter_ohos
source_rev: cf811c87cd6
scope_in:
  - "OhosDevices extends PollingDeviceDiscovery：hdc list targets 列举、输出解析、supportsPlatform/canListAnything 条件"
  - "OhosWorkflow.appliesToHostPlatform / canListDevices / canLaunchDevices 与 FeatureFlags.isOhosEnabled"
  - "OhosDevices 在 FlutterDeviceManager 中的注册位置"
  - "OhosDevice 对 Device 接口的能力面：isSupported / isSupportedForProject / installApp / startApp / stopApp / uninstallApp / getLogReader / portForwarder / takeScreenshot / targetPlatform / clearLogs"
  - "installApp 与 _installApp 的 hdc 命令序列（shell rm/mkdir、file send、bm install -p、shell rm）与卸载重试逻辑"
  - "isAppInstalled 的 bm dump -n 查询与 uninstallApp 的 hdc uninstall"
  - "startApp 的 aa start 命令构造、--pb/--ps Want 参数注入、LaunchResult 判定、aa attach"
  - "stopApp 的 aa detach + aa force-stop 双命令"
  - "OhosDevicePortForwarder 的 fport ls / fport tcp:h tcp:d / fport rm 与端口解析"
  - "ProtocolDiscovery.vmService → _forwardPort → connectToVmService 的调试通道闭环"
  - "HdcLogReader 的 hilog -v time / hilog -e flutter 与日志格式过滤"
  - "hdc_server.dart 的 HDC_SERVER / HDC_SERVER_PORT 远程 server 模式与 getHdcCommandCompat 的 -t/-s 二选一"
  - "_getHdcPath 候选路径顺序及其在 SDK 校验（hdcExists/validSdkDirectory）中的复用"
  - "takeScreenshot 的 snapshot_display -f + file recv"
scope_out:
  - "HAP 如何构建、hvigorw 如何签名打包（FLOW-02）"
  - "热重载/热重启协议本身、DevFS 同步算法（属上游 flutter_tools）"
  - "DDS（Dart Development Service）内部实现（属上游）"
  - "hilog 域/级别过滤的服务端配置方法（README 手写命令，非工具链代码）"
  - "引擎侧 'The Dart VM service is listening on' 的实际打印点（本树未定位到，见 open_questions）"
  - "ArkTS 宿主层如何消费 Want 参数之后的行为（FLOW-05）"
entry_anchor: "OhosDevice @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:29"
exit_anchor:  "OhosDevicePortForwarder @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:503"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-TOOL-TO-BUILD"
    from: "FLOW-02 指出 flutter run 的设备侧 startApp 在 prebuiltApplication == false 时反向调起构建器，构建不是 run 的前置步骤"
    to: "await ohosBuilder?.buildHap( @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:262"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BUILD-TO-DEPLOY"
    from: "FLOW-02 的出口是 OhosProject.getSignedFile 返回的已签名 HAP 路径（契约 = 路径存在且已签名）"
    to: "static File getSignedFile @ packages/flutter_tools/lib/src/project.dart:1265 被 _installApp 通过 hap.applicationPackage.path 消费 @ packages/flutter_tools/lib/src/ohos/ohos_device.dart:104"
unverifiable:
  - "本树无 bin/cache、无引擎 out/、无鸿蒙 SDK、无 hdc 二进制，所有 hdc/aa/bm 命令的真实 argv、退出码与设备端输出均未实跑，只做了静态推演"
  - "hdc 对 'file recv' 这种「子命令与参数塞进单一 argv」的实际反应（报错文案、退出码）未经实机验证；结论基于 ProcessManager 不经 shell 切分这一事实推导"
  - "hdc fport tcp:0 tcp:N 是否像 adb forward tcp:0 那样自动分配端口并回显，未验证；代码里 :574 的注释与 :593 的分支互相矛盾"
  - "aa attach -b <bundle> 的语义（是给已运行进程挂调试器、还是注册 attach 通道）在本树无文档、无注释、无测试断言，未确认"
  - "hdc list targets 的输出在 HDC_SERVER 远程模式下与本地模式是否同格式，未验证"
  - "'The Dart VM service is listening on http://0.0.0.0:PORT/TOKEN/' 这一行究竟由 libdart（VM service 启动）还是引擎 C++ 打印，本树 grep 未命中，无法定位到确切源码行"
  - "sdkVersionMap 为空时 _getHdcPath 返回 null 导致 SDK 被判无效的调用顺序保证，未实跑验证（与 FLOW-02 同一条风险）"
open_questions:
  - "takeScreenshot 的 file recv 参数切分缺陷（:90）：<String>['file recv', remotePath, outputFile.path] 把子命令与参数塞进同一个 argv 元素。ProcessUtils.run 不做 join/split（base/process.dart:151）、runInShell 恒 false，故 hdc 收到的是含空格的单个参数 'file recv'，子命令不存在 → throwOnError 抛异常 → 截图功能不可用。同文件 file send 写法正确（:120/:126），判定为笔误，建议改 ['file','recv',remotePath,outputFile.path] 并补单测"
  - "stopApp 的 aa detach（:419）用 runHdcCheckedAsync（throwOnError: true），一旦设备不支持 aa detach 就抛异常，紧随其后的 aa force-stop（:422，runSync 不看 throwOnError）永不执行，旧进程不被杀掉，随后 installApp 覆盖安装会因进程占用而失败或复用旧引擎"
  - "OhosDevicePortForwarder.forward 注释称 host port 传 0 时 hdc 会报 '[Fail]Forward parament failed' 故改用 getOneRandomPort（:574-:575），但 hostPort ??= 只在 null 时生效；ProtocolDiscovery 传 0 时不会被替换，而是走 :593 的 hostPort == 0 分支去解析 stdout。两条路径互斥且注释与代码矛盾，真实设备上 hostPort=0 走哪条未验证"
  - "_installApp 用 runSync(throwOnError: true)（:133）却紧接着判断 result.exitCode != 0（:134）。throwOnError 为真时非零退出码会先在 base/process.dart:488 抛 ProcessException，故 :134 的 exitCode 分支与 :138 的 return false 对「非零退出」永不可达；installApp 的卸载重试链（:398-:410）只能被「退出码 0 但 stdout 含小写 error」触发。是刻意依赖 hdc「失败也返回 0」，还是 throwOnError 写错"
  - "for 循环里 result 被反复覆盖（:132-:140），_installApp 末尾返回 result.exitCode == 0（:141）只反映最后一条命令（清理用 shell rm -rf）的状态；中间 file send 或 bm install 若「退出码 0 且 stdout 不含小写 error」地静默失败，会被清理命令的成功掩盖"
  - "installApp 的重试时序与 Android 相反：OHOS 在第一次安装之前就查 isAppInstalled 并缓存 wasInstalled（:392），Android 是第一次安装失败之后才查（android_device.dart:417）。OHOS 让一次额外的 bm dump 成为常态开销，但避免了「刚装上又被判未安装」的竞态；是性能取舍还是移植偏差"
  - "_parseHdcDeviceOutput（:103）保留了 diagnostics 出参，但 pollingGetDevices 调用时（:62）不传，且 OhosDevices 未 override getDiagnostics（DeviceDiscovery 默认返回空 list，device.dart:447）。'[Fail]Connect failed'、'Unauthorized' 等被精心分流的诊断行被静默丢弃，用户只看到「没有设备」"
  - "HdcLogReader 的 _fatalCrash（:711）在全文件只被置为 false（:738），从未被置 true——Android 版 AdbLogReader 在 android_device.dart:1230 会置 true。故 tombstone 崩溃日志聚合分支（:726-:740）是死代码，崩溃现场日志会被 _allowedTags 正常过滤掉而非完整保留。是漏抄还是鸿蒙无 tombstone 机制"
  - "HdcLogReader.provideVmService（:773）是空实现，而 AdbLogReader 同名方法（android_device.dart:1116）会拿 VM 的 pid 二次过滤日志。OHOS 因此拿不到「只显示本 App 日志」的收敛，日志噪声更大；是否有意留白"
  - "OhosDevices.pollingGetDevices 完全忽略传入的 timeout 参数（:44），而基类 PollingDeviceDiscovery 会传 4s 轮询间隔 / 30s 首轮超时（device.dart:464-465）。hdc list targets 卡住时没有任何超时保护"
  - "startApp 等待 observatoryDiscovery?.uri（:352）无 timeout；该 Future 只在 log reader 流关闭时才以 null 结束（protocol_discovery.dart:72）。若 App 起来了但没打出 VM Service 行、且 hilog 进程不退出，flutter run 会无限挂起。本次未在 resident_runner 找到对应外层超时"
  - "getOneRandomPort（:566-:570）用 Random().nextInt(max - min) 且不种子化，返回范围 50000..65534（65535 取不到），且不做占用检测；连续多次 forward 撞端口时只靠 hdc 报错兜底。是否需要重试"
  - "aa attach -b <bundle>（:365-:372）在拿到 VM Service URI 之后才执行，且包在 try/catch 里失败只 printWarning。其目的（挂调试器？注册 attach 端口？）在代码与注释里都没说明，Android 的 startApp 路径也无对应步骤，属鸿蒙独有且意图不明的一步"
  - "isAppInstalled 把整条命令塞成一个带内层双引号的参数：<String>['shell', '\"bm dump -n $bundleName\"']（:149）。它依赖 hdc 把 shell 之后的 argv 拼成一条字符串交给设备 sh 再二次解析；若某 hdc 版本改为逐参数转义，双引号会变字面量而使 bm dump 失败。与同文件其余 shell 调用风格不一致，ohos_device_test.dart 只断言 argv 字面，未覆盖设备端行为"
  - "pollingGetDevices 调 getHdcCommandCompat(_ohosSdk!, '', <String>['list','targets'])（:50）传空字符串作 device id，最终 argv 含空串 '-t' 目标。hdc 是否接受空 -t、还是应当干脆不传 -t，未验证"
  - "_installApp 的 targetPath 是 'data/local/tmp/flutterInstallTemp'（:110，无前导斜杠），依赖 hdc shell 的工作目录为 /；而 takeScreenshot 的 remotePath 是 '/data/local/tmp/flutter_screenshot.jpeg'（:87，有前导斜杠）。同文件两种写法并存，若某版本 hdc shell 默认 cwd 不是 /，暂存目录会落到别处"
  - "_getHdcPath 遍历模块级全局 sdkVersionMap（ohos_sdk.dart:22），OhosSdk 与 HmosSdk 的 initSdkVersionMap 语义不同（目录名 vs sdk-pkg.json 的 apiVersion）却共用同一张表；两个 SDK 同时存在时后写者覆盖先写者，可能让 hdc 候选路径用错版本号。与 FLOW-02 记录的同一风险，此处从部署侧再次命中"
  - "takeScreenshot 远端文件名后缀是 .jpeg（:87），但 snapshot_display -f 的实际输出格式由设备决定；若设备写出 PNG 而文件名是 .jpeg，某些消费方（IDE 截图预览）可能按扩展名解码失败。未验证"
  - "fport ls 的输出列顺序（:543-:552 假定 tcp:<host> 在前、tcp:<device> 在后）。若 hdc 打印 device tcp:<d> tcp:<h>，forwardedPorts 会把两端端口对调，dispose() 时 fport rm 删错端口"
---

# FLOW-03 设备：HAP 怎么进设备、怎么被拉起、怎么连上调试器

## 1. 一句话总览

鸿蒙版的「部署 + 启动 + 连调试器」是**纯 Dart 侧对 `hdc` 命令行的一层序列化封装**：`OhosDevices` 用 `hdc list targets` 把设备枚举成 `OhosDevice`；`OhosDevice.installApp` 先把 HAP（以及所有 HSP）用 `hdc file send` 推进设备的 `/data/local/tmp/flutterInstallTemp`，再用 **`hdc shell bm install -p <dir>`** 让设备侧的包管理器安装；`startApp` 用 **`hdc shell aa start -a <ability> -b <bundle>`** 拉起 UIAbility，把 `route` / `start-paused` / `trace-systrace` 作为 **Want 参数**（`--ps` 字符串 / `--pb` 布尔）塞进同一条 `aa start`；调试通道则是 `OhosDevicePortForwarder` 用 **`hdc fport tcp:<host> tcp:<device>`** 把设备端口映射到本机，再由 `ProtocolDiscovery` 从 **hilog 文本里抓 `The Dart VM service is listening on http://...`** 这一行拿到 URI，最终交给上游的 `connectToVmService` 建 WebSocket。

三个词替换就能把 Android 的整条心智模型搬过来：**`adb`→`hdc`、`am`→`aa`、`pm install`→`bm install`、`logcat`→`hilog`**。但每一处替换都带着参数风格的变化（`-s <id>`→`-t <id>`、`--ez/--es`→`--pb/--ps`、`forward`→`fport`），而**这些差异是本流程的全部内容**——换错一个 flag 就是「命令返回 0 但什么也没发生」。

最容易被误读的一点：`startApp` **不是**「先构建、再安装、再启动」的直线。它在 `prebuiltApplication == false` 时会**反向调起 FLOW-02 的构建器**（`:262`），构建完才回头继续安装；而且它在安装**之前**就先 `stopApp`（`:286`）把旧进程干掉。也就是说，`flutter run` 的控制流是「设备层驱动构建层」，不是「构建层完成后调设备层」。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant FDM as FlutterDeviceManager (dart)
    participant OD as OhosDevices.pollingGetDevices (dart)
    participant WF as OhosWorkflow (dart)
    participant SDK as HarmonySdk.hdcPath / _getHdcPath (dart)
    participant HDC as hdc 进程 (process)
    participant DEV as OhosDevice (dart)
    participant RR as ResidentRunner (dart)
    participant PD as ProtocolDiscovery (dart)
    participant PF as OhosDevicePortForwarder (dart)
    participant VM as connectToVmService (dart)
    participant ET as FlutterAbility.getInitialRoute (ets)

    FDM->>OD: devices() / discoverDevices()
    OD->>WF: supportsPlatform = appliesToHostPlatform
    WF-->>OD: FeatureFlags.isOhosEnabled (恒 true)
    OD->>SDK: _doesNotHaveHdc() ? hdcPath != null && canRun
    SDK-->>OD: <sdk>/<ver>/openharmony/toolchains/hdc
    OD->>HDC: hdc list targets
    HDC-->>OD: "63Q0226206003511\n[Fail]Connect failed"
    OD->>OD: parseHdcDeviceOutput() 过滤非设备行
    OD-->>FDM: [OhosDevice(id, deviceCodeName)]

    RR->>DEV: startApp(package, route, debuggingOptions)
    DEV->>DEV: targetPlatform / _properties (shell param get)
    alt prebuiltApplication == false
        DEV->>DEV: ohosBuilder.buildHap()  // H-BUILD-TO-DEPLOY 反向调起
    end
    DEV->>DEV: stopApp() → aa detach -b / aa force-stop
    DEV->>HDC: shell rm -rf / shell mkdir data/local/tmp/flutterInstallTemp
    DEV->>HDC: file send <hsp...> / file send <hap>
    DEV->>HDC: shell bm install -p data/local/tmp/flutterInstallTemp
    DEV->>HDC: shell rm -rf data/local/tmp/flutterInstallTemp
    DEV->>HDC: shell hilog -r   // clearLogs，防止抓到上一轮的 VM Service 行
    DEV->>PD: ProtocolDiscovery.vmService(HdcLogReader, portForwarder)
    DEV->>HDC: shell aa start -a <mainElement> -b <bundle> [--ps route <r>] [--pb ...]
    HDC-->>DEV: "start ability successfully."
    DEV->>ET: Want.parameters["route"] （跨语言边界，仅通过 Want 字典）
    ET-->>DEV: getInitialRoute() 读 route
    DEV->>HDC: shell hilog -v time （流式）
    HDC-->>PD: "The Dart VM service is listening on http://0.0.0.0:34063/TOKEN/"
    PD->>PF: forward(devicePort)
    PF->>HDC: fport tcp:<hostPort> tcp:<devicePort>
    PF-->>PD: hostPort
    PD-->>DEV: observatoryUri (host 端口已换)
    DEV->>HDC: shell aa attach -b <bundle>
    DEV-->>RR: LaunchResult.succeeded(vmServiceUri)
    RR->>VM: connectToVmService(vmServiceUri) （upstream 锚点）
    VM->>VM: _defaultOpenChannel → HDC_SERVER 场景改写 127.0.0.1
```

---

## 3. 分阶段正文

### 阶段 A：设备发现（`hdc list targets`）

**做什么**。`flutter devices` / `flutter run` 选设备时，`FlutterDeviceManager` 里注册的 `OhosDevices`（[`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L18)，注册点在 [`packages/flutter_tools/lib/src/flutter_device_manager.dart:70`](../../../flutter_ohos/packages/flutter_tools/lib/src/flutter_device_manager.dart#L70)）会走基类 `PollingDeviceDiscovery`（[`packages/flutter_tools/lib/src/device.dart:461`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L461)）的轮询。`pollingGetDevices`（[`ohos_device_discovery.dart:44`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L44)）先 `_doesNotHaveHdc()`（`:37`，条件是 `_ohosSdk == null || hdcPath == null || !canRun(hdcPath)`），通过后执行 `getHdcCommandCompat(_ohosSdk!, '', <String>['list', 'targets'])`（`:50`），即 `hdc -t '' list targets`（未设 `HDC_SERVER` 时）。

**关键锚点**。
- `hdc list targets` 的构造：[`ohos_device_discovery.dart:50`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L50)
- `getHdcCommandCompat`（`-t`/`-s` 二选一）：[`packages/flutter_tools/lib/src/ohos/hdc_server.dart:45`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L45)
- 目标行正则 `_kTargetLinePattern`：[`ohos_device_discovery.dart:72`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L72)
- 状态行集合 `_kStatusLines`（`offline`/`unauthorized`/`unknown`）：[`ohos_device_discovery.dart:77`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L77)
- 解析入口 `parseHdcDeviceOutput`：[`ohos_device_discovery.dart:83`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L83)
- 实例化 `OhosDevice`：[`ohos_device_discovery.dart:107`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L107)
- 平台门禁 `supportsPlatform` → `OhosWorkflow.appliesToHostPlatform`：[`ohos_device_discovery.dart:67`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L67) 与 [`packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:21`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L21)
- `isOhosEnabled` **恒为 true**（不是配置项）：[`packages/flutter_tools/lib/src/features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30)
- `canListAnything` → `canListDevices`：[`ohos_device_discovery.dart:70`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L70) 与 [`ohos_workflow.dart:24`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L24)

**输出解析怎么做的**。`parseHdcDeviceOutput` 逐行 trim 后，用一条正则 `^(?:\d{1,3}(?:\.\d{1,3}){3}:\d+|[0-9A-Za-z:_-]{4,})$` 判定「像不像设备 ID」，并额外排除三个状态词。命中进 `deviceIds`，其余进 `diagnostics`。正则覆盖两种真实形态：USB 连接的 connect key（如 `63Q0226206003511`，含非十六进制字母，所以不能用纯 hex 正则）与无线 `ip:port`（如 `192.168.31.67:35095`）。`ohos_device_discovery_test.dart` 里 11 个用例把这条正则的行为钉死了，包括 `Offline`、`63Q0226206003511\tUnauthorized`、`[Fail][E001005] Device not found or connected` 都必须落到 diagnostics。

**为什么这么设计**。`hdc list targets` 不像 `adb devices -l` 那样有稳定的列式结构：它会把 `[Empty]`、`[Fail]Connect failed` 以及「connect key + Tab + Unauthorized」混在同一份 stdout 里。所以这里选择了「白名单正则 + 黑名单状态词」而不是按列切分。`_kTargetLinePattern` 与 `_kStatusLines` 的注释直接说明了动机（`offline`/`unauthorized` 会看起来像 connect key）。

**常见误解**。
1. 误以为「没有设备」等于「hdc 不可用」。实际分两层：`_doesNotHaveHdc()` 为真时**静默返回空列表**（`:45-:47`），只有真的去跑 hdc 并捕获到 `ProcessException` 才 `throwToolExit` 提示 `$kOhosSdkRoot`（`:55-:59`）。
2. 误以为 diagnostics 会被展示。**并不会**：`pollingGetDevices` 调 `_parseHdcDeviceOutput(text, devices: devices)`（`:62`）时没传 `diagnostics`，`OhosDevices` 也没 override `getDiagnostics`（默认空 list，[`device.dart:447`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L447)）。精心分流出的错误行被丢弃。
3. 误以为 `appliesToHostPlatform` 是「当前主机是鸿蒙」。它是 `FeatureFlags.isOhosEnabled`（[`features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30) 恒 true），也就是说**在 Windows/Linux/macOS 宿主机上它都返回 true**，真正的可用性判断落在 `canListDevices` 的 `hdcPath != null` 上。

---

### 阶段 B：`OhosDevice` 的能力面

**做什么**。`class OhosDevice extends Device`（[`ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29)）构造时就固定了 `category: Category.mobile`、`platformType: PlatformType.ohos`、`ephemeral: true`（`:40`）。它把 `hdc` 的每次调用都归一到两个封装上（见阶段 G）。

**能力清单（每条都已复核行号）**：

| 能力 | 实现 | 行号 | 备注 |
|---|---|---|---|
| `isSupported` | 恒 `true` | [`ohos_device.dart:177`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L177) | 对比 Android 会真的读 `targetPlatform` 再 switch |
| `isSupportedForProject` | `flutterProject.ohos.existsSync()` | `:182` | 即 `ohos/` 目录存在，或工程是 module |
| `name` | `deviceCodeName ?? 'unknown'` | `:187` | 发现时 `deviceCodeName` 被设成 deviceId 本身（[`ohos_device_discovery.dart:110`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L110)） |
| `targetPlatform` | `const.product.cpu.abilist` → `ohos_arm64`/`ohos_x64` | `:428`，`:430` | 读不到一律回落 `ohos_arm64` |
| `sdkNameAndVersion` | `'Ohos <const.ohos.fullname> (API <const.ohos.apiversion>)'` | `:204` | 两个属性来自 `shell param get` |
| `isLocalEmulator` | 恒 `false` | `:172` | 鸿蒙侧无模拟器支持 |
| `emulatorId` | 直接返回 `id` | `:61` | 与 `isLocalEmulator == false` 语义上不自洽 |
| `supportsScreenshot` / `supportsFlavors` | 均 `true` | `:83` / `:97` | |
| `getLogReader` | 惰性缓存两个 `HdcLogReader` | `:67` | `includePastLogs` 走 `_pastLogReader` |
| `portForwarder` | 惰性；`hdcPath == null` 时返回 `null` | `:190` | 返回 `null` 会让 `ProtocolDiscovery` 跳过转发、直接用设备 URI |
| `clearLogs` | `shell hilog -r` | `:49`，命令在 `:51` | |
| `takeScreenshot` | `snapshot_display -f` + `file recv` | `:86`，`:88`/`:90`/`:93` | `:90` 有参数切分缺陷，见阶段 H |
| `isAppInstalled` | `shell "bm dump -n <bundle>"` | `:145`，命令在 `:147-:150` | 带内层双引号 |
| `isLatestBuildInstalled` | 恒 `false` | `:167` | 因此每次 run 都会重装 |
| `installApp` / `_installApp` | 见阶段 C | `:391` / `:99` | |
| `startApp` | 见阶段 D | `:212` | |
| `stopApp` | `aa detach` + `aa force-stop` | `:414` | |
| `uninstallApp` | `hdc uninstall <bundle>` | `:445`，命令在 `:446` | 注意是 **hdc 的宿主侧动词**，不是 `shell bm uninstall` |
| `dispose` | 停掉两个 log reader | `:55` | 注意不 dispose portForwarder |
| `hdcCommandForDevice` / `runHdcCheckedAsync` | 见阶段 G | `:455` / `:459` | |

**为什么这么设计**。`Device` 是上游的抽象，鸿蒙版把「能在最差条件下工作」当默认值：`isSupported` 恒 true、`isLocalEmulator` 恒 false、`isLatestBuildInstalled` 恒 false、`targetPlatform` 读不到就猜 arm64。这些「乐观常量」让工具在 SDK 探测不完整时仍能推进，代价是错误发现得晚。

**常见误解**。误以为 `portForwarder` 一定非空。它在 `hdcPath == null` 时返回 `null`（`:191-:194`），而 `ProtocolDiscovery._forwardPort`（[`packages/flutter_tools/lib/src/protocol_discovery.dart:131`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L131)）对 `null` forwarder 是**直接用设备上报的 URI**——那种情况下 VM Service 一定连不上（设备上的 0.0.0.0:port 在宿主不可达）。

---

### 阶段 C：安装路径（`bm install` 取代 `pm install`）

**做什么**。`installApp`（[`ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391)）分四步：

1. `wasInstalled = await isAppInstalled(app)` —— **先查一次**（`:392`）。
2. `_installApp(app)` —— 首次尝试（`:394`），成功即返回 `true`。
3. 失败则：若 `!wasInstalled` 直接 `false`（`:398-:400`）；否则 `uninstallApp`（`:402`）→ 再 `_installApp`（`:406`）。
4. 重装仍失败 → `false`（`:407-:408`）。

`_installApp`（`:99`）本身是一个命令序列生成器：

```dart
const targetPath = 'data/local/tmp/flutterInstallTemp';        // :110
final hspCmds = hspModules.map(getSignedFile(type: hsp))       // :111-:119
                        .map((f) => ['file','send', f.path, targetPath]); // :120
final cmds = [
  ['shell','rm','-rf', targetPath],                            // :123
  ['shell','mkdir', targetPath],                               // :124
  ...hspCmds,                                                  // :125
  ['file','send', hap.applicationPackage.path, targetPath],     // :126
  ['shell','bm','install','-p', targetPath],                   // :127
  ['shell','rm','-rf', targetPath],                            // :128
].map(hdcCommandForDevice);                                     // :129
```

然后逐条 `_processUtils.runSync(cmd, throwOnError: true)`（`:133`），若 `exitCode != 0 || stdout.contains('error')` 就打印诊断并 `return false`（`:134-:139`）。

**关键锚点**：`_installApp` `:99`；HAP 存在性检查 `:104-:107`；暂存目录 `:110`；HSP 签名产物定位 `:113`（`OhosProject.getSignedFile`，即 FLOW-02 的出口 [`packages/flutter_tools/lib/src/project.dart:1265`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1265)）；`file send` `:126`；**`bm install -p`** `:127`；清理 `:128`；逐条执行与错误判定 `:132-:140`；重试链 `:394` / `:402` / `:406`。

**为什么先 `_installApp` 再失败重试**。这是 Android 版同款策略的移植：`adb install` / `bm install` 在「设备上已存在同 bundle、且签名或版本降级」时会拒绝覆盖安装，而各版本设备的报错文本又不统一。于是策略是「直接覆盖装 → 失败则先卸载再装」，并且在第一次尝试**之前**就记住 `wasInstalled`，用它区分「本来就装不上（与残留无关）」和「有残留需要清」。`uninstallApp`（`:445`）用的是 hdc 宿主侧动词 `hdc uninstall <bundle>`——与安装路径的 `shell bm install` 不同层级，这一点很容易看错。

**`bm install -p <dir>` 为什么是目录而不是文件**。因为把 HAP 和多个 HSP 一起 `file send` 到同一个临时目录，再一次性 `bm install -p <dir>` 让设备侧把该目录下的所有包按依赖顺序装完。这就是 `...hspCmds` 插在 `file send hap` 之前（`:125-:126`）的原因：**HSP 必须先落到目录里**，否则 `bm install -p` 只看到 HAP，运行期解析 HSP 依赖时才炸。

**常见误解**。
1. 误以为 `_installApp` 返回 `false` 就是安装失败。**不是**——它末尾返回的是**最后一条命令**（`shell rm -rf` 清理）的状态（`:141`）：`return result != null && result.exitCode == 0;`。中间 `bm install` 失败但 stdout 不含小写 `error` 时，会被后续清理命令「洗白」。
2. 误以为 `exitCode != 0` 会触发重试。**不会**：`throwOnError: true` 会在 [`base/process.dart:488`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/process.dart#L488) 先抛 `ProcessException`，`:134` 的 `exitCode != 0` 分支对非零退出不可达，异常会一路穿过 `installApp` 冒到 `startApp`。真正的重试只由「退出码 0 但 stdout 含 `error`」触发。
3. 误以为 `error` 判定是大小写无关。代码是 `result.stdout.contains('error')`（`:134`），**区分大小写**；而 `startApp` 里同样的判定用了 `result.toLowerCase().contains('error')`（`:337`）。同一文件两种写法。
4. 误以为 `targetPath` 是绝对路径。`'data/local/tmp/flutterInstallTemp'` **没有前导斜杠**（`:110`），依赖设备侧 shell 的 cwd 是 `/`。

---

### 阶段 D：启动路径（`aa start` + Want 参数）

**做什么**。`startApp`（[`ohos_device.dart:212`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L212)）是一个「编排 + 拉起 + 等调试器」的三合一函数，顺序严格如下：

1. `targetPlatform`（`:229`）→ 映射 `OhosArch`（`:232-:257`，非 ohos 平台直接 `LaunchResult.failed()`）。
2. `!prebuiltApplication` → 调 `ohosBuilder?.buildHap(...)`（`:262`），传 `OhosBuildInfo(..., shouldCodesign: true)` 与 `target: mainPath ?? 'lib/main.dart'`；随后重新 `getPackageForPlatform` 拿新包（`:273-:278`）。
3. `stopApp`（`:286`）——**安装之前先杀旧进程**。
4. `installApp`（`:288`），失败即 `LaunchResult.failed()`（`:289`）。
5. 若 `debuggingOptions.debuggingEnabled`：`clearLogs()`（`:297`，`hilog -r`）→ 新建一个**非单例**的 `HdcLogReader`（`:303`，注释解释了为什么不用 `getLogReader`）→ 组 `ProtocolDiscovery.vmService(...)`（`:299`），把 `portForwarder`、`hostPort`、`devicePort` 一起交给它。
6. 组 `aa start` 命令（`:311-:319`）：
   ```dart
   ['shell','aa','start','-a', mainElement!, '-b', bundleName]
   ```
   `-a` 取 `ohosBuildData.moduleInfo.mainElement`（即 entry module 的 ability 名），`-b` 取 `appInfo.bundleName`。
7. 追加 Want 参数：
   - `startPaused` → `--pb start-paused true`（`:320-:322`）
   - `route != null` → `--ps route <route>`（`:325-:327`）
   - `traceSystrace` → `--pb trace-systrace true`（`:332-:334`）
8. `runHdcCheckedAsync(cmd)`（`:335`），**看 stdout 而不是退出码**：`result.toLowerCase().contains('error')` 则失败（`:337-:340`）。代码注释明写 `This invocation returns 0 even when it fails.`
9. 非 debug → 直接 `LaunchResult.succeeded()`（`:342-:344`）。
10. debug/profile → 等 `observatoryDiscovery?.uri`（`:352`），`null` 即 log reader 提前结束 → 失败（`:354-:360`）。
11. **仅 debug** → 追发 `shell aa attach -b <bundle>`（`:365-:372`），失败只 `printWarning`（`:376-:378`）。
12. `LaunchResult.succeeded(vmServiceUri: observatoryUri)`（`:381`），`finally` 里 `cancel()` discovery（`:386`）。

**关键锚点**：`startApp` `:212`；反向构建 `:262`；`stopApp` 先调 `:286`；`clearLogs` `:297`；独立 log reader `:303`；`aa start` 三段式 `:311-:319`；`--pb start-paused` `:321`；`--ps route` `:326`；`--pb trace-systrace` `:333`；stdout 判错 `:335-:340`；等 URI `:352`；`aa attach` `:365-:372`；`LaunchResult.succeeded` `:381`。

**`LaunchResult` 判定语义**。`LaunchResult` 定义在 [`packages/flutter_tools/lib/src/device.dart:1368`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L1368)：`succeeded({vmServiceUri})` 置 `started = true`，`failed()` 置 `false`。所以「启动成功」在 OHOS 上的定义是**两个条件的合取**：(a) `aa start` 的 stdout 不含 `error`；(b) debug/profile 下能从 hilog 里抓到 VM Service URI。非 debug 模式下只看 (a)——这意味着 `flutter run --release` 里 `aa start` 打出一句无关的 error 也会被判失败。

**为什么用 Want 参数而不是命令行参数**。UIAbility 的启动参数只能通过 `Want.parameters` 传入，这是鸿蒙的进程间契约；工具链无法给 `FlutterAbility` 传 argv。于是 `--ps`（string）/`--pb`（bool）成为「Dart → ArkTS」的唯一通道，对面读取点是 `FlutterAbility.getInitialRoute()`（`engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:393`）与 `FlutterShellArgs.fromWant`（`.../embedding/engine/FlutterShellArgs.ets:65`）。这也是本文件和 ArkTS 的唯一耦合点，详见第 5 节。

**`stopApp` 的双命令**（`:414`）：
```dart
await runHdcCheckedAsync(['shell','aa','detach','-b', app.id]);   // :419
_processUtils.runSync(hdcCommandForDevice(['shell','aa','force-stop', app.id])); // :422
```
`detach` 用 `-b <bundle>`，`force-stop` 用**位置参数** `<bundle>`（没有 `-b`）。两者参数风格不一致，且 `force-stop` 走 `runSync` 不看 `throwOnError`、只把 `exitCode == 0` 当结果（`:424`）；`detach` 走 async 且 `throwOnError: true`（`:419`）——**只要 `detach` 失败就会抛异常，`force-stop` 根本不会被执行**。

**常见误解**。
1. 误以为 `route` 会作为 Dart 的 `--route` 传给引擎。它是 `--ps route <r>`，被 ArkTS 读进 `Want.parameters['route']`，再由 `getInitialRoute()` 交给 `NavigationChannel.setInitialRoute`。
2. 误以为 `mainPath`（Dart entrypoint）会被传给设备。`mainPath` 只用于 `buildHap(target: ...)`（`:270`）；`aa start` 里**没有任何 entrypoint 参数**。`FlutterAbility` 侧支持 `dart_entrypoint` 键（`FlutterAbilityLaunchConfigs.ets:29`），但工具链从不发送它。
3. 误以为 `aa attach` 是「连调试器」的动作。调试连接是 `connectToVmService` 做的；`aa attach` 只是启动成功后额外追发的一条命令，失败被吞。

---

### 阶段 E：调试通道（`fport` + hilog 抓 URI + `connectToVmService`）

**做什么**。这条链有四段，**两端各有一个锚点，必须成对看**：

1. **设备侧端口来源**：引擎在设备上把 VM Service 绑到某个端口，并把 `The Dart VM service is listening on http://0.0.0.0:<port>/<token>/` 打进 hilog（格式实例见 `ohos_device.dart:689` 的注释）。
2. **Dart 侧抓取**：`HdcLogReader` 把 hilog 流按行吐给 `ProtocolDiscovery`（订阅在 [`packages/flutter_tools/lib/src/protocol_discovery.dart:27`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L27)），`_handleLine`（`:114`）用 `globals.kVMServiceMessageRegExp`（[`packages/flutter_tools/lib/src/globals.dart:294`](../../../flutter_ohos/packages/flutter_tools/lib/src/globals.dart#L294)，正则 `The Dart VM service is listening on ((http|//)[a-zA-Z0-9:/=_\-\.\[\]]+)`）匹配；`devicePort != null && uri.port != devicePort` 时跳过（[`protocol_discovery.dart:124-:127`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L124-L127)）。
3. **转发**：`ProtocolDiscovery.uris`（`:87`）在 `_forwardPort`（`:131`）里调 `forwarder.forward(actualDevicePort, hostPort: hostPort)`，拿回 `actualHostPort` 后 `deviceUri.replace(port: actualHostPort)`（`:139-:144`）。forwarder 就是 `OhosDevicePortForwarder`（[`ohos_device.dart:503`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L503)）：
   - `forwardedPorts` 跑 `hdc fport ls`（`:530`），只保留 `line.startsWith(_deviceId)` 的行（`:540`），按 `tcp:` split 成 3 段（`:543`），取 `splitLine[1]` 为 host 口、`splitLine[2]` 为 device 口（`:551-:552`）。
   - `forward(devicePort, {hostPort})`（`:573`）先 `hostPort ??= getOneRandomPort()`（`:575`，随机 50000..65534），再跑 `hdc fport tcp:<hostPort> tcp:<devicePort>`（`:578`），然后依次检查 `stderr` 非空（`:582`）、`exitCode != 0`（`:586`）、`stdout` 不含 `OK`（`:602`）。
   - `unforward` 跑 `hdc fport rm tcp:<host> tcp:<device>`（`:613-:618`）；`dispose` 逐个 unforward（`:627`）。
4. **上游建连**：`LaunchResult.vmServiceUri` 回到 `ResidentRunner`，进入 `connectToVmService`（[`packages/flutter_tools/lib/src/vmservice.dart:349`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L349)），内部走 `_defaultOpenChannel`（[`vmservice.dart:99`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L99)）→ `io.WebSocket.connect`。**这里有一处鸿蒙专有的上游侵入**：[`vmservice.dart:151-154`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L151-L154) 调 `getHdcServerHost()`，若非 `null` 就把 URL 里的 `127.0.0.1` 替换成 hdc server 主机名，并打印 `io.WebSocket.connect change url to $url`。

**成对锚点（强制）**：

| 鸿蒙侧（设备/部署） | 上游侧（连接/消费） | 衔接语义 |
|---|---|---|
| `OhosDevicePortForwarder.forward` @ [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:573`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L573) | `ProtocolDiscovery._forwardPort` @ [`packages/flutter_tools/lib/src/protocol_discovery.dart:131`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L131) | `DevicePortForwarder` 抽象；`forward()` 的返回值被当作 host 端口写回 URI |
| `OhosDevice.getLogReader` @ [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:67`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L67) | `ProtocolDiscovery._` 构造里订阅 `logReader.logLines` @ [`packages/flutter_tools/lib/src/protocol_discovery.dart:27`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L27) | hilog 行流是 URI 的**唯一**来源 |
| `HdcLogReader.createLogReader` @ [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:639`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L639) | `ProtocolDiscovery.vmService` @ [`packages/flutter_tools/lib/src/protocol_discovery.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L30) | `flutter run` 里由 `startApp` 显式 new 一个非单例 reader 交出去（[`ohos_device.dart:299-:309`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L299-L309)） |
| `getHdcServerHost()` @ [`packages/flutter_tools/lib/src/ohos/hdc_server.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L29) | `_defaultOpenChannel` 的 URL 改写 @ [`packages/flutter_tools/lib/src/vmservice.dart:151`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L151) | 远程 hdc server 模式下，转发端口在 server 那台机器上，所以 WebSocket 目标必须换主机 |
| `LaunchResult.succeeded(vmServiceUri:)` @ [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:381`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L381) | `Stream<Uri?>.value(result.vmServiceUri)` @ [`packages/flutter_tools/lib/src/resident_runner.dart:454`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L454) | 启动结果把 URI 交给 runner，成为 `vmServiceUris` 流 |
| `ProtocolDiscovery` 产出的 URI 流 | `connectToVmService` @ [`packages/flutter_tools/lib/src/vmservice.dart:349`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L349) | 第一次用于探测（[`resident_runner.dart:263`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L263)，只传 `logger`），第二次用于真正建连（[`resident_runner.dart:303`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L303)，传全套 callback） |

**`resident_runner.dart` 的两个调用点为什么是两次**。`ResidentRunner.connect`（[`packages/flutter_tools/lib/src/resident_runner.dart:231`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L231)）在 `enableDds` 时先做一次「探活」（`:263`）：`connectToVmService(vmServiceUri!, logger: globals.logger)` 然后立刻 `dispose()`，目的是确认这个 URI 不是上一轮 App 残留的（注释在 `:259-:261` 明说 `this may not be the case when scraping logcat for URIs`）。确认后才 `startDartDevelopmentServiceFromDebuggingOptions`，再用 `Future.any` 与 `dds.done` 竞速做**正式连接**（`:303`）。连上之后 `:334` 调 `(await device!.getLogReader(app: package)).provideVmService(vmService!)`。

**为什么这么设计**。设备上的 VM Service 绑的是 `0.0.0.0`，宿主不可能通过设备 IP 直连（尤其 USB 场景），所以必须 `fport`。而 `fport` 需要知道设备端口，设备端口又只能从日志里读——于是「日志抓 URI → 立刻转发 → 用转发后的本地端口建连」成为一个闭环。选随机 host 端口（50000+）而不是固定端口，是为了避免多个 `flutter run` 并发时冲突。

**常见误解**。
1. 误以为 `fport` 的参数顺序是「本地→设备」。`hdc fport tcp:<hostPort> tcp:<devicePort>`（`:578`）与 `adb forward tcp:<local> tcp:<remote>` 同序，但 `fport ls` 的**输出**解析顺序相反：`splitLine[1]` 是 host、`[2]` 是 device（`:551-:552`），这在 `fport ls` 打印 `device tcp:<device> tcp:<host>` 时会对不上，属未验证项。
2. 误以为 `hostPort: 0` 会被替换成随机端口。`hostPort ??= getOneRandomPort()` 只处理 `null`（`:575`），传 `0` 会落进 `:593` 的 `hostPort == 0` 分支去解析 stdout。注释（`所谓 hdc 会报 '[Fail]Forward parament failed'`）与 `:593-:600` 的自动分配逻辑互相矛盾。
3. 误以为等待调试器有超时。`:352` 的 `await observatoryDiscovery?.uri` **没有 timeout**，也不在上游 `resident_runner` 的超时保护内。

---

### 阶段 F：日志（`hilog` 与 `logcat` 的结构性差异）

**做什么**。`getLogReader`（[`ohos_device.dart:67`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L67)）返回 `HdcLogReader`（`:635`）。`createLogReader`（`:639`）组参数：默认 `['shell','hilog','-v','time']`（`:651`）；`includePastLogs` 时改成 `['shell','hilog','-e','flutter']`（`:648`）。注意这两个分支**互斥**：过去日志不带 `-v time`，所以 `_logFormat` 正则对过去日志全部失配。

解析在 `_onLine`（`:716`）：
- `_logFormat = ^[\d-:. ]{30,40}[VDIWEF][^:]+:`（`:690`）先切出「hilog 前缀」。
- 命中后看 `_allowedTags`（`:692-:697`）四条白名单：`...Flutter...:\sflutter\s`、`[IE]...Dart VM\s`、`[WEF]/System.err:\s`、`[F]/<tag>:\s`。
- 未命中 `_logFormat` 的行，若 `_acceptedLastLine` 为真则**原样透传**（`:755-:757`）——这是为了兜住多行栈。

**关键锚点**：`getLogReader` `:67`；`HdcLogReader` `:635`；`createLogReader` `:639`；`hilog -e flutter` `:648`；`hilog -v time` `:651`；`processManager.start` `:653`；`_logFormat` `:690`；`_allowedTags` `:692`；`_tombstoneLine` `:700`；`_onLine` `:716`；`_stop` `:762`；`provideVmService`（空实现）`:773`；`clearLogs` `:49`（`hilog -r`）。

**与 Android 的具体差异**：

| 维度 | Android | OHOS |
|---|---|---|
| 清空 | `adb logcat -c`（[`android_device.dart:783`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L783)，命令 `:784`） | `hdc shell hilog -r`（[`ohos_device.dart:51`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L51)） |
| 流式 | `adb shell -x logcat -v time`（[`android_device.dart:1080`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1080)） | `hdc shell hilog -v time`（[`ohos_device.dart:651`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L651)） |
| 过去日志 | `logcat -v time -T <ts>`（[`android_device.dart:1087-:1093`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1087-L1093)），用上次时间戳续接 | `hilog -e flutter`（`:648`），**按关键字过滤**，无时间续接 |
| 行格式 | `mm-dd hh:mm:ss.mmm Priority/Tag(PID): msg`，正则 `^[VDIWEF]\/(.*?)\(\s*(\d+)\):\s`（[`android_device.dart:1150`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1150)） | `MM-DD HH:MM:SS.mmm PID TID L Thread:... [LEVEL:file(line)] tag msg`，正则 `^[\d-:. ]{30,40}[VDIWEF][^:]+:`（[`ohos_device.dart:690`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L690)） |
| 时间戳预处理 | 先 `_timeRegExp` 切时间再匹配（`android_device.dart` `_onLine` 内） | 不做，靠长度的 `{30,40}` 模糊吃掉时间+pid+tid |
| 崩溃聚合 | `_fatalCrash` 会置 `true`（[`android_device.dart:1230`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1230)），tombstone 段完整保留 | `_fatalCrash` **从不置 true**（全文件只有 `:711` 初始化与 `:738` 复位），tombstone 分支是死代码 |
| 按 PID 收敛 | `provideVmService` 拿 VM pid 二次过滤（[`android_device.dart:1116`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1116)） | `provideVmService` 空实现（`:773`） |
| 噪声抑制 | 有 `_filteredMessagees` 黑名单（[`android_device.dart:1162-:1170`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1162-L1170)） | 无 |

**为什么这么设计**。鸿蒙没有 logcat 的 `-T` 时间游标，`hilog` 只提供 `-e <keyword>` 与 `-v time` 这类粗粒度开关，所以「过去日志」退化成「按 flutter 关键字 grep」。`_logFormat` 用 `{30,40}` 的宽度容错而不是精确列，是因为 hilog 的前缀宽度随 pid/tid 位数浮动。

**常见误解**。误以为 `hilog -e flutter` 的 `flutter` 匹配的是 tag。它匹配的是整行文本，所以任何正文里含 `flutter` 的行都会进流。另外鸿蒙的日志域/级别过滤要靠 `hilog -b D -D A00000` 这类**设备侧持久配置**（README.md:153-158 手写给出），工具链**不做**这件事。

---

### 阶段 G：`hdc_server.dart` 的角色与 `hdc` 路径复用

**做什么**。`hdc_server.dart`（49 行）**不是常驻服务**，是一组极薄的「环境变量 → argv」适配函数：

- `HDC_SERVER_KEY = 'HDC_SERVER'` / `HDC_SERVER_PORT_KEY = 'HDC_SERVER_PORT'`（[`hdc_server.dart:11-12`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L11-L12)）。
- `getHdcServer()`（`:17`）：两个环境变量都在时返回 `'$host:$port'`，缺一个返回 `null`。
- `getHdcServerHost()`（`:29`）：只要 host。
- `getHdcServerPort()`（`:37`）：只要 port。
- `getHdcCommandCompat(ohosSdk, id, args)`（`:45`）是**唯一被广泛复用**的函数：
  ```dart
  final hdcServerCommand = hdcServer == null ? <String>['-t', id] : <String>['-s', hdcServer];
  return <String>[ohosSdk.hdcPath!, ...hdcServerCommand, ...args];
  ```
  即：本地模式用 `-t <deviceId>` 选设备；远程 server 模式用 `-s <host>:<port>` **选 server**（此时不再按设备 id 选）。

**为什么需要它**。README.md:120-137 描述的场景是「Linux 虚拟机通过 hdc 无法直接发现 OpenHarmony 设备」，解法是在 Windows 宿主机上 `hdc kill; hdc -s serverIP:8710 -m` 起 server，客户端设 `HDC_SERVER` / `HDC_SERVER_PORT`。但**光让 hdc 命令走远程 server 还不够**：`fport` 建立的端口映射落在 **server 那台机器**上，本机 `127.0.0.1:<hostPort>` 是空的。这就是 [`vmservice.dart:151-154`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L151-L154) 必须在建 WebSocket 前把 `127.0.0.1` 换成 hdc server 主机的原因——`hdc_server.dart` 与 `vmservice.dart` 这一处改写是**同一个设计的两半**，缺任何一半远程调试都不通。

**`_getHdcPath` 的候选顺序与复用**（[`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:25`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L25)）：

```dart
for (final int api in sdkVersionMap.keys) {          // :28  按 api 降序（SplayTreeMap 反向比较）
  final String sdkVersion = sdkVersionMap[api]!;      // :29
  final findList = <String>[
    sdkPath/sdkVersion/openharmony/toolchains/hdc,    // :31  DevEco 布局
    sdkPath/sdkVersion/base/toolchains/hdc,           // :32  老 OHOS 布局
    sdkPath/api/toolchains/hdc,                       // :33  纯 OpenHarmony 布局（api 数字目录）
  ];
  ...
}
```

`hdcPath` 的两个实现者都指向它：`OhosSdk.hdcPath`（[`ohos_sdk.dart:117`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L117)）与 `HmosSdk.hdcPath`（`:258`）。而复用面比「取路径」大得多——`validSdkDirectory`（`:195`）与 `hdcExists`（`:199`）都是 `_getHdcPath(dir) != null` 的包装，于是**「SDK 目录是否有效」被定义成「能不能在里面找到 hdc」**。这条定义又被 `localOhosSdk` 的三个判定点（`:142`、`:145`、`:161`）与 `isValidDirectory`（`:126`）消费。结果：`_getHdcPath` 既是设备发现的入口（[`ohos_device_discovery.dart:39`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L39)）、又是 `portForwarder` 的开关（[`ohos_device.dart:191`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L191)）、又是 SDK 是否可用的唯一判据。

**`hdcCommandForDevice` 与 `runHdcCheckedAsync` 的关系**（[`ohos_device.dart:455`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L455) / `:459`）：

```dart
List<String> hdcCommandForDevice(List<String> args) {      // :455
  return getHdcCommandCompat(_ohosSdk, id, args);          // :456  只组装 argv，不执行
}

Future<RunResult> runHdcCheckedAsync(List<String> params, {  // :459
  String? workingDirectory, bool allowReentrantFlutter = false,
}) async {
  return _processUtils.run(
    hdcCommandForDevice(params),                            // :465  组装后立即执行
    throwOnError: true,                                     // :466
    ...
  );
}
```

二者是**「组装」与「组装+执行+失败即抛」**的两层：`hdcCommandForDevice` 是纯函数（可复用于 `forwardedPorts` 这种要自己处理错误的场景，`:530`），`runHdcCheckedAsync` 是加了 `throwOnError` 的便捷执行。这也解释了全文件混用 `runSync(hdcCommandForDevice([...]))` 与 `runHdcCheckedAsync([...])` 的原因：**需要看 stdout 语义的地方就不该用 throw 版**（如 `installApp` 的 `error` 判定、`stopApp` 的 `force-stop`）。

**常见误解**。误以为 `runHdcCheckedAsync` 是「checked = 校验输出」。它只校验**退出码**（`throwOnError: true`），不校验 stdout。所以凡是用它的地方（`aa start` `:335`、`aa detach` `:419`、`snapshot_display` `:88`）都还得自己再看一眼 stdout。

---

### 阶段 H：截图与其余杂项

**做什么**。`takeScreenshot`（[`ohos_device.dart:86`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L86)）：

```dart
const remotePath = '/data/local/tmp/flutter_screenshot.jpeg';           // :87
await runHdcCheckedAsync(['shell','snapshot_display','-f', remotePath]); // :88
await _processUtils.run(
  hdcCommandForDevice(<String>['file recv', remotePath, outputFile.path]), // :90  ← 缺陷
  throwOnError: true);
await runHdcCheckedAsync(['shell','rm', remotePath]);                    // :93
```

**`:90` 的参数切分缺陷（重点结论）**。这里的写法把**子命令和第一个参数塞进同一个字符串**：`'file recv'` 是一个 argv 元素，最终进程收到的是

```
argv = [ <hdcPath>, '-t', <deviceId>, 'file recv', '/data/local/tmp/flutter_screenshot.jpeg', <local> ]
```

判断依据：
1. `ProcessUtils.run`（[`base/process.dart:151`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/process.dart#L151)）把 `List<String> cmd` 原样交给 `ProcessManager.run`，中间**没有任何 join/split**（`_DefaultProcessUtils.run` 在 `base/process.dart` 直接透传）。
2. `runInShell` 默认 `false`，且 flutter_tools 从不在 `ProcessUtils` 层设置它（唯一的 `runInShell: true` 在 [`base/os.dart:576`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/os.dart#L576)，与 hdc 无关）。`ErrorHandlingProcessManager.run`（[`base/error_handling_io.dart:617`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/error_handling_io.dart#L617)）也只是透传 `runInShell`。
3. 因此 `'file recv'` 里的空格**不会被 shell 解析**，它就是一个含空格的单个参数。

**结论**：hdc 收到的是子命令 `"file recv"`（含空格），不是 `file` + `recv`。hdc 的子命令表里没有这个条目，会报未知命令/参数错误；由于 `throwOnError: true`，`takeScreenshot` 会抛 `ProcessException`，**截图功能在 OHOS 上不可用**。

**这是缺陷而非设计的证据**：同文件 `_installApp` 里对应写法是**正确拆开**的——`<String>['file', 'send', file.path, targetPath]`（`:120`、`:126`）。同一语义（hdc 的 file 子命令）在同一文件里两种写法，`file send` 正确、`file recv` 错误，属笔误。正确写法应为 `<String>['file', 'recv', remotePath, outputFile.path]`。

**隐患的边界**：仅影响 `flutter screenshot --type=device`（以及 IDE 的「设备截图」动作），不影响安装/启动/调试。测试也没覆盖——`ohos_device_test.dart` 的两个用例都只走 `startApp`，`takeScreenshot` 无任何 OHOS 单测。

**与 Android 对比**：Android 是 `screencap -p /data/local/tmp/flutter_screenshot.png` + `adb pull <remote> <local>`（[`android_device.dart:882`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L882) / `:884`，方法在 `:880`）。OHOS 把 `screencap -p` 换成 `snapshot_display -f`、把 `pull` 换成 `file recv`，结构同构但**命令名与 flag 全不同**（`-p` vs `-f`）。另外 OHOS 的远端后缀是 `.jpeg` 而 Android 是 `.png`。

**为什么用 `snapshot_display` 而不是截图 API**。`snapshot_display` 是 `hidumper`/`screenshot` 家族里能在 shell 下直接落盘的命令，避免引入额外进程与 base64 回传。工具链选择「设备落盘 → 拉回 → 删远端」三段式，和 Android 的 `screencap`/`pull` 完全一样的心智。

---

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
|---|------|------|------|------|
| 1 | `OhosDevice` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L29) | dart | 本流程入口：`Device` 的鸿蒙实现 |
| 2 | `OhosDevices` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:18`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L18) | dart | 设备发现器，继承 `PollingDeviceDiscovery` |
| 3 | `pollingGetDevices` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:44`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L44) | dart | 执行 `hdc list targets` 并解析 |
| 4 | `getHdcCommandCompat` | [`packages/flutter_tools/lib/src/ohos/hdc_server.dart:45`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L45) | dart | 唯一的 `-t <id>` / `-s <server>` 组装点 |
| 5 | `HDC_SERVER_KEY` | [`packages/flutter_tools/lib/src/ohos/hdc_server.dart:11`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L11) | dart | 远程 hdc server 环境变量名 |
| 6 | `getHdcServerHost` | [`packages/flutter_tools/lib/src/ohos/hdc_server.dart:29`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L29) | dart | 供 `vmservice` 改写 WebSocket 主机 |
| 7 | `_getHdcPath` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:25`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L25) | dart | hdc 候选路径三级顺序 |
| 8 | `OhosSdk` | [`packages/flutter_tools/lib/src/ohos/ohos_sdk.dart:105`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L105) | dart | OpenHarmony SDK，`hdcPath` 转发到 `_getHdcPath` |
| 9 | `appliesToHostPlatform` | [`packages/flutter_tools/lib/src/ohos/ohos_workflow.dart:21`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_workflow.dart#L21) | dart | 设备发现的门禁条件 |
| 10 | `isOhosEnabled` | [`packages/flutter_tools/lib/src/features.dart:30`](../../../flutter_ohos/packages/flutter_tools/lib/src/features.dart#L30) | dart | 恒 true，所以门禁形同虚设 |
| 11 | `_kTargetLinePattern` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:72`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L72) | dart | 判定「像设备 ID」的正则 |
| 12 | `parseHdcDeviceOutput` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:83`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L83) | dart | 设备行/诊断行分流（有单测） |
| 13 | `_parseHdcDeviceOutput` | [`packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart:103`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L103) | dart | 实例侧包装，diagnostics 出参此处被丢弃 |
| 14 | `_installApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:99`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L99) | dart | 安装命令序列生成与执行 |
| 15 | `targetPath` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:110`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L110) | dart | 设备侧暂存目录（无前导斜杠） |
| 16 | `hspCmds` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:111`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L111) | dart | HSP 先于 HAP 落盘的原因 |
| 17 | `bm` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:127`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L127) | dart | `shell bm install -p`：鸿蒙替代 `pm install` 的关键命令 |
| 18 | `installApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:391`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L391) | dart | 部署入口，含卸载重试链；`H-BUILD-TO-DEPLOY` 落点 |
| 19 | `isAppInstalled` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:145`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L145) | dart | `shell "bm dump -n <bundle>"`（带内层引号） |
| 20 | `_properties` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:472`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L472) | dart | `shell param get` 的一次性属性表 |
| 21 | `parseHdcDeviceProperties` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:485`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L485) | dart | 按 `k=v` 解析，首个 `=` 切分 |
| 22 | `targetPlatform` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:428`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L428) | dart | 由 `const.product.cpu.abilist` 映射 `ohos_arch` |
| 23 | `startApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:212`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L212) | dart | 编排构建/安装/拉起/等调试器 |
| 24 | `start-paused` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:321`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L321) | dart | `--pb start-paused true` 注入 |
| 25 | `route` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:326`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L326) | dart | `--ps route <r>`，Dart→ArkTS 的唯一参数通道 |
| 26 | `trace-systrace` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:333`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L333) | dart | `--pb trace-systrace true` 注入 |
| 27 | `aa` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:313`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L313) | dart | `aa start -a <ability> -b <bundle>` |
| 28 | `stopApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:414`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L414) | dart | `aa detach` + `aa force-stop` 双命令 |
| 29 | `detach` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:419`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L419) | dart | `aa detach -b <bundle>`，失败会挡住后续 force-stop |
| 30 | `force-stop` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:422`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L422) | dart | `aa force-stop <bundle>`（位置参数，无 `-b`） |
| 31 | `uninstallApp` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:445`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L445) | dart | `hdc uninstall <bundle>`，宿主侧动词 |
| 32 | `getDiagnostics` | [`packages/flutter_tools/lib/src/device.dart:447`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L447) | dart | 基类默认返回空 list，OHOS 未 override，故诊断行被丢弃 |
| 33 | `hdcCommandForDevice` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:455`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L455) | dart | 只组装 argv，不执行 |
| 34 | `runHdcCheckedAsync` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:459`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L459) | dart | 组装 + `throwOnError: true` 执行 |
| 35 | `portForwarder` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:190`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L190) | dart | `hdcPath == null` 时返回 null |
| 36 | `OhosDevicePortForwarder` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:503`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L503) | dart | 本流程出口：`fport` 实现 |
| 37 | `forwardedPorts` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:524`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L524) | dart | `fport ls` 解析成 `ForwardedPort` |
| 38 | `getOneRandomPort` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:566`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L566) | dart | 50000..65534 随机 host 端口 |
| 39 | `forward` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:573`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L573) | dart | `fport tcp:<host> tcp:<device>` |
| 40 | `unforward` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:611`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L611) | dart | `fport rm tcp:<host> tcp:<device>` |
| 41 | `getLogReader` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:67`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L67) | dart | 惰性单例/过去日志双 reader |
| 42 | `HdcLogReader` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:635`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L635) | dart | `hdc hilog` 日志读取器 |
| 43 | `createLogReader` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:639`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L639) | dart | `-v time` / `-e flutter` 二选一 |
| 44 | `_logFormat` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:690`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L690) | dart | hilog 行格式正则 |
| 45 | `_allowedTags` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:692`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L692) | dart | 四条日志白名单 |
| 46 | `provideVmService` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:773`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L773) | dart | 空实现，无按 pid 收敛 |
| 47 | `clearLogs` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:49`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L49) | dart | `shell hilog -r` |
| 48 | `takeScreenshot` | [`packages/flutter_tools/lib/src/ohos/ohos_device.dart:86`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L86) | dart | `snapshot_display -f` + `file recv` |
| 49 | `PollingDeviceDiscovery` | [`packages/flutter_tools/lib/src/device.dart:461`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L461) | dart | 4s 轮询 / 30s 首轮超时（OHOS 未用） |
| 50 | `ProtocolDiscovery` | [`packages/flutter_tools/lib/src/protocol_discovery.dart:15`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L15) | dart | 从日志流抓 URI 的唯一实现 |
| 51 | `_forwardPort` | [`packages/flutter_tools/lib/src/protocol_discovery.dart:131`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L131) | dart | 调 forwarder 并改写 URI 端口 |
| 52 | `kVMServiceMessageRegExp` | [`packages/flutter_tools/lib/src/globals.dart:294`](../../../flutter_ohos/packages/flutter_tools/lib/src/globals.dart#L294) | dart | 抓 VM Service URI 的正则 |
| 53 | `connectToVmService` | [`packages/flutter_tools/lib/src/vmservice.dart:349`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L349) | dart | 上游建连入口（本流程消费点） |
| 54 | `_defaultOpenChannel` | [`packages/flutter_tools/lib/src/vmservice.dart:99`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L99) | dart | WebSocket 连接，含 hdc server 主机改写 |
| 55 | `connect` | [`packages/flutter_tools/lib/src/resident_runner.dart:231`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L231) | dart | 两次 `connectToVmService`（探活 + 正式）所在函数 |
| 56 | `connectToVmService` | [`packages/flutter_tools/lib/src/resident_runner.dart:263`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L263) | dart | 探活调用：只要 `logger`，随后 dispose |
| 57 | `EXTRA_INITIAL_ROUTE` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbilityLaunchConfigs.ets:31` | ets | `"route"` 键名的 ArkTS 侧定义 |
| 58 | `getInitialRoute` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/ohos/FlutterAbility.ets:393` | ets | 读 `Want.parameters['route']`，与 #25 成对 |
| 59 | `fromWant` | `engine/src/flutter/shell/platform/ohos/flutter_embedding/flutter/src/main/ets/embedding/engine/FlutterShellArgs.ets:65` | ets | 把 `--pb/--ps` 转成引擎开关，与 #24/#26 成对 |
| 60 | `APP_LOG_TAG` | [`engine/src/flutter/shell/platform/ohos/ohos_logging.h:12`](../../../flutter_ohos/engine/src/flutter/shell/platform/ohos/ohos_logging.h#L12) | cpp | hilog 的 tag 定义，日志抓取链的设备侧起点 |
| 61 | `AndroidDevices` | [`packages/flutter_tools/lib/src/android/android_device_discovery.dart:27`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device_discovery.dart#L27) | dart | 对比：`adb devices -l` |
| 62 | `installApp` | [`packages/flutter_tools/lib/src/android/android_device.dart:408`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L408) | dart | 对比：`adb install -t -r` |
| 63 | `AndroidDevicePortForwarder` | [`packages/flutter_tools/lib/src/android/android_device.dart:1268`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1268) | dart | 对比：`adb forward` |
| 64 | `AdbLogReader` | [`packages/flutter_tools/lib/src/android/android_device.dart:1056`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1056) | dart | 对比：`adb logcat`，含真实 pid 过滤 |

---

## 5. 三语言边界说明（本流程纯 Dart，不跨 ArkTS 边界）

**结论：本流程的代码 100% 是 Dart，运行在宿主机（Windows/Linux/macOS）上，进程边界只跨界到「`hdc` 可执行文件」这一层，不跨 ArkTS/NAPI 边界，也不跨 C++ 边界。**

三条边界逐一说明：

1. **Dart ↔ 宿主进程（`hdc`）**：这是本流程**唯一**真实的跨界。`getHdcCommandCompat`（[`hdc_server.dart:45`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L45)）产出一个 `List<String>`，交给 `ProcessManager` `execve`。越过这条边之后的所有事情（`bm install` 怎么解包、`aa start` 怎么建 ability、`hilog` 怎么写环形缓冲）都在设备侧，主机侧代码**只看 stdout/stderr/exitCode**，没有任何结构化返回。这与 Android 版对 `adb` 的关系完全同构。

2. **Dart ↔ ArkTS（Want 参数）**：这是**接口耦合而非语言边界穿越**。Dart 侧的 `cmd.addAll(<String>['--ps', 'route', route])`（[`ohos_device.dart:326`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L326)）只是往 `aa` 的参数表里塞了三个字符串；真正把它们读出来的是设备上的 ArkTS：`aa` 把 `--ps route <r>` 变成 `Want.parameters['route'] = <r>`，再由 `FlutterAbility.getInitialRoute()`（`FlutterAbility.ets:393`）读取，键名常量定义在 `FlutterAbilityLaunchConfigs.ets:31`（`EXTRA_INITIAL_ROUTE = "route"`）。同理 `--pb start-paused true`（[`ohos_device.dart:321`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L321)）→ `FlutterShellArgs.fromWant`（`FlutterShellArgs.ets:65`，键名常量 `ARG_KEY_START_PAUSED`）→ 引擎开关。
   - **为什么不算跨边界**：两侧没有共享内存、没有函数调用、没有 NAPI 导出。唯一的契约是**「字符串键的名字」和「`--pb`/`--ps` 的类型区分」**。这个契约是**无类型、无编译期校验**的：Dart 侧写错一个字母（例如 `--ps Route`），编译通过、命令成功、`getInitialRoute()` 返回空串，App 静默从 `/` 启动。这是本流程最脆弱的接缝，只有 `ohos_device_test.dart` 里的 argv 字面断言（`'--ps','route','/animation'`）能拦住。
   - **为什么语言后缀是 `ets`**：读取侧是 ArkTS 文件，但**本流程没有修改、也没有链接**它们，只是「按名字约定发送参数」。

3. **Dart ↔ C++（hilog 文本）**：调试通道看起来跨了引擎，实际也没有。引擎/VM 把 `The Dart VM service is listening on http://...` **写进 hilog**（tag 定义见 `ohos_logging.h:12`），Dart 侧只是把 `hilog` 的 stdout 当**文本**正则匹配（[`globals.dart:294`](../../../flutter_ohos/packages/flutter_tools/lib/src/globals.dart#L294)）。没有任何 ABI、没有 socket 握手、没有共享结构体。所以这是「两个进程通过日志文件格式通信」——最松的耦合，也解释了为什么 URI 抓取会因为日志级别/域过滤（README.md:153-158 的 `hilog -b X`）而失效。

**为什么本流程天然不跨 ArkTS 边界**：部署/启动/调试是**宿主侧编排**问题——它要在「App 还没跑起来」的时刻起作用，此时 ArkTS 运行时根本不存在。任何需要在 ArkTS 里执行的逻辑（读 Want、建引擎、开 surface）都必须推给 FLOW-05。工具链能做的极限就是「把正确的 Want 参数塞进 `aa start`」，一步都不能多。

---

## 6. 与 Android/iOS 实现的差异（本流程重点）

### 6.1 命令级对照表（必须具体到命令名与参数）

| 环节 | Android（`adb`） | OHOS（`hdc` / `aa` / `bm`） | 差异要点 |
|---|---|---|---|
| 枚举设备 | `adb devices -l`（[`android_device_discovery.dart:68-:72`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device_discovery.dart#L68-L72)） | `hdc list targets`（[`ohos_device_discovery.dart:50`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L50)） | hdc **没有 `-l`**，输出无 model/product 列；因此 `OhosDevice.name` 只能是 deviceId 本身（[`ohos_device.dart:187`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L187)） |
| 选设备 | 每条命令带 `-s <serial>`（[`android_device.dart:256`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L256)） | 每条命令带 `-t <connectKey>`（[`hdc_server.dart:47`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/hdc_server.dart#L47)） | `-t` 是 hdc 的选择器；**远程 server 模式下改 `-s <host>:<port>`**——`-s` 在 hdc 里表示 server 地址，与 adb 的 `-s` 语义完全不同，极易误用 |
| 起 server | `adb start-server`（[`android_device.dart:330`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L330)） | **无对应命令**；server 需人工 `hdc kill; hdc -s <ip>:8710 -m`（README.md:126-127） | OHOS 侧工具链不管理 server 生命周期 |
| 安装 | `adb install -t -r [--user U] <apk>`（[`android_device.dart:443-:450`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L443-L450)） | `hdc shell rm -rf <dir>` → `hdc shell mkdir <dir>` → `hdc file send <hsp…> <dir>` → `hdc file send <hap> <dir>` → **`hdc shell bm install -p <dir>`** → `hdc shell rm -rf <dir>`（[`ohos_device.dart:123-:128`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L123-L128)） | Android 一条命令搞定；OHOS 必须**先推文件再让设备侧装**，因为 `bm` 只吃设备本地路径。`-p` 表示「按目录批量安装」 |
| 查询是否已安装 | `adb shell pm list packages <id>`，比对 `package:<id>`（[`android_device.dart:386-:394`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L386-L394)） | `hdc shell "bm dump -n <bundle>"`，`stdout.contains(bundle)` 为真 / 含 `error: failed to get information` 为假 / 其它 `throwToolExit`（[`ohos_device.dart:147-:161`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L147-L161)） | OHOS 用 `bm dump` 打印整份 bundle 信息（远比 `pm list` 重），且**三分支判定**：未知输出直接 `throwToolExit('unknown result for bm dump.')` |
| 卸载 | `adb uninstall [--user U] <pkg>`（[`android_device.dart:497-:501`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L497-L501)） | `hdc uninstall <bundle>`（[`ohos_device.dart:446`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L446)） | 都是**宿主侧动词**，不套 `shell`；参数风格接近 |
| 启动 | `adb shell am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -f 0x20000000 … <pkg>/<activity>`（[`android_device.dart:625-:629`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L625-L629) 起） | `hdc shell aa start -a <mainElement> -b <bundleName>`（[`ohos_device.dart:311-:319`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L311-L319)） | `am` 用 `-a/-c/-f` 描述 Intent，`aa` 用 `-a/-b` 描述 ability 与 bundle；OHOS **无 `-c`/`-f`**，也无「launchActivity 字符串」概念（拆分成了 `-a` + `-b` 两个参数） |
| 字符串参数 | `--es route <v>`（[`android_device.dart:636`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L636)） | `--ps route <v>`（[`ohos_device.dart:326`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L326)） | `--es`(extra string) → `--ps`(parameter string) |
| 布尔参数 | `--ez start-paused true`（[`android_device.dart:684`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L684)） | `--pb start-paused true`（[`ohos_device.dart:321`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L321)） | `--ez`(extra boolean) → `--pb`(parameter boolean) |
| 停止 | `adb shell am force-stop <pkg>`（[`android_device.dart:751-:756`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L751-L756)） | `hdc shell aa detach -b <bundle>` **然后** `hdc shell aa force-stop <bundle>`（[`ohos_device.dart:419`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L419) / `:422`） | OHOS 多一步 `detach`；且 `detach` 带 `-b`、`force-stop` 不带，参数风格不统一 |
| 清日志 | `adb logcat -c`（[`android_device.dart:784`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L784)） | `hdc shell hilog -r`（[`ohos_device.dart:51`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L51)） | `-c`(clear) → `-r`(reset) |
| 流式日志 | `adb shell -x logcat -v time`（[`android_device.dart:1080`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1080)） | `hdc shell hilog -v time`（[`ohos_device.dart:651`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L651)） | OHOS **没有 `-x`**（adb 的 `-x` 是「强制走 shell」的历史兼容开关） |
| 过去日志 | `logcat -v time -T <lastTs>`（[`android_device.dart:1087-:1093`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1087-L1093)） | `hilog -e flutter`（[`ohos_device.dart:648`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L648)） | OHOS 无时间游标，退化成关键字过滤 |
| 端口转发-建立 | `adb forward tcp:<host> tcp:<device>`（[`android_device.dart:1333-:1340`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1333-L1340)） | `hdc fport tcp:<host> tcp:<device>`（[`ohos_device.dart:578`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L578)） | 动词 `forward` → `fport` |
| 端口转发-列举 | `adb forward --list`（[`android_device.dart:1295`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1295)） | `hdc fport ls`（[`ohos_device.dart:530`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L530)） | `--list` → 子命令 `ls` |
| 端口转发-删除 | `adb forward --remove tcp:<host>`（[`android_device.dart:1390-:1392`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1390-L1392)） | `hdc fport rm tcp:<host> tcp:<device>`（[`ohos_device.dart:613-:618`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L613-L618)） | OHOS 删除要**同时给两端**，Android 只给 local |
| 截图 | `adb shell screencap -p <remote.png>` + `adb pull`（[`android_device.dart:882`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L882)/`:884`） | `hdc shell snapshot_display -f <remote.jpeg>` + `hdc file recv`（[`ohos_device.dart:88`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L88)/`:90`） | 命令与 flag 全换；且 `file recv` 写法有缺陷（见阶段 H） |
| 属性 | `adb shell getprop`，格式 `[k]: [v]`（`parseAdbDeviceProperties`，[`android_device.dart:902`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L902)） | `hdc shell param get`，格式 `k=v`（[`ohos_device.dart:475`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L475)，解析 `:485`） | Observed 分隔符与键值包裹方式完全不同 |
| 附加调试 | 无对应步骤 | `hdc shell aa attach -b <bundle>`（[`ohos_device.dart:365-:372`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L365-L372)） | 鸿蒙独有，语义未文档化 |

### 6.2 结构性差异（比命令名更重要）

**(1) 失败判定的方向相反。** Android 的 `am start` 会有明确 stderr 与退出码，代码里查的是 `result.contains('Error: ')`（[`android_device.dart:703`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L703)，注意大写 E + 空格）。OHOS 的 `aa start` **退出码恒 0**，代码注释明写 `This invocation returns 0 even when it fails.`（[`ohos_device.dart:336`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L336)），于是判定改成 `result.toLowerCase().contains('error')`（`:337`）——**大小写不敏感**，且会误伤正文含 `error` 的正常输出（例如 ability 打印了一条包含 `error` 的业务日志）。`bm install` 同理（`_installApp` `:134`，那里却是**大小写敏感**的小写 `error`）。同一个文件里两种判定严格度不一致。

**(2) 「已装则重装」的时序相反。**
- Android：`_installApp` 先试（[`android_device.dart:416`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L416)）→ 失败 → 才 `isAppInstalled`（`:417`）→ 已装则卸载重装（`:420-:428`）。
- OHOS：`isAppInstalled` 先查并缓存（[`ohos_device.dart:392`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L392)）→ `_installApp`（`:394`）→ 失败后用缓存值决定是否卸载重装（`:398`）。
- 后果：OHOS 每次 `flutter run` 都固定多一次 `bm dump -n`（较重的 `bm dump` 而不是轻量 `pm list`）；好处是避免「第一次安装把设备状态改了、再查就查不准」的竞态。

**(3) 端口转发器几乎逐行照抄，只有动词不同。** 对比 `AndroidDevicePortForwarder`（[`android_device.dart:1268`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1268)）与 `OhosDevicePortForwarder`（[`ohos_device.dart:503`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L503)）：`_extractPort`（两边同名同实现）、`forwardedPorts` 的 `startsWith(_deviceId)` + `split('tcp:')` + 长度 3 校验、`dispose` 逐个 `unforward` —— **结构完全一致**。差异只有三处：`forward --list`→`fport ls`、`forward`→`fport`、`forward --remove`→`fport rm`（且多一个参数）。**OHOS 版多了一个 Android 没有的 `getOneRandomPort()`**（`:566`），因为 Android 的 `forward` 支持 `hostPort ??= 0` 让 adb 自动分配（[`android_device.dart:1332`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1332)）。

**(4) iOS 走的是完全不同的抽象。** iOS 模拟器用 `simctl install <deviceId> <appPath>`（[`ios/simulators.dart:205-:214`](../../../flutter_ohos/packages/flutter_tools/lib/src/ios/simulators.dart#L205-L214)）与 `simctl launch`（`:249`），真机用 `devicectl device install app --device <id> <path> --json-output <file>`（[`ios/core_devices.dart:450-:461`](../../../flutter_ohos/packages/flutter_tools/lib/src/ios/core_devices.dart#L450-L461)）——**没有端口转发的概念**（模拟器与宿主同一网络栈），调试靠 `iosDeployDebugger`/LLDB 直连。所以「hdc fport 对应 adb forward」这条类比只对 Android 成立，iOS 压根没有这一层。

**(5) 日志过滤能力倒挂。** Android 的 `AdbLogReader` 有 `_fatalLog`（[`android_device.dart:1173`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1173)）、`_filteredMessagees` 黑名单（`:1162-:1170`）、`_fatalCrash` 真实状态机（`:1230` 置 true）、`provideVmService` 按 pid 收敛（`:1116`）。OHOS 的 `HdcLogReader` **全部缺失**：`_fatalCrash` 从不置 true、无黑名单、`provideVmService` 空实现（[`ohos_device.dart:773`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L773)）。也就是说**鸿蒙侧的日志噪声显著高于 Android 侧**，且崩溃日志不保证完整。

---

## 7. 与其他流程的衔接

本流程**只使用**下方列出的冻结 handoff 锚点；未列出的方向不作契约声明。

- **FLOW-02 → 本流程（`H-TOOL-TO-BUILD`，in）**：`flutter run` 的控制流是**设备层驱动构建层**。`startApp` 在 `!prebuiltApplication` 时反向调 `ohosBuilder?.buildHap(...)`（[`packages/flutter_tools/lib/src/ohos/ohos_device.dart:262`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L262)），把 `OhosBuildInfo`（单架构 `OhosArch`、`enableImpellerFlag`、`shouldCodesign: true`）与 `target: mainPath ?? 'lib/main.dart'` 交给构建器，构建完再 `getPackageForPlatform` 重新取包（`:273-:278`）。**这条边说明「构建」不是 run 的前置步骤**，而是 run 内部的一次子调用。

- **FLOW-02 → 本流程（`H-BUILD-TO-DEPLOY`，in）**：本流程消费的部署输入是「**一个已签名、且路径已存在的 HAP 文件**」。契约的产出方是 `OhosProject.getSignedFile`（[`packages/flutter_tools/lib/src/project.dart:1265`](../../../flutter_ohos/packages/flutter_tools/lib/src/project.dart#L1265)），消费点是 `_installApp` 里的 `globals.fs.file(hap.applicationPackage.path)` + `existsSync()` 检查（[`ohos_device.dart:104-:107`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L104-L107)）。**契约内容只有「路径 + 文件存在」**，工具链不解包、不校验签名、不看 HAP 内部结构；`hspModules` 的 HSP 也一样走 `getSignedFile(type: hsp)`（`:113`）后 `file send`（`:120`）。签名失败会以「文件不存在」或「`bm install` 报错」的形式在本流程暴露，而不是在构建阶段。

- **本流程 → FLOW-04（无冻结 anchor_id）**：`aa start` 成功之后，设备侧 `FlutterAbility` 才会去建引擎；这条连接在 INDEX 的全景图里是**无标签实线**（`F03 --> F04`）。**本流程不声称拥有该 handoff**，只在概念上说明：`aa start` 的返回值只代表「ability 已被系统接受启动」，与「引擎是否建成功」无关——引擎失败会在 hilog 里表现为 `getInitialRoute` 之后的 native 错误，本流程的唯一补救是 `LaunchResult.failed()`（等不到 VM Service URI）。

- **本流程内部的上游耦合（非跨流程 handoff，但必须记录）**：`connectToVmService`（[`packages/flutter_tools/lib/src/vmservice.dart:349`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L349)）与 [`resident_runner.dart:263`](../../../flutter_ohos/packages/flutter_tools/lib/src/resident_runner.dart#L263)/`:303` 是**上游 flutter_tools** 的代码，不属任何 FLOW 的 scope。本流程只是把 `LaunchResult.vmServiceUri`（[`ohos_device.dart:381`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L381)）交给它，并依赖 [`vmservice.dart:151-154`](../../../flutter_ohos/packages/flutter_tools/lib/src/vmservice.dart#L151-L154) 里那处 **OHOS 专有的 URL 主机改写**（`getHdcServerHost()`）——这是上游文件里唯一为本平台开的洞，**不属 FLOW-03 的 scope_in，但离开它远程调试不通**，故在此显式标注，供 FLOW-01 的地图复核。

---

## 8. open_questions

（本节与 front-matter 的 `open_questions` 是**同一份 19 条**，仅顺序不同：此处按「影响面」重排并补上判断依据，便于后续实测；front-matter 按「发现顺序」排列。）

**P0 —— 会让功能直接不可用**

1. **`takeScreenshot` 的 `file recv` 参数切分**（[`ohos_device.dart:90`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L90)）。判断：`ProcessUtils.run`（[`base/process.dart:151`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/process.dart#L151)）不做 join/split、`runInShell` 恒 false，故 `'file recv'` 是含空格的单个 argv，hdc 会拒收。**结论：截图功能在 OHOS 上不可用**，属同文件 `file send`（`:120`/`:126`）正确写法的笔误。建议改成 `['file','recv',remotePath,outputFile.path]` 并补一条 `ohos_device_test.dart` 用例。

2. **`stopApp` 的 `aa detach` 失败会阻断 `aa force-stop`**（`:419` vs `:422`）。`detach` 用 `runHdcCheckedAsync`（`throwOnError: true`），一旦设备不支持 `aa detach` 就抛异常，`force-stop` 永不执行，于是**旧进程不被杀掉**，随后 `installApp` 覆盖安装会因进程占用而失败，或新进程复用旧引擎。

**P1 —— 语义不自洽或注释与代码矛盾**

3. **`forward` 的 `hostPort == 0` 双路径矛盾**（`:574-:575` vs `:593-:600`）。注释说 hdc 不接受 0，代码却保留了「0 → 从 stdout 解析自动分配」的 adb 式分支；且 `??=` 不处理 0。需要实机确认 hdc `fport tcp:0` 的行为，再决定是删注释还是删分支。

4. **`_installApp` 的 `throwOnError: true` 让 `exitCode != 0` 分支不可达**（`:133-:134`）。[`base/process.dart:488`](../../../flutter_ohos/packages/flutter_tools/lib/src/base/process.dart#L488) 会先抛。于是「重试链」只由 `stdout.contains('error')` 触发，而该判定**大小写敏感**，与 `startApp` 的 `toLowerCase().contains('error')`（`:337`）不一致。

5. **`_installApp` 的返回值只看最后一条清理命令**（`:141`）。`result` 在 for 循环里被覆盖（`:132-:140`），`bm install` 之后还有一条 `shell rm -rf`；若中间步骤「退出码 0 且无小写 error」地静默失败，会被清理命令的成功掩盖。

6. **`installApp` 的重试时序与 Android 相反**（`:392` vs [`android_device.dart:417`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L417)）。OHOS 在**第一次安装之前**就查 `isAppInstalled` 并缓存为 `wasInstalled`，Android 是在**第一次安装失败之后**才查。OHOS 这让一次额外的 `bm dump`（比 `pm list` 重得多）成为每次 run 的常态开销，但避免了「刚装上又被判未安装」的竞态。是性能取舍还是移植偏差。

7. **`getOneRandomPort` 的取值与冲突处理**（`:566-:570`）。`min + Random().nextInt(max - min)` 实际返回 50000..65534（65535 取不到），不种子化、不做占用检测；连续多次 `forward` 撞端口时只靠 hdc 报错兜底，无重试。

**P2 —— 能力缺口（不影响主链路，但影响体验/排障）**

8. **诊断行被丢弃**：`_parseHdcDeviceOutput` 有 `diagnostics` 出参（`:103`），`pollingGetDevices` 不传（`:62`），`OhosDevices` 不 override `getDiagnostics`（默认空，[`device.dart:447`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L447)）。用户看不到 `Unauthorized` / `[Fail]Connect failed`。

9. **`HdcLogReader._fatalCrash` 死代码**（`:711` 初始化、`:738` 复位、无置 true 点）。对比 `AdbLogReader` 在 [`android_device.dart:1230`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1230) 置 true。崩溃日志聚合分支（`:726-:740`）永不进入。

10. **`HdcLogReader.provideVmService` 空实现**（`:773`）。对比 `AdbLogReader` 同名方法（[`android_device.dart:1116`](../../../flutter_ohos/packages/flutter_tools/lib/src/android/android_device.dart#L1116)）会用 VM pid 收敛日志。

11. **`OhosDevices.pollingGetDevices` 忽略 `timeout` 参数**（`:44`）。基类会传 4s/30s（[`device.dart:464-465`](../../../flutter_ohos/packages/flutter_tools/lib/src/device.dart#L464-L465)），OHOS 侧无超时保护。

12. **等 VM Service URI 无超时**（[`ohos_device.dart:352`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device.dart#L352)）。`ProtocolDiscovery.uri`（[`protocol_discovery.dart:72`](../../../flutter_ohos/packages/flutter_tools/lib/src/protocol_discovery.dart#L72)）只在流关闭时以 `null` 结束，`flutter run` 可能无限挂起。

**P3 —— 需要作者/设备确认的意图问题**

13. **`aa attach -b <bundle>` 的目的**（`:365-:372`）。无注释、无测试、Android 路径无对应步骤、失败只 `printWarning`。

14. **`isAppInstalled` 的内层双引号**（`:149`）。`'shell', '"bm dump -n $bundleName"'` 依赖「hdc 把 shell 后的 argv 拼成一条字符串交给设备 sh 二次解析」；若某版本改逐参数转义，引号变字面量即失败。与同文件其余 shell 调用风格不一致。单测只断言 argv 字面（`ohos_device_test.dart`）。

15. **`getHdcCommandCompat(_ohosSdk!, '', [...])` 传空 device id**（[`ohos_device_discovery.dart:50`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_device_discovery.dart#L50)），最终 argv 含空串 `-t ''`。hdc 是否接受未验证；若应当「不传 `-t`」，则 `getHdcCommandCompat` 缺少「无目标」分支。

16. **`_installApp` 的 `targetPath` 无前导斜杠**（`:110` `data/local/tmp/...`）而 `takeScreenshot` 有（`:87` `/data/local/tmp/...`）。依赖 hdc shell 的 cwd 为 `/`。

17. **`sdkVersionMap` 被 `OhosSdk` 与 `HmosSdk` 共用且有语义差异**（[`ohos_sdk.dart:22`](../../../flutter_ohos/packages/flutter_tools/lib/src/ohos/ohos_sdk.dart#L22)，填充在 `:181` 与 `:346`）。两者同时存在时后写覆盖先写，可能让 `_getHdcPath` 用错版本号（与 FLOW-02 记录的是同一风险，此处从部署侧再次命中）。

18. **远端截图后缀 `.jpeg`**（`:87`）是否与 `snapshot_display -f` 的实际编码一致，未验证。

19. **`fport ls` 的输出列顺序**（`:543-:552` 假定 `tcp:<host>` 在前、`tcp:<device>` 在后）。若 hdc 打印 `device tcp:<d> tcp:<h>`，`forwardedPorts` 会把两端端口对调，`dispose()` 时 `fport rm` 删错端口。
