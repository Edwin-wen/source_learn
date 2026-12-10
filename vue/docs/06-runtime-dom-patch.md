---
doc_id: FLOW-06
title: runtime-dom 与宿主操作（nodeOps / patchProp / 事件 / 指令 / Custom Element）
owner: vue-dom
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "nodeOps 的 12 个实现方法与 RendererOptions 的 14 个成员"
  - "patchProp 的判定树（class / style / isOn / .prop / ^attr / shouldSetAsProp / attr）与 shouldSetAsProp"
  - "modules/class.ts、style.ts、attrs.ts、props.ts、events.ts 五个模块"
  - "事件系统三层结构、_vei 缓存、_vts 时间戳与 getNow 微任务对齐"
  - "withModifiers / withKeys 与 parseName 的 once/passive/capture 两套修饰符机制"
  - "vModelText / vModelDynamic / vShow / vOn 指令运行时"
  - "Transition / TransitionGroup 的 DOM 侧钩子与 FLIP"
  - "defineCustomElement、useHost、useShadowRoot"
  - "render / hydrate / createApp / createSSRApp 的懒包装"
  - "runtime-test 与 runtime-dom 的 host 能力对照"
scope_out:
  - "patch / patchChildren / unmount / move 主干（FLOW-04）"
  - "水合算法本体、mismatch 判定（FLOW-08）"
  - "compiler-dom 里 v-model / v-show / v-bind.prop 的编译期转换（FLOW-03，仅引用）"
  - "组件实例、props/emit/attrs 归一（FLOW-05，仅引用）"
  - "__COMPAT__ 构建下的 compat 分支逐行核对（FLOW-09）"

entry_anchor: "patchProp @ packages/runtime-dom/src/patchProp.ts:25"
exit_anchor: "defineCustomElement @ packages/runtime-dom/src/apiCustomElement.ts:65"

handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-DOM"
    from: "renderer 闭包里 12 个 hostXxx 解构点与全部调用点（契约共 14 个成员，querySelector 走 internals.o、cloneNode 未解构）"
    to: "runtime-dom 的 nodeOps 12 键 + patchProp，经 `packages/runtime-dom/src/index.ts:72` 的 extend 合并后喂给 createRenderer"
  - peer: FLOW-05
    direction: in
    anchor_id: "H-COMPONENT-TO-DOM"
    from: "组件 emit / attrs 落到根元素的时机，以及 v-model 修饰符的编译产物（onUpdate:modelValue）"
    to: "runtime-dom 的 patchProp 按 key 分发、events 的 invoker、vModelText 的 _assign 回写"
  - peer: FLOW-08
    direction: in
    anchor_id: "H-SSR-TO-HYDRATE"
    from: "SSR 输出的 HTML（含 v-show 的 display:none、boolean attr、静态块）"
    to: "客户端 hydrate 时复用既有 DOM，直接进入 nodeOps / patchProp（不建节点）"

open_questions:
  - "RendererOptions 声明了 14 个成员，但 renderer 解构处只有 12 个（`packages/runtime-core/src/renderer.ts:368` 起）：cloneNode 全树零调用点，querySelector 不走解构而经 internals.o 透传给 Teleport。cloneNode 是否为历史遗留死选项，本文件无法从代码判定，需查 CHANGELOG"
  - "定义数量与实现数量对不上：nodeOps.ts 实际 12 个键，任务书写的『14 个方法』对应的是 RendererOptions 成员数（含 patchProp 与未实现的 cloneNode）；本文件按 14 个成员列表、按 12 个实现说明"
  - "prompt 提示 parentComponent 用于 useSsrContext，实测 runtime-dom 内无 useSsrContext 引用；实际用途是错误处理上下文（`packages/runtime-dom/src/modules/events.ts:135`）与 __COMPAT__ 弃用告警上下文（`packages/runtime-dom/src/modules/props.ts:78`、`packages/runtime-dom/src/modules/attrs.ts:31`），本文件按实测写"
  - "TransitionGroup 的嵌套 group origin shift（getOriginShift）只读到 onUpdated 三段循环，其与父 group 采样同帧的完整语义未逐行核对"
  - "defineCustomElement 的 slot 重解析（_parseSlots）与 _resolveProps 的 props/attr 双向同步只覆盖到 _setProp 反射，未逐行展开"
  - "runtime-test 缺 insertStaticContent，Static vnode 在 test renderer 下会 NPE；该结论由类型断言推定，未实跑（本仓库无 node_modules，按契约不安装）"
---

## 1. 一句话总览

runtime-dom 的职责只有一个：**把 renderer（FLOW-04）需要的 14 个宿主能力实现出来，并把"一个 vnode 的 props 差异"翻译成 DOM 的三种写操作——写 property、写 attribute、挂事件监听器。**

