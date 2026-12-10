---
doc_id: FLOW-04
title: 渲染器主干与 vnode diff（patch / block tree / keyed children）
owner: vue-render
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "createVNode / h / normalizeVNode / cloneVNode / createBlock / openBlock"
  - "ShapeFlags 位与 patch 的类型分发"
  - "renderer.ts 的 patch / mountElement / patchElement / patchProps / patchChildren"
  - "patchKeyedChildren 五步与 getSequence"
  - "dynamicChildren 驱动的 block 定向 diff"
  - "move / unmount / remove / removeFragment / unmountChildren"
  - "Static vnode 的四个专用分支与 setScopeId"
scope_out:
  - "组件实例创建、setup、生命周期钩子（FLOW-05）"
  - "nodeOps / patchProp 的 DOM 具体实现（FLOW-06）"
  - "编译器如何生成 patchFlag / dynamicChildren（FLOW-03）"
  - "调度器 queueJob / flushJobs（FLOW-02）"
  - "hydration 与 createHydrationFunctions（FLOW-08）"

entry_anchor: "createVNode @ packages/runtime-core/src/vnode.ts:563"
exit_anchor: "render @ packages/runtime-core/src/renderer.ts:2483"

handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-SCHED-TO-RENDER"
    from: "flushJobs 执行组件 job，最终调用 instance.update（effect 的 runner）"
    to: "updateComponent 里 instance.update() 触发 componentUpdateFn → patch(prevTree, nextTree)"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-COMPILE-TO-RENDER"
    from: "codegen 产出 createElementVNode/createBlock 调用与 patchFlag、dynamicChildren"
    to: "patch 读取 n2.patchFlag 与 n2.dynamicChildren 决定快速路径"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-RENDER-TO-COMPONENT"
    from: "patch 命中 ShapeFlags.COMPONENT → processComponent 分发"
    to: "mountComponent / updateComponent 进入组件实例逻辑"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-RENDER-TO-DOM"
    from: "renderer 闭包解构出的 12 个 host 能力调用点"
    to: "runtime-dom 的 nodeOps / patchProp 提供实现"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-RENDER-TO-SSR"
    from: "同一个 VNode 树结构（type / shapeFlag / children / props）"
    to: "服务端 renderVNode 遍历同一棵树"

open_questions:
  - "Static vnode 的 staticCount 除 hydration 与 insertStaticContent 外是否还有消费点，本文件未穷尽（hydration.ts 属 FLOW-08）"
  - "__COMPAT__ 构建下 patch/vnode 的额外分支（convertLegacyVModelProps、defineLegacyVNodeProperties）未逐行核对，属 FLOW-09"
  - "getSequence 在 n>1000 的真实列表重排下的实测耗时未跑（本仓库无 node_modules，按契约不安装）"
---

## 1. 一句话总览

渲染器的全部工作可以压缩成一句话：**`render(vnode)` 把根 vnode 交给 `patch`，`patch` 按 `type` + `shapeFlag` 选一条分支去 mount 或 update，update 时优先只走 `dynamicChildren` 里记录的动态节点（block tree 定向 diff），只有退化成全量 diff 时才进 `patchChildren`，子节点是数组时再由 `patchKeyedChildren` 的五步算法 + 最长递增子序列算出最小移动集合。**

三个常量决定了 99% 的分支走向：`shapeFlag`（这是什么节点、children 是什么形态）、`patchFlag`（编译器保证这个节点哪些部分会变）、`dynamicChildren`（本 block 内需要 patch 的节点清单）。

## 2. 时序图

```mermaid
flowchart TD
  A["render(vnode, container)"] --> B{"vnode == null"}
  B -- 是 --> C["unmount(container._vnode)"]
  B -- 否 --> D["patch(container._vnode, vnode)"]
  C --> Y["container._vnode = vnode"]
  D --> Y
  D --> E{"n1 === n2"}
  E -- 是 --> Z["直接 return"]
  E -- 否 --> F{"n1 存在且 !isSameVNodeType"}
  F -- 是 --> G["anchor = getNextHostNode(n1)；unmount(n1)；n1 = null"]
  F -- 否 --> H
  G --> H{"switch (n2.type)"}
  H -- Text --> T1["processText：createText / setText"]
  H -- Comment --> T2["processCommentNode：createComment，更新时只继承 el"]
  H -- Static --> T3["mountStaticNode / patchStaticNode(仅 dev HMR)"]
  H -- Fragment --> T4["processFragment：建两个空文本锚点"]
  H -- 其他 --> I{"shapeFlag"}
  I -- ELEMENT --> J["processElement → mountElement / patchElement"]
  I -- COMPONENT --> K["processComponent → mountComponent / updateComponent"]
  I -- TELEPORT --> L["TeleportImpl.process"]
  I -- SUSPENSE --> M["SuspenseImpl.process"]
  J --> N{"n2.dynamicChildren 存在"}
  N -- 是 --> O["patchBlockChildren：只 patch 动态子节点"]
  N -- 否 --> P{"optimized"}
  P -- 否 --> Q["patchChildren 全量 diff"]
  P -- 是 --> R["跳过 children"]
  O --> S["hostInsert / hostRemove / hostPatchProp"]
  Q --> S
  J --> S
  H --> U["ref = null 且 n1.ref 非空时 setRef(null)"]
  S --> U
```

`patchKeyedChildren` 的五步（对应源码里 1.~5. 五段注释）：

```mermaid
flowchart TD
  A["① sync from start：i 从头同步前进，isSameVNodeType 失败即 break"] --> B["② sync from end：e1/e2 从尾同步后退"]
  B --> C{"i > e1 ?"}
  C -- 是 --> D{"i <= e2 ?"}
  D -- 是 --> E["③ 新增：把 i..e2 mount 到 anchor 前，anchor = c2[e2+1].el 或 parentAnchor"]
  D -- 否 --> Z["无变化，直接结束"]
  C -- 否 --> F{"i > e2 ?"}
  F -- 是 --> G["④ 删除：i..e1 逐个 unmount(..., true)"]
  F -- 否 --> H["⑤ 未知序列：s1 = s2 = i"]
  H --> I["5.1 遍历 c2 建 keyToNewIndexMap，重复 key 在 dev 下告警"]
  I --> J["5.2 遍历 c1：查表得 newIndex，查不到则 unmount；命中则写 newIndexToOldIndexMap[newIndex - s2] = i + 1"]
  J --> K["5.2 副作用：newIndex 倒退则 moved = true"]
  K --> L["5.3 moved 为真才 getSequence，否则用 EMPTY_ARR"]
  L --> M["倒序遍历 toBePatched：映射为 0 则 mount，仍在序列外则 move(REORDER)"]
```

## 3. 分阶段详解

### ① vnode 创建与规范化

