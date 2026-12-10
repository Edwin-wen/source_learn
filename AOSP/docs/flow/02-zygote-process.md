---
doc_id: FLOW-02
title: zygote fork → 应用进程诞生
owner: flow-zygote
status: done
confidence: high
scope_in:
  - "app_process 入口（main 参数解析、AppRuntime 构造）"
  - "AndroidRuntime::start（VM 创建、ZygoteInit.main 调用）"
  - "ZygoteInit.main / preload / ZygoteServer.runSelectLoop"
  - "socket 请求协议（ZygoteProcess 拼装 ↔ ZygoteConnection/ZygoteArguments 解析）"
  - "ForkCommon / nativeForkAndSpecialize / SpecializeCommon"
  - "handleChildProc → RuntimeInit → ActivityThread.main 之间"
  - "进程创建失败的重试与错误上报（ZygoteProcess / ProcessList）"
scope_out:
  - "init 阶段细节、init.rc 解析、zygote service 定义（见 FLOW-01）"
  - "Activity 生命周期、ATMS 派发（见 FLOW-03）"
  - "Binder 驱动内部、servicemanager 实现（见 FLOW-04）"

entry_anchor: "main @ frameworks/base/cmds/app_process/app_main.cpp:173"
exit_anchor: "main @ frameworks/base/core/java/android/app/ActivityThread.java:8543"

handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-INIT-TO-ZYGOTE"
    from: "init 解析 init.rc 中 service zygote，fork + exec app_process"
    to: "app_process 的 main() 开始执行（app_main.cpp:173）"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-ZYGOTE-TO-APP"
    from: "zygote fork 完成，子进程经 RuntimeInit→ActivityThread.main，Binder 线程池就绪"
    to: "ActivityManagerService.attachApplicationLocked 收到 attachApplication"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-APP-TO-BINDER"
    from: "应用进程首次调用 Process.getServiceManager/获取系统服务"
    to: "servicemanager 收到 getService 请求"

open_questions:
  - "本树 runtime_libart.mk:172 把 dalvik.vm.usap_pool_enabled 默认置为 false，且未在 device/google/barbet 下找到覆盖；barbet 上 USAP 池是否实际启用无法仅凭源码断定，需 adb shell getprop dalvik.vm.usap_pool_enabled 实测。"
  - "handleChildProc 路径中没有字面 _exit；进程退出的 _exit 只发生在 AndroidRuntime::exit（AndroidRuntime.cpp:1331）。子进程的“不返回”是靠 runSelectLoop 提前 return + Looper.loop() 永久阻塞实现的，不是靠 _exit。"
  - "SpecializeCommon 调用的 selinux_android_setcontext 实现在 libselinux，本树未收录源码，其 domain 选择算法（seapp_contexts 匹配）未能逐行核实。"
  - "isolateAppData/isolateJitProfile/BindMountStorageDirs 的 tmpfs 覆盖与 bind mount 具体参数仅核实到调用点，未逐行展开。"
  - "USAP 池 refill 阈值与延迟由 DeviceConfig 与系统属性双源决定，ZygoteConfig 各默认值已核实，但运行期 DeviceConfig 推送值不可静态推断。"
  - "ProcessList 侧不存在“fork 失败立即重 fork N 次”的显式循环；发现的只有 catch 后 forceStopPackageLocked。上层调度器是否以及何时重试，属 FLOW-03 范围，未在本流程穷尽验证。"
---

## 1. 一句话总览

`init` 拉起的 `app_process` 通过 `AndroidRuntime::start` 创建一个**已预加载完 boot class、framework 资源、图形驱动且处于单线程状态**的 ART 虚拟机（即 zygote）；此后**每次应用进程诞生都不再创建虚拟机，而是 zygote 在 `runSelectLoop` 里 accept 到 socket 请求后 `fork()`**，子进程复用父进程地址空间（COW）与已初始化的 VM，由 `SpecializeCommon` 一步完成 uid/gid、mount namespace、SELinux、capabilities、nice name 的特化，最后经 `RuntimeInit.applicationInit` 反射调用 `ActivityThread.main`，在 `attach()` 中发出 `attachApplication` 把进程交给 AMS。

一句话：**zygote 用 fork 换取“零 VM 启动成本 + 全量 COW 共享”，代价是子进程必须继承一个单线程、受限 SELinux、受限 capability 的运行环境。**

---

## 2. 时序图

![02-zygote-process 流程图 1](./images/02-zygote-process-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant INI as init (FLOW-01)
    participant AP as app_process<br/>main() :173
    participant AR as AndroidRuntime<br/>start() :1189
    participant ZI as ZygoteInit<br/>main() :763
    participant ZS as ZygoteServer<br/>runSelectLoop() :394
    participant ZC as ZygoteConnection<br/>processCommand() :120
    participant ZP as ZygoteProcess (AMS 侧)<br/>:459
    participant NC as com_android_internal_os_Zygote<br/>ForkCommon() :2414
    participant SC as SpecializeCommon() :1898
    participant RI as RuntimeInit<br/>applicationInit() :374
    participant AT as ActivityThread<br/>main() :8543

    INI->>AP: fork + exec app_process --zygote
    AP->>AR: start("com.android.internal.os.ZygoteInit", args, true) :336
    AR->>AR: JNI_CreateJavaVM() :1148（整个进程唯一一次）
    AR->>ZI: CallStaticVoidMethod(ZygoteInit.main) :1298
    ZI->>ZI: startZygoteNoThreadCreation() :768 / preForkInit() :788
    ZI->>ZI: preload() :125 类+资源+HAL+图形驱动 → gcAndFinalize() :839
    ZI->>ZI: initNativeState() :844 → stopZygoteNoThreadCreation() :846
    ZI->>ZS: new ZygoteServer() :848 → registerServerSocketAtAbstractName("zygote")
    Note over ZI: 若 --start-system-server，先 forkSystemServer() :624<br/>该次 fork 不返回 zygote 主循环
    ZI->>ZS: runSelectLoop(abiList) :865

    rect rgb(235,245,255)
    Note over ZS: ── zygote 主循环（父进程侧）──
    loop 每次 poll 就绪
        ZS->>ZS: acceptCommandPeer() :199 → new ZygoteConnection
        ZS->>ZS: multipleForksOK = !isUsapPoolEnabled() && isIndefiniteThreadSuspensionSafe() :518
        ZS->>ZC: processCommand(this, multipleForksOK) :521
    end
    end

    rect rgb(255,245,235)
    Note over ZP,ZC: ── 请求协议：换行分隔的 argc + argv ──
    ZP->>ZP: startViaZygote 拼 --runtime-args/--setuid=... :653
    ZP->>ZP: msgStr = argc+"\n"+join(args,"\n")+"\n" :443
    ZP->>ZC: write(msgStr) → attemptZygoteSendArgsAndGetResult() :459
    ZC->>ZC: getCount() 读 argc :102 → ZygoteArguments.parseArgs() :279
    end

    rect rgb(240,255,240)
    Note over ZC,SC: ── fork 分岔点 ──
    ZC->>ZC: 安全检查 applyUidSecurityPolicy / capabilities 拒绝 :208
    ZC->>ZC: fdsToClose = {session socket, zygote socket}
    ZC->>NC: Zygote.forkAndSpecialize() :371 → nativeForkAndSpecialize() :2521
    NC->>NC: ZygoteHooks.preFork()（停 ART 守护线程、删 JIT 线程池）
    NC->>NC: ForkCommon() :2414 → pid = fork() :2468

    alt pid == 0（子进程）
        NC->>SC: SpecializeCommon(...) :2567
        SC->>SC: capabilities → mount ns → data 隔离 → setresgid :2008 → seccomp :2017
        SC->>SC: setresuid :2022 → selinux_android_setcontext :2134 → SetThreadName :2142
        SC->>SC: CallPostForkChildHooks :2167 → postForkCommon 重启守护线程
        SC-->>ZC: 返回 pid=0
        ZC->>ZC: setForkChild() / closeServerSocket() :270-272 → handleChildProc() :517
        ZC->>RI: ZygoteInit.zygoteInit() :922 → commonInit + nativeZygoteInit()
        RI->>RI: applicationInit() :374 → findStaticMain() 返回 Runnable
        RI-->>ZS: Runnable 沿调用栈返回
        ZS-->>ZI: runSelectLoop 在子进程中提前 return command :531
        ZI->>AT: caller.run() :878 → MethodAndArgsCaller → ActivityThread.main() :8543
    else pid > 0（zygote 父进程）
        NC-->>ZC: 返回 pid
        ZC->>ZC: handleParentProc(pid, serverPipeFd) :558 → setChildPgid
        ZC->>ZP: writeInt(pid) + writeBoolean(usingWrapper) :643
        ZP-->>ZP: readInt()/readBoolean()，pid<0 抛 ZygoteStartFailedEx :475
        ZC-->>ZS: return null（回到 poll 循环）
    end
    end

    AT->>AT: attachApplication(mAppThread) ← H-ZYGOTE-TO-APP 边界
    AT->>AT: ServiceManager.getService("activity") ← H-APP-TO-BINDER 边界
```

</details>
---

## 3. 分阶段详解

### 3.1 阶段一：app_process 入口与参数解析

**做什么**：`main()`（[`app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173)）把参数切成两段——`--` 之前的给 VM，之后的给 zygote/Java 侧。解析循环在 `:221`，把 `-Xxx` 经 `runtime.addOption()` 收走，遇第一个非 `-` 或 `--` 即停。`:264` 起读内部参数：`--zygote` 置 `zygote=true` 并令 `niceName = ZYGOTE_NICE_NAME`（64 位为 `zygote64`，`:168`）。zygote 模式分支在 `:305`：先 `maybeCreateDalvikCache()`（`:307`，把 dalvik-cache 权限改 `0711`），再读 `ro.product.cpu.abilist64` 拼 `--abi-list=`（`:320`），最后 `:336` 调 `runtime.start("com.android.internal.os.ZygoteInit", args, zygote)`。

