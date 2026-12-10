---
doc_id: FLOW-11
title: WebAssembly：解码 → Liftoff → Turboshaft → 实例化（wire bytes → NativeModule → WasmCode → WasmInstanceObject）
owner: flow-wasm
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/wasm/module-decoder.cc / module-decoder-impl.h：DecodeWasmModule 三个重载、ModuleDecoderImpl::DecodeModule 的 section 循环、DecodeSection 分派、DecodeCodeSection、FinishDecoding；ValidateFunctions 与 ValidateFunctionBody 的 validate_functions 开关"
  - "src/wasm/streaming-decoder.cc：StreamingDecoder 的 DecodingState 状态机（DecodeModuleHeader / DecodeSectionID / DecodeSectionLength / DecodeSectionPayload / DecodeNumberOfFunctions / DecodeFunctionLength / DecodeFunctionBody）与 SectionBuffer 作为 WireBytesStorage"
  - "src/wasm/wasm-engine.cc：SyncCompile（解码→校验→CompileToNativeModule→WasmModuleObject::New）、AsyncCompile/AsyncInstantiate、EnterDebuggingForIsolate/LeaveDebuggingForIsolate、FlushLiftoffCode；src/wasm/wasm-engine.h 的 NativeModuleCache"
  - "src/wasm/module-compiler.cc：GetDefaultTiersPerModule / GetLazyCompilationTiers、CompileToNativeModule / GetOrCompileNewNativeModule、CompilationStateImpl::InitializeCompilationProgress、ExecuteCompilationUnits、CompileLazy、TriggerTierUp、TransitiveTypeFeedbackProcessor::Process、CompilationStateImpl::TierUpAllFunctions；module-compiler.h 的 AsyncCompileJob 四步"
  - "src/wasm/function-compiler.cc/h：WasmCompilationUnit::ExecuteCompilation 的 tier 分派、Liftoff 失败后回退 Turbofan、WasmCompilationResult 字段"
  - "src/wasm/baseline/liftoff-compiler.cc/h：LiftoffCompiler 的单遍回调、StartFunctionBody/FinishFunction、TierupCheck 成本模型（kTierUpCostForCheck/kTierUpCostForFunctionEntry）、CheckBailoutAllowed、ExecuteLiftoffCompilation、GenerateLiftoffDebugSideTable、LiftoffCompilationContext 的 zone/buffer 复用"
  - "src/wasm/baseline/liftoff-assembler.{h,cc} 与 x64/liftoff-assembler-x64-inl.h：CacheState、MergeIntoNewState、SpillAllRegisters、CheckTierUp 的 x64 发射序列；liftoff-assembler-defs.h 的 kLiftoffAssemblerGpCacheRegs / kLiftoffAssemblerFpCacheRegs / kLiftoffFrameSetupFunctionReg"
  - "src/wasm/turboshaft-graph-interface.cc/h：TurboshaftGraphBuildingInterface、WasmGraphBuilderBase、BuildTSGraph；src/compiler/pipeline.cc 的 Pipeline::GenerateWasmCode 与 wasm 专属 Turboshaft phase 序列"
  - "src/compiler/turboshaft/：Pipeline（SelectInstructions/AllocateRegisters/AssembleCode）、TurboshaftPipelineKind::kWasm、WasmOptimizePhase/WasmGCOptimizePhase/WasmLoweringPhase/WasmDeadCodeEliminationPhase/WasmRevecPhase/WasmSimdPhase"
  - "src/wasm/inlining-tree.h：InliningTree::FullyExpand、kMaxInlinedCount、kMaxInliningNestingDepth；call-site type feedback 的 slots 布局（FeedbackConstants）"
  - "src/wasm/wasm-objects.{h,cc}：WasmModuleObject（CppGCManaged<NativeModule>）、WasmInstanceObject（trusted_data_）、WasmTrustedInstanceData（memory0_start_/jump_table_start_/tiering_budget_array_/dispatch_table0_/feedback_vectors）、WasmInternalFunction、WasmFuncRef、WasmNull、WasmStruct/WasmArray/WasmTypeInfo"
  - "src/wasm/wasm-code-manager.{h,cc}：NativeModule、WasmCodeAllocator、InitializeJumpTableForLazyCompilation、AddCompiledCode/PublishCode/PatchJumpTablesLocked、RemoveCompiledCode/RemoveFilter、WasmCode::RegisterTrapHandlerData"
  - "src/wasm/code-space-access.{h,cc} 的 CodeSpaceWriteScope、src/wasm/jump-table-assembler.h 的 PatchJumpTableSlot、src/wasm/wasm-code-pointer-table.{h,cc} 的 WasmCodePointerTable/SweepSegments"
  - "src/trap-handler/ 全线：RegisterHandlerData / RegisterV8Sandbox / RegisterCoveredMemory / SetLandingPad / TryHandleSignal，以及 BackingStore 的 guard region 预留"
  - "实例化：src/wasm/module-instantiate.cc 的 InstantiateToInstanceObject、InstanceBuilder::Build/Build_Phase1/Build_Phase2/ProcessExports/ExecuteStartFunction、WasmTrustedInstanceData::New"
  - "flags：src/wasm/wasm-features.h 的 FOREACH_WASM_NON_FLAG_FEATURE / FOREACH_WASM_FEATURE_FLAG，src/flags/feature-flags.h 的 experimental/pre-staged/staged 三段，src/flags/flag-definitions.h 的 wasm_* 默认值，gni/v8.gni 的 v8_enable_drumbrake"
scope_out:
  - "wasm 规范本身的语义讨论（指令语义、validation 规则的规范依据）；本文只写 V8 内部怎么实现，不复述规范"
  - "test/wasm-spec-tests 的用例内容与 test/mjsunit/wasm 的测试组织（FLOW-13）"
  - "experimental/ 下的 wasm 实验代码；本文只在 flag 表里登记它们的存在"
  - "JS 侧的分层优化（Sparkplug/Maglev/TurboFan，FLOW-05）与通用后端细节（FLOW-06）；本文只写 wasm 复用它们的位置"
  - "GC 的标记/清扫/压缩算法（FLOW-09）；本文只写 GC 与 wasm 的两个接触点"
  - "非 x64 架构（ia32/arm/arm64/mips64/ppc/riscv/s390/loong64）的 LiftoffAssembler 与跳板发射；仅在共用符号处一句话说明它们同构"
  - "任何性能数字（编译速度 MB/s、加速比、代码体积、tier-up 阈值实测）；本树无法构建运行，见 unverifiable"
entry_anchor: "DecodeWasmModule @ src/wasm/module-decoder.cc:78"
exit_anchor:  "TriggerTierUp @ src/wasm/module-compiler.cc:1581"
handoff:
  - peer: FLOW-06
    direction: in
    anchor_id: "H-BACKEND-TO-WASM"
    from: "指令选择 → 寄存器分配 → 发射 三步在 wasm 上同样发生，但由 wasm 自己的 CompilationUnit 调度；Liftoff 不走 InstructionSequence，TurboFan/Turboshaft 走 GenerateCodeFromTurboshaftGraph"
    to:   "WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28"
  - peer: FLOW-09
    direction: in
    anchor_id: "H-GC-TO-WASM"
    from: "GC 在 kLastResort/kMemoryPressure 下冲刷 Liftoff 代码，并在标记收尾的并行项里回收 wasm 代码指针表段"
    to:   "WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 gn/ninja/gm.py/run-tests.py/d8/mksnapshot）：所有「某函数在第几次调用升到 Turboshaft」「某次 tier-up 后代码体积变化」的结论都只能按 flag 默认值与判据代码推断"
  - "无法用 --trace-wasm-compiler / --trace-wasm-decoder / --trace-wasm-tierup / --trace-wasm-code-gc / --print-wasm-code / --trace-turbo 观察真实的解码顺序、tier-up 时刻与生成的 x64 指令序列"
  - "无法运行 d8 触发真实 wasm deopt（--wasm-deopt），故 LiftoffFrameDescriptionForDeopt 的帧重建结果、deopt 后的恢复点只能读代码"
  - "无法测量任何编译耗时、代码大小、tier-up 阈值下的实际调用次数；v8_flags.wasm_tiering_budget 默认 13000000 只是「近似执行字节数」的配置值，不是实测值"
  - "V8_ENABLE_WEBASSEMBLY / V8_ENABLE_TURBOFAN / V8_ENABLE_DRUMBRAKE / V8_ENABLE_WASM_SIMD256_REVEC 的实际取值由 BUILD.gn + gni/v8.gni 的 declare_args 与构建参数决定；本文只能引用声明与派生规则，无法确认发行构建取到哪一组"
  - "v8_flags 中 DEFINE_DEBUG_BOOL(wasm_opt) 在 DEBUG 构建为可写、非 DEBUG 构建为只读（src/flags/flag-definitions.h:298-300 的宏切换），本树看不出目标构建选了哪支，故「--no-wasm-opt 是否可运行时关闭」在本树不可判定"
  - "本树 docs/wasm/architecture.md 声称 Liftoff 编译速度约 10-20 MB/s，这是文档自述数字，本文不引用为结论"
open_questions:
  - "docs/wasm/architecture.md:13 引用 ValidateSequentially 与 CompileLazy 作为「所有函数体的后台校验任务」，但 ValidateSequentially 在全树 0 命中（只有 docs 里那一处）。实测的校验入口是 src/wasm/module-decoder.cc:556 的 ValidateFunctions（同步路径）与 src/wasm/function-body-decoder.cc:522 的 ValidateFunctionBody（单函数，WasmCompilationUnit::ExecuteCompilation 在 validation_ == kMustValidate 时调用）。文档符号不存在，属 docs 失效"
  - "docs/wasm/architecture.md:45 引用 GenerateWasmCodeFromTurboshaftGraph，全树 0 命中。实测符号是 src/compiler/pipeline.cc:478 的 GenerateCodeFromTurboshaftGraph（JS、builtin、wasm、wrapper 四条路径共用同一个函数）。文档符号名错误"
  - "docs/wasm/architecture.md:98 称 kMinimumSupertypeArraySize = 8 且「subtype checks up to depth 8」，实测 src/wasm/wasm-constants.h:244 为 3。文档与常量冲突，以代码为准：该常量是 supertypes[] 数组的最小预留长度，不是检查深度上限；实际深度由 WasmTypeInfo::supertypes_length 决定"
  - "docs/wasm/architecture.md:152 标题写「10 GB Virtual Reservation」，正文写 8 GB。实测 src/objects/backing-store.cc:39 的 kFullGuardSize32 = 8 GB，GetWasmReservationSize 对 memory32 直接返回该值（无额外 guard 前后缀）。标题的 10 GB 无代码依据"
  - "docs/wasm/architecture.md:103 称 WasmCustomMap 是 Map 子类并提到 --wasm-custom-descriptors 下 WasmObject 表现为 sealed empty JS object。--wasm-custom-descriptors 在本树是 staged 特性（src/flags/feature-flags.h:182，默认 false，需 --wasm-staging），而 wasm_custom_descriptors_permitted（src/flags/flag-definitions.h:2198）默认 true 只是「紧急关闭开关」。默认配置下该行为不可达，本文不写入主链路"
  - "WasmNull 的 64 KB 与 PROT_NONE 载荷页（src/wasm/wasm-objects.h:2190、src/heap/read-only-heap.cc:214）只在 V8_STATIC_ROOTS_BOOL 成立时存在（`#if V8_STATIC_ROOTS_BOOL || V8_STATIC_ROOTS_GENERATION_BOOL`），该宏由构建配置决定，本树无法确认目标构建是否开启；未开启时 struct.get 的隐式 null 检查会走显式分支"
  - "H-GC-TO-WASM 的 to 已按契约修订为 WasmEngine::FlushLiftoffCode（src/wasm/wasm-engine.cc:1075），GC 侧调用点实测为 src/heap/heap.cc:1196（在 FreeCachesOnMemoryPressure 内，条件 gc_reason ∈ {kLastResort, kMemoryPressure} 且 v8_flags.flush_liftoff_code）。第二条接触点 src/heap/mark-compact.cc:3100 的 SweepSegments 不在该 handoff 的 to 上，本文按「同一 handoff 的第二个接触点」写，未自创新 anchor_id。另：CompilationState::TierUpAllFunctions（src/wasm/module-compiler.cc:918）全树唯一调用点是 src/wasm/c-api.cc:1333（序列化 API 序列化前强制提层），与 GC 无关"
  - "wasm 是否有 Liftoff→Turboshaft 的循环 OSR：src/wasm/wasm-builtin-list.h:122 有 Builtin::kWasmOnStackReplace，x64 侧有发射点（src/wasm/baseline/x64/liftoff-assembler-x64-inl.h:5374），但只在 for_debugging 的 kOSRTargetOffset（src/wasm/wasm-constants.h:268）语境下使用（src/wasm/wasm-debug.cc:887、src/wasm/wasm-engine.cc:1759）。正常 tier-up 路径在 Loop 处是「预算检查」而非 OSR 跳转（LiftoffCompiler::Loop 在 !dynamic_tiering() 时才发 StackCheck）。真正的 debug OSR 与 tier-up 是两件事，本文按此区分，但「--wasm-deopt 之外是否存在生产用 OSR」需运行时确认"
  - "src/wasm/turboshaft-graph-interface.cc 与 src/wasm/baseline/liftoff-compiler.cc 均为超大文件（9688 / 12070 行），本文只按其类声明与关键回调取锚点，未逐 opcode 覆盖；具体某条指令在两层的行为差异需要定点精读，本文未穷尽"
  - "--wasm-opt 的运行时可变性不可判定：src/flags/flag-definitions.h:2202-2203 用 DEFINE_DEBUG_BOOL(wasm_opt, true)，而 DEFINE_DEBUG_BOOL 在 DEBUG 构建展开为 DEFINE_BOOL（可写）、非 DEBUG 构建展开为 DEFINE_BOOL_READONLY（src/flags/flag-definitions.h:298-300）。本树看不出目标构建选了哪支，故 --no-wasm-opt 能否在发布构建里生效不可判定"
  - "--wasm-deopt 的默认值随架构而异：src/flags/flag-definitions.h:2166-2172 中 PPC64/S390X/MIPS64-BE 上是 DEFINE_EXPERIMENTAL_FEATURE(wasm_deopt)（默认 false），其余架构（含 x64）是 DEFINE_BOOL(wasm_deopt, true)。WasmGC 的投机内联 + deopt 在 x64 上默认开启，容易被误读为实验特性"
  - "WasmCompilationResult::for_debugging 的双向性：src/wasm/function-compiler.cc:129-136 显式把 for_debugging_ 回写到 Turbofan 结果上（因为调试请求可能因 Liftoff bailout 落到 Turbofan），这使 WasmCode::is_inspectable()（is_liftoff() && for_debugging()，src/wasm/wasm-code-manager.h:270）会正确排除「Turboshaft 但标 debug」的码。该边界属调试流程（FLOW-12），本文未展开"
---

# WebAssembly：解码 → Liftoff → Turboshaft → 实例化

## 1. 一句话总览

