---
doc_id: FLOW-04K3
title: Binder 缓冲区分配与线程池伸缩
owner: lead
status: done
confidence: high
scope_in:
  - "binder_alloc_new_buf 的 best-fit 分配算法（红黑树搜索 + 切分）"
  - "空闲块合并与内存回收"
  - "async / sync 的空间上限差异与 -ENOSPC 判定"
  - "低空间告警与 spammer 检测"
  - "binder 线程池的请求与伸缩（max_threads / requested_threads）"
scope_out:
  - "数据结构定义（见 04k1）"
  - "一次事务的完整调用链（见 04k2）"
  - "用户态线程池实现（见 04-binder-ipc.md）"

entry_anchor: "binder_alloc_new_buf @ kernel/drivers/android/binder_alloc.c:576"
exit_anchor:  "BR_SPAWN_LOOPER 判定 @ kernel/drivers/android/binder.c:4537"

handoff:
  - peer: FLOW-04K2
    direction: in
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "binder_transaction 调用 binder_alloc_new_buf 请求切一块 buffer"
    to:   "本流程返回可用 buffer，供一次拷贝写入"

open_questions:
  - "本机内核 4.19.294 与依据的 4.19.325 之间 binder_alloc.c 是否有改动未逐一 diff；已核对 best-fit 主循环与 async 上限逻辑一致。"
  - "debug_low_async_space_locked 的 spammer 判定策略（基于 pid 与请求大小历史）具体阈值未逐行展开。"
  - "binder_update_page_range 的按需映射（lazy page allocation）细节未展开，本文只标注其为 page fault 优化。"
---

## 1. 一句话总览

每个 binder 进程在 mmap 时拿到一块固定大小的地址空间（默认 1MB），`binder_alloc` 用一个**按 size 排序的红黑树**管理其中的空闲块，分配时做 **best-fit 搜索**（找「最小且够大」的块，避免浪费），找到后如果块比请求大就**切一刀**、把余下部分插回空闲树。`async`（oneway）事务还额外受一道限制：所有 async 事务占用的空间不能超过 **buffer_size 的一半**（512KB），超出直接 `-ENOSPC`。线程池则是**按需请求**：内核发现「有待处理工作但没有空闲线程」时，发 `BR_SPAWN_LOOPER` 让用户态起一个新线程，直到 `requested_threads_started` 达到 `max_threads`。

---

## 2. 时序图

![04k3-binder-buffer 流程图 1](./images/04k3-binder-buffer-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant T as binder_transaction
    participant A as binder_alloc_new_buf
    participant R as free_buffers 红黑树
    participant P as 页面映射

    T->>A: binder_alloc_new_buf(size, is_async)（:576）
    A->>A: 检查 vma 存在（:401）否则 -ESRCH
    A->>A: 计算 size = ALIGN(data) + ALIGN(offsets) + ALIGN(extra)（:415）
    A->>A: size = max(size, sizeof(void*))（:429，0 字节也要唯一地址）
    alt is_async 且 free_async_space < size
        A-->>T: -ENOSPC（:431）
    end
    A->>R: best-fit 遍历（:437-452）
    Note over R: size < buffer_size → 走左子树<br/>size > buffer_size → 走右子树<br/>相等 → 命中，跳出
    alt best_fit == NULL
        A->>A: 统计 allocated/free 详情打日志（:453-489）
        A-->>T: -ENOSPC
    end
    A->>P: binder_update_page_range 按需映射页（:521）
    alt buffer_size != size（需要切分）
        A->>A: kzalloc(new_buffer)，插回空闲树（:507-522）
    end
    A->>R: rb_erase(best_fit)（:525）
    A->>A: buffer->free = 0，插入 allocated_buffers（:526-528）
    alt is_async
        A->>A: free_async_space -= size（:538）
        opt 剩余不足 10%
            A->>A: debug_low_async_space_locked（:542-548）
        end
    end
    A-->>T: 返回 buffer
```

</details>

---

## 3. 分阶段详解

### 3.1 前置校验：三种立即失败的场景

[`kernel/drivers/android/binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) 起，函数在真正找块之前就排除三种情况：

