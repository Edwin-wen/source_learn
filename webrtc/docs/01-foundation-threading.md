---
doc_id: 01-foundation-threading
title: 基础原语与线程模型
owner: foundation
status: done
confidence: high
generated_at: 2026-12-14
---

# 基础原语与线程模型

## 一句话定位

本文讲清 WebRTC 的**执行模型底座**：任务队列抽象（`TaskQueueBase`）、线程实现（`webrtc::Thread`）、序列守卫（`SequenceChecker`）、时间类型（`Timestamp`/`TimeDelta`/`NtpTime`）、引用计数（`scoped_refptr`）与共享缓冲（`CopyOnWriteBuffer`）。

**不讲**：任何媒体业务逻辑（编码/解码算法、jitter buffer 策略、拥塞控制），也不讲 `api/` 层的业务契约（`PeerConnectionInterface` 语义）。媒体侧的调用只作为「线程模型的一个真实使用案例」出现，本文不展开其内部。

代码基线：commit `66bfea4895`（2026-12-14）。注意本文标注的若干处与 `g3doc/implementation_basics.md`、`api/g3doc/threading_design.md` **已经不一致**，见第 7 节。

---

## 2. 主时序图

一张 RTP 包从 «网络收包» 到 «上屏» 的线程流转，也是本文全部原语的实际使用场景：

```mermaid
flowchart TD
    subgraph NT["NetworkThread（唯一 I/O 线程，有 SocketServer）"]
        A["PhysicalSocketServer::Wait<br/>process_io=true"] --> B["Call::DeliverRtpPacket<br/>RTC_DCHECK_RUN_ON(network_thread_)"]
        B --> C["RtpStreamReceiverController::OnRtpPacket<br/>demux by SSRC"]
        C --> D["RtpVideoStreamReceiver2::OnRtpPacket<br/>RTC_DCHECK_RUN_ON(network_queue_)"]
        D --> E["PacketBuffer::Packet<br/>video_payload = CopyOnWriteBuffer"]
        E --> F["OnAssembledFrame → OnCompleteFrames"]
        F --> G["VideoReceiveStream2::OnCompleteFrame<br/>buffer_->InsertFrame(unique_ptr)"]
        G --> H["VideoStreamBufferController<br/>worker_sequence_checker_ 实为 network 线程"]
    end

    H -->|"PostTask #1"| I["decode_queue_<br/>'VideoDecoderQueue' Priority::kVideo"]
    subgraph DQ["decode_queue_（TaskQueueStdlib，独立 OS 线程）"]
        I --> J["HandleEncodedFrameOnDecodeQueue<br/>RTC_DCHECK_RUN_ON(decode_sequence_checker_)"]
        J --> K["VideoReceiver2::Decode → 解码器"]
        K --> L["VideoStreamDecoder::OnFrameToRender"]
        L --> M["VideoReceiveStream2::OnFrame"]
    end

    M -->|"PostTask #2<br/>SafeTask(task_safety_)"| N["回 NetworkThread 更新统计<br/>OnRenderedFrame"]
    M -->|"PostTask #3（默认开启）"| O["IncomingVideoStreamQueue<br/>IncomingVideoStream::OnFrame"]
    O --> P["Dequeue → renderer 上屏"]
    J -.->|"PostTask #4（field trial 控制）"| Q["post_decode_queue_<br/>仅在 use_asynchronous_evaluation()"]
```

---

## 3. 关键数据结构

