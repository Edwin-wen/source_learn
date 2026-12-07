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
| `H-PARSE-TO-BYTECODE` | `BytecodeGenerator::GenerateBytecode` | `src/interpreter/bytecode-generator.cc:1788` |
| `H-PARSE-TO-BUILTIN` | `Compiler::GetSharedFunctionInfoForScript` | `src/codegen/compiler.cc:4439` |
| `H-BOOT-TO-EXEC` | `ScriptCompiler::Compile` | `src/api/api.cc:2701` |
| `H-BOOT-TO-BUILTINS` | `SetupIsolateDelegate::SetupBuiltins` | `src/init/setup-isolate-full.cc:23` |
| `H-BOOT-TO-HEAP` | `Heap::SetUp` | `src/heap/heap.cc:5276` |
| `H-BOOT-TO-SANDBOX` | `Sandbox::Initialize` | `src/sandbox/sandbox.cc:436` |
| `H-ISOLATE-TO-API` | `Isolate::New` | `src/api/api.cc:10305` |
| `H-OBJECTS-TO-GC` | `Heap::AllocateRaw` | `src/heap/heap-inl.h:215` |
| `H-OBJECTS-TO-SANDBOX` | `Sandbox::InitializeConstants` | `src/sandbox/sandbox.cc:608` |
| `H-OBJECTS-TO-SUBSTRATES` | `JSRegExp::New` | `src/objects/js-regexp.cc:156` |
| `H-IC-TO-TIERING` | `FeedbackVector` | `src/objects/feedback-vector.h:306` |
| `H-EXEC-TO-TIERING` | `TieringManager::OnInterruptTick` | `src/execution/tiering-manager.cc:602` |
| `H-EXEC-TO-DEBUG` | `JavaScriptFrame::GetFunctions` | `src/execution/frames.cc:2628` |
| `H-EXEC-TO-SUBSTRATES` | `Runtime_StringAdd` | `src/runtime/runtime-strings.cc:158` |
| `H-TIERING-TO-BACKEND` | `CodeGenerator::AssembleCode` | `src/compiler/backend/code-generator.cc:232` |
| `H-TIERING-TO-DEBUG` | `Deoptimizer::DoComputeOutputFrames` | `src/deoptimizer/deoptimizer.cc:1718` |
| `H-BUILTINS-TO-BACKEND` | `CodeStubAssembler` | `src/codegen/code-stub-assembler.h:71` |
| `H-BACKEND-TO-WASM` | `WasmCompilationUnit::ExecuteCompilation` | `src/wasm/function-compiler.cc:28` |
| `H-GC-TO-WASM` | `WasmEngine::FlushLiftoffCode` | `src/wasm/wasm-engine.cc:1075` |

## 二、补充锚点（按符号字母序外的规划顺序排列）

