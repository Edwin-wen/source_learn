---
doc_id: FLOW-05
title: 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft（interrupt budget → 分层决策 → 四层产出 → deopt 回退）
owner: flow-optimizing
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/execution/tiering-manager.cc：interrupt budget 的额度计算（InterruptBudgetFor / ScaleInterruptBudget / kMaxInterruptBudget）、OnInterruptTick、MaybeOptimizeFrame、ShouldOptimize、Optimize、NotifyICChanged、首次升 Sparkplug 的判据 FirstTimeTierUpToSparkplug"
  - "src/runtime/runtime-internal.cc 的 4 个 BytecodeBudgetInterrupt 入口；src/interpreter/interpreter-assembler.cc 的 DecreaseInterruptBudget / UpdateInterruptBudget；src/interpreter/interpreter-generator.cc 的 JumpLoop handler（Ignition 侧 OSR 判据）"
  - "src/baseline/：BaselineCompiler（PreVisit/Visit 两遍、Build）、baseline.cc（CanCompileWithBaseline / GenerateBaselineCode）、baseline-batch-compiler、src/baseline/x64/ 的 budget 自减"
  - "src/maglev/：MaglevCompiler::Compile 的完整阶段序列、MaglevGraphBuilder::Build、StraightForwardRegisterAllocator、MaglevCodeGenerator::Assemble/Generate、MaglevCompilationJob 三阶段、MaglevConcurrentDispatcher"
  - "src/compiler/pipeline.cc：PipelineImpl::CreateGraph / OptimizeTurbofanGraph、PipelineCompilationJob::Prepare/Execute/Finalize、GenerateCodeFromTurboshaftGraph、TurboshaftAssemblerBuiltinCompilationJob / CodeAssemblerTurboshaftCompilationJob"
  - "src/compiler/turboshaft/：Pipeline（CreateGraphWithMaglev / CreateGraphFromTurbofan / OptimizeTurboshaftGraph / SelectInstructions / AllocateRegisters / AssembleCode）、TurboshaftPipelineKind、operations.h 的 Opcode/Operation、reducer-traits.h、assembler.h 的 reducer 栈、TurbolevFrontendPipeline / TurbolevGraphBuildingPhase"
  - "src/deoptimizer/：DeoptimizeFunction / DeoptimizeAll / DeoptimizeMarkedCode / DoComputeOutputFrames / DoComputeUnoptimizedFrame / DispatchBuiltinFor；src/objects/code.cc 的 SetMarkedForDeoptimization"
  - "src/objects/：code-kind.h（CodeKind 四层与谓词）、js-function.cc 的 RequestOptimization / SetInterruptBudget、feedback-vector.h 的 osr 状态、feedback-cell.h 的 interrupt_budget_"
  - "src/sandbox/js-dispatch-table-inl.h 的 SetTieringRequest 与 src/builtins/js-trampoline-assembler.cc 的 4 个 TieringBuiltin（延迟到下次调用才起编译）"
  - "src/compiler-dispatcher/optimizing-compile-dispatcher.cc：CompileTask::Run、TryQueueForOptimization、InstallOptimizedFunctions"
  - "flags（src/flags/flag-definitions.h）：--maglev / --turbofan / --turboshaft / --turbolev / --maglev-as-top-tier / --sparkplug / --baseline-batch-compilation / --use-osr / --maglev-osr / --invocation-count-for-* / --max-optimized-bytecode-size / --profile-guided-optimization"
scope_out:
  - "后端的指令选择规则、寄存器分配算法、发射细节与 x64 汇编（FLOW-06）；本文只提交界点 InstructionSelector / RegisterAllocator / CodeGenerator::AssembleCode"
  - "IC 的反馈收集、handler 选择与 megamorphic 判据（FLOW-07）；本文只把 FeedbackVector 当作分层输入"
  - "wasm 的分层（Liftoff → Turboshaft，FLOW-11）；本文只说明 JS 与 wasm 共用 Turboshaft 后端这一事实"
  - "snapshot 中的 code cache 与 mksnapshot 如何跳过 builtins 编译（FLOW-13）"
  - "非 x64 架构（ia32/arm/arm64/mips64/ppc/riscv/s390/loong64）的分层实现；仅在 OSR 处一句话对照 arm64"
  - "任何性能数字（本树无法构建运行，见 unverifiable）"
entry_anchor: "TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602"
exit_anchor:  "PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-EXEC-TO-TIERING"
    from: "Ignition/Sparkplug 的 JumpLoop 或函数入口把 FeedbackCell::interrupt_budget_ 减到负，跳进 runtime"
    to:   "TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-IC-TO-TIERING"
    from: "IC 状态变化后写回 FeedbackVector，并按需要延长 interrupt budget"
    to:   "FeedbackVector @ src/objects/feedback-vector.h:306"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-TIERING-TO-BACKEND"
    from: "Turboshaft 图进入指令选择，产生 InstructionSequence 后发射机器码"
    to:   "CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232"
  - peer: FLOW-12
    direction: out
    anchor_id: "H-TIERING-TO-DEBUG"
    from: "优化帧被标记失效后重建未优化帧，调试器/栈回溯看到的帧形态由此决定"
    to:   "Deoptimizer::DoComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:1718"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 gn/ninja/gm.py/d8/mksnapshot）"
  - "无法用 --trace-opt / --trace-deopt / --trace-maglev / --trace-turbo / --print-opt-code 观察真实的分层序列与真实 bailout 原因"
  - "无法运行 d8 触发真实 deopt，故「某段 JS 在第几次调用升到哪一层」只能按 flag 默认值与判据代码推断"
  - "v8_enable_maglev / v8_enable_sparkplug / v8_enable_turbofan / v8_enable_experimental_tsa_builtins 的**实际取值**由 BUILD.gn 的 declare_args 与构建参数决定；本文只能引用 BUILD.gn 里的声明与派生规则，无法确认发行构建取到哪一组"
  - "无法验证 concurrent recompilation 的线程数、任务调度顺序与 InstallOptimizedFunctions 的实际时机（只读代码里的 JobTask / 队列结构）"
  - "无法测量或验证任何耗时、加速比、代码体积、内存占用数字；本文一律不写"
open_questions:
  - "TieringManager::Baseline(Tagged<JSFunction>, OptimizationReason) 在 src/execution/tiering-manager.h:58 有声明，但全树搜索不到定义、也搜索不到调用者（Baseline 一词在该 .cc 内只出现在 CanCompileWithBaseline / Compiler::CompileBaseline 等其它符号上）。它是遗留声明还是由宏生成，本树读不出来"
  - "PipelineImpl::AllocateRegisters(CallDescriptor*, bool)、PipelineImpl::FinalizeCode(bool)、PipelineImpl::CommitDependencies(Handle<Code>) 在 src/compiler/pipeline.cc:184 / :188 / :191 有声明，但全树无定义（与契约 E16「PipelineData::InitializeInstructionSequence / InstructionSelector::ForTurbofan 是死路径」同类）。这三个声明究竟是等待删除还是由模板实例化提供，需要编译或链接才能判定，本树不可得"
  - "src/maglev/maglev-code-generator.cc 直接 include 了 src/compiler/backend/instruction.h 并复用 compiler::AllocatedOperand / InstructionOperand（src/maglev/maglev-regalloc-data.h:76、src/maglev/maglev-ir.h:10489），但 Maglev 并不构造 InstructionSequence、也不跑 backend 的 RegisterAllocator。这种「复用操作数表示、不复用后端管线」的分界是否为长期设计意图，代码里没有注释说明"
  - "docs/runtime/tiering.md 说 OSR 的 `osr_urgency` 为「3-bit，0..kMaxOsrUrgency=7」，但 src/objects/feedback-vector.h:386 实测 kMaxOsrUrgency = 6，且 OsrUrgencyBits 占 3 位。是文档笔误还是位域留了一档保留值，代码里未说明"
  - "docs/runtime/tiering.md 引用 FeedbackVector::interrupt_budget_for_maglev_，该符号全树 0 命中；Maglev 的 budget 实际读写的是 FeedbackCell::interrupt_budget_（src/objects/feedback-cell.h:70）。文档是旧版本残留还是另有别名，需查历史提交才能定论，本文只按代码写"
  - "docs/compiler/turboshaft/compiler-turboshaft.md 把 Turbolev 画成 Default、把 Sea-of-Nodes 画成 --no-turbolev，而 src/flags/flag-definitions.h:1770 实测 --turbolev 默认 false。两者冲突，本文以代码为准；文档作者是否预期很快翻默认值，无从判断"
  - "--no-turboshaft 在本树无法真正关闭 Turboshaft 管线：src/ 内只有 2 处读取 v8_flags.turboshaft（src/compiler/pipeline-data-inl.h:74、src/compiler/js-intrinsic-lowering.cc:309），都不参与选择 frontend。是否存在未提交的清理分支或构建期开关，本树看不到"
  - "deopt 之后究竟回到 Ignition 还是 Sparkplug：DoComputeUnoptimizedFrame 只给出 Builtin::kInterpreterEnterAtBytecode / kInterpreterEnterAtNextBytecode（src/deoptimizer/deoptimizer.cc:2082），而注释同时写着「For baseline frames, the PC will be a builtin to convert the interpreter frame to a baseline frame」。代码里没有在 deopt 侧直接选 baseline 入口的分支，实际回哪个层依赖 interpreter entry trampoline 内的二次判定（src/builtins/x64/builtins-x64.cc:1466），需要运行时观察才能确认"
  - "在 V8_ENABLE_MAGLEV 未定义的构建里 CompileMaglev 走 UNREACHABLE()（src/codegen/compiler.cc:1237 起的 #else 分支），而 --maglev-as-top-tier 的 DEFINE_NEG_IMPLICATION 是否仍会把 turbofan 关掉（从而得到「无顶层」配置），本树无法验证"
---

# 分层优化：Sparkplug → Maglev → TurboFan/Turboshaft

> 版本基准：`include/v8-version.h` = 16.1.0，git HEAD = `db3346ac740`（2026-12-02，分支 main）。
> 本文所有行号均由本树 `grep -n` 实测；`src/` 与仓库自带 `docs/` 冲突时以 `src/` 为准，并在正文注明。
> **本文不写任何性能数字**：本树无 `build/`、`buildtools/`、`out/`，`d8`/`gn`/`ninja` 一律不可用，
> 所以凡涉及「快多少」「差几倍」的表述都只还原成「代码里的设计意图」，出处是注释与结构，不是测量。

---

## 1. 一句话总览

入口是 `TieringManager::OnInterruptTick`（[`src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)）——它由 Ignition 或 Sparkplug 的
`FeedbackCell::interrupt_budget_` 被减到负数后经 `Runtime_BytecodeBudgetInterrupt_*` 回调进来；
它在同一个函数里完成三件不同的事：给还没有反馈向量的函数**发反馈向量并升 Sparkplug**、
对已热但还没升到顶层的函数**算出该去 Maglev 还是 TurboFan**、
以及在循环里**抬高 OSR urgency**。真正起编译的是 `JSFunction::RequestOptimization` 往
`JSDispatchTable` 里塞一个 `TieringBuiltin`，等**下一次调用**才跳进去启动编译作业，
所以「决策」与「编译」在时间上是分开的。

中间跨 5 层：**字节码层（Ignition，`CodeKind::INTERPRETED_FUNCTION`）** →
**基线层（Sparkplug，`CodeKind::BASELINE`，无 IR、无寄存器分配）** →
**中端优化层（Maglev，`CodeKind::MAGLEV`，自有 SSA 图 + 自有线性扫描分配器）** →
**顶层优化层（TurboFan 的 Sea-of-Nodes 前端 + Turboshaft 的中后端，两段拼起来产出 `CodeKind::TURBOFAN_JS`）** →
**失败回退层（deopt，重建未优化帧后回到 Ignition，必要时立刻被 interpreter entry trampoline 再送回 Sparkplug）**。

出口在 `PipelineImpl::OptimizeTurbofanGraph`（[`src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884)）结束后——此后
TurboFan 的图被翻译成 Turboshaft 图，后端全部由 Turboshaft 承担，交给
`CodeGenerator::AssembleCode`（[`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)）落到机器码。

**本树最关键的一条现状（与旧博客印象相反）**：`--turboshaft` 在 16.1.0 已是默认 `true`，
且 `DEFINE_NEG_NEG_IMPLICATION(turboshaft, turbofan)` 把「没有 Turboshaft 就没有 TurboFan」写成了硬约束；
但 TurboFan 的 **Sea-of-Nodes 前端仍在默认路径上**（`--turbolev` 默认 `false`），
被 Turboshaft 接管的是**图之后的全部环节**：中端优化、指令选择、寄存器分配、发射、finalize。

---

## 2. 时序图

### 2.1 层级图（每级的触发信号符号 / 产出类型 / deopt 回退箭头）

```mermaid
flowchart TD
    SRC["JS 源"] --> IG["Ignition<br/>产出 CodeKind::INTERPRETED_FUNCTION<br/>+ BytecodeArray"]

    IG -->|"FeedbackCell::interrupt_budget_ &lt; 0<br/>Runtime_BytecodeBudgetInterrupt_Ignition<br/>→ TieringManager::OnInterruptTick"| DEC{"TieringManager::ShouldOptimize<br/>OptimizationDecision"}

    DEC -->|"FirstTimeTierUpToSparkplug == true<br/>Compiler::CompileBaseline<br/>（或 BaselineBatchCompiler::EnqueueFunction）"| SP["Sparkplug<br/>产出 CodeKind::BASELINE<br/>Code 对象，无 IR、无 regalloc"]
    DEC -->|"TiersUpToMaglev(code_kind) &amp;&amp; PassesFilter(maglev_filter)<br/>OptimizationDecision::Maglev"| MG["Maglev<br/>产出 CodeKind::MAGLEV"]
    DEC -->|"TurbofanHotAndStable<br/>OptimizationDecision::TurbofanHotAndStable"| TF["TurboFan SoN 前端<br/>PipelineImpl::CreateGraph<br/>+ OptimizeTurbofanGraph"]
    DEC -->|"DoNotOptimize"| IG

    TF -->|"CreateGraphFromTurbofan<br/>（TurboshaftPipelineKind::kJS）"| TS["Turboshaft 中后端<br/>OptimizeTurboshaftGraph<br/>→ SelectInstructions<br/>→ AllocateRegisters → AssembleCode"]
    TS --> TOP["产出 CodeKind::TURBOFAN_JS"]

    SP -->|"budget 再耗尽，CodeKind::BASELINE"| DEC
    MG -->|"budget 再耗尽，CodeKind::MAGLEV<br/>（ReduceInterruptBudgetForLoop）"| DEC

    TOP -.->|"Code::SetMarkedForDeoptimization<br/>Deoptimizer::DeoptimizeFunction<br/>→ DeoptimizeMarkedCode"| DEOPT["Deoptimizer::DoComputeOutputFrames<br/>→ DoComputeUnoptimizedFrame"]
    MG -.-> DEOPT
    DEOPT -.->|"DispatchBuiltinFor →<br/>Builtin::kInterpreterEnterAtBytecode /<br/>kInterpreterEnterAtNextBytecode<br/>SetInterruptBudget(kReset, INTERPRETED_FUNCTION)"| IG
    DEOPT -.->|"SFI 仍有 baseline code 时<br/>interpreter entry trampoline 内<br/>Runtime::kInstallBaselineCode"| SP
```

### 2.2 一次「升 Maglev」的时序（决策与编译分离）

```mermaid
sequenceDiagram
    participant JumpLoop as JumpLoop (Ignition/Sparkplug)
    participant RT as BytecodeBudgetInterrupt_*
    participant TM as TieringManager
    participant FN as JSFunction
    participant JDT as JSDispatchTable
    participant TB as TieringBuiltin
    participant CD as Compiler

    JumpLoop->>RT: interrupt_budget_ 减到负
    RT->>TM: OnInterruptTick(function, code_kind)
    TM->>TM: MaybeOptimizeFrame → ShouldOptimize
    TM->>FN: Optimize() → RequestOptimization(kind, mode)
    FN->>JDT: SetTieringRequest(kStartMaglevOptimizeJob)
    Note over JDT: 只改 entrypoint，函数下次被调用才起编译
    JumpLoop->>TB: 下一次调用跳进 TieringBuiltinImpl
    TB->>CD: Runtime::kStartMaglevOptimizeJob → Compiler::CompileOptimized
    CD->>CD: CompileMaglev → MaglevCompilationJob（Prepare/Execute/Finalize）
    CD-->>FN: FinalizeMaglevCompilationJob 安装 Code
```

---

## 3. 分阶段正文

### 3.1 阶段一：interrupt budget 是什么、谁减、减到 0 之后调谁

**做什么**

`interrupt budget` 是一个挂在**闭包级** `FeedbackCell` 上的 32 位整数
（[`src/objects/feedback-cell.h:70`](../../../v8/src/objects/feedback-cell.h#L70) 的 `int32_t interrupt_budget_`），不是一个「调用计数」。
它的语义是「还能再执行多少**字节的字节码**」，所以额度 = 调用次数 × 字节码长度，
这样短函数和长函数在同一个阈值上消耗的「执行量」是可比的。

三个前端各自减它，减到负数再回调：

- **Ignition**：`InterpreterAssembler::DecreaseInterruptBudget`（[`src/interpreter/interpreter-assembler.cc:1191`](../../../v8/src/interpreter/interpreter-assembler.cc#L1191)）
  先 `UpdateInterruptBudget`（`:1175`）把 weight 加上当前字节码长度写回，`new_budget < 0` 才进
  `Runtime::kBytecodeBudgetInterrupt_Ignition`（或带栈检查的 WithStackCheck 变体）。
  **循环回边**处由 `JumpBackward`（`:1248`）减预算；
  **函数入口**处不经过 `InterpreterAssembler`，而是在 x64 的
  `Generate_InterpreterEntryTrampoline`（[`src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208)）里直接
  `subl FieldOperand(feedback_cell, offsetof(FeedbackCell, interrupt_budget_)), r11`
  再 `j(less, &budget_interrupt)`（`:1348-1351`），失败分支调
  `Runtime::kBytecodeBudgetInterrupt_Ignition`（`:1424`）。
  `InterpreterAssembler::UpdateInterruptBudgetOnReturn`（`:1459`）仍存在，
  但**全树无调用者**（`grep -rn` 只命中定义与声明）——历史提交
  `80ff72fab9c Reland "[interpreter] Move interrupt budget reduction to function entry"`
  （2026-04-16）的提交信息明写「Move interrupt budget reduction from Return to function entry
  in InterpreterEntryTrampoline」，与代码现状一致。