`createVNode` 是一个有 dev 包装的导出常量（[`packages/runtime-core/src/vnode.ts:563`](../../../vue/packages/runtime-core/src/vnode.ts#L563)），真正干活的是 `_createVNode`（[`packages/runtime-core/src/vnode.ts:567`](../../../vue/packages/runtime-core/src/vnode.ts#L567)），两者的分工值得记住：

- `_createVNode` 做**语义归一**：`type` 为假值就退化成 Comment；传进来的本身就是 vnode 时走 `cloneVNode` 并把 `patchFlag` 置为 `PatchFlags.BAIL`（[`packages/runtime-core/src/vnode.ts:597`](../../../vue/packages/runtime-core/src/vnode.ts#L597)），这和 `<component :is="vnode">` 场景有关；props 先过 `guardReactiveProps` 复制一层（[`packages/runtime-core/src/vnode.ts:614`](../../../vue/packages/runtime-core/src/vnode.ts#L614)），避免直接改写调用方的响应式对象；最后 **`shapeFlag` 在这里编码**（[`packages/runtime-core/src/vnode.ts:630`](../../../vue/packages/runtime-core/src/vnode.ts#L630)），编码顺序是 string→ELEMENT、Suspense→SUSPENSE、Teleport→TELEPORT、object→STATEFUL_COMPONENT、function→FUNCTIONAL_COMPONENT。
- `createBaseVNode`（[`packages/runtime-core/src/vnode.ts:444`](../../../vue/packages/runtime-core/src/vnode.ts#L444)）做**字段落盘**：一次性把 20 多个字段填成形状固定的对象（monomorphic，利于 V8 隐藏类）。`key` 从 props 里剥出来（[`packages/runtime-core/src/vnode.ts:459`](../../../vue/packages/runtime-core/src/vnode.ts#L459)），`shapeFlag` 默认值是 `type === Fragment ? 0 : ELEMENT`（[`packages/runtime-core/src/vnode.ts:450`](../../../vue/packages/runtime-core/src/vnode.ts#L450)）；不要求完整归一化时，children 只按 string/array 二分成 `TEXT_CHILDREN` / `ARRAY_CHILDREN`（[`packages/runtime-core/src/vnode.ts:493`](../../../vue/packages/runtime-core/src/vnode.ts#L493)）。这是编译产物走的热路径。
- **block 收集也在这里**：满足 `isBlockTreeEnabled > 0 && !isBlockNode && currentBlock && (patchFlag > 0 || COMPONENT)` 且 patchFlag 不是纯 `NEED_HYDRATION` 时，把自己 `push` 进 `currentBlock`（[`packages/runtime-core/src/vnode.ts:523`](../../../vue/packages/runtime-core/src/vnode.ts#L523)）。注意"patchFlag 为 0 的纯静态元素"和"只有事件绑定"的节点不会被收进去，这是 block tree 能省流量的前提。
- `openBlock`（[`packages/runtime-core/src/vnode.ts:272`](../../../vue/packages/runtime-core/src/vnode.ts#L272)）只做一件事：压栈并把新的 `currentBlock` 数组置为当前；`createBlock`（[`packages/runtime-core/src/vnode.ts:357`](../../../vue/packages/runtime-core/src/vnode.ts#L357)）调 `setupBlock`（[`packages/runtime-core/src/vnode.ts:312`](../../../vue/packages/runtime-core/src/vnode.ts#L312)）把当前数组挂到 `vnode.dynamicChildren` 上、弹栈、再把 block 自己塞进父 block。`setBlockTracking(value, inVOnce)`（[`packages/runtime-core/src/vnode.ts:303`](../../../vue/packages/runtime-core/src/vnode.ts#L303)）则是把 `isBlockTreeEnabled` 加减，负值时若 `inVOnce` 会给当前 block 打 `hasOnce` 标记——这个标记后面会两次影响 patch/unmount 的快速路径。

`h`（[`packages/runtime-core/src/h.ts:84`](../../../vue/packages/runtime-core/src/h.ts#L84) 起是一串重载，实现在 [`packages/runtime-core/src/h.ts:199`](../../../vue/packages/runtime-core/src/h.ts#L199)）只是参数形态适配：两个参数且第二参是 vnode 时包成单元素数组、三个以上参数时 `slice` 成数组，全程用 `setBlockTracking(-1)` / `finally` 里的 `setBlockTracking(1)` 把手工 render 函数排除在 block 收集之外。

`normalizeVNode`（[`packages/runtime-core/src/vnode.ts:811`](../../../vue/packages/runtime-core/src/vnode.ts#L811)）处理"children 里塞了非 vnode"的脏输入：`null`/boolean→Comment 占位、数组→Fragment（且 `child.slice()` 复制，避免复用污染）、已是 vnode→`cloneIfMounted`、其余→Text。`cloneIfMounted`（[`packages/runtime-core/src/vnode.ts:834`](../../../vue/packages/runtime-core/src/vnode.ts#L834)）是"未挂载或 CACHED 就原样返回、否则克隆"的开关，是编译产物能安全复用同一 vnode 对象的关键。

### ② render 入口

`render`（[`packages/runtime-core/src/renderer.ts:2483`](../../../vue/packages/runtime-core/src/renderer.ts#L2483)）只有一个 if：`vnode == null` 且容器上有旧树，就 `unmount(container._vnode, ...)`（[`packages/runtime-core/src/renderer.ts:2494`](../../../vue/packages/runtime-core/src/renderer.ts#L2494)）；否则 `patch(container._vnode || null, vnode, container, null, null, null, namespace)`（[`packages/runtime-core/src/renderer.ts:2499`](../../../vue/packages/runtime-core/src/renderer.ts#L2499)）。最后无条件写回 `container._vnode = vnode`（[`packages/runtime-core/src/renderer.ts:2509`](../../../vue/packages/runtime-core/src/renderer.ts#L2509)）——**这行是幂等渲染的根**，也是下次 patch 的 n1 来源。

它被包在 `flushOnAppMount`（[`packages/runtime-core/src/renderer.ts:2493`](../../../vue/packages/runtime-core/src/renderer.ts#L2493)）里，按组件 uid 决定刷新范围，同时给 `createApp` 提供 `render`（返回 `{ render, hydrate, createApp }`，见 [`packages/runtime-core/src/renderer.ts:2513`](../../../vue/packages/runtime-core/src/renderer.ts#L2513) 之后的 `internals` 与返回值）。`createRenderer`（[`packages/runtime-core/src/renderer.ts:324`](../../../vue/packages/runtime-core/src/renderer.ts#L324)）本身是薄壳，全部逻辑在 `baseCreateRenderer`（[`packages/runtime-core/src/renderer.ts:341`](../../../vue/packages/runtime-core/src/renderer.ts#L341)）的闭包里；闭包第一件事是 `getGlobalThis()` 取全局对象打 `__VUE__` 标记（[`packages/runtime-core/src/renderer.ts:362`](../../../vue/packages/runtime-core/src/renderer.ts#L362)），这样 SSR / 沙箱下不依赖 `window`。

### ③ patch 分发（必答 1/2/3/4）

`patch` 的完整签名见 `PatchFn` 类型（[`packages/runtime-core/src/renderer.ts:190`](../../../vue/packages/runtime-core/src/renderer.ts#L190)），九个入参的语义：

| 入参 | 语义 |
| --- | --- |
| `n1` | 旧 vnode，`null` 表示首次 mount |
| `n2` | 新 vnode，必填，`n2.el` 由本函数回填 |
| `container` | 宿主父节点，只透传给 host 能力 |
| `anchor` | 插入位置的参照节点，`null` 表示 append |
| `parentComponent` | 上溯最近组件实例，用于 `setRef` / 指令 / devtools |
| `parentSuspense` | 最近的 Suspense 边界，用于 `queuePostRenderEffect` |
| `namespace` | `'svg' | 'mathml' | undefined`，由 `processElement` 按 `type` 改写 |
| `slotScopeIds` | 来自 Slot 的 `:slotted` scopeId 链，只影响 `setScopeId` |
| `optimized` | 是否信任 block 元数据，默认 `__DEV__ && isHmrUpdating ? false : !!n2.dynamicChildren`（[`packages/runtime-core/src/renderer.ts:394`](../../../vue/packages/runtime-core/src/renderer.ts#L394)） |

前段的四个早退/改写分支：

1. `n1 === n2` 直接 return（[`packages/runtime-core/src/renderer.ts:396`](../../../vue/packages/runtime-core/src/renderer.ts#L396)）。同一个对象引用不可能产出差异，且引用相等意味着 el 也已经是最新的。
2. `n1 && !isSameVNodeType(n1, n2)`：先把 `anchor` 改成**旧树的真实后继节点** `getNextHostNode(n1)`（[`packages/runtime-core/src/renderer.ts:402`](../../../vue/packages/runtime-core/src/renderer.ts#L402)，该函数在 [`packages/runtime-core/src/renderer.ts:2468`](../../../vue/packages/runtime-core/src/renderer.ts#L2468)），再 `unmount(n1, ..., doRemove = true)`，然后 `n1 = null` 让后面走 mount（[`packages/runtime-core/src/renderer.ts:401`](../../../vue/packages/runtime-core/src/renderer.ts#L401)）。**顺序不能反**：先取后继再删，否则锚点就没了。
3. `n2.patchFlag === PatchFlags.BAIL`：把 `optimized` 强制为 false 并清空 `n2.dynamicChildren`（[`packages/runtime-core/src/renderer.ts:407`](../../../vue/packages/runtime-core/src/renderer.ts#L407)）。这是给"用户手写 render / 手工 cloneVNode / renderSlot 拿到非编译器 slot"留的逃生舱——元数据不可信就老实全量 diff。
4. v-once 的继承：`n1.dynamicChildren.hasOnce` 为真时，给 n2 的 `dynamicChildren` 也打上 `hasOnce`，并把 `EMPTY_ARR` 特殊处理成可变数组（[`packages/runtime-core/src/renderer.ts:413`](../../../vue/packages/runtime-core/src/renderer.ts#L413)）。作用在 unmount 侧，见 ⑦。

`isSameVNodeType`（[`packages/runtime-core/src/vnode.ts:380`](../../../vue/packages/runtime-core/src/vnode.ts#L380)）的判定只有一行：`n1.type === n2.type && n1.key === n2.key`（[`packages/runtime-core/src/vnode.ts:392`](../../../vue/packages/runtime-core/src/vnode.ts#L392)），dev 下额外处理 HMR 脏组件并返回 false（[`packages/runtime-core/src/vnode.ts:389`](../../../vue/packages/runtime-core/src/vnode.ts#L389)）。所以 **key 变了就是"不同类型"**，走上面的分支 2：整棵旧子树 unmount、新子树 mount，绝不复用。**但 `null` 与 `undefined` 并不算「key 变了」**：`createVNode` 先用 `normalizeKey`（[`packages/runtime-core/src/vnode.ts:424`](../../../vue/packages/runtime-core/src/vnode.ts#L424)）把两者统一归一化为 `null`（`key != null ? key : null`），所以 `key: null`、`key: undefined`、完全不传 key 三者归一化后都是 `null`，`isSameVNodeType` 返回 `true`，节点**不会**重建。只有真正的值变化（如 `1 → 2`）才会触发 unmount + mount。此结论经 FLOW-10 实验 E23 实测：从 `key: undefined` 切到 `key: null`，`create=0 remove=0 insert=0`，DOM 节点 id 不变。

`ShapeFlags` 位表见第 4 节。分发是 `switch (n2.type)`（[`packages/runtime-core/src/renderer.ts:426`](../../../vue/packages/runtime-core/src/renderer.ts#L426)）先处理四个 Symbol 类型：Text（[`packages/runtime-core/src/renderer.ts:428`](../../../vue/packages/runtime-core/src/renderer.ts#L428)）、Comment（[`packages/runtime-core/src/renderer.ts:431`](../../../vue/packages/runtime-core/src/renderer.ts#L431)）、Static（[`packages/runtime-core/src/renderer.ts:433`](../../../vue/packages/runtime-core/src/renderer.ts#L433)）、Fragment（[`packages/runtime-core/src/renderer.ts:440`](../../../vue/packages/runtime-core/src/renderer.ts#L440)），`default` 里才按 shapeFlag 分：ELEMENT（[`packages/runtime-core/src/renderer.ts:454`](../../../vue/packages/runtime-core/src/renderer.ts#L454)）、COMPONENT（[`packages/runtime-core/src/renderer.ts:466`](../../../vue/packages/runtime-core/src/renderer.ts#L466)）、TELEPORT（[`packages/runtime-core/src/renderer.ts:478`](../../../vue/packages/runtime-core/src/renderer.ts#L478)）、SUSPENSE（[`packages/runtime-core/src/renderer.ts:491`](../../../vue/packages/runtime-core/src/renderer.ts#L491)），全都不命中时 dev 下 `warn('Invalid VNode type')`。

关于优先级：`ELEMENT = 1` 与 `COMPONENT = STATEFUL | FUNCTIONAL = 4|2` 位不重叠，所以"哪个优先"在语义上无歧义；代码里先判 ELEMENT 是因为元素是最常见分支，短路更快。真正需要小心的是 `ShapeFlags.COMPONENT` 是**两位或出来的掩码**（[`packages/shared/src/shapeFlags.ts:12`](../../../vue/packages/shared/src/shapeFlags.ts#L12)），任何 `shapeFlag & COMPONENT` 都能同时命中函数式与有状态组件，而 `TELEPORT`/`SUSPENSE` 是独立高位，不会与它冲突。

`optimized` 与 `dynamicChildren` 的关系（必答 4）：`optimized` 的默认值直接取 `!!n2.dynamicChildren`（[`packages/runtime-core/src/renderer.ts:394`](../../../vue/packages/runtime-core/src/renderer.ts#L394)）。也就是说**有 block 元数据就默认信任**。到了子节点 diff 才分叉：`patchElement` 里 `if (dynamicChildren)` 走 `patchBlockChildren`（[`packages/runtime-core/src/renderer.ts:903`](../../../vue/packages/runtime-core/src/renderer.ts#L903)），`else if (!optimized)` 才 `patchChildren` 全量（[`packages/runtime-core/src/renderer.ts:917`](../../../vue/packages/runtime-core/src/renderer.ts#L917)）；`processFragment` 同理，`STABLE_FRAGMENT && dynamicChildren` 走定向（[`packages/runtime-core/src/renderer.ts:1137`](../../../vue/packages/runtime-core/src/renderer.ts#L1137)），否则 `patchChildren`（[`packages/runtime-core/src/renderer.ts:1174`](../../../vue/packages/runtime-core/src/renderer.ts#L1174)）。`optimized` 为 true 且没有 `dynamicChildren` 时**两边都不走**，等于承认"结构没变、无需 diff children"。

### ④ 元素挂载与更新

`processElement`（[`packages/runtime-core/src/renderer.ts:619`](../../../vue/packages/runtime-core/src/renderer.ts#L619)）先处理命名空间：`type === 'svg'` 改写为 `'svg'`，`type === 'math'` 改写为 `'mathml'`（[`packages/runtime-core/src/renderer.ts:630`](../../../vue/packages/runtime-core/src/renderer.ts#L630)），再按 n1 是否为 null 分派到 `mountElement` / `patchElement`；更新路径还额外包了自定义元素的 `_beginPatch()` / `_endPatch()` 事务。

`mountElement`（[`packages/runtime-core/src/renderer.ts:673`](../../../vue/packages/runtime-core/src/renderer.ts#L673)）的顺序是硬约束，逐步：

1. `hostCreateElement(type, namespace, props && props.is, props)`（[`packages/runtime-core/src/renderer.ts:687`](../../../vue/packages/runtime-core/src/renderer.ts#L687)）。`is` 传进去是为了 `is="vue:xxx"` 自定义内置元素；整个 props 也传进去是为了自定义元素能在构造时就看到 attribute。
2. **先 children 后 props**：`TEXT_CHILDREN` → `hostSetElementText`（[`packages/runtime-core/src/renderer.ts:696`](../../../vue/packages/runtime-core/src/renderer.ts#L696)），`ARRAY_CHILDREN` → `mountChildren`（[`packages/runtime-core/src/renderer.ts:698`](../../../vue/packages/runtime-core/src/renderer.ts#L698)）。源码注释写得很直白（[`packages/runtime-core/src/renderer.ts:694`](../../../vue/packages/runtime-core/src/renderer.ts#L694)）：有些 props 依赖子内容已经渲染，典型是 `<select value>`。
3. 指令 `created`（[`packages/runtime-core/src/renderer.ts:711`](../../../vue/packages/runtime-core/src/renderer.ts#L711)）→ `setScopeId`（[`packages/runtime-core/src/renderer.ts:715`](../../../vue/packages/runtime-core/src/renderer.ts#L715)，实现见 [`packages/runtime-core/src/renderer.ts:778`](../../../vue/packages/runtime-core/src/renderer.ts#L778)：写自己的 scopeId、写每个 slotScopeId，再在"自己是父组件 subTree 的根"时递归继承父链）。
4. 遍历 props 调 `hostPatchProp(el, key, null, value, namespace, parentComponent)`，跳过 `value` 与保留属性（[`packages/runtime-core/src/renderer.ts:717`](../../../vue/packages/runtime-core/src/renderer.ts#L717)）；`value` 单独在最后补一次（[`packages/runtime-core/src/renderer.ts:732`](../../../vue/packages/runtime-core/src/renderer.ts#L732)），因为它的写入顺序敏感（`min`/`max` 要先于它，见源码注释引的 issue）。
5. dev 下挂 `__vnode` / `__vueParentComponent` 供 devtools 与 HMR 用（[`packages/runtime-core/src/renderer.ts:740`](../../../vue/packages/runtime-core/src/renderer.ts#L740)）。
6. 指令 `beforeMount`（[`packages/runtime-core/src/renderer.ts:745`](../../../vue/packages/runtime-core/src/renderer.ts#L745)），然后 transition 的 `beforeEnter`（[`packages/runtime-core/src/renderer.ts:750`](../../../vue/packages/runtime-core/src/renderer.ts#L750)）。
7. `hostInsert(el, container, anchor)`（[`packages/runtime-core/src/renderer.ts:757`](../../../vue/packages/runtime-core/src/renderer.ts#L757)）—— **插入 DOM 是整个流程的最后一步**。
8. 需要延后的东西统一进 `queuePostRenderEffect`（[`packages/runtime-core/src/renderer.ts:764`](../../../vue/packages/runtime-core/src/renderer.ts#L764)）：`onVnodeMounted`、`transition.enter`、指令 `mounted`。

**为什么 props 必须在插入之前设**：一是避免闪烁（先插入再设样式/class，浏览器可能已经画了一帧无样式或错误尺寸的内容，尤其是 `display`、`width`、`transform` 这类参与布局的属性）；二是避免副作用（`<img src>` 先插入会立刻发请求，`<input>` 先插入可能抢焦点、触发 `autofocus` 与输入法状态）；三是 `value`/`checked`/`selected` 这类"属性即状态"的 prop 如果在插入后设，会与用户已在事件循环里产生的输入竞争。代价是元素创建到插入之间的时间窗口里，它是一棵游离树——这也是自定义元素要用 `_beginPatch` 包一层的原因。

`patchElement`（[`packages/runtime-core/src/renderer.ts:849`](../../../vue/packages/runtime-core/src/renderer.ts#L849)）的顺序：

1. 继承 `el`，dev 下回写 `el.__vnode = n2`。
2. `patchFlag |= n1.patchFlag & PatchFlags.FULL_PROPS`（[`packages/runtime-core/src/renderer.ts:865`](../../../vue/packages/runtime-core/src/renderer.ts#L865)）—— 防止用户 `cloneVNode` 过编译器产物后旧 flag 丢失，导致该全量 diff 的地方被当成快速路径。
3. `onVnodeBeforeUpdate` 与指令 `beforeUpdate`，中间用 `toggleRecurse(parentComponent, false/true)` 关掉递归更新（[`packages/runtime-core/src/renderer.ts:880`](../../../vue/packages/runtime-core/src/renderer.ts#L880) 前后），防止 hook 里改状态导致无限回环。
4. **元数据稳定性检查**：HMR 更新中，或 `dynamicChildren && (!n1.dynamicChildren || 长度不等)` 时，强制 `patchFlag = 0; optimized = false; dynamicChildren = null`（[`packages/runtime-core/src/renderer.ts:880`](../../../vue/packages/runtime-core/src/renderer.ts#L880)）。这是"用户手工包装出非等价 block"的兜底。
5. `innerHTML` / `textContent` 从有到无时先 `hostSetElementText(el, '')` 清一次（[`packages/runtime-core/src/renderer.ts:896`](../../../vue/packages/runtime-core/src/renderer.ts#L896)），否则残留的旧 DOM 会与新挂载的 children 叠在一起。
6. children diff：有 `dynamicChildren` → `patchBlockChildren`（[`packages/runtime-core/src/renderer.ts:903`](../../../vue/packages/runtime-core/src/renderer.ts#L903)），dev 下还要 `traverseStaticChildren` 把 el 补给静态节点（HMR 需要）；否则 `!optimized` → `patchChildren`（[`packages/runtime-core/src/renderer.ts:917`](../../../vue/packages/runtime-core/src/renderer.ts#L917)）。
7. props diff：`patchFlag > 0` 走位运算快速路径（[`packages/runtime-core/src/renderer.ts:932`](../../../vue/packages/runtime-core/src/renderer.ts#L932)），否则 `!optimized && dynamicChildren == null` 走 `patchProps` 全量（[`packages/runtime-core/src/renderer.ts:983`](../../../vue/packages/runtime-core/src/renderer.ts#L983)）。
8. `onVnodeUpdated` + 指令 `updated` 进 post 队列（[`packages/runtime-core/src/renderer.ts:988`](../../../vue/packages/runtime-core/src/renderer.ts#L988)）。

`patchProps`（[`packages/runtime-core/src/renderer.ts:1043`](../../../vue/packages/runtime-core/src/renderer.ts#L1043)）全量 diff 三步：删（`oldProps` 里有 `newProps` 里没有的，且不是保留键）、增/改（值不等且不是 `value`）、最后补 `value`（[`packages/runtime-core/src/renderer.ts:1075`](../../../vue/packages/runtime-core/src/renderer.ts#L1075)）。**注意它不处理 `patchFlag`，快速路径的裁决在 `patchElement` 里**：

| patchFlag | 快速分支 | 位置 |
| --- | --- | --- |
| `FULL_PROPS` | 退回 `patchProps` 全量（动态 key 必须能删旧键） | [`packages/runtime-core/src/renderer.ts:937`](../../../vue/packages/runtime-core/src/renderer.ts#L937) |
| `CLASS` | 只比较 `oldProps.class !== newProps.class` 后单次 `hostPatchProp` | [`packages/runtime-core/src/renderer.ts:943`](../../../vue/packages/runtime-core/src/renderer.ts#L943) |
| `STYLE` | 直接 `hostPatchProp(el, 'style', old, new)`，新旧 style 都给它做 diff | [`packages/runtime-core/src/renderer.ts:951`](../../../vue/packages/runtime-core/src/renderer.ts#L951) |
| `PROPS` | 只遍历 `n2.dynamicProps` 数组 | [`packages/runtime-core/src/renderer.ts:961`](../../../vue/packages/runtime-core/src/renderer.ts#L961) |
| `TEXT` | `n1.children !== n2.children` 时 `hostSetElementText` | [`packages/runtime-core/src/renderer.ts:978`](../../../vue/packages/runtime-core/src/renderer.ts#L978) |

`PROPS` 分支的 `dynamicProps` 是编译器在生成期算好的"会变的 prop 名数组"，运行时声明它在 vnode 上（[`packages/runtime-core/src/vnode.ts:216`](../../../vue/packages/runtime-core/src/vnode.ts#L216)）。遍历它时有 `next !== prev || key === 'value'` 的例外（[`packages/runtime-core/src/renderer.ts:969`](../../../vue/packages/runtime-core/src/renderer.ts#L969)）：`value` 永远强推。数组里出现动态 key（`:[foo]`）时编译器会给 `FULL_PROPS` 而不是 `PROPS`，因为**删除旧键**这个动作无法靠白名单完成。

### ⑤ 子节点 diff（必答 5/6）

入口 `patchChildren`（[`packages/runtime-core/src/renderer.ts:1691`](../../../vue/packages/runtime-core/src/renderer.ts#L1691)）先吃两个"编译器承诺"：

- `patchFlag & KEYED_FRAGMENT` → 直接 `patchKeyedChildren`（[`packages/runtime-core/src/renderer.ts:1709`](../../../vue/packages/runtime-core/src/renderer.ts#L1709)），注释明确说"可能是全 keyed 也可能是混合"，但 children 保证是数组。
- `patchFlag & UNKEYED_FRAGMENT` → 直接 `patchUnkeyedChildren`（[`packages/runtime-core/src/renderer.ts:1724`](../../../vue/packages/runtime-core/src/renderer.ts#L1724)）。

然后才是形态矩阵：新 children 是 text → 若旧的是数组先 `unmountChildren`，再 `hostSetElementText`（[`packages/runtime-core/src/renderer.ts:1742`](../../../vue/packages/runtime-core/src/renderer.ts#L1742)）；旧数组 × 新数组 → **注意这里调的是 `patchKeyedChildren`**（[`packages/runtime-core/src/renderer.ts:1755`](../../../vue/packages/runtime-core/src/renderer.ts#L1755)），因为数组形态下无法假设无 key，必须能处理混合；旧数组 × 新空 → `unmountChildren`；旧 text × 新数组 → 先清空再 `mountChildren`。

`patchKeyedChildren`（[`packages/runtime-core/src/renderer.ts:1853`](../../../vue/packages/runtime-core/src/renderer.ts#L1853)）五步：

1. **前序同步** `while (i <= e1 && i <= e2)`（[`packages/runtime-core/src/renderer.ts:1869`](../../../vue/packages/runtime-core/src/renderer.ts#L1869)）：`isSameVNodeType` 命中就 `patch` 并 `i++`，否则 break。处理"头部稳定"的常见情况。
2. **后序同步** `while (i <= e1 && i <= e2)` 从 `e1`/`e2` 倒着比（[`packages/runtime-core/src/renderer.ts:1898`](../../../vue/packages/runtime-core/src/renderer.ts#L1898)）：命中就 patch 并双指针后移。处理"尾部稳定"。
3. **新增**：`i > e1 && i <= e2` 时，`nextPos = e2 + 1`，`anchor = nextPos < l2 ? c2[nextPos].el : parentAnchor`（[`packages/runtime-core/src/renderer.ts:1929`](../../../vue/packages/runtime-core/src/renderer.ts#L1929)），然后 `i..e2` 逐个以 `patch(null, ...)` 挂载。锚点取"新列表里下一个还没处理的节点"，保证插入位置正确。
4. **删除**：`i > e2` 时 `i..e1` 逐个 `unmount(c1[i], ..., true)`（[`packages/runtime-core/src/renderer.ts:1959`](../../../vue/packages/runtime-core/src/renderer.ts#L1959)）。
5. **未知序列**（[`packages/runtime-core/src/renderer.ts:1970`](../../../vue/packages/runtime-core/src/renderer.ts#L1970)）：
   - 5.1 建 `keyToNewIndexMap`（[`packages/runtime-core/src/renderer.ts:1975`](../../../vue/packages/runtime-core/src/renderer.ts#L1975)），只收 `key != null` 的；dev 下重复 key 直接 `warn`（[`packages/runtime-core/src/renderer.ts:1981`](../../../vue/packages/runtime-core/src/renderer.ts#L1981)）。
   - 5.2 遍历旧区间：有 key 查表，无 key 就在新区间里线性找"第一个还没被认领且同类型的无 key 节点"（[`packages/runtime-core/src/renderer.ts:2020`](../../../vue/packages/runtime-core/src/renderer.ts#L2020)）；查不到 → `unmount`；查到 → **`newIndexToOldIndexMap[newIndex - s2] = i + 1`**（[`packages/runtime-core/src/renderer.ts:2033`](../../../vue/packages/runtime-core/src/renderer.ts#L2033)），`+1` 是为了让 0 能表示"新节点、无旧对应物"。同时用 `maxNewIndexSoFar` 单调性判断 `moved`（[`packages/runtime-core/src/renderer.ts:2034`](../../../vue/packages/runtime-core/src/renderer.ts#L2034)）。
   - 5.3 `moved ? getSequence(newIndexToOldIndexMap) : EMPTY_ARR`（[`packages/runtime-core/src/renderer.ts:2056`](../../../vue/packages/runtime-core/src/renderer.ts#L2056)），然后**倒序**遍历 `toBePatched`（[`packages/runtime-core/src/renderer.ts:2061`](../../../vue/packages/runtime-core/src/renderer.ts#L2061)）：映射为 0 → `patch(null, ...)` 挂载（[`packages/runtime-core/src/renderer.ts:2070`](../../../vue/packages/runtime-core/src/renderer.ts#L2070)）；否则若 `moved` 且当前下标不在递增序列里 → `move(nextChild, container, anchor, MoveType.REORDER)`（[`packages/runtime-core/src/renderer.ts:2087`](../../../vue/packages/runtime-core/src/renderer.ts#L2087)），在序列里则 `j--`。倒序的原因是"用后面已就位的节点当锚点"。

**为什么需要 `getSequence`**：5.2 结束后我们已知"新旧下标的对应关系"，若不求最长递增子序列，最坏情况会把所有节点都 `insertBefore` 一遍（O(n) 次 DOM 移动）。而"最长递增子序列对应的那些节点，其相对顺序已经正确"，可以原地不动，只移动其余节点，从而把 DOM 移动次数降到 n − LIS 长度，这也是"列表重排只动最小集合"的来源。源码在 [`packages/runtime-core/src/renderer.ts:2633`](../../../vue/packages/runtime-core/src/renderer.ts#L2633)，是一份**手写 O(n log n)** 实现：外层 n 次循环，内层对 `result`（候选尾元素下标数组）做二分查找，用 `p` 数组记录前驱以便最后回溯出完整序列。注意 `arr[i] === 0` 的项被直接跳过（[`packages/runtime-core/src/renderer.ts:2640`](../../../vue/packages/runtime-core/src/renderer.ts#L2640)），因为 0 代表"新增节点"，本就不该参与稳定性判定。

`patchUnkeyedChildren`（[`packages/runtime-core/src/renderer.ts:1793`](../../../vue/packages/runtime-core/src/renderer.ts#L1793)）是纯下标对齐：`commonLength = Math.min(oldLength, newLength)`（[`packages/runtime-core/src/renderer.ts:1808`](../../../vue/packages/runtime-core/src/renderer.ts#L1808)），前 `commonLength` 个逐位 patch，多的删（[`packages/runtime-core/src/renderer.ts:1826`](../../../vue/packages/runtime-core/src/renderer.ts#L1826)）或补挂（[`packages/runtime-core/src/renderer.ts:1838`](../../../vue/packages/runtime-core/src/renderer.ts#L1838)）。**就地复用错节点的原因**：它把"第 i 个旧节点"和"第 i 个新节点"当成同一个逻辑实体。列表头部插入一项时，`c1[0]` 是 A 而 `c2[0]` 是新项 X，于是 X 拿到的 `el`/组件实例是 A 的，全部内容整体错位一格；如果子节点是有状态组件，还会连带把组件内部状态（输入框光标、滚动位置、动画进度）搬到了错误的项上。所以只要列表可能增删/重排，**必须给 key**，或者让编译器产出 `UNKEYED_FRAGMENT` 的 v-for 只用于纯静态、无状态列表。这也是"用 index 当 key"依然是错的根本原因——下标在增删时本就不稳定。

### ⑥ block tree 定向 diff

`patchBlockChildren`（[`packages/runtime-core/src/renderer.ts:997`](../../../vue/packages/runtime-core/src/renderer.ts#L997)）只做一件事：按下标并行遍历 `oldChildren[i]` / `newChildren[i]`，对每一对调 `patch(..., optimized = true)`（[`packages/runtime-core/src/renderer.ts:1029`](../../../vue/packages/runtime-core/src/renderer.ts#L1029)）。**它不做增删判断**，因为 block 的语义就是"同一 block 内动态节点数量与顺序稳定"，数量变了会在 `patchElement` 第 4 步被强制退化。

真正的巧思在 container 推导（[`packages/runtime-core/src/renderer.ts:1011`](../../../vue/packages/runtime-core/src/renderer.ts#L1011)）：默认直接用 `fallbackContainer`（即当前元素），避免一次 `hostParentNode` DOM 调用；只有三种情况才真去查父节点——旧节点是 Fragment（它要把自己的 children 移出去）、新旧类型不同（会被整体替换，得插到父级）、旧节点是 COMPONENT/TELEPORT/SUSPENSE（子树可能在别处）。另外 `oldVNode.el || resolveAsyncComponentPlaceholder(oldVNode)` 处理"异步 setup 还没解析完、只有占位注释"的情况。

dev 下每次 block patch 后还会调 `traverseStaticChildren`（[`packages/runtime-core/src/renderer.ts:2590`](../../../vue/packages/runtime-core/src/renderer.ts#L2590)）：把 `c1.el` 抄给 patchFlag ≤ 0 的静态子节点，否则 HMR 全量更新时找不到元素。生产构建里这条路径被 `__DEV__` 摇掉。

### ⑦ 卸载与移动（必答 9/10）

`move`（[`packages/runtime-core/src/renderer.ts:2097`](../../../vue/packages/runtime-core/src/renderer.ts#L2097)）先按 shapeFlag 分流：COMPONENT → 递归移 `subTree`；SUSPENSE / TELEPORT → 交给各自的 `move`；Fragment → 先插起始锚点、递归移每个 child、再插结束锚点（[`packages/runtime-core/src/renderer.ts:2120`](../../../vue/packages/runtime-core/src/renderer.ts#L2120)）；Static → `moveStaticNode`（[`packages/runtime-core/src/renderer.ts:2129`](../../../vue/packages/runtime-core/src/renderer.ts#L2129)）。只有单节点且 `moveType !== REORDER && ELEMENT && transition` 时才走 transition 的 `beforeEnter`/`enter` 或 `leave` 分支，其余直接 `hostInsert(el, container, anchor)`（[`packages/runtime-core/src/renderer.ts:2186`](../../../vue/packages/runtime-core/src/renderer.ts#L2186)）。**`REORDER` 明确跳过 transition**：列表重排不是"进入/离开"，不该触发动画。

`unmount`（[`packages/runtime-core/src/renderer.ts:2190`](../../../vue/packages/runtime-core/src/renderer.ts#L2190)）的顺序：

1. `patchFlag === BAIL` 或 `dynamicChildren.hasOnce` 时把 `optimized` 打回 false（[`packages/runtime-core/src/renderer.ts:2210`](../../../vue/packages/runtime-core/src/renderer.ts#L2210)）。
2. 解 ref（包在 `pauseTracking`/`resetTracking` 里）。
3. 清 `renderCache[cacheIndex]`（v-memo 缓存失效）。
4. KeepAlive：`COMPONENT_SHOULD_KEEP_ALIVE` 且 `deactivate` 返回 true 就**直接 return**，不真删。
5. `onVnodeBeforeUnmount`（[`packages/runtime-core/src/renderer.ts:2243`](../../../vue/packages/runtime-core/src/renderer.ts#L2243)）→ 组件走 `unmountComponent`，否则先看 SUSPENSE（提前 return），再 `ELEMENT && dirs` 时调指令 `beforeUnmount`（[`packages/runtime-core/src/renderer.ts:2256`](../../../vue/packages/runtime-core/src/renderer.ts#L2256)）。
6. TELEPORT 交给 `TeleportImpl.remove`；否则若 `dynamicChildren` 且不是 `hasOnce`、且（不是 Fragment 或 是 `STABLE_FRAGMENT`）→ **只卸载动态子节点**（[`packages/runtime-core/src/renderer.ts:2268`](../../../vue/packages/runtime-core/src/renderer.ts#L2268)）。`hasOnce` 的排除是必须的：v-once 里的组件若被跳过就永远卸不掉。
7. 再退一级：Fragment 且 `KEYED/UNKEYED_FRAGMENT`，或 `!optimized && ARRAY_CHILDREN` → `unmountChildren`（[`packages/runtime-core/src/renderer.ts:2288`](../../../vue/packages/runtime-core/src/renderer.ts#L2288)）。
8. `doRemove` 时 `remove(vnode)`（[`packages/runtime-core/src/renderer.ts:2297`](../../../vue/packages/runtime-core/src/renderer.ts#L2297)）。
9. `onVnodeUnmounted` / 指令 `unmounted` / v-memo 的 `el = null` 全部进 post 队列（[`packages/runtime-core/src/renderer.ts:2313`](../../../vue/packages/runtime-core/src/renderer.ts#L2313)）。

**指令钩子时机**：`beforeUnmount` 在递归卸载子节点**之前**同步调用，`unmounted` 在所有 DOM 移除完成后、于 post flush 里调用。`remove`（[`packages/runtime-core/src/renderer.ts:2324`](../../../vue/packages/runtime-core/src/renderer.ts#L2324)）自己再分三路：Fragment 无 transition → `removeFragment`；Static → `removeStaticNode`；其余按 transition 决定 `leave` 还是直接删。

**`removeFragment` 为什么要遍历**（[`packages/runtime-core/src/renderer.ts:2376`](../../../vue/packages/runtime-core/src/renderer.ts#L2376)）：Fragment vnode 的 `el` 只是一个空的文本起始锚点，`anchor` 是结束锚点，中间夹着 N 个真实节点，DOM 层面没有"一个节点代表整个 Fragment"这种东西可删。所以只能从 `cur` 沿 `hostNextSibling` 一路走到 `end`，逐个 `hostRemove`。注释也点出"Fragment 的子节点不能有 transition"，因此不需要逐个走 leave。

`Static` 的四个分支（必答 10）：

| 分支 | 位置 | 解决什么 |
| --- | --- | --- |
| `mountStaticNode` | [`packages/runtime-core/src/renderer.ts:550`](../../../vue/packages/runtime-core/src/renderer.ts#L550) | 一次性把整段 HTML 字符串交给 `hostInsertStaticContent`，返回 `[start, end]` 两个锚点写回 `vnode.el`/`vnode.anchor`，**不逐个建 vnode** |
| `patchStaticNode` | [`packages/runtime-core/src/renderer.ts:571`](../../../vue/packages/runtime-core/src/renderer.ts#L571) | 只有 dev HMR 会走到：内容变了就删旧插新，没变就继承 el；生产构建里这个分支不可达 |
| `moveStaticNode` | [`packages/runtime-core/src/renderer.ts:595`](../../../vue/packages/runtime-core/src/renderer.ts#L595) | 与 `removeFragment` 同构的区间遍历，把 `el..anchor` 整段搬到新位置 |
| `removeStaticNode` | [`packages/runtime-core/src/renderer.ts:609`](../../../vue/packages/runtime-core/src/renderer.ts#L609) | 同样区间遍历删除，且必须删到 `anchor` 为止 |

它对应编译器侧的 `stringifyStatic`：当一段静态内容达到阈值，`createStaticVNode(html, count)` 调用就被生成（[`packages/compiler-dom/src/transforms/stringifyStatic.ts:101`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L101)，对应运行时 [`packages/runtime-core/src/vnode.ts:786`](../../../vue/packages/runtime-core/src/vnode.ts#L786)），`staticCount` 记节点数供 hydration 用。而 `cacheStatic`（[`packages/compiler-core/src/transforms/cacheStatic.ts:40`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L40)）负责给可缓存的元素/文本打 `PatchFlags.CACHED`（[`packages/compiler-core/src/transforms/cacheStatic.ts:83`](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L83)），让它们既不进 `dynamicChildren` 也不会被 patch。两者的收益都是"一串 DOM 只花一次 innerHTML/cloneNode 的钱"：[`packages/runtime-dom/src/nodeOps.ts:99`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99) 的 `insertStaticContent` 在 `start === end || start.nextSibling` 成立时会走 `cloneNode(true)` 的缓存路径。

## 4. 关键数据结构 / vnode 模型

`VNode` 接口声明在 [`packages/runtime-core/src/vnode.ts:149`](../../../vue/packages/runtime-core/src/vnode.ts#L149)，字段分五组：

| 字段 | 位置 | 作用 |
| --- | --- | --- |
| `__v_isVNode` | [`packages/runtime-core/src/vnode.ts:157`](../../../vue/packages/runtime-core/src/vnode.ts#L157) | `isVNode` 的判据（[`packages/runtime-core/src/vnode.ts:376`](../../../vue/packages/runtime-core/src/vnode.ts#L376)），同时让 `reactive()` 跳过代理 |
| `props` | [`packages/runtime-core/src/vnode.ts:165`](../../../vue/packages/runtime-core/src/vnode.ts#L165) | 原始 props，`key`/`ref` 已在此被剥出 |
| `key` | [`packages/runtime-core/src/vnode.ts:166`](../../../vue/packages/runtime-core/src/vnode.ts#L166) | `isSameVNodeType` 的第二判据，决定复用还是重建 |
| `ref` | [`packages/runtime-core/src/vnode.ts:167`](../../../vue/packages/runtime-core/src/vnode.ts#L167) | 归一化后的 ref，`patch` 末尾统一 `setRef` |
| `scopeId` / `slotScopeIds` | [`packages/runtime-core/src/vnode.ts:172`](../../../vue/packages/runtime-core/src/vnode.ts#L172) | scoped CSS 的 `data-v-xxx`，由 `setScopeId` 消费 |
| `children` | [`packages/runtime-core/src/vnode.ts:181`](../../../vue/packages/runtime-core/src/vnode.ts#L181) | string / VNode[] / 插槽对象，形态由 shapeFlag 声明 |
| `component` / `suspense` | [`packages/runtime-core/src/vnode.ts:182`](../../../vue/packages/runtime-core/src/vnode.ts#L182) | 反向指针，`move`/`unmount` 靠它直达实例与边界 |
| `dirs` / `transition` | [`packages/runtime-core/src/vnode.ts:183`](../../../vue/packages/runtime-core/src/vnode.ts#L183) | 指令绑定与过渡钩子，renderer 只负责在正确时机 invoke |
| `el` / `anchor` | [`packages/runtime-core/src/vnode.ts:187`](../../../vue/packages/runtime-core/src/vnode.ts#L187) | 宿主节点；Fragment 用一对空文本锚点界定区间 |
| `placeholder` | [`packages/runtime-core/src/vnode.ts:188`](../../../vue/packages/runtime-core/src/vnode.ts#L188) | 异步组件未解析时的占位注释，patchBlockChildren 要回退到它 |
| `staticCount` | [`packages/runtime-core/src/vnode.ts:197`](../../../vue/packages/runtime-core/src/vnode.ts#L197) | Static vnode 里包含的 DOM 节点数，hydration 用 |
| `shapeFlag` | [`packages/runtime-core/src/vnode.ts:211`](../../../vue/packages/runtime-core/src/vnode.ts#L211) | 见下方位表，**patch 分发的第一判据** |
| `patchFlag` | [`packages/runtime-core/src/vnode.ts:212`](../../../vue/packages/runtime-core/src/vnode.ts#L212) | 见下方位表，**快速路径的承诺** |
| `dynamicProps` | [`packages/runtime-core/src/vnode.ts:216`](../../../vue/packages/runtime-core/src/vnode.ts#L216) | `PROPS` 分支的白名单 |
| `dynamicChildren` | [`packages/runtime-core/src/vnode.ts:220`](../../../vue/packages/runtime-core/src/vnode.ts#L220) | block 的动态节点清单，`hasOnce` 是它的额外标记位 |
| `appContext` | [`packages/runtime-core/src/vnode.ts:223`](../../../vue/packages/runtime-core/src/vnode.ts#L223) | 应用级上下文（全局组件、指令、错误处理） |
| `ctx` / `memo` / `cacheIndex` | [`packages/runtime-core/src/vnode.ts:228`](../../../vue/packages/runtime-core/src/vnode.ts#L228) | 词法作用域属主、v-memo 缓存与失效下标 |

`ShapeFlags` 完整位表（[`packages/shared/src/shapeFlags.ts:1`](../../../vue/packages/shared/src/shapeFlags.ts#L1)），消费点几乎全在 `patch` 与 `mountElement`/`patchChildren`：

| 位 | 值 | 含义 | 主要消费点 |
| --- | --- | --- | --- |
| `ELEMENT` | 1 | 普通元素 | [`packages/runtime-core/src/renderer.ts:454`](../../../vue/packages/runtime-core/src/renderer.ts#L454) |
| `FUNCTIONAL_COMPONENT` | 2 | 函数式组件 | 编码于 [`packages/runtime-core/src/vnode.ts:639`](../../../vue/packages/runtime-core/src/vnode.ts#L639)，分发时并入 `COMPONENT` 掩码 |
| `STATEFUL_COMPONENT` | 4 | 有状态组件 | 编码于 [`packages/runtime-core/src/vnode.ts:637`](../../../vue/packages/runtime-core/src/vnode.ts#L637)，分发经 `COMPONENT` 掩码 |
| `TEXT_CHILDREN` | 8 | children 是字符串 | [`packages/runtime-core/src/renderer.ts:696`](../../../vue/packages/runtime-core/src/renderer.ts#L696) |
| `ARRAY_CHILDREN` | 16 | children 是 vnode 数组 | [`packages/runtime-core/src/renderer.ts:698`](../../../vue/packages/runtime-core/src/renderer.ts#L698) |
| `SLOTS_CHILDREN` | 32 | children 是插槽对象 | 组件侧（FLOW-05）消费 |
| `TELEPORT` | 64 | Teleport | [`packages/runtime-core/src/renderer.ts:478`](../../../vue/packages/runtime-core/src/renderer.ts#L478) |
| `SUSPENSE` | 128 | Suspense | [`packages/runtime-core/src/renderer.ts:491`](../../../vue/packages/runtime-core/src/renderer.ts#L491) |
| `COMPONENT_SHOULD_KEEP_ALIVE` | 256 | 卸载时先问 KeepAlive | [`packages/runtime-core/src/renderer.ts:2231`](../../../vue/packages/runtime-core/src/renderer.ts#L2231) |
| `COMPONENT_KEPT_ALIVE` | 512 | 复用时走 activate | [`packages/runtime-core/src/renderer.ts:1202`](../../../vue/packages/runtime-core/src/renderer.ts#L1202) |
| `COMPONENT` | 2 \| 4 | 两位掩码 | [`packages/runtime-core/src/renderer.ts:466`](../../../vue/packages/runtime-core/src/renderer.ts#L466) |

`PatchFlags` 完整位表（[`packages/shared/src/patchFlags.ts:19`](../../../vue/packages/shared/src/patchFlags.ts#L19)）与**在本文件里的实际消费点**（只有被 renderer 读的才算消费，产出在 FLOW-03）：

| 位 | 值 | 消费点 |
| --- | --- | --- |
| `TEXT` | 1 | [`packages/runtime-core/src/renderer.ts:978`](../../../vue/packages/runtime-core/src/renderer.ts#L978) |
| `CLASS` | 2 | [`packages/runtime-core/src/renderer.ts:943`](../../../vue/packages/runtime-core/src/renderer.ts#L943) |
| `STYLE` | 4 | [`packages/runtime-core/src/renderer.ts:951`](../../../vue/packages/runtime-core/src/renderer.ts#L951) |
| `PROPS` | 8 | [`packages/runtime-core/src/renderer.ts:961`](../../../vue/packages/runtime-core/src/renderer.ts#L961) |
| `FULL_PROPS` | 16 | [`packages/runtime-core/src/renderer.ts:937`](../../../vue/packages/runtime-core/src/renderer.ts#L937) |
| `NEED_HYDRATION` | 32 | 不进 `dynamicChildren` 的例外（[`packages/runtime-core/src/vnode.ts:536`](../../../vue/packages/runtime-core/src/vnode.ts#L536)） |
| `STABLE_FRAGMENT` | 64 | [`packages/runtime-core/src/renderer.ts:1138`](../../../vue/packages/runtime-core/src/renderer.ts#L1138) |
| `KEYED_FRAGMENT` | 128 | [`packages/runtime-core/src/renderer.ts:1709`](../../../vue/packages/runtime-core/src/renderer.ts#L1709) |
| `UNKEYED_FRAGMENT` | 256 | [`packages/runtime-core/src/renderer.ts:1724`](../../../vue/packages/runtime-core/src/renderer.ts#L1724) |
| `NEED_PATCH` | 512 | 由指令/transition 侧消费，renderer 本文件不读 |
| `DYNAMIC_SLOTS` | 1024 | 组件侧（FLOW-05）消费 |
| `DEV_ROOT_FRAGMENT` | 2048 | dev 根 fragment 强制全量（[`packages/runtime-core/src/renderer.ts:1100`](../../../vue/packages/runtime-core/src/renderer.ts#L1100)） |
| `CACHED` | -1 | `cloneIfMounted` 据此判定可复用（[`packages/runtime-core/src/vnode.ts:835`](../../../vue/packages/runtime-core/src/vnode.ts#L835)） |
| `BAIL` | -2 | 退出优化模式（[`packages/runtime-core/src/renderer.ts:407`](../../../vue/packages/runtime-core/src/renderer.ts#L407)） |

`h` 的返回、`createTextVNode`（[`packages/runtime-core/src/vnode.ts:779`](../../../vue/packages/runtime-core/src/vnode.ts#L779)）、`createCommentVNode`（[`packages/runtime-core/src/vnode.ts:800`](../../../vue/packages/runtime-core/src/vnode.ts#L800)）、`createStaticVNode`（[`packages/runtime-core/src/vnode.ts:786`](../../../vue/packages/runtime-core/src/vnode.ts#L786)）都是对 `createVNode` 的薄包装，差别只在 `type` 与 `staticCount`。

## 5. 排查手段

### host 能力契约

想知道 renderer 到底要求宿主提供什么，读 `packages/runtime-test/src/nodeOps.ts` 比读 DOM 实现更清楚——它是纯内存实现，263 行，每个函数只维护 `children` 数组与 `parentNode`：

| 能力 | 位置 | 契约要点 |
| --- | --- | --- |
| `insert` | [packages/runtime-test/src/nodeOps.ts:140](../../../vue/packages/runtime-test/src/nodeOps.ts#L140) | 挂到 `ref` 之前，`ref` 为 null 则 append；实现里会先 `remove(child, false)` 再从父节点移除一次，说明 renderer 允许"重复插入已挂载节点"（move 就靠这个） |
| `remove` | [packages/runtime-test/src/nodeOps.ts:173](../../../vue/packages/runtime-test/src/nodeOps.ts#L173) | 必须能从 `parentNode` 反查并摘除，找不到就抛错 |
| `createElement` | [packages/runtime-test/src/nodeOps.ts:74](../../../vue/packages/runtime-test/src/nodeOps.ts#L74) | 只按 tag 建节点，不处理 namespace（DOM 实现在 FLOW-06） |
| `createText` / `setText` | [packages/runtime-test/src/nodeOps.ts:95](../../../vue/packages/runtime-test/src/nodeOps.ts#L95) | 文本节点必须能被 `setText`（[`packages/runtime-test/src/nodeOps.ts:131`](../../../vue/packages/runtime-test/src/nodeOps.ts#L131)）原地改 |
| `createComment` | [packages/runtime-test/src/nodeOps.ts:113](../../../vue/packages/runtime-test/src/nodeOps.ts#L113) | Comment 用于占位（v-if 空分支、异步组件、Fragment 锚点） |
| `setElementText` | [packages/runtime-test/src/nodeOps.ts:195](../../../vue/packages/runtime-test/src/nodeOps.ts#L195) | 整体替换元素文本，用于 `TEXT_CHILDREN` 与清空 |
| `parentNode` / `nextSibling` | [packages/runtime-test/src/nodeOps.ts:218](../../../vue/packages/runtime-test/src/nodeOps.ts#L218) | 前者只在 `patchBlockChildren` 推导 container 与 `remove` 兜底时用；后者（[`packages/runtime-test/src/nodeOps.ts:222`](../../../vue/packages/runtime-test/src/nodeOps.ts#L222)）是 Fragment 区间遍历与 `getNextHostNode` 的唯一手段 |
| `querySelector` / `setScopeId` | [packages/runtime-test/src/nodeOps.ts:231](../../../vue/packages/runtime-test/src/nodeOps.ts#L231) | 前者可选、仅 hydration 用；后者（[`packages/runtime-test/src/nodeOps.ts:235`](../../../vue/packages/runtime-test/src/nodeOps.ts#L235)）可选，renderer 侧默认 `NOOP`（[`packages/runtime-core/src/renderer.ts:379`](../../../vue/packages/runtime-core/src/renderer.ts#L379)） |

注意这份实现**没有** `insertStaticContent`、也没有 `cloneNode`（[`packages/runtime-test/src/nodeOps.ts:239`](../../../vue/packages/runtime-test/src/nodeOps.ts#L239) 只列了 11 个键）。这正是 `mountStaticNode` 能写 `hostInsertStaticContent!` 非空断言的原因：Static vnode 只可能来自 compiler-dom + runtime-dom 组合（[`packages/runtime-core/src/renderer.ts:556`](../../../vue/packages/runtime-core/src/renderer.ts#L556) 的注释明说了这点）。反过来说，**自定义 renderer 若想支持 Static，必须自己提供 `insertStaticContent`**，否则运行到 `mountStaticNode` 会 NPE。

### 现象 → 代码

**列表重排后 DOM 错乱**：分三种，别混：

1. 顺序错、内容错位到别的项 → 没有 key 或用了 index 当 key，走的是 `patchUnkeyedChildren`（[`packages/runtime-core/src/renderer.ts:1793`](../../../vue/packages/runtime-core/src/renderer.ts#L1793)）的下标对齐；或者虽然有 key，但 key 在旧/新两侧不相等（`isSameVNodeType` 返回 false），走了整树 unmount+mount，动画与组件状态全丢。
2. 顺序对但元素"闪一下"或过渡不触发 → 检查是不是 `move` 走了 `REORDER` 分支（[`packages/runtime-core/src/renderer.ts:2087`](../../../vue/packages/runtime-core/src/renderer.ts#L2087)），`MoveType.REORDER` 按设计跳过 transition（[`packages/runtime-core/src/renderer.ts:2136`](../../../vue/packages/runtime-core/src/renderer.ts#L2136)）。
3. 只在列表中间插入时错 → 5.2 里无 key 节点的"线性找第一个未认领同类节点"（[`packages/runtime-core/src/renderer.ts:2020`](../../../vue/packages/runtime-core/src/renderer.ts#L2020)）会按顺序硬配，配错就错位。dev 下应先看有没有 `Duplicate keys found during update` 警告（[`packages/runtime-core/src/renderer.ts:1981`](../../../vue/packages/runtime-core/src/renderer.ts#L1981)）。

**组件不更新**：按这个顺序查：

1. `shouldUpdateComponent`（[`packages/runtime-core/src/componentRenderUtils.ts:374`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L374)）返回 false 时 `updateComponent` 只搬运 el 与 vnode，不跑 render（[`packages/runtime-core/src/renderer.ts:1339`](../../../vue/packages/runtime-core/src/renderer.ts#L1339)）。触发条件通常是 props/slots 没变，但父组件又确实重新渲染了。
2. `instance.update()` 根本没被调用（[`packages/runtime-core/src/renderer.ts:1337`](../../../vue/packages/runtime-core/src/renderer.ts#L1337)）→ 上游是调度器没入队（FLOW-02），或响应式依赖没收集到（FLOW-01）。
3. 更新跑了但 DOM 没变 → 大概率是 `patchElement` 走了 `dynamicChildren` 快速路径，而这批动态节点清单是错的（手写 render 却没走 `BAIL`、或自己拼了 `dynamicChildren`）。最快的验证：临时把 `optimized` 强制为 false，看是否恢复正常。

### 断点建议
- [`packages/runtime-core/src/renderer.ts:401`](../../../vue/packages/runtime-core/src/renderer.ts#L401)：每一次"类型不同→整树重建"都会停在这里，是排查"组件莫名重新挂载"的第一现场。
- [`packages/runtime-core/src/renderer.ts:889`](../../../vue/packages/runtime-core/src/renderer.ts#L889)：`patchFlag` 被强制清零的那一行，说明 block 元数据不稳定，是"快速路径失效"的元凶告示牌。
- [`packages/runtime-core/src/renderer.ts:2033`](../../../vue/packages/runtime-core/src/renderer.ts#L2033)：`newIndexToOldIndexMap` 的写入点，watch 这个数组就能看出重排的真实映射。
- [`packages/runtime-core/src/renderer.ts:2088`](../../../vue/packages/runtime-core/src/renderer.ts#L2088)：每一次 `move`，配合 `MoveType` 判断是重排还是进入/离开。
- 在 [`packages/runtime-test/src/nodeOps.ts:60`](../../../vue/packages/runtime-test/src/nodeOps.ts#L60) 的 `logNodeOp` 上打断点，能把 renderer 对宿主的全部调用录成序列（`dumpOps` 取出），这是"renderer 到底做了什么"最客观的证据。

## 6. 与其他流程的衔接

**`H-SCHED-TO-RENDER`（in，FLOW-02）**：调度器侧 `queueJob`（[`packages/runtime-core/src/scheduler.ts:110`](../../../vue/packages/runtime-core/src/scheduler.ts#L110)）把组件 job 入队，`flushJobs`（[`packages/runtime-core/src/scheduler.ts:283`](../../../vue/packages/runtime-core/src/scheduler.ts#L283)）按 id 排序执行；job 本体就是组件的 `effect.run`，在 `setupRenderEffect` 里被赋给 `instance.update`（[`packages/runtime-core/src/renderer.ts:1650`](../../../vue/packages/runtime-core/src/renderer.ts#L1650)）。真正进 renderer 的那一步是 `updateComponent` 里的 `instance.update()`（[`packages/runtime-core/src/renderer.ts:1337`](../../../vue/packages/runtime-core/src/renderer.ts#L1337)），它跑完 `componentUpdateFn` 后调 `patch(prevTree, nextTree)`。本文件对外只暴露 `render`、`hydrate`、`createApp` 三者，**没有**任何反向调用调度器的入口，唯一的耦合点是 `queuePostRenderEffect`（[`packages/runtime-core/src/renderer.ts:298`](../../../vue/packages/runtime-core/src/renderer.ts#L298)）把 mounted/updated/unmounted 钩子交给 post 队列。

**`H-COMPILE-TO-RENDER`（in，FLOW-03）**：编译器产出三类东西被本文件消费——`PatchFlags` 常量值（枚举定义在 [`packages/shared/src/patchFlags.ts:19`](../../../vue/packages/shared/src/patchFlags.ts#L19)；编译器把它写进产物时只做 dev 注释展开，见 [`packages/compiler-core/src/codegen.ts:831-845`](../../../vue/packages/compiler-core/src/codegen.ts#L831-L845)）、`createElementVNode` 调用（对应 [`packages/runtime-core/src/vnode.ts:549`](../../../vue/packages/runtime-core/src/vnode.ts#L549) 的别名导出，生成侧见 [`packages/compiler-core/src/codegen.ts:858-866`](../../../vue/packages/compiler-core/src/codegen.ts#L858-L866)（`callHelper` 由 `getVNodeHelper` 选出 `CREATE_ELEMENT_VNODE`））、以及 block 结构（`openBlock`/`createBlock`，生成期由 `cacheStatic` 打 `CACHED`，运行期收集在 [`packages/runtime-core/src/vnode.ts:523`](../../../vue/packages/runtime-core/src/vnode.ts#L523)）。**约定**：`patchFlag > 0` 就是编译器在担保"该节点结构位置固定、只有 flag 标出的部分会变"，renderer 全盘信任；一旦用户手工介入（`cloneVNode`、手写 render、`renderSlot` 拿到非编译器 slot），必须用 `PatchFlags.BAIL`（[`packages/runtime-core/src/vnode.ts:597`](../../../vue/packages/runtime-core/src/vnode.ts#L597)）明示，否则会拿到错误结果。

**`H-RENDER-TO-COMPONENT`（out，FLOW-05）**：`patch` 命中 `ShapeFlags.COMPONENT` 后调 `processComponent`（[`packages/runtime-core/src/renderer.ts:1189`](../../../vue/packages/runtime-core/src/renderer.ts#L1189)），它只做三件事：把 `slotScopeIds` 写进 vnode、`COMPONENT_KEPT_ALIVE` 时交给 KeepAlive 的 `activate`（[`packages/runtime-core/src/renderer.ts:1202`](../../../vue/packages/runtime-core/src/renderer.ts#L1202)）、否则 mount 走 `mountComponent`（[`packages/runtime-core/src/renderer.ts:1211`](../../../vue/packages/runtime-core/src/renderer.ts#L1211)）/ update 走 `updateComponent`（[`packages/runtime-core/src/renderer.ts:1222`](../../../vue/packages/runtime-core/src/renderer.ts#L1222)）。`mountComponent` 的第一件事是 `createComponentInstance`（[`packages/runtime-core/src/renderer.ts:1241`](../../../vue/packages/runtime-core/src/renderer.ts#L1241)），**从这一行往后全部归 FLOW-05**。本文件只保证三件事：vnode 上留好了 `component` 反向指针、`parentComponent`/`parentSuspense` 两个上下文参数一路透传、以及 `ref` 的统一设置点在 `patch` 末尾（[`packages/runtime-core/src/renderer.ts:510`](../../../vue/packages/runtime-core/src/renderer.ts#L510)）。

**`H-RENDER-TO-DOM`（out，FLOW-06）**：renderer 在 `baseCreateRenderer` 开头把 12 个 host 能力一次性解构进闭包（[`packages/runtime-core/src/renderer.ts:368`](../../../vue/packages/runtime-core/src/renderer.ts#L368)），全部接口声明在 `RendererOptions`（[`packages/runtime-core/src/renderer.ts:119`](../../../vue/packages/runtime-core/src/renderer.ts#L119)）。**边界就在解构这一行**：闭包里所有 `hostXxx(...)` 都是调用点，具体实现（属性怎么设、class 怎么归一、事件怎么带 `_vts` 时间戳）一律在 runtime-dom。契约见第 5 节的 host 能力表。特别注意 `patchProp` 的签名带 `namespace` 与 `parentComponent` 两个透传参数（[`packages/runtime-core/src/renderer.ts:123`](../../../vue/packages/runtime-core/src/renderer.ts#L123)），FLOW-06 需要据此处理 SVG 属性名与 `v-model` 的组件上下文。

**`H-RENDER-TO-SSR`（out，FLOW-08）**：服务端不执行 `patch`，但消费**同一份 vnode 树**：`type` 决定标签/组件、`shapeFlag` 决定 children 是文本还是数组、`props` 决定属性、`patchFlag` 无意义（服务端只渲染一次）、`dynamicChildren` 也无意义。所以本文件给 SSR 的承诺是"vnode 的字段语义"，而不是"renderer 的行为"。反向的 `H-SSR-TO-HYDRATE` 是 FLOW-08 → FLOW-06，本文件不参与——但注意 `Static`/`staticCount`（[`packages/runtime-core/src/vnode.ts:197`](../../../vue/packages/runtime-core/src/vnode.ts#L197)）与 `insertStaticContent` 的 `start`/`end` 参数（[`packages/runtime-core/src/renderer.ts:148`](../../../vue/packages/runtime-core/src/renderer.ts#L148)）就是为 hydration 复用 DOM 而设计的接口。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export interface RendererOptions` | [packages/runtime-core/src/renderer.ts:119](../../../vue/packages/runtime-core/src/renderer.ts#L119) | 宿主能力契约，12 个可选/必需成员 |
| `export enum MoveType` | [packages/runtime-core/src/renderer.ts:292](../../../vue/packages/runtime-core/src/renderer.ts#L292) | ENTER / LEAVE / REORDER，REORDER 跳过 transition |
| `export const queuePostRenderEffect` | [packages/runtime-core/src/renderer.ts:298](../../../vue/packages/runtime-core/src/renderer.ts#L298) | mounted/updated/unmounted 的延后统一出口 |
| `export function createRenderer` | [packages/runtime-core/src/renderer.ts:324](../../../vue/packages/runtime-core/src/renderer.ts#L324) | 渲染器工厂，返回 render / createApp |
| `function baseCreateRenderer` | [packages/runtime-core/src/renderer.ts:341](../../../vue/packages/runtime-core/src/renderer.ts#L341) | 真正的实现，所有 patch 系列函数都在这个闭包里 |
| `const { insert: hostInsert` | [packages/runtime-core/src/renderer.ts:369](../../../vue/packages/runtime-core/src/renderer.ts#L369) | host 能力解构起点，H-RENDER-TO-DOM 的边界 |
| `const patch: PatchFn` | [packages/runtime-core/src/renderer.ts:385](../../../vue/packages/runtime-core/src/renderer.ts#L385) | 主干分发函数 |
| `optimized = __DEV__ && isHmrUpdating ? false : !!n2.dynamicChildren` | [packages/runtime-core/src/renderer.ts:394](../../../vue/packages/runtime-core/src/renderer.ts#L394) | optimized 默认值来自 dynamicChildren |
| `if (n1 === n2)` | [packages/runtime-core/src/renderer.ts:396](../../../vue/packages/runtime-core/src/renderer.ts#L396) | 早退分支一：同引用直接返回 |
| `if (n1 && !isSameVNodeType(n1, n2))` | [packages/runtime-core/src/renderer.ts:401](../../../vue/packages/runtime-core/src/renderer.ts#L401) | 早退分支二：类型/key 变了先取锚点再卸载 |
| `const anchor = getNextHostNode(n1)` | [packages/runtime-core/src/renderer.ts:402](../../../vue/packages/runtime-core/src/renderer.ts#L402) | 必须在 unmount 之前取后继节点 |
| `if (n2.patchFlag === PatchFlags.BAIL)` | [packages/runtime-core/src/renderer.ts:407](../../../vue/packages/runtime-core/src/renderer.ts#L407) | 清空 dynamicChildren、退出优化模式 |
| `if (n2.dynamicChildren &&` | [packages/runtime-core/src/renderer.ts:413](../../../vue/packages/runtime-core/src/renderer.ts#L413) | v-once 的 hasOnce 标记继承 |
| `switch (type)` | [packages/runtime-core/src/renderer.ts:426](../../../vue/packages/runtime-core/src/renderer.ts#L426) | 按 vnode type 的四个 Symbol 分支先行分发 |
| `const processText` | [packages/runtime-core/src/renderer.ts:517](../../../vue/packages/runtime-core/src/renderer.ts#L517) | Text 节点挂载/更新 |
| `const processCommentNode` | [packages/runtime-core/src/renderer.ts:532](../../../vue/packages/runtime-core/src/renderer.ts#L532) | Comment 只建不改，更新时仅继承 el |
| `const mountStaticNode` | [packages/runtime-core/src/renderer.ts:550](../../../vue/packages/runtime-core/src/renderer.ts#L550) | Static 分支一：整段 HTML 交给 insertStaticContent |
| `const patchStaticNode` | [packages/runtime-core/src/renderer.ts:571](../../../vue/packages/runtime-core/src/renderer.ts#L571) | Static 分支二：仅 dev HMR 可达 |
| `const moveStaticNode` | [packages/runtime-core/src/renderer.ts:595](../../../vue/packages/runtime-core/src/renderer.ts#L595) | Static 分支三：区间搬运 el..anchor |
| `const removeStaticNode` | [packages/runtime-core/src/renderer.ts:609](../../../vue/packages/runtime-core/src/renderer.ts#L609) | Static 分支四：区间删除 |
| `const processElement` | [packages/runtime-core/src/renderer.ts:619](../../../vue/packages/runtime-core/src/renderer.ts#L619) | svg/mathml namespace 改写 + mount/update 分派 |
| `const mountElement` | [packages/runtime-core/src/renderer.ts:673](../../../vue/packages/runtime-core/src/renderer.ts#L673) | 元素挂载的八步顺序 |
| `el = vnode.el = hostCreateElement(` | [packages/runtime-core/src/renderer.ts:687](../../../vue/packages/runtime-core/src/renderer.ts#L687) | 第一步：建宿主元素，透传 is 与 props |
| `if (shapeFlag & ShapeFlags.TEXT_CHILDREN)` | [packages/runtime-core/src/renderer.ts:696](../../../vue/packages/runtime-core/src/renderer.ts#L696) | children 先于 props 写，为 select value 等服务 |
| `if (dirs) {` | [packages/runtime-core/src/renderer.ts:711](../../../vue/packages/runtime-core/src/renderer.ts#L711) | 指令 created 钩子 |
| `setScopeId(el, vnode, vnode.scopeId, slotScopeIds, parentComponent)` | [packages/runtime-core/src/renderer.ts:715](../../../vue/packages/runtime-core/src/renderer.ts#L715) | scoped CSS 的 data-v-xxx 写入点 |
| `for (const key in props)` | [packages/runtime-core/src/renderer.ts:718](../../../vue/packages/runtime-core/src/renderer.ts#L718) | props 遍历，跳过 value 与保留键 |
| `if ('value' in props) {` | [packages/runtime-core/src/renderer.ts:732](../../../vue/packages/runtime-core/src/renderer.ts#L732) | value 最后单独设，顺序敏感 |
| `if (dirs) {` | [packages/runtime-core/src/renderer.ts:745](../../../vue/packages/runtime-core/src/renderer.ts#L745) | 指令 beforeMount |
| `hostInsert(el, container, anchor)` | [packages/runtime-core/src/renderer.ts:757](../../../vue/packages/runtime-core/src/renderer.ts#L757) | 插入 DOM，mountElement 的最后一步 |
| `const setScopeId = (` | [packages/runtime-core/src/renderer.ts:778](../../../vue/packages/runtime-core/src/renderer.ts#L778) | 递归继承父链 scopeId |
| `const mountChildren: MountChildrenFn` | [packages/runtime-core/src/renderer.ts:820](../../../vue/packages/runtime-core/src/renderer.ts#L820) | 递归 patch(null, child) |
| `const patchElement = (` | [packages/runtime-core/src/renderer.ts:849](../../../vue/packages/runtime-core/src/renderer.ts#L849) | 元素更新的总编排 |
| `patchFlag \|= n1.patchFlag & PatchFlags.FULL_PROPS` | [packages/runtime-core/src/renderer.ts:865](../../../vue/packages/runtime-core/src/renderer.ts#L865) | 旧 flag 的 FULL_PROPS 必须继承 |
| `if (dynamicChildren) {` | [packages/runtime-core/src/renderer.ts:903](../../../vue/packages/runtime-core/src/renderer.ts#L903) | 走 block 定向 diff |
| `} else if (!optimized) {` | [packages/runtime-core/src/renderer.ts:917](../../../vue/packages/runtime-core/src/renderer.ts#L917) | 退化为全量 patchChildren |
| `if (patchFlag > 0) {` | [packages/runtime-core/src/renderer.ts:932](../../../vue/packages/runtime-core/src/renderer.ts#L932) | props 快速路径入口 |
| `if (patchFlag & PatchFlags.CLASS)` | [packages/runtime-core/src/renderer.ts:943](../../../vue/packages/runtime-core/src/renderer.ts#L943) | CLASS 单属性快路径 |
| `if (patchFlag & PatchFlags.STYLE)` | [packages/runtime-core/src/renderer.ts:951](../../../vue/packages/runtime-core/src/renderer.ts#L951) | STYLE 交给 host 做 diff |
| `if (patchFlag & PatchFlags.PROPS)` | [packages/runtime-core/src/renderer.ts:961](../../../vue/packages/runtime-core/src/renderer.ts#L961) | 只遍历 dynamicProps |
| `if (patchFlag & PatchFlags.TEXT)` | [packages/runtime-core/src/renderer.ts:978](../../../vue/packages/runtime-core/src/renderer.ts#L978) | TEXT 单子节点快路径 |
| `const patchBlockChildren: PatchBlockChildrenFn` | [packages/runtime-core/src/renderer.ts:997](../../../vue/packages/runtime-core/src/renderer.ts#L997) | block 定向 diff，按下标并行遍历 |
| `const oldEl = oldVNode.el \|\| resolveAsyncComponentPlaceholder(oldVNode)` | [packages/runtime-core/src/renderer.ts:1011](../../../vue/packages/runtime-core/src/renderer.ts#L1011) | 异步组件占位回退 |
| `const patchProps = (` | [packages/runtime-core/src/renderer.ts:1043](../../../vue/packages/runtime-core/src/renderer.ts#L1043) | 全量 props diff：删、改、补 value |
| `const processFragment = (` | [packages/runtime-core/src/renderer.ts:1081](../../../vue/packages/runtime-core/src/renderer.ts#L1081) | Fragment 用一对空文本锚点界定区间 |
| `patchFlag & PatchFlags.STABLE_FRAGMENT` | [packages/runtime-core/src/renderer.ts:1138](../../../vue/packages/runtime-core/src/renderer.ts#L1138) | 稳定 fragment 走定向 diff |
| `const processComponent = (` | [packages/runtime-core/src/renderer.ts:1189](../../../vue/packages/runtime-core/src/renderer.ts#L1189) | H-RENDER-TO-COMPONENT 的分发点 |
| `const updateComponent = (n1: VNode, n2: VNode, optimized: boolean)` | [packages/runtime-core/src/renderer.ts:1311](../../../vue/packages/runtime-core/src/renderer.ts#L1311) | 组件更新入口，shouldUpdateComponent 裁决 |
| `instance.update()` | [packages/runtime-core/src/renderer.ts:1337](../../../vue/packages/runtime-core/src/renderer.ts#L1337) | H-SCHED-TO-RENDER 落到 renderer 的确切一行 |
| `const patchChildren: PatchChildrenFn` | [packages/runtime-core/src/renderer.ts:1691](../../../vue/packages/runtime-core/src/renderer.ts#L1691) | children 形态矩阵 + patchFlag 快路径 |
| `if (patchFlag & PatchFlags.KEYED_FRAGMENT)` | [packages/runtime-core/src/renderer.ts:1709](../../../vue/packages/runtime-core/src/renderer.ts#L1709) | KEYED_FRAGMENT 直通 patchKeyedChildren |
| `} else if (patchFlag & PatchFlags.UNKEYED_FRAGMENT)` | [packages/runtime-core/src/renderer.ts:1724](../../../vue/packages/runtime-core/src/renderer.ts#L1724) | UNKEYED_FRAGMENT 直通 patchUnkeyedChildren |
| `const patchUnkeyedChildren = (` | [packages/runtime-core/src/renderer.ts:1793](../../../vue/packages/runtime-core/src/renderer.ts#L1793) | 就地复用：按下标对齐 |
| `const commonLength = Math.min(oldLength, newLength)` | [packages/runtime-core/src/renderer.ts:1808](../../../vue/packages/runtime-core/src/renderer.ts#L1808) | 无 key 复用的边界 |
| `const patchKeyedChildren = (` | [packages/runtime-core/src/renderer.ts:1853](../../../vue/packages/runtime-core/src/renderer.ts#L1853) | 五步 diff 主体 |
| `// 1. sync from start` | [packages/runtime-core/src/renderer.ts:1869](../../../vue/packages/runtime-core/src/renderer.ts#L1869) | 第一步：前序同步 |
| `// 2. sync from end` | [packages/runtime-core/src/renderer.ts:1895](../../../vue/packages/runtime-core/src/renderer.ts#L1895) | 第二步：后序同步 |
| `if (i > e1) {` | [packages/runtime-core/src/renderer.ts:1929](../../../vue/packages/runtime-core/src/renderer.ts#L1929) | 第三步：common sequence + mount |
| `} else if (i > e2) {` | [packages/runtime-core/src/renderer.ts:1959](../../../vue/packages/runtime-core/src/renderer.ts#L1959) | 第四步：common sequence + unmount |
| `const keyToNewIndexMap: Map<PropertyKey, number> = new Map()` | [packages/runtime-core/src/renderer.ts:1975](../../../vue/packages/runtime-core/src/renderer.ts#L1975) | 5.1 建新列表 key→index 表 |
| `const newIndexToOldIndexMap = new Array(toBePatched)` | [packages/runtime-core/src/renderer.ts:2005](../../../vue/packages/runtime-core/src/renderer.ts#L2005) | 5.2 新→旧下标映射，0 表示新增 |
| `newIndexToOldIndexMap[newIndex - s2] = i + 1` | [packages/runtime-core/src/renderer.ts:2033](../../../vue/packages/runtime-core/src/renderer.ts#L2033) | +1 偏移让 0 空出来表示"无旧对应物" |
| `const increasingNewIndexSequence = moved` | [packages/runtime-core/src/renderer.ts:2056](../../../vue/packages/runtime-core/src/renderer.ts#L2056) | 5.3 只在 moved 时求最长递增子序列 |
| `move(nextChild, container, anchor, MoveType.REORDER)` | [packages/runtime-core/src/renderer.ts:2088](../../../vue/packages/runtime-core/src/renderer.ts#L2088) | 不在稳定序列里的节点才移动 |
| `const move: MoveFn = (` | [packages/runtime-core/src/renderer.ts:2097](../../../vue/packages/runtime-core/src/renderer.ts#L2097) | 按 shapeFlag/type 分流的移动 |
| `const unmount: UnmountFn = (` | [packages/runtime-core/src/renderer.ts:2190](../../../vue/packages/runtime-core/src/renderer.ts#L2190) | 卸载主流程与指令钩子时机 |
| `const shouldInvokeDirs = shapeFlag & ShapeFlags.ELEMENT && dirs` | [packages/runtime-core/src/renderer.ts:2237](../../../vue/packages/runtime-core/src/renderer.ts#L2237) | 指令 beforeUnmount/unmounted 的前置条件 |
| `const remove: RemoveFn = vnode => {` | [packages/runtime-core/src/renderer.ts:2324](../../../vue/packages/runtime-core/src/renderer.ts#L2324) | Fragment/Static/transition 三路删除 |
| `const removeFragment = (cur: RendererNode, end: RendererNode)` | [packages/runtime-core/src/renderer.ts:2376](../../../vue/packages/runtime-core/src/renderer.ts#L2376) | 区间遍历删除，Fragment 无单一 el |
| `const unmountChildren: UnmountChildrenFn` | [packages/runtime-core/src/renderer.ts:2455](../../../vue/packages/runtime-core/src/renderer.ts#L2455) | 支持 start 偏移的批量卸载 |
| `const getNextHostNode: NextFn = vnode => {` | [packages/runtime-core/src/renderer.ts:2468](../../../vue/packages/runtime-core/src/renderer.ts#L2468) | 取真实后继节点，类型替换时的锚点来源 |
| `const render: RootRenderFunction = (vnode, container, namespace)` | [packages/runtime-core/src/renderer.ts:2483](../../../vue/packages/runtime-core/src/renderer.ts#L2483) | 根渲染入口，写回 container._vnode |
| `const internals: RendererInternals` | [packages/runtime-core/src/renderer.ts:2513](../../../vue/packages/runtime-core/src/renderer.ts#L2513) | 暴露给 Teleport/Suspense/hydration 的内部句柄 |
| `function resolveChildrenNamespace(` | [packages/runtime-core/src/renderer.ts:2541](../../../vue/packages/runtime-core/src/renderer.ts#L2541) | foreignObject / annotation-xml 的命名空间回退 |
| `export function traverseStaticChildren(` | [packages/runtime-core/src/renderer.ts:2590](../../../vue/packages/runtime-core/src/renderer.ts#L2590) | dev/HMR 下给静态子节点补 el |
| `function getSequence(arr: number[]): number[]` | [packages/runtime-core/src/renderer.ts:2633](../../../vue/packages/runtime-core/src/renderer.ts#L2633) | 最长递增子序列，手写 O(n log n) |
| `export const Fragment = Symbol.for('v-fgt')` | [packages/runtime-core/src/vnode.ts:65](../../../vue/packages/runtime-core/src/vnode.ts#L65) | Fragment 的 Symbol 类型 |
| `export const Text: unique symbol = Symbol.for('v-txt')` | [packages/runtime-core/src/vnode.ts:71](../../../vue/packages/runtime-core/src/vnode.ts#L71) | Text 的 Symbol 类型 |
| `export const Comment: unique symbol = Symbol.for('v-cmt')` | [packages/runtime-core/src/vnode.ts:72](../../../vue/packages/runtime-core/src/vnode.ts#L72) | Comment 的 Symbol 类型 |
| `export const Static: unique symbol = Symbol.for('v-stc')` | [packages/runtime-core/src/vnode.ts:73](../../../vue/packages/runtime-core/src/vnode.ts#L73) | Static 的 Symbol 类型 |
| `export interface VNode<` | [packages/runtime-core/src/vnode.ts:149](../../../vue/packages/runtime-core/src/vnode.ts#L149) | vnode 对象模型定义 |
| `export const blockStack: VNode['dynamicChildren'][] = []` | [packages/runtime-core/src/vnode.ts:253](../../../vue/packages/runtime-core/src/vnode.ts#L253) | block 栈，openBlock/closeBlock 维护 |
| `export function openBlock(disableTracking = false): void` | [packages/runtime-core/src/vnode.ts:272](../../../vue/packages/runtime-core/src/vnode.ts#L272) | 开 block；v-for fragment 传 true 关闭收集 |
| `export function setBlockTracking(value: number, inVOnce = false): void` | [packages/runtime-core/src/vnode.ts:303](../../../vue/packages/runtime-core/src/vnode.ts#L303) | 加减收集开关，负值+v-once 打 hasOnce |
| `function setupBlock(vnode: VNode)` | [packages/runtime-core/src/vnode.ts:312](../../../vue/packages/runtime-core/src/vnode.ts#L312) | 把 currentBlock 挂成 dynamicChildren 并弹栈 |
| `export function createBlock(` | [packages/runtime-core/src/vnode.ts:357](../../../vue/packages/runtime-core/src/vnode.ts#L357) | 建 block 节点 |
| `export function isSameVNodeType(n1: VNode, n2: VNode): boolean` | [packages/runtime-core/src/vnode.ts:380](../../../vue/packages/runtime-core/src/vnode.ts#L380) | 复用判据：type 与 key 都相等 |
| `return n1.type === n2.type && n1.key === n2.key` | [packages/runtime-core/src/vnode.ts:392](../../../vue/packages/runtime-core/src/vnode.ts#L392) | 判定仅此一行 |
| `function createBaseVNode(` | [packages/runtime-core/src/vnode.ts:444](../../../vue/packages/runtime-core/src/vnode.ts#L444) | vnode 字段落盘，形状固定 |
| `if (` | [packages/runtime-core/src/vnode.ts:523](../../../vue/packages/runtime-core/src/vnode.ts#L523) | block 收集条件：patchFlag>0 或组件 |
| `export { createBaseVNode as createElementVNode }` | [packages/runtime-core/src/vnode.ts:549](../../../vue/packages/runtime-core/src/vnode.ts#L549) | 编译器 _createElementVNode 的别名 |
| `export const createVNode = (` | [packages/runtime-core/src/vnode.ts:563](../../../vue/packages/runtime-core/src/vnode.ts#L563) | dev 下带参数变换的 createVNode 导出 |
| `cloned.patchFlag = PatchFlags.BAIL` | [packages/runtime-core/src/vnode.ts:597](../../../vue/packages/runtime-core/src/vnode.ts#L597) | 传入已是 vnode 时放弃优化模式 |
| `const shapeFlag = isString(type)` | [packages/runtime-core/src/vnode.ts:630](../../../vue/packages/runtime-core/src/vnode.ts#L630) | vnode 类型到 ShapeFlags 的编码 |
| `export function cloneVNode<T, U>(` | [packages/runtime-core/src/vnode.ts:676](../../../vue/packages/runtime-core/src/vnode.ts#L676) | 手工克隆，会加 FULL_PROPS |
| `export function createStaticVNode(` | [packages/runtime-core/src/vnode.ts:786](../../../vue/packages/runtime-core/src/vnode.ts#L786) | Static vnode，同时记 staticCount |
| `export function normalizeVNode(child: VNodeChild): VNode` | [packages/runtime-core/src/vnode.ts:811](../../../vue/packages/runtime-core/src/vnode.ts#L811) | 脏 children 归一化 |
| `export function cloneIfMounted(child: VNode): VNode` | [packages/runtime-core/src/vnode.ts:834](../../../vue/packages/runtime-core/src/vnode.ts#L834) | 已挂载且非 CACHED 才克隆 |
| `export function h` | [packages/runtime-core/src/h.ts:84](../../../vue/packages/runtime-core/src/h.ts#L84) | 重载声明起点，实现在 199 行 |
| `export enum ShapeFlags` | [packages/shared/src/shapeFlags.ts:1](../../../vue/packages/shared/src/shapeFlags.ts#L1) | shapeFlag 位定义 |
| `COMPONENT = ShapeFlags.STATEFUL_COMPONENT \| ShapeFlags.FUNCTIONAL_COMPONENT` | [packages/shared/src/shapeFlags.ts:12](../../../vue/packages/shared/src/shapeFlags.ts#L12) | 组件掩码由两位或成 |
| `export enum PatchFlags` | [packages/shared/src/patchFlags.ts:19](../../../vue/packages/shared/src/patchFlags.ts#L19) | patchFlag 位定义 |
| `BAIL = -2` | [packages/shared/src/patchFlags.ts:123](../../../vue/packages/shared/src/patchFlags.ts#L123) | 退出优化的哨兵值 |
| `CACHED = -1` | [packages/shared/src/patchFlags.ts:115](../../../vue/packages/shared/src/patchFlags.ts#L115) | 静态缓存标记 |
| `export const nodeOps: {` | [packages/runtime-test/src/nodeOps.ts:239](../../../vue/packages/runtime-test/src/nodeOps.ts#L239) | 纯内存宿主实现，host 能力契约的活文档 |
| `function insert(` | [packages/runtime-test/src/nodeOps.ts:140](../../../vue/packages/runtime-test/src/nodeOps.ts#L140) | ref 前插入，允许重复挂载（move 依赖） |
| `export const getGlobalThis = (): any => {` | [packages/shared/src/general.ts:195](../../../vue/packages/shared/src/general.ts#L195) | 跨环境的全局对象获取 |
| `insertStaticContent(content, parent, anchor, namespace, start, end)` | [packages/runtime-dom/src/nodeOps.ts:99](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99) | Static 内容的 DOM 实现，缓存路径用 cloneNode |
| `export function cacheStatic(root: RootNode, context: TransformContext): void` | [packages/compiler-core/src/transforms/cacheStatic.ts:40](../../../vue/packages/compiler-core/src/transforms/cacheStatic.ts#L40) | 编译期静态缓存，产出 CACHED |
| `const staticCall = createCallExpression(context.helper(CREATE_STATIC), [` | [packages/compiler-dom/src/transforms/stringifyStatic.ts:101](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L101) | 阈值命中时生成 createStaticVNode 调用 |
| `export function shouldUpdateComponent(` | [packages/runtime-core/src/componentRenderUtils.ts:374](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L374) | 组件是否真需要重渲染的裁决 |
| `export function queueJob(job: SchedulerJob): void` | [packages/runtime-core/src/scheduler.ts:110](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | H-SCHED-TO-RENDER 的入队侧 |
| `function flushJobs(seen?: CountMap): void` | [packages/runtime-core/src/scheduler.ts:283](../../../vue/packages/runtime-core/src/scheduler.ts#L283) | 队列刷新，最终执行组件 job |
| `export function flushOnAppMount(fn: () => void, minUid?: number): void` | [packages/runtime-core/src/scheduler.ts:264](../../../vue/packages/runtime-core/src/scheduler.ts#L264) | render 入口包裹，决定刷新范围 |