一段 wasm wire bytes 从 [`DecodeWasmModule @ src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) 进（严格说是它转调的 [`ModuleDecoderImpl::DecodeModule @ src/wasm/module-decoder-impl.h:2257`](../../../v8/src/wasm/module-decoder-impl.h#L2257) 做 section 循环、[`DecodeSection @ src/wasm/module-decoder-impl.h:415`](../../../v8/src/wasm/module-decoder-impl.h#L415) 按 section code 分派），先用 [`ValidateFunctions @ src/wasm/module-decoder.cc:556`](../../../v8/src/wasm/module-decoder.cc#L556) 把函数体校验掉，得到一个纯 C++ 的 `WasmModule`；[`WasmEngine::SyncCompile @ src/wasm/wasm-engine.cc:651`](../../../v8/src/wasm/wasm-engine.cc#L651) 把它交给 [`CompileToNativeModule @ src/wasm/module-compiler.cc:2253`](../../../v8/src/wasm/module-compiler.cc#L2253)，后者建出 off-heap 的 [`NativeModule @ src/wasm/wasm-code-manager.h:660`](../../../v8/src/wasm/wasm-code-manager.h#L660) 并按 [`GetDefaultTiersPerModule @ src/wasm/module-compiler.cc:983`](../../../v8/src/wasm/module-compiler.cc#L983) 决定每个函数首编用哪层（默认 lazy，即首调才编）；真正编译发生在 [`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28)，它按 [`ExecutionTier @ src/wasm/wasm-tier.h:21`](../../../v8/src/wasm/wasm-tier.h#L21) 二分：`kLiftoff` 走 [`ExecuteLiftoffCompilation @ src/wasm/baseline/liftoff-compiler.cc:11733`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11733)（单遍解码直接发机器码，寄存器分配是 [`CacheState @ src/wasm/baseline/liftoff-assembler.h:127`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L127) 的 ad-hoc 版本），`kTurbofan`（名字是历史的，实现 100% 是 Turboshaft）走 [`Pipeline::GenerateWasmCode @ src/compiler/pipeline.cc:2902`](../../../v8/src/compiler/pipeline.cc#L2902) → [`BuildTSGraph @ src/wasm/turboshaft-graph-interface.cc:9661`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9661) 建 Turboshaft 图 → 一串 wasm 专属 phase → [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478) 做指令选择/寄存器分配/发射。产出的 `WasmCode` 由 [`NativeModule::AddCompiledCode @ src/wasm/wasm-code-manager.cc:2723`](../../../v8/src/wasm/wasm-code-manager.cc#L2723) + [`NativeModule::PublishCode @ src/wasm/wasm-code-manager.cc:1424`](../../../v8/src/wasm/wasm-code-manager.cc#L1424) 落到可执行内存并 patch 跳转表；实例化由 [`InstantiateToInstanceObject @ src/wasm/module-instantiate.cc:1102`](../../../v8/src/wasm/module-instantiate.cc#L1102) 造 JS 堆上的 [`WasmInstanceObject @ src/wasm/wasm-objects.h:849`](../../../v8/src/wasm/wasm-objects.h#L849) 与 trusted 空间的 [`WasmTrustedInstanceData @ src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579)；热点信号最终收在 [`TriggerTierUp @ src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581)。跨 **6 层**：解码层（module-decoder / streaming-decoder）→ 校验层（function-body-decoder）→ 编译调度层（module-compiler / function-compiler）→ 代码生成层（Liftoff 与 Turboshaft 双轨）→ 代码发布层（wasm-code-manager / jump-table / code-pointer-table）→ 实例化层（module-instantiate / wasm-objects，横跨 JS 堆与 trusted 空间）。

关键的一句：**两层编译器的输入是同一份 wire bytes，但是两份不同的「解码视图」**。Liftoff 用 `WasmFullDecoder<Decoder::NoValidationTag, LiftoffCompiler>` 直接调回调发码（[`src/wasm/baseline/liftoff-compiler.cc:11789`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11789)，`kUsesPoppedArgs = false` @ [`src/wasm/baseline/liftoff-compiler.cc:712`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L712)）；Turboshaft 用 `WasmFullDecoder<TurboshaftGraphBuildingInterface::ValidationTag, TurboshaftGraphBuildingInterface>` 把同一条指令流翻成 SSA 图（[`src/wasm/turboshaft-graph-interface.cc:9671`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9671)，`kUsesPoppedArgs = true` @ [`src/wasm/turboshaft-graph-interface.cc:237`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L237)）。字节码不缓存中间表示，两层各自重新走一遍 wire bytes。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant JS as "JS 源（WebAssembly.compile/instantiate）"
    participant WJS as WebAssemblyCompileImpl / WebAssemblyInstantiateImpl
    participant ENG as WasmEngine::SyncCompile
    participant DEC as ModuleDecoderImpl::DecodeModule
    participant VAL as ValidateFunctions
    participant MC as CompileToNativeModule
    participant NM as NativeModule（off-heap）
    participant CU as WasmCompilationUnit::ExecuteCompilation
    participant LF as ExecuteLiftoffCompilation（Liftoff）
    participant TS as Pipeline::GenerateWasmCode（Turboshaft）
    participant PUB as NativeModule::PublishCode
    participant INST as InstantiateToInstanceObject
    participant TIER as TriggerTierUp

    JS->>WJS: module bytes + imports
    WJS->>ENG: SyncCompile(isolate, enabled_features, bytes)
    ENG->>DEC: DecodeWasmModule(isolate, enabled, bytes, validate=true)
    DEC->>DEC: DecodeModuleHeader → DecodeSection 循环（type/import/func/global/export/code/elem/data）
    DEC->>VAL: ValidateFunctions（validate_functions == true）
    VAL-->>DEC: WasmError 或 ok
    DEC-->>ENG: ModuleResult（std::shared_ptr<WasmModule>）
    ENG->>ENG: ValidateAndSetBuiltinImports + ValidateDetectedFeatures
    ENG->>MC: CompileToNativeModule(module, bytes)
    MC->>NM: GetOrCompileNewNativeModule → WasmCodeManager::NewNativeModule
    MC->>MC: GetDefaultTiersPerModule（lazy → {kNone,kNone}；否则 Liftoff/Turbofan）
    MC->>NM: InitializeJumpTableForLazyCompilation（槽位指向 Builtin::kWasmCompileLazy）
    Note over MC,NM: 默认 --wasm-lazy-compilation=true，此刻不编任何函数
    ENG->>ENG: WasmModuleObject::New（挂 CppGCManaged<NativeModule>）
    ENG-->>WJS: MaybeDirectHandle<WasmModuleObject>

    Note over JS,NM: 首次调用某导出函数时
    JS->>NM: 命中跳转表槽 → Builtin::kWasmCompileLazy
    NM->>CU: Runtime_WasmCompileLazy → CompileLazy → ExecuteCompilation
    CU->>LF: tier == kLiftoff（默认）
    LF-->>CU: WasmCompilationResult{code_desc, frame_slot_count, safepoints, trapping_instructions}
    CU->>PUB: AddCompiledCode + PublishCode
    PUB->>NM: PatchJumpTablesLocked（槽位改指新代码）
    NM-->>JS: 跳到已编译代码

    Note over LF,TIER: 热点：Liftoff 在每个回边/返回扣 tiering_budget_array
    LF->>TIER: CheckTierUp 为负 → OOL → Builtin::kWasmTriggerTierUp → Runtime_WasmTriggerTierUp
    TIER->>TIER: 重置预算 + tierup_priority++ + TransitiveTypeFeedbackProcessor::Process
    TIER->>CU: AddNonblockingPriorityCompilationUnit(tier=kTurbofan)
    CU->>TS: ExecuteCompilation(tier == kTurbofan)
    TS->>TS: BuildTSGraph → WasmGCOptimizePhase/WasmLoweringPhase/WasmOptimizePhase/WasmDeadCodeEliminationPhase
    TS->>TS: GenerateCodeFromTurboshaftGraph（SelectInstructions→AllocateRegisters→AssembleCode）
    TS->>PUB: 同一个 AddCompiledCode/PublishCode 路径
    PUB->>NM: patch 跳转表 → 后续调用进顶层层

    JS->>INST: WebAssembly.instantiate(module, imports)
    INST->>INST: InstanceBuilder::Build → Build_Phase1（WasmTrustedInstanceData::New / 内存 / 全局 / 表 / 导入）
    INST->>INST: Build_Phase2 + ProcessExports + ExecuteStartFunction
    INST-->>JS: WasmInstanceObject
```

---

## 3. 分阶段正文

### 3.1 阶段一：解码（wire bytes → WasmModule）

**做什么**：把 flat 的字节流按 wasm 二进制格式切成 section，再按 section code 分派到各自的解码器，产出一个纯 C++ 的 `WasmModule`（不含任何 GC 对象）。[`DecodeWasmModule @ src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) 是给 Isolate 用的重载（带 counters/metrics），它转调不带 Isolate 的重载（[`src/wasm/module-decoder.cc:98`](../../../v8/src/wasm/module-decoder.cc#L98)），后者再转调最内层（[`src/wasm/module-decoder.cc:138`](../../../v8/src/wasm/module-decoder.cc#L138)）——真正的解码在 `ModuleDecoderImpl`。[`ModuleDecoderImpl::DecodeModule @ src/wasm/module-decoder-impl.h:2257`](../../../v8/src/wasm/module-decoder-impl.h#L2257) 做的是：先校模块大小上限，[`DecodeModuleHeader @ src/wasm/module-decoder-impl.h:326`](../../../v8/src/wasm/module-decoder-impl.h#L326) 读 magic+version，然后用 [`WasmSectionIterator @ src/wasm/module-decoder-impl.h:163`](../../../v8/src/wasm/module-decoder-impl.h#L163)（[`src/wasm/module-decoder-impl.h:2273`](../../../v8/src/wasm/module-decoder-impl.h#L2273) 构造）逐 section 走，每个 section 交给 [`DecodeSection @ src/wasm/module-decoder-impl.h:415`](../../../v8/src/wasm/module-decoder-impl.h#L415) 按 code 分派（该函数的 switch 覆盖 type/import/function/table/memory/global/export/start/elem/code/data/datacount/tag/stringref 等）。section 循环结束后 [`FinishDecoding @ src/wasm/module-decoder-impl.h:2242`](../../../v8/src/wasm/module-decoder-impl.h#L2242) 做 `CheckMismatchedCounts` 与 `CalculateGlobalOffsets`，最后如果 `validate_functions` 为真则调 [`ValidateFunctions @ src/wasm/module-decoder.cc:556`](../../../v8/src/wasm/module-decoder.cc#L556)，再校 `ValidateDetectedFeatures`。

**关键锚点**：
- [`DecodeWasmModule @ src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78)
- [`DecodeWasmModule @ src/wasm/module-decoder.cc:98`](../../../v8/src/wasm/module-decoder.cc#L98)（去 Isolate 的重载）
- [`DecodeWasmModule @ src/wasm/module-decoder.cc:138`](../../../v8/src/wasm/module-decoder.cc#L138)（最内层，起 trace scope）
- [`ModuleDecoderImpl @ src/wasm/module-decoder-impl.h:308`](../../../v8/src/wasm/module-decoder-impl.h#L308)
- [`ModuleDecoderImpl::DecodeModule @ src/wasm/module-decoder-impl.h:2257`](../../../v8/src/wasm/module-decoder-impl.h#L2257)
- [`WasmSectionIterator @ src/wasm/module-decoder-impl.h:163`](../../../v8/src/wasm/module-decoder-impl.h#L163)
- [`DecodeSection @ src/wasm/module-decoder-impl.h:415`](../../../v8/src/wasm/module-decoder-impl.h#L415)
- [`DecodeImportSection @ src/wasm/module-decoder-impl.h:1156`](../../../v8/src/wasm/module-decoder-impl.h#L1156)
- [`DecodeCodeSection @ src/wasm/module-decoder-impl.h:1530`](../../../v8/src/wasm/module-decoder-impl.h#L1530)
- [`ModuleDecoderImpl::FinishDecoding @ src/wasm/module-decoder-impl.h:2242`](../../../v8/src/wasm/module-decoder-impl.h#L2242)
- [`ValidateFunctions @ src/wasm/module-decoder.cc:556`](../../../v8/src/wasm/module-decoder.cc#L556)
- [`ValidateFunctionBody @ src/wasm/function-body-decoder.cc:522`](../../../v8/src/wasm/function-body-decoder.cc#L522)
- [`TypeCanonicalizer @ src/wasm/canonical-types.h:47`](../../../v8/src/wasm/canonical-types.h#L47)（type section 的 isorecursive 规范化）

**为什么这么设计**：解码与校验分开、且校验可开关，是因为 streaming 编译要在「还没收到完整模块」时就开始工作。`DecodeModule` 里 section 循环允许 `section_iter.section_code() == kUnknownSectionCode` 时跳过（见 [`src/wasm/module-decoder-impl.h:2277`](../../../v8/src/wasm/module-decoder-impl.h#L2277) 附近的判断），这让自定义 section 不会打断解码。`validate_functions` 这个 bool 参数是**流式编译的关键旋钮**：`WasmEngine::SyncCompile` 传 `true`（[`src/wasm/wasm-engine.cc:665`](../../../v8/src/wasm/wasm-engine.cc#L665) 的注释明写 "This is where sync / sync streaming compilations validate function bodies"），而 streaming 路径把校验推迟到每个函数的编译任务里做（`WasmCompilationUnit::ExecuteCompilation` 在 `validation_ == kMustValidate` 时调 `ValidateFunctionBody`，见 [`src/wasm/function-compiler.cc:51-61`](../../../v8/src/wasm/function-compiler.cc#L51-L61)），从而把校验成本摊到后台线程。这也解释了 [`src/wasm/function-compiler.cc:48-50`](../../../v8/src/wasm/function-compiler.cc#L48-L50) 那段注释：当同时创建 Liftoff 与 Turbofan 两个任务时会重复校验一次，作者认为生产环境不会发生。

**常见误解**：很多人以为 `DecodeWasmModule` 会「编译」函数，或者以为校验发生在实例化时。实际是：`DecodeWasmModule` 只做结构解码 + （可选）函数体校验，**一个字节的机器码都不产生**；编译发生在 `CompileToNativeModule` 之后的 `WasmCompilationUnit::ExecuteCompilation`，而实例化时函数可能仍然是 `WasmCompileLazy` 占位——默认 `--wasm-lazy-compilation=true`（[`src/flags/flag-definitions.h:2278`](../../../v8/src/flags/flag-definitions.h#L2278)）下，[`GetDefaultTiersPerModule @ src/wasm/module-compiler.cc:983`](../../../v8/src/wasm/module-compiler.cc#L983) 对 lazy 模块直接返回 `{ExecutionTier::kNone, ExecutionTier::kNone}`（[`src/wasm/module-compiler.cc:987`](../../../v8/src/wasm/module-compiler.cc#L987)）。

---

### 3.2 阶段二：分层决策与编译调度（WasmModule → 每个函数的 tier）

**做什么**：`WasmEngine::SyncCompile` 在拿到 `WasmModule` 后调 [`CompileToNativeModule @ src/wasm/module-compiler.cc:2253`](../../../v8/src/wasm/module-compiler.cc#L2253)，后者经 [`GetOrCompileNewNativeModule @ src/wasm/module-compiler.cc:2171`](../../../v8/src/wasm/module-compiler.cc#L2171)（先查 [`NativeModuleCache @ src/wasm/wasm-engine.h:77`](../../../v8/src/wasm/wasm-engine.h#L77)）拿到或新建 `NativeModule`，然后 [`CompilationStateImpl::InitializeCompilationProgress @ src/wasm/module-compiler.cc:3878`](../../../v8/src/wasm/module-compiler.cc#L3878) 为每个函数写一条 1 字节的「编译进度」（编码 blocking tier / nonblocking tier / reached tier 三个字段）。tier 的取值由 [`GetDefaultTiersPerModule @ src/wasm/module-compiler.cc:983`](../../../v8/src/wasm/module-compiler.cc#L983) 决定：lazy 模块 → 双 kNone；debug 状态 → 双 kLiftoff；否则 blocking = `--liftoff` ? kLiftoff : kTurbofan，nonblocking = 若 `!--wasm-dynamic-tiering && --wasm-tier-up` 则 kTurbofan，否则同 blocking。之后 [`ExecuteCompilationUnits @ src/wasm/module-compiler.cc:1953`](../../../v8/src/wasm/module-compiler.cc#L1953) 在 worker 线程上把这些 unit 跑掉；lazy 场景下真正的编译推迟到首调，由 [`CompileLazy @ src/wasm/module-compiler.cc:1135`](../../../v8/src/wasm/module-compiler.cc#L1135) 用 [`GetLazyCompilationTiers @ src/wasm/module-compiler.cc:1000`](../../../v8/src/wasm/module-compiler.cc#L1000) 现算 tier。

**关键锚点**：
- [`WasmEngine::SyncCompile @ src/wasm/wasm-engine.cc:651`](../../../v8/src/wasm/wasm-engine.cc#L651)
- [`CompileToNativeModule @ src/wasm/module-compiler.cc:2253`](../../../v8/src/wasm/module-compiler.cc#L2253)
- [`GetOrCompileNewNativeModule @ src/wasm/module-compiler.cc:2171`](../../../v8/src/wasm/module-compiler.cc#L2171)
- [`NativeModuleCache @ src/wasm/wasm-engine.h:77`](../../../v8/src/wasm/wasm-engine.h#L77)
- [`WasmCodeManager::NewNativeModule @ src/wasm/wasm-code-manager.cc:2572`](../../../v8/src/wasm/wasm-code-manager.cc#L2572)
- [`CompilationStateImpl::InitializeCompilationProgress @ src/wasm/module-compiler.cc:3878`](../../../v8/src/wasm/module-compiler.cc#L3878)
- [`GetDefaultTiersPerModule @ src/wasm/module-compiler.cc:983`](../../../v8/src/wasm/module-compiler.cc#L983)
- [`GetLazyCompilationTiers @ src/wasm/module-compiler.cc:1000`](../../../v8/src/wasm/module-compiler.cc#L1000)
- [`ExecuteCompilationUnits @ src/wasm/module-compiler.cc:1953`](../../../v8/src/wasm/module-compiler.cc#L1953)
- [`CompileLazy @ src/wasm/module-compiler.cc:1135`](../../../v8/src/wasm/module-compiler.cc#L1135)
- [`NativeModule::InitializeJumpTableForLazyCompilation @ src/wasm/wasm-code-manager.cc:1238`](../../../v8/src/wasm/wasm-code-manager.cc#L1238)
- [`Builtin::kWasmCompileLazy @ src/wasm/wasm-code-manager.cc:1256`](../../../v8/src/wasm/wasm-code-manager.cc#L1256)
- [`AsyncCompileJob @ src/wasm/module-compiler.h:113`](../../../v8/src/wasm/module-compiler.h#L113)（异步路径的四步：`DecodeModule`/`PrepareNativeModule`/`FinishCompilation`/`Fail`，见 [`src/wasm/module-compiler.h:159/167/171`](../../../v8/src/wasm/module-compiler.h#L159)）
- [`CompilationState @ src/wasm/compilation-environment.h:102`](../../../v8/src/wasm/compilation-environment.h#L102)

**为什么这么设计**：三层 tier 决策（lazy / eager-blocking / eager-nonblocking）本质是在「首调延迟」与「首调吞吐」之间取舍。lazy 让 compile 调用立刻返回（`WebAssembly.compile` 的 promise 早 resolve），代价是首调要进 runtime 编一次。[`InitializeJumpTableForLazyCompilation @ src/wasm/wasm-code-manager.cc:1238`](../../../v8/src/wasm/wasm-code-manager.cc#L1238) 为每个函数槽位写一条指向 `Builtin::kWasmCompileLazy` 的跳转（[`src/wasm/wasm-code-manager.cc:1256`](../../../v8/src/wasm/wasm-code-manager.cc#L1256) 取该 builtin 在 far jump table 里的索引），这就是「占位符」的物理实现：**跳转表本身就是分层状态机**，槽位指向谁就代表这个函数当前在哪一层。`NativeModule::PublishCode` 之后 [`PatchJumpTablesLocked @ src/wasm/wasm-code-manager.cc:1821`](../../../v8/src/wasm/wasm-code-manager.cc#L1821) 改写槽位，不需要任何锁住整个模块的操作。

**常见误解**：容易以为 `WebAssembly.compile()` 会编译所有函数。默认不会——`--wasm-lazy-compilation` 默认 true（[`src/flags/flag-definitions.h:2278`](../../../v8/src/flags/flag-definitions.h#L2278)），`GetDefaultTiersPerModule` 对 lazy 模块返回双 kNone，整个模块零机器码产出，只有跳转表被填成 `WasmCompileLazy`。第二个误解是以为 `--wasm-tier-up` 与 `--wasm-dynamic-tiering` 是同一件事：前者只在 `!dynamic_tiering` 时被读（[`src/wasm/module-compiler.cc:994`](../../../v8/src/wasm/module-compiler.cc#L994) 的 `eager_tier_up`），后者才是运行期预算驱动的热升级开关。

---

### 3.3 阶段三：Tier-1 —— Liftoff 单遍编译（wire bytes → x64 机器码）

**做什么**：[`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28) 按 `tier_` 分派，`kLiftoff` 分支构造 `LiftoffOptions` 并调 [`ExecuteLiftoffCompilation @ src/wasm/baseline/liftoff-compiler.cc:11733`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11733)。后者用预校验过的 wire bytes 实例化 `WasmFullDecoder<Decoder::NoValidationTag, LiftoffCompiler>`（[`src/wasm/baseline/liftoff-compiler.cc:11789`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11789)）——**NoValidationTag 意味着这一步不再校验**——然后 `decoder.Decode()` 把每条 opcode 直接打到 `LiftoffCompiler` 的回调上：[`StartFunctionBody @ src/wasm/baseline/liftoff-compiler.cc:1309`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1309) 建帧/初始化参数、各 opcode handler 边解码边发码、[`FinishFunction @ src/wasm/baseline/liftoff-compiler.cc:1594`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1594) 收尾（patch 栈帧大小、发 safepoint 表、发 OOL 代码）。寄存器分配不是图算法，而是 [`LiftoffAssembler::CacheState @ src/wasm/baseline/liftoff-assembler.h:127`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L127) 维护的「每个值现在在哪个 cache 寄存器 / 哪个栈槽 / 是不是常量」三态表；控制流汇合由 [`MergeIntoNewState @ src/wasm/baseline/liftoff-assembler.h:576`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L576) 把**第一个到达的分支**的状态固化成目标状态，后来的分支往里搬。

**关键锚点**：
- [`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28)
- [`LiftoffCompiler @ src/wasm/baseline/liftoff-compiler.cc:708`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L708)
- [`ExecuteLiftoffCompilation @ src/wasm/baseline/liftoff-compiler.cc:11733`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11733)
- [`WasmFullDecoder @ src/wasm/function-body-decoder-impl.h:3180`](../../../v8/src/wasm/function-body-decoder-impl.h#L3180)
- [`WasmFullDecoder::Decode @ src/wasm/function-body-decoder-impl.h:3213`](../../../v8/src/wasm/function-body-decoder-impl.h#L3213)
- [`LiftoffCompiler::kUsesPoppedArgs @ src/wasm/baseline/liftoff-compiler.cc:712`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L712)
- [`LiftoffCompiler::StartFunctionBody @ src/wasm/baseline/liftoff-compiler.cc:1309`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1309)
- [`LiftoffCompiler::FinishFunction @ src/wasm/baseline/liftoff-compiler.cc:1594`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1594)
- [`LiftoffAssembler @ src/wasm/baseline/liftoff-assembler.h:100`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L100)
- [`LiftoffAssembler::CacheState @ src/wasm/baseline/liftoff-assembler.h:127`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L127)
- [`LiftoffAssembler::MergeIntoNewState @ src/wasm/baseline/liftoff-assembler.h:576`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L576)
- [`LiftoffAssembler::SpillAllRegisters @ src/wasm/baseline/liftoff-assembler.cc:769`](../../../v8/src/wasm/baseline/liftoff-assembler.cc#L769)
- [`kLiftoffAssemblerGpCacheRegs (x64) @ src/wasm/baseline/liftoff-assembler-defs.h:36`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L36)（`{rax, rcx, rdx, rbx, rsi, rdi, r8, r9, r12, r15}`，注释明写 r10/r11 是 scratch、r13 是 root、r14 是 cage base）
- [`kLiftoffAssemblerFpCacheRegs (x64) @ src/wasm/baseline/liftoff-assembler-defs.h:41`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L41)（xmm0–xmm13；xmm14/xmm15 是 scratch）
- [`kLiftoffFrameSetupFunctionReg (x64) @ src/wasm/baseline/liftoff-assembler-defs.h:48`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L48)（r12）
- [`kWasmImplicitArgRegister (x64) @ src/codegen/x64/register-x64.h:460`](../../../v8/src/codegen/x64/register-x64.h#L460)（rsi）
- [`WasmLiftoffFrameConstants @ src/execution/x64/frame-constants-x64.h:107`](../../../v8/src/execution/x64/frame-constants-x64.h#L107)
- [`LiftoffAssembler::CheckTierUp (x64) @ src/wasm/baseline/x64/liftoff-assembler-x64-inl.h:390`](../../../v8/src/wasm/baseline/x64/liftoff-assembler-x64-inl.h#L390)
- [`LiftoffCompilationContext @ src/wasm/baseline/liftoff-compiler.h:45`](../../../v8/src/wasm/baseline/liftoff-compiler.h#L45)（zone/buffer 跨函数复用：`ResetZone`/`NewAssemblerBuffer`/`CommitCode`）
- [`CheckBailoutAllowed @ src/wasm/baseline/liftoff-compiler.cc:426`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L426)

**为什么这么设计**：`docs/wasm/liftoff.md` 把这个取舍总结成三条硬约束：单遍、无 IR、无活跃性分析。代码里的证据是：[`SpillAllRegisters @ src/wasm/baseline/liftoff-assembler.cc:769`](../../../v8/src/wasm/baseline/liftoff-assembler.cc#L769) 在每次调用前把所有 cache 寄存器落栈（于是普通调用点的 safepoint 只需记栈，不用记寄存器）；`MergeIntoNewState` 不做双向协商，第一个到达者定状态；寄存器不够时用 `GetNextSpillReg` 轮转挑受害者。还有一条不太显眼但很关键的：[`LiftoffCompilationContext @ src/wasm/baseline/liftoff-compiler.h:45`](../../../v8/src/wasm/baseline/liftoff-compiler.h#L45) 跨函数复用 Zone 与 assembler buffer（`ExecuteLiftoffCompilation` 里 `context ? context->zone() : &owned_zone.emplace(...)`，见 [`src/wasm/baseline/liftoff-compiler.cc:11745-11747`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11745-L11747)），避免每函数一次 `Zone`/`AssemblerBuffer` 分配——这条在 lazy 编译（每次只编一个函数）下收益最大。

**常见误解**：最大的误解是「Liftoff 是解释器」或「Liftoff 产出字节码」。Liftoff 直接产出**经过寄存器分配的机器码**，`CacheState` 确实是「抽象寄存器状态机」，但它作用于机器寄存器而不是字节码操作数栈。第二个误解是「Liftoff bailout 会崩溃」：[`CheckBailoutAllowed @ src/wasm/baseline/liftoff-compiler.cc:426`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L426) 把 bailout 限制在实验特性/缺 CPU 特性/`--enable-testing-opcode-in-wasm`/未完成的社区移植上，其余情况 FATAL；而 `ExecuteCompilation` 在 Liftoff 失败时会用同一个 `func_index` 重试 Turbofan（[`src/wasm/function-compiler.cc:100-108`](../../../v8/src/wasm/function-compiler.cc#L100-L108)），所以「Liftoff 编不出来」在生产上等于「降级到顶层编译」，不是错误。第三个误解：`kWasmImplicitArgRegister` 与 `kContextRegister` 在 x64 上是**同一个物理寄存器 rsi**（[`src/codegen/x64/register-x64.h:443`](../../../v8/src/codegen/x64/register-x64.h#L443) 与 `:460`），这正是 JS↔wasm 跨界必须换语义的原因，也是 [`WasmLiftoffFrameConstants::kInstanceDataOffset @ src/execution/x64/frame-constants-x64.h:110`](../../../v8/src/execution/x64/frame-constants-x64.h#L110) 必须把实例数据落栈的原因——不能指望它一直在寄存器里。

---

### 3.4 阶段四：Tier-2 —— Turboshaft 图编译（wire bytes → SSA 图 → x64 机器码）

**做什么**：`WasmCompilationUnit::ExecuteCompilation` 的 `kTurbofan` 分支调 [`compiler::turboshaft::ExecuteTurboshaftWasmCompilation @ src/compiler/turboshaft/wasm-turboshaft-compiler.cc:14`](../../../v8/src/compiler/turboshaft/wasm-turboshaft-compiler.cc#L14)（[`src/wasm/function-compiler.cc:123`](../../../v8/src/wasm/function-compiler.cc#L123)），它只是一层薄壳，直接转 [`Pipeline::GenerateWasmCode @ src/compiler/pipeline.cc:2902`](../../../v8/src/compiler/pipeline.cc#L2902)。后者做四件事：(1) 建 `TurboshaftPipelineKind::kWasm` 的 `PipelineData`（[`src/compiler/pipeline.cc:2993`](../../../v8/src/compiler/pipeline.cc#L2993)，`SetIsWasmFunction`），并用 [`Graph::Origin::kPureTurboshaft @ src/compiler/pipeline.cc:3006`](../../../v8/src/compiler/pipeline.cc#L3006) 初始化图组件——**注意这里是纯 Turboshaft 图，不走 TurboFan 的 SoN 前端**；(2) [`BuildTSGraph @ src/wasm/turboshaft-graph-interface.cc:9661`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9661)（调用点 [`src/compiler/pipeline.cc:3008`](../../../v8/src/compiler/pipeline.cc#L3008)）把 wire bytes 重新解一遍，这次解码器是 `WasmFullDecoder<TurboshaftGraphBuildingInterface::ValidationTag, TurboshaftGraphBuildingInterface>`（[`src/wasm/turboshaft-graph-interface.cc:9671`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9671)），回调把每条指令翻成 Turboshaft op；(3) 跑 wasm 专属 phase 序列；(4) [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)（调用点 [`src/compiler/pipeline.cc:3114`](../../../v8/src/compiler/pipeline.cc#L3114)）做 `SelectInstructions → AllocateRegisters → AssembleCode`。

wasm 专属 phase 序列（按 `GenerateWasmCode` 内的顺序，含条件）：
| 顺序 | phase | 触发条件 | 锚点 |
|---|---|---|---|
| 1 | `WasmRevecPhase` | `V8_ENABLE_WASM_SIMD256_REVEC && x64` 且 `--wasm-revectorize` 且 CPU 有 AVX/AVX2 且检测到 SIMD | [`src/compiler/pipeline.cc:3036`](../../../v8/src/compiler/pipeline.cc#L3036) |
| 2 | `RandomReschedulingPhase` | `--wasm-random-rescheduling`（实验，默认 false） | [`src/compiler/pipeline.cc:3051`](../../../v8/src/compiler/pipeline.cc#L3051) |
| 3 | `LoopPeelingPhase` | `--wasm-loop-peeling`（默认 true）且模块用了 wasm GC 特性 | [`src/compiler/pipeline.cc:3059`](../../../v8/src/compiler/pipeline.cc#L3059) |
| 4 | `LoopUnrollingPhase` | `--wasm-loop-unrolling`（默认 true） | 同函数内，[`src/compiler/pipeline.cc:3065`](../../../v8/src/compiler/pipeline.cc#L3065) 附近 |
| 5 | `WasmGCOptimizePhase` | `--wasm-opt`（默认 true）且用了 GC 特性 | [`src/compiler/pipeline.cc:3069`](../../../v8/src/compiler/pipeline.cc#L3069) |
| 6 | `WasmLoweringPhase` | 无条件（`CHECK`） | 同函数内 |
| 7 | `WasmOptimizePhase` | `wasm_opt` | [`src/compiler/pipeline.cc:3081`](../../../v8/src/compiler/pipeline.cc#L3081) |
| 8 | `WasmDebugMemoryLoweringPhase` | 仅 `DEBUG` 且 `!--wasm-opt` | 同函数内 |
| 9 | `Int64LoweringPhase` | 32 位机器（`mcgraph->machine()->Is32()`），x64 不跑 | 同函数内 |
| 10 | `WasmDeadCodeEliminationPhase` | 无条件（`CHECK`） | 同函数内 |
| 11 | `WasmSimdPhase` | 仅 `V8_TARGET_ARCH_ARM64` + `--wasm-simd-opt` + 有 SIMD | [`src/compiler/pipeline.cc:3100`](../../../v8/src/compiler/pipeline.cc#L3100) |

**关键锚点**：
- [`ExecuteTurboshaftWasmCompilation @ src/compiler/turboshaft/wasm-turboshaft-compiler.cc:14`](../../../v8/src/compiler/turboshaft/wasm-turboshaft-compiler.cc#L14)
- [`Pipeline::GenerateWasmCode @ src/compiler/pipeline.cc:2902`](../../../v8/src/compiler/pipeline.cc#L2902)
- [`TurboshaftPipelineKind @ src/compiler/turboshaft/phase.h:181`](../../../v8/src/compiler/turboshaft/phase.h#L181)（含 `kWasm`）
- [`kPureTurboshaft @ src/compiler/pipeline.cc:3006`](../../../v8/src/compiler/pipeline.cc#L3006)
- [`BuildTSGraph @ src/wasm/turboshaft-graph-interface.cc:9661`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9661)
- [`TurboshaftGraphBuildingInterface @ src/wasm/turboshaft-graph-interface.cc:218`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L218)
- [`WasmGraphBuilderBase @ src/wasm/turboshaft-graph-interface.h:56`](../../../v8/src/wasm/turboshaft-graph-interface.h#L56)
- [`kUsesPoppedArgs @ src/wasm/turboshaft-graph-interface.cc:237`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L237)
- [`WasmGCOptimizePhase @ src/compiler/turboshaft/wasm-gc-optimize-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-gc-optimize-phase.h#L16)
- [`WasmOptimizePhase @ src/compiler/turboshaft/wasm-optimize-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-optimize-phase.h#L16)
- [`WasmLoweringPhase @ src/compiler/turboshaft/wasm-lowering-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-lowering-phase.h#L16)
- [`WasmDeadCodeEliminationPhase @ src/compiler/turboshaft/wasm-dead-code-elimination-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-dead-code-elimination-phase.h#L16)
- [`WasmOptimizePhase @ src/compiler/pipeline.cc:3081`](../../../v8/src/compiler/pipeline.cc#L3081)（调用点）
- [`WasmGCOptimizePhase @ src/compiler/pipeline.cc:3069`](../../../v8/src/compiler/pipeline.cc#L3069)（调用点）
- [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)
- [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:3114`](../../../v8/src/compiler/pipeline.cc#L3114)（wasm 的调用点）
- [`Pipeline @ src/compiler/turboshaft/pipelines.h:64`](../../../v8/src/compiler/turboshaft/pipelines.h#L64)
- [`Pipeline::SelectInstructions @ src/compiler/turboshaft/pipelines.h:346`](../../../v8/src/compiler/turboshaft/pipelines.h#L346)
- [`Pipeline::AllocateRegisters @ src/compiler/turboshaft/pipelines.h:396`](../../../v8/src/compiler/turboshaft/pipelines.h#L396)
- [`Pipeline::AssembleCode @ src/compiler/turboshaft/pipelines.h:470`](../../../v8/src/compiler/turboshaft/pipelines.h#L470)
- [`InstructionSelectionPhase @ src/compiler/turboshaft/instruction-selection-phase.h:128`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.h#L128)
- [`InstructionSelector::ForTurboshaft @ src/compiler/turboshaft/instruction-selection-phase.cc:376`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L376)
- [`AssembleCodePhase @ src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203)
- [`AllocateGeneralRegistersPhase @ src/compiler/turboshaft/register-allocation-phase.h:64`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L64)
- [`RegisterAllocator @ src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349)
- [`RegisterAllocator::LinearScanAllocator @ src/compiler/backend/register-allocator.h:1428`](../../../v8/src/compiler/backend/register-allocator.h#L1428)
- [`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)

**为什么这么设计**：`Graph::Origin::kPureTurboshaft` 这一行是理解 wasm 分层的关键对照物。FLOW-05/契约 §7.4 已经摊清楚：**JS** 的默认路径是 TurboFan SoN 前端建图（[`pipeline.cc:807`](../../../v8/src/compiler/pipeline.cc#L807) 的 `CreateGraph`）→ `CreateGraphFromTurbofan` → `OptimizeTurboshaftGraph`；**wasm** 完全跳过 SoN，`BuildTSGraph` 直接从 wire bytes 建 Turboshaft 图。所以「wasm 的优化器 100% 是 Turboshaft」这句话成立，而「JS 的优化器 100% 是 Turboshaft」不成立。这也解释了为什么 [`src/wasm/wasm-tier.h:21`](../../../v8/src/wasm/wasm-tier.h#L21) 的枚举还叫 `kTurbofan`：它是历史名字，实际执行的是 Turboshaft 管线，[`WasmCode::is_turbofan @ src/wasm/wasm-code-manager.h:261`](../../../v8/src/wasm/wasm-code-manager.h#L261) 与 `is_liftoff @ :259` 都只是拿这个枚举值比大小做 tier 判定。

**常见误解**：三个连环误解。(1) 以为 wasm 的 Turboshaft 复用 JS 的 Turbolev 前端——不，`--turbolev`（[`src/flags/flag-definitions.h:1770`](../../../v8/src/flags/flag-definitions.h#L1770)，默认 false）只影响 JS，wasm 从来不读它；(2) 以为 `ExecutionTier::kTurbofan` 意味着跑 TurboFan 的机器码管线——`GenerateWasmCode` 里 `TFPipelineData` 与 `MachineGraph` 确实被建了（为了复用 `CodeGenerator`、`Linkage`、`SourcePositionTable` 等基础设施），但图本身是 Turboshaft 的，走 `GenerateCodeFromTurboshaftGraph` 而非 SoN 的 `SelectInstructions`；(3) 以为两层编译器共享中间产物——不共享，Liftoff 产 `WasmCompilationResult.code_desc`，Turboshaft 产同一个结构但内容由完全不同的后备生成，唯一共享的是 wire bytes、call descriptor（`GetWasmCallDescriptor`）和发布路径。

---

### 3.5 阶段五：代码发布与代码空间（WasmCode → 可执行内存 / 跳转表 / 代码指针表）

**做什么**：两条 tier 产出的 `WasmCompilationResult` 走同一个出口：[`NativeModule::AddCompiledCode @ src/wasm/wasm-code-manager.cc:2723`](../../../v8/src/wasm/wasm-code-manager.cc#L2723) 把结果搬进 [`WasmCodeAllocator @ src/wasm/wasm-code-manager.h:590`](../../../v8/src/wasm/wasm-code-manager.h#L590) 管理的可执行内存（`AllocateForCode`），返回 `UnpublishedWasmCode`；[`NativeModule::PublishCode @ src/wasm/wasm-code-manager.cc:1424`](../../../v8/src/wasm/wasm-code-manager.cc#L1424) 再调 `PublishCodeLocked`，后者 [`PatchJumpTablesLocked @ src/wasm/wasm-code-manager.cc:1821`](../../../v8/src/wasm/wasm-code-manager.cc#L1821) 改写跳转表槽位，[`JumpTableAssembler::PatchJumpTableSlot @ src/wasm/jump-table-assembler.h:147`](../../../v8/src/wasm/jump-table-assembler.h#L147) 在写保护范围内写入新目标。写保护由 [`CodeSpaceWriteScope @ src/wasm/code-space-access.h:43`](../../../v8/src/wasm/code-space-access.h#L43) 承担（在 Apple Silicon 上用 APRR/MAP_JIT、在有 Intel PKU 时用 pkey、否则退回 `mprotect`）。间接调用的目标不直接存裸指针，而是走 [`WasmCodePointerTable @ src/wasm/wasm-code-pointer-table.h:62`](../../../v8/src/wasm/wasm-code-pointer-table.h#L62) 的 32 位 handle（entry 含 `entrypoint_` 与 `signature_hash_`，[`src/wasm/wasm-code-pointer-table.h:46/48`](../../../v8/src/wasm/wasm-code-pointer-table.h#L46)），entry 初始化在 [`InitializeJumpTableForLazyCompilation @ src/wasm/wasm-code-manager.cc:1238`](../../../v8/src/wasm/wasm-code-manager.cc#L1238) 的循环里完成。

**关键锚点**：
- [`WasmCodeAllocator @ src/wasm/wasm-code-manager.h:590`](../../../v8/src/wasm/wasm-code-manager.h#L590)
- [`NativeModule::AddCompiledCode @ src/wasm/wasm-code-manager.cc:2723`](../../../v8/src/wasm/wasm-code-manager.cc#L2723)
- [`NativeModule::PublishCode @ src/wasm/wasm-code-manager.cc:1424`](../../../v8/src/wasm/wasm-code-manager.cc#L1424)
- [`NativeModule::PatchJumpTablesLocked @ src/wasm/wasm-code-manager.cc:1821`](../../../v8/src/wasm/wasm-code-manager.cc#L1821)
- [`JumpTableAssembler::PatchJumpTableSlot @ src/wasm/jump-table-assembler.h:147`](../../../v8/src/wasm/jump-table-assembler.h#L147)
- [`CodeSpaceWriteScope @ src/wasm/code-space-access.h:43`](../../../v8/src/wasm/code-space-access.h#L43)
- [`RwxMemoryWriteScope @ src/common/code-memory-access.h:91`](../../../v8/src/common/code-memory-access.h#L91)（CodeSpaceWriteScope 的底层）
- [`WasmCodePointerTable @ src/wasm/wasm-code-pointer-table.h:62`](../../../v8/src/wasm/wasm-code-pointer-table.h#L62)
- [`GetProcessWideWasmCodePointerTable @ src/wasm/wasm-code-pointer-table.h:166`](../../../v8/src/wasm/wasm-code-pointer-table.h#L166)
- [`WasmCodePointerTable::SweepSegments @ src/wasm/wasm-code-pointer-table.cc:60`](../../../v8/src/wasm/wasm-code-pointer-table.cc#L60)
- [`kDefaultMaxWasmCodeSpaceSizeMb @ src/common/globals.h:566`](../../../v8/src/common/globals.h#L566)（x64 = 1024 MB）
- [`kMaxCommittedWasmCodeMB @ src/common/globals.h:550`](../../../v8/src/common/globals.h#L550)（4095 MB，进程级上限）
- [`WasmEngine::AddPotentiallyDeadCode @ src/wasm/wasm-engine.cc:1823`](../../../v8/src/wasm/wasm-engine.cc#L1823)
- [`WasmEngine::TriggerCodeGC_Locked @ src/wasm/wasm-engine.cc:1842`](../../../v8/src/wasm/wasm-engine.cc#L1842)
- [`CodeRange @ src/heap/code-range.h:112`](../../../v8/src/heap/code-range.h#L112)（iOS 上 wasm 代码空间借 JS 的 CodeRange page allocator，见 [`src/wasm/wasm-code-manager.cc:2211`](../../../v8/src/wasm/wasm-code-manager.cc#L2211)）

**为什么这么设计**：wasm 代码**不在 GC 堆上**。这不是洁癖，是必需：wasm 代码要长期可执行、要能被多个 `WasmInstanceObject` 共享、要能跨 Worker Isolate 共享，而 V8 堆会压缩搬迁。于是有三层地址空间：`NativeModule` 持有 off-heap 的 `WasmCodeAllocator`（进程级 VA 预留），跳转表在代码空间开头（`NativeModule::GetCode` / `main_jump_table_` @ [`src/wasm/wasm-code-manager.h:1108`](../../../v8/src/wasm/wasm-code-manager.h#L1108)），`WasmCodePointerTable` 是进程级单例（`GetProcessWideWasmCodePointerTable`）。代码本身也要回收，但用的是**引用计数 + 独立的 wasm code GC**，不是 JS 的 GC：`AddPotentiallyDeadCode` 在「潜在死代码 > 64KB + 已提交代码空间的 10%」时触发（[`src/wasm/wasm-engine.cc:1831-1838`](../../../v8/src/wasm/wasm-engine.cc#L1831-L1838)），由 `--wasm-code-gc`（默认 true，[`src/flags/flag-definitions.h:2283`](../../../v8/src/flags/flag-definitions.h#L2283)）控制。

**常见误解**：以为 wasm 代码被 JS GC 回收。不。JS GC 只管 `WasmInstanceObject`/`WasmModuleObject`/`WasmTrustedInstanceData` 这些堆对象（`WasmModuleObject` 用 `CppGCManaged<NativeModule>` 持有一个 GC 感知的引用，[`src/wasm/wasm-objects.h:203`](../../../v8/src/wasm/wasm-objects.h#L203)），`NativeModule` 本身的回收靠 C++ 侧 `std::shared_ptr` + cppgc 的 `CppGCManaged` 包装；机器码的回收靠 `--wasm-code-gc` 那条独立路径。三条生命周期是三套机制，容易混成一套。

---

### 3.6 阶段六：实例化（NativeModule → WasmInstanceObject + WasmTrustedInstanceData）

**做什么**：[`InstantiateToInstanceObject @ src/wasm/module-instantiate.cc:1102`](../../../v8/src/wasm/module-instantiate.cc#L1102) 是入口（`WasmEngine::SyncInstantiate` 与 `AsyncInstantiate` 都汇到它）。它建一个 [`InstanceBuilder @ src/wasm/module-instantiate.cc:932`](../../../v8/src/wasm/module-instantiate.cc#L932) 并调 [`InstanceBuilder::Build @ src/wasm/module-instantiate.cc:1151`](../../../v8/src/wasm/module-instantiate.cc#L1151)。`Build` 分两阶段：[`Build_Phase1 @ src/wasm/module-instantiate.cc:1193`](../../../v8/src/wasm/module-instantiate.cc#L1193) 在 `TrustedPointerPublishingScope` 保护下（失败则新造的 trusted 指针全部作废）依次做 [`WasmTrustedInstanceData::New @ src/wasm/wasm-objects.cc:1452`](../../../v8/src/wasm/wasm-objects.cc#L1452)（先分配所有会被实例字段引用的子对象，再 `Publish`，最后才造 `WasmInstanceObject` 并双向绑定）、处理导入内存与分配自有内存、untagged/tagged globals 缓冲、tag 表、table + dispatch table、导入处理、为 GC 类型建 map（`TypeCanonicalizer::PrepareForCanonicalTypeId`）、globals 初始化、data/element segment 写入；[`Build_Phase2 @ src/wasm/module-instantiate.cc:1496`](../../../v8/src/wasm/module-instantiate.cc#L1496) 在前者「已足够一致、可暴露给用户代码」之后做剩余工作，其中 [`ProcessExports @ src/wasm/module-instantiate.cc:2389`](../../../v8/src/wasm/module-instantiate.cc#L2389) 把导出对象造成一个 null-proto 的 dictionary-mode `JSObject`，函数导出经 [`WasmTrustedInstanceData::GetOrCreateFuncRef @ src/wasm/wasm-objects.h:829`](../../../v8/src/wasm/wasm-objects.h#L829) 造 `WasmFuncRef`/`WasmInternalFunction`。最后 [`ExecuteStartFunction @ src/wasm/module-instantiate.cc:1522`](../../../v8/src/wasm/module-instantiate.cc#L1522) 跑 start 段。

**关键锚点**：
- [`InstantiateToInstanceObject @ src/wasm/module-instantiate.cc:1102`](../../../v8/src/wasm/module-instantiate.cc#L1102)
- [`InstanceBuilder @ src/wasm/module-instantiate.cc:932`](../../../v8/src/wasm/module-instantiate.cc#L932)
- [`InstanceBuilder::Build @ src/wasm/module-instantiate.cc:1151`](../../../v8/src/wasm/module-instantiate.cc#L1151)
- [`InstanceBuilder::Build_Phase1 @ src/wasm/module-instantiate.cc:1193`](../../../v8/src/wasm/module-instantiate.cc#L1193)
- [`InstanceBuilder::Build_Phase2 @ src/wasm/module-instantiate.cc:1496`](../../../v8/src/wasm/module-instantiate.cc#L1496)
- [`InstanceBuilder::ProcessExports @ src/wasm/module-instantiate.cc:2389`](../../../v8/src/wasm/module-instantiate.cc#L2389)
- [`InstanceBuilder::ExecuteStartFunction @ src/wasm/module-instantiate.cc:1522`](../../../v8/src/wasm/module-instantiate.cc#L1522)
- [`WasmTrustedInstanceData::New @ src/wasm/wasm-objects.cc:1452`](../../../v8/src/wasm/wasm-objects.cc#L1452)
- [`WasmTrustedInstanceData::GetOrCreateFuncRef @ src/wasm/wasm-objects.h:829`](../../../v8/src/wasm/wasm-objects.h#L829)
- [`WasmInstanceObject @ src/wasm/wasm-objects.h:849`](../../../v8/src/wasm/wasm-objects.h#L849)
- [`WasmInstanceObject::trusted_data @ src/wasm/wasm-objects.h:853`](../../../v8/src/wasm/wasm-objects.h#L853)
- [`WasmTrustedInstanceData @ src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579)
- [`WasmTrustedInstanceData::memory0_start @ src/wasm/wasm-objects.h:625`](../../../v8/src/wasm/wasm-objects.h#L625)
- [`WasmTrustedInstanceData::jump_table_start @ src/wasm/wasm-objects.h:631`](../../../v8/src/wasm/wasm-objects.h#L631)
- [`WasmTrustedInstanceData::tiering_budget_array @ src/wasm/wasm-objects.h:633`](../../../v8/src/wasm/wasm-objects.h#L633)
- [`WasmTrustedInstanceData::feedback_vectors @ src/wasm/wasm-objects.h:623`](../../../v8/src/wasm/wasm-objects.h#L623)
- [`WasmTrustedInstanceData::kJumpTableStartOffset @ src/wasm/wasm-objects.h:678`](../../../v8/src/wasm/wasm-objects.h#L678)
- [`WasmTrustedInstanceData::kTieringBudgetArrayOffset @ src/wasm/wasm-objects.h:682`](../../../v8/src/wasm/wasm-objects.h#L682)
- [`WasmModuleObject @ src/wasm/wasm-objects.h:148`](../../../v8/src/wasm/wasm-objects.h#L148)
- [`WasmModuleObject::managed_native_module @ src/wasm/wasm-objects.h:203`](../../../v8/src/wasm/wasm-objects.h#L203)
- [`WasmInternalFunction @ src/wasm/wasm-objects.h:1461`](../../../v8/src/wasm/wasm-objects.h#L1461)
- [`WasmFuncRef @ src/wasm/wasm-objects.h:1532`](../../../v8/src/wasm/wasm-objects.h#L1532)
- [`WasmDispatchTable @ src/wasm/wasm-objects.h:960`](../../../v8/src/wasm/wasm-objects.h#L960)
- [`CppGCManaged @ src/objects/managed.h:133`](../../../v8/src/objects/managed.h#L133)
- [`TrustedManaged @ src/objects/managed.h:396`](../../../v8/src/objects/managed.h#L396)

**为什么这么设计**：这是 V8 sandbox 的直接产物。**哪些在 JS 堆、哪些在 trusted 空间**必须分清：

| 对象 | 所在空间 | 装什么 | 锚点 |
|---|---|---|---|
| `WasmModuleObject` | JS 堆（in-sandbox `JSObject`） | `module_object_` 级状态 + `CppGCManaged<NativeModule>` 受管指针 | [`src/wasm/wasm-objects.h:148`](../../../v8/src/wasm/wasm-objects.h#L148) |
| `WasmInstanceObject` | JS 堆（in-sandbox `JSObject`） | `trusted_data_`（`TrustedPointerMember`）、`module_object_`、`exports_object_` | [`src/wasm/wasm-objects.h:849`](../../../v8/src/wasm/wasm-objects.h#L849) |
| `WasmTrustedInstanceData` | trusted 空间（`ExposedTrustedObject`） | 全部安全关键裸指针：`memory0_start_`、`jump_table_start_`、`tiering_budget_array_`、`dispatch_table0_`、`dispatch_tables_`、`feedback_vectors` | [`src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579) |
| `WasmInternalFunction` / `WasmFuncRef` | trusted / JS 堆 | `call_target_`、`implicit_arg_`、`function_index_`、签名 | [`src/wasm/wasm-objects.h:1461`](../../../v8/src/wasm/wasm-objects.h#L1461) / `:1532` |
| `WasmStruct` / `WasmArray` / `WasmTypeInfo` | JS 堆（`WasmObject` → `JSReceiver`） | GC 数据本身；`WasmTypeInfo` 存 `canonical_type_` 与 supertypes | [`src/wasm/wasm-objects.h:1780`](../../../v8/src/wasm/wasm-objects.h#L1780) / `:1947` / `:1705` |
| `NativeModule` / `WasmCode` | **off-heap**（`WasmCodeAllocator` 的可执行内存） | 机器码、跳转表、reloc、safepoint 表、trap 表 | [`src/wasm/wasm-code-manager.h:660`](../../../v8/src/wasm/wasm-code-manager.h#L660) |

[`TrustedSpace @ src/heap/paged-spaces.h:470`](../../../v8/src/heap/paged-spaces.h#L470) 的注释一句话说清了理由："Essentially another old space that, when the sandbox is enabled, will be located outside of the sandbox. As such an attacker cannot corrupt objects located in this space and therefore these objects can be considered trusted." 分割的直接目的是：即便攻击者完全控制 in-sandbox JS 堆，也改不了线性内存基址与跳转表指针。

**常见误解**：以为 `WasmInstanceObject` 就是「wasm 实例」。它只是给 JS 看的薄壳，真正的实例状态在 `WasmTrustedInstanceData`；两者是双向绑定（`WasmTrustedInstanceData::New` 里先 `trusted_data->set_instance_object(*instance_object)` 再返回，见 [`src/wasm/wasm-objects.cc:1596`](../../../v8/src/wasm/wasm-objects.cc#L1596)）。第二个误解是以为 `memory0_start_` 可以直接从 JS 堆对象读到——它是 `WasmTrustedInstanceData` 上的 `uint8_t*` 裸指针，走 sandbox 的外部指针表间接访问，`WasmInstanceObject` 无法直接触达。第三个误解：`feedback_vectors` 在**主堆**（`FixedArray`，[`src/wasm/wasm-objects.h:623`](../../../v8/src/wasm/wasm-objects.h#L623)），不 in trusted 空间，所以 `TransitiveTypeFeedbackProcessor` 读它时要 `SBXCHECK` 边界。

---

### 3.7 阶段七：分层触发（热点 → Turboshaft）

**做什么**：热点信号来自 Liftoff 自己扣预算。[`LiftoffCompiler::TierupCheck @ src/wasm/baseline/liftoff-compiler.cc:1226`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1226) 在循环回边（[`BrImpl @ src/wasm/baseline/liftoff-compiler.cc:4095`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L4095)）、返回、尾调用三处插入检查；金额 = PC 距离 + [`kTierUpCostForCheck @ src/wasm/baseline/liftoff-compiler.cc:728`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L728)（20），返回/尾调用额外加 [`kTierUpCostForFunctionEntry @ src/wasm/baseline/liftoff-compiler.cc:729`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L729)（1000，为了让 WasmGC 那种小函数在少量调用后就升层），且单次检查不超过 `wasm_tiering_budget / 4`（[`src/wasm/baseline/liftoff-compiler.cc:1232-1233`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1232-L1233)）。x64 上这条检查就是三条指令：从 `WasmTrustedInstanceData::kTieringBudgetArrayOffset` 取数组基址、`subl [base + 4*func_index], budget`、`jns` 跳 OOL（[`src/wasm/baseline/x64/liftoff-assembler-x64-inl.h:390-407`](../../../v8/src/wasm/baseline/x64/liftoff-assembler-x64-inl.h#L390-L407)）。OOL 路径把 `ool->builtin = Builtin::kWasmTriggerTierUp`（[`src/wasm/baseline/liftoff-compiler.cc:876`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L876)），最终进 [`Runtime_WasmTriggerTierUp @ src/runtime/runtime-wasm.cc:611`](../../../v8/src/runtime/runtime-wasm.cc#L611)，它找到当前 wasm 帧、取 `func_index`，落 [`TriggerTierUp @ src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581)。

`TriggerTierUp` 做三件事：把该函数的预算重置回 `--wasm-tiering-budget`（默认 13,000,000，[`src/flags/flag-definitions.h:2068`](../../../v8/src/flags/flag-definitions.h#L2068)）、把 `tierup_priority` 加一、若 `--wasm-inlining` 则跑 [`TransitiveTypeFeedbackProcessor::Process @ src/wasm/module-compiler.cc:1402`](../../../v8/src/wasm/module-compiler.cc#L1402) 把堆上的 call-site 反馈转成 off-heap 的 `CallSiteFeedback`。然后**去重**：只有 `priority == 2` 或 `priority` 是 2 的幂时才真正 `AddNonblockingPriorityCompilationUnit`（判据在 [`src/wasm/module-compiler.cc:1607`](../../../v8/src/wasm/module-compiler.cc#L1607)，入队在 `:1618`）——避免一个真热函数被反复 enqueue。

**关键锚点**：
- [`LiftoffCompiler::TierupCheck @ src/wasm/baseline/liftoff-compiler.cc:1226`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1226)
- [`LiftoffCompiler::TierupCheckOnTailCall @ src/wasm/baseline/liftoff-compiler.cc:3711`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L3711)
- [`LiftoffCompiler::BrImpl @ src/wasm/baseline/liftoff-compiler.cc:4095`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L4095)
- [`LiftoffCompiler::Loop @ src/wasm/baseline/liftoff-compiler.cc:1914`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1914)（`!dynamic_tiering()` 时发 StackCheck）
- [`LiftoffCompiler::dynamic_tiering @ src/wasm/baseline/liftoff-compiler.cc:1302`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1302)
- [`kTierUpCostForCheck @ src/wasm/baseline/liftoff-compiler.cc:728`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L728)
- [`kTierUpCostForFunctionEntry @ src/wasm/baseline/liftoff-compiler.cc:729`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L729)
- [`LiftoffAssembler::CheckTierUp (x64) @ src/wasm/baseline/x64/liftoff-assembler-x64-inl.h:390`](../../../v8/src/wasm/baseline/x64/liftoff-assembler-x64-inl.h#L390)
- [`Builtin::kWasmTriggerTierUp @ src/wasm/baseline/liftoff-compiler.cc:876`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L876)
- [`Runtime_WasmTriggerTierUp @ src/runtime/runtime-wasm.cc:611`](../../../v8/src/runtime/runtime-wasm.cc#L611)
- [`TriggerTierUp @ src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581)
- [`TransitiveTypeFeedbackProcessor::Process @ src/wasm/module-compiler.cc:1402`](../../../v8/src/wasm/module-compiler.cc#L1402)
- [`TransitiveTypeFeedbackProcessor::ProcessAll @ src/wasm/module-compiler.cc:1413`](../../../v8/src/wasm/module-compiler.cc#L1413)
- [`InliningTree @ src/wasm/inlining-tree.h:36`](../../../v8/src/wasm/inlining-tree.h#L36)
- [`InliningTree::FullyExpand @ src/wasm/inlining-tree.h:199`](../../../v8/src/wasm/inlining-tree.h#L199)
- [`InliningTree::kMaxInlinedCount @ src/wasm/inlining-tree.h:90`](../../../v8/src/wasm/inlining-tree.h#L90)（60）
- [`InliningTree::kMaxInliningNestingDepth @ src/wasm/inlining-tree.h:97`](../../../v8/src/wasm/inlining-tree.h#L97)（7）
- [`FeedbackConstants::kHeaderSlots @ src/wasm/wasm-objects.h:573`](../../../v8/src/wasm/wasm-objects.h#L573)（1）
- [`FeedbackConstants::kSlotsPerInstruction @ src/wasm/wasm-objects.h:574`](../../../v8/src/wasm/wasm-objects.h#L574)（2）
- [`kMaxPolymorphism @ src/wasm/wasm-constants.h:247`](../../../v8/src/wasm/wasm-constants.h#L247)（4）
- [`wasm_tiering_budget @ src/flags/flag-definitions.h:2068`](../../../v8/src/flags/flag-definitions.h#L2068)
- [`wasm_tier_up_filter @ src/flags/flag-definitions.h:2091`](../../../v8/src/flags/flag-definitions.h#L2091)
- [`wasm_eager_tier_up_function @ src/flags/flag-definitions.h:2092`](../../../v8/src/flags/flag-definitions.h#L2092)
- [`TierUpAllFunctions @ src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918)（唯一调用者在 [`src/wasm/c-api.cc:1333`](../../../v8/src/wasm/c-api.cc#L1333)，序列化前强制提层，**与 GC 无关**）
- [`CompilationStateImpl::TierUpAllFunctions @ src/wasm/module-compiler.cc:4536`](../../../v8/src/wasm/module-compiler.cc#L4536)

**为什么这么设计**：用「执行过的机器码字节数」近似「执行时间」，是 Liftoff 单遍结构下的必然选择——它没有 CFG、没有计数的插桩点，只有 PC 这一段距离是免费可得的。`docs/wasm/liftoff.md` 记了一条被否决的方案：给前向跳转也记一个固定值因为目标距离未知，「tried and rejected because it made no difference」。`kTierUpCostForFunctionEntry = 1000` 的注释解释了为什么返回也要扣：WasmGC 里大量小函数被频繁调用，如果只在回边扣，它们永远升不了层。

**常见误解**：以为 wasm 有 Liftoff→Turboshaft 的**循环 OSR**。没有。[`LiftoffCompiler::Loop @ src/wasm/baseline/liftoff-compiler.cc:1914`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1914) 在 `dynamic_tiering()` 为真时**什么都不发**（预算检查已覆盖），只有在 `!dynamic_tiering()` 时才发 `StackCheck`；tier-up 是「编完了下次调用才进」，当前正在跑的循环不会被中途换掉。[`WasmOnStackReplace @ src/wasm/wasm-builtin-list.h:122`](../../../v8/src/wasm/wasm-builtin-list.h#L122) 确实存在，但它是 **debug** 路径的 OSR（切换不同 `for_debugging` 变体的代码），依赖 x64 帧里的 [`kOSRTargetOffset @ src/wasm/wasm-constants.h:268`](../../../v8/src/wasm/wasm-constants.h#L268) 槽位（[`src/wasm/wasm-debug.cc:887`](../../../v8/src/wasm/wasm-debug.cc#L887)），与 `--wasm-dynamic-tiering` 的热升级是两件事。第二个误解：`TriggerTierUp` 会被每次预算耗尽调用，但它**大部分时候什么都不做**（只重置预算 + 加 priority），真正的 enqueue 有那个 2 的幂去重。

---

### 3.8 阶段八：wasm 与 JS 的共用基础设施（至少 4 处）

这一节回答的是一类常被含糊带过的问题：wasm 有自己的一整套编译器前端，那它和 JS 到底共享什么？以下 6 处是代码上可指认的。

**(1) 后端：同一个 `InstructionSelector`、同一个 `RegisterAllocator`、同一个 `CodeGenerator`。**
wasm 的 Turboshaft 图不是走另一套后端，而是塞进和 JS 完全相同的 [`turboshaft::Pipeline @ src/compiler/turboshaft/pipelines.h:64`](../../../v8/src/compiler/turboshaft/pipelines.h#L64)。[`Pipeline::SelectInstructions @ src/compiler/turboshaft/pipelines.h:346`](../../../v8/src/compiler/turboshaft/pipelines.h#L346) 内部调 [`InstructionSelectionPhase @ src/compiler/turboshaft/instruction-selection-phase.h:128`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.h#L128)，后者在 [`src/compiler/turboshaft/instruction-selection-phase.cc:376`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L376) 调 `InstructionSelector::ForTurboshaft`（工厂在 [`src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434)，类在 `:403`）；[`Pipeline::AllocateRegisters @ src/compiler/turboshaft/pipelines.h:396`](../../../v8/src/compiler/turboshaft/pipelines.h#L396) 内部跑 `MeetRegisterConstraintsPhase/ResolvePhisPhase/BuildLiveRangesPhase/AllocateGeneralRegistersPhase<LinearScanAllocator>...`（[`src/compiler/turboshaft/pipelines.cc:60-79`](../../../v8/src/compiler/turboshaft/pipelines.cc#L60-L79)）；[`Pipeline::AssembleCode @ src/compiler/turboshaft/pipelines.h:470`](../../../v8/src/compiler/turboshaft/pipelines.h#L470) 内部是 [`AssembleCodePhase @ src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203)，它只调 `code_generator->AssembleCode()`（[`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)）。**JS 与 wasm 走的是同一个 [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)**——[`src/compiler/pipeline.cc:828`](../../../v8/src/compiler/pipeline.cc#L828)（JS 的 Turboshaft 路径）、`:1794`（builtin 的）、`:2860`（wasm wrapper 的）、`:3114`（wasm 函数的）四个调用点，函数体一模一样。

- [`InstructionSelector @ src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403)
- [`InstructionSelector::ForTurboshaft @ src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434)
- [`InstructionSelector::ForTurboshaft @ src/compiler/backend/instruction-selector.cc:4586`](../../../v8/src/compiler/backend/instruction-selector.cc#L4586)（定义）
- [`RegisterAllocator @ src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349)
- [`RegisterAllocator::LinearScanAllocator @ src/compiler/backend/register-allocator.h:1428`](../../../v8/src/compiler/backend/register-allocator.h#L1428)
- [`AllocateGeneralRegistersPhase @ src/compiler/turboshaft/register-allocation-phase.h:64`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L64)
- [`CodeGenerator::AssembleCode @ src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232)
- [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)

**(2) 寄存器分配：Liftoff 是唯一的例外，它的 `CacheState` 是自研的，但它操作的物理寄存器集合与 JS 的 `RegisterConfiguration` 共享同一套 x64 约束。**
Liftoff 不跑 `RegisterAllocator`（它是单遍的，没有活跃性分析可跑），但它必须满足两个跨组件不变量：`WasmDebugBreakFrameConstants::kPushedGpRegs` 必须等于 `kLiftoffAssemblerGpCacheRegs`（x64 上都是 `{rax, rcx, rdx, rbx, rsi, rdi, r8, r9, r12, r15}`，比对 [`src/execution/x64/frame-constants-x64.h:118`](../../../v8/src/execution/x64/frame-constants-x64.h#L118) 与 [`src/wasm/baseline/liftoff-assembler-defs.h:36`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L36)），`unittests` 里有 `static_assert` 兜底；并且 `--wasm-deopt` 下 Liftoff 的 FP/SIMD cache 寄存器必须能在 `RegisterConfiguration::Default()` 里分配到，否则 deoptimizer 无法物化寄存器状态。也就是说：**分配算法不同，分配的寄存器集合必须同源**。

- [`kLiftoffAssemblerGpCacheRegs (x64) @ src/wasm/baseline/liftoff-assembler-defs.h:36`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L36)
- [`kLiftoffAssemblerFpCacheRegs (x64) @ src/wasm/baseline/liftoff-assembler-defs.h:41`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L41)
- [`WasmDebugBreakFrameConstants @ src/execution/x64/frame-constants-x64.h:116`](../../../v8/src/execution/x64/frame-constants-x64.h#L116)
- [`LiftoffAssembler::CacheState @ src/wasm/baseline/liftoff-assembler.h:127`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L127)

**(3) 代码空间与写保护：同一套 `RwxMemoryWriteScope`，同一套 `CodeRange`（iOS 上直接借）。**
[`CodeSpaceWriteScope @ src/wasm/code-space-access.h:43`](../../../v8/src/wasm/code-space-access.h#L43) 只持有一个 [`RwxMemoryWriteScope @ src/common/code-memory-access.h:91`](../../../v8/src/common/code-memory-access.h#L91)；而 `RwxMemoryWriteScope` 的其它使用者包括 [`src/heap/memory-allocator.cc:458`](../../../v8/src/heap/memory-allocator.cc#L458)（初始化 MemoryChunk）与 [`src/heap/mutable-page.cc:255`](../../../v8/src/heap/mutable-page.cc#L255)（改可执行内存页标志）——JS 侧同一套机制。iOS 上更直接：[`src/wasm/wasm-code-manager.cc:2211`](../../../v8/src/wasm/wasm-code-manager.cc#L2211) 会从 `isolate_group->GetCodeRange()` 拿 JS 的 [`CodeRange @ src/heap/code-range.h:112`](../../../v8/src/heap/code-range.h#L112) 的 page allocator，因为 `MAP_JIT` 每进程只能用一次。

- [`CodeSpaceWriteScope @ src/wasm/code-space-access.h:43`](../../../v8/src/wasm/code-space-access.h#L43)
- [`RwxMemoryWriteScope @ src/common/code-memory-access.h:91`](../../../v8/src/common/code-memory-access.h#L91)
- [`CodeRange @ src/heap/code-range.h:112`](../../../v8/src/heap/code-range.h#L112)
- [`GetCodeRange @ src/wasm/wasm-code-manager.cc:2211`](../../../v8/src/wasm/wasm-code-manager.cc#L2211)

**(4) GC 的 trusted 空间：wasm 的实例状态与 JS 的 `Code`/`BytecodeArray` 住在同一个 `TrustedSpace`。**
[`WasmTrustedInstanceData @ src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579) 继承 `ExposedTrustedObject`，与 JS 侧的 [`BytecodeArray @ src/objects/bytecode-array.h:26`](../../../v8/src/objects/bytecode-array.h#L26)、[`Code @ src/objects/code.h:71`](../../../v8/src/objects/code.h#L71)、`SharedFunctionInfo` 的 `UncompiledData`/`InterpreterData`、`DebugInfo`、`RegExpData` 是同一族。物理上都在 [`TrustedSpace @ src/heap/paged-spaces.h:470`](../../../v8/src/heap/paged-spaces.h#L470)（`Heap::SetUp` 里 `space_[TRUSTED_SPACE] = std::make_unique<TrustedSpace>(this)`，[`src/heap/heap.cc:5533`](../../../v8/src/heap/heap.cc#L5533)）。同一个空间、同一套指针压缩/沙箱规则、同一个 GC（标记-压缩，且 `WasmTrustedInstanceData` 要求 `kDoubleAligned` 以免热字段跨 cache line）。

- [`WasmTrustedInstanceData @ src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579)
- [`TrustedSpace @ src/heap/paged-spaces.h:470`](../../../v8/src/heap/paged-spaces.h#L470)
- [`TrustedManaged @ src/objects/managed.h:396`](../../../v8/src/objects/managed.h#L396)
- [`CppGCManaged @ src/objects/managed.h:133`](../../../v8/src/objects/managed.h#L133)

**(5) trap handler：wasm 独占的硬件陷阱机制，但挂在 JS 侧共享的 sandbox/read-only 基础设施上。**
`src/trap-handler/` 是 wasm 专属（[`RegisterHandlerData @ src/trap-handler/handler-outside.cc:132`](../../../v8/src/trap-handler/handler-outside.cc#L132) 注册每条受保护指令的偏移，[`TryHandleSignal @ src/trap-handler/handler-inside-posix.cc:119`](../../../v8/src/trap-handler/handler-inside-posix.cc#L119) 在信号处理器里核对 `rip`），但它依赖三处 JS 侧的基础设施：[`RegisterV8Sandbox @ src/trap-handler/handler-outside.cc:237`](../../../v8/src/trap-handler/handler-outside.cc#L237)（sandbox 边界，调用点在 [`src/sandbox/sandbox.cc:418`](../../../v8/src/sandbox/sandbox.cc#L418)）、[`RegisterCoveredMemory @ src/trap-handler/handler-outside.cc:285`](../../../v8/src/trap-handler/handler-outside.cc#L285)（wasm 内存的 guard region，调用点在 [`src/objects/backing-store.cc:481`](../../../v8/src/objects/backing-store.cc#L481)）、以及 `WasmNull` 的 64KB 不可访问载荷页（[`src/heap/read-only-heap.cc:214`](../../../v8/src/heap/read-only-heap.cc#L214)，与 JS 的 read-only heap / static roots 同源）。落地方式也共享：[`SetLandingPad @ src/trap-handler/handler-outside.cc:396`](../../../v8/src/trap-handler/handler-outside.cc#L396) 的目标是 `Builtin::kWasmTrapHandlerLandingPad`，在 `Isolate` 构造函数里注册（[`i::trap_handler::SetLandingPad @ src/execution/isolate.cc:4859`](../../../v8/src/execution/isolate.cc#L4859)，该行位于 [`Isolate::Isolate @ src/execution/isolate.cc:4797`](../../../v8/src/execution/isolate.cc#L4797) 的函数体内、`CheckIsolateLayout` 之前）。指令选择器在 x64 上会为 `kCallWasmRuntimeStub` 额外补一条冗余 load 让 trap handler 有机会处理（[`src/compiler/backend/x64/code-generator-x64.cc:771`](../../../v8/src/compiler/backend/x64/code-generator-x64.cc#L771)）。

- [`RegisterHandlerData @ src/trap-handler/handler-outside.cc:132`](../../../v8/src/trap-handler/handler-outside.cc#L132)
- [`TryHandleSignal @ src/trap-handler/handler-inside-posix.cc:119`](../../../v8/src/trap-handler/handler-inside-posix.cc#L119)
- [`RegisterV8Sandbox @ src/sandbox/sandbox.cc:418`](../../../v8/src/sandbox/sandbox.cc#L418)
- [`RegisterCoveredMemory @ src/objects/backing-store.cc:481`](../../../v8/src/objects/backing-store.cc#L481)
- [`i::trap_handler::SetLandingPad @ src/execution/isolate.cc:4859`](../../../v8/src/execution/isolate.cc#L4859)
- [`WasmCode::RegisterTrapHandlerData @ src/wasm/wasm-code-manager.cc:238`](../../../v8/src/wasm/wasm-code-manager.cc#L238)
- [`WasmNull @ src/wasm/wasm-objects.h:2182`](../../../v8/src/wasm/wasm-objects.h#L2182)
- [`BackingStore::GetWasmReservationSize @ src/objects/backing-store.cc:75`](../../../v8/src/objects/backing-store.cc#L75)
- [`kFullGuardSize32 @ src/objects/backing-store.cc:39`](../../../v8/src/objects/backing-store.cc#L39)

**(6) safepoint 表与 `Assembler`/`MacroAssembler`：Liftoff 与 TurboFan 用同一个 `SafepointTableBuilder`，发射器是同一套 `MacroAssembler`。**
Liftoff 的 [`LiftoffAssembler @ src/wasm/baseline/liftoff-assembler.h:100`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L100) 继承 [`MacroAssembler @ src/codegen/x64/macro-assembler-x64.h:69`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69)，与 JS 的代码生成器是同一个发射器类。safepoint 表也是同一个 [`SafepointTableBuilder @ src/codegen/safepoint-table.h:269`](../../../v8/src/codegen/safepoint-table.h#L269)：Liftoff 用它（[`src/wasm/baseline/liftoff-compiler.cc:928`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L928) 传 `LazyDeoptSupport::kNo`，`:1532`/`:11569` 建实际条目），`CodeGenerator` 也用它（[`src/compiler/backend/code-generator.h:456`](../../../v8/src/compiler/backend/code-generator.h#L456) 的 `SafepointTableBuilder safepoints_` 成员）。trap 指令表同理：`CodeGenerator` 的 `trapping_instructions_`（[`src/compiler/backend/code-generator.h:505`](../../../v8/src/compiler/backend/code-generator.h#L505)）与 Liftoff 的 `GetTrappingInstructionsData()` 产出的 `WasmCompilationResult::trapping_instructions_data` 是同一个结构，最终都进 `WasmCode::RegisterTrapHandlerData`。

- [`LiftoffAssembler @ src/wasm/baseline/liftoff-assembler.h:100`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L100)
- [`MacroAssembler @ src/codegen/x64/macro-assembler-x64.h:69`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69)
- [`SafepointTableBuilder @ src/codegen/safepoint-table.h:269`](../../../v8/src/codegen/safepoint-table.h#L269)
- [`SafepointTableBuilder @ src/wasm/baseline/liftoff-compiler.cc:928`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L928)
- [`SafepointTableBuilder @ src/compiler/backend/code-generator.h:456`](../../../v8/src/compiler/backend/code-generator.h#L456)
- [`trapping_instructions_ @ src/compiler/backend/code-generator.h:505`](../../../v8/src/compiler/backend/code-generator.h#L505)

**这一节的常见误解**：把「共用后端」理解成「共用编译器」。实际分层是：**前端完全不共用**（wasm 用自己的 `WasmFullDecoder` + 两个 `*Interface`，JS 用字节码 + `JSGraph`/`MaglevGraph`）；**中端不共用**（wasm 的 phase 序列是 wasm 专属的 `Wasm*Phase`，JS 的是 `OptimizeTurboshaftGraph` 那套）；**后端与基础设施完全共用**（指令选择、寄存器分配、发射、safepoint、写保护、trusted 空间、trap 落地）。这也是为什么契约里 `H-BACKEND-TO-WASM` 的 `to` 定在 `WasmCompilationUnit::ExecuteCompilation`——它是「wasm 从自己的调度进入共用后端」的分界点。

---

### 3.9 双层编译图（wasm 字节码 → Liftoff 机器码 →(热点)→ Turboshaft 机器码）

```
                        ┌──────────────────────────────────────────────┐
                        │  wasm wire bytes（module->functions[i].code） │
                        │  由 DecodeWasmModule @ module-decoder.cc:78   │
                        │  切出，由 ValidateFunctions @ :556 校验       │
                        └───────────────────┬──────────────────────────┘
                                            │  同一份 wire bytes
                    ┌───────────────────────┴────────────────────────┐
                    │                    （无中间表示缓存）           │
                    ▼                                                ▼
   ┌────────────────────────────────┐              ┌────────────────────────────────────┐
   │ TIER 1：Liftoff                 │              │ TIER 2：Turboshaft                  │
   │ 入口 ExecuteLiftoffCompilation  │              │ 入口 Pipeline::GenerateWasmCode     │
   │   @ liftoff-compiler.cc:11733   │              │   @ pipeline.cc:2902                │
   ├────────────────────────────────┤              ├────────────────────────────────────┤
   │ 输入：CompilationEnv            │              │ 输入：CompilationEnv +              │
   │   + FunctionBody（sig+offset）  │              │   WasmCompilationData（含 assumptions│
   │   + LiftoffOptions              │              │   / validate_callees / func_index） │
   │   + 可选 LiftoffCompilationCtx  │              │ 建图：BuildTSGraph                  │
   │ 解码器：WasmFullDecoder<         │              │   @ turboshaft-graph-interface.cc:9661│
   │   Decoder::NoValidationTag,     │              │ 解码器：WasmFullDecoder<             │
   │   LiftoffCompiler>              │              │   TurboshaftGraphBuildingInterface:: │
   │   @ liftoff-compiler.cc:11789   │              │   ValidationTag, ...> @ :9671        │
   │ 寄存器分配：CacheState（ad-hoc） │              │ 寄存器分配：RegisterAllocator        │
   │   @ liftoff-assembler.h:127     │              │   (LinearScan) @ register-allocator.h│
   │ 汇合：MergeIntoNewState         │              │ 汇合：Turboshaft Block + Phi         │
   │   @ liftoff-assembler.h:576     │              │ 中端：WasmGCOptimizePhase /          │
   │ 中端：无（单遍直发）             │              │   WasmLoweringPhase / WasmOptimize   │
   │                                │              │   Phase / WasmDeadCodeElimination    │
   │ 发射：LiftoffAssembler           │              │ 发射：GenerateCodeFromTurboshaftGraph│
   │   (extends MacroAssembler)      │              │   @ pipeline.cc:478 → AssembleCodePhase│
   ├────────────────────────────────┤              ├────────────────────────────────────┤
   │ 输出：WasmCompilationResult      │              │ 输出：WasmCompilationResult          │
   │   .result_tier = kLiftoff       │              │   .result_tier = kTurbofan           │
   │   .code_desc / .frame_slot_count│              │   （同上字段 + .deopt_data /         │
   │   /.trapping_instructions_data  │              │    .effect_handlers）                │
   │   .for_debugging                │              │                                      │
   │   .liftoff_frame_descriptions   │              │                                      │
   └───────────────┬────────────────┘              └────────────────┬───────────────────┘
                   │                                                │
                   │  NativeModule::AddCompiledCode @ wasm-code-manager.cc:2723
                   │  NativeModule::PublishCode     @ wasm-code-manager.cc:1424
                   │  PatchJumpTablesLocked         @ wasm-code-manager.cc:1821
                   ▼                                                ▼
        ┌──────────────────────────────────────────────────────────────────┐
        │  跳转表槽位 → 该函数当前层的机器码入口                            │
        │  （懒编译期槽位指向 Builtin::kWasmCompileLazy @ :1256）           │
        │  代码指针表 entry（WasmCodePointerTable @ :62）同步更新            │
        └──────────────────────────────┬───────────────────────────────────┘
                                       │
        ┌──────────────────────────────┴───────────────────────────────────┐
        │  触发符号（谁把 TIER 1 换成 TIER 2）                              │
        │                                                                  │
        │  LiftoffCompiler::TierupCheck  @ liftoff-compiler.cc:1226         │
        │    ├─ 插点 1：BrImpl（循环回边）      @ :4095                     │
        │    ├─ 插点 2：ReturnImpl（返回）      @ :3728（检查在 :3743）    │
        │    └─ 插点 3：TierupCheckOnTailCall   @ :3711                     │
        │  扣减：LiftoffAssembler::CheckTierUp (x64)                        │
        │         @ x64/liftoff-assembler-x64-inl.h:390                     │
        │        subl [tiering_budget_array + 4*fidx], budget; jns OOL      │
        │  金额：PC 距离 + kTierUpCostForCheck(20)                          │
        │        返回/尾调用再加 kTierUpCostForFunctionEntry(1000)          │
        │        @ liftoff-compiler.cc:728 / :729                           │
        │  OOL：ool->builtin = Builtin::kWasmTriggerTierUp @ :876           │
        │   → Runtime_WasmTriggerTierUp @ runtime-wasm.cc:611               │
        │   → TriggerTierUp @ module-compiler.cc:1581                       │
        │        ├─ 重置预算 = --wasm-tiering-budget (默认 13,000,000)      │
        │        ├─ tierup_priority++                                       │
        │        ├─ TransitiveTypeFeedbackProcessor::Process @ :1402        │
        │        └─ AddNonblockingPriorityCompilationUnit @ :1618           │
        │             （去重：仅 priority==2 或 2 的幂）                     │
        │   → 后台 ExecuteCompilationUnits @ :1953 → tier=kTurbofan         │
        └──────────────────────────────────────────────────────────────────┘
```

三个必须记住的图外事实：
1. **两层的输入相同但视图不同**：都从 `WireBytesStorage::GetCode(func->code)` 取那段字节（[`src/wasm/function-compiler.cc:34`](../../../v8/src/wasm/function-compiler.cc#L34)），但 Liftoff 用 `NoValidationTag`（信任已校验）与 `kUsesPoppedArgs=false`，Turboshaft 用 `ValidationTag` 与 `kUsesPoppedArgs=true`。
2. **没有中间字节码**：没有「wasm 字节码 → 某种 IR → 机器码」的三段式；没有 IR 缓存，两层各自从 wire bytes 重新解码一遍。
3. **tier-up 不是替换，是加一层**：Liftoff 代码不会被删除（除非内存压力/调试/代码 GC），跳转表槽位改指 Turboshaft 后，已在栈上的 Liftoff 帧继续跑 Liftoff，新调用才进 Turboshaft。

---

### 3.10 默认关闭 / 需显式开启的 wasm 特性与 flag

`src/wasm/wasm-features.h` 的结构决定了一切：[`FOREACH_WASM_NON_FLAG_FEATURE @ src/wasm/wasm-features.h:23`](../../../v8/src/wasm/wasm-features.h#L23) 列的是**永远开启、无 flag** 的 21 个特性（`shared_memory`/`reftypes`/`simd`/`threads`/`return_call`/`extended_const`/`relaxed_simd`/`gc`/`imported_strings`/`typed_funcref`/`multi_memory`/`multi_value`/`memory64`/`bulk_memory`/`mutable_globals`/`non_trapping_float_to_int`/`sign_extension_ops`/`jspi`/`exnref`/`branch_hinting`/`gc_allocation`，见 [`src/wasm/wasm-features.h:25-44`](../../../v8/src/wasm/wasm-features.h#L25-L44)）；`FOREACH_WASM_FEATURE_FLAG @ :47` 才是有 flag 的那批，由 `src/flags/feature-flags.h` 的四个宏段展开。

**(A) 默认关闭、需开 flag（且大多还需 build flag 或 `--wasm-staging`/`--experimental-fuzzing`）**

| 特性 / flag | 默认 | 开法 | 锚点 |
|---|---|---|---|
| `wasmfx`（core stack switching） | false（experimental 段） | `DEFINE_EXPERIMENTAL_FEATURE` → 需 `--experimental` 语义 | [`src/flags/feature-flags.h:104`](../../../v8/src/flags/feature-flags.h#L104) |
| `shared`（shared-everything threads） | false（experimental） | 同上 | [`src/flags/feature-flags.h:89`](../../../v8/src/flags/feature-flags.h#L89) |
| `fp16` | false（experimental） | 同上 | [`src/flags/feature-flags.h:94`](../../../v8/src/flags/feature-flags.h#L94) |
| `memory_control` | false（experimental） | 同上 | [`src/flags/feature-flags.h:99`](../../../v8/src/flags/feature-flags.h#L99) |
| `compilation_hints` | false（experimental） | 同上 | [`src/flags/feature-flags.h:109`](../../../v8/src/flags/feature-flags.h#L109) |
| `growable_stacks` | false（experimental） | 同上 | [`src/flags/feature-flags.h:112`](../../../v8/src/flags/feature-flags.h#L112) |
| `instruction_tracing` | false（experimental） | 同上 | [`src/flags/feature-flags.h:84`](../../../v8/src/flags/feature-flags.h#L84) |
| `stringref` | false（pre-staged） | `--experimental-fuzzing` 才有覆盖 | [`src/flags/feature-flags.h:126`](../../../v8/src/flags/feature-flags.h#L126) |
| `imported_strings_utf8` | false（pre-staged） | 同上 | [`src/flags/feature-flags.h:131`](../../../v8/src/flags/feature-flags.h#L131) |
| `acquire_release` | false（pre-staged） | 同上 | [`src/flags/feature-flags.h:137`](../../../v8/src/flags/feature-flags.h#L137) |
| `compact_imports` | false（pre-staged） | 同上 | [`src/flags/feature-flags.h:142`](../../../v8/src/flags/feature-flags.h#L142) |
| `custom_descriptors` | false（staged） | `wasm_staging` | [`src/flags/feature-flags.h:182`](../../../v8/src/flags/feature-flags.h#L182) |
| `wide_arithmetic` | false（staged） | `wasm_staging` | [`src/flags/feature-flags.h:194`](../../../v8/src/flags/feature-flags.h#L194) |
| `wasm_revectorize` | 仅当 V8_ENABLE_WASM_SIMD256_REVEC 存在才定义 | 改 build arg（见下一行） | [`wasm_revectorize @ src/flags/feature-flags.h:187`](../../../v8/src/flags/feature-flags.h#L187) |
| `v8_enable_wasm_simd256_revec` | build flag 默认 **false** → 上面那行 flag 连定义都不存在 | 改 gni/v8.gni | [`v8_enable_wasm_simd256_revec @ gni/v8.gni:175`](../../../v8/gni/v8.gni#L175) |
| `wasm_random_rescheduling` | false（experimental） | `DEFINE_EXPERIMENTAL_FEATURE` | [`src/flags/flag-definitions.h:2266`](../../../v8/src/flags/flag-definitions.h#L2266) |
| `wasm_assert_types` | false（experimental） | 同上（`DEFINE_EXPERIMENTAL_FEATURE` 跨两行） | [`wasm_assert_types @ src/flags/flag-definitions.h:2163`](../../../v8/src/flags/flag-definitions.h#L2163) |
| `wasm_merged_descriptors` | false（experimental） | 同上 | [`src/flags/flag-definitions.h:2199`](../../../v8/src/flags/flag-definitions.h#L2199) |
| `wasm_deopt`（**注意：x64 默认 true**） | **true**（x64/arm64 等），仅 PPC64/S390X/MIPS64-BE 是 experimental | — | [`src/flags/flag-definitions.h:2171`](../../../v8/src/flags/flag-definitions.h#L2171) |
| `wasm_jitless`（DrumBrake 解释器） | 未开 V8_ENABLE_DRUMBRAKE 时是 DEFINE_BOOL_READONLY(false) | 需打开下面的 build flag | [`wasm_jitless @ src/flags/flag-definitions.h:2425`](../../../v8/src/flags/flag-definitions.h#L2425) |
| `v8_enable_drumbrake` | build flag 默认 **false**（仅 tvOS 强制 true） | 改 gni/v8.gni | [`v8_enable_drumbrake @ gni/v8.gni:119`](../../../v8/gni/v8.gni#L119) |
| `wasm_simd_opt` / `future_wasm_simd_opt` / `wasm_deinterleave_loads` | 仅在 ARM64 上是可写 bool（默认 true）；非 ARM64 是 `DEFINE_BOOL_READONLY` 强制 false | — | [`src/flags/flag-definitions.h:1762`](../../../v8/src/flags/flag-definitions.h#L1762) |

**(B) 默认开启、但受 build flag 或其它 flag 制约**

| flag | 默认 | 制约 | 锚点 |
|---|---|---|---|
| `liftoff` | true | — | [`src/flags/flag-definitions.h:2111`](../../../v8/src/flags/flag-definitions.h#L2111) |
| `wasm_tier_up` | `V8_ENABLE_TURBOFAN_BOOL`（有 TurboFan 即 true） | `--liftoff-only` 会 `NEG_IMPLICATION` 掉 | [`src/flags/flag-definitions.h:2061`](../../../v8/src/flags/flag-definitions.h#L2061) |
| `wasm_dynamic_tiering` | 同上 | 同上 | [`src/flags/flag-definitions.h:2064`](../../../v8/src/flags/flag-definitions.h#L2064) |
| `wasm_opt` | true | `DEFINE_DEBUG_BOOL`：非 DEBUG 构建是 `DEFINE_BOOL_READONLY` | [`src/flags/flag-definitions.h:2203`](../../../v8/src/flags/flag-definitions.h#L2203) |
| `wasm_inlining` | true | — | [`src/flags/flag-definitions.h:2236`](../../../v8/src/flags/flag-definitions.h#L2236) |
| `wasm_lazy_compilation` | true | `--jitless` 会关掉它 | [`src/flags/flag-definitions.h:2278`](../../../v8/src/flags/flag-definitions.h#L2278) |
| `wasm_code_gc` | true | — | [`src/flags/flag-definitions.h:2283`](../../../v8/src/flags/flag-definitions.h#L2283) |
| `flush_liftoff_code` | true | — | [`src/flags/flag-definitions.h:2292`](../../../v8/src/flags/flag-definitions.h#L2292) |
| `wasm_loop_peeling` | true | — | [`src/flags/flag-definitions.h:2268`](../../../v8/src/flags/flag-definitions.h#L2268) |
| `wasm_loop_unrolling` | true | — | [`src/flags/flag-definitions.h:2263`](../../../v8/src/flags/flag-definitions.h#L2263) |
| `wasm_memory64_trap_handling` | 仅 arm64/x64/riscv64/loong64 上 true | 其它架构 `DEFINE_BOOL_READONLY(false)` | [`src/flags/flag-definitions.h:2339`](../../../v8/src/flags/flag-definitions.h#L2339) |
| `wasm_bounds_checks` | true | — | [`src/flags/flag-definitions.h:2205`](../../../v8/src/flags/flag-definitions.h#L2205) |
| `wasm_code_coverage` | **false** | 开着会连带 `wasm_opt`、并关掉 `wasm_inlining` | [`src/flags/flag-definitions.h:2444`](../../../v8/src/flags/flag-definitions.h#L2444) |
| `wasm_staging` | **false** | staged 段的 wasm 特性全由它 `WEAK_IMPLICATION` 打开 | [`src/flags/flag-definitions.h:1941`](../../../v8/src/flags/flag-definitions.h#L1941) / `:1992` |

**(C) 本树的 `ExecutionTier` 实际只有三档可达**：`kNone` / `kLiftoff` / `kTurbofan`。`kInterpreter` 只在 `V8_ENABLE_DRUMBRAKE` 下存在（[`src/wasm/wasm-tier.h:21`](../../../v8/src/wasm/wasm-tier.h#L21) 的 `#if V8_ENABLE_DRUMBRAKE`），而 `v8_enable_drumbrake` 默认 **false**（[`gni/v8.gni:119`](../../../v8/gni/v8.gni#L119)），所以默认构建下 `src/wasm/interpreter/wasm-interpreter.cc`（13738 行）整体不参与编译。

---

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `DecodeWasmModule` | [`src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) | 本文入口：带 Isolate 的解码重载 |
| 2 | `ValidateFunctions` | [`src/wasm/module-decoder.cc:556`](../../../v8/src/wasm/module-decoder.cc#L556) | 模块级函数体校验（sync 路径） |
| 3 | `ModuleDecoderImpl` | [`src/wasm/module-decoder-impl.h:308`](../../../v8/src/wasm/module-decoder-impl.h#L308) | 解码器主体 |
| 4 | `ModuleDecoderImpl::DecodeModule` | [`src/wasm/module-decoder-impl.h:2257`](../../../v8/src/wasm/module-decoder-impl.h#L2257) | section 循环 + 可选校验 |
| 5 | `WasmSectionIterator` | [`src/wasm/module-decoder-impl.h:163`](../../../v8/src/wasm/module-decoder-impl.h#L163) | section 迭代器 |
| 6 | `DecodeSection` | [`src/wasm/module-decoder-impl.h:415`](../../../v8/src/wasm/module-decoder-impl.h#L415) | 按 section code 分派 |
| 7 | `DecodeCodeSection` | [`src/wasm/module-decoder-impl.h:1530`](../../../v8/src/wasm/module-decoder-impl.h#L1530) | code section 解码 |
| 8 | `ModuleDecoderImpl::FinishDecoding` | [`src/wasm/module-decoder-impl.h:2242`](../../../v8/src/wasm/module-decoder-impl.h#L2242) | 计数校验 + 全局偏移计算 |
| 9 | `StreamingDecoder::DecodeSectionPayload` | [`src/wasm/streaming-decoder.cc:197`](../../../v8/src/wasm/streaming-decoder.cc#L197) | 流式解码状态机的一个状态 |
| 10 | `StreamingDecoder::DecodeFunctionBody` | [`src/wasm/streaming-decoder.cc:245`](../../../v8/src/wasm/streaming-decoder.cc#L245) | 流式按函数体切分 |
| 11 | `ValidateFunctionBody` | [`src/wasm/function-body-decoder.cc:522`](../../../v8/src/wasm/function-body-decoder.cc#L522) | 单函数校验，lazy 路径用 |
| 12 | `WasmEngine::SyncCompile` | [`src/wasm/wasm-engine.cc:651`](../../../v8/src/wasm/wasm-engine.cc#L651) | 同步编译入口 |
| 13 | `WasmEngine` | [`src/wasm/wasm-engine.h:178`](../../../v8/src/wasm/wasm-engine.h#L178) | 进程级引擎单例类 |
| 14 | `NativeModuleCache` | [`src/wasm/wasm-engine.h:77`](../../../v8/src/wasm/wasm-engine.h#L77) | NativeModule 复用缓存 |
| 15 | `CompileToNativeModule` | [`src/wasm/module-compiler.cc:2253`](../../../v8/src/wasm/module-compiler.cc#L2253) | WasmModule → NativeModule |
| 16 | `GetOrCompileNewNativeModule` | [`src/wasm/module-compiler.cc:2171`](../../../v8/src/wasm/module-compiler.cc#L2171) | 查缓存或新建 |
| 17 | `WasmCodeManager::NewNativeModule` | [`src/wasm/wasm-code-manager.cc:2572`](../../../v8/src/wasm/wasm-code-manager.cc#L2572) | off-heap 代码空间分配入口 |
| 18 | `GetDefaultTiersPerModule` | [`src/wasm/module-compiler.cc:983`](../../../v8/src/wasm/module-compiler.cc#L983) | 层决策（lazy / debug / 常规） |
| 19 | `GetLazyCompilationTiers` | [`src/wasm/module-compiler.cc:1000`](../../../v8/src/wasm/module-compiler.cc#L1000) | lazy 场景现算两档 tier |
| 20 | `CompilationStateImpl::InitializeCompilationProgress` | [`src/wasm/module-compiler.cc:3878`](../../../v8/src/wasm/module-compiler.cc#L3878) | 每函数 1 字节进度初始化 |
| 21 | `ExecuteCompilationUnits` | [`src/wasm/module-compiler.cc:1953`](../../../v8/src/wasm/module-compiler.cc#L1953) | worker 上批量跑编译单元 |
| 22 | `CompileLazy` | [`src/wasm/module-compiler.cc:1135`](../../../v8/src/wasm/module-compiler.cc#L1135) | 首调编译单函数 |
| 23 | `NativeModule::InitializeJumpTableForLazyCompilation` | [`src/wasm/wasm-code-manager.cc:1238`](../../../v8/src/wasm/wasm-code-manager.cc#L1238) | 跳转表填 WasmCompileLazy |
| 24 | `Builtin::kWasmCompileLazy` | [`src/wasm/wasm-code-manager.cc:1256`](../../../v8/src/wasm/wasm-code-manager.cc#L1256) | 懒编译占位 builtin |
| 25 | `AsyncCompileJob` | [`src/wasm/module-compiler.h:113`](../../../v8/src/wasm/module-compiler.h#L113) | 异步编译四步作业 |
| 26 | `CompilationState` | [`src/wasm/compilation-environment.h:102`](../../../v8/src/wasm/compilation-environment.h#L102) | PIMPL 外壳 |
| 27 | `CompilationEnv` | [`src/wasm/compilation-environment.h:35`](../../../v8/src/wasm/compilation-environment.h#L35) | 单函数编译环境 |
| 28 | `WasmCompilationUnit` | [`src/wasm/function-compiler.h:102`](../../../v8/src/wasm/function-compiler.h#L102) | 最小编译单元 |
| 29 | `WasmCompilationUnit::ExecuteCompilation` | [`src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28) | H-BACKEND-TO-WASM 的 to；tier 分派点 |
| 30 | `ExecuteTurboshaftWasmCompilation` | [`src/compiler/turboshaft/wasm-turboshaft-compiler.cc:14`](../../../v8/src/compiler/turboshaft/wasm-turboshaft-compiler.cc#L14) | Turboshaft wasm 薄壳 |
| 31 | `WasmCompilationData` | [`src/compiler/wasm-compiler.h:86`](../../../v8/src/compiler/wasm-compiler.h#L86) | 传给 Turboshaft 的编译数据 |
| 32 | `LiftoffCompiler` | [`src/wasm/baseline/liftoff-compiler.cc:708`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L708) | Liftoff 主类 |
| 33 | `ExecuteLiftoffCompilation` | [`src/wasm/baseline/liftoff-compiler.cc:11733`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11733) | Liftoff 编译入口 |
| 34 | `WasmFullDecoder` | [`src/wasm/function-body-decoder-impl.h:3180`](../../../v8/src/wasm/function-body-decoder-impl.h#L3180) | 两层共用的解码器模板 |
| 35 | `WasmFullDecoder::Decode` | [`src/wasm/function-body-decoder-impl.h:3213`](../../../v8/src/wasm/function-body-decoder-impl.h#L3213) | 解码主循环 |
| 36 | `LiftoffCompiler::StartFunctionBody` | [`src/wasm/baseline/liftoff-compiler.cc:1309`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1309) | 建帧/初始化参数 |
| 37 | `LiftoffCompiler::FinishFunction` | [`src/wasm/baseline/liftoff-compiler.cc:1594`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1594) | 收尾：patch 帧、发 safepoint/OOL |
| 38 | `LiftoffCompiler::TierupCheck` | [`src/wasm/baseline/liftoff-compiler.cc:1226`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1226) | 预算扣减插入点 |
| 39 | `kTierUpCostForCheck` | [`src/wasm/baseline/liftoff-compiler.cc:728`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L728) | 每次检查的固定成本 20 |
| 40 | `kTierUpCostForFunctionEntry` | [`src/wasm/baseline/liftoff-compiler.cc:729`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L729) | 函数入口成本 1000 |
| 41 | `LiftoffCompiler::BrImpl` | [`src/wasm/baseline/liftoff-compiler.cc:4095`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L4095) | 回边处扣预算 |
| 42 | `LiftoffCompiler::TierupCheckOnTailCall` | [`src/wasm/baseline/liftoff-compiler.cc:3711`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L3711) | 尾调用处扣预算 |
| 43 | `LiftoffCompiler::dynamic_tiering` | [`src/wasm/baseline/liftoff-compiler.cc:1302`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1302) | 三个开关的合取 |
| 44 | `LiftoffCompiler::Loop` | [`src/wasm/baseline/liftoff-compiler.cc:1914`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1914) | 非动态分层时改发 StackCheck |
| 45 | `CheckBailoutAllowed` | [`src/wasm/baseline/liftoff-compiler.cc:426`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L426) | bailout 白名单 |
| 46 | `GenerateLiftoffDebugSideTable` | [`src/wasm/baseline/liftoff-compiler.cc:12013`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L12013) | 按需重建 debug side table |
| 47 | `LiftoffCompilationContext` | [`src/wasm/baseline/liftoff-compiler.h:45`](../../../v8/src/wasm/baseline/liftoff-compiler.h#L45) | zone/buffer 跨函数复用 |
| 48 | `LiftoffAssembler` | [`src/wasm/baseline/liftoff-assembler.h:100`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L100) | 继承 MacroAssembler |
| 49 | `LiftoffAssembler::CacheState` | [`src/wasm/baseline/liftoff-assembler.h:127`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L127) | ad-hoc 寄存器状态 |
| 50 | `LiftoffAssembler::MergeIntoNewState` | [`src/wasm/baseline/liftoff-assembler.h:576`](../../../v8/src/wasm/baseline/liftoff-assembler.h#L576) | 首达分支固化汇合状态 |
| 51 | `LiftoffAssembler::SpillAllRegisters` | [`src/wasm/baseline/liftoff-assembler.cc:769`](../../../v8/src/wasm/baseline/liftoff-assembler.cc#L769) | 调用前全落栈 |
| 52 | `LiftoffAssembler::CheckTierUp (x64)` | [`src/wasm/baseline/x64/liftoff-assembler-x64-inl.h:390`](../../../v8/src/wasm/baseline/x64/liftoff-assembler-x64-inl.h#L390) | subl+jns 三条指令 |
| 53 | `kLiftoffAssemblerGpCacheRegs (x64)` | [`src/wasm/baseline/liftoff-assembler-defs.h:36`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L36) | 10 个 GP cache 寄存器 |
| 54 | `kLiftoffAssemblerFpCacheRegs (x64)` | [`src/wasm/baseline/liftoff-assembler-defs.h:41`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L41) | xmm0–xmm13 |
| 55 | `kLiftoffFrameSetupFunctionReg (x64)` | [`src/wasm/baseline/liftoff-assembler-defs.h:48`](../../../v8/src/wasm/baseline/liftoff-assembler-defs.h#L48) | r12 |
| 56 | `kWasmImplicitArgRegister (x64)` | [`src/codegen/x64/register-x64.h:460`](../../../v8/src/codegen/x64/register-x64.h#L460) | rsi，与 kContextRegister 同寄存器 |
| 57 | `WasmLiftoffFrameConstants` | [`src/execution/x64/frame-constants-x64.h:107`](../../../v8/src/execution/x64/frame-constants-x64.h#L107) | wasm Liftoff 帧布局常量 |
| 58 | `WasmLiftoffFrameConstants::kInstanceDataOffset` | [`src/execution/x64/frame-constants-x64.h:110`](../../../v8/src/execution/x64/frame-constants-x64.h#L110) | 实例数据落栈槽 |
| 59 | `kOSRTargetOffset` | [`src/wasm/wasm-constants.h:268`](../../../v8/src/wasm/wasm-constants.h#L268) | x64 debug OSR 槽位 |
| 60 | `Pipeline::GenerateWasmCode` | [`src/compiler/pipeline.cc:2902`](../../../v8/src/compiler/pipeline.cc#L2902) | Turboshaft wasm 主流程 |
| 61 | `TurboshaftPipelineKind` | [`src/compiler/turboshaft/phase.h:181`](../../../v8/src/compiler/turboshaft/phase.h#L181) | 含 kWasm / kJSToWasm |
| 62 | `kPureTurboshaft` | [`src/compiler/pipeline.cc:3006`](../../../v8/src/compiler/pipeline.cc#L3006) | 证明 wasm 不走 SoN 前端 |
| 63 | `BuildTSGraph` | [`src/wasm/turboshaft-graph-interface.cc:9661`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9661) | wire bytes → Turboshaft 图 |
| 64 | `TurboshaftGraphBuildingInterface` | [`src/wasm/turboshaft-graph-interface.cc:218`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L218) | wasm 图构建接口 |
| 65 | `WasmGraphBuilderBase` | [`src/wasm/turboshaft-graph-interface.h:56`](../../../v8/src/wasm/turboshaft-graph-interface.h#L56) | 图构建基类 |
| 66 | `kUsesPoppedArgs` | [`src/wasm/turboshaft-graph-interface.cc:237`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L237) | Turboshaft 侧 true |
| 67 | `kUsesPoppedArgs` | [`src/wasm/baseline/liftoff-compiler.cc:712`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L712) | Liftoff 侧 false（对照） |
| 68 | `WasmGCOptimizePhase` | [`src/compiler/turboshaft/wasm-gc-optimize-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-gc-optimize-phase.h#L16) | GC 特性专用优化 |
| 69 | `WasmOptimizePhase` | [`src/compiler/turboshaft/wasm-optimize-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-optimize-phase.h#L16) | wasm 通用优化 |
| 70 | `WasmLoweringPhase` | [`src/compiler/turboshaft/wasm-lowering-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-lowering-phase.h#L16) | 无条件跑（CHECK） |
| 71 | `WasmDeadCodeEliminationPhase` | [`src/compiler/turboshaft/wasm-dead-code-elimination-phase.h:16`](../../../v8/src/compiler/turboshaft/wasm-dead-code-elimination-phase.h#L16) | 无条件跑 |
| 72 | `WasmGCOptimizePhase` | [`src/compiler/pipeline.cc:3069`](../../../v8/src/compiler/pipeline.cc#L3069) | 调用点 + wasm_opt/GC 条件 |
| 73 | `WasmOptimizePhase` | [`src/compiler/pipeline.cc:3081`](../../../v8/src/compiler/pipeline.cc#L3081) | 调用点 + wasm_opt 条件 |
| 74 | `WasmSimdPhase` | [`src/compiler/pipeline.cc:3100`](../../../v8/src/compiler/pipeline.cc#L3100) | ARM64 专属，x64 不跑 |
| 75 | `WasmRevecPhase` | [`src/compiler/pipeline.cc:3036`](../../../v8/src/compiler/pipeline.cc#L3036) | build flag + AVX 条件 |
| 76 | `RandomReschedulingPhase` | [`src/compiler/pipeline.cc:3051`](../../../v8/src/compiler/pipeline.cc#L3051) | 实验 flag 控制 |
| 77 | `LoopPeelingPhase` | [`src/compiler/pipeline.cc:3059`](../../../v8/src/compiler/pipeline.cc#L3059) | wasm_opt + GC 特性条件 |
| 78 | `Int64LoweringPhase` | [`src/compiler/pipeline.cc:2847`](../../../v8/src/compiler/pipeline.cc#L2847) | 32 位机器才跑 |
| 79 | `GenerateCodeFromTurboshaftGraph` | [`src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478) | JS/builtin/wasm 共用后端入口 |
| 80 | `GenerateCodeFromTurboshaftGraph` | [`src/compiler/pipeline.cc:3114`](../../../v8/src/compiler/pipeline.cc#L3114) | wasm 的调用点 |
| 81 | `Pipeline` | [`src/compiler/turboshaft/pipelines.h:64`](../../../v8/src/compiler/turboshaft/pipelines.h#L64) | Turboshaft 管线 |
| 82 | `Pipeline::SelectInstructions` | [`src/compiler/turboshaft/pipelines.h:346`](../../../v8/src/compiler/turboshaft/pipelines.h#L346) | 指令选择阶段 |
| 83 | `Pipeline::AllocateRegisters` | [`src/compiler/turboshaft/pipelines.h:396`](../../../v8/src/compiler/turboshaft/pipelines.h#L396) | 寄存器分配阶段 |
| 84 | `Pipeline::AssembleCode` | [`src/compiler/turboshaft/pipelines.h:470`](../../../v8/src/compiler/turboshaft/pipelines.h#L470) | 发射阶段 |
| 85 | `InstructionSelectionPhase` | [`src/compiler/turboshaft/instruction-selection-phase.h:128`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.h#L128) | 选择 phase |
| 86 | `InstructionSelector::ForTurboshaft` | [`src/compiler/turboshaft/instruction-selection-phase.cc:376`](../../../v8/src/compiler/turboshaft/instruction-selection-phase.cc#L376) | 工厂调用点 |
| 87 | `InstructionSelector::ForTurboshaft` | [`src/compiler/backend/instruction-selector.cc:4586`](../../../v8/src/compiler/backend/instruction-selector.cc#L4586) | 工厂定义 |
| 88 | `InstructionSelector` | [`src/compiler/backend/instruction-selector.h:403`](../../../v8/src/compiler/backend/instruction-selector.h#L403) | JS 与 wasm 共用 |
| 89 | `InstructionSelector::ForTurboshaft` | [`src/compiler/backend/instruction-selector.h:434`](../../../v8/src/compiler/backend/instruction-selector.h#L434) | 工厂声明 |
| 90 | `AssembleCodePhase` | [`src/compiler/turboshaft/register-allocation-phase.h:203`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L203) | 只调 CodeGenerator::AssembleCode |
| 91 | `AllocateGeneralRegistersPhase` | [`src/compiler/turboshaft/register-allocation-phase.h:64`](../../../v8/src/compiler/turboshaft/register-allocation-phase.h#L64) | 线性扫描 |
| 92 | `RegisterAllocator` | [`src/compiler/backend/register-allocator.h:1349`](../../../v8/src/compiler/backend/register-allocator.h#L1349) | 共用分配器 |
| 93 | `RegisterAllocator::LinearScanAllocator` | [`src/compiler/backend/register-allocator.h:1428`](../../../v8/src/compiler/backend/register-allocator.h#L1428) | 具体算法 |
| 94 | `CodeGenerator::AssembleCode` | [`src/compiler/backend/code-generator.cc:232`](../../../v8/src/compiler/backend/code-generator.cc#L232) | H-TIERING-TO-BACKEND 的同款出口 |
| 95 | `trapping_instructions_` | [`src/compiler/backend/code-generator.h:505`](../../../v8/src/compiler/backend/code-generator.h#L505) | 与 Liftoff trap 表同结构 |
| 96 | `SafepointTableBuilder` | [`src/compiler/backend/code-generator.h:456`](../../../v8/src/compiler/backend/code-generator.h#L456) | CodeGenerator 侧 safepoint |
| 97 | `SafepointTableBuilder` | [`src/codegen/safepoint-table.h:269`](../../../v8/src/codegen/safepoint-table.h#L269) | 共用类 |
| 98 | `SafepointTableBuilder` | [`src/wasm/baseline/liftoff-compiler.cc:928`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L928) | Liftoff 侧（kNo lazy deopt） |
| 99 | `MacroAssembler` | [`src/codegen/x64/macro-assembler-x64.h:69`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L69) | Liftoff 的父类 |
| 100 | `LiftoffFrameDescriptionForDeopt` | [`src/wasm/wasm-deopt-data.h:98`](../../../v8/src/wasm/wasm-deopt-data.h#L98) | deopt 时重建 Liftoff 帧 |
| 101 | `CompileWithLiftoffAndGetDeoptInfo` | [`src/deoptimizer/deoptimizer.cc:1071`](../../../v8/src/deoptimizer/deoptimizer.cc#L1071) | wasm deopt 回 Liftoff |
| 102 | `Deoptimizer::DoComputeOutputFramesWasmImpl` | [`src/deoptimizer/deoptimizer.cc:1457`](../../../v8/src/deoptimizer/deoptimizer.cc#L1457) | wasm 帧重建 |
| 103 | `InliningTree` | [`src/wasm/inlining-tree.h:36`](../../../v8/src/wasm/inlining-tree.h#L36) | 反馈驱动内联树 |
| 104 | `InliningTree::FullyExpand` | [`src/wasm/inlining-tree.h:199`](../../../v8/src/wasm/inlining-tree.h#L199) | 优先级队列贪心展开 |
| 105 | `InliningTree::kMaxInlinedCount` | [`src/wasm/inlining-tree.h:90`](../../../v8/src/wasm/inlining-tree.h#L90) | 上限 60 |
| 106 | `InliningTree::kMaxInliningNestingDepth` | [`src/wasm/inlining-tree.h:97`](../../../v8/src/wasm/inlining-tree.h#L97) | 上限 7 |
| 107 | `TransitiveTypeFeedbackProcessor::Process` | [`src/wasm/module-compiler.cc:1402`](../../../v8/src/wasm/module-compiler.cc#L1402) | 堆反馈 → off-heap |
| 108 | `TransitiveTypeFeedbackProcessor::ProcessAll` | [`src/wasm/module-compiler.cc:1413`](../../../v8/src/wasm/module-compiler.cc#L1413) | 全函数版本 |
| 109 | `TriggerTierUp` | [`src/wasm/module-compiler.cc:1581`](../../../v8/src/wasm/module-compiler.cc#L1581) | 本文出口：tier-up 决策 |
| 110 | `Runtime_WasmTriggerTierUp` | [`src/runtime/runtime-wasm.cc:611`](../../../v8/src/runtime/runtime-wasm.cc#L611) | OOL 进 runtime |
| 111 | `Builtin::kWasmTriggerTierUp` | [`src/wasm/baseline/liftoff-compiler.cc:876`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L876) | OOL 里挂的 builtin |
| 112 | `CompilationStateImpl::AddNonblockingPriorityCompilationUnit` | [`src/wasm/module-compiler.cc:1618`](../../../v8/src/wasm/module-compiler.cc#L1618) | 入队（带去重） |
| 113 | `FeedbackConstants::kHeaderSlots` | [`src/wasm/wasm-objects.h:573`](../../../v8/src/wasm/wasm-objects.h#L573) | 反馈向量头 1 槽 |
| 114 | `FeedbackConstants::kSlotsPerInstruction` | [`src/wasm/wasm-objects.h:574`](../../../v8/src/wasm/wasm-objects.h#L574) | 每调用点 2 槽 |
| 115 | `kMaxPolymorphism` | [`src/wasm/wasm-constants.h:247`](../../../v8/src/wasm/wasm-constants.h#L247) | 多态上限 4 |
| 116 | `FeedbackConstants` | [`src/wasm/wasm-objects.h:571`](../../../v8/src/wasm/wasm-objects.h#L571) | 反馈布局常量族 |
| 117 | `WasmTrustedInstanceData` | [`src/wasm/wasm-objects.h:579`](../../../v8/src/wasm/wasm-objects.h#L579) | trusted 空间里的实例状态 |
| 118 | `WasmTrustedInstanceData::feedback_vectors` | [`src/wasm/wasm-objects.h:623`](../../../v8/src/wasm/wasm-objects.h#L623) | 在主堆（不是 trusted） |
| 119 | `WasmTrustedInstanceData::jump_table_start` | [`src/wasm/wasm-objects.h:631`](../../../v8/src/wasm/wasm-objects.h#L631) | 跳转表基址裸指针 |
| 120 | `WasmTrustedInstanceData::tiering_budget_array` | [`src/wasm/wasm-objects.h:633`](../../../v8/src/wasm/wasm-objects.h#L633) | 分层预算数组 |
| 121 | `WasmTrustedInstanceData::kJumpTableStartOffset` | [`src/wasm/wasm-objects.h:678`](../../../v8/src/wasm/wasm-objects.h#L678) | 字段偏移 |
| 122 | `WasmTrustedInstanceData::kTieringBudgetArrayOffset` | [`src/wasm/wasm-objects.h:682`](../../../v8/src/wasm/wasm-objects.h#L682) | 字段偏移（x64 扣预算用） |
| 123 | `WasmTrustedInstanceData::New` | [`src/wasm/wasm-objects.cc:1452`](../../../v8/src/wasm/wasm-objects.cc#L1452) | 实例状态构造 |
| 124 | `WasmInstanceObject` | [`src/wasm/wasm-objects.h:849`](../../../v8/src/wasm/wasm-objects.h#L849) | JS 堆薄壳 |
| 125 | `WasmInstanceObject::trusted_data` | [`src/wasm/wasm-objects.h:853`](../../../v8/src/wasm/wasm-objects.h#L853) | TrustedPointerMember |
| 126 | `WasmModuleObject` | [`src/wasm/wasm-objects.h:148`](../../../v8/src/wasm/wasm-objects.h#L148) | 编译产物的 JS 表示 |
| 127 | `WasmModuleObject::managed_native_module` | [`src/wasm/wasm-objects.h:203`](../../../v8/src/wasm/wasm-objects.h#L203) | CppGCManaged 受管指针 |
| 128 | `WasmInternalFunction` | [`src/wasm/wasm-objects.h:1461`](../../../v8/src/wasm/wasm-objects.h#L1461) | trusted，存 call_target_ |
| 129 | `WasmFuncRef` | [`src/wasm/wasm-objects.h:1532`](../../../v8/src/wasm/wasm-objects.h#L1532) | in-sandbox 引用 |
| 130 | `WasmDispatchTable` | [`src/wasm/wasm-objects.h:960`](../../../v8/src/wasm/wasm-objects.h#L960) | 间接调用分派表 |
| 131 | `WasmTypeInfo` | [`src/wasm/wasm-objects.h:1705`](../../../v8/src/wasm/wasm-objects.h#L1705) | GC 类型元信息 |
| 132 | `kMaxFastStructTaggedSlots` | [`src/wasm/wasm-objects.h:1731`](../../../v8/src/wasm/wasm-objects.h#L1731) | 31 槽 tagged 位图 |
| 133 | `WasmStruct` | [`src/wasm/wasm-objects.h:1780`](../../../v8/src/wasm/wasm-objects.h#L1780) | GC struct |
| 134 | `WasmStruct::FieldOffset` | [`src/wasm/wasm-objects.h:1797`](../../../v8/src/wasm/wasm-objects.h#L1797) | 字段偏移计算 |
| 135 | `WasmArray` | [`src/wasm/wasm-objects.h:1947`](../../../v8/src/wasm/wasm-objects.h#L1947) | GC array |
| 136 | `WasmNull` | [`src/wasm/wasm-objects.h:2182`](../../../v8/src/wasm/wasm-objects.h#L2182) | ref.null 专用根 |
| 137 | `kSize` | [`src/wasm/wasm-objects.h:2190`](../../../v8/src/wasm/wasm-objects.h#L2190) | WasmNull 64KB（static roots 下） |
| 138 | `kMinimumSupertypeArraySize` | [`src/wasm/wasm-constants.h:244`](../../../v8/src/wasm/wasm-constants.h#L244) | 实测 3（docs 写 8，错误） |
| 139 | `kMaxStructFieldIndexForImplicitNullCheck` | [`src/wasm/wasm-constants.h:252`](../../../v8/src/wasm/wasm-constants.h#L252) | 4000，隐式 null 检查上限 |
| 140 | `CppGCManaged` | [`src/objects/managed.h:133`](../../../v8/src/objects/managed.h#L133) | cppgc 受管堆外对象 |
| 141 | `TrustedManaged` | [`src/objects/managed.h:396`](../../../v8/src/objects/managed.h#L396) | trusted 空间受管指针 |
| 142 | `TrustedSpace` | [`src/heap/paged-spaces.h:470`](../../../v8/src/heap/paged-spaces.h#L470) | 与 JS 的 Code/BytecodeArray 共用 |
| 143 | `InstantiateToInstanceObject` | [`src/wasm/module-instantiate.cc:1102`](../../../v8/src/wasm/module-instantiate.cc#L1102) | 实例化入口 |
| 144 | `InstanceBuilder` | [`src/wasm/module-instantiate.cc:932`](../../../v8/src/wasm/module-instantiate.cc#L932) | 实例化构建器 |
| 145 | `InstanceBuilder::Build` | [`src/wasm/module-instantiate.cc:1151`](../../../v8/src/wasm/module-instantiate.cc#L1151) | 两阶段总控 |
| 146 | `InstanceBuilder::Build_Phase1` | [`src/wasm/module-instantiate.cc:1193`](../../../v8/src/wasm/module-instantiate.cc#L1193) | trusted 指针发布保护下建状态 |
| 147 | `InstanceBuilder::Build_Phase2` | [`src/wasm/module-instantiate.cc:1496`](../../../v8/src/wasm/module-instantiate.cc#L1496) | 可暴露后收尾 |
| 148 | `InstanceBuilder::ProcessExports` | [`src/wasm/module-instantiate.cc:2389`](../../../v8/src/wasm/module-instantiate.cc#L2389) | dictionary-mode 导出对象 |
| 149 | `InstanceBuilder::ExecuteStartFunction` | [`src/wasm/module-instantiate.cc:1522`](../../../v8/src/wasm/module-instantiate.cc#L1522) | 跑 start 段 |
| 150 | `WasmTrustedInstanceData::GetOrCreateFuncRef` | [`src/wasm/wasm-objects.h:829`](../../../v8/src/wasm/wasm-objects.h#L829) | 导出函数包装 |
| 151 | `NativeModule` | [`src/wasm/wasm-code-manager.h:660`](../../../v8/src/wasm/wasm-code-manager.h#L660) | off-heap 模块 |
| 152 | `WasmCodeAllocator` | [`src/wasm/wasm-code-manager.h:590`](../../../v8/src/wasm/wasm-code-manager.h#L590) | 可执行内存分配器 |
| 153 | `NativeModule::AddCompiledCode` | [`src/wasm/wasm-code-manager.cc:2723`](../../../v8/src/wasm/wasm-code-manager.cc#L2723) | 结果入代码空间 |
| 154 | `NativeModule::PublishCode` | [`src/wasm/wasm-code-manager.cc:1424`](../../../v8/src/wasm/wasm-code-manager.cc#L1424) | 发布 + patch 跳转表 |
| 155 | `NativeModule::PatchJumpTablesLocked` | [`src/wasm/wasm-code-manager.cc:1821`](../../../v8/src/wasm/wasm-code-manager.cc#L1821) | 槽位改写 |
| 156 | `JumpTableAssembler::PatchJumpTableSlot` | [`src/wasm/jump-table-assembler.h:147`](../../../v8/src/wasm/jump-table-assembler.h#L147) | 写保护内 patch |
| 157 | `NativeModule::RemoveFilter` | [`src/wasm/wasm-code-manager.h:868`](../../../v8/src/wasm/wasm-code-manager.h#L868) | 五种回收过滤 |
| 158 | `WasmCode::is_liftoff` | [`src/wasm/wasm-code-manager.h:259`](../../../v8/src/wasm/wasm-code-manager.h#L259) | tier 判定 |
| 159 | `WasmCode::is_turbofan` | [`src/wasm/wasm-code-manager.h:261`](../../../v8/src/wasm/wasm-code-manager.h#L261) | tier 判定（名字历史遗留） |
| 160 | `NativeModule::GetCode` | [`src/wasm/wasm-code-manager.h:757`](../../../v8/src/wasm/wasm-code-manager.h#L757) | 按 func_index 取码 |
| 161 | `NativeModule::tiering_budget_array` | [`src/wasm/wasm-code-manager.h:901`](../../../v8/src/wasm/wasm-code-manager.h#L901) | 预算数组访问器 |
| 162 | `WasmCode::RegisterTrapHandlerData` | [`src/wasm/wasm-code-manager.cc:238`](../../../v8/src/wasm/wasm-code-manager.cc#L238) | 注册每条受保护指令 |
| 163 | `CodeSpaceWriteScope` | [`src/wasm/code-space-access.h:43`](../../../v8/src/wasm/code-space-access.h#L43) | W^X 切换作用域 |
| 164 | `RwxMemoryWriteScope` | [`src/common/code-memory-access.h:91`](../../../v8/src/common/code-memory-access.h#L91) | 底层实现，JS 侧共用 |
| 165 | `CodeRange` | [`src/heap/code-range.h:112`](../../../v8/src/heap/code-range.h#L112) | iOS 上 wasm 借 JS 的 code range |
| 166 | `GetCodeRange` | [`src/wasm/wasm-code-manager.cc:2211`](../../../v8/src/wasm/wasm-code-manager.cc#L2211) | 借用点 |
| 167 | `WasmCodePointerTable` | [`src/wasm/wasm-code-pointer-table.h:62`](../../../v8/src/wasm/wasm-code-pointer-table.h#L62) | 32 位 handle 间接调用 |
| 168 | `GetProcessWideWasmCodePointerTable` | [`src/wasm/wasm-code-pointer-table.h:166`](../../../v8/src/wasm/wasm-code-pointer-table.h#L166) | 进程级单例 |
| 169 | `WasmCodePointerTable::SweepSegments` | [`src/wasm/wasm-code-pointer-table.cc:60`](../../../v8/src/wasm/wasm-code-pointer-table.cc#L60) | 段回收 |
| 170 | `kDefaultMaxWasmCodeSpaceSizeMb` | [`src/common/globals.h:566`](../../../v8/src/common/globals.h#L566) | x64 = 1024 MB |
| 171 | `kMaxCommittedWasmCodeMB` | [`src/common/globals.h:550`](../../../v8/src/common/globals.h#L550) | 进程级 4095 MB |
| 172 | `WasmEngine::AddPotentiallyDeadCode` | [`src/wasm/wasm-engine.cc:1823`](../../../v8/src/wasm/wasm-engine.cc#L1823) | 代码 GC 触发判据 |
| 173 | `WasmEngine::TriggerCodeGC_Locked` | [`src/wasm/wasm-engine.cc:1842`](../../../v8/src/wasm/wasm-engine.cc#L1842) | 实际触发 |
| 174 | `RegisterHandlerData` | [`src/trap-handler/handler-outside.cc:132`](../../../v8/src/trap-handler/handler-outside.cc#L132) | trap 表注册 |
| 175 | `RegisterV8Sandbox` | [`src/trap-handler/handler-outside.cc:237`](../../../v8/src/trap-handler/handler-outside.cc#L237) | sandbox 边界注册 |
| 176 | `RegisterCoveredMemory` | [`src/trap-handler/handler-outside.cc:285`](../../../v8/src/trap-handler/handler-outside.cc#L285) | guard region 注册 |
| 177 | `SetLandingPad` | [`src/trap-handler/handler-outside.cc:396`](../../../v8/src/trap-handler/handler-outside.cc#L396) | 设置恢复地址 |
| 178 | `TryHandleSignal` | [`src/trap-handler/handler-inside-posix.cc:119`](../../../v8/src/trap-handler/handler-inside-posix.cc#L119) | 信号处理器核心 |
| 179 | `BackingStore::GetWasmReservationSize` | [`src/objects/backing-store.cc:75`](../../../v8/src/objects/backing-store.cc#L75) | memory32 预留 8GB |
| 180 | `kFullGuardSize32` | [`src/objects/backing-store.cc:39`](../../../v8/src/objects/backing-store.cc#L39) | 8 GB 常量（docs 写 10GB，错误） |
| 181 | `WasmNull` | [`src/heap/read-only-heap.cc:214`](../../../v8/src/heap/read-only-heap.cc#L214) | 64KB PROT_NONE 页注册 |
| 182 | `Runtime_WasmCompileLazy` | [`src/runtime/runtime-wasm.cc:370`](../../../v8/src/runtime/runtime-wasm.cc#L370) | 懒编译 runtime 入口 |
| 183 | `Builtins::Generate_WasmCompileLazy (x64)` | [`src/builtins/x64/builtins-x64.cc:3779`](../../../v8/src/builtins/x64/builtins-x64.cc#L3779) | 保存/恢复 wasm 参数 |
| 184 | `WasmEngine::EnterDebuggingForIsolate` | [`src/wasm/wasm-engine.cc:868`](../../../v8/src/wasm/wasm-engine.cc#L868) | 调试态删非 debug 码 |
| 185 | `WasmEngine::FlushLiftoffCode` | [`src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075) | H-GC-TO-WASM 的 to |
| 186 | `FlushLiftoffCode` | [`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196) | GC 侧调用点 |
| 187 | `SweepWasmCodePointerTable` | [`src/heap/mark-compact.cc:3095`](../../../v8/src/heap/mark-compact.cc#L3095) | GC 并行项（第二接触点） |
| 188 | `NativeModule::FlushLiftoffCode` | [`src/wasm/wasm-code-manager.cc:2593`](../../../v8/src/wasm/wasm-code-manager.cc#L2593) | 代码空间压力下的刷新 |
| 189 | `CompilationState::TierUpAllFunctions` | [`src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918) | 序列化前提层（与 GC 无关） |
| 190 | `CompilationState::TierUpAllFunctions` | [`src/wasm/c-api.cc:1333`](../../../v8/src/wasm/c-api.cc#L1333) | 唯一调用者 |
| 191 | `CompilationStateImpl::TierUpAllFunctions` | [`src/wasm/module-compiler.cc:4536`](../../../v8/src/wasm/module-compiler.cc#L4536) | 实现（含同步兜底） |
| 192 | `NativeModuleSerializer::WriteCode` | [`src/wasm/wasm-serialization.cc:438`](../../../v8/src/wasm/wasm-serialization.cc#L438) | 只序列化 Turboshaft 码 |
| 193 | `TypeCanonicalizer` | [`src/wasm/canonical-types.h:47`](../../../v8/src/wasm/canonical-types.h#L47) | rec group 跨模块规范化 |
| 194 | `WasmAssemblerOptions` | [`src/compiler/wasm-compiler.cc:626`](../../../v8/src/compiler/wasm-compiler.cc#L626) | is_wasm 装配选项，两层共用 |

> 第 194 行说明：[`WasmAssemblerOptions @ src/compiler/wasm-compiler.cc:626`](../../../v8/src/compiler/wasm-compiler.cc#L626) 返回 `is_wasm = true`、`record_reloc_info_for_serialization = true`、`enable_root_relative_access = false` 的选项，是 wasm 代码装配选项的唯一来源，Liftoff 与 Turboshaft 共用。

---

## 5. 多实现说明

V8 在 wasm 这条链上有**五组**多实现，本文覆盖哪条、不覆盖哪条，逐组交代。

### 5.1 执行层：Liftoff / Turboshaft / DrumBrake 解释器 / 无 JIT

| 实现 | 本树状态 | 本文覆盖 | 锚点 |
|---|---|---|---|
| **Liftoff**（ExecutionTier::kLiftoff） | 默认开启（--liftoff 默认 true） | ✅ 完整覆盖（§3.3、§3.7） | [`liftoff @ src/flags/flag-definitions.h:2111`](../../../v8/src/flags/flag-definitions.h#L2111) |
| **Turboshaft**（枚举名仍叫 ExecutionTier::kTurbofan） | 默认开启（受 V8_ENABLE_TURBOFAN_BOOL 与 --wasm-tier-up） | ✅ 完整覆盖（§3.4） | [`ExecutionTier @ src/wasm/wasm-tier.h:21`](../../../v8/src/wasm/wasm-tier.h#L21) |
| **DrumBrake 解释器**（ExecutionTier::kInterpreter） | **默认不编译**：v8_enable_drumbrake 默认 false（仅 tvOS 强制 true） | ❌ 不覆盖。理由：默认构建下 src/wasm/interpreter/ 整个目录不参与编译，kInterpreter 枚举值都不存在；写它等于写一个本树不可达的分支 | [`v8_enable_drumbrake @ gni/v8.gni:119`](../../../v8/gni/v8.gni#L119) |
| **wasm-jitless**（无 JIT，全部走解释器） | 未开 V8_ENABLE_DRUMBRAKE 时是 DEFINE_BOOL_READONLY(false) | ❌ 不覆盖，同上 | [`wasm_jitless @ src/flags/flag-definitions.h:2425`](../../../v8/src/flags/flag-definitions.h#L2425) |

**为什么**：契约 §五禁止把 `experimental/` 行为当主产品行为，而 DrumBrake 在本树连编译都不编译。本文只在 §3.10 的 flag 表里登记它的存在与默认值。

### 5.2 解码层：同步 / 异步 / 流式

| 实现 | 覆盖 | 锚点 |
|---|---|---|
| **同步解码**（`DecodeWasmModule` 直调） | ✅ 主路径，§3.1 | [`src/wasm/module-decoder.cc:78`](../../../v8/src/wasm/module-decoder.cc#L78) |
| **异步解码**（AsyncCompileJob 的 DecodeModule 步） | ⚠️ 只提结构（四步作业），不展开调度 | [`DecodeModule @ src/wasm/module-compiler.h:159`](../../../v8/src/wasm/module-compiler.h#L159) |
| **流式解码**（`StreamingDecoder` 状态机） | ⚠️ 只提状态机形状，不展开 SectionBuffer 的分块策略 | [`src/wasm/streaming-decoder.cc:197`](../../../v8/src/wasm/streaming-decoder.cc#L197) / `:245` |
| **反序列化**（`WasmDeserializer`，从 code cache 恢复） | ❌ 不覆盖（归 FLOW-13 的 snapshot/code cache 范围） | — |

**为什么**：三条解码路径在 `ModuleDecoderImpl::DecodeModule` 之后汇合到同一个 `WasmModule`，差异在「何时拿到完整 wire bytes」。本文把同步路径打通，异步/流式只标出状态机入口，因为它们的调度细节属于编译并发（`ExecuteCompilationUnits` 的任务分发）而非 wasm 语义。

### 5.3 优化器：wasm 的 Turboshaft vs JS 的 Turboshaft vs 旧 TurboFan wasm 后端

| 实现 | 本树状态 | 覆盖 | 锚点 |
|---|---|---|---|
| **wasm Turboshaft**（`BuildTSGraph` → wasm 专属 phase） | 唯一路径 | ✅ §3.4 | [`src/wasm/turboshaft-graph-interface.cc:9661`](../../../v8/src/wasm/turboshaft-graph-interface.cc#L9661) |
| **JS Turboshaft**（TurboFan SoN 前端 → OptimizeTurboshaftGraph） | 默认路径（--turboshaft 默认 true） | ⚠️ 只作为对照（§3.4 的「为什么这么设计」），不展开 | [`CreateGraph @ src/compiler/pipeline.cc:807`](../../../v8/src/compiler/pipeline.cc#L807) / [`OptimizeTurboshaftGraph @ src/compiler/pipeline.cc:824`](../../../v8/src/compiler/pipeline.cc#L824) |
| **JS Turbolev**（`turbolev`，跳过 SoN） | 默认 **false** | ❌ 不覆盖。理由：与 wasm 无关，wasm 从不读该 flag | [`src/flags/flag-definitions.h:1770`](../../../v8/src/flags/flag-definitions.h#L1770) |
| **旧 TurboFan wasm 后端**（`WasmGraphBuilder` 直接建 `TFGraph`） | **本树已无**：`WasmGraphBuilder` 只剩注释残留（[`src/wasm/wasm-module.h:661`](../../../v8/src/wasm/wasm-module.h#L661)、[`src/objects/heap-object-set-map-inl.h:85`](../../../v8/src/objects/heap-object-set-map-inl.h#L85)） | ❌ 不覆盖（不存在） | — |

**为什么单列这组**：契约 §7.4 澄清了 JS 侧 Turboshaft/TurboFan 的关系，但 wasm 侧的关系**更简单也更容易搞反**——wasm 从来没有「SoN 前端 + Turboshaft 后端」的两段式，`BuildTSGraph` 是直接从 wire bytes 建纯 Turboshaft 图（[`Graph::Origin::kPureTurboshaft @ src/compiler/pipeline.cc:3006`](../../../v8/src/compiler/pipeline.cc#L3006)）。所以「wasm 的优化器 100% 是 Turboshaft」这句话在 wasm 侧是字面成立的，在 JS 侧不成立。这是本文最需要在正文里顶住的一处对照。

### 5.4 打包/包装层：JS→wasm wrapper 与 wasm→JS wrapper

| 实现 | 覆盖 | 锚点 |
|---|---|---|
| **泛型 JSToWasmWrapper**（`wasm_generic_wrapper`，默认 true） | ❌ 不覆盖（属 JS↔wasm 边界，本文只提 register 语义冲突） | [`src/flags/flag-definitions.h:2028`](../../../v8/src/flags/flag-definitions.h#L2028) |
| **签名特化 wrapper**（Turboshaft 生成，按 CanonicalTypeIndex 缓存） | ❌ 不覆盖 | [`WasmWrapperTSGraphBuilder @ src/compiler/turboshaft/wasm-wrappers.h:47`](../../../v8/src/compiler/turboshaft/wasm-wrappers.h#L47) |
| **JS-in-wasm 内联**（`wasm_in_js_inlining_body`，默认 true） | ❌ 不覆盖（属 JS 优化侧） | [`src/flags/flag-definitions.h:1716`](../../../v8/src/flags/flag-definitions.h#L1716) |

**为什么**：wrapper 是 JS↔wasm 的 ABI 适配层，它的输入不是 wasm 函数体而是签名，分层逻辑（`--wasm-wrapper-tiering-budget`，默认 `kGenericWrapperBudget = 1000`）与函数体分层是**两套独立预算**。塞进本文会让「双层编译图」变模糊，所以划出去，只在 §3.8 的共用基础设施里提 register 冲突这一句。

### 5.5 GC 对象的表示：WasmStruct/WasmArray 的两种模式

| 实现 | 本树状态 | 覆盖 | 锚点 |
|---|---|---|---|
| **标准 WasmStruct/WasmArray**（WasmTypeInfo + tagged field bitmask） | 默认 | ⚠️ 只在 §3.6 的表格里列位置，不展开 GC 扫描细节 | [`WasmStruct @ src/wasm/wasm-objects.h:1780`](../../../v8/src/wasm/wasm-objects.h#L1780) / [`WasmArray @ src/wasm/wasm-objects.h:1947`](../../../v8/src/wasm/wasm-objects.h#L1947) |
| **Custom Descriptors**（`custom_descriptors`，staged，默认 false） | 默认关闭 | ❌ 不覆盖。理由：需 `--wasm-staging`，默认配置下不可达 | [`src/flags/feature-flags.h:182`](../../../v8/src/flags/feature-flags.h#L182) |
| **WasmNull 的 64KB PROT_NONE 页**（隐式 null 检查） | 仅 V8_STATIC_ROOTS_BOOL 下 | ⚠️ 列在 open_questions（构建态不可判定） | [`WasmNull @ src/wasm/wasm-objects.h:2182`](../../../v8/src/wasm/wasm-objects.h#L2182) |

**为什么**：wasm GC 的完整对象模型（tagged field bitmask、`WasmCustomMap`、RTT map 的 canonical id）本身值一整篇文档；本文的 scope 是「解码→编译→实例化→分层」，GC 对象只需在「哪些在 JS 堆、哪些在 trusted 空间」这个维度交代清楚。

---

## 6. 与其他流程的衔接

本文只引用契约冻结的两个 anchor_id。两条都是 **in**（别的流程指向本文）。

### 6.1 入 ← FLOW-06：`H-BACKEND-TO-WASM`

- **from**：FLOW-06 的「指令选择 → 寄存器分配 → 发射」三步在 wasm 函数上同样发生，但由 wasm 自己的 `CompilationUnit` 调度。FLOW-06 已经指出：wasm 不走 `InstructionSequence` 之外的另一套东西——Liftoff 用自己的发射器（不经 `InstructionSequence`），Turboshaft 编译的 wasm 走 `GenerateCodeFromTurboshaftGraph`。
- **to**：[`WasmCompilationUnit::ExecuteCompilation @ src/wasm/function-compiler.cc:28`](../../../v8/src/wasm/function-compiler.cc#L28)（实测行号成立，符号在该行本身）。
- **衔接点在哪**：这个函数就是「wasm 从自己的调度进入共用后端」的分界点。它的 `switch (tier_)` 把执行流分成两支：`kLiftoff` → [`ExecuteLiftoffCompilation @ src/wasm/baseline/liftoff-compiler.cc:11733`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L11733)（不走 FLOW-06 的链路，走 LiftoffAssembler 自己的发射）；`kTurbofan` → [`ExecuteTurboshaftWasmCompilation @ src/compiler/turboshaft/wasm-turboshaft-compiler.cc:14`](../../../v8/src/compiler/turboshaft/wasm-turboshaft-compiler.cc#L14) → [`Pipeline::GenerateWasmCode @ src/compiler/pipeline.cc:2902`](../../../v8/src/compiler/pipeline.cc#L2902) → [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)（这一步就是 FLOW-06 的 `SelectInstructions → AllocateRegisters → AssembleCode`，[`src/compiler/turboshaft/pipelines.cc:149-151`](../../../v8/src/compiler/turboshaft/pipelines.cc#L149-L151) 三段式与 JS 完全一致）。
- **本文补的一条 FLOW-06 侧看不到的事实**：Turboshaft 的 wasm 路径虽然复用同一套 `Pipeline`，但 `InstructionSelector` 拿到的图是 `Graph::Origin::kPureTurboshaft`（[`src/compiler/pipeline.cc:3006`](../../../v8/src/compiler/pipeline.cc#L3006)），不是 SoN 图。指令选择器内部不区分图来源，所以 FLOW-06 描述的「图 → InstructionSequence」在两种图来源下都成立，只是 wasm 图的 op 集是 wasm 专属的（`Wasm*Reducer` 产出）。
- **`WasmCompilationData` 是这条 handoff 的实际载荷**：[`src/compiler/wasm-compiler.h:86`](../../../v8/src/compiler/wasm-compiler.h#L86)，装 `func_body`、`wire_bytes_storage`、`assumptions`、`node_origins`、`source_positions`、`validate_callees`。FLOW-06 侧看不到这个结构，但它是 wasm 特有的输入。

### 6.2 入 ← FLOW-09：`H-GC-TO-WASM`

- **from**：FLOW-09 的 GC 在两种情况下触碰 wasm：(a) `kLastResort` / `kMemoryPressure` 的 GC 会冲刷 Liftoff 代码；(b) 标记收尾的并行项会回收 wasm 代码指针表的段。
- **to**：[`WasmEngine::FlushLiftoffCode @ src/wasm/wasm-engine.cc:1075`](../../../v8/src/wasm/wasm-engine.cc#L1075)（实测行号成立；这是契约修订后的**最新版本**，FLOW-09 文档正文里还留着旧的 [`CompilationState::TierUpAllFunctions @ src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918) 写法与一条待裁定 open_question，本文按契约最新版引用）。
- **衔接点 1（主）**：[`FlushLiftoffCode @ src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196) 在 `FreeCachesOnMemoryPressure` 内被调用，条件是 `gc_reason ∈ {kLastResort, kMemoryPressure}`（[`src/heap/heap.cc:1183-1186`](../../../v8/src/heap/heap.cc#L1183-L1186) 定义 `emergency_or_memory_pressure_gc`）且 `v8_flags.flush_liftoff_code`（默认 true，[`src/flags/flag-definitions.h:2292`](../../../v8/src/flags/flag-definitions.h#L2292)）。`FlushLiftoffCode` 自身遍历 `native_modules_`，对每个模块调 `RemoveCompiledCode(RemoveFilter::kRemoveLiftoffCode)`（[`src/wasm/wasm-engine.cc:1086`](../../../v8/src/wasm/wasm-engine.cc#L1086)），语义是「丢掉所有 Tier-1 码，跳转表回退到 `WasmCompileLazy`」。注意它只删 Liftoff，**不删 Turboshaft 码**。
- **衔接点 2（辅）**：[`SweepWasmCodePointerTable @ src/heap/mark-compact.cc:3095`](../../../v8/src/heap/mark-compact.cc#L3095) 的并行项在 `V8_ENABLE_WEBASSEMBLY` 保护下调 `GetProcessWideWasmCodePointerTable()->SweepSegments()`（[`src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100)）。语义是「回收空的代码指针表段」，与句柄生命周期绑定。
- **第三条不在 handoff 上但必须知道**：[`NativeModule::FlushLiftoffCode @ src/wasm/wasm-code-manager.cc:2593`](../../../v8/src/wasm/wasm-code-manager.cc#L2593) 在代码空间压力下也会被调用（`WasmCodeManager::NewNativeModule` 里判 `total_committed_code_space_ > critical_committed_code_space_`），这条是 **wasm 自己触发的**，不是 GC 触发的。FLOW-09 侧看不到它。
- **一条需要下游注意的澄清**：[`CompilationState::TierUpAllFunctions @ src/wasm/module-compiler.cc:918`](../../../v8/src/wasm/module-compiler.cc#L918) 仍在本文锚点表（#189）里，但它全树唯一调用者是 [`src/wasm/c-api.cc:1333`](../../../v8/src/wasm/c-api.cc#L1333)（序列化 API 序列化前强制把函数提到顶层，因为 [`NativeModuleSerializer::WriteCode @ src/wasm/wasm-serialization.cc:438`](../../../v8/src/wasm/wasm-serialization.cc#L438) 只序列化 Turboshaft 码，见 `:445-449` 的注释），**与 GC 无关**。本文把它归到「序列化/代码缓存」语义，不承担 `H-GC-TO-WASM` 的 to。

---

## 7. open_questions

1. **`docs/wasm/architecture.md:13` 的 `ValidateSequentially` 不存在**。全树 0 命中（只有 docs 里那一处）。实测的校验入口是 [`ValidateFunctions @ src/wasm/module-decoder.cc:556`](../../../v8/src/wasm/module-decoder.cc#L556)（模块级，同步路径）与 [`ValidateFunctionBody @ src/wasm/function-body-decoder.cc:522`](../../../v8/src/wasm/function-body-decoder.cc#L522)（单函数级，`WasmCompilationUnit::ExecuteCompilation` 在 `validation_ == kMustValidate` 时调用）。属 docs 符号失效，本文按实测写。

2. **`docs/wasm/architecture.md:45` 的 `GenerateWasmCodeFromTurboshaftGraph` 不存在**。全树 0 命中。实测符号是 [`GenerateCodeFromTurboshaftGraph @ src/compiler/pipeline.cc:478`](../../../v8/src/compiler/pipeline.cc#L478)，且它是 JS（`:828`）、builtin（`:1794`）、wasm wrapper（`:2860`）、wasm 函数（`:3114`）四条路径**共用**的同一个函数。docs 把符号名写错，且「wasm 专属」的暗示也不准确。

3. **`docs/wasm/architecture.md:98` 的 `kMinimumSupertypeArraySize = 8` 与代码冲突**。实测 [`src/wasm/wasm-constants.h:244`](../../../v8/src/wasm/wasm-constants.h#L244) 为 `3`。该常量是 `supertypes[]` 数组的**最小预留长度**，不是「subtype 检查深度上限 8」；实际深度由 `WasmTypeInfo::supertypes_length` 决定。docs 的「depth 8 单次数组加载+比较」结论方向对（确实是无循环的常量偏移比较），但数值依据错。

4. **`docs/wasm/architecture.md:152` 的「10 GB」无依据**。该节标题写 10 GB，正文写 8 GB。实测 [`kFullGuardSize32 @ src/objects/backing-store.cc:39`](../../../v8/src/objects/backing-store.cc#L39) = `8 * GB`，`BackingStore::GetWasmReservationSize @ :75` 对 memory32（`has_guard_regions`）直接返回该值，没有「前后各加 guard 区」的额外预留。标题的 10 GB 无代码依据。

5. **`--wasm-custom-descriptors` 在默认配置下不可达**。它是 staged 特性（[`src/flags/feature-flags.h:182`](../../../v8/src/flags/feature-flags.h#L182)，默认 false，由 `--wasm-staging` 经 `DEFINE_WEAK_IMPLICATION` 打开，[`src/flags/flag-definitions.h:1992`](../../../v8/src/flags/flag-definitions.h#L1992)）；而 `wasm_custom_descriptors_permitted`（[`src/flags/flag-definitions.h:2198`](../../../v8/src/flags/flag-definitions.h#L2198)，默认 true）只是 Origin Trial 的紧急关闭开关，不代表特性开启。`docs/wasm/architecture.md:103` 把它写成 WasmObject 的常规行为，本文不写入主链路。

6. **`WasmNull` 的 64KB PROT_NONE 页依赖 `V8_STATIC_ROOTS_BOOL`**。[`src/wasm/wasm-objects.h:2188-2190`](../../../v8/src/wasm/wasm-objects.h#L2188-L2190) 的 `kSize = 64 * KB` 在 `#if V8_STATIC_ROOTS_BOOL || V8_STATIC_ROOTS_GENERATION_BOOL` 内；[`src/heap/read-only-heap.cc:211-215`](../../../v8/src/heap/read-only-heap.cc#L211-L215) 的 `RegisterCoveredMemory(wasm_null_, WasmNull::kSize)` 同样受该宏与 `trap_handler::IsTrapHandlerEnabled()` 双重保护。该宏由构建配置决定，本树无法确认目标构建是否开启。未开启时 `struct.get`/`struct.set` 对小字段偏移的隐式 null 检查会走显式分支（对照 [`src/compiler/wasm-gc-lowering.cc:38`](../../../v8/src/compiler/wasm-gc-lowering.cc#L38) 的 `null_check_strategy_` 选择）。

7. **`H-GC-TO-WASM` 的第二接触点未进 handoff 表**。契约把 `to` 定为 `WasmEngine::FlushLiftoffCode`；GC 侧实测有两个接触点（[`src/heap/heap.cc:1196`](../../../v8/src/heap/heap.cc#L1196) 的 FlushLiftoffCode、[`src/heap/mark-compact.cc:3100`](../../../v8/src/heap/mark-compact.cc#L3100) 的 SweepSegments）。本文按「同一 handoff 的主/辅接触点」写，未自创 anchor_id。若总控希望 `SweepSegments` 也进契约，需新增一条 handoff。

8. **wasm 的 Liftoff→Turboshaft 循环 OSR 是否存在，代码上倾向「不存在」但需运行时确认**。[`LiftoffCompiler::Loop @ src/wasm/baseline/liftoff-compiler.cc:1914`](../../../v8/src/wasm/baseline/liftoff-compiler.cc#L1914) 在 `dynamic_tiering()` 为真时**不发任何检查**（预算检查已在 `BrImpl` 覆盖），只有 `!dynamic_tiering()` 时才发 `StackCheck`；也就是说 normal tier-up 是「编完了下次调用才进」，不会中途换掉正在跑的循环。[`WasmOnStackReplace @ src/wasm/wasm-builtin-list.h:122`](../../../v8/src/wasm/wasm-builtin-list.h#L122) 与 [`kOSRTargetOffset @ src/wasm/wasm-constants.h:268`](../../../v8/src/wasm/wasm-constants.h#L268) 确实存在，但使用点都在 `for_debugging` 语境（[`src/wasm/wasm-debug.cc:887`](../../../v8/src/wasm/wasm-debug.cc#L887)、[`src/wasm/wasm-engine.cc:1759`](../../../v8/src/wasm/wasm-engine.cc#L1759) 的 GC 活代码扫描），是 **debug 态在不同 Liftoff 变体间跳**，不是热升级。二者是两件事，本文按此区分；「生产上是否还有别的 OSR 入口」本树读不出来。

9. **两个超大文件未逐 opcode 覆盖**。`src/wasm/turboshaft-graph-interface.cc`（9688 行）与 `src/wasm/baseline/liftoff-compiler.cc`（12070 行）都是 10k 量级，本文只按类声明、入口函数、关键回调与成本模型取锚点，未逐条指令覆盖「同一条 wasm op 在 Liftoff 与 Turboshaft 下的行为差异」。需要定点精读才能回答「某个 op 在两层是否有语义分叉」。

10. **`--wasm-opt` 的运行时可变性不可判定**。[`src/flags/flag-definitions.h:2202-2203`](../../../v8/src/flags/flag-definitions.h#L2202-L2203) 用 `DEFINE_DEBUG_BOOL(wasm_opt, true, ...)`，而 `DEFINE_DEBUG_BOOL` 在 `DEBUG` 构建是 `DEFINE_BOOL`（可写）、非 DEBUG 构建是 `DEFINE_BOOL_READONLY`（[`src/flags/flag-definitions.h:298-300`](../../../v8/src/flags/flag-definitions.h#L298-L300)）。本树看不出目标构建选了哪支，故「`--no-wasm-opt` 能否在发布构建里生效」不可判定；本文只写「默认 true」与「受 DEBUG 宏影响」。

11. **`--wasm-deopt` 的默认值随架构而异，易被误读**。[`src/flags/flag-definitions.h:2167-2172`](../../../v8/src/flags/flag-definitions.h#L2167-L2172)：PPC64 / S390X / MIPS64-BE 上是 `DEFINE_EXPERIMENTAL_FEATURE(wasm_deopt, ...)`（默认 false），其余架构（含 x64）是 `DEFINE_BOOL(wasm_deopt, true, ...)`。也就是说 WasmGC 的投机内联 + deopt 在 x64 上默认开启。本文按 x64 写，但 flag 表里标了这条架构差异，避免被读成「wasm deopt 是实验特性」。

12. **`WasmCompilationResult::for_debugging` 的双向性**。正常路径下 Liftoff 与 Turboshaft 各写各的 `for_debugging`；但 [`src/wasm/function-compiler.cc:129-136`](../../../v8/src/wasm/function-compiler.cc#L129-L136) 显式把 `for_debugging_` 回写到 Turbofan 结果上，注释说明「调试请求可能因 Liftoff bailout 而落到 Turbofan，此时仍要标记为调试码」。这导致 [`WasmCode::is_inspectable() @ src/wasm/wasm-code-manager.h:270`](../../../v8/src/wasm/wasm-code-manager.h#L270)（`is_liftoff() && for_debugging()`）会正确排除这种「Turboshaft 但标 debug」的码。本文在 §3.10 未展开这条，因为它属于调试流程（FLOW-12）的边界。
