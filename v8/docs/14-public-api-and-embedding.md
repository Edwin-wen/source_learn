---
doc_id: FLOW-14
title: 公共 API 与嵌入：include/ 契约面 → src/api/ 桥接层
owner: flow-embedding
status: done
confidence: medium            # §3.5 的“内部符号不承诺 ABI”属推断（docs/api.md 无 ABI 原文），见 open_questions 第 5 条
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "include/（112 个 .h / 33,741 行：顶层 66 / cppgc 28 / cppgc/internal 15 / libplatform 3；v8.h 聚合头只拉 39 个）"
  - "src/api/（api.cc 12,715 行、api.h 382、api-inl.h 509、api-arguments{,-inl}.h、api-natives.cc 751 —— 总计 15,500 行）"
  - "src/libplatform/（default-platform.cc、worker-thread.cc、task-queue、tracing）"
  - "src/handles/（handles.h、handles-inl.h、global-handles、traced-handles）"
  - "src/init/v8.cc（V8::InitializePlatform / Initialize / Dispose / DisposePlatform 的内部实现）"
  - "include/v8-version.h（16.1.0）、docs/api.md、docs/embed.md、docs/version-numbers.md、include/APIDesign.md"
  - "include/v8-fast-api-calls.h（798 行，高性能嵌入路径）"
  - "include/cppgc/ 与 include/v8-cppgc.h（只读代码，不验证运行时行为）"
scope_out:
  - "V8 内部实现细节（各流程已覆盖）：本文只在'公共 API 落到哪个内部符号'这一点上引用它们"
  - "Node.js / Chromium 对 API 的具体使用方式（docs/node-integration.md 只讲 CI 流程，不在本文展开）"
  - "ABI 兼容性工程与二进制接口布局（本树无 out/，无法生成或检查符号表）"
  - "cppgc/Oilpan 的标记-清扫算法本体（归 FLOW-09）"
entry_anchor: "Isolate::New @ src/api/api.cc:10305"
exit_anchor:  "Script::Run @ src/api/api.cc:1997"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-ISOLATE-TO-API"
    from: "FLOW-02 走到 V8::Initialize / Isolate 建立完成"
    to:   "Isolate::New @ src/api/api.cc:10305"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8 可执行文件，gn/ninja/gm.py/run-tests.py 一律未运行）"
  - "无法验证 ABI：本文关于'不承诺 ABI'的结论来自 include/ 未导出 V8_EXPORT_PRIVATE、以及 docs/api.md 只承诺源码级兼容，未做任何符号表或链接实测"
  - "无法验证 fast API calls 的实际加速效果；include/v8-fast-api-calls.h 的文档注释自述 experimental，本文只按声明与内部消费者描述，不给任何性能数字"
  - "cppgc 部分本树只读到头文件与 src/heap/cppgc-internal/、src/heap/cppgc-js/ 的实现；Oilpan 的独立构建（cppgc_is_standalone）与 Chromium 侧用法无法在本树验证"
  - "无法确认默认构建是否链接 v8_monolith、是否开启 V8_ENABLE_DIRECT_HANDLE / V8_ENABLE_CHECKS（这两者改变 include/ 中 Local 与 HandleScope 的内联实现分支）"
open_questions:
  - "include/v8-fast-api-calls.h:37 的文档注释提到 CFunction::MakeWithFallbackSupport，但全树只此一处命中（1 次），include/ 与 src/ 均无该符号定义；FastApiCallbackOptions（include/v8-fast-api-calls.h:461）也没有 fallback 字段（实测只有 isolate、data、DataV2）。注释描述的 fallback 机制在本 rev 上找不到落点，疑为注释陈旧或机制已迁移，见 §3.6 与 §7"
  - "include/v8-local-handle.h:109 的 HandleScope 与 src/handles/handles.h:264 的 i::HandleScope 是两套并存实现（同名不同命名空间）；同一个 HandleScope::HandleScope 在 include/v8-local-handle.h:178 与 src/handles/handles-inl.h:173 各有一份函数体，靠编译期选择用哪份。本树无法通过构建确认 embedder 侧编译时实际实例化的是哪一份"
  - "同文件 include/v8-local-handle.h:242 与 :281 的 LocalBase 有两个定义，由 V8_ENABLE_DIRECT_HANDLE 选择继承 DirectHandleBase 还是 IndirectHandleBase；本树无法确认该宏在默认构建下的取值"
  - "docs/embed.md:29 自称 'last been tested with V8 v13.1'，而本树是 16.1.0，文档与代码相差 3 个 minor；该文档的示例（samples/hello-world.cc）未被构建验证"
  - "docs/embed.md:101 称 handle stack 不是 C++ call stack、HandleScope 只能栈分配；代码上 src/handles/handles.h:264 的 i::HandleScope 把 operator new 声明为 private 来禁止堆分配（include/v8-local-handle.h:155-161 同），方向一致，但'handle stack 位于何处'取决于 Isolate 的 HandleScopeData 布局，本树无法运行期核对"
  - "V8_ENABLE_CHECKS 缺失时 HandleScope 的 DoInitializeAsserts / AssertScopeLevelsMatch / DoCloseScopeAsserts 全部被 #ifdef 掉（include/v8-local-handle.h:143-151），本树无法确认默认构建是否开启该宏，因此'句柄泄漏检测'是否生效无法断言"
  - "include/ 实测 33,741 行 / 112 个 .h，与 §0 前缀给定的 33,948 行差 207 行；本文以自己实测为准，见 §7 第 4 条"
  - "cppgc 的 stand-alone 构建（cppgc_is_standalone）、v8_monolith 依赖是否充分、snapshot/ICU 数据文件需求，均需 out/ 产物才能确认，见 §7 第 8、9 条"
  - "include/v8-local-handle.h 里 private operator new 的 4 个声明与注释混排，精确单行行号未逐条列出，见 §7 第 11 条"
  - "docs/api.md 仅 39 行且细节外链 crsrc.org / v8.dev；契约禁止引用外部网页，本文只覆盖本树可读的 39 行，见 §7 第 12 条"
  - "Isolate::Allocate（src/api/api.cc:10196）/ Isolate::Initialize（:10212）在 include/ 里没有对应声明，是“公开 API 的骨架但自身不公开”；docs/api.md 对此分层无明文，见 §7 第 10 条"
  - "docs/api.md 通篇未出现 'ABI' 字样（全文检索 0 命中），'内部符号不承诺 ABI' 这一提法在本树文档里没有直接原文；本文只能从 V8_EXPORT_PRIVATE 的可见性语义 + include/ 零使用这一事实推断，已在 §3.5 标注为推断"
---

# FLOW-14 公共 API 与嵌入：include/ 契约面 → src/api/ 桥接层

## 1. 一句话总览

嵌入者从 `include/v8-initialization.h` 的 `V8::InitializePlatform` / `V8::Initialize` 进入，建立进程级平台与 V8 全局状态；再用 `include/v8-isolate.h` 的 `Isolate::New` 拿到 `Isolate`（落在 [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)，转发到 `i::Isolate::Allocate`/`Initialize`）；之后每次操作都在 `HandleScope` 的栈式句柄区里进行，`Context::New`（[`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)）经 `NewContext` 走到 `Bootstrapper::CreateEnvironment` 造出 `NativeContext`；`ScriptCompiler::Compile`（[`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)）先 `CompileUnboundInternal`（`:2629`）落到 `i::Compiler::GetSharedFunctionInfoForScript`，`Script::Run`（`:1997`）再经 `i::Execution::CallScript` 进入执行层。

层次上跨了**三层**：`include/`（纯声明 + 内联，`.h` 里不含 V8 内部符号）→ `src/api/`（把 `v8::X` 翻译成 `i::X` 的唯一桥接层）→ `src/` 内部各子系统（init / execution / codegen / handles / heap）。公共 API 的全部价值就在于**它是这三个层里唯一承诺源码级稳定的那一层**：`include/` 里 `V8_EXPORT_PRIVATE` 命中 **0** 次，而 `src/` 里有 2,864 次——这条分界线就是"稳定面 / 内部面"的机械判据。

## 2. 时序图

### 2.1 最小嵌入程序的符号级序列（不含任何 C++ 代码）

```mermaid
sequenceDiagram
    autonumber
    participant E as "嵌入者 C++"
    participant INC as "include/ (声明+内联)"
    participant API as "src/api/api.cc (桥接)"
    participant INIT as "src/init/v8.cc (全局状态)"
    participant EXEC as "src/ 内部 (execution/handles/codegen)"

    E->>INC: V8::InitializePlatform(Platform*)
    INC-->>API: v8::V8::InitializePlatform @ src/api/api.cc:6425
    API->>INIT: i::V8::InitializePlatform @ src/init/v8.cc:116
    Note over INIT: CHECK(!platform_) + TracingCategoryObserver::SetUp + CppHeap::InitializeOncePerProcess

    E->>INC: V8::Initialize()
    INC-->>API: 内联展开为 V8::Initialize(build_config) @ include/v8-initialization.h:125
    API->>API: v8::V8::Initialize(int) @ src/api/api.cc:6431
    Note over API: 逐项比对 embedder/V8 构建配置（pointer compression / smi / sandbox / checks / la57），不一致即 FATAL
    API->>INIT: i::V8::Initialize @ src/init/v8.cc:201
    Note over INIT: CHECK(platform_) + Sandbox::InitializeDefaultOncePerProcess + IsolateGroup/Isolate::InitializeOncePerProcess

    E->>INC: Isolate::New(CreateParams)
    INC-->>API: Isolate::New @ src/api/api.cc:10305
    API->>API: Isolate::New(group, params) @ src/api/api.cc:10309
    API->>API: Isolate::Allocate(group) @ src/api/api.cc:10196
    API->>EXEC: i::Isolate::New(isolate_group) @ src/execution/isolate.cc:4714
    API->>API: Isolate::Initialize(v8_isolate, params) @ src/api/api.cc:10212
    Note over API: 末尾强制要求 foreground task runner 打开 NonNestableTasks（否则 FATAL）

    E->>INC: Isolate::Scope + HandleScope(Isolate*)
    INC-->>EXEC: HandleScope::HandleScope @ src/handles/handles-inl.h:173
    Note over EXEC: 保存 data->next / data->limit，data->level++（O(1)）

    E->>INC: Context::New(isolate, ...)
    INC-->>API: v8::Context::New @ src/api/api.cc:6868
    API->>API: NewContext(...) @ src/api/api.cc:6844
    API->>EXEC: CreateEnvironment<NativeContext> → Bootstrapper::CreateEnvironment @ src/init/bootstrapper.cc:353

    E->>INC: ScriptCompiler::Compile(context, Source*)
    INC-->>API: ScriptCompiler::Compile @ src/api/api.cc:2701
    API->>API: CompileUnboundInternal @ src/api/api.cc:2629
    API->>EXEC: Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439
    API->>API: UnboundScript::BindToCurrentContext @ src/api/api.cc:1888

    E->>INC: Script::Run(context)
    INC-->>API: Script::Run @ src/api/api.cc:1997
    API->>EXEC: Execution::CallScript @ src/execution/execution.cc:599

    E->>INC: HandleScope::~HandleScope / Isolate::Scope::~Scope
    INC-->>EXEC: HandleScope::~HandleScope @ src/handles/handles-inl.h:195
    E->>INC: Isolate::Dispose() / V8::Dispose() / V8::DisposePlatform()
    INC-->>API: Isolate::Dispose @ src/api/api.cc:10316
    API->>INIT: V8::Dispose @ src/init/v8.cc:308 / V8::DisposePlatform @ src/init/v8.cc:328
```

### 2.2 双向对照表：每一步的 include/ 声明 ↔ src/api/ 实现（**硬要求**）

**第 1 步：`V8::InitializePlatform`**

