---
doc_id: FLOW-04
title: 编译与执行：Ignition + 调用栈 + 异常（AST → BytecodeArray → InterpreterEntryTrampoline → 帧 → pending exception 传播）
owner: flow-interpreter
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/codegen/compiler.cc：Compile / CompileLazy 路径（Runtime_CompileLazy → Compiler::Compile）、GetSharedFunctionInfoForScript、作业执行与 finalize、InstallUnoptimizedCode"
  - "src/interpreter/：bytecode-generator.cc（GenerateBytecode / GenerateBytecodeBody / FinalizeBytecode）、bytecode-array-builder.cc、bytecode-register-allocator.h、bytecode-register-optimizer.cc、bytecode-array-writer.cc、constant-array-builder、handler-table-builder.cc、interpreter.cc（Interpreter / InterpreterCompilationJob / dispatch_table_）、interpreter-generator.cc（IGNITION_HANDLER）、interpreter-assembler.cc（Dispatch / DispatchWide）"
  - "src/builtins/x64/builtins-x64.cc (x64)：Generate_InterpreterEntryTrampoline、Generate_InterpreterEnterAtBytecode / AtNextBytecode、Generate_JSEntry / JSEntryTrampoline、Generate_CEntry 的异常出口"
  - "src/builtins/js-trampoline-assembler.cc：TF_BUILTIN(CompileLazy)"
  - "src/objects/：shared-function-info.{h,cc,-inl.h}（UncompiledData / GetCode / is_compiled / set_bytecode_array）、bytecode-array.h、code.h 的 instruction_start 与 handler_table"
  - "src/execution/：execution.cc（Execution::Call → Invoke → JSEntry）、frames.{h,cc}（CommonFrame / WithJSLinkage / JavaScriptFrame / UnoptimizedJSFrame / InterpretedFrame / StackFrameIterator::ComputeStackFrameType / LookupExceptionHandlerInTable）、frame-constants.h、isolate.cc（Throw / ThrowAt / UnwindAndFindHandler）、microtask-queue.cc"
  - "src/api/api.cc（v8::TryCatch / MicrotasksScope::PerformCheckpoint）、src/api/api-inl.h（CallDepthScope）"
  - "src/codegen/handler-table.{h,cc}：kRangeBasedEncoding 与 kNoHandlerFound / kLazyDeopt"
scope_out:
  - "优化编译器 Sparkplug / Maglev / TurboFan / Turboshaft 的内部实现（FLOW-05）；本文只在 3.7 提交界点与分层入口"
  - "调试器断点协议与 Debug 对象（FLOW-12）；本文只说明断点依赖 InterpretedFrame 的 BytecodeArray 与 bytecode offset（见 3.6）"
  - "builtins 的四种生成方式与 Torque 编译（FLOW-03）；本文只引用「bytecode handler 也是 builtin」这一结论"
  - "IC 的反馈收集与 megamorphic 判定（FLOW-07）；本文只说明 handler 里反馈写回的位置"
  - "机器码后端的寄存器分配与指令发射（FLOW-06）；sandbox 的 trusted space 布局（FLOW-08）"
entry_anchor: "BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788"
exit_anchor:  "InterpreterCompilationJob::ExecuteJobImpl @ src/interpreter/interpreter.cc:172"
handoff:
  - peer: FLOW-01
    direction: in
    anchor_id: "H-PARSE-TO-BYTECODE"
    from: "FunctionLiteral（含 DeclarationScope 与 body；变量 stack/context 已定）"
    to:   "BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788"
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-EXEC"
    from: "Context 就绪，可编译并执行脚本"
    to:   "ScriptCompiler::Compile @ src/api/api.cc:2701"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-EXEC-TO-TIERING"
    from: "interrupt budget 耗尽后 Runtime_BytecodeBudgetInterrupt_Ignition 回调"
    to:   "TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602"
  - peer: FLOW-12
    direction: out
    anchor_id: "H-EXEC-TO-DEBUG"
    from: "InterpretedFrame 的 BytecodeArray + bytecode offset 是断点与栈回溯的共同基础"
    to:   "JavaScriptFrame::GetFunctions @ src/execution/frames.cc:2628"
  - peer: FLOW-10
    direction: out
    anchor_id: "H-EXEC-TO-SUBSTRATES"
    from: "字节码 handler 里对内建子系统的调用都落到 runtime 函数"
    to:   "Runtime_StringAdd @ src/runtime/runtime-strings.cc:158"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8）：所有「某段 JS 会生成哪些字节码」「某个异常会落到哪个 handler」的结论都只是读代码推断"
  - "无法用 --print-bytecode / --trace-ignition / --trace-lazy / --print-bytecode-filter 观察真实 dump 与真实 dispatch 序列"
  - "无法用 --log-function-events / RuntimeCallStats 观察 CompileIgnition 与 CompileIgnitionFinalization 的真实耗时占比"
  - "无法测 dispatch table 的间接跳转开销、Star 短码结合 lookahead 带来的分支预测收益"
  - "无法验证 v8_enable_experimental_tsa_builtins / v8_enable_experimental_tq_to_tsa 的实际构建组合（BUILD.gn 声明值可读，构建结果不可得）"
  - "无法验证 --verify-bytecode-light / --verify-bytecode-full 的真实默认组合在发行版里的效果（只能读 flag-definitions.h 的声明值与 DEFINE_NEG_IMPLICATION）"
open_questions:
  - "【Q1】docs/runtime/exception-handling.md 描述的 pending_exception / scheduled_exception 双槽、Isolate::FindHandler、PromoteScheduledException、OptionalRescheduleException、BytecodeArray::LookupRange / LookupHandler 在 src/ 全树 0 命中（详见 3.8 逐条对照）。实际只有 ThreadLocalTop::exception_ 与 Isolate::UnwindAndFindHandler；git log -S 指向 12203e0c46b（2023-12-01 统一双槽），统一后是否在所有 embedder 边界情形下等价，无法验证。"
  - "【Q2】src/interpreter/interpreter.h:74-75 注释仍写 GetBytecodeHandler 会惰性反序列化，但该语义已在 f5ef9f363ae（2018-10-26）删除，函数体只剩 builtins()->code(builtin)；且该函数在生产代码中已无调用者（仅 test/ 使用）。陈旧注释还是待删 API，无法从代码确认。"
  - "【Q3】docs/interpreter/interpreter-ignition.md 第 7 节写 BytecodeArray::interrupt_budget，实测 BytecodeArray 无该字段，budget 在 FeedbackCell::interrupt_budget_（src/objects/feedback-cell.h:70），trampoline 减的也是 FeedbackCell。未做逐版本追溯。"
  - "【Q4】--verify-bytecode-light 的真实默认语义：flag-definitions.h 声明 light=false、full=DEBUG_BOOL，且有两条 DEFINE_NEG_IMPLICATION 互斥；docs 写 light enabled by default。发行版与 sandbox 构建的真实组合需构建配置确认，本文只报声明值。"
  - "【Q5】「为何 register-based 而非 stack-based」缺少权威设计论证：仓库 docs 只有 docs/overview.md:23 一句 'Ignition is V8's register-based interpreter' 与 docs/interpreter/interpreter-ignition.md 的结果性描述。代码层面可证的收益已写在 3.3/3.4，但设计动机不在本树可证范围。"
  - "【Q6】docs/runtime/exception-handling.md 的 BytecodeArray::LookupRange / LookupHandler API 名错误：实际为 UnoptimizedJSFrame::LookupExceptionHandlerInTable + HandlerTable::LookupHandlerIndexForRange。是否为旧版本遗留名未追溯。"
  - "【Q7】docs/runtime/stack-walking.md 说 BASELINE 帧靠 baseline BytecodeOffsetTable 翻 PC；实测无此类型，实际为 BaselineFrame::GetPCForBytecodeOffset（src/execution/frames.cc:3725）与 Code::GetBaselinePCForNextExecutedBytecode（src/objects/code-inl.h:404）。本文未展开 baseline offset 映射。"
  - "【Q8】--jitless 下 dispatch table 与 InterpreterEntryTrampoline 的等价性：V8_JITLESS 只 gate 掉 invocation_count 自增与 budget 递减，但 -D 开关真实取值与 jitless 下分层是否完全关闭需构建验证。"
  - "【Q9】v8_enable_experimental_tsa_builtins 的影响面：BUILD.gn:529 声明 false，BUILD.gn:897 在 v8_enable_experimental_tq_to_tsa 为真时强制 true。默认构建下多少 V_TSA 字节码走 TSA 路径、handler 机器码差异多大，需构建后 dump 才能确认。"
  - "【Q10】异常路径性能与 HandlerTable 命中分布：MarkHandlerUsed 位、kLazyDeopt 的实际使用率、一次完整 StackFrameIterator walk 的成本，全部需运行期统计，本树不可得。"
  - "【Q11】dispatch table 768 项中有多少槽位真正活着：BytecodeHasHandler 只对部分 (bytecode,scale) 返回 true，其余停在 IllegalHandler；本文未逐项统计活/死槽位与 ASM builtin 占位比例。"
  - "【Q12】Isolate::UnwindAndFindHandler 中 restart-frame 支线（termination exception + RestartFrameTrampoline）与 FLOW-12 的 restart frame 特性强相关，本文只提到其存在，未展开语义。"
  - "【Q13】interpreter_entry_return_pc_offset 与 CET shadow stack / deopt 的精确配合：代码用 CHECK_EQ 保证 default 与 profiling 两个 trampoline 到此点 pc offset 相同，但「为何必须相同」与 Generate_CallToAdaptShadowStackForDeopt 的配合本文只引用注释，未深入。"
  - "【Q14】CallDepthIsZero 与 should_check_side_effects 在 termination 传播上的交互：MustPropagateTerminationException 的判据涉及 debug 的 side-effect check，本文 3.9 只说明 microtask 侧，未展开 termination 在 v8::TryCatch 析构时的多段传播。"
---

# 编译与执行：Ignition + 调用栈 + 异常（FLOW-04）

## 1. 一句话总览

一个「已定义但从未执行」的 `JSFunction`，其 `SharedFunctionInfo` 的 trusted data 槽里放的是 `UncompiledData`（或 `UncompiledDataWithPreparseData`），而不是可执行代码——所以第一次调用时，函数入口是 builtin `CompileLazy`：它 `CallRuntime(Runtime::kCompileLazy)`，进 `Compiler::Compile`，在 `Interpreter::NewCompilationJob` 拿到 `InterpreterCompilationJob`，`ExecuteJobImpl` 里调 `BytecodeGenerator::GenerateBytecode`（走 AST：`GenerateBytecodeBody` → `GenerateBodyPrologue` → `VisitStatements`），所有字节码先发给 `BytecodeArrayBuilder`（内含 `BytecodeRegisterAllocator` + `BytecodeRegisterOptimizer` + `BytecodeArrayWriter` + `HandlerTableBuilder`），`FinalizeBytecode` 时 `ToBytecodeArray` 把字节码序列化成堆上的 `BytecodeArray`（在 trusted space），`InstallUnoptimizedCode` 把 `FeedbackMetadata` 和 `BytecodeArray` 写回 SFI；随后 `JSFunction::code` 变成 builtin `InterpreterEntryTrampoline`，它现场压出解释器帧、把 `Interpreter::dispatch_table_` 的基址装进寄存器、按当前 bytecode offset 查表跳进对应 handler（handler 本身是 builtin，由 `CompileBytecodeHandler` 在启动期编译好）。

按契约的「层」口径（解析 / 字节码 / 优化 / 后端 / 运行时 / 堆），**本文跨 4 层**：字节码（生成器与 builder）→ 运行时（`Compiler` / `Runtime_CompileLazy` / `Isolate::Throw`）→ 后端（trampoline 与 handler 的机器码是 ASM/CSA builtin，只引用不展开）→ 堆（`BytecodeArray` / `SharedFunctionInfo` / `UncompiledData` 的字段迁移）。入口是 [`BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788)，出口是 [`InterpreterCompilationJob::ExecuteJobImpl @ src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172)（它正是「AST 已就绪 → 字节码已生成」的那一跳）。

## 2. 时序图

首次调用的完整链路（懒编译 + 建帧 + 首次 dispatch）：

```mermaid
sequenceDiagram
    participant Call as Generate_Call / InvokeFunctionCode
    participant CL as TF_BUILTIN(CompileLazy)
    participant RT as Runtime_CompileLazy
    participant CO as Compiler::Compile
    participant IJ as InterpreterCompilationJob
    participant BG as BytecodeGenerator
    participant BB as BytecodeArrayBuilder
    participant BW as BytecodeArrayWriter
    participant SFI as SharedFunctionInfo
    participant IET as InterpreterEntryTrampoline
    participant DT as Interpreter::dispatch_table_
    participant H as IGNITION_HANDLER(AddSmi) 等

    Call->>CL: JSDispatchTable entrypoint = kCompileLazy
    CL->>CL: GetSharedFunctionInfoCode(sfi) 命中 compile_function 分支
    CL->>RT: CallRuntime(Runtime::kCompileLazy, function)
    RT->>CO: Compiler::Compile(isolate, function, KEEP_EXCEPTION)
    CO->>CO: parsing::ParseAny（惰性函数体只此一次 parse）
    CO->>IJ: ExecuteSingleUnoptimizedCompilationJob → Interpreter::NewCompilationJob
    IJ->>BG: ExecuteJobImpl → ParkIfOnBackgroundAndExecute(GenerateBytecode)
    BG->>BB: 逐条 Output*(...)（经 BytecodeRegisterOptimizer）
    BB->>BW: Write(BytecodeNode) / Bind / MarkTryBegin
    BG->>BG: FinalizeBytecode → AllocateDeferredConstants
    BG->>BW: builder()->ToBytecodeArray(isolate)
    BW->>SFI: InstallUnoptimizedCode → set_feedback_metadata + set_bytecode_array
    RT-->>CL: 返回 function->code(isolate) = InterpreterEntryTrampoline
    CL->>IET: TailCallJSFunction（重新跳 dispatch entrypoint）
    IET->>IET: 压 frame header + register file（填 undefined）
    IET->>DT: Move(kInterpreterDispatchTableRegister, &dispatch_table_[0])
    IET->>H: call dispatch_table_[bytecode]（首个字节码）
    H->>H: SetAccumulator / Dispatch()（TailCall 下一个 handler）
```

异常从抛出到 `v8::TryCatch` 的链路见 3.8 的图；这里先给出「谁决定帧类型」的骨架：

```mermaid
flowchart TD
    A["Isolate::Throw(exception)"] --> B["set_exception<br/>ThreadLocalTop::exception_"]
    B --> C["PropagateExceptionToExternalTryCatch<br/>TopExceptionHandlerType"]
    B --> D["RUNTIME_FUNCTION 返回 ReadOnlyRoots::exception()<br/>（ExceptionHole sentinel）"]
    D --> E["Generate_CEntry: CompareRoot(rax, RootIndex::kException)"]
    E --> F["Runtime_UnwindAndFindExceptionHandler"]
    F --> G["Isolate::UnwindAndFindHandler<br/>StackFrameIterator 逐帧"]
    G --> H{"frame type"}
    H -->|INTERPRETED / BASELINE| I["UnoptimizedJSFrame::LookupExceptionHandlerInTable<br/>HandlerTable::LookupHandlerIndexForRange"]
    H -->|MAGLEV / TURBOFAN_JS| J["OptimizedJSFrame::LookupExceptionHandlerInTable<br/>kLazyDeopt → Deoptimizer::DeoptimizeFunction"]
    H -->|ENTRY / CONSTRUCT_ENTRY| K["table.LookupReturn(0) + handler->address()<br/>→ 回到 JSEntry 的 C++ 出口"]
    I --> L["FoundHandler：写 pending_handler_context / entrypoint / fp / sp<br/>clear_internal_exception"]
    L --> M["CEntry: rsp/rbp/rsi/rip 恢复后 jmp handler"]
    K --> L
    J --> L
    B --> N["try_catch_handler()->exception_ / message_obj_"]
    N --> O["v8::TryCatch::HasCaught / Exception"]
```

## 3. 分阶段正文

### 3.1 阶段一：未执行过的函数，`SharedFunctionInfo` 里到底有什么、缺什么

**做什么**

函数定义那一刻（parser 造 `FunctionLiteral` 之后），`FactoryBase::NewSharedFunctionInfoForLiteral` 先建一个 SFI，把 function data 初始化成 **builtin id = `Builtin::kCompileLazy`**；接着 `SharedFunctionInfo::InitFromFunctionLiteral` 把参数个数、语法标志、ScopeInfo、名字等写进去。如果 `FunctionLiteral::ShouldEagerCompile()` 为假（惰性函数），它在结尾调 `CreateAndSetUncompiledData`，把那一次 preparse 得到的作用域数据序列化成 `PreparseData`，连同 `inferred_name` / `start_position` / `end_position` 包成 `UncompiledDataWithPreparseData`（没有 preparse 数据则包成 `UncompiledDataWithoutPreparseData`），写进 SFI 的 trusted data 槽，并通过 `SetTrustedData` 把 untrusted 槽清成 `Smi(-1)`。

所以「已定义但从未执行」的 SFI 里：**有** 源码位置、形参个数、FunctionKind/LanguageMode、`outer_scope_info`、`ScopeInfo`（或名字）、`feedback_metadata` 还**没有**；**缺** 的是 `BytecodeArray`（连 `frame_size`、`register_count`、`constant_pool`、`handler_table` 都没有），也缺 `FeedbackCell` 里的 `FeedbackVector`（首次只是 `undefined` 或 `ClosureFeedbackCellArray`）。

**关键锚点**

