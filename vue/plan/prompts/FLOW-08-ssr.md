# FLOW-08 · SSR 与水合（`vue-ssr`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-08 Agent**，代号 `vue-ssr`，负责 **SSR 渲染 + 客户端水合**这条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/08-ssr-hydration.md` |
| 文档 ID | `FLOW-08` |
| 前置 | **FLOW-04 已完成**，先读 `docs/04-renderer-vnode.md` 的 vnode 结构部分 |
| 覆盖包 | `server-renderer`(1445) + `compiler-ssr`(2334) + `runtime-core/hydration.ts`(**1118，禁止整读**) |

**纪律**：同契约第六节。

## ⚠️ 本树特有

- `compiler-ssr` 的 `compile()`（[`index.ts:34`](../../../../vue/packages/compiler-ssr/src/index.ts#L34)）会**强制关闭优化**：
  `cacheHandlers: false`、`hoistStatic: false`、`prefixIdentifiers: true`（`index.ts` 内直接可见）。
  这是「SSR 产物和客户端产物不一样」的根因
- `server-renderer` 有**四种流式输出**：`renderToSimpleStream`(60) / `renderToNodeStream`(114) /
  `renderToWebStream`(152) / `pipeToNodeWritable`(133) / `pipeToWebWritable`(189)
- `SSRBuffer` 是**嵌套数组 + Promise 混合**结构（[`render.ts:45-47`](../../../../vue/packages/server-renderer/src/render.ts#L45-L47)），`hasAsync` 标记
- `runtime-core/src/hydrationStrategies.ts` 提供 **懒水合**策略：`hydrateOnIdle`(29) /
  `hydrateOnVisible`(46) / `hydrateOnMediaQuery`(79) / `hydrateOnInteraction`(92)。老文章没有
- 水合不再是简单 `hydrateNode`，`hydration.ts` 有 `isMismatchAllowed` 系列（`1058`/`1076`/`1094`/`1102`/`1112`）
- `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` 控制生产环境是否保留 mismatch 详情

---

## 1. 你的 scope

**scope_in**

- `renderToString`（[`renderToString.ts:70`](../../../../vue/packages/server-renderer/src/renderToString.ts#L70)）：输入 `App | VNode`、`SSRContext`
- `createBuffer`（[`render.ts:69`](../../../../vue/packages/server-renderer/src/render.ts#L69)）/ `SSRBuffer` / `unrollBuffer` / `PushFn`
- `renderComponentVNode`（[`render.ts:94`](../../../../vue/packages/server-renderer/src/render.ts#L94)）/ `renderComponentSubTree`（`141`）
- `renderVNode`（`241`）/ `renderVNodeChildren`（`299`）/ `renderElementVNode`（`310`）/
  `applySSRDirectives`（`387`）/ `renderTeleportVNode`（`406`）
- 流式：`renderToSimpleStream`(60) / `renderToNodeStream`(114) / `renderToWebStream`(152) /
  `pipeToNodeWritable`(133) / `pipeToWebWritable`(189)
- SSR helpers（`server-renderer/src/helpers/`）：`ssrRenderAttrs`、`ssrRenderComponent`、
  `ssrRenderList`、`ssrRenderSlot`、`ssrRenderSuspense`、`ssrRenderTeleport`、`ssrInterpolate`、
  `ssrVModelHelpers`、`ssrGetDirectiveProps`、`ssrCompile`（`22`）
- `compiler-ssr`：`compile`（[`index.ts:34`](../../../../vue/packages/compiler-ssr/src/index.ts#L34)）、`ssrCodegenTransform`（[`ssrCodegenTransform.ts:38`](../../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L38)）、
  `processChildren`（`154`）、`processChildrenAsStatement`（`242`）与 13 个 `ssrTransform*`
- 水合：`createHydrationFunctions`（[`hydration.ts:92`](../../../../vue/packages/runtime-core/src/hydration.ts#L92)）、`DOMNodeTypes`（`52`）、`isComment`（`84`）、
  节点复用与 `mismatch` 判定、`isMismatchAllowed*` 家族、`resolveCssVars`/`isCssVarsRoot`
- 懒水合：`hydrationStrategies.ts` 的四个策略与 `forEachElement`（`123`）
- `runtime-dom` 的 `hydrate`（[`index.ts:100`](../../../../vue/packages/runtime-dom/src/index.ts#L100)）/ `createSSRApp`（[`index.ts:154`](../../../../vue/packages/runtime-dom/src/index.ts#L154)）如何把它们接起来

**scope_out**

- vnode 创建与 patch 主干 → FLOW-04
- `patchProp` 的 DOM 实现 → FLOW-06（只声明 in）
- 模板编译普通 transform → FLOW-03

---

## 2. 必答问题

1. **SSR 的两种模式**：`renderToString` 走「运行时渲染同一棵 vnode」，
   `compiler-ssr` 走「编译成字符串拼接函数」。两条路径分别在什么场景用？
   本树里 `server-renderer` 的 `renderToString` 是哪种（看 `renderComponentSubTree` 里是否用 `ssrRender`）
2. **`SSRBuffer` 的数据结构**：为什么是嵌套数组？`hasAsync` 是什么时候置位的？
   `unrollBuffer` 怎么处理 Promise
3. **`renderComponentVNode` 的完整流程**：创建实例 → setup → render → `renderVNode`。
   它和客户端 `mountComponent` 的差异清单（**这是本文件最有价值的部分**：列出 10 条以上差异，
   每条给 SSR 侧锚点和客户端侧锚点）
4. **`SSRContext` 的用法**：`ctx.modules`、`ctx.teleports`、`ctx.nonce`、`ctx.scopeId`、
   自定义字段怎么透传
5. **`ssrRenderAttrs` / `ssrRenderSlot` / `ssrRenderList`** 的实现要点，
   以及为什么 SSR 产物里 `style`/`class` 的序列化顺序会影响水合
6. **`compiler-ssr` 关闭了哪些优化**？为什么 `hoistStatic` 和 `cacheHandlers` 在 SSR 没意义？
   `ssrCodegenTransform` 怎么把 `push(\`<div>\`)` 这种调用拼出来
7. **`v-model` / `v-show` / `Teleport` / `Suspense` 在 SSR 下的特殊处理**
   （`ssrVModel.ts` / `ssrVShow.ts` / `ssrTransformTeleport.ts` / `ssrTransformSuspense.ts`）
8. **水合的整体算法**：`hydrate` → `createHydrationFunctions` → 递归 `hydrateNode`。
   它怎么判断「这个 DOM 节点能复用」？`nodeType` 不匹配时怎么处理
9. **mismatch 判定**：`propHasMismatch`（`853`）检查哪些属性？
   `isMismatchAllowed` 家族怎么让某些差异被容忍（给具体场景）
10. **`data-server-rendered` 标记**在哪写入、在哪读取（`runtime-dom` 侧）
11. **`__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__`** 关掉后，生产环境还会报 mismatch 吗
12. **懒水合**：`hydrateOnVisible`/`hydrateOnInteraction` 怎么用 `IntersectionObserver`/事件监听
    延迟水合？`forEachElement` 做什么

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export async function renderToString` | [`packages/server-renderer/src/renderToString.ts:70`](../../../../vue/packages/server-renderer/src/renderToString.ts#L70) |
| `export type SSRBuffer` | [`packages/server-renderer/src/render.ts:45`](../../../../vue/packages/server-renderer/src/render.ts#L45) |
| `export type SSRContext` | [`packages/server-renderer/src/render.ts:50`](../../../../vue/packages/server-renderer/src/render.ts#L50) |
| `export function createBuffer` | [`packages/server-renderer/src/render.ts:69`](../../../../vue/packages/server-renderer/src/render.ts#L69) |
| `export function renderComponentVNode` | [`packages/server-renderer/src/render.ts:94`](../../../../vue/packages/server-renderer/src/render.ts#L94) |
| `function renderComponentSubTree` | [`packages/server-renderer/src/render.ts:141`](../../../../vue/packages/server-renderer/src/render.ts#L141) |
| `export function renderVNode` | [`packages/server-renderer/src/render.ts:241`](../../../../vue/packages/server-renderer/src/render.ts#L241) |
| `export function renderVNodeChildren` | [`packages/server-renderer/src/render.ts:299`](../../../../vue/packages/server-renderer/src/render.ts#L299) |
| `function renderElementVNode` | [`packages/server-renderer/src/render.ts:310`](../../../../vue/packages/server-renderer/src/render.ts#L310) |
| `function applySSRDirectives` | [`packages/server-renderer/src/render.ts:387`](../../../../vue/packages/server-renderer/src/render.ts#L387) |
| `function renderTeleportVNode` | [`packages/server-renderer/src/render.ts:406`](../../../../vue/packages/server-renderer/src/render.ts#L406) |
| `export function renderToSimpleStream` | [`packages/server-renderer/src/renderToStream.ts:60`](../../../../vue/packages/server-renderer/src/renderToStream.ts#L60) |
| `export function renderToNodeStream` | [`packages/server-renderer/src/renderToStream.ts:114`](../../../../vue/packages/server-renderer/src/renderToStream.ts#L114) |
| `export function renderToWebStream` | [`packages/server-renderer/src/renderToStream.ts:152`](../../../../vue/packages/server-renderer/src/renderToStream.ts#L152) |
| `export function ssrCompile` | [`packages/server-renderer/src/helpers/ssrCompile.ts:22`](../../../../vue/packages/server-renderer/src/helpers/ssrCompile.ts#L22) |
| `export function compile`（ssr） | [`packages/compiler-ssr/src/index.ts:34`](../../../../vue/packages/compiler-ssr/src/index.ts#L34) |
| `export function ssrCodegenTransform` | [`packages/compiler-ssr/src/ssrCodegenTransform.ts:38`](../../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L38) |
| `export function processChildren` | [`packages/compiler-ssr/src/ssrCodegenTransform.ts:154`](../../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L154) |
| `export function processChildrenAsStatement` | [`packages/compiler-ssr/src/ssrCodegenTransform.ts:242`](../../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L242) |
| `export enum DOMNodeTypes` | [`packages/runtime-core/src/hydration.ts:52`](../../../../vue/packages/runtime-core/src/hydration.ts#L52) |
| `export const isComment` | [`packages/runtime-core/src/hydration.ts:84`](../../../../vue/packages/runtime-core/src/hydration.ts#L84) |
| `export function createHydrationFunctions` | [`packages/runtime-core/src/hydration.ts:92`](../../../../vue/packages/runtime-core/src/hydration.ts#L92) |
| `function propHasMismatch` | [`packages/runtime-core/src/hydration.ts:853`](../../../../vue/packages/runtime-core/src/hydration.ts#L853) |
| `function isMismatchAllowed` | [`packages/runtime-core/src/hydration.ts:1058`](../../../../vue/packages/runtime-core/src/hydration.ts#L1058) |
| `export const hydrateOnIdle` | [`packages/runtime-core/src/hydrationStrategies.ts:29`](../../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L29) |
| `export const hydrateOnVisible` | [`packages/runtime-core/src/hydrationStrategies.ts:46`](../../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L46) |
| `export const hydrateOnMediaQuery` | [`packages/runtime-core/src/hydrationStrategies.ts:79`](../../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L79) |
| `export const hydrateOnInteraction` | [`packages/runtime-core/src/hydrationStrategies.ts:92`](../../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L92) |
| `export function forEachElement` | [`packages/runtime-core/src/hydrationStrategies.ts:123`](../../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L123) |
| `export const hydrate`（dom） | [`packages/runtime-dom/src/index.ts:100`](../../../../vue/packages/runtime-dom/src/index.ts#L100) |
| `export const createSSRApp` | [`packages/runtime-dom/src/index.ts:154`](../../../../vue/packages/runtime-dom/src/index.ts#L154) |

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / SSRBuffer 与 SSRContext
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画两条泳道——服务端（`renderToString` → `renderComponentVNode` → `renderVNode` → HTML）
  与客户端（`createSSRApp` → `mount` → `hydrate` → `hydrateNode` → 复用 DOM）
- **第 3 节**建议：① 两条 SSR 路径 → ② 运行时渲染遍历 → ③ 缓冲与流式 →
  ④ compiler-ssr 产物 → ⑤ 水合算法 → ⑥ mismatch 判定与容忍 → ⑦ 懒水合
- **第 4 节**：`SSRBuffer` 结构图 + `SSRContext` 字段表 + **SSR vs CSR 差异清单（≥10 条）**
- **第 5 节**：排查手段——hydration mismatch 警告怎么读（`__DEV__` 下的提示格式）、
  「样式闪烁」「事件不响应」「SSR HTML 和客户端不一致」分别对应哪段代码；
  本树无 `node_modules`，**禁止 `pnpm install`**
- **第 6 节**：必须包含 `H-RENDER-TO-SSR`(in)、`H-SSR-TO-HYDRATE`(out，给 FLOW-06)

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-08
owner: vue-ssr
entry_anchor: "renderToString @ packages/server-renderer/src/renderToString.ts:70"
exit_anchor:  "createHydrationFunctions @ packages/runtime-core/src/hydration.ts:92"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-SSR"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-SSR-TO-HYDRATE"
```

## 6. 交付前自检

- [ ] 12 个必答问题都有答案或进 open_questions
- [ ] **SSR vs CSR 差异清单 ≥10 条**，每条两侧都有锚点
- [ ] `SSRBuffer` 的嵌套 + Promise 结构讲清
- [ ] mismatch 容忍机制讲清
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/08-ssr-hydration.md`
