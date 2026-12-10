---
doc_id: FLOW-01
title: 响应式系统：track / trigger / effect 全链路
owner: vue-react
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "reactive/shallowReactive/readonly/shallowReadonly 的创建与四个 WeakMap 缓存"
  - "baseHandlers 与 collectionHandlers 的 Proxy 拦截器语义"
  - "ref/shallowRef/customRef/triggerRef/unref/toRef/toRefs/proxyRefs"
  - "computed 的惰性、脏标记、refreshComputed 与二级通知"
  - "Dep / Link / Subscriber 对象模型，track / trigger / addSub / notify"
  - "effect / ReactiveEffect / stop / onEffectCleanup / shouldTrack / pauseTracking"
  - "batch / startBatch / endBatch 的深度计数语义"
  - "effectScope / EffectScope / onScopeDispose / getCurrentScope"
scope_out:
  - "queueJob / flushJobs / nextTick 等调度器细节 → FLOW-02"
  - "组件实例如何成为 Subscriber、instance.update → FLOW-04/05"
  - "watch / watchEffect 的选项语义 → FLOW-05（本文只说它如何落到 ReactiveEffect）"
  - "编译期静态提升、PatchFlags → FLOW-03"
entry_anchor: "reactive @ packages/reactivity/src/reactive.ts:87"
exit_anchor: "endBatch @ packages/reactivity/src/effect.ts:273"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-REACT-TO-SCHED"
    from: "Dep.notify → Subscriber.notify → ReactiveEffect.trigger → effect.scheduler"
    to: "queueJob(job) 入队（packages/runtime-core/src/scheduler.ts:110）"
open_questions:
  - "EffectScope.pause()/resume() 在 packages/ 下只有 __tests__ 调用，生产路径是否有调用者未查实（effectScope.ts:68 / :87）。"
  - "enableTracking 在 packages/ 内只有 index.ts:55 的再导出，无内部调用者；它与 resetTracking 的配对约定未查实。"
  - "Dep.sc 在 soft 退订时不递减（effect.ts:463）——已由 FLOW-10 实验 E18 实测证实：5 轮订阅/退订后 sc=5 而有效订阅者为 0，故 sc 是历史累计硬订阅数，判断当前订阅者应看 dep.subs 链长。本条已关闭。"
  - "契约第三节称可用 node --experimental-strip-types 直跑本包，实测在 ref.ts:381 的 TS 参数属性处失败，须改用 --experimental-transform-types，见第 5 节。"
---

## 1. 一句话总览

