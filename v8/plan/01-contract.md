---
doc_id: CONTRACT
title: V8 源码探索流程契约
owner: lead
status: frozen                     # frozen | revised
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
frozen_at: 2026-12-07
revision: 1
---

# 流程梳理契约（01-contract.md）

> 本文件在任何子 Agent 启动**之前**冻结，子 Agent 不得修改。
> 修订只能由总控（lead）进行，每次修订在本文件末尾追加「修订记录」并在 `03-run-log.md` 留痕。
> 行号基准：HEAD `db3346ac740`（2026-12-02），已用 `docs/verify_anchors.py` 校验。

---

## 一、14 条流程的边界（scope_in / scope_out）

每条给出：**入口符号**、**出口符号**、**必须覆盖的代码区**、**明确排除区**、
**必答问题**。超出 scope 即视为越界。

### FLOW-01 解析：源码 → AST（`flow-parsing` → `01-parsing-pipeline.md`）

- **scope_in**：`src/parsing/`（scanner / preparser / parser / parser-base / parse-info / rewriter / ast-value-factory）
  → `src/ast/`（ast.h 的 `FunctionLiteral`、scopes.h 的 `Scope`/`DeclarationScope`、ast-value-factory）
  → 惰性解析（`docs/parsing/lazy-parsing-and-preparser.md`）→ 语法错误与 `Scanner::Next` 的 token 流
  → `ParseInfo` 承担什么（哪些状态跨阶段共享）→ parse tasks（后台解析）与主线程解析的分界。
