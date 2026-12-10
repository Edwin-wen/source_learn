---
doc_id: FLOW-03
title: Activity 启动全链路：startActivity → 进程拉起 → 生命周期回调
owner: flow-activity
status: done
confidence: high
scope_in:
  - "Activity.startActivity / Instrumentation.execStartActivity 客户端侧"
  - "ATMS.startActivity / startActivityAsUser 的入参校验与用户校验"
  - "ActivityStarter.execute / executeRequest 的权限、Intent 解析、Task 匹配"
  - "ActivityTaskSupervisor.startSpecificActivity 的冷/热分叉"
  - "AMS/ProcessList 通过 zygote 拉起进程与 attachApplication 回填"
  - "ClientTransaction / TransactionExecutor 的事务打包与顺序执行"
  - "ActivityThread.handleLaunchActivity → performLaunchActivity → onCreate/onStart/onResume"
  - "WMS.relayoutWindow / finishDrawing 与首帧、启动超时判定"
scope_out:
  - "Surface 内部合成与 RenderThread 绘制细节（见 FLOW-05）"
  - "输入事件分发与 ANR 输入超时（见 FLOW-06）"
  - "zygote fork / SpecializeCommon 内部（见 FLOW-02）"
  - "Binder 驱动层一次拷贝与线程池（见 FLOW-04）"

entry_anchor: "ActivityStarter.execute @ frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:715"
exit_anchor:  "ActivityRecord.onWindowsDrawn @ frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:6946"

handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-ZYGOTE-TO-APP"
    from: "zygote fork 完成，子进程经 RuntimeInit→ActivityThread.main，Binder 线程池就绪"
    to:   "ActivityManagerService.attachApplicationLocked 收到 attachApplication（frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4560）"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-ACTIVITY-TO-RENDER"
    from: "onResume 完成、relayout 完成窗口布局，ViewRootImpl 就绪"
    to:   "ViewRootImpl.setView → scheduleTraversals → 首帧 traversal（frameworks/base/core/java/android/view/ViewRootImpl.java:2689）"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "Binder 事务机制（双向：AMS↔App 的 IApplicationThread / IActivityManager）"
    to:   "Activity 启动中所有跨进程调用（IApplicationThread.scheduleTransaction，frameworks/base/core/java/android/app/IApplicationThread.aidl:162）"
  - peer: TIF-01
    direction: out
    anchor_id: "H-FLOW03-TO-TIF"
    from: "TV 应用的 Activity 完成 onResume，窗口与 Surface 就绪"
    to:   "TvInputManager.createSession 建立输入会话（frameworks/base/services/core/java/com/android/server/tv/TvInputManagerService.java:1570）"

open_questions:
  - "本树 ActivityTaskManagerService.logAppTooSlow（frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5597）被 `if (true || Build.IS_USER)`（:5598）短路，launch tick / pause 超时的 app_slow trace 实际不会落盘；因此「Activity 启动慢」只能从 EventLog/Perfetto 判定，无法从 /data/anr/app_slow* 判定，是否为该分支的临时调试残留未在代码注释中说明。"
  - "ActivityStarter 的 Request.resolveActivity（frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:532）依赖 ActivityTaskSupervisor.resolveIntent/resolveActivity 的 matchFlags 细节，PackageManager 内部打分与 directBoot 过滤未逐行展开（超出本流程边界）。"
  - "shouldDispatchCompatClientTransactionIndependently(r.mTargetSdk)（调用点 frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:956）对 targetSdk<35 的兼容分支未展开，其与 bundleClientTransactionFlag 的组合行为只按本树默认值（固定 ENABLED）描述。"
  - "Starting Window（SnapshotStartingWindow / SplashScreen）在 SystemUI 侧的 View 构建未纳入本流程，仅说明 removeStartingWindow 的触发点。"
---

## 1. 一句话总览

应用进程调用 `startActivity` 后，请求经 Binder 进入 system_server 的 ATMS，由 `ActivityStarter` 完成权限与 Intent/Task 判定；`ActivityTaskSupervisor.startSpecificActivity`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1073`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1073)）做**唯一分叉**——目标进程已 attach 就直接下发 `ClientTransaction`，未启动则经 AMS/ProcessList 让 zygote fork 新进程，待 `attachApplication` 回来后由 `RootWindowContainer` 重新扫描并**补发**同一个 launch 事务；客户端 `TransactionExecutor` 按 Item 顺序把 `LaunchActivityItem` 与 `ResumeActivityItem` 翻译成 `onCreate→onStart→onResume`，`onResume` 内 `addView` 建窗、首个 traversal 里 `relayout` 拿 Surface 并绘制首帧。

## 2. 时序图

![03-activity-launch 流程图 1](./images/03-activity-launch-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant App as 调用方进程
    participant Instr as Instrumentation
    participant ATMS as ATMS(system_server)
    participant AS as ActivityStarter
    participant ATS as ActivityTaskSupervisor
    participant AMS as ActivityManagerService
    participant PL as ProcessList
    participant Z as zygote
    participant NT as 目标进程(ActivityThread)
    participant TE as TransactionExecutor
    participant WMS as WindowManagerService
    participant VR as ViewRootImpl

    App->>Instr: startActivity(intent)
    Instr->>ATMS: IActivityManager.startActivity (Binder)
    ATMS->>ATMS: startActivityAsUser: 包名/隔离/sandbox/用户校验
    ATMS->>AS: obtainStarter().setXxx().execute()
    AS->>AS: execute(): fd 检查, resolveActivity
    AS->>AS: executeRequest(): 权限/防火墙/BAL/拦截器
    AS->>AS: startActivityInner(): 复用 Task / singleTop
    AS->>ATS: resumeFocusedTasksTopActivities
    ATS->>ATS: TaskFragment.resumeTopActivity: startPausing(旧 Activity)
    Note over ATS: 分叉点 startSpecificActivity:1073
    alt 目标进程已 attach (hot/warm)
        ATS->>NT: realStartActivityLocked → scheduleTransactionAndLifecycleItems
    else 目标进程未启动 (cold) —— 冷启动分支
        ATS->>AMS: startProcessAsync（Handler 异步，避免持 WM 锁回调 AMS）
        AMS->>PL: startProcessLocked
        PL->>Z: zygote socket 请求 fork（FLOW-02 边界）
        Z-->>NT: fork 完成, ActivityThread.main
        NT->>AMS: attachApplication(mAppThread, startSeq)
        AMS->>NT: bindApplication
        NT->>AMS: finishAttachApplication(startSeq)
        AMS->>ATMS: mAtmInternal.attachApplication(wpc)
        ATMS->>ATMS: RootWindowContainer 重新扫描全部 ActivityRecord
        ATMS->>NT: realStartActivityLocked → 补发 launch 事务
    end
    NT->>TE: EXECUTE_TRANSACTION → TransactionExecutor.execute
    TE->>NT: cycleToPath ON_CREATE → handleLaunchActivity → performLaunchActivity → onCreate
    TE->>NT: ON_START → handleStartActivity → onStart (+onRestoreInstanceState/onPostCreate)
    TE->>NT: ResumeActivityItem → handleResumeActivity → onResume
    NT->>WMS: wm.addView(decor) → ViewRootImpl.setView → addToDisplay
    NT->>VR: scheduleTraversals → performTraversals
    VR->>WMS: relayoutWindow (拿 SurfaceControl, 首帧 RELAYOUT_RES_FIRST_TIME)
    VR->>VR: draw
    VR->>WMS: finishDrawing → finishDrawingWindow
    WMS->>WMS: performShowLocked → onFirstWindowDrawn
    WMS-->>App: onWindowsDrawn → "Displayed ..." 日志
```

</details>

## 3. 分阶段详解

### 3.1 客户端发起：从 StartActivity 到 Binder 调用

- **做什么**：`Activity.startActivity(intent)` 补默认 options 后转 `startActivityForResult(intent, -1)`，最终由 `Instrumentation.execStartActivity` 把 Intent 序列化前做 `prepareToLeaveProcess` 并从 `ActivityTaskManager.getService()` 发起 Binder 调用。
- **关键代码**：
  - [`frameworks/base/core/java/android/app/Activity.java:6288`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L6288) → `startActivity(Intent, Bundle)`
  - [`frameworks/base/core/java/android/app/Activity.java:6667`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L6667) → `startActivityForResult(String who, Intent, int, Bundle)`
  - [`frameworks/base/core/java/android/app/Instrumentation.java:1956`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L1956) → `execStartActivity(...)`
  - [`frameworks/base/core/java/android/app/Instrumentation.java:2000`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L2000) → `ActivityTaskManager.getService().startActivity(...)`
