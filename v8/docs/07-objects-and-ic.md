---
doc_id: FLOW-07
title: 对象模型 —— Map / DescriptorArray / Elements / 内联缓存
owner: flow-objects
status: done
confidence: high
source_root: /home/edwin/SourceCode/v8
source_rev: db3346ac740
v8_version: 16.1.0
scope_in:
  - "src/objects/map.{h,cc,cc-inl}：Map 布局、transition tree、Deprecate、MapUpdater 入口"
  - "src/objects/descriptor-array.{h,inl.h}：DescriptorArray 布局、线性/二分查找、slack"
  - "src/objects/transitions.{h,cc}：TransitionsAccessor 的 6 种 encoding 与插入"
  - "src/objects/lookup.{h,cc,inl.h}：LookupIterator 状态机与写前准备/提交"
  - "src/objects/objects.cc：Object::GetProperty / SetProperty / AddDataProperty"
  - "src/objects/elements.{h,cc}、elements-kind.{h,cc}：ElementsKind 与 ElementsAccessor"
  - "src/ic/：ic.cc 的 LoadIC/StoreIC/KeyedLoadIC/KeyedStoreIC、handler-configuration、stub-cache、accessor-assembler"
  - "src/objects/feedback-vector.{h,cc}：FeedbackVector 槽位写入与 FeedbackNexus"
scope_out:
  - "GC 如何搬运/压缩 Map 与 DescriptorArray（FLOW-09）"
  - "指针压缩、TrustedPointer、沙箱间接寻址（FLOW-08）"
  - "字符串算法与 JSON 序列化（FLOW-10）"
  - "Maglev / TurboFan 内部如何把 feedback 变成图（FLOW-05，本文只到「谁消费」）"
entry_anchor: Map::DeprecateTransitionTree @ src/objects/map.cc:707
exit_anchor: KeyedStoreIC::Store @ src/ic/ic.cc:3044
handoff:
  - peer: FLOW-09
    direction: out
    anchor_id: H-OBJECTS-TO-GC
    from: Map::CopyWithField @ src/objects/map.cc:572
    to: Heap::AllocateRaw @ src/heap/heap-inl.h:215
  - peer: FLOW-08
    direction: out
    anchor_id: H-OBJECTS-TO-SANDBOX
    from: JSObject::elements @ src/objects/js-objects-inl.h:49
    to: Sandbox::InitializeConstants @ src/sandbox/sandbox.cc:608
  - peer: FLOW-10
    direction: out
    anchor_id: H-OBJECTS-TO-SUBSTRATES
    from: Object::SetProperty @ src/objects/objects.cc:2389
    to: JSRegExp::New @ src/objects/js-regexp.cc:156
  - peer: FLOW-05
    direction: out
    anchor_id: H-IC-TO-TIERING
    from: IC::OnFeedbackChanged @ src/ic/ic.cc:343
    to: FeedbackVector @ src/objects/feedback-vector.h:306
unverifiable:
  - "无法编译运行验证（本树无 build/、buildtools/、out/，gn/ninja/d8 一律不可用）"
  - "无法实测 IC 命中/未命中比例、polymorphic 退化的实际频率：需要 d8 + --trace-ic 运行"
  - "elements 转换的分配开销、Map 数量增长曲线：需要运行时计数（--trace-maps / heap snapshot）"
open_questions:
  - "docs/runtime/hidden-classes-and-ics.md 给出的 IC 状态格只有 4 态，但 src/common/globals.h:1968 里还有 HOMOMORPHIC（见 IC::UpdateHomomorphicIC @ src/ic/ic.cc:581，受 --homomorphic-ic 控制）。该状态的判据与退化路径本文只写了一行，未展开。"
  - "src/ic/ic.cc 的 KeyedStoreIC::Store 对 DefineKeyedOwnIC 有大量 is-define-own 分支（TODO v8:12548 明说要重构），本文按「普通赋值」讲，define-own 语义未逐条覆盖。"
  - "MapUpdater 的完整性级别（Object.freeze/seal）分支（ConstructNewMapWithIntegrityLevelTransition @ src/objects/map-updater.cc:1206）未展开，只标了位置。"
  - "WasmGC 对象（WASM_OBJECT / WasmStruct map 复用 instance_descriptors_）在对象模型里的特殊路径未覆盖，属 FLOW-11。"
  - "本树 third_party/ 无 ICU、无 build/，因此无法确认 --fast-properties-soft-limit 等 flag 在真实负载下的默认取值影响。"
---

# FLOW-07 对象模型 —— Map / DescriptorArray / Elements / 内联缓存

> 术语先行：**本文所说的 "hidden class" 在 V8 的 C++ 代码里就是 `Map`**。
> `grep -rin "hidden class" src/` 在本树返回 0 命中 —— `src/` 下没有任何一处使用这个词；
> 这个词只存在于文档层，`docs/runtime/hidden-classes-tutorial.md:5` 明确写成
> "**Hidden Classes** (`Map`s in V8's C++ codebase)"。
> 所以后文一律用 `Map`，不再使用 "hidden class" 作为符号名。

---

## 1. 一句话总览

