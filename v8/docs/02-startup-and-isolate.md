---
doc_id: FLOW-02
title: 进程启动：d8 → Platform → Isolate → Context
owner: flow-boot
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/d8/d8.cc（Shell::Main、SetOptions、SourceGroup/Worker 的多 Isolate 路径、CreateEvaluationContext）"
  - "src/init/v8.cc（InitializePlatform / Initialize / Dispose / DisposePlatform / AdvanceStartupState）"
  - "src/libplatform/（NewDefaultPlatform、DefaultPlatform、WorkerThread）"
  - "src/api/api.cc（Isolate::New / Allocate / Initialize、Context::New、NewContext、CreateEnvironment）"
  - "src/execution/isolate.cc（Isolate::Allocate / Init / InitWithoutSnapshot / InitWithSnapshot）"
  - "src/init/bootstrapper.cc（Bootstrapper::CreateEnvironment、Genesis::CreateRoots / InitializeGlobal）"
  - "src/init/setup-isolate-full.cc、src/init/setup-isolate-deserialize.cc、src/heap/setup-heap-internal.cc、src/builtins/setup-builtins-internal.cc"
  - "src/heap/heap.cc（Heap::SetUp / SetUpSpaces）、src/heap/read-only-heap.cc（ReadOnlyHeap::SetUp）"
  - "src/sandbox/sandbox.cc（Sandbox::Initialize / InitializeConstants / InitializeDefaultOncePerProcess）"
scope_out:
  - "snapshot 的序列化格式与字节码（归 FLOW-13）"
  - "builtins 的生成细节（归 FLOW-03），本文只讲启动时的'编译 vs 反序列化'开关"
  - "GC 标记/清扫算法（归 FLOW-09），本文只讲堆建立的位置"
  - "公共 API 的分层与 ABI 稳定性（归 FLOW-14），本文只用 Isolate/Context 的入口符号"
entry_anchor: "int Shell::Main @ src/d8/d8.cc:8651"
exit_anchor:  "Context::New @ src/api/api.cc:6868"
handoff:
  - peer: FLOW-04
    direction: out
    anchor_id: "H-BOOT-TO-EXEC"
    from: "Context 已创建并 Enter，可编译首个脚本"
    to:   "ScriptCompiler::Compile @ src/api/api.cc:2701"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-BOOT-TO-BUILTINS"
    from: "Isolate::Init 用 create_heap_objects 决定'现场编译 builtins'还是'从快照反序列化'"
    to:   "SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23"
  - peer: FLOW-09
    direction: out
    anchor_id: "H-BOOT-TO-HEAP"
    from: "Heap::SetUp 完成后堆空间才可承载对象；DeserializeIntoIsolate 依赖此步"
    to:   "Heap::SetUp @ src/heap/heap.cc:5276"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-BOOT-TO-SANDBOX"
    from: "V8::Initialize 内部先建进程级沙箱，之后才允许 Isolate"
    to:   "Sandbox::Initialize @ src/sandbox/sandbox.cc:436"
  - peer: FLOW-14
    direction: out
    anchor_id: "H-ISOLATE-TO-API"
    from: "v8::Isolate::New 是嵌入方拿到 Isolate 的唯一公共入口"
    to:   "Isolate::New @ src/api/api.cc:10305"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8 可执行文件）"
  - "无法观测真实启动耗时；代码中 profile_deserialization 分支打印的毫秒数无法在本树产生"
  - "本文所有'快照可用/不可用'的分支判断基于源码条件表达式，未在运行期确认默认构建用的是哪条（见 open_questions）"
  - "多 Isolate 共享堆（--shared-heap）的实际行为需运行期确认，本文只按代码路径描述"
open_questions:
  - "本树没有 out/，无法确认默认 d8 构建链接的是 v8_snapshot（setup-isolate-deserialize.cc）还是 v8_init（setup-isolate-full.cc）；BUILD.gn 里两者都存在，见 5.1 与第 7 节第 1 条"
  - "默认构建下 g_snapshot（外部 snapshot_blob.bin）是否存在，取决于 V8_USE_EXTERNAL_STARTUP_DATA 与运行目录，本树无 out/ 无法确认"
  - "Isolate::Init 中 create_heap_objects 为 false 时走 deserialize 分支，但 mksnapshot 进程内走的是 InitWithoutSnapshot；两者在同一函数内共用代码，未验证是否存在只在其中一条路径成立的隐含假设"
  - "提示词称 d8 有'两处 Isolate::New（:6817 与 :8912）'，实测为 4 处（:6817、:7150、:8912、:9047），已在 3.10 逐条说明；契约行号本身未失效，只是条数描述不全"
  - "Sandbox 相关分支全部包在 V8_ENABLE_SANDBOX 宏内，本树无法确认该宏在默认构建是否打开"
  - "Genesis 现场构建路径里 InitializeExperimentalGlobal 之后是否还有本文未覆盖的初始化，未逐行核对"
  - "profile_deserialization 的计时分支持续时间数值无法在本树产生，本文不给任何启动耗时数字"
  - "Shell::SetOptions 对 --isolate 的计数（:7875）无上限检查，极端参数下的行为未验证"
  - "v8_monolith 与 d8 的依赖组合（v8_base 是 group @ BUILD.gn:7581、v8 在 component 构建下是 v8_component @ :9041）未在真实构建产物上验证"
  - "--shared-heap 下 IsolateGroup 的 shared space isolate 选择逻辑未运行验证"
  - "Assembler::QuietNaN 在 src/codegen/assembler.h:388 是空实现的基类默认版，本树 src/codegen/x64/ 下未找到覆盖；x64 上反序列化后修正 NaN 的实际效果无法只凭基类声明判定"
---

# 进程启动：d8 → Platform → Isolate → Context

> 行号基准：HEAD `db3346ac740`（2026-12-02）。所有锚点由本文作者在本树上 `grep -n` / `sed -n` 实测，
> 并经 `docs/verify_anchors.py` 校验。本文只描述 x64 视角；架构相关处标注 `(x64)`。

## 1. 一句话总览

