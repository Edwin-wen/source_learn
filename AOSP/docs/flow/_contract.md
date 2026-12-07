# 流程梳理契约（_contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 源码根：`/home/edwin/AOSP/aosp`
> 版本：`android-14.0.0_r75` / `aosp_barbet` / `AP2A.240805.005.S4` / SDK 34

---

## 一、7 条流程与边界

| ID | Agent | 文档 | scope_in | scope_out |
| --- | --- | --- | --- | --- |
| FLOW-01 | `flow-boot` | `01-boot-init.md` | 上电、bootloader 交棒 kernel、init 三阶段、init.rc 解析、zygote 服务定义、SELinux policy 加载 | fork 子进程细节、Activity 启动 |
| FLOW-02 | `flow-zygote` | `02-zygote-process.md` | app_process 入口、AndroidRuntime::start、ZygoteInit、socket 请求协议、forkAndSpecialize、SpecializeCommon、RuntimeInit、ActivityThread.main 之前 | init 阶段细节、Activity 生命周期 |
| FLOW-03 | `flow-activity` | `03-activity-launch.md` | startActivity → ATMS → ActivityStarter → 进程拉起调用 → ClientTransaction → 生命周期回调 → relayout | 绘制内部实现、输入分发 |
| FLOW-04 | `flow-binder` | `04-binder-ipc.md` | servicemanager、addService/getService、transact 全路径、一次拷贝、线程池、oneway、死亡通知 | 具体业务接口语义 |
| FLOW-05 | `flow-render` | `05-display-render.md` | vsync 分发、Choreographer、performTraversals、RenderThread、CanvasContext::draw、BufferQueue、SurfaceFlinger commit/composite、HWC 选择 | 输入事件、窗口管理策略 |
| FLOW-06 | `flow-input` | `06-input.md` | /dev/input 读取、InputReader 加工、InputDispatcher 派发、跨进程 fd、ViewRootImpl 侧接收、ANR 输入超时 | 渲染管线、窗口可见性策略 |
| FLOW-07 | `flow-build` | `07-build-image.md` | envsetup/lunch、Soong+Kati 生成 ninja、ninja 执行、镜像打包（boot/system/vendor/product/super）、fastboot flashall 烧录 | 运行时行为、init 之后 |

---

## 二、冻结的跨流程接口锚点（anchor_id）

> **任何 Agent 只能使用下列 8 个 anchor_id，不得自创。**

| anchor_id | 上游 | 下游 | from（上游产出什么） | to（下游从哪接） |
| --- | --- | --- | --- | --- |
| `H-BUILD-TO-BOOT` | FLOW-07 | FLOW-01 | `fastboot flashall` 写入各分区镜像，`reboot` 后 bootloader 跳转 kernel | init 作为 PID 1 被 kernel 拉起 |
| `H-INIT-TO-ZYGOTE` | FLOW-01 | FLOW-02 | init 解析 init.rc 中 `service zygote`，fork + exec `app_process` | `app_process` 的 `main()` 开始执行 |
| `H-ZYGOTE-TO-APP` | FLOW-02 | FLOW-03 | zygote fork 完成，子进程经 RuntimeInit→ActivityThread.main，Binder 线程池就绪 | `ActivityManagerService.attachApplicationLocked` 收到 `attachApplication` |
| `H-APP-TO-BINDER` | FLOW-02 | FLOW-04 | 应用进程首次调用 `Process.getServiceManager`/获取系统服务 | `servicemanager` 收到 `getService` 请求 |
| `H-BINDER-USED-BY-ACTIVITY` | FLOW-04 | FLOW-03 | Binder 事务机制（双向：AMS↔App 的 IApplicationThread / IActivityManager） | Activity 启动中所有跨进程调用 |
| `H-BINDER-USED-BY-RENDER` | FLOW-04 | FLOW-05 | Binder 事务机制（App↔SF 的 vsync 请求、BufferQueue 的 IGraphicBufferProducer） | 渲染链路中所有跨进程调用 |
| `H-ACTIVITY-TO-RENDER` | FLOW-03 | FLOW-05 | `onResume` 完成、`relayout` 完成窗口布局，ViewRootImpl 就绪 | `ViewRootImpl.setView` → `scheduleTraversals` → 首帧 traversal |
| `H-RENDER-TO-INPUT` | FLOW-05 | FLOW-06 | 窗口可见且 BufferQueue 有已提交帧，窗口可接收输入 | InputDispatcher 将该窗口纳入触摸目标查找 |
| `H-INIT-TO-BINDER` | FLOW-01 | FLOW-04 | init 创建 binder 设备节点/挂载 binderfs、拉起 `servicemanager` 并等待其 `ready` | `defaultServiceManager()` 拿到 servicemanager 句柄 |

> **契约修订记录**
> - v1.1（flow-boot 反馈后补充）：新增 `H-INIT-TO-BINDER`。原因：init 与 binder 之间
>   存在硬依赖（binderfs 挂载、servicemanager 必须先于 zygote 就绪），原契约无对应锚点，
>   FLOW-01 只能写成散文。经核实该依赖真实存在，予以补入。
>   已完成的 FLOW-01 无需返工；FLOW-04 若已写完，在「6. 与其他流程的衔接」中
>   以 `H-INIT-TO-BINDER` 标注即可。

---

## 三、文档 front-matter 契约（强制）

每份文档**第一行**起必须是 YAML front-matter，字段一个都不能少：

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号名 @ 相对路径:行号"
exit_anchor:  "符号名 @ 相对路径:行号"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "..."
  - peer: FLOW-0Z
    direction: in
    anchor_id: "H-YYY"
    from: "..."
    to:   "..."