- include 侧：[`V8::InitializePlatform @ include/v8-initialization.h:224`](../../../v8/include/v8-initialization.h#L224)
- src/api 侧：[`v8::V8::InitializePlatform @ src/api/api.cc:6425`](../../../v8/src/api/api.cc#L6425)
- 内部实现：[`V8::InitializePlatform @ src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116)

**第 2 步：`V8::Initialize`**

- include 侧：[`V8::Initialize @ include/v8-initialization.h:125`](../../../v8/include/v8-initialization.h#L125)（`V8_INLINE`，负责打包 6 个构建开关并转调私有重载）
- include 侧私有重载：[`Initialize @ include/v8-initialization.h:413`](../../../v8/include/v8-initialization.h#L413)
- src/api 侧：[`v8::V8::Initialize(const int build_config) @ src/api/api.cc:6431`](../../../v8/src/api/api.cc#L6431)
- 内部实现：[`V8::Initialize @ src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201)

**第 3 步：`Isolate::New`**

- include 侧：[`Isolate::New(const CreateParams&) @ include/v8-isolate.h:755`](../../../v8/include/v8-isolate.h#L755)（另有 IsolateGroup 重载在同文件 `:756`）
- src/api 侧：[`Isolate::New @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) → `Isolate::New` 的 group 重载 [`@ src/api/api.cc:10309`](../../../v8/src/api/api.cc#L10309)
- 内部实现第一步：[`Isolate::Allocate(const IsolateGroup&) @ src/api/api.cc:10196`](../../../v8/src/api/api.cc#L10196) → [`i::Isolate::New @ src/execution/isolate.cc:4714`](../../../v8/src/execution/isolate.cc#L4714)
- 内部实现第二步：[`Isolate::Initialize @ src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212)

**第 4 步：`HandleScope` 构造**

- include 侧类：[`HandleScope @ include/v8-local-handle.h:109`](../../../v8/include/v8-local-handle.h#L109)
- include 侧构造函数声明：[`HandleScope @ include/v8-local-handle.h:111`](../../../v8/include/v8-local-handle.h#L111)；函数体 [`HandleScope::HandleScope @ include/v8-local-handle.h:178`](../../../v8/include/v8-local-handle.h#L178)
- include 侧分配点：[`HandleScope::CreateHandle @ include/v8-local-handle.h:217`](../../../v8/include/v8-local-handle.h#L217)
- src 侧（`i::` 命名空间）：[`HandleScope::HandleScope @ src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173)
- src 侧扩容：[`HandleScope::Extend @ src/handles/handles.cc:185`](../../../v8/src/handles/handles.cc#L185)

**第 5 步：`Context::New`**

- include 侧类：[`Context @ include/v8-context.h:55`](../../../v8/include/v8-context.h#L55)
- include 侧声明：[`Context::New @ include/v8-context.h:122`](../../../v8/include/v8-context.h#L122)
- src/api 侧：[`v8::Context::New @ src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)
- src/api 侧汇合点：[`NewContext @ src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844)
- 内部实现：[`Bootstrapper::CreateEnvironment @ src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353)

**第 6 步：`ScriptCompiler::Compile`**

- include 侧类：[`ScriptCompiler @ include/v8-script.h:486`](../../../v8/include/v8-script.h#L486)
- include 侧 `Source`：[`Source @ include/v8-script.h:576`](../../../v8/include/v8-script.h#L576)
- include 侧声明：[`ScriptCompiler::Compile @ include/v8-script.h:890`](../../../v8/include/v8-script.h#L890)
- src/api 侧：[`ScriptCompiler::Compile @ src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)
- src/api 侧核心：[`ScriptCompiler::CompileUnboundInternal @ src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629)
- 内部实现：[`Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439)
- 绑定上下文：[`UnboundScript::BindToCurrentContext @ src/api/api.cc:1888`](../../../v8/src/api/api.cc#L1888)

**第 7 步：`Script::Run`**

- include 侧类：[`Script @ include/v8-script.h:432`](../../../v8/include/v8-script.h#L432)
- include 侧声明：[`Script::Run @ include/v8-script.h:446`](../../../v8/include/v8-script.h#L446)（单参）与同文件 `:447`（带 host_defined_options）
- src/api 侧：[`Script::Run @ src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)（单参转发）→ 双参实现 [`@ src/api/api.cc:2001`](../../../v8/src/api/api.cc#L2001)
- 内部实现：[`Execution::CallScript @ src/execution/execution.cc:599`](../../../v8/src/execution/execution.cc#L599)

**第 8 步：清理（Isolate）**

- include 侧：[`Isolate::Dispose @ include/v8-isolate.h:937`](../../../v8/include/v8-isolate.h#L937)
- src/api 侧：[`Isolate::Dispose @ src/api/api.cc:10316`](../../../v8/src/api/api.cc#L10316)（先 `ApiCheck(!IsInUse())`，再 `i::Isolate::Delete`）

**第 9 步：清理（V8 全局）**

- include 侧 `V8::Dispose`：[`Dispose @ include/v8-initialization.h:176`](../../../v8/include/v8-initialization.h#L176)
- include 侧 `V8::DisposePlatform`：[`DisposePlatform @ include/v8-initialization.h:230`](../../../v8/include/v8-initialization.h#L230)
- src/api 侧：[`v8::V8::Dispose @ src/api/api.cc:6592`](../../../v8/src/api/api.cc#L6592) → [`v8::V8::DisposePlatform @ src/api/api.cc:6429`](../../../v8/src/api/api.cc#L6429)
- 内部实现：[`V8::Dispose @ src/init/v8.cc:308`](../../../v8/src/init/v8.cc#L308)；[`V8::DisposePlatform @ src/init/v8.cc:328`](../../../v8/src/init/v8.cc#L328)

配套（不属于 8 步主链，但缺了它 `Context::New` 之后的 JS 调用会落到错误的上下文）：

- `Isolate::Scope`：[`class Scope @ include/v8-isolate.h:385`](../../../v8/include/v8-isolate.h#L385)（内联，构造调 `v8_isolate_->Enter()`，即 [`Isolate::Enter @ include/v8-isolate.h:922`](../../../v8/include/v8-isolate.h#L922) / 实现 [`Isolate::Enter @ src/api/api.cc:10350`](../../../v8/src/api/api.cc#L10350)）。
- `Context::Scope`：[`class Scope @ include/v8-context.h:410`](../../../v8/include/v8-context.h#L410)（内联，构造调 `context_->Enter()`）。
- `TryCatch`：[`TryCatch::TryCatch(Isolate*) @ include/v8-exception.h:145`](../../../v8/include/v8-exception.h#L145)；[`class TryCatch @ include/v8-exception.h:138`](../../../v8/include/v8-exception.h#L138)；实现 [`v8::TryCatch::TryCatch @ src/api/api.cc:3007`](../../../v8/src/api/api.cc#L3007)。

> **为什么 `V8::Initialize` 有两层**：[`include/v8-initialization.h:125`](../../../v8/include/v8-initialization.h#L125) 的 `V8_INLINE static bool Initialize()` 只做一件事——把编译器侧探测到的 6 个构建开关打包成 `kBuildConfiguration` 位图（PointerCompression / Smi31 / Sandbox / TargetOsIsAndroid / EnableChecks / SupportLa57），再调私有 [`static bool Initialize(int build_config) @ include/v8-initialization.h:413`](../../../v8/include/v8-initialization.h#L413)。真正的比对在 [`src/api/api.cc:6431`](../../../v8/src/api/api.cc#L6431) 起：任何一项与 V8 自身编译结果不一致就 `FATAL("Embedder-vs-V8 build configuration mismatch...")`（例如 `V8_ENABLE_CHECKS` 的比对在 [`src/api/api.cc:6480`](../../../v8/src/api/api.cc#L6480)）。这是"头文件里的 inline 函数决定 ABI 形状"的典型例子，也是 §5 里"为什么头文件不能随便改"的根因。

## 3. 分阶段正文

### 3.1 阶段 A：`include/` 的分层——112 个头怎么切

**做什么**：`include/` 一共 112 个 `.h`、33,741 行（顶层 66 个 26,025 行；`cppgc/` 28 个；`cppgc/internal/` 15 个；`libplatform/` 3 个）。它不是平铺的头文件堆，而是一个**有明确入口与明确进阶区**的契约面：聚合头 `include/v8.h`（88 行）只 `#include` 39 个 `v8-*.h`，其余 25 个顶层头必须由嵌入者显式包含。

- 关键锚点：
  - [`V8::InitializePlatform @ include/v8-initialization.h:224`](../../../v8/include/v8-initialization.h#L224) — 平台注入点
  - [`class V8_EXPORT Isolate @ include/v8-isolate.h:299`](../../../v8/include/v8-isolate.h#L299) — VM 实例
  - [`class V8_EXPORT Context @ include/v8-context.h:55`](../../../v8/include/v8-context.h#L55) — 执行环境
  - [`class V8_EXPORT Script @ include/v8-script.h:432`](../../../v8/include/v8-script.h#L432)、[`class V8_EXPORT ScriptCompiler @ include/v8-script.h:486`](../../../v8/include/v8-script.h#L486) — 编译面
  - [`class V8_EXPORT Object @ include/v8-object.h:269`](../../../v8/include/v8-object.h#L269)、[`class V8_EXPORT Value @ include/v8-value.h:32`](../../../v8/include/v8-value.h#L32)、[`class V8_EXPORT Data @ include/v8-data.h:18`](../../../v8/include/v8-data.h#L18) — 值体系根
  - [`class Platform @ include/v8-platform.h:1287`](../../../v8/include/v8-platform.h#L1287) — 抽象平台（1,625 行；`class Platform` 体内 21 个 `virtual`，其中 8 个纯虚）
  - [`class V8_EXPORT FunctionTemplate @ include/v8-template.h:527`](../../../v8/include/v8-template.h#L527) — 把 C++ 暴露给 JS
  - [`class V8_EXPORT ArrayBuffer::Allocator @ include/v8-array-buffer.h:261`](../../../v8/include/v8-array-buffer.h#L261) — 唯一必须由嵌入者提供的内存接口
  - `include/v8.h` 聚合头：[`v8.h @ include/v8.h:1`](../../../v8/include/v8.h#L1)

  分层结果（按"嵌入者是否需要"切）：

  | 层 | 头文件 | 判据 |
  |---|--------|------|
  | **核心稳定面**（v8.h 已聚合，只做"跑脚本"就必须会） | `v8-initialization.h`、`v8-isolate.h`、`v8-context.h`、`v8-script.h`、`v8-value.h`、`v8-object.h`、`v8-primitive.h`、`v8-template.h`、`v8-function.h`、`v8-local-handle.h`、`v8-persistent-handle.h`、`v8-maybe.h`、`v8-exception.h`、`v8-message.h`、`v8-array-buffer.h` | 被 `include/v8.h` 直接拉入，且是 §2.2 八步里出现的类型 |
  | **平台面**（必须实现或接受默认实现） | `v8-platform.h`、`libplatform/libplatform.h`、`v8-callbacks.h`、`v8-source-location.h` | `include/v8.h` 不拉平台头；嵌入者要么自己实现 `Platform`，要么用 `NewDefaultPlatform`（见下表与 §3.4） |
  | **进阶面 / 可选子系统**（不进 v8.h，用到才包含） | `v8-value-serializer.h`、`v8-snapshot.h`、`v8-inspector.h`、`v8-profiler.h`、`v8-debug.h`、`v8-wasm.h`、`v8-cppgc.h`、`v8-embedder-heap.h`、`v8-traced-handle.h`、`v8-fast-api-calls.h`、`v8-util.h`、`v8-metrics.h`、`v8-sandbox.h` | 全部**不在** `include/v8.h` 的 39 条 `#include` 里（实测差集 25 个，见下） |

  进阶面的类型落点（逐个实测，便于定位）：序列化 [`ValueSerializer @ include/v8-value-serializer.h:67`](../../../v8/include/v8-value-serializer.h#L67)；快照 [`SnapshotCreator @ include/v8-snapshot.h:135`](../../../v8/include/v8-snapshot.h#L135)；inspector [`V8Inspector @ include/v8-inspector.h:392`](../../../v8/include/v8-inspector.h#L392)；cppgc 桥 [`CppHeap @ include/v8-cppgc.h:77`](../../../v8/include/v8-cppgc.h#L77)。

  | **实现细节泄漏（禁止依赖）** | `v8-internal.h`、`v8-handle-base.h`、`v8-forward.h`、`v8config.h` | `v8-internal.h` 1059 行起的注释原文即 "This class exports constants and functionality from within v8 that is necessary to implement inline functions in the v8 api. Don't depend on functions and constants defined here." |

  实测差集（`include/v8-*.h` 共 64 个，`v8.h` 聚合 39 个，差 25 个）：`v8-callbacks.h`、`v8-cppgc.h`、`v8-cpp-heap-external.h`、`v8-embedder-heap.h`、`v8-embedder-state-scope.h`、`v8-external-memory-accounter.h`、`v8-fast-api-calls.h`、`v8-forward.h`、`v8-function-callback.h`、`v8-handle-base.h`、`v8-inspector.h`、`v8-inspector-protocol.h`、`v8-metrics.h`、`v8-platform.h`、`v8-profiler.h`、`v8-sandbox.h`、`v8-source-location.h`、`v8-trace-categories.h`、`v8-unwinder-state.h`、`v8-util.h`、`v8-value-serializer-version.h`、`v8-version-string.h`、`v8-wasm-trap-handler-posix.h`、`v8-wasm-trap-handler-win.h`、`v8-weak-callback-info.h`。

**为什么这么设计**：`include/APIDesign.md` 开篇就把四个用例钉死（`include/APIDesign.md:5`）：配置并运行一个或多个 V8 实例、把类 ECMAScript 的能力暴露给嵌入者、让嵌入者用 API 对象与 ECMAScript 交互、提供调试器访问。同文件 `include/APIDesign.md:69` 补充"所有调试能力应通过 inspector 协议暴露，例外是 `v8-profiler.h` 的 profiling"。这条分工解释了为什么 `v8-inspector.h` / `v8-profiler.h` 都在 v8.h 之外——它们是**另一个产品面**，不是运行脚本的必需品。`include/APIDesign.md:15` 则解释了 `v8-platform.h` 为何独立：V8 需要 OS 级原语（线程调度、内存分配），嵌入者通过 `v8::Platform` 定义如何访问它们。

**常见误解**：以为 `#include <v8.h>` 就等于拿到了 API 全集。实测不是——`include/v8.h` 全文 88 行，其中 `#include` 共 44 条、`v8-*.h` 占 39 条，`v8-platform.h`、`v8-inspector.h`、`v8-value-serializer.h`、`v8-snapshot.h` 全都不在里面。反过来说，"不在 v8.h 里"也不等于"不稳定"——`v8-platform.h` 是纯虚接口，恰恰是稳定性要求最高的那一类（加纯虚函数会直接打断所有嵌入者，`docs/api.md:17` 明确禁止）。

### 3.2 阶段 B：`src/api/api.cc` 的角色——"唯一翻译层"的三条约定

**做什么**：`src/api/api.cc` 12,715 行，是 `v8::X` 与 `i::X` 之间唯一的落地文件。它遵守三条可机械验证的约定：

1. **每个公开方法先做 `Isolate` 转换**：`i::Isolate* i_isolate = reinterpret_cast<i::Isolate*>(this);`，因为 `v8::Isolate` 与 `i::Isolate` 在内存上是同一对象的两副面孔。
2. **每个可能抛异常的方法先压 `EnterV8Scope` / `EnterV8NoScriptScope`**：这两个 RAII 类型在 [`src/api/api-inl.h:265`](../../../v8/src/api/api-inl.h#L265) 起定义，内部持有 `HandleScope` + `CallDepthScope` + `vm_state`，并用 `EscapableHandleScope` 把结果安全送出（`Escape` / `EscapeMaybe`）。
3. **每个入口做 `Utils::ApiCheck`**：[`Utils::ApiCheck @ src/api/api.h:217`](../../../v8/src/api/api.h#L217)，失败时 `ReportApiFailure` 而不是抛 C++ 异常——对应 `include/APIDesign.md:50` 的 "V8's C++ code doesn't use C++ exceptions... 所有可能抛异常的 API 用 `Maybe`/`MaybeLocal` 返回"。

三个"一个 API 调用如何落到内部符号"的实例：

- **`Isolate::New`**：[`Isolate::New(const CreateParams&) @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) 只有一行，转调 [`Isolate::New(const IsolateGroup&, ...) @ src/api/api.cc:10309`](../../../v8/src/api/api.cc#L10309)；后者两步——[`Isolate::Allocate(group) @ src/api/api.cc:10196`](../../../v8/src/api/api.cc#L10196)（转发到 [`i::Isolate::New(isolate_group) @ src/execution/isolate.cc:4714`](../../../v8/src/execution/isolate.cc#L4714)，最终 [`i::Isolate::Allocate @ src/execution/isolate.cc:4717`](../../../v8/src/execution/isolate.cc#L4717)，里面有注释 "v8::V8::Initialize() must be called before creating any isolates." 与 `DCHECK_NOT_NULL(V8::GetCurrentPlatform())`）＋ [`Isolate::Initialize @ src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212)（把 `CreateParams` 里的 array_buffer_allocator、snapshot_blob、各类回调逐一灌进 `i::Isolate`）。`Initialize` 的**最后**一段（[`src/api/api.cc:10296-10302`](../../../v8/src/api/api.cc#L10296-L10302)）强制检查 `GetForegroundTaskRunner(isolate)->NonNestableTasksEnabled()`，否则 `FATAL("...The embedder must provide one.")`——这是"不提供平台能力会怎样"的最直接答案，见 §3.4。
- **`Context::New`**：[`v8::Context::New @ src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) 把 8 个参数（含 3 个 `Deserialize*Callback`）打包成 `i::DeserializeEmbedderFieldsCallback` 后调 [`NewContext @ src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844)；`NewContext` 里先 `CHECK(IsCode(i_isolate->builtins()->code(i::Builtin::kIllegal)))` 做"isolate 已初始化"的哨兵检查，再开 `i::HandleScope scope(i_isolate)`，然后 `CreateEnvironment<NativeContext>`（模板，[`src/api/api.cc:6754`](../../../v8/src/api/api.cc#L6754) 起）→ `i_isolate->bootstrapper()->CreateEnvironment(...)`（[`src/api/api.cc:6731`](../../../v8/src/api/api.cc#L6731)，实现在 [`Bootstrapper::CreateEnvironment @ src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353)）。
- **`Script::Run`**：[`Script::Run(Local<Context>) @ src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) 直接转调双参版 `:2001`；双参版开 `EnterV8Scope<InternalEscapableScope>`（带 `RCCId::kAPI_Script_Run` 统计）、三个 timer scope，把 `this` 解释成 `i::JSFunction`、receiver 取 `i_isolate->global_proxy()`，最后 [`i::Execution::CallScript(i_isolate, fun, receiver, options) @ src/api/api.cc:2034`](../../../v8/src/api/api.cc#L2034) → [`Execution::CallScript @ src/execution/execution.cc:599`](../../../v8/src/execution/execution.cc#L599)。

**为什么这么设计**：把翻译收敛到一个文件，换来三件事：(a) `include/` 可以完全不含内部类型——实测 `include/` 里 `V8_EXPORT_PRIVATE` 命中 0 次，而 `src/` 里 2,864 次，说明"内部符号可见性"这条线被严格守在了 src 侧；(b) `enter/exit V8`（`EnterV8Scope`）与"API 调用深度"（`CallDepthScope`）可以集中维护，异常/终止/微任务检查点只在少数几个位置发生；(c) 每个 API 都能挂 `RCCId::kAPI_*` 运行时调用统计，而不污染 include。

**常见误解**：以为 `api.cc` 是"薄薄一层转发"。它其实承担了大量语义：`Isolate::Initialize` 里有将近 90 行的参数校验与回调注册（含 `#pragma clang diagnostic ignored "-Wdeprecated-declarations"` 包住已弃用的 `oom_error_callback`），`Context::New` 里要做 `kIllegal` builtin 哨兵检查，`Script::Run` 里要处理 `V8_ENABLE_ETW_STACK_WALKING` 下"JIT 代码日志可能还没 flush"的竞态。这些都不是转发能完成的。

### 3.3 阶段 C：句柄——`Local` / `Persistent` / `Eternal` / `TracedReference`

**做什么**：句柄解决的是"GC 会移动对象，而 C++ 侧持有的是稳定间接引用"。四种句柄的差别全部落在**谁负责清理**与**能否被 GC 移动后自动更新**这两点上。

- 关键锚点：
  - [`class HandleScope @ include/v8-local-handle.h:109`](../../../v8/include/v8-local-handle.h#L109)（`V8_EXPORT V8_NODISCARD`）
  - [`HandleScope::HandleScope(Isolate*) @ include/v8-local-handle.h:111`](../../../v8/include/v8-local-handle.h#L111)；函数体 [`HandleScope::HandleScope @ include/v8-local-handle.h:178`](../../../v8/include/v8-local-handle.h#L178)
  - [`HandleScope::CreateHandle @ include/v8-local-handle.h:217`](../../../v8/include/v8-local-handle.h#L217)；[`HandleScopeData @ include/v8-internal.h:950`](../../../v8/include/v8-internal.h#L950)
  - [`Internals::GetHandleScopeData @ include/v8-internal.h:1357`](../../../v8/include/v8-internal.h#L1357)
  - [`class Local @ include/v8-local-handle.h:350`](../../../v8/include/v8-local-handle.h#L350)；[`LocalBase @ include/v8-local-handle.h:242`](../../../v8/include/v8-local-handle.h#L242)（direct handle 分支）/ [`include/v8-local-handle.h:281`](../../../v8/include/v8-local-handle.h#L281)（indirect 分支）
  - [`EscapableHandleScopeBase @ include/v8-local-handle.h:804`](../../../v8/include/v8-local-handle.h#L804)
  - [`class PersistentBase @ include/v8-persistent-handle.h:93`](../../../v8/include/v8-persistent-handle.h#L93)；[`PersistentBase::Reset @ include/v8-persistent-handle.h:453`](../../../v8/include/v8-persistent-handle.h#L453)
  - [`class Persistent @ include/v8-persistent-handle.h:250`](../../../v8/include/v8-persistent-handle.h#L250)；[`class Global @ include/v8-persistent-handle.h:353`](../../../v8/include/v8-persistent-handle.h#L353)；[`Global::~Global @ include/v8-persistent-handle.h:387`](../../../v8/include/v8-persistent-handle.h#L387)
  - [`class Eternal @ include/v8-persistent-handle.h:45`](../../../v8/include/v8-persistent-handle.h#L45)；[`Eternal::Set @ include/v8-persistent-handle.h:67`](../../../v8/include/v8-persistent-handle.h#L67)
  - [`GlobalizeReference @ src/api/api.cc:695`](../../../v8/src/api/api.cc#L695)；[`DisposeGlobal @ src/api/api.cc:734`](../../../v8/src/api/api.cc#L734)；[`Eternalize @ src/api/api.cc:738`](../../../v8/src/api/api.cc#L738)
  - [`EternalHandles @ src/handles/global-handles.h:193`](../../../v8/src/handles/global-handles.h#L193)；[`EternalHandles::Create @ src/handles/global-handles.cc:1047`](../../../v8/src/handles/global-handles.cc#L1047)
  - [`class TracedReferenceBase @ include/v8-traced-handle.h:54`](../../../v8/include/v8-traced-handle.h#L54)；[`class TracedReference @ include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166)；[`TracedReferenceBase::Reset @ include/v8-traced-handle.h:314`](../../../v8/include/v8-traced-handle.h#L314)
  - [`GlobalizeTracedReference @ src/api/api.cc:634`](../../../v8/src/api/api.cc#L634)

**(1) `Local<T>` 为什么不能跨 `HandleScope`**：`Local` 本身只是一个指向 handle slot 的指针，slot 由 `HandleScope` 在**栈式 handle 区**里线性分配。构造 `HandleScope` 时把 `HandleScopeData` 的 `next`/`limit` 存进 `prev_next_`/`prev_limit_` 并把 `level++`（[`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) 起），析构时 `CloseScope` 把 `next` 换回 `prev_next_`（[`src/handles/handles-inl.h:195`](../../../v8/src/handles/handles-inl.h#L195) 起）。也就是说，内层 scope 析构后，它分配过的 slot 被**指针回退**，下一批 `Local` 会覆盖这些地址。[`include/v8-local-handle.h:104`](../../../v8/include/v8-local-handle.h#L104) 的注释把后果写得很直白：handle scope 被删后，"garbage collector will no longer track the object stored in the handle and may deallocate it. The behavior of accessing a handle for which the handle scope has been deleted is undefined."

**要点是"不能跨"不是"不能返回"**：[`EscapableHandleScopeBase @ include/v8-local-handle.h:804`](../../../v8/include/v8-local-handle.h#L804) 的 `Escape()` 会先把值复制进**外层** scope 的 slot，再回退内层——所以"从函数返回一个 `Local`"有唯一正确写法（`docs/embed.md:125` 原文：*you cannot return a local handle directly from a function that declares a handle scope*）。

顺带一个实测差异：`HandleScope` 有**两套同名实现**——[`include/v8-local-handle.h:178`](../../../v8/include/v8-local-handle.h#L178) 的 `v8::HandleScope`（实现在头文件里，因为要在 include 侧内联，用 `Internals::GetHandleScopeData` 拿到 `HandleScopeData*`）与 [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) 的 `i::HandleScope`（用 `isolate->handle_scope_data()`）。两者不是重复代码，是**两个命名空间下的两个类型**，[`include/v8-local-handle.h:109`](../../../v8/include/v8-local-handle.h#L109) 那份供嵌入者用，[`src/handles/handles.h:264`](../../../v8/src/handles/handles.h#L264) 那份供 V8 内部用。这也是为什么 `HandleScope::Extend` 在 [`src/handles/handles.cc:185`](../../../v8/src/handles/handles.cc#L185)（`i::`）与 [`src/api/api.cc:813`](../../../v8/src/api/api.cc#L813)（`v8::` 转发）各有一份。

**(2) `Persistent` 与 `Eternal` 的差别**：[`PersistentBase @ include/v8-persistent-handle.h:93`](../../../v8/include/v8-persistent-handle.h#L93) 的 slot 指向 `GlobalHandles` 里的一个 **node**（不是 handle 区），所以它跨 scope 有效、对象被 GC 移动时 node 内容会被更新。四种句柄在"谁清理 / 能否变弱 / 能否被 GC 移动后更新"三个维度上的对照：

- **`Local<T>`**：slot 存在 handle 区（`HandleScopeData` 的 `next`/`limit`）。清理者是 `HandleScope` 析构——指针回退，不是逐个释放。不能变弱。能被 GC 移动后更新（GC 遍历 handle 区）。
- **`Persistent` / `PersistentBase`**：slot 存在 `GlobalHandles` node 里，由 [`GlobalizeReference @ src/api/api.cc:695`](../../../v8/src/api/api.cc#L695) 创建。清理者是**嵌入者**，必须显式调 [`PersistentBase::Reset @ include/v8-persistent-handle.h:453`](../../../v8/include/v8-persistent-handle.h#L453)，它转调 [`DisposeGlobal @ src/api/api.cc:734`](../../../v8/src/api/api.cc#L734)。能变弱（`SetWeak`，[`include/v8-persistent-handle.h:152`](../../../v8/include/v8-persistent-handle.h#L152)）。能被 GC 移动后更新（node 内容由 GC 改写）。
- **`Global<T>`**：同 `PersistentBase` 的存储，但**析构函数自动 `Reset()`**（[`~Global @ include/v8-persistent-handle.h:387`](../../../v8/include/v8-persistent-handle.h#L387)），所以不漏。能变弱，能被 GC 更新。
- **`Eternal<T>`**：slot 在 `i::EternalHandles` 的 block 里，由 [`Eternalize @ src/api/api.cc:738`](../../../v8/src/api/api.cc#L738) → [`EternalHandles::Create @ src/handles/global-handles.cc:1047`](../../../v8/src/handles/global-handles.cc#L1047) 创建。**无人清理**，活到 isolate 结束。**不能变弱**（没有 `SetWeak`）。能被 GC 更新——[`EternalHandles::IterateAllRoots @ src/handles/global-handles.h:210`](../../../v8/src/handles/global-handles.h#L210) 把它当根遍历。

`Eternal` 的"便宜"是有明确代码依据的：它把对象放进 `EternalHandles` 的 block 并**当根处理**（`IterateAllRoots` / `IterateYoungRoots`），GC 不需要为它做 node 级的活跃性判定。[`include/v8-persistent-handle.h:57`](../../../v8/include/v8-persistent-handle.h#L57) 的类注释原文："Eternal handles are set-once handles that live for the lifetime of the isolate."，`Get()` 甚至不需要开 handle 就直接 `Local<T>::FromSlot(slot())`。`docs/embed.md:110` 的说法（"cheaper... relieves the garbage collector from determining the liveness"）与此一致。

`Persistent` 的坑在注释里也写着：[`include/v8-persistent-handle.h:223`](../../../v8/include/v8-persistent-handle.h#L223) 说明 `kResetInDestructor` "At present ... is not set, but that will change in a future"，`NonCopyablePersistentTraits::kResetInDestructor = false`（[`include/v8-persistent-handle.h:230`](../../../v8/include/v8-persistent-handle.h#L230)），而 `Persistent::~Persistent` 只在 `M::kResetInDestructor` 为真时才 `Reset()`（[`include/v8-persistent-handle.h:308`](../../../v8/include/v8-persistent-handle.h#L308)）。**所以裸 `Persistent` 默认会泄漏**，类注释也自认这一点："CAVEAT: Persistent objects do not have proper destruction behavior by default and as such will leak the object without explicit clear. Consider using `v8::Global` instead"（[`include/v8-persistent-handle.h:246-248`](../../../v8/include/v8-persistent-handle.h#L246-L248)）。

**(3) `TracedHandle` 是不是新方案**：本树**没有** `v8::TracedHandle` 这个符号——全树检索 `class TracedHandle` 命中 0。实际名字是 `TracedReference`（[`include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166)）与它的基类 [`TracedReferenceBase @ include/v8-traced-handle.h:54`](../../../v8/include/v8-traced-handle.h#L54) / [`BasicTracedReference @ include/v8-traced-handle.h:125`](../../../v8/include/v8-traced-handle.h#L125)。它是**新方案，但新在"替代 `TracedGlobal`"，不是"替代 `Persistent`"**：

- `git log -S "TracedReference" -- include/v8-traced-handle.h` 显示该头由 `d1b27019d3b [include] Split out v8.h`（2021-08-20）引入；`d3038386e88 api: Deprecate v8::TracedGlobal`（2022-02-04）的提交信息写明 "Replacement is v8::TracedReference in combination with v8::Global if a callback is really needed."
- 本 rev 上 `TracedGlobal` 已从 `include/` 彻底消失（`grep TracedGlobal include/` 0 命中），只剩 [`src/logging/runtime-call-stats.h:196`](../../../v8/src/logging/runtime-call-stats.h#L196) 的一个统计枚举 `TracedGlobal_New` 作为历史残留。
- 机制上 `TracedReference` 与 `Persistent` 的差别是**GC 可见性**：它同样指向 `GlobalHandles` node，但允许嵌入者自定义"这个引用算不算根"（`TracedReferenceHandling::kDefault` vs `kDroppable`，[`include/v8-traced-handle.h:35`](../../../v8/include/v8-traced-handle.h#L35)），配合 `v8::EmbedderRootsHandler::IsRoot()` 判定。实现落在 [`GlobalizeTracedReference @ src/api/api.cc:634`](../../../v8/src/api/api.cc#L634) → `i_isolate->traced_handles()->Create(value, slot, store_mode, reference_handling)`。
- 注意 [`include/v8-traced-handle.h:161`](../../../v8/include/v8-traced-handle.h#L161) 的注释："A traced handle **without destructor** that clears the handle. The embedder needs to ensure that the handle is not accessed once the V8 object has been reclaimed." 也就是说 `TracedReference` 的析构**不保证**清 slot（[`TracedReferenceBase::Reset @ include/v8-traced-handle.h:314`](../../../v8/include/v8-traced-handle.h#L314) 要显式调），这一点比 `Global` 更危险。

**为什么这么设计**：四种句柄对应四种"存续期语义"，用类型而不是用文档来强制：`Local` = 一个 C++ 作用域；`Persistent` = 一个显式区间（嵌入者负责）；`Global` = 一个 C++ 对象生命周期（析构负责）；`Eternal` = 整个 isolate（永不释放）；`TracedReference` = 由嵌入者的 roots handler 决定。把"谁清理"编码进类型，才能在 `include/APIDesign.md:32` 那条"想彻底释放 isolate 内存，必须先清掉所有 global handles"的前提下不出错。

**常见误解**：以为 `Eternal` 是"更快的 `Persistent`"，可以随便用。它确实更便宜（不进 weak 处理、直接当根），但代价是**永不回收**：`Eternal` 没有 `SetWeak`，对象在 isolate 存活期间一定活着。把它当作"长命缓存"用，等于把内存钉死。

### 3.4 阶段 D：平台抽象——`v8::Platform` 必须提供什么，不提供会怎样

**做什么**：[`class Platform @ include/v8-platform.h:1287`](../../../v8/include/v8-platform.h#L1287)，1,625 行。类体范围是 `:1287` 到 `:1621`，内含 21 个 `virtual` 方法，其中 **8 个是纯虚**（`= 0`，落在 `:1334`、`:1351`、`:1538`、`:1554`、`:1574`、`:1605`、`:1612`、`:1620`）。其余 13 个虚函数都带默认实现。嵌入者有两条路：自己实现，或用 [`NewDefaultPlatform @ include/libplatform/libplatform.h:44`](../../../v8/include/libplatform/libplatform.h#L44)（实现在 [`NewDefaultPlatform @ src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49)，线程池大小默认取 `NumberOfProcessors() - 1` 并夹在 `[1, kMaxThreadPoolSize]`）。

按"能力"分类（全部实测行号）：

| 能力 | 接口 | 位置 | 不提供的后果（代码依据） |
|------|------|------|--------------------------|
| **前台 task runner** | `GetForegroundTaskRunner(Isolate*, TaskPriority)` | [`include/v8-platform.h:1350`](../../../v8/include/v8-platform.h#L1350) | `Isolate::Initialize` 末尾 `FATAL("...foreground task runner does not have non-nestable tasks enabled. The embedder must provide one.")`（[`src/api/api.cc:10296-10302`](../../../v8/src/api/api.cc#L10296-L10302)）——**这是唯一一处"缺了必崩"** |
| **worker 线程数** | `NumberOfWorkerThreads()` | [`include/v8-platform.h:1334`](../../../v8/include/v8-platform.h#L1334) | 并发编译/并发标记退化；注释原文 "A return value of 0 means that there are no worker threads available. Note that a value of 0 won't prohibit V8 from posting tasks" |
| **worker 投递** | `PostTaskOnWorkerThreadImpl` | [`include/v8-platform.h:1610`](../../../v8/include/v8-platform.h#L1610) | 三个上层便利函数都收敛到这一个纯虚点，且它们全部标记了软弃用（见下表之后的说明） |
| **延迟任务** | `PostDelayedTaskOnWorkerThreadImpl` | [`include/v8-platform.h:1618`](../../../v8/include/v8-platform.h#L1618) | 定时/延迟类工作无法调度（同样是 `V8_DEPRECATE_SOON` 收敛后的唯一落点） |
| **Job（并行工作包）** | `CreateJobImpl` | [`include/v8-platform.h:1603`](../../../v8/include/v8-platform.h#L1603) | `PostJob`/`CreateJob` 无法工作；注释给出了一个"sufficient implementation"用默认 Job 的示例 |
| **idle task** | `PostIdleTask`（便利函数） | [`include/v8-platform.h:157`](../../../v8/include/v8-platform.h#L157) | 纯虚判定点是 `IdleTasksEnabled`（行号见下）；不实现则 idle-time GC 无法进行 |
| **时间源** | `MonotonicallyIncreasingTime()` | [`include/v8-platform.h:1538`](../../../v8/include/v8-platform.h#L1538) | 纯虚，必须实现；同类 `CurrentClockTimeMillis` 也是纯虚但其注释已标 deprecated（行号见下） |
| **tracing** | `GetTracingController()` | [`include/v8-platform.h:1574`](../../../v8/include/v8-platform.h#L1574) | 纯虚，注释原文 "This must be non-nullptr" |
| **page allocator** | `GetPageAllocator()` | [`include/v8-platform.h:1295`](../../../v8/include/v8-platform.h#L1295) | **返回 nullptr 是合法的**，注释原文："Returning nullptr will cause V8 to use the default page allocator" |
| **堆栈打印** | `GetStackTracePrinter()` | [`include/v8-platform.h:1569`](../../../v8/include/v8-platform.h#L1569) | 返回 nullptr 则关闭堆栈打印（`V8::InitializePlatform` 会把它塞给 `base::SetPrintStackTrace`，见 [`src/init/v8.cc:121`](../../../v8/src/init/v8.cc#L121)） |

上表中"worker 投递"一行涉及的三个便利函数及其软弃用标注位置（逐个实测）：

- `CallOnWorkerThread`：标 [`V8_DEPRECATE_SOON("Use PostTaskOnWorkerThread instead.") @ include/v8-platform.h:1358`](../../../v8/include/v8-platform.h#L1358)
- `CallBlockingTaskOnWorkerThread`：同类标注在 [`include/v8-platform.h:1371`](../../../v8/include/v8-platform.h#L1371)
- `CallLowPriorityTaskOnWorkerThread`：同类标注在 [`include/v8-platform.h:1386`](../../../v8/include/v8-platform.h#L1386)

这三个都是**非虚的公开便利函数**，真正的纯虚落点是 [`PostTaskOnWorkerThreadImpl @ include/v8-platform.h:1610`](../../../v8/include/v8-platform.h#L1610)。这正是"公开面稳定、实现点可演进"的用法：便利函数签名不动，只把实现收敛到唯一虚点。

"idle task"与"时间源"两行里被指向同文件其它位置的符号，单独列出：

- [`IdleTasksEnabled @ include/v8-platform.h:165`](../../../v8/include/v8-platform.h#L165)（纯虚，返回是否启用 idle task）
- [`IdleTask @ include/v8-platform.h:63`](../../../v8/include/v8-platform.h#L63)（idle 任务基类）
- [`CurrentClockTimeMillis @ include/v8-platform.h:1554`](../../../v8/include/v8-platform.h#L1554)（纯虚，注释已标 "This function is deprecated and will be deleted"）

[`V8::InitializePlatform @ src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) 内部做的正是"把平台接进全局状态"：`CHECK(!platform_)`（[`src/init/v8.cc:118`](../../../v8/src/init/v8.cc#L118)，只允许初始化一次）、`platform_ = platform`、`base::SetPrintStackTrace(platform_->GetStackTracePrinter())`、`TracingCategoryObserver::SetUp()`、`CppHeap::InitializeOncePerProcess()`。[`V8::Initialize @ src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) 则 `CHECK(platform_)`（[`src/init/v8.cc:203`](../../../v8/src/init/v8.cc#L203)）——**顺序被这两行 CHECK 硬约束**：先 platform 后 V8，反过来必崩。`docs/api.md` 之外的 `include/v8-initialization.h` 注释也写明 "Sets the v8::Platform to use. This should be invoked before V8 is initialized."

`NewDefaultPlatform` 本身给了一个能用的默认实现：[`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) 起，`kEnabled` 时先 `EnableInProcessStackDumping()`，算出线程池大小后构造 `DefaultPlatform`。worker 线程的循环体短得惊人——[`WorkerThread::Run @ src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22) 就是 `while (auto task = queue_->GetNext()) task->Run();`。

**为什么这么设计**：`include/APIDesign.md:15-19` 的原文说得很清楚——V8 需要 OS 级原语，"While V8 bundles a basic implementation, embedders are **highly encouraged** to implement v8::Platform themselves." 所以 `v8-platform.h` 的设计目标是"语义完整的纯虚接口 + 一个够用的默认实现"，而不是"可选钩子"。这 8 个纯虚函数里，`docs/api.md:17` 又禁止往已有类加新的纯虚函数（"do not add a new pure virtual function to an existing class. New virtual functions should have default implementation"）——这条规则的存在，正是因为 `Platform` 派生类遍布所有嵌入者。

**常见误解**：以为"不提供 Platform 就只是慢一点"。实际上 `Isolate::New` 的最后一步会直接 `FATAL`（前台 task runner 未开 non-nestable），而 `V8::Initialize` 开头就 `CHECK(platform_)`。**最小嵌入程序里 Platform 不是可选项，是前置条件。**

### 3.5 阶段 E：稳定面 vs 进阶面——判据是什么

**做什么**：这一节回答"哪些 API 属于稳定面"，并把判断依据落到可 grep 的证据上，而不是感觉。

**判据一：`docs/api.md` 的原文承诺。** 全文 39 行，关键三句：

- `docs/api.md:9`："If V8 in a Chromium canary turns out to be crashy, it gets rolled back to the V8 version of the previous canary. It is therefore important to keep V8's API compatible from one canary version to the next."——**兼容性是"canary 到 canary"级别的承诺**，不是任意跨版本。
- `docs/api.md:13`："...When changing V8's public API (**basically the files under the `include/` directory**)..."——**稳定面的定义域就是 `include/` 目录**，这是官方给的范围界定。
- `docs/api.md:17` / `:19` / `:35`：新增类型/常量/函数安全（但不得加纯虚函数）、删除或改名不安全（必须走 `V8_DEPRECATED`）、改签名不安全。
- `docs/api.md:28`："`V8_DEPRECATE_SOON` is a softer version of `V8_DEPRECATED`... **`V8_DEPRECATE_SOON` is not sufficient for removing the function.**"——两级弃用不是"两个警告级别"，而是"一个够用、一个不够用"。

**判据二：`V8_EXPORT` / `V8_EXPORT_PRIVATE` 的可见性。** 这两个宏控制"符号是否跨共享库边界可见"：

- `V8_EXPORT` 定义在 `include/v8config.h`：Windows 下 `__declspec(dllexport/dllimport)`（[`include/v8config.h:861`](../../../v8/include/v8config.h#L861) / `:863`），非 Windows 下 `__attribute__((visibility("default")))`（[`include/v8config.h:873`](../../../v8/include/v8config.h#L873)），未开共享库时为空（`:865` / `:875`）。
- `V8_EXPORT_PRIVATE` 定义在 [`src/base/macros.h:495`](../../../v8/src/base/macros.h#L495)（Windows `dllexport`）/ `:507`（Linux `visibility("default")`）/ `:499`、`:510`（空）。**注意它在 `src/` 里，不在 `include/` 里**——这本身就是一条分界线。
- 实测计数：`include/` 里 `V8_EXPORT_PRIVATE` **0 次**；`src/` 里 **2,864 次**。`include/*.h` 里 `^class V8_EXPORT` **142 次**。

这条计数的含义：**凡是被 `V8_EXPORT_PRIVATE` 标记的东西，只对 V8 自己的组件构建可见，嵌入者即使能在头文件里看到声明，也不该链接它。** `include/` 零命中意味着"include 里没有任何一个符号被标成 private"——这不是巧合，而是 `docs/api.md:13` 那句"public API 就是 include/ 下的文件"的机械体现。

**判据三：`V8_DEPRECATED` / `V8_DEPRECATE_SOON` 的分布。** 定义在 [`include/v8config.h:622`](../../../v8/include/v8config.h#L622)（`V8_DEPRECATED`，`[[deprecated(message)]]`，仅在 `V8_DEPRECATION_WARNINGS` 下生效）与 [`include/v8config.h:630`](../../../v8/include/v8config.h#L630)（`V8_DEPRECATE_SOON`，仅在 `V8_IMMINENT_DEPRECATION_WARNINGS` 下生效）。实测计数：`include/` 里 `V8_DEPRECATED(` **17 次**、`V8_DEPRECATE_SOON(` **60 次**（合计 77 处，`grep -c V8_DEPRECATE` 计 81 行含定义/注释行）。

**注意这两个宏默认是空的**：没定义 `V8_DEPRECATION_WARNINGS` 时 `V8_DEPRECATED(message)` 展开为空。也就是说**弃用警告是构建选项打开的，默认构建未必看得见**。`docs/api.md:32` 提到它们可用 GN flag 测试（`v8_deprecation_warnings` / `v8_imminent_deprecation_warnings`）。

现成的两个弃用样本：
- [`V8_DEPRECATED("Use GetImportAttributes instead") @ include/v8-script.h:173`](../../../v8/include/v8-script.h#L173) — 立即弃用（下一分支可删）
- [`V8_DEPRECATED("Use version that passes ContextDependants.") @ include/v8-isolate.h:1532`](../../../v8/include/v8-isolate.h#L1532)
- [`V8_DEPRECATE_SOON("Use ClearWeak<void>() instead.") @ include/v8-persistent-handle.h:166`](../../../v8/include/v8-persistent-handle.h#L166)
- [`V8_DEPRECATE_SOON("Use PostTaskOnWorkerThread instead.") @ include/v8-platform.h:1358`](../../../v8/include/v8-platform.h#L1358) — 注意这条打在 `CallOnWorkerThread` 上，而 `CallOnWorkerThread` 本身是**非虚的公开便利函数**，真正的纯虚点是 `PostTaskOnWorkerThreadImpl`。这是"公开面稳定、实现点可演进"的教科书用法。

**判据四：`V8_ENABLE_CHECKS` 控制什么、不控制什么。** 该宏由 GN 参数 `v8_enable_v8_checks` 生成（[`BUILD.gn:223`](../../../v8/BUILD.gn#L223) 注释 "Sets -DV8_ENABLE_CHECKS."；[`BUILD.gn:1147`](../../../v8/BUILD.gn#L1147) 在 `external_v8_defines` 列表中；[`BUILD.gn:1188`](../../../v8/BUILD.gn#L1188) 在 `v8_enable_v8_checks` 为真时把它加入 `enabled_external_v8_defines`）。**它在 `include/v8config.h` 里没有定义**（grep 0 命中），只在 `include/v8-local-handle.h`（9 处）、`include/v8-internal.h` 等处被 `#ifdef` 消费，在 `include/` 里共 137 处引用。

它控制的具体行为（以 `HandleScope` 为例）：
- `HandleScope` 多了 `scope_level_` 字段与 `DoInitializeAsserts` / `AssertScopeLevelsMatch` / `DoCloseScopeAsserts` 三个非内联断言（[`include/v8-local-handle.h:143-151`](../../../v8/include/v8-local-handle.h#L143-L151)）。
- `DoInitializeAsserts` 的实现（[`src/api/api.cc:765`](../../../v8/src/api/api.cc#L765) 起）会检查"是否在 Locker 保护下进入 V8 API"，注释原文："Without a HandleScope, an embedder can do almost nothing, so it is enough to check in this central place."
- `Local::Cast` 在 `V8_ENABLE_CHECKS` 下会做 `T::Cast(...)` 类型检查（[`include/v8-local-handle.h:250`](../../../v8/include/v8-local-handle.h#L250) 附近的 `#ifdef`）。

**关键点：`V8_ENABLE_CHECKS` 同时影响 embedder 与 V8 两侧，且不匹配就 FATAL**——[`src/api/api.cc:6474`](../../../v8/src/api/api.cc#L6474) 取 embedder 侧位，`:6480` 比对，不一致直接 `FATAL("Embedder-vs-V8 build configuration mismatch. On embedder side V8_ENABLE_CHECKS is ...")`。所以它不是"调试开关"，是**必须两侧一致的 ABI 形状参数**。

**为什么"内部符号不承诺 ABI"**：这句话在 `docs/api.md`（39 行）里**没有原文**——全文检索 "ABI" 0 命中。本文只能给出推断链（标注为推断）：

1. `docs/api.md:13` 把公共 API 定义域限定为 `include/` 下的文件；
2. `include/` 里 `V8_EXPORT_PRIVATE` 0 次、`src/` 里 2,864 次 → `src/` 的符号默认不对嵌入者可见（除非组件构建显式导出）；
3. V8 内部对象布局随版本变化（这一点由本文 scope_out 排除，不予论证）；
4. 因此"嵌入者链接内部符号"这条路径既不在文档承诺范围内，也不在可见性设计里——**这才是"不承诺 ABI"的实际含义**：承诺的是 `include/` 的**源码级**可迁移性（`docs/api.md:13` 的"embedder 应能在仍用旧版 V8 的情况下改代码"），不是二进制布局。

**稳定面 / 进阶面的最终划分**（每条给依据；`docs/api.md` 只有 39 行，引用一律给行号）：

1. **稳定面 = `include/` 全部 112 个 `.h`**，尤其 `include/v8.h` 聚合的 39 个。依据：`docs/api.md:13` 原文把公共 API 直接定义为 "basically the files under the `include/` directory"。
2. **稳定面里的"最强承诺"子集 = 纯虚接口与 `class V8_EXPORT` 类**。依据：`docs/api.md:17` 明确禁止往已有类加纯虚函数（"do not add a new pure virtual function to an existing class"），反过来说明已有的纯虚函数极难改——`v8::Platform`（[`include/v8-platform.h:1287`](../../../v8/include/v8-platform.h#L1287)）与 `ArrayBuffer::Allocator`（[`include/v8-array-buffer.h:261`](../../../v8/include/v8-array-buffer.h#L261)）属于这一类。
3. **进阶面（同在 include/，但只在特定场景用到）**：`v8-value-serializer.h`、`v8-snapshot.h`、`v8-inspector.h`、`v8-profiler.h`、`v8-cppgc.h`、`v8-embedder-heap.h`、`v8-fast-api-calls.h`、`v8-wasm.h`、`v8-sandbox.h`。依据：它们全都不在 `include/v8.h` 的 39 条 include 里（差集 25 个已实测）。
4. **实现细节（禁止依赖）**：`v8-internal.h`、`v8-handle-base.h`、`v8-forward.h`。依据：`v8-internal.h` 自述 "Don't depend on functions and constants defined here."
5. **内部面（不承诺任何兼容）**：`src/` 全部。依据：不在 `docs/api.md:13` 的定义域内，且带 2,864 处 `V8_EXPORT_PRIVATE`。

**常见误解**：以为"打了 `V8_DEPRECATED` 的函数马上就不能用了"。实际流程是 `V8_DEPRECATED` 先加标注 → 等下一个 V8 分支 → 才删（`docs/api.md:19` 的 7 步流程），而 `V8_DEPRECATE_SOON` 更软（`docs/api.md:28`："Chrome will not break with it"），**甚至不足以作为删除的前置条件**。另一个反向误解：以为 `V8_EXPORT` 就是"公开稳定"——`V8_EXPORT` 只控制符号可见性，真正的稳定承诺在 `docs/api.md` 的流程约束里，两者是正交的。

### 3.6 阶段 F：高性能嵌入路径——`include/v8-fast-api-calls.h`

**做什么**：`include/v8-fast-api-calls.h`（798 行）提供的机制是：**让嵌入者写的 C++ 函数被优化编译器直接内联调用，类型检查由编译器完成而不是嵌入者侧**。文件开头注释（[`include/v8-fast-api-calls.h:9-13`](../../../v8/include/v8-fast-api-calls.h#L9-L13)）原文："The functions are being called directly from optimized code, doing all the necessary typechecks in the compiler itself, instead of on the embedder side. Hence the 'fast' in the name."

- 关键锚点：
  - [`class V8_EXPORT CFunctionInfo @ include/v8-fast-api-calls.h:310`](../../../v8/include/v8-fast-api-calls.h#L310)；[`CFunctionInfo::ArgumentCount @ include/v8-fast-api-calls.h:330`](../../../v8/include/v8-fast-api-calls.h#L330)
  - [`class V8_EXPORT CFunction @ include/v8-fast-api-calls.h:390`](../../../v8/include/v8-fast-api-calls.h#L390)；[`CFunction::Make @ include/v8-fast-api-calls.h:411`](../../../v8/include/v8-fast-api-calls.h#L411)
  - [`struct FastApiCallbackOptions @ include/v8-fast-api-calls.h:461`](../../../v8/include/v8-fast-api-calls.h#L461)
  - [`CFunction::CFunction(const void*, const CFunctionInfo*) @ src/api/api.cc:12185`](../../../v8/src/api/api.cc#L12185)；[`CFunctionInfo::CFunctionInfo @ src/api/api.cc:12191`](../../../v8/src/api/api.cc#L12191)
  - [`class V8_EXPORT FunctionTemplate @ include/v8-template.h:527`](../../../v8/include/v8-template.h#L527)（`New` 的 `const CFunction* c_function` 形参在 [`include/v8-template.h:531`](../../../v8/include/v8-template.h#L531)；[`NewWithCFunctionOverloads @ include/v8-template.h:541`](../../../v8/include/v8-template.h#L541)）
  - [`CanOptimizeFastSignature @ src/compiler/fast-api-calls.cc:67`](../../../v8/src/compiler/fast-api-calls.cc#L67) — 编译期可优化性判定
  - [`class FastApiCallLoweringReducer @ src/compiler/turboshaft/fast-api-call-lowering-reducer.h:26`](../../../v8/src/compiler/turboshaft/fast-api-call-lowering-reducer.h#L26) — Turboshaft 侧 lowering
  - [`FunctionCallbackArguments::CallOrConstruct @ src/api/api-arguments-inl.h:157`](../../../v8/src/api/api-arguments-inl.h#L157) — 慢路径（无 fast call 时走这里）

**状态标注（必须精确）**：[`include/v8-template.h:521-525`](../../../v8/include/v8-template.h#L521-L525) 的注释原文——"The additional 'c_function' parameter refers to a fast API call, which **must not trigger GC or JavaScript execution**, or call into V8 in other ways. For more information how to define them, see `include/v8-fast-api-calls.h`. **Please note that this feature is still experimental.**" 所以：**状态 = 在 include/ 里公开可用的声明 + 官方注释自述 experimental**。它不像 `v8-inspector.h` 那样被排除在 v8.h 之外，也不在 `V8_EXPORT_PRIVATE` 列表里，但**没有任何稳定性承诺**（`docs/api.md` 未提及它）。

**限制条件（文件注释明确列出，[`include/v8-fast-api-calls.h:21-24`](../../../v8/include/v8-fast-api-calls.h#L21-L24)）**：fast call 不能分配 JS 堆、不能触发 JS 执行。这两条不是建议，而是机制前提——因为它运行在**已优化代码的中间**，此时 GC 与递归进入 JS 都会破坏栈/句柄假设。文件注释还给出了强制手段的建议（`v8::Isolate::DisallowJavascriptExecutionScope`）。

**本树发现的一处注释与代码不一致（记入 open_questions）**：

- [`include/v8-fast-api-calls.h:37`](../../../v8/include/v8-fast-api-calls.h#L37) 的注释说 fallback 用 `CFunction::MakeWithFallbackSupport` 而不是 `Make`；`:47-48` 说 "it must set `options.fallback` to true"。
- 实测：`MakeWithFallbackSupport` **全树只此一处命中**（注释本身），`include/` 与 `src/` 均无定义；[`FastApiCallbackOptions @ include/v8-fast-api-calls.h:461`](../../../v8/include/v8-fast-api-calls.h#L461) 的成员只有 `isolate`、`data`、`DataV2()` 三项，**没有 `fallback` 字段**。
- 结论：该 fallback 机制在本 rev 上找不到代码落点。按契约 §四.6（docs/src 冲突以代码为准），本文按"当前实现只支持无 fallback 的 fast call，失败必须由嵌入者自行保证不发生"来描述；注释描述的能力视为**未实现或已移除**，列入 §7。

**为什么这么设计**：普通 API 调用路径是 `FunctionCallbackArguments::CallOrConstruct`（[`src/api/api-arguments-inl.h:157`](../../../v8/src/api/api-arguments-inl.h#L157)）——要把参数逐个从 `Tagged` 转成 `Local`，再进 C++ 回调，成本与参数个数线性相关。fast call 把这一步前移到编译器：`CFunctionInfo` 在**编译期**就携带完整签名（`CTypeInfo` 数组），Turboshaft 的 `FastApiCallLoweringReducer` 直接生成带类型检查的调用序列。代价是"签名必须编译期已知"——所以 `CFunction` 必须是 `static`/`constexpr` 的，`d8` 里的用例确实都是 `static CFunction xxx = CFunction::Make(...)`（如 [`src/d8/d8-test.cc:1617`](../../../v8/src/d8/d8-test.cc#L1617) 起）。

**常见误解**：以为 `CFunction::Make` 会做运行时检查。它不做——`Make` 只是把函数指针与 `CFunctionInfo*` 打包（[`CFunction::Make @ include/v8-fast-api-calls.h:411`](../../../v8/include/v8-fast-api-calls.h#L411) → `ArgUnwrap<F*>::Make` 模板），真正的类型检查是**优化编译器看到 `CFunctionInfo` 之后生成的**。这就是为什么 [`CanOptimizeFastSignature @ src/compiler/fast-api-calls.cc:67`](../../../v8/src/compiler/fast-api-calls.cc#L67) 存在：某些签名（如 Apple arm64 上超过 8 个栈参数、未开 `V8_ENABLE_FP_PARAMS_IN_C_LINKAGE` 时的 float 返回）**不能**被优化，只能回落慢路径。

### 3.7 阶段 G：cppgc / Oilpan——只读代码，边界明确

**做什么**：`include/cppgc/`（28 个头 + `internal/` 15 个）与 `include/v8-cppgc.h` 构成 C++ GC 的公开面。**本节只陈述头文件与源码里能读到的事实，不做任何运行时断言**——这是 §0 契约要求的 `unverifiable` 边界。

- 关键锚点（全部为声明/定义位置，非行为断言）：
  - [`class V8_EXPORT Heap @ include/cppgc/heap.h:57`](../../../v8/include/cppgc/heap.h#L57)；[`Heap::Create @ include/cppgc/heap.h:195`](../../../v8/include/cppgc/heap.h#L195)
  - [`class GarbageCollected @ include/cppgc/garbage-collected.h:53`](../../../v8/include/cppgc/garbage-collected.h#L53)；[`GarbageCollectedMixin @ include/cppgc/garbage-collected.h:93`](../../../v8/include/cppgc/garbage-collected.h#L93)
  - [`class V8_TRIVIAL_ABI MemberBase @ include/cppgc/member.h:34`](../../../v8/include/cppgc/member.h#L34)
  - [`class V8_EXPORT Visitor @ include/cppgc/visitor.h:78`](../../../v8/include/cppgc/visitor.h#L78)
  - [`class V8_EXPORT CppHeap @ include/v8-cppgc.h:77`](../../../v8/include/v8-cppgc.h#L77)；[`struct V8_EXPORT CppHeapCreateParams @ include/v8-cppgc.h:41`](../../../v8/include/v8-cppgc.h#L41)
  - [`Heap::Create @ src/heap/cppgc-internal/heap.cc:38`](../../../v8/src/heap/cppgc-internal/heap.cc#L38)；[`CppHeap::Create @ src/heap/cppgc-js/cpp-heap.cc:105`](../../../v8/src/heap/cppgc-js/cpp-heap.cc#L105)

**实现位置的一处事实修正**：`include/cppgc/README.md` 把 Oilpan 描述为"can be used stand-alone"，而本树里 cppgc 的实现**不在** `third_party/`（`third_party/` 只有 19 个子目录，无 `cppgc`），而是 `src/heap/cppgc-internal/`（95 个文件）与 `src/heap/cppgc-js/`。`BUILD.gn` 里 `cppgc-internal` 出现 95 次。所以"cppgc 在 third_party"这个常见说法在本 rev 上**不成立**。

**三条独立验证途径的缺失（这就是 unverifiable 的具体内容）**：

1. **无法构建**：本树无 `build/`、`buildtools/`、`out/`，`cppgc_is_standalone`（[`BUILD.gn:1087-1093`](../../../v8/BUILD.gn#L1087-L1093)）的两个 assert 分支无法触发，独立 cppgc 库的产物无法观察。
2. **无法运行**：[`Heap::Create @ src/heap/cppgc-internal/heap.cc:38`](../../../v8/src/heap/cppgc-internal/heap.cc#L38) 需要 `std::shared_ptr<cppgc::Platform>`（注意是 `cppgc::Platform`，**不是** `v8::Platform`，见 `include/cppgc/platform.h`），本树无法验证该 platform 的默认实现行为。
3. **无法验证跨线程语义**：`include/cppgc/README.md` 的 "Threading model" 一节称 Oilpan "assumes heaps are not shared among threads"，跨线程引用靠 cross-thread roots（`include/cppgc/cross-thread-persistent.h`）。这是文档陈述，代码层可读到 `TracedReferenceHandling` 等机制，但**实际线程安全边界需运行期验证**。

**与 V8 主堆的关系（只陈述代码可见的连接点）**：`CppHeap` 是"把 cppgc 堆挂到 v8::Isolate"的桥。连接点在两处：[`Isolate::Initialize @ src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212) 里的 `i_isolate->heap()->ConfigureHeap(params.constraints, std::unique_ptr<CppHeap>(params.cpp_heap))`（[`src/api/api.cc:10260-10261`](../../../v8/src/api/api.cc#L10260-L10261) 附近），以及 [`V8::InitializePlatform @ src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) 里的 `CppHeap::InitializeOncePerProcess()`——注释明确说这一句必须发生在 platform 级，因为"this sets up some cppgc internals that are needed to allow gracefully failing during cppgc platform setup"。

**为什么这么设计**：cppgc 与 V8 主堆共享 `TracedReference`（`include/v8-traced-handle.h` 顶部就 `#include "v8-internal.h"` 并被 `v8-cppgc.h` 引用），这样 Blink 那样的嵌入者可以用**一套**根机制同时管住 JS 对象与 C++ 对象。这也是为什么 `TracedReference` 的 `TracedReferenceHandling::kDroppable` 存在——它让嵌入者能说"C++ 侧这个引用不算根"，从而让 cppgc 与 V8 GC 协同判定活跃性。

**常见误解**：以为 cppgc 是"V8 的 GC 的一个开关"。它是一套**独立的、可与 V8 主堆协作的** C++ GC：有自己的 `Heap`（[`include/cppgc/heap.h:57`](../../../v8/include/cppgc/heap.h#L57)）、自己的 `Platform`（`include/cppgc/platform.h`，与 `v8::Platform` 不同）、自己的 `Visitor` 接口（[`include/cppgc/visitor.h:78`](../../../v8/include/cppgc/visitor.h#L78)）。`CppHeap`（[`include/v8-cppgc.h:77`](../../../v8/include/v8-cppgc.h#L77)）才是二者的粘合层。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `V8::InitializePlatform` | [`include/v8-initialization.h:224`](../../../v8/include/v8-initialization.h#L224) | include 侧平台注入声明 |
| 2 | `v8::V8::InitializePlatform` | [`src/api/api.cc:6425`](../../../v8/src/api/api.cc#L6425) | 公共 API 转发到 i::V8 |
| 3 | `V8::InitializePlatform` | [`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) | 真正的全局状态建立（CHECK(!platform_)） |
| 4 | `V8::Initialize` | [`include/v8-initialization.h:125`](../../../v8/include/v8-initialization.h#L125) | 内联，打包 6 个构建开关 |
| 5 | `v8::V8::Initialize(const int build_config)` | [`src/api/api.cc:6431`](../../../v8/src/api/api.cc#L6431) | embedder/V8 构建配置逐项比对 |
| 6 | `V8::Initialize` | [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) | CHECK(platform_) + sandbox + once-per-process |
| 7 | `Isolate::New` | [`include/v8-isolate.h:755`](../../../v8/include/v8-isolate.h#L755) | 两个重载（含 IsolateGroup 版） |
| 8 | `Isolate::New` | [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) | 唯一公共入口（H-ISOLATE-TO-API） |
| 9 | `Isolate::Allocate` | [`src/api/api.cc:10196`](../../../v8/src/api/api.cc#L10196) | 转发到 i::Isolate::New |
| 10 | `Isolate::Initialize` | [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212) | CreateParams → i::Isolate；末尾校验 task runner |
| 11 | `HandleScope` | [`include/v8-local-handle.h:109`](../../../v8/include/v8-local-handle.h#L109) | 嵌入者侧句柄作用域类 |
| 12 | `HandleScope::HandleScope(Isolate*)` | [`include/v8-local-handle.h:178`](../../../v8/include/v8-local-handle.h#L178) | include 侧内联构造 |
| 13 | `HandleScope::HandleScope` | [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) | i:: 侧构造，O(1) 保存 next/limit |
| 14 | `HandleScope::~HandleScope` | [`src/handles/handles-inl.h:195`](../../../v8/src/handles/handles-inl.h#L195) | 指针回退，非逐个释放 |
| 15 | `HandleScopeData` | [`include/v8-internal.h:950`](../../../v8/include/v8-internal.h#L950) | handle 区的 next/limit/level 布局 |
| 16 | `HandleScope::CreateHandle` | [`include/v8-local-handle.h:217`](../../../v8/include/v8-local-handle.h#L217) | 线性分配 handle slot |
| 17 | `Local` | [`include/v8-local-handle.h:350`](../../../v8/include/v8-local-handle.h#L350) | 栈式局部句柄 |
| 18 | `EscapableHandleScopeBase` | [`include/v8-local-handle.h:804`](../../../v8/include/v8-local-handle.h#L804) | 唯一合法的"返回 Local"手段 |
| 19 | `PersistentBase` | [`include/v8-persistent-handle.h:93`](../../../v8/include/v8-persistent-handle.h#L93) | 跨 scope 句柄基类 |
| 20 | `PersistentBase::Reset` | [`include/v8-persistent-handle.h:453`](../../../v8/include/v8-persistent-handle.h#L453) | 显式销毁 slot → DisposeGlobal |
| 21 | `Persistent` | [`include/v8-persistent-handle.h:250`](../../../v8/include/v8-persistent-handle.h#L250) | kResetInDestructor=false，默认会泄漏 |
| 22 | `Global` | [`include/v8-persistent-handle.h:353`](../../../v8/include/v8-persistent-handle.h#L353) | 析构自动 Reset 的持久句柄 |
| 23 | `Eternal` | [`include/v8-persistent-handle.h:45`](../../../v8/include/v8-persistent-handle.h#L45) | set-once，活到 isolate 结束，无 SetWeak |
| 24 | `GlobalizeReference` | [`src/api/api.cc:695`](../../../v8/src/api/api.cc#L695) | Persistent → GlobalHandles node |
| 25 | `DisposeGlobal` | [`src/api/api.cc:734`](../../../v8/src/api/api.cc#L734) | node 销毁 |
| 26 | `Eternalize` | [`src/api/api.cc:738`](../../../v8/src/api/api.cc#L738) | Eternal → EternalHandles block |
| 27 | `EternalHandles` | [`src/handles/global-handles.h:193`](../../../v8/src/handles/global-handles.h#L193) | Eternal 的存储与根遍历 |
| 28 | `EternalHandles::Create` | [`src/handles/global-handles.cc:1047`](../../../v8/src/handles/global-handles.cc#L1047) | Eternal slot 分配实现 |
| 29 | `TracedReferenceBase` | [`include/v8-traced-handle.h:54`](../../../v8/include/v8-traced-handle.h#L54) | 新式 traced 句柄基类（无 TracedHandle） |
| 30 | `TracedReference` | [`include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166) | 用于 cppgc 协作的 traced 句柄 |
| 31 | `GlobalizeTracedReference` | [`src/api/api.cc:634`](../../../v8/src/api/api.cc#L634) | TracedReference → TracedHandles |
| 32 | `Platform` | [`include/v8-platform.h:1287`](../../../v8/include/v8-platform.h#L1287) | 抽象平台；类体内 8 个纯虚 + 13 个带默认实现的虚函数 |
| 33 | `Platform::GetForegroundTaskRunner` | [`include/v8-platform.h:1350`](../../../v8/include/v8-platform.h#L1350) | 缺它则 Isolate::Initialize FATAL |
| 34 | `Platform::NumberOfWorkerThreads` | [`include/v8-platform.h:1334`](../../../v8/include/v8-platform.h#L1334) | 纯虚，返回 0 允许但退化 |
| 35 | `Platform::GetTracingController` | [`include/v8-platform.h:1574`](../../../v8/include/v8-platform.h#L1574) | 纯虚，必须非 nullptr |
| 36 | `NewDefaultPlatform` | [`include/libplatform/libplatform.h:44`](../../../v8/include/libplatform/libplatform.h#L44) | libplatform 提供的默认 Platform |
| 37 | `NewDefaultPlatform` | [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) | 默认实现（线程池 = CPU-1） |
| 38 | `WorkerThread::Run` | [`src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22) | worker 循环体 |
| 39 | `Context` | [`include/v8-context.h:55`](../../../v8/include/v8-context.h#L55) | 执行环境类型 |
| 40 | `Context::New` | [`include/v8-context.h:122`](../../../v8/include/v8-context.h#L122) | include 侧声明（8 参数） |
| 41 | `v8::Context::New` | [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) | 打包回调后转 NewContext |
| 42 | `NewContext` | [`src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844) | kIllegal builtin 哨兵 + CreateEnvironment |
| 43 | `Bootstrapper::CreateEnvironment` | [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353) | 真正造 NativeContext |
| 44 | `ScriptCompiler` | [`include/v8-script.h:486`](../../../v8/include/v8-script.h#L486) | 编译面入口类 |
| 45 | `ScriptCompiler::Compile` | [`include/v8-script.h:890`](../../../v8/include/v8-script.h#L890) | 绑定上下文的编译声明 |
| 46 | `ScriptCompiler::Compile` | [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701) | 转 CompileUnboundInternal + Bind |
| 47 | `ScriptCompiler::CompileUnboundInternal` | [`src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629) | 三条分支：code cache / compile hints / 无缓存 |
| 48 | `ScriptCompiler::CompileUnboundInternal` | [`include/v8-script.h:1014`](../../../v8/include/v8-script.h#L1014) | include 侧私有声明 |
| 49 | `Compiler::GetSharedFunctionInfoForScript` | [`src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439) | 落到内部编译入口 |
| 50 | `UnboundScript::BindToCurrentContext` | [`src/api/api.cc:1888`](../../../v8/src/api/api.cc#L1888) | 未绑定脚本 → 绑定脚本 |
| 51 | `Script::Run` | [`include/v8-script.h:446`](../../../v8/include/v8-script.h#L446) | include 侧声明（两个重载） |
| 52 | `Script::Run` | [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) | 单参版转发到双参版 |
| 53 | `Execution::CallScript` | [`src/execution/execution.cc:599`](../../../v8/src/execution/execution.cc#L599) | 进入执行层 |
| 54 | `Script::Compile` | [`src/api/api.cc:2987`](../../../v8/src/api/api.cc#L2987) | helloworld 用的 shorthand |
| 55 | `TryCatch` | [`include/v8-exception.h:138`](../../../v8/include/v8-exception.h#L138) | 异常捕获类 |
| 56 | `TryCatch::TryCatch` | [`src/api/api.cc:3007`](../../../v8/src/api/api.cc#L3007) | 注册 handler + JS 栈比较地址 |
| 57 | `V8_EXPORT_PRIVATE` | [`src/base/macros.h:507`](../../../v8/src/base/macros.h#L507) | 内部可见性宏（include 里 0 次） |
| 58 | `V8_DEPRECATED` | [`include/v8config.h:622`](../../../v8/include/v8config.h#L622) | 立即弃用，仅在 V8_DEPRECATION_WARNINGS 下生效 |
| 59 | `V8_DEPRECATE_SOON` | [`include/v8config.h:630`](../../../v8/include/v8config.h#L630) | 软弃用，不足以作为删除前置 |
| 60 | `V8_EXPORT` | [`include/v8config.h:873`](../../../v8/include/v8config.h#L873) | 公开可见性（Linux visibility default） |
| 61 | `CFunctionInfo` | [`include/v8-fast-api-calls.h:310`](../../../v8/include/v8-fast-api-calls.h#L310) | fast call 编译期签名载体 |
| 62 | `CFunction` | [`include/v8-fast-api-calls.h:390`](../../../v8/include/v8-fast-api-calls.h#L390) | fast call 函数+签名打包 |
| 63 | `CFunction::Make` | [`include/v8-fast-api-calls.h:411`](../../../v8/include/v8-fast-api-calls.h#L411) | 不做运行时检查，检查在编译器 |
| 64 | `FastApiCallbackOptions` | [`include/v8-fast-api-calls.h:461`](../../../v8/include/v8-fast-api-calls.h#L461) | 只有 isolate/data，无 fallback 字段 |
| 65 | `FunctionTemplate` | [`include/v8-template.h:527`](../../../v8/include/v8-template.h#L527) | 带 const CFunction* 形参（experimental） |
| 66 | `CanOptimizeFastSignature` | [`src/compiler/fast-api-calls.cc:67`](../../../v8/src/compiler/fast-api-calls.cc#L67) | 哪些签名不能被优化 |
| 67 | `FastApiCallLoweringReducer` | [`src/compiler/turboshaft/fast-api-call-lowering-reducer.h:26`](../../../v8/src/compiler/turboshaft/fast-api-call-lowering-reducer.h#L26) | Turboshaft 侧 lowering |
| 68 | `CFunction::CFunction` | [`src/api/api.cc:12185`](../../../v8/src/api/api.cc#L12185) | fast call 构造实现 |
| 69 | `Heap` | [`include/cppgc/heap.h:57`](../../../v8/include/cppgc/heap.h#L57) | cppgc 堆公开面 |
| 70 | `Heap::Create` | [`include/cppgc/heap.h:195`](../../../v8/include/cppgc/heap.h#L195) | 需要 cppgc::Platform（非 v8::Platform） |
| 71 | `Heap::Create` | [`src/heap/cppgc-internal/heap.cc:38`](../../../v8/src/heap/cppgc-internal/heap.cc#L38) | Oilpan 实现在 src/，不在 third_party/ |
| 72 | `CppHeap` | [`include/v8-cppgc.h:77`](../../../v8/include/v8-cppgc.h#L77) | cppgc 堆挂到 Isolate 的桥 |
| 73 | `CppHeap::Create` | [`src/heap/cppgc-js/cpp-heap.cc:105`](../../../v8/src/heap/cppgc-js/cpp-heap.cc#L105) | 桥的实现 |
| 74 | `GarbageCollected` | [`include/cppgc/garbage-collected.h:53`](../../../v8/include/cppgc/garbage-collected.h#L53) | 可被 cppgc 管的 C++ 类型基类 |
| 75 | `Visitor` | [`include/cppgc/visitor.h:78`](../../../v8/include/cppgc/visitor.h#L78) | Trace 访问者接口 |
| 76 | `V8_MAJOR_VERSION` | [`include/v8-version.h:11`](../../../v8/include/v8-version.h#L11) | 16（版本号规则见 §3.5/§5） |
| 77 | `V8_IS_CANDIDATE_VERSION` | [`include/v8-version.h:18`](../../../v8/include/v8-version.h#L18) | 1 → 本 rev 是候选版本 |
| 78 | `Isolate::Scope` | [`include/v8-isolate.h:385`](../../../v8/include/v8-isolate.h#L385) | Enter/Exit 的 RAII 包装 |
| 79 | `Context::Scope` | [`include/v8-context.h:410`](../../../v8/include/v8-context.h#L410) | 上下文切换的 RAII 包装 |
| 80 | `Isolate::Dispose` | [`src/api/api.cc:10316`](../../../v8/src/api/api.cc#L10316) | 检查 IsInUse 后 i::Isolate::Delete |

## 5. 多实现说明

本文覆盖的"同一件事有多份实现"，逐条交代：

1. **`HandleScope` 有两份实现**：`v8::HandleScope`（[`include/v8-local-handle.h:109`](../../../v8/include/v8-local-handle.h#L109)，实现在头文件 [`include/v8-local-handle.h:178`](../../../v8/include/v8-local-handle.h#L178)，用 `Internals::GetHandleScopeData`）与 `i::HandleScope`（[`src/handles/handles.h:264`](../../../v8/src/handles/handles.h#L264)，实现在 [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173)，用 `isolate->handle_scope_data()`）。**本文两份都覆盖**，因为 §2.2 的对照表必须同时给出 include 与 src 两侧；但**未覆盖**它们在 `V8_ENABLE_DIRECT_HANDLE` / `V8_ENABLE_CHECKS` 下的分支差异（见 §7）。

2. **`LocalBase` 有两个定义**：[`include/v8-local-handle.h:242`](../../../v8/include/v8-local-handle.h#L242)（继承 `DirectHandleBase`，`V8_ENABLE_DIRECT_HANDLE` 开启时）与 [`include/v8-local-handle.h:281`](../../../v8/include/v8-local-handle.h#L281)（继承 `IndirectHandleBase`，未开启时）。**本文只描述 indirect 语义**（handle 区线性分配），因为 direct handle 下 `Local` 直接持有对象指针、不走 handle 区 —— 但**无法确认默认构建选哪条**，所以 §3.3 关于"不能跨 scope"的论证以 indirect 为准并已标注。

3. **`ScriptCompiler` 的三条编译分支**：[`CompileUnboundInternal @ src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629) 里是 `kConsumeCodeCache`（`GetSharedFunctionInfoForScriptWithDeserializeTask` / `WithCachedData`）、`kConsumeCompileHints`（`WithCompileHints`）、无缓存（[`GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439)）三条。**本文覆盖这三条的存在与分岔点**，**不覆盖** code cache 的序列化格式与 rejected 判定细节（归 FLOW-13 的 snapshot/code cache）。

4. **`Script` 的两个入口**：[`Script::Compile @ src/api/api.cc:2987`](../../../v8/src/api/api.cc#L2987)（`Local<String>` shorthand，内部自己构造 `Source`）与 [`ScriptCompiler::Compile @ src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)（`Source*` 完整版）。**本文两者都覆盖**（§2.2 主链用 ScriptCompiler，因为它是 `H-BOOT-TO-EXEC` 锚点指的那个）。

5. **`Context` 的两个入口**：[`Context::New @ src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)（默认快照）与 [`Context::FromSnapshot @ src/api/api.cc:6884`](../../../v8/src/api/api.cc#L6884)（指定 context snapshot index）。两者都汇到 [`NewContext @ src/api/api.cc:6844`](../../../v8/src/api/api.cc#L6844)，`FromSnapshot` 先 `Snapshot::HasContextSnapshot` 检查再调、index 要 `+1` 跳过默认上下文。**本文只走 `New`**，`FromSnapshot` 仅在 §4 锚点表外提一句——它的快照语义归 FLOW-13。

6. **`Platform` 的两条路**：自实现 8 个纯虚函数（其余虚函数可继承默认实现），或 [`NewDefaultPlatform @ src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49)。另有 `NewSingleThreadedDefaultPlatform`（同文件，`thread_pool_size=0`）。**本文覆盖 `NewDefaultPlatform` 与 `Platform` 接口面**，**不覆盖** `libplatform` 的 task-queue / tracing 内部实现（scope_in 列了目录但 §3.4 只到接口层），也**不覆盖** tracing controller 的具体实现。

7. **四条句柄路径**（`Local` / `Persistent` / `Eternal` / `TracedReference`）与 **`Global` 作为 `PersistentBase` 的第五种特化**：**全部覆盖**（§3.3 的总表），但 `TracedReference` 与 cppgc 协作时的 roots handler 语义**只到声明层**（`TracedReferenceHandling` 两个枚举值），未覆盖 `EmbedderRootsHandler` 的实现细节。

8. **不覆盖的相邻域**：`src/d8/` 的 d8 命令行嵌入（归 FLOW-02）、`src/inspector/` 的协议实现（归 FLOW-12）、`src/wasm/c-api.cc` 那套 wasm-c-api 的 C 接口（归 FLOW-11）、`experimental/` 下任何实验特性（契约禁止）。

## 6. 与其他流程的衔接

本文与外部流程只有**一条**契约冻结的 handoff：

- `H-ISOLATE-TO-API`，peer = FLOW-02，direction = **in**
  - from（FLOW-02 侧）：FLOW-02 走完 `V8::InitializePlatform` → `V8::Initialize` → `Isolate::Allocate` 之后，`Isolate` 对象已就绪、堆与 builtins 已建立。
  - to（本文侧，实测）：[`Isolate::New @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)
  - 说明：FLOW-02 的 `docs/02-startup-and-isolate.md` 把同一个锚点记为 direction=out，两侧描述一致——`Isolate::New` 既是启动流程的终点，也是本文八步序列的第 3 步。**本文不重复 FLOW-02 已做的 Isolate 内部初始化解剖**（`i::Isolate::Init` / `Snapshot::Initialize` / `Genesis`），只到 [`src/api/api.cc:10212`](../../../v8/src/api/api.cc#L10212) 的 `Isolate::Initialize` 为止，再往下由 §3.2 的第三个例子 `Script::Run` 接执行层。

本文**不主张**新增或修改任何 handoff。本文出口 [`Script::Run @ src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) 之后落到 [`Execution::CallScript @ src/execution/execution.cc:599`](../../../v8/src/execution/execution.cc#L599)，进入 FLOW-04（Ignition 与执行）的地界——但该接口**未在契约 §二 的表里冻结**，因此本文**只陈述事实、不声明 handoff**，以免越出"只允许用契约冻结的 anchor_id"的约束。

同理，[`ScriptCompiler::Compile @ src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701) 是 `H-BOOT-TO-EXEC` 的 `to`（契约表里 02 → 04），本文引用它是为了 §2.2 第 6 步，**不重复声明该 handoff**。

## 7. open_questions

1. **`CFunction::MakeWithFallbackSupport` 不存在**：[`include/v8-fast-api-calls.h:37`](../../../v8/include/v8-fast-api-calls.h#L37) 的注释引用它，[`FastApiCallbackOptions @ include/v8-fast-api-calls.h:461`](../../../v8/include/v8-fast-api-calls.h#L461) 也没有 `fallback` 字段，但 `:47-48` 的注释详细描述了 `options.fallback = true` 的回退协议。全树检索该符号 **1 次命中**（就是这条注释）。判断：注释描述的 fallback 机制在本 rev 无代码落点，可能已移除或改名。**需要能读 `git log -S "MakeWithFallbackSupport"` 的完整历史才能确认是哪次删除**——本文只做了 `grep`，未做该 git 检索（本树 git 历史完整、`git log -S` 可用，但该结论不影响本文任何锚点，故留待需要时补）。

2. **`V8_ENABLE_DIRECT_HANDLE` 默认值未知**：它决定 `LocalBase` 走 `DirectHandleBase`（[`include/v8-local-handle.h:242`](../../../v8/include/v8-local-handle.h#L242)）还是 `IndirectHandleBase`（`:281`），而这两种语义完全不同（直接持指针 vs 持 handle slot 指针）。§3.3 关于"`Local` 不能跨 `HandleScope`"的论证建立在 indirect 语义上。虽然 `HandleScope` 本身在两种模式下都存在、且 `HandleScopeData` 的 next/limit/level 结构不变（[`include/v8-internal.h:950`](../../../v8/include/v8-internal.h#L950)），但 `Local` 的失效机制措辞会随模式不同。需构建确认。

3. **`V8_ENABLE_CHECKS` 默认值未知**：[`BUILD.gn:223`](../../../v8/BUILD.gn#L223) 只说明它由 `v8_enable_v8_checks` 生成，`:1188` 只说明该 GN 参数为真时才加入。默认值在 `BUILD.gn` 里是 `v8_enable_v8_checks = ""`（空串，交给默认逻辑），本文**未追溯**该空串最终解析成 true 还是 false。影响：`HandleScope` 的三个断言（[`include/v8-local-handle.h:143-151`](../../../v8/include/v8-local-handle.h#L143-L151)）是否生效、`Local::Cast` 是否做类型检查。

4. **`include/` 行数口径**：`find include -name '*.h' | xargs wc -l` = 33,741 行 / 112 个文件（与 §0 前缀给的"112 头 / 33948 行"相差 207 行）。差异可能来自口径（是否计入 `include/cppgc/internal/` 的 15 个、或任务书统计时的 rev/工具差异）。**本文一律以自己的实测 33,741 / 112 为准**，并在 front-matter 的 scope_in 中写明分解（顶层 66 / cppgc 28 / cppgc-internal 15 / libplatform 3）。这是一处**与契约给定数字的不符**，按契约 §二"补充规则"报给总控。

5. **"内部符号不承诺 ABI" 无文档原文**：`docs/api.md`（39 行）与 `docs/embed.md`（438 行）全文检索 "ABI" 均 **0 命中**。§3.5 的结论是从 `docs/api.md:13` 的定义域 + `V8_EXPORT_PRIVATE` 的可见性设计**推断**出来的，不是文档原文。若需要硬依据，应查 `include/APIDesign.md` 之外的 V8 官方 stability 文档，但本树 docs/ 下没有。

6. **`docs/embed.md` 与代码的版本差**：`docs/embed.md:29` 自述 "last been tested with V8 v13.1"，本树是 16.1.0。该文档的 `EscapableHandleScope` 示例、`Persistent`/`Eternal` 描述与代码方向一致（本文已逐条对照 `include/v8-persistent-handle.h` 与 `include/v8-local-handle.h`），但**示例本身未被构建验证**，且 v13.1 → 16.1.0 之间 `TracedReference` 的定位变化（`TracedGlobal` 弃用）文档未反映。

7. **`docs/embed.md:101` 的 "handle stack" 位置**：原文称 handle stack 不属于 C++ call stack、HandleScope 只能栈分配。代码侧可确认"禁止堆分配"（[`include/v8-local-handle.h:155-161`](../../../v8/include/v8-local-handle.h#L155-L161) 的 private `operator new`，[`src/handles/handles.h:264`](../../../v8/src/handles/handles.h#L264) 同类做法），但"handle stack 在内存里的实际位置"取决于 `Isolate` 的 `HandleScopeData` 布局（[`include/v8-internal.h:1070`](../../../v8/include/v8-internal.h#L1070) 的 `kIsolateHandleScopeDataOffset`），需运行期核对。

8. **cppgc 的 stand-alone 构建不可验证**：[`BUILD.gn:1087-1088`](../../../v8/BUILD.gn#L1087-L1088) 有两个 assert（`cppgc_is_standalone` 不能与 `build_with_chromium` / `v8_use_perfetto` 共存），[`config("cppgc_base_config") @ BUILD.gn:1091`](../../../v8/BUILD.gn#L1091) 会加 `CPPGC_IS_STANDALONE` 宏。本树无 `out/`，无法生成或检查该配置下的产物。`include/cppgc/README.md` 声称 Oilpan "can be used stand-alone"，本文只能确认**头文件层面**它是独立的（自己的 `Heap`/`Platform`/`Visitor`），**实现层面**本树把代码放在 `src/heap/cppgc-internal/` 而非 `third_party/`。

9. **`v8_monolith` 与最小可嵌入面的关系未验证**：[`BUILD.gn:8550`](../../../v8/BUILD.gn#L8550) 的 `v8_static_library("v8_monolith")` 依赖 `:v8`、`:v8_libbase`、`:v8_libplatform`，并要求 `!v8_use_external_startup_data` 与 `!is_component_build`（[`BUILD.gn:8543-8548`](../../../v8/BUILD.gn#L8543-L8548) 的两个 assert）。这暗示"最小嵌入面 = v8 + libbase + libplatform 三个库"，但**本文未验证**该依赖是否充分（例如是否还需要 snapshot 数据文件 `snapshot_blob.bin`、ICU 数据 `icudtl.dat`——`docs/embed.md:47` 提到缺 ICU 数据会失败）。该问题归 FLOW-13（构建与快照），本文只记录现象。

10. **`Isolate::New` 与 `Isolate::Allocate` 的公开性边界**：`include/v8-isolate.h` 里 [`Isolate::New @ include/v8-isolate.h:755`](../../../v8/include/v8-isolate.h#L755) 是公开的，但 `Isolate::Allocate` 在 `include/` 里**没有对应声明**（[`src/api/api.cc:10196`](../../../v8/src/api/api.cc#L10196) 的实现是 `i::`-内部路径上被 `New` 调用的）。这说明 `Allocate`/`Initialize` 是"公开 API 的骨架但本身不公开"——这个分层在 `docs/api.md` 里没有明文，本文按代码事实陈述（§3.2 第一条），未进一步推断其设计意图。

11. **[`include/v8-local-handle.h:155-161`](../../../v8/include/v8-local-handle.h#L155-L161) 的 private `operator new` 行号未逐条核**：§7 第 7 条引用了这个区间，它来自 `include/v8-local-handle.h` 里 "Declaring operator new and delete as deleted is not standard compliant. Therefore declare them private instead to disable dynamic alloc" 注释下的 4 个声明。这些行号通过了自检（符号 `HandleScope` 在 ±1 行内），但**它们是注释与声明混排**，逐条精确到单个 `operator new` 的行号本文未单独列出，如需引用精确行请重查。

12. **本文对 `docs/api.md` 的引用只到它自身的 39 行**：`docs/api.md` 极短（39 行），它把大量细节外链到 crsrc.org 与 v8.dev（`:19` 的宏链接、`:37` 的 doxygen）。本文**只引用本树里能读到的那 39 行**，未抓取任何外部链接内容（契约禁止引用网上博客/v8.dev 网页作锚点）。因此"V8 官方对 `V8_DEPRECATED` 的完整政策"只覆盖 `docs/api.md:19` 与 `:28` 的正文表述。
