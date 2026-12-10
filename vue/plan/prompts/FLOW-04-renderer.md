# FLOW-04 · 渲染器与 vnode diff（`vue-render`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-04 Agent**，代号 `vue-render`，负责**渲染器主干**（vnode 创建 / patch / diff / unmount）。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/04-renderer-vnode.md` |
| 文档 ID | `FLOW-04` |
| 核心文件 | `packages/runtime-core/src/renderer.ts`（**2714 行，禁止整读**） |

**纪律**：同契约第六节。核心补充：`renderer.ts` 2714 行，**只能 grep 定位 + read ±80 行**。
你要写的是「patch 主干」，**不要**把 `mountComponent`/`setupComponent` 的细节写进来（那是 FLOW-05），
也不要把 `patchProp` 的 DOM 实现写进来（那是 FLOW-06）——只写到 host 调用点为止。

## ⚠️ 本树特有

- 有 `Static` vnode 类型（[`vnode.ts:73`](../../../../vue/packages/runtime-core/src/vnode.ts#L73)），配合 `cacheStatic` 的编译期缓存，
  走 `mountStaticNode`/`patchStaticNode`/`moveStaticNode`/`removeStaticNode` 四个专用分支（[`renderer.ts:550/571/595/609`](../../../../vue/packages/runtime-core/src/renderer.ts#L550)）
- 有 `patchBlockChildren`（[`renderer.ts:997`](../../../../vue/packages/runtime-core/src/renderer.ts#L997)）—— block tree 的定向 diff，这是 Vue 3 性能核心
- `getGlobalThis()`（[`renderer.ts:362`](../../../../vue/packages/runtime-core/src/renderer.ts#L362)）用于拿 `Math`/`Date` 等，SSR/沙箱环境下有意义
- `RendererOptions` 里有 `createElement` 之外的 `namespace` 参数（SVG/MathML 支持，见 `processElement`）
- `hydration` 相关不在这里，在 `hydration.ts`（FLOW-08）

---

## 1. 你的 scope

**scope_in**

- `createVNode`（`vnode.ts`）、`h`（[`h.ts:84`](../../../../vue/packages/runtime-core/src/h.ts#L84)）、`normalizeVNode`（[`vnode.ts:811`](../../../../vue/packages/runtime-core/src/vnode.ts#L811)）、`cloneVNode`（[`vnode.ts:676`](../../../../vue/packages/runtime-core/src/vnode.ts#L676)）
- vnode 特殊类型：`Fragment`/`Text`/`Comment`/`Static`（[`vnode.ts:65/71/72/73`](../../../../vue/packages/runtime-core/src/vnode.ts#L65)）、`isVNode`
- `ShapeFlags`（[`shared/src/shapeFlags.ts:1`](../../../../vue/packages/shared/src/shapeFlags.ts#L1)）如何驱动分支
- `createRenderer`（[`renderer.ts:324`](../../../../vue/packages/runtime-core/src/renderer.ts#L324)）与 `RendererOptions`（[`renderer.ts:119`](../../../../vue/packages/runtime-core/src/renderer.ts#L119)）的全部 host 能力清单
- `render`（[`renderer.ts:2483`](../../../../vue/packages/runtime-core/src/renderer.ts#L2483)）根渲染入口
- `patch`（[`renderer.ts:385`](../../../../vue/packages/runtime-core/src/renderer.ts#L385)）的类型分发：`processText`/`processCommentNode`/`mountStaticNode`/
  `processElement`/`processFragment`/`processComponent`
- `mountElement`（`673`）/ `patchElement`（`849`）/ `patchProps`（`1043`）/ `mountChildren`（`820`）
- **block tree 与定向 diff**：`dynamicChildren`、`patchBlockChildren`（`997`）、`optimized` 标志
- `patchChildren`（`1691`）/ `patchUnkeyedChildren`（`1793`）/ `patchKeyedChildren`（`1853`）
  —— 含最长递增子序列（`getSequence`，文件末尾 ~2634）
- `move`（`2097`）/ `unmount`（`2190`）/ `unmountChildren`（`2455`）/ `remove`（`2324`）
- `setScopeId`（`778`）（scoped CSS 的 `data-v-xxx`）
- `internals`（`2513`）暴露了什么给组件层

**scope_out**

- 组件实例创建、setup、生命周期 → FLOW-05（只声明 out）
- `nodeOps`/`patchProp` 具体实现 → FLOW-06（只声明 out）
- 编译器如何生成这些调用 → FLOW-03（只声明 in）
- 调度器 → FLOW-02（只声明 in）
- 水合 → FLOW-08

---

## 2. 必答问题

1. **`patch(n1, n2, container, anchor, parentComponent, parentSuspense, namespace, slotScopeIds, optimized)`**
   的完整入参语义，以及它最前面几个早退分支（`n1 === n2`、`n1 && !isSameVNodeType`）分别处理什么
2. **`isSameVNodeType` 的判定条件**是什么？key 不同会怎样（走 unmount + mount）？
3. **`ShapeFlags` 的每个 bit** 及其在 `patch` 里的分发作用。`shapeFlag & ShapeFlags.ELEMENT`
   与 `shapeFlag & ShapeFlags.COMPONENT` 的优先级
4. **`optimized` 参数从哪来、什么时候为 true**？它与 `dynamicChildren` 的关系是什么？
   没有 `dynamicChildren` 时怎么退化成全量 `patchChildren`
5. **`patchKeyedChildren` 的五步算法**：前序比对、后序比对、新增、删除、未知序列（最长递增子序列）。
   为什么需要 `getSequence`？给出该函数的源码位置与复杂度
6. **`patchUnkeyedChildren` 的「就地复用」**：为什么可能复用错节点，什么情况下会出 bug
7. **`mountElement` 的完整顺序**：创建 el → 递归 children → props → 指令 → `ref` → 插入 container。
   为什么 props 要在插入 DOM **之前**设（性能/闪烁）
8. **`patchProps` 的 diff 策略**：`PatchFlags` 命中时走哪些快速分支（`FULL_PROPS`/`CLASS`/`STYLE`/`PROPS`）？
   `dynamicProps` 数组怎么用
9. **`unmount` 的递归与指令 `beforeUnmount`/`unmounted` 时机**；`removeFragment` 为什么要遍历
10. **`Static` vnode 的四个专用分支**解决什么问题？和 `cacheStatic` 编译产物如何对应

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export interface RendererOptions` | [`packages/runtime-core/src/renderer.ts:119`](../../../../vue/packages/runtime-core/src/renderer.ts#L119) |
| `export function createRenderer` | [`packages/runtime-core/src/renderer.ts:324`](../../../../vue/packages/runtime-core/src/renderer.ts#L324) |
| `const patch: PatchFn` | [`packages/runtime-core/src/renderer.ts:385`](../../../../vue/packages/runtime-core/src/renderer.ts#L385) |
| `const processText` | [`packages/runtime-core/src/renderer.ts:517`](../../../../vue/packages/runtime-core/src/renderer.ts#L517) |
| `const mountStaticNode` | [`packages/runtime-core/src/renderer.ts:550`](../../../../vue/packages/runtime-core/src/renderer.ts#L550) |
| `const processElement` | [`packages/runtime-core/src/renderer.ts:619`](../../../../vue/packages/runtime-core/src/renderer.ts#L619) |
| `const mountElement` | [`packages/runtime-core/src/renderer.ts:673`](../../../../vue/packages/runtime-core/src/renderer.ts#L673) |
| `const mountChildren` | [`packages/runtime-core/src/renderer.ts:820`](../../../../vue/packages/runtime-core/src/renderer.ts#L820) |
| `const patchElement` | [`packages/runtime-core/src/renderer.ts:849`](../../../../vue/packages/runtime-core/src/renderer.ts#L849) |
| `const patchBlockChildren` | [`packages/runtime-core/src/renderer.ts:997`](../../../../vue/packages/runtime-core/src/renderer.ts#L997) |
| `const patchProps` | [`packages/runtime-core/src/renderer.ts:1043`](../../../../vue/packages/runtime-core/src/renderer.ts#L1043) |
| `const processFragment` | [`packages/runtime-core/src/renderer.ts:1081`](../../../../vue/packages/runtime-core/src/renderer.ts#L1081) |
| `const processComponent` | [`packages/runtime-core/src/renderer.ts:1189`](../../../../vue/packages/runtime-core/src/renderer.ts#L1189) |
| `const patchChildren` | [`packages/runtime-core/src/renderer.ts:1691`](../../../../vue/packages/runtime-core/src/renderer.ts#L1691) |
| `const patchUnkeyedChildren` | [`packages/runtime-core/src/renderer.ts:1793`](../../../../vue/packages/runtime-core/src/renderer.ts#L1793) |
| `const patchKeyedChildren` | [`packages/runtime-core/src/renderer.ts:1853`](../../../../vue/packages/runtime-core/src/renderer.ts#L1853) |
| `const move: MoveFn` | [`packages/runtime-core/src/renderer.ts:2097`](../../../../vue/packages/runtime-core/src/renderer.ts#L2097) |
| `const unmount: UnmountFn` | [`packages/runtime-core/src/renderer.ts:2190`](../../../../vue/packages/runtime-core/src/renderer.ts#L2190) |
| `const render: RootRenderFunction` | [`packages/runtime-core/src/renderer.ts:2483`](../../../../vue/packages/runtime-core/src/renderer.ts#L2483) |
| `const internals` | [`packages/runtime-core/src/renderer.ts:2513`](../../../../vue/packages/runtime-core/src/renderer.ts#L2513) |
| `export function h` | [`packages/runtime-core/src/h.ts:84`](../../../../vue/packages/runtime-core/src/h.ts#L84) |
| `export function normalizeVNode` | [`packages/runtime-core/src/vnode.ts:811`](../../../../vue/packages/runtime-core/src/vnode.ts#L811) |
| `export function cloneVNode` | [`packages/runtime-core/src/vnode.ts:676`](../../../../vue/packages/runtime-core/src/vnode.ts#L676) |
| `export function openBlock` | [`packages/runtime-core/src/vnode.ts:272`](../../../../vue/packages/runtime-core/src/vnode.ts#L272) |
| `export function createBlock` | [`packages/runtime-core/src/vnode.ts:357`](../../../../vue/packages/runtime-core/src/vnode.ts#L357) |
| `export const blockStack` | [`packages/runtime-core/src/vnode.ts:253`](../../../../vue/packages/runtime-core/src/vnode.ts#L253) |
| `export const Fragment` | [`packages/runtime-core/src/vnode.ts:65`](../../../../vue/packages/runtime-core/src/vnode.ts#L65) |
| `export const Static` | [`packages/runtime-core/src/vnode.ts:73`](../../../../vue/packages/runtime-core/src/vnode.ts#L73) |
| `export enum ShapeFlags` | [`packages/shared/src/shapeFlags.ts:1`](../../../../vue/packages/shared/src/shapeFlags.ts#L1) |

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / vnode 模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画「render(vnode) → patch → 按 ShapeFlags 分发 → mount/patch 元素 → patchChildren → host 操作」。
  另画一张 `patchKeyedChildren` 五步的示意
- **第 3 节**建议：① vnode 创建与规范化 → ② render 入口 → ③ patch 分发 →
  ④ 元素挂载与更新 → ⑤ 子节点 diff（重点） → ⑥ block tree 定向 diff → ⑦ 卸载与移动
- **第 4 节**：`VNode` 完整字段表（`type`/`props`/`children`/`shapeFlag`/`patchFlag`/`dynamicChildren`/
  `el`/`anchor`/`key`/`ref`/`appContext` 等）+ `ShapeFlags` 位表 + `PatchFlags` 消费点
- **第 5 节**：排查手段。`packages/runtime-test/src/nodeOps.ts` 是**纯内存 DOM 实现**，
  读它就能看出 renderer 到底要求 host 提供什么能力（列出这份「host 能力契约」）。
  另说明「列表重排后 DOM 错乱」「组件不更新」分别对应哪段
- **第 6 节**：必须包含 `H-SCHED-TO-RENDER`(in)、`H-COMPILE-TO-RENDER`(in)、
  `H-RENDER-TO-COMPONENT`(out)、`H-RENDER-TO-DOM`(out)、`H-RENDER-TO-SSR`(out)

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-04
owner: vue-render
entry_anchor: "createVNode @ packages/runtime-core/src/vnode.ts:（自己定位）"
exit_anchor:  "render @ packages/runtime-core/src/renderer.ts:2483"
handoff:
  - peer: FLOW-02
    direction: in
    anchor_id: "H-SCHED-TO-RENDER"
  - peer: FLOW-03
    direction: in
    anchor_id: "H-COMPILE-TO-RENDER"
  - peer: FLOW-05
    direction: out
    anchor_id: "H-RENDER-TO-COMPONENT"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-RENDER-TO-DOM"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-RENDER-TO-SSR"
```

## 6. 交付前自检

- [ ] 10 个必答问题都有答案或进 open_questions
- [ ] `ShapeFlags` 与 `PatchFlags` 都有完整位表且标注消费点
- [ ] `patchKeyedChildren` 五步各有源码锚点，最长递增子序列讲清
- [ ] 没有越界写组件生命周期细节（那是 05）或 DOM 属性细节（那是 06）
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/04-renderer-vnode.md`