- **为什么这样设计**：把「谁在启动」（`whoThread` 即 IApplicationThread、`token` 即 ActivityRecord 的 appToken）作为参数上送，system_server 才能反查 `WindowProcessController` 做权限与 UID 校验，而不信任客户端自报的包名。`Instrumentation` 这一层同时是 `ActivityMonitor` 拦截点，便于测试框架不出进程就拦下启动。

### 3.2 ATMS 入口分流：startActivity / startActivityAsUser / startActivityForResult

- **做什么**：三个层级别混用。`startActivity` 只把 userId 填成调用者当前用户后转 `startActivityAsUser`；`startActivityAsUser` 有两个重载，public 版补 `validateIncomingUser=true`，private 版才做真正的校验并 `obtainStarter`。客户端 `startActivityForResult` **不是**服务端方法名，它落在 `startActivity` 的 `requestCode` 参数里。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1222`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1222) → `startActivity(...)`
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1247`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1247) → `startActivityAsUser(...)` public
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1263`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1263) → private `startActivityAsUser(..., boolean validateIncomingUser)`
  - `:1269` `assertPackageMatchesCallingUid`、`:1270` `enforceNotIsolatedCaller`
  - `:1294` `getActivityStartController().obtainStarter(intent, "startActivityAsUser")`
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityStartController.java:130`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStartController.java#L130) → `obtainStarter`
- **为什么这样设计**：`assertPackageMatchesCallingUid` 保证 callingPackage 与 Binder UID 一致（否则可用他人包名骗取权限）；`enforceNotIsolatedCaller` 禁止 isolated 进程发启动；sandbox 相关校验（`:1272-1289`）在入口就把 SDK Sandbox 越权挡掉，避免污染后续 Task 逻辑。`obtainStarter` 走对象池（`ActivityStartController` 的 factory），因为每次点击都可能 new 一个 ActivityStarter，GC 压力不可接受。

### 3.3 ActivityStarter.execute：fd 检查、Intent 解析、metrics 起点

- **做什么**：`execute()` 是「一次启动」的事务外壳：拒绝带 fd 的 Intent（防泄漏）、清 `EXTENDED_FLAG_FILTER_MISMATCH`、通知 `ActivityMetricsLogger` 记录启动起点、若 `activityInfo == null` 则现场解析、识别关机/重启 Intent 打 checkpoint，然后进 `executeRequest`；结束后统一 `Slog.i` 输出 `START u.. {...} with ... from uid ..` 一行（`mRequest.logMessage`）。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:715`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L715) → `int execute()`
  - `:734` → `notifyActivityLaunching(...)`
  - `:747` → `mRequest.resolveActivity(mSupervisor)`（实现在 `:532`）
  - `:781` → `executeRequest(mRequest)`
  - `:817` → `notifyActivityLaunched(...)`；`:821` → `waitResultIfNeeded`（`startActivityAndWait` 用）
- **为什么这样设计**：Intent 里的 fd 是跨进程泄漏的高发点，在入口直接抛 `IllegalArgumentException("File descriptors passed in Intent")`；`Binder.clearCallingIdentity()`（`:774`）让后续以 system 身份读 PMS/WMS，避免调用方权限不足导致解析失败。metrics 起点必须在解析**之前**建立，否则解析耗时会被算进「启动耗时」之外，导致 `Displayed` 时间失真。

### 3.4 executeRequest：权限 / Intent / Task 三重检查（必答问题 1）

按代码顺序，检查依次是：

1. **reason 非空**（`:934`），空则 `IllegalArgumentException`。
2. **caller 反查进程**（`:972-983`）：`getProcessController(caller)` 成功则用真实 pid/uid 覆盖；失败记 `START_PERMISSION_DENIED`，日志 `Unable to find app for caller ...`。
3. **resultTo → sourceRecord**（`:999-1010`）：`ActivityRecord.isInAnyTask(resultTo)`，仅当 `requestCode >= 0 && !sourceRecord.finishing` 才建立 resultRecord。
4. **FLAG_ACTIVITY_FORWARD_RESULT 冲突**（`:1014-1019`）：同时带 forward 与 requestCode 直接返回 `START_FORWARD_AND_REQUEST_CONFLICT`。
5. **Intent 解析结果**：`intent.getComponent() == null` → `START_INTENT_NOT_RESOLVED`（`:1050`）；`aInfo == null` → `START_CLASS_NOT_FOUND`（`:1055`），并尝试 `PackageArchiver` 触发 unarchive。
6. **Voice 校验**：voice task 内跨 uid 启动需 `CATEGORY_VOICE` 且 `activitySupportsIntentAsUser`，否则 `START_NOT_VOICE_COMPATIBLE`。
7. **checkStartAnyActivityPermission**（`:1122`，实现在 [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1111`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1111)）：有 `START_ANY_ACTIVITY` 或「recents 且在既有 task 内启动」直接放行；否则算 `componentRestriction` / `actionRestriction`。抛 `SecurityException` 时若目标包对调用者不可见，改写为 `START_CLASS_NOT_FOUND` 以免泄露包存在性（`:1126-1147`）。
8. **IntentFirewall**（`:1148`）与 **PermissionPolicyInternal**（`:1150`）：任一否决即 `abort`。
9. **BackgroundActivityStartController.checkBackgroundActivityStart**（`:1165`，实现 [`frameworks/base/services/core/java/com/android/server/wm/BackgroundActivityStartController.java:661`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/BackgroundActivityStartController.java#L661)）：BAL 判定，结果写进日志 `(balVerdict)`。
10. **ActivityStarterInterceptor**（`:1207`）：静默模式（quit mode）/ 应用被挂起时改写 intent/aInfo/uid，典型的「转到系统提示页」。
11. `abort` → `START_ABORTED`（`:1233`，对外仍是 `START_SUCCESS`，见 `getExternalResult`）。
12. **权限复核（permissions review）**（`:1240` 起）：`isPermissionsReviewRequired` 时把 intent 换成 `ACTION_REVIEW_PERMISSIONS` 并塞 `PendingIntent` 原样重发；ephemeral app 换成 installer。
13. **Task 匹配**：真正在 `startActivityInner`，见 3.5。

- **为什么这样设计**：把「能否启动」的判定集中在一个函数里，返回值是 `START_*` 码而非抛异常，因为客户端 `checkStartActivityResult`（[`frameworks/base/core/java/android/app/Instrumentation.java:2005`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L2005)）要把错误码翻译成 `ActivityNotFoundException` 等；只有 `SecurityException` 是刻意保留的（涉及跨用户/跨 app 的强语义）。

### 3.5 startActivityUnchecked / startActivityInner：Task 匹配与复用

- **做什么**：`startActivityUnchecked` 先建 `TRANSIT_OPEN` 过渡、`deferWindowLayout` 冻结布局，再调 `startActivityInner` 做真正的 task 决策：`setInitialState` 灌入 mStartActivity/mLaunchFlags → `computeLaunchingTaskFlags` → `getReusableTask`（按 launchMode、NEW_TASK、SINGLE_INSTANCE、`findTask`/`findActivity` 找可复用 Task）→ `computeTargetTask` → `isAllowedToStart` → `recycleTask`（清空被复用的 task）→ `deliverToCurrentTopIfNeeded`（singleTop 命中则只发 `onNewIntent`，返回 `START_DELIVERED_TO_TOP`）→ `getOrCreateRootTask` / `setNewTask` / `addOrReparentStartingActivity` → `grantUriPermissionUncheckedFromIntent` → `startActivityLocked`（插到 task 顶部）→ `resumeFocusedTasksTopActivities`。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:1514`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L1514) → `startActivityUnchecked`
  - `:1544` `mService.deferWindowLayout()`、`:1559` `continueWindowLayout()`
  - `:1707` → `startActivityInner`
  - `:1749` → `isAllowedToStart`（实现 `:2019`：包名为空→CLASS_NOT_FOUND；home 不能在该 display 启动→CANCELED；BAL 在新 task / uid 不在场时 abort；LockTask 违规→`START_RETURN_LOCK_TASK_MODE_VIOLATION`；DWPC 不允许→ABORTED）
  - `:1801` `recycleTask`（实现 `:2127`）；`:2221` `deliverToCurrentTopIfNeeded`
  - `:1882` `mTargetRootTask.startActivityLocked(...)`（实现 [`frameworks/base/services/core/java/com/android/server/wm/Task.java:5230`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Task.java#L5230)）
  - `:1915` `mRootWindowContainer.resumeFocusedTasksTopActivities(...)`
- **为什么这样设计**：`startActivityInner` 可能因 `isAllowedToStart` 直接返回，所以过渡（Transition）在 `startActivityUnchecked` 里先建后 `abort`，避免 abort 时留下一半动画；`deferWindowLayout` 是为了让「插入 Activity + 移动 Task 到前台」这一串改动合并成一次 layout pass，否则每步都触发 traversal。

### 3.6 分叉点：startSpecificActivity（必答问题 2）

- **做什么**：`startSpecificActivity(r, andResume, checkConfig)` 先用 `getProcessController(r.processName, r.info.applicationInfo.uid)` 查目标进程：
  - **已启动**（`wpc != null && wpc.hasThread()`）→ `realStartActivityLocked` 直接下发事务并 `return`；
  - **RemoteException**（进程刚好死了）→ 记 `knownToBeDead = true`，把 wpc 从 `mProcessNames`/`mProcessMap` 摘掉，**穿透**到进程拉起；
  - **未启动** → `mService.startProcessAsync(r, knownToBeDead, isTop, HOSTING_TYPE_TOP_ACTIVITY|ACTIVITY)`。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1073`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1073) → 函数入口
  - `:1075-1076` 查进程；`:1081` `realStartActivityLocked(...)`；`:1090` `knownToBeDead = true`；`:1092-1093` 清理进程记录
  - `:1106` `mService.startProcessAsync(...)`
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5148`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L5148) → `startProcessAsync`，用 `PooledLambda` 拼 `ActivityManagerInternal::startProcess` 后 `mH.sendMessage`（`:5157-5160`）
- **为什么这样设计**：分叉只此一处，等价于「进程存在性」是唯一判据，冷热差异不在这里体现（冷热是 metrics 口径，见 3.13）。`startProcessAsync` 必须走 Handler 异步：ATMS 持 `mGlobalLock`，而 AMS 的 `startProcess` 要拿 AMS 锁并回调 zygote，同步调用会形成 WM↔AMS 的锁序反转。

### 3.7 进程拉起：AMS → ProcessList → zygote（跨 FLOW-02）

- **做什么**：`ActivityManagerInternal.startProcess`（[`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:18958`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L18958)）加 `HostingRecord` 后调 `startProcessLocked`（`:3021` → [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2570`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2570)）。ProcessList 先尝试复用既有 `ProcessRecord`（`getProcessRecordLocked`；`app.getPid() > 0 && (!knownToBeDead && !app.isKilled()) || app.getThread() == null` 时直接复用并 `addPackage` 返回），否则 `newProcessRecordLocked`；系统未 ready 且不允许 boot 期启动则挂到 `mProcessesOnHold`；最后 `startProcessLocked(app, hostingRecord, zygotePolicyFlags, abiOverride)`（`:2070`）分配 `startSeq`、`mPendingStarts.put(startSeq, app)`（`:2097`），再由 `startProcess`（`:2355`）向 zygote 发 fork 请求。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:18958`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L18958) → `startProcess`
  - [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:3021`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L3021) → `startProcessLocked`
  - [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2570`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2570) → `startProcessLocked(processName, info, ...)`
  - [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2070`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2070) → 内部 `startProcessLocked`；`:2092` `startSeq = ++mProcStartSeqCounter`；`:2097` `mPendingStarts.put`
  - [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2355`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2355) → `startProcess(...)`（`Start proc: <name>` trace）
  - [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2847`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2847) → `PROC_START_TIMEOUT_MSG` 定时（`:2766` `handleProcessStartedLocked` 注册 pid 时）
