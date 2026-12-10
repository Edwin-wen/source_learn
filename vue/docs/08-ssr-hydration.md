---
doc_id: FLOW-08
title: SSR 渲染与水合（renderToString / compiler-ssr / hydration / 懒水合）
owner: vue-ssr
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "renderToString / unrollBuffer / resolveTeleports / stopWatchers"
  - "createBuffer / SSRBuffer / SSRBufferItem / PushFn"
  - "renderComponentVNode / renderComponentSubTree / renderVNode / renderElementVNode"
  - "applySSRDirectives / renderTeleportVNode"
  - "五种流式输出 renderToSimpleStream / renderToNodeStream / renderToWebStream / pipeToNodeWritable / pipeToWebWritable"
  - "server-renderer/src/helpers 下的 ssrRenderAttrs / ssrRenderSlot / ssrRenderList / ssrRenderComponent / ssrRenderSuspense / ssrRenderTeleport / ssrInterpolate / ssrGetDirectiveProps / ssrCompile"
  - "compiler-ssr 的 compile / ssrCodegenTransform / processChildren 与 transforms/ 下 13 个 ssr* 文件（7 个 ssrTransform* + ssrVFor/ssrVIf/ssrVModel/ssrVShow + 2 个 ssrInject*）"
  - "hydration.ts 的 createHydrationFunctions / hydrateNode / hydrateElement / hydrateChildren / propHasMismatch / isMismatchAllowed 家族"
  - "hydrationStrategies.ts 的四个懒水合策略与 forEachElement"
  - "runtime-dom 的 hydrate / createSSRApp / ensureHydrationRenderer 接线"
scope_out:
  - "vnode 创建与 patch 主干（FLOW-04）"
  - "patchProp 的 DOM 实现与 v-show/v-model 指令本体（FLOW-06）"
  - "模板编译普通 transform 与 codegen（FLOW-03）"
  - "组件实例创建与生命周期钩子注册的完整语义（FLOW-05）"

entry_anchor: "renderToString @ packages/server-renderer/src/renderToString.ts:70"
exit_anchor:  "createHydrationFunctions @ packages/runtime-core/src/hydration.ts:92"

handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-SSR"
    from: "同一份 VNode 树（type / shapeFlag / children / props），patchFlag 与 dynamicChildren 在服务端无意义"
    to: "renderVNode 在服务端递归遍历同一棵树，只读字段不建节点"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-SSR-TO-HYDRATE"
    from: "SSR 输出的 HTML 结构与注释锚点（<!--[--> / <!--]--> / <!--teleport start anchor-->），以及 createSSRApp 的 mount(container, true) 显式水合开关"
    to: "客户端 hydrate 时按 DOM 节点复用，只对 value/on*/.prop/dynamicProps 重放 patchProp，其余信任服务端输出"
  - peer: FLOW-09
    direction: in
    anchor_id: "H-BUILD-ALL"
    from: "__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__ 与 __SSR__/__CJS__ 的编译期取值"
    to: "本文件判断 mismatch 详情与网络流 API 在生产产物里是否保留"

open_questions:
  - "任务书问 `data-server-rendered` 在哪写入/读取，本树全仓库 grep 该字符串为 0 命中：3.5.47 用 createSSRApp 的 mount(container, true) 显式选择水合（packages/runtime-dom/src/index.ts:154-171），不再写属性标记。任务书此处描述属于 2.x 遗留。"
  - "任务书说 SSRContext 有 `ctx.modules`、`ctx.nonce`、`ctx.scopeId` 三个字段：本树 SSRContext 只声明了 teleports/__teleportBuffers/__watcherHandles 加一个任意索引签名（packages/server-renderer/src/render.ts:50-61），全包 grep `modules` 与 `nonce` 在 server-renderer 下均 0 命中。`scopeId` 走的是 vnode.scopeId 与编译期 options.scopeId，不是运行期 ctx 字段。三个字段可能是 2.x / 旧版文档遗留。"
  - "任务书列 5 个流式入口并给 `renderToSimpleStream(60)` 等行号，实测行号为 60/114/152/133/189，全部吻合；但 `renderToStream`（104）是 @deprecated 的转发壳，任务书未提。"
  - "transforms/ 下 13 个 ssr* 文件并非都是 `ssrTransform*`：实际只有 7 个以该前缀命名（Component/Element/SlotOutlet/Suspense/Teleport/TransitionGroup/Transition），另有 ssrVFor/ssrVIf/ssrVModel/ssrVShow 与 ssrInject* 各两个。任务书「13 个 ssrTransform*」的说法不准确；其中 Transition 与 TransitionGroup 两个的 SSR 处理本文件按 scope 未逐行核对。"
---

## 1. 一句话总览