open_questions: ["..."]         # 未查实的写这里，不要猜
---
```

### 各流程必填的 handoff

| 文档 | 必须包含的 handoff（direction） |
| --- | --- |
| FLOW-01 | `H-BUILD-TO-BOOT`(in)、`H-INIT-TO-ZYGOTE`(out) |
| FLOW-02 | `H-INIT-TO-ZYGOTE`(in)、`H-ZYGOTE-TO-APP`(out)、`H-APP-TO-BINDER`(out) |
| FLOW-03 | `H-ZYGOTE-TO-APP`(in)、`H-ACTIVITY-TO-RENDER`(out)、`H-BINDER-USED-BY-ACTIVITY`(in) |
| FLOW-04 | `H-APP-TO-BINDER`(in)、`H-BINDER-USED-BY-ACTIVITY`(out)、`H-BINDER-USED-BY-RENDER`(out) |
| FLOW-05 | `H-ACTIVITY-TO-RENDER`(in)、`H-RENDER-TO-INPUT`(out)、`H-BINDER-USED-BY-RENDER`(in) |
| FLOW-06 | `H-RENDER-TO-INPUT`(in) |
| FLOW-07 | `H-BUILD-TO-BOOT`(out) |
| （补充）FLOW-04 | 若与 init 阶段有实质衔接，标注 `H-INIT-TO-BINDER`(in) |

> **双向校验规则**：若 A 声明 `peer: B, direction: out, anchor_id: X`，
> 则 B 必须声明 `peer: A, direction: in, anchor_id: X`（必须是同一个 X）。

---

## 四、正文结构契约

每份文档正文固定 7 节（编号与标题不得改）：

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / 线程模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- 第 2 节必须是 ```mermaid 代码块
- 第 3 节每一步必须含：做什么 / 关键代码 `file:line` / 为什么这样设计
- 第 6 节必须逐一呼应 front-matter 里声明的每个 handoff
- 第 7 节是表格：`| 符号 | 文件:行号 | 作用 |`

**深度要求：正文 300–550 行**（详细版）。

---

## 五、绝对纪律

1. **每条结论必须带 `file:line`**，路径一律相对 `/home/edwin/AOSP/aosp`
2. **禁止编造行号**：总控会用脚本逐条校验，对不上的一律打回
3. **禁止整文件读长文件**：先 `grep` 定位符号，再 `read` 该行 ±60 行
   - 已知长文件：`ActivityManagerService.java`(20876)、`ViewRootImpl.java`(12619)、
     `SurfaceFlinger.cpp`(10304)、`ActivityThread.java`(8692)、`Makefile`(7728)、
     `InputDispatcher.cpp`(7074)、`Task.java`(6856)、`ProcessList.java`(5824)
4. **禁止修改任何源码**，只写自己那一份文档
5. **禁止 `repo sync` / 编译 / 烧录**
6. **禁止引用网上资料**：本树是 `android-14.0.0_r75`，与其他版本差异大，一律以本树代码为准
7. **查不到就写进 `open_questions`**，不要用"通常""一般来说"蒙混

---

## 六、产出位置

```
/home/edwin/AOSP/aosp/docs/flow/
├── _contract.md          ← 本文件（已冻结）
├── INDEX.md              ← 总控生成
├── 00-overview.md        ← 总控生成
├── _audit.md             ← 总控生成（锚点校验报告）
├── 01-boot-init.md
├── 02-zygote-process.md
├── 03-activity-launch.md
├── 04-binder-ipc.md
├── 04k1-binder-kernel-arch.md      ← 内核侧（3 份）
├── 04k2-binder-transaction.md
├── 04k3-binder-buffer.md
├── 05-display-render.md
├── 06-input.md
└── 07-build-image.md
```


---

## 七、内核源码约定（v1.2 补充）

FLOW-04 的内核侧分析依赖独立的 Linux 内核源码树（不在 AOSP 树内）。

### 7.1 源码位置与版本

| 项 | 值 |
| --- | --- |
| 本地路径 | `/home/edwin/AOSP/kernel-4.19` |
| 远程 | `https://android.googlesource.com/kernel/common` |
| 分支 | `deprecated/android-4.19-stable`（4.19.325） |
| 设备实际 | `4.19.294-g500b3a2059c1`（Qualcomm 下游，同一 4.19.y 线） |

> **注意**：barbet 用的是 **4.19**，不是 5.10。早期文档误写 5.10，已修正。
> 两者结构差异：4.19 的 `binder_proc` 等在 `binder.c` 内；5.10 移到了 `binder_internal.h`。

### 7.2 锚点路径约定

内核源码的锚点**必须**用 `kernel/` 前缀显式标记，以区别于 AOSP 树内的 `kernel/` 目录：

```
kernel/drivers/android/binder.c:503        ← 内核源码
kernel/drivers/android/binder_alloc.c:576  ← 内核源码
kernel/prebuilts/4.19/arm64/System.map     ← AOSP 树内（预编译产物）
```

校验脚本的 `resolve_path()` 会按前缀区分两者。

### 7.3 三份内核文档的分工

| 文档 | 内容 | 入口锚点 |
| --- | --- | --- |
| `04k1-binder-kernel-arch.md` | 数据结构、mmap、binderfs | `binder_init` |
| `04k2-binder-transaction.md` | 一次事务的完整调用链、一次拷贝落点 | `binder_ioctl` |
| `04k3-binder-buffer.md` | best-fit 分配、async 限制、线程池 | `binder_alloc_new_buf` |

**阅读顺序建议**：04k1 → 04k2 → 04k3（对象是什么 → 怎么跑 → 资源怎么管）。