- **scope_out**：字节码生成（FLOW-04）、builtins 的 `.tq/.js` 如何被当脚本编译（FLOW-03 只提边界）。
- **entry_anchor**：[`PreParser::PreParseProgram @ src/parsing/preparser.cc:64`](../../../v8/src/parsing/preparser.cc#L64)
- **exit_anchor**：[`FunctionLiteral @ src/ast/ast.h:2343`](../../../v8/src/ast/ast.h#L2343)
- **必答问题**：一个函数体在什么条件下**不**被完整解析？preparser 与 parser 如何保证"跳过的部分不改变作用域结论"？
  `Parser::ParseProgram` 到 `ParseFunctionLiteral` 之间，`Scope` 链是什么时候建的？

### FLOW-02 启动：d8 → Platform → Isolate → Context（`flow-boot` → `02-startup-and-isolate.md`）

- **scope_in**：`src/d8/d8.cc`（`Shell::Main` → 参数/flag 处理 → `Isolate::New`）→ `src/init/v8.cc`
  （`V8::InitializePlatform` / `V8::Initialize`）→ `src/libplatform/`（`NewDefaultPlatform`、task runner、worker）
  → `src/api/api.cc` `Isolate::New` → `src/execution/isolate.cc` `Isolate::Allocate`/`Isolate::Init`
  → `src/init/bootstrapper.cc`（`CreateEnvironment`/`Genesis::CreateRoots`/`InitializeGlobal`）
  → `src/api/api.cc` `Context::New` → 首个脚本执行的入口。
- **scope_out**：snapshot 的序列化细节（FLOW-13）、builtins 的生成细节（FLOW-03）、GC 内部（FLOW-09）。
- **entry_anchor**：[`int Shell::Main @ src/d8/d8.cc:8651`](../../../v8/src/d8/d8.cc#L8651)
- **exit_anchor**：[`Context::New @ src/api/api.cc:6868`](../../../v8/src/api/api.cc#L6868)
- **必答问题**：`V8::InitializePlatform` 与 `V8::Initialize` 谁必须在谁之前，顺序被什么约束？
  Isolate 初始化时"从快照反序列化"和"现场建堆"的分叉点在哪一行？`Genesis` 到底造了什么？

### FLOW-03 Builtins：Torque / CSA / C++ / 汇编（`flow-builtins` → `03-builtins-and-torque.md`）

- **scope_in**：`src/builtins/builtins-definitions.h`（`BUILTIN_LIST*` 宏族如何组织）→ `src/builtins/*.tq`
  （157 个 Torque 文件）与 `src/torque/`（`main`、`ImplementationVisitor`、`CSAGenerator`）
  → `src/builtins/*.cc`（CSA builtins `TF_BUILTIN`、C++ builtins `BUILTIN`、平台汇编 `Generate_*`）
  → `src/codegen/code-stub-assembler.{h,cc}` 的定位 → builtins 在启动时被编译/反序列化的时机
  → 选 3 个样板打通：`Array.prototype.map`（Torque）、一个 `TF_BUILTIN`、一个 `Generate_*` 汇编 builtin。
- **scope_out**：后端指令选择/寄存器分配（FLOW-06）、runtime 函数的实现（本流程只讲"何时调 runtime"）。
- **entry_anchor**：[`BUILTIN_LIST_BASE_TIER0 @ src/builtins/builtins-definitions.h:82`](../../../v8/src/builtins/builtins-definitions.h#L82)
- **exit_anchor**：[`Builtins::InitializeIsolateDataTables @ src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448)
- **必答问题**：四种 builtin 写法各自解决什么问题、能否互换？`.tq` 到 C++ 是编译期还是构建期？
  `TF_BUILTIN` 与 C++ `BUILTIN` 在"能不能被优化器内联"上的差别是什么？

### FLOW-04 编译与执行：Ignition + 调用栈 + 异常（`flow-interpreter` → `04-ignition-and-execution.md`）

- **scope_in**：`src/codegen/compiler.cc`（`Compile`/`CompileLazy`/`GetSharedFunctionInfoForScript`）
  → `src/interpreter/`（`BytecodeGenerator::GenerateBytecode`、`BytecodeArray` 构建、bytecode handlers
  `interpreter-generator.cc`、`InterpreterEntryTrampoline`）→ `src/execution/execution.cc` `Execution::Call`
  → `src/execution/frames.{h,cc}` 的帧族与栈回溯 → `src/execution/isolate.cc` `Isolate::Throw`
  → `src/api/api.cc` `TryCatch` → microtask（`MicrotaskQueue::RunMicrotasks`）的时机。
- **scope_out**：优化编译器（FLOW-05）、调试器断点协议（FLOW-12 只提边界）。
- **entry_anchor**：[`BytecodeGenerator::GenerateBytecode @ src/interpreter/bytecode-generator.cc:1788`](../../../v8/src/interpreter/bytecode-generator.cc#L1788)
- **exit_anchor**：[`InterpreterCompilationJob::ExecuteJobImpl @ src/interpreter/interpreter.cc:172`](../../../v8/src/interpreter/interpreter.cc#L172)
- **必答问题**：一个函数第一次被调用时，`SharedFunctionInfo` 里到底有什么、缺什么（什么时候才编译字节码）？
  `InterpreterEntryTrampoline` 为什么必须存在？异常从 C++ 帧穿到 JS 帧靠谁？

### FLOW-05 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft（`flow-optimizing` → `05-tiering-and-compilers.md`）

- **scope_in**：`src/execution/tiering-manager.cc`（interrupt budget、`Optimize`、Maglev/TurboFan 决策）
  → `src/baseline/`（Sparkplug）→ `src/maglev/`（`MaglevCompiler::Compile`、graph builder、code generator）
  → `src/compiler/pipeline.cc`（TurboFan 的 `PipelineImpl::CreateGraph`/`OptimizeTurbofanGraph`）
  → `src/compiler/turboshaft/`（Turboshaft 的 pipeline 与 reducer 结构、与 TurboFan 的关系）
  → `src/deoptimizer/`（为什么优化会失败、deopt 怎么回退）→ 后台编译与并发（`docs/compiler/concurrency-and-background-compilation.md`）。
- **scope_out**：后端的指令选择/寄存器分配/发射（FLOW-06）、IC 的反馈收集机制（FLOW-07）。
- **entry_anchor**：[`TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)
- **exit_anchor**：[`PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884)
- **必答问题**：三层（Sparkplug/Maglev/TurboFan）的触发阈值分别由谁、在什么信号上决定？
  Turboshaft 与 TurboFan 是替代关系还是并存？一次 deopt 之后函数的"层级"会退到哪？

### FLOW-06 机器码后端：指令选择 → 寄存器分配 → 发射（`flow-backend` → `06-codegen-backend.md`）

- **scope_in**：`src/compiler/backend/`（`instruction-selector.{h,cc}`、`instruction-scheduler`、
  `register-allocator`、`code-generator`、`x64/code-generator-x64.cc`）→ `src/codegen/` 的 macro assembler
  与 `Assembler`（`assembler-x64.cc`）→ `src/codegen/` 的 safepoint/source-position/trap 元数据
  → builtins 的 `CodeStubAssembler` 怎样复用同一后端 → 代码空间的分配/写保护（与 FLOW-08 交界）。
- **scope_out**：优化图的构造（FLOW-05）、对象的运行时语义（FLOW-07）。
- **entry_anchor**：[`InstructionSelector @ src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403)
- **exit_anchor**：[`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
- **必答问题**：图（Turboshaft/TurboFan）到 `InstructionSequence` 之间的中间表示是什么？
  寄存器分配为什么必须在指令选择之后？safepoint 表供谁消费？

### FLOW-07 对象模型：Map / Descriptor / Elements / IC（`flow-objects` → `07-objects-and-ic.md`）

- **scope_in**：`src/objects/`（`map.cc` 的 transition tree、`descriptor-array`、`lookup.{cc,h}` 的 `LookupIterator`、
  `elements.cc` 的元素种类、`objects.cc` 的 `GetProperty`/`SetProperty`）→ `src/ic/`（`ic.cc` 的 LoadIC/StoreIC/KeyedStoreIC、
  反馈向量写入、handler configuration）→ `src/objects/feedback-vector` → 快/慢属性、内联缓存的多态/超态。
- **scope_out**：GC 如何搬运这些对象（FLOW-09）、指针压缩与沙箱（FLOW-08）。
- **entry_anchor**：[`Map::DeprecateTransitionTree @ src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707)
- **exit_anchor**：[`KeyedStoreIC::Store @ src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044)
- **必答问题**：`obj.x = 1` 第一次与第十次执行分别走了哪条路径？Map 的 transition tree 在什么条件下退化成
  dictionary mode？IC 的 megamorphic 判据是什么？

### FLOW-08 内存布局与安全：指针压缩 / 沙箱 / 句柄（`flow-sandbox` → `08-pointer-compression-and-sandbox.md`）

- **scope_in**：`src/sandbox/`（`sandbox.cc` 初始化、`external-pointer-table`、`code-pointer-table`、
  `cppheap-pointer-table`、`GLOSSARY.md`）→ 指针压缩（`docs/heap/pointer-compression.md`、`src/common/globals.h`）
  → `src/handles/`（`HandleScope`、`GlobalHandles`、`LocalHandles`、`TracedHandle`）→ `include/cppgc/` 的 C++ GC
  → 代码指针/外部指针为什么要间接寻址。
- **scope_out**：GC 的标记/清扫算法（FLOW-09）、具体漏洞（不在本次范围）。
- **entry_anchor**：[`Sandbox::Initialize @ src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)
- **exit_anchor**：[`Sandbox::InitializeDefaultOncePerProcess @ src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)
- **必答问题**：开启沙箱后一次 `obj->ptr` 的读要经过几次间接？`HandleScope` 的分配为什么能是 O(1)？
  指针压缩下"同一对象"的地址在 32 位与 64 位视图里怎么对应？

### FLOW-09 垃圾回收（`flow-gc` → `09-garbage-collection.md`）

- **scope_in**：`src/heap/` 全部主链路：`Heap::CollectGarbage`/`PerformGarbageCollection` → 新生代
  （`Heap::Scavenge`、`scavenger.cc`）→ 老生代（`Heap::MarkCompact`、`mark-compact.cc` 的 `MarkLiveObjects`、
  压缩 `compaction`）→ 并发标记（`concurrent-marking.cc`）与并发清扫（`sweeper.cc`）
  → 增量标记（`incremental-marking.cc`）→ 写屏障/读屏障与 remembered set → 分配路径与 `Factory`
  → `gc-nvp`/tracing 观测点。
- **scope_out**：对象布局本身（FLOW-07）、wasm 代码空间管理的细节（FLOW-11 只提交界）。
- **entry_anchor**：[`Heap::CollectGarbage @ src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339)
- **exit_anchor**：[`MarkCompactCollector::CollectGarbage @ src/heap/mark-compact.cc:525`](../../../v8/src/heap/mark-compact.cc#L525)
- **必答问题**：一次 minor GC 与一次 major GC 的触发条件分别是什么？"暂停"发生在哪几段、为什么有些阶段可以并发？
  老生代对象被压缩时，指向它的指针由谁更新？

### FLOW-10 内建子系统：RegExp / JSON / BigInt / 字符串 / 数字（`flow-substrates` → `10-regexp-json-bigint-strings.md`）

- **scope_in**：`src/regexp/`（`regexp-parser.cc` 的解析、`regexp.cc` 的 `CompileIrregexpFromSource/FromBytecode`、
  解释器与 native code 两条路、`docs/regexp/architecture.md`）→ `src/json/`（parser 与 stringifier）
  → `src/bigint/`（`fromstring`/`tostring`/乘法算法选择）→ `src/strings/`（Unicode、case、hash、builder）
  → `src/numbers/`（`StringToDouble`、`ieee754`、`hash-seed`）。
- **scope_out**：`src/objects/string*` 的对象层表示（FLOW-07 已有）、wasm 的数值（FLOW-11）。
- **entry_anchor**：[`RegExpImpl::CompileIrregexpFromSource @ src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100)
- **exit_anchor**：[`StringToDouble @ src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953)
- **必答问题**：正则什么时候被 JIT、什么时候留在解释器？`JSON.parse` 为什么能比 `eval` 快？
  BigInt 的乘/除算法在什么规模切换？

### FLOW-11 WebAssembly（`flow-wasm` → `11-webassembly.md`）

- **scope_in**：`src/wasm/`（`module-decoder.cc` 的 `DecodeWasmModule`、`module-compiler.cc` 的分层编译状态机、
  `baseline/liftoff-compiler.cc`、`turboshaft-graph-interface.cc`、`function-compiler.cc`、
  `module-instantiate.cc`、`wasm-engine.cc` 的 `SyncCompile`、`docs/wasm/`）→ wasm 与 JS 的类型/对象桥接
  → 分层（Liftoff → TurboFan/Turboshaft）触发（`TriggerTierUp`）→ 与 GC/代码空间的交界。
- **scope_out**：wasm 以外的 JS 优化（FLOW-05）、`experimental/` 里的 wasm 实验特性。
- **entry_anchor**：[`DecodeWasmModule @ src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78)
- **exit_anchor**：[`TriggerTierUp @ src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581)
- **必答问题**：wasm 编译为什么要"先 Liftoff 立刻可跑、再后台优化"？Liftoff 与 TurboFan 的输入是同一份字节码吗？
  wasm 实例化时哪些对象挂在 JS 堆上、哪些在 native 空间？

### FLOW-12 调试与观测：Debugger / Inspector / Profiler / Tracing（`flow-observability` → `12-debug-inspector-profiler.md`）

- **scope_in**：`src/debug/`（`Debug::Break`、`SetBreakPointForScript`、`PrepareStep`、`debug-evaluate`）
  → `src/inspector/`（`v8-inspector-impl.cc` 的 contextCreated、协议分派）→ `src/profiler/`
  （CPU profiler 的采样、heap snapshot、allocation tracking）→ `src/logging/`（`log.cc` 的 log 事件）
  → `src/tracing/` 与 `trace-event` 的埋点 → `--allow-natives-syntax` 与测试侧观测手段。
- **scope_out**：外部协议（CDP）在 Chromium 侧的实现、前端 DevTools。
- **entry_anchor**：[`Debug::Break @ src/debug/debug.cc:792`](../../../v8/src/debug/debug.cc#L792)
- **exit_anchor**：[`SamplingEventsProcessor::Run @ src/profiler/cpu-profiler.cc:308`](../../../v8/src/profiler/cpu-profiler.cc#L308)
- **必答问题**：断点落在"未编译的函数"上时会发生什么？优化帧上还能不能设断点、为什么？
  采样 profiler 拿到的是 PC 还是符号、符号化在哪一步做？

### FLOW-13 测试体系、构建与快照（`flow-build-test` → `13-testing-build-snapshot.md`）

- **scope_in**：`tools/testrunner/`（`standard_runner.py` 的 `StandardTestRunner`、`local/testsuite.py` 的
  `TestSuite`、22 个套件的 `testcfg.py`、18 个 `.status` 文件）→ `tools/dev/gm.py` 的构建/测试封装
  → `BUILD.gn` 的目标结构（`v8_executable("d8")`、`v8_static_library("v8_monolith")`、各目标组）
  → `src/snapshot/`（`mksnapshot` 的 `main`、`Snapshot::Create`、`Snapshot::Initialize`、code cache
  `CodeSerializer::Serialize`）→ `test/unittests`（gtest）→ fuzz 基建（`test/fuzzer`、`test/fuzzilli`）。
- **scope_out**：CI 平台配置、`infra/` 的 bot 配置细节。
- **entry_anchor**：[`StandardTestRunner @ tools/testrunner/standard_runner.py:69`](../../../v8/tools/testrunner/standard_runner.py#L69)
- **exit_anchor**：[`Snapshot::Create @ src/snapshot/snapshot.cc:406`](../../../v8/src/snapshot/snapshot.cc#L406)
- **必答问题**：改一处 `src/` 代码，最小可信验证集是什么？snapshot 里存了什么、为什么能"跳过 builtins 编译"？
  `v8_monolith` 与 `d8` 的依赖关系说明 V8 对外的最小可嵌入面是什么？

### FLOW-14 公共 API 与嵌入（`flow-embedding` → `14-public-api-and-embedding.md`）

- **scope_in**：`include/`（112 个头的分层：`v8-isolate.h`/`v8-context.h`/`v8-object.h`/`v8-script.h`/
  `v8-value-serializer.h`/`cppgc`）→ `src/api/api.cc` 的桥接层（`api-arguments`、`api-natives`）
  → 句柄与作用域在 API 层的体现（`HandleScope`/`Local`/`Persistent`/`Eternal`）
  → 平台抽象（`v8::Platform`、`src/libplatform/`）→ 版本与 ABI 稳定性（`docs/api.md`、`docs/version-numbers.md`）
  → `docs/embed.md` 的嵌入范式。
- **scope_out**：V8 内部实现细节（归各流程）、Node/Chromium 对 API 的使用方式。
- **entry_anchor**：[`Isolate::New @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)
- **exit_anchor**：[`Script::Run @ src/api/api.cc:1997`](../../../v8/src/api/api.cc#L1997)
- **必答问题**：`Local<T>` 为什么不能跨 `HandleScope`？`Persistent` 与 `Eternal` 的差别是什么（谁负责清理）？
  哪些 API 是"公开稳定"的、哪些带 `V8_DEPRECATE`/`V8_EXPORT_PRIVATE`？

---

## 二、冻结的跨流程接口锚点

见 `00-execution-plan.md` §3（同一张表，以该表为准，此处不重复）。补充规则：
子 Agent 若发现某 handoff 的 `to` 行号失效，**不要自行改契约**，在回报中标注
「契约行号偏移，实测为 X」，由总控统一修订。

---

## 三、文档 front-matter 与正文骨架

见 `00-execution-plan.md` §4.2 / §4.3 / §4.4。三者效力等同本契约。

---

## 四、路径书写规范（V8 特有）

1. **一律相对 `source_root`**：`src/execution/tiering-manager.cc`、`include/v8-script.h`、
   `test/mjsunit/testcfg.py`、`tools/dev/gm.py`。禁止绝对路径、禁止 `./` 前缀。
2. **行号用 `:N`**（单个）或 `:N-M`（跨行），不加 `L` 前缀、不加 `#`。
   锚点表写成 `` `符号` | `路径:行号` ``；正文链接写成 `[文件](路径#L12-L20)`。
3. **符号写全名**：`TieringManager::OnInterruptTick`、`v8::Isolate::New`、`RegExpImpl::CompileIrregexpFromSource`。
   重载多时补参数特征（`Heap::CollectGarbage(GarbageCollectionReason)`）。宏写成 `BUILTIN_LIST_BASE_TIER0`。
4. **架构标注**：架构相关代码必须写 `(x64)` 后缀，例如 `Builtins::Generate_InterpreterEntryTrampoline (x64)`。
   不写后缀的默认是架构无关。
5. **flag 写法**：V8 flag 用反引号原样写，如 `--allow-natives-syntax`、`--trace-turbo`、`--jitless`。
6. **`docs/` 与 `src/` 冲突时**：正文写「`docs/heap/garbage-collection.md` 描述为 X，
   但 [`src/heap/heap.cc:1339`](../../../v8/src/heap/heap.cc#L1339) 实测为 Y」，以代码为准。

---

## 五、禁止事项

- 禁止修改 `/home/edwin/SourceCode/v8` 下任何文件（**只读**）。
  临时文件写 `/tmp` 并在结束时删除。
- 禁止 `git checkout` / `git commit` / `git stash` / `git clean` / `git switch` / `git worktree`。
- **禁止构建与执行**：不许跑 `gn gen`、`ninja`、`tools/dev/gm.py`、`tools/run-tests.py`、`d8`、
  任何 `vpython`/`python` 测试脚本。本树**没有** `build/`、`buildtools/`、`out/`，
  跑了必然失败并可能产生垃圾目录。唯一允许执行的脚本是 `docs/verify_anchors.py`。
- 禁止引用网上博客、v8.dev 网页、模型记忆作为锚点；**只用本树代码 + 本树 `docs/` + `git log`**。
- 禁止把 `unverifiable`（尤其"运行时表现"、"性能数字"）写成陈述句。
- 禁止把 `experimental/` 的行为当作主产品行为陈述。
- 禁止把 `third_party/` 里的实现（ICU、zlib、boringssl 等）当作可探索对象——本树多数缺源码。

---

## 六、修订记录

| 版本 | 日期 | 修订人 | 内容 |
| --- | --- | --- | --- |
| v1 | 2026-12-07 | lead | 首版冻结：14 条流程边界、19 个 handoff 锚点、~100 条补充锚点、文档契约与路径规范 |

---

## 七、修订追加（v1.1，2026-12-07，第 1 批后）

> 按 §二「补充规则」由总控统一修订，子 Agent 不得自行修改。

| # | 位置 | 原描述 | 修订为 | 依据 |
| --- | --- | --- | --- | --- |
| R1 | FLOW-02 d8 的 Isolate 数量 | 「两处 `Isolate::New`（:6817、:8912）」 | **4 处**：:6817（`--isolate` 子线程，`SourceGroup::ExecuteInThread`）、:7150（Web Worker，`Worker::ExecuteInThread`）、:8912（主 Isolate）、:9047（`--cache=code` 临时 Isolate） | `flow-boot` 实测，第 1 批 |

**未修订但需下游注意的勘误（源码树自带 `docs/` 的错误，子 Agent 一律以 `src/` 为准并在正文注明）**

| # | 文件 | 错误 | 实测 |
| --- | --- | --- | --- |
| E1 | `docs/parsing/lazy-parsing-and-preparser.md` | 引用 `MustEagerlyCompile`、`track_unresolved_variables_` | 全树 0 命中，符号不存在 |
| E2 | 同上 | 称 `SkipFunction` 调 `RestoreScopeAllocationData` | 实际在 `Analyze`（[`src/ast/scopes.cc:813`](../../../v8/src/ast/scopes.cc#L813)） |
| E3 | 同上 | 称一元 `+` 触发 eager 编译 | 代码只有 `(`（[`src/parsing/parser.cc:2283`](../../../v8/src/parsing/parser.cc#L2283)）与 `!`（`:3811`） |
| E4 | `docs/runtime/hidden-classes-and-ics.md` | IC 状态 4 态 | `InlineCacheState`（[`src/common/globals.h:1968`](../../../v8/src/common/globals.h#L1968)）**8 态** |
| E5 | `docs/objects/fields-and-elements.md` | Double 字段易致 map 废弃 | `MightCauseMapDeprecation()`（[`src/objects/property-details.h:141`](../../../v8/src/objects/property-details.h#L141)）对 Double 返回 **false** |
| E6 | [`src/parsing/rewriter.h:30`](../../../v8/src/parsing/rewriter.h#L30) 注释 | "scopes have been analyzed" | 实际 Rewrite（[`parser.cc:937`](../../../v8/src/parsing/parser.cc#L937)）**先于** Analyze，注释自 2010 年陈旧 |

> 这些勘误**不改变**任何流程边界或 handoff 锚点，只是提醒后续 Agent：看到 `docs/` 与代码冲突时按契约 §四.6 处理。

### 7.1 续：E7–E13（第 2 批实测补充）

| # | 文件 | 错误 | 实测 |
| --- | --- | --- | --- |
| E7 | `docs/heap/garbage-collection.md:14`、`marking-and-sweeping.md:3`、`heap-overview.md:74-75` | 仍描述 **MinorMS** 收集器（`MinorMarkSweepCollector` / `PagedNewSpace` / `SemiSpaceNewSpace` / `minor-mark-sweep.h`） | 符号**全树 0 命中**。根因：提交 `0db5119fa7a [heap] Remove MinorMS collector`（2026-12-03）已在 HEAD 祖先链上（距 HEAD 80 提交）。**本树最严重的一处文档失效** |
| E8 | `docs/heap/compaction.md` | 引用 `v8_flags.max_compaction_pages` | 该 flag **全树 0 命中** |
| E9 | `docs/heap/marking-and-sweeping.md:46` | 称 `kChunkSize` 为 32KB | 实测 `kMaxRegularHeapObjectSize = 1<<(18-1) = 128KB`（x64） |
| E10 | `docs/runtime/`（异常相关） | `pending_exception` / `scheduled_exception` / `Isolate::FindHandler` / `PromoteScheduledException` / `BytecodeArray::LookupRange` / `LookupHandler` | 全树 0 命中；实际为 `ThreadLocalTop::exception_` + `Isolate::UnwindAndFindHandler` + `HandlerTable::LookupHandlerIndexForRange`（双槽已统一，见提交 `12203e0c46b`） |
| E11 | [`src/interpreter/interpreter.h:74-75`](../../../v8/src/interpreter/interpreter.h#L74-L75) 注释 | 称 `GetBytecodeHandler` 惰性反序列化 | 该语义已于 `f5ef9f363ae`(2018) 删除；且该函数**生产代码已无调用者** |
| E12 | [`include/v8-fast-api-calls.h:37`](../../../v8/include/v8-fast-api-calls.h#L37) 注释 | 引用 `CFunction::MakeWithFallbackSupport` | 全树仅此 1 处命中，**无定义**；`FastApiCallbackOptions`（`:461`）也无 `fallback` 成员 |
| E13 | `src/builtins/builtins-definitions.h` 相关 docs | `TFH_TSA` / `field-offsets.h` / `class-verifiers` / `objects-printer` / `*FromDSLAssembler` / `predeclaration-visitor` | 均 0 命中或名称已变（详见 `03-builtins-and-torque.md` §5.3） |

### 7.3 续：E17–E21（第 3 批后半实测补充）

| # | 文件/位置 | 错误 | 实测 |
| --- | --- | --- | --- |
| E17 | [`src/sandbox/sandbox.h:52`](../../../v8/src/sandbox/sandbox.h#L52) 类注释 ASCII 图 | 画 `32GB / 1TB / 32GB` 布局 | 实测 `kSandboxGuardRegionSize = 32GB + (kMaxSafeBufferSizeForSandbox + 1)` = **64GB**（[`include/v8-internal.h:301`](../../../v8/include/v8-internal.h#L301)）；源码注释与常量已脱节 |
| E18 | `src/sandbox/code-pointer-table.h`（**文件已删**） | 契约与 docs 仍引用 CPT | 提交 `bafbb8a8025 sandbox: Replace CPT with TPT`（2026-06-01，HEAD 祖先）已删除该文件；Code 改走 `TrustedPointerTable`（`src/sandbox/trusted-pointer-table.h`），调用点走 `JSDispatchTable`（`src/sandbox/js-dispatch-table.h`）。**src/ 内仍有 126 处 `CodePointerTable` 残留引用**（多为注释/wasm CPT） |
| E19 | `docs/runtime/tiering.md` | 引用 `FeedbackVector::interrupt_budget_for_maglev_`、`TieringState` 枚举、`kMaxOsrUrgency = 7` | 前两者全树 **0 命中**（实际 `FeedbackCell::interrupt_budget_` @ [`feedback-cell.h:70`](../../../v8/src/objects/feedback-cell.h#L70)、`TieringBuiltin` @ [`builtins.h:74`](../../../v8/src/builtins/builtins.h#L74)）；`kMaxOsrUrgency` 实测 **6**（[`feedback-vector.h:386`](../../../v8/src/objects/feedback-vector.h#L386)） |
| E20 | `docs/compiler/turboshaft/*.md`、`compiler-maglev.md` | 把 Turbolev 写成默认路径 | `--turbolev` 默认 **false**（[`src/flags/flag-definitions.h:1770`](../../../v8/src/flags/flag-definitions.h#L1770)）；默认走 TurboFan SoN 前端 → `CreateGraphFromTurbofan` → `OptimizeTurboshaftGraph`（[`src/compiler/pipeline.cc:806-826`](../../../v8/src/compiler/pipeline.cc#L806-L826)） |
| E21 | [`src/interpreter/interpreter-assembler.cc:1459`](../../../v8/src/interpreter/interpreter-assembler.cc#L1459) | `UpdateInterruptBudgetOnReturn` 像是活路径 | **全树无调用者**；预算减在 x64 entry trampoline（[`src/builtins/x64/builtins-x64.cc:1348-1351`](../../../v8/src/builtins/x64/builtins-x64.cc#L1348-L1351)），提交 `80ff72fab9c`「Move interrupt budget reduction from Return to function entry」佐证 |

### 7.4 关于「`--turboshaft` 默认 true 但 TurboFan 前端仍在」的重要澄清（供 FLOW-11/12 引用）

- `DEFINE_BOOL(turboshaft, true, "enable TurboFan's Turboshaft phases for JS")` @ [`src/flags/flag-definitions.h:1697`](../../../v8/src/flags/flag-definitions.h#L1697)
- `DEFINE_NEG_NEG_IMPLICATION(turboshaft, turbofan)` @ `:1700`（注释 @ `:1699`）
- 但 `src/compiler/pipeline.cc` 的默认路径是：`state_->pipeline.CreateGraph`（TurboFan SoN 前端，`:807`）
  → `OptimizeTurbofanGraph`（`:812`）→ `CreateGraphFromTurbofan`（`:817`）→ `OptimizeTurboshaftGraph`（`:824`）
  → `GenerateCodeFromTurboshaftGraph`（`:828`）。**只有 `v8_flags.turbolev` 为 true 时**才跳过 SoN 前端
  直接 `CreateGraphWithMaglev`（`:803`）。
- 全 `src/` 只有 2 处读 `v8_flags.turboshaft`（[`pipeline-data-inl.h:74`](../../../v8/src/compiler/pipeline-data-inl.h#L74)、[`js-intrinsic-lowering.cc:309`](../../../v8/src/compiler/js-intrinsic-lowering.cc#L309)），
  都不选前端。**结论**：Turboshaft 接管的是「图之后」的全部环节，TurboFan 的 SoN 前端仍在默认路径上。
  `--no-turboshaft` 能否退回纯 SoN 后端**需构建运行才能确认**，标 unverifiable。

### 7.2 续：E14–E16（第 3 批实测补充）

| # | 文件 | 错误 | 实测 |
| --- | --- | --- | --- |
| E14 | `docs/regexp/architecture.md:70-98` | 称默认「先字节码、后 tier-up」 | **相反**。`--regexp-tier-up-ticks` 默认 0（[`src/flags/flag-definitions.h:3504`](../../../v8/src/flags/flag-definitions.h#L3504)），`MarkedForTierUp()` 即 `ticks_until_tier_up()==0`（[`src/objects/js-regexp.cc:265-270`](../../../v8/src/objects/js-regexp.cc#L265-L270)），初始 ticks 写入 0（[`src/heap/factory.cc:4753-4755`](../../../v8/src/heap/factory.cc#L4753-L4755)）→ `ShouldProduceBytecode()`（[`js-regexp.cc:293`](../../../v8/src/objects/js-regexp.cc#L293)）恒 false → **首编即 native**。flag 注释 `:3487-3499` 明写 "The default is single-tier: compile directly to native code on first use"，提交 `4b2ab5e9cf5`（2026-07-06）佐证 |
| E15 | `docs/objects/strings.md:125` | 称 hash 是 SipHash-like + `heap()->HashSeed()` | 实测 `rapidhash`（[`src/strings/string-hasher-inl.h:59`](../../../v8/src/strings/string-hasher-inl.h#L59)），seed 来自 `HashSeed(ReadOnlyHeap::EarlyGetReadOnlyRoots(this))`（[`src/objects/string.cc:1870`](../../../v8/src/objects/string.cc#L1870)） |
| E16 | 多处 docs 假设 `PipelineData::InitializeInstructionSequence` / `InstructionSelector::ForTurbofan` 是活路径 | — | `InstructionSelector::ForTurbofan` 在 `src/` 内**零调用**（仅存于被 `#if 0` 关掉的 [`instruction-selector-unittest.cc:48`](../../../v8/test/unittests/compiler/backend/instruction-selector-unittest.cc#L48)，该文件仍列在 [`test/unittests/BUILD.gn:666`](../../../v8/test/unittests/BUILD.gn#L666)）；`InitializeInstructionSequence`（[`pipeline-data-inl.h:444`](../../../v8/src/compiler/pipeline-data-inl.h#L444)）全树**无调用者**。属遗留路径 |