- **为什么这样设计**：`startSeq` 是防「串号」的关键——进程 attach 时带上它，AMS 用它区分「同一个 pid 被复用」与「旧进程迟到的 attach」（`attachApplicationLocked` 的 `:4573-4591` 不匹配就 `Slog.wtf` 并把 app 置 null）。`mPendingStarts` 让 attach 早于 AMS 记账的竞态也能找到 ProcessRecord（`:4597-4607`）。

### 3.8 pause 与 launch 的先后（必答问题 3）

- **做什么**：顺序是 **旧 Activity `onPause` 完成 → 新 Activity `onCreate/onStart/onResume`**。`TaskFragment.resumeTopActivity` 里 `mResumedActivity != null` 就 `startPausing(...)`，随即 `if (pausing) return true` 提前返回；`realStartActivityLocked` 开头再用 `allPausedActivitiesComplete()` 与 `startPausing` 双保险，未 pause 完直接 `return false`。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1295`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1295) → `resumeTopActivity`
  - `:1372` → `startPausing(mTaskSupervisor.mUserLeaving, false, next, "resumeTopActivity")`；`:1375-1398` `if (pausing) { ... return true; }`
  - `:1729` → `startPausing`；`:1832` `acquireLaunchWakelock()`；`:1854` `prev.schedulePauseTimeout()`
  - `:1874` → `schedulePauseActivity` → `PauseActivityItem.obtain(...)`（`:1882-1884`）
  - `:1895` → `completePause`；`:1948` `resumeFocusedTasksTopActivities`（pause 回执后重启 resume）
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:791`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L791) → `if (!mRootWindowContainer.allPausedActivitiesComplete()) return false;`
  - `:804-810` → `task.pauseActivityIfNeeded` / `taskFragment.startPausing`
  - [`frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java:3381`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java#L3381) → `allPausedActivitiesComplete`
- **为什么是这个顺序（可见性考量）**：新 Activity 首帧之前，WMS 需要知道「旧窗口是否还挡着」才能决定过渡动画类型（`TRANSIT_OPEN` vs `TRANSIT_CLOSE`）与截图/启动窗口；旧窗口若还在 `RESUMED`，其 Surface 仍按原 Z 序参与合成，新窗口 `relayout` 时算出的可见区域会是错的。同时 `startPausing` 里 `prev.pauseKeyDispatchingLocked()`（`:1842`）先把旧窗口的按键派发掐断，避免用户在新界面出现前误触旧界面。**但进程拉起不等 pause**：[`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1386-1393`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1386-L1393) 在 `pausing` 为真时就判断 `!next.isProcessRunning()` 并提前 `startProcessAsync`，把「等 pause 回执」与「等 fork」两段串行改成并行——这是冷启动能压到几百 ms 的关键优化。

### 3.9 realStartActivityLocked：打包 ClientTransaction

- **做什么**：`proc.pauseConfigurationDispatch()` 延迟配置分发 → `r.startLaunchTickingLocked()` 记 launch tick 起点 → `r.setProcess(proc)` → `ensureVisibilityAndConfig`（checkConfig 时）→ keyguard 可见性 → 组装 `LaunchActivityItem`（intent/info/配置/deviceId/savedState/results/newIntents/assistToken/…）→ 选终态：`andResume ? ResumeActivityItem.obtain(...) : PauseActivityItem.obtain(...)` → `scheduleTransactionAndLifecycleItems(..., shouldDispatchImmediately=true)`；若 `r.launchFailed` 已是第二次失败则 `finishIfPossible("2nd-crash")`。
- **关键代码**：
  - [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:788`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L788) → `realStartActivityLocked`
  - `:931-941` → `LaunchActivityItem.obtain(...)`；`:943-949` 终态选择
  - `:960-963` → `scheduleTransactionAndLifecycleItems(proc.getThread(), launchActivityItem, lifecycleItem, true)`
  - [`frameworks/base/services/core/java/com/android/server/wm/ClientLifecycleManager.java:141`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ClientLifecycleManager.java#L141) → 该方法实现（`bundleClientTransactionFlag()` 分支把两个 Item 塞进同一 ClientTransaction）
  - 失败路径 `:987-1002`：`r.launchFailed` 二次失败 → `proc.appDied("2nd-crash")`
  - 成功收尾 `:1014` → `rootTask.minimalResumeActivityLocked(r)`（[`frameworks/base/services/core/java/com/android/server/wm/Task.java:4949`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Task.java#L4949)，仅 SET STATE=RESUMED + `completeResumeLocked`，真正 resume 在客户端）
- **为什么这样设计**：`shouldDispatchImmediately=true` 的注释写得很直白——冷启动时必须立刻知道 Binder 是否寄达，寄不到好当场重启进程重试（`:961-962`）；非冷启动则可以攒到 `performSurfacePlacement` 一起发（`ClientLifecycleManager.dispatchPendingTransactions`）。`LaunchActivityItem` 里塞了 `activityClientController`（`proc.hasEverLaunchedActivity() ? null : ...`，`:870-871`），让客户端省一次 `getActivityClientController` 的 Binder 往返。

### 3.10 ClientTransaction 的 Item 与 TransactionExecutor 的顺序（必答问题 4）

- **打包了哪些 Item**：本树 `bundleClientTransactionFlag` 是 **固定 ENABLED 的只读 flag**（`frameworks/base/core/java/android/window/flags/windowing_sdk.aconfig:9`，值见 `build/release/aconfig/trunk_food/com.android.window.flags/bundle_client_transaction_flag_flag_values.textproto:3`），所以 `ClientTransaction.mTransactionItems` 生效，一次冷启动事务里是 **2 个 Item**：`LaunchActivityItem` + `ResumeActivityItem`（`andResume=false` 时是 `PauseActivityItem`）。其它场景会出现的 Item：`ActivityResultItem`、`NewIntentItem`、`PauseActivityItem`、`StopActivityItem`、`DestroyActivityItem`、`ActivityRelaunchItem`、`ActivityConfigurationChangeItem`、`MoveToDisplayItem`、`TopResumedActivityChangeItem`、`EnterPipRequestedItem`、`WindowContextInfoChangeItem` 等（目录 `frameworks/base/core/java/android/app/servertransaction/`）。
- **执行顺序**：`TransactionExecutor.execute` → `executeTransactionItems` 按 **list 顺序**遍历；遇到 lifecycle item 走 `executeLifecycleItem`（先 `cycleToPath(target, excludeLastState=true)` 补前序状态，再 `execute` 该 Item），非 lifecycle item 走 `executeNonLifecycleItem`（按 `shouldHaveDefinedPreExecutionState` 先 `cycleToPath` 到最近前序状态 → `execute` → `postExecute` → `cycleToPath(postExecutionState)`）。因此冷启动的实际调用序列是：Item[0]=Launch → 内部 `handleLaunchActivity`（ON_CREATE）；Item[1]=Resume → `cycleToPath(ON_RESUME, exclude=true)` 走 ON_START，再 `handleResumeActivity`。
- **关键代码**：
  - [`frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java:49`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java#L49)、`:91` `addTransactionItem`、`:229` `schedule()`、`:240` `obtain`
  - [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java:84`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java#L84) `execute`
  - `:144` `executeTransactionItems`；`:193` `executeNonLifecycleItem`；`:259` `executeLifecycleItem`
  - `:311` `performLifecycleSequence`（switch ON_CREATE/ON_START/… 映射到 `handleLaunchActivity`/`handleStartActivity`/`handleResumeActivity`）
  - [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutorHelper.java:67`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutorHelper.java#L67) `getLifecyclePath`
  - [`frameworks/base/core/java/android/app/servertransaction/LaunchActivityItem.java:106`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/LaunchActivityItem.java#L106) `execute` → `client.handleLaunchActivity(...)`
  - [`frameworks/base/core/java/android/app/servertransaction/ResumeActivityItem.java:71`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ResumeActivityItem.java#L71) `getTargetState() == ON_RESUME`
  - [`frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java:46-53`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java#L46-L53) 状态常量
- **为什么这样设计**：把「状态机」放在客户端执行，服务端只声明目标状态，是因为生命周期回调必须发生在 App 主线程且可能被 `Activity` 自身逻辑打断（如 `onCreate` 里又 `startActivity`）。`excludeLastState` 的意义是最后一步要用带参数的服务端 Item 执行（`ResumeActivityItem` 带 `procState`/`isForward`），不能由通用的 `cycleToPath` 顶替。

### 3.11 handleLaunchActivity → performLaunchActivity → onCreate/onStart/onResume（必答问题 5）

精确调用链（全部互相同步、均在 App 主线程）：

```
ActivityThread.handleLaunchActivity            frameworks/base/core/java/android/app/ActivityThread.java:4143
  ├─ applyPendingApplicationInfoChanges / mConfigurationController.handleConfigurationChanged
  ├─ HardwareRenderer.preload (硬件加速时)      :4166
  ├─ WindowManagerGlobal.initialize()           :4168
  └─ performLaunchActivity                     :3827
       ├─ getPackageInfo(CONTEXT_INCLUDE_CODE)  :3842
       ├─ createBaseContextForActivity          :4076(调用点 :3869)
       ├─ mInstrumentation.newActivity          :3886
       ├─ r.packageInfo.makeApplicationInner    :3904
       ├─ mActivities.put(r.token, r)           :3918
       ├─ activity.attach(...)                  :3944
       ├─ mInstrumentation.callActivityOnCreate :3975
       │    └─ Activity.performCreate           frameworks/base/core/java/android/app/Activity.java:8937
       │         └─ onCreate(icicle)            :8960
       └─ r.setState(ON_CREATE)                 :3984
  └─ pendingActions.setRestoreInstanceState/setCallOnPostCreate   :4179-4181

ActivityThread.handleStartActivity             frameworks/base/core/java/android/app/ActivityThread.java:4001
  ├─ activity.performStart(reason)             :4018 → frameworks/base/core/java/android/app/Activity.java:8992 → callActivityOnStart → onStart
  ├─ callActivityOnRestoreInstanceState        :4034
  └─ callActivityOnPostCreate                  :4043
ActivityThread.handleResumeActivity            frameworks/base/core/java/android/app/ActivityThread.java:5268
  └─ performResumeActivity                     :5196
       └─ r.activity.performResume(...)        :5234 → frameworks/base/core/java/android/app/Activity.java:9102 → callActivityOnResume → onResume → onPostResume
```

- **关键代码**：同上表；[`frameworks/base/core/java/android/view/WindowManagerGlobal.java:441`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/WindowManagerGlobal.java#L441) `root.setView(...)`、[`frameworks/base/core/java/android/app/ActivityThread.java:5330`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5330) `wm.addView(decor, l)`。
- **为什么这样设计**：`performLaunchActivity` 里 `r.activity = activity` 必须在 `callActivityOnCreate` **之前**赋值（`:3971` 注释明说），否则 `ActivityLifecycleCallbacks.onActivityCreated` 里 `ActivityThread.getActivity()` 查不到；`makeApplicationInner` 放在 `newActivity` 之后但在 `attach` 之前，保证 `Application.onCreate` 只跑一次且早于任何 Activity 回调。`handleLaunchActivity` 只负责 ON_CREATE，`onStart`/`onResume` 交给 `cycleToPath`，这样 `andResume=false` 的场景（启动即 paused，如 [`frameworks/base/services/core/java/com/android/server/wm/RecentsAnimation.java:152`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/RecentsAnimation.java#L152)）也能复用同一个 `LaunchActivityItem`。

### 3.12 WMS 介入：addWindow / relayout / 首帧（必答问题 6）

- **做什么**：`addWindow` 发生在 **`onResume` 之内**（`handleResumeActivity` 的 `wm.addView`，[`frameworks/base/core/java/android/app/ActivityThread.java:5330`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5330)），链路是 `WindowManagerGlobal.addView`（`:345`）→ `ViewRootImpl.setView`（[`frameworks/base/core/java/android/view/ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362)）→ `mWindowSession.addToDisplayAsUser`（`:1476`）→ `WindowManagerService.addWindow`（`:1448`），此时窗口被登记、InputChannel 建立、但 Surface 尚未按最终尺寸布局。**`relayout` 发生在 onResume 之后的第一次 traversal**：`scheduleTraversals`（`:2689`，`Choreographer.postCallback(CALLBACK_TRAVERSAL)`）→ `performTraversals`（`:3159`）→ `relayoutWindow`（`:3470`）→ `ViewRootImpl.relayoutWindow`（`:8827`）→ `WindowManagerService.relayoutWindow`（`:2188`），返回 `RELAYOUT_RES_FIRST_TIME` 时 `reportNextDraw("first_relayout")`（`:4023`）。
- **与首帧的关系**：`relayout` 只拿到/更新 `SurfaceControl`；真正「画完」是 `draw` 之后 `reportDrawFinished`（`:4852`）→ `mWindowSession.finishDrawing`（`:4855`）→ `Session.finishDrawing`（[`frameworks/base/services/core/java/com/android/server/wm/Session.java:328`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Session.java#L328)）→ `WindowManagerService.finishDrawingWindow`（`:2694`）→ `WindowState.finishDrawing`（`:5725`）→ 布局重跑后 `performShowLocked`（`:4329`）把 `mDrawState` 推到 `HAS_DRAWN` 并回调 `ActivityRecord.onFirstWindowDrawn`（`:6870`）。`onFirstWindowDrawn` 移除启动窗口（`removeStartingWindow`）并 `updateReportedVisibilityLocked`（`:7044`）→ 汇总出 `nowDrawn` → `onWindowsDrawn`（`:6946`）→ `ActivityMetricsLogger.notifyWindowsDrawn`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:789`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L789)）→ `finishLaunchTickingLocked` + `reportActivityLaunched`。
- **为什么这样设计**：`addWindow` 必须同步在 `onResume` 栈内完成，因为 `Activity.makeVisible()` 依赖 `mWindowAdded`；而 `relayout` 放到 traversal 里是因为窗口尺寸可能受 insets/旋转/多窗口影响，只有等到 vsync 对齐的一帧才能确定，且能省掉「resume 时量一次、布局时再量一次」的重复往返。首帧判定用 `finishDrawing`（客户端确认缓冲已提交）而非 `relayout`，否则「拿到 Surface 但画不出内容」会被误判为已显示，`Displayed` 时间会假性偏小。

### 3.13 冷/温/热启动的判定逻辑（必答问题 7）

判定**不在 ActivityStarter**，而在 `ActivityMetricsLogger` 的 metrics 口径：

- `notifyActivityLaunched`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:666`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L666)）里算 `processRunning = launchedActivity.app != null || getProcessController(...) != null`（`:675-680`），`processSwitch = !processRunning || !processRecord.hasStartedActivity(...)`（`:685-686`）。
- `TransitionInfo.create`（`:335`）三分类：`processRunning` 为真 → `!newActivityCreated && r.attachedToProcess()` 则 `TYPE_TRANSITION_HOT_LAUNCH`，否则 `TYPE_TRANSITION_WARM_LAUNCH`；`processRunning` 为假 → `TYPE_TRANSITION_COLD_LAUNCH`（`:343-352`）。注释特别说明：冷启动时 Task 可能仍在、startResult 是 `START_TASK_TO_FRONT`，也按 COLD 算（`:347-351`）。
- `getLaunchState`（`:512`）把类型映射为 `LAUNCH_STATE_WARM/HOT/RELAUNCH/COLD`；`logAppDisplayed`（`:1203`）输出 `Displayed <component> for user <n>: <duration>`。
- 反向修正：`notifyBindApplication`（`:971`）发现「启动时认为进程在跑，但 bindApplication 时进程其实死了」→ 把 `mProcessRunning=false`、类型改回 `TYPE_TRANSITION_COLD_LAUNCH` 并打印 `Process <name> restarted`（`:983-988`）。
- **为什么这样设计**：冷/温/热的唯一物理判据是「目标进程在启动请求到达时是否已 attach 且已有 started 状态的 Activity」，但服务端在 `notifyActivityLaunched` 时点进程可能还在 fork 中，所以用「事后修正」（`notifyBindApplication`）兜底；用 metrics 而非调度逻辑承载分类，避免分类影响真实调度语义。

### 3.14 启动超时：6 个定时器与日志形态（必答问题 8）

| 定时器 | 常量/位置 | 触发后行为 | 日志 |
| --- | --- | --- | --- |
| launch wake lock | `LAUNCH_TIMEOUT = 10s`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:188`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L188)），`acquireLaunchWakelock`（`:1394`）注册 | 仅释放 wakelock，不杀进程 | `Launch timeout has expired, giving up wake lock!`（`:2648`） |
| launch tick | `LAUNCH_TICK = 500ms`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:460`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L460)），`startLaunchTickingLocked`（`:6715`） | `logAppTooSlow`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5597`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L5597)） | **本树不产出日志**：`:5598` 是 `if (true || Build.IS_USER) return;`，函数被短路 |
| idle | `IDLE_TIMEOUT = 10s`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:182`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L182)），`scheduleIdleTimeout`（`:2232`，由 `ActivityRecord.completeResumeLocked` 在 [`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:6495`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L6495) 调用） | `IDLE_TIMEOUT_MSG`（`:2626`）→ `activityIdleFromMessage`（`:2601`）→ `activityIdleInternal(fromTimeout=true)`（`:1422`）→ `reportActivityLaunched(timeout=true)`（`:1432`），令等待方 `WaitResult.timeout=true`（`:637`） | 无固定 Slog 文案；仅在 `DEBUG_IDLE` 打开时打 `handleMessage: IDLE_TIMEOUT_MSG: r=...`（`:2627-2628`）。可观测点是 `am start -W` 返回的 `WaitTime` 与 `timeout` |
| pause | `PAUSE_TIMEOUT = 500ms`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:457`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L457)），`schedulePauseTimeout`（`:6556`） | `activityPaused(true)`（`mPauseTimeoutRunnable`，[`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:1011-1024`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L1011-L1024)） | `Activity pause timeout for <record>`（`:1016`） |
| 进程启动 | `PROC_START_TIMEOUT = 10s`（[`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:571`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L571)），注册于 [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2847`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2847) | `handleProcessStartOrKillTimeoutLocked`（`:4477`）→ `killLocked("start timeout", REASON_INITIALIZATION_FAILURE)` | `Process <app> failed to attach`（`:4502`） |
| bindApplication | `BIND_APPLICATION_TIMEOUT = 15s`（[`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:574`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L574)），`:4816-4819` 注册 | 软超时 `handleBindApplicationTimeoutSoft`（`:5039`，按 cpuDelay 顺延一次）→ 硬超时 `handleBindApplicationTimeoutHard`（`:5059`）→ ANR | `Extending process start timeout by Nms for ...`（`:5052`）/ ANR message `Process <app> failed to complete startup`（`:5062`） |

- **关键代码**：上表；另 [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:636`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L636) `reportActivityLaunched` 是「等待可见」的唤醒点，`waitActivityVisibleOrLaunched`（`:604`）在 `mGlobalLock.wait()` 上阻塞（仅 `startActivityAndWait` 类调用）。
- **为什么这样设计**：wakelock 超时与「启动慢」解耦——wakelock 只为防止「等 pause 回执期间」息屏，10s 后无论成败都必须释放，否则就是电量事故；真正对用户可见的「启动超时」是 idle 超时后的 `WaitResult.timeout` 与 ANR 的 bindApplication 硬超时。注意本树 `logAppTooSlow` 被短路（见 open_questions），所以「launch tick 打 app_slow trace」这条经典排查路径在本版本**不成立**。

