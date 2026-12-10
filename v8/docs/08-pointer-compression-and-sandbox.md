---
doc_id: FLOW-08
title: 内存布局与安全 —— 指针压缩 / 沙箱 / 句柄
owner: flow-sandbox
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/sandbox/：sandbox.cc 的进程级地址空间预留（Initialize / FinishInitialization / InitializeConstants / InitializeDefaultOncePerProcess / TearDown）、sandbox.h 的 Contains/边界访问器、GLOSSARY.md 与 README.md"
  - "src/sandbox/：external-pointer-table、trusted-pointer-table、cppheap-pointer-table、js-dispatch-table、segmented-table、tagged-payload、sandboxed-pointer、bounded-size、check.h 的 SBXCHECK"
  - "指针压缩：src/common/ptr-compr.h / ptr-compr-inl.h 的三套压缩方案（V8HeapCompressionScheme / TrustedSpaceCompressionScheme / ExternalCodeCompressionScheme）、include/v8-internal.h 的常量、src/objects/tagged-field.h 的 TaggedMember"
  - "x64 代码生成侧：src/codegen/x64/register-x64.h 的 cage base 寄存器、macro-assembler-x64.cc 的 DecompressTagged / LoadExternalPointerField / ResolveTrustedPointerHandle"
  - "src/handles/：HandleScope / HandleScopeData / Handle(IndirectHandle) / DirectHandle / GlobalHandles / LocalHandles / PersistentHandles / TracedHandles"
  - "include/cppgc/heap.h 与 src/heap/cppgc-js/cpp-heap.h：C++ GC（Oilpan）与 V8 堆的 unified heap 关系"
  - "src/flags/flag-definitions.h 与 gni/v8.gni、BUILD.gn 中与沙箱/压缩/句柄相关的编译期与运行期开关"
scope_out:
  - "GC 的标记/清扫/压缩算法本身（FLOW-09）"
  - "具体 CVE 与漏洞利用分析（不在本项目范围）"
  - "平台虚拟内存 API 的实现（VirtualAddressSpace 的 OS 层实现）"
  - "arm64 / ia32 / riscv / ppc / s390 / loong64 / mips64 的寄存器与汇编；本文只写 x64，必要时一句话对照 arm64"
  - "wasm 代码空间管理与 LiftOff 分层（FLOW-11）"
entry_anchor: "Sandbox::Initialize @ src/sandbox/sandbox.cc:436"
exit_anchor: "Sandbox::InitializeDefaultOncePerProcess @ src/sandbox/sandbox.cc:645"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-BOOT-TO-SANDBOX"
    from: V8::Initialize @ src/init/v8.cc:201
    to:   Sandbox::Initialize @ src/sandbox/sandbox.cc:436
  - peer: FLOW-07
    direction: in
    anchor_id: "H-OBJECTS-TO-SANDBOX"
    from: TaggedMember @ src/objects/tagged-field.h:27
    to:   Sandbox::InitializeConstants @ src/sandbox/sandbox.cc:608
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，gn / ninja / gm.py / run-tests.py / d8 一律不可用）。因此本文所有「沙箱/压缩是否真的开启」「某个 flag 组合的实际效果」都只能靠 #ifdef 与 gn 默认值推断，不能声称跑过。"
  - "沙箱是否真的预留成功、是否退化成 partially-reserved sandbox，取决于宿主 OS 的虚拟地址空间与 VirtualAddressSpace 实现，需要运行时才知道。"
  - "同一进程里 EPT/TPT 表项的实际数量、压缩/清扫次数、句柄峰值数量，都是运行时量，本文不给任何计数或性能数字。"
  - "Node / Blink 对 cppgc 的使用方式：本树没有 Node 或 Blink 源码，third_party/ 也不含它们，属于外部知识，不写成陈述。"
  - "v8_enable_sandbox 在真实发行版（Chrome、Node）里的取值：本树看不到它们的 args.gn。"
open_questions:
  - "契约 §FLOW-08 的 scope_in 写的是 src/handles/ 下的 TracedHandle。实测该名字作为公共类不存在：include/v8-traced-handle.h 里 TracedHandle 作为独立标识符 0 次出现，公共句柄类型是 TracedReference（include/v8-traced-handle.h:166），内部实现类叫 TracedHandles（src/handles/traced-handles.h:275）。本文按 TracedReference 写，契约命名需总控修订。"
  - "契约 §FLOW-08 的 scope_in 还列了 code-pointer-table。实测该文件在本 HEAD 不存在：git log --diff-filter=D -1 -- src/sandbox/code-pointer-table.h 给出 bafbb8a8025「sandbox: Replace CPT with TPT」（2026-06-01），且 bafbb8a8025 是 HEAD 的祖先。Code 对象现在走 TrustedPointerTable（src/sandbox/trusted-pointer-table.h:138）加 tag；函数调用点走 JSDispatchTable（src/sandbox/js-dispatch-table.h:225）。本文按 TPT/JDT 写。"
  - "docs/sandbox/architecture.md 与代码多处冲突，已在正文 §3.8 逐条列出 8 处（guard region 尺寸 32GB→64GB 且源码注释同样过时、已删除的 CPT、三处不存在的头文件路径、解压 OR vs ADD、RO space 默认 8MB→16MB、IndirectHandle alias 位置）。这些不改变本文结论，但该 docs 文件需要整体复核。"
  - "沙箱测试/fuzzing 相关的运行时行为（--sandbox-testing 下 Sandbox 对象暴露哪些内存破坏原语、crash filter 在非 Linux 上是否可用）需要运行才能确认；本树 sandbox/README.md 自述 crash filter 目前只在 Linux 可用，属于仓库文档陈述，未在代码中逐平台核对。"
  - "docs/heap/handles.md 称 DirectHandle 定义在 src/handles/direct-handles.h，实测该文件不存在；DirectHandle 在 src/handles/handles.h:500，DirectHandleBase 在同文件 392 行。"
---

# FLOW-08 内存布局与安全 —— 指针压缩 / 沙箱 / 句柄

> **本文的边界**：只回答「一个指针在内存里长什么样、经过几次跳转才变成真地址、谁在给这些跳转兜底」。
> 不回答「GC 什么时候扫」「对象字段怎么排布」，那是 FLOW-09 / FLOW-07。
>
> **一句话结论**：V8 用三层「把绝对地址换成窄值」的手段——压缩指针（32 位，只能指向沙箱内前 4GB 的 cage）、
> sandboxed pointer（40 位偏移，只能指向沙箱内）、间接指针表（32 位 handle，指向沙箱外的表）——
> 把「攻击者在沙箱内任意读写」这一假设下的可达范围压到 guard region 和类型标签能兜住的大小；
> 句柄（Handle/HandleScope/GlobalHandles）解决的则是另一个问题：GC 搬动对象后 C++ 侧怎么还能找到它。

## 1. 一句话总览

从 `Sandbox::Initialize` 进入：V8 在**进程级**（不是 per-Isolate）预留一块连续的虚拟地址空间，默认 1TB，
前后加 guard region，把它们全部设成 read+write（禁止可执行），把这块地址空间的 base/size/end 记进
`Sandbox` 单例；随后 `Sandbox::FinishInitialization` 探测 zero segment、封死最后一页，
`Sandbox::InitializeConstants` 把 empty backing store 钉在 `end_ - 1`；
最后由 `Sandbox::InitializeDefaultOncePerProcess` 用 `LeakyObject` 把它固定成进程默认沙箱。

之后的所有取址都在这一块地址空间的几何约束下发生，一共跨 3 层：

1. **压缩层**（`src/common/ptr-compr*`）：对象字段里的 `Tagged_t` 是 32 位，解压时 `cage_base | raw_value`，
   因为 cage base 4GB 对齐，结果必然落在 `[cage_base, cage_base+4GB)`。
2. **偏移层**（`src/sandbox/sandboxed-pointer-inl.h`、`bounded-size-inl.h`）：ArrayBuffer/Wasm 内存的地址存成
   左移过的 40 位偏移，长度存成左移 29 位的 `BoundedSize`，解码后必然落在沙箱内且长度 < 32GB。
3. **间接表层**（`src/sandbox/*-table*`）：沙箱外的真实指针（C++ 对象、Code、CppHeap 对象）不进沙箱，
   沙箱内只存 32 位 handle；读一次要过 2 次额外间接，并在表项上做类型 tag 校验。

句柄链路是正交的一条：`HandleScope` 用 bump pointer 在 `HandleScopeData` 的块里分配槽位（O(1)），
析构时把 `next`/`limit` 复位（O(1)）；`GlobalHandles` 是跨 GC 周期的持久句柄，用 `NodeSpace` 的空闲链表分配节点，
并作为 GC root 被 `IterateStrongRoots` 遍历。

## 2. 时序图

```mermaid
flowchart TD
    A["V8::InitializePlatform<br/>src/init/v8.cc:116"] --> B["V8::Initialize<br/>src/init/v8.cc:201"]
    B --> C["Sandbox::InitializeDefaultOncePerProcess<br/>src/sandbox/sandbox.cc:645"]
    C --> D["Sandbox::Initialize<br/>src/sandbox/sandbox.cc:436"]
    D --> E["VirtualAddressSpace::AllocateSubspace<br/>1TB + guard, kReadWrite"]
    E --> F["Sandbox::FinishInitialization<br/>src/sandbox/sandbox.cc:576"]
    F --> G["Sandbox::InitializeConstants<br/>src/sandbox/sandbox.cc:608"]
    G --> H["Isolate::New<br/>src/api/api.cc:10305"]
    H --> I["IsolateData ctor: cage_base_ / trusted_cage_base_<br/>src/execution/isolate-data.h"]
    I --> J["Heap::SetUp<br/>src/heap/heap.cc:5276"]
    J --> K["ExternalPointerTable / TrustedPointerTable<br/>JSDispatchTable 的 Space 建立"]

    subgraph 读一次沙箱内对象的外部指针
    L["obj 字段里的 ExternalPointerHandle<br/>(32-bit, 沙箱内)"] --> M["ExternalPointerTable::Get<br/>src/sandbox/external-pointer-table-inl.h:174"]
    M --> N["ExternalPointerTable::HandleToIndex<br/>src/sandbox/external-pointer-table-inl.h:347"]
    N --> O["SegmentedTable::at(index)<br/>src/sandbox/segmented-table-inl.h:33"]
    O --> P["ExternalPointerTableEntry::GetExternalPointer<br/>src/sandbox/external-pointer-table-inl.h:36"]
    P --> Q["TaggedPayload::Untag 做 tag 校验与掩码<br/>src/sandbox/tagged-payload.h:22"]
    Q --> R["沙箱外的真实 Address"]
    end

    K -.-> L

    subgraph 读一次压缩指针
    S["TaggedMember::load<br/>src/objects/tagged-field.h:27"] --> T["V8HeapCompressionScheme::DecompressTagged<br/>src/common/ptr-compr-inl.h:115"]
    T --> U["cage_base | raw_value"]
    U --> V["沙箱内 4GB cage 里的对象"]
    end
```

## 3. 分阶段正文

### 3.1 阶段一：进程级地址空间预留（沙箱的本体）

**做什么**
`Sandbox::Initialize`（2 参数重载）先算可用地址空间上限，把沙箱尺寸定成 `kSandboxSize`（默认 1TB，
Android / iOS / ChromeOS / RISC-V / Loong64 会缩到 128GB 或 16GB），再用
`vas->AllocateSubspace(hint, true_reservation_size, kSandboxAlignment, kSandboxMaxPermissions, ...)`
一次性预留；预留失败就逐次减半退化成 partially-reserved sandbox，最低 8GB。
成功后记录 `reservation_base_` / `base_` / `size_` / `end_` / `reservation_size_`，
再挂上 `in_sandbox_allocator_` 与 `sandbox_page_allocator_`，然后调 `FinishInitialization`。

