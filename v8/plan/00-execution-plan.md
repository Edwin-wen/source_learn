# V8 源码探索 · 执行计划（00-execution-plan.md）

> 源码根：`/home/edwin/SourceCode/v8`（只读）
> 版本：`16.1.0`（`include/v8-version.h`，`V8_IS_CANDIDATE_VERSION 1`）；`git describe` = `3.29.86-88919-gdb3346ac740`
> HEAD：`db3346ac740`（`main`，2026-12-02，`[riscv] Enable RVC compression for moves, sext.w, and jumps`）
> 规划时间：2026-12-07　编排方式：**1 总控（lead）+ 14 流程 Agent**
> 产出目录：`source_learn/v8/plan`（计划 + 契约 + 提示词 + 运行日志）与 `source_learn/v8/docs`（探索结果）
> 上游规则：`/home/edwin/SourceCode/rules.md`（文档必须落在 `source_learn/<仓库名>/{plan,docs}`）

---

## 一、为什么切 14 条流程（而不是按目录 49 份）

### 1.1 摸底结论（全部实测，2026-12-07）

| 项 | 实测值 | 依据 |
| --- | --- | --- |
| 仓库规模 | **2.2 GB**，`git ls-files` **21,853** 个文件 | `du -sh`、`git ls-files \| wc -l` |
| `src/` C++ 主体 | **3,444 文件 / 1,896,145 行**（`.cc` 1254 / `.h` 1800 / `.tq` 244） | `find src -name '*.cc' -o -name '*.h' -o -name '*.tq'` |
| `src/` 子目录 | **49** 个 | `ls -d src/*/` |
| `test/` | **16,093 文件 / 22 个套件 / 10,101 个 mjsunit `.js` / 643 个 unittests `.cc` / 18 个 `.status`** | `find test ...` |
| `tools/` | **1,122 文件**，其中 **288 个 `.py`**，测试框架本身 **91 个 `.py`**（`tools/testrunner/`） | `find tools -name '*.py'` |
| `include/` 公共 API | **112 个 `.h` / 33,741 行**（`include/v8*.h` 26,025 行）；含 json/pdl/README 等全部文件共 123 个 / 33,948 行 | `find include -name '*.h' \| xargs cat \| wc -l` |
| 仓库自带文档 | `docs/` **103 篇 md / 13,230 行**，14 个子目录（compiler/heap/wasm/objects/parsing/runtime/…） | `find docs -name '*.md'` |
| 仓库自带 agent 资产 | `agents/skills` **35 个技能**（含 `v8-structure`、`v8-understanding`、`v8-turboshaft`、`torque`） | `ls agents/skills` |
| 历史深度 | **完整历史**：107,702 commits、47,195 tags，`git describe` 可用 | `git log --oneline \| wc -l` |
| 分支状态 | `main`，落后 `origin/main` **1 个提交**；remote = `chromium.googlesource.com/v8/v8` | `git branch -vv` |

**树完整性（决定 `unverifiable` 边界，必须先说清）**

| 路径 | 状态 | 后果 |
| --- | --- | --- |
| `src/`、`test/`、`tools/`、`include/`、`docs/`、`agents/` | ✅ 完整 | 常规源码探索可行 |
| `third_party/` | ⚠️ 只有 19 个子目录（boringssl / googletest / wasm-api / inspector_protocol / jsoncpp / re2 / highway …），**没有 icu、zlib** | ICU 相关（`src/objects/intl-objects.cc`、`test/intl/`）只能读代码，不能验证 |
| `build/`、`buildtools/`、`out/` | ❌ **不存在** | **不能 `gn gen` / `ninja` / 跑 d8 / 跑任何测试**；所有"运行时行为"结论一律 `unverifiable` |
| `.git` | ✅ 完整（非 shallow） | `git log -S` / `git blame` 可用于版本溯源，这是本项目**独有**的优势 |

> **红线**：本机 `build/` 不存在，任何子 Agent 都不许尝试编译。凡涉及"跑起来会怎样"，写进 `open_questions`。

### 1.2 体量分布（决定每条流程分到多少行代码）

