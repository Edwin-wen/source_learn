---
doc_id: FLOW-09
title: 垃圾回收 —— Scavenge / Mark-Compact / 并发
owner: flow-gc
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/heap/heap.cc：CollectGarbage / PerformGarbageCollection / MarkCompact / Scavenge / 增量标记启动与限额重算"
  - "src/heap/heap-inl.h、heap-allocator.cc、main-allocator.cc：分配快慢路径与分配失败重试"
  - "src/heap/scavenger.cc：新生代复制式收集（Cheney）、晋升判定、转发指针 CAS"
  - "src/heap/mark-compact.cc：老生代标记（MarkLiveObjects）、弱引用清理、疏散压缩（Evacuate / UpdatePointersAfterEvacuation）、清扫入队"
  - "src/heap/concurrent-marking.cc、incremental-marking.cc、incremental-marking-job.cc：并发标记任务与增量标记步进"
  - "src/heap/sweeper.cc、free-list.cc：并发清扫与空闲列表重建"
  - "src/heap/heap-write-barrier*.cc/h、marking-barrier*.cc/h、remembered-set*.h、slot-set.h、mutable-page.h：写屏障与 remembered set"
  - "src/handles/global-handles.{h,cc}、traced-handles.h：全局句柄作为根/弱根的扫描与两阶段弱回调"
  - "src/common/globals.h 的 GarbageCollectionReason / GarbageCollector 枚举"
scope_out:
  - "对象布局与 Map/DescriptorArray 本身（FLOW-07）"
  - "指针压缩、沙箱、TrustedPointerTable/ExternalPointerTable 的间接寻址细节（FLOW-08，本文只到「屏障为何要记表项」）"
  - "wasm 代码空间与分层编译（FLOW-11，只写 GC 侧的两个接触点）"
  - "CppHeap / Oilpan 统一堆的内部实现（本文只写 GC 主链路对它的调用顺序）"
  - "arm64 / ia32 / riscv 等其它架构的屏障代码生成"
entry_anchor: Heap::CollectGarbage @ src/heap/heap.cc:1339
exit_anchor: MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-HEAP"
    from: SetupIsolateDelegate::SetupHeap @ src/init/setup-isolate-full.cc:14
    to:   Heap::SetUp @ src/heap/heap.cc:5276
  - peer: FLOW-07
    direction: in
    anchor_id: "H-OBJECTS-TO-GC"
    from: Map::CopyWithField @ src/objects/map.cc:572
    to:   Heap::AllocateRaw @ src/heap/heap-inl.h:215
  - peer: FLOW-11
    direction: out
    anchor_id: "H-GC-TO-WASM"
    from: Heap::CollectAllAvailableGarbage @ src/heap/heap.cc:1203
    to:   WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，gn/ninja/gm.py/run-tests.py/d8 一律不可用）"
  - "禁止给出任何 GC 暂停耗时、吞吐、停顿分布数字；本文只写「哪段在并发线程、哪段必须在暂停内」，不写毫秒"
  - "flags 的实际生效组合依赖构建配置：src/flags/flag-definitions.h:2620 的 concurrent_marking 在无 V8_ATOMIC_OBJECT_FIELD_WRITES 的构建里被定义为 false（同文件 :2624），本树看不出目标构建选了哪支"
  - "tools/gc-nvp-to-csv.py 与 tools/eval_gc_nvp.py 只能读、不能运行，--trace-gc-nvp 的实际输出格式未在本树验证"
  - "哪些页面会成为疏散候选、疏散多少次，取决于堆的实际碎片分布，需要运行时才能观察"
open_questions:
  - "【已由总控裁定，契约 v1.1 已修订】H-GC-TO-WASM 的 to 已改为 WasmEngine::FlushLiftoffCode（src/wasm/wasm-engine.cc:1075，GC 侧调用点 src/heap/heap.cc:1196），并补辅锚点 GetProcessWideWasmCodePointerTable()->SweepSegments（src/heap/mark-compact.cc:3100）。原 to（CompilationState::TierUpAllFunctions @ src/wasm/module-compiler.cc:918）经核实全树唯一调用点是 src/wasm/c-api.cc:1333（序列化 API），与 GC 无关，已废弃。"
  - "kContextDisposal（globals.h:1701）、kDeserializer（:1704）、kMakeHeapIterable（:1713）三个枚举值在本树没有任何生产者：grep \"GarbageCollectionReason::k<X>\" 除 globals.h 的枚举定义与 ToString 分支外 0 命中。它们是历史残留还是有构建开关控制，本树无法判定。"
  - "Isolate::Freeze 只在 v8_flags.freeze_forces_marking_finalization 为真时才产生 kFrozen（src/execution/isolate.h:2528），该 flag 默认 false（src/flags/flag-definitions.h:2724），因此 kFrozen 在默认配置下同样是不可达路径。"
  - "并发清扫与分配的交互只在「页级」加锁（Sweeper::ParallelSweepPage 取 page->mutex()），分配器拿已清扫页走 Sweeper::GetSweptPageSafe；两者在高竞争下的行为需要运行才能观察，本文不评价。"
  - "docs/heap/compaction.md 提到的 v8_flags.max_compaction_pages 在全树 0 命中，flag 不存在；疏散预算实际由 ComputeEvacuationHeuristics 与 CollectEvacuationCandidates 内部常量决定，本文未逐条列出这些常量。"
---

# FLOW-09 垃圾回收 —— Scavenge / Mark-Compact / 并发

> **本文不写任何暂停耗时数字。** 全文只回答两件事：某段代码跑在哪个线程上，以及它是否必须在「所有 mutator 线程都停下」的窗口里跑。
> 暂停的边界由 `GCTracer::StartAtomicPause` / `GCTracer::StopAtomicPause` 这对埋点界定，不是由函数名界定 —— 见 §3.3。

---

## 1. 一句话总览

一次 GC 从 `Heap::CollectGarbage` 进（[`Heap::CollectGarbage @ src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339)），它先 `SealHandleScope`、禁 JS 执行、跑 prologue 回调，然后 `Heap::SelectGarbageCollector` 按 **space + 原因 + 增量标记是否在跑** 决定走年轻代还是老生代，再在 `IsolateSafepointScope` 里经 `Heap::PerformGarbageCollection` 分流：年轻代走 `Heap::Scavenge` → `ScavengerCollector::CollectGarbage`（复制式 semi-space + 并行），老生代走 `Heap::MarkCompact` → `MarkCompactCollector::Prepare` → `MarkCompactCollector::CollectGarbage`（标记 → 弱引用清理 → 清扫入队 → 疏散 → 起并发清扫），出口是 [`MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525)。

中间跨 3 层：

| 层 | 代表符号 | 职责 |
| --- | --- | --- |
| mutator 分配层 | `MainAllocator::AllocateRaw`、`HeapAllocator::AllocateRawSlowPath` | LAB 内 bump 分配；失败才进入 GC 决策 |
| GC 调度层 | `Heap::CollectGarbage`、`Heap::PerformGarbageCollection` | 选收集器、进 safepoint、起 tracer、跑 prologue/epilogue 回调、重算限额 |
| 收集器算法层 | `ScavengerCollector` / `MarkCompactCollector` / `ConcurrentMarking` / `Sweeper` | 真正的复制、标记、压缩、清扫 |

关键的层次事实：**分配是唯一会「意外」触发 GC 的地方，但 GC 本身不在分配器里实现** —— 分配器只是把失败转成 `Heap::CollectGarbage` 调用（见 §3.1、§3.2）。

---

## 2. 时序图

### 2.1 调用时序（真实符号）

```mermaid
sequenceDiagram
    autonumber
    participant M as Mutator(主线程)
    participant A as MainAllocator
    participant H as Heap
    participant SP as IsolateSafepoint
    participant MC as MarkCompactCollector
    participant SC as ScavengerCollector
    participant CM as ConcurrentMarking
    participant SW as Sweeper

    M->>A: MainAllocator::AllocateRaw
    A->>A: LAB bump（AllocateRawSlow 才走慢路径）
    A->>H: HeapAllocator::CollectGarbage(kAllocationFailure)
    H->>H: Heap::CollectGarbage(space, reason)
    H->>H: SealHandleScope + DisallowJavascriptExecution
    H->>H: InvokeExternalCallbacks(prologue)
    H->>H: Heap::SelectGarbageCollector
    H->>SP: IsolateSafepointScope（PerformGarbageCollection 内）
    SP-->>M: 所有 LocalHeap 停下（暂停开始）
    alt 年轻代
        H->>SC: Heap::Scavenge → ScavengerCollector::CollectGarbage
        SC->>SC: SwapSemiSpaces + 并行 JobTask（PostJob/Join）
    else 老生代
        H->>MC: Heap::MarkCompact → Prepare
        MC->>MC: StartCompaction / StartMarking
        MC->>MC: MarkLiveObjects（收尾增量标记、根、闭包）
        MC->>CM: FinishConcurrentMarking（Join）
        MC->>MC: ClearNonLiveReferences
        MC->>MC: Sweep（只入队）→ Evacuate（复制+改指针）
        MC->>SW: Finish 里 StartSweeperTasks（并发清扫起跑）
    end
    SP-->>M: 恢复（暂停结束）
    SW->>SW: 后台 RawSweep（暂停之外）
    H->>H: GarbageCollectionEpilogue + RecomputeLimits
```

### 2.2 时间轴（每段标符号与是否暂停）

按任务的六段要求先给粗粒度映射，再给代码里真实的 13 步。

**粗粒度六段：**

| 段 | 代表符号 | 线程 | 是否暂停 |
| --- | --- | --- | --- |
| ① 分配 | `MainAllocator::AllocateRaw` | mutator 本线程 | 否 |
| ② 触发 | `Heap::SelectGarbageCollector` | mutator 本线程 | 否 |
| ③ STW 标记（收尾） | `MarkCompactCollector::MarkLiveObjects` | 主线程 + 并行标记 job | **是** |
| ④ 并发 / 增量标记 | `ConcurrentMarking::Run`、`IncrementalMarking::Step` | worker 线程 + 主线程切片 | 否 |
| ⑤ STW 压缩 | `MarkCompactCollector::Evacuate` | 主线程 + 疏散 job | **是** |
| ⑥ 并发清扫 | `Sweeper::StartSweeperTasks` → `Sweeper::RawSweep` | worker 线程 | 否 |

注意 ③ 与 ④ 的时间先后取决于走的是哪条路径：**增量标记路径下 ④ 在 ③ 之前**（先边跑 JS 边标，最后在暂停里收尾）；**原子标记路径下 ④ 整段都在 ③ 里面**（`MarkLiveObjects` 里用并行 job 标记）。这一点是最容易画反的（见 §3.6）。

**代码里真实的 13 步（老生代、增量标记已在跑的情形）：**

| # | 段 | 代表符号 | 线程 | 暂停 |
| --- | --- | --- | --- | --- |
| 1 | 分配撞限额，启动增量标记 | `Heap::StartIncrementalMarkingIfAllocationLimitIsReached` | 主线程（在分配路径上） | 否 |
| 2 | 增量标记启动 | `IncrementalMarking::Start` → `MarkCompactCollector::StartMarking` + `MarkingBarrier::ActivateAll` + `IncrementalMarking::StartBlackAllocation` | 主线程 | 否 |
| 3 | 并发标记推进 | `ConcurrentMarking::Run`（由 `ConcurrentMarking::TryScheduleJob` 投递） | worker | 否 |
| 4 | 增量步进 | `IncrementalMarking::Step`、`IncrementalMarking::AdvanceOnAllocation` | 主线程（分配观察者回调） | 否 |
| 5 | 进入暂停 | `IsolateSafepointScope` → `GCTracer::StartAtomicPause` | 主线程 + 等所有 LocalHeap | **是（起点）** |
| 6 | 释放 LAB、完成清扫 | `Heap::FreeLinearAllocationAreas`、`Heap::CompleteSweepingFull` | 主线程 | 是 |
| 7 | 标记收尾 | `MarkCompactCollector::MarkLiveObjects`（Stop 增量、PublishAll、根、闭包、`FinishConcurrentMarking`） | 主线程 + parallel_marking job | 是 |
| 8 | 弱引用与非活跃引用清理 | `MarkCompactCollector::ClearNonLiveReferences` | 主线程（部分并行项） | 是 |
| 9 | 清扫入队（只准备） | `MarkCompactCollector::Sweep` → `StartSweepSpace` → `Sweeper::StartSweeping` | 主线程 | 是 |
| 10 | 压缩 / 疏散 | `MarkCompactCollector::Evacuate` → `EvacuatePagesInParallel` → `UpdatePointersAfterEvacuation` | 主线程 + `Evacuator::EvacuatePage` job | 是 |
| 11 | 收尾并起并发清扫任务 | `MarkCompactCollector::Finish` → `Sweeper::StartSweeperTasks` | 主线程（只 PostJob） | 是（尾巴） |
| 12 | 退出暂停 | `GCTracer::StopAtomicPause` | 主线程 | **是（终点）** |
| 13 | 后台清扫 | `Sweeper::RawSweep` / `Sweeper::ParallelSweepPage` | worker（或懒清扫时回到 mutator） | 否 |

---

## 3. 分阶段正文

### 3.1 分配：LAB bump 是快路径，GC 不在分配器里

**做什么**：所有堆对象最终都落到 `Heap::AllocateRaw`，它只做一件事 —— 转给 `heap_allocator_->AllocateRaw`。`HeapAllocator` 按 `AllocationType` 把请求分派到各个空间的 `MainAllocator`；`MainAllocator::AllocateRaw` 在 LAB（linear allocation buffer）里做一次 top 指针 bump，只有 top + size 超过 limit 时才进 `MainAllocator::AllocateRawSlow`。慢路径按空间类型选择分配策略：新生代走 `NewSpaceAllocatorPolicy::EnsureAllocation`（先在 semi-space 里找位置，未达目标容量就直接失败返回 false），老生代走 `PagedSpaceAllocatorPolicy::RefillLab` → `PagedSpaceAllocatorPolicy::TryAllocationFromFreeList`。

