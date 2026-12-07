# AOSP 运行时全链路总览（00-overview）

> 把 7 条流程串成一条完整链路。每节细节请点对应文档。
> 版本 `android-14.0.0_r75` / `barbet`（Pixel 5a）

---

## 一、系统级全景时序

下面这张图从「编译产物烧进设备」一直画到「用户点击图标、界面出现、可响应触摸」，覆盖全部 7 条流程。

![00-overview 流程图 1](./images/00-overview-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant PC as 开发机
    participant BL as Bootloader
    participant K as Kernel
    participant INIT as init (PID 1)
    participant SM as servicemanager
    participant ZY as zygote
    participant SS as system_server
    participant APP as 应用进程
    participant SF as SurfaceFlinger
    participant HWC as HWC/屏幕

    Note over PC: FLOW-07 构建
    PC->>PC: buildPixel5a.sh → lunch → soong+kati → ninja
    PC->>PC: 产出 boot/system/vendor/product 等镜像
    PC->>BL: installImage.sh → fastboot flashall -w

    Note over BL,HWC: FLOW-01 启动
    BL->>K: 加载 boot.img (kernel + ramdisk)
    K->>INIT: 以 PID 1 执行 /init
    INIT->>INIT: first_stage → selinux_setup → second_stage（三次 exec）
    INIT->>INIT: 解析 init.rc，early-init → init → late-init
    INIT->>SM: start servicemanager (init.rc:487)
    SM-->>SM: 设置 servicemanager.ready=true
    INIT->>ZY: start zygote (init.rc:1087)，传 ANDROID_SOCKET_zygote

    Note over ZY,SS: FLOW-02 zygote
    ZY->>ZY: AndroidRuntime::start → 创建 ART VM + 预加载
    ZY->>ZY: ZygoteInit.main → forkSystemServer
    ZY->>SS: fork 出 system_server
    SS->>SS: SystemServer.main → 启动 AMS/ATMS/WMS 等百余服务
    SS->>SF: 启动 SurfaceFlinger

    Note over APP,SS: FLOW-03 Activity 启动
    APP->>SS: startActivity（Binder → ATMS）
    SS->>SS: ActivityStarter.execute → startSpecificActivity
    alt 目标进程未启动（冷启动）
        SS->>ZY: 经 ZygoteProcess 发 fork 请求
        ZY->>APP: fork 子进程 → SpecializeCommon → ActivityThread.main
        APP->>SS: attachApplication（Binder）
        SS->>APP: 补发 ClientTransaction
    else 已启动（热/温启动）
        SS->>APP: 直接下发 ClientTransaction
    end
    APP->>APP: TransactionExecutor → onCreate/onStart/onResume

    Note over APP,HWC: FLOW-05 渲染
    APP->>APP: onResume 内 addView → ViewRootImpl.setView
    APP->>SS: relayout（Binder → WMS）
    HWC->>SF: 硬件 vsync
    SF->>APP: EventThread 经 BitTube 送 vsync
    APP->>APP: Choreographer.doFrame → performTraversals
    APP->>APP: UI 线程录 DisplayList → RenderThread 绘制
    APP->>SF: queueBuffer（BLAST 下进程内，非 Binder）
    SF->>SF: commit（latch buffer）→ composite（HWC 或 GPU）
    SF->>HWC: present
    HWC->>HWC: 下一 vsync 扫描上屏

    Note over APP,HWC: FLOW-06 输入
    HWC->>APP: （此时窗口可见可交互）
    APP->>APP: InputReader → InputDispatcher → socketpair → ViewRootImpl
    APP->>APP: Choreographer CALLBACK_INPUT 处理
    APP->>APP: 处理完回 ack（超 5s 判 ANR）
```

</details>

---

## 二、七个阶段的关键数字

| 阶段 | 关键数字 | 出处 |
| --- | --- | --- |
| 构建 | ccache 上限 100G；`-j$(nproc)`；产物 ~10G | 07 |
| init | **三次 exec**（first → selinux_setup → second）；PID 1 | 01 |
| zygote | 单次 VM 创建（`JNI_CreateJavaVM`）；fork 后 COW | 02 |
| 进程 | `SpecializeCommon` 34 步特化；seccomp 必须在丢 CAP_SYS_ADMIN 前 | 02 |
| Binder | 每进程 **1MB** 事务缓冲（全并发共享）；system_server 31 线程 | 04 |
| 渲染 | 三缓冲 = `1+2+0`；phase offset 错开 app 与 SF | 05 |
| 输入 | ANR = `5000ms × ro.hw_timeout_multiplier` | 06 |

---

## 三、三条贯穿全局的机制

### 3.1 进程模型：为什么只有 zygote 能 fork

```
init ──fork/exec──▶ zygote（单线程，VM 已就绪，boot class 已预加载）
                      │
                      ├──fork──▶ system_server（特殊：不走 multipleForksOK）
                      └──fork──▶ 应用进程 × N（共享 COW 的 boot class 与 VM）
```

**关键点**：fork 的前提是父进程**单线程**。`ForkCommon` 在 fork 前做 `mallopt(M_PURGE_ALL)`、ART 侧 `Heap::PreZygoteFork` 先 GC+Trim、`Jit::PreZygoteFork` 直接删掉 JIT 线程池，fork 后再重建。这就是为什么**应用进程内再 fork 是危险的**（CustomPrivApp 的验证价值正在于此）：它没走这套前置动作，子进程会继承其他线程的锁状态。

→ 详见 [02-zygote-process.md](./02-zygote-process.md) §3.8、§6

### 3.2 IPC 模型：谁在跨进程

| 通道 | 用于 | 是否 Binder |
| --- | --- | --- |
| Binder | 绝大多数系统服务调用（AMS/ATMS/WMS/PMS…） | 是 |
| socketpair | **输入事件**（fd 经 Binder 传，事件本体走 socket） | 否 |
| BitTube | **vsync 事件**（同样 fd 经 Binder 传） | 否 |
| 共享内存（BufferQueue） | **图形 buffer**（BLAST 下 dequeue/queue 在进程内完成） | 否 |

**这是排查性能问题最容易踩的坑**：把输入/渲染的每一次数据传递都当成 Binder 热点。实际上 Binder 只负责**控制面**（建连接、传 fd），数据面走的是 socketpair / BitTube / 共享内存。

→ 详见 [04-binder-ipc.md](./04-binder-ipc.md) §6.4、[05-display-render.md](./05-display-render.md) §6.3

### 3.3 时间基准：vsync 是唯一节拍器

```
HWC 硬件 vsync
   └─▶ SurfaceFlinger（VSyncDispatch 预测 + 唤醒）
          ├─▶ app EventThread ──BitTube──▶ Choreographer（UI 线程）
          └─▶ SF 自己（commit + composite）
```

应用与 SF 在同一 vsync 周期内被安排在**两个不同的唤醒点**（phase offset），使「app 画第 N 帧」与「SF 合成第 N-1 帧」重叠——这就是 pipelining，也是三缓冲存在的理由。掉帧的本质是「错过当前 vsync 的 deadline」。

→ 详见 [05-display-render.md](./05-display-render.md) §3.1、§3.8

---

## 四、按场景串联：一次「点击图标」

这是最完整的端到端路径，横跨 FLOW-01 之后的所有流程：

| 步 | 发生什么 | 在哪 | 文档 |
| ---: | --- | --- | --- |
| 1 | Launcher 调用 `startActivity` | app 进程 | 03 §3.1 |
| 2 | Binder 进入 system_server 的 ATMS | system_server | 03 §3.4 / 04 §3.3 |
| 3 | `ActivityStarter.execute` 做权限与 Intent 判定 | system_server | 03 §3.5 |
| 4 | `startSpecificActivity` 分叉：目标进程不存在 | system_server | 03 §3.6 |
| 5 | 经 `ZygoteProcess` 向 zygote 发 fork 请求 | system_server → zygote | 02 §3.4 |
| 6 | zygote `fork()` + `SpecializeCommon` 特化 | zygote | 02 §3.5-3.6 |
| 7 | 子进程 `ActivityThread.main` → `attach()` | 新进程 | 02 §3.7 |
| 8 | `attachApplication` 交给 AMS，补发 launch | 新进程 → system_server | 03 §3.15 |
| 9 | `TransactionExecutor` 执行 `onCreate/onStart/onResume` | 新进程 | 03 §3.10-3.11 |
| 10 | `onResume` 内 `addView` → `ViewRootImpl.setView` | 新进程 | 03 §3.12 |
| 11 | `relayout` 拿到 Surface | 新进程 ↔ WMS | 03 §3.12 |
| 12 | 首个 vsync → `performTraversals` measure/layout/draw | 新进程 | 05 §3.3 |
| 13 | RenderThread 出队/绘制/入队 buffer | 新进程 | 05 §3.5-3.6 |
| 14 | SF commit + composite + present | SF | 05 §3.7 |
| 15 | HWC 扫描上屏，`onWindowsDrawn` 回执 | 硬件 | 03 §3.12 |
| 16 | 窗口可接收输入，等待下一次触摸 | 系统 | 06 §3.10 |

---

## 五、三张速查表

### 5.1 进程与线程

| 进程 | 关键线程 | 职责 |
| --- | --- | --- |
| init (PID 1) | 主循环 | 解析 rc、管理 service、property |
| servicemanager | 单线程 looper（**0 个 binder 线程**） | 服务注册表 |
| zygote | 主线程跑 `runSelectLoop` | accept fork 请求 |
| system_server | 主线程 + **31 个 binder 线程** | AMS/ATMS/WMS 等 |
| SurfaceFlinger | SF 主线程 / EventThread×2 / RenderEngine | 合成与 vsync 分发 |
| 应用进程 | main(UI) / RenderThread / InputDispatcher 对端 | 业务 + 绘制 |
| inputflinger | InputReader / InputDispatcher | 输入读取与派发 |

### 5.2 关键数据结构对照

| 概念 | Java 侧 | native 侧 |
| --- | --- | --- |
| 进程 | `ProcessRecord` / `WindowProcessController` | — |
| Activity | `ActivityRecord` / `ActivityClientRecord` | — |
| 窗口 | `WindowState` | `SurfaceControl` |
| 绘制缓冲 | — | `BufferQueue` / `GraphicBuffer` |
| Binder 代理 | `BinderProxy` / `IInterface` | `BpBinder` / `BBinder` |
| 输入通道 | `InputChannel` | `InputChannel` + socketpair fd |

### 5.3 一张表定位「慢在哪」

| 现象 | 首先怀疑 | 看哪 |
| --- | --- | --- |
| 点图标后长时间黑屏 | 进程 fork 或 Activity 启动 | 02 §3.5、03 §3.14 |
| 界面出来了但滑动卡 | 掉帧 | 05 §3.8、05 §5 |
| 点击无响应、ANR | 输入超时 / 主线程阻塞 | 06 §3.8 |
| Binder 调用超时 | 事务缓冲耗尽 / 服务端慢 | 04 §3.7 |
| 改代码不生效 | 构建产物没更新 | 07 §3.9、07 §3.11 |

---

## 六、各文档的 open_questions 索引

全部 36 条未决问题的分布与性质（**均为「本树查不到」而非「没查」**）：

| 文档 | 条数 | 主要性质 |
| --- | ---: | --- |
| 01 | 5 | 设备相关（gs101 配置、cmdline 实际值） |
| 02 | 6 | USAP 是否启用需实机验证 |
| 03 | 4 | 部分定时器在 barbet 上的实际配置 |
| 04 | 7 | 内核 binder.c 不在本树，仅符号级佐证 |
| 05 | 5 | vendor HWC 决策、phase offset 实测值 |
| 06 | 4 | feature flag 默认值 |
| 07 | 5 | 特定镜像的可复现性 |

详细内容见 [_audit.md](./_audit.md) 及各文档 front-matter 的 `open_questions` 字段。

---

## 七、文档质量声明

- **485 条锚点全部经机械校验**（读该行、比对符号名），0 失败
- **18 条跨流程 handoff 双向一致**，0 断链
- 所有 `file:line` 均相对 `/home/edwin/AOSP/aosp`
- 校验脚本 [verify_anchors.py](./verify_anchors.py) 可随时重跑复验

**已知局限**：锚点校验只验证「该行确实有这个名字」，不能验证「文档对该代码的解读是否正确」。解读的准确性依赖各 Agent 的分析与总控的人工复核。本树不含内核源码，涉及内核侧的结论已在 FLOW-04 明确标注为符号级佐证。