- **Sparkplug**：`BaselineCompiler::UpdateInterruptBudgetAndJumpToLabel`（[`src/baseline/baseline-compiler.cc:1056`](../../../v8/src/baseline/baseline-compiler.cc#L1056)）
  调 `BaselineAssembler::AddToInterruptBudgetAndJumpIfNotExceeded`
  （[`src/baseline/x64/baseline-assembler-x64-inl.h:667`](../../../v8/src/baseline/x64/baseline-assembler-x64-inl.h#L667)），在 x64 上是 `addl` + `j(greater_equal)` 两条指令，
  失败才 `Runtime::kBytecodeBudgetInterrupt_Sparkplug`。
- **Maglev**：不走 bytecode，走自己的 IR 节点 `ReduceInterruptBudgetForLoop` /
  `ReduceInterruptBudgetForEntry`（[`src/maglev/x64/maglev-ir-x64.cc:1212`](../../../v8/src/maglev/x64/maglev-ir-x64.cc#L1212) / `:1226`），
  由 `HandleInterruptsAndTiering`（[`src/maglev/x64/maglev-ir-x64.cc:1160`](../../../v8/src/maglev/x64/maglev-ir-x64.cc#L1160)）分别调
  `Runtime::kBytecodeBudgetLoopInterrupt_Maglev`（`:1177`）和 `Runtime::kBytecodeBudgetInterrupt_Maglev`（`:1186`）。

**关键锚点**

- [`TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)
- [`InterpreterAssembler::DecreaseInterruptBudget @ src/interpreter/interpreter-assembler.cc:1191`](../../../v8/src/interpreter/interpreter-assembler.cc#L1191)
- [`InterpreterAssembler::UpdateInterruptBudget @ src/interpreter/interpreter-assembler.cc:1175`](../../../v8/src/interpreter/interpreter-assembler.cc#L1175)
- [`InterpreterAssembler::JumpBackward @ src/interpreter/interpreter-assembler.cc:1248`](../../../v8/src/interpreter/interpreter-assembler.cc#L1248)
- [`Generate_InterpreterEntryTrampoline @ src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208)
- [`JumpLoop @ src/interpreter/interpreter-generator.cc:2473`](../../../v8/src/interpreter/interpreter-generator.cc#L2473)
- [`Runtime_BytecodeBudgetInterrupt_Ignition @ src/runtime/runtime-internal.cc:482`](../../../v8/src/runtime/runtime-internal.cc#L482)
- [`Runtime_BytecodeBudgetInterrupt_Sparkplug @ src/runtime/runtime-internal.cc:491`](../../../v8/src/runtime/runtime-internal.cc#L491)
- [`Runtime_BytecodeBudgetInterrupt_Maglev @ src/runtime/runtime-internal.cc:495`](../../../v8/src/runtime/runtime-internal.cc#L495)
- [`BytecodeBudgetInterrupt @ src/runtime/runtime-internal.cc:461`](../../../v8/src/runtime/runtime-internal.cc#L461)
- [`BaselineAssembler::AddToInterruptBudgetAndJumpIfNotExceeded @ src/baseline/x64/baseline-assembler-x64-inl.h:667`](../../../v8/src/baseline/x64/baseline-assembler-x64-inl.h#L667)
- [`kMaxInterruptBudget @ src/execution/tiering-manager.cc:198`](../../../v8/src/execution/tiering-manager.cc#L198)
- [`InterruptBudgetFor @ src/execution/tiering-manager.cc:210`](../../../v8/src/execution/tiering-manager.cc#L210)
- [`TieringManager::InterruptBudgetFor @ src/execution/tiering-manager.cc:281`](../../../v8/src/execution/tiering-manager.cc#L281)

**决策表在代码里长什么样**

`OnInterruptTick` 不是一张 `switch`，而是**顺序判据 + 一个 return**，顺序本身就是优先级：

1. 先把「这一帧是不是第一次升 Sparkplug」算出来：`FirstTimeTierUpToSparkplug`
   （[`src/execution/tiering-manager.cc:173`](../../../v8/src/execution/tiering-manager.cc#L173)）。它的判据是「没有反馈向量」**或**
   「仍在 Ignition 且能编 baseline 且 `cached_tiering_decision == kPending`」。
2. 没有反馈向量就现场建（`JSDispatchTable` 无关，这里是 `JSFunction::CreateAndAttachFeedbackVector`），
   并把 `cached_tiering_decision` 预置成 `kEarlySparkplug`（`:631`），
   目的是**在反馈向量建立前就把下一层的 budget 初始化好**。
3. `compile_sparkplug`（`:619`）= 能编 baseline **且** 当前 tier 是 Ignition **且** 没有已存在的 OSR 优化码
   （注释说明：不想在 OSR 中途触发 GC）。
4. 编 Sparkplug：`--baseline-batch-compilation` 为真就 `baseline_batch_compiler()->EnqueueFunction`（`:657`），
   否则同步 `Compiler::CompileBaseline`（`:661`）。
5. 第一次升 Sparkplug 的直接 `return`（`:682`）——**这一轮不继续往 Maglev 走**，
   这是「先拿反馈、再谈优化」的硬性间隔。
6. `!isolate_->use_optimizer()` 就抬预算后返回（`:687`）；`use_optimizer()` 的实现是
   `(v8_flags.turbofan || v8_flags.maglev) && !serializer_enabled_ && CpuFeatures::SupportsOptimizer() && !is_precise_count_code_coverage()`。
7. 之后才是 `MaybeOptimizeFrame`（`:352`），最后由 `ShouldOptimize`（`:447`）产出
   `OptimizationDecision`（[`src/execution/tiering-manager.cc:63`](../../../v8/src/execution/tiering-manager.cc#L63)）：
   `OptimizationDecision::Maglev`（`:65`）/ `OptimizationDecision::TurbofanHotAndStable`（`:70`）/ `DoNotOptimize`（`:74`）。

`ShouldOptimize` 的判据顺序（同样顺序即优先级）：

- 已经是 `CodeKind::TURBOFAN_JS` → 不再优化（此外 `maglev_as_top_tier` 会把 turbofan 关掉）。
- `TiersUpToMaglev(current_code_kind)` 为真（= `maglev::IsMaglevEnabled()` 且 `CodeKindIsUnoptimizedJSFunction`）
  且 `PassesFilter(--maglev-filter)` 且 `!maglev_compilation_failed()`：
  - `--profile-guided-optimization` 且 `cached_tiering_decision == kEarlyTurbofan` 且 turbofan 未被禁用 → 直接跳顶；
  - 否则 `!optimization_disabled(MAGLEV)` → `OptimizationDecision::Maglev`。
- 顶层被禁（`!--turbofan` / 不过 `--turbo-filter` / `optimization_disabled(TURBOFAN_JS)` /
  `--efficiency-mode-disable-turbofan` 且 efficiency mode / battery saver）→ `DoNotOptimize`。
- 字节码长度 > `--max-optimized-bytecode-size`（默认 60KB）→ `DoNotOptimize`。
- 否则 `TurbofanHotAndStable`。

额度本身由 `InterruptBudgetFor`（自由函数，[`src/execution/tiering-manager.cc:210`](../../../v8/src/execution/tiering-manager.cc#L210)）按「当前 tier + 是否已请求 OSR」算，
外层 `TieringManager::InterruptBudgetFor`（`:281`）先处理「首次升 Sparkplug」与「函数太大」两个特例，
再 `ScaleInterruptBudget(invocations, bytecode_length)` 并 clamp 到 `kMaxInterruptBudget = INT_MAX/2`
（注释解释了为什么不是 `INT_MAX`：前向跳转做加法会溢出）。

**为什么这么设计**

- **额度按字节而不是按次数**：`ScaleInterruptBudget` 的入参是 `invocations * bytecode_length`。
  如果只数调用次数，一个 3 字节的 `return this.x` 和一个 3000 字节的函数会以同样速度升层，
  后者显然还没被「充分执行」。
- **决策与编译分离（`SetTieringRequest` 而不是直接编）**：
  如果 `OnInterruptTick` 里直接起编译，编译耗时就落在**这一次**热调用的临界路径上，
  而且此时函数正处在一个可能被 deopt 的帧里。用 `JSDispatchTable` 改 entrypoint、
  到**下一次调用**才进 `TieringBuiltinImpl`（[`src/builtins/js-trampoline-assembler.cc:112`](../../../v8/src/builtins/js-trampoline-assembler.cc#L112)），
  既把编译挪出了当前帧，又保证「新代码没装好前，函数仍在跑旧代码」。
- **反馈向量必须比首轮优化更早到**：Sparkplug 之后才允许升 Maglev 的那一次 `return`，
  对应注释 `TODO(jgruber): ... a linear tiering system ...`（`:646`）——
  现在的实现刻意不是严格线性，而是「批编译引入的延迟让严格线性不可行」。
- **`NotifyICChanged` 的反向作用**：IC 一变就把 budget **抬高**到
  `minimum_invocations_after_ic_update * bytecode_length`（`:514`，额度重算在 `:536`），
  相当于「IC 还在抖就先别优化」。这是把 FLOW-07 的反馈稳定性直接编码进分层阈值。

**常见误解**

> 「`interrupt_budget` 是一个调用计数器，减到 0 就编译。」

不对。它是**字节数预算**，在循环回边和函数入口（Maglev 另有 entry 节点）减，
所以一个「只被调用一次但内部跑一百万次循环」的函数同样会升层——那条路径走的是 OSR，
而不是函数入口的 tier-up。另一个常见误解是「`OnInterruptTick` 里会编译代码」：
它只写 `JSDispatchTable`，编译发生在**下一次调用**。

### 3.2 阶段二：Sparkplug 为什么能做到「几乎不优化、但明显更快」，输入是什么

**做什么**

Sparkplug 的输入是**已经存在的 `BytecodeArray`**，输出是一个 `CodeKind::BASELINE` 的 `Code` 对象。
它不建 IR、不做寄存器分配：Ignition 的虚拟寄存器 `r0..rn` 落在**完全相同的栈槽**上，
accumulator 落在同一个硬件寄存器。所以「Sparkplug 帧」和「Ignition 帧」布局兼容，
这也是它不需要 deopt 就能和 Ignition 互换的原因。

`BaselineCompiler::GenerateCode`（[`src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333)）实际是**两遍线性扫描**：

- 第一遍 `RCS_BASELINE_SCOPE(PreVisit)`：先用 `HandlerTable` 把异常处理入口标成合法间接跳转目标
  （注释明写：开了 CFI 才允许间接跳进 baseline code），再 `PreVisitSingleBytecode()` 逐条预扫描；
- 然后 `SelectRegCacheSlots()`；
- 第二遍 `RCS_BASELINE_SCOPE(Visit)`：`Prologue()` → 每条 `VisitSingleBytecode()` → `AddPosition()`。

`Build()`（`:373`）把 `CodeDesc` 装成 `Factory::CodeBuilder`（`:382` 显式传 `CodeKind::BASELINE`），
并把 `BytecodeOffsetTable`（VLQ 编码的 pc↔bytecode offset 映射）挂上去。

进入 Sparkplug 的判据是 `CanCompileWithBaseline`（[`src/baseline/baseline.cc:22`](../../../v8/src/baseline/baseline.cc#L22)）：
`--sparkplug` 开启、`--sparkplug-needs-short-builtins` 时要求 short builtin calls 可用、
SFI 有 `BytecodeArray`、调试器不要求每次调用检查、
有 `DebugInfo` 时不能有 `HasBreakInfo()` / `HasInstrumentedBytecodeArray()`
（注释说明 instrumented bytecode 不能 baseline 编译，因为 baseline code 里的 bytecode array 指针是**不可变**的）、
以及 `PassesFilter(--sparkplug-filter)`。

**关键锚点**

- [`BaselineCompiler::GenerateCode @ src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333)
- [`BaselineCompiler::Build @ src/baseline/baseline-compiler.cc:373`](../../../v8/src/baseline/baseline-compiler.cc#L373)
- [`CodeKind::BASELINE @ src/baseline/baseline-compiler.cc:382`](../../../v8/src/baseline/baseline-compiler.cc#L382)
- [`CanCompileWithBaseline @ src/baseline/baseline.cc:22`](../../../v8/src/baseline/baseline.cc#L22)
- [`GenerateBaselineCode @ src/baseline/baseline.cc:56`](../../../v8/src/baseline/baseline.cc#L56)
- [`BaselineCompiler::VisitJumpLoop @ src/baseline/baseline-compiler.cc:3046`](../../../v8/src/baseline/baseline-compiler.cc#L3046)
- [`BaselineCompiler::UpdateInterruptBudgetAndJumpToLabel @ src/baseline/baseline-compiler.cc:1056`](../../../v8/src/baseline/baseline-compiler.cc#L1056)
- [`FirstTimeTierUpToSparkplug @ src/execution/tiering-manager.cc:173`](../../../v8/src/execution/tiering-manager.cc#L173)
- [`BaselineBatchCompiler @ src/baseline/baseline-batch-compiler.h:21`](../../../v8/src/baseline/baseline-batch-compiler.h#L21)
- [`BaselineBatchCompiler::EnqueueFunction @ src/baseline/baseline-batch-compiler.cc:299`](../../../v8/src/baseline/baseline-batch-compiler.cc#L299)
- [`Compiler::CompileBaseline @ src/codegen/compiler.cc:3444`](../../../v8/src/codegen/compiler.cc#L3444)
- [`Compiler::CompileSharedWithBaseline @ src/codegen/compiler.cc:3393`](../../../v8/src/codegen/compiler.cc#L3393)
- [`Generate_InterpreterEntryTrampoline @ src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208)
- [`InstallBaselineCode @ src/builtins/x64/builtins-x64.cc:1466`](../../../v8/src/builtins/x64/builtins-x64.cc#L1466)
- [`Runtime_InstallBaselineCode @ src/runtime/runtime-compiler.cc:255`](../../../v8/src/runtime/runtime-compiler.cc#L255)

**为什么这么设计**

设计意图在代码结构里非常直白：**把「解释器分发开销」这一项单独消掉，别的都不动**。
Ignition 每执行一条字节码要取 opcode、查 dispatch table、解可变长操作数、跳到下一个 handler；
Sparkplug 在编译期就把这些解完了，运行时只留原生指令和到共享 builtin 的直接调用。
**没有 IR** 意味着没有图构造、没有调度、没有寄存器分配，所以编译是 O(字节码长度) 的线性过程，
这就是「编译快、优化少」的来源。注释与结构共同表明：它是**延迟**上的折中，不是吞吐上的折中。

第二条设计意图是**帧兼容**：`VisitJumpLoop`（`:3046`）先读 `FeedbackVector::osr_state_`
（`:3060` 的 `offsetof(..., osr_state_)`）判断是否已 armed，未 armed 就
`UpdateInterruptBudgetAndJumpToLabel(weight, label, label, kEnableStackCheck)`（`:3077`）；
armed 则走 `Builtin::kBaselineOnStackReplacement`。因为帧布局和 Ignition 一致，
OSR 到 baseline 只需要把「解释器帧」改标签。

第三条是**不做 deopt**：`CodeKindCanDeoptimize`（[`src/objects/code-kind.h:88`](../../../v8/src/objects/code-kind.h#L88)）的实现是
`CodeKindIsOptimizedJSFunction(kind) || wasm`，`BASELINE` 不在其中。
Sparkplug 里没有投机假设，所以没有「假设崩了要退回去」这件事——
它的所有慢路径都是共享 builtin，走的是和 Ignition 一样的 IC。

**常见误解**

> 「Sparkplug 是『不优化的 TurboFan』/『Maglev 的简化版』。」

不是。它既不复用 Maglev 的图，也不复用 TurboFan 的任何中端；
它和 Ignition 共享的是**builtin 与帧布局**，和 TurboFan 共享的只有 `MacroAssembler` 这一层。
另一个误解是「`--baseline-batch-compilation` 只是调度优化，不影响语义」——
在本树里它确实只是把 `EnqueueFunction` 换成批处理（`:656` 的分支），
但它会改变「编译请求」与「编译完成」之间的延迟，这正是 `OnInterruptTick` 里
`TODO(jgruber)` 那条注释所指的、使严格线性分层不可行的原因。

### 3.3 阶段三：Maglev 的图与 TurboFan 的图是什么关系，代码生成复用了后端哪部分

**做什么**

`MaglevCompiler::Compile`（[`src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90)）的骨架是一串
「TRACE_EVENT + SYNCHRONIZATION_POINT + GraphProcessor」的阶段序列，全部在
`MaglevCompilationInfo` 和 `Graph` 上跑：

1. `Graph::New(compilation_info)`；
2. `MaglevGraphBuilder graph_builder(...); graph_builder.Build()`（`:167`，`Build` 定义在
   [`src/maglev/maglev-graph-builder.cc:16815`](../../../v8/src/maglev/maglev-graph-builder.cc#L16815)）；
3. `--maglev-non-eager-inlining` 时跑 `MaglevInliner::Run()`；
4. `--maglev-truncation` 且 `graph->may_have_truncation()`：先
   `GraphBackwardProcessor<PropagateTruncationProcessor>` 再 `GraphProcessor<TruncationProcessor>`；
5. `--maglev-untagged-phis`：`MaglevPhiRepresentationSelector` + `RemoveUnreachableBlocks`；
6. 后置优化：`UnwrapDeoptFrames()` + `ReturnedValueRepresentationSelector` /
   `DeoptCheckpointRemovalProcessor` / `AnyUseMarkingProcessor` / `RegallocNodeInfoAllocationProcessor`；
7. 预分配：`DeadNodeSweepingProcessor` / `ValueLocationConstraintProcessor` / `MaxCallDepthProcessor` /
   `LiveRangeAndNextUseProcessor` / `DecompressedUseMarkingProcessor`；
8. `StraightForwardRegisterAllocator allocator(compilation_info, graph, &regalloc_info)`
   （[`src/maglev/maglev-regalloc.cc:372`](../../../v8/src/maglev/maglev-regalloc.cc#L372) 的 `AllocateRegisters`）；
9. 栈槽上限检查：`tagged_stack_slots() + untagged_stack_slots() > kMaxStackSlots` 就 `return false`
   （注释解释了原因：prologue 一次减 sp，帧大于一页就可能跨过 guard page）；
10. `MaglevCodeGenerator` 的 `Assemble()`（[`src/maglev/maglev-code-generator.cc:1804`](../../../v8/src/maglev/maglev-code-generator.cc#L1804)）。

`MaglevCodeGenerator::Generate`（`:1829`）在 `--maglev-build-code-on-background` 为真时
只是把已经 assemble 好的 `code_` 取出来，否则在 `main_thread_local_isolate` 上 `BuildCodeObject`（`:2047`），
那里用 `Factory::CodeBuilder{..., CodeKind::MAGLEV}`（`:2066`）。

**关键锚点**

- [`MaglevCompiler::Compile @ src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90)
- [`MaglevCompiler::GenerateCode @ src/maglev/maglev-compiler.cc:316`](../../../v8/src/maglev/maglev-compiler.cc#L316)
- [`MaglevGraphBuilder @ src/maglev/maglev-graph-builder.h:102`](../../../v8/src/maglev/maglev-graph-builder.h#L102)
- [`MaglevGraphBuilder::Build @ src/maglev/maglev-graph-builder.cc:16815`](../../../v8/src/maglev/maglev-graph-builder.cc#L16815)
- [`StraightForwardRegisterAllocator @ src/maglev/maglev-regalloc.h:154`](../../../v8/src/maglev/maglev-regalloc.h#L154)
- [`StraightForwardRegisterAllocator::AllocateRegisters @ src/maglev/maglev-regalloc.cc:372`](../../../v8/src/maglev/maglev-regalloc.cc#L372)
- [`MaglevCodeGenerator::Assemble @ src/maglev/maglev-code-generator.cc:1804`](../../../v8/src/maglev/maglev-code-generator.cc#L1804)
- [`MaglevCodeGenerator::Generate @ src/maglev/maglev-code-generator.cc:1829`](../../../v8/src/maglev/maglev-code-generator.cc#L1829)
- [`MaglevCodeGenerator::BuildCodeObject @ src/maglev/maglev-code-generator.cc:2047`](../../../v8/src/maglev/maglev-code-generator.cc#L2047)
- [`CodeKind::MAGLEV @ src/maglev/maglev-code-generator.cc:2066`](../../../v8/src/maglev/maglev-code-generator.cc#L2066)
- [`Graph @ src/maglev/maglev-graph.h:57`](../../../v8/src/maglev/maglev-graph.h#L57)
- [`NodeBase @ src/maglev/maglev-ir.h:2080`](../../../v8/src/maglev/maglev-ir.h#L2080)
- [`GapMove @ src/maglev/maglev-ir.h:10489`](../../../v8/src/maglev/maglev-ir.h#L10489)
- [`MaglevAssembler @ src/maglev/maglev-assembler.h:99`](../../../v8/src/maglev/maglev-assembler.h#L99)
- [`MaglevCompilationJob @ src/maglev/maglev-concurrent-dispatcher.h:26`](../../../v8/src/maglev/maglev-concurrent-dispatcher.h#L26)
- [`MaglevCompilationJob::PrepareJobImpl @ src/maglev/maglev-concurrent-dispatcher.cc:125`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L125)
- [`MaglevCompilationJob::ExecuteJobImpl @ src/maglev/maglev-concurrent-dispatcher.cc:147`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L147)
- [`MaglevCompilationJob::FinalizeJobImpl @ src/maglev/maglev-concurrent-dispatcher.cc:171`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L171)

**为什么这么设计（以及「复用了什么」的准确答案）**

Maglev 的图与 TurboFan 的图**不是同一种东西，也不共享代码**：

- TurboFan 是 Sea-of-Nodes（节点 + effect/control 链，靠 scheduler 变成基本块序）；
- Maglev 是显式 SSA CFG（`Graph` 持有 `BasicBlock`，`NodeBase`（[`src/maglev/maglev-ir.h:2080`](../../../v8/src/maglev/maglev-ir.h#L2080)）
  用位域存 opcode/输入数/属性），走一遍前向抽象解释（`KnownNodeAspects`）而不是 effect 链。

它**复用的后端部分是**（这是本条必答问题里最容易答错的地方）：

1. **操作数表示**：[`src/maglev/maglev-regalloc-data.h:76`](../../../v8/src/maglev/maglev-regalloc-data.h#L76) 的
   `compiler::InstructionOperand* operands()` 与 [`src/maglev/maglev-ir.h:10489`](../../../v8/src/maglev/maglev-ir.h#L10489) 的
   `GapMove(uint64_t, compiler::AllocatedOperand, compiler::AllocatedOperand)`
   直接复用了 backend 的 `InstructionOperand` / `AllocatedOperand` 类型；
2. **`MacroAssembler` 这一层**：`MaglevAssembler`（[`src/maglev/maglev-assembler.h:99`](../../../v8/src/maglev/maglev-assembler.h#L99)）
   `: public MacroAssembler`，和 TurboFan 后端最终用的是同一个汇编器基类；
3. **safepoint 表的表示**：`src/codegen/maglev-safepoint-table.h`（独立一套 Maglev 版本，
   与 TurboFan 的 `src/codegen/safepoint-table.h` 并列）。

它**不复用**的是：`InstructionSequence`、`InstructionSelector`、backend 的 `RegisterAllocator`、
`CodeGenerator`。Maglev 自己的分配器是 `StraightForwardRegisterAllocator`，
自己的发射器是 `MaglevCodeGenerator`（`EmitCode`（`:1841`）里
`GraphProcessor<MaglevCodeGeneratingNodeProcessor>` 直接往 masm 上写）。

设计意图：Maglev 的定位是「编译速度接近 Sparkplug、代码质量接近 TurboFan」，
所以它必须**避免**构造 backend 的 `InstructionSequence` 与跑图着色/线性扫描的重型分配器；
但完全另起一套汇编器又不划算，于是切在「操作数/汇编器复用，管线和分配器自建」这条线上。
`MaglevCompiler::Compile` 里那一串 `SYNCHRONIZATION_POINT(...)` 也说明它是**为后台编译设计**的：
每个阶段都标了可观测的同步点，方便后台线程在 safepoint 上与 GC 协作。

**常见误解**

> 「Maglev 是 TurboFan 的前端，两者共用 SSA 图。」

不对。Maglev 图可以被 Turboshaft 当**前端**用（`--turbolev` 时由
`TurbolevFrontendPipeline` 跑 Maglev 的图构造与优化，再由 `TurbolevGraphBuildingPhase`
翻译成 Turboshaft 图），但那是 **Maglev 的图喂给 Turboshaft**，
而不是「Maglev 与 TurboFan 共用图」。默认路径（`--turbolev` 为 false）下
Maglev 与 TurboFan 毫无关系：Maglev 自己出 `CodeKind::MAGLEV` 的机器码。

### 3.4 阶段四：TurboFan 的 `CreateGraph` 与 `OptimizeTurbofanGraph` 之间发生了什么

**做什么**

两个函数是 `PipelineImpl` 的两个相邻步骤，分界很清楚：

- `PipelineImpl::CreateGraph`（[`src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850)）——**图构造**：
  `RUN_MAYBE_ABORT(GraphBuilderPhase, linkage)`（`GraphBuilderPhase` 定义在 `:908`，
  内部调 `BuildGraphFromBytecode` 把字节码变成 Sea-of-Nodes 图），
  然后 `RUN_MAYBE_ABORT(InliningPhase)`；
  最后根据 SFI 的 language mode / kind 给 Typer 加 flag
  （sloppy 模式加 `kThisIsReceiver`，class constructor 加 `kNewTargetIsReceiver`）。
  函数开头有 `DCHECK(!v8_flags.turbolev)`。
- `PipelineImpl::OptimizeTurbofanGraph`（`:1884`）——**中端优化 + 调度**：
  `EarlyGraphTrimmingPhase` → `TyperPhase` → `TypedLoweringPhase` →
  `LoopPeelingPhase` 或 `LoopExitEliminationPhase` → `--turbo-load-elimination` 时的
  `LoadEliminationPhase` → `data->DeleteTyper()` → `--turbo-escape` 时的 `EscapeAnalysisPhase` →
  `SimplifiedLoweringPhase`（注释强调必须在无 Typer 装饰器下跑，
  否则表示/截断逻辑会和类型冲突）→ 可选 JS↔wasm 内联系列 →
  DEBUG 下 `UntyperPhase`（把类型从节点上摘掉，防止之后误用）→ `GenericLoweringPhase` →
  `InitializeFrameData` → `EarlyOptimizationPhase` → 摘掉 source position / node origin 装饰器 →
  `ComputeScheduledGraph()`。

也就是说：**两个函数之间没有「隐藏的一步」**，分界就是「图建好且能看类型」与
「图被类型化、降低、调度成基本块序」。`OptimizeTurbofanGraph` 的返回是
`!ComputeScheduledGraph()` 的取反，之后 TurboFan 的使命就结束了。

**关键锚点**

- [`PipelineImpl::CreateGraph @ src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850)
- [`PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884)
- [`PipelineImpl @ src/compiler/pipeline.cc:162`](../../../v8/src/compiler/pipeline.cc#L162)
- [`Pipeline @ src/compiler/pipeline.h:70`](../../../v8/src/compiler/pipeline.h#L70)
- [`PipelineCompilationJob::PrepareJobImpl @ src/compiler/pipeline.cc:702`](../../../v8/src/compiler/pipeline.cc#L702)
- [`PipelineCompilationJob::ExecuteJobImpl @ src/compiler/pipeline.cc:785`](../../../v8/src/compiler/pipeline.cc#L785)
- [`PipelineCompilationJob::FinalizeJobImpl @ src/compiler/pipeline.cc:854`](../../../v8/src/compiler/pipeline.cc#L854)
- [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)
- [`Pipeline::NewCompilationJob @ src/compiler/pipeline.cc:3440`](../../../v8/src/compiler/pipeline.cc#L3440)
- [`CompileTurbofan @ src/codegen/compiler.cc:1145`](../../../v8/src/codegen/compiler.cc#L1145)
- [`CompileTurbofan_NotConcurrent @ src/codegen/compiler.cc:1006`](../../../v8/src/codegen/compiler.cc#L1006)
- [`CompileTurbofan_Concurrent @ src/codegen/compiler.cc:1061`](../../../v8/src/codegen/compiler.cc#L1061)
- [`TurbofanCompilationJob @ src/codegen/compiler.h:477`](../../../v8/src/codegen/compiler.h#L477)
- [`OptimizedCompilationJob @ src/codegen/compiler.h:415`](../../../v8/src/codegen/compiler.h#L415)

**为什么这么设计**

三阶段（Prepare / Execute / Finalize）的分工写在 `OptimizedCompilationJob` 的类注释里
（[`src/codegen/compiler.h:415`](../../../v8/src/codegen/compiler.h#L415) 上方）：Prepare 在主线程、Execute 在后台（**不能做堆分配、不能解句柄**）、
Finalize 在主线程（**不能改依赖**）。`CreateGraph` 与 `OptimizeTurbofanGraph` 都被放在
`ExecuteJobImpl`（`:785`）里跑，说明它们**设计上就是后台可执行的**；
`OptimizeTurbofanGraph` 内部还显式注释「We selectively Unpark inside OptimizeTurbofanGraph」，
即它自己管理对 broker 的 unpark，以便长时间计算时不阻塞 GC 的 safepoint。

另一个可见的设计意图：`CreateGraph` 里先做 Inlining、再决定 Typer flag，
把「内联改变了 this/new.target 的可推断性」这件事反映到类型化阶段——
顺序反过来就不成立。

**常见误解**

> 「`OptimizeTurbofanGraph` 是 TurboFan 的最后一步，跑完就出机器码。」

不是。它跑完只是得到一个**已调度**的图。`ExecuteJobImpl` 紧接着调
`CreateGraphFromTurbofan`（[`src/compiler/turboshaft/pipelines.h:218`](../../../v8/src/compiler/turboshaft/pipelines.h#L218)）把这张图翻译成 Turboshaft 图，
再 `OptimizeTurboshaftGraph`（`:221`），最后
`GenerateCodeFromTurboshaftGraph`（[`src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)）做
`PrepareForInstructionSelection` → `SelectInstructions` → `AllocateRegisters` → `AssembleCode`。
**指令选择、寄存器分配、发射全部在 Turboshaft 侧**，TurboFan 的
`PipelineImpl::AllocateRegisters` / `FinalizeCode` / `CommitDependencies`
虽然在 `:184` / `:188` / `:191` 有声明，本树却找不到定义也找不到调用——是遗留声明。

### 3.5 阶段五：Turboshaft 与 TurboFan 是替代还是并存，reducer 体系解决什么问题

**做什么（本树实测的分工，第 5 节另有专表）**

- `PipelineCompilationJob::ExecuteJobImpl`（[`src/compiler/pipeline.cc:785`](../../../v8/src/compiler/pipeline.cc#L785)）是唯一的分流点：
  - `V8_UNLIKELY(v8_flags.turbolev)` → `turboshaft_pipeline.CreateGraphWithMaglev(...)`（`:803`）；
  - 否则 → `PipelineImpl::CreateGraph`（`:807`）→ `PipelineImpl::OptimizeTurbofanGraph`（`:812`）
    → `turboshaft_pipeline.CreateGraphFromTurbofan(...)`（`:817`）；
  - **两条路汇合**到 `turboshaft_pipeline.OptimizeTurboshaftGraph(...)`（`:824`）
    与 `GenerateCodeFromTurboshaftGraph(...)`（`:828`）。

- Turboshaft 的 reducer 体系由三层模板元编程撑起来：
  `reducer_list<>` / `reducer_list_to_stack`（[`src/compiler/turboshaft/reducer-traits.h:65`](../../../v8/src/compiler/turboshaft/reducer-traits.h#L65)）
  把「reducer 列表」折叠成**编译期的继承栈**；
  `BuildReducerStack`（[`src/compiler/turboshaft/assembler.h:978`](../../../v8/src/compiler/turboshaft/assembler.h#L978)）把栈落成类型；
  `TURBOSHAFT_REDUCER_BOILERPLATE`（[`src/compiler/turboshaft/assembler.h:1022`](../../../v8/src/compiler/turboshaft/assembler.h#L1022)）给每个 reducer
  注入 `Asm()` / `ScopedVar` / `CatchScope` / `ReducerList`。
  所以「加一个优化 pass」= 往 reducer 列表里插一个模板，**零虚函数调用**。

- IR 的形态：`Opcode`（[`src/compiler/turboshaft/operations.h:392`](../../../v8/src/compiler/turboshaft/operations.h#L392)）由
  `TURBOSHAFT_OPERATION_LIST` 宏展开成 enum；`Operation`（`:979`）是
  `struct alignas(OpIndex) Operation`，操作数是 `OpIndex`（Sidetable 里的下标）而不是指针，
  具体操作类型由 `OperationT<Derived>`（`:1184`）CRTP 派生。

- 后端接线：`AssembleCodePhase`（[`src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203)）
  的 `Run` 只是 `code_generator->AssembleCode()`（`:210`），
  `InstructionSelector::ForTurboshaft`（[`src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434)）
  的入参里图是 `turboshaft::Graph*`——**没有 `ForTurbofan` 版本**（契约 E16）。

**关键锚点**

- [`TurboshaftPipelineKind @ src/compiler/turboshaft/phase.h:181`](../../../v8/src/compiler/turboshaft/phase.h#L181)
- [`OptimizeTurboshaftGraph @ src/compiler/turboshaft/pipelines.h:221`](../../../v8/src/compiler/turboshaft/pipelines.h#L221)
- [`CreateGraphFromTurbofan @ src/compiler/turboshaft/pipelines.h:218`](../../../v8/src/compiler/turboshaft/pipelines.h#L218)
- [`CreateGraphWithMaglev @ src/compiler/turboshaft/pipelines.h:184`](../../../v8/src/compiler/turboshaft/pipelines.h#L184)
- [`Turboshaft::Pipeline @ src/compiler/turboshaft/pipelines.h:64`](../../../v8/src/compiler/turboshaft/pipelines.h#L64)
- [`PrepareForInstructionSelection @ src/compiler/turboshaft/pipelines.h:292`](../../../v8/src/compiler/turboshaft/pipelines.h#L292)
- [`SelectInstructions @ src/compiler/turboshaft/pipelines.h:346`](../../../v8/src/compiler/turboshaft/pipelines.h#L346)
- [`AllocateRegisters @ src/compiler/turboshaft/pipelines.h:396`](../../../v8/src/compiler/turboshaft/pipelines.h#L396)
- [`AssembleCode @ src/compiler/turboshaft/pipelines.h:470`](../../../v8/src/compiler/turboshaft/pipelines.h#L470)
- [`FinalizeCode @ src/compiler/turboshaft/pipelines.h:528`](../../../v8/src/compiler/turboshaft/pipelines.h#L528)
- [`CommitDependencies @ src/compiler/turboshaft/pipelines.h:590`](../../../v8/src/compiler/turboshaft/pipelines.h#L590)
- [`Opcode @ src/compiler/turboshaft/operations.h:392`](../../../v8/src/compiler/turboshaft/operations.h#L392)
- [`Operation @ src/compiler/turboshaft/operations.h:979`](../../../v8/src/compiler/turboshaft/operations.h#L979)
- [`reducer_list_to_stack @ src/compiler/turboshaft/reducer-traits.h:65`](../../../v8/src/compiler/turboshaft/reducer-traits.h#L65)
- [`BuildReducerStack @ src/compiler/turboshaft/assembler.h:978`](../../../v8/src/compiler/turboshaft/assembler.h#L978)
- [`TURBOSHAFT_REDUCER_BOILERPLATE @ src/compiler/turboshaft/assembler.h:1022`](../../../v8/src/compiler/turboshaft/assembler.h#L1022)
- [`AssembleCodePhase @ src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203)
- [`InstructionSelector::ForTurboshaft @ src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434)
- [`InstructionSelector::SelectInstructions @ src/compiler/backend/instruction-selector.h:460`](../../../v8/src/compiler/backend/instruction-selector.h#L460)
- [`TurbolevFrontendPipeline @ src/compiler/turboshaft/turbolev-frontend-pipeline.h:17`](../../../v8/src/compiler/turboshaft/turbolev-frontend-pipeline.h#L17)
- [`TurbolevGraphBuildingPhase @ src/compiler/turboshaft/turbolev-graph-builder.h:19`](../../../v8/src/compiler/turboshaft/turbolev-graph-builder.h#L19)
- [`TurboshaftAssemblerBuiltinCompilationJob @ src/compiler/pipeline.cc:2273`](../../../v8/src/compiler/pipeline.cc#L2273)
- [`CodeAssemblerTurboshaftCompilationJob @ src/compiler/pipeline.cc:2465`](../../../v8/src/compiler/pipeline.cc#L2465)

**为什么这么设计（为什么后来要重做一层 IR）**

代码能直接支撑的理由有三条，且都不需要性能数据：

1. **Sea-of-Nodes 的可验证性差**：`TFPipelineData` 里有一个
   `may_have_unverifiable_graph_`，初值直接是 `v8_flags.turboshaft`
   （[`src/compiler/pipeline-data-inl.h:74`](../../../v8/src/compiler/pipeline-data-inl.h#L74)），注释是
   「RawMachineAssembler generally produces graphs which cannot be verified」。
   换句话说，旧 IR 上「验证图」这件事本身就得按来源打折扣。
2. **表驱动的 reduce 让 pass 组合变成编译期的事**：`reducer_list_insert_at` /
   `reducer_list_append`（[`src/compiler/turboshaft/reducer-traits.h:53`](../../../v8/src/compiler/turboshaft/reducer-traits.h#L53) / `:59`）
   让「在某个 pass 前后插一个 reducer」成为类型层面的操作，
   而 Sea-of-Nodes 的 `GraphReducer` 是运行期虚调用链。
3. **操作数用下标而不是指针**：`OpIndex` + `OperationBuffer` 让图可以整体复制、
   也可以放任意的分析 sidetable（`GrowingOpIndexSidetable` 出现在
   `InstructionSelector` 的 `source_position_table_t` 里），
   这对「copying phase」这种「逐块复制图并顺手优化」的模型是前提。

**常见误解**

> 「`--no-turboshaft` 会退回纯 Sea-of-Nodes 后端。」

本树里**不会**。`src/` 内只有 2 处读取 `v8_flags.turboshaft`
（[`src/compiler/pipeline-data-inl.h:74`](../../../v8/src/compiler/pipeline-data-inl.h#L74)、[`src/compiler/js-intrinsic-lowering.cc:309`](../../../v8/src/compiler/js-intrinsic-lowering.cc#L309)），
都只影响「图能不能被验证」与一个 intrinsic 的降低方式，
**没有任何一处用它来选择 frontend 或跳过 Turboshaft 阶段**。
`--no-turboshaft` 的实际效果是通过
`DEFINE_NEG_NEG_IMPLICATION(turboshaft, turbofan)`
（[`src/flags/flag-definitions.h:1700`](../../../v8/src/flags/flag-definitions.h#L1700)，注释在 `:1699`「Can't use Turbofan without Turboshaft.」）
把 `--turbofan` 也关掉，从而让顶层消失。
所以在本树，**Turboshaft 是必选后端，TurboFan 是可选的 Sea-of-Nodes 前端**。

### 3.6 阶段六：deopt——什么情况下会 deopt，之后层级回到哪

**做什么**

两类触发，代码里分得很清：

- **eager**：优化帧自己执行中的 guard 失败，直接跳进编译器生成的 deopt 出口
  （`DeoptimizeKind` 定义在 [`src/common/globals.h:1072`](../../../v8/src/common/globals.h#L1072)，取值 `kEager` / `kLazyAfterFastCall` / `kLazy`）。
- **lazy**：优化帧**不在 CPU 上**（正等被调用者返回）时，依赖失效——
  典型是 map 被 deprecate、字段 constness 变了、原型被改。此时无法立刻改它的栈帧，
  于是走「标记 + 改返回地址」：`Code::SetMarkedForDeoptimization`
  （[`src/objects/code.cc:196`](../../../v8/src/objects/code.cc#L196)）先把 code 标脏并把 `JSDispatchTable` 的 entrypoint 换成
  `InterpreterEntryTrampoline`（`:214`）或 `CompileLazy`（`:249`），
  对一批「预期稳定、值得立刻重优化」的 `LazyDeoptimizeReason`
  还会挂 `TieringBuiltin::kMarkLazyDeoptimized`（[`src/builtins/js-trampoline-assembler.cc:174`](../../../v8/src/builtins/js-trampoline-assembler.cc#L174)）。
  然后 `Deoptimizer::DeoptimizeMarkedCode`（[`src/deoptimizer/deoptimizer.cc:457`](../../../v8/src/deoptimizer/deoptimizer.cc#L457)）
  遍历栈、把返回 PC 换成 deopt 入口。

`Deoptimizer::DeoptimizeFunction`（`:527`）是单函数的入口：
`ResetIfCodeFlushed` → `CodeKindCanDeoptimize(code->kind())` 为真才
`SetMarkedForDeoptimization` + `DeoptimizeMarkedCode`。
`DeoptimizeAll`（`:507`）是把「所有可 deopt 的 code」全部标记后统一处理。

真正重建帧的是 `Deoptimizer::DoComputeOutputFrames`（`:1718`）：
读 `DeoptimizationData` 的 `FrameTranslation`，按 `TranslatedFrame::kind()`
分派到 `DoComputeUnoptimizedFrame`（`:2091`）/ `DoComputeInlinedExtraArguments` /
`DoComputeConstructCreateStubFrame` / `DoComputeBuiltinContinuation` 等；
`kUnoptimizedFunction` 帧的 PC 由 `DispatchBuiltinFor`（`:2082`）决定，
只会是 `Builtin::kInterpreterEnterAtNextBytecode` 或
`Builtin::kInterpreterEnterAtBytecode`（重启帧则是 `kRestartFrameTrampoline`）。
$x64$ 侧的 deopt 入口在 `Generate_DeoptimizationEntry`（[`src/builtins/x64/builtins-x64.cc:5746`](../../../v8/src/builtins/x64/builtins-x64.cc#L5746)），
由 `Generate_DeoptimizationEntry_Eager`（`:6193`）与 `_Lazy`（`:6197`）包装；
它先把所有 xmm 与通用寄存器存到栈上，之后 C++ 侧才能读到 `FrameDescription`。

**关键锚点**

- [`Deoptimizer::DeoptimizeFunction @ src/deoptimizer/deoptimizer.cc:527`](../../../v8/src/deoptimizer/deoptimizer.cc#L527)
- [`Deoptimizer::DeoptimizeAll @ src/deoptimizer/deoptimizer.cc:507`](../../../v8/src/deoptimizer/deoptimizer.cc#L507)
- [`Deoptimizer::DeoptimizeMarkedCode @ src/deoptimizer/deoptimizer.cc:457`](../../../v8/src/deoptimizer/deoptimizer.cc#L457)
- [`Deoptimizer::DoComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718)
- [`Deoptimizer::DoComputeUnoptimizedFrame @ src/deoptimizer/deoptimizer.cc:2091`](../../../v8/src/deoptimizer/deoptimizer.cc#L2091)
- [`DispatchBuiltinFor @ src/deoptimizer/deoptimizer.cc:2082`](../../../v8/src/deoptimizer/deoptimizer.cc#L2082)
- [`Deoptimizer::ComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:689`](../../../v8/src/deoptimizer/deoptimizer.cc#L689)
- [`Deoptimizer @ src/deoptimizer/deoptimizer.h:37`](../../../v8/src/deoptimizer/deoptimizer.h#L37)
- [`Code::SetMarkedForDeoptimization @ src/objects/code.cc:196`](../../../v8/src/objects/code.cc#L196)
- [`DeoptimizeKind @ src/common/globals.h:1072`](../../../v8/src/common/globals.h#L1072)
- [`Generate_DeoptimizationEntry @ src/builtins/x64/builtins-x64.cc:5746`](../../../v8/src/builtins/x64/builtins-x64.cc#L5746)
- [`Generate_DeoptimizationEntry_Eager @ src/builtins/x64/builtins-x64.cc:6193`](../../../v8/src/builtins/x64/builtins-x64.cc#L6193)
- [`Generate_InterpreterEnterAtBytecode @ src/builtins/x64/builtins-x64.cc:2028`](../../../v8/src/builtins/x64/builtins-x64.cc#L2028)
- [`Generate_InterpreterEnterAtNextBytecode @ src/builtins/x64/builtins-x64.cc:1978`](../../../v8/src/builtins/x64/builtins-x64.cc#L1978)
- [`Generate_InterpreterOnStackReplacement_ToBaseline @ src/builtins/x64/builtins-x64.cc:6259`](../../../v8/src/builtins/x64/builtins-x64.cc#L6259)
- [`CodeKindCanDeoptimize @ src/objects/code-kind.h:88`](../../../v8/src/objects/code-kind.h#L88)
- [`CachedTieringDecision @ src/common/globals.h:3030`](../../../v8/src/common/globals.h#L3030)

**deopt 之后回到哪一层（本条必答问题）**

- **代码对象层面**：被标记的 `Code` 不再被执行；`DoComputeOutputFrames` 产出的是
  `TranslatedFrame::kUnoptimizedFunction` 帧，PC 指向
  `Builtin::kInterpreterEnterAtBytecode` / `kInterpreterEnterAtNextBytecode`。
  也就是说**语义上回到 Ignition**。
- **预算层面**：`DoComputeOutputFrames` 的收尾里对失效代码做
  `function_->ResetTieringRequests(isolate_)`、
  `SetTieringInProgress(isolate_, false)` 以及
  `function_->SetInterruptBudget(isolate_, BudgetModification::kReset, CodeKind::INTERPRETED_FUNCTION)`
  （[`src/deoptimizer/deoptimizer.cc:1971`](../../../v8/src/deoptimizer/deoptimizer.cc#L1971)），并把
  `invocation_count_before_stable` 写成哨兵值——
  注释解释了为什么：这样「即使已有一个长跑的 turbofan 作业」，也能挤进一次 maglev 编译。
  所以层级不是「退一级」，而是**按 `INTERPRETED_FUNCTION` 重新算预算**。
- **实际执行层面**：不一定真的呆在解释器里。`DoComputeUnoptimizedFrame` 的注释写着
  「For baseline frames, the PC will be a builtin to convert the interpreter frame
  to a baseline frame before continuing execution of baseline code. We can't directly
  continue into baseline code, because of CFI.」（`:2142`）；
  而 interpreter entry trampoline 里确有 `is_baseline` 分支调
  `Runtime::kInstallBaselineCode`（[`src/builtins/x64/builtins-x64.cc:1466`](../../../v8/src/builtins/x64/builtins-x64.cc#L1466)）。
  所以「回到 Ignition 还是 Sparkplug」取决于 SFI 上是否还留着 baseline code——
**这一条需要运行时观察才能确证**，已列入 open_questions。

**为什么这么设计**

- **为什么 lazy deopt 要改返回地址而不是当场改帧**：优化帧正在等被调用者返回，
  它的寄存器/栈槽处于「调用约定冻结」状态，只有等回到自己的 deopt 点时才能安全地
  按 `FrameTranslation` 解释。`DeoptimizeMarkedCode` 的 DEBUG 段甚至对每个优化帧
  `FindEntry` 查 safepoint 并 `DCHECK` 「必须能在当前 PC 上 deopt」，
  说明「deopt 点」是编译期就钉死的位置。
- **为什么要 zap 代码**：`SetMarkedForDeoptimization` 在非 `--maglev-inline-api-calls`
  路径上会 `Deoptimizer::ZapCode(start, end, it)`，
  但 `end` 会收缩到 `DeoptExitStart()`——注释写明：保留 deopt 出口，
  这样**仍在栈上的帧**还能 lazy deopt。这是「标记」与「物理失效」两件事解耦的关键。
- **为什么 deopt 后预算按 Ignition 重算**：`CachedTieringDecision`
  （[`src/common/globals.h:3030`](../../../v8/src/common/globals.h#L3030)，取值 `kPending` / `kEarlySparkplug` / `kDelayMaglev` /
  `kEarlyMaglev` / `kEarlyTurbofan` / `kNormal`）在这里被更新成 `kDelayMaglev` 或 `kNormal`，
  配合 `--profile-guided-optimization`，用于**避免「deopt → 立刻重优化 → 再 deopt」**的循环。

**常见误解**

> 「deopt 之后函数就永远留在解释器里了，要重新热起来才会再优化。」

不准确。预算被 `kReset` 到 `INTERPRETED_FUNCTION` 的水位，但 `CachedTieringDecision`
与 `invocation_count_before_stable` 都保留了「刚才 deopt 过」的信息，
并且 `--reopt-after-lazy-deopts` 默认为 `true`（[`src/flags/flag-definitions.h:1908`](../../../v8/src/flags/flag-definitions.h#L1908)），
`Code::SetMarkedForDeoptimization` 还会为一批稳定原因直接挂
`TieringBuiltin::kMarkLazyDeoptimized` 或 `kMarkReoptimizeLazyDeoptimized`。
所以真实行为是「回退 + 可能很快重新升层」，而不是「一降到底」。

### 3.7 阶段七：后台编译与并发——任务在哪些线程跑、结果如何合并

**做什么**

两条独立的 dispatcher，各自管一层的后台编译：

- **Turbofan 侧**：`OptimizingCompileDispatcher`
  （[`src/compiler-dispatcher/optimizing-compile-dispatcher.h:181`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.h#L181)）。
  `CompileTask::Run`（[`src/compiler-dispatcher/optimizing-compile-dispatcher.cc:28`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L28)）
  是一个 `v8::JobTask`，循环 `NextInput` 取 `TurbofanCompilationJob`，
  为它建一个 `LocalIsolate(isolate, ThreadKind::kBackground)`，
  然后 `RunCompilationJob`；主线程侧由
  `InstallOptimizedFunctions`（`:323`）从 `output_queue_` 里取作业并
  `Compiler::FinalizeTurbofanCompilationJob`。
  `InstallOptimizedFunctions` 里有三道丢弃判据：已经装过同 `code_kind`（即使 racing 也丢）、
  native context 已 detach、反馈向量已不在（`--force-flush` 才会发生）。
- **Maglev 侧**：`MaglevConcurrentDispatcher`
  （`src/maglev/maglev-concurrent-dispatcher.h`）。
  `EnqueueJob`（[`src/maglev/maglev-concurrent-dispatcher.cc:384`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L384)）入 `incoming_queue_` 并
  `job_handle_->NotifyConcurrencyIncrease()`；
  `FinalizeFinishedJobs`（`:391`）出 `outgoing_queue_`，
  逐个别 `Compiler::FinalizeMaglevCompilationJob`，
  再按 `--maglev-destroy-on-background` 决定是否把析构也丢回后台（注释：Maglev job 析构不便宜）。

挂接点：`MaglevCompiler::Compile` 里那串 `SYNCHRONIZATION_POINT("Maglev...")`
（`MaglevGraphBuilding` / `MaglevInlining` / `MaglevTruncation` / `MaglevPhiUntagging` /
`MaglevDeadCodeMarking` / `MaglevNodeProcessing` / `MaglevRegisterAllocation` / `MaglevCodeAssembly`）
是给后台线程与 GC 的 safepoint 协作标的位置。

**关键锚点**

- [`OptimizingCompileDispatcher @ src/compiler-dispatcher/optimizing-compile-dispatcher.h:181`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.h#L181)
- [`CompileTask @ src/compiler-dispatcher/optimizing-compile-dispatcher.cc:28`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L28)
- [`OptimizingCompileDispatcher::InstallOptimizedFunctions @ src/compiler-dispatcher/optimizing-compile-dispatcher.cc:323`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L323)
- [`OptimizingCompileDispatcher::TryQueueForOptimization @ src/compiler-dispatcher/optimizing-compile-dispatcher.cc:385`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L385)
- [`OptimizingCompileDispatcher::WaitUntilCompilationJobsDone @ src/compiler-dispatcher/optimizing-compile-dispatcher.cc:289`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L289)
- [`MaglevConcurrentDispatcher::EnqueueJob @ src/maglev/maglev-concurrent-dispatcher.cc:384`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L384)
- [`MaglevConcurrentDispatcher::FinalizeFinishedJobs @ src/maglev/maglev-concurrent-dispatcher.cc:391`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L391)
- [`MaglevConcurrentDispatcher::AwaitCompileJobs @ src/maglev/maglev-concurrent-dispatcher.cc:416`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L416)
- [`MaglevCompilationJob::New @ src/maglev/maglev-concurrent-dispatcher.cc:80`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L80)
- [`Compiler::FinalizeMaglevCompilationJob @ src/codegen/compiler.cc:4915`](../../../v8/src/codegen/compiler.cc#L4915)
- [`Compiler::DisposeMaglevCompilationJob @ src/codegen/compiler.cc:4905`](../../../v8/src/codegen/compiler.cc#L4905)
- [`Compiler::FinalizeTurbofanCompilationJob @ src/codegen/compiler.cc:4836`](../../../v8/src/codegen/compiler.cc#L4836)
- [`Compiler::DisposeTurbofanCompilationJob @ src/codegen/compiler.cc:4823`](../../../v8/src/codegen/compiler.cc#L4823)
- [`GetOrCompileOptimized @ src/codegen/compiler.cc:1317`](../../../v8/src/codegen/compiler.cc#L1317)
- [`Compiler::CompileOptimized @ src/codegen/compiler.cc:3491`](../../../v8/src/codegen/compiler.cc#L3491)
- [`CompileMaglev @ src/codegen/compiler.cc:1237`](../../../v8/src/codegen/compiler.cc#L1237)
- [`PublishMainThreadPendingAllocations @ src/compiler/pipeline.cc:773`](../../../v8/src/compiler/pipeline.cc#L773)

**为什么这么设计**

`GetOrCompileOptimized`（[`src/codegen/compiler.cc:1317`](../../../v8/src/codegen/compiler.cc#L1317)）按 `code_kind` 二选一：
`CodeKind::TURBOFAN_JS` → `CompileTurbofan`（`:1145`），否则 `DCHECK_EQ(code_kind, CodeKind::MAGLEV)` →
`CompileMaglev`（`:1237`）。`CompileMaglev` 里有一段关键逻辑：
如果请求是 concurrent 但 `maglev_concurrent_dispatcher()` 没启用，就把 `mode` **降级成同步**
（`:1266`），否则入队并
`function->SetTieringInProgress(isolate, true, osr_offset)` + `SetInterruptBudget(..., kRaise, CodeKind::MAGLEV)`。
这是「作业在跑就把预算抬起来，避免同一函数被重复请求」的落地。

`PipelineCompilationJob::PrepareJobImpl` 里 `InitializeHeapBroker()` 之前调
`isolate->heap()->PublishMainThreadPendingAllocations()`，并注释
「InitializeHeapBroker() and CreateGraph() may already use IsPendingAllocation」——
后台线程要读堆，就必须先把主线程的 pending allocation 发布出去，
否则后台会读到未发布的分配状态。这类「主线程先把堆状态做成可安全读的」动作，
是三层编译器共用的前置条件。

**常见误解**

> 「后台编译一完成就立刻生效。」

不是。后台只负责 `ExecuteJob`，finalize 必须在主线程
（`OptimizedCompilationJob` 类注释写明 Finalize「No dependency changes」），
而且 Maglev 与 Turbofan 各自的 finalize 入口不同
（`FinalizeMaglevCompilationJob` vs `FinalizeTurbofanCompilationJob`）。
更要紧的是 `InstallOptimizedFunctions` 会**主动丢弃**已经过期的作业
（已装过同 kind / context 已 detach / 反馈向量已没了），
所以「编译完成」不等于「会被装上」。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `TieringManager::OnInterruptTick` | [`src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602) | 分层决策唯一入口（handoff `H-EXEC-TO-TIERING`） |
| 2 | `TieringManager::Optimize` | [`src/execution/tiering-manager.cc:145`](../../../v8/src/execution/tiering-manager.cc#L145) | 决策落地：`RequestOptimization` |
| 3 | `TieringManager::MarkForMaglevOptimization` | [`src/execution/tiering-manager.cc:152`](../../../v8/src/execution/tiering-manager.cc#L152) | 手动/OSR 场景直指 Maglev |
| 4 | `TieringManager::MarkForTurboFanOptimization` | [`src/execution/tiering-manager.cc:161`](../../../v8/src/execution/tiering-manager.cc#L161) | 手动/OSR 场景直指 TurboFan |
| 5 | `TieringManager::MaybeOptimizeFrame` | [`src/execution/tiering-manager.cc:352`](../../../v8/src/execution/tiering-manager.cc#L352) | 帧级判断；含 OSR urgency 抬高 |
| 6 | `TieringManager::ShouldOptimize` | [`src/execution/tiering-manager.cc:447`](../../../v8/src/execution/tiering-manager.cc#L447) | 决策表本体（顺序即优先级） |
| 7 | `TieringManager::NotifyICChanged` | [`src/execution/tiering-manager.cc:514`](../../../v8/src/execution/tiering-manager.cc#L514) | IC 抖动时抬高预算（来自 FLOW-07） |
| 8 | `InterruptBudgetFor` | [`src/execution/tiering-manager.cc:210`](../../../v8/src/execution/tiering-manager.cc#L210) | 按 tier + OSR 状态算字节额度 |
| 9 | `TieringManager::InterruptBudgetFor` | [`src/execution/tiering-manager.cc:281`](../../../v8/src/execution/tiering-manager.cc#L281) | 外层：首次升 Sparkplug / 过大函数特例 |
| 10 | `OptimizationDecision` | [`src/execution/tiering-manager.cc:63`](../../../v8/src/execution/tiering-manager.cc#L63) | 决策值 = reason + code_kind + concurrency |
| 11 | `OptimizationDecision::Maglev` | [`src/execution/tiering-manager.cc:65`](../../../v8/src/execution/tiering-manager.cc#L65) | `kHotAndStable` + `CodeKind::MAGLEV` |
| 12 | `OptimizationDecision::TurbofanHotAndStable` | [`src/execution/tiering-manager.cc:70`](../../../v8/src/execution/tiering-manager.cc#L70) | `kHotAndStable` + `CodeKind::TURBOFAN_JS` |
| 13 | `FirstTimeTierUpToSparkplug` | [`src/execution/tiering-manager.cc:173`](../../../v8/src/execution/tiering-manager.cc#L173) | 「还没反馈向量」或「Ignition 且 kPending」 |
| 14 | `kMaxInterruptBudget` | [`src/execution/tiering-manager.cc:198`](../../../v8/src/execution/tiering-manager.cc#L198) | `INT_MAX/2`，防前向跳转加法溢出 |
| 15 | `Runtime_BytecodeBudgetInterrupt_Ignition` | [`src/runtime/runtime-internal.cc:482`](../../../v8/src/runtime/runtime-internal.cc#L482) | Ignition 侧回调入口 |
| 16 | `Runtime_BytecodeBudgetInterrupt_Sparkplug` | [`src/runtime/runtime-internal.cc:491`](../../../v8/src/runtime/runtime-internal.cc#L491) | Sparkplug 侧回调入口 |
| 17 | `Runtime_BytecodeBudgetInterrupt_Maglev` | [`src/runtime/runtime-internal.cc:495`](../../../v8/src/runtime/runtime-internal.cc#L495) | Maglev 侧回调入口 |
| 18 | `InterpreterAssembler::DecreaseInterruptBudget` | [`src/interpreter/interpreter-assembler.cc:1191`](../../../v8/src/interpreter/interpreter-assembler.cc#L1191) | 减去 weight 并判负 |
| 19 | `InterpreterAssembler::UpdateInterruptBudget` | [`src/interpreter/interpreter-assembler.cc:1175`](../../../v8/src/interpreter/interpreter-assembler.cc#L1175) | 真正写 `FeedbackCell::interrupt_budget_` |
| 20 | `InterpreterAssembler::JumpBackward` | [`src/interpreter/interpreter-assembler.cc:1248`](../../../v8/src/interpreter/interpreter-assembler.cc#L1248) | 循环回边处减预算 |
| 21 | `JumpLoop` | [`src/interpreter/interpreter-generator.cc:2473`](../../../v8/src/interpreter/interpreter-generator.cc#L2473) | Ignition 的 OSR 判据所在 handler |
| 22 | `BaselineCompiler::GenerateCode` | [`src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333) | Sparkplug 两遍线性扫描 |
| 23 | `BaselineCompiler::Build` | [`src/baseline/baseline-compiler.cc:373`](../../../v8/src/baseline/baseline-compiler.cc#L373) | 装成 `CodeKind::BASELINE` 的 Code |
| 24 | `BaselineCompiler::VisitJumpLoop` | [`src/baseline/baseline-compiler.cc:3046`](../../../v8/src/baseline/baseline-compiler.cc#L3046) | 先看 `osr_state_` 再决定是否 OSR |
| 25 | `BaselineCompiler::UpdateInterruptBudgetAndJumpToLabel` | [`src/baseline/baseline-compiler.cc:1056`](../../../v8/src/baseline/baseline-compiler.cc#L1056) | Sparkplug 减预算 + 调 runtime |
| 26 | `CanCompileWithBaseline` | [`src/baseline/baseline.cc:22`](../../../v8/src/baseline/baseline.cc#L22) | 进入 Sparkplug 的全部前置判据 |
| 27 | `GenerateBaselineCode` | [`src/baseline/baseline.cc:56`](../../../v8/src/baseline/baseline.cc#L56) | 构造 + GenerateCode + Build |
| 28 | `BaselineAssembler::AddToInterruptBudgetAndJumpIfNotExceeded` | [`src/baseline/x64/baseline-assembler-x64-inl.h:667`](../../../v8/src/baseline/x64/baseline-assembler-x64-inl.h#L667) | (x64) `addl` + `j(greater_equal)` |
| 29 | `CodeKind::BASELINE` | [`src/baseline/baseline-compiler.cc:382`](../../../v8/src/baseline/baseline-compiler.cc#L382) | Sparkplug 产出类型 |
| 30 | `MaglevCompiler::Compile` | [`src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90) | Maglev 全阶段序列 |
| 31 | `MaglevGraphBuilder` | [`src/maglev/maglev-graph-builder.h:102`](../../../v8/src/maglev/maglev-graph-builder.h#L102) | 字节码 → 显式 SSA CFG |
| 32 | `MaglevGraphBuilder::Build` | [`src/maglev/maglev-graph-builder.cc:16815`](../../../v8/src/maglev/maglev-graph-builder.cc#L16815) | 图构造入口 |
| 33 | `StraightForwardRegisterAllocator` | [`src/maglev/maglev-regalloc.h:154`](../../../v8/src/maglev/maglev-regalloc.h#L154) | Maglev 自有分配器（非 backend） |
| 34 | `MaglevCodeGenerator::Assemble` | [`src/maglev/maglev-code-generator.cc:1804`](../../../v8/src/maglev/maglev-code-generator.cc#L1804) | 直接往 `MaglevAssembler` 发射 |
| 35 | `MaglevCodeGenerator::Generate` | [`src/maglev/maglev-code-generator.cc:1829`](../../../v8/src/maglev/maglev-code-generator.cc#L1829) | 后台/主线程取 Code 的分叉 |
| 36 | `CodeKind::MAGLEV` | [`src/maglev/maglev-code-generator.cc:2066`](../../../v8/src/maglev/maglev-code-generator.cc#L2066) | Maglev 产出类型 |
| 37 | `ReduceInterruptBudgetForLoop::GenerateCode` | [`src/maglev/x64/maglev-ir-x64.cc:1212`](../../../v8/src/maglev/x64/maglev-ir-x64.cc#L1212) | (x64) Maglev 循环减预算节点 |
| 38 | `HandleInterruptsAndTiering` | [`src/maglev/x64/maglev-ir-x64.cc:1160`](../../../v8/src/maglev/x64/maglev-ir-x64.cc#L1160) | (x64) 减负后调 Maglev 的 runtime |
| 39 | `MaglevCompilationJob` | [`src/maglev/maglev-concurrent-dispatcher.h:26`](../../../v8/src/maglev/maglev-concurrent-dispatcher.h#L26) | Maglev 的三阶段作业 |
| 40 | `MaglevConcurrentDispatcher::EnqueueJob` | [`src/maglev/maglev-concurrent-dispatcher.cc:384`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L384) | 主线程入队 |
| 41 | `MaglevConcurrentDispatcher::FinalizeFinishedJobs` | [`src/maglev/maglev-concurrent-dispatcher.cc:391`](../../../v8/src/maglev/maglev-concurrent-dispatcher.cc#L391) | 主线程装 Code |
| 42 | `PipelineImpl::CreateGraph` | [`src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850) | TurboFan 图构造 + 内联 |
| 43 | `PipelineImpl::OptimizeTurbofanGraph` | [`src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884) | 类型化 → 降低 → 调度（本文出口） |
| 44 | `PipelineCompilationJob::ExecuteJobImpl` | [`src/compiler/pipeline.cc:785`](../../../v8/src/compiler/pipeline.cc#L785) | 唯一的前端分流点（turbolev / SoN） |
| 45 | `GenerateCodeFromTurboshaftGraph` | [`src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478) | 指令选择 → 分配 → 发射 |
| 46 | `TurboshaftAssemblerBuiltinCompilationJob` | [`src/compiler/pipeline.cc:2273`](../../../v8/src/compiler/pipeline.cc#L2273) | `kTSABuiltin`：原生 Turboshaft 图 |
| 47 | `CodeAssemblerTurboshaftCompilationJob` | [`src/compiler/pipeline.cc:2465`](../../../v8/src/compiler/pipeline.cc#L2465) | `kCSA`：CSA 图转 Turboshaft |
| 48 | `OptimizeTurboshaftGraph` | [`src/compiler/turboshaft/pipelines.h:221`](../../../v8/src/compiler/turboshaft/pipelines.h#L221) | 两条前端路径的汇合点 |
| 49 | `CreateGraphFromTurbofan` | [`src/compiler/turboshaft/pipelines.h:218`](../../../v8/src/compiler/turboshaft/pipelines.h#L218) | Sea-of-Nodes → Turboshaft CFG |
| 50 | `CreateGraphWithMaglev` | [`src/compiler/turboshaft/pipelines.h:184`](../../../v8/src/compiler/turboshaft/pipelines.h#L184) | `--turbolev` 前端 |
| 51 | `TurboshaftPipelineKind` | [`src/compiler/turboshaft/phase.h:181`](../../../v8/src/compiler/turboshaft/phase.h#L181) | `kJS` / `kWasm` / `kCSA` / `kTSABuiltin` / `kJSToWasm` |
| 52 | `Operation` | [`src/compiler/turboshaft/operations.h:979`](../../../v8/src/compiler/turboshaft/operations.h#L979) | Turboshaft IR 节点基类 |
| 53 | `Opcode` | [`src/compiler/turboshaft/operations.h:392`](../../../v8/src/compiler/turboshaft/operations.h#L392) | 由操作列表宏展开的 enum |
| 54 | `reducer_list_to_stack` | [`src/compiler/turboshaft/reducer-traits.h:65`](../../../v8/src/compiler/turboshaft/reducer-traits.h#L65) | reducer 列表折叠成继承栈 |
| 55 | `TURBOSHAFT_REDUCER_BOILERPLATE` | [`src/compiler/turboshaft/assembler.h:1022`](../../../v8/src/compiler/turboshaft/assembler.h#L1022) | reducer 的注入宏 |
| 56 | `AssembleCodePhase` | [`src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203) | Turboshaft 也走同一个 `CodeGenerator` |
| 57 | `InstructionSelector` | [`src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403) | 后端交界面（handoff `H-TIERING-TO-BACKEND`） |
| 58 | `InstructionSelector::ForTurboshaft` | [`src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434) | 唯一工厂，入参是 `turboshaft::Graph*` |
| 59 | `InstructionSelector::SelectInstructions` | [`src/compiler/backend/instruction-selector.h:460`](../../../v8/src/compiler/backend/instruction-selector.h#L460) | 图 → InstructionSequence |
| 60 | `Deoptimizer::DeoptimizeFunction` | [`src/deoptimizer/deoptimizer.cc:527`](../../../v8/src/deoptimizer/deoptimizer.cc#L527) | 单函数 deopt 入口 |
| 61 | `Deoptimizer::DeoptimizeMarkedCode` | [`src/deoptimizer/deoptimizer.cc:457`](../../../v8/src/deoptimizer/deoptimizer.cc#L457) | 改栈上返回地址 |
| 62 | `Deoptimizer::DoComputeOutputFrames` | [`src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718) | 重建未优化帧（handoff `H-TIERING-TO-DEBUG`） |
| 63 | `DispatchBuiltinFor` | [`src/deoptimizer/deoptimizer.cc:2082`](../../../v8/src/deoptimizer/deoptimizer.cc#L2082) | 决定回到 `kInterpreterEnterAtBytecode` 等 |
| 64 | `Code::SetMarkedForDeoptimization` | [`src/objects/code.cc:196`](../../../v8/src/objects/code.cc#L196) | 标记 + 改 dispatch entrypoint |
| 65 | `CodeKind` | [`src/objects/code-kind.h:36`](../../../v8/src/objects/code-kind.h#L36) | 四层 tier 的顺序由 enum 顺序定义 |
| 66 | `CodeKindCanDeoptimize` | [`src/objects/code-kind.h:88`](../../../v8/src/objects/code-kind.h#L88) | `BASELINE` 不在其中 → Sparkplug 不 deopt |
| 67 | `JSFunction::RequestOptimization` | [`src/objects/js-function.cc:252`](../../../v8/src/objects/js-function.cc#L252) | 写 `JSDispatchTable` 的 tiering 请求 |
| 68 | `JSDispatchTable::SetTieringRequest` | [`src/sandbox/js-dispatch-table-inl.h:184`](../../../v8/src/sandbox/js-dispatch-table-inl.h#L184) | 只换 entrypoint，不换 code |
| 69 | `TieringBuiltin` | [`src/builtins/builtins.h:74`](../../../v8/src/builtins/builtins.h#L74) | 枚举，由 `BUILTIN_LIST_BASE_TIERING` 生成 |
| 70 | `StartMaglevOptimizeJob` | [`src/builtins/js-trampoline-assembler.cc:150`](../../../v8/src/builtins/js-trampoline-assembler.cc#L150) | 下次调用才起 Maglev 后台作业 |
| 71 | `StartTurbofanOptimizeJob` | [`src/builtins/js-trampoline-assembler.cc:156`](../../../v8/src/builtins/js-trampoline-assembler.cc#L156) | 下次调用才起 TurboFan 后台作业 |
| 72 | `Runtime_StartMaglevOptimizeJob` | [`src/runtime/runtime-compiler.cc:361`](../../../v8/src/runtime/runtime-compiler.cc#L361) | 落到 `CompileOptimized(kConcurrent, MAGLEV)` |
| 73 | `Runtime_CompileOptimizedOSR` | [`src/runtime/runtime-compiler.cc:760`](../../../v8/src/runtime/runtime-compiler.cc#L760) | OSR 编译入口（目标是 Maglev） |
| 74 | `Runtime_CompileOptimizedOSRFromMaglev` | [`src/runtime/runtime-compiler.cc:816`](../../../v8/src/runtime/runtime-compiler.cc#L816) | Maglev 循环里 OSR 到 TurboFan |
| 75 | `FeedbackVector` | [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) | 分层输入（handoff `H-IC-TO-TIERING`） |
| 76 | `FeedbackVector::kMaxOsrUrgency` | [`src/objects/feedback-vector.h:386`](../../../v8/src/objects/feedback-vector.h#L386) | 实测 6（文档写 7，见 open_questions） |
| 77 | `CachedTieringDecision` | [`src/common/globals.h:3030`](../../../v8/src/common/globals.h#L3030) | PGO 用的分层决策缓存 |
| 78 | `OptimizingCompileDispatcher` | [`src/compiler-dispatcher/optimizing-compile-dispatcher.h:181`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.h#L181) | TurboFan 后台编译调度器 |
| 79 | `OptimizingCompileDispatcher::InstallOptimizedFunctions` | [`src/compiler-dispatcher/optimizing-compile-dispatcher.cc:323`](../../../v8/src/compiler-dispatcher/optimizing-compile-dispatcher.cc#L323) | 主线程装 Code，会丢弃过期作业 |
| 80 | `CompileMaglev` | [`src/codegen/compiler.cc:1237`](../../../v8/src/codegen/compiler.cc#L1237) | Maglev 作业构造与入队/同步分叉 |
| 81 | `GetOrCompileOptimized` | [`src/codegen/compiler.cc:1317`](../../../v8/src/codegen/compiler.cc#L1317) | 按 `code_kind` 二分到 Maglev / TurboFan |
| 82 | `Compiler::CompileOptimized` | [`src/codegen/compiler.cc:3491`](../../../v8/src/codegen/compiler.cc#L3491) | 分层请求的统一落地点 |
| 83 | `maglev` | [`src/flags/flag-definitions.h:605`](../../../v8/src/flags/flag-definitions.h#L605) | `--maglev`，`#ifdef V8_ENABLE_MAGLEV` 内默认 true |
| 84 | `sparkplug` | [`src/flags/flag-definitions.h:1263`](../../../v8/src/flags/flag-definitions.h#L1263) | `--sparkplug`，默认 `ENABLE_SPARKPLUG_BY_DEFAULT` |
| 85 | `baseline_batch_compilation` | [`src/flags/flag-definitions.h:1271`](../../../v8/src/flags/flag-definitions.h#L1271) | 批编译 Sparkplug，默认 true |
| 86 | `turbofan` | [`src/flags/flag-definitions.h:1379`](../../../v8/src/flags/flag-definitions.h#L1379) | `--turbofan`，`V8_ENABLE_TURBOFAN` 内默认 true |
| 87 | `turboshaft` | [`src/flags/flag-definitions.h:1697`](../../../v8/src/flags/flag-definitions.h#L1697) | `--turboshaft`，默认 true（JS 的 Turboshaft 阶段） |
| 88 | `turbolev` | [`src/flags/flag-definitions.h:1770`](../../../v8/src/flags/flag-definitions.h#L1770) | `--turbolev`，默认 **false** |
| 89 | `maglev_as_top_tier` | [`src/flags/flag-definitions.h:639`](../../../v8/src/flags/flag-definitions.h#L639) | 关掉 turbofan/turbolev，让 Maglev 当顶层 |
| 90 | `invocation_count_for_maglev` | [`src/flags/flag-definitions.h:1118`](../../../v8/src/flags/flag-definitions.h#L1118) | 非 Android 默认 400（Android 为 1000，见 `:1121`） |
| 91 | `invocation_count_for_turbofan` | [`src/flags/flag-definitions.h:1138`](../../../v8/src/flags/flag-definitions.h#L1138) | 默认 3000 |
| 92 | `invocation_count_for_feedback_allocation` | [`src/flags/flag-definitions.h:1113`](../../../v8/src/flags/flag-definitions.h#L1113) | 默认 8，决定首轮 budget |
| 93 | `max_optimized_bytecode_size` | [`src/flags/flag-definitions.h:1545`](../../../v8/src/flags/flag-definitions.h#L1545) | 默认 60KB，超了不优化 |
| 94 | `use_osr` | [`src/flags/flag-definitions.h:1564`](../../../v8/src/flags/flag-definitions.h#L1564) | 默认 true |
| 95 | `maglev_osr` | [`src/flags/flag-definitions.h:1565`](../../../v8/src/flags/flag-definitions.h#L1565) | 默认 true，决定 Maglev 是否可做 OSR 目标 |
| 96 | `profile_guided_optimization` | [`src/flags/flag-definitions.h:1891`](../../../v8/src/flags/flag-definitions.h#L1891) | 默认 true，启用 `CachedTieringDecision` 路径 |

---

## 5. 多实现说明（V8 特有，必须有）

### 5.1 本文覆盖了哪几条「同一件事的多份实现」

1. **「执行 JS」有五级**：Ignition（解释 `BytecodeArray`）、Sparkplug（`CodeKind::BASELINE`）、
   Maglev（`CodeKind::MAGLEV`）、TurboFan SoN 前端 + Turboshaft 中后端（`CodeKind::TURBOFAN_JS`）、
   以及 `--turbolev` 下的 Maglev 前端 + Turboshaft 中后端（同样是 `CodeKind::TURBOFAN_JS`）。
   **五级全部覆盖**，因为「分层」这件事本身要求横向对比。
2. **「优化编译作业」有三套类**，本文都覆盖了：`OptimizedCompilationJob`
   （[`src/codegen/compiler.h:415`](../../../v8/src/codegen/compiler.h#L415)）是公共三阶段基类；`TurbofanCompilationJob`（`:477`）
   是 TurboFan/Turboshaft 的作业；`MaglevCompilationJob`
   （[`src/maglev/maglev-concurrent-dispatcher.h:26`](../../../v8/src/maglev/maglev-concurrent-dispatcher.h#L26)）是 Maglev 自己的三阶段实现。
3. **「后台编译调度」有两套**，本文都覆盖：`OptimizingCompileDispatcher`（TurboFan/Turboshaft）
   与 `MaglevConcurrentDispatcher`（Maglev）。它们不共用队列、不共用线程池。

### 5.2 本文**不覆盖**哪几条，以及为什么

- **wasm 的分层**（Liftoff → Turboshaft，`TurboshaftPipelineKind::kWasm` / `kJSToWasm`）：
  归 FLOW-11。本文只说明「wasm 与 JS 共用 Turboshaft 中后端与 `InstructionSelector`」这一事实，
  不展开 Liftoff 与 `TriggerTierUp`。
- **非 x64 架构**：`src/baseline/<arch>/`、`src/maglev/<arch>/`、
  `src/compiler/backend/<arch>/` 各有平行实现（例如 Maglev 的减预算节点在
  `arm` / `arm64` / `loong64` / `s390` / `ppc` / `riscv` 各有一份）。
  本文按契约只写 x64，一句话对照：arm64 的 `MaglevAssembler` 走
  [`src/maglev/arm64/maglev-ir-arm64.cc:1149`](../../../v8/src/maglev/arm64/maglev-ir-arm64.cc#L1149) / `:1160` 的同一对 runtime 调用，
  分层逻辑（`TieringManager`）完全架构无关。
- **regexp 的编译**：`src/regexp/` 有自己的 `CompileIrregexpFromSource` /
  `FromBytecode`，不走这里的五级分层，归 FLOW-10。
- **snapshot 里的 code cache 与 mksnapshot 跳过 builtins 编译**：归 FLOW-13。

### 5.3 TurboFan 与 Turboshaft 当前各自负责哪些编译任务（含 flag 层面）

先给结论，再给依据。判断标准是**代码里实际调用了谁**，不是文档怎么说。

| 编译任务 | 前端图构造 | 中端优化 | 指令选择 / 寄存器分配 / 发射 |
|---|---|---|---|
| JS 函数（默认路径，turbolev 关闭） | **TurboFan SoN**（`PipelineImpl::CreateGraph` + `PipelineImpl::OptimizeTurbofanGraph`） | **Turboshaft**（`OptimizeTurboshaftGraph`） | **Turboshaft**（`PrepareForInstructionSelection` / `SelectInstructions` / `AllocateRegisters` / `AssembleCode`） |
| JS 函数（turbolev 打开） | **Maglev 前端**（`TurbolevFrontendPipeline` + `TurbolevGraphBuildingPhase`） | **Turboshaft** | **Turboshaft** |
| Maglev 层（`CodeKind::MAGLEV`） | Maglev 自有 SSA CFG | Maglev 自有 processor 链 | **Maglev 自有**（`StraightForwardRegisterAllocator` + `MaglevCodeGenerator`；只复用 `InstructionOperand` 与 `MacroAssembler`） |
| Sparkplug 层（`CodeKind::BASELINE`） | 无图（两遍线性扫描） | 无 | `BaselineAssembler`（`MacroAssembler` 之上），无寄存器分配 |
| CSA builtins（`TurboshaftPipelineKind::kCSA`） | CSA 先生成 **TF 图**，再 `CreateGraphFromTurbofan` | `OptimizeBuiltin` | Turboshaft |
| TSA builtins（`TurboshaftPipelineKind::kTSABuiltin`） | **直接生成 Turboshaft 图** | Turboshaft | Turboshaft |
| bytecode handler | 上面两者之一（`CodeKind::BYTECODE_HANDLER`） | — | Turboshaft |
| wasm（`kWasm` / `kJSToWasm`） | Turboshaft（归 FLOW-11） | Turboshaft | Turboshaft |

上表的每一格都有可实测的落点，逐条列在这里（前四行是 JS 的主路径）：

- 默认路径确实先走 SoN 再进 Turboshaft：[`PipelineCompilationJob::ExecuteJobImpl @ src/compiler/pipeline.cc:785`](../../../v8/src/compiler/pipeline.cc#L785)
  里 [`PipelineImpl::CreateGraph @ src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850) 与
  [`PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884) 之后才
  [`CreateGraphFromTurbofan @ src/compiler/turboshaft/pipelines.h:218`](../../../v8/src/compiler/turboshaft/pipelines.h#L218)。
- 两条路汇合后只跑一套后端：[`OptimizeTurboshaftGraph @ src/compiler/turboshaft/pipelines.h:221`](../../../v8/src/compiler/turboshaft/pipelines.h#L221)，
  然后是 [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)。
- turbolev 前端：[`CreateGraphWithMaglev @ src/compiler/turboshaft/pipelines.h:184`](../../../v8/src/compiler/turboshaft/pipelines.h#L184)，
  内部用 [`TurbolevFrontendPipeline @ src/compiler/turboshaft/turbolev-frontend-pipeline.h:17`](../../../v8/src/compiler/turboshaft/turbolev-frontend-pipeline.h#L17)
  与 [`TurbolevGraphBuildingPhase @ src/compiler/turboshaft/turbolev-graph-builder.h:19`](../../../v8/src/compiler/turboshaft/turbolev-graph-builder.h#L19)。
- Maglev 自建管线：[`MaglevCompiler::Compile @ src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90)
  到 [`MaglevCodeGenerator::Assemble @ src/maglev/maglev-code-generator.cc:1804`](../../../v8/src/maglev/maglev-code-generator.cc#L1804)，
  中间是 [`StraightForwardRegisterAllocator @ src/maglev/maglev-regalloc.h:154`](../../../v8/src/maglev/maglev-regalloc.h#L154)。
- Sparkplug 无图：[`BaselineCompiler::GenerateCode @ src/baseline/baseline-compiler.cc:333`](../../../v8/src/baseline/baseline-compiler.cc#L333)。
- CSA builtins：[`CodeAssemblerTurboshaftCompilationJob @ src/compiler/pipeline.cc:2465`](../../../v8/src/compiler/pipeline.cc#L2465)，
  它的 [`TurboshaftPipelineKind::kCSA @ src/compiler/pipeline.cc:2495`](../../../v8/src/compiler/pipeline.cc#L2495)。
- TSA builtins：[`TurboshaftAssemblerBuiltinCompilationJob @ src/compiler/pipeline.cc:2273`](../../../v8/src/compiler/pipeline.cc#L2273)，
  它的 [`kTSABuiltin @ src/compiler/pipeline.cc:2342`](../../../v8/src/compiler/pipeline.cc#L2342)。
- bytecode handler 的两个入口：[`NewBytecodeHandlerCompilationJob @ src/compiler/pipeline.cc:2576`](../../../v8/src/compiler/pipeline.cc#L2576)
  与 [`NewBytecodeHandlerCompilationJobTSA @ src/compiler/pipeline.cc:2596`](../../../v8/src/compiler/pipeline.cc#L2596)。
- 五种 pipeline kind 的枚举本体：[`TurboshaftPipelineKind @ src/compiler/turboshaft/phase.h:181`](../../../v8/src/compiler/turboshaft/phase.h#L181)
  （`kJS` / `kWasm` / `kCSA` / `kTSABuiltin` / `kJSToWasm`），wasm 的选择点在
  [`src/compiler/pipeline.cc:1582`](../../../v8/src/compiler/pipeline.cc#L1582) 的 `kJSToWasm`。

**flag 层面（全部实测默认值）**

- `--turboshaft`（[`src/flags/flag-definitions.h:1697`](../../../v8/src/flags/flag-definitions.h#L1697)）默认 **true**，
  描述为「enable TurboFan's Turboshaft phases for JS」。
  紧随其后的 `DEFINE_NEG_NEG_IMPLICATION(turboshaft, turbofan)`（`:1700`）配注释
  「Can't use Turbofan without Turboshaft.」（`:1699`）。
  语义是：`!turboshaft` ⇒ `turbofan = false`。**没有反向约束**，
  所以「有 Turboshaft 但没 TurboFan」是允许的配置（`--maglev-as-top-tier` 就是这种）。
- `--turbofan`（`:1379`）默认 true（受 `V8_ENABLE_TURBOFAN` 控制）。
- `--turbolev`（`:1770`）默认 **false**，描述为
  「use Turbolev (≈ Maglev + Turboshaft combined) as the 4th tier compiler instead of Turbofan」。
  历史佐证：`git log -S'DEFINE_BOOL(turbolev, false'` 命中
  `93ae729a4f9 Revert "[turbolev] Temporarily set --turbolev to true by default"`（2026-09-17），
  即「曾经临时默认开启，随后被 revert 回 false」。
- `--maglev`（`:605`）默认 true，但整块包在 `#ifdef V8_ENABLE_MAGLEV`（`:604`）里；
  未定义时退化为 `DEFINE_BOOL_READONLY(maglev, false, ...)`。
- `--maglev-as-top-tier`（`:639`）默认 false，
  通过 `DEFINE_NEG_IMPLICATION` 关掉 `turbofan`（`:642`）与 `turbolev`（`:643`）。
- `--maglev-osr`（`:1565`）默认 true；`--use-osr`（`:1564`）默认 true。
- `--profile-guided-optimization`（`:1891`）默认 true，
  它让 `CachedTieringDecision` 参与阈值选择（[`src/execution/tiering-manager.cc:247`](../../../v8/src/execution/tiering-manager.cc#L247) 起的 switch）。
- 构建期开关（不是 flag）：
  `v8_enable_experimental_tsa_builtins` 在 BUILD.gn 里默认 **false**
  （[`BUILD.gn:529`](../../../v8/BUILD.gn#L529)），且 `v8_enable_experimental_tq_to_tsa`（`:532`）蕴含它（`:897`）；
  `v8_enable_sparkplug` 默认 `!v8_jitless`（[`BUILD.gn:731`](../../../v8/BUILD.gn#L731)）；
  `v8_enable_maglev` 默认 `v8_enable_turbofan && <若干 arch>`（[`BUILD.gn:738`](../../../v8/BUILD.gn#L738)）。

**哪些结论无法在本树验证**

1. **发行构建的实际 flag 组合**：`DEFINE_BOOL` 的默认值只是「未显式传参时的初值」，
   真实产品还会被 `DEFINE_IMPLICATION` 链、embedder 的 flag 设置、
   以及 `FlagList::SetFlagsFromString` 改写。本树无法确定 Chrome/Node 最终取到哪一组。
2. **`V8_ENABLE_*` 宏的真实取值**：`v8_enable_maglev` / `v8_enable_sparkplug` /
   `v8_enable_turbofan` / `v8_enable_experimental_tsa_builtins` 是 BUILD.gn 的
   `declare_args`，需要 `gn args` 才能看到实际值；本树没有 `build/`、`buildtools/`、`out/`，
   **无法生成也无法读取 args**。
3. **`--no-turboshaft` 是否真的能跑到「纯 Sea-of-Nodes 后端」**：
   本树里没有任何代码用 `v8_flags.turboshaft` 选择 frontend（只有
   [`src/compiler/pipeline-data-inl.h:74`](../../../v8/src/compiler/pipeline-data-inl.h#L74) 与 [`src/compiler/js-intrinsic-lowering.cc:309`](../../../v8/src/compiler/js-intrinsic-lowering.cc#L309) 两处读取），
   所以按代码推断是**不能**；但「能不能」最终要靠构建+运行确认，
   而 `PipelineImpl::AllocateRegisters` / `FinalizeCode` / `CommitDependencies`
   这三个「无定义的声明」（[`src/compiler/pipeline.cc:184`](../../../v8/src/compiler/pipeline.cc#L184) / `:188` / `:191`）
   让我无法排除「某条配置下它们由别处提供」的可能。
4. **Turbolev 是否会在近期翻默认值**：`93ae729a4f9` 是 revert，
   说明项目内部对默认值有过反复；本树只反映当前 HEAD 的 `false`。
5. **`may_have_unverifiable_graph_` 与 `--turboshaft` 的耦合语义**：
   [`src/compiler/pipeline-data-inl.h:74`](../../../v8/src/compiler/pipeline-data-inl.h#L74) 用它控制「trace_turbo_json 时能否打印/验证图」，
   但注释（`:251`「RawMachineAssembler generally produces graphs which cannot be verified」）
   描述的是另一件事（CSA 来源的图）。两者为何共用一个字段，需要提交历史才能判定，
   本文只按代码陈述。

### 5.4 与仓库自带 `docs/` 的冲突（按契约 §四.6，以 `src/` 为准）

- `docs/runtime/tiering.md` 引用 `FeedbackVector::interrupt_budget_for_maglev_`，
  该符号**全树 0 命中**；Maglev 的预算实际读写 `FeedbackCell::interrupt_budget_`
  （[`src/objects/feedback-cell.h:70`](../../../v8/src/objects/feedback-cell.h#L70)，x64 上的读写点
  [`src/maglev/x64/maglev-ir-x64.cc:1197`](../../../v8/src/maglev/x64/maglev-ir-x64.cc#L1197)）。
- `docs/runtime/tiering.md` 称「`TieringState`: `StartMaglevOptimizeJob` ...」，
  但 `TieringState` 作为类型**全树不存在**（只有
  `kTieringStateInProgressBlocksTierup`（[`src/common/globals.h:3006`](../../../v8/src/common/globals.h#L3006)）这类常量与 `ChecksTieringState()` 方法）；
  实际枚举名是 `TieringBuiltin`（[`src/builtins/builtins.h:74`](../../../v8/src/builtins/builtins.h#L74)）。
- `docs/runtime/tiering.md` 称 `osr_urgency` 为 `0..kMaxOsrUrgency = 7`，
  实测 `FeedbackVector::kMaxOsrUrgency = 6`（[`src/objects/feedback-vector.h:386`](../../../v8/src/objects/feedback-vector.h#L386)）。
- `docs/runtime/tiering.md` 与 `docs/compiler/sparkplug/compiler-sparkplug.md` 里出现的
  「~1 ms」「~20-40% faster」「~10x」等数字**本文一律不采用**：
  本树无法构建运行，且契约禁止把性能数字写成陈述。
- `docs/compiler/turboshaft/compiler-turboshaft.md` 把 Turbolev 画成 **Default**、
  把 Sea-of-Nodes 画成 `--no-turbolev`；代码实测 `--turbolev` 默认 **false**
  （[`src/flags/flag-definitions.h:1770`](../../../v8/src/flags/flag-definitions.h#L1770)），默认路径是 Sea-of-Nodes 前端。
- `docs/compiler/maglev/compiler-maglev.md` 称 Maglev 的图构造是
  「the default Turbolev frontend」；同上，默认不是 turbolev。
  该文档对 `MaglevCompiler::Compile` 阶段序列的描述与
  [`src/maglev/maglev-compiler.cc:90`](../../../v8/src/maglev/maglev-compiler.cc#L90) 起的代码一致，这部分可采信。

---

## 6. 与其他流程的衔接

只用契约冻结的 4 个 handoff。每个 `to` 的行号都是本文实测值。

- **入 ← FLOW-04**，`anchor_id: H-EXEC-TO-TIERING`
  - from：Ignition/Sparkplug 的 `JumpLoop` 或函数入口把 `FeedbackCell::interrupt_budget_` 减到负，
    经 `Runtime::kBytecodeBudgetInterrupt_Ignition` / `_Sparkplug` 回调
  - to：[`TieringManager::OnInterruptTick @ src/execution/tiering-manager.cc:602`](../../../v8/src/execution/tiering-manager.cc#L602)
  - 边界说明：FLOW-04 负责「预算怎么被减、字节码怎么执行」，
    本文从「上界被越过之后」开始；两边共用同一个 `OnInterruptTick` 符号。

- **入 ← FLOW-07**，`anchor_id: H-IC-TO-TIERING`
  - from：IC 状态变化写回反馈向量，并（在未升 baseline 前）延长中断预算
  - to：[`FeedbackVector @ src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306)
  - 边界说明：[`TieringManager::NotifyICChanged @ src/execution/tiering-manager.cc:514`](../../../v8/src/execution/tiering-manager.cc#L514)
    是 FLOW-07 到本文的实际调用桥；本文只把它当「阈值扰动信号」，不解释 IC 状态机。

- **出 → FLOW-06**，`anchor_id: H-TIERING-TO-BACKEND`
  - from：两条前端路径汇合后的 Turboshaft 图，经
    `PrepareForInstructionSelection` → `SelectInstructions` 产生 `InstructionSequence`
  - to：[`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
  - 边界说明：[`InstructionSelector::SelectInstructions @ src/compiler/backend/instruction-selector.h:460`](../../../v8/src/compiler/backend/instruction-selector.h#L460)
    是这条 handoff 的实际交接函数；指令选择规则、寄存器分配算法、x64 发射细节全部归 FLOW-06。

- **出 → FLOW-12**，`anchor_id: H-TIERING-TO-DEBUG`
  - from：优化帧被标记失效后重建未优化帧，调试器与栈回溯看到的帧形态由此决定
  - to：[`Deoptimizer::DoComputeOutputFrames @ src/deoptimizer/deoptimizer.cc:1718`](../../../v8/src/deoptimizer/deoptimizer.cc#L1718)
  - 边界说明：断点、单步、`Debug::Break` 归 FLOW-12；
    本文只说「deopt 后栈上出现的是 `TranslatedFrame::kUnoptimizedFunction` 帧，
    PC 落在 `Builtin::kInterpreterEnterAtBytecode` / `kInterpreterEnterAtNextBytecode`」。

---

## 7. open_questions

1. `TieringManager::Baseline(Tagged<JSFunction>, OptimizationReason)` 在
   [`src/execution/tiering-manager.h:58`](../../../v8/src/execution/tiering-manager.h#L58) 有声明，但全树搜不到定义、也搜不到调用者。
   是遗留声明，还是由某处宏/模板提供，本树读不出来。
2. `PipelineImpl::AllocateRegisters` / `PipelineImpl::FinalizeCode` /
   `PipelineImpl::CommitDependencies` 在 [`src/compiler/pipeline.cc:184`](../../../v8/src/compiler/pipeline.cc#L184) / `:188` / `:191`
   有声明但无定义，全树也无调用者（与契约 E16 的「死路径」同类）。
   它们与 `turboshaft::Pipeline` 上的同名方法是什么关系，需要编译/链接才能判定。
3. deopt 之后到底回 Ignition 还是 Sparkplug：`DoComputeUnoptimizedFrame` 的注释
   （[`src/deoptimizer/deoptimizer.cc:2142`](../../../v8/src/deoptimizer/deoptimizer.cc#L2142)）说 baseline 帧会被「convert」，
   但 `DispatchBuiltinFor`（`:2082`）只返回 `kInterpreterEnterAtBytecode` /
   `kInterpreterEnterAtNextBytecode`；真正转 baseline 的分支在
   interpreter entry trampoline 的 `is_baseline`（[`src/builtins/x64/builtins-x64.cc:1466`](../../../v8/src/builtins/x64/builtins-x64.cc#L1466)）。
   这条二级跳转是否总被执行、在什么条件下不执行，需要运行时观察。
4. `FeedbackVector::kMaxOsrUrgency` 实测为 6（[`src/objects/feedback-vector.h:386`](../../../v8/src/objects/feedback-vector.h#L386)），
   而 `OsrUrgencyBits` 占 3 位（可到 7）。第 7 档是有意保留还是文档笔误，
   代码无注释说明。
5. `--no-turboshaft` 的语义边界：本树只有 2 处读取 `v8_flags.turboshaft`，
   都不参与 frontend 选择，按代码它是「关 turboFan 的开关」而不是「关 Turboshaft 的开关」。
   是否存在构建期开关能真正移除 Turboshaft，需要看 BUILD.gn 之外的生成逻辑（不在此树）。
6. `maglev::IsMaglevEnabled()`（[`src/codegen/compiler.h:59`](../../../v8/src/codegen/compiler.h#L59)）只是
   `return v8_flags.maglev;`，而 `V8_ENABLE_MAGLEV` 是构建期宏。
   在 `V8_ENABLE_MAGLEV` 未定义的构建里 `CompileMaglev` 直接 `UNREACHABLE()`——
   这种构建下 `--maglev` 是只读 false，但 `--maglev-as-top-tier` 的 implication
   是否仍会把 `turbofan` 关掉（从而得到「无顶层」配置），本树无法验证。
7. `MaglevAssembler` 复用 `compiler::InstructionOperand` / `AllocatedOperand`
   （[`src/maglev/maglev-regalloc-data.h:76`](../../../v8/src/maglev/maglev-regalloc-data.h#L76)、[`src/maglev/maglev-ir.h:10489`](../../../v8/src/maglev/maglev-ir.h#L10489)）
   却不复用 backend 的 `InstructionSequence`。这条边界是刻意设计还是历史耦合，
   代码里没有注释；`MaglevCodeGenerator` 还独立维护了一套
   `src/codegen/maglev-safepoint-table.h`，与 TurboFan 的
   `src/codegen/safepoint-table.h` 并列，原因未写明。
8. `docs/compiler/turboshaft/compiler-turboshaft.md` 与
   `docs/compiler/maglev/compiler-maglev.md` 都把 Turbolev 描述为默认，
   与 `--turbolev` 默认 false 冲突。文档作者是否在预期即将翻默认值，
   只能靠仓库外信息判断。
9. 本树无法回答的一切「实际表现」问题：升层序列、deopt 频率、
   后台编译与主线程的重叠、`--baseline-batch-compilation` 的批阈值
   （[`src/flags/flag-definitions.h:1302`](../../../v8/src/flags/flag-definitions.h#L1302)，默认 4KB）在真实负载下的影响、
   以及任何耗时/加速比数字——因为 `d8`、`mksnapshot`、`turbolizer` 全部不可用。