#### (1) VMA 已销毁 → `-ESRCH`

```c
if (!binder_alloc_get_vma(alloc)) {         // :401
    binder_alloc_debug(BINDER_DEBUG_USER_ERROR,
                       "%d: binder_alloc_buf, no vma\n", alloc->pid);
    return ERR_PTR(-ESRCH);
}
```

**什么时候没有 vma**：目标进程正在退出，`binder_release` 已经清掉映射。`-ESRCH` 在调用方（`binder_transaction:3250`）被翻译成 `BR_DEAD_REPLY`。

**为什么用 `-ESRCH` 而不是 `-EINVAL`**：语义上区分「目标没了」和「参数错了」。前者应该让客户端知道"服务死了"，后者是客户端自己的 bug。

#### (2) 尺寸溢出 → `-EINVAL`

```c
data_offsets_size = ALIGN(data_size, sizeof(void *)) +
                    ALIGN(offsets_size, sizeof(void *));   // :412

if (data_offsets_size < data_size || data_offsets_size < offsets_size) {
    // :415 ALIGN 后反而变小 → 溢出
    return ERR_PTR(-EINVAL);
}
size = data_offsets_size + ALIGN(extra_buffers_size, sizeof(void *));
if (size < data_offsets_size || size < extra_buffers_size) {
    // :423 再次溢出
    return ERR_PTR(-EINVAL);
}
```

**为什么做两次检查**：`ALIGN` 是向上取整到 8 字节，如果 `data_size` 接近 `SIZE_MAX`，`ALIGN` 会回绕成小值。检查「加完之后是否反而变小」是检测无符号溢出的标准手法。**这是内核防御恶意/错误用户的必要动作**——用户态传一个大数就能让内核算出一个小 size，如果不检查就会越界写。

#### (3) async 空间不足 → `-ENOSPC`

```c
if (is_async && alloc->free_async_space < size) {   // :431
    binder_alloc_debug(BINDER_DEBUG_BUFFER_ALLOC,
         "%d: binder_alloc_buf size %zd failed, no async space left\n",
          alloc->pid, size);
    return ERR_PTR(-ENOSPC);
}
```

**这条是 `TransactionTooLargeException` 的内核侧根源**：`async` 事务的空间上限是 `buffer_size / 2`（在 mmap 时设定，见 04k1 §3.2）。

> 本机实测 `buffer_size = 1048576`（1MB），所以 async 上限 = **512KB**。
> 注意：这是**该进程所有 async 事务累计**的上限，不是单笔。单笔最大受限于可用空间。

---

### 3.2 best-fit 搜索：为什么是红黑树

```c
struct rb_node *n = alloc->free_buffers.rb_node;
struct rb_node *best_fit = NULL;

while (n) {                                          // :437
    buffer = rb_entry(n, struct binder_buffer, rb_node);
    BUG_ON(!buffer->free);
    buffer_size = binder_alloc_buffer_size(alloc, buffer);

    if (size < buffer_size) {
        best_fit = n;        // 这个够大，记下来
        n = n->rb_left;      // 但也许还有更小的够大块 → 往左找
    } else if (size > buffer_size) {
        n = n->rb_right;     // 太小，往右找更大的
    } else {
        best_fit = n;        // 完美匹配
        break;
    }
}
```

**算法本质**：这是一棵按 `buffer_size` 排序的红黑树。搜索路径是「找最小的、但 ≥ size 的块」——标准 best-fit。

| 策略 | 优点 | 缺点 |
| --- | --- | --- |
| first-fit | 最快 | 小请求会切碎前面的大块 |
| **best-fit（binder 采用）** | 碎片最少 | 搜索 O(log n)，但可能留下大量微小残块 |
| worst-fit | 残块大，可复用 | 大块迅速耗尽 |

