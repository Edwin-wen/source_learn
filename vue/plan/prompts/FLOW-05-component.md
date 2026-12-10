# FLOW-05 · 组件实例与生命周期（`vue-component`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 **FLOW-05 Agent**，代号 `vue-component`，负责**组件实例、生命周期、内置组件**这条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，`main`，`5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（先读，已冻结） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/05-component-lifecycle.md` |
| 文档 ID | `FLOW-05` |
| 前置 | **FLOW-04 已完成**，产出在 `docs/04-renderer-vnode.md`，先读它的 `patch`/`processComponent` 部分 |
| 核心文件 | `packages/runtime-core/src/component.ts`（1322 行，禁止整读） |

**纪律**：同契约第六节。另加：不要讲 vnode diff 主干（FLOW-04），
不要讲 `patchProp` 的 DOM 实现（FLOW-06）——只写到组件边界。

## ⚠️ 本树特有

- `LifecycleHooks` 枚举有 **14 个值**（[`enums.ts:1`](../../../../vue/packages/runtime-core/src/enums.ts#L1)），比文档上常见的 11 个多：
  `RENDER_TRIGGERED`('rtg') / `RENDER_TRACKED`('rtc') / `ERROR_CAPTURED`('ec') / `SERVER_PREFETCH`('sp')
- `apiSetupHelpers.ts` 里除了 `defineProps`/`defineEmits`/`defineExpose`/`defineOptions`，
  还有 `defineModel` 相关的运行时辅助（需自己 grep 确认是否在本文件或别处）
- `Suspense` 是**实验性**的，`__FEATURE_SUSPENSE__` 编译期开关（[`Suspense.ts:165`](../../../../vue/packages/runtime-core/src/components/Suspense.ts#L165)）；
  `KeepAlive` 也受 `__COMPAT__` 影响（[`KeepAlive.ts:409`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L409)）
- `instance.scope`（`EffectScope`）包住整个组件，`scope.on()`/`scope.off()` 在 [`component.ts:780/782`](../../../../vue/packages/runtime-core/src/component.ts#L780)
- 有 `flushOnAppMount`/`minUid` 的新调度语义（FLOW-02 会讲，你只需在挂载时序里引用）

---

## 1. 你的 scope

**scope_in**

- `createComponentInstance`（[`component.ts:618`](../../../../vue/packages/runtime-core/src/component.ts#L618)）—— `ComponentInternalInstance` 的全部字段
- `setupComponent`（[`component.ts:813`](../../../../vue/packages/runtime-core/src/component.ts#L813)）→ `setupStatefulComponent`（`833`）→ `finishComponentSetup`（`1005`）
- `setup()` 的调用约定、返回值处理（对象 → `proxyRefs`，函数 → render）、`setup` 里 `this` 为什么是 undefined
- `PublicInstanceProxyHandlers`（[`componentPublicInstance.ts:449`](../../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L449)）的取值优先级
  （setupState → data → props → ctx → globalProperties）
- props：`initProps`（[`componentProps.ts:199`](../../../../vue/packages/runtime-core/src/componentProps.ts#L199)）/ `updateProps`（`246`）/ `normalizePropsOptions`（`515`）
  的校验、默认值、`attrs` 分流
- slots：`initSlots`（[`componentSlots.ts:185`](../../../../vue/packages/runtime-core/src/componentSlots.ts#L185)）、动态 slots、`$slots`/`$scopedSlots`
- emits：`emit`（[`componentEmits.ts:113`](../../../../vue/packages/runtime-core/src/componentEmits.ts#L113)）/ `normalizeEmitsOptions`（`238`）、`v-on` 的 fallthrough
- 生命周期：`injectHook`（[`apiLifecycle.ts:20`](../../../../vue/packages/runtime-core/src/apiLifecycle.ts#L20)）、14 个钩子的注册与触发点、`onErrorCaptured`
- `provide`/`inject`（[`apiInject.ts:10/37`](../../../../vue/packages/runtime-core/src/apiInject.ts#L10)）与 `appContext.provides`
- `defineAsyncComponent`（[`apiAsyncComponent.ts:47`](../../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L47)）的加载/超时/错误/`Suspense` 集成
- `renderComponentRoot`（[`componentRenderUtils.ts:54`](../../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L54)）：`render` 返回值的规整、`inheritAttrs`
- 错误处理：`callWithErrorHandling`（[`errorHandling.ts:70`](../../../../vue/packages/runtime-core/src/errorHandling.ts#L70)）/ `handleError`（`112`）/ `ErrorCodes`
- Options API 桥接：`applyOptions`（[`componentOptions.ts:520`](../../../../vue/packages/runtime-core/src/componentOptions.ts#L520)）/ `resolveMergedOptions`（`927`）
- 四个内置组件：`BaseTransition`（[`components/BaseTransition.ts:317`](../../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L317)）、`KeepAlive`（[`KeepAlive.ts:409`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L409)）、
  `Teleport`（[`Teleport.ts:551`](../../../../vue/packages/runtime-core/src/components/Teleport.ts#L551)）、`Suspense`（[`Suspense.ts:165`](../../../../vue/packages/runtime-core/src/components/Suspense.ts#L165)）
- `createAppAPI`（[`apiCreateApp.ts:253`](../../../../vue/packages/runtime-core/src/apiCreateApp.ts#L253)）：`app.mount`（`358`）/ `app.unmount`（`431`）/ `app.provide`（`449`）

**scope_out**

- `patch`/`mountElement`/`patchChildren` → FLOW-04
- 队列与 `nextTick` → FLOW-02
- `v-model`/`v-show` 的 DOM 实现 → FLOW-06
- `<script setup>` 编译期宏展开 → FLOW-07

---

## 2. 必答问题

1. **`ComponentInternalInstance` 的完整字段表**：`uid`/`type`/`parent`/`appContext`/`vnode`/`next`/
   `subTree`/`effect`/`update`/`scope`/`props`/`slots`/`ctx`/`data`/`setupState`/`proxy`/`exposed`/
   `propsOptions`/`emitsOptions`/`inheritAttrs`/`isMounted`/`isUnmounted`/`isDeactivated`… 逐个说明用途
2. **`setup()` 的执行时机**：在 `mountComponent` → `setupComponent` → `setupStatefulComponent` 的哪一步？
   为什么 `setup` 里能拿到 `props` 但 `this` 是 `undefined`？
3. **`setup` 返回值的三条分支**：对象 / 函数 / Promise（`async setup` + Suspense）。各走哪段代码？
4. **`PublicInstanceProxyHandlers.get` 的查找顺序**：给出完整优先级链与每种的源码位置。
   为什么 `$` 开头要查 `publicPropertiesMap`。
5. **`instance.update` 是谁赋值的**？它内部做了什么（跳到 FLOW-04 的 `updateComponent` 但不展开），
   和 `instance.effect` 的关系是什么？
6. **生命周期钩子的注册与触发**：`injectHook` 怎么把钩子挂到 `instance[type]` 数组上？
   `onMounted` 为什么被包进 post 队列？`onBeforeUpdate` 在 `updateComponent` 之前还是之后？
   给出每个钩子的触发点 `file:line`（**14 个枚举值都要覆盖，没有触发点的说明原因**）
7. **`provide`/`inject` 的解析链**：`inject` 沿 `parent` 往上找的顺序，`appContext.provides` 在哪一层，
   `injectionKey` 的 Symbol 用法
8. **`KeepAlive` 的缓存算法**：`cache: Map`（[`KeepAlive.ts:112`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L112)）的 key 怎么算、
   `max` 的 LRU 淘汰（`pruneCache`，`215`）、`onActivated`/`onDeactivated` 在何时调用
9. **`Teleport` 的 `target` 解析与 `disabled` 语义**；`Teleport` 在 SSR 下怎么处理（一句话，详见 08）
10. **`Suspense` 的 resolve 流程**：`__FEATURE_SUSPENSE__` 关掉时是什么行为？
11. **错误传播链**：子组件抛错 → `handleError` → 父级 `errorCaptured` → `app.config.errorHandler`，
    中间经过哪些函数
12. **`app.mount` 做了什么**：`createAppAPI` 的 `mount` 里 `render` 之前准备了哪些东西
    （`appContext`、`rootComponent`、`container._vnode`）

---

## 3. 已核实的锚点种子（自己再验行号）

| 符号 | 位置（待复验） |
| --- | --- |
| `export enum LifecycleHooks` | [`packages/runtime-core/src/enums.ts:1`](../../../../vue/packages/runtime-core/src/enums.ts#L1) |
| `export function createComponentInstance` | [`packages/runtime-core/src/component.ts:618`](../../../../vue/packages/runtime-core/src/component.ts#L618) |
| `instance.scope.on()` | [`packages/runtime-core/src/component.ts:780`](../../../../vue/packages/runtime-core/src/component.ts#L780) |
| `export function setupComponent` | [`packages/runtime-core/src/component.ts:813`](../../../../vue/packages/runtime-core/src/component.ts#L813) |
| `function setupStatefulComponent` | [`packages/runtime-core/src/component.ts:833`](../../../../vue/packages/runtime-core/src/component.ts#L833) |
| `export function finishComponentSetup` | [`packages/runtime-core/src/component.ts:1005`](../../../../vue/packages/runtime-core/src/component.ts#L1005) |
| `export const PublicInstanceProxyHandlers` | [`packages/runtime-core/src/componentPublicInstance.ts:449`](../../../../vue/packages/runtime-core/src/componentPublicInstance.ts#L449) |
| `export function initProps` | [`packages/runtime-core/src/componentProps.ts:199`](../../../../vue/packages/runtime-core/src/componentProps.ts#L199) |
| `export function updateProps` | [`packages/runtime-core/src/componentProps.ts:246`](../../../../vue/packages/runtime-core/src/componentProps.ts#L246) |
| `export function normalizePropsOptions` | [`packages/runtime-core/src/componentProps.ts:515`](../../../../vue/packages/runtime-core/src/componentProps.ts#L515) |
| `export const initSlots` | [`packages/runtime-core/src/componentSlots.ts:185`](../../../../vue/packages/runtime-core/src/componentSlots.ts#L185) |
| `export function emit` | [`packages/runtime-core/src/componentEmits.ts:113`](../../../../vue/packages/runtime-core/src/componentEmits.ts#L113) |
| `export function normalizeEmitsOptions` | [`packages/runtime-core/src/componentEmits.ts:238`](../../../../vue/packages/runtime-core/src/componentEmits.ts#L238) |
| `export function injectHook` | [`packages/runtime-core/src/apiLifecycle.ts:20`](../../../../vue/packages/runtime-core/src/apiLifecycle.ts#L20) |
| `export const onMounted` | [`packages/runtime-core/src/apiLifecycle.ts:86`](../../../../vue/packages/runtime-core/src/apiLifecycle.ts#L86) |
| `export function provide` | [`packages/runtime-core/src/apiInject.ts:10`](../../../../vue/packages/runtime-core/src/apiInject.ts#L10) |
| `export function inject` | [`packages/runtime-core/src/apiInject.ts:37`](../../../../vue/packages/runtime-core/src/apiInject.ts#L37) |
| `export function defineAsyncComponent` | [`packages/runtime-core/src/apiAsyncComponent.ts:47`](../../../../vue/packages/runtime-core/src/apiAsyncComponent.ts#L47) |
| `export function renderComponentRoot` | [`packages/runtime-core/src/componentRenderUtils.ts:54`](../../../../vue/packages/runtime-core/src/componentRenderUtils.ts#L54) |
| `export function callWithErrorHandling` | [`packages/runtime-core/src/errorHandling.ts:70`](../../../../vue/packages/runtime-core/src/errorHandling.ts#L70) |
| `export function handleError` | [`packages/runtime-core/src/errorHandling.ts:112`](../../../../vue/packages/runtime-core/src/errorHandling.ts#L112) |
| `export function applyOptions` | [`packages/runtime-core/src/componentOptions.ts:520`](../../../../vue/packages/runtime-core/src/componentOptions.ts#L520) |
| `export function resolveMergedOptions` | [`packages/runtime-core/src/componentOptions.ts:927`](../../../../vue/packages/runtime-core/src/componentOptions.ts#L927) |
| `export const BaseTransition` | [`packages/runtime-core/src/components/BaseTransition.ts:317`](../../../../vue/packages/runtime-core/src/components/BaseTransition.ts#L317) |
| `export const KeepAlive` | [`packages/runtime-core/src/components/KeepAlive.ts:409`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L409) |
| `const cache` | [`packages/runtime-core/src/components/KeepAlive.ts:112`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L112) |
| `function pruneCache` | [`packages/runtime-core/src/components/KeepAlive.ts:215`](../../../../vue/packages/runtime-core/src/components/KeepAlive.ts#L215) |
| `export const Teleport` | [`packages/runtime-core/src/components/Teleport.ts:551`](../../../../vue/packages/runtime-core/src/components/Teleport.ts#L551) |
| `export const Suspense` | [`packages/runtime-core/src/components/Suspense.ts:165`](../../../../vue/packages/runtime-core/src/components/Suspense.ts#L165) |
| `export function createAppAPI` | [`packages/runtime-core/src/apiCreateApp.ts:253`](../../../../vue/packages/runtime-core/src/apiCreateApp.ts#L253) |
| `export function defineProps`（运行时） | [`packages/runtime-core/src/apiSetupHelpers.ts:92`](../../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L92) |
| `export function defineEmits`（运行时） | [`packages/runtime-core/src/apiSetupHelpers.ts:150`](../../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L150) |
| `export function defineExpose` | [`packages/runtime-core/src/apiSetupHelpers.ts:181`](../../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L181) |
| `export function defineOptions` | [`packages/runtime-core/src/apiSetupHelpers.ts:196`](../../../../vue/packages/runtime-core/src/apiSetupHelpers.ts#L196) |

---

## 4. 正文结构

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / 实例模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：mermaid 画「createComponentInstance → setupComponent(setup/props/slots) →
  首次 render → 生命周期钩子顺序 → update → unmount」。**另画一张 14 个生命周期钩子的时序表**
- **第 3 节**建议：① 实例创建 → ② setup 执行 → ③ props/slots/emits →
  ④ 首次渲染与挂载钩子 → ⑤ 更新与卸载 → ⑥ provide/inject 与错误传播 → ⑦ 内置组件
- **第 4 节**：`ComponentInternalInstance` 字段表（这个表是本文件最有价值的部分，要写全）
- **第 5 节**：排查手段——`instance.ctx`/`setupState` 怎么在控制台看（给 `vnode.component` 路径）；
  `__DEV__` 下的警告对应 `warning.ts` 里哪个函数；为什么 `onMounted` 里拿不到子组件 DOM
- **第 6 节**：必须包含 `H-RENDER-TO-COMPONENT`(in)、`H-COMPONENT-TO-DOM`(out)

## 5. front-matter 关键字段

```yaml
doc_id: FLOW-05
owner: vue-component
entry_anchor: "createComponentInstance @ packages/runtime-core/src/component.ts:618"
exit_anchor:  "createAppAPI @ packages/runtime-core/src/apiCreateApp.ts:253"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-RENDER-TO-COMPONENT"
  - peer: FLOW-06
    direction: out
    anchor_id: "H-COMPONENT-TO-DOM"
```

## 6. 交付前自检

- [ ] 12 个必答问题都有答案或进 open_questions
- [ ] **14 个 `LifecycleHooks` 枚举值**每个都说明触发点，或标明「本树无触发点」
- [ ] `ComponentInternalInstance` 字段表写全
- [ ] `KeepAlive` 的 LRU 与 `Suspense` 的开关行为讲清
- [ ] 7 节标题一字不差；正文 250–450 行
- [ ] 所有 `file:line` 自己 grep 复验过；只写 `docs/05-component-lifecycle.md`
