---
doc_id: FLOW-04
title: 一次 Binder 事务的完整路径（native + Java 双侧）
owner: flow-binder
status: done
confidence: high
scope_in:
  - "servicemanager 启动、becomeContextManager、句柄 0 的特殊地位"
  - "addService / getService / checkService / waitForService 的完整往返"
  - "客户端 transact → BC_TRANSACTION → 驱动 → BR_TRANSACTION → onTransact 逐层函数"
  - "一次拷贝的实现（mmap 大小、为什么只需一次）"
  - "Binder 线程池默认值、BR_SPAWN_LOOPER 扩容、线程耗尽的后果"
  - "oneway 与 sync 在实现上的分叉点"
  - "linkToDeath / binderDied 的注册与触发路径"
  - "驱动侧数据结构组织与事务缓冲区耗尽（TransactionTooLargeException）"
  - "Java 层 Binder / BinderProxy / Stub / Proxy 与 native 层的对应关系"
scope_out:
  - "具体业务接口的语义（IActivityManager、ISurfaceComposer 等方法含义）"
  - "RPC binder（socket/TLS 传输）与 hwbinder / vndbinder 的差异细节"
  - "内核 binder 驱动的源码级实现（本树未收录，见 open_questions）"

entry_anchor: "defaultServiceManager @ frameworks/native/libs/binder/IServiceManager.cpp:147"
exit_anchor: "execTransact @ frameworks/base/core/java/android/os/Binder.java:1425"

handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-APP-TO-BINDER"
    from: "应用进程首次调用 Process.getServiceManager/获取系统服务"
    to: "servicemanager 收到 getService 请求"
  - peer: FLOW-01
    direction: in
    anchor_id: "H-INIT-TO-BINDER"
    from: "init 挂载 binderfs 并拉起 servicemanager"
    to: "defaultServiceManager() 获取 servicemanager 句柄"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BINDER-USED-BY-ACTIVITY"
    from: "Binder 事务机制（双向：AMS↔App 的 IApplicationThread / IActivityManager）"
    to: "Activity 启动中所有跨进程调用"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-BINDER-USED-BY-RENDER"
    from: "Binder 事务机制（App↔SF 的 vsync 请求、BufferQueue 的 IGraphicBufferProducer）"
    to: "渲染链路中所有跨进程调用"
  - peer: CONN-BLE
    direction: out
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder/AIDL 机制就绪，可跨进程访问硬件服务"
    to: "连接层（BLE/Thread/UWB）经 AIDL 与 HAL 交互"
  - peer: CONN-THREAD
    direction: out
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder/AIDL 机制就绪，可跨进程访问硬件服务"
    to: "Thread 服务经 AIDL 与 ot-daemon 交互"
  - peer: CONN-UWB
    direction: out
    anchor_id: "H-FLOW04-TO-CONN"
    from: "Binder/AIDL 机制就绪，可跨进程访问硬件服务"
    to: "UWB 服务经 IUwbChip AIDL 下发 UCI 字节流"

open_questions:
  - "【已解决】Q7 的结构体字段布局原先只能靠符号表间接确认；现已拉取内核源码 android-4.19-stable（4.19.325，与本机 4.19.294 同一 4.19.y 线），binder_proc / binder_thread / binder_node / binder_ref 的完整字段已在 04k1-binder-kernel-arch.md 逐字段核实。仅剩 31 个次版本之间的字段增删未逐一 diff。"
  - "「一次拷贝」的落点是 binder_alloc 从接收进程 mmap 区里切 buffer。本树没有 binder_alloc.c，无法逐行核实 binder_alloc_new_buf 的分配算法（best-fit / LRU）与 async 缓冲区切分比例。System.map:43120 只证明该符号存在。"
  - "BR_SPAWN_LOOPER 的触发策略（何时判定『没有空闲线程』、是否受 requested_threads 与 max_threads 双计数约束）在内核侧，本树无源码。用户态只能确认收到后无条件 spawnPooledThread（IPCThreadState.cpp:1495-1496）。"
  - "async（oneway）事务的缓冲区上限是否固定为 mmap 总量的一半，未在本树找到可引用源码或常量。BinderfsStatsReader 的测试夹具（BinderfsStatsReaderTest.java:55-57）出现 free async space 520192（≈1MB/2）与 62 两个值，但夹具是手写字符串，不能当作实现证据。"
  - "DEFAULT_MAX_BINDER_THREADS = 15 的取值理由在本树没有任何注释说明（ProcessState.cpp:50 只有裸宏），无法给出设计依据，只能陈述事实。"
  - "servicemanager 的 SELinux 访问控制（Access::canFind/canAdd 最终落到 selinux_check_access）实现在 libselinux，本树未收录源码，`find`/`add` 的具体策略名与 sepolicy 文件未逐条核实。"
  - "binderfs 的 stats 文件格式（free async space / requested threads 等字段）取自 BinderfsStatsReaderTest.java 的手写夹具与内核文档字符串，本树无内核侧格式化代码可对照。"
---

## 1. 一句话总览

一次 Binder 事务 = 客户端把参数序列化进自己地址空间的一块 Parcel，通过 `ioctl(BINDER_WRITE_READ)` 把这块内存的**用户态地址**告诉驱动，驱动在**目标进程预先 mmap 的那 1MB 区域**里切一块 buffer、把数据拷进去一次，然后把 `BR_TRANSACTION`（携带该 buffer 在目标进程地址空间里的指针）入队到目标进程某个 binder 线程；目标线程 `executeCommand` 拿到 `BR_TRANSACTION`，用 `ipcSetDataReference` 直接接管这块内核/目标进程共享的 buffer（零拷贝），调 `BBinder::transact` → `onTransact` 执行业务；同步事务再走一次 `BC_REPLY` 把返回值沿同一条路送回，oneway 事务则在收到 `BR_TRANSACTION_COMPLETE` 时就返回、服务端不回复。

整条链路上真正跨进程拷贝数据的只有**驱动里那一次**：客户端用户态 → 目标进程 mmap 区。这就是「一次拷贝」的全部含义，它靠的是「接收方 mmap、发送方只需给出地址」这一非对称设计。

## 2. 时序图

### 2.1 同步事务（transact → BR_TRANSACTION → BC_REPLY → BR_REPLY）