SSR 与 CSR 是**两套互不兼容的产物生成方式**，共享的只有 vnode 的字段语义：服务端要么把同一棵 vnode 树用 `renderVNode` 递归成字符串（[`packages/server-renderer/src/render.ts:241`](../../../vue/packages/server-renderer/src/render.ts#L241)），要么直接用 `compiler-ssr` 编译出的 `ssrRender(proxy, push, ...)` 函数往 `push` 里塞字符串片段（[`packages/server-renderer/src/render.ts:170-171`](../../../vue/packages/server-renderer/src/render.ts#L170-L171)）；客户端则用 `createSSRApp` 的 `mount(container, true)` 走 `hydrate`（[`packages/runtime-dom/src/index.ts:154-171`](../../../vue/packages/runtime-dom/src/index.ts#L154-L171) → [`packages/runtime-core/src/apiCreateApp.ts:395`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L395)），`hydrateNode` 顺着既有 DOM 逐个 `adopt` 节点并把 `vnode.el` 指过去（[`packages/runtime-core/src/hydration.ts:159`](../../../vue/packages/runtime-core/src/hydration.ts#L159)），只在 `value`/`on*`/`.prop`/`dynamicProps` 这几类 key 上重放 `patchProp`（[`packages/runtime-core/src/hydration.ts:536-549`](../../../vue/packages/runtime-core/src/hydration.ts#L536-L549)）。

一句话记住三个不变量：**服务端不建 DOM、不建 render effect、不注册除 `onServerPrefetch` 外的任何生命周期钩子**；**客户端水合不建节点、只认领节点，认领失败就 `patch(null, ...)` 整段重建**；**两边 HTML 不一致时 client 只告警不修复（生产）**。

## 2. 时序图

```mermaid
flowchart TD
    subgraph SERVER["服务端 renderToString"]
        S1["renderToString(input, ctx)<br/>renderToString.ts:70"] --> S2["createVNode(input._component)<br/>renderToString.ts:80"]
        S2 --> S3["input.provide(ssrContextKey, ctx)<br/>renderToString.ts:83"]
        S3 --> S4["renderComponentVNode<br/>render.ts:94"]
        S4 --> S5["createComponentInstance<br/>render.ts:99"]
        S5 --> S6["setupComponent(instance, true)<br/>render.ts:105"]
        S6 --> S7{"有 ssrRender ?"}
        S7 -->|"是"| S8["ssrRender(proxy, push, ...)<br/>render.ts:208"]
        S7 -->|"否"| S9["renderComponentRoot + renderVNode<br/>render.ts:224-230"]
        S8 --> S10["createBuffer 的 push<br/>render.ts:69"]
        S9 --> S10
        S10 --> S11["SSRBuffer 嵌套数组<br/>render.ts:45"]
        S11 --> S12["unrollBuffer / nestedUnrollBuffer<br/>renderToString.ts:52"]
        S12 --> S13["resolveTeleports(ctx)<br/>renderToString.ts:89"]
        S13 --> S14["HTML 字符串"]
    end

    subgraph CLIENT["客户端 createSSRApp 水合"]
        C1["createSSRApp<br/>runtime-dom/index.ts:154"] --> C2["ensureHydrationRenderer<br/>runtime-dom/index.ts:87"]
        C2 --> C3["app.mount(container, true)<br/>runtime-dom/index.ts:166"]
        C3 --> C4{"isHydrate && hydrate ?"}
        C4 -->|"是"| C5["hydrate(vnode, container)<br/>apiCreateApp.ts:395"]
        C5 --> C6["createHydrationFunctions 产出的 hydrate<br/>hydration.ts:119"]
        C6 --> C7["hydrateNode(container.firstChild, vnode)<br/>hydration.ts:137"]
        C7 --> C8["vnode.el = node 认领<br/>hydration.ts:159"]
        C8 --> C9{"按 type / shapeFlag 分派"}
        C9 -->|"ELEMENT / TEXT / STATIC"| C10["hydrateElement + hydrateChildren<br/>hydration.ts:382 / 594"]
        C9 -->|"节点类型或标签名不匹配"| C11["handleMismatch：remove 后 patch(null,...)<br/>hydration.ts:716"]
        C9 -->|"COMPONENT"| C12["mountComponent(vnode,...)<br/>hydration.ts:298"]
        C10 --> C14["flushPostFlushCbs，完成复用<br/>hydration.ts:133"]
        C11 --> C14
        C12 --> C13["componentUpdateFn 见 el 非空 → hydrateNode 子树<br/>renderer.ts:1383"]
        C13 --> C14
    end

    S14 -.->|"HTML 传输"| C1
```

## 3. 分阶段详解

### ① 两条 SSR 路径：运行时渲染 vs 编译产物（必答 1）

`renderToString` 是唯一入口（[`packages/server-renderer/src/renderToString.ts:70`](../../../vue/packages/server-renderer/src/renderToString.ts#L70)），它先归一化输入：传 `VNode` 时包一层 `createApp({ render: () => input })` 递归自己（[`renderToString.ts:74-77`](../../../vue/packages/server-renderer/src/renderToString.ts#L74-L77)），传 `App` 时手搓 `createVNode(input._component, input._props)` 并补 `appContext`（[`renderToString.ts:80-81`](../../../vue/packages/server-renderer/src/renderToString.ts#L80-L81)）。**关键一行是 [`renderToString.ts:83`](../../../vue/packages/server-renderer/src/renderToString.ts#L83)**：把用户传的 `SSRContext` 用 `ssrContextKey`（[`packages/runtime-core/src/helpers/useSsrContext.ts:4`](../../../vue/packages/runtime-core/src/helpers/useSsrContext.ts#L4)）注入 app 的 provides，之后任何组件 `useSSRContext()` 都能拿到同一个对象——这也是 SSR 里唯一一条"跨组件共享可变状态"的合法通道。

两条路径的分叉在 `renderComponentSubTree`（[`packages/server-renderer/src/render.ts:141`](../../../vue/packages/server-renderer/src/render.ts#L141)）：

- **编译路径**：`const ssrRender = instance.ssrRender || comp.ssrRender`（[`render.ts:170`](../../../vue/packages/server-renderer/src/render.ts#L170)），有则直接调用（[`render.ts:208`](../../../vue/packages/server-renderer/src/render.ts#L208)），把 `instance.proxy`、`push`、`instance.props/setupState/data/ctx` 一起传进去当绑定。若组件只有 `template` 而没有 render/ssrRender，就地 `ssrCompile(comp.template, instance)`（[`render.ts:167`](../../../vue/packages/server-renderer/src/render.ts#L167)），但那要 `__CJS__` 构建，ESM 构建直接抛错（[`packages/server-renderer/src/helpers/ssrCompile.ts:22`](../../../vue/packages/server-renderer/src/helpers/ssrCompile.ts#L22) 起）。
- **运行时路径**：`instance.render` 存在时 `renderVNode(push, instance.subTree = renderComponentRoot(instance), ...)`（[`render.ts:224-230`](../../../vue/packages/server-renderer/src/render.ts#L224-L230)）。
- 两条都没有 → `warn` + `push('<!---->')`（[`render.ts:232-234`](../../../vue/packages/server-renderer/src/render.ts#L232-L234)），顺序是「编译优先、运行时兜底」。

因此本树的 `renderToString` **两条都走**，取决于组件有没有编译产物。纯 SFC + `compileTemplate({ ssr: true })` 的产物落在 `component.ssrRender` 上，走快路径；手写 `render()` 或 JSX 组件没有 `ssrRender`，落到 `renderVNode` 的慢路径。同一个 app 里两种组件可以混排——`renderVNode` 的分支里遇到组件仍然 `push(renderComponentVNode(...))`（[`render.ts:284`](../../../vue/packages/server-renderer/src/render.ts#L284)），递归时重新做一次上面这个判断，所以快慢路径是**逐组件**而不是全树统一的。

### ② 运行时渲染遍历：一次深度优先的字符串拼接（必答 3）

`renderVNode`（[`render.ts:241`](../../../vue/packages/server-renderer/src/render.ts#L241)）先处理指令：`if (dirs) vnode.props = applySSRDirectives(vnode, props, dirs)`（[`render.ts:248-249`](../../../vue/packages/server-renderer/src/render.ts#L248-L249)）。`applySSRDirectives`（[`render.ts:387`](../../../vue/packages/server-renderer/src/render.ts#L387)）只做一件事——遍历每个 binding 取 `dir.getSSRProps`，把非空结果 `mergeProps(rawProps || {}, ...toMerge)`（[`render.ts:403`](../../../vue/packages/server-renderer/src/render.ts#L403)）。**没有 `getSSRProps` 的指令在服务端等价于不存在**，这是 SSR 指令支持的全部约定。

然后按 `type` 的原始值分派：`Text` → `escapeHtml(children)`（[`render.ts:253-254`](../../../vue/packages/server-renderer/src/render.ts#L253-L254)）、`Comment` → `<!--...-->` 或 `<!---->`（[`render.ts:256-262`](../../../vue/packages/server-renderer/src/render.ts#L256-L262)）、`Static` → 原样 push（[`render.ts:263-264`](../../../vue/packages/server-renderer/src/render.ts#L263-L264)）、`Fragment` → 前后各写一个注释锚点再递归（[`render.ts:266-279`](../../../vue/packages/server-renderer/src/render.ts#L266-L279)）。**只有走到 `default` 分支才看 `shapeFlag`**（[`render.ts:280`](../../../vue/packages/server-renderer/src/render.ts#L280)）：`ELEMENT` → `renderElementVNode`、`COMPONENT` → `push(renderComponentVNode(...))`（注意是把返回的 buffer 当 item push 进父 buffer，形成嵌套）、`TELEPORT` → `renderTeleportVNode`、`SUSPENSE` → 直接渲染 `vnode.ssContent`（[`render.ts:287-288`](../../../vue/packages/server-renderer/src/render.ts#L287-L288)），没有 fallback 判定。

`renderElementVNode`（[`render.ts:310`](../../../vue/packages/server-renderer/src/render.ts#L310)）是所有开销的集中地：先 `openTag = <${tag}`，有 props 就 `ssrRenderAttrs(props, tag)` 拼上去（[`render.ts:321`](../../../vue/packages/server-renderer/src/render.ts#L321)），再处理 scoped CSS 的 scopeId 链（[`render.ts:336-354`](../../../vue/packages/server-renderer/src/render.ts#L336-L354)，含"沿 `curVnode === curParent.subTree` 向上继承"这一段），最后 `push(openTag + '>')`（[`render.ts:356`](../../../vue/packages/server-renderer/src/render.ts#L356)）。**`isVoidTag(tag)` 为真时连闭合标签都不写**（[`render.ts:357`](../../../vue/packages/server-renderer/src/render.ts#L357)）。子内容有三种来源且有优先级：`innerHTML` > `textContent` > `textarea` 的 `value` > `TEXT_CHILDREN` / `ARRAY_CHILDREN`（[`render.ts:358-382`](../../../vue/packages/server-renderer/src/render.ts#L358-L382)）。

### ③ 缓冲与流式：SSRBuffer 为什么要嵌套（必答 2）

`createBuffer()`（[`render.ts:69`](../../../vue/packages/server-renderer/src/render.ts#L69)）返回的 `push` 有两个巧思。其一 **`appendable` 合并**：上一条是字符串且本条也是字符串时，直接 `buffer[buffer.length-1] += item` 而不是新开一格（[`render.ts:78-82`](../../../vue/packages/server-renderer/src/render.ts#L78-L82)），否则 `<div>`+`text`+`</div>` 会产生几千个数组元素。其二 **`hasAsync` 冒泡**：只要压入的是 Promise，或者是一个自带 `hasAsync` 的子 buffer，就 `buffer.hasAsync = true`（[`render.ts:85-89`](../../../vue/packages/server-renderer/src/render.ts#L85-L89)）。

为什么必须是嵌套数组而不是扁平列表？因为**组件的 buffer 在父组件渲染到一半时才产生**，而且可能是 Promise。父 buffer 只能先把这个"未来会变成字符串的东西"当占位符放进去，等子组件渲染完再回填。`SSRBufferItem = string | SSRBuffer | Promise<SSRBuffer>`（[`render.ts:46`](../../../vue/packages/server-renderer/src/render.ts#L46)）就是这个占位符的类型。

`unrollBuffer`（[`renderToString.ts:52`](../../../vue/packages/server-renderer/src/renderToString.ts#L52)）转调 `nestedUnrollBuffer`（[`renderToString.ts:14`](../../../vue/packages/server-renderer/src/renderToString.ts#L14)），后者用 `hasAsync` 做**两档策略**：整条 buffer 没有 async 就一次 `unrollBufferSync` 纯同步拼完（[`renderToString.ts:19-21`](../../../vue/packages/server-renderer/src/renderToString.ts#L19-L21)，实现在 `:56`），有 async 才逐项检查、遇到 Promise 就 `.then` 后原地回填 `buffer[i] = nestedItem` 并从同下标续跑（[`renderToString.ts:31-36`](../../../vue/packages/server-renderer/src/renderToString.ts#L31-L36)）。这个"原地回填 + 续跑"是必要的：如果从 0 重来，已经 await 过的 Promise 会被重复展开，复杂度退化成 O(n²)。

流式侧是完全平行的一套：`renderToSimpleStream`（[`packages/server-renderer/src/renderToStream.ts:60`](../../../vue/packages/server-renderer/src/renderToStream.ts#L60)）把 `unrollBuffer(buffer, stream)`（`:82`）当成"边展开边 push"，其内部 `unrollBuffer`（[`renderToStream.ts:25`](../../../vue/packages/server-renderer/src/renderToStream.ts#L25)）同样先看 `hasAsync`——有 async 就 `await` 后 `stream.push`，没有就走纯同步的 `unrollBufferSync`（[`renderToStream.ts:48`](../../../vue/packages/server-renderer/src/renderToStream.ts#L48)）。其余四个入口都是壳：`renderToNodeStream`（[`renderToStream.ts:114`](../../../vue/packages/server-renderer/src/renderToStream.ts#L114)）在 ESM 构建下直接抛错；`pipeToNodeWritable`（`:133`）、`renderToWebStream`（`:152`）、`pipeToWebWritable`（`:189`）各自提供一个 `SimpleReadable`（[`renderToStream.ts:20`](../../../vue/packages/server-renderer/src/renderToStream.ts#L20) 接口：只需 `push` 与 `destroy`）适配器。已废弃的 `renderToStream`（`:104`）只是打一行警告转调 Node 流。

### ④ compiler-ssr 的产物与它关掉的优化（必答 6 / 7）

`compile()`（[`packages/compiler-ssr/src/index.ts:34`](../../../vue/packages/compiler-ssr/src/index.ts#L34)）在合并 options 时硬写死三个值：`prefixIdentifiers: true`（[`index.ts:45`](../../../vue/packages/compiler-ssr/src/index.ts#L45)）、`cacheHandlers: false`（[`index.ts:47`](../../../vue/packages/compiler-ssr/src/index.ts#L47)）、`hoistStatic: false`（[`index.ts:48`](../../../vue/packages/compiler-ssr/src/index.ts#L48)），且 `transform()` 里再写一次 `hoistStatic: false`（[`index.ts:59`](../../../vue/packages/compiler-ssr/src/index.ts#L59)）。

- `prefixIdentifiers: true` 是因为 SSR 产物是**独立函数体**，所有表达式必须显式 `_ctx.xxx` 前缀，不能靠 `with(this)`（注释 `index.ts:44` 直说 "compiler-ssr doesn't have size concern"）。
- `cacheHandlers: false`：事件处理器的内联缓存是为"同一节点反复 patch 时不新建闭包"服务的，SSR 只渲染一次，缓存纯属浪费。
- `hoistStatic: false`：静态提升是把 vnode 提到 render 函数外复用，SSR 根本不产 vnode。**对照客户端**：[`packages/vue/src/index.ts:63`](../../../vue/packages/vue/src/index.ts#L63) 与 [`packages/compiler-sfc/src/compileTemplate.ts:226`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L226) 都显式 `hoistStatic: true`。这三行就是"SSR 产物和客户端产物不一样"的根因。

产物形态由 `ssrCodegenTransform`（[`packages/compiler-ssr/src/ssrCodegenTransform.ts:38`](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L38)）决定。它的核心是 `pushStringPart`（[`ssrCodegenTransform.ts:114`](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L114)）：维护一个 `currentString` 模板字面量，新片段来了就看上一段是不是字符串，是就直接拼接、不是就 push（`:120-127`）；一旦遇到需要"打断"的语句（`if`/`for`/`ssrRenderSuspense` 这类），`pushStatement`（`:129`）把 `currentString` 置 null 并另起一条语句。于是散落在 `processChildren`（`:154`）里的 `pushStringPart('<div>')` 会被自动聚成 `_push(\`<div>...\`)`，而不是一行一个 `_push`。

`processChildren` 逐个 AST 节点分派（`:154-238`）：`TEXT` 直接转义进字符串、`COMMENT` 写注释、`INTERPOLATION` 变成 `SSR_INTERPOLATE` 调用、`IF`/`FOR` 交给 `ssrProcessIf`/`ssrProcessFor`、`ELEMENT` 按 `tagType` 再分 `ssrProcessElement`/`ssrProcessComponent`/`ssrProcessSlotOutlet`。`processChildrenAsStatement`（`:242`）是它的包装：新建 child context（`:248`）后取 `createBlockStatement`，供 `if`/`for`/`slot` 这种需要独立函数体的场景用。

四个特殊指令/组件：

- **`v-show`**：`ssrTransformShow`（[`packages/compiler-ssr/src/transforms/ssrVShow.ts:11`](../../../vue/packages/compiler-ssr/src/transforms/ssrVShow.ts#L11)）编译成 `style: exp ? null : { display: 'none' }` 的三元表达式，**不产生任何运行期指令代码**。
- **`v-model`**：`ssrTransformModel`（[`transforms/ssrVModel.ts:27`](../../../vue/packages/compiler-ssr/src/transforms/ssrVModel.ts#L27)）除了常规 value 绑定，还会深度遍历 `select` 的 option 子节点补 `selected`（`:27-70` 的 `processSelectChildren`/`processOption`）。运行期由各 directive 的 `getSSRProps` 兜底：`vModelText.getSSRProps = ({ value }) => ({ value })`（[`packages/runtime-dom/src/directives/vModel.ts:418`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L418)）、radio/checkbox 按 `looseEqual`/`looseIndexOf` 补 `checked`（[`vModel.ts:420-438`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L420-L438)）、`vShow.getSSRProps` 在 `!value` 时返回 `{ style: { display: 'none' } }`（[`packages/runtime-dom/src/directives/vShow.ts:74-78`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L74-L78)）。
- **`Teleport`**：`ssrProcessTeleport`（[`transforms/ssrTransformTeleport.ts:18`](../../../vue/packages/compiler-ssr/src/transforms/ssrTransformTeleport.ts#L18)）生成 `_push(ssrRenderTeleport(_push, _push => {...}, target, disabled, _parent))`。
- **`Suspense`**：`ssrProcessSuspense`（[`transforms/ssrTransformSuspense.ts:62`](../../../vue/packages/compiler-ssr/src/transforms/ssrTransformSuspense.ts#L62)）生成 `ssrRenderSuspense(_push, slots)`；运行期 `ssrRenderSuspense`（[`packages/server-renderer/src/helpers/ssrRenderSuspense.ts:6`](../../../vue/packages/server-renderer/src/helpers/ssrRenderSuspense.ts#L6)）只调 `default`，**没有 fallback 概念**——源码注释明确要求它必须同步，因为产物是 `ssrRenderSuspense(_push, ...)` 而不是 `_push(ssrRenderSuspense(...))`，返回 Promise 会被静默丢弃。


### ⑤ SSR helpers 与「顺序无关」的水合判定（必答 5）

三个高频 helper 的要点：

- **`ssrRenderAttrs`**（[`packages/server-renderer/src/helpers/ssrRenderAttrs.ts:27`](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L27)）是属性序列化的总闸：先跳过 `shouldIgnoreProp` 白名单（`,key,ref,innerHTML,textContent,ref_key,ref_for`，`:23-25`）、所有 `on*`、`textarea` 的 `value`、以及 `.` 前缀的强制 property（`:33-41`）；`class`/`style` 走专用分支（`:45-48`），`className` 单独处理因为不能过 `normalizeClass`（`:49-54`，注释说明了原因）；`^` 前缀表示"强制当 attribute"，剥掉前缀后再走 `ssrRenderDynamicAttr`（`:44` / `:63`）。`ssrRenderDynamicAttr` 里 `isRenderableAttrValue` 为假直接返回空串（`:68-70`），boolean attr 渲染成裸属性名（`:76-80`），属性名不安全则告警丢弃（`:81-88`）。
- **`ssrRenderSlot`**（[`helpers/ssrRenderSlot.ts:24`](../../../vue/packages/server-renderer/src/helpers/ssrRenderSlot.ts#L24)）无条件用 `<!--[-->` / `<!--]-->` 包一层（`:35` / `:45`）——**模板编译出来的 slot 一律是 fragment**，这直接决定了客户端必须能用 `forEachElement` 的区间遍历跳过它们。空槽判定在 `ssrRenderSlotInner`（`:48`）：先试调 `slotFn`，返回数组就 `ensureValidVNode` 后渲染，返回 buffer 就逐项用正则 `isComment` 检查（`:72-100`、`:138-145`）——全是注释（`<!--[-->`/`<!--]-->`/`<!---->`）才算空，才走 fallback。
- **`ssrRenderList`**（[`helpers/ssrRenderList.ts:4`](../../../vue/packages/server-renderer/src/helpers/ssrRenderList.ts#L4)）覆盖五路：数组/字符串按 index（`:8-11`）、数字当 `1..n` 且必须正整数否则告警（`:12-23`）、可迭代对象用 `for...of`（`:25-29`）、普通对象遍历 `Object.keys`（`:30-36`）。

**为什么 class/style 的序列化顺序「看起来会」影响水合**——本树代码给出的结论是**不影响**，但这靠的是显式抹平而非巧合，正是 `propHasMismatch` 里两段专用逻辑存在的理由：

- `class` 在 SSR 侧是 `normalizeClass` 把数组/对象拍平成 `"a b c "` 再 `trim`（[`packages/shared/src/normalizeProp.ts:72-91`](../../../vue/packages/shared/src/normalizeProp.ts#L72-L91)），顺序由遍历序决定；客户端 `el.getAttribute('class')` 拿回的是浏览器保存的同一串。看起来应该相等，但 `class` 还可能被指令/transition 改过，所以比对时**不用字符串相等**，而是 `toClassSet` 转 `Set` 后 `isSetEqual`（[`hydration.ts:874`](../../../vue/packages/runtime-core/src/hydration.ts#L874) / `:970-984`）——顺序、重复、空白全部无关。
- `style` 同理：SSR 侧 `stringifyStyle` 逐 key 输出 `k:v;`（[`normalizeProp.ts:51-70`](../../../vue/packages/shared/src/normalizeProp.ts#L51-L70)，`--` 开头的 css var 不 hyphenate、`vendorPrefix` 会补前导 `-`），客户端比对前先 `toStyleMap` 拆成 `Map` 再 `isMapEqual`（[`hydration.ts:986-1009`](../../../vue/packages/runtime-core/src/hydration.ts#L986-L1009)），所以 `color:red;font-size:12px` 与 `font-size:12px;color:red` 视为相同。
- 反过来说，**这套"集合/映射等价"是有代价的**：它让水合**只报差异、不做归一化**。若你真的把顺序写进了业务语义（比如依赖 `style` 里同名属性后写覆盖前写），SSR 与客户端的最终计算值可能真的不同，而水合不会告警——这是唯一需要人工警惕的边角。

### ⑥ 水合算法：认领而不是创建（必答 8 / 10）

入口三层：`runtime-dom` 的 `hydrate`（[`packages/runtime-dom/src/index.ts:100`](../../../vue/packages/runtime-dom/src/index.ts#L100)）→ `ensureHydrationRenderer()`（[`index.ts:87`](../../../vue/packages/runtime-dom/src/index.ts#L87)）→ `createHydrationRenderer`（[`packages/runtime-core/src/renderer.ts:334`](../../../vue/packages/runtime-core/src/renderer.ts#L334)）→ `baseCreateRenderer(options, createHydrationFunctions)`，在闭包尾部解构出 `[hydrate, hydrateNode]`（[`renderer.ts:2526-2531`](../../../vue/packages/runtime-core/src/renderer.ts#L2526-L2531)）。`createSSRApp`（[`index.ts:154`](../../../vue/packages/runtime-dom/src/index.ts#L154)）不需要这套东西被用户手动调用，它把 `app.mount` 改写成 `mount(container, true, ...)`（[`index.ts:166`](../../../vue/packages/runtime-dom/src/index.ts#L166)），`true` 一路传到 [`apiCreateApp.ts:395`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L395) 的 `if (isHydrate && hydrate)`。

`hydrate`（[`packages/runtime-core/src/hydration.ts:119`](../../../vue/packages/runtime-core/src/hydration.ts#L119)）第一件事是**空容器兜底**：`!container.hasChildNodes()` 就 `patch(null, vnode, container)` 走完整挂载并告警（[`hydration.ts:120-130`](../../../vue/packages/runtime-core/src/hydration.ts#L120-L130)）。否则 `hydrateNode(container.firstChild!, vnode, ...)`（[`hydration.ts:132`](../../../vue/packages/runtime-core/src/hydration.ts#L132)），完事 `flushPostFlushCbs()` 再写 `container._vnode`。

`hydrateNode`（[`hydration.ts:137`](../../../vue/packages/runtime-core/src/hydration.ts#L137)）的复用判据是**位置 + 类型**，不是 key、不是 id：

1. `const isFragmentStart = isComment(node) && node.data === '['`（`:146`）——先看这个位置是不是 fragment 起始锚点。
2. **无条件 `vnode.el = node`**（`:159`）——先认领再验证，后面 `handleMismatch` 里会把 `vnode.el` 置回 null 再重建（`:740`）。
3. `patchFlag === BAIL` 时 `optimized = false` 且清空 `dynamicChildren`（`:166-168`），这是"手写 render 没走 block 优化"的降级口。
4. 按 `type` 分派：`Text` 要求 `domType === TEXT`，否则若 `children === ''` 就补一个空文本节点、否则 mismatch（`:173-182`）；文本内容不等时**直接改写 DOM** `(node as Text).data = vnode.children` 并告警（`:184-196`）——这是少数「dev 会修、prod 也修」的路径。
5. `Static` 分支（`:216-243`）是水合最精巧的一段：按 `vnode.staticCount` 连续吃掉 N 个兄弟节点，若构建期把静态内容 strip 掉了（`!(vnode.children).length`）就**从服务端 HTML 反向 adopt 内容**（`:227-233`），最后一个节点记为 `vnode.anchor`（`:235`）。这正是 FLOW-04 提到的 `staticCount` 唯一实际用途。
6. `ELEMENT` 分支（`:259-276`）同时校验 `domType` 与 `tagName.toLowerCase()`（`:262-263`）——大小写差异靠 `toLowerCase` 抹平，`isTemplateNode` 特判放过 `<template>`。
7. `COMPONENT` 分支（`:277-342`）**不自己递归**，而是 `mountComponent(vnode, container, null, ...)`（`:298`）。因为组件实例需要完整走一遍 `createComponentInstance` + `setupComponent`，然后在 `componentUpdateFn` 里靠 `if (el && hydrateNode)`（[`renderer.ts:1383`](../../../vue/packages/runtime-core/src/renderer.ts#L1383)）判定走水合分支，此时 `hydrateNode(el, instance.subTree, ...)`（[`renderer.ts:1396`](../../../vue/packages/runtime-core/src/renderer.ts#L1396)）。**「组件边界 = 一次 mountComponent 调用」是理解水合递归的关键**：水合不是纯 DFS，而是渲染树和实例创建交替进行。
8. `handleMismatch`（`:716`）的策略是**整段替换**：先 `remove(node)` 再 `patch(null, vnode, container, next, ...)`（`:757-768`），fragment 情况还要顺着锚点把区间内的多余节点全删掉（`:742-753`）。

**`data-server-rendered` 在本树不存在**：全仓库 grep 该字符串 0 命中。3.5.47 用 `createSSRApp` 的显式 `mount(container, true)` 取代了 2.x 的属性标记；`data-v-app` 只在纯客户端 `createApp` 的 `mount` 里写（[`packages/runtime-dom/src/index.ts:146`](../../../vue/packages/runtime-dom/src/index.ts#L146)）。

### ⑦ mismatch 判定与容忍（必答 9 / 11）

类型只有五种：`TEXT=0 / CHILDREN=1 / CLASS=2 / STYLE=3 / ATTRIBUTE=4`（[`hydration.ts:1042-1048`](../../../vue/packages/runtime-core/src/hydration.ts#L1042-L1048)），对应字符串 `text/children/class/style/attribute`（`:1050-1056`）。

`propHasMismatch`（`:853`）只检查三类 key：

- **`class`**：先看 `el.$cls` 这个临时属性（transition 的 `<template>` 包装会写它，`:867-869`），否则读 `getAttribute('class')`；比较用 `toClassSet` + `isSetEqual`（`:874`），**顺序无关**是刻意设计——类名顺序不影响层叠（注释 `:865-866`）。
- **`style`**：`getAttribute('style') || ''` 对比 `isString ? 原值 : stringifyStyle(normalizeStyle(...))`（`:878-883`），再 `toStyleMap` 转 `Map` 后 `isMapEqual`（`:900`）。这里叠了两个补偿：`v-show` 为假时手动往 expected 里塞 `display: none`（`:887-894`），以及 `resolveCssVars`（`:1011`）把组件 `getCssVars()` 的 `--xxx` 补进 expected（`:1017-1023`）——后者是因为 css-vars 在 SSR 阶段由编译器注入，客户端 vnode props 里根本没有。
- **已知属性**：仅当 `el instanceof SVGElement && isKnownSvgAttr(key)` 或 `el instanceof HTMLElement && (isBooleanAttr(key) || isKnownHtmlAttr(key))` 才比（`:904-907`）。boolean attr 比 `hasAttribute`（`:912`），其余比字符串；`hidden` 单独走 `normalizeHiddenValue`（`:908-910`），`textarea.value` 因 `hasAttribute` 读不到而单独取 `.value`（`:920-922`）。

容忍机制是 **`data-allow-mismatch` 属性**（`allowMismatchAttr`，`:1040`），三层查找合计四个函数：

| 函数 | 位置 | 查找范围 |
| --- | --- | --- |
| `isMismatchAllowed` | [`hydration.ts:1058`](../../../vue/packages/runtime-core/src/hydration.ts#L1058) | 仅对 TEXT/CHILDREN 沿 `parentElement` 向上冒泡找属性（`:1066-1068`），其余类型只看当前元素 |
| `isMismatchAllowedByAttr` | [`hydration.ts:1076`](../../../vue/packages/runtime-core/src/hydration.ts#L1076) | 空串 = 全容忍（`:1082-1083`）；否则按逗号拆分比对，**`children` 蕴含 `text`**（`:1087-1089`） |
| `isNodeMismatchAllowed` | [`hydration.ts:1094`](../../../vue/packages/runtime-core/src/hydration.ts#L1094) | 节点级 mismatch 的三路 OR：父元素 CHILDREN 容忍、节点自身属性、vnode props |
| `isMismatchAllowedByNode` / `isMismatchAllowedByVNode` | [`hydration.ts:1102`](../../../vue/packages/runtime-core/src/hydration.ts#L1102) / `:1112` | 前者读 DOM 属性，后者读 `props['data-allow-mismatch']` |

典型场景：`<span data-allow-mismatch="text">` 包住服务端时间戳，客户端秒级差异不再告警；`<div data-allow-mismatch>` 空值则其整棵子树的 children 差异都放过。**注意容忍只作用于告警，不改变 DOM 修复行为**。

`__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__`（声明于 [`packages/global.d.ts:17`](../../../vue/packages/global.d.ts#L17)）默认 `false`（[`packages/runtime-core/src/featureFlags.ts:21`](../../../vue/packages/runtime-core/src/featureFlags.ts#L21) 起的三处兜底都写 false；[`rollup.config.js:198`](../../../vue/rollup.config.js#L198) 在 bundler 构建里保留占位符）。**关掉后生产环境仍然会报**：`logMismatchError`（[`hydration.ts:59`](../../../vue/packages/runtime-core/src/hydration.ts#L59)）里的 `console.error('Hydration completed but contains mismatches.')`（`:64`）不受这个 flag 保护，只有 `warn(...)` 的详情文案被摇掉。另外它有个 `hasLoggedMismatchError` 去重（`:58`），一次水合只打一行。

### ⑧ 懒水合：把"水合时机"外包给浏览器（必答 12）

四个策略都是**工厂函数**，`HydrationStrategyFactory<Options> = (options?) => HydrationStrategy`（[`packages/runtime-core/src/hydrationStrategies.ts:25-27`](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L25-L27)），而 `HydrationStrategy = (hydrate, forEachElement) => teardown|void`（`:20-23`）。接入点在 `defineAsyncComponent` 的 `hydrate` 选项（[`packages/runtime-core/src/apiAsyncComponent.ts:59`](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L59)），消费在 `__asyncHydrate`（[`apiAsyncComponent.ts:124`](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L124)）：`hydrateStrategy(performHydrate, cb => forEachElement(el, cb))`（`:142-146`），返回的 teardown 挂到 `instance.bum` 上（`:148`）。

- `hydrateOnIdle(timeout=10000)`（[`hydrationStrategies.ts:29`](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L29)）：`requestIdleCallback`，Safari 无此 API 时降级成 `setTimeout(cb, 1)`（`:7`）。
- `hydrateOnVisible(opts)`（`:46`）：先对每个根元素做 `elementIsVisibleInViewport` 同步判定（`:36-44`，用 `getBoundingClientRect` + `innerWidth/innerHeight`），首屏内的**立刻水合**不必等 observer 回调；`display: contents` 的元素自身没有盒子、永远不会被报告可见，所以递归观察其子元素（`:65-69`）。
- `hydrateOnMediaQuery(query)`（`:79`）：`matchMedia(query).matches` 为真立刻水合，否则挂 `change` 监听 `{ once: true }`（`:86`）。
- `hydrateOnInteraction(interactions)`（`:92`）：给每个元素挂 `{ once: true }` 监听，触发后先 `teardown()` 再 `hydrate()`，最后**把同一个事件重新 dispatch 一次**（`:105`）——否则用户的第一次点击会"只用来触发水合"而被吞掉。

`forEachElement`（[`hydrationStrategies.ts:123`](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L123)）解决的是"异步组件的根可能是一段 fragment"：遇到 `data === '['` 的注释就进入区间遍历，用 `depth` 计数配对嵌套 fragment，只对 `ELEMENT` 回调（`:132-136`），`cb` 返回 `false` 时提前跳出（`:134-135`）。非 fragment 就直接 `cb(node)`（`:147`）。

## 4. 关键数据结构 / SSRBuffer 与 SSRContext

```text
SSRBuffer  = SSRBufferItem[] & { hasAsync?: boolean }        render.ts:45
SSRBufferItem = string | SSRBuffer | Promise<SSRBuffer>      render.ts:46

父组件 buffer（组件边界形成嵌套）
├─ [0] "<div>"                       ← 字符串，被 appendable 合并
├─ [1] "<span>hi</span>"             ← 同上
├─ [2] SSRBuffer { hasAsync:true }   ← 子组件 buffer（嵌套数组）
│        ├─ [0] "<p>"
│        ├─ [1] Promise<SSRBuffer>   ← async setup 产生的待决占位
│        └─ [2] "</p>"
└─ [3] "</div>"
      ↑ hasAsync 从 [2] 冒泡到父 buffer         render.ts:85-89
```

| SSRContext 字段 | 位置 | 谁写 / 谁读 |
| --- | --- | --- |
| `[key: string]: any` | [`packages/server-renderer/src/render.ts:51`](../../../vue/packages/server-renderer/src/render.ts#L51) | 用户自定义字段的透传口；`renderToString` 原样收下（[`renderToString.ts:72`](../../../vue/packages/server-renderer/src/renderToString.ts#L72)），组件用 `useSSRContext()`（[`useSsrContext.ts:6`](../../../vue/packages/runtime-core/src/helpers/useSsrContext.ts#L6)）取 |
| `teleports` | [`render.ts:52`](../../../vue/packages/server-renderer/src/render.ts#L52) | 只由 `resolveTeleports` 写：`context.teleports[key] = await unrollBuffer(...)`（[`renderToString.ts:146`](../../../vue/packages/server-renderer/src/renderToString.ts#L146)）；给调用方在 HTML 尾部手工拼 teleport 内容 |
| `__teleportBuffers` | [`render.ts:56`](../../../vue/packages/server-renderer/src/render.ts#L56) | `ssrRenderTeleport` 惰性建并按 target 分组（[`helpers/ssrRenderTeleport.ts:22-24`](../../../vue/packages/server-renderer/src/helpers/ssrRenderTeleport.ts#L22-L24)）；`resolveTeleports` 读（[`renderToString.ts:141`](../../../vue/packages/server-renderer/src/renderToString.ts#L141)） |
| `__watcherHandles` | [`render.ts:60`](../../../vue/packages/server-renderer/src/render.ts#L60) | `watch(..., { flush:'sync' })` 在 SSR setup 里把自己的 stop 塞进来（[`apiWatch.ts:184-187`](../../../vue/packages/runtime-core/src/apiWatch.ts#L184-L187)）；`stopWatchers` 统一停（[`renderToString.ts:98`](../../../vue/packages/server-renderer/src/renderToString.ts#L98)） |

### SSR vs CSR 差异清单（16 条）

| # | 维度 | SSR 侧 | 客户端侧 |
| --- | --- | --- | --- |
| 1 | 节点创建 | 只 push 字符串 `push(openTag + '>')`（[`packages/server-renderer/src/render.ts:356`](../../../vue/packages/server-renderer/src/render.ts#L356)） | `hostCreateElement` 真建节点（[`packages/runtime-core/src/renderer.ts:687`](../../../vue/packages/runtime-core/src/renderer.ts#L687)） |
| 2 | 属性落地 | `ssrRenderAttrs` 拼 HTML 文本（[`render.ts:321`](../../../vue/packages/server-renderer/src/render.ts#L321)） | `hostPatchProp` 逐 key 写 DOM（[`renderer.ts:720`](../../../vue/packages/runtime-core/src/renderer.ts#L720)） |
| 3 | 事件监听 | `ssrRenderAttrs` 主动跳过所有 `on*`（[`packages/server-renderer/src/helpers/ssrRenderAttrs.ts:35`](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L35) 的 `isOn(key)`） | 走 `patchProp` 绑定并在水合时强制重放（[`hydration.ts:539`](../../../vue/packages/runtime-core/src/hydration.ts#L539)） |
| 4 | props 响应式 | `isSSR ? props : shallowReactive(props)` 取前支，props 是裸对象（[`packages/runtime-core/src/componentProps.ts:226`](../../../vue/packages/runtime-core/src/componentProps.ts#L226)，前支即该行） | 取后支 `shallowReactive(props)`，props 可追踪（[`packages/runtime-core/src/componentProps.ts:226`](../../../vue/packages/runtime-core/src/componentProps.ts#L226)，后支即该行） |
| 5 | render effect | 全树不建 effect：`renderComponentSubTree` 直接 `return getBuffer()`（[`packages/server-renderer/src/render.ts:238`](../../../vue/packages/server-renderer/src/render.ts#L238)），无 `ReactiveEffect`/`queueJob`（全包 grep 零命中） | `new ReactiveEffect(componentUpdateFn)` + `effect.scheduler = () => queueJob(job)`（[`renderer.ts:1647`](../../../vue/packages/runtime-core/src/renderer.ts#L1647) / `:1654`） |
| 6 | 更新通路 | 无 patch/diff，`renderVNode` 一次递归到底（[`render.ts:241`](../../../vue/packages/server-renderer/src/render.ts#L241) / `:299`） | `patch` + `patchChildren`（[`renderer.ts:385`](../../../vue/packages/runtime-core/src/renderer.ts#L385) / `:1691`） |
| 7 | `setupComponent` | `setupComponent(instance, true)`（[`render.ts:105`](../../../vue/packages/server-renderer/src/render.ts#L105)） | `setupComponent(instance, false, optimized)`（[`renderer.ts:1266`](../../../vue/packages/runtime-core/src/renderer.ts#L1266)） |
| 8 | 生命周期注册 | 只放行 `SERVER_PREFETCH`（[`packages/runtime-core/src/apiLifecycle.ts:74-75`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L74-L75)） | 全部放行，`onMounted` 入 post 队列（[`renderer.ts:1455`](../../../vue/packages/runtime-core/src/renderer.ts#L1455)） |
| 9 | `serverPrefetch` | `instance.sp` 被逐个 `call(instance.proxy)` 并 await（[`render.ts:108`](../../../vue/packages/server-renderer/src/render.ts#L108) / `:118`） | 渲染器零消费，只在 [`apiLifecycle.ts:96`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L96) 注册 |
| 10 | computed | `computed.isSSR = true`，每次求值不复用 dirty 判定（[`packages/runtime-core/src/apiComputed.ts:9`](../../../vue/packages/runtime-core/src/apiComputed.ts#L9) → [`packages/reactivity/src/computed.ts:111`](../../../vue/packages/reactivity/src/computed.ts#L111) → [`packages/reactivity/src/effect.ts:399`](../../../vue/packages/reactivity/src/effect.ts#L399)） | `isSSR` 默认 false（[`computed.ts:201`](../../../vue/packages/reactivity/src/computed.ts#L201)），靠 `isDirty` 短路 |
| 11 | `watch` | `flush` 非 sync 且非 immediate 时返回空 handle（[`packages/runtime-core/src/apiWatch.ts:184-193`](../../../vue/packages/runtime-core/src/apiWatch.ts#L184-L193)） | `queueJob` 入队（[`apiWatch.ts:236`](../../../vue/packages/runtime-core/src/apiWatch.ts#L236)） |
| 12 | async `setup()` | 直接 `return setupResult.then(...)` 让 server-renderer 等（[`packages/runtime-core/src/component.ts:897-899`](../../../vue/packages/runtime-core/src/component.ts#L897-L899)） | `instance.asyncDep = setupResult` 交给 Suspense（[`component.ts:917`](../../../vue/packages/runtime-core/src/component.ts#L917)） |
| 13 | Fragment 锚点 | 写 `<!--[-->` / `<!--]-->`（[`render.ts:271`](../../../vue/packages/server-renderer/src/render.ts#L271) / `:278`） | 插两个空文本锚点 `hostInsert(fragmentStartAnchor, ...)`（[`renderer.ts:1115-1117`](../../../vue/packages/runtime-core/src/renderer.ts#L1115-L1117)） |
| 14 | 编译产物 | `hoistStatic:false` + `cacheHandlers:false`（[`packages/compiler-ssr/src/index.ts:47-48`](../../../vue/packages/compiler-ssr/src/index.ts#L47-L48)） | `hoistStatic:true`（[`packages/vue/src/index.ts:63`](../../../vue/packages/vue/src/index.ts#L63)、[`packages/compiler-sfc/src/compileTemplate.ts:226`](../../../vue/packages/compiler-sfc/src/compileTemplate.ts#L226)） |
| 15 | `ref` 设置 | 服务端从不调 `setRef`（`render.ts` 全文无该符号） | `patch` 末尾 `setRef(ref, ...)`（[`renderer.ts:511`](../../../vue/packages/runtime-core/src/renderer.ts#L511)） |
| 16 | `<Suspense>` | 直接渲染 `vnode.ssContent`（[`render.ts:288`](../../../vue/packages/server-renderer/src/render.ts#L288)） | `SuspenseImpl.process` 建 boundary（[`packages/runtime-core/src/components/Suspense.ts:87`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L87)） |

## 5. 排查手段

**mismatch 警告怎么读**。文本差异是 `Hydration text mismatch in <parent>` 加两行 `- rendered on server:` / `- expected on client:`（[`packages/runtime-core/src/hydration.ts:185-193`](../../../vue/packages/runtime-core/src/hydration.ts#L185-L193)）；文本内容差异是 `Hydration text content mismatch on <el>`（`:496-502`）；children 数量差异分两句，多了是 `...contains more child nodes than client vdom`（`:464-469`）走 `hydrateElement`，少了是 `...contains fewer child nodes`（`:652-657`）走 `hydrateChildren`；节点类型不对是 `Hydration node mismatch` 加 `(text)` / `(start of fragment)` 标注（`:725-736`）；属性差异由 `propHasMismatch` 打 `Hydration {class|style|attribute} mismatch on`（`:939-945`），末尾固定一句 `this mismatch is check-only. The DOM will not be rectified in production`。**最后总会跟一行 `Hydration completed but contains mismatches.`（`:64`）且只打一次**（`:58` 的去重），如果你只看到这一行、没看到详情，说明 `__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` 是 false。

**样式闪烁**。三种成因分清：① `v-show` 的 `display:none` 是 SSR 编译期写进 `style` 字符串的（[`packages/compiler-ssr/src/transforms/ssrVShow.ts:11`](../../../vue/packages/compiler-ssr/src/transforms/ssrVShow.ts#L11)），水合时 `propHasMismatch` 会手动补 expected（[`hydration.ts:887-894`](../../../vue/packages/runtime-core/src/hydration.ts#L887-L894)），若补完仍不一致说明客户端 `value` 与服务端不同步；② scoped CSS 的 `data-v-xxx` 在 SSR 是字符串拼接（[`render.ts:336-354`](../../../vue/packages/server-renderer/src/render.ts#L336-L354)）、客户端是 `setScopeId`，两边 class/id 顺序不同但不该报警（`class` 比较用集合，[`hydration.ts:874`](../../../vue/packages/runtime-core/src/hydration.ts#L874)）；③ css-vars 只在水合时通过 `resolveCssVars`（[`hydration.ts:1011`](../../../vue/packages/runtime-core/src/hydration.ts#L1011)）参与断言，SSR 侧靠 `ssrCssVars` 注入 `_cssVars`（[`ssrCodegenTransform.ts:47-58`](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L47-L58)）——若用了 `v-bind()` in CSS 却没配 `ssrCssVars`，服务端会直接漏掉这些变量。

**事件不响应**。水合的 props 处理是**有条件跳过**的：整体闸门在 [`hydration.ts:511-518`](../../../vue/packages/runtime-core/src/hydration.ts#L511-L518)，只有 dev、或 `forcePatch`（`input`/`option`）、或 `hasDynamicProps`、或非 optimized、或 `FULL_PROPS|NEED_HYDRATION` 时才进循环。进了循环也只有五类 key 真正 `patchProp`（`:536-549`）：`value`/`indeterminate`、`isOn(key)`、`.` 前缀、自定义元素、`dynamicProps` 列表成员。所以「事件不响应」几乎一定是 `props.onClick` 走了 `else if (props.onClick)`（`:551`）这条只处理 click 的快路径，别的 `onXxx` 在 optimized 且静态的节点上**根本不会被绑定**——这不叫 bug，前提是那块 DOM 之后不会被 patch。若确认要绑，给节点加一个 `PatchFlags.NEED_HYDRATION` 或让它进 `dynamicProps`。

**SSR HTML 与客户端不一致但没警告**。先查 `data-allow-mismatch`（[`hydration.ts:1040`](../../../vue/packages/runtime-core/src/hydration.ts#L1040)）是不是被无意加在祖先上——TEXT/CHILDREN 会沿 `parentElement` 冒泡（`:1066-1068`），祖先写一个空值就静默整棵子树。

**断点建议**：

- [`packages/server-renderer/src/render.ts:170`](../../../vue/packages/server-renderer/src/render.ts#L170)：`const ssrRender = instance.ssrRender || comp.ssrRender`，一眼看出这个组件走了编译快路径还是运行时慢路径。
- [`packages/server-renderer/src/render.ts:85`](../../../vue/packages/server-renderer/src/render.ts#L85)：`hasAsync` 置位处，能抓到「为什么这次渲染返回了 Promise」。
- [`packages/runtime-core/src/hydration.ts:159`](../../../vue/packages/runtime-core/src/hydration.ts#L159)：`vnode.el = node` 每次认领都过这里，watch `vnode.type` 与 `node.nodeType` 就能定位第一个错位点。
- [`packages/runtime-core/src/hydration.ts:724`](../../../vue/packages/runtime-core/src/hydration.ts#L724)：`isNodeMismatchAllowed(node, vnode)`，容忍判定与真实 mismatch 的分界。
- [`packages/runtime-core/src/renderer.ts:1383`](../../../vue/packages/runtime-core/src/renderer.ts#L1383)：`if (el && hydrateNode)` —— 组件「水合还是挂载」的唯一开关。

**本树没有 `node_modules`，禁止 `pnpm install`**（契约第三节）。想验证 SSR 逻辑只能读代码或按第三节约定跑 `/tmp` 下的最小脚本；`server-renderer` 依赖 `@vue/runtime-dom`，脱离构建跑不起来，所以本文所有结论均以静态阅读为准，未附实测输出。

## 6. 与其他流程的衔接

**`H-RENDER-TO-SSR`（in，FLOW-04）**：FLOW-04 承诺的是「vnode 的字段语义」而不是「renderer 的行为」，本文件逐条兑现。服务端只读 `type`（决定标签或组件，[`render.ts:252`](../../../vue/packages/server-renderer/src/render.ts#L252) 的 switch）、`shapeFlag`（只在 default 分支用，[`render.ts:280-296`](../../../vue/packages/server-renderer/src/render.ts#L280-L296)）、`children`（`TEXT_CHILDREN`/`ARRAY_CHILDREN` 在 [`render.ts:372-381`](../../../vue/packages/server-renderer/src/render.ts#L372-L381)）、`props`（[`render.ts:320-321`](../../../vue/packages/server-renderer/src/render.ts#L320-L321)）；**`patchFlag` 与 `dynamicChildren` 在服务端完全不被读取**——`renderVNode` 里没有任何 `PatchFlags` 引用。反过来，FLOW-04 提到的 `staticCount`（[`packages/runtime-core/src/vnode.ts:197`](../../../vue/packages/runtime-core/src/vnode.ts#L197)）确实是给水合用的：[`hydration.ts:228`](../../../vue/packages/runtime-core/src/hydration.ts#L228) 用它决定「连续吃掉几个兄弟节点」，`vnode.anchor` 也在 `:235` 被赋值。所以这条缝的方向是单向的：服务的渲染只借 vnode 当「已归一化的模板数据」，diff 元数据全程休眠。

**`H-SSR-TO-HYDRATE`（out，FLOW-06）**：本文件交给 FLOW-06 的是三样东西。① **HTML 结构契约**：`<!--[-->` / `<!--]-->`（[`render.ts:271`](../../../vue/packages/server-renderer/src/render.ts#L271)/`:278`）、`<!--teleport start-->` / `<!--teleport start anchor-->` / `<!--teleport anchor-->` / `<!--teleport end-->`（写侧 [`helpers/ssrRenderTeleport.ts:17`](../../../vue/packages/server-renderer/src/helpers/ssrRenderTeleport.ts#L17)/`:33`/`:49`，读侧 [`packages/runtime-core/src/components/Teleport.ts:462-464`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L462-L464) 严格配对）、空分支的 `<!---->`（[`render.ts:260`](../../../vue/packages/server-renderer/src/render.ts#L260)）。② **水合开关**：不是属性标记而是 `createSSRApp` 的 `mount(container, true)`（[`packages/runtime-dom/src/index.ts:166`](../../../vue/packages/runtime-dom/src/index.ts#L166) → [`apiCreateApp.ts:395`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L395)），所以 FLOW-06 在 `nodeOps` 侧不需要任何 `data-server-rendered` 检测。③ **DOM 操作的收敛点**：水合时 `rendererInternals.o` 里的 `patchProp/createText/nextSibling/parentNode/remove/insert/createComment` 才是被调用的全部宿主能力（[`hydration.ts:105-117`](../../../vue/packages/runtime-core/src/hydration.ts#L105-L117) 的解构），且 `patchProp` 只在五类 key 上被调用（`:536-549`）——这就是 FLOW-06 需要重点保证幂等的那一小片 API，尤其 `v-show` 的 `resolveOriginalDisplay`（[`packages/runtime-dom/src/directives/vShow.ts:58`](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L58)）要从 SSR 写进去的 `display:none` 反推用户原值，`v-model` 的 `initialValueKey`（[`packages/runtime-dom/src/directives/vModel.ts:41`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L41)）要在 `created` 记录 SSR 默认值、`mounted` 时若 DOM 已被改过就把真实值推回 model（[`vModel.ts:99-108`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L99-L108)）。

**`H-BUILD-ALL`（in，FLOW-09，广播）**：本文件里有两处判断依赖构建期常量。`__FEATURE_PROD_HYDRATION_MISMATCH_DETAILS__` 在 bundler 构建里是占位符、其余构建硬编码 false（[`rollup.config.js:198`](../../../vue/rollup.config.js#L198)），这决定了 `hydration.ts` 里 8 处 `(__DEV__ || __FEATURE_PROD_...__)` 的详情文案在生产包中是否还在；`__SSR__` 是 `!isGlobalBuild`（[`rollup.config.js:185`](../../../vue/rollup.config.js#L185)），[`apiWatch.ts:184`](../../../vue/packages/runtime-core/src/apiWatch.ts#L184) 与 [`apiAsyncComponent.ts:186`](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L186) 的 SSR 分支因此在 global 构建里整段消失。另有 `__CJS__` 决定 `renderToNodeStream` 可用而 `ssrCompile` 可用（[`helpers/ssrCompile.ts:24-30`](../../../vue/packages/server-renderer/src/helpers/ssrCompile.ts#L24-L30)）。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export async function renderToString` | [packages/server-renderer/src/renderToString.ts:70](../../../vue/packages/server-renderer/src/renderToString.ts#L70) | SSR 字符串入口 |
| `function nestedUnrollBuffer` | [packages/server-renderer/src/renderToString.ts:14](../../../vue/packages/server-renderer/src/renderToString.ts#L14) | 按 hasAsync 两档展开嵌套 buffer |
| `export function unrollBuffer` | [packages/server-renderer/src/renderToString.ts:52](../../../vue/packages/server-renderer/src/renderToString.ts#L52) | 展开入口 |
| `export function stopWatchers` | [packages/server-renderer/src/renderToString.ts:98](../../../vue/packages/server-renderer/src/renderToString.ts#L98) | 统一停 __watcherHandles |
| `export async function resolveTeleports` | [packages/server-renderer/src/renderToString.ts:140](../../../vue/packages/server-renderer/src/renderToString.ts#L140) | 把 __teleportBuffers 展开进 ctx.teleports |
| `export type SSRBuffer` | [packages/server-renderer/src/render.ts:45](../../../vue/packages/server-renderer/src/render.ts#L45) | 嵌套数组 + hasAsync 标记 |
| `export type SSRBufferItem` | [packages/server-renderer/src/render.ts:46](../../../vue/packages/server-renderer/src/render.ts#L46) | string / SSRBuffer / Promise 三态 |
| `export type SSRContext` | [packages/server-renderer/src/render.ts:50](../../../vue/packages/server-renderer/src/render.ts#L50) | 用户上下文 + 三个内部字段 |
| `export function createBuffer` | [packages/server-renderer/src/render.ts:69](../../../vue/packages/server-renderer/src/render.ts#L69) | appendable 合并 + hasAsync 冒泡 |
| `export function renderComponentVNode` | [packages/server-renderer/src/render.ts:94](../../../vue/packages/server-renderer/src/render.ts#L94) | 建实例、setup、等 async、消费 sp |
| `function renderComponentSubTree` | [packages/server-renderer/src/render.ts:141](../../../vue/packages/server-renderer/src/render.ts#L141) | 编译快路径 / 运行时慢路径的分叉 |
| `export function renderVNode` | [packages/server-renderer/src/render.ts:241](../../../vue/packages/server-renderer/src/render.ts#L241) | 按 type 与 shapeFlag 递归拼字符串 |
| `export function renderVNodeChildren` | [packages/server-renderer/src/render.ts:299](../../../vue/packages/server-renderer/src/render.ts#L299) | normalizeVNode 后逐个 renderVNode |
| `function renderElementVNode` | [packages/server-renderer/src/render.ts:310](../../../vue/packages/server-renderer/src/render.ts#L310) | 开闭标签、void tag、scopeId 链、内容覆盖 |
| `function applySSRDirectives` | [packages/server-renderer/src/render.ts:387](../../../vue/packages/server-renderer/src/render.ts#L387) | 只认 getSSRProps 的指令合并 |
| `function renderTeleportVNode` | [packages/server-renderer/src/render.ts:406](../../../vue/packages/server-renderer/src/render.ts#L406) | 校验 to/disabled 后转 ssrRenderTeleport |
| `export function renderToSimpleStream` | [packages/server-renderer/src/renderToStream.ts:60](../../../vue/packages/server-renderer/src/renderToStream.ts#L60) | 流式基座，其余四个都是壳 |
| `async function unrollBuffer` | [packages/server-renderer/src/renderToStream.ts:25](../../../vue/packages/server-renderer/src/renderToStream.ts#L25) | 边展开边 push 的流式版本 |
| `export function renderToNodeStream` | [packages/server-renderer/src/renderToStream.ts:114](../../../vue/packages/server-renderer/src/renderToStream.ts#L114) | 仅 CJS 构建可用 |
| `export function pipeToNodeWritable` | [packages/server-renderer/src/renderToStream.ts:133](../../../vue/packages/server-renderer/src/renderToStream.ts#L133) | 写进既有 Writable |
| `export function renderToWebStream` | [packages/server-renderer/src/renderToStream.ts:152](../../../vue/packages/server-renderer/src/renderToStream.ts#L152) | 返回 ReadableStream |
| `export function pipeToWebWritable` | [packages/server-renderer/src/renderToStream.ts:189](../../../vue/packages/server-renderer/src/renderToStream.ts#L189) | 写进既有 WritableStream |
| `export function ssrRenderAttrs` | [packages/server-renderer/src/helpers/ssrRenderAttrs.ts:27](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L27) | class/style/attr 的序列化总闸 |
| `export function ssrRenderDynamicAttr` | [packages/server-renderer/src/helpers/ssrRenderAttrs.ts:63](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L63) | boolean attr / 安全名 / 转义 |
| `export function ssrRenderClass` | [packages/server-renderer/src/helpers/ssrRenderAttrs.ts:100](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L100) | normalizeClass 后转义 |
| `export function ssrRenderStyle` | [packages/server-renderer/src/helpers/ssrRenderAttrs.ts:104](../../../vue/packages/server-renderer/src/helpers/ssrRenderAttrs.ts#L104) | normalizeStyle + stringifyStyle |
| `export function ssrRenderSlot` | [packages/server-renderer/src/helpers/ssrRenderSlot.ts:24](../../../vue/packages/server-renderer/src/helpers/ssrRenderSlot.ts#L24) | 包一层 fragment 注释后转 Inner |
| `export function ssrRenderSlotInner` | [packages/server-renderer/src/helpers/ssrRenderSlot.ts:48](../../../vue/packages/server-renderer/src/helpers/ssrRenderSlot.ts#L48) | 空槽回退 fallback 的判定 |
| `export function ssrRenderList` | [packages/server-renderer/src/helpers/ssrRenderList.ts:4](../../../vue/packages/server-renderer/src/helpers/ssrRenderList.ts#L4) | 数组/数字/可迭代/对象的 v-for |
| `export function ssrRenderComponent` | [packages/server-renderer/src/helpers/ssrRenderComponent.ts:10](../../../vue/packages/server-renderer/src/helpers/ssrRenderComponent.ts#L10) | createVNode + renderComponentVNode |
| `export function ssrRenderTeleport` | [packages/server-renderer/src/helpers/ssrRenderTeleport.ts:10](../../../vue/packages/server-renderer/src/helpers/ssrRenderTeleport.ts#L10) | 按 target 分组写 __teleportBuffers |
| `export function ssrRenderSuspense` | [packages/server-renderer/src/helpers/ssrRenderSuspense.ts:6](../../../vue/packages/server-renderer/src/helpers/ssrRenderSuspense.ts#L6) | 只渲染 default，必须同步 |
| `export function ssrInterpolate` | [packages/server-renderer/src/helpers/ssrInterpolate.ts:3](../../../vue/packages/server-renderer/src/helpers/ssrInterpolate.ts#L3) | 插值转义 |
| `export function ssrGetDirectiveProps` | [packages/server-renderer/src/helpers/ssrGetDirectiveProps.ts:7](../../../vue/packages/server-renderer/src/helpers/ssrGetDirectiveProps.ts#L7) | 编译产物里取指令的 SSR props |
| `export function ssrCompile` | [packages/server-renderer/src/helpers/ssrCompile.ts:22](../../../vue/packages/server-renderer/src/helpers/ssrCompile.ts#L22) | 运行期模板转 ssrRender，仅 CJS |
| `export function compile` | [packages/compiler-ssr/src/index.ts:34](../../../vue/packages/compiler-ssr/src/index.ts#L34) | 强制 prefixIdentifiers / 关两项优化 |
| `export function ssrCodegenTransform` | [packages/compiler-ssr/src/ssrCodegenTransform.ts:38](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L38) | AST 转 _push 语句体 |
| `pushStringPart` | [packages/compiler-ssr/src/ssrCodegenTransform.ts:114](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L114) | 相邻字符串片段自动合并 |
| `pushStatement` | [packages/compiler-ssr/src/ssrCodegenTransform.ts:129](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L129) | 打断模板字面量，另起语句 |
| `export function processChildren` | [packages/compiler-ssr/src/ssrCodegenTransform.ts:154](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L154) | 按 AST 节点类型分派 |
| `export function processChildrenAsStatement` | [packages/compiler-ssr/src/ssrCodegenTransform.ts:242](../../../vue/packages/compiler-ssr/src/ssrCodegenTransform.ts#L242) | 生成独立 BlockStatement |
| `export const ssrTransformShow` | [packages/compiler-ssr/src/transforms/ssrVShow.ts:11](../../../vue/packages/compiler-ssr/src/transforms/ssrVShow.ts#L11) | v-show 编译成 style 三元表达式 |
| `export const ssrTransformModel` | [packages/compiler-ssr/src/transforms/ssrVModel.ts:27](../../../vue/packages/compiler-ssr/src/transforms/ssrVModel.ts#L27) | v-model 及 select/option 补 selected |
| `export function ssrProcessTeleport` | [packages/compiler-ssr/src/transforms/ssrTransformTeleport.ts:18](../../../vue/packages/compiler-ssr/src/transforms/ssrTransformTeleport.ts#L18) | 生成 ssrRenderTeleport 调用 |
| `export function ssrProcessSuspense` | [packages/compiler-ssr/src/transforms/ssrTransformSuspense.ts:62](../../../vue/packages/compiler-ssr/src/transforms/ssrTransformSuspense.ts#L62) | 生成 ssrRenderSuspense 调用 |
| `export function ssrProcessComponent` | [packages/compiler-ssr/src/transforms/ssrTransformComponent.ts:204](../../../vue/packages/compiler-ssr/src/transforms/ssrTransformComponent.ts#L204) | 组件节点二阶段 codegen |
| `export enum DOMNodeTypes` | [packages/runtime-core/src/hydration.ts:52](../../../vue/packages/runtime-core/src/hydration.ts#L52) | ELEMENT=1 / TEXT=3 / COMMENT=8 |
| `export const isComment` | [packages/runtime-core/src/hydration.ts:84](../../../vue/packages/runtime-core/src/hydration.ts#L84) | 注释节点判据 |
| `export function createHydrationFunctions` | [packages/runtime-core/src/hydration.ts:92](../../../vue/packages/runtime-core/src/hydration.ts#L92) | 解构宿主能力，产出 [hydrate, hydrateNode] |
| `hydrate` | [packages/runtime-core/src/hydration.ts:119](../../../vue/packages/runtime-core/src/hydration.ts#L119) | 空容器兜底 + 从 firstChild 起水合 |
| `hydrateNode` | [packages/runtime-core/src/hydration.ts:137](../../../vue/packages/runtime-core/src/hydration.ts#L137) | 按 type/shapeFlag 认领并递归 |
| `hydrateElement` | [packages/runtime-core/src/hydration.ts:382](../../../vue/packages/runtime-core/src/hydration.ts#L382) | CACHED 跳过、children、props 重放 |
| `hydrateChildren` | [packages/runtime-core/src/hydration.ts:594](../../../vue/packages/runtime-core/src/hydration.ts#L594) | 逐子节点对齐，缺失则 patch 补 |
| `handleMismatch` | [packages/runtime-core/src/hydration.ts:716](../../../vue/packages/runtime-core/src/hydration.ts#L716) | remove + patch 整段重建 |
| `function propHasMismatch` | [packages/runtime-core/src/hydration.ts:853](../../../vue/packages/runtime-core/src/hydration.ts#L853) | class/style/attribute 三类校验 |
| `function resolveCssVars` | [packages/runtime-core/src/hydration.ts:1011](../../../vue/packages/runtime-core/src/hydration.ts#L1011) | 把 getCssVars 补进 expected style |
| `const allowMismatchAttr` | [packages/runtime-core/src/hydration.ts:1040](../../../vue/packages/runtime-core/src/hydration.ts#L1040) | `data-allow-mismatch` |
| `enum MismatchTypes` | [packages/runtime-core/src/hydration.ts:1042](../../../vue/packages/runtime-core/src/hydration.ts#L1042) | TEXT/CHILDREN/CLASS/STYLE/ATTRIBUTE |
| `function isMismatchAllowed` | [packages/runtime-core/src/hydration.ts:1058](../../../vue/packages/runtime-core/src/hydration.ts#L1058) | TEXT/CHILDREN 沿父链冒泡查找 |
| `function isMismatchAllowedByAttr` | [packages/runtime-core/src/hydration.ts:1076](../../../vue/packages/runtime-core/src/hydration.ts#L1076) | 空值全容忍，children 蕴含 text |
| `function isNodeMismatchAllowed` | [packages/runtime-core/src/hydration.ts:1094](../../../vue/packages/runtime-core/src/hydration.ts#L1094) | 节点级 mismatch 三路 OR |
| `function isMismatchAllowedByNode` | [packages/runtime-core/src/hydration.ts:1102](../../../vue/packages/runtime-core/src/hydration.ts#L1102) | 读 DOM 上的容忍属性 |
| `function isMismatchAllowedByVNode` | [packages/runtime-core/src/hydration.ts:1112](../../../vue/packages/runtime-core/src/hydration.ts#L1112) | 读 vnode.props 上的容忍属性 |
| `export const hydrateOnIdle` | [packages/runtime-core/src/hydrationStrategies.ts:29](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L29) | requestIdleCallback 延迟水合 |
| `export const hydrateOnVisible` | [packages/runtime-core/src/hydrationStrategies.ts:46](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L46) | IntersectionObserver + 首屏同步短路 |
| `export const hydrateOnMediaQuery` | [packages/runtime-core/src/hydrationStrategies.ts:79](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L79) | matchMedia 命中或 change 一次性 |
| `export const hydrateOnInteraction` | [packages/runtime-core/src/hydrationStrategies.ts:92](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L92) | 事件触发后重放同一事件 |
| `export function forEachElement` | [packages/runtime-core/src/hydrationStrategies.ts:123](../../../vue/packages/runtime-core/src/hydrationStrategies.ts#L123) | fragment 区间遍历，只回调 ELEMENT |
| `__asyncHydrate` | [packages/runtime-core/src/apiAsyncComponent.ts:124](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L124) | 懒水合策略的唯一消费点 |
| `export const hydrate` | [packages/runtime-dom/src/index.ts:100](../../../vue/packages/runtime-dom/src/index.ts#L100) | 对外暴露的水合函数 |
| `function ensureHydrationRenderer` | [packages/runtime-dom/src/index.ts:87](../../../vue/packages/runtime-dom/src/index.ts#L87) | 换用 createHydrationRenderer |
| `export const createSSRApp` | [packages/runtime-dom/src/index.ts:154](../../../vue/packages/runtime-dom/src/index.ts#L154) | mount 改写成 mount(container, true) |
| `export function createHydrationRenderer` | [packages/runtime-core/src/renderer.ts:334](../../../vue/packages/runtime-core/src/renderer.ts#L334) | 注入 createHydrationFunctions |
| `hydrateNode` | [packages/runtime-core/src/renderer.ts:1396](../../../vue/packages/runtime-core/src/renderer.ts#L1396) | 组件边界处的水合调用 |
| `if (el && hydrateNode)` | [packages/runtime-core/src/renderer.ts:1383](../../../vue/packages/runtime-core/src/renderer.ts#L1383) | 水合 vs 挂载的唯一开关 |
| `hydrateTeleport` | [packages/runtime-core/src/components/Teleport.ts:431](../../../vue/packages/runtime-core/src/components/Teleport.ts#L431) | 按 teleport 锚点认领目标区间 |
| `function hydrateSuspense` | [packages/runtime-core/src/components/Suspense.ts:1004](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1004) | 先建 boundary 再假定成功水合 |
| `export function setupComponent` | [packages/runtime-core/src/component.ts:813](../../../vue/packages/runtime-core/src/component.ts#L813) | isSSR 进入与退出的唯一入口 |
| `export let isInSSRComponentSetup` | [packages/runtime-core/src/component.ts:811](../../../vue/packages/runtime-core/src/component.ts#L811) | SSR setup 全局态 |
| `export const initSlots` | [packages/runtime-core/src/componentSlots.ts:185](../../../vue/packages/runtime-core/src/componentSlots.ts#L185) | optimized || isSSR 都走 assignSlots |
| `export const ssrContextKey` | [packages/runtime-core/src/helpers/useSsrContext.ts:4](../../../vue/packages/runtime-core/src/helpers/useSsrContext.ts#L4) | Symbol.for('v-scx') |
| `export const useSSRContext` | [packages/runtime-core/src/helpers/useSsrContext.ts:6](../../../vue/packages/runtime-core/src/helpers/useSsrContext.ts#L6) | 取注入的 SSRContext |
| `vModelText.getSSRProps` | [packages/runtime-dom/src/directives/vModel.ts:418](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L418) | SSR 下 input 的 value |
| `const initialValueKey` | [packages/runtime-dom/src/directives/vModel.ts:41](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L41) | mounted 时判定用户是否改过值 |
| `vShow.getSSRProps` | [packages/runtime-dom/src/directives/vShow.ts:74](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L74) | SSR 下补 display:none |
| `function resolveOriginalDisplay` | [packages/runtime-dom/src/directives/vShow.ts:58](../../../vue/packages/runtime-dom/src/directives/vShow.ts#L58) | 从 display:none 反推用户原值 |