**为什么 binder 选 best-fit**：binder 事务大小分布是「大量小事务 + 少量大事务」。best-fit 让小事务尽量塞进已有的小空洞，保护大块不被切碎——这对「大 Bitmap 传输」场景至关重要。

**`BUG_ON(!buffer->free)` 的含义**：`free_buffers` 树里只应该有 `free == 1` 的块。如果出现 `free == 0`，说明「分配时忘记从空闲树摘除」——这是内核自身 bug，`BUG_ON` 直接触发崩溃报告，而不是悄悄产生错误结果。

---

### 3.3 失败时的诊断日志：为什么值得看

```c
if (best_fit == NULL) {                              // :453
    size_t allocated_buffers = 0, largest_alloc_size = 0, total_alloc_size = 0;
    size_t free_buffers = 0, largest_free_size = 0, total_free_size = 0;

    // 遍历 allocated_buffers 统计（:461-470）
    // 遍历 free_buffers 统计（:471-480）

    binder_alloc_debug(BINDER_DEBUG_USER_ERROR,
        "%d: binder_alloc_buf size %zd failed, no address space\n",
        alloc->pid, size);
    binder_alloc_debug(BINDER_DEBUG_USER_ERROR,
        "allocated: %zd (num: %zd largest: %zd), free: %zd (num: %zd largest: %zd)\n",
        total_alloc_size, allocated_buffers, largest_alloc_size,
        total_free_size, free_buffers, largest_free_size);
    return ERR_PTR(-ENOSPC);
}
```

**这段日志是排查「明明还有空间却分配失败」的关键**：
- `largest_free_size < size` → 空间被切碎了，碎片化严重
- `total_free_size` 很大但 `largest_free_size` 很小 → 典型碎片问题
- `allocated_buffers` 数量异常多 → 可能有泄漏（事务没释放）

**碎片化的成因**：binder 的 buffer 是**先进先出**释放的（用户态 `BC_FREE_BUFFER` 按事务顺序），如果长事务和短事务交错，就会产生「空洞无法合并」的情况——因为中间的块还在用。

---

### 3.4 按需映射页：`binder_update_page_range`

```c
has_page_addr = (void __user *)
    (((uintptr_t)buffer->user_data + buffer_size) & PAGE_MASK);   // :495
end_page_addr =
    (void __user *)PAGE_ALIGN((uintptr_t)buffer->user_data + size);
if (end_page_addr > has_page_addr)
    end_page_addr = has_page_addr;

ret = binder_update_page_range(alloc, 1,                          // :506 分配
        (void __user *)PAGE_ALIGN((uintptr_t)buffer->user_data),
        end_page_addr);
```

**作用**：binder 的 1MB 是**虚拟地址空间**，物理页按需分配。只有真正被写到的页才会 `alloc_page` 并映射。

**为什么这样设计**：
- 每个进程 mmap 1MB，但实际用量可能只有几十 KB
- 如果一次性分配 1MB 物理页，100 个进程就是 100MB 白占
- 按需分配后，物理占用 ≈ 实际使用量

**`PAGE_ALIGN` / `PAGE_MASK` 的作用**：把起止地址对齐到页边界，传给 `binder_update_page_range` 的必须是完整页。

---

### 3.5 切分：为什么需要新建 `binder_buffer`

```c
if (buffer_size != size) {                        // :507
    struct binder_buffer *new_buffer;
    new_buffer = kzalloc(sizeof(*buffer), GFP_KERNEL);   // :510
    if (!new_buffer) {
        pr_err("%s: %d failed to alloc new buffer struct\n", __func__, alloc->pid);
        goto err_alloc_buf_struct_failed;
    }
    new_buffer->user_data = (u8 __user *)buffer->user_data + size;  // :517
    list_add(&new_buffer->entry, &buffer->entry);                   // :518
    new_buffer->free = 1;
    binder_insert_free_buffer(alloc, new_buffer);                   // :522
}

rb_erase(best_fit, &alloc->free_buffers);        // :525
buffer->free = 0;
buffer->allow_user_free = 0;
binder_insert_allocated_buffer_locked(alloc, buffer);  // :528
```

