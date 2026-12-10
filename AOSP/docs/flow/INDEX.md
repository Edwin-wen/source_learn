# AOSP 运行时关键流程 · 总索引（INDEX）

> 源码根：`/home/edwin/AOSP/aosp`
> 版本：`android-14.0.0_r75` · 设备 `barbet`（Pixel 5a）· `AP2A.240805.005.S4` · SDK 34
> 产出时间：2026-12-02　编排方式：1 总控 + 7 流程 Agent 并行

---

## 一、七条流程一览

| ID | 流程 | 文档 | 入口锚点 | 出口锚点 | 上游 | 下游 | 状态 | 置信度 | 锚点 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| FLOW-01 | 启动与 init | [01-boot-init.md](./01-boot-init.md) | `FirstStageMain` [`first_stage_init.cpp:315`](../../../../../AOSP/aosp/system/core/init/first_stage_init.cpp#L315) | `main` [`app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) | — | 02 / 04 | done | high | 53 |
| FLOW-02 | zygote 与进程创建 | [02-zygote-process.md](./02-zygote-process.md) | `main` [`app_main.cpp:173`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L173) | `main` [`ActivityThread.java:8543`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/ActivityThread.java#L8543) | 01 | 03 / 04 | done | high | 79 |
| FLOW-03 | Activity 启动 | [03-activity-launch.md](./03-activity-launch.md) | `ActivityStarter.execute` [`ActivityStarter.java:715`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityStarter.java#L715) | `onWindowsDrawn` [`ActivityRecord.java:6946`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityRecord.java#L6946) | 02 / 04 | 05 | done | high | 85 |
| FLOW-04 | Binder IPC | [04-binder-ipc.md](./04-binder-ipc.md) | `defaultServiceManager` [`IServiceManager.cpp:147`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L147) | `execTransact` [`Binder.java:1425`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1425) | 01 / 02 | 03 / 05 | done | high | 74 |
| **FLOW-04K** | **Binder 内核（架构）** | [04k1-binder-kernel-arch.md](./04k1-binder-kernel-arch.md) | `binder_init` [`binder.c:6118`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L6118) | `binder_alloc_mmap_handler` [`binder_alloc.c:734`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L734) | — | 04K2 | done | high | 19 |
| **FLOW-04K2** | **Binder 内核（事务链）** | [04k2-binder-transaction.md](./04k2-binder-transaction.md) | `binder_ioctl` [`binder.c:4986`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4986) | `binder_thread_read` [`binder.c:4189`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4189) | 04K | — | done | high | 23 |
| **FLOW-04K3** | **Binder 内核（缓冲/线程池）** | [04k3-binder-buffer.md](./04k3-binder-buffer.md) | `binder_alloc_new_buf` [`binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) | `BR_SPAWN_LOOPER` [`binder.c:4537`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4537) | 04K2 | — | done | high | 22 |
| **FLOW-SE** | **SELinux 定域 + Perfetto** | [04k4-selinux-perfetto.md](./04k4-selinux-perfetto.md) | `ComputeContextFromExecutable` [`service.cpp:78`](../../../../../AOSP/aosp/system/core/init/service.cpp#L78) | `LayerDataSource::Initialize` [`LayerDataSource.cpp:27`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/Tracing/LayerDataSource.cpp#L27) | 01 / 02 | 05 | done | high | 35 |
| FLOW-05 | 显示与渲染 | [05-display-render.md](./05-display-render.md) | `doFrame` [`Choreographer.java:846`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/Choreographer.java#L846) | `SurfaceFlinger::composite` [`SurfaceFlinger.cpp:2659`](../../../../../AOSP/aosp/frameworks/native/services/surfaceflinger/SurfaceFlinger.cpp#L2659) | 03 / 04 | 06 | done | high | 74 |
| FLOW-06 | 输入子系统 | [06-input.md](./06-input.md) | `InputManager::InputManager` [`InputManager.cpp:128`](../../../../../AOSP/aosp/frameworks/native/services/inputflinger/InputManager.cpp#L128) | `onInputEvent` [`ViewRootImpl.java:9948`](../../../../../AOSP/aosp/frameworks/base/core/java/android/view/ViewRootImpl.java#L9948) | 05 | — | done | high | 47 |
| FLOW-07 | 构建与烧录 | [07-build-image.md](./07-build-image.md) | `make` 函数 [`envsetup.sh:1922`](../../../../../AOSP/aosp/build/envsetup.sh#L1922) | `fastboot flashall -w` [`installImage.sh:4`](../../../../../AOSP/aosp/installImage.sh#L4) | — | 01 | done | high | 73 |

**合计：1206 条锚点，机械校验 1206 通过 / 0 失败。**（其中 64 条来自内核源码 android-4.19-stable，35 条来自 libselinux）

---

## 一之二、研究 Android TV / 智能家居的入口

如果你的目标是 **TV 或智能家居**，先读 [00-tv-smarthome-map.md](./00-tv-smarthome-map.md)（源码研究地图，29 条锚点）。

要点：
- 本树**可直接编 ATV**：`lunch sdk_atv_x86` / `aosp_tv_arm64`（`device/google/atv/products/`）
- TV 服务全部由 **system feature 门控**（[`SystemServer.java:2529-2566`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L2529-L2566)），手机上没有
- 可研究代码约 **8 万行**：TIF 4697 + HDMI/CEC 28188 + TunerRM 3632 + 媒体框架 21609
- **Matter 完全不在本树**；Thread 只有 apex 空壳；能研究的是 OpenThread(620 文件) + CompanionDeviceManager

## 一之三、TV 服务层与连接层（6 份新增）

| ID | 文档 | 内容 | 行数 | 锚点 |
| --- | --- | --- | ---: | ---: |
| TIF-01 | [08-tv-input-framework.md](./08-tv-input-framework.md) | TIF 输入源管理：createSession、Session 生命周期、TvProvider、多用户 | 649 | 115 |
| TIF-02 | [09-tv-tuner-resource.md](./09-tv-tuner-resource.md) | Tuner 资源仲裁：五类资源、优先级模型、抢占、Handle 生成 | 636 | 99 |
| TIF-03 | [10-tv-playback-hdmi.md](./10-tv-playback-hdmi.md) | 播放链路：Tuner 数据流、HDMI sideband、CEC、HDCP | 648 | 140 |
| CONN-BLE | [11-ble-connectivity.md](./11-ble-connectivity.md) | BLE：双栈架构、GATT、MTU、CompanionDeviceManager | 530 | 84 |
| CONN-THREAD | [12-thread-openthread.md](./12-thread-openthread.md) | Thread：OpenThread 架构、入网流程、Mesh 路由、Border Router | 645 | 65 |
| CONN-UWB | [13-uwb-ranging.md](./13-uwb-ranging.md) | UWB：Mainline 模块、Ranging 会话、Controller/Controlee、FiRa | 550 | 72 |

**合计新增 3658 行 / 575 条锚点。** 契约见 [_contract-tv.md](./_contract-tv.md)。

> **重要更正**：Thread 实现在 `packages/modules/Connectivity/thread/`（103 文件），
> 不在 GMS。`packages/modules/ThreadNetwork/` 是空壳，README 已指向新位置。

## 二、流程衔接图

```
                    ┌──────────────┐
                    │  FLOW-07     │  构建与烧录
                    │ 构建→镜像     │
                    └──────┬───────┘
                           │ H-BUILD-TO-BOOT
                           ▼
                    ┌──────────────┐
                    │  FLOW-01     │  上电 → init → zygote 拉起
                    └──┬────────┬──┘
          H-INIT-TO-   │        │  H-INIT-TO-BINDER
          ZYGOTE       │        └──────────────┐
                       ▼                       ▼
                    ┌──────────────┐    ┌──────────────┐
                    │  FLOW-02     │    │  FLOW-04     │  Binder IPC
                    │  fork 建进程  │───▶│  跨进程通信   │
                    └──────┬───────┘H-APP│              │
                           │     -TO-BINDER└──┬───────┬──┘
              H-ZYGOTE-TO- │                  │       │
              APP          ▼                  │       │
                    ┌──────────────┐           │       │
                    │  FLOW-03     │◀──────────┘       │
                    │ Activity 启动 │ H-BINDER-USED-BY  │
                    └──────┬───────┘    -ACTIVITY       │
                           │                     H-BINDER-USED
             H-ACTIVITY-TO-│                     -BY-RENDER
             RENDER        ▼                          │
                    ┌──────────────┐◀─────────────────┘
                    │  FLOW-05     │  vsync → 绘制 → 合成
                    └──────┬───────┘
                           │ H-RENDER-TO-INPUT
                           ▼
                    ┌──────────────┐
                    │  FLOW-06     │  触摸 → 事件分发
                    └──────────────┘
```

主链路（冷启动点图标 → 界面出现）：

```
FLOW-07 烧录 → FLOW-01 init → FLOW-02 zygote fork
   → FLOW-03 Activity 启动 → FLOW-05 首帧绘制上屏
   → FLOW-06 可接收输入（此后点击又回到 FLOW-05）
```

---

## 三、8 条冻结接口锚点

| anchor_id | 上游 | 下游 | 语义 |
| --- | --- | --- | --- |
| `H-BUILD-TO-BOOT` | FLOW-07 | FLOW-01 | fastboot 写入分区后重启，init 作为 PID 1 被拉起 |
| `H-INIT-TO-ZYGOTE` | FLOW-01 | FLOW-02 | init 建 socket + fork/exec `app_process64` |
| `H-INIT-TO-BINDER` | FLOW-01 | FLOW-04 | init 挂载 binderfs、拉起 servicemanager 并等待 ready |
| `H-ZYGOTE-TO-APP` | FLOW-02 | FLOW-03 | fork 完成 → `attachApplication` 交给 AMS |
| `H-APP-TO-BINDER` | FLOW-02 | FLOW-04 | 应用进程首次取系统服务句柄 |
| `H-BINDER-USED-BY-ACTIVITY` | FLOW-04 | FLOW-03 | Activity 启动中的跨进程调用 |
| `H-BINDER-USED-BY-RENDER` | FLOW-04 | FLOW-05 | 渲染链路中的跨进程调用（**注意 BLAST 例外**） |
| `H-ACTIVITY-TO-RENDER` | FLOW-03 | FLOW-05 | onResume 完成 → 首帧 traversal |
| `H-RENDER-TO-INPUT` | FLOW-05 | FLOW-06 | 窗口可接收输入 |

> 9 条（含 `H-BINDER-USED-BY-ACTIVITY`/`H-BINDER-USED-BY-RENDER` 两条双向边）。
> 双向校验 18 条边全部一致，0 断链。

---

## 四、按场景阅读路径

| 我想搞清楚… | 读这些 |
| --- | --- |
| 手机开机到桌面出现，中间发生了什么 | 01 → 02 → 03 → 05 |
| 点图标后 5 秒才出界面，慢在哪 | 03 §3.14（超时清单）→ 05 §5（掉帧排查）→ 02 §3.5（fork 成本） |
| 我们自研的 CustomPrivApp 为什么能 fork 成功 | 02 §3.8 + §6（Q9 专项分析） |
| 为什么改了 init.rc 不生效 | 01 §3.4（action/trigger 顺序）→ 07 §3.7（镜像打包） |
| Binder 调用超时/TransactionTooLarge | 04 §3.6（1MB 全进程共享）→ 04 §5 |
| 界面滑动卡顿、掉帧 | 05 §3.6（BufferQueue）→ 05 §3.8（掉帧判定）→ 05 §5 |
| 点击没反应 / ANR | 06 §3.8（输入 ANR 判定）→ 03 §3.14（launch 超时） |
| 进程起不来、报 avc denied | 04k4 §3.3（定域）+ §5.4（avc 日志解读） |
| 抓 trace 看不到 SF 数据 | 04k4 §3.6（数据源注册机制） |
| 编译改了代码怎么验证生效 | 07 §3.1（lunch）→ 07 §3.9（增量）→ 07 §3.11（flashall） |
| 改完 BoardConfig 分区大小怎么重建 | 07 §3.7（super 分区）→ 07 §4（产物清单） |

---

## 五、跨文档一致的结论（已交叉核实）

这几条在多个文档中被独立提到，且结论一致，可信度最高：

1. **servicemanager 必须先于 zygote** —— [`IServiceManager.cpp:154`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L154) 死等 `servicemanager.ready`；[`init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) 早于 `:1087`。FLOW-01 §6.3 与 FLOW-04 §3.2 从两侧独立验证。
2. **`/dev/socket/zygote` 由 init 创建，zygote 只接收 fd** —— `ANDROID_SOCKET_zygote` 环境变量传递，zygote 从不 bind。FLOW-01 §3.9 与 FLOW-02 §3.3 一致。
3. **`startSpecificActivity` 是冷/热启动的唯一分叉点** —— [`ActivityTaskSupervisor.java:1073`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java#L1073)，判据 `wpc.hasThread()`。FLOW-02 §6 与 FLOW-03 §3.6 一致。
4. **输入事件不走 Binder，走 socketpair** —— 只有 fd 经 Binder 传递。FLOW-04 §6.4 与 FLOW-06 §3.6 一致。
5. **BLAST 下 dequeue/queue 不是 Binder 调用** —— [`BLASTBufferQueue.cpp:178`](../../../../../AOSP/aosp/frameworks/native/libs/gui/BLASTBufferQueue.cpp#L178) 注释「adapter is in the client process」。FLOW-05 §6.3 明确修正了 `H-BINDER-USED-BY-RENDER` 的适用范围。
6. **三缓冲不是固定值** —— `1+2+0=3`，由 SF 按刷新率反算（`calculateMaxAcquiredBufferCount`）。FLOW-05 §3.6。

---

## 六、被纠正的常见误解

| 流传的说法 | 本树实际情况 | 出处 |
| --- | --- | --- |
| 子进程在 `handleChildProc` 里 `_exit` | 本树没有，靠 `mIsForkChild` 控制流提前 return + `Looper.loop()` 阻塞 | FLOW-02 §3.6 |
| 一次 Binder 事务限 1MB | 是**每进程 1MB 且所有并发事务共享** | FLOW-04 §3.7 |
| `Binder.checkParcel` 的 800KB 检查会生效 | `CHECK_PARCEL_SIZE=false`，是死代码 | FLOW-04 §3.7 |
| 超时 trace 能在 `/data/anr/app_slow*` 找到 | `logAppTooSlow` 被 `if (true \|\| Build.IS_USER) return;` 短路，永不落盘 | FLOW-03 §3.14 |
| ANR 输入超时固定 5000ms | 是 `5000ms × ro.hw_timeout_multiplier`，且可被 WMS 覆盖 | FLOW-06 §3.8 |
| zygote 运行时是 permissive | policy 加载后即 enforcing，`-DALLOW_PERMISSIVE_SELINUX=0` 使 permissive 无效 | FLOW-01 §3.7 |
| barbet 会生成 `super.img` | `PRODUCT_BUILD_SUPER_PARTITION := false`，只有 `super_empty.img` | FLOW-07 §3.8 |
| `fastboot -w` 擦所有分区 | 只擦 `userdata`/`cache`/`metadata` 三个 | FLOW-07 §3.11 |

---

## 七、open_questions 汇总（共 36 条）

各文档的未决问题见 [_audit.md](./_audit.md) 与各文档 front-matter。主要分三类：

| 类型 | 说明 | 涉及 |
| --- | --- | --- |
| 设备相关，需实机 | HWC 合成策略、phase offset 实测值、USAP 是否启用、缓冲区上限 | 01/02/05 |
| 内核源码缺失 | `drivers/android/binder.c` 不在本树，只能做符号级佐证 | 04 |
| feature flag | 输入链路中间 listener 默认值、TfLite 预测器细节 | 06 |

**这些不是"没查"，是"本树查不到"**，已在各自文档明确标注，未用推测填充。

---

## 八、目录结构

```
docs/flow/
├── _contract.md          冻结的契约（流程边界 + 锚点定义 + 格式）
├── INDEX.md              本文件
├── 00-overview.md        全链路总览 + 系统级时序图
├── _audit.md             锚点机械校验报告
├── README-verify.md      校验工具用法说明
├── verify_mermaid.mjs    图表语法校验（Node）
├── package.json          校验工具依赖声明
├── _device-verification.md  实机验证报告
├── verify_anchors.py     校验脚本（可重跑）
├── 01-boot-init.md
├── 02-zygote-process.md
├── 03-activity-launch.md
├── 04-binder-ipc.md          用户态 Binder
├── 04k1-binder-kernel-arch.md     ┐
├── 04k2-binder-transaction.md     ├ 内核侧 Binder（3 份）
├── 04k3-binder-buffer.md          ┘
├── 04k4-selinux-perfetto.md   SELinux 定域 + Perfetto 数据源
├── 05-display-render.md
├── 06-input.md
└── 07-build-image.md
```

**复跑校验**：

```bash
python3 docs/flow/verify_anchors.py        # 锚点：[AOSP 源码根] 下运行
node docs/flow/verify_mermaid.mjs          # 图表：需先在 docs/flow 下 npm install
```

详见 [README-verify.md](./README-verify.md)。