- `SharedFunctionInfo` @ [src/objects/shared-function-info.h:269](../../../v8/src/objects/shared-function-info.h#L269)
- `FactoryBase<Impl>::NewSharedFunctionInfoForLiteral` @ [src/heap/factory-base.cc:412](../../../v8/src/heap/factory-base.cc#L412)
- `SharedFunctionInfo::InitFromFunctionLiteral` @ [src/objects/shared-function-info.cc:567](../../../v8/src/objects/shared-function-info.cc#L567)
- `SharedFunctionInfo::CreateAndSetUncompiledData` @ [src/objects/shared-function-info.cc:642](../../../v8/src/objects/shared-function-info.cc#L642)
- `SharedFunctionInfo::set_uncompiled_data` @ [src/objects/shared-function-info-inl.h:1198](../../../v8/src/objects/shared-function-info-inl.h#L1198)
- `UncompiledData` @ [src/objects/shared-function-info.h:142](../../../v8/src/objects/shared-function-info.h#L142)
- `SharedFunctionInfo::is_compiled` @ [src/objects/shared-function-info-inl.h:863](../../../v8/src/objects/shared-function-info-inl.h#L863)
- `SharedFunctionInfo::GetCode` @ [src/objects/shared-function-info.cc:83](../../../v8/src/objects/shared-function-info.cc#L83)

**为什么这么设计**

- `GetCode` 是一个**类型分派器**而不是字段读取：trusted data 是 `BytecodeArray` → 返回全局 `InterpreterEntryTrampoline`；是 `Code`（baseline）→ 返回它；是 `InterpreterData` → 返回每个 SFI 专用的 profiling trampoline 副本；是 `UncompiledData` → 返回 `CompileLazy`。这样「函数当前该从哪进」只有一处判据，调用点（`JSFunction::UpdateCode` → `JSDispatchTable::SetCode`）只管写。
- `is_compiled()` 的定义本身就是上面那张判据表的逆向表述：`GetUntrustedData() != Smi(Builtin::kCompileLazy)` 且 `!HasUncompiledData()`。也就是说「未编译」不是一个 bool 字段，而是「data 槽里是不是这两类值」的推论——没有额外状态位可写歪。
- 惰性函数的 `PreparseData` 必须挂在 SFI 上（`UncompiledData` 的一个字段），因为第一次真正 parse 时要靠它恢复「外层作用域分配结论」，否则会重复 preparse。这也是 `UncompiledData` 存在而不是直接把代码内联进 SFI 的原因：SFI 是所有闭包共享的，不能让每个闭包背一份字节码。
- `SetTrustedData` / `SetUntrustedData` 互斥写两个槽（一个 trusted 指针 + 一个 tagged 指针），注释直说「Only one of these two fields should be in use at any time」。这是 sandbox 的产物：可执行产物在 trusted space，untrusted heap 里只留 Smi/UncompiledData。

**常见误解**

「第一次调用时 SFI 里什么都没有，所以先 parse 再编译」。不准确：**第一次调用时 parse 的是函数体，但作用域结论早就有**——`UncompiledDataWithPreparseData` 里已经存了 preparse 结果，`Compiler::Compile` 只有在 `HasUncompiledDataWithPreparseData` 时才把它接成 `ConsumedPreparseData`。没有 preparse 数据的叶子函数则完全从源码重 parse。

### 3.2 阶段二：谁触发 `CompileLazy`，字节码存在哪、怎么缓存

**做什么**

`JSFunction` 的 `dispatch_handle_` 指向 `JSDispatchTable` 的一个条目，条目里存 `(code, entrypoint, parameter_count)`。未编译时 entrypoint 指向 `CompileLazy`。`Generate_Call` 判出目标是可调用 `JSFunction` 后 tail-call 到 `CallFunction`，再 `InvokeFunctionCode` 从 dispatch table 取出 entrypoint 跳过去——于是落到 `TF_BUILTIN(CompileLazy)`。这个 builtin 先用 `GetSharedFunctionInfoCode` 再判一次（可能已经被别的路径编译好了，比如 leaptiering 下只需 `Runtime::kInstallSFICode`），确实没编才 `CallRuntime(Runtime::kCompileLazy, function)`。

`Runtime_CompileLazy` 做三件事：栈空间检查（`kStackSpaceRequiredForCompilation`）、`Compiler::Compile(isolate, function, KEEP_EXCEPTION, &is_compiled_scope)`、成功后返回 `function->code(isolate)`（此时已是 `InterpreterEntryTrampoline`）。

`Compiler::Compile`（function 重载）先 `ResetIfCodeFlushed`（字节码被 GC flush 过要重置），再走 shared 重载：`ParseInfo` → `parsing::ParseAny` → `IterativelyExecuteAndFinalizeUnoptimizedCompilationJobs` → `FinalizeUnoptimizedCompilation`。作业侧：`ExecuteSingleUnoptimizedCompilationJob` 建 `InterpreterCompilationJob` 并 `ExecuteJob()`；`FinalizeSingleUnoptimizedCompilationJob` 调 `FinalizeJob` 成功后进 `InstallUnoptimizedCode`——**这才是字节码落地的地方**：`FeedbackMetadata::New(spec)` → `set_feedback_metadata`，然后 `set_bytecode_array`。最后 `JSFunction::InitializeFeedbackCell` + `UpdateCode`（内部 `JSDispatchTable::SetCode`）把入口改成新的 `Code`。

缓存语义有两层：**（a）字节码缓存在 SFI 上**，一个 SFI 只编一次（`InstallUnoptimizedCode` 里 `DCHECK(!shared_info->HasBytecodeArray())`，`set_bytecode_array` 自己也断言「only allowed when not yet compiled」）；**（b）入口缓存在 JSDispatchTable 上**，闭包只需改自己的 handle 或共享 handle 的 entrypoint，不需要回写每个 `JSFunction` 的代码字段。

**关键锚点**

- `TF_BUILTIN(CompileLazy` @ [src/builtins/js-trampoline-assembler.cc:57](../../../v8/src/builtins/js-trampoline-assembler.cc#L57)
- `CodeStubAssembler::GetSharedFunctionInfoCode` @ [src/codegen/code-stub-assembler.cc:20260](../../../v8/src/codegen/code-stub-assembler.cc#L20260)
- `Runtime_CompileLazy` @ [src/runtime/runtime-compiler.cc:228](../../../v8/src/runtime/runtime-compiler.cc#L228)
- `Compiler::Compile` @ [src/codegen/compiler.cc:3245](../../../v8/src/codegen/compiler.cc#L3245)
- `ExecuteSingleUnoptimizedCompilationJob` @ [src/codegen/compiler.cc:790](../../../v8/src/codegen/compiler.cc#L790)
- `IterativelyExecuteAndFinalizeUnoptimizedCompilationJobs` @ [src/codegen/compiler.cc:809](../../../v8/src/codegen/compiler.cc#L809)
- `FinalizeSingleUnoptimizedCompilationJob` @ [src/codegen/compiler.cc:759](../../../v8/src/codegen/compiler.cc#L759)
- `InstallUnoptimizedCode` @ [src/codegen/compiler.cc:702](../../../v8/src/codegen/compiler.cc#L702)
- `SharedFunctionInfo::set_bytecode_array` @ [src/objects/shared-function-info-inl.h:1038](../../../v8/src/objects/shared-function-info-inl.h#L1038)
- `JSFunction::UpdateCode` @ [src/objects/js-function-inl.h:169](../../../v8/src/objects/js-function-inl.h#L169)
- `JSDispatchTable::SetCode` @ [src/sandbox/js-dispatch-table-inl.h:137](../../../v8/src/sandbox/js-dispatch-table-inl.h#L137)
- `JSFunction::code` @ [src/objects/js-function-inl.h:185](../../../v8/src/objects/js-function-inl.h#L185)
- `Interpreter::NewCompilationJob` @ [src/interpreter/interpreter.cc:298](../../../v8/src/interpreter/interpreter.cc#L298)

**为什么这么设计**

- `CompileLazy` 是 **CSA（Torque/C++ 生成的 builtin）而不是汇编**：因为它要做「先判一次再决定要不要编译」这种带分支的慢路径，写成 CSA 可读且可被 Turboshaft 后端编译；纯汇编只在必须精确控制寄存器/帧的场合（trampoline、JSEntry）。
- `Runtime_CompileLazy` 的返回值是 `function->code(...)` 而不是 void：调用约定上它要让 `CompileLazy` 能直接 `TailCallJSFunction` 回去，省掉一次「编译完再查一次入口」的往返。
- 编译被拆成 `ExecuteJob`（可后台：`ExecuteJobImpl` 里 `ParkIfOnBackgroundAndExecute`）与 `FinalizeJob`（必须主线程/local isolate：`DoFinalizeJobImpl` 里才 `FinalizeBytecode` + 分配堆上常量）两段，是因为**字节码生成不碰堆**（`GenerateBytecode` 只写 Zone 里的 builder），而 `BytecodeArray`/`ConstantPool`/`HandlerTable` 必须是堆对象。这个切分正是 `InterpreterCompilationJob::ExecuteJobImpl` 作为本文出口锚点的原因。
- `IterativelyExecuteAndFinalizeUnoptimizedCompilationJobs` 用一个**显式栈**（`functions_to_compile`）而不是递归：`BytecodeGenerator` 遇到 eager 的内层 `FunctionLiteral` 会塞进来，外层编完再编内层，避免深嵌套 JS 把 C++ 栈打穿。

**常见误解**

「`CompileLazy` 只是 `Runtime_CompileLazy` 的壳，可以省掉」。不能：`CompileLazy` 里那一次 `GetSharedFunctionInfoCode` 是**必须的竞态兜底**。字节码可能被后台并行编译任务先一步装好（`LazyCompileDispatcher`），或者被 `--always-sparkplug` 之类直接装成 baseline code；此时如果无脑进 `Runtime_CompileLazy`，`Compiler::Compile` 的 `DCHECK(!shared_info->is_compiled())` 就会炸。第二个误解是「字节码缓存在 `JSFunction` 上」——`JSFunction` 只存 `dispatch_handle_`，代码与字节码都在 SFI / dispatch table 侧，多个闭包共享同一份 `BytecodeArray`。

### 3.3 阶段三：`BytecodeGenerator` 的结构，以及三个 builder 各管什么

**做什么**

`GenerateBytecode` 的骨架很短但每个调用都有含义：`InitializeAstVisitor(stack_limit)`（栈溢出保护，`stress_lazy_compilation` 时按概率伪造）→ `ContextScope incoming_context(this, closure_scope())` → `ControlScopeForTopLevel control(this)`（顶层 return/break/continue 的落点）→ `RegisterAllocationScope register_scope(this)` → `AllocateTopLevelRegisters()`（给 generator object / new.target 预留一个「incoming」寄存器）→ `EmitFunctionStartSourcePosition` → 可挂起函数先 `BuildGeneratorPrologue`（`SwitchOnGeneratorState` 必须是第一个字节码）→ `NeedsContextInitialization(closure_scope())` 为真则 `BuildNewLocalActivationContext` + `BuildLocalActivationContextInitialization` 再进 body，否则直接 `GenerateBytecodeBody()`。

`GenerateBytecodeBody` 按 function kind 分派：base/derived constructor、async / async generator / module TLA 各有专用 body 构造；普通函数走 `BuildInitializationBlockForParametersIfExist()`（形参默认值/解构的初始化块是 parser 预先塞在 body[0] 的 `Block`，`is_initialization_block_for_parameters()` 为真则先编它，并从 `start=1` 开始编语句）+ `BuildGeneratorObjectVariableInitialization()`（可恢复函数）+ `GenerateBodyStatements(start)`。`GenerateBodyPrologue` 在语句前处理 `arguments` 对象、rest 数组、函数名 / `{this_function}` / `new.target` 变量、`--trace` 的 `TraceEnter`、块覆盖率计数器、作用域内声明；最后 `GenerateBodyStatements` 在块未终结时补一条隐式 `LdaUndefined; Return`。

三个 builder 的分工（这是本节的核心）：

| 组件 | 管什么 | 不管什么 |
|---|---|---|
| `BytecodeArrayBuilder` | 面向语义的发射 API（`LoadLiteral` / `LoadAccumulatorWithRegister` / `BinaryOperation*` / `Jump*` / `MarkTryBegin` …）；持有 `ConstantArrayBuilder`、`HandlerTableBuilder`、`BytecodeRegisterAllocator`、`BytecodeArrayWriter`、`BytecodeRegisterOptimizer`；把 `Register` 翻成操作数（`GetInputRegisterOperand` 等） | 不做字节级编码，不做寄存器等价消除 |
| `BytecodeRegisterAllocator` | 临时寄存器的 bump 分配与 `RegisterAllocationScope` 的回滚；`NewRegister` / `NewRegisterList` | 不关心值从哪来 |
| `BytecodeRegisterOptimizer` | 等价集合：`DoLdar` / `DoStar` / `DoMov` 先记账，只在被读或被覆写时才真正 `EmitLdar` / `EmitStar` / `EmitMov` | 不跨基本块（`Flush` 处全部材料化） |
| `BytecodeArrayWriter` | `BytecodeNode` → 字节流：操作数 scale（Single/Wide/ExtraWide）、跳转回填、死代码丢弃、source position table；`ToBytecodeArray` 里 `NewBytecodeArray` + `BytecodeVerifier::Verify` | 不理解语义，不知道寄存器生命周期 |

**关键锚点**

- `BytecodeGenerator::GenerateBytecode` @ [src/interpreter/bytecode-generator.cc:1788](../../../v8/src/interpreter/bytecode-generator.cc#L1788)
- `BytecodeGenerator::GenerateBytecodeBody` @ [src/interpreter/bytecode-generator.cc:1842](../../../v8/src/interpreter/bytecode-generator.cc#L1842)
- `BytecodeGenerator::GenerateBodyPrologue` @ [src/interpreter/bytecode-generator.cc:1869](../../../v8/src/interpreter/bytecode-generator.cc#L1869)
- `BytecodeGenerator::GenerateBodyStatements` @ [src/interpreter/bytecode-generator.cc:2111](../../../v8/src/interpreter/bytecode-generator.cc#L2111)
- `BytecodeGenerator::AllocateTopLevelRegisters` @ [src/interpreter/bytecode-generator.cc:2143](../../../v8/src/interpreter/bytecode-generator.cc#L2143)
- `BytecodeGenerator::BuildInitializationBlockForParametersIfExist` @ [src/interpreter/bytecode-generator.cc:2035](../../../v8/src/interpreter/bytecode-generator.cc#L2035)
- `BytecodeGenerator::FinalizeBytecode` @ [src/interpreter/bytecode-generator.cc:1593](../../../v8/src/interpreter/bytecode-generator.cc#L1593)
- `InterpreterCompilationJob::ExecuteJobImpl` @ [src/interpreter/interpreter.cc:172](../../../v8/src/interpreter/interpreter.cc#L172)
- `InterpreterCompilationJob::DoFinalizeJobImpl` @ [src/interpreter/interpreter.cc:256](../../../v8/src/interpreter/interpreter.cc#L256)
- `BytecodeArrayBuilder` @ [src/interpreter/bytecode-array-builder.h:39](../../../v8/src/interpreter/bytecode-array-builder.h#L39)
- `BytecodeArrayBuilder::ToBytecodeArray` @ [src/interpreter/bytecode-array-builder.cc:92](../../../v8/src/interpreter/bytecode-array-builder.cc#L92)
- `BytecodeRegisterAllocator::NewRegister` @ [src/interpreter/bytecode-register-allocator.h:37](../../../v8/src/interpreter/bytecode-register-allocator.h#L37)
- `BytecodeRegisterOptimizer` @ [src/interpreter/bytecode-register-optimizer.h:24](../../../v8/src/interpreter/bytecode-register-optimizer.h#L24)
- `BytecodeRegisterOptimizer::Flush` @ [src/interpreter/bytecode-register-optimizer.cc:352](../../../v8/src/interpreter/bytecode-register-optimizer.cc#L352)
- `BytecodeRegisterOptimizer::GetInputRegister` @ [src/interpreter/bytecode-register-optimizer.cc:513](../../../v8/src/interpreter/bytecode-register-optimizer.cc#L513)
- `BytecodeArrayWriter` @ [src/interpreter/bytecode-array-writer.h:34](../../../v8/src/interpreter/bytecode-array-writer.h#L34)
- `BytecodeArrayWriter::ToBytecodeArray` @ [src/interpreter/bytecode-array-writer.cc:46](../../../v8/src/interpreter/bytecode-array-writer.cc#L46)
- `BytecodeVerifier::Verify` @ [src/interpreter/bytecode-array-writer.cc:59](../../../v8/src/interpreter/bytecode-array-writer.cc#L59)
- `HandlerTableBuilder::ToHandlerTable` @ [src/interpreter/handler-table-builder.cc:20](../../../v8/src/interpreter/handler-table-builder.cc#L20)
- `BytecodeArray` @ [src/objects/bytecode-array.h:26](../../../v8/src/objects/bytecode-array.h#L26)
- `BytecodeArray::register_count` @ [src/objects/bytecode-array.h:88](../../../v8/src/objects/bytecode-array.h#L88)

**为什么这么设计**

- **`register_count` 是「推出来的」而不是「传进去的」**：`BytecodeArrayBuilder::ToBytecodeArray` 先看 `register_optimizer_` 是否存在，存在就 `Flush()` 然后用 `optimizer->maxiumum_register_index() + 1` 当 register_count（否则用 `total_register_count()`）。注册器数取决于等价消除之后真正被材料化到的最高寄存器——所以寄存器优化不仅能少发字节码，还能**缩小帧**。`frame_size = register_count * kSystemPointerSize` 在 writer 里算。
- **accumulator 是隐式寄存器，不是普通寄存器**：`register_count` 不含 accumulator（`Register::virtual_accumulator()` 有独立编码），大部分操作数是 `kReadWriteAccumulator`，这让 `AddSmi` 这类指令只有一个立即数操作数。x64 上它常驻 `rax`（`kInterpreterAccumulatorRegister`），handler 之间 tail-call 时靠约定保持。
- **寄存器操作数用一套 fp 相对编码同时寻址四类槽位**：`Register::ToOperand()` 是 `kRegisterFileStartOffset - index_`，而 index 为负表示形参（`FromParameterIndex` 用 `kFirstParamRegisterIndex - index`），`current_context` / `function_closure` / `bytecode_array` 等固定槽位也是同一套 index 空间。一套编码覆盖 locals、params、temporaries、帧头，是 register-based 设计在这里的**具体体现**（不是「因为更快」这种空话）。
- **`Flush` 的触发点是「语义上无法再追踪等价关系」的边界**：`PrepareForBytecode` 在 `IsJump` / `IsSwitch` / `Debugger` / `SuspendGenerator` / `ResumeGenerator` / `ForOfNext` 前调 `Flush()`，注释给的理由是「jump target 处的寄存器等价关系未知」。另外 `MarkTryBegin` 前也强制 `Flush`，保证 catch 里读到的寄存器都已材料化。
- **`BytecodeVerifier::Verify` 在 `NewBytecodeArray` 之后立刻跑**：字节码一旦进 trusted space 就可执行，校验必须在发布前完成；`verify_bytecode_full` 还被 `DEFINE_NEG_IMPLICATION` 与 light 绑成互斥，避免两套校验同时开。

**常见误解**

「`BytecodeGenerator` 直接往 `BytecodeArray` 里追加字节」。完全不是：生成期只写 Zone 内的 `BytecodeNode` 序列，**没有任何堆对象**；真正的 `BytecodeArray` 分配发生在 `FinalizeBytecode` → `ToBytecodeArray`，也正因如此 `ExecuteJobImpl` 才能被 `ParkIfOnBackgroundAndExecute` 包起来跑在后台。第二个误解是「`BytecodeRegisterOptimizer` 只做常量折叠」——它只做寄存器值等价与转移消除（`RegisterTransfer` / `GetInputRegister` / `PrepareOutputRegister`），一条算术都不会被它算掉。

### 3.4 阶段四：`InterpreterEntryTrampoline` 为什么必须存在

**做什么**

`Interpreter::Initialize` 在 builtins 初始化之后、反序列化完成之后执行（`Isolate::Init` 里 `interpreter_->Initialize()`）：先取 `InterpreterEntryTrampoline` 的 `instruction_start()` 存成 `interpreter_entry_trampoline_instruction_start_`，再把 768 个 `dispatch_table_` 槽位全部写成 `IllegalHandler` 的入口，最后 `ForEachBytecode` 把每个 (bytecode, operand_scale) 的 handler 通过 `SetBytecodeHandler` 填进去。

`Generate_InterpreterEntryTrampoline` 在 x64 上按固定顺序做：
1. 从 closure 的 `shared_function_info_` 取出 SFI，`GetSharedFunctionInfoBytecodeOrBaseline` 按 trusted data 的类型分三种走向：`BytecodeArray` / `InterpreterData` 正常、`Code`（baseline）走 `is_baseline`、其他走 `compile_lazy`（`TailCallBuiltin(Builtin::kCompileLazy)`）。
2. sandbox 下额外校验 dispatch table 条目里的 `parameter_count` 与 `BytecodeArray::parameter_size_` 相等（防「换字节码」攻击）。
3. 压帧：`push rbp; mov rbp,rsp`，再压 context / function / argc，再压 bytecode_array 与 Smi(bytecode_offset)，再压 feedback_vector；然后按 `BytecodeArray::frame_size_` 在栈上 push `undefined` 填满 register file，push 之前用 `StackLimitKind::kRealStackLimit` 做真实栈检查，溢出则 `Runtime::kThrowStackOverflow`。
4. 初始化 incoming `new.target`/generator 寄存器（若 `incoming_new_target_or_generator_register_` 非 0）。
5. 减 `FeedbackCell::interrupt_budget_`；`j(less)` 就进 `budget_interrupt`，`PushArgument` 后 `CallRuntime(Runtime::kBytecodeBudgetInterrupt_Ignition, 1)`；再查 `kInterruptStackLimit`，触发则把栈上 bytecode offset 改成 `kFunctionEntryBytecodeOffset` 后 `CallRuntime(Runtime::kStackGuard)`。
6. `do_dispatch`：`Move(kInterpreterDispatchTableRegister, ExternalReference::interpreter_dispatch_table_address)`，`movzxbq` 取当前 offset 处的 opcode，`movq` 从表里取出 handler 入口，`__ call(kJavaScriptCallCodeStartRegister)`。**这条 call 的位置被记成 `interpreter_entry_return_pc_offset`**（`--interpreted-frames-native-stack` 与 CET shadow stack 都依赖它）。
7. 从 handler 返回后（`Return` 字节码、或 tail-call 内建后回来 dispatch）：重新从帧上取 bytecode array 与 offset，`AdvanceBytecodeOffsetOrReturn`，是 return 就 `LeaveInterpreterFrame` + `ret`，否则 `jmp do_dispatch`。

**`InterpreterEntryTrampoline` 与 `GetBytecodeHandler` / `SetBytecodeHandler` 的关系**

三者是**同一张表的两端**：

- `Interpreter::GetDispatchTableIndex(bytecode, operand_scale)` 定义索引：`bytecode + OperandScaleAsIndex(scale) * 256`，即 `kDispatchTableSize = kNumberOfWideVariants * (kMaxUInt8 + 1) = 3 * 256 = 768`。
- `Interpreter::GetBytecodeHandler(bytecode, scale)` 是**查表的上层 API**：先 `BuiltinIndexFromBytecode` 把 (bytecode, scale) 折成 builtin 序号（wide/quad 走 `kWideBytecodeToBuiltinsMapping` 偏移，ShortStar 16 个 opcode 折叠成同一个 handler），再 `isolate_->builtins()->code(builtin)` 取出 `Code`。它返回的是 **Code 对象**，不是入口地址。
- `Interpreter::SetBytecodeHandler(bytecode, scale, handler)` 是**写表的唯一入口**：断言 `!handler->has_instruction_stream()`（handler 是 embedded builtin，代码在 embedded blob 里）且 `kind() == BYTECODE_HANDLER`，然后 `dispatch_table_[index] = handler->instruction_start()`——**表里存的是裸入口地址，不是 Code**。
- `InterpreterEntryTrampoline` 是**读表的人**：它用 `ExternalReference::interpreter_dispatch_table_address` 拿到 `&dispatch_table_[0]`，按 `times_system_pointer_size` 索引，`call` 那个地址。所以「表」是 trampoline 与 handler 之间唯一的耦合面；`SetBytecodeHandler` 在启动期填表，trampoline 在运行期消费表。

**为什么必须存在（为什么不能直接 jump 到字节码首地址）**

1. **字节码不是机器码，第一个「地址」需要现场算出来**：`BytecodeArray` 里存的是 opcode 字节，执行它必须经过「读 opcode → 查表 → 跳到对应 C++/CSA 生成的 handler」。谁来做第一次查表？只能是 trampoline。否则调用方（`Generate_Call`）就得知道 `BytecodeArray` 的内部布局和 dispatch table 的位置——那是解释器的私有知识。
2. **必须有人把「C++/JS 调用约定」翻译成「解释器约定」**：进入 handler 时要求五个状态固定在某些寄存器里（accumulator、bytecode offset、bytecode array、dispatch table base、frame pointer）。调用点是普通 JS 调用约定（rdi=function, rsi=context, rax=argc, rdx=new_target），两者不一致，中间必须有一段代码做转换。这段代码就是 trampoline。
3. **必须有人在栈上建解释器帧并填 register file**：`BytecodeArray::frame_size_` 决定要为 locals+temporaries 留多少槽，且这些槽**必须先填 `undefined`**（GC 会扫这些槽，看到野值会崩）。建帧 + 填充 + 栈溢出检查是一段不可省略的序言。
4. **必须有人做「进函数就查一次」的预算与栈中断**：interrupt budget 在入口减一次（`BytecodeArray::length_` 那么多），这是分层优化的起点；`kInterruptStackLimit` 检查也在这里。这些是「每次进入函数一次」的语义，放在任何单个 handler 里都不对。
5. **必须有人兜住「字节码被 flush / 还没编译」**：`GetSharedFunctionInfoBytecodeOrBaseline` 的三个出口（正常 / baseline / compile_lazy）只有在 trampoline 里才能实现，因为这里才有 closure 与 SFI。
6. **必须给栈回溯与去优化一个可识别的「解释器入口 PC」**：`StackFrameIterator::ComputeStackFrameType` 判 `INTERPRETED` 时，靠的正是「当前 PC 落在 `InterpreterEntryTrampoline` / `InterpreterEnterAtBytecode` / `InterpreterEnterAtNextBytecode` 里，或帧上存着这些 builtin 的副本」。**没有 trampoline 就没有一个稳定的「我是解释器帧」的 PC 证据**，`IsInterpreterFramePc` 会失效。同一机制还提供 `interpreter_entry_return_pc_offset`——deopt 与 profiler 用它把「从 handler 返回的地址」映射回 trampoline 里的固定位置。

再补一条容易漏的：`Interpreter::Initialize` 里先 `DCHECK(!code->has_instruction_stream())` 再取 `instruction_start()`。embedded builtin 没有自己的 `InstructionStream`，其代码在 embedded blob 中，`instruction_start()` 会走 `EmbeddedData::FromBlob().InstructionStartOf(builtin_id())`——所以表里存的是 blob 内地址，**每个 isolate 不各有一份 handler 机器码**，只是各自有一张 768 项的地址表。

**关键锚点**

- `Builtins::Generate_InterpreterEntryTrampoline` @ [src/builtins/x64/builtins-x64.cc:1208](../../../v8/src/builtins/x64/builtins-x64.cc#L1208)
- `GetSharedFunctionInfoBytecodeOrBaseline` @ [src/builtins/x64/builtins-x64.cc:792](../../../v8/src/builtins/x64/builtins-x64.cc#L792)
- `kCompileLazy` @ [src/builtins/x64/builtins-x64.cc:1459](../../../v8/src/builtins/x64/builtins-x64.cc#L1459)
- `SetInterpreterEntryReturnPCOffset` @ [src/builtins/x64/builtins-x64.cc:1383](../../../v8/src/builtins/x64/builtins-x64.cc#L1383)
- `LeaveInterpreterFrame` @ [src/builtins/x64/builtins-x64.cc:1058](../../../v8/src/builtins/x64/builtins-x64.cc#L1058)
- `Runtime_BytecodeBudgetInterrupt_Ignition` @ [src/runtime/runtime-internal.cc:482](../../../v8/src/runtime/runtime-internal.cc#L482)
- `kInterpreterAccumulatorRegister` @ [src/codegen/x64/register-x64.h:445](../../../v8/src/codegen/x64/register-x64.h#L445)
- `Interpreter::Initialize` @ [src/interpreter/interpreter.cc:334](../../../v8/src/interpreter/interpreter.cc#L334)
- `Interpreter::GetBytecodeHandler` @ [src/interpreter/interpreter.cc:103](../../../v8/src/interpreter/interpreter.cc#L103)
- `Interpreter::SetBytecodeHandler` @ [src/interpreter/interpreter.cc:109](../../../v8/src/interpreter/interpreter.cc#L109)
- `Interpreter::GetDispatchTableIndex` @ [src/interpreter/interpreter.cc:114](../../../v8/src/interpreter/interpreter.cc#L114)
- `BuiltinIndexFromBytecode` @ [src/interpreter/interpreter.cc:74](../../../v8/src/interpreter/interpreter.cc#L74)
- `kIllegalHandler` @ [src/interpreter/interpreter.cc:351](../../../v8/src/interpreter/interpreter.cc#L351)
- `Interpreter::ForEachBytecode` @ [src/interpreter/interpreter.cc:319](../../../v8/src/interpreter/interpreter.cc#L319)
- `Interpreter::IsDispatchTableInitialized` @ [src/interpreter/interpreter.cc:376](../../../v8/src/interpreter/interpreter.cc#L376)
- `BytecodeHandlerData` @ [src/interpreter/interpreter.h:38](../../../v8/src/interpreter/interpreter.h#L38)
- `ExternalReference::interpreter_dispatch_table_address` @ [src/codegen/external-reference.cc:324](../../../v8/src/codegen/external-reference.cc#L324)
- `SetupIsolateDelegate::SetupBuiltinsInternal` @ [src/builtins/setup-builtins-internal.cc:470](../../../v8/src/builtins/setup-builtins-internal.cc#L470)
- `CompileBytecodeHandler` @ [src/builtins/setup-builtins-internal.cc:372](../../../v8/src/builtins/setup-builtins-internal.cc#L372)
- `GenerateBytecodeHandler` @ [src/interpreter/interpreter-generator.cc:3674](../../../v8/src/interpreter/interpreter-generator.cc#L3674)
- `Bytecodes::BytecodeHasHandler` @ [src/interpreter/bytecodes.cc:335](../../../v8/src/interpreter/bytecodes.cc#L335)
- `InterpreterAssembler::Dispatch` @ [src/interpreter/interpreter-assembler.cc:1398](../../../v8/src/interpreter/interpreter-assembler.cc#L1398)
- `InterpreterAssembler::DispatchToBytecode` @ [src/interpreter/interpreter-assembler.cc:1414](../../../v8/src/interpreter/interpreter-assembler.cc#L1414)
- `InterpreterAssembler::DispatchWide` @ [src/interpreter/interpreter-assembler.cc:1429](../../../v8/src/interpreter/interpreter-assembler.cc#L1429)
- `Bytecodes::IsStarLookahead` @ [src/interpreter/bytecodes.cc:261](../../../v8/src/interpreter/bytecodes.cc#L261)
- `InterpreterAssembler::StarDispatchLookahead` @ [src/interpreter/interpreter-assembler.cc:1340](../../../v8/src/interpreter/interpreter-assembler.cc#L1340)
- `Generate_InterpreterEnterBytecode` @ [src/builtins/x64/builtins-x64.cc:1886](../../../v8/src/builtins/x64/builtins-x64.cc#L1886)
- `Builtins::Generate_InterpreterEnterAtBytecode` @ [src/builtins/x64/builtins-x64.cc:2028](../../../v8/src/builtins/x64/builtins-x64.cc#L2028)
- `Builtins::Generate_InterpreterEnterAtNextBytecode` @ [src/builtins/x64/builtins-x64.cc:1978](../../../v8/src/builtins/x64/builtins-x64.cc#L1978)
- `InterpretedFrame::PatchBytecodeOffset` @ [src/execution/frames.cc:3702](../../../v8/src/execution/frames.cc#L3702)
- `IsInterpreterFramePc` @ [src/execution/frames.cc:478](../../../v8/src/execution/frames.cc#L478)
- `ComputeBuiltinFrameType` @ [src/execution/frames.cc:894](../../../v8/src/execution/frames.cc#L894)
- `TieringManager::OnInterruptTick` @ [src/execution/tiering-manager.cc:602](../../../v8/src/execution/tiering-manager.cc#L602)

**为什么这么设计（表结构与 handler 的二级分派）**

- **`kIllegalHandler` 打底是安全需求**：`Initialize` 先把 768 项全写成 `IllegalHandler`（注释说这样非法 opcode 会被报成 sandbox violation，而不是执行任意字节码），再逐个覆盖；宽操作数组合非法时 `BuiltinIndexFromBytecode` 直接返回 `Builtin::kIllegalHandler`，于是那些槽位永远停在兜底值。`IsDispatchTableInitialized` 用 `dispatch_table_[0] != kNullAddress` 做最终断言。
- **`DispatchWide` 用 `bytecode + 256*scale` 索引**：`Wide`(0x00) / `ExtraWide`(0x01) 是独立 opcode，它们的 handler 先 `Advance(1)` 越过前缀，再 `LoadBytecode` 取真正的 opcode，用 `base_index + next_bytecode` 查表。所以同一逻辑字节码在三档 scale 下有三份机器码，入口都在同一张表里。
- **`Star` 的短码 + lookahead 是纯性能构造**：`Star0..Star15` 16 个单字节 opcode 全部映射到同一个 handler（靠 `StoreRegisterForShortStar` 从 opcode 字节反推目标寄存器）；更激进的是 `DispatchToBytecodeWithOptionalStarLookahead`：当刚执行完的字节码满足 `Bytecodes::IsStarLookahead` 且下一个字节码是短 Star 时，**在当前 handler 内联执行那次 store**、offset 前进 1、再取下一个 opcode 二次分派，省掉一次间接跳转并把 `Load/Op → StarN → Next` 与 `Load/Op → Other` 分成两个分支预测站点。
- **handler 自己也是 builtin，由 `CompileBytecodeHandler` 在启动期编译**：`SetupBuiltinsInternal` 里对每个 (bytecode, scale) 调 `CompileBytecodeHandler`（CSA 版）→ `Pipeline::NewBytecodeHandlerCompilationJob`，或 `CompileBytecodeHandlerTSA` → `Pipeline::NewBytecodeHandlerCompilationJobTSA`。所以「dispatch table 里是机器码地址」这件事的源头是 builtins 编译，不是解释器自己生成代码。

**常见误解**

「`dispatch_table_` 里存的是 `Code` 对象」。不是，存的是 `Address`（`handler->instruction_start()`）。`GetBytecodeHandler` 返回 `Code`，`SetBytecodeHandler` 才落成地址——两者不是同一种东西。第二个误解是「handler 是解释执行的」：每个字节码 handler 都是一段真正的机器码（CSA / Turboshaft 生成、启动期编译进 embedded blob），Ignition 是**threaded code**，不是「用 switch 逐条解释」。第三个误解是「宽操作数需要额外 handler」：`Wide`/`ExtraWide` 确实是独立 opcode 且有自己的表项，但逻辑处理器在 `HandlerTable` 意义上仍是同一个语义。

### 3.5 阶段五：一次 JS 调用之后帧怎么压，`JavaScriptFrame` 与 `StandardFrame` 是什么关系

**做什么**

`Execution::Call` 只做参数归一（`NormalizeReceiver`：全局对象换成 global proxy）然后进 `Invoke`。`Invoke` 里先处理 API function 快捷路径（`IsApiFunction()` 且不需要 break-at-entry 时直接 `Builtins::InvokeApiFunction`，不建 JS 帧），再置 `VMState<JS>`、做 `AllowJavascriptExecution` / `ThrowOnJavascriptExecution` / `DumpOnJavascriptExecution` 三道闸，需要时建 ScriptContext，最后取 `JSEntry(isolate, target, is_construct)` 返回的 builtin code（`JSEntry` / `JSConstructEntry` / `JSRunMicrotasksEntry`），把地址转成 `GeneratedCode<...>` 并 `stub_entry.Call(isolate_root, new_target, target, receiver, argc, argv)`。**这是 C++ 栈切到 JS 栈的唯一入口**。

`Generate_JSEntry` → `Generate_JSEntryTrampolineHelper`：`EnterSandbox()` → 建 `StackFrame::INTERNAL` 帧 → 从 isolate 取当前 context 装进 rsi（并在 DEBUG 下把 isolate 的 context 清成 `kNoContext`）→ push function → 按 argc 压实参（实参来自 handle 数组，`ArgumentsElementType::kHandle`）→ push receiver → `CallBuiltin(Builtins::Call())`。`Builtins::Call` = `Generate_Call`，判出 `JSFunction` 后 tail-call 到 `CallFunction`，再 `InvokeFunctionCode`：从 `JSFunction::dispatch_handle_` 读 handle，`LoadEntrypointFromJSDispatchTable` 取出 entrypoint，`jmp rcx`（tail 调用）。于是进入 `InterpreterEntryTrampoline`（或 baseline / 优化代码），按 3.4 的流程压出解释器帧。

帧的关系（**这是本节最容易被问倒的一点**）：

```
CommonFrame
 ├─ CommonFrameWithJSLinkage
 │   ├─ JavaScriptFrame            ← 注释里写的就是 "aka StandardFrame"
 │   │   ├─ UnoptimizedJSFrame
 │   │   │   ├─ InterpretedFrame   （type == INTERPRETED）
 │   │   │   └─ BaselineFrame      （type == BASELINE）
 │   │   └─ OptimizedJSFrame
 │   │       ├─ MaglevFrame
 │   │       └─ TurbofanJSFrame
 │   └─ TypedFrameWithJSLinkage
 │       ├─ BuiltinFrame
 │       └─ JavaScriptBuiltinContinuationFrame
 ├─ TurbofanStubWithContextFrame
 └─ TypedFrame
     ├─ NativeFrame
     ├─ EntryFrame / ConstructEntryFrame
     ├─ ExitFrame / BuiltinExitFrame
     ├─ StubFrame ...
     └─ Internal（ConstructFrame / FastConstructFrame / ...）
```

关键点：**`StandardFrame` 在当前树里不是一个 C++ 类，而是 `JavaScriptFrame` 的别名**。[`src/execution/frames.h:31`](../../../v8/src/execution/frames.h#L31) 的注释原文是 `JavaScriptFrame (aka StandardFrame)`，实际类声明只有 `class JavaScriptFrame : public CommonFrameWithJSLinkage`。「StandardFrame」这套布局（fp+0 存 caller fp、fp+8 存 return address、fp-8 存 context 或 type marker、fp-16 存 function、fp-24 存 argc）由 `StandardFrameConstants` 表达，`ScriptFrame` / `StandardFrame` 只剩注释与常量名，不剩类型。因此讨论「`JavaScriptFrame` 与 `StandardFrame` 的关系」时，正确说法是：**`JavaScriptFrame` 是承载 StandardFrame 布局的那一族帧的基类，`StandardFrameConstants` 是那套布局的常量**；`InterpretedFrame` 在它之上多压三个槽（bytecode array、bytecode offset / feedback cell、feedback vector），`UnoptimizedFrameConstants` 描述这三个槽。

栈回溯靠什么 walked：`StackFrameIterator`（同步、精确版）与 `StackFrameIteratorForProfiler`（信号处理器里的保守版）。类型判定在 `StackFrameIterator::ComputeStackFrameType`：先看 `kContextOrFrameTypeOffset` 处是不是 Smi 型 marker（是则 `MarkerToType`，这是所有 typed frame 的判据）；否则 `GetContainingCode(isolate, pc)` 取包含 PC 的 Code，按 `CodeKind` 分派——`BUILTIN` 且是 interpreter/baseline trampoline → `INTERPRETED`（`ComputeBuiltinFrameType` 的注释直说「Frames for baseline entry trampolines on the stack are still interpreted frames」）、`BASELINE` → `BASELINE`、`MAGLEV` → `MAGLEV`、`TURBOFAN_JS` → `TURBOFAN_JS`、`BYTECODE_HANDLER`/`INTERPRETED_FUNCTION` 落到 marker 兜底。`JavaScriptFrame::GetFunctions` 则是最小回溯接口：非优化帧只 push 一个 SFI（`function()->shared()`），优化帧由子类覆写以展开内联的多个 SFI。

**关键锚点**

- `Execution::Call` @ [src/execution/execution.cc:587](../../../v8/src/execution/execution.cc#L587)
- `Invoke` @ [src/execution/execution.cc:309](../../../v8/src/execution/execution.cc#L309)
- `JSEntry` @ [src/execution/execution.cc:175](../../../v8/src/execution/execution.cc#L175)
- `Builtins::Generate_JSEntry` @ [src/builtins/x64/builtins-x64.cc:620](../../../v8/src/builtins/x64/builtins-x64.cc#L620)
- `Generate_JSEntryTrampolineHelper` @ [src/builtins/x64/builtins-x64.cc:634](../../../v8/src/builtins/x64/builtins-x64.cc#L634)
- `Builtins::Generate_Call` @ [src/builtins/x64/builtins-x64.cc:3221](../../../v8/src/builtins/x64/builtins-x64.cc#L3221)
- `Builtins::Generate_CallFunction` @ [src/builtins/x64/builtins-x64.cc:2965](../../../v8/src/builtins/x64/builtins-x64.cc#L2965)
- `MacroAssembler::InvokeFunctionCode` @ [src/codegen/x64/macro-assembler-x64.cc:4668](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4668)
- `JavaScriptFrame` @ [src/execution/frames.h:783](../../../v8/src/execution/frames.h#L783)
- `CommonFrameWithJSLinkage` @ [src/execution/frames.h:741](../../../v8/src/execution/frames.h#L741)
- `UnoptimizedJSFrame` @ [src/execution/frames.h:1220](../../../v8/src/execution/frames.h#L1220)
- `InterpretedFrame` @ [src/execution/frames.h:1267](../../../v8/src/execution/frames.h#L1267)
- `JavaScriptFrame::GetFunctions` @ [src/execution/frames.cc:2628](../../../v8/src/execution/frames.cc#L2628)
- `StackFrameIterator` @ [src/execution/frames.h:1837](../../../v8/src/execution/frames.h#L1837)
- `StackFrameIterator::ComputeStackFrameType` @ [src/execution/frames.cc:976](../../../v8/src/execution/frames.cc#L976)
- `StandardFrameConstants` @ [src/execution/frame-constants.h:109](../../../v8/src/execution/frame-constants.h#L109)
- `UnoptimizedFrameConstants` @ [src/execution/frame-constants.h:786](../../../v8/src/execution/frame-constants.h#L786)
- `InterpreterFrameConstants` @ [src/execution/frame-constants.h:818](../../../v8/src/execution/frame-constants.h#L818)

**为什么这么设计**

- **`arity` 与 `parameter_count` 分开**：`StandardFrameConstants::kArgCOffset` 处的值注释明说是「an integer (not a Smi) containing the actual number of arguments passed」——实参个数必须是裸整数，因为栈上它可能被当作偏移参与运算；而形参个数是 SFI/dispatch table 里的 `parameter_count`。两者不等时由 `InvokePrologue` 补 `undefined` 或丢弃多余实参。sandbox 下 trampoline 还要交叉校验两者（`kJSSignatureMismatch`），防止 dispatch 条目被换。
- **typed frame 用 Smi marker、JS frame 用真 Context 指针**：一个 bit 就能区分（HeapObject 低 bit 为 1、Smi 为 0），不需要额外类型字段，也不需要为每个 JS 帧多存一个类型标记——所以 JS 帧能保持最小。
- **「baseline entry trampoline 的帧仍算 INTERPRETED」**：因为那帧里真的还是 `BytecodeArray` + bytecode offset 在执行（Sparkplug 是字节码的一一对应翻译，offset 语义不变）。否则断点、异常查表都要写两套。
- **`Invoke` 里先判 API function**：C++ callback 不需要 JS 帧，但 `BreakAtEntry` 需要，所以条件是「`IsApiFunction()` 且 `!BreakAtEntry()`」。这一条同时解释了为什么 API callback 的异常不会经过 JS 帧查表。

**常见误解**

「`Execution::Call` 会为被调函数建帧」。不会：真正压帧的是 trampoline / baseline prologue / 优化代码 prologue。`Execution::Call` 只负责把 C++ 参数搬上栈、选对 entry builtin、`SealHandleScope` 后 `stub_entry.Call`。第二个误解是「`JavaScriptFrame` 与 `StandardFrame` 是两个类，之间有继承」——见上，`StandardFrame` 只是 `JavaScriptFrame` 的别名说法，能继承的只有 `CommonFrame` / `CommonFrameWithJSLinkage`。

### 3.6 阶段六：一个具体字节码例子（**从生成器代码推断，非实际 dump**）

**做什么**

挑一个极小的 JS（`function f(a){ return a + 1; }`），从 `bytecode-generator.cc` 的对应分支逐步推导它会生成哪些字节码，作为 3.3 里「builder 分工」与 3.4 里「handler 语义」的具体落点。**本节不执行任何代码**，只是把 AST 形状映射到发射点。

> **以下是本文从 `bytecode-generator.cc` 的对应分支推断出的字节码序列，不是 `--print-bytecode` 的真实输出：本树没有 `build/`、`out/`，无法构建 d8，也就无法 dump。**

样例：`function f(a){ return a + 1; }`（非严格、无闭包、`arguments` 未使用、非 async/generator）。

推断过程逐跳对应源码：

1. `GenerateBytecode` 里 `NeedsContextInitialization(closure_scope())` 需要 `scope->NeedsContext()`；本例函数体内没有任何被内层捕获的变量，据 `NeedsContextInitialization` 的定义（`NeedsContext() && !is_script_scope() && !is_module_scope()`）推断为 false → 直接 `GenerateBytecodeBody()`，**不生成** `CreateFunctionContext` 一类的激活上下文代码。
2. `GenerateBodyPrologue`：`VisitArgumentsObject` / `VisitRestArgumentsArray` / `VisitThisFunctionVariable` / `VisitNewTargetVariable` 在参数为 `nullptr` 时都立即 `return`（`VisitArgumentsObject` 开头就 `if (variable == nullptr) return;`）。本例这四个变量都不存在 → **一条字节码都不发**。
3. `GenerateBodyStatements(0)` → `VisitStatements` → 唯一语句 `return a + 1;` → `VisitReturnStatement`：`SetStatementPosition` 后 `VisitForAccumulatorValue(stmt->expression())`。
4. 表达式是 `BinaryOperation(kAdd)` → `VisitBinaryOperation` 的 `default` 分支 → `VisitArithmeticExpression`。`expr->IsSmiLiteralOperation(&subexpr, &literal)` 对 `a + 1` 成立（`MatchSmiLiteralOperation` 判 right 是 `SmiLiteral`；注意 `Add` **不在** `IsCommutativeOperationWithSmiLiteral` 里，注释理由是「Add is not commutative due to potential for string addition」，但 `x + 1` 这种「Smi 在右」的形式本来就命中第一个匹配，所以不需要交换）。
5. 于是 `VisitForAccumulatorValue(subexpr)`，`subexpr` 是 `a` → `VisitVariableProxy` → `BuildVariableLoad`，走 `VariableLocation::PARAMETER` 分支 → `builder()->LoadAccumulatorWithRegister(builder()->Parameter(0))`。`Parameter(i)` 是 `Register::FromParameterIndex(i + 1)`，`ToString()` 把它打印成 `a0` → 发射 **`Ldar a0`**（若 register optimizer 认为 accumulator 已持有该值，这条 `Ldar` 会被省掉；`ignition_reo` 声明值为 true）。
6. `builder()->BinaryOperationSmiLiteral(kAdd, Smi(1), kFeedbackIsEmbedded)` → 内部 `OutputAddSmi(1, ...)` → 发射 **`AddSmi [1]`**（`AddSmi` 的操作数是 `kImm` + `kEmbeddedFeedback`，即立即数 + 1 字节内嵌反馈）。
7. `ReturnAccumulator` → `ControlScopeForTopLevel::Execute(CMD_RETURN)` → `BuildReturn` → `builder()->Return()` → 发射 **`Return`**。
8. 回到 `GenerateBodyStatements`：此时 `RemainderOfBlockIsDead()` 为真（`Return` 之后 basic block 已终结，writer 会丢弃后续指令），所以**不会**补隐式的 `LdaUndefined; Return`。

推断结果（三行）：

```
Ldar a0
AddSmi [1]
Return
```

- `a0` 是第一个形参，`<this>` 是 receiver（`Register::ToString` 里 `parameter_index == 0` 打印 `<this>`，否则打印 `a{index-1}`）。
- 只要 `a` 是 Smi，`AddSmi` 的 handler 就走「已知 rhs 是 Smi」的快路径（`BinaryOpSmiWithEmbeddedFeedback` 传 `rhs_known_smi=true`），不命中则退到通用 `BinaryOpAssembler::Generate_AddWithFeedback` 并写内嵌反馈。
- 如果写成 `return 1 + a;`，同样命中（`MatchSmiLiteralOperation(right_, left_, ...)` 在 `IsSmiLiteralOperation` 的第二个析取项里，但需要 `IsCommutativeOperationWithSmiLiteral(op())` 为真；`Add` 不满足，故 `1 + a` **不会**被折成 `AddSmi`，会走 `Ldar`/`Star`/`Add` 三指令形式）。这一条是从 [`src/ast/ast.cc:1001`](../../../v8/src/ast/ast.cc#L1001) 的 `IsCommutativeOperationWithSmiLiteral` 推断，未经 dump 验证。
- 若函数需要 context（例如内层有闭包捕获 `a`），第 1 步会改走 `BuildNewLocalActivationContext` + `BuildLocalActivationContextInitialization` 分支，字节码会多出建 context、把形参搬进 context slot 的一组指令；本文不给出具体序列（需要通读 `ContextScope` 一族，且同样无法 dump 验证）。

**为什么这么设计**

- **Smi 特化发生在 AST 层而不是字节码层**：`IsSmiLiteralOperation` 是 `BinaryOperation` 的方法，`x + 1` 在进 builder 之前就已经被识别成「accumulator 与一个 Smi 立即数相加」，所以能直接发只有一个操作数的 `AddSmi`。若放到字节码层做「常量池里是 Smi 就特化」，`ConstantArrayBuilder` 就得多一轮判别，且没法在 `Add` 与 `AddSmi` 之间选（两者编码不同）。
- **`Add` 不参与交换律特化是有语义原因的**：`IsCommutativeOperationWithSmiLiteral` 的注释写「Add is not commutative due to potential for string addition」——`1 + a` 与 `a + 1` 在 `a` 是字符串时结果不同（前者 `"1"+a`，后者 `a+"1"` 的 `ToPrimitive` 顺序不同），所以不能简单把 `1 + a` 拍成 `AddSmi`。
- **隐式 return 由 `RemainderOfBlockIsDead()` 决定**：`GenerateBodyStatements` 只在块还有活代码时才补 `LdaUndefined; Return`。这个判据由 `BytecodeArrayWriter::exit_seen_in_block_` 维护（遇到 `Return`/`Jump`/`Throw`/`ReThrow`/`Abort` 置位，`Bind` 新标签清位），所以「函数末尾」不是语法位置而是**数据流位置**。

**常见误解**

「`return a + 1` 一定生成 `Ldar a0; Star r0; Ldar ...; Add r0`」。不会：`IsSmiLiteralOperation` 把右操作数折成立即数后，只需 accumulator 里放着 `a`，直接 `AddSmi [1]`；中间那对 `Star`/`Ldar` 根本不会产生。第二个误解是「`Ldar a0` 一定出现」——`ignition_reo`（声明值 true）下若 accumulator 已持有 `a` 的值，`DoLdar` 会被等价消除，这条 `Ldar` 可能被省掉。

**关键锚点**

- `BytecodeGenerator::VisitReturnStatement` @ [src/interpreter/bytecode-generator.cc:2652](../../../v8/src/interpreter/bytecode-generator.cc#L2652)
- `BytecodeGenerator::VisitVariableProxy` @ [src/interpreter/bytecode-generator.cc:4951](../../../v8/src/interpreter/bytecode-generator.cc#L4951)
- `BytecodeGenerator::BuildVariableLoad` @ [src/interpreter/bytecode-generator.cc:4979](../../../v8/src/interpreter/bytecode-generator.cc#L4979)
- `BytecodeGenerator::VisitArithmeticExpression` @ [src/interpreter/bytecode-generator.cc:8385](../../../v8/src/interpreter/bytecode-generator.cc#L8385)
- `BinaryOperation::IsSmiLiteralOperation` @ [src/ast/ast.cc:1018](../../../v8/src/ast/ast.cc#L1018)
- `BytecodeArrayBuilder::LoadAccumulatorWithRegister` @ [src/interpreter/bytecode-array-builder.cc:748](../../../v8/src/interpreter/bytecode-array-builder.cc#L748)
- `BytecodeArrayBuilder::BinaryOperationSmiLiteral` @ [src/interpreter/bytecode-array-builder.cc:481](../../../v8/src/interpreter/bytecode-array-builder.cc#L481)
- `BytecodeArrayBuilder::LoadLiteral` @ [src/interpreter/bytecode-array-builder.cc:666](../../../v8/src/interpreter/bytecode-array-builder.cc#L666)
- `BytecodeArrayBuilder::Return` @ [src/interpreter/bytecode-array-builder.cc:1507](../../../v8/src/interpreter/bytecode-array-builder.cc#L1507)
- `BytecodeArrayBuilder::Parameter` @ [src/interpreter/bytecode-array-builder.cc:75](../../../v8/src/interpreter/bytecode-array-builder.cc#L75)
- `AddSmi` @ [src/interpreter/bytecodes.h:249](../../../v8/src/interpreter/bytecodes.h#L249)
- `Ldar` @ [src/interpreter/bytecodes.h:87](../../../v8/src/interpreter/bytecodes.h#L87)
- `Return` @ [src/interpreter/bytecodes.h:487](../../../v8/src/interpreter/bytecodes.h#L487)
- `IGNITION_HANDLER(AddSmi` @ [src/interpreter/interpreter-generator.cc:1135](../../../v8/src/interpreter/interpreter-generator.cc#L1135)
- `BinaryOpSmiWithEmbeddedFeedback` @ [src/interpreter/interpreter-generator.cc:1031](../../../v8/src/interpreter/interpreter-generator.cc#L1031)
- `IGNITION_HANDLER(Ldar` @ [src/interpreter/interpreter-generator.cc:146](../../../v8/src/interpreter/interpreter-generator.cc#L146)
- `IGNITION_HANDLER(Return` @ [src/interpreter/interpreter-generator.cc:3115](../../../v8/src/interpreter/interpreter-generator.cc#L3115)
- `VisitArgumentsObject` @ [src/interpreter/bytecode-generator.cc:9155](../../../v8/src/interpreter/bytecode-generator.cc#L9155)
- `BytecodeRegisterOptimizer::PrepareForBytecode` @ [src/interpreter/bytecode-register-optimizer.h:75](../../../v8/src/interpreter/bytecode-register-optimizer.h#L75)
- `BytecodeArrayBuilder::PrepareToOutputBytecode` @ [src/interpreter/bytecode-array-builder.cc:1822](../../../v8/src/interpreter/bytecode-array-builder.cc#L1822)

### 3.7 阶段七：异常——从 `Isolate::Throw` 到 `v8::TryCatch`

**做什么**

抛出侧分两个入口：`Isolate::ThrowAt`（带 `MessageLocation`，把 `error_start_pos` / `error_end_pos` / `error_script` 三个 symbol 属性写进异常对象，然后 `Throw(*exception, location)`）与 `Isolate::Throw`（真正落状态）。`Throw` 的顺序是：

1. 若已有 pending exception，只允许是 termination exception，直接返回它（注释解释：`raw_exception` 准备期间可能被 near-heap-limit callback 打了 termination）；
2. `HandleScope` + 可选 `--print-all-exceptions` 打印；
3. 判 `requires_message`（可被 JS 捕获 && （无 try_catch_handler 或 handler 是 verbose 或 capture_message）），并保留 `rethrowing_message_` 标志（`v8::TryCatch::ReThrow` 复用旧 message，不新建）；
4. 通知 debugger（`debug()->OnThrow`，可能直接返回另一个异常）；
5. 需要时 `CreateMessageOrAbort` 造 `JSMessageObject` 并 `set_pending_message`；
6. **`set_exception(*exception)`**——写入 `ThreadLocalTop::exception_`；
7. `PropagateExceptionToExternalTryCatch(TopExceptionHandlerType(*exception))`：把异常写进最外层 `v8::TryCatch` 的 `exception_` / `message_obj_`；
8. 返回 `ReadOnlyRoots(heap()).exception()`，即 **`ExceptionHole` sentinel**。

传播侧：`RUNTIME_FUNCTION` 把这个 sentinel 当返回值交回 `Generate_CEntry`。CEntry 在拿结果后第一时间 `CompareRoot(rax, RootIndex::kException, kFullPointer)`，相等就进 `exception_returned` 分支，`CallCFunction(Runtime::kUnwindAndFindExceptionHandler)`。

`Isolate::UnwindAndFindHandler` 是真正的帧间传播：从 `StackFrameIterator` 的**最内层帧**开始逐帧 `Advance`，按 `StackFrame::type()` 分派——`ENTRY`/`CONSTRUCT_ENTRY` 直接取 `frame->top_handler()` 并 `HandlerTable(code).LookupReturn(0)`（entry frame 必有一个 handler）；`INTERPRETED`/`BASELINE` 走 `UnoptimizedJSFrame::LookupExceptionHandlerInTable`（内部 `HandlerTable::LookupHandlerIndexForRange(bytecode_offset)` + `MarkHandlerUsed` + 返回 `GetRangeHandler`，并从 `GetRangeData` 取出 context 寄存器号）；`MAGLEV`/`TURBOFAN_JS` 走 `OptimizedJSFrame::LookupExceptionHandlerInTable`（`LookupReturn(pc_offset)`，值为 `kLazyDeopt` 时先 `Deoptimizer::DeoptimizeFunction(.., kExceptionCaught)` 再重查）；`STUB` 要求 `code->is_turbofanned() && has_handler_table()`；`BUILTIN` 断言必查不到 handler。命中后 `FoundHandler` 把 `pending_handler_context_` / `pending_handler_entrypoint_` / `pending_handler_constant_pool_` / `pending_handler_fp_` / `pending_handler_sp_` / `num_frames_above_pending_handler_` 写进 `ThreadLocalTop`，然后 `clear_internal_exception()` 并返回 exception。对 `InterpretedFrame` 还多做一步：`PatchBytecodeOffset(handler_offset)`（把帧里的 offset 改到 catch 落地点的字节码 offset），并切到 builtin `InterpreterEnterAtBytecode` 作为入口（它的 handler_offset 固定为 0）。

回到 CEntry：从 `ThreadLocalTop` 读回 `rsi`（context）/`rsp`/`rbp`，若非 JS 帧则 `rsi==0` 就不回写帧上的 context；清 `c_entry_fp`；`jmp kPendingHandlerEntrypoint`。`InterpreterEnterAtBytecode` 会重建一个合法的 return address（用 `interpreter_entry_return_pc_offset`）后再 `jmp` 到 trampoline 的那条 `call` 之后，于是解释器就在新 offset 上继续 dispatch。

捕获侧：`v8::TryCatch::TryCatch` 构造时把自己挂进 isolate 的 handler 链表（`RegisterTryCatchHandler`，`next_` 指向旧 handler），`HasCaught()` 判的是 `exception_ != the_hole`。析构时若 `rethrow()`（或 termination 且必须外传），会恢复 message 并把异常重新 `Throw` 出去；否则 `Reset()`。

**关键锚点**

- `Isolate::Throw` @ [src/execution/isolate.cc:2776](../../../v8/src/execution/isolate.cc#L2776)
- `Isolate::ThrowAt` @ [src/execution/isolate.cc:2577](../../../v8/src/execution/isolate.cc#L2577)
- `set_exception` @ [src/execution/isolate.cc:2881](../../../v8/src/execution/isolate.cc#L2881)
- `PropagateExceptionToExternalTryCatch` @ [src/execution/isolate.cc:5469](../../../v8/src/execution/isolate.cc#L5469)
- `TopExceptionHandlerType` @ [src/execution/isolate.cc:3828](../../../v8/src/execution/isolate.cc#L3828)
- `Isolate::TerminateExecution` @ [src/execution/isolate.cc:2602](../../../v8/src/execution/isolate.cc#L2602)
- `Isolate::StackOverflow` @ [src/execution/isolate.cc:2508](../../../v8/src/execution/isolate.cc#L2508)
- `Isolate::clear_internal_exception` @ [src/execution/isolate-inl.h:106](../../../v8/src/execution/isolate-inl.h#L106)
- `Isolate::exception` @ [src/execution/isolate-inl.h:95](../../../v8/src/execution/isolate-inl.h#L95)
- `Runtime_UnwindAndFindExceptionHandler` @ [src/runtime/runtime-internal.cc:257](../../../v8/src/runtime/runtime-internal.cc#L257)
- `Isolate::UnwindAndFindHandler` @ [src/execution/isolate.cc:2913](../../../v8/src/execution/isolate.cc#L2913)
- `HandlerTable::LookupHandlerIndexForRange` @ [src/codegen/handler-table.cc:188](../../../v8/src/codegen/handler-table.cc#L188)
- `HandlerTable::MarkHandlerUsed` @ [src/codegen/handler-table.cc:109](../../../v8/src/codegen/handler-table.cc#L109)
- `HandlerTable::kNoHandlerFound` @ [src/codegen/handler-table.h:109](../../../v8/src/codegen/handler-table.h#L109)
- `HandlerTable::kLazyDeopt` @ [src/codegen/handler-table.h:154](../../../v8/src/codegen/handler-table.h#L154)
- `HandlerTable::CatchPrediction` @ [src/codegen/handler-table.h:42](../../../v8/src/codegen/handler-table.h#L42)
- `UnoptimizedJSFrame::LookupExceptionHandlerInTable` @ [src/execution/frames.cc:3600](../../../v8/src/execution/frames.cc#L3600)
- `OptimizedJSFrame::LookupExceptionHandlerInTable` @ [src/execution/frames.cc:3465](../../../v8/src/execution/frames.cc#L3465)
- `Generate_CEntry` @ [src/builtins/x64/builtins-x64.cc:5017](../../../v8/src/builtins/x64/builtins-x64.cc#L5017)
- `kPendingHandlerEntrypoint` @ [src/builtins/x64/builtins-x64.cc:5237](../../../v8/src/builtins/x64/builtins-x64.cc#L5237)
- `v8::TryCatch::TryCatch` @ [src/api/api.cc:3007](../../../v8/src/api/api.cc#L3007)
- `v8::TryCatch::~TryCatch` @ [src/api/api.cc:3043](../../../v8/src/api/api.cc#L3043)
- `Isolate::RegisterTryCatchHandler` @ [src/execution/isolate.cc:728](../../../v8/src/execution/isolate.cc#L728)
- `Runtime_Throw` @ [src/runtime/runtime-internal.cc:62](../../../v8/src/runtime/runtime-internal.cc#L62)
- `Runtime_ReThrow` @ [src/runtime/runtime-internal.cc:68](../../../v8/src/runtime/runtime-internal.cc#L68)
- `BytecodeGenerator::BuildTryCatch` @ [src/interpreter/bytecode-generator.cc:3019](../../../v8/src/interpreter/bytecode-generator.cc#L3019)
- `BytecodeGenerator::VisitTryCatchStatement` @ [src/interpreter/bytecode-generator.cc:3635](../../../v8/src/interpreter/bytecode-generator.cc#L3635)
- `BytecodeArrayBuilder::MarkTryBegin` @ [src/interpreter/bytecode-array-builder.cc:1322](../../../v8/src/interpreter/bytecode-array-builder.cc#L1322)
- `TryCatchBuilder::EndTry` @ [src/interpreter/control-flow-builders.cc:163](../../../v8/src/interpreter/control-flow-builders.cc#L163)
- `RETURN_FAILURE_IF_EXCEPTION` @ [src/execution/isolate.h:209](../../../v8/src/execution/isolate.h#L209)

**为什么这么设计（为什么要有「pending exception + 返回 sentinel」这套约定）**

- **一处在存、多处只读**：`UnwindAndFindHandler` 的 `FoundHandler` 里注释就是契约原文：「the exception is stored in one place (no duplication)」，「within generated-code land, that one place is the return register」，「If/when we unwind back into C++ ... the returned exception will be sent back to isolate->set_exception(...)」。意思是：在生成代码之间传播时异常**只走返回值**（sentinel），`ThreadLocalTop::exception_` 在 unwinding 期间会被清掉；只有在帧间穿越（回到 C++ 或 JSEntry）时才重新落回 isolate。这样避免「同一个异常既在寄存器又在 isolate 里」导致的两处状态不一致。
- **sentinel 让每个 runtime 函数不必各自设计「失败返回值」**：任何 `RUNTIME_FUNCTION` 出错只需 `return ReadOnlyRoots(isolate).exception()`，CEntry 一处识别。这就是 `RETURN_FAILURE_IF_EXCEPTION` 宏族的存在理由——它把「有异常就返回 sentinel」做成一个统一出口。
- **`HandlerTable` 是零成本 try 的前提**：进入/离开 try 块**不发任何指令**（`MarkTryBegin` / `MarkTryEnd` 只写编译期的 `HandlerTableBuilder`），只有抛异常时才查表。代价是每次 throw 都要走一遍 `StackFrameIterator`——用「慢的异常路径」换「快的正常路径」。
- **`MarkHandlerUsed` 是给优化器的反馈**：`HandlerTable` 的 handler bitfield 里有一位 `HandlerWasUsed`，`LookupHandlerIndexForRange` 命中时就置位。优化器看到「这个 catch 从没被执行过」就可以用 `kLazyDeopt` 代替编译 catch 代码，抛出时再 deopt 回来——这是「异常也用反馈」的具体落点。
- **`PatchBytecodeOffset` 而不是重建帧**：解释器帧里 `bytecode_offset` 是权威的执行位置，改一个 Smi 就能让执行流跳到 catch 落地点，比拆帧重建便宜得多；`InterpreterEnterAtBytecode` 这个 builtin 存在的唯一目的就是「从当前帧的 offset 重新开始 dispatch」，不压新帧。
- **why `ThrowAt` 与 `Throw` 分开**：源码位置（start/end pos + script）是 `SyntaxError`/`ReferenceError` 这类错误的必要信息，但 `Throw` 的热路径（`throw new Error()`）不该为它付代价；`ThrowAt` 先把位置写成对象上的 symbol 属性，再复用同一条 `Throw`。

**常见误解**

「`Isolate::Throw` 会自己遍历栈找到 handler」。不会：`Throw` 只负责**落状态 + 通知 debugger + 传播到外部 TryCatch**，然后返回 sentinel；遍历栈是 `UnwindAndFindHandler`，而且是由 **CEntry** 在收到 sentinel 之后发起的（`CallCFunction(Runtime::kUnwindAndFindExceptionHandler)`）。第二个误解是「`v8::TryCatch` 会捕获异常并清空 isolate 的异常槽」：它在构造时只是挂链表，`HasCaught` 读的是自己 `exception_`（由 `PropagateExceptionToExternalTryCatch` 写入）；isolate 侧的 `exception_` 要等析构 `Reset()` 或 `clear_internal_exception()` 才清。第三个误解是「termination exception 也能被 JS catch」：`is_catchable_by_javascript` 对它返回 false，`UnwindAndFindHandler` 里 `if (!catchable_by_js) break;` 会跳过所有 JS handler，一路退到 ENTRY 帧。

### 3.8 阶段八：`try/catch` 的编译期形状，以及与 `docs/runtime/exception-handling.md` 的逐条对照

**做什么**

`VisitTryCatchStatement` 先算 `stmt->GetCatchPrediction(outer)` 存进 generator 状态，然后 `BuildTryCatch(try_body, catch_body, prediction, stmt)`。`BuildTryCatch` 做四件事：

1. 用 `TryCatchBuilder` 包住整段；
2. **为 context 单独开一个寄存器**：`Register context = register_allocator()->NewRegister(); builder()->MoveRegister(Register::current_context(), context);`——注释说明这是为了「handler 被栈展开机制进入时能恢复 context」；
3. `try_control_builder.BeginTry(context)` → `MarkTryBegin(handler_id, context)`：**先 `register_optimizer_->Flush()`**（保证 catch 能读到的寄存器都已材料化），再 `BindTryRegionStart` + `SetContextRegister`；
4. `EndTry(emit_catch)`：`MarkTryEnd` → 若真要 catch 就 `Jump(&exit_)` + `MarkHandler(handler_id, prediction)`（`BindHandlerTarget` 把 handler 落地点的 bytecode offset 写进 handler table），否则 `DropHandlerEntry`（整条 try 没有任何可能抛异常的字节码时，连表项都删掉）。catch body 的入口处会把异常 accumulator 存进 catch 的 context（`BuildNewLocalCatchContext` + `StoreAccumulatorInRegister(context)`），需要时 `LoadTheHole().SetPendingMessage()` 清 message。

`emit_catch` 的判据是 `throw_tracker.HasEmittedThrowingBytecode() || block_coverage_builder_ != nullptr`——`ThrowTrackingScope` 记的是「本 builder 发过几条可能抛的字节码」（`potentially_throwing_bytecode_count_`）。这是编译期的保守近似：没有任何可抛字节码的 `try` 不建表项。

**与 `docs/runtime/exception-handling.md` 的逐条对照**（**不一致时以 src/ 为准**）

- 文档说 isolate 有 `pending_exception()` 与 `scheduled_exception()` 两个槽位。**实测：`src/` 全树 grep 无这两个标识符**，只有 `ThreadLocalTop::exception_`（[`src/execution/thread-local-top.h:149`](../../../v8/src/execution/thread-local-top.h#L149)）与 `Isolate::exception()` / `set_exception` / `clear_internal_exception` / `has_exception`。判定：**符号不存在**。历史上曾有过这套双槽（`git log -S scheduled_exception` 命中 `12203e0c46b [exceptions] Unify pending and scheduled exceptions`，2023-12-01），现在已统一。
- 文档说 `Isolate::FindHandler` 遍历栈。**实测：不存在 `Isolate::FindHandler`**；遍历栈的是 `Isolate::UnwindAndFindHandler`（[`src/execution/isolate.cc:2913`](../../../v8/src/execution/isolate.cc#L2913)），入口 runtime 是 `Runtime_UnwindAndFindExceptionHandler`。[`src/execution/thread-local-top.h:151`](../../../v8/src/execution/thread-local-top.h#L151) 的注释里还留着旧名「Communication channel between Isolate::FindHandler and the CEntry」，属陈旧注释。判定：**函数名错误**。
- 文档说 `Isolate::PromoteScheduledException()` / `Isolate::OptionalRescheduleException()` 在 C++/JS 边界做转换。**实测：两者都不存在**。判定：**符号不存在**。
- 文档说 interpreted 帧用 `BytecodeArray::LookupRange(bytecode_offset)`。**实测：`BytecodeArray` 没有 `LookupRange` / `LookupHandler`**；实际是 `UnoptimizedJSFrame::LookupExceptionHandlerInTable`（[`src/execution/frames.cc:3600`](../../../v8/src/execution/frames.cc#L3600)）内部构造 `HandlerTable` 后调 `HandlerTable::LookupHandlerIndexForRange`（[`src/codegen/handler-table.cc:188`](../../../v8/src/codegen/handler-table.cc#L188)）。表存在 `BytecodeArray::handler_table`（`raw_handler_table`）这个 `TrustedByteArray` 字段里。判定：**API 名与调用层级都错**。
- 文档说 Sparkplug 帧「用 baseline `BytecodeOffsetTable` 把 PC 翻成 bytecode offset」。**实测：没有名为 `BytecodeOffsetTable` 的类型**；实际是 `BaselineFrame::GetPCForBytecodeOffset`（[`src/execution/frames.cc:3725`](../../../v8/src/execution/frames.cc#L3725)）与 `Code::GetBaselinePCForNextExecutedBytecode`（[`src/objects/code-inl.h:404`](../../../v8/src/objects/code-inl.h#L404)）。判定：**类型名错误**（流程方向是对的）。
- 文档说 `HandlerTable` 的 range 表 4 个 int32、return 表 2 个 int32、`kLazyDeopt = HandlerOffsetField::kMax`、`kNoHandlerFound = -1`、handler bitfield 的 3/1/28 位划分。**实测一致**：`kRangeEntrySize = 4`、`kReturnEntrySize = 2`（`src/codegen/handler-table.h`），`HandlerPredictionField`(0,3) / `HandlerWasUsedField`(next,1) / `HandlerOffsetField`(next,28)，`kLazyDeopt` 与 `kNoHandlerFound` 常量都在。判定：**一致**。
- 文档说 `finally` 用「token 寄存器 + result/message 寄存器」的统一落地跳转。**实测方向一致**：`BuildTryFinally` 的 lambda 形参就是 `(body_continuation_token, body_continuation_result, message)`（`VisitTryFinallyStatement` 里的调用点可见）。本文未展开 finally 的完整 token 序列。判定：**一致但本文不展开**。

**关键锚点**（同 3.7，另加）

- `BytecodeGenerator::VisitTryFinallyStatement` @ [src/interpreter/bytecode-generator.cc:3670](../../../v8/src/interpreter/bytecode-generator.cc#L3670)
- `HandlerTable` @ [src/codegen/handler-table.h:55](../../../v8/src/codegen/handler-table.h#L55)
- `BaselineFrame::GetPCForBytecodeOffset` @ [src/execution/frames.cc:3725](../../../v8/src/execution/frames.cc#L3725)

**为什么这么设计**

- **catch 的 context 单独占一个寄存器，是为了「栈展开时能恢复 context」**：注释原文是「Preserve the context in a dedicated register, so that it can be restored when the handler is entered by the stack-unwinding machinery」。`MarkTryBegin` 把这个寄存器号写进 `HandlerTable` 的 `range_data` 列，`UnwindAndFindHandler` 里 `GetRangeData(index)` 读出来就是它，然后 `js_frame->ReadInterpreterRegister(context_reg)` 取出 Context 写回 `pending_handler_context_`。
- **`emit_catch` 依赖 `ThrowTrackingScope`，是编译期保守近似**：`potentially_throwing_bytecode_count_` 由 `BytecodeArrayBuilder` 在发可能抛的字节码时自增；没有可抛字节码的 `try` 连表项都不建（`DropHandlerEntry`），省一个 4×int32 表项也省一次永远不命中的查找。
- **`MarkTryBegin` 前强制 `Flush`**：等价集合里的值可能在 catch 里被读（catch 的字节码是同一函数的另一段），如果还停在「未材料化」状态，handler 读到的寄存器会是旧值。这是 register optimizer 与异常语义唯一的耦合点。
- **`MarkHandler` 把 handler 落地点写成 bytecode offset 而不是机器地址**：Ignition 与 Sparkplug 共用同一张 range 表，Sparkplug 需要再用 `GetPCForBytecodeOffset` 翻译成机器 PC；如果表里存机器地址，两者就得各存一份。

**常见误解**

**常见误解**

「`try` 块进出会发射指令」。不会：`MarkTryBegin` / `MarkTryEnd` 只改编译期的 `HandlerTableBuilder` 与（为安全）触发一次 `Flush`；运行期零开销。第二个误解是「`HandlerTable` 只给异常路径用」：range 表里的 `HandlerWasUsed` 位与 `CatchPrediction` 同时服务 debugger（「Pause on uncaught exceptions」）与优化器（`kLazyDeopt`）。

### 3.9 阶段九：microtask 在什么时机 drain，与 `Execution::Call` 的边界

**做什么**

`Execution::Call` **不 drain microtask**。边界条件是「调用深度归零」：API 入口（`src/api/api-inl.h` 的 `CallDepthScope` 析构）在 `CallDepthIsZero()` 时取当前 `native_context()->microtask_queue()` 并调 `Isolate::FireCallCompletedCallback`。后者再判一次 `if (!thread_local_top()->CallDepthIsZero()) return;`，然后进 `FireCallCompletedCallbackInternal`，其中：

```
bool perform_checkpoint =
    microtask_queue &&
    microtask_queue->microtasks_policy() == v8::MicrotasksPolicy::kAuto &&
    !is_execution_terminating();
if (perform_checkpoint) microtask_queue->PerformCheckpoint(isolate);
```

`PerformCheckpoint`（`microtask-queue.h` 内联）先 `ShouldPerformCheckpoint`：`!IsRunningMicrotasks() && !GetMicrotasksScopeDepth() && !HasMicrotasksSuppressions() && isolate->is_javascript_execution_allowed()`。通过后进 `PerformCheckpointInternal`，它有一条快路径：`size()==0 && microtasks_completed_callbacks_.empty() && weak_refs_keep_during_job()==undefined` 就直接 return（注释说 checkpoint 在退出脚本/微任务作用域时非常频繁，不该为无事可做付 setup 成本）。需要真跑时，若策略是 `kScoped` 就先压一个 `MicrotasksScope(kDoNotRunMicrotasks)` 防止重入，然后 `RunMicrotasks(isolate)`，最后 `isolate->ClearKeptObjects()`。

`RunMicrotasks` 用 `SetIsRunningMicrotasks` 置位（RAII 清除），`SuppressMicrotaskExecutionScope` 抑制重入，`HandleScopeImplementer::EnteredContextRewindScope` 保证 context 栈回卷，然后 `Execution::TryRunMicrotasks(isolate, this)`。`TryRunMicrotasks` 走的是 `InvokeWithTryCatch` + `InvokeParams::SetUpForRunMicrotasks`，即 execution_target = `kRunMicrotasks`，`JSEntry` 返回 `JSRunMicrotasksEntry`，最终到 `Builtins::Generate_RunMicrotasksTrampoline` → `Builtins::RunMicrotasks`。也就是说 **microtask 是通过一个专门的 entry builtin 在 JS 栈上跑的**，和 `Execution::Call` 走的是同一套 `Invoke` 骨架但不同 target。

**关键锚点**

- `Execution::Call` @ [src/execution/execution.cc:587](../../../v8/src/execution/execution.cc#L587)
- `Execution::TryRunMicrotasks` @ [src/execution/execution.cc:667](../../../v8/src/execution/execution.cc#L667)
- `JSEntry` @ [src/execution/execution.cc:175](../../../v8/src/execution/execution.cc#L175)
- `Builtins::Generate_RunMicrotasksTrampoline` @ [src/builtins/x64/builtins-x64.cc:771](../../../v8/src/builtins/x64/builtins-x64.cc#L771)
- `CallDepthScope` @ [src/api/api-inl.h:155](../../../v8/src/api/api-inl.h#L155)
- `Isolate::FireCallCompletedCallback` @ [src/execution/isolate.h:1869](../../../v8/src/execution/isolate.h#L1869)
- `Isolate::FireCallCompletedCallbackInternal` @ [src/execution/isolate.cc:7161](../../../v8/src/execution/isolate.cc#L7161)
- `MicrotaskQueue::PerformCheckpoint` @ [src/execution/microtask-queue.h:56](../../../v8/src/execution/microtask-queue.h#L56)
- `MicrotaskQueue::ShouldPerformCheckpoint` @ [src/execution/microtask-queue.cc:135](../../../v8/src/execution/microtask-queue.cc#L135)
- `MicrotaskQueue::PerformCheckpointInternal` @ [src/execution/microtask-queue.cc:142](../../../v8/src/execution/microtask-queue.cc#L142)
- `MicrotaskQueue::RunMicrotasks` @ [src/execution/microtask-queue.cc:234](../../../v8/src/execution/microtask-queue.cc#L234)
- `MicrotasksScope::PerformCheckpoint` @ [src/api/api.cc:11309](../../../v8/src/api/api.cc#L11309)

**为什么这么设计**

- **判据是「调用深度归零」而不是「每次 call 返回」**：如果把 drain 挂在 `Execution::Call` 上，任何嵌套的 `Execution::Call` 返回都会 drain，microtask 就会在 JS 语义不允许的位置穿插执行。用 `CallDepthIsZero()` 把 drain 严格限制在「V8 已完全交还控制权给 embedder」的瞬间，等价于规范里的「执行上下文栈清空」。
- **`kScoped` 策略要手工压一个 scope**：`PerformCheckpointInternal` 里 `microtasks_scope.emplace(..., kDoNotRunMicrotasks)` 的注释说得很直白——接下来跑的 microtask 可能回调 embedder 再回调 V8，如果没有 scope，`CallDepthScope` 的检查会失败。
- **`ShouldPerformCheckpoint` 里四个否定条件**本质是「防重入 + 防越权」：正在跑 microtask（重入）、还有 `MicrotasksScope` 未退出（scoped 策略下不该由 checkpoint 抢跑）、被 suppress（embedder 显式禁止）、JS 执行被禁止（如 `DisallowJavascriptExecutionScope` 内）。
- **快路径先判 size==0**：`PerformCheckpoint` 的调用点极其频繁（每次退出脚本作用域），空队列时构造 `MicrotasksScope` 与进 `RunMicrotasks` 的成本都不该付。

**常见误解**

「`await` 之后 microtask 是 `Execution::Call` 里 drain 的」。不是：`Execution::Call` 只管同步调用与异常，drain 的唯一判据是 API 边界上的调用深度归零。第二个误解是「microtask 在 C++ 循环里跑」：它通过 `JSRunMicrotasksEntry` 进 JS 栈，每个 microtask 都是一次完整的 JS 调用（`CallableTask` / `PromiseReactionJobTask` / `AsyncResumeTask`），因此可以被异常、termination、profiler 正常观测。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `SharedFunctionInfo` | [`src/objects/shared-function-info.h:269`](../../../v8/src/objects/shared-function-info.h#L269) | 闭包共享的静态函数信息，function data 是联合槽 |
| 2 | `UncompiledData` | [`src/objects/shared-function-info.h:142`](../../../v8/src/objects/shared-function-info.h#L142) | 未编译函数的 trusted data 载荷 |
| 3 | `SharedFunctionInfo::GetCode` | [`src/objects/shared-function-info.cc:83`](../../../v8/src/objects/shared-function-info.cc#L83) | 类型分派：BytecodeArray→trampoline / UncompiledData→CompileLazy |
| 4 | `SharedFunctionInfo::is_compiled` | [`src/objects/shared-function-info-inl.h:863`](../../../v8/src/objects/shared-function-info-inl.h#L863) | 「已编译」是 data 槽的推论，不是独立字段 |
| 5 | `SharedFunctionInfo::CreateAndSetUncompiledData` | [`src/objects/shared-function-info.cc:642`](../../../v8/src/objects/shared-function-info.cc#L642) | 把 PreparseData 包成 UncompiledData 挂上 SFI |
| 6 | `SharedFunctionInfo::set_uncompiled_data` | [`src/objects/shared-function-info-inl.h:1198`](../../../v8/src/objects/shared-function-info-inl.h#L1198) | 写 trusted 槽并清 untrusted 槽 |
| 7 | `SharedFunctionInfo::set_bytecode_array` | [`src/objects/shared-function-info-inl.h:1038`](../../../v8/src/objects/shared-function-info-inl.h#L1038) | 字节码落地 SFI 的唯一写口 |
| 8 | `SharedFunctionInfo::HasUncompiledData` | [`src/objects/shared-function-info-inl.h:1187`](../../../v8/src/objects/shared-function-info-inl.h#L1187) | 判 trusted data 是否为 UncompiledData |
| 9 | `FactoryBase<Impl>::NewSharedFunctionInfoForLiteral` | [`src/heap/factory-base.cc:412`](../../../v8/src/heap/factory-base.cc#L412) | 建 SFI 时 function data 初值是 kCompileLazy |
| 10 | `SharedFunctionInfo::InitFromFunctionLiteral` | [`src/objects/shared-function-info.cc:567`](../../../v8/src/objects/shared-function-info.cc#L567) | 形参个数/语法标志/ScopeInfo 的写入点 |
| 11 | `TF_BUILTIN(CompileLazy` | [`src/builtins/js-trampoline-assembler.cc:57`](../../../v8/src/builtins/js-trampoline-assembler.cc#L57) | 未编译函数的入口 builtin，先判再编 |
| 12 | `CodeStubAssembler::GetSharedFunctionInfoCode` | [`src/codegen/code-stub-assembler.cc:20260`](../../../v8/src/codegen/code-stub-assembler.cc#L20260) | CompileLazy 里的类型分派（与 SFI::GetCode 同源） |
| 13 | `Runtime_CompileLazy` | [`src/runtime/runtime-compiler.cc:228`](../../../v8/src/runtime/runtime-compiler.cc#L228) | 真正触发 Compiler::Compile 的 runtime 函数 |
| 14 | `Compiler::Compile` | [`src/codegen/compiler.cc:3245`](../../../v8/src/codegen/compiler.cc#L3245) | 单函数宽编译入口（parse → 作业 → finalize） |
| 15 | `ExecuteSingleUnoptimizedCompilationJob` | [`src/codegen/compiler.cc:790`](../../../v8/src/codegen/compiler.cc#L790) | 建 InterpreterCompilationJob 并 ExecuteJob |
| 16 | `IterativelyExecuteAndFinalizeUnoptimizedCompilationJobs` | [`src/codegen/compiler.cc:809`](../../../v8/src/codegen/compiler.cc#L809) | 显式栈驱动外层+内层 eager literal |
| 17 | `FinalizeSingleUnoptimizedCompilationJob` | [`src/codegen/compiler.cc:759`](../../../v8/src/codegen/compiler.cc#L759) | FinalizeJob 成功后安装字节码 |
| 18 | `InstallUnoptimizedCode` | [`src/codegen/compiler.cc:702`](../../../v8/src/codegen/compiler.cc#L702) | FeedbackMetadata + BytecodeArray 双写 |
| 19 | `Interpreter::NewCompilationJob` | [`src/interpreter/interpreter.cc:298`](../../../v8/src/interpreter/interpreter.cc#L298) | 解释器侧作业工厂 |
| 20 | `BytecodeGenerator::GenerateBytecode` | [`src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788) | 本文入口：AST → 字节码（Zone 内） |
| 21 | `BytecodeGenerator::GenerateBytecodeBody` | [`src/interpreter/bytecode-generator.cc:1842`](../../../v8/src/interpreter/bytecode-generator.cc#L1842) | 按 function kind 分派的 body 生成 |
| 22 | `BytecodeGenerator::GenerateBodyPrologue` | [`src/interpreter/bytecode-generator.cc:1869`](../../../v8/src/interpreter/bytecode-generator.cc#L1869) | arguments / rest / new.target / 声明 |
| 23 | `BytecodeGenerator::GenerateBodyStatements` | [`src/interpreter/bytecode-generator.cc:2111`](../../../v8/src/interpreter/bytecode-generator.cc#L2111) | 语句序列 + 隐式 return |
| 24 | `BytecodeGenerator::AllocateTopLevelRegisters` | [`src/interpreter/bytecode-generator.cc:2143`](../../../v8/src/interpreter/bytecode-generator.cc#L2143) | incoming generator/new.target 寄存器预留 |
| 25 | `BytecodeGenerator::BuildInitializationBlockForParametersIfExist` | [`src/interpreter/bytecode-generator.cc:2035`](../../../v8/src/interpreter/bytecode-generator.cc#L2035) | 形参初始化块先于 body 语句 |
| 26 | `BytecodeGenerator::FinalizeBytecode` | [`src/interpreter/bytecode-generator.cc:1593`](../../../v8/src/interpreter/bytecode-generator.cc#L1593) | 堆上常量 + ToBytecodeArray（必须主线程） |
| 27 | `InterpreterCompilationJob::ExecuteJobImpl` | [`src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172) | 本文出口：ParkIfOnBackgroundAndExecute 包住生成 |
| 28 | `InterpreterCompilationJob::DoFinalizeJobImpl` | [`src/interpreter/interpreter.cc:256`](../../../v8/src/interpreter/interpreter.cc#L256) | 分配 BytecodeArray + source position table |
| 29 | `BytecodeArrayBuilder` | [`src/interpreter/bytecode-array-builder.h:39`](../../../v8/src/interpreter/bytecode-array-builder.h#L39) | 语义发射层，持有四个子组件 |
| 30 | `BytecodeArrayBuilder::ToBytecodeArray` | [`src/interpreter/bytecode-array-builder.cc:92`](../../../v8/src/interpreter/bytecode-array-builder.cc#L92) | Flush optimizer 后取 register_count 再交给 writer |
| 31 | `BytecodeRegisterAllocator::NewRegister` | [`src/interpreter/bytecode-register-allocator.h:37`](../../../v8/src/interpreter/bytecode-register-allocator.h#L37) | 临时寄存器 bump 分配 |
| 32 | `BytecodeRegisterOptimizer` | [`src/interpreter/bytecode-register-optimizer.h:24`](../../../v8/src/interpreter/bytecode-register-optimizer.h#L24) | 等价集合，延迟材料化 Ldar/Star/Mov |
| 33 | `BytecodeRegisterOptimizer::Flush` | [`src/interpreter/bytecode-register-optimizer.cc:352`](../../../v8/src/interpreter/bytecode-register-optimizer.cc#L352) | 基本块边界处全部材料化并拆等价集 |
| 34 | `BytecodeRegisterOptimizer::GetInputRegister` | [`src/interpreter/bytecode-register-optimizer.cc:513`](../../../v8/src/interpreter/bytecode-register-optimizer.cc#L513) | 读操作数时改写到已材料化的等价寄存器 |
| 35 | `BytecodeRegisterOptimizer::PrepareForBytecode` | [`src/interpreter/bytecode-register-optimizer.h:75`](../../../v8/src/interpreter/bytecode-register-optimizer.h#L75) | jump/switch/generator 前强制 Flush |
| 36 | `BytecodeArrayWriter` | [`src/interpreter/bytecode-array-writer.h:34`](../../../v8/src/interpreter/bytecode-array-writer.h#L34) | 字节级编码层 |
| 37 | `BytecodeArrayWriter::ToBytecodeArray` | [`src/interpreter/bytecode-array-writer.cc:46`](../../../v8/src/interpreter/bytecode-array-writer.cc#L46) | NewBytecodeArray + frame_size 计算 |
| 38 | `BytecodeVerifier::Verify` | [`src/interpreter/bytecode-array-writer.cc:59`](../../../v8/src/interpreter/bytecode-array-writer.cc#L59) | 发布前校验（trusted space 安全前提） |
| 39 | `HandlerTableBuilder::ToHandlerTable` | [`src/interpreter/handler-table-builder.cc:20`](../../../v8/src/interpreter/handler-table-builder.cc#L20) | try 区间/handler offset 编成 TrustedByteArray |
| 40 | `BytecodeArray` | [`src/objects/bytecode-array.h:26`](../../../v8/src/objects/bytecode-array.h#L26) | 解释器字节码对象（ExposedTrustedObject） |
| 41 | `BytecodeArray::register_count` | [`src/objects/bytecode-array.h:88`](../../../v8/src/objects/bytecode-array.h#L88) | 由 frame_size 反推的寄存器个数 |
| 42 | `BytecodeGenerator::VisitReturnStatement` | [`src/interpreter/bytecode-generator.cc:2652`](../../../v8/src/interpreter/bytecode-generator.cc#L2652) | 字节码例子的第 3 跳 |
| 43 | `BytecodeGenerator::VisitVariableProxy` | [`src/interpreter/bytecode-generator.cc:4951`](../../../v8/src/interpreter/bytecode-generator.cc#L4951) | 变量读的 AST 入口 |
| 44 | `BytecodeGenerator::BuildVariableLoad` | [`src/interpreter/bytecode-generator.cc:4979`](../../../v8/src/interpreter/bytecode-generator.cc#L4979) | PARAMETER 分支发 Ldar |
| 45 | `BytecodeGenerator::VisitArithmeticExpression` | [`src/interpreter/bytecode-generator.cc:8385`](../../../v8/src/interpreter/bytecode-generator.cc#L8385) | Smi 字面量特化分支 |
| 46 | `BinaryOperation::IsSmiLiteralOperation` | [`src/ast/ast.cc:1018`](../../../v8/src/ast/ast.cc#L1018) | Add 不满足交换律特化的判据来源 |
| 47 | `BytecodeArrayBuilder::LoadAccumulatorWithRegister` | [`src/interpreter/bytecode-array-builder.cc:748`](../../../v8/src/interpreter/bytecode-array-builder.cc#L748) | 经 optimizer 的 DoLdar，可被消除 |
| 48 | `BytecodeArrayBuilder::BinaryOperationSmiLiteral` | [`src/interpreter/bytecode-array-builder.cc:481`](../../../v8/src/interpreter/bytecode-array-builder.cc#L481) | kAdd + Smi → OutputAddSmi |
| 49 | `BytecodeArrayBuilder::LoadLiteral` | [`src/interpreter/bytecode-array-builder.cc:666`](../../../v8/src/interpreter/bytecode-array-builder.cc#L666) | 0 → LdaZero，否则 LdaSmi |
| 50 | `BytecodeArrayBuilder::Return` | [`src/interpreter/bytecode-array-builder.cc:1507`](../../../v8/src/interpreter/bytecode-array-builder.cc#L1507) | OutputReturn |
| 51 | `BytecodeArrayBuilder::Parameter` | [`src/interpreter/bytecode-array-builder.cc:75`](../../../v8/src/interpreter/bytecode-array-builder.cc#L75) | 形参 index 偏移 1（receiver 占 0） |
| 52 | `AddSmi` | [`src/interpreter/bytecodes.h:249`](../../../v8/src/interpreter/bytecodes.h#L249) | kImm + kEmbeddedFeedback |
| 53 | `Ldar` | [`src/interpreter/bytecodes.h:87`](../../../v8/src/interpreter/bytecodes.h#L87) | kReg 输入，写 accumulator |
| 54 | `Return` | [`src/interpreter/bytecodes.h:487`](../../../v8/src/interpreter/bytecodes.h#L487) | 读 accumulator |
| 55 | `IGNITION_HANDLER(AddSmi` | [`src/interpreter/interpreter-generator.cc:1135`](../../../v8/src/interpreter/interpreter-generator.cc#L1135) | rhs_known_smi 快路径 |
| 56 | `BinaryOpSmiWithEmbeddedFeedback` | [`src/interpreter/interpreter-generator.cc:1031`](../../../v8/src/interpreter/interpreter-generator.cc#L1031) | 立即数参与二元运算的公共实现 |
| 57 | `Builtins::Generate_InterpreterEntryTrampoline` | [`src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208) | 解释器入口（x64） |
| 58 | `GetSharedFunctionInfoBytecodeOrBaseline` | [`src/builtins/x64/builtins-x64.cc:792`](../../../v8/src/builtins/x64/builtins-x64.cc#L792) | trusted data 三出口（bytecode/baseline/compile_lazy） |
| 59 | `kCompileLazy` | [`src/builtins/x64/builtins-x64.cc:1459`](../../../v8/src/builtins/x64/builtins-x64.cc#L1459) | trampoline 兜底：TailCallBuiltin(kCompileLazy) |
| 60 | `SetInterpreterEntryReturnPCOffset` | [`src/builtins/x64/builtins-x64.cc:1383`](../../../v8/src/builtins/x64/builtins-x64.cc#L1383) | 记录 call handler 的位置（profiling/CET 依赖） |
| 61 | `LeaveInterpreterFrame` | [`src/builtins/x64/builtins-x64.cc:1058`](../../../v8/src/builtins/x64/builtins-x64.cc#L1058) | Return 字节码之后的拆帧 |
| 62 | `Runtime_BytecodeBudgetInterrupt_Ignition` | [`src/runtime/runtime-internal.cc:482`](../../../v8/src/runtime/runtime-internal.cc#L482) | 入口/interrupt 处触发分层 |
| 63 | `BytecodeBudgetInterrupt` | [`src/runtime/runtime-internal.cc:461`](../../../v8/src/runtime/runtime-internal.cc#L461) | 预算耗尽的公共实现（含 OnInterruptTick） |
| 64 | `TieringManager::OnInterruptTick` | [`src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602) | 分层判定入口（handoff 目标） |
| 65 | `kInterpreterAccumulatorRegister` | [`src/codegen/x64/register-x64.h:445`](../../../v8/src/codegen/x64/register-x64.h#L445) | x64 上 accumulator 常驻 rax |
| 66 | `Interpreter::Initialize` | [`src/interpreter/interpreter.cc:334`](../../../v8/src/interpreter/interpreter.cc#L334) | 填 768 项 dispatch table + 记 trampoline 入口 |
| 67 | `Interpreter::GetBytecodeHandler` | [`src/interpreter/interpreter.cc:103`](../../../v8/src/interpreter/interpreter.cc#L103) | 返回 handler 的 Code（上层 API） |
| 68 | `Interpreter::SetBytecodeHandler` | [`src/interpreter/interpreter.cc:109`](../../../v8/src/interpreter/interpreter.cc#L109) | 写表唯一入口，落 instruction_start() |
| 69 | `Interpreter::GetDispatchTableIndex` | [`src/interpreter/interpreter.cc:114`](../../../v8/src/interpreter/interpreter.cc#L114) | bytecode + scale*256 |
| 70 | `BuiltinIndexFromBytecode` | [`src/interpreter/interpreter.cc:74`](../../../v8/src/interpreter/interpreter.cc#L74) | (bytecode,scale)→builtin 折叠，ShortStar 与 wide 映射 |
| 71 | `kIllegalHandler` | [`src/interpreter/interpreter.cc:351`](../../../v8/src/interpreter/interpreter.cc#L351) | 表初值，非法 opcode 报 sandbox violation |
| 72 | `Interpreter::ForEachBytecode` | [`src/interpreter/interpreter.cc:319`](../../../v8/src/interpreter/interpreter.cc#L319) | 三档 operand scale 全遍历 |
| 73 | `Interpreter::IsDispatchTableInitialized` | [`src/interpreter/interpreter.cc:376`](../../../v8/src/interpreter/interpreter.cc#L376) | 以 slot 0 非空做最终断言 |
| 74 | `BytecodeHandlerData` | [`src/interpreter/interpreter.h:38`](../../../v8/src/interpreter/interpreter.h#L38) | handler 编译期的元数据（bytecode/scale/隐式寄存器） |
| 75 | `ExternalReference::interpreter_dispatch_table_address` | [`src/codegen/external-reference.cc:324`](../../../v8/src/codegen/external-reference.cc#L324) | 汇编侧拿表基址的唯一途径 |
| 76 | `SetupIsolateDelegate::SetupBuiltinsInternal` | [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470) | 启动期编译所有 handler builtin |
| 77 | `CompileBytecodeHandler` | [`src/builtins/setup-builtins-internal.cc:372`](../../../v8/src/builtins/setup-builtins-internal.cc#L372) | CSA 版 handler 编译作业 |
| 78 | `GenerateBytecodeHandler` | [`src/interpreter/interpreter-generator.cc:3674`](../../../v8/src/interpreter/interpreter-generator.cc#L3674) | 由 bytecode+scale 生成 handler 代码 |
| 79 | `Bytecodes::BytecodeHasHandler` | [`src/interpreter/bytecodes.cc:335`](../../../v8/src/interpreter/bytecodes.cc#L335) | 哪些 (bytecode,scale) 真有 handler |
| 80 | `InterpreterAssembler::Dispatch` | [`src/interpreter/interpreter-assembler.cc:1398`](../../../v8/src/interpreter/interpreter-assembler.cc#L1398) | Advance + LoadBytecode + 可选 star lookahead |
| 81 | `InterpreterAssembler::DispatchToBytecode` | [`src/interpreter/interpreter-assembler.cc:1414`](../../../v8/src/interpreter/interpreter-assembler.cc#L1414) | 查表取 handler 入口并 tail-call |
| 82 | `InterpreterAssembler::DispatchWide` | [`src/interpreter/interpreter-assembler.cc:1429`](../../../v8/src/interpreter/interpreter-assembler.cc#L1429) | wide/quad 用 base_index+opcode 查表 |
| 83 | `Bytecodes::IsStarLookahead` | [`src/interpreter/bytecodes.cc:261`](../../../v8/src/interpreter/bytecodes.cc#L261) | 哪些字节码后面可能紧跟短 Star |
| 84 | `InterpreterAssembler::StarDispatchLookahead` | [`src/interpreter/interpreter-assembler.cc:1340`](../../../v8/src/interpreter/interpreter-assembler.cc#L1340) | 把 StarN 内联进当前 handler |
| 85 | `Generate_InterpreterEnterBytecode` | [`src/builtins/x64/builtins-x64.cc:1886`](../../../v8/src/builtins/x64/builtins-x64.cc#L1886) | 从帧上的 offset 重新开始 dispatch |
| 86 | `Builtins::Generate_InterpreterEnterAtBytecode` | [`src/builtins/x64/builtins-x64.cc:2028`](../../../v8/src/builtins/x64/builtins-x64.cc#L2028) | 异常落地/OSR 复用的入口 builtin |
| 87 | `Builtins::Generate_InterpreterEnterAtNextBytecode` | [`src/builtins/x64/builtins-x64.cc:1978`](../../../v8/src/builtins/x64/builtins-x64.cc#L1978) | 前进一条后重新进入（含 function-entry 特例） |
| 88 | `InterpretedFrame::PatchBytecodeOffset` | [`src/execution/frames.cc:3702`](../../../v8/src/execution/frames.cc#L3702) | 异常落地时改帧上的 offset |
| 89 | `IsInterpreterFramePc` | [`src/execution/frames.cc:478`](../../../v8/src/execution/frames.cc#L478) | 用三个 trampoline builtin 判 INTERPRETED |
| 90 | `ComputeBuiltinFrameType` | [`src/execution/frames.cc:894`](../../../v8/src/execution/frames.cc#L894) | baseline trampoline 帧仍归 INTERPRETED |
| 91 | `Execution::Call` | [`src/execution/execution.cc:587`](../../../v8/src/execution/execution.cc#L587) | 公共调用入口（不建帧） |
| 92 | `Invoke` | [`src/execution/execution.cc:309`](../../../v8/src/execution/execution.cc#L309) | API 快捷路径 + 三道执行闸 + JSEntry 调用 |
| 93 | `JSEntry` | [`src/execution/execution.cc:175`](../../../v8/src/execution/execution.cc#L175) | 按 target/construct 选 JSEntry/JSConstructEntry/JSRunMicrotasksEntry |
| 94 | `Builtins::Generate_JSEntry` | [`src/builtins/x64/builtins-x64.cc:620`](../../../v8/src/builtins/x64/builtins-x64.cc#L620) | C++ → JS 的入口 builtin（x64） |
| 95 | `Generate_JSEntryTrampolineHelper` | [`src/builtins/x64/builtins-x64.cc:634`](../../../v8/src/builtins/x64/builtins-x64.cc#L634) | 建 INTERNAL 帧、压实参与 receiver |
| 96 | `Builtins::Generate_Call` | [`src/builtins/x64/builtins-x64.cc:3221`](../../../v8/src/builtins/x64/builtins-x64.cc#L3221) | 可调用性分派（CallFunction/CallBoundFunction/…） |
| 97 | `Builtins::Generate_CallFunction` | [`src/builtins/x64/builtins-x64.cc:2965`](../../../v8/src/builtins/x64/builtins-x64.cc#L2965) | receiver 转换 + InvokeFunctionCode |
| 98 | `MacroAssembler::InvokeFunctionCode` | [`src/codegen/x64/macro-assembler-x64.cc:4668`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L4668) | 从 JSDispatchTable 取 entrypoint 并 jmp |
| 99 | `JSDispatchTable::SetCode` | [`src/sandbox/js-dispatch-table-inl.h:137`](../../../v8/src/sandbox/js-dispatch-table-inl.h#L137) | 换入口的唯一写口（含 entrypoint） |
| 100 | `JSFunction::UpdateCode` | [`src/objects/js-function-inl.h:169`](../../../v8/src/objects/js-function-inl.h#L169) | 编译完成后把函数接到新入口 |
| 101 | `JSFunction::code` | [`src/objects/js-function-inl.h:185`](../../../v8/src/objects/js-function-inl.h#L185) | JSFunction 不存 Code 指针，查 dispatch table |
| 102 | `JavaScriptFrame` | [`src/execution/frames.h:783`](../../../v8/src/execution/frames.h#L783) | 注释里的 "aka StandardFrame" |
| 103 | `CommonFrameWithJSLinkage` | [`src/execution/frames.h:741`](../../../v8/src/execution/frames.h#L741) | JS 调用约定帧的公共基类（含异常查表接口） |
| 104 | `UnoptimizedJSFrame` | [`src/execution/frames.h:1220`](../../../v8/src/execution/frames.h#L1220) | 解释器/基线帧基类 |
| 105 | `InterpretedFrame` | [`src/execution/frames.h:1267`](../../../v8/src/execution/frames.h#L1267) | 解释器帧（可 patch offset / bytecode） |
| 106 | `JavaScriptFrame::GetFunctions` | [`src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628) | 最小回溯接口（handoff 目标） |
| 107 | `StackFrameIterator` | [`src/execution/frames.h:1837`](../../../v8/src/execution/frames.h#L1837) | 同步精确栈遍历 |
| 108 | `StackFrameIterator::ComputeStackFrameType` | [`src/execution/frames.cc:976`](../../../v8/src/execution/frames.cc#L976) | marker 优先、否则按 CodeKind 分派 |
| 109 | `StandardFrameConstants` | [`src/execution/frame-constants.h:109`](../../../v8/src/execution/frame-constants.h#L109) | StandardFrame 布局常量（context/function/argc） |
| 110 | `UnoptimizedFrameConstants` | [`src/execution/frame-constants.h:786`](../../../v8/src/execution/frame-constants.h#L786) | 多压 bytecode array/offset/feedback vector 三槽 |
| 111 | `InterpreterFrameConstants` | [`src/execution/frame-constants.h:818`](../../../v8/src/execution/frame-constants.h#L818) | 解释器帧的 offset 槽别名 |
| 112 | `Isolate::Throw` | [`src/execution/isolate.cc:2776`](../../../v8/src/execution/isolate.cc#L2776) | 落 exception_ + 通知 debugger + 外传 TryCatch |
| 113 | `Isolate::ThrowAt` | [`src/execution/isolate.cc:2577`](../../../v8/src/execution/isolate.cc#L2577) | 带 MessageLocation 的抛出（写三个 symbol 属性） |
| 114 | `set_exception` | [`src/execution/isolate.cc:2881`](../../../v8/src/execution/isolate.cc#L2881) | 写入 ThreadLocalTop::exception_ 的唯一处 |
| 115 | `PropagateExceptionToExternalTryCatch` | [`src/execution/isolate.cc:5469`](../../../v8/src/execution/isolate.cc#L5469) | 写 v8::TryCatch 的 exception_/message_obj_ |
| 116 | `TopExceptionHandlerType` | [`src/execution/isolate.cc:3828`](../../../v8/src/execution/isolate.cc#L3828) | 比较 js_handler 与 external_handler 的地址高低 |
| 117 | `Isolate::clear_internal_exception` | [`src/execution/isolate-inl.h:106`](../../../v8/src/execution/isolate-inl.h#L106) | 把 exception_ 重置为 the_hole |
| 118 | `Isolate::exception` | [`src/execution/isolate-inl.h:95`](../../../v8/src/execution/isolate-inl.h#L95) | 读槽并要求非 ExceptionHole |
| 119 | `Runtime_UnwindAndFindExceptionHandler` | [`src/runtime/runtime-internal.cc:257`](../../../v8/src/runtime/runtime-internal.cc#L257) | CEntry 异常路径的唯一 runtime 入口 |
| 120 | `Isolate::UnwindAndFindHandler` | [`src/execution/isolate.cc:2913`](../../../v8/src/execution/isolate.cc#L2913) | 真正的帧间传播（本文核心） |
| 121 | `HandlerTable::LookupHandlerIndexForRange` | [`src/codegen/handler-table.cc:188`](../../../v8/src/codegen/handler-table.cc#L188) | range 表的区间查找（最内层优先） |
| 122 | `HandlerTable::MarkHandlerUsed` | [`src/codegen/handler-table.cc:109`](../../../v8/src/codegen/handler-table.cc#L109) | 置 HandlerWasUsed 位，供优化器用 |
| 123 | `HandlerTable::kNoHandlerFound` | [`src/codegen/handler-table.h:109`](../../../v8/src/codegen/handler-table.h#L109) | -1，表示继续向调用者传播 |
| 124 | `HandlerTable::kLazyDeopt` | [`src/codegen/handler-table.h:154`](../../../v8/src/codegen/handler-table.h#L154) | HandlerOffsetField 最大值，触发懒去优化 |
| 125 | `HandlerTable::CatchPrediction` | [`src/codegen/handler-table.h:42`](../../../v8/src/codegen/handler-table.h#L42) | 5 态静态预测（UNCAUGHT/CAUGHT/PROMISE/…） |
| 126 | `UnoptimizedJSFrame::LookupExceptionHandlerInTable` | [`src/execution/frames.cc:3600`](../../../v8/src/execution/frames.cc#L3600) | 解释器/基线帧查 range 表 + 取 context 寄存器 |
| 127 | `OptimizedJSFrame::LookupExceptionHandlerInTable` | [`src/execution/frames.cc:3465`](../../../v8/src/execution/frames.cc#L3465) | 优化帧查 return 表，kLazyDeopt 先 deopt |
| 128 | `Generate_CEntry` | [`src/builtins/x64/builtins-x64.cc:5017`](../../../v8/src/builtins/x64/builtins-x64.cc#L5017) | 识别 sentinel 并发起 unwinding（x64） |
| 129 | `kPendingHandlerEntrypoint` | [`src/builtins/x64/builtins-x64.cc:5237`](../../../v8/src/builtins/x64/builtins-x64.cc#L5237) | 从 TLS 取回 handler 入口后 jmp |
| 130 | `v8::TryCatch::TryCatch` | [`src/api/api.cc:3007`](../../../v8/src/api/api.cc#L3007) | 挂进 handler 链表，flags 位域初始化 |
| 131 | `v8::TryCatch::~TryCatch` | [`src/api/api.cc:3043`](../../../v8/src/api/api.cc#L3043) | rethrow / termination 时恢复 message 并重抛 |
| 132 | `Isolate::RegisterTryCatchHandler` | [`src/execution/isolate.cc:728`](../../../v8/src/execution/isolate.cc#L728) | external handler 链表的唯一注册点 |
| 133 | `Runtime_Throw` | [`src/runtime/runtime-internal.cc:62`](../../../v8/src/runtime/runtime-internal.cc#L62) | Throw 字节码的 runtime 落点 |
| 134 | `Runtime_ReThrow` | [`src/runtime/runtime-internal.cc:68`](../../../v8/src/runtime/runtime-internal.cc#L68) | ReThrow 字节码的 runtime 落点 |
| 135 | `BytecodeGenerator::BuildTryCatch` | [`src/interpreter/bytecode-generator.cc:3019`](../../../v8/src/interpreter/bytecode-generator.cc#L3019) | try/catch 的编译期形状（context 专用寄存器） |
| 136 | `BytecodeGenerator::VisitTryCatchStatement` | [`src/interpreter/bytecode-generator.cc:3635`](../../../v8/src/interpreter/bytecode-generator.cc#L3635) | catch prediction 更新 + catch body |
| 137 | `BytecodeArrayBuilder::MarkTryBegin` | [`src/interpreter/bytecode-array-builder.cc:1322`](../../../v8/src/interpreter/bytecode-array-builder.cc#L1322) | Flush optimizer 后登记 try 区间起点 |
| 138 | `TryCatchBuilder::EndTry` | [`src/interpreter/control-flow-builders.cc:163`](../../../v8/src/interpreter/control-flow-builders.cc#L163) | MarkTryEnd + MarkHandler 或 DropHandlerEntry |
| 139 | `RETURN_FAILURE_IF_EXCEPTION` | [`src/execution/isolate.h:209`](../../../v8/src/execution/isolate.h#L209) | runtime 函数返回 sentinel 的统一宏 |
| 140 | `Execution::TryRunMicrotasks` | [`src/execution/execution.cc:667`](../../../v8/src/execution/execution.cc#L667) | microtask 以 kRunMicrotasks target 走 Invoke |
| 141 | `Builtins::Generate_RunMicrotasksTrampoline` | [`src/builtins/x64/builtins-x64.cc:771`](../../../v8/src/builtins/x64/builtins-x64.cc#L771) | microtask 的 JS 栈入口（x64） |
| 142 | `CallDepthScope` | [`src/api/api-inl.h:155`](../../../v8/src/api/api-inl.h#L155) | API 边界上判 CallDepthIsZero 再 fire callback |
| 143 | `Isolate::FireCallCompletedCallback` | [`src/execution/isolate.h:1869`](../../../v8/src/execution/isolate.h#L1869) | 调用深度非零时直接返回 |
| 144 | `Isolate::FireCallCompletedCallbackInternal` | [`src/execution/isolate.cc:7161`](../../../v8/src/execution/isolate.cc#L7161) | kAuto 策略 + 非 terminating 才 checkpoint |
| 145 | `MicrotaskQueue::PerformCheckpoint` | [`src/execution/microtask-queue.h:56`](../../../v8/src/execution/microtask-queue.h#L56) | ShouldPerformCheckpoint 的内联包 |
| 146 | `MicrotaskQueue::ShouldPerformCheckpoint` | [`src/execution/microtask-queue.cc:135`](../../../v8/src/execution/microtask-queue.cc#L135) | 四个否定条件（防重入/防越权） |
| 147 | `MicrotaskQueue::PerformCheckpointInternal` | [`src/execution/microtask-queue.cc:142`](../../../v8/src/execution/microtask-queue.cc#L142) | 空队列快路径 + kScoped 人工 scope |
| 148 | `MicrotaskQueue::RunMicrotasks` | [`src/execution/microtask-queue.cc:234`](../../../v8/src/execution/microtask-queue.cc#L234) | 置 running 标志后进 TryRunMicrotasks |
| 149 | `MicrotasksScope::PerformCheckpoint` | [`src/api/api.cc:11309`](../../../v8/src/api/api.cc#L11309) | embedder 显式 checkpoint 的公开入口 |

（表格共 149 行；连同正文内联引用，全文共 163 处锚点，全部经 `python3 -B verify_anchors.py 04-ignition-and-execution.md` 机械校验通过（163/163）。多实现覆盖：字节码生成侧 #29~#41，trampoline 与 dispatch 侧 #57~#88，帧与回溯侧 #102~#111，异常侧 #112~#139，microtask 侧 #140~#149。）

## 5. 多实现说明

V8 里「执行 JS」有 5 级实现（Ignition / Sparkplug / Maglev / TurboFan / Turboshaft），「生成代码」有 4 种写法（Torque / CSA / C++ builtin / 平台汇编），「同一件事多份实现」在本文范围内至少有三组，下面逐组说明覆盖到哪。

**5.1 五级执行引擎（本文只覆盖 Ignition，另四级只提交界点）**

| 层 | 入口 | 本文覆盖 | 不覆盖的原因 |
|---|---|---|---|
| Ignition | `InterpreterEntryTrampoline` + bytecode handler | **全文主线** | — |
| Sparkplug (baseline) | `BaselineCompiler::GenerateCode` | 只提「同一 `BytecodeArray`、同一 `HandlerTable`、帧类型 `BASELINE`」 | 内部代码生成归 FLOW-05 |
| Maglev | `MaglevCompiler::Compile` | 只提「优化帧用 `kReturnAddressBasedEncoding` 查表」 | 图构造归 FLOW-05 |
| TurboFan | `Pipeline` | 同上 | 归 FLOW-05 / FLOW-06 |
| Turboshaft | `Pipeline` 的 Turboshaft 路径 | 只提「handler 可用 TSA 编译」 | 归 FLOW-05 |

选这个覆盖面的理由：本文的出口是「字节码已生成」，入口是「AST 已就绪」，**凡是输入不是 `BytecodeArray`、输出不是 `BytecodeArray` 的都不在这条链上**。优化层虽然复用 `HandlerTable` 与帧结构，但它们的产出是机器码，讲它们会把「字节码是什么」稀释掉。

**5.2 bytecode handler 的两套生成方式（本文都提到，但只展开 CSA 那套的骨架）**

- **CSA 版**：`IGNITION_HANDLER(Name, InterpreterAssembler)` 宏展开成一个 `CodeAssemblerState` 驱动的类（[`src/interpreter/interpreter-generator.cc:46`](../../../v8/src/interpreter/interpreter-generator.cc#L46) 的宏定义），由 `CompileBytecodeHandler` → `Pipeline::NewBytecodeHandlerCompilationJob` 编译。
- **TSA 版**：`V_TSA(...)` 声明的字节码（例如 `BitwiseNot`）走 `GenerateBytecodeHandlerTSA` → `CompileBytecodeHandlerTSA` → `Pipeline::NewBytecodeHandlerCompilationJobTSA`，直接产 Turboshaft IR。
- 两者的切换开关是 `V8_ENABLE_EXPERIMENTAL_TSA_BUILTINS`（[`src/interpreter/bytecodes.h:519`](../../../v8/src/interpreter/bytecodes.h#L519) 的 `#ifdef` 决定 `BYTECODE_LIST_WITH_UNIQUE_HANDLERS(V, V)` 还是 `(V, V_TSA)`），而该宏由 BUILD.gn 的 `v8_enable_experimental_tsa_builtins` 控制，[`BUILD.gn:529`](../../../v8/BUILD.gn#L529) 声明值为 `false`。**本文只展开 CSA 那套**，因为它在默认配置下覆盖绝大多数字节码；TSA 只说明「同一字节码可能有两份生成路径」。

**5.3 三套「入口 trampoline」（本文全部提到，但只展开默认那套）**

- `InterpreterEntryTrampoline`：默认入口（`ASM(InterpreterEntryTrampoline, JSTrampoline)`）。
- `InterpreterEntryTrampolineForProfiling`：`--interpreted-frames-native-stack` 下为每个 SFI 复制一份（`Compiler::InstallInterpreterTrampolineCopy` 建 `InterpreterData` 装着 bytecode + 这份副本），使 profiler 能把 PC 直接归到函数。
- `InterpreterEnterAtBytecode` / `InterpreterEnterAtNextBytecode`：不是「入口」而是「**重新入解释器**」——异常落地（`PatchBytecodeOffset` 之后）与去优化回来都跳这里。它们与 trampoline 共享 `interpreter_entry_return_pc_offset` 这个「返回地址落点」约定，`Generate_InterpreterEntryTrampoline` 里 `mode == kForProfiling` 时甚至 `CHECK_EQ` 两份代码到这个点为止的 pc offset 完全一致。

**5.4 两套异常表布局（本文都覆盖，因为两者在同一个 `HandlerTable` 类里）**

`kRangeBasedEncoding`（4×int32，Ignition/Sparkplug）与 `kReturnAddressBasedEncoding`（2×int32，Maglev/TurboFan/Wasm）都在 `src/codegen/handler-table.h` 里，`Isolate::UnwindAndFindHandler` 的 switch 正好按帧类型选其中一套。本文覆盖两套，因为「同一张表两种物理布局」是 `HandlerTable` 这个类本身的设计，拆开讲反而讲不清 `kLazyDeopt` 为什么只对后者有意义。

**5.5 明确不覆盖的相邻实现**

- 解释器的 wasm 版本（`src/wasm/interpreter/`，DRUMBRAKE）：只在 `StackFrame::Type` 里出现，归 FLOW-11。
- RegExp 的自有解释器：归 FLOW-10。
- `experimental/` 下的任何执行路径：契约禁止当主产品行为陈述。

## 6. 与其他流程的衔接

**入 ← FLOW-01：`H-PARSE-TO-BYTECODE`**

- from：`Parser::PostProcessParseResult` 交出的 `FunctionLiteral`，含 body 与 `DeclarationScope`；FLOW-01 已定死「变量放栈还是放 context」（`DeclarationScope::AllocateVariables`）。
- to：[`BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788)（实测行号与契约一致）。
- 交界的语义：FLOW-04 **不再做任何作用域决策**，只消费 `VariableLocation`。这也解释了为什么 `BuildVariableLoad` 是一个 `switch (variable->location())` 而不是「先查再决定」：位置是上游算好的。反过来，`Rewriter` 插入的 `.result` 临时变量在字节码里就是一个普通 register 或 context slot，没有特殊机制（见 3.3 的 `ContextScopeForTopLevel`）。

**入 ← FLOW-02：`H-BOOT-TO-EXEC`**

- from：Isolate/Context 就绪（`Genesis` 完成、builtins 已建、`interpreter_->Initialize()` 已跑完），embedder 可以编译执行脚本。
- to：[`ScriptCompiler::Compile @ src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701)（实测行号与契约一致），最终仍落到 `Compiler::Compile`/`CompileToplevel` 这条本文 3.2 描述的链。
- 交界的语义：`Interpreter::Initialize` 必须在 builtins 初始化**之后**（它要读 `Builtins::code(kIllegalHandler)` 与每个 handler 的 `instruction_start()`），但在 `heap_.NotifyDeserializationComplete()` 之前——`Isolate::Init` 里这三步的顺序就是硬约束（deserialize → `interpreter_->Initialize()` → `Builtins::InitializeIsolateDataTables`）。

**出 → FLOW-05：`H-EXEC-TO-TIERING`**

- from：trampoline 入口减 `FeedbackCell::interrupt_budget_`，减到负数就 `CallRuntime(Runtime::kBytecodeBudgetInterrupt_Ignition)`；`BytecodeBudgetInterrupt` 里再 `OnInterruptTick`。
- to：[`TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)（实测行号与契约一致）。
- 交界的语义：Ignition 只负责「**在正确的时机、带着正确的 function handle 和 CodeKind** 调过去」，阈值、Sparkplug/Maglev 选择、OSR 判定全在 FLOW-05。注意 `bytecode_kind == CodeKind::INTERPRETED_FUNCTION` 这个实参就是分层的「当前层」输入。

**出 → FLOW-12：`H-EXEC-TO-DEBUG`**

- from：`InterpretedFrame` 提供 `GetBytecodeOffset` / `PatchBytecodeOffset` / `PatchBytecodeArray`，且帧里存着 `BytecodeArray` 本体；`StackFrameIterator::ComputeStackFrameType` 用三个 trampoline builtin 判出 `INTERPRETED`。
- to：[`JavaScriptFrame::GetFunctions @ src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628)（实测行号与契约一致）。
- 交界的语义：断点能落在未编译函数上，正是因为 `CompileLazy` 会在第一次执行时把字节码编出来，调试器随后可以 `PatchBytecodeArray` 把帧切到「插入了 DebugBreak 的副本」；而 `--interpreted-frames-native-stack` 与 profiling trampoline 副本提供了 profiler 需要的「PC → 函数」映射。本文只交这个界，断点协议本身归 FLOW-12。

**出 → FLOW-10：`H-EXEC-TO-SUBSTRATES`**

- from：handler 里对字符串/数字/正则等的调用全部落到 runtime 函数（例如 `Add` 命中字符串拼接慢路径时进 `Runtime_StringAdd`）。
- to：[`Runtime_StringAdd @ src/runtime/runtime-strings.cc:158`](../../../v8/src/runtime/runtime-strings.cc#L158)（实测行号与契约一致）。
- 交界的语义：解释器只提供「寄存器里的 tagged 值 + context + 反馈」，具体算法（ConsString 构造、数字转换、BigInt）在 FLOW-10。反过来 FLOW-10 的结论会体现为「`AddSmi` 快路径何时失效」，即 3.6 例子里那条 `AddSmi` 的 fallback。

**与 FLOW-03 / FLOW-07 / FLOW-09 的非 handoff 交界（无冻结 anchor_id，仅说明）**

- FLOW-03：bytecode handler 本身是 builtin，其编译由 `SetupBuiltinsInternal` 驱动；本文只引用「handler 在启动期编译进 embedded blob」这一结论，不展开 Torque/CSA 的生成细节。
- FLOW-07：`AddSmi` / `LdaNamedProperty` 等 handler 把内嵌反馈写回 `BytecodeArray` 的 embedded feedback 字节（`kUninitializedEmbeddedFeedback` → type index），反馈的语义与 megamorphic 判定归 FLOW-07。
- FLOW-09：`BytecodeArray` 在 trusted space，register file 的每个槽都必须持有合法 tagged 值（trampoline 填 `undefined`、`LoadTdzHole` 填 tdz hole），否则 GC 扫帧会崩；`BaselineFrame`/`InterpretedFrame` 的 `IterateExpressions` 会遍历全部槽位。GC 算法本身归 FLOW-09。

## 7. open_questions

1. **`pending_exception` / `scheduled_exception` 双槽为何被统一、统一后的语义与仓库 `docs/` 描述如何对齐**：`docs/runtime/exception-handling.md` 整节建立在这两个槽位上，而 `src/` 全树 grep 0 命中；`git log -S scheduled_exception` 指向 `12203e0c46b`（2023-12-01，「[exceptions] Unify pending and scheduled exceptions」），提交信息解释了旧的 C++/embedder 边界转换机制。但**统一后是否完全等价、有无边界情形（例如 embedder 在 API 回调里 ThrowException 后立刻返回 V8）行为差异**，本树无法验证。本文 3.8 已按 src/ 逐条列出 6 处不一致。
2. **`Interpreter::GetBytecodeHandler` 的陈旧注释**：[`src/interpreter/interpreter.h:74-75`](../../../v8/src/interpreter/interpreter.h#L74-L75) 仍写「has not yet been loaded, deserialize it」，但 `f5ef9f363ae`（2018-10-26）已删掉惰性反序列化，函数体只剩 `builtins()->code(builtin)`。本文以实现为准。**该函数在生产代码里已无调用者**（全树只有 `test/unittests/interpreter/interpreter-unittest.cc` 的 `InterpreterGetBytecodeHandler` 等测试在用），是否属于待删 API 无法从代码确认。
3. **`BytecodeArray::interrupt_budget` 不存在**：`docs/interpreter/interpreter-ignition.md` 第 7 节如此描述，实测 budget 在 `FeedbackCell::interrupt_budget_`，trampoline 也是减 FeedbackCell 的字段。文档与代码冲突，以代码为准；但**该文档是否本应被更新、还是 V8 曾短暂把 budget 放在 BytecodeArray 上**，未做逐版本追溯。
4. **`--verify-bytecode-light` 的真实默认值语义**：`flag-definitions.h` 里 `verify_bytecode_light` 声明为 `false`、`verify_bytecode_full` 声明为 `DEBUG_BOOL`，且有两条 `DEFINE_NEG_IMPLICATION` 互斥。`docs/interpreter/interpreter-ignition.md` 写 light「enabled by default」。发行版（非 debug）是否完全跳校验、sandbox 构建是否强制 full，需要构建配置才能确认，本文只报声明值。
5. **「为何 register-based 而非 stack-based」缺少权威设计论证**：仓库 `docs/` 只有 `docs/overview.md:23` 一句「Ignition is V8's register-based interpreter」与 `docs/interpreter/interpreter-ignition.md` 的结果性描述（compact / 低内存）。代码层面可证的具体收益（accumulator 隐式、单一 fp 相对编码覆盖四类槽位、register optimizer 可消转移、短 Star + lookahead）已写在 3.3/3.4，但「设计动机」不在本树可证范围，故不作陈述。
6. **`BytecodeArray::LookupRange` / `LookupHandler` 不存在**：`docs/runtime/exception-handling.md` 两处引用，实测实际是 `UnoptimizedJSFrame::LookupExceptionHandlerInTable` + `HandlerTable::LookupHandlerIndexForRange`。判定为文档 API 名错误；是否为旧版本遗留名未追溯。
7. **`BytecodeOffsetTable` / `BaselinePCForNextExecutedBytecode` 命名**：文档写前者，实测无此类型，实际是 `BaselineFrame::GetPCForBytecodeOffset` 与 `Code::GetBaselinePCForNextExecutedBytecode`。本文未展开 baseline 的 offset 映射细节。
8. **`--jitless` 下的等价性**：`V8_JITLESS` 只 gate 掉 trampoline 里的 `invocation_count` 自增与 interrupt budget 递减（`#ifndef V8_JITLESS` 块），dispatch table 与 `InterpreterEntryTrampoline` 本身仍需存在。但 `-D` 编译开关的真实取值与 jitless 下分层是否完全关闭，需构建验证。
9. **`v8_enable_experimental_tsa_builtins` 的实际影响面**：[`BUILD.gn:529`](../../../v8/BUILD.gn#L529) 声明 `false`，[`BUILD.gn:897`](../../../v8/BUILD.gn#L897) 在 `v8_enable_experimental_tq_to_tsa` 为真时强制改 `true`。默认构建下有多少 `V_TSA` 字节码走 TSA 路径、handler 机器码差异多大，需构建后 dump 才能确认。
10. **异常路径的性能与 `HandlerTable` 命中分布**：`MarkHandlerUsed` 位、`kLazyDeopt` 的实际使用率、`StackFrameIterator` 一次完整 walk 的成本，全部需要运行期统计（`--trace-exceptions` 之类），本树不可得。
11. **dispatch table 的 768 项是否全部被覆盖**：`BytecodeHasHandler` 只对 `kSingle` + 非 ShortStar（Star0 除外）或「有可缩放操作数」的字节码返回 true，其余槽位停在 `IllegalHandler`。具体有多少槽位是活着、有多少是 `InterpreterForwardAllArgsThenConstruct` 这类非 handler 的 ASM builtin 占位，本文未逐项统计。
12. **`Isolate::UnwindAndFindHandler` 对 `deoptimizer_lazy_throw` 与 `debug()->ShouldRestartFrame` 的交织**：代码里「restart frame 用 termination exception + `RestartFrameTrampoline`」这条支线与 FLOW-12 的「restart frame」特性强相关，本文只提到它存在（`src/execution/isolate.cc` 的 switch 前段），未展开其语义。
13. **`interpreter_entry_return_pc_offset` 在 CET shadow stack 与 deopt 下的精确用途**：代码里有两处 `CHECK_EQ` 保证 default 与 profiling 两个 trampoline 到此点为止 pc offset 相同，但「为何必须相同」与 shadow stack 的具体配合（`Generate_CallToAdaptShadowStackForDeopt`）本文只引用注释，未深入。
14. **`CallDepthIsZero` 与 `should_check_side_effects` 在 termination 传播上的交互**：`MustPropagateTerminationException` 的判据（`!CallDepthIsZero() || should_check_side_effects()`）涉及 debug 的 side-effect check，本文在 3.9 只说明 microtask 侧，未展开 termination 在 `v8::TryCatch` 析构时的多段传播。