| # | 符号 | 位置 |
| --- | --- | --- |
| 1 | `int Shell::Main` | `src/d8/d8.cc:8651` |
| 2 | `Context::New` | `src/api/api.cc:6868` |
| 3 | `Bootstrapper::CreateEnvironment` | `src/init/bootstrapper.cc:353` |
| 4 | `SetupIsolateDelegate::SetupHeap` | `src/init/setup-isolate-full.cc:14` |
| 5 | `ScriptCompiler::CompileUnboundInternal` | `src/api/api.cc:2629` |
| 6 | `Script::Run` | `src/api/api.cc:1997` |
| 7 | `Parser::ParseProgram` | `src/parsing/parser.cc:724` |
| 8 | `PreParser::PreParseProgram` | `src/parsing/preparser.cc:64` |
| 9 | `Scanner::Initialize` | `src/parsing/scanner.cc:246` |
| 10 | `FunctionLiteral` | `src/ast/ast.h:2343` |
| 11 | `Parser::ParseFunctionLiteral` | `src/parsing/parser.cc:2842` |
| 12 | `BytecodeGenerator::GenerateBytecodeBody` | `src/interpreter/bytecode-generator.cc:1842` |
| 13 | `Interpreter::Initialize` | `src/interpreter/interpreter.cc:334` |
| 14 | `InterpreterCompilationJob::ExecuteJobImpl` | `src/interpreter/interpreter.cc:172` |
| 15 | `Builtins::Generate_InterpreterEntryTrampoline` | `src/builtins/x64/builtins-x64.cc:1208` |
| 16 | `Execution::Call` | `src/execution/execution.cc:587` |
| 17 | `MicrotaskQueue::RunMicrotasks` | `src/execution/microtask-queue.cc:234` |
| 18 | `MicrotaskQueue::PerformCheckpointInternal` | `src/execution/microtask-queue.cc:142` |
| 19 | `TieringManager::Optimize` | `src/execution/tiering-manager.cc:145` |
| 20 | `TieringManager::MarkForMaglevOptimization` | `src/execution/tiering-manager.cc:152` |
| 21 | `Runtime_CompileLazy` | `src/runtime/runtime-compiler.cc:228` |
| 22 | `BaselineCompiler::GenerateCode` | `src/baseline/baseline-compiler.cc:333` |
| 23 | `MaglevCompiler::Compile` | `src/maglev/maglev-compiler.cc:90` |
| 24 | `MaglevCodeGenerator::Generate` | `src/maglev/maglev-code-generator.cc:1829` |
| 25 | `Pipeline` | `src/compiler/pipeline.h:70` |
| 26 | `RegisterAllocator` | `src/compiler/backend/register-allocator.h:1349` |
| 27 | `InstructionSelector` | `src/compiler/backend/instruction-selector.h:403` |
| 28 | `Deoptimizer::DeoptimizeFunction` | `src/deoptimizer/deoptimizer.cc:527` |
| 29 | `Deoptimizer::DeoptimizeAll` | `src/deoptimizer/deoptimizer.cc:507` |
| 30 | `Map::DeprecateTransitionTree` | `src/objects/map.cc:707` |
| 31 | `DescriptorArray` | `src/objects/descriptor-array.h:108` |
| 32 | `LoadIC::UpdateCaches` | `src/ic/ic.cc:1013` |
| 33 | `KeyedStoreIC::Store` | `src/ic/ic.cc:3044` |
| 34 | `StoreIC::UpdateCaches` | `src/ic/ic.cc:2391` |
| 35 | `ElementsAccessorBase` | `src/objects/elements.cc:665` |
| 36 | `FeedbackVector` | `src/objects/feedback-vector.h:306` |
| 37 | `Heap::CollectAllGarbage` | `src/heap/heap.cc:1159` |
| 38 | `ConcurrentMarking::Run` | `src/heap/concurrent-marking.cc:297` |
| 39 | `Sweeper::StartSweeping` | `src/heap/sweeper.cc:314` |
| 40 | `IncrementalMarking::Start` | `src/heap/incremental-marking.cc:137` |
| 41 | `Builtins::InitializeIsolateDataTables` | `src/builtins/builtins.cc:448` |
| 42 | `CodeStubAssembler::HandleBreakOnNode` | `src/codegen/code-stub-assembler.cc:97` |
| 43 | `ImplementationVisitor` | `src/torque/implementation-visitor.h:449` |
| 44 | `CSAGenerator` | `src/torque/csa-generator.h:14` |
| 45 | `CodeSerializer::Serialize` | `src/snapshot/code-serializer.cc:87` |
| 46 | `WasmEngine::SyncCompile` | `src/wasm/wasm-engine.cc:651` |
| 47 | `DecodeWasmModule` | `src/wasm/module-decoder.cc:78` |
| 48 | `LiftoffCompiler` | `src/wasm/baseline/liftoff-compiler.cc:708` |
| 49 | `TurboshaftGraphBuildingInterface` | `src/wasm/turboshaft-graph-interface.cc:218` |
| 50 | `TriggerTierUp` | `src/wasm/module-compiler.cc:1581` |
| 51 | `RegExpImpl::CompileIrregexpFromSource` | `src/regexp/regexp.cc:1100` |
| 52 | `JsonParser<Char>::Parse` | `src/json/json-parser.cc:2413` |
| 53 | `StringToDouble` | `src/numbers/conversions.cc:953` |
| 54 | `V8InspectorImpl::contextCreated` | `src/inspector/v8-inspector-impl.cc:296` |
| 55 | `SamplingEventsProcessor::Run` | `src/profiler/cpu-profiler.cc:308` |
| 56 | `NewDefaultPlatform` | `src/libplatform/default-platform.cc:49` |
| 57 | `StandardTestRunner` | `tools/testrunner/standard_runner.py:69` |
| 58 | `TestSuite` | `tools/testrunner/local/testsuite.py:244` |
| 59 | `v8_executable("d8")` | `BUILD.gn:9197` |
| 60 | `v8::TryCatch::TryCatch` | `src/api/api.cc:3007` |
| 61 | `HandleScope::HandleScope` | `src/handles/handles-inl.h:173` |
| 62 | `WorkerThread::Run` | `src/libplatform/worker-thread.cc:22` |