**关键锚点**：

- [`Heap::AllocateRaw @ src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215)
- [`MainAllocator::AllocateRaw @ src/heap/main-allocator-inl.h:18`](../../../v8/src/heap/main-allocator-inl.h#L18)
- [`MainAllocator::AllocateRawSlow @ src/heap/main-allocator.cc:190`](../../../v8/src/heap/main-allocator.cc#L190)
- [`NewSpaceAllocatorPolicy::EnsureAllocation @ src/heap/main-allocator.cc:441`](../../../v8/src/heap/main-allocator.cc#L441)
- [`PagedSpaceAllocatorPolicy::RefillLab @ src/heap/main-allocator.cc:546`](../../../v8/src/heap/main-allocator.cc#L546)
- [`PagedSpaceAllocatorPolicy::TryAllocationFromFreeList @ src/heap/main-allocator.cc:706`](../../../v8/src/heap/main-allocator.cc#L706)
- [`HeapAllocator::AllocateRawSlowPath @ src/heap/heap-allocator.cc:212`](../../../v8/src/heap/heap-allocator.cc#L212)
- [`Factory::AllocateRaw @ src/heap/factory.cc:304`](../../../v8/src/heap/factory.cc#L304)、[`FactoryBase<Impl>::AllocateRaw @ src/heap/factory-base.cc:1333`](../../../v8/src/heap/factory-base.cc#L1333)、[`Factory::New @ src/heap/factory.cc:311`](../../../v8/src/heap/factory.cc#L311)

**为什么这么设计**：`FactoryBase<Impl>::AllocateRaw` 只是一行转发 `impl()->AllocateRaw(...)`，`Factory` 再转发到 `allocator()->AllocateRawWith<HeapAllocator::kRetryOrFail>`。这三层转发不是抽象洁癖：`Factory` 是「带 handle 的分配接口」，`FactoryBase<Impl>` 让 main-thread 与 background-thread 两个 Factory 共享同一份模板代码，`HeapAllocator` 才持有 LocalHeap 与重试策略。把 GC 触发放在最底层的 `HeapAllocator` 而不是 Factory，才能让「重试一次分配」这个动作与「谁在分配」解耦 —— `HeapAllocator::RetryCustomAllocate` 先试年轻代 GC，再试一次老生代 GC，最后 `CollectAllAvailableGarbage` 兜底。

**常见误解**：以为「分配失败 = 直接 full GC」。实际 `RetryCustomAllocate` 的第一次尝试是**按原 allocation type 收集**（年轻代请求就触发 minor GC），只有年轻代那次也失败、或者请求本来就是老生代，才会升级到 `AllocationType::kOld` 再收一次，`kLastResort` 是第三级。见 [`HeapAllocator::RetryCustomAllocate @ src/heap/heap-allocator.cc:500`](../../../v8/src/heap/heap-allocator.cc#L500)。

### 3.2 触发：`GarbageCollectionReason` 的全部 29 个值，以及谁真的会发

**做什么**：`GarbageCollectionReason` 是一个 `int` 枚举，定义在 `src/common/globals.h`，注释明确要求「值会写进日志，不得重编号、不得复用」。实测共 **29 个具名值 + `NUM_REASONS = 31`**，其中 26 与 30 已被删除并留了注释占位。上限常量在 [`include/v8-internal.h:1577`](../../../v8/include/v8-internal.h#L1577) 的 `kGarbageCollectionReasonMaxValue = 30`，由 `globals.h` 里的 `static_assert` 与 `NUM_REASONS - 1` 对齐。

| 值 | 行 | 实测生产者（`src/` 内，除 globals.h） | 内部/外部 |
| --- | --- | --- | --- |
| `kUnknown` | :1698 | 仅 `GCTracer` 构造默认值 | 内部（占位） |
| `kAllocationFailure` | :1699 | `HeapAllocator::AllocateRawSlowPath`、`FactoryBase` 分配回调、`backing-store`、`wasm-code-manager` | 内部（分配失败） |
| `kAllocationLimit` | :1700 | `Heap::StartIncrementalMarkingIfAllocationLimitIsReached` | 内部（老生代限额） |
| `kContextDisposal` | :1701 | **0 命中** | 死值（见 open_questions） |
| `kCountersExtension` | :1702 | `StatisticsExtension::GetCounters` | 外部（`%GetCounters(true)`） |
| `kDebugger` | :1703 | `Debug::GetLoadedScripts`（[debug.cc:2725](../../../v8/src/debug/debug.cc#L2725)） | 外部（调试器 API） |
| `kDeserializer` | :1704 | **0 命中** | 死值 |
| `kExternalMemoryPressure` | :1705 | `Heap::UpdateExternalMemory`（[heap.cc:6544](../../../v8/src/heap/heap.cc#L6544)）、`AllocateExternalBackingStore` 路径 | 外部驱动（`AdjustAmountOfExternalAllocatedMemory`），原因内部生成 |
| `kFinalizeMarkingViaStackGuard` | :1706 | `IncrementalMarking::AdvanceAndFinalizeIfNecessary` | 内部（stack guard 中断） |
| `kFinalizeMarkingViaTask` | :1707 | `IncrementalMarking::AdvanceAndFinalizeIfComplete` | 内部（增量标记任务） |
| `kFullHashtable` | :1708 | `objects.cc` 里 hash table 扩容失败时连收两次 | 内部 |
| `kHeapProfiler` | :1709 | `HeapProfiler` 多条路径、heap snapshot generator | 外部（profiler API） |
| `kTask` | :1710 | `MinorGCJob::Task::RunInternal`、`IncrementalMarkingJob::Task` | 内部（后台任务） |
| `kLastResort` | :1711 | `HeapAllocator::CollectAllAvailableGarbage`、`Heap::PerformRequestedGC` | 内部（兜底） |
| `kLowMemoryNotification` | :1712 | `Isolate::LowMemoryNotification`（[api.cc:10825](../../../v8/src/api/api.cc#L10825)） | 外部（embedder API） |
| `kMakeHeapIterable` | :1713 | **0 命中** | 死值 |
| `kMemoryPressure` | :1714 | `Heap::CheckMemoryPressure` / `CollectGarbageOnMemoryPressure` | 外部（`MemoryPressureNotification`） |
| `kMemoryReducer` | :1715 | `MemoryReducer` 定时器 | 内部（空闲启发式） |
| `kRuntime` | :1716 | `Runtime_CollectGarbage`（[runtime-debug.cc:609](../../../v8/src/runtime/runtime-debug.cc#L609)） | 外部（`%CollectGarbage`） |
| `kSamplingProfiler` | :1717 | `SamplingHeapProfiler` | 外部（采样堆 profiler） |
| `kSnapshotCreator` | :1718 | `src/snapshot/snapshot.cc` | 外部（快照构建） |
| `kTesting` | :1719 | `GCExtension::InvokeGC`、`Isolate::RequestGarbageCollectionForTesting`、`Runtime_MajorGCForCompilerTesting`、`Runtime_SharedGC` | **最容易被外界驱动** |
| `kExternalFinalize` | :1720 | `CppHeap` 外部终结 | 外部（Oilpan） |
| `kGlobalAllocationLimit` | :1721 | 同 `kAllocationLimit`，走全局限额分支 | 内部 |
| `kMeasureMemory` | :1722 | `memory-measurement.cc` | 外部（`MeasureMemory`） |
| `kBackgroundAllocationFailure` | :1723 | `Heap::PerformRequestedGC`（后台线程请求 GC 后，主线程执行） | 内部 |
| `kCppHeapAllocationFailure` | :1725 | `CppHeap` 分配失败 | 外部（Oilpan） |
| `kFrozen` | :1726 | `Isolate::Freeze` → `Isolate::Freeze(bool)`（[`src/execution/isolate.h:2528`](../../../v8/src/execution/isolate.h#L2528)），受 flag 门控 | 外部（但默认不可达） |
| `kIdleContextDisposal` | :1727 | `Heap::NotifyContextDisposed` 派生的空闲任务 | 外部（`ContextDisposedNotification`） |
| `NUM_REASONS` | :1730 | 哨兵值 31 | — |

**关键锚点**：

- [`GarbageCollectionReason @ src/common/globals.h:1697`](../../../v8/src/common/globals.h#L1697)
- [`ToString @ src/common/globals.h:1737`](../../../v8/src/common/globals.h#L1737)（每个值到人可读字符串的映射；新增值必须同步这里，否则 `UNREACHABLE`）
- [`GarbageCollector @ src/common/globals.h:1863`](../../../v8/src/common/globals.h#L1863)（只有 `SCAVENGER` / `MARK_COMPACTOR` 两个收集器）
- [`kGarbageCollectionReasonMaxValue @ include/v8-internal.h:1577`](../../../v8/include/v8-internal.h#L1577)
- [`Heap::SelectGarbageCollector @ src/heap/heap.cc:558`](../../../v8/src/heap/heap.cc#L558)
- [`Heap::CollectGarbage @ src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339)
- [`Heap::CollectAllGarbage @ src/heap/heap.cc:1159`](../../../v8/src/heap/heap.cc#L1159)
- [`Heap::CollectAllAvailableGarbage @ src/heap/heap.cc:1203`](../../../v8/src/heap/heap.cc#L1203)
- [`Heap::PreciseCollectAllGarbage @ src/heap/heap.cc:1285`](../../../v8/src/heap/heap.cc#L1285)
- [`Heap::CollectGarbageWithRetry @ src/heap/heap.cc:1986`](../../../v8/src/heap/heap.cc#L1986)
- [`Heap::CollectGarbageShared @ src/heap/heap.cc:2268`](../../../v8/src/heap/heap.cc#L2268)
- [`Heap::TriggerAndWaitForGCFromBackgroundThread @ src/heap/heap.cc:2289`](../../../v8/src/heap/heap.cc#L2289)
- [`Heap::PerformRequestedGC @ src/heap/heap.cc:2013`](../../../v8/src/heap/heap.cc#L2013)
- [`Heap::StartIncrementalMarkingIfAllocationLimitIsReached @ src/heap/heap.cc:1816`](../../../v8/src/heap/heap.cc#L1816)
- [`Heap::IncrementalMarkingLimitReached @ src/heap/heap.cc:5147`](../../../v8/src/heap/heap.cc#L5147)
- [`Heap::CheckMemoryPressure @ src/heap/heap.cc:3588`](../../../v8/src/heap/heap.cc#L3588)
- [`Heap::CollectGarbageOnMemoryPressure @ src/heap/heap.cc:3610`](../../../v8/src/heap/heap.cc#L3610)
- [`Heap::MemoryPressureNotification @ src/heap/heap.cc:3645`](../../../v8/src/heap/heap.cc#L3645)
- [`Heap::NotifyContextDisposed @ src/heap/heap.cc:1674`](../../../v8/src/heap/heap.cc#L1674)
- [`Heap::UpdateExternalMemory @ src/heap/heap.cc:6544`](../../../v8/src/heap/heap.cc#L6544)
- [`Isolate::LowMemoryNotification @ src/api/api.cc:10825`](../../../v8/src/api/api.cc#L10825)
- [`Isolate::MemoryPressureNotification @ src/api/api.cc:10881`](../../../v8/src/api/api.cc#L10881)
- [`Isolate::RequestGarbageCollectionForTesting @ src/api/api.cc:10145`](../../../v8/src/api/api.cc#L10145)
- [`Isolate::Freeze @ src/api/api.cc:10917`](../../../v8/src/api/api.cc#L10917)
- [`Runtime_CollectGarbage @ src/runtime/runtime-debug.cc:609`](../../../v8/src/runtime/runtime-debug.cc#L609)
- [`InvokeGC @ src/extensions/gc-extension.cc:191`](../../../v8/src/extensions/gc-extension.cc#L191)
- [`MemoryReducerBase::Create @ src/heap/memory-reducer.cc:33`](../../../v8/src/heap/memory-reducer.cc#L33)
- [`MemoryReducer::NotifyPossibleGarbage @ src/heap/memory-reducer.cc:145`](../../../v8/src/heap/memory-reducer.cc#L145)

**为什么这么设计**：`SelectGarbageCollector` 的判据是**四层短路**，顺序本身就是设计：

1. 请求的 `space` 不是 NEW_SPACE / NEW_LO_SPACE → 直接 `MARK_COMPACTOR`（「GC in old space requested」）；
2. `--gc-global` 或根本没有 new space（`--single-generation`）→ `MARK_COMPACTOR`；
3. 增量标记正在跑 → `MARK_COMPACTOR`（注释写作 "Incremental marking forced finalization"，即既然已经标了一半，就顺势做完 full GC）；
4. `CanPromoteYoungAndExpandOldGeneration(0)` 为假（老生代已经胀不动了）→ `MARK_COMPACTOR`（"scavenge might not succeed"）。

只有四层都不触发，才走 `YoungGenerationCollector()` —— 而它恒等于 `SCAVENGER`。也就是说**「新生代 GC 是默认，老生代 GC 是例外」**，且例外的判据里没有一条是「新空间满了」。

`CollectGarbage` 的注释把一次调用分成三段：prologue 回调 / 主阶段 / epilogue 回调，并强调**回调和 GC 之间可以递归**（回调里分配会再触发 GC），所以回调都包在 `InvokeExternalCallbacks` 里、并且不占 tracer 的 GC cycle。这也是为什么 `gc_callbacks_depth_ > 0` 时 `StartIncrementalMarking` 会直接 return —— 避免在回调里把一次 young GC 变成 full GC，破坏分代假设。

**常见误解**：以为 `GarbageCollectionReason` 是「谁调用 GC」的记录。它其实是「**为什么要收**」的标签，同一个 API 可用不同 reason：`v8::Isolate::LowMemoryNotification` 用 `kLowMemoryNotification`，`RequestGarbageCollectionForTesting` 用 `kTesting`，`%CollectGarbage` 用 `kRuntime`。反过来 `kTesting` 被 10+ 处共用来标记「这是人为触发的」，所以**看到 `kTesting` 只能说明是外部/测试驱动，不能反推是哪条 API**。

### 3.3 进入暂停：`safepoint` 划定边界，不是函数名划定

**做什么**：`Heap::PerformGarbageCollection` 第一件事是构造 `IsolateSafepointScope`，它转发到 `IsolateSafepoint::EnterLocalSafepointScope`：拿主线程 LocalHeap 的锁、`barrier_.Arm()`、给所有正在跑的 `LocalHeap` 置 safepoint 请求位、然后 `Barrier::WaitUntilRunningThreadsInSafepoint` 等到 `stopped_ == running_count`。之后才有 `tracer()->StartAtomicPause()`。

**关键锚点**：

- [`Heap::PerformGarbageCollection @ src/heap/heap.cc:2096`](../../../v8/src/heap/heap.cc#L2096)
- [`IsolateSafepointScope @ src/heap/safepoint.h:168`](../../../v8/src/heap/safepoint.h#L168)
- [`IsolateSafepoint::EnterLocalSafepointScope @ src/heap/safepoint.cc:35`](../../../v8/src/heap/safepoint.cc#L35)
- [`IsolateSafepoint::Barrier::WaitUntilRunningThreadsInSafepoint @ src/heap/safepoint.cc:225`](../../../v8/src/heap/safepoint.cc#L225)
- [`GCTracer @ src/heap/gc-tracer.h:114`](../../../v8/src/heap/gc-tracer.h#L114)
- [`GCTracer::StartAtomicPause @ src/heap/gc-tracer.h:358`](../../../v8/src/heap/gc-tracer.h#L358)
- [`Heap::FreeLinearAllocationAreas @ src/heap/heap.cc:3054`](../../../v8/src/heap/heap.cc#L3054)
- [`Heap::CompleteSweepingFull @ src/heap/heap.cc:1802`](../../../v8/src/heap/heap.cc#L1802)

**为什么这么设计**：暂停的语义是「**没有 mutator 在改堆**」，而 mutator 不只是 JS 线程：后台编译线程持有 `LocalHeap` 并会分配、会写屏障。所以 safepoint 是 per-LocalHeap 的，`LocalHeap::SafepointSlowPath` 在检查点主动睡进屏障。到达 safepoint 之后再 `FreeLinearAllocationAreas`：把每个 LocalHeap 的 LAB 退回空间，两个原因 —— 让疏散候选页选择不必处理页上的 LAB（`IncrementalMarking::Start` 里也有同样一行，注释明说「While we don't need this for correctness, we want to avoid creating additional work for evacuation」），并且保证暂停期间没有线程在 LAB 里写。

**常见误解**：以为「`Heap::CollectGarbage` 一进来就暂停」。实际它前面还有一大段不暂停的准备工作：`SealHandleScope`、`DisallowJavascriptExecution`、`SelectGarbageCollector`、prologue 回调（`InvokeSecondPassPhantomCallbacks`、`CallGCPrologueCallbacks`）、`stack().SetMarkerIfNeededAndCallback` 的栈标记。暂停正式开始于 `PerformGarbageCollection` 里的 `StartAtomicPause`。

### 3.4 新生代：Scavenge 是「并行但停世界」的复制式收集

**做什么**：`Heap::Scavenge` 只做状态切换，真正工作在 `ScavengerCollector::CollectGarbage`：

1. `NewSpace::SwapSemiSpaces` 翻转 to/from，`new_lo_space()->Flip()`；
2. 把老生代里带 old-to-new 槽的页收集成 `old_to_new_chunks`（走 `Heap::CollectPagesWithOldToNewSlots`，避免遍历整个老生代）；
3. **先做 pinning**（保守栈扫描或精确 pinning 时）—— 代码注释明确：pin 必须在任何 scavenge 之前，否则对象已被搬走就无法再 pin；
4. `PostJob` 投递 `ScavengerJobTask`，**主线程同时**遍历根（`RootScavengeVisitor`），worker 线程同时扫 old-to-new 页；
5. 每个被扫到的对象走 `Scavenger::EvacuateObjectDefault`：大对象 → `HandleLargeObject`；`ShouldBePromoted` 为假 → `SemiSpaceCopyObject`；否则 `PromoteObject`；promotion 失败再退回 semi-space copy；都失败 → `FatalProcessOutOfMemory`；
6. `job_handle->Join()` 等所有 worker 结束。

**关键锚点**：

- [`Heap::Scavenge @ src/heap/heap.cc:2443`](../../../v8/src/heap/heap.cc#L2443)
- [`ScavengerCollector @ src/heap/scavenger.h:15`](../../../v8/src/heap/scavenger.h#L15)
- [`ScavengerCollector::CollectGarbage @ src/heap/scavenger.cc:1628`](../../../v8/src/heap/scavenger.cc#L1628)
- [`NewSpace::SwapSemiSpaces @ src/heap/new-spaces.cc:663`](../../../v8/src/heap/new-spaces.cc#L663)
- [`ScavengerJobTask::Run @ src/heap/scavenger.cc:757`](../../../v8/src/heap/scavenger.cc#L757)
- [`Scavenger::ScavengePage @ src/heap/scavenger.cc:2433`](../../../v8/src/heap/scavenger.cc#L2433)
- [`Scavenger::Process @ src/heap/scavenger.cc:2524`](../../../v8/src/heap/scavenger.cc#L2524)
- [`Scavenger::EvacuateObjectDefault @ src/heap/scavenger.cc:2116`](../../../v8/src/heap/scavenger.cc#L2116)
- [`Scavenger::SemiSpaceCopyObject @ src/heap/scavenger.cc:2019`](../../../v8/src/heap/scavenger.cc#L2019)
- [`Scavenger::PromoteObject @ src/heap/scavenger.cc:2038`](../../../v8/src/heap/scavenger.cc#L2038)
- [`Scavenger::TryMigrateObject @ src/heap/scavenger.cc:1963`](../../../v8/src/heap/scavenger.cc#L1963)
- [`NewSpace::ShouldBePromoted @ src/heap/new-spaces-inl.h:92`](../../../v8/src/heap/new-spaces-inl.h#L92)
- [`ShouldPromoteAllYoungObjects @ src/heap/scavenger.cc:1568`](../../../v8/src/heap/scavenger.cc#L1568)
- [`age_mark @ src/heap/new-spaces.h:278`](../../../v8/src/heap/new-spaces.h#L278)

**为什么这么设计**：复制式收集的「happens-before」全靠 **map word 的原子 CAS**。`Scavenger::TryMigrateObject` 先分配目标空间，再用 `relaxed_compare_and_swap_map_word_forwarded` 把源对象的 map word 换成指向目标的转发指针；CAS 失败说明别的 worker 已经搬过，本线程把自己的目标块 `FreeLast` 退回，然后读回转发地址更新槽位。顺序是「**先 CAS 占坑，再拷贝内容**」，注释给了理由：避免在失败路径上白拷贝，也避免依赖非 relaxed 的内存序。转发指针的编码在 [`include/v8-internal.h:67`](../../../v8/include/v8-internal.h#L67)：`kForwardingTag = 0`、`kForwardingTagMask` 取低 2 位，而正常 map 指针低 2 位是 1（tagged pointer），所以「低 2 位为 0」即可判转发。

晋升判据是 `IsAddressBelowAgeMark(object)` —— 对象地址在 `age_mark` 之下说明它活过了上一轮（semi-space 是 bump 分配，越老地址越低），于是直接晋升老生代。这是一个**用地址顺序代替年龄字段**的技巧，省掉每个对象一个 age 字节。

**常见误解**：以为 Scavenge「并发」。它用的是 `PostJob` + `Join`，**主线程 join 在 job 上等全部 worker 结束**，整段仍在 §3.3 的 safepoint 里 —— 这是 **parallel（并行）不是 concurrent（并发）**。V8 里真正的 concurrent 只有并发标记与并发清扫。另一个误解：以为大对象也会被复制；`Scavenger::HandleLargeObject` 直接返回 `REMOVE_SLOT`，`new_lo_space` 靠 `Flip()` 整页翻转，不搬对象。

### 3.5 三色标记：一个 markbit + 两个 worklist

**做什么**：V8 **没有两个颜色位**。每个页有一张 `MarkingBitmap`（[`MarkingBitmap @ src/heap/marking.h:93`](../../../v8/src/heap/marking.h#L93)），每个 `kTaggedSize` 一个字对应 1 bit。`MarkBit::Set` 把 0→1 的原子转换当作「首次标记成功」的判据：返回 true 表示本线程抢到了这个对象，于是把它 push 进 `MarkingWorklists`。于是：

- **白** = markbit 0，且不在任何 worklist；
- **灰** = markbit 1，且还在 worklist 里（或被 `MarkingProgressTracker` 记为大数组未扫完的段）；
- **黑** = markbit 1，且已从 worklist 弹出、字段都访问过。

`MarkingHelper::TryMarkAndPush` 把「TryMark + push」封成一个原子动作；`MarkingWorklists::Local` 是每线程私有视图，满了就把整段 publish 到全局池供别的线程偷。

**关键锚点**：

- [`MarkBit @ src/heap/marking.h:19`](../../../v8/src/heap/marking.h#L19)
- [`MarkingBitmap @ src/heap/marking.h:93`](../../../v8/src/heap/marking.h#L93)
- [`MarkingHelper::TryMarkAndPush @ src/heap/marking-inl.h:347`](../../../v8/src/heap/marking-inl.h#L347)
- [`MarkingState @ src/heap/marking-state.h:38`](../../../v8/src/heap/marking-state.h#L38)
- [`MarkingWorklists @ src/heap/marking-worklist.h:68`](../../../v8/src/heap/marking-worklist.h#L68)
- [`MarkingProgressTracker @ src/heap/marking-progress-tracker.h:30`](../../../v8/src/heap/marking-progress-tracker.h#L30)
- [`MarkCompactCollector::MarkRoots @ src/heap/mark-compact.cc:1872`](../../../v8/src/heap/mark-compact.cc#L1872)
- [`MarkCompactCollector::MarkTransitiveClosureFixpoint @ src/heap/mark-compact.cc:2087`](../../../v8/src/heap/mark-compact.cc#L2087)
- [`MarkCompactCollector::MarkRootsFromConservativeStack @ src/heap/mark-compact.cc:1919`](../../../v8/src/heap/mark-compact.cc#L1919)
- [`MarkCompactCollector::MarkLiveObjects @ src/heap/mark-compact.cc:2507`](../../../v8/src/heap/mark-compact.cc#L2507)

**为什么这么设计**：单 bit + worklist 的存在性来编码灰/黑，省掉一半位图。代价是「黑」不是显式状态，任何需要「这个对象是否已扫完」的判断都得靠 worklist 是否为空 —— 所以 `MarkLiveObjects` 结尾那串 `CHECK(local_marking_worklists_->IsEmpty())` 不是冗余，它是**正确性断言**：worklist 空了才意味着所有灰都变黑。

`MarkingProgressTracker` 解决的是另一个问题：几十 MB 的 `FixedArray` 一次扫完会让一个 marker 线程长时间不响应。`kChunkSize = kMaxRegularHeapObjectSize`，每扫完一个 chunk 就把数组重新 push 回去，让别的线程可以接手剩余 chunk。

**常见误解**：以为「增量标记」和「并发标记」是两套算法。它们是**同一套 marking state + 同一套 worklist，只是推进者不同**：`IncrementalMarking::Step` 是主线程在分配观察者里做小步，`ConcurrentMarking::Run` 是 worker 线程做整段。所以 `MarkLiveObjects` 里既能遇到「增量标了一半」（`incremental_marking->Stop()` 后 `MarkingBarrier::PublishAll` 把各线程本地缓冲刷进全局池），也能遇到「并发任务还在跑」（`MarkCompactCollector::FinishConcurrentMarking` 里 `Join`）。

### 3.6 增量标记的启动点不在 GC 里，在分配路径上

**做什么**：老生代 GC 分两半：**标记的绝大部分可以在暂停外做**，暂停里只做收尾。启动点有两处：

- **分配路径**：`PagedSpaceAllocatorPolicy::EnsureAllocation` 在真正分配前就调 `Heap::StartIncrementalMarkingIfAllocationLimitIsReached`，注释说明这是为了让随后的分配能把新对象直接标黑；
- **外部压力/空闲**：`Heap::CheckMemoryPressure`、`MemoryReducer`、`Heap::StartIncrementalMarkingOnInterrupt`。

启动装配由 `IncrementalMarking::Start` 完成，顺序是：`StartCompaction`（先选疏散候选，这样标记期间就能记录 old-to-old 槽）→ `StartMarking`（建 worklist、marking visitor、清 ephemeron remembered set）→ `MarkingBarrier::ActivateAll` → `StartBlackAllocation` → `MarkRoots` → `ConcurrentMarking::TryScheduleJob`。注意**`MarkRoots` 在这一步就做了，而且不在 GC 暂停内**：靠 `SetIsMarking(true)` 之后的写屏障保证正确性，而不是靠停世界。

**关键锚点**：

- [`Heap::StartIncrementalMarking @ src/heap/heap.cc:1699`](../../../v8/src/heap/heap.cc#L1699)
- [`Heap::StartIncrementalMarkingIfAllocationLimitIsReached @ src/heap/heap.cc:1816`](../../../v8/src/heap/heap.cc#L1816)
- [`Heap::IncrementalMarkingLimitReached @ src/heap/heap.cc:5147`](../../../v8/src/heap/heap.cc#L5147)
- [`IncrementalMarking @ src/heap/incremental-marking.h:55`](../../../v8/src/heap/incremental-marking.h#L55)
- [`IncrementalMarking::Start @ src/heap/incremental-marking.cc:137`](../../../v8/src/heap/incremental-marking.cc#L137)
- [`IncrementalMarking::Step @ src/heap/incremental-marking.cc:647`](../../../v8/src/heap/incremental-marking.cc#L647)
- [`IncrementalMarking::AdvanceOnAllocation @ src/heap/incremental-marking.cc:601`](../../../v8/src/heap/incremental-marking.cc#L601)
- [`IncrementalMarking::StartBlackAllocation @ src/heap/incremental-marking.cc:274`](../../../v8/src/heap/incremental-marking.cc#L274)
- [`IncrementalMarking::Stop @ src/heap/incremental-marking.cc:388`](../../../v8/src/heap/incremental-marking.cc#L388)
- [`IncrementalMarkingJob::ScheduleTask @ src/heap/incremental-marking-job.cc:53`](../../../v8/src/heap/incremental-marking-job.cc#L53)
- [`MarkCompactCollector::StartMarking @ src/heap/mark-compact.cc:442`](../../../v8/src/heap/mark-compact.cc#L442)
- [`MarkCompactCollector::StartCompaction @ src/heap/mark-compact.cc:354`](../../../v8/src/heap/mark-compact.cc#L354)
- [`MarkCompactCollector::CollectEvacuationCandidates @ src/heap/mark-compact.cc:649`](../../../v8/src/heap/mark-compact.cc#L649)
- [`MarkingBarrier::ActivateAll @ src/heap/marking-barrier.cc:264`](../../../v8/src/heap/marking-barrier.cc#L264)
- [`MarkingBarrier::DeactivateAll @ src/heap/marking-barrier.cc:301`](../../../v8/src/heap/marking-barrier.cc#L301)
- [`MarkingBarrier::PublishAll @ src/heap/marking-barrier.cc:335`](../../../v8/src/heap/marking-barrier.cc#L335)
- [`ConcurrentMarking @ src/heap/concurrent-marking.h:34`](../../../v8/src/heap/concurrent-marking.h#L34)
- [`ConcurrentMarking::Run @ src/heap/concurrent-marking.cc:297`](../../../v8/src/heap/concurrent-marking.cc#L297)
- [`ConcurrentMarking::TryScheduleJob @ src/heap/concurrent-marking.cc:441`](../../../v8/src/heap/concurrent-marking.cc#L441)
- [`ConcurrentMarking::Join @ src/heap/concurrent-marking.cc:511`](../../../v8/src/heap/concurrent-marking.cc#L511)
- [`Heap::FinalizeIncrementalMarkingAtomicallyIfRunning @ src/heap/heap.cc:3363`](../../../v8/src/heap/heap.cc#L3363)

**为什么这么设计**：`IncrementalMarkingLimit` 分 `kNoLimit / kSoftLimit / kHardLimit / kFallbackForEmbedderLimit` 四档。`kHardLimit` 且主线程在跑 → 立刻 `StartIncrementalMarking`；主线程不在跑（后台线程撞限额）→ 只能 `RequestStartIncrementalMarking` 打中断位并 `ScheduleTask`，因为 GC 必须在主线程发起（`CollectGarbage` 里 `CHECK(isolate_->IsOnCentralStack())` 就是这条约束）。`kSoftLimit` 只排任务不强制。这套分层是为了让「限额到了」不等于「立刻停世界」：先排一个可以被打断的标记任务。

`StartBlackAllocation` 的存在也是同理：增量标记一旦开跑，新分配的老生代对象**直接按黑处理**（`--black-allocated-pages` 时把页标成 black-allocated 并清空 freelist/LAB，否则把现有 LAB 标黑），这样 marker 不需要为每个新对象单独标一次，也不会把「刚分配、mutator 还持有指针」的对象当成白。

**常见误解**：以为 `IncrementalMarking::Start` 是在 `Heap::CollectGarbage` 里调用的。**不是**：它在分配路径、内存压力、memory reducer 这些「非 GC 调用栈」上调用，而且调用时根本不在暂停里。真正的 GC 暂停里做的是 `MarkLiveObjects` —— 把这条已经开始（或还没开始）的标记**收尾**。

### 3.7 压缩：先记槽、再搬、最后统一改指针

**做什么**：`MarkCompactCollector::Evacuate` 是固定四段：

1. `EvacuatePrologue` —— 把 new space 里 live_bytes > 0 的页塞进 `new_space_evacuation_pages_` 并 `SwapSemiSpaces`，new_lo_space `Flip()`；
2. `EvacuatePagesInParallel` —— 先 `PinPreciseRootsIfNeeded`，再 `PostJob` 起 `Evacuator` 并行搬页；每个 `Evacuator::EvacuatePage` 用 `LiveObjectVisitor::VisitMarkedObjects` 遍历页上被标黑的对象，`RawMigrateObject` 分配目标块 + `Heap::CopyBlock` + `set_map_word_forwarded`（实测在 [`mark-compact.cc:1605`](../../../v8/src/heap/mark-compact.cc#L1605)），然后 `RecordMigratedSlotVisitor` 把「新副本里指向年轻代 / 指向别的疏散候选 / 指向 shared」的槽重新记到目标页的 remembered set 上；
3. `UpdatePointersAfterEvacuation` —— 遍历所有根（`PointersUpdatingVisitor`，跳过 external string table / 保守栈 / read-only builtins），再 `UpdatePointersInClientHeaps`，再按页处理 `OLD_TO_OLD` 的 `RememberedSetUpdatingItem`，最后 `UpdatePointersInPointerTables` 处理 TrustedPointerTable / ExternalPointerTable / JSDispatchTable 里指向被搬对象的表项；
4. `EvacuateEpilogue` —— 释放被搬空的页，中止的候选页走 `PostProcessAbortedEvacuationCandidates`（`NormalPage::AbortEvacuation` 之后要补记这些页上未搬对象的槽）。

**关键锚点**：

- [`MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525)
- [`MarkCompactCollector::Evacuate @ src/heap/mark-compact.cc:5003`](../../../v8/src/heap/mark-compact.cc#L5003)
- [`MarkCompactCollector::EvacuatePrologue @ src/heap/mark-compact.cc:4306`](../../../v8/src/heap/mark-compact.cc#L4306)
- [`MarkCompactCollector::EvacuatePagesInParallel @ src/heap/mark-compact.cc:4868`](../../../v8/src/heap/mark-compact.cc#L4868)
- [`MarkCompactCollector::UpdatePointersAfterEvacuation @ src/heap/mark-compact.cc:5472`](../../../v8/src/heap/mark-compact.cc#L5472)
- [`MarkCompactCollector::UpdatePointersInPointerTables @ src/heap/mark-compact.cc:5633`](../../../v8/src/heap/mark-compact.cc#L5633)
- [`MarkCompactCollector::RecordSlot @ src/heap/mark-compact-inl.h:59`](../../../v8/src/heap/mark-compact-inl.h#L59)
- [`MarkCompactCollector::PostProcessAbortedEvacuationCandidates @ src/heap/mark-compact.cc:5761`](../../../v8/src/heap/mark-compact.cc#L5761)
- [`CollectRememberedSetUpdatingItems @ src/heap/mark-compact.cc:5454`](../../../v8/src/heap/mark-compact.cc#L5454)
- [`Evacuator::EvacuatePage @ src/heap/mark-compact.cc:4477`](../../../v8/src/heap/mark-compact.cc#L4477)
- [`LiveObjectVisitor::VisitMarkedObjects @ src/heap/mark-compact.cc:4532`](../../../v8/src/heap/mark-compact.cc#L4532)
- [`RecordMigratedSlotVisitor @ src/heap/mark-compact.cc:1280`](../../../v8/src/heap/mark-compact.cc#L1280)
- [`PointersUpdatingVisitor @ src/heap/mark-compact.cc:4201`](../../../v8/src/heap/mark-compact.cc#L4201)
- [`NormalPage::MarkEvacuationCandidate @ src/heap/normal-page.cc:107`](../../../v8/src/heap/normal-page.cc#L107)
- [`NormalPage::AbortEvacuation @ src/heap/normal-page.cc:124`](../../../v8/src/heap/normal-page.cc#L124)
- [`MarkCompactCollector::AddEvacuationCandidate @ src/heap/mark-compact.cc:330`](../../../v8/src/heap/mark-compact.cc#L330)

**为什么这么设计**：压缩是**选择性**的，不是每次 full GC 都压。`StartCompaction` 有一串 bailout：`--no-compact`、序列化器开启、既不是 `compaction_on_regular_gcs` 也不是各种 stress flag 也不是 `ShouldReduceMemory()` / `ShouldOptimizeForMemoryUsage()`、以及 `--no-compact-with-stack` 且当前 GC 带着栈 —— 任一成立就直接 `return false`。原因是压缩的代价全在「改指针」：必须把所有指向被搬对象的位置都找出来。V8 把这个代价压到最低的办法是**只记录指向疏散候选页的槽**（`RecordSlot` 里 `!value_chunk->IsEvacuationCandidate()` 就 return），而不是记录所有老生代指针。

`NormalPage::MarkEvacuationCandidate` 还顺手做了一件不显眼但关键的事：`free_list()->EvictFreeListItems(this)` —— 把该页从空闲列表摘掉，这样标记期间不会有新对象分配到候选页上（否则刚分配的对象没有标记位、也没人给它记槽）。

**常见误解**：以为「对象被搬走后，先改指针再释放旧页」是唯一顺序。**`Sweep()` 在 `Evacuate()` 之前**（`mark-compact.cc` 里 `Sweep(); Evacuate(); Finish();` 三行连着），而且 `Sweeper::StartSweeping` 里对页做了排序，注释写明：**先扫空闲字节最多的页，是为了疏散时有更大可能直接找到已扫过、有空闲空间的页放对象，而不必等更多页扫完**。所以「先压缩再清扫」的直觉是反的 —— 清扫的「入队+排序」必须先发生。

### 3.8 清扫：为什么能并发，以及它跟空闲列表的关系

**做什么**：`MarkCompactCollector::Sweep` **不扫内存**，它只做两件事：对每个空间 `StartSweepSpace`（跳过疏散候选页、跳过 black-allocated 页、`live_bytes == 0` 的页只留一个其余直接 `ReleasePage`），把剩下的页 `Sweeper::AddPage` 进 `sweeping_list_`；然后 `Sweeper::StartSweeping` 按「空闲字节多者优先」排序。真正的清扫在 `MarkCompactCollector::Finish` 尾部 `Sweeper::StartSweeperTasks` 之后由 worker 跑 `Sweeper::RawSweep`：按 `MarkingBitmap` 找出存活对象之间的空洞，`FreeAndProcessFreedMemory` → `PagedSpaceBase::FreeDuringSweep` → `FreeInternal<during_sweep=true>` 把空洞挂回该页的空闲列表分类，同时 `CleanupRememberedSetEntriesForFreedMemory` 清掉指向已死内存的 remembered set 槽。

**关键锚点**：

- [`MarkCompactCollector::Sweep @ src/heap/mark-compact.cc:5933`](../../../v8/src/heap/mark-compact.cc#L5933)
- [`MarkCompactCollector::StartSweepSpace @ src/heap/mark-compact.cc:5844`](../../../v8/src/heap/mark-compact.cc#L5844)
- [`Sweeper @ src/heap/sweeper.h:36`](../../../v8/src/heap/sweeper.h#L36)
- [`Sweeper::StartSweeping @ src/heap/sweeper.cc:314`](../../../v8/src/heap/sweeper.cc#L314)
- [`Sweeper::StartSweeperTasks @ src/heap/sweeper.cc:330`](../../../v8/src/heap/sweeper.cc#L330)
- [`Sweeper::RawSweep @ src/heap/sweeper.cc:577`](../../../v8/src/heap/sweeper.cc#L577)
- [`Sweeper::ParallelSweepPage @ src/heap/sweeper.cc:266`](../../../v8/src/heap/sweeper.cc#L266)
- [`Sweeper::FreeAndProcessFreedMemory @ src/heap/sweeper.cc:417`](../../../v8/src/heap/sweeper.cc#L417)
- [`Sweeper::FinishJobs @ src/heap/sweeper.cc:356`](../../../v8/src/heap/sweeper.cc#L356)
- [`Sweeper::EnsureCompleted @ src/heap/sweeper.cc:387`](../../../v8/src/heap/sweeper.cc#L387)
- [`PagedSpaceBase::FreeDuringSweep @ src/heap/paged-spaces-inl.h:138`](../../../v8/src/heap/paged-spaces-inl.h#L138)
- [`PagedSpaceBase::RefillFreeList @ src/heap/paged-spaces.cc:456`](../../../v8/src/heap/paged-spaces.cc#L456)
- [`FreeList @ src/heap/free-list.h:153`](../../../v8/src/heap/free-list.h#L153)
- [`FreeList::Free @ src/heap/free-list.cc:187`](../../../v8/src/heap/free-list.cc#L187)
- [`FreeList::Allocate @ src/heap/free-list.cc:233`](../../../v8/src/heap/free-list.cc#L233)
- [`MarkCompactCollector::Finish @ src/heap/mark-compact.cc:868`](../../../v8/src/heap/mark-compact.cc#L868)
- [`Heap::EnsureSweepingCompleted @ src/heap/heap.cc:7151`](../../../v8/src/heap/heap.cc#L7151)

**为什么这么设计**：清扫能并发，是因为**它只读标记位、只写本页的空闲列表**：一个页同一时刻只被一个 sweeper 持有（`ParallelSweepPage` 里先 `base::MutexGuard guard(page->mutex())` 并把 `ConcurrentSweepingState` 从 `kPendingSweeping` 置成 `kInProgress`），页与页之间不需要同步。分配器要拿新页时走 `Sweeper::GetSweptPageSafe`（已扫完列表），要在一个还没扫的页上分配则走 `Sweeper::EnsurePageIsSwept` → 必要时 `WaitForPageToBeSwept`。所以「并发清扫」不是无锁，而是**锁粒度 = 页**。

「懒清扫」（lazy sweeping）是同一套机制的另一条触发路径：`--concurrent-sweeping` 关掉，或者并发任务来不及，清扫就在 mutator 分配新页时按需进行（`SweepingMode::kLazyOrConcurrent`）。

**常见误解**：以为 `MarkCompactCollector::Sweep()` 结束时内存已经可以复用。实际上它只是把页排进队列；`Finish()` 里的 `StartSweeperTasks` 也**只是 PostJob**（`Sweeper::SweepingState::StartConcurrentSweeping` 里 `V8::GetCurrentPlatform()->PostJob(...)`）。真正「扫完」的保证点有两个：下一次 GC 开头的 `Heap::CompleteSweepingFull` / `CompleteSweepingYoung`，以及分配时的 `EnsurePageIsSwept`。这也解释了一个反直觉现象：**一次 full GC 的「清扫」会计入下一次 GC 的耗时统计**。

### 3.9 写屏障：四条不变式，一个四段式实现

**做什么**：`WriteBarrier::CombinedWriteBarrierInternal` 是 C++ 侧的快速路径，两个 chunk flag 决定是否落到 `CombinedWriteBarrierInternalSlow`：

```text
host_chunk->PointersFromHereAreInteresting() == false  -> return（最常见：host 是年轻代/只读）
value_chunk->PointersToHereAreInteresting()  == false  -> return（标值不是灰/不在候选页，且标记没开）
否则 -> CombinedWriteBarrierInternalSlow：
        host 非年轻代/非 shared 且 value 是年轻代/shared -> GenerationalBarrierSlow
        IsMarking(isolate, host)                          -> MarkingSlow -> MarkingBarrier::Write
```

`GenerationalBarrierSlow` 按线程分叉：主线程插 `OLD_TO_NEW`（非原子），非主线程插 `OLD_TO_NEW_BACKGROUND`（原子）—— 这就是为什么 remembered set 类型比「老→新」多一个 `_BACKGROUND`。标记屏障走 `MarkingBarrier::Write`，它把 value 标灰并 push 进 worklist，必要时同时记 `OLD_TO_OLD`（指向疏散候选页）与 shared 相关的槽。

**关键锚点**：

- [`WriteBarrier @ src/heap/heap-write-barrier.h:70`](../../../v8/src/heap/heap-write-barrier.h#L70)
- [`WriteBarrier::CombinedWriteBarrierInternal @ src/heap/heap-write-barrier-inl.h:65`](../../../v8/src/heap/heap-write-barrier-inl.h#L65)
- [`WriteBarrier::CombinedWriteBarrierInternalSlow @ src/heap/heap-write-barrier.cc:426`](../../../v8/src/heap/heap-write-barrier.cc#L426)
- [`WriteBarrier::GenerationalBarrierSlow @ src/heap/heap-write-barrier.cc:452`](../../../v8/src/heap/heap-write-barrier.cc#L452)
- [`WriteBarrier::MarkingSlow @ src/heap/heap-write-barrier.cc:34`](../../../v8/src/heap/heap-write-barrier.cc#L34)
- [`MarkingBarrier @ src/heap/marking-barrier.h:26`](../../../v8/src/heap/marking-barrier.h#L26)
- [`MarkingBarrier::Write @ src/heap/marking-barrier.cc:40`](../../../v8/src/heap/marking-barrier.cc#L40)
- [`MacroAssembler::RecordWrite @ src/codegen/x64/macro-assembler-x64.cc:1205`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L1205)（Sparkplug 路径，x64）
- [`RememberedSet @ src/heap/remembered-set.h:90`](../../../v8/src/heap/remembered-set.h#L90)
- [`RememberedSetOperations @ src/heap/remembered-set.h:25`](../../../v8/src/heap/remembered-set.h#L25)
- [`RememberedSetType @ src/heap/mutable-page.h:30`](../../../v8/src/heap/mutable-page.h#L30)
- [`SlotSet @ src/heap/slot-set.h:127`](../../../v8/src/heap/slot-set.h#L127)
- [`GlobalHandles @ src/handles/global-handles.h:31`](../../../v8/src/handles/global-handles.h#L31)
- [`GlobalHandles::IterateStrongRoots @ src/handles/global-handles.h:89`](../../../v8/src/handles/global-handles.h#L89)
- [`GlobalHandles::IterateYoungStrongAndDependentRoots @ src/handles/global-handles.cc:719`](../../../v8/src/handles/global-handles.cc#L719)
- [`GlobalHandles::InvokeFirstPassWeakCallbacks @ src/handles/global-handles.cc:826`](../../../v8/src/handles/global-handles.cc#L826)
- [`GlobalHandles::PostGarbageCollectionProcessing @ src/handles/global-handles.cc:872`](../../../v8/src/handles/global-handles.cc#L872)
- [`TracedHandles::SetIsMarking @ src/handles/traced-handles.h:302`](../../../v8/src/handles/traced-handles.h#L302)

**为什么这么设计**：`RememberedSetType` 有 8 个值（另一个 `NUMBER_OF_REMEMBERED_SET_TYPES` 是哨兵）：`OLD_TO_NEW`、`OLD_TO_NEW_BACKGROUND`、`OLD_TO_OLD`、`OLD_TO_SHARED`、`TRUSTED_TO_CODE`、`TRUSTED_TO_TRUSTED`、`TRUSTED_TO_SHARED_TRUSTED`、`SURVIVOR_TO_EXTERNAL_POINTER`。分这么细是因为每一对的**维护者与消费者都不同**：

| 类型 | 谁写 | 谁读 |
| --- | --- | --- |
| `OLD_TO_NEW` / `_BACKGROUND` | 写屏障（主线程 / 后台线程） | Scavenge 的 old-to-new 页扫描 |
| `OLD_TO_OLD` | 标记访问器 `MarkCompactCollector::RecordSlot` + 写屏障 | `Evacuate` 的 `RememberedSetUpdatingItem` |
| `OLD_TO_SHARED` / `TRUSTED_TO_SHARED_TRUSTED` | client isolate 的写屏障 | shared space GC |
| `TRUSTED_TO_CODE` / `TRUSTED_TO_TRUSTED` | protected/trusted 指针写屏障 | TrustedSpace/CodeSpace 压缩 |
| `SURVIVOR_TO_EXTERNAL_POINTER` | 年轻代提升时的 EPT 迁移 | ExternalPointerTable 的 evacuation |

页级登记还用了「只跟踪有槽的页」这个优化：`Heap` 维护 `old_to_new_pages_`，`Heap::CollectPagesWithOldToNewSlots` 直接拿这份列表而不是遍历老生代所有页。

**常见误解**：以为只有一个写屏障。实际是**四条不变式叠在一条调用链上**：分代（老→新）、增量/并发标记（黑→白）、压缩（指向候选页的槽）、shared（client→shared）。V8 把它们合成一次 `CombinedWriteBarrierInternal`，用两个 chunk flag 做联合快速剪枝 —— 这也是为什么「只开 `--no-incremental-marking`」并不会让屏障整条消失：分代屏障是无条件开启的。

### 3.10 收尾：弱回调、限额重算、以及「下一次 GC 才开始」

**做什么**：`PerformGarbageCollection` 的主阶段之后是固定顺序的收尾：`UpdateSurvivalStatistics` → 清 `objs_since_last_young` → `GlobalHandles::InvokeFirstPassWeakCallbacks`（第一遍弱回调，不允许分配）→ CppHeap `CompactAndSweep`（仅 full）→ 清 stub cache；回到 `CollectGarbage` 后再 `GarbageCollectionEpilogue`、`RecomputeLimits`；最后 `InvokeExternalCallbacks` 跑 epilogue 回调 + `GlobalHandles::PostGarbageCollectionProcessing`（第二遍 phantom 回调，这里允许分配、甚至允许再触发 GC）。

**关键锚点**：

- [`Heap::GarbageCollectionEpilogue @ src/heap/heap.cc:1108`](../../../v8/src/heap/heap.cc#L1108)
- [`Heap::RecomputeLimits @ src/heap/heap.cc:2350`](../../../v8/src/heap/heap.cc#L2350)
- [`Heap::UpdateSurvivalStatistics @ src/heap/heap.cc:2028`](../../../v8/src/heap/heap.cc#L2028)
- [`HeapLimits::UpdateAllocationLimits @ src/heap/heap-controller.cc:240`](../../../v8/src/heap/heap-controller.cc#L240)
- [`Heap::IterateRoots @ src/heap/heap.cc:4132`](../../../v8/src/heap/heap.cc#L4132)
- [`Heap::ClearPagesWithOldToNewSlots @ src/heap/heap.cc:6504`](../../../v8/src/heap/heap.cc#L6504)
- [`Heap::CollectPagesWithOldToNewSlots @ src/heap/heap.cc:6514`](../../../v8/src/heap/heap.cc#L6514)
- [`Heap::MakeHeapIterable @ src/heap/heap.cc:3034`](../../../v8/src/heap/heap.cc#L3034)
- [`MarkCompactCollector::ClearNonLiveReferences @ src/heap/mark-compact.cc:2772`](../../../v8/src/heap/mark-compact.cc#L2772)

**为什么这么设计**：两遍弱回调是硬约束。第一遍在暂停里跑，声明「不许分配」，因为此时堆还处于「已标完但还没完全恢复可分配状态」；第二遍被推迟到 `PostGarbageCollectionProcessing`，允许分配，因此可能在回调里递归触发 GC —— `CollectGarbage` 的注释专门提醒这点，并说这类回调「cannot be related exactly to garbage collection cycles」，所以它们被放在 tracer 的 GC scope 之外。

限额重算 `RecomputeLimits` 决定了「下一次 GC 什么时候来」：它调 `HeapLimits::UpdateAllocationLimits`，用 `V8HeapTrait::BoundAllocationLimit` 把新限额夹在 `current_size + kMinimumAllocationLimitGrowingStep`（8 MB）与上限之间。

**常见误解**：以为 full GC 会把老生代收缩到实际存活大小。实际还要看 `HeapGrowingMode`（`kSlow / kConservative / kMinimal / kDefault`）与 `ShouldReduceMemory()`；只有 `CollectAllAvailableGarbage` 才带 `GCFlag::kReduceMemoryFootprint` 并释放页池。

---

## 4. 锚点表

### 4.1 分配与分配失败路径

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Heap::AllocateRaw` | [`src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215) | 分配总入口，一行转发到 HeapAllocator |
| 2 | `MainAllocator::AllocateRaw` | [`src/heap/main-allocator-inl.h:18`](../../../v8/src/heap/main-allocator-inl.h#L18) | LAB bump 快路径 |
| 3 | `MainAllocator::AllocateRawSlow` | [`src/heap/main-allocator.cc:190`](../../../v8/src/heap/main-allocator.cc#L190) | 快路径失败后的慢路径 |
| 4 | `NewSpaceAllocatorPolicy::EnsureAllocation` | [`src/heap/main-allocator.cc:441`](../../../v8/src/heap/main-allocator.cc#L441) | 新生代取页/LAB 重置 |
| 5 | `PagedSpaceAllocatorPolicy::RefillLab` | [`src/heap/main-allocator.cc:546`](../../../v8/src/heap/main-allocator.cc#L546) | 老生代 LAB 补充，先试空闲列表 |
| 6 | `PagedSpaceAllocatorPolicy::TryAllocationFromFreeList` | [`src/heap/main-allocator.cc:706`](../../../v8/src/heap/main-allocator.cc#L706) | 清扫产出的空闲列表在此被消费 |
| 7 | `HeapAllocator::AllocateRawSlowPath` | [`src/heap/heap-allocator.cc:212`](../../../v8/src/heap/heap-allocator.cc#L212) | 带重试的分配，GC 的实际触发点 |
| 8 | `HeapAllocator::RetryCustomAllocate` | [`src/heap/heap-allocator.cc:500`](../../../v8/src/heap/heap-allocator.cc#L500) | 三级重试：原类型 → 老生代 → last resort |
| 9 | `HeapAllocator::CollectGarbage` | [`src/heap/heap-allocator.cc:163`](../../../v8/src/heap/heap-allocator.cc#L163) | 主线程直接收，后台线程转请求 |
| 10 | `Heap::CollectGarbageWithRetry` | [`src/heap/heap.cc:1986`](../../../v8/src/heap/heap.cc#L1986) | 按 space 推 allocation type 后重试 |
| 11 | `Factory::AllocateRaw` | [`src/heap/factory.cc:304`](../../../v8/src/heap/factory.cc#L304) | handle 层分配到 HeapAllocator 的桥 |
| 12 | `FactoryBase<Impl>::AllocateRaw` | [`src/heap/factory-base.cc:1333`](../../../v8/src/heap/factory-base.cc#L1333) | 模板转发，main/background Factory 共用 |
| 13 | `Factory::New` | [`src/heap/factory.cc:311`](../../../v8/src/heap/factory.cc#L311) | 按 Map 造对象的常用入口 |

### 4.2 触发与调度

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 14 | `GarbageCollectionReason` | [`src/common/globals.h:1697`](../../../v8/src/common/globals.h#L1697) | 29 个具名值 + NUM_REASONS 哨兵 |
| 15 | `ToString` | [`src/common/globals.h:1737`](../../../v8/src/common/globals.h#L1737) | reason 到字符串，新增值必须同步 |
| 16 | `GarbageCollector` | [`src/common/globals.h:1863`](../../../v8/src/common/globals.h#L1863) | 只有 SCAVENGER 与 MARK_COMPACTOR |
| 17 | `kGarbageCollectionReasonMaxValue` | [`include/v8-internal.h:1577`](../../../v8/include/v8-internal.h#L1577) | 直方图桶上限 30 |
| 18 | `Heap::SelectGarbageCollector` | [`src/heap/heap.cc:558`](../../../v8/src/heap/heap.cc#L558) | 四层短路决定年轻代还是老生代 |
| 19 | `Heap::CollectGarbage` | [`src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339) | 本次流程入口，三段式 prologue/main/epilogue |
| 20 | `Heap::PerformGarbageCollection` | [`src/heap/heap.cc:2096`](../../../v8/src/heap/heap.cc#L2096) | safepoint + 起 tracer + 分流 |
| 21 | `Heap::CollectAllGarbage` | [`src/heap/heap.cc:1159`](../../../v8/src/heap/heap.cc#L1159) | 以 OLD_SPACE 为参数转调 CollectGarbage |
| 22 | `Heap::CollectAllAvailableGarbage` | [`src/heap/heap.cc:1203`](../../../v8/src/heap/heap.cc#L1203) | 反复收直到根集稳定，最少 2 次最多 7 次 |
| 23 | `Heap::PreciseCollectAllGarbage` | [`src/heap/heap.cc:1285`](../../../v8/src/heap/heap.cc#L1285) | 先原子终结增量标记再收 |
| 24 | `Heap::CollectGarbageShared` | [`src/heap/heap.cc:2268`](../../../v8/src/heap/heap.cc#L2268) | shared space GC 入口，跨 isolate |
| 25 | `Heap::TriggerAndWaitForGCFromBackgroundThread` | [`src/heap/heap.cc:2289`](../../../v8/src/heap/heap.cc#L2289) | 后台线程请求主线程收并等待 |
| 26 | `Heap::PerformRequestedGC` | [`src/heap/heap.cc:2013`](../../../v8/src/heap/heap.cc#L2013) | 主线程执行被请求的 GC |
| 27 | `Heap::StartIncrementalMarkingIfAllocationLimitIsReached` | [`src/heap/heap.cc:1816`](../../../v8/src/heap/heap.cc#L1816) | 按 kHard/kSoft 限额决定起点 |
| 28 | `Heap::IncrementalMarkingLimitReached` | [`src/heap/heap.cc:5147`](../../../v8/src/heap/heap.cc#L5147) | 返回 (limit, reason 字符串) |
| 29 | `Heap::CheckMemoryPressure` | [`src/heap/heap.cc:3588`](../../../v8/src/heap/heap.cc#L3588) | critical 直接收，moderate 起增量标记 |
| 30 | `Heap::CollectGarbageOnMemoryPressure` | [`src/heap/heap.cc:3610`](../../../v8/src/heap/heap.cc#L3610) | 内存压力下的 full GC 与二次决策 |
| 31 | `Heap::MemoryPressureNotification` | [`src/heap/heap.cc:3645`](../../../v8/src/heap/heap.cc#L3645) | embedder 通知的落点 |
| 32 | `Heap::NotifyContextDisposed` | [`src/heap/heap.cc:1674`](../../../v8/src/heap/heap.cc#L1674) | 派发空闲期年轻代 GC |
| 33 | `Heap::UpdateExternalMemory` | [`src/heap/heap.cc:6544`](../../../v8/src/heap/heap.cc#L6544) | 外部内存超限或撞堆上限时触发 |
| 34 | `Isolate::LowMemoryNotification` | [`src/api/api.cc:10825`](../../../v8/src/api/api.cc#L10825) | 公开 API 到 kLowMemoryNotification |
| 35 | `Isolate::MemoryPressureNotification` | [`src/api/api.cc:10881`](../../../v8/src/api/api.cc#L10881) | 公开 API 到 kMemoryPressure |
| 36 | `Isolate::RequestGarbageCollectionForTesting` | [`src/api/api.cc:10145`](../../../v8/src/api/api.cc#L10145) | 公开 API 到 kTesting，需 --expose-gc |
| 37 | `Isolate::Freeze` | [`src/api/api.cc:10917`](../../../v8/src/api/api.cc#L10917) | frozen 通知，受 flag 门控 |
| 38 | `Runtime_CollectGarbage` | [`src/runtime/runtime-debug.cc:609`](../../../v8/src/runtime/runtime-debug.cc#L609) | %CollectGarbage 到 kRuntime |
| 39 | `InvokeGC` | [`src/extensions/gc-extension.cc:191`](../../../v8/src/extensions/gc-extension.cc#L191) | gc() 扩展，minor/major/last-resort 分支 |
| 40 | `MemoryReducerBase::Create` | [`src/heap/memory-reducer.cc:33`](../../../v8/src/heap/memory-reducer.cc#L33) | 空闲启发式的工厂 |
| 41 | `MemoryReducer::NotifyPossibleGarbage` | [`src/heap/memory-reducer.cc:145`](../../../v8/src/heap/memory-reducer.cc#L145) | 上下文销毁等信号喂给 reducer |

### 4.3 新生代（Scavenge）

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 42 | `Heap::Scavenge` | [`src/heap/heap.cc:2443`](../../../v8/src/heap/heap.cc#L2443) | 只切 GC 状态，实活在 ScavengerCollector |
| 43 | `ScavengerCollector` | [`src/heap/scavenger.h:15`](../../../v8/src/heap/scavenger.h#L15) | 注释即写明「semi-space copying GC」 |
| 44 | `ScavengerCollector::CollectGarbage` | [`src/heap/scavenger.cc:1628`](../../../v8/src/heap/scavenger.cc#L1628) | 翻转 + pinning + PostJob + 主线程扫根 + Join |
| 45 | `NewSpace::SwapSemiSpaces` | [`src/heap/new-spaces.cc:663`](../../../v8/src/heap/new-spaces.cc#L663) | to/from 翻转，全堆活对象此刻都在 from |
| 46 | `ScavengerJobTask::Run` | [`src/heap/scavenger.cc:757`](../../../v8/src/heap/scavenger.cc#L757) | 并行 scavenge 的任务体，区分 joining/background |
| 47 | `Scavenger::ScavengePage` | [`src/heap/scavenger.cc:2433`](../../../v8/src/heap/scavenger.cc#L2433) | 扫一页，消费 OLD_TO_NEW 的 SlotSet 与 TypedSlotSet |
| 48 | `Scavenger::Process` | [`src/heap/scavenger.cc:2524`](../../../v8/src/heap/scavenger.cc#L2524) | 从 worklist 取对象直到空 |
| 49 | `Scavenger::EvacuateObjectDefault` | [`src/heap/scavenger.cc:2116`](../../../v8/src/heap/scavenger.cc#L2116) | 复制/晋升/回退的三级决策 |
| 50 | `Scavenger::SemiSpaceCopyObject` | [`src/heap/scavenger.cc:2019`](../../../v8/src/heap/scavenger.cc#L2019) | 拷到 to-space，ObjectsWithPointers 进 copied_list |
| 51 | `Scavenger::PromoteObject` | [`src/heap/scavenger.cc:2038`](../../../v8/src/heap/scavenger.cc#L2038) | 拷到老生代，进 promoted_list |
| 52 | `Scavenger::TryMigrateObject` | [`src/heap/scavenger.cc:1963`](../../../v8/src/heap/scavenger.cc#L1963) | 先 CAS 转发指针再拷贝内容 |
| 53 | `NewSpace::ShouldBePromoted` | [`src/heap/new-spaces-inl.h:92`](../../../v8/src/heap/new-spaces-inl.h#L92) | 地址低于 age_mark 即晋升 |
| 54 | `ShouldPromoteAllYoungObjects` | [`src/heap/scavenger.cc:1568`](../../../v8/src/heap/scavenger.cc#L1568) | 高存活率时整代晋升的开关 |
| 55 | `age_mark` | [`src/heap/new-spaces.h:278`](../../../v8/src/heap/new-spaces.h#L278) | 用地址顺序编码「活过一轮」 |

### 4.4 老生代：标记

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 56 | `Heap::MarkCompact` | [`src/heap/heap.cc:2390`](../../../v8/src/heap/heap.cc#L2390) | 置 MARK_COMPACT、Prepare、CollectGarbage、Epilogue |
| 57 | `MarkCompactCollector` | [`src/heap/mark-compact.h:59`](../../../v8/src/heap/mark-compact.h#L59) | 注释：young 与 old 两代共用的收集器 |
| 58 | `MarkCompactCollector::CollectGarbage` | [`src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525) | 本次流程出口，固定七步顺序 |
| 59 | `MarkCompactCollector::Prepare` | [`src/heap/mark-compact.cc:799`](../../../v8/src/heap/mark-compact.cc#L799) | 非增量路径在此 StartCompaction+StartMarking |
| 60 | `MarkCompactCollector::StartCompaction` | [`src/heap/mark-compact.cc:354`](../../../v8/src/heap/mark-compact.cc#L354) | 压缩的总开关与多处 bailout |
| 61 | `MarkCompactCollector::CollectEvacuationCandidates` | [`src/heap/mark-compact.cc:649`](../../../v8/src/heap/mark-compact.cc#L649) | 按碎片率选页，按空间分别执行 |
| 62 | `MarkCompactCollector::AddEvacuationCandidate` | [`src/heap/mark-compact.cc:330`](../../../v8/src/heap/mark-compact.cc#L330) | 标 flag 并入列 |
| 63 | `MarkCompactCollector::StartMarking` | [`src/heap/mark-compact.cc:442`](../../../v8/src/heap/mark-compact.cc#L442) | 建 worklist / visitor，清 ephemeron 表 |
| 64 | `MarkCompactCollector::MarkLiveObjects` | [`src/heap/mark-compact.cc:2507`](../../../v8/src/heap/mark-compact.cc#L2507) | 收尾增量标记 + 根 + 闭包 + 并行 |
| 65 | `MarkCompactCollector::MarkRoots` | [`src/heap/mark-compact.cc:1872`](../../../v8/src/heap/mark-compact.cc#L1872) | 精确根扫描 |
| 66 | `MarkCompactCollector::MarkRootsFromConservativeStack` | [`src/heap/mark-compact.cc:1919`](../../../v8/src/heap/mark-compact.cc#L1919) | 保守栈扫描，之后才能定位精确根 |
| 67 | `MarkCompactCollector::MarkTransitiveClosureFixpoint` | [`src/heap/mark-compact.cc:2087`](../../../v8/src/heap/mark-compact.cc#L2087) | ephemeron 不动点迭代 + 并行项 |
| 68 | `MarkCompactCollector::FinishConcurrentMarking` | [`src/heap/mark-compact.cc:822`](../../../v8/src/heap/mark-compact.cc#L822) | Join 并发任务并 flush chunk/native-context 数据 |
| 69 | `MarkCompactCollector::ClearNonLiveReferences` | [`src/heap/mark-compact.cc:2772`](../../../v8/src/heap/mark-compact.cc#L2772) | 弱引用、transition array、flush bytecode |
| 70 | `ConcurrentMarking` | [`src/heap/concurrent-marking.h:34`](../../../v8/src/heap/concurrent-marking.h#L34) | 注释即写明对象不可移动 |
| 71 | `ConcurrentMarking::Run` | [`src/heap/concurrent-marking.cc:297`](../../../v8/src/heap/concurrent-marking.cc#L297) | 每 64KB / 1000 对象检查一次中断 |
| 72 | `ConcurrentMarking::TryScheduleJob` | [`src/heap/concurrent-marking.cc:441`](../../../v8/src/heap/concurrent-marking.cc#L441) | 投递后台标记任务 |
| 73 | `ConcurrentMarking::Join` | [`src/heap/concurrent-marking.cc:511`](../../../v8/src/heap/concurrent-marking.cc#L511) | 暂停内等并发标记收尾 |
| 74 | `MarkingWorklists` | [`src/heap/marking-worklist.h:68`](../../../v8/src/heap/marking-worklist.h#L68) | 全局池 + 每线程 Local 视图 |
| 75 | `MarkingProgressTracker` | [`src/heap/marking-progress-tracker.h:30`](../../../v8/src/heap/marking-progress-tracker.h#L30) | 大数组按 kMaxRegularHeapObjectSize 分块 |
| 76 | `MarkBit` | [`src/heap/marking.h:19`](../../../v8/src/heap/marking.h#L19) | 0→1 的原子转换就是「抢到标记权」 |
| 77 | `MarkingBitmap` | [`src/heap/marking.h:93`](../../../v8/src/heap/marking.h#L93) | 每 kTaggedSize 一字 1 bit，物理上只有一色位 |
| 78 | `MarkingHelper::TryMarkAndPush` | [`src/heap/marking-inl.h:347`](../../../v8/src/heap/marking-inl.h#L347) | TryMark 与入队合成一个原子动作 |
| 79 | `MarkingState` | [`src/heap/marking-state.h:38`](../../../v8/src/heap/marking-state.h#L38) | 原子版标记状态，另有 NonAtomic 版供扫描后用 |
| 80 | `IncrementalMarking` | [`src/heap/incremental-marking.h:55`](../../../v8/src/heap/incremental-marking.h#L55) | 增量标记状态机 |
| 81 | `IncrementalMarking::Start` | [`src/heap/incremental-marking.cc:137`](../../../v8/src/heap/incremental-marking.cc#L137) | 装配顺序：候选页→worklist→屏障→黑分配→根→并发任务 |
| 82 | `IncrementalMarking::Step` | [`src/heap/incremental-marking.cc:647`](../../../v8/src/heap/incremental-marking.cc#L647) | 主线程小步，合并 on-hold 队列 |
| 83 | `IncrementalMarking::AdvanceOnAllocation` | [`src/heap/incremental-marking.cc:601`](../../../v8/src/heap/incremental-marking.cc#L601) | 分配观察者驱动的步进 |
| 84 | `IncrementalMarking::StartBlackAllocation` | [`src/heap/incremental-marking.cc:274`](../../../v8/src/heap/incremental-marking.cc#L274) | 黑分配：让新对象天生是黑 |
| 85 | `IncrementalMarking::Stop` | [`src/heap/incremental-marking.cc:388`](../../../v8/src/heap/incremental-marking.cc#L388) | 暂停内终结增量标记 |
| 86 | `IncrementalMarkingJob::ScheduleTask` | [`src/heap/incremental-marking-job.cc:53`](../../../v8/src/heap/incremental-marking-job.cc#L53) | 排一个可取消的标记任务 |
| 87 | `Heap::FinalizeIncrementalMarkingAtomicallyIfRunning` | [`src/heap/heap.cc:3363`](../../../v8/src/heap/heap.cc#L3363) | 需要「精确一次」GC 时的前置动作 |

### 4.5 老生代：压缩与清扫

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 88 | `MarkCompactCollector::Sweep` | [`src/heap/mark-compact.cc:5933`](../../../v8/src/heap/mark-compact.cc#L5933) | 只入队不扫，按空间逐个 StartSweepSpace |
| 89 | `MarkCompactCollector::StartSweepSpace` | [`src/heap/mark-compact.cc:5844`](../../../v8/src/heap/mark-compact.cc#L5844) | 跳过候选页/黑页，零存活页直接释放 |
| 90 | `Sweeper` | [`src/heap/sweeper.h:36`](../../../v8/src/heap/sweeper.h#L36) | 清扫状态机与并发任务持有者 |
| 91 | `Sweeper::StartSweeping` | [`src/heap/sweeper.cc:314`](../../../v8/src/heap/sweeper.cc#L314) | 按空闲字节降序排序，为疏散铺路 |
| 92 | `Sweeper::StartSweeperTasks` | [`src/heap/sweeper.cc:330`](../../../v8/src/heap/sweeper.cc#L330) | 真正 PostJob 起并发清扫 |
| 93 | `Sweeper::RawSweep` | [`src/heap/sweeper.cc:577`](../../../v8/src/heap/sweeper.cc#L577) | 按标记位切出空洞并挂回空闲列表 |
| 94 | `Sweeper::ParallelSweepPage` | [`src/heap/sweeper.cc:266`](../../../v8/src/heap/sweeper.cc#L266) | 页锁 + 状态机，锁粒度即页 |
| 95 | `Sweeper::FreeAndProcessFreedMemory` | [`src/heap/sweeper.cc:417`](../../../v8/src/heap/sweeper.cc#L417) | 释放区间并可选 zap/丢弃系统页 |
| 96 | `Sweeper::FinishJobs` | [`src/heap/sweeper.cc:356`](../../../v8/src/heap/sweeper.cc#L356) | 扫完剩余页并 Join 所有任务 |
| 97 | `Sweeper::EnsureCompleted` | [`src/heap/sweeper.cc:387`](../../../v8/src/heap/sweeper.cc#L387) | 主线程强制完成清扫的入口 |
| 98 | `PagedSpaceBase::FreeDuringSweep` | [`src/heap/paged-spaces-inl.h:138`](../../../v8/src/heap/paged-spaces-inl.h#L138) | 清扫期释放走 FreeInternal<true> |
| 99 | `PagedSpaceBase::RefillFreeList` | [`src/heap/paged-spaces.cc:456`](../../../v8/src/heap/paged-spaces.cc#L456) | 分配侧从已扫页补充空闲列表 |
| 100 | `FreeList` | [`src/heap/free-list.h:153`](../../../v8/src/heap/free-list.h#L153) | 分类空闲列表，按大小分桶 |
| 101 | `FreeList::Free` | [`src/heap/free-list.cc:187`](../../../v8/src/heap/free-list.cc#L187) | 合并相邻空洞后挂入分类 |
| 102 | `FreeList::Allocate` | [`src/heap/free-list.cc:233`](../../../v8/src/heap/free-list.cc#L233) | 按大小选桶并切块返回 |
| 103 | `MarkCompactCollector::Evacuate` | [`src/heap/mark-compact.cc:5003`](../../../v8/src/heap/mark-compact.cc#L5003) | 四段固定：prologue→并行搬→改指针→epilogue |
| 104 | `MarkCompactCollector::EvacuatePrologue` | [`src/heap/mark-compact.cc:4306`](../../../v8/src/heap/mark-compact.cc#L4306) | 收集新空间待疏散页并翻转 semi-space |
| 105 | `MarkCompactCollector::EvacuatePagesInParallel` | [`src/heap/mark-compact.cc:4868`](../../../v8/src/heap/mark-compact.cc#L4868) | 精确根 pinning 后 PostJob 并行搬页 |
| 106 | `MarkCompactCollector::UpdatePointersAfterEvacuation` | [`src/heap/mark-compact.cc:5472`](../../../v8/src/heap/mark-compact.cc#L5472) | 根 → client heap → 页槽 → 指针表 |
| 107 | `MarkCompactCollector::UpdatePointersInPointerTables` | [`src/heap/mark-compact.cc:5633`](../../../v8/src/heap/mark-compact.cc#L5633) | 间接指针表里指向被搬对象的表项 |
| 108 | `MarkCompactCollector::RecordSlot` | [`src/heap/mark-compact-inl.h:59`](../../../v8/src/heap/mark-compact-inl.h#L59) | 只记指向候选页/年轻代的槽 |
| 109 | `MarkCompactCollector::PostProcessAbortedEvacuationCandidates` | [`src/heap/mark-compact.cc:5761`](../../../v8/src/heap/mark-compact.cc#L5761) | 中止页要补记未搬对象的槽 |
| 110 | `CollectRememberedSetUpdatingItems` | [`src/heap/mark-compact.cc:5454`](../../../v8/src/heap/mark-compact.cc#L5454) | 把候选页变成待改指针的工作项 |
| 111 | `Evacuator::EvacuatePage` | [`src/heap/mark-compact.cc:4477`](../../../v8/src/heap/mark-compact.cc#L4477) | 单页搬迁任务体 |
| 112 | `LiveObjectVisitor::VisitMarkedObjects` | [`src/heap/mark-compact.cc:4532`](../../../v8/src/heap/mark-compact.cc#L4532) | 用标记位遍历存活对象 |
| 113 | `RecordMigratedSlotVisitor` | [`src/heap/mark-compact.cc:1280`](../../../v8/src/heap/mark-compact.cc#L1280) | 新副本的槽重新登记到目标页 |
| 114 | `PointersUpdatingVisitor` | [`src/heap/mark-compact.cc:4201`](../../../v8/src/heap/mark-compact.cc#L4201) | 根槽改写访问器，跳过保守栈与只读根 |
| 115 | `NormalPage::MarkEvacuationCandidate` | [`src/heap/normal-page.cc:107`](../../../v8/src/heap/normal-page.cc#L107) | 置 flag 并从空闲列表摘除该页 |
| 116 | `NormalPage::AbortEvacuation` | [`src/heap/normal-page.cc:124`](../../../v8/src/heap/normal-page.cc#L124) | 疏散中止标记，供保守栈 pinning 兜底 |
| 117 | `MarkCompactCollector::Finish` | [`src/heap/mark-compact.cc:868`](../../../v8/src/heap/mark-compact.cc#L868) | 重置标志、`StartSweeperTasks`、延迟释放页 |
| 118 | `Heap::EnsureSweepingCompleted` | [`src/heap/heap.cc:7151`](../../../v8/src/heap/heap.cc#L7151) | 下一次 GC 前强制收完上一次的清扫 |

### 4.6 写屏障、remembered set 与句柄

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 119 | `WriteBarrier` | [`src/heap/heap-write-barrier.h:70`](../../../v8/src/heap/heap-write-barrier.h#L70) | 所有屏障静态入口的宿主 |
| 120 | `WriteBarrier::CombinedWriteBarrierInternal` | [`src/heap/heap-write-barrier-inl.h:65`](../../../v8/src/heap/heap-write-barrier-inl.h#L65) | C++ 快速路径，两个 chunk flag 剪枝 |
| 121 | `WriteBarrier::CombinedWriteBarrierInternalSlow` | [`src/heap/heap-write-barrier.cc:426`](../../../v8/src/heap/heap-write-barrier.cc#L426) | 分代/shared + 标记两条慢路径 |
| 122 | `WriteBarrier::GenerationalBarrierSlow` | [`src/heap/heap-write-barrier.cc:452`](../../../v8/src/heap/heap-write-barrier.cc#L452) | 主线程 OLD_TO_NEW、后台 OLD_TO_NEW_BACKGROUND |
| 123 | `WriteBarrier::MarkingSlow` | [`src/heap/heap-write-barrier.cc:34`](../../../v8/src/heap/heap-write-barrier.cc#L34) | 落到 MarkingBarrier 的标灰与记槽 |
| 124 | `MarkingBarrier` | [`src/heap/marking-barrier.h:26`](../../../v8/src/heap/marking-barrier.h#L26) | 每 LocalHeap 一个标记屏障 |
| 125 | `MarkingBarrier::Write` | [`src/heap/marking-barrier.cc:40`](../../../v8/src/heap/marking-barrier.cc#L40) | 标灰 + 必要时记 OLD_TO_OLD |
| 126 | `MarkingBarrier::ActivateAll` | [`src/heap/marking-barrier.cc:264`](../../../v8/src/heap/marking-barrier.cc#L264) | 增量标记启动时全线程开启 |
| 127 | `MarkingBarrier::DeactivateAll` | [`src/heap/marking-barrier.cc:301`](../../../v8/src/heap/marking-barrier.cc#L301) | 标记收尾后关闭，避免与候选页位冲突 |
| 128 | `MarkingBarrier::PublishAll` | [`src/heap/marking-barrier.cc:335`](../../../v8/src/heap/marking-barrier.cc#L335) | 把各线程本地槽集合刷进全局 |
| 129 | `MacroAssembler::RecordWrite` | [`src/codegen/x64/macro-assembler-x64.cc:1205`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L1205) | Sparkplug 的屏障生成，x64 |
| 130 | `RememberedSet` | [`src/heap/remembered-set.h:90`](../../../v8/src/heap/remembered-set.h#L90) | 按类型参数化的插入/合并/迭代 |
| 131 | `RememberedSetOperations` | [`src/heap/remembered-set.h:25`](../../../v8/src/heap/remembered-set.h#L25) | SlotSet 位操作的无状态封装 |
| 132 | `RememberedSetType` | [`src/heap/mutable-page.h:30`](../../../v8/src/heap/mutable-page.h#L30) | 8 个类型 + 哨兵，方向语义各不相同 |
| 133 | `SlotSet` | [`src/heap/slot-set.h:127`](../../../v8/src/heap/slot-set.h#L127) | kTaggedSize 对齐槽的稀疏位图 |
| 134 | `GlobalHandles` | [`src/handles/global-handles.h:31`](../../../v8/src/handles/global-handles.h#L31) | 全局句柄即根，也是弱回调载体 |
| 135 | `GlobalHandles::IterateStrongRoots` | [`src/handles/global-handles.h:89`](../../../v8/src/handles/global-handles.h#L89) | full GC 的强根扫描 |
| 136 | `GlobalHandles::IterateYoungStrongAndDependentRoots` | [`src/handles/global-handles.cc:719`](../../../v8/src/handles/global-handles.cc#L719) | minor GC 只扫年轻相关的全局句柄 |
| 137 | `GlobalHandles::InvokeFirstPassWeakCallbacks` | [`src/handles/global-handles.cc:826`](../../../v8/src/handles/global-handles.cc#L826) | 第一遍弱回调，禁止分配 |
| 138 | `GlobalHandles::PostGarbageCollectionProcessing` | [`src/handles/global-handles.cc:872`](../../../v8/src/handles/global-handles.cc#L872) | 第二遍 phantom 回调，允许分配 |
| 139 | `TracedHandles::SetIsMarking` | [`src/handles/traced-handles.h:302`](../../../v8/src/handles/traced-handles.h#L302) | 让 traced handle 参与标记，而非只靠句柄表 |

**合计 139 条**：分配与失败路径 13 条（4.1）、触发与调度 28 条（4.2）、**新生代 14 条**（4.3）、**老生代 63 条**（4.4 标记 32 条 + 4.5 压缩与清扫 31 条）、写屏障与句柄 21 条（4.6）。满足「锚点表 ≥18 条、新生代与老生代各 ≥5 条」的硬约束。

---

## 5. 多实现说明（V8 特有，必须有）

### 5.1 年轻代收集器：本文只覆盖 Scavenger，因为 MinorMS 已不在本树

`docs/heap/garbage-collection.md:14` 与 `docs/heap/marking-and-sweeping.md:3` 都还在描述 **Minor Mark-Sweep**（`MinorMS`）：声称 `--minor-ms` 会启用 `PagedNewSpace`、`MinorMarkSweepCollector`、`SemiSpaceNewSpace`。

**实测与文档冲突**（按契约 §四.6，以代码为准）：

| 文档提到的符号 | 全树命中 |
| --- | --- |
| `MinorMarkSweepCollector` | **0** |
| `src/heap/minor-mark-sweep.h` | 文件不存在 |
| `PagedNewSpace` | **0** |
| `SemiSpaceNewSpace` | **0** |
| `SemiSpaceNewSpaceAllocatorPolicy` / `PagedNewSpaceAllocatorPolicy` | **0** |

原因可以定位到提交：`git log -S 'DEFINE_BOOL_READONLY(minor_ms'` 命中 `0db5119fa7a [heap] Remove MinorMS collector`（提交日期 2026-12-03），`git merge-base --is-ancestor 0db5119fa7a HEAD` 返回 0 —— 该提交是 HEAD 的祖先，`0db5119fa7a..HEAD` 共 80 个提交。该提交删除了 `src/heap/minor-mark-sweep.{h,cc,inl.h}` 与 `young-generation-marking-visitor-inl.h`（952 + 249 + 160 + 278 行）。

残留有三处，容易误读：

1. `--minor-ms` 还留着，但改成只读且默认 false、描述写着 DEPRECATED（[`minor_ms @ src/flags/flag-definitions.h:3836`](../../../v8/src/flags/flag-definitions.h#L3836)）。它仍被 `NumberOfSemiSpaces` 读（[`NumberOfSemiSpaces @ src/heap/heap.cc:403`](../../../v8/src/heap/heap.cc#L403)），因为 `new_space` 数量按 `minor_ms ? 1 : 2` 算 —— 但该 flag 是只读常量 false，所以实际恒为 2。
2. `GarbageCollectionReason` 里 26 与 30 被删，注释写着 "was kFinalizeConcurrentMinorMS / kFinalizeMinorMSForMajorGC (deprecated, do not reuse)"。
3. `RememberedSetType::SURVIVOR_TO_EXTERNAL_POINTER` 仍在（[`src/heap/mutable-page.h:30`](../../../v8/src/heap/mutable-page.h#L30)），但现在的注释与用法已经转到 ExternalPointerTable 的疏散（[`src/sandbox/external-pointer-table.h:247`](../../../v8/src/sandbox/external-pointer-table.h#L247) 有说明），不再是「MinorMS 标记产物」。

本文因此**只描述 Scavenger 一条年轻代路径**：`GarbageCollector` 枚举本身就只剩 `SCAVENGER` 与 `MARK_COMPACTOR` 两个值（[`GarbageCollector @ src/common/globals.h:1863`](../../../v8/src/common/globals.h#L1863)），`YoungGenerationCollector()` 恒返回 `SCAVENGER`。

### 5.2 老生代：本文只覆盖 Mark-Sweep-Compact，压缩是可选的子路径

V8 没有独立的「mark-sweep only」收集器：`MarkCompactCollector` 一个类干完标记、清扫、压缩，压缩由 `StartCompaction` 决定是否发生（多处 bailout 见 §3.7）。所以「MarkCompact」这个名字里的 Compact 是**条件执行**的，不是必然。

### 5.3 标记的三种推进方式共用一套状态

| 方式 | 推进者 | 触发点 | 是否暂停 |
| --- | --- | --- | --- |
| 原子标记 | 主线程（`MarkLiveObjects` 内） | `Prepare` 里直接 `StartMarking` | 全程在暂停内 |
| 并行标记 | 主线程 + `parallel_marking` job | `MarkLiveObjects` 中 `MarkTransitiveClosureFixpoint` | 在暂停内，多线程 |
| 增量标记 | 主线程切片 | 分配路径 / 内存压力 / reducer | 暂停外 |
| 并发标记 | worker | `ConcurrentMarking::TryScheduleJob` | 暂停外 |

四者用的是**同一个** `MarkingBitmap`、同一套 `MarkingWorklists`、同一套写屏障。差别只在「谁 pop worklist」。本文 §3.5–3.6 覆盖全部四种；未覆盖的是「per-context worklist」这条优化（`--stress-per-context-marking-worklist` 会改行为）。

### 5.4 写屏障：本文覆盖 C++ 与 Sparkplug(x64)，只点名其余

`src/heap/WRITE_BARRIER.md` 把屏障实现分为 4 段（inline 快路径 / 延迟出线块 / shared CSA builtin / C++ 慢路径），并明确「CSA 与 interpreter 没有自己的屏障，复用 Turbofan 的」。本文覆盖：

- **C++ 路径**：`WriteBarrier::CombinedWriteBarrierInternal`（§3.9）；
- **Sparkplug (x64)**：[`MacroAssembler::RecordWrite @ src/codegen/x64/macro-assembler-x64.cc:1205`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L1205)，该实现没有延迟出线块，host 与 value 两个 flag 都在 inline 检查。

**不覆盖**：TurboFan/Turboshaft 的 `kArchAtomicStoreWithWriteBarrier`（实测在 [`src/compiler/backend/x64/code-generator-x64.cc:2272`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L2272)，26 处引用）与 Maglev 的 `CheckAndEmitDeferredWriteBarrier`（6 处引用）的指令级生成细节 —— 那属于 FLOW-06 的后端发射范围。本文只用到它们的**语义契约**（快路径检查 host flag、延迟块检查 value flag），而这个契约在 `src/heap/WRITE_BARRIER.md` 与本树的 C++ 实现里是一致的。

### 5.5 明确不覆盖

- **CppHeap / Oilpan 统一堆**：只写了 GC 主链路对它的调用顺序（`ProcessCrossThreadWeakness`、`FinishMarkingAndProcessWeakness`、`CompactAndSweep`、两个 `*AllocationFailure` reason），内部标记与清理不展开。
- **Shared space GC**：只写了 `Heap::CollectGarbageShared` 与后台请求机制；`GlobalSafepoint` 的跨 isolate 停世界细节不展开。
- **非 x64 架构**：所有屏障代码生成、寄存器与内联汇编一律不写。
- **数组缓冲区清扫**（`ArrayBufferSweeper`）与 **ExternalPointerTable 疏散**：只提到「与主链路有先后约束」（`CompleteArrayBufferSweeping`、`UpdatePointersInPointerTables`），不展开。

---

## 6. 与其他流程的衔接

### 6.1 入 ← FLOW-02（`H-BOOT-TO-HEAP`）

- **from**：[`SetupIsolateDelegate::SetupHeap @ src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14)
- **to**：[`Heap::SetUp @ src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276)
- **衔接语义**：启动期 heap 的构造在这里完成。对 GC 重要的三件事在 `SetUp` 之后才成立：`deserialization_complete_` 必须为真（否则 `CollectGarbage` 里 `CHECK(always_allocate())` + `FatalProcessOutOfMemory("GC during deserialization")`，见 `CollectGarbage` 开头），`mark_compact_collector_` / `sweeper_` / `incremental_marking_` 必须已构造，`limits()` 必须已初始化（否则 `RecomputeLimits` 没有初值）。

### 6.2 入 ← FLOW-07（`H-OBJECTS-TO-GC`）

- **from**：[`Map::CopyWithField @ src/objects/map.cc:572`](../../../v8/src/objects/map.cc#L572)
- **to**：[`Heap::AllocateRaw @ src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215)
- **衔接语义**：对象模型一侧任何「造新对象」的动作最终都汇到 `Heap::AllocateRaw`，再进 §3.1 的分配链。这条 handoff 的方向是**单向**的：GC 不反向调用 Map 的构建逻辑，但 GC 会改 Map —— `MarkCompactCollector::ClearNonLiveReferences` 负责清 `ClearPotentialSimpleMapTransition` / `ClearFullMapTransitions` / `TrimDescriptorArray`，并把 `have_code_to_deoptimize_` 的代码交给 deoptimizer。也就是说「Map 的 transition tree 会被 GC 剪枝」，这是 FLOW-07 侧需要知道的约束。

### 6.3 出 → FLOW-11（`H-GC-TO-WASM`）

- **from**：[`Heap::CollectAllAvailableGarbage @ src/heap/heap.cc:1203`](../../../v8/src/heap/heap.cc#L1203)
- **to**：[`WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)（GC 侧调用点 [`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196)）
- **裁定结果（契约 v1.1 已修订）**：原契约的 `to` 是 [`CompilationState::TierUpAllFunctions @ src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918)，行号本身正确，但**GC 侧不调用它**——全树 `TierUpAllFunctions()` 的调用点只有 [`src/wasm/c-api.cc:1333`](../../../v8/src/wasm/c-api.cc#L1333)（`WasmSerializer` 序列化前强制把所有函数提到顶层），与 GC 无关。总控已把 `to` 改为 `WasmEngine::FlushLiftoffCode`。
- GC 与 wasm 的真实接触点实测有两条：
  1. `CollectAllAvailableGarbage` → `FreeCachesOnMemoryPressure` → `wasm::GetWasmEngine()->FlushLiftoffCode()`（调用点 [`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196)，实现在 [`WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)），条件是 `gc_reason` 为 `kLastResort` 或 `kMemoryPressure` **且** `v8_flags.flush_liftoff_code` 为真；
  2. [`mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100) 在标记收尾的并行项里调 `GetProcessWideWasmCodePointerTable()->SweepSegments()`（`V8_ENABLE_WEBASSEMBLY` 保护）。
- 因此本文按「GC 会回收 wasm 的 liftoff 代码与代码指针表段」这一实测语义写 §5.5 的边界；契约 v1.1 已据此把 `H-GC-TO-WASM` 的 `to` 定为 `WasmEngine::FlushLiftoffCode`。

---

## 7. open_questions

1. **【已裁定】`H-GC-TO-WASM` 的语义**：契约 v1.1 已把 `to` 改为 `WasmEngine::FlushLiftoffCode`（[`src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)），语义定为「GC 在最后手段/内存压力下冲刷 Liftoff 代码」，并补辅锚点 `SweepSegments`（[`src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100)）。原 `TierUpAllFunctions` 属 wasm 序列化路径，与 GC 无关。
2. **三个枚举值无生产者**：`kContextDisposal`（[`globals.h:1701`](../../../v8/src/common/globals.h#L1701)）、`kDeserializer`（:1704）、`kMakeHeapIterable`（:1713）除枚举定义与 `ToString` 分支外全树 0 命中。是历史残留、还是被某个未在本树体现的构建开关使用，本树无法判定。
3. **`kFrozen` 默认不可达**：`Isolate::Freeze` → `Isolate::Freeze(bool)`（[`src/execution/isolate.h:2528`](../../../v8/src/execution/isolate.h#L2528)）只在 `v8_flags.freeze_forces_marking_finalization` 为真时产生 `kFrozen`，而该 flag 默认 false（[`src/flags/flag-definitions.h:2724`](../../../v8/src/flags/flag-definitions.h#L2724)）。默认配置下这条路径是否真的永不触发，需要运行时确认。
4. **`--concurrent-marking` 的实际生效值**：[`src/flags/flag-definitions.h:2620`](../../../v8/src/flags/flag-definitions.h#L2620) 定义为 true，但同文件 `:2624` 在缺少 `V8_ATOMIC_OBJECT_FIELD_WRITES` 的构建里把它定义为 false。本树没有 build 配置，无法判定目标产物选了哪支。这直接决定 §3.6 的「并发标记是否真的并发」。
5. **疏散预算的常量**：`docs/heap/compaction.md` 提到 `v8_flags.max_compaction_pages`，但该 flag 全树 0 命中（不存在）。疏散页数上限实际由 `MarkCompactCollector::ComputeEvacuationHeuristics` 与 `CollectEvacuationCandidates` 内部常量决定，这些常量本文未逐条列出，其相互约束关系需要在有构建的环境里验证。
6. **`docs/heap/marking-and-sweeping.md` 的 `kChunkSize` 数值**：文档写作 32KB，实测 `MarkingProgressTracker::kChunkSize = kMaxRegularHeapObjectSize`（[`src/heap/marking-progress-tracker.h:32`](../../../v8/src/heap/marking-progress-tracker.h#L32)），而 `kMaxRegularHeapObjectSize = 1 << (kPageSizeBits - 1)`（[`src/common/globals.h:808`](../../../v8/src/common/globals.h#L808)），x64 上 `kPageSizeBits = 18`（[`src/base/build_config.h:80`](../../../v8/src/base/build_config.h#L80)）故为 128 KB。文档的 32KB 与本树不符，本文按 128 KB 理解，但未在运行中验证分块行为。
7. **`SlotSet` 的位图布局**：本文只写到「每 kTaggedSize 一槽、稀疏位图、按 bucket 分配」。`BasicSlotSet` 的两级结构与 `PossiblyEmptyBuckets` 的回收时机未逐行核对，属 FLOW-08/堆元数据细节。
8. **`SURVIVOR_TO_EXTERNAL_POINTER` 的现状**：MinorMS 已删除，但该 remembered set 类型仍在。它现在由「年轻代提升时 EPT 迁移」使用（[`src/sandbox/external-pointer-table.h:247`](../../../v8/src/sandbox/external-pointer-table.h#L247) 的注释），完整迁移流程未展开，属 FLOW-08。
9. **暂停内的并行度**：`MarkLiveObjects` 里 `parallel_marking` 会 `MarkTransitiveClosureFixpoint` 起并行项，`ClearNonLiveReferences` 里也有 `ParallelItem`。这些并行项在暂停内的实际线程数由 platform worker 数决定，本文不给出任何数量或耗时结论。
10. **本文未评价任何性能**：全文没有、也不应有暂停时长、吞吐、GC 频率的数字。凡涉及「快 / 慢」的判断都只基于代码里的分支顺序与注释给出的理由。
