---
doc_id: FLOW-05
title: 组件实例与生命周期（createComponentInstance / setup / 14 个钩子 / 内置组件）
owner: vue-component
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:
  - "createComponentInstance 与 ComponentInternalInstance 全部字段"
  - "setupComponent / setupStatefulComponent / handleSetupResult / finishComponentSetup"
  - "props / slots / emits / expose 的初始化与更新"
  - "14 个 LifecycleHooks 的注册与触发点"
  - "provide / inject 与 appContext.provides"
  - "defineAsyncComponent 与错误处理链"
  - "KeepAlive / Teleport / Suspense / BaseTransition 四个内置组件"
  - "createAppAPI 的 mount / unmount / provide"
scope_out:
  - "patch / mountElement / patchChildren 主干（FLOW-04）"
  - "调度器队列与 nextTick（FLOW-02）"
  - "patchProp 与 v-model 的 DOM 实现（FLOW-06）"
  - "<script setup> 的编译期宏展开（FLOW-07）"

entry_anchor: "createComponentInstance @ packages/runtime-core/src/component.ts:618"
exit_anchor: "createAppAPI @ packages/runtime-core/src/apiCreateApp.ts:253"

handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-COMPONENT"
    from: "patch 命中 ShapeFlags.COMPONENT → processComponent，mountComponent 首行调 createComponentInstance"
    to: "本文件从 createComponentInstance 接手整个实例与生命周期"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-COMPONENT-TO-DOM"
    from: "emit 落到 onXxx handler、attrs fallthrough 合并到根元素、v-model 的 update:xxx 修饰符、组件根 el"
    to: "runtime-dom 的 patchProp / events（_vts）/ vModelText 承接"
  - peer: FLOW-07
    direction: in
    anchor_id: "H-SFC-TO-COMPONENT"
    from: "compileScript 重写出的 setup()、__props/__emit 参数形态、__isScriptSetup 标记"
    to: "setupStatefulComponent 以 setup(props, { attrs, slots, emit, expose }) 调用"

open_questions:
  - "SERVER_PREFETCH 在客户端渲染器里没有任何触发点，本文件只核到 server-renderer 一处；SSR 侧细节属 FLOW-08"
  - "instance.asyncDep 在 __FEATURE_SUSPENSE__ 关闭后的完整降级路径未逐行核对，该 flag 在 rollup 配置里恒为 true"
  - "KeepAlive 的 max 淘汰只按 keys Set 的插入顺序近似 LRU，没有实测（本仓库无 node_modules，按契约不安装）"
  - "defineModel 的编译期产物与运行时 useModel 的对接细节属 FLOW-07，本文件只写运行时侧"
  - "自定义元素分支（ce / isCE / ceReload）属 FLOW-06 与 FLOW-09，本文件只登记字段未展开"
---

## 1. 一句话总览