| 目录 | 文件 | 行数 | 归属流程 |
| --- | ---: | ---: | --- |
| `src/compiler/` | 504 | **356,583** | FLOW-05（Turbofan/Turboshaft） |
| `src/codegen/` | 254 | **221,202** | FLOW-05（后端）/ FLOW-06（CSA）/ FLOW-08 |
| `src/wasm/` | 162 | **182,147** | FLOW-11 |
| `src/objects/` | 445 | **168,404** | FLOW-07（对象模型）/ FLOW-03（Builtins） |
| `src/builtins/` | 282 | **137,319** | FLOW-03 |
| `src/maglev/` | 100 | **121,156** | FLOW-05 |
| `src/execution/` | 94 | **100,732** | FLOW-02（Isolate）/ FLOW-04（栈与调用）/ FLOW-05（tiering） |
| `src/heap/` | 323 | **93,784** | FLOW-09 |
| `src/interpreter/` | 55 | 28,549 | FLOW-04 |
| `src/parsing/` | 35 | 23,990 | FLOW-01 |
| `src/ic/` | 23 | 17,762 | FLOW-07 |
| `src/snapshot/` | 73 | 17,130 | FLOW-13 |
| `src/deoptimizer/` | 25 | 9,879 | FLOW-05 / FLOW-04 |
| `src/baseline/` | 30 | 12,458 | FLOW-05 |
| `src/torque/` | 70 | 30,327 | FLOW-06 |
| `src/runtime/` | 37 | 23,686 | FLOW-03 |
| `src/api/` | 10 | 15,500 | FLOW-02 / FLOW-14（嵌入） |
| `src/init/` | 16 | 10,122 | FLOW-02 |
| `src/d8/` | 17 | 16,179 | FLOW-02 |
| `src/debug/`+`src/inspector/` | 48+66 | 19,724+21,119 | FLOW-12 |
| `src/profiler/` | 36 | 12,776 | FLOW-12 |
| `src/regexp/` | 79 | 50,207 | FLOW-10 |
| `src/sandbox/` | 62 | 14,859 | FLOW-08 |
| `test/` | 16,093 | 1,747,333 | FLOW-13 |
| `experimental/` | 446 | 229,723 | **不设流程**，只在 FLOW-13 说明定位 |

### 1.3 切分原则（沿用 source_learn 里已验证的三条）

1. **一个 Agent = 一条能用真实符号画成时序图的链路**，不是"一个目录一个 Agent"。
   `src/compiler/` 35.6 万行塞给一个 Agent 必然写浅，所以拆成 FLOW-05（优化管线）与 FLOW-06（builtins 生成）。
2. **跨层链路必须完整**：V8 的价值在"JS 源码 → 机器码 → 对象 → 回收"的跨层咬合，
   因此每条流程都要有 **入口符号 + 出口符号 + 跨流程 handoff**。
3. **V8 特有的一刀**：**同一件事有多份实现**。`builtins` 有 Torque / CSA / C++ / hand-written asm 四种写法；
   `JS` 有 Ignition / Sparkplug / Maglev / TurboFan / Turboshaft 五级。这两处必须显式说"本文只覆盖哪几条"，
   否则必然漏或重复。

### 1.4 14 条流程总览

| ID | 流程 | Agent | 文档 | 核心问题 |
| --- | --- | --- | --- | --- |
| FLOW-01 | 源码 → AST（Scanner / PreParser / Parser） | `flow-parsing` | `01-parsing-pipeline.md` | 一行 JS 怎么变成 `FunctionLiteral`？惰性解析在哪一刀？ |
| FLOW-02 | 进程启动：d8 → Isolate → Context | `flow-boot` | `02-startup-and-isolate.md` | `Shell::Main` 到 `main()` 被调，中间建了哪几样东西？ |
| FLOW-03 | Builtins：Torque/CSA/C++ → 内置对象 | `flow-builtins` | `03-builtins-and-torque.md` | `Array.prototype.map` 这样的函数是怎么"生成"出来的？ |
| FLOW-04 | 编译与执行：Ignition + 调用栈 | `flow-interpreter` | `04-ignition-and-execution.md` | 字节码怎么生成、怎么跑、异常怎么穿栈？ |
| FLOW-05 | 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft | `flow-optimizing` | `05-tiering-and-compilers.md` | 热点函数什么时候、被谁、换成什么？ |
| FLOW-06 | 机器码后端：指令选择 → 寄存器分配 → 发射 | `flow-backend` | `06-codegen-backend.md` | 图怎么变成 x64 指令？为什么要 safepoint？ |
| FLOW-07 | 对象模型：Map / Elements / IC | `flow-objects` | `07-objects-and-ic.md` | `obj.x = 1` 背后发生了什么？为什么快？ |
| FLOW-08 | 内存布局与安全：指针压缩 / 沙箱 | `flow-sandbox` | `08-pointer-compression-and-sandbox.md` | 指针存的是偏移量？沙箱到底防什么？ |
| FLOW-09 | 垃圾回收：Scavenge / Mark-Compact / 并发 | `flow-gc` | `09-garbage-collection.md` | 什么触发 GC？对象怎么被搬走？并发在跑什么？ |
| FLOW-10 | 内建子系统：RegExp / JSON / BigInt / 字符串 / 数字 | `flow-substrates` | `10-regexp-json-bigint-strings.md` | 正则引擎为什么有解释器和 JIT 两条路？ |
| FLOW-11 | WebAssembly：解码 → Liftoff → TurboFan → 实例化 | `flow-wasm` | `11-webassembly.md` | wasm 与 JS 共用哪些基础设施？分层在哪？ |
| FLOW-12 | 调试与观测：Debugger / Inspector / Profiler / Tracing | `flow-observability` | `12-debug-inspector-profiler.md` | 断点怎么落下？采样 profiler 采的是什么？ |
| FLOW-13 | 测试体系、构建与快照 | `flow-build-test` | `13-testing-build-snapshot.md` | 22 个套件怎么跑？snapshot 为什么让冷启动变快？ |
| FLOW-14 | 公共 API 与嵌入（`include/` + `src/api`） | `flow-embedding` | `14-public-api-and-embedding.md` | Node/Chrome 通过什么契约使用 V8？版本稳定性边界在哪？ |