**流程**：命中一个比请求大的空闲块时
1. 新建一个 `binder_buffer` 表示「用掉 size 之后剩下的部分」
2. 剩余部分的起始地址 = 原地址 + size
3. 把剩余部分标 free、插回空闲树
4. 原块从空闲树摘除、标 allocated、插入已分配树

**为什么不用「原地缩小」而是「新建结构」**：`binder_buffer` 是不可变的结构（插入红黑树后修改 size 会破坏排序）。新建一个表示剩余部分更安全，代价是一次 `kzalloc`（约 80 字节）。

**`allow_user_free = 0` 的意义**：分配时先禁止用户释放。只有当数据真正投递完成、用户态收到后，才会在 `binder_thread_read` 里置 `allow_user_free = 1`。这防止了"数据还没送出去就被释放"的竞争。

---

### 3.6 async 空间记账与 spammer 检测

```c
buffer->pid = pid;
if (is_async) {
    alloc->free_async_space -= size;                    // :538
    binder_alloc_debug(BINDER_DEBUG_BUFFER_ALLOC_ASYNC,
             "%d: binder_alloc_buf size %zd async free %zd\n",
              alloc->pid, size, alloc->free_async_space);
    if (alloc->free_async_space < alloc->buffer_size / 10) {   // :542
        /*
         * Start detecting spammers once we have less than 20%
         * of async space left (which is less than 10% of total
         * buffer size).
         */
        debug_low_async_space_locked(alloc, pid);       // :548
    }
}
```

**注意注释里的数学**：`buffer_size / 10` 是**总空间的 10%**，而 async 空间总量是总空间的 **20%**（一半）。所以「async 剩余 < 总 10%」等价于「async 已用掉 > async 总量的一半」——注释写的是 `less than 20% of async space left`，指的是 async 剩余不足 20%（即 async 总量的 20%，也就是总空间的 4%）。

> 这段注释的措辞容易看错。准确换算：
> - async 总量 = `buffer_size / 2` = 总空间 50%
> - 阈值 = `buffer_size / 10` = 总空间 10%
> - 所以触发条件是「async 剩余 < 总空间 10%」，即「async 已用 > 总空间 40%」，也就是**async 空间用了 80% 以上**

**`debug_low_async_space_locked` 的作用**：开始记录是该 pid 在大量发 oneway 事务。这是排查「某个应用疯狂发 oneway 把 binder 打满」的入口。

**归还**：`binder_free_buf` 里 `alloc->free_async_space += buffer_size;`（`:673`）。

---

### 3.7 线程池伸缩：`BR_SPAWN_LOOPER`

[`kernel/drivers/android/binder.c:4537`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4537)

```c
binder_inner_proc_lock(proc);
if (proc->requested_threads == 0 &&
    list_empty(&thread->proc->waiting_threads) &&
    proc->requested_threads_started < proc->max_threads &&
    (thread->looper & (BINDER_LOOPER_STATE_REGISTERED |
                       BINDER_LOOPER_STATE_ENTERED)) /* the user-space code fails to */
                       /*spawn a new thread if we leave this out */) {
    proc->requested_threads++;
    binder_inner_proc_unlock(proc);
    binder_debug(BINDER_DEBUG_THREADS,
                 "%d:%d BR_SPAWN_LOOPER\n", proc->pid, thread->pid);
    if (put_user(BR_SPAWN_LOOPER, (uint32_t __user *)buffer))
        return -EFAULT;
    binder_stat_br(proc, thread, BR_SPAWN_LOOPER);
} else
    binder_inner_proc_unlock(proc);
```

**四个条件的含义**（必须同时成立）：

