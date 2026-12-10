---
doc_id: FLOW-01
title: 上电 → init 进程 → zygote 拉起
owner: flow-boot
status: done
confidence: high
scope_in:
  - "bootloader 交棒 kernel 的可见证据（cmdline / bootconfig / dtb / ramdisk / fstab）"
  - "init 三段式启动：first stage → selinux_setup → second stage"
  - "init.rc 解析与 early-init / init / late-init 触发链"
  - "zygote service 定义、socket 创建、fork+exec app_process"
  - "SELinux policy 加载与 permissive→enforcing 切换点"
  - "property service 就绪时间线"
scope_out:
  - "ZygoteInit / AndroidRuntime::start 之后的 Java 侧 preload、forkAndSpecialize"
  - "Activity 启动与生命周期"
  - "bootloader 与 kernel 内部实现（本树无源码）"
entry_anchor: "FirstStageMain @ system/core/init/first_stage_init.cpp:315"
exit_anchor: "main @ frameworks/base/cmds/app_process/app_main.cpp:173"

handoff:
  - peer: FLOW-07
    direction: in
    anchor_id: "H-BUILD-TO-BOOT"
    from: "FLOW-07 产出：fastboot flashall 写入 boot/system/vendor/product/super 等分区镜像，reboot 后 bootloader 跳转 kernel"
    to: "FLOW-01 接：kernel 以 PID 1 执行 /init（ramdisk 中的 init_first_stage，或 system-as-root 下 /init 符号链接到 /system/bin/init），进入 FirstStageMain()"
  - peer: FLOW-02
    direction: out
    anchor_id: "H-INIT-TO-ZYGOTE"
    from: "FLOW-01 产出：init 解析 init.${ro.zygote}.rc 得到 service zygote，在 on zygote-start 中 start zygote，创建 /dev/socket/zygote 后 fork + exec app_process64"
    to: "FLOW-02 接：app_process 的 main() 开始执行，解析 -Xzygote / --zygote / --socket-name 后调用 AndroidRuntime::start(ZygoteInit)"
  - peer: FLOW-04
    direction: out
    anchor_id: "H-INIT-TO-BINDER"
    from: "init 挂载 binderfs / 创建 binder 设备节点，拉起 servicemanager 并等待其 ready"
    to: "defaultServiceManager() 获取 servicemanager 句柄"

open_questions:
  - "本树不含 bootloader 与 kernel 源码，'bootloader 跳转 kernel' 只能由 cmdline/bootconfig/dtb 的取值反推，未见跳转本身的代码证据。"
  - "barbet 实际生效的 ro.zygote 取值未从编译产物（out/target/product/barbet/*/build.prop）核实：device/google/barbet/aosp_barbet.mk:20 继承 core_64_bit.mk，该文件默认给 zygote64_32（core_64_bit.mk:35），但未验证 ZYGOTE_FORCE_64 是否被置 true。"
  - "init.rc 自身没有 on fs / mount_all；挂载发生在 device/google/gs101/conf/init.gs101.rc:549（mount_all --early）。因此 on nonencrypted 的入队时机依赖 vendor rc 的写法，本树只有 gs101 一套设备配置可证。"
  - "on nonencrypted 是否真的被触发，取决于 fs_mgr_mount_all 的返回码（builtins.cpp:578-607 的五个分支）；barbet 实机返回码未实测。"
  - "zygote 进程的 SELinux 域由 ComputeContextFromExecutable 用 security_compute_create 动态算出（service.cpp:78-114），未在本树中静态确认最终落到 u:r:zygote:s0 而非别的域。"
---

## 1. 一句话总览

上电后 bootloader 把控制权交给 kernel，kernel 以 PID 1 执行 `/init`；init 用三次 exec 把自己从「ramdisk 里的 first stage」抬升到「system 分区上的 second stage」——中间那次 `selinux_setup` 完成了 policy 加载与 permissive→enforcing 的切换；second stage 解析 `init.rc` 及 import 链建立 action/service 表，按 `early-init → init → late-init` 的顺序推事件队列；等 `/data` 与 APEX 准备好后 `on zygote-start` 里 `start zygote` 拉起 `app_process64`，而 `/dev/socket/zygote` 这个监听 socket 早在 fork 之前就由 init 建好、以 `ANDROID_SOCKET_zygote` 环境变量把 fd 交给 zygote。

---

## 2. 时序图