### 3.15 attachApplication 之后如何补发挂起的 launch（必答问题 9）

- **做什么**：新进程 `ActivityThread.main`（[`frameworks/base/core/java/android/app/ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543)）→ `attach(false, startSeq)`（`:8267`）→ `mgr.attachApplication(mAppThread, startSeq)`（`:8280`）。AMS `attachApplication`（`:4875`）→ `attachApplicationLocked`（`:4560`）：按 pid 查 `mPidsSelfLocked`，uid/startSeq 不匹配则回退 `mProcessList.mPendingStarts.get(startSeq)`（`:4597-4607`）；`linkToDeath` 注册死亡通知；`preBindApplication` 通知 metrics；`thread.bindApplication(...)`（`:4785`/`:4802`）把 `ApplicationInfo`/providers/配置下发；`makeActive(thread, ...)`（`:4834`）此时 `wpc.hasThread()` 才为真；`setPendingFinishAttach(true)`（`:4837`）。客户端 `handleBindApplication`（[`frameworks/base/core/java/android/app/ActivityThread.java:7089`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L7089)）执行完 `Application.onCreate`/provider 安装后回调 `mgr.finishAttachApplication(mStartSeq)`（`:7437`）；AMS `finishAttachApplicationInner`（`:4888`）调 `mAtmInternal.attachApplication(app.getWindowProcessController())`（`:4931`）→ ATMS `:6652` → `RootWindowContainer.attachApplication`（`:1854`）→ `AttachApplicationHelper.process`（`:3771`）。
- **「补发」的本质**：**没有显式的挂起队列**。`AttachApplicationHelper` 遍历所有 display/root task 的**全部** `ActivityRecord`，用 `test()`（`:3799-3803`）过滤：`!r.finishing && r.showToCurrentUser() && r.visibleIgnoringKeyguard && r.app == null && mApp.mUid == r.info.applicationInfo.uid && mApp.mName.equals(r.processName)`，命中就 `realStartActivityLocked(r, mApp, mTop == r && canBeResumed) `（`:3807`）——即「谁在等这个进程，就地把它的 launch 事务再发一次」。若一个都没启动（`!mHasActivityStarted`）则 `ensureActivitiesVisible()`（`:3780`）兜底，让可见性计算重新驱动 `startSpecificActivity`。
- **为什么这样设计**：ActivityRecord 在 `startActivityInner` 时就已经插入 Task（`Task.startActivityLocked`），所以「挂起状态」天然保存在窗口层级里，不需要额外队列，也就不存在「队列与层级不一致」的双写 bug。代价是每次 attach 都要全量扫描，靠 `visibleIgnoringKeyguard` 等条件把开销摊薄；`startSeq` 严格匹配（`:4897-4917` 不匹配就 `Slog.wtf` + kill）则是为了防止旧进程的迟到 attach 把新进程的 Activity 抢走。

## 4. 关键数据结构 / 线程模型

### 4.1 数据结构

| 结构 | 位置 | 要点 |
| --- | --- | --- |
| `ActivityStarter.Request` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:376`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L376) | 一次启动的全部入参 + `logMessage`；`resolveActivity`（`:532`）在其中做惰性解析 |
| `ActivityRecord` | `frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java` | 服务端 Activity 实体；`State` 枚举在 `:605`（INITIALIZING/RESUMED/PAUSING/PAUSED/STOPPING/STOPPED/DESTROYING/DESTROYED/FINISHING），`setState` 在 `:5929` |
| `Task` / `TaskFragment` | `frameworks/base/services/core/java/com/android/server/wm/Task.java` / `frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java` | Task 管层级与 task 级 resume（`resumeTopActivityUncheckedLocked:5103`）；TaskFragment 管实际 pause/resume 决策（`:1295`/`:1729`） |
| `WindowProcessController` | `frameworks/base/services/core/java/com/android/server/wm/WindowProcessController.java` | WM 侧的进程句柄；`hasThread()` 是冷热分叉的判据（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1079`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1079)） |
| `ProcessRecord` | `frameworks/base/services/core/java/com/android/server/am/ProcessRecord.java` | AMS 侧进程记录；`startSeq`/`pendingStart`/`pendingFinishAttach` 用于 attach 配对 |
| `ClientTransaction` | [`frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java:49`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java#L49) | `mTransactionItems`（新）+ `mActivityCallbacks`/`mLifecycleStateRequest`（兼容旧路径，`:91-103` 双写） |
| `ActivityLifecycleItem` | [`frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java:46-53`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java#L46-L53) | 状态常量 `PRE_ON_CREATE=0 … ON_RESTART=7`，`getLifecyclePath` 依赖其单调序 |
| `TransitionInfo` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:281`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L281) | 冷/温/热分类与各阶段耗时（`mBindApplicationDelayMs`/`mWindowsDrawnDelayMs` 等） |

