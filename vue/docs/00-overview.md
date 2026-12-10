---
doc_id: FLOW-00
title: 全链路总览（编译期 → 挂载 → 更新 → DOM）
owner: lead
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "把 10 份流程文档按一次页面渲染的时间线串起来（路由文档，不产生新结论）"
scope_out:
  - "任何流程内部的论证（见各 FLOW 文档）"
entry_anchor: "createApp @ packages/runtime-dom/src/index.ts:104"
exit_anchor:  "render @ packages/runtime-core/src/renderer.ts:2483"
handoff: []
open_questions:
  - "本文为路由文档，不声明 handoff；链路锚点见 docs/INDEX.md 第二节。"
---

# Vue 3 全链路总览（00-overview）

> 本文**不产生新结论**，只做路由：把 10 份流程文档按「一次页面渲染的真实时间线」串起来，
> 每个节点标注「详见 FLOW-XX」。要看论证，请跳到对应文档。
> 源码根 `/home/edwin/SourceCode/vue`，版本 `3.5.47`。

---

## 1. 一句话总览

Vue 3 的一次「从模板到像素」可以切成**两条互不重叠的流水线**，在 vnode 这个数据结构上汇合：

- **编译期**（构建时/运行时编译）：`<template>` 字符串 → AST → 变换 → **render 函数源码**。
  这条线**完全不碰 DOM、不碰响应式、不执行用户代码**（详见 [FLOW-03](./03-compiler-pipeline.md)、[FLOW-07](./07-sfc-compiler.md)）。
- **运行期**（浏览器里）：`createApp().mount()` → 创建组件实例 → 执行 render 得到 vnode →
  `patch` 到 DOM。数据变化后，响应式系统通知 → 调度器排队 → 再跑一次 render → `patch` 增量更新
  （详见 [FLOW-04](./04-renderer-vnode.md)、[FLOW-05](./05-component-lifecycle.md)、
  [FLOW-01](./01-reactivity-system.md)、[FLOW-02](./02-scheduler-nexttick.md)、[FLOW-06](./06-runtime-dom-patch.md)）。

两条线唯一的数据契约就是 **vnode**：`type` + `props` + `children` + `shapeFlag` + `patchFlag` + `dynamicChildren`。
编译期负责把这个结构的「哪些部分会变」标注出来，运行期据此跳过不变的部分。

## 2. 全链路时序图

```mermaid
flowchart TD
  subgraph COMPILE["编译期（FLOW-03 / FLOW-07）"]
    T1["&lt;template&gt; 字符串"] --> T2["Tokenizer + baseParse<br/>产 AST"]
    T2 --> T3["transform 系列<br/>vIf/vFor/vModel/transformElement"]
    T3 --> T4["静态提升 / cacheStatic / stringifyStatic"]
    T4 --> T5["generate<br/>产 render 函数源码"]
    T5 --> T6["render 函数：<br/>_createElementBlock / _createElementVNode<br/>带 PatchFlags 与 dynamicChildren 骨架"]
  end

  subgraph MOUNT["首次挂载（FLOW-04 / FLOW-05 / FLOW-06）"]
    M1["createApp().mount()"] --> M2["createVNode(rootComponent)"]
    M2 --> M3["render(vnode, container)"]
    M3 --> M4["patch(null, vnode)"]
    M4 --> M5["processComponent<br/>createComponentInstance"]
    M5 --> M6["setupComponent<br/>props/slots/setup()"]
    M6 --> M7["setupRenderEffect<br/>执行 render → subTree"]
    M7 --> M8["patch(null, subTree)<br/>mountElement 递归"]
    M8 --> M9["hostCreateElement / hostPatchProp / hostInsert"]
    M9 --> M10["真实 DOM"]
  end

  subgraph UPDATE["数据更新（FLOW-01 / FLOW-02 / FLOW-04）"]
    U1["ref.value++ 或 reactive 属性写"] --> U2["set 拦截器 → trigger<br/>Dep.notify → Subscriber.notify"]
    U2 --> U3["ReactiveEffect.trigger<br/>→ effect.scheduler"]
    U3 --> U4["queueJob(job)<br/>按 id 插入排序"]
    U4 --> U5["resolvedPromise.then(flushJobs)<br/>本轮同步代码后的第一个微任务"]
    U5 --> U6["flushJobs：pre 队列 → main 队列 → post 队列"]
    U6 --> U7["job = effect.runIfDirty<br/>过 isDirty 闸门"]
    U7 --> U8["componentUpdateFn → patch(prevTree, nextTree)"]
    U8 --> U9["有 dynamicChildren：<br/>patchBlockChildren 只 diff 动态节点"]
    U8 --> U10["否则：patchChildren<br/>keyed 走五步 + 最长递增子序列"]
    U9 --> U11["hostPatchProp / hostInsert 增量更新 DOM"]
    U10 --> U11
  end

  T6 -.->|"H-COMPILE-TO-RENDER<br/>render 函数被组件使用"| M7
  M10 -.->|"此后 DOM 已是渲染结果"| U11
  U11 -.->|"回到稳定态，等待下一次写入"| U1
```

