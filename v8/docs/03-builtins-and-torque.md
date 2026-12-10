---
doc_id: FLOW-03
title: Builtins：Torque / CSA / C++ / 汇编
owner: flow-builtins
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/builtins/builtins-definitions.h：BUILTIN_LIST* 宏族的分层（TIER0 / TIER1 / BASE / FROM_TORQUE / INTL / TEMPORAL / DUMPLING / BYTECODE_HANDLERS / BASE_TIERING）与消费方"
  - "src/torque/：torque 编译器的 CLI 入口、CompileCurrentAst 的七个生成步骤、CSAGenerator 如何把 Torque CFG 降成 CodeStubAssembler 调用"
  - "src/gen/ 下 4 个目录（intl-wasm / intl-nowasm / nointl-wasm / nointl-nowasm）是什么，以及它们与 V8_USE_CHECKED_IN_GENERATED_HEADERS 的关系"
  - "src/builtins/*.tq（157 个）与 src/torque/ 的产出：'-tq-csa.cc/.h'、'-tq.cc'、builtin-definitions.h、interface-descriptors.inc 等"
  - "src/builtins/setup-builtins-internal.cc：SetupBuiltinsInternal 的三阶段（占位符 / 并行编译 / 替换重定位）"
  - "src/builtins/*.cc 的 TF_BUILTIN（CSA）与 BUILTIN（C++）两种写法；src/builtins/x64/builtins-x64.cc 的 Generate_*（平台汇编）"
  - "builtins 在启动期被编译 vs 从快照/embedded blob 反序列化的分叉点"
  - "三个样板：Array.prototype.map（Torque）、ArrayPrototypePop（TF_BUILTIN）、Builtins::Generate_InterpreterEntryTrampoline（x64 汇编）"
scope_out:
  - "后端指令选择 / 寄存器分配 / 指令发射（FLOW-06；本文只在 §3.6 与 §6 提交界）"
  - "runtime 函数（src/runtime/）的具体实现；本文只讲 builtin 在什么条件下把活交给 runtime"
  - "内置对象的方法语义本身（ECMAScript 规范层面，不在源码探索范围）"
  - "Torque 语言语法的完整教学（docs/torque/user-manual.md 已覆盖，本文只讲编译链路）"
  - "arm64 / ia32 / arm / mips64 / ppc / riscv / s390 / loong64 的 Generate_* 实现（仅一句话对照）"
entry_anchor: "BUILTIN_LIST_BASE_TIER0 @ src/builtins/builtins-definitions.h:82"
exit_anchor:  "Builtins::InitializeIsolateDataTables @ src/builtins/builtins.cc:448"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-BUILTINS"
    from: "Genesis / Isolate::Init 在 create_heap_objects 分支里要求现场编译 builtins"
    to:   "SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23"
  - peer: FLOW-01
    direction: in
    anchor_id: "H-PARSE-TO-BUILTIN"
    from: "脚本被当脚本编译时走的通用 Compiler 路径（builtins 不走这条路，见 §5）"
    to:   "Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-BUILTINS-TO-BACKEND"
    from: "Torque/CSA builtin 最终都变成一张 Turboshaft/TurboFan 图，交给同一条后端"
    to:   "CodeStubAssembler @ src/codegen/code-stub-assembler.h:71"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，无 d8 / torque / mksnapshot）：本文所有「会生成什么代码」「会不会命中 fast path」都是读代码推断"
  - "生成产物目录 out/<config>/gen/torque-generated/ 与 out/<config>/gen/builtins-generated/ 在本树不存在，只能由 BUILD.gn 的 outputs 列表与 src/torque 的 WriteFile 调用反推，路径本身标 unverifiable"
  - "无法用 --print-builtin-code / --dump-builtins-hashes-to-file / --turbo-profiling 观察真实产物"
  - "无法验证 v8_use_checked_in_generated_headers 在真实构建里取 true（它依赖 i18n+wasm+temporal+metagen+x64/arm64 等一长串条件），只能读 BUILD.gn 的表达式"
  - "无法验证 V8_ENABLE_GEARBOX / V8_ENABLE_EXPERIMENTAL_TSA_BUILTINS / V8_ENABLE_EXPERIMENTAL_TQ_TO_TSA 的实际开关状态，因此「TSA 变体是否被采用」无法给出事实结论"
  - "无法测量任何 builtin 的编译耗时或运行性能；本文不给性能数字"
open_questions:
  - "src/gen/intl-wasm/ 下的 5 个「checked-in」头由 Torque / metagen / bytecode builtins list generator 生成，但它们是否与当前 HEAD 的 src/ 完全一致无法验证——只有 tools/compare-checked-in-headers.py 在构建时能判定（本树无法运行）"
  - "mksnapshot 生成 embedded blob 的 .S/.cc 具体文件名与落点由 EmbeddedFileWriter 的 SetEmbeddedFile() 参数决定，调用点在 mksnapshot.cc，但实际路径字符串在运行期才拼出，本树读不到定值"
  - "docs/builtins/architecture.md 描述的 'Phase 2 并行编译' 里 TFH_TSA 一类并不存在：全树 grep 'TFH_TSA' 在 src/ 下 0 命中，只在 docs/ 出现（详见 §5 勘误 E7）"
  - "docs/torque/architecture.md 列出的 field-offsets.h / class-verifiers.{h,cc} / objects-printer.cc / objects-body-descriptors-inl.inc / bit-fields.h / *-tq-inl.inc 在 BUILD.gn 的 run_torque outputs 与 src/torque 的 WriteFile 调用里都找不到对应项（详见 §5 勘误 E8）"
  - "docs/torque/architecture.md 与 docs/codegen/code-stub-assembler.md 都用 *FromDSLAssembler 指代 Torque 生成的 CSA 类名，但 src/torque 全树 0 命中；本树实际类名是 TorqueGeneratedExportedMacrosAssembler 与每文件独立的 -tq-csa.h（详见 §5 勘误 E9）"
  - "docs/torque/architecture.md 把 PredeclarationVisitor 归到 predeclaration-visitor.{h,cc}，实际文件是 declaration-visitor.{h,cc}（详见 §5 勘误 E10）"
  - "docs/builtins/architecture.md 称 TFS 也可以由 Torque（builtin/macro）产生，但本树 Torque 只发射 TFC/TFC_TSA/TFJ/TFJ_TSA：checked-in 的 builtin-definitions.h 里 TFS 出现 0 次（详见 §5 勘误 E11）"
  - "Torque builtin 的 'transitioning' 关键字如何精确映射到 deopt 续延 builtin（ArrayMap 那 4 个 Continuation）需要读 cfg/instructions 全链路，本文只给到 .tq 侧锚点与 gen 侧产物名，未追到 Turboshaft 的 frame state 构造点"
---

## 1. 一句话总览

从 `src/builtins/builtins-definitions.h` 的一组 X-macro（入口是 `BUILTIN_LIST_BASE_TIER0`，聚合宏是 `BUILTIN_LIST`）出发，Torque（`src/torque/`，CLI 入口 `int main`）在**构建期**把 157 个 `src/builtins/*.tq` 降成 C++ `CodeStubAssembler` 源码（`*-tq-csa.cc`）并同时产出 builtin 清单头 `builtin-definitions.h`；同一份清单宏在**启动期**被 `SetupIsolateDelegate::SetupBuiltinsInternal` 二次展开，把 CPP / TFJ / TFC / TFS / TFH / BCH / ASM 七类分别路由到 `BuildAdaptor`、`BuildWithMacroAssembler`、`CompileJSLinkageCodeStubBuiltin` 等生成器，先铺 `PopulateWithPlaceholders` 解环、再交 `BuiltinCompilationScheduler` 并行编译、最后 `ReplacePlaceholders` 回填重定位；生成的机器码被 `Isolate::CreateAndSetEmbeddedBlob` 收进 embedded blob，等下一次启动走到 `Builtins::InitializeIsolateDataTables`（出口）时只是把 blob 里的指令地址填进 `IsolateData` 的 `builtin_entry_table_` / `builtin_tier0_entry_table_` 两张表。

跨的层：**代码生成层（Torque 编译器）→ 宏清单层（builtins-definitions.h）→ 启动期编译层（SetupBuiltinsInternal + Turbofan/Turboshaft pipeline）→ 后端层（FLOW-06 的 CodeAssembler job）→ 快照/blob 层（embedded blob + IsolateData 表）**。它不经过「解析 → 字节码」这条 JS 主线：`.tq` 不是 JS，Torque 也不产出字节码。

## 2. 时序图

### 2.1 构建期：`.tq` → C++ → 机器码

```mermaid
flowchart TD
    A["src/builtins/*.tq (157 个) + src/objects/*.tq (84 个)"] --> B["BUILD.gn: torque_files 列表"]
    B --> C["v8_executable('torque') → int main → WrappedMain"]
    C --> D["CompileCurrentAst: Predeclare → DeclarationVisitor → FinalizeAggregateTypes → VerifyCppLayouts"]
    D --> E["ImplementationVisitor::Visit(Builtin*) → InlineMacro → CFG"]
    E --> F["CSAGenerator::EmitGraph → EmitInstruction(CallRuntimeInstruction) ..."]
    F --> G["WriteFile: -tq-csa.cc / -tq-csa.h / -tq.cc"]
    D --> H["GenerateBuiltinDefinitionsAndInterfaceDescriptors → builtin-definitions.h + interface-descriptors.inc"]
    H --> I["src/builtins/builtins-definitions.h 的 #include (torque-generated/ 或 src/gen/intl-wasm/)"]
    G --> J["C++ 编译：TF_BUILTIN(...) 展开成 Generate_<Name>(CodeAssemblerState*)"]
    I --> K["启动期 SetupIsolateDelegate::SetupBuiltinsInternal"]
    J --> K
    K --> L["BuildWithMacroAssembler / BuildAdaptor / Compile*LinkageCodeStubBuiltin"]
    L --> M["Turboshaft BuiltinPipeline::OptimizeBuiltin + GenerateCode"]
    M --> N["Isolate::CreateAndSetEmbeddedBlob → embedded blob"]
```

### 2.2 启动期：两套路径（编译 or 反序列化）

```mermaid
sequenceDiagram
    participant Init as Isolate::Init
    participant SD as SetupIsolateDelegate
    participant SBI as SetupBuiltinsInternal
    participant Sch as BuiltinCompilationScheduler
    participant Emb as Isolate::CreateAndSetEmbeddedBlob
    participant Tbl as Builtins::InitializeIsolateDataTables

    Init->>Init: if (create_heap_objects) ... else ...
    alt create_heap_objects == true（mksnapshot / InitWithoutSnapshot）
        Init->>SD: SetupBuiltins(this, true)
        SD->>SBI: SetupBuiltinsInternal(isolate, true)
        SBI->>SBI: PopulateWithPlaceholders(isolate)
        SBI->>Sch: CompileJSLinkageCodeStubBuiltin / CompileCSLinkageCodeStubBuiltin
        Sch-->>SBI: install_generated_builtin（按 finalize_order 回主线程）
        SBI->>SBI: ReplacePlaceholders(isolate)
        SBI->>SBI: MarkInitialized()
        Init->>Emb: CreateAndSetEmbeddedBlob()
    else create_heap_objects == false（从快照反序列化）
        Init->>SD: SetupBuiltins(this, false)
        Note over SD: setup-isolate-deserialize.cc 里 CHECK_WITH_MSG(!compile_builtins)
        Init->>Init: StartupDeserializer::DeserializeIntoIsolate
    end
    Init->>Tbl: Builtins::InitializeIsolateDataTables(this)
    Tbl->>Tbl: EmbeddedData::InstructionStartOf(builtin) 填 builtin_entry_table_
    Tbl->>Tbl: 前 kLastTier0 项再拷进 builtin_tier0_entry_table_
```

## 3. 分阶段正文

### 3.1 阶段 A：宏族——一张清单喂 8 个消费方

**做什么**

`src/builtins/builtins-definitions.h` 不定义任何 builtin 实体，它只定义**一串参数个数不同的 X-macro**。每个宏的第一个参数位就是「这类 builtin 怎么实现」的钩子（`CPP` / `TFJ_TSA` / `TFJ` / `TFC_TSA` / `TFC` / `TFS` / `TFH` / `BCH_TSA` / `BCH` / `ASM`），文件头部的注释把每个钩子的语义、参数格式、linkage 逐条写死。清单本身按「tier」和「来源」切成互不重叠的几块：

- `BUILTIN_LIST_BASE_TIER0`：必须离 root register 近的少数几个（反优化入口、写屏障、部分 IC handler），只有 6 个参数位（没有 `TFJ_TSA` / `TFC_TSA` / `BCH*`）。
- `BUILTIN_LIST_BASE_TIER1`：其余手写 builtin，含 `AdaptorWithBuiltinExitFrame0..5`（C++ builtin 的跳板）。
- `BUILTIN_LIST_FROM_TORQUE`：**不在本文件里**，它由 Torque 生成后 `#include` 进来（见阶段 B/C）。
- `BUILTIN_LIST_INTL` / `BUILTIN_LIST_TEMPORAL` / `BUILTIN_LIST_DUMPLING`：条件编译块（`#ifdef V8_INTL_SUPPORT` 等）。
- `BUILTIN_LIST_BYTECODE_HANDLERS`：由 `src/gen/intl-wasm/bytecodes-builtins-list.h`（或 `builtins-generated/` 下的生成版）提供，按 `(V_TSA, V)` 两个钩子展开。
- `BUILTIN_LIST`：唯一的聚合宏，把上面 6 块按序拼起来。
- `BUILTIN_LIST_TIER0` / `BUILTIN_LIST_TIER1`：按 tier 聚合（注意 `TIER1` 里也包含 `BUILTIN_LIST_FROM_TORQUE`，所以 Torque builtin 全在 tier1）。
- `BUILTIN_LIST_C` / `_TFJ` / `_TFC` / `_TFS` / `_TFH` / `_BCH` / `_A`：**单种类投影**，做法是把 `BUILTIN_LIST` 的其它 9 个参数位全填 `IGNORE_BUILTIN`。

**关键锚点**