一次 `obj.x = 1` 从 Ignition 的 `SetNamedProperty` 字节码出发（[`src/interpreter/bytecodes.h:191`](../../../v8/src/interpreter/bytecodes.h#L191)），
被派发到 CSA 生成的 `StoreIC` builtin（[`AccessorAssembler::StoreIC @ src/ic/accessor-assembler.cc:4155`](../../../v8/src/ic/accessor-assembler.cc#L4155)）；
**未命中反馈槽**时跌进运行时 [`Runtime_StoreIC_Miss @ src/ic/ic.cc:3484`](../../../v8/src/ic/ic.cc#L3484)，由 C++ 侧的
[`StoreIC::Store @ src/ic/ic.cc:2268`](../../../v8/src/ic/ic.cc#L2268) 建一个 `LookupIterator`，走到
[`StoreIC::UpdateCaches @ src/ic/ic.cc:2391`](../../../v8/src/ic/ic.cc#L2391) 算出 handler 并**写回反馈向量**，
再回到 [`Object::SetProperty @ src/objects/objects.cc:2389`](../../../v8/src/objects/objects.cc#L2389) → [`Object::TransitionAndWriteDataProperty @ src/objects/objects.cc:2945`](../../../v8/src/objects/objects.cc#L2945)
真正改 `Map` 并写字段；**命中之后**再也不进 C++，直接在 builtin 里用缓存的
`StoreHandler` 按 `StorageOffsetInWords` 做一次偏移写。

跨的层：字节码层（FLOW-04）→ IC builtin 层（CSA/汇编）→ C++ IC 层（`src/ic/ic.cc`）→
`LookupIterator` 状态机（对象查找层）→ `Map` / `DescriptorArray` / `ElementsAccessor`（对象布局层）
→ `Heap::AllocateRaw`（堆层，FLOW-09）。本文的入口锚点是「Map 失效」的起点
[`Map::DeprecateTransitionTree @ src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707)，出口是键控存的最外层
[`KeyedStoreIC::Store @ src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044)。

## 2. 时序图

冷路径（首次 `obj.x = 1`，反馈槽为 uninitialized）：

```mermaid
sequenceDiagram
  participant BC as SetNamedProperty(bytecode)
  participant B as AccessorAssembler::StoreIC
  participant RT as Runtime_StoreIC_Miss
  participant IC as StoreIC::Store
  participant LI as LookupIterator
  participant M as Map::TransitionToDataProperty
  participant FV as FeedbackNexus::ConfigureMonomorphic
  participant OBJ as Object::TransitionAndWriteDataProperty

  BC->>B: Dispatch() 带 slot + vector
  B->>B: TryMonomorphicCase 未命中 (slot uninitialized)
  B->>RT: TailCallRuntime(kStoreIC_Miss)
  RT->>IC: ic.UpdateState + ic.Store
  IC->>LI: LookupIterator(isolate, object, key)
  IC->>LI: PrepareTransitionToDataProperty
  LI->>M: Map::TransitionToDataProperty
  M->>M: TransitionsAccessor::SearchTransition 未命中
  M->>M: Map::CopyWithField → CopyReplaceDescriptors → ConnectTransition
  IC->>IC: StoreIC::ComputeHandler(TRANSITION) → StoreHandler::StoreTransition
  IC->>FV: IC::SetCache → UpdateMonomorphicIC → ConfigureVectorState
  Note over FV: 缓存写回点 #1：弱 Map + handler 落进 FeedbackVector
  IC->>OBJ: Object::SetProperty
  OBJ->>LI: ApplyTransitionToDataProperty
  OBJ->>LI: WriteDataValue → JSObject::WriteToField
```

热路径（第 10 次，反馈槽 monomorphic 且 Map 未 deprecated）：

```mermaid
flowchart LR
  A["SetNamedProperty @ src/interpreter/bytecodes.h:191"] --> B["AccessorAssembler::StoreIC @ src/ic/accessor-assembler.cc:4155"]
  B --> C{"IsDeprecatedMap(receiver_map)?"}
  C -- 是 --> MISS["Runtime_StoreIC_Miss @ src/ic/ic.cc:3484"]
  C -- 否 --> D["TryMonomorphicCase @ src/ic/accessor-assembler.cc:70"]
  D -- 命中 --> E["HandleStoreICHandlerCase @ src/ic/accessor-assembler.cc:1471"]
  E --> F["HandleStoreICSmiHandlerCase @ src/ic/accessor-assembler.cc:2251"]
  F --> G["按 StorageOffsetInWords 直接写字段槽"]
  D -- 未命中 --> MISS
```

## 3. 分阶段正文

### 3.1 阶段一：`Map` 是对象布局的唯一真相

- **做什么**：每个 `HeapObject` 的第 0 个字是 `map_`。`Map` 自己描述：实例大小、in-object 属性起始偏移、
  `ElementsKind`（6 bit）、`instance_descriptors_`（指向 `DescriptorArray`）、`prototype_`、
  `transitions_or_prototype_info_`（出边或原型信息）、`prototype_validity_cell_`。
  JS 对象没有 C++ 结构体声明，字段偏移完全由 `Map` + `DescriptorArray` 的 `FieldIndex` 决定。
- **关键锚点**：
  - `class Map` @ [src/objects/map.h:254](../../../v8/src/objects/map.h#L254)（`V8_OBJECT class Map : public HeapObject`，注释里画了完整字布局）
  - `DescriptorArray` @ [src/objects/descriptor-array.h:108](../../../v8/src/objects/descriptor-array.h#L108)
  - `Map::kPrototypeChainInvalid` @ [src/objects/map.h:628](../../../v8/src/objects/map.h#L628)（validity cell 的失效值）
  - `DescriptorArray::kMaxElementsForLinearSearch` @ [src/objects/descriptor-array.h:114](../../../v8/src/objects/descriptor-array.h#L114)（阈值 32）
  - `kMaxNumberOfDescriptors` @ [src/objects/property-details.h:249](../../../v8/src/objects/property-details.h#L249)（`(1 << 10) - 4` = 1020）
  - `Map::GetOrCreatePrototypeChainValidityCell` @ [src/objects/map.cc:2574](../../../v8/src/objects/map.cc#L2574)
- **为什么这么设计**：`Map` 是常量大小（`Map::kSize`），不能内嵌任意长的属性表，所以把变长部分
  拆成两个独立对象：`DescriptorArray`（属性名 + `PropertyDetails` + `FieldType`）与
  `TransitionsAccessor`（出边）。这样**同一构造路径上的多个 `Map` 可以共享同一个 `DescriptorArray`
  前缀**，只用自己的 `NumberOfOwnDescriptors` 截断视图 —— 建 `{}` 的第二个、第三个对象不复制描述符。
  另外 `Map` 里放 `prototype_validity_cell_`，让「原型链上有人加属性」这件事退化成一次 `Cell` 值比较，
  不必每次沿原型链逐个比 `Map`。
- **常见误解**：`Map` 不是 JS 的 `Map` 集合类型，也不是「类」；它对应的 JS 侧概念是**形状/隐藏类**。
  反过来 JS 的 `new Map()` 对象在 V8 里是 `JSMap`，两者毫无关系。

### 3.2 阶段二：transition tree —— 何时新建、何时复用、何时退化成字典

- **做什么**：加属性时先查父 `Map` 的出边，有匹配的 `(name, kind, attributes)` 就**复用**目标 `Map`；
  没有才 `Map::CopyWithField` 造新 `Map`，再 `ConnectTransition` 把边接上。
  出边的编码是分级的：0/1 条走后两个特例（`kUninitialized` / `kWeakRef` 内联弱指针），
  分支变多才升级成 `TransitionArray`。
- **关键锚点**：
  - `Map::TransitionToDataProperty` @ [src/objects/map.cc:2111](../../../v8/src/objects/map.cc#L2111)
  - `TransitionsAccessor::SearchTransition` @ [src/objects/transitions.cc:243](../../../v8/src/objects/transitions.cc#L243)
  - `Map::CopyWithField` @ [src/objects/map.cc:572](../../../v8/src/objects/map.cc#L572)
  - `Map::CopyReplaceDescriptors` @ [src/objects/map.cc:1680](../../../v8/src/objects/map.cc#L1680)（以及接受 `InitMap` 回调的模板版 `Map::CopyReplaceDescriptors` @ [src/objects/map.cc:1696](../../../v8/src/objects/map.cc#L1696)）
  - `Map::ConnectTransition` @ [src/objects/map.cc:1649](../../../v8/src/objects/map.cc#L1649)
  - `TransitionsAccessor::InsertHelper` @ [src/objects/transitions.cc:43](../../../v8/src/objects/transitions.cc#L43)
  - `TransitionsAccessor::Encoding` @ [src/objects/transitions.h:226](../../../v8/src/objects/transitions.h#L226)（6 种：kPrototypeInfo / kUninitialized / kMigrationTarget / kWeakRef / kFullTransitionArray / kPrototypeSharedClosureInfo）
  - `Map::TooManyFastProperties` @ [src/objects/map-inl.h:317](../../../v8/src/objects/map-inl.h#L317)
  - `fast_properties_soft_limit` @ [src/flags/flag-definitions.h:3303](../../../v8/src/flags/flag-definitions.h#L3303)
  - `Map::Normalize` @ [src/objects/map.cc:1381](../../../v8/src/objects/map.cc#L1381)
  - `JSObject::NormalizeProperties` @ [src/objects/js-objects.cc:4233](../../../v8/src/objects/js-objects.cc#L4233)
  - `TransitionsAccessor::CanHaveMoreTransitions` @ [src/objects/transitions.cc:332](../../../v8/src/objects/transitions.cc#L332)
- **为什么这么设计**：真实程序里绝大多数 `Map` 出边是 0 或 1 条（构造函数里 `this.a = 1; this.b = 2;`
  形成一条链）。给每个 `Map` 都分配一个 `TransitionArray` 会浪费大量内存，所以
  `InsertHelper` 对 `SIMPLE_PROPERTY_TRANSITION` 且当前为空的情况直接
  `ReplaceTransitions(isolate, map, MakeWeak(*target))` —— **一个弱指针就是全部状态**，
  连转移用的 key 都不存，靠回读目标 `Map` 的最后一个 descriptor 得到
  （这就是 `GetSimpleTransitionKey` 的取巧处）。退化路径是显式的：
  `TooManyFastProperties` 只在 `UnusedPropertyFields() == 0`、`store_origin == kMaybeKeyed`、
  非 prototype map、且「出对象的字段数 > max(--fast-properties-soft-limit, in-object 槽数)」时返回 true，
  然后 `Map::TransitionToDataProperty` 走 `Map::Normalize` 变字典模式。`delete` 则在 `holder->HasFastProperties()` 成立时无条件走
  `LookupIterator::Delete` → `JSObject::NormalizeProperties`。
- **常见误解**：以为属性多了就自动变字典。看代码：`TooManyFastProperties` 里对
  `store_origin != StoreOrigin::kMaybeKeyed` 直接 `return false`（三道 early-return 中的第二道），也就是说
  **点号命名存（`obj.a = ...`）在 SOFT 限额上不会触发字典化**，字典化主要由键控存
  （`obj[k] = ...`，`kMaybeKeyed`）、`delete`、以及描述符数触到 1020 上限导致
  （`Map::CopyWithField` 里 `if (map->NumberOfOwnDescriptors() >= kMaxNumberOfDescriptors) return MaybeHandle<Map>();`
  返回空 handle，`Map::TransitionToDataProperty` 于是走 `Map::Normalize`）。
  "属性一多就变 dictionary" 在命名存这条路上是不准确的。

### 3.3 阶段三：`Map::DeprecateTransitionTree` —— 入口锚点，谁触发它

- **做什么**：`DeprecateTransitionTree` 先 `CHECK(CanBeDeprecated())`，然后
  `DeprecateTransitionTreeImpl` 递归地把整棵子树逐个 `set_is_deprecated(true)`，
  每个节点都要 `DeoptimizeDependencyGroups<Map>(kTransitionGroup)` 失效依赖旧形状的优化代码、
  并 `NotifyLeafMapLayoutChange`（后者只在 map 还 `is_stable()` 时进一步 invalidate
  `kPrototypeCheckGroup`）。注意它**不碰** `raw_transitions()`：出边仍在，
  只是这些 map 从此都会被 IC 视为需要迁移。
  迁移目标的缓存是另一件事：只有开了 `--fast-map-update`、且该 map 的
  `GetEncoding() == kUninitialized`（本来没有出边）时，
  [`TransitionsAccessor::SetMigrationTarget @ src/objects/transitions.cc:548`](../../../v8/src/objects/transitions.cc#L548)
  才会把迁移目标 `Map` 强引用塞进 `raw_transitions`，此时编码才是 `kMigrationTarget`。
- **关键锚点**：
  - `Map::DeprecateTransitionTree` @ [src/objects/map.cc:707](../../../v8/src/objects/map.cc#L707)
  - `Map::DeprecateTransitionTreeImpl` @ [src/objects/map.cc:713](../../../v8/src/objects/map.cc#L713)
  - `Map::CanBeDeprecated` @ [src/objects/map-inl.h:894](../../../v8/src/objects/map-inl.h#L894)
  - `Map::NotifyLeafMapLayoutChange` @ [src/objects/map-inl.h:906](../../../v8/src/objects/map-inl.h#L906)
  - `DependentCode::DeoptimizeDependencyGroups` @ [src/objects/dependent-code.h:86](../../../v8/src/objects/dependent-code.h#L86)
  - `MapUpdater` @ [src/objects/map-updater.h:51](../../../v8/src/objects/map-updater.h#L51)
  - `MapUpdater::FindSplitMap` @ [src/objects/map-updater.cc:1054](../../../v8/src/objects/map-updater.cc#L1054)
  - `MapUpdater::ConstructNewMap` @ [src/objects/map-updater.cc:1090](../../../v8/src/objects/map-updater.cc#L1090)
  - 唯一调用点：`maybe_transition.ToHandleChecked()->DeprecateTransitionTree(isolate_)` @ [src/objects/map-updater.cc:1113](../../../v8/src/objects/map-updater.cc#L1113)
  - `MapUpdater::TryReconfigureToDataFieldInplace` @ [src/objects/map-updater.cc:513](../../../v8/src/objects/map-updater.cc#L513)
  - `Map::Update` @ [src/objects/map.cc:905](../../../v8/src/objects/map.cc#L905)
  - `JSObject::MigrateInstance` @ [src/objects/js-objects.cc:3942](../../../v8/src/objects/js-objects.cc#L3942)
  - `Map::TryUpdate` @ [src/objects/map.cc:817](../../../v8/src/objects/map.cc#L817)
- **为什么这么设计**：触发者是**同一个形状族里有人把字段的表示放宽了**。
  `MapUpdater::ConstructNewMap` 从 root map 重放描述符序列算出新数组，
  `FindSplitMap` 找出旧分支与新的泛化分支从哪里分开，然后**只废弃分叉点以下的旧子树**。
  这样所有同类实例会收敛到同一个新 `Map`，而不是每遇到一次类型冲突就各有各的 `Map`
  （否则多态爆炸）。废弃而不是原地改，是因为旧 `Map` 可能正被反馈向量弱引用、
  被优化代码的 `DependencyGroup` 依赖，只能标记后由 IC 的
  `MigrateDeprecated`（[`src/ic/ic.cc:364`](../../../v8/src/ic/ic.cc#L364)）在下次访问时把实例搬过去。
- **常见误解**：`CanBeDeprecated` 不是看 `Map` 有几个属性，而是逐条扫自己的 descriptor：
  只要有一条 `Representation::MightCauseMapDeprecation()` 为真、或有一条
  `kind == kData && location == kDescriptor`（描述符内嵌的常量）就返回 true。
  而 `MightCauseMapDeprecation` 的实现**恰好是反直觉的**：
  `IsTagged() || IsHeapObject() || IsDouble() || IsWasmValue()` 一律 `return false`，
  只有 `None` 和 `Smi` 才 `return true`。也就是说**含 `Double` 字段的形状本身不容易被废弃**
  （注释写明 "HeapObject to tagged representation change can be done in-place"，
  "Boxed double to tagged transition is always done in-place"），
  容易触发废弃的是**目前还是 `Smi`/`None`、但马上要被放宽成 `Double` 的字段**
  （因为要分配 `HeapNumber` 盒子，无法原地改）。

### 3.4 阶段四：`DescriptorArray` 与 `LookupIterator` 状态机

- **做什么**：`LookupIterator` 是一个**栈上**的状态机，把 ECMAScript 的
  `[[Get]]` / `[[Set]]` / `[[GetOwnProperty]]` 拆成 `State` 枚举 + `Next()` 前进。
  它同时持有三个对象：`receiver_`（JS 的 `this`）、`lookup_start_object_`（查找起点）、
  `holder_`（当前遍历到的原型链节点）—— `super.x` 时前两者不同。
  查属性名走 `DescriptorArray`（≤32 个描述符线性扫，否则用 10 bit 的 `DescriptorPointer` 二分），
  查元素走下标的 `ElementsAccessor`。
- **关键锚点**：
  - `LookupIterator` @ [src/objects/lookup.h:55](../../../v8/src/objects/lookup.h#L55)
  - `LookupIterator::State` @ [src/objects/lookup.h:70](../../../v8/src/objects/lookup.h#L70)（NOT_FOUND / STRING_LOOKUP_START_OBJECT / TYPED_ARRAY_INDEX_NOT_FOUND / ACCESS_CHECK / INTERCEPTOR / JSPROXY / ACCESSOR / DATA / WASM_OBJECT / MODULE_NAMESPACE / TRANSITION，且 `BEFORE_PROPERTY = INTERCEPTOR`）
  - `LookupIterator::Next` @ [src/objects/lookup.cc:79](../../../v8/src/objects/lookup.cc#L79)
  - `LookupIterator::PrepareForDataProperty` @ [src/objects/lookup.cc:431](../../../v8/src/objects/lookup.cc#L431)
  - `LookupIterator::PrepareTransitionToDataProperty` @ [src/objects/lookup.cc:664](../../../v8/src/objects/lookup.cc#L664)
  - `LookupIterator::ApplyTransitionToDataProperty` @ [src/objects/lookup.cc:731](../../../v8/src/objects/lookup.cc#L731)
  - `LookupIterator::WriteDataValue` @ [src/objects/lookup.cc:1160](../../../v8/src/objects/lookup.cc#L1160)
  - `LookupIterator::IsCacheableTransition` @ [src/objects/lookup-inl.h:313](../../../v8/src/objects/lookup-inl.h#L313)
  - `DescriptorArray::Search` @ [src/objects/descriptor-array-inl.h:190](../../../v8/src/objects/descriptor-array-inl.h#L190)
  - `DescriptorArray::Append` @ [src/objects/descriptor-array-inl.h:435](../../../v8/src/objects/descriptor-array-inl.h#L435)
  - `Object::GetProperty` @ [src/objects/objects.cc:1332](../../../v8/src/objects/objects.cc#L1332)
  - `Object::SetPropertyInternal` @ [src/objects/objects.cc:2400](../../../v8/src/objects/objects.cc#L2400)
  - `Object::SetDataProperty` @ [src/objects/objects.cc:2824](../../../v8/src/objects/objects.cc#L2824)
  - `Object::AddDataProperty` @ [src/objects/objects.cc:2875](../../../v8/src/objects/objects.cc#L2875)
  - `JSReceiver::GetProperty` @ [src/objects/js-objects-inl.h:60](../../../v8/src/objects/js-objects-inl.h#L60)
- **为什么这么设计**：如果用递归函数沿原型链查找，每层都要把「是数据还是访问器、要不要 access check、
  有没有 interceptor、是不是 Proxy」的判断重做一遍，而**写路径必须在查找过程中保留中间状态**
  （`PrepareTransitionToDataProperty` 先把 `transition_map` 预备好、再 `ApplyTransitionToDataProperty` 提交，
  中间可能因为属性太多而失败）。状态机把「查找」和「动作」分离：
  `Next()` 只推进状态，调用方看到 `DATA` 就写、看到 `INTERCEPTOR` 就回调、看到
  `TYPED_ARRAY_INDEX_NOT_FOUND` 就直接返回 `undefined`（不许走原型链）。
  `TRANSITION` 被文档注明「在查找期间不应被观察到」，就是给写路径专用的中间态。
- **常见误解**：以为 `LookupIterator` 会一直走到原型链顶。`PROTOTYPE_CHAIN` 只是默认 configuration；
  `OWN` / `OWN_SKIP_INTERCEPTOR` 会提前停在起点对象上，而 `JSPROXY` 状态是**终止**而不是继续 ——
  Proxy 的 trap 必须由调用方（`JSProxy::GetProperty`）自己发，迭代器不做。

### 3.5 阶段五：Elements —— 种类、转换点、入口

- **做什么**：`elements_` 指针指向 `FixedArray` / `FixedDoubleArray` / `NumberDictionary`。
  `Map` 的 `ElementsKind` 记录表示法与 packed/holey。转换是**单向栅格**，
  真正的转换代码在 `ElementsAccessorBase::TransitionElementsKindImpl`：
  double↔object 需要重分配整个 backing store，smi↔double 同理；只有「仅 map 变」的情况才省掉复制。
- **关键锚点**：
  - `enum ElementsKind` @ [src/objects/elements-kind.h:93](../../../v8/src/objects/elements-kind.h#L93)
  - `kFastElementsKindSequence` @ [src/objects/elements-kind.cc:141](../../../v8/src/objects/elements-kind.cc#L141)（PACKED_SMI→HOLEY_SMI→PACKED_DOUBLE→HOLEY_DOUBLE→PACKED→HOLEY，**这是转换序，不是 enum 序**）
  - `IsMoreGeneralElementsKindTransition` @ [src/objects/elements-kind.cc:182](../../../v8/src/objects/elements-kind.cc#L182)
  - `GetMoreGeneralElementsKind` @ [src/objects/elements-kind.h:527](../../../v8/src/objects/elements-kind.h#L527)
  - `GetHoleyElementsKind` @ [src/objects/elements-kind.h:442](../../../v8/src/objects/elements-kind.h#L442)
  - `ElementsAccessor` @ [src/objects/elements.h:21](../../../v8/src/objects/elements.h#L21)
  - `ElementsAccessor::ForKind` @ [src/objects/elements.h:29](../../../v8/src/objects/elements.h#L29)
  - `ElementsAccessorBase` @ [src/objects/elements.cc:665](../../../v8/src/objects/elements.cc#L665)
  - `ElementsAccessor::InitializeOncePerProcess` @ [src/objects/elements.cc:6001](../../../v8/src/objects/elements.cc#L6001)（256 项表，index 是 attacker-controlled 的 ElementsKind）
  - `ELEMENTS_LIST` @ [src/objects/elements.cc:116](../../../v8/src/objects/elements.cc#L116)（宏表，顺序必须与 enum 一致，有 `static_assert(IsIdentityMapping(...))`）
  - `TransitionElementsKindImpl` @ [src/objects/elements.cc:1000](../../../v8/src/objects/elements.cc#L1000)
  - `JSObject::GetElementsTransitionMap` @ [src/objects/js-objects.cc:3875](../../../v8/src/objects/js-objects.cc#L3875)
  - `Map::TransitionElementsTo` @ [src/objects/map.cc:1144](../../../v8/src/objects/map.cc#L1144)
  - `JSObject::TransitionElementsKind` @ [src/objects/js-objects.cc:5913](../../../v8/src/objects/js-objects.cc#L5913)
  - `JSObject::NormalizeElements` @ [src/objects/js-objects.cc:4471](../../../v8/src/objects/js-objects.cc#L4471)
  - **元素访问入口**：`JSObject::elements` @ [src/objects/js-objects-inl.h:49](../../../v8/src/objects/js-objects-inl.h#L49)、
    `JSObject::GetElementsAccessor` @ [src/objects/js-objects-inl.h:846](../../../v8/src/objects/js-objects-inl.h#L846)（对应的 `DECL_GETTER(GetElementsAccessor, ...)` @ [src/objects/js-objects.h:449](../../../v8/src/objects/js-objects.h#L449)）、
    `ElementsAccessor::Get` @ [src/objects/elements.h:61](../../../v8/src/objects/elements.h#L61)、`ElementsAccessorBase::GetImpl` @ [src/objects/elements.cc:758](../../../v8/src/objects/elements.cc#L758)
  - `JSReceiver::GetElement` @ [src/objects/js-objects-inl.h:68](../../../v8/src/objects/js-objects-inl.h#L68)
- **为什么这么设计**：`InitializeOncePerProcess` 里那个 256 项的表是**沙箱驱动**的设计：
  注释写明 `ElementsKind` 底层是 `uint8_t`，而它会被从沙箱内读出（可能被攻击者控制），
  所以宁可开 256 项数组也不在访问时做边界检查。
  另外 `ELEMENTS_LIST` 的顺序与 enum 顺序用 `static_assert(IsIdentityMapping(...))` 绑定，
  这样 `elements_accessors_[kind]` 是常数时间下标，不需要 switch。
- **常见误解**：两个都很容易搞反：
  1. **enum 数值顺序 ≠ 转换顺序**。enum 里 `PACKED_ELEMENTS=2`、`HOLEY_ELEMENTS=3`
     排在 `PACKED_DOUBLE_ELEMENTS=4` 前面，是为了让「是否是 FixedArray 支撑的快元素」
     能用一次无符号比较判掉；**不能用 `<` 比较两个 kind 的「宽窄」**，必须走
     `IsMoreGeneralElementsKindTransition` 或 `GetNextTransitionElementsKind`。
  2. `packed → holey` 是单向的。`new Array(10)`、`arr[5]=1` 越过 length、`delete arr[0]`
     都会掉到 holey，永不回升。

### 3.6 阶段六：IC —— handler 是什么、怎么被调用、怎么升级

- **做什么**：反馈槽（`FeedbackVector` 的 2 个字）记录 `[弱 Map, handler]`。
  handler 有三种物理形态：**(a) 31 bit 的 `Smi`**（最常见：in-object/PropertyArray 字段读写、
  常量、`Array.length`、元素读写）；**(b) 堆对象 `DataHandler` 子类**
  （需要额外指针时：原型上的属性、需要 validity_cell 守护的迁移、fast proxy）；
  **(c) 直接一个 `Code` 对象**（元素存取的通用 stub）。调用方是 CSA 生成的 builtin：
  先 `TryMonomorphicCase` 比对弱 Map，命中就拿 handler 分派，未命中走 polymorphic
  的 `WeakFixedArray` 线性比对，再不行就 megamorphic 探 `StubCache`。
- **关键锚点**：
  - **具体 handler 类型（要求实测）**：`LoadHandler` @ [src/ic/handler-configuration.h:28](../../../v8/src/ic/handler-configuration.h#L28)，
    `StoreHandler` @ [src/ic/handler-configuration.h:259](../../../v8/src/ic/handler-configuration.h#L259)，基类 `DataHandler` @ [src/objects/data-handler.h:18](../../../v8/src/objects/data-handler.h#L18)
  - `LoadHandler::LoadField` @ [src/ic/handler-configuration-inl.h:66](../../../v8/src/ic/handler-configuration-inl.h#L66)（另一重载 `LoadHandler::LoadField` @ [src/ic/handler-configuration-inl.h:81](../../../v8/src/ic/handler-configuration-inl.h#L81) 里拼 bitfield：KindBits | IsInobjectBits | IsDoubleBits | StorageOffsetInWordsBits）
  - `StoreHandler::StoreField` @ [src/ic/handler-configuration-inl.h:279](../../../v8/src/ic/handler-configuration-inl.h#L279)
  - `StoreHandler::StoreTransition` @ [src/ic/handler-configuration.cc:411](../../../v8/src/ic/handler-configuration.cc#L411)
  - `LoadHandler::LoadFromPrototype` @ [src/ic/handler-configuration.cc:119](../../../v8/src/ic/handler-configuration.cc#L119)
  - `AccessorAssembler::HandleLoadICHandlerCase` @ [src/ic/accessor-assembler.cc:439](../../../v8/src/ic/accessor-assembler.cc#L439)
  - `AccessorAssembler::HandleLoadICSmiHandlerCase` @ [src/ic/accessor-assembler.cc:595](../../../v8/src/ic/accessor-assembler.cc#L595)
  - `AccessorAssembler::HandleStoreICHandlerCase` @ [src/ic/accessor-assembler.cc:1471](../../../v8/src/ic/accessor-assembler.cc#L1471)
  - `AccessorAssembler::HandleStoreICSmiHandlerCase` @ [src/ic/accessor-assembler.cc:2251](../../../v8/src/ic/accessor-assembler.cc#L2251)
  - `AccessorAssembler::TryMonomorphicCase` @ [src/ic/accessor-assembler.cc:70](../../../v8/src/ic/accessor-assembler.cc#L70)
  - `AccessorAssembler::TryProbeStubCache` @ [src/ic/accessor-assembler.cc:3291](../../../v8/src/ic/accessor-assembler.cc#L3291)
  - `AccessorAssembler::EmitElementLoad` @ [src/ic/accessor-assembler.cc:2627](../../../v8/src/ic/accessor-assembler.cc#L2627)
  - `AccessorAssembler::LoadIC` @ [src/ic/accessor-assembler.cc:3402](../../../v8/src/ic/accessor-assembler.cc#L3402)、`LoadIC_BytecodeHandler` @ [src/ic/accessor-assembler.cc:3328](../../../v8/src/ic/accessor-assembler.cc#L3328)、`LoadIC_Field` @ [src/ic/accessor-assembler.cc:3501](../../../v8/src/ic/accessor-assembler.cc#L3501)
  - `LoadIC` @ [src/ic/ic.h:206](../../../v8/src/ic/ic.h#L206)、`KeyedLoadIC` @ [src/ic/ic.h:250](../../../v8/src/ic/ic.h#L250)、`StoreIC` @ [src/ic/ic.h:286](../../../v8/src/ic/ic.h#L286)、`KeyedStoreIC` @ [src/ic/ic.h:334](../../../v8/src/ic/ic.h#L334)
  - `LoadIC::Load` @ [src/ic/ic.cc:429](../../../v8/src/ic/ic.cc#L429)、`StoreIC::Store` @ [src/ic/ic.cc:2268](../../../v8/src/ic/ic.cc#L2268)、`KeyedStoreIC::Store` @ [src/ic/ic.cc:3044](../../../v8/src/ic/ic.cc#L3044)
  - `LoadIC::UpdateCaches` @ [src/ic/ic.cc:1013](../../../v8/src/ic/ic.cc#L1013)、`StoreIC::UpdateCaches` @ [src/ic/ic.cc:2391](../../../v8/src/ic/ic.cc#L2391)
  - `LoadIC::ComputeHandler` @ [src/ic/ic.cc:1113](../../../v8/src/ic/ic.cc#L1113)、`StoreIC::ComputeHandler` @ [src/ic/ic.cc:2437](../../../v8/src/ic/ic.cc#L2437)
  - `KeyedLoadIC::UpdateLoadElement` @ [src/ic/ic.cc:1527](../../../v8/src/ic/ic.cc#L1527)、`KeyedStoreIC::UpdateStoreElement` @ [src/ic/ic.cc:2730](../../../v8/src/ic/ic.cc#L2730)、`KeyedLoadIC::LoadElementHandler` @ [src/ic/ic.cc:1735](../../../v8/src/ic/ic.cc#L1735)
  - `IC::UpdateState` @ [src/ic/ic.cc:308](../../../v8/src/ic/ic.cc#L308)、`StoreIC::LookupForWrite` @ [src/ic/ic.cc:2017](../../../v8/src/ic/ic.cc#L2017)
  - `IC::UpdatePolymorphicIC` @ [src/ic/ic.cc:685](../../../v8/src/ic/ic.cc#L685)、`IC::UpdateMonomorphicIC` @ [src/ic/ic.cc:875](../../../v8/src/ic/ic.cc#L875)、`IC::UpdateHomomorphicIC` @ [src/ic/ic.cc:581](../../../v8/src/ic/ic.cc#L581)
  - `IC::UpdateMegamorphicCache` @ [src/ic/ic.cc:1097](../../../v8/src/ic/ic.cc#L1097)、`StubCache::Set` @ [src/ic/stub-cache.cc:86](../../../v8/src/ic/stub-cache.cc#L86)
  - `InlineCacheState` @ [src/common/globals.h:1968](../../../v8/src/common/globals.h#L1968)
  - `DEFAULT_MAX_POLYMORPHIC_MAP_COUNT` @ [src/flags/flag-definitions.h:3294](../../../v8/src/flags/flag-definitions.h#L3294)、`max_valid_polymorphic_map_count` @ [src/flags/flag-definitions.h:3295](../../../v8/src/flags/flag-definitions.h#L3295)
  - `FieldIndex` @ [src/objects/field-index.h:22](../../../v8/src/objects/field-index.h#L22)
- **为什么这么设计**：把「怎么读这个字段」压进一个 31 bit 的 `Smi`，是为了让快路径**完全不需要解引用
  除对象本身以外的东西** —— 拿到 handler 后只需 `SmiToInt32` + `DecodeWord32<StorageOffsetInWordsBits>`
  就能算出偏移。一旦需要额外指针（原型 holder、迁移目标 map、validity cell）就必然升格成堆上的
  `DataHandler`，这时多一次内存访问，但只在「非直接 own 字段」的场景才付这个代价。
  多态判据是**标志位可调**的：`UpdatePolymorphicIC` 里 `number_of_valid_maps >=
  v8_flags.max_valid_polymorphic_map_count` 就 `return false`，调用方 `IC::SetCache` 于是 fallthrough
  到 `ConfigureVectorState(MEGAMORPHIC, name)`。默认值 4，所以 MONOMORPHIC（1 个 map）→
  POLYMORPHIC（2~4 个）→ 第 5 个不同 map 转 MEGAMORPHIC。
- **常见误解**：megamorphic 不是「对象变了」而是**这个调用点**见过的 map 数超限；
  而且它只影响这一个反馈槽，同一函数里别的属性访问点可以还是 monomorphic。
  另一个高频误解：以为未命中就会 deopt 或重新编译 —— 未命中只是走一次 runtime 重算 handler，
  代码本身不动（只有 `--sparkplug-plus` 下会 patch baseline 的调用目标，见
  `IC::MaybePatchCode`，[`src/ic/ic.cc:343`](../../../v8/src/ic/ic.cc#L343) 附近的 `OnFeedbackChanged` 触发链路）。

### 3.7 阶段七：反馈向量的写入点与消费者（连到 FLOW-05）

- **做什么**：写入点集中在 `IC::SetCache`（[`src/ic/ic.cc:952`](../../../v8/src/ic/ic.cc#L952)）：它按当前 `InlineCacheState`
  分派到 `UpdateMonomorphicIC` / `UpdatePolymorphicIC` / `UpdateHomomorphicIC` /
  `UpdateMegamorphicCache`，最终落到 `FeedbackNexus::ConfigureMonomorphic` /
  `ConfigurePolymorphic` / `ConfigureMegamorphic`，真正动 `FeedbackVector` 的槽。
  状态一变就 `IC::OnFeedbackChanged` 通知分层器。消费者是 `FeedbackNexus`
  的读方法（`ic_state`、`GetFirstMap`、`FindHandlerForMap`）以及 Maglev/TurboFan 的
  feedback 处理（如 [`MaglevGraphBuilder::TryBuildElementAccess @ src/maglev/maglev-graph-builder.cc:5622`](../../../v8/src/maglev/maglev-graph-builder.cc#L5622)、
  [`JSHeapBroker::ProcessFeedbackMapsForElementAccess @ src/compiler/js-heap-broker.cc:971`](../../../v8/src/compiler/js-heap-broker.cc#L971)）。
- **关键锚点**：
  - `IC::SetCache` @ [src/ic/ic.cc:952](../../../v8/src/ic/ic.cc#L952)
  - `FeedbackNexus::ConfigureMonomorphic` @ [src/objects/feedback-vector.cc:1161](../../../v8/src/objects/feedback-vector.cc#L1161)（`SetFeedback(MakeWeak(*receiver_map), UPDATE_WRITE_BARRIER, *handler)`）
  - `FeedbackNexus::ConfigurePolymorphic` @ [src/objects/feedback-vector.cc:1179](../../../v8/src/objects/feedback-vector.cc#L1179)（先写非 deprecated 的，再写 deprecated 的）
  - `FeedbackNexus::ConfigureMegamorphic` @ [src/objects/feedback-vector.cc:687](../../../v8/src/objects/feedback-vector.cc#L687)（写 sentinel + `IcCheckType`）
  - `FeedbackVector` @ [src/objects/feedback-vector.h:306](../../../v8/src/objects/feedback-vector.h#L306)、`FeedbackNexus` @ [src/objects/feedback-vector.h:980](../../../v8/src/objects/feedback-vector.h#L980)
  - `FeedbackNexus::ic_state` @ [src/objects/feedback-vector.cc:711](../../../v8/src/objects/feedback-vector.cc#L711)、`GetFirstMap` @ [src/objects/feedback-vector.cc:702](../../../v8/src/objects/feedback-vector.cc#L702)
  - `IC::OnFeedbackChanged` @ [src/ic/ic.cc:343](../../../v8/src/ic/ic.cc#L343)
  - `TieringManager::NotifyICChanged` @ [src/execution/tiering-manager.cc:514](../../../v8/src/execution/tiering-manager.cc#L514)
  - `TieringManager::ShouldOptimize` @ [src/execution/tiering-manager.cc:447](../../../v8/src/execution/tiering-manager.cc#L447)
- **为什么这么设计**：`ConfigurePolymorphic` 里那个「先写 non-deprecated、再写 deprecated」的两趟循环
  不是排版问题：`UpdatePolymorphicIC` 里 deprecated 的 map 会被计数并从 valid 里扣掉，
  但**不能让它们消失** —— 它们的实例还需要被 `MigrateDeprecated` 认出来并迁移，
  所以必须留在数组尾部。`NotifyICChanged` 则保证「反馈变多」能立刻推动分层，
  而不是干等 interrupt budget 用完。
- **常见误解**：以为反馈向量会被 IC 直接改写任意槽位。实际所有写入都过
  `FeedbackNexus`（一个 `(vector, slot)` 的组合封装），handler 与 map 的写屏障、
  弱引用形式（`MakeWeak`）都由它统一处理；直接改 `FeedbackVector` 会漏写屏障。

### 3.8 `obj.x = 1` 的两条并发路径（要求的两路径图）

```mermaid
flowchart TD
  START["JS: obj.x = 1"] --> BC["SetNamedProperty @ src/interpreter/bytecodes.h:191"]
  BC --> STUB["AccessorAssembler::StoreIC @ src/ic/accessor-assembler.cc:4155"]

  STUB --> DEP{"IsDeprecatedMap?"}
  DEP -- 是 --> MISS
  DEP -- 否 --> TRY["TryMonomorphicCase @ src/ic/accessor-assembler.cc:70"]

  TRY -- "弱 Map 相等" --> HOT["HandleStoreICHandlerCase @ src/ic/accessor-assembler.cc:1471"]
  HOT --> SMICASE["HandleStoreICSmiHandlerCase @ src/ic/accessor-assembler.cc:2251"]
  SMICASE --> STOREFIELD["按 StoreHandler::StorageOffsetInWords 直接写"]
  STOREFIELD --> END1["返回 value，栈上无 C++ 帧"]

  TRY -- "槽未初始化/Map 不等" --> MISS["Runtime_StoreIC_Miss @ src/ic/ic.cc:3484"]
  MISS --> CXX["StoreIC::Store @ src/ic/ic.cc:2268"]
  CXX --> LI["LookupIterator @ src/objects/lookup.h:55"]
  LI --> UPD["StoreIC::UpdateCaches @ src/ic/ic.cc:2391"]
  UPD --> LFW["StoreIC::LookupForWrite @ src/ic/ic.cc:2017"]
  LFW --> PT["PrepareTransitionToDataProperty @ src/objects/lookup.cc:664"]
  PT --> TDP["Map::TransitionToDataProperty @ src/objects/map.cc:2111"]
  TDP --> CH["StoreIC::ComputeHandler @ src/ic/ic.cc:2437"]
  CH --> ST["StoreHandler::StoreTransition @ src/ic/handler-configuration.cc:411"]
  ST --> SETC["IC::SetCache @ src/ic/ic.cc:952"]
  SETC --> WB1["FeedbackNexus::ConfigureMonomorphic @ src/objects/feedback-vector.cc:1161"]
  WB1 -.->|"缓存写回点 #1"| TRY
  CXX --> SP["Object::SetProperty @ src/objects/objects.cc:2389"]
  SP --> ADP["Object::AddDataProperty @ src/objects/objects.cc:2875"]
  ADP --> TWD["Object::TransitionAndWriteDataProperty @ src/objects/objects.cc:2945"]
  TWD --> AT["ApplyTransitionToDataProperty @ src/objects/lookup.cc:731"]
  AT --> MIG["JSObject::MigrateToMap @ src/objects/js-objects.cc:3789"]
  MIG --> WDV["WriteDataValue @ src/objects/lookup.cc:1160"]
  WDV --> WTF["JSObject::WriteToField @ src/objects/js-objects-inl.h:472"]
  WTF --> END2["返回 value"]

  SETC --> WB2["IC::UpdateMegamorphicCache @ src/ic/ic.cc:1097 → StubCache::Set @ src/ic/stub-cache.cc:86"]
  WB2 -.->|"缓存写回点 #2（超态）"| STUB
  SETC --> WB3["IC::OnFeedbackChanged @ src/ic/ic.cc:343 → TieringManager::NotifyICChanged @ src/execution/tiering-manager.cc:514"]
  WB3 -.->|"缓存写回点 #3（通知分层）"| HOT
```

**三个缓存写回点必须区分清楚**：

| # | 符号 | 位置 | 写什么 | 谁读 |
|---|---|---|---|---|
| #1 | `FeedbackNexus::ConfigureMonomorphic` | [`src/objects/feedback-vector.cc:1161`](../../../v8/src/objects/feedback-vector.cc#L1161) | 弱 Map 指针 + handler（keyed 时是 [name, [Map, handler]]） | `TryMonomorphicCase`（builtin）、`FeedbackNexus::ic_state`、Maglev/TurboFan |
| #2 | `StubCache::Set` | [`src/ic/stub-cache.cc:86`](../../../v8/src/ic/stub-cache.cc#L86) | (name, map) → handler，并把旧 primary 条目降级到 secondary | `TryProbeStubCache`（超态 builtin） |
| #3 | `IC::OnFeedbackChanged` | [`src/ic/ic.cc:343`](../../../v8/src/ic/ic.cc#L343) | 不改数据，只推进「该函数该升级了」；下游是 `TieringManager::NotifyICChanged` @ [src/execution/tiering-manager.cc:514](../../../v8/src/execution/tiering-manager.cc#L514) | `TieringManager::ShouldOptimize` @ [src/execution/tiering-manager.cc:447](../../../v8/src/execution/tiering-manager.cc#L447) |

读侧（同一套缓存的另一条路）：[`GetNamedProperty @ src/interpreter/interpreter-generator.cc:610`](../../../v8/src/interpreter/interpreter-generator.cc#L610)
→ [`AccessorAssembler::LoadIC_BytecodeHandler @ src/ic/accessor-assembler.cc:3328`](../../../v8/src/ic/accessor-assembler.cc#L3328)（注释明确写
「hand-tuned to omit frame construction for common cases」，即常见 monomorphic 字段读连栈帧都不建）
→ 命中走 [`HandleLoadICSmiHandlerCase @ src/ic/accessor-assembler.cc:595`](../../../v8/src/ic/accessor-assembler.cc#L595)，
未命中 [`Runtime_LoadIC_Miss @ src/ic/ic.cc:3245`](../../../v8/src/ic/ic.cc#L3245) → [`LoadIC::Load @ src/ic/ic.cc:429`](../../../v8/src/ic/ic.cc#L429)
→ [`LoadIC::UpdateCaches @ src/ic/ic.cc:1013`](../../../v8/src/ic/ic.cc#L1013) → [`LoadIC::ComputeHandler @ src/ic/ic.cc:1113`](../../../v8/src/ic/ic.cc#L1113)
→ [`LoadHandler::LoadField @ src/ic/handler-configuration-inl.h:66`](../../../v8/src/ic/handler-configuration-inl.h#L66) → `IC::SetCache`。

## 4. 锚点表

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `class Map` | [`src/objects/map.h:254`](../../../v8/src/objects/map.h#L254) | Map 类声明（= hidden class），注释含完整字布局 |
| 2 | `Map::DeprecateTransitionTree` | [`src/objects/map.cc:707`](../../../v8/src/objects/map.cc#L707) | **本文入口**：整棵子树置 deprecated |
| 3 | `Map::DeprecateTransitionTreeImpl` | [`src/objects/map.cc:713`](../../../v8/src/objects/map.cc#L713) | 递归主体：置位 + kTransitionGroup deopt + 通知叶 map |
| 4 | `Map::ConnectTransition` | [`src/objects/map.cc:1649`](../../../v8/src/objects/map.cc#L1649) | 把父子 map 的边接上，插入 transition 表 |
| 5 | `Map::CopyReplaceDescriptors` | [`src/objects/map.cc:1680`](../../../v8/src/objects/map.cc#L1680) | 造新 map 时共享/替换描述符数组 |
| 6 | `Map::CopyWithField` | [`src/objects/map.cc:572`](../../../v8/src/objects/map.cc#L572) | 新增加字段型属性时新建 Map |
| 7 | `Map::TransitionToDataProperty` | [`src/objects/map.cc:2111`](../../../v8/src/objects/map.cc#L2111) | 复用已有出边，否则 CopyWithField / Normalize |
| 8 | `Map::Normalize` | [`src/objects/map.cc:1381`](../../../v8/src/objects/map.cc#L1381) | 快属性 → 字典模式的最后一步 |
| 9 | `Map::Update` | [`src/objects/map.cc:905`](../../../v8/src/objects/map.cc#L905) | deprecated map 的迁移入口（走 MapUpdater） |
| 10 | `Map::TooManyFastProperties` | [`src/objects/map-inl.h:317`](../../../v8/src/objects/map-inl.h#L317) | 字典化的判据（仅 kMaybeKeyed 生效） |
| 11 | `Map::CanBeDeprecated` | [`src/objects/map-inl.h:894`](../../../v8/src/objects/map-inl.h#L894) | 只有 Double/常量描述符才可能被废弃 |
| 12 | `MapUpdater` | [`src/objects/map-updater.h:51`](../../../v8/src/objects/map-updater.h#L51) | map 泛化状态机 |
| 13 | `MapUpdater::FindSplitMap` | [`src/objects/map-updater.cc:1054`](../../../v8/src/objects/map-updater.cc#L1054) | 旧分支与新泛化分支的分叉点 |
| 14 | `MapUpdater::ConstructNewMap` | [`src/objects/map-updater.cc:1090`](../../../v8/src/objects/map-updater.cc#L1090) | 唯一调用 DeprecateTransitionTree 的地方 |
| 15 | `DescriptorArray` | [`src/objects/descriptor-array.h:108`](../../../v8/src/objects/descriptor-array.h#L108) | 属性描述符数组（3 槽/条） |
| 16 | `DescriptorArray::Search` | [`src/objects/descriptor-array-inl.h:190`](../../../v8/src/objects/descriptor-array-inl.h#L190) | ≤32 线性，否则按 DescriptorPointer 二分 |
| 17 | `DescriptorArray::Append` | [`src/objects/descriptor-array-inl.h:435`](../../../v8/src/objects/descriptor-array-inl.h#L435) | 用 slack 就地追加，避免每次复制 |
| 18 | `kMaxNumberOfDescriptors` | [`src/objects/property-details.h:249`](../../../v8/src/objects/property-details.h#L249) | 1020（`(1<<10)-4`）；`Map::CopyWithField` 在 `>=` 时返回空 handle，调用方转 `Map::Normalize` |
| 19 | `TransitionsAccessor` | [`src/objects/transitions.h:74`](../../../v8/src/objects/transitions.h#L74) | 出边的 6 种编码统一访问器 |
| 20 | `TransitionsAccessor::Encoding` | [`src/objects/transitions.h:226`](../../../v8/src/objects/transitions.h#L226) | kUninitialized/kWeakRef/kFullTransitionArray 等 |
| 21 | `TransitionsAccessor::InsertHelper` | [`src/objects/transitions.cc:43`](../../../v8/src/objects/transitions.cc#L43) | 0/1 条出边用内联弱指针，多了才建数组 |
| 22 | `TransitionsAccessor::SearchTransition` | [`src/objects/transitions.cc:243`](../../../v8/src/objects/transitions.cc#L243) | 按 (name, kind, attributes) 查已有出边 |
| 23 | `LookupIterator` | [`src/objects/lookup.h:55`](../../../v8/src/objects/lookup.h#L55) | 栈上属性解析状态机 |
| 24 | `LookupIterator::State` | [`src/objects/lookup.h:70`](../../../v8/src/objects/lookup.h#L70) | NOT_FOUND/DATA/ACCESSOR/TRANSITION/JSPROXY 等 |
| 25 | `LookupIterator::Next` | [`src/objects/lookup.cc:79`](../../../v8/src/objects/lookup.cc#L79) | 状态推进；JSPROXY/TRANSITION 禁止续走 |
| 26 | `LookupIterator::PrepareTransitionToDataProperty` | [`src/objects/lookup.cc:664`](../../../v8/src/objects/lookup.cc#L664) | 写前预备 transition_map / PropertyCell |
| 27 | `LookupIterator::ApplyTransitionToDataProperty` | [`src/objects/lookup.cc:731`](../../../v8/src/objects/lookup.cc#L731) | 提交迁移并刷新 validity cell |
| 28 | `LookupIterator::WriteDataValue` | [`src/objects/lookup.cc:1160`](../../../v8/src/objects/lookup.cc#L1160) | 按 location 分派到 WriteToField / accessor->Set |
| 29 | `Object::GetProperty` | [`src/objects/objects.cc:1332`](../../../v8/src/objects/objects.cc#L1332) | 读的 C++ 兜底总入口 |
| 30 | `Object::SetProperty` | [`src/objects/objects.cc:2389`](../../../v8/src/objects/objects.cc#L2389) | 写的 C++ 兜底总入口 |
| 31 | `Object::TransitionAndWriteDataProperty` | [`src/objects/objects.cc:2945`](../../../v8/src/objects/objects.cc#L2945) | 加新属性：预备 + 提交 + 写值 |
| 32 | `JSObject::WriteToField` | [`src/objects/js-objects-inl.h:472`](../../../v8/src/objects/js-objects-inl.h#L472) | 真正落到 in-object 槽或 PropertyArray |
| 33 | `JSObject::MigrateInstance` | [`src/objects/js-objects.cc:3942`](../../../v8/src/objects/js-objects.cc#L3942) | 把 deprecated 实例搬到新 map |
| 34 | `JSObject::NormalizeProperties` | [`src/objects/js-objects.cc:4233`](../../../v8/src/objects/js-objects.cc#L4233) | delete / 属性过多时的字典化 |
| 35 | `JSObject::elements` | [`src/objects/js-objects-inl.h:49`](../../../v8/src/objects/js-objects-inl.h#L49) | **元素存储入口**：elements_ 指针 |
| 36 | `JSObject::GetElementsAccessor` | [`src/objects/js-objects-inl.h:846`](../../../v8/src/objects/js-objects-inl.h#L846) | 按 ElementsKind 取访问器 |
| 37 | `ElementsAccessor::ForKind` | [`src/objects/elements.h:29`](../../../v8/src/objects/elements.h#L29) | 常数时间下标：elements_accessors_[kind] |
| 38 | `ElementsAccessor::Get` | [`src/objects/elements.h:61`](../../../v8/src/objects/elements.h#L61) | 元素读的虚接口 |
| 39 | `ElementsAccessorBase` | [`src/objects/elements.cc:665`](../../../v8/src/objects/elements.cc#L665) | 各 ElementsKind 实现的 CRTP 基类 |
| 40 | `TransitionElementsKindImpl` | [`src/objects/elements.cc:1000`](../../../v8/src/objects/elements.cc#L1000) | 元素种类转换：仅换 map 或重建 backing store |
| 41 | `ElementsAccessor::InitializeOncePerProcess` | [`src/objects/elements.cc:6001`](../../../v8/src/objects/elements.cc#L6001) | 256 项表，因为 kind 来自沙箱内 |
| 42 | `kFastElementsKindSequence` | [`src/objects/elements-kind.cc:141`](../../../v8/src/objects/elements-kind.cc#L141) | 转换序（≠ enum 序） |
| 43 | `enum ElementsKind` | [`src/objects/elements-kind.h:93`](../../../v8/src/objects/elements-kind.h#L93) | enum 数值顺序为比较优化而排 |
| 44 | `LoadHandler` | [`src/ic/handler-configuration.h:28`](../../../v8/src/ic/handler-configuration.h#L28) | **具体 handler 类型**：Smi bitfield 版读 handler |
| 45 | `StoreHandler` | [`src/ic/handler-configuration.h:259`](../../../v8/src/ic/handler-configuration.h#L259) | Smi bitfield 版写 handler |
| 46 | `DataHandler` | [`src/objects/data-handler.h:18`](../../../v8/src/objects/data-handler.h#L18) | handler 需要额外指针时的堆对象基类 |
| 47 | `LoadHandler::LoadField` | [`src/ic/handler-configuration-inl.h:66`](../../../v8/src/ic/handler-configuration-inl.h#L66) | 把 FieldIndex 编成 31 bit Smi |
| 48 | `StoreHandler::StoreField` | [`src/ic/handler-configuration-inl.h:279`](../../../v8/src/ic/handler-configuration-inl.h#L279) | 写字段 handler（带 RepresentationBits） |
| 49 | `StoreHandler::StoreTransition` | [`src/ic/handler-configuration.cc:411`](../../../v8/src/ic/handler-configuration.cc#L411) | 首次写新属性时缓存的「加属性」handler |
| 50 | `LoadIC::UpdateCaches` | [`src/ic/ic.cc:1013`](../../../v8/src/ic/ic.cc#L1013) | 读的缓存重算（含 ACCESS_CHECK/NOT_FOUND 分支） |
| 51 | `StoreIC::UpdateCaches` | [`src/ic/ic.cc:2391`](../../../v8/src/ic/ic.cc#L2391) | 写的缓存重算（LookupForWrite 失败即 StoreSlow） |
| 52 | `KeyedStoreIC::Store` | [`src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044) | **本文出口**：键控存最外层，先迁移 deprecated |
| 53 | `KeyedLoadIC::UpdateLoadElement` | [`src/ic/ic.cc:1527`](../../../v8/src/ic/ic.cc#L1527) | 元素读 handler 的 monomorphic→poly 升级 |
| 54 | `KeyedStoreIC::UpdateStoreElement` | [`src/ic/ic.cc:2730`](../../../v8/src/ic/ic.cc#L2730) | 元素写 handler 升级 + store_mode 泛化 |
| 55 | `IC::SetCache` | [`src/ic/ic.cc:952`](../../../v8/src/ic/ic.cc#L952) | 缓存写回总闸：按 InlineCacheState 分派 |
| 56 | `IC::UpdatePolymorphicIC` | [`src/ic/ic.cc:685`](../../../v8/src/ic/ic.cc#L685) | 多态判据：valid maps ≥ max_valid_polymorphic_map_count |
| 57 | `IC::UpdateMegamorphicCache` | [`src/ic/ic.cc:1097`](../../../v8/src/ic/ic.cc#L1097) | 超态时改写 StubCache |
| 58 | `InlineCacheState` | [`src/common/globals.h:1968`](../../../v8/src/common/globals.h#L1968) | 含 docs 未提的 HOMOMORPHIC |
| 59 | `StubCache::Set` | [`src/ic/stub-cache.cc:86`](../../../v8/src/ic/stub-cache.cc#L86) | primary 条目降级到 secondary |
| 60 | `AccessorAssembler::StoreIC` | [`src/ic/accessor-assembler.cc:4155`](../../../v8/src/ic/accessor-assembler.cc#L4155) | StoreIC builtin 主体（hot 路径所在） |
| 61 | `AccessorAssembler::HandleStoreICHandlerCase` | [`src/ic/accessor-assembler.cc:1471`](../../../v8/src/ic/accessor-assembler.cc#L1471) | handler 分派：Smi / 堆 handler / Code |
| 62 | `AccessorAssembler::TryMonomorphicCase` | [`src/ic/accessor-assembler.cc:70`](../../../v8/src/ic/accessor-assembler.cc#L70) | 弱 Map 比对（快路径第一步） |
| 63 | `AccessorAssembler::TryProbeStubCache` | [`src/ic/accessor-assembler.cc:3291`](../../../v8/src/ic/accessor-assembler.cc#L3291) | 超态下探 primary/secondary 表 |
| 64 | `FeedbackVector` | [`src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306) | 反馈向量本体（与 FLOW-05 的交接点） |
| 65 | `FeedbackNexus::ConfigureMonomorphic` | [`src/objects/feedback-vector.cc:1161`](../../../v8/src/objects/feedback-vector.cc#L1161) | **缓存写回点 #1** |
| 66 | `FeedbackNexus::ConfigurePolymorphic` | [`src/objects/feedback-vector.cc:1179`](../../../v8/src/objects/feedback-vector.cc#L1179) | 两趟写入：非 deprecated 先、deprecated 后 |
| 67 | `FeedbackNexus::ConfigureMegamorphic` | [`src/objects/feedback-vector.cc:687`](../../../v8/src/objects/feedback-vector.cc#L687) | 写 sentinel + IcCheckType |
| 68 | `IC::OnFeedbackChanged` | [`src/ic/ic.cc:343`](../../../v8/src/ic/ic.cc#L343) | **缓存写回点 #3**：通知分层器 |
| 69 | `TieringManager::NotifyICChanged` | [`src/execution/tiering-manager.cc:514`](../../../v8/src/execution/tiering-manager.cc#L514) | 反馈变化即刻评估是否优化 |
| 70 | `max_valid_polymorphic_map_count` | [`src/flags/flag-definitions.h:3295`](../../../v8/src/flags/flag-definitions.h#L3295) | 多态上限 flag，默认 4 |
| 71 | `Runtime_LoadIC_Miss` | [`src/ic/ic.cc:3245`](../../../v8/src/ic/ic.cc#L3245) | 读未命中的运行时入口（按 slot kind 分派） |
| 72 | `Runtime_StoreIC_Miss` | [`src/ic/ic.cc:3484`](../../../v8/src/ic/ic.cc#L3484) | 写未命中的运行时入口 |
| 73 | `GetNamedProperty` | [`src/interpreter/interpreter-generator.cc:610`](../../../v8/src/interpreter/interpreter-generator.cc#L610) | 读字节码 handler，内联调用 LoadIC |
| 74 | `SetNamedProperty` | [`src/interpreter/interpreter-generator.cc:733`](../../../v8/src/interpreter/interpreter-generator.cc#L733) | 写字节码 handler，内联调用 StoreIC |
| 75 | `FieldIndex` | [`src/objects/field-index.h:22`](../../../v8/src/objects/field-index.h#L22) | 描述符 → 存储偏移的换算 |

## 5. 多实现说明（V8 特有）

同一件事在 V8 里几乎都有多份实现。本文的覆盖边界如下：

1. **IC 的「命中路径」有两份 CSA 实现，本文都覆盖但侧重不同**：
   [`AccessorAssembler::LoadIC @ src/ic/accessor-assembler.cc:3402`](../../../v8/src/ic/accessor-assembler.cc#L3402)（供非字节码调用者）与
   [`AccessorAssembler::LoadIC_BytecodeHandler @ src/ic/accessor-assembler.cc:3328`](../../../v8/src/ic/accessor-assembler.cc#L3328)
   （供 Ignition）。两者源码注释里都写着 "Must be kept in sync with ..."，即**必须手工保持同步**——
   这也解释了为什么同一段逻辑在文件里出现两遍。Sparkplug 还引入第三份：baseline 专用的
   `Generate_LoadICFieldBaseline` 系列（[`src/builtins/builtins-ic-gen.cc:46`](../../../v8/src/builtins/builtins-ic-gen.cc#L46) 附近），
   本文只标了位置，未展开其 patch 机制。
2. **handler 的两种物理形态**：31 bit `Smi`（[`LoadHandler::LoadField @ src/ic/handler-configuration-inl.h:66`](../../../v8/src/ic/handler-configuration-inl.h#L66)）
   与堆 `DataHandler`（[`DataHandler @ src/objects/data-handler.h:18`](../../../v8/src/objects/data-handler.h#L18)）。本文两条都覆盖。
   第三种「handler 直接是 `Code`」只在元素存取与慢路径出现，本文只提到、不展开其 stub 实现
   （`src/ic/keyed-store-generic.cc` 属 FLOW-06 的边界）。
3. **元素的实现是「一种 ElementsKind 一个 accessor 类」**：[`ELEMENTS_LIST @ src/objects/elements.cc:116`](../../../v8/src/objects/elements.cc#L116)
   列出全部（含 typed array 的每一种 element type、sloppy arguments、string wrapper）。
   本文只详述 fast/double/dictionary 三条以及它们之间的转换，**不覆盖** typed array 与
   sloppy arguments 的具体 accessor（前者属 FLOW-10 的 typed array 语义，后者属 FLOW-04 的
   arguments 对象）。
4. **属性存储有快/字典两套**：快路径走 `DescriptorArray` + in-object 槽 / `PropertyArray`；
   字典路径走 `SwissNameDictionary`（`V8_ENABLE_SWISS_NAME_DICTIONARY_BOOL` 打开时）或
   `NameDictionary`，`JSGlobalObject` 一律走 `GlobalDictionary` + `PropertyCell`。本文覆盖切换点
   （`Map::Normalize`、`JSObject::NormalizeProperties`）与读写的分派
   （`LookupIterator::WriteDataValue` 的三分支），**不展开** SwissNameDictionary 的 SIMD 探测细节
   （见 `docs/objects/fields-and-elements.md`，且那是对象层而非 IC 层）。
5. **JS 执行有多层，本文只到「反馈被写」为止**：Ignition / Sparkplug / Maglev / TurboFan / Turboshaft
   谁在什么阈值上消费 IC 反馈，属 FLOW-05。本文只给出交接点
   （[`IC::OnFeedbackChanged @ src/ic/ic.cc:343`](../../../v8/src/ic/ic.cc#L343) → [`TieringManager::NotifyICChanged @ src/execution/tiering-manager.cc:514`](../../../v8/src/execution/tiering-manager.cc#L514)
   → [`FeedbackVector @ src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306)）。
6. **架构**：本文所有结论都是架构无关的，只有一处 x64 相关需注意 ——
   `LoadHandler` 的 `StorageOffsetInWordsBits` 编码的是「以 `kTaggedSize` 为单位的字数偏移」，
   而 `kTaggedSize` 本身随配置变化（指针压缩下 x64 为 4 字节、未压缩为 8 字节），
   因此**同一个编码值在不同构建里指向不同的字节偏移**。arm64 同理，其余平台不展开。

## 6. 与其他流程的衔接

- **H-OBJECTS-TO-GC（出 → FLOW-09）**：[`Map::CopyWithField @ src/objects/map.cc:572`](../../../v8/src/objects/map.cc#L572)
  造新 `Map`、以及 [`Map::CopyReplaceDescriptors @ src/objects/map.cc:1680`](../../../v8/src/objects/map.cc#L1680) 造新
  `DescriptorArray`，最终都要落到 [`Heap::AllocateRaw @ src/heap/heap-inl.h:215`](../../../v8/src/heap/heap-inl.h#L215)。
  对象模型只关心「要一个多大、什么 instance type 的对象」，不关心它落在 new space 还是 old space。
- **H-OBJECTS-TO-SANDBOX（出 → FLOW-08）**：[`JSObject::elements @ src/objects/js-objects-inl.h:49`](../../../v8/src/objects/js-objects-inl.h#L49)
  读到的 `elements_` 在开启沙箱后是受约束的间接引用；而 `ElementsAccessor` 那张 256 项表
  （[`ElementsAccessor::InitializeOncePerProcess @ src/objects/elements.cc:6001`](../../../v8/src/objects/elements.cc#L6001)）能被安全下标，
  前提是 [`Sandbox::InitializeConstants @ src/sandbox/sandbox.cc:608`](../../../v8/src/sandbox/sandbox.cc#L608) 已建好常量。
  本文不展开指针压缩/沙箱间接层。
- **H-OBJECTS-TO-SUBSTRATES（出 → FLOW-10）**：[`Object::SetProperty @ src/objects/objects.cc:2389`](../../../v8/src/objects/objects.cc#L2389)
  这一层只处理「属性语义」，属性值是内建对象时（例如 [`JSRegExp::New @ src/objects/js-regexp.cc:156`](../../../v8/src/objects/js-regexp.cc#L156)）
  实际构造归 FLOW-10。对象模型提供的是 `Map` + 字段槽，不管该对象的内部算法。
- **H-IC-TO-TIERING（出 → FLOW-05）**：[`IC::OnFeedbackChanged @ src/ic/ic.cc:343`](../../../v8/src/ic/ic.cc#L343)
  是对象模型把「缓存变了」这件事交出去的唯一出口，落点是
  [`FeedbackVector @ src/objects/feedback-vector.h:306`](../../../v8/src/objects/feedback-vector.h#L306)。FLOW-05 从这里读
  `FeedbackNexus::ic_state` / `GetFirstMap` 决定 Maglev / TurboFan 怎么建图。

## 7. open_questions

1. `docs/runtime/hidden-classes-and-ics.md` 画的 IC 状态格是 4 态
   （UNINITIALIZED→MONOMORPHIC→POLYMORPHIC→MEGAMORPHIC），但 [`InlineCacheState @ src/common/globals.h:1968`](../../../v8/src/common/globals.h#L1968)
   实测有 8 个枚举值，多出 `NO_FEEDBACK`、`RECOMPUTE_HANDLER`、`HOMOMORPHIC`、`GENERIC`。
   其中 `HOMOMORPHIC`（[`IC::UpdateHomomorphicIC @ src/ic/ic.cc:581`](../../../v8/src/ic/ic.cc#L581)）的判定细节本文未展开。
   可静态确认的一点：`homomorphic_ic` 声明在 `FOREACH_SHIPPED_FEATURE_FLAG` 的 `INTERNAL_FEATURE` 位
   （[`src/flags/feature-flags.h:240`](../../../v8/src/flags/feature-flags.h#L240)），由 `DECL_SHIPPED_INTERNAL_FLAG` 展开成默认 `true`
   （[`src/flags/flag-definitions.h:2016`](../../../v8/src/flags/flag-definitions.h#L2016)），所以它是**默认开启**的，不是实验开关。
   但「同一 handler 的多态 IC 何时进入该态」需要运行 `--trace-ic` 才能观察，本文未展开。
2. [`KeyedStoreIC::Store @ src/ic/ic.cc:3044`](../../../v8/src/ic/ic.cc#L3044) 里 `IsDefineKeyedOwnIC()` 的分支与 `StoreIC::Store`
   互相复用，源码 TODO(v8:12548) 明确说「refactor DefineKeyedOwnIC as a subclass of StoreIC」，
   说明当前结构是历史遗留。本文按普通赋值讲，define-own / 私有字段的完整语义未逐条覆盖。
3. `MapUpdater` 的完整性级别（`Object.freeze`/`Object.seal`）分支
   （[`ConstructNewMapWithIntegrityLevelTransition @ src/objects/map-updater.cc:1206`](../../../v8/src/objects/map-updater.cc#L1206)）本文只标位置。
4. WasmGC 的 `WasmStruct` map 会复用 `instance_descriptors_` 存 `custom_descriptor`、
   复用 `dependent_code_` 存 `immediate_supertype_map`（见 `src/objects/map.h` 的布局注释），
   因此任何读 `instance_descriptors` 的代码都必须先排除 WasmStruct map。这条特殊路径属 FLOW-11，本文未覆盖。
5. 本树没有 `build/`、`buildtools/`、`out/`，无法运行 d8，因此以下问题**只能靠读代码推断，不能实测**：
   `--fast-properties-soft-limit` 在真实负载下的触发频率、`--max-valid-polymorphic-map-count`
   调到 4 以外的效果、MEGAMORPHIC 之后 `StubCache` 的命中率。
   （`--homomorphic-ic` 的默认值可以静态读出为 `true`，见上条第 1 项，不属运行期未知。）
   本文一律不写性能结论。
6. `ElementsAccessor::InitializeOncePerProcess` 用 256 项数组来吸收攻击者可控的
   `ElementsKind`，但本树未含沙箱测试代码，无法验证「越界 kind 一定落到非 fast accessor」这一性质，
   属 FLOW-08 的验证范围。