**关键锚点**
- [`Sandbox::Initialize @ src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)（真正落地预留的那个 5 参数重载）
- [`Sandbox::Initialize @ src/sandbox/sandbox.cc:336`](../../../v8/src/sandbox/sandbox.cc#L336)（2 参数包装：算尺寸、退化、重试）
- [`Sandbox::FinishInitialization @ src/sandbox/sandbox.cc:576`](../../../v8/src/sandbox/sandbox.cc#L576)
- [`Sandbox::InitializeConstants @ src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608)
- [`Sandbox::InitializeDefaultOncePerProcess @ src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645)
- [`Sandbox::TearDown @ src/sandbox/sandbox.cc:614`](../../../v8/src/sandbox/sandbox.cc#L614)
- [`Sandbox::Contains @ src/sandbox/sandbox.h:193`](../../../v8/src/sandbox/sandbox.h#L193)
- [`kSandboxSize @ include/v8-internal.h:251`](../../../v8/include/v8-internal.h#L251)
- [`kSandboxSizeLog2 @ include/v8-internal.h:249`](../../../v8/include/v8-internal.h#L249)（默认分支写 40，即 1TB）
- [`kSandboxGuardRegionSize @ include/v8-internal.h:301`](../../../v8/include/v8-internal.h#L301)
- [`kSandboxMinimumReservationSize @ include/v8-internal.h:276`](../../../v8/include/v8-internal.h#L276)（8GB 下限）

**为什么这么设计**
把沙箱做成**进程级单例**而不是 per-Isolate，原因写在 `Sandbox::InitializeDefaultOncePerProcess` 的写法里：
`static base::LeakyObject<Sandbox> default_sandbox;` —— 故意泄漏，避免静态析构顺序问题，
同时保证「所有 Isolate 共享同一段地址空间几何」。`Sandbox::New` 只有在
`V8_COMPRESS_POINTERS_IN_MULTIPLE_CAGES` 下才允许，且里面显式
`CHECK(!v8_flags.sandbox_testing && !v8_flags.sandbox_fuzzing)`，即多沙箱与测试模式互斥。

`kSandboxMaxPermissions` 被硬编码成 `PagePermissions::kReadWrite`，注释给出的理由有两条：
沙箱内不放可执行页（否则攻击者能改代码再跳过去），以及 macOS 上允许 `MAP_JIT` 会让 `fork()` 慢到秒级/分钟级。
这是一条**纯安全换性能**的取舍，且不是可配置项。

`FinishInitialization` 末尾调 `InitializeConstants`，后者只做一件事：
`constants_.set_empty_backing_store_buffer(end_ - 1);` —— 把「空 backing store」这个哨兵地址放在沙箱最后一字节，
配合前面已经 `AllocateGuardRegion` 掉的最后一页，任何对空 ArrayBuffer 的误访问都会撞进不可访问页。

**常见误解**
「沙箱就是给堆加个边界检查」。恰恰相反：沙箱**不检查**每次访问，它靠的是地址空间的几何性质
（4GB 对齐、偏移左移、guard region），让越界在**算出来的时候**就已经不可能，或者必然踩到 `PROT_NONE`。
真正需要显式检查的地方（表项 tag、BoundedSize 上限）才用 `SBXCHECK`。

### 3.2 阶段二：指针压缩为什么能省一半，以及 cage base 在哪

**做什么**
`V8_COMPRESS_POINTERS` 打开后，`kApiTaggedSize` 变成 4 字节，对象字段里存 32 位 `Tagged_t`。
压缩就是截断：`CompressObject` 只做 `static_cast<Tagged_t>(tagged)`，前面加一个 DCHECK 确认值确实属于本 cage。
解压是 `DecompressTagged`：取 cage base，然后 `cage_base | static_cast<Address>(raw_value)`。

**关键锚点**
- [`kPtrComprCageReservationSize @ include/v8-internal.h:167`](../../../v8/include/v8-internal.h#L167)（`size_t{1} << 32`）
- [`kPtrComprCageBaseAlignment @ include/v8-internal.h:168`](../../../v8/include/v8-internal.h#L168)（同上，4GB）
- [`V8HeapCompressionSchemeImpl<Cage>::CompressObject @ src/common/ptr-compr-inl.h:86`](../../../v8/src/common/ptr-compr-inl.h#L86)
- [`V8HeapCompressionSchemeImpl<Cage>::DecompressTagged @ src/common/ptr-compr-inl.h:115`](../../../v8/src/common/ptr-compr-inl.h#L115)
- [`V8HeapCompressionSchemeImpl<Cage>::base @ src/common/ptr-compr-inl.h:69`](../../../v8/src/common/ptr-compr-inl.h#L69)
- [`MainCage @ src/common/ptr-compr.h:60`](../../../v8/src/common/ptr-compr.h#L60)
- [`TaggedMember @ src/objects/tagged-field.h:27`](../../../v8/src/objects/tagged-field.h#L27)
- [`TaggedMember<T, CompressionScheme>::tagged_to_full @ src/objects/tagged-field-inl.h:24`](../../../v8/src/objects/tagged-field-inl.h#L24)
- [`kPtrComprCageBaseRegister @ src/codegen/x64/register-x64.h:471`](../../../v8/src/codegen/x64/register-x64.h#L471)
- [`MacroAssembler::DecompressTagged @ src/codegen/x64/macro-assembler-x64.cc:443`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L443)
- [`MacroAssembler::InitializeRootRegister @ src/codegen/x64/macro-assembler-x64.h:907`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L907)

**为什么这么设计**
**存的是「偏移」，不是「绝对地址的低 32 位」** —— 这两个说法在 cage 4GB 对齐时数值恰好相同，
但语义不同，代码选的是偏移语义：`DecompressTagged` 里先 `V8_ASSUME(static_cast<uint32_t>(result) == raw_value)`，
显式把「低 32 位 == 原值」当成不变量，而不是当成定义。区别在 `ExternalCodeCompressionScheme`：
代码 range 不要求 4GB 对齐，所以那边解压是 `cage_base + diff`，并且当 `diff` 为负时补 4GB
（`if (static_cast<intptr_t>(diff) < 0) diff += size_t{4} * GB;`）——偏移语义在那里必须显式处理绕回，
如果当成「低 32 位」就直接错了。

cage base 有**两份存储**，这是容易漏的一层：

- C++ 侧：`MainCage` 的静态成员 `base_`。shared cage 模式下是进程级全局变量，
  multiple cages 模式下是 `thread_local`（[`src/common/ptr-compr.h:69`](../../../v8/src/common/ptr-compr.h#L69) 与 `:71` 两支）。
- 代码生成侧：x64 上 `kPtrComprCageBaseRegister = r14`（`kRootRegister = r13`）。
  `MacroAssembler::InitializeRootRegister` 里先 `Move(kRootRegister, isolate_root)`，
  再 `LoadRootRelative(kPtrComprCageBaseRegister, IsolateData::cage_base_offset())`，
  也就是从 `IsolateData::cage_base_` 里把 base 读进 r14。
  这样 JIT 代码解压只需 `orq destination, kPtrComprCageBaseRegister` 一条指令，不用访存。

`DecompressTagged` 用的是 **OR 而不是 ADD**（`src/common/ptr-compr-inl.h` 里 `cage_base | raw_value`）。
因为 base 低 32 位全 0，两者结果相同，但 OR 少一次进位依赖，且不会被优化器拆成两条。

**解压发生在哪几条路径上**（本文实测到的）：
1. C++ 访问字段：`TaggedMember::load` → `tagged_to_full` → `CompressionScheme::DecompressTagged`；
   Smi 走 `DecompressTaggedSigned`（不做 base 拼接，代码注释写「runtime code 不关心 Smi 的高 32 位」）。
2. x64 生成代码读字段：`MacroAssembler::DecompressTagged` 三个重载（Operand / Register / 立即数，
   立即数那条用 `leaq` 折进寻址）。
3. 栈上的中间值：`ProcessIntermediatePointers` 把一个 64 位栈槽的**高低两个半字都当压缩指针**各解压一次，
   喂给 callback —— 保守扫描时用。
4. 诊断/打印路径：`src/diagnostics/objects-printer.cc` 多处直接调 `V8HeapCompressionScheme::DecompressTagged`。

**常见误解**
「4GB 是因为 32 位指针最多表示 4GB」。真正的原因是 **cage 必须 4GB 对齐**：只有 base 低 32 位为 0，
截断才可逆。所以 `kPtrComprCageBaseAlignment` 与 `kPtrComprCageReservationSize` 被定成同一个值，
`src/heap/memory-chunk.cc` 里还有 `static_assert(kPtrComprCageReservationSize == kPtrComprCageBaseAlignment)` 守着。

### 3.3 阶段三：沙箱防的**具体威胁**（攻击面逐条）

**做什么**
把「沙箱防什么」拆成可核对的具体攻击面，每一条对应代码里的一个机制。
前提假设见 `src/sandbox/README.md` 与 `src/sandbox/sandbox.h` 的类注释：**攻击者已经能对沙箱内任意地址
任意读写，且可以并发（多线程）**；`GLOSSARY.md` 进一步写明「assumed that an attacker can arbitrarily read and
write memory inside the sandbox address space due to a typical security bug in V8」。

**具体威胁（按攻击面列举，不是「内存安全」四个字）**

1. **堆对象里存着的裸指针 → 沙箱外任意写。**
   `JSArrayBuffer` 的 backing store、`JSTypedArray` 的 `external_pointer_`、ExternalString 的字符缓冲，
   以前都是 64 位裸地址字段。改掉它，下一次 `memcpy`/`TypedArray` 访问就写到进程任意地址。
   现在这些字段是 `SandboxedPointer_t`（40 位偏移，解码 `cage_base + (raw >> 24)`），
   攻击者能改出的任何值都只能落在 `[sandbox base, base + 1TB)` 内。
2. **长度/偏移字段 → 绕过边界直达沙箱外。**
   `byte_length` / `byte_offset` 如果还是裸 `size_t`，把长度改成 2^40 就能让
   `base + offset + index*size` 冲出沙箱。现在存成 `BoundedSize`（左移 29 位），
   解码后必然 `< 32GB`（`kMaxSafeBufferSizeForSandbox = 32GB - 1`），
   配合至少 32GB 厚的 guard region（实测 `kSandboxGuardRegionSize` 为 64GB），越界只能落进 `PROT_NONE`。
3. **C++ 对象指针 → 类型混淆 / 调任意函数指针。**
   `v8::External`、`AccessorInfo`/`FunctionTemplateInfo` 里的 getter/setter 回调、
   `WaiterQueueNode` 等，都是「V8 堆对象指向沙箱外 C++ 对象」。若能让 V8 用错误的类型解释这个指针，
   就能把 `obj->callback()` 变成任意地址调用。现在走 `ExternalPointerTable`，
   表项里带 7 位 tag，访问时校验 tag 必须落在期望的 `ExternalPointerTagRange` 内。
4. **Code 对象 / 字节码 → 控制流劫持。**
   `Code`、`BytecodeArray`、`SharedFunctionInfo` 的 trusted data 都在沙箱外（trusted space），
   沙箱内只存 `TrustedPointerHandle`。**特别注意 bytecode**：Ignition 相信 `BytecodeArray` 的寄存器索引是合法的，
   并直接用它去索引 C++ 栈槽；如果攻击者能改字节码或 `frame_size`，就能读写 C++ 栈。
   所以 `BytecodeArray` 在 publish 前要过 `BytecodeVerifier`（`--verify-bytecode-light` / `--verify-bytecode-full`）。
5. **函数调用点 → 直接跳到任意机器码。**
   `JSFunction` 的 `dispatch_handle` 索引进 `JSDispatchTable`，entrypoint 与 `parameter_count` 同一个表项里取。
   这一条同时封了两个面：改 entrypoint 跳任意代码，以及**改形参个数**造成栈帧错位
   （docs/sandbox/architecture.md 把它列为第 4 类 bug 的一种）。
6. **Smis / i31ref 混淆 → 32 位值被当指针用。**
   `FinishInitialization` 里检查进程地址空间前 4GB（加 padding）是否被保留：
   `has_zero_segment_ = platform->GetZeroSegmentSize() >= kMinZeroSegmentSize;`
   如果保留了，任何「把 int32 当指针」的 bug 都只能落在 zero segment 里。
7. **压缩指针伪造 → 只能打到 cage 内。**
   32 位压缩指针无论怎么改，解压后都落在前 4GB cage 内，逃不出沙箱。
8. **在沙箱内写 shellcode 再跳过去 → 不可执行。**
   `kSandboxMaxPermissions` 是 read+write，沙箱内不存在可执行页（`Sandbox::Initialize` 内的显式注释）。
9. **表项被复用 / 悬垂 → 类型混淆或 UAF。**
   表项有 freelist 条目、evacuation 条目、zapped 条目三种特殊形态，各带专用 tag
   （`kExternalPointerFreeEntryTag` / `kExternalPointerZappedEntryTag` 等），
   托管资源析构时主动 zap 表项，使后续解引用得到不可用指针。

**关键锚点**
- [`kSandboxedPointerShift @ include/v8-internal.h:264`](../../../v8/include/v8-internal.h#L264)
- [`ReadSandboxedPointerField @ src/sandbox/sandboxed-pointer-inl.h:18`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L18)
- [`WriteSandboxedPointerField @ src/sandbox/sandboxed-pointer-inl.h:32`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L32)
- [`kBoundedSizeShift @ include/v8-internal.h:288`](../../../v8/include/v8-internal.h#L288)
- [`kMaxSafeBufferSizeForSandbox @ include/v8-internal.h:286`](../../../v8/include/v8-internal.h#L286)
- [`ReadBoundedSizeField @ src/sandbox/bounded-size-inl.h:18`](../../../v8/src/sandbox/bounded-size-inl.h#L18)
- [`kMinZeroSegmentSize @ src/sandbox/sandbox-zero-segment.h:53`](../../../v8/src/sandbox/sandbox-zero-segment.h#L53)
- [`SBXCHECK @ src/sandbox/check.h:37`](../../../v8/src/sandbox/check.h#L37)
- [`Sandbox::Contains @ src/sandbox/sandbox.h:193`](../../../v8/src/sandbox/sandbox.h#L193)

**为什么这么设计**
这套设计的核心假设是「**读沙箱内数据 == 读用户输入**」。`SBXCHECK` 的注释把这个假设写得很直白：
不能在 `SBXCHECK` 期间访问沙箱内存（因为检查的条件本身可能被并发改），所以要么先把值读进局部变量，
要么把检查与使用放在同一个原子值上。`SBXCHECK` 在非 sandbox 构建里退化成普通 `CHECK`
（[`src/sandbox/check.h:64`](../../../v8/src/sandbox/check.h#L64) 那一支），即**只在沙箱构建里才有安全含义**。

**常见误解**
「开了沙箱就不能有 UAF / 类型混淆了」。能。沙箱只管**横向**（从沙箱内到沙箱外），
不管**纵向**（沙箱内的对象之间）。`GLOSSARY.md` 明确写 External Pointer 的残余风险：
「an attacker can swap these pointers as long as the type of the referenced object is the same」——
同类型指针互换（pointer swap）是设计上接受的风险。

### 3.4 阶段四：三张指针表 —— 存什么、为什么必须间接、表项怎么来怎么走

**做什么**
沙箱外的三类东西各有一张表，全部是 `SegmentedTable` 的分段实现，句柄都是 32 位 index（左移后存储）：

| 表 | 指向什么 | 谁持有 | 句柄类型 | tag 位宽 |
|---|---|---|---|---|
| `ExternalPointerTable` | 沙箱外的 C++ 对象（非 V8 堆） | `IsolateData` 一个 + shared 一个 | `ExternalPointerHandle`（uint32） | 7 位 |
| `TrustedPointerTable` | trusted space 里的 `ExposedTrustedObject` | per-Isolate + shared | `TrustedPointerHandle` | 7 位 |
| `CppHeapPointerTable` | Oilpan（CppHeap）里的 C++ 对象 | per-Isolate | `CppHeapPointerHandle` | 15 位 |
| `JSDispatchTable` | 每个条目直接存 entrypoint + Code + 形参个数 | per-Isolate | `JSDispatchHandle` | — |

### 沙箱内对象 → 外部指针表 → 沙箱外真实指针（边界图）

```
                          沙箱地址空间 (1TB, kSandboxMaxPermissions = read+write)
        ┌──────────────────────────────────────────────────────────────────────────┐
        │                                                                          │
        │   4GB pointer-compression cage (从 sandbox base 开始)                     │
        │   ┌───────────────────────────────────────────────────────────┐          │
        │   │  HeapObject（例如 Foreign / AccessorInfo / JSArrayBuffer） │          │
        │   │                                                           │          │
        │   │   [ map_ (32-bit Tagged_t) ]                              │          │
        │   │   [ foreign_address_ : ExternalPointerHandle = uint32 ]   │          │
        │   │                          ▲                                │          │
        │   │   [ backing_store_ : SandboxedPointer_t (40-bit offset) ] │          │
        │   │                          │                                │          │
        │   └──────────────────────────┼────────────────────────────────┘          │
        │                              │                                           │
        │   ArrayBuffer backing store / Wasm memory（沙箱内其余 1TB）              │
        └──────────────────────────────┼───────────────────────────────────────────┘
                                       │
              ┌────────────────────────┴─────────────────────────┐
              │  越过沙箱边界：32 位 handle 本身不是地址           │
              │  它必须先经过一张位于沙箱【外】的表                 │
              └────────────────────────┬─────────────────────────┘
                                       │  ExternalPointerTable::Get(handle, tag_range)
                                       │    1) HandleToIndex: index = handle >> 6
                                       │    2) SegmentedTable::at(index)  ← 第 3 次 load
                                       ▼
        ┌──────────────────────────────────────────────────────────────────────────┐
        │  沙箱外：ExternalPointerTable（IsolateData 内，或 shared_external_pointer_table）│
        │  ┌────────────────────────────────────────────────────────────────────┐  │
        │  │ entry[index]  64-bit 表项：                                        │  │
        │  │   bits 63..49 : tag (7 bit) + mark bit (1 bit)                     │  │
        │  │   bits 48..0  : 真实 C++ 指针 payload                              │  │
        │  └────────────────────────────────────────────────────────────────────┘  │
        └──────────────────────────────────┬───────────────────────────────────────┘
                                           │  TaggedPayload::Untag:
                                           │    SBXCHECK(tag ∈ expected range)
                                           │    payload = (entry & kPayloadMask) >> 0
                                           ▼
        ┌──────────────────────────────────────────────────────────────────────────┐
        │  沙箱外：真实 C++ 对象（v8::External 的 target、getter/setter 函数、        │
        │  WaiterQueueNode、ExternalString 的资源对象 …）                            │
        │  —— 这一侧 V8 的 GC 不管理，回收靠 owner 或 ManagedResource 主动 zap 表项    │
        └──────────────────────────────────────────────────────────────────────────┘
