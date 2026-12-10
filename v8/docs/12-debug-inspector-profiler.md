---
doc_id: FLOW-12
title: 调试与观测：Debugger / Inspector / Profiler / Tracing（字节码打洞 → 运行时中断 → 协议分派 → 采样与堆遍历）
owner: flow-observability
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/debug/（48 文件 / 19724 行）：debug.cc 的 SetBreakPointForScript / SetBreakpoint / FindBreakablePosition / ApplyBreakPoints / Break / PrepareFunctionForDebugExecution / PrepareStep / PrepareStepIn / HandleDebugBreak / OnDebugBreak，debug.h 的 DebugBreakType 与 BreakLocation，debug-evaluate.cc 的 Local / Evaluate，debug-interface.cc 的 v8::debug 包装层，debug-coverage.cc 的 Coverage，debug-frames/debug-scopes/debug-scope-iterator(帧与作用域枚举)"
  - "src/interpreter/ 的断点落地端：bytecode-array-iterator.cc 的 ApplyDebugBreak、bytecodes.cc 的 GetDebugBreak/IsDebugBreak、bytecodes.h 的 DEBUG_BREAK_BYTECODE_LIST、interpreter-generator.cc 的 DEBUG_BREAK handler 生成"
  - "src/runtime/runtime-debug.cc：Runtime_DebugBreakOnBytecode / Runtime_DebugBreakAtEntry / Runtime_DebugOnFunctionCall / Runtime_HandleDebuggerStatement / Runtime_GetBreakLocations"
  - "src/builtins/：builtins-internal-gen.cc 的 TF_BUILTIN(DebugBreakTrampoline)（CSA 实现）、builtins-x64.cc 的 ResumeGeneratorTrampoline 内 debug 检查（x64）"
  - "src/codegen/x64/macro-assembler-x64.cc 的 InvokeFunctionCode 内 debug hook 分支与 CallDebugOnFunctionCall（x64）；src/codegen/external-reference.cc 的 debug_hook_on_function_call_address"
  - "src/baseline/baseline.cc 的 CanCompileWithBaseline 对 HasBreakInfo / HasInstrumentedBytecodeArray 的排除；baseline-compiler.cc 对 DEBUG_BREAK 字节码的 UNREACHABLE"
  - "src/codegen/compiler.cc 优化闸门（needs_check_on_function_call / HasBreakInfo）、GetFunctionFromEval；src/objects/shared-function-info.cc 的 HasBreakInfo / InstallDebugBytecode；src/objects/debug-objects.h 的 DebugInfo::ExecutionMode 与 DebugBytecodeArray"
  - "src/inspector/（66 文件 / 21119 行）：v8-inspector-impl.cc 的 contextCreated/connectImpl、v8-inspector-session-impl.cc 的 dispatchProtocolMessage 与 6 个 domain 的 Dispatcher::wire、v8-debugger.cc 的 enable/handleProgramBreak/BreakProgramRequested、v8-debugger-agent-impl.cc、v8-profiler-agent-impl.cc、v8-heap-profiler-agent-impl.cc、v8-debugger-script.cc"
  - "协议分派底座：third_party/inspector_protocol/crdtp/dispatch.cc 的 UberDispatcher::Dispatch（V8 自带 vendored 代码，非第三方库实现）"
  - "src/profiler/（36 文件 / 12776 行）：cpu-profiler.cc 的 CpuSampler / SamplingEventsProcessor / SymbolizeAndAddToProfiles、symbolizer.cc、tick-sample.cc、heap-profiler.cc、heap-snapshot-generator.cc、allocation-tracker.cc、sampling-heap-profiler.cc、tracing-cpu-profiler.cc"
  - "src/libsampler/sampler.cc：Sampler::Start / DoSample / SignalHandler::Install / HandleProfilerSignal / SamplerManager::DoSample 的 SIGPROF 安装与投递"
  - "src/logging/（log.cc 2800 行）：V8FileLogger::SetUp / CodeCreateEvent / ProcessDeoptEvent、Ticker、--prof 的 Profiler::Engage"
  - "src/tracing/：trace-event.h 的 INTERNAL_TRACE_EVENT_ADD / AddTraceEventImpl / TraceEventHelper，trace-event.cc"
  - "src/execution/frames.cc 的 JavaScriptFrame::GetFunctions 与 StackFrameIteratorForProfiler；src/deoptimizer/ 的 DeoptimizeFunction / DoComputeOutputFrames / DeoptimizeTopmostFrame"
  - "flags：--allow-natives-syntax / --log / --log-code / --prof / --prof-cpp / --prof-sampling-interval / --cpu-profiler-sampling-interval / --profile-heap-snapshot"
scope_out:
  - "CDP（Chrome DevTools Protocol）在 Chromium 侧的实现、DevTools 前端（本树只有 include/js_protocol.pdl 的协议声明，无前端）"
  - "tools/ 下的日志可视化脚本（tools/profview、tools/tick-processor 等）的实际运行与输出格式"
  - "wasm 调试的完整链路（WasmScript::SetBreakPoint、Runtime_WasmDebugBreak、WasmDebugBreakFrame、DWARF）——只在 §5 用一句话交代边界，不展开"
  - "非 x64 架构的 debug hook 汇编（ia32/arm/arm64/mips64/ppc/riscv/s390/loong64）；仅在 §3.4 一句话对照 arm64"
  - "内置 PGO / 基本块剖析（--turbo-profiling）、ETW、perf/gdbjit 的产出格式"
  - "任何"实测采样率 / 性能数字 / 断点命中率"——本树无法构建运行"
entry_anchor: "Debug::Break @ src/debug/debug.cc:792"
exit_anchor:  "SamplingEventsProcessor::Run @ src/profiler/cpu-profiler.cc:308"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-EXEC-TO-DEBUG"
    from: "Ignition/解释器帧建立后，栈回溯把帧还原成 SharedFunctionInfo 序列，供断点定位与步进帧计数使用"
    to:   "JavaScriptFrame::GetFunctions @ src/execution/frames.cc:2628"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-TIERING-TO-DEBUG"
    from: "优化帧被标记失效后重建未优化帧；调试器依赖这一步才能把"优化帧"变成可解释的字节码帧"
    to:   "Deoptimizer::DoComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:1718"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 gn/ninja/gm.py/run-tests.py/d8/mksnapshot）——本文全部结论均为静态阅读"
  - "无法用 d8 实际下断点、走 step into/over/out、验证断点命中位置与 source position 的对应关系"
  - "无法运行 --prof / --log / --log-code / --trace-deopt，无法看到 v8.log、v8_trace.json 的真实内容与体积"
  - "无法运行 CPU profiler（CpuProfiler / Inspector Profiler domain）或 heap snapshot，无法验证采样间隔、样本丢弃率（ProfilerStats 的各 Reason）与符号化结果"
  - "src/inspector/protocol/{Debugger,Profiler,HeapProfiler,Runtime,Console,Schema}.{h,cc} 是**构建期由 include/js_protocol.pdl 生成**的（src/inspector/BUILD.gn 的 inspector_protocol_generate 目标，输出列表在 :10-25），本树无 out/ 故这些文件不存在；protocol 层的具体分发 switch 与参数反序列化代码无法阅读，只能读到 wire 与 Dispatch 的调用关系"
  - "SIGPROF 投递依赖硬件沙箱配置：src/profiler/cpu-profiler.cc:143 的 CHECK(HardwareSandboxingDisabledOrSupportsSignalDeliveryInSandbox()) 表明在硬件沙箱开启且不支持信号投递的环境里 profiler 会直接 CHECK 失败；本机/本树的该宏取值无法确认"
  - "无法验证 Turboshaft 后端与 TurboFan 后端在 kArchDebugBreak 发射上的差异（本文只能确认二者共用指令选择之后的发射路径）"
open_questions:
  - "src/debug/debug.cc:2525 的注释仍写 "also ensure code with debug break slots"，但机器码层的 debug break slot 已在提交 491d94dc335（[debug] remove support for full-codegen，2017-08-16，HEAD 祖先）中整体删除（该提交说明里明列 "Code generator for debug break slots" / "GC support for debug break slots" / "Runtime entry to the debugger from debug break slots"）。现在全树 `DebugBreakSlot`（驼峰写法，去掉下划线）只剩 3 处：src/debug/debug.h:87 的谓词、src/debug/debug.cc:2525 的注释、test/unittests/debug/debug-unittest.cc:4679 的一条 CHECK（另 :1778 是注释）；下划线形式 `DEBUG_BREAK_SLOT` 共 20 处，全部集中在 src/debug/debug.h 与 src/debug/debug.cc，且都是 DebugBreakType 枚举值/谓词；src/codegen/reloc-info.h:106 的 RelocInfo::Mode 列表里没有任何 DEBUG 相关模式。注释属于 2017 年遗留，具体何时该注释失效未能用 log -S 精确定位"
  - "Debug::Break 在 CanBreakAtEntry()==false 分支里对 frame 做 SBXCHECK(frame->is_unoptimized_js())（src/debug/debug.cc:808）。若某条路径让优化帧走到这里会直接 crash（SBXCHECK 在 release 也生效）。代码用 DeoptimizeTopmostFrame / PrepareFunctionForDebugExecution 兜底，但是否覆盖了全部入口（例如 OOM break 与 wasm 混合栈）无法在不运行的前提下穷举"
  - "Debug::Break 的第二类调用者 Runtime_DebugBreakAtEntry（src/runtime/runtime-debug.cc:149）由 TF_BUILTIN(DebugBreakTrampoline) 触发，而该 builtin 需要先把目标 JSFunction 的 code 换成 trampoline（InstallDebugBreakTrampoline 里对全堆做 HeapObjectIterator 扫描）。这种全堆扫描在大堆上的代价只有运行时才能量，本树给不出"
  - "Inspector 的协议分派在 crdtp 层（UberDispatcher::Dispatch）之后进入 protocol::*::Dispatcher，后者由 code_generator.py 生成。生成的 DomainDispatcher::Dispatch 如何把方法名映射到 Backend 虚函数、如何处理 redirects_，本树无生成代码可读，只能按 crdtp 的 DomainDispatcher 接口推断"
  - "CpuProfiler 的 CpuSampler::SampleStack 在 isolate 未加锁或 perThreadData_ 状态异常时会直接丢样本并记账（ProfilerStats::Reason::kIsolateNotLocked / kTickBufferFull）。丢样本比例依赖运行时争用，无法静态给出"
  - "SamplingEventsProcessor::Run 与 SamplingEventsProcessor::SetSamplingInterval 之间有 StopSynchronously / StartSynchronously 的重启语义（src/profiler/cpu-profiler.cc:373-380），重启期间采样空窗的长度无法静态确定"
  - "logger（--log / --prof）与 CpuProfiler 是两套独立采样：前者是 log.cc 的 Ticker + Profiler 写 v8.log，后者是 profiler/cpu-profiler.cc 写内存 ProfileNode 树。二者能否同时开启、同时开启时是否共享 ticker，代码上各自独立安装 sampler（各自 SignalHandler::IncreaseSamplerCount），但实际并发行为需运行验证"
---

# FLOW-12 调试与观测：Debugger / Inspector / Profiler / Tracing

> **阅读前提（全文适用）**：本树**没有** `build/`、`buildtools/`、`out/`，**没有 d8**。
> 本文所有关于"下断点会发生什么""采样采到了什么""profile 长什么样"的描述，
> 全部来自 `src/` 的静态阅读，**没有一条经过运行验证**。凡涉及运行时表现、样本数、
> 耗时的地方都写进 `unverifiable` 或 `open_questions`，正文不把它写成事实。

## 1. 一句话总览

