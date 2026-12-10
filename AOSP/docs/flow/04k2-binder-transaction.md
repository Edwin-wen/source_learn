---
doc_id: FLOW-04K2
title: 一次 Binder 事务的内核调用链
owner: lead
status: done
confidence: high
scope_in:
  - "ioctl(BINDER_WRITE_READ) 的内核处理路径"
  - "BC_TRANSACTION 的解析与 binder_transaction() 的完整阶段"
  - "目标解析：句柄 → binder_ref → binder_node"
  - "一次拷贝的确切代码位置"
  - "binder_thread_read 如何把 buffer 交给接收方"
  - "同步事务的 BC_REPLY 回程"
scope_out:
  - "数据结构定义（见 04k1-binder-kernel-arch.md）"
  - "缓冲区分配算法（见 04k3-binder-buffer.md）"
  - "用户态 libbinder（见 04-binder-ipc.md）"

entry_anchor: "binder_ioctl @ kernel/drivers/android/binder.c:4986"
exit_anchor:  "binder_thread_read @ kernel/drivers/android/binder.c:4189"

handoff:
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "内核完成一次事务投递，接收方在 binder_thread_read 拿到 BR_TRANSACTION"
    to:   "用户态 IPCThreadState::executeCommand 处理 BR_TRANSACTION"
  - peer: FLOW-04K
    direction: in
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "binder_proc / binder_ref / binder_node / binder_buffer 已就绪"
    to:   "binder_transaction 开始解析目标并分配 buffer"

open_questions:
  - "本机内核 4.19.294 与本文档依据的 4.19.325 之间有 31 个次版本差，binder_transaction 的函数体在这些版本间是否改动未逐一 diff；已核对入口签名与关键分支一致。"
  - "SG（scatter-gather）事务路径（BC_TRANSACTION_SG）本文只标注入口，未展开其分段 buffer 的拷贝细节。"
---

## 1. 一句话总览

用户态一次 `transact()` 最终变成 `ioctl(fd, BINDER_WRITE_READ, &bwr)`。内核 `binder_ioctl` 识别到 `BINDER_WRITE_READ` 后调 `binder_ioctl_write_read`，把写缓冲里的 `BC_TRANSACTION` 命令交给 `binder_thread_write` 解析，后者读出 `binder_transaction_data` 并调用 `binder_transaction()`。`binder_transaction()` 做三件核心事：**(1) 从句柄找到目标 node**、**(2) 在目标进程的 mmap 区切一块 buffer**、**(3) 用 `binder_alloc_copy_user_to_buffer` 把发送方用户态数据拷进去——这是全链路唯一一次数据拷贝**。之后事务挂到目标进程的 `todo` 队列，目标线程在 `binder_thread_read` 里拿到 `BR_TRANSACTION` 和那块 buffer 的用户态地址，直接接管。

---

## 2. 时序图

