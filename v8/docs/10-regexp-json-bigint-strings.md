---
doc_id: FLOW-10
title: 内建子系统 —— RegExp / JSON / BigInt / 字符串 / 数字
owner: flow-substrates
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/regexp/（79 文件 / 50207 行）：regexp.cc 的三引擎选择与两层编译、regexp-parser.cc 的模式解析、regexp-compiler.cc 的 Node 图与 Trace、regexp-bytecode-* 的字节码与 peephole、regexp-interpreter.cc、x64/regexp-macro-assembler-x64.cc、experimental/ 的线性引擎与回退"
  - "src/json/（7 文件 / 7015 行）：json-parser.cc 的单遍解析、快速/慢速属性路径、Map 反馈复用、json-stringifier.cc 的序列化"
  - "src/bigint/（18 文件 / 5778 行）：fromstring.cc、tostring.cc、bigint-internal.cc 的算法分派、bigint-inl.h 的阈值常量、mul-*/div-*、Digits/RWDigits"
  - "src/strings/（25 文件 / 7746 行）：string-search.h、string-hasher-*、string-case.cc、unicode.cc、uri.cc、string-builder.cc"
  - "src/numbers/（14 文件 / 2894 行）：conversions.cc 的 StringToDouble/StringToInt/DoubleToStringView、hash-seed.cc、math-random.cc、ieee754.cc"
  - "src/objects/string*.{h,cc,inl.h} 与 js-regexp.{h,cc,inl.h} 中与上述算法交接的片段；src/builtins/builtins-json.cc、builtins-regexp-gen.cc 的边界"
scope_out:
  - "字符串对象的堆表示与 IC 反馈（FLOW-07：Map/DescriptorArray/Elements/内联缓存）"
  - "GC 如何搬运 ConsString/ThinString、外部字符串资源的释放（FLOW-09）"
  - "wasm 的数值与 BigInt → wasm i64 桥接（FLOW-11）"
  - "RegExpData 的 TrustedPointer 间接寻址与沙箱表（FLOW-08，本文只点出 ExposedTrustedObject 这一事实）"
entry_anchor: "RegExpImpl::CompileIrregexpFromSource @ src/regexp/regexp.cc:1100"
exit_anchor:  "StringToDouble @ src/numbers/conversions.cc:953"
handoff:
  - peer: FLOW-07
    direction: in
    anchor_id: "H-OBJECTS-TO-SUBSTRATES"
    from: "Object::SetProperty @ src/objects/objects.cc:2389"
    to:   "JSRegExp::New @ src/objects/js-regexp.cc:156"
  - peer: FLOW-04
    direction: in
    anchor_id: "H-EXEC-TO-SUBSTRATES"
    from: "Runtime_StringAdd @ src/runtime/runtime-strings.cc:158"
    to:   "FactoryBase<Impl>::NewConsString @ src/heap/factory-base.cc:828"
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，gn / ninja / gm.py / d8 一律不可用）"
  - "ICU 完全缺失（third_party/icu 不存在）：src/objects/intl-objects.cc 与 src/strings/unicode.cc 的 V8_INTL_SUPPORT 分支只能读代码，无法确认其链接与行为"
  - "third_party/fast_float 只有 BUILD.gn/README.v8/OWNERS，src/ 目录由 DEPS 拉取且本树没有：StringToDouble 与 JSON 数字解析实际执行的舍入算法不可读"
  - "third_party/dragonbox 同样只有 BUILD.gn/OWNERS/README.v8，DoubleToStringView 的最短表示算法不可读"
  - "无运行时数据：regexp tier-up 的实际命中率、JSON.parse 相对 eval 的实际倍数、BigInt 各算法在各规模下的真实耗时，均无法测量"
open_questions:
  - "docs/regexp/architecture.md:70-98 把默认行为描述成「先 Tier 0 字节码、执行若干次后 tier-up 到 native」。但 src/flags/flag-definitions.h:3504 里 --regexp-tier-up-ticks 默认值是 0，而 IrRegExpData::MarkedForTierUp() 的定义就是 ticks_until_tier_up() == 0（src/objects/js-regexp.cc:265），因此默认配置下首次编译时 ShouldProduceBytecode() 为 false、直接编 native。flag 注释（src/flags/flag-definitions.h:3488-3496）与提交 4b2ab5e9cf5「[regexp] Enable the single-tier pipeline by default」（2026-07-06）都支持这一点，即 docs 仍停留在旧的两级默认。真实运行表现需 --trace-regexp-tier-up 才能确认，本树跑不了。"
  - "docs/objects/strings.md:125 称字符串 hash 是「SipHash-like」并用 heap()->HashSeed()。实测 src/strings/string-hasher-inl.h:59 调用的是 rapidhash（include 在同一文件第 21 行），seed 由 HashSeed(ReadOnlyHeap::EarlyGetReadOnlyRoots(this)) 取（src/objects/string.cc:1870），不是 heap()。以代码为准；hash 分布的统计性质无法在本树验证。"
  - "JSON 解析没有「最大嵌套深度」常量。src/json/json-parser.cc:1438 与 :1499 只做 StackLimitCheck，溢出后退回迭代版 ParseJsonValue。因此「深度 N 一定抛 RangeError」这句话在本树里无法证实，取决于线程栈大小与帧大小。"
  - "--regexp-backtracks-before-fallback 的默认值 50000（src/flags/flag-definitions.h:3604）只在 --enable-experimental-regexp-engine-on-excessive-backtracks 打开且 is_linear_executable 为真时生效（src/regexp/regexp.cc:1245-1255）。该 flag 是 DEFINE_EXPERIMENTAL_FEATURE，本树无法确认它是否进入任何发布配置。"
  - "src/regexp/experimental/ 的 NFA 解释器内部（experimental-interpreter.cc 的指令驱动循环）本文只到「回退到 OneshotExec」这一层，未展开；如需覆盖应另开问题单。"
  - "BigInt 的 V8_ADVANCED_BIGINT_ALGORITHMS 由 GN 参数 v8_advanced_bigint_algorithms = !is_android 决定（gni/v8.gni:269）。因此 Android 上 Toom/FFT/Barrett 的源文件根本不参与编译（BUILD.gn:8216-8222）。本文给出的阈值是 64 位非 Android 的取值；Android 的实际算法集合无法在本树验证。"
  - "IrRegExpData/RegExpData 是 ExposedTrustedObject（src/objects/js-regexp.h:192），其 code 槽经 CodePointerTable 间接寻址。这一层的沙箱语义归 FLOW-08，本文只记录「data 不在主 cage」这一事实，未验证任何沙箱不变量。"
  - "src/numbers/ieee754.cc 只剩 60 行、只实现 math::pow，其余 IEEE754 语义（remainder、fmod 等）走 src/base/ieee754 的不同实现。本文未逐条核对 Math.* 的 ECMAScript 一致性，只覆盖 StringToDouble / DoubleToStringView 两个方向。"
  - "string-case.cc 只做 ASCII 前缀的快速大小写转换，非 ASCII 走 unicode.cc 的表/ICU 分支。本树无 ICU，故 String.prototype.toLowerCase 对非 ASCII 的完整行为不可验证。"
  - "StringToDouble 的正确舍入无法在本树核对：third_party/fast_float 只有 BUILD.gn/README.v8/OWNERS，src/ 由 DEPS:318-319 拉取且不在本树；历史上 V8 自带的 base::Strtod 已在提交 0c4a3fac334（2026-11-02）删除，本文对「正确舍入」的陈述只能依赖 fast_float 的对外契约。"
---

# FLOW-10 内建子系统 —— RegExp / JSON / BigInt / 字符串 / 数字

## 1. 一句话总览

