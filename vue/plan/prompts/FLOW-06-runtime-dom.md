# FLOW-06 · runtime-dom 与宿主操作（`vue-dom`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-06 Agent**，代号 `vue-dom`，负责 **runtime-dom：DOM 宿主能力、属性/事件/指令**这条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/06-runtime-dom-patch.md` |
| 文档 ID | `FLOW-06` |
| 前置 | **FLOW-04 已完成**，先读 `docs/04-renderer-vnode.md` 的 host 调用点部分 |
| 覆盖包 | `runtime-dom`(5327 行) + `runtime-test`(405 行，作为对照) |

**纪律**：同契约第六节。补充：本文件是「renderer 的宿主实现」，**不要**重复讲 patch 主干。

## ⚠️ 本树特有

- `patchProp` 现在接收 **6 个参数**（`el, key, prevValue, nextValue, namespace, parentComponent`），
  有 `namespace`（svg/mathml）与 `parentComponent`（用于 `useSsrContext`/事件修饰符解析）
- 有 `.prop` / `^attr` 两种**显式前缀**（`patchProp.ts` 里 `key[0] === '.'` / `'^'`）
- 有 `#11163` 这种源码内注释引用的 issue 号，可用于解释「为什么这样写」
- 事件系统：`_vei`（[`events.ts:34`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L34)）、`_vts` 时间戳、`parseName` 支持 `on:Once` / `Once` / `Passive` / `Capture`
- `vModelText` 有 `_assign` 与 iOS 中文输入法 composition 处理（需自己找锚点）
- `apiCustomElement.ts` 是完整的 Web Components 支持（`defineCustomElement`，`65` 起）

---

## 1. 你的 scope

**scope_in**

