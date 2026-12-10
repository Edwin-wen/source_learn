---
doc_id: FLOW-06
title: 机器码后端：指令选择 → 寄存器分配 → 发射（Turboshaft Graph → InstructionSequence → Allocated Sequence → InstructionStream）
owner: flow-backend
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/compiler/backend/：instruction.h（InstructionOperand / UnallocatedOperand / Instruction / InstructionBlock / InstructionSequence / PhiInstruction / FrameStateDescriptor / Constant）、instruction.cc、instruction-codes.h（ArchOpcode 与 AddressingMode 的位域编码）、instruction-selector.h / .cc（InstructionSelector、OperandGenerator、SelectInstructions、VisitBlock、VisitNode、CanCover）、instruction-selector-impl.h、instruction-scheduler.h / .cc 与 x64/instruction-scheduler-x64.cc、register-allocator.h / .cc（RegisterAllocationData、ConstraintBuilder、LiveRangeBuilder、LinearScanAllocator、OperandAssigner、LiveRangeConnector、ReferenceMapPopulator）、register-allocation.h、spill-placer.h / .cc、gap-resolver.h / .cc、frame-elider.h / .cc、jump-threading.h / .cc、move-optimizer.h / .cc、code-generator.h / .cc（CodeGenerator、AssembleCode、AssembleInstruction、RecordCallPosition、RecordSafepoint、GenerateDeoptimizationData、BuildCodeObject 的调用侧）、code-generator-impl.h（InstructionOperandConverter）"
  - "src/compiler/backend/x64/：code-generator-x64.cc（9488 行：X64OperandConverter、AssembleArchInstruction、AssembleArchBranch / TableSwitch / Select、AssembleConstructFrame、AssembleReturn、AssembleMove / AssembleSwap、FinishCode）、instruction-selector-x64.cc（6586 行：Visit* 的 x64 实现）、instruction-scheduler-x64.cc（SchedulerSupported / GetInstructionTargetFlags / GetInstructionLatency）、instruction-codes-x64.h、unwinding-info-writer-x64.cc"
  - "src/codegen/：assembler.h（AssemblerBase）、x64/assembler-x64.h / .cc（Assembler，642 / 5413 行）、macro-assembler-base.h（MacroAssemblerBase）、shared-ia32-x64/macro-assembler-shared-ia32-x64.h（SharedMacroAssemblerBase / SharedMacroAssembler）、x64/macro-assembler-x64.h / .cc（MacroAssembler，69 / 5558 行）、code-desc.h / .cc（CodeDesc 的 metadata 偏移字段）、safepoint-table.h / .cc 与 safepoint-table-base.h（SafepointTableBuilder / SafepointEntry / SafepointTable）、handler-table.h / .cc（HandlerTable 的 return 表）、source-position-table.h（SourcePositionTableBuilder）、register-configuration.h / .cc（RegisterConfiguration::Default 与受限可分配寄存器）、x64/register-x64.h"
  - "src/objects/：instruction-stream.h / -inl.h（InstructionStream 的 instructions + metadata 两段布局、kMetadataAlignment、instruction_start）、code.h / -inl.h / code.cc（Code::SourcePosition、SourcePositionTable、has_handler_table）"
  - "src/compiler/turboshaft/：pipelines.h / .cc（Pipeline::PrepareForInstructionSelection / SelectInstructions / AllocateRegisters / AssembleCode / GenerateCode 的两趟跳转优化、BuiltinPipeline）、instruction-selection-phase.h / .cc（InstructionSelectionPhase::Run → InstructionSelector::ForTurboshaft）、register-allocation-phase.h（Phase 结构体到 RegisterAllocator 各阶段的绑定）、phase.h / phase.cc（InitializeInstructionComponent / InitializeRegisterComponent）"
  - "src/compiler/：pipeline.cc（GenerateCodeFromTurboshaftGraph 的三步驱动、CodeAssemblerCompilationJob 与 CodeAssemblerTurboshaftCompilationJob）、pipeline-data-inl.h（InitializeCodeGenerator）、frame.h（Frame::AllocateSpillSlot 与 tagged_slots）、scheduler.cc（Scheduler::ComputeSchedule，仅用于 CSA 的 TurboFan→Turboshaft 桥）"
  - "元数据消费侧（只在 §3.7 引锚点，不展开流程）：src/execution/frames.cc（IterateTurbofanJSOptimizedFrame / GetSafepointEntryFromCodeCache / OptimizedJSFrame::LookupExceptionHandlerInTable / VisitSpillSlots）、src/objects/abstract-code.cc（AbstractCode::SourcePosition）、src/objects/call-site-info.cc（ComputeSourcePosition）、src/heap/factory.cc（CodeBuilder::BuildInternal 把 CodeDesc 偏移写进 Code）"
scope_out:
  - "优化图的构造、reducer 与 Turboshaft 各优化 phase（FLOW-05）；本文只从「Graph 已调度、可做指令选择」这一状态开始"
  - "对象语义、Map/Descriptor/IC（FLOW-07）；本文只说明 safepoint 表里的 tagged slot 位图最终指向堆对象"
  - "wasm 专用后端路径（Liftoff 自有寄存器分配与发射，FLOW-11）；本文只在 §5 说明它不复用本文链路"
  - "Maglev 与 Sparkplug 的自有 codegen（FLOW-05）；本文只在 §5 划清边界"
  - "代码空间的分配、写保护与 Flush（FLOW-08/FLOW-09）；本文只到 CodeDesc → InstructionStream 的接口"
  - "x64 之外的架构（arm64 仅在必要时一句话对照）；ia32 / arm / mips64 / ppc / riscv / s390 / loong64 一律不展开"
entry_anchor: "InstructionSelector @ src/compiler/backend/instruction-selector.h:403"
exit_anchor:  "CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232"
handoff:
  - peer: FLOW-05
    direction: in
    anchor_id: "H-TIERING-TO-BACKEND"
    from: "Turboshaft 图已建好、已调度、special RPO 与 deferred 标记已定（Pipeline::PrepareForInstructionSelection 之后）"
    to:   "CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-BUILTINS-TO-BACKEND"
    from: "CodeStubAssembler 生成的图（CSA / TSA builtin）"
    to:   "CodeStubAssembler @ src/codegen/code-stub-assembler.h:71"
  - peer: FLOW-11
    direction: out
    anchor_id: "H-BACKEND-TO-WASM"
    from: "本文这三步（选择→分配→发射）对 wasm 函数同样适用，但 wasm 由自己的 CompilationUnit 调度"
    to:   "WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8）：所有「某个图会选中哪条 x64 指令」「某个值被分到哪个物理寄存器」「某个调用点有几个 tagged spill slot」的结论都是读代码推断"
  - "无法用 --print-code / --print-opt-code / --trace-turbo / --trace-turbo-alloc / --trace-turbo-graph 观察真实的指令序列、真实的分配结果与真实的 safepoint 位图"
  - "无法验证 --turbo-instruction-scheduling（默认 false）与 --experimental-turbo-instruction-scheduling 打开后的真实调度顺序；也无法验证 x64 上 macro-fusion 判定的实际收益"
  - "无法验证 --turbo-rewrite-far-jumps 两趟重跑在 mksnapshot 里的真实触发率与短跳比例（只能读 JumpOptimizationInfo 的收集/优化两态逻辑）"
  - "无法测量一次编译中指令选择、寄存器分配、发射三段的真实耗时占比（RuntimeCallStats 的计数器名可读，数值不可得）"
  - "无法验证 CodePageMemoryModificationScope / WritableJitAllocation 在 code space 写保护下的真实行为（需要运行期权限切换）"
open_questions:
  - "InstructionSelector::ForTurbofan（接受 const Schedule* 的 Sea-of-Nodes 入口）在 src/ 内**已无任何调用点**：InstructionSelector 只有 ForTurboshaft 一个工厂（instruction-selector.cc:4586），另一处 InstructionSelector(...) 是它内部的构造函数转发（:4596）。test/unittests/compiler/backend/instruction-selector-unittest.cc:48 仍写 ForTurbofan，但该文件整体被 `#if 0`（第 21 行）与 TODO(391750831) 关掉，且 test/unittests/BUILD.gn:666 仍把它列进 sources——**本树无法构建，无法确认这个死代码是否真的不参与编译**。"
  - "test/unittests/compiler/backend/instruction-unittest.cc:82 用 InstructionSequence::InstructionBlocksFor(main_zone(), &schedule) 走 Schedule 重载；src/ 内该重载的唯一生产调用点在 pipeline-data-inl.h:447 的 PipelineData::InitializeInstructionSequence，而该函数在 src/ 与 test/ 内**均无调用者**（grep 仅命中定义本身）。它是否为待删除的遗留路径无法从本树确认。"
  - "InstructionBlock 的 PGO 分支（BUILTIN_BLOCK_POSITION 宏、BlockPositioningPhase、pgo_execution_count）在默认构建下是否生效，取决于该宏的编译开关；BUILD.gn 的声明值可读，但本树无法构建，无法确认默认配置下该宏是否被定义。"
  - "LinearScanAllocator 的复杂度在注释里没有承诺；「线性扫描」这一名字与 register-allocator.h 的分阶段注释（Phase 1–9）一致，但代码同时做了循环感知的拆分（FindOptimalSplitPos 会把拆分点外提到循环头之前），与教科书线性扫描不同。本树无法用 benchmark 验证它在真实函数上的行为上界。"
  - "safepoint 位图的编码（SafepointTableBuilder 的公共位 + tail）在 safepoint-table.cc 里的压缩细节未逐一展开；只确认了 Emit 的入口与消费侧的 FindEntry。"
  - "源码树自带 docs/codegen/assembler-architecture.md 把 PipelineData::ClearCodegenComponent 描述为「丢弃第一趟 codegen 输出并重跑指令选择、寄存器分配、代码装配」。实测 pipelines.cc:159 调用的确实是 data()->ClearCodegenComponent()（phase.h:278），两趟重跑也在 GenerateCode 里（:143-168）；但该 doc 未提「第二趟不重跑 PrepareForInstructionSelection」，本文按代码写。"
  - "本树无法确认 x64 上 kFPAliasing 的取值路径（register-configuration.cc 的 get_num_allocatable_double_registers 等静态函数）在指针压缩 + SIMD256 组合下的实际分支，只能读到条件编译结构。"
  - "分配阶段的 phase 结构体与 RegisterAllocator 的方法不是一一对应：AssignSpillSlots 与 CommitAssignment 都落在 OperandAssigner 里，读代码时不能把 phase 名当方法名去找。"
  - "CodeGenerator::AssembleCode 尾部（:459-461）留着 TODO(jgruber)：把三张表的内联发射搬进一个架构无关的 FinishCode。当前 FinishCode 在 x64 上只做 PatchConstPool，这个「语义分裂」是作者自己标记的待整理项。"
---

# FLOW-06 机器码后端：指令选择 → 寄存器分配 → 发射

## 1. 一句话总览