3.5.47 的响应式是一张 **`Dep` ↔ `Link` ↔ `Subscriber` 的三方图**：`Dep` 按 `(target, key)` 存在
`targetMap`（[`packages/reactivity/src/dep.ts:240`](../../../vue/packages/reactivity/src/dep.ts#L240)）里，每个 `Subscriber`（`ReactiveEffect` 或
`ComputedRefImpl`）与每个 `Dep` 之间用唯一的 `Link`（[`packages/reactivity/src/dep.ts:32`](../../../vue/packages/reactivity/src/dep.ts#L32)）连接，
该 `Link` 同时挂在两条双向链表上（订阅者的依赖链、依赖的订阅者链），全局当前订阅者是模块级变量
`activeSub`（[`packages/reactivity/src/effect.ts:39`](../../../vue/packages/reactivity/src/effect.ts#L39)）；写值走 `trigger` → `Dep.notify` → `sub.notify` →
`batch` 入队，最后由 `endBatch`（[`packages/reactivity/src/effect.ts:273`](../../../vue/packages/reactivity/src/effect.ts#L273)）统一唤醒。一句话：**读值沿
`Link.version` 记账，写值沿 `Dep.version` 与 `globalVersion` 传播，中间靠 `batchDepth` 深度计数把一次
写操作压成一次通知。**

## 2. 时序图

```mermaid
flowchart TD
  subgraph READ["读值路径：get 拦截 → track → addSub"]
    A1["ref.value 读取  ref.ts：129"] --> A2["Dep.track  dep.ts：108"]
    A3["reactive 属性读取  baseHandlers.ts：55"] --> A4["track  dep.ts：262"]
    A4 --> A5["targetMap 取 depsMap  dep.ts：264"]
    A5 --> A6["depsMap 无 dep 则新建  dep.ts：268"]
    A6 --> A2
    A2 --> A7{"activeLink 与 activeSub 匹配？  dep.ts：113"}
    A7 -- 不匹配 --> A8["new Link  dep.ts：115"]
    A8 --> A9["挂到 sub 的 nextDep 链尾  dep.ts：118"]
    A9 --> A10["addSub：sc++ 并尾插 subs 链  dep.ts：207"]
    A7 -- 匹配且 version 为 -1 --> A11["复用 Link 只同步 version  dep.ts：127"]
  end

  subgraph WRITE["写值路径：set 拦截 → trigger → notify → batch"]
    B1["set 拦截器  baseHandlers.ts：142"] --> B2["trigger  dep.ts：294"]
    B3["ref.value 赋值  ref.ts：142"] --> B4["Dep.trigger  dep.ts：167"]
    B2 --> B5["startBatch  dep.ts：326"]
    B5 --> B4
    B4 --> B6["version++ 与 globalVersion++  dep.ts：168"]
    B6 --> B7["Dep.notify  dep.ts：173"]
    B7 --> B8["从 subs 链尾向链头遍历  dep.ts：193"]
    B8 --> B9["sub.notify  effect.ts：150"]
    B9 --> B10["batch 入 batchedSub 或 batchedComputed  effect.ts：251"]
    B10 --> B11["endBatch 深度归零后统一 trigger  effect.ts：273"]
    B11 --> B12["ReactiveEffect.trigger 走 scheduler  effect.ts：206"]
    B12 --> B13["queueJob  renderer.ts：1654"]
    B2 --> B14["endBatch  dep.ts：388"]
  end
```

## 3. 分阶段详解

### 3.1 阶段一：创建响应式对象（必答 7）

**做什么**：四个入口 `reactive`/`shallowReactive`/`readonly`/`shallowReadonly` 都收敛到
`createReactiveObject`（[`packages/reactivity/src/reactive.ts:262`](../../../vue/packages/reactivity/src/reactive.ts#L262)），按 target 原始类型选 `baseHandlers`
或 `collectionHandlers`，并做缓存与幂等。

**关键代码**：缓存是 **四** 个 WeakMap 而非任务书说的三个——`reactiveMap`
（[`packages/reactivity/src/reactive.ts:26`](../../../vue/packages/reactivity/src/reactive.ts#L26)）、`shallowReactiveMap`（`:27`）、`readonlyMap`（`:31`）、
`shallowReadonlyMap`（`:32`）。必须分开：同一 raw 对象要能同时存在 readonly 与 reactive 视图，且
shallow 与否决定嵌套值要不要再代理，混在一个 Map 里会互相顶掉。`reactive()` 先短路，入参已是 readonly
则原样返回（`:89`），故 `reactive(readonly(x)) === readonly(x)`（实测成立）。判定顺序：非对象返回
（`:269`）→ 已是 Proxy 且不是「对 reactive 再 readonly」则返回（`:282`）→ `__v_skip` 或不可扩展返回
（`:288`）→ 命中缓存返回（`:292`）→ INVALID 返回（`:297`）→ `new Proxy` 并回填缓存（`:300`、`:304`）。
`Object`/`Array` 走 `COMMON`，`Map`/`Set`/`WeakMap`/`WeakSet` 走 `COLLECTION`，其余 `INVALID`
（`:43`、`:54`）。拦截器是模块级单例：`mutableHandlers`（[`packages/reactivity/src/baseHandlers.ts:251`](../../../vue/packages/reactivity/src/baseHandlers.ts#L251)）、
`readonlyHandlers`（`:254`）、`shallowReactiveHandlers`（`:257`）、`shallowReadonlyHandlers`（`:263`）；
集合侧 `mutableCollectionHandlers`（[`packages/reactivity/src/collectionHandlers.ts:298`](../../../vue/packages/reactivity/src/collectionHandlers.ts#L298)）等四个。

**为什么这样设计**：先查缓存再建 Proxy 摊平创建成本，并让 `reactive(x) === reactive(x)` 成立——这是
模板里同一对象多次传入还能命中同一份依赖的前提。

### 3.2 阶段二：读值收集（必答 1、2、3、9）

**做什么**：`get` 拦截器先取值再 `track`；`track` 找到（或创建）`Dep`，`Dep.track` 找到（或创建）
`Link`，`addSub` 把 `Link` 挂到 dep 订阅者链上。
**完整调用链（必答 1）**，以 `ref.value` 为例：① `RefImpl.get value`（[`ref.ts:129`](../../../vue/packages/reactivity/src/ref.ts#L129)）→
`this.dep.track()`（dev 带 debugInfo `:131`、生产 `:137`）；ref 不经过 `track()` 这层，因为 `Dep` 是
ref 自己的字段（`:118`），无需查 `targetMap`。② `Dep.track`（[`packages/reactivity/src/dep.ts:108`](../../../vue/packages/reactivity/src/dep.ts#L108)），
守卫 `!activeSub || !shouldTrack || activeSub === this.computed` 直接返回（`:109`）。③ `activeLink` 为空或
其 `sub` 不是当前 `activeSub` 时 `new Link(activeSub, this)`（`:115`），挂到订阅者依赖链尾部
（`:118`–`:124`），再 `addSub(link)`（`:126`）。④ 复用上轮 Link 且 `version === -1` 时只同步
`link.version = dep.version`（`:127`–`:129`），不在尾部则挪到尾部，以保持「依赖链顺序 = 本轮访问顺序」
（`:134`–`:150`）。⑤ `addSub`（`:207`）：`link.dep.sc++`（`:208`）；订阅者带 `TRACKING`（`:209`）时先做
computed 首次被订阅的惰性补订阅（`:213`–`:218`），再尾插 `dep.subs`（`:220`–`:230`）。

对象属性是另一条前置链：`BaseReactiveHandler.get`（[`packages/reactivity/src/baseHandlers.ts:55`](../../../vue/packages/reactivity/src/baseHandlers.ts#L55)）
→ 过滤内建 Symbol 与不可追踪键（`:108`）→ `track(target, TrackOpTypes.GET, key)`（`:113`）
→ `track`（[`packages/reactivity/src/dep.ts:262`](../../../vue/packages/reactivity/src/dep.ts#L262)）→ `targetMap.get(target)`（`:264`，缺则 `new Map()`
`:266`）→ `depsMap.get(key)`（`:268`，缺则 `new Dep()` 并回填 `dep.map`/`dep.key` `:270`–`:272`）
→ `dep.track`（`:275` 或 `:281`）。`targetMap` 是 `WeakMap<object, Map<any, Dep>>`（别名 `:238`、声明
`:240`），第三级直接是 `Dep` 而非 `Set<effect>`，注释说用裸 Map 省内存（`:235`–`:237`）。

**`activeSub` 谁设置（必答 2）**：唯一生产者是 `ReactiveEffect.run`
（[`packages/reactivity/src/effect.ts:162`](../../../vue/packages/reactivity/src/effect.ts#L162)）。它在 `try` 前把 `activeSub` 存进局部常量 `prevEffect`
（`:173`）、`shouldTrack` 存进 `prevShouldTrack`（`:174`），再 `activeSub = this`（`:175`）、
`shouldTrack = true`（`:176`）；`finally` 反向还原（`:188`、`:189`），dev 下还断言已正确恢复
（`:181`–`:186`）。嵌套 effect 不出错靠的就是**局部常量 + finally**：外层 `prevEffect` 是它自己的
上层，内层 run 结束把 `activeSub` 还原成外层实例，故内层退出后读值仍记到外层。次要写入点两个：
`refreshComputed` 临时换成 computed 自身（`:410`，还原 `:425`），`cleanupEffect` 跑清理函数时临时
置空（`:575`，还原 `:579`），避免清理函数里的读值被误收集。

**`Link` 解决什么问题（必答 3）**：老做法是 `Dep` 放 `Set<effect>`、effect 放 `Set<dep>`，缺点是依赖
集合变化时只能整体重建或逐个 delete，且**无法知道「本轮求值到底用到哪些依赖」**。新版给每一对
`(dep, sub)` 建一个 `Link`（[`dep.ts:32`](../../../vue/packages/reactivity/src/dep.ts#L32)），它同时是两条双向链表的节点：`nextDep`/`prevDep` 属订阅者的
依赖链（`:44`、`:45`），`nextSub`/`prevSub` 属依赖的订阅者链（`:46`、`:47`），另有 `prevActiveLink`
（`:48`）在嵌套求值时暂存 `dep.activeLink`。`version`（`:39`）是核心：每轮求值前 `prepareDeps`
（[`packages/reactivity/src/effect.ts:312`](../../../vue/packages/reactivity/src/effect.ts#L312)）把旧 Link 的 `version` 置 `-1`（`:317`）并暂存 `dep.activeLink`
（`:319`–`:320`）；求值中每命中一次依赖就把 `Link.version` 同步为当时的 `dep.version`；求值后
`cleanupDeps`（`:324`）从链尾向链头扫，`version === -1` 说明本轮没访问，双向摘除（`:331`–`:336`）并
刷新链头/链尾（`:349`–`:350`）。于是条件分支切换自动退订失效依赖（实测 `depA.sc` 从 1 变 `undefined`）。
`version` 同时是 computed 判脏的依据（`isDirty`，`:353`）。

**ref 塞进 reactive（必答 9）**：`get` 里 `isRef(res)` 命中就取 `res.value`
（[`packages/reactivity/src/baseHandlers.ts:120`](../../../vue/packages/reactivity/src/baseHandlers.ts#L120)、`:122`），但**数组 + 整数下标不 unwrap**（`:122` 的
`targetIsArray && isIntegerKey(key)`）；readonly 且结果是对象时再包 readonly（`:123`）。写值反向：
`set` 里旧值是 ref 而新值不是则写 `oldValue.value`（`:156`、`:166`），自己**不** `trigger`——由 ref
内部 dep 通知，避免双触发。`proxyRefs` 是同一语义的浅层版（[`packages/reactivity/src/ref.ts:277`](../../../vue/packages/reactivity/src/ref.ts#L277)），
`get` 就一句 `unref(Reflect.get(...))`（`:257`），`set` 判断旧值是 ref 则写 `.value`（`:260`–`:262`）。
数组整数下标不 unwrap 既避免 `arr[0]` 的 ref/非 ref 类型抖动，也便于 `toRefs` 对数组按下标建 ref
（[`ref.ts:392`](../../../vue/packages/reactivity/src/ref.ts#L392)）。

**数组的特殊处理（必答 8）**：`get` 在 track 之前就返回 `arrayInstrumentations[key]`
（[`packages/reactivity/src/baseHandlers.ts:91`](../../../vue/packages/reactivity/src/baseHandlers.ts#L91)–`:92`），所以数组方法走的是改写版（总表
[`packages/reactivity/src/arrayInstrumentations.ts:55`](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L55)）。三类改写：① **改长度的变异方法** `push`
（`:179`）、`pop`（`:175`）、`shift`（`:207`）、`unshift`（`:239`）、`splice`（`:220`）全走
`noTracking`（`:410`）——`pauseTracking()`（`:415`）+ `startBatch()`（`:416`）→ 改 raw → `endBatch()`
（`:418`）+ `resetTracking()`（`:419`）。目的是**不把 `length` 收进当前 effect**，否则「effect 里 push
同一数组」会自触发成死循环（源码注释引 #2137，`:408`–`:409`）。② **身份敏感方法** `includes`（`:150`）、
`indexOf`（`:154`）、`lastIndexOf`（`:164`）走 `searchProxy`（`:389`）：track `ARRAY_ITERATE_KEY`
（`:395`）→ 先用原始参数跑（`:397`）→ 结果为 `-1`/`false` 且首参是 proxy 时 `toRaw` 重跑
（`:400`–`:402`），这样 `reactiveArr.includes(rawObj)` 才命中。③ **迭代类** 经 `iterator`（`:249`）或
`apply`/`reduce` 统一先 `shallowReadArray`（`:40`）/`reactiveReadArray`（`:22`），由它们 track
`ARRAY_ITERATE_KEY`（`:25`、`:41`），于任何下标写入都能触发迭代者（`trigger` 侧 [`dep.ts:354`](../../../vue/packages/reactivity/src/dep.ts#L354)–`:356`）；
`reactiveReadArray` 还按当前代理层把元素重包成 reactive/readonly（`:27`–`:33`），避免泄漏 raw 对象。

### 3.3 阶段三：写值触发（必答 4）

**做什么**：`set`/`deleteProperty`/集合方法先改 raw 数据再 `trigger`；`trigger` 把「改哪个 key」翻译成
「通知哪些 dep」，`Dep.trigger` 递增版本后 `notify` 遍历订阅者链。
**关键代码**：对象写 `MutableReactiveHandler.set`（[`packages/reactivity/src/baseHandlers.ts:142`](../../../vue/packages/reactivity/src/baseHandlers.ts#L142)）
先 `toRaw` 旧值/新值（`:153`–`:154`），用 `hadKey` 区分 ADD（`:186`）与 SET（`:188`，仅
`hasChanged` 时）；删除 `deleteProperty`（`:194`）→ DELETE（`:202`）；`has`/`ownKeys` 分别 track
`HAS`（`:210`）与 `ITERATE`（`:216`–`:220`，数组用 `'length'`、对象用 `ITERATE_KEY`）。集合侧
`get`/`has` 同时 track raw key 与 key 本身（[`packages/reactivity/src/collectionHandlers.ts:109`](../../../vue/packages/reactivity/src/collectionHandlers.ts#L109)、
`:111`、`:136`–`:138`），`size`/`forEach`/迭代器 track `ITERATE_KEY`（`:127`、`:149`、`:51`–`:55`），
Map 的 `keys()` 另用 `MAP_KEY_ITERATE_KEY`（`:54`）；写侧 `add`/`set`/`delete`/`clear` 都在改完 raw
之后才 trigger（`:185`、`:207`、`:209`、`:228`、`:243`）。
`trigger`（[`packages/reactivity/src/dep.ts:294`](../../../vue/packages/reactivity/src/dep.ts#L294)）：无 `depsMap` 说明从未收集，只递增 `globalVersion`
就返回（`:303`–`:306`）；`CLEAR` 全量跑（`:328`–`:331`）；`length` 特判只跑 `length`、
`ARRAY_ITERATE_KEY` 与新长度之外的索引（`:336`–`:346`）；普通 key 直接跑（`:349`–`:351`）；数组整数
下标额外跑 `ARRAY_ITERATE_KEY`（`:354`–`:356`）；ADD/DELETE 追加 `ITERATE_KEY`（Map 再加
`MAP_KEY_ITERATE_KEY`，`:360`–`:378`），Map 的 SET 追加 `ITERATE_KEY`（`:379`–`:383`）。整个函数被
`startBatch()`/`endBatch()` 包住（`:326`、`:388`）。`Dep.trigger`（`:167`）：`version++`（`:168`）、
`globalVersion++`（`:169`）、`notify()`（`:170`）。`Dep.notify`（`:173`）：`startBatch()`（`:174`），
dev 下先按正序回调 `onTrigger`（`:180`–`:191`），然后**从链尾向链头**遍历 `this.subs`（`:193`）调
`link.sub.notify()`（`:194`），`finally` 里 `endBatch()`（`:202`）。逆序遍历与 `addSub` 的尾插配合，
使通知顺序与订阅顺序一致（dev 的 `subsHead` 正序扫就是为了还原这个顺序）。

**为什么 `notify()` 返回 `true` 时要多调一次 `(link.sub as ComputedRefImpl).dep.notify()`（必答 4）**：
`ComputedRefImpl.notify`（[`packages/reactivity/src/computed.ts:117`](../../../vue/packages/reactivity/src/computed.ts#L117)）只做两件事——给自己打 `DIRTY`
（`:118`）和把自己塞进 `batchedComputed`（`:124`），然后 `return true`（`:125`）。它**没有**能力通知
「订阅了它自己的那些 effect」，那必须走它自己的 `dep`。返回值 `true` 就是「我是 computed，请调用方把
通知继续往下游传」的信号，调用方在 `Dep.notify` 循环里顺势调
`(link.sub as ComputedRefImpl).dep.notify()`（[`packages/reactivity/src/dep.ts:198`](../../../vue/packages/reactivity/src/dep.ts#L198)）。注释写明是为了
**减少调用栈深度**（`:195`–`:197`）：若让 computed 在自己 `notify` 里递归调 `dep.notify`，
`a → c1 → c2 → effect` 会嵌套多层栈；`activeSub !== this` 守卫（[`computed.ts:122`](../../../vue/packages/reactivity/src/computed.ts#L122)）避免自我递归通知。

### 3.4 阶段四：批处理与去重（必答 5）

**做什么**：`batch` 不是「延迟执行」，而是「**入队 + 打 NOTIFIED 标记**」；真正执行由 `endBatch` 在
深度归零时统一发起。
**关键代码**：三个模块级状态 `batchDepth`（[`packages/reactivity/src/effect.ts:247`](../../../vue/packages/reactivity/src/effect.ts#L247)）、`batchedSub`
（`:248`）、`batchedComputed`（`:249`）。`batch(sub, isComputed = false)`（`:251`）先
`sub.flags |= NOTIFIED`（`:252`），`isComputed` 时压入 `batchedComputed` 链（`:253`–`:257`），否则压入
`batchedSub` 链（`:258`–`:259`）。两个队列都拿 `sub.next` 当链表指针（`Subscriber.next`，`:76`），所以
一个 Subscriber 在同一批次里天然只入队一次——`NOTIFIED` 就是去重闸门，`ReactiveEffect.notify` 正靠它
（`:157`–`:159`）。`startBatch`（`:265`）只有一句 `batchDepth++`。`endBatch`（`:273`）：
`if (--batchDepth > 0) return`（`:274`）；归零后**先清 `batchedComputed`**（`:278`–`:287`），只抹
`NOTIFIED`、**不调 `trigger`**；再处理 `batchedSub`（`:290`–`:307`），逐个清 `NOTIFIED`（`:296`），仅当
还带 `ACTIVE`（`:297`）才 `(e as ReactiveEffect).trigger()`（`:300`），单个 effect 抛错先吞下
（`:301`–`:303`），全部跑完再统一抛（`:309`）。嵌套上，一次 `arr.push()` 内部是 `startBatch`
（[`arrayInstrumentations.ts:416`](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L416)）+ `endBatch`（`:418`），`trigger` 自身又包一层（[`dep.ts:326`](../../../vue/packages/reactivity/src/dep.ts#L326)/`:388`），
`Dep.notify` 再包一层（[`dep.ts:174`](../../../vue/packages/reactivity/src/dep.ts#L174)/`:202`）——三层叠加只在最外层 `endBatch` 真正 flush 一次。

**为什么 computed 要特殊处理（`isComputed`，必答 5）**：普通 Subscriber 被通知后要「跑」，computed
被通知后只需「脏」。混在一个队列会让本不需重算的 computed 被拉起来算一遍；分两个队列且对 computed
只清标记不 `trigger`，正好把「推通知」与「拉求值」解耦。实测 `startBatch(); s2.n = 1; 2; 3; endBatch()`
期间 effect 只看到旧值 `0`，`endBatch` 后只跑一次并看到 `3`。

### 3.5 阶段五：computed 二级链路（必答 6）

**做什么**：`ComputedRefImpl` 同时是 Subscriber（跟踪依赖源）与 dep 的 owner（向订阅者暴露版本）。
**关键代码**：字段 `_value`（[`packages/reactivity/src/computed.ts:51`](../../../vue/packages/reactivity/src/computed.ts#L51)）、`dep = new Dep(this)`（`:55`，
把自身回传给 Dep，于是 `dep.computed` 有值、`Dep.track` 的 `activeSub === this.computed` 守卫
（[`dep.ts:109`](../../../vue/packages/reactivity/src/dep.ts#L109)）才成立）、`deps`/`depsTail`（`:70`、`:74`）、`flags = DIRTY`（`:78`）、
`globalVersion = globalVersion - 1`（`:82`，故意落后一拍以便首次必算）、`isSSR`（`:86`）。读
`get value`（`:131`）先 `dep.track()`（`:132`–`:138`）收集「谁在看我」，再 `refreshComputed(this)`
（`:139`），最后把 `link.version` 对齐到 `this.dep.version`（`:141`–`:143`）——这一步关键：求值会改
`dep.version`，必须刷新刚建立的 Link 版本，否则本轮会误判为脏。

`refreshComputed`（[`packages/reactivity/src/effect.ts:376`](../../../vue/packages/reactivity/src/effect.ts#L376)）的短路顺序：① `TRACKING && !DIRTY` 直接
返回（`:377`–`:382`）；② `globalVersion === globalVersion` 返回（`:387`–`:389`），这是「一个 computed
被读一万次只算一次」的快路径；③ SSR 或 `EVALUATED` 且（无依赖或 `!isDirty`）返回（`:398`–`:404`）；
④ 真正求值：置 `RUNNING`（`:405`）、换 `activeSub`（`:408`–`:411`）、`prepareDeps`（`:414`）、
`computed.fn(computed._value)`（`:415`），**只有值变了才**写 `_value` 并 `dep.version++`（`:416`–`:420`）；
异常也 `dep.version++` 后重抛（`:421`–`:423`）；`finally` 还原 `activeSub`/`shouldTrack` 并
`cleanupDeps`（`:424`–`:429`）。脏判定 `isDirty`（`:353`）逐条比较 `link.dep.version` 与 `link.version`
（`:356`）；若该 dep 属于某 computed 则先 `refreshComputed` 递归下去（`:357`–`:359`）——这就是 computed
链（`c2 → c1 → 源`）能正确传递的机制。订阅者归零后的回收：`removeSub` 在「dep 订阅者链空了且它属于
computed」时清 `TRACKING` 并对其依赖做 soft 退订（`:451`–`:460`），让 computed 及其值可被 GC；下次有
订阅者时 `addSub` 再把 `TRACKING | DIRTY` 打开并补订阅（[`packages/reactivity/src/dep.ts:213`](../../../vue/packages/reactivity/src/dep.ts#L213)–`:218`）。

**为什么两者都要当（必答 6）**：只当 Subscriber 就无法告诉下游「我变了」（需要 `dep.version`）；只当
dep owner 就无法知道自己「脏了」（需要 deps 链 + `NOTIFIED`/`DIRTY`）。实测未被订阅的 computed 改源后
getter 不重跑、再读时才重算；被 effect 订阅时改源后 effect 立即拿到新值。

### 3.6 阶段六：effect / stop / scope（必答 10）

**做什么**：`effect()` 建 `ReactiveEffect` 并立刻跑一次；`stop` 摘链；`EffectScope` 管批量生命周期。
**关键代码**：`ReactiveEffect`（[`packages/reactivity/src/effect.ts:87`](../../../vue/packages/reactivity/src/effect.ts#L87)）实现 `Subscriber`（`:58`），构造
函数里就把自己登记到当前活跃 scope（`:117`–`:119`）；若 scope 已 stop 则不登记并清 `ACTIVE`（`:128`），
避免「没人管却一直订阅」的孤儿 effect。`effect()`（`:484`）：传入 runner 就取回原 `fn`（`:488`–`:490`）、
`extend` 选项（`:493`–`:495`）、首次 `e.run()`（`:497`，失败则 `e.stop()` 后重抛 `:498`–`:500`），返回
绑定后的 runner 并挂 `.effect`（`:502`–`:503`）。`run()`（`:162`）：非 `ACTIVE` 时直接 `this.fn()` 不收集
（`:165`–`:168`）；`cleanupEffect`（`:171`）→ `prepareDeps`（`:172`）→ 换 `activeSub`（`:173`–`:176`）→
执行 → `finally` 里 `cleanupDeps`（`:187`）并还原（`:188`–`:190`）。`trigger()`（`:206`）：`PAUSED` 先进
`pausedQueueEffects`（`:207`–`:208`），有 `scheduler` 走 scheduler（`:209`–`:210`），否则 `runIfDirty`
（`:212`）→ 只在 `isDirty` 时 `run`（`:219`–`:222`）。`stop`（`:194`）：遍历 `this.deps` 逐个 `removeSub`
（`:196`–`:198`）、清空链头尾（`:199`）、跑 cleanup（`:200`）与 `onStop`（`:201`）、清 `ACTIVE`（`:202`）；
对外入口 `stop(runner)`（`:512`）只是 `runner.effect.stop()`。

`EffectScope`（[`packages/reactivity/src/effectScope.ts:6`](../../../vue/packages/reactivity/src/effectScope.ts#L6)）：`effects`（`:18`）、`cleanups`（`:22`）、
`parent`（`:31`）、`scopes`（`:36`）、`index`（`:42`，为 O(1) 摘除服务）；构造时挂到活跃父 scope
（`:48`–`:54`）。`run`（`:106`）就是把 `activeEffectScope` 换成自己再 `fn()`、`finally` 还原
（`:108`–`:114`），于是期间创建的 effect 都进了 `this.effects`。`stop`（`:162`）依次：置
`_active = false`（`:164`）→ 逐个 `effects[i].stop()`（`:166`–`:168`）→ 跑 `cleanups`（`:171`–`:173`）
→ 递归 `scopes[i].stop(true)`（`:176`–`:181`）→ 从父 `scopes` 数组 O(1) 摘除（`:185`–`:192`）。
`onScopeDispose`（`:227`）push 到 `cleanups`（`:230`），若 scope 已停则**立即执行**（`:234`），这是
异步 setup 恢复后的兜底；`getCurrentScope`（`:216`）直接返回 `activeEffectScope`（`:4`）。

**为什么这样设计（必答 10）**：`EffectScope` 把「组件的所有副作用」变成可整体停止的集合，免去手写
`stopHandle` 数组；`stop` 里递归 + O(1) 摘除让组件树深、scope 多时退出成本可控。实测 `scope.run()`
内的 effect 进 `scope.effects`、`onScopeDispose` 进 `cleanups`，`scope.stop()` 后 `active=false`、
两数组清零、改源不再触发，父 scope stop 后子 scope 的 `active` 也变 `false`。

## 4. 关键数据结构 / 对象模型

```
targetMap : WeakMap<object, Map<any, Dep>>   dep.ts:240
  └─ depsMap : Map<any, Dep>                 dep.ts:238

Dep   dep.ts:67
  version    : number    每次 trigger 递增            dep.ts:68
  activeLink : Link?     当前求值帧的 Link            dep.ts:72
  subs       : Link?     订阅者链【尾】               dep.ts:77
  subsHead   : Link?     订阅者链【头】,DEV 回调用     dep.ts:83
  map / key  反查 depsMap、删空时用                   dep.ts:88 / :89
  sc         : number    历史累计硬订阅数（只增不减；soft 退订不递减，见 FLOW-10 E18）  dep.ts:94
  computed   : ComputedRefImpl?  本 dep 属于某 computed  dep.ts:102

Link（一对 (dep, sub) 一个节点，同属两条双向链表）   dep.ts:32
  sub / dep                                   dep.ts:51 / :52
  version : number  本轮是否被访问（-1 = 未访问）  dep.ts:39
  nextDep / prevDep → 订阅者的依赖链             dep.ts:44 / :45
  nextSub / prevSub → 依赖的订阅者链             dep.ts:46 / :47
  prevActiveLink    → 嵌套求值时暂存 activeLink   dep.ts:48

Subscriber（接口）                             effect.ts:58
  deps / depsTail (Link)                      effect.ts:63 / :68
  flags (EffectFlags)                         effect.ts:72
  next  (批处理队列指针)                       effect.ts:76
  notify(): true|void  true = 我是 computed,帮我继续下发  effect.ts:82
```

`EffectFlags` 位掩码（[`packages/reactivity/src/effect.ts:41`](../../../vue/packages/reactivity/src/effect.ts#L41)）：`ACTIVE`（`:45`）、`RUNNING`
（`:46`）、`TRACKING`（`:47`）、`NOTIFIED`（`:48`）、`DIRTY`（`:49`）、`ALLOW_RECURSE`（`:50`）、
`PAUSED`（`:51`）、`EVALUATED`（`:52`）。这些位是整条链路的状态机：`NOTIFIED` 管去重、`DIRTY` 管惰性、
`TRACKING` 管「要不要真挂到 dep 订阅者链上」（`addSub` 的 [`dep.ts:209`](../../../vue/packages/reactivity/src/dep.ts#L209)）、`EVALUATED` 管 computed
「算过且没变」。`TrackOpTypes`（[`constants.ts:4`](../../../vue/packages/reactivity/src/constants.ts#L4)）与 `TriggerOpTypes`（`:10`）用字符串而非数字以便调试
（[`packages/reactivity/src/constants.ts:1`](../../../vue/packages/reactivity/src/constants.ts#L1)–`:2`）。

| 对象 | 谁创建 | 谁销毁 |
| --- | --- | --- |
| `Dep` | `track` 里懒建（[`dep.ts:270`](../../../vue/packages/reactivity/src/dep.ts#L270)） | 订阅者归零时 `dep.map.delete`（`dep.ts:468`） |
| `Link` | `Dep.track`（[`dep.ts:115`](../../../vue/packages/reactivity/src/dep.ts#L115)） | `cleanupDeps`/`removeSub`+`removeDep`（[`effect.ts:334`](../../../vue/packages/reactivity/src/effect.ts#L334)、`:336`） |
| `ReactiveEffect` | `effect()`（[`effect.ts:492`](../../../vue/packages/reactivity/src/effect.ts#L492)） | `stop()`（[`effect.ts:194`](../../../vue/packages/reactivity/src/effect.ts#L194)） |
| `ComputedRefImpl` | `computed()`（[`computed.ts:213`](../../../vue/packages/reactivity/src/computed.ts#L213)） | GC；退订走 `removeSub` 的 soft 分支（[`effect.ts:451`](../../../vue/packages/reactivity/src/effect.ts#L451)） |

## 5. 排查手段

本树**没有 `node_modules`**，但 `packages/reactivity` 与 `packages/shared` 是零外部依赖的纯 TS，
可用 node 直接跑源码。**实测有一个坑**：契约第三节写的 `--experimental-strip-types` 会在
[`packages/reactivity/src/ref.ts:381`](../../../vue/packages/reactivity/src/ref.ts#L381) 的 TypeScript 参数属性（`private readonly _object: T,`）处报
`ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`，**必须**改用 `--experimental-transform-types`。

**准备（只需一次）**：`/tmp/vue-probe/hooks.mjs` 写一个 resolve hook，把 `@vue/*` 映射到
`packages/*/src/index.ts` 并把无扩展名相对导入补成 `.ts`（约 20 行）；再注册它并设全局开关：

```js
// /tmp/vue-probe/register.mjs
import { register } from 'node:module'
register('./hooks.mjs', import.meta.url)
globalThis.__DEV__ = true
globalThis.__TEST__ = false
globalThis.__SSR__ = false
```

**片段：批处理只通知一次 + 嵌套 effect 的 activeSub 恢复 + computed 惰性**（`probe2.mjs`、`probe5.mjs`）

```js
const { reactive, effect } = await import('@vue/reactivity')
const { startBatch, endBatch } = await import(
  '/home/edwin/SourceCode/vue/packages/reactivity/src/effect.ts'
)
const s2 = reactive({ n: 0 })
const hits = []
effect(() => hits.push(s2.n))
startBatch(); s2.n = 1; s2.n = 2; s2.n = 3
console.log('inside batch hits =', JSON.stringify(hits))
endBatch()
console.log('after endBatch hits =', JSON.stringify(hits))
```

真实输出（`node --experimental-transform-types --import ./register.mjs probe2.mjs`）：

```
depA.sc = 2 depA.version = 0 | depA links = 2 | depB links = 1
seen = [ 10 ] getterRuns = 1 | seen after a++ = [ 10, 20 ] getterRuns = 2
c.dep.version = 2 c.globalVersion = 1
after inner.y++ -> ["inner y=2"]
after outer.x++  -> ["outer x=2","inner y=2"]
inside batch hits = [0]
after endBatch hits = [0,3]
```

这段验证三件事：① `depA` 上 2 个订阅者、`depB` 上 1 个，说明 Link 按 (dep, sub) 成对建；② 嵌套
effect 里 `inner.y++` 只重跑内层、`outer.x++` 才外层重跑并连带重建内层（`activeSub` 还原正确）；
③ 批处理期间看不到中间值 `1`/`2`，`endBatch` 后只跑一次且看到 `3`。同一套探针还跑出：computed 惰性
（`改源后未读 lazyRuns = 0 | 读一次 = 3`）、`数组整数索引不 unwrap`、`切到 b 后 depA.sc = undefined`
（`cleanupDeps` 真删掉整条 dep，`dep.ts:468`）、`push 后 iterRuns = 2`（`ARRAY_ITERATE_KEY` 被
`shallowReadArray` 收集，[`dep.ts:248`](../../../vue/packages/reactivity/src/dep.ts#L248)）。

**断点建议**：看「谁收集了我」→ [`dep.ts:115`](../../../vue/packages/reactivity/src/dep.ts#L115) 看 `activeSub` 构造栈；看「为什么没触发」→ [`dep.ts:303`](../../../vue/packages/reactivity/src/dep.ts#L303)
（命中 = 该 target 从未被 track）或 [`dep.ts:310`](../../../vue/packages/reactivity/src/dep.ts#L310) 命中但 `dep` 为 `undefined`（key 对不上，常见于数组
下标字符串/数字混用）；看「为什么多跑一次」→ [`effect.ts:296`](../../../vue/packages/reactivity/src/effect.ts#L296) 看本轮 `batchedSub` 链节点数；看
「computed 为什么重算」→ [`effect.ts:387`](../../../vue/packages/reactivity/src/effect.ts#L387) 未命中而 `:416` 命中（`globalVersion` 变了但值没变）。

## 6. 与其他流程的衔接

### H-REACT-TO-SCHED（out → FLOW-02）

本流程的出口是「effect 被通知到，但它不自己跑，而是交给 scheduler」，完整七跳：
`Dep.trigger` 递增版本（[`packages/reactivity/src/dep.ts:168`](../../../vue/packages/reactivity/src/dep.ts#L168)–`:169`）→ `notify`（`:170`）→
`Dep.notify` 从链尾遍历订阅者链（`:193`）调 `sub.notify()`（`:194`）→ `ReactiveEffect.notify`
（[`packages/reactivity/src/effect.ts:150`](../../../vue/packages/reactivity/src/effect.ts#L150)）在 `RUNNING && !ALLOW_RECURSE` 时直接返回
（`:151`–`:156`，防自触发死循环），否则 `batch(this)`（`:158`）→ `endBatch` 深度归零时调
`ReactiveEffect.trigger`（`:300`）→ `trigger` 见 `this.scheduler` 存在就调它（`:209`–`:210`）→
组件 scheduler 是 `() => queueJob(job)`（[`packages/runtime-core/src/renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)），其中
`job = effect.runIfDirty.bind(effect)`（`:1651`），`queueJob` 在
[`packages/runtime-core/src/scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110)。

**给 FLOW-02 的接口约定**：入队的是 `runIfDirty` 而不是 `run`（[`renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651)），所以 `flushJobs`
执行 job 时会再走一次 `isDirty`（[`packages/reactivity/src/effect.ts:353`](../../../vue/packages/reactivity/src/effect.ts#L353)）——同一组件在一轮里被标脏
多次、或多轮排队后已不脏，都不会白跑一次渲染。**`isDirty` 是队列去重之外的第二道防线**，FLOW-02
讲「job 去重」时不要把它当成唯一保证。

### 其他方向的边界（本文只声明，不展开）

- **FLOW-05（组件生命周期）**：组件渲染 effect 创建在 [`renderer.ts:1647`](../../../vue/packages/runtime-core/src/renderer.ts#L1647)，用 `instance.scope.on()`/`off()`
  （`:1646`、`:1648`）挂进组件 `EffectScope`；卸载时 `scope.stop()`（[`effectScope.ts:162`](../../../vue/packages/reactivity/src/effectScope.ts#L162)）连带停掉渲染
  effect 与所有 `watch`。`watch` 自己也是 `new ReactiveEffect(getter)`（[`watch.ts:308`](../../../vue/packages/reactivity/src/watch.ts#L308)）再接
  `effect.scheduler`（`:310`），选项语义归 FLOW-05。
- **FLOW-04（渲染器）**：`ReactiveEffect` 只负责「脏了叫我」，真正 patch 由 FLOW-04 在 `componentUpdateFn`
  里做。**FLOW-03（编译期）** 的 `PatchFlags`/静态提升属编译产物，与响应式无直接耦合。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `activeSub` | [packages/reactivity/src/effect.ts:39](../../../vue/packages/reactivity/src/effect.ts#L39) | 全局当前订阅者，取代旧版的当前 effect 静态字段 |
| `EffectFlags` | [packages/reactivity/src/effect.ts:41](../../../vue/packages/reactivity/src/effect.ts#L41) | ACTIVE/RUNNING/TRACKING/NOTIFIED/DIRTY 等位掩码 |
| `Subscriber` | [packages/reactivity/src/effect.ts:58](../../../vue/packages/reactivity/src/effect.ts#L58) | 订阅者接口：deps/depsTail/flags/next/notify |
| `ReactiveEffect` | [packages/reactivity/src/effect.ts:87](../../../vue/packages/reactivity/src/effect.ts#L87) | 副作用载体，实现 Subscriber |
| `ReactiveEffect.notify` | [packages/reactivity/src/effect.ts:150](../../../vue/packages/reactivity/src/effect.ts#L150) | NOTIFIED 去重后进 batch 队列 |
| `ReactiveEffect.run` | [packages/reactivity/src/effect.ts:162](../../../vue/packages/reactivity/src/effect.ts#L162) | 保存/恢复 activeSub 与 shouldTrack，跑 fn |
| `ReactiveEffect.stop` | [packages/reactivity/src/effect.ts:194](../../../vue/packages/reactivity/src/effect.ts#L194) | 逐条 removeSub 摘链并跑 onStop |
| `ReactiveEffect.trigger` | [packages/reactivity/src/effect.ts:206](../../../vue/packages/reactivity/src/effect.ts#L206) | PAUSED/scheduler/runIfDirty 三路分发 |
| `batch` | [packages/reactivity/src/effect.ts:251](../../../vue/packages/reactivity/src/effect.ts#L251) | 打 NOTIFIED 并压入 batchedSub 或 batchedComputed |
| `startBatch` | [packages/reactivity/src/effect.ts:265](../../../vue/packages/reactivity/src/effect.ts#L265) | batchDepth 自增 |
| `endBatch` | [packages/reactivity/src/effect.ts:273](../../../vue/packages/reactivity/src/effect.ts#L273) | 深度归零时清 computed 标记并统一 trigger |
| `prepareDeps` | [packages/reactivity/src/effect.ts:312](../../../vue/packages/reactivity/src/effect.ts#L312) | 求值前把旧 Link 的 version 置 -1 |
| `cleanupDeps` | [packages/reactivity/src/effect.ts:324](../../../vue/packages/reactivity/src/effect.ts#L324) | 求值后摘除 version 仍为 -1 的 Link |
| `isDirty` | [packages/reactivity/src/effect.ts:353](../../../vue/packages/reactivity/src/effect.ts#L353) | 比较 dep.version 与 link.version，必要时递归刷新 computed |
| `refreshComputed` | [packages/reactivity/src/effect.ts:376](../../../vue/packages/reactivity/src/effect.ts#L376) | computed 的多级短路与真正的求值入口 |
| `removeSub` | [packages/reactivity/src/effect.ts:432](../../../vue/packages/reactivity/src/effect.ts#L432) | 从 dep 订阅者链摘除；computed 空链时 soft 退订 |
| `effect` | [packages/reactivity/src/effect.ts:484](../../../vue/packages/reactivity/src/effect.ts#L484) | 创建 ReactiveEffect、跑首轮、返回 runner |
| `stop` | [packages/reactivity/src/effect.ts:512](../../../vue/packages/reactivity/src/effect.ts#L512) | 对外停止入口，转调 runner.effect.stop |
| `shouldTrack` | [packages/reactivity/src/effect.ts:519](../../../vue/packages/reactivity/src/effect.ts#L519) | 是否收集依赖的全局开关 |
| `pauseTracking` | [packages/reactivity/src/effect.ts:525](../../../vue/packages/reactivity/src/effect.ts#L525) | 压栈并关闭收集（数组变异方法用） |
| `enableTracking` | [packages/reactivity/src/effect.ts:533](../../../vue/packages/reactivity/src/effect.ts#L533) | 压栈并强制开启收集 |
| `resetTracking` | [packages/reactivity/src/effect.ts:541](../../../vue/packages/reactivity/src/effect.ts#L541) | 弹栈恢复上一个收集状态 |
| `onEffectCleanup` | [packages/reactivity/src/effect.ts:558](../../../vue/packages/reactivity/src/effect.ts#L558) | 给当前 activeSub 注册清理函数 |
| `Link` | [packages/reactivity/src/dep.ts:32](../../../vue/packages/reactivity/src/dep.ts#L32) | (dep, sub) 对的节点，同属两条双向链表 |
| `Link.version` | [packages/reactivity/src/dep.ts:39](../../../vue/packages/reactivity/src/dep.ts#L39) | -1 表示本轮未访问，用于自动退订与判脏 |
| `Dep` | [packages/reactivity/src/dep.ts:67](../../../vue/packages/reactivity/src/dep.ts#L67) | 一个 (target, key) 的依赖节点，持有 version 与订阅者链 |
| `Dep.track` | [packages/reactivity/src/dep.ts:108](../../../vue/packages/reactivity/src/dep.ts#L108) | 守卫后建/复用 Link 并 addSub |
| `Dep.trigger` | [packages/reactivity/src/dep.ts:167](../../../vue/packages/reactivity/src/dep.ts#L167) | version++、globalVersion++ 后 notify |
| `Dep.notify` | [packages/reactivity/src/dep.ts:173](../../../vue/packages/reactivity/src/dep.ts#L173) | 尾到头遍历 subs，computed 额外下发 |
| `addSub` | [packages/reactivity/src/dep.ts:207](../../../vue/packages/reactivity/src/dep.ts#L207) | sc++ 并尾插订阅者链，处理 computed 惰性补订阅 |
| `targetMap` | [packages/reactivity/src/dep.ts:240](../../../vue/packages/reactivity/src/dep.ts#L240) | WeakMap<target, Map<key, Dep>> 的全量依赖表 |
| `ITERATE_KEY` | [packages/reactivity/src/dep.ts:242](../../../vue/packages/reactivity/src/dep.ts#L242) | 对象迭代的伪 key |
| `ARRAY_ITERATE_KEY` | [packages/reactivity/src/dep.ts:248](../../../vue/packages/reactivity/src/dep.ts#L248) | 数组迭代的伪 key |
| `track` | [packages/reactivity/src/dep.ts:262](../../../vue/packages/reactivity/src/dep.ts#L262) | 属性读取收集入口，懒建 Dep |
| `trigger` | [packages/reactivity/src/dep.ts:294](../../../vue/packages/reactivity/src/dep.ts#L294) | 写值分发入口，按操作类型挑 dep |
| `getDepFromReactive` | [packages/reactivity/src/dep.ts:391](../../../vue/packages/reactivity/src/dep.ts#L391) | 调试/测试用，按 target+key 反查 Dep |
| `BaseReactiveHandler` | [packages/reactivity/src/baseHandlers.ts:49](../../../vue/packages/reactivity/src/baseHandlers.ts#L49) | 对象 get 拦截器基类，含 track 与 ref unwrap |
| `MutableReactiveHandler` | [packages/reactivity/src/baseHandlers.ts:137](../../../vue/packages/reactivity/src/baseHandlers.ts#L137) | 可写对象的 set/delete/has/ownKeys |
| `mutableHandlers` | [packages/reactivity/src/baseHandlers.ts:251](../../../vue/packages/reactivity/src/baseHandlers.ts#L251) | reactive 用的拦截器单例 |
| `arrayInstrumentations` | [packages/reactivity/src/arrayInstrumentations.ts:55](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L55) | 数组方法改写的总表 |
| `noTracking` | [packages/reactivity/src/arrayInstrumentations.ts:410](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L410) | push/pop/splice 等暂停收集并包 batch |
| `searchProxy` | [packages/reactivity/src/arrayInstrumentations.ts:389](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L389) | includes/indexOf 的 raw 值回退 |
| `shallowReadArray` | [packages/reactivity/src/arrayInstrumentations.ts:40](../../../vue/packages/reactivity/src/arrayInstrumentations.ts#L40) | 跟踪 ARRAY_ITERATE_KEY 后返回 raw 数组 |
| `mutableCollectionHandlers` | [packages/reactivity/src/collectionHandlers.ts:298](../../../vue/packages/reactivity/src/collectionHandlers.ts#L298) | Map/Set 的 get 拦截器（集合只拦截 get） |
| `createInstrumentations` | [packages/reactivity/src/collectionHandlers.ts:96](../../../vue/packages/reactivity/src/collectionHandlers.ts#L96) | 集合方法改写的工厂 |
| `reactiveMap` | [packages/reactivity/src/reactive.ts:26](../../../vue/packages/reactivity/src/reactive.ts#L26) | reactive 的 Proxy 缓存 |
| `shallowReactiveMap` | [packages/reactivity/src/reactive.ts:27](../../../vue/packages/reactivity/src/reactive.ts#L27) | shallowReactive 的 Proxy 缓存 |
| `readonlyMap` | [packages/reactivity/src/reactive.ts:31](../../../vue/packages/reactivity/src/reactive.ts#L31) | readonly 的 Proxy 缓存 |
| `shallowReadonlyMap` | [packages/reactivity/src/reactive.ts:32](../../../vue/packages/reactivity/src/reactive.ts#L32) | shallowReadonly 的 Proxy 缓存 |
| `targetTypeMap` | [packages/reactivity/src/reactive.ts:43](../../../vue/packages/reactivity/src/reactive.ts#L43) | 原始类型到 COMMON/COLLECTION/INVALID 的映射 |
| `reactive` | [packages/reactivity/src/reactive.ts:87](../../../vue/packages/reactivity/src/reactive.ts#L87) | 深响应式入口，短路 readonly |
| `createReactiveObject` | [packages/reactivity/src/reactive.ts:262](../../../vue/packages/reactivity/src/reactive.ts#L262) | 四个入口共用的建 Proxy 与缓存逻辑 |
| `ref` | [packages/reactivity/src/ref.ts:64](../../../vue/packages/reactivity/src/ref.ts#L64) | 创建 RefImpl（已是 ref 则原样返回） |
| `RefImpl` | [packages/reactivity/src/ref.ts:114](../../../vue/packages/reactivity/src/ref.ts#L114) | ref 实现，自带 Dep，get/set 直接 track/trigger |
| `triggerRef` | [packages/reactivity/src/ref.ts:192](../../../vue/packages/reactivity/src/ref.ts#L192) | 强制触发 shallowRef 的 dep |
| `proxyRefs` | [packages/reactivity/src/ref.ts:277](../../../vue/packages/reactivity/src/ref.ts#L277) | 浅层 ref 解包代理（setupState 用的就是它） |
| `customRef` | [packages/reactivity/src/ref.ts:326](../../../vue/packages/reactivity/src/ref.ts#L326) | 把 track/trigger 回调交给用户 |
| `toRefs` | [packages/reactivity/src/ref.ts:361](../../../vue/packages/reactivity/src/ref.ts#L361) | 整对象逐 key 转 ref |
| `toRef` | [packages/reactivity/src/ref.ts:500](../../../vue/packages/reactivity/src/ref.ts#L500) | 单属性转 ref（ObjectRefImpl/GetterRefImpl） |
| `ComputedRefImpl` | [packages/reactivity/src/computed.ts:47](../../../vue/packages/reactivity/src/computed.ts#L47) | 既是 Subscriber 又是 dep owner |
| `ComputedRefImpl.notify` | [packages/reactivity/src/computed.ts:117](../../../vue/packages/reactivity/src/computed.ts#L117) | 置 DIRTY、进 batchedComputed、返回 true |
| `computed` | [packages/reactivity/src/computed.ts:198](../../../vue/packages/reactivity/src/computed.ts#L198) | 工厂，支持 getter 与 get/set 两种形态 |
| `EffectScope` | [packages/reactivity/src/effectScope.ts:6](../../../vue/packages/reactivity/src/effectScope.ts#L6) | 副作用集合，可整体 pause/resume/stop |
| `EffectScope.run` | [packages/reactivity/src/effectScope.ts:106](../../../vue/packages/reactivity/src/effectScope.ts#L106) | 切换 activeEffectScope 后执行回调 |
| `EffectScope.stop` | [packages/reactivity/src/effectScope.ts:162](../../../vue/packages/reactivity/src/effectScope.ts#L162) | 递归停 effects/cleanups/子 scope 并摘父链 |
| `effectScope` | [packages/reactivity/src/effectScope.ts:207](../../../vue/packages/reactivity/src/effectScope.ts#L207) | 创建 scope 的工厂 |
| `getCurrentScope` | [packages/reactivity/src/effectScope.ts:216](../../../vue/packages/reactivity/src/effectScope.ts#L216) | 返回 activeEffectScope |
| `onScopeDispose` | [packages/reactivity/src/effectScope.ts:227](../../../vue/packages/reactivity/src/effectScope.ts#L227) | 注册 scope 级清理，已停则立即执行 |
| `TrackOpTypes` | [packages/reactivity/src/constants.ts:4](../../../vue/packages/reactivity/src/constants.ts#L4) | get/has/iterate 三种读取类型 |
| `TriggerOpTypes` | [packages/reactivity/src/constants.ts:10](../../../vue/packages/reactivity/src/constants.ts#L10) | set/add/delete/clear 四种写入类型 |
| `effect.scheduler` | [packages/runtime-core/src/renderer.ts:1654](../../../vue/packages/runtime-core/src/renderer.ts#L1654) | 组件 effect 的 scheduler 就是 queueJob(job) |
| `queueJob` | [packages/runtime-core/src/scheduler.ts:110](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | H-REACT-TO-SCHED 的落点（FLOW-02） |