![04k2-binder-transaction 流程图 1](./images/04k2-binder-transaction-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端用户态
    participant K1 as binder_ioctl
    participant K2 as binder_ioctl_write_read
    participant K3 as binder_thread_write
    participant K4 as binder_transaction
    participant A as binder_alloc
    participant T as 目标进程 todo
    participant S as 服务端用户态

    C->>K1: ioctl(fd, BINDER_WRITE_READ, &bwr)
    K1->>K2: case BINDER_WRITE_READ（:5012）
    K2->>K2: copy_from_user(&bwr, ubuf)（:4825）
    K2->>K3: write_size > 0 → binder_thread_write（:4836）
    K3->>K3: 读 cmd = BC_TRANSACTION（:3881）
    K3->>K3: copy_from_user(&tr, ptr, sizeof(tr))（:3885）
    K3->>K4: binder_transaction(proc, thread, &tr, 0, 0)（:3888）
    K4->>K4: 解析目标：binder_get_ref_olocked(handle)（:3049）
    K4->>K4: binder_get_node_refs_for_txn(node)（:3052）
    K4->>A: binder_alloc_new_buf(target_proc->alloc, ...)（:3244）
    A-->>K4: 返回 t->buffer（在【目标进程】地址空间）
    K4->>A: binder_alloc_copy_user_to_buffer(buffer, 源用户地址, size)（:3279）
    Note over K4,A: ★ 全链路唯一一次数据拷贝：发送方用户态 → 目标进程 mmap 区
    K4->>K4: 处理 flat_binder_object（translate_binder/handle/fd）（:3361）
    K4->>T: binder_proc_transaction → 挂入 todo（:2851）
    K4-->>C: 返回（立即，同步事务此时也可返回）
    T->>S: binder_thread_read 取出（:4189）
    S->>S: 得到 BR_TRANSACTION + buffer 用户态地址
    Note over S: 用户态 ipcSetDataReference 直接接管，不再拷贝
```

</details>

---

## 3. 分阶段详解

### 3.1 入口：`binder_ioctl` 的命令分发

[`kernel/drivers/android/binder.c:4986`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4986)

```c
static long binder_ioctl(struct file *filp, unsigned int cmd, unsigned long arg)
{
    ...
    switch (cmd) {
    case BINDER_WRITE_READ:              // :5012
        ret = binder_ioctl_write_read(filp, cmd, arg, thread);
        break;
    case BINDER_SET_MAX_THREADS: { ... } // :5017
    case BINDER_SET_CONTEXT_MGR_EXT: { ... } // :5030
    case BINDER_SET_CONTEXT_MGR: ...
    case BINDER_THREAD_EXIT: ...
    case BINDER_VERSION: ...
    }
}
```

**为什么 `BINDER_WRITE_READ` 是唯一的"热路径"**：其他命令（设置线程数、注册 context manager、拿版本）都是**一次性**的初始化动作。真正传输数据只有 `BINDER_WRITE_READ` 一个命令，它同时承载「写请求」和「读回复」两个方向——这也是为什么它是 `WRITE_READ` 而不是分开两个 ioctl。

---

### 3.2 `binder_ioctl_write_read`：双向缓冲的拆解

[`binder.c:4811`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4811)

```c
static int binder_ioctl_write_read(struct file *filp,
                                   unsigned int cmd, unsigned long arg,
                                   struct binder_thread *thread)
{
    ...
    if (copy_from_user(&bwr, ubuf, sizeof(bwr))) {   // :4825
        ret = -EFAULT;
        goto out;
    }
    if (bwr.write_size > 0) {
        ret = binder_thread_write(proc, thread,
                                  bwr.write_consumed,   // 已消费偏移（可续传）
                                  bwr.write_buffer,
                                  bwr.write_size,
                                  &bwr.write_consumed); // :4836
    }
    if (bwr.read_size > 0) {
        ret = binder_thread_read(proc, thread, ...);    // 读方向
    }
    if (copy_to_user(ubuf, &bwr, sizeof(bwr))) { ... }
}
```

**`write_consumed` 的意义**：用户态可能一次写多个命令，内核处理到一半发现「需要等待」（如缓冲区满），会把 `consumed` 回填到已处理位置，用户态下次从断点续传，而不是重发整批。这是 binder 支持「部分消费」的关键。

**为什么读写放在同一个 ioctl**：一次系统调用完成「写请求 + 等回复」，避免 `write` 之后再 `read` 的两次上下文切换。对同步事务来说，这两个动作本来就是连续的。

---

### 3.3 `binder_thread_write`：命令流解析

[`binder.c:3648`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3648) 开始是一个 `while (ptr < end)` 循环，每次读出一个 `uint32_t cmd` 后 `switch`。

关键分支：

| 命令 | 行号 | 处理 |
| --- | --- | --- |
| `BC_INCREFS` / `BC_ACQUIRE` / `BC_RELEASE` / `BC_DECREFS` | `:3673` | 引用计数增减 |
| `BC_TRANSACTION` / `BC_REPLY` | `:3881` | **核心：调 `binder_transaction`** |
| `BC_REGISTER_LOOPER` | `:3894` | 驱动请求的线程报到 |
| `BC_ENTER_LOOPER` | `:3910` | 线程主动进入 |
| `BC_FREE_BUFFER` | 后续 | 释放 buffer |
| `BC_REQUEST_DEATH_NOTIFICATION` | 后续 | 注册死亡通知 |

`BC_TRANSACTION` 的处理体（`:3881-3891`）：

```c
case BC_TRANSACTION:
case BC_REPLY: {
    struct binder_transaction_data tr;

    if (copy_from_user(&tr, ptr, sizeof(tr)))    // :3885
        return -EFAULT;
    ptr += sizeof(tr);
    binder_transaction(proc, thread, &tr,
                       cmd == BC_REPLY, 0);      // :3888
    break;
}
```

**注意**：这里是 `copy_from_user` 拿的是**事务描述符**（`binder_transaction_data`，约 64 字节），不是 payload。payload 在 `tr.data.ptr.buffer` 里，指向用户态的另一块内存，**稍后才拷**。

**`BC_REGISTER_LOOPER` 里的状态机校验**（`:3894-3909`）值得单独看：

```c
if (thread->looper & BINDER_LOOPER_STATE_ENTERED) {
    thread->looper |= BINDER_LOOPER_STATE_INVALID;
    binder_user_error("BC_REGISTER_LOOPER called after BC_ENTER_LOOPER");
} else if (proc->requested_threads == 0) {
    thread->looper |= BINDER_LOOPER_STATE_INVALID;
    binder_user_error("BC_REGISTER_LOOPER called without request");
} else {
    proc->requested_threads--;
    proc->requested_threads_started++;
}
```

**为什么要有这两种报错**：`BC_REGISTER_LOOPER` 只能由**驱动请求后**由用户态调用。如果用户态自作主张调它（`requested_threads == 0`），或先 `ENTER` 又 `REGISTER`（状态冲突），都说明用户态实现有 bug，内核直接标记 `INVALID` 并打 `binder_user_error`——这类日志在排查 binder 线程泄漏时是关键线索。

---

### 3.4 `binder_transaction`：核心函数（[`binder.c:2946`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2946)）

这个函数约 700 行，是理解 binder 的核心。按执行顺序分 7 个阶段：

#### 阶段 1：记录事务日志

```c
e = binder_transaction_log_add(&binder_transaction_log);  // :2975
e->debug_id = t_debug_id;
e->call_type = reply ? 2 : !!(tr->flags & TF_ONE_WAY);
e->from_proc = proc->pid;
e->from_thread = thread->pid;
e->target_handle = tr->target.handle;
e->data_size = tr->data_size;
e->offsets_size = tr->offsets_size;
```

**用途**：`/dev/binderfs/binder_logs/transactions` 就是读这个环形缓冲。排查"事务丢失"时这是第一手材料，但它是**有限容量环形**，需在问题复现时立刻抓。

#### 阶段 2：确定目标（同步 vs oneway 分叉）

```c
if (reply) {                                    // :2988
    in_reply_to = thread->transaction_stack;    // 从栈顶取被回复的事务
    if (in_reply_to == NULL) {
        binder_user_error("got reply transaction with no transaction stack");
        return_error = BR_FAILED_REPLY;
        goto err_empty_call_stack;
    }
} else {
    if (tr->target.handle) {                    // :3048 按句柄找
        ref = binder_get_ref_olocked(proc, tr->target.handle, true);  // :3049
        target_node = binder_get_node_refs_for_txn(ref->node, ...);   // :3052
        target_proc = target_node->proc;
    } else {
        // handle == 0 → context manager（servicemanager）
        target_node = context->binder_context_mgr_node;
        target_proc = target_node->proc;
    }
}
```

**`tr->target.handle == 0` 的特判是关键**：句柄 0 永远指向 context manager，不需要查 `refs_by_desc`。这就是为什么 servicemanager 不需要先"被发现"——它是编号 0 的天然存在。

**`reply` 分支为什么从 `transaction_stack` 取**：同步事务的回复必须"原路返回"，栈里记录着"我是谁派来的"。如果栈为空还收到 reply，说明用户态状态错乱，直接 `BR_FAILED_REPLY`。

#### 阶段 3：选择目标线程

```c
if (target_thread) {
    e->to_thread = target_thread->pid;
    ...
} else {
    binder_inner_proc_lock(target_proc);
    target_list = &target_proc->todo;
    target_wait = &target_proc->wait;
    binder_inner_proc_unlock(target_proc);
}
```

**两种投递方式**：

| 方式 | 条件 | 行为 |
| --- | --- | --- |
| 指定线程 | 回复事务（`reply`）或 `BC_REPLY` | 直接挂到发起方的线程 |
| 进程级 todo | oneway 或首次请求 | 挂 `proc->todo`，任意空闲线程处理 |

`binder_select_thread_ilocked`（`:1039`）负责从 `waiting_threads` 里挑一个空闲线程。

#### 阶段 4：★ 分配 buffer（一次拷贝的前置）

```c
t->buffer = binder_alloc_new_buf(&target_proc->alloc,   // :3244
                                 tr->data_size,
                                 tr->offsets_size,
                                 extra_buffers_size,
                                 !reply && (t->flags & TF_ONE_WAY),  // is_async
                                 current->tgid);
if (IS_ERR(t->buffer)) {
    return_error = PTR_ERR(t->buffer) == -ESRCH ? BR_DEAD_REPLY : BR_FAILED_REPLY;
    goto err_binder_alloc_buf_failed;
}
```

**注意 `&target_proc->alloc`**：buffer 是**目标进程**地址空间里的，不是发送方的。这是「一次拷贝」的地址空间基础——数据直接从发送方用户态写进目标进程的 mmap 区，不需要"先拷进内核再拷到目标"。

失败时的两个错误码：
- `-ESRCH` → `BR_DEAD_REPLY`：目标进程 VMA 已销毁（进程正在死）
- 其他（`-ENOSPC` / `-ENOMEM`）→ `BR_FAILED_REPLY`

#### 阶段 5：★★ 唯一一次数据拷贝

```c
if (binder_alloc_copy_user_to_buffer(              // :3279
        &target_proc->alloc,
        t->buffer, 0,
        (const void __user *)(uintptr_t)tr->data.ptr.buffer,
        tr->data_size)) {
    binder_user_error("got transaction with invalid data ptr");
    return_error = BR_FAILED_REPLY;
    goto err_copy_data_failed;
}
if (binder_alloc_copy_user_to_buffer(              // :3290
        &target_proc->alloc,
        t->buffer,
        ALIGN(tr->data_size, sizeof(void *)),
        (const void __user *)(uintptr_t)tr->data.ptr.offsets,
        tr->offsets_size)) { ... }
```

**这就是「一次拷贝」的全部实现**，共两段（数据段 + offset 段）：

| 拷贝 | 源 | 目标 | 大小 |
| --- | --- | --- | --- |
| 数据 | 发送方用户态 `tr->data.ptr.buffer` | 目标进程 mmap 区 `t->buffer` 偏移 0 | `tr->data_size` |
| offset 数组 | 发送方用户态 `tr->data.ptr.offsets` | 同 buffer 的 `ALIGN(data_size, 8)` 处 | `tr->offsets_size` |

**为什么 offset 数组也要拷**：它记录 buffer 内部哪些位置是 `flat_binder_object`（需要内核翻译的 binder 引用 / fd）。内核必须先拿到它才能逐个翻译。

> **纠正常见误解**：网上常说「binder 一次拷贝是 `copy_from_user` 到 `binder_buffer`」。准确说法是**用 `binder_alloc_copy_user_to_buffer` 写到目标进程的 user mapping**——它内部走 `copy_from_user`，但目标地址是**目标进程的用户态地址**（`alloc->buffer + offset`），不是内核的 `kmalloc` 内存。这一点是理解「为什么不需要第二次拷贝」的关键：目标进程读自己的 mmap 区就够了，不需要再来一次 `copy_to_user`。

#### 阶段 6：翻译 `flat_binder_object`

```c
switch (hdr->type) {
case BINDER_TYPE_BINDER:
case BINDER_TYPE_WEAK_BINDER:
    ret = binder_translate_binder(fp, t, thread);      // :3361
case BINDER_TYPE_HANDLE:
case BINDER_TYPE_WEAK_HANDLE:
    ret = binder_translate_handle(fp, t, thread);
case BINDER_TYPE_FD:
    ret = binder_translate_fd(fp->handle, t, thread, in_reply_to);
}
```

三个翻译函数（[`binder.c:2529`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2529) / `:2582` / `:2651`）：

| 函数 | 作用 |
| --- | --- |
| `binder_translate_binder` | 发送方的 `BBinder*` → 为它创建/复用 `binder_node` → 在目标进程建 `binder_ref` → 改写成 `BINDER_TYPE_HANDLE` + 目标句柄号 |
| `binder_translate_handle` | 发送方的句柄 → 查 `binder_node` → 在目标进程建自己的 `binder_ref` → 改成目标侧的句柄号 |
| `binder_translate_fd` | 用 `get_unused_fd_flags` 在目标进程装一个新 fd，指向同一 `struct file` |

**这三件事是 binder「对象跨进程传递」的全部魔法**：同一个对象在不同进程有不同编号，内核负责改写。`binder_translate_fd` 尤其重要——它让 fd 可以跨进程传，是「一次传递 socket/文件」的实现基础。

#### 阶段 7：投递

```c
ret = binder_proc_transaction(t, target_proc, target_thread);  // :2851
```

`binder_proc_transaction` 内把事务挂到目标线程或进程的 `todo`，并唤醒等待的线程。至此发送方的 `binder_transaction` 返回。

---

### 3.5 `binder_thread_read`：接收方如何拿到 buffer

[`binder.c:4189`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4189)

接收方（服务端）在 `binder_thread_read` 里从 `todo` 取出工作项，对 `BINDER_WORK_TRANSACTION` 类型：

```c
t = container_of(w, struct binder_transaction, work);
...
if (t->buffer->target_node) {
    tr.target.ptr = t->buffer->target_node->ptr;
    tr.cookie = t->buffer->target_node->cookie;
}
tr.code = t->code;
tr.flags = t->flags;
tr.data_size = t->buffer->data_size;            // :4471
tr.offsets_size = t->buffer->offsets_size;
tr.data.ptr.buffer = (binder_uintptr_t)         // :4475
        ((uintptr_t)t->buffer->data +
         binder_alloc_get_user_buffer_offset(&target_proc->alloc));
tr.data.ptr.offsets = tr.data.ptr.buffer +
        ALIGN(t->buffer->data_size, sizeof(void *));
```

**最后返回的是「目标进程自己的用户态地址」**：`t->buffer->data + user_buffer_offset`。用户态拿到这个地址后，用 `ipcSetDataReference` 直接把这块 mmap 区当作 `Parcel` 的数据源——**零拷贝接管**。

**为什么不再拷一次**：因为这块内存本来就在目标进程的用户地址空间里（mmap 进来的），用户态直接能读。发送方→内核→接收方的"两次拷贝"在这里被消掉了一次。

---

### 3.6 同步事务的回程：`BC_REPLY`

同步事务（没有 `TF_ONE_WAY`）在接收方处理完后，用户态走：

```
服务端 IPCThreadState::sendReply()
   └─▶ BC_REPLY + binder_transaction_data
          └─▶ binder_thread_write（同 :3881 分支）
                └─▶ binder_transaction(reply=1)
                      └─▶ in_reply_to = thread->transaction_stack（栈顶）
                            └─▶ 沿原路投回发起方
```

**`transaction_stack` 的作用**：它是每个线程私有的栈，记录"我正在处理谁的事务"。回复时从栈顶取，保证"谁问的答给谁"。嵌套调用时（A→B→C），C 的回复回到 B、B 的再回到 A，栈保证了层级正确。

**oneway 的区别**：`TF_ONE_WAY` 的事务在阶段 2 就不会设置 `target_thread`，也不会压 `transaction_stack`。发送方在收到 `BR_TRANSACTION_COMPLETE` 时就返回，不等服务端。服务端也**不回复**。

---

## 4. 关键数据结构 / 线程模型

### 4.1 一次事务在各层的「对象形态」

| 层 | 事务的表示 | 数据在哪 |
| --- | --- | --- |
| 用户态发送方 | `Parcel` 对象（含 `mData` 指针） | 发送方堆内存 |
| ioctl 参数 | `binder_write_read` 结构 | 栈上（`copy_from_user` 一次） |
| 命令 | `BC_TRANSACTION` + `binder_transaction_data` | 发送方栈/堆 |
| 内核事务 | `struct binder_transaction` | 内核堆（`kzalloc`） |
| 内核 buffer | `struct binder_buffer` | **目标进程 mmap 区** |
| 用户态接收方 | `Parcel` 引用（`ipcSetDataReference`） | 指向同一 mmap 区 |

### 4.2 拷贝次数对比

```
常规 IPC（socket）：  发送方用户态 → 内核缓冲 → 接收方用户态   = 2 次
Binder：             发送方用户态 → 目标进程 mmap 区           = 1 次
                                   ↑
                          目标进程用户态可直接读
```

### 4.3 错误码与分支

| 错误 | 触发点 | 返回给用户态 |
| --- | --- | --- |
| `-EFAULT` | `copy_from_user` 失败（描述符或数据） | `BR_FAILED_REPLY` |
| `-ENOSPC` | async 空间不足（[`binder_alloc.c:431`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L431)） | `BR_FAILED_REPLY` |
| `-ESRCH` | 目标 VMA 已销毁 | `BR_DEAD_REPLY` |
| 空栈 reply | `transaction_stack == NULL` | `BR_FAILED_REPLY` |

---

## 5. 排查手段

### 5.1 事务日志

```bash
# 最近的事务记录（环形，有限容量）
adb shell cat /dev/binderfs/binder_logs/transactions | tail -50

# 关键字段：debug_id / from_proc / from_thread / target_handle / data_size
```

### 5.2 全局统计

```bash
adb shell cat /dev/binderfs/binder_logs/stats | grep -E "BC_TRANSACTION|BR_TRANSACTION|BR_FAILED_REPLY|BR_DEAD_REPLY"
```

本机实测（累计值）：
```
BC_TRANSACTION: 301086
BR_TRANSACTION: 348635
BR_TRANSACTION_COMPLETE: 561936
```

> `BR_TRANSACTION` 比 `BC_TRANSACTION` 多，因为一个 `BC_TRANSACTION` 在服务端对应一次 `BR_TRANSACTION`，且系统服务之间也有大量互相调用。

### 5.3 常见异常判据

| 现象 | 排查方向 |
| --- | --- |
| `BR_FAILED_REPLY` 频繁 | 数据指针非法 / buffer 分配失败 |
| `BR_DEAD_REPLY` | 目标进程正在死，检查是否有 service 崩溃 |
| 事务发出但服务端不响应 | 服务端 `binder_thread_read` 未运行，看该进程 binder 线程数 |
| `TransactionTooLargeException` | 目标进程 async 空间耗尽（详见 04k3） |

### 5.4 ftrace 追踪

```bash
adb shell "echo 1 > /sys/kernel/tracing/events/binder/enable"
adb shell cat /sys/kernel/tracing/trace_pipe | grep binder
```

`binder_trace.h`（`kernel/drivers/android/binder_trace.h`）定义了 tracepoint，包括 `binder_transaction`、`binder_transaction_received`。

---

## 6. 与其他流程的衔接

### 6.1 H-BINDER-USED-BY-ACTIVITY（out → FLOW-04）

本文档的出口是 `binder_thread_read`（[`binder.c:4189`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4189)）——内核把 `BR_TRANSACTION` 和 buffer 用户态地址交给接收方。用户态 `04-binder-ipc.md` 里描述的 `IPCThreadState::executeCommand` 正是从这里接续。

**对接细节**：
- 内核返回的 `tr.data.ptr.buffer` → 用户态 `Parcel` 的 `mData` 指针
- 内核返回的 `tr.target.ptr` / `tr.cookie` → 用户态定位到具体 `BBinder` 对象
- 内核返回的 `tr.code` → 用户态 `onTransact(code, ...)` 的 `code` 参数

### 6.2 H-BINDER-USED-BY-ACTIVITY（in ← FLOW-04K）

本文档的入口是 `binder_ioctl`（[`binder.c:4986`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4986)）。它依赖 04k1 描述的所有数据结构已就绪：`binder_proc`（进程接入）、`binder_thread`（线程接入）、`binder_ref`（目标句柄可查）、`binder_alloc`（buffer 可分配）。

**若 04k1 的任何一个前提不成立**，`binder_transaction` 都会在阶段 2 或阶段 4 失败——这就是为什么两份文档必须合起来读。

### 6.3 三份内核文档的分工

| 文档 | 内容 |
| --- | --- |
| 04k1 | 数据结构、mmap、binderfs、地址空间布局 |
| **04k2（本文）** | 一次事务的函数级调用链、一次拷贝的确切位置 |
| 04k3 | 缓冲区分配（best-fit）、async 限制、线程池伸缩 |

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `binder_ioctl` | [`kernel/drivers/android/binder.c:4986`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4986) | ioctl 总入口 |
| `BINDER_WRITE_READ` 分支 | [`kernel/drivers/android/binder.c:5012`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L5012) | 唯一热路径命令 |
| `binder_ioctl_write_read` | [`kernel/drivers/android/binder.c:4811`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4811) | 拆解双向缓冲 |
| `copy_from_user(&bwr)` | [`kernel/drivers/android/binder.c:4825`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4825) | 读 ioctl 参数 |
| `binder_thread_write` | [`kernel/drivers/android/binder.c:3648`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3648) | 命令流解析循环 |
| `case BC_TRANSACTION` | [`kernel/drivers/android/binder.c:3881`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3881) | 事务命令分支 |
| `copy_from_user(&tr)` | [`kernel/drivers/android/binder.c:3885`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3885) | 读事务描述符 |
| `binder_transaction` | [`kernel/drivers/android/binder.c:2946`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2946) | 核心事务函数 |
| `binder_transaction_log_add` | [`kernel/drivers/android/binder.c:2975`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2975) | 记录事务日志 |
| `binder_get_ref_olocked` | [`kernel/drivers/android/binder.c:1579`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L1579) | 按句柄查引用 |
| `binder_get_node_refs_for_txn` | [`kernel/drivers/android/binder.c:2925`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2925) | 拿到目标 node |
| `binder_select_thread_ilocked` | [`kernel/drivers/android/binder.c:1039`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L1039) | 选空闲线程 |
| `binder_alloc_new_buf` | [`kernel/drivers/android/binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) | 在目标进程切 buffer |
| `binder_alloc_copy_user_to_buffer` | [`kernel/drivers/android/binder.c:3279`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3279) | ★ 唯一一次数据拷贝 |
| `binder_translate_binder` | [`kernel/drivers/android/binder.c:2529`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2529) | BBinder 跨进程翻译 |
| `binder_translate_handle` | [`kernel/drivers/android/binder.c:2582`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2582) | 句柄跨进程翻译 |
| `binder_translate_fd` | [`kernel/drivers/android/binder.c:2651`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2651) | fd 跨进程翻译 |
| `binder_proc_transaction` | [`kernel/drivers/android/binder.c:2851`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2851) | 投递到 todo 队列 |
| `binder_thread_read` | [`kernel/drivers/android/binder.c:4189`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4189) | 接收方取出事务 |
| `tr.data.ptr.buffer` 赋值 | [`kernel/drivers/android/binder.c:4475`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4475) | 返回目标进程用户态地址 |
| `binder_alloc_copy_from_buffer` | [`kernel/drivers/android/binder_alloc.c:1240`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L1240) | 从 buffer 读回（调试/反向） |
| `BC_REGISTER_LOOPER` 校验 | [`kernel/drivers/android/binder.c:3894`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3894) | 线程状态机检查 |
| `BC_ENTER_LOOPER` 校验 | [`kernel/drivers/android/binder.c:3910`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3910) | 线程状态机检查 |