本文从 `InstructionSelector` @ [src/compiler/backend/instruction-selector.h:403](../../../v8/src/compiler/backend/instruction-selector.h#L403) 进，到 `CodeGenerator::AssembleCode` @ [src/compiler/backend/code-generator.cc:232](../../../v8/src/compiler/backend/code-generator.cc#L232) 出，跨 **2 层**（优化层 → 后端的机器码层）但内部是 **3 个数据结构阶段**：已调度的 Turboshaft `Graph`（`OpIndex` 引用）经 `InstructionSelector::SelectInstructions` 变成 **`InstructionSequence`**（含 `InstructionBlock` / `Instruction` / `UnallocatedOperand`，虚拟寄存器编号，物理寄存器尚未定），再经 `RegisterAllocationData` 驱动的一串 phase（建约束 → 建活跃区间 → 线性扫描 → 分配 spill slot → 提交 → 连边 → 填引用图）变成**分配后的 `InstructionSequence`**（`UnallocatedOperand` 被改写成 `AllocatedOperand`：物理寄存器或栈槽），最后由 `CodeGenerator` 逐条 `Instruction` 调 `MacroAssembler`（`Assembler` + V8 约定）把 x64 字节写进 `AssemblerBuffer`，同时把 safepoint / source position / handler 三张表与代码**一起**产进同一个 `InstructionStream` 的 metadata 段。

三步的驱动点在 `GenerateCodeFromTurboshaftGraph` @ [src/compiler/pipeline.cc:478](../../../v8/src/compiler/pipeline.cc#L478)：`PrepareForInstructionSelection`（:488）→ `SelectInstructions`（:489）→ `AllocateRegisters`（:494）→ `AssembleCode`（:497）。这个顺序不是风格选择，而是数据结构的前置条件（§3.3 与 §3.6 各解释一次）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant P as Pipeline::GenerateCode
    participant ISP as InstructionSelectionPhase
    participant IS as InstructionSelector
    participant SEQ as InstructionSequence
    participant RA as Pipeline::AllocateRegisters
    participant LSA as LinearScanAllocator
    participant CG as CodeGenerator
    participant MASM as MacroAssembler (x64)
    participant ASM as Assembler (x64)
    participant FAC as Factory::CodeBuilder

    P->>ISP: PrepareForInstructionSelection(profile)
    ISP->>SEQ: InstructionBlocksFor(zone, graph) + new InstructionSequence
    P->>ISP: SelectInstructions(linkage)
    ISP->>IS: InstructionSelector::ForTurboshaft(...)
    IS->>SEQ: SelectInstructions() 逐块 VisitBlock / VisitNode
    IS-->>SEQ: Emit(ArchOpcode, outputs, inputs, temps)
    Note over SEQ: 操作数仍是 UnallocatedOperand<br/>虚拟寄存器由 NextVirtualRegister 编号
    P->>RA: AllocateRegisters(call_descriptor)
    RA->>RA: MeetRegisterConstraintsPhase
    RA->>RA: ResolvePhisPhase / BuildLiveRangesPhase
    RA->>LSA: AllocateGeneralRegistersPhase<LinearScanAllocator>
    LSA->>LSA: AllocateRegisters() 主循环
    LSA->>LSA: TryAllocatePreferredReg / TryAllocateFreeReg / AllocateBlockedReg / Spill
    RA->>RA: AssignSpillSlotsPhase
    RA->>RA: CommitAssignmentPhase（Unallocated → Allocated）
    RA->>RA: ConnectRanges / ResolveControlFlow / PopulateReferenceMaps
    P->>CG: AssembleCode(linkage)
    CG->>MASM: AssembleBlock → AssembleInstruction → AssembleArchInstruction
    MASM->>MASM: AssembleMove / AssembleArchBranch / AssembleConstructFrame
    MASM->>ASM: movq / callq / jcc 等逐条编码
    CG->>MASM: FinishCode → safepoints()->Emit + HandlerTable::EmitReturnTableStart
    CG->>FAC: BuildCodeObject → GetCode(desc) → CodeBuilder::BuildInternal
    FAC-->>P: Handle<Code>（instruction + metadata 两段）
```

## 3. 分阶段正文

### 3.1 阶段一：进入后端——先把 `Graph` 变成"有块、有编号"的空壳

**做什么**：指令选择不是从零开始的。`InstructionSelectionPhase::Run` 第一件事是 `data->InitializeInstructionComponent(call_descriptor)`，它用 `InstructionSequence::InstructionBlocksFor(zone, graph)` 按图的基本块建出一组 `InstructionBlock`（RPO 编号、前驱/后继、是否 handler、是否 needs_frame），再 `new InstructionSequence`。此时序列里**一条指令都没有**，虚拟寄存器计数为 0。注意这一步不叫"scheduler"——Turboshaft 的图已经是块内有序的，`InstructionBlocksFor` 只用 `LoopFinder` 补出每个块的 loop header，**没有全局调度器**。

**关键锚点**

- [`InstructionSelectionPhase::Run @ src/compiler/turboshaft/instruction-selection-phase.cc:367`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L367)
- [`InstructionSelector::ForTurboshaft @ src/compiler/turboshaft/instruction-selection-phase.cc:376`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L376)
- [`PipelineData::InitializeInstructionComponent @ src/compiler/turboshaft/phase.h:301`](../../../v8/src/compiler/turboshaft/phase.h#L301)
- [`InstructionSequence::InstructionBlocksFor @ src/compiler/backend/instruction.cc:800`](../../../v8/src/compiler/backend/instruction.cc#L800)
- [`InstructionBlock @ src/compiler/backend/instruction.h:1789`](../../../v8/src/compiler/backend/instruction.h#L1789)
- [`InstructionSelector::ForTurboshaft @ src/compiler/backend/instruction-selector.cc:4586`](../../../v8/src/compiler/backend/instruction-selector.cc#L4586)
- [`Pipeline::PrepareForInstructionSelection @ src/compiler/turboshaft/pipelines.h:292`](../../../v8/src/compiler/turboshaft/pipelines.h#L292)

**为什么这么设计**：把"建块"和"填指令"拆开，是因为寄存器分配需要**跨块的活跃性信息**，而活跃性只能在块边界上算（live-in / live-out 集合按 `InstructionBlockCount()` 建数组）。如果指令选择边选边建块，块的后继关系要等选完才知道，`RegisterAllocationData` 就无法提前按块数分配 `live_in_sets_` / `live_out_sets_`（[register-allocator.cc:1154](../../../v8/src/compiler/backend/register-allocator.cc#L1154) 的构造函数正是按 `code->InstructionBlockCount()` 建的）。反过来先建空块，指令选择时每块的 `code_start` / `code_end` 只是往里填一段连续区间，活跃性算法就可以当"块大小已知、内容后填"处理。

`InstructionBlocksFor` 还有第二个重载接受 `const Schedule*`（[instruction.cc:785](../../../v8/src/compiler/backend/instruction.cc#L785)），那是 Sea-of-Nodes 时代留下的；今天的 `ForTurboshaft` 只走 `Graph` 重载（[phase.h:306](../../../v8/src/compiler/turboshaft/phase.h#L306)）。这个遗留重载在生产路径上**没有调用者**（见 open_questions 第 2 条）。

**常见误解**：以为"指令选择之前要跑一个 scheduler 把图排成线性顺序"。在 Turboshaft 里这一步不存在——图从构造时就已经把操作按块内顺序放好了（这也是 `docs/compiler/why-cfg.md:43` 说的"Turboshaft needs no global Scheduler pass before instruction selection"）。真正还在用 `Scheduler::ComputeSchedule`（[scheduler.cc:50](../../../v8/src/compiler/scheduler.cc#L50)）的，是 CSA builtin 那条"TurboFan 图 → Turboshaft 图"的桥（[pipeline.cc:1989](../../../v8/src/compiler/pipeline.cc#L1989) / 2504 的 `ComputeScheduledGraph`），以及 `test/unittests` 里的遗留用例。

### 3.2 阶段二：`InstructionSequence` 这一层到底装了什么

**做什么**：`InstructionSequence` 是"架构相关、但还没定物理位置"的机器码表示。它装：一串 `Instruction`（每条 = 一个 `InstructionCode` 位域 + 若干 `InstructionOperand`，操作数分 outputs / inputs / temps 三段）、按 RPO 编好的 `InstructionBlock`（每块给出自己的指令区间与 phi 列表）、虚拟寄存器 → `MachineRepresentation` 的映射表（`GetRepresentation` / `MarkAsRepresentation`）、以及每块末尾的 `PhiInstruction` 与 `DeoptimizationEntry` 的 frame-state 描述符。

**关键锚点**

- [`InstructionSequence @ src/compiler/backend/instruction.h:1929`](../../../v8/src/compiler/backend/instruction.h#L1929)
- [`InstructionSequence::NextVirtualRegister @ src/compiler/backend/instruction.cc:977`](../../../v8/src/compiler/backend/instruction.cc#L977)
- [`Instruction @ src/compiler/backend/instruction.h:996`](../../../v8/src/compiler/backend/instruction.h#L996)
- [`InstructionOperand @ src/compiler/backend/instruction.h:50`](../../../v8/src/compiler/backend/instruction.h#L50)
- [`InstructionOperand::Kind @ src/compiler/backend/instruction.h:54`](../../../v8/src/compiler/backend/instruction.h#L54)
- [`UnallocatedOperand @ src/compiler/backend/instruction.h:199`](../../../v8/src/compiler/backend/instruction.h#L199)
- [`UnallocatedOperand::ExtendedPolicy @ src/compiler/backend/instruction.h:203`](../../../v8/src/compiler/backend/instruction.h#L203)
- [`AllocatedOperand @ src/compiler/backend/instruction.h:641`](../../../v8/src/compiler/backend/instruction.h#L641)
- [`ConstantOperand @ src/compiler/backend/instruction.h:414`](../../../v8/src/compiler/backend/instruction.h#L414)
- [`PhiInstruction @ src/compiler/backend/instruction.h:1764`](../../../v8/src/compiler/backend/instruction.h#L1764)
- [`DeoptimizationEntry @ src/compiler/backend/instruction.h:1729`](../../../v8/src/compiler/backend/instruction.h#L1729)
- [`FrameStateDescriptor @ src/compiler/backend/instruction.h:1619`](../../../v8/src/compiler/backend/instruction.h#L1619)
- [`Instruction::opcode @ src/compiler/backend/instruction.h:1036`](../../../v8/src/compiler/backend/instruction.h#L1036)
- [`Instruction::IsCall @ src/compiler/backend/instruction.h:1082`](../../../v8/src/compiler/backend/instruction.h#L1082)
- [`Instruction::tagged_slots @ src/compiler/backend/instruction.h:1090`](../../../v8/src/compiler/backend/instruction.h#L1090)

**为什么这么设计**：这一层存在的理由只有一个——**物理位置的选择必须被推迟，而且只能被推迟一次**。图里的值是 SSA 的、数量无上界；x64 只有有限个通用寄存器（`RegisterConfiguration::Default()` 给出可分配集合，[register-configuration.cc:203](../../../v8/src/codegen/register-configuration.cc#L203)），且调用约定会强制某些操作数落在固定寄存器（`kArchCallCodeObject` 的 target、`kArchRet` 的返回值）。`InstructionSequence` 用 `UnallocatedOperand` 的 `ExtendedPolicy` 把"这条约束"编码成数据：`FIXED_REGISTER` / `FIXED_FP_REGISTER` 表示硬约束、`MUST_HAVE_REGISTER` 表示必须进寄存器、`REGISTER_OR_SLOT` 表示可以溢出、`SAME_AS_INPUT` 表示与某个输入同位置、`NONE` 表示随便。这样寄存器分配器不需要理解任何具体指令的语义，只要读这些 policy 就能建约束（`ConstraintBuilder::MeetRegisterConstraints`，[register-allocator.cc:1518](../../../v8/src/compiler/backend/register-allocator.cc#L1518)）。

`InstructionOperand` 的 `Kind` 是一个显式的状态机：`UNALLOCATED`（选择后）→ `ALLOCATED`（分配后）。`CommitAssignment` 就是把这个状态推过去的那个函数（[register-allocator.cc:4656](../../../v8/src/compiler/backend/register-allocator.cc#L4656)，内部对每个 range 调 `ConvertUsesToOperand`，:477）。`CONSTANT` 与 `IMMEDIATE` 是两条旁路：`ConstantOperand` 参与分配但溢出时从立即数重物化（[instruction.h:76-79](../../../v8/src/compiler/backend/instruction.h#L76-L79) 的注释写明"loaded from an immediate constant rather from an unspilled slot"），`ImmediateOperand` 完全不参与分配。

`Instruction::tagged_slots`（:1090）值得单独看：它不是选择阶段填的，而是**分配之后**由 `ReferenceMapPopulator` 回填的（[register-allocator.cc:4809](../../../v8/src/compiler/backend/register-allocator.cc#L4809) 的 `RecordTaggedSlot`）。这解释了为什么元数据必须最后产（§3.7）。

**常见误解**：以为 `Instruction` 里存的是"已经定好的寄存器号"。不是——选择刚结束时它存的是**虚拟寄存器号**（`NextVirtualRegister` 单调递增，[instruction.cc:977](../../../v8/src/compiler/backend/instruction.cc#L977)），只有在 `CommitAssignment` 之后 `UnallocatedOperand` 才被替换成 `AllocatedOperand`（内含真实寄存器码或栈槽 index）。同一个 `InstructionSequence` 对象在两个阶段被读，靠操作数的 `Kind` 字段区分"我现在在哪一阶段"。

### 3.3 阶段三：指令选择——从图节点到 `Instruction`

**做什么**：`InstructionSelector::SelectInstructions`（[instruction-selector.cc:121](../../../v8/src/compiler/backend/instruction-selector.cc#L121)）先做一件"反向"的事：把所有循环头的 `PhiOp` 输入标成 used，否则纯 phi 会被后来的"未使用就跳过"逻辑吃掉。然后**按 RPO 逆序**逐块 `VisitBlock`。每块里先**正序**扫一遍算出每个操作的 `effect_level`（用于判断两次访存之间有没有写），再 `VisitControl` 处理终结符，最后**逆序**遍历块内节点调 `VisitNode`。逆序的原因写在代码里（:1630-1631）：架构相关的匹配可能一次覆盖多个节点，从使用者往生产者走才能把"生产者折进使用者"这条链走通。

`VisitNode`（:3188）是一个巨大的 `switch (op.opcode)`，把 Turboshaft 的 `Opcode` 分派到具体的 `Visit*`。真正发指令的是 `Emit`（:204 起，多个重载），它从 `OperandGenerator` 取操作数（`DefineAsRegister` / `UseRegister`，[instruction-selector-impl.h:82](../../../v8/src/compiler/backend/instruction-selector-impl.h#L82) / :160）、分配虚拟寄存器（`GetVirtualRegister`，:464）、把指令挂到当前块。x64 的 `Visit*` 全在 instruction-selector-x64.cc（如 `VisitLoad @ :1413`、`VisitWord32And @ :1734`）。

覆盖（covering）是这一层的核心优化：`CanCover(user, node)`（:317）要求四个条件同时成立——同块、`node` 只有一条静态使用边且尚未被物化、若 `node` 有副作用则 `node` 与 `user` 的 `effect_level` 相等、`user` 直接或经一层中间节点持有那条边。满足就把 `node` 折进 `user`，不单独 `Emit`。

**关键锚点**

- [`InstructionSelector @ src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403)
- [`InstructionSelector::SelectInstructions @ src/compiler/backend/instruction-selector.h:460`](../../../v8/src/compiler/backend/instruction-selector.h#L460)
- [`InstructionSelector::SelectInstructions @ src/compiler/backend/instruction-selector.cc:121`](../../../v8/src/compiler/backend/instruction-selector.cc#L121)
- [`InstructionSelector::VisitBlock @ src/compiler/backend/instruction-selector.cc:1558`](../../../v8/src/compiler/backend/instruction-selector.cc#L1558)
- [`InstructionSelector::VisitControl @ src/compiler/backend/instruction-selector.cc:3091`](../../../v8/src/compiler/backend/instruction-selector.cc#L3091)
- [`InstructionSelector::VisitNode @ src/compiler/backend/instruction-selector.cc:3188`](../../../v8/src/compiler/backend/instruction-selector.cc#L3188)
- [`InstructionSelector::CanCover @ src/compiler/backend/instruction-selector.cc:317`](../../../v8/src/compiler/backend/instruction-selector.cc#L317)
- [`InstructionSelector::Emit @ src/compiler/backend/instruction-selector.cc:204`](../../../v8/src/compiler/backend/instruction-selector.cc#L204)
- [`InstructionSelector::GetVirtualRegister @ src/compiler/backend/instruction-selector.cc:464`](../../../v8/src/compiler/backend/instruction-selector.cc#L464)
- [`InstructionSelector::UpdateSourcePosition @ src/compiler/backend/instruction-selector.cc:1463`](../../../v8/src/compiler/backend/instruction-selector.cc#L1463)
- [`OperandGenerator @ src/compiler/backend/instruction-selector-impl.h:72`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L72)
- [`OperandGenerator::DefineAsRegister @ src/compiler/backend/instruction-selector-impl.h:82`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L82)
- [`OperandGenerator::UseRegister @ src/compiler/backend/instruction-selector-impl.h:160`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L160)
- [`InstructionSelector::effect_level_ @ src/compiler/backend/instruction-selector.h:1604`](../../../v8/src/compiler/backend/instruction-selector.h#L1604)
- [`InstructionSelector::VisitLoad (x64) @ src/compiler/backend/x64/instruction-selector-x64.cc:1413`](../../../v8/src/compiler/backend/x64/instruction-selector-x64.cc#L1413)
- [`InstructionSelector::VisitWord32And (x64) @ src/compiler/backend/x64/instruction-selector-x64.cc:1734`](../../../v8/src/compiler/backend/x64/instruction-selector-x64.cc#L1734)
- [`ArchOpcode @ src/compiler/backend/instruction-codes.h:199`](../../../v8/src/compiler/backend/instruction-codes.h#L199)

**为什么这么设计**：为什么直接选到指令、不先建一个"机器无关 IR"？因为 V8 的后端只有一条目标——自己的 x64 后端（以及 arm64 等）——搞一个通用机器 IR 只会增加一层转译。`ArchOpcode`（[instruction-codes.h:199](../../../v8/src/compiler/backend/instruction-codes.h#L199)，由 `ARCH_OPCODE_LIST` 宏展开 = 公共部分 + `TARGET_ARCH_OPCODE_LIST`）就是"指令"的编号，`InstructionCode` 再把 `ArchOpcode` 与 `AddressingMode` / `FlagsMode` / `FlagsCondition` 等位域打包成一个整数。选一条指令 = 选一个 `ArchOpcode` + 填操作数，不需要中间表示。

逆序访问也不是随意的：这是"树模式匹配"的经典实现方式。`CanCover` 的四个条件里第 2 条（单静态使用）和第 4 条（直接或一层间接持有）本质是在判断"这棵子树的根是否只被我一个人用"，逆序保证我看到 `user` 时它的 `node` 输入还没被物化。

**常见误解**：以为指令选择会"尽量少发指令"，或者以为覆盖是全局最优的。`CanCover` 只看**局部**（同块 + 单使用 + effect level 相等 + 一层间接），它不做代价模型，也不跨块覆盖。所以"选了更多/更少指令"不能从选择器本身推断，必须看具体 `Visit*` 的实现。

### 3.4 阶段四：寄存器分配——为什么必须在指令选择之后

**做什么**：`Pipeline::AllocateRegisters`（[pipelines.h:396](../../../v8/src/compiler/turboshaft/pipelines.h#L396)）先取 `RegisterConfiguration::Default()`（若调用描述符限定可分配集合，则 `RestrictGeneralRegisters` 收窄，:404-412），然后按固定顺序跑一串 phase（[pipelines.cc:52-118](../../../v8/src/compiler/turboshaft/pipelines.cc#L52-L118)）：`MeetRegisterConstraintsPhase`（:23）→ `ResolvePhisPhase`（:33）→ `BuildLiveRangesPhase`（:43）→ 建 bundle → `AllocateGeneralRegistersPhase<LinearScanAllocator>`（:64）→ 若有 FP 虚拟寄存器再跑 FP 轮 → `AssignSpillSlotsPhase` → 检查帧不超 `Frame::kMaxOptimizedJSFrameSlots`（[pipelines.cc:99-101](../../../v8/src/compiler/turboshaft/pipelines.cc#L99-L101)，超了就 `AbortOptimization(kFunctionTooBig)`）→ `CommitAssignmentPhase`（:109）→ `ConnectRangesPhase` → `ResolveControlFlowPhase` → `PopulateReferenceMapsPhase`（:119）→（可选）`OptimizeMovesPhase`。最后 `FrameElisionPhase`（:174）与 `JumpThreadingPhase`（:190）。

每一"轮"寄存器分配（通用 / FP / SIMD128）各跑一次 `LinearScanAllocator::AllocateRegisters`（[register-allocator.cc:3525](../../../v8/src/compiler/backend/register-allocator.cc#L3525)）。它的主循环在 `while (!unhandled_live_ranges().empty() || last_block < max_blocks)`（:3617）：从 unhandled 队列按起点顺序取区间，每条走 `TryAllocatePreferredReg`（:4098）→ `TryAllocateFreeReg`（:4170）→ `AllocateBlockedReg`（:4214）三级决策。溢出发生在 `AllocateBlockedReg` 里：如果所有候选寄存器都被更"远"的区间占着，就在当前点把当前区间或占用者拆开（`SplitRangeAt`，:2719），把一段丢到栈上（`RegisterAllocator::Spill`，:2839）。拆分点不是简单取当前位置——`FindOptimalSplitPos` 会把拆分点外提到循环头之前，避免在循环体内反复 load/store。

`AssignSpillSlots`（:4583）才真正向 `Frame` 要栈槽（`Frame::AllocateSpillSlot`，[frame.h:142](../../../v8/src/compiler/frame.h#L142)，`is_tagged` 时同时把槽位记进 `tagged_slots_bits_`）。

**关键锚点**

- [`RegisterAllocator @ src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349)
- [`RegisterAllocationData @ src/compiler/backend/register-allocator.h:207`](../../../v8/src/compiler/backend/register-allocator.h#L207)
- [`ConstraintBuilder @ src/compiler/backend/register-allocator.h:1228`](../../../v8/src/compiler/backend/register-allocator.h#L1228)
- [`ConstraintBuilder::MeetRegisterConstraints @ src/compiler/backend/register-allocator.cc:1518`](../../../v8/src/compiler/backend/register-allocator.cc#L1518)
- [`LiveRangeBuilder @ src/compiler/backend/register-allocator.h:1258`](../../../v8/src/compiler/backend/register-allocator.h#L1258)
- [`LiveRangeBuilder::BuildLiveRanges @ src/compiler/backend/register-allocator.cc:2331`](../../../v8/src/compiler/backend/register-allocator.cc#L2331)
- [`LinearScanAllocator @ src/compiler/backend/register-allocator.h:1428`](../../../v8/src/compiler/backend/register-allocator.h#L1428)
- [`LinearScanAllocator::AllocateRegisters @ src/compiler/backend/register-allocator.h:1436`](../../../v8/src/compiler/backend/register-allocator.h#L1436)
- [`LinearScanAllocator::AllocateRegisters @ src/compiler/backend/register-allocator.cc:3525`](../../../v8/src/compiler/backend/register-allocator.cc#L3525)
- [`unhandled_live_ranges @ src/compiler/backend/register-allocator.cc:3617`](../../../v8/src/compiler/backend/register-allocator.cc#L3617)（主循环条件所在行）
- [`LinearScanAllocator::TryAllocatePreferredReg @ src/compiler/backend/register-allocator.cc:4098`](../../../v8/src/compiler/backend/register-allocator.cc#L4098)
- [`LinearScanAllocator::TryAllocateFreeReg @ src/compiler/backend/register-allocator.cc:4170`](../../../v8/src/compiler/backend/register-allocator.cc#L4170)
- [`LinearScanAllocator::AllocateBlockedReg @ src/compiler/backend/register-allocator.cc:4214`](../../../v8/src/compiler/backend/register-allocator.cc#L4214)
- [`RegisterAllocator::SplitRangeAt @ src/compiler/backend/register-allocator.cc:2719`](../../../v8/src/compiler/backend/register-allocator.cc#L2719)
- [`RegisterAllocator::Spill @ src/compiler/backend/register-allocator.cc:2839`](../../../v8/src/compiler/backend/register-allocator.cc#L2839)
- [`OperandAssigner::AssignSpillSlots @ src/compiler/backend/register-allocator.cc:4583`](../../../v8/src/compiler/backend/register-allocator.cc#L4583)
- [`OperandAssigner::CommitAssignment @ src/compiler/backend/register-allocator.cc:4656`](../../../v8/src/compiler/backend/register-allocator.cc#L4656)
- [`LiveRangeConnector::ConnectRanges @ src/compiler/backend/register-allocator.cc:4941`](../../../v8/src/compiler/backend/register-allocator.cc#L4941)
- [`LiveRangeConnector::ResolveControlFlow @ src/compiler/backend/register-allocator.cc:4825`](../../../v8/src/compiler/backend/register-allocator.cc#L4825)
- [`ReferenceMapPopulator::PopulateReferenceMaps @ src/compiler/backend/register-allocator.cc:4689`](../../../v8/src/compiler/backend/register-allocator.cc#L4689)
- [`Frame::AllocateSpillSlot @ src/compiler/frame.h:142`](../../../v8/src/compiler/frame.h#L142)
- [`Pipeline::AllocateRegisters @ src/compiler/turboshaft/pipelines.cc:34`](../../../v8/src/compiler/turboshaft/pipelines.cc#L34)
- `LinearScanAllocator::AllocateRegisters` 的**轮次驱动** [`@ src/compiler/turboshaft/pipelines.cc:76`](../../../v8/src/compiler/turboshaft/pipelines.cc#L76)（`AllocateFPRegistersPhase`，见同文件 :76 起的 `RegAllocator allocator(..., RegisterKind::kDouble, ...)`）

**为什么这么设计**：为什么寄存器分配**必须**在指令选择之后？因为分配器需要知道三件只有选择完才存在的信息：(1) **每个值的生命区间边界**——一条 `Instruction` 的 inputs 是 use、output 是 def，区间就是在指令序列的线性位置上算的（`LifetimePosition`，[register-allocator.h:40](../../../v8/src/compiler/backend/register-allocator.h#L40) 附近定义，把"每条指令 = START gap + END gap 两个半位"编码进整数）；(2) **硬性位置约束**——`FIXED_REGISTER` / `SAME_AS_INPUT` 这些 policy 是选择器写进操作数的，分配器只读不猜；(3) **调用点在哪**——只有指令序列才标了 `Instruction::IsCall`（[instruction.h:1082](../../../v8/src/compiler/backend/instruction.h#L1082)），而"调用会 clobber 所有可分配寄存器"这一条直接决定了活跃区间在调用点必须溢出（[register-allocator.cc:4796](../../../v8/src/compiler/backend/register-allocator.cc#L4796) 附近的 `DCHECK(cur->spilled())` 就是这条不变量的断言）。

反过来，如果先分配寄存器再选指令，选指令时就不知道哪些值已经在栈上、哪些在寄存器里，`CanCover` 的"折叠两个节点"会变得不合法（折叠后原本分开的两个值被迫同位置）。**顺序是被数据结构决定的，不是被工程习惯决定的。**

**常见误解**：以为"V8 用图着色寄存器分配"。不是。`RegisterAllocator`（[register-allocator.h:1349](../../../v8/src/compiler/backend/register-allocator.h#L1349)）是抽象基类，唯一的具体实现是 `LinearScanAllocator`（:1428），主循环就是按起点扫区间 + 三级尝试 + 拆分溢出——这是线性扫描（linear scan），配了循环感知的拆分启发式。树干上**没有** `GraphColoring` 之类的实现（`grep -rn "GraphColoring" src/compiler/` 零命中，`git log -S "GraphColoring" -- src/compiler/backend` 也无记录）。

另一个常见误解：以为"分配完就结束了"。真正让代码能跑的是 `ConnectRanges` / `ResolveControlFlow`——它们负责在拆分点两侧、以及跨块的边上插入 `ParallelMove`（`Instruction::GapPosition` 的 START/END 两个 gap），这些 move 最后由 `GapResolver::Resolve`（[gap-resolver.cc:43](../../../v8/src/compiler/backend/gap-resolver.cc#L43)）在发射阶段解成实际指令（§3.6）。没有这一步，分配器给出的"不同位置"在机器上就对不上。

### 3.5 阶段五：发射——`CodeGenerator` 与 x64 `MacroAssembler` 的分工

**做什么**：`CodeGenerator`（[code-generator.h:80](../../../v8/src/compiler/backend/code-generator.h#L80)）是架构无关的骨架，它持有一条 `InstructionSequence`、一个 `MacroAssembler masm_`（:454，`masm()` 在 :139）、以及三张表各自的 builder（`safepoints_` :456、`handlers_` :457、`source_position_table_builder_` :503）。

`AssembleCode`（[code-generator.cc:232](../../../v8/src/compiler/backend/code-generator.cc#L232)）依次做：算 `parameter_count_`（JS linkage 时与 builtin 的栈参数个数、bytecode array 的 parameter_count 做 CHECK）→ 开 `FrameScope(masm(), StackFrame::MANUAL)` → 记起始 source position → `masm()->CodeEntry()`（x64 上是 `endbr64`，[macro-assembler-x64.cc:59](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L59)）→ 定义 deopt literal → 逐块：绑 label、`unwinding_info_writer_.BeginInstructionBlock`、需要则 `AssembleConstructFrame`、`AssembleBlock`、`EndInstructionBlock` → 发射 out-of-line code → `masm()->nop()` → `PrepareForDeoptimizationExits` → 按 eager/lazy 排序后逐条 `AssembleDeoptimizerCall`（每条 lazy deopt 还会 `safepoints()->UpdateDeoptimizationInfo`）→ `FinishCode()` → 发 jump table → `unwinding_info_writer_.Finish` → `Align(kMetadataAlignment)` → `safepoints()->Emit`（:482）→ 若有 handler 则 `HandlerTable::EmitReturnTableStart` + 逐条 `EmitReturnEntry`（:486-490）→ `MaybeEmitOutOfLineConstantPool` + `FinalizeJumpOptimizationInfo`。

`AssembleBlock`（:663）对 handler 块先发 `masm()->ExceptionHandler()`（x64 上 = `CodeEntry` + 断言 sandboxed 模式 + 必要时 `ExitSandbox`，[macro-assembler-x64.cc:63](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L63)），然后逐条 `AssembleInstruction`（:888）。每条 `AssembleInstruction` 的动作是固定的六步：`AssembleSourcePosition(instr)`（:1025 → 写 `source_position_table_builder_.AddPosition`，:1036）→ `AssembleGaps(instr)`（:1089，把该指令两个 gap 的 `ParallelMove` 交给 `resolver()->Resolve`）→ 若 `IsJump` 且块要拆帧则 `AssembleDeconstructFrame` → `AssembleArchInstruction(instr)`（**架构相关，纯虚**）→ 按 `FlagsMode` 分派到 `AssembleArchBranch` / `AssembleArchBoolean` / `AssembleArchSelect` / `AssembleArchTrap` / `AssembleArchDeoptBranch` → 若 `instr->IsCall()` 则 `RecordCallPosition`（:1296，内含 `RecordSafepoint`）。

x64 那一侧（code-generator-x64.cc 9488 行）实现的全是上面点名的这些 `AssembleArch*` 加 `AssembleConstructFrame` / `AssembleReturn` / `AssembleMove` / `AssembleSwap` / `FinishCode`。`AssembleArchInstruction`（x64:1810）是 6000 多行的 `switch (arch_opcode)`，每个 case 直接调 `__ movq(...)` / `__ callq(...)` 之类。`X64OperandConverter`（x64:138）把 `InstructionOperand` 翻译成 `Operand` / `Immediate` / `Register`——这是"抽象操作数 → x64 编码器入参"的唯一收口。

`MacroAssembler`（[macro-assembler-x64.h:69](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69)，继承 `SharedMacroAssembler<MacroAssembler>`，后者在 [shared-ia32-x64/macro-assembler-shared-ia32-x64.h:618](../../../v8/src/codegen/shared-ia32-x64/macro-assembler-shared-ia32-x64.h#L618)，再往上是 `MacroAssemblerBase`（[macro-assembler-base.h:22](../../../v8/src/codegen/macro-assembler-base.h#L22)）与 `Assembler`（[assembler-x64.h:642](../../../v8/src/codegen/x64/assembler-x64.h#L642)））在链条的**最末端**：它提供 V8 语义的伪指令（`Push` / `LoadRoot` / `CallBuiltin` / `RecordWrite` / `ExceptionHandler`），最终每条都落到 `Assembler` 的 1:1 ISA 编码。`Assembler::Assembler`（[assembler-x64.cc:494](../../../v8/src/codegen/x64/assembler-x64.cc#L494)）管 buffer 与常量池，`Assembler::GetCode`（:519）把 `pc_offset()`、safepoint 表偏移、handler 表偏移、常量池偏移、code comments 偏移、reloc 偏移打包成 `CodeDesc`（`CodeDesc::Initialize`，[code-desc.cc:13](../../../v8/src/codegen/code-desc.cc#L13)）。

**关键锚点**

- [`CodeGenerator @ src/compiler/backend/code-generator.h:80`](../../../v8/src/compiler/backend/code-generator.h#L80)
- [`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
- [`CodeGenerator::AssembleBlock @ src/compiler/backend/code-generator.cc:663`](../../../v8/src/compiler/backend/code-generator.cc#L663)
- [`CodeGenerator::AssembleInstruction @ src/compiler/backend/code-generator.cc:888`](../../../v8/src/compiler/backend/code-generator.cc#L888)
- [`CodeGenerator::AssembleSourcePosition @ src/compiler/backend/code-generator.cc:1025`](../../../v8/src/compiler/backend/code-generator.cc#L1025)
- [`CodeGenerator::AssembleGaps @ src/compiler/backend/code-generator.cc:1089`](../../../v8/src/compiler/backend/code-generator.cc#L1089)
- [`CodeGenerator::RecordCallPosition @ src/compiler/backend/code-generator.cc:1296`](../../../v8/src/compiler/backend/code-generator.cc#L1296)
- [`CodeGenerator::FinishCode @ src/compiler/backend/code-generator.h:344`](../../../v8/src/compiler/backend/code-generator.h#L344)
- [`CodeGenerator::masm @ src/compiler/backend/code-generator.h:139`](../../../v8/src/compiler/backend/code-generator.h#L139)
- [`CodeGenerator::safepoints @ src/compiler/backend/code-generator.h:174`](../../../v8/src/compiler/backend/code-generator.h#L174)
- [`InstructionOperandConverter @ src/compiler/backend/code-generator-impl.h:22`](../../../v8/src/compiler/backend/code-generator-impl.h#L22)
- [`GapResolver::Resolve @ src/compiler/backend/gap-resolver.cc:43`](../../../v8/src/compiler/backend/gap-resolver.cc#L43)
- [`CodeGenerator::AssembleArchInstruction (x64) @ src/compiler/backend/x64/code-generator-x64.cc:1810`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L1810)
- [`X64OperandConverter (x64) @ src/compiler/backend/x64/code-generator-x64.cc:138`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L138)
- [`CodeGenerator::AssembleArchBranch (x64) @ src/compiler/backend/x64/code-generator-x64.cc:8108`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8108)
- [`CodeGenerator::AssembleArchTableSwitch (x64) @ src/compiler/backend/x64/code-generator-x64.cc:8442`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8442)
- [`CodeGenerator::AssembleConstructFrame (x64) @ src/compiler/backend/x64/code-generator-x64.cc:8584`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8584)
- [`CodeGenerator::AssembleReturn (x64) @ src/compiler/backend/x64/code-generator-x64.cc:8807`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8807)
- [`CodeGenerator::AssembleMove (x64) @ src/compiler/backend/x64/code-generator-x64.cc:9091`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L9091)
- [`CodeGenerator::AssembleSwap (x64) @ src/compiler/backend/x64/code-generator-x64.cc:9327`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L9327)
- [`CodeGenerator::FinishCode (x64) @ src/compiler/backend/x64/code-generator-x64.cc:8939`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8939)
- [`CodeGenerator::AssembleDeconstructFrame (x64) @ src/compiler/backend/x64/code-generator-x64.cc:1563`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L1563)
- [`UnwindingInfoWriter::BeginInstructionBlock (x64) @ src/compiler/backend/x64/unwinding-info-writer-x64.cc:12`](../../../v8/src/compiler/backend/x64/unwinding-info-writer-x64.cc#L12)
- [`MacroAssembler (x64) @ src/codegen/x64/macro-assembler-x64.h:69`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69)
- [`MacroAssembler::CodeEntry (x64) @ src/codegen/x64/macro-assembler-x64.cc:59`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L59)
- [`MacroAssembler::ExceptionHandler (x64) @ src/codegen/x64/macro-assembler-x64.cc:63`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L63)
- [`SharedMacroAssembler @ src/codegen/shared-ia32-x64/macro-assembler-shared-ia32-x64.h:618`](../../../v8/src/codegen/shared-ia32-x64/macro-assembler-shared-ia32-x64.h#L618)
- [`MacroAssemblerBase @ src/codegen/macro-assembler-base.h:22`](../../../v8/src/codegen/macro-assembler-base.h#L22)
- [`Assembler (x64) @ src/codegen/x64/assembler-x64.h:642`](../../../v8/src/codegen/x64/assembler-x64.h#L642)
- [`Assembler::Assembler (x64) @ src/codegen/x64/assembler-x64.cc:494`](../../../v8/src/codegen/x64/assembler-x64.cc#L494)
- [`Assembler::GetCode (x64) @ src/codegen/x64/assembler-x64.cc:519`](../../../v8/src/codegen/x64/assembler-x64.cc#L519)
- [`Assembler::PatchConstPool (x64) @ src/codegen/x64/assembler-x64.cc:476`](../../../v8/src/codegen/x64/assembler-x64.cc#L476)
- [`AssemblerBase @ src/codegen/assembler.h:333`](../../../v8/src/codegen/assembler.h#L333)
- [`CodeDesc @ src/codegen/code-desc.h:30`](../../../v8/src/codegen/code-desc.h#L30)
- [`CodeDesc::Initialize @ src/codegen/code-desc.cc:13`](../../../v8/src/codegen/code-desc.cc#L13)

**为什么这么设计**：`CodeGenerator` / `AssembleArchInstruction` 的切分是"骨架 vs 芯"。骨架里全是**与指令集无关**的事：块顺序、帧的构造与拆解时机、源位置记录、deopt 出口排序、三张表的发射顺序。芯里全是**只有具体 ISA 才知道**的事：哪个 `ArchOpcode` 对应哪条编码、分支条件怎么翻成 `jcc`、move 怎么在寄存器/槽/立即数之间搬。这条线画在 `AssembleArchInstruction` 这个纯虚函数上（x64 实现 :1810，arm64/ia32 各不相同）。

`MacroAssembler` 与 `Assembler` 的分层在 `docs/codegen/assembler-architecture.md` 里有完整描述，本文只对齐一点：`Assembler` **不知道** V8 堆、帧、调用约定（assembler-architecture.md §Tier 2 明写 "Does **not** know about V8 heap layouts, frames, or calling conventions"）；`MacroAssembler` 知道，但它也只产出字节，不产出表。

两趟跳转优化值得单说：`Pipeline::GenerateCode`（[pipelines.cc:139](../../../v8/src/compiler/turboshaft/pipelines.cc#L139)）在 `AssembleCode` 之后检查 `jump_optimization_info->is_optimizable()`，若是则 `data()->ClearCodegenComponent()`（:159）**丢掉第一趟的全部产物**，把 `jump_opt` 切到 optimizing，再重跑 `SelectInstructions` / `AllocateRegisters` / `AssembleCode`（:164-168）。第二趟不重跑 `PrepareForInstructionSelection`——图没变，只变"跳转该多长"。`VerifyGeneratedCodeIsIdempotent`（[pipelines.h:444](../../../v8/src/compiler/turboshaft/pipelines.h#L444)）用 `hash_code` 断言两趟的指令流（发射前）完全一致。

**常见误解**：以为 `FinishCode()` 是"架构无关的收尾"。实际在 x64 上 `CodeGenerator::FinishCode` 只做一件事——`masm()->PatchConstPool()`（x64:8939），因为 x64 没有需要回填的常量池（`MaybeEmitOutOfLineConstantPool` 在 [assembler-x64.h:700](../../../v8/src/codegen/x64/assembler-x64.h#L700) 附近是空实现）。真正"架构无关的收尾"是 `AssembleCode` 尾部那一段自己内联写的（:482-490），而那段上方还留着 `TODO(jgruber): Move all inlined metadata generation into a new, architecture-independent version of FinishCode`（:459-461）——说明这个切分在代码作者眼里也还没做完。

另一个误解：以为两趟跳转优化是"两趟都能省"。不是——第一趟只是**收集**（记录每个未绑定的前向跳转的位置与大小，绑定 label 时判断距离是否放进 8 位），第二趟才**真的发短跳**。所以第一趟的产物被整份丢弃，不留任何残余。

### 3.6 阶段六：转换图——四步之间到底换了什么数据结构

这是本文要求的那张图。四列从左到右是四个**不同的数据结构**，不是一个对象的四个视图：

```mermaid
flowchart LR
    subgraph G["① 已调度的图"]
        G1["turboshaft::Graph<br/>Block / OpIndex / Operation"]
        G2["source_positions: GrowingOpIndexSidetable"]
        G3["effect_level 由 VisitBlock 现场算"]
    end
    subgraph S["② InstructionSequence（未分配）"]
        S1["InstructionBlock[]<br/>RPO、前驱后继、phis、needs_frame"]
        S2["Instruction[]<br/>InstructionCode 位域 + outputs/inputs/temps"]
        S3["UnallocatedOperand<br/>virtual_register + ExtendedPolicy"]
        S4["virtual_register → MachineRepresentation"]
    end
    subgraph A["③ InstructionSequence（已分配）"]
        A1["InstructionBlock[] 同一批对象<br/>但 code_start/code_end 已定、handler 已标"]
        A2["Instruction[] 同一批对象<br/>但操作数被整体替换"]
        A3["AllocatedOperand<br/>register code 或 stack slot index"]
        A4["PhiInstruction 的重命名已落定"]
        A5["Instruction::tagged_slots<br/>调用点的 tagged spill slot 位图"]
    end
    subgraph C["④ 机器码字节 + metadata"]
        C1["AssemblerBuffer<br/>逐字节 x64 编码"]
        C2["RelocInfo<br/>从 buffer 尾部倒着写"]
        C3["SafepointTable<br/>pc_offset + tagged 位图"]
        C4["HandlerTable<br/>return 表：pc_offset → handler"]
        C5["SourcePositionTable<br/>code_offset → 源码位置（delta 编码）"]
        C6["CodeDesc<br/>汇总各段 offset/size"]
        C7["InstructionStream<br/>instructions 段 + metadata 段"]
    end

    G1 -->|"InstructionSelector::SelectInstructions<br/>Emit / GetVirtualRegister"| S2
    G2 -->|"UpdateSourcePosition"| S2
    S3 -->|"ConstraintBuilder / LiveRangeBuilder"| A3
    S3 -->|"LinearScanAllocator 三级决策 + Spill"| A3
    S2 -->|"AssignSpillSlots 要槽位"| A5
    S4 -->|"决定 GP / FP / SIMD 轮次"| A3
    A2 -->|"AssembleInstruction →<br/>AssembleArchInstruction(x64)"| C1
    A4 -->|"AssembleGaps → GapResolver"| C1
    A5 -->|"RecordSafepoint"| C3
    S2 -->|"AssembleSourcePosition"| C5
    S2 -->|"handler 块 → ExceptionHandler + EmitReturnEntry"| C4
    C1 --> C6
    C3 --> C6
    C4 --> C6
    C5 --> C6
    C2 --> C6
    C6 -->|"GetCode + CodeBuilder::BuildInternal"| C7
```

**四步各自的"换掉了什么"**：

| 步 | 输入结构 | 输出结构 | 关键"新增"字段 | 谁负责 |
|---|---|---|---|---|
| ①→② 指令选择 | `Graph`（`OpIndex` 引用，SSA） | `InstructionSequence` + `UnallocatedOperand` | 虚拟寄存器号、`ExtendedPolicy`、块内指令区间 | `InstructionSelector` |
| ②→③ 寄存器分配 | `UnallocatedOperand`（虚拟） | `AllocatedOperand`（物理） | 物理寄存器码 / 栈槽 index、`tagged_slots` 位图 | `LinearScanAllocator` + `OperandAssigner` + `ReferencePopulator` |
| ③→④ 发射 | `Instruction`（带物理位置） | `AssemblerBuffer` 字节 + 三张表 | `pc_offset`、`CodeDesc` 各段 offset | `CodeGenerator` + `MacroAssembler` + `Assembler` |
| ④→堆 | `CodeDesc` | `InstructionStream`（+ `Code`） | metadata 段的相对偏移 | `Factory::CodeBuilder` |

最后一步的接口值得引一下：`Factory::CodeBuilder::BuildInternal`（[factory.cc:134](../../../v8/src/heap/factory.cc#L134)）把 `code_desc_.instruction_size()` 与 `code_desc_.metadata_size()` 连同 `handler_table_offset_relative()` 等一起塞进 `NewCodeOptions`（:182-197），`InstructionStream::Initialize`（[instruction-stream-inl.h:40](../../../v8/src/objects/instruction-stream-inl.h#L40)）再按这些值切出 `instructions` 与 `metadata` 两段（布局见 [instruction-stream.h:40-61](../../../v8/src/objects/instruction-stream.h#L40-L61) 的 ASCII 图，`kMetadataAlignment = kIntSize` 在 :73）。

**关键锚点**

- [`InstructionStream @ src/objects/instruction-stream.h:36`](../../../v8/src/objects/instruction-stream.h#L36)
- [`InstructionStream::kMetadataAlignment @ src/objects/instruction-stream.h:73`](../../../v8/src/objects/instruction-stream.h#L73)
- [`InstructionStream::Initialize @ src/objects/instruction-stream-inl.h:40`](../../../v8/src/objects/instruction-stream-inl.h#L40)
- [`Factory::CodeBuilder::BuildInternal @ src/heap/factory.cc:134`](../../../v8/src/heap/factory.cc#L134)
- [`Factory::CodeBuilder::TryBuild @ src/heap/factory.cc:296`](../../../v8/src/heap/factory.cc#L296)
- [`CodeGenerator::BuildCodeObject @ src/compiler/backend/code-generator.cc:551`](../../../v8/src/compiler/backend/code-generator.cc#L551)
- [`CodeGenerator::GetTrappingInstructionsData @ src/compiler/backend/code-generator.cc:531`](../../../v8/src/compiler/backend/code-generator.cc#L531)
- [`CodeGenerator::PrepareCodeOnBackground @ src/compiler/backend/code-generator.cc:540`](../../../v8/src/compiler/backend/code-generator.cc#L540)

**为什么这么设计**：四个结构各管一件事，边界就是"什么信息在哪一步才可能确定"。`Graph` 里的值没有位置概念（SSA、可以随便复制）；`InstructionSequence` 有位置槽位但没有具体位置；`AllocatedOperand` 有具体位置但仍可被拆开重来（`ConnectRanges` 会在边上补 move）；机器码字节则完全不可逆——写下去就是写下去了。所以越靠后的信息越"贵"，越要晚确定。这也解释了为什么 `AssembleCode` 里 deopt 出口要**排完序再发**（eager 在前、lazy 在后，[code-generator.cc:404](../../../v8/src/compiler/backend/code-generator.cc#L404) 附近的 `cmp`）：一旦 `pc_offset` 定死就不能再改顺序。

**常见误解**：以为③是"另建了一个序列"。不是。`InstructionSequence` 对象从②到③是**同一个**，`Instruction` 与 `InstructionBlock` 也是同一批对象——分配器做的是**原地改写操作数**（`LiveRange::ConvertUsesToOperand`，[register-allocator.cc:477](../../../v8/src/compiler/backend/register-allocator.cc#L477) 把 `InstructionOperand*` 就地替换）。所以"分配前/分配后序列"只是同一条序列在两个时刻的状态，这也正是 `RegisterAllocatorVerifier` 能在中途插进去 `VerifyAssignment` 的原因（[pipelines.cc:105](../../../v8/src/compiler/turboshaft/pipelines.cc#L105) 与 :125）。

### 3.7 为什么 safepoint / source position / handler 三张表必须与代码一起产出

这三张表**不是**可选的调试附件，而是"代码能被正确执行"的一部分；而且它们都绑在**具体的 `pc_offset`** 上，所以只能在发射时逐条写、和字节同生同死。

**（1）safepoint 表 → GC**

GC 要把栈上还活着的指针当根。但一个优化帧的栈槽里，哪些是 tagged 指针、哪些是普通整数，GC 无法从机器码反推——机器码里没有类型。这个信息只能由编译器在**每个可能发生 GC 的点**显式记下来。可能发生 GC 的点就是**调用点**（`Instruction::IsCall`）：只有调用会让出控制权。

产出路径：`RecordCallPosition`（[code-generator.cc:1296](../../../v8/src/compiler/backend/code-generator.cc#L1296)）先 `RecordSafepoint(instr)`（:632）——它读 `frame()->tagged_slots()`（整个帧里 tagged 的槽）与 `instr->tagged_slots()`（这个调用点上恰好溢出到栈的 tagged 值），两者并进同一个 `Safepoint`；然后按 `kHasExceptionHandler` / `kNeedsFrameState` 补 handler 与 deopt 信息。最终 `safepoints()->Emit(masm(), frame()->GetTotalFrameSlotCount())`（:482）把表写成字节。

消费路径：`CommonFrame::IterateTurbofanJSOptimizedFrame`（[frames.cc:2464](../../../v8/src/execution/frames.cc#L2464)）拿到 `SafepointEntry`（`GetSafepointEntryFromCodeCache`，:1792，内部 `SafepointTable::FindEntry`，[safepoint-table.h:105](../../../v8/src/codegen/safepoint-table.h#L105)），再用 `VisitSpillSlots(isolate(), v, spill_space_end, safepoint_entry.tagged_slots())`（[frames.cc:1739](../../../v8/src/execution/frames.cc#L1739)）逐位访问。

**位图是谁填的**：`ReferenceMapPopulator::PopulateReferenceMaps`（[register-allocator.cc:4689](../../../v8/src/compiler/backend/register-allocator.cc#L4689)）在分配**之后**跑——它遍历所有 `IsCall` 指令，对每个调用点找出"此刻被溢出、且值需要 GC 追踪"的区间，`RecordTaggedSlot(slot_index)` 写进该指令（:4809）。这解释了两件事：为什么 `tagged_slots` 在分配前一定是 `nullptr`（只有 `IsCall()` 才允许读，[instruction.h:1088](../../../v8/src/compiler/backend/instruction.h#L1088) 有 `DCHECK`），以及为什么这一步必须排在 `CommitAssignment` 之后——槽位号是 `AssignSpillSlots` 才有的。

**（2）source position 表 → 调试/错误报告/栈回溯**

`Code::SourcePosition(offset)`（[code.cc:69](../../../v8/src/objects/code.cc#L69)）把"指令偏移"翻译成"源码字符偏移"，用的是 `SourcePositionTableIterator` 扫 `source_position_table()`。没有这张表，异常栈、`Error.stack`、profiler 采样、断点都无法定位到源码。

产出路径：`AssembleSourcePosition`（[code-generator.cc:1025](../../../v8/src/compiler/backend/code-generator.cc#L1025)）在**每条指令发射之前**调 `source_position_table_builder_.AddPosition(masm()->pc_offset(), ...)`（:1036）。位置值来自指令选择阶段就写进 `InstructionSequence` 的那一份（`UpdateSourcePosition`，[instruction-selector.cc:1463](../../../v8/src/compiler/backend/instruction-selector.cc#L1463) → `SetSourcePosition`，[instruction.h:2110](../../../v8/src/compiler/backend/instruction.h#L2110)）。表用 **delta 编码**（`PositionTableEntry` 存相对上一条的差），所以只能顺序追加——这正是它必须跟发射同步的原因。

消费路径：`AbstractCode::SourcePosition`（[abstract-code.cc:12](../../../v8/src/objects/abstract-code.cc#L12)）→ `Code::SourcePosition`（[code.cc:69](../../../v8/src/objects/code.cc#L69)）；`CallSiteInfo::ComputeSourcePosition`（[call-site-info.cc:688](../../../v8/src/objects/call-site-info.cc#L688)）在 `EnsureSourcePositionsAvailable` 之后调它。注意 `Code::SourcePosition` 第 74 行有个 `offset--`，注释写 "Subtract one because the current PC is one instruction after the call site"——这是这张表最容易被 off-by-one 搞错的地方。

**（3）handler 表 → 异常**

`HandlerTable::LookupReturn(pc_offset)`（[handler-table.cc:212](../../../v8/src/codegen/handler-table.cc#L212)）返回"这个返回地址对应的 catch/finally 落地跳转偏移"，或哨兵 `kLazyDeopt`（[handler-table.h:154](../../../v8/src/codegen/handler-table.h#L154)）。`Isolate::UnwindAndFindHandler`（[isolate.cc:2913](../../../v8/src/execution/isolate.cc#L2913)）沿栈往上找，每帧调 `LookupExceptionHandlerInTable`：`OptimizedJSFrame::LookupExceptionHandlerInTable`（[frames.cc:3465](../../../v8/src/execution/frames.cc#L3465)）里，若表项是 `kLazyDeopt` 就先 `Deoptimizer::DeoptimizeFunction` 再重查——这是"优化代码里省略了从不执行的 catch 块"能成立的前提。

产出路径：`RecordCallPosition` 里，若调用带 `kHasExceptionHandler` 标记，就把 handler 块的 `RpoNumber` 或 `kLazyDeoptOnThrowSentinel` 记进 `handlers_`（:1332-1337）；发射结束时 `HandlerTable::EmitReturnTableStart` + 逐条 `EmitReturnEntry`（:486-490）写成 return 表。handler 块本身在 `AssembleBlock` 开头被 `masm()->ExceptionHandler()` 打上入口标记（:663，x64 实现 [macro-assembler-x64.cc:63](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L63)）。

**为什么三张表必须"一起"**：它们的键都是 `pc_offset`。`pc_offset` 只在发射过程中单调增长，一旦某条指令发完，它的偏移就冻结；三张表都必须在那个瞬间把"关于这个偏移的事实"记下来，事后再补是不可能的（机器码里没有任何反向索引）。所以 `AssembleInstruction` 的六步顺序不是随意的：先记 source position（用发射前的偏移），再解 gap（可能插入额外字节，所以必须在记位置之后），再发本体，最后若 `IsCall` 才记 safepoint 与 handler（用发射后的偏移）。顺序错一步，三张表就会指向错误的字节。

**关键锚点**

- [`CodeGenerator::RecordSafepoint @ src/compiler/backend/code-generator.cc:632`](../../../v8/src/compiler/backend/code-generator.cc#L632)
- [`CodeGenerator::BuildCodeObject @ src/compiler/backend/code-generator.cc:551`](../../../v8/src/compiler/backend/code-generator.cc#L551)
- [`SafepointTableBuilder @ src/codegen/safepoint-table.h:269`](../../../v8/src/codegen/safepoint-table.h#L269)
- [`SafepointTableBuilder::DefineSafepoint @ src/codegen/safepoint-table.h:349`](../../../v8/src/codegen/safepoint-table.h#L349)
- [`SafepointTableBuilder::Emit @ src/codegen/safepoint-table.h:365`](../../../v8/src/codegen/safepoint-table.h#L365)
- [`SafepointEntry @ src/codegen/safepoint-table.h:28`](../../../v8/src/codegen/safepoint-table.h#L28)
- [`SafepointTable::FindEntry @ src/codegen/safepoint-table.h:105`](../../../v8/src/codegen/safepoint-table.h#L105)
- [`SafepointTableBuilderBase @ src/codegen/safepoint-table-base.h:71`](../../../v8/src/codegen/safepoint-table-base.h#L71)
- [`Instruction::tagged_slots @ src/compiler/backend/instruction.h:1090`](../../../v8/src/compiler/backend/instruction.h#L1090)
- [`Instruction::RecordTaggedSlot @ src/compiler/backend/instruction.h:1095`](../../../v8/src/compiler/backend/instruction.h#L1095)
- [`ReferenceMapPopulator::PopulateReferenceMaps @ src/compiler/backend/register-allocator.cc:4689`](../../../v8/src/compiler/backend/register-allocator.cc#L4689)
- [`ReferenceMapPopulator @ src/compiler/backend/register-allocator.h:1620`](../../../v8/src/compiler/backend/register-allocator.h#L1620)
- [`Frame::tagged_slots @ src/compiler/frame.h:192`](../../../v8/src/compiler/frame.h#L192)
- [`CommonFrame::IterateTurbofanJSOptimizedFrame @ src/execution/frames.cc:2464`](../../../v8/src/execution/frames.cc#L2464)
- [`GetSafepointEntryFromCodeCache @ src/execution/frames.cc:1792`](../../../v8/src/execution/frames.cc#L1792)
- [`VisitSpillSlots @ src/execution/frames.cc:1739`](../../../v8/src/execution/frames.cc#L1739)
- [`SourcePositionTableBuilder @ src/codegen/source-position-table.h:44`](../../../v8/src/codegen/source-position-table.h#L44)
- [`SourcePositionTableBuilder::AddPosition @ src/codegen/source-position-table.h:60`](../../../v8/src/codegen/source-position-table.h#L60)
- [`SourcePositionTableBuilder::ToSourcePositionTableVector @ src/codegen/source-position-table.h:66`](../../../v8/src/codegen/source-position-table.h#L66)
- [`InstructionSequence::SetSourcePosition @ src/compiler/backend/instruction.h:2110`](../../../v8/src/compiler/backend/instruction.h#L2110)
- [`Code::SourcePosition @ src/objects/code.cc:69`](../../../v8/src/objects/code.cc#L69)
- [`Code::SourcePositionTable @ src/objects/code-inl.h:217`](../../../v8/src/objects/code-inl.h#L217)
- [`AbstractCode::SourcePosition @ src/objects/abstract-code.cc:12`](../../../v8/src/objects/abstract-code.cc#L12)
- [`CallSiteInfo::ComputeSourcePosition @ src/objects/call-site-info.cc:688`](../../../v8/src/objects/call-site-info.cc#L688)
- [`HandlerTable @ src/codegen/handler-table.h:37`](../../../v8/src/codegen/handler-table.h#L37)
- [`HandlerTable::EmitReturnTableStart @ src/codegen/handler-table.h:84`](../../../v8/src/codegen/handler-table.h#L84)
- [`HandlerTable::EmitReturnEntry @ src/codegen/handler-table.h:85`](../../../v8/src/codegen/handler-table.h#L85)
- [`HandlerTable::LookupReturn @ src/codegen/handler-table.h:93`](../../../v8/src/codegen/handler-table.h#L93)
- [`HandlerTable::kLazyDeopt @ src/codegen/handler-table.h:154`](../../../v8/src/codegen/handler-table.h#L154)
- [`HandlerTable::LookupReturn @ src/codegen/handler-table.cc:212`](../../../v8/src/codegen/handler-table.cc#L212)
- [`OptimizedJSFrame::LookupExceptionHandlerInTable @ src/execution/frames.cc:3465`](../../../v8/src/execution/frames.cc#L3465)
- [`StubFrame::LookupExceptionHandlerInTable @ src/execution/frames.cc:2556`](../../../v8/src/execution/frames.cc#L2556)
- [`Isolate::UnwindAndFindHandler @ src/execution/isolate.cc:2913`](../../../v8/src/execution/isolate.cc#L2913)

**常见误解**：以为 safepoint 只记"寄存器里哪些是指针"。x64 上调用点会 clobber 所有可分配寄存器，所以**寄存器部分不需要逐个记**——需要记的恰恰是**溢出到栈上的**那些（位图的 index 是相对 `Frame::GetFixedSlotCount()` 的槽号）。代码里这条不变量有两条硬断言：`Instruction::tagged_slots` 的 `DCHECK(IsCall())`（[instruction.h:1088](../../../v8/src/compiler/backend/instruction.h#L1088)）与 `RecordSafepoint` 里的 `DCHECK_GE(*tagged_slots->begin(), frame()->GetFixedSlotCount())`（[code-generator.cc:644](../../../v8/src/compiler/backend/code-generator.cc#L644) 附近）。

另一个误解：以为 handler 表只在"有 try/catch 的函数"里存在。`handlers_` 只对带 `kHasExceptionHandler` 的调用记录，但**每个**优化函数里都可能有个别调用带这个标记（比如 inlined 的 catch），所以"这个函数没有 handler 表"只能由 `handlers_.empty()` 决定（[code-generator.cc:485](../../../v8/src/compiler/backend/code-generator.cc#L485) 的 `if (!handlers_.empty())`），不能从函数级语法推断。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `InstructionSelector` | [`src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403) | 指令选择器类声明（本文入口锚点） |
| 2 | `InstructionSelector::SelectInstructions` | [`src/compiler/backend/instruction-selector.h:460`](../../../v8/src/compiler/backend/instruction-selector.h#L460) | 声明：整个图的访问入口 |
| 3 | `InstructionSelector::SelectInstructions` | [`src/compiler/backend/instruction-selector.cc:121`](../../../v8/src/compiler/backend/instruction-selector.cc#L121) | 定义：标 phi→逆序 VisitBlock→调度→StartBlock/EndBlock |
| 4 | `InstructionSelector::VisitBlock` | [`src/compiler/backend/instruction-selector.cc:1558`](../../../v8/src/compiler/backend/instruction-selector.cc#L1558) | 单块：正序算 effect_level、逆序 VisitNode |
| 5 | `InstructionSelector::VisitNode` | [`src/compiler/backend/instruction-selector.cc:3188`](../../../v8/src/compiler/backend/instruction-selector.cc#L3188) | `switch (op.opcode)` 分派到 Visit* |
| 6 | `InstructionSelector::CanCover` | [`src/compiler/backend/instruction-selector.cc:317`](../../../v8/src/compiler/backend/instruction-selector.cc#L317) | 覆盖/折叠的四个判据 |
| 7 | `InstructionSelector::Emit` | [`src/compiler/backend/instruction-selector.cc:204`](../../../v8/src/compiler/backend/instruction-selector.cc#L204) | 真正发 `Instruction` 的重载族 |
| 8 | `InstructionSelector::GetVirtualRegister` | [`src/compiler/backend/instruction-selector.cc:464`](../../../v8/src/compiler/backend/instruction-selector.cc#L464) | 图节点 → 虚拟寄存器号 |
| 9 | `InstructionSelector::UpdateSourcePosition` | [`src/compiler/backend/instruction-selector.cc:1463`](../../../v8/src/compiler/backend/instruction-selector.cc#L1463) | 选择阶段写源位置到序列 |
| 10 | `InstructionSelector::ForTurboshaft` | [`src/compiler/backend/instruction-selector.cc:4586`](../../../v8/src/compiler/backend/instruction-selector.cc#L4586) | 唯一的生产工厂函数 |
| 11 | `InstructionSequence` | [`src/compiler/backend/instruction.h:1929`](../../../v8/src/compiler/backend/instruction.h#L1929) | 指令序列类声明 |
| 12 | `InstructionSequence::InstructionBlocksFor` | [`src/compiler/backend/instruction.cc:800`](../../../v8/src/compiler/backend/instruction.cc#L800) | 按 `Graph` 建 `InstructionBlock` |
| 13 | `InstructionSequence::NextVirtualRegister` | [`src/compiler/backend/instruction.cc:977`](../../../v8/src/compiler/backend/instruction.cc#L977) | 虚拟寄存器单调分配 |
| 14 | `InstructionSequence::SetSourcePosition` | [`src/compiler/backend/instruction.h:2110`](../../../v8/src/compiler/backend/instruction.h#L2110) | 序列级源位置表 |
| 15 | `Instruction` | [`src/compiler/backend/instruction.h:996`](../../../v8/src/compiler/backend/instruction.h#L996) | 单条指令：outputs/inputs/temps 三段 |
| 16 | `InstructionOperand` | [`src/compiler/backend/instruction.h:50`](../../../v8/src/compiler/backend/instruction.h#L50) | 操作数基类 |
| 17 | `InstructionOperand::Kind` | [`src/compiler/backend/instruction.h:54`](../../../v8/src/compiler/backend/instruction.h#L54) | UNALLOCATED/CONSTANT/IMMEDIATE/ALLOCATED 状态机 |
| 18 | `UnallocatedOperand` | [`src/compiler/backend/instruction.h:199`](../../../v8/src/compiler/backend/instruction.h#L199) | 分配前的占位操作数 |
| 19 | `UnallocatedOperand::ExtendedPolicy` | [`src/compiler/backend/instruction.h:203`](../../../v8/src/compiler/backend/instruction.h#L203) | FIXED_REGISTER / MUST_HAVE_REGISTER / SAME_AS_INPUT 等约束 |
| 20 | `AllocatedOperand` | [`src/compiler/backend/instruction.h:641`](../../../v8/src/compiler/backend/instruction.h#L641) | 分配后：寄存器码或栈槽 index |
| 21 | `ConstantOperand` | [`src/compiler/backend/instruction.h:414`](../../../v8/src/compiler/backend/instruction.h#L414) | 参与分配但可立即数重物化 |
| 22 | `InstructionBlock` | [`src/compiler/backend/instruction.h:1789`](../../../v8/src/compiler/backend/instruction.h#L1789) | 块：RPO、前驱后继、phis、needs_frame |
| 23 | `PhiInstruction` | [`src/compiler/backend/instruction.h:1764`](../../../v8/src/compiler/backend/instruction.h#L1764) | 块头 phi，分配时做重命名 |
| 24 | `DeoptimizationEntry` | [`src/compiler/backend/instruction.h:1729`](../../../v8/src/compiler/backend/instruction.h#L1729) | deopt 出口条目 |
| 25 | `FrameStateDescriptor` | [`src/compiler/backend/instruction.h:1619`](../../../v8/src/compiler/backend/instruction.h#L1619) | deopt frame state 描述 |
| 26 | `Instruction::IsCall` | [`src/compiler/backend/instruction.h:1082`](../../../v8/src/compiler/backend/instruction.h#L1082) | 唯一允许有 safepoint 的指令类别 |
| 27 | `Instruction::tagged_slots` | [`src/compiler/backend/instruction.h:1090`](../../../v8/src/compiler/backend/instruction.h#L1090) | 调用点的 tagged spill slot 位图 |
| 28 | `Instruction::RecordTaggedSlot` | [`src/compiler/backend/instruction.h:1095`](../../../v8/src/compiler/backend/instruction.h#L1095) | 位图唯一写入入口 |
| 29 | `OperandGenerator` | [`src/compiler/backend/instruction-selector-impl.h:72`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L72) | 选择期操作数工厂 |
| 30 | `OperandGenerator::DefineAsRegister` | [`src/compiler/backend/instruction-selector-impl.h:82`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L82) | output → 寄存器约束 |
| 31 | `OperandGenerator::UseRegister` | [`src/compiler/backend/instruction-selector-impl.h:160`](../../../v8/src/compiler/backend/instruction-selector-impl.h#L160) | input → 寄存器约束 |
| 32 | `ArchOpcode` | [`src/compiler/backend/instruction-codes.h:199`](../../../v8/src/compiler/backend/instruction-codes.h#L199) | 公共 + 目标架构 opcode 的枚举 |
| 33 | `RegisterAllocator` | [`src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349) | 分配器抽象基类 |
| 34 | `LinearScanAllocator` | [`src/compiler/backend/register-allocator.h:1428`](../../../v8/src/compiler/backend/register-allocator.h#L1428) | 唯一具体实现：线性扫描 |
| 35 | `LinearScanAllocator::AllocateRegisters` | [`src/compiler/backend/register-allocator.h:1436`](../../../v8/src/compiler/backend/register-allocator.h#L1436) | Phase 4 声明 |
| 36 | `RegisterAllocationData` | [`src/compiler/backend/register-allocator.h:207`](../../../v8/src/compiler/backend/register-allocator.h#L207) | 分配期的全部状态容器 |
| 37 | `ConstraintBuilder` | [`src/compiler/backend/register-allocator.h:1228`](../../../v8/src/compiler/backend/register-allocator.h#L1228) | Phase 1/2 |
| 38 | `ConstraintBuilder::MeetRegisterConstraints` | [`src/compiler/backend/register-allocator.cc:1518`](../../../v8/src/compiler/backend/register-allocator.cc#L1518) | 把 policy 变成 move 约束 |
| 39 | `LiveRangeBuilder` | [`src/compiler/backend/register-allocator.h:1258`](../../../v8/src/compiler/backend/register-allocator.h#L1258) | Phase 3 |
| 40 | `LiveRangeBuilder::BuildLiveRanges` | [`src/compiler/backend/register-allocator.cc:2331`](../../../v8/src/compiler/backend/register-allocator.cc#L2331) | 建活跃区间 |
| 41 | `LinearScanAllocator::AllocateRegisters` | [`src/compiler/backend/register-allocator.cc:3525`](../../../v8/src/compiler/backend/register-allocator.cc#L3525) | 分配主函数 |
| 42 | `LinearScanAllocator::AllocateRegisters` | [`src/compiler/backend/register-allocator.cc:3525`](../../../v8/src/compiler/backend/register-allocator.cc#L3525) | 分配主函数（唯一入口）；主循环条件在 :3617 |
| 43 | `LinearScanAllocator::TryAllocatePreferredReg` | [`src/compiler/backend/register-allocator.cc:4098`](../../../v8/src/compiler/backend/register-allocator.cc#L4098) | 优先寄存器（hint） |
| 44 | `LinearScanAllocator::TryAllocateFreeReg` | [`src/compiler/backend/register-allocator.cc:4170`](../../../v8/src/compiler/backend/register-allocator.cc#L4170) | 找空闲寄存器 |
| 45 | `LinearScanAllocator::AllocateBlockedReg` | [`src/compiler/backend/register-allocator.cc:4214`](../../../v8/src/compiler/backend/register-allocator.cc#L4214) | 全忙 → 逐出/拆分/溢出 |
| 46 | `RegisterAllocator::SplitRangeAt` | [`src/compiler/backend/register-allocator.cc:2719`](../../../v8/src/compiler/backend/register-allocator.cc#L2719) | 拆分区间 |
| 47 | `RegisterAllocator::Spill` | [`src/compiler/backend/register-allocator.cc:2839`](../../../v8/src/compiler/backend/register-allocator.cc#L2839) | 溢出到栈 |
| 48 | `OperandAssigner::AssignSpillSlots` | [`src/compiler/backend/register-allocator.cc:4583`](../../../v8/src/compiler/backend/register-allocator.cc#L4583) | Phase 5：向 Frame 要槽位 |
| 49 | `OperandAssigner::CommitAssignment` | [`src/compiler/backend/register-allocator.cc:4656`](../../../v8/src/compiler/backend/register-allocator.cc#L4656) | Phase 6：Unallocated → Allocated |
| 50 | `LiveRangeConnector::ConnectRanges` | [`src/compiler/backend/register-allocator.cc:4941`](../../../v8/src/compiler/backend/register-allocator.cc#L4941) | Phase 7 |
| 51 | `LiveRangeConnector::ResolveControlFlow` | [`src/compiler/backend/register-allocator.cc:4825`](../../../v8/src/compiler/backend/register-allocator.cc#L4825) | Phase 8：跨块边补 move |
| 52 | `ReferenceMapPopulator::PopulateReferenceMaps` | [`src/compiler/backend/register-allocator.cc:4689`](../../../v8/src/compiler/backend/register-allocator.cc#L4689) | Phase 9：填调用点 tagged 位图 |
| 53 | `ReferenceMapPopulator` | [`src/compiler/backend/register-allocator.h:1620`](../../../v8/src/compiler/backend/register-allocator.h#L1620) | Phase 9 类 |
| 54 | `LiveRange::ConvertUsesToOperand` | [`src/compiler/backend/register-allocator.cc:477`](../../../v8/src/compiler/backend/register-allocator.cc#L477) | 原地改写操作数 |
| 55 | `SpillPlacer` | [`src/compiler/backend/spill-placer.h:74`](../../../v8/src/compiler/backend/spill-placer.h#L74) | 稀疏 spill 区间合并 |
| 56 | `Frame::AllocateSpillSlot` | [`src/compiler/frame.h:142`](../../../v8/src/compiler/frame.h#L142) | 真栈槽分配（is_tagged 影响位图） |
| 57 | `Frame::tagged_slots` | [`src/compiler/frame.h:192`](../../../v8/src/compiler/frame.h#L192) | 整帧 tagged 槽位图 |
| 58 | `Pipeline::AllocateRegisters` | [`src/compiler/turboshaft/pipelines.cc:34`](../../../v8/src/compiler/turboshaft/pipelines.cc#L34) | 各 phase 的固定顺序 |
| 59 | `MeetRegisterConstraintsPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:23`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L23) | Phase 1/2 绑定 |
| 60 | `ResolvePhisPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:33`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L33) | phi 解构 |
| 61 | `BuildLiveRangesPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:43`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L43) | Phase 3 绑定 |
| 62 | `AllocateGeneralRegistersPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:64`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L64) | Phase 4 绑定（GP 轮） |
| 63 | `AssignSpillSlotsPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:99`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L99) | Phase 5 绑定：向 Frame 要栈槽 |
| 64 | `CommitAssignmentPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:109`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L109) | Phase 6 绑定 |
| 65 | `PopulateReferenceMapsPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:119`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L119) | Phase 9 绑定 |
| 66 | `FrameElisionPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:174`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L174) | 分配后：省掉不需要的帧 |
| 67 | `JumpThreadingPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:190`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L190) | 分配后：跳转穿线 |
| 68 | `AssembleCodePhase` | [`src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203) | 发射阶段的 phase 包装 |
| 69 | `FrameElider::Run` | [`src/compiler/backend/frame-elider.cc:19`](../../../v8/src/compiler/backend/frame-elider.cc#L19) | 帧省略实现 |
| 70 | `JumpThreading::ComputeForwarding` | [`src/compiler/backend/jump-threading.cc:126`](../../../v8/src/compiler/backend/jump-threading.cc#L126) | 跳转穿线的转发计算 |
| 71 | `MoveOptimizer` | [`src/compiler/backend/move-optimizer.h:15`](../../../v8/src/compiler/backend/move-optimizer.h#L15) | gap move 优化 |
| 72 | `MoveOptimizer::Run` | [`src/compiler/backend/move-optimizer.cc:76`](../../../v8/src/compiler/backend/move-optimizer.cc#L76) | 实现入口 |
| 73 | `InstructionScheduler` | [`src/compiler/backend/instruction-scheduler.h:125`](../../../v8/src/compiler/backend/instruction-scheduler.h#L125) | 块内调度器 |
| 74 | `InstructionScheduler::StartBlock` | [`src/compiler/backend/instruction-scheduler.cc:201`](../../../v8/src/compiler/backend/instruction-scheduler.cc#L201) | 块开始 |
| 75 | `InstructionScheduler::EndBlock` | [`src/compiler/backend/instruction-scheduler.cc:212`](../../../v8/src/compiler/backend/instruction-scheduler.cc#L212) | 块结束前 `Schedule()` |
| 76 | `GapResolver` | [`src/compiler/backend/gap-resolver.h:14`](../../../v8/src/compiler/backend/gap-resolver.h#L14) | gap 内 `ParallelMove` 求解器 |
| 77 | `GapResolver::Resolve` | [`src/compiler/backend/gap-resolver.cc:43`](../../../v8/src/compiler/backend/gap-resolver.cc#L43) | 实现入口 |
| 78 | `CodeGenerator` | [`src/compiler/backend/code-generator.h:80`](../../../v8/src/compiler/backend/code-generator.h#L80) | 架构无关的发射骨架 |
| 79 | `CodeGenerator::AssembleCode` | [`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232) | **本文出口锚点** |
| 80 | `CodeGenerator::AssembleBlock` | [`src/compiler/backend/code-generator.cc:663`](../../../v8/src/compiler/backend/code-generator.cc#L663) | 单块：handler 打标 + 逐条 |
| 81 | `CodeGenerator::AssembleInstruction` | [`src/compiler/backend/code-generator.cc:888`](../../../v8/src/compiler/backend/code-generator.cc#L888) | 六步固定流程 |
| 82 | `CodeGenerator::AssembleSourcePosition` | [`src/compiler/backend/code-generator.cc:1025`](../../../v8/src/compiler/backend/code-generator.cc#L1025) | 记源位置（发射前偏移） |
| 83 | `CodeGenerator::AssembleGaps` | [`src/compiler/backend/code-generator.cc:1089`](../../../v8/src/compiler/backend/code-generator.cc#L1089) | 解 gap 内 move |
| 84 | `CodeGenerator::RecordCallPosition` | [`src/compiler/backend/code-generator.cc:1296`](../../../v8/src/compiler/backend/code-generator.cc#L1296) | 调用点：safepoint + handler + deopt |
| 85 | `CodeGenerator::RecordSafepoint` | [`src/compiler/backend/code-generator.cc:632`](../../../v8/src/compiler/backend/code-generator.cc#L632) | safepoint 位图合成 |
| 86 | `CodeGenerator::GenerateDeoptimizationData` | [`src/compiler/backend/code-generator.cc:1118`](../../../v8/src/compiler/backend/code-generator.cc#L1118) | deopt 数据（translations） |
| 87 | `CodeGenerator::AddDeoptimizationExit` | [`src/compiler/backend/code-generator.cc:1799`](../../../v8/src/compiler/backend/code-generator.cc#L1799) | 登记 deopt 出口 |
| 88 | `CodeGenerator::BuildCodeObject` | [`src/compiler/backend/code-generator.cc:551`](../../../v8/src/compiler/backend/code-generator.cc#L551) | 源位置表 + GetCode + CodeBuilder |
| 89 | `CodeGenerator::FinishCode` | [`src/compiler/backend/code-generator.h:344`](../../../v8/src/compiler/backend/code-generator.h#L344) | 架构相关收尾（x64 只 PatchConstPool） |
| 90 | `CodeGenerator::masm` | [`src/compiler/backend/code-generator.h:139`](../../../v8/src/compiler/backend/code-generator.h#L139) | 持有 `MacroAssembler masm_` |
| 91 | `CodeGenerator::safepoints` | [`src/compiler/backend/code-generator.h:174`](../../../v8/src/compiler/backend/code-generator.h#L174) | safepoint builder 访问器 |
| 92 | `CodeGenerator::safepoints_` | [`src/compiler/backend/code-generator.h:456`](../../../v8/src/compiler/backend/code-generator.h#L456) | builder 成员 |
| 93 | `CodeGenerator::handlers_` | [`src/compiler/backend/code-generator.h:457`](../../../v8/src/compiler/backend/code-generator.h#L457) | handler 记录成员 |
| 94 | `CodeGenerator::source_position_table_builder_` | [`src/compiler/backend/code-generator.h:503`](../../../v8/src/compiler/backend/code-generator.h#L503) | 源位置 builder 成员 |
| 95 | `InstructionOperandConverter` | [`src/compiler/backend/code-generator-impl.h:22`](../../../v8/src/compiler/backend/code-generator-impl.h#L22) | 抽象操作数 → x64 入参的基类 |
| 96 | `InstructionOperandConverter::ToConstant` | [`src/compiler/backend/code-generator-impl.h:205`](../../../v8/src/compiler/backend/code-generator-impl.h#L205) | 常量解包 |
| 97 | `CodeGenerator::AssembleArchInstruction (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:1810`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L1810) | 6000+ 行 `switch (arch_opcode)` |
| 98 | `X64OperandConverter (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:138`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L138) | x64 操作数翻译器 |
| 99 | `CodeGenerator::AssembleArchBranch (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:8108`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8108) | 条件/无条件分支发射 |
| 100 | `CodeGenerator::AssembleArchTableSwitch (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:8442`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8442) | 跳转表 switch |
| 101 | `CodeGenerator::AssembleConstructFrame (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:8584`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8584) | 建帧（用 Frame 的槽位数） |
| 102 | `CodeGenerator::AssembleReturn (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:8807`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8807) | 返回 + 弹栈 |
| 103 | `CodeGenerator::AssembleMove (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:9091`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L9091) | gap/拆分点的实际搬运 |
| 104 | `CodeGenerator::AssembleSwap (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:9327`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L9327) | 两位置互换（无临时寄存器） |
| 105 | `CodeGenerator::FinishCode (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:8939`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L8939) | 仅 `masm()->PatchConstPool()` |
| 106 | `CodeGenerator::AssembleDeconstructFrame (x64)` | [`src/compiler/backend/x64/code-generator-x64.cc:1563`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L1563) | 拆帧 |
| 107 | `UnwindingInfoWriter::BeginInstructionBlock (x64)` | [`src/compiler/backend/x64/unwinding-info-writer-x64.cc:12`](../../../v8/src/compiler/backend/x64/unwinding-info-writer-x64.cc#L12) | CFI/unwind 信息随块推进 |
| 108 | `InstructionScheduler::SchedulerSupported (x64)` | [`src/compiler/backend/x64/instruction-scheduler-x64.cc:11`](../../../v8/src/compiler/backend/x64/instruction-scheduler-x64.cc#L11) | x64 支持块内调度 |
| 109 | `InstructionScheduler::GetInstructionLatency (x64)` | [`src/compiler/backend/x64/instruction-scheduler-x64.cc:468`](../../../v8/src/compiler/backend/x64/instruction-scheduler-x64.cc#L468) | x64 延迟表 |
| 110 | `InstructionSelector::VisitLoad (x64)` | [`src/compiler/backend/x64/instruction-selector-x64.cc:1413`](../../../v8/src/compiler/backend/x64/instruction-selector-x64.cc#L1413) | x64 的 load 选择 |
| 111 | `InstructionSelector::VisitWord32And (x64)` | [`src/compiler/backend/x64/instruction-selector-x64.cc:1734`](../../../v8/src/compiler/backend/x64/instruction-selector-x64.cc#L1734) | x64 的 and 选择（含立即数/寻址模式） |
| 112 | `MacroAssembler (x64)` | [`src/codegen/x64/macro-assembler-x64.h:69`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69) | V8 语义伪指令层 |
| 113 | `MacroAssembler::CodeEntry (x64)` | [`src/codegen/x64/macro-assembler-x64.cc:59`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L59) | `endbr64`（CET 落地垫） |
| 114 | `MacroAssembler::ExceptionHandler (x64)` | [`src/codegen/x64/macro-assembler-x64.cc:63`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L63) | handler 落地垫 + sandbox 模式断言 |
| 115 | `SharedMacroAssembler` | [`src/codegen/shared-ia32-x64/macro-assembler-shared-ia32-x64.h:618`](../../../v8/src/codegen/shared-ia32-x64/macro-assembler-shared-ia32-x64.h#L618) | ia32/x64 共享的宏汇编模板 |
| 116 | `MacroAssemblerBase` | [`src/codegen/macro-assembler-base.h:22`](../../../v8/src/codegen/macro-assembler-base.h#L22) | 跨架构的 root/isolate 帮助层 |
| 117 | `Assembler (x64)` | [`src/codegen/x64/assembler-x64.h:642`](../../../v8/src/codegen/x64/assembler-x64.h#L642) | 1:1 ISA 编码层 |
| 118 | `Assembler::Assembler (x64)` | [`src/codegen/x64/assembler-x64.cc:494`](../../../v8/src/codegen/x64/assembler-x64.cc#L494) | buffer + 常量池初始化 |
| 119 | `Assembler::GetCode (x64)` | [`src/codegen/x64/assembler-x64.cc:519`](../../../v8/src/codegen/x64/assembler-x64.cc#L519) | 汇总成 `CodeDesc` |
| 120 | `Assembler::PatchConstPool (x64)` | [`src/codegen/x64/assembler-x64.cc:476`](../../../v8/src/codegen/x64/assembler-x64.cc#L476) | x64 常量池回填 |
| 121 | `AssemblerBase` | [`src/codegen/assembler.h:333`](../../../v8/src/codegen/assembler.h#L333) | buffer/options/reloc 状态 |
| 122 | `CodeDesc` | [`src/codegen/code-desc.h:30`](../../../v8/src/codegen/code-desc.h#L30) | instructions + metadata 各段偏移 |
| 123 | `CodeDesc::Initialize` | [`src/codegen/code-desc.cc:13`](../../../v8/src/codegen/code-desc.cc#L13) | 由 Assembler 的 pc_offset 算出各段 |
| 124 | `InstructionStream` | [`src/objects/instruction-stream.h:36`](../../../v8/src/objects/instruction-stream.h#L36) | 最终载体：instructions 段 + metadata 段 |
| 125 | `InstructionStream::kMetadataAlignment` | [`src/objects/instruction-stream.h:73`](../../../v8/src/objects/instruction-stream.h#L73) | metadata 对齐（4 字节） |
| 126 | `InstructionStream::Initialize` | [`src/objects/instruction-stream-inl.h:40`](../../../v8/src/objects/instruction-stream-inl.h#L40) | 按 CodeDesc 切两段 |
| 127 | `Factory::CodeBuilder` | [`src/heap/factory.h:1267`](../../../v8/src/heap/factory.h#L1267) | `Code` 的 builder |
| 128 | `Factory::CodeBuilder::BuildInternal` | [`src/heap/factory.cc:134`](../../../v8/src/heap/factory.cc#L134) | 把 CodeDesc 的偏移写进 `NewCodeOptions` |
| 129 | `Factory::CodeBuilder::TryBuild` | [`src/heap/factory.cc:296`](../../../v8/src/heap/factory.cc#L296) | 不重试分配的构建入口 |
| 130 | `SafepointTableBuilder` | [`src/codegen/safepoint-table.h:269`](../../../v8/src/codegen/safepoint-table.h#L269) | safepoint 表构建器 |
| 131 | `SafepointTableBuilder::DefineSafepoint` | [`src/codegen/safepoint-table.h:349`](../../../v8/src/codegen/safepoint-table.h#L349) | 开一个 safepoint 条目 |
| 132 | `SafepointTableBuilder::Emit` | [`src/codegen/safepoint-table.h:365`](../../../v8/src/codegen/safepoint-table.h#L365) | 写表字节 |
| 133 | `SafepointEntry` | [`src/codegen/safepoint-table.h:28`](../../../v8/src/codegen/safepoint-table.h#L28) | 单个 safepoint 的读侧表示 |
| 134 | `SafepointTable::FindEntry` | [`src/codegen/safepoint-table.h:105`](../../../v8/src/codegen/safepoint-table.h#L105) | 按 pc 查表 |
| 135 | `SafepointTableBuilderBase` | [`src/codegen/safepoint-table-base.h:71`](../../../v8/src/codegen/safepoint-table-base.h#L71) | 表偏移的基类 |
| 136 | `SourcePositionTableBuilder` | [`src/codegen/source-position-table.h:44`](../../../v8/src/codegen/source-position-table.h#L44) | 源位置表构建器（delta 编码） |
| 137 | `SourcePositionTableBuilder::AddPosition` | [`src/codegen/source-position-table.h:60`](../../../v8/src/codegen/source-position-table.h#L60) | 逐条追加 |
| 138 | `SourcePositionTableBuilder::ToSourcePositionTableVector` | [`src/codegen/source-position-table.h:66`](../../../v8/src/codegen/source-position-table.h#L66) | 输出字节 |
| 139 | `HandlerTable` | [`src/codegen/handler-table.h:37`](../../../v8/src/codegen/handler-table.h#L37) | 异常表 |
| 140 | `HandlerTable::EmitReturnTableStart` | [`src/codegen/handler-table.h:84`](../../../v8/src/codegen/handler-table.h#L84) | return 表起始 |
| 141 | `HandlerTable::EmitReturnEntry` | [`src/codegen/handler-table.h:85`](../../../v8/src/codegen/handler-table.h#L85) | 逐条 return 项 |
| 142 | `HandlerTable::LookupReturn` | [`src/codegen/handler-table.h:93`](../../../v8/src/codegen/handler-table.h#L93) | 读侧查询（声明） |
| 143 | `HandlerTable::LookupReturn` | [`src/codegen/handler-table.cc:212`](../../../v8/src/codegen/handler-table.cc#L212) | 读侧查询（实现） |
| 144 | `HandlerTable::kLazyDeopt` | [`src/codegen/handler-table.h:154`](../../../v8/src/codegen/handler-table.h#L154) | lazy-deopt 哨兵 |
| 145 | `Code::SourcePosition` | [`src/objects/code.cc:69`](../../../v8/src/objects/code.cc#L69) | 指令偏移 → 源码位置 |
| 146 | `Code::SourcePositionTable` | [`src/objects/code-inl.h:217`](../../../v8/src/objects/code-inl.h#L217) | 取源位置表字节 |
| 147 | `AbstractCode::SourcePosition` | [`src/objects/abstract-code.cc:12`](../../../v8/src/objects/abstract-code.cc#L12) | Code/BytecodeArray 的统一入口 |
| 148 | `CallSiteInfo::ComputeSourcePosition` | [`src/objects/call-site-info.cc:688`](../../../v8/src/objects/call-site-info.cc#L688) | 栈回溯时的位置计算 |
| 149 | `CommonFrame::IterateTurbofanJSOptimizedFrame` | [`src/execution/frames.cc:2464`](../../../v8/src/execution/frames.cc#L2464) | GC 遍历优化帧（消费者） |
| 150 | `GetSafepointEntryFromCodeCache` | [`src/execution/frames.cc:1792`](../../../v8/src/execution/frames.cc#L1792) | 按 pc 取 safepoint（消费者） |
| 151 | `VisitSpillSlots` | [`src/execution/frames.cc:1739`](../../../v8/src/execution/frames.cc#L1739) | 按位图访问 tagged 槽 |
| 152 | `OptimizedJSFrame::LookupExceptionHandlerInTable` | [`src/execution/frames.cc:3465`](../../../v8/src/execution/frames.cc#L3465) | 优化帧找 handler（消费者） |
| 153 | `StubFrame::LookupExceptionHandlerInTable` | [`src/execution/frames.cc:2556`](../../../v8/src/execution/frames.cc#L2556) | stub 帧找 handler |
| 154 | `Isolate::UnwindAndFindHandler` | [`src/execution/isolate.cc:2913`](../../../v8/src/execution/isolate.cc#L2913) | 异常展开主循环 |
| 155 | `Pipeline::PrepareForInstructionSelection` | [`src/compiler/turboshaft/pipelines.h:292`](../../../v8/src/compiler/turboshaft/pipelines.h#L292) | 三步之前的准备（含 PGO/插桩） |
| 156 | `Pipeline::SelectInstructions` | [`src/compiler/turboshaft/pipelines.h:346`](../../../v8/src/compiler/turboshaft/pipelines.h#L346) | 驱动的第一步 |
| 157 | `Pipeline::AllocateRegisters` | [`src/compiler/turboshaft/pipelines.h:396`](../../../v8/src/compiler/turboshaft/pipelines.h#L396) | 驱动的第二步（取 config） |
| 158 | `Pipeline::AssembleCode` | [`src/compiler/turboshaft/pipelines.h:470`](../../../v8/src/compiler/turboshaft/pipelines.h#L470) | 驱动的第三步 |
| 159 | `Pipeline::GenerateCode` | [`src/compiler/turboshaft/pipelines.cc:139`](../../../v8/src/compiler/turboshaft/pipelines.cc#L139) | 两趟跳转优化重跑 |
| 160 | `Pipeline::ClearCodegenComponent` | [`src/compiler/turboshaft/phase.h:278`](../../../v8/src/compiler/turboshaft/phase.h#L278) | 第一趟产物整份丢弃 |
| 161 | `Pipeline::VerifyGeneratedCodeIsIdempotent` | [`src/compiler/turboshaft/pipelines.h:444`](../../../v8/src/compiler/turboshaft/pipelines.h#L444) | 两趟 hash 一致性断言 |
| 162 | `PipelineData::InitializeInstructionComponent` | [`src/compiler/turboshaft/phase.h:301`](../../../v8/src/compiler/turboshaft/phase.h#L301) | 建空 `InstructionSequence` |
| 163 | `PipelineData::InitializeRegisterComponent` | [`src/compiler/turboshaft/phase.cc:19`](../../../v8/src/compiler/turboshaft/phase.cc#L19) | 建 `RegisterAllocationData` |
| 164 | `PipelineData::InitializeCodeGenerator` | [`src/compiler/pipeline-data-inl.h:490`](../../../v8/src/compiler/pipeline-data-inl.h#L490) | new `CodeGenerator` |
| 165 | `GenerateCodeFromTurboshaftGraph` | [`src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478) | 三步串联的实际位置 |
| 166 | `InstructionSelectionPhase` | [`src/compiler/turboshaft/instruction-selection-phase.h:128`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.h#L128) | 选择阶段的 phase 声明 |
| 167 | `InstructionSelectionPhase::Run` | [`src/compiler/turboshaft/instruction-selection-phase.cc:367`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L367) | 先建块再选指令 |
| 168 | `InstructionSelector::ForTurboshaft` | [`src/compiler/turboshaft/instruction-selection-phase.cc:376`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L376) | 构造 + 传参 |
| 169 | `BuiltinPipeline` | [`src/compiler/turboshaft/pipelines.h:603`](../../../v8/src/compiler/turboshaft/pipelines.h#L603) | CSA builtin 的 pipeline |
| 170 | `BuiltinPipeline::OptimizeBuiltin` | [`src/compiler/turboshaft/pipelines.cc:175`](../../../v8/src/compiler/turboshaft/pipelines.cc#L175) | CSA 专用优化 phase 序列 |
| 171 | `CodeAssemblerCompilationJob` | [`src/compiler/code-assembler-compilation-job.h:24`](../../../v8/src/compiler/code-assembler-compilation-job.h#L24) | CSA 作业基类 |
| 172 | `CodeAssemblerCompilationJob::PrepareJobImpl` | [`src/compiler/pipeline.cc:2197`](../../../v8/src/compiler/pipeline.cc#L2197) | 生成图 |
| 173 | `CodeAssemblerTurboshaftCompilationJob` | [`src/compiler/pipeline.cc:2465`](../../../v8/src/compiler/pipeline.cc#L2465) | CSA 的 Turboshaft 子类 |
| 174 | `CodeAssemblerTurboshaftCompilationJob::ExecuteJobImpl` | [`src/compiler/pipeline.cc:2502`](../../../v8/src/compiler/pipeline.cc#L2502) | 走同一条 `GenerateCode` |
| 175 | `CodeStubAssembler` | [`src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) | builtin 侧入口（handoff） |
| 176 | `RegisterConfiguration::Default` | [`src/codegen/register-configuration.cc:203`](../../../v8/src/codegen/register-configuration.cc#L203) | 可分配寄存器集合 |
| 177 | `Scheduler::ComputeSchedule` | [`src/compiler/scheduler.cc:50`](../../../v8/src/compiler/scheduler.cc#L50) | 仅 CSA 桥与单测用（非本文主链路） |

锚点合计 **177 条**（表格连续编号 #1–#177，无缺号）；其中 **x64 专属 22 条**，即 #97–#114 与 #117–#120，全部带 `(x64)` 后缀。锚点表之外的正文还含 131 条内联锚点（与表格部分重叠），`verify_anchors.py` 解析本文共得 **308** 条锚点记录、**308/308 通过**（`--strict` 零漂移）。

## 5. 多实现说明（V8 特有，必须有）

"从图/源码到机器码"在 V8 里至少有 **5 条**独立链路，本文只覆盖其中一条。必须写清边界，否则读者会把本文的 `InstructionSequence` / `LinearScanAllocator` 误当成"所有代码都这么来"。

| # | 链路 | 输入 | 有自己的 `InstructionSequence`？ | 有自己的寄存器分配？ | 最后落到谁 | 本文覆盖？ |
|---|---|---|---|---|---|---|
| 1 | **Turboshaft/TurboFan 优化编译** | 已调度的 `turboshaft::Graph` | **是**（本文主体） | **是**（`LinearScanAllocator`） | `CodeGenerator` → `Assembler` | **是** |
| 2 | **CSA / TSA builtin** | `CodeStubAssembler` 边跑边建的图 | **是**（同一套） | **是**（同一套） | 同上，但入口是 `CodeAssemblerTurboshaftCompilationJob` | **是**（§3.1 与 §6 handoff） |
| 3 | **Maglev** | Maglev IR（`maglev-ir.h`） | **否**：`MaglevCodeGenerator::Generate`（[maglev-code-generator.cc:1829](../../../v8/src/maglev/maglev-code-generator.cc#L1829)）自带一套 | **否**：`StraightForwardRegisterAllocator`（[maglev-regalloc.cc:372](../../../v8/src/maglev/maglev-regalloc.cc#L372)）是自己的 | 自己直接调 `MacroAssembler` | **否**（FLOW-05） |
| 4 | **Sparkplug（baseline）** | `BytecodeArray` | **否**：逐条字节码展开 | **否**：基线帧固定，无全局分配 | `BaselineCompiler`（[baseline-compiler.h:165](../../../v8/src/baseline/baseline-compiler.h#L165)）持 `MacroAssembler masm_` | **否**（FLOW-05） |
| 5 | **wasm Liftoff** | wasm 字节码 | **否** | **否**：`LiftoffAssembler`（[liftoff-assembler.h:100](../../../v8/src/wasm/baseline/liftoff-assembler.h#L100)）继承 `MacroAssembler`，自带线性分配 | `LiftoffCompiler`（[liftoff-compiler.cc:708](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L708)） | **否**（FLOW-11 只提 handoff） |

另有一条**非**编译器链路：`RegExpMacroAssemblerX64`（[regexp-macro-assembler-x64.h:17](../../../v8/src/regexp/x64/regexp-macro-assembler-x64.h#L17)）直接从正则字节码发 x64 指令，不经本文任何一步（FLOW-10）。

**为什么只覆盖 1 与 2**：只有这两条共享 `InstructionSequence` + `LinearScanAllocator` + `CodeGenerator` 这一整套。3/4/5 都各自实现了"寄存器从哪来"和"字节怎么发"，只共用最底层的 `Assembler` / `MacroAssembler`（§3.5 的 112–121 号锚点对它们同样成立，但上面的 1–96 号不成立）。把 5 条混在一份文档里写，会得到一份"什么都说了一点、每条都不准"的文档。

**2 与 1 的差别（这是本文必须回答的第 6 个必答问题）**：走的是**同一条**后端。`CodeAssemblerCompilationJob::PrepareJobImpl`（[pipeline.cc:2197](../../../v8/src/compiler/pipeline.cc#L2197)）在 `generator_(&code_assembler_state_)` 里让 CSA 把图建出来，然后 `CodeAssemblerTurboshaftCompilationJob::ExecuteJobImpl`（:2502）先 `CreateGraphFromTurbofan` 把 TurboFan 图转成 Turboshaft 图，再 `BuiltinPipeline::OptimizeBuiltin`（[pipelines.cc:175](../../../v8/src/compiler/turboshaft/pipelines.cc#L175)）跑 CSA 专用的几个 phase，最后调 `turboshaft_pipeline.GenerateCode(...)`——也就是 `Pipeline::GenerateCode`（[pipelines.cc:139](../../../v8/src/compiler/turboshaft/pipelines.cc#L139)），与优化 JS 函数完全相同的那一个。差别只在**入口前**（图是 CSA 边跑边建的，且要先跨一层 TurboFan→Turboshaft）与**优化 phase 集合**（CSA 用 `CsaEarlyMachineOptimizationPhase` / `CsaLoadEliminationPhase` / `CsaLateEscapeAnalysisPhase` / `CsaBranchEliminationPhase` / `CsaMemoryOptimizationPhase` / `CodeEliminationAndSimplificationPhase`，见 [pipelines.cc:175-195](../../../v8/src/compiler/turboshaft/pipelines.cc#L175-L195)，而 JS 用另一套），以及 `PrepareForInstructionSelection` 里的 PGO/插桩分支（[pipelines.h:294-330](../../../v8/src/compiler/turboshaft/pipelines.h#L294-L330) 对 `kCSA` / `kTSABuiltin` 特判）。

## 6. 与其他流程的衔接

只使用契约冻结的 anchor_id。

### 6.1 入 ← FLOW-05：`H-TIERING-TO-BACKEND`

- **from**：FLOW-05 侧给出的是"图已建好、已优化、已调度"这一状态。具体到本文的入口条件是 `Pipeline::PrepareForInstructionSelection`（[pipelines.h:292](../../../v8/src/compiler/turboshaft/pipelines.h#L292)）已返回 true——它保证了 special RPO 已重排、deferred 已传播、图上的 `source_positions` 可读。
- **to**：[`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
- **衔接点在哪**：`GenerateCodeFromTurboshaftGraph`（[pipeline.cc:478](../../../v8/src/compiler/pipeline.cc#L478)）是两侧的接缝。FLOW-05 的产出（`turboshaft::Pipeline` + 已优化的 `Graph`）作为参数进来，本文的三步在这里被依次调用（:488 / :489 / :494 / :497）。
- **契约核对**：FLOW-05 的 exit_anchor [`PipelineImpl::OptimizeTurbofanGraph @ src/compiler/pipeline.cc:1884`](../../../v8/src/compiler/pipeline.cc#L1884) 实测成立（`bool PipelineImpl::OptimizeTurbofanGraph(Linkage* linkage) {`）。种子表给出的 [`PipelineImpl::CreateGraph @ src/compiler/pipeline.cc:1850`](../../../v8/src/compiler/pipeline.cc#L1850) 也实测成立（`bool PipelineImpl::CreateGraph(Linkage* linkage) {`）。

### 6.2 入 ← FLOW-03：`H-BUILTINS-TO-BACKEND`

- **from**：FLOW-03 侧给出的是 `CodeStubAssembler` 构造出的 builtin 图。
- **to**：[`CodeStubAssembler @ src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71)
- **衔接点在哪**：[`CodeAssemblerCompilationJob::PrepareJobImpl @ src/compiler/pipeline.cc:2197`](../../../v8/src/compiler/pipeline.cc#L2197) 调 `generator_(&code_assembler_state_)`（:2206）生成图；[`CodeAssemblerTurboshaftCompilationJob::ExecuteJobImpl @ src/compiler/pipeline.cc:2502`](../../../v8/src/compiler/pipeline.cc#L2502) 把它送进本文链路。
- **差别**：builtin 的图**不是**从 JS 字节码来的，是 CSA 的 C++ 代码在 `CodeAssemblerState` 上"边跑边发射"出来的。但一旦图建好，后面的选择/分配/发射与 JS 完全同路（§5 的"2 与 1 的差别"）。
- **契约核对**：种子锚点 [`CodeStubAssembler @ src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) 实测成立（`class V8_EXPORT_PRIVATE CodeStubAssembler`）。

### 6.3 出 → FLOW-11：`H-BACKEND-TO-WASM`

- **from**：本文这三步（选择 → 分配 → 发射）在 wasm 函数上同样会发生，但由 wasm 自己的 `CompilationUnit` 调度，且 **wasm 不走 `InstructionSequence`**（Turboshaft 编译的 wasm 走 `GenerateCodeFromTurboshaftGraph`，Liftoff 走自己的发射器）。
- **to**：[`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28)
- **衔接点在哪**：`WasmCompilationUnit::ExecuteCompilation`（[function-compiler.cc:28](../../../v8/src/wasm/function-compiler.cc#L28)）按 `tier_` 分派——Liftoff 走 §5 表格第 5 行，TurboFan/Turboshaft 走本文链路。
- **本文只交代到这里**：wasm 的分层决策、`NativeModule`、代码空间管理都归 FLOW-11。
- **契约核对**：种子锚点 [`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28) 实测成立（`WasmCompilationResult WasmCompilationUnit::ExecuteCompilation(`）。

### 6.4 与 FLOW-08 / FLOW-09 的非 handoff 交集（只标注，不自创 anchor_id）

- 代码空间的分配与写保护：本文停在 `CodeDesc` → `CodeBuilder::BuildInternal`（[factory.cc:134](../../../v8/src/heap/factory.cc#L134)）。`InstructionStream` 的实际分配、code page 的可写切换、以及 `SafepointTable` 落在 metadata 段的哪一段，属于 FLOW-08/FLOW-09。
- safepoint 位图指向的堆对象：本文只说"位图里有这一位"，至于这位指向谁、GC 怎么用它做标记，属于 FLOW-09（本文给了消费侧锚点 `CommonFrame::IterateTurbofanJSOptimizedFrame`，但不展开）。

## 7. open_questions

1. **`InstructionSelector::ForTurbofan` 是否已是死代码**。src/ 内零调用（只有 `ForTurboshaft` 一个工厂，[instruction-selector.cc:4586](../../../v8/src/compiler/backend/instruction-selector.cc#L4586)；:4596 是构造函数转发）。但 [`test/unittests/compiler/backend/instruction-selector-unittest.cc:48`](../../../v8/test/unittests/compiler/backend/instruction-selector-unittest.cc#L48) 仍写 `ForTurbofan`，且该文件整体被 `#if 0`（:21）与 `TODO(391750831): This needs to be ported to Turboshaft` 关掉，而 [`test/unittests/BUILD.gn:666`](../../../v8/test/unittests/BUILD.gn#L666) 仍把它列进 sources。本树无法构建，**无法确认这个被 `#if 0` 掉的单测是否真的不参与编译**（若参与，它引用的 `ForTurbofan` 必须仍存在，那就与"src 内零调用"不矛盾，但说明该 API 是为测试保留的）。这条只能靠能构建的环境确认。
2. **`PipelineData::InitializeInstructionSequence`（[pipeline-data-inl.h:444](../../../v8/src/compiler/pipeline-data-inl.h#L444)）是否为遗留路径**。它内部调 `InstructionBlocksFor(instruction_zone(), schedule())`（:447）走 `Schedule` 重载，但该函数在 src/ 与 test/ 内**均无调用者**（grep 只命中定义本身）。今天的生产路径是 `InstructionSequence::InstructionBlocksFor(zone, graph)`（[phase.h:306](../../../v8/src/compiler/turboshaft/phase.h#L306)）。无法从本树确认这个函数是否只是等删除。
3. **分配阶段的 phase 与 `RegisterAllocator` 的方法不是一一对应**。`register-allocation-phase.h` 里的 phase 结构体（`MeetRegisterConstraintsPhase` :23、`ResolvePhisPhase` :33、`BuildLiveRangesPhase` :43、`BuildLiveRangeBundlesPhase` :53、`AllocateGeneralRegistersPhase` :64、`AllocateFPRegistersPhase` :76、`AllocateSimd128RegistersPhase` :88、`AssignSpillSlotsPhase` :99、`CommitAssignmentPhase` :109、`PopulateReferenceMapsPhase` :119）只是把 `RegisterAllocationData` 上的操作包一层，多个 phase 可能落到同一个类（例如 Phase 5 的 `AssignSpillSlots` 与 Phase 6 的 `CommitAssignment` 都在 `OperandAssigner` 里，[register-allocator.h:1602](../../../v8/src/compiler/backend/register-allocator.h#L1602)）。读代码时不要把 phase 名当成方法名去找。
4. **`BUILTIN_BLOCK_POSITION` 宏的默认开关**。`InstructionBlock` 的 `pgo_execution_count_`、`BlockPositioningPhase`（register-allocation-phase.h 内，`#ifdef BUILTIN_BLOCK_POSITION` 包住）、`Pipeline::AllocateRegisters` 里的 `BlockPositioningPhase` 调用（[pipelines.h:418-427](../../../v8/src/compiler/turboshaft/pipelines.h#L418-L427)）都在这宏下。BUILD.gn 里的声明可读，但本树无法构建，**无法确认默认组合是否定义它**，因此无法断言"PGO 块排布在生产构建里生效"。
5. **线性扫描的复杂度上界**。`LinearScanAllocator::AllocateRegisters`（:3525）的注释只说明"处理所有区间并确保看到所有块边界"（:3610-3616），没有复杂度承诺；代码里有 `FindOptimalSplitPos` 把拆分点外提到循环头（避免循环体内反复溢出），这使它与教科书线性扫描不同。无法用 benchmark 验证真实函数上的行为。
6. **safepoint 位图压缩编码的细节**。`SafepointTableBuilder` 的 `CompressedEntry`（[safepoint-table.h:288](../../../v8/src/codegen/safepoint-table.h#L288) 附近）用"公共位 + tail"压缩，`Emit`（:365）写字节。本文只确认了入口与消费侧的 `FindEntry`，未展开压缩算法本身。
7. **`docs/codegen/assembler-architecture.md` 的一处含糊**。该 doc §4 说两趟跳转优化"re-runs instruction selection, register allocation, and code assembly"——实测 [`pipelines.cc:164-168`](../../../v8/src/compiler/turboshaft/pipelines.cc#L164-L168) 确实重跑这三步，但**不重跑** `PrepareForInstructionSelection`（图没变）。doc 未明说这一点，本文按代码写。不构成 doc 错误，只是不完整。
8. **x64 的 `kFPAliasing` 在 SIMD256 + 指针压缩下的实际取值**。`register-configuration.cc` 用条件编译的 `get_num_allocatable_double_registers()` 等静态函数决定可分配集合，本文只读到结构，无法确认具体分支。
9. **`CodeGenerator::AssembleCode` 里 `FinishCode()` 的语义分裂**。:459-461 留着 `TODO(jgruber): Move all inlined metadata generation into a new, architecture-independent version of FinishCode`，说明作者自己认为当前"三张表在 `AssembleCode` 尾部内联发射、`FinishCode` 只做架构相关收尾"这一分裂是待整理的。本文按现状写，不预测未来形态。
