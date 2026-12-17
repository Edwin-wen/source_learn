---
doc_id: FLOW-02
title: 系统启动与 SA 加载（init → appspawn → samgr → safwk）
owner: flow-boot
status: done
confidence: high
source_root: /home/edwin/SourceCode/openharmony
source_rev: manifest f61cde98
scope_in:
  - "base/startup/init：main_early.c 的 main → SystemPrepare（init_firststage.c）→ 第二阶段 main.c/init.c → 服务配置解析（.cfg）→ ServiceStart/fork → RunChildProcessInternal → ServiceExec/InitServiceBySaspawn"
  - "base/startup/init：参数触发服务（ohos.ctl.start / ServiceControlWithExtra）与 samgr 的对接"
  - "base/startup/appspawn：appspawn_main.c 的 main、StartSpawnService、AppSpawnRun、子进程 fork/clone 与 exec 路径（点到为止）"
  - "foundation/systemabilitymgr/samgr：main → SystemAbilityManager::Init、BaseSystemAbilityManager::InitSaProfile、AddSystemAbility、LoadSystemAbility 按需加载与 StartDynamicSystemProcess"
  - "foundation/systemabilitymgr/safwk：sa_main 的 main → LocalAbilityManager::DoStartSAProcess/Run → OnStartAbility/StartAbility → SystemAbility::Start/Publish"
scope_out:
  - "内核引导（bootloader/内核初始化不在本树）"
  - "lite 版 init（base/startup/bootstrap_lite、services/init/lite）"
  - "各业务 SA 的内部业务逻辑（只到 OnStart 边界）"
  - "应用进程创建后 Ability 生命周期（由 FLOW-05 展开）"
entry_anchor: "main @ base/startup/init/services/init/standard/main_early.c:18"
exit_anchor: "StartAbility @ foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp:551"
handoff:
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BOOT-TO-IPC"
    from: "SystemAbilityManager::Init @ foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp:138"
    to: "ProcessSkeleton::GetInstance @ foundation/communication/ipc/ipc/native/src/core/framework/source/process_skeleton.cpp:44"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BOOT-TO-BUNDLE"
    from: "BaseSystemAbilityManager::LoadSystemAbility @ foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp:1725"
    to: "OnStart @ foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp:92"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-BOOT-TO-ABILITY"
    from: "BaseSystemAbilityManager::LoadSystemAbility @ foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp:1725"
    to: "StartAbilityInner @ foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp:1552"
unverifiable:
  - "base/startup/appspawn/appspawn.rc 是否被标准系统 init 解析：全仓 init 代码只发现对 .cfg 的解析，未发现 .rc 解析器；appspawn/BUILD.gn 中名为 appspawn.rc 的预置目标实际 source 是 appspawn.cfg（安装到 init 目录）。productdefine/common 已 checkout（2026-12-18），其中未见 appspawn.rc 相关引用；但缺 out/ 镜像，仍无法确认最终产品镜像里是否包含该文件。"
  - "appspawn.rc / safwk 等 .rc 文件是否仅作历史兼容保留：productdefine/common 已 checkout 但其中无 .rc 引用，仍缺 out/ 镜像文件无法确认。"
  - "saspawn（INIT_FEATURE_SUPPORT_SASPAWN / safwk_feature_support_saspawn）在目标产品上是否开启：两个 GN 开关默认均为 false（begetd.gni:117、safwk/config.gni:17）；productdefine/common 已 checkout 但其中未检索到 saspawn 开关注释/覆盖，本机无 out/，无法确认实际取值。"
  - "samgr 的 sa_profile 合并产物（/system/profile/*.json）生成过程依赖 build/ohos/sa_profile 的构建脚本执行，本机无 out/ 无法实跑验证；仓库中的 foundation/bundlemanager/.../sa_profile/401.json 为源文件样例。"
  - "samgr 的 Init 时序与各 SA 的启动先后依赖运行时参数（如 bootevent.*），本机无法运行验证，只能按静态调用链说明。"
open_questions:
  - "init_early 与 init 两个二进制的镜像/rootfs 关系：查了 standard/BUILD.gn（init_early install_images=ramdisk，init=system），缺 out/ 与镜像无法确认 /bin/init 最终来源。"
  - "ondemand SA 的触发路径归属：init 侧 socket 触发与 samgr 参数触发并存，静态代码无法判定 BMS/AMS 等具体 SA 实际走哪条。"
  - "safwk 启动参数（saId#eventId#name#value）的拼装方：safwk 侧 ParseArgv 与 init 侧 '|' 拼接已查，但 samgr 传入的 extraArgv 真实格式依赖运行时 ServiceAction，未实跑。"
  - "appspawn 的 --process-name/--sandbox-switch 等参数解析与 msg 字段映射：未逐项追完，只写到 fork/clone+exec 主链。"
  - ".cfg 搜索目录的真实产品布局：默认层级来自 config_policy_utils.c 的 DEFAULT_LAYER；productdefine/common 已 checkout 但其中未见 .cfg 分层配置，实际层值依赖产品参数与 out/ 注入。"
  - ".rc 文件是否仍被某些产品使用：标准 init 只找到 .cfg 解析器，但 appspawn.rc 仍在仓库、appspawn.rc 的 GN 目标 source 又是 appspawn.cfg。"
  - "samgr Init 与 safwk 进程谁先就绪的运行时顺序：safwk CheckSystemAbilityManagerReady 会重试等 samgr，具体 boot 时序依赖 job 配置。"
  - "saspawn 开关的实际取值：INIT_FEATURE_SUPPORT_SASPAWN 与 safwk_feature_support_saspawn 默认 false，目标产品是否开启未查。"
  - "libsa_start 的 dlopen 路径与 seccomp 交互：库安装到 platformsdk，运行时搜索路径与 seccomp 是否放行 mmap/dlopen 未验证。"
---

# FLOW-02 系统启动与 SA 加载（init → appspawn → samgr → safwk）

## 1. 一句话总览