从 `Debug::SetBreakPointForScript`（[`src/debug/debug.cc:1188`](../../../v8/src/debug/debug.cc#L1188)）进来，把 `(script, source position)` 经
`SourcePositionTable` 折算成**字节码偏移**，再让 `BytecodeArrayIterator::ApplyDebugBreak`
（[`src/interpreter/bytecode-array-iterator.cc:123`](../../../v8/src/interpreter/bytecode-array-iterator.cc#L123)）把该偏移处的原始字节码**就地改写成
`DebugBreak0..6` 变体**；执行期由 Ignition 的 `DebugBreak` handler（由
`DEBUG_BREAK_BYTECODE_LIST` 在 [`src/interpreter/interpreter-generator.cc:3282`](../../../v8/src/interpreter/interpreter-generator.cc#L3282) 批量生成）
`CallRuntime(Runtime::kDebugBreakOnBytecode)`，落到 `Runtime_DebugBreakOnBytecode`
（[`src/runtime/runtime-debug.cc:80`](../../../v8/src/runtime/runtime-debug.cc#L80)），它调 `Debug::Break`（出口锚点 [`src/debug/debug.cc:792`](../../../v8/src/debug/debug.cc#L792)）
判定命中的断点/步进条件，经 `Debug::OnDebugBreak`（`:2995`）回调 Inspector 的
`V8Debugger::BreakProgramRequested`（[`src/inspector/v8-debugger.cc:716`](../../../v8/src/inspector/v8-debugger.cc#L716)）。
跨的层数：**解析/源码位置 → 字节码（Ignition）→ 运行时（runtime-debug.cc）→ debug 核心（src/debug/）
→ Inspector 协议层（src/inspector/）**，共 5 层，全程**不产生机器码断点**。

第二条腿（采样）从 `CpuSampler::SampleStack`（[`src/profiler/cpu-profiler.cc:42`](../../../v8/src/profiler/cpu-profiler.cc#L42)）进来，
由 `SignalHandler::HandleProfilerSignal`（[`src/libsampler/sampler.cc:436`](../../../v8/src/libsampler/sampler.cc#L436)）在 SIGPROF 里被调用，
只记录**寄存器与原始 PC**，符号化推迟到 profiler 事件线程的
`SamplingEventsProcessor::SymbolizeAndAddToProfiles`（`:270`）；
`SamplingEventsProcessor::Run`（出口锚点 [`src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308)）只负责
"采样节拍 + 样本与 code 事件的顺序对齐"，**它本身不做符号化**。

## 2. 时序图

断点侧（设置 → 命中 → 回调）：

```mermaid
flowchart TD
  S["JS 源 / Script"] --> A["Debug::SetBreakPointForScript"]
  A --> B["Debug::FindInnermostContainingFunctionInfo"]
  B -->|"未编译则 Compiler::Compile(CreateSourcePositions{true})"| C["Debug::EnsureBreakInfo"]
  C --> D["Debug::PrepareFunctionForDebugExecution"]
  D -->|"先 deopt + 丢 baseline"| E["Deoptimizer::DeoptimizeFunction / DeoptimizeAll"]
  D -->|"装 instrumented 字节码副本"| F["SharedFunctionInfo::InstallDebugBytecode"]
  D --> G["Debug::SetBreakpoint"]
  G --> H["Debug::FindBreakablePosition"]
  H --> I["BreakIterator::SetDebugBreak"]
  I --> J["BytecodeArrayIterator::ApplyDebugBreak"]
  J --> K["字节码偏移处的 DebugBreakN"]
  K --> L["IGNITION_HANDLER(DebugBreakN)"]
  L --> M["Runtime_DebugBreakOnBytecode"]
  M --> N["Debug::Break"]
  N --> O["BreakLocation::FromFrame + Debug::CheckBreakPoint"]
  O --> P["Debug::OnDebugBreak"]
  P --> Q["V8Debugger::BreakProgramRequested"]
  Q --> R["V8Debugger::handleProgramBreak"]
```

采样侧（SIGPROF → 符号化）：

```mermaid
sequenceDiagram
  participant TH as "SamplingEventsProcessor 线程"
  participant SM as "Sampler / SignalHandler"
  participant TG as "被采样线程"
  participant SY as "Symbolizer"
  TH->>SM: "sampler_->DoSample()"
  SM->>TG: "pthread_kill(tid, SIGPROF)"
  TG->>TG: "HandleProfilerSignal → FillRegisterState"
  TG->>TG: "SamplerManager::DoSample → CpuSampler::SampleStack"
  TG->>TG: "TickSample::Init → GetStackSample(StackFrameIteratorForProfiler)"
  TG-->>TH: "TickSampleEventRecord 入 ticks_buffer_"
  TH->>TH: "ProcessOneSample（按 last_processed_code_event_id_ 对齐 code 事件）"
  TH->>SY: "SymbolizeAndAddToProfiles → SymbolizeTickSample"
  SY->>SY: "InstructionStreamMap::FindEntry + UnwindInlineStack"
  SY-->>TH: "CpuProfilesCollection::AddPathToCurrentProfiles"
```

## 3. 分阶段正文

### 3.1 断点设置：source position → 字节码偏移（不是机器码地址）

**做什么**：`Debug::SetBreakPointForScript` 接住 `(Script, condition, *source_position, *id)`，
先在脚本里找到**最内层包含该位置的函数**，确保它有 `DebugInfo`、已为此函数做过调试准备，
再在这个函数里找到"离该位置最近的可下断点子函数"，最后把 `*source_position` 规整成
**真正的可断点位置**（不一定是调用者给的那一列），并写进 `DebugInfo::break_points_`。

关键的一点：整个链路里**没有任何一步计算机器码地址**。`FindBreakablePosition`
（[`src/debug/debug.cc:1223`](../../../v8/src/debug/debug.cc#L1223)）走的是 `BreakIterator::SkipToPosition` →
`BreakIterator::GetDebugBreakType`（`:534`），后者读的是
`BytecodeArrayIterator` 的 current bytecode 与 `SourcePositionTable` 的 `is_breakable()/is_statement()`；
判定的产物是一个**字节码偏移** `code_offset()`。

**关键锚点**：
- `Debug::SetBreakPointForScript` @ [src/debug/debug.cc:1188](../../../v8/src/debug/debug.cc#L1188)
- `Debug::FindInnermostContainingFunctionInfo` @ [src/debug/debug.cc:2528](../../../v8/src/debug/debug.cc#L2528)
- `Debug::EnsureBreakInfo` @ [src/debug/debug.cc:2578](../../../v8/src/debug/debug.cc#L2578)
- `Debug::FindClosestSharedFunctionInfoFromPosition` @ [src/debug/debug.cc:2395](../../../v8/src/debug/debug.cc#L2395)
- `Debug::SetBreakpoint` @ [src/debug/debug.cc:1164](../../../v8/src/debug/debug.cc#L1164)
- `Debug::FindBreakablePosition` @ [src/debug/debug.cc:1223](../../../v8/src/debug/debug.cc#L1223)
- `BreakIterator::GetDebugBreakType` @ [src/debug/debug.cc:534](../../../v8/src/debug/debug.cc#L534)
- `Debug::ApplyBreakPoints` @ [src/debug/debug.cc:1236](../../../v8/src/debug/debug.cc#L1236)
- `BreakIterator::SetDebugBreak` @ [src/debug/debug.cc:562](../../../v8/src/debug/debug.cc#L562)
- `BytecodeArrayIterator::ApplyDebugBreak` @ [src/interpreter/bytecode-array-iterator.cc:123](../../../v8/src/interpreter/bytecode-array-iterator.cc#L123)
- `Bytecodes::GetDebugBreak` @ [src/interpreter/bytecodes.cc:148](../../../v8/src/interpreter/bytecodes.cc#L148)
- `DEBUG_BREAK_BYTECODE_LIST` @ [src/interpreter/bytecodes.h:553](../../../v8/src/interpreter/bytecodes.h#L553)
- `SharedFunctionInfo::InstallDebugBytecode` @ [src/objects/shared-function-info.cc:854](../../../v8/src/objects/shared-function-info.cc#L854)
- `DebugInfo::ExecutionMode` @ [src/objects/debug-objects.h:82](../../../v8/src/objects/debug-objects.h#L82)

**为什么这么设计**：断点语义天然是**源码级**的（"第 12 行第 5 列"），而 V8 的执行单元是字节码，
两者之间唯一的稳定映射就是 `SourcePositionTable`。把断点实现成"改字节码"而不是"改机器码"，
换来的是：① 一份字节码副本（instrumented copy）可以同时服务断点、步进、副作用检查三种模式
（`DebugInfo::ExecutionMode` 的 `kBreakpoints` / `kSideEffects` 两个值就是这个开关）；
② 不需要修改正在执行的机器码，也就不需要为每个架构写一套"打洞/填回"的指令序列；
③ 与优化编译器完全解耦——优化代码直接 deopt 掉，不去碰它的指令流。

`InstallDebugBytecode`（[`src/objects/shared-function-info.cc:854`](../../../v8/src/objects/shared-function-info.cc#L854)）做的是
`CopyBytecodeArray` 后把副本设为 SFI 的**活动字节码**（`SetActiveBytecodeArray`），原数组留在
`DebugInfo::original_bytecode_array_` 里。所以"打洞"打在副本上，`Runtime_DebugBreakOnBytecode`
结束时还要把解释器帧的 bytecode array **补回非 debug 变体**，否则 return/suspend 会被误认。

**常见误解**：以为断点是"往机器码里写 `int3`（0xCC）/ 记录地址"。这在 2017 年以前由 full-codegen
路径做过（"debug break slot"），提交 `491d94dc335`「[debug] remove support for full-codegen」
（2017-08-16，已在 HEAD 祖先链上）把 `Code generator for debug break slots`、
`GC support for debug break slots`、`Runtime entry to the debugger from debug break slots`
一起删了。今天全树只剩 `DEBUG_BREAK_SLOT` 这个**枚举名**（[`src/debug/debug.h:61`](../../../v8/src/debug/debug.h#L61)）与
`BreakLocation::IsDebugBreakSlot`（[`src/debug/debug.h:87`](../../../v8/src/debug/debug.h#L87)）谓词，它们描述的是
"该字节码偏移属于哪种可断位置"，与机器码无关。`MacroAssembler::DebugBreak`
（[`src/codegen/x64/macro-assembler-x64.cc:5350`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L5350)）确实发 `int3`，但它的用途是
**编译器内部断言/`--maglev-break-on-entry` 之类的调试钩子**，不是用户断点。

### 3.2 命中：谁在"机器码"里进调试器

**做什么**：执行到被改写的偏移时，Ignition 分发到 `DebugBreak0..6` 之一的 handler；
该 handler 由 [`interpreter-generator.cc:3276-3282`](../../../v8/src/interpreter/interpreter-generator.cc#L3276-L3282) 的 `DEBUG_BREAK` 宏批量生成，
函数体只有一句 `CallRuntime<PairT<Object,Smi>>(Runtime::kDebugBreakOnBytecode, context, accumulator)`，
然后把运行时返回的"原始字节码"用它 `DispatchToBytecodeWithOptionalStarLookahead` 继续分发。
`Runtime_DebugBreakOnBytecode` 取**栈顶 JS 帧**，在 `debug_execution_mode() == kBreakpoints` 时调
`Debug::Break`；`kSideEffects` 时改走 `PerformSideEffectCheckAtBytecode`。

这里有**两个**入口，语义完全不同：
1. **按位置断点 / 步进**：走上面的字节码 handler → `Runtime_DebugBreakOnBytecode` → `Debug::Break`。
2. **函数入口断点（break at entry）**：走 `TF_BUILTIN(DebugBreakTrampoline)`
   （[`src/builtins/builtins-internal-gen.cc:84`](../../../v8/src/builtins/builtins-internal-gen.cc#L84)，CSA 实现）。这个 builtin 先调外部 C 函数
   `DebugBreakAtEntry`（`ExternalReference::debug_break_at_entry_function`）判断该 SFI 是否要求入口停，
   要求则 `CallRuntime(Runtime::kDebugBreakAtEntry)`（`:114`）→ 落到
   `Runtime_DebugBreakAtEntry`（[`src/runtime/runtime-debug.cc:149`](../../../v8/src/runtime/runtime-debug.cc#L149)）→ `Debug::Break`。
   前提是目标 JSFunction 的 code 已经被换成 trampoline 本身。

**谁在机器码里"call" `Debug::Break`？** 严格说：**没有**。机器码（无论 Ignition handler 还是
baseline/优化代码）里都没有指向 `Debug::Break` 的调用。所有进入点都是
"机器码 → runtime 函数（C++）→ `Debug::Break`"两跳。全树对 `Debug::Break` 的调用点只有两处，
都在 `runtime-debug.cc`：`:97`（按字节码命中）与 `:165`（入口命中）。

真正由**机器码直接探查**的是**函数调用钩子**：

**关键锚点**：
- `DEBUG_BREAK_BYTECODE_LIST` @ [src/interpreter/interpreter-generator.cc:3282](../../../v8/src/interpreter/interpreter-generator.cc#L3282)
- `Runtime::kDebugBreakOnBytecode` @ [src/interpreter/interpreter-generator.cc:3276](../../../v8/src/interpreter/interpreter-generator.cc#L3276)
- `Runtime_DebugBreakOnBytecode` @ [src/runtime/runtime-debug.cc:80](../../../v8/src/runtime/runtime-debug.cc#L80)
- `Debug::Break` @ [src/runtime/runtime-debug.cc:97](../../../v8/src/runtime/runtime-debug.cc#L97)
- `TF_BUILTIN` @ [src/builtins/builtins-internal-gen.cc:84](../../../v8/src/builtins/builtins-internal-gen.cc#L84)
- `Runtime::kDebugBreakAtEntry` @ [src/builtins/builtins-internal-gen.cc:114](../../../v8/src/builtins/builtins-internal-gen.cc#L114)
- `Runtime_DebugBreakAtEntry` @ [src/runtime/runtime-debug.cc:149](../../../v8/src/runtime/runtime-debug.cc#L149)
- `Debug::Break` @ [src/runtime/runtime-debug.cc:165](../../../v8/src/runtime/runtime-debug.cc#L165)
- `Debug::InstallDebugBreakTrampoline` @ [src/debug/debug.cc:2145](../../../v8/src/debug/debug.cc#L2145)
- `DebugBreakTrampoline` @ [src/builtins/builtins-definitions.h:472](../../../v8/src/builtins/builtins-definitions.h#L472)
- `Runtime_HandleDebuggerStatement` @ [src/interpreter/interpreter-generator.cc:3263](../../../v8/src/interpreter/interpreter-generator.cc#L3263)
- `Debug::OnDebugBreak` @ [src/debug/debug.cc:2995](../../../v8/src/debug/debug.cc#L2995)
- `Debug::CheckBreakPoint` @ [src/debug/debug.cc:1103](../../../v8/src/debug/debug.cc#L1103)

**为什么这么设计**：把"命中判定"放在 runtime 里，意味着**命中路径是一条慢路径**：
一次 C++ 调用 + `HandleScope` + 可能对条件表达式求值（`Debug::CheckBreakPoint` 里
`break_point->condition()->length()` 非空就去 `DebugEvaluate::Local`）。这对"没有断点时的正常执行"
是有利的——没有断点时字节码里根本没有 `DebugBreakN`，零开销；只有被"打洞"的函数慢。
`TF_BUILTIN(DebugBreakTrampoline)` 的注释（[`src/debug/debug.cc:2237-2240`](../../../v8/src/debug/debug.cc#L2237-L2240)）说明了它的另一层取舍：
把 code 换成 trampoline 会**绕过 CompileLazy**，所以必须在换之前手动把函数编译出来。

**常见误解**：以为 `Debugger` 语句和断点是同一条路。不是：
`debugger;` 编译成 `Bytecode::kDebugger` 字节码，handler 直接
`CallRuntime(Runtime::kHandleDebuggerStatement)`（[`interpreter-generator.cc:3263`](../../../v8/src/interpreter/interpreter-generator.cc#L3263)，
Sparkplug 侧对应 `BaselineCompiler::VisitDebugger` @ [src/baseline/baseline-compiler.cc:3464](../../../v8/src/baseline/baseline-compiler.cc#L3464)），
它的语义是"如果断点开着就停"，与某个具体 breakpoint id 无关；
而位置断点必须走 `DebugBreakN` + `DebugInfo::break_points_` 查表。

### 3.3 断点落在未编译函数上 / 落在优化帧上

**做什么（未编译）**：`Debug::SetBreakPointForScript` 一开始就要拿 SFI，
而惰性函数可能连 SFI 都还没有（顶层函数被 GC 掉了）。`FindInnermostContainingFunctionInfo`
（[`src/debug/debug.cc:2528`](../../../v8/src/debug/debug.cc#L2528)）因此是个**循环**：找候选 SFI → 找不到就 `CompileTopLevel` 再来一轮；
找到后若 `iteration > 1`（说明是刚被编译出来的，还没有 JSFunction 引用它），
就直接 `CreateBreakInfo` 绕过 `PrepareFunctionForDebugExecution`。
真正"编译"发生在 `Debug::EnsureBreakInfo`（`:2578`）里：若 `!is_compiled()`，调
`Compiler::Compile(isolate_, shared, Compiler::CLEAR_EXCEPTION, &is_compiled_scope, CreateSourcePositions{true})`（`:2603`）。
注意 `CreateSourcePositions{true}`——普通惰性编译默认不建源码位置表（[`src/codegen/compiler.h:90-91`](../../../v8/src/codegen/compiler.h#L90-L91) 的默认实参是 `false`），
但下断点必须建，否则 `FindBreakablePosition` 无从折算位置。

**做什么（优化帧）**：`Debug::PrepareFunctionForDebugExecution`（[`src/debug/debug.cc:2068`](../../../v8/src/debug/debug.cc#L2068)）是唯一的
"准备"闸门，顺序是：
1. 若还没为 break info 做过 deopt：`CanBreakAtEntry()` 为真就 `Deoptimizer::DeoptimizeAll` +
   `DiscardAllBaselineCode`（防止该函数被内联在任意位置），否则 `DeoptimizeFunction(shared)`；
2. 非入口断点：断言 `HasBytecodeArray() && !HasBaselineCode()`，然后
   `SharedFunctionInfo::InstallDebugBytecode` 装 instrumented 副本，再用
   `RedirectActiveFunctions`（`Mode::kUseDebugBytecode`）遍历**所有线程（含 archived threads）的活动帧**
   把 PC 重定向到新副本；
3. 入口断点：`InstallDebugBreakTrampoline`；
4. 记 `prepared_for_debug_execution` 标志，副作用模式还额外 `ApplySideEffectChecks`。

**结论**：
- **断点落在未编译函数上**：会被**立即编译成 Ignition 字节码**（带源码位置表），
  不会编成机器码；这个编译是同步的、发生在设置断点的调用里。
- **优化帧上还能不能设断点**：**能设（源码级），但一设就 deopt**，而且设完之后该函数
  在断点存在期间**不会再被优化**（也不会被 Sparkplug 编译）。所以"在优化代码上命中断点"这件事
  在本树里不可能发生——`Debug::Break` 甚至用 `SBXCHECK(frame->is_unoptimized_js())`
  （[`src/debug/debug.cc:808`](../../../v8/src/debug/debug.cc#L808)）把它当硬约束。

**关键锚点**：
- `Compiler::Compile` @ [src/debug/debug.cc:2603](../../../v8/src/debug/debug.cc#L2603)
- `Debug::PrepareFunctionForDebugExecution` @ [src/debug/debug.cc:2068](../../../v8/src/debug/debug.cc#L2068)
- `Deoptimizer::DeoptimizeAll` @ [src/debug/debug.cc:2091](../../../v8/src/debug/debug.cc#L2091)
- `Debug::DeoptimizeFunction` @ [src/debug/debug.cc:2059](../../../v8/src/debug/debug.cc#L2059)
- `Debug::DiscardBaselineCode` @ [src/debug/debug.cc:2007](../../../v8/src/debug/debug.cc#L2007)
- `Debug::InstallDebugBreakTrampoline` @ [src/debug/debug.cc:2145](../../../v8/src/debug/debug.cc#L2145)
- `is_unoptimized_js` @ [src/debug/debug.cc:808](../../../v8/src/debug/debug.cc#L808)
- `Deoptimizer::DeoptimizeTopmostFrame` @ [src/debug/debug.cc:3307](../../../v8/src/debug/debug.cc#L3307)
- `Deoptimizer::DeoptimizeFunction` @ [src/deoptimizer/deoptimizer.cc:527](../../../v8/src/deoptimizer/deoptimizer.cc#L527)
- `LazyDeoptimizeReason` @ [src/deoptimizer/deoptimize-reason.h:129](../../../v8/src/deoptimizer/deoptimize-reason.h#L129)
- `SharedFunctionInfo::HasBreakInfo` @ [src/objects/shared-function-info.cc:320](../../../v8/src/objects/shared-function-info.cc#L320)
- `needs_check_on_function_call` @ [src/codegen/compiler.cc:1358](../../../v8/src/codegen/compiler.cc#L1358)
- `HasBreakInfo` @ [src/codegen/compiler.cc:1363](../../../v8/src/codegen/compiler.cc#L1363)
- `CanCompileWithBaseline` @ [src/baseline/baseline.cc:22](../../../v8/src/baseline/baseline.cc#L22)
- `HasBreakInfo` @ [src/baseline/baseline.cc:43](../../../v8/src/baseline/baseline.cc#L43)
- `Debug::DeoptimizeFunction` @ [src/runtime/runtime-debug.cc:628](../../../v8/src/runtime/runtime-debug.cc#L628)

**为什么这么设计**：优化代码里 source position 与"可停点"不再一一对应（内联、消除、调度、
寄存器化后没有可读的帧内变量），而断点语义要求"停在某个 source position，并且此时能看到
那个位置的变量"。所以唯一自洽的做法是**把帧退回可解释形态再停**。
`Debug::HandleDebugBreak`（[`src/debug/debug.cc:3292`](../../../v8/src/debug/debug.cc#L3292)）的注释把理由写得很直白：
"A debugger pause can execute arbitrary JS and mutate heap state, so deoptimize the topmost
optimized JS frame to discard load-eliminated state."（注释就在 `:3307` 的
`DeoptimizeTopmostFrame` 上方几行）。这里连着 FLOW-05 的 deopt 机制：调试器用的是
"lazy deopt + 标记失效"那条路，最终由 `Deoptimizer::DoComputeOutputFrames`
（[`src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718)，即 `H-TIERING-TO-DEBUG`）重建未优化帧。

代价也是明摆着的：`DiscardBaselineCode` 里有一句
`// TODO(v8:11429): Avoid this heap walk somehow.`——为了把指向该 SFI 的 JSFunction 的 code
改回 `InterpreterEntryTrampoline`，它对**整个堆**做 `HeapObjectIterator`。
`InstallDebugBreakTrampoline` 同样对全堆扫一遍（为了找所有需要换 code 的函数与 accessor pair）。

**常见误解**：两个。
① 以为"下断点会导致函数变慢"是因为断点本身；其实真正的一次性代价是
**deopt + 丢掉 baseline + 全堆扫描 + 复制字节码**，之后的持续代价才是每次命中走 runtime。
② 以为 `DeoptimizeFunction(shared)` 只影响这一个函数；代码里特意区分了 `CanBreakAtEntry()`
分支用 `DeoptimizeAll`——因为入口断点要处理"该函数被内联进别的优化代码"的情况，
只 deopt 它自己不解决问题。

### 3.4 步进：洪泛断点 + 帧计数，不用单步陷阱

**做什么**：`Debug::PrepareStep(step_action)`（[`src/debug/debug.cc:1632`](../../../v8/src/debug/debug.cc#L1632)）根据当前停下的帧与
`StepAction`（`StepOver`/`StepInto`/`StepOut`，定义在 [`src/debug/debug.h:40-47`](../../../v8/src/debug/debug.h#L40-L47)）决定"下一步怎么停"：
- 取当前 `break_frame_id()` 对应的帧，算 `CurrentFrameCount()`；
- 若最内层是 builtin 或非 JS，直接降级成 `StepOut`（必要时先 deopt）；
- 记录 `last_statement_position_` / `last_bytecode_offset_` / `last_frame_count_`；
- 若该位置本身就是 return/suspend，`StepOut`；blackboxed 函数里的 `StepOver` 也降级成 `StepOut`；
- 然后 `FloodWithOneShot(shared)`。

`Debug::FloodWithOneShotIncludingBlackboxed`（`:1447`）是"洪泛"本体：
遍历该函数的**每一个** break location，`it.SetDebugBreak()` 全部打成断点
（`returns_only` 为真时只打 return/suspend）。之后命中由 `Debug::IsTargetStepFrame`
（`:3090`）按帧计数过滤：`StepOver` 只在 `frame_count <= target_frame_count_` 时停，
`StepInto` 一律停，`StepOut` 只在 `frame_count <= target_frame_count_` 时停。

**跨函数 StepInto 靠什么触发**：靠**函数调用钩子**，不是靠洪水。
`Debug::UpdateHookOnFunctionCall`（`:3262`）把 `hook_on_function_call_` 置位，
这个值通过 `ExternalReference::debug_hook_on_function_call_address`
（[`src/codegen/external-reference.cc:1503`](../../../v8/src/codegen/external-reference.cc#L1503)）暴露成一个内存字节；
`MacroAssembler::InvokeFunctionCode`（x64，[`src/codegen/x64/macro-assembler-x64.cc:4668`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4668)）在**每次
JS 调用**前 `cmpb` 这个字节，非 0 就跳到 deferred 的 `debug_hook` 标签（`:4733`），
调 `MacroAssembler::CallDebugOnFunctionCall`（`:4874`），后者内部
`CallRuntime(Runtime::kDebugOnFunctionCall)`（`:4913`）→
`Runtime_DebugOnFunctionCall`（[`src/runtime/runtime-debug.cc:619`](../../../v8/src/runtime/runtime-debug.cc#L619)）→ 先 `DeoptimizeFunction(shared)`
（`:628`），再按需 `PrepareStepIn(fun)`（`:640`）→ `Debug::PrepareStepIn`（[`src/debug/debug.cc:1526`](../../../v8/src/debug/debug.cc#L1526)）
→ `FloodWithOneShot`。Ignition 的 `ResumeGeneratorTrampoline` 也读同一个字节
（[`src/builtins/x64/builtins-x64.cc:869`](../../../v8/src/builtins/x64/builtins-x64.cc#L869) 的 `has_debug_resume_generator_check_offset`，
一个字节同时覆盖 hook 与 suspended generator 两种情况），另加
`Runtime_DebugPrepareStepInSuspendedGenerator`。

**关键锚点**：
- `Debug::PrepareStep` @ [src/debug/debug.cc:1632](../../../v8/src/debug/debug.cc#L1632)
- `Debug::FloodWithOneShot` @ [src/debug/debug.cc:1440](../../../v8/src/debug/debug.cc#L1440)
- `Debug::FloodWithOneShotIncludingBlackboxed` @ [src/debug/debug.cc:1447](../../../v8/src/debug/debug.cc#L1447)
- `Debug::IsTargetStepFrame` @ [src/debug/debug.cc:3090](../../../v8/src/debug/debug.cc#L3090)
- `Debug::UpdateHookOnFunctionCall` @ [src/debug/debug.cc:3262](../../../v8/src/debug/debug.cc#L3262)
- `Debug::SetBreakOnNextFunctionCall` @ [src/debug/debug.cc:1510](../../../v8/src/debug/debug.cc#L1510)
- `Debug::PrepareStepIn` @ [src/debug/debug.cc:1526](../../../v8/src/debug/debug.cc#L1526)
- `Runtime_DebugOnFunctionCall` @ [src/runtime/runtime-debug.cc:619](../../../v8/src/runtime/runtime-debug.cc#L619)
- `PrepareStepIn` @ [src/runtime/runtime-debug.cc:640](../../../v8/src/runtime/runtime-debug.cc#L640)
- `ExternalReference::debug_hook_on_function_call_address` @ [src/codegen/external-reference.cc:1503](../../../v8/src/codegen/external-reference.cc#L1503)
- `debug_hook_on_function_call_address` @ [src/codegen/x64/macro-assembler-x64.cc:4687](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4687)
- `MacroAssembler::CallDebugOnFunctionCall` @ [src/codegen/x64/macro-assembler-x64.cc:4874](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4874)
- `Runtime::kDebugOnFunctionCall` @ [src/codegen/x64/macro-assembler-x64.cc:4913](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4913)
- `Runtime::kDebugOnFunctionCall` @ [src/builtins/x64/builtins-x64.cc:1027](../../../v8/src/builtins/x64/builtins-x64.cc#L1027) (x64，ResumeGeneratorTrampoline 内)
- `IsolateData::has_debug_resume_generator_check_offset` @ [src/builtins/x64/builtins-x64.cc:869](../../../v8/src/builtins/x64/builtins-x64.cc#L869)
- `Debug::ContinueSteppingIfSkipped` @ [src/debug/debug.cc:3033](../../../v8/src/debug/debug.cc#L3033)
- `Debug::IsBlackboxed` @ [src/debug/debug.cc:3105](../../../v8/src/debug/debug.cc#L3105)
- `Debug::HandleDebugBreak` @ [src/debug/debug.cc:3292](../../../v8/src/debug/debug.cc#L3292)

**为什么这么设计**：硬件单步（x64 的 TF 标志）在 V8 里不可用——它会把单步语义绑死在 CPU 上，
而 V8 需要"跳过 blackboxed 函数""只在目标帧深度停""step over 时不进内联函数"这些**语义级**过滤，
用中断标志做不出来。洪泛 + 帧计数把"在哪停"完全变成**软件判定**，可以随便加规则
（blackboxing、`step_over_enters_functions_`、`ignore_step_into_function_`）。
代价是：被洪泛的函数每条可断位置都变成慢路径，且 `FloodWithOneShot` 会顺带把函数
`PrepareFunctionForDebugExecution`（也就是 deopt + 丢 baseline）。

**常见误解**：以为 `StepOver` 是靠"临时断点"实现的一次性技巧。实际是**每个可断位置都断**，
靠 `IsTargetStepFrame` 的帧计数把不想要的命中过滤掉——所以 step over 一个循环体时，
循环里每个语句的 `DebugBreakN` 都会被命中并判定一次，只是判定结果是不停。
另一个误解：以为跨函数 step into 要"提前知道下一个函数是谁"；实际是**调用点现场**才
`DeoptimizeFunction` + `PrepareStepIn`，这也是为什么钩子必须先 deopt（注释里
"Ensure that the callee will perform debug check on function call too"）。

### 3.5 Debug evaluate：为什么不能直接调 JS `eval`

**做什么**：断点上求值有三个入口：
`DebugEvaluate::Local`（[`src/debug/debug-evaluate.cc:83`](../../../v8/src/debug/debug-evaluate.cc#L83)，针对某个栈帧 + 可选的 inline frame index + scope index）、
`DebugEvaluate::Global`（`:47`）、`DebugEvaluate::WithTopmostArguments`（`:136`，入口断点用，
此时帧还没有上下文，只能拿到实参）。`Local` 的骨架是：
`ContextBuilder` 把栈上/上下文里的变量**物化**成一个对象 → 构造一条"debug-evaluate context chain"
→ `DebugEvaluate::Evaluate`（`:185`）→ `Compiler::GetFunctionFromEval`
（[`src/codegen/compiler.cc:3547`](../../../v8/src/codegen/compiler.cc#L3547)，注意 `ParsingWhileDebugging::kYes`）→ `Execution::Call`。

**关键锚点**：
- `DebugEvaluate::Local` @ [src/debug/debug-evaluate.cc:83](../../../v8/src/debug/debug-evaluate.cc#L83)
- `DebugEvaluate::WithTopmostArguments` @ [src/debug/debug-evaluate.cc:136](../../../v8/src/debug/debug-evaluate.cc#L136)
- `DebugEvaluate::Evaluate` @ [src/debug/debug-evaluate.cc:185](../../../v8/src/debug/debug-evaluate.cc#L185)
- `Compiler::GetFunctionFromEval` @ [src/codegen/compiler.cc:3547](../../../v8/src/codegen/compiler.cc#L3547)
- `DebugEvaluate::Local` @ [src/debug/debug.cc:1131](../../../v8/src/debug/debug.cc#L1131)
- `DebugEvaluate::WithTopmostArguments` @ [src/debug/debug.cc:1124](../../../v8/src/debug/debug.cc#L1124)
- `Debug::CheckBreakPoint` @ [src/debug/debug.cc:1103](../../../v8/src/debug/debug.cc#L1103)
- `Coverage::SelectMode` @ [src/debug/debug-coverage.cc:836](../../../v8/src/debug/debug-coverage.cc#L836)

**为什么这么设计**（这是本文最值得记的一处）：直接在断点处跑 `eval(src)` 会得到**错误的可见性**。
原因在 `ContextBuilder` 构造函数的长注释里：调试器看到的作用域链是"运行时上下文链"，
但优化/解释器可以把一部分局部变量放在**栈上**（不物化），而 `eval` 只能看到上下文里的变量。
所以 V8 构造了一条假的上下文链：
- 每个"栈上声明了变量"的作用域，先用 `ScopeIterator::ScopeObject(Mode::STACK)` 物化成对象，
  再包一层 debug-evaluate context；
- 从函数作用域到 native context 之间，只解析**保证不会被栈上变量遮蔽**的名字，
  实现方式是给这些 ScopeInfo 挂**黑名单**（`EnsureLocalsBlockList`）；
- `Context::Lookup` 对 debug-evaluate context 有专门处理：先查物化对象，再查原上下文，
  见到 debug-evaluate context 之后才开始检查黑名单。

此外两个必须"另起一套"的理由：② 求值本身会执行任意 JS，所以 `Local` 一开始就
`DisableBreak`，否则求值里的函数调用会再次触发断点/步进；③ CDP 的 `throwOnSideEffect`
要求"只读求值"，这靠 `StartSideEffectCheckMode` / `PerformanceSideEffectCheck` 那套
（`ApplySideEffectChecks` 会给字节码打 `RequiresRuntimeCheck` 洞），本质上是把
`DebugInfo::ExecutionMode` 切到 `kSideEffects`——同一个 instrumented 字节码机制，第二种用法。

条件断点也走这条路：`Debug::CheckBreakPoint`（`:1103`）在条件非空时调
`DebugEvaluate::Local(..., throw_on_side_effect=false)`（`:1131`），异常会被吞掉并 `clear_exception`。

**常见误解**：以为 `evaluateOnCallFrame` 是 Inspector 自己实现的表达式求值器。
它在 `V8DebuggerAgentImpl::evaluateOnCallFrame`（[`src/inspector/v8-debugger-agent-impl.cc:1709`](../../../v8/src/inspector/v8-debugger-agent-impl.cc#L1709)）
里只是构造 `InjectedScript::CallFrameScope`，最终仍然落到 `v8::debug` / `DebugEvaluate`。
Inspector 层不解析 JS，它只是把 CDP 的 `callFrameId` 翻译成 `(frame_id, inlined_index, scope_index)`。

### 3.6 Inspector：协议怎么被分派，以及它和 Debugger 的分层

**做什么**：三条主线。
① **上下文注册**：`V8InspectorImpl::contextCreated`（[`src/inspector/v8-inspector-impl.cc:296`](../../../v8/src/inspector/v8-inspector-impl.cc#L296)）
建 `InspectedContext`、登记 `contextId → contextGroupId` 与 `uniqueId → contextId`，
然后 `forEachSession` 对同 group 的每个 session 调
`session->runtimeAgent()->addBindings(context)` 与 `reportExecutionContextCreated(context)`。
② **domain 接线**：每个 `V8InspectorSessionImpl` 在构造时（[`v8-inspector-session-impl.cc:110-155`](../../../v8/src/inspector/v8-inspector-session-impl.cc#L110-L155)）
建 6 个 agent，并用生成的 `protocol::<Domain>::Dispatcher::wire(&m_dispatcher, agent)` 把它们挂到
同一个 `UberDispatcher`（`m_dispatcher`）上。`Profiler` / `HeapProfiler` / `Schema` 三个 domain
只在 `m_clientTrustLevel == V8Inspector::kFullyTrusted` 时接线（`:144`/`:148`/`:153`）。
③ **消息分派**：`V8InspectorSessionImpl::dispatchProtocolMessage`
（[`src/inspector/v8-inspector-session-impl.cc:398`](../../../v8/src/inspector/v8-inspector-session-impl.cc#L398)）→ 若是 JSON 先 `ConvertToCBOR`（失败就回
`ParseError` 通知）→ 构造 `v8_crdtp::Dispatchable`（`:432`）→ `m_dispatcher.Dispatch(dispatchable)`
（`:446`）→ `UberDispatcher::Dispatch`
（[`third_party/inspector_protocol/crdtp/dispatch.cc:546`](../../../v8/third_party/inspector_protocol/crdtp/dispatch.cc#L546)）按 `"Domain.command"` 的
`DotIdx` 拆开，在 `dispatchers_` 里查表，命中就 `dispatcher->Dispatch(command, dispatchable)`，
否则走 fallthrough 或 `SendMethodNotFound`。

**Debugger 的分层**（这是"Inspector vs Debugger"的实际边界）：
- **Inspector 层**（`src/inspector/`）：CDP 语义、domain/v 方法、`RemoteObject` 序列化、
  `InjectedScript`、`scriptId ↔ Script` 映射、blackboxing 规则、pause 消息循环。
- **v8::debug 层**（`src/debug/`）：`Debug` 单例（真正的断点表、步进状态、`DebugInfo` 集合）、
  `DebugDelegate` 回调接口、`ScopeIterator`、`Coverage`。
- 两层唯一耦合点是 **`DebugDelegate`**：`V8Debugger` 同时继承
  `v8::debug::DebugDelegate`（[`src/inspector/v8-debugger.h:56`](../../../v8/src/inspector/v8-debugger.h#L56)），在
  `V8Debugger::enable`（[`src/inspector/v8-debugger.cc:104`](../../../v8/src/inspector/v8-debugger.cc#L104)）里
  `v8::debug::SetDebugDelegate(m_isolate, this)`（`:107`），
  `disable()` 里置回 `nullptr`（`:146`）。
  断点命中时 `Debug::OnDebugBreak`（[`src/debug/debug.cc:2995`](../../../v8/src/debug/debug.cc#L2995)）最后调
  `debug_delegate_->BreakProgramRequested(...)`（`:3027`）→
  `V8Debugger::BreakProgramRequested`（[`src/inspector/v8-debugger.cc:716`](../../../v8/src/inspector/v8-debugger.cc#L716)）→
  `V8Debugger::handleProgramBreak`（`:490`）→ 通知各 session 的 debugger agent 并发 pause 事件。

断点的**设置方向**则是反向的、不经过 delegate：
`V8DebuggerAgentImpl::setBreakpointImpl`（[`src/inspector/v8-debugger-agent-impl.cc:1201`](../../../v8/src/inspector/v8-debugger-agent-impl.cc#L1201)）
→ `V8DebuggerScript::setBreakpoint`（[`src/inspector/v8-debugger-script.cc:176`](../../../v8/src/inspector/v8-debugger-script.cc#L176)）
→ `Script::SetBreakpoint`（[`src/debug/debug-interface.cc:796`](../../../v8/src/debug/debug-interface.cc#L796)）
→ `Debug::SetBreakPointForScript`（[`src/debug/debug-interface.cc:804`](../../../v8/src/debug/debug-interface.cc#L804)）。

**关键锚点**：
- `V8InspectorImpl::contextCreated` @ [src/inspector/v8-inspector-impl.cc:296](../../../v8/src/inspector/v8-inspector-impl.cc#L296)
- `V8InspectorImpl::connectImpl` @ [src/inspector/v8-inspector-impl.cc:225](../../../v8/src/inspector/v8-inspector-impl.cc#L225)
- `V8InspectorSessionImpl::dispatchProtocolMessage` @ [src/inspector/v8-inspector-session-impl.cc:398](../../../v8/src/inspector/v8-inspector-session-impl.cc#L398)
- `v8_crdtp::Dispatchable` @ [src/inspector/v8-inspector-session-impl.cc:432](../../../v8/src/inspector/v8-inspector-session-impl.cc#L432)
- `UberDispatcher::Dispatch` @ [src/inspector/v8-inspector-session-impl.cc:446](../../../v8/src/inspector/v8-inspector-session-impl.cc#L446)
- `UberDispatcher::Dispatch` @ [third_party/inspector_protocol/crdtp/dispatch.cc:546](../../../v8/third_party/inspector_protocol/crdtp/dispatch.cc#L546)
- `protocol::Debugger::Dispatcher::wire` @ [src/inspector/v8-inspector-session-impl.cc:135](../../../v8/src/inspector/v8-inspector-session-impl.cc#L135)
- `protocol::Profiler::Dispatcher::wire` @ [src/inspector/v8-inspector-session-impl.cc:144](../../../v8/src/inspector/v8-inspector-session-impl.cc#L144)
- `protocol::HeapProfiler::Dispatcher::wire` @ [src/inspector/v8-inspector-session-impl.cc:148](../../../v8/src/inspector/v8-inspector-session-impl.cc#L148)
- `InspectedContext::InspectedContext` @ [src/inspector/inspected-context.cc:69](../../../v8/src/inspector/inspected-context.cc#L69)
- `V8Debugger::enable` @ [src/inspector/v8-debugger.cc:104](../../../v8/src/inspector/v8-debugger.cc#L104)
- `BreakProgramRequested` @ [src/debug/debug.cc:3027](../../../v8/src/debug/debug.cc#L3027)
- `V8Debugger::BreakProgramRequested` @ [src/inspector/v8-debugger.cc:716](../../../v8/src/inspector/v8-debugger.cc#L716)
- `V8Debugger::handleProgramBreak` @ [src/inspector/v8-debugger.cc:490](../../../v8/src/inspector/v8-debugger.cc#L490)
- `V8DebuggerAgentImpl::enableImpl` @ [src/inspector/v8-debugger-agent-impl.cc:494](../../../v8/src/inspector/v8-debugger-agent-impl.cc#L494)
- `V8DebuggerAgentImpl::setBreakpointImpl` @ [src/inspector/v8-debugger-agent-impl.cc:1201](../../../v8/src/inspector/v8-debugger-agent-impl.cc#L1201)
- `V8DebuggerScript::setBreakpoint` @ [src/inspector/v8-debugger-script.cc:176](../../../v8/src/inspector/v8-debugger-script.cc#L176)
- `Script::SetBreakpoint` @ [src/debug/debug-interface.cc:796](../../../v8/src/debug/debug-interface.cc#L796)
- `Debug::SetBreakPointForScript` @ [src/debug/debug-interface.cc:804](../../../v8/src/debug/debug-interface.cc#L804)
- `SetDebugDelegate` @ [src/debug/debug-interface.cc:1148](../../../v8/src/debug/debug-interface.cc#L1148)
- `SetDebugDelegate` @ [src/debug/debug-interface.h:349](../../../v8/src/debug/debug-interface.h#L349)
- `DebugDelegate` @ [src/debug/debug-interface.h:299](../../../v8/src/debug/debug-interface.h#L299)
- `Debug::SetDebugDelegate` @ [src/debug/debug.cc:3237](../../../v8/src/debug/debug.cc#L3237)

**为什么这么设计**：把协议与调试核心切开，使 `v8::debug` 可以被非 Inspector 的嵌入方直接用
（Node.js 的 `inspector` 模块、`v8::debug::SetMessageHandler` 的老式 API），而不必拖入 CDP/JSON。
`dispatchProtocolMessage` 里的 `KeepSessionAliveScope` 与头文件注释
（[`src/inspector/v8-inspector-session-impl.h:84`](../../../v8/src/inspector/v8-inspector-session-impl.h#L84)）说明了一个实际坑：agent 回调里可能把
session 销毁，所以 session 生命周期要延后到 dispatch 完全退栈。
`m_clientTrustLevel` 门控 Profiler/HeapProfiler 则是安全边界：不完全可信的嵌入方
拿不到堆快照与 CPU profile。

**常见误解**：以为 `contextCreated` 之后协议就能分派了。不是——`contextCreated` 只登记上下文、
建 binding；分派能力来自 **session 构造时的 `wire`**，两者正交。
另一个误解：以为 CDP 消息是 JSON 直接解析的。V8 内部统一转成 **CBOR**（`Dispatchable`），
JSON 只是外部形态；`use_binary_protocol_` 状态位就是记录"这个 session 用过二进制协议"。

### 3.7 CPU profiler：采样采到什么，符号化在哪一步

**做什么**：分两步，跨线程。
**采样线程侧**：`SamplingEventsProcessor::Run`（[`src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308)）是
profiler 自己的 `Thread`（`"v8:ProfEvntProc"`）主循环。每轮：
`nextSampleTime = Now() + period_` → 反复 `ProcessOneSample()` 直到
`NoSamplesInQueue` 或超过 `nextSampleTime`（期间遇到 `FoundSampleForNextCodeEvent` 就
`ProcessCodeEvent()` 推进 code 事件游标）→ 等到点 → `sampler_->DoSample()`（`:361`）。
**它不做符号化**。

**被采样线程侧**：`Sampler::DoSample`（[`src/libsampler/sampler.cc:679`](../../../v8/src/libsampler/sampler.cc#L679)）在 `USE_SIGNALS`
平台上是 `SignalHandler::SendProfilingSignal`（`:683`）→ `pthread_kill(thread, SIGPROF)`（`:380`）。
信号处理器 `SignalHandler::HandleProfilerSignal`（`:436`）做三件事：
`FillRegisterState(context, &state)`（从 `ucontext_t` 抽 pc/sp/fp）→
`SamplerManager::instance()->DoSample(state)`（`:253`）→ 各个 sampler 的 `SampleStack`。
CPU profiler 的 `SampleStack` 是 `CpuSampler::SampleStack`（[`src/profiler/cpu-profiler.cc:42`](../../../v8/src/profiler/cpu-profiler.cc#L42)）：
先检查 isolate 锁与 `perThreadData_` 状态（不满足就记 `kIsolateNotLocked` 丢样本），
再 `processor_->StartTickSample()`（满了记 `kTickBufferFull` 丢弃），
然后 `sample->Init(isolate, regs, TickSample::kIncludeCEntryFrame, ...)`。

`TickSample::Init`（[`src/profiler/tick-sample.cc:167`](../../../v8/src/profiler/tick-sample.cc#L167)）才是"采什么"的答案：
它调 `GetStackSample` → `StackFrameIteratorForProfiler`（[`src/execution/frames.cc:547`](../../../v8/src/execution/frames.cc#L547)）
沿 fp 链走栈，把 **返回地址（PC）数组** 填进 `sample.stack[]`，同时记录
`pc = regs.pc`、`state`（JS / EXTERNAL / ...）、`context`。
所以**采到的是原始 PC + 原始栈帧地址，没有任何符号**。

**符号化**：发生在同一个 profiler 线程、但在 `ProcessOneSample` 里：
`SamplingEventsProcessor::ProcessOneSample` 取出一条 `TickSampleEventRecord` 后调
`SymbolizeAndAddToProfiles`（`:270`）→ `symbolizer_->SymbolizeTickSample(tick_sample)`
→ `Symbolizer::SymbolizeTickSample`（[`src/profiler/symbolizer.cc:84`](../../../v8/src/profiler/symbolizer.cc#L84)）。
后者用 `InstructionStreamMap::FindEntry`（[`src/profiler/profile-generator.cc:1051`](../../../v8/src/profiler/profile-generator.cc#L1051)）
把 PC 折成 `CodeEntry`（一个函数/内建/builtin 的身份），
再用 `UnwindInlineStack`（[`src/profiler/symbolizer.cc:48`](../../../v8/src/profiler/symbolizer.cc#L48)）按该 code 的
`SourcePositionTable` 把**内联帧**展开，得到 `ProfileStackTrace`，
最后 `CpuProfilesCollection::AddPathToCurrentProfiles`
（[`src/profiler/profile-generator.cc:1242`](../../../v8/src/profiler/profile-generator.cc#L1242)）累加到 `ProfileNode` 树上。

**为什么要按 `order` 对齐 code 事件**：采样时 PC 可能落在一个"刚创建、事件还没被处理"的
Code 对象里。`Run` 里 `ProcessOneSample` 只在
`record->order == last_processed_code_event_id_` 时才处理该样本，否则先 `ProcessCodeEvent`
推进到对应时刻——这是"先有 code 事件（该地址属于哪个函数），后有样本"的因果顺序保证。

**关键锚点**：
- `SamplingEventsProcessor::Run` @ [src/profiler/cpu-profiler.cc:308](../../../v8/src/profiler/cpu-profiler.cc#L308)
- `sampler_->DoSample` @ [src/profiler/cpu-profiler.cc:361](../../../v8/src/profiler/cpu-profiler.cc#L361)
- `CpuSampler` @ [src/profiler/cpu-profiler.cc:35](../../../v8/src/profiler/cpu-profiler.cc#L35)
- `SampleStack` @ [src/profiler/cpu-profiler.cc:42](../../../v8/src/profiler/cpu-profiler.cc#L42)
- `sampler_->Start` @ [src/profiler/cpu-profiler.cc:145](../../../v8/src/profiler/cpu-profiler.cc#L145)
- `SamplingEventsProcessor::SymbolizeAndAddToProfiles` @ [src/profiler/cpu-profiler.cc:270](../../../v8/src/profiler/cpu-profiler.cc#L270)
- `Symbolizer::SymbolizeTickSample` @ [src/profiler/symbolizer.cc:84](../../../v8/src/profiler/symbolizer.cc#L84)
- `UnwindInlineStack` @ [src/profiler/symbolizer.cc:48](../../../v8/src/profiler/symbolizer.cc#L48)
- `InstructionStreamMap::FindEntry` @ [src/profiler/profile-generator.cc:1051](../../../v8/src/profiler/profile-generator.cc#L1051)
- `CpuProfilesCollection::AddPathToCurrentProfiles` @ [src/profiler/profile-generator.cc:1242](../../../v8/src/profiler/profile-generator.cc#L1242)
- `TickSample::Init` @ [src/profiler/tick-sample.cc:167](../../../v8/src/profiler/tick-sample.cc#L167)
- `StackFrameIteratorForProfiler` @ [src/execution/frames.cc:547](../../../v8/src/execution/frames.cc#L547)
- `Sampler::Start` @ [src/libsampler/sampler.cc:654](../../../v8/src/libsampler/sampler.cc#L654)
- `SignalHandler::IncreaseSamplerCount` @ [src/libsampler/sampler.cc:658](../../../v8/src/libsampler/sampler.cc#L658)
- `SignalHandler::Install` @ [src/libsampler/sampler.cc:390](../../../v8/src/libsampler/sampler.cc#L390)
- `sigaction` @ [src/libsampler/sampler.cc:400](../../../v8/src/libsampler/sampler.cc#L400)
- `Sampler::DoSample` @ [src/libsampler/sampler.cc:679](../../../v8/src/libsampler/sampler.cc#L679)
- `SignalHandler::SendProfilingSignal` @ [src/libsampler/sampler.cc:683](../../../v8/src/libsampler/sampler.cc#L683)
- `pthread_kill` @ [src/libsampler/sampler.cc:380](../../../v8/src/libsampler/sampler.cc#L380)
- `SignalHandler::HandleProfilerSignal` @ [src/libsampler/sampler.cc:436](../../../v8/src/libsampler/sampler.cc#L436)
- `SamplerManager::DoSample` @ [src/libsampler/sampler.cc:253](../../../v8/src/libsampler/sampler.cc#L253)
- `Symbolizer` @ [src/profiler/symbolizer.h:17](../../../v8/src/profiler/symbolizer.h#L17)
- `CpuProfiler` @ [src/profiler/cpu-profiler.h:337](../../../v8/src/profiler/cpu-profiler.h#L337)
- `CpuProfiler::StartProfiling` @ [src/profiler/cpu-profiler.cc:675](../../../v8/src/profiler/cpu-profiler.cc#L675)
- `cpu_profiler_sampling_interval` @ [src/flags/flag-definitions.h:3192](../../../v8/src/flags/flag-definitions.h#L3192)

**为什么这么设计**：信号处理函数里能做的事极少（异步信号安全：不能分配、不能加锁、不能
走源码位置表）。所以采样路径只做"抄寄存器 + 走一遍 fp 链"，把一切昂贵工作（查 code map、
展开内联、累加节点）挪到普通线程上下文。`SamplingEventsProcessor::Run` 里那句
`SetCurrentIsolateScope isolate_scope(isolate_);` 就是为此——符号化要用到 trusted pointer table
之类的 isolate 级设施。信号安装则是**引用计数**的：`Sampler::Start` →
`IncreaseSamplerCount`，计数从 0→1 时 `Install()`（`sigaction(SIGPROF, ...)`），
减到 0 时 `Restore()` 换回 `old_signal_handler_`。这样 main isolate 的 `--prof` ticker 与
Inspector 起的 `CpuProfiler` 共享同一个进程级 handler。

**常见误解**：三个。
① 以为 `SamplingEventsProcessor::Run` 里做符号化。不做——它只做**节拍与顺序**；
符号化在它调用的 `ProcessOneSample → SymbolizeAndAddToProfiles` 里，只是恰好在同一个线程。
② 以为采到的是"函数名/符号"。采到的是 PC；函数身份是事后用 `InstructionStreamMap` 反查的。
③ 以为采样是"每个函数入口打点"（instrumentation）。完全不是——它是**异步定时中断**，
样本点与代码位置无关，这正是它能以近乎零侵入覆盖优化代码的原因。

### 3.8 Heap snapshot / allocation tracking / sampling heap profiler

**做什么（全量快照）**：`HeapProfiler::TakeSnapshot`（[`src/profiler/heap-profiler.cc:124`](../../../v8/src/profiler/heap-profiler.cc#L124)）
先置 `is_taking_snapshot_`，构造 `HeapSnapshot`，然后在
`heap()->stack().SetMarkerIfNeededAndCallback(...)` 里跑 `HeapSnapshotGenerator`
（`:135`）→ `HeapSnapshotGenerator::GenerateSnapshot`
（[`src/profiler/heap-snapshot-generator.cc:3931`](../../../v8/src/profiler/heap-snapshot-generator.cc#L3931)）。后者的骨架是：
`SafepointScope scope(isolate, kGlobalSafepointForSharedSpaceIsolate)`（`:3936`）→
`heap_->CollectAllAvailableGarbage(GarbageCollectionReason::kHeapProfiler)`（`:3947`）→
`heap_->CompleteSweepingFull(...)` → `AddSyntheticRootEntries` → `RecordScriptSources` →
`FillReferences()`（`:4039`，真正遍历对象图）→ `FillChildren`。
序列化成 JSON 由 `HeapSnapshotJSONSerializer::Serialize`（`:4064`）做。

**做什么（allocation tracking）**：`HeapProfiler::StartHeapObjectsTracking`
（[`heap-profiler.cc:258`](../../../v8/src/profiler/heap-profiler.cc#L258)）→ `new AllocationTracker`（`:267`）+
`heap()->AddHeapObjectAllocationTracker(this)`（`:268`）。
之后堆里每次分配都调回 `AllocationTracker::AllocationEvent`
（[`src/profiler/allocation-tracker.cc:190`](../../../v8/src/profiler/allocation-tracker.cc#L190)），由它记下地址/size/当前栈，
把"对象"与"分配它的 JS 栈"关联起来。它解决的是**"谁分配的"**，快照解决的是**"现在谁活着、谁引用谁"**。

**做什么（采样堆剖析）**：`HeapProfiler::StartSamplingHeapProfiler`（[`heap-profiler.cc:222`](../../../v8/src/profiler/heap-profiler.cc#L222)）
→ `SamplingHeapProfiler` 构造时往**所有空间**挂一个 `AllocationObserver`
（[`src/profiler/sampling-heap-profiler.cc:72`](../../../v8/src/profiler/sampling-heap-profiler.cc#L72) 的 `AddAllocationObserversToAllSpaces`）。
分配器每走 `interval_` 字节回调一次 `Observer::Step`
（[`src/profiler/sampling-heap-profiler.h:154`](../../../v8/src/profiler/sampling-heap-profiler.h#L154)）→ `SamplingHeapProfiler::SampleObject`
（`.cc:81`）。它用**统计采样**换低开销：不是每个对象都记，而是每 N 字节抽一个，
再用采样权重估计总量。

**关键锚点**：
- `HeapProfiler::TakeSnapshot` @ [src/profiler/heap-profiler.cc:124](../../../v8/src/profiler/heap-profiler.cc#L124)
- `HeapSnapshotGenerator::GenerateSnapshot` @ [src/profiler/heap-snapshot-generator.cc:3931](../../../v8/src/profiler/heap-snapshot-generator.cc#L3931)
- `SafepointScope` @ [src/profiler/heap-snapshot-generator.cc:3936](../../../v8/src/profiler/heap-snapshot-generator.cc#L3936)
- `CollectAllAvailableGarbage` @ [src/profiler/heap-snapshot-generator.cc:3947](../../../v8/src/profiler/heap-snapshot-generator.cc#L3947)
- `HeapSnapshotGenerator::FillReferences` @ [src/profiler/heap-snapshot-generator.cc:4039](../../../v8/src/profiler/heap-snapshot-generator.cc#L4039)
- `HeapSnapshotJSONSerializer::Serialize` @ [src/profiler/heap-snapshot-generator.cc:4064](../../../v8/src/profiler/heap-snapshot-generator.cc#L4064)
- `HeapProfiler::StartHeapObjectsTracking` @ [src/profiler/heap-profiler.cc:258](../../../v8/src/profiler/heap-profiler.cc#L258)
- `AllocationTracker` @ [src/profiler/heap-profiler.cc:267](../../../v8/src/profiler/heap-profiler.cc#L267)
- `AllocationTracker::AllocationEvent` @ [src/profiler/allocation-tracker.cc:190](../../../v8/src/profiler/allocation-tracker.cc#L190)
- `HeapProfiler::StartSamplingHeapProfiler` @ [src/profiler/heap-profiler.cc:222](../../../v8/src/profiler/heap-profiler.cc#L222)
- `Observer::Step` @ [src/profiler/sampling-heap-profiler.h:154](../../../v8/src/profiler/sampling-heap-profiler.h#L154)
- `SamplingHeapProfiler::SampleObject` @ [src/profiler/sampling-heap-profiler.cc:81](../../../v8/src/profiler/sampling-heap-profiler.cc#L81)
- `profile_heap_snapshot` @ [src/flags/flag-definitions.h:3274](../../../v8/src/flags/flag-definitions.h#L3274)
- `V8HeapProfilerAgentImpl::startTrackingHeapObjects` @ [src/inspector/v8-heap-profiler-agent-impl.cc:306](../../../v8/src/inspector/v8-heap-profiler-agent-impl.cc#L306)
- `V8HeapProfilerAgentImpl::takeHeapSnapshotNow` @ [src/inspector/v8-heap-profiler-agent-impl.cc:384](../../../v8/src/inspector/v8-heap-profiler-agent-impl.cc#L384)

**为什么这么设计**：快照必须是**一致**的（不能一边遍历一边有对象移动/回收），所以先做一次
full GC + 完成 sweeping，再进 safepoint，之后"从这里开始不许分配触发 GC"（代码注释明确写了
不能简单用 `DisallowGarbageCollection`，因为 `HeapObjectIterator` 自身会进 safepoint）。
代价是一次 stop-the-world。allocation tracking 相反：它挂在分配路径上，**运行期持续付出**
小代价，换来完整的分配时间线。sampling heap profiler 是二者的折中：也挂在分配路径上，
但用观察者按字节间隔抽样，代价与堆大小而非分配次数相关。

**常见误解**：以为 "snapshot" 与 "allocation profile" 是同一份数据的两种视图。
不是：`HeapSnapshot` 是**图**（nodes/edges，回答"谁引用谁"），`AllocationProfile` 是**树**
（`SerializeTraceTree` / `SerializeTraceNode` 那套，回答"哪条栈分配了多少字节"）；
前者要 GC + safepoint，后者只读 tracker 的记账。

### 3.9 三种观测范式：侵入机器码 / 定时中断 / 遍历堆

> 这是本文的核心对比节。三者的**代价形状**完全不同，选错工具就得不到想要的答案。
> 小标题沿用任务里的习惯说法「侵入机器码」，但本树实测**侵入点是字节码不是机器码**：
> 机器码层的 debug break slot 已在 `491d94dc335`（2017）删除，现在"侵入"体现为
> 复制并改写 `BytecodeArray` + deopt 掉所有机器码（详见 §3.1 与 §3.2 的常见误解）。

| 维度 | 断点 / 步进 | 采样 CPU profiler | Heap snapshot |
| --- | --- | --- | --- |
| 侵入点 | **改字节码**（`BytecodeArrayIterator::ApplyDebugBreak` 把原始字节码换成 `DebugBreakN`），并为此 **deopt + 丢 baseline + 复制字节码 + 重定向活动帧** | **定时信号**（`sigaction(SIGPROF)` + `pthread_kill`），代码本身一个字节都不改 | **遍历堆**（full GC + `CompleteSweepingFull` + `SafepointScope` + `FillReferences`） |
| 入口锚点 | `Debug::SetBreakPointForScript` @ [src/debug/debug.cc:1188](../../../v8/src/debug/debug.cc#L1188) | `SignalHandler::Install` @ [src/libsampler/sampler.cc:390](../../../v8/src/libsampler/sampler.cc#L390) | `HeapProfiler::TakeSnapshot` @ [src/profiler/heap-profiler.cc:124](../../../v8/src/profiler/heap-profiler.cc#L124) |
| 命中/触发锚点 | `Debug::Break` @ [src/debug/debug.cc:792](../../../v8/src/debug/debug.cc#L792) | `CpuSampler::SampleStack` @ [src/profiler/cpu-profiler.cc:42](../../../v8/src/profiler/cpu-profiler.cc#L42) | `HeapSnapshotGenerator::GenerateSnapshot` @ [src/profiler/heap-snapshot-generator.cc:3931](../../../v8/src/profiler/heap-snapshot-generator.cc#L3931) |
| 时间成本形态 | 一次性（准备）+ 每次命中的慢路径；准备成本与**堆大小**相关（全堆扫描） | 与采样频率线性；单次成本极低（抄寄存器 + 走栈） | 一次性 stop-the-world，与**堆大小**线性 |
| 是否会改变程序行为 | **会**：deopt、禁止优化/Sparkplug、字节码副本、可能改变 GC 时机 | 基本不会改语义，但会丢样本、可能被硬件沙箱 CHECK 拒绝 | 会触发 GC 与 sweeping（可观察副作用），但对象图不变 |
| 精度 | 精确到 source position / 字节码偏移，可条件求值 | 统计性：只有被采样到的 PC，"热点"是概率意义上的 | 精确到单个对象与引用边，但只有**某一瞬间** |
| 能与优化共存吗 | 不能（必须先 deopt，且存在断点期间不许优化） | 能（优化代码照样被采，符号化时用 code map 反查） | 能（快照本身触发 GC，但与 tier 无关） |
| 代价锚点证据 | `DiscardBaselineCode` 的 `TODO(v8:11429): Avoid this heap walk somehow`（[src/debug/debug.cc:2007](../../../v8/src/debug/debug.cc#L2007) 起的全堆 `HeapObjectIterator`） | `ProfilerStats::Reason::kIsolateNotLocked` / `kTickBufferFull` 两种丢弃原因（[src/profiler/cpu-profiler.cc:42](../../../v8/src/profiler/cpu-profiler.cc#L42) 起） | `CollectAllAvailableGarbage(GarbageCollectionReason::kHeapProfiler)` @ [src/profiler/heap-snapshot-generator.cc:3947](../../../v8/src/profiler/heap-snapshot-generator.cc#L3947) |

一句话选型：**要"这里到底发生了什么"用断点；要"时间花在哪"用采样；要"内存被谁占着"用快照。**
三者不可互相替代，也不共享任何基础设施——断点用 `DebugInfo`+字节码副本，
采样用 `Sampler`+`TickSample`，快照用 `HeapSnapshotGenerator`+`HeapEntry`。

### 3.10 Logging 与 Tracing：谁更重

**做什么**：两条独立的"事件外流"通道。
- **logging**（`src/logging/`）：`LOG(isolate, Call)` 宏（[`src/logging/log.h:78`](../../../v8/src/logging/log.h#L78)）在
  `v8_flags.log` 为真时调 `isolate->v8_file_logger()->Call`，最终写进 `v8.log` 文本；
  `LOG_CODE_EVENT(isolate, Call)`（[`log.h:83`](../../../v8/src/logging/log.h#L83)）条件更严——只有
  `logger->is_listening_to_code_events()` 才记，因为 code 事件量大。
  具体事件如 `V8FileLogger::CodeCreateEvent`（[`src/logging/log.cc:1514`](../../../v8/src/logging/log.cc#L1514)）、
  `V8FileLogger::ProcessDeoptEvent`（`:1717`）。
- **tracing**（`src/tracing/`）：`INTERNAL_TRACE_EVENT_ADD`（[`src/tracing/trace-event.h:181`](../../../v8/src/tracing/trace-event.h#L181)）
  先取/建 category 的 `uint8_t*` 使能位，**每个事件点先做一次廉价的使能判断**，
  真开启才调 `AddTraceEvent` → `AddTraceEventImpl`（[`trace-event.h:383`](../../../v8/src/tracing/trace-event.h#L383)）→
  `TraceEventHelper::GetTracingController()`（[`src/tracing/trace-event.cc:19`](../../../v8/src/tracing/trace-event.cc#L19)）→
  嵌入方 `v8::TracingController`。

**关键锚点**：
- `LOG` @ [src/logging/log.h:78](../../../v8/src/logging/log.h#L78)
- `LOG_CODE_EVENT` @ [src/logging/log.h:83](../../../v8/src/logging/log.h#L83)
- `V8FileLogger::SetUp` @ [src/logging/log.cc:2391](../../../v8/src/logging/log.cc#L2391)
- `V8FileLogger::CodeCreateEvent` @ [src/logging/log.cc:1514](../../../v8/src/logging/log.cc#L1514)
- `V8FileLogger::ProcessDeoptEvent` @ [src/logging/log.cc:1717](../../../v8/src/logging/log.cc#L1717)
- `Ticker` @ [src/logging/log.cc:1107](../../../v8/src/logging/log.cc#L1107)
- `Profiler::Engage` @ [src/logging/log.cc:1178](../../../v8/src/logging/log.cc#L1178)
- `INTERNAL_TRACE_EVENT_ADD` @ [src/tracing/trace-event.h:181](../../../v8/src/tracing/trace-event.h#L181)
- `AddTraceEventImpl` @ [src/tracing/trace-event.h:383](../../../v8/src/tracing/trace-event.h#L383)
- `TraceEventHelper` @ [src/tracing/trace-event.h:312](../../../v8/src/tracing/trace-event.h#L312)
- `TraceEventHelper::GetTracingController` @ [src/tracing/trace-event.cc:19](../../../v8/src/tracing/trace-event.cc#L19)
- `RCS_SCOPE` @ [src/logging/runtime-call-stats-scope.h:22](../../../v8/src/logging/runtime-call-stats-scope.h#L22)
- `prof` @ [src/flags/flag-definitions.h:4036](../../../v8/src/flags/flag-definitions.h#L4036)
- `prof_cpp` @ [src/flags/flag-definitions.h:4032](../../../v8/src/flags/flag-definitions.h#L4032)
- `log` @ [src/flags/flag-definitions.h:3985](../../../v8/src/flags/flag-definitions.h#L3985)
- `log_code` @ [src/flags/flag-definitions.h:3995](../../../v8/src/flags/flag-definitions.h#L3995)
- `prof_sampling_interval` @ [src/flags/flag-definitions.h:4028](../../../v8/src/flags/flag-definitions.h#L4028)
- `allow_natives_syntax` @ [src/flags/flag-definitions.h:3339](../../../v8/src/flags/flag-definitions.h#L3339)

**从代码结构判断谁的运行时开销更大**（不给数字）：
- tracing 的事件点成本是**常数级且可被关掉**：一次 `static` 变量读取 + 一次 `uint8_t` 判断；
  关闭时几乎是空语句。
- logging 的事件点是**追加入文件**：要格式化字符串、拼 JSON 片段、走 `LogFile`（可能带缓冲/加锁），
  且 `LOG_CODE_EVENT` 之外的 `LOG` 只被一个全局 bool 门控，**没有 per-category 的细粒度关闭**。
  所以 code 事件（每次编译/移动/回收都产生）在 `--log-code` 下是持续的大流量。
- 但 tracing **开 RCS 之后不便宜**：`CallStatsScopedTracer::AddEndTraceEvent`（[`src/tracing/trace-event.cc:25`](../../../v8/src/tracing/trace-event.cc#L25)）要把整个 runtime call stats 表 `Dump` 成 `TracedValue`；
  `RCS_SCOPE`（[`src/logging/runtime-call-stats-scope.h:22`](../../../v8/src/logging/runtime-call-stats-scope.h#L22)）在每个被埋点的函数入口构造
  `RuntimeCallTimerScope`，先判 `TracingFlags::is_runtime_stats_enabled()`。
- 结论（结构判断，非测量）：**默认关闭时 tracing < logging；开启 `--log-code` 时 logging 明显更重；
  开启 `disabled-by-default-v8.runtime_stats` 时 tracing 的单事件成本会跳一个量级。**

**常见误解**：以为 `--prof` 就是"CPU profiler"。不是：`--prof` 走的是
`log.cc` 的 `Ticker`（[`src/logging/log.cc:1107`](../../../v8/src/logging/log.cc#L1107)，本身是 `sampler::Sampler` 子类）
+ `Profiler`（[`log.cc:1054`](../../../v8/src/logging/log.cc#L1054)）+ `Profiler::Engage`（`:1178`），产出 `v8.log` 供外部脚本处理；
flag 定义里 `DEFINE_IMPLICATION(prof, prof_cpp)` 与 `DEFINE_IMPLICATION(prof, log_code)`
（[`src/flags/flag-definitions.h:4038-4039`](../../../v8/src/flags/flag-definitions.h#L4038-L4039)）说明它**必然**打开 `--prof-cpp` 与 `--log-code`，
而 `prof_cpp` 又在 `V8FileLogger::SetUp` 里 `CHECK(v8_flags.log)`。
Inspector 的 `Profiler.start`（[`src/inspector/v8-profiler-agent-impl.cc:287`](../../../v8/src/inspector/v8-profiler-agent-impl.cc#L287)）走的是
`profiler/cpu-profiler.cc` 的 `CpuProfiler` + `CpuProfilesCollection`，**不写 v8.log**。
两条路各自装 sampler，互不依赖。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Debug::Break` | [`src/debug/debug.cc:792`](../../../v8/src/debug/debug.cc#L792) | 断点/步进命中判定入口（本文 entry_anchor） |
| 2 | `Debug::SetBreakPointForScript` | [`src/debug/debug.cc:1188`](../../../v8/src/debug/debug.cc#L1188) | (script, source position) → 可断位置 |
| 3 | `Debug::SetBreakpoint` | [`src/debug/debug.cc:1164`](../../../v8/src/debug/debug.cc#L1164) | 单个 SFI 上落断点：规整位置 + 写表 + 重打洞 |
| 4 | `Debug::FindBreakablePosition` | [`src/debug/debug.cc:1223`](../../../v8/src/debug/debug.cc#L1223) | 把请求位置吸附到最近的可断字节码偏移 |
| 5 | `Debug::ApplyBreakPoints` | [`src/debug/debug.cc:1236`](../../../v8/src/debug/debug.cc#L1236) | 遍历 break_points_ 逐个打洞 |
| 6 | `Debug::FindInnermostContainingFunctionInfo` | [`src/debug/debug.cc:2528`](../../../v8/src/debug/debug.cc#L2528) | 惰性函数可能无 SFI，需按需编译外层 |
| 7 | `Debug::EnsureBreakInfo` | [`src/debug/debug.cc:2578`](../../../v8/src/debug/debug.cc#L2578) | 未编译则同步编译（带源码位置表） |
| 8 | `Debug::PrepareFunctionForDebugExecution` | [`src/debug/debug.cc:2068`](../../../v8/src/debug/debug.cc#L2068) | deopt + 丢 baseline + 装 debug 字节码 + 重定向帧 |
| 9 | `Debug::DiscardBaselineCode` | [`src/debug/debug.cc:2007`](../../../v8/src/debug/debug.cc#L2007) | 全堆扫描把 code 改回 InterpreterEntryTrampoline |
| 10 | `Debug::InstallDebugBreakTrampoline` | [`src/debug/debug.cc:2145`](../../../v8/src/debug/debug.cc#L2145) | 入口断点：换 JSFunction 的 code 为 trampoline |
| 11 | `Debug::PrepareStep` | [`src/debug/debug.cc:1632`](../../../v8/src/debug/debug.cc#L1632) | 步进语义：决定 StepOver/Into/Out 与洪泛范围 |
| 12 | `Debug::FloodWithOneShotIncludingBlackboxed` | [`src/debug/debug.cc:1447`](../../../v8/src/debug/debug.cc#L1447) | 步进靠"把每个可断位置都打成断点" |
| 13 | `Debug::PrepareStepIn` | [`src/debug/debug.cc:1526`](../../../v8/src/debug/debug.cc#L1526) | 调用点现场洪泛被调函数 |
| 14 | `Debug::UpdateHookOnFunctionCall` | [`src/debug/debug.cc:3262`](../../../v8/src/debug/debug.cc#L3262) | 置函数调用钩子字节（跨函数 step into 的前提） |
| 15 | `Debug::IsTargetStepFrame` | [`src/debug/debug.cc:3090`](../../../v8/src/debug/debug.cc#L3090) | 用帧计数过滤步进命中 |
| 16 | `Debug::CheckBreakPoint` | [`src/debug/debug.cc:1103`](../../../v8/src/debug/debug.cc#L1103) | 条件断点在此求值（走 DebugEvaluate::Local） |
| 17 | `Debug::OnDebugBreak` | [`src/debug/debug.cc:2995`](../../../v8/src/debug/debug.cc#L2995) | 唯一对外通知点：调 DebugDelegate |
| 18 | `Debug::HandleDebugBreak` | [`src/debug/debug.cc:3292`](../../../v8/src/debug/debug.cc#L3292) | 异常/调度/OOM 类断的公共入口，先 DeoptimizeTopmostFrame |
| 19 | `BreakIterator::GetDebugBreakType` | [`src/debug/debug.cc:534`](../../../v8/src/debug/debug.cc#L534) | 字节码 → DEBUG_BREAK_SLOT/AT_CALL/AT_RETURN/… |
| 20 | `BreakIterator::SetDebugBreak` | [`src/debug/debug.cc:562`](../../../v8/src/debug/debug.cc#L562) | 改写字节码的那一步 |
| 21 | `DEBUG_BREAK_SLOT` | [`src/debug/debug.h:61`](../../../v8/src/debug/debug.h#L61) | 枚举名仍在，但描述的是字节码可断位置而非机器码 slot |
| 22 | `BytecodeArrayIterator::ApplyDebugBreak` | [`src/interpreter/bytecode-array-iterator.cc:123`](../../../v8/src/interpreter/bytecode-array-iterator.cc#L123) | 真正把 byte 换成 DebugBreak 变体 |
| 23 | `Bytecodes::GetDebugBreak` | [`src/interpreter/bytecodes.cc:148`](../../../v8/src/interpreter/bytecodes.cc#L148) | 原始字节码 → 对应 DebugBreak 变体（含 Wide 前缀） |
| 24 | `DEBUG_BREAK_BYTECODE_LIST` | [`src/interpreter/bytecodes.h:553`](../../../v8/src/interpreter/bytecodes.h#L553) | DebugBreak0..6 + Wide/ExtraWide 的清单 |
| 25 | `DEBUG_BREAK_BYTECODE_LIST` | [`src/interpreter/interpreter-generator.cc:3282`](../../../v8/src/interpreter/interpreter-generator.cc#L3282) | 批量生成 Ignition handler |
| 26 | `Runtime::kDebugBreakOnBytecode` | [`src/interpreter/interpreter-generator.cc:3276`](../../../v8/src/interpreter/interpreter-generator.cc#L3276) | handler 唯一动作：CallRuntime |
| 27 | `Runtime_DebugBreakOnBytecode` | [`src/runtime/runtime-debug.cc:80`](../../../v8/src/runtime/runtime-debug.cc#L80) | 按字节码命中后进 Debug::Break |
| 28 | `Debug::Break` | [`src/runtime/runtime-debug.cc:97`](../../../v8/src/runtime/runtime-debug.cc#L97) | 全树仅两处 Break 调用点之一 |
| 29 | `Runtime_DebugBreakAtEntry` | [`src/runtime/runtime-debug.cc:149`](../../../v8/src/runtime/runtime-debug.cc#L149) | 入口断点的 runtime 端 |
| 30 | `Runtime_DebugOnFunctionCall` | [`src/runtime/runtime-debug.cc:619`](../../../v8/src/runtime/runtime-debug.cc#L619) | 函数调用钩子的 runtime 端：先 deopt 再 PrepareStepIn |
| 31 | `TF_BUILTIN` | [`src/builtins/builtins-internal-gen.cc:84`](../../../v8/src/builtins/builtins-internal-gen.cc#L84) | DebugBreakTrampoline 是 CSA 写的，不是汇编 |
| 32 | `DebugBreakTrampoline` | [`src/builtins/builtins-definitions.h:472`](../../../v8/src/builtins/builtins-definitions.h#L472) | TFJ 类型，走 JS dispatch table |
| 33 | `MacroAssembler::CallDebugOnFunctionCall` | [`src/codegen/x64/macro-assembler-x64.cc:4874`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4874) | (x64) 唯一在机器码里"探查调试状态"的地方 |
| 34 | `MacroAssembler::DebugBreak` | [`src/codegen/x64/macro-assembler-x64.cc:5350`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L5350) | (x64) int3，仅用于编译器断言/调试钩子，不是用户断点 |
| 35 | `CanCompileWithBaseline` | [`src/baseline/baseline.cc:22`](../../../v8/src/baseline/baseline.cc#L22) | 有 break info 的函数禁止 Sparkplug 编译 |
| 36 | `needs_check_on_function_call` | [`src/codegen/compiler.cc:1358`](../../../v8/src/codegen/compiler.cc#L1358) | 有调用钩子时禁止优化 |
| 37 | `HasBreakInfo` | [`src/codegen/compiler.cc:1363`](../../../v8/src/codegen/compiler.cc#L1363) | 有断点时禁止优化 |
| 38 | `SharedFunctionInfo::InstallDebugBytecode` | [`src/objects/shared-function-info.cc:854`](../../../v8/src/objects/shared-function-info.cc#L854) | 复制字节码并设为活动数组 |
| 39 | `SharedFunctionInfo::HasBreakInfo` | [`src/objects/shared-function-info.cc:320`](../../../v8/src/objects/shared-function-info.cc#L320) | 优化/baseline 闸门共用的判据 |
| 40 | `Deoptimizer::DeoptimizeFunction` | [`src/deoptimizer/deoptimizer.cc:527`](../../../v8/src/deoptimizer/deoptimizer.cc#L527) | 调试触发的 lazy deopt 落点 |
| 41 | `Deoptimizer::DoComputeOutputFrames` | [`src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718) | H-TIERING-TO-DEBUG：重建未优化帧 |
| 42 | `JavaScriptFrame::GetFunctions` | [`src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628) | H-EXEC-TO-DEBUG：帧 → SFI 序列 |
| 43 | `DebugEvaluate::Local` | [`src/debug/debug-evaluate.cc:83`](../../../v8/src/debug/debug-evaluate.cc#L83) | 断点处求值：物化栈变量 + 假上下文链 |
| 44 | `DebugEvaluate::Evaluate` | [`src/debug/debug-evaluate.cc:185`](../../../v8/src/debug/debug-evaluate.cc#L185) | 经 GetFunctionFromEval + Execution::Call |
| 45 | `V8InspectorImpl::contextCreated` | [`src/inspector/v8-inspector-impl.cc:296`](../../../v8/src/inspector/v8-inspector-impl.cc#L296) | 上下文注册（不负责分派能力） |
| 46 | `V8InspectorSessionImpl::dispatchProtocolMessage` | [`src/inspector/v8-inspector-session-impl.cc:398`](../../../v8/src/inspector/v8-inspector-session-impl.cc#L398) | 协议分派入口（JSON→CBOR→Dispatchable） |
| 47 | `UberDispatcher::Dispatch` | [`third_party/inspector_protocol/crdtp/dispatch.cc:546`](../../../v8/third_party/inspector_protocol/crdtp/dispatch.cc#L546) | 按 "Domain.command" 查表分发 |
| 48 | `protocol::Debugger::Dispatcher::wire` | [`src/inspector/v8-inspector-session-impl.cc:135`](../../../v8/src/inspector/v8-inspector-session-impl.cc#L135) | domain → agent 的接线点 |
| 49 | `V8Debugger::enable` | [`src/inspector/v8-debugger.cc:104`](../../../v8/src/inspector/v8-debugger.cc#L104) | Inspector 与 Debugger 的唯一耦合：SetDebugDelegate |
| 50 | `V8Debugger::BreakProgramRequested` | [`src/inspector/v8-debugger.cc:716`](../../../v8/src/inspector/v8-debugger.cc#L716) | DebugDelegate 回调的 Inspector 实现 |
| 51 | `V8DebuggerAgentImpl::setBreakpointImpl` | [`src/inspector/v8-debugger-agent-impl.cc:1201`](../../../v8/src/inspector/v8-debugger-agent-impl.cc#L1201) | CDP BreakpointId ↔ debug BreakpointId |
| 52 | `Script::SetBreakpoint` | [`src/debug/debug-interface.cc:796`](../../../v8/src/debug/debug-interface.cc#L796) | v8::debug 对外包装 |
| 53 | `CpuSampler::SampleStack` | [`src/profiler/cpu-profiler.cc:42`](../../../v8/src/profiler/cpu-profiler.cc#L42) | 采到的是寄存器 + 原始栈，无符号 |
| 54 | `SamplingEventsProcessor::SymbolizeAndAddToProfiles` | [`src/profiler/cpu-profiler.cc:270`](../../../v8/src/profiler/cpu-profiler.cc#L270) | 符号化的真正发生地 |
| 55 | `SamplingEventsProcessor::Run` | [`src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308) | 采样节拍 + 样本/code 事件顺序对齐（本文 exit_anchor） |
| 56 | `sampler_->DoSample` | [`src/profiler/cpu-profiler.cc:361`](../../../v8/src/profiler/cpu-profiler.cc#L361) | 每轮节拍到点触发一次信号 |
| 57 | `SignalHandler::Install` | [`src/libsampler/sampler.cc:390`](../../../v8/src/libsampler/sampler.cc#L390) | 采样中断的安装点（sigaction(SIGPROF)） |
| 58 | `SignalHandler::HandleProfilerSignal` | [`src/libsampler/sampler.cc:436`](../../../v8/src/libsampler/sampler.cc#L436) | 信号处理器：FillRegisterState → SamplerManager::DoSample |
| 59 | `Sampler::Start` | [`src/libsampler/sampler.cc:654`](../../../v8/src/libsampler/sampler.cc#L654) | 引用计数式安装的起点 |
| 60 | `Symbolizer::SymbolizeTickSample` | [`src/profiler/symbolizer.cc:84`](../../../v8/src/profiler/symbolizer.cc#L84) | PC → CodeEntry → 内联展开 |
| 61 | `TickSample::Init` | [`src/profiler/tick-sample.cc:167`](../../../v8/src/profiler/tick-sample.cc#L167) | 采样内容的定义处 |
| 62 | `StackFrameIteratorForProfiler` | [`src/execution/frames.cc:547`](../../../v8/src/execution/frames.cc#L547) | 信号上下文里的 fp 链遍历（不能走常规迭代器） |
| 63 | `HeapProfiler::TakeSnapshot` | [`src/profiler/heap-profiler.cc:124`](../../../v8/src/profiler/heap-profiler.cc#L124) | 快照入口 |
| 64 | `HeapSnapshotGenerator::GenerateSnapshot` | [`src/profiler/heap-snapshot-generator.cc:3931`](../../../v8/src/profiler/heap-snapshot-generator.cc#L3931) | 全 GC + safepoint + FillReferences |
| 65 | `HeapProfiler::StartSamplingHeapProfiler` | [`src/profiler/heap-profiler.cc:222`](../../../v8/src/profiler/heap-profiler.cc#L222) | 采样堆剖析（按字节间隔抽样） |
| 66 | `AllocationTracker::AllocationEvent` | [`src/profiler/allocation-tracker.cc:190`](../../../v8/src/profiler/allocation-tracker.cc#L190) | 分配路径上的记账（回答"谁分配的"） |
| 67 | `LOG` | [`src/logging/log.h:78`](../../../v8/src/logging/log.h#L78) | 唯一全局开关的门控宏 |
| 68 | `INTERNAL_TRACE_EVENT_ADD` | [`src/tracing/trace-event.h:181`](../../../v8/src/tracing/trace-event.h#L181) | 先判 category 使能，再发事件 |
| 69 | `TraceEventHelper::GetTracingController` | [`src/tracing/trace-event.cc:19`](../../../v8/src/tracing/trace-event.cc#L19) | trace 事件的落地：嵌入方 controller |
| 70 | `Ticker` | [`src/logging/log.cc:1107`](../../../v8/src/logging/log.cc#L1107) | `--prof` 的采样器（与 CpuProfiler 无关） |

## 5. 多实现说明（V8 特有）

同一件"观测"的事，本树里有多条互不相同的实现。本文覆盖哪条、为什么不覆盖其余：

| 能力 | 本树里的实现 | 本文覆盖 | 不覆盖的原因 |
| --- | --- | --- | --- |
| 断点命中 | ① Ignition：字节码打洞 + `DebugBreakN` handler（本文主线）<br>② Sparkplug：**明确拒绝**——`BaselineCompiler::Visit##Name() { UNREACHABLE(); }`（[src/baseline/baseline-compiler.cc:3493](../../../v8/src/baseline/baseline-compiler.cc#L3493) 起），且有 break info 的函数 `CanCompileWithBaseline` 直接返回 false（[src/baseline/baseline.cc:43](../../../v8/src/baseline/baseline.cc#L43)）<br>③ Maglev/TurboFan：不允许——先 deopt（`PrepareFunctionForDebugExecution`），且优化闸门拒绝（[src/codegen/compiler.cc:1363](../../../v8/src/codegen/compiler.cc#L1363)）<br>④ wasm：`WasmScript::SetBreakPoint`（[src/debug/debug.cc:1196](../../../v8/src/debug/debug.cc#L1196) 的分支）+ `Runtime_WasmDebugBreak` + `WasmDebugBreakFrame` | ①④ 的边界 | ②③ 是"不存在"而非"另一套实现"，写清即可；wasm 的 DWARF/表达式栈是独立子系统，属 FLOW-11 边界，本文只留一句 |
| 入口断点 | ① `TF_BUILTIN(DebugBreakTrampoline)`（CSA）+ 换 JSFunction::code<br>② 老式 `v8::debug::SetMessageHandler` 的 `DebugBreak` 消息（`Debug::HandleDebugBreak` 路径） | ① | ② 已被 Inspector 取代，代码仍在但无 inspector 使用；不展开 |
| 断点字节码的编译端 | ① 优化前端对 `DebugBreakN` 一律 `UNREACHABLE`（[src/compiler/bytecode-graph-builder.cc:3942](../../../v8/src/compiler/bytecode-graph-builder.cc#L3942) 与 [src/maglev/maglev-graph-builder.cc:16807](../../../v8/src/maglev/maglev-graph-builder.cc#L16807) 两处都宏展开成 UNREACHABLE）<br>② Turboshaft 图里有 `Opcode::kDebugBreak`（[src/compiler/turboshaft/graph-builder.cc:2643](../../../v8/src/compiler/turboshaft/graph-builder.cc#L2643)）/ `IrOpcode::kDebugBreak`，最终 `InstructionSelector::VisitDebugBreak` → `kArchDebugBreak` → `__ DebugBreak()` | 发射端 | 之所以保留这条发射路径，是因为 **CSA/Torque 内建的 `DebugBreak`/`StaticAssert`/`Unreachable` 需要它**，不是给 JS 断点用的。二者共用"指令选择之后"的路径，与 §7.4 的 Turboshaft/TurboFan 前端之争无关 |
| 步进 | ① 洪泛断点 + 帧计数（本文主线）<br>② s390 上有个 `DebugBreak` 会插入 `v8::base::OS::DebugBreak` 的变体（[src/codegen/s390/assembler-s390.h:1061](../../../v8/src/codegen/s390/assembler-s390.h#L1061)） | ①(x64) | ②属非 x64 架构，按契约不展开 |
| CPU 剖析 | ① `CpuProfiler` + `SamplingEventsProcessor`（Inspector `Profiler` domain 用；本文主线）<br>② `--prof`：`log.cc` 的 `Ticker` + `Profiler` → `v8.log`（外部脚本再解析）<br>③ `TracingCpuProfilerImpl`（Perfetto/`--enable-tracing` datasource，[src/profiler/tracing-cpu-profiler.cc:87](../../../v8/src/profiler/tracing-cpu-profiler.cc#L87)）<br>④ `--turbo-profiling`（编译器基本块剖析，PGO 用） | ①② 的对照 | ③ 依赖 Perfetto 数据源注册，`V8_USE_PERFETTO` 分支本树无法确认构建取值；④ 属 FLOW-05/06 |
| 堆观测 | ① 全量快照 `HeapSnapshotGenerator`（图）<br>② `AllocationTracker`（分配时间线）<br>③ `SamplingHeapProfiler`（按字节抽样，统计估计） | ①②③ 都覆盖（§3.8） | 无 |
| 覆盖率 | ① `Coverage::CollectPrecise` / `CollectBestEffort`（[src/debug/debug-coverage.cc:608](../../../v8/src/debug/debug-coverage.cc#L608)/`:622`）<br>② `IncBlockCounter` 内建 + `Runtime_IncBlockCounter` 的块计数 | 只提锚点 | 覆盖率是"另一种观测"（执行计数），与本文三范式并列但体量独立，属可留待扩展 |
| 协议编码 | ① CBOR（内部统一形态）<br>② JSON（外部形态，`ConvertToCBOR` 转换） | ① | ②是①的输入适配，`third_party/inspector_protocol/crdtp/json.cc` 的解析细节不展开 |
| 异常观测 | 断在异常上（`ChangeBreakOnException`）、`TryCatch`、`Isolate::Throw` 的上报链路 | 只给锚点 | 完整异常语义属 FLOW-04（`H-EXEC-TO-DEBUG` 的上下文）；注意契约 E10 指出 `pending_exception`/`scheduled_exception`/`Isolate::FindHandler` 全树 0 命中，实际是 `ThreadLocalTop::exception_` + `Isolate::UnwindAndFindHandler` |

**与 §7 修订追加的关系**：E1–E21 里没有一条直接针对 `src/debug/`、`src/inspector/`、`src/profiler/`。
但 E18（`CodePointerTable` 已被 `TrustedPointerTable` 取代、调用点走 `JSDispatchTable`）
与本文有关：`DebugBreakTrampoline` 是 `TFJ` 类型（[`src/builtins/builtins-definitions.h:472`](../../../v8/src/builtins/builtins-definitions.h#L472)），
其 CSA 实现里显式读写 `Descriptor::kJSDispatchHandle` 并 `TailCallJSCode(... dispatch_handle ...)`
（[`src/builtins/builtins-internal-gen.cc:84-120`](../../../v8/src/builtins/builtins-internal-gen.cc#L84-L120)），正是 E18 说的新路径。
§7.4 的结论（Turboshaft 接管图之后、TurboFan SoN 前端仍在默认路径上）对本文的影响是：
`kArchDebugBreak` 的发射（[`src/compiler/backend/instruction-selector.cc:2873`](../../../v8/src/compiler/backend/instruction-selector.cc#L2873) →
[`src/compiler/backend/x64/code-generator-x64.cc:2173`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L2173)）位于**两个前端之后**，
所以本文关于"`DebugBreak` 能发射成 `int3`"的结论不依赖走哪个前端。

## 6. 与其他流程的衔接

只使用契约冻结的 anchor_id，两个都是**入向**：

- **`H-EXEC-TO-DEBUG`**（peer FLOW-04，direction: in）
  - from：Ignition 建立解释器帧后，栈回溯把一帧还原成 `SharedFunctionInfo` 序列；
    调试器的"这个位置属于哪个函数""步进到了第几层帧"都要靠它。
  - to：[`JavaScriptFrame::GetFunctions @ src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628)（实测复核：该行确为
    `void JavaScriptFrame::GetFunctions(` 的 `Tagged<SharedFunctionInfo>` 重载）。
  - 本文的实际调用点有两处：[`src/debug/debug.cc:1827`](../../../v8/src/debug/debug.cc#L1827)（按位置断点准备函数时逐个 pop 尝试）
    与 [`src/debug/debug.cc:3417`](../../../v8/src/debug/debug.cc#L3417)（wasm 优化帧降级时，在 JS 调用者帧上找可洪泛的 SFI）。

- **`H-TIERING-TO-DEBUG`**（peer FLOW-05，direction: in）
  - from：优化帧被标记失效后重建未优化帧；调试器**依赖**这一步才能把"优化帧"变成可解释的
    字节码帧，`Debug::Break` 的 `SBXCHECK(frame->is_unoptimized_js())`（[`src/debug/debug.cc:808`](../../../v8/src/debug/debug.cc#L808)）
    是这条依赖的硬断言。
  - to：[`Deoptimizer::DoComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718)（实测复核通过）。
  - 触发它的调试侧入口有三个：`Debug::PrepareFunctionForDebugExecution`（`:2068` 的
    `DeoptimizeFunction` / `DeoptimizeAll`）、`Debug::HandleDebugBreak`（`:3307` 的
    `DeoptimizeTopmostFrame`）、`Runtime_DebugOnFunctionCall`（[`src/runtime/runtime-debug.cc:628`](../../../v8/src/runtime/runtime-debug.cc#L628)
    的 `DeoptimizeFunction(shared)`）。

**本文对下游的出口**（不新增 anchor_id，仅说明语义）：调试/观测是**只读消费者**，
不改变任何其他流程的语义；但有两个可观察副作用会影响别人：
① 调试期间函数被禁止优化与 Sparkplug（影响 FLOW-05 的实际分层结果）；
② heap snapshot 会强制一次 full GC + `CompleteSweepingFull`（影响 FLOW-09 的 GC 计数与时机）。

## 7. open_questions

见 front-matter 的 `open_questions`（8 条）。正文里几处需要特别强调的未决点：

1. **[`src/debug/debug.cc:2525`](../../../v8/src/debug/debug.cc#L2525) 的注释已失效**：注释仍说 "also ensure code with debug break slots"，
   但机器码层 debug break slot 在 `491d94dc335`（2017-08-16）删除。这是本树内**源码注释**与
   实现的脱节（不是 docs/ 的问题），按契约 §四.6 的精神以代码为准。
2. **协议生成代码不可读**：`src/inspector/protocol/` 目录在本树**不存在**（`ls` 失败），
   它由 [`src/inspector/BUILD.gn:47`](../../../v8/src/inspector/BUILD.gn#L47) 的 `inspector_protocol_generate("protocol_generated_sources")`
   在构建期从 `include/js_protocol.pdl` 生成（输出清单见 [`BUILD.gn:10-25`](../../../v8/BUILD.gn#L10-L25)）。
   所以"CDP 方法名 → agent 虚函数"这一跳只能读到 `wire` 与 `UberDispatcher::Dispatch`，
   中间的生成 switch 无法阅读。
3. **`SBXCHECK` 的行为**：`Debug::Break` 用 `SBXCHECK(frame->is_unoptimized_js())` 与
   `SBXCHECK_EQ` 做硬校验，注释里说这是为了防止"断点条件在调用者帧上求值"。
   这些检查在 release 也生效，意味着任何让优化帧走到这里的路径都会 crash 而不是静默降级——
   但穷举所有入口需要运行。
4. **wasm 侧只画了边界**：`WasmScript::SetBreakPoint`、`Runtime_WasmDebugBreak`、
   `WasmDebugBreakFrame`（[`src/execution/frames.h:1501`](../../../v8/src/execution/frames.h#L1501)）、优化 wasm 帧"不能 on-stack deopt
   所以把暂停推迟到下一次函数调用"（[`src/debug/debug.cc:3380-3415`](../../../v8/src/debug/debug.cc#L3380-L3415) 的注释与逻辑）都属于
   FLOW-11 的深水区，本文只在 §3.3 与 §5 提边界，不展开。