- `BUILTIN_LIST_BASE_TIER0` @ [src/builtins/builtins-definitions.h:82](../../../v8/src/builtins/builtins-definitions.h#L82)
- `BUILTIN_LIST_BASE_TIER1` @ [src/builtins/builtins-definitions.h:234](../../../v8/src/builtins/builtins-definitions.h#L234)
- `BUILTIN_LIST_FROM_TORQUE` @ [src/builtins/builtins-definitions.h:16](../../../v8/src/builtins/builtins-definitions.h#L16)
- `BUILTIN_LIST_BYTECODE_HANDLERS` @ [src/builtins/builtins-definitions.h:15](../../../v8/src/builtins/builtins-definitions.h#L15)
- `BUILTIN_LIST` @ [src/builtins/builtins-definitions.h:2044](../../../v8/src/builtins/builtins-definitions.h#L2044)
- `BUILTIN_LIST_TIER0` @ [src/builtins/builtins-definitions.h:2055](../../../v8/src/builtins/builtins-definitions.h#L2055)
- `BUILTIN_LIST_C` @ [src/builtins/builtins-definitions.h:2090](../../../v8/src/builtins/builtins-definitions.h#L2090)
- `BUILTIN_LIST_BASE_TIERING` @ [src/builtins/builtins-definitions.h:226](../../../v8/src/builtins/builtins-definitions.h#L226)
- `Builtins::Kind` @ [src/builtins/builtins.h:297](../../../v8/src/builtins/builtins.h#L297)（10 个 kind 的枚举）
- `Builtin` @ [src/builtins/builtins.h:59](../../../v8/src/builtins/builtins.h#L59)（`enum class Builtin : int32_t`，由 `BUILTIN_LIST(DEF_ENUM,...)` 展开）
- `Builtins::KindOf` @ [src/builtins/builtins.cc:544](../../../v8/src/builtins/builtins.cc#L544)
- `kBuiltinMetadata` @ [src/builtins/builtins.cc:127](../../../v8/src/builtins/builtins.cc#L127)（`consteval` 里由 `DECL_*` 宏生成整张元数据表）
- `kBuiltinNames` @ [src/builtins/builtins.cc:59](../../../v8/src/builtins/builtins.cc#L59)（所有名字拼成一个 `.rodata` 字符串块）
- `kCppBuiltinEntries` @ [src/builtins/builtins.cc:52](../../../v8/src/builtins/builtins.cc#L52)
- `BUILTIN_LIST_C` @ [src/codegen/external-reference-table.cc:222](../../../v8/src/codegen/external-reference-table.cc#L222)（C++ builtin 地址进外部引用表）
- `BUILTIN_LIST_C` @ [src/logging/runtime-call-stats.h:528](../../../v8/src/logging/runtime-call-stats.h#L528)（每个 C++ builtin 一个 RCS 计数器）
- `BUILTIN_LIST` @ [src/builtins/builtins-descriptors.h:74](../../../v8/src/builtins/builtins-descriptors.h#L74)
- `BUILTIN_LIST` @ [src/codegen/interface-descriptors-inl.h:909](../../../v8/src/codegen/interface-descriptors-inl.h#L909)
- `BUILTIN_LIST` @ [src/builtins/setup-builtins-internal.cc:577](../../../v8/src/builtins/setup-builtins-internal.cc#L577)（第一次展开：不建 job 的那批）
- `BUILTIN_LIST` @ [src/builtins/setup-builtins-internal.cc:580](../../../v8/src/builtins/setup-builtins-internal.cc#L580)（第二次展开：建 job 的那批）

**为什么这么设计**

三个约束把「注册表」这个选项排除掉了：

1. **`enum class Builtin` 必须是编译期常量**。`Builtins::kBuiltinCount` 是 `constexpr`，`IsolateData` 里 `builtin_entry_table_[Builtins::kBuiltinCount]` 是定长数组成员，`IsBuiltinId` / `ToInt` 全是 `constexpr`。如果改成运行期注册，`IsolateData` 就无法定长，root-relative 的 `kRootRegister` 寻址偏移也算不出来。
2. **元数据必须零动态初始化**。`builtins.cc` 用 `consteval` lambda 分两跳构造 `kBuiltinMetadata`：先用 `sizeof(#Name)` 存长度，再用一次前缀和把长度换成字节偏移（为了绕开 MSVC 的 `/constexpr:steps` 上限），最后 `CHECK(offset + 1 == sizeof(kBuiltinNames))`。这条路径只有宏展开能做——宏能看到每个条目的字面名字。
3. **一次声明、多处投影、必须保证顺序一致**。同一份清单要被投影成：`Builtin` 枚举（`DEF_ENUM`）、kind 元数据（`DECL_*`）、名字表（`DEF_NAME`）、C++ builtin 地址表（`DEF_CPP_ADDR`）、C++ 前向声明（`FORWARD_DECLARE`）、`Generate_*` 声明（`DECLARE_ASM` / `DECLARE_TF` / `DECLARE_TS`）、接口描述符（`DEFINE_TFJ_TSA_INTERFACE_DESCRIPTOR`）、RCS 计数器（`CALL_BUILTIN_COUNTER`）。任何一处顺序偏移都会让 builtin id 与代码对不上；宏是唯一能保证「同一顺序展开 N 次」的机制。注意 `BUILTIN_LIST_DUMPLING` 与 bytecode handler 被刻意排在最后，`static_assert(kBytecodeHandlersAreSortedLast)` 就是这条顺序契约的守卫。

**常见误解**

最容易搞反的是：**`BUILTIN_LIST_FROM_TORQUE` 的名字是反的**——它看起来像是「本文件定义、导出给 Torque」，实际是「**Torque 生成、本文件引入**」。所以 [`builtins-definitions.h:23`](../../../v8/src/builtins/builtins-definitions.h#L23) 那段 `#ifdef V8_USE_CHECKED_IN_GENERATED_HEADERS` 是二选一：要么 `#include "src/gen/intl-wasm/builtin-definitions.h"`，要么 `#include "torque-generated/builtin-definitions.h"`。改了 `.tq` 后如果走的是 checked-in 分支而没重跑生成，编译器看到的是**旧清单**——这会表现成「builtin 明明写了却报 `undefined symbol`」，而不是语法错误。

### 3.2 阶段 B：Torque 在构建期把 `.tq` 变成 C++

**做什么**

`torque` 是一个**独立可执行文件**（`v8_executable("torque")`，源码只有 `src/torque/torque.cc` 一个文件，其余逻辑在 `torque_base` 静态库里）。它的 `main` 只做一件事：转调 `WrappedMain`。`WrappedMain` 解析 `-o <dir>`、`-v8-root <dir>`、`-m32`、`-annotate-ir`、`-torque-dwarf`、`-kythe-inline-metadata`、`-layout-json`、`-use-cpp-layouts`、`-output-tsa` 等开关，把剩余参数当 `.tq` 文件收进列表（非 `.tq` 直接 `OS::Abort()`），然后调 `CompileTorque`。

`CompileCurrentAst` 是真正的流水线，顺序固定：

1. `PredeclarationVisitor::Predeclare` + `ResolvePredeclarations`（两步，让类型声明的书写顺序无关）；
2. `DeclarationVisitor::Visit`（解析宏 / builtin / runtime / intrinsic / constant 签名）；
3. `TypeOracle::FinalizeAggregateTypes`（算字段偏移、对象大小，允许类字段互相引用）；
4. `VerifyCppLayouts`（若给了 metagen 的 `layouts.json`，把 Torque 类布局和 C++ `V8_OBJECT` 逐字段比对）；
5. `ImplementationVisitor`：`GenerateInstanceTypes` → `BeginGeneratedFiles` → `VisitAllDeclarables` → `GenerateBuiltinDefinitionsAndInterfaceDescriptors` → `GenerateBitFields` → `GenerateClassDefinitions` → `GenerateClassDebugReaders` → `GenerateEnumVerifiers` → `GenerateExportedMacrosAssembler` → `GenerateCSATypes` → `EndGeneratedFiles` → `GenerateImplementation`。

其中与 builtins 直接相关的两步：

- **`Visit(Builtin*)`**：把 Torque 的 `builtin` / `javascript builtin` 注释成 `TF_BUILTIN(<Name>, CodeStubAssembler) { ... }` 写进该 `.tq` 文件对应的 `-tq-csa.cc`。也就是说 **Torque 产出的就是手写 CSA 的同一种 C++ 形态**，不是另一种中间语言。Torque 的 `Builtin::Kind` 只有三态 `{kStub, kFixedArgsJavaScript, kVarArgsJavaScript}`，分别对应清单里的 `TFC`、`TFJ`（固定参数）、`TFJ`（可变参数，参数位写 `kDontAdaptArgumentsSentinel`）。
- **`GenerateBuiltinDefinitionsAndInterfaceDescriptors`**：产出 `builtin-definitions.h`（`BUILTIN_LIST_FROM_TORQUE` 的全部条目）与 `interface-descriptors.inc`（给没有自定义描述符的 Torque builtin 自动生成 `Name##Descriptor`）。

Torque CFG 到 C++ 的降级在 `CSAGenerator::EmitGraph` / 一系列 `EmitInstruction` 重载里：`CallCsaMacroInstruction` → 直接内联的 C++ 调用；`CallBuiltinInstruction` → `CallBuiltinPointer` / `CallStub`；`CallRuntimeInstruction` → `CodeStubAssembler(state_).CallRuntime(Runtime::k<Name>, ...)`；`BranchInstruction` → `CodeAssemblerParameterizedLabel` + `Goto`。`EmitSourcePosition` 负责把 `.tq` 里的源位置写成 CSA 的 source position，这是后面能单步调试 Torque 生成的代码的前提。

**关键锚点**

- `v8_executable("torque")` @ [BUILD.gn:8699](../../../v8/BUILD.gn#L8699)
- `torque_base` @ [BUILD.gn:7600](../../../v8/BUILD.gn#L7600)
- `torque_files` @ [BUILD.gn:2273](../../../v8/BUILD.gn#L2273)
- `run_torque` @ [BUILD.gn:2826](../../../v8/BUILD.gn#L2826)
- `destination_folder` @ [BUILD.gn:2855](../../../v8/BUILD.gn#L2855)
- `filetq` @ [BUILD.gn:2876](../../../v8/BUILD.gn#L2876)
- `int main` @ [src/torque/torque.cc:104](../../../v8/src/torque/torque.cc#L104)
- `WrappedMain` @ [src/torque/torque.cc:22](../../../v8/src/torque/torque.cc#L22)
- `CompileTorque` @ [src/torque/torque-compiler.cc:174](../../../v8/src/torque/torque-compiler.cc#L174)
- `CompileCurrentAst` @ [src/torque/torque-compiler.cc:54](../../../v8/src/torque/torque-compiler.cc#L54)
- `ImplementationVisitor` @ [src/torque/implementation-visitor.h:449](../../../v8/src/torque/implementation-visitor.h#L449)
- `ImplementationVisitor::Visit` @ [src/torque/implementation-visitor.cc:649](../../../v8/src/torque/implementation-visitor.cc#L649)
- `ImplementationVisitor::InlineMacro` @ [src/torque/implementation-visitor.cc:356](../../../v8/src/torque/implementation-visitor.cc#L356)
- `ImplementationVisitor::GenerateBuiltinDefinitionsAndInterfaceDescriptors` @ [src/torque/implementation-visitor.cc:3735](../../../v8/src/torque/implementation-visitor.cc#L3735)
- `ImplementationVisitor::GenerateImplementation` @ [src/torque/implementation-visitor.cc:1897](../../../v8/src/torque/implementation-visitor.cc#L1897)
- `ImplementationVisitor::GenerateClassDefinitions` @ [src/torque/implementation-visitor.cc:4274](../../../v8/src/torque/implementation-visitor.cc#L4274)
- `ImplementationVisitor::GenerateBitFields` @ [src/torque/implementation-visitor.cc:4056](../../../v8/src/torque/implementation-visitor.cc#L4056)
- `ImplementationVisitor::GenerateExportedMacrosAssembler` @ [src/torque/implementation-visitor.cc:4358](../../../v8/src/torque/implementation-visitor.cc#L4358)
- `ImplementationVisitor::GenerateInstanceTypes` @ [src/torque/instance-type-generator.cc:388](../../../v8/src/torque/instance-type-generator.cc#L388)
- `CSAGenerator` @ [src/torque/csa-generator.h:14](../../../v8/src/torque/csa-generator.h#L14)
- `CSAGenerator::EmitGraph` @ [src/torque/csa-generator.cc:18](../../../v8/src/torque/csa-generator.cc#L18)
- `CSAGenerator::EmitInstruction` @ [src/torque/csa-generator.cc:713](../../../v8/src/torque/csa-generator.cc#L713)（`CallRuntimeInstruction`）
- `CSAGenerator::EmitInstruction` @ [src/torque/csa-generator.cc:525](../../../v8/src/torque/csa-generator.cc#L525)（`CallBuiltinInstruction`）
- `Builtin::Kind` @ [src/torque/declarable.h:500](../../../v8/src/torque/declarable.h#L500)
- `TorqueGeneratedExportedMacrosAssembler` @ [src/torque/implementation-visitor.cc:4391](../../../v8/src/torque/implementation-visitor.cc#L4391)
- `V8_ENABLE_EXPERIMENTAL_TQ_TO_TSA` @ [BUILD.gn:1755](../../../v8/BUILD.gn#L1755)

**为什么这么设计**

核心取舍是**「Torque 只是 C++ 的生成器，不是第二套后端」**。Torque 生成的 `-tq-csa.cc` 与手写 `builtins-array-gen.cc` 长得完全一样（都是 `TF_BUILTIN`），意味着两者共用：同一个 `CodeStubAssembler` API、同一条 Turbofan 图构造、同一条 Turboshaft 优化与后端。代价是 Torque 不能表达 CSA 表达不了的东西（比如直接内联汇编），收益是**新增一个 builtin 不需要新增任何后端知识**。

第二个取舍是**宏内联而非函数调用**：`macro` 在 Torque 里一律内联（`InlineMacro`），递归 `macro` 直接被报错拒绝，需要递归就必须写成 `builtin`。这让 Torque 的 `macro` 等价于 CSA 的零成本抽象，但也意味着 `.tq` 的编译产物体积会随宏使用量膨胀。

第三个取舍是**清单显式列举**：`torque_files` 是 BUILD.gn 里一份手写列表（246 条，其中 157 条来自 `src/builtins/`），不是 glob。所以**新增一个 `.tq` 文件必须同时改 BUILD.gn**；只放文件不列表，文件会被静默忽略。

**常见误解**

「Torque 是运行期编译器 / 是解释器」——完全反了。Torque 是**构建期 AOT 编译器**，运行期没有任何 Torque 代码；V8 进程里读不到 `.tq` 文件。第二个常见误解是「`-tq.cc` 里放的是 CSA 代码」：`-tq.cc` 放的是**堆对象布局相关的 C++ 定义**（`class_definition_ccfile`），CSA 代码在 `-tq-csa.cc`，两者同源不同文件。

### 3.3 阶段 C：`src/gen/` 下的 4 个目录到底是什么（必须先自己看）

**做什么**

`src/gen/` **不是生成产物的落点，而是「生成产物被提交进仓库」的存放处**。`src/gen/README.md` 开头就写明：这些是 committed generated files，不要手改。目录结构是「配置名 → 该配置下需要的生成头」，而不是「按生成器分类」：

| 目录 | 内容 | 说明 |
|---|---|---|
| `intl-wasm/` | `builtin-definitions.h`、`class-forward-declarations.h`、`interface-descriptors.inc`、`bytecodes-builtins-list.h`、`instance-types.h`、`static-roots.h`（6 个） | 唯一一个放了「非 static-roots」生成头的配置 |
| `intl-nowasm/` | 只有 `static-roots.h` | |
| `nointl-wasm/` | 只有 `static-roots.h` | |
| `nointl-nowasm/` | 只有 `static-roots.h` | |

四个目录名 = 两个正交开关（`V8_INTL_SUPPORT` × `V8_ENABLE_WEBASSEMBLY`）的四种组合。`static-roots.h` 是唯一四份齐全的，因为 static roots 的读偏移量随 i18n/wasm 改变；其余 5 个生成头只对「intl+wasm」这一种最常见配置提交了副本。

README 的表格给出了**每个文件的生成者**，这是理解这些头来源的关键：`<config>/static-roots.h` ← `mksnapshot`；`intl-wasm/builtin-definitions.h` / `class-forward-declarations.h` / `interface-descriptors.inc` ← **Torque**；`intl-wasm/bytecodes-builtins-list.h` ← **bytecode builtins list generator**；`intl-wasm/instance-types.h` ← **metagen**。也就是说：**同一个目录里混了 4 个不同生成器的产物**，只是它们恰好都按配置分目录。

引入动机在提交历史里：`926303f3a4d`（2026-10-14，`[metagen] Check in generated files to unblock the build graph`）说明「~1000 个 cpp 目标以前被 run_torque 堵在构建图后面；改为提交生成文件，检测到不一致时让构建失败」。这解释了为什么是「check-in + verify」而不是「每次都生成」。

生效方式是**编译期二选一**：`v8_use_checked_in_generated_headers`（BUILD.gn 里的 `declare_args` 表达式，要求 i18n + wasm + temporal + metagen + 非 drumbrake + 非 TSA 实验 + x64/arm64 同时成立）为真时，`defines += [ "V8_USE_CHECKED_IN_GENERATED_HEADERS" ]`；随后：

- [`src/builtins/builtins-definitions.h:23`](../../../v8/src/builtins/builtins-definitions.h#L23) 的 `#ifdef` 选 `src/gen/intl-wasm/builtin-definitions.h` 还是 `torque-generated/builtin-definitions.h`；
- [`src/builtins/bytecodes-builtins-list.h:12`](../../../v8/src/builtins/bytecodes-builtins-list.h#L12) 用同一宏选 `src/gen/intl-wasm/bytecodes-builtins-list.h` 还是 `builtins-generated/bytecodes-builtins-list.h`；
- [`src/roots/static-roots.h:10`](../../../v8/src/roots/static-roots.h#L10) 按 `V8_ENABLE_WEBASSEMBLY` / `V8_INTL_SUPPORT` 选四份之一（**这个不受 `V8_USE_CHECKED_IN_GENERATED_HEADERS` 控制**，因为 static roots 只有 checked-in 版本）。

**一致性靠构建期 verify 而不是生成期保证**：BUILD.gn 里有一张 `[generated, checked-in]` 配对表，`checked_in_generated_headers_action` 模板把每一对传给 `tools/compare-checked-in-headers.py`，该脚本在不一致时 `sys.exit(1)`。

**关键锚点**

- `static-roots.h` @ src/gen/README.md:8
- `builtin-definitions.h` @ src/gen/README.md:9
- `bytecodes-builtins-list.h` @ src/gen/README.md:12
- `instance-types.h` @ src/gen/README.md:13
- `ArrayMap` @ [src/gen/intl-wasm/builtin-definitions.h:64](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L64)
- `ArrayMapLoopContinuation` @ [src/gen/intl-wasm/builtin-definitions.h:63](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L63)
- `BUILTIN_LIST_BYTECODE_HANDLERS` @ [src/gen/intl-wasm/bytecodes-builtins-list.h:15](../../../v8/src/gen/intl-wasm/bytecodes-builtins-list.h#L15)
- `V8_USE_CHECKED_IN_GENERATED_HEADERS` @ [src/builtins/builtins-definitions.h:23](../../../v8/src/builtins/builtins-definitions.h#L23)
- `V8_USE_CHECKED_IN_GENERATED_HEADERS` @ [src/builtins/bytecodes-builtins-list.h:12](../../../v8/src/builtins/bytecodes-builtins-list.h#L12)
- `v8_use_checked_in_generated_headers` @ [BUILD.gn:604](../../../v8/BUILD.gn#L604)
- `checked_in_generated_headers_action` @ [BUILD.gn:3209](../../../v8/BUILD.gn#L3209)
- `generate_bytecode_builtins_list` @ [BUILD.gn:3165](../../../v8/BUILD.gn#L3165)
- `V8_ENABLE_WEBASSEMBLY` @ [src/roots/static-roots.h:10](../../../v8/src/roots/static-roots.h#L10)
- `instance-types.h` @ [src/objects/instance-types-gen.h:42](../../../v8/src/objects/instance-types-gen.h#L42)（规则：`torque-generated/instance-types.h` 与 `metagen/instance-types.h` 二选一）

**为什么这么设计**

「check-in 生成头」只有一个目的：**把 `run_torque` 从关键路径上摘掉**。原来任何 cpp 目标都 `deps` 到 `:run_torque`，而 `run_torque` 又要先编出 `torque` 可执行文件，形成「构建图前 40 秒无事可做」。check-in 之后，编译可以立刻开始，`run_torque` 只在 verify/regenerate 目标里跑。代价是**双份真相**：仓库里同时存在「`.tq` 源码」和「由它生成的 `.h`」，两者可能漂移，所以必须有 verify 动作把漂移变成**显式构建失败**而不是静默错误。

注意这个机制不是「替代 Torque」：`static-roots.h` 由 `mksnapshot` 生成，本来就无法在编译前生成（需要先有能跑的 V8），所以它一直是 check-in 的；`builtin-definitions.h` 等则是 2026-10 才加入 check-in 名单的。

**常见误解**

两个都很常见：

1. 「`src/gen/` 就是 `out/gen/` 的副本」——不是。`src/gen/` 是**上游仓库里的 4 个配置快照**，`out/<config>/gen/` 才是**本次构建的产物目录**（`torque-generated/`、`builtins-generated/`、`metagen/` 三个子目录都在那儿）。两者只有在 `v8_use_checked_in_generated_headers` 为真、且内容恰好一致时才等价，一致性由 verify 步骤而不是目录结构保证。
2. 「`src/gen/` 里 4 个目录是 4 种架构 / 4 种优化等级」——不是。它们是 `intl`×`wasm` 两个**功能开关**的 4 种组合，与 CPU 架构、与 debug/release 都无关。

### 3.4 阶段 D：启动期编译——三阶段解环

**做什么**

`SetupIsolateDelegate::SetupBuiltins` 是**链接期二选一的虚函数实现**：`setup-isolate-full.cc` 版本在 `compile_builtins == true` 时调 `SetupBuiltinsInternal`（并在 DEBUG 下额外调 `DebugEvaluate::VerifyTransitiveBuiltins`）否则 `CHECK(snapshot_available())` 直接返回；`setup-isolate-deserialize.cc` 版本则对 `compile_builtins == true` 直接 `CHECK_WITH_MSG(!compile_builtins, "Builtin compilation supported only in mksnapshot")`——**也就是说：带 `setup-isolate-deserialize.cc` 的二进制（正式版 d8/node）根本没有编译 builtins 的能力，只有 mksnapshot 有**。

`SetupBuiltinsInternal` 的三阶段：

- **Phase 1 `PopulateWithPlaceholders`**：为 `kFirst..kLast` 每个 builtin 建一个极小的占位 `Code`（`BuildPlaceholder`：`Move(kJavaScriptCallCodeStartRegister, Smi::zero()); Call(...)`），并把 builtin id 写进 `Code`。目的写在注释里：「支持 builtin 之间的循环引用」——`InterpreterEntryTrampoline` 要调 `CompileLazy`、IC handler 之间互相跳，此时对方还没编好，只能先指向占位符。
- **Phase 2 两次展开 `BUILTIN_LIST`**：刻意分成「不建 job 的」与「建 job 的」两批。第一批是 `BUILD_CPP_WITHOUT_JOB`（`BuildAdaptor`）、`BUILD_TFJ_TSA_WITHOUT_JOB`、`BUILD_TFC_TSA_WITHOUT_JOB`、`BUILD_ASM_WITHOUT_JOB`（`BuildWithMacroAssembler`），全部主线程同步完成；第二批 `BUILD_TFJ_WITH_JOB` / `BUILD_TFC_WITH_JOB` / `BUILD_TFS_WITH_JOB` / `BUILD_TFH_WITH_JOB` / `BUILD_BCH_WITH_JOB` / `BUILD_BCH_TSA_WITH_JOB` 走 `CompileJSLinkageCodeStubBuiltin` / `CompileCSLinkageCodeStubBuiltin` / `CompileBytecodeHandler`，把 job 交给 `BuiltinCompilationScheduler`。**为什么必须分批**：注释说明「并发生成 builtin 时堆分配必须确定」，把主线程生成的项混在中间会破坏确定性。
- **Phase 3 `ReplacePlaceholders`**：遍历每个 builtin 的 `RelocInfo`（`CODE_TARGET` / `RELATIVE_CODE_TARGET` / `FULL_EMBEDDED_OBJECT` / `COMPRESSED_EMBEDDED_OBJECT` 四种模式），把指向占位符的目标改写成最终 `instruction_start()`。这是「先铺假地址、后打真地址」的代价。

编译产物落点：`add builtins` 循环把 `generated_builtins[]` 逐个 `AddBuiltin` 进 isolate 的 builtins 表，再 `MarkInitialized()`。整批完成后 `Isolate::Init` 调 `CreateAndSetEmbeddedBlob` 把指令流收成 embedded blob。

`Compile*LinkageCodeStubBuiltin` 的实际编译在 `src/compiler/pipeline.cc`：`CodeAssemblerTurboshaftCompilationJob` 的 `EmplacePipeline` 里构造 `turboshaft::PipelineData`（`TurboshaftPipelineKind::kCSA`），`ExecuteJobImpl` 做 `ComputeScheduledGraph` → `BuiltinPipeline::CreateGraphFromTurbofan` → `OptimizeBuiltin` → `GenerateCode`。**注意：名字里带 Turbofan，实际优化与发射走的是 Turboshaft 的 `BuiltinPipeline`**；`NewJSLinkageCodeStubBuiltinCompilationJob` 与 `NewBytecodeHandlerCompilationJob` 都返回 `CodeAssemblerTurboshaftCompilationJob`。

**关键锚点**

- `SetupIsolateDelegate::SetupBuiltins` @ [src/init/setup-isolate-full.cc:23](../../../v8/src/init/setup-isolate-full.cc#L23)
- `SetupIsolateDelegate::SetupBuiltins` @ [src/init/setup-isolate-deserialize.cc:20](../../../v8/src/init/setup-isolate-deserialize.cc#L20)
- `SetupIsolateDelegate::SetupHeap` @ [src/init/setup-isolate-full.cc:14](../../../v8/src/init/setup-isolate-full.cc#L14)
- `create_heap_objects` @ [src/init/setup-isolate.h:27](../../../v8/src/init/setup-isolate.h#L27)
- `SetupBuiltinsInternal` @ [src/init/setup-isolate.h:43](../../../v8/src/init/setup-isolate.h#L43)
- `SetupIsolateDelegate::SetupBuiltinsInternal` @ [src/builtins/setup-builtins-internal.cc:470](../../../v8/src/builtins/setup-builtins-internal.cc#L470)
- `PopulateWithPlaceholders` @ [src/builtins/setup-builtins-internal.cc:404](../../../v8/src/builtins/setup-builtins-internal.cc#L404)
- `ReplacePlaceholders` @ [src/builtins/setup-builtins-internal.cc:418](../../../v8/src/builtins/setup-builtins-internal.cc#L418)
- `BuildPlaceholder` @ [src/builtins/setup-builtins-internal.cc:163](../../../v8/src/builtins/setup-builtins-internal.cc#L163)
- `BuildAdaptor` @ [src/builtins/setup-builtins-internal.cc:251](../../../v8/src/builtins/setup-builtins-internal.cc#L251)
- `BuildWithMacroAssembler` @ [src/builtins/setup-builtins-internal.cc:185](../../../v8/src/builtins/setup-builtins-internal.cc#L185)
- `BuildWithTurboshaftAssemblerJS` @ [src/builtins/setup-builtins-internal.cc:274](../../../v8/src/builtins/setup-builtins-internal.cc#L274)
- `BuildWithTurboshaftAssemblerCS` @ [src/builtins/setup-builtins-internal.cc:306](../../../v8/src/builtins/setup-builtins-internal.cc#L306)
- `CompileJSLinkageCodeStubBuiltin` @ [src/builtins/setup-builtins-internal.cc:289](../../../v8/src/builtins/setup-builtins-internal.cc#L289)
- `CompileCSLinkageCodeStubBuiltin` @ [src/builtins/setup-builtins-internal.cc:326](../../../v8/src/builtins/setup-builtins-internal.cc#L326)
- `CompileBytecodeHandler` @ [src/builtins/setup-builtins-internal.cc:372](../../../v8/src/builtins/setup-builtins-internal.cc#L372)
- `BUILD_TFJ_WITH_JOB` @ [src/builtins/setup-builtins-internal.cc:519](../../../v8/src/builtins/setup-builtins-internal.cc#L519)
- `BUILD_ASM_WITHOUT_JOB` @ [src/builtins/setup-builtins-internal.cc:565](../../../v8/src/builtins/setup-builtins-internal.cc#L565)
- `GetProfileForBuiltin` @ [src/builtins/setup-builtins-internal.cc:80](../../../v8/src/builtins/setup-builtins-internal.cc#L80)
- `BuiltinCompilationScheduler` @ [src/compiler/code-assembler.h:461](../../../v8/src/compiler/code-assembler.h#L461)
- `CodeAssemblerTurboshaftCompilationJob` @ [src/compiler/pipeline.cc:2465](../../../v8/src/compiler/pipeline.cc#L2465)
- `TurboshaftPipelineKind::kCSA` @ [src/compiler/pipeline.cc:2495](../../../v8/src/compiler/pipeline.cc#L2495)
- `Pipeline::NewJSLinkageCodeStubBuiltinCompilationJob` @ [src/compiler/pipeline.cc:2559](../../../v8/src/compiler/pipeline.cc#L2559)
- `Pipeline::NewBytecodeHandlerCompilationJob` @ [src/compiler/pipeline.cc:2576](../../../v8/src/compiler/pipeline.cc#L2576)
- `ComputeInitialGraphHash` @ [src/compiler/pipeline.cc:2082](../../../v8/src/compiler/pipeline.cc#L2082)
- `setup_delegate_->SetupBuiltins` @ [src/execution/isolate.cc:6483](../../../v8/src/execution/isolate.cc#L6483)（`compile_builtins = true` 分支）
- `setup_delegate_->SetupBuiltins` @ [src/execution/isolate.cc:6496](../../../v8/src/execution/isolate.cc#L6496)（`compile_builtins = false` 分支）
- `CreateAndSetEmbeddedBlob` @ [src/execution/isolate.cc:6494](../../../v8/src/execution/isolate.cc#L6494)
- `concurrent_builtin_generation` @ [src/flags/flag-definitions.h:1317](../../../v8/src/flags/flag-definitions.h#L1317)（默认 false）

**为什么这么设计**

三阶段的本质是**用占位符把「互相引用」这张有环图强行变成 DAG**。没有 Phase 1，`InterpreterEntryTrampoline` 编译时需要 `CompileLazy` 的地址，而 `CompileLazy` 还没编——只能死锁或要求拓扑序，而 builtin 之间的引用不是 DAG。

Phase 2 的「main-thread 先做完一批」也是被迫的：`BuiltinCompilationScheduler` 只允许后台线程做纯计算（图优化 + 寄存器分配 + 发射），**禁止后台线程在 V8 堆上分配**；`BuildAdaptor` / `BuildWithMacroAssembler` 都要 `Factory::CodeBuilder(...).Build()`（堆分配），所以只能主线程。`--concurrent-builtin-generation` 打开时 `Isolate::Init` 还会临时建一个 `OptimizingCompileDispatcher` 并 `set_finalize(false)`，把 finalize 收回到主线程按 `finalize_order` 执行——**为了快照的 bit-for-bit 确定性**。

Phase 3 的存在说明「占位符」不是零成本的：它让每个 builtin 多一次重定位表扫描，换来的是完全不要求编译顺序。

**常见误解**

「builtins 是运行期第一次调用时才编译的」——反了。builtins 在**启动期（严格说是 mksnapshot 里）一次性全编**，正式版进程只做反序列化；懒编译（`Runtime_CompileLazy`）针对的是**JS 函数的字节码**，不是 builtins。第二个误解是「`setup-isolate-full.cc` 和 `-deserialize.cc` 是同一份代码的两个编译配置」：它们是**两个不同的实现文件，链接期二选一**（`setup-isolate.h` 的注释明确写了 "There are two implementations to choose from at link time"），deserialize 版对编译请求是 `CHECK` 失败而不是退化。

### 3.5 阶段 E：进 blob、进表——builtin 的地址最后落在哪

**做什么**

编译完成的 `Code` 对象先挂在 isolate 的 builtins 表（`builtin_table_`，存 `Code` 的 tagged 指针）。`Isolate::CreateAndSetEmbeddedBlob` 把这些指令流收成一块 off-heap 区域，`EmbeddedData` 提供 `InstructionStartOf(builtin)` 按 builtin id 取指令首地址。

下一次启动走的是另一条路：`Isolate::Init` 的 `create_heap_objects == false` 分支里，`SetupBuiltins(this, false)` 什么也不做（deserialize 版甚至是 `CHECK`），`StartupDeserializer` 把 heap 读回来；然后无论哪条路径，都会在末尾调 `Builtins::InitializeIsolateDataTables`：

1. 对 `kFirst..kLast`：`isolate_data->builtin_entry_table()[i] = embedded_data.InstructionStartOf(builtin_id)`。注意这里有 `DCHECK(!code->has_instruction_stream())`——**走到这一步时 builtin 的 Code 已经没有独立指令流了，全部在 blob 里**。
2. 对 `kFirst..kLastTier0`：把 `builtin_entry_table_` 与 `builtin_table_` 的前若干项再拷进 `builtin_tier0_entry_table_` 与 `builtin_tier0_table_`。tier0 的意义是「离 root register 足够近，可以用 root-relative 短调用」，所以它是**表的前缀**（`IsTier0(builtin) = builtin <= kLastTier0`），不是另一个枚举。

`V8_ENABLE_GEARBOX` 会在这段里插一脚：同一条目有两个变体时，`builtin_id` 从 `code(i)->builtin_id()` 重新取（`_Generic` / `_ISX`），表项指向被选中的那个。

此外还有几个「按名字/按 id 查」的辅助面：`Builtins::name(builtin)` 用 `kBuiltinMetadata[].name_offset` 索引 `kBuiltinNames`；`Builtins::Lookup(pc)` 先试 `EmbeddedData::TryLookupCode` 再线性扫 `code(builtin_ix)->contains(pc)`；`SandboxingModeOf` / `EntrypointTagFor` 都按 `KindOf` 分支；`EmitCodeCreateEvents` 为每个 builtin 发一条 `CodeCreateEvent`（bytecode handler 那条还额外解出 `Bytecode` 与 `OperandScale`）。

**关键锚点**

- `Builtins::InitializeIsolateDataTables` @ [src/builtins/builtins.cc:448](../../../v8/src/builtins/builtins.cc#L448)
- `Builtins::InitializeIsolateDataTables` @ [src/execution/isolate.cc:6531](../../../v8/src/execution/isolate.cc#L6531)
- `EmbeddedData` @ [src/snapshot/embedded/embedded-data.h:55](../../../v8/src/snapshot/embedded/embedded-data.h#L55)
- `EmbeddedData::InstructionStartOf` @ [src/snapshot/embedded/embedded-data.h:140](../../../v8/src/snapshot/embedded/embedded-data.h#L140)
- `CreateAndSetEmbeddedBlob` @ [src/execution/isolate.cc:5826](../../../v8/src/execution/isolate.cc#L5826)
- `builtin_entry_table_` @ [src/execution/isolate-data.h:500](../../../v8/src/execution/isolate-data.h#L500)
- `builtin_tier0_entry_table_` @ [src/execution/isolate-data.h:406](../../../v8/src/execution/isolate-data.h#L406)
- `BuiltinEntrySlotOffset` @ [src/execution/isolate-data.h:165](../../../v8/src/execution/isolate-data.h#L165)（tier0 走另一套 offset，证明两张表是并列而非同一张）
- `Builtins::IsTier0` @ [src/builtins/builtins.h:262](../../../v8/src/builtins/builtins.h#L262)
- `kBuiltinTier0Count` @ [src/builtins/builtins.h:153](../../../v8/src/builtins/builtins.h#L153)
- `kAllBuiltinsAreIsolateIndependent` @ [src/builtins/builtins.h:443](../../../v8/src/builtins/builtins.h#L443)
- `Builtins::MarkInitialized` @ [src/builtins/builtins.h:463](../../../v8/src/builtins/builtins.h#L463)
- `Builtins::name` @ [src/builtins/builtins.cc:289](../../../v8/src/builtins/builtins.cc#L289)
- `Builtins::EmitCodeCreateEvents` @ [src/builtins/builtins.cc:474](../../../v8/src/builtins/builtins.cc#L474)
- `SandboxingModeOf` @ [src/builtins/builtins.cc:596](../../../v8/src/builtins/builtins.cc#L596)
- `Builtins::HasJSLinkage` @ [src/builtins/builtins.cc:284](../../../v8/src/builtins/builtins.cc#L284)
- `Welcome` 占位：`Builtins::TearDown` @ [src/builtins/builtins.cc:172](../../../v8/src/builtins/builtins.cc#L172)
- `WriteEmbeddedFile` @ [src/snapshot/mksnapshot.cc:194](../../../v8/src/snapshot/mksnapshot.cc#L194)
- `Isolate::Init` @ [src/execution/isolate.cc:6149](../../../v8/src/execution/isolate.cc#L6149)
- `Isolate::InitWithoutSnapshot` @ [src/execution/isolate.cc:5935](../../../v8/src/execution/isolate.cc#L5935)
- `reorder_builtins` @ [src/flags/flag-definitions.h:1616](../../../v8/src/flags/flag-definitions.h#L1616)

**为什么这么设计**

关键事实是 `kAllBuiltinsAreIsolateIndependent = true`（`static_assert` 在 `IsIsolateIndependent` 里守着）：**builtin 的机器码里不允许含任何 isolate 特定数据**。这条约束一旦成立，同一份机器码可以被所有 isolate 共享，于是可以放进 embedded blob（甚至直接编进二进制的 `.text`）、可以逐字节比较、可以 hash。于是 `InitializeIsolateDataTables` 才可能只是「把 blob 里的偏移填进每 isolate 的表」——O(表大小) 的 memcpy 级操作，不需要重新编译。

`kBuiltinMetadata` 用「名字拼成一个 `.rodata` 字符串块 + 前缀和算偏移」而不是「每项一个 `const char*`」，注释给出的理由是「让 `.rodata` 无动态重定位」：指针需要重定位，偏移不需要。同理 `kCppBuiltinEntries` 单独放 `.data.rel.ro`，因为只有 C++ builtin 的入口地址需要重定位。

**常见误解**

「`builtin_table` 和 `builtin_entry_table` 是同一张表」——不是。`builtin_table_` 存 `Code` 对象的 tagged 指针（GC 可见、可被 `IsBuiltinHandle` 用地址区间判定），`builtin_entry_table_` 存**裸指令地址**（跳过 `Code` 头，直接可 `call`）。`InitializeIsolateDataTables` 的 `DCHECK(!has_instruction_stream())` 正是在断言这两张表的分离：表项指向 blob，Code 对象不带自己的指令流。

### 3.6 阶段 F：三个样板打通

#### F.1 样板一：`Array.prototype.map`（Torque）

**做什么**

`src/builtins/array-map.tq` 里定义了 5 个 builtin：4 个 deopt 续延（`ArrayMapPreLoopLazyDeoptContinuation` / `ArrayMapLoopEagerDeoptContinuation` / `ArrayMapLoopLazyDeoptContinuation`，都是 `javascript builtin`）+ 1 个主干 `ArrayMap` + 1 个 stub-linkage 的 `ArrayMapLoopContinuation`（`transitioning builtin`，非 javascript → 落到 `TFC`）。`ArrayMap` 本体很短：`RequireObjectCoercible` → `ToObject_Inline` → `GetLengthProperty` → 检查 `arguments[0]` 可调用 → 若 `IsArraySpeciesProtectorCellInvalid()` 走 `SlowSpeciesCreate`，否则把 receiver cast 成 `FastJSArrayForRead`、len cast 成 `Smi`，进 `FastArrayMap`；`FastArrayMap` 里用 `NewFastJSArrayForReadWitness` 做元素种类 witness、`Recheck()` 检测 map 变化、`LoadElementNoHole` 命中空洞走 `FoundHole` 标 `skippedElements`、`Call(context, callbackfn, ...)` 调回调、`vector.StoreResult` 累积；任何一步 bailout 会 `vector.CreateJSArray(k)` 造一个半成品数组并在 `Bailout` 标签里接着走慢路径 `ArrayMapLoopContinuation`。

产物侧：Torque 把它写成 `TFJ(ArrayMap, kDontAdaptArgumentsSentinel)` 与 `TFC(ArrayMapLoopContinuation, ArrayMapLoopContinuation)`，落在 checked-in 的 [`src/gen/intl-wasm/builtin-definitions.h:63-64`](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L63-L64)。安装点在 `Genesis::InitializeGlobal`：`SimpleInstallFunction(isolate_, proto, "map", Builtin::kArrayMap, 1, kDontAdapt)` → `SimpleCreateFunction`（`DCHECK(Builtins::HasJSLinkage(call))`）→ `CreateFunctionForBuiltinWithoutPrototype`。也就是说 **`map` 这个属性值是一个「SFI 的 builtin_id 直接指向 kArrayMap」的 JSFunction**，没有字节码。

**关键锚点**

- `ArrayMap` @ src/builtins/array-map.tq:259
- `FastArrayMap` @ src/builtins/array-map.tq:221
- `ArrayMapLoopContinuation` @ src/builtins/array-map.tq:62
- `NewVector` @ src/builtins/array-map.tq:208
- `NewFastJSArrayForReadWitness` @ src/objects/js-array.tq:411
- `FastCreateDataProperty` @ src/builtins/base.tq:2114
- `ArrayMap` @ [src/gen/intl-wasm/builtin-definitions.h:64](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L64)
- `ArrayMapLoopContinuation` @ [src/gen/intl-wasm/builtin-definitions.h:63](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L63)
- `Builtin::kArrayMap` @ [src/init/bootstrapper.cc:2407](../../../v8/src/init/bootstrapper.cc#L2407)
- `SimpleInstallFunction` @ [src/init/bootstrapper.cc:930](../../../v8/src/init/bootstrapper.cc#L930)
- `SimpleCreateFunction` @ [src/init/bootstrapper.cc:592](../../../v8/src/init/bootstrapper.cc#L592)
- `CreateFunctionForBuiltinWithoutPrototype` @ [src/init/bootstrapper.cc:498](../../../v8/src/init/bootstrapper.cc#L498)
- `CreateSharedFunctionInfoForBuiltin` @ [src/init/bootstrapper.cc:416](../../../v8/src/init/bootstrapper.cc#L416)
- `Factory::NewSharedFunctionInfoForBuiltin` @ [src/heap/factory.cc:4437](../../../v8/src/heap/factory.cc#L4437)
- `Genesis::InitializeGlobal` @ [src/init/bootstrapper.cc:2052](../../../v8/src/init/bootstrapper.cc#L2052)

**为什么要两套路径**

`FastArrayMap` 的 `Recheck()` / witness 结构说明 Torque 的 fast path 是**乐观的、可撤销的**：它假设「元素种类不变、length 不变、无空洞或空洞可记录」。任一假设失效就 `goto PrepareBailout`，把已经算好的部分物化成数组再交给通用循环。这样设计的好处是不需要在 fast path 里逐元素做 map 检查（一次 witness 检查覆盖整段），代价是必须有 3 个 deopt 续延 builtin 来支持「回调里触发 GC/改变数组后重新进入」。

**常见误解**

「Torque 写的 `map` 就是最终执行的代码」——不完全是。TurboFan 的 `JSCallReducer` 里有 `case Builtin::kArrayMap: return ReduceArrayMap(node, shared)`，它用一个 `IteratingArrayBuiltinReducerAssembler` 把整个 `map` 调用**展开成 OptimizedJS 图里的循环**（`ForZeroUntil(original_length).Do(...)`，含 `CheckBounds(kMaxFastArrayLength)`、`MaybeInsertMapChecks`、`MaybeSkipHole`），Torque 的 `ArrayMap` 反而只在未优化/未命中时执行。所以看到 `map` 的行为要分三层：未优化走 Torque builtin，优化后走 reducer 展开的图，两者语义必须一致（reducer 里的 `MapLoopLazyFrameState` / `MapPreLoopLazyFrameState` 就是为了让 deopt 能回到 Torque 的续延 builtin）。

#### F.2 样板二：`ArrayPrototypePop`（`TF_BUILTIN` / CSA）

**做什么**

`src/builtins/builtins-array-gen.cc` 里 `TF_BUILTIN(ArrayPrototypePop, CodeStubAssembler)`。宏展开（[`builtins-utils-gen.h:31`](../../../v8/src/builtins/builtins-utils-gen.h#L31)）做了三件事：定义一个 `ArrayPrototypePopAssembler : public CodeStubAssembler` 类（带强类型的 `Parameter<T>(Descriptor::ParameterIndices)`）、定义 `void Builtins::Generate_ArrayPrototypePop(compiler::CodeAssemblerState* state)`、把 `Generate##Name##Impl` 的签名留给你写函数体。函数体里 `UncheckedParameter<Int32T>(Descriptor::kJSActualArgumentsCount)` 取实参个数、`Parameter<Context>(Descriptor::kContext)` 取上下文、`CodeStubArguments args(this, argc)` 建实参视图、`args.GetReceiver()` 取 `this`，然后 `BranchIfFastJSArray(receiver, context, &fast, &runtime)` 二分。

注意它的清单声明是 `TFJ(ArrayPrototypePop, kDontAdaptArgumentsSentinel)`——**JS linkage，但实现是 CSA**。这正好说明「linkage」与「实现语言」是两个正交维度：`TFJ` 说的是「怎么被 JS 调用」（参数在栈上、`rdi`=closure、`rsi`=context、`rax`=argc），`TF_BUILTIN` 说的是「怎么被写出来」（用 CSA 的 Node 图 API）。

`BranchIfFastJSArray` 本身是 Torque 的 `@export macro`（在 `base.tq` 里），由 `ImplementationVisitor::GenerateExportedMacrosAssembler` 生成 `TorqueGeneratedExportedMacrosAssembler` 类，而 `CodeStubAssembler` **继承**它（`code-stub-assembler.h` 里 `public TorqueGeneratedExportedMacrosAssembler`，并 `#include "torque-generated/exported-macros-assembler.h"`）。所以 [`builtins-array-gen.cc:294`](../../../v8/src/builtins/builtins-array-gen.cc#L294) 那一行 `BranchIfFastJSArray(...)` 是**手写 CSA 调用 Torque 生成的宏**——这是两种实现互相渗透的最直接证据。

**关键锚点**

- `TF_BUILTIN` @ [src/builtins/builtins-utils-gen.h:31](../../../v8/src/builtins/builtins-utils-gen.h#L31)
- `TS_BUILTIN` @ [src/builtins/builtins-utils-gen.h:60](../../../v8/src/builtins/builtins-utils-gen.h#L60)
- `Builtins::Generate_` @ [src/builtins/builtins-utils-gen.h:52](../../../v8/src/builtins/builtins-utils-gen.h#L52)
- `ArrayPrototypePop` @ [src/builtins/builtins-array-gen.cc:276](../../../v8/src/builtins/builtins-array-gen.cc#L276)
- `ArrayBuiltinsAssembler` @ [src/builtins/builtins-array-gen.h:16](../../../v8/src/builtins/builtins-array-gen.h#L16)
- `CodeStubAssembler` @ [src/codegen/code-stub-assembler.h:71](../../../v8/src/codegen/code-stub-assembler.h#L71)
- `CodeStubAssembler::HandleBreakOnNode` @ [src/codegen/code-stub-assembler.cc:97](../../../v8/src/codegen/code-stub-assembler.cc#L97)
- `CodeStubArguments` @ [src/codegen/code-stub-assembler.h:5243](../../../v8/src/codegen/code-stub-assembler.h#L5243)
- `CodeAssembler::Parameter` @ [src/compiler/code-assembler.h:757](../../../v8/src/compiler/code-assembler.h#L757)
- `CodeAssembler::CallRuntime` @ [src/compiler/code-assembler.h:1417](../../../v8/src/compiler/code-assembler.h#L1417)
- `ArrayPrototypePop` @ [src/builtins/builtins-definitions.h:640](../../../v8/src/builtins/builtins-definitions.h#L640)
- `BranchIfFastJSArray` @ src/builtins/base.tq:2065
- `BranchIfFastJSArray` @ [src/builtins/builtins-array-gen.cc:294](../../../v8/src/builtins/builtins-array-gen.cc#L294)
- `torque-generated/exported-macros-assembler.h` @ [src/codegen/code-stub-assembler.h:49](../../../v8/src/codegen/code-stub-assembler.h#L49)
- `TorqueGeneratedExportedMacrosAssembler` @ [src/codegen/code-stub-assembler.h:73](../../../v8/src/codegen/code-stub-assembler.h#L73)
- `TorqueGeneratedExportedMacrosAssembler` @ [src/torque/implementation-visitor.cc:4391](../../../v8/src/torque/implementation-visitor.cc#L4391)

**为什么这么设计**

`TF_BUILTIN` 这层宏解决的是**类型安全 + 描述符绑定**：`Descriptor = Builtin_##Name##_InterfaceDescriptor` 把清单里的参数位（`kReceiver` / `kJSActualArgumentsCount` ...）变成编译期枚举，`Parameter<T>(Descriptor::kXxx)` 的 `T` 与 `Descriptor` 的类型由 `interface-descriptors.inc` / `builtins-descriptors.h` 生成的 `DEFINE_RESULT_AND_PARAMETERS` 保证一致。手写 `Parameter<Object>(3)` 这种魔数在 V8 里被彻底淘汰了。

`ArrayPrototypePop` 用 `TFJ` + CSA 而不是纯 Torque，是「性能 vs 可读性」的取舍：pop 需要手写元素种类分支与 `LoadAndUntagToWord32ObjectField` 之类的紧凑序列，用 CSA 能精确控制节点数量；而 `map` 的慢路径逻辑复杂、要贴规范注释，用 Torque 更划算。

**常见误解**

「`TF_BUILTIN` 是 TurboFan 的 builtin，所以会被 TurboFan 内联」——两处都不对。第一，它不叫 TurboFan builtin 是因为「由 TurboFan 编译」而只是因为历史命名（现在编译走 Turboshaft 的 `BuiltinPipeline`，`TurboshaftPipelineKind::kCSA`）。第二，**builtin 本身不会被 JS 优化器的通用内联器内联**：`SharedFunctionInfo::GetInlineability` 里 `if (HasBuiltinId()) return kIsBuiltin;` 明确拒绝，注释写着「Built-in functions are handled by the JSCallReducer」——也就是说内联 builtin 的唯一途径是 reducer 认识这个 builtin id（`kArrayMap`、`kArrayShift`、`kDateNow` 都在 `js-call-reducer.cc` 的 switch 里）。

#### F.3 样板三：`Builtins::Generate_InterpreterEntryTrampoline`（x64 汇编）

**做什么**

这是 `ASM(InterpreterEntryTrampoline, JSTrampoline)` 类 builtin，实现在 `src/builtins/x64/builtins-x64.cc`，函数头注释先列出进入时的寄存器约定：`rdi` = 被调 JSFunction、`rdx` = new.target/generator、`rsi` = context、`rbp` = caller fp、`rsp` 指向返回地址。函数体依次：

1. `AssertInSandboxedExecutionMode()`；
2. 从 closure 取 `shared_function_info_`，`ResetSharedFunctionInfoAge`；
3. `GetSharedFunctionInfoBytecodeOrBaseline(...)` 同时给出 `compile_lazy` 与 `is_baseline` 两个出口——**字节码可能已被 flush，那时必须进 `CompileLazy`**；
4. `V8_ENABLE_SANDBOX` 下用 `LoadParameterCountFromJSDispatchTable` 校验参数个数，防止攻击者替换 bytecode/dispatch handle 造成签名不匹配（注释里写清了威胁模型）；
5. `LoadFeedbackCell` / `LoadFeedbackVectorFromCell`，非 JITLESS 时 `ResetFeedbackVectorOsrUrgency` + `incl(invocation_count_)`；
6. `FrameScope frame_scope(masm, StackFrame::MANUAL)` 手工搭 interpreter frame：push rbp、`movq(rbp, rsp)`、push context / target / argc、push bytecode array / tagged bytecode offset / feedback vector；
7. 从 `BytecodeArray::frame_size_` 算 frame 大小，做栈溢出检查（`StackLimitAsOperand` + `j(carry, &stack_overflow)`），然后循环 push `undefined` 填满 register file；
8. `do_dispatch` 处把 `interpreter_dispatch_table_address` 载进 `kInterpreterDispatchTableRegister`，用 bytecode offset 索引取出 handler 地址放进 `kJavaScriptCallCodeStartRegister`，`RecordComment("--- InterpreterEntryPC point ---")`，然后 `call(kJavaScriptCallCodeStartRegister)`。

第 8 步就是 builtin 与 bytecode handler 的接缝：**trampoline 自己不含任何字节码语义，它只是「建帧 → 查表 → call」**。

**关键锚点**

- `Builtins::Generate_InterpreterEntryTrampoline (x64)` @ [src/builtins/x64/builtins-x64.cc:1208](../../../v8/src/builtins/x64/builtins-x64.cc#L1208)
- `InterpreterEntryTrampoline` @ [src/builtins/builtins-definitions.h:384](../../../v8/src/builtins/builtins-definitions.h#L384)
- `JSEntry` @ [src/builtins/builtins-definitions.h:356](../../../v8/src/builtins/builtins-definitions.h#L356)
- `Builtins::Generate_Adaptor (x64)` @ [src/builtins/x64/builtins-x64.cc:44](../../../v8/src/builtins/x64/builtins-x64.cc#L44)
- `Generate_InterpreterEnterBytecode` @ [src/builtins/x64/builtins-x64.cc:1886](../../../v8/src/builtins/x64/builtins-x64.cc#L1886)
- `Builtins::Generate_InterpreterEnterAtBytecode (x64)` @ [src/builtins/x64/builtins-x64.cc:2028](../../../v8/src/builtins/x64/builtins-x64.cc#L2028)
- `kInterpreterDispatchTableRegister` @ [src/builtins/x64/builtins-x64.cc:1368](../../../v8/src/builtins/x64/builtins-x64.cc#L1368)
- `kJSFunctionRegister` @ [src/codegen/x64/register-x64.h:442](../../../v8/src/codegen/x64/register-x64.h#L442)
- `kContextRegister` @ [src/codegen/x64/register-x64.h:443](../../../v8/src/codegen/x64/register-x64.h#L443)
- `kJavaScriptCallTargetRegister` @ [src/codegen/x64/register-x64.h:452](../../../v8/src/codegen/x64/register-x64.h#L452)
- `Interpreter::SetBytecodeHandler` @ [src/interpreter/interpreter.cc:109](../../../v8/src/interpreter/interpreter.cc#L109)
- `Interpreter::Initialize` @ [src/interpreter/interpreter.cc:334](../../../v8/src/interpreter/interpreter.cc#L334)
- `IGNITION_HANDLER` @ [src/interpreter/interpreter-generator.cc:46](../../../v8/src/interpreter/interpreter-generator.cc#L46)
- `GenerateBytecodeHandler` @ [src/interpreter/interpreter-generator.cc:3674](../../../v8/src/interpreter/interpreter-generator.cc#L3674)
- `DECLARE_ASM` @ [src/builtins/builtins.h:680](../../../v8/src/builtins/builtins.h#L680)

**为什么必须是手写汇编**

三个理由都能在代码里看到：

1. **它要手工搭帧**。`StackFrame::MANUAL` 的含义就是「这个函数的帧不是由 CSA/编译器生成的 prologue 建的」；frame 布局必须与 `InterpreterFrameConstants` 精确对齐，因为解释器 handler 会用 `Operand(rbp, InterpreterFrameConstants::kBytecodeArrayFromFp)` 这种硬编码偏移去读。用 CSA 生成会让布局受编译器调度影响。
2. **它要控制一个精确的 PC 点**。`RecordComment("--- InterpreterEntryPC point ---")` 之后立刻 `SetInterpreterEntryReturnPCOffset(masm->pc_offset())`，这个 offset 被 OSR / 栈遍历 / CET shadow stack 使用；kDefault 与 kForProfiling 两个版本在这里 `CHECK_EQ(interpreter_entry_return_pc_offset().value(), masm->pc_offset())`，**要求两者在这点之前逐字节相同**，否则 builtin 不可互换。
3. **它是所有 JS 调用的汇合点**，寄存器分配不能有任何自由度：入口寄存器由 `kJSFunctionRegister` / `kContextRegister` / `kJavaScriptCallArgCountRegister` / `kJavaScriptCallNewTargetRegister` 固定，任何「先搬到 callee-saved 再算」的方案都会破坏调用约定。

对照 arm64：同样的函数在 `src/builtins/arm64/builtins-arm64.cc`，寄存器换名（`x1` closure、`x27` context），帧布局与 dispatch 逻辑同构。arm64 版本的注释与 x64 一一对应，这也是判断「某个 builtin 是否真的架构无关」的快速方法：**只有 `src/builtins/<arch>/builtins-<arch>.cc` 里存在 `Generate_X` 的才是 ASM builtin**。

**常见误解**

「`InterpreterEntryTrampoline` 就是字节码 handler 的入口，所以它就是第一个字节码 handler」——不是。它是**一次性的引导桩**：建好帧、跳到「当前 offset 对应的那个 handler」，之后 handler 之间互相跳（`InterpreterEnterAtBytecode` / `InterpreterEnterAtNextBytecode` 负责从 deopt 或 OSR 回来时重新入表），trampoline 本身在稳态下不再被执行。另一个误解是「它只做 dispatch，所以很便宜」：它每次都要 push 整个 register file（按 `frame_size_` 循环），这是 V8 里少数几个 O(frame_size) 的桩。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `BUILTIN_LIST_BASE_TIER0` | [`src/builtins/builtins-definitions.h:82`](../../../v8/src/builtins/builtins-definitions.h#L82) | tier0 清单入口（本文 entry anchor） |
| 2 | `BUILTIN_LIST_BASE_TIER1` | [`src/builtins/builtins-definitions.h:234`](../../../v8/src/builtins/builtins-definitions.h#L234) | tier1 手写 builtin，含 `AdaptorWithBuiltinExitFrame*` |
| 3 | `BUILTIN_LIST_FROM_TORQUE` | [`src/builtins/builtins-definitions.h:16`](../../../v8/src/builtins/builtins-definitions.h#L16) | Torque 生成、本文件引入的清单块 |
| 4 | `BUILTIN_LIST_BYTECODE_HANDLERS` | [`src/builtins/builtins-definitions.h:15`](../../../v8/src/builtins/builtins-definitions.h#L15) | bytecode handler 清单（由 gen 头提供） |
| 5 | `BUILTIN_LIST` | [`src/builtins/builtins-definitions.h:2044`](../../../v8/src/builtins/builtins-definitions.h#L2044) | 唯一聚合宏，拼 6 块 |
| 6 | `BUILTIN_LIST_TIER0` | [`src/builtins/builtins-definitions.h:2055`](../../../v8/src/builtins/builtins-definitions.h#L2055) | 按 tier 聚合（tier0 只含 BASE_TIER0） |
| 7 | `BUILTIN_LIST_C` | [`src/builtins/builtins-definitions.h:2090`](../../../v8/src/builtins/builtins-definitions.h#L2090) | 单种类投影：其余 9 位填 `IGNORE_BUILTIN` |
| 8 | `BUILTIN_LIST_BASE_TIERING` | [`src/builtins/builtins-definitions.h:226`](../../../v8/src/builtins/builtins-definitions.h#L226) | 分层优化入口 builtin（Maglev/TurboFan job 启动） |
| 9 | `Builtin` | [`src/builtins/builtins.h:59`](../../../v8/src/builtins/builtins.h#L59) | `enum class Builtin : int32_t`，由 `DEF_ENUM` 宏生成 |
| 10 | `Builtins::Kind` | [`src/builtins/builtins.h:297`](../../../v8/src/builtins/builtins.h#L297) | 10 个实现种类的枚举 |
| 11 | `Builtins::KindOf` | [`src/builtins/builtins.cc:544`](../../../v8/src/builtins/builtins.cc#L544) | 从 `kBuiltinMetadata` 查 kind |
| 12 | `kBuiltinMetadata` | [`src/builtins/builtins.cc:127`](../../../v8/src/builtins/builtins.cc#L127) | `consteval` 构造的定长元数据表（8 字节/项） |
| 13 | `kBuiltinNames` | [`src/builtins/builtins.cc:59`](../../../v8/src/builtins/builtins.cc#L59) | 全部名字拼成的 `.rodata` 字符串块 |
| 14 | `kCppBuiltinEntries` | [`src/builtins/builtins.cc:52`](../../../v8/src/builtins/builtins.cc#L52) | 仅 C++ builtin 的入口地址表（需重定位） |
| 15 | `Builtins::kBuiltinCount` | [`src/builtins/builtins.h:150`](../../../v8/src/builtins/builtins.h#L150) | `constexpr` 总数，`IsolateData` 定长数组依赖它 |
| 16 | `Builtins::InitializeIsolateDataTables` | [`src/builtins/builtins.cc:448`](../../../v8/src/builtins/builtins.cc#L448) | 填 `builtin_entry_table_` 与 tier0 表（本文 exit anchor） |
| 17 | `Builtins::TearDown` | [`src/builtins/builtins.cc:172`](../../../v8/src/builtins/builtins.cc#L172) | 只把 `initialized_` 归 false |
| 18 | `Builtins::MarkInitialized` | [`src/builtins/builtins.h:463`](../../../v8/src/builtins/builtins.h#L463) | 编译/反序列化两条路径共用的收尾 |
| 19 | `Builtins::IsTier0` | [`src/builtins/builtins.h:262`](../../../v8/src/builtins/builtins.h#L262) | tier0 是表前缀，不是独立枚举 |
| 20 | `kBuiltinTier0Count` | [`src/builtins/builtins.h:153`](../../../v8/src/builtins/builtins.h#L153) | tier0 条目数（`builtin_tier0_entry_table_` 长度） |
| 21 | `kAllBuiltinsAreIsolateIndependent` | [`src/builtins/builtins.h:443`](../../../v8/src/builtins/builtins.h#L443) | 全部 builtin 与 isolate 无关，这是能进 blob 的前提 |
| 22 | `BUILTIN_LIST_C` | [`src/codegen/external-reference-table.cc:222`](../../../v8/src/codegen/external-reference-table.cc#L222) | C++ builtin 地址进外部引用表 |
| 23 | `BUILTIN_LIST_C` | [`src/logging/runtime-call-stats.h:528`](../../../v8/src/logging/runtime-call-stats.h#L528) | 每个 C++ builtin 一个 RCS 计数器 |
| 24 | `BUILTIN_LIST` | [`src/builtins/builtins-descriptors.h:74`](../../../v8/src/builtins/builtins-descriptors.h#L74) | 生成每个 builtin 的 InterfaceDescriptor |
| 25 | `BUILTIN_LIST` | [`src/codegen/interface-descriptors-inl.h:909`](../../../v8/src/codegen/interface-descriptors-inl.h#L909) | 生成描述符 key 与寄存器映射 |
| 26 | `v8_executable("torque")` | [`BUILD.gn:8699`](../../../v8/BUILD.gn#L8699) | torque 可执行目标，源码仅 torque.cc |
| 27 | `torque_base` | [`BUILD.gn:7600`](../../../v8/BUILD.gn#L7600) | torque 的静态库目标（其余 60 个文件） |
| 28 | `torque_files` | [`BUILD.gn:2273`](../../../v8/BUILD.gn#L2273) | 手写清单（246 条，157 条来自 src/builtins） |
| 29 | `run_torque` | [`BUILD.gn:2826`](../../../v8/BUILD.gn#L2826) | 跑 torque 的 action 模板 |
| 30 | `destination_folder` | [`BUILD.gn:2855`](../../../v8/BUILD.gn#L2855) | `$target_gen_dir/torque-generated$suffix` |
| 31 | `filetq` | [`BUILD.gn:2876`](../../../v8/BUILD.gn#L2876) | `.tq` → `-tq` 名字改写，决定产物文件名 |
| 32 | `int main` | [`src/torque/torque.cc:104`](../../../v8/src/torque/torque.cc#L104) | torque 进程入口，仅转调 `WrappedMain` |
| 33 | `WrappedMain` | [`src/torque/torque.cc:22`](../../../v8/src/torque/torque.cc#L22) | 解析 `-o` / `-v8-root` / `-annotate-ir` 等开关 |
| 34 | `CompileTorque` | [`src/torque/torque-compiler.cc:174`](../../../v8/src/torque/torque-compiler.cc#L174) | 读文件并进 `CompileCurrentAst` |
| 35 | `CompileCurrentAst` | [`src/torque/torque-compiler.cc:54`](../../../v8/src/torque/torque-compiler.cc#L54) | 七步流水线本体 |
| 36 | `ImplementationVisitor` | [`src/torque/implementation-visitor.h:449`](../../../v8/src/torque/implementation-visitor.h#L449) | Torque → C++ 的主 visitor |
| 37 | `ImplementationVisitor::Visit` | [`src/torque/implementation-visitor.cc:649`](../../../v8/src/torque/implementation-visitor.cc#L649) | 把 `builtin` 写成 `TF_BUILTIN(...)` |
| 38 | `ImplementationVisitor::InlineMacro` | [`src/torque/implementation-visitor.cc:356`](../../../v8/src/torque/implementation-visitor.cc#L356) | `macro` 无条件内联，递归被拒绝 |
| 39 | `ImplementationVisitor::GenerateBuiltinDefinitionsAndInterfaceDescriptors` | [`src/torque/implementation-visitor.cc:3735`](../../../v8/src/torque/implementation-visitor.cc#L3735) | 产出 `builtin-definitions.h` 与 `interface-descriptors.inc` |
| 40 | `ImplementationVisitor::GenerateImplementation` | [`src/torque/implementation-visitor.cc:1897`](../../../v8/src/torque/implementation-visitor.cc#L1897) | 逐文件写 `-tq-csa.cc/.h` 与 `-tq.cc` |
| 41 | `ImplementationVisitor::GenerateClassDefinitions` | [`src/torque/implementation-visitor.cc:4274`](../../../v8/src/torque/implementation-visitor.cc#L4274) | 产出 `class-forward-declarations.h` |
| 42 | `ImplementationVisitor::GenerateBitFields` | [`src/torque/implementation-visitor.cc:4056`](../../../v8/src/torque/implementation-visitor.cc#L4056) | 产出 `bit-field-asserts.cc` |
| 43 | `ImplementationVisitor::GenerateExportedMacrosAssembler` | [`src/torque/implementation-visitor.cc:4358`](../../../v8/src/torque/implementation-visitor.cc#L4358) | `@export macro` → `TorqueGeneratedExportedMacrosAssembler` |
| 44 | `ImplementationVisitor::GenerateInstanceTypes` | [`src/torque/instance-type-generator.cc:388`](../../../v8/src/torque/instance-type-generator.cc#L388) | 产出 `instance-types.h`（metagen 关闭时） |
| 45 | `CSAGenerator` | [`src/torque/csa-generator.h:14`](../../../v8/src/torque/csa-generator.h#L14) | Torque CFG → CSA C++ 的发射器 |
| 46 | `CSAGenerator::EmitGraph` | [`src/torque/csa-generator.cc:18`](../../../v8/src/torque/csa-generator.cc#L18) | 逐 block 发 `CodeAssemblerParameterizedLabel` |
| 47 | `CSAGenerator::EmitInstruction` | [`src/torque/csa-generator.cc:713`](../../../v8/src/torque/csa-generator.cc#L713) | `CallRuntimeInstruction` → `CodeStubAssembler::CallRuntime` |
| 48 | `CSAGenerator::EmitInstruction` | [`src/torque/csa-generator.cc:525`](../../../v8/src/torque/csa-generator.cc#L525) | `CallBuiltinInstruction` → `CallBuiltinPointer` |
| 49 | `Builtin::Kind` | [`src/torque/declarable.h:500`](../../../v8/src/torque/declarable.h#L500) | Torque 侧只有 `kStub` / `kFixedArgsJavaScript` / `kVarArgsJavaScript` |
| 50 | `TorqueGeneratedExportedMacrosAssembler` | [`src/torque/implementation-visitor.cc:4391`](../../../v8/src/torque/implementation-visitor.cc#L4391) | 生成类的真实名字（不是 docs 说的 `*FromDSLAssembler`） |
| 51 | `static-roots.h` | `src/gen/README.md:8` | 四份齐全，生成者是 mksnapshot |
| 52 | `builtin-definitions.h` | `src/gen/README.md:9` | checked-in 副本，生成者是 Torque |
| 53 | `bytecodes-builtins-list.h` | `src/gen/README.md:12` | 生成者是 bytecode builtins list generator |
| 54 | `instance-types.h` | `src/gen/README.md:13` | 生成者是 metagen |
| 55 | `ArrayMap` | [`src/gen/intl-wasm/builtin-definitions.h:64`](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L64) | Torque 生成的 `TFJ(ArrayMap, ...)` |
| 56 | `ArrayMapLoopContinuation` | [`src/gen/intl-wasm/builtin-definitions.h:63`](../../../v8/src/gen/intl-wasm/builtin-definitions.h#L63) | Torque 的 stub builtin 落成 `TFC` |
| 57 | `BUILTIN_LIST_BYTECODE_HANDLERS` | [`src/gen/intl-wasm/bytecodes-builtins-list.h:15`](../../../v8/src/gen/intl-wasm/bytecodes-builtins-list.h#L15) | checked-in 的 handler 清单 |
| 58 | `V8_USE_CHECKED_IN_GENERATED_HEADERS` | [`src/builtins/builtins-definitions.h:23`](../../../v8/src/builtins/builtins-definitions.h#L23) | 二选一 include 的开关 |
| 59 | `V8_USE_CHECKED_IN_GENERATED_HEADERS` | [`src/builtins/bytecodes-builtins-list.h:12`](../../../v8/src/builtins/bytecodes-builtins-list.h#L12) | 同一开关控制 handler 清单 |
| 60 | `v8_use_checked_in_generated_headers` | [`BUILD.gn:604`](../../../v8/BUILD.gn#L604) | 一长串 AND 条件的 `declare_args` |
| 61 | `checked_in_generated_headers_action` | [`BUILD.gn:3209`](../../../v8/BUILD.gn#L3209) | 调 `tools/compare-checked-in-headers.py` 做 verify |
| 62 | `generate_bytecode_builtins_list` | [`BUILD.gn:3165`](../../../v8/BUILD.gn#L3165) | handler 清单的生成 action |
| 63 | `V8_ENABLE_WEBASSEMBLY` | [`src/roots/static-roots.h:10`](../../../v8/src/roots/static-roots.h#L10) | static roots 按 intl×wasm 选 4 份之一 |
| 64 | `instance-types.h` | [`src/objects/instance-types-gen.h:42`](../../../v8/src/objects/instance-types-gen.h#L42) | `torque-generated/` vs `metagen/` 的转发点 |
| 65 | `SetupIsolateDelegate::SetupBuiltins` | [`src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) | 能编译的版本（mksnapshot / tests） |
| 66 | `SetupIsolateDelegate::SetupBuiltins` | [`src/init/setup-isolate-deserialize.cc:20`](../../../v8/src/init/setup-isolate-deserialize.cc#L20) | 只反序列化的版本，编译请求 `CHECK` 失败 |
| 67 | `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-full.cc:14`](../../../v8/src/init/setup-isolate-full.cc#L14) | 与 builtins 同构的 heap 二选一 |
| 68 | `SetupIsolateDelegate::SetupHeap` | [`src/init/setup-isolate-deserialize.cc:12`](../../../v8/src/init/setup-isolate-deserialize.cc#L12) | deserialize 版什么都不做 |
| 69 | `create_heap_objects` | [`src/init/setup-isolate.h:27`](../../../v8/src/init/setup-isolate.h#L27) | 链接期二选一的注释与开关名 |
| 70 | `SetupBuiltinsInternal` | [`src/init/setup-isolate.h:43`](../../../v8/src/init/setup-isolate.h#L43) | `protected static` 的内部入口声明 |
| 71 | `SetupIsolateDelegate::SetupBuiltinsInternal` | [`src/builtins/setup-builtins-internal.cc:470`](../../../v8/src/builtins/setup-builtins-internal.cc#L470) | 三阶段本体 |
| 72 | `PopulateWithPlaceholders` | [`src/builtins/setup-builtins-internal.cc:404`](../../../v8/src/builtins/setup-builtins-internal.cc#L404) | Phase 1：铺占位符解环 |
| 73 | `ReplacePlaceholders` | [`src/builtins/setup-builtins-internal.cc:418`](../../../v8/src/builtins/setup-builtins-internal.cc#L418) | Phase 3：扫 `RelocInfo` 回填真地址 |
| 74 | `BuildPlaceholder` | [`src/builtins/setup-builtins-internal.cc:163`](../../../v8/src/builtins/setup-builtins-internal.cc#L163) | 占位符本体（`Move` + `Call`） |
| 75 | `BuildAdaptor` | [`src/builtins/setup-builtins-internal.cc:251`](../../../v8/src/builtins/setup-builtins-internal.cc#L251) | C++ builtin 的跳板，转 `Generate_Adaptor` |
| 76 | `BuildWithMacroAssembler` | [`src/builtins/setup-builtins-internal.cc:185`](../../../v8/src/builtins/setup-builtins-internal.cc#L185) | ASM builtin 的编译入口 |
| 77 | `BuildWithTurboshaftAssemblerJS` | [`src/builtins/setup-builtins-internal.cc:274`](../../../v8/src/builtins/setup-builtins-internal.cc#L274) | TSA + JS linkage |
| 78 | `BuildWithTurboshaftAssemblerCS` | [`src/builtins/setup-builtins-internal.cc:306`](../../../v8/src/builtins/setup-builtins-internal.cc#L306) | TSA + CallStub linkage |
| 79 | `CompileJSLinkageCodeStubBuiltin` | [`src/builtins/setup-builtins-internal.cc:289`](../../../v8/src/builtins/setup-builtins-internal.cc#L289) | 建 `NewJSLinkageCodeStubBuiltinCompilationJob` |
| 80 | `CompileCSLinkageCodeStubBuiltin` | [`src/builtins/setup-builtins-internal.cc:326`](../../../v8/src/builtins/setup-builtins-internal.cc#L326) | 建 `NewCSLinkageCodeStubBuiltinCompilationJob` |
| 81 | `CompileBytecodeHandler` | [`src/builtins/setup-builtins-internal.cc:372`](../../../v8/src/builtins/setup-builtins-internal.cc#L372) | 建 bytecode handler job |
| 82 | `BUILD_TFJ_WITH_JOB` | [`src/builtins/setup-builtins-internal.cc:519`](../../../v8/src/builtins/setup-builtins-internal.cc#L519) | 第二批宏之一（建 job） |
| 83 | `BUILD_ASM_WITHOUT_JOB` | [`src/builtins/setup-builtins-internal.cc:565`](../../../v8/src/builtins/setup-builtins-internal.cc#L565) | 第一批宏之一（主线程同步） |
| 84 | `GetProfileForBuiltin` | [`src/builtins/setup-builtins-internal.cc:80`](../../../v8/src/builtins/setup-builtins-internal.cc#L80) | builtin PGO 的 profile 读取 |
| 85 | `BuiltinCompilationScheduler` | [`src/compiler/code-assembler.h:461`](../../../v8/src/compiler/code-assembler.h#L461) | 后台编译 + 主线程按 `finalize_order` 收口 |
| 86 | `CodeAssemblerTurboshaftCompilationJob` | [`src/compiler/pipeline.cc:2465`](../../../v8/src/compiler/pipeline.cc#L2465) | CSA builtin 实际走的 job 类 |
| 87 | `TurboshaftPipelineKind::kCSA` | [`src/compiler/pipeline.cc:2495`](../../../v8/src/compiler/pipeline.cc#L2495) | builtin 图被标记为 kCSA |
| 88 | `Pipeline::NewJSLinkageCodeStubBuiltinCompilationJob` | [`src/compiler/pipeline.cc:2559`](../../../v8/src/compiler/pipeline.cc#L2559) | JS linkage 的 job 工厂 |
| 89 | `Pipeline::NewBytecodeHandlerCompilationJob` | [`src/compiler/pipeline.cc:2576`](../../../v8/src/compiler/pipeline.cc#L2576) | handler 的 job 工厂，`CodeKind::BYTECODE_HANDLER` |
| 90 | `ComputeInitialGraphHash` | [`src/compiler/pipeline.cc:2082`](../../../v8/src/compiler/pipeline.cc#L2082) | PGO profile 与图的 hash 校验 |
| 91 | `setup_delegate_->SetupBuiltins` | [`src/execution/isolate.cc:6483`](../../../v8/src/execution/isolate.cc#L6483) | `create_heap_objects == true` 分支 |
| 92 | `setup_delegate_->SetupBuiltins` | [`src/execution/isolate.cc:6496`](../../../v8/src/execution/isolate.cc#L6496) | `else` 分支，传 `false` |
| 93 | `CreateAndSetEmbeddedBlob` | [`src/execution/isolate.cc:6494`](../../../v8/src/execution/isolate.cc#L6494) | 编译完后把指令流收成 blob |
| 94 | `Isolate::Init` | [`src/execution/isolate.cc:6149`](../../../v8/src/execution/isolate.cc#L6149) | 启动期两条路径的总分叉 |
| 95 | `Isolate::InitWithoutSnapshot` | [`src/execution/isolate.cc:5935`](../../../v8/src/execution/isolate.cc#L5935) | 现场建堆路径 |
| 96 | `concurrent_builtin_generation` | [`src/flags/flag-definitions.h:1317`](../../../v8/src/flags/flag-definitions.h#L1317) | 默认 false；打开时影响 `Isolate::Init` 的初始 |
| 97 | `EmbeddedData` | [`src/snapshot/embedded/embedded-data.h:55`](../../../v8/src/snapshot/embedded/embedded-data.h#L55) | blob 的访问封装 |
| 98 | `EmbeddedData::InstructionStartOf` | [`src/snapshot/embedded/embedded-data.h:140`](../../../v8/src/snapshot/embedded/embedded-data.h#L140) | 按 builtin id 取指令首地址 |
| 99 | `builtin_entry_table_` | [`src/execution/isolate-data.h:500`](../../../v8/src/execution/isolate-data.h#L500) | 裸指令地址表（`kBuiltinCount` 项） |
| 100 | `builtin_tier0_entry_table_` | [`src/execution/isolate-data.h:406`](../../../v8/src/execution/isolate-data.h#L406) | tier0 前缀拷贝表 |
| 101 | `Builtins::name` | [`src/builtins/builtins.cc:289`](../../../v8/src/builtins/builtins.cc#L289) | 用 `name_offset` 索引 `kBuiltinNames` |
| 102 | `Builtins::EmitCodeCreateEvents` | [`src/builtins/builtins.cc:474`](../../../v8/src/builtins/builtins.cc#L474) | 每个 builtin 一条 `CodeCreateEvent` |
| 103 | `SandboxingModeOf` | [`src/builtins/builtins.cc:596`](../../../v8/src/builtins/builtins.cc#L596) | 按 kind 决定沙箱模式 |
| 104 | `Builtins::HasJSLinkage` | [`src/builtins/builtins.cc:284`](../../../v8/src/builtins/builtins.cc#L284) | 用描述符是否 `JSTrampolineDescriptor` 判定 |
| 105 | `WriteEmbeddedFile` | [`src/snapshot/mksnapshot.cc:194`](../../../v8/src/snapshot/mksnapshot.cc#L194) | mksnapshot 把 blob 写成 `.S`/`.cc` |
| 106 | `reorder_builtins` | [`src/flags/flag-definitions.h:1616`](../../../v8/src/flags/flag-definitions.h#L1616) | 按 PGO 重排 builtin 在 blob 中的顺序 |
| 107 | `ArrayMap` | `src/builtins/array-map.tq:259` | 样板一主干 builtin（Torque） |
| 108 | `FastArrayMap` | `src/builtins/array-map.tq:221` | 带 witness 的 fast loop，含 bailout 标签 |
| 109 | `ArrayMapLoopContinuation` | `src/builtins/array-map.tq:62` | 慢路径循环，也是 3 个 deopt 续延的共同落点 |
| 110 | `NewVector` | `src/builtins/array-map.tq:208` | 结果累积器（Smi/Double/Object 种类推断） |
| 111 | `NewFastJSArrayForReadWitness` | `src/objects/js-array.tq:411` | 元素种类 witness 的构造点 |
| 112 | `FastCreateDataProperty` | `src/builtins/base.tq:2114` | 写回元素时用的 Torque builtin |
| 113 | `Builtin::kArrayMap` | [`src/init/bootstrapper.cc:2407`](../../../v8/src/init/bootstrapper.cc#L2407) | `Array.prototype.map` 的安装点 |
| 114 | `SimpleInstallFunction` | [`src/init/bootstrapper.cc:930`](../../../v8/src/init/bootstrapper.cc#L930) | 安装内建方法的通用入口 |
| 115 | `SimpleCreateFunction` | [`src/init/bootstrapper.cc:592`](../../../v8/src/init/bootstrapper.cc#L592) | `DCHECK(Builtins::HasJSLinkage(call))` |
| 116 | `Genesis::InitializeGlobal` | [`src/init/bootstrapper.cc:2052`](../../../v8/src/init/bootstrapper.cc#L2052) | 快照缺失时才走的内建安装 |
| 117 | `JSCallReducer::ReduceArrayMap` | [`src/compiler/js-call-reducer.cc:4216`](../../../v8/src/compiler/js-call-reducer.cc#L4216) | 优化后 `map` 由 reducer 展开，而非 Torque builtin |
| 118 | `IteratingArrayBuiltinReducerAssembler::ReduceArrayPrototypeMap` | [`src/compiler/js-call-reducer.cc:2253`](../../../v8/src/compiler/js-call-reducer.cc#L2253) | 真正把 `map` 展开成图循环 |
| 119 | `Builtin::kArrayMap` | [`src/compiler/js-call-reducer.cc:5502`](../../../v8/src/compiler/js-call-reducer.cc#L5502) | reducer 的 builtin id 分派表 |
| 120 | `TF_BUILTIN` | [`src/builtins/builtins-utils-gen.h:31`](../../../v8/src/builtins/builtins-utils-gen.h#L31) | CSA builtin 的宏定义（类 + `Generate_*`） |
| 121 | `TS_BUILTIN` | [`src/builtins/builtins-utils-gen.h:60`](../../../v8/src/builtins/builtins-utils-gen.h#L60) | Turboshaft Assembler 版宏 |
| 122 | `Builtins::Generate_` | [`src/builtins/builtins-utils-gen.h:52`](../../../v8/src/builtins/builtins-utils-gen.h#L52) | 宏展开出的 `Generate_<Name>` 定义 |
| 123 | `ArrayPrototypePop` | [`src/builtins/builtins-array-gen.cc:276`](../../../v8/src/builtins/builtins-array-gen.cc#L276) | 样板二：`TF_BUILTIN(ArrayPrototypePop, CodeStubAssembler)` |
| 124 | `ArrayBuiltinsAssembler` | [`src/builtins/builtins-array-gen.h:16`](../../../v8/src/builtins/builtins-array-gen.h#L16) | array 家族 CSA 子类 |
| 125 | `StringBuiltinsAssembler` | [`src/builtins/builtins-string-gen.h:14`](../../../v8/src/builtins/builtins-string-gen.h#L14) | string 家族 CSA 子类（同理） |
| 126 | `CodeStubAssembler` | [`src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) | builtin 图 API 的基类（本文 handoff 出口） |
| 127 | `CodeStubAssembler::HandleBreakOnNode` | [`src/codegen/code-stub-assembler.cc:97`](../../../v8/src/codegen/code-stub-assembler.cc#L97) | CSA 图节点的调试断点钩子 |
| 128 | `CodeStubArguments` | [`src/codegen/code-stub-assembler.h:5243`](../../../v8/src/codegen/code-stub-assembler.h#L5243) | 变参 builtin 的实参视图 |
| 129 | `CodeAssembler::Parameter` | [`src/compiler/code-assembler.h:757`](../../../v8/src/compiler/code-assembler.h#L757) | 强类型参数读取（`Descriptor::kXxx`） |
| 130 | `CodeAssembler::CallRuntime` | [`src/compiler/code-assembler.h:1417`](../../../v8/src/compiler/code-assembler.h#L1417) | builtin 把活交给 runtime 的唯一通道 |
| 131 | `ArrayPrototypePop` | [`src/builtins/builtins-definitions.h:640`](../../../v8/src/builtins/builtins-definitions.h#L640) | 清单里声明为 `TFJ`（JS linkage + CSA 实现） |
| 132 | `BranchIfFastJSArray` | `src/builtins/base.tq:2065` | `@export macro`，被手写 CSA 直接调用 |
| 133 | `BranchIfFastJSArray` | [`src/builtins/builtins-array-gen.cc:294`](../../../v8/src/builtins/builtins-array-gen.cc#L294) | 手写 CSA 调 Torque 生成宏的实证 |
| 134 | `torque-generated/exported-macros-assembler.h` | [`src/codegen/code-stub-assembler.h:49`](../../../v8/src/codegen/code-stub-assembler.h#L49) | CSA 头直接 include Torque 产物 |
| 135 | `TorqueGeneratedExportedMacrosAssembler` | [`src/codegen/code-stub-assembler.h:73`](../../../v8/src/codegen/code-stub-assembler.h#L73) | `CodeStubAssembler` 的第二个基类 |
| 136 | `SharedFunctionInfo::GetInlineability` | [`src/objects/shared-function-info-inl.h:440`](../../../v8/src/objects/shared-function-info-inl.h#L440) | 通用内联器判定入口 |
| 137 | `kIsBuiltin` | [`src/objects/shared-function-info-inl.h:451`](../../../v8/src/objects/shared-function-info-inl.h#L451) | builtin 被通用内联器拒绝的分支 |
| 138 | `kIsInlineable` | [`src/objects/shared-function-info.h:875`](../../../v8/src/objects/shared-function-info.h#L875) | 内联判定的最终档位 |
| 139 | `Builtin::kDateNow` | [`src/compiler/js-call-reducer.cc:5833`](../../../v8/src/compiler/js-call-reducer.cc#L5833) | C++ builtin 也能被 reducer 特化 |
| 140 | `Builtin::kArrayShift` | [`src/compiler/js-call-reducer.cc:6985`](../../../v8/src/compiler/js-call-reducer.cc#L6985) | `CPP(ArrayShift)` 在 reducer 里的引用点 |
| 141 | `Builtins::Generate_InterpreterEntryTrampoline (x64)` | [`src/builtins/x64/builtins-x64.cc:1208`](../../../v8/src/builtins/x64/builtins-x64.cc#L1208) | 样板三：手写汇编建解释器帧 |
| 142 | `InterpreterEntryTrampoline` | [`src/builtins/builtins-definitions.h:384`](../../../v8/src/builtins/builtins-definitions.h#L384) | 清单里声明为 `ASM(..., JSTrampoline)` |
| 143 | `JSEntry` | [`src/builtins/builtins-definitions.h:356`](../../../v8/src/builtins/builtins-definitions.h#L356) | 同类 ASM 入口（C++ → JS） |
| 144 | `Builtins::Generate_Adaptor (x64)` | [`src/builtins/x64/builtins-x64.cc:44`](../../../v8/src/builtins/x64/builtins-x64.cc#L44) | C++ builtin 跳板的 x64 实现 |
| 145 | `Generate_InterpreterEnterBytecode` | [`src/builtins/x64/builtins-x64.cc:1886`](../../../v8/src/builtins/x64/builtins-x64.cc#L1886) | deopt/OSR 回流时重新入表 |
| 146 | `Builtins::Generate_InterpreterEnterAtBytecode (x64)` | [`src/builtins/x64/builtins-x64.cc:2028`](../../../v8/src/builtins/x64/builtins-x64.cc#L2028) | 对外暴露的 ASM builtin |
| 147 | `kInterpreterDispatchTableRegister` | [`src/builtins/x64/builtins-x64.cc:1368`](../../../v8/src/builtins/x64/builtins-x64.cc#L1368) | trampoline 查 dispatch table 的位置 |
| 148 | `kJSFunctionRegister` | [`src/codegen/x64/register-x64.h:442`](../../../v8/src/codegen/x64/register-x64.h#L442) | `rdi` = JSFunction |
| 149 | `kContextRegister` | [`src/codegen/x64/register-x64.h:443`](../../../v8/src/codegen/x64/register-x64.h#L443) | `rsi` = context |
| 150 | `kJavaScriptCallTargetRegister` | [`src/codegen/x64/register-x64.h:452`](../../../v8/src/codegen/x64/register-x64.h#L452) | 与 `kJSFunctionRegister` 同寄存器 |
| 151 | `Interpreter::SetBytecodeHandler` | [`src/interpreter/interpreter.cc:109`](../../../v8/src/interpreter/interpreter.cc#L109) | 填 `dispatch_table_[index]` |
| 152 | `Interpreter::Initialize` | [`src/interpreter/interpreter.cc:334`](../../../v8/src/interpreter/interpreter.cc#L334) | 把所有 handler 装进表 |
| 153 | `IGNITION_HANDLER` | [`src/interpreter/interpreter-generator.cc:46`](../../../v8/src/interpreter/interpreter-generator.cc#L46) | bytecode handler 的 CSA 宏 |
| 154 | `GenerateBytecodeHandler` | [`src/interpreter/interpreter-generator.cc:3674`](../../../v8/src/interpreter/interpreter-generator.cc#L3674) | handler 的生成函数 |
| 155 | `DECLARE_ASM` | [`src/builtins/builtins.h:680`](../../../v8/src/builtins/builtins.h#L680) | 清单 → `Generate_*` 声明的宏 |
| 156 | `IF_TSA` | [`src/common/globals.h:459`](../../../v8/src/common/globals.h#L459) | TSA/CSA 二选一的宏（实验开关） |
| 157 | `print_builtin_code` | [`src/flags/flag-definitions.h:4171`](../../../v8/src/flags/flag-definitions.h#L4171) | 观察 builtin 机器码的调试 flag |
| 158 | `v8_enable_torque_dwarf` | [`BUILD.gn:82`](../../../v8/BUILD.gn#L82) | `is_debug && is_linux`，给 Torque 生成 DWARF |
| 159 | `BUILTIN` | [`src/builtins/builtins-utils.h:176`](../../../v8/src/builtins/builtins-utils.h#L176) | C++ builtin 的宏（RCS / 非 RCS 二选一） |
| 160 | `BUILTIN_NO_RCS` | [`src/builtins/builtins-utils.h:160`](../../../v8/src/builtins/builtins-utils.h#L160) | 生成 `Builtin_<Name>` 与 `Builtin_Impl_<Name>` |
| 161 | `ObjectDefineProperty` | [`src/builtins/builtins-object.cc:50`](../../../v8/src/builtins/builtins-object.cc#L50) | C++ builtin 的函数体 |
| 162 | `ObjectDefineProperty` | [`src/builtins/builtins-definitions.h:1129`](../../../v8/src/builtins/builtins-definitions.h#L1129) | 清单里声明为 `CPP(..., JSParameterCount(3))` |
| 163 | `ArrayShift` | [`src/builtins/builtins-definitions.h:643`](../../../v8/src/builtins/builtins-definitions.h#L643) | 另一个 `CPP` 例子 |
| 164 | `V8_ENABLE_EXPERIMENTAL_TQ_TO_TSA` | [`BUILD.gn:1755`](../../../v8/BUILD.gn#L1755) | Torque→TSA 的实验总开关（默认 false） |
| 165 | `CreateFunctionForBuiltinWithoutPrototype` | [`src/init/bootstrapper.cc:498`](../../../v8/src/init/bootstrapper.cc#L498) | 内建方法的 JSFunction 由 SFI + map 直接造出，无字节码 |
| 166 | `CreateSharedFunctionInfoForBuiltin` | [`src/init/bootstrapper.cc:416`](../../../v8/src/init/bootstrapper.cc#L416) | SFI 的 builtin id 在这里绑定；DEBUG 下校验参数个数 |
| 167 | `Factory::NewSharedFunctionInfoForBuiltin` | [`src/heap/factory.cc:4437`](../../../v8/src/heap/factory.cc#L4437) | SFI 落到堆上的位置 |
| 168 | `BuiltinEntrySlotOffset` | [`src/execution/isolate-data.h:165`](../../../v8/src/execution/isolate-data.h#L165) | tier0 与非 tier0 用不同 offset，证明两张入口表并列 |
| 169 | `BUILD_TFH_WITH_JOB` | [`src/builtins/setup-builtins-internal.cc:548`](../../../v8/src/builtins/setup-builtins-internal.cc#L548) | IC handler 与 TFC 共用一个 job 工厂 |
| 170 | `BUILD_TFC_TSA_WITHOUT_JOB` | [`src/builtins/setup-builtins-internal.cc:525`](../../../v8/src/builtins/setup-builtins-internal.cc#L525) | TSA 变体属于「主线程同步」那批，不是后台 job |


## 5. 多实现说明

### 5.1 四列对照表

同一件事（「实现一个 builtin」）在 V8 里有四条互不替代的路径。下表按**源文件扩展名、编译时机、能否内联、能否进快照、典型例子、调试难度**六维对照。

| 对照维度 | Torque（`.tq`） | `TF_BUILTIN`（CSA） | C++ `BUILTIN` | 平台汇编 `Generate_*` |
|---|---|---|---|---|
| 源文件扩展名 | `.tq`（`src/builtins/` 157 个、`src/objects/` 84 个） | `.cc`（`src/builtins/*-gen.cc`，74 个 `.cc` 中的一部分） | `.cc`（`src/builtins/builtins-*.cc`） | `.cc`（`src/builtins/x64/builtins-x64.cc` 等 `<arch>/` 子目录） |
| 写法 | `javascript builtin` / `builtin` / `macro`，带标签与类型 | `TF_BUILTIN(Name, AssemblerBase) { ... }` | `BUILTIN(Name) { ... }`，函数签名 `(BuiltinArguments, Isolate*)` | `void Builtins::Generate_Name(MacroAssembler* masm)` |
| 编译时机（`.tq` → C++） | **构建期**：`run_torque` 先跑 `torque` 可执行文件生成 `-tq-csa.cc`；`.tq` 本身不进编译器命令行 | 不适用（手写 C++） | 不适用 | 不适用 |
| 编译时机（C++ → 机器码） | 启动期 / mksnapshot：`CompileJSLinkageCodeStubBuiltin` 等 → `CodeAssemblerTurboshaftCompilationJob` | 同左（与 Torque 完全同一条 pipeline） | 启动期，但只生成一个跳板：`BuildAdaptor` → `Generate_Adaptor` → `TailCallBuiltin(AdaptorWithBuiltinExitFrame)`，**函数体本身是普通 C++，由 C++ 编译器编译，不进 Turboshaft** | 启动期，主线程同步：`BuildWithMacroAssembler` → 直接 `MacroAssembler` 汇编，**不建图、不做寄存器分配** |
| 能否被优化器内联 | 不能作为「函数体」被内联：`SharedFunctionInfo::GetInlineability` 对 `HasBuiltinId()` 返回 `kIsBuiltin`，通用内联器拒绝。**但**若该 builtin id 被 `JSCallReducer` 认识，整个调用会被替换成专用子图（`kArrayMap` → `ReduceArrayMap`） | 同左。例外是部分 `TFS`/`TFC` 内部桩会被 CSA 直接以节点形式调用，那是「图内调用」不是「JS 层内联」 | 不能，且不能被内联的额外原因是不可能内联一个带 `BUILTIN_EXIT` 帧的 C++ 调用；但 `kDateNow` / `kBigIntConstructor` / `kArrayShift` 这类 id 仍可被 reducer 特化成常数或图节点 | 不能。`ASM` builtin 是调用约定的汇合点，图里的 `call` 只能指向它的入口 |
| 能否进快照 / embedded blob | 能。`kAllBuiltinsAreIsolateIndependent == true`，Torque builtin 的机器码不含 isolate 特定数据，随 `CreateAndSetEmbeddedBlob` 进 blob，正式版进程只反序列化 | 能，同上 | **能进**（跳板进 blob），但注意：跳板里的绝对地址通过 `ExternalReference` 表间接，C++ 函数体在 `.text` 里，不在 blob 内 | 能，同上。`JSEntry` 系列还要额外带 handler table（`HandlerTable::EmitReturnTableStart`），这是 `BuildWithMacroAssembler` 里的特例 |
| 典型例子 | `ArrayMap`（`array-map.tq`）→ `TFJ(ArrayMap, kDontAdaptArgumentsSentinel)`；`ArrayMapLoopContinuation` → `TFC`；`FastCreateDataProperty`、`BranchIfFastJSArray`（`@export macro`） | `ArrayPrototypePop`（`src/builtins/builtins-array-gen.cc` 第 276 行起，清单里是 `TFJ`）；`ArrayPrototypePush`、`CloneFastJSArray`、`ExtractFastJSArray`（清单里是 `TFS`）；`LoadIC` 等（`TFH`） | `ObjectDefineProperty`、`ObjectDefineProperties`、`JsonParse`、`JsonStringify`、`ArrayShift`、`BigIntConstructor`、`StringPrototypeNormalize`（清单里是 `CPP`） | `InterpreterEntryTrampoline`、`JSEntry`、`JSConstructEntry`、`DeoptimizationEntry_Eager`、`Call_ReceiverIsAny`、`InterpreterPushArgsThenCall`、`BaselineOutOfLinePrologue`、`Generate_Adaptor` 本身 |
| 调试难度（依据代码里的可观测手段，非实测） | 中偏低：`.tq` 有源位置，`CSAGenerator::EmitSourcePosition` 把位置写进 CSA；`-torque-dwarf`（`v8_enable_torque_dwarf = is_debug && is_linux`）可生成 DWARF。但栈回溯里看到的是 `TF_BUILTIN` 名，不是 `.tq` 行号 | 中：CSA 有 `Comment`/`HandleBreakOnNode`，`--print-builtin-code` 能打出生成的汇编；图可用 `--trace-turbo` 观察（但该 flag 与 `concurrent_builtin_generation` 互斥） | 低：完整 C++ 栈帧、可用 gdb 直接断在 `Builtin_Impl_*`；代价是多一层 `BUILTIN_EXIT` 帧，且 C++ 侧看不到 JS 帧布局 | 最高：只有 `MacroAssembler` 与 `RecordComment` 字符串，没有 C++ 行号映射；帧布局靠 `InterpreterFrameConstants` 硬编码偏移，改一处就要同步改读侧 |

### 5.2 本文覆盖了哪几条、哪条不覆盖

- **覆盖（含代码级细节）**：Torque 全链路（`.tq` → `-tq-csa.cc` → `TF_BUILTIN` → `CodeAssemblerTurboshaftCompilationJob`）、`TF_BUILTIN` 的宏机制与一个完整样板、`CPP` builtin 的跳板机制（`BuildAdaptor` → `Generate_Adaptor` → `AdaptorWithBuiltinExitFrame`）、`ASM` builtin 的一个完整样板（x64 trampoline）。
- **覆盖但只到「路由」层**：`TFJ_TSA` / `TFC_TSA` / `BCH_TSA`（TSA 变体）。理由：本树 `V8_ENABLE_EXPERIMENTAL_TSA_BUILTINS` 与 `V8_ENABLE_EXPERIMENTAL_TQ_TO_TSA` 默认都是 false，`IF_TSA(...)` 在两处开关下的分支（`globals.h` 的 459 / 462 行）只能读代码判断，无法确认实际采用哪支；且 checked-in 的 `builtin-definitions.h` 是在这两个开关**关闭**时生成的，里面 `TFJ_TSA` / `TFC_TSA` 出现 0 次。
- **覆盖但只到「清单层」**：`TFH`（IC handler）。`BUILD_TFH_WITH_JOB` @ [src/builtins/setup-builtins-internal.cc:548](../../../v8/src/builtins/setup-builtins-internal.cc#L548) 与 `TFC` 的 `BUILD_TFC_WITH_JOB` 走同一个 `CompileCSLinkageCodeStubBuiltin`，差异只在描述符与 `CodeKind`；handler 的**语义**属于 FLOW-07。
- **不覆盖**：`BCH` 的**指令语义**（属于 FLOW-04）。本文只说明它走 `CompileBytecodeHandler` / `Pipeline::NewBytecodeHandlerCompilationJob`（`CodeKind::BYTECODE_HANDLER`）以及 handler 表由 `Interpreter::Initialize` 填。
- **不覆盖**：Gearbox 双版本（`V8_ENABLE_GEARBOX`）。理由：本树无法确认该宏是否开启；代码层面只到「`InitializeIsolateDataTables` 里若开启则从 `code(i)->builtin_id()` 重取 id」这一句，`_Generic` / `_ISX` 变体的实际选择需要运行期 CPU 能力查询。
- **不覆盖**：`src/builtins/*.tq` 中 84 个 `src/objects/*.tq` 的对象布局生成部分（属于 FLOW-07）。本文只提它们与 builtins 共享同一次 `torque` 调用、同一份 `torque_files` 列表。

### 5.3 与 `docs/` 自带文档的冲突（以 `src/` 为准）

按契约 §四.6，以下条目全部以代码为准，并给出实测依据。

- **E7：`TFH_TSA` 不存在。** `docs/builtins/architecture.md` 与 `docs/codegen/code-stub-assembler.md` 都把 `TFH_TSA` 列为一种 kind，但 `src/` 全树 grep `TFH_TSA` **0 命中**，命中的只有 `docs/` 自己。`Builtins::Kind` 枚举里也没有这一档。真实存在的是 `TFC_TSA`。
- **E8：生成文件清单不一致。** `docs/torque/architecture.md` 第 5 节列了 `field-offsets.h`、`class-verifiers.{h,cc}`、`objects-printer.cc`、`objects-body-descriptors-inl.inc`、`bit-fields.h`、`*-tq-inl.inc` / `*-tq.inc`。实测：`BUILD.gn` 的 `run_torque` `outputs` 只有 15 个顶层文件 + 每 `.tq` 三件套（`-tq-csa.cc`、`-tq-csa.h`、`-tq.cc`）；`src/torque/` 里所有 `WriteFile` 的文件名常量只拼出 `-tq-csa.cc`、`-tq-csa.h`、`-tq.cc`、`-tq-tsa.cc`、`-tq-tsa.h`、`debug-macros.{h,cc}` 以及那 15 个顶层名。`field-offsets.h` / `class-verifiers` / `objects-printer` 在 `BUILD.gn` 里 grep 均为 0 命中。
- **E9：`*FromDSLAssembler` 名字不存在。** `docs/torque/architecture.md:4` 与本文件引用的 `docs/codegen/code-stub-assembler.md:14` 都用 `*FromDSLAssembler` 指代 Torque 生成的 CSA 基类。`src/torque/` 全树 grep `FromDSLAssembler` **0 命中**。实际生成的是 `TorqueGeneratedExportedMacrosAssembler`（[`src/torque/implementation-visitor.cc:4391`](../../../v8/src/torque/implementation-visitor.cc#L4391) 里逐字写出的类名），以及每 `.tq` 文件独立的一对 `-tq-csa.h` / `-tq-csa.cc`（里面没有「类」，只有自由函数 `TF_BUILTIN` 与宏定义）。
- **E10：`predeclaration-visitor.{h,cc}` 不存在。** `docs/torque/architecture.md` 的源文件表列出该文件，实际类是 `PredeclarationVisitor`，声明在 [`src/torque/declaration-visitor.h:22`](../../../v8/src/torque/declaration-visitor.h#L22)，实现在 `src/torque/declaration-visitor.cc`。`src/torque/` 目录下没有 `predeclaration-visitor*`。
- **E11：Torque 不产出 `TFS`。** `docs/builtins/architecture.md` 的 kind 表写 `TFS` 可由「CSA 或 Torque（`builtin` / `macro`）」产生。实测：Torque 侧 `Builtin::Kind` 只有 `{kStub, kFixedArgsJavaScript, kVarArgsJavaScript}`，`GenerateBuiltinDefinitionsAndInterfaceDescriptors` 只发射 `TFC_TSA` / `TFC`（`kStub`）与 `TFJ_TSA` / `TFJ`（两种 javascript），没有 `TFS` 分支；checked-in 的 `src/gen/intl-wasm/builtin-definitions.h` 里 `^TFS(` 出现 **0 次**（`^TFJ(` 361 次、`^TFC(` 397 次）。
- **E12：`docs/builtins/architecture.md` 的 Phase 2 描述有遗漏。** 它写「ASM 和 CPP adaptor builtins 同步汇编；BCH/BCH_TSA、TFJ/TFJ_TSA、TFC/TFC_TSA、TFS、TFH/TFH_TSA 提交给 scheduler」。实测 `SetupBuiltinsInternal` 的两次 `BUILTIN_LIST` 展开里，**第一批**还包括 `BUILD_TFJ_TSA_WITHOUT_JOB` 与 `BUILD_TFC_TSA_WITHOUT_JOB`（即 TSA 变体也是在主线程同步完成的），第二批才是 `BUILD_TFJ_WITH_JOB` / `BUILD_TFC_WITH_JOB` / `BUILD_TFS_WITH_JOB` / `BUILD_TFH_WITH_JOB` / `BUILD_BCH_WITH_JOB` / `BUILD_BCH_TSA_WITH_JOB`。文档把 TSA 的同步/异步归属弄反了。
- **E13：`docs/builtins/architecture.md` 说 `TFJ` 走 `CodeAssemblerTurboshaftCompilationJob`（正确），但同时把它描述成「`TurboshaftPipelineKind::kCSA`」。** 实测 `EmplacePipeline` 里确实是 `kCSA`，但 `ExecuteJobImpl` 走的是 `turboshaft::BuiltinPipeline::CreateGraphFromTurbofan` + `OptimizeBuiltin`，**不是** `kTSABuiltin`。这条只是提醒：不要把 `kCSA` 误读成「CSA 图不经 Turboshaft」。

### 5.4 为什么「改一个 `.tq` 必须重新跑 torque」

链条是这样的（每一环都有锚点可查）：

1. `.tq` 不参与 C++ 编译。`BUILD.gn` 把 `torque_files` 只传给 `run_torque` 的 `sources`，`v8_base` 的 `sources` 里是 `torque_csa_cc_files` / `torque_def_cc_files`（由 `filetq` 名字改写拼出的 `-tq-csa.cc` / `-tq.cc`）。
2. 因此 `.tq` 的任何改动**只有**通过重新生成 `-tq-csa.cc` / `builtin-definitions.h` 才能进入编译。如果跳过 torque，`.tq` 就是个死文件。
3. 清单也是产物：`ArrayMap` 这个名字之所以能被 `Builtin::kArrayMap` 引用，是因为 `builtin-definitions.h` 里有 `TFJ(ArrayMap, ...)`；而引用它的三个地方（`bootstrapper.cc` 的安装、`js-call-reducer.cc` 的分派、`builtins-definitions.h` 的枚举）都靠这份产物。所以「改 `.tq`」经常同时意味着「改 `Builtins` 枚举」——枚举一变，`kBuiltinCount` 变，`IsolateData` 布局变，**整个快照都失效**。
4. 走 checked-in 配置时更严格：`src/gen/intl-wasm/builtin-definitions.h` 是**提交进仓库的副本**，改了 `.tq` 而不重生成副本，`checked_in_generated_headers_action` 会用 `tools/compare-checked-in-headers.py` 比对生成物与副本，不一致直接 `sys.exit(1)` 让构建失败。所以在这套机制下「忘记跑 torque」不是静默 bug，而是**构建期硬失败**。
5. 新增文件还有额外一步：`torque_files` 是手写列表（[`BUILD.gn:2273`](../../../v8/BUILD.gn#L2273)），新增 `.tq` 必须同步加进去，否则该文件既不被生成也不被检查。

torque 编译器在 `BUILD.gn` 里的位置：`v8_executable("torque")`（[`BUILD.gn:8699`](../../../v8/BUILD.gn#L8699)，源码仅 `src/torque/torque.cc`，依赖 `:torque_base`）+ `v8_source_set("torque_base")`（[`BUILD.gn:7600`](../../../v8/BUILD.gn#L7600)，`src/torque/` 除 `torque.cc` 外的 .cc/.h 与 `src/numbers/` 的两个头）+ `template("run_torque")`（[`BUILD.gn:2826`](../../../v8/BUILD.gn#L2826)，`action("run_torque")`，`deps = [ ":torque($toolchain)" ]`，`destination_folder = "$target_gen_dir/torque-generated$suffix"`）。另外有一个 `run_torque_to_tsa` 模板（仅在 `v8_enable_experimental_tq_to_tsa` 时启用）与一个 `compare_torque_runs` action（仅在 `v8_verify_torque_generation_invariance` 时启用，用来验证 32 位与 64 位生成的产物一致）。

## 6. 与其他流程的衔接

| anchor_id | 方向 | to（实测） | from（本文视角） |
|---|---|---|---|
| `H-BOOT-TO-BUILTINS` | 入 ← FLOW-02 | [`SetupIsolateDelegate::SetupBuiltins @ src/init/setup-isolate-full.cc:23`](../../../v8/src/init/setup-isolate-full.cc#L23) | Isolate::Init 在 create_heap_objects 为 true 的分支里要求现场编译全部 builtin，此时 builtin 表还是空的 |
| `H-PARSE-TO-BUILTIN` | 入 ← FLOW-01 | [`Compiler::GetSharedFunctionInfoForScript @ src/codegen/compiler.cc:4439`](../../../v8/src/codegen/compiler.cc#L4439) | FLOW-01 的出口是「脚本被当脚本编译」；本文的边界是「**builtins 不走这条路**」——builtin 没有源码文本、不经 Parser，带 builtin id 的 SFI 直接指向指令入口 |
| `H-BUILTINS-TO-BACKEND` | 出 → FLOW-06 | [`CodeStubAssembler @ src/codegen/code-stub-assembler.h:71`](../../../v8/src/codegen/code-stub-assembler.h#L71) | Torque 与手写 CSA 最终都变成 Turboshaft 图（kind 为 kCSA），和 JS 优化走**同一条**指令选择 / 寄存器分配 / 发射链路；差别只在 linkage（GetJSCallDescriptor vs GetStubCallDescriptor）与 CodeKind |

补充交界（不进冻结表，只说明关系）：

- **与 FLOW-04（解释器）**：本文只到「trampoline 建帧 + 查 dispatch table + `call` handler」；`Interpreter::Initialize` 怎么填表、handler 的字节码语义归 FLOW-04。`IGNITION_HANDLER` 与 `GenerateBytecodeHandler` 在 FLOW-04 会更详细。
- **与 FLOW-07（对象 / IC）**：`TFH` 类 handler 的生成机制在本文（同 `TFC` 的 job 路径），handler 的匹配语义归 FLOW-07。
- **与 FLOW-13（构建 / 快照）**：本文的 `CreateAndSetEmbeddedBlob` 是 blob 的**生产侧**；`Snapshot::Create` / `CodeSerializer::Serialize` 与 embedded blob 的**文件格式**归 FLOW-13。`src/gen/` 的 check-in 机制与 verify 步骤也与 FLOW-13 的构建图分析重叠，本文只从「生成头从哪来」的角度讲。
- **与 FLOW-05（分层）**：`BUILTIN_LIST_BASE_TIERING` 里的 `StartMaglevOptimizeJob` / `StartTurbofanOptimizeJob` 等 builtin 是分层优化的**入口桩**，它们的判定逻辑（interrupt budget）归 FLOW-05。

## 7. open_questions

1. **checked-in 头与 HEAD 是否一致**：`src/gen/intl-wasm/` 下 5 个生成头（+ 四份 `static-roots.h`）是否与当前 `src/` 匹配，本树无法判定——唯一判定手段是 `tools/compare-checked-in-headers.py`，它需要先跑 `run_torque` / `generate_bytecode_builtins_list` / `run_metagen` 才有可比对象，而这三者都要求可构建。**本条无法在本树闭环。**
2. **`v8_use_checked_in_generated_headers` 的真实取值**：它是 `v8_enable_i18n_support && v8_enable_webassembly && v8_enable_temporal_support && !v8_enable_drumbrake && !v8_enable_experimental_tsa_builtins && !v8_enable_experimental_tq_to_tsa && v8_use_metagen && (v8_current_cpu == "x64" || "arm64")`。这些 arg 的默认值分散在 `declare_args()` 与平台判断里，且有互相 implication，本树只能读到表达式，读不到「某次具体构建」的求值结果。
3. **embedded blob 的落点文件名**：`WriteEmbeddedFile` 调 `writer->WriteEmbedded(&embedded_blob)`，具体写哪个文件由更早的 `SetEmbeddedFile(path)` 决定，而 path 来自 `mksnapshot` 的命令行参数（由 gn 传入）。本树读不到 gn 展开后的实参，因此「`out/<config>/gen/embedded.S` 还是 `embedded.cc`」无法确定。标 unverifiable。
4. **Torque 的 `transitioning` 到 deopt frame state 的完整映射**：本文只给到 `.tq` 侧（`ArrayMap` 的 4 个 Continuation builtin）与 gen 侧产物名，没有追到 Turboshaft 里 `MapLoopLazyFrameState` / `MapPreLoopLazyFrameState` 的构造点与 `FrameState` 的对应关系。这需要读 `cfg.cc` + `instructions.cc` + Turboshaft 的 frame state 构造，工作量独立。
5. **Gearbox 的实际启用状态**：`V8_ENABLE_GEARBOX` 决定 `Builtins::Kind` 之外的一整套 `_Generic` / `_ISX` 双版本机制（`Constants::Name` 上的 `_Generic` / `_ISX` 后缀、`kGearboxISXBuiltinIdOffset = -1`、`kGearboxGenericBuiltinIdOffset = -2`）。本树无法确认该宏状态，也无法确认哪些 builtin 用了 `WITH_GEARBOX`。
6. **`V8_ENABLE_EXPERIMENTAL_TSA_BUILTINS` / `V8_ENABLE_EXPERIMENTAL_TQ_TO_TSA` 的采用率**：两者默认 false，但代码里 `IF_TSA(...)` 有 4 处、`run_torque_to_tsa` 模板与 `-output-tsa` 分支都在。本篇不能断言「TSA 变体在生产构建里不被使用」，只能说「默认关闭，且 checked-in 的清单里 TSA 变体为 0 条」。
7. **`TF_BUILTIN` 生成的 `Code` 的 `instruction_start` 与 `Code` 头的相对关系**：`InitializeIsolateDataTables` 里 `DCHECK(!code->has_instruction_stream())` 说明表项指向 blob，但 `builtin_entry_table_` 里存的到底是 `InstructionStartOf(builtin)` 还是带 tag 的地址、以及 `kCodeObjectsAreInROSpace` 与 `V8_SHORT_BUILTIN_CALLS` 的交互，需要读 `EmbeddedData::InstructionStartOf` 的 `-inl` 实现与 `IsolateData::builtin_entry_table_offset`（[`isolate-data.h:167`](../../../v8/src/execution/isolate-data.h#L167) 附近）。本文未展开。
8. **`docs/builtins/architecture.md` 的 Builtin PGO 描述未能全部验证**：文档称 `ProfileDataFromFile::TryRead(name)` 会校验 `profile->hash() == ComputeInitialGraphHash(graph)`，并称 `--turbo-profiling` 收集、`BlockPositioningPhase` 应用。实测 `TryRead` 与 `ComputeInitialGraphHash` 都存在，但 `BlockPositioningPhase` 与 `ProfileApplicationPhase` 的落点未逐条核对；`--dump-builtins-hashes-to-file` 在 flag 定义里存在（[`flag-definitions.h:1626`](../../../v8/src/flags/flag-definitions.h#L1626) 附近），但它的输出格式与消费方未追。