从 `int main` @ [`src/d8/d8.cc:9205`](../../../v8/src/d8/d8.cc#L9205) 转进 `Shell::Main` @ [`src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651)，先由 `Shell::SetOptions` @
[`src/d8/d8.cc:7429`](../../../v8/src/d8/d8.cc#L7429) 把命令行拆成 d8 自有选项与 V8 flag，再由 `NewDefaultPlatform` @
[`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) 造出进程唯一的 `v8::Platform`，交给 `V8::InitializePlatform` @
[`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) 登记；随后 `V8::Initialize` @ [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) 在同一函数内完成 flag 冻结、
线程隔离、**进程级沙箱** (`Sandbox::InitializeDefaultOncePerProcess` @ [`src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)) 与
`IsolateGroup::InitializeOncePerProcess` @ [`src/init/isolate-group.cc:280`](../../../v8/src/init/isolate-group.cc#L280)。之后
`v8::Isolate::New` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) 依次调 `Isolate::Allocate` @ [`src/api/api.cc:10191`](../../../v8/src/api/api.cc#L10191)（只做 C++ 堆上的
`placement new`）与 `Isolate::Initialize` @ [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212)（在里面调 `Snapshot::Initialize` @
[`src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180)）；`Snapshot::Initialize` 把 blob 拆成 startup / read-only / shared-heap 三段后调
`Isolate::InitWithSnapshot` @ [`src/execution/isolate.cc:5939`](../../../v8/src/execution/isolate.cc#L5939)。真正的**总装配**在 `Isolate::Init` @
[`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149)：它的第 10 行 `create_heap_objects` 判据（:6158）决定了后面是"现场建堆 + 现场编译
builtins"还是"反序列化 + 复用快照 builtins"。堆在 :6275 的 `Heap::SetUp` 立起来，read-only 空间在 :6318 挂上，
builtins 在 :6483 / :6496 两臂之一完成，快照反序列化在 :6513 起执行。最后
`Context::New` @ [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) → `NewContext` @ [`src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844) →
`CreateEnvironment<ObjectType>` @ [`src/api/api.cc:6754`](../../../v8/src/api/api.cc#L6754) → `Bootstrapper::CreateEnvironment` @
[`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353) → `Genesis::Genesis` @ [`src/init/bootstrapper.cc:6867`](../../../v8/src/init/bootstrapper.cc#L6867)，在
`CreateRoots` @ [`src/init/bootstrapper.cc:1240`](../../../v8/src/init/bootstrapper.cc#L1240) / `InitializeGlobal` @ [`src/init/bootstrapper.cc:2052`](../../../v8/src/init/bootstrapper.cc#L2052) 之间把一个
`NativeContext` 填满。

跨层：**进程/平台层**（main → Platform → V8 全局状态）→ **沙箱与一次性初始化层**（Sandbox / IsolateGroup）→
**Isolate 与堆层**（Allocate / Init / Heap::SetUp）→ **bootstrap 层**（SetupIsolateDelegate / Genesis）→
**公共 API 层**（Isolate / Context）。共 5 层；其中"运行时"与"解析/字节码/优化/后端"四层在本文范围之外
（交接给 FLOW-04 之后）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant M as "int main (src/d8/d8.cc:9205)"
    participant S as "Shell::Main (src/d8/d8.cc:8651)"
    participant P as "NewDefaultPlatform (src/libplatform/default-platform.cc:49)"
    participant V as "V8::InitializePlatform / V8::Initialize (src/init/v8.cc:116 / :201)"
    participant I as "Isolate::New (src/api/api.cc:10305)"
    participant H as "Heap::SetUp (src/heap/heap.cc:5276)"
    participant D as "Isolate::Init (src/execution/isolate.cc:6149)"
    participant B as "Genesis (src/init/bootstrapper.cc:6867)"
    participant C as "Context::New (src/api/api.cc:6868)"

    M->>S: v8::Shell::Main(argc, argv)
    S->>S: Shell::SetOptions(argc, argv)
    S->>P: NewDefaultPlatform(thread_pool_size, ...)
    P-->>S: std::unique_ptr<v8::Platform>
    S->>V: V8::InitializePlatform(g_platform.get())
    Note over V: AdvanceStartupState 强制 kPlatformInitializing
    S->>V: V8::Initialize()
    V->>V: FlagList::EnforceFlagImplications / FlagList::Hash
    V->>V: Sandbox::InitializeDefaultOncePerProcess
    V->>V: IsolateGroup::InitializeOncePerProcess
    S->>S: GetDefaultIsolateCreateParams()
    S->>I: Isolate::New(create_params)
    I->>I: Isolate::Allocate(group) -> i::Isolate::Allocate
    I->>I: Isolate::Initialize(v8_isolate, params)
    I->>D: Snapshot::Initialize -> InitWithSnapshot
    D->>H: heap_.SetUp(main_thread_local_heap())
    D->>D: isolate_group()->SetupReadOnlyHeap / heap_.SetUpSpaces
    alt create_heap_objects == true（无快照）
        D->>D: SetupIsolateDelegate::SetupHeap(this, true) -> SetupHeapInternal
        D->>D: SetupIsolateDelegate::SetupBuiltins(this, true) -> SetupBuiltinsInternal
    else create_heap_objects == false（有快照）
        D->>D: SetupIsolateDelegate::SetupHeap(this, false) 直接 return true
        D->>D: SetupIsolateDelegate::SetupBuiltins(this, false) 直接 return
        D->>D: SharedHeapDeserializer / StartupDeserializer.DeserializeIntoIsolate
    end
    D-->>I: initialized_from_snapshot_ = !create_heap_objects
    S->>C: Shell::CreateEvaluationContext -> Context::New
    C->>B: NewContext -> CreateEnvironment<ObjectType> -> Bootstrapper::CreateEnvironment
    B->>B: Genesis::Genesis：CreateRoots -> InitializeGlobal
    B-->>C: DirectHandle<NativeContext>
    C-->>S: Local<Context>
    S->>S: Shell::ExecuteSource -> ScriptCompiler::Compile -> Script::Run
```

## 3. 分阶段正文

### 3.1 阶段 A：进程入口与选项解析（`main` → `Shell::Main` → `Shell::SetOptions`）

**做什么**：`main` 只有一行，直接转发给 `v8::Shell::Main`。`Shell::Main` 第一件事是
`ConfigurePartitionAllocIfEnabled()` 与 `v8::base::EnsureConsoleOutput()`，第二件事就是
`Shell::SetOptions(argc, argv)`；后者把所有 `--xxx` 拆成"d8 自己的选项"（写进 `ShellOptions options`）与
"V8 的 flag"（写进 `i::v8_flags`），并把位置参数切成若干 `SourceGroup`。

**关键锚点**：
- `int main` @ [`src/d8/d8.cc:9205`](../../../v8/src/d8/d8.cc#L9205)
- `int Shell::Main` @ [`src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651)
- `Shell::SetOptions` @ [`src/d8/d8.cc:7429`](../../../v8/src/d8/d8.cc#L7429)
- `options.num_isolates = 1` @ [`src/d8/d8.cc:7872`](../../../v8/src/d8/d8.cc#L7872)（数 `--isolate`）
- `options.isolate_sources = new SourceGroup[options.num_isolates]` @ [`src/d8/d8.cc:7882`](../../../v8/src/d8/d8.cc#L7882)
- `Isolate::CreateParams GetDefaultIsolateCreateParams` @ [`src/d8/d8.cc:192`](../../../v8/src/d8/d8.cc#L192)

**为什么这么设计**：flag 解析必须在 `V8::Initialize` 之前完成，因为 `V8::Initialize` 会
`FlagList::EnforceFlagImplications()` @ [`src/init/v8.cc:217`](../../../v8/src/init/v8.cc#L217) 并（当 `--freeze-flags-after-init` 打开时）
`FlagList::FreezeFlags()`；一旦冻结，后续再改 flag 就会被忽略。d8 为了让 `--cache=code` 这类模式能改
`hash_seed`，在 `V8::InitializePlatform` 之后、`V8::Initialize` 之前显式
`i::v8_flags.freeze_flags_after_init.Set(false)`（见 [`src/d8/d8.cc:8801`](../../../v8/src/d8/d8.cc#L8801)）。`SourceGroup` 数组在这里就分配好，
意味着"多 Isolate"是**解析期**决定的结构，而不是运行期动态追加。

**常见误解**：最容易搞反的是"`--isolate` 是 V8 flag"。它不是——它是 d8 自己的选项，在
`Shell::SetOptions` 里被消费，并把 argv 切片成多个 `SourceGroup`；V8 完全不知道它的存在。

### 3.2 阶段 B：Platform 创建与 `InitializePlatform` / `Initialize` 的顺序约束

**做什么**：`Shell::Main` 先按 `--single-threaded` 二选一：
`NewSingleThreadedDefaultPlatform` 或 `NewDefaultPlatform` @ [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49)，产物存进
`g_platform`；随后按 flag 决定是否加包装：`i::v8_flags.predictable` @ [`src/d8/d8.cc:8785`](../../../v8/src/d8/d8.cc#L8785) 为真时套
`MakePredictablePlatform`，`options.stress_delay_tasks` @ [`src/d8/d8.cc:8788`](../../../v8/src/d8/d8.cc#L8788) 为真时再套
`MakeDelayedTasksPlatform`，然后 `v8::V8::InitializePlatform(g_platform.get())` @ [`src/d8/d8.cc:8796`](../../../v8/src/d8/d8.cc#L8796)。紧接着是
`v8::V8::Initialize()` @ [`src/d8/d8.cc:8816`](../../../v8/src/d8/d8.cc#L8816)，然后是
`InitializeExternalStartupData` / `InitializeExternalStartupDataFromFile`（加载 snapshot blob）。

**关键锚点**：
- `NewDefaultPlatform` @ [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49)
- `V8::InitializePlatform` @ [`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116)（第一行就是 `AdvanceStartupState(kPlatformInitializing)`）
- `V8::Initialize` @ [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201)（第一行 `AdvanceStartupState(kV8Initializing)`，第二行 `CHECK(platform_)`）
- `AdvanceStartupState` @ [`src/init/v8.cc:82`](../../../v8/src/init/v8.cc#L82)
- `V8StartupState` @ [`src/init/v8.cc:66`](../../../v8/src/init/v8.cc#L66)
- `v8::V8::InitializePlatform(g_platform.get())` @ [`src/d8/d8.cc:8796`](../../../v8/src/d8/d8.cc#L8796)
- `v8::V8::Initialize()` @ [`src/d8/d8.cc:8816`](../../../v8/src/d8/d8.cc#L8816)
- `WorkerThread::Run` @ [`src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22)
- `DefaultPlatform::GetForegroundTaskRunner` @ [`src/libplatform/default-platform.cc:204`](../../../v8/src/libplatform/default-platform.cc#L204)

**为什么这么设计**：顺序不是靠文档约束，而是靠**状态机硬校验**。`V8StartupState` 是一个 9 态的单调枚举
（`kIdle` → `kPlatformInitializing` → `kPlatformInitialized` → `kV8Initializing` → `kV8Initialized` →
`kV8Disposing` → `kV8Disposed` → `kPlatformDisposing` → `kPlatformDisposed`），
`AdvanceStartupState` @ [`src/init/v8.cc:82`](../../../v8/src/init/v8.cc#L82) 只允许"当前态 + 1 == 期望态"，否则直接 `FATAL`，
并且注释里把正确顺序写死成 `InitializePlatform` → `Initialize` → `Isolate::New` → `Dispose` → `V8::Dispose` →
`DisposePlatform`（见 [`src/init/v8.cc:88`](../../../v8/src/init/v8.cc#L88) 起的注释块）。为什么 Platform 必须在前：`Isolate::Init` 里
`task_runner_ = V8::GetCurrentPlatform()->GetForegroundTaskRunner(...)` @ [`src/execution/isolate.cc:6170`](../../../v8/src/execution/isolate.cc#L6170)，
`Isolate::Allocate` 里还有 `DCHECK_NOT_NULL(V8::GetCurrentPlatform())` @ [`src/execution/isolate.cc:4719`](../../../v8/src/execution/isolate.cc#L4719) ——
没有 Platform 就没有 task runner，isolate 连初始化第一步都过不去。

**常见误解**：`V8::InitializePlatform` 并不是"创建 Platform"，它只是**登记**一个已经存在的
`v8::Platform*`（`CHECK(!platform_)` 保证只登记一次，`platform_` 是 `V8` 的静态成员）。Platform 对象的
生命周期属于嵌入方（d8 用 `g_platform` 这个 `std::unique_ptr` 持有），V8 只借指针。

### 3.3 阶段 C：进程级一次性初始化与沙箱

**做什么**：`V8::Initialize` @ [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) 是一个很长的"进程级"函数，依次做：设置
`base::g_abort_mode`、`FlagList::EnforceFlagImplications` @ [`src/init/v8.cc:217`](../../../v8/src/init/v8.cc#L217)、`FlagList::Hash()`、按需
`FreezeFlags()`、`ThreadIsolation::Initialize` @ [`src/init/v8.cc:252`](../../../v8/src/init/v8.cc#L252)、
`Sandbox::InitializeDefaultOncePerProcess` @ [`src/init/v8.cc:257`](../../../v8/src/init/v8.cc#L257)（宏内）、`IsolateGroup::InitializeOncePerProcess`
@ [`src/init/v8.cc:288`](../../../v8/src/init/v8.cc#L288)、`Isolate::InitializeOncePerProcess` @ [`src/execution/isolate.cc:660`](../../../v8/src/execution/isolate.cc#L660)、`CpuFeatures::Probe`、
`Bootstrapper::InitializeOncePerProcess` @ [`src/init/bootstrapper.cc:162`](../../../v8/src/init/bootstrapper.cc#L162)，最后
`AdvanceStartupState(kV8Initialized)` @ [`src/init/v8.cc:305`](../../../v8/src/init/v8.cc#L305)。

**关键锚点**：
- `V8::Initialize` @ [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201)
- `FlagList::EnforceFlagImplications` @ [`src/init/v8.cc:217`](../../../v8/src/init/v8.cc#L217)
- `Sandbox::InitializeDefaultOncePerProcess` @ [`src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)
- `Sandbox::Initialize` @ [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)
- `Sandbox::InitializeConstants` @ [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608)
- `IsolateGroup::InitializeOncePerProcess` @ [`src/init/isolate-group.cc:280`](../../../v8/src/init/isolate-group.cc#L280)
- `Isolate::InitializeOncePerProcess` @ [`src/execution/isolate.cc:660`](../../../v8/src/execution/isolate.cc#L660)
- `Bootstrapper::InitializeOncePerProcess` @ [`src/init/bootstrapper.cc:162`](../../../v8/src/init/bootstrapper.cc#L162)
- `AdvanceStartupState(V8StartupState::kV8Initialized)` @ [`src/init/v8.cc:305`](../../../v8/src/init/v8.cc#L305)
- `V8::Dispose` @ [`src/init/v8.cc:308`](../../../v8/src/init/v8.cc#L308) / `V8::DisposePlatform` @ [`src/init/v8.cc:328`](../../../v8/src/init/v8.cc#L328)

**为什么这么设计**：沙箱是**进程级**资源（一整块保留的虚拟地址空间），必须在任何 Isolate 之前建好，否则
Isolate 里的指针压缩基址无法确定。`Sandbox::InitializeDefaultOncePerProcess` 用
`static base::LeakyObject<Sandbox> default_sandbox` 让沙箱永不析构，规避了"静态析构顺序"问题——这正是
"进程级"与"每 Isolate"资源的边界所在。同理 `IsolateGroup::InitializeOncePerProcess`
@ [`src/init/isolate-group.cc:280`](../../../v8/src/init/isolate-group.cc#L280) 造出唯一的 default group，之后所有 `v8::Isolate::New()`（不带 group 参数）
都复用它，从而共享同一个 pointer-compression cage 与同一个 `CodeRange`。

**常见误解**：`Sandbox::InitializeConstants` @ [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) 不是"初始化沙箱"，它由
`Sandbox::Initialize` 尾部（见 [`src/sandbox/sandbox.cc:605`](../../../v8/src/sandbox/sandbox.cc#L605) 的 `InitializeConstants();` 调用）触发，只负责
算常量表；把它当成沙箱入口会误判初始化顺序。

### 3.4 阶段 D：`Isolate::New` → `Allocate` → `Initialize` → `Snapshot::Initialize`

**做什么**：`v8::Isolate::New(params)` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) 是两行的转发：
`Isolate::New(IsolateGroup::GetDefault(), params)` @ [`src/api/api.cc:10309`](../../../v8/src/api/api.cc#L10309)，其中
`Allocate(group)` @ [`src/api/api.cc:10311`](../../../v8/src/api/api.cc#L10311) 与 `Initialize(v8_isolate, params)` @ [`src/api/api.cc:10312`](../../../v8/src/api/api.cc#L10312)
是两个截然不同的阶段。

- `v8::Isolate::Allocate` @ [`src/api/api.cc:10191`](../../../v8/src/api/api.cc#L10191) → `Isolate::Allocate` @ [`src/api/api.cc:10196`](../../../v8/src/api/api.cc#L10196) →
  对 group `Acquire()` 后调 `i::Isolate::New(isolate_group)`。
- `i::Isolate::New(IsolateGroup*)` @ [`src/execution/isolate.cc:4714`](../../../v8/src/execution/isolate.cc#L4714) 只有一句
  `return Allocate(group);`；`Isolate::Allocate` @ [`src/execution/isolate.cc:4717`](../../../v8/src/execution/isolate.cc#L4717) 用
  `base::AlignedAlloc(sizeof(Isolate), kMinimumOSPageSize)` + placement new 造出 `Isolate` 对象本身。
  **注意此时堆还不存在**（`heap_.HasBeenSetUp()` 为 false）。
- `v8::Isolate::Initialize` @ [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212) 才做真正的配置：装 ArrayBuffer allocator、设
  `snapshot_blob`（`params.snapshot_blob` 或 `i::Snapshot::DefaultSnapshotBlob()`）、
  `heap()->ConfigureHeap(params.constraints, ...)`、按需 `stack_guard()->SetStackLimit`，然后
  `Isolate::Scope` 进入，并调 `i::Snapshot::Initialize(i_isolate)` @ [`src/api/api.cc:10278`](../../../v8/src/api/api.cc#L10278)。

**关键锚点**：
- `Isolate::New` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)
- `Isolate::New(const IsolateGroup&, const CreateParams&)` @ [`src/api/api.cc:10309`](../../../v8/src/api/api.cc#L10309)
- `Isolate::Allocate` @ [`src/api/api.cc:10191`](../../../v8/src/api/api.cc#L10191)
- `Isolate::Initialize` @ [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212)
- `Isolate::New(IsolateGroup*)` @ [`src/execution/isolate.cc:4714`](../../../v8/src/execution/isolate.cc#L4714)
- `Isolate::Allocate(IsolateGroup*)` @ [`src/execution/isolate.cc:4717`](../../../v8/src/execution/isolate.cc#L4717)
- `Snapshot::Initialize` @ [`src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180)
- `isolate->InitWithSnapshot` @ [`src/snapshot/snapshot.cc:202`](../../../v8/src/snapshot/snapshot.cc#L202)
- `Isolate::InitWithSnapshot` @ [`src/execution/isolate.cc:5939`](../../../v8/src/execution/isolate.cc#L5939)
- `Isolate::InitWithoutSnapshot` @ [`src/execution/isolate.cc:5935`](../../../v8/src/execution/isolate.cc#L5935)
- `snapshot_available` @ [`src/execution/isolate.h:1607`](../../../v8/src/execution/isolate.h#L1607)
- `Snapshot::DefaultSnapshotBlob` @ [`src/snapshot/snapshot-external.cc:56`](../../../v8/src/snapshot/snapshot-external.cc#L56)（外部 blob）
  与 [`src/snapshot/snapshot-empty.cc:24`](../../../v8/src/snapshot/snapshot-empty.cc#L24)（`return nullptr`）
- `i::Snapshot::Initialize(i_isolate)` @ [`src/api/api.cc:10278`](../../../v8/src/api/api.cc#L10278)

**为什么这么设计**：把"内存"与"语义"分开。`Allocate` 只保证 `Isolate` 这个 C++ 对象存在且页对齐（沙箱
硬件支持要求 Isolate 对象本身可写，见 [`src/execution/isolate.cc:4726`](../../../v8/src/execution/isolate.cc#L4726) 处注释），`Initialize` 才读
`params`、建堆、反序列化。这样做的直接收益是：`v8::Isolate::Initialize` 被拆成独立的静态函数，注释明说
"so that tests can provide a different |isolate|"（@ [`src/api/api.cc:10211`](../../../v8/src/api/api.cc#L10211) 的注释），单测可以先自己
`Allocate` 再调用 `Initialize`。

`Snapshot::Initialize` 里有一条**硬前置**：`if (!isolate->snapshot_available()) return false;` ——
`snapshot_available()` @ [`src/execution/isolate.h:1607`](../../../v8/src/execution/isolate.h#L1607) 的定义是
`snapshot_blob_ != nullptr && snapshot_blob_->raw_size != 0`。而调用方 `v8::Isolate::Initialize`
在 `snapshot_blob() == nullptr` 时直接 `FATAL("V8 snapshot blob was not set during initialization...")`。
所以**通过公共 API 创建 Isolate 的路径，必须有快照**；"无快照"这条路只能走 `InitWithoutSnapshot`，
而它的唯一调用者是 `SnapshotCreatorImpl::InitInternal` @ [`src/snapshot/snapshot.cc:895`](../../../v8/src/snapshot/snapshot.cc#L895)（mksnapshot 与
`v8::SnapshotCreator`），见 [`src/snapshot/snapshot.cc:903`](../../../v8/src/snapshot/snapshot.cc#L903)。

**常见误解**：`Isolate::New` 里没有 `new Heap`——`Heap` 是 `Isolate` 的成员（`heap_`），随 Isolate 的
placement new 一起落位；"建堆"指的是 `Heap::SetUp` 去初始化空间与子系统，发生在 `Isolate::Init` 内部，
不是 `Isolate::Allocate`。

### 3.5 阶段 E：`Isolate::Init` 内部的分叉点（本文最关键一节）

**做什么**：`Isolate::Init` @ [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) 是总装配函数（:6149-:6624，约 476 行）。它的第一个实质性
语句就是分叉判据：

```
src/execution/isolate.cc:6158
  const bool create_heap_objects = (shared_heap_snapshot_data == nullptr);
```

紧跟两行 `DCHECK_EQ` @ [`src/execution/isolate.cc:6160-6161`](../../../v8/src/execution/isolate.cc#L6160-L6161) 保证三份快照数据要么都有、要么都没有。此后整个
函数用 `create_heap_objects` 做 9 次二选一。**确切的分叉点**如下：

| 用途 | `create_heap_objects == true`（现场建） | `create_heap_objects == false`（反序列化） |
|---|---|---|
| builtins 重映射 | 跳过 | `MaybeRemapEmbeddedBuiltinsIntoCodeRange()` @ :6282 |
| 堆对象 | `SetupIsolateDelegate::SetupHeap(this, true)` @ :6456 → `SetupHeapInternal` | 同一行，但返回 `true` 不做实事 |
| 启动缓存终止符 | `startup_object_cache_.push_back(...)` @ :6460-6464 | 跳过 |
| builtins | `SetupBuiltins(this, true)` @ :6483 → `SetupBuiltinsInternal` | `SetupBuiltins(this, false)` @ :6496 |
| 堆内容 | 空堆（对象由 SetupHeapInternal 造） | `SharedHeapDeserializer` + `StartupDeserializer` @ :6515-6521 |
| NaN 修正 | 跳过 | `Assembler::QuietNaN(ReadOnlyRoots(this).nan_value())` @ :6559 |
| 标志位 | `initialized_from_snapshot_ = false` | `initialized_from_snapshot_ = true` @ :6575 |
| 只读页保护 | `read_only_heap()->DecommitGuardRegions(this)` @ :6597 | 跳过 |
| 计时输出 | `[Initializing isolate from scratch took ...]` @ :6586 | `[Deserialization ...]` |

**结论**：分叉点 = [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158)（判据变量定义行），两个互斥的实作臂分别是
**[`src/execution/isolate.cc:6456`](../../../v8/src/execution/isolate.cc#L6456)（建堆/建 builtins 臂，经 `setup_delegate_`）** 与
**[`src/execution/isolate.cc:6513`](../../../v8/src/execution/isolate.cc#L6513)（反序列化臂，`if (!create_heap_objects)` 起的整个块）**。
`InitWithoutSnapshot` @ [`src/execution/isolate.cc:5935`](../../../v8/src/execution/isolate.cc#L5935) 与 `InitWithSnapshot` @ :5939 只是把三个 `nullptr`
或三个真实指针喂给同一个 `Init`，**它们不是分叉点本身**，分叉发生在 `Init` 内部。

**关键锚点**：
- `Isolate::Init` @ [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149)
- `create_heap_objects` @ [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158)
- `task_runner_ = V8::GetCurrentPlatform()->GetForegroundTaskRunner` @ [`src/execution/isolate.cc:6170`](../../../v8/src/execution/isolate.cc#L6170)
- `isolate_group()->AddIsolate(this)` @ [`src/execution/isolate.cc:6173`](../../../v8/src/execution/isolate.cc#L6173)
- `InitializeCodeRanges()` @ [`src/execution/isolate.cc:6191`](../../../v8/src/execution/isolate.cc#L6191)
- `heap_.SetUp(main_thread_local_heap())` @ [`src/execution/isolate.cc:6275`](../../../v8/src/execution/isolate.cc#L6275)
- `MicrotaskQueue::SetUpDefaultMicrotaskQueue` @ [`src/execution/microtask-queue.cc:43`](../../../v8/src/execution/microtask-queue.cc#L43)（被 :6276 调用）
- `if (!create_heap_objects)`（第一臂前的重映射）@ [`src/execution/isolate.cc:6278`](../../../v8/src/execution/isolate.cc#L6278)
- `isolate_group()->SetupReadOnlyHeap` @ [`src/execution/isolate.cc:6318`](../../../v8/src/execution/isolate.cc#L6318) →
  `IsolateGroup::SetupReadOnlyHeap` @ [`src/init/isolate-group.cc:360`](../../../v8/src/init/isolate-group.cc#L360) → `ReadOnlyHeap::SetUp` @ [`src/heap/read-only-heap.cc:43`](../../../v8/src/heap/read-only-heap.cc#L43)
- `heap_.SetUpSpaces()` @ [`src/execution/isolate.cc:6319`](../../../v8/src/execution/isolate.cc#L6319)
- `if (!setup_delegate_->SetupHeap(this, create_heap_objects))` @ [`src/execution/isolate.cc:6456`](../../../v8/src/execution/isolate.cc#L6456)
- `bootstrapper_->Initialize(create_heap_objects)` @ [`src/execution/isolate.cc:6472`](../../../v8/src/execution/isolate.cc#L6472)
- `setup_delegate_->SetupBuiltins(this, true)` @ [`src/execution/isolate.cc:6483`](../../../v8/src/execution/isolate.cc#L6483)
- `setup_delegate_->SetupBuiltins(this, false)` @ [`src/execution/isolate.cc:6496`](../../../v8/src/execution/isolate.cc#L6496)
- `if (!create_heap_objects) {`（反序列化臂）@ [`src/execution/isolate.cc:6513`](../../../v8/src/execution/isolate.cc#L6513)
- `SharedHeapDeserializer` @ [`src/snapshot/shared-heap-deserializer.cc:13`](../../../v8/src/snapshot/shared-heap-deserializer.cc#L13)
- `StartupDeserializer::DeserializeIntoIsolate` @ [`src/snapshot/startup-deserializer.cc:34`](../../../v8/src/snapshot/startup-deserializer.cc#L34)
- `interpreter_->Initialize()` @ [`src/execution/isolate.cc:6525`](../../../v8/src/execution/isolate.cc#L6525)
- `heap_.NotifyDeserializationComplete()` @ [`src/execution/isolate.cc:6526`](../../../v8/src/execution/isolate.cc#L6526) / `Heap::NotifyDeserializationComplete` @ [`src/heap/heap.cc:5631`](../../../v8/src/heap/heap.cc#L5631)
- `Builtins::InitializeIsolateDataTables(this)` @ [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448)（被 :6531 调用）
- `initialized_from_snapshot_ = !create_heap_objects` @ [`src/execution/isolate.cc:6575`](../../../v8/src/execution/isolate.cc#L6575)
- `TieringManager` @ [`src/execution/isolate.cc:6511`](../../../v8/src/execution/isolate.cc#L6511)

**为什么这么设计**：把分叉压缩成**一个 bool**，而不是两个函数，好处是"公共前置"（`task_runner_`、
`AddIsolate`、`InitializeCodeRanges`、各 pointer table 初始化、`js_dispatch_table().Initialize()`、
`external_reference_table()->Init`）只写一次。注意 :6511 的注释"Initialize before deserialization since
collections may occur, clearing/updating ICs"——`TieringManager` 必须在反序列化**之前**建，
因为反序列化过程会触发 GC，而 GC 会清 IC，从而影响分层判定。这类"看似无关、实则有序"的依赖正是
`Isolate::Init` 保持单函数的原因。

顺带一条容易看漏的事实：反序列化臂里的 `Assembler::QuietNaN` @ [`src/codegen/assembler.h:388`](../../../v8/src/codegen/assembler.h#L388)
在基类里是空实现 `static void QuietNaN(Tagged<HeapObject> nan) {}`，注释写"Overwrite a host NaN with a
quiet target NaN. Used by mksnapshot for cross-snapshotting"；本文未在本树 `src/codegen/x64/` 下找到
`QuietNaN` 的架构覆盖，因此 x64 上这一步的实际效果无法仅从基类声明断定（见 open_questions）。

**常见误解**：最容易搞反的是"`create_heap_objects == true` 意味着没有快照"。实际上它只意味着
**shared-heap 快照数据为 nullptr**；`Init` 的形参有三个 `SnapshotData*`，`DCHECK_EQ` @ :6160-6161 保证
三者同有同无，所以三者任一为 null 即视为"整体无快照"。第二个易错点是：`SetupIsolateDelegate::SetupHeap`
在两臂**都会被调用**（同一行 :6456），只是 [`setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) 里 `if (!create_heap_objects) { CHECK(snapshot_available()); return true; }`
提前返回——"调用点不分叉、被调方分叉"是这里的设计手法。

### 3.6 阶段 F：`Heap::SetUp` 的确切位置与它的前后禁区

**做什么**：`Heap::SetUp(LocalHeap*)` @ [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) 在 `Isolate::Init` 里的位置是
**:6275**，即：在 `Isolate::Allocate`（C++ 对象）之后、在 `SetupReadOnlyHeap`(:6318) 与
`SetupHeap`(:6456) / 反序列化(:6513) 之前。它做的事：绑定 `main_thread_local_heap_` 与 `heap_allocator_`，
`SetStackStart()`，按需 `ConfigureHeapDefault()`，算 `mmap_region_base_`，为 code 空间申请 `CodeRange`，
建 `MemoryAllocator` / `Sweeper` / `MarkCompactCollector` / `ScavengerCollector` / `EphemeronRememberedSet` /
`IncrementalMarking` / `ConcurrentMarking`，并 `collection_barrier_`。空间本身（OLD/NEW/CODE/LO 等）不在
这里建，而在紧随其后的 `Heap::SetUpSpaces` @ [`src/heap/heap.cc:5504`](../../../v8/src/heap/heap.cc#L5504)（被 :6319 调用）。

**关键锚点**：
- `heap_.SetUp(main_thread_local_heap())` @ [`src/execution/isolate.cc:6275`](../../../v8/src/execution/isolate.cc#L6275)
- `Heap::SetUp` @ [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276)
- `Heap::SetUpSpaces` @ [`src/heap/heap.cc:5504`](../../../v8/src/heap/heap.cc#L5504)
- `collection_barrier_.reset(...)` @ [`src/heap/heap.cc:5348`](../../../v8/src/heap/heap.cc#L5348)
- `Heap::NotifyDeserializationComplete` @ [`src/heap/heap.cc:5631`](../../../v8/src/heap/heap.cc#L5631)
- `ReadOnlyHeap::SetUp` @ [`src/heap/read-only-heap.cc:43`](../../../v8/src/heap/read-only-heap.cc#L43)
- `heap_.SetUpFromReadOnlyHeap(read_only_heap_)` @ [`src/execution/isolate.cc:4790`](../../../v8/src/execution/isolate.cc#L4790)（每 Isolate 复用时）

**为什么这么设计**：`Heap::SetUp` 之前**不能做任何分配**——`DCHECK(!heap_.HasBeenSetUp())` 在 :6274，
`SetUp` 里 `DCHECK_NULL(main_thread_local_heap_)` / `DCHECK_NULL(heap_allocator_)` 是硬断言；同时
`Isolate::Init` 把 `AlwaysAllocateScope always_allocate(heap())` 放在 :6187（早于 SetUp 的 :6275），说明
"初始化过程不处理 OOM"。`Heap::SetUp` 之后、`SetUpSpaces` 之前也**不能分配**：`SetUpSpaces`
第一行就 `DCHECK_NOT_NULL(read_only_space_)`，而 read-only 空间是 `SetupReadOnlyHeap`(:6318) 挂上的。
所以正确的三段是：**(1) SetUp 建基础设施 → (2) SetupReadOnlyHeap 挂 read-only → (3) SetUpSpaces 建可变空间**。

**常见误解**：把 `Heap::SetUp` 当成"堆建完了、可以分配了"。实际上 `SetUp` 只是建**机制**（allocator、
GC 各 collector、code range），真正的**空间**由 `SetUpSpaces` 建，真正的**内容**由
`SetupHeapInternal`(:6456 臂) 或反序列化(:6513 臂) 填。

### 3.7 阶段 G：`Genesis` 造了什么（`CreateRoots` 与 `InitializeGlobal` 的先后）

**做什么**：`Genesis::Genesis` @ [`src/init/bootstrapper.cc:6867`](../../../v8/src/init/bootstrapper.cc#L6867) 有两个重载（:6867 与 :7012）。主构造的逻辑：
先 `SaveContext`，若无 `maybe_global_proxy` 则 `NewUninitializedJSGlobalProxy`；然后判
`isolate->initialized_from_snapshot()` @ [`src/init/bootstrapper.cc:6911`](../../../v8/src/init/bootstrapper.cc#L6911)：
- **有快照**：`Snapshot::NewContextFromSnapshot` @ [`src/init/bootstrapper.cc:6913`](../../../v8/src/init/bootstrapper.cc#L6913) 直接反序列化出一个
  `NativeContext`，再只做 `HookUpGlobalProxy` / 按需 `CreateNewGlobals` + `ConfigureGlobalObject`。
- **无快照**：走 `CreateRoots()` @ [`src/init/bootstrapper.cc:6948`](../../../v8/src/init/bootstrapper.cc#L6948) 起的一整串现场构建：
  `CreateRoots` → `MathRandom::InitializeContext` → `CreateEmptyFunction` → `CreateFunctionMaps` →
  `CreateObjectFunction` → `CreateIteratorMaps` → `CreateAsyncIteratorMaps` → `CreateAsyncFunctionMaps` →
  `CreateNewGlobals` → `InitializeMapCaches` → `InitializeGlobal` @ :6959 → `InitializeIteratorFunctions` →
  `InitializeCallSiteBuiltins` → `InstallABunchOfRandomThings` → `InstallExtrasBindings` →
  `ConfigureGlobalObject` → `WasmJs::PrepareForSnapshot`（宏内）。

`Genesis::CreateRoots` @ [`src/init/bootstrapper.cc:1240`](../../../v8/src/init/bootstrapper.cc#L1240) 本身很短，只做三件事：
`native_context_ = factory()->NewNativeContext()`、`heap()->AddToWeakNativeContextList(...)`、
`isolate()->set_context(*native_context())`。它的注释直接说明了为什么它必须排第一：
"Allocate the native context FixedArray first and then patch the closure and extension object later
(we need the empty function and the global object, but in order to create those, we need the native context)"。

**关键锚点**：
- `Genesis::Genesis` @ [`src/init/bootstrapper.cc:6867`](../../../v8/src/init/bootstrapper.cc#L6867)
- `isolate->initialized_from_snapshot()` @ [`src/init/bootstrapper.cc:6911`](../../../v8/src/init/bootstrapper.cc#L6911)
- `Snapshot::NewContextFromSnapshot` @ [`src/snapshot/snapshot.cc:207`](../../../v8/src/snapshot/snapshot.cc#L207)（被 :6913 调用）
- `CreateRoots()` @ [`src/init/bootstrapper.cc:6948`](../../../v8/src/init/bootstrapper.cc#L6948)
- `Genesis::CreateRoots` @ [`src/init/bootstrapper.cc:1240`](../../../v8/src/init/bootstrapper.cc#L1240)
- `Genesis::CreateEmptyFunction` @ [`src/init/bootstrapper.cc:750`](../../../v8/src/init/bootstrapper.cc#L750)
- `Genesis::CreateNewGlobals` @ [`src/init/bootstrapper.cc:1268`](../../../v8/src/init/bootstrapper.cc#L1268)
- `InitializeMapCaches` @ [`src/init/bootstrapper.cc:282`](../../../v8/src/init/bootstrapper.cc#L282)（声明）/ :6958（调用）
- `Genesis::InitializeGlobal` @ [`src/init/bootstrapper.cc:2052`](../../../v8/src/init/bootstrapper.cc#L2052)
- `InitializeGlobal(global_object, empty_function)` @ [`src/init/bootstrapper.cc:6959`](../../../v8/src/init/bootstrapper.cc#L6959)
- `Bootstrapper::CreateEnvironment` @ [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353)
- `isolate_->heap()->NotifyBootstrapComplete()` @ [`src/init/bootstrapper.cc:372`](../../../v8/src/init/bootstrapper.cc#L372)
- `Bootstrapper::Initialize(bool)` @ [`src/init/bootstrapper.cc:147`](../../../v8/src/init/bootstrapper.cc#L147)

**为什么这么设计**：`NativeContext` 是所有"根对象"（root）的宿主：它自己是一个 `FixedArray`，槽位里存
`function_map`、`object_function`、`global_object`… 这些槽位在 `InitializeGlobal` 里被逐个 `set_*`。所以顺序
只能是 **先有 context（CreateRoots）→ 才能往槽位里放 map/function（CreateEmptyFunction 等）→ 才能建 global
object（CreateNewGlobals）→ 才能初始化全局属性（InitializeGlobal）**。`CreateRoots` 的注释把这个环说得很清楚：
"we need the empty function and the global object, but in order to create those, we need the native context"。

**常见误解**：`Genesis` 不等于"建 Context"。它同时负责**两种模式的收尾**：有快照时它只是"把快照里的
Context 挂到新的 global proxy 上"，无快照时它才现场造。把 `Genesis` 一律当成"现场创建 context"的人，
在调试 `Context::New` 变慢时会找错地方。

### 3.8 阶段 H：`Context::New` 的两条路与 d8 的封装

**做什么**：`v8::Context::New` @ [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) 是 8 参数的公开 API，内部转调
`NewContext` @ [`src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844)（非匿名 namespace 内的静态函数），后者第一件事是
`CHECK(IsCode(i_isolate->builtins()->code(i::Builtin::kIllegal)))` —— 这是一个"Isolate 已初始化完"的
前置校验（builtins 表已填好），然后调 `CreateEnvironment<i::NativeContext>` @ [`src/api/api.cc:6754`](../../../v8/src/api/api.cc#L6754)。
后者在 `VMState<v8::OTHER>` 作用域里处理 global template/proxy 的 access check 与 interceptor，
再用 `InvokeBootstrapper<ObjectType> invoke;` @ [`src/api/api.cc:6823`](../../../v8/src/api/api.cc#L6823) + `invoke.Invoke(...)` @ :6824
分派到 `Bootstrapper::CreateEnvironment` @ [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353)（模板特化在
[`src/api/api.cc:6725`](../../../v8/src/api/api.cc#L6725) 起的 `InvokeBootstrapper<i::NativeContext>`）。

d8 侧则是 `Shell::CreateEvaluationContext` @ [`src/d8/d8.cc:5727`](../../../v8/src/d8/d8.cc#L5727)：先 `ParkedMutexGuard` 加锁（注释说明
"this needs to be a critical section since this is not thread-safe"），再
`Context::New(isolate, nullptr, global_template)` @ [`src/d8/d8.cc:5735`](../../../v8/src/d8/d8.cc#L5735)，然后
`InitializeModuleEmbedderData(context)` 与 `Context::Scope scope(context)`。

**关键锚点**：
- `Context::New` @ [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)
- `NewContext` @ [`src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844)
- `CreateEnvironment<ObjectType>` @ [`src/api/api.cc:6754`](../../../v8/src/api/api.cc#L6754)
- `InvokeBootstrapper<ObjectType> invoke` @ [`src/api/api.cc:6823`](../../../v8/src/api/api.cc#L6823)
- `Bootstrapper::CreateEnvironment` @ [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353)
- `Shell::CreateEvaluationContext` @ [`src/d8/d8.cc:5727`](../../../v8/src/d8/d8.cc#L5727)
- `Context::New(isolate, nullptr, global_template)` @ [`src/d8/d8.cc:5735`](../../../v8/src/d8/d8.cc#L5735)
- `class Isolate::Scope` @ [`include/v8-isolate.h:385`](../../../v8/include/v8-isolate.h#L385)
- `class Context::Scope` @ [`include/v8-context.h:410`](../../../v8/include/v8-context.h#L410)
- `Genesis::Genesis` @ [`src/init/bootstrapper.cc:6867`](../../../v8/src/init/bootstrapper.cc#L6867)

**为什么这么设计**：`NewContext` 里那句 `CHECK(IsCode(...kIllegal))` 是一个廉价但有效的"生命周期断言"：
`kIllegal` builtin 是 builtins 表里必然存在的哨兵，能读到它说明 `Builtins::InitializeIsolateDataTables`
已经跑过，也就说明 `Isolate::Init` 已经跑完。把这条校验放在 API 层而不是 `Isolate` 层，是因为
API 层是唯一能保证"用户不可能在 Init 中间调 Context::New"的地方。

**常见误解**：`Context::New` 的 `global_object` 参数（第 4 参）与 `global_template`（第 3 参）不是"用哪个全局对象"
和"用哪个模板"这么对称：`global_object` 非空时 V8 走"复用既有 proxy"分支，`global_template` 非空时走
`CreateNewGlobals` + `ConfigureGlobalObject` 分支，两者组合会产生四种不同路径（见 :6817 起的
`maybe_proxy` 处理）。d8 固定传 `global_template = GetOrCreateGlobalTemplate(isolate)` 且不传 global_object。

### 3.9 阶段 I：`d8 -e '1+1'` 的最小可验证调用链

**做什么**：把前 8 个阶段串成一条端到端的可核对调用链，并标出每一跳在源码里的确切行。入口
`int main` @ [`src/d8/d8.cc:9205`](../../../v8/src/d8/d8.cc#L9205)，出口
`Script::Run` @ [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)（之后归 FLOW-04）。中间不含任何本树无法验证的运行时判断，
每一跳都是同文件内或跨文件的直接调用。

`-e` 的分支在 `SourceGroup::Execute` @ [`src/d8/d8.cc:6673`](../../../v8/src/d8/d8.cc#L6673) 内，判据是
`if (strcmp(arg, "-e") == 0 && i + 1 < end_offset_)` @ [`src/d8/d8.cc:6729`](../../../v8/src/d8/d8.cc#L6729)。完整链（全部锚点均已实测）：

```
main                                  src/d8/d8.cc:9205
└─ Shell::Main                        src/d8/d8.cc:8651
   ├─ Shell::SetOptions               src/d8/d8.cc:7429
   ├─ NewDefaultPlatform              src/libplatform/default-platform.cc:49
   ├─ V8::InitializePlatform          src/d8/d8.cc:8796  -> src/init/v8.cc:116
   ├─ V8::Initialize                  src/d8/d8.cc:8816  -> src/init/v8.cc:201
   │    ├─ Sandbox::InitializeDefaultOncePerProcess   src/init/v8.cc:257 -> src/sandbox/sandbox.cc:645
   │    └─ IsolateGroup::InitializeOncePerProcess     src/init/v8.cc:288 -> src/init/isolate-group.cc:280
   ├─ Isolate::New                    src/d8/d8.cc:8912  -> src/api/api.cc:10305
   │    ├─ Isolate::Allocate          src/api/api.cc:10191 -> src/execution/isolate.cc:4717
   │    └─ Isolate::Initialize        src/api/api.cc:10212
   │         └─ Snapshot::Initialize  src/api/api.cc:10278 -> src/snapshot/snapshot.cc:180
   │              └─ InitWithSnapshot src/snapshot/snapshot.cc:202 -> src/execution/isolate.cc:5939
   │                   └─ Isolate::Init                  src/execution/isolate.cc:6149
   │                        ├─ heap_.SetUp               src/execution/isolate.cc:6275 -> src/heap/heap.cc:5276
   │                        ├─ SetupReadOnlyHeap        src/execution/isolate.cc:6318
   │                        ├─ heap_.SetUpSpaces         src/execution/isolate.cc:6319
   │                        └─ SetupHeap/SetupBuiltins  src/execution/isolate.cc:6456 / :6483 或 :6496
   ├─ Isolate::Scope                  src/d8/d8.cc:8944
   ├─ Shell::Initialize               src/d8/d8.cc:8947  -> src/d8/d8.cc:5687
   ├─ Shell::RunMain                  src/d8/d8.cc:9026  -> src/d8/d8.cc:7943
   │    └─ Shell::RunMainIsolate      src/d8/d8.cc:8058
   │         ├─ CreateEvaluationContext  src/d8/d8.cc:8067 -> :5727
   │         │    └─ Context::New     src/d8/d8.cc:5735 -> src/api/api.cc:6868
   │         │         └─ NewContext -> CreateEnvironment -> Bootstrapper::CreateEnvironment
   │         │              src/api/api.cc:6844 -> :6754 -> src/init/bootstrapper.cc:353
   │         │              └─ Genesis::Genesis  src/init/bootstrapper.cc:6867
   │         │                   ├─ CreateRoots  src/init/bootstrapper.cc:6948 -> :1240
   │         │                   └─ InitializeGlobal src/init/bootstrapper.cc:6959 -> :2052
   │         ├─ global_context.Get(isolate)->Enter()
   │         └─ isolate_sources[0].Execute   src/d8/d8.cc:8090 -> :6673
   │              └─ Shell::ExecuteSource    src/d8/d8.cc:6729 -> :1214
   │                   ├─ Shell::CompileSource    src/d8/d8.cc:891 -> :862
   │                   │    └─ ScriptCompiler::Compile  src/api/api.cc:2701
   │                   └─ script->Run             src/d8/d8.cc:1323 -> src/api/api.cc:1997
   └─ Shell::OnExit -> V8::Dispose / V8::DisposePlatform
        src/d8/d8.cc:6018 / :6057 -> src/init/v8.cc:308 / :328
```

**关键锚点**：
- `strcmp(arg, "-e")` @ [`src/d8/d8.cc:6729`](../../../v8/src/d8/d8.cc#L6729)
- `bool SourceGroup::Execute` @ [`src/d8/d8.cc:6673`](../../../v8/src/d8/d8.cc#L6673)
- `int Shell::RunMain` @ [`src/d8/d8.cc:7943`](../../../v8/src/d8/d8.cc#L7943)
- `Shell::RunMainIsolate` @ [`src/d8/d8.cc:8058`](../../../v8/src/d8/d8.cc#L8058)
- `options.isolate_sources[0].Execute(isolate)` @ [`src/d8/d8.cc:8090`](../../../v8/src/d8/d8.cc#L8090)
- `Shell::ExecuteSource` @ [`src/d8/d8.cc:1214`](../../../v8/src/d8/d8.cc#L1214)
- `Shell::CompileSource` @ [`src/d8/d8.cc:891`](../../../v8/src/d8/d8.cc#L891)
- `ScriptCompiler::Compile` @ [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)
- `script->Run(realm)` @ [`src/d8/d8.cc:1323`](../../../v8/src/d8/d8.cc#L1323) / `Script::Run` @ [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)
- `Shell::OnExit` @ [`src/d8/d8.cc:6018`](../../../v8/src/d8/d8.cc#L6018)
- `V8::Dispose` @ [`src/d8/d8.cc:6057`](../../../v8/src/d8/d8.cc#L6057)

**为什么这么设计**：这条链里专门为 `-e` 插了一个 `HandleScope`（:6731）并单独 `String::NewFromUtf8`（:6732），
而不是复用文件读取路径，因为 `-e` 的源是 argv 而不是文件；同时 `Shell::set_script_executed()` 被显式调用，
影响后续"没有脚本时进 REPL"的判断。

**常见误解**：`RunMain` 与 `RunMainIsolate` 的分工容易被弄反：`RunMain` @ :7943 负责**多 Isolate 编排**
（先 `for (i = 1; i < num_isolates; ++i) options.isolate_sources[i].StartExecuteInThread()` @ :7949，
再跑主 Isolate，最后 join），`RunMainIsolate` @ :8058 才负责**单 Isolate**的 context + 脚本执行。

### 3.10 阶段 J：d8 的多 Isolate 路径（实测 4 处 `Isolate::New`）

**做什么**：把 d8 里所有 `Isolate::New` 调用点逐一归类，说明每一处服务哪条用户可见的功能
（`--isolate` 命令行并发 / Web Worker / 主 Isolate / `--cache=code` 临时 Isolate），
并给出各自的线程函数与 Context 创建点。

提示词说 d8 里有"两处 `Isolate::New`（:6817 与 :8912）"。本树实测为 **4 处**，逐条说明：

| # | 符号 | 位置 | 所在函数 / 用途 |
|---|---|---|---|
| 1 | `Isolate::New` | [`src/d8/d8.cc:6817`](../../../v8/src/d8/d8.cc#L6817) | `--isolate` 子 Isolate：线程入口是 `SourceGroup::ExecuteInThread` |
| 2 | `SourceGroup::ExecuteInThread` | [`src/d8/d8.cc:6815`](../../../v8/src/d8/d8.cc#L6815) | `--isolate` 线程函数；内部先拿 `CreateParams` 再 `Isolate::New` |
| 3 | `options.num_isolates++` | [`src/d8/d8.cc:7875`](../../../v8/src/d8/d8.cc#L7875) | `Shell::SetOptions` 里按 `--isolate` 个数决定要开多少线程 |
| 4 | `Shell::CreateEvaluationContext` | [`src/d8/d8.cc:6835`](../../../v8/src/d8/d8.cc#L6835) | 子 Isolate 线程内建 Context 的调用点 |
| 5 | `Isolate::New` | [`src/d8/d8.cc:7150`](../../../v8/src/d8/d8.cc#L7150) | Web Worker：线程入口是 `Worker::ExecuteInThread` |
| 6 | `Worker::ExecuteInThread` | [`src/d8/d8.cc:7148`](../../../v8/src/d8/d8.cc#L7148) | JS 侧 `new Worker(...)` 触发的独立 Isolate + 独立 Context |
| 7 | `Shell::CreateEvaluationContext` | [`src/d8/d8.cc:7184`](../../../v8/src/d8/d8.cc#L7184) | Worker 内建 Context 的调用点 |
| 8 | `Isolate::New` | [`src/d8/d8.cc:8912`](../../../v8/src/d8/d8.cc#L8912) | 主 Isolate：进程唯一"默认"路径，`create_params` 由第 9 行的函数造出 |
| 9 | `GetDefaultIsolateCreateParams` | [`src/d8/d8.cc:8830`](../../../v8/src/d8/d8.cc#L8830) | 主 Isolate 的 `CreateParams`（堆约束 + ArrayBuffer allocator） |
| 10 | `Isolate::New` | [`src/d8/d8.cc:9047`](../../../v8/src/d8/d8.cc#L9047) | `--cache=code` 的临时 Isolate：先改 `hash_seed` 产生 cache，再由主 Isolate 消费 |
| 11 | `Isolate::CreateParams create_params2` | [`src/d8/d8.cc:9043`](../../../v8/src/d8/d8.cc#L9043) | 临时 Isolate 的参数构造处 |
| 12 | `SourceGroup::StartExecuteInThread` | [`src/d8/d8.cc:6863`](../../../v8/src/d8/d8.cc#L6863) | `RunMain` 为每个 `--isolate` 启线程的入口 |
| 13 | `options.isolate_sources[i].StartExecuteInThread()` | [`src/d8/d8.cc:7949`](../../../v8/src/d8/d8.cc#L7949) | `RunMain` 里的多 Isolate 编排点 |

**关键锚点**：
- `SourceGroup::ExecuteInThread` @ [`src/d8/d8.cc:6815`](../../../v8/src/d8/d8.cc#L6815)
- `Isolate* isolate = Isolate::New(create_params)` @ [`src/d8/d8.cc:6817`](../../../v8/src/d8/d8.cc#L6817)
- `SourceGroup::StartExecuteInThread` @ [`src/d8/d8.cc:6863`](../../../v8/src/d8/d8.cc#L6863)
- `Worker::ExecuteInThread` @ [`src/d8/d8.cc:7148`](../../../v8/src/d8/d8.cc#L7148)
- `isolate_ = Isolate::New(create_params)` @ [`src/d8/d8.cc:7150`](../../../v8/src/d8/d8.cc#L7150)
- `Isolate* isolate = Isolate::New(create_params)` @ [`src/d8/d8.cc:8912`](../../../v8/src/d8/d8.cc#L8912)
- `Isolate::CreateParams create_params2` @ [`src/d8/d8.cc:9043`](../../../v8/src/d8/d8.cc#L9043)
- `Isolate* isolate2 = Isolate::New(create_params2)` @ [`src/d8/d8.cc:9047`](../../../v8/src/d8/d8.cc#L9047)
- `options.num_isolates++` @ [`src/d8/d8.cc:7875`](../../../v8/src/d8/d8.cc#L7875)
- `options.isolate_sources[i].StartExecuteInThread()` @ [`src/d8/d8.cc:7949`](../../../v8/src/d8/d8.cc#L7949)

**为什么这么设计**：V8 的 Isolate 之间**不共享 JS 堆**（除非显式 `--shared-heap` 走 IsolateGroup 的 shared
space isolate），所以 d8 用"每 Isolate 一个线程 + 一个 Context"来表达并发。`--isolate` 与 Worker 的差别在于：
`--isolate` 是**命令行级**的、在 `RunMain` 里统一编排、共享同一批 argv 切片；Worker 是**脚本级**的、
由 JS 触发、通过 `postMessage` 通信。`--cache=code` 的第二个 Isolate 则是"同进程内临时借用"，
所以它必须 Parked 主线程（shared GC 会要求所有 isolate 到达 safepoint）。

**常见误解**：`--isolate` 不是"在一个 Isolate 里跑多个 Context"。每个 `--isolate` 都对应一次独立的
`Isolate::New` + 独立的 `Heap`，它们之间不能共享 JS 对象。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `int main` | [`src/d8/d8.cc:9205`](../../../v8/src/d8/d8.cc#L9205) | 进程入口，单行转发到 `v8::Shell::Main` |
| 2 | `int Shell::Main` | [`src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651) | 本流程入口：flag → Platform → V8 初始化 → Isolate → RunMain |
| 3 | `Shell::SetOptions` | [`src/d8/d8.cc:7429`](../../../v8/src/d8/d8.cc#L7429) | 拆分 d8 自有选项与 V8 flag，切分 `SourceGroup` |
| 4 | `GetDefaultIsolateCreateParams` | [`src/d8/d8.cc:192`](../../../v8/src/d8/d8.cc#L192) | 构造 `CreateParams`（堆约束 + ArrayBuffer allocator） |
| 5 | `NewDefaultPlatform` | [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) | 造进程唯一的 `v8::Platform`（可被单线程版替换） |
| 6 | `WorkerThread::Run` | [`src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22) | 平台线程池 worker 主循环，后台编译/GC 任务的执行体 |
| 7 | `DefaultPlatform::GetForegroundTaskRunner` | [`src/libplatform/default-platform.cc:204`](../../../v8/src/libplatform/default-platform.cc#L204) | Isolate 初始化早期就需要的 foreground task runner |
| 8 | `V8::InitializePlatform` | [`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) | 仅登记 platform 指针；`CHECK(!platform_)` 保证只登记一次 |
| 9 | `V8::Initialize` | [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) | 进程级初始化：flag 冻结、线程隔离、沙箱、IsolateGroup |
| 10 | `AdvanceStartupState` | [`src/init/v8.cc:82`](../../../v8/src/init/v8.cc#L82) | 9 态单调状态机，硬校验 `InitializePlatform` → `Initialize` 顺序 |
| 11 | `V8::Dispose` | [`src/init/v8.cc:308`](../../../v8/src/init/v8.cc#L308) | 拆除顺序的另一端，`CHECK(platform_)` |
| 12 | `V8::DisposePlatform` | [`src/init/v8.cc:328`](../../../v8/src/init/v8.cc#L328) | 最后一步，d8 在 `Shell::OnExit` 里调用 |
| 13 | `Sandbox::InitializeDefaultOncePerProcess` | [`src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645) | 进程级沙箱，`LeakyObject` 保证不析构 |
| 14 | `Sandbox::Initialize` | [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436) | 保留沙箱地址空间；尾部调 `InitializeConstants` |
| 15 | `Sandbox::InitializeConstants` | [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) | 只算常量，不是沙箱入口 |
| 16 | `IsolateGroup::InitializeOncePerProcess` | [`src/init/isolate-group.cc:280`](../../../v8/src/init/isolate-group.cc#L280) | 造唯一 default group（共享 cage / CodeRange） |
| 17 | `Isolate::InitializeOncePerProcess` | [`src/execution/isolate.cc:660`](../../../v8/src/execution/isolate.cc#L660) | 单行转发 `Heap::InitializeOncePerProcess()` |
| 18 | `Isolate::New` | [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) | 公共 API 唯一入口，两行转发到 group 重载 |
| 19 | `Isolate::Allocate` | [`src/api/api.cc:10191`](../../../v8/src/api/api.cc#L10191) | group `Acquire()` + `i::Isolate::New` |
| 20 | `Isolate::Initialize` | [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212) | 装 allocator / snapshot_blob / 堆约束，再触发反序列化 |
| 21 | `Isolate::New` | [`src/execution/isolate.cc:4714`](../../../v8/src/execution/isolate.cc#L4714) | 内部版，单行 `return Allocate(group);` |
| 22 | `Isolate::Allocate` | [`src/execution/isolate.cc:4717`](../../../v8/src/execution/isolate.cc#L4717) | `AlignedAlloc` + placement new，此时堆尚未建立 |
| 23 | `Snapshot::Initialize` | [`src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180) | 拆 blob 为三段并调 `InitWithSnapshot` |
| 24 | `InitWithSnapshot` | [`src/snapshot/snapshot.cc:202`](../../../v8/src/snapshot/snapshot.cc#L202) | 传三个真实 `SnapshotData*` 给 `Init` |
| 25 | `Isolate::InitWithoutSnapshot` | [`src/execution/isolate.cc:5935`](../../../v8/src/execution/isolate.cc#L5935) | 传三个 `nullptr` 给 `Init`（mksnapshot 路径） |
| 26 | `Isolate::InitWithSnapshot` | [`src/execution/isolate.cc:5939`](../../../v8/src/execution/isolate.cc#L5939) | 传三个真实指针给 `Init`（嵌入方路径） |
| 27 | `Isolate::Init` | [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) | 总装配函数，跨度 :6149-:6624，含全部二选一 |
| 28 | `create_heap_objects` | [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158) | **分叉判据**：`shared_heap_snapshot_data == nullptr` |
| 29 | `heap_.SetUp` | [`src/execution/isolate.cc:6275`](../../../v8/src/execution/isolate.cc#L6275) | 堆机制建立的确切位置 |
| 30 | `SetupReadOnlyHeap` | [`src/execution/isolate.cc:6318`](../../../v8/src/execution/isolate.cc#L6318) | 挂 read-only 空间（早于 `SetUpSpaces`） |
| 31 | `heap_.SetUpSpaces` | [`src/execution/isolate.cc:6319`](../../../v8/src/execution/isolate.cc#L6319) | 建 OLD/NEW/CODE/LO 等可变空间 |
| 32 | `setup_delegate_->SetupHeap` | [`src/execution/isolate.cc:6456`](../../../v8/src/execution/isolate.cc#L6456) | **建堆臂**：被调方按 `create_heap_objects` 决定做不做实事 |
| 33 | `setup_delegate_->SetupBuiltins(this, true)` | [`src/execution/isolate.cc:6483`](../../../v8/src/execution/isolate.cc#L6483) | 现场编译 builtins 分支 |
| 34 | `setup_delegate_->SetupBuiltins(this, false)` | [`src/execution/isolate.cc:6496`](../../../v8/src/execution/isolate.cc#L6496) | 复用快照 builtins 分支 |
| 35 | `if (!create_heap_objects) {` | [`src/execution/isolate.cc:6513`](../../../v8/src/execution/isolate.cc#L6513) | **反序列化臂**起始行 |
| 36 | `initialized_from_snapshot_` | [`src/execution/isolate.cc:6575`](../../../v8/src/execution/isolate.cc#L6575) | 分叉结果落盘：`= !create_heap_objects`，Genesis 靠它分路 |
| 37 | `Heap::SetUp` | [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) | 本流程与 FLOW-09 的交接点 |
| 38 | `Heap::SetUpSpaces` | [`src/heap/heap.cc:5504`](../../../v8/src/heap/heap.cc#L5504) | 首行 `DCHECK_NOT_NULL(read_only_space_)` |
| 39 | `ReadOnlyHeap::SetUp` | [`src/heap/read-only-heap.cc:43`](../../../v8/src/heap/read-only-heap.cc#L43) | read-only 空间：反序列化 or 现场建 |
| 40 | `IsolateGroup::SetupReadOnlyHeap` | [`src/init/isolate-group.cc:360`](../../../v8/src/init/isolate-group.cc#L360) | 加锁后转发 `ReadOnlyHeap::SetUp` |
| 41 | `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) | 两臂共用入口；`!create_heap_objects` 时 `CHECK(snapshot_available())` 后返回 |
| 42 | `SetupIsolateDelegate::SetupBuiltins` | [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) | 同上；`compile_builtins=false` 时直接 return |
| 43 | `SetupHeapInternal` | [`src/heap/setup-heap-internal.cc:170`](../../../v8/src/heap/setup-heap-internal.cc#L170) | 现场建堆：`CreateReadOnlyHeapObjects` + `CreateMutableHeapObjects` |
| 44 | `CreateMutableHeapObjects` | [`src/heap/setup-heap-internal.cc:222`](../../../v8/src/heap/setup-heap-internal.cc#L222) | 可变堆对象（maps、oddballs 等） |
| 45 | `SetupBuiltinsInternal` | [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470) | 现场编译全部 builtins（FLOW-03 主线） |
| 46 | `SharedHeapDeserializer` | [`src/snapshot/shared-heap-deserializer.cc:13`](../../../v8/src/snapshot/shared-heap-deserializer.cc#L13) | 反序列化臂第一步 |
| 47 | `StartupDeserializer::DeserializeIntoIsolate` | [`src/snapshot/startup-deserializer.cc:34`](../../../v8/src/snapshot/startup-deserializer.cc#L34) | 反序列化臂第二步 |
| 48 | `Heap::NotifyDeserializationComplete` | [`src/heap/heap.cc:5631`](../../../v8/src/heap/heap.cc#L5631) | 反序列化完成后收尾（两臂都调） |
| 49 | `Builtins::InitializeIsolateDataTables` | [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448) | builtins 表就绪，`Context::New` 的前置条件 |
| 50 | `Bootstrapper::CreateEnvironment` | [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353) | 造 `NativeContext` 的对外入口 |
| 51 | `Genesis::Genesis` | [`src/init/bootstrapper.cc:6867`](../../../v8/src/init/bootstrapper.cc#L6867) | 两种模式（快照 / 现场）的分派者 |
| 52 | `initialized_from_snapshot()` | [`src/init/bootstrapper.cc:6911`](../../../v8/src/init/bootstrapper.cc#L6911) | Genesis 里的第二处快照分叉 |
| 53 | `Snapshot::NewContextFromSnapshot` | [`src/snapshot/snapshot.cc:207`](../../../v8/src/snapshot/snapshot.cc#L207) | Genesis 快照臂：反序列化 context |
| 54 | `Genesis::CreateRoots` | [`src/init/bootstrapper.cc:1240`](../../../v8/src/init/bootstrapper.cc#L1240) | 只做 `NewNativeContext` + 挂弱表 + `set_context` |
| 55 | `Genesis::CreateEmptyFunction` | [`src/init/bootstrapper.cc:750`](../../../v8/src/init/bootstrapper.cc#L750) | 第一个函数对象，后续 map 的样板 |
| 56 | `Genesis::CreateNewGlobals` | [`src/init/bootstrapper.cc:1268`](../../../v8/src/init/bootstrapper.cc#L1268) | 建 global object / proxy |
| 57 | `Genesis::InitializeGlobal` | [`src/init/bootstrapper.cc:2052`](../../../v8/src/init/bootstrapper.cc#L2052) | 填 `NativeContext` 槽位与全局属性 |
| 58 | `InitializeGlobal(global_object, empty_function)` | [`src/init/bootstrapper.cc:6959`](../../../v8/src/init/bootstrapper.cc#L6959) | 现场臂里的调用点 |
| 59 | `Context::New` | [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) | 本流程出口 |
| 60 | `NewContext` | [`src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844) | 真正实现；首行 `CHECK(IsCode(... kIllegal))` |
| 61 | `CreateEnvironment` | [`src/api/api.cc:6754`](../../../v8/src/api/api.cc#L6754) | 模板 `CreateEnvironment<ObjectType>`：分派 + access check / interceptor 处理 |
| 62 | `Shell::CreateEvaluationContext` | [`src/d8/d8.cc:5727`](../../../v8/src/d8/d8.cc#L5727) | d8 侧封装：加锁 + 建模板 + `Context::New` |
| 63 | `Context::New(isolate, nullptr, global_template)` | [`src/d8/d8.cc:5735`](../../../v8/src/d8/d8.cc#L5735) | d8 的实际调用形态 |
| 64 | `Shell::ExecuteSource` | [`src/d8/d8.cc:1214`](../../../v8/src/d8/d8.cc#L1214) | `-e` / 文件 / REPL 共用的执行入口 |
| 65 | `ScriptCompiler::Compile` | [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701) | 交接给 FLOW-04 的锚点 |
| 66 | `Script::Run` | [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) | 脚本执行入口（FLOW-04 展开） |
| 67 | `SourceGroup::Execute` | [`src/d8/d8.cc:6673`](../../../v8/src/d8/d8.cc#L6673) | `-e` / 文件参数的分派处 |
| 68 | `Shell::RunMain` | [`src/d8/d8.cc:7943`](../../../v8/src/d8/d8.cc#L7943) | 多 Isolate 编排 |
| 69 | `Shell::RunMainIsolate` | [`src/d8/d8.cc:8058`](../../../v8/src/d8/d8.cc#L8058) | 单 Isolate：context + 脚本 |
| 70 | `SourceGroup::ExecuteInThread` | [`src/d8/d8.cc:6815`](../../../v8/src/d8/d8.cc#L6815) | `--isolate` 子线程（含 `Isolate::New` @ :6817） |
| 71 | `Worker::ExecuteInThread` | [`src/d8/d8.cc:7148`](../../../v8/src/d8/d8.cc#L7148) | Web Worker 线程（含 `Isolate::New` @ :7150） |
| 72 | `SnapshotCreatorImpl::InitInternal` | [`src/snapshot/snapshot.cc:895`](../../../v8/src/snapshot/snapshot.cc#L895) | `InitWithoutSnapshot` 的唯一调用者（:903） |
| 73 | `Snapshot::DefaultSnapshotBlob` | [`src/snapshot/snapshot-external.cc:56`](../../../v8/src/snapshot/snapshot-external.cc#L56) | 外部 blob 版；另一实现在 [`src/snapshot/snapshot-empty.cc:24`](../../../v8/src/snapshot/snapshot-empty.cc#L24) 返回 `nullptr` |
| 74 | `v8_source_set("v8_snapshot")` | [`BUILD.gn:3779`](../../../v8/BUILD.gn#L3779) | 该目标的源码列表含 setup-isolate-deserialize.cc（是否被 d8 采纳见 open_questions 1） |
| 75 | `v8_source_set("v8_init")` | [`BUILD.gn:4017`](../../../v8/BUILD.gn#L4017) | 该目标的源码列表含 setup-isolate-full.cc；mksnapshot 的目标依赖它 |
| 76 | `v8_executable("mksnapshot")` | [`BUILD.gn:8621`](../../../v8/BUILD.gn#L8621) | 快照的生产者（`snapshot-empty.cc` 在此目标） |
| 77 | `TieringManager` | [`src/execution/isolate.cc:6511`](../../../v8/src/execution/isolate.cc#L6511) | 必须在反序列化**之前**建（注释：GC 会清 IC） |
| 78 | `MicrotaskQueue::SetUpDefaultMicrotaskQueue` | [`src/execution/microtask-queue.cc:43`](../../../v8/src/execution/microtask-queue.cc#L43) | 默认微任务队列，早于 builtins |

（共 78 条，全部实测通过。锚点混合：既有 entry/exit 与 5 个 handoff 的 `to` 行，也有分叉点、堆建立顺序、
builtins 两臂、Genesis 阶段、d8 四条 Isolate 路径、以及 BUILD.gn 的链接期二选一。）

## 5. 多实现说明

V8 启动链上"同一件事多份实现"至少 6 处，本文的覆盖关系如下：

**5.1 `SetupIsolateDelegate` 的两种实现（链接期二选一）——本文两条都覆盖**

[`src/init/setup-isolate.h:34`](../../../v8/src/init/setup-isolate.h#L34) 的类注释写明：`SetupIsolateDelegate` 是"反序列化 vs 现场生成"的抽象层，
有两个实现，**在链接期选择**：
- `src/init/setup-isolate-deserialize.cc`：`SetupHeap` @ :12 / `SetupBuiltins` @ :20 都用
  `CHECK_WITH_MSG(!create_heap_objects, "Heap setup supported only in mksnapshot")` 硬拒现场路径，
  注释为"No actual work to be done; heap will be deserialized from the snapshot."。
- `src/init/setup-isolate-full.cc`：`SetupHeap` @ :14 / `SetupBuiltins` @ :23 两臂都接受，现场臂转发到
  `SetupHeapInternal` @ [`src/heap/setup-heap-internal.cc:170`](../../../v8/src/heap/setup-heap-internal.cc#L170) 与
  `SetupBuiltinsInternal` @ [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470)。
- 第三个用于测试：[`test/unittests/setup-isolate-for-tests.h:15`](../../../v8/test/unittests/setup-isolate-for-tests.h#L15) 的 `SetupIsolateDelegateForTests`，
  它在运行期强制走 full 行为（注释见 [`setup-isolate.h:28`](../../../v8/src/init/setup-isolate.h#L28)）。本文不覆盖它的运行效果，只记录存在。

构建上的对应：`src/init/setup-isolate-deserialize.cc` 属于 `v8_source_set("v8_snapshot")` @ [`BUILD.gn:3779`](../../../v8/BUILD.gn#L3779)
（源码列表含 `src/init/setup-isolate-deserialize.cc` @ [`BUILD.gn:3801`](../../../v8/BUILD.gn#L3801)），`src/init/setup-isolate-full.cc` 属于 `v8_source_set("v8_init")` @
[`BUILD.gn:4017`](../../../v8/BUILD.gn#L4017)（源码列表含 `src/init/setup-isolate-full.cc` @ [`BUILD.gn:4031`](../../../v8/BUILD.gn#L4031)），后者被 `v8_executable("mksnapshot")` @ [`BUILD.gn:8621`](../../../v8/BUILD.gn#L8621)
依赖（:8654）。**不覆盖**：这两个目标在真实构建里如何被 `v8_monolith` / `v8` 组合（涉及 `out/` 与
`gn args`），本树无法验证。

**5.2 `Snapshot::DefaultSnapshotBlob` 的两种实现（本文都覆盖，但不判断默认用哪个）**

[`src/snapshot/snapshot-external.cc:56`](../../../v8/src/snapshot/snapshot-external.cc#L56) 返回外部 `external_startup_blob`（配 `V8_USE_EXTERNAL_STARTUP_DATA`）；
[`src/snapshot/snapshot-empty.cc:24`](../../../v8/src/snapshot/snapshot-empty.cc#L24) 直接 `return nullptr`（配 mksnapshot，文件头注释说明"These are meant for
use with snapshot-external.cc"）。两者在 `BUILD.gn` 里分属不同目标（`snapshot-external.cc` @ :3825，
`snapshot-empty.cc` @ :8640）。**不判断**默认 d8 用哪个，见 open_questions。

**5.3 Platform 的两种实现（本文只覆盖 default，不覆盖 single-threaded 的差异）**

`NewDefaultPlatform` @ [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49)（线程池版）与
`NewSingleThreadedDefaultPlatform` @ [`src/libplatform/default-platform.cc:67`](../../../v8/src/libplatform/default-platform.cc#L67)（`thread_pool_size = 0`）。
d8 在 [`src/d8/d8.cc:8770`](../../../v8/src/d8/d8.cc#L8770) 按 `i::v8_flags.single_threaded` 二选一。**不覆盖**：`--single-threaded` 下
后台编译/并发 GC 的实际退化行为（需运行期观测）。

**5.4 Context 的两条创建路（本文都覆盖）**

快照路：`Snapshot::NewContextFromSnapshot` @ [`src/snapshot/snapshot.cc:207`](../../../v8/src/snapshot/snapshot.cc#L207)（Genesis 内 @
[`src/init/bootstrapper.cc:6913`](../../../v8/src/init/bootstrapper.cc#L6913)）；现场路：`CreateRoots` @ :6948 起的一整串。两条路由
`isolate->initialized_from_snapshot()` @ [`src/init/bootstrapper.cc:6911`](../../../v8/src/init/bootstrapper.cc#L6911) 分派。这与 `Isolate::Init` 里的
`create_heap_objects` @ [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158) 是**两个独立的分叉**：Isolate 级（堆内容）与
Context 级（全局对象）各判一次，边界由 `initialized_from_snapshot_` @ [`src/execution/isolate.cc:6575`](../../../v8/src/execution/isolate.cc#L6575)
连接。

**5.5 d8 的四条 Isolate 创建路径（本文全列出，已在 3.10 展开）**

[`src/d8/d8.cc:6817`](../../../v8/src/d8/d8.cc#L6817)（`--isolate`）/ `:7150`（Worker）/ `:8912`（主）/ `:9047`（`--cache=code` 临时）。
**不覆盖**：`--shared-heap` 下 IsolateGroup 的 shared space isolate 选择逻辑
（`IsolateGroup::AddIsolate` @ [`src/init/isolate-group.cc:368`](../../../v8/src/init/isolate-group.cc#L368) 内的 `init_shared_space_isolate`），
那属于 FLOW-09 的堆共享话题。

**5.6 明确不覆盖的三块**

- builtins 的四种生成方式（Torque / `TF_BUILTIN` / C++ `BUILTIN` / 平台汇编）：归 FLOW-03，本文只用
  `SetupBuiltins` 一个开关点。
- snapshot 的序列化格式与 bytecode：归 FLOW-13，本文只用 `Snapshot::Initialize` 与
  `NewContextFromSnapshot` 两个消费端符号。
- 指针压缩与沙箱的间接寻址细节：归 FLOW-08，本文只讲"沙箱在 Isolate 之前建"这一顺序事实。

## 6. 与其他流程的衔接

只用契约冻结的 5 个 anchor_id：

**`H-BOOT-TO-EXEC`（02 → 04）**
- from：`Context::New` @ [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) 返回后，d8 在 `Shell::ExecuteSource` @ [`src/d8/d8.cc:1214`](../../../v8/src/d8/d8.cc#L1214)
  里 `Context::Scope` + `CompileSource<Script>`。
- to：`ScriptCompiler::Compile` @ [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)（实测行号一致）；
  其内部经 `CompileUnboundInternal` @ [`src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629)。最终执行入口为
  `Script::Run` @ [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)。

**`H-BOOT-TO-BUILTINS`（02 → 03）**
- from：`Isolate::Init` 用 `create_heap_objects` @ [`src/execution/isolate.cc:6158`](../../../v8/src/execution/isolate.cc#L6158) 决定
  "现场编译"（:6483）还是"复用快照"（:6496）。
- to：`SetupIsolateDelegate::SetupBuiltins` @ [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23)（实测一致）；
  现场臂继续到 `SetupBuiltinsInternal` @ [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470)，
  完成点是 `Builtins::InitializeIsolateDataTables` @ [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448)。

**`H-BOOT-TO-HEAP`（02 → 09）**
- from：`Heap::SetUp` @ [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) 在 `Isolate::Init` 的 :6275 被调用；完成后
  `collection_barrier_` / `Sweeper` / `MarkCompactCollector` / `ConcurrentMarking` 等 GC 子系统才存在。
- to：`Heap::SetUp` @ [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276)（实测一致）。

**`H-BOOT-TO-SANDBOX`（02 → 08）**
- from：`V8::Initialize` @ [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) 内部由 `Sandbox::InitializeDefaultOncePerProcess` @ [`src/init/v8.cc:257`](../../../v8/src/init/v8.cc#L257) 执行，
  `Sandbox::InitializeDefaultOncePerProcess` @ [`src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)，**早于**任何
  `Isolate::New`（Isolate 需要沙箱基址）。
- to：`Sandbox::Initialize` @ [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)（实测一致）；常量表入口为
  `Sandbox::InitializeConstants` @ [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608)。

**`H-ISOLATE-TO-API`（02 → 14）**
- from：`v8::Isolate::New` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) 是嵌入方唯一入口，行为 =
  `Allocate`（:10191）+ `Initialize`（:10212）。
- to：`Isolate::New` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)（实测一致）。

**契约行号核对结论**：5 个 handoff 的 `to` 行号与 `_seed-anchors.md` 完全一致，**无偏移**。
唯一的契约描述偏差是提示词里"d8 有两处 `Isolate::New`"实为 4 处，见 open_questions 第 4 条。

## 7. open_questions

1. **默认构建用哪条 `SetupIsolateDelegate`**：[`BUILD.gn:3779`](../../../v8/BUILD.gn#L3779)（`v8_snapshot` → deserialize 版）与
   [`BUILD.gn:4017`](../../../v8/BUILD.gn#L4017)（`v8_init` → full 版）同时存在，本树无 `out/`、无法跑 gn/ninja，因此无法确认
   默认 d8 链接的是哪一个。这直接决定"d8 启动时是否有 builtins 编译"，本文只按代码路径并列描述。
2. **默认 d8 是否有外部 snapshot blob**：`Snapshot::DefaultSnapshotBlob` 有两个实现
   （[`snapshot-external.cc:56`](../../../v8/src/snapshot/snapshot-external.cc#L56) / [`snapshot-empty.cc:24`](../../../v8/src/snapshot/snapshot-empty.cc#L24)），取决于 `v8_use_external_startup_data` 与
   `V8_USE_EXTERNAL_STARTUP_DATA`；本树无法确定，因此"`d8 -e '1+1'` 启动时走 :6483 还是 :6496"无法断言。
3. **`Isolate::Init` 内部隐含假设**：`create_heap_objects` 一变量控制 9 处二选一，代码中未见针对
   "三条路径（全有快照 / 全无快照 / 混用）"的显式断言以外的保护；`DCHECK_EQ` @ :6160-6161 只保证
   三者同有同无，未验证是否存在只在其中一条路径成立的隐含假设。需运行期（`--stress-snapshot` 或
   mksnapshot）才能确认。
4. **契约描述与实测条数不符**：任务块称 d8 有"两处 `Isolate::New`（:6817 与 :8912）"，实测 4 处
   （[`src/d8/d8.cc:6817`](../../../v8/src/d8/d8.cc#L6817)、`:7150`、`:8912`、`:9047`）。两个给定行号本身正确，只是漏了 Worker 与
   `--cache=code` 两条。本文已在 3.10 补全，未修改契约文件。
5. **沙箱宏是否默认开启**：`Sandbox::InitializeDefaultOncePerProcess` 的调用点在
   `#ifdef V8_ENABLE_SANDBOX` 内（[`src/init/v8.cc:255`](../../../v8/src/init/v8.cc#L255) 起），本树无法确认该宏在默认构建的取值，
   因此"进程级沙箱一定先于 Isolate"这句话在无沙箱构建下退化为"无此步"。
6. **`--shared-heap` 行为**：`IsolateGroup::AddIsolate` @ [`src/init/isolate-group.cc:368`](../../../v8/src/init/isolate-group.cc#L368) 内的
   `init_shared_space_isolate` 与 `owns_shareable_data_` 逻辑未在本树运行验证；本文只在 3.3 / 3.10
   提到"共享 cage / CodeRange"，未涉及共享 JS 堆的实际语义。
7. **`Genesis` 尾段未逐行核对**：`InitializeExperimentalGlobal` 之后到 `result_ = native_context()` @
   [`src/init/bootstrapper.cc:7009`](../../../v8/src/init/bootstrapper.cc#L7009) 之间还有 `set_allow_code_gen_from_strings`、`InstallDebugBreakTrampoline`
   等步骤，本文只列了主干，未逐条验证每步的前置条件。
8. **`profile_deserialization` 输出**：[`src/execution/isolate.cc:6166`](../../../v8/src/execution/isolate.cc#L6166) 与 :6586 的计时分支会打印
   `[Initializing isolate from scratch took %0.3f ms]`，本文无法产生任何真实数值，也不给任何启动耗时数字。
9. **`Shell::SetOptions` 对 `--isolate` 的计数上限**：`options.num_isolates++` @ [`src/d8/d8.cc:7875`](../../../v8/src/d8/d8.cc#L7875)
   无上限检查（只在 `bundle_reprl` 时报错），未验证极端参数下的行为。
10. **`v8_monolith` 与 `d8` 的依赖组合**：`BUILD.gn` 中 `v8_base` 是 `group` @ :7581，
    `v8` 在 `is_component_build` 下是 `v8_component` @ :9041、否则是 `group` @ :9126；本文只引用，
    未验证实际构建产物形态。
11. **`Assembler::QuietNaN` 在 x64 的实现位置**：`Assembler::QuietNaN` @ [`src/codegen/assembler.h:388`](../../../v8/src/codegen/assembler.h#L388) 是空实现
    `static void QuietNaN(Tagged<HeapObject> nan) {}`，注释为"Used by mksnapshot for cross-snapshotting"；
    本树 `src/codegen/x64/` 下未 `grep` 到 `QuietNaN` 覆盖，因此 x64 上该调用的实际效果无法只凭
    基类声明判定。[`src/execution/isolate.cc:6559`](../../../v8/src/execution/isolate.cc#L6559) 的调用点本身是实测的。