| 条件 | 含义 | 为什么需要 |
| --- | --- | --- |
| `requested_threads == 0` | 当前没有「已请求未报到」的线程 | 避免重复请求导致线程爆炸 |
| `list_empty(&waiting_threads)` | 没有空闲线程在等活 | 有闲线程就不必新增 |
| `requested_threads_started < max_threads` | 还没到上限 | 遵守用户态设定的上限 |
| `looper & (REGISTERED \| ENTERED)` | 当前线程已在正常 looper 状态 | 见下 |

**最后一个条件为什么要**：注释原话是 `the user-space code fails to spawn a new thread if we leave this out`。意思是：如果驱动在**非 looper 线程**上（比如正在做 ioctl 的普通线程）发 `BR_SPAWN_LOOPER`，用户态会在错误的上下文里处理这个请求，导致新线程起不来。加上这个条件保证「只在已经进入 looper 循环的线程上请求」。

**计数器语义**：

```
requested_threads          已请求、尚未报到的线程数
requested_threads_started  已报到、正在运行的线程数
max_threads                上限（用户态通过 BINDER_SET_MAX_THREADS 设定）

不变量：requested_threads_started <= max_threads
新请求：requested_threads++
报到时（BC_REGISTER_LOOPER）：requested_threads--, requested_threads_started++
```

**`max_threads` 的默认值与设定**：

```c
case BINDER_SET_MAX_THREADS: {                       // binder.c:5017
    u32 max_threads;
    if (copy_from_user(&max_threads, ubuf, sizeof(max_threads))) {
        ret = -EINVAL;
        goto err;
    }
    binder_inner_proc_lock(proc);
    proc->max_threads = max_threads;                 // :5026
    binder_inner_proc_unlock(proc);
    break;
}
```

**内核侧没有默认值**——`binder_proc` 分配时 `max_threads` 为 0，必须由用户态显式设。这就是为什么：
- `DEFAULT_MAX_BINDER_THREADS = 15` 是 **libbinder 的常量**（`ProcessState.cpp:50`），用户态调 `BINDER_SET_MAX_THREADS` 时才传给内核
- system_server 的 `sMaxBinderThreads = 31`（[`SystemServer.java:481`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L481)）也是用户态设定

> **实测对照**（本机 barbet）：system_server 活跃 `binder:` 线程 **28** 个，上限 31。
> 28 < 31 说明还能扩容；如果长期贴着 31，说明线程池打满，可能出现事务排队。

---

### 3.8 `BC_REGISTER_LOOPER` 的计数

[`binder.c:3894`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3894) 的状态机（详见 04k2 §3.3）：

```c
} else {
    proc->requested_threads--;              // 请求已满足
    proc->requested_threads_started++;      // 新线程计入已启动
}
thread->looper |= BINDER_LOOPER_STATE_REGISTERED;
```

**这里有个容易忽略的点**：`requested_threads--` 只在这里发生。如果用户态收到 `BR_SPAWN_LOOPER` 但**没有**调 `BC_REGISTER_LOOPER`（比如起线程失败），`requested_threads` 会一直保持 > 0，导致**后续再也不会请求新线程**——线程池永久卡死。

**排查线索**：`/dev/binderfs/binder_logs/proc/<pid>` 里如果看到 `requested_threads > 0` 且长时间不变，就是这个情况。

---

## 4. 关键数据结构 / 线程模型

### 4.1 两棵树的分工

| 树 | 排序键 | 用途 |
| --- | --- | --- |
| `free_buffers` | `buffer_size` | best-fit 搜索 |
| `allocated_buffers` | 地址（`user_data`） | 释放时找相邻块合并 |

**为什么用不同排序键**：分配要按大小找（best-fit），释放要按地址找邻居（合并相邻空闲块）。两个需求不兼容，必须两棵树。

### 4.2 一次分配的形状变化