**为什么**：VM 选项与 zygote 选项在 C++ 侧就分流，使**同一个二进制**既能当 zygote，也能当 `am`/`pm`（给类名则走 `RuntimeInit`，`:339`）。

### 3.2 阶段二：AndroidRuntime::start —— 全进程唯一一次 VM 创建

`AndroidRuntime::start`（[`AndroidRuntime.cpp:1189`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1189)）做三件事：

1. **判定 primary zygote**：扫描 options 有无 `start-system-server`（`:1202`），有则打 `LOG_BOOT_PROGRESS_START`。
2. **建 VM**：`:1148` 的 `JNI_CreateJavaVM(pJavaVM, pEnv, &initArgs)`，`initArgs.options` 即此前攒下的 `mOptions`。
3. **调 Java main**：`:1287` `FindClass` 找到 `ZygoteInit`，`:1292` 取 `main([Ljava/lang/String;)V`，`:1298` `CallStaticVoidMethod`。

**为什么**：注释写明 "This thread becomes the main thread of the VM, and will not return until the VM exits"（`:1283`）。**fork 可行的前提就是这里只建一次 VM**；若每次起应用都建 VM，boot class 加载与 AOT 映射无法共享，冷启动退回数百毫秒级。

### 3.3 阶段三：ZygoteInit.main —— preload 与进入 select loop

`ZygoteInit.main`（[`ZygoteInit.java:763`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L763)）序列是理解“子进程继承了什么”的关键：

- `startZygoteNoThreadCreation()`（`:768`）：此后**建线程抛异常**，保证 fork 前单线程——fork 安全性的硬前提。
- `Os.setpgid(0, 0)`（`:772`）：zygote 自成进程组。
- `RuntimeInit.preForkInit()`（`:788`，实现 [`RuntimeInit.java:221`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L221)）：`enableDdms()` + 装 `MimeMap` 供应商，注释明写 "should happen prior to the Zygote fork"（`:218`）——**故意在 fork 前做，让所有子进程共享结果**。
- `preload(...)`（调用 `:831`，实现 `:125`）：COW 共享最大来源，见 3.4。
- `gcAndFinalize()`（`:839`）：preload 后强制 GC 并跑完 finalizer，**把垃圾清掉再冻结**。
- `Zygote.initNativeState(...)`（`:844`，实现 [`Zygote.java:579`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L579)）：native 侧 `android_get_control_socket` 从环境变量取 init 传下的监听 fd。
- `stopZygoteNoThreadCreation()`（`:846`）解除限制；`new ZygoteServer(...)`（`:848`，构造 [`ZygoteServer.java:152`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L152)）→ `registerServerSocketAtAbstractName("zygote")`（`:183`）。
- `forkSystemServer(...)`（`:851`，实现 `:624`）：仅 primary zygote 走；**父进程返回 null，子进程 `r.run(); return;`**（`:856-859`）。
- `caller = runSelectLoop(abiList)`（`:865`）；`if (caller != null) caller.run();`（`:878`）——**这行同时是子进程执行入口**，因为子进程里 `runSelectLoop` 会提前 return。

### 3.4 阶段四：preload 预加载了什么（COW 共享清单）

`preload()`（[`ZygoteInit.java:125`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L125)）各项都会变成 fork 后的 COW 共享页：