**组件实例是 Vue 运行时唯一有「身份」的对象：`createComponentInstance` 一次性把 appContext、provides 原型链、props/emits 归一结果、14 个钩子槽位全部钉进一个形状固定的对象（[`packages/runtime-core/src/component.ts:628`](../../../vue/packages/runtime-core/src/component.ts#L628)）；`setupComponent` 只做三件事——`initProps`、`initSlots`、`setup`；`setup` 的返回形态（函数/对象/Promise）决定 render 从哪来；随后 `setupRenderEffect` 把 render 包成 `ReactiveEffect` 并把它绑成 `instance.update`（[`packages/runtime-core/src/renderer.ts:1650`](../../../vue/packages/runtime-core/src/renderer.ts#L1650)），14 个生命周期钩子不过是实例上以枚举缩写为 key 的数组，在 mount/update/unmount 的固定位置被 `invokeArrayFns` 同步调用或被 `queuePostRenderEffect` 推进 post 队列。**

理解了「实例是状态容器、钩子是数组、post 队列是唯一异步边界」这三点，整条链路就没有黑盒了。

## 2. 时序图

```mermaid
flowchart TD
  A["patch 命中 ShapeFlags.COMPONENT"] --> B["processComponent"]
  B -->|"n1 == null"| C["mountComponent"]
  B -->|"n1 != null"| D["updateComponent"]
  C --> E["createComponentInstance：appContext / provides / propsOptions / 钩子槽位"]
  E --> F["setupComponent(instance, false, optimized)"]
  F --> G["initProps：props 与 attrs 分流"]
  F --> H["initSlots：slots 归一"]
  F --> I["setupStatefulComponent"]
  I --> J["accessCache 建表 + proxy = new Proxy(ctx, handlers)"]
  J --> K{"Component.setup 存在"}
  K -->|否| L["finishComponentSetup：按需编译 template + applyOptions"]
  K -->|是| M["setCurrentInstance 后 callWithErrorHandling 调 setup"]
  M --> N{"返回值形态"}
  N -->|函数| O["instance.render = setupResult"]
  N -->|对象| P["instance.setupState = proxyRefs(结果)"]
  N -->|Promise| Q["instance.asyncDep = 结果，等 Suspense 重入"]
  O --> L
  P --> L
  Q --> L
  L --> R["setupRenderEffect"]
  R --> S["scope.on + new ReactiveEffect(componentUpdateFn)"]
  S --> T["instance.update = effect.run.bind；instance.job = effect.runIfDirty.bind"]
  T --> U["update() 首次执行 componentUpdateFn"]
  U --> V["bm 同步 invokeArrayFns"]
  V --> W["renderComponentRoot：调 render 得到 vnode"]
  W --> X["patch(null, subTree) 递归挂载子树"]
  X --> Y["m 进 post 队列，isMounted = true"]
  D --> Z["instance.next = n2 后调 instance.update()"]
  Z --> AA["updateComponentPreRender：updateProps + updateSlots + flushPreFlushCbs"]
  AA --> AB["bu 同步"]
  AB --> AC["renderComponentRoot + patch(prevTree, nextTree)"]
  AC --> AD["u 进 post 队列"]
  AE["unmount 命中 COMPONENT_SHOULD_KEEP_ALIVE"] -->|"deactivate 返回 true"| AF["移入 storageContainer，da 进 post 队列，不真删"]
  AE -->|否则| AG["unmountComponent"]
  AG --> AH["bum 同步"]
  AH --> AI["scope.stop() + job 打 DISPOSED + unmount(subTree)"]
  AI --> AJ["um 进 post 队列，markUnmounted 置 isUnmounted"]
```

```mermaid
sequenceDiagram
  participant S as setup 函数
  participant R as renderer
  participant P as post 队列
  S->>R: onBeforeMount 注册到 instance.bm
  S->>R: onMounted 注册到 instance.m
  R->>R: invokeArrayFns(bm) 同步，挂载前
  R->>P: queuePostRenderEffect(m)
  P-->>R: post flush 时 invokeArrayFns(m)
  R->>R: invokeArrayFns(bu) 同步，更新前
  R->>P: queuePostRenderEffect(u)
  R->>R: invokeArrayFns(bum) 同步，卸载前
  R->>P: queuePostRenderEffect(um)
```

**表 2-1 · 14 个 LifecycleHooks 的注册点与触发点**（枚举定义 [`packages/runtime-core/src/enums.ts:1`](../../../vue/packages/runtime-core/src/enums.ts#L1)）

| 枚举值（缩写） | 注册点 | 触发点 |
| --- | --- | --- |
| `BEFORE_CREATE`（`bc`） | 无 Composition API，只有 Options API 的 [`packages/runtime-core/src/componentOptions.ts:531`](../../../vue/packages/runtime-core/src/componentOptions.ts#L531) | `applyOptions` 内 `callHook` 同步调用，[`packages/runtime-core/src/componentOptions.ts:531`](../../../vue/packages/runtime-core/src/componentOptions.ts#L531) |
| `CREATED`（`c`） | [`packages/runtime-core/src/componentOptions.ts:712`](../../../vue/packages/runtime-core/src/componentOptions.ts#L712) | `applyOptions` 内同步调用，[`packages/runtime-core/src/componentOptions.ts:712`](../../../vue/packages/runtime-core/src/componentOptions.ts#L712) |
| `BEFORE_MOUNT`（`bm`） | [`packages/runtime-core/src/apiLifecycle.ts:85`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L85) | `invokeArrayFns(bm)` 同步，[`packages/runtime-core/src/renderer.ts:1365`](../../../vue/packages/runtime-core/src/renderer.ts#L1365) |
| `MOUNTED`（`m`） | [`packages/runtime-core/src/apiLifecycle.ts:86`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L86) | `queuePostRenderEffect(m)`，[`packages/runtime-core/src/renderer.ts:1455`](../../../vue/packages/runtime-core/src/renderer.ts#L1455) |
| `BEFORE_UPDATE`（`bu`） | [`packages/runtime-core/src/apiLifecycle.ts:88`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L88) | `invokeArrayFns(bu)` 同步，[`packages/runtime-core/src/renderer.ts:1561`](../../../vue/packages/runtime-core/src/renderer.ts#L1561) |
| `UPDATED`（`u`） | [`packages/runtime-core/src/apiLifecycle.ts:90`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L90) | `queuePostRenderEffect(u)`，[`packages/runtime-core/src/renderer.ts:1616`](../../../vue/packages/runtime-core/src/renderer.ts#L1616) |
| `BEFORE_UNMOUNT`（`bum`） | [`packages/runtime-core/src/apiLifecycle.ts:92`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L92) | `invokeArrayFns(bum)` 同步，[`packages/runtime-core/src/renderer.ts:2402`](../../../vue/packages/runtime-core/src/renderer.ts#L2402) |
| `UNMOUNTED`（`um`） | [`packages/runtime-core/src/apiLifecycle.ts:94`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L94) | `queuePostRenderEffect(um)`，[`packages/runtime-core/src/renderer.ts:2431`](../../../vue/packages/runtime-core/src/renderer.ts#L2431)；KeepAlive 另用它清理祖先钩子，[`packages/runtime-core/src/components/KeepAlive.ts:498`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L498) |
| `DEACTIVATED`（`da`，由 `onDeactivated` 注入） | [`packages/runtime-core/src/components/KeepAlive.ts:445`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L445) | `deactivate` 的 post 回调里 `invokeArrayFns(da)`，[`packages/runtime-core/src/components/KeepAlive.ts:187`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L187) |
| `ACTIVATED`（`a`，由 `onActivated` 注入） | [`packages/runtime-core/src/components/KeepAlive.ts:438`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L438) | 首次挂载 `queuePostRenderEffect(instance.a)`，[`packages/runtime-core/src/renderer.ts:1487`](../../../vue/packages/runtime-core/src/renderer.ts#L1487)；复用 `activate` 里，[`packages/runtime-core/src/components/KeepAlive.ts:155`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L155) |
| `RENDER_TRIGGERED`（`rtg`） | [`packages/runtime-core/src/apiLifecycle.ts:101`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L101) | `effect.onTrigger` 转发，[`packages/runtime-core/src/renderer.ts:1664`](../../../vue/packages/runtime-core/src/renderer.ts#L1664) → [`packages/reactivity/src/dep.ts:181`](../../../vue/packages/reactivity/src/dep.ts#L181) |
| `RENDER_TRACKED`（`rtc`） | [`packages/runtime-core/src/apiLifecycle.ts:103`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L103) | `effect.onTrack` 转发，[`packages/runtime-core/src/renderer.ts:1661`](../../../vue/packages/runtime-core/src/renderer.ts#L1661) → [`packages/reactivity/src/dep.ts:153`](../../../vue/packages/reactivity/src/dep.ts#L153) |
| `ERROR_CAPTURED`（`ec`） | [`packages/runtime-core/src/apiLifecycle.ts:115`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L115) | `handleError` 沿 `parent` 逐级调用，[`packages/runtime-core/src/errorHandling.ts:141`](../../../vue/packages/runtime-core/src/errorHandling.ts#L141) |
| `SERVER_PREFETCH`（`sp`） | [`packages/runtime-core/src/apiLifecycle.ts:96`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L96) | **本树客户端渲染器无触发点**；唯一触发在 [`packages/server-renderer/src/render.ts:118`](../../../vue/packages/server-renderer/src/render.ts#L118) |

`bc` / `c` 这两个只能在 Options API 里出现，`injectHook`（[`packages/runtime-core/src/apiLifecycle.ts:20`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L20)）没有对应的 `onBeforeCreate`，因为 Composition API 的 `setup()` 本身就运行在这两个时机之间——这也正是 `this` 在 `setup` 里为 `undefined` 的原因。

## 3. 分阶段详解

### ① 实例创建：一个对象定义全部能力边界

`createComponentInstance`（[`packages/runtime-core/src/component.ts:618`](../../../vue/packages/runtime-core/src/component.ts#L618)）的写法是「先定形状、后补值」：整个字面量在 [`packages/runtime-core/src/component.ts:628`](../../../vue/packages/runtime-core/src/component.ts#L628) 一次性定型（V8 隐藏类稳定），随后补三行关键赋值。

- **appContext 继承**：`parent ? parent.appContext : vnode.appContext`（[`packages/runtime-core/src/component.ts:625`](../../../vue/packages/runtime-core/src/component.ts#L625)），都拿不到时退回模块级 `emptyAppContext`（[`packages/runtime-core/src/component.ts:610`](../../../vue/packages/runtime-core/src/component.ts#L610)）。根实例的 `appContext` 由 `app.mount` 提前写在 vnode 上（[`packages/runtime-core/src/apiCreateApp.ts:375`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L375)）。
- **provides 用原型链而非查找**：`provides: parent ? parent.provides : Object.create(appContext.provides)`（[`packages/runtime-core/src/component.ts:647`](../../../vue/packages/runtime-core/src/component.ts#L647)）。这是 inject 能 O(1) 命中的根因——见 ⑥。
- **props/emits 的归一是实例级缓存**：`normalizePropsOptions`（[`packages/runtime-core/src/component.ts:657`](../../../vue/packages/runtime-core/src/component.ts#L657)）与 `normalizeEmitsOptions`（[`packages/runtime-core/src/component.ts:658`](../../../vue/packages/runtime-core/src/component.ts#L658)）都挂在 `appContext.propsCache` 上（[`packages/runtime-core/src/componentProps.ts:521`](../../../vue/packages/runtime-core/src/componentProps.ts#L521)），同一组件类型只算一次。
- **ctx 在 dev 与 prod 是两种东西**：dev 下 `createDevRenderContext`（[`packages/runtime-core/src/component.ts:707`](../../../vue/packages/runtime-core/src/component.ts#L707)）预置了所有 `$` 公共属性的 getter（[`packages/runtime-core/src/componentPublicInstance.ts:687`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L687)）；prod 下就是 `{ _: instance }`（[`packages/runtime-core/src/component.ts:709`](../../../vue/packages/runtime-core/src/component.ts#L709)）。
- **两处立刻可用的绑定**：`instance.root`（[`packages/runtime-core/src/component.ts:711`](../../../vue/packages/runtime-core/src/component.ts#L711)）与 `instance.emit = emit.bind(null, instance)`（[`packages/runtime-core/src/component.ts:712`](../../../vue/packages/runtime-core/src/component.ts#L712)）。
- **`vnode.ce` 钩子**：自定义元素在实例创建后立刻回调（[`packages/runtime-core/src/component.ts:716`](../../../vue/packages/runtime-core/src/component.ts#L716)）。

注意 `subTree` / `effect` / `update` / `job` / `emit` 在字面量里都是 `null!`（[`packages/runtime-core/src/component.ts:636`](../../../vue/packages/runtime-core/src/component.ts#L636)），它们的赋值点在 `setupRenderEffect`，中间任何一步抛错都会留下半成品实例——`unmountComponent` 里对 `job` 缺失的判断（[`packages/runtime-core/src/renderer.ts:2418`](../../../vue/packages/runtime-core/src/renderer.ts#L2418)）就是为这种半成品准备的。

### ② setup 执行：时机、this、三条返回值分支

`setupComponent`（[`packages/runtime-core/src/component.ts:813`](../../../vue/packages/runtime-core/src/component.ts#L813)）的顺序被写死为 props → slots → setup：

```ts
initProps(instance, props, isStateful, isSSR)   // component.ts:822
initSlots(instance, children, optimized || isSSR) // component.ts:823
setupStatefulComponent(instance, isSSR)         // component.ts:826
```

先 props 是因为 setup 的第一个参数就是它；先 slots 是因为 setupContext 里的 `slots` 直接引用 `instance.slots`。

`setupStatefulComponent`（[`packages/runtime-core/src/component.ts:833`](../../../vue/packages/runtime-core/src/component.ts#L833)）里有四个容易看漏的细节：

1. **proxy 在 setup 之前建**：`instance.proxy = new Proxy(instance.ctx, PublicInstanceProxyHandlers)`（[`packages/runtime-core/src/component.ts:866`](../../../vue/packages/runtime-core/src/component.ts#L866)），而 `accessCache` 必须先重置为 `Object.create(null)`（[`packages/runtime-core/src/component.ts:864`](../../../vue/packages/runtime-core/src/component.ts#L864)）。setup 里 `getCurrentInstance()!.proxy` 能拿到值，靠的就是这一行在前面。
2. **setupContext 按参数个数决定是否创建**：`setup.length > 1 ? createSetupContext(instance) : null`（[`packages/runtime-core/src/component.ts:874`](../../../vue/packages/runtime-core/src/component.ts#L874)）。`createSetupContext`（[`packages/runtime-core/src/component.ts:1150`](../../../vue/packages/runtime-core/src/component.ts#L1150)）里的 `expose` 直接写 `instance.exposed`（[`packages/runtime-core/src/component.ts:1174`](../../../vue/packages/runtime-core/src/component.ts#L1174)），dev 下 attrs/slots 是带 `track` 的 Proxy。
3. **调用被三重包裹**：`pauseTracking()`（[`packages/runtime-core/src/component.ts:873`](../../../vue/packages/runtime-core/src/component.ts#L873)）保证 setup 期间的读取不进渲染依赖；`setCurrentInstance`（[`packages/runtime-core/src/component.ts:876`](../../../vue/packages/runtime-core/src/component.ts#L876)）负责 `currentInstance` 与 `instance.scope.on()`（[`packages/runtime-core/src/component.ts:780`](../../../vue/packages/runtime-core/src/component.ts#L780)）；`callWithErrorHandling`（[`packages/runtime-core/src/component.ts:877`](../../../vue/packages/runtime-core/src/component.ts#L877)）把错误统一成 `ErrorCodes.SETUP_FUNCTION`。**`this` 为 `undefined` 的直接原因**是这里用 `fn(...args)` 调用（[`packages/runtime-core/src/errorHandling.ts:77`](../../../vue/packages/runtime-core/src/errorHandling.ts#L77)），没有绑定任何 receiver；而 `setup(props, ctx)` 的 `props` 是 `shallowReadonly(instance.props)`（[`packages/runtime-core/src/component.ts:882`](../../../vue/packages/runtime-core/src/component.ts#L882)），所以「能拿到 props、不能改 props、没有 this」是同一处代码决定的。
4. **SSR 下这些钩子不注册**：`createHook` 用 `isInSSRComponentSetup` 挡掉除 `SERVER_PREFETCH` 以外的所有钩子（[`packages/runtime-core/src/apiLifecycle.ts:74`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L74)）。

返回值三条分支（`handleSetupResult`，[`packages/runtime-core/src/component.ts:941`](../../../vue/packages/runtime-core/src/component.ts#L941)）：

| 返回形态 | 判定 | 落点 | 备注 |
| --- | --- | --- | --- |
| 函数 | `isFunction`（[`packages/runtime-core/src/component.ts:946`](../../../vue/packages/runtime-core/src/component.ts#L946)） | `instance.render = setupResult`（[`packages/runtime-core/src/component.ts:953`](../../../vue/packages/runtime-core/src/component.ts#L953)）；SSR inline 模式改写成 `ssrRender`（[`packages/runtime-core/src/component.ts:951`](../../../vue/packages/runtime-core/src/component.ts#L951)） | `<script setup>` 编译产物走这条 |
| 对象 | `isObject`（[`packages/runtime-core/src/component.ts:955`](../../../vue/packages/runtime-core/src/component.ts#L955)） | `instance.setupState = proxyRefs(setupResult)`（[`packages/runtime-core/src/component.ts:967`](../../../vue/packages/runtime-core/src/component.ts#L967)） | 直接返回 vnode 会在 dev 告警（[`packages/runtime-core/src/component.ts:956`](../../../vue/packages/runtime-core/src/component.ts#L956)） |
| Promise | `isPromise`（[`packages/runtime-core/src/component.ts:886`](../../../vue/packages/runtime-core/src/component.ts#L886)） | CSR：`instance.asyncDep = setupResult`（[`packages/runtime-core/src/component.ts:917`](../../../vue/packages/runtime-core/src/component.ts#L917)）并等 Suspense 重入；SSR：`then` 里补跑 `handleSetupResult`（[`packages/runtime-core/src/component.ts:903`](../../../vue/packages/runtime-core/src/component.ts#L903)） | 没有 Suspense 边界时 dev 直接告警（[`packages/runtime-core/src/component.ts:920`](../../../vue/packages/runtime-core/src/component.ts#L920)） |

三条分支最后都汇到 `finishComponentSetup`（[`packages/runtime-core/src/component.ts:1005`](../../../vue/packages/runtime-core/src/component.ts#L1005)）：render 缺失时按需要编译 `template`（[`packages/runtime-core/src/component.ts:1025`](../../../vue/packages/runtime-core/src/component.ts#L1025)）、装不上就退化成 `NOOP`（[`packages/runtime-core/src/component.ts:1064`](../../../vue/packages/runtime-core/src/component.ts#L1064)），然后 `applyOptions`（[`packages/runtime-core/src/component.ts:1079`](../../../vue/packages/runtime-core/src/component.ts#L1079)）把 Options API 的 data/computed/methods/生命周期一起挂上。

### ③ props / slots / emits：分流规则与更新快速路径

`initProps`（[`packages/runtime-core/src/componentProps.ts:199`](../../../vue/packages/runtime-core/src/componentProps.ts#L199)）先建 `props` 与 `attrs` 两个对象，然后全部交给 `setFullProps`（[`packages/runtime-core/src/componentProps.ts:380`](../../../vue/packages/runtime-core/src/componentProps.ts#L380)）做一次遍历分流：

- 声明在 `propsOptions` 里的键进 `props`（[`packages/runtime-core/src/componentProps.ts:413`](../../../vue/packages/runtime-core/src/componentProps.ts#L413)）；需要类型转换的先暂存到 `rawCastValues`，最后由 `resolvePropValue` 统一处理（[`packages/runtime-core/src/componentProps.ts:443`](../../../vue/packages/runtime-core/src/componentProps.ts#L443)）。
- 没声明、也不是 emit listener 的键进 `attrs`（[`packages/runtime-core/src/componentProps.ts:419`](../../../vue/packages/runtime-core/src/componentProps.ts#L419)）——**这就是 attrs 的唯一定义**，`isEmitListener`（[`packages/runtime-core/src/componentEmits.ts:296`](../../../vue/packages/runtime-core/src/componentEmits.ts#L296)）要同时匹配 camelCase、kebab-case 和 `.once` 后缀，否则 `onUpdate:modelValue` 会被错当 attrs 落到 DOM 上。
- `resolvePropValue`（[`packages/runtime-core/src/componentProps.ts:457`](../../../vue/packages/runtime-core/src/componentProps.ts#L457)）管两件事：默认值（工厂函数结果按 key 缓存在 `propsDefaults` 里，避免每次更新都重新造对象，[`packages/runtime-core/src/componentProps.ts:481`](../../../vue/packages/runtime-core/src/componentProps.ts#L481)）与 Boolean casting（[`packages/runtime-core/src/componentProps.ts:499`](../../../vue/packages/runtime-core/src/componentProps.ts#L499)）。
- 最后 `instance.props = shallowReactive(props)`（[`packages/runtime-core/src/componentProps.ts:226`](../../../vue/packages/runtime-core/src/componentProps.ts#L226)），`instance.attrs = attrs`（[`packages/runtime-core/src/componentProps.ts:236`](../../../vue/packages/runtime-core/src/componentProps.ts#L236)）。**shallow 是必须的**：props 变更走的是「父组件重渲染 → 换整个值」，不是深层响应式。

`updateProps`（[`packages/runtime-core/src/componentProps.ts:246`](../../../vue/packages/runtime-core/src/componentProps.ts#L246)）有两条路：编译器给了 `PatchFlags.PROPS` 时只遍历 `dynamicProps`（[`packages/runtime-core/src/componentProps.ts:269`](../../../vue/packages/runtime-core/src/componentProps.ts#L269)）；否则整表重算（[`packages/runtime-core/src/componentProps.ts:317`](../../../vue/packages/runtime-core/src/componentProps.ts#L317)）。attrs 变了会 `trigger(instance.attrs, SET, '')`（[`packages/runtime-core/src/componentProps.ts:372`](../../../vue/packages/runtime-core/src/componentProps.ts#L372)），让用到 `$attrs` 的 slot 重新执行。

`initSlots`（[`packages/runtime-core/src/componentSlots.ts:185`](../../../vue/packages/runtime-core/src/componentSlots.ts#L185)）看 `SLOTS_CHILDREN` 位（[`packages/runtime-core/src/componentSlots.ts:191`](../../../vue/packages/runtime-core/src/componentSlots.ts#L191)）：编译器产出的 slots 带 `_` 标记，`assignSlots` 直接铺平（[`packages/runtime-core/src/componentSlots.ts:194`](../../../vue/packages/runtime-core/src/componentSlots.ts#L194)）；手写对象走 `normalizeObjectSlots`（[`packages/runtime-core/src/componentSlots.ts:200`](../../../vue/packages/runtime-core/src/componentSlots.ts#L200)）；非对象 children 包成 `default`（[`packages/runtime-core/src/componentSlots.ts:203`](../../../vue/packages/runtime-core/src/componentSlots.ts#L203)）。`updateSlots`（[`packages/runtime-core/src/componentSlots.ts:207`](../../../vue/packages/runtime-core/src/componentSlots.ts#L207)）在 `SlotFlags.STABLE` 时直接跳过（[`packages/runtime-core/src/componentSlots.ts:224`](../../../vue/packages/runtime-core/src/componentSlots.ts#L224)），这是「父组件更新但子组件 slot 不重算」的性能来源。本树**没有** `$scopedSlots`，它只存在于 compat 构建（[`packages/runtime-core/src/compat/instance.ts:115`](../../../vue/packages/runtime-core/src/compat/instance.ts#L115)）。

`emit`（[`packages/runtime-core/src/componentEmits.ts:113`](../../../vue/packages/runtime-core/src/componentEmits.ts#L113)）：已卸载直接 return（[`packages/runtime-core/src/componentEmits.ts:118`](../../../vue/packages/runtime-core/src/componentEmits.ts#L118)）→ dev 校验事件是否声明/校验器（[`packages/runtime-core/src/componentEmits.ts:126`](../../../vue/packages/runtime-core/src/componentEmits.ts#L126)）→ `update:xxx` 事件按 `modelModifiers` 处理 `.trim`/`.number`（[`packages/runtime-core/src/componentEmits.ts:164`](../../../vue/packages/runtime-core/src/componentEmits.ts#L164)）→ 用 `toHandlerKey` 查 `onXxx`（[`packages/runtime-core/src/componentEmits.ts:197`](../../../vue/packages/runtime-core/src/componentEmits.ts#L197)）→ 有 `.once` 变体则去重后调用（[`packages/runtime-core/src/componentEmits.ts:215`](../../../vue/packages/runtime-core/src/componentEmits.ts#L215)）。**emit 不冒泡**：只在当前 vnode.props 上找 handler，找不到就静默丢弃。

### ④ 首次渲染与挂载钩子：effect 才是真正的「实例心脏」

`mountComponent`（[`packages/runtime-core/src/renderer.ts:1226`](../../../vue/packages/runtime-core/src/renderer.ts#L1226)）六步：`createComponentInstance`（[`packages/runtime-core/src/renderer.ts:1241`](../../../vue/packages/runtime-core/src/renderer.ts#L1241)）→ KeepAlive 注入 renderer internals（[`packages/runtime-core/src/renderer.ts:1257`](../../../vue/packages/runtime-core/src/renderer.ts#L1257)）→ `setupComponent`（[`packages/runtime-core/src/renderer.ts:1266`](../../../vue/packages/runtime-core/src/renderer.ts#L1266)）→ 异步分支交给 `parentSuspense.registerDep`（[`packages/runtime-core/src/renderer.ts:1277`](../../../vue/packages/runtime-core/src/renderer.ts#L1277)）→ 否则 `setupRenderEffect`（[`packages/runtime-core/src/renderer.ts:1294`](../../../vue/packages/runtime-core/src/renderer.ts#L1294)）。

`setupRenderEffect`（[`packages/runtime-core/src/renderer.ts:1347`](../../../vue/packages/runtime-core/src/renderer.ts#L1347)）里三个身份必须分清：

| 名字 | 赋值 | 是什么 |
| --- | --- | --- |
| `componentUpdateFn` | [`packages/runtime-core/src/renderer.ts:1356`](../../../vue/packages/runtime-core/src/renderer.ts#L1356) | 真正的渲染函数，mount 与 update 两个分支都在这里 |
| `instance.effect` | [`packages/runtime-core/src/renderer.ts:1647`](../../../vue/packages/runtime-core/src/renderer.ts#L1647) | `new ReactiveEffect(componentUpdateFn)`，`scope.on()` 包住创建（[`packages/runtime-core/src/renderer.ts:1646`](../../../vue/packages/runtime-core/src/renderer.ts#L1646)） |
| `instance.update` | [`packages/runtime-core/src/renderer.ts:1650`](../../../vue/packages/runtime-core/src/renderer.ts#L1650) | `effect.run.bind(effect)`，强制跑一次的入口 |
| `instance.job` | [`packages/runtime-core/src/renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651) | `effect.runIfDirty.bind(effect)`，给调度器去重用的脏检查版 |

`effect.scheduler = () => queueJob(job)`（[`packages/runtime-core/src/renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)）——依赖变更时 `trigger` 只入队，不直接跑渲染（FLOW-02）。首次渲染由末尾的 `update()`（[`packages/runtime-core/src/renderer.ts:1669`](../../../vue/packages/runtime-core/src/renderer.ts#L1669)）同步触发。

mount 分支的顺序（`!instance.isMounted`，[`packages/runtime-core/src/renderer.ts:1357`](../../../vue/packages/runtime-core/src/renderer.ts#L1357)）：先 `toggleRecurse(instance, false)` 禁掉递归更新，`invokeArrayFns(bm)`（[`packages/runtime-core/src/renderer.ts:1365`](../../../vue/packages/runtime-core/src/renderer.ts#L1365)），`onVnodeBeforeMount`（[`packages/runtime-core/src/renderer.ts:1373`](../../../vue/packages/runtime-core/src/renderer.ts#L1373)），再开回递归；hydration 走 `hydrateNode`，否则 `renderComponentRoot`（[`packages/runtime-core/src/renderer.ts:1432`](../../../vue/packages/runtime-core/src/renderer.ts#L1432)）+ `patch(null, subTree)`（[`packages/runtime-core/src/renderer.ts:1439`](../../../vue/packages/runtime-core/src/renderer.ts#L1439)）；之后 `m` 进 post 队列（[`packages/runtime-core/src/renderer.ts:1455`](../../../vue/packages/runtime-core/src/renderer.ts#L1455)），KeepAlive 根补 `a`（[`packages/runtime-core/src/renderer.ts:1487`](../../../vue/packages/runtime-core/src/renderer.ts#L1487)），最后 `isMounted = true`（[`packages/runtime-core/src/renderer.ts:1498`](../../../vue/packages/runtime-core/src/renderer.ts#L1498)）。

**为什么 `m` 必须进 post 队列**：patch 是同步递归，子树里可能还有子组件要挂载；如果在 `patch` 返回前就跑 `m`，父组件的 `m` 会早于子组件的 `m`，而 post 队列是 FIFO，子组件的 `m` 在 `patch` 期间就已入队，天然保证「子先父后」。这也是 FLOW-02 的 post 队列存在的核心理由。

`renderComponentRoot`（[`packages/runtime-core/src/componentRenderUtils.ts:54`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L54)）负责 render 返回值的规整：`normalizeVNode`（[`packages/runtime-core/src/componentRenderUtils.ts:102`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L102)）、dev 下 `__isScriptSetup` 时用 Proxy 警告「模板里别用 this」（[`packages/runtime-core/src/componentRenderUtils.ts:86`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L86)）、`inheritAttrs !== false` 时把 attrs `cloneVNode` 合到根上（[`packages/runtime-core/src/componentRenderUtils.ts:164`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L164)）、根不是元素时告警「Extraneous non-props attributes」（[`packages/runtime-core/src/componentRenderUtils.ts:197`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L197)）、`vnode.transition` 往下传（[`packages/runtime-core/src/componentRenderUtils.ts:259`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L259)）。render 抛错则 `handleError` 后返回一个 Comment vnode（[`packages/runtime-core/src/componentRenderUtils.ts:147`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L147)）。

### ⑤ 更新与卸载：`instance.update` 的两条调用路径

`updateComponent`（[`packages/runtime-core/src/renderer.ts:1311`](../../../vue/packages/runtime-core/src/renderer.ts#L1311)）先过 `shouldUpdateComponent`（[`packages/runtime-core/src/componentRenderUtils.ts:374`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L374)）：props/slots 真变了（`PatchFlags.PROPS` 只比 `dynamicProps`）才 `instance.next = n2` + `instance.update()`（[`packages/runtime-core/src/renderer.ts:1337`](../../../vue/packages/runtime-core/src/renderer.ts#L1337)）；没变就只搬 `el`（[`packages/runtime-core/src/renderer.ts:1341`](../../../vue/packages/runtime-core/src/renderer.ts#L1341)）。异步组件还没 resolve 时只 `updateComponentPreRender` 就返回（[`packages/runtime-core/src/renderer.ts:1328`](../../../vue/packages/runtime-core/src/renderer.ts#L1328)）。

`updateComponentPreRender`（[`packages/runtime-core/src/renderer.ts:1672`](../../../vue/packages/runtime-core/src/renderer.ts#L1672)）做四件事：`instance.vnode = nextVNode`、`updateProps`（[`packages/runtime-core/src/renderer.ts:1681`](../../../vue/packages/runtime-core/src/renderer.ts#L1681)）、`updateSlots`（[`packages/runtime-core/src/renderer.ts:1682`](../../../vue/packages/runtime-core/src/renderer.ts#L1682)）、`flushPreFlushCbs`（[`packages/runtime-core/src/renderer.ts:1687`](../../../vue/packages/runtime-core/src/renderer.ts#L1687)）。

update 分支里 `bu` 在 render **之前**同步调用（[`packages/runtime-core/src/renderer.ts:1561`](../../../vue/packages/runtime-core/src/renderer.ts#L1561)），此时 `instance.subTree` 还是旧的，可以读旧 DOM；`u` 在 `patch` 之后进 post 队列（[`packages/runtime-core/src/renderer.ts:1616`](../../../vue/packages/runtime-core/src/renderer.ts#L1616)），此时新 DOM 已就位。

`unmountComponent`（[`packages/runtime-core/src/renderer.ts:2388`](../../../vue/packages/runtime-core/src/renderer.ts#L2388)）的次序不能乱：`invalidateMount(m)` / `invalidateMount(a)`（[`packages/runtime-core/src/renderer.ts:2398`](../../../vue/packages/runtime-core/src/renderer.ts#L2398)，实现见 [`packages/runtime-core/src/renderer.ts:2687`](../../../vue/packages/runtime-core/src/renderer.ts#L2687)，给钩子打 `DISPOSED` 防止 post 队列里的旧 mounted 再跑）→ `invokeArrayFns(bum)`（[`packages/runtime-core/src/renderer.ts:2402`](../../../vue/packages/runtime-core/src/renderer.ts#L2402)）→ `scope.stop()`（[`packages/runtime-core/src/renderer.ts:2414`](../../../vue/packages/runtime-core/src/renderer.ts#L2414)，一次性停掉该组件所有 watcher/computed）→ `job.flags |= DISPOSED`（[`packages/runtime-core/src/renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)）→ `unmount(subTree)` → `um` 进 post 队列（[`packages/runtime-core/src/renderer.ts:2431`](../../../vue/packages/runtime-core/src/renderer.ts#L2431)）→ `markUnmounted` 也进 post 队列（[`packages/runtime-core/src/renderer.ts:2444`](../../../vue/packages/runtime-core/src/renderer.ts#L2444)），所以**`isUnmounted` 不是同步置位的**。

### ⑥ provide / inject 与错误传播

`provide`（[`packages/runtime-core/src/apiInject.ts:10`](../../../vue/packages/runtime-core/src/apiInject.ts#L10)）的写法值得背下来：只有「当前 provides 与父 provides 是同一个对象」时才 `Object.create(parentProvides)` 分叉（[`packages/runtime-core/src/apiInject.ts:29`](../../../vue/packages/runtime-core/src/apiInject.ts#L29)）。因此每个实例的 `provides` 天然以父链为原型，`inject` 只需一次 `in` 查找（[`packages/runtime-core/src/apiInject.ts:72`](../../../vue/packages/runtime-core/src/apiInject.ts#L72)）。`inject`（[`packages/runtime-core/src/apiInject.ts:47`](../../../vue/packages/runtime-core/src/apiInject.ts#L47)）的起点有三种：`app.runWithContext` 的 `currentApp`（[`packages/runtime-core/src/apiInject.ts:64`](../../../vue/packages/runtime-core/src/apiInject.ts#L64)）、根实例或自定义元素直接用 `vnode.appContext.provides`、其余用 `instance.parent.provides`。`appContext.provides` 在 `createAppContext` 里初始化为 `Object.create(null)`（[`packages/runtime-core/src/apiCreateApp.ts:239`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L239)）。`InjectionKey<T>` 只是 `symbol & InjectionConstraint<T>` 的交叉类型（[`packages/runtime-core/src/apiInject.ts:8`](../../../vue/packages/runtime-core/src/apiInject.ts#L8)），运行期就是普通 symbol，没有任何魔法。

错误链是「一路向上、谁先 `return false` 谁吞掉」：`callWithErrorHandling`（[`packages/runtime-core/src/errorHandling.ts:70`](../../../vue/packages/runtime-core/src/errorHandling.ts#L70)）捕获 → `handleError`（[`packages/runtime-core/src/errorHandling.ts:112`](../../../vue/packages/runtime-core/src/errorHandling.ts#L112)）从 `instance.parent` 开始逐级取 `cur.ec`（[`packages/runtime-core/src/errorHandling.ts:131`](../../../vue/packages/runtime-core/src/errorHandling.ts#L131)）→ 任一钩子返回 `false` 即终止（[`packages/runtime-core/src/errorHandling.ts:141`](../../../vue/packages/runtime-core/src/errorHandling.ts#L141)）→ 都没拦住则交给 `app.config.errorHandler`（[`packages/runtime-core/src/errorHandling.ts:150`](../../../vue/packages/runtime-core/src/errorHandling.ts#L150)）→ 再不行 `logError`（[`packages/runtime-core/src/errorHandling.ts:161`](../../../vue/packages/runtime-core/src/errorHandling.ts#L161)），dev 默认 `throw`。`ErrorTypeStrings`（[`packages/runtime-core/src/errorHandling.ts:34`](../../../vue/packages/runtime-core/src/errorHandling.ts#L34)）把 14 个钩子与 14 个 `ErrorCodes`（[`packages/runtime-core/src/errorHandling.ts:11`](../../../vue/packages/runtime-core/src/errorHandling.ts#L11)，`SETUP_FUNCTION` 起、`APP_UNMOUNT_CLEANUP` 止）映射成可读串，这也是错误信息里 `during execution of mounted hook` 的来源。

### ⑦ 四个内置组件

**KeepAlive**（[`packages/runtime-core/src/components/KeepAlive.ts:409`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L409)）：`cache: Map`（[`packages/runtime-core/src/components/KeepAlive.ts:112`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L112)）+ `keys: Set`（[`packages/runtime-core/src/components/KeepAlive.ts:113`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L113)）。key 的算法是 `vnode.key == null ? comp : vnode.key`（[`packages/runtime-core/src/components/KeepAlive.ts:356`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L356)）——没写 key 就用组件类型本身，所以同类型多实例必须自己给 key，否则互相覆盖。命中缓存时复制 `el`/`component`、打 `COMPONENT_KEPT_ALIVE`（[`packages/runtime-core/src/components/KeepAlive.ts:382`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L382)），并把 key 从 `keys` 里删了重插以维护「最近使用在尾部」（[`packages/runtime-core/src/components/KeepAlive.ts:384`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L384)）；未命中且 `max` 超限就淘汰 `keys` 的第一个（[`packages/runtime-core/src/components/KeepAlive.ts:390`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L390)）→ `pruneCacheEntry`（[`packages/runtime-core/src/components/KeepAlive.ts:230`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L230)）。这是**近似 LRU**：只用插入顺序，不记录访问时间戳，但每次命中都会重排，效果等价。`include`/`exclude` 变化时 `watch` 在 post 阶段清缓存（[`packages/runtime-core/src/components/KeepAlive.ts:255`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L255)）。真正缓存的是 `instance.subTree`（`onMounted`/`onUpdated` 里，[`packages/runtime-core/src/components/KeepAlive.ts:284`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L284)），因为 attrs fallthrough 会克隆 vnode，直接缓存 vnode 会拿到错的。停用时 `deactivate`（[`packages/runtime-core/src/components/KeepAlive.ts:170`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L170)）把 vnode 移进 `storageContainer`，`da` 进 post 队列（[`packages/runtime-core/src/components/KeepAlive.ts:187`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L187)）；复用时 `activate`（[`packages/runtime-core/src/components/KeepAlive.ts:132`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L132)）移回来并跑 `a`（[`packages/runtime-core/src/components/KeepAlive.ts:155`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L155)）。`onActivated`/`onDeactivated` 不是简单 `injectHook`：`registerKeepAliveHook`（[`packages/runtime-core/src/components/KeepAlive.ts:448`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L448)）会同时往所有 KeepAlive 根祖先上注入，并用 `isDeactivated` 抑制停用分支里的误触发（[`packages/runtime-core/src/components/KeepAlive.ts:462`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L462)）。

**Teleport**（[`packages/runtime-core/src/components/Teleport.ts:551`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L551)）：`disabled` 的判定是 `props.disabled || props.disabled === ''`（[`packages/runtime-core/src/components/Teleport.ts:33`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L33)），所以 `<Teleport disabled>` 与 `disabled=""` 等价。`to` 是字符串时用 `querySelector` 解析（[`packages/runtime-core/src/components/Teleport.ts:45`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L45)），解析不到且未 disabled 就 dev 告警（[`packages/runtime-core/src/components/Teleport.ts:60`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L60)）；**目标元素必须早于组件挂载存在**（不能被该组件自己渲染）。`disabled` 时内容挂到当前位置（[`packages/runtime-core/src/components/Teleport.ts:197`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L197)），但 `to` 依然会被解析并记到 `vnode.target`（[`packages/runtime-core/src/components/Teleport.ts:133`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L133)），所以 `disabled` 之后改成 `false` 能立刻搬过去。Suspense pending 或 `defer` 时挂载被推迟到 post（[`packages/runtime-core/src/components/Teleport.ts:190`](../../../vue/packages/runtime-core/src/components/Teleport.ts#L190)）。SSR 侧由 `ssrRenderTeleport` 收集到 `SSRContext.teleports`，最终由 `resolveTeleports` 拼回文档——细节属 FLOW-08。

**Suspense**（[`packages/runtime-core/src/components/Suspense.ts:165`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L165)）：导出值是 `__FEATURE_SUSPENSE__ ? SuspenseImpl : null`。这个 flag 在构建里恒为 `true`（[`rollup.config.js:191`](../../../vue/rollup.config.js#L191)），所以「关掉」是理论分支：一旦为 false，`Suspense` 导出 `null`，`patch` 里的 `SUSPENSE` 分支（[`packages/runtime-core/src/renderer.ts:491`](../../../vue/packages/runtime-core/src/renderer.ts#L491)）被摇掉，`asyncDep` 只能走 [`packages/runtime-core/src/component.ts:927`](../../../vue/packages/runtime-core/src/component.ts#L927) 的 dev 警告分支——异步 setup 的组件永远不渲染。`createSuspenseBoundary`（[`packages/runtime-core/src/components/Suspense.ts:548`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L548)）维护 `deps` 计数；异步依赖通过 `registerDep`（[`packages/runtime-core/src/components/Suspense.ts:852`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L852)）注册，每个 dep resolve 后 `--deps === 0` 就 `resolve()`（[`packages/runtime-core/src/components/Suspense.ts:958`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L958)）。`resolve`（[`packages/runtime-core/src/components/Suspense.ts:615`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L615)）负责卸载旧 activeBranch、把 pendingBranch 搬进容器、flush 缓冲的 effects；`fallback`（[`packages/runtime-core/src/components/Suspense.ts:777`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L777)）在超时计时器到期（`suspense.timeoutTimer` 由 [`packages/runtime-core/src/components/Suspense.ts:499`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L499) 设置，`timeout: 0` 时立刻切）或 error 时切到 fallback，切换时触发 `onFallback`（[`packages/runtime-core/src/components/Suspense.ts:789`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L789)）。所有本该进 post 队列的钩子都被 `queueEffectWithSuspense`（[`packages/runtime-core/src/components/Suspense.ts:1123`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1123)）缓冲到 `suspense.effects`，等 resolve 时才 flush——**这是「Suspense 里的 onMounted 会晚于外层」的根因**。

**BaseTransition**（[`packages/runtime-core/src/components/BaseTransition.ts:317`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L317)）：它不是 renderer，是一个普通组件（`BaseTransitionImpl`，[`packages/runtime-core/src/components/BaseTransition.ts:143`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L143)），在 `setup` 里返回渲染函数（[`packages/runtime-core/src/components/BaseTransition.ts:150`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L150)），把 `vnode.transition` 钩子挂到子节点上（[`packages/runtime-core/src/components/BaseTransition.ts:201`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L201)），真正的 DOM 动画由 runtime-dom 的 `Transition` 与 renderer 的 `move`/`remove` 协作完成（FLOW-06）。`mode: 'out-in'` 靠 `useTransitionState` 的 `isLeaving` 让新节点先渲染成占位（[`packages/runtime-core/src/components/BaseTransition.ts:182`](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L182)）。

## 4. 关键数据结构 / 实例模型

`ComponentInternalInstance` 声明在 [`packages/runtime-core/src/component.ts:326`](../../../vue/packages/runtime-core/src/component.ts#L326)，共 60 余个字段，`createComponentInstance` 在 [`packages/runtime-core/src/component.ts:628`](../../../vue/packages/runtime-core/src/component.ts#L628) 一次性全部赋值。下表逐字段列出声明行与初始化/主要消费点，顺序与源码声明顺序一致（身份 → 渲染 → 状态 → 生命周期 → 内部缓存）。

| 字段 | 声明行 | 初始化 / 消费点 | 作用 |
| --- | --- | --- | --- |
| `uid` | [packages/runtime-core/src/component.ts:327](../../../vue/packages/runtime-core/src/component.ts#L327) | `uid++`（[`packages/runtime-core/src/component.ts:629`](../../../vue/packages/runtime-core/src/component.ts#L629)） | 全局自增，调度器排序与 `job.id` 的来源 |
| `type` | [packages/runtime-core/src/component.ts:328](../../../vue/packages/runtime-core/src/component.ts#L328) | 取自 `vnode.type`（[`packages/runtime-core/src/component.ts:631`](../../../vue/packages/runtime-core/src/component.ts#L631)） | 组件定义对象/构造函数 |
| `parent` | [packages/runtime-core/src/component.ts:329](../../../vue/packages/runtime-core/src/component.ts#L329) | 参数透传（[`packages/runtime-core/src/component.ts:632`](../../../vue/packages/runtime-core/src/component.ts#L632)） | inject 与 errorCaptured 的向上指针 |
| `root` | [packages/runtime-core/src/component.ts:330](../../../vue/packages/runtime-core/src/component.ts#L330) | `parent ? parent.root : instance`（[`packages/runtime-core/src/component.ts:711`](../../../vue/packages/runtime-core/src/component.ts#L711)） | 根实例，`$root` 与 useId 前缀用 |
| `appContext` | [packages/runtime-core/src/component.ts:331](../../../vue/packages/runtime-core/src/component.ts#L331) | 继承或取 `vnode.appContext`（[`packages/runtime-core/src/component.ts:625`](../../../vue/packages/runtime-core/src/component.ts#L625)） | 全局组件/指令/错误处理/props 缓存的宿主 |
| `vnode` | [packages/runtime-core/src/component.ts:335](../../../vue/packages/runtime-core/src/component.ts#L335) | 创建时传入（[`packages/runtime-core/src/component.ts:630`](../../../vue/packages/runtime-core/src/component.ts#L630)），更新时在 `updateComponentPreRender` 换新 | 父树里的那个 vnode，`$el` / slot 判断都靠它 |
| `next` | [packages/runtime-core/src/component.ts:340](../../../vue/packages/runtime-core/src/component.ts#L340) | 父更新时 `instance.next = n2`（[`packages/runtime-core/src/renderer.ts:1335`](../../../vue/packages/runtime-core/src/renderer.ts#L1335)） | 待处理的新 vnode，区分「自触发」与「父触发」更新 |
| `subTree` | [packages/runtime-core/src/component.ts:344](../../../vue/packages/runtime-core/src/component.ts#L344) | `renderComponentRoot` 结果（[`packages/runtime-core/src/renderer.ts:1432`](../../../vue/packages/runtime-core/src/renderer.ts#L1432)） | 组件自己的渲染树根，KeepAlive 缓存的就是它 |
| `effect` | [packages/runtime-core/src/component.ts:348](../../../vue/packages/runtime-core/src/component.ts#L348) | `new ReactiveEffect(componentUpdateFn)`（[`packages/runtime-core/src/renderer.ts:1647`](../../../vue/packages/runtime-core/src/renderer.ts#L1647)） | 渲染副作用，`onTrack`/`onTrigger` 调试钩子挂在这 |
| `update` | [packages/runtime-core/src/component.ts:352](../../../vue/packages/runtime-core/src/component.ts#L352) | `effect.run.bind(effect)`（[`packages/runtime-core/src/renderer.ts:1650`](../../../vue/packages/runtime-core/src/renderer.ts#L1650)） | 强制更新入口；也是 `$forceUpdate`（[`packages/runtime-core/src/componentPublicInstance.ts:420`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L420)） |
| `job` | [packages/runtime-core/src/component.ts:356](../../../vue/packages/runtime-core/src/component.ts#L356) | `effect.runIfDirty.bind(effect)`（[`packages/runtime-core/src/renderer.ts:1651`](../../../vue/packages/runtime-core/src/renderer.ts#L1651)） | 调度器的去重单元，卸载时打 `DISPOSED`（[`packages/runtime-core/src/renderer.ts:2420`](../../../vue/packages/runtime-core/src/renderer.ts#L2420)） |
| `render` | [packages/runtime-core/src/component.ts:361](../../../vue/packages/runtime-core/src/component.ts#L361) | setup 返回函数或编译产物（[`packages/runtime-core/src/component.ts:953`](../../../vue/packages/runtime-core/src/component.ts#L953)） | 渲染函数，缺失时退化为 `NOOP`（[`packages/runtime-core/src/component.ts:1064`](../../../vue/packages/runtime-core/src/component.ts#L1064)） |
| `ssrRender` | [packages/runtime-core/src/component.ts:366](../../../vue/packages/runtime-core/src/component.ts#L366) | SSR inline 模式（[`packages/runtime-core/src/component.ts:951`](../../../vue/packages/runtime-core/src/component.ts#L951)） | 服务端渲染函数，客户端不用 |
| `provides` | [packages/runtime-core/src/component.ts:371](../../../vue/packages/runtime-core/src/component.ts#L371) | `Object.create(parent.provides)`（[`packages/runtime-core/src/component.ts:647`](../../../vue/packages/runtime-core/src/component.ts#L647)） | provide/inject 的原型链节点 |
| `ids` | [packages/runtime-core/src/component.ts:378](../../../vue/packages/runtime-core/src/component.ts#L378) | 继承父的 `ids`（[`packages/runtime-core/src/component.ts:648`](../../../vue/packages/runtime-core/src/component.ts#L648)） | useId 的边界前缀与计数器 |
| `scope` | [packages/runtime-core/src/component.ts:384](../../../vue/packages/runtime-core/src/component.ts#L384) | `new EffectScope(true)`（[`packages/runtime-core/src/component.ts:640`](../../../vue/packages/runtime-core/src/component.ts#L640)） | 收集该组件的全部 effect，卸载时一次 `stop`（[`packages/runtime-core/src/renderer.ts:2414`](../../../vue/packages/runtime-core/src/renderer.ts#L2414)） |
| `accessCache` | [packages/runtime-core/src/component.ts:389](../../../vue/packages/runtime-core/src/component.ts#L389) | `Object.create(null)`（[`packages/runtime-core/src/component.ts:864`](../../../vue/packages/runtime-core/src/component.ts#L864)） | 记住 key 属于 setup/data/props/ctx，跳过 `hasOwn` |
| `renderCache` | [packages/runtime-core/src/component.ts:395](../../../vue/packages/runtime-core/src/component.ts#L395) | `[]`（[`packages/runtime-core/src/component.ts:650`](../../../vue/packages/runtime-core/src/component.ts#L650)） | 编译器 `_cache` 的落点，v-memo 也用 |
| `components` / `directives` / `filters` | [packages/runtime-core/src/component.ts:401](../../../vue/packages/runtime-core/src/component.ts#L401) | 仅 mixins/extends 时填充（[`packages/runtime-core/src/componentOptions.ts:779`](../../../vue/packages/runtime-core/src/componentOptions.ts#L779)） | 局部注册表；`filters` 是 v2 compat |
| `propsOptions` | [packages/runtime-core/src/component.ts:416](../../../vue/packages/runtime-core/src/component.ts#L416) | `normalizePropsOptions`（[`packages/runtime-core/src/component.ts:657`](../../../vue/packages/runtime-core/src/component.ts#L657)） | `[归一化选项, needCastKeys]` 二元组 |
| `emitsOptions` | [packages/runtime-core/src/component.ts:421](../../../vue/packages/runtime-core/src/component.ts#L421) | `normalizeEmitsOptions`（[`packages/runtime-core/src/component.ts:658`](../../../vue/packages/runtime-core/src/component.ts#L658)） | 事件名集合 + 校验器 |
| `inheritAttrs` | [packages/runtime-core/src/component.ts:426](../../../vue/packages/runtime-core/src/component.ts#L426) | `type.inheritAttrs`（[`packages/runtime-core/src/component.ts:668`](../../../vue/packages/runtime-core/src/component.ts#L668)），options 可覆盖 | 为 false 时 attrs 不落到根元素（[`packages/runtime-core/src/componentRenderUtils.ts:164`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L164)） |
| `ce` / `isCE` / `ceReload` | [packages/runtime-core/src/component.ts:431](../../../vue/packages/runtime-core/src/component.ts#L431) | 自定义元素专用（[`packages/runtime-core/src/component.ts:716`](../../../vue/packages/runtime-core/src/component.ts#L716)） | 见 FLOW-06，本文件不展开 |
| `proxy` | [packages/runtime-core/src/component.ts:446](../../../vue/packages/runtime-core/src/component.ts#L446) | `new Proxy(instance.ctx, PublicInstanceProxyHandlers)`（[`packages/runtime-core/src/component.ts:866`](../../../vue/packages/runtime-core/src/component.ts#L866)） | 模板与 `this` 看到的对象 |
| `exposed` / `exposeProxy` | [packages/runtime-core/src/component.ts:449](../../../vue/packages/runtime-core/src/component.ts#L449) | `expose()` 写入（[`packages/runtime-core/src/component.ts:1174`](../../../vue/packages/runtime-core/src/component.ts#L1174)），`getComponentPublicInstance` 包 Proxy（[`packages/runtime-core/src/component.ts:1207`](../../../vue/packages/runtime-core/src/component.ts#L1207)） | 父组件 ref 拿到的子组件接口 |
| `withProxy` | [packages/runtime-core/src/component.ts:457](../../../vue/packages/runtime-core/src/component.ts#L457) | 运行时编译的 `with` 渲染函数专用 | `has` 拦截更严格，只放行白名单全局 |
| `ctx` | [packages/runtime-core/src/component.ts:464](../../../vue/packages/runtime-core/src/component.ts#L464) | dev 走 `createDevRenderContext`（[`packages/runtime-core/src/component.ts:707`](../../../vue/packages/runtime-core/src/component.ts#L707)），prod 是 `{ _: instance }`（[`packages/runtime-core/src/component.ts:709`](../../../vue/packages/runtime-core/src/component.ts#L709)） | proxy 的 target，data/computed/methods 都挂这 |
| `data` | [packages/runtime-core/src/component.ts:467](../../../vue/packages/runtime-core/src/component.ts#L467) | Options API 的 `data()` 结果 | 仅 `__FEATURE_OPTIONS_API__` |
| `props` | [packages/runtime-core/src/component.ts:468](../../../vue/packages/runtime-core/src/component.ts#L468) | `shallowReactive(props)`（[`packages/runtime-core/src/componentProps.ts:226`](../../../vue/packages/runtime-core/src/componentProps.ts#L226)） | 只读 props 本体 |
| `attrs` | [packages/runtime-core/src/component.ts:469](../../../vue/packages/runtime-core/src/component.ts#L469) | `createInternalObject()`（[`packages/runtime-core/src/componentProps.ts:206`](../../../vue/packages/runtime-core/src/componentProps.ts#L206)） | 未声明且非 emit 的透传属性 |
| `slots` | [packages/runtime-core/src/component.ts:470](../../../vue/packages/runtime-core/src/component.ts#L470) | `initSlots`（[`packages/runtime-core/src/componentSlots.ts:190`](../../../vue/packages/runtime-core/src/componentSlots.ts#L190)） | 归一化后的插槽函数表 |
| `refs` | [packages/runtime-core/src/component.ts:471](../../../vue/packages/runtime-core/src/component.ts#L471) | `setRef` 写入（[`packages/runtime-core/src/rendererTemplateRef.ts:31`](../../../vue/packages/runtime-core/src/rendererTemplateRef.ts#L31)） | `$refs` 的存储 |
| `emit` | [packages/runtime-core/src/component.ts:472](../../../vue/packages/runtime-core/src/component.ts#L472) | `emit.bind(null, instance)`（[`packages/runtime-core/src/component.ts:712`](../../../vue/packages/runtime-core/src/component.ts#L712)） | 事件派发入口 |
| `emitted` | [packages/runtime-core/src/component.ts:478](../../../vue/packages/runtime-core/src/component.ts#L478) | `.once` 变体去重表（[`packages/runtime-core/src/componentEmits.ts:215`](../../../vue/packages/runtime-core/src/componentEmits.ts#L215)） | 记录哪些 once handler 已触发 |
| `propsDefaults` | [packages/runtime-core/src/component.ts:484](../../../vue/packages/runtime-core/src/component.ts#L484) | 默认值工厂结果缓存（[`packages/runtime-core/src/componentProps.ts:481`](../../../vue/packages/runtime-core/src/componentProps.ts#L481)） | 避免每次更新重建默认对象 |
| `setupState` | [packages/runtime-core/src/component.ts:489](../../../vue/packages/runtime-core/src/component.ts#L489) | `proxyRefs(setupResult)`（[`packages/runtime-core/src/component.ts:967`](../../../vue/packages/runtime-core/src/component.ts#L967)） | setup 返回的绑定对象，`__isScriptSetup` 由编译期打上 |
| `devtoolsRawSetupState` | [packages/runtime-core/src/component.ts:494](../../../vue/packages/runtime-core/src/component.ts#L494) | setup 原始返回值（[`packages/runtime-core/src/component.ts:965`](../../../vue/packages/runtime-core/src/component.ts#L965)） | 仅供 devtools 展示 |
| `setupContext` | [packages/runtime-core/src/component.ts:498](../../../vue/packages/runtime-core/src/component.ts#L498) | `createSetupContext`（[`packages/runtime-core/src/component.ts:874`](../../../vue/packages/runtime-core/src/component.ts#L874)） | `{ attrs, slots, emit, expose }` |
| `suspense` / `suspenseId` | [packages/runtime-core/src/component.ts:504](../../../vue/packages/runtime-core/src/component.ts#L504) | 创建时透传（[`packages/runtime-core/src/component.ts:682`](../../../vue/packages/runtime-core/src/component.ts#L682)） | 所属边界与其 pending 轮次，用于丢弃过期轮次 |
| `asyncDep` / `asyncResolved` | [packages/runtime-core/src/component.ts:513](../../../vue/packages/runtime-core/src/component.ts#L513) | `instance.asyncDep = setupResult`（[`packages/runtime-core/src/component.ts:917`](../../../vue/packages/runtime-core/src/component.ts#L917)） | 异步 setup 的 Promise 与已解析标记 |
| `isMounted` / `isUnmounted` / `isDeactivated` | [packages/runtime-core/src/component.ts:520](../../../vue/packages/runtime-core/src/component.ts#L520) | `isMounted` 在首帧末置位（[`packages/runtime-core/src/renderer.ts:1498`](../../../vue/packages/runtime-core/src/renderer.ts#L1498)）；`isUnmounted` 延到 post（[`packages/runtime-core/src/renderer.ts:2445`](../../../vue/packages/runtime-core/src/renderer.ts#L2445)） | 三个布尔位决定走 mount 还是 update 分支 |
| `[LifecycleHooks.BEFORE_CREATE]` 等 14 个槽位 | [packages/runtime-core/src/component.ts:526](../../../vue/packages/runtime-core/src/component.ts#L526) | 全部初始化为 `null`，首次注册时由 `injectHook` 变数组（[`packages/runtime-core/src/apiLifecycle.ts:27`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L27)） | 用枚举缩写当 key，避免 computed property 开销 |
| `f` / `n` | [packages/runtime-core/src/component.ts:584](../../../vue/packages/runtime-core/src/component.ts#L584) | `$forceUpdate` / `$nextTick` 的绑定缓存 | 避免每次访问都新建函数 |
| `ut` / `getCssVars` | [packages/runtime-core/src/component.ts:595](../../../vue/packages/runtime-core/src/component.ts#L595) | `useCssVars` 注入 | Teleport 内 css vars 更新与 hydration 校验 |
| `resolvedOptions` | [packages/runtime-core/src/component.ts:607](../../../vue/packages/runtime-core/src/component.ts#L607) | `resolveMergedOptions` 缓存（[`packages/runtime-core/src/componentOptions.ts:927`](../../../vue/packages/runtime-core/src/componentOptions.ts#L927)） | v2 compat 的 `$options` |

**实例模型的三条不变式**：（1）`vnode.component` 与 `instance.vnode` 互为反向指针，前者在 `mountComponent` 首行写入（[`packages/runtime-core/src/renderer.ts:1241`](../../../vue/packages/runtime-core/src/renderer.ts#L1241)），后者在 `updateComponentPreRender` 更新；（2）`instance.subTree` 是「渲染产物」而 `instance.vnode` 是「别人看我的样子」，`$el` 取的是前者（[`packages/runtime-core/src/componentPublicInstance.ts:406`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L406)）；（3）`scope` 是 effect 的垃圾桶，`watcher`/`computed`/`render effect` 全在里面，卸载只需一次 `stop`。

### proxy 的取值优先级

`PublicInstanceProxyHandlers.get`（[`packages/runtime-core/src/componentPublicInstance.ts:449`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L449)）的完整链路，`$` 开头的 key 走另一条：

| 查找项 | 位置 | 说明 |
| --- | --- | --- |
| `ReactiveFlags.SKIP` | [packages/runtime-core/src/componentPublicInstance.ts:451](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L451) | 返回 true，让 `reactive()` 跳过代理 |
| `accessCache` | [packages/runtime-core/src/componentPublicInstance.ts:470](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L470) | 命中则按缓存类型直取（SETUP/DATA/PROPS/CONTEXT），跳过全部 `hasOwn` |
| `hasSetupBinding` | [packages/runtime-core/src/componentPublicInstance.ts:483](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L483) | setupState 优先，`__isScriptSetup` 时该项不参与缓存 |
| `data` | [packages/runtime-core/src/componentPublicInstance.ts:489](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L489) | Options API 的 data，`__FEATURE_OPTIONS_API__` 关闭时整段摇掉 |
| `props` | [packages/runtime-core/src/componentPublicInstance.ts:493](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L493) | 声明的 prop |
| `ctx` | [packages/runtime-core/src/componentPublicInstance.ts:496](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L496) | computed / methods / 用户 `this.x =` 挂上的属性 |
| `publicPropertiesMap` | [packages/runtime-core/src/componentPublicInstance.ts:504](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L504) | `$el`/`$attrs`/`$slots` 等实例级 API |
| `__cssModules` | [packages/runtime-core/src/componentPublicInstance.ts:518](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L518) | vue-loader 注入的 CSS Modules 映射 |
| `ctx` | [packages/runtime-core/src/componentPublicInstance.ts:522](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L522) | 用户自己挂在 ctx 上、以 `$` 开头的属性 |
| `globalProperties` | [packages/runtime-core/src/componentPublicInstance.ts:528](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L528) | `app.config.globalProperties`，compat 下还会 bind |
| `warn` | [packages/runtime-core/src/componentPublicInstance.ts:558](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L558) | dev 下「accessed during render but is not defined」告警 |

**为什么 `$` 开头要单独查 `publicPropertiesMap`**：这些是「实例级 API」而不是数据，语义上必须优先于用户数据；更重要的是 `map` 里每一项都是一个惰性函数（`$forceUpdate` 才 `queueJob`、`$nextTick` 才 `nextTick.bind`，[`packages/runtime-core/src/componentPublicInstance.ts:417`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L417)），比在每个实例上挂 14 个真实函数省内存。而 `key[0] !== '$'` 的快速分流本身就是为了让 99% 的模板属性访问不进 `map` 查表。`publicPropertiesMap` 定义在 [`packages/runtime-core/src/componentPublicInstance.ts:401`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L401)，compat 构建再 `extend` 上 `$set`/`$delete`/`$scopedSlots`（[`packages/runtime-core/src/compat/instance.ts:115`](../../../vue/packages/runtime-core/src/compat/instance.ts#L115)）。

## 5. 排查手段

**在控制台里抓实例**：`document.querySelector('#app').__vue_app__`（挂载时写入，[`packages/runtime-core/src/apiCreateApp.ts:403`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L403)）→ `. _instance`（[`packages/runtime-core/src/apiCreateApp.ts:406`](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L406)）→ `._instance.subTree`；任意元素上的 `el.__vnode`（[`packages/runtime-core/src/renderer.ts:741`](../../../vue/packages/runtime-core/src/renderer.ts#L741)）→ `.component` 就是该元素的组件实例。EXPLORER 里想直接看 setup 绑定，dev 下 `instance.setupState` 是 `proxyRefs` 后的对象（[`packages/runtime-core/src/component.ts:967`](../../../vue/packages/runtime-core/src/component.ts#L967)），原始对象在 `instance.devtoolsRawSetupState`（[`packages/runtime-core/src/component.ts:965`](../../../vue/packages/runtime-core/src/component.ts#L965)）。

**判断一个属性为什么会/不会被渲染读到**：先看 `instance.accessCache`（[`packages/runtime-core/src/component.ts:864`](../../../vue/packages/runtime-core/src/component.ts#L864)）。它一旦被写成 `AccessTypes.OTHER`，后续同名 key 就不会再走 `hasOwn` 链——所以热更新期间出现「改了 data 名字但模板还取到旧值」，清 `accessCache` 是最快的验证。dev 下 `instance.ctx` 是 `createDevRenderContext`（[`packages/runtime-core/src/componentPublicInstance.ts:687`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L687)），它把 `$` 属性都做成了 getter，所以 `Object.keys(instance.ctx)` 看不到它们，别据此判断「属性丢了」。

**警告溯源**：所有 `[Vue warn]` 都从 `warn` 出来（[`packages/runtime-core/src/warning.ts:35`](../../../vue/packages/runtime-core/src/warning.ts#L35)），它用 `pushWarningContext`（[`packages/runtime-core/src/warning.ts:25`](../../../vue/packages/runtime-core/src/warning.ts#L25)）维护的 vnode 栈拼组件轨迹——所以警告里的 `at <Foo>` 来自栈顶，而不是当前实例。`Property "x" was accessed during render but is not defined on instance` 来自 [`packages/runtime-core/src/componentPublicInstance.ts:557`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L557)；`Extraneous non-props attributes` 来自 [`packages/runtime-core/src/componentRenderUtils.ts:197`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L197)；`setup function returned a promise, but no <Suspense>` 来自 [`packages/runtime-core/src/component.ts:920`](../../../vue/packages/runtime-core/src/component.ts#L920)。

**为什么 `onMounted` 里拿不到子组件的 DOM**，按概率排三种原因：

1. **只跑一次**：`m` 在 `isMounted` 置位前入队（[`packages/runtime-core/src/renderer.ts:1498`](../../../vue/packages/runtime-core/src/renderer.ts#L1498)），组件后续新增的子组件（`v-if` 打开、列表追加）不会再触发父组件的 `m`。要等新子组件的 DOM，用 `watch` + `nextTick` 或把逻辑放进子组件自己的 `m`。
2. **被 Suspense 缓冲**：Suspense pending 分支里的所有 `m`/`u` 都被 `queueEffectWithSuspense` 塞进 `suspense.effects`（[`packages/runtime-core/src/components/Suspense.ts:1123`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1123)），要等边界 `resolve`（[`packages/runtime-core/src/components/Suspense.ts:615`](../../../vue/packages/runtime-core/src/components/Suspense.ts#L615)）才 flush。外层组件的 `m` 早已执行完。
3. **被 KeepAlive 作废**：`unmountComponent` 一开始就 `invalidateMount(m)`（[`packages/runtime-core/src/renderer.ts:2398`](../../../vue/packages/runtime-core/src/renderer.ts#L2398)），`invalidateMount` 给每个钩子打 `DISPOSED`（[`packages/runtime-core/src/renderer.ts:2687`](../../../vue/packages/runtime-core/src/renderer.ts#L2687)）；`deactivate` 里也会作废 `m`/`a`（[`packages/runtime-core/src/components/KeepAlive.ts:182`](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L182)）。被停用过的实例，其首次 `m` 永远不会再跑。

**断点建议**（按排查目标选）：

- [`packages/runtime-core/src/component.ts:877`](../../../vue/packages/runtime-core/src/component.ts#L877)：每一次 `setup()` 的真实入参，能同时看到 props 与 setupContext。
- [`packages/runtime-core/src/component.ts:1022`](../../../vue/packages/runtime-core/src/component.ts#L1022)：`finishComponentSetup` 里判断「是否需要编译 template」的唯一分叉，排查「render 是 NOOP」的第一现场。
- [`packages/runtime-core/src/renderer.ts:1313`](../../../vue/packages/runtime-core/src/renderer.ts#L1313)：`shouldUpdateComponent` 的返回值，决定「父更新了但子没动」。
- [`packages/runtime-core/src/renderer.ts:1356`](../../../vue/packages/runtime-core/src/renderer.ts#L1356)：`componentUpdateFn` 入口，用 `instance.isMounted` 一眼分清 mount 还是 update。
- [`packages/runtime-core/src/apiLifecycle.ts:33`](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L33)：`injectHook` 的 `wrappedHook`，所有钩子的错误包装与 `currentInstance` 恢复都在这一层，钩子里 `getCurrentInstance()` 为 null 时先看这里是否被 `prepend` 覆盖。
- [`packages/runtime-core/src/errorHandling.ts:130`](../../../vue/packages/runtime-core/src/errorHandling.ts#L130)：`handleError` 的向上遍历循环，能把整条 `errorCaptured` 链打印出来。

## 6. 与其他流程的衔接

**`H-RENDER-TO-COMPONENT`（in，FLOW-04）**：FLOW-04 交出来的是「`patch` 命中 `COMPONENT` → `processComponent`」这一行（[`packages/runtime-core/src/renderer.ts:1189`](../../../vue/packages/runtime-core/src/renderer.ts#L1189)），它附带三个承诺：`slotScopeIds` 已写进 vnode（[`packages/runtime-core/src/renderer.ts:1200`](../../../vue/packages/runtime-core/src/renderer.ts#L1200)）、`COMPONENT_KEPT_ALIVE` 的 vnode 在 mount 前被 KeepAlive 的 `activate` 截走（[`packages/runtime-core/src/renderer.ts:1202`](../../../vue/packages/runtime-core/src/renderer.ts#L1202)）、以及 `parentComponent`/`parentSuspense` 两个上下文参数一路透传。本文件从 `mountComponent` 的第一行 `createComponentInstance`（[`packages/runtime-core/src/renderer.ts:1241`](../../../vue/packages/runtime-core/src/renderer.ts#L1241)）接手，两侧的接缝只有两个：**vnode 上的 `component` 反向指针**（这一行写、`updateComponent` 复用，[`packages/runtime-core/src/renderer.ts:1312`](../../../vue/packages/runtime-core/src/renderer.ts#L1312)）和 **`instance.subTree` 与 `patch` 的交换点**（[`packages/runtime-core/src/renderer.ts:1439`](../../../vue/packages/runtime-core/src/renderer.ts#L1439) 首次、[`packages/runtime-core/src/renderer.ts:1590`](../../../vue/packages/runtime-core/src/renderer.ts#L1590) 更新）。反向依赖只有一条：组件侧调 `parentSuspense.registerDep`（[`packages/runtime-core/src/renderer.ts:1279`](../../../vue/packages/runtime-core/src/renderer.ts#L1279)）时用到了 FLOW-04 透传进来的边界对象。

**`H-COMPONENT-TO-DOM`（out，FLOW-06）**：组件边界是「值」与「DOM」的分水岭，本文件交出去四样东西：

1. **attrs fallthrough 的合并时机**：`renderComponentRoot` 在 `patch` 之前用 `cloneVNode` 把 attrs 合到根 vnode 上（[`packages/runtime-core/src/componentRenderUtils.ts:164`](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L164)），合并后的 props 才进 `patchProps`（[`packages/runtime-core/src/renderer.ts:970`](../../../vue/packages/runtime-core/src/renderer.ts#L970)）→ `hostPatchProp`（[`packages/runtime-core/src/renderer.ts:720`](../../../vue/packages/runtime-core/src/renderer.ts#L720)）→ `runtime-dom` 的 `patchProp`（[`packages/runtime-dom/src/patchProp.ts:25`](../../../vue/packages/runtime-dom/src/patchProp.ts#L25)）。所以 FLOW-06 看到的 class/style 已经包含父组件传下来的部分，不需要再关心来源。
2. **事件的 `_vts` 时间戳语义**：`emit` 只负责找到 handler 并 `callWithAsyncErrorHandling`（[`packages/runtime-core/src/componentEmits.ts:207`](../../../vue/packages/runtime-core/src/componentEmits.ts#L207)）；DOM 事件走 `patchEvent`（[`packages/runtime-dom/src/modules/events.ts:36`](../../../vue/packages/runtime-dom/src/modules/events.ts#L36)）与 `_vts` 判定（[`packages/runtime-dom/src/modules/events.ts:113`](../../../vue/packages/runtime-dom/src/modules/events.ts#L113)）。**组件 emit 不带时间戳**，只有原生事件带——两者在 FLOW-06 汇合。
3. **v-model 的编译产物**：组件上的 `v-model` 编译成 `modelValue` + `onUpdate:modelValue`，`emit` 侧识别 `update:` 前缀（[`packages/runtime-core/src/componentEmits.ts:158`](../../../vue/packages/runtime-core/src/componentEmits.ts#L158)）并按 `getModelModifiers`（[`packages/runtime-core/src/helpers/useModel.ts:128`](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L128)）处理 `.trim`/`.number`；元素上的 `v-model` 由 `vModelText`（[`packages/runtime-dom/src/directives/vModel.ts:61`](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61)）接管。
4. **组件根 el 的可见时机**：`initialVNode.el` 在 `patch` 返回后才赋值（[`packages/runtime-core/src/renderer.ts:1451`](../../../vue/packages/runtime-core/src/renderer.ts#L1451)），`$el` 在 dev 下还要过 `getDevRootFragmentEl`（[`packages/runtime-core/src/componentPublicInstance.ts:406`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L406)）。FLOW-06 的 Transition/KeepAlive 移动节点时，必须用 `instance.subTree` 而不是 `instance.vnode`。

**`H-SFC-TO-COMPONENT`（in，FLOW-07）**：FLOW-07 的 `compileScript` 产出三种东西被这里消费：一个 `setup()` 函数本身、一个 `__isScriptSetup` 标记、以及 `__props`/`__emit` 之类的参数形态。对接口只有一处——`setupStatefulComponent` 用 `setup(shallowReadonly(instance.props), setupContext)` 调用（[`packages/runtime-core/src/component.ts:882`](../../../vue/packages/runtime-core/src/component.ts#L882)），其中 `setupContext` 只有当 `setup.length > 1` 时才创建（[`packages/runtime-core/src/component.ts:874`](../../../vue/packages/runtime-core/src/component.ts#L874)），所以编译产物**必须声明第二个参数**才会拿到 attrs/slots/emit。`__isScriptSetup` 打不开两个地方：`hasSetupBinding` 用 `!state.__isScriptSetup` 决定是否走缓存（[`packages/runtime-core/src/componentPublicInstance.ts:446`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L446)），`exposeSetupStateOnRenderContext` 用它决定是否把绑定铺到 `ctx` 上（[`packages/runtime-core/src/componentPublicInstance.ts:738`](../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L738)）；前者影响取值快慢，后者影响 dev 下 `this.x` 能否取到。运行时的 `defineProps`/`defineEmits`/`defineExpose`/`defineOptions`/`defineSlots`/`defineModel` 在本树里全是「调了就警告诉你被编译掉了」的占位（[`packages/runtime-core/src/apiSetupHelpers.ts:92`](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L92) 起，共 6 个宏，`warnRuntimeUsage` 见 [`packages/runtime-core/src/apiSetupHelpers.ts:39`](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L39)）。

**与 FLOW-02 的隐性契约**：本文件不实现队列，但决定了队列的输入——所有 `m`/`u`/`um` 都经 `queuePostRenderEffect`（[`packages/runtime-core/src/renderer.ts:298`](../../../vue/packages/runtime-core/src/renderer.ts#L298)）转成 `queuePostFlushCb`（[`packages/runtime-core/src/scheduler.ts:136`](../../../vue/packages/runtime-core/src/scheduler.ts#L136)），依赖更新则经 `effect.scheduler` 转成 `queueJob`（[`packages/runtime-core/src/renderer.ts:1654`](../../../vue/packages/runtime-core/src/renderer.ts#L1654)）。根挂载的 `flushOnAppMount`（[`packages/runtime-core/src/renderer.ts:2493`](../../../vue/packages/runtime-core/src/renderer.ts#L2493)，定义在 [`packages/runtime-core/src/scheduler.ts:264`](../../../vue/packages/runtime-core/src/scheduler.ts#L264)）保证 `app.mount` 同步返回时首屏 post 钩子已在同一次 flush 里跑完——这是「`mount` 之后立刻能读到 `onMounted` 副作用」的原因。

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `export enum LifecycleHooks` | [packages/runtime-core/src/enums.ts:1](../../../vue/packages/runtime-core/src/enums.ts#L1) | 14 个钩子枚举，缩写即实例字段名 |
| `export interface ComponentInternalInstance` | [packages/runtime-core/src/component.ts:326](../../../vue/packages/runtime-core/src/component.ts#L326) | 实例类型定义，全部字段的权威来源 |
| `export function createComponentInstance` | [packages/runtime-core/src/component.ts:618](../../../vue/packages/runtime-core/src/component.ts#L618) | 实例创建唯一入口 |
| `provides: parent ? parent.provides` | [packages/runtime-core/src/component.ts:647](../../../vue/packages/runtime-core/src/component.ts#L647) | 首次出现即用原型链，inject 免遍历 |
| `scope: new EffectScope` | [packages/runtime-core/src/component.ts:640](../../../vue/packages/runtime-core/src/component.ts#L640) | detached scope，包住组件全部 effect |
| `instance.root =` | [packages/runtime-core/src/component.ts:711](../../../vue/packages/runtime-core/src/component.ts#L711) | 根实例指针 |
| `instance.emit = emit.bind` | [packages/runtime-core/src/component.ts:712](../../../vue/packages/runtime-core/src/component.ts#L712) | 事件派发绑定 |
| `export const setCurrentInstance` | [packages/runtime-core/src/component.ts:777](../../../vue/packages/runtime-core/src/component.ts#L777) | 设置 currentInstance 并打开 scope |
| `instance.scope.on()` | [packages/runtime-core/src/component.ts:780](../../../vue/packages/runtime-core/src/component.ts#L780) | 让 setup 里的 effect 落进组件 scope |
| `export function unsetCurrentInstance` | [packages/runtime-core/src/component.ts:787](../../../vue/packages/runtime-core/src/component.ts#L787) | 清 currentInstance 并关 scope |
| `export function setupComponent` | [packages/runtime-core/src/component.ts:813](../../../vue/packages/runtime-core/src/component.ts#L813) | props → slots → setup 三连 |
| `initProps(instance, props` | [packages/runtime-core/src/component.ts:822](../../../vue/packages/runtime-core/src/component.ts#L822) | setupComponent 第一步 |
| `initSlots(instance, children` | [packages/runtime-core/src/component.ts:823](../../../vue/packages/runtime-core/src/component.ts#L823) | setupComponent 第二步 |
| `function setupStatefulComponent` | [packages/runtime-core/src/component.ts:833](../../../vue/packages/runtime-core/src/component.ts#L833) | proxy 创建 + setup 调用 + 结果分发 |
| `instance.accessCache = Object.create` | [packages/runtime-core/src/component.ts:864](../../../vue/packages/runtime-core/src/component.ts#L864) | 属性访问类型缓存重建 |
| `instance.proxy = new Proxy` | [packages/runtime-core/src/component.ts:866](../../../vue/packages/runtime-core/src/component.ts#L866) | 公共实例代理创建 |
| `setCurrentInstance(instance)` | [packages/runtime-core/src/component.ts:876](../../../vue/packages/runtime-core/src/component.ts#L876) | 进入 setup 的实例上下文 |
| `callWithErrorHandling(` | [packages/runtime-core/src/component.ts:877](../../../vue/packages/runtime-core/src/component.ts#L877) | setup 的错误统一入口 |
| `shallowReadonly(instance.props)` | [packages/runtime-core/src/component.ts:882](../../../vue/packages/runtime-core/src/component.ts#L882) | setup 拿到的 props 为什么只读 |
| `instance.asyncDep = setupResult` | [packages/runtime-core/src/component.ts:917](../../../vue/packages/runtime-core/src/component.ts#L917) | 异步 setup 的挂起点 |
| `export function handleSetupResult` | [packages/runtime-core/src/component.ts:941](../../../vue/packages/runtime-core/src/component.ts#L941) | 函数/对象两条返回分支 |
| `instance.render = setupResult` | [packages/runtime-core/src/component.ts:953](../../../vue/packages/runtime-core/src/component.ts#L953) | setup 返回函数即 render |
| `instance.setupState = proxyRefs` | [packages/runtime-core/src/component.ts:967](../../../vue/packages/runtime-core/src/component.ts#L967) | setup 返回对象即绑定 |
| `export function finishComponentSetup` | [packages/runtime-core/src/component.ts:1005](../../../vue/packages/runtime-core/src/component.ts#L1005) | 补 render + 接 Options API |
| `applyOptions(instance)` | [packages/runtime-core/src/component.ts:1079](../../../vue/packages/runtime-core/src/component.ts#L1079) | Options API 全部字段的落地处 |
| `export function createSetupContext` | [packages/runtime-core/src/component.ts:1150](../../../vue/packages/runtime-core/src/component.ts#L1150) | attrs/slots/emit/expose 四件套 |
| `export function getComponentPublicInstance` | [packages/runtime-core/src/component.ts:1207](../../../vue/packages/runtime-core/src/component.ts#L1207) | expose 后父组件 ref 拿到的对象 |
| `export function injectHook` | [packages/runtime-core/src/apiLifecycle.ts:20](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L20) | 钩子注册，`target[type]` 数组化 |
| `const hooks = target[type]` | [packages/runtime-core/src/apiLifecycle.ts:27](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L27) | 首次注册时建数组 |
| `const wrappedHook =` | [packages/runtime-core/src/apiLifecycle.ts:31](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L31) | 停 tracking + 设 currentInstance + 错误包装 |
| `export const onMounted` | [packages/runtime-core/src/apiLifecycle.ts:86](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L86) | 最常见的 post 钩子 |
| `export const onBeforeUpdate` | [packages/runtime-core/src/apiLifecycle.ts:87](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L87) | 更新前同步钩子 |
| `export function onErrorCaptured` | [packages/runtime-core/src/apiLifecycle.ts:111](../../../vue/packages/runtime-core/src/apiLifecycle.ts#L111) | 唯一不叫 onXxx 的钩子 API |
| `export function callWithErrorHandling` | [packages/runtime-core/src/errorHandling.ts:70](../../../vue/packages/runtime-core/src/errorHandling.ts#L70) | 同步错误捕获 |
| `export function callWithAsyncErrorHandling` | [packages/runtime-core/src/errorHandling.ts:83](../../../vue/packages/runtime-core/src/errorHandling.ts#L83) | 额外挂 Promise reject |
| `export function handleError` | [packages/runtime-core/src/errorHandling.ts:112](../../../vue/packages/runtime-core/src/errorHandling.ts#L112) | 向上找 errorCaptured 的主循环 |
| `const errorCapturedHooks = cur.ec` | [packages/runtime-core/src/errorHandling.ts:131](../../../vue/packages/runtime-core/src/errorHandling.ts#L131) | 逐级取父实例的 ec |
| `export function initProps` | [packages/runtime-core/src/componentProps.ts:199](../../../vue/packages/runtime-core/src/componentProps.ts#L199) | props/attrs 分流 |
| `shallowReactive(props)` | [packages/runtime-core/src/componentProps.ts:226](../../../vue/packages/runtime-core/src/componentProps.ts#L226) | props 只做浅响应 |
| `export function updateProps` | [packages/runtime-core/src/componentProps.ts:246](../../../vue/packages/runtime-core/src/componentProps.ts#L246) | 更新期 props diff 与 fast path |
| `function setFullProps` | [packages/runtime-core/src/componentProps.ts:380](../../../vue/packages/runtime-core/src/componentProps.ts#L380) | 按 propsOptions 与 emitsOptions 分流 |
| `function resolvePropValue` | [packages/runtime-core/src/componentProps.ts:457](../../../vue/packages/runtime-core/src/componentProps.ts#L457) | 默认值与 Boolean casting |
| `export function normalizePropsOptions` | [packages/runtime-core/src/componentProps.ts:515](../../../vue/packages/runtime-core/src/componentProps.ts#L515) | 归一化 + appContext 缓存 |
| `export const initSlots` | [packages/runtime-core/src/componentSlots.ts:185](../../../vue/packages/runtime-core/src/componentSlots.ts#L185) | slots 归一化入口 |
| `export const updateSlots` | [packages/runtime-core/src/componentSlots.ts:207](../../../vue/packages/runtime-core/src/componentSlots.ts#L207) | STABLE 时整体跳过 |
| `export function emit` | [packages/runtime-core/src/componentEmits.ts:113](../../../vue/packages/runtime-core/src/componentEmits.ts#L113) | 组件事件派发 |
| `const modifiers = isCompatModelListener` | [packages/runtime-core/src/componentEmits.ts:159](../../../vue/packages/runtime-core/src/componentEmits.ts#L159) | v-model 修饰符取值 |
| `export function normalizeEmitsOptions` | [packages/runtime-core/src/componentEmits.ts:238](../../../vue/packages/runtime-core/src/componentEmits.ts#L238) | emits 声明归一化 |
| `export function isEmitListener` | [packages/runtime-core/src/componentEmits.ts:296](../../../vue/packages/runtime-core/src/componentEmits.ts#L296) | 判断 key 是不是 emit，决定进不进 attrs |
| `export function provide` | [packages/runtime-core/src/apiInject.ts:10](../../../vue/packages/runtime-core/src/apiInject.ts#L10) | 需要时才分叉 provides |
| `export function inject` | [packages/runtime-core/src/apiInject.ts:47](../../../vue/packages/runtime-core/src/apiInject.ts#L47) | 单次 `in` 查找 + 默认值 |
| `export function defineAsyncComponent` | [packages/runtime-core/src/apiAsyncComponent.ts:47](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L47) | 异步组件包装器 |
| `return defineComponent({` | [packages/runtime-core/src/apiAsyncComponent.ts:119](../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L119) | 异步组件本质是个普通组件 |
| `instance.asyncDep!.catch` | [packages/runtime-core/src/components/Suspense.ts:897](../../../vue/packages/runtime-core/src/components/Suspense.ts#L897) | 异步 setup 失败的处理 |
| `export function renderComponentRoot` | [packages/runtime-core/src/componentRenderUtils.ts:54](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L54) | render 返回值规整 + attrs 合并 |
| `if (fallthroughAttrs && inheritAttrs` | [packages/runtime-core/src/componentRenderUtils.ts:164](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L164) | attrs 落到根 vnode 的那一行 |
| `export function shouldUpdateComponent` | [packages/runtime-core/src/componentRenderUtils.ts:374](../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L374) | 子组件要不要重渲染的裁决 |
| `export function applyOptions` | [packages/runtime-core/src/componentOptions.ts:520](../../../vue/packages/runtime-core/src/componentOptions.ts#L520) | Options API 入口，bc 在这里 |
| `export function resolveMergedOptions` | [packages/runtime-core/src/componentOptions.ts:927](../../../vue/packages/runtime-core/src/componentOptions.ts#L927) | mixins/extends 合并与缓存 |
| `const processComponent =` | [packages/runtime-core/src/renderer.ts:1189](../../../vue/packages/runtime-core/src/renderer.ts#L1189) | FLOW-04 交出的分发点 |
| `const mountComponent: MountComponentFn` | [packages/runtime-core/src/renderer.ts:1226](../../../vue/packages/runtime-core/src/renderer.ts#L1226) | 组件挂载主流程 |
| `(initialVNode.component = createComponentInstance` | [packages/runtime-core/src/renderer.ts:1241](../../../vue/packages/runtime-core/src/renderer.ts#L1241) | 实例与 vnode 反向指针的建立点 |
| `setupComponent(instance, false, optimized)` | [packages/runtime-core/src/renderer.ts:1266](../../../vue/packages/runtime-core/src/renderer.ts#L1266) | 挂载期初始化 |
| `const setupRenderEffect: SetupRenderEffectFn` | [packages/runtime-core/src/renderer.ts:1347](../../../vue/packages/runtime-core/src/renderer.ts#L1347) | render effect 创建 |
| `const componentUpdateFn = () =>` | [packages/runtime-core/src/renderer.ts:1356](../../../vue/packages/runtime-core/src/renderer.ts#L1356) | mount/update 唯一分流处 |
| `if (bm) {` | [packages/runtime-core/src/renderer.ts:1365](../../../vue/packages/runtime-core/src/renderer.ts#L1365) | beforeMount 同步触发 |
| `const subTree = (instance.subTree = renderComponentRoot` | [packages/runtime-core/src/renderer.ts:1432](../../../vue/packages/runtime-core/src/renderer.ts#L1432) | 首次渲染产物 |
| `if (m) {` | [packages/runtime-core/src/renderer.ts:1454](../../../vue/packages/runtime-core/src/renderer.ts#L1454) | mounted 入 post 队列的分叉 |
| `queuePostRenderEffect(m, parentSuspense)` | [packages/runtime-core/src/renderer.ts:1455](../../../vue/packages/runtime-core/src/renderer.ts#L1455) | mounted 真正的入队点 |
| `instance.a && queuePostRenderEffect` | [packages/runtime-core/src/renderer.ts:1487](../../../vue/packages/runtime-core/src/renderer.ts#L1487) | KeepAlive 根的 activated |
| `instance.isMounted = true` | [packages/runtime-core/src/renderer.ts:1498](../../../vue/packages/runtime-core/src/renderer.ts#L1498) | 后续更新走 else 分支 |
| `if (bu) {` | [packages/runtime-core/src/renderer.ts:1561](../../../vue/packages/runtime-core/src/renderer.ts#L1561) | beforeUpdate 在 render 之前 |
| `const nextTree = renderComponentRoot` | [packages/runtime-core/src/renderer.ts:1580](../../../vue/packages/runtime-core/src/renderer.ts#L1580) | 更新期渲染 |
| `if (u) {` | [packages/runtime-core/src/renderer.ts:1615](../../../vue/packages/runtime-core/src/renderer.ts#L1615) | updated 入 post 队列 |
| `instance.scope.on()` | [packages/runtime-core/src/renderer.ts:1646](../../../vue/packages/runtime-core/src/renderer.ts#L1646) | 渲染 effect 落进组件 scope |
| `const update = (instance.update =` | [packages/runtime-core/src/renderer.ts:1650](../../../vue/packages/runtime-core/src/renderer.ts#L1650) | instance.update 的赋值点 |
| `const job: SchedulerJob = (instance.job =` | [packages/runtime-core/src/renderer.ts:1651](../../../vue/packages/runtime-core/src/renderer.ts#L1651) | 调度器 job 的赋值点 |
| `effect.scheduler = () => queueJob(job)` | [packages/runtime-core/src/renderer.ts:1654](../../../vue/packages/runtime-core/src/renderer.ts#L1654) | 依赖变更只入队 |
| `effect.onTrack = instance.rtc` | [packages/runtime-core/src/renderer.ts:1661](../../../vue/packages/runtime-core/src/renderer.ts#L1661) | renderTracked 的挂载 |
| `effect.onTrigger = instance.rtg` | [packages/runtime-core/src/renderer.ts:1664](../../../vue/packages/runtime-core/src/renderer.ts#L1664) | renderTriggered 的挂载 |
| `const updateComponentPreRender` | [packages/runtime-core/src/renderer.ts:1672](../../../vue/packages/runtime-core/src/renderer.ts#L1672) | 更新前换 vnode/props/slots |
| `const unmountComponent =` | [packages/runtime-core/src/renderer.ts:2388](../../../vue/packages/runtime-core/src/renderer.ts#L2388) | 卸载主流程 |
| `invalidateMount(m)` | [packages/runtime-core/src/renderer.ts:2398](../../../vue/packages/runtime-core/src/renderer.ts#L2398) | 作废还没跑的 mounted |
| `if (bum) {` | [packages/runtime-core/src/renderer.ts:2402](../../../vue/packages/runtime-core/src/renderer.ts#L2402) | beforeUnmount 同步触发 |
| `scope.stop()` | [packages/runtime-core/src/renderer.ts:2414](../../../vue/packages/runtime-core/src/renderer.ts#L2414) | 一次停掉全部 effect |
| `queuePostRenderEffect(um, parentSuspense)` | [packages/runtime-core/src/renderer.ts:2431](../../../vue/packages/runtime-core/src/renderer.ts#L2431) | unmounted 入 post 队列 |
| `instance.isUnmounted = true` | [packages/runtime-core/src/renderer.ts:2445](../../../vue/packages/runtime-core/src/renderer.ts#L2445) | 卸载标记延到 post |
| `export function invalidateMount` | [packages/runtime-core/src/renderer.ts:2687](../../../vue/packages/runtime-core/src/renderer.ts#L2687) | 给钩子打 DISPOSED 的实现 |
| `export const queuePostRenderEffect` | [packages/runtime-core/src/renderer.ts:298](../../../vue/packages/runtime-core/src/renderer.ts#L298) | 组件钩子进 post 队列的唯一出口 |
| `const cache: Cache = new Map()` | [packages/runtime-core/src/components/KeepAlive.ts:112](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L112) | KeepAlive 缓存 |
| `const keys: Keys = new Set()` | [packages/runtime-core/src/components/KeepAlive.ts:113](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L113) | LRU 的次序来源 |
| `const key = vnode.key == null ? comp : vnode.key` | [packages/runtime-core/src/components/KeepAlive.ts:356](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L356) | 缓存 key 的算法 |
| `pruneCacheEntry(keys.values().next().value!)` | [packages/runtime-core/src/components/KeepAlive.ts:390](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L390) | max 超限时淘汰最旧 |
| `function pruneCacheEntry` | [packages/runtime-core/src/components/KeepAlive.ts:230](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L230) | 淘汰单个缓存项 |
| `export const KeepAlive` | [packages/runtime-core/src/components/KeepAlive.ts:409](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L409) | 内置组件导出（compat 下多包一层 decorate） |
| `export function onActivated` | [packages/runtime-core/src/components/KeepAlive.ts:434](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L434) | activated 注册 |
| `function registerKeepAliveHook` | [packages/runtime-core/src/components/KeepAlive.ts:448](../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L448) | 往所有 KeepAlive 根祖先注入 |
| `const isTeleportDisabled` | [packages/runtime-core/src/components/Teleport.ts:33](../../../vue/packages/runtime-core/src/components/Teleport.ts#L33) | `disabled` 与 `disabled=""` 都算真 |
| `const resolveTarget` | [packages/runtime-core/src/components/Teleport.ts:45](../../../vue/packages/runtime-core/src/components/Teleport.ts#L45) | `to` 的 querySelector 解析 |
| `export const Teleport` | [packages/runtime-core/src/components/Teleport.ts:551](../../../vue/packages/runtime-core/src/components/Teleport.ts#L551) | 内置组件导出 |
| `export const Suspense = (__FEATURE_SUSPENSE__` | [packages/runtime-core/src/components/Suspense.ts:165](../../../vue/packages/runtime-core/src/components/Suspense.ts#L165) | 开关关闭时导出 null |
| `function createSuspenseBoundary` | [packages/runtime-core/src/components/Suspense.ts:548](../../../vue/packages/runtime-core/src/components/Suspense.ts#L548) | 边界对象创建与 deps 计数 |
| `resolve(resume = false, sync = false)` | [packages/runtime-core/src/components/Suspense.ts:615](../../../vue/packages/runtime-core/src/components/Suspense.ts#L615) | pending → active 的切换 |
| `registerDep(instance, setupRenderEffect` | [packages/runtime-core/src/components/Suspense.ts:852](../../../vue/packages/runtime-core/src/components/Suspense.ts#L852) | 异步依赖注册与 deps 递减 |
| `export function queueEffectWithSuspense` | [packages/runtime-core/src/components/Suspense.ts:1123](../../../vue/packages/runtime-core/src/components/Suspense.ts#L1123) | 钩子被缓冲到 suspense.effects |
| `export const BaseTransition` | [packages/runtime-core/src/components/BaseTransition.ts:317](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L317) | 过渡的抽象层，DOM 侧在 FLOW-06 |
| `export function resolveTransitionHooks` | [packages/runtime-core/src/components/BaseTransition.ts:341](../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L341) | 生成 enter/leave 钩子 |
| `export function createAppContext` | [packages/runtime-core/src/apiCreateApp.ts:224](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L224) | appContext 形状，provides 在这里初始化 |
| `export function createAppAPI` | [packages/runtime-core/src/apiCreateApp.ts:253](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L253) | 应用工厂，本文件的退出锚点 |
| `mount(` | [packages/runtime-core/src/apiCreateApp.ts:358](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L358) | 根挂载：建 vnode、写 appContext、render |
| `vnode.appContext = context` | [packages/runtime-core/src/apiCreateApp.ts:375](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L375) | 根实例 appContext 的来源 |
| `render(vnode, rootContainer, namespace)` | [packages/runtime-core/src/apiCreateApp.ts:398](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L398) | 交给 renderer |
| `unmount()` | [packages/runtime-core/src/apiCreateApp.ts:431](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L431) | `render(null, container)` |
| `provide(key, value)` | [packages/runtime-core/src/apiCreateApp.ts:449](../../../vue/packages/runtime-core/src/apiCreateApp.ts#L449) | 应用级 provide，落 appContext.provides |
| `export function defineProps` | [packages/runtime-core/src/apiSetupHelpers.ts:92](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L92) | 宏占位，被当真调用时由 `warnRuntimeUsage` 提示 |
| `export function defineModel` | [packages/runtime-core/src/apiSetupHelpers.ts:331](../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L331) | 宏占位，运行时实现在 useModel |
| `export function useModel` | [packages/runtime-core/src/helpers/useModel.ts:20](../../../vue/packages/runtime-core/src/helpers/useModel.ts#L20) | defineModel 的运行时实现 |
| `export function warn` | [packages/runtime-core/src/warning.ts:35](../../../vue/packages/runtime-core/src/warning.ts#L35) | 所有 `[Vue warn]` 的出口 |
| `export function proxyRefs` | [packages/reactivity/src/ref.ts:277](../../../vue/packages/reactivity/src/ref.ts#L277) | setupState 自动解 ref |
| `on(): void` | [packages/reactivity/src/effectScope.ts:125](../../../vue/packages/reactivity/src/effectScope.ts#L125) | 激活 scope，effect 才会被收进来 |
| `stop(fromParent?: boolean)` | [packages/reactivity/src/effectScope.ts:162](../../../vue/packages/reactivity/src/effectScope.ts#L162) | 卸载时一次性停止 |
| `export function queueJob` | [packages/runtime-core/src/scheduler.ts:110](../../../vue/packages/runtime-core/src/scheduler.ts#L110) | 组件 job 入主队列（FLOW-02） |
| `export function queuePostFlushCb` | [packages/runtime-core/src/scheduler.ts:136](../../../vue/packages/runtime-core/src/scheduler.ts#L136) | 钩子的真正落点（FLOW-02） |
| `export function flushOnAppMount` | [packages/runtime-core/src/scheduler.ts:264](../../../vue/packages/runtime-core/src/scheduler.ts#L264) | 根挂载的首屏 post flush 边界 |
| `export const patchProp` | [packages/runtime-dom/src/patchProp.ts:25](../../../vue/packages/runtime-dom/src/patchProp.ts#L25) | H-COMPONENT-TO-DOM 的下游承接点 |
| `export const vModelText` | [packages/runtime-dom/src/directives/vModel.ts:61](../../../vue/packages/runtime-dom/src/directives/vModel.ts#L61) | 元素级 v-model 指令（FLOW-06） |