```
初始：  [========== 1MB 空闲 ==========]

请求 64KB：
        [64KB 用][----- 960KB 空闲 -----]
                  ↑ 新建 binder_buffer 表示剩余

请求 32KB：
        [64KB 用][32KB 用][--- 928KB 空闲 ---]

释放 64KB：
        [64KB 空闲][32KB 用][--- 928KB 空闲 ---]
        ↑ 不会自动与前后的空闲块合并（中间的 32KB 还在用）

释放 32KB：
        [========== 1MB 空闲 ==========]
        ↑ binder_free_buf 检测到前后都是空闲，合并
```

**合并逻辑**在 `binder_free_buf`（`binder_alloc.c`）里，会检查前驱和后继是否 free，是则合并。

### 4.3 空间上限的三层

| 层 | 值（本机） | 判断位置 |
| --- | --- | --- |
| 总地址空间 | 1MB | mmap 大小 |
| async 累计上限 | 512KB（一半） | [`binder_alloc.c:431`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L431) |
| 低空间告警 | 剩 10% 总空间触发 spammer 检测 | [`binder_alloc.c:542`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L542) |

### 4.4 线程池参数

| 参数 | 位置 | 本机实测 |
| --- | --- | --- |
| libbinder 默认上限 | `ProcessState.cpp:50`（15） | — |
| system_server 上限 | [`SystemServer.java:481`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L481)（31） | 活跃 28 |
| servicemanager | 单线程 looper | 0 个 binder 线程 |

---

## 5. 排查手段

### 5.1 看某进程的 buffer 使用

```bash
# 需要 binderfs 挂载时带 stats=global
adb shell mount | grep binder
adb shell cat /dev/binderfs/binder_logs/proc/<pid>
```

关键字段：
- `free async space`：剩余 async 空间
- `requested threads` / `requested threads started`：线程池状态
- `active transactions` / `active nodes`

### 5.2 打开分配调试日志

```bash
# 如果内核编译时开了 BINDER_DEBUG_BUFFER_ALLOC，可用 debugfs 打开
adb shell "echo 1 > /sys/kernel/debug/binder/state"
# 或看 dmesg
adb shell dmesg | grep -i "binder_alloc"
```

### 5.3 常见异常判据

| 现象 | 内核原因 | 看哪里 |
| --- | --- | --- |
| `TransactionTooLargeException` | async 空间耗尽 `:431` | `free async space` |
| 分配失败但总空闲够 | 碎片化（best-fit 找不到） | `:453` 的诊断日志 |
| 线程池卡死不再扩容 | `requested_threads` 卡住 | `proc/<pid>` 的 requested threads |
| 频繁 `-ESRCH` | 目标进程正死 | 检查 service 是否崩溃 |

### 5.4 复现碎片问题

```bash
# 思路：交替发大小差异悬殊的 oneway 事务
# 小事务塞进大空洞留下小残块，大事务找不到连续空间
# 观察 dmesg 里的 "no address space" 与 free: ... largest: ...
```

---

## 6. 与其他流程的衔接

### 6.1 H-BINDER-USED-BY-ACTIVITY（in ← FLOW-04K2）

本文档是 04k2 §3.4「阶段 4」的展开。`binder_transaction` 调用 `binder_alloc_new_buf` 时传的 `is_async` 参数决定了是否受 512KB 限制：

```c
t->buffer = binder_alloc_new_buf(&target_proc->alloc,
                                 tr->data_size, tr->offsets_size, extra_buffers_size,
                                 !reply && (t->flags & TF_ONE_WAY),   // ← is_async
                                 current->tgid);
```

**`!reply && (t->flags & TF_ONE_WAY)`** 的含义：只有「非回复」且「标记 oneway」的事务才算 async。回复事务永远不受 async 限制——否则服务端回复大结果时会莫名失败。

### 6.2 三份内核文档的分工

| 文档 | 内容 |
| --- | --- |
| 04k1 | 数据结构、mmap、binderfs、地址空间布局 |
| 04k2 | 一次事务的函数级调用链、一次拷贝的确切位置 |
| **04k3（本文）** | 缓冲区分配（best-fit）、async 限制、线程池伸缩 |