---

## 二、依赖关系与批次（总控操作手册）

```
第 1 批（无依赖，可并行 4 个）—— 先立"地基认知"
  FLOW-02 启动与 Isolate ──┐
  FLOW-07 对象模型与 IC    │  后面几乎所有流程都要用 Map/Descriptor/IC 词汇
  FLOW-01 解析             │  FLOW-04 的前置
  FLOW-13 测试与构建       ┘  独立；越早跑越早暴露"不能编译"的现实

第 2 批（依赖第 1 批锚点，可并行 4 个）
  FLOW-03 Builtins     ← FLOW-02（H-BOOT-TO-BUILTINS）、FLOW-01（H-PARSE-TO-BUILTIN? 否，用 FLOW-07）
  FLOW-04 Ignition     ← FLOW-01（H-PARSE-TO-BYTECODE）、FLOW-02（H-BOOT-TO-EXEC）
  FLOW-09 GC           ← FLOW-02（H-BOOT-TO-HEAP）、FLOW-07（H-OBJECTS-TO-GC）
  FLOW-14 嵌入 API     ← FLOW-02（H-ISOLATE-TO-API）

第 3 批（依赖前两批，可并行 4 个）
  FLOW-05 分层优化     ← FLOW-04（H-EXEC-TO-TIERING）、FLOW-07（H-IC-TO-TIERING）
  FLOW-06 后端         ← FLOW-05（H-TIERING-TO-BACKEND）、FLOW-03（H-BUILTINS-TO-BACKEND）
  FLOW-08 指针压缩沙箱 ← FLOW-07（H-OBJECTS-TO-SANDBOX）、FLOW-02（H-BOOT-TO-SANDBOX）
  FLOW-10 内建子系统   ← FLOW-07（H-OBJECTS-TO-SUBSTRATES）、FLOW-04（H-EXEC-TO-SUBSTRATES）

第 4 批（收尾，可并行 2 个）
  FLOW-11 wasm         ← FLOW-06（H-BACKEND-TO-WASM）、FLOW-09（H-GC-TO-WASM）
  FLOW-12 调试观测     ← FLOW-04（H-EXEC-TO-DEBUG）、FLOW-05（H-TIERING-TO-DEBUG）
```

**并行度**：总控一次最多同时放 **4 个**子 Agent；每批结束后总控跑一次锚点校验并核对 handoff，再放下一批。
共 4 批、3 个核对点。

---

## 三、冻结的跨流程接口锚点（handoff anchor）

> **子 Agent 只能引用下表中的 `anchor_id`，不得自创。** 缺失时在回报里申请修订，由总控补入。
> 全部行号为**规划期实测**（2026-12-07，HEAD `db3346ac740`），已用 `docs/verify_anchors.py` 校验通过（67/67）。