## 3. 按时间线分解

### 阶段 0 · 构建期：一个 `.vue` 文件变成三个模块

`compileScript` 把 `<script setup>` 重写成 `setup()`，`compileTemplate` 把 `<template>` 交给
`compiler-core` 的 `baseCompile`，`compileStyle` 处理 scoped 与 `v-bind()`。
**详见 [FLOW-07](./07-sfc-compiler.md) 第 3 节**，入口 `parse`（[`packages/compiler-sfc/src/parse.ts:107`](../../../vue/packages/compiler-sfc/src/parse.ts#L107)）。

> 这一阶段在构建时完成，产物是 JS 字符串。浏览器里可能根本不存在 compiler
> （`esm-bundler-runtime` 产物不含 compiler，见 [FLOW-09](./09-build-test-toolchain.md) 第 4 节产物矩阵）。

### 阶段 1 · 编译期：模板 → AST → render 函数

`baseCompile`（[`packages/compiler-core/src/compile.ts:67`](../../../vue/packages/compiler-core/src/compile.ts#L67)）三段式：`baseParse` → `transform` → `generate`。
核心产出不是「DOM 操作」，而是**带标注的 vnode 构造调用**：
`_createElementBlock('div', {class:...}, [...], PatchFlags.CLASS)`。
**详见 [FLOW-03](./03-compiler-pipeline.md) 第 3 节**。

一个容易误解的点：`dynamicChildren` **不是编译器生成的**。编译器只产 `openBlock()`/`createBlock()`
的调用形态，真正的 `dynamicChildren` 由运行时的 `blockStack` 在 vnode 创建时收集
（[`packages/runtime-core/src/vnode.ts:253`](../../../vue/packages/runtime-core/src/vnode.ts#L253)）。这条边界是 `H-COMPILE-TO-RENDER` 的实质。

### 阶段 2 · 启动：`createApp().mount()`

`app.mount`（[`packages/runtime-dom/src/index.ts:104`](../../../vue/packages/runtime-dom/src/index.ts#L104) 起）先做三件事：把 container 的 innerHTML
当作 template（若组件没给 render/template）、清空 container、再调 `mount(container, false, namespace)`。
真正的渲染入口是 `render`（[`packages/runtime-core/src/renderer.ts:2483`](../../../vue/packages/runtime-core/src/renderer.ts#L2483)）。
**详见 [FLOW-05](./05-component-lifecycle.md) 第 3 节**（`createAppAPI`，[`apiCreateApp.ts:253`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L253)）。

### 阶段 3 · 首次挂载：vnode 树 → DOM 树

`patch(null, vnode)` 按 `shapeFlag` 分发；命中组件走 `processComponent` → `mountComponent` →
`createComponentInstance`（[`component.ts:618`](../../../vue/packages/runtime-core/src/component.ts#L618)）→ `setupComponent` → `setupRenderEffect`；
元素走 `mountElement`（[`renderer.ts:673`](../../../vue/packages/runtime-core/src/renderer.ts#L673)），递归 children，最后一次性 `hostInsert`。
**详见 [FLOW-04](./04-renderer-vnode.md) 第 3 节**与 [FLOW-05](./05-component-lifecycle.md)。

DOM 操作不在 renderer 里写死，全部通过 `RendererOptions` 的 host 能力注入。
`runtime-dom` 提供 `nodeOps` + `patchProp`，这是 `H-RENDER-TO-DOM` 的交接点。
**详见 [FLOW-06](./06-runtime-dom-patch.md) 第 3 节**。

### 阶段 4 · 依赖收集：哪些数据被这次渲染读过了

`setupRenderEffect` 把 render 包进一个 `ReactiveEffect`。render 执行期间，
每一次 `ref.value` 或 `reactive` 属性读取，都会走 `get` 拦截器 → `track` → `Dep.track`
→ 在 `(target, key)` 对应的 `Dep` 与该 effect 之间建一条 `Link`。
**详见 [FLOW-01](./01-reactivity-system.md) 第 3 节**。入口 `reactive`（[`reactive.ts:87`](../../../vue/packages/reactivity/src/reactive.ts#L87)）。

### 阶段 5 · 更新触发：写入 → 通知 → 入队

写入触发 `set` 拦截器 → `trigger` → `Dep.notify` → 遍历 `Link` 链 → `Subscriber.notify`
→ `ReactiveEffect.trigger` → 调 `effect.scheduler`（在 renderer 里就是 `() => queueJob(job)`）。
**那么问题来了：为什么不立刻重渲染？** 因为同一个事件回调里可能改多个变量，
立刻渲染会渲染多次。所以 `queueJob` 只入队，把刷新推迟到微任务。**详见 [FLOW-02](./02-scheduler-nexttick.md)**。

### 阶段 6 · 调度与批量：微任务里统一刷新

`resolvedPromise.then(flushJobs)`（[`scheduler.ts:132`](../../../vue/packages/runtime-core/src/scheduler.ts#L132)）把整轮刷新排到**本轮同步代码结束后的第一个微任务**。
`flushJobs`（[`scheduler.ts:283`](../../../vue/packages/runtime-core/src/scheduler.ts#L283)）按 `id` 升序（父先于子）执行 main 队列，前后各跑 pre / post 队列。
出队时还要过第二道闸门 `effect.runIfDirty` → `isDirty`——同一个 tick 内被改多次，
effect 只跑一次；已经不脏的直接空跑返回。**详见 [FLOW-02](./02-scheduler-nexttick.md) 第 3 节**。

### 阶段 7 · 增量 patch：只动该动的节点

`patch(prevTree, nextTree)` 若 `optimized` 且有 `dynamicChildren`，只遍历动态节点（block tree 定向 diff）；
否则退化成全量 `patchChildren`，数组子节点走 `patchKeyedChildren` 五步 + 最长递增子序列。
**详见 [FLOW-04](./04-renderer-vnode.md) 第 3 节**——这是 Vue 3 性能的核心，也是最该细读的一节。

### 阶段 8 · 落到 DOM

`patchProp` 的判定树：`class` / `style` / `isOn`（事件）/ `.prop` 前缀 / `^attr` 前缀 /
`shouldSetAsProp` 启发式 / 兜底 attr。事件走 `_vei` 缓存 + `invoker` 复用 + `_vts` 时间戳防重复触发。
**详见 [FLOW-06](./06-runtime-dom-patch.md) 第 3 节**。

### 阶段 9 · SSR 变体（可选路径）

服务端没有 DOM，同一棵 vnode 树由 `renderVNode` 直接拼成字符串（`H-RENDER-TO-SSR`）。
客户端拿到 HTML 后不重建 DOM，而是 `hydrate`：按 vnode 逐个比对已有 DOM 节点并复用
（`H-SSR-TO-HYDRATE`）。**详见 [FLOW-08](./08-ssr-hydration.md)**。

## 4. 三条「为什么这样设计」的横向对比

| 设计 | 问题 | Vue 3 的解法 | 代价 | 详见 |
| --- | --- | --- | --- | --- |
| **代理式响应式** | 怎么知道读了什么 | `Proxy` 拦截 `get`/`set`，读时登记、写时通知 | 只支持 Proxy（无 IE11） | [01](./01-reactivity-system.md) |
| **微任务批量** | 一次回调改 10 个变量渲染几次 | 入队 + 去重 + 微任务统一刷新，只渲染 1 次 | 更新不是同步的，`nextTick` 才能拿新 DOM | [02](./02-scheduler-nexttick.md) |
| **block tree** | 一万个节点怎么只 diff 变的那几个 | 编译期标注 `dynamicChildren`，运行期只遍历它们 | 一旦 `PatchFlags.BAIL` 就退化全量 diff | [03](./03-compiler-pipeline.md) / [04](./04-renderer-vnode.md) |

## 5. 与其他流程的衔接

本文是路由文档，不新增 handoff 声明。它依赖的 11 条握手锚点见
[INDEX 第二节](./INDEX.md#二流程衔接图)，完整论证在各流程文档的第 6 节。

若要按「一整条时间线」通读，推荐顺序：
**00 → 03 → 04 → 05 → 01 → 02 → 06**（先建立「模板→vnode→DOM」的形状，
再看「数据如何反向驱动」），最后按需读 07（SFC）、08（SSR）、09（构建）、10（实验验证）。

## 6. 阅读本文后应当能回答的问题

1. 为什么改一个 `ref` 之后，`console.log` 里 DOM 还是旧的？（→ 阶段 5、6 的微任务边界）
2. 为什么同一个 tick 内改三次同一个 `ref`，组件只重渲染一次？（→ 两道闸门：`QUEUED` 位 + `isDirty`）
3. 为什么列表重排后 Vue 能只移动最少的 DOM 节点？（→ `patchKeyedChildren` + 最长递增子序列）
4. 为什么 `v-if` 和 `v-for` 写在同一个元素上会被警告，而且只在某些构建里警告？（→ [03](./03-compiler-pipeline.md)）
5. 为什么生产构建里 hydration mismatch 的详情看不到了？（→ [09](./09-build-test-toolchain.md) 的 `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__`）
