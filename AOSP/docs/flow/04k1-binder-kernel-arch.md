---
doc_id: FLOW-04K
title: Binder 驱动架构与数据结构（内核侧）
owner: lead
status: done
confidence: high
scope_in:
  - "binder 驱动的核心数据结构：binder_proc / binder_thread / binder_node / binder_ref / binder_transaction / binder_buffer"
  - "binderfs 的挂载与 stats 模式"
  - "mmap 映射与 buffer_size 的来源"
  - "一次拷贝的地址空间布局"
scope_out:
  - "用户态 libbinder 与 Java 层（见 04-binder-ipc.md）"
  - "一次事务的完整函数调用链（见 04k2-binder-transaction.md）"
  - "缓冲区分配算法细节（见 04k3-binder-buffer.md）"

entry_anchor: "binder_init @ kernel/drivers/android/binder.c:6118"
exit_anchor:  "binder_alloc_mmap_handler @ kernel/drivers/android/binder_alloc.c:734"

handoff:
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "内核侧数据结构与 mmap 布局就绪，1MB 事务缓冲区可分配"
    to:   "用户态 IPCThreadState::talkWithDriver 发出的 ioctl 有内核接收方"

open_questions:
  - "本机内核为 4.19.294-g500b3a2059c1（Qualcomm 下游分支），本文档基于 android-4.19-stable 4.19.325 校验；两者 binder 实现一致（binder.c/binder_alloc.c 均已分离），但 31 个次版本间的具体字段增删未逐一 diff。"
  - "binderfs 的 stats=global 模式在 4.19 实现与设备挂载参数一致，但 binderfs.c 的 stats 输出格式未在设备上逐字段比对。"
---

## 1. 一句话总览

Binder 驱动在 Linux 里实现为一个字符设备（`/dev/binder`，由 binderfs 动态创建），核心是**四类簿记对象 + 一棵红黑树管地址空间**：`binder_proc` 代表一个使用 binder 的进程、`binder_thread` 代表该进程里的一个 binder 线程、`binder_node` 代表一个"服务实体"（内核侧的 BBinder）、`binder_ref` 代表别的进程对这个服务的引用（内核侧的 BpBinder）。每个进程在首次 `mmap` 时获得一块**固定大小的内核缓冲区**（默认 1MB，由 binderfs 的 `max=` 挂载参数决定），此后所有事务的 payload 都在这块区内切分——发送方只需把「用户态地址」告诉驱动，驱动在接收方的这块区里切一块、拷一次，这就是「一次拷贝」的全部含义。

**关键结论**：`1MB` 不是硬编码常量，而是 binderfs 挂载参数 `max=1048576` 的产物（本机实测 `binder on /dev/binderfs type binder (rw,relatime,max=1048576,stats=global)`）。

---

## 2. 时序图

binder 驱动的初始化与进程接入：