### 4.2 线程模型

- **system_server 侧**：`ActivityStarter.execute` 全程持 `mService.mGlobalLock`（`:730` 起），ATMS/AMS/WMS 共享同一把锁（`WindowManagerGlobalLock`）。`startProcessAsync`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5148`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L5148)）刻意用 `mH.sendMessage` 把 AMS 调用甩到 `android.ui` 线程之外，避免「持 WM 锁 → 拿 AMS 锁」的死锁。
- **AMS 侧**：`ActivityManagerService.attachApplication`（`:4875`）`synchronized (this)`，随后 `attachApplicationLocked` 在 AMS 锁内 `bindApplication`。`ProcessList` 的 fork 请求有两种模式：`FLAG_PROCESS_START_ASYNC` 时投到 `mProcStartHandler`（`:2099-2104`），否则在调用线程同步等 zygote 返回 pid（`:2108-2113`）。
- **App 侧**：`ActivityThread` 单主线程（`Looper.prepareMainLooper` + `Looper.loop`，`:8565`/`:8592`）；`ClientTransaction` 由 `ApplicationThread.scheduleTransaction`（`:2076`）投递为 `EXECUTE_TRANSACTION` 消息（`:2593`），在 `mTransactionExecutor.execute` 中同步跑完整条生命周期。`ViewRootImpl` 的 traversal 走 `Choreographer.CALLBACK_TRAVERSAL`（[`frameworks/base/core/java/android/view/ViewRootImpl.java:2693`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2693)），在下一个 vsync 执行。
- **为什么这样设计**：生命周期回调必须在主线程串行，否则 `onCreate` 里 `startActivity` 会与正在执行的 `onResume` 交错；而 `relayout`/`draw` 必须与 vsync 对齐，所以拆成 Choreographer 回调。两段之间用 `PendingTransactionActions`（`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java` 的 `mPendingActions`）传递「待 restoreInstanceState / 待 onPostCreate」这类跨 Item 状态。

## 5. 排查手段

1. **先看 `Displayed` 一行**：`logcat -b events | grep wm_activity_launch_time` 或 `logcat -s ActivityTaskManager | grep Displayed`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:1203`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L1203)）。它包含 component、user、耗时，是判断「冷/温/热」与总耗时的第一手数据。
2. **确认冷热**：`logcat -b events | grep wm_create_activity`（`frameworks/base/services/core/java/com/android/server/wm/EventLogTags.logtags:17`）与 `wm_restart_activity`（`:19`）；若看到 `Process <name> restarted`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:983`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L983)）说明启动途中进程死过一次。
3. **确认是否卡在 pause**：搜 `Activity pause timeout for`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:1016`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L1016)）与 `wm_pause_activity`（`frameworks/base/services/core/java/com/android/server/wm/EventLogTags.logtags:29`）。旧 Activity 不回 `onPause` 会直接卡住新 Activity 的 launch（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:791`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L791)）。
4. **确认是否卡在进程启动**：搜 `Process <app> failed to attach`（`:4502`）、`Spurious process start timeout`（`:4555`）、`Extending process start timeout by`（`:5052`）。配合 `dumpsys activity processes | grep -A5 <pkg>` 看 `startSeq`/`pendingStart`。
5. **确认是否卡在 bindApplication**：`Slow operation: ... now at attachApplicationLocked: ...`（`:5086` 的 `checkTime`，阈值 50ms）会把 AMS 内部的慢点逐个打出来，这是定位「bind 里哪一步慢」最有效的手段。
6. **确认窗口是否 add 成功**：`dumpsys window windows | grep -E "Window #|mHasSurface|isReadyForDisplay"`；`addWindow` 失败会抛 `BadTokenException`/`WindowManager.BadTokenException`（[`frameworks/base/core/java/android/view/ViewRootImpl.java:1529-1536`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1529-L1536) 一带），日志含 `Unable to add window -- token ... is not valid; is your activity running?`。
7. **确认是否 relayout 过**：`dumpsys window` 里窗口有 frame 但 `mDrawState` 非 `HAS_DRAWN`，说明 `relayout` 成功而 `draw`/`finishDrawing` 没回来；可开 `adb shell setprop debug.viewrootimpl true` 看 traversal 日志。
8. **Perfetto 对齐**：抓 `wm`（`START u0 {...}`、`activityStart`、`Start proc:`、`bindApplication`、`clientTransactionExecuted`、`first_relayout`）这些 atrace/slog tag，能直接把 3.3→3.12 的各段耗时对上。
9. **看 WaitResult**：`startActivityAndWait` 场景（如 `am start -W`）返回的 `ThisTime`/`TotalTime`/`WaitTime` 来自 `WaitResult`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:636`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L636)），`timeout=true` 表示走的是 idle 超时路径而非真实绘制完成。
10. **注意本树的一个坑**：`logAppTooSlow`（[`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5597`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L5597)）在 `:5598` 被 `if (true || Build.IS_USER)` 短路，**不要**再去 `/data/anr/app_slow*` 找 launch tick 产物，那里不会有文件。