| anchor_id | 上游 → 下游 | from（上游交出什么） | to（下游从哪里接，含实测行号） |
| --- | --- | --- | --- |
| `H-PARSE-TO-BYTECODE` | 01 → 04 | 解析产出 `FunctionLiteral` AST | `BytecodeGenerator::GenerateBytecode` @ [`src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788) |
| `H-PARSE-TO-BUILTIN` | 01 → 03 | `FunctionLiteral` 是 builtins 的 JS 源（`.tq`/`.js`）入口 | `Compiler::GetSharedFunctionInfoForScript` @ [`src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439) |
| `H-BOOT-TO-EXEC` | 02 → 04 | Context 就绪，可以编译执行脚本 | `ScriptCompiler::Compile` @ [`src/api/api.cc:2701`](../../../v8/src/api/api.cc#L2701) |
| `H-BOOT-TO-BUILTINS` | 02 → 03 | Isolate 初始化时决定"从快照反序列化 vs 现场编译 builtins" | `SetupIsolateDelegate::SetupBuiltins` @ [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) |
| `H-BOOT-TO-HEAP` | 02 → 09 | `Heap::SetUp` 完成，此后分配与 GC 生效 | `Heap::SetUp` @ [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) |
| `H-BOOT-TO-SANDBOX` | 02 → 08 | 进程级沙箱在 Isolate 之前初始化 | `Sandbox::Initialize` @ [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436) |
| `H-ISOLATE-TO-API` | 02 → 14 | `Isolate::New` 是公共 API 的唯一入口 | `Isolate::New` @ [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) |
| `H-OBJECTS-TO-GC` | 07 → 09 | 对象分配走 `Heap::AllocateRaw`，进入 GC 统计与阈值 | `Heap::AllocateRaw` @ [`src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215) |
| `H-OBJECTS-TO-SANDBOX` | 07 → 08 | 对象内的外部指针/代码指针由表间接寻址 | `Sandbox::InitializeConstants` @ [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) |
| `H-OBJECTS-TO-SUBSTRATES` | 07 → 10 | 子系统都在操作 V8 对象（String/JSRegExp/BigInt） | `JSRegExp::New` @ [`src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156) |
| `H-IC-TO-TIERING` | 07 → 05 | IC 的反馈向量决定函数是否够热 | `FeedbackVector` @ [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) |
| `H-EXEC-TO-TIERING` | 04 → 05 | 解释器累加 interrupt budget，触发分层 | `TieringManager::OnInterruptTick` @ [`src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602) |
| `H-EXEC-TO-DEBUG` | 04 → 12 | 帧结构是断点/栈回溯的共同基础 | `JavaScriptFrame::GetFunctions` @ [`src/execution/frames.cc:2628`](../../../v8/src/execution/frames.cc#L2628) |
| `H-EXEC-TO-SUBSTRATES` | 04 → 10 | runtime 函数是内建子系统的执行入口 | `Runtime_StringAdd` @ [`src/runtime/runtime-strings.cc:158`](../../../v8/src/runtime/runtime-strings.cc#L158) |
| `H-TIERING-TO-BACKEND` | 05 → 06 | 优化图交给后端发射 | `CodeGenerator::AssembleCode` @ [`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232) |
| `H-TIERING-TO-DEBUG` | 05 → 12 | 去优化信息决定断点能否落在优化帧上 | `Deoptimizer::DoComputeOutputFrames` @ [`src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718) |
| `H-BUILTINS-TO-BACKEND` | 03 → 06 | Torque/CSA builtins 最终也走同一后端 | `CodeStubAssembler` @ [`src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) |
| `H-BACKEND-TO-WASM` | 06 → 11 | Liftoff/TurboFan 共用后端与寄存器分配 | `WasmCompilationUnit::ExecuteCompilation` @ [`src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28) |
| `H-GC-TO-WASM` | 09 → 11 | GC 在内存压力/最后手段时冲刷 Liftoff 代码，并在并行清扫阶段回收 wasm 代码指针表段 | `WasmEngine::FlushLiftoffCode` @ [`src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)（GC 侧调用点 [`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196)）；辅：`GetProcessWideWasmCodePointerTable()->SweepSegments` @ [`src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100) |

**补充锚点表（规划期实测，子 Agent 可直接引用，避免重复找行号）**

| 符号 | 位置 |
| --- | --- |
| `int Shell::Main` | [`src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651) |
| `V8::InitializePlatform` / `V8::Initialize` | [`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) / [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) |
| `Isolate::Allocate` / `Isolate::Init` | [`src/execution/isolate.cc:4717`](../../../v8/src/execution/isolate.cc#L4717) / [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) |
| `Context::New` | [`src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868) |
| `Bootstrapper::CreateEnvironment` | [`src/init/bootstrapper.cc:353`](../../../v8/src/init/bootstrapper.cc#L353) |
| `Genesis::CreateRoots` / `Genesis::InitializeGlobal` | [`src/init/bootstrapper.cc:1240`](../../../v8/src/init/bootstrapper.cc#L1240) / [`src/init/bootstrapper.cc:2052`](../../../v8/src/init/bootstrapper.cc#L2052) |
| `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) |
| `Snapshot::Initialize` / `Snapshot::Create` | [`src/snapshot/snapshot.cc:180`](../../../v8/src/snapshot/snapshot.cc#L180) / [`src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406) |
| `ScriptCompiler::CompileUnboundInternal` | [`src/api/api.cc:2629`](../../../v8/src/api/api.cc#L2629) |
| `Script::Run` | [`src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997) |
| `Parser::ParseProgram` | [`src/parsing/parser.cc:724`](../../../v8/src/parsing/parser.cc#L724) |
| `PreParser::PreParseProgram` | [`src/parsing/preparser.cc:64`](../../../v8/src/parsing/preparser.cc#L64) |
| `Scanner::Initialize` | [`src/parsing/scanner.cc:246`](../../../v8/src/parsing/scanner.cc#L246) |
| `FunctionLiteral` | [`src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343) |
| `Parser::ParseFunctionLiteral` | [`src/parsing/parser.cc:2842`](../../../v8/src/parsing/parser.cc#L2842) |
| `Compiler::Compile` / `Compiler::CompileOptimized` | [`src/codegen/compiler.cc:3245`](../../../v8/src/codegen/compiler.cc#L3245) / [`src/codegen/compiler.cc:3491`](../../../v8/src/codegen/compiler.cc#L3491) |
| `BytecodeGenerator::GenerateBytecodeBody` | [`src/interpreter/bytecode-generator.cc:1842`](../../../v8/src/interpreter/bytecode-generator.cc#L1842) |
| `Interpreter::Initialize` | [`src/interpreter/interpreter.cc:334`](../../../v8/src/interpreter/interpreter.cc#L334) |
| `InterpreterCompilationJob::ExecuteJobImpl` | [`src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172) |
| `Builtins::Generate_InterpreterEntryTrampoline` | [`src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208) |
| `Execution::Call` | [`src/execution/execution.cc:587`](../../../v8/src/execution/execution.cc#L587) |
| `MicrotaskQueue::RunMicrotasks` | [`src/execution/microtask-queue.cc:234`](../../../v8/src/execution/microtask-queue.cc#L234) |
| `MicrotaskQueue::PerformCheckpointInternal` | [`src/execution/microtask-queue.cc:142`](../../../v8/src/execution/microtask-queue.cc#L142) |
| `TieringManager::Optimize` | [`src/execution/tiering-manager.cc:145`](../../../v8/src/execution/tiering-manager.cc#L145) |
| `TieringManager::MarkForMaglevOptimization` | [`src/execution/tiering-manager.cc:152`](../../../v8/src/execution/tiering-manager.cc#L152) |
| `Runtime_CompileLazy` | [`src/runtime/runtime-compiler.cc:228`](../../../v8/src/runtime/runtime-compiler.cc#L228) |
| `BaselineCompiler::GenerateCode` | [`src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333) |
| `MaglevCompiler::Compile` | [`src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90) |
| `MaglevCodeGenerator::Generate` | [`src/maglev/maglev-code-generator.cc:1829`](../../../v8/src/maglev/maglev-code-generator.cc#L1829) |
| `PipelineImpl::CreateGraph` / `PipelineImpl::OptimizeTurbofanGraph` | [`src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850) / [`src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884) |
| `Pipeline` | [`src/compiler/pipeline.h:70`](../../../v8/src/compiler/pipeline.h#L70) |
| `RegisterAllocator` | [`src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349) |
| `InstructionSelector` | [`src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403) |
| `Deoptimizer::DeoptimizeFunction` | [`src/deoptimizer/deoptimizer.cc:527`](../../../v8/src/deoptimizer/deoptimizer.cc#L527) |
| `Deoptimizer::DeoptimizeAll` | [`src/deoptimizer/deoptimizer.cc:507`](../../../v8/src/deoptimizer/deoptimizer.cc#L507) |
| `Map::DeprecateTransitionTree` | [`src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707) |
| `Map::ConnectTransition` / `Map::CopyReplaceDescriptors` | [`src/objects/map.cc:1649`](../../../v8/src/objects/map.cc#L1649) / [`src/objects/map.cc:1680`](../../../v8/src/objects/map.cc#L1680) |
| `DescriptorArray` | [`src/objects/descriptor-array.h:108`](../../../v8/src/objects/descriptor-array.h#L108) |
| `LookupIterator::LookupIterator` / `LookupIterator::Next` | [`src/objects/lookup-inl.h:27`](../../../v8/src/objects/lookup-inl.h#L27) / [`src/objects/lookup.cc:79`](../../../v8/src/objects/lookup.cc#L79) |
| `Object::GetProperty` / `Object::SetProperty` | [`src/objects/objects.cc:1332`](../../../v8/src/objects/objects.cc#L1332) / [`src/objects/objects.cc:2389`](../../../v8/src/objects/objects.cc#L2389) |
| `LoadIC::UpdateCaches` | [`src/ic/ic.cc:1013`](../../../v8/src/ic/ic.cc#L1013) |
| `KeyedStoreIC::Store` | [`src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044) |
| `StoreIC::UpdateCaches` | [`src/ic/ic.cc:2391`](../../../v8/src/ic/ic.cc#L2391) |
| `ElementsAccessorBase` | [`src/objects/elements.cc:665`](../../../v8/src/objects/elements.cc#L665) |
| `FeedbackVector` | [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) |
| `Heap::CollectGarbage` / `Heap::PerformGarbageCollection` | [`src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339) / [`src/heap/heap.cc:2096`](../../../v8/src/heap/heap.cc#L2096) |
| `Heap::Scavenge` / `Heap::MarkCompact` | [`src/heap/heap.cc:2443`](../../../v8/src/heap/heap.cc#L2443) / [`src/heap/heap.cc:2390`](../../../v8/src/heap/heap.cc#L2390) |
| `Heap::CollectAllGarbage` | [`src/heap/heap.cc:1159`](../../../v8/src/heap/heap.cc#L1159) |
| `MarkCompactCollector::CollectGarbage` / `MarkLiveObjects` | [`src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525) / [`src/heap/mark-compact.cc:2507`](../../../v8/src/heap/mark-compact.cc#L2507) |
| `ConcurrentMarking::Run` | [`src/heap/concurrent-marking.cc:297`](../../../v8/src/heap/concurrent-marking.cc#L297) |
| `Sweeper::StartSweeping` | [`src/heap/sweeper.cc:314`](../../../v8/src/heap/sweeper.cc#L314) |
| `IncrementalMarking::Start` | [`src/heap/incremental-marking.cc:137`](../../../v8/src/heap/incremental-marking.cc#L137) |
| `BUILTIN_LIST_BASE_TIER0` / `BUILTIN_LIST` | [`src/builtins/builtins-definitions.h:82`](../../../v8/src/builtins/builtins-definitions.h#L82) / [`src/builtins/builtins-definitions.h:2044`](../../../v8/src/builtins/builtins-definitions.h#L2044) |
| `Builtins::InitializeIsolateDataTables` | [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448) |
| `CodeStubAssembler::HandleBreakOnNode` | [`src/codegen/code-stub-assembler.cc:97`](../../../v8/src/codegen/code-stub-assembler.cc#L97) |
| `int main`（torque 编译器） | [`src/torque/torque.cc:104`](../../../v8/src/torque/torque.cc#L104) |
| `ImplementationVisitor` | [`src/torque/implementation-visitor.h:449`](../../../v8/src/torque/implementation-visitor.h#L449) |
| `CSAGenerator` | [`src/torque/csa-generator.h:14`](../../../v8/src/torque/csa-generator.h#L14) |
| `int main`（mksnapshot） | [`src/snapshot/mksnapshot.cc:225`](../../../v8/src/snapshot/mksnapshot.cc#L225) |
| `CodeSerializer::Serialize` | [`src/snapshot/code-serializer.cc:87`](../../../v8/src/snapshot/code-serializer.cc#L87) |
| `WasmEngine::SyncCompile` | [`src/wasm/wasm-engine.cc:651`](../../../v8/src/wasm/wasm-engine.cc#L651) |
| `DecodeWasmModule` | [`src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) |
| `LiftoffCompiler` | [`src/wasm/baseline/liftoff-compiler.cc:708`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L708) |
| `TurboshaftGraphBuildingInterface` | [`src/wasm/turboshaft-graph-interface.cc:218`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L218) |
| `TriggerTierUp` | [`src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581) |
| `RegExpImpl::CompileIrregexpFromSource` | [`src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100) |
| `JsonParser<Char>::Parse` | [`src/json/json-parser.cc:2413`](../../../v8/src/json/json-parser.cc#L2413) |
| `JSRegExp` / `JSRegExp::New` | [`src/objects/js-regexp.h:31`](../../../v8/src/objects/js-regexp.h#L31) / [`src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156) |
| `ProcessorImpl::FromStringClassic` / `ProcessorImpl::ToString` | [`src/bigint/fromstring.cc:14`](../../../v8/src/bigint/fromstring.cc#L14) / [`src/bigint/tostring.cc:559`](../../../v8/src/bigint/tostring.cc#L559) |
| `StringToDouble` | [`src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953) |
| `Debug::Break` / `Debug::PrepareStep` / `Debug::SetBreakPointForScript` | [`src/debug/debug.cc:792`](../../../v8/src/debug/debug.cc#L792) / [`src/debug/debug.cc:1632`](../../../v8/src/debug/debug.cc#L1632) / [`src/debug/debug.cc:1188`](../../../v8/src/debug/debug.cc#L1188) |
| `V8InspectorImpl::contextCreated` | [`src/inspector/v8-inspector-impl.cc:296`](../../../v8/src/inspector/v8-inspector-impl.cc#L296) |
| `SamplingEventsProcessor::Run` | [`src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308) |
| `NewDefaultPlatform` | [`src/libplatform/default-platform.cc:49`](../../../v8/src/libplatform/default-platform.cc#L49) |
| `StandardTestRunner` | [`tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69) |
| `TestSuite` | [`tools/testrunner/local/testsuite.py:244`](../../../v8/tools/testrunner/local/testsuite.py#L244) |
| `v8_executable("d8")` | [`BUILD.gn:9197`](../../../v8/BUILD.gn#L9197) |
| `Isolate::Throw` / `Isolate::ThrowAt` | [`src/execution/isolate.cc:2776`](../../../v8/src/execution/isolate.cc#L2776) / [`src/execution/isolate.cc:2577`](../../../v8/src/execution/isolate.cc#L2577) |
| `v8::TryCatch::TryCatch` | [`src/api/api.cc:3007`](../../../v8/src/api/api.cc#L3007) |
| `HandleScope::HandleScope` | [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) |
| `WorkerThread::Run` | [`src/libplatform/worker-thread.cc:22`](../../../v8/src/libplatform/worker-thread.cc#L22) |

> 上表 100% 经 `docs/verify_anchors.py` 实测（脚本在 §4.1 的 `docs/` 目录下，见 `_seed-anchors.md`）。

---

## 四、文档契约（**强制**）

### 4.1 目录与文件命名

```
source_learn/v8/
├── plan/
│   ├── 00-execution-plan.md        # 本文件（总控维护）
│   ├── 01-contract.md              # 流程边界 + handoff 锚点（冻结，总控维护）
│   ├── 02-agent-prompts.md         # 14 个子 Agent 的完整提示词（总控维护）
│   └── 03-run-log.md               # 执行日志：批次、耗时、偏差、修订（总控维护）
└── docs/
    ├── INDEX.md                    # 总索引 + 阅读路径 + 衔接图（全部完成后写）
    ├── _audit.md                   # 锚点校验报告（脚本生成）
    ├── verify_anchors.py           # 锚点机械校验脚本（零依赖）
    ├── _seed-anchors.md            # 规划期已实测的 67 条种子锚点（可直接引用）
    └── NN-<topic>.md               # 14 份流程文档，命名严格对应 §1.4
```

- 编号 `NN` 与流程 ID 一一对应，**不许改号**；新增流程只能占 15 之后。
- 子 Agent **只写 `docs/` 下自己那一份文件**，不得改 `plan/`、不得改他人文档。
- 对某个源码目录的追加提问（rules.md 第 2 条）：结果落到 `docs/q-<主题>.md`，并在 `INDEX.md` 加一行。

### 4.2 front-matter（第一行开始，字段一个不能少）

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: flow-xxx
status: done                 # pending | running | done | blocked
confidence: high             # high | medium | low
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:  ["src/...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号 @ src/xxx.cc:123"
exit_anchor:  "符号 @ src/yyy.cc:456"

handoff:
  - peer: FLOW-0Y
    direction: out           # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "符号 @ src/zzz.cc:789"

unverifiable: ["无法编译验证（本树无 build/ 与 out/）", "..."]
open_questions: ["未查实的写这里，不要猜"]
---
```

### 4.3 正文骨架（每份必须齐这 7 节）

1. **一句话总览** —— 这条流程从哪个符号进、到哪个符号出，跨了几层。
2. **时序图** —— mermaid `sequenceDiagram`/`flowchart`，节点用**真实符号名**。
3. **分阶段正文** —— 每阶段四段式：**做什么 / 关键锚点 / 为什么这么设计 / 常见误解**。
4. **锚点表** —— 铁律格式（见下），**至少 12 条**。
5. **多实现说明** —— V8 特有的"同一功能多份实现"，必须写清本文覆盖哪几条、哪条不覆盖及原因。
6. **与其他流程的衔接** —— 只允许用 §3 的 `anchor_id`。
7. **open_questions** —— 查不到就写这里，**禁止用"应该/通常"补齐**。

锚点表格式：

```
| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `TieringManager::OnInterruptTick` | `src/execution/tiering-manager.cc:602` | 分层判定入口 |
```

**行号规则**：必须是 `grep -n` 实测；符号名必须出现在该行 ±1 行内。

### 4.4 质量红线

| 红线 | 判定 |
| --- | --- |
| 编造行号或符号 | 一票否决，`_audit.md` 列出失败项 |
| 用推测代替"查不到" | 必须移入 `open_questions` |
| 声称"编译过/跑过/测过" | 一票否决（本树无 `build/`、无 `out/`、无 d8） |
| 把 `experimental/` 当主产品行为 | 一票否决 |
| 自创 handoff anchor | 一票否决 |
| 改 `plan/` 或他人文档 | 一票否决 |
| 只写一层不写跨层（FLOW-05 只写 TurboFan、FLOW-09 只写 Scavenge） | 视为未完成 |

---

## 五、子 Agent 通用约束（每条提示词重复一遍）

1. **只读源码，只写 `docs/` 里自己那一份。** 禁止 `git checkout/commit/stash/clean`，禁止改源仓库任何文件。
2. **禁止编译/构建/运行**：本树无 `build/`、无 `buildtools/`、无 `out/`、无 `third_party/icu`、`zlib`。
   `gn gen` / `ninja` / `tools/dev/gm.py` / `tools/run-tests.py` **一律不许执行**（会失败并污染工作区）。
3. **可用工具**：`grep -n`、`git log -S`、`git blame -L`、`git show`（历史完整，10.7 万提交可用）；
   `python3` 仅用于跑 `verify_anchors.py`。
4. **先查 `docs/` 再读 `src/`**：仓库自带 103 篇设计文档（`docs/compiler/`、`docs/heap/`、`docs/wasm/`…），
   它们多数与 `src/` 同步；**但必须以 `src/` 为准**，发现文档与代码冲突时在正文标注「`docs/` 与代码不一致，实测为 X」。
5. **大文件用法**：`src/compiler/turboshaft/operations.h`(11489)、`src/codegen/code-stub-assembler.cc`(22060)、
   `src/maglev/maglev-graph-builder.cc`(18239)、`src/wasm/interpreter/wasm-interpreter.cc`(13738)、
   `src/api/api.cc`(12715)、`src/maglev/maglev-ir.h`(12658)、`src/compiler/backend/x64/code-generator-x64.cc`(9488) 等，
   **必须先 `grep -n` 定位再按 offset 读片段**，不要整文件读。
6. **架构范围**：只写 `x64`（必要时对照 `arm64`）。`ia32/arm/mips64/ppc/riscv/s390/loong64` 只在
   "架构相关差异"一句话带过，不展开——`src/codegen/` 有 10 个架构子目录，全写会写不动。
7. **完成标志**：回报 ≤200 字摘要，含文档路径、锚点条数、`verify_anchors.py` 通过率、
   `unverifiable` 条数、`open_questions` 条数、与契约不符之处。

---

## 六、执行步骤

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| S0 | 摸底：体量、版本、树完整性、种子锚点（**已完成**） | 本计划 §一/§二/§三 |
| S1 | 冻结 `01-contract.md` 与 `02-agent-prompts.md` | 两份 plan 文档 |
| S2 | 写 `docs/verify_anchors.py` + `docs/_seed-anchors.md` 并自测 67/67 | 校验脚本 + 种子锚点 |
| S3 | 第 1 批：并发 4 个 Agent（FLOW-01/02/07/13） | 4 份 docs |
| S4 | 总控核对：脚本跑 4 份 + handoff 复核，偏差写 `03-run-log.md` | 核对记录 |
| S5 | 第 2 批：并发 4 个（FLOW-03/04/09/14） | 4 份 docs |
| S6 | 第 3 批：并发 4 个（FLOW-05/06/08/10） | 4 份 docs |
| S7 | 第 4 批：并发 2 个（FLOW-11/12） | 2 份 docs |
| S8 | 全量校验：`verify_anchors.py` 全跑 → `_audit.md`；失败项回退对应 Agent 修 | 校验报告 |
| S9 | 写 `docs/INDEX.md`（衔接图 + 按场景阅读路径），交付 | 总索引 |

**回退策略**：某 Agent 锚点失败率 > 5%，或只写一层（跨层证据缺失），总控打回重写对应章节；
**不新增 Agent、不拆分**，避免编号漂移。

---

## 七、验收标准

- [ ] `docs/` 下 14 份流程文档齐全，编号与 §1.4 严格一致
- [ ] 每份 front-matter 字段齐全，`source_rev` 均为 `db3346ac740`
- [ ] `verify_anchors.py --strict`（**零漂移**）全量通过率 100%（不接受"另 N 条需人工复核"）
      —— 第 2 批实测证明 ±1 漂移窗口会放过真实 off-by-one（一次抓出 11 处），故升级为标准
- [ ] 至少 8 条流程（02/03/04/05/06/09/11/14）同时给出"上层 API/字节码"与"底层 C++/机器码"两侧锚点
- [ ] `unverifiable` 集中在三处：**不能编译运行**、**ICU/third_party 缺失**、**平台相关汇编未展开**
- [ ] `docs/INDEX.md` 含衔接图 + 按场景阅读路径（"我想懂为什么 JS 变快"/"我想改 builtin"/"我想查 GC 卡顿"）
- [ ] `plan/03-run-log.md` 记录批次、每 Agent 偏差与契约修订