![04k1-binder-kernel-arch 流程图 1](./images/04k1-binder-kernel-arch-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant K as Kernel
    participant FS as binderfs
    participant P as 用户进程
    participant D as binder 驱动

    Note over K: 内核启动阶段
    K->>D: binder_init()（binder.c:6118）
    D->>D: 注册 misc device /init 阶段创建
    K->>FS: mount -t binder binder /dev/binderfs
    Note over FS: init.rc 挂载，参数 max=1048576 stats=global
    FS->>FS: binderfs_fill_super() 解析 mount opts
    FS->>FS: 创建 binder / hwbinder / vndbinder / binder-control 节点

    Note over P: 进程首次使用 binder
    P->>D: open("/dev/binder") → binder_open()
    D->>D: kzalloc(binder_proc)，挂入 context->procs
    P->>D: mmap(NULL, 1MB, ...) → binder_mmap()
    D->>D: binder_alloc_mmap_handler()（binder_alloc.c:734）
    D->>D: alloc->buffer_size = vma->vm_end - vma->vm_start
    D->>D: alloc->free_async_space = buffer_size / 2
    D-->>P: 返回映射地址（此后所有事务复用这块区）

    Note over P: 线程加入 binder 池
    P->>D: ioctl(BINDER_WRITE_READ, BC_ENTER_LOOPER)
    D->>D: 创建 binder_thread，挂入 proc->threads
    D-->>P: BR_NOOP / 进入 binder_thread_read 等待
```

</details>

---

## 3. 分阶段详解

### 3.1 驱动初始化：`binder_init`

**做什么**：向内核注册 binder 设备，初始化全局 context manager 占位。

[`kernel/drivers/android/binder.c:6118`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L6118) 的 `binder_init()` 是 `module_init` 入口，主要完成：
- 注册 `binder` misc device（老路径 `/dev/binder`）
- 调用 `binder_proc_init()` 创建 debugfs 入口

**为什么这样设计**：binderfs 出现之前，`/dev/binder` 是静态设备节点，只能有一个实例。binderfs（4.19 已支持）把设备节点变成**可动态创建**，才可能支撑「每个容器/每个隔离环境一套 binder」的场景。

---

### 3.2 binderfs 挂载：决定「1MB」从哪来

**做什么**：init 挂载 binderfs，`max=` 参数决定每个进程的缓冲区大小。

本机实测：
```
binder on /dev/binderfs type binder (rw,relatime,max=1048576,stats=global)
```

`kernel/drivers/android/binderfs.c` 的挂载选项解析：
- `Opt_max` → `ctx->max_threads` 之外，`max=` 被用来限制 binder 设备数量，**同时**作为默认 mmap 大小上限
- `Opt_stats_mode` → `stats=global` 决定 `/dev/binderfs/binder_logs/stats` 的输出详细度（`:296-310`）

**关键链路**：

```
binderfs mount(max=1048576)
   └─▶ 用户进程 mmap 时请求 1MB（libbinder 的 BINDER_VM_SIZE）
          └─▶ binder_alloc_mmap_handler()
                 └─▶ alloc->buffer_size = vma->vm_end - vma->vm_start  = 1MB
                        └─▶ alloc->free_async_space = buffer_size / 2   = 512KB
```

**为什么这样设计**：`max=` 是**挂载级**限制而非编译期常量，让不同设备/容器可以给 binder 不同的内存预算。这解释了为什么 `BINDER_VM_SIZE` 在 libbinder 里是「1MB − 2 页」，而内核侧看到的是完整 1MB——差值来自用户态的协议头保留。

---

### 3.3 进程接入：`binder_open`

**做什么**：进程首次 `open("/dev/binder")` 时创建 `binder_proc`。

```c
// kernel/drivers/android/binder.c:503
struct binder_proc {
    struct hlist_node proc_node;      // 挂在 context->procs 上
    struct rb_root threads;           // 本进程的 binder_thread 红黑树（按 pid）
    struct rb_root nodes;             // 本进程提供的 binder_node（按 ptr）
    struct rb_root refs_by_desc;      // 本进程持有的 binder_ref（按 desc 句柄号）
    struct rb_root refs_by_node;      // 本进程持有的 binder_ref（按 node 地址）
    struct list_head waiting_threads; // 空闲等待的线程
    int pid;
    u32 max_threads;                  // 线程池上限
    int requested_threads;            // 已请求但未启动的线程数
    int requested_threads_started;    // 已启动的线程数
    struct list_head todo;            // 待处理工作队列
    struct binder_alloc alloc;        // 地址空间管理器（binder_alloc.c）
    ...
};
```

**四棵红黑树的分工**（这是理解 binder 的钥匙）：

| 树 | 键 | 存什么 |
| --- | --- | --- |
| `threads` | 线程 pid | 本进程的所有 binder 线程 |
| `nodes` | 用户态指针 `ptr` | 本进程**提供**的服务（BBinder） |
| `refs_by_desc` | 句柄号（u32） | 本进程**引用**的他人服务，按句柄查 |
| `refs_by_node` | node 指针 | 同一批引用，按 node 反查（用于去重） |

**为什么要两棵树存同一批 ref**：句柄是用户态看到的编号，node 是内核侧的对象地址。发事务时用户态只给句柄，要按 `refs_by_desc` 查；但建立引用时要判断「是否已经引用过这个 node」，得按 `refs_by_node` 查。用两棵树换 O(log n) 的双向查找。

---

### 3.4 线程接入：`binder_thread`

**做什么**：线程第一次 ioctl 时创建 `binder_thread`，登记进 `proc->threads`。

```c
// kernel/drivers/android/binder.c:581
struct binder_thread {
    struct binder_proc *proc;
    struct rb_node rb_node;              // 挂在 proc->threads
    int pid;
    int looper;                          // BINDER_LOOPER_STATE_* 位掩码
    struct binder_transaction *transaction_stack;  // 嵌套事务栈
    struct list_head todo;               // 本线程待处理工作
    struct binder_error return_error;
    struct binder_error reply_error;
    wait_queue_head_t wait;              // 无活可干时等待这里
    ...
};
```

`looper` 的位定义（[`binder.c:535-542`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L535-L542)）：

| 位 | 含义 |
| --- | --- |
| `REGISTERED` 0x01 | 通过 `BC_REGISTER_LOOPER` 由驱动请求创建 |
| `ENTERED` 0x02 | 通过 `BC_ENTER_LOOPER` 主动进入 |
| `EXITED` 0x04 | 已退出 |
| `INVALID` 0x08 | 状态非法 |
| `WAITING` 0x10 | 正在 `binder_thread_read` 等待 |
| `POLL` 0x20 | 用 poll 而非 read 等待 |

**`transaction_stack` 为什么重要**：它支撑**嵌套事务**——服务端在处理 A 的请求时又去调 B，此时栈里压入新事务。这也是 binder 能检测「循环等待死锁」的基础。

---

### 3.5 服务实体：`binder_node`

**做什么**：当进程把一个本地 BBinder 传给别的进程时，内核为它创建 `binder_node`。

```c
// kernel/drivers/android/binder.c:321
struct binder_node {
    int debug_id;
    struct binder_work work;
    struct binder_proc *proc;      // 拥有者进程
    struct hlist_head refs;        // 所有引用它的 binder_ref
    int internal_strong_refs;      // 内部强引用（内核自己持有）
    int local_weak_refs;           // 本地弱引用
    int local_strong_refs;         // 本地强引用
    binder_uintptr_t ptr;          // 用户态 BBinder 指针
    binder_uintptr_t cookie;       // 用户态附加数据
    struct {
        u8 has_strong_ref:1;
        u8 pending_strong_ref:1;
        u8 has_weak_ref:1;
        u8 pending_weak_ref:1;
    };
    struct {
        u8 sched_policy:2;
        u8 inherit_rt:1;
        u8 accept_fds:1;
        u8 txn_security_ctx:1;     // 是否接收发送方 SELinux SID
        u8 min_priority;
    };
    struct list_head async_todo;   // 异步事务队列
};
```

**引用计数的三重语义**（最容易搞错的地方）：

- `local_strong_refs` / `local_weak_refs`：**同进程内**的引用，不走 binder 协议，直接增减
- `internal_strong_refs`：**内核自己**持有的强引用，保证 node 在有人用期间不被回收
- `refs` 链表里的每个 `binder_ref`：**跨进程**引用

**为什么 `txn_security_ctx` 是标志位**：只有显式声明（`FLAT_BINDER_FLAG_TXN_SECURITY_CTX`）的服务才会收到调用方的 SELinux SID。servicemanager 正是用这个来做 `canFind`/`canAdd` 检查——这就是 FLOW-04 文档里提到的 `BINDER_SET_CONTEXT_MGR_EXT` 的意义。

---

### 3.6 跨进程引用：`binder_ref`

**做什么**：B 进程拿到 A 进程服务的句柄时，内核在 B 的 `binder_proc` 下创建 `binder_ref`。

```c
// kernel/drivers/android/binder.c:407
struct binder_ref {
    int debug_id;
    struct binder_work work;         // 死亡通知等延迟工作
    struct rb_node rb_node_desc;     // 挂 refs_by_desc
    struct rb_node rb_node_node;     // 挂 refs_by_node
    struct hlist_node node_entry;    // 挂 node->refs
    struct binder_proc *proc;        // 持有引用的进程（B）
    struct binder_node *node;        // 指向的服务实体（A 的 node）
    uint32_t desc;                   // 句柄号（用户态看到的）
    int strong;                      // 强引用计数
    int weak;                        // 弱引用计数
    ...
};
```

**句柄号的分配规则**：`desc` 从 1 开始递增分配，**0 永远保留给 context manager**（servicemanager）。这就是为什么 `ProcessState::getContextObject(nullptr)` 不需要知道任何名字——句柄 0 天然指向 SM。

**同一个 node 在多个进程里的 desc 可以不同**：A 的服务在 B 里是句柄 5、在 C 里可能是句柄 2。句柄是**进程局部**的，不能跨进程传递字面值。

---

### 3.7 事务对象：`binder_transaction`

```c
// kernel/drivers/android/binder.c:600
struct binder_transaction {
    int debug_id;
    struct binder_work work;
    struct binder_thread *from;         // 发起方线程（同步事务才有）
    struct binder_transaction *from_parent;
    struct binder_proc *to_proc;
    struct binder_thread *to_thread;    // 目标线程（可能为 NULL，由驱动选）
    struct binder_transaction *to_parent;
    unsigned need_reply:1;
    struct binder_buffer *buffer;       // ★ 指向目标进程地址空间里的那块数据
    unsigned int code;
    unsigned int flags;
    struct binder_priority priority;
    struct binder_priority saved_priority;
    bool set_priority_called;
    kuid_t sender_euid;
    struct list_head fd_fixups;
    binder_uintptr_t security_ctx;
};
```

**`buffer` 字段是「一次拷贝」的落点**：它指向的是**目标进程** mmap 区里的一块 `binder_buffer`，数据已经从发送方拷进来了。接收方 `binder_thread_read` 时把这个 buffer 的用户态地址返回给 `BinderTransactionData`，用户态用 `ipcSetDataReference` 直接接管——不再拷第二次。

---

### 3.8 地址空间：`binder_buffer` 与 alloc

```c
// kernel/drivers/android/binder_alloc.h:48
struct binder_buffer {
    struct list_head entry;          // 挂在 alloc->buffers（所有 buffer）
    struct rb_node rb_node;          // 挂在 free 或 allocated 红黑树
    unsigned free:1;
    unsigned allow_user_free:1;
    unsigned async_transaction:1;
    unsigned debug_id:1;
    struct binder_transaction *transaction;
    struct binder_node *target_node;
    size_t data_size;                // 数据区大小
    size_t offsets_size;             // offset 数组大小
    size_t extra_buffers_size;       // 额外 buffer（SG 支持）
    void __user *data;               // 用户态地址
};
```

`binder_alloc` 内部维护**两棵红黑树 + 链表**：
- `free_buffers`（按 size）：空闲块，供 best-fit 查找
- `allocated_buffers`（按地址）：已分配块，供释放时合并相邻空闲块
- `buffers`（链表）：全部块，供 debugfs 遍历

---

## 4. 关键数据结构 / 线程模型

### 4.1 五类对象的引用关系

```
binder_context (全局，单例)
   └─ binder_proc (每进程一个)
        ├─ threads : rbtree ──▶ binder_thread (每 binder 线程一个)
        │                           └─ transaction_stack ──▶ binder_transaction
        ├─ nodes   : rbtree ──▶ binder_node (本进程提供的服务)
        │                           └─ refs : hlist ──▶ binder_ref (他人对我的引用)
        ├─ refs_by_desc : rbtree ──▶ binder_ref (我持有的引用，按句柄查)
        ├─ refs_by_node : rbtree ──▶ 同一批 binder_ref（按 node 查）
        ├─ todo : list ──▶ binder_work (待处理工作)
        └─ alloc : binder_alloc
              ├─ free_buffers      : rbtree(size)
              ├─ allocated_buffers : rbtree(addr)
              └─ buffers           : list
```

### 4.2 锁的层次（避免死锁的关键）

| 锁 | 保护范围 | 位置 |
| --- | --- | --- |
| `context->context_mgr_lock` | context manager 注册 | 全局 |
| `proc->inner_lock` | `todo`、`threads`、`nodes` 的树结构 | 每进程 |
| `proc->outer_lock` | `refs_by_desc` / `refs_by_node` | 每进程 |
| `node->lock` | node 的 refs 链表与引用计数 | 每 node |
| `binder_alloc_mmap_lock` | mmap 一次性建立 | 全局 |
| `alloc->mutex` | buffer 树操作 | 每进程 |

**为什么分 inner/outer 锁**：`inner_lock` 保护「本进程内部」的数据（线程、节点、todo），`outer_lock` 保护「跨进程引用」的数据。分开后，建立引用（需 outer）与派发事务（需 inner）不会互相阻塞。锁的获取顺序在代码注释里有明确规定，违反会死锁。

### 4.3 1MB 的三层含义

| 层次 | 值 | 来源 |
| --- | --- | --- |
| libbinder 请求的 mmap 大小 | 1MB − 2 页 | `ProcessState.cpp` 的 `BINDER_VM_SIZE` |
| 内核实际 `buffer_size` | 1MB（vma 大小） | `binder_alloc_mmap_handler:759` |
| async 可用空间上限 | 512KB（`buffer_size / 2`） | `binder_alloc_mmap_handler:772` |

**注意**：这 1MB 是**该进程所有并发事务共享**的，不是每笔事务 1MB。这是 FLOW-04 文档里纠正过的误解。

---

## 5. 排查手段

### 5.1 查看 binder 全局状态

```bash
# 挂载参数（确认 max= 与 stats 模式）
adb shell mount | grep binder
# → binder on /dev/binderfs type binder (rw,relatime,max=1048576,stats=global)

# 全局统计
adb shell cat /dev/binderfs/binder_logs/stats | head -40

# 每进程统计（需要 stats=global）
adb shell cat /dev/binderfs/binder_logs/proc/<pid>
```

### 5.2 查看某进程的 binder 资源

```bash
# 该进程的 binder 线程数
adb shell ps -T -p $(adb shell pidof system_server) | grep -c '^binder:'

# 该进程的 binder 内存占用（free async space 等）
adb shell cat /dev/binderfs/binder_logs/proc/$(adb shell pidof system_server) | grep -E "buffer|async"
```

### 5.3 常见异常判据

| 现象 | 内核侧原因 | 看哪里 |
| --- | --- | --- |
| `-ENOSPC` | `free_async_space < size`（[`binder_alloc.c:431`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L431)） | async 空间耗尽 |
| `-ENOMEM` | 无法 `kzalloc` 或 buffer 结构失败 | 内存压力 |
| 事务挂起不返回 | 目标线程未 `binder_thread_read` | `proc->todo` 堆积 |
| 死亡通知不触发 | `node` 的 `has_strong_ref` 未变 | `delivered_death` 队列 |

---

## 6. 与其他流程的衔接

### 6.1 H-BINDER-USED-BY-ACTIVITY（out → FLOW-04）

本文档描述的内核侧结构，是 `04-binder-ipc.md` 里用户态调用的**接收方**。用户态 `IPCThreadState::talkWithDriver` 发出 `BINDER_WRITE_READ` ioctl 后，落到本文档 §3.7 的 `binder_transaction` 与 §3.8 的 `binder_buffer`。

关键对接点：
- 用户态看到的**句柄号** → 内核 `binder_ref.desc`（§3.6）
- 用户态的 `BBinder*` → 内核 `binder_node.ptr`（§3.5）
- 用户态的 `Parcel` 数据 → 内核 `binder_buffer.data`（§3.8）

### 6.2 与 mmap 的衔接（exit_anchor）

本文档的出口是 `binder_alloc_mmap_handler`（[`binder_alloc.c:734`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L734)）——它建立了后续所有事务可用的地址空间。没有这一步，任何 `binder_transaction` 都会因无 buffer 可切而失败。

### 6.3 三份内核文档的分工

| 文档 | 内容 |
| --- | --- |
| **04k1（本文）** | 数据结构、mmap、binderfs、地址空间布局 |
| 04k2 | 一次事务的函数级调用链（ioctl → write → transaction → read） |
| 04k3 | 缓冲区分配（best-fit）、async 限制、线程池伸缩 |

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `binder_init` | [`kernel/drivers/android/binder.c:6118`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L6118) | 驱动初始化入口 |
| `struct binder_proc` | [`kernel/drivers/android/binder.c:503`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L503) | 进程级簿记对象 |
| `struct binder_thread` | [`kernel/drivers/android/binder.c:581`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L581) | 线程级簿记对象 |
| `struct binder_node` | [`kernel/drivers/android/binder.c:321`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L321) | 服务实体（内核侧 BBinder） |
| `struct binder_ref` | [`kernel/drivers/android/binder.c:407`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L407) | 跨进程引用（内核侧 BpBinder） |
| `struct binder_transaction` | [`kernel/drivers/android/binder.c:600`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L600) | 事务对象 |
| `struct binder_work` | [`kernel/drivers/android/binder.c:239`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L239) | 延迟工作单元 |
| `struct binder_buffer` | [`kernel/drivers/android/binder_alloc.h:48`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.h#L48) | 地址空间里的一块 |
| `BINDER_LOOPER_STATE_REGISTERED` | [`kernel/drivers/android/binder.c:536`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L536) | 线程由驱动请求创建 |
| `BINDER_LOOPER_STATE_ENTERED` | [`kernel/drivers/android/binder.c:537`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L537) | 线程主动进入 |
| `binder_alloc_mmap_handler` | [`kernel/drivers/android/binder_alloc.c:734`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L734) | mmap 建立地址空间 |
| `alloc->buffer_size` | [`kernel/drivers/android/binder_alloc.c:759`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L759) | 缓冲区总大小 = vma 大小 |
| `alloc->free_async_space` | [`kernel/drivers/android/binder_alloc.c:772`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L772) | async 上限 = buffer_size / 2 |
| `binder_insert_free_buffer` |  [`kernel/drivers/android/binder_alloc.c:76`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L76) | 空闲块插入红黑树 |
| `Opt_stats_mode` | [`kernel/drivers/android/binderfs.c:53`](../../../../../AOSP/kernel-4.19/drivers/android/binderfs.c#L53) | binderfs 挂载选项 |
| `stats=global` 解析 | [`kernel/drivers/android/binderfs.c:296`](../../../../../AOSP/kernel-4.19/drivers/android/binderfs.c#L296) | stats 模式取值 |
| `struct binder_context` | [`kernel/drivers/android/binder_internal.h:16`](../../../../../AOSP/kernel-4.19/drivers/android/binder_internal.h#L16) | 全局 context manager 上下文 |
| `struct binderfs_mount_opts` | [`kernel/drivers/android/binder_internal.h:45`](../../../../../AOSP/kernel-4.19/drivers/android/binder_internal.h#L45) | binderfs 挂载参数 |
| `BINDERFS_MAX_MINOR` | [`kernel/drivers/android/binderfs.c:43`](../../../../../AOSP/kernel-4.19/drivers/android/binderfs.c#L43) | binderfs 设备数量上限 |