## 6. 与其他流程的衔接

### 6.1 上游 FLOW-02（`H-ZYGOTE-TO-APP`，direction: in）

FLOW-02 的出口是「zygote fork 完成、子进程经 `RuntimeInit` 进入 `ActivityThread.main`（[`frameworks/base/core/java/android/app/ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543)）、Binder 线程池就绪」。本流程从 `ActivityThread.attach`（`:8267`）里的 `mgr.attachApplication(mAppThread, startSeq)`（`:8280`）接住：这正是 FLOW-02 交付的「子进程已能发起 Binder 调用」的第一个动作。`startSeq` 由 FLOW-02 侧通过 `app_process` 的 `seq=N` 参数传入（`main` 里 `PROC_START_SEQ_IDENT` 解析，`:8567-8575`），AMS 在 `attachApplicationLocked`（`:4560`）用它做 `mPendingStarts` 配对——这条 seq 是本流程与 FLOW-02 唯一的强耦合字段。

### 6.2 上游 FLOW-04（`H-BINDER-USED-BY-ACTIVITY`，direction: in）

启动链路上的每一次跨进程都吃 FLOW-04 的能力：客户端 → 服务端的 `IActivityManager.startActivity`（[`frameworks/base/core/java/android/app/Instrumentation.java:2000`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L2000)）、服务端 → 客户端的 `IApplicationThread.scheduleTransaction`（[`frameworks/base/core/java/android/app/IApplicationThread.aidl:162`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/IApplicationThread.aidl#L162)，实现 [`frameworks/base/core/java/android/app/ActivityThread.java:2076`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L2076)，最终 `EXECUTE_TRANSACTION` 消息 `:2593`）、`IApplicationThread.bindApplication`（[`frameworks/base/core/java/android/app/IApplicationThread.aidl:82`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/IApplicationThread.aidl#L82)）。其中 `scheduleTransaction` 传的是 `ClientTransaction` 整个 Parcelable（`ClientTransaction.schedule()`，`:229`），一次事务携带多个 Item，等价于把「launch + resume」两次回调压成一次 Binder 往返——这是 `bundleClientTransactionFlag` 的性能意图。`linkToDeath`（[`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4643`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L4643)）则依赖 FLOW-04 的死亡通知机制，进程猝死时 AMS 能立刻 `handleAppDiedLocked` 并让 `startSpecificActivity` 走 `knownToBeDead` 分支。

### 6.3 下游 FLOW-05（`H-ACTIVITY-TO-RENDER`，direction: out）

本流程交付给 FLOW-05 的交接面是：`onResume` 已返回、`wm.addView` 已把 DecorView 挂到 `ViewRootImpl`（[`frameworks/base/core/java/android/app/ActivityThread.java:5330`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5330) → [`frameworks/base/core/java/android/view/WindowManagerGlobal.java:441`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/WindowManagerGlobal.java#L441) → `ViewRootImpl.setView:1362`），且 `addToDisplayAsUser`（`:1476`）已向 WMS 注册窗口、拿到 `InputChannel` 与 insets。此后 `scheduleTraversals`（`:2689`）触发的第一次 `performTraversals`（`:3159`）里的 `relayoutWindow`（`:3470`）以及 `draw`→`finishDrawing`（`:4855`）全部属于 FLOW-05 的 vsync/RenderThread/BufferQueue 范畴；本流程只保留两个回执点：`RELAYOUT_RES_FIRST_TIME`（`:4023`）与 `WindowState.performShowLocked`→`ActivityRecord.onFirstWindowDrawn`（`:6870`），后者是 FLOW-05「首帧已提交」回传给 FLOW-03 的唯一信号，`onWindowsDrawn`（`:6946`）据此停掉 launch tick 并产出 `Displayed` 日志。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `Activity.startActivity` | [`frameworks/base/core/java/android/app/Activity.java:6288`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L6288) | 客户端入口，补默认 options 后转 startActivityForResult |
| `Activity.startActivityForResult` | [`frameworks/base/core/java/android/app/Activity.java:6667`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L6667) | 取 referrer、transferSpringboardActivityOptions 后调 Instrumentation |
| `Instrumentation.execStartActivity` | [`frameworks/base/core/java/android/app/Instrumentation.java:1956`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L1956) | ActivityMonitor 拦截、prepareToLeaveProcess、发起 Binder |
| `ActivityTaskManager.getService().startActivity` | [`frameworks/base/core/java/android/app/Instrumentation.java:2000`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Instrumentation.java#L2000) | 真正跨进程调用点，随后 checkStartActivityResult 翻译错误码 |
| `ActivityTaskManagerService.startActivity` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1222`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1222) | 服务端入口，填 userId 后转 startActivityAsUser |
| `ActivityTaskManagerService.startActivityAsUser` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1247`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1247) | public 重载，补 validateIncomingUser=true |
| `ActivityTaskManagerService.startActivityAsUser` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:1263`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L1263) | private 重载：包名/隔离/sandbox/用户校验 + obtainStarter |
| `ActivityStartController.obtainStarter` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStartController.java:130`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStartController.java#L130) | 从对象池取 ActivityStarter 并灌 reason |
| `ActivityStarter.execute` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:715`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L715) | 一次启动的事务外壳：fd 检查、metrics、统一日志 |
| `ActivityStarter.executeRequest` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:933`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L933) | 权限/防火墙/BAL/拦截器全套检查所在 |
| `ActivityTaskSupervisor.checkStartAnyActivityPermission` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1111`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1111) | START_ANY_ACTIVITY 与 component/action 限制判定 |
| `IntentFirewall.checkStartActivity` | [`frameworks/base/services/core/java/com/android/server/firewall/IntentFirewall.java:144`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/firewall/IntentFirewall.java#L144) | Intent 防火墙否决点 |
| `ActivityStarter.startActivityUnchecked` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:1514`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L1514) | 建 Transition、deferWindowLayout，包 startActivityInner |
| `ActivityStarter.startActivityInner` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:1707`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L1707) | Task 匹配/复用/插入与触发 resume 的主逻辑 |
| `ActivityStarter.isAllowedToStart` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:2019`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L2019) | home display、BAL、LockTask、DWPC 的准入判定 |
| `ActivityStarter.getReusableTask` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:2730`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L2730) | 按 launchMode/NEW_TASK 找可复用 Task（task 匹配核心） |
| `ActivityStarter.deliverToCurrentTopIfNeeded` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java:2221`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L2221) | singleTop 命中则只发 onNewIntent，返回 START_DELIVERED_TO_TOP |
| `Task.startActivityLocked` | [`frameworks/base/services/core/java/com/android/server/wm/Task.java:5230`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Task.java#L5230) | 把 ActivityRecord 插到 task 顶部并处理 userLeaving |
| `RootWindowContainer.resumeFocusedTasksTopActivities` | [`frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java:2390`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java#L2390) | 跨 display/root task 驱动 resume |
| `Task.resumeTopActivityUncheckedLocked` | [`frameworks/base/services/core/java/com/android/server/wm/Task.java:5103`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Task.java#L5103) | 防递归的 resume 外壳（mInResumeTopActivity） |
| `TaskFragment.resumeTopActivity` | [`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1295`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1295) | pause 旧 Activity、决定是否 return true 延后 launch |
| `TaskFragment.startPausing` | [`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1729`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1729) | 置 PAUSING、pauseKeyDispatching、拿 launch wakelock |
| `TaskFragment.schedulePauseActivity` | [`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1874`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1874) | 下发 PauseActivityItem |
| `TaskFragment.completePause` | [`frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java:1895`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/TaskFragment.java#L1895) | pause 回执后的收尾并重新 resume |
| `ActivityRecord.schedulePauseTimeout` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:6556`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L6556) | 500ms pause 超时定时 |
| `ActivityTaskSupervisor.startSpecificActivity` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1073`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1073) | **冷/热唯一分叉点**：hasThread 决定直接 launch 或拉起进程 |
| `ActivityTaskSupervisor.realStartActivityLocked` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:788`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L788) | 组 LaunchActivityItem + 终态 Item 并下发 |
| `ActivityTaskSupervisor.acquireLaunchWakelock` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1394`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1394) | 注册 10s LAUNCH_TIMEOUT 定时 |
| `ActivityTaskSupervisor.activityIdleInternal` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:1422`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1422) | idle 回执入口，fromTimeout 时上报 WaitResult.timeout |
| `ActivityTaskSupervisor.reportActivityLaunched` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java:636`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L636) | 唤醒 mWaitingActivityLaunched（startActivityAndWait） |
| `ActivityTaskManagerService.startProcessAsync` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5148`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java#L5148) | 用 Handler 把 AMS.startProcess 异步化，避免锁序反转 |
| `ActivityManagerInternal.startProcess` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:18958`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L18958) | 构造 HostingRecord 后进 startProcessLocked |
| `ActivityManagerService.startProcessLocked` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:3021`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L3021) | AMS 侧转调 ProcessList |
| `ProcessList.startProcessLocked` | [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2570`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2570) | 复用/新建 ProcessRecord，boot 期挂起，触发 fork |
| `ProcessList.startProcessLocked` | [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2070`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2070) | 分配 startSeq、mPendingStarts 记账、异步或同步 fork |
| `ProcessList.startProcess` | [`frameworks/base/services/core/java/com/android/server/am/ProcessList.java:2355`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ProcessList.java#L2355) | 向 zygote 发请求（FLOW-02 边界） |
| `ActivityManagerService.attachApplication` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4875`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L4875) | 新进程 attach 的 Binder 入口 |
| `ActivityManagerService.attachApplicationLocked` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4560`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L4560) | startSeq 配对、linkToDeath、bindApplication、makeActive |
| `ActivityManagerService.finishAttachApplicationInner` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4888`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L4888) | bind 完成后回调 ATMS 补发 launch |
| `ActivityManagerService.handleProcessStartOrKillTimeoutLocked` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:4477`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L4477) | 10s 进程启动超时，killLocked("start timeout") |
| `ActivityManagerService.handleBindApplicationTimeoutHard` | [`frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java:5059`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java#L5059) | 15s bindApplication 硬超时转 ANR |
| `RootWindowContainer.attachApplication` | [`frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java:1854`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java#L1854) | 委托 AttachApplicationHelper 全量扫描 |
| `RootWindowContainer.AttachApplicationHelper.process` | [`frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java:3771`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/RootWindowContainer.java#L3771) | 遍历所有 ActivityRecord，补发匹配进程的 launch |
| `ActivityThread.main` | [`frameworks/base/core/java/android/app/ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543) | App 进程入口（FLOW-02 交付点） |
| `ActivityThread.attach` | [`frameworks/base/core/java/android/app/ActivityThread.java:8267`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8267) | 调 AMS.attachApplication，携带 startSeq |
| `ActivityThread.Executor.execute` | [`frameworks/base/core/java/android/app/ActivityThread.java:2593`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L2593) | EXECUTE_TRANSACTION 消息分发到 mTransactionExecutor |
| `ActivityThread.handleBindApplication` | [`frameworks/base/core/java/android/app/ActivityThread.java:7089`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L7089) | 建 Application、装 provider，末尾 finishAttachApplication |
| `ActivityThread.handleLaunchActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:4143`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L4143) | ON_CREATE 阶段入口，调 performLaunchActivity |
| `ActivityThread.performLaunchActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:3827`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L3827) | newActivity/attach/callActivityOnCreate |
| `ActivityThread.handleStartActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:4001`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L4001) | onStart + onRestoreInstanceState + onPostCreate |
| `ActivityThread.handleResumeActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:5268`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5268) | onResume 后 addView，挂 Idler |
| `ActivityThread.performResumeActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:5196`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5196) | 发 pendingIntents/pendingResults 后 performResume |
| `ActivityThread.handlePauseActivity` | [`frameworks/base/core/java/android/app/ActivityThread.java:5434`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L5434) | onUserLeaving + performPause |
| `Activity.performCreate` | [`frameworks/base/core/java/android/app/Activity.java:8937`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L8937) | 真正调 onCreate 并派发 pre/post 回调 |
| `Activity.performStart` | [`frameworks/base/core/java/android/app/Activity.java:8992`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L8992) | 调 callActivityOnStart |
| `Activity.performResume` | [`frameworks/base/core/java/android/app/Activity.java:9102`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/Activity.java#L9102) | 调 callActivityOnResume → onResume → onPostResume |
| `ClientTransaction.addTransactionItem` | [`frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java:91`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java#L91) | Item 入列，lifecycle 项同时写兼容字段 |
| `ClientTransaction.schedule` | [`frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java:229`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ClientTransaction.java#L229) | mClient.scheduleTransaction 的跨进程出口 |
| `TransactionExecutor.execute` | [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java:84`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java#L84) | 事务总入口，按 bundleClientTransactionFlag 选路径 |
| `TransactionExecutor.executeTransactionItems` | [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java:144`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java#L144) | 按 list 顺序逐 Item 执行（顺序性的唯一来源） |
| `TransactionExecutor.executeLifecycleItem` | [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java:259`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java#L259) | 先 cycleToPath(excludeLast) 再执行终态 Item |
| `TransactionExecutor.performLifecycleSequence` | [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java:311`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutor.java#L311) | 状态→handleXxx 的唯一映射表 |
| `LaunchActivityItem.execute` | [`frameworks/base/core/java/android/app/servertransaction/LaunchActivityItem.java:106`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/LaunchActivityItem.java#L106) | 构造 ActivityClientRecord 并调 handleLaunchActivity |
| `ActivityLifecycleItem.ON_CREATE` | [`frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java:47`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/ActivityLifecycleItem.java#L47) | 生命周期常量序，getLifecyclePath 依赖其单调性 |
| `ClientLifecycleManager.scheduleTransactionAndLifecycleItems` | [`frameworks/base/services/core/java/com/android/server/wm/ClientLifecycleManager.java:141`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ClientLifecycleManager.java#L141) | 把 launch+lifecycle 两个 Item 合成一次下发 |
| `WindowManagerGlobal.addView` | [`frameworks/base/core/java/android/view/WindowManagerGlobal.java:345`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/WindowManagerGlobal.java#L345) | 建 ViewRootImpl 并调 setView（onResume 内） |
| `ViewRootImpl.setView` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:1362`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L1362) | 窗口注册总入口，调 addToDisplayAsUser |
| `ViewRootImpl.scheduleTraversals` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:2689`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L2689) | 投 Choreographer CALLBACK_TRAVERSAL，排首帧 |
| `ViewRootImpl.performTraversals` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:3159`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L3159) | measure/layout/relayout/draw 总驱动 |
| `ViewRootImpl.relayoutWindow` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:8827`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L8827) | 计算帧并请求 WMS 分配/更新 SurfaceControl |
| `ViewRootImpl.reportDrawFinished` | [`frameworks/base/core/java/android/view/ViewRootImpl.java:4852`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L4852) | 绘制完成回执（finishDrawing）的客户端起点 |
| `WindowManagerService.addWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:1448`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L1448) | 窗口登记、InputChannel、权限检查 |
| `WindowManagerService.relayoutWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2188`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2188) | 布局与 Surface 分配，返回 RELAYOUT_RES_FIRST_TIME |
| `WindowManagerService.finishDrawingWindow` | [`frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java:2694`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowManagerService.java#L2694) | 绘制回执入口，触发 performShow |
| `Session.finishDrawing` | [`frameworks/base/services/core/java/com/android/server/wm/Session.java:328`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/Session.java#L328) | 客户端 IWindowSession 回执的 Binder 落点 |
| `WindowState.performShowLocked` | [`frameworks/base/services/core/java/com/android/server/wm/WindowState.java:4329`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowState.java#L4329) | HAS_DRAWN 推进并回调 onFirstWindowDrawn |
| `WindowState.finishDrawing` | [`frameworks/base/services/core/java/com/android/server/wm/WindowState.java:5725`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/WindowState.java#L5725) | 校验 draw 状态、提交 postDrawTransaction |
| `ActivityRecord.onFirstWindowDrawn` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:6870`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L6870) | 移除启动窗口、触发可见性重算 |
| `ActivityRecord.onWindowsDrawn` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:6946`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L6946) | 停 launch tick、上报 metrics、产出 Displayed |
| `ActivityRecord.updateReportedVisibilityLocked` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java:7044`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L7044) | 汇总 numInteresting/numDrawn 决定 nowDrawn |
| `ActivityMetricsLogger.TransitionInfo.create` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:335`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L335) | 冷/温/热三分类判定处 |
| `ActivityMetricsLogger.notifyActivityLaunched` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:666`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L666) | 计算 processRunning/processSwitch |
| `ActivityMetricsLogger.notifyWindowsDrawn` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:789`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L789) | 首帧时刻的 metrics 收口 |
| `ActivityMetricsLogger.logAppDisplayed` | [`frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java:1203`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityMetricsLogger.java#L1203) | "Displayed ..." 日志与 wm_activity_launch_time |
| `TransactionExecutorHelper.getLifecyclePath` | [`frameworks/base/core/java/android/app/servertransaction/TransactionExecutorHelper.java:67`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/servertransaction/TransactionExecutorHelper.java#L67) | 状态机路径计算（含 restart/relaunch 分支） |