![04-binder-ipc 流程图 1](./images/04-binder-ipc-fig1.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端线程<br/>BpBinder + IPCThreadState
    participant KD as 内核 /dev/binder
    participant S as 服务端 binder 线程<br/>IPCThreadState + BBinder

    C->>C: BpBinder::transact() 稳定性校验<br/>flags 去掉 FLAG_PRIVATE_VENDOR
    C->>C: IPCThreadState::transact(): flags |= TF_ACCEPT_FDS
    C->>C: writeTransactionData(BC_TRANSACTION)<br/>只写 data 的用户态指针/长度
    C->>KD: ioctl(BINDER_WRITE_READ)<br/>write_buffer 里是 BC_TRANSACTION + binder_transaction_data

    KD->>KD: binder_transaction()<br/>按 handle 找到目标 binder_ref→binder_node→binder_proc<br/>在该 proc 的 mmap 区 binder_alloc_new_buf()<br/>copy_from_user 一次，把 flat_binder_object 的<br/>handle 换成目标侧的 ptr/cookie
    KD-->>C: BR_TRANSACTION_COMPLETE（仅表示「已入队」）
    KD->>S: 挂到目标 binder_thread 的 todo 链表并唤醒
    C->>C: waitForResponse() 循环 talkWithDriver 等回复

    S->>S: talkWithDriver() → 读到 BR_TRANSACTION
    S->>S: executeCommand(BR_TRANSACTION)<br/>mCallingPid/Uid = tr.sender_pid/sender_euid<br/>Parcel::ipcSetDataReference 接管 buffer
    S->>S: BBinder::transact() → onTransact()（业务代码）
    S->>S: reply Parcel 已填好，buffer.setDataSize(0) 提前释放请求 buffer
    S->>KD: sendReply(): writeTransactionData(BC_REPLY)
    KD->>KD: 在客户端 proc 的 mmap 区分配 reply buffer 并拷贝
    KD-->>C: BR_REPLY（tr.data.ptr.buffer 指向客户端 mmap 区）
    C->>C: ipcSetDataReference 接管 reply，transact() 返回
    S->>KD: reply 用完 → BC_FREE_BUFFER
    C->>KD: reply 用完 → BC_FREE_BUFFER
```

</details>

### 2.2 oneway 事务（FLAG_ONEWAY：发完即走、服务端不回）

![04-binder-ipc 流程图 2](./images/04-binder-ipc-fig2.png)

<details>
<summary>mermaid 源码（点击展开，手机端可不看）</summary>

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端线程
    participant KD as 内核 /dev/binder
    participant S as 服务端 binder 线程

    C->>C: AIDL Proxy: reply 传 null<br/>flags = FLAG_ONEWAY
    C->>C: IPCThreadState::transact()<br/>(flags & TF_ONE_WAY) != 0 → 不进 waitForResponse(reply) 分支
    C->>KD: BC_TRANSACTION（tr.flags 含 TF_ONE_WAY）
    KD->>KD: binder_transaction()：TF_ONE_WAY 不建立<br/>等待回复的 transaction_stack 关联
    KD-->>C: BR_TRANSACTION_COMPLETE
    Note over C: waitForResponse(nullptr,nullptr)<br/>case BR_TRANSACTION_COMPLETE → goto finish<br/>调用者立刻返回
    KD->>S: 入队 todo，唤醒（同步事务同样入队，差别在回复）

    S->>S: executeCommand(BR_TRANSACTION) 同一套代码
    S->>S: onTransact() 执行业务
    alt tr.flags & TF_ONE_WAY
        S->>S: 不调用 sendReply()<br/>error != OK 时只打 "results ... will be dropped"
    else 同步
        S->>KD: sendReply(BC_REPLY)
    end
    Note over C,S: oneway 的返回值为空、异常被丢弃<br/>发送过多时驱动回 BR_ONEWAY_SPAM_SUSPECT
```

</details>

## 3. 分阶段详解

### 3.1 阶段零（前置）：init 建节点、servicemanager 抢注句柄 0

**做什么**：`init` 在 `on init` 段挂 binderfs 并把 `/dev/binder` 软链出来；随后 `on late-init` 里 `start servicemanager`（先于 `trigger zygote-start`）。servicemanager 打开驱动、把自己注册成 context manager，于是**句柄 0 在全系统唯一地指向它**。

**关键代码**：
- [`system/core/rootdir/init.rc:260`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L260) `mount binder binder /dev/binderfs stats=global`；`:266` `symlink /dev/binderfs/binder /dev/binder`
- [`system/core/rootdir/init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) `start servicemanager`，而 zygote 在 `:558` 才 `trigger zygote-start`、`:1087` `start zygote`
- [`frameworks/native/cmds/servicemanager/main.cpp:137`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L137) `ProcessState::initWithDriver(driver)`
- [`frameworks/native/cmds/servicemanager/main.cpp:149`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L149) `ps->becomeContextManager()` → [`ProcessState.cpp:215`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L215) `ioctl(BINDER_SET_CONTEXT_MGR_EXT, &obj)`
- [`frameworks/native/cmds/servicemanager/main.cpp:148`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L148) `setTheContextObject(manager)`：让**本进程内**对句柄 0 的调用直接落到 `manager` 对象上（[`IPCThreadState.cpp:1413`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1413) 的 `the_context_object->transact` 分支）
- [`frameworks/native/cmds/servicemanager/main.cpp:159`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L159) `SetProperty("servicemanager.ready", "true")`

**为什么这样设计**：Binder 没有「先有鸡还是先有蛋」的解法——要查服务就得先有服务管理器。用「编号 0 的句柄天然指向 context manager」把这个自举问题硬编码掉：客户端不需要知道任何名字，`getContextObject(nullptr)`（[`ProcessState.cpp:156`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L156) → `getStrongProxyForHandle(0)`，`:312`）就能拿到 SM。而 `becomeContextManager` 用 `BINDER_SET_CONTEXT_MGR_EXT` 而不是老的 `BINDER_SET_CONTEXT_MGR`，是为了顺带声明 `FLAT_BINDER_FLAG_TXN_SECURITY_CTX`，让 SM 能收到 caller 的 SELinux SID。

**注意**：servicemanager 把线程池上限设成 0（[`main.cpp:138`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L138) `setThreadPoolMaxThreadCount(0)`），并且不用 `startThreadPool` 而用 `setupPolling`（`:45`）+ `Looper` 单线程跑（`:126` 之后的 `looper->pollAll(-1)`）。它刻意保持单线程，避免多线程下 `mNameToService` 的并发问题。

### 3.2 阶段一：`defaultServiceManager()` —— 硬等 ready 属性

**做什么**：进程首次需要 SM 时，`defaultServiceManager()` 先**死等** `servicemanager.ready == true`，再取句柄 0，再包一层 `ServiceManagerShim`。

**关键代码**：
- [`frameworks/native/libs/binder/IServiceManager.cpp:147`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L147) `defaultServiceManager()`
- `:154` `while (!WaitForProperty("servicemanager.ready", "true", 1s))` —— 每 1 秒重试，无上限
- `:162` `interface_cast<AidlServiceManager>(ProcessState::self()->getContextObject(nullptr))`
- `:169` `gDefaultServiceManager = sp<ServiceManagerShim>::make(sm)`

**为什么这样设计**：这句 `WaitForProperty` 是「servicemanager 必须先于所有 binder 客户端就绪」的**代码级证据**，不是约定俗成。只靠句柄 0 是不够的：驱动允许在 context manager 尚未注册时先创建 BpBinder 代理（[`ProcessState.cpp:335-359`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L335-L359) 甚至为此打了一次 dummy `PING_TRANSACTION` 探活（[`ProcessState.cpp:354`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L354)）），但拿到的代理不可用。用系统属性把「进程已起来」和「已注册为 context manager」这两件事绑定，且属性由 SM 自己在注册**之后**才 set（[`main.cpp:149`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L149) 在 `:159` 之前），顺序严格。注意这段只在 `__BIONIC__ && !__ANDROID_VNDK__` 下编译，vndservicemanager 客户端不走这个等待。

`ServiceManagerShim` 这一层的存在是为了兼容：AIDL 的 `IServiceManager` 只有 `checkService`，而老 API 有 `getService`/`waitForService`，shim 在用户态补齐语义（见 3.3）。

### 3.3 阶段二：`addService` —— 服务注册的完整往返

**做什么**：服务端进程把本地 `BBinder` 的强引用交给 SM，SM 存进 `mNameToService` 表，并对该 binder `linkToDeath`，以便服务进程猝死时自动摘除表项。

**关键代码**：
- Java 入口：[`ServiceManager.java:250`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L250) `addService(...)` → `getIServiceManager()`（`:149`，内部 `BinderInternal.getContextObject()` → JNI [`android_util_Binder.cpp:1213`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1213)）
- [`ServiceManagerNative.java:38`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManagerNative.java#L38) `asInterface` 永远返回 `ServiceManagerProxy`（注释写明「ServiceManager is never local」）
- native 侧：[`IServiceManager.cpp:353`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L353) `ServiceManagerShim::addService` → AIDL `addService`
- SM 实现：[`frameworks/native/cmds/servicemanager/ServiceManager.cpp:410`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L410) `addService`
  - `:413` `multiuser_get_app_id(ctx.uid) >= AID_APP` 直接拒（App 不能注册服务）
  - `:417` `mAccess->canAdd(ctx, name)`（SELinux，[`Access.cpp:124`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/Access.cpp#L124)）
  - `:425` `isValidServiceName`（长度 ≤127、字符集受限）
  - `:443` `binder->linkToDeath(sp<ServiceManager>::fromExisting(this))`
  - `:477` `mNameToService[name] = Service{...}`，同名直接覆盖
  - `:485-496` 若有等待者，`handleServiceClientCallback` + 逐个 `cb->onRegistration`

**为什么这样设计**：`linkToDeath` 放在**注册时**而不是查询时，是为了让表项的生命周期自动跟随服务进程——服务死了，SM 立即收到 `binderDied`（`:711`）并 `mNameToService.erase(it)`，不需要任何显式 `removeService`（本树里确实没有这个接口）。这也是为什么同名覆盖要打 `Multiple instances installed?` 的日志（`:461-473`）：正常情况下不该有第二次注册。

App 不能注册服务是硬约束（`:412`），所以应用层永远只能做客户端——这直接决定了 `H-APP-TO-BINDER` 的方向性。

### 3.4 阶段三：`getService` / `checkService` —— 服务查找与懒启动

**做什么**：客户端查表；查不到时 `getService` 会尝试**懒启动**该服务（按需拉起进程），`checkService` 只查不启。

**关键代码**：
- 客户端：[`ServiceManager.java:169`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L169) `getService`（先看 `sCache`，未命中走 `rawGetService`，`:425`）；`:274` `checkService`
- native shim：[`IServiceManager.cpp:300`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L300) `ServiceManagerShim::getService` —— 先 `checkService`，未命中则**在用户态轮询 5 秒**：`:309` `constexpr int64_t timeout = 5000`，`:330` `usleep(1000*sleepTime)`，`sleepTime` 在 `sys.boot_completed` 后是 1000us、之前是 100us（`:322`）
- [`IServiceManager.cpp:344`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L344) `checkService` → AIDL `checkService`
- [`IServiceManager.cpp:376`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L376) `waitForService` —— 另一条路：`registerForNotifications`（`:541`）注册回调后阻塞在 condition_variable 上，靠 SM 主动回调 `onRegistration` 唤醒
- SM 实现：[`ServiceManager.cpp:345`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L345) `getService` → `:351` `checkService` → 二者都汇到 `:357` `tryGetService(name, startIfNotFound)`
  - `:370` 命中则取 `out = service->binder`
  - `:373` `mAccess->canFind(ctx, name)`（[`Access.cpp:120`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/Access.cpp#L120)）
  - `:378` 未命中且 `startIfNotFound` → `tryStartService`（`:737`）
  - `:388` 命中后 `handleServiceClientCallback(...)`，让服务的 `onClients(true)` 及时发出

**为什么这样设计**：`tryGetService` 把「查表」和「懒启动」合成一次 IPC，客户端不需要两次往返。而 `getService` 与 `checkService` 在 SM 侧都 `return Status::ok()`（`:348`、`:354`，注释 "returns ok regardless of result for legacy reasons"）——**「找不到」不是错误，是 nullptr**，这是历史包袱，也是为什么客户端必须自己判空。

`ServiceManagerShim::getService` 的 5 秒轮询同样是兼容层：注释（`:296-299`）明确说「本可以委托给 waitForService，但那会改变某些场景的线程结构、可能破坏 prebuilts」。所以生产路径实际上是**忙等**而不是**回调**。

### 3.5 阶段四：客户端 `transact` —— 从 BpBinder 到 BC_TRANSACTION

**做什么**：把 `(handle, code, flags, data)` 打包成 `binder_transaction_data`，前面缀上 `BC_TRANSACTION` 命令字塞进本线程的 `mOut`，然后 `ioctl` 交给驱动。

**关键代码**：
- [`frameworks/native/libs/binder/BpBinder.cpp:349`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L349) `BpBinder::transact`
  - `:359` `code >= FIRST_CALL_TRANSACTION && <= LAST_CALL_TRANSACTION` 时做 stability 校验（跨 system/vendor 的接口不允许随便调）
  - `:385` `IPCThreadState::self()->transact(binderHandle(), code, data, reply, flags)`
  - `:389` 超过 `LOG_TRANSACTIONS_OVER_SIZE`（[`BpBinder.cpp:62`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L62)，300KB）打 "Large outgoing transaction"
- [`IPCThreadState.cpp:808`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L808) `IPCThreadState::transact`
  - `:816` `flags |= TF_ACCEPT_FDS`（无条件允许传 fd）
  - `:828` `writeTransactionData(BC_TRANSACTION, flags, handle, code, data, nullptr)`
  - `:835` `(flags & TF_ONE_WAY) == 0` 才进回复分支
- [`IPCThreadState.cpp:1214`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1214) `writeTransactionData`
  - `:1229-1232` 填 `tr.data_size = data.ipcDataSize()`、`tr.data.ptr.buffer = data.ipcData()`、`tr.offsets_size = data.ipcObjectsCount()*sizeof(binder_size_t)`、`tr.data.ptr.offsets = data.ipcObjects()`
  - `:1234` 若 `data.errorCheck()` 失败，置 `TF_STATUS_CODE` 并把错误码当 payload 发出去（让服务端也能看到「参数序列化就失败了」）
  - `:1244` `mOut.writeInt32(cmd)` + `:1245` 写整个 `binder_transaction_data`
- [`IPCThreadState.cpp:1091`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1091) `talkWithDriver`
  - `:1105` `outAvail`：只有在「不需要读」或「输入缓冲已读空」时才写，避免边读边写打乱顺序
  - `:1149` `ioctl(mProcess->mDriverFD, BINDER_WRITE_READ, &bwr)`
  - `:1185` 写成功后 `mOut.setDataSize(0)`；`:1190` 读成功后 `mIn.setDataSize(bwr.read_consumed)`
- Parcel 侧：[`Parcel.cpp:1493`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L1493) `writeStrongBinder` → `:252` `flattenBinder`，把 `BBinder*` 写成 `BINDER_TYPE_BINDER` + `binder=getWeakRefs()` + `cookie=local`（`:315-317`），把 `BpBinder*` 写成 `BINDER_TYPE_HANDLE` + `handle`（`:295`）

**为什么这样设计**：`writeTransactionData` 只写**地址**不写数据，是「一次拷贝」的前提。`mOut` 是每线程私有的 `Parcel`（[`IPCThreadState.cpp:969-970`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L969-L970) 初建 256 字节），把多条小命令攒在一起一次 `ioctl` 提交，显著减少系统调用次数——`incStrongHandle`/`decStrongHandle` 这类引用计数命令更是纯攒批（`:888-902`），只有 `flushIfNeeded` 判定「本线程不是 looper 且不在处理事务」时才主动 flush（`:599-611`）。

`TF_ACCEPT_FDS` 无条件置位（`:816`）看起来浪费，但它只是声明「我愿意接收 fd」；真正是否传 fd 由 Parcel 里有没有 `BINDER_TYPE_FD` 对象决定。

### 3.6 阶段五：驱动侧 —— `BC_TRANSACTION` 到 `BR_TRANSACTION`

**做什么**：驱动解析 `BC_TRANSACTION`，把 handle 翻译成目标 `binder_node`，在目标进程的 mmap 区分配 buffer 并**拷一次**数据，修正内部的 binder 对象，然后把 `BR_TRANSACTION` 排进目标线程的 todo。

**关键代码**（本树无驱动源码，以下是可核实的接口契约与符号证据）：
- uapi：[`bionic/libc/kernel/uapi/linux/android/binder.h:215`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L215) `BC_TRANSACTION`、`:194` `BR_TRANSACTION`、`:145` `struct binder_transaction_data`、`:78` `struct binder_write_read`、`:42` `struct flat_binder_object`、`:123` `BINDER_WRITE_READ`
- 命令流格式：`bwr.write_buffer` 起是「4 字节 cmd + 紧随其后的结构体」的串，这正是 [`IPCThreadState.cpp:1244-1245`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1244-L1245) 写出来的形状
- **源码级证据**（已拉取内核源码 `android-4.19-stable` 4.19.325，与本机 4.19.294 同一 4.19.y 线）：[`kernel/drivers/android/binder.c:4811`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L4811) `binder_ioctl_write_read`、`:3648` `binder_thread_write`、`:4189` `binder_thread_read`、`:2946` `binder_transaction`、`:2851` `binder_proc_transaction`；[`kernel/drivers/android/binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) `binder_alloc_new_buf`（详见 04k1 / 04k2 / 04k3 三份内核链路文档）

**为什么这样设计**：`BC_`/`BR_` 前缀是方向约定——`BC_*` 是「用户态 → 驱动」的命令（client→binder），`BR_*` 是「驱动 → 用户态」的返回。同一块 `bwr` 缓冲同时承载写与读，一次 `ioctl` 即可完成「提交请求 + 取回结果」，这是 binder 相对 socket 的关键性能优势（无两次系统调用、无内核态队列拷贝）。

`flat_binder_object` 里的 `binder`/`cookie` 字段是**用户态指针**，驱动把它们改写为目标进程视角的 `ptr`/`cookie`：发 `BINDER_TYPE_BINDER` 时驱动建 `binder_node` 并把 `cookie` 换成 `BBinder*`；收端拿到 `BINDER_TYPE_HANDLE` 时驱动建/复用 `binder_ref` 并分配一个整数 handle。**指针从不跨进程原样传递**，这是安全边界。

### 3.7 阶段六：服务端接收 —— `BR_TRANSACTION` 到 `onTransact`

**做什么**：binder 线程从 `talkWithDriver` 读到 `BR_TRANSACTION`，`executeCommand` 建立「当前调用者身份」上下文，零拷贝接管数据，分发到 `BBinder::transact`。

**关键代码**：
- [`IPCThreadState.cpp:728`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L728) `joinThreadPool`：`:734` 主线程发 `BC_ENTER_LOOPER`、池线程发 `BC_REGISTER_LOOPER`
- [`IPCThreadState.cpp:628`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L628) `getAndExecuteCommand` → `:635` 读一个 int32 命令字 → `:646` `mExecutingThreadsCount++` → `executeCommand(cmd)`
- [`IPCThreadState.cpp:1257`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1257) `executeCommand`，`:1338` `case BR_TRANSACTION`
  - `:1346` `mIn.read(&tr, sizeof(tr))`
  - `:1355` `buffer.ipcSetDataReference(tr.data.ptr.buffer, tr.data_size, offsets, ..., freeBuffer)` —— **不拷贝**，直接引用驱动给的那块内存
  - `:1378-1382` `mCallingPid = tr.sender_pid`、`mCallingUid = tr.sender_euid`、`mCallingSid = tr_secctx.secctx`、`mLastTransactionBinderFlags = tr.flags`
  - `:1400` `if (tr.target.ptr)`：目标是个具体对象，先 `attemptIncStrong` 再 `transact`（`:1405`）
  - `:1413` 否则走 `the_context_object->transact`（句柄 0 的本地快捷路径）
  - `:1419` 同步才 `sendReply`（`:1431`），并在 `:1428` 先把请求 buffer 的 `dataSize` 清 0 提前还空间
- [`Binder.cpp:359`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L359) `BBinder::transact`：先拦下 `PING_TRANSACTION`/`DUMP_TRANSACTION`/`INTERFACE_TRANSACTION` 等系统码，`default` 才 `:392` `onTransact(code, data, reply, flags)`
- [`Binder.cpp:749`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L749) `BBinder::onTransact`：纯虚实现的兜底，`default` 返回 `UNKNOWN_TRANSACTION`（`:802-803`）
- Java 侧接续：[`android_util_Binder.cpp:336`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L336) `JavaBBinder`（是 `BBinder` 子类）→ `:390` `onTransact` → `:406` `env->CallBooleanMethod(mObject, gBinderOffsets.mExecTransact, ...)` → [`Binder.java:1425`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1425) `execTransact` → `:1444` `execTransactInternal` → `:1500` `onTransact`

**为什么这样设计**：`ipcSetDataReference`（[`Parcel.cpp:2678`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L2678)，`:2688` `mData = const_cast<uint8_t*>(data)`）让接收端**直接读驱动 buffer**，只在 `release_func`（[`IPCThreadState.cpp:1585`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1585) `freeBuffer`，`:1596` 写 `BC_FREE_BUFFER`）时才通知驱动回收。这是「一次拷贝」能成立的后半段：数据从没进过服务端的堆。

`mCallingPid/Uid` 保存在 `IPCThreadState`（每线程）而非全局，因为 binder 线程会交替服务不同客户端；`:1453-1461` 在事务结束后逐字段恢复现场，保证嵌套调用（服务端在处理事务时又发起新事务）不串味。

`buffer.setDataSize(0)`（`:1428`）的注释指向 b/238777741：不同步清，客户端可能在收到 reply 后立刻发下一笔事务，而这块空间还没还给客户端。

### 3.8 阶段七：回复返回与收尾

**做什么**：服务端的 `reply` Parcel 通过 `BC_REPLY` 送回；客户端在 `waitForResponse` 里收到 `BR_REPLY`，同样零拷贝接管。

**关键代码**：
- [`IPCThreadState.cpp:977`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L977) `sendReply` → `:981` `writeTransactionData(BC_REPLY, flags, -1, 0, reply, &statusBuffer)` → `:984` `waitForResponse(nullptr, nullptr)`
- [`IPCThreadState.cpp:987`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L987) `waitForResponse`，`:1042` `case BR_REPLY`：`:1051` `reply->ipcSetDataReference(...)`；若 `tr.flags & TF_STATUS_CODE` 则把 payload 当 `status_t` 读出来（`:1058`）
- 错误分支：`:1021` `BR_DEAD_REPLY` → `DEAD_OBJECT`；`:1025` `BR_FAILED_REPLY` → `FAILED_TRANSACTION`；`:1029` `BR_FROZEN_REPLY` → `FAILED_TRANSACTION`
- buffer 回收：[`IPCThreadState.cpp:1585`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1585) `freeBuffer` → `BC_FREE_BUFFER`

**为什么这样设计**：`BR_DEAD_REPLY` 与 `BR_FAILED_REPLY` 分开，是让用户态能区分「对端死了」（可重试/可报 DeadObjectException）和「事务本身失败」（很可能是太大）。这个区分正是 Q8 里 Java 层异常选择的依据。

`TF_STATUS_CODE` 机制（`writeTransactionData:1234` / `waitForResponse:1057`）让「客户端序列化参数就失败」这种错误也能走完整往返、由服务端原样回传，而不是在客户端就地抛异常——保证错误语义一致。

### 3.9 阶段八：oneway 的分叉

**做什么**：`FLAG_ONEWAY` 只是一个 bit，且**恰好等于** `TF_ONE_WAY`（都是 `0x1`），所以从 Java 到驱动全程不用翻译。

**关键代码**：
- 常量：[`IBinder.java:170`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/IBinder.java#L170) `int FLAG_ONEWAY = 0x00000001`；[`include/binder/IBinder.h:79`](../../../../../AOSP/aosp/frameworks/native/include/binder/IBinder.h#L79) `FLAG_ONEWAY = 0x00000001`；[`binder.h:138`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L138) `TF_ONE_WAY = 0x01`
- AIDL 生成：[`system/tools/aidl/generate_java_binder.cpp:797`](../../../../../AOSP/aosp/system/tools/aidl/generate_java_binder.cpp#L797) 加 `IBinder.FLAG_ONEWAY`，`:798` 且 **reply 传 null**；C++ 侧同样 [`generate_cpp.cpp:239`](../../../../../AOSP/aosp/system/tools/aidl/generate_cpp.cpp#L239)
- 客户端：[`IPCThreadState.cpp:835`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L835) `(flags & TF_ONE_WAY) == 0` 才等 reply；否则 `:879` `waitForResponse(nullptr, nullptr)`
- `waitForResponse:1013-1014`：`case BR_TRANSACTION_COMPLETE` 且 `!reply && !acquireResult` → `goto finish`，**这就是 oneway 的返回点**
- 服务端：[`IPCThreadState.cpp:1419`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1419) 同一判断，oneway 分支（`:1432-1451`）不调 `sendReply`，只在 `error != OK` 时打 "results ... will be dropped"

**为什么这样设计**：oneway 的语义是「不关心结果」，因此可以在**驱动确认入队**（而非对端处理完）时就返回，把往返延迟从 2 次跨进程降为 1 次。代价是：返回值必须为空（否则 AIDL 编译期就报错）、异常无法回传（[`Binder.java:1467`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1467) 注释 "If the call was FLAG_ONEWAY then these exceptions disappear into the ether"）、且**没有背压**——所以驱动侧有 oneway spam 检测，[`IPCThreadState.cpp:1008`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1008) `case BR_ONEWAY_SPAM_SUSPECT` 会打 "Process seems to be sending too many oneway calls" 并 dump 调用栈，该特性由 [`ProcessState.cpp:543`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L543) 在 `open_driver` 时开启（`DEFAULT_ENABLE_ONEWAY_SPAM_DETECTION 1`，`:51`）。

注意 Java 侧 `BinderProxy.transact:586` 即使 oneway 也照常调 `transactNative`，只是 `reply` 为 null；`IPCThreadState::transact:853` 会为 `reply == nullptr` 造一个 `Parcel fakeReply`（`:856`）——但 oneway 根本走不到那行。

### 3.10 阶段九：死亡通知的注册与触发

**做什么**：客户端对某个代理 `linkToDeath`，驱动在该 node 的引用计数归零/进程死亡时给所有注册者投递 `BR_DEAD_BINDER`。

**关键代码**：
- native 注册：[`BpBinder.cpp:402`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L402) `linkToDeath` → 首次注册时 `:447` `IPCThreadState::self()->requestDeathNotification(binderHandle(), this)` → `:939` 写 `BC_REQUEST_DEATH_NOTIFICATION`（handle + proxy 指针作为 cookie）
- native 注销：[`BpBinder.cpp:461`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L461) `unlinkToDeath` → `:491` `clearDeathNotification` → [`IPCThreadState.cpp:947`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L947) `BC_CLEAR_DEATH_NOTIFICATION`
- 触发：[`IPCThreadState.cpp:1474`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1474) `case BR_DEAD_BINDER` → `:1476` 取回 `BpBinder*` → `:1477` `proxy->sendObituary()` → 回写 `BC_DEAD_BINDER_DONE`（`:1478`）
- [`BpBinder.cpp:505`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L505) `sendObituary`：`mAlive = 0`，清 obituaries 表，`:525` `clearDeathNotification`，然后 `:547` `reportOneDeath` → `:553` `recipient->binderDied(...)`
- Java 注册：[`BinderProxy.java:629`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L629) `linkToDeath`（同时加进 `mDeathRecipients` 强引用列表，避免被 GC）→ JNI [`android_util_Binder.cpp:1406`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1406) `android_os_BinderProxy_linkToDeath` → 造 `JavaDeathRecipient`（`:571`）→ `:1422` `target->linkToDeath(jdr, NULL, flags)`
- Java 触发：[`android_util_Binder.cpp:607`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L607) `JavaDeathRecipient::binderDied` → [`BinderProxy.java:721`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L721) `sendDeathNotice` → `recipient.binderDied(binderProxy)`
- SM 自己也是重度用户：[`ServiceManager.cpp:443`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L443) 注册时 link，`:711` `binderDied` 里摘表项；`:785` 对 `IServiceCallback` 也 link

**为什么这样设计**：死亡通知的 cookie 是 `BpBinder*` 本身（`requestDeathNotification:943` 用 `writePointer((uintptr_t)proxy)`），驱动只负责原样回传，**不做任何解引用**——所以 BpBinder 在注册期间必须靠 `getWeakRefs()->incWeak(this)`（[`BpBinder.cpp:445`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L445)）保活，否则回传的指针是野指针。`BR_CLEAR_DEATH_NOTIFICATION_DONE`（[`IPCThreadState.cpp:1482`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1482)）才真正 `decWeak`，配对关系严格。

Java 侧有一个版本行为差异（[`android_util_Binder.cpp:585-597`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L585-L597) 注释）：targetSdk ≥ 35 时 JNI 只持弱引用，强引用放在 `BinderProxy.mDeathRecipients`（[`BinderProxy.java:624`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L624)），为的是修 b/298374304 的泄漏；副作用是「代理被 GC 后收不到 binderDied」，日志会明确提示。

### 3.11 阶段十：缓冲区耗尽与 TransactionTooLargeException

**做什么**：每个进程的 binder 事务空间是固定的 ≈1MB。超了就 `BR_FAILED_REPLY`；Java 层再按 parcel 大小决定抛哪个异常。

**关键代码**：
- 空间总量：[`ProcessState.cpp:49`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L49) `#define BINDER_VM_SIZE ((1 * 1024 * 1024) - sysconf(_SC_PAGE_SIZE) * 2)`，`:572` `mmap(nullptr, BINDER_VM_SIZE, PROT_READ, MAP_PRIVATE | MAP_NORESERVE, ...)`
- 失败回传：[`IPCThreadState.cpp:1025`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1025) `case BR_FAILED_REPLY: err = FAILED_TRANSACTION`
- 异常选择：[`android_util_Binder.cpp:936`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L936) `case FAILED_TRANSACTION` → `:937` 打 `!!! FAILED BINDER TRANSACTION !!! (parcel size = %d)` → `:946` `if (canThrowRemoteException && parcelSize > 200*1024)` → `:948` `TransactionTooLargeException`，否则 `DeadObjectException`
- Java 侧静态检查默认关闭：[`Binder.java:93`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L93) `CHECK_PARCEL_SIZE = false`，所以 `:1367` `checkParcel` 里 `:1368` 的 `800*1024` 阈值实际是死代码
- 建议上限（给业务用）：[`IBinder.java:191`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/IBinder.java#L191) `MAX_IPC_SIZE = 64 * 1024`
- 日志预警阈值：[`BpBinder.cpp:62`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L62) 与 [`Binder.cpp:74`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L74) 均为 300KB（只 warning，不拦）

**为什么这样设计**：真正的硬限制是 mmap 总量，而它是**每进程共享、所有并发事务瓜分**的（[`RpcState.cpp:340-342`](../../../../../AOSP/aosp/frameworks/native/libs/binder/RpcState.cpp#L340-L342) 的注释明确写 "The maximum size for regular binder is 1MB for all concurrent transactions"）。所以「单笔 1MB」是误读——两个 600KB 的并发事务就会失败。`BINDER_VM_SIZE` 减掉 2 页是给驱动自己的元数据留位。

`200*1024` 这个阈值（`:946`）是**启发式**而非真实界限，注释（`:940-945`）承认 FAILED_TRANSACTION 也可能来自「事务格式错」「引用了已关闭的 fd」，用小 parcel 区分是为了把「进程死了」和「包太大」分开，避免误报。[`Binder.java:1367`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1367) 那个 800KB 检查默认关闭，是因为它只能拦住单笔、拦不住并发累积，收益低而开销高。

## 4. 关键数据结构 / 线程模型

### 4.1 用户态四个核心对象

| 对象 | 位置 | 职责 |
| --- | --- | --- |
| `ProcessState` | [`ProcessState.cpp:552`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L552) 构造 | 每进程单例。持有 `mDriverFD`、`mVMStart`（mmap 基址）、`mHandleToObject`（handle → BpBinder 表）、线程池计数 |
| `IPCThreadState` | [`IPCThreadState.cpp:955`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L955) 构造 | **每线程**单例（TLS，`self()` 在 `:294`）。持有 `mIn`/`mOut` 两个 Parcel、`mCallingPid/Uid/Sid`、`mPendingStrongDerefs` |
| `BpBinder` | [`BpBinder.cpp:157`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L157) `create` | 远程对象的**客户端代理**，只存一个 `int32_t handle`；引用计数变化会转成 `BC_ACQUIRE`/`BC_RELEASE` 发给驱动 |
| `BBinder` | [`Binder.cpp:359`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L359) | 本地对象的**服务端基类**，`onTransact` 是业务入口 |

关系：`ProcessState` 用 `mHandleToObject`（[`ProcessState.cpp:296`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L296) `lookupHandleLocked`）为每个 handle 缓存唯一 `BpBinder`；`BpBinder::onFirstRef`（`:632`）→ `incStrongHandle` 发 `BC_ACQUIRE`，`onLastStrongRef`（`:647`）→ `decStrongHandle` 发 `BC_RELEASE`，**引用计数是跨进程协商的**，不是纯本地行为。

### 4.2 驱动侧结构（本树无源码，仅列可核实的关系）

| 结构 | 语义 | 本树可核实的证据 |
| --- | --- | --- |
| `binder_proc` | 每个 `open("/dev/binder")` 的进程一份，持有该进程的 mmap 区与 node/ref/thread 红黑树 | `System.map:43023` `print_binder_proc`、`:43097` `_binder_proc_unlock` |
| `binder_thread` | 每个进入 looper 的线程一份，持有 todo 队列 | `System.map:43076/43077` `binder_thread_write/read`、`:43055` `binder_thread_dec_tmpref` |
| `binder_node` | 一个**本地** BBinder 在驱动里的化身，1:1 对应 `BBinder*`（cookie） | `System.map:43028` `print_binder_node_nilocked`、`:43046` `binder_node_release` |
| `binder_ref` | 一个**远程** node 在某个 proc 里的引用，携带整数 handle | `System.map:43050` `binder_proc_dec_tmpref`；handle 语义见 [`ProcessState.cpp:312`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L312) |

组织关系（由用户态行为反推，字段布局未核实）：`binder_proc` 1—N `binder_thread`；`binder_proc` 1—N `binder_ref`；`binder_ref` N—1 `binder_node`；`binder_node` 属于**提供方**的 `binder_proc`。发送时 `handle → 本 proc 的 binder_ref → binder_node → 目标 proc`，这正是 `BINDER_TYPE_HANDLE` 与 `BINDER_TYPE_BINDER` 需要互相转换的原因（[`Parcel.cpp:295`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L295) vs `:315`）。

`binder_proc` 与 mmap 区一一对应，所以「每个进程 1MB」是**按 proc 计**，与线程数无关——这就是 3.11 里并发事务共享空间的根因。

### 4.3 线程池模型

- **默认上限 15**：[`ProcessState.cpp:50`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L50) `DEFAULT_MAX_BINDER_THREADS 15`，在 `open_driver` 里 `:537-538` 通过 `BINDER_SET_MAX_THREADS` 告诉驱动；`ProcessState` 构造时 `:560` `mMaxThreads(DEFAULT_MAX_BINDER_THREADS)`
- **组成**：1 个主线程（`startThreadPool` → `spawnPooledThread(true)`，[`ProcessState.cpp:193`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L193)/`:403`，线程体 `PoolThread` 在 `:66`）+ 最多 15 个**懒创建**线程
- **扩容时机**：驱动发现没有空闲线程可用时回 `BR_SPAWN_LOOPER`（[`binder.h:205`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L205)），用户态在 [`IPCThreadState.cpp:1495-1496`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1495-L1496) 无条件 `mProcess->spawnPooledThread(false)`。**判定逻辑在内核侧**，本树无源码（见 open_questions）
- **可调**：`setThreadPoolMaxThreadCount`（[`ProcessState.cpp:421`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L421)，`:425` `BINDER_SET_MAX_THREADS`），且**只能调大不能调小**（`:422` `LOG_ALWAYS_FATAL_IF(mThreadPoolStarted && maxThreads < mMaxThreads)`）；Java 侧入口 `BinderInternal.setMaxThreads`（`:189`）→ JNI [`android_util_Binder.cpp:1234`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1234)
- **实例值**：servicemanager 用 0（[`main.cpp:138`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L138)，单线程 looper）；system_server 把**上限**调到 **31**（[`SystemServer.java:481`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L481) `sMaxBinderThreads = 31`，`:891` `BinderInternal.setMaxThreads(sMaxBinderThreads)`）
  > **实机实测补充**（barbet，Android 14 eng）：system_server 当前活跃 `binder:` 线程 **28** 个，另有 5 个 `HwBinder:`（属 HIDL/AIDL 硬件服务，不计入 binder 线程池）；servicemanager 实测 **0** 个。
  > 即「31」是**上限**而非即时线程数——线程池按需扩容，不会一开始就起满。
- **进程侧起点**：[`app_main.cpp:83`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L83)（`onStarted`）与 `:96`（`onZygoteInit`）调 `proc->startThreadPool()`

**线程耗尽会怎样**：请求不会丢，会在驱动侧排队；但没有线程去 `read`，队列只能等着。用户态能观测到两件事——(a) `getAndExecuteCommand` 里 `mExecutingThreadsCount >= mMaxThreads` 时记录 `mStarvationStartTimeMs`，恢复后若饥饿超过 100ms 打 `binder thread pool (15 threads) starved for N ms`（[`IPCThreadState.cpp:646-664`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L646-L664)，日志在 `:661`）；(b) `blockUntilThreadAvailable()`（`:614`）显式阻塞等待，`while (mExecutingThreadsCount >= mMaxThreads)` 时打 `Waiting for thread to be free`（`:619`）。system_server 的 Watchdog 就挂在 `Binder.blockUntilThreadAvailable()`（[`Watchdog.java:444`](../../../../../AOSP/aosp/frameworks/base/services/core/java/com/android/server/Watchdog.java#L444)）——**线程池打满时 Watchdog 会一起卡住**，这是设计意图（保证监控线程自己能拿到 binder 线程），但也意味着极端情况下 watchdog 会误判。

### 4.4 Java 层与 native 层的对应关系

| Java | native | 对应关系 |
| --- | --- | --- |
| `android.os.Binder` | `JavaBBinder`（[`android_util_Binder.cpp:336`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L336)，继承 `BBinder`） | Java 对象构造时 [`Binder.java:816`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L816) `mObject = getNativeBBinderHolder()`（`:1391` native 声明）拿到 `JavaBBinderHolder`；`holder->get()` 懒创建 `JavaBBinder` 并 `NewGlobalRef` 回指 Java 对象 |
| `BinderProxy` | `BpBinder` | Java 侧只持 `mNativeData`（[`BinderProxy.java:737`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L737)），指向 `BinderProxyNativeData{sp<IBinder> mObject; sp<DeathRecipientList> mOrgue;}`（[`android_util_Binder.cpp:798-807`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L798-L807)） |
| `IBinder.Stub`（AIDL 生成） | `BnInterface<T>` / `BBinder` | Stub `extends Binder`，因此天然拥有 `JavaBBinder`；`asInterface` 见 [`generate_java_binder.cpp:334`](../../../../../AOSP/aosp/system/tools/aidl/generate_java_binder.cpp#L334) |
| AIDL `Proxy`（生成） | `BpInterface<T>` / `BpBinder` | Proxy 持 `mRemote`（一个 `BinderProxy`），每次方法调用 `mRemote.transact(...)`（[`generate_java_binder.cpp:375`](../../../../../AOSP/aosp/system/tools/aidl/generate_java_binder.cpp#L375) 起） |
| C++ `BnFoo` / `BpFoo` | `BnInterface` / `BpInterface` | 命名规则见 [`system/tools/aidl/aidl_to_cpp_common.h:35-42`](../../../../../AOSP/aosp/system/tools/aidl/aidl_to_cpp_common.h#L35-L42)（CLIENT→`BpFoo`，SERVER→`BnFoo`） |

双向转换的两个总闸：
- Java → native：`ibinderForJavaObject`（[`android_util_Binder.cpp:849`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L849)）——`Binder` 走 `JavaBBinderHolder::get`，`BinderProxy` 走 `mNativeData->mObject`
- native → Java：`javaObjectForIBinder`（`:817`）——若已是 `JavaBBinder` 就直接返回原 Java 对象（`:824-828`），否则按 `nativeData` 去 `BinderProxy.getInstance`（[`BinderProxy.java:448`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L448)）**查重**，保证同一个 `IBinder*` 只对应一个 `BinderProxy`

Java 侧的 `transact` 链路完整对应：`BinderProxy.transact`（[`BinderProxy.java:528`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L528)）→ `transactNative`（`:586`）→ JNI `android_os_BinderProxy_transact`（[`android_util_Binder.cpp:1361`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1361)）→ `target->transact(...)`（`:1388`）→ 之后与 C++ 客户端完全同路。

## 5. 排查手段

1. **先确认是不是 binder 慢**：`adb shell dumpsys binder_calls_stats` 或看 `service_manager_slow` 事件（[`ServiceManager.java:452`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L452) 的 `EventLogTags.writeServiceManagerSlow`）；单个 `getService` 超过阈值会打点，这是最快的入口。
2. **看服务有没有注册上**：`adb shell service list`（走 `listServices`，[`ServiceManager.cpp:501`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L501)）；名字拼错的表现是 `getService` 返回 null 而非异常。
3. **确认是不是卡在等服务**：搜 `Waiting for service 'xxx' on '/dev/binder'...`（[`IServiceManager.cpp:324`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L324)）与 5 秒后的 `Service xxx didn't start. Returning NULL`；这 5 秒是 `ServiceManagerShim::getService` 的硬编码（`:309`），不是超时配置。
4. **确认 servicemanager 是否 ready**：`adb shell getprop servicemanager.ready`。为 false 时任何 `defaultServiceManager()` 都会在 [`IServiceManager.cpp:154`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L154) 无限重试并打 `Waited for servicemanager.ready for a second, waiting another...`。
5. **确认线程池是否打满**：`adb shell cat /dev/binderfs/binder_logs/stats | grep -A6 "proc <pid>"`，看 `requested threads: 0+2/15`（已请求/上限）。`/dev/binderfs/binder_logs` 路径见 [`BinderDebug.cpp:44`](../../../../../AOSP/aosp/frameworks/native/libs/binderdebug/BinderDebug.cpp#L44)（回退路径 `/d/binder/proc/`，`:46`）。同时搜 `binder thread pool (15 threads) starved for`（[`IPCThreadState.cpp:661`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L661)）。
6. **确认包是否太大**：搜 `!!! FAILED BINDER TRANSACTION !!!`（[`android_util_Binder.cpp:937`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L937)），后面的 `(parcel size = N)` 就是实际大小；N > 200KB 才会抛 `TransactionTooLargeException`（`:946`），否则是 `DeadObjectException`。300KB 以上另有 `Large outgoing transaction of N bytes`（[`BpBinder.cpp:389`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L389)）/`Large reply transaction`（[`Binder.cpp:400`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L400)）预警。
7. **确认对端是否已死**：`BR_DEAD_REPLY` → `DEAD_OBJECT`（[`IPCThreadState.cpp:1021-1022`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1021-L1022)），Java 侧 `signalExceptionForError`（[`android_util_Binder.cpp:890`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L890)）转 `DeadObjectException`。若同时看到 `Binder died` / `binderDied`，看 `BpBinder::sendObituary` 的 LOGDEATH 日志。
8. **打开 binder 命令流日志**（最强手段，需 userdebug/eng）：`adb shell setprop log.tag.ipc VERBOSE` 打开 `IF_LOG_COMMANDS`（[`IPCThreadState.cpp:56`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L56)），`log.tag.transact VERBOSE` 打开事务日志（`:55`），`log.tag.threadpool DEBUG`（`:59`）。会逐条打印 `Sending commands to driver:` 与 hexdump，能直接看到 `BC_TRANSACTION` 的内容。
9. **看驱动的 proc 状态**：`adb shell cat /dev/binderfs/binder_logs/proc/<pid>`，格式参考 [`BinderDebug.cpp:68-69`](../../../../../AOSP/aosp/frameworks/native/libs/binderdebug/BinderDebug.cpp#L68-L69) 注释里的 `node 66730: u... c... pri 0:120 hs 1 hw 1 ...` 与 `thread 2999: l 00 need_return 1 tr 0`；`hs/hw` 是强/弱引用数，`tr` 是 transaction 栈深度。
10. **注意一个反直觉点**：Java 侧 `Binder.checkParcel`（[`Binder.java:1367`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1367)）因为 `CHECK_PARCEL_SIZE = false`（`:93`）默认**完全不起作用**，不要指望它在 800KB 时拦住你；能拦住你的只有驱动的 1MB 和 `200*1024` 的异常启发式。

## 6. 与其他流程的衔接

### 6.1 上游 FLOW-02（`H-APP-TO-BINDER`，direction: in）

zygote fork 出的应用进程在 [`app_main.cpp:83`](../../../../../AOSP/aosp/frameworks/base/cmds/app_process/app_main.cpp#L83) 的 `onStarted` 里 `startThreadPool()`，此时 binder 线程池就绪；`ActivityThread.main` 之后任何 `ServiceManager.getService(...)` 都会落到 [`ServiceManager.java:169`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L169) → `rawGetService`（`:425`）→ `getIServiceManager`（`:149`）→ `BinderInternal.getContextObject()`（[`BinderInternal.java:180`](../../../../../AOSP/aosp/frameworks/base/core/java/com/android/internal/os/BinderInternal.java#L180)）→ JNI（[`android_util_Binder.cpp:1213`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1213)）→ `ProcessState::getContextObject`（[`ProcessState.cpp:156`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L156)）→ `getStrongProxyForHandle(0)`（`:312`）。**这就是 `H-APP-TO-BINDER` 的交接点**：上游交出的是一个刚 fork 完、线程池已启动的进程，下游从这里开始第一次 `ioctl`。

注意 `getStrongProxyForHandle(0)` 在 handle 0 上会先做一次 dummy `PING_TRANSACTION`（[`ProcessState.cpp:335-359`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L335-L359)，实际调用在 `:354`），所以**应用进程的第一次 binder 往返可能不是 getService 本身**，而是这次探活——排查启动期 binder 问题时容易漏掉。

### 6.2 上游 FLOW-01（`H-INIT-TO-BINDER`，direction: in）

init 与 binder 之间有实质硬依赖，且是**代码级**而非约定：[`init.rc:260`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L260) 挂 binderfs、`:266` 软链 `/dev/binder`，`:487` `start servicemanager`，直到 `:558` `trigger zygote-start` / `:1087` `start zygote` 才允许应用侧起来。而 `defaultServiceManager()` 在 [`IServiceManager.cpp:154`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L154) 用 `while (!WaitForProperty("servicemanager.ready", "true", 1s))` 死等——属性由 SM 在 `becomeContextManager()`（[`main.cpp:149`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L149)）**之后**才 set（`:159`），顺序被严格保证。

这条 handoff 的意义在于：binder 不是「一个库」，它依赖 init 先把设备节点造出来。节点没挂上时，`open_driver`（[`ProcessState.cpp:519`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L519)）会失败，`ProcessState` 构造里 `:583` 的 `LOG_ALWAYS_FATAL_IF(!opened.ok(), ...)` 会直接让进程 abort——不是抛异常，是**必死**。所以「`/dev/binder` 不存在」这类故障的表现是进程起不来，而不是 binder 调用失败。

### 6.3 下游 FLOW-03（`H-BINDER-USED-BY-ACTIVITY`，direction: out）

Activity 启动链路上每一次跨进程都吃本文档的能力：`IActivityManager`（[`IActivityManager.aidl:91`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/IActivityManager.aidl#L91)，普通 interface → 同步事务）承载 `startActivity`，`IApplicationThread`（[`IApplicationThread.aidl:68`](../../../../../AOSP/aosp/frameworks/base/core/java/android/app/IApplicationThread.aidl#L68)，明确标注 `oneway interface`）承载 `scheduleTransaction`/`bindApplication`。**这两个接口的方向相反**：AMS→App 的 `IApplicationThread` 是 oneway（AMS 不关心回调何时执行完），App→AMS 的 `IActivityManager` 是同步（要拿 `startActivity` 的返回）。

这也解释了 3.9 里 oneway 的取舍为什么对 Activity 流程重要：`scheduleTransaction` 用 oneway 才能让 AMS 不被应用主线程阻塞；代价是应用侧 `ClientTransaction` 执行中抛的异常无法回传 AMS，只能各自记日志。

另外 AMS 对每个应用进程都 `linkToDeath`，进程猝死时走 3.10 的路径立刻 `handleAppDiedLocked`，这把「进程死亡」从轮询变成了事件驱动——依赖的正是 `BR_DEAD_BINDER`。

### 6.4 下游 FLOW-05（`H-BINDER-USED-BY-RENDER`，direction: out）

渲染链路把 binder 严格限制在**控制面**：vsync 的注册与 `requestNextVsync` 走 Binder，但 vsync 事件本身走 `BitTube` 的 fd（共享内存 + eventfd），不走 Binder；`IGraphicBufferProducer`（[`IGraphicBufferProducer.cpp:99`](../../../../../AOSP/aosp/frameworks/native/libs/gui/IGraphicBufferProducer.cpp#L99) 起大量 `remote()->transact`）承载 dequeue/queue 的**控制**，真正的图形 buffer 通过 `BINDER_TYPE_FD` 传 fd（`flat_binder_object.flags` 的 `FLAT_BINDER_FLAG_ACCEPTS_FDS`，[`Parcel.cpp:308`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L308)）而不是拷数据。

这正是 3.5 里 `flags |= TF_ACCEPT_FDS`（[`IPCThreadState.cpp:816`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L816)）无条件置位的实际受益者：SurfaceFlinger 与 App 之间大量传 fd，如果每次都要协商，代码会复杂得多。同时也说明「一次拷贝」的边界——**图形数据一次都不拷**，只有 fd 过去了。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `BINDER_VM_SIZE` | [`frameworks/native/libs/binder/ProcessState.cpp:49`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L49) | 每进程 binder 事务空间 = 1MB − 2 页 |
| `DEFAULT_MAX_BINDER_THREADS` | [`frameworks/native/libs/binder/ProcessState.cpp:50`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L50) | 线程池默认上限 15 |
| `ProcessState::open_driver` | [`frameworks/native/libs/binder/ProcessState.cpp:519`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L519) | 打开 /dev/binder、校验协议版本、设线程上限 |
| `ProcessState::ProcessState` | [`frameworks/native/libs/binder/ProcessState.cpp:552`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L552) | 构造时 mmap 出事务区，mmap 失败即致命 |
| `mmap` | [`frameworks/native/libs/binder/ProcessState.cpp:572`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L572) | 把 1MB−2页 映射进来供驱动写入（一次拷贝的落点） |
| `ProcessState::becomeContextManager` | [`frameworks/native/libs/binder/ProcessState.cpp:207`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L207) | servicemanager 抢占 context manager |
| `BINDER_SET_CONTEXT_MGR_EXT` | [`frameworks/native/libs/binder/ProcessState.cpp:215`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L215) | 带 SID 请求的注册 ioctl |
| `ProcessState::getContextObject` | [`frameworks/native/libs/binder/ProcessState.cpp:156`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L156) | 取句柄 0（= servicemanager）的代理 |
| `ProcessState::getStrongProxyForHandle` | [`frameworks/native/libs/binder/ProcessState.cpp:312`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L312) | handle → BpBinder 的唯一化与缓存 |
| `ProcessState::startThreadPool` | [`frameworks/native/libs/binder/ProcessState.cpp:193`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L193) | 启动主 binder 线程 |
| `ProcessState::spawnPooledThread` | [`frameworks/native/libs/binder/ProcessState.cpp:403`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L403) | 池线程创建（BR_SPAWN_LOOPER 的落点） |
| `ProcessState::setThreadPoolMaxThreadCount` | [`frameworks/native/libs/binder/ProcessState.cpp:421`](../../../../../AOSP/aosp/frameworks/native/libs/binder/ProcessState.cpp#L421) | 调整线程上限，只许调大 |
| `IPCThreadState::self` | [`frameworks/native/libs/binder/IPCThreadState.cpp:294`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L294) | 每线程单例（TLS） |
| `IPCThreadState::transact` | [`frameworks/native/libs/binder/IPCThreadState.cpp:808`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L808) | 客户端事务总入口，sync/oneway 在此分叉 |
| `IPCThreadState::writeTransactionData` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1214`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1214) | 组装 BC_TRANSACTION/BC_REPLY，只写地址 |
| `IPCThreadState::talkWithDriver` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1091`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1091) | 唯一 ioctl(BINDER_WRITE_READ) 点 |
| `BINDER_WRITE_READ` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1149`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1149) | 实际系统调用 |
| `IPCThreadState::waitForResponse` | [`frameworks/native/libs/binder/IPCThreadState.cpp:987`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L987) | 解析 BR_REPLY / BR_DEAD_REPLY / BR_FAILED_REPLY |
| `BR_TRANSACTION_COMPLETE` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1013`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1013) | oneway 的返回点（`if (!reply && !acquireResult) goto finish`） |
| `BR_FAILED_REPLY` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1025`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1025) | 事务失败 → FAILED_TRANSACTION（可能是包太大） |
| `IPCThreadState::executeCommand` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1257`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1257) | 服务端命令分发总入口 |
| `BR_TRANSACTION` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1338`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1338) | 服务端收到事务的核心分支 |
| `Parcel::ipcSetDataReference` | [`frameworks/native/libs/binder/Parcel.cpp:2678`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L2678) | 零拷贝接管驱动 buffer（一次拷贝的后半段） |
| `BBinder::transact` | [`frameworks/native/libs/binder/Binder.cpp:359`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L359) | 系统事务码拦截 + 转 onTransact |
| `BBinder::onTransact` | [`frameworks/native/libs/binder/Binder.cpp:749`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Binder.cpp#L749) | 本地对象的业务入口 |
| `IPCThreadState::joinThreadPool` | [`frameworks/native/libs/binder/IPCThreadState.cpp:728`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L728) | 线程注册进池（BC_ENTER/REGISTER_LOOPER） |
| `IPCThreadState::blockUntilThreadAvailable` | [`frameworks/native/libs/binder/IPCThreadState.cpp:614`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L614) | 线程耗尽时的显式等待 |
| `BR_SPAWN_LOOPER` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1495`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1495) | 驱动请求扩容 → spawnPooledThread(false) |
| `BpBinder::transact` | [`frameworks/native/libs/binder/BpBinder.cpp:349`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L349) | 代理侧事务入口（stability 校验 + 转 IPCThreadState） |
| `BpBinder::linkToDeath` | [`frameworks/native/libs/binder/BpBinder.cpp:402`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L402) | 首次注册时发 BC_REQUEST_DEATH_NOTIFICATION |
| `IPCThreadState::requestDeathNotification` | [`frameworks/native/libs/binder/IPCThreadState.cpp:939`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L939) | 写 BC_REQUEST_DEATH_NOTIFICATION（cookie=BpBinder*） |
| `IPCThreadState::clearDeathNotification` | [`frameworks/native/libs/binder/IPCThreadState.cpp:947`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L947) | 写 BC_CLEAR_DEATH_NOTIFICATION |
| `BR_DEAD_BINDER` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1474`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1474) | 死亡通知到达，触发 sendObituary |
| `BpBinder::sendObituary` | [`frameworks/native/libs/binder/BpBinder.cpp:505`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L505) | 置 mAlive=0 并逐个回调死亡接收者 |
| `BpBinder::reportOneDeath` | [`frameworks/native/libs/binder/BpBinder.cpp:547`](../../../../../AOSP/aosp/frameworks/native/libs/binder/BpBinder.cpp#L547) | 调 recipient->binderDied() |
| `IPCThreadState::freeBuffer` | [`frameworks/native/libs/binder/IPCThreadState.cpp:1585`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IPCThreadState.cpp#L1585) | 归还 buffer（BC_FREE_BUFFER） |
| `Parcel::flattenBinder` | [`frameworks/native/libs/binder/Parcel.cpp:252`](../../../../../AOSP/aosp/frameworks/native/libs/binder/Parcel.cpp#L252) | BBinder→BINDER_TYPE_BINDER，BpBinder→BINDER_TYPE_HANDLE |
| `defaultServiceManager` | [`frameworks/native/libs/binder/IServiceManager.cpp:147`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L147) | 取 SM 单例（先死等 ready 属性） |
| `WaitForProperty` | [`frameworks/native/libs/binder/IServiceManager.cpp:154`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L154) | 等 servicemanager.ready，init↔binder 硬依赖的证据 |
| `ServiceManagerShim::getService` | [`frameworks/native/libs/binder/IServiceManager.cpp:300`](../../../../../AOSP/aosp/frameworks/native/libs/binder/IServiceManager.cpp#L300) | 查不到时在用户态轮询 5 秒（`:309`） |
| `ServiceManager::tryGetService` | [`frameworks/native/cmds/servicemanager/ServiceManager.cpp:357`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L357) | SM 侧查表 + SELinux 校验 + 懒启动 |
| `ServiceManager::addService` | [`frameworks/native/cmds/servicemanager/ServiceManager.cpp:410`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L410) | 注册：拒 App UID、校验名、linkToDeath、写表 |
| `ServiceManager::binderDied` | [`frameworks/native/cmds/servicemanager/ServiceManager.cpp:711`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/ServiceManager.cpp#L711) | 服务进程死亡后自动摘除表项 |
| `ServiceManager::main` | [`frameworks/native/cmds/servicemanager/main.cpp:126`](../../../../../AOSP/aosp/frameworks/native/cmds/servicemanager/main.cpp#L126) | SM 进程入口（单线程 looper，线程池上限 0） |
| `JavaBBinder` | [`frameworks/base/core/jni/android_util_Binder.cpp:336`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L336) | Java Binder 的 native 化身（继承 BBinder） |
| `JavaBBinder::onTransact` | [`frameworks/base/core/jni/android_util_Binder.cpp:390`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L390) | 转调 Java execTransact |
| `JavaDeathRecipient` | [`frameworks/base/core/jni/android_util_Binder.cpp:571`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L571) | 把 native 死亡通知桥到 Java |
| `javaObjectForIBinder` | [`frameworks/base/core/jni/android_util_Binder.cpp:817`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L817) | native IBinder* → Java 对象（含 BinderProxy 查重） |
| `ibinderForJavaObject` | [`frameworks/base/core/jni/android_util_Binder.cpp:849`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L849) | Java 对象 → native IBinder* |
| `android_os_BinderProxy_transact` | [`frameworks/base/core/jni/android_util_Binder.cpp:1361`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L1361) | Java 代理事务的 JNI 入口 |
| `signalExceptionForError` | [`frameworks/base/core/jni/android_util_Binder.cpp:890`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L890) | status_t → Java 异常映射 |
| `FAILED_TRANSACTION` | [`frameworks/base/core/jni/android_util_Binder.cpp:936`](../../../../../AOSP/aosp/frameworks/base/core/jni/android_util_Binder.cpp#L936) | 决定抛 TransactionTooLargeException 还是 DeadObjectException |
| `Binder.transact` | [`frameworks/base/core/java/android/os/Binder.java:1338`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1338) | 本地对象的「事务」= 直接调 onTransact（无 IPC） |
| `Binder.execTransact` | [`frameworks/base/core/java/android/os/Binder.java:1425`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1425) | JNI 回调进入 Java 服务端的入口 |
| `BinderProxy.transact` | [`frameworks/base/core/java/android/os/BinderProxy.java:528`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L528) | Java 客户端事务入口 |
| `BinderProxy.transactNative` | [`frameworks/base/core/java/android/os/BinderProxy.java:586`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L586) | JNI 声明，落到 android_os_BinderProxy_transact |
| `BinderProxy.linkToDeath` | [`frameworks/base/core/java/android/os/BinderProxy.java:629`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L629) | Java 死亡通知注册（同时存强引用防 GC） |
| `BinderProxy.sendDeathNotice` | [`frameworks/base/core/java/android/os/BinderProxy.java:721`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/BinderProxy.java#L721) | 最终调用 recipient.binderDied() |
| `ServiceManager.getService` | [`frameworks/base/core/java/android/os/ServiceManager.java:169`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L169) | Java 侧服务查找（带 sCache） |
| `ServiceManager.addService` | [`frameworks/base/core/java/android/os/ServiceManager.java:250`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManager.java#L250) | Java 侧服务注册 |
| `ServiceManagerNative.asInterface` | [`frameworks/base/core/java/android/os/ServiceManagerNative.java:38`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/ServiceManagerNative.java#L38) | 永远返回 ServiceManagerProxy（SM 永不本地） |
| `FLAG_ONEWAY` | [`frameworks/base/core/java/android/os/IBinder.java:170`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/IBinder.java#L170) | 值 0x1，与 TF_ONE_WAY 同值，全程不需翻译 |
| `MAX_IPC_SIZE` | [`frameworks/base/core/java/android/os/IBinder.java:191`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/IBinder.java#L191) | 建议单笔上限 64KB |
| `Binder.checkParcel` | [`frameworks/base/core/java/android/os/Binder.java:1367`](../../../../../AOSP/aosp/frameworks/base/core/java/android/os/Binder.java#L1367) | 800KB 静态检查，因 CHECK_PARCEL_SIZE=false 实际失效 |
| `binder_transaction_data` | [`bionic/libc/kernel/uapi/linux/android/binder.h:145`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L145) | 用户态↔驱动的事务描述符 |
| `BC_TRANSACTION` | [`bionic/libc/kernel/uapi/linux/android/binder.h:215`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L215) | 客户端发起事务的命令字 |
| `BR_TRANSACTION` | [`bionic/libc/kernel/uapi/linux/android/binder.h:194`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L194) | 驱动投递给服务端的命令字 |
| `TF_ONE_WAY` | [`bionic/libc/kernel/uapi/linux/android/binder.h:138`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L138) | 内核侧 oneway 标志 |
| `BINDER_SET_MAX_THREADS` | [`bionic/libc/kernel/uapi/linux/android/binder.h:125`](../../../../../AOSP/aosp/bionic/libc/kernel/uapi/linux/android/binder.h#L125) | 设置线程池上限的 ioctl |
| `binder_alloc_new_buf` | [`kernel/drivers/android/binder_alloc.c:576`](../../../../../AOSP/kernel-4.19/drivers/android/binder_alloc.c#L576) | 在接收进程 mmap 区切 buffer（一次拷贝的分配点） |
| `binder_transaction` | [`kernel/drivers/android/binder.c:2946`](../../../../../AOSP/kernel-4.19/drivers/android/binder.c#L2946) | 驱动核心事务函数 |
| `mount binder binder` | [`system/core/rootdir/init.rc:260`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L260) | init 挂 binderfs，binder 设备节点的来源 |
| `start servicemanager` | [`system/core/rootdir/init.rc:487`](../../../../../AOSP/aosp/system/core/rootdir/init.rc#L487) | SM 先于 zygote（`:1087`）启动 |
| `sMaxBinderThreads` | [`frameworks/base/services/java/com/android/server/SystemServer.java:481`](../../../../../AOSP/aosp/frameworks/base/services/java/com/android/server/SystemServer.java#L481) | system_server 把 binder 线程池上限调到 31（实测活跃 28） |
