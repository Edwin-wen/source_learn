---
doc_id: SEED
title: V8 规划期已实测的种子锚点
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
---

# 种子锚点（_seed-anchors.md）

> 本文件由总控在规划期（2026-12-07，HEAD `db3346ac740`）逐条 `grep -n` 实测，
> 并被 `verify_anchors.py` 全量校验通过。**子 Agent 可以直接引用本表，不必重复找行号**；
> 引用时照抄 "符号 @ 路径:行号"，不要改写。

## 一、handoff 锚点（跨流程接口，冻结）

| anchor_id | 符号 | 位置 |
| --- | --- | --- |
| `H-PARSE-TO-BYTECODE` | `BytecodeGenerator::GenerateBytecode` | [`src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788) |
| `H-PARSE-TO-BUILTIN` | `Compiler::GetSharedFunctionInfoForScript` | [`src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439) |
| `H-BOOT-TO-EXEC` | `ScriptCompiler::Compile` | [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701) |
| `H-BOOT-TO-BUILTINS` | `SetupIsolateDelegate::SetupBuiltins` | [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) |
| `H-BOOT-TO-HEAP` | `Heap::SetUp` | [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) |
| `H-BOOT-TO-SANDBOX` | `Sandbox::Initialize` | [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436) |
| `H-ISOLATE-TO-API` | `Isolate::New` | [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) |
| `H-OBJECTS-TO-GC` | `Heap::AllocateRaw` | [`src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215) |
| `H-OBJECTS-TO-SANDBOX` | `Sandbox::InitializeConstants` | [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) |
| `H-OBJECTS-TO-SUBSTRATES` | `JSRegExp::New` | [`src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156) |
| `H-IC-TO-TIERING` | `FeedbackVector` | [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) |
| `H-EXEC-TO-TIERING` | `TieringManager::OnInterruptTick` | [`src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602) |
| `H-EXEC-TO-DEBUG` | `JavaScriptFrame::GetFunctions` | [`src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628) |
| `H-EXEC-TO-SUBSTRATES` | `Runtime_StringAdd` | [`src/runtime/runtime-strings.cc:158`](../../../v8/src/runtime/runtime-strings.cc#L158) |
| `H-TIERING-TO-BACKEND` | `CodeGenerator::AssembleCode` | [`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232) |
| `H-TIERING-TO-DEBUG` | `Deoptimizer::DoComputeOutputFrames` | [`src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718) |
| `H-BUILTINS-TO-BACKEND` | `CodeStubAssembler` | [`src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) |
| `H-BACKEND-TO-WASM` | `WasmCompilationUnit::ExecuteCompilation` | [`src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28) |
| `H-GC-TO-WASM` | `WasmEngine::FlushLiftoffCode` | [`src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075) |

## 二、补充锚点（按符号字母序外的规划顺序排列）

| # | 符号 | 位置 |
| --- | --- | --- |
| 1 | `int Shell::Main` | [`src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651) |
| 2 | `Context::New` | [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) |
| 3 | `Bootstrapper::CreateEnvironment` | [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353) |
| 4 | `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) |
| 5 | `ScriptCompiler::CompileUnboundInternal` | [`src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629) |
| 6 | `Script::Run` | [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) |
| 7 | `Parser::ParseProgram` | [`src/parsing/parser.cc:724`](../../../v8/src/parsing/parser.cc#L724) |
| 8 | `PreParser::PreParseProgram` | [`src/parsing/preparser.cc:64`](../../../v8/src/parsing/preparser.cc#L64) |
| 9 | `Scanner::Initialize` | [`src/parsing/scanner.cc:246`](../../../v8/src/parsing/scanner.cc#L246) |
| 10 | `FunctionLiteral` | [`src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343) |
| 11 | `Parser::ParseFunctionLiteral` | [`src/parsing/parser.cc:2842`](../../../v8/src/parsing/parser.cc#L2842) |
| 12 | `BytecodeGenerator::GenerateBytecodeBody` | [`src/interpreter/bytecode-generator.cc:1842`](../../../v8/src/interpreter/bytecode-generator.cc#L1842) |
| 13 | `Interpreter::Initialize` | [`src/interpreter/interpreter.cc:334`](../../../v8/src/interpreter/interpreter.cc#L334) |
| 14 | `InterpreterCompilationJob::ExecuteJobImpl` | [`src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172) |
| 15 | `Builtins::Generate_InterpreterEntryTrampoline` | [`src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208) |
| 16 | `Execution::Call` | [`src/execution/execution.cc:587`](../../../v8/src/execution/execution.cc#L587) |
| 17 | `MicrotaskQueue::RunMicrotasks` | [`src/execution/microtask-queue.cc:234`](../../../v8/src/execution/microtask-queue.cc#L234) |
| 18 | `MicrotaskQueue::PerformCheckpointInternal` | [`src/execution/microtask-queue.cc:142`](../../../v8/src/execution/microtask-queue.cc#L142) |
| 19 | `TieringManager::Optimize` | [`src/execution/tiering-manager.cc:145`](../../../v8/src/execution/tiering-manager.cc#L145) |
| 20 | `TieringManager::MarkForMaglevOptimization` | [`src/execution/tiering-manager.cc:152`](../../../v8/src/execution/tiering-manager.cc#L152) |
| 21 | `Runtime_CompileLazy` | [`src/runtime/runtime-compiler.cc:228`](../../../v8/src/runtime/runtime-compiler.cc#L228) |
| 22 | `BaselineCompiler::GenerateCode` | [`src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333) |
| 23 | `MaglevCompiler::Compile` | [`src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90) |
| 24 | `MaglevCodeGenerator::Generate` | [`src/maglev/maglev-code-generator.cc:1829`](../../../v8/src/maglev/maglev-code-generator.cc#L1829) |
| 25 | `Pipeline` | [`src/compiler/pipeline.h:70`](../../../v8/src/compiler/pipeline.h#L70) |
| 26 | `RegisterAllocator` | [`src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349) |
| 27 | `InstructionSelector` | [`src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403) |
| 28 | `Deoptimizer::DeoptimizeFunction` | [`src/deoptimizer/deoptimizer.cc:527`](../../../v8/src/deoptimizer/deoptimizer.cc#L527) |
| 29 | `Deoptimizer::DeoptimizeAll` | [`src/deoptimizer/deoptimizer.cc:507`](../../../v8/src/deoptimizer/deoptimizer.cc#L507) |
| 30 | `Map::DeprecateTransitionTree` | [`src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707) |
| 31 | `DescriptorArray` | [`src/objects/descriptor-array.h:108`](../../../v8/src/objects/descriptor-array.h#L108) |
| 32 | `LoadIC::UpdateCaches` | [`src/ic/ic.cc:1013`](../../../v8/src/ic/ic.cc#L1013) |
| 33 | `KeyedStoreIC::Store` | [`src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044) |
| 34 | `StoreIC::UpdateCaches` | [`src/ic/ic.cc:2391`](../../../v8/src/ic/ic.cc#L2391) |
| 35 | `ElementsAccessorBase` | [`src/objects/elements.cc:665`](../../../v8/src/objects/elements.cc#L665) |
| 36 | `FeedbackVector` | [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) |
| 37 | `Heap::CollectAllGarbage` | [`src/heap/heap.cc:1159`](../../../v8/src/heap/heap.cc#L1159) |
| 38 | `ConcurrentMarking::Run` | [`src/heap/concurrent-marking.cc:297`](../../../v8/src/heap/concurrent-marking.cc#L297) |
| 39 | `Sweeper::StartSweeping` | [`src/heap/sweeper.cc:314`](../../../v8/src/heap/sweeper.cc#L314) |
| 40 | `IncrementalMarking::Start` | [`src/heap/incremental-marking.cc:137`](../../../v8/src/heap/incremental-marking.cc#L137) |
| 41 | `Builtins::InitializeIsolateDataTables` | [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448) |
| 42 | `CodeStubAssembler::HandleBreakOnNode` | [`src/codegen/code-stub-assembler.cc:97`](../../../v8/src/codegen/code-stub-assembler.cc#L97) |
| 43 | `ImplementationVisitor` | [`src/torque/implementation-visitor.h:449`](../../../v8/src/torque/implementation-visitor.h#L449) |
| 44 | `CSAGenerator` | [`src/torque/csa-generator.h:14`](../../../v8/src/torque/csa-generator.h#L14) |
| 45 | `CodeSerializer::Serialize` | [`src/snapshot/code-serializer.cc:87`](../../../v8/src/snapshot/code-serializer.cc#L87) |
| 46 | `WasmEngine::SyncCompile` | [`src/wasm/wasm-engine.cc:651`](../../../v8/src/wasm/wasm-engine.cc#L651) |
| 47 | `DecodeWasmModule` | [`src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) |
| 48 | `LiftoffCompiler` | [`src/wasm/baseline/liftoff-compiler.cc:708`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L708) |
| 49 | `TurboshaftGraphBuildingInterface` | [`src/wasm/turboshaft-graph-interface.cc:218`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L218) |
| 50 | `TriggerTierUp` | [`src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581) |
| 51 | `RegExpImpl::CompileIrregexpFromSource` | [`src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100) |
| 52 | `JsonParser<Char>::Parse` | [`src/json/json-parser.cc:2413`](../../../v8/src/json/json-parser.cc#L2413) |
| 53 | `StringToDouble` | [`src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953) |
| 54 | `V8InspectorImpl::contextCreated` | [`src/inspector/v8-inspector-impl.cc:296`](../../../v8/src/inspector/v8-inspector-impl.cc#L296) |
| 55 | `SamplingEventsProcessor::Run` | [`src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308) |
| 56 | `NewDefaultPlatform` | [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) |
| 57 | `StandardTestRunner` | [`tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69) |
| 58 | `TestSuite` | [`tools/testrunner/local/testsuite.py:244`](../../../v8/tools/testrunner/local/testsuite.py#L244) |
| 59 | `v8_executable("d8")` | [`BUILD.gn:9197`](../../../v8/BUILD.gn#L9197) |
| 60 | `v8::TryCatch::TryCatch` | [`src/api/api.cc:3007`](../../../v8/src/api/api.cc#L3007) |
| 61 | `HandleScope::HandleScope` | [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) |
| 62 | `WorkerThread::Run` | [`src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22) |