内核把 `/bin/init`（PID 1）拉起后，[main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) 的 `main` 做最小准备（内核日志、设备节点、必需分区挂载）并 `execv` 到第二阶段 init；第二阶段 [init.c:465](../../../openharmony/base/startup/init/services/init/standard/init.c#L465) 的 `SystemConfig` 解析 `.cfg` 并触发 job，把 `appspawn`、`samgr`、`sa_main`（foundation）等作为普通服务 fork/exec 起来；`samgr` 的 [system_ability_manager.cpp:138](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L138) `Init` 读 `sa_profile` 建登记表，SA 进程（`safwk` 的 `sa_main`）启动后通过 [local_ability_manager.cpp:551](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L551) `StartAbility`/`OnStartAbility` 运行 `SystemAbility`，并在 `OnStart` 中 `Publish` 回 samgr 登记；后续 `LoadSystemAbility` 经参数触发 init 拉起更多 SA 进程。整条链路跨 **C（init/appspawn）**、**C++（samgr/safwk/IPC）** 与 **JSON 配置**，跨 4 类进程（init、appspawn、samgr、SA 进程）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant K as 内核 (kernel)
    participant IE as init_early (c 进程)
    participant I as init (c 进程 PID 1)
    participant A as appspawn (c 进程)
    participant S as samgr (cpp 进程)
    participant M as sa_main/foundation (cpp 进程)
    participant SA as SystemAbility (cpp 对象)

    K->>IE: exec /bin/init (main_early.c main)
    IE->>IE: SystemPrepare → EarlyLogInit / MountRequiredPartitions
    IE->>I: StartSecondStageInit → execv("/bin/init", --second-stage)
    I->>I: SystemInit → SystemConfig → ReadConfig(解析 .cfg)
    I->>I: SystemRun → PostInitTriggers → TriggerServices
    I->>A: ServiceStart(fork) → RunChildProcessInternal → ServiceExec
    I->>S: ServiceStart(fork) → execv /system/bin/samgr
    I->>M: ServiceStart(fork) → execv /system/bin/sa_main /system/profile/foundation.json
    S->>S: main → SystemAbilityManager::Init → InitSaProfile(读 profile)
    M->>M: safwk main → DoStartSAProcess → AddLocalAbilityManager(注册进程)
    M->>M: FindAndStartPhaseTasks → OnStartAbility → SystemAbility::Start
    SA->>SA: OnStart()
    SA->>S: SystemAbility::Publish → AddSystemAbility(登记 abilityMap)
    Note over S: 后续按需加载
    S->>S: LoadSystemAbility → HandleLoadAbilityEvent → DoLoadSystemAbility
    S->>I: StartDynamicSystemProcess → ServiceControlWithExtra(ohos.ctl.start)
    I->>M: fork/exec 新 sa_main 进程 → safwk StartAbility → OnStartAbility
    Note over S,M: safwk 进程向 samgr 注册 ILocalAbilityManager (AddSystemProcess)
    S->>M: StartOnDemandAbilityInner → ILocalAbilityManager::StartAbility
```

## 3. 分阶段正文

### 3.1 第一阶段：init_early 的最小引导

**做什么**：[main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) 的 `main` 取 uptime 后调用 [init_firststage.c:243](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L243) 的 `SystemPrepare`（入参为 uptime 微秒）。`SystemPrepare` 依次：忽略 `SIGPIPE`、`EnableInitLog(INIT_INFO)`、[init_firststage.c:234](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L234) 的 `EarlyLogInit`（`mknod /dev/kmsg` 并打开日志设备）、`CreateFsAndDeviceNode`、执行 `INIT_FIRST_STAGE` hook、在非 updater 模式下执行 [init_firststage.c:148](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L148) 的 `MountRequiredPartitions`（读 fstab → ueventd 重触发 → 挂载必需分区），最后 [init_firststage.c:206](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L206) 的 `StartSecondStageInit` 关闭 stdio 并 `execv("/bin/init", {"--second-stage", uptime})`。

**关键锚点**：

- [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) — 声明为 `main`，但构建产物是独立可执行 `init_early`（[standard/BUILD.gn:41](../../../openharmony/base/startup/init/services/init/standard/BUILD.gn#L41)，`install_images = [ "ramdisk" ]`）。
- [init_firststage.c:243](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L243) `SystemPrepare`、[init_firststage.c:206](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L206) `StartSecondStageInit`。

**为什么这么设计**：第一阶段只依赖最小镜像（ramdisk）上的代码，把「挂 `/system` 等必需分区」和「设置节点/日志」放到能运行起来之前，避免第二阶段代码尚未可见就执行复杂逻辑；用 `execv("/bin/init")` 而不是 fork 新进程，让 PID 1 始终由同一进程镜像接力，省去父子协议。打印日志在挂载前就启动，是为了让早期失败可被 `/dev/kmsg` 记录。

**常见误解**：以为 [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) 的 `main` 就是最终的 PID 1 主循环。实际上它只做第一阶段，随后 `execv` 到 [main.c:30](../../../openharmony/base/startup/init/services/init/main.c#L30) 的 `main`（第二阶段），后者才有 `SystemConfig`/服务管理主逻辑。

### 3.2 第二阶段：解析配置与触发 job

**做什么**：[main.c:30](../../../openharmony/base/startup/init/services/init/main.c#L30) 的 `main` 识别 `--second-stage` 参数（不传时直接调 `SystemPrepare`，兼容直接运行场景），并在 PID 校验后依次执行：[init.c:240](../../../openharmony/base/startup/init/services/init/standard/init.c#L240) `SystemInit`（`FdHolderSockInit`、`InitControlFd`、`StartPrelinker` 等）、`SystemExecuteRcs`（其实现受 `NEED_EXEC_RCS_LINUX` 保护，该宏只在 lite 的 BUILD.gn 定义，standard 下为空操作，见 [init_adapter.c:95](../../../openharmony/base/startup/init/services/init/adapter/init_adapter.c#L95)）、[init.c:465](../../../openharmony/base/startup/init/services/init/standard/init.c#L465) `SystemConfig`、[init.c:538](../../../openharmony/base/startup/init/services/init/standard/init.c#L538) `SystemRun`（启动参数服务）。`SystemConfig` 里先 `InitParamService`，再 `InitParseGroupCfg`，然后 `PluginExecCmdByName("loadSelinuxPolicy")`、`InitLoadParamFiles`，接着 [init_config.c:291](../../../openharmony/base/startup/init/services/init/init_config.c#L291) 的 `ReadConfig` 解析配置，最后由 [init.c:456](../../../openharmony/base/startup/init/services/init/standard/init.c#L456) 的 `PostInitTriggers` 触发 `pre-init`/`init`/`post-init` 等 job 并调用 [init.c:382](../../../openharmony/base/startup/init/services/init/standard/init.c#L382) 的 `TriggerServices` 按 `start-mode` 拉起服务。

`ReadConfig` 读取 `ohos.boot.mode` 并加载 `/etc/bootmode.cfg`，按 condition 匹配一条 boot_mode 执行 actions（[bootmode.cfg:159](../../../openharmony/base/startup/init/services/etc/bootmode.cfg#L159) 的 `default` 就包含 `parse_default_cfg /etc/init.cfg` 和 `parse_priority etc/init`）；底层由 [init_config.c:54](../../../openharmony/base/startup/init/services/init/init_config.c#L54) 的 `ParseInitCfg` 读 JSON 并分派到 `ParseAllServices`/`ParseAllJobs`。

**关键锚点**：

- [init_config.c:54](../../../openharmony/base/startup/init/services/init/init_config.c#L54) `ParseInitCfg`（服务与 job 的唯一入口解析器）。
- [init.c:465](../../../openharmony/base/startup/init/services/init/standard/init.c#L465) `SystemConfig`、[init.c:240](../../../openharmony/base/startup/init/services/init/standard/init.c#L240) `SystemInit`、[init.c:538](../../../openharmony/base/startup/init/services/init/standard/init.c#L538) `SystemRun`。
- [init.c:382](../../../openharmony/base/startup/init/services/init/standard/init.c#L382) `TriggerServices` — 按 `startMode` 把服务名拼成 `start <name>` 加入 job 并 `PostTrigger`。

**为什么这么设计**：用「配置解析 → job → trigger」而不是在代码中硬编启动顺序，是为了让产品可只靠 `etc/init/*.cfg` 与 boot_mode 切换启动行为；`start-mode`（`condition`/`boot`/`normal`）让优先级不同的服务在 job 的不同阶段启动。配置放在多级目录（[config_policy_utils.c 的 DEFAULT_LAYER 约定](../../../openharmony/base/customization/config_policy/frameworks/config_policy/src/config_policy_utils.c#L625) 覆盖 `/system:/chipset:/sys_prod:/chip_prod`），让系统/芯片/产品分层覆盖。

**常见误解**：把 `.rc` 当成标准系统 init 的配置格式。标准系统 init 的解析入口是 `ParseInitCfg`（解析 `.cfg` 的 JSON 结构，jobs/services/import）；仓库里保留了 `*.rc`（如 [appspawn.rc:17](../../../openharmony/base/startup/appspawn/appspawn.rc#L17)），但 `appspawn/BUILD.gn` 中名为 `appspawn.rc` 的预置目标 source 实际是 `appspawn.cfg`（[appspawn/BUILD.gn:49](../../../openharmony/base/startup/appspawn/BUILD.gn#L49)、[appspawn/BUILD.gn:50](../../../openharmony/base/startup/appspawn/BUILD.gn#L50)）。是否仍有产品解析 `.rc` 已列入 unverifiable。

### 3.3 服务拉起：从 TriggerServices 到 ServiceExec

**做什么**：`TriggerServices` 把 `start <服务名>` 变成 job 命令，命令表把 `start` 映射到 `DoStart`（[init_common_cmds.c:224](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L224)），后者调用 [init_service_manager.c:1334](../../../openharmony/base/startup/init/services/init/init_service_manager.c#L1334) 的 `StartServiceByName`。`StartServiceByName` 找到 `Service` 后调用 [init_common_service.c:896](../../../openharmony/base/startup/init/services/init/init_common_service.c#L896) 的 `ServiceStart`；`ServiceStart` 做参数校验、pre-start job 后 `fork()`：**子进程**进入 [init_common_service.c:770](../../../openharmony/base/startup/init/services/init/init_common_service.c#L770) 的 `RunChildProcessInternal`，父进程只做 `HandleServicePostFork` 并返回（不等待 exec 完成）。

`RunChildProcessInternal` 是关键的子进程准备函数：设置 SELinux 上下文（非 `INIT_CONTEXT_MAIN` 时 `SetSubInitContext`）、关闭其他服务的 ondemand socket、在 `IS_DEBUG_VERSION` 下可选等待调试器、在 saspawn 编译宏下 `ResetSignalResource`/`CloseFileResource`、调用 [init_common_service.c:602](../../../openharmony/base/startup/init/services/init/init_common_service.c#L602) 的 `InitServiceProperties`（进入沙箱 `SetServiceEnterSandbox`、`SetAccessToken`、设置资源），最后 `ServiceExec`。

[init_service.c:248](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L248) 的 `ServiceExec` 有两条分支：

1. **普通服务**：`setpriority` 后 `execv(pathArgs->argv[0], pathArgs->argv)`，失败返回错误并在子进程 `_exit`。
2. **saspawn 服务**：若 `service->attribute & SERVICE_ATTR_SASPAWN`（[init_service.c:263](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L263) 判定），调用 [init_service.c:147](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L147) 的 `InitServiceBySaspawn`：`dlopen("libsa_start.z.so")`、`dlsym("StartSA")`、`UnmapResource()` 后直接调用 `StartSA(argvValue, pathArgs->argv)`，不 `execv`。

`SERVICE_ATTR_SASPAWN` 由配置解析时 [init_service_manager.c:803](../../../openharmony/base/startup/init/services/init/init_service_manager.c#L803) 的 `GetServiceSaspawn` 设置：仅当构建宏 `INIT_FEATURE_SUPPORT_SASPAWN`、参数 `const.startup.saspawn_enable` 为 true、且 `argv[0] == "/system/bin/sa_main"` 时，才看 cfg 的 `saspawn` 字段（缺省为支持）。

**关键锚点**：

- [init_service_manager.c:803](../../../openharmony/base/startup/init/services/init/init_service_manager.c#L803) `GetServiceSaspawn`。
- [init_common_service.c:896](../../../openharmony/base/startup/init/services/init/init_common_service.c#L896) `ServiceStart`（`fork()` 在 927 行附近）、[init_common_service.c:770](../../../openharmony/base/startup/init/services/init/init_common_service.c#L770) `RunChildProcessInternal`。
- [init_common_service.c:602](../../../openharmony/base/startup/init/services/init/init_common_service.c#L602) `InitServiceProperties`。
- [init_service.c:147](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L147) `InitServiceBySaspawn`、[init_service.c:248](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L248) `ServiceExec`。
- [init_service.c:98](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L98) `NotifyServiceChange` — 把服务状态与 pid 写成参数 `startup.service.ctl.<name>` / `.pid`，供 samgr、begetctl 感知。

**为什么这么设计**：`ServiceStart` 只 `fork` 不 `wait`，是因为服务进程要长期运行、父进程（init）必须继续处理信号与 job；exec 前的所有权限/沙箱配置都在子进程做，避免污染 PID 1。saspawn 通过 `dlopen` 而不是 `execv` 复用已经在内存里的安全上下文与已映射的 libc，省去进程启动开销，但仅在编译期与参数同时开启时启用（两个 GN 开关默认 false，见 [begetd.gni:117](../../../openharmony/base/startup/init/begetd.gni#L117)、[safwk/config.gni:17](../../../openharmony/foundation/systemabilitymgr/safwk/config.gni#L17)）。

**常见误解**：以为 init 会等每个服务 exec 成功才继续。实际上 fork 后 init 立刻记下 pid 并触发 `INIT_SERVICE_FORK_AFTER` hook，执行结果由子进程自己上报或后续状态参数反映；服务的「已启动」不等于「已 ready」。

### 3.4 参数触发的服务启动（samgr → init）

**做什么**：samgr 需要拉起一个进程时，不直接 fork，而是写系统参数。`BaseSystemAbilityManager::StartDynamicSystemProcess`（[base_system_ability_manager.cpp:1455](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1455)）调用 [service_control.c:316](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L316) 的 `ServiceControlWithExtra`；其内部按 action 选择 `ohos.ctl.start` / `ohos.ctl.start_ondemand` / `ohos.ctl.start_priority` 等参数名（[service_control.c:119](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L119) `StartProcessByParameter` 把服务名与 extArgv 用 `|` 拼成参数值）。参数写入触发 init 的参数钩子：[param_manager.c:351](../../../openharmony/base/startup/init/services/param/manager/param_manager.c#L351) `GetServiceCtrlInfo` 用 [param_hook.c:51](../../../openharmony/base/startup/init/services/modules/init_hook/param_hook.c#L51) `GetServiceStartCtrl` 的表把 `ohos.ctl.start` 映射为命令 `start`；`CheckParameterSet` 随后 `GetMatchCmd`/`DoCmdByIndex` 执行，命令表里的 `"start "` 项（[init_common_cmds.c:847](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L847)）落到 `DoStart`，再回到 `ServiceStart`。

**关键锚点**：

- [service_control.c:316](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L316) `ServiceControlWithExtra`、[service_control.c:119](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L119) `StartProcessByParameter`。
- [param_manager.c:351](../../../openharmony/base/startup/init/services/param/manager/param_manager.c#L351) `GetServiceCtrlInfo`、[param_hook.c:51](../../../openharmony/base/startup/init/services/modules/init_hook/param_hook.c#L51) `GetServiceStartCtrl`。
- [init_common_cmds.c:224](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L224) `DoStart`、[init_common_cmds.c:847](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L847) 的 `"start "` 命令表项。

**为什么这么设计**：用一个统一的参数接口把「谁需要拉起服务」和「服务怎么被创建」解耦：samgr/safwk 只需要 `libbegetutil` 里的 `ServiceControl*`，不必链接 init 的内部实现；权限校验通过参数 DAC/MAC 规则统一处理。代价是启动是异步的，调用方要靠 `startup.service.ctl.<name>` 状态参数与 `ServiceWaitForStatus` 等参数来等待。

**常见误解**：以为 samgr 内部直接 `fork/exec` 服务进程。samgr 只是写参数并等状态；真正 `fork` 的是 init 进程（`ServiceStart`）。同理，safwk 进程对 on-demand SA 的「启动」也是经 samgr 或参数，而不是自己 `fork` 新进程（同一进程内 SA 则是 `LoadSaLib` 后直接启动）。

### 3.5 appspawn：应用进程孵化器

**做什么**：[appspawn_main.c:104](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L104) 的 `main` 是 `appspawn` 服务本体（不是 init 的一部分），由 init 按 [appspawn.cfg:31](../../../openharmony/base/startup/appspawn/appspawn.cfg#L31) 的服务声明 fork/exec 拉起（`start-mode: boot`，见 [appspawn.cfg:56](../../../openharmony/base/startup/appspawn/appspawn.cfg#L56)）。`main` 做 `InitCommonEnv`、`CheckPreload`，根据 argv 的 `-mode` 选 `AppSpawnStartArgTemplate`（appspawn/nwebspawn/nativespawn/hybridspawn 等复用同一二进制），随后 [appspawn_main.c:170](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L170) 调 `StartSpawnService`，并在 [appspawn_main.c:182](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L182) 进入 `content->runAppSpawn`。

[appspawn_service.c:2326](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2326) 的 `StartSpawnService` 加载 `MODULE_COMMON` 与对应模式模块、创建 socket/内容、执行 `STAGE_SERVER_PRELOAD` 并设 `bootevent.appspawn.started`；之后 [appspawn_service.c:2154](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2154) 的 `AppSpawnRun` 注册信号并 `LE_RunLoop` 进入消息循环。收到客户端的 `spawn` 请求后走 `RunAppSpawnProcessMsg`：未满足 prefork 条件时 `NormalSpawnChild`（[appspawn_service.c:1341](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L1341)）→ [appspawn_server.c:221](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L221) `AppSpawnProcessMsg` → [appspawn_server.c:196](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L196) `AppSpawnForkChildProcess` 里 `fork()`；子进程跑 [appspawn_server.c:119](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L119) `AppSpawnChild`，依次过 `STAGE_CHILD_EXECUTE` 等 hook 后调用 `runChildProcessor`。应用分支由 ace_adapter 的 [ace_adapter.cpp:426](../../../openharmony/base/startup/appspawn/modules/ace_adapter/ace_adapter.cpp#L426) `RunChildProcessor` 处理（native 进程走 `execvp`，服务二进制走 `execv`，App 走 `MainThread::Start`）。冷启动路径是 [appspawn_service.c:2027](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2027) `AppSpawnColdStartApp` 再次 `execv` 自身/对应 spawn 二进制；prefork 路径是 [appspawn_service.c:1493](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L1493) `AppSpawnProcessMsgForPrefork`，由常驻 prefork 子进程接收管道消息后再完成子进程创建。

**关键锚点**：

- [appspawn_main.c:104](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L104) `main`、[appspawn_main.c:170](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L170) `StartSpawnService` 调用。
- [appspawn_service.c:2326](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2326) `StartSpawnService` 定义、[appspawn_service.c:2154](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2154) `AppSpawnRun`。
- [appspawn_server.c:221](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L221) `AppSpawnProcessMsg`、[appspawn_server.c:196](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L196) `AppSpawnForkChildProcess`、[appspawn_server.c:119](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L119) `AppSpawnChild`。
- [ace_adapter.cpp:426](../../../openharmony/base/startup/appspawn/modules/ace_adapter/ace_adapter.cpp#L426) `RunChildProcessor`。
- 沙箱与权限：`STAGE_CHILD_EXECUTE` hook 里注册的 [appspawn_sandbox_manager.cpp:128](../../../openharmony/base/startup/appspawn/modules/sandbox/normal/appspawn_sandbox_manager.cpp#L128) `SetAppSandboxProperty` 会在子进程 `exec` 前设置沙箱；本流程只点到为止。

**为什么这么设计**：应用进程创建频率高、且需要按包名/组件设置不同的沙箱、token、cgroup，把「服务级权限（init 的 uid/gid/caps/secon）」与「应用级沙箱（appspawn 的 namespace + bundle 权限）」拆开：init 只负责把 appspawn 这个服务进程拉起来，appspawn 作为常驻低权限服务再孵化海量应用。prefork 与冷启动路径都围绕「缩短 fork/exec 到首帧的时间」设计。

**常见误解**：以为 appspawn 由 init 每次启动应用时 `fork`。appspawn 只在开机时启动一次（`start-mode: boot`），之后通过本地 socket 接收请求并长期运行；应用进程是 appspawn 的子进程，与 init 无关（仅 pid 1 是 init 的服务管理对象）。

### 3.6 samgr：SA 登记表与按需加载调度

**做什么**：[main.cpp:26](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/main.cpp#L26) 的 `main` 取 `SystemAbilityManager::GetInstance()` 并调用 [system_ability_manager.cpp:138](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L138) 的 `Init`；随后 `IPCSkeleton::SetContextObject(serv)`（上下文对象）、`AddSamgrToAbilityMap`、写 `bootevent.samgr.ready`，最后 `JoinWorkThread()` 进入 IPC 线程。`Init` 先调 [base_system_ability_manager.cpp:246](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L246) `BaseSystemAbilityManager::Init`（创建 `workHandler_`、注册 death recipient、`collectManager_`、`abilityStateScheduler_`），再 [base_system_ability_manager.cpp:267](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L267) `InitSaProfile`：通过 `SamgrUtil::GetFilesByPriority("profile", ...)` 枚举 `/system/profile` 等目录的 json，用 [parse_util.cpp:268](../../../openharmony/foundation/systemabilitymgr/samgr/services/common/src/parse_util.cpp#L268) 的 `ParseUtil::ParseSaProfiles` 解析出 `SaProfile` 填入 `saProfileMap_`，并把 `!runOnCreate` 的 SA 放进 `onDemandSaIdsSet_`。

**SA 注册**：[system_ability_manager.cpp:413](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L413) 的 `AddSystemAbility` 在多实例场景路由到 `MultiSystemAbilityManager`，否则调 [base_system_ability_manager.cpp:955](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L955) `BaseSystemAbilityManager::AddSystemAbility`：把 `{remoteObj, isDistributed}` 写入 `abilityMap_`，挂 death recipient，通知 `abilityStateScheduler_` 的 `ABILITY_LOAD_SUCCESS_EVENT`，并异步通知订阅者（`SendSystemAbilityAddedMsg`）。

**按需加载**：[system_ability_manager.cpp:691](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L691) 的 `LoadSystemAbility` 路由后调 [base_system_ability_manager.cpp:1725](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1725) `BaseSystemAbilityManager::LoadSystemAbility`：先查 `GetSaProfile`（未登记 profile 返回 `PROFILE_NOT_EXIST`），再包成 `LoadRequestInfo` 交给 [system_ability_state_scheduler.cpp:326](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/schedule/system_ability_state_scheduler.cpp#L326) 的 `HandleLoadAbilityEvent`，由状态机落到 [system_ability_state_scheduler.cpp:696](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/schedule/system_ability_state_scheduler.cpp#L696) `DoLoadSystemAbilityLocked` → [base_system_ability_manager.cpp:1678](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1678) `DoLoadSystemAbility`：如果 `CheckSystemAbility` 已有对象直接回调，否则登记 callback 到 `startingAbilityMap_`，调用 `StartingSystemProcess` → [base_system_ability_manager.cpp:1455](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1455) `StartDynamicSystemProcess`（经参数 `ohos.ctl.start` 让 init 拉起进程），并 `SendCheckLoadedMsg` 定时检查加载结果。

**进程内已有进程对象时的快速路径**：若目标进程已注册（`systemProcessMap_` 里有它），`StartingSystemProcess` 不拉起 init，而是 [base_system_ability_manager.cpp:523](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L523) `StartOnDemandAbilityInner` 里 `iface_cast<ILocalAbilityManager>(GetSystemProcess(procName))` 并调用 `StartAbility(systemAbilityId, eventStr)`（接口在 [if_local_ability_manager.h:70](../../../openharmony/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include/if_local_ability_manager.h#L70)）。on-demand 映射由 safwk 在启动时通过 [base_system_ability_manager.cpp:559](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L559) `AddOnDemandSystemAbilityInfo` 登记（见 3.7）。

**关键锚点**：

- [main.cpp:26](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/main.cpp#L26) `main`、[system_ability_manager.cpp:138](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L138) `Init`。
- [base_system_ability_manager.cpp:267](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L267) `InitSaProfile`、[parse_util.cpp:268](../../../openharmony/foundation/systemabilitymgr/samgr/services/common/src/parse_util.cpp#L268) `ParseSaProfiles`（`sa_profile` 的读取者）。
- [system_ability_manager.cpp:413](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L413) / [base_system_ability_manager.cpp:955](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L955) `AddSystemAbility`。
- [system_ability_manager.cpp:691](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L691) / [base_system_ability_manager.cpp:1725](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1725) `LoadSystemAbility`。
- [base_system_ability_manager.cpp:1455](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1455) `StartDynamicSystemProcess`、[base_system_ability_manager.cpp:523](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L523) `StartOnDemandAbilityInner`。

**为什么这么设计**：samgr 只保存「id → 远程对象 / 进程名 / profile」的登记表并做状态机调度，不承载 SA 代码，也不直接创建进程（进程创建统一走 init 的服务管理），这样 SA 崩溃/重启、多实例、按需拉起都能在 samgr 侧集中处理。`sa_profile` 是 SA 的元数据（进程名、libpath、runOnCreate、depend），samgr 与 safwk 各自读同一份 profile（前者建调度表，后者加载 .so），避免两处分叉描述。

**常见误解**：以为 `AddSystemAbility` 会在 SA 代码启动前调用。顺序相反：SA 进程先启动、`SystemAbility::Start()` 里调用 `OnStart()`，再由 SA 自己 `Publish` 触发 `AddSystemAbility`；`LoadSystemAbility` 只是「确保 SA 可用」的调度入口，并不创建 SA 对像。

### 3.7 safwk：SA 进程内运行框架（sa_main）

**做什么**：[main.cpp:216](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp#L216) 的 `main` 是 `/system/bin/sa_main`（[safwk/BUILD.gn:30](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/BUILD.gn#L30)）的入口，由 init 按 `*.cfg` 里的 `path: ["/system/bin/sa_main", "/system/profile/xxx.json"]` 拉起（例如 [foundation.cfg:52](../../../openharmony/foundation/systemabilitymgr/safwk/etc/profile/foundation.cfg#L52) 的 `foundation` 服务；对比 [samgr_standard.cfg:10](../../../openharmony/foundation/systemabilitymgr/samgr/etc/samgr_standard.cfg#L10)，samgr 自己的 path 是 `/system/bin/samgr`，不经 sa_main）。`main` 校验 argc、解析 `-m` mallopt、若带 event 参数则 `ParseArgv` 取 `saId` 并 `SetStartReason`，然后调 main.cpp 内的静态 `DoStartSAProcess`（[main.cpp:145](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp#L145)）；saspawn 分支走 dlopen 时对应的导出入口是 [system_ability_start.cpp:145](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability_start.cpp#L145) 的 `StartSA`。

核心是 [local_ability_manager.cpp:116](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L116) 的 `DoStartSAProcess`：校验 profile 路径 → `InitSystemAbilityProfiles`（`ParseUtil::ParseSaProfiles` 解析 profile，得到 `procName_` 与全部 SA）→ 等 samgr 就绪（`CheckSystemAbilityManagerReady`）→ [local_ability_manager.cpp:864](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L864) 的 `Run`。`Run` 先 [local_ability_manager.cpp:885](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L885) `AddLocalAbilityManager`（`samgrProxy->AddSystemProcess(procName_, this)`，把 `ILocalAbilityManager` 注册进 samgr 的 `systemProcessMap_`），再 [local_ability_manager.cpp:753](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L753) `RegisterOnDemandSystemAbility`（对本进程内非 runOnCreate 或按需 SA 调 `AddOnDemandSystemAbilityInfo(saId, procName_)`），最后 `FindAndStartPhaseTasks`：按 bootPhase 分批 `OpenSo`、`InitializeSaProfilesInnerLocked` 并 `StartSystemAbilityTask`→`ability->Start()`（[system_ability.cpp:185](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L185)）。

`SystemAbility::Start()` 调 `OnStart()`；SA 在 `OnStart()` 里自行创建 IPC 对象并 `Publish`（[system_ability.cpp:78](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L78)），`Publish` 调 `samgrProxy->AddSystemAbility(saId_, publishObj_, saExtra)` 回到 3.6。SA 的注册入口是宏 `REGISTER_SYSTEM_ABILITY_BY_ID`（[system_ability.h:29](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/include/system_ability.h#L29)），它调用 [system_ability.cpp:60](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L60) `MakeAndRegisterAbility` 把 SA 对象加入 `LocalAbilityManager` 的 `localAbilityMap_`。

**按需启动的另一个入口**：samgr 调 `ILocalAbilityManager::StartAbility` 到达 [local_ability_manager.cpp:551](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L551) 的 `StartAbility`，它把 [local_ability_manager.cpp:515](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L515) `StartOndemandSystemAbility` 放到独立线程；该函数 `LoadSaLib(saId)` 后等待 SA 注册进 `localAbilityMap_`，再调 [local_ability_manager.cpp:460](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L460) `OnStartAbility` → `ability->Start()` → `OnStart()`。`StartAbility` 由 [local_ability_manager_stub.cpp:113](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager_stub.cpp#L113) `StartAbilityInner` 经 IPC 进入。

**关键锚点**：

- [main.cpp:216](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp#L216) `main`、[system_ability_start.cpp:145](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability_start.cpp#L145) `StartSA`。
- [local_ability_manager.cpp:116](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L116) `DoStartSAProcess`、[local_ability_manager.cpp:864](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L864) `Run`。
- [local_ability_manager.cpp:885](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L885) `AddLocalAbilityManager`、[local_ability_manager.cpp:753](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L753) `RegisterOnDemandSystemAbility`。
- [local_ability_manager.cpp:551](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L551) `StartAbility`、[local_ability_manager.cpp:460](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L460) `OnStartAbility`、[local_ability_manager_stub.cpp:113](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager_stub.cpp#L113) `StartAbilityInner`。
- [system_ability.cpp:60](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L60) `MakeAndRegisterAbility`、[system_ability.cpp:185](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L185) `Start`、[system_ability.cpp:78](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L78) `Publish`、[system_ability.h:29](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/include/system_ability.h#L29) `REGISTER_SYSTEM_ABILITY_BY_ID`。

**为什么这么设计**：一个 SA 进程（profile 的 `process` 字段）可承载多个 `SystemAbility`，因此需要 safwk 在进程内做「profile 解析 → 按 bootPhase 加载 .so → 实例化并 `Start` → 向 samgr 登记」的框架；SA 作者只需要继承 `SystemAbility`、用宏注册、在 `OnStart` 里 `Publish`。把 `ILocalAbilityManager` 注册给 samgr 是为了让 samgr 能对「已在运行的进程」直接下发 `StartAbility`，避免再走一次参数→init→fork 的慢路径。

**常见误解**：以为 `StartAbility` 会创建新进程。它只是让本进程内已加载的 SA 启动（`StartOndemandSystemAbility` 在线程里 `LoadSaLib` + `OnStartAbility`）；进程不存在时，由 samgr 的 `StartDynamicSystemProcess` 经 init 拉起新进程。

## 4. 锚点表

| # | 符号 | 位置 | 语言 | 说明 |
| --- | --- | --- | --- | --- |
| 1 | `main` | [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) | c | init_early（ramdisk）入口 |
| 2 | `SystemPrepare` | [init_firststage.c:243](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L243) | c | 第一阶段准备：日志/节点/挂载/跳第二阶段 |
| 3 | `EarlyLogInit` | [init_firststage.c:234](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L234) | c | /dev/kmsg 早期日志 |
| 4 | `MountRequiredPartitions` | [init_firststage.c:148](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L148) | c | 读 fstab 并挂载必需分区 |
| 5 | `StartSecondStageInit` | [init_firststage.c:206](../../../openharmony/base/startup/init/services/init/standard/init_firststage.c#L206) | c | execv /bin/init --second-stage |
| 6 | `main` | [main.c:30](../../../openharmony/base/startup/init/services/init/main.c#L30) | c | 第二阶段 init 入口 |
| 7 | `SystemInit` | [init.c:240](../../../openharmony/base/startup/init/services/init/standard/init.c#L240) | c | 第二阶段初始化（fd holder/prelinker） |
| 8 | `SystemConfig` | [init.c:465](../../../openharmony/base/startup/init/services/init/standard/init.c#L465) | c | 参数/配置/服务解析总装 |
| 9 | `PostInitTriggers` | [init.c:456](../../../openharmony/base/startup/init/services/init/standard/init.c#L456) | c | 触发 pre-init/init/post-init 等 job |
| 10 | `TriggerServices` | [init.c:382](../../../openharmony/base/startup/init/services/init/standard/init.c#L382) | c | 按 start-mode 组织 start job |
| 11 | `ReadConfig` | [init_config.c:291](../../../openharmony/base/startup/init/services/init/init_config.c#L291) | c | 按 boot_mode 选择 cfg 解析动作 |
| 12 | `ParseInitCfg` | [init_config.c:54](../../../openharmony/base/startup/init/services/init/init_config.c#L54) | c | 解析 .cfg JSON（services/jobs/import） |
| 13 | `StartServiceByName` | [init_service_manager.c:1334](../../../openharmony/base/startup/init/services/init/init_service_manager.c#L1334) | c | 按名字启动服务 |
| 14 | `GetServiceSaspawn` | [init_service_manager.c:803](../../../openharmony/base/startup/init/services/init/init_service_manager.c#L803) | c | 解析 cfg 的 saspawn 属性 |
| 15 | `ServiceStart` | [init_common_service.c:896](../../../openharmony/base/startup/init/services/init/init_common_service.c#L896) | c | fork 服务子进程 |
| 16 | `RunChildProcessInternal` | [init_common_service.c:770](../../../openharmony/base/startup/init/services/init/init_common_service.c#L770) | c | 子进程权限/沙箱/exec 准备 |
| 17 | `InitServiceProperties` | [init_common_service.c:602](../../../openharmony/base/startup/init/services/init/init_common_service.c#L602) | c | 进入沙箱并设置 access token |
| 18 | `ServiceExec` | [init_service.c:248](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L248) | c | execv 或 saspawn 二选一 |
| 19 | `InitServiceBySaspawn` | [init_service.c:147](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L147) | c | dlopen libsa_start 并调 StartSA |
| 20 | `NotifyServiceChange` | [init_service.c:98](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L98) | c | 写 startup.service.ctl 状态参数 |
| 21 | `GetServiceCtrlInfo` | [param_manager.c:351](../../../openharmony/base/startup/init/services/param/manager/param_manager.c#L351) | c | 把 ohos.ctl.* 参数映射为命令 |
| 22 | `GetServiceStartCtrl` | [param_hook.c:51](../../../openharmony/base/startup/init/services/modules/init_hook/param_hook.c#L51) | c | 服务控制参数与命令对照表 |
| 23 | `ServiceControlWithExtra` | [service_control.c:316](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L316) | c | samgr 侧写参数拉起服务 |
| 24 | `StartProcessByParameter` | [service_control.c:119](../../../openharmony/base/startup/init/interfaces/innerkits/service_control/service_control.c#L119) | c | 拼装参数值（服务名+扩展参数） |
| 25 | `DoStart` | [init_common_cmds.c:224](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L224) | c | start 命令执行体 |
| 26 | `main` | [appspawn_main.c:104](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L104) | c | appspawn 进程入口 |
| 27 | `StartSpawnService` | [appspawn_service.c:2326](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2326) | c | 创建 appspawn 服务内容与模块 |
| 28 | `AppSpawnRun` | [appspawn_service.c:2154](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2154) | c | appspawn 事件循环 |
| 29 | `AppSpawnProcessMsg` | [appspawn_server.c:221](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L221) | c | fork/clone 子进程 |
| 30 | `AppSpawnForkChildProcess` | [appspawn_server.c:196](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L196) | c | fork() 应用子进程 |
| 31 | `AppSpawnChild` | [appspawn_server.c:119](../../../openharmony/base/startup/appspawn/common/appspawn_server.c#L119) | c | 子进程执行 hook 与处理器 |
| 32 | `AppSpawnProcessMsgForPrefork` | [appspawn_service.c:1493](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L1493) | c | prefork 路径创建子进程 |
| 33 | `AppSpawnColdStartApp` | [appspawn_service.c:2027](../../../openharmony/base/startup/appspawn/standard/appspawn_service.c#L2027) | c | 冷启动 execv 路径 |
| 34 | `RunChildProcessor` | [ace_adapter.cpp:426](../../../openharmony/base/startup/appspawn/modules/ace_adapter/ace_adapter.cpp#L426) | cpp | 应用/native/服务二进制的实际启动分派 |
| 35 | `appspawn` | [appspawn.cfg:31](../../../openharmony/base/startup/appspawn/appspawn.cfg#L31) | json | init 解析的 appspawn 服务声明 |
| 36 | `main` | [main.cpp:26](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/main.cpp#L26) | cpp | samgr 进程入口 |
| 37 | `Init` | [system_ability_manager.cpp:138](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L138) | cpp | samgr 初始化，调 Base Init |
| 38 | `InitSaProfile` | [base_system_ability_manager.cpp:267](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L267) | cpp | 读 sa_profile 建 onDemand 集合 |
| 39 | `ParseSaProfiles` | [parse_util.cpp:268](../../../openharmony/foundation/systemabilitymgr/samgr/services/common/src/parse_util.cpp#L268) | cpp | sa_profile JSON 的解析器 |
| 40 | `AddSystemAbility` | [system_ability_manager.cpp:413](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L413) | cpp | samgr 侧 SA 注册路由入口 |
| 41 | `AddSystemAbility` | [base_system_ability_manager.cpp:955](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L955) | cpp | 写 abilityMap_ 并通知状态机/订阅者 |
| 42 | `LoadSystemAbility` | [system_ability_manager.cpp:691](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L691) | cpp | 按需加载 RPC 入口 |
| 43 | `LoadSystemAbility` | [base_system_ability_manager.cpp:1725](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1725) | cpp | 查 profile 并交给状态机 |
| 44 | `HandleLoadAbilityEvent` | [system_ability_state_scheduler.cpp:326](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/schedule/system_ability_state_scheduler.cpp#L326) | cpp | SA 状态机处理加载事件 |
| 45 | `DoLoadSystemAbilityLocked` | [system_ability_state_scheduler.cpp:696](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/schedule/system_ability_state_scheduler.cpp#L696) | cpp | 状态机转调 manager 的 DoLoad |
| 46 | `DoLoadSystemAbility` | [base_system_ability_manager.cpp:1678](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1678) | cpp | 登记 callback 并启动进程/请求拉起 |
| 47 | `StartDynamicSystemProcess` | [base_system_ability_manager.cpp:1455](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1455) | cpp | ServiceControlWithExtra 经 init 拉起进程 |
| 48 | `StartOnDemandAbilityInner` | [base_system_ability_manager.cpp:523](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L523) | cpp | 进程已在时经 ILocalAbilityManager::StartAbility |
| 49 | `AddOnDemandSystemAbilityInfo` | [base_system_ability_manager.cpp:559](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L559) | cpp | safwk 登记 on-demand SA 与进程名 |
| 50 | `main` | [main.cpp:216](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp#L216) | cpp | sa_main 进程入口 |
| 51 | `StartSA` | [system_ability_start.cpp:145](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability_start.cpp#L145) | cpp | saspawn 时被 dlopen 调用的 C 入口 |
| 52 | `DoStartSAProcess` | [local_ability_manager.cpp:116](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L116) | cpp | profile 解析、等 samgr、Run |
| 53 | `Run` | [local_ability_manager.cpp:864](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L864) | cpp | 注册进程、启动 runOnCreate SA |
| 54 | `AddLocalAbilityManager` | [local_ability_manager.cpp:885](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L885) | cpp | AddSystemProcess 注册 ILocalAbilityManager |
| 55 | `RegisterOnDemandSystemAbility` | [local_ability_manager.cpp:753](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L753) | cpp | 向 samgr 登记本进程 on-demand SA |
| 56 | `StartAbility` | [local_ability_manager.cpp:551](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L551) | cpp | samgr 请求启动本进程内 on-demand SA |
| 57 | `StartOndemandSystemAbility` | [local_ability_manager.cpp:515](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L515) | cpp | LoadSaLib 后等待注册再启动 |
| 58 | `OnStartAbility` | [local_ability_manager.cpp:460](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L460) | cpp | 对单 SA 调 ability->Start() |
| 59 | `StartAbilityInner` | [local_ability_manager_stub.cpp:113](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager_stub.cpp#L113) | cpp | ILocalAbilityManager 的 IPC 解码入口 |
| 60 | `Start` | [system_ability.cpp:185](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L185) | cpp | 状态检查后调 OnStart |
| 61 | `Publish` | [system_ability.cpp:78](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L78) | cpp | 调 samgr AddSystemAbility 发布 SA |
| 62 | `MakeAndRegisterAbility` | [system_ability.cpp:60](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability.cpp#L60) | cpp | 静态注册 SA 到 LocalAbilityManager |
| 63 | `REGISTER_SYSTEM_ABILITY_BY_ID` | [system_ability.h:29](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/include/system_ability.h#L29) | cpp | SA 注册宏 |
| 64 | `samgr` | [samgr_standard.cfg:10](../../../openharmony/foundation/systemabilitymgr/samgr/etc/samgr_standard.cfg#L10) | json | samgr 自身的 init 服务声明 |
| 65 | `foundation` | [foundation.cfg:52](../../../openharmony/foundation/systemabilitymgr/safwk/etc/profile/foundation.cfg#L52) | json | safwk 进程（sa_main + foundation.json）的 init 声明 |
| 66 | `start` | [init_common_cmds.c:847](../../../openharmony/base/startup/init/services/init/init_common_cmds.c#L847) | c | 命令表：start → DoStart |
| 67 | `StartAbility` | [if_local_ability_manager.h:70](../../../openharmony/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include/if_local_ability_manager.h#L70) | cpp | samgr 侧调用 safwk 的 IPC 接口 |
| 68 | `sa_start` | [safwk/services/safwk/BUILD.gn:83](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/BUILD.gn#L83) | gn | libsa_start（saspawn 的 dlopen 目标） |
| 69 | `sa_main` | [safwk/services/safwk/BUILD.gn:30](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/BUILD.gn#L30) | gn | sa_main 可执行构建目标 |
| 70 | `init_early` | [standard/BUILD.gn:41](../../../openharmony/base/startup/init/services/init/standard/BUILD.gn#L41) | gn | 第一阶段 init 可执行（ramdisk） |
| 71 | `init` | [standard/BUILD.gn:86](../../../openharmony/base/startup/init/services/init/standard/BUILD.gn#L86) | gn | 第二阶段 init 可执行 |

## 5. 多语言/多进程边界说明

**语言边界**：本流程核心是 C（`base/startup/init`、`base/startup/appspawn`）与 C++（`samgr`、`safwk`、IPC/`IPCSkeleton`、`nlohmann::json` profile 解析），配置为 JSON（`.cfg`、`sa_profile/*.json`）。本流程不涉及 ArkTS/TS：ArkTS/JS 应用代码在 FLOW-05/FLOW-07 才进入，appspawn 只负责按请求创建其进程（不走本文的 SA 框架）。**C 与 C++ 的接口**：
- init → safwk 的 `sa_start` 接口：`dlopen("libsa_start.z.so")` + `dlsym("StartSA")`（[init_service.c:147](../../../openharmony/base/startup/init/services/init/standard/init_service.c#L147) 侧；[system_ability_start.cpp:145](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/system_ability_start.cpp#L145) 的 `extern "C" StartSA`）。
- init ↔ samgr/safwk 的参数接口：`ServiceControlWithExtra`（C，libbegetutil）↔ `SystemSetParameter` 写参数，init 侧 `CheckParameterSet` 触发命令（C）。
- safwk → samgr 的 C++ 接口：`ILocalAbilityManager`（[if_local_ability_manager.h:70](../../../openharmony/foundation/systemabilitymgr/samgr/interfaces/innerkits/samgr_proxy/include/if_local_ability_manager.h#L70)）与 `ISystemAbilityManager::AddSystemAbility`/`LoadSystemAbility`/`CheckSystemAbility`，底层是 IPC 序列化（交给 FLOW-03）。

**进程边界**：

| 进程 | 入口 | 谁创建 | 负责 |
| --- | --- | --- | --- |
| 内核 | — | — | 启动 `/bin/init` |
| init_early | [main_early.c:18](../../../openharmony/base/startup/init/services/init/standard/main_early.c#L18) | 内核（ramdisk 镜像） | 第一阶段：日志、节点、挂载、exec 第二阶段 |
| init（PID 1） | [main.c:30](../../../openharmony/base/startup/init/services/init/main.c#L30) | 由 init_early execv 接力 | 解析 cfg、按 job 启动/监管服务 |
| appspawn | [appspawn_main.c:104](../../../openharmony/base/startup/appspawn/standard/appspawn_main.c#L104) | init（按 [appspawn.cfg:31](../../../openharmony/base/startup/appspawn/appspawn.cfg#L31)） | 应用/native/服务进程孵化 |
| samgr | [main.cpp:26](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/main.cpp#L26) | init（按 [samgr_standard.cfg:10](../../../openharmony/foundation/systemabilitymgr/samgr/etc/samgr_standard.cfg#L10)） | SA 登记表、按需加载调度 |
| sa_main（safwk 进程） | [main.cpp:216](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/main.cpp#L216) | init（按 `*.cfg`，如 [foundation.cfg:52](../../../openharmony/foundation/systemabilitymgr/safwk/etc/profile/foundation.cfg#L52)） | 进程内加载并运行 SA |

```mermaid
flowchart LR
    K["kernel"] -->|"exec /bin/init"| IE["init_early (c)"]
    IE -->|"execv --second-stage"| I["init (c, PID 1)"]
    I -->|"ServiceStart/fork+execv"| A["appspawn (c)"]
    I -->|"ServiceStart/fork+execv"| S["samgr (cpp)"]
    I -->|"ServiceStart/fork+execv sa_main"| M["safwk 进程 (cpp)"]
    A -->|"fork/clone + exec"| AP["应用/native 进程"]
    S -->|"写参数 ohos.ctl.start"| I
    M -->|"AddSystemAbility / ILocalAbilityManager"| S
    S -->|"ILocalAbilityManager::StartAbility"| M
```

**IPC 边界**：samgr↔safwk（`ISystemAbilityManager`、`ILocalAbilityManager`）、safwk↔业务 SA（SA 自己的 IPC 对象，经 `Publish` 暴露）都在 C++ IPC 层；init↔samgr/safwk 不直接走 IPC，而通过系统参数 + init 的参数钩子；appspawn↔客户端（AMS 等）走本地 socket；appspawn 与子进程之间通过 fork 后内存/管道消息。

## 6. 跨子系统协作与设计取舍

- **为什么跨这几个仓**：`base/startup/init`（startup 子系统）负责「第一个用户态进程 + 服务管理」；`base/startup/appspawn`（startup 子系统）负责「应用进程孵化」；`foundation/systemabilitymgr/samgr` 与 `safwk`（systemabilitymgr 子系统）负责「SA 登记与运行框架」。这四个仓之间**不通过编译期强耦合**，而是用三类稳定契约连接：① `.cfg` 服务声明（init 解析，跨仓格式契约，如 samgr/appspawn/safwk 的 `*.cfg`）；② `sa_profile` JSON（samgr 与 safwk 各自解析，格式由 `parse_util`/`sa_profiles.h` 统一）；③ 系统参数服务控制（`ohos.ctl.*`、`ohos.servicectrl.*`，init 的 `param_manager` 与 `libbegetutil` 的 `service_control.c` 配对）。
- **接口怎么定**：safwk 对 SA 作者暴露 `SystemAbility` 基类 + `REGISTER_SYSTEM_ABILITY_BY_ID` 宏（[system_ability.h:29](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/include/system_ability.h#L29)）；对 samgr 暴露 `ILocalAbilityManager` 与 `ISystemAbilityManager` 的 C++ 接口；init 对上层暴露 `ServiceControl*` 库函数和参数名约定；appspawn 对上层暴露 `AppSpawnClient` 客户端库与本地 socket 协议。
- **设计取舍**：① 慢路径（新进程）走参数→init→fork，保证权限设置统一在 init，但异步、需要状态等待；② 快路径（进程已在）走 `ILocalAbilityManager::StartAbility`，省去 fork，但要求 safwk 已在 samgr 注册进程对象；③ `LoadSystemAbility` 先查 profile 再调度，非法 SA id 直接拒绝，避免任意拉起；④ saspawn 用 `dlopen` 复用内存省启动时间，但带来二进制与 libc 状态共享的耦合，所以默认关闭、按产品开启。
- **与另一个子系统做同样的事的差异**：Lite 版（`services/init/lite`、`bootstrap_lite`）有自己的 init 与配置体系（`ReadConfig` 的 lite 分支在 [init_config.c:141](../../../openharmony/base/startup/init/services/init/init_config.c#L141)），本文只写 standard。应用孵化也在 standard 走 `appspawn`（`base/startup/appspawn/standard`），lite 有自己的 `appspawn_process.c`（未展开）。

## 7. 与其他流程的衔接

- **H-BOOT-TO-IPC（与 FLOW-03）**：samgr 的 [system_ability_manager.cpp:138](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/system_ability_manager.cpp#L138) `Init` 与 safwk 的 `Publish`/`ILocalAbilityManager` 最终都依赖 IPC 骨架；从 [ProcessSkeleton::GetInstance](../../../openharmony/foundation/communication/ipc/ipc/native/src/core/framework/source/process_skeleton.cpp#L44) 开始看 SA 对象如何变成 `IRemoteObject` 代理。
- **H-BOOT-TO-BUNDLE（与 FLOW-04）**：BMS 作为 SA（`401`，profile `run-on-create: true`）随 `foundation` 进程被 safwk 启动并 `Publish`；当外部调用 `LoadSystemAbility(401, ...)` 时走本文 3.6 的按需加载链，交接点是 [BundleMgrService::OnStart](../../../openharmony/foundation/bundlemanager/bundle_framework/services/bundlemgr/src/bundle_mgr_service.cpp#L92)。
- **H-BOOT-TO-ABILITY（与 FLOW-05）**：AMS 同样作为 SA 被 `LoadSystemAbility` 拉起（本文 [base_system_ability_manager.cpp:1725](../../../openharmony/foundation/systemabilitymgr/samgr/services/samgr/native/source/base_system_ability_manager.cpp#L1725)）；到 [AbilityManagerService::StartAbilityInner](../../../openharmony/foundation/ability/ability_runtime/services/abilitymgr/src/ability_manager_service.cpp#L1552) 后进入应用启动流程；应用进程本身由 appspawn 孵化（本文 3.5）。

## 8. open_questions

1. **init_early 与 init 两个二进制的部署关系**：查了 [standard/BUILD.gn:41](../../../openharmony/base/startup/init/services/init/standard/BUILD.gn#L41) 与 [standard/BUILD.gn:86](../../../openharmony/base/startup/init/services/init/standard/BUILD.gn#L86)，`init_early` 安装到 ramdisk，`init` 安装到 system 镜像；但缺 out/ 与镜像，无法确认 rootfs 切换与 `/bin/init` 最终来源，因此只按构建声明描述。
2. **ondemand SA 的运行时触发路径归属**：init 侧既有 socket 触发（`CreateSocketForService`/`AddSocketWatcher`），也有参数触发（samgr 的 `ohos.ctl.start`/`ohos.ctl.start_ondemand`）；静态代码无法判定某个 SA（如 BMS/AMS）在目标产品上实际由哪条触发，未逐一追产品配置。
3. **safwk 启动参数（`saId#eventId#name#value`）的拼装方**：已确认 safwk 侧 `ParseArgv` 按 `#` 解析，且 init 的 `StartProcessByParameter` 把 extArgv 用 `|` 拼成参数值；但 samgr 通过 `ServiceControlWithExtra` 传入的 extraArgv 真实格式依赖运行时的 `OnDemandEvent` 与 `SamgrUtil::EventToStr`，未在本机实跑验证，故只写到可查的解析逻辑。
4. **appspawn 的参数解析（`--process-name`、`--sandbox-switch` 等）**：这些参数在 `appspawn.cfg` 的 `path` 里传入，但未逐项追到解析与 `AppSpawnMsg` 字段映射；本文只写 fork/clone + exec 主链。
5. **`.cfg` 搜索目录的真实产品布局**：`config_policy_utils.c` 的默认层级是 `/system:/chipset:/sys_prod:/chip_prod`（[config_policy_utils.c:625](../../../openharmony/base/customization/config_policy/frameworks/config_policy/src/config_policy_utils.c#L625)），但产品定制层值由 `productdefine/common` 与参数注入；该目录已 checkout（2026-12-18），其中未见显式层值配置，仍无法确认运行期注入结果。
6. **`.rc` 文件是否仍被某些产品使用**：标准 init 只找到 `.cfg` 解析器；但 `base/startup/appspawn/appspawn.rc` 等文件仍在仓库里，`appspawn/BUILD.gn` 的 `appspawn.rc` 目标 source 又是 `appspawn.cfg`（[appspawn/BUILD.gn:49](../../../openharmony/base/startup/appspawn/BUILD.gn#L49)），缺少产品配置无法验证。
7. **samgr 的 `Init` 与 safwk 进程谁先就绪的运行时顺序**：safwk 的 `CheckSystemAbilityManagerReady` 会重试等 samgr（[local_ability_manager.cpp:116](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/src/local_ability_manager.cpp#L116) 内的调用），说明两者可能并发拉起；但具体 boot 时序依赖 job 配置与调度，本机无法运行验证。
8. **saspawn 开关的实际取值**：`INIT_FEATURE_SUPPORT_SASPAWN`（[begetd.gni:117](../../../openharmony/base/startup/init/begetd.gni#L117)）与 `safwk_feature_support_saspawn`（[safwk/config.gni:17](../../../openharmony/foundation/systemabilitymgr/safwk/config.gni#L17)）默认都 false，目标产品是否开启、`const.startup.saspawn_enable` 参数由谁置 true，未查到产品配置。
9. **`libsa_start` 的 dlopen 路径与 seccomp 交互**：`InitServiceBySaspawn` 里 `dlopen(SERVICES_SASPAWN_LIBRARY_NAME)` 的库由 `sa_start` 目标安装到 `platformsdk` 目录（[safwk/BUILD.gn:83](../../../openharmony/foundation/systemabilitymgr/safwk/services/safwk/BUILD.gn#L83)），运行时搜索路径与 seccomp 是否放行 `mmap/dlopen` 未验证。