入口是 `patchProp`（[`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25)），它是一个 6 参数的 if-else 判定树：`class` → `style` → `isOn` → `.prop`/`^attr`/`shouldSetAsProp` → Vue Custom Element 兜底 → attribute，六条分支各自落到一个 module。节点级操作则由 `nodeOps`（[`packages/runtime-dom/src/nodeOps.ts:44`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L44)）的 12 个纯函数承担，它们只做 `document.createElement` / `insertBefore` / `removeChild` / `textContent` 这类直译，**不含任何 diff 逻辑**——diff 全部在 renderer 侧完成，runtime-dom 只负责"照做"。真正带状态的是事件系统：每个元素上挂一个 `_vei` invoker 表（[`packages/runtime-dom/src/modules/events.ts:34`](../../../vue/packages/runtime-dom/src/modules/events.ts#L34)），更新 handler 时不重挂监听器，只改 `invoker.value`。

## 2. 时序图

props 差异 → patchProp 判定树 → 四个 module → DOM：

```mermaid
flowchart TD
  A["renderer patchElement / mountElement"] --> B["hostPatchProp(el, key, prev, next, namespace, parentComponent)"]
  B --> C{"key === 'class'"}
  C -- 是 --> C1["patchClass 走 className 或 setAttribute"]
  C -- 否 --> D{"key === 'style'"}
  D -- 是 --> D1["patchStyle 做对象或字符串 diff"]
  D -- 否 --> E{"isOn(key)"}
  E -- 是 --> F{"isModelListener(key)"}
  F -- 是 --> F1["直接跳过 交给组件 emit"]
  F -- 否 --> F2["patchEvent 维护 _vei invoker"]
  E -- 否 --> G{"key[0] === '.'"}
  G -- 是 --> G1["剥掉点号 强制 patchDOMProp"]
  G -- 否 --> H{"key[0] === '^'"}
  H -- 是 --> H1["剥掉尖号 强制 patchAttr"]
  H -- 否 --> I["shouldSetAsProp(el, key, value, isSVG)"]
  I --> J{"结果"}
  J -- true --> G1
  G1 --> K["patchDOMProp 写 property"]
  K --> L{"key 是 value 或 checked 或 selected 且 tag 无短横"}
  L -- 是 --> L1["再 patchAttr 补一次 attribute"]
  L -- 否 --> Z["结束"]
  J -- false --> M{"el._isVueCE 且 是声明 prop 或异步 CE"}
  M -- 是 --> M1["patchDOMProp(camelize(key))"]
  M -- 否 --> N["patchAttr 写 attribute"]
  N --> O["true-value / false-value 另存 _trueValue / _falseValue"]
  C1 --> Z
  D1 --> Z
  F2 --> Z
  H1 --> Z
  M1 --> Z
  O --> Z
```

事件路径：模板 `@click.once` → patchEvent → invoker → 真实 handler：

```mermaid
sequenceDiagram
  participant T as 模板编译产物
  participant R as renderer
  participant P as patchProp
  participant E as patchEvent
  participant V as invoker
  participant D as DOM
  T->>R: props 里带 onClickOnce 键
  R->>P: hostPatchProp(el, onClickOnce, prev, next)
  P->>E: isOn 为真且非 model listener
  E->>E: parseName 剥出 click 与 once 选项
  E->>V: createInvoker 建立或复用 _vei 条目
  V->>D: addEventListener 只在此处调用一次
  D-->>V: 用户点击
  V->>V: 比对 e._vts 与 invoker.attached
  V->>T: callWithAsyncErrorHandling 调 value
  Note over E,V: 后续更新只改 invoker.value 不重挂
```

## 3. 分阶段详解

### ① host 能力清单：renderer 到底要宿主做什么

renderer 在 `baseCreateRenderer` 开头一次性解构（[`packages/runtime-core/src/renderer.ts:368`](../../../vue/packages/runtime-core/src/renderer.ts#L368)），接口声明在 `RendererOptions`（[`packages/runtime-core/src/renderer.ts:119`](../../../vue/packages/runtime-core/src/renderer.ts#L119)）。**14 个成员的实现与调用点如下**（`nodeOps` 实现 12 个，`patchProp` 与 `cloneNode` 不在 `nodeOps.ts` 里）：

| 能力 | 实现 | renderer 调用点 | 什么时候用 |
| --- | --- | --- | --- |
| `insert` | [`packages/runtime-dom/src/nodeOps.ts:45`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L45) | [`packages/runtime-core/src/renderer.ts:519`](../../../vue/packages/runtime-core/src/renderer.ts#L519) / 539 / 757 / 1116-1117 / 603-606 / 2121-2125 / 2145 / 2186 | 文本、注释、元素、Fragment 双锚点、Static 区间搬移、`move` 的全部落点；**挂载的最后一步总是它** |
| `remove` | [`packages/runtime-dom/src/nodeOps.ts:49`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L49) | [`packages/runtime-core/src/renderer.ts:613-616`](../../../vue/packages/runtime-core/src/renderer.ts#L613-L616) / 2350 / 2382-2385 | 卸载单节点、Static 区间、Fragment 逐子节点删除 |
| `createElement` | [`packages/runtime-dom/src/nodeOps.ts:56`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L56) | [`packages/runtime-core/src/renderer.ts:687`](../../../vue/packages/runtime-core/src/renderer.ts#L687) | `mountElement` 第一步，透传 `namespace` / `is` / 整份 props |
| `createText` | [`packages/runtime-dom/src/nodeOps.ts:73`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L73) | [`packages/runtime-core/src/renderer.ts:520`](../../../vue/packages/runtime-core/src/renderer.ts#L520) / 1092-1093 | Text vnode；Fragment 的起止锚点（两个空文本） |
| `createComment` | [`packages/runtime-dom/src/nodeOps.ts:75`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L75) | [`packages/runtime-core/src/renderer.ts:540`](../../../vue/packages/runtime-core/src/renderer.ts#L540) | Comment vnode：`v-if` 空分支、异步组件占位、Fragment 边界 |
| `setText` | [`packages/runtime-dom/src/nodeOps.ts:77`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L77) | [`packages/runtime-core/src/renderer.ts:527`](../../../vue/packages/runtime-core/src/renderer.ts#L527) | Text vnode 内容变化时原地改 `nodeValue` |
| `setElementText` | [`packages/runtime-dom/src/nodeOps.ts:81`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L81) | [`packages/runtime-core/src/renderer.ts:697`](../../../vue/packages/runtime-core/src/renderer.ts#L697) / 900 / 980 / 1748 / 1774 | 挂载文本子节点、`innerHTML` 取消前清空、`PatchFlags.TEXT` 快速路径、`patchChildren` 形态切换 |
| `parentNode` | [`packages/runtime-dom/src/nodeOps.ts:85`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L85) | [`packages/runtime-core/src/renderer.ts:1025`](../../../vue/packages/runtime-core/src/renderer.ts#L1025) / 1595 / 2346 | 推导 container（Fragment/类型变化/组件）、组件子树 patch 的 parent、删除前确认仍在树上 |
| `nextSibling` | [`packages/runtime-dom/src/nodeOps.ts:87`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L87) | [`packages/runtime-core/src/renderer.ts:579`](../../../vue/packages/runtime-core/src/renderer.ts#L579) / 602 / 2381 / 2475-2480 | Static 区间遍历、Fragment 区间遍历、`getNextHostNode` |
| `querySelector` | [`packages/runtime-dom/src/nodeOps.ts:89`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L89) | 不经解构，经 `o: options`（[`packages/runtime-core/src/renderer.ts:2523`](../../../vue/packages/runtime-core/src/renderer.ts#L2523)）传给 Teleport（[`packages/runtime-core/src/components/Teleport.ts:97`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L97) / 489），使用点 [`packages/runtime-core/src/components/Teleport.ts:133`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L133) / 282 / 487 | 仅 `<Teleport to="#id">` 解析目标容器 |
| `setScopeId` | [`packages/runtime-dom/src/nodeOps.ts:91`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L91) | [`packages/runtime-core/src/renderer.ts:786`](../../../vue/packages/runtime-core/src/renderer.ts#L786) / 790 / 809 | scoped CSS：给元素打 `data-v-xxx` 空属性；`slotScopeIds` 追加；根元素递归继承父 scopeId |
| `cloneNode` | **未实现** | 无 | `RendererOptions` 声明（[`packages/runtime-core/src/renderer.ts:147`](../../../vue/packages/runtime-core/src/renderer.ts#L147)）但解构列表里没有，全树零调用，属死选项 |
| `insertStaticContent` | [`packages/runtime-dom/src/nodeOps.ts:99`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99) | [`packages/runtime-core/src/renderer.ts:558`](../../../vue/packages/runtime-core/src/renderer.ts#L558) / 583 | Static vnode 整段 HTML 一次性插入，返回 `[start, end]` 双锚点 |
| `patchProp` | [`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25) | [`packages/runtime-core/src/renderer.ts:720`](../../../vue/packages/runtime-core/src/renderer.ts#L720) / 733 / 945 / 952 / 970 / 1054 / 1072 / 1076 | 见 ②，props 的一切写操作 |

`insertStaticContent` 对应编译器侧的 `stringifyStatic`（[`packages/compiler-dom/src/transforms/stringifyStatic.ts:77`](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L77)）：一段足够大的静态内容被压成单个 `createStaticVNode(html, count)`（[`packages/runtime-core/src/vnode.ts:786`](../../../vue/packages/runtime-core/src/vnode.ts#L786)），运行期不必逐个建 vnode，直接 `innerHTML` 一次。**缓存路径**是 [`packages/runtime-dom/src/nodeOps.ts:105`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L105)：当 `start && (start === end || start.nextSibling)` 成立，说明上次插入的 DOM 还在且 `nextSibling` 信息可用，走 `cloneNode(true)` 深拷贝（[`packages/runtime-dom/src/nodeOps.ts:108`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L108)），跳过 `innerHTML` 解析——这是 #5308 的解法。`namespace` 为 svg/mathml 时要包一层 `<svg>`/`<math>` 再解析，然后剥掉外层（[`packages/runtime-dom/src/nodeOps.ts:113-129`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L113-L129)），否则浏览器会把 SVG 子元素当 HTML 解析。

### ② patchProp 的判定树：为什么先判 class/style 再判 isOn

顺序是硬编码的 if-else 链（[`packages/runtime-dom/src/patchProp.ts:33-81`](../../../vue/packages/runtime-dom/src/patchProp.ts#L33-L81)），优先级理由逐条：

1. `key === 'class'` → `patchClass`（[`packages/runtime-dom/src/patchProp.ts:34`](../../../vue/packages/runtime-dom/src/patchProp.ts#L34)）。`class` 不走 `shouldSetAsProp`：它在 DOM 侧既是 attribute 也是 `className` property，且需要感知 Transition 的临时类。
2. `key === 'style'` → `patchStyle`（[`packages/runtime-dom/src/patchProp.ts:36`](../../../vue/packages/runtime-dom/src/patchProp.ts#L36)）。`style` 是对象，`shouldSetAsProp` 的 `key in el` 判定会返回 true 并把它当 property 整体赋值，丢掉 diff 能力，必须先截走。
3. `isOn(key)` → 但先过 `isModelListener` 闸门（[`packages/runtime-dom/src/patchProp.ts:38-42`](../../../vue/packages/runtime-dom/src/patchProp.ts#L38-L42)）。`isOn` 的定义是 `on` 开头且第三字符非小写（[`packages/shared/src/general.ts:15`](../../../vue/packages/shared/src/general.ts#L15)），所以 `onClick` 命中、`once` 不命中。`isModelListener` 判 `onUpdate:` 前缀（[`packages/shared/src/general.ts:21`](../../../vue/packages/shared/src/general.ts#L21)）：这类 key 到了 DOM 元素上说明是组件 v-model 的监听器被当成 fallthrough attr 落下来了，**必须忽略**，否则会在 DOM 上挂一个永远不会被触发的假监听器。
4. `.prop` / `^attr` 显式前缀（[`packages/runtime-dom/src/patchProp.ts:43-49`](../../../vue/packages/runtime-dom/src/patchProp.ts#L43-L49)）。写法是逗号表达式：`key[0] === '.' ? ((key = key.slice(1)), true) : key[0] === '^' ? ((key = key.slice(1)), false) : shouldSetAsProp(...)`——赋值 `key` 去前缀，同时把布尔值当作 `shouldSetAsProp` 的返回值，省一次变量。来源是编译期 `v-bind:foo.prop` / `v-bind:foo.attr`：[`packages/compiler-core/src/transforms/vBind.ts:62-67`](../../../vue/packages/compiler-core/src/transforms/vBind.ts#L62-L67) 调 `injectPrefix`（[`packages/compiler-core/src/transforms/vBind.ts:75`](../../../vue/packages/compiler-core/src/transforms/vBind.ts#L75)）给 key 加前缀，动态 key 生成为 `` `${'.'}${key}` ``。**`.prop` 强行走 property，`^attr` 强行走 attribute，两者都跳过 `shouldSetAsProp`**，这是用户覆盖启发式判定的唯一手段。
5. `shouldSetAsProp` 为真 → `patchDOMProp`（[`packages/runtime-dom/src/patchProp.ts:50`](../../../vue/packages/runtime-dom/src/patchProp.ts#L50)）。
6. **双写补丁**（[`packages/runtime-dom/src/patchProp.ts:54-59`](../../../vue/packages/runtime-dom/src/patchProp.ts#L54-L59)）：`value`/`checked`/`selected` 在 property 之外再 `patchAttr` 一次，条件是 `!el.tagName.includes('-')`。原因写在注释里：#6007 是 `<input type="reset">` 会把 property 恢复成 attribute 的默认值、以及依赖 attribute 的浏览器扩展；#11163 是自定义元素可能把 `value` 当对象 prop 用。注意第三个参数 `key !== 'value'`——`checked`/`selected` 走 boolean attribute 语义（值为 `''`），`value` 走字符串语义。
7. Vue Custom Element 兜底（[`packages/runtime-dom/src/patchProp.ts:60-69`](../../../vue/packages/runtime-dom/src/patchProp.ts#L60-L69)）：`_isVueCE` 且（`shouldSetAsPropForVueCE` 判定是声明过的 prop，或异步 CE 且 key 含大写 / 值非字符串），则 `patchDOMProp(camelize(key), ...)` 并带上原始 `attrName`。`shouldSetAsPropForVueCE` 在 [`packages/runtime-dom/src/patchProp.ts:162`](../../../vue/packages/runtime-dom/src/patchProp.ts#L162)，把 `_def.props`（数组或对象）逐个 camelize 后比对。
8. 其余 → `patchAttr`（[`packages/runtime-dom/src/patchProp.ts:80`](../../../vue/packages/runtime-dom/src/patchProp.ts#L80)），但先拦 `true-value` / `false-value`（[`packages/runtime-dom/src/patchProp.ts:75-79`](../../../vue/packages/runtime-dom/src/patchProp.ts#L75-L79)）：它们不是真 attribute，是 `<input type="checkbox" v-model>` 的语义值，存成 `_trueValue`/`_falseValue` 供 `getCheckboxValue`（[`packages/runtime-dom/src/directives/vModel.ts:357`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L357)）读。

`shouldSetAsProp` 本体（[`packages/runtime-dom/src/patchProp.ts:84`](../../../vue/packages/runtime-dom/src/patchProp.ts#L84)）是"attribute 白名单"：

- **SVG 优先 attribute**（[`packages/runtime-dom/src/patchProp.ts:90-101`](../../../vue/packages/runtime-dom/src/patchProp.ts#L90-L101)）：除 `innerHTML`/`textContent` 和 `isNativeOn` + 函数值之外一律 false，因为 SVG 元素多数属性没有同名 property。
- **强制 attribute**：`spellcheck`/`draggable`/`translate`/`autocorrect`（[`packages/runtime-dom/src/patchProp.ts:109-116`](../../../vue/packages/runtime-dom/src/patchProp.ts#L109-L116)，枚举 attr 但 property 是 boolean，写字符串 `"false"` 会被强转 true）；`iframe.sandbox`（[`packages/runtime-dom/src/patchProp.ts:121`](../../../vue/packages/runtime-dom/src/patchProp.ts#L121)，property 写 null 变字符串 `"null"`，写空串反而开启最严沙箱）；`form`（[`packages/runtime-dom/src/patchProp.ts:127`](../../../vue/packages/runtime-dom/src/patchProp.ts#L127)，只读）；`input.list`（[`packages/runtime-dom/src/patchProp.ts:132`](../../../vue/packages/runtime-dom/src/patchProp.ts#L132)）；`textarea.type`（[`packages/runtime-dom/src/patchProp.ts:137`](../../../vue/packages/runtime-dom/src/patchProp.ts#L137)）；`img`/`video`/`canvas`/`source` 的 `width`/`height`（[`packages/runtime-dom/src/patchProp.ts:142`](../../../vue/packages/runtime-dom/src/patchProp.ts#L142)，嵌入式标签的尺寸 attribute 才是权威）；`isNativeOn` 且字符串值（[`packages/runtime-dom/src/patchProp.ts:155`](../../../vue/packages/runtime-dom/src/patchProp.ts#L155)，`onclick="..."` 内联字符串必须落 attribute）。
- 最后 `return key in el`（[`packages/runtime-dom/src/patchProp.ts:159`](../../../vue/packages/runtime-dom/src/patchProp.ts#L159)）：一切落在原型链上的 property 名都走 property，这是热路径的默认答案。

### ③ 四个 module

**class**（[`packages/runtime-dom/src/modules/class.ts:5`](../../../vue/packages/runtime-dom/src/modules/class.ts#L5)）：先取 `el[vtcKey]`（Transition 正在使用的临时类集合，[`packages/runtime-dom/src/components/Transition.ts:35`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L35)），非空就把用户 class 与临时类拼成一个字符串（[`packages/runtime-dom/src/modules/class.ts:13-18`](../../../vue/packages/runtime-dom/src/modules/class.ts#L13-L18)），否则 Transition 加到元素上的 `v-enter-active` 会被这次 `className` 赋值抹掉。然后三分支：`null` → `removeAttribute('class')`（[`packages/runtime-dom/src/modules/class.ts:20`](../../../vue/packages/runtime-dom/src/modules/class.ts#L20)）；SVG → `setAttribute('class', value)`（[`packages/runtime-dom/src/modules/class.ts:22`](../../../vue/packages/runtime-dom/src/modules/class.ts#L22)，SVG 元素的 `className` 是 `SVGAnimatedString` 对象，不能直接赋值）；普通元素 → `el.className = value`（[`packages/runtime-dom/src/modules/class.ts:24`](../../../vue/packages/runtime-dom/src/modules/class.ts#L24)，比 `setAttribute` 快，且不需要做 attribute 转义）。

**style**（[`packages/runtime-dom/src/modules/style.ts:14`](../../../vue/packages/runtime-dom/src/modules/style.ts#L14)）：分两条大路——`next` 是字符串走 `cssText`，否则按对象 diff。

- 对象且 `prev` 是对象：遍历 `prev` 的 key，在 `next` 里缺失或为 null 的 `setStyle(..., '')` 清掉（[`packages/runtime-dom/src/modules/style.ts:21-25`](../../../vue/packages/runtime-dom/src/modules/style.ts#L21-L25)）。
- 对象但 `prev` 是字符串：按 `;` 切开，取 `:` 前的部分当 key 逐条清（[`packages/runtime-dom/src/modules/style.ts:27-32`](../../../vue/packages/runtime-dom/src/modules/style.ts#L27-L32)）。
- 写 `next` 时记录 `display` 是否被用户控制（[`packages/runtime-dom/src/modules/style.ts:36-38`](../../../vue/packages/runtime-dom/src/modules/style.ts#L36-L38)），`value == null` 也 `setStyle(..., '')` 而不是跳过（[`packages/runtime-dom/src/modules/style.ts:52`](../../../vue/packages/runtime-dom/src/modules/style.ts#L52)）——否则上一轮的旧值会残留。
- 有一条特例：textarea 的 `width`/`height` 且新旧值相同就跳过（[`packages/runtime-dom/src/modules/style.ts:42`](../../../vue/packages/runtime-dom/src/modules/style.ts#L42) 调 `shouldPreserveTextareaResizeStyle`，定义在 [`packages/runtime-dom/src/modules/style.ts:153`](../../../vue/packages/runtime-dom/src/modules/style.ts#L153)），因为浏览器在用户拖拽 resize 时直接改了内联样式，重写会打断拖拽。
- 字符串路径：`style.cssText = next`（[`packages/runtime-dom/src/modules/style.ts:63`](../../../vue/packages/runtime-dom/src/modules/style.ts#L63)），但先拼上 `style[CSS_VAR_TEXT]`（[`packages/runtime-dom/src/modules/style.ts:59-62`](../../../vue/packages/runtime-dom/src/modules/style.ts#L59-L62)），即 `useCssVars` 注入的 CSS 变量文本（[`packages/runtime-dom/src/helpers/useCssVars.ts:16`](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L16)）——#9821：`cssText` 赋值会清空所有内联样式，包括用 `setProperty('--x')` 写的变量。
- `prev` 和 `next` 都是 falsy 但 `prev` 有值 → `removeAttribute('style')`（[`packages/runtime-dom/src/modules/style.ts:67`](../../../vue/packages/runtime-dom/src/modules/style.ts#L67)），把内联样式彻底还原。
- `setStyle`（[`packages/runtime-dom/src/modules/style.ts:86`](../../../vue/packages/runtime-dom/src/modules/style.ts#L86)）负责单条写入：数组值递归展开（[`packages/runtime-dom/src/modules/style.ts:91-92`](../../../vue/packages/runtime-dom/src/modules/style.ts#L91-L92)，fallback 值链）；`--` 开头走 `setProperty`（[`packages/runtime-dom/src/modules/style.ts:102`](../../../vue/packages/runtime-dom/src/modules/style.ts#L102)）；`!important` 正则 `importantRE`（[`packages/runtime-dom/src/modules/style.ts:84`](../../../vue/packages/runtime-dom/src/modules/style.ts#L84)）匹配后剥掉并传第三参 `'important'`；普通属性先过 `autoPrefix`（[`packages/runtime-dom/src/modules/style.ts:129`](../../../vue/packages/runtime-dom/src/modules/style.ts#L129)，缓存 + `Webkit`/`Moz`/`ms` 前缀探测）。dev 下尾部多余分号会告警（[`packages/runtime-dom/src/modules/style.ts:96`](../../../vue/packages/runtime-dom/src/modules/style.ts#L96)）。
- **`v-show` 互操作**（[`packages/runtime-dom/src/modules/style.ts:71-79`](../../../vue/packages/runtime-dom/src/modules/style.ts#L71-L79)）：若元素上有 `_vod`（vShow 定义在 [`packages/runtime-dom/src/directives/vShow.ts:4`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L4)），就把用户 `:style` 里的 `display` 记进 `_vod`（没有就置空串）；若 `_vsh`（正被 v-show 隐藏）为真，**最后强制 `display:none`**——v-show 的隐藏优先级高于 v-bind:style。

**attrs**（[`packages/runtime-dom/src/modules/attrs.ts:16`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L16)）：SVG 且 `xlink:` 前缀走 `setAttributeNS(xlinkNS, ...)`（[`packages/runtime-dom/src/modules/attrs.ts:24-29`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L24-L29)，`xlinkNS` 在 [`packages/runtime-dom/src/modules/attrs.ts:14`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L14)），删除走 `removeAttributeNS` 并切掉前 6 个字符。其余先过 compat 钩子 `compatCoerceAttr`（[`packages/runtime-dom/src/modules/attrs.ts:31`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L31)，定义 [`packages/runtime-dom/src/modules/attrs.ts:54`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L54)，只处理 2.x 的枚举 attr 强转与 `false` 值语义）。然后 `value == null` 或（`isBoolean` 且 `!includeBooleanAttr(value)`）→ `removeAttribute`（[`packages/runtime-dom/src/modules/attrs.ts:37`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L37)）；否则 `setAttribute`，`isBoolean` 时写空串、`Symbol` 转字符串（[`packages/runtime-dom/src/modules/attrs.ts:41-44`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L41-L44)）。`isBoolean` 默认值来自 `isSpecialBooleanAttr`（[`packages/runtime-dom/src/modules/attrs.ts:22`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L22)，名单在 [`packages/shared/src/domAttrConfig.ts:21`](../../../vue/packages/shared/src/domAttrConfig.ts#L21)，是"名字与 property 不同"的那 10 个布尔 attr）。

**props**（[`packages/runtime-dom/src/modules/props.ts:6`](../../../vue/packages/runtime-dom/src/modules/props.ts#L6)）：四段。

1. `innerHTML`/`textContent` 直接赋 property（[`packages/runtime-dom/src/modules/props.ts:16-23`](../../../vue/packages/runtime-dom/src/modules/props.ts#L16-L23)），`innerHTML` 过 Trusted Types 包装 `unsafeToTrustedHTML`（[`packages/runtime-dom/src/modules/props.ts:20`](../../../vue/packages/runtime-dom/src/modules/props.ts#L20)，定义在 [`packages/runtime-dom/src/nodeOps.ts:34`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L34)）。
2. `value` 特例（[`packages/runtime-dom/src/modules/props.ts:27-55`](../../../vue/packages/runtime-dom/src/modules/props.ts#L27-L55)）：跳过 `PROGRESS` 与含 `-` 的自定义元素；`OPTION` 用 `getAttribute('value')` 比较（#4956，`option.value` 会回落到文本内容）；null/undefined 时 checkbox 写 `'on'` 其他写 `''`（#11647）；比较相等且已有 `_value` 就跳过赋值；最后把原始值（可能是对象/数字）另存 `el._value`（[`packages/runtime-dom/src/modules/props.ts:53`](../../../vue/packages/runtime-dom/src/modules/props.ts#L53)），因为 `el.value` 已被字符串化。
3. 空值类型适配（[`packages/runtime-dom/src/modules/props.ts:57-72`](../../../vue/packages/runtime-dom/src/modules/props.ts#L57-L72)）：`typeof el[key] === 'boolean'` 用 `includeBooleanAttr`（[`packages/shared/src/domAttrConfig.ts:38`](../../../vue/packages/shared/src/domAttrConfig.ts#L38)）；`null` + string → `''` 且标记 `needRemove`；number → `0` 且 `needRemove`。这是"`<select multiple>` 编译成 `{multiple: ''}`"与"`<div :id="null">`"两条常见写法的落点。
4. try/catch 赋 property（[`packages/runtime-dom/src/modules/props.ts:99`](../../../vue/packages/runtime-dom/src/modules/props.ts#L99)）：有些 property 是 getter-only 或会校验抛错（`<select :type>`、`willValidate`），dev 下告警但不中断渲染；`needRemove` 时补一次 `removeAttribute`（[`packages/runtime-dom/src/modules/props.ts:110`](../../../vue/packages/runtime-dom/src/modules/props.ts#L110)）。

### ④ 事件系统：三层结构与 `_vts`

三层：`patchEvent`（[`packages/runtime-dom/src/modules/events.ts:36`](../../../vue/packages/runtime-dom/src/modules/events.ts#L36)）→ `createInvoker`（[`packages/runtime-dom/src/modules/events.ts:95`](../../../vue/packages/runtime-dom/src/modules/events.ts#L95)）→ `addEventListener`（[`packages/runtime-dom/src/modules/events.ts:16`](../../../vue/packages/runtime-dom/src/modules/events.ts#L16)）/ `removeEventListener`（[`packages/runtime-dom/src/modules/events.ts:25`](../../../vue/packages/runtime-dom/src/modules/events.ts#L25)，两个都是薄封装，存在的意义是给 vModelText 复用同一入口）。

`patchEvent` 的核心是**缓存表 `_vei`**：`el[veiKey] || (el[veiKey] = {})`（[`packages/runtime-dom/src/modules/events.ts:44`](../../../vue/packages/runtime-dom/src/modules/events.ts#L44)），`veiKey` 是 `Symbol('_vei')`（[`packages/runtime-dom/src/modules/events.ts:34`](../../../vue/packages/runtime-dom/src/modules/events.ts#L34)）。**键是原始 prop 名 `rawName`**（如 `onClickOnce`），不是解析后的事件名——这样 `@click` 与 `@click.once` 是两个独立条目，各自对应不同的 `addEventListener` 选项。三分支：有 `nextValue` 且有旧 invoker → **只改 `existingInvoker.value`**（[`packages/runtime-dom/src/modules/events.ts:46-50`](../../../vue/packages/runtime-dom/src/modules/events.ts#L46-L50)），不碰 DOM；有 `nextValue` 无旧 invoker → `parseName` 拆名 + 选项、`createInvoker`、`addEventListener`（[`packages/runtime-dom/src/modules/events.ts:52-61`](../../../vue/packages/runtime-dom/src/modules/events.ts#L52-L61)）；无 `nextValue` 有旧 invoker → 移除并把条目置 `undefined`（[`packages/runtime-dom/src/modules/events.ts:62-66`](../../../vue/packages/runtime-dom/src/modules/events.ts#L62-L66)，置 undefined 而非 delete，保持对象形状稳定）。

**`invoker.value` 可变的理由**：每次父组件重渲染都会生成新的箭头函数（新的闭包捕获），若直接当监听器传进 `addEventListener`，每次更新都要 `removeEventListener` + `addEventListener`，既慢又会在移除到重新挂载的窗口里丢事件。改成"监听器恒定、值可变"，DOM 侧零操作，同时天然解决了闭包陈旧问题——渲染器只要把新函数塞进 `value`。

`parseName`（[`packages/runtime-dom/src/modules/events.ts:73`](../../../vue/packages/runtime-dom/src/modules/events.ts#L73)）用后向循环剥修饰符：`optionsModifierRE = /(Once|Passive|Capture)$/`（[`packages/runtime-dom/src/modules/events.ts:70`](../../../vue/packages/runtime-dom/src/modules/events.ts#L70)），每剥一层就往 `options` 里写一个小写布尔键；`optionsModifierEventRE = /^on:?(?:Once|Passive|Capture)$/`（[`packages/runtime-dom/src/modules/events.ts:71`](../../../vue/packages/runtime-dom/src/modules/events.ts#L71)）用来**防止把事件名本身当修饰符**——如果有人真写了 `@once`，解析循环会在整名匹配时停下。最后 `name[2] === ':' ? name.slice(3) : hyphenate(name.slice(2))`：`on:click` 取 `click`（自定义事件保留原样），`onMyEvent` 经 `hyphenate` 变 `my-event`（自定义元素的事件名是 kebab 形式）。

**`_vts` 时间戳**：`createInvoker` 返回的包装函数（[`packages/runtime-dom/src/modules/events.ts:99`](../../../vue/packages/runtime-dom/src/modules/events.ts#L99)）在调用真 handler 前做两道判断——`!e._vts` 时把当前时间写到事件对象上（[`packages/runtime-dom/src/modules/events.ts:112-113`](../../../vue/packages/runtime-dom/src/modules/events.ts#L112-L113)），否则若 `e._vts <= invoker.attached` 就直接 return（[`packages/runtime-dom/src/modules/events.ts:114`](../../../vue/packages/runtime-dom/src/modules/events.ts#L114)）。`invoker.attached` 由 `getNow()` 赋值（[`packages/runtime-dom/src/modules/events.ts:150`](../../../vue/packages/runtime-dom/src/modules/events.ts#L150)）。`getNow`（[`packages/runtime-dom/src/modules/events.ts:92`](../../../vue/packages/runtime-dom/src/modules/events.ts#L92)）读一个 tick 级缓存 `cachedNow`（[`packages/runtime-dom/src/modules/events.ts:90`](../../../vue/packages/runtime-dom/src/modules/events.ts#L90)），并用 `p.then(() => (cachedNow = 0))` 在微任务里清零——**同一 tick 内挂载的所有监听器共享同一个 attached 时间戳**，避免为每个监听器调 `Date.now()`。

解决的问题是 vuejs/vue#6566：内层元素的 click 触发 patch，patch 在外层元素上新增了监听器，浏览器在事件传播的微任务间隙里让新监听器也收到了同一个事件。做法是"事件对象上记录第一次被 Vue 处理的时间，若该时间早于或等于监听器挂载时间，就认为这是同一轮传播里的旧事件，丢弃"。注释同时点出另一个动机：不同浏览器/iframe 的 `e.timeStamp` 基准不一致，所以不用原生时间戳而用 `Date.now()`（[`packages/runtime-dom/src/modules/events.ts:106-109`](../../../vue/packages/runtime-dom/src/modules/events.ts#L106-L109)）。

数组 handler 的处理（[`packages/runtime-dom/src/modules/events.ts:118-139`](../../../vue/packages/runtime-dom/src/modules/events.ts#L118-L139)）：临时替换 `e.stopImmediatePropagation`，置内部标记 `_stopped`，然后逐个调用并检查标记——因为每个 handler 是独立调用的，原生的 `stopImmediatePropagation` 本来只对同一监听器内的多个回调无效。单函数路径走 `callWithAsyncErrorHandling`（[`packages/runtime-dom/src/modules/events.ts:141`](../../../vue/packages/runtime-dom/src/modules/events.ts#L141)，实现 [`packages/runtime-core/src/errorHandling.ts:83`](../../../vue/packages/runtime-core/src/errorHandling.ts#L83)），错误码 `NATIVE_EVENT_HANDLER`。dev 下 `sanitizeEventValue`（[`packages/runtime-dom/src/modules/events.ts:154`](../../../vue/packages/runtime-dom/src/modules/events.ts#L154)）会拦非函数/非数组的 handler 并告警"是不是漏了 @ 或 :"。

**两套修饰符机制**：`.once`/`.passive`/`.capture` 是**编译期**转成事件名后缀（[`packages/compiler-dom/src/transforms/vOn.ts:143-148`](../../../vue/packages/compiler-dom/src/transforms/vOn.ts#L143-L148)，`eventOptionModifiers.map(capitalize).join('')` 拼到 key 上），运行期由 `parseName` 解回 `addEventListener` 选项，**零运行时开销**；`.stop`/`.prevent`/`.self`/`.ctrl`/`按键` 则是**运行期**包装——编译期由 [`packages/compiler-dom/src/transforms/vOn.ts:126`](../../../vue/packages/compiler-dom/src/transforms/vOn.ts#L126) / `:137` 生成 `withModifiers` / `withKeys` 调用，运行时在 [`packages/runtime-dom/src/directives/vOn.ts:52`](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L52) / `:91`。`withModifiers` 用 `fn._withMods[modifiers.join('.')]` 缓存包装结果，逐个跑 `modifierGuards`（[`packages/runtime-dom/src/directives/vOn.ts:30`](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L30)）里的守卫，任一返回真值就中断（注意 `self`/`ctrl` 这些守卫的语义是"返回真表示不满足条件"）；`withKeys` 用 `fn._withKeys` 缓存，`hyphenate(event.key)` 后与修饰符比对，另有一张 `esc`/`space`/`up` 等别名表（[`packages/runtime-dom/src/directives/vOn.ts:79`](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L79)）。

### ⑤ 指令：vModelText / vModelDynamic / vShow

**`_assign` 从哪来**：`getModelAssigner`（[`packages/runtime-dom/src/directives/vModel.ts:21`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L21)）从 `vnode.props['onUpdate:modelValue']` 取，数组就包一层 `invokeArrayFns`。`created` 里存到元素上的 `_assign` 符号键（[`packages/runtime-dom/src/directives/vModel.ts:40`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L40) 定义，[`packages/runtime-dom/src/directives/vModel.ts:76`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L76) 赋值）。**没有 `modelValue` prop 参与**——v-model 在原生元素上就是"value prop + onUpdate:modelValue 事件"两件事，指令只负责把 DOM 事件转成 `_assign(newValue)`。

`vModelText`（[`packages/runtime-dom/src/directives/vModel.ts:61`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61)）的四个钩子：

- `created`（[`packages/runtime-dom/src/directives/vModel.ts:65`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L65)）：若元素已在 DOM 里（水合场景），先记下 `defaultValue` 并按 input/textarea 各自规则归一化换行（[`packages/runtime-dom/src/directives/vModel.ts:67-75`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L67-L75)，text 去 CR/LF，textarea 把 CRLF/CR 变 LF）；然后按 `lazy ? 'change' : 'input'` 挂主监听（[`packages/runtime-dom/src/directives/vModel.ts:79`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L79)），回调里 `composing` 为真就跳过（[`packages/runtime-dom/src/directives/vModel.ts:80`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L80)，**这就是中文/日文输入法不误触发的关键**），否则 `el[assignKey](castValue(el.value, trim, castToNumber))`。`.number` 除了修饰符声明，还看 `props.type === 'number'`（[`packages/runtime-dom/src/directives/vModel.ts:77-78`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L77-L78)）。
- `.trim` / `.number` 额外挂一个 `change` 监听把 `el.value` 回写规范值（[`packages/runtime-dom/src/directives/vModel.ts:83-86`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L83-L86)），否则输入框显示的仍是带空格/非数字原串。
- 非 `.lazy` 时挂 `compositionstart`/`compositionend`（[`packages/runtime-dom/src/directives/vModel.ts:89-90`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L89-L90)）与**第三个 `change` 也指向 `onCompositionEnd`**（[`packages/runtime-dom/src/directives/vModel.ts:95`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L95)）：解决 Safari <10.2 / UIWebView 在输入法未确认时切焦点不派发 `compositionend`，以及 iOS Chrome 自动填充派发 `change` 而非 `input`。`onCompositionEnd`（[`packages/runtime-dom/src/directives/vModel.ts:32`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L32)）在 `composing` 为真时手动补派一次 `input` 事件，让主监听跑一遍。
- `mounted`（[`packages/runtime-dom/src/directives/vModel.ts:99`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L99)）：`type="range"` 的 value 必须在 `min`/`max` 之后设，所以放到 mounted；若水合时发现 DOM 值与 SSR 默认值不一致（用户在 hydration 前已经输入），把 DOM 的真实值推回 model（[`packages/runtime-dom/src/directives/vModel.ts:105-108`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L105-L108)）而不是覆盖它。
- `beforeUpdate`（[`packages/runtime-dom/src/directives/vModel.ts:113`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L113)）：重取 `_assign`；`composing` 直接 return（#2302，输入法未确认时不要把半成品覆盖掉）；数值比较用 `looseToNumber` 且跳过 `0` 开头的数字串（[`packages/runtime-dom/src/directives/vModel.ts:121-124`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L121-L124)，避免 `"0123"` 被当八进制/被截断）；相等就不写；**焦点保护**（[`packages/runtime-dom/src/directives/vModel.ts:131-144`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L131-L144)，#8546）：元素是 `activeElement` 且非 `range` 时，`.lazy` 且 value 未变、或 `.trim` 后已相等，都不回写，否则光标会跳。最后 `el.value = newValue`（[`packages/runtime-dom/src/directives/vModel.ts:146`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L146)）。

`vModelDynamic`（[`packages/runtime-dom/src/directives/vModel.ts:365`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L365)）不自己实现逻辑，四个钩子都转发给 `callModelHook`，由 `resolveDynamicModel`（[`packages/runtime-dom/src/directives/vModel.ts:382`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L382)）按 `tagName` + `type` 选 `vModelText`/`vModelCheckbox`（[`packages/runtime-dom/src/directives/vModel.ts:150`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L150)）/`vModelRadio`（[`packages/runtime-dom/src/directives/vModel.ts:216`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L216)）/`vModelSelect`（[`packages/runtime-dom/src/directives/vModel.ts:232`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L232)）。

**`vShow` 的 `_vod`/`_vsh`**：`vShowOriginalDisplay`（`_vod`，[`packages/runtime-dom/src/directives/vShow.ts:4`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L4)）保存"用户写的 display"，`vShowHidden`（`_vsh`，[`packages/runtime-dom/src/directives/vShow.ts:5`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L5)）保存"当前是否被 v-show 隐藏"。`beforeMount`（[`packages/runtime-dom/src/directives/vShow.ts:16`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L16)）先把 display 算出来存进 `_vod`；`setDisplay`（[`packages/runtime-dom/src/directives/vShow.ts:51`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L51)）在显示时用 `_vod` 还原、隐藏时写 `none`，同时维护 `_vsh`。**为什么要存原值**：`display:''` 会让元素回落到样式表里的值，若用户写的是 `:style="{display:'flex'}"`，直接置空串会丢掉 flex。`resolveOriginalDisplay`（[`packages/runtime-dom/src/directives/vShow.ts:58`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L58)）还处理了水合：服务端把 v-show 的 `display:none` 渲染进 HTML 后，`el.style.display` 已经是 none，读不到用户原值，于是用一个 scratch div 跑一遍 `patchStyle` 反推（[`packages/runtime-dom/src/directives/vShow.ts:62-68`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L62-L68)）。与 `Transition` 冲突的解法在 [`packages/runtime-dom/src/modules/style.ts:77-79`](../../../vue/packages/runtime-dom/src/modules/style.ts#L77-L79)：隐藏态下 v-show 优先级最高，style 补丁跑完后再压回 `none`；而 TransitionGroup 会把 `_vsh` 为真的子节点排除出 FLIP 采样（[`packages/runtime-dom/src/components/TransitionGroup.ts:175`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L175)，无布局盒可采样）。

### ⑥ Transition 的 CSS 钩子时序与 TransitionGroup 的 FLIP

`Transition` 本身只是把 `BaseTransition`（runtime-core）和 DOM 钩子拼起来：[`packages/runtime-dom/src/components/Transition.ts:87`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L87) 是函数式组件，`resolveTransitionProps`（[`packages/runtime-dom/src/components/Transition.ts:121`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L121)）把用户 props 归一成 `BaseTransitionProps` 并补上六个 DOM 钩子（[`packages/runtime-dom/src/components/Transition.ts:243`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L243) 起）。

时序（进入）：renderer 在 `mountElement` 里 `transition.beforeEnter(el)`（[`packages/runtime-core/src/renderer.ts:752`](../../../vue/packages/runtime-core/src/renderer.ts#L752)）**先于** `hostInsert`（[`packages/runtime-core/src/renderer.ts:757`](../../../vue/packages/runtime-core/src/renderer.ts#L757)）；`onBeforeEnter` 加 `enter-from` + `enter-active` 两个类（[`packages/runtime-dom/src/components/Transition.ts:244-250`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L244-L250)）。插入 DOM 后 `enter(el)` 经 `queuePostRenderEffect` 调到（[`packages/runtime-core/src/renderer.ts:769`](../../../vue/packages/runtime-core/src/renderer.ts#L769)），`makeEnterHook`（[`packages/runtime-dom/src/components/Transition.ts:209`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L209)）先 `callHook` 用户 `onEnter`，再 `nextFrame`。`nextFrame`（[`packages/runtime-dom/src/components/Transition.ts:364`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L364)）是**双 rAF**：第一个 rAF 只负责让"加 from 类"这一帧真正绘制，第二个 rAF 里才移除 `enter-from`、加 `enter-to`（[`packages/runtime-dom/src/components/Transition.ts:221-241`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L221-L241)）——单 rAF 会把样式变更合并进同一帧，浏览器看不到起始态，动画不触发。结束判定 `whenTransitionEnds`（[`packages/runtime-dom/src/components/Transition.ts:372`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L372)）：`el._endId = ++endId` 做代际标记，`resolveIfNotStale` 只认同代（[`packages/runtime-dom/src/components/Transition.ts:378-383`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L378-L383)），避免被取消/重启的动画的旧 `transitionend` 误触发；无 `transition` 时立即 resolve（[`packages/runtime-dom/src/components/Transition.ts:390-392`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L390-L392)）。离开方向同样的双 rAF（[`packages/runtime-dom/src/components/Transition.ts:293`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L293)），但多一步 `forceReflow`（[`packages/runtime-dom/src/components/Transition.ts:502`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L502)）——必须先强制一次重排让 `leave-from` 生效，再加 `leave-active`，否则起点态被浏览器优化掉。`_enterResolve`/`_leaveResolve` 两个闭包身份标记（[`packages/runtime-dom/src/components/Transition.ts:215`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L215)、[`packages/runtime-dom/src/components/Transition.ts:278`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L278)）用于识别"这次回调是不是已被后来的进入/离开取代"。

`TransitionGroup` 的 FLIP 在 `onUpdated`（[`packages/runtime-dom/src/components/TransitionGroup.ts:104`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L104)）：渲染阶段先把旧位置记进 `positionMap`（[`packages/runtime-dom/src/components/TransitionGroup.ts:46`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L46)，写入点 [`packages/runtime-dom/src/components/TransitionGroup.ts:187`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L187)）；更新后分三段执行，**刻意把 DOM 读与写分开以避免 layout thrashing**——① `callPendingCbs` 收尾上一轮（[`packages/runtime-dom/src/components/TransitionGroup.ts:115`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L115)）；② `recordPosition`（[`packages/runtime-dom/src/components/TransitionGroup.ts:236`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L236)）批量读新位置（[`packages/runtime-dom/src/components/TransitionGroup.ts:124`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L124)）；③ `applyTranslation`（[`packages/runtime-dom/src/components/TransitionGroup.ts:240`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L240)）批量写 `transform: translate(dx,dy)` 且 `transitionDuration='0s'`（[`packages/runtime-dom/src/components/TransitionGroup.ts:258-261`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L258-L261)），再 `forceReflow`（[`packages/runtime-dom/src/components/TransitionGroup.ts:128`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L128)）把元素钉在新位置的**旧视觉坐标**上；最后加 move 类、清掉 transform/duration、挂 `transitionend` 收尾（[`packages/runtime-dom/src/components/TransitionGroup.ts:130-146`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L130-L146)，回调键 `moveCbKey` 在 [`packages/runtime-dom/src/components/TransitionGroup.ts:48`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L48)）。是否要跑这一整套由 `hasCSSTransform`（[`packages/runtime-dom/src/components/TransitionGroup.ts:311`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L311)）在首个子节点上探一次决定——用 clone 加 move 类检测是否有实际 transform 过渡，没有就整段跳过（`willMove` 惰性求值，[`packages/runtime-dom/src/components/TransitionGroup.ts:90`](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L90)）；嵌套 group 用 `getOriginShift` 扣掉父级已经施加的偏移。

### ⑦ defineCustomElement

`defineCustomElement`（[`packages/runtime-dom/src/apiCustomElement.ts:168`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L168)）每次调用都**动态生成一个 `VueElement` 子类**（[`packages/runtime-dom/src/apiCustomElement.ts:178-186`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L178-L186)），把组件定义挂在静态字段 `def` 上——因为 Web Components 的注册是 per-constructor 的，多个组件必须多个类。

`VueElement`（[`packages/runtime-dom/src/apiCustomElement.ts:203`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L203)）继承 `HTMLElement`（[`packages/runtime-dom/src/apiCustomElement.ts:197`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L197) 处理 SSR 无 `HTMLElement` 的降级）。要点：

- **`_isVueCE = true`**（[`packages/runtime-dom/src/apiCustomElement.ts:207`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L207)）：patchProp 在 [`packages/runtime-dom/src/patchProp.ts:62`](../../../vue/packages/runtime-dom/src/patchProp.ts#L62) 靠这个标记判定"这是 Vue 自定义元素，props 要按声明表走 property 而不是 attribute"。
- **shadowRoot**：构造函数里 `attachShadow({mode:'open'})`（[`packages/runtime-dom/src/apiCustomElement.ts:270-276`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L270-L276)），`shadowRoot: false` 时 `_root = this`（[`packages/runtime-dom/src/apiCustomElement.ts:278`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L278)）；`_createApp !== createApp`（即 `defineSSRCustomElement`）且已有声明式 shadow root 时直接复用（[`packages/runtime-dom/src/apiCustomElement.ts:261-262`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L261-L262)）。
- **props 双向同步**：`_resolveDef`（[`packages/runtime-dom/src/apiCustomElement.ts:374`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L374)）里先把已有 attribute 逐个 `_setAttr` 灌进 `_props`（[`packages/runtime-dom/src/apiCustomElement.ts:380-382`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L380-L382)），再挂 `MutationObserver`（[`packages/runtime-dom/src/apiCustomElement.ts:385-387`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L385-L387)，**不是** `observedAttributes`/`attributeChangedCallback`——因为无法预知异步组件的 props）。`_setProp`（[`packages/runtime-dom/src/apiCustomElement.ts:524`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L524)）写 `_props` 后按需 `_update()`（[`packages/runtime-dom/src/apiCustomElement.ts:542`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L542)，即 `render(vnode, this._root)`，[`packages/runtime-dom/src/apiCustomElement.ts:563-567`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L563-L567)），并按 `shouldReflect` 反射回 attribute（[`packages/runtime-dom/src/apiCustomElement.ts:551-557`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L551-L557)：`true` → 空串，字符串/数字 → 字符串，其余假值 → 移除）。
- **`useHost`**（[`packages/runtime-dom/src/apiCustomElement.ts:816`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L816)）读 `instance.ce`；`useShadowRoot`（[`packages/runtime-dom/src/apiCustomElement.ts:840`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L840)）在其上加 `el.shadowRoot`。`connectedCallback`（[`packages/runtime-dom/src/apiCustomElement.ts:283`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L283)）沿 `assignedSlot`/`parentNode`/`shadowRoot.host` 找最近的 VueElement 父级以打通 provide/inject（[`packages/runtime-dom/src/apiCustomElement.ts:294-307`](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L294-L307)）。

### ⑧ 懒包装：为什么要包一层

`render` 与 `hydrate` 的函数体都只有一行 `ensureRenderer().xxx(...)`（[`packages/runtime-dom/src/index.ts:96`](../../../vue/packages/runtime-dom/src/index.ts#L96) / `:100`），`createApp` / `createSSRApp` 的第一行同样是 `ensureRenderer().createApp(...)`（[`packages/runtime-dom/src/index.ts:104-105`](../../../vue/packages/runtime-dom/src/index.ts#L104-L105) / :154-155），后面只是 mount 包装。原因是 renderer 的创建被推迟到**首次调用**：`rendererOptions` 只是 `extend({ patchProp }, nodeOps)`（[`packages/runtime-dom/src/index.ts:72`](../../../vue/packages/runtime-dom/src/index.ts#L72)，`/*@__PURE__*/` 标注可摇树），`ensureRenderer`（[`packages/runtime-dom/src/index.ts:80`](../../../vue/packages/runtime-dom/src/index.ts#L80)）与 `ensureHydrationRenderer`（[`packages/runtime-dom/src/index.ts:87`](../../../vue/packages/runtime-dom/src/index.ts#L87)）里才 `createRenderer`/`createHydrationRenderer`。这样"只 import `ref`/`reactive`"的用户包里，整个 `runtime-core` 的 renderer 与 `nodeOps` 都能被 tree-shake 掉；`/*@__PURE__*/ extend(...)` 保证打包器敢在没人调用 `render` 时整段删除。`createApp` 额外做了三件事：`normalizeContainer`（[`packages/runtime-dom/src/index.ts:234`](../../../vue/packages/runtime-dom/src/index.ts#L234)）把选择器字符串解析成元素、把容器 `innerHTML` 当 `template`（in-DOM 模板，[`packages/runtime-dom/src/index.ts:123`](../../../vue/packages/runtime-dom/src/index.ts#L123)）、清空容器并打 `data-v-app`（[`packages/runtime-dom/src/index.ts:140-146`](../../../vue/packages/runtime-dom/src/index.ts#L140-L146)）；`resolveRootNamespace`（[`packages/runtime-dom/src/index.ts:173`](../../../vue/packages/runtime-dom/src/index.ts#L173)）按容器是否是 `SVGElement`/`MathMLElement` 决定根 namespace。`createSSRApp` 用 `ensureHydrationRenderer`（[`packages/runtime-dom/src/index.ts:154-155`](../../../vue/packages/runtime-dom/src/index.ts#L154-L155)），并把 `mount` 的第二个参数置为 `true` 走 hydrate 分支。`initDirectivesForSSR`（[`packages/runtime-dom/src/index.ts:300`](../../../vue/packages/runtime-dom/src/index.ts#L300)）在 SSR 构建里给 `vModel*`/`vShow` 挂 `getSSRProps`（[`packages/runtime-dom/src/directives/vModel.ts:417`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L417)、[`packages/runtime-dom/src/directives/vShow.ts:73`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L73)）。

## 4. 关键数据结构 / host 能力契约

三个核心私有结构，都是 Symbol 键（避免与用户属性冲突，且不污染 `Object.keys`）：

| 结构 | 位置 | 形态 | 生命周期 |
| --- | --- | --- | --- |
| `_vei` invoker 表 | [`packages/runtime-dom/src/modules/events.ts:34`](../../../vue/packages/runtime-dom/src/modules/events.ts#L34) | `Record<rawName, Invoker \| undefined>`，`Invoker = { value, attached }` | 首次 patch 事件时创建，永不删除（槽位置 undefined） |
| `_vod` 原始 display | [`packages/runtime-dom/src/directives/vShow.ts:4`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L4) | `string` | `beforeMount` 写入，`patchStyle` 每次更新可能改写 |
| `_vsh` 隐藏标记 | [`packages/runtime-dom/src/directives/vShow.ts:5`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L5) | `boolean` | `setDisplay` 每次调用同步 |
| `_vtc` 过渡临时类 | [`packages/runtime-dom/src/components/Transition.ts:35`](../../../vue/packages/runtime-dom/src/components/Transition.ts#L35) | `Set<string>` | 加/删过渡类时增减，空集时置 undefined |
| `_value` 原始 value | [`packages/runtime-dom/src/modules/props.ts:53`](../../../vue/packages/runtime-dom/src/modules/props.ts#L53) | `any` | 每次 patch `value` 时覆盖，供 checkbox/radio 比较 |

**host 能力契约**（renderer 对宿主的硬性要求，按"必须/可选"分级）：

| 级别 | 成员 | 契约要点 |
| --- | --- | --- |
| 必需 | `patchProp` | 必须能处理"新增（prev=null）"和"删除（next=null）"两个方向；`namespace` 要透传到属性名判定 |
| 必需 | `insert` / `remove` | `insert` 必须允许插入一个**已在树上**的节点（`move` 依赖它做搬移，DOM 的 `insertBefore` 天然如此）；`remove` 必须能自己反查 parent |
| 必需 | `createElement` / `createText` / `createComment` / `setText` / `setElementText` | `setText` 是原地改（改 `nodeValue`），`setElementText` 是整体替换（改 `textContent`） |
| 必需 | `parentNode` / `nextSibling` | `nextSibling` 是 Fragment/Static 区间遍历的唯一手段，返回 null 表示区间结束 |
| 可选 | `setScopeId` | renderer 侧默认 `NOOP`（[`packages/runtime-core/src/renderer.ts:379`](../../../vue/packages/runtime-core/src/renderer.ts#L379)） |
| 可选 | `querySelector` | 仅 Teleport 字符串目标需要，缺失时 dev 告警并放弃（[`packages/runtime-core/src/components/Teleport.ts:50-56`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L50-L56)） |
| 可选 | `cloneNode` | 声明了但 renderer 从不调用，无契约效力 |
| 可选 | `insertStaticContent` | 仅 Static vnode 需要；`mountStaticNode` 用非空断言（[`packages/runtime-core/src/renderer.ts:558`](../../../vue/packages/runtime-core/src/renderer.ts#L558)），缺失即 NPE |

**三种宿主实现的差异**：

| 维度 | `runtime-dom` | `runtime-test` | `runtime-core` SSR |
| --- | --- | --- | --- |
| 节点表示 | 真实 `Node` | `TestElement` 纯对象（`children` 数组 + `props` 对象） | 不建节点，直接拼字符串 |
| 方法数 | 12 键（[`packages/runtime-dom/src/nodeOps.ts:44`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L44)） | 11 键（[`packages/runtime-test/src/nodeOps.ts:239`](../../../vue/packages/runtime-test/src/nodeOps.ts#L239)） | 无 RendererOptions |
| `insertStaticContent` | 有（[`packages/runtime-dom/src/nodeOps.ts:99`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99)，含 cloneNode 缓存路径） | **无** → Static vnode 不可用 | 不适用 |
| `querySelector` | `document.querySelector`（[`packages/runtime-dom/src/nodeOps.ts:89`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L89)） | 直接抛错（[`packages/runtime-test/src/nodeOps.ts:231`](../../../vue/packages/runtime-test/src/nodeOps.ts#L231)） | 不适用 |
| `setScopeId` | `setAttribute(id,'')`（[`packages/runtime-dom/src/nodeOps.ts:91`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L91)） | `el.props[id]=''`（[`packages/runtime-test/src/nodeOps.ts:235`](../../../vue/packages/runtime-test/src/nodeOps.ts#L235)） | 渲染成 `data-v-xxx` 属性 |
| `patchProp` | 完整判定树（[`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25)） | 只记日志 + 存 props + 收事件（[`packages/runtime-test/src/patchProp.ts:4`](../../../vue/packages/runtime-test/src/patchProp.ts#L4)） | 走 `ssrRenderAttrs`（[`packages/server-renderer/src/helpers/ssrRenderAttrs.ts:27`](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L27)） |
| 可观测性 | DevTools / DOM 断点 | `logNodeOp` 录全序列（[`packages/runtime-test/src/nodeOps.ts:60`](../../../vue/packages/runtime-test/src/nodeOps.ts#L60)）+ `dumpOps` | HTML 字符串 diff |

**结论**：renderer 对宿主的最小要求就是 `runtime-test` 那 11 个方法——不含 Static、不含 Teleport 字符串目标、不含 scopeId 语义实现。这反证了 `insertStaticContent` 与 `querySelector` 都是"编译器或特定组件才需要"的可选能力。

## 5. 排查手段

**「改了数据 DOM 没变」**：按这个顺序查。

1. 先确认 renderer 有没有跑到 `hostPatchProp`：在 [`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25) 下断点，看 key 有没有出现。没出现 → 问题在 FLOW-04 的 `patchElement`（`dynamicChildren` 清单错/`shouldUpdateComponent` 返回 false）。
2. 出现了但 DOM 没变 → 看落到哪条分支：`shouldSetAsProp` 返回 false 却期望写 property（常见于 `width`/`height` 落在 img/video，[`packages/runtime-dom/src/patchProp.ts:142`](../../../vue/packages/runtime-dom/src/patchProp.ts#L142) 强制 attribute，`el.width` 仍是旧值），或反过来的 `key in el` 命中了某个只读 property（[`packages/runtime-dom/src/modules/props.ts:99`](../../../vue/packages/runtime-dom/src/modules/props.ts#L99) 的 catch 会在 dev 打印 `Failed setting prop`）。
3. `class` 相关 → 检查 `el[vtcKey]` 是否残留：Transition 中途被打断时临时类可能没清干净（[`packages/runtime-dom/src/modules/class.ts:13`](../../../vue/packages/runtime-dom/src/modules/class.ts#L13) 会把它拼进最终字符串，看起来像"多了奇怪的 class"）。
4. `style` 相关 → 若元素同时有 `v-show`，看 `_vod`：`el.style.display` 被 `none` 覆盖是 [`packages/runtime-dom/src/modules/style.ts:77-79`](../../../vue/packages/runtime-dom/src/modules/style.ts#L77-L79) 的正常行为，不是 bug。

**「事件触发两次」**：三个嫌疑点。

1. `_vts` 没生效 → 在 [`packages/runtime-dom/src/modules/events.ts:114`](../../../vue/packages/runtime-dom/src/modules/events.ts#L114) 断点，看 `e._vts` 与 `invoker.attached` 的大小关系。若两者相等（同一毫秒）且事件本该被丢弃，说明 `getNow` 的 tick 缓存被跨 tick 复用了，检查是不是有同步代码在两次 `attach` 之间没让出微任务。
2. 同一事件名被挂了两次 → `parseName` 把 `@click` 与 `@click.once` 解析成同一个 `name`，但 `_vei` 键是 `rawName`（两个条目），这是**正确**的双监听；若模板里同时写了 `@click` 和 `@click.once`，确实会各触发一次。
3. 自定义元素上 `emit` 与原生 DOM 事件同名（如 `click`）→ CE 的 `dispatchEvent` 与浏览器原生事件各来一次，检查 `apiCustomElement.ts` 里 `dispatch` 的分支。

**「事件完全不触发」**：先看 `el._vei`（dev 下可在控制台 `Object.getOwnPropertySymbols(el)` 找到 `Symbol(_vei)`）——表里有条目但回调没跑，说明 `invoker.attached` 比事件时间戳大（时钟问题或被 `e._vts` 提前写过）；表里没条目，说明 `patchProp` 把 key 判成了别的分支（多半是 `isModelListener` 误判：`onUpdate:` 开头的自定义事件会被静默吞掉，见 [`packages/runtime-dom/src/patchProp.ts:40`](../../../vue/packages/runtime-dom/src/patchProp.ts#L40)）。

**「style 不生效」**：逐条排除——① `!important` 被 `importantRE`（[`packages/runtime-dom/src/modules/style.ts:84`](../../../vue/packages/runtime-dom/src/modules/style.ts#L84)）剥掉后走 `setProperty` 第三参，若原值是 `"red !important "`（尾部空格）则正则不匹配，会整串当值写进去；② CSS 变量必须以 `--` 开头（[`packages/runtime-dom/src/modules/style.ts:102`](../../../vue/packages/runtime-dom/src/modules/style.ts#L102) 判定），写成 `--x` 之外的形式会进 `autoPrefix` 分支被驼峰化；③ 字符串 style 会整体覆盖 `cssText`（[`packages/runtime-dom/src/modules/style.ts:63`](../../../vue/packages/runtime-dom/src/modules/style.ts#L63)），同一元素上另一个绑定写的变量必须经 `CSS_VAR_TEXT` 拼回去；④ `display` 与 `v-show` 同时存在时以 `_vsh` 为准。

**「v-model 输入法打出拼音却触发了更新」**：`composing` 标记没起作用。`onCompositionStart`（[`packages/runtime-dom/src/directives/vModel.ts:28`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L28)）写在 `e.target` 上，若监听器挂在了错误元素（`v-model` 用在组件上而非原生 input）则永远不会置位；`.lazy` 时根本不挂 composition 监听（[`packages/runtime-dom/src/directives/vModel.ts:88`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L88)），此时依赖 `change` 事件天然在确认后才派发。

**断点建议**：

- [`packages/runtime-dom/src/patchProp.ts:43`](../../../vue/packages/runtime-dom/src/patchProp.ts#L43)：判定树的分叉口，一眼看出 key 走了 property 还是 attribute。
- [`packages/runtime-dom/src/modules/style.ts:71`](../../../vue/packages/runtime-dom/src/modules/style.ts#L71)：`_vod` 存在性判断，所有 v-show/style 打架问题都经过这里。
- [`packages/runtime-dom/src/modules/events.ts:150`](../../../vue/packages/runtime-dom/src/modules/events.ts#L150)：`invoker.attached = getNow()`，配合 `:114` 的时间戳比较能复现所有"事件时序"问题。
- [`packages/runtime-dom/src/nodeOps.ts:105`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L105)：`insertStaticContent` 的静态缓存命中判断，改模板后仍显示旧内容时先看这里。
- [`packages/runtime-test/src/nodeOps.ts:60`](../../../vue/packages/runtime-test/src/nodeOps.ts#L60)：`logNodeOp`，把 host 调用录成序列（`dumpOps` 取出），是"runtime-dom 到底被要求做什么"最客观的证据——写自定义 renderer 时对着这份序列实现即可。

## 6. 与其他流程的衔接

**`H-RENDER-TO-DOM`（in，FLOW-04）**：FLOW-04 在 [`packages/runtime-core/src/renderer.ts:368`](../../../vue/packages/runtime-core/src/renderer.ts#L368) 解构出全部 host 能力，`RendererOptions` 定义在 [`packages/runtime-core/src/renderer.ts:119`](../../../vue/packages/runtime-core/src/renderer.ts#L119)。本文件接的就是这 14 个成员：`nodeOps` 实现 12 个（[`packages/runtime-dom/src/nodeOps.ts:44`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L44)），`patchProp` 单独一个文件（[`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25)），`cloneNode` 悬空（[`packages/runtime-core/src/renderer.ts:147`](../../../vue/packages/runtime-core/src/renderer.ts#L147) 声明、零调用）。两份实现在 [`packages/runtime-dom/src/index.ts:72`](../../../vue/packages/runtime-dom/src/index.ts#L72) 用 `extend({ patchProp }, nodeOps)` 合成一个对象再交给 `createRenderer`（[`packages/runtime-dom/src/index.ts:83`](../../../vue/packages/runtime-dom/src/index.ts#L83)）——**所以 nodeOps 里不能有 `patchProp` 键，否则会被后者覆盖或反之**。边界很清楚：diff（谁和谁比、要不要比）全在 renderer；"怎么写到 DOM"全在本文件。特别注意 `patchProp` 的 `namespace` 与 `parentComponent` 两个透传参数：`namespace` 决定 `isSVG` 分支（[`packages/runtime-dom/src/patchProp.ts:33`](../../../vue/packages/runtime-dom/src/patchProp.ts#L33)）与 `patchClass`/`patchAttr` 的写法差异；`parentComponent` 的实际用途是错误处理上下文（[`packages/runtime-dom/src/modules/events.ts:135`](../../../vue/packages/runtime-dom/src/modules/events.ts#L135)）和 `__COMPAT__` 告警上下文（[`packages/runtime-dom/src/modules/props.ts:78`](../../../vue/packages/runtime-dom/src/modules/props.ts#L78)、[`packages/runtime-dom/src/modules/attrs.ts:31`](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L31)），**没有** `useSsrContext` 的用法（prompt 里的提示不准确，见 open_questions）。

**`H-COMPONENT-TO-DOM`（in，FLOW-05）**：组件侧有两个落点。① **attrs fallthrough**：`renderComponentRoot`（[`packages/runtime-core/src/componentRenderUtils.ts:54`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L54)）把 `attrs` 通过 `cloneVNode(root, fallthroughAttrs, ...)`（[`packages/runtime-core/src/componentRenderUtils.ts:179`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L179)）并到子树的根 vnode 上，此后 attrs 就变成普通的 vnode props，走 ② 的统一路径；`filterModelListeners`（[`packages/runtime-core/src/componentRenderUtils.ts:174`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L174)）会把 `onUpdate:xxx` 从 fallthrough 里剔掉，与 [`packages/runtime-dom/src/patchProp.ts:40`](../../../vue/packages/runtime-dom/src/patchProp.ts#L40) 的 `isModelListener` 闸门是同一件事的两道防线。② **`emit` → 原生事件**：组件 `emit('update:modelValue', v)`（[`packages/runtime-core/src/componentEmits.ts:113`](../../../vue/packages/runtime-core/src/componentEmits.ts#L113)）找到 `props['onUpdate:modelValue']` 直接调用（[`packages/runtime-core/src/componentEmits.ts:161`](../../../vue/packages/runtime-core/src/componentEmits.ts#L161) 处取 `getModelModifiers` 并应用 `.trim`/`.number`）。若该组件根节点是原生 input 且用 `v-model`，链路上真正写 DOM 的是 `vModelText` 的 `_assign`（[`packages/runtime-dom/src/directives/vModel.ts:40`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L40)）→ 父作用域 ref → 重渲染 → `beforeUpdate` 回写 `el.value`（[`packages/runtime-dom/src/directives/vModel.ts:146`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L146)）。**双向绑定因此有两套写入方向**：DOM→model 靠 `_assign`，model→DOM 靠 `beforeUpdate` 的相等判断 + 焦点保护，任何"值来回跳"的问题都出在两侧判断不一致。

**`H-SSR-TO-HYDRATE`（in，FLOW-08）**：水合时**不建节点**，所有节点操作退化为"在既有 DOM 上找位置"，所以本文件的能力被以不同方式使用：`hydrateNode` 用 `nextSibling`/`parentNode`/`createText`/`createComment`（[`packages/runtime-core/src/hydration.ts:108-116`](../../../vue/packages/runtime-core/src/hydration.ts#L108-L116) 解构）遍历并补锚点；属性侧由 `patchProp` 对**部分 key** 强制重放（[`packages/runtime-core/src/hydration.ts:536-548`](../../../vue/packages/runtime-core/src/hydration.ts#L536-L548)：`value`/`indeterminate`、所有 `on*`、`.prop` 前缀的 key、自定义元素、`dynamicProps` 列表），其余 attribute 信任服务端输出。真正与 runtime-dom 特性耦合的三处：① `v-show` 的 `display:none` 被 SSR 写进 HTML 后，`resolveOriginalDisplay` 要靠 scratch 元素反推用户原值（[`packages/runtime-dom/src/directives/vShow.ts:58-68`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L58-L68)）；② `v-model` 的 `initialValueKey`（[`packages/runtime-dom/src/directives/vModel.ts:41`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L41)）在 `created` 里记录 SSR 默认值，`mounted` 时若 DOM 已被用户改过就把真实值推回 model（[`packages/runtime-dom/src/directives/vModel.ts:105-108`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L105-L108)）；③ 静态块由 `insertStaticContent` 的 `start`/`end` 参数（[`packages/runtime-dom/src/nodeOps.ts:99`](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99)）在服务端 HTML 上"认领"区间——`hydrate` 的 Static 分支（[`packages/runtime-core/src/hydration.ts:216-230`](../../../vue/packages/runtime-core/src/hydration.ts#L216-L230)）按 `vnode.staticCount` 走完这段 DOM，不重建。另外注意 `renderer.ts` 全树没有 `data-server-rendered` 这个名字（本版本用 `createSSRApp` 的 `mount(container, true, ...)`（[`packages/runtime-dom/src/index.ts:154-171`](../../../vue/packages/runtime-dom/src/index.ts#L154-L171)）显式选择水合，而非属性标记），`data-v-app` 只在纯客户端 `createApp` 里打（[`packages/runtime-dom/src/index.ts:146`](../../../vue/packages/runtime-dom/src/index.ts#L146)）。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export const nodeOps` | [packages/runtime-dom/src/nodeOps.ts:44](../../../vue/packages/runtime-dom/src/nodeOps.ts#L44) | DOM 宿主实现，12 个键，不含 patchProp |
| `insert` | [packages/runtime-dom/src/nodeOps.ts:45](../../../vue/packages/runtime-dom/src/nodeOps.ts#L45) | `insertBefore(child, anchor \|\| null)`，允许搬移已挂载节点 |
| `remove` | [packages/runtime-dom/src/nodeOps.ts:49](../../../vue/packages/runtime-dom/src/nodeOps.ts#L49) | 反查 parentNode 后摘除，找不到就静默跳过 |
| `createElement` | [packages/runtime-dom/src/nodeOps.ts:56](../../../vue/packages/runtime-dom/src/nodeOps.ts#L56) | svg/mathml 用 createElementNS，`is` 走 customized built-in |
| `createText` | [packages/runtime-dom/src/nodeOps.ts:73](../../../vue/packages/runtime-dom/src/nodeOps.ts#L73) | 建文本节点，Fragment 锚点也用它 |
| `createComment` | [packages/runtime-dom/src/nodeOps.ts:75](../../../vue/packages/runtime-dom/src/nodeOps.ts#L75) | 建注释节点，v-if 空分支与异步组件占位 |
| `setText` | [packages/runtime-dom/src/nodeOps.ts:77](../../../vue/packages/runtime-dom/src/nodeOps.ts#L77) | 原地改 `nodeValue` |
| `setElementText` | [packages/runtime-dom/src/nodeOps.ts:81](../../../vue/packages/runtime-dom/src/nodeOps.ts#L81) | 整体替换 `textContent` |
| `parentNode` | [packages/runtime-dom/src/nodeOps.ts:85](../../../vue/packages/runtime-dom/src/nodeOps.ts#L85) | container 推导与删除前确认 |
| `nextSibling` | [packages/runtime-dom/src/nodeOps.ts:87](../../../vue/packages/runtime-dom/src/nodeOps.ts#L87) | Fragment/Static 区间遍历的唯一手段 |
| `querySelector` | [packages/runtime-dom/src/nodeOps.ts:89](../../../vue/packages/runtime-dom/src/nodeOps.ts#L89) | 仅供 Teleport 的字符串目标 |
| `setScopeId` | [packages/runtime-dom/src/nodeOps.ts:91](../../../vue/packages/runtime-dom/src/nodeOps.ts#L91) | 打 `data-v-xxx` 空属性 |
| `insertStaticContent` | [packages/runtime-dom/src/nodeOps.ts:99](../../../vue/packages/runtime-dom/src/nodeOps.ts#L99) | Static 整段 HTML 插入，返回双锚点 |
| `unsafeToTrustedHTML` | [packages/runtime-dom/src/nodeOps.ts:34](../../../vue/packages/runtime-dom/src/nodeOps.ts#L34) | Trusted Types 包装，innerHTML 的唯一入口 |
| `svgNS` | [packages/runtime-dom/src/nodeOps.ts:37](../../../vue/packages/runtime-dom/src/nodeOps.ts#L37) | SVG 命名空间常量 |
| `export const patchProp` | [packages/runtime-dom/src/patchProp.ts:25](../../../vue/packages/runtime-dom/src/patchProp.ts#L25) | 6 参数判定树入口，H-RENDER-TO-DOM 的落点 |
| `isSVG` | [packages/runtime-dom/src/patchProp.ts:33](../../../vue/packages/runtime-dom/src/patchProp.ts#L33) | namespace 判定，影响 class/attr 写法 |
| `shouldSetAsProp` | [packages/runtime-dom/src/patchProp.ts:84](../../../vue/packages/runtime-dom/src/patchProp.ts#L84) | property vs attribute 的启发式判定 |
| `isNativeOn` | [packages/runtime-dom/src/patchProp.ts:16](../../../vue/packages/runtime-dom/src/patchProp.ts#L16) | `on` + 小写字母，区别于共享包的 isOn |
| `shouldSetAsPropForVueCE` | [packages/runtime-dom/src/patchProp.ts:162](../../../vue/packages/runtime-dom/src/patchProp.ts#L162) | 查 `_def.props` 声明表决定 CE 是否走 property |
| `export function patchClass` | [packages/runtime-dom/src/modules/class.ts:5](../../../vue/packages/runtime-dom/src/modules/class.ts#L5) | 合并过渡临时类后写 className/setAttribute |
| `vtcKey` | [packages/runtime-dom/src/modules/class.ts:13](../../../vue/packages/runtime-dom/src/modules/class.ts#L13) | 读取过渡临时类集合，防止被 className 覆盖 |
| `export function patchStyle` | [packages/runtime-dom/src/modules/style.ts:14](../../../vue/packages/runtime-dom/src/modules/style.ts#L14) | style 的对象/字符串双路 diff |
| `hasControlledDisplay` | [packages/runtime-dom/src/modules/style.ts:17](../../../vue/packages/runtime-dom/src/modules/style.ts#L17) | 记录用户是否显式控制 display |
| `vShowOriginalDisplay` | [packages/runtime-dom/src/modules/style.ts:71](../../../vue/packages/runtime-dom/src/modules/style.ts#L71) | v-show 互操作：同步 `_vod` 并在隐藏态压回 none |
| `CSS_VAR_TEXT` | [packages/runtime-dom/src/modules/style.ts:59](../../../vue/packages/runtime-dom/src/modules/style.ts#L59) | 字符串 style 覆盖 cssText 前拼回 CSS 变量 |
| `setStyle` | [packages/runtime-dom/src/modules/style.ts:86](../../../vue/packages/runtime-dom/src/modules/style.ts#L86) | 单条写入，处理数组与 !important |
| `autoPrefix` | [packages/runtime-dom/src/modules/style.ts:129](../../../vue/packages/runtime-dom/src/modules/style.ts#L129) | 前缀探测 + 缓存 |
| `importantRE` | [packages/runtime-dom/src/modules/style.ts:84](../../../vue/packages/runtime-dom/src/modules/style.ts#L84) | `!important` 识别与剥离 |
| `export function patchAttr` | [packages/runtime-dom/src/modules/attrs.ts:16](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L16) | attribute 写入，含 null 删除与 boolean 空串 |
| `xlinkNS` | [packages/runtime-dom/src/modules/attrs.ts:14](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L14) | `xlink:` 前缀走 setAttributeNS |
| `compatCoerceAttr` | [packages/runtime-dom/src/modules/attrs.ts:54](../../../vue/packages/runtime-dom/src/modules/attrs.ts#L54) | 2.x 枚举 attr 强转与 false 值语义 |
| `export function patchDOMProp` | [packages/runtime-dom/src/modules/props.ts:6](../../../vue/packages/runtime-dom/src/modules/props.ts#L6) | property 写入，含 innerHTML/value 两个特例 |
| `el._value` | [packages/runtime-dom/src/modules/props.ts:53](../../../vue/packages/runtime-dom/src/modules/props.ts#L53) | 存原始 value，避免非字符串被 stringify 后丢失 |
| `needRemove` | [packages/runtime-dom/src/modules/props.ts:110](../../../vue/packages/runtime-dom/src/modules/props.ts#L110) | 空值降级为 `''`/`0` 后补一次 removeAttribute |
| `export function addEventListener` | [packages/runtime-dom/src/modules/events.ts:16](../../../vue/packages/runtime-dom/src/modules/events.ts#L16) | 薄封装，供 vModelText 复用同一入口 |
| `export function removeEventListener` | [packages/runtime-dom/src/modules/events.ts:25](../../../vue/packages/runtime-dom/src/modules/events.ts#L25) | 与上对称 |
| `const veiKey` | [packages/runtime-dom/src/modules/events.ts:34](../../../vue/packages/runtime-dom/src/modules/events.ts#L34) | `Symbol('_vei')`，元素级 invoker 表键 |
| `export function patchEvent` | [packages/runtime-dom/src/modules/events.ts:36](../../../vue/packages/runtime-dom/src/modules/events.ts#L36) | 三分支：改 value / 新建 / 移除 |
| `function parseName` | [packages/runtime-dom/src/modules/events.ts:73](../../../vue/packages/runtime-dom/src/modules/events.ts#L73) | 剥 Once/Passive/Capture 并解析事件名 |
| `optionsModifierRE` | [packages/runtime-dom/src/modules/events.ts:70](../../../vue/packages/runtime-dom/src/modules/events.ts#L70) | 修饰符后缀正则，与防误判正则配对 |
| `const getNow` | [packages/runtime-dom/src/modules/events.ts:92](../../../vue/packages/runtime-dom/src/modules/events.ts#L92) | tick 级时间戳缓存，微任务清零 |
| `function createInvoker` | [packages/runtime-dom/src/modules/events.ts:95](../../../vue/packages/runtime-dom/src/modules/events.ts#L95) | 恒定监听器 + 可变 value 的包装器 |
| `_vts` | [packages/runtime-dom/src/modules/events.ts:114](../../../vue/packages/runtime-dom/src/modules/events.ts#L114) | 事件时间戳与 attached 比较，丢弃传播期旧事件 |
| `invoker.attached` | [packages/runtime-dom/src/modules/events.ts:150](../../../vue/packages/runtime-dom/src/modules/events.ts#L150) | 挂载时刻，`_vts` 比较的另一侧 |
| `stopImmediatePropagation` | [packages/runtime-dom/src/modules/events.ts:119](../../../vue/packages/runtime-dom/src/modules/events.ts#L119) | 数组 handler 的短路标记改写点 |
| `sanitizeEventValue` | [packages/runtime-dom/src/modules/events.ts:154](../../../vue/packages/runtime-dom/src/modules/events.ts#L154) | dev 下拦截非函数 handler 并提示漏写 @ |
| `export const vModelText` | [packages/runtime-dom/src/directives/vModel.ts:61](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61) | 原生 input/textarea 的 v-model 实现 |
| `const getModelAssigner` | [packages/runtime-dom/src/directives/vModel.ts:21](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L21) | 从 `onUpdate:modelValue` 取赋值函数 |
| `assignKey` | [packages/runtime-dom/src/directives/vModel.ts:40](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L40) | `Symbol('_assign')`，元素上的赋值函数槽 |
| `initialValueKey` | [packages/runtime-dom/src/directives/vModel.ts:41](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L41) | 水合时记录 SSR 默认值以对比用户输入 |
| `onCompositionEnd` | [packages/runtime-dom/src/directives/vModel.ts:32](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L32) | 输入法确认后补派 input 事件 |
| `composing` | [packages/runtime-dom/src/directives/vModel.ts:120](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L120) | beforeUpdate 里跳过未确认的输入 |
| `export const vModelDynamic` | [packages/runtime-dom/src/directives/vModel.ts:365](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L365) | 按 tagName/type 转发到四个具体指令 |
| `resolveDynamicModel` | [packages/runtime-dom/src/directives/vModel.ts:382](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L382) | 动态 v-model 的分派表 |
| `export const vShow` | [packages/runtime-dom/src/directives/vShow.ts:13](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L13) | 四个钩子，含 transition 协同分支 |
| `vShowOriginalDisplay` | [packages/runtime-dom/src/directives/vShow.ts:4](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L4) | `Symbol('_vod')`，用户原始 display |
| `vShowHidden` | [packages/runtime-dom/src/directives/vShow.ts:5](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L5) | `Symbol('_vsh')`，当前隐藏态 |
| `setDisplay` | [packages/runtime-dom/src/directives/vShow.ts:51](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L51) | 显示还原 `_vod` / 隐藏写 none，同步 `_vsh` |
| `resolveOriginalDisplay` | [packages/runtime-dom/src/directives/vShow.ts:58](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L58) | 水合时用 scratch 元素反推原 display |
| `export const withModifiers` | [packages/runtime-dom/src/directives/vOn.ts:52](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L52) | 运行期修饰符包装，带 `_withMods` 缓存 |
| `export const withKeys` | [packages/runtime-dom/src/directives/vOn.ts:91](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L91) | 按键修饰符守卫，含别名表与 2.x keyCode |
| `modifierGuards` | [packages/runtime-dom/src/directives/vOn.ts:30](../../../vue/packages/runtime-dom/src/directives/vOn.ts#L30) | stop/prevent/self/系统键/鼠标键的判定表 |
| `export const vtcKey` | [packages/runtime-dom/src/components/Transition.ts:35](../../../vue/packages/runtime-dom/src/components/Transition.ts#L35) | `Symbol('_vtc')`，元素上的过渡类集合 |
| `export function resolveTransitionProps` | [packages/runtime-dom/src/components/Transition.ts:121](../../../vue/packages/runtime-dom/src/components/Transition.ts#L121) | 把用户 props 归一成六个 DOM 钩子 |
| `makeEnterHook` | [packages/runtime-dom/src/components/Transition.ts:209](../../../vue/packages/runtime-dom/src/components/Transition.ts#L209) | 进入钩子，双 rAF 切 from/to 类 |
| `nextFrame` | [packages/runtime-dom/src/components/Transition.ts:364](../../../vue/packages/runtime-dom/src/components/Transition.ts#L364) | 双 requestAnimationFrame |
| `whenTransitionEnds` | [packages/runtime-dom/src/components/Transition.ts:372](../../../vue/packages/runtime-dom/src/components/Transition.ts#L372) | 用 `_endId` 代际标记识别陈旧回调 |
| `addTransitionClass` | [packages/runtime-dom/src/components/Transition.ts:345](../../../vue/packages/runtime-dom/src/components/Transition.ts#L345) | 加类同时记入 `_vtc` |
| `forceReflow` | [packages/runtime-dom/src/components/Transition.ts:502](../../../vue/packages/runtime-dom/src/components/Transition.ts#L502) | 强制同步重排，让起始态生效 |
| `onLeave(` | [packages/runtime-dom/src/components/Transition.ts:262](../../../vue/packages/runtime-dom/src/components/Transition.ts#L262) | 离开钩子，先 reflow 再加 active 类 |
| `onUpdated` | [packages/runtime-dom/src/components/TransitionGroup.ts:104](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L104) | FLIP 三段式主循环，读写分离 |
| `positionMap` | [packages/runtime-dom/src/components/TransitionGroup.ts:46](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L46) | 旧位置表，渲染阶段写入 |
| `recordPosition` | [packages/runtime-dom/src/components/TransitionGroup.ts:236](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L236) | 批量读新位置 |
| `applyTranslation` | [packages/runtime-dom/src/components/TransitionGroup.ts:240](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L240) | 写反向 translate 并钉住视觉位置 |
| `hasCSSTransform` | [packages/runtime-dom/src/components/TransitionGroup.ts:311](../../../vue/packages/runtime-dom/src/components/TransitionGroup.ts#L311) | 探是否有实际 transform 过渡，决定是否 FLIP |
| `export function defineCustomElement` | [packages/runtime-dom/src/apiCustomElement.ts:168](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L168) | 每次调用生成一个 VueElement 子类 |
| `export class VueElement` | [packages/runtime-dom/src/apiCustomElement.ts:203](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L203) | Web Components 基类，含 shadowRoot/attrs 同步 |
| `_isVueCE` | [packages/runtime-dom/src/apiCustomElement.ts:207](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L207) | patchProp 识别 Vue CE 的标记 |
| `_setProp` | [packages/runtime-dom/src/apiCustomElement.ts:524](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L524) | 写 props 并按需更新 + 反射回 attribute |
| `_update` | [packages/runtime-dom/src/apiCustomElement.ts:563](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L563) | `render(vnode, this._root)`，CE 的重渲染入口 |
| `connectedCallback` | [packages/runtime-dom/src/apiCustomElement.ts:283](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L283) | 找最近 VueElement 父级以打通 provide/inject |
| `useHost` | [packages/runtime-dom/src/apiCustomElement.ts:816](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L816) | 读 `instance.ce` |
| `useShadowRoot` | [packages/runtime-dom/src/apiCustomElement.ts:840](../../../vue/packages/runtime-dom/src/apiCustomElement.ts#L840) | 读 CE 的 shadowRoot |
| `export function useCssVars` | [packages/runtime-dom/src/helpers/useCssVars.ts:21](../../../vue/packages/runtime-dom/src/helpers/useCssVars.ts#L21) | SFC cssVars 运行时注入，与 07 的 compileStyle 对应 |
| `export function useCssModule` | [packages/runtime-dom/src/helpers/useCssModule.ts:4](../../../vue/packages/runtime-dom/src/helpers/useCssModule.ts#L4) | SFC module 注入，读 `type.__cssModules` |
| `export const render` | [packages/runtime-dom/src/index.ts:96](../../../vue/packages/runtime-dom/src/index.ts#L96) | 懒包装，首次调用才建 renderer |
| `export const hydrate` | [packages/runtime-dom/src/index.ts:100](../../../vue/packages/runtime-dom/src/index.ts#L100) | 懒包装，走 ensureHydrationRenderer |
| `export const createApp` | [packages/runtime-dom/src/index.ts:104](../../../vue/packages/runtime-dom/src/index.ts#L104) | mount 包装：选择器解析、in-DOM 模板、清空容器 |
| `export const createSSRApp` | [packages/runtime-dom/src/index.ts:154](../../../vue/packages/runtime-dom/src/index.ts#L154) | 水合版 createApp，mount 第二参为 true |
| `rendererOptions` | [packages/runtime-dom/src/index.ts:72](../../../vue/packages/runtime-dom/src/index.ts#L72) | `extend({patchProp}, nodeOps)`，两份实现的合流点 |
| `ensureRenderer` | [packages/runtime-dom/src/index.ts:80](../../../vue/packages/runtime-dom/src/index.ts#L80) | 惰性 createRenderer，tree-shaking 的关键 |
| `resolveRootNamespace` | [packages/runtime-dom/src/index.ts:173](../../../vue/packages/runtime-dom/src/index.ts#L173) | 按容器类型决定根 namespace |
| `normalizeContainer` | [packages/runtime-dom/src/index.ts:234](../../../vue/packages/runtime-dom/src/index.ts#L234) | 选择器 → 元素，ShadowRoot 关闭态告警 |
| `initDirectivesForSSR` | [packages/runtime-dom/src/index.ts:300](../../../vue/packages/runtime-dom/src/index.ts#L300) | 给 vModel*/vShow 挂 getSSRProps |
| `export interface RendererOptions` | [packages/runtime-core/src/renderer.ts:119](../../../vue/packages/runtime-core/src/renderer.ts#L119) | host 能力契约本体，14 个成员 |
| `cloneNode` | [packages/runtime-core/src/renderer.ts:147](../../../vue/packages/runtime-core/src/renderer.ts#L147) | 声明但零调用，死选项 |
| `insert: hostInsert` | [packages/runtime-core/src/renderer.ts:369](../../../vue/packages/runtime-core/src/renderer.ts#L369) | host 能力解构起点，H-RENDER-TO-DOM 的边界 |
| `hostCreateElement` | [packages/runtime-core/src/renderer.ts:687](../../../vue/packages/runtime-core/src/renderer.ts#L687) | mountElement 第一步 |
| `hostSetElementText` | [packages/runtime-core/src/renderer.ts:697](../../../vue/packages/runtime-core/src/renderer.ts#L697) | 先 children 后 props 的次序证据 |
| `hostPatchProp` | [packages/runtime-core/src/renderer.ts:720](../../../vue/packages/runtime-core/src/renderer.ts#L720) | 遍历 props 的唯一出口 |
| `hostInsert(el, container, anchor)` | [packages/runtime-core/src/renderer.ts:757](../../../vue/packages/runtime-core/src/renderer.ts#L757) | 挂载最后一步 |
| `hostSetScopeId` | [packages/runtime-core/src/renderer.ts:786](../../../vue/packages/runtime-core/src/renderer.ts#L786) | scopeId 写入点 |
| `hostInsertStaticContent` | [packages/runtime-core/src/renderer.ts:558](../../../vue/packages/runtime-core/src/renderer.ts#L558) | Static 挂载，非空断言 |
| `hostParentNode` | [packages/runtime-core/src/renderer.ts:1025](../../../vue/packages/runtime-core/src/renderer.ts#L1025) | container 推导，仅在三种情况下真查 DOM |
| `hostNextSibling` | [packages/runtime-core/src/renderer.ts:2381](../../../vue/packages/runtime-core/src/renderer.ts#L2381) | Fragment 区间遍历 |
| `hostRemove` | [packages/runtime-core/src/renderer.ts:2385](../../../vue/packages/runtime-core/src/renderer.ts#L2385) | 区间末端删除 |
| `injectPrefix` | [packages/compiler-core/src/transforms/vBind.ts:75](../../../vue/packages/compiler-core/src/transforms/vBind.ts#L75) | `.prop`/`.attr` 前缀的编译期注入点 |
| `export const stringifyStatic` | [packages/compiler-dom/src/transforms/stringifyStatic.ts:77](../../../vue/packages/compiler-dom/src/transforms/stringifyStatic.ts#L77) | 静态内容压成 createStaticVNode 的决策处 |
| `export function createStaticVNode` | [packages/runtime-core/src/vnode.ts:786](../../../vue/packages/runtime-core/src/vnode.ts#L786) | Static vnode 与 staticCount 的产出处 |
| `const resolveTarget` | [packages/runtime-core/src/components/Teleport.ts:45](../../../vue/packages/runtime-core/src/components/Teleport.ts#L45) | querySelector 的唯一消费点 |
| `export const nodeOps` | [packages/runtime-test/src/nodeOps.ts:239](../../../vue/packages/runtime-test/src/nodeOps.ts#L239) | 11 键纯内存宿主，host 契约的活文档 |
| `logNodeOp` | [packages/runtime-test/src/nodeOps.ts:60](../../../vue/packages/runtime-test/src/nodeOps.ts#L60) | 记录 host 调用序列，排查自定义 renderer 的入口 |