**建议阅读顺序**：04k1（对象是什么）→ 04k2（怎么跑一次）→ 04k3（资源怎么管）。

---

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `binder_alloc_new_buf` | [`kernel/drivers/android/binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) | 分配入口 |
| `binder_alloc_get_vma` 检查 | [`kernel/drivers/android/binder_alloc.c:401`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L401) | VMA 已销毁 → -ESRCH |
| `data_offsets_size` 计算 | [`kernel/drivers/android/binder_alloc.c:412`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L412) | ALIGN 累加 |
| 溢出检查（第一处） | [`kernel/drivers/android/binder_alloc.c:415`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L415) | 防无符号回绕 |
| 溢出检查（第二处） | [`kernel/drivers/android/binder_alloc.c:423`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L423) | 防 extra_buffers_size 溢出 |
| 零长 buffer 补齐 | [`kernel/drivers/android/binder_alloc.c:429`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L429) | 保证唯一地址 |
| async 空间检查 | [`kernel/drivers/android/binder_alloc.c:431`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L431) | 超过一半 → -ENOSPC |
| `while (n)` best-fit 主循环 | [`kernel/drivers/android/binder_alloc.c:438`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L438) | 红黑树搜索：size 小走左、大走右 |
| 失败诊断日志 | [`kernel/drivers/android/binder_alloc.c:453`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L453) | 统计碎片情况 |
| `binder_update_page_range` 调用 | [`kernel/drivers/android/binder_alloc.c:506`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L506) | 按需映射物理页 |
| 切分新建 buffer | [`kernel/drivers/android/binder_alloc.c:510`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L510) | 剩余部分 |
| 剩余块插回空闲树 | [`kernel/drivers/android/binder_alloc.c:522`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L522) | `binder_insert_free_buffer` |
| `rb_erase(best_fit)` | [`kernel/drivers/android/binder_alloc.c:525`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L525) | 从空闲树摘除 |
| 插入已分配树 | [`kernel/drivers/android/binder_alloc.c:528`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L528) | `binder_insert_allocated_buffer_locked` |
| async 空间记账 | [`kernel/drivers/android/binder_alloc.c:538`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L538) | `free_async_space -= size` |
| 低空间告警阈值 | [`kernel/drivers/android/binder_alloc.c:542`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L542) | 剩余 < buffer_size/10 |
| spammer 检测 | [`kernel/drivers/android/binder_alloc.c:548`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L548) | `debug_low_async_space_locked` |
| async 空间归还 | [`kernel/drivers/android/binder_alloc.c:673`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L673) | `free_async_space += buffer_size` |
| `binder_insert_free_buffer` | [`kernel/drivers/android/binder_alloc.c:76`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L76) | 空闲块入树 |
| `binder_insert_allocated_buffer_locked` | [`kernel/drivers/android/binder_alloc.c:109`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L109) | 已分配块入树 |
| `binder_select_thread_ilocked` | [`kernel/drivers/android/binder.c:1039`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L1039) | 选空闲线程 |
| `BR_SPAWN_LOOPER` 四条件 | [`kernel/drivers/android/binder.c:4537`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4537) | 线程池扩容判定 |
| `proc->requested_threads++` | [`kernel/drivers/android/binder.c:4545`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4545) | 记录请求 |
| `BINDER_SET_MAX_THREADS` | [`kernel/drivers/android/binder.c:5017`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L5017) | 设置线程上限 |
| `proc->max_threads = max_threads` | [`kernel/drivers/android/binder.c:5026`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L5026) | 生效 |
| `BC_REGISTER_LOOPER` 计数更新 | [`kernel/drivers/android/binder.c:3906`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L3906) | requested-- / started++ |
| `binder_alloc_mmap_handler` | [`kernel/drivers/android/binder_alloc.c:734`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L734) | buffer_size 来源 |
| `alloc->free_async_space` 初始化 | [`kernel/drivers/android/binder_alloc.c:772`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L772) | = buffer_size / 2 |