| 步骤 | 代码位置 | 共享内容 |
| --- | --- | --- |
| `beginPreload()` | [`ZygoteInit.java:129`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L129) | 通知 ART 进入预加载态 |
| `preloadClasses()` | [`ZygoteInit.java:258`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L258) | 读 `/system/etc/preloaded-classes`，逐个 `Class.forName` 并**触发 static initializer**（期间临时降权） |
| `cacheNonBootClasspathClassLoaders()` | [`ZygoteInit.java:135`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L135) | 缓存非 boot classpath 的 ClassLoader |
| `Resources.preloadResources()` | [`Resources.java:2722`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/res/Resources.java#L2722) | 系统资源、preloaded drawables/color state lists |
| `nativePreloadAppProcessHALs()` | [`ZygoteInit.java:142`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L142) | 预加载 app 可用 HAL |
| `maybePreloadGraphicsDriver()` | [`ZygoteInit.java:144`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L144) | 图形驱动；也解释了为何走图形驱动的进程不适合 USAP（[`ZygoteProcess.java:783`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L783)） |
| `preloadSharedLibraries()` | [`ZygoteInit.java:176`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L176) | `System.loadLibrary("android")`、`"jnigraphics"` |
| `preloadTextResources()` | [`ZygoteInit.java:205`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L205) | ICU/文本资源 |
| `WebViewFactory.prepareWebViewInZygote()` | [`ZygoteInit.java:149`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L149) | WebView 初始化（"for memory sharing purposes"） |

另一共享点：`AssetManager.getSystem()`（[`AssetManager.java:283`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/res/AssetManager.java#L283)）走 `createSystemAssetsInZygoteLocked`（`:250`），把 framework 的 `resources.arsc` 经 `ApkAssets.loadFromPath` 映射进 `sSystem`；注释直说 "shared by all applications"（`:245`）。**应用进程的 AssetManager 系统资源部分是 zygote 里 mmap 好的同一份物理页。**

### 3.5 阶段五：请求协议 —— 怎么拼、怎么解（Q2）

**发送侧（system_server）**：`ZygoteProcess.start`（[`ZygoteProcess.java:338`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L338)）→ `startViaZygote`（`:621`）。`:653` 起按固定顺序拼参数，顺序有强约束（注释："--runtime-args, --setuid=, --setgid=, and --setgroups= must go first"）：`--runtime-args`、`--setuid=`、`--setgid=`、`--runtime-flags=`、`--mount-external-*`、`--target-sdk-version=`、`--setgroups=a,b,c`、`--nice-name=`、`--seinfo=`、`--instruction-set=`、`--app-data-dir=`、`--invoke-with`、`--start-child-zygote`、`--package-name=`、`--start-as-top-app`、`--pkg-data-info-map=`、`--allowlisted-data-info-map=`、`--bind-mount-*`、`--disabled-compat-changes=`，最后追加**启动类名**（`:796`）与 `extraArgs`（`ProcessList` 塞 `PROC_START_SEQ_IDENT + startSeq`）。

`zygoteSendArgsAndGetResult`（`:416`）先在 `:424` 起做注入防护：参数含 `\n`/`\r`/`\u0000` 立即抛 `ZygoteStartFailedEx`（`:425`/`:427`/`:429`）。线格式在 `:443` 的 `String msgStr = args.size() + "\n" + String.join("\n", args) + "\n";`，即 **argc 一行 + 每参数一行**，纯 ASCII 换行分隔。

**接收侧（zygote）**：`processCommand`（[`ZygoteConnection.java:120`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L120)）用 `ZygoteCommandBuffer`（`:123`）包 socket；`ZygoteArguments.getInstance`（[`ZygoteArguments.java:265`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteArguments.java#L265)）→ `getCount()`（[`ZygoteCommandBuffer.java:102`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteCommandBuffer.java#L102)）读第一行拿 argc，`argc == 0` 表示对端 EOF（[`ZygoteConnection.java:133`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L133)）；`parseArgs`（`:279`）逐行 `nextArg()` 用 `startsWith("--setuid=")` 前缀匹配，注释同样写死线格式（`:284-292`）。

安全校验：**对端不许自带 capabilities**——[`ZygoteConnection.java:208`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L208) 起，若 `mPermittedCapabilities != 0 || mEffectiveCapabilities != 0` 抛 `ZygoteSecurityException`；`applyUidSecurityPolicy(parsedArgs, peer)`（`:214`）用 socket peer credentials 校验 uid。argc 范围由 native `getCount` 把关：`nArgs <= 0 || nArgs >= MAX_COMMAND_BYTES/2`（[`com_android_internal_os_ZygoteCommandBuffer.cpp:140`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L140)，`MAX_COMMAND_BYTES = 32768`，`:49`）。

**应答**：`handleParentProc`（[`ZygoteConnection.java:558`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L558)）在 `:643` 写 `writeInt(pid)` + `writeBoolean(usingWrapper)`，发送侧 `:472-473` 对称读。`--query-abi-list`/`--get-pid` 则走**长度前缀 ASCII 串**（[`ZygoteProcess.java:390`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L390) 与 [`ZygoteConnection.java:333`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L333)），格式不同。

### 3.6 阶段六：ForkCommon —— fork 前后各做什么

`Zygote.forkAndSpecialize`（[`Zygote.java:365`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L365)）在 Java 侧包 `preFork()`（`:371`）与 `postForkCommon()`（`:391`）。native 入口 `nativeForkAndSpecialize`（[`com_android_internal_os_Zygote.cpp:2521`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2521)）先算 capabilities（`:2528`/`:2529`），再收集待关 fd：USAP 管道（`:2542`）、`gUsapPoolSocketFD`（`:2547`）、`gUsapPoolEventFD`（`:2550`）、`gSystemServerSocketFd`（`:2555`）。**这些 fd 是被显式点名关闭的——fork 不会自动收拾 fd 表。**

`ForkCommon`（`:2414`）依次：`setpriority(..., PROCESS_PRIORITY_MAX)`（`:2421`）提优先级缩短关键路径；`SetSignalHandlers()`（`:2424`）后 `BlockSignal(SIGCHLD, ...)`（`:2436`）**fork 期间临时屏蔽**——注释解释：处理器可能打日志，而日志 fd 即将关闭/重开，会导致 "the logging FDs we close being reopened"，触发 fd 白名单校验失败；`__android_log_close()`/`AStatsSocket_close()`（`:2440-2441`）；`FileDescriptorTable::Create`/`Restat`（`:2450`/`:2452`）维护可继承 fd 白名单；`mallopt(M_PURGE_ALL, 0)`（`:2463`）是 **COW 优化关键**，注释写明 purge 掉 libc_malloc 区未用页可减少与子进程的 "false sharing"，从而减少由 shared 转 private-dirty 的页数；然后 `pid_t pid = fork();`（`:2468`）。

**子进程分支**：重设优先级（`:2472`）；`android_reset_stack_guards()`（`:2479`，因 fork 后 stack protector cookie 变了——头文件 [`com_android_internal_os_Zygote.h:26`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.h#L26) 解释了为何所有通向 ForkCommon 的函数必须加 `NO_STACK_PROTECTOR`）；`PreApplicationInit()`（`:2483`）；`DetachDescriptors`（`:2486`）；`ClearUsapTable()`（`:2489`）；`gOpenFdTable->ReopenOrDetach(...)`（`:2493`）——**把剩余 fd 逐个重开，避免与 zygote 跨 fork 共享同一 file description**；`gSystemServerSocketFd = -1`（`:2499`）。`pid == -1` 只 `ALOGE(...)`（`:2501`），**不抛异常**，由上层看负 pid。最后 `UnblockSignal(SIGCHLD, ...)`（`:2507`），父进程恢复优先级（`:2510`）。

### 3.7 阶段七：SpecializeCommon 逐项拆解（Q3）

`SpecializeCommon`（[`com_android_internal_os_Zygote.cpp:1898`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L1898)）是子进程**唯一一次“从 root/zygote 变成具体 app”的机会**：

| # | 动作 | 行 | 说明 / 为什么 |
| --- | --- | --- | --- |
| 1 | 解出 se_info/nice_name/instruction_set/app_data_dir | `:1912-1915` | 提取失败即 `ZygoteFailure` |
| 2 | `permitted_capabilities \|= bounding_capabilities` | `:1917` | 先并集，保证后面 drop 有下限 |
| 3 | `EnableKeepCapabilities()` | `:1921` | 仅当 `uid != 0`（`:1920`）。`prctl(PR_SET_KEEPCAPS,1)`，否则 setuid 后 capability 全丢 |
| 4 | `SetInheritable(...)` | `:1924` | 设 CapInh，使 exec 时能带上 |
| 5 | `DropCapabilitiesBoundingSet()` | `:1926`（实现 `:670`） | 遍历 `PR_CAPBSET_READ`，凡不在 bounding 集合的 `PR_CAPBSET_DROP`——**不可逆收权** |
| 6 | 判定是否需预初始化 native bridge | `:1928-1933` | `!is_system_server && instruction_set ⋯ && !NativeBridgeInitialized() && NeedsNativeBridge(...)` |
| 7 | `MountEmulatedStorage(...)` | `:1935` | 按 `MOUNT_EXTERNAL_*` 挂 /sdcard；**必须在 mount namespace 之内做对**，否则存储视图不对 |
| 8 | `ensureInAppMountNamespace()` | `:1938`（实现 `:564`） | `unshare(CLONE_NEWNS)` + `gInAppMountNamespace` 幂等。**每应用从此拥有独立 mount namespace** |
| 9 | `isolateSdkSandboxData`/`isolateAppData`/`isolateJitProfile` | `:1947`/`:1950`/`:1952` | 仅当 `mount_data_dirs`（`:1942`）。app data 上覆盖 tmpfs 再 bind mount 本 uid 包目录；JIT profile 单独隔离防跨应用读写 |
| 10 | `BindMountStorageDirs()` | `:1958` | 仅当 `mount_storage_dirs`（`:1957`）。注明 `MOUNT_EXTERNAL_INSTALLER/PASS_THROUGH/ANDROID_WRITABLE` 此处为 false（由 `ProcessList.needsStorageDataIsolation()` 决定） |
| 11 | `BindMountSyspropOverride()` | `:1963` | 仅当 `mount_sysprop_overrides`（`:1962`），为 app compat 覆盖个别属性文件 |
| 12 | `createProcessGroup(uid, getpid())` | `:1969` | 仅当 zygote 是 root（`:1968`）。放进对应 uid 的 cgroup；失败信息甚至提示 "kernel missing CONFIG_CGROUP_CPUACCT?" |
| 13 | `SetGids(...)` | `:1978`（实现 `:541`） | `setgroups()` 设附加组。gids 决定存储/网络权限（如 `AID_INET` 决定能否建 socket） |
| 14 | `SetRLimits(...)` | `:1979`（实现 `:579`） | 逐条 `setrlimit`，用于 fd 数、core size 等 |
| 15 | `PreInitializeNativeBridge(...)` | `:1984` | 传 app_data_dir 与 instruction_set |
| 16 | system_server 专用：预取 ClassLoader 与 standalone jars | `:1994`/`:2002` | 仅 `is_system_server && !PROFILE_SYSTEM_SERVER`。注释：为 "allow a tie-down of the proper system server selinux domain"——**必须在 setcon 前把类加载完**，否则切完 domain 可能没权限读 AOT 产物 |
| 17 | `setresgid(gid,gid,gid)` | `:2008` | 真实切换 gid |
| 18 | `SetUpSeccompFilter(...)` | `:2017`（实现 `:646`） | 按 uid 选 app/system filter。**顺序约束**：必须在进程 "still has CAP_SYS_ADMIN" 时调用（setresuid 之前），否则 `PR_SET_NO_NEW_PRIVS` 会破坏 SELinux domain transition（`:2013-2016`，引 b/71859146） |
| 19 | `SetSchedulerPolicy(...)` | `:2020` | 必须在 "losing the permission to set scheduler policy" 之前（`:2019`）。top app 用更优策略 |
| 20 | `setresuid(uid,uid,uid)` | `:2022` | 真正丢 root，**此后 capability 大幅收缩** |
| 21 | dumpable 处理 | `:2034` 起 | 读 `PR_GET_DUMPABLE`，若为 2 且 `uid >= AID_APP` 则 `PR_SET_DUMPABLE, 0` 关 core dump（注释解释 Chrome OS 容器场景与 CTS 合规） |
| 22 | `EnableDebugger()` / PROFILE_FROM_SHELL | `:2049-2062` | 按 runtime_flags 决定 |
| 23 | heap tagging level（MTE/TBI） | `:2064-2082` | 取 `MEMORY_TAG_LEVEL_*`，`mallopt(M_BIONIC_SET_HEAP_TAGGING_LEVEL,...)`，然后清位避免传给 ART |
| 24 | `mallopt(M_BIONIC_ZERO_INIT, 0)` | `:2088` | 非 MTE 场景关闭堆零初始化（性能/内存） |
| 25 | GWP-ASan 初始化 | `:2101-2129` | 按 `GWP_ASAN_LEVEL_*` 决定 desire；program_name 用 nice_name 或进程名 |
| 26 | `SetCapabilities(permitted, effective, permitted)` | `:2126` | 真正写 CapPrm/CapEff/CapInh |
| 27 | `__android_log_close()`/`AStatsSocket_close()` | `:2131-2132` | 再关日志 fd，防止带进新 domain |
| 28 | `selinux_android_setcontext(...)` | `:2134` | **SELinux domain 切换核心**。由 uid + se_info（形如 `default:targetSdkVersion=34:...`）+ nice_name 共同决定 domain（`untrusted_app`/`platform_app`/`priv_app` 等）。失败即 `ZygoteFailure` |
| 29 | `SetThreadName(nice_name)` | `:2142` | 主线程名从 `app_process` 改为 nice name，便于 audit/tombstone |
| 30 | `UnsetChldSignalHandler()` | `:2148` | 撤 SIGCHLD 处理器（保留忽略 SIGHUP） |
| 31 | system_server 专用 hook + `setcon("u:r:system_server:s0")` | `:2151`/`:2157` | 先调 `callPostForkSystemServerHooks`，再硬编码 setcon |
| 32 | `initUnsolSocketToSystemServer()` | `:2164` | 仅 child zygote，建到 `/data/system/unsolzygotesocket` 的 SOCK_DGRAM 上报 SIGCHLD |
| 33 | `CallPostForkChildHooks(...)` | `:2167` | 回调 Java `ZygoteHooks.postForkChild`（[`ZygoteHooks.java:192`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L192)）：native post-fork、`Math.setRandomSeedInternal` |
| 34 | `setpriority(..., PROCESS_PRIORITY_DEFAULT)` | `:2171` | 优先级归位 |

**顺序的三个硬约束**：**seccomp 必须在丢 CAP_SYS_ADMIN 之前**（`:2013`）；**scheduler policy 必须在丢相应权限之前**（`:2019`）；**system_server 的 ClassLoader 预取必须在 setcon 之前**（`:1991`）。

### 3.8 阶段八：handleChildProc 与“子进程为什么不正常返回”（Q4）

`processCommand` 在 [`ZygoteConnection.java:267`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L267) 判断 `pid == 0` 进入子进程分支：`setForkChild()`（`:270`）、`closeServerSocket()`（`:272`）、关 pipe（`:273`），然后 `return handleChildProc(...)`（`:275`）。

`handleChildProc`（`:517`）步骤：`closeSocket()`（`:524`，注释 `:518-521` 说明 native 侧已把底层两个 zygote socket fd 用 `/dev/null` `dup2` 掉，这里关的是 Java 的 LocalSocket 包装）；`Zygote.setAppProcessName(...)`（`:526`）→ `Process.setArgV0(niceName 或 packageName)`（[`Zygote.java:917`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L917)）；`Trace.traceEnd(...)`（`:529`）结束 `PostFork` trace（在 [`Zygote.java:380`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L380) 由子进程开启）。随后若有 `--invoke-with` 则 `WrapperInit.execApplication(...)`（`:531`）——**这条路 exec 出 wrapper 进程**，不是纯 fork（[`WrapperInit.java:107`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/WrapperInit.java#L107)），返回则抛 `IllegalStateException`（`:536`）；否则 `!isZygote` 返回 `ZygoteInit.zygoteInit(...)`（`:540`），`isZygote` 返回 `childZygoteInit(...)`（`:543`，实现 `:942`，**故意跳过**启动 Binder 线程池那套初始化，见 `:938` 注释）。

**关于 `_exit`（须纠正一个常见误述）**：本树 `handleChildProc` 里**没有** `_exit`。子进程的“不返回”由**控制流**实现：

- `handleChildProc` 返回一个 `Runnable`（`MethodAndArgsCaller`，[`RuntimeInit.java:566`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L566)），一路返回到 `runSelectLoop` 内部；
- `runSelectLoop` 在 [`ZygoteServer.java:531`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L531) 检测到 `mIsForkChild` 就 `return command`（跳出 `while(true)`）；
- 回到 `ZygoteInit.main`，`:878` 执行 `caller.run()`，反射调用 `ActivityThread.main`；
- `ActivityThread.main` 最后 `Looper.loop()`（[`ActivityThread.java:8592`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8592)）永久阻塞，下一行直接 `throw new RuntimeException("Main thread loop unexpectedly exited")`（`:8594`）。

**`_exit` 只在真要退进程时用**：`AndroidRuntime::exit`（[`AndroidRuntime.cpp:1315`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1315)）末尾 `::_exit(code)`（`:1331`）。选 `_exit` 而非 `exit`/`return` 是**跳过 atexit 钩子与静态析构**——`applicationInit` 一开始就 `nativeSetExitWithoutCleanup(true)`（[`RuntimeInit.java:381`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L381)），注释说明：运行时关机钩子会关闭 Binder 驱动，导致仍在运行的线程崩溃（`:375-379`）；`AndroidRuntime::exit` 在 `mExitWithoutCleanup` 时连 `onExit(code)` 都跳过（`:1317`）。

**子进程确实不能“正常返回”到主循环**，理由是结构性的：`peers`/`socketFDs` 数组、`ZygoteCommandBuffer` 状态、以及“我是父进程”的假设，一旦在子进程里继续跑就会**两进程共用同一监听 socket 去 accept**。故 `runSelectLoop` 做了双向断言：子进程 `command == null` 抛 `"command == null"`（[`ZygoteServer.java:528`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L528)），父进程 `command != null` 抛 `"command != null"`（`:535`）——把跨 fork 的共享状态错误变成立刻可见的崩溃。

### 3.9 阶段九：RuntimeInit → ActivityThread.main（Q7）

`ZygoteInit.zygoteInit`（[`ZygoteInit.java:922`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L922)）是 fork 后到 `ActivityThread` 之间的**全部胶水**，四步（①–④）：

① `RuntimeInit.redirectLogStreams()`（`:929`，实现 [`RuntimeInit.java:398`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L398)）把 `System.out`/`err` 重定向到 logcat。② `RuntimeInit.commonInit()`（`:931`，实现 [`RuntimeInit.java:236`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L236)）：装 `LoggingHandler` 为 uncaught pre-handler、`KillApplicationHandler` 为默认 uncaught handler（`:245-246`）；装时区 supplier（`:251`）；`LogManager.reset()` + `new AndroidConfig()`（`:259-260`）；设 `http.agent`（`:265`）；`TrafficStats.attachSocketTagger()`（`:270`）。
③ `ZygoteInit.nativeZygoteInit()`（`:932`）→ [`AndroidRuntime.cpp:261`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L261) → `gCurRuntime->onZygoteInit()`（[`app_main.cpp:92`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L92)），其中 `ProcessState::self()` 后调 `proc->startThreadPool()`（[`app_main.cpp:96`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L96)）。**这就是 Binder 线程池的启动时机**——在 `ActivityThread.main` 之前、`commonInit` 之后。`ProcessState::startThreadPool`（[`ProcessState.cpp:193`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L193)）在 `!mThreadPoolStarted` 时 `spawnPooledThread(true)`（`:203`），起一个 `PoolThread` 去 `IPCThreadState::self()->joinThreadPool(mIsMain)`（`:77`）。**起的是“额外池线程”，主线程此时还没进 binder 循环**；主线程要等 `Looper.loop()` 之后处理事务时才用 `IPCThreadState`。
④ `RuntimeInit.applicationInit(...)`（[`RuntimeInit.java:374`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L374)，调用 [`ZygoteInit.java:933`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L933)）：`nativeSetExitWithoutCleanup(true)`（`:381`）；`setTargetSdkVersion`/`setDisabledCompatChanges`（`:383-384`）**决定应用看到的 targetSdk 行为差异**；`new Arguments(argv)`（`:386`，类 `:519`）解析 `startClass`/`startArgs`（`:533`）；`findStaticMain(...)`（`:392`，实现 `:315`）：`Class.forName(className, true, classLoader)`（`:319`）→ `getMethod("main", String[].class)`（`:327`）→ 校验 `public static`（`:337`）→ 返回 `MethodAndArgsCaller`（`:349`）。注释（`:343-348`）说明这层 trampoline 是为**清掉建进程时留下的栈帧**。

**ClassLoader 在这里是 `null`**（[`ZygoteConnection.java:540`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L540)），故 `Class.forName` 用调用类的 loader（boot classpath）。应用的 `PathClassLoader` 由 `LoadedApk` 在 `handleBindApplication` 里建，**不属本流程**，属 FLOW-03。

`ActivityThread.main`（[`ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543)）依次：`AndroidOs.install()`（`:8547`，装 syscall 拦截）→ `CloseGuard.setEnabled(false)`（`:8551`）→ `Environment.initForCurrentUser()`（`:8553`）→ `TrustedCertificateStore.setDefaultUserDirectory`（`:8557`）→ `initializeMainlineModules()`（`:8560`）→ `Process.setArgV0("<pre-initialized>")`（`:8562`）→ `Looper.prepareMainLooper()`（`:8564`）→ 解析 `seq=`（`:8569-8576`）→ `new ActivityThread()` + `attach(false, startSeq)`（`:8578-8579`）→ `Looper.loop()`（`:8592`）。

`attach`（`:8267`）在 `!system` 分支：`setApplicationObject(mAppThread.asBinder())`（`:8274`）、`ActivityManager.getService()`（`:8276`）、`mgr.attachApplication(mAppThread, startSeq)`（`:8280`）。**`getService()` 就是 H-APP-TO-BINDER 的实际起点**：`ActivityManager.getService()`（[`ActivityManager.java:5486`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityManager.java#L5486)）→ `IActivityManagerSingleton.get()`（`:5495`）→ `ServiceManager.getService(Context.ACTIVITY_SERVICE)`（`:5499`）→ [`ServiceManager.java:169`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L169)，最终 `rawGetService` 发一次 `getService` 事务给 servicemanager。

### 3.10 阶段十：一次 fork 多子进程（multipleForksOK）与 USAP（Q5、Q6）

**multipleForksOK** 在 [`ZygoteServer.java:518-519`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L518-L519) 计算为 `!isUsapPoolEnabled() && ZygoteHooks.isIndefiniteThreadSuspensionSafe()`，传进 `processCommand(this, multipleForksOK)`（`:521`），决定 [`ZygoteConnection.java:253`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L253) 那个大条件：`mInvokeWith != null || mStartChildZygote || !multipleOK || peer.getUid() != Process.SYSTEM_UID` 成立时走老的 `forkAndSpecialize`（一 fork 一个）；否则 `ZygoteHooks.preFork()` 后调 `Zygote.forkSimpleApps(argBuffer, ...)`——返回 null（父）则 `postForkCommon()` 后 `continue` 继续下一次，非 null（子）则 `setForkChild()` 并 return。

**场景**：`forkSimpleApps`（[`Zygote.java:726`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L726)）→ `forkRepeatedly(...)`（[`ZygoteCommandBuffer.java:166`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteCommandBuffer.java#L166)）→ native `nativeForkRepeatedly`（[`com_android_internal_os_ZygoteCommandBuffer.cpp:394`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L394)），在 `do/while` 里对**同一条 session socket 连续 fork**（`:440` 的 `zygote::forkApp`），每次 fork 后父进程直接写 5 字节（4 字节 pid + 1 字节 `usingWrapper=0`，`:451-462`）。前提是 `isSimpleForkCommand`（`:156`）成立：必须以 `--runtime-args` 开头、显式带 `--setuid=`/`--setgid=`、不得有 `--invoke-with`/`--start-child-zygote`/`--capabilities`、uid 不低于 `minUid`。

**为什么快**：常规路径每次 fork 都要 `preFork()`（停 ART 守护线程、删 JIT 池）再 `postForkCommon()`（重启），一来一回是固定毫秒级开销。`forkRepeatedly` 把连续多次 fork 压在**一次** preFork/postForkCommon 之间——`preFork()` 在循环外（[`ZygoteConnection.java:291`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L291)），循环里的 `continue`（`:298`）不重新 preFork。注释也点明 "we finished some number of forks"（`:296`）。

**system_server 为什么不走这条**：`peer.getUid() != Process.SYSTEM_UID` 只是允许条件之一，真正原因是**它根本不经过 `processCommand`**——system_server 由 `forkSystemServer`（[`ZygoteInit.java:624`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L624)）在进入 `runSelectLoop` **之前**直接 fork（`:712` 的 `Zygote.forkSystemServer`），走 `nativeForkSystemServer`（[`com_android_internal_os_Zygote.cpp:2578`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2578)）+ `ForkCommon(env, /*is_system_server=*/true, ...)`。参数还是**硬编码**的（[`ZygoteInit.java:654`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L654)：`--setuid=1000`、一长串 `--setgroups=`、`--capabilities=`、`--nice-name=system_server`、`com.android.server.SystemServer`），压根没有“客户端请求”。此外父进程侧还会 `waitpid(pid, &status, WNOHANG)` 检查，死了就 `RuntimeAbort("System server process has died. Restarting Zygote!")`（`:2612-2617`）——这种“一尸两命”的强耦合语义只适用于 system_server。

**USAP 池（本树确实有）**：机制是“**fork 但不特化**”——预 fork 一批进程停在 `accept()` 上等真有人要起应用时再特化。

常量见 [`Zygote.java:307`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L307)/`:312` 的 `"usap_pool_primary"`/`"usap_pool_secondary"`。池进程主循环：`Zygote.forkUsap`（`:665`）→ `childMain(null, usapPoolSocket, writeFD)`（实现 `:750`）；`argBuffer == null` 时把进程名设为 `usap64`/`usap32`（`:762`）、`boostUsapPriority()`（`:768`）、然后 `accept()`（`:772`）阻塞等特化请求。特化时 `getInstance(sessionSocket)`（`:780`）、`applyUidSecurityPolicy`（`:784`）、`validateUsapCommand`（`:786`），先把 pid 写回客户端（`:828`，注释说是给 `zygoteSendArgsAndGetResult` 填 `ProcessStartResult`），再 `specializeAppProcess`（`:874`）——只调 `SpecializeCommon`，**不再 fork**。

客户端侧 `shouldAttemptUsapLaunch`（[`ZygoteProcess.java:524`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L524)）四条件同时成立才用（`:525-528`）。其中 `policySpecifiesUsapPoolLaunch`（`:539`）要求 `(flags & (SYSTEM_PROCESS|LATENCY_SENSITIVE)) == LATENCY_SENSITIVE`——**只有“延迟敏感且非系统进程”才走 USAP**，注释："All system processes are equally important so we don't want to prioritize one over another"（`:542-543`）；`commandSupportedByUsap`（`:573`）用 `INVALID_USAP_FLAGS`（`:554`）列九类禁用前缀（`--query-abi-list`、`--get-pid`、`--preload-*`、`--start-child-zygote`、`--set-api-denylist-exemptions`、`--hidden-api-*-sampling-rate`、`--invoke-with`），`--nice-name=` 若命中 wrap property 也不许（`:581-586`）。失败回退见 `:445-451`：USAP 抛 `IOException` 时只 `Log.e` 然后**落回 zygote 路径**（`:456`）。池管理上 `runSelectLoop` 把 `mUsapPoolEventFD` 与各 USAP 上报管道一起 poll（[`ZygoteServer.java:432-451`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L432-L451)），`UsapPoolRefillAction`（`:408`）控制 refill。

**重要事实**：`ZygoteConfig.USAP_POOL_ENABLED_DEFAULT = false`（[`ZygoteConfig.java:37`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConfig.java#L37)），且 [`runtime_libart.mk:172`](../../../../../AOSP/aosp/build/make/target/product/runtime_libart.mk#L172) 置 `dalvik.vm.usap_pool_enabled?=false`。**本树默认配置下 USAP 池是关的**；某设备是否开启属运行期事实，见 open_questions。

### 3.11 阶段十一：失败重试与错误上报（Q8）

**第 1 层：`fork()` 返回 -1**。`ForkCommon` 只 `ALOGE`（`:2501`）并返回 -1；`nativeForkAndSpecialize` 原样 `return pid`（`:2574`）。Java 侧 `if (pid == 0)` 不成立，照常 `postForkCommon()` 并返回 -1。`handleParentProc(-1, ...)` 里 `pid > 0` 不成立故跳过 `setChildPgid`，最后仍 `writeInt(-1)` + `writeBoolean(false)`（[`ZygoteConnection.java:643`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L643)）——**父进程不抛异常，而是把 -1 当正常应答写回**。

**第 2 层：客户端发现 pid < 0**。`attemptZygoteSendArgsAndGetResult`（`:459`）读回后 `if (result.pid < 0) throw new ZygoteStartFailedEx("fork() failed");`（`:475-476`）。**这是唯一把负 pid 转成异常的地方。**

**第 3 层：socket 层失败与重连**。`IOException` → `zygoteState.close()` + `Log.e("IO Exception while communicating with Zygote")` + `throw new ZygoteStartFailedEx(ex)`（`:484`）；注意**主动 close 状态**，下次调用重建连接（`attemptConnectionToPrimaryZygote`，`:1049` 起，判 `primaryZygoteState == null || isClosed()`）。ABI 协商失败时 `openZygoteSocketIfNeeded`（`:1079`）先试 primary，`matches(abi)` 不中再试 secondary（`:1088`），都不中抛 `"Unsupported zygote ABI: "`（`:1099`）；建连 `IOException` 抛 `"Error connecting to zygote"`（`:1096`）。USAP 特化失败则 pid < 0 抛 `"USAP specialization failed"`（`:510`）。

**第 4 层：AMS 处理**。`ZygoteProcess.start`（`:338`）把 `ZygoteStartFailedEx` 包成 `RuntimeException("Starting VM process through Zygote failed", ex)`（`:375-376`）。`ProcessList.startProcessLocked` 两条路径都 `catch (RuntimeException e)`：
- 同步路径 [`ProcessList.java:2115`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2115)：`Slog.e("Failure starting process " + app.processName, e)` → `app.setPendingStart(false)` → `mService.forceStopPackageLocked(..., "start failure")`。
- 异步 `handleProcessStart` 路径 [`ProcessList.java:2146`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2146)：同样 `Slog.e`，额外 `mPendingStarts.remove(startSeq)` 与 `app.doEarlyCleanupIfNecessaryLocked()`。

**关于“重试”**：`ProcessList` 这条路径上**没有**“fork 失败就立刻重 fork N 次”的显式循环。可见的重试语义是**上层重试**——AMS 调度器后续需要该进程时会再次 `startProcessLocked`，此时 `openZygoteSocketIfNeeded` 因状态已 close 而重建连接。此点未在本流程穷尽验证，已记入 open_questions。

### 3.12 阶段十二：应用进程内二次 fork 的风险（Q9，结合 CustomPrivApp）

`packages/apps/CustomPrivApp/jni/native-lib.cpp` 的 `Java_com_android_customprivapp_MainActivity_testfork`（`:86`）在**一个已由 zygote fork 出来、已由 `SpecializeCommon` 特化过的应用进程**里再次 `fork()`（`:91`）。这个实验正好把前文结论推到极限。逐项风险：

**风险 1：fork 只复制“调用线程”，其余线程在子进程里直接消失。** zygote 能安全 fork，是因为它**在 fork 前把自己压成单线程**（`ZygoteHooks.preFork()`，[`ZygoteHooks.java:160`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L160)；`Runtime::PreZygoteFork` 里 `CHECK_EQ(tl->Size(), 1u)`，[`runtime.cc:835`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L835)）。而应用进程此时至少有：主线程、`startThreadPool` 起的 Binder 池线程（[`app_main.cpp:96`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L96)）、JIT 编译线程池（`PostZygoteFork` 重建）、ReferenceQueue/Daemon 等。`:91` 的裸 `fork()` **没有**调 `preFork()`，也没有 join 任何线程；POSIX 语义下子进程只保留调用 `fork()` 的那个线程，**其他线程的锁状态被原样复制**。于是任何在 fork 瞬间被别的线程持有的 `pthread_mutex`/ART 内部锁，在子进程里都是“永久已锁定、持有者不存在”，一旦碰到就是**必死锁或断言失败**。这正是 Android 提供 `forkAndSpecialize` 而非鼓励裸 `fork` 的根本原因。

**风险 2：子进程继承父进程的 uid/SELinux/capability，却没有“重特化”通道。** 子进程分支（`:92` 起）**不做任何 `SpecializeCommon` 式工作**：不 `setresuid`、不 `setresgid`、不切 SELinux domain、不重设 capabilities、不 unshare mount namespace。所以子进程仍是应用 uid 与 `untrusted_app`（或 `priv_app`）domain——**与父进程权限完全相同，没有任何隔离收益**；仍共享父进程的 mount namespace（`ensureInAppMountNamespace` 在 `SpecializeCommon:1938` 只对**父**做过 `unshare`）；一旦它想做“以更高权限做事”的事，会发现权限没变——因为**唯一能提权/换 domain 的窗口在 `SpecializeCommon`，而那是 zygote 侧的一次性流程**。

**风险 3：fd 表未清理，监听型 fd 被复制。** `ForkCommon` 在 zygote 侧做了大量 fd 卫生：`DetachDescriptors`（`:2486`）、`gOpenFdTable->ReopenOrDetach`（`:2493`）、关 `gUsapPoolSocketFD`/`gSystemServerSocketFd`（`:2547`/`:2555`）。裸 `fork()` **不做这些**：子进程继承父进程所有 socket、文件、ashmem、Binder fd。后果包括：Binder fd 被两进程持有，**子进程若调用任何 Binder 接口行为未定义**（它没有正确的 `ProcessState` 线程池，也没有 `IPCThreadState` 的 TLS 初始化）；父进程持有的文件锁与 `/sdcard` 上的 ofstream（[`native-lib.cpp:56`](../../../../../AOSP/aosp/packages/apps/CustomPrivApp/jni/native-lib.cpp#L56)）在子进程中仍打开，父子同时写会互相踩。

**风险 4：ART 堆与 JIT 状态是 COW 快照，不是“可用的运行时”。** `:103-104` 在子进程里改 `data.value`（栈）与 `testClass->value`（堆），恰好验证 **COW 隔离确实生效**：父进程 `delete testClass`（`:178`）不受影响。**但这只对“纯数据”成立**：子进程没走 `postForkCommon`（[`ZygoteHooks.java:222`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L222)），**JIT 线程池没被重建**、ART Daemon 没重启；若子进程触发 JIT 编译或 GC，会进入“线程池存在但线程已死”的状态。`native-lib.cpp` 因此非常克制：子进程只做 `dlopen`/`dlsym`（`:110`/`:117`）、`pthread_create`（`:158`）、写文件（`:56`）、`kill`（`:80`），**刻意避开任何 ART 托管操作**——这不是巧合，是让实验能跑通的前提。

**风险 5：子进程必须 `_exit`，不能 `return` 或 `exit`。** `:166` 的 `_exit(0)` 是**正确且必要**的：若 `return`，控制流会回到 JNI 调用者，**同一段代码在父子两进程里各自继续执行**，`delete testClass`（`:178`）被执行两次、`return pid` 返回两次；若 `exit(0)`，会跑 atexit 钩子与静态析构，而 ART 在 fork 后根本不处于可安全析构的状态，且 `RuntimeInit` 已用 `nativeSetExitWithoutCleanup(true)`（[`RuntimeInit.java:381`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L381)）表明官方态度就是**不要跑清理**。

**风险 6：`waitpid` 缺失导致僵尸进程。** 父进程侧（`:168-177`）只 `signal(SIGUSR1, ...)`（`:172`）然后 `sleep(2)`（`:176`），**没有 `waitpid`**，子进程 `_exit(0)` 后变成僵尸直到父进程退出被收养。对照 zygote 侧：`ForkCommon` 装了 SIGCHLD handler（`:2424`），`forkSystemServer` 还显式 `waitpid(..., WNOHANG)`（`:2612`）。这是该示例在工程上最直接的缺陷。

**结论（Q9）**：在应用进程内裸 `fork()` 的风险不是“内存被共享”这种理论问题，而是三类**确定性故障**：(a) 多线程 fork 导致子进程继承死锁，因为没走 `preFork`；(b) 权限/domain/mount ns 全部继承父进程且无重特化通道，既无隔离收益也无提权可能；(c) fd 与 ART 运行时状态未清理，任何托管操作或 Binder 调用都可能崩。`CustomPrivApp` 之所以能跑通，是因为它**严格限制子进程只做非托管操作，并以 `_exit` 收尾**——这恰好从反面印证了 `SpecializeCommon` 那 34 步与 `ForkCommon` 那套 fd/线程卫生不是可选优化，而是 fork 可用的必要条件。

---

## 4. 关键数据结构 / 线程模型

### 4.1 fork 前后的线程模型（Q1 核心）

**fork 前（zygote 稳态）——严格单线程 Java 侧：**

| 阶段 | 线程约束 | 代码 |
| --- | --- | --- |
| `ZygoteInit.main` 开头 | `startZygoteNoThreadCreation()` 后**建线程抛异常** | [`ZygoteInit.java:768`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L768) |
| preload 期间 → `stopZygoteNoThreadCreation()` | 仍受限，解除后 zygote 也不主动起线程 | [`ZygoteInit.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L846) |
| `runSelectLoop` | 只有主线程在 poll | [`ZygoteServer.java:394`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L394) |

每次 fork 前 `ZygoteHooks.preFork()`（[`ZygoteHooks.java:160`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L160)）执行 `Daemons.stop()` 后再 `nativePreFork()` 等 Unregister 完成。`nativePreFork`（[`dalvik_system_ZygoteHooks.cc:255`](../../../../../AOSP/aosp/art/runtime/native/dalvik_system_ZygoteHooks.cc#L255)）→ `Runtime::PreZygoteFork()`（[`runtime.cc:810`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L810)）：`GetJit()->PreZygoteFork()`（`:812`）→ `Jit::PreZygoteFork`（[`jit.cc:1530`](../../../../../AOSP/aosp/art/runtime/jit/jit.cc#L1530)）里 **`thread_pool_->DeleteThreads()`**（`:1534`）；随后 `WaitForUnregisterToComplete` 与 `CHECK_EQ(tl->Size(), 1u)`（[`runtime.cc:824`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L824)/`:835`）**断言只剩主线程**；首次 fork 还做 `MakeInitializedClassesVisiblyInitialized` 与 `UpdateMethodsPreFirstForkVisitor`（`:846-852`），注释说是为 "avoid having forked apps dirty the memory"——**fork 前把 ArtMethod trampoline 全修好，避免子进程写这些页**。fork 后 `postForkCommon`（[`ZygoteHooks.java:222`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L222)）→ `Runtime::PostZygoteFork()`（[`runtime.cc:857`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L857)）→ `jit->PostZygoteFork()` **重建 JIT 线程池**，再 `Daemons.startPostZygoteFork()`。

**子进程拿到的状态是：一个刚被“冻干”又重新激活的 VM，线程表里只有主线程，JIT 池是新建的。**

### 4.2 子进程继承的东西（Q1）

| 继承物 | 状态 | 证据 |
| --- | --- | --- |
| 已加载 boot class 与已初始化的 static 字段 | 完整继承，物理页共享 | `preloadClasses()`（[`ZygoteInit.java:258`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L258)）在 fork 前跑完 |
| ART 堆中的 zygote space | 完整继承，只读共享 | `Heap::PreZygoteFork()`（[`heap.cc:2438`](../../../../../AOSP/aosp/art/runtime/gc/heap.cc#L2438)）首次 fork 前 GC+Trim 并 compact 成 zygote bump space；`HasZygoteSpace()`（[`heap.h:829`](../../../../../AOSP/aosp/art/runtime/gc/heap.h#L829)）判 `zygote_space_ != nullptr` |
| intern table / class table | 已快照 | `GetInternTable()->AddNewTable()`、`MoveClassTableToPreZygote()`（[`heap.cc:2459-2460`](../../../../../AOSP/aosp/art/runtime/gc/heap.cc#L2459-L2460)） |
| JIT 已编译代码 | 代码 cache 继承，但**线程池被删后重建** | [`jit.cc:1534`](../../../../../AOSP/aosp/art/runtime/jit/jit.cc#L1534)；[`runtime.cc:860`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L860) |
| boot image / AOT 映射、framework 资源（resources.arsc）、已 dlopen 的 so | mmap/只读共享 | `JNI_CreateJavaVM`（[`AndroidRuntime.cpp:1148`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1148)）；`createSystemAssetsInZygoteLocked`（[`AssetManager.java:250`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/res/AssetManager.java#L250)，注释 `:245` 明说 "shared by all applications"）；`preloadSharedLibraries()`（[`ZygoteInit.java:176`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L176)） |
| fd 表 | **大部分被关闭或重开** | `DetachDescriptors`（`:2486`）+ `ReopenOrDetach`（`:2493`） |
| 内存映射（COW） | 全部 COW，写时复制 | `fork()`（`:2468`）；`mallopt(M_PURGE_ALL)`（`:2463`）专为减小 false sharing |
| capabilities / uid / SELinux | **被 SpecializeCommon 改写** | `setresuid :2022`、`setcontext :2134` |

**为什么 fork 而非 exec**：exec 会换掉整个地址空间，等于重建 VM、重跑 preload、重做 AOT 映射；fork 保留这些，把应用冷启动从“数百毫秒的 VM 初始化”降到“一次 `SpecializeCommon` 的 syscall 序列”，代价是**继承 zygote 的一切约束**：单线程起点、必须先特化、fd 表要手工清理。

### 4.4 Zygote 相关常量

| 常量 | 值 | 位置 |
| --- | --- | --- |
| `ZYGOTE_NICE_NAME`（64 位） | `"zygote64"` | [`app_main.cpp:168`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L168) |
| `ABI_LIST_PROPERTY`（64 位） | `ro.product.cpu.abilist64` | [`app_main.cpp:166`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L166) |
| `USAP_POOL_PRIMARY_SOCKET_NAME` | `"usap_pool_primary"` | [`Zygote.java:307`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L307) |
| `USAP_POOL_SECONDARY_SOCKET_NAME` | `"usap_pool_secondary"` | [`Zygote.java:312`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L312) |
| `MAX_COMMAND_BYTES` | `32768` | [`com_android_internal_os_ZygoteCommandBuffer.cpp:49`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L49) |
| `USAP_POOL_ENABLED_DEFAULT` | `false` | [`ZygoteConfig.java:37`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConfig.java#L37) |
| `USAP_POOL_SIZE_MAX/MIN_DEFAULT` | `3` / `1` | [`ZygoteConfig.java:51`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConfig.java#L51) / `:64` |
| `ZYGOTE_RETRY_MILLIS` | `500` | [`ZygoteProcess.java:381`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L381) |
| `kSystemServerSockAddr` | `/data/system/unsolzygotesocket` | [`com_android_internal_os_Zygote.cpp:383`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L383) |

---

## 5. 排查手段

### 5.1 zygote 是否活着、谁是 primary

```bash
adb shell ps -A | grep -E 'zygote|usap'
adb shell getprop ro.product.cpu.abilist64
adb shell getprop dalvik.vm.usap_pool_enabled    # 结合 open_questions
```

对应 [`app_main.cpp:166-168`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L166-L168) 的 ABI 属性与 nice name、[`Zygote.java:307`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L307)/`:312` 的 USAP socket 名。

### 5.2 fork 是否真发生、耗时多少

```bash
adb shell atrace -t 5 -a '*:*' sched freq dalvik binder_driver | grep -iE 'fork|Zygote|Start proc'
adb logcat -b events | grep -E 'boot_progress|am_proc_start'
```

关键 trace 名：`Start proc: <pkg>`（[`ProcessList.java:2361`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2361)）、`PostFork`（[`Zygote.java:380`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L380)）、`ZygoteInit`/`ZygotePreload`（[`ZygoteInit.java:786`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L786)/`:826`）。若 `forkRepeatedly` 生效，logcat 会出现 `Entering forkRepeatedly native zygote loop`（[`com_android_internal_os_ZygoteCommandBuffer.cpp:403`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L403)）。

### 5.3 fork 失败

```bash
adb logcat -s Zygote:* | grep -E 'Failed to fork|Forked child'
# 正常 ALOGD "Forked child process %d"（com_android_internal_os_Zygote.cpp:2503）；失败 ALOGE（:2501）
adb logcat -s ActivityManager | grep 'Failure starting process'
```

`ZygoteStartFailedEx("fork() failed")`（[`ZygoteProcess.java:476`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L476)）最终表现为 `"Failure starting process <pkg>"` + `forceStopPackageLocked(..., "start failure")`（[`ProcessList.java:2115`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2115)）。

### 5.4 SpecializeCommon 哪一步炸了

`ZygoteFailure`（[`com_android_internal_os_Zygote.cpp:2389`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2389)）用 `env->FatalError()` 把消息抛成 Java 异常，**消息带 `CREATE_ERROR` 的 `__FILE__:__LINE__` 前缀**（[`com_android_internal_os_Zygote.h:35`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.h#L35)）。执行 `adb logcat -s Zygote | grep -E 'com_android_internal_os_Zygote.cpp:[0-9]+'` 后对照 3.7 表格定位：`setresgid` ≈ `:2008`、`selinux_android_setcontext` ≈ `:2134`、`createProcessGroup` ≈ `:1969`。

### 5.5 SELinux 拒绝

```bash
adb shell dmesg | grep avc ; adb logcat -b events | grep avc
adb shell dumpsys activity processes | grep -A2 <pkg>
```

domain 由 `selinux_android_setcontext(uid, is_system_server, se_info, nice_name)`（`:2134`）决定；`--seinfo=` 来自 `ProcessList`，可在 `ProcessList.startProcess`（`:2497` 的 `Process.start(... seInfo ...)`）加 log 确认。

### 5.6 进程起不来但 zygote 没报错（卡在协议/应答）

- 应答是否完整：`handleParentProc` 写 5 字节（[`ZygoteConnection.java:643`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L643)），`forkRepeatedly` 也写 5 字节（[`com_android_internal_os_ZygoteCommandBuffer.cpp:451-462`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L451-L462)），格式必须一致；
- 参数是否混进 `\n`/`\r`/`\u0000`：[`ZygoteProcess.java:424-429`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L424-L429) 直接拒；
- `argc` 是否超限：`getCount` 的 `MAX_COMMAND_BYTES/2` 检查（[`com_android_internal_os_ZygoteCommandBuffer.cpp:140`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L140)）。

### 5.7 验证 COW 确实生效

用 `CustomPrivApp`（见 3.12）打 log：fork 前把栈对象 `data.value`（[`native-lib.cpp:17-19`](../../../../../AOSP/aosp/packages/apps/CustomPrivApp/jni/native-lib.cpp#L17-L19)）设为 10，子进程设成 50（`:103`），父进程读到的仍是 10 —— **栈是 COW**；`TestClass* testClass = new TestClass()`（`:90`）在堆上，子进程 `testClass->value = 50`（`:104`）后父进程 `delete testClass`（`:178`）仍正常 —— **堆是 COW，父子各删自己那份视图不互相踩**。

---

## 6. 与其他流程的衔接

### 6.1 H-INIT-TO-ZYGOTE（FLOW-01 → FLOW-02，in）

**上游交付**：FLOW-01 覆盖 init 解析 init.rc 的 `service zygote` 并 `fork + exec` 出 `/system/bin/app_process`；init 还通过 `ANDROID_SOCKET_zygote` 环境变量把监听 fd 传下来。**本流程从哪接**：[`app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) 的 `main()` 开始执行；真正接住“init 给的 fd”的是 `Zygote.initNativeState(isPrimaryZygote)`（[`Zygote.java:579`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L579)，调用 [`ZygoteInit.java:844`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L844)）→ native `nativeInitNativeState` 里的 `gZygoteSocketFD = android_get_control_socket(is_primary ? "zygote" : "zygote_secondary")`。**边界判据**：`main()` 第一行执行 = 上游交棒完成；`ZygoteServer` 成功 `registerServerSocketAtAbstractName`（[`ZygoteServer.java:183`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L183)）= 下游可接客。

### 6.2 H-ZYGOTE-TO-APP（FLOW-02 → FLOW-03，out）

**本流程交付**：保证返回时子进程已（a）完成 `SpecializeCommon` 特化；（b）跑过 `RuntimeInit.commonInit`；（c）`ProcessState::startThreadPool()` 已启动 Binder 池线程（[`app_main.cpp:96`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L96)）；（d）`ActivityThread.main` 已进入 `attach()`。**下游从哪接**：AMS 侧 `ActivityManagerService.attachApplicationLocked` 收到 `attachApplication`；发起点 [`ActivityThread.java:8280`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8280) 的 `mgr.attachApplication(mAppThread, startSeq)`，前置的 `RuntimeInit.setApplicationObject(mAppThread.asBinder())`（`:8274`）把 `ApplicationThread` 的 Binder 句柄登记好——**这是 AMS 之后回调应用侧的生命周期入口**。**边界判据**：`attachApplication` 事务发出 = 交棒完成。注意此时 `Looper.loop()`（`:8592`）**尚未**开始（在 `attach` 之后），所以 AMS 的回调会先排队，等 loop 起来才被处理。这点对理解 FLOW-03 时序很关键。

### 6.3 H-APP-TO-BINDER（FLOW-02 → FLOW-04，out）

**本流程交付**：应用进程内**第一次真正发起 Binder 事务**的时刻与调用栈。严格说 Binder 线程池在 `nativeZygoteInit` 里就已起来（[`app_main.cpp:94-96`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L94-L96)），但**第一次 outbound 事务**是 `ServiceManager.getService("activity")`；下游即 `servicemanager` 收到 `getService`。完整链：

```
ActivityThread.attach            ActivityThread.java:8276
  └ ActivityManager.getService()  ActivityManager.java:5486
      └ IActivityManagerSingleton.get()   ActivityManager.java:5495
          └ ServiceManager.getService(Context.ACTIVITY_SERVICE)   ActivityManager.java:5499
              └ ServiceManager.getService(name)   ServiceManager.java:169
                  └ Binder.allowBlocking(rawGetService(name))      ServiceManager.java:175
                      └ → /dev/binder → servicemanager (FLOW-04)
```

**边界判据**：`rawGetService` 发出 `getService` 事务 = 交棒完成。缓存命中时（`sCache.get(name) != null`，[`ServiceManager.java:172`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L172)）不产生新事务——**排查时要意识到第二次以后可能看不到这次 IPC**。

### 6.4 与 FLOW-03 的其他交界

- 应用的 `PathClassLoader` 由 `LoadedApk` 在 `handleBindApplication` 里建，**不在本流程**；本流程 `findStaticMain` 的 `classLoader` 是 `null`（[`ZygoteConnection.java:540`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L540)）。
- `--nice-name` 同时影响三处：进程名（`Zygote.setAppProcessName`，[`Zygote.java:917`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L917)）、主线程名（`SetThreadName`，[`com_android_internal_os_Zygote.cpp:2142`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2142)）、SELinux domain 选择（`selinux_android_setcontext` 第四参，`:2134`）。FLOW-03 讨论 `ProcessRecord.processName` 时应回溯到这里。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `main` | [`frameworks/base/cmds/app_process/app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) | app_process 进程入口；zygote/tool 两角色的分岔起点 |
| `AppRuntime::onStarted` | [`frameworks/base/cmds/app_process/app_main.cpp:79`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L79) | 非 zygote 工具模式（am/pm）起线程池并 `callMain` |
| `AppRuntime::onZygoteInit` | [`frameworks/base/cmds/app_process/app_main.cpp:92`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L92) | fork 后子进程启动 Binder 线程池（调用于 `:96`） |
| `AndroidRuntime::start` | [`frameworks/base/core/jni/AndroidRuntime.cpp:1189`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1189) | 判定 primary zygote、建 VM、调 `ZygoteInit.main` |
| `JNI_CreateJavaVM` 调用点 | [`frameworks/base/core/jni/AndroidRuntime.cpp:1148`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1148) | 全进程唯一一次 VM 创建，fork 可行性的前提 |
| `CallStaticVoidMethod(ZygoteInit.main)` | [`frameworks/base/core/jni/AndroidRuntime.cpp:1298`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1298) | 从 native 进入 Java 侧 zygote 主函数 |
| `nativeZygoteInit`（JNI 实现） | [`frameworks/base/core/jni/AndroidRuntime.cpp:261`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L261) | 桥接到 `gCurRuntime->onZygoteInit()` |
| `AndroidRuntime::exit` | [`frameworks/base/core/jni/AndroidRuntime.cpp:1315`](../../../../../AOSP/aosp/frameworks/base/core/jni/AndroidRuntime.cpp#L1315) | 进程退出收尾；`::_exit(code)` 在 `:1331` |
| `ZygoteInit.main` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:763`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L763) | zygote 主函数：禁线程→preload→GC→initNativeState→select loop |
| `ZygoteInit.preload` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:125`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L125) | COW 共享内容总清单（类/资源/HAL/图形驱动/so/WebView） |
| `ZygoteInit.preloadClasses` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:258`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L258) | 读 preloaded-classes 并触发 static initializer |
| `ZygoteInit.forkSystemServer` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:624`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L624) | 硬编码参数 fork system_server，不经 select loop |
| `ZygoteInit.zygoteInit` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:922`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L922) | fork 后到 `ActivityThread` 之间的四步胶水 |
| `ZygoteInit.childZygoteInit` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:942`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L942) | child zygote 专用，**跳过** Binder 线程池初始化 |
| `ZygoteServer.runSelectLoop` | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:394`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L394) | zygote 主循环：poll/accept/processCommand，子进程提前 return |
| `multipleForksOK` 计算 | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:518`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L518) | 决定是否走“一次 fork 多子进程”快路径 |
| 子进程 `command==null` 断言 | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:528`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L528) | 防跨 fork 状态混用 |
| 父进程 `command!=null` 断言 | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:535`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L535) | 同上，父进程侧 |
| `ZygoteServer.setForkChild` | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:171`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L171) | 子进程标记自己不再是 server |
| `ZygoteConnection.processCommand` | [`frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java:120`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L120) | 解析命令、安全检查、选 fork 路径 |
| fork 路径四条件判定 | [`frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java:253`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L253) | `multipleOK`/invokeWith/childZygote/peerUid 分岔 |
| `ZygoteConnection.handleChildProc` | [`frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java:517`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L517) | 子进程：关 socket→设进程名→`zygoteInit` |
| `ZygoteConnection.handleParentProc` | [`frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java:558`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteConnection.java#L558) | 父进程：setpgid→写回 pid+usingWrapper（`:643`） |
| `ZygoteArguments.getInstance` | [`frameworks/base/core/java/com/android/internal/os/ZygoteArguments.java:265`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteArguments.java#L265) | 读 argc，0 表示 EOF |
| `ZygoteArguments.parseArgs` | [`frameworks/base/core/java/com/android/internal/os/ZygoteArguments.java:279`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteArguments.java#L279) | 逐行前缀匹配解析 `--setuid=` 等 |
| `ZygoteCommandBuffer.getCount` | [`frameworks/base/core/java/com/android/internal/os/ZygoteCommandBuffer.java:102`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteCommandBuffer.java#L102) | 读命令行数（线格式第一行） |
| `Zygote.forkAndSpecialize` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:365`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L365) | Java 侧包 `preFork`/`postForkCommon`，调 native |
| `Zygote.forkSimpleApps` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:726`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L726) | “一次 fork 多子进程”的 Java 入口 |
| `Zygote.childMain` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:750`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L750) | USAP 进程等待并执行特化的主函数 |
| `Zygote.forkUsap` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:665`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L665) | 预 fork 一个不特化的 USAP |
| `Zygote.initNativeState` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:579`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L579) | 从 `ANDROID_SOCKET_*` 取监听 fd |
| `ZygoteProcess.start` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:338`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L338) | AMS 侧起进程公开入口，把异常包成 RuntimeException |
| `zygoteSendArgsAndGetResult` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:416`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L416) | 参数注入防护（`:424`）+ 线格式拼装（`:443`） |
| `attemptZygoteSendArgsAndGetResult` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:459`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L459) | 写请求、读 pid/usingWrapper；`pid<0` 抛异常（`:475`） |
| `attemptUsapSendArgsAndGetResult` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:488`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L488) | USAP 路径，`usingWrapper` 恒 false |
| `shouldAttemptUsapLaunch` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:524`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L524) | USAP 四条件判定（`:525-528`） |
| `policySpecifiesUsapPoolLaunch` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:539`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L539) | 仅“延迟敏感且非系统进程”可用 USAP |
| `commandSupportedByUsap` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:573`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L573) | 九类禁用前缀（`:554`）+ wrap property 检查 |
| `openZygoteSocketIfNeeded` | [`frameworks/base/core/java/android/os/ZygoteProcess.java:1079`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ZygoteProcess.java#L1079) | primary/secondary 按 ABI 选路，失败抛 `ZygoteStartFailedEx` |
| `zygote::ForkCommon` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2414`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2414) | fork 前后公共处理：优先级/信号/fd 表/malloc purge/`fork()` |
| `fork()` 调用点 | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2468`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2468) | 真正的分岔点 |
| `PreApplicationInit` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:638`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L638) | 子进程标记非 zygote、设 jemalloc decay |
| `nativeForkAndSpecialize` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2521`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2521) | 算 capabilities、收集待关 fd、调 ForkCommon |
| `nativeForkSystemServer` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2578`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2578) | system_server 专用 fork，含 `waitpid` 死亡检测（`:2612`） |
| `SpecializeCommon` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:1898`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L1898) | 34 步特化：capabilities/mount ns/uid/gid/seccomp/SELinux/nice name |
| `ensureInAppMountNamespace` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:564`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L564) | `unshare(CLONE_NEWNS)`，每应用独立 mount namespace |
| `SetUpSeccompFilter` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:646`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L646) | 按 uid 选 app/system seccomp filter |
| `DropCapabilitiesBoundingSet` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:670`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L670) | 不可逆 drop bounding set 外的 capability |
| `selinux_android_setcontext` 调用 | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2134`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2134) | SELinux domain 切换（uid+se_info+nice_name 共同决定） |
| `SetThreadName` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2142`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2142) | 主线程名改为 nice name，便于 audit/tombstone |
| `ZygoteFailure` | [`frameworks/base/core/jni/com_android_internal_os_Zygote.cpp:2389`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_Zygote.cpp#L2389) | 特化失败统一出口，`env->FatalError` 抛成 Java 异常 |
| `nativeForkRepeatedly` | [`frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp:394`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L394) | 一次 preFork 内连续多次 fork（multipleForksOK 实现） |
| `isSimpleForkCommand` | [`frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp:156`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L156) | 快路径准入校验（禁 wrapper/childZygote/capabilities） |
| `NativeCommandBuffer::getCount` | [`frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp:132`](../../../../../AOSP/aosp/frameworks/base/core/jni/com_android_internal_os_ZygoteCommandBuffer.cpp#L132) | argc 合法性 + `MAX_COMMAND_BYTES` 上限 |
| `RuntimeInit.preForkInit` | [`frameworks/base/core/java/com/android/internal/os/RuntimeInit.java:221`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L221) | 故意在 fork 前做，让所有子进程共享结果 |
| `RuntimeInit.commonInit` | [`frameworks/base/core/java/com/android/internal/os/RuntimeInit.java:236`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L236) | 装 uncaught handler、时区、log manager、http agent |
| `RuntimeInit.applicationInit` | [`frameworks/base/core/java/com/android/internal/os/RuntimeInit.java:374`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L374) | 设 targetSdk/exitWithoutCleanup，返回 `MethodAndArgsCaller` |
| `RuntimeInit.findStaticMain` | [`frameworks/base/core/java/com/android/internal/os/RuntimeInit.java:315`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L315) | 反射找 `main`，用 trampoline 清栈帧 |
| `RuntimeInit$MethodAndArgsCaller` | [`frameworks/base/core/java/com/android/internal/os/RuntimeInit.java:566`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/RuntimeInit.java#L566) | `mMethod.invoke(null, args)`，真正跳进 `ActivityThread.main` |
| `ZygoteHooks.preFork` | [`libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java:160`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L160) | 停 ART 守护线程并 nativePreFork |
| `ZygoteHooks.postForkChild` | [`libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java:192`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L192) | 子进程 post-fork：重置随机种子等 |
| `ZygoteHooks.postForkCommon` | [`libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java:222`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L222) | 父/子共同：重启守护线程、重建 JIT 池 |
| `ZygoteHooks.isIndefiniteThreadSuspensionSafe` | [`libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java:239`](../../../../../AOSP/aosp/libcore/dalvik/src/main/java/dalvik/system/ZygoteHooks.java#L239) | `multipleForksOK` 的第二个条件 |
| `Runtime::PreZygoteFork` | [`art/runtime/runtime.cc:810`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L810) | 删 JIT 线程池、断言单线程、首次 fork 修 trampoline |
| `Runtime::PostZygoteFork` | [`art/runtime/runtime.cc:857`](../../../../../AOSP/aosp/art/runtime/runtime.cc#L857) | 重建 JIT 线程池 |
| `Jit::PreZygoteFork` | [`art/runtime/jit/jit.cc:1530`](../../../../../AOSP/aosp/art/runtime/jit/jit.cc#L1530) | `thread_pool_->DeleteThreads()`（`:1534`） |
| `Heap::PreZygoteFork` | [`art/runtime/gc/heap.cc:2438`](../../../../../AOSP/aosp/art/runtime/gc/heap.cc#L2438) | 建 zygote space（COW 共享堆的物理基础） |
| `Heap::HasZygoteSpace` | [`art/runtime/gc/heap.h:829`](../../../../../AOSP/aosp/art/runtime/gc/heap.h#L829) | 判定 `zygote_space_ != nullptr` |
| `ProcessState::startThreadPool` | [`frameworks/native/libs/binder/ProcessState.cpp:193`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L193) | 起 Binder 池线程（`spawnPooledThread`，`:203`） |
| `ServiceManager.getService` | [`frameworks/base/core/java/android/os/ServiceManager.java:169`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L169) | H-APP-TO-BINDER 的实际发起函数 |
| `ActivityManager.getService` | [`frameworks/base/core/java/android/app/ActivityManager.java:5486`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityManager.java#L5486) | 应用侧首次取 AMS 的 Binder |
| `ActivityThread.main` | [`frameworks/base/core/java/android/app/ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543) | 应用进程 Java 侧主函数，本流程终点 |
| `ActivityThread.attach` | [`frameworks/base/core/java/android/app/ActivityThread.java:8267`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8267) | `attachApplication` 发起处（`:8280`），H-ZYGOTE-TO-APP 边界 |
| `ProcessList.startProcess` | [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2355`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2355) | AMS 侧组装参数并调 `Process.start`（`:2497`） |
| `ProcessList` 同步路径异常处理 | [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2115`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2115) | `Failure starting process` + `forceStopPackageLocked(...,… |
| `AssetManager.createSystemAssetsInZygoteLocked` | [`frameworks/base/core/java/android/content/res/AssetManager.java:250`](../../../../../AOSP/aosp/frameworks/base/core/java/android/content/res/AssetManager.java#L250) | framework 资源在 zygote 内 mmap，全应用共享 |
| `CustomPrivApp` 二次 fork 示例 | [`packages/apps/CustomPrivApp/jni/native-lib.cpp:91`](../../../../../AOSP/aosp/packages/apps/CustomPrivApp/jni/native-lib.cpp#L91) | 应用进程内再 `fork()` 的实验代码（3.12 分析对象） |
| `CustomPrivApp` COW 验证点 | [`packages/apps/CustomPrivApp/jni/native-lib.cpp:103`](../../../../../AOSP/aosp/packages/apps/CustomPrivApp/jni/native-lib.cpp#L103) | 子进程改写栈/堆变量，验证 COW 隔离 |
| `CustomPrivApp` 子进程收尾 | [`packages/apps/CustomPrivApp/jni/native-lib.cpp:166`](../../../../../AOSP/aosp/packages/apps/CustomPrivApp/jni/native-lib.cpp#L166) | 子进程 `_exit(0)`——裸 fork 唯一安全退出方式 |