- `nodeOps`（[`nodeOps.ts:44`](../../../../vue/packages/runtime-dom/src/nodeOps.ts#L44)）的**全部 14 个方法**（insert/remove/createElement/createText/createComment/
  setText/setElementText/parentNode/nextSibling/querySelector/setScopeId/cloneNode/insertStaticContent）
  —— 逐个说明 renderer 在什么时候用它
- `patchProp`（[`patchProp.ts:25`](../../../../vue/packages/runtime-dom/src/patchProp.ts#L25)）的分发树：class / style / `isOn` / `.prop` / `^attr` / `shouldSetAsProp` / attr
- `modules/class.ts`：`patchClass`（`:5`）与 `isSVG` 差异
- `modules/style.ts`：`patchStyle`（`:14`）的字符串↔对象 diff、`!important`、CSS 变量、`display` 特殊处理
- `modules/attrs.ts`：`patchAttr`（`:16`）、`xlinkNS`（`:14`）、`compatCoerceAttr`（`:54`）
- `modules/props.ts`：`patchDOMProp`（`:6`）的 `shouldSetAsProp` 判定（value/checked/muted/… 特例）
- `modules/events.ts`：`patchEvent`（`:36`）、`addEventListener`（`:16`）、`createInvoker`（`:95`）、
  `parseName`（`:73`）、`_vei`（`:34`）、`_vts` 时间戳与 `getNow`（`:91`）
- 指令：`vModelText`（[`directives/vModel.ts:61`](../../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61)）、`vModelDynamic`（`:365`）、`vShow`（[`directives/vShow.ts:13`](../../../../vue/packages/runtime-dom/src/directives/vShow.ts#L13)）、
  `withModifiers`/`withKeys`（`directives/vOn.ts`）
- `Transition` / `TransitionGroup` 的 DOM 侧（`components/Transition.ts`、`TransitionGroup.ts`）
- `useCssModule` / `useCssVars`（`helpers/`），与 SFC scoped/cv 的对应关系（一句话，细节在 07）
- `defineCustomElement`（[`apiCustomElement.ts:65`](../../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L65)）的要点
- `render`/`hydrate`/`createApp`/`createSSRApp` 的懒包装（[`index.ts:96/100/104/154`](../../../../vue/packages/runtime-dom/src/index.ts#L96)）—— 为什么要包一层

**scope_out**

- `patch`/`patchChildren`/`unmount` 主干 → FLOW-04
- 水合算法本身 → FLOW-08（只声明 in）
- `compiler-dom` 里 `v-model`/`v-show` 的**编译期**转换 → FLOW-03（可引用但不展开）

---

## 2. 必答问题

1. **`nodeOps` 的 14 个方法**逐个列出：签名、renderer 调用点（`file:line`）、
   `insertStaticContent` 为什么需要（对应编译期 `stringifyStatic`）
2. **`patchProp` 的完整判定顺序**：把 `patchProp.ts` 那个 if-else 链画成决策树，
   说明每条的优先级与「为什么先判 class/style 再判 isOn」
3. **`shouldSetAsProp` 的实现**（在 `patchProp.ts` 里 grep）：哪些 key 强制走 attribute、
   哪些走 property、`value`/`checked`/`selected` 为什么两者都设
4. **`patchStyle` 的 diff**：从字符串到对象、从对象到对象、删除 key、CSS 变量 `--x`、
   `!important`、`display` 的空字符串处理。逐条给锚点
5. **事件系统的三层结构**：`patchEvent` → `createInvoker` → `addEventListener`。
   `invoker.value` 为什么可变（避免频繁 remove/add）？`_vei` 缓存的键是什么？
6. **`_vts` 时间戳的用途**：`getNow`（[`events.ts:91`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L91)）用 `Promise.resolve()` 做微任务对齐，
   这解决什么问题（提示：事件触发顺序与 `setTimeout` 的竞态）
7. **事件修饰符**：`withModifiers` 与 `withKeys` 的运行时实现 vs `on:Once`/`Passive`/`Capture` 的
   编译期解析（`parseName`，[`events.ts:73`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L73)）。两套机制分别什么时候用
8. **`vModelText` 的完整逻辑**：`beforeUpdate` 里什么时候回写 DOM、`compositionstart/end` 处理
   （中文/日文输入法）、`_assign` 从哪来、`.lazy`/`.number`/`.trim` 修饰符
9. **`vShow` 的 `_vod` / `_vsh`**：为什么需要保存原始 `display`，
   和 `Transition` 的 `display:none` 冲突怎么解决
10. **`Transition` 的 CSS 钩子时序**：`beforeEnter`→`enter`→`afterEnter` 与 `requestAnimationFrame`/
    `nextFrame` 的关系；`TransitionGroup` 的 FLIP 算法在哪段
11. **`defineCustomElement`** 怎么把 Vue 组件包成 `HTMLElement`：`useHost`/`useShadowRoot`、
    props 的 attribute 同步
12. **`runtime-test` 与 `runtime-dom` 的 host 能力对照**：`packages/runtime-test/src/nodeOps.ts`
    少了什么、为什么要少（这直接说明 renderer 对 host 的最小要求）

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export const nodeOps` | [`packages/runtime-dom/src/nodeOps.ts:44`](../../../../vue/packages/runtime-dom/src/nodeOps.ts#L44) |
| `insert:` | [`packages/runtime-dom/src/nodeOps.ts:45`](../../../../vue/packages/runtime-dom/src/nodeOps.ts#L45) |
| `export const patchProp` | [`packages/runtime-dom/src/patchProp.ts:25`](../../../../vue/packages/runtime-dom/src/patchProp.ts#L25) |
| `export function patchClass` | [`packages/runtime-dom/src/modules/class.ts:5`](../../../../vue/packages/runtime-dom/src/modules/class.ts#L5) |
| `export function patchStyle` | [`packages/runtime-dom/src/modules/style.ts:14`](../../../../vue/packages/runtime-dom/src/modules/style.ts#L14) |
| `export function patchAttr` | [`packages/runtime-dom/src/modules/attrs.ts:16`](../../../../vue/packages/runtime-dom/src/modules/attrs.ts#L16) |
| `export const xlinkNS` | [`packages/runtime-dom/src/modules/attrs.ts:14`](../../../../vue/packages/runtime-dom/src/modules/attrs.ts#L14) |
| `export function patchDOMProp` | [`packages/runtime-dom/src/modules/props.ts:6`](../../../../vue/packages/runtime-dom/src/modules/props.ts#L6) |
| `export function addEventListener` | [`packages/runtime-dom/src/modules/events.ts:16`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L16) |
| `export function removeEventListener` | [`packages/runtime-dom/src/modules/events.ts:25`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L25) |
| `const veiKey` | [`packages/runtime-dom/src/modules/events.ts:34`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L34) |
| `export function patchEvent` | [`packages/runtime-dom/src/modules/events.ts:36`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L36) |
| `function parseName` | [`packages/runtime-dom/src/modules/events.ts:73`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L73) |
| `const getNow` | [`packages/runtime-dom/src/modules/events.ts:92`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L92) |
| `function createInvoker` | [`packages/runtime-dom/src/modules/events.ts:95`](../../../../vue/packages/runtime-dom/src/modules/events.ts#L95) |
| `export const vShow` | [`packages/runtime-dom/src/directives/vShow.ts:13`](../../../../vue/packages/runtime-dom/src/directives/vShow.ts#L13) |
| `export const vModelText` | [`packages/runtime-dom/src/directives/vModel.ts:61`](../../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61) |
| `export const vModelDynamic` | [`packages/runtime-dom/src/directives/vModel.ts:365`](../../../../vue/packages/runtime-dom/src/directives/vModel.ts#L365) |
| `export function defineCustomElement` | [`packages/runtime-dom/src/apiCustomElement.ts:65`](../../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L65) |
| `export const render` | [`packages/runtime-dom/src/index.ts:96`](../../../../vue/packages/runtime-dom/src/index.ts#L96) |
| `export const hydrate` | [`packages/runtime-dom/src/index.ts:100`](../../../../vue/packages/runtime-dom/src/index.ts#L100) |

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / host 能力契约
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画「vnode.props diff → patchProp 决策树 → 四个 module → DOM」，
  另画事件路径「模板 onXxx → patchEvent → invoker → 真实 handler」
- **第 3 节**建议：① host 能力清单 → ② patchProp 决策 → ③ 四个 module →
  ④ 事件系统（重点） → ⑤ 指令 → ⑥ Transition → ⑦ customElement
- **第 4 节**：**host 能力契约表**（renderer 要求 host 提供什么），
  以及 `runtime-dom` / `runtime-test` / `runtime-core` SSR 三者实现的差异
- **第 5 节**：排查手段——`el._vei` 看事件绑定、`el._vod`/`_vsh` 看 vShow、
  「改了数据 DOM 没变」「事件触发两次」「style 不生效」分别对应哪段
- **第 6 节**：必须包含 `H-RENDER-TO-DOM`(in)、`H-COMPONENT-TO-DOM`(in)、`H-SSR-TO-HYDRATE`(in)

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-06
owner: vue-dom
entry_anchor: "patchProp @ packages/runtime-dom/src/patchProp.ts:25"
exit_anchor:  "defineCustomElement @ packages/runtime-dom/src/apiCustomElement.ts:65"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-DOM"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-COMPONENT-TO-DOM"
  - peer: FLOW-08
    direction: in
    anchor_id: "H-SSR-TO-HYDRATE"
```

## 6. 交付前自检

- [ ] 12 个必答问题都有答案或进 open_questions
- [ ] `nodeOps` 14 个方法都有 renderer 调用点
- [ ] `patchProp` 判定树画全（含 `.prop`/`^attr` 前缀）
- [ ] 事件系统讲清 `invoker` 复用与 `_vts`
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/06-runtime-dom-patch.md`