```

**边界上发生了什么，逐点标出**：

1. **边界左（沙箱内）**：字段里只有 4 字节 handle。攻击者改它，只能改出另一个**已存在的**表项 index
   —— 这就是 `GLOSSARY.md` 所说的 pointer swap 风险，设计上接受。
2. **边界就是 `SegmentedTable::at()` 这一跳**：`reinterpret_cast<Entry*>(this->base())[index]`。
   `base()` 是沙箱外的表基址（存在 `IsolateData` 里），`index` 由移位保证 `< kMaxExternalPointers`，
   所以这里**不需要**边界检查 —— 边界安全由「index 位宽」而非「运行时比较」保证。
3. **边界右（表项内）**：tag 与 mark bit 与 payload 同处一个 64 位字。
   解 tag 时 `SBXCHECK` 检查范围；不匹配即 abort（C++ 路径）或得空指针（TPT 慢路径）。
4. **边界右（表项指向的目标）**：真实指针一旦取出，后续使用**不再有任何沙箱保护**。
   所以所有「读出来的值要当长度/索引用」的地方必须重新走 `BoundedSize` 或 `SBXCHECK`。

同类结构还有两处，边界位置相同、只是表的种类不同：
`TrustedPointerTable`（handle → trusted space 的 `ExposedTrustedObject`，
`TrustedPointerHandle` 右移 `kTrustedPointerHandleShift` = 9 位）与
`CppHeapPointerTable`（handle → Oilpan 对象，tag 15 位）。

表项读写的具体代码（以 EPT 为例）：
`ExternalPointerTable::Get(handle, tag_range)` → `HandleToIndex(handle)`（右移 6 位）→
`SegmentedTable::at(index)`（`reinterpret_cast<Entry*>(base())[index]`，无边界检查，
因为 index 由移位保证必在上限内）→ `ExternalPointerTableEntry::GetExternalPointer(tag_range)` →
`TaggedPayload::Untag` 做 `SBXCHECK(CheckTag(...))` 与 `(content & kPayloadMask) >> kPayloadShift`。
分配走 `AllocateAndInitializeEntry` → `ExternalEntityTable::AllocateEntry` → 先试 freelist
（`TryAllocateEntryFromFreelist`），没有空闲才向 Space 要新段。回收靠 GC：
`ExternalPointerTable::SweepAndCompact` 把死表项放回 freelist，压缩时写 evacuation 条目。

**关键锚点**
- [`ExternalPointerTable @ src/sandbox/external-pointer-table.h:260`](../../../v8/src/sandbox/external-pointer-table.h#L260)（类声明，自找）
- [`ExternalPointerTableEntry @ src/sandbox/external-pointer-table.h:39`](../../../v8/src/sandbox/external-pointer-table.h#L39)
- [`ExternalPointerTableEntry::GetExternalPointer @ src/sandbox/external-pointer-table-inl.h:36`](../../../v8/src/sandbox/external-pointer-table-inl.h#L36)（表项读，自找）
- [`ExternalPointerTableEntry::SetExternalPointer @ src/sandbox/external-pointer-table-inl.h:73`](../../../v8/src/sandbox/external-pointer-table-inl.h#L73)（表项写，自找）
- [`ExternalPointerTable::Get @ src/sandbox/external-pointer-table-inl.h:174`](../../../v8/src/sandbox/external-pointer-table-inl.h#L174)
- [`ExternalPointerTable::Set @ src/sandbox/external-pointer-table-inl.h:181`](../../../v8/src/sandbox/external-pointer-table-inl.h#L181)
- [`ExternalPointerTable::AllocateAndInitializeEntry @ src/sandbox/external-pointer-table-inl.h:214`](../../../v8/src/sandbox/external-pointer-table-inl.h#L214)
- [`ExternalPointerTable::HandleToIndex @ src/sandbox/external-pointer-table-inl.h:347`](../../../v8/src/sandbox/external-pointer-table-inl.h#L347)
- [`ExternalPointerTable::SweepAndCompact @ src/sandbox/external-pointer-table.cc:190`](../../../v8/src/sandbox/external-pointer-table.cc#L190)
- [`ExternalEntityTable<Entry, size>::AllocateEntry @ src/sandbox/external-entity-table-inl.h:125`](../../../v8/src/sandbox/external-entity-table-inl.h#L125)
- [`ExternalEntityTable<Entry, size>::TryAllocateEntryFromFreelist @ src/sandbox/external-entity-table-inl.h:211`](../../../v8/src/sandbox/external-entity-table-inl.h#L211)
- [`SegmentedTable<Entry, size>::at @ src/sandbox/segmented-table-inl.h:33`](../../../v8/src/sandbox/segmented-table-inl.h#L33)
- [`TaggedPayload @ src/sandbox/tagged-payload.h:22`](../../../v8/src/sandbox/tagged-payload.h#L22)
- [`TrustedPointerTable @ src/sandbox/trusted-pointer-table.h:138`](../../../v8/src/sandbox/trusted-pointer-table.h#L138)
- [`TrustedPointerTable::Get @ src/sandbox/trusted-pointer-table-inl.h:141`](../../../v8/src/sandbox/trusted-pointer-table-inl.h#L141)
- [`CppHeapPointerTable @ src/sandbox/cppheap-pointer-table.h:194`](../../../v8/src/sandbox/cppheap-pointer-table.h#L194)
- [`CppHeapPointerTable::Get @ src/sandbox/cppheap-pointer-table-inl.h:185`](../../../v8/src/sandbox/cppheap-pointer-table-inl.h#L185)
- [`JSDispatchTable @ src/sandbox/js-dispatch-table.h:225`](../../../v8/src/sandbox/js-dispatch-table.h#L225)
- [`ReadExternalPointerField @ src/sandbox/external-pointer-inl.h:209`](../../../v8/src/sandbox/external-pointer-inl.h#L209)
- [`ExternalPointerMember @ src/sandbox/external-pointer.h:32`](../../../v8/src/sandbox/external-pointer.h#L32)
- [`IsolateForSandbox::GetExternalPointerTableFor @ src/sandbox/isolate-inl.h:21`](../../../v8/src/sandbox/isolate-inl.h#L21)
- [`kExternalPointerTableReservationSize @ include/v8-internal.h:356`](../../../v8/include/v8-internal.h#L356)（默认 512MB）
- [`kExternalPointerIndexShift @ include/v8-internal.h:357`](../../../v8/include/v8-internal.h#L357)（默认 6）
- [`ExternalPointerHandle @ include/v8-internal.h:402`](../../../v8/include/v8-internal.h#L402)（`using ExternalPointerHandle = uint32_t`）
- [`kExternalPointerMarkBit @ include/v8-internal.h:384`](../../../v8/include/v8-internal.h#L384)（非 LA57 构建为 `1ULL << 48`）
- [`ExternalPointerTable::ManagedResource @ src/sandbox/external-pointer-table.h:405`](../../../v8/src/sandbox/external-pointer-table.h#L405)（托管资源基类）
- [`ExternalPointerTable::ManagedResource::ZapExternalPointerTableEntry @ src/sandbox/external-pointer-table-inl.h:391`](../../../v8/src/sandbox/external-pointer-table-inl.h#L391)（析构时把表项置为 zapped，UAF 变崩溃）

**为什么必须间接寻址**
三个理由，代码里各自有痕迹：

1. **地址空间不可达**：沙箱是 1TB 的独立 reservation，沙箱外的 C++ 堆/trusted space 可能在完全不同的高位地址，
   32 位字段根本放不下。必须换成 index。
2. **要加类型信息**：裸指针没有类型，`GLOSSARY.md` 说 External Pointer「conceptually very similar to file
   descriptors in Unix」。表项里塞 7 位 tag，就把「这个指针能当什么用」变成了可校验的属性。
   `ExternalPointerTag` 是一个 7 位枚举，取值空间 128，实际预留见下文。
3. **要给 GC 一个钩子**：表项有 mark bit，GC 扫表而不是扫沙箱外来判断存活；
   托管资源（`ManagedResource`）的析构函数能主动 zap 表项，把「C++ 对象已释放」这一事实
   传播成「表项不可用」，从而把 UAF 变成崩溃而不是类型混淆。

**表项的分配与回收**：分配是 freelist 优先（`TryAllocateEntryFromFreelist`），
freelist 条目里存的是**下一个空闲 index**，不是地址，所以遍历 freelist 也不会形成任意指针。
回收分两步：`SweepAndCompact` 判死 → 回 freelist；压缩时把存活表项搬到新位置，
并在旧位置写 evacuation 条目记录「哪个字段还在引用我」，由 compaction 阶段回填。

**trap-fuzzer / 测试面**：`SandboxTesting::InstallMemoryCorruptionApi` 只在
`v8_enable_memory_corruption_api` 构建里存在，且必须配合 `--sandbox-testing` / `--sandbox-fuzzing` 才能在 JS 里看到
`Sandbox` 对象。这是**测试设施**，不是产品行为。

**一个必须知道的例外：LEAK_SANITIZER 会削弱 tag 校验。**
`HandleToIndex` 的注释明确写道：LSan 激活时表项变「fat」（16 字节），同时在 entry 里额外存一份裸指针，
handle 被乘 2 以让 `(handle >> shift) * 8` 仍指向正确偏移。
注释原文警告「this is not secure as an attacker could reference the raw pointer instead of
the encoded pointer in an entry, thereby bypassing the type checks. As such, this mode must only be
used in testing environments.」
也就是说 **LSan 构建不是安全配置**，讨论「tag 能否被绕过」时必须先说清构建类型。

**常见误解**
「EPT 是 per-Isolate 的，所以跨 Isolate 的指针一定非法」。不完全对：还有
`shared_external_pointer_table`（`IsolateForSandbox::GetExternalPointerTableFor` 按
`IsSharedExternalPointerType(tag_range)` 分流），给 `SharedSpace` 里的对象用；
`read_only_external_pointer_space` 给 ReadOnly 堆的对象用。所以「哪张表」由 **tag 范围 + 宿主对象所在空间**共同决定，
不是由句柄本身决定。

### 3.5 阶段五：一次 `obj->external_ptr` 的读，到底几次间接（x64）

**做什么**
分两条实现路径：C++（解释器/runtime/CSA 走宏汇编生成，其余走 inline 函数）与 JIT 生成代码。

**C++ inline 路径**（`ReadExternalPointerField`，`V8_COMPRESS_POINTERS` 分支）：
1. `Relaxed_ReadExternalPointerHandle(field_address)` —— 从**沙箱内**对象字段读 4 字节 handle。**第 1 次 load**
2. `isolate.GetExternalPointerTableFor(tag_range)` —— 按 tag 选表，得到表对象（读 Isolate 内的表基址）。**第 2 次 load**
3. `.Get(handle, tag_range)` → `at(index)` —— 用 `base()[index]` 读 8 字节表项。**第 3 次 load**
4. `TaggedPayload::Untag` —— 掩码 + tag 比较，**不访存**。

**x64 JIT 路径**（`MacroAssembler::LoadExternalPointerField`，指令序列见源码）：
```
movq scratch, [kRootRegister + external_pointer_table_offset
                          + kExternalEntityTableBasePointerOffset]   ; 表基址