![01-boot-init 流程图 1](./images/01-boot-init-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant BL as Bootloader
    participant K as Kernel
    participant I1 as init<br/>(first stage)
    participant IS as init<br/>(selinux_setup)
    participant I2 as init<br/>(second stage)
    participant UE as ueventd
    participant SM as servicemanager
    participant Z as zygote<br/>(app_process64)

    BL->>K: 跳转，传 cmdline / bootconfig / dtb / ramdisk
    K->>I1: exec /init（PID 1）→ FirstStageMain<br/>main.cpp:82, first_stage_init.cpp:315
    I1->>I1: mount /dev /proc /sys /sys/fs/selinux；读 cmdline/bootconfig<br/>first_stage_init.cpp:333-352, 342-348
    I1->>I1: 加载内核模块、DoFirstStageMount<br/>first_stage_init.cpp:435, 526
    I1->>IS: execv("init","selinux_setup")<br/>first_stage_init.cpp:546-552
    IS->>IS: ReadPolicy / OpenSplitPolicy / security_load_policy<br/>selinux.cpp:483, 313, 710
    IS->>IS: SelinuxSetEnforcement → security_setenforce<br/>selinux.cpp:794, 497, 501
    IS->>I2: execv("init","second_stage") → SecondStageMain<br/>selinux.cpp:806-808, init.cpp:930
    I2->>I2: PropertyInit（属性区 + ro.boot.*）<br/>init.cpp:990
    I2->>I2: StartPropertyService（建 property_service socket）<br/>init.cpp:1019
    I2->>I2: LoadBootScripts 解析 init.rc + import 链<br/>init.cpp:1048
    I2->>UE: on early-init: start ueventd<br/>init.rc:15, 71
    UE-->>I2: 冷启动完成，ro.cold_boot_done=true<br/>ueventd.cpp:295
    I2->>SM: on init: start servicemanager<br/>init.rc:101, 487
    SM-->>SM: becomeContextManager + servicemanager.ready=true<br/>servicemanager/main.cpp:149, 159
    I2->>I2: on late-init: trigger early-fs/fs/post-fs/late-fs/post-fs-data<br/>init.rc:533-552
    I2->>I2: mount_all --early（vendor rc）；load_persist_props<br/>init.gs101.rc:549, init.rc:744
    I2->>I2: on boot: class_start hal / core；on nonencrypted: class_start main<br/>init.rc:1204, 1206, 1209
    I2->>Z: on zygote-start: start zygote<br/>init.rc:1081, 1087
    Note over I2: Service::Start 先建 socket 再 fork<br/>service.cpp:646-667
    I2->>I2: CreateSocket("/dev/socket/zygote", 660, root, system)<br/>util.cpp:94, 144, 147
    I2->>Z: fork + execv app_process64 → app_main.cpp:173<br/>service.cpp:666, 565, 136
    Z->>Z: 读 ANDROID_SOCKET_zygote 复用 init 建好的 fd<br/>Zygote.java:1140
```

</details>

---

## 3. 分阶段详解

### 3.1 阶段 0：bootloader → kernel → init 的交棒

**做什么**：bootloader 把 boot 分区（kernel + ramdisk，或 system-as-root 的 init）载入并跳转；kernel 初始化完自身后以 PID 1 执行 `/init`。init 一上来不做业务，先判断「我是谁」。

[`system/core/init/main.cpp:53`](../../../../../AOSP/aosp/system/core/init/main.cpp#L53) 是 `int main(int argc, char** argv)`，整个 init 的分发器：`:61-63` `argv[0]` basename 是 `ueventd` 就转 `ueventd_main`（ueventd 与 init 同一二进制，见 `Android.bp:274` 的 `symlinks: ["ueventd"]`）；`:66-71` `subcontext` → `SubcontextMain`；`:73-75` `selinux_setup` → `SetupSelinux`；`:77-79` `second_stage` → `SecondStageMain`；`:82` 无参数落到 `FirstStageMain`（定义在 [`first_stage_init.cpp:315`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L315)）。

`/init` 的来源有两套，本树都保留：[`Android.bp:341`](../../../../../AOSP/aosp/system/core/init/Android.bp#L341) 给 first stage 二进制 `stem: "init"`、`:450` `ramdisk: true`、`:452` `install_in_root: true`（装进 boot ramdisk 根部，名字就叫 `init`）；[`Android.bp:271`](../../../../../AOSP/aosp/system/core/init/Android.bp#L271) 给 second stage 同样 `stem: "init"`，[`system/core/rootdir/Android.mk:208`](../../../../../AOSP/aosp/system/core/rootdir/Android.mk#L208) 建 `ln -sf /system/bin/init $(TARGET_ROOT_OUT)/init`。所以 system-as-root 设备上 kernel 执行的 `/init` 实际是符号链接。

**交棒点的四个运行时证据**：

| 通道 | 读取点 | 去向 |
| --- | --- | --- |
| kernel cmdline | [`first_stage_init.cpp:343-344`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L343-L344) 读 `/proc/cmdline` | [`property_service.cpp:1363-1369`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1363-L1369) 把 `androidboot.*` 转 `ro.boot.*` |
| bootconfig | [`first_stage_init.cpp:347-348`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L347-L348) 读 `/proc/bootconfig` | [`property_service.cpp:1372-1378`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1372-L1378) 同样转 `ro.boot.*` |
| dtb | [`fs_mgr/libfstab/boot_config.cpp:44`](../../../../../AOSP/aosp/system/core/fs_mgr/libfstab/boot_config.cpp#L44) 默认 `/proc/device-tree/firmware/android/` | [`property_service.cpp:1335-1358`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1335-L1358) 的 `ProcessKernelDt` |
| ramdisk / 分区表 | [`first_stage_init.cpp:509`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L509) `SwitchRoot("/first_stage_ramdisk")`；`:526` `DoFirstStageMount()` | `device/google/gs101/conf/fstab.gs101.in:7-11` 的 `first_stage_mount` 标志 |

**为什么这样设计**：kernel 只认「执行 /init」，不认 Android 的分区布局。Android 因此把「分区怎么挂、policy 怎么加载」全部下沉到 init：first stage 只依赖 ramdisk 与 cmdline，能把 `system`/`vendor` 挂起来就够；一旦 `/system` 可用立刻 exec 到 system 分区上的新二进制，后续逻辑就能随 OTA 升级，不必重烧 ramdisk。[`first_stage_init.cpp:114`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L114) 的 `ForceNormalBoot` 是旁证——「哪个 ramdisk 当根」由 bootloader 传下来的字符串决定（`:501-510`）。

### 3.2 阶段 1：first stage 只做「让 /system 可见」

**做什么**：建最小文件系统骨架，加载内核模块，按 fstab 把带 `first_stage_mount` 标志的分区挂上，再 exec 到 `selinux_setup`。

- [`first_stage_init.cpp:333-337`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L333-L337)：`mount("tmpfs","/dev")`、`mkdir("/dev/socket",0755)`（目录此时就有，但里面还没有 zygote socket）、`mount("devpts","/dev/pts")`；`:339` 挂 `/proc`（`hidepid=2,gid=AID_READPROC`）；`:342`/`:346` 把 `/proc/cmdline`、`/proc/bootconfig` chmod 0440，防非特权进程读到完整启动参数。
- [`first_stage_init.cpp:352`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L352)：`mount("selinuxfs","/sys/fs/selinux","selinuxfs")`——policy 的加载目标就绪。
- [`first_stage_init.cpp:354-365`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L354-L365)：手工 mknod `/dev/kmsg`、`/dev/random`、`/dev/urandom`、`/dev/ptmx`、`/dev/null`，因为 ueventd 起来前没有 devtmpfs 自动建节点。
- [`first_stage_init.cpp:387`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L387) 挂 `/second_stage_resources`（[`second_stage_resources.h:24`](../../../../../AOSP/aosp/system/core/init/second_stage_resources.h#L24)）；`:467-479` 把 `/system/etc/ramdisk/build.prop`（同头文件 `:25`）拷进去给 second stage。
- [`first_stage_init.cpp:435`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L435) `LoadKernelModules`（模块目录是 `:211` 的 `MODULE_BASE_DIR "/lib/modules"`）；`:526` `fsm->DoFirstStageMount()`（实现之一 [`first_stage_mount.cpp:263`](../../../../../AOSP/aosp/system/core/init/first_stage_mount.cpp#L263)）；`:546-552` `execv("/system/bin/init", {path,"selinux_setup",nullptr})`，先把 stdout/stderr dup 到 `/dev/kmsg`。

**为什么这样设计**：policy 存在 `/system` 或 `/vendor` 的动态分区上（[`selinux.cpp:735-748`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L735-L748) 的注释专门解释 snapuserd 与 policy 加载的时序矛盾），所以必须「先挂分区、再加载 policy、再 enforcing」。切成一次独立 exec 是为了让 `selinux_setup` 的内存里没有 first stage 的残留状态——policy 加载后，之前打开的 fd 都可能带着旧上下文。

### 3.3 阶段 2：selinux_setup —— policy 加载与 permissive→enforcing

**做什么**：读并加载 policy，按 cmdline/bootconfig 决定是否切 enforcing，restorecon 自己，exec 到 `second_stage`。

- [`selinux.cpp:775`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L775) `SetupSelinux` 入口；`:788-792` 按 `IsMicrodroid()` 分流到 `LoadSelinuxPolicyMicrodroid`（`:717`）或 `LoadSelinuxPolicyAndroid`（`:750`，`:751` `MountMissingSystemPartitions` 后 `ReadPolicy`，注释写明「Read the policy before potentially killing snapuserd」）。
- [`selinux.cpp:483`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L483) `ReadPolicy`；`:486-487` 用 `IsSplitPolicyDevice()`（`:285`，以 `/system/etc/selinux/plat_sepolicy.cil` 可读为准）决定走 `OpenSplitPolicy`（`:313`）还是 `OpenMonolithicPolicy`（`:470`，读 `/sepolicy`）；`:706-712` `LoadSelinuxPolicy` 做 `set_selinuxmnt("/sys/fs/selinux")` + `security_load_policy()`，失败即 `LOG(FATAL)`。
- **[`selinux.cpp:794`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L794) 是 permissive→enforcing 的切换点**：`SelinuxSetEnforcement()`，实现 `:497-505`——先 `security_getenforce()` 读内核当前值，再 `IsEnforcing()` 算期望值，不等则 `security_setenforce()`。`:107-112` `IsEnforcing()` 在 `ALLOW_PERMISSIVE_SELINUX` 为假时无条件 `return true`（user 版本由 `Android.bp:399` 的 `-DALLOW_PERMISSIVE_SELINUX=0` 定死）；`:96-105` `StatusFromProperty` 只在 cmdline 或 bootconfig 有 `androidboot.selinux=permissive` 时才允许 permissive（取值来自 [`fs_mgr/libfstab/boot_config.cpp:161`](../../../../../AOSP/aosp/system/core/fs_mgr/libfstab/boot_config.cpp#L161) / `:105`）。
- [`selinux.cpp:800-802`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L800-L802) `selinux_android_restorecon("/system/bin/init", 0)` 把自己从 kernel 域切到 init 域；`:806-808` `execv("/system/bin/init", {path,"second_stage",nullptr})`。

**为什么这样设计**：`security_setenforce` 是不可逆的单向闸门，一旦 enforcing，任何一次误读 `/system` 都会 audit 甚至拒绝。所以顺序被排成「读 policy → 处理 snapuserd → 加载 policy → FinishTransition → 才 enforcing」，[`selinux.cpp:740-748`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L740-L748) 把这条链路写成五步注释，是理解这段代码的关键。

### 3.4 阶段 3：second stage 的早期准备

**做什么**：在跑任何 rc 命令前，先把属性系统、日志、信号处理、epoll 循环立起来。

- [`init.cpp:930`](../../../../../AOSP/aosp/system/core/init/init.cpp#L930) `SecondStageMain`；`:943-945` 先把 stdio 指向 `/dev/null` 再 `InitKernelLogging`，打出 `init second stage started!`；`:966-971` 写 `/proc/1/oom_score_adj`——init 不能被 OOM 杀。
- [`init.cpp:974`](../../../../../AOSP/aosp/system/core/init/init.cpp#L974) `open("/dev/.booting", O_CREAT)`，配合 [`init.rc:529-530`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L529-L530) 的 `on firmware_mounts_complete: rm /dev/.booting`，给后台 firmware loader 一个「还在启动」的信号文件。
- [`init.cpp:990`](../../../../../AOSP/aosp/system/core/init/init.cpp#L990) `PropertyInit()`（见 3.10）；`:1004-1005` `SelabelInitialize()` + `SelinuxRestoreContext()`——在属性之后，因为 restorecon 要读 `/system/etc/selinux` 的 file_contexts，而分支判断依赖 `ro.boot.*`。
- [`init.cpp:1007-1015`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1007-L1015)：`Epoll epoll; epoll.Open(); epoll.SetFirstCallback(ReapAnyOutstandingChildren)`。注释（`:1012-1014`）说明必须先 reap 再处理其他事件，否则会出现「daemon 看到服务已退出、请求 init 重启，而 init 还没 reap」的竞态。
- [`init.cpp:1017-1019`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1017-L1019)：`InstallSignalFdHandler` → `InstallInitNotifier` → `StartPropertyService(&property_fd)`。
- [`init.cpp:1039-1043`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1039-L1043)：`SetupMountNamespaces()`、`InitializeSubcontext()`——mount namespace 必须在解析 rc 前就位，`mount_all` 与 `enter_default_mount_ns` 依赖它；`:1048` `LoadBootScripts(am, sm)`。

**为什么这样设计**：[`init.cpp:935-938`](../../../../../AOSP/aosp/system/core/init/init.cpp#L935-L938) 的注释直说——signalfd 注册前不允许起任何线程，否则 SIGCHLD 会丢。属性服务必须在解析 rc 前起，因为 rc 里的 `${ro.zygote}`、`${ro.hardware}` 要靠属性展开（[`import_parser.cpp:32`](../../../../../AOSP/aosp/system/core/init/import_parser.cpp#L32) 对 import 路径调 `ExpandProps`，实现 [`util.cpp:273`](../../../../../AOSP/aosp/system/core/init/util.cpp#L273)）。

### 3.5 阶段 4：解析 init.rc 与 import 链

- [`init.cpp:337`](../../../../../AOSP/aosp/system/core/init/init.cpp#L337) `LoadBootScripts`；`:340-341` 先看 `ro.boot.init_rc`，非空则只解析它。
- [`init.cpp:342`](../../../../../AOSP/aosp/system/core/init/init.cpp#L342)：`parser.ParseConfig("/system/etc/init/hw/init.rc")`——主脚本。
- [`init.cpp:343-357`](../../../../../AOSP/aosp/system/core/init/init.cpp#L343-L357)：依次解析 `/system/etc/init`、`/system_ext/etc/init`、`/vendor/etc/init`、`/odm/etc/init`、`/product/etc/init`；失败的目录进 `late_import_paths`，留给 `mount_all` 时 `import_late` 补（[`builtins.cpp:548`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L548)、`:647-648`）。
- [`init.rc:7-12`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L7-L12) 是主脚本自己的 import 头：`:7` `/init.environ.rc`、`:8` `init.usb.rc`、`:9` `/init.${ro.hardware}.rc`、`:10` `/vendor/etc/init/hw/init.${ro.hardware}.rc`、`:11` `init.usb.configfs.rc`、`:12` `init.${ro.zygote}.rc` ← **zygote 的 service 定义从这里进来**。
- [`service_parser.cpp:618`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L618)：`{"socket", {3,6,&ServiceParser::ParseSocket}}`，socket 子句只有 3~6 个参数。

`ro.zygote` 的取值链（决定 [`init.rc:12`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L12) 展开成哪个文件）：[`base_system.mk:444`](../../../../../AOSP/aosp/build/make/target/product/base_system.mk#L444) 装 `init.zygote32.rc`、`:445` 给弱默认 `ro.zygote?=zygote32`；[`core_64_bit.mk:26-28`](../../../../../AOSP/aosp/build/make/target/product/core_64_bit.mk#L26-L28) 额外装 64/64_32 两份，`:33`/`:35` 按 `ZYGOTE_FORCE_64` 设 `zygote64` 或 `zygote64_32`；barbet 在 [`device/google/barbet/aosp_barbet.mk:20`](../../../../../AOSP/aosp/device/google/barbet/aosp_barbet.mk#L20) 继承 `core_64_bit.mk`。

**为什么这样设计**：`ro.zygote` 是「一次编译、多套 runtime 形态」的开关——同一份 system 镜像塞三份 rc，靠 vendor 分区一个属性选一份。这也解释了为什么 zygote 的 service 定义不在 `init.rc` 正文：它必须晚于属性可用、且按 ABI 可变。

### 3.6 阶段 5：early-init / init / late-init 三条触发链

second stage 把三个内置事件按顺序压进队列。队列是 FIFO（[`action_manager.h:59`](../../../../../AOSP/aosp/system/core/init/action_manager.h#L59) 的 `std::queue`），`ExecuteOneCommand`（[`action_manager.cpp:67`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L67)）每次只推进一步。

**early-init**（[`init.rc:15`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L15)，由 [`init.cpp:1069`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1069) 的 `am.QueueEventTrigger("early-init")` 触发）：`:17` 关 sysrq、`:22` 禁 `modprobe` 自动加载（避免 SELinux denial）、`:36-38` 建 `/dev/memcg/apps` 与 `/dev/memcg/system`、`:45-51` 设 `nice/nofile/memlock` rlimit（nice 到 -20、fd 上限 32768）、`:71` `start ueventd`、`:76` `exec_start apexd-bootstrap`（服务定义 [`system/apex/apexd/apexd.rc:13`](../../../../../AOSP/aosp/system/apex/apexd/apexd.rc#L13)）。

**init**（[`init.rc:101`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L101)，由 [`init.cpp:1088`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1088) 触发）：`:102` `sysclktz 0`、`:105-106` 把 cmdline 混入熵池、`:108-110` symlink 标准流、`:254-272` 挂 binderfs 并 symlink + `chmod 0666`（详见 6.3）、`:477` `start logd`（注释 `:476` 说「最先起，保证日志不丢」）、`:484` `start lmkd`、`:487-489` 三个 binder 上下文管理器（时序见 6.3）。

**late-init**（[`init.rc:533`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L533)，由 [`init.cpp:1095`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1095) 触发；若 `ro.bootmode == "charger"` 则走 `:1093` 的 `charger`）

`late-init` 本身不做实事，只按严格顺序 `trigger` 一串子事件（[`init.rc:534-564`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L534-L564)）：

| 行 | 子事件 | 落地 |
| --- | --- | --- |
| `:534` | `early-fs` | `:566-568` `start vold` |
| `:540` | `fs` | 设备 rc 的 `mount_all --early`（[`device/google/gs101/conf/init.gs101.rc:549`](../../../../../AOSP/aosp/device/google/gs101/conf/init.gs101.rc#L549)） |
| `:541` | `post-fs` | `:570-646` remount rootfs ro、准备 `/cache`/`/metadata`、给 `/proc/kmsg` 降权 |
| `:548` | `late-fs` | `:655` `class_start early_hal`（FBE 解锁前必需的 HAL）、[`init.gs101.rc:371`](../../../../../AOSP/aosp/device/google/gs101/conf/init.gs101.rc#L371) `mount_all --late` |
| `:552` | `post-fs-data` | 见 3.7 |
| `:555` | `load_bpf_programs` | — |
| `:558` | `zygote-start` | `:1087` `start zygote` |
| `:561` | `firmware_mounts_complete` | `:530` `rm /dev/.booting` |
| `:563-564` | `early-boot`、`boot` | `:1098` 起 `ifup lo`、`:1204` `class_start hal`、`:1206` `class_start core` |

**为什么是这个顺序**：`init.rc` 注释写清了意图——`:536-539` 说 `/system` 与 `/vendor` 必须在 fs 阶段结束时可用，`/data` 可以晚；`:550-551` 说 `/data` 加密需要 keymaster，而 keymaster 只能在 system properties 可用后加载，所以 `post-fs-data` 必须排在 `late-fs` 之后。这条依赖链（vendor → HAL → keymaster → /data）就是 `late-init` 内部顺序的全部理由。

一个细节：`on nonencrypted`（[`init.rc:1208`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1208)）**不在** `late-init` 的 trigger 列表里。它由 `mount_all` 按 `fs_mgr_mount_all` 返回码入队——[`builtins.cpp:578`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L578) 的 `queue_fs_event`，`:581`（`NOT_ENCRYPTABLE`）与 `:599`（`FILE/METADATA_ENCRYPTED`）两个分支都 `QueueEventTrigger("nonencrypted")`。由于是在执行 `fs` 阶段时追加到队尾，实际执行排在 `boot` 之后。

### 3.7 阶段 6：post-fs-data —— zygote 真正的前置条件

[`init.rc:683`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L683) 起。`:685` `mark_post_data` 给 `Service::post_data_` 打标记（[`builtins.cpp:1218`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L1218)），此后 updatable 服务才允许启动；`:688` `vdc checkpoint prepareCheckpoint` 先做 checkpoint 再动 data；`:697` `installkey /data` 装 DE key；`:744` `load_persist_props` 触发 `do_load_persist_props`（[`builtins.cpp:1081`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L1081)），发消息后等 `ro.persistent_properties.ready=true`；`:753` `trigger load_persist_props_action` 兼容老 vendor rc（注释 `:749-752` 说明是为 GRF）。

真正的 zygote 门槛在这里：`:775` `restart apexd`，`:1021` `wait_for_prop apexd.status activated`——**zygote 必须等 APEX 全部激活**，否则 `app_process` 链接不到 APEX 里的库；`:1048-1051` `start odsign` + `wait_for_prop odsign.key.done 1`；`:1082` 在 `on zygote-start` 内部再等一次 `odsign.verification.done`。

**为什么这样设计**：zygote 一起来就会预加载几千个类并 fork 出 system_server，它的地址空间里不能有「还没激活的 APEX」这种半成品。把这一串 `wait_for_prop` 放在 `zygote-start` 之前，等于用「阻塞 init 主循环」换 zygote 的确定性——init 的 action 一次执行一条命令，`wait_for_prop` 不返回就卡住，后续事件全部排队。

### 3.8 阶段 7：zygote service 的定义与拉起

**service 定义**（64 位主 zygote，[`init.zygote64.rc:1-20`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L1-L20)）：

```
service zygote /system/bin/app_process64 -Xzygote /system/bin --zygote --start-system-server --socket-name=zygote
    class main
    priority -20
    user root
    group root readproc reserved_disk
    socket zygote stream 660 root system
    socket usap_pool_primary stream 660 root system
    onrestart ...
    task_profiles ProcessCapacityHigh MaxPerformance
    critical window=${zygote.critical_window.minute:-off} target=zygote-fatal
```

逐项（行号即上表）：`:1` 可执行体 `/system/bin/app_process64`，由 [`frameworks/base/cmds/app_process/Android.bp:18-30`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/Android.bp#L18-L30) 的 `multilib` 后缀装出；`:2` `class main` 经 `ParseClass`（[`service_parser.cpp:83-86`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L83-L86)）直接赋给 `classnames_`，默认 class 是 `default`（[`service.cpp:152`](../../../../../AOSP/aosp/system/core/init/service.cpp#L152)），写了 `class main` 就**不再**属于 `default`；`:3` `priority -20`（[`service_parser.cpp:177`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L177)）；`:4` `user root`——以 root 起，fork 时才 setuid 降权；`:6-7` 两个 socket（660、`root:system`）；`:19` 高 capacity cgroup；`:20` `critical`——`ParseCritical`（[`service_parser.cpp:97`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L97)），窗口内反复崩溃即重启到 `zygote-fatal`，窗口值来自 [`device/google/barbet/device-barbet.mk:50`](../../../../../AOSP/aosp/device/google/barbet/device-barbet.mk#L50) 的 `zygote.critical_window.minute=10`。

32 位 secondary（[`init.zygote64_32.rc:3-11`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64_32.rc#L3-L11)）多 `--enable-lazy-preload`、少 `--start-system-server`，socket 名 `zygote_secondary`，且 `:10` 的 `onrestart restart zygote` 使 secondary 重启带走 primary。

**拉起过程**（`system/core/init/service.cpp`）：

1. `:571` `Service::Start()`；`:593-604` 若已 `SVC_RUNNING` 直接返回成功——这就是 `on nonencrypted` 的 `class_start main`（[`init.rc:1209`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1209)）不会把已在跑的 zygote 起第二份的原因。`:620-623` `stat(args_[0])` 失败则置 `SVC_DISABLED`。
2. `:625-634` 算执行上下文：有 `seclabel` 用 `seclabel`，否则 `ComputeContextFromExecutable`（`:78-114`，`getcon` + `getfilecon` + `security_compute_create` 推导域迁移；`:101-109` 专门检测「文件 label 没配 domain transition」这种配置错误）。
3. `:646-652` **先建 socket 再 fork**：遍历 `sockets_` 调 `socket.Create(scon)`，失败只打日志不阻断。`:662-667` `clone`/`fork`；子进程 `:669-674` `umask(077)` 后进 `RunService`，异常 `_exit(127)`。
4. `:514` `RunService`：`EnterNamespaces`（`:516`）→ 设环境变量（`:520-525`）→ **`descriptor.Publish()`（`:527-529`）把 fd 号写进环境变量** → 写 pid 文件（`:531`）→ 等 cgroup 就绪（`:537-545`）→ 应用 task profile（`:547-559`）→ `SetProcessAttributesAndCaps`（`:563`，实现 `:223-256`）→ `ExpandArgsAndExecv`（`:565`，实现 `:116-137`，`:123` 逐参数展开属性后 `:136` `execv`）。

**为什么先建 socket 再 fork**：Android 的惯例是「init 是唯一有权建 `/dev/socket` 下节点的进程」。init 建好并用 `ANDROID_SOCKET_<name>` 把 fd 传给子进程，子进程就不需要 `CAP_NET_BIND`、不需要写 `/dev/socket` 的目录权限，SELinux 上也只需一条 `setsockcreatecon`（[`util.cpp:89-93`](../../../../../AOSP/aosp/system/core/init/util.cpp#L89-L93) 注释）。

### 3.9 阶段 8：app_process 的参数语义

[`init.zygote64.rc:1`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L1) 的 argv 是：`argv[0]=/system/bin/app_process64`、`argv[1]=-Xzygote`、`argv[2]=/system/bin`、`argv[3]=--zygote`、`argv[4]=--start-system-server`、`argv[5]=--socket-name=zygote`。

**谁传的**：全部是 [`init.zygote64.rc:1`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L1) 这一行的字面量，由 init 的 `execv`（[`service.cpp:136`](../../../../../AOSP/aosp/system/core/init/service.cpp#L136)）原样传给内核，不是编译期常量。

| 参数 | 谁消费 | 含义 |
| --- | --- | --- |
| `-Xzygote` | ART，[`app_main.cpp:221-254`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L221-L254) 把所有 `-` 开头的参数塞进 `runtime.addOption` | [`art/runtime/parsed_options.cc:143-145`](../../../../../AOSP/aosp/art/runtime/parsed_options.cc#L143-L145) 的 `.Define("-Xzygote").WithHelp("Start as zygote").IntoKey(M::Zygote)`，给 Runtime 打 zygote 标记 |
| `/system/bin` | app_process 自己跳过 | [`app_main.cpp:191-194`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L191-L194) 注释：「parent dir, which is currently unused」；`:263` `++i; // Skip unused "parent dir"`。历史包袱 |
| `--zygote` | [`app_main.cpp:266-268`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L266-L268) | 置 `zygote=true`，nice name 设为 `ZYGOTE_NICE_NAME`（`:167` `"zygote64"`，32 位 `:170`）；`:331-333` `setArgv0()` 改进程名，故 `ps` 里是 `zygote64` |
| `--start-system-server` | [`app_main.cpp:269-270`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L269-L270) 置标志，`:309-311` 往 `args` 塞 `"start-system-server"` | 成为 `ZygoteInit.main` 的参数，决定是否 fork system_server |
| `--socket-name=zygote` | app_process 只透传（`:326-328`）；Java 侧 [`ZygoteInit.java:104`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L104) 定义 `SOCKET_NAME_ARG`，`:801-802` 取值 | 同时是环境变量名的后缀，见 3.10 |
| `--enable-lazy-preload`（仅 secondary，[`init.zygote64_32.rc:3`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64_32.rc#L3)） | [`ZygoteInit.java:797`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L797) | 跳过启动时全量 preload |

**为什么这样设计**：`app_process` 是「多用途启动器」——`--zygote` 起 zygote、给类名就起普通 Java 程序（[`app_main.cpp:337-338`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L337-L338) 走 `RuntimeInit`）、`--application` 走应用模式。VM 参数与程序参数混在一条 argv，靠「第一个非 `-` 且非 `--` 的参数」分界（[`app_main.cpp:241-247`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L241-L247)），`-cp`/`-classpath` 是特例（`:216`、`:232-239`）。

### 3.10 阶段 9：`/dev/socket/zygote` 的创建、权限与传递

**调用链**：[`init.zygote64.rc:6`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L6) 声明 → [`service_parser.cpp:428`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L428) `ParseSocket`（`:432-441` `stream`→`SOCK_STREAM`，另支持 `dgram`/`seqpacket`；`:452` `strtol(...,8)` 把 `660` 按八进制解析；`:465-484` `DecodeUid` 解析 uid/gid；`:486` 第 7 个可选参数是 socket 的 SELinux context）→ [`service.cpp:646-652`](../../../../../AOSP/aosp/system/core/init/service.cpp#L646-L652) 调 `socket.Create(scon)` → [`service_utils.cpp:169-178`](../../../../../AOSP/aosp/system/core/init/service_utils.cpp#L169-L178) 包装成 `Descriptor(ANDROID_SOCKET_ENV_PREFIX + name, fd)`（`ANDROID_SOCKET_ENV_PREFIX` 在 [`cutils/sockets.h:44`](../../../../../AOSP/aosp/system/core/libcutils/include/cutils/sockets.h#L44)）→ [`util.cpp:94-160`](../../../../../AOSP/aosp/system/core/init/util.cpp#L94-L160) 真正建节点：

| 行 | 动作 | 行 | 动作 |
| --- | --- | --- | --- |
| [`util.cpp:96-100`](../../../../../AOSP/aosp/system/core/init/util.cpp#L96-L100) | 有 socket context 则 `setsockcreatecon` | [`util.cpp:130`](../../../../../AOSP/aosp/system/core/init/util.cpp#L130) | `bind` |
| [`util.cpp:102`](../../../../../AOSP/aosp/system/core/init/util.cpp#L102) | `socket(PF_UNIX, type, 0)` | [`util.cpp:144`](../../../../../AOSP/aosp/system/core/init/util.cpp#L144) | `lchown(...)` → `root:system` 落地 |
| [`util.cpp:112`](../../../../../AOSP/aosp/system/core/init/util.cpp#L112) | 路径拼成 `ANDROID_SOCKET_DIR "/" name`（[`cutils/sockets.h:45`](../../../../../AOSP/aosp/system/core/libcutils/include/cutils/sockets.h#L45) = `"/dev/socket"`） | [`util.cpp:147`](../../../../../AOSP/aosp/system/core/init/util.cpp#L147) | `fchmodat(...)` → `660` 落地 |
| [`util.cpp:114-121`](../../../../../AOSP/aosp/system/core/init/util.cpp#L114-L121) | `unlink` 旧节点后 `SelabelLookupFileContext` + `setfscreatecon` | [`util.cpp:150`](../../../../../AOSP/aosp/system/core/init/util.cpp#L150) | 仅 `listen` 修饰符下才 `listen()`——zygote 没声明，**init 不 listen** |

[`service_utils.cpp:150-167`](../../../../../AOSP/aosp/system/core/init/service_utils.cpp#L150-L167) `Descriptor::Publish`：清 `FD_CLOEXEC`（`:159-163`），`setenv("ANDROID_SOCKET_zygote","<fd>",1)`（`:165-166`）；`:153-155` 把非字母数字换成 `_`，故 `usap_pool_primary` 这类名字也安全。

**权限与 label**：

| 项 | 值 | 依据 |
| --- | --- | --- |
| 路径 / 类型 / mode / owner | `/dev/socket/zygote` / `stream`（PF_UNIX SOCK_STREAM）/ `0660` / `root:system` | [`cutils/sockets.h:45`](../../../../../AOSP/aosp/system/core/libcutils/include/cutils/sockets.h#L45)、[`util.cpp:112`](../../../../../AOSP/aosp/system/core/init/util.cpp#L112)；[`init.zygote64.rc:6`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L6)，解析 [`service_parser.cpp:433-434`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L433-L434)、`:452`、`:465-484`，落地 [`util.cpp:144`](../../../../../AOSP/aosp/system/core/init/util.cpp#L144)、`:147` |
| SELinux type | `u:object_r:zygote_socket:s0` | `system/sepolicy/private/file_contexts:197`（兄弟：`zygote_secondary` `:198`、`usap_pool_primary` `:199`、`usap_pool_secondary` `:200`） |
| 执行体 label / 域迁移 | `app_process64` → `u:object_r:zygote_exec:s0`；`init_daemon_domain(zygote)` | `file_contexts:274`（32 位 `:273`）、`system/sepolicy/private/zygote.te:5` |

**zygote 侧怎么拿 fd**：不 open、不 bind，直接读环境变量。[`Zygote.java:272`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L272) 定义 `ANDROID_SOCKET_PREFIX`；`:1138-1140` 的 `createManagedSocketFromInitSocket` 拼出 `ANDROID_SOCKET_zygote`，`System.getenv` + `Integer.parseInt` 转 fd 号，再 `new LocalServerSocket(fd)`（`:1149-1150`）。主/备分支在 [`ZygoteServer.java:152-162`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L152-L162)。

**为什么绕这一圈**：见 3.8 末段。[`util.cpp:150`](../../../../../AOSP/aosp/system/core/init/util.cpp#L150) 说明设计上把「建节点」与「开始接受连接」分开了——init 只负责让节点在对的目录、属主权限、label 下存在，何时 listen 是 daemon 自己的事。
### 3.11 阶段 10：property service 的可用时间线

| 时刻 | 事件 | 代码 | 此后的能力 |
| --- | --- | --- | --- |
| [`init.cpp:990`](../../../../../AOSP/aosp/system/core/init/init.cpp#L990) | `PropertyInit()` | [`property_service.cpp:1380-1405`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1380-L1405) | 属性内存区建立（`:1387`）、`/dev/__properties__` 建好（`:1385`）、`property_info_area` 加载（`:1390`）；`ProcessKernelDt/Cmdline/Bootconfig`（`:1396-1398`）把 `androidboot.*` 转 `ro.boot.*`；`ExportKernelBootProps`（`:1402`，实现 `:1313-1333`）派生出 `ro.bootmode`/`ro.hardware`/`ro.revision`；`PropertyLoadBootDefaults()`（`:1404`，实现 `:1134`）读各分区 `build.prop`。**此时只有 init 自己能写**（`InitPropertySet`，`:694-700`，走 `HandlePropertySetNoSocket`，`:589`） |
| [`init.cpp:1019`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1019) | `StartPropertyService(&property_fd)` | [`property_service.cpp:1525-1539`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1525-L1539) | `:1536` 建 `/dev/socket/property_service_for_system`（0660、gid `AID_SYSTEM`、`listen_init=true`）；`:1538` 建 `/dev/socket/property_service`（0666）。名字宏在 [`bionic/libc/include/sys/_system_properties.h:43-44`](../../../../../AOSP/aosp/bionic/libc/include/sys/_system_properties.h#L43-L44)。**其他进程从这一刻起才能 `__system_property_set`** |
| [`init.cpp:1099`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1099) | `queue_property_triggers_action` | [`init.cpp:668-672`](../../../../../AOSP/aosp/system/core/init/init.cpp#L668-L672) | 先排队 `property_enable_triggers_action`（`:662-666` 置 `property_triggers_enabled = 1`），再 `QueueAllPropertyActions()`。**此前 `PropertyChanged` 的 `if (property_triggers_enabled)`（[`init.cpp:373-376`](../../../../../AOSP/aosp/system/core/init/init.cpp#L373-L376)）为假，属性变化不触发任何 action** |
| [`init.rc:744`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L744) | `load_persist_props` | [`builtins.cpp:1081-1086`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L1081-L1086) | 从 `/data/property` 读持久属性，等 `ro.persistent_properties.ready=true` |

两个设计点：`StartPropertyService` 的 `network socket` 是 init 与属性线程间的 `socketpair`（[`property_service.cpp:1528-1533`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1528-L1533)），对外通道是 `StartThread` 里 `CreateSocket` 建的两个 unix socket（`:1508-1523`）。属性 trigger 延迟启用（[`init.cpp:664`](../../../../../AOSP/aosp/system/core/init/init.cpp#L664)）是刻意的——early-init/init 阶段属性没加载完，此时触发 `on property:xxx` 会误触发一堆 action。

### 3.12 阶段 11：servicemanager 与 zygote 的先后

一句话时序：`on init`（[`init.cpp:1088`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1088)）里 [`init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) 起 servicemanager；`on late-init`（[`init.cpp:1095`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1095)）经 `:558` → `:1087` 才起 zygote。中间隔着 fs 链（`:534-552`）与 `post-fs-data` 的全部 `wait_for_prop`。完整的四行对照表见 6.3。

`servicemanager` 的服务定义在 [`frameworks/native/cmds/servicemanager/servicemanager.rc:1-15`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/servicemanager.rc#L1-L15)：`class core animation`、`user system`、`group system readproc`、`critical`、`shutdown critical`、三条 `onrestart class_restart --only-enabled main/hal/early_hal`（`:11-13`）。

**为什么必须这个顺序**：binder 侧的硬依赖（`/dev/binder` 挂载、`servicemanager` 就绪、`defaultServiceManager()` 的等待）见 6.3 的 `H-INIT-TO-BINDER`。这里只补两个 zygote 侧的理由：

1. **zygote 不能太早**：要等 `apexd.status activated`（[`init.rc:1021`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1021)）与 odsign 完成（`:1051`、`:1082`），都在 `post-fs-data`。
2. **`on nonencrypted` 的 `class_start main` 不是 zygote 的第一推手**：`zygote-start` 已显式 `start zygote`，执行到 `:1209` 时 zygote 已是 `SVC_RUNNING`，`Start` 在 [`service.cpp:593-604`](../../../../../AOSP/aosp/system/core/init/service.cpp#L593-L604) 直接返回成功。`class main`（[`init.zygote64.rc:2`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L2)）的真正意义是：**zygote 崩溃重启时会被 `class_restart --only-enabled main` 带回来**。

---

## 4. 关键数据结构 / 线程模型

### 4.1 三段式 init 的进程身份

| 阶段 | 可执行文件 | argv[1] | 关键全局状态 |
| --- | --- | --- | --- |
| first stage | `/init`（ramdisk 里的 `init_first_stage`，`Android.bp:341,450,452`） | 无 | 只有 ramdisk + cmdline；无属性、无 logd、无 `/system` |
| selinux_setup | `/system/bin/init`（[`Android.bp:271`](../../../../../AOSP/aosp/system/core/init/Android.bp#L271)） | `selinux_setup` | policy 已读入字符串；`selinuxfs` 已挂（[`first_stage_init.cpp:352`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L352)） |
| second stage | `/system/bin/init` | `second_stage` | 属性区、epoll、action/service 表、mount namespace 全部就绪 |

三次 exec 靠环境变量传时间戳：[`first_stage_init.cpp:543`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L543) 设 `FIRST_STAGE_STARTED_AT`（宏在 [`first_stage_init.h:24`](../../../../../AOSP/aosp/system/core/init/first_stage_init.h#L24)），[`selinux.cpp:804`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L804) 设 `SELINUX_STARTED_AT`（宏在 [`selinux.h:37`](../../../../../AOSP/aosp/system/core/init/selinux.h#L37)），second stage 在 [`init.cpp:859-884`](../../../../../AOSP/aosp/system/core/init/init.cpp#L859-L884) 的 `RecordStageBoottimes` 里消费，算出 `ro.boottime.init.first_stage` / `.selinux` / `.modules`。这是排查「启动慢在哪一段」的官方口径。

### 4.2 事件队列（单线程主循环）

- [`action_manager.h:59-60`](../../../../../AOSP/aosp/system/core/init/action_manager.h#L59-L60)：`std::queue<std::variant<EventTrigger, PropertyChange, BuiltinAction>>`，FIFO。
- [`action_manager.cpp:43-46`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L43-L46) `QueueEventTrigger` 只 `emplace`，不立即执行；`:57-65` `QueueBuiltinAction` 构造 oneshot action 入队。
- [`action_manager.cpp:67-109`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L67-L109) `ExecuteOneCommand`：取队头事件 → 匹配所有 `CheckEvent` 命中的 action → 每次只执行其中一条命令 → 队列空则返回。
- [`init.cpp:1103`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1103) 起是 `while (true)` 主循环，每轮算 `next_action_time`、处理 epoll、再 `ExecuteOneCommand`。

这决定了三件事：(a) `trigger` 是「追加到队尾」而非「立即跳转」，所以 `late-init` 里的 9 个 `trigger` 是排队而非递归；(b) `wait_for_prop`（[`builtins.cpp:1111`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L1111)）阻塞主循环，它后面的 action 全等它；(c) service 的 `onrestart` 命令也是 action，同样走这条队列。

### 4.3 Service 关键字段与状态机

定义在 [`service.cpp:147-160`](../../../../../AOSP/aosp/system/core/init/service.cpp#L147-L160) 的构造函数初始化列表：

| 字段 | 初值 / 来源 | 作用 |
| --- | --- | --- |
| `classnames_` | `{"default"}`（`:152`），`class` 关键字覆盖（[`service_parser.cpp:84`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L84)） | `class_start` 的匹配依据 |
| `flags_` | 构造入参 | `SVC_RUNNING`/`SVC_DISABLED`/`SVC_ONESHOT`/`SVC_RESTART`/`SVC_EXEC`/`SVC_RESET` |
| `pid_` | `0`（`:154`） | fork 后写入（`:696`），reap 后清零（`:305`） |
| `proc_attr_` | `:156-160` | uid/gid/supp_gids/nice/ioprio/oom_adj |
| `sockets_` | `ParseSocket` 追加（[`service_parser.cpp:495`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L495)） | 启动时逐个 `Create` |
| `seclabel_` | `seclabel` 关键字 | 非空则直接用，否则动态推导（`:625-634`） |
| `start_order_` | `next_start_order_++`（`:698`） | 启动顺序 |

状态主干：`Start()`（`:571`）→ `fork`（`:666`）→ `SVC_RUNNING`（`:697`）→ 子进程退出 → `Reap()`（`:260`）→ `:305` 清 pid、`:306` 清 `SVC_RUNNING` → `:315-318` oneshot 且非 restart 则置 `SVC_DISABLED` → `:320-323` disabled/reset 直接返回 → `:311` 若是 `zygote`/`zygote64` 额外 `removeAllEmptyProcessGroups()`。`Reap()` 的 `:274-281` 还会遍历 `sockets_` 并 `unlink` 非 `persist` 的节点——zygote 崩溃后 `/dev/socket/zygote` 会被清掉，下次 `Start` 时 [`util.cpp:114`](../../../../../AOSP/aosp/system/core/init/util.cpp#L114) 的 `unlink` 是二次保险。

### 4.4 线程模型

- **init 主体单线程**：主循环 + epoll（[`init.cpp:1007-1019`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1007-L1019)）；信号走 signalfd（`InstallSignalFdHandler`，`:774`），子进程回收走 `SetFirstCallback(ReapAnyOutstandingChildren)`（`:1015`）。
- **属性服务两条独立线程**：`StartThread`（[`property_service.cpp:1508-1523`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1508-L1523)）为两个 socket 各起一个 `std::thread`；另有 `PersistWriteThread`（`:1500-1506`）负责持久属性写盘。
- **zygote 多线程**：[`app_main.cpp:96`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L96) 的 `proc->startThreadPool()` 起 binder 线程池；Java 侧还有 USAP pool 相关线程。fork 仍由单线程发起（细节归 FLOW-02）。
- **ueventd 独立进程**（[`init.rc:1281-1287`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1281-L1287)），冷启动完 `SetProperty("ro.cold_boot_done","true")`（[`ueventd.cpp:295`](../../../../../AOSP/aosp/system/core/init/ueventd.cpp#L295)），init 在 [`init.cpp:630-636`](../../../../../AOSP/aosp/system/core/init/init.cpp#L630-L636) 等它；`kColdBootDoneProp` 在 [`util.h:43`](../../../../../AOSP/aosp/system/core/init/util.h#L43)。

---

## 5. 排查手段

### 5.1 确认 init 走到哪一段 / 耗时

```bash
dmesg | grep -E "init first stage started|init second stage started|Loading SELinux policy"
#   "init first stage started!"  → first_stage_init.cpp:403
#   "Loading SELinux policy"     → selinux.cpp:707
#   "init second stage started!" → init.cpp:945
getprop | grep ro.boottime.init
#   .first_stage(纳秒) .selinux .modules(毫秒) .mount_all.early/.late .cold_boot_wait
```

只有 first stage 没有 selinux_setup，说明卡在 `DoFirstStageMount`（[`first_stage_init.cpp:526`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L526)，失败即 `:527` 的 `LOG(FATAL)`）或 `LoadKernelModules`（`:435`）。耗时分解里前三项来自 [`init.cpp:877-884`](../../../../../AOSP/aosp/system/core/init/init.cpp#L877-L884)，`mount_all` 项来自 [`builtins.cpp:645`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L645)（`prop_name` 在 `:630` 拼成 `ro.boottime.init.mount_all.<default|early|late>`，后缀由 `:623-628` 决定），绝对起点 `ro.boottime.init` 在 [`init.cpp:863`](../../../../../AOSP/aosp/system/core/init/init.cpp#L863)。

### 5.2 SELinux 到底是不是 enforcing

```bash
getenforce                       # Enforcing / Permissive
cat /proc/cmdline | tr ' ' '\n' | grep androidboot.selinux
cat /sys/fs/selinux/enforce      # 1 = enforcing
```

判据是 [`selinux.cpp:96-105`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L96-L105)：只有 `androidboot.selinux=permissive`（cmdline 或 bootconfig 任一）才允许 permissive；user 版本因 `Android.bp:399` 的 `-DALLOW_PERMISSIVE_SELINUX=0`，`IsEnforcing()` 永远 true，命令行写 permissive 也无效。

### 5.3 action 执行到哪 / socket 是否正常

```bash
logcat -b events -s init
#   "processing action (late-init) from (/system/etc/init/hw/init.rc:533)"
getprop | grep -E "init.svc.(zygote|servicemanager)"
ls -lZ /dev/socket/zygote
#   srw-rw---- 1 root system u:object_r:zygote_socket:s0 /dev/socket/zygote
```

`processing action` 日志来自 [`action_manager.cpp:88-92`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L88-L92)，`action->filename()`/`line()` 就是 rc 里的位置——排查「某段 rc 有没有跑到」最快的手段。若 socket label 是 `u:object_r:init_socket:s0` 之类，说明 policy 编译没带上 `file_contexts:197`，zygote 连接会被拒。

### 5.4 zygote 启动失败

```bash
logcat -b all | grep -E "app_process|zygote"
#   "starting service 'zygote'..."                      service.cpp:643
#   "Could not create socket 'zygote': ..."             service.cpp:650
#   "cannot setexeccon('...') for zygote"               service.cpp:244
#   "File /system/bin/app_process64 ... has incorrect label"  service.cpp:102-108
#   "cannot execv('/system/bin/app_process64')"         service.cpp:566
```

[`service.cpp:101-109`](../../../../../AOSP/aosp/system/core/init/service.cpp#L101-L109) 那段值得单独记：它在 `security_compute_create` 算出「新域 == 当前域」时触发，含义是 file_contexts 里 `app_process64` 的 label 没有对应 domain transition。按 `file_contexts:274` 应是 `zygote_exec`，按 `zygote.te:5` 应有 `init_daemon_domain(zygote)`。

### 5.5 常见「起不来」对照表

| 现象 | 大概率位置 | 判据 |
| --- | --- | --- |
| 卡第一屏，无 `init second stage started!` | `selinux_setup` | policy 读不到：[`selinux.cpp:489`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L489) `LOG(FATAL) "Unable to open SELinux policy"` |
| 有 second stage 日志但无 `processing action (early-init)` | `LoadBootScripts` | [`init.cpp:1048`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1048)；检查 `/system/etc/init/hw/init.rc` 是否存在 |
| zygote 一直不启动 | `zygote-start` 前的 `wait_for_prop` | [`init.rc:1021`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1021)（apexd）、`:1051`（odsign）、`:1082`（odsign 验证）任一未满足即阻塞 |
| zygote 起来又反复崩 | `critical` 窗口 | [`init.zygote64.rc:20`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L20)：窗口内超限即重启到 `zygote-fatal` |
| `/dev/socket/zygote` 不存在 | socket 创建 | [`util.cpp:139-149`](../../../../../AOSP/aosp/system/core/init/util.cpp#L139-L149) 的 bind/chown/fchmodat 失败打 `ErrnoError`，但 [`service.cpp:650`](../../../../../AOSP/aosp/system/core/init/service.cpp#L650) 只记日志不阻断 |
| servicemanager 起不来连带 zygote 卡死 | binder 设备 | [`init.rc:254-272`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L254-L272) 的 binderfs 挂载；[`IServiceManager.cpp:154`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L154) 无限等 `servicemanager.ready` |

---

## 6. 与其他流程的衔接

### 6.1 `H-BUILD-TO-BOOT`（FLOW-07 → FLOW-01，direction: in）

**上游给什么**：FLOW-07 的产出是各分区镜像被写到设备上——`boot`（kernel + ramdisk，或 recovery-as-boot）、`system`、`vendor`、`product`、`system_ext`、`super`（动态分区容器）、`vbmeta`。烧录完成后 reboot，bootloader 按 BCB 或默认槽位决定启动目标。

**本流程从哪接**（四条）：

1. **boot 分区里的 kernel 与 ramdisk 决定 `/init` 是哪个二进制**：`Android.bp:450` 的 `ramdisk: true` + `:452` 的 `install_in_root: true` 让 `init_first_stage` 被装进 boot ramdisk 根并命名为 `init`；[`system/core/rootdir/Android.mk:208`](../../../../../AOSP/aosp/system/core/rootdir/Android.mk#L208) 的符号链接是 system-as-root 形态下的替代路径。
2. **super 里的逻辑分区**由 `device/google/gs101/conf/fstab.gs101.in:7-11` 的 `logical,first_stage_mount` 标志在 [`first_stage_init.cpp:526`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L526) 的 `DoFirstStageMount()` 里挂上。FLOW-07 打的 super 元数据（lpmetadata）必须与这份 fstab 一致，否则 first stage 直接 `LOG(FATAL)`（`:527`）。
3. **vbmeta / avb** 决定 `ro.boot.verifiedbootstate`，进而影响 [`init.cpp:653-659`](../../../../../AOSP/aosp/system/core/init/init.cpp#L653-L659) 的 `export_oem_lock_status()` 与 [`selinux.cpp:302-305`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L302-L305) 的 `GetUserdebugPlatformPolicyFile()`（是否允许加载 userdebug policy）。
4. **cmdline / bootconfig 由 FLOW-07 的 boot image 打包决定**：[`first_stage_init.cpp:343-348`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L343-L348) 一读就决定了后面所有分支——`androidboot.selinux`、`androidboot.mode=charger`、`androidboot.force_normal_boot`、`androidboot.hardware`（决定 [`init.rc:9-10`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L9-L10) 展开成哪个 `init.<hardware>.rc`）。

**边界提醒**：本树没有 bootloader 与 kernel 源码，「bootloader 如何选槽位、校验 avb、传 dtb」不在可证范围内，已记入 `open_questions`；本文档能证的只是「init 从 cmdline/bootconfig/dtb 读到了什么，以及读到之后怎么分支」。

### 6.2 `H-INIT-TO-ZYGOTE`（FLOW-01 → FLOW-02，direction: out）

**本流程给什么**：

1. 一个**已 fork 且 exec 成功**的进程，可执行文件 `/system/bin/app_process64`（[`init.zygote64.rc:1`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L1)），argv 见 3.9。
2. 一个**已创建、bind、chown/chmod、打 label** 的 socket 节点 `/dev/socket/zygote`（[`util.cpp:130-149`](../../../../../AOSP/aosp/system/core/init/util.cpp#L130-L149)），mode 660、`root:system`、`zygote_socket`；其 fd 号经 `ANDROID_SOCKET_zygote` 环境变量传递（[`service_utils.cpp:165-166`](../../../../../AOSP/aosp/system/core/init/service_utils.cpp#L165-L166)），`FD_CLOEXEC` 已清除（`:159-163`），exec 后仍有效。
3. 已设好的进程属性：uid=root（[`init.zygote64.rc:4`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L4)）、gids `readproc`+`reserved_disk`（`:5`）、nice=-20（`:3`）、`task_profiles`（`:19`）、`umask(077)`（[`service.cpp:670`](../../../../../AOSP/aosp/system/core/init/service.cpp#L670)）；**SELinux 域已定**（[`service.cpp:78-114`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78-L114) 用 `security_compute_create` 算出）。

**下游从哪接**：[`app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) 的 `main()`。FLOW-02 从这往下：`AppRuntime runtime(argv[0], computeArgBlockSize(argc,argv))`（`:185`）→ 参数解析（`:221-282`）→ `maybeCreateDalvikCache()`（`:307`）→ `property_get(ABI_LIST_PROPERTY)` 取 `ro.product.cpu.abilist64`（`:314`，宏 `:166`）→ `setArgv0("zygote64",true)`（`:331-333`）→ `runtime.start("...ZygoteInit", args, zygote)`（`:335-336`）。

**交接的三个脆弱点**：
- `--socket-name=zygote` 是纯字符串约定，app_process 只透传（[`app_main.cpp:326-328`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L326-L328)），Java 侧在 [`ZygoteInit.java:801-802`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L801-L802) 解析。任一方改名会静默失配，表现为 [`Zygote.java:1142-1144`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L1142-L1144) 抛 `"Socket unset or invalid: ANDROID_SOCKET_zygote"`。
- [`app_main.cpp:313-318`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L313-L318)：`ro.product.cpu.abilist64` 读不到会 `LOG_ALWAYS_FATAL` 并 `return 11`。该属性来自 `PropertyLoadBootDefaults()`（[`property_service.cpp:1404`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1404)）读的 `build.prop`，所以「zygote 秒退」有时是 build.prop 的问题。
- [`app_main.cpp:307`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L307) 的 `maybeCreateDalvikCache()` 要求 `ANDROID_DATA` 已设（`:142` `LOG_ALWAYS_FATAL_IF`），它来自 `init.environ.rc`（[`init.rc:7`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L7) import）。

### 6.3 `H-INIT-TO-BINDER`（FLOW-01 → FLOW-04，direction: out）

**本流程给什么**：binder 机制赖以存在的基础设施，全部由 init 在 second stage 建好。

1. **binder 设备节点**：[`init.rc:258-261`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L258-L261) `mkdir /dev/binderfs` + `mount binder binder /dev/binderfs stats=global` + `chmod 0755`；`:266-268` 三个 symlink（`/dev/binder`、`/dev/hwbinder`、`/dev/vndbinder`）；`:270-272` `chmod 0666`。整段在 `on init`（[`init.rc:101`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L101)）里，是最早一批 action 之一。
2. **servicemanager 进程**：[`init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) `start servicemanager`，服务定义在 [`frameworks/native/cmds/servicemanager/servicemanager.rc:1-15`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/servicemanager.rc#L1-L15)（`class core animation`、`user system`、`critical`、`shutdown critical`）。它 `becomeContextManager()`（[`frameworks/native/cmds/servicemanager/main.cpp:149`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L149)）之后才 `SetProperty("servicemanager.ready","true")`（同文件 `:159`）——这一行是整个握手协议的锚。
3. **一个「ready 之后我才继续」的语义保证**：[`frameworks/native/libs/binder/IServiceManager.cpp:147`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L147) 的 `defaultServiceManager()` 里，`:154-156` 是 `while (!WaitForProperty("servicemanager.ready", "true", 1s))`，等不到就每秒重试并 `ALOGE`。这是**硬编码**而非文档约定。

**下游从哪接**：FLOW-04 从 `defaultServiceManager()` 开始讲。它拿到的 `sp<IServiceManager>` 经 `ProcessState::self()->getContextObject(nullptr)` 得到 binder 代理，底层 fd 就是上面第 1 条由 init 挂出的 `/dev/binder`。

**时序证据**（`servicemanager` 必须先于 `zygote`）：

| 动作 | 位置 | 所在 action | 相对顺序 |
| --- | --- | --- | --- |
| binderfs 挂载 + `/dev/binder` | [`init.rc:254-272`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L254-L272) | `on init`（[`init.rc:101`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L101)） | 最早 |
| `start servicemanager` | [`init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) | `on init`（[`init.rc:101`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L101)） | 紧随其后 |
| `servicemanager.ready=true` | [`servicemanager/main.cpp:159`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L159) | 进程内 | servicemanager 起来后 |
| `start zygote` | [`init.rc:1087`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1087) | `on zygote-start`（[`init.rc:1081`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1081)，由 `late-init` 的 `:558` 触发） | 晚得多 |

两者隔着整个 `late-init` 的 fs 链（[`init.rc:534-552`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L534-L552)）和 `post-fs-data` 的全部等待项（[`init.rc:1021`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1021)）。所以 servicemanager 先于 zygote 不是巧合，而是事件队列 FIFO 语义（[`action_manager.cpp:43-46`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L43-L46)）与 `late-init` 子事件顺序共同保证的。

**为什么 zygote 侧也依赖它**：[`app_main.cpp:92-97`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L92-L97) 的 `onZygoteInit` 第一件事就是 `ProcessState::self()` + `startThreadPool()`，而 `ProcessState::self()` 会打开 `/dev/binder` 并连到 servicemanager。若 binder 设备没建好或 servicemanager 没起，zygote 会卡在那段 `WaitForProperty` 里——表现为「zygote 进程存在但迟迟不 fork system_server」，log 里反复出现 `Waited for servicemanager.ready for a second, waiting another...`。

**边界说明**：本节只讲「init 把 binder 的地基铺好」。binder 驱动内部、`addService`/`getService` 协议、一次拷贝、线程池调度等属于 FLOW-04。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `main` | [`system/core/init/main.cpp:53`](../../../../../AOSP/aosp/system/core/init/main.cpp#L53) | init 总入口，按 argv[1] 分发 ueventd / subcontext / selinux_setup / second_stage / first stage（`:61-82`） |
| `FirstStageMain` | [`system/core/init/first_stage_init.cpp:315`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L315) | first stage 主体：建 dev/proc/sys/selinuxfs、读 cmdline、加载模块、first stage mount |
| `execv` | [`system/core/init/first_stage_init.cpp:552`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L552) | first stage → selinux_setup 的交棒点（指令在 `:546-552`） |
| `SetupSelinux` | [`system/core/init/selinux.cpp:775`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L775) | selinux_setup 入口，加载 policy 后切 enforcing 再 exec second stage |
| `ReadPolicy` | [`system/core/init/selinux.cpp:483`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L483) | split/monolithic 二选一读入 policy；`OpenSplitPolicy` 在 `:313`、`IsSplitPolicyDevice` 在 `:285` |
| `LoadSelinuxPolicy` | [`system/core/init/selinux.cpp:706`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L706) | `security_load_policy` 把 policy 灌进内核 |
| `SelinuxSetEnforcement` | [`system/core/init/selinux.cpp:497`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L497) | **permissive→enforcing 切换点**；被 `SetupSelinux` 在 `:794` 调用，`security_setenforce` 在 `:501` |
| `IsEnforcing` | [`system/core/init/selinux.cpp:107`](../../../../../AOSP/aosp/system/core/init/selinux.cpp#L107) | 决定期望的 enforcing 状态；`StatusFromProperty` 在 `:96` 读 `androidboot.selinux` |
| `SecondStageMain` | [`system/core/init/init.cpp:930`](../../../../../AOSP/aosp/system/core/init/init.cpp#L930) | second stage 主体：属性、epoll、解析 rc、排队、主循环 |
| `PropertyInit` | [`system/core/init/init.cpp:990`](../../../../../AOSP/aosp/system/core/init/init.cpp#L990) | 建属性区，`androidboot.*`→`ro.boot.*`，读各分区 build.prop（实现 [`property_service.cpp:1380`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1380)） |
| `StartPropertyService` | [`system/core/init/init.cpp:1019`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1019) | 建 `property_service`(0666) 与 `property_service_for_system`(0660)（实现 [`property_service.cpp:1525`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1525)） |
| `LoadBootScripts` | [`system/core/init/init.cpp:337`](../../../../../AOSP/aosp/system/core/init/init.cpp#L337) | 解析 `init.rc` 及 `/system/etc/init`、`/vendor/etc/init` 等（调用在 `:1048`） |
| `QueueEventTrigger` | [`system/core/init/init.cpp:1069`](../../../../../AOSP/aosp/system/core/init/init.cpp#L1069) | 压入 early-init；`init` 在 `:1088`、`late-init` 在 `:1095`（charger 改走 `:1093`） |
| `ExecuteOneCommand` | [`system/core/init/action_manager.cpp:67`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L67) | 主循环每次推进一步；`:88-92` 打 `processing action (...)` |
| `QueueEventTrigger` | [`system/core/init/action_manager.cpp:43`](../../../../../AOSP/aosp/system/core/init/action_manager.cpp#L43) | 事件入 FIFO 队列，不立即执行 |
| `service` | [`system/core/rootdir/init.zygote64.rc:1`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L1) | 64 位主 zygote 的完整 argv 与属性（`class main`、`priority -20`、`user root`） |
| `socket` | [`system/core/rootdir/init.zygote64.rc:6`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64.rc#L6) | 声明 `/dev/socket/zygote` 类型/权限/属主；`usap_pool_primary` 在 `:7` |
| `service` | [`system/core/rootdir/init.zygote64_32.rc:3`](../../../../../AOSP/aosp/system/core/rootdir/init.zygote64_32.rc#L3) | 32 位副 zygote，多 `--enable-lazy-preload`、少 `--start-system-server` |
| `import` | [`system/core/rootdir/init.rc:12`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L12) | `import ... init.${ro.zygote}.rc`，用 `ro.zygote` 选 zygote rc（展开逻辑 [`import_parser.cpp:32`](../../../../../AOSP/aosp/system/core/init/import_parser.cpp#L32)） |
| `on` | [`system/core/rootdir/init.rc:101`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L101) | `on init` 段起始：`sysclktz`、熵池、binderfs、`start logd/lmkd/servicemanager` |
| `mount` | [`system/core/rootdir/init.rc:260`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L260) | `mount binder binder /dev/binderfs stats=global`；symlink 在 `:266-268`、`chmod 0666` 在 `:270-272` |
| `start` | [`system/core/rootdir/init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) | `start servicemanager`（服务定义 [`frameworks/native/cmds/servicemanager/servicemanager.rc:1`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/servicemanager.rc#L1)） |
| `on` | [`system/core/rootdir/init.rc:533`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L533) | `on late-init` 段起始；9 条 `trigger` 在 `:534-564` |
| `class_start` | [`system/core/rootdir/init.rc:655`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L655) | `class_start early_hal`，FBE 解锁前必需的 HAL（late-fs 阶段） |
| `on` | [`system/core/rootdir/init.rc:683`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L683) | `on post-fs-data` 段起始：installkey、load_persist_props、restart apexd |
| `load_persist_props` | [`system/core/rootdir/init.rc:744`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L744) | 从 `/data/property` 读持久属性（实现 [`builtins.cpp:1081`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L1081)） |
| `wait_for_prop` | [`system/core/rootdir/init.rc:1021`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1021) | `wait_for_prop apexd.status activated`，zygote 起前的硬性等待 |
| `on` | [`system/core/rootdir/init.rc:1081`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1081) | `on zygote-start` 段起始；`:1082` 等 odsign、`:1087`/`:1088` `start zygote` / `zygote_secondary` |
| `start` | [`system/core/rootdir/init.rc:1087`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1087) | `start zygote`，zygote 真正的第一推手 |
| `class_start` | [`system/core/rootdir/init.rc:1204`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1204) | `on boot` 里 `class_start hal`；`class_start core` 在 `:1206` |
| `on` | [`system/core/rootdir/init.rc:1208`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L1208) | `on nonencrypted` 段起始；`:1209` `class_start main`、`:1210` `class_start late_start` |
| `do_class_start` | [`system/core/init/builtins.cpp:166`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L166) | 遍历 service 表，对匹配 class 的调 `StartIfNotDisabled`（[`service.cpp:842`](../../../../../AOSP/aosp/system/core/init/service.cpp#L842)） |
| `queue_fs_event` | [`system/core/init/builtins.cpp:578`](../../../../../AOSP/aosp/system/core/init/builtins.cpp#L578) | 按 `fs_mgr_mount_all` 返回码入队 `nonencrypted`（`:581`、`:599`） |
| `Service::Start` | [`system/core/init/service.cpp:571`](../../../../../AOSP/aosp/system/core/init/service.cpp#L571) | 查重（`:593-604`）→ 算 context（`:625-634`）→ 建 socket（`:646-652`）→ fork（`:666`） |
| `ComputeContextFromExecutable` | [`system/core/init/service.cpp:78`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78) | 推导服务进程 SELinux 域；`:101-109` 报 domain transition 配置错误 |
| `CreateSocket` | [`system/core/init/util.cpp:94`](../../../../../AOSP/aosp/system/core/init/util.cpp#L94) | 建 `/dev/socket/<name>`：`setsockcreatecon`(:97)→`bind`(:130)→`lchown`(:144)→`fchmodat`(:147)→可选 `listen`(:150) |
| `ParseSocket` | [`system/core/init/service_parser.cpp:428`](../../../../../AOSP/aosp/system/core/init/service_parser.cpp#L428) | 解析 `socket <name> <type> <perm> <uid> <gid> <context>`，perm 按八进制（`:452`） |
| `Publish` | [`system/core/init/service_utils.cpp:150`](../../../../../AOSP/aosp/system/core/init/service_utils.cpp#L150) | 清 `FD_CLOEXEC`（`:159-163`）并 `setenv("ANDROID_SOCKET_<name>", fd)`（`:165-166`） |
| `main` | [`frameworks/base/cmds/app_process/app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) | **H-INIT-TO-ZYGOTE 的下游起点** |
| `start` | [`frameworks/base/cmds/app_process/app_main.cpp:336`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L336) | `runtime.start("...ZygoteInit", args, zygote)`，zygote 模式最终跳转（`:335` 判标志） |
| `Define` | [`art/runtime/parsed_options.cc:143`](../../../../../AOSP/aosp/art/runtime/parsed_options.cc#L143) | `.Define("-Xzygote").WithHelp("Start as zygote").IntoKey(M::Zygote)` |
| `SOCKET_NAME_ARG` | [`frameworks/base/core/java/com/android/internal/os/ZygoteInit.java:104`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteInit.java#L104) | `"--socket-name="` 常量；实际取值在 `:801-802` |
| `createManagedSocketFromInitSocket` | [`frameworks/base/core/java/com/android/internal/os/Zygote.java:1138`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/Zygote.java#L1138) | 从 `ANDROID_SOCKET_zygote` 取 fd 号包成 `LocalServerSocket`（前缀 `:272`） |
| `ZygoteServer` | [`frameworks/base/core/java/com/android/internal/os/ZygoteServer.java:152`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/ZygoteServer.java#L152) | 主/副 zygote 分别取 primary/secondary socket（`:155-162`） |
| `main` | [`frameworks/native/cmds/servicemanager/main.cpp:126`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L126) | `becomeContextManager`（`:149`）后置 `servicemanager.ready=true`（`:159`） |
| `defaultServiceManager` | [`frameworks/native/libs/binder/IServiceManager.cpp:147`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L147) | 函数定义；其内 `:154-156` 死等 `servicemanager.ready == true`，是 servicemanager 必须先于 zygote 的硬编码证据 |
| `zygote_socket` | `system/sepolicy/private/file_contexts:197` | `/dev/socket/zygote` 的 label；`zygote_secondary` 在 `:198`、`usap_pool_*` 在 `:199-200` |
| `zygote_exec` | `system/sepolicy/private/file_contexts:274` | `app_process64` 的 exec label（32 位在 `:273`） |
| `init_daemon_domain` | `system/sepolicy/private/zygote.te:5` | init 域到 zygote 域的迁移规则 |
| `ProcessKernelCmdline` | [`system/core/init/property_service.cpp:1363`](../../../../../AOSP/aosp/system/core/init/property_service.cpp#L1363) | cmdline 的 `androidboot.*`→`ro.boot.*`；`ProcessKernelDt` 在 `:1335`、`ProcessBootconfig` 在 `:1372` |
| `GetAndroidDtDir` | [`system/core/fs_mgr/libfstab/boot_config.cpp:31`](../../../../../AOSP/aosp/system/core/fs_mgr/libfstab/boot_config.cpp#L31) | dtb 读取根；默认 `/proc/device-tree/firmware/android/` 在 `:44` |
| `RecordStageBoottimes` | [`system/core/init/init.cpp:859`](../../../../../AOSP/aosp/system/core/init/init.cpp#L859) | 产出 `ro.boottime.init.*`（调用在 `:1022`） |
| `kColdBootDoneProp` | [`system/core/init/util.h:43`](../../../../../AOSP/aosp/system/core/init/util.h#L43) | ueventd 冷启动完成信号（写入 [`ueventd.cpp:295`](../../../../../AOSP/aosp/system/core/init/ueventd.cpp#L295)，等待 [`init.cpp:630`](../../../../../AOSP/aosp/system/core/init/init.cpp#L630)） |