| 类 / 结构体 | 所在文件:行 | 作用 |
|---|---|---|
| `TaskQueueBase` | [task_queue_base.h:28](../../../webrtc/api/task_queue/task_queue_base.h#L28) | 所有执行单元的抽象基类，只暴露 `PostTask`/`PostDelayedTask`/`Delete` |
| `TaskQueueBase::CurrentTaskQueueSetter` | [task_queue_base.h:165](../../../webrtc/api/task_queue/task_queue_base.h#L165) | RAII 设置 TLS 的 `TaskQueueBase::current`，是 `Current()` 的来源 |
| `TaskQueueDeleter` | [task_queue_base.h:195](../../../webrtc/api/task_queue/task_queue_base.h#L195) | `unique_ptr` 删除器，转调 `Delete()` 而非 `delete` |
| `Thread` | [thread.h:187](../../../webrtc/rtc_base/thread.h#L187) | `TaskQueueBase` 子类，额外持有 `SocketServer`，可跑网络 I/O |
| `Thread::DelayedMessage` | [thread.h:436](../../../webrtc/rtc_base/thread.h#L436) | 延时任务，按 `run_time_ms` 排序，同刻按 `message_number` FIFO |
| `ThreadManager` | [thread.h:105](../../../webrtc/rtc_base/thread.h#L105) | 全局 TLS 注册表，`Thread::Current()` 的数据源 |
| `TaskQueueStdlib` | [task_queue_stdlib.cc:54](../../../webrtc/rtc_base/task_queue_stdlib.cc#L54) | 平台默认实现（Linux/Android/Chromium 外 Windows） |
| `SequenceChecker` | [sequence_checker.h:39](../../../webrtc/api/sequence_checker.h#L39) | 单序列守卫；debug 下为 `SequenceCheckerImpl`，release 下为 `SequenceCheckerDoNothing` |
| `SequenceCheckerImpl` | [sequence_checker_internal.h:32](../../../webrtc/rtc_base/synchronization/sequence_checker_internal.h#L32) | 真正实现，同时比较 `valid_queue_` 与 `valid_thread_` |
| `PendingTaskSafetyFlag` | [pending_task_safety_flag.h:64](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L64) | 撤销标志，`RefCountedNonVirtual`，自带 `main_sequence_` |
| `ScopedTaskSafety` | [pending_task_safety_flag.h:130](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L130) | 析构时 `SetNotAlive()`，把「对象已死」广播给已入队的任务 |
| `Timestamp` | [timestamp.h:28](../../../webrtc/api/units/timestamp.h#L28) | 微秒精度单调时刻，`one_sided = false` |
| `TimeDelta` | [time_delta.h:31](../../../webrtc/api/units/time_delta.h#L31) | 时长，两个 `Timestamp` 相减得此类型 |
| `NtpTime` | [ntp_time.h:21](../../../webrtc/system_wrappers/include/ntp_time.h#L21) | Q32.32 定点 NTP 时刻，仅用于 RTCP/对外接口 |
| `RefCountInterface` | [ref_count.h:54](../../../webrtc/api/ref_count.h#L54) | `api/` 层共享对象的抽象接口 |
| `RefCountedBase` / `RefCountedNonVirtual<T>` | [ref_counted_base.h:20](../../../webrtc/api/ref_counted_base.h#L20) / [:61](../../../webrtc/api/ref_counted_base.h#L61) | 虚析构 / 非虚析构两种引用计数基类 |
| `scoped_refptr<T>` | [scoped_refptr.h:74](../../../webrtc/api/scoped_refptr.h#L74) | 侵入式智能指针 |
| `CopyOnWriteBuffer` | [copy_on_write_buffer.h:32](../../../webrtc/rtc_base/copy_on_write_buffer.h#L32) | RTP 包的零拷贝共享载体 |
| `CopyOnWriteBuffer::RawBuffer` | [copy_on_write_buffer.h:215](../../../webrtc/rtc_base/copy_on_write_buffer.h#L215) | 实际堆内存，被 `FinalRefCountedObject` 包裹 |
| `webrtc::Buffer`(`BufferT<uint8_t>`) | [buffer.h:56](../../../webrtc/rtc_base/buffer.h#L56) / [:495](../../../webrtc/rtc_base/buffer.h#L495) | 独占、可增长、`unique_ptr` 持有，**不可拷贝** |
| `flat_map` / `flat_set` | [flat_map.h:187](../../../webrtc/rtc_base/containers/flat_map.h#L187) / [flat_set.h:160](../../../webrtc/rtc_base/containers/flat_set.h#L160) | 有序 vector 承载的 map/set |
| `ArrayView<T>` | [array_view.h:24](../../../webrtc/api/array_view.h#L24) | 已降级为 `std::span` 的别名，标记 `ABSL_DEPRECATE_AND_INLINE` |
| `StrongAlias` | [strong_alias.h:25](../../../webrtc/rtc_base/strong_alias.h#L25) | 强类型包装，防止 `int` 混用 |

---

## 4. 逐步走查

### 步骤 1：任务队列契约只有三个虚函数

`TaskQueueBase` 只要求子类实现 `Delete()`（[:54](../../../webrtc/api/task_queue/task_queue_base.h#L54)）、`PostTaskImpl()`（[:178](../../../webrtc/api/task_queue/task_queue_base.h#L178)）、`PostDelayedTaskImpl()`（[:185](../../../webrtc/api/task_queue/task_queue_base.h#L185)）。公开的 `PostTask`/`PostDelayedTask`/`PostDelayedHighPrecisionTask` 都是**非虚**的转发壳（[:69](../../../webrtc/api/task_queue/task_queue_base.h#L69)、[:97](../../../webrtc/api/task_queue/task_queue_base.h#L97)、[:120](../../../webrtc/api/task_queue/task_queue_base.h#L120)），它们把 `Location::Current()` 一起带下去，用于错误归因。

参数类型是 `absl::AnyInvocable<void() &&>`——**只能调用一次的右值可调用体**。这是「任务被丢弃时析构即释放捕获物」的机制基础，也是后文所有权分析的关键。

### 步骤 2：`Current()` 就是一个 thread_local

```cpp
// api/task_queue/task_queue_base.cc:17-24
constinit thread_local TaskQueueBase* current = nullptr;
TaskQueueBase* TaskQueueBase::Current() { return current; }
```

`IsCurrent()`（[task_queue_base.h:150](../../../webrtc/api/task_queue/task_queue_base.h#L150)）就是 `Current() == this`。这个 TLS 由 `CurrentTaskQueueSetter`（[:165](../../../webrtc/api/task_queue/task_queue_base.h#L165)）在跑任务的入口处设置。`TaskQueueStdlib` 的线程体第一件事就是 `CurrentTaskQueueSetter set_current(me)`（[task_queue_stdlib.cc:145-150](../../../webrtc/rtc_base/task_queue_stdlib.cc#L145-L150)），`Thread` 则由 `ThreadManager::SetCurrentThread` → `EnsureIsCurrentTaskQueue()` 完成（[thread.cc:786-789](../../../webrtc/rtc_base/thread.cc#L786-L789)）。

**这条 TLS 是「谁算当前序列」的唯一真相**，`SequenceChecker` 也读它。

### 步骤 3：默认实现是「一个队列一条 OS 线程」

`TaskQueueStdlib` 构造时立刻 `PlatformThread::SpawnJoinable` 起一条线程（[task_queue_stdlib.cc:134-153](../../../webrtc/rtc_base/task_queue_stdlib.cc#L134-L153)），内部维护三样东西（[:100-131](../../../webrtc/rtc_base/task_queue_stdlib.cc#L100-L131)）：

- `Event flag_notify_`：唤醒信号
- `std::queue pending_queue_` + `std::map delayed_queue_`，都被 `pending_lock_` 保护
- `thread_should_quit_`：`Delete()` 时置位

平台选择写在 BUILD.gn 里（[BUILD.gn:90-97](../../../webrtc/api/task_queue/BUILD.gn#L90-L97)）：macOS/iOS 用 GCD 版，非 Chromium 构建的 Windows 用 Win32 消息循环版，其余（含 Linux、Android、Chromium 内 Windows）用 stdlib 版。

### 步骤 4：FIFO 与延时的统一排序

`PostTaskImpl` 给任务盖一个自增序号 `thread_posting_order_`（[:169-179](../../../webrtc/rtc_base/task_queue_stdlib.cc#L169-L179)）；延时任务同样盖号，塞进以 `(next_fire_at, order)` 为键的 map（[:181-194](../../../webrtc/rtc_base/task_queue_stdlib.cc#L181-L194)）。

`GetNextTask()`（[:196-238](../../../webrtc/rtc_base/task_queue_stdlib.cc#L196-L238)）的取任务规则值得逐字读：到期延时任务与即时队列都有候选时，**用序号大小决定谁先**（`if (entry_order < delay_info.order)`），而不是无脑优先延时任务。这保证了「先 Post 的即使带延时、后 Post 的不带延时，也仍按 Post 顺序执行」——这一点 `Thread` 的实现并不一致，见第 7 节坑 3。

### 步骤 5：`Thread` = `TaskQueueBase` + `SocketServer`

`Thread` 构造函数把 `this` 注册给 `SocketServer`（[thread.cc:344-356](../../../webrtc/rtc_base/thread.cc#L344-L356)）：

```cpp
Thread::Thread(SocketServer* ss, bool do_init) : ... ss_(ss) {
  RTC_DCHECK(ss);
  ss_->SetMessageQueue(this);
```

主循环 `ProcessMessages`（[:859-885](../../../webrtc/rtc_base/thread.cc#L859-L885)）调 `Get()`，而 `Get()` 在没有任务时会 `ss_->Wait(...)` 并 **`process_io=true`**（[:467-472](../../../webrtc/rtc_base/thread.cc#L467-L472)）——这就是「Thread 能做网络 I/O」的全部含义：**等任务的同时跑 socket 多路复用**。

对比 `TaskQueueStdlib`：它是 `flag_notify_.Wait(...)`（[:256](../../../webrtc/rtc_base/task_queue_stdlib.cc#L256)），只有事件等待，没有 I/O 能力。所以**只有 Thread 能当 NetworkThread**。

`Thread::CreateWithSocketServer()` 用真实 `PhysicalSocketServer`；`Thread::Create()` 用 `NullSocketServer`（[thread.cc:563-569](../../../webrtc/rtc_base/thread.cc#L563-L569)），后者的 `CreateSocket()` 直接 `RTC_DCHECK_NOTREACHED()`（[null_socket_server.cc:36-39](../../../webrtc/rtc_base/null_socket_server.cc#L36-L39)）。

### 步骤 6：`Thread::BlockingCall` 不是「跨线程调用」而是「跨线程等待」

`BlockingCall`（[thread.h:351](../../../webrtc/rtc_base/thread.h#L351)）是 `g3doc` 里所说的 "Invoke" 的现名——**本 commit 里 `Invoke` 这个函数名已不存在**，只剩 `AllowInvokesToThread`/`DisallowAllInvokes` 这套名字残留在策略 API 上。

实现（[thread.cc:749-783](../../../webrtc/rtc_base/thread.cc#L749-L783)）本质是 `PostTask` + `Event::Wait`：

```cpp
Event done;
absl::Cleanup cleanup = [&done] { done.Set(); };
PostTask([functor, cleanup = std::move(cleanup)] { functor(); });
done.Wait(Event::kForever);
```

注意 `IsCurrent()` 分支（[:758-766](../../../webrtc/rtc_base/thread.cc#L758-L766)）：**在本线程上 `BlockingCall` 直接同步执行**，不进队列。所以它「保持顺序」，但也不产生线程切换。

### 步骤 7：跨线程 Invoke 的黑白名单

`AllowInvokesToThread` / `DisallowAllInvokes` / `IsInvokeToThreadAllowed`（[thread.h:370-379](../../../webrtc/rtc_base/thread.h#L370-L379)）只在 `RTC_DCHECK_IS_ON` 下生效，且**不在当前线程时会自动 PostTask 到目标线程**（[thread.cc:796-818](../../../webrtc/rtc_base/thread.cc#L796-L818)）——即「设定策略」这个动作本身是异步的。

检查点埋在 `BlockingCallImpl` 里（[thread.cc:768-776](../../../webrtc/rtc_base/thread.cc#L768-L776)）和 `ThreadManager::RegisterSendAndCheckForCycles`，后者维护一张「发送图」并在发现环时 `CHECK` 失败（[thread.h:169-174](../../../webrtc/rtc_base/thread.h#L169-L174)）。

真正的策略安装点在 `ConnectionContext` 构造函数（[connection_context.cc:123-138](../../../webrtc/pc/connection_context.cc#L123-L138)）：

```cpp
signaling_thread_->AllowInvokesToThread(network_thread_);
network_thread_->PostTask([network_thread = network_thread_] {
  network_thread->DisallowBlockingCalls();
  network_thread->DisallowAllInvokes();
  network_thread->AllowInvokesToThread(network_thread);
});
```

**结论：signaling → network 允许；network → signaling 被 `DisallowAllInvokes()` 禁止（只允许 network → network）；network 线程上 `BlockingCall` 被 `DisallowBlockingCalls()` 全面禁止。** 这就是 `g3doc` 那句 "the NetworkThread cannot do Invoke on the signaling thread"（[implementation_basics.md:34-37](../../../webrtc/g3doc/implementation_basics.md#L34-L37)）的代码兑现。

### 步骤 8：`SequenceChecker` 的绑定与检查是两件事

`SequenceChecker` 在 debug 下继承 `SequenceCheckerImpl`，release 下继承 `SequenceCheckerDoNothing`（[sequence_checker.h:39-46](../../../webrtc/api/sequence_checker.h#L39-L46)）。release 里 `IsCurrent()` **恒返回 true**（[sequence_checker_internal.h:66](../../../webrtc/rtc_base/synchronization/sequence_checker_internal.h#L66)）——所有线程断言都是 debug-only。

检查逻辑（[sequence_checker_internal.cc:38-52](../../../webrtc/rtc_base/synchronization/sequence_checker_internal.cc#L38-L52)）：**先比 task queue，queue 相等即通过；没绑 queue 才比 OS 线程**。

```cpp
if (valid_queue_) return valid_queue_ == current_queue;
return IsThreadRefEqual(valid_thread_, current_thread);
```

`RTC_DCHECK_RUN_ON(x)` 就是 `RTC_DCHECK((x)->IsCurrent())`（[sequence_checker.h:148-151](../../../webrtc/api/sequence_checker.h#L148-L151)）。**所以两者是同一个东西**：`RTC_DCHECK_RUN_ON` 是 `SequenceChecker::IsCurrent()` 的调用点，不是并行机制。它前面那句 `[]() RTC_ASSERT_EXCLUSIVE_LOCK(x) {}();` 是给静态线程安全分析器看的注解载体。

`RTC_GUARDED_BY`（[thread_annotations.h:31](../../../webrtc/rtc_base/thread_annotations.h#L31)）则是纯静态的，靠 clang 的 `guarded_by` 属性，运行时零成本。

### 步骤 9：`Thread::IsCurrent()` 与 `TaskQueueBase::IsCurrent()` 走两套数据

这是本子系统最容易踩空的地方，单列一步：

- `TaskQueueBase::IsCurrent()` = `TaskQueueBase::Current() == this`（[task_queue_base.h:150](../../../webrtc/api/task_queue/task_queue_base.h#L150)），读的是 **task queue TLS**
- `Thread::IsCurrent()` 是**非虚重写**（[thread.h:306](../../../webrtc/rtc_base/thread.h#L306)、[thread.cc:559-561](../../../webrtc/rtc_base/thread.cc#L559-L561)），读的是 `ThreadManager::CurrentThread()`，即**另一条 thread_local**

因此 `RTC_DCHECK_RUN_ON(network_thread_)`（参数是 `Thread*`）和 `RTC_DCHECK_RUN_ON(network_queue_)`（参数是 `TaskQueueBase*`）触发的是**不同函数**。代码里两种写法混用，例如 `RtpVideoStreamReceiver2` 持有 `TaskQueueBase* const network_queue_`（[rtp_video_stream_receiver2.h:396](../../../webrtc/video/rtp_video_stream_receiver2.h#L396)），而 `VideoReceiveStream2` 用 `Thread*`。

### 步骤 10：三大线程角色——但 worker thread 已经不存在了

`g3doc`、教科书写法都是 signaling / worker / network 三角色。**在本 commit，worker thread 已被移除。**

证据一，`PeerConnectionFactoryDependencies` 只有两个线程字段（[peer_connection_interface.h:1471-1477](../../../webrtc/api/peer_connection_interface.h#L1471-L1477)）：

```cpp
// The network thread is also used as the worker thread. Support for a
// separate worker thread has been removed, see
// https://groups.google.com/g/discuss-webrtc/c/Fs_Hd5XNJh0
Thread* network_thread = nullptr;
Thread* signaling_thread = nullptr;
```

证据二，同一结构体上方有 `#define WEBRTC_REMOVED_WORKER_THREAD 1`（[:1457](../../../webrtc/api/peer_connection_interface.h#L1457)）。

所以当前的**两种**（不是三种）构造方式：

| 方式 | 入口 | network thread | signaling thread |
|---|---|---|---|
| 传统聚合入口 | `CreatePeerConnectionFactory(network_thread, signaling_thread, ...)`（[create_peerconnection_factory.h:36-48](../../../webrtc/api/create_peerconnection_factory.h#L36-L48)） | 传入则用；传 `nullptr` 则由 `MaybeStartNetworkThread` 建一条名为 `pc_network_thread` 的 `Thread`（[connection_context.cc:37-51](../../../webrtc/pc/connection_context.cc#L37-L51)） | 传入则用；传 `nullptr` 则 `ThreadManager::WrapCurrentThread()` 包住调用方线程（[connection_context.cc:53-66](../../../webrtc/pc/connection_context.cc#L53-L66)） |
| 模块化入口 | `CreateModularPeerConnectionFactory(dependencies)`（[create_modular_peer_connection_factory.h:28-30](../../../webrtc/api/create_modular_peer_connection_factory.h#L28-L30)） | 同上 | 同上 |

两者最终都汇聚到 `PeerConnectionFactory::Create(dependencies)`（[peer_connection_factory.cc:87-95](../../../webrtc/pc/peer_connection_factory.cc#L87-L95)），后者转 `ConnectionContext::Create`。`CreatePeerConnectionFactory` 只是把参数填进 `dependencies` 再调模块化版本（[create_peerconnection_factory.cc:35](../../../webrtc/api/create_peerconnection_factory.cc#L35)）。

**职责**：network thread 承担全部 socket I/O、RTP/RTCP 收发与 demux、以及（现在）原本属于 worker 的媒体簿记；signaling thread 承担 SDP 协商、`PeerConnection` 状态机。二者的跨线程调用只允许 signaling → network 单向 `BlockingCall`，反向必须 `PostTask` 回去。

### 步骤 11：时间原语——为什么是微秒 `Timestamp` 而不是 `int64_t` ms

`Timestamp` 内部就是微秒 `int64_t`（[timestamp.h:40-44](../../../webrtc/api/units/timestamp.h#L40-L44)），带 `Seconds`/`Millis`/`Micros` 三个构造器和 `seconds()`/`ms()`/`us()`/`ns()` 四个转换器。`TimeDelta` 同理。两者相减返回 `TimeDelta`（[timestamp.h:102-113](../../../webrtc/api/units/timestamp.h#L102-L113)），**类型系统强制你区分「时刻」和「时长」**，这是相比裸 `int64_t` 最大的收益——`now + duration` 与 `now - earlier` 不会写错。

第二个收益是**精度**。`g3doc` 明确要求 "resolution of one microsecond"（[implementation_basics.md:9-11](../../../webrtc/g3doc/implementation_basics.md#L9-L11)），因为音视频同步、jitter 估计、播放延迟都要做亚毫秒级累加；若底层就是 ms，累加误差不可逆。第三个收益是**单调性约束**："All timestamps need to be measured from the system monotonic time"（[:13](../../../webrtc/g3doc/implementation_basics.md#L13)），POSIX 上由 `clock_gettime(CLOCK_MONOTONIC, &ts)` 兑现（[system_time.cc:67](../../../webrtc/rtc_base/system_time.cc#L67)），`SystemTime()` 再转成 `Timestamp::Micros(SystemTimeNanos() / 1'000)`（[system_time.cc:20-22](../../../webrtc/rtc_base/system/system_time.cc#L20-L22)）。

`NtpTime` 是**对外接口类型**，不是内部时钟：Q32.32 定点（[ntp_time.h:21-27](../../../webrtc/system_wrappers/include/ntp_time.h#L21-L27)），只在 RTCP SR/RR 与 `EncodedImage::NtpTimeMs()` 这类边界出现。`g3doc` 的指导是转换 "should happen as close to the interface requiring that format as possible"（[implementation_basics.md:19-21](../../../webrtc/g3doc/implementation_basics.md#L19-L21)）。

旧的 `rtc_base/time_utils.h` 仍在（`TimeMillis()`/`TimeMicros()`/`TimeNanos()`，[time_utils.h:82-92](../../../webrtc/rtc_base/time_utils.h#L82-L92)），是历史包袱；新代码应走 `Timestamp`。注意 `Time()` 已被显式标为 "Deprecated. Do not use this in any new code."（[:83-86](../../../webrtc/rtc_base/time_utils.h#L83-L86)）。

### 步骤 12：同步原语——`Mutex` 与 `CriticalSection` 的真实关系

`webrtc::Mutex`（[mutex.h:30](../../../webrtc/rtc_base/synchronization/mutex.h#L30)）是个薄壳，按平台编译期选实现：`WEBRTC_WIN` 走 `MutexImpl`（内部就是 Win32 `CRITICAL_SECTION`，见 [mutex_critical_section.h:37-49](../../../webrtc/rtc_base/synchronization/mutex_critical_section.h#L37-L49)），`WEBRTC_POSIX` 走 pthread 版。

**`CriticalSection` 这个名字在本 commit 已不是公开类型**：`rtc_base/synchronization/` 下只有 `MutexImpl`；遗留的 `CriticalSection` 只以 `RecursiveCriticalSection` 形式存在于 `rtc_base/deprecated/`（[recursive_critical_section.h:53](../../../webrtc/rtc_base/deprecated/recursive_critical_section.h#L53)），而 `g3doc` 明确说它在被移除（[implementation_basics.md:119-120](../../../webrtc/g3doc/implementation_basics.md#L119-L120)）。写新代码用 `Mutex` + `MutexLock`，别用 `CriticalSection`。

`g3doc` 的态度很硬：「Avoid mixing use of Mutex and TaskQueue. Prefer lock-free programming.」（[implementation_basics.md:112](../../../webrtc/g3doc/implementation_basics.md#L112)）

### 步骤 13：引用计数规则

`RefCountInterface`（[ref_count.h:54-62](../../../webrtc/api/ref_count.h#L54-L62)）只有 `AddRef()`/`Release()`，且**析构函数是 protected**——对象只能自杀，不能被别人 `delete`。

两个实现基类：

- `RefCountedBase`（[ref_counted_base.h:20-45](../../../webrtc/api/ref_counted_base.h#L20-L45)）：虚析构，适合被当接口用
- `RefCountedNonVirtual<T>`（[:61-95](../../../webrtc/api/ref_counted_base.h#L61-L95)）：非虚析构、CRTP，省 vtable；有 `static_assert(!std::is_polymorphic<T>::value)` 拦住误用（[:77-78](../../../webrtc/api/ref_counted_base.h#L77-L78)）

计数原语 `RefCounter`（[ref_counter.h:33-47](../../../webrtc/rtc_base/ref_counter.h#L33-L47)）：`DecRef` 用 `memory_order_acq_rel` 的 `fetch_sub`，`HasOneRef` 用 `memory_order_acquire`；`IncRef` 则是 `memory_order_relaxed`（[ref_counter.cc:21-27](../../../webrtc/rtc_base/ref_counter.cc#L21-L27)）并 `RTC_CHECK_LT(prev, INT_MAX)` 防溢出。

`scoped_refptr<T>`（[scoped_refptr.h:74](../../../webrtc/api/scoped_refptr.h#L74)）是侵入式的：拷贝构造即 `AddRef`（[:86-89](../../../webrtc/api/scoped_refptr.h#L86-L89)），析构即 `Release`（[:103-106](../../../webrtc/api/scoped_refptr.h#L103-L106)），`release()`（[:118-122](../../../webrtc/api/scoped_refptr.h#L118-L122)）**不碰计数**、把所有权裸交给调用方。

`make_ref_counted<T>`（[make_ref_counted.h:89-119](../../../webrtc/api/make_ref_counted.h#L89-L119)）按三个 SFINAE 分支选实现：抽象且可转 `RefCountInterface*` → `RefCountedObject<T>`；自带 `AddRef`/`Release` → 裸 `new T`；都没有 → `FinalRefCountedObject<T>`。

**为什么 `api/` 用 `scoped_refptr` 而实现层用 `unique_ptr`**：`api/` 的对象生命周期跨越线程与回调，必须能被「多处的未知持有者」共享，且删除点不确定，所以用原子引用计数；实现层对象有明确的唯一主人和明确的销毁线程（常常是「必须在 network thread 上析构」），`unique_ptr` 能把销毁点写死在代码里，且配合 `TaskQueueDeleter` 可以强制走 `Delete()` 而非 `delete`。典型对比：`decode_queue_` 是 `std::unique_ptr<TaskQueueBase, TaskQueueDeleter>`（[video_receive_stream2.h:404](../../../webrtc/video/video_receive_stream2.h#L404)），而 `FrameDecryptorInterface` 是 `scoped_refptr`。

### 步骤 14：`CopyOnWriteBuffer`——RTP 零拷贝的核心

结构是「`scoped_refptr<RefCountedBuffer>` + `offset_` + `size_`」（[copy_on_write_buffer.h:252-257](../../../webrtc/rtc_base/copy_on_write_buffer.h#L252-L257)）：

```cpp
scoped_refptr<RefCountedBuffer> buffer_;   // FinalRefCountedObject<RawBuffer>
size_t offset_;  // 本 buffer 在原数据中的起点
size_t size_;    // 本 buffer 的长度
```

**拷贝构造只是 `AddRef` + 复制两个 size_t**（[copy_on_write_buffer.cc:57](../../../webrtc/rtc_base/copy_on_write_buffer.cc#L57) 起），不复制字节。`Slice(offset, length)`（[copy_on_write_buffer.h:205-212](../../../webrtc/rtc_base/copy_on_write_buffer.h#L205-L212)）也只是复制 refcount 再改 `offset_`/`size_`。

写时才分裂：`AsMutableSpan()` / `MutableData()` → `UnshareAndEnsureCapacity()`（[:240](../../../webrtc/rtc_base/copy_on_write_buffer.h#L240)），实现是

```cpp
// copy_on_write_buffer.cc:157-168
if (buffer_ != nullptr && buffer_->HasOneRef() && new_capacity <= capacity())
  return;                                   // 独占且容量够 → 原地写
scoped_refptr<RefCountedBuffer> b = CreateBuffer(new_capacity);
absl::c_copy(AsConstSpan(), b->data().begin());
```

`HasOneRef()` 就是 `RefCounter::HasOneRef()`，即 `ref_count == 1`。**注意这里的「共享」判定是整块 `RawBuffer`，不是 slice 区间**：只要还有人持有同一 `RawBuffer`（哪怕持有的是另一个 slice），写就必须整块复制，`offset_` 归零。

RTP 路径上的实际用法：`RtpPacket::PayloadBuffer()` 返回 `buffer_.Slice(payload_offset_, payload_size_)`（[rtp_packet.h:91-92](../../../webrtc/modules/rtp_rtcp/source/rtp_packet.h#L91-L92)）——一个指向原始收包缓冲的视图，零拷贝。depacketizer 拿到它（[rtp_video_stream_receiver2.cc:1389](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1389)），结果存进 `PacketBuffer::Packet::video_payload`（[packet_buffer.h:66](../../../webrtc/modules/video_coding/packet_buffer.h#L66)）。一帧组包时只是把 n 个 slice 的 span 收集起来（[rtp_video_stream_receiver2.cc:1016-1021](../../../webrtc/video/rtp_video_stream_receiver2.cc#L1016-L1021)）再 `AssembleFrame`。

### 步骤 15：容器与工具

- `webrtc::Buffer` = `BufferT<uint8_t>`（[buffer.h:495](../../../webrtc/rtc_base/buffer.h#L495)）：`unique_ptr<T[]>` + `size_`/`capacity_`，**拷贝构造被 delete**（[:86-88](../../../webrtc/rtc_base/buffer.h#L86-L88)），增长不初始化内存。想要共享请用 `CopyOnWriteBuffer`。
- `ZeroOnFreeBuffer<T>` = `BufferT<T, true>`（[:499](../../../webrtc/rtc_base/buffer.h#L499)）：释放前擦零，存密钥/敏感数据时用。
- `flat_map`/`flat_set`：有序 `vector` 承载，「Good memory locality / Low overhead」，但「Inserts and removals are O(n)」（[flat_map.h:40-63](../../../webrtc/rtc_base/containers/flat_map.h#L40-L63)）。**迭代器在插入后失效**，源码注释里专门警告了 `container["new"] = it.second;` 是 UB。
- `ArrayView<T>` 已退化为 `std::span` 别名且被标记废弃（[array_view.h:23-24](../../../webrtc/api/array_view.h#L23-L24)），新代码直接写 `std::span`。
- `StrongAlias<Tag, T>`（[strong_alias.h:25](../../../webrtc/rtc_base/strong_alias.h#L25)）：`explicit` 构造 + 无隐式转换，用来让 `Ssrc`、`PayloadType` 这类同底层类型的值不能互相赋值。

---

## 5. 必答问题：一个 RTP 包从 NetworkThread 到解码，几次 post？接收端先死了怎么办？

### 几次 post

以视频、`enable_prerenderer_smoothing = true`（默认，[video_receive_stream.h:291](../../../webrtc/call/video_receive_stream.h#L291)）、corruption-detection field trial 关闭为准：

| # | 方向 | 位置 | 是否必走 |
|---|---|---|---|
| 0 | 收包 → 组帧 → `OnCompleteFrame` → `buffer_->InsertFrame` | 全在 network thread 就地执行，**无跨线程 post**；但 `TaskQueueFrameDecodeScheduler::ScheduleFrame` 会往**同一条** network 队列 `PostDelayedHighPrecisionTask` 一个出帧回调（[task_queue_frame_decode_scheduler.cc:54-57](../../../webrtc/video/task_queue_frame_decode_scheduler.cc#L54-L57)，队列由 [video_receive_stream2.cc:196-199](../../../webrtc/video/video_receive_stream2.cc#L196-L199) 传入 `call->network_thread()`） | 必走 |
| 1 | network → `decode_queue_`（`"VideoDecoderQueue"`, `Priority::kVideo`） | [video_receive_stream2.cc:990-999](../../../webrtc/video/video_receive_stream2.cc#L990-L999) | 必走 |
| 2 | `decode_queue_` → network（回投统计、`FrameDecoded`、`StartNextDecode`） | [video_receive_stream2.cc:1001-1015](../../../webrtc/video/video_receive_stream2.cc#L1001-L1015)，`SafeTask` 包裹 | 必走 |
| 3 | `decode_queue_` → `"IncomingVideoStreamQueue"` | [incoming_video_stream.cc:58-62](../../../webrtc/video/render/incoming_video_stream.cc#L58-L62) | 默认走；`enable_prerenderer_smoothing=false` 时省掉 |
| 4 | `decode_queue_` → `"VideoPostDecodeQueue"` | [video_receive_stream2.cc:788-802](../../../webrtc/video/video_receive_stream2.cc#L788-L802) | **不一定**：仅当 `CorruptionDetectionFrameSelectorSettings::use_asynchronous_evaluation()` 为真，即 field trial `WebRTC-CorruptionDetectionFrameSelector` 的 `asynchronous_evaluation` 参数（[corruption_detection_frame_selector_settings.cc:21-42](../../../webrtc/rtc_base/experiments/corruption_detection_frame_selector_settings.cc#L21-L42)） |

**答案：最少 2 次（network→decode、decode→network 回投），默认 3 次，field trial 打开时 4 次。** 关键点：`decode_queue_` 不是 network thread，也不是 signaling thread，而是 `VideoReceiveStream2` 自己在构造函数里从 `env_.task_queue_factory()` 新建的独立队列（[video_receive_stream2.cc:298-300](../../../webrtc/video/video_receive_stream2.cc#L298-L300)）。所以**「解码在 worker thread 上」这句话在本 commit 是错的**——解码在一条 per-stream 的 `TaskQueueStdlib` 上。

### 接收端先销毁：会不会泄漏或崩溃

需要分「哪个任务」看，因为三处 post 的保护强度**完全不同**：

```mermaid
sequenceDiagram
    participant NT as NetworkThread
    participant DQ as decode_queue_
    participant IVS as IncomingVideoStreamQueue
    participant PC as PeerConnection 销毁方

    NT->>DQ: ① PostTask（捕获 frame=unique_ptr, this, task_safety_.flag()）<br/>**无 SafeTask 包裹**
    Note over DQ: 若此刻对象已被销毁 → 悬垂 this
    DQ->>DQ: HandleEncodedFrameOnDecodeQueue<br/>RTC_DCHECK_RUN_ON(decode_sequence_checker_)
    DQ->>NT: ② PostTask(SafeTask(flag, ...))<br/>alive() 在 NT 上被检查
    DQ->>IVS: ③ IncomingVideoStream::OnFrame<br/>再 PostTask（捕获 this + VideoFrame 副本）
    Note over PC: DestroyVideoReceiveStream on NetworkThread
    PC->>NT: ~VideoReceiveStream2 → Stop()
    NT->>DQ: PostTask 设置 decoder_stopped_=true，done.Set()
    NT->>NT: done.Wait(Event::kForever) ← **同步 flush，排空 DQ**
    NT->>NT: video_receiver_.SetDecodeQueue(nullptr)
    NT->>NT: task_safety_.reset() → flag SetNotAlive<br/>→ 已入队的 ② 号任务作废
    Note over IVS: IncomingVideoStream 已 reset（顺序更早）<br/>其队列在析构里同步 Delete
```

**① 号任务（network → decode）靠同步 flush，不靠 safety flag。**
证据：[video_receive_stream2.cc:445-465](../../../webrtc/video/video_receive_stream2.cc#L445-L465)。`Stop()` 往 `decode_queue_` 投一个设置 `decoder_stopped_ = true` 的任务，然后 `done.Wait(Event::kForever)` **阻塞到它真正执行完**。因为 `TaskQueueBase` 保证 FIFO（[task_queue_base.h:56-57](../../../webrtc/api/task_queue/task_queue_base.h#L56-L57)），排在它前面的 ① 号任务必然已执行完毕。而 ① 号 lambda 的第一句就是 `if (decoder_stopped_) return;`（[video_receive_stream2.cc:995-996](../../../webrtc/video/video_receive_stream2.cc#L995-L996)）——**`decoder_stopped_` 是这条路径的真实守卫，不是 `task_safety_`**。

**② 号任务（decode → network）靠 `SafeTask`。**
捕获时 `task_safety_flag = task_safety_.flag()`（[video_receive_stream2.cc:993](../../../webrtc/video/video_receive_stream2.cc#L993)），投递时 `SafeTask(std::move(task_safety_flag), lambda)`（[:1002](../../../webrtc/video/video_receive_stream2.cc#L1002)）。`SafeTask` 的实现是「运行前查 `flag->alive()`，false 就丢弃」（[pending_task_safety_flag.h:166-175](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L166-L175)）。`task_safety_.reset()` 在 [video_receive_stream2.cc:474-477](../../../webrtc/video/video_receive_stream2.cc#L474-L477)，且注释明说必须放在 `video_stream_decoder_`、`incoming_video_stream_` 析构之后。

**③ 号任务（decode → IncomingVideoStreamQueue）靠「先销毁队列」。**
`IncomingVideoStream` 析构里显式先 `get_deleter()(...)` 同步 `Delete()` 队列再 `release()` 指针（[incoming_video_stream.cc:41-49](../../../webrtc/video/render/incoming_video_stream.cc#L41-L49)），且它自己的析构点在 [video_receive_stream2.cc:471](../../../webrtc/video/video_receive_stream2.cc#L471)，早于 `task_safety_.reset()`。

**会不会泄漏？不会，但原因很朴素。** payload 用 `absl::AnyInvocable<void() &&>` 承载，`EncodedFrame` 用 `std::unique_ptr` 捕获并 `std::move` 进 lambda。任务无论「被执行」「被 Delete 丢弃」「被 `decoder_stopped_` 提前 return」，lambda 闭包都会被析构，`unique_ptr` 随之释放。`TaskQueueBase` 还额外保证：**未执行的任务「will be deleted」**（[task_queue_base.h:56-58](../../../webrtc/api/task_queue/task_queue_base.h#L56-L58)），并且「guaranteed to be destroyed with `Current()` pointing to the task queue they were posted to」（[:60-66](../../../webrtc/api/task_queue/task_queue_base.h#L60-L66)）——这就是为什么在任务析构里跑 `RTC_DCHECK_RUN_ON` 是合法的。`TaskQueueStdlib::ProcessTasks` 收尾处专门把残留 `pending_queue_` swap 出来后清空，也印证了这一点（[task_queue_stdlib.cc:259-266](../../../webrtc/rtc_base/task_queue_stdlib.cc#L259-L266)）。

**但 ④ 号任务是个真实缺口**，见坑 5。

---

## 6. handoff（H1 契约）

| 上游给我什么 | 我交给下游什么 | 对应符号 |
|---|---|---|
| 任意线程的「稍后执行这段代码」意图 | 在目标队列上 FIFO、不并发执行的保证；跨线程安全的入队 | `TaskQueueBase::PostTask` / `PostDelayedTask`（[task_queue_base.h:69](../../../webrtc/api/task_queue/task_queue_base.h#L69)、[:97](../../../webrtc/api/task_queue/task_queue_base.h#L97)） |
| 平台差异（GCD / Win32 消息循环 / stdlib） | 统一的 `CreateTaskQueue(name, Priority)` | `TaskQueueFactory`（[task_queue_factory.h:46-48](../../../webrtc/api/task_queue/task_queue_factory.h#L46-L48)） |
| 一条线程名与优先级 | 抽象成可投递的执行序列 | `TaskQueueFactory::Priority`（[task_queue_factory.h:22-29](../../../webrtc/api/task_queue/task_queue_factory.h#L22-L29)） |
| 网络 I/O 需求 | 等任务时同时跑 socket 多路复用 | `Thread` + `SocketServer::Wait(..., process_io=true)`（[thread.cc:467-472](../../../webrtc/rtc_base/thread.cc#L467-L472)） |
| 跨线程同步取值需求 | **只允许** signaling→network 的 `BlockingCall`；network 侧全禁 | `BlockingCall`（[thread.h:351](../../../webrtc/rtc_base/thread.h#L351)）+ 策略安装（[connection_context.cc:128-137](../../../webrtc/pc/connection_context.cc#L128-L137)） |
| 一个对象只在其归属序列上被访问 | debug 期 `RTC_DCHECK_RUN_ON` 断言 + 编译期 `guarded_by` 静态检查 | `SequenceChecker`（[sequence_checker.h:39](../../../webrtc/api/sequence_checker.h#L39)）、`RTC_DCHECK_RUN_ON`（[:148](../../../webrtc/api/sequence_checker.h#L148)）、`RTC_GUARDED_BY`（[thread_annotations.h:31](../../../webrtc/rtc_base/thread_annotations.h#L31)） |
| 已入队任务的目标对象可能先死 | 运行前 `alive()` 检查，false 则静默丢弃 | `ScopedTaskSafety` / `PendingTaskSafetyFlag` / `SafeTask`（[pending_task_safety_flag.h:130](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L130)、[:166](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L166)） |
| 「多久之后」「什么时候」 | 微秒精度、单调、类型自解释的时刻与时长，不可隐式互转 | `Timestamp`（[timestamp.h:28](../../../webrtc/api/units/timestamp.h#L28)）、`TimeDelta`（[time_delta.h:31](../../../webrtc/api/units/time_delta.h#L31)） |
| 与外部协议交互的绝对时间 | Q32.32 NTP 定点值 | `NtpTime`（[ntp_time.h:21](../../../webrtc/system_wrappers/include/ntp_time.h#L21)） |
| 「这个对象可以跨线程共享」 | 原子引用计数 + 确定性销毁 | `RefCountInterface`（[ref_count.h:54](../../../webrtc/api/ref_count.h#L54)）、`scoped_refptr`（[scoped_refptr.h:74](../../../webrtc/api/scoped_refptr.h#L74)）、`make_ref_counted`（[make_ref_counted.h:89](../../../webrtc/api/make_ref_counted.h#L89)） |
| 一段需要多处只读、偶尔改写的字节 | 零拷贝 slice + 写时整块复制 | `CopyOnWriteBuffer`（[copy_on_write_buffer.h:32](../../../webrtc/rtc_base/copy_on_write_buffer.h#L32)）、`Slice`（[:205](../../../webrtc/rtc_base/copy_on_write_buffer.h#L205)） |

---

## 7. 读源码时的坑

### 坑 1：`RTC_DCHECK_RUN_ON` 不是 `do{}while(0)`，写进 `if` 会漏判

宏定义是两个裸语句（[sequence_checker.h:148-151](../../../webrtc/api/sequence_checker.h#L148-L151)）：

```cpp
#define RTC_DCHECK_RUN_ON(x)                    \
  []() RTC_ASSERT_EXCLUSIVE_LOCK(x) {}();       \
  RTC_DCHECK((x)->IsCurrent()) << ...
```

于是 `if (cond) RTC_DCHECK_RUN_ON(&checker_);` 展开后，只有那句空 lambda 受 `if` 约束，**`RTC_DCHECK` 变成无条件执行**——在本来不该检查的分支上误报（或掩盖）。而且因为它不是单条语句，也不能这样写进没有花括号的 `else`。读代码时看到带花括号的用法是安全的，看到无花括号的 `if` 就要停下来看。

### 坑 2：默认构造的 `SequenceChecker` 不在构造时绑定，第一次检查才绑定

`SequenceChecker` 的默认构造是 `kDetached`（[sequence_checker.h:48](../../../webrtc/api/sequence_checker.h#L48)、[:62-63](../../../webrtc/api/sequence_checker.h#L62-L63)）。而 `IsCurrent()` 在未绑定时**不报错，而是把自己绑到当前序列并返回 true**：

```cpp
// sequence_checker_internal.cc:42-47
if (!attached_) {          // Previously detached.
  attached_ = true;
  valid_thread_ = current_thread;
  valid_queue_  = current_queue;
  return true;
}
```

`SequenceCheckerImpl(bool)` 构造时其实也记了 `valid_thread_`/`valid_queue_`（[:23-26](../../../webrtc/rtc_base/synchronization/sequence_checker_internal.cc#L23-L26)），但因为 `attached_ == false`，这两个值会被第一次 `IsCurrent()` **无条件覆盖**。

**后果**：如果对象的第一个 `RTC_DCHECK_RUN_ON` 恰好发生在错误的线程上，守卫就静默地把错误线程当成合法序列，之后所有检查都通过。所以 `RTC_DCHECK_RUN_ON` 的保护强度取决于「第一次检查在哪跑」——这类 bug 只在改动序列化路径后才暴露。`VideoReceiveStream2::decode_sequence_checker_` 就属于这种：它绑定到 `decode_queue_` 完全是因为第一条检查在 `decode_queue_->PostTask` 的 lambda 里（[video_receive_stream2.cc:420-424](../../../webrtc/video/video_receive_stream2.cc#L420-L424)）。

另外 `SequenceCheckerImpl` 的 move 构造会 `o.Detach()`（[sequence_checker_internal.cc:33-36](../../../webrtc/rtc_base/synchronization/sequence_checker_internal.cc#L33-L36)），**移动之后源对象也变成 detached**，两个都不再守原序列。

### 坑 3：`Thread` 的延时任务不是纯 FIFO，而 `TaskQueueStdlib` 是

`TaskQueueStdlib::GetNextTask()` 在「延时任务已到期」和「即时队列非空」同时成立时，**用 Post 序号比较决定顺序**（[task_queue_stdlib.cc:208-226](../../../webrtc/rtc_base/task_queue_stdlib.cc#L208-L226)）：

```cpp
if (entry_order < delay_info.order) { /* 先跑即时任务 */ }
```

`Thread` 没有这个逻辑。它的 `Get()` 在持锁时把**所有已到期**的延时任务无条件倒进 `messages_` 队尾（[thread.cc:433-441](../../../webrtc/rtc_base/thread.cc#L433-L441)）：

```cpp
while (!delayed_messages_.empty()) {
  if (msCurrent < delayed_messages_.top().run_time_ms) { ...break; }
  messages_.push_back(std::move(delayed_messages_.top().functor));
  delayed_messages_.pop();
}
```

也就是说，「PostDelayed(0) 之后紧接 PostTask」在 `Thread` 上执行顺序与在 `TaskQueueStdlib` 上**可能不同**。`TaskQueueBase` 的头文件只承诺 "Tasks are executed in FIFO order"（[task_queue_base.h:56](../../../webrtc/api/task_queue/task_queue_base.h#L56)），没承诺跨即时/延时的全序，所以别依赖它。

顺带：`Thread::PostDelayedTaskImpl` 会把延时 **向上取整到毫秒** `delay.RoundUpTo(TimeDelta::Millis(1))`（[thread.cc:508](../../../webrtc/rtc_base/thread.cc#L508)），并把 `high_precision` 直接忽略（参数名被注释成 `/* traits */`，[:496-499](../../../webrtc/rtc_base/thread.cc#L496-L499)）。`TaskQueueStdlib` 也忽略 `high_precision`（全文件只有 `PostDelayedTaskTraits` 形参，没有读取 `traits.high_precision`），真正区分精度的是 GCD 实现（[task_queue_gcd.cc:151](../../../webrtc/rtc_base/task_queue_gcd.cc#L151)）。所以「`PostDelayedHighPrecisionTask` 更准」在 Linux/Android 上并不成立。

### 坑 4：`worker thread` 已经不存在，但代码里到处都是 `worker` 命名

`PeerConnectionFactoryDependencies` 只剩两个线程字段（[peer_connection_interface.h:1471-1477](../../../webrtc/api/peer_connection_interface.h#L1471-L1477)），`Call` 也只暴露 `network_thread()`（[call.h:185](../../../webrtc/call/call.h#L185)）。但下面的名字全是历史遗留：

- `VideoStreamBufferController` 的构造参数叫 `worker_queue`（[video_stream_buffer_controller.h:78](../../../webrtc/video/video_stream_buffer_controller.h#L78)），实参是 **`call->network_thread()`**（[video_receive_stream2.cc:196-202](../../../webrtc/video/video_receive_stream2.cc#L196-L202)）
- 它的守卫叫 `worker_sequence_checker_`（[video_stream_buffer_controller.h:111](../../../webrtc/video/video_stream_buffer_controller.h#L111)），实际守的是 network 线程
- 头文件里还有一个从未被使用的 `ScopedTaskSafety worker_safety_`（[:138](../../../webrtc/video/video_stream_buffer_controller.h#L138)）——全仓库 grep 只在声明处出现，是死字段
- `api/` 里仍有 "Packet delivery thread today means `worker thread` but will be `network thread`" 这种半完成的注释（[video_receive_stream.h:348-349](../../../webrtc/call/video_receive_stream.h#L348-L349)）

**看代码时不能用名字判断线程，只能用 `RTC_DCHECK_RUN_ON(...)` 的实参和构造时的真实入参。**

### 坑 5：`post_decode_queue_` 的 `PostTask` 没有任何生命周期守卫

这一处与同文件其它三处写法不一致：

```cpp
// video_receive_stream2.cc:788-802
post_decode_queue_->PostTask(
    [this, frame_instrumentation_data = ...,
     frame_to_evaluate = std::move(frame_to_evaluate),
     content_type]() mutable {
      if (frame_to_evaluate) {
        frame_evaluator_->OnInstrumentedFrame(...);   // 裸 this
```

没有 `SafeTask`，也没有 `decoder_stopped_` 之类的早退检查。它只能靠 `VideoReceiveStream2` 成员**声明顺序**兜底：`post_decode_queue_` 声明在 `decode_queue_` 之前（[video_receive_stream2.h:387-391](../../../webrtc/video/video_receive_stream2.h#L387-L391) 与 [:400-403](../../../webrtc/video/video_receive_stream2.h#L400-L403)），所以**析构时 `decode_queue_` 先销毁、`post_decode_queue_` 后销毁**，注释明说这是为了"decoder queue might post tasks to this queue but not the other way around"。

即：安全性依赖「唯一投递者（`decode_queue_`）先于本队列停止」这一不变量，而不是通用机制。一旦有人从别处往 `post_decode_queue_` 投任务，就是 use-after-free。

### 坑 6：`PendingTaskSafetyFlag::alive()` 带序列断言，`SafeTask` 只能在 flag 的归属序列上被求值

```cpp
// api/task_queue/pending_task_safety_flag.cc:67-70
bool PendingTaskSafetyFlag::alive() const {
  RTC_DCHECK_RUN_ON(&main_sequence_);
  return alive_;
}
```

`SafeTask` 的 wrapper 在**任务真正执行时**才调 `alive()`（[pending_task_safety_flag.h:170-174](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L170-L174)）。所以 flag 必须是「在**任务将要执行的队列**上创建」或用 `CreateDetached()`/`ScopedTaskSafetyDetached`（[:153-164](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L153-L164)）。

这解释了 `VideoReceiveStream2::OnEncodedFrame` 为什么写得那么绕：decode 队列的 lambda 里**只取 flag、不查 flag**（查 `decoder_stopped_`），把 `SafeTask` 包在回投 network 线程的那个任务上（[video_receive_stream2.cc:990-1012](../../../webrtc/video/video_receive_stream2.cc#L990-L1012)）——因为 `task_safety_` 属于 network 序列，在 decode 队列上求值会直接撞断言。

`ScopedTaskSafety` 的这条约束在源码注释里写得很清楚："has to be constructed and destructed on the same thread as the potentially dropped tasks would be running on"（[pending_task_safety_flag.h:127-129](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L127-L129)）。

### 坑 7：`TaskQueueStdlib::Delete()` 不是「优雅停机」，而且不能在队列自己身上调

```cpp
// task_queue_stdlib.cc:156-167
void TaskQueueStdlib::Delete() {
  RTC_DCHECK(!IsCurrent());
  { MutexLock lock(&pending_lock_); thread_should_quit_ = true; }
  NotifyWake();
  delete this;          // ← 立刻 delete
}
```

`delete this` 会走到 `PlatformThread` 成员的析构，`PlatformThread::~PlatformThread` 调 `Finalize()`（[platform_thread.cc:140-142](../../../webrtc/rtc_base/platform_thread.cc#L140-L142)、[:172-184](../../../webrtc/rtc_base/platform_thread.cc#L172-L184)）里 `pthread_join`——所以是「同步等到线程退出」。但 `thread_should_quit_` 只是让 `GetNextTask()` 返回 `final_task`，**`delayed_queue_` 里的延时任务在 `ProcessTasks` 收尾时没有像 `pending_queue_` 那样被显式 swap 清空**（[task_queue_stdlib.cc:196-238](../../../webrtc/rtc_base/task_queue_stdlib.cc#L196-L238) 与 [:259-266](../../../webrtc/rtc_base/task_queue_stdlib.cc#L259-L266)），它们随 `TaskQueueStdlib` 对象一起析构。这与 `TaskQueueBase` 文档说的「pending tasks ... will be deleted」结果一致，但文档同时说这条析构保证 "**does not apply to delayed tasks**"（[task_queue_base.h:66](../../../webrtc/api/task_queue/task_queue_base.h#L66)）——所以**不要在延时任务的析构里依赖 `Current()` 指向原队列**。

`RTC_DCHECK(!IsCurrent())` 还意味着**从队列自己的任务里调 `Delete()` 会直接断言失败**（[task_queue_base.h:50-51](../../../webrtc/api/task_queue/task_queue_base.h#L50-L51)）；要销毁自己必须 post 到别的线程去调。

---

## 8. 官方文档的过时之处（已代码验证）

`g3doc/implementation_basics.md` 与 `api/g3doc/threading_design.md` 的 freshness 标记都是 `reviewed: '2026-06-17'`（[implementation_basics.md:3](../../../webrtc/g3doc/implementation_basics.md#L3)），但对照本 commit 有下列偏差：

| 文档说法 | 实际情况 |
|---|---|
| "the NetworkThread cannot do Invoke on the signaling thread"（[implementation_basics.md:34-37](../../../webrtc/g3doc/implementation_basics.md#L34-L37)） | 语义正确，但 `Invoke` 这个函数名已不存在，现名 `BlockingCall`（[thread.h:351](../../../webrtc/rtc_base/thread.h#L351)）。文档引用的是旧 revision 的链接 |
| 文档的 `[5]` 链接指向 `rtc_base/task_utils/pending_task_safety_flag.h`（[implementation_basics.md:191](../../../webrtc/g3doc/implementation_basics.md#L191)） | **该文件已不存在**；现位于 `api/task_queue/pending_task_safety_flag.h`（[pending_task_safety_flag.h:130](../../../webrtc/api/task_queue/pending_task_safety_flag.h#L130)） |
| 只提到 `RecursiveCriticalSection` 和 `std::atomic` 在移除（[implementation_basics.md:116-122](../../../webrtc/g3doc/implementation_basics.md#L116-L122)） | 未提及 `CriticalSection` 已整体消失，Windows 上它就是 `Mutex` 的实现细节（[mutex_critical_section.h:49](../../../webrtc/rtc_base/synchronization/mutex_critical_section.h#L49)） |
| 线程模型只描述 `TaskQueueBase` + `Thread`（[implementation_basics.md:29-37](../../../webrtc/g3doc/implementation_basics.md#L29-L37)） | 未提 worker thread 已删除（[peer_connection_interface.h:1472-1474](../../../webrtc/api/peer_connection_interface.h#L1472-L1474)），仍会让读者按三角色理解 |
| "namespaces `cricket` and `rtc` do not exist; they were removed in 2025"（[implementation_basics.md:136-138](../../../webrtc/g3doc/implementation_basics.md#L136-L138)） | **属实**，全仓库已无 `namespace rtc`；`rtc::Buffer` 现为 `webrtc::Buffer`（[buffer.h:495](../../../webrtc/rtc_base/buffer.h#L495)）。这一点文档是对的，但任务描述里若还写 `rtc::Buffer` 就已过时 |
| `threading_design.md` 称 API 回调线程「does not give any guarantee」（[threading_design.md:37-39](../../../webrtc/api/g3doc/threading_design.md#L37-L39)） | 与本 commit 的 `PeerConnection` 实现基本一致：跨线程回投普遍用 `SafeTask(signaling_thread_safety_.flag(), ...)`（例如 [peer_connection.cc:662-665](../../../webrtc/pc/peer_connection.cc#L662-L665)）。但 `peer_connection.cc` 这一层本文未逐行验证，标为**未确认** |

## 9. 建议阅读顺序
`task_queue_base.h`（201 行，注释即规范）→ `task_queue_stdlib.cc` 的 `GetNextTask`/`ProcessTasks`/`Delete` → `thread.h` + `thread.cc` 的 `Get`/`Dispatch`/`BlockingCallImpl`/`DoDestroy` → `sequence_checker.h` + `sequence_checker_internal.cc` → `pending_task_safety_flag.h`/`.cc` → `copy_on_write_buffer.h`/`.cc` 的 `UnshareAndEnsureCapacity` → `ref_counted_base.h`/`ref_counter.h`/`scoped_refptr.h` → 最后回到 [connection_context.cc:100-160](../../../webrtc/pc/connection_context.cc#L100-L160)，把「线程创建 + Invoke 策略」串起来。