这条流程从 [`RegExpImpl::CompileIrregexpFromSource @ src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100)（正则真正产出机器码/字节码的那一刻）进入，到 [`StringToDouble @ src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953)（把一段字符切片变成 IEEE-754 double）收口，中间横跨四层：**JS 内建/CSA 层**（[`RegExpBuiltinsAssembler::RegExpExecInternal @ src/builtins/builtins-regexp-gen.cc:753`](../../../v8/src/builtins/builtins-regexp-gen.cc#L753)、[`BUILTIN(JsonParse) @ src/builtins/builtins-json.cc:17`](../../../v8/src/builtins/builtins-json.cc#L17)）→ **C++ 算法层**（Zone 上建的正则 Node 图、单遍 JSON 解析器、BigInt 的 ProcessorImpl、StringSearch/StringHasher）→ **表示层**（[`String::Flatten @ src/objects/string-inl.h:943`](../../../v8/src/objects/string-inl.h#L943) 把 cons/sliced/thin 折叠成 SeqString，[`IrRegExpData::ShouldProduceBytecode @ src/objects/js-regexp.cc:293`](../../../v8/src/objects/js-regexp.cc#L293) 决定字节码还是 native）→ **代码生成层**（[`Compiler::Assemble @ src/regexp/regexp-compiler.cc:381`](../../../v8/src/regexp/regexp-compiler.cc#L381) → [`RegExpMacroAssemblerX64::GetCode @ src/regexp/x64/regexp-macro-assembler-x64.cc:1507`](../../../v8/src/regexp/x64/regexp-macro-assembler-x64.cc#L1507)，或 [`IrregexpInterpreter::Match @ src/regexp/regexp-interpreter.cc:1215`](../../../v8/src/regexp/regexp-interpreter.cc#L1215) 的字节码循环）。

五个子系统的共同点是**它们都不走「对象 + Map + IC」那套常规路径**：正则把 pattern 编成 Zone 上的有向图再用裸 `Label*` 发射 x64 机器码；JSON 解析器在裸 `const Char*` 上单遍扫描并直接按反馈 Map 拼对象；BigInt 的运算全程是 `digit_t*` 切片 + 自研分配器；字符串 flatten 之后用 memcpy 式 `WriteToFlat`；数字解析直接吃 `Vector<const uint8_t>` / `Vector<const uc16>` 而转成 double。这几块的「对象层」很薄，重量都在自研数据结构里。

---

## 2. 时序图

主链路（RegExp 编译 + 执行，含两条路）：

```mermaid
sequenceDiagram
    participant JS as JS 源
    participant New as JSRegExp::New
    participant Comp as RegExp::Compile
    participant Parser as ParserImpl::ParsePattern
    participant Init as RegExpImpl::IrregexpInitialize
    participant Ctor as JSRegExp::Initialize
    participant Exec as RegExpBuiltinsAssembler::RegExpExecInternal
    participant Prep as RegExpImpl::IrregexpPrepare
    participant Ens as RegExpImpl::EnsureCompiledIrregexp
    participant Src as RegExpImpl::CompileIrregexpFromSource
    participant Cpl as RegExpImpl::Compile
    participant Cc as Compiler::Assemble
    participant X64 as RegExpMacroAssemblerX64::GetCode
    participant Interp as IrregexpInterpreter::Match
    JS->>New: new RegExp(pattern, flags)
    New->>Ctor: JSRegExp::Initialize
    Ctor->>Comp: RegExp::Compile
    Comp->>Comp: CompilationCacheTable::LookupRegExp
    Comp->>Parser: ParseRegExpFromHeapString
    Parser-->>Comp: Tree + capture_count + simple
    alt ATOM 或 EXPERIMENTAL
      Comp->>Init: RegExpImpl::AtomCompile / ExperimentalRegExp::Initialize
    else IRREGEXP
      Comp->>Init: 只分配 IrRegExpData，code/bytecode 槽为空
    end
    JS->>Exec: /re/.exec(subject)
    Exec->>Prep: type_tag == IRREGEXP
    Prep->>Ens: EnsureCompiledIrregexp(is_one_byte)
    Ens->>Ens: IrRegExpData::ShouldProduceBytecode
    alt kBytecode
      Ens->>Src: CompilationTarget::kBytecode
      Src->>Cpl: Compile(compilation_target)
      Cpl->>Cc: new BytecodeGenerator 作 macro_assembler
      Cc-->>Src: TrustedByteArray
      Src-->>Ens: 装 bytecode 槽 + 把 code 槽指向 RegExpInterpreterTrampoline
      Ens->>Interp: 字节码解释执行
      Interp->>Interp: TierUpTick 递减到 0 后 MarkedForTierUp
    else kNative
      Ens->>Src: CompilationTarget::kNative
      Src->>Cpl: Compile(compilation_target)
      Cpl->>Cc: CreateNativeMacroAssembler → RegExpMacroAssemblerX64
      Cc->>X64: Compiler::Assemble 完毕后取 GetCode()
      Src-->>Ens: 装 code 槽并 clear_bytecode
    end
```

引擎选择与「超量回溯」回退（同一个 `RegExp::Compile` 里的分叉）：

```mermaid
flowchart TD
    A["ParserImpl::ParsePattern"] --> B{"enable_experimental_regexp_engine<br/>或 on_excessive_backtracks ?"}
    B -- 是 --> C["ExperimentalRegExp::CanBeHandled"]
    B -- 否 --> G["is_linear_executable = false"]
    C --> D{"default_to_experimental<br/>或 flags 含 kLinear ?"}
    G --> H{"parse_result.simple 且<br/>非 ignoreCase/sticky 且<br/>HasFewDifferentCharacters 为假 ?"}
    D -- 是 --> E["ExperimentalRegExp::Initialize<br/>Type::EXPERIMENTAL"]
    D -- 否 --> H
    H -- 是 --> F["RegExpImpl::AtomCompile<br/>Type::ATOM"]
    H -- 否 --> I{"tree->IsAtom() 且<br/>非 sticky 且 capture_count == 0 ?"}
    I -- 是 --> F
    I -- 否 --> J["RegExpImpl::IrregexpInitialize<br/>Type::IRREGEXP（惰性编译）"]
    J --> K["EnsureCompiledIrregexp"]
    K --> L["SetBacktrackAndExperimentalFallback<br/>设 backtrack_limit + can_fallback"]
    L --> M{"运行中回溯数 == backtrack_limit ?"}
    M -- 是 --> N["RE_FALLBACK_TO_EXPERIMENTAL (-3)"]
    N --> O["Runtime_RegExpExperimentalOneshotExec"]
```

---

## 3. 分阶段正文

### 3.1 RegExp（一）：`new RegExp` 到「三条引擎分支」

**做什么**
`JSRegExp::New` 先按构造函数建一个空 JSRegExp（`clear_data()` 是为了让 GC 在编译期间看到合法的空槽），再 `Initialize`：把空 pattern 规范化成 `(?:)`、`String::Flatten` 掉 cons、然后进 `RegExp::Compile`。`RegExp::Compile` 先查编译缓存（只按 pattern + flags 做 key，带 backtrack_limit 的直接跳过缓存），未命中则在 `Zone` 上解析 pattern 得到 `regexp::Tree`，然后按四个条件选出 `EXPERIMENTAL` / `ATOM` / `ATOM(via atom_string)` / `IRREGEXP` 之一。

**关键锚点**
- [`JSRegExp::New @ src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156)
- [`RegExp::Compile @ src/regexp/regexp.cc:386`](../../../v8/src/regexp/regexp.cc#L386)
- [`CompilationCacheTable::LookupRegExp @ src/objects/compilation-cache-table.cc:486`](../../../v8/src/objects/compilation-cache-table.cc#L486)
- [`ParserImpl::ParsePattern @ src/regexp/regexp-parser.cc:1027`](../../../v8/src/regexp/regexp-parser.cc#L1027)
- `CompileData::simple` 的赋值：`result->simple = tree->IsAtom() && simple() && capture_count == 0`（[`src/regexp/regexp-parser.cc:3463`](../../../v8/src/regexp/regexp-parser.cc#L3463)）
- [`HasFewDifferentCharacters @ src/regexp/regexp.cc:198`](../../../v8/src/regexp/regexp.cc#L198)
- [`RegExpImpl::AtomCompile @ src/regexp/regexp.cc:898`](../../../v8/src/regexp/regexp.cc#L898)
- [`ExperimentalRegExp::CanBeHandled @ src/regexp/experimental/experimental.cc:19`](../../../v8/src/regexp/experimental/experimental.cc#L19)
- [`RegExpImpl::IrregexpInitialize @ src/regexp/regexp.cc:1345`](../../../v8/src/regexp/regexp.cc#L1345)

**为什么这么设计**
`ATOM` 这一支的存在理由写在 `HasFewDifferentCharacters` 的注释里：如果 pattern 是纯字面量且**字符种类够多**，`StringSearch` 的 Boyer-Moore 跳表比 irregexp 的 lookahead 更快；反过来 `/aaaaaaa/` 这种「长度 > 2 且不同字符数 × 3 ≤ 长度」的低字母表模式，反而该交给 irregexp 的 Boyer-Moore 频繁字符分析。`EXPERIMENTAL` 是 O(n) 的 Thompson NFA 模拟，只有在 pattern 不含反向引用/lookaround/原子组、量词范围有界时才能用（`CanBeHandled`），所以它必然要有一条「先按 IRREGEXP 编、跑爆了再回退」的兜底路径。`IRREGEXP` 的初始化只分配 `IrRegExpData` 并把 code/bytecode 槽置空——因为一个正则可能被 1 字节 subject 用也可能被 2 字节 subject 用，两者的机器码不同，提前编是浪费。

**常见误解**
「`new RegExp` 就会编译出机器码」是错的。`IrregexpInitialize` 只写元数据（`irregexp_data` 的 factory 路径里 `clear_latin1_code()` / `clear_uc16_code()` 全清），真正的编译推迟到**第一次以特定编码的 subject 执行**时。第二个误解是「`l` flag 一定成功」：`flags & JSRegExp::kLinear` 但 `is_linear_executable == false` 时会抛 `Error::kNotLinear`（[`src/regexp/regexp.cc:442-447`](../../../v8/src/regexp/regexp.cc#L442-L447)），不是静默降级。

---

### 3.2 RegExp（二）：首执行、tier-up 判据与 backtrack 拦截点

**做什么**
`exec` 走 CSA 的 `RegExpExecInternal`，按 `type_tag` 分派：`ATOM` 进 `AtomExecRaw*`，`EXPERIMENTAL` 进 `ExperimentalRegExp`，`IRREGEXP` 进 `RegExp::Exec` → `IrregexpExec`。`IrregexpExec` 先 `String::Flatten`，再做**两种急迫 tier-up 判定**，然后 `IrregexpPrepare` → `EnsureCompiledIrregexp`。后者用两个布尔量决定动作：`needs_initial_compilation = !has_code(is_one_byte)` 与 `needs_tier_up_compilation = MarkedForTierUp() && (has_bytecode || needs_initial_compilation)`；编译目标由 `ShouldProduceBytecode()` 决定。native 路径装 `Code` 后立刻 `clear_bytecode`（省内存，也让「已 tier-up」这件事可由状态本身表达）；字节码路径装 `TrustedByteArray` 并把 `code` 槽指向 `RegExpInterpreterTrampoline`。

**关键锚点**
- [`RegExpBuiltinsAssembler::RegExpExecInternal @ src/builtins/builtins-regexp-gen.cc:753`](../../../v8/src/builtins/builtins-regexp-gen.cc#L753)
- [`RegExpImpl::IrregexpExec @ src/regexp/regexp.cc:1457`](../../../v8/src/regexp/regexp.cc#L1457)
- [`JSRegExp::kTierUpForSubjectLengthValue @ src/objects/js-regexp.h:162`](../../../v8/src/objects/js-regexp.h#L162)（= 1000）
- [`IrRegExpData::MarkTierUpForNextExec @ src/objects/js-regexp.cc:288`](../../../v8/src/objects/js-regexp.cc#L288)
- [`RegExpImpl::IrregexpPrepare @ src/regexp/regexp.cc:1361`](../../../v8/src/regexp/regexp.cc#L1361)
- [`RegExpImpl::EnsureCompiledIrregexp @ src/regexp/regexp.cc:1016`](../../../v8/src/regexp/regexp.cc#L1016)
- [`IrRegExpData::ShouldProduceBytecode @ src/objects/js-regexp.cc:293`](../../../v8/src/objects/js-regexp.cc#L293)
- [`IrRegExpData::MarkedForTierUp @ src/objects/js-regexp.cc:265`](../../../v8/src/objects/js-regexp.cc#L265)
- 初始 ticks：`set_ticks_until_tier_up(v8_flags.regexp_tier_up ? v8_flags.regexp_tier_up_ticks : JSRegExp::kUninitializedValue)`（[`src/heap/factory.cc:4753-4755`](../../../v8/src/heap/factory.cc#L4753-L4755)）
- [`IrregexpInterpreter::Match @ src/regexp/regexp-interpreter.cc:1215`](../../../v8/src/regexp/regexp-interpreter.cc#L1215)（入口处 `TierUpTick()`）
- [`RegExpImpl::CompileIrregexpFromBytecode @ src/regexp/regexp.cc:1265`](../../../v8/src/regexp/regexp.cc#L1265)（`--regexp-assemble-from-bytecode` 时从既有字节码直接汇编，避免重解析）

**为什么这么设计**
tier-up 的动机是「编一次就用的正则不值得发机器码」，但 `--regexp-tier-up-ticks` 默认 0（[`src/flags/flag-definitions.h:3504`](../../../v8/src/flags/flag-definitions.h#L3504)），意味着 `MarkedForTierUp()` 从分配那一刻就为真、`ShouldProduceBytecode()` 恒为 false——即**默认已经是单级（直接 native）**，两级流水线需要显式给非 0 ticks 才启用。flag 注释把这件事说得很直白：`regexp_jit_all` 只是「单级默认」的别名，而 `--regexp-interpret-all` 与 `--regexp-tier-up` 是 `DEFINE_NEG_IMPLICATION` 关系，jitless 下 `regexp_jit_all` 被反蕴含关掉。两种急迫 tier-up 各有理由：subject 长度 ≥ 1000 时解释器明显慢于机器码，干脆别解释了；`original_register_count < result_offsets_vector_length` 表示调用方给了多组输出槽（global 模式），而**解释器一次只产一个匹配**，所以也必须升到 native。

**常见误解**
最容易搞反的是「默认先解释再编译」。默认 ticks = 0 时 `ShouldProduceBytecode()` 为 false，首编就出 native——`docs/regexp/architecture.md:70-98` 的描述与代码不符，见 §7。真正的两级只在 `--regexp-tier-up-ticks=N`（N>0）或 `--regexp-assemble-from-bytecode` 的特殊路径下出现：后者在 `needs_initial_compilation` 为真时**先编字节码再立刻汇编**（[`src/regexp/regexp.cc:1270-1280`](../../../v8/src/regexp/regexp.cc#L1270-L1280) 的注释正是解释这个 ticks=0 的例外）。

**backtrack limit 在哪拦**
- 语义常量：[`JSRegExp::kNoBacktrackLimit @ src/objects/js-regexp.h:158`](../../../v8/src/objects/js-regexp.h#L158)（= 0，含义是「无限制」）
- 装配点：[`SetBacktrackAndExperimentalFallback @ src/regexp/regexp.cc:1241`](../../../v8/src/regexp/regexp.cc#L1241)——只有 `enable_experimental_regexp_engine_on_excessive_backtracks` 且 `is_linear_executable` 时，才把 limit 设成 `regexp_backtracks_before_fallback`（默认 50000，[`src/flags/flag-definitions.h:3604`](../../../v8/src/flags/flag-definitions.h#L3604)）并 `set_can_fallback(true)`；否则 limit 保持 `kNoBacktrackLimit` 且 `can_fallback(false)`。
- 解释器拦截：[`IrregexpInterpreter::Backtrack @ src/regexp/regexp-interpreter.cc:643`](../../../v8/src/regexp/regexp-interpreter.cc#L643)，`if (++backtrack_count == backtrack_limit) return return_code;`，`return_code` 在发射字节码时就定好（[`BytecodeGenerator::Backtrack @ src/regexp/regexp-bytecode-generator.cc:307`](../../../v8/src/regexp/regexp-bytecode-generator.cc#L307) 选 `RE_FALLBACK_TO_EXPERIMENTAL` 还是 `RE_FAILURE`）。
- x64 native 拦截：[`RegExpMacroAssemblerX64::EmitBacktrack @ src/regexp/x64/regexp-macro-assembler-x64.cc:159`](../../../v8/src/regexp/x64/regexp-macro-assembler-x64.cc#L159)，`incq` 计数器后 `cmpq` 与 `backtrack_limit()` 比较，命中则 `jmp fallback_label_`（`can_fallback()` 为真）或直接 `Fail()`。
- 回退消费点：[`kInternalRegExpFallbackToExperimental @ src/regexp/regexp.h:155`](../../../v8/src/regexp/regexp.h#L155)（= -3）→ CSA 侧 `Goto(&retry_experimental)` → [`Runtime_RegExpExperimentalOneshotExec @ src/runtime/runtime-regexp.cc:994`](../../../v8/src/runtime/runtime-regexp.cc#L994)。

---

### 3.3 JSON：`BUILTIN(JsonParse)` → 单遍解析 → 直接拼对象

**做什么**
`JsonParse` 先把入参 `ToString` 再 `String::Flatten`，然后按 `IsOneByteRepresentationUnderneath` 选 `JsonParser<uint8_t>` 或 `<uint16_t>`（模板实例化，两条编码各一份代码）。`Parse` 里先判断 reviver 是否 callable：callable 时走 `ParseJsonValue<true>()`（迭代 + 显式 `JsonContinuations` 栈，因为还要记录每个值的源码区间给 reviver），否则走 `ParseJsonValueRecursive()`（C++ 递归）。对象/数组各自在 `StackLimitCheck` 溢出时**降级到迭代版**。字符串先作为 `JsonString`（start/length/是否需要转码/是否 internalize）留在栈上，到 `MakeString` 才真正建 String；数字优先在 `int32` 里滚（≤9 位十进制必为 Smi），滚不动才交给 fast_float。对象的属性名先跟「上一次解析出的对象的 Map」逐位比对，全中就直接按该 Map 分配并填 in-object 字段。

**关键锚点**
- [`BUILTIN(JsonParse) @ src/builtins/builtins-json.cc:17`](../../../v8/src/builtins/builtins-json.cc#L17)
- [`JsonParser<Char>::Parse @ src/json/json-parser.cc:2413`](../../../v8/src/json/json-parser.cc#L2413)
- [`JsonParser<Char>::ParseJson @ src/json/json-parser.cc:667`](../../../v8/src/json/json-parser.cc#L667)
- [`JsonParser<Char>::ParseRawJson @ src/json/json-parser.cc:975`](../../../v8/src/json/json-parser.cc#L975)（`JSON.rawJSON` 的校验路径，与主解析分开）
- [`JsonParser<Char>::ParseJsonValue @ src/json/json-parser.cc:1618`](../../../v8/src/json/json-parser.cc#L1618)（迭代版）
- [`JsonParser<Char>::ParseJsonValueRecursive @ src/json/json-parser.cc:1018`](../../../v8/src/json/json-parser.cc#L1018)（递归版）
- [`JsonParser<Char>::ParseJsonObject @ src/json/json-parser.cc:1438`](../../../v8/src/json/json-parser.cc#L1438)、[`ParseJsonArray @ src/json/json-parser.cc:1499`](../../../v8/src/json/json-parser.cc#L1499)（两处 StackLimitCheck + 降级）
- [`JsonParser<Char>::ParseFastJsonObjectProperties @ src/json/json-parser.cc:1268`](../../../v8/src/json/json-parser.cc#L1268)
- [`JSDataObjectBuilder::TryBuildFastObject @ src/objects/js-data-object-builder-inl.h:436`](../../../v8/src/objects/js-data-object-builder-inl.h#L436)
- [`JsonParser<Char>::BuildJsonObject @ src/json/json-parser.cc:853`](../../../v8/src/json/json-parser.cc#L853)
- [`JsonParser<Char>::ParseJsonNumberAsDoubleOrSmi @ src/json/json-parser.cc:1934`](../../../v8/src/json/json-parser.cc#L1934)、[`ParseGeneralJsonNumberAsDoubleOrSmi @ src/json/json-parser.cc:1981`](../../../v8/src/json/json-parser.cc#L1981)
- [`JsonParser<Char>::SkipWhitespace @ src/json/json-parser.cc:1060`](../../../v8/src/json/json-parser.cc#L1060)、[`MakeString @ src/json/json-parser.cc:2122`](../../../v8/src/json/json-parser.cc#L2122)
- [`JsonParseInternalizer::Internalize @ src/json/json-parser.cc:200`](../../../v8/src/json/json-parser.cc#L200)（reviver 的后序重入）
- [`json_parse_max_heuristically_internalized_strings @ src/flags/flag-definitions.h:899`](../../../v8/src/flags/flag-definitions.h#L899)（默认 100000）
- [`JsonStringifier::Serialize_ @ src/json/json-stringifier.cc:882`](../../../v8/src/json/json-stringifier.cc#L882)、[`JsonStringifier::SerializeJSObject @ src/json/json-stringifier.cc:1299`](../../../v8/src/json/json-stringifier.cc#L1299)、[`JsonStringify @ src/json/json-stringifier.cc:3601`](../../../v8/src/json/json-stringifier.cc#L3601)

**为什么这么设计（为什么能比 eval 快）**
1. **没有前端**：不建 token 流、不建 AST、不建 scope、不产字节码、不进优化器。`src/json/json-parser.cc` 全文没有 include 任何 `src/parsing/` 头（实测 grep 0 命中），它和 FLOW-01 的 Parser 是**两套完全独立的实现**，只共用底层工具（`String::Flatten`、`CharTraits`、`StringHasher`、`char-predicates-inl.h`、fast_float）。
2. **单遍 + 定长前瞻**：一个 256 项的 `one_char_json_tokens` 表把「下一个字符是什么 token」变成一次查表；`LocalCursor` 把 `cursor_` 提到寄存器里（[`src/json/json-parser.h:206-230`](../../../v8/src/json/json-parser.h#L206-L230) 的注释解释了为什么直接写 `this->cursor_` 会被 `-fno-strict-aliasing` 卡住）。
3. **形状复用**：解析 `[{...},{...}]` 时，前一个元素的 Map 被当作 feedback 传给下一个元素（[`src/json/json-parser.cc:1593-1602`](../../../v8/src/json/json-parser.cc#L1593-L1602)），`ParseJsonObject` 再按 `DescriptorArray::FastIterableState` 的 `kJsonFast` / `kJsonSlow` / `kUnknown` 三态决定走哪条属性扫描（[`src/objects/descriptor-array.h:131-132`](../../../v8/src/objects/descriptor-array.h#L131-L132)），全中时 `TryBuildFastObject` 直接按既有布局分配，跳过 `CreateDataProperty` 与 transition tree 行走。
4. **延迟分配数字与字符串**：数组先用 `smi_elements_` / `double_elements_` 两个 `SmallVector` 攒着，确定 elements kind 后一次性建 `FixedArray`/`FixedDoubleArray`；字符串若不需转码也不做 key，就只记 `JsonString` 描述符。
5. **受控的 internalize 预算**：属性名 internalize 会让长跑解析不断往 StringTable 里塞，所以给了 100000 条的启发式预算，超了就退化成普通字符串。

**常见误解**
「JSON.parse 和 eval 共用 parser 所以只是少了作用域分析」——不对，是两套独立 parser，JSON 的实现根本看不到 `src/parsing/`。第二个误解是「JSON 解析有递归深度上限」：代码里没有 `kMaxDepth` 之类的常量，`ParseJsonObject` / `ParseJsonArray` 只查 `StackLimitCheck`，溢出就切到迭代版继续，能解析多深取决于栈大小而不是常量。第三个误解是「解析器持有 Handle 就一定安全」：它其实持有一根指向 `SeqString` 内部的裸 `const Char*`，靠 `AddGCEpilogueCallback`（[`src/json/json-parser.cc:440`](../../../v8/src/json/json-parser.cc#L440)）在 GC 后回填 `cursor_`/`end_`（`UpdatePointers`）；external string 分支则根本不注册回调（地址不会动）。

---

### 3.4 BigInt：字符串 ↔ 数字，以及「算法切换判据到底在哪」

**做什么**
字符串 → BigInt：`StringToBigIntHelper` 持有一个 `FromStringAccumulator`，按 radix 把十进制块（`digit_t` 能装下的最大倍数）攒成 parts（前 8 个 part 在栈上，超过才落到 `GrowableDigitsVector`），再由 `BigInt::Allocate` 分配 `MutableBigInt` 并调 `isolate->bigint_processor()->FromString`。BigInt → 字符串：`BigInt::ToString` 对「1 个 digit + 十进制」走内联快路，其余先算保守长度再 `processor()->ToString`，最后右裁长度。Processor 是 per-Isolate 的（`bigint_processor_`），分配器与中断检查都由注入的 `bigint::Platform` 提供。

**关键锚点**
- [`StringToBigIntHelper @ src/numbers/conversions.cc:993`](../../../v8/src/numbers/conversions.cc#L993)
- [`BigInt::Allocate @ src/objects/bigint.cc:1264`](../../../v8/src/objects/bigint.cc#L1264)
- [`BigInt::ToString @ src/objects/bigint.cc:906`](../../../v8/src/objects/bigint.cc#L906)（内联快路在 `:916`，`length() == 1 && radix == 10`）
- [`ProcessorImpl::FromString @ src/bigint/fromstring.cc:304`](../../../v8/src/bigint/fromstring.cc#L304)
- [`ProcessorImpl::FromStringClassic @ src/bigint/fromstring.cc:14`](../../../v8/src/bigint/fromstring.cc#L14)、[`ProcessorImpl::FromStringBasePowerOfTwo @ src/bigint/fromstring.cc:239`](../../../v8/src/bigint/fromstring.cc#L239)
- [`ProcessorImpl::ToString @ src/bigint/tostring.cc:559`](../../../v8/src/bigint/tostring.cc#L559)
- [`FromStringAccumulator @ src/bigint/bigint-inl.h:137`](../../../v8/src/bigint/bigint-inl.h#L137)（`kStackParts = 8`）
- [`kInlineThreshold @ src/bigint/bigint-inl.h:273`](../../../v8/src/bigint/bigint-inl.h#L273)（= `kStackParts * kDigitBits * 100 / 517`）
- [`Processor @ src/bigint/bigint.h:316`](../../../v8/src/bigint/bigint.h#L316)、[`Platform @ src/bigint/bigint.h:200`](../../../v8/src/bigint/bigint.h#L200)、[`kMaxCachedModDivisorSize @ src/bigint/bigint.h:352`](../../../v8/src/bigint/bigint.h#L352)
- [`BigIntPlatform @ src/execution/isolate.cc:6000`](../../../v8/src/execution/isolate.cc#L6000)（`InterruptRequested` = `StackLimitCheck::InterruptRequested() && HasTerminationRequest()`）

**算法切换：判据代码位置与阈值常量**

阈值全部集中在 `src/bigint/bigint-inl.h` 的 `namespace config`，且按 32/64 位分两套（x64 取 64 位那一套；`kDigitBits = 64`，见 [`src/bigint/bigint.h:52`](../../../v8/src/bigint/bigint.h#L52) 与 `kLog2DigitBits = 6`）：

判据代码位置（三处乘法、两处除法、两处字符串互转、一处取模）：

- 乘法：[`ProcessorImpl::Multiply @ src/bigint/bigint-internal.cc:29`](../../../v8/src/bigint/bigint-internal.cc#L29) 先处理 len==0、单 digit、然后按较短乘数长度分流；超过 schoolbook 门槛后进 [`ProcessorImpl::MultiplyLarge @ src/bigint/bigint-internal.cc:47`](../../../v8/src/bigint/bigint-internal.cc#L47)，它内含 Karatsuba / Toom-Cook / FFT 的三岔口。
- 除法与取模：[`Processor::DivideLarge @ src/bigint/bigint-internal.cc:67`](../../../v8/src/bigint/bigint-internal.cc#L67) 与 [`Processor::ModuloLarge @ src/bigint/bigint-internal.cc:91`](../../../v8/src/bigint/bigint-internal.cc#L91)，两者同构，都是一条 schoolbook 门槛加一条 Barrett 门槛；除取模额外多一条「被除数长度 == 除数长度时强制走 Burnikel-Ziegler」的条件。
- 字符串 → BigInt：[`ProcessorImpl::FromString @ src/bigint/fromstring.cc:304`](../../../v8/src/bigint/fromstring.cc#L304)，四路分派（全内联 / 全零 / 2 的幂 radix / 按 ResultLength 比门槛）。
- BigInt → 字符串：[`ProcessorImpl::ToString @ src/bigint/tostring.cc:559`](../../../v8/src/bigint/tostring.cc#L559)，只比 X.len() 与门槛。
- 长度估算：[`DivideResultLength @ src/bigint/bigint-inl.h:1236`](../../../v8/src/bigint/bigint-inl.h#L1236)，Barrett 需要额外一个 digit 的临时空间，估算时按门槛决定要不要留。
- 中断检查：`AddWorkEstimate`，按累计工作量门槛决定是否查询 embedder。

阈值常量全部集中在 `src/bigint/bigint-inl.h` 的 `namespace config`，按 32/64 位分两套（x64 取 64 位分支；`kDigitBits = 64`，见 [`src/bigint/bigint.h:52`](../../../v8/src/bigint/bigint.h#L52) 与同文件第 43 行的 `kLog2DigitBits = 6`）：

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `kKaratsubaThreshold` | [`src/bigint/bigint-inl.h:51`](../../../v8/src/bigint/bigint-inl.h#L51) | = 34 digit；较短乘数 < 34 走 schoolbook，x64 上约 2176 bit |
| 2 | `kBurnikelThreshold` | [`src/bigint/bigint-inl.h:52`](../../../v8/src/bigint/bigint-inl.h#L52) | = 57 digit；除数 < 57 走 schoolbook 除法 |
| 3 | `kNewtonInversionThreshold` | [`src/bigint/bigint-inl.h:53`](../../../v8/src/bigint/bigint-inl.h#L53) | = 25；Barrett 内部牛顿求逆的基例切换点 |
| 4 | `kToomThreshold` | [`src/bigint/bigint-inl.h:57`](../../../v8/src/bigint/bigint-inl.h#L57) | = 210 digit；Karatsuba 让位给 Toom-Cook 的门槛 |
| 5 | `kFftThreshold` | [`src/bigint/bigint-inl.h:72`](../../../v8/src/bigint/bigint-inl.h#L72) | = 720 digit（64 位分支）；Toom-Cook 让位给 FFT |
| 6 | `kFftInnerThreshold` | [`src/bigint/bigint-inl.h:73`](../../../v8/src/bigint/bigint-inl.h#L73) | = 200（64 位分支）；FFT 内层是否再递归的判据 |
| 7 | `kBarrettThreshold` | [`src/bigint/bigint-inl.h:77`](../../../v8/src/bigint/bigint-inl.h#L77) | = 13000 digit（64 位分支）；Burnikel-Ziegler 让位给 Barrett |
| 8 | `kToStringFastThreshold` | [`src/bigint/bigint-inl.h:79`](../../../v8/src/bigint/bigint-inl.h#L79) | = 23 digit；ToString 走 divide-and-conquer 的门槛 |
| 9 | `kFromStringLargeThreshold` | [`src/bigint/bigint-inl.h:80`](../../../v8/src/bigint/bigint-inl.h#L80) | = 25 digit；FromString 走平衡树合并的门槛 |
| 10 | `kWorkEstimateThreshold` | [`src/bigint/bigint-internal.h:68`](../../../v8/src/bigint/bigint-internal.h#L68) | = 5000000；每累计约 500 万单位工作量查一次中断 |

32 位分支的对应值是另一套（`kFftThreshold` = 1100、`kBarrettThreshold` = 22000、`kToStringFastThreshold` = 38、`kFromStringLargeThreshold` = 165），本文只写 x64 用到的 64 位分支。

**决定「哪一套算法集合存在」的上层开关**：`V8_ADVANCED_BIGINT_ALGORITHMS`。
- GN 参数默认值：`v8_advanced_bigint_algorithms = !is_android`（[`gni/v8.gni:269`](../../../v8/gni/v8.gni#L269)，注释说明「约 10–30 KB 二进制体积，Android 上关掉省体积」）
- 宏注入：`if (v8_advanced_bigint_algorithms) { defines += [ "V8_ADVANCED_BIGINT_ALGORITHMS" ] }`（[`BUILD.gn:1689`](../../../v8/BUILD.gn#L1689)）
- 源文件级裁剪：`div-barrett.cc`、`mul-fft.cc`、`mul-toom.cc` 三个文件只在宏打开时进 `sources`（[`BUILD.gn:8216-8222`](../../../v8/BUILD.gn#L8216-L8222)）
- 因此宏关闭时（Android）`MultiplyLarge` 直接 `return MultiplyKaratsuba(...)`、除法只有 Burnikel-Ziegler（[`src/bigint/bigint-internal.cc:52-57`](../../../v8/src/bigint/bigint-internal.cc#L52-L57) 与 `:78-86` 的 `#if !V8_ADVANCED_BIGINT_ALGORITHMS` 分支）。

**为什么这么设计**
注释把取舍写得很实在：「schoolbook 与下一档的阈值在所有平台上都非常清晰」（`kKaratsubaThreshold` 上方的注释）、「x64 上 Toom 与 Karatsuba 在 200–400 digit 之间性能非常接近，ia32 上 Toom 从 200 左右开始赢」（`kToomThreshold` 上方）、「Burnikel 与 Barrett 在 10K–20K / 9K–13K digit 之间互有胜负」。也就是说阈值是**实测出来的平台相关常数，不是复杂度分析的产物**。另一条设计主线是**可中断**：所有长跑操作都通过 `Platform::InterruptRequested()` 暴露给 embedder，`AddWorkEstimate` 每 500 万单位查一次，命中就置 `Status::kInterrupted`，`BigInt::ToString` 见到它转成 `TerminateExecution()`。这在 JS 里是必需的——否则 `(10n**10000000n).toString()` 会把 Isolate 卡死。

**常见误解**
「Karatsuba 阈值 34 是 34 个十进制位」——错，是 34 个 **digit**，x64 上 digit = `uintptr_t` = 64 bit，约等于 655 个十进制位。第二个误解是「算法切换在运行时按数值大小动态测速」：完全静态，只看长度比较。第三个误解是「BigInt 运算会把中间结果放堆上让 GC 管」：不是，`Digits`/`RWDigits` 只是 `digit_t*` + 长度的视图（[`src/bigint/bigint.h:58`](../../../v8/src/bigint/bigint.h#L58)、`:141`），临时 buffer 由 `Platform::Allocate` 在 V8 堆之外分配，所以 `src/bigint/` 里 `DisallowGarbageCollection` 出现 0 次——它压根不碰堆对象。

---

### 3.5 字符串：Flatten / cons / sliced / external / hash

**做什么**
`String::Flatten` 是这一节的枢纽：直连表示（Seq/External）直接返回；非平的 `ConsString` 走 `SlowFlatten`——按总长度分配一个 `SeqOneByteString` 或 `SeqTwoByteString`，`WriteToFlat2` 迭代拷贝全部叶子，然后**原地把这个 ConsString 改成退化形**（`first` = 新平串，`second` = 空串），于是「平」这件事由 `second()->length() == 0` 表达，原对象身份不变，其他指向它的引用不用重 flatten。`ThinString` 直接解引用到 `actual()`。哈希是惰性的：第一次需要时 `ComputeAndSetRawHash` 穿透 sliced 的 offset、cons 的 first、thin 的 actual，再对**底层直连串**算哈希。

**关键锚点**
- [`String::Flatten @ src/objects/string-inl.h:943`](../../../v8/src/objects/string-inl.h#L943)
- [`String::SlowFlatten @ src/objects/string-inl.h:866`](../../../v8/src/objects/string-inl.h#L866)
- Torque 侧孪生实现：`StringSlowFlatten @ src/objects/string.tq:228`（[`src/objects/string-inl.h:858`](../../../v8/src/objects/string-inl.h#L858) 的注释要求两者保持同步）
- [`ConsString::kMinLength @ src/objects/string.h:1113`](../../../v8/src/objects/string.h#L1113)（= 13，短于此直接建平串）
- [`FactoryBase<Impl>::NewConsString @ src/heap/factory-base.cc:828`](../../../v8/src/heap/factory-base.cc#L828)（含 `length < ConsString::kMinLength` 分支与 `MakeOrFindTwoCharacterString`）
- [`String::WriteToFlat @ src/objects/string.cc:678`](../../../v8/src/objects/string.cc#L678)、[`ConsStringIterator::Initialize @ src/objects/string.cc:2152`](../../../v8/src/objects/string.cc#L2152)
- [`String::IsOneByteRepresentationUnderneath @ src/objects/string-inl.h:518`](../../../v8/src/objects/string-inl.h#L518)
- 四种表示：[`ConsString @ src/objects/string.h:1082`](../../../v8/src/objects/string.h#L1082)、[`ThinString @ src/objects/string.h:1153`](../../../v8/src/objects/string.h#L1153)、[`SlicedString @ src/objects/string.h:1204`](../../../v8/src/objects/string.h#L1204)、[`ExternalString @ src/objects/string.h:1300`](../../../v8/src/objects/string.h#L1300)
- sliced 的门槛与开关：`--string-slices` 默认 true（[`src/flags/flag-definitions.h:1110`](../../../v8/src/flags/flag-definitions.h#L1110)，`DEFINE_BOOL_READONLY`），`length < SlicedString::kMinLength` 时改复制（[`src/heap/factory.cc:1414`](../../../v8/src/heap/factory.cc#L1414)）；[`NewSubString @ src/heap/factory.h:449`](../../../v8/src/heap/factory.h#L449)
- [`String::ComputeAndSetRawHash @ src/objects/string.cc:1857`](../../../v8/src/objects/string.cc#L1857)、[`HashString @ src/objects/string.cc:1817`](../../../v8/src/objects/string.cc#L1817)
- [`String::kMaxHashCalcLength @ src/objects/string.h:558`](../../../v8/src/objects/string.h#L558)（= 16383）
- [`StringHasher::GetTrivialHash @ src/strings/string-hasher-inl.h:101`](../../../v8/src/strings/string-hasher-inl.h#L101)（长度 > 16383 时 hash 就是 length）
- [`StringHasher::HashSequentialString @ src/strings/string-hasher-inl.h:298`](../../../v8/src/strings/string-hasher-inl.h#L298) → `rapidhash`（同文件 `:59`）
- [`HashSeed::InitializeRoots @ src/numbers/hash-seed.cc:85`](../../../v8/src/numbers/hash-seed.cc#L85)
- 搜索：[`StringSearch @ src/strings/string-search.h:59`](../../../v8/src/strings/string-search.h#L59)、[`kBMMinPatternLength @ src/strings/string-search.h:28`](../../../v8/src/strings/string-search.h#L28)（= 7）、[`StringSearch<PatternChar, SubjectChar>::BoyerMooreHorspoolSearch @ src/strings/string-search.h:501`](../../../v8/src/strings/string-search.h#L501)
- 大小写：[`FastAsciiConvert @ src/strings/string-case.cc:105`](../../../v8/src/strings/string-case.cc#L105)、[`FastAsciiCasePrefixLength @ src/strings/string-case.cc:63`](../../../v8/src/strings/string-case.cc#L63)
- Unicode：[`Uppercase::Is @ src/strings/unicode.cc:337`](../../../v8/src/strings/unicode.cc#L337)

**为什么这么设计**
四种表示对应四个不同的成本项：`ConsString` 把 O(n) 的拼接降成 O(1)（代价是读取要遍历树），`SlicedString` 把 substring 降成 O(1)（代价是父串不能回收，且不能嵌套 slice，所以 slice 一个 slice 会把 offset 累加到同一个 parent 上），`ExternalString` 让 embedder 的 buffer 零拷贝进 V8（代价是访问可能要过虚函数，所以有缓存 `resource_data_` 的变体），`ThinString` 让「已被 internalize 的旧字符串」原地变成转发指针（代价是指针同一性会随 GC 改变）。`String::Flatten` 的「原地退化」是关键技巧：如果返回新串而让旧 cons 留着，所有其他持有者都要再 flatten 一次，而且 GC 需要额外的 shortcut 处理才能回收它。哈希的 16383 截断是刻意的：超长字符串哈希代价高且几乎不会作为属性名，`GetTrivialHash(length)` 只保证「不同长度不同 hash」，把成本降到 O(1)。

**常见误解**
「字符串 hash 在创建时就算好、保存在对象里用于快速比较」——错。指针相等才是快路径（靠 internalize 保证），hash 只在真正需要时算；而且超过 16383 字符的串 hash 退化成纯长度，长串之间会大量碰撞。第二个误解是「`SlicedString` 可以嵌套」：代码保证 parent 一定是 Seq 或 External，slice 一个 slice 会把 offset 相加后指向同一个 parent（[`src/heap/factory.cc:1419-1424`](../../../v8/src/heap/factory.cc#L1419-L1424)）。第三个误解是「flatten 会返回一个新对象、旧对象作废」：`String::Flatten` 明确是**原地**的，`string->IsFlat()` 在调用后就为真（[`src/objects/string.h:299-311`](../../../v8/src/objects/string.h#L299-L311) 的注释）。

---

### 3.6 数字：`StringToDouble` 为什么不用 `strtod`

**做什么**
`StringToDouble` 是纯函数式的字符切片 → double：先跳空白，再识别 `0x`/`0o`/`0b` 前缀（走整数路径 `InternalStringToIntDouble<N>`），否则调 `fast_float::from_chars_advanced`（配置 `general | no_infnan | allow_leading_plus`），失败时手工处理 `Infinity` / `+Infinity` / `-Infinity`，并按 `ConversionFlag` 决定是否容忍尾部垃圾。反方向 `DoubleToStringView` 用 dragonbox 产最短往返表示（整数值走整数快路），而 `toFixed`/`toPrecision`/`toExponential` 这些需要指定有效位数的走另一条 `base::DoubleToAscii`。

**关键锚点**
- [`StringToDouble @ src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953)（三个重载：`const char*`、`Vector<const uint8_t>`、`Vector<const uc16>`，都在 `:945-963`）
- [`InternalStringToDouble @ src/numbers/conversions.cc:841`](../../../v8/src/numbers/conversions.cc#L841)
- [`InternalStringToIntDouble @ src/numbers/conversions.cc:373`](../../../v8/src/numbers/conversions.cc#L373)
- fast_float 调用与选项：[`src/numbers/conversions.cc:892-898`](../../../v8/src/numbers/conversions.cc#L892-L898)（`chars_format::general | no_infnan | allow_leading_plus`）
- [`StringToInt @ src/numbers/conversions.cc:987`](../../../v8/src/numbers/conversions.cc#L987)（`parseInt` 路径，用 `NumberParseIntHelper`）
- [`DoubleToStringView @ src/numbers/conversions.cc:1152`](../../../v8/src/numbers/conversions.cc#L1152)，dragonbox 在 `:1168`
- [`DoubleToAscii @ src/base/numbers/dtoa.cc:32`](../../../v8/src/base/numbers/dtoa.cc#L32)（`toFixed`/`toPrecision`/`toExponential` 用，调用点在 [`src/numbers/conversions.cc:1263`](../../../v8/src/numbers/conversions.cc#L1263)、`:1357`、`:1361`、`:1392`）
- [`FastDtoa @ src/base/numbers/fast-dtoa.cc:716`](../../../v8/src/base/numbers/fast-dtoa.cc#L716)（Grisu 快路）
- [`kDoubleToStringMinBufferSize @ src/numbers/conversions.h:198`](../../../v8/src/numbers/conversions.h#L198)（= 100）
- 往返自检：`IsSpecialIndex` 里的慢路径会用 `DoubleToStringView(StringToDouble(s)) == s` 反验（[`src/numbers/conversions.cc:1632-1644`](../../../v8/src/numbers/conversions.cc#L1632-L1644)）
- [`HashSeed::InitializeRoots @ src/numbers/hash-seed.cc:85`](../../../v8/src/numbers/hash-seed.cc#L85)、[`MathRandom::InitializeAndMaybeRefillCache @ src/numbers/math-random.cc:44`](../../../v8/src/numbers/math-random.cc#L44)

**为什么不能用 libc 的 `strtod`**
1. **locale 依赖**：`strtod` 的小数点来自 C locale（`LC_NUMERIC`），而 ECMAScript 的 `StrDecimalLiteral` 永远只认 `.`。一个被 embedder 改成 `de_DE` 的进程会让 `Number("1.5")` 变成 1（或 15）。fast_float 用显式 `chars_format` 完全绕开 locale。
2. **正确舍入**：ES 要求按 round-to-nearest-even 得到**最近的可表示 double**，而 `strtod` 的正确舍入实现质量依 libc 而异。这正是历史包袱的来源：V8 曾自带 `base::Strtod`（`src/base/numbers/strtod.cc`，含 bignum 回退），该文件在提交 `0c4a3fac334`「[numbers] Replace base::Strtod with fast_float and remove strtod」（2026-11-02）里被删除，同时删掉了 `test/unittests/numbers/strtod-unittest.cc`（479 行）。现在是「正确舍入这件事外包给 fast_float」。
3. **不能要求 C 字符串**：`strtod` 要 NUL 结尾的 `char*`，而 V8 手上是 `Vector<const uint8_t>` 或 `Vector<const uc16>` 的切片，可能只是某个更大串的一段。fast_float 对 `char` / `char16_t` 模板化，[`conversions.cc:886-890`](../../../v8/src/numbers/conversions.cc#L886-L890) 的注释正是在做这个指针 reinterpret。
4. **语义不同**：`strtod` 会吃 `inf`/`nan`/`infinity` 等扩展形式、行为随实现变化；ES 只认 `Infinity` 这一种拼写且区分正负号。所以选项里显式 `no_infnan`，`Infinity` 由 V8 自己那段 `switch (*current)` 处理。

**常见误解**
「V8 自己实现了正确舍入的大数解析」——在本 revision 上已经不成立，那段代码被删了，现在是 fast_float；但**本树没有 `third_party/fast_float/src`**（只有 `BUILD.gn`/`README.v8`/`OWNERS`，真正源码由 `DEPS:318-319` 拉取），所以「fast_float 到底怎么保证正确舍入」在本树里不可读，只能标 unverifiable。第二个误解是「ToString 也走同一条 dtoa」：反方向有两条完全不同的实现——最短表示用 dragonbox（[`src/numbers/conversions.cc:1168`](../../../v8/src/numbers/conversions.cc#L1168)），指定精度的定点/科学计数用 `base::DoubleToAscii`（Grisu + BignumDtoa 回退）。

---

### 3.7 为什么这五个子系统放在一起（共同形态）

这一节回答「为什么 FLOW-10 是这五个，而不是别的五个」。

**共同点一：绕过常规对象路径。**
FLOW-07 讲的是 `obj.x = 1` 如何走 `LookupIterator` → transition tree → IC 反馈。这五个子系统几乎不参与那套机制：
- 正则的 pattern/字节码/代码指针都不在 JS 堆的常规对象里——`RegExpData` 是 `ExposedTrustedObject`（[`src/objects/js-regexp.h:192`](../../../v8/src/objects/js-regexp.h#L192)），`JSRegExp` 只留一个 `TrustedPointerMember` 指过去，所以 pattern 无法被 JS 侧篡改。
- JSON 的对象创建**故意跳过** property store 路径：`TryBuildFastObject` 按反馈 Map 一次性分配并填字段，失败才退回慢路径。
- BigInt 的运算对象根本不是堆对象：`Digits` 是 `const digit_t*` + 长度。
- 字符串的 flatten/切片/hash 都在「表示」层做，`Map` 只在决定 instance_type 位域时被读一次。
- 数字转换干脆没有任何对象：入参是 `Vector<const uint8_t>`，出参是 `double`。

**共同点二：大量使用 Zone / 裸指针 / 自研数据结构。**
- `src/regexp/` 里 `ZoneList<` 出现 367 次、`zone->New<` 78 次、`ZoneVector<` 61 次——整棵正则 Node 图、Trace 链、Boyer-Moore 表都活在 Zone 上，出了 `CompileIrregexpFromSource` 就整体释放，完全不受 GC 管。
- `src/bigint/` 里 `Zone` 出现 **0 次**、`DisallowGarbageCollection` 出现 **0 次**，因为它有自己的一套 `Platform::Allocate` + `Storage`/`ScratchDigits` 分配策略（含 cached inverse 复用）。
- `src/json/` 持有指向 `SeqString` 内部的裸 `const Char*`，靠 GC epilogue 回调修补；`LocalCursor` 是「把成员指针提到寄存器」的手工优化。
- `src/strings/` 的 `StringSearch` 用函数指针 `strategy_` 在构造时选好算法；`StringHasher` 直接对 `uchar*` 做 word-at-a-time 运算。
- `src/numbers/` 的 `InternalStringToDouble` 全程 `const Char* current/end` 迭代器，没有 Handle。

**共同点三：都是「热路径上的叶子」，性能靠专用算法而不是通用机制。**
这五块的共同压力是「每次 `String.prototype.split` / `JSON.parse` / 大数运算 / 数字解析都在这里跑」，所以它们的优化手段是**为每种输入形态准备一条专门路径**（ATOM vs IRREGEXP vs EXPERIMENTAL、递归 vs 迭代 JSON、schoolbook→Karatsuba→Toom→FFT、四种字符串表示、两条 dtoa），而不是去优化通用对象访问。这也是为什么这五块里到处是阈值常量：阈值就是「哪条专用路径在此规模下更快」的固化。

**与 FLOW-07 的对照**：FLOW-07 的复杂度在**状态**（Map/DescriptorArray/feedback 槽的组合爆炸），FLOW-10 的复杂度在**算法**（同一功能 N 份实现 + 阈值分派）。FLOW-07 的问题形状是「第几次执行走了哪条 IC 路径」，FLOW-10 的问题形状是「这个规模/这个 pattern 形状命中了哪份实现」。

**常见误解**：以为这五块「都是 runtime 函数所以属于同一类」。实际上它们的入口层级完全不同——RegExp 有 CSA builtin 直通（`RegExpExecInternal`），JSON 是 C++ `BUILTIN`，BigInt 走 runtime + per-Isolate processor，字符串一部分在 Torque builtin（`StringSlowFlatten`）一部分在 C++，数字转换是纯 C++ 无对象。把它们放在一起的理由是**形态**（绕过对象路径、自研数据结构），不是**入口**。

---

## 4. 锚点表

下表 80 条全部由本 Agent 在本 revision 上 `grep -n` 实测（`verify_anchors.py --strict` 零漂移校验通过）。其中 [`regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100) / [`regexp.cc:1265`](../../../v8/src/regexp/regexp.cc#L1265) / [`json-parser.cc:2413`](../../../v8/src/json/json-parser.cc#L2413) / [`fromstring.cc:14`](../../../v8/src/bigint/fromstring.cc#L14) / [`tostring.cc:559`](../../../v8/src/bigint/tostring.cc#L559) / [`conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953) 六处沿用规划期种子表的行号（均二次实测确认），其余为本文新测。按子系统计：RegExp 28 条、JSON 12 条、BigInt 18 条、字符串 15 条、数字 7 条——五个子系统各自都远超「每个至少 2 条自主锚点」的下限。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `JSRegExp::New` | [`src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156) | H-OBJECTS-TO-SUBSTRATES 的落点；建空 JSRegExp 后进 Initialize |
| 2 | `RegExp::Compile` | [`src/regexp/regexp.cc:386`](../../../v8/src/regexp/regexp.cc#L386) | 三引擎选择 + 编译缓存 + 解析的唯一入口 |
| 3 | `ParserImpl::ParsePattern` | [`src/regexp/regexp-parser.cc:1027`](../../../v8/src/regexp/regexp-parser.cc#L1027) | ECMAScript RegExp 文法的主递归下降 |
| 4 | `HasFewDifferentCharacters` | [`src/regexp/regexp.cc:198`](../../../v8/src/regexp/regexp.cc#L198) | ATOM 退让给 irregexp 的启发式（不同字符数 × 3 ≤ 长度） |
| 5 | `RegExpImpl::AtomCompile` | [`src/regexp/regexp.cc:898`](../../../v8/src/regexp/regexp.cc#L898) | Type::ATOM 的编译（只存 pattern 字符串） |
| 6 | `RegExpImpl::IrregexpInitialize` | [`src/regexp/regexp.cc:1345`](../../../v8/src/regexp/regexp.cc#L1345) | IRREGEXP 只分配元数据，code/bytecode 全空 |
| 7 | `ExperimentalRegExp::CanBeHandled` | [`src/regexp/experimental/experimental.cc:19`](../../../v8/src/regexp/experimental/experimental.cc#L19) | 线性引擎资格判定（无反向引用/lookaround/原子组） |
| 8 | `RegExpImpl::IrregexpExec` | [`src/regexp/regexp.cc:1457`](../../../v8/src/regexp/regexp.cc#L1457) | 首执行入口；两处急迫 tier-up 判定在此 |
| 9 | `JSRegExp::kTierUpForSubjectLengthValue` | [`src/objects/js-regexp.h:162`](../../../v8/src/objects/js-regexp.h#L162) | = 1000；subject 长于此立刻 MarkTierUpForNextExec |
| 10 | `RegExpImpl::EnsureCompiledIrregexp` | [`src/regexp/regexp.cc:1016`](../../../v8/src/regexp/regexp.cc#L1016) | 决定「编字节码 / 编 native / 无需再编」 |
| 11 | `IrRegExpData::ShouldProduceBytecode` | [`src/objects/js-regexp.cc:293`](../../../v8/src/objects/js-regexp.cc#L293) | = interpret_all 或 (tier_up 且未 marked) |
| 12 | `IrRegExpData::MarkedForTierUp` | [`src/objects/js-regexp.cc:265`](../../../v8/src/objects/js-regexp.cc#L265) | = ticks_until_tier_up() == 0 |
| 13 | `RegExpImpl::CompileIrregexpFromSource` | [`src/regexp/regexp.cc:1100`](../../../v8/src/regexp/regexp.cc#L1100) | 本文 entry；解析 → 图 → 代码生成一条龙 |
| 14 | `RegExpImpl::CompileIrregexpFromBytecode` | [`src/regexp/regexp.cc:1265`](../../../v8/src/regexp/regexp.cc#L1265) | 从既有字节码直接汇编，不重解析 |
| 15 | `Compiler::Assemble` | [`src/regexp/regexp-compiler.cc:381`](../../../v8/src/regexp/regexp-compiler.cc#L381) | Node 图 → RegExpMacroAssembler 指令流 |
| 16 | `BytecodePeepholeOptimization::OptimizeBytecode` | [`src/regexp/regexp-bytecode-peephole.cc:1061`](../../../v8/src/regexp/regexp-bytecode-peephole.cc#L1061) | 把多指令惯用法融成 SkipUntil* 超级字节码 |
| 17 | `BytecodeGenerator::Backtrack` | [`src/regexp/regexp-bytecode-generator.cc:307`](../../../v8/src/regexp/regexp-bytecode-generator.cc#L307) | 决定超限时返回 FALLBACK_TO_EXPERIMENTAL 还是 FAILURE |
| 18 | `IrregexpInterpreter::Match` | [`src/regexp/regexp-interpreter.cc:1215`](../../../v8/src/regexp/regexp-interpreter.cc#L1215) | 字节码解释器入口，进来先 TierUpTick |
| 19 | `IrregexpInterpreter::Backtrack` | [`src/regexp/regexp-interpreter.cc:643`](../../../v8/src/regexp/regexp-interpreter.cc#L643) | 解释器里唯一拦 backtrack limit 的地方 |
| 20 | `NativeRegExpMacroAssembler::Match` | [`src/regexp/regexp-macro-assembler.cc:610`](../../../v8/src/regexp/regexp-macro-assembler.cc#L610) | native Code 的调用封装 |
| 21 | `RegExpMacroAssemblerX64::EmitBacktrack` | [`src/regexp/x64/regexp-macro-assembler-x64.cc:159`](../../../v8/src/regexp/x64/regexp-macro-assembler-x64.cc#L159) | x64 上比较计数器与 backtrack_limit，可 jmp fallback |
| 22 | `RegExpMacroAssemblerX64::GetCode` | [`src/regexp/x64/regexp-macro-assembler-x64.cc:1507`](../../../v8/src/regexp/x64/regexp-macro-assembler-x64.cc#L1507) | 收尾产出 Code（含回溯栈省略优化） |
| 23 | `RegExpBuiltinsAssembler::RegExpExecInternal` | [`src/builtins/builtins-regexp-gen.cc:753`](../../../v8/src/builtins/builtins-regexp-gen.cc#L753) | CSA 层的 exec 总入口，按 type_tag 分派 |
| 24 | `kInternalRegExpFallbackToExperimental` | [`src/regexp/regexp.h:155`](../../../v8/src/regexp/regexp.h#L155) | = -3；机器码/字节码回退约定的负返回码 |
| 25 | `SetBacktrackAndExperimentalFallback` | [`src/regexp/regexp.cc:1241`](../../../v8/src/regexp/regexp.cc#L1241) | 唯一把 backtrack_limit 与 can_fallback 写进 assembler 的地方 |
| 26 | `regexp_backtracks_before_fallback` | [`src/flags/flag-definitions.h:3604`](../../../v8/src/flags/flag-definitions.h#L3604) | 默认 50000 的回溯上限（仅实验 flag 生效时） |
| 27 | `regexp_tier_up_ticks` | [`src/flags/flag-definitions.h:3504`](../../../v8/src/flags/flag-definitions.h#L3504) | 默认 0 → 默认单级直接 native |
| 28 | `Runtime_RegExpExperimentalOneshotExec` | [`src/runtime/runtime-regexp.cc:994`](../../../v8/src/runtime/runtime-regexp.cc#L994) | 回退后一次性用线性引擎跑完 |
| 29 | `BUILTIN(JsonParse)` | [`src/builtins/builtins-json.cc:17`](../../../v8/src/builtins/builtins-json.cc#L17) | ToString + Flatten + 按编码二选一实例化 |
| 30 | `JsonParser<Char>::Parse` | [`src/json/json-parser.cc:2413`](../../../v8/src/json/json-parser.cc#L2413) | reviver 决定走迭代版还是递归版 |
| 31 | `JsonParser<Char>::ParseJsonValueRecursive` | [`src/json/json-parser.cc:1018`](../../../v8/src/json/json-parser.cc#L1018) | 无 reviver 时的 C++ 递归主循环 |
| 32 | `JsonParser<Char>::ParseJsonValue` | [`src/json/json-parser.cc:1618`](../../../v8/src/json/json-parser.cc#L1618) | 显式 JsonContinuations 栈的迭代版 |
| 33 | `JsonParser<Char>::ParseJsonObject` | [`src/json/json-parser.cc:1438`](../../../v8/src/json/json-parser.cc#L1438) | StackLimitCheck 溢出即降级到迭代版 |
| 34 | `JsonParser<Char>::ParseFastJsonObjectProperties` | [`src/json/json-parser.cc:1268`](../../../v8/src/json/json-parser.cc#L1268) | 按反馈 Map 逐位比对键，全中走快路 |
| 35 | `JSDataObjectBuilder::TryBuildFastObject` | [`src/objects/js-data-object-builder-inl.h:436`](../../../v8/src/objects/js-data-object-builder-inl.h#L436) | 按既有 Map 一次性分配并填字段 |
| 36 | `JsonParser<Char>::BuildJsonObject` | [`src/json/json-parser.cc:853`](../../../v8/src/json/json-parser.cc#L853) | 快路失败后的通用建对象路径 |
| 37 | `JsonParser<Char>::ParseGeneralJsonNumberAsDoubleOrSmi` | [`src/json/json-parser.cc:1981`](../../../v8/src/json/json-parser.cc#L1981) | fast_float chars_format::json |
| 38 | `JsonParseInternalizer::Internalize` | [`src/json/json-parser.cc:200`](../../../v8/src/json/json-parser.cc#L200) | reviver 的后序重入（InternalizeJSONProperty） |
| 39 | `JsonStringifier::Serialize_` | [`src/json/json-stringifier.cc:882`](../../../v8/src/json/json-stringifier.cc#L882) | 序列化总分派 |
| 40 | `json_parse_max_heuristically_internalized_strings` | [`src/flags/flag-definitions.h:899`](../../../v8/src/flags/flag-definitions.h#L899) | 默认 100000，限制属性名 internalize 预算 |
| 41 | `ProcessorImpl::Multiply` | [`src/bigint/bigint-internal.cc:29`](../../../v8/src/bigint/bigint-internal.cc#L29) | 乘法第一层分派（单 digit → schoolbook → large） |
| 42 | `ProcessorImpl::MultiplyLarge` | [`src/bigint/bigint-internal.cc:47`](../../../v8/src/bigint/bigint-internal.cc#L47) | Karatsuba / Toom-Cook / FFT 的三岔口 |
| 43 | `Processor::DivideLarge` | [`src/bigint/bigint-internal.cc:67`](../../../v8/src/bigint/bigint-internal.cc#L67) | schoolbook / Burnikel-Ziegler / Barrett 的三岔口 |
| 44 | `kKaratsubaThreshold` | [`src/bigint/bigint-inl.h:51`](../../../v8/src/bigint/bigint-inl.h#L51) | = 34 digit |
| 45 | `kBurnikelThreshold` | [`src/bigint/bigint-inl.h:52`](../../../v8/src/bigint/bigint-inl.h#L52) | = 57 digit |
| 46 | `kToomThreshold` | [`src/bigint/bigint-inl.h:57`](../../../v8/src/bigint/bigint-inl.h#L57) | = 210 digit |
| 47 | `kFftThreshold` | [`src/bigint/bigint-inl.h:72`](../../../v8/src/bigint/bigint-inl.h#L72) | = 720 digit（64 位分支） |
| 48 | `kBarrettThreshold` | [`src/bigint/bigint-inl.h:77`](../../../v8/src/bigint/bigint-inl.h#L77) | = 13000 digit（64 位分支） |
| 49 | `kToStringFastThreshold` | [`src/bigint/bigint-inl.h:79`](../../../v8/src/bigint/bigint-inl.h#L79) | = 23 digit，决定 ToString 走 divide-and-conquer |
| 50 | `kFromStringLargeThreshold` | [`src/bigint/bigint-inl.h:80`](../../../v8/src/bigint/bigint-inl.h#L80) | = 25 digit，决定 FromString 走平衡树 |
| 51 | `ProcessorImpl::FromString` | [`src/bigint/fromstring.cc:304`](../../../v8/src/bigint/fromstring.cc#L304) | 四路分派（inline / 清零 / 2 的幂 / classic vs large） |
| 52 | `ProcessorImpl::ToString` | [`src/bigint/tostring.cc:559`](../../../v8/src/bigint/tostring.cc#L559) | 按 X.len() 选 fast 还是 classic |
| 53 | `DivideResultLength` | [`src/bigint/bigint-inl.h:1236`](../../../v8/src/bigint/bigint-inl.h#L1236) | Barrett 需要额外一个 digit 的临时空间 |
| 54 | `kWorkEstimateThreshold` | [`src/bigint/bigint-internal.h:68`](../../../v8/src/bigint/bigint-internal.h#L68) | = 5000000，中断检查粒度 |
| 55 | `Platform` | [`src/bigint/bigint.h:200`](../../../v8/src/bigint/bigint.h#L200) | Allocate/Free/InterruptRequested 三个虚函数是 BigInt 与 embedder 的全部接口 |
| 56 | `BigIntPlatform` | [`src/execution/isolate.cc:6000`](../../../v8/src/execution/isolate.cc#L6000) | 沙箱下用 in-sandbox allocator，否则 new[] |
| 57 | `StringToBigIntHelper` | [`src/numbers/conversions.cc:993`](../../../v8/src/numbers/conversions.cc#L993) | 字符串 → BigInt 的适配层，持有 FromStringAccumulator |
| 58 | `BigInt::ToString` | [`src/objects/bigint.cc:906`](../../../v8/src/objects/bigint.cc#L906) | 1 digit + 十进制内联快路，其余走 processor |
| 59 | `v8_advanced_bigint_algorithms` | [`gni/v8.gni:269`](../../../v8/gni/v8.gni#L269) | = !is_android，决定 Toom/FFT/Barrett 是否存在 |
| 60 | `String::Flatten` | [`src/objects/string-inl.h:943`](../../../v8/src/objects/string-inl.h#L943) | 字符串侧枢纽；直连即返回，cons 走 SlowFlatten |
| 61 | `String::SlowFlatten` | [`src/objects/string-inl.h:866`](../../../v8/src/objects/string-inl.h#L866) | 分配 SeqString + WriteToFlat2 + 原地退化成 flat |
| 62 | `StringSlowFlatten` | `src/objects/string.tq:228` | 同一算法的 Torque 版，必须与 C++ 版同步 |
| 63 | `ConsString::kMinLength` | [`src/objects/string.h:1113`](../../../v8/src/objects/string.h#L1113) | = 13；短于此的拼接直接产平串 |
| 64 | `String::ComputeAndSetRawHash` | [`src/objects/string.cc:1857`](../../../v8/src/objects/string.cc#L1857) | 惰性 hash 的唯一写入口，穿透 sliced/cons/thin |
| 65 | `String::kMaxHashCalcLength` | [`src/objects/string.h:558`](../../../v8/src/objects/string.h#L558) | = 16383；超过则 hash 退化为 length |
| 66 | `StringHasher::GetTrivialHash` | [`src/strings/string-hasher-inl.h:101`](../../../v8/src/strings/string-hasher-inl.h#L101) | 退化 hash 的实现（hash = length） |
| 67 | `StringHasher::HashSequentialString` | [`src/strings/string-hasher-inl.h:298`](../../../v8/src/strings/string-hasher-inl.h#L298) | 正常路径；内部调 rapidhash |
| 68 | `StringSearch` | [`src/strings/string-search.h:59`](../../../v8/src/strings/string-search.h#L59) | 构造时按 pattern 长度/编码选策略的函数指针分派 |
| 69 | `kBMMinPatternLength` | [`src/strings/string-search.h:28`](../../../v8/src/strings/string-search.h#L28) | = 7；短于此只做线性搜索 |
| 70 | `StringSearch<PatternChar, SubjectChar>::BoyerMooreHorspoolSearch` | [`src/strings/string-search.h:501`](../../../v8/src/strings/string-search.h#L501) | ATOM 正则与 indexOf 的主力搜索 |
| 71 | `ConsStringIterator::Initialize` | [`src/objects/string.cc:2152`](../../../v8/src/objects/string.cc#L2152) | 不 flatten 的情况下遍历 cons 叶子 |
| 72 | `String::IsOneByteRepresentationUnderneath` | [`src/objects/string-inl.h:518`](../../../v8/src/objects/string-inl.h#L518) | 决定走 LATIN1 还是 UC16 分支的唯一判据 |
| 73 | `FastAsciiConvert` | [`src/strings/string-case.cc:105`](../../../v8/src/strings/string-case.cc#L105) | word-at-a-time 的 ASCII 大小写转换，非 ASCII 提前退出 |
| 74 | `Uppercase::Is` | [`src/strings/unicode.cc:337`](../../../v8/src/strings/unicode.cc#L337) | ICU 分支一行 `u_isupper`；非 ICU 走自带分块表（本树两者都可读，ICU 不可验证） |
| 75 | `StringToDouble` | [`src/numbers/conversions.cc:953`](../../../v8/src/numbers/conversions.cc#L953) | 本文 exit；三个编码重载都指向同一个模板 |
| 76 | `InternalStringToDouble` | [`src/numbers/conversions.cc:841`](../../../v8/src/numbers/conversions.cc#L841) | 空白/前缀/Infinity/尾部垃圾的实际处理者 |
| 77 | `InternalStringToIntDouble` | [`src/numbers/conversions.cc:373`](../../../v8/src/numbers/conversions.cc#L373) | 0x/0o/0b 与 parseInt 的整数路径（含溢出转 double） |
| 78 | `DoubleToStringView` | [`src/numbers/conversions.cc:1152`](../../../v8/src/numbers/conversions.cc#L1152) | 反方向：dragonbox 最短表示（指定精度走 DoubleToAscii） |
| 79 | `DoubleToAscii` | [`src/base/numbers/dtoa.cc:32`](../../../v8/src/base/numbers/dtoa.cc#L32) | toFixed/toPrecision/toExponential 的入口 |
| 80 | `HashSeed::InitializeRoots` | [`src/numbers/hash-seed.cc:85`](../../../v8/src/numbers/hash-seed.cc#L85) | 每 Isolate 的 hash 种子（--hash-seed 或随机） |

---

## 5. 多实现说明（V8 特有）

这一节把「同一件事有几份实现、本文覆盖哪几份、为什么不覆盖剩下的」写清。

**(1) RegExp 的三个引擎。**
`ATOM`（纯字面量走 `StringSearch`）、`IRREGEXP`（回溯引擎，图 → 字节码或 x64 机器码）、`EXPERIMENTAL`（Thompson NFA，O(n) 不回溯）。三条都覆盖到「如何被选中」与「从哪里进」；`EXPERIMENTAL` 的内部指令循环（`src/regexp/experimental/experimental-interpreter.cc`）**不覆盖**——它是一个独立的虚拟机，展开会与 FLOW-05 的解释器篇幅重复，且它是 flag 门控的实验特性。

**(2) IRREGEXP 的两级执行：字节码解释器 vs native 机器码。**
两条都覆盖，包括 tier-up 判据与切换点。但 native 侧的 x64 后端只到 `RegExpMacroAssemblerX64::EmitBacktrack` / `GetCode` 这一层的**接口语义**（回溯栈省略、fallback label），**不覆盖**标签绑定、寄存器分配、`kBacktrackCountOffset` 的帧布局细节——那属于 FLOW-06 的范围。

**(3) native 代码的两条生成路径。**
`CompileIrregexpFromSource`（重新解析 pattern → 重建 Node 图 → 发机器码）与 `CompileIrregexpFromBytecode`（遍历已有字节码，逐条下沉到 `RegExpMacroAssembler` 调用，由 `regexp::CodeGenerator::Assemble` 完成）。后者受 `--regexp-assemble-from-bytecode` 控制，默认 **false**（[`src/flags/flag-definitions.h:3521`](../../../v8/src/flags/flag-definitions.h#L3521)），所以默认路径是「重新从 source 编」。两条都提到，但字节码 → 机器码的逐指令映射表**不覆盖**（`regexp-code-generator.cc` 是一张巨大的 switch，属于机械映射）。

**(4) 字符串 flatten 的两份实现。**
C++ 的 `String::SlowFlatten`（[`src/objects/string-inl.h:866`](../../../v8/src/objects/string-inl.h#L866)）与 Torque 的 `StringSlowFlatten`（`src/objects/string.tq:228`）。源码注释明说「Keep them in sync」。两份都覆盖其存在与分工，**不逐行对比**——它们的语义等价性应由测试而非文档保证。

**(5) 字符串搜索的六种策略。**
`StringSearch` 构造时按 `pattern_length == 1` / SIMD 可用 / `< kBMMinPatternLength` / 否则 `InitialSearch`（内部再挑 BMH 或完整 Boyer-Moore）分派。另外正则 ATOM 还有一条专用路径（`RegExpImpl::AtomExecRaw*` + 1 字节 SIMD 批匹配 + `kAtomMinLengthForMemchr = 16` 之类的子阈值）。覆盖主线分派与 BMH；`SimdOneByteSearch` 的 SIMD 内联汇编与 `InitialSearch` 的「先跑一次再决定升级」启发式**不覆盖**。

**(6) 数字 → 字符串的两条实现。**
dragonbox（`DoubleToStringView`，最短往返，服务 `Number.prototype.toString`）与 `base::DoubleToAscii`（Grisu `FastDtoa` + `BignumDtoa` 回退，服务 `toFixed`/`toPrecision`/`toExponential`）。两条都定位到入口，**算法内部不覆盖**——而且 `third_party/dragonbox` 在本树只有 BUILD.gn/README，实际代码不可读（见 unverifiable）。

**(7) BigInt 的两套算法集合。**
`V8_ADVANCED_BIGINT_ALGORITHMS` 打开时 Toom-Cook/FFT/Barrett 存在，关闭时退化成 Karatsuba/Burnikel-Ziegler 封顶。两套分支的 `#if` 都读到并写进 §3.4 的分派表；**关闭态的实际性能与正确性不覆盖**（本树无法构建 Android 配置）。

**(8) Unicode 的两套实现。**
ICU 分支（`V8_INTL_SUPPORT`，`Uppercase::Is` 直接 `u_isupper`）与自带的压缩分块表（`kUppercaseTable0` 等）。两者都在 `src/strings/unicode.cc` 里可读，但**本树没有 `third_party/icu`**，ICU 那一支只能读调用点、不能验证链接与行为，已标 unverifiable。同理 `src/objects/intl-objects.cc`（3375 行，`#include "unicode/coll.h"` 等 19 个 ICU 头）整文件属于「可读不可验」。

**(9) JSON 的递归与迭代两份解析循环。**
`ParseJsonValueRecursive`（无 reviver，靠 C++ 调用栈）与 `ParseJsonValue`（有 reviver 或栈将溢出，靠显式 `JsonContinuations`）。两份都覆盖，包括降级触发点（两处 `StackLimitCheck`）。**不覆盖** `ParseRawJson` 的 `JSON.rawJSON` 语义细节（只提到它与主解析分开）。

**(10) 明确不覆盖的整体边界。**
`src/regexp/{arm,arm64,ia32,mips64,ppc,riscv64,s390,loong64}/` 只承认存在，不写（本文范围 = x64）；wasm 的数值语义（FLOW-11）；`RegExpData` 的沙箱间接寻址（FLOW-08）；字符串对象在 GC 中的搬运与 shortcut（FLOW-09）。

---

## 6. 与其他流程的衔接

本文只使用契约冻结的两个 anchor_id，不新增。

**入 ← FLOW-07：`H-OBJECTS-TO-SUBSTRATES`**

- `from`：[`Object::SetProperty @ src/objects/objects.cc:2389`](../../../v8/src/objects/objects.cc#L2389)（FLOW-07 的出口：常规属性写入路径）
- `to`：[`JSRegExp::New @ src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156)（本文入口：内建子系统拿到「一个 JS 对象 + 一串字符」之后，立刻脱离 Map/IC 那套机制）

这条 handoff 的真实含义是**边界的切换**：FLOW-07 用 `LookupIterator` + transition tree 决定「字段放哪」，进入 `JSRegExp::New` 之后决定权交给正则子系统——`JSRegExp` 只保留 `last_index`（in-object）与一个 TrustedPointer，其余全在 `RegExpData` 里，后续访问再也不走 IC。验证点在 `JSRegExp::Initialize`：它先用 `InObjectPropertyPutAtOffset` 写 `last_index`（[`src/objects/js-regexp.cc:211-213`](../../../v8/src/objects/js-regexp.cc#L211-L213)），只有在 Map 已被改掉时才退回 `Object::SetProperty`（`:218`）——即「常规对象路径」在这里是**异常分支**。

**入 ← FLOW-04：`H-EXEC-TO-SUBSTRATES`**

- `from`：[`Runtime_StringAdd @ src/runtime/runtime-strings.cc:158`](../../../v8/src/runtime/runtime-strings.cc#L158)（FLOW-04 的出口：解释器/内联快路处理不了字符串拼接时落到 runtime）
- `to`：[`FactoryBase<Impl>::NewConsString @ src/heap/factory-base.cc:828`](../../../v8/src/heap/factory-base.cc#L828)（本文侧：拼接真正变成 cons 树的地方）

`Runtime_StringAdd` 本体只有三行：取两个参数、`NewConsString`、返回。也就是说 runtime 只是个**转发器**，真正的决策（thin 解引用、两字符串去重、`length < ConsString::kMinLength` 时改成平串、长度超 `String::kMaxLength` 抛 `NewInvalidStringLengthError`）全在 `NewConsString` 里。这条 handoff 因此说明一件事：FLOW-04 的「字符串加法的快路」与 FLOW-10 的「字符串表示选择」之间没有中间层，一步到位。

---

## 7. open_questions

1. **`docs/regexp/architecture.md:70-98` 与代码冲突（tier-up 默认值）**。docs 描述默认是「先 Tier 0 字节码、执行若干次后升 native」；实测 `--regexp-tier-up-ticks` 默认 0（[`src/flags/flag-definitions.h:3504`](../../../v8/src/flags/flag-definitions.h#L3504)），而 `MarkedForTierUp()` 的定义就是 `ticks_until_tier_up() == 0`（[`src/objects/js-regexp.cc:265`](../../../v8/src/objects/js-regexp.cc#L265)），初始 ticks 在 [`src/heap/factory.cc:4753-4755`](../../../v8/src/heap/factory.cc#L4753-L4755) 写入 0，于是 `ShouldProduceBytecode()` 恒 false、**首编即 native**。flag 注释（[`src/flags/flag-definitions.h:3488-3496`](../../../v8/src/flags/flag-definitions.h#L3488-L3496)）与提交 `4b2ab5e9cf5`「[regexp] Enable the single-tier pipeline by default」（2026-07-06）两侧都支持代码侧的读法。按契约 §四.6，正文以代码为准；但「实际观测到几次解释执行」需要 `--trace-regexp-tier-up` 才能确认，本树跑不了。
2. **`docs/objects/strings.md:125` 的 hash 算法描述过时**。docs 称「SipHash-like string hash (seeded per Isolate with heap()->HashSeed())」；实测是 rapithash（[`src/strings/string-hasher-inl.h:59`](../../../v8/src/strings/string-hasher-inl.h#L59)，头文件 include 在同文件 `:21`），seed 来自 `HashSeed(ReadOnlyHeap::EarlyGetReadOnlyRoots(this))`（[`src/objects/string.cc:1870`](../../../v8/src/objects/string.cc#L1870)）而不是 `heap()`。hash 的分布质量/碰撞率无法静态验证。
3. **JSON 没有最大嵌套深度常量**。[`src/json/json-parser.cc:1438`](../../../v8/src/json/json-parser.cc#L1438) 与 `:1499` 只做 `StackLimitCheck`，溢出后退回迭代版 `ParseJsonValue<false>()`。因此「某深度一定抛 RangeError」在本树无法证实——它取决于线程栈大小与每帧大小，需要运行时才能定标。
4. **`--regexp-backtracks-before-fallback` 是否进入任何发布配置**。默认 50000（[`src/flags/flag-definitions.h:3604`](../../../v8/src/flags/flag-definitions.h#L3604)），但只在 `enable_experimental_regexp_engine_on_excessive_backtracks`（`DEFINE_EXPERIMENTAL_FEATURE`）且 `is_linear_executable` 为真时生效（[`src/regexp/regexp.cc:1245-1255`](../../../v8/src/regexp/regexp.cc#L1245-L1255)）。实验 feature 的启用状态不在源码里，无法判定。
5. **`src/regexp/experimental/` 的 NFA 解释器内部未覆盖**。只到「回退 → `Runtime_RegExpExperimentalOneshotExec` → `ExperimentalRegExp::OneshotExec`」这一层；`experimental-interpreter.cc` 的指令循环需要单独一篇。
6. **Android（`V8_ADVANCED_BIGINT_ALGORITHMS` 关闭）的实际算法集合与性能不可验证**。判据在 [`gni/v8.gni:269`](../../../v8/gni/v8.gni#L269) 与 [`BUILD.gn:1688-1690`](../../../v8/BUILD.gn#L1688-L1690) / `:8216-8219`，`#if` 分支已读到，但本树无 build/、无 Android 配置，无法确认编译产物。
7. **`RegExpData` / `IrRegExpData` 在 TrustedSpace 的沙箱语义未验证**。[`src/objects/js-regexp.h:192`](../../../v8/src/objects/js-regexp.h#L192) 证明它是 `ExposedTrustedObject`，`JSRegExp::data_` 是 `TrustedPointerMember`（`:179`），但 CodePointerTable/TrustedPointerTable 的间接寻址与不变量归 FLOW-08。本文只记录「不在主 cage」这一事实。
8. **`src/numbers/ieee754.cc` 只剩 60 行、只实现 `math::pow`**（[`src/numbers/ieee754.cc:14`](../../../v8/src/numbers/ieee754.cc#L14)）。其余 IEEE-754 语义（`Math.remainder`、`Math.fround`、`fmod` 等）走 `src/base/ieee754` 的其他实现，本文未逐条核对与 ECMAScript 的一致性。
9. **非 ASCII 的大小写转换不可验证**。`src/strings/string-case.cc` 只做 ASCII 前缀快速转换，非 ASCII 落到 `src/strings/unicode.cc` 的表分支或 ICU 分支；本树无 ICU，`String.prototype.toLowerCase` 对非 ASCII 的完整行为无法在本树验证。
10. **`StringToDouble` 的正确舍入无法在本树核对**。调用点与选项可读（[`src/numbers/conversions.cc:892-898`](../../../v8/src/numbers/conversions.cc#L892-L898)），但 `third_party/fast_float/src` 不在本树（只剩 `BUILD.gn`/`README.v8`/`OWNERS`，源码由 `DEPS:318-319` 拉取）。历史上 V8 自带的 `base::Strtod` 已在提交 `0c4a3fac334`（2026-11-02）删除，本文对「正确舍入」的陈述只能依赖 fast_float 的对外契约，不能依赖本树代码。