movl destination, [field_operand]                                    ; 读 handle
shrq destination, kExternalPointerIndexShift                         ; handle -> index
movq destination, [scratch + destination*8]                          ; 读表项
; tag 校验（单 tag 情况）
movq scratch, destination ; shrq scratch, kExternalPointerTagShift ; andl scratch, mask ; cmpl scratch, tag
SbxCheck(equal, AbortReason::kExternalPointerTagMismatch)            ; ← 失败即 abort
movq scratch, kExternalPointerPayloadMask ; andq destination, scratch ; 去掉 tag 与 mark bit
```
同样是 **3 次 dependent load**，其中表基址那次是从 `kRootRegister`（r13）起的固定偏移，
所以真正「为间接付代价」的是 handle→表项这一跳。

**答案**：开沙箱后读一次外部指针要 **3 次 load**；相比关沙箱时「直接从字段读 8 字节地址」的 1 次，
**额外 2 次间接**（表基址 + 表项）。tag 校验是纯 ALU。

**关键锚点**
- [`ReadExternalPointerField @ src/sandbox/external-pointer-inl.h:209`](../../../v8/src/sandbox/external-pointer-inl.h#L209)
- [`WriteExternalPointerField @ src/sandbox/external-pointer-inl.h:235`](../../../v8/src/sandbox/external-pointer-inl.h#L235)
- [`MacroAssembler::LoadExternalPointerField @ src/codegen/x64/macro-assembler-x64.cc:725`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L725)
- [`MacroAssembler::ResolveTrustedPointerHandle @ src/codegen/x64/macro-assembler-x64.cc:857`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L857)
- [`MacroAssembler::InitializeRootRegister @ src/codegen/x64/macro-assembler-x64.h:907`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L907)
- [`kPtrComprCageBaseRegister @ src/codegen/x64/register-x64.h:471`](../../../v8/src/codegen/x64/register-x64.h#L471)

**为什么这么设计**
JIT 路径把「表基址」藏在 `kRootRegister` 的固定偏移里，而不是每次从 `Isolate*` 解引用：
注释里留了 `TODO(saelo): consider using an ExternalReference here.`，
说明现在这个偏移方案是**有意的性能取舍**，不是最终形态。
tag 校验用 `SbxCheck` 而不是普通分支 abort，是为了在 sandbox 构建里走统一的 sandbox 违规处理。

`ResolveTrustedPointerHandle` 则展示了另一条优化：对「快 tag」（`IsFastTrustedPointerTagRange`）不比较，
直接用一个预算好的掩码 `andq` 掉 tag 与 mark bit。前提是快 tag 都设计成 2 的幂，
这样错误 tag 会留下一个置位的高位，得到一个**非规范地址**，解引用时硬件直接 fault。
这是「用地址空间换一条分支」的做法。

**常见误解**
「tag 校验失败会返回 nullptr」。`ResolveTrustedPointerHandle` 的慢路径确实在失配时 `xorq destination, destination`
（清零），但 `LoadExternalPointerField` 的 EPT 路径是 `SbxCheck` **直接 abort**。两条路径的失败语义不同，
不能混着读。

### 3.6 阶段六：句柄 —— HandleScope 为什么是 O(1)，DirectHandle 差在哪

**做什么**
`Handle<T>`（= `IndirectHandle<T>`）本身只是 `Address* location_` 一个指针，
指向 `HandleScopeData` 管理的一块 `Address` 数组里的**槽位**。分配句柄 = 在 `data->next` 处写一个值并把 `next += 8`。
整个 `HandleScope` 的释放在析构时把 `next`/`limit` 换回构造时保存的值。

**关键锚点**
- [`HandleScope @ src/handles/handles.h:264`](../../../v8/src/handles/handles.h#L264)
- [`HandleScope::HandleScope @ src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173)
- [`HandleScope::CreateHandleUnchecked @ src/handles/handles-inl.h:301`](../../../v8/src/handles/handles-inl.h#L301)
- [`HandleScope::CloseScope @ src/handles/handles-inl.h:222`](../../../v8/src/handles/handles-inl.h#L222)
- [`HandleScope::ExtendAndCreateHandle @ src/handles/handles.cc:223`](../../../v8/src/handles/handles.cc#L223)
- [`HandleScope::Extend @ src/handles/handles.cc:185`](../../../v8/src/handles/handles.cc#L185)
- [`kHandleBlockSize @ src/handles/handle-scope-implementer.h:128`](../../../v8/src/handles/handle-scope-implementer.h#L128)
- [`HandleScopeData @ include/v8-internal.h:950`](../../../v8/include/v8-internal.h#L950)
- [`Handle @ src/handles/handles.h:151`](../../../v8/src/handles/handles.h#L151)
- [`DirectHandle @ src/handles/handles.h:500`](../../../v8/src/handles/handles.h#L500)
- [`IndirectHandle @ src/common/globals.h:1305`](../../../v8/src/common/globals.h#L1305)

**为什么 O(1)**
分配：`CreateHandleUnchecked` 里只有三步——`DCHECK_LT(result, data->limit)`、`data->next += sizeof(Address)`、`*result = value`。
没有空闲链表、没有查找，因为「作用域退出时整块一起还」这个语义让释放不需要知道单个槽位是谁的。
释放：`CloseScope` 做 `std::swap(current->next, prev_next)` 与 `current->level--`，
只有一处例外——如果 `limit` 变了（说明 scope 期间扩展过块），才走 `DeleteExtensions` 回收额外块。
块大小是 `kHandleBlockSize = KB - 2`（1022 个 `Address`，注释写「fit in one page」），
所以一个页里除两个字的簿记外全是槽位。

`HandleScopeData` 只有 4 个字段（`next`、`limit`、`level`、`sealed_level`），
`kSizeInBytes = 2*8 + 2*4`，即 24 字节，紧挨着 `HandleScopeImplementer` 放在 `IsolateData` 里，
`Isolate::handle_scope_data()` 只是返回成员地址，无间接。

**Handle 与 DirectHandle 的差别**
- `Handle`（= `IndirectHandle`）**必须**经过槽位这一层：它的 `location_` 指向 `HandleScopeData` 的块，
  GC 通过遍历这些块来**更新**（不只是标记）指针。凡是「引用要活过当前 C++ 作用域」的地方都必须用它。
- `DirectHandle` 直接持有 tagged 值（`obj_`），不占槽位，因此**不提供**跨 GC 的保活机制；
  它依赖保守栈扫描（conservative stack scanning）从 C++ 机器栈上找到那个值。
  代码里因此有硬约束：`static_assert(v8_flags.conservative_stack_scanning.value());`
  （`src/handles/handles.h` 里 `DirectHandle` 之前的断言），以及
  `DEFINE_NEG_NEG_IMPLICATION(conservative_stack_scanning, direct_handle)`
  —— 不允许「开了 direct handle 却关掉保守扫描」。
- `DirectHandleBase` / `DirectHandle` 继承 `api_internal::StackAllocated<...>`，即编译期禁止堆分配；
  要放进容器只能用 `DirectHandleVector` / `DirectHandleSmallVector`（用 `StrongRootAllocator` 让缓冲成为 GC root）。

**常见误解**
「`Handle` 就是智能指针，引用计数」。V8 的 `Handle` 不是 refcount，是**GC root 槽位的一个视图**；
它保活靠「被 HandleScope 的块扫描到」，不靠计数。所以 `Handle` 一旦离开 `HandleScope` 的生命周期就是悬垂的
（`HandleBase` 在 DEBUG 下用 `IsDereferenceAllowed()` 检查这一点）。

### 3.7 阶段七：持久句柄、local 句柄、traced 句柄，和 C++ GC（Oilpan）

**做什么**
- **`GlobalHandles`**：跨 GC 周期的强/弱引用，节点式（`NodeSpace` 用块 + 空闲链表，不是 bump pointer）。
  `Create` 从 freelist 取一个 `Node`，调 `Node::Publish` 把值原子 store 进去并返回 `IndirectHandle<Object>`。
  如果对象在新生代，还会挂进 `young_nodes_`。GC 时由 `IterateStrongRoots` / `IterateAllRoots` 当根遍历。
- **`LocalHandles`**：给 `LocalHeap`（后台线程/local isolate）用的同一套 bump 分配，
  自己持有一个 `HandleScopeData` 与 `blocks_`，`Iterate` 把块交给 `RootVisitor`。
- **`PersistentHandles`**：把当前线程的句柄块「搬」到一个可跨线程传递的容器里，
  再配合 `PersistentHandlesScope` 让另一线程继续用。它保活的是**块**，不是单个句柄。
- **`TracedHandles` / `TracedReference`**：embedder 侧的「GC 期间可被追踪」的引用。
  公共类型是 `TracedReference<T>`，内部节点由 `TracedNode`（[`src/handles/traced-handles.h:24`](../../../v8/src/handles/traced-handles.h#L24)）与
  `TracedNodeBlock`（[`src/handles/traced-handles.h:113`](../../../v8/src/handles/traced-handles.h#L113)）管理，释放的节点会被 zap
  （[`src/handles/traced-handles.cc:865`](../../../v8/src/handles/traced-handles.cc#L865) 的注释提到 `kTracedHandle*ZapValue`）。
- **CppHeap（Oilpan）**：`CppHeap` 同时继承 `cppgc::internal::HeapBase`、`v8::CppHeap`、
  `StatsCollector::AllocationObserver`、`GarbageCollector`，即**一个堆两个身份**：
  对 cppgc 它是堆实现，对 V8 它是「可以被统一标记的 C++ 堆」。JS 侧通过 `CppHeapPointerTable` 引用它，
  引用带 `CppHeapPointerTag`，所以「JS wrapper → C++ 对象」这一跳也受 tag 校验。

**关键锚点**
- [`GlobalHandles @ src/handles/global-handles.h:31`](../../../v8/src/handles/global-handles.h#L31)
- [`GlobalHandles::Create @ src/handles/global-handles.cc:624`](../../../v8/src/handles/global-handles.cc#L624)（自找）
- [`GlobalHandles::NodeSpace<NodeType>::Allocate @ src/handles/global-handles.cc:240`](../../../v8/src/handles/global-handles.cc#L240)
- [`NodeBase::Publish @ src/handles/global-handles.cc:322`](../../../v8/src/handles/global-handles.cc#L322)（`NodeBase` 在文件内的匿名 namespace 里，不在 `GlobalHandles::` 下）
- [`GlobalHandles::IterateStrongRoots @ src/handles/global-handles.cc:906`](../../../v8/src/handles/global-handles.cc#L906)
- [`LocalHandles @ src/handles/local-handles.h:19`](../../../v8/src/handles/local-handles.h#L19)
- [`LocalHandles::Iterate @ src/handles/local-handles.cc:55`](../../../v8/src/handles/local-handles.cc#L55)
- [`PersistentHandles @ src/handles/persistent-handles.h:25`](../../../v8/src/handles/persistent-handles.h#L25)
- [`TracedReference @ include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166)
- [`TracedHandles @ src/handles/traced-handles.h:275`](../../../v8/src/handles/traced-handles.h#L275)
- [`CppHeap @ src/heap/cppgc-js/cpp-heap.h:40`](../../../v8/src/heap/cppgc-js/cpp-heap.h#L40)
- [`CppHeap::Create @ src/heap/cppgc-js/cpp-heap.cc:105`](../../../v8/src/heap/cppgc-js/cpp-heap.cc#L105)
- [`cppgc::Heap @ include/cppgc/heap.h:57`](../../../v8/include/cppgc/heap.h#L57)
- [`cppgc::Heap::Create @ src/heap/cppgc-internal/heap.cc:38`](../../../v8/src/heap/cppgc-internal/heap.cc#L38)

**为什么这么设计**
`GlobalHandles` 不能用 bump 分配，因为它的生命周期是**任意的**（embedder 可能持有任意久、任意顺序释放），
bump 只能整块释放。所以用 freelist：`NodeSpace::Allocate` 在 freelist 空时一次性给一个 Block 并把所有节点穿上
freelist，之后分配就是 `first_free_ = first_free_->next_free()`，仍然是 O(1)，但支持任意顺序释放。
`Node::Publish` 用 `std::memory_order_release` 原子 store，是为了让其他线程能安全地看到这个句柄
（注释：「Publishes all internal state to be consumed by other threads」）。

CppHeap 存在的理由：Blink 有大量 C++ DOM 对象，它们和 JS wrapper 之间会形成**跨语言循环引用**
（JS → wrapper → C++ 对象 → 又回指 JS）。如果两套 GC 各自独立，这种环永远收不掉。
统一堆（unified heap）让一次标记同时穿过 V8 堆与 cppgc 堆：`CppHeap` 既实现 cppgc 的 `GarbageCollector`，
又被 V8 的标记流程驱动，于是跨语言环在同一轮里被判死。
**注意**：本树没有 Blink/Node 源码，上面这段是「基于 `CppHeap` 的类继承关系与 `cppgc-js/` 目录结构
（`unified-heap-marking-*`、`cross-heap-remembered-set`）的推断」，不是从调用方代码直接读到的。

**常见误解**
「`CppHeapPointerTable` 是给 cppgc 内部用的」。不是：它是给**V8 堆里的 wrapper** 存「指向 cppgc 对象」的指针用的，
是两套堆之间的桥；cppgc 堆内部的对象间引用不用这张表（它们是普通的 C++ 指针，在沙箱外）。

### 3.8 与仓库自带文档的冲突（按契约 §四.6：以 src/ 为准）

**（1）guard region 尺寸错了一倍。**
`docs/sandbox/architecture.md` 称 guard region 是 **32GB**，并画出 `32GB / 1TB / 32GB` 的布局。
实测 [`kSandboxGuardRegionSize @ include/v8-internal.h:301`](../../../v8/include/v8-internal.h#L301) 的定义是
`32ULL * GB + (kMaxSafeBufferSizeForSandbox + 1)`，因为 `kMaxSafeBufferSizeForSandbox` 是 32GB-1，
所以它是 **64GB**。尾部还有 `kAdditionalTrailingGuardRegionSize`（同一文件 324 行），
非移动 / 非 iOS / 非 Loong64 分支为 `288ULL * GB - kSandboxGuardRegionSize` = 224GB，
加上前面的 64GB 共 288GB。文档把「32GB 索引 + 32GB bounded offset」的**分量**当成了总和。

需要说明这个错误并非文档作者凭空编的：[`Sandbox @ src/sandbox/sandbox.h:49`](../../../v8/src/sandbox/sandbox.h#L49) 的类注释里那张 ASCII 图
（同文件 51-58 行）也画着 `|  32 GB  |  (Ideally) 1 TB  |  32 GB  |`。
也就是说**源码注释本身已经过时**——注释停在 guard region 还是 32GB 的年代，
而常量在 `327ecc410ec`「[sandbox] Increase guard region size to include bounded size offset」（2026-03-19）
被加大到 64GB 后没有同步更新注释。这正是契约 §四.6「docs 与 src 冲突时以代码为准」需要延伸到
「注释与常量冲突时以常量定义为准」的一个实例。本文 §4 锚点表第 7 行仍引用 [`sandbox.h:49`](../../../v8/src/sandbox/sandbox.h#L49) 的类声明，
但请注意该行的注释内容是历史遗留。

**（2）`CodePointerTable`（CPT）已整体删除。**
`docs/sandbox/architecture.md` 用了整整一节描述 `src/sandbox/code-pointer-table.h` 的 CPT。
该文件在本 HEAD 不存在（`git ls-tree HEAD src/sandbox/ | grep code-pointer` 无输出），
`CodePointerTable` 类名也 0 命中。删除提交是 `bafbb8a8025`「sandbox: Replace CPT with TPT」（2026-06-01），
且 `git merge-base --is-ancestor bafbb8a8025 HEAD` 为真。提交信息原文：
「The CPT was a special version of the TPT that allowed for storing the instruction stream start in the entry itself.
This is unused as of today and we may as well use the TPT for Code as well.」
现在 `Code` 走 [`TrustedPointerTable @ src/sandbox/trusted-pointer-table.h:138`](../../../v8/src/sandbox/trusted-pointer-table.h#L138)，
函数调用点走 [`JSDispatchTable @ src/sandbox/js-dispatch-table.h:225`](../../../v8/src/sandbox/js-dispatch-table.h#L225)。

**（3）`ExternalPointerTag` 的头文件路径错。**
文档称 tag 在 `src/sandbox/external-pointer-tag.h`，该文件不存在。
枚举实测在 [`ExternalPointerTag @ include/v8-internal.h:688`](../../../v8/include/v8-internal.h#L688)。

**（4）`TrustedPointerMember` 的头文件路径错。**
文档称在 `src/objects/trusted-pointer.h`，该文件不存在。
实测在 [`TrustedPointerMember @ src/sandbox/trusted-pointer.h:138`](../../../v8/src/sandbox/trusted-pointer.h#L138)。

**（5）`DirectHandle` 的头文件路径错。**
`docs/heap/handles.md` 称 `DirectHandle` 定义在 `src/handles/direct-handles.h`，该文件不存在。
实测 [`DirectHandle @ src/handles/handles.h:500`](../../../v8/src/handles/handles.h#L500)，其基类 [`DirectHandleBase @ src/handles/handles.h:392`](../../../v8/src/handles/handles.h#L392)。

**（6）解压是 OR 不是 ADD。**
`docs/heap/pointer-compression.md` 称解压是「zero-extends 后 adds 64-bit cage base」，
公式写成 `base + static_cast<Address>(static_cast<uint32_t>(raw_value))`。
实测 [`V8HeapCompressionSchemeImpl<Cage>::DecompressTagged @ src/common/ptr-compr-inl.h:115`](../../../v8/src/common/ptr-compr-inl.h#L115) 用的是 **按位或**：
`Address result = cage_base | static_cast<Address>(raw_value);`。
只有 `ExternalCodeCompressionScheme` 用 `+`（同文件 236 行 `Address result = cage_base + diff;`），
并且因为它不要求 4GB 对齐，还要处理 `diff` 为负时补 4GB 的绕回。

**（7）contiguous RO space 默认不是 8MB。**
`docs/heap/pointer-compression.md` 举例说「a power of two such as `8MB`」。
gn 默认实测是 16：`v8_contiguous_compressed_ro_space_size_mb = 16`（[`gni/v8.gni:285`](../../../v8/gni/v8.gni#L285)）。

**（8）`IndirectHandle` 的 alias 不在 handles.h。**
`docs/heap/handles.md` 称 `using Handle = IndirectHandle<T>;` 在 `src/handles/handles.h`。
方向对但位置错：[`IndirectHandle @ src/common/globals.h:1305`](../../../v8/src/common/globals.h#L1305) 才是
`template <typename T> using IndirectHandle = Handle<T>;` 的定义处，
而 [`Handle @ src/handles/handles.h:151`](../../../v8/src/handles/handles.h#L151) 是真正的类。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Sandbox::Initialize` | [`src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436) | entry：真正落地 1TB 预留的 5 参数重载 |
| 2 | `Sandbox::Initialize` | [`src/sandbox/sandbox.cc:336`](../../../v8/src/sandbox/sandbox.cc#L336) | 2 参数包装：算尺寸、退化、重试 |
| 3 | `Sandbox::FinishInitialization` | [`src/sandbox/sandbox.cc:576`](../../../v8/src/sandbox/sandbox.cc#L576) | zero segment 探测 + 封死最后一页 + 调 InitializeConstants |
| 4 | `Sandbox::InitializeConstants` | [`src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) | H-OBJECTS-TO-SANDBOX 的 to；只钉 empty backing store |
| 5 | `Sandbox::InitializeDefaultOncePerProcess` | [`src/sandbox/sandbox.cc:645`](../../../v8/src/sandbox/sandbox.cc#L645) | exit：LeakyObject 固定进程默认沙箱 |
| 6 | `Sandbox::TearDown` | [`src/sandbox/sandbox.cc:614`](../../../v8/src/sandbox/sandbox.cc#L614) | 释放地址空间、清 base/end/size |
| 7 | `Sandbox` | [`src/sandbox/sandbox.h:49`](../../../v8/src/sandbox/sandbox.h#L49) | 类声明，含 32GB/1TB 的 ASCII 布局注释 |
| 8 | `Sandbox::Contains` | [`src/sandbox/sandbox.h:193`](../../../v8/src/sandbox/sandbox.h#L193) | 沙箱内判定（ReservationContains 另算 guard） |
| 9 | `kSandboxSize` | [`include/v8-internal.h:251`](../../../v8/include/v8-internal.h#L251) | 1ULL << kSandboxSizeLog2 |
| 10 | `kSandboxSizeLog2` | [`include/v8-internal.h:249`](../../../v8/include/v8-internal.h#L249) | 默认分支 40 = 1TB；移动端退 37/34 |
| 11 | `kSandboxGuardRegionSize` | [`include/v8-internal.h:301`](../../../v8/include/v8-internal.h#L301) | 实测 64GB，不是文档说的 32GB |
| 12 | `kSandboxMinimumReservationSize` | [`include/v8-internal.h:276`](../../../v8/include/v8-internal.h#L276) | partially-reserved 下限 8GB |
| 13 | `kMaxSafeBufferSizeForSandbox` | [`include/v8-internal.h:286`](../../../v8/include/v8-internal.h#L286) | 32GB - 1 |
| 14 | `kBoundedSizeShift` | [`include/v8-internal.h:288`](../../../v8/include/v8-internal.h#L288) | 29；解码后长度必 < 32GB |
| 15 | `kSandboxedPointerShift` | [`include/v8-internal.h:264`](../../../v8/include/v8-internal.h#L264) | 64 - kSandboxSizeLog2（1TB 时 24） |
| 16 | `kPtrComprCageReservationSize` | [`include/v8-internal.h:167`](../../../v8/include/v8-internal.h#L167) | 4GB |
| 17 | `kPtrComprCageBaseAlignment` | [`include/v8-internal.h:168`](../../../v8/include/v8-internal.h#L168) | 4GB，与 reservation 同值 |
| 18 | `ReadSandboxedPointerField` | [`src/sandbox/sandboxed-pointer-inl.h:18`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L18) | 偏移解码：`cage_base + (raw >> shift)` |
| 19 | `WriteSandboxedPointerField` | [`src/sandbox/sandboxed-pointer-inl.h:32`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L32) | 编码 + CHECK 目标在沙箱内 |
| 20 | `ReadBoundedSizeField` | [`src/sandbox/bounded-size-inl.h:18`](../../../v8/src/sandbox/bounded-size-inl.h#L18) | `raw >> 29` |
| 21 | `kMinZeroSegmentSize` | [`src/sandbox/sandbox-zero-segment.h:53`](../../../v8/src/sandbox/sandbox-zero-segment.h#L53) | 4GB + JS/Wasm padding |
| 22 | `SBXCHECK` | [`src/sandbox/check.h:37`](../../../v8/src/sandbox/check.h#L37) | 沙箱构建里才是安全检查 |
| 23 | `ExternalPointerTable` | [`src/sandbox/external-pointer-table.h:260`](../../../v8/src/sandbox/external-pointer-table.h#L260) | 类声明（自找） |
| 24 | `ExternalPointerTableEntry` | [`src/sandbox/external-pointer-table.h:39`](../../../v8/src/sandbox/external-pointer-table.h#L39) | 单字表项：指针 + tag + mark bit |
| 25 | `ExternalPointerTableEntry::GetExternalPointer` | [`src/sandbox/external-pointer-table-inl.h:36`](../../../v8/src/sandbox/external-pointer-table-inl.h#L36) | 表项读函数（自找） |
| 26 | `ExternalPointerTableEntry::SetExternalPointer` | [`src/sandbox/external-pointer-table-inl.h:73`](../../../v8/src/sandbox/external-pointer-table-inl.h#L73) | 表项写函数（自找），转发到 Exchange |
| 27 | `ExternalPointerTable::Get` | [`src/sandbox/external-pointer-table-inl.h:174`](../../../v8/src/sandbox/external-pointer-table-inl.h#L174) | handle→entry→untag 的入口 |
| 28 | `ExternalPointerTable::Set` | [`src/sandbox/external-pointer-table-inl.h:181`](../../../v8/src/sandbox/external-pointer-table-inl.h#L181) | 写表项，拒绝 managed 类型 |
| 29 | `ExternalPointerTable::AllocateAndInitializeEntry` | [`src/sandbox/external-pointer-table-inl.h:214`](../../../v8/src/sandbox/external-pointer-table-inl.h#L214) | 表项分配（自找） |
| 30 | `ExternalPointerTable::HandleToIndex` | [`src/sandbox/external-pointer-table-inl.h:347`](../../../v8/src/sandbox/external-pointer-table-inl.h#L347) | handle 右移 6 位得 index |
| 31 | `ExternalPointerTable::SweepAndCompact` | [`src/sandbox/external-pointer-table.cc:190`](../../../v8/src/sandbox/external-pointer-table.cc#L190) | 死表项回 freelist、压缩 |
| 32 | `ExternalEntityTable<Entry, size>::AllocateEntry` | [`src/sandbox/external-entity-table-inl.h:125`](../../../v8/src/sandbox/external-entity-table-inl.h#L125) | freelist 优先，空了才要段 |
| 33 | `ExternalEntityTable<Entry, size>::TryAllocateEntryFromFreelist` | [`src/sandbox/external-entity-table-inl.h:211`](../../../v8/src/sandbox/external-entity-table-inl.h#L211) | freelist 里存的是下一个 index |
| 34 | `SegmentedTable<Entry, size>::at` | [`src/sandbox/segmented-table-inl.h:33`](../../../v8/src/sandbox/segmented-table-inl.h#L33) | 无边界检查的 index 寻址 |
| 35 | `TaggedPayload` | [`src/sandbox/tagged-payload.h:22`](../../../v8/src/sandbox/tagged-payload.h#L22) | tag/mark/payload 的位布局与 Untag |
| 36 | `ExternalPointerTable::ManagedResource` | [`src/sandbox/external-pointer-table.h:405`](../../../v8/src/sandbox/external-pointer-table.h#L405) | 析构时主动 zap 表项，把 UAF 变崩溃 |
| 37 | `TrustedPointerTable` | [`src/sandbox/trusted-pointer-table.h:138`](../../../v8/src/sandbox/trusted-pointer-table.h#L138) | Code / BytecodeArray 等走这张表 |
| 38 | `TrustedPointerTable::Get` | [`src/sandbox/trusted-pointer-table-inl.h:141`](../../../v8/src/sandbox/trusted-pointer-table-inl.h#L141) | TPT 读入口 |
| 39 | `CppHeapPointerTable` | [`src/sandbox/cppheap-pointer-table.h:194`](../../../v8/src/sandbox/cppheap-pointer-table.h#L194) | JS wrapper → Oilpan 对象 |
| 40 | `CppHeapPointerTable::Get` | [`src/sandbox/cppheap-pointer-table-inl.h:185`](../../../v8/src/sandbox/cppheap-pointer-table-inl.h#L185) | CppHeap 表读入口 |
| 41 | `JSDispatchTable` | [`src/sandbox/js-dispatch-table.h:225`](../../../v8/src/sandbox/js-dispatch-table.h#L225) | 调用点：entrypoint 与形参个数同源 |
| 42 | `ReadExternalPointerField` | [`src/sandbox/external-pointer-inl.h:209`](../../../v8/src/sandbox/external-pointer-inl.h#L209) | C++ 侧读外部指针的全部间接都在这 |
| 43 | `WriteExternalPointerField` | [`src/sandbox/external-pointer-inl.h:235`](../../../v8/src/sandbox/external-pointer-inl.h#L235) | C++ 侧写外部指针 |
| 44 | `ExternalPointerMember` | [`src/sandbox/external-pointer.h:32`](../../../v8/src/sandbox/external-pointer.h#L32) | 对象里的 EP 字段模板 |
| 45 | `IsolateForSandbox::GetExternalPointerTableFor` | [`src/sandbox/isolate-inl.h:21`](../../../v8/src/sandbox/isolate-inl.h#L21) | 按 tag 范围在隔离表/共享表间分流 |
| 46 | `ExternalPointerHandle` | [`include/v8-internal.h:402`](../../../v8/include/v8-internal.h#L402) | uint32，就是沙箱内字段的内容 |
| 47 | `ExternalPointerTag` | [`include/v8-internal.h:688`](../../../v8/include/v8-internal.h#L688) | 7 位类型标签枚举（上限 128，预留 `V8_EXTERNAL_POINTER_TAG_COUNT`=40 个给 `v8::External`） |
| 48 | `V8HeapCompressionSchemeImpl<Cage>::DecompressTagged` | [`src/common/ptr-compr-inl.h:115`](../../../v8/src/common/ptr-compr-inl.h#L115) | 压缩指针解压（自找）：`cage_base \| raw` |
| 49 | `V8HeapCompressionSchemeImpl<Cage>::CompressObject` | [`src/common/ptr-compr-inl.h:86`](../../../v8/src/common/ptr-compr-inl.h#L86) | 压缩 = 截断，附 cage 归属 DCHECK |
| 50 | `V8HeapCompressionSchemeImpl<Cage>::base` | [`src/common/ptr-compr-inl.h:69`](../../../v8/src/common/ptr-compr-inl.h#L69) | 进程 cage base 读取 |
| 51 | `MainCage` | [`src/common/ptr-compr.h:60`](../../../v8/src/common/ptr-compr.h#L60) | cage base 存在这里（shared 全局 / multiple thread_local） |
| 52 | `TaggedMember` | [`src/objects/tagged-field.h:27`](../../../v8/src/objects/tagged-field.h#L27) | 压缩字段模板，默认 V8HeapCompressionScheme |
| 53 | `TaggedMember<T, CompressionScheme>::tagged_to_full` | [`src/objects/tagged-field-inl.h:24`](../../../v8/src/objects/tagged-field-inl.h#L24) | Smi 与指针两条解压分支 |
| 54 | `kPtrComprCageBaseRegister` | [`src/codegen/x64/register-x64.h:471`](../../../v8/src/codegen/x64/register-x64.h#L471) | x64：r14（kRootRegister 是 r13） |
| 55 | `MacroAssembler::DecompressTagged` | [`src/codegen/x64/macro-assembler-x64.cc:443`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L443) | x64 解压：`movl` + `orq r14` |
| 56 | `MacroAssembler::LoadExternalPointerField` | [`src/codegen/x64/macro-assembler-x64.cc:725`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L725) | x64 读外部指针的完整指令序列 |
| 57 | `MacroAssembler::ResolveTrustedPointerHandle` | [`src/codegen/x64/macro-assembler-x64.cc:857`](../../../v8/src/codegen/x64/macro-assembler-x64.cc#L857) | 快 tag 走掩码，慢 tag 走分支 |
| 58 | `MacroAssembler::InitializeRootRegister` | [`src/codegen/x64/macro-assembler-x64.h:907`](../../../v8/src/codegen/x64/macro-assembler-x64.h#L907) | 把 cage base 装进 r14 的地方 |
| 59 | `IsolateData` | [`src/execution/isolate-data.h:95`](../../../v8/src/execution/isolate-data.h#L95) | cage_base_ / trusted_cage_base_ / 各表都在这 |
| 60 | `Isolate::handle_scope_data` | [`src/execution/isolate.h:1424`](../../../v8/src/execution/isolate.h#L1424) | 返回 IsolateData 内 HandleScopeData 地址 |
| 61 | `HandleScopeData` | [`include/v8-internal.h:950`](../../../v8/include/v8-internal.h#L950) | 只有 next/limit/level/sealed_level 四个字段 |
| 62 | `HandleScope` | [`src/handles/handles.h:264`](../../../v8/src/handles/handles.h#L264) | 保存 prev_next_/prev_limit_ |
| 63 | `HandleScope::HandleScope` | [`src/handles/handles-inl.h:173`](../../../v8/src/handles/handles-inl.h#L173) | 构造即快照 next/limit |
| 64 | `HandleScope::CreateHandleUnchecked` | [`src/handles/handles-inl.h:301`](../../../v8/src/handles/handles-inl.h#L301) | O(1) 分配：bump + 写值 |
| 65 | `HandleScope::CloseScope` | [`src/handles/handles-inl.h:222`](../../../v8/src/handles/handles-inl.h#L222) | O(1) 释放：swap 回 next/limit |
| 66 | `HandleScope::ExtendAndCreateHandle` | [`src/handles/handles.cc:223`](../../../v8/src/handles/handles.cc#L223) | 块用完时的慢路径 |
| 67 | `kHandleBlockSize` | [`src/handles/handle-scope-implementer.h:128`](../../../v8/src/handles/handle-scope-implementer.h#L128) | KB - 2，注释「fit in one page」 |
| 68 | `Handle` | [`src/handles/handles.h:151`](../../../v8/src/handles/handles.h#L151) | 间接句柄：只持 Address* location_ |
| 69 | `DirectHandle` | [`src/handles/handles.h:500`](../../../v8/src/handles/handles.h#L500) | 直持 tagged 值，依赖保守栈扫描 |
| 70 | `IndirectHandle` | [`src/common/globals.h:1305`](../../../v8/src/common/globals.h#L1305) | `using IndirectHandle = Handle<T>;` |
| 71 | `GlobalHandles` | [`src/handles/global-handles.h:31`](../../../v8/src/handles/global-handles.h#L31) | 持久句柄的宿主 |
| 72 | `GlobalHandles::Create` | [`src/handles/global-handles.cc:624`](../../../v8/src/handles/global-handles.cc#L624) | 持久句柄创建（自找） |
| 73 | `GlobalHandles::NodeSpace<NodeType>::Allocate` | [`src/handles/global-handles.cc:240`](../../../v8/src/handles/global-handles.cc#L240) | freelist 分配，块用尽才扩容 |
| 74 | `NodeBase::Publish` | [`src/handles/global-handles.cc:322`](../../../v8/src/handles/global-handles.cc#L322) | release store，供其他线程消费；`NodeBase` 是匿名 namespace 内的模板类 |
| 75 | `GlobalHandles::IterateStrongRoots` | [`src/handles/global-handles.cc:906`](../../../v8/src/handles/global-handles.cc#L906) | 持久句柄作为 GC 强根 |
| 76 | `LocalHandles` | [`src/handles/local-handles.h:19`](../../../v8/src/handles/local-handles.h#L19) | 后台线程/local isolate 的句柄表 |
| 77 | `LocalHandles::Iterate` | [`src/handles/local-handles.cc:55`](../../../v8/src/handles/local-handles.cc#L55) | 块交给 RootVisitor |
| 78 | `PersistentHandles` | [`src/handles/persistent-handles.h:25`](../../../v8/src/handles/persistent-handles.h#L25) | 跨线程搬句柄块 |
| 79 | `TracedReference` | [`include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166) | 公共 traced 句柄类型（非 TracedHandle） |
| 80 | `TracedHandles` | [`src/handles/traced-handles.h:275`](../../../v8/src/handles/traced-handles.h#L275) | traced 句柄的内部节点管理 |
| 81 | `CppHeap` | [`src/heap/cppgc-js/cpp-heap.h:40`](../../../v8/src/heap/cppgc-js/cpp-heap.h#L40) | 同时是 cppgc 堆与 V8 的 C++ 堆 |
| 82 | `CppHeap::Create` | [`src/heap/cppgc-js/cpp-heap.cc:105`](../../../v8/src/heap/cppgc-js/cpp-heap.cc#L105) | V8 侧创建 CppHeap |
| 83 | `cppgc::Heap` | [`include/cppgc/heap.h:57`](../../../v8/include/cppgc/heap.h#L57) | Oilpan 的公共堆接口 |
| 84 | `cppgc::Heap::Create` | [`src/heap/cppgc-internal/heap.cc:38`](../../../v8/src/heap/cppgc-internal/heap.cc#L38) | 独立（非 unified）堆的创建 |
| 85 | `SandboxTesting::InstallMemoryCorruptionApi` | [`src/sandbox/testing.cc:929`](../../../v8/src/sandbox/testing.cc#L929) | 测试设施，仅 memory corruption API 构建 |
| 86 | `V8::InitializePlatform` | [`src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) | 必须先于 V8::Initialize |
| 87 | `V8::Initialize` | [`src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201) | 内部调 InitializeDefaultOncePerProcess |
| 88 | `Heap::SetUp` | [`src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276) | H-BOOT-TO-HEAP 的 to，句柄/表的 Space 在这前后建立 |
| 89 | `Isolate::New` | [`src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305) | H-ISOLATE-TO-API；每个 Isolate 一套 EPT/TPT/JDT |
| 90 | `sandbox_testing` | [`src/flags/flag-definitions.h:3686`](../../../v8/src/flags/flag-definitions.h#L3686) | 运行期 flag，需编译期 memory corruption API |
| 91 | `sandbox_fuzzing` | [`src/flags/flag-definitions.h:3722`](../../../v8/src/flags/flag-definitions.h#L3722) | 运行期 flag，同上 |
| 92 | `sandbox_prohibit_insecure_mode` | [`src/flags/flag-definitions.h:3779`](../../../v8/src/flags/flag-definitions.h#L3779) | 拒绝不安全沙箱配置 |
| 93 | `verify_bytecode_light` | [`src/flags/flag-definitions.h:3753`](../../../v8/src/flags/flag-definitions.h#L3753) | 字节码控制流/寄存器索引校验 |
| 94 | `verify_bytecode_full` | [`src/flags/flag-definitions.h:3756`](../../../v8/src/flags/flag-definitions.h#L3756) | 轻量的严格超集，两者互斥 |
| 95 | `direct_handle` | [`src/flags/flag-definitions.h:528`](../../../v8/src/flags/flag-definitions.h#L528) | READONLY，取自 V8_ENABLE_DIRECT_HANDLE |
| 96 | `conservative_stack_scanning` | [`src/flags/flag-definitions.h:514`](../../../v8/src/flags/flag-definitions.h#L514) | direct handle 打开时强制 true |
| 97 | `check_handle_count` | [`src/flags/flag-definitions.h:3942`](../../../v8/src/flags/flag-definitions.h#L3942) | 句柄数量断言，仅 DEBUG |

## 5. 多实现说明（V8 特有）

本文覆盖 / 不覆盖的对照：

| 同一件事的多份实现 | 本文覆盖 | 不覆盖的原因 |
|---|---|---|
| 指针压缩的三套 scheme：`V8HeapCompressionScheme` / `TrustedSpaceCompressionScheme` / `ExternalCodeCompressionScheme` | 三套都写，重点在前两套（§3.2） | 第三套只在解释 `+` vs `\|` 的差异时用到；代码 range 的分配策略属 FLOW-06 |
| 沙箱的两种形态：完整预留 vs partially-reserved（`InitializeAsPartiallyReservedSandbox`） | 写了存在性与触发条件 | 后者的安全性质更弱（README 明说 unrelated mappings 可能落进沙箱），展开会超出「布局」范围 |
| 读外部指针的两条路径：C++ inline（`ReadExternalPointerField`）vs x64 生成代码（`MacroAssembler::LoadExternalPointerField`） | 两条都写并给出 load 次数（§3.5） | arm64 那条（`x28` 作 cage base）只在 §3.2 一句话对照 |
| 三张表 + JDT：EPT / TPT / CppHeapPointerTable / JSDispatchTable | 四张都写（§3.4） | 表压缩（compaction）算法细节归 FLOW-09；wasm 的 `WasmCodePointerTable` 归 FLOW-11 |
| 句柄的五种：`Handle`(Indirect) / `DirectHandle` / `GlobalHandles` / `LocalHandles` / `PersistentHandles` + `TracedReference` | 全写（§3.6 / §3.7） | `DirectHandleVector` / `MaybeDirectHandle` / `MaybeHandle` 只在需要说明「为什么有容器类型」时提一句 |
| C++ GC 的两种用法：unified heap（`CppHeap`）vs 独立 `cppgc::Heap` | 都写（§3.7） | cppgc 的标记/清扫算法归 FLOW-09；`cppgc` 的 `CustomSpace` / `Prefinalizer` 不展开 |
| 沙箱硬件支持（pkey / `strict_pkey_sandbox` / `CodeSandboxingMode`） | 只在 flag 表提 `strict_pkey_sandbox` 存在 | 本树默认 `v8_enable_sandbox_hardware_support = false`，且代码注释自称 experimental，按契约不把 experimental 当产品行为 |

### 5.1 相关编译期 flag 与运行期 flag（**这些是编译期/运行期 flag 决定，本树无法运行验证具体配置**）

> 本节所有取值都来自本树的 `#ifdef`、gn 默认值与 `DEFINE_*` 声明，**不是实测的构建配置**。
> 本树没有 `build/`、`buildtools/`、`out/`，`gn`/`ninja`/`gm.py`/`d8` 全部不可用，
> 因此**无法验证任何一个 flag 组合的实际效果**。

**A. 编译期（gn args，决定 `#ifdef` 分支，即决定是否编译进沙箱/压缩代码）**

| gn arg | 所在行 | 关掉的后果 |
|---|---|---|
| `v8_enable_pointer_compression` | [`gni/v8.gni:278`](../../../v8/gni/v8.gni#L278) | 不定义 `V8_COMPRESS_POINTERS`，`kApiTaggedSize` 回到 8 字节，全部压缩/表代码不参与编译 |
| `v8_enable_pointer_compression_shared_cage` | [`gni/v8.gni:279`](../../../v8/gni/v8.gni#L279) | 不定义 `V8_COMPRESS_POINTERS_IN_SHARED_CAGE`，cage base 变 thread_local |
| `v8_enable_sandbox` | [`BUILD.gn:405`](../../../v8/BUILD.gn#L405) | 不定义 `V8_ENABLE_SANDBOX`；`Sandbox` 类整体被 `#ifdef` 排除 |
| `v8_enable_sandbox_hardware_support` | [`BUILD.gn:409`](../../../v8/BUILD.gn#L409) | 不定义 `V8_ENABLE_SANDBOX_HARDWARE_SUPPORT`（默认 false） |
| `v8_enable_memory_corruption_api` | [`BUILD.gn:416`](../../../v8/BUILD.gn#L416) | 不定义 `V8_ENABLE_MEMORY_CORRUPTION_API`，`--sandbox-testing` 的 JS 面不存在 |
| `v8_enable_direct_handle` | [`gni/v8.gni:227`](../../../v8/gni/v8.gni#L227) | 不定义 `V8_ENABLE_DIRECT_HANDLE`；`DirectHandle` 退化为包一个 `Handle` |
| `v8_enable_pointer_compression_8gb` | [`BUILD.gn:484`](../../../v8/BUILD.gn#L484) | 不定义 8GB cage 相关宏 |
| `v8_enable_external_code_space` | [`BUILD.gn:311`](../../../v8/BUILD.gn#L311) | 影响 `V8_EXTERNAL_CODE_SPACE` 与 `ExternalCodeCompressionScheme` |
| `V8_COMPRESS_POINTERS` | [`BUILD.gn:1149`](../../../v8/BUILD.gn#L1149) | 由上面 `v8_enable_pointer_compression` 推导进 defines |
| `V8_COMPRESS_POINTERS_IN_SHARED_CAGE` | [`BUILD.gn:1150`](../../../v8/BUILD.gn#L1150) | 同上 |
| `V8_ENABLE_SANDBOX` | [`BUILD.gn:1153`](../../../v8/BUILD.gn#L1153) | 同上 |
| `V8_ENABLE_DIRECT_HANDLE` | [`BUILD.gn:1162`](../../../v8/BUILD.gn#L1162) | 同上 |
| `V8_SUPPORT_LA57` | [`BUILD.gn:1163`](../../../v8/BUILD.gn#L1163) | 影响 EPT 表项的 mark bit / tag 位置（48 → 56 位） |

注意 [`BUILD.gn:807`](../../../v8/BUILD.gn#L807) 的推导：`v8_enable_sandbox = v8_enable_pointer_compression_shared_cage && v8_enable_external_code_space && target_os != "fuchsia"`——
即**沙箱默认依赖 shared cage + external code space**，这三个是一个链式默认值。

**B. 运行期（`src/flags/flag-definitions.h`，全文件 `^DEFINE_` 计数实测 **1527** 条）**

| flag | 所在行 | 作用 |
|---|---|---|
| `sandbox_testing` | [`src/flags/flag-definitions.h:3686`](../../../v8/src/flags/flag-definitions.h#L3686) | 打开内存破坏 API + crash filter（需编译期支持） |
| `sandbox_fuzzing` | [`src/flags/flag-definitions.h:3722`](../../../v8/src/flags/flag-definitions.h#L3722) | 同上，fuzzing 用；与 sandbox_testing 互斥 |
| `sandbox_trap_fuzzing` | [`src/flags/flag-definitions.h:3735`](../../../v8/src/flags/flag-definitions.h#L3735) | trap-based fuzzing 模式 |
| `sandbox_prohibit_insecure_mode` | [`src/flags/flag-definitions.h:3779`](../../../v8/src/flags/flag-definitions.h#L3779) | 拒绝不安全的沙箱配置 |
| `expose_memory_corruption_api` | [`src/flags/flag-definitions.h:3768`](../../../v8/src/flags/flag-definitions.h#L3768) | 被上面两个 implication 自动打开 |
| `strict_pkey_sandbox` | [`src/flags/flag-definitions.h:3668`](../../../v8/src/flags/flag-definitions.h#L3668) | 仅硬件支持构建存在（默认 true） |
| `run_as_sandbox_security_poc` | [`src/flags/flag-definitions.h:4415`](../../../v8/src/flags/flag-definitions.h#L4415) | 把程序当沙箱 POC 跑，隐含 sandbox_testing |
| `direct_handle` | [`src/flags/flag-definitions.h:528`](../../../v8/src/flags/flag-definitions.h#L528) | READONLY，值 = `V8_ENABLE_DIRECT_HANDLE_BOOL` |
| `conservative_stack_scanning` | [`src/flags/flag-definitions.h:514`](../../../v8/src/flags/flag-definitions.h#L514) | direct handle 打开时是 READONLY true |
| `verify_bytecode_light` | [`src/flags/flag-definitions.h:3753`](../../../v8/src/flags/flag-definitions.h#L3753) | 字节码轻量校验（默认 false） |
| `verify_bytecode_full` | [`src/flags/flag-definitions.h:3756`](../../../v8/src/flags/flag-definitions.h#L3756) | 全量校验（`DEBUG_BOOL`），与 light 互斥 |
| `print_handles` | [`src/flags/flag-definitions.h:3941`](../../../v8/src/flags/flag-definitions.h#L3941) | GC 后打印句柄（developer flag） |
| `print_global_handles` | [`src/flags/flag-definitions.h:3944`](../../../v8/src/flags/flag-definitions.h#L3944) | GC 后打印全局句柄（developer flag） |
| `check_handle_count` | [`src/flags/flag-definitions.h:3942`](../../../v8/src/flags/flag-definitions.h#L3942) | 句柄数量越界断言 |

**C. 关键事实：沙箱与指针压缩没有运行期开关。**
`grep -n "DEFINE_BOOL(sandbox," src/flags/flag-definitions.h` 0 命中；
`grep -n pointer_compression src/flags/flag-definitions.h` 0 命中（唯一相关的
`better_code_range_allocation` 与 `trace_gc_object_stats_all_objects` 只是间接受 `#ifdef` 影响）。
也就是说**你不可能用 `d8 --no-sandbox` 关掉沙箱**——它是编译期决定的。
这也正是「本树无法运行验证具体配置」的根因：要回答「这台机器上沙箱开着吗」，
必须看构建时的 args.gn，而不是看命令行。

## 6. 与其他流程的衔接

**入 ← FLOW-02（`H-BOOT-TO-SANDBOX`）**
- `from`：[`V8::InitializePlatform @ src/init/v8.cc:116`](../../../v8/src/init/v8.cc#L116) → [`V8::Initialize @ src/init/v8.cc:201`](../../../v8/src/init/v8.cc#L201)
- `to`：[`Sandbox::Initialize @ src/sandbox/sandbox.cc:436`](../../../v8/src/sandbox/sandbox.cc#L436)
- 实测衔接点：[`src/init/v8.cc:257`](../../../v8/src/init/v8.cc#L257) 处 `Sandbox::InitializeDefaultOncePerProcess(GetCurrentPlatform(),
  GetPlatformVirtualAddressSpace());` 紧跟一行 `CHECK_EQ(kSandboxSize, Sandbox::current()->size());`。
  注释原文「If enabled, the sandbox must be initialized first.」。
- 顺序约束：`InitializePlatform` 必须在 `Initialize` 之前（`V8::Initialize` 里 `CHECK(platform_)`），
  而沙箱初始化必须在**任何 Isolate 创建之前**，因为它决定了 cage base 与整段地址空间。

**入 ← FLOW-07（`H-OBJECTS-TO-SANDBOX`）**
- `from`：[`Map::DeprecateTransitionTree @ src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707) 一侧的对象字段布局，
  具体到「字段怎么存指针」这一层是 [`TaggedMember @ src/objects/tagged-field.h:27`](../../../v8/src/objects/tagged-field.h#L27)
- `to`：[`Sandbox::InitializeConstants @ src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608)
- 衔接说明：`InitializeConstants` 本身**只做一件事**（钉 empty backing store），
  所以这个 handoff 的语义是「对象字段的哨兵值由沙箱初始化阶段确定」，
  而不是「对象系统调用沙箱初始化」。真正让对象字段受沙箱约束的是
  `TaggedMember` 的 `CompressionScheme` 模板参数与 `SandboxedPointer` 的编解码——
  前者在编译期选定，后者在每次读写时执行。**契约把 to 定为 `InitializeConstants`，
  语义上偏「常量初始化」一侧，若总控希望 handoff 表达「对象字段的取址方式」，
  `to` 更合适的是 [`ReadSandboxedPointerField @ src/sandbox/sandboxed-pointer-inl.h:18`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L18)。**
- 下游：`H-BOOT-TO-HEAP`（[`Heap::SetUp @ src/heap/heap.cc:5276`](../../../v8/src/heap/heap.cc#L5276)）在沙箱与 IsolateData 就绪之后，
  各指针表的 `Space` 才有着落；`H-ISOLATE-TO-API`（[`Isolate::New @ src/api/api.cc:10305`](../../../v8/src/api/api.cc#L10305)）
  为每个 Isolate 建一套 EPT/TPT/JDT，ReadOnly 部分则从 `ReadOnlyArtifacts` 共享。

**出 → FLOW-09（无冻结 anchor_id，仅说明交界）**
沙箱表项的存活由 GC 决定：[`ExternalPointerTable::SweepAndCompact @ src/sandbox/external-pointer-table.cc:190`](../../../v8/src/sandbox/external-pointer-table.cc#L190)
与 [`GlobalHandles::IterateStrongRoots @ src/handles/global-handles.cc:906`](../../../v8/src/handles/global-handles.cc#L906) 都在 GC 侧被驱动。
按契约 §二，本文不新增 handoff。

**出 → FLOW-14（无冻结 anchor_id，仅说明交界）**
嵌入侧看到的是 `Persistent` / `Eternal` / `TracedReference` 三种 API 句柄，
它们分别落到 `GlobalHandles` 与 `TracedHandles`；`Local<T>` 落到 `HandleScope`。细节归 FLOW-14。

## 7. open_questions

1. **契约 FLOW-08 scope_in 里的 `TracedHandle` 不存在**。`include/v8-traced-handle.h` 里该标识符作为独立类 0 次出现
   （只有 `TracedHandles` 与 `WriteBarrier::MarkingFromTracedHandle`）；公共类型是
   [`TracedReference @ include/v8-traced-handle.h:166`](../../../v8/include/v8-traced-handle.h#L166)。契约需修订。
2. **契约 FLOW-08 scope_in 里的 `code-pointer-table` 已删除**。`src/sandbox/code-pointer-table.h` 不存在，
   `CodePointerTable` 类也不存在；删除提交 `bafbb8a8025`「sandbox: Replace CPT with TPT」（2026-06-01，
   HEAD 的祖先）。现在 `Code` 走 `TrustedPointerTable`，调用点走 `JSDispatchTable`。
   契约需修订为 TPT/JDT。
3. **`docs/sandbox/architecture.md` 与代码冲突 8 处**（详见 §3.8）。
   其中最实质的是 guard region 尺寸（文档 32GB，代码 64GB）与整份 CPT 描述已过期。
   该 docs 文件是本文档最重要的「参考资料」，但当前不可信。
4. **`H-OBJECTS-TO-SANDBOX` 的 to 语义偏弱**（见 §6）：`InitializeConstants` 只初始化一个哨兵常量，
   无法承载「对象内外部指针由表间接寻址」这个含义。建议总控把 to 改为
   [`ReadExternalPointerField @ src/sandbox/external-pointer-inl.h:209`](../../../v8/src/sandbox/external-pointer-inl.h#L209) 或
   [`ReadSandboxedPointerField @ src/sandbox/sandboxed-pointer-inl.h:18`](../../../v8/src/sandbox/sandboxed-pointer-inl.h#L18)。
5. **沙箱尺寸与 guard region 的最终数值依赖目标平台宏**（`V8_TARGET_OS_ANDROID` / `_IOS`
   / `V8_HOST_ARCH_RISCV64` / `V8_TARGET_ARCH_LOONG64` / `V8_TARGET_ARCH_ARM64 && V8_TARGET_OS_CHROMEOS`）。
   本文给的 1TB + 64GB 是「其余平台」分支，即 x64 Linux 的预期分支，但**未经构建验证**。
6. **partially-reserved sandbox 下 guard region 不创建**，此时 `is_partially_reserved()` 为真、
   安全性质由 README 自述为较弱。这种形态在什么 OS 上实际发生（README 举 Windows 8.1 之前），
   本树只有注释，无法核实。
7. **`CppHeap` 与 Blink/Node 的具体关系**：本树无 Blink/Node 源码。本文关于「跨语言循环引用需要统一堆」
   的说明是基于 `CppHeap` 的基类列表与 `src/heap/cppgc-js/` 下的 `unified-heap-marking-*`、
   `cross-heap-remembered-set` 目录结构推断的，**属于推断而非直读调用方**。
8. **沙箱硬件支持（pkey）的实际可用性**：`v8_enable_sandbox_hardware_support` 默认 false，
   `strict_pkey_sandbox` 只在定义了该宏时才存在，代码注释自称「experimental」「currently only works on x64 Linux」。
   按契约 §五「禁止把 experimental 当主产品行为」，本文只登记存在性，不描述其运行时语义。
9. **`--sandbox-testing` 的 crash filter 平台支持**：`src/sandbox/README.md` 自述「currently only available on Linux」，
   未在代码中逐平台核对条件编译。
10. **LEAK_SANITIZER 构建下 tag 校验可被绕过**（见 §3.4 末尾的例外说明）：
    [`ExternalPointerTable::HandleToIndex @ src/sandbox/external-pointer-table-inl.h:347`](../../../v8/src/sandbox/external-pointer-table-inl.h#L347) 的 LSan 分支
    让表项存裸指针副本，注释自称不安全、只应测试环境使用。本文无法判断任何具体发行版是否启用了 LSan，
    但它确实是「沙箱保护强度」的一个构建期变量，需求证时须先确认构建配置。
11. **表项压缩（compaction）的触发条件与频率**：`SweepAndCompact` 的调用方在 GC 侧（FLOW-09 边界），
    本文只描述「表项如何被回收」这一半，不描述「何时触发」。
