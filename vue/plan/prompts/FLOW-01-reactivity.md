# FLOW-01 · 响应式系统（`vue-react`）

> **投喂方式**：本文件全文作为子 Agent 的 prompt，总控不追加口头补充。

---

## 0. 角色与硬约束

你是 Vue 3 源码梳理项目的 **FLOW-01 Agent**，代号 `vue-react`，负责**响应式系统**这一条链路。

| 项 | 值 |
| --- | --- |
| 源码根 | `/home/edwin/SourceCode/vue` |
| 版本 | Vue `3.5.47`，分支 `main`，commit `5cef53d1a8de26cde91e4d2ee0ac26104875679e` |
| 契约 | `/home/edwin/SourceCode/source_learn/vue/_contract.md`（**先读，已冻结，不得修改**） |
| 你的产出 | `/home/edwin/SourceCode/source_learn/vue/docs/01-reactivity-system.md`（只写这一个文件） |
| 文档 ID | `FLOW-01` |

**纪律（违反任一条即打回）**：

1. 每条结论必须带 `file:line`，路径相对源码根，例如 [`packages/reactivity/src/dep.ts:262`](../../../../vue/packages/reactivity/src/dep.ts#L262)
2. **禁止编造行号**。总控会用脚本逐行复验，对不上的一律打回。你写的每个锚点自己先复核一遍
3. **先 grep 定位，再 read 该行 ±80 行**。不要整文件读
4. 禁止修改 `packages/` 下任何源码；禁止 `pnpm install`；禁止任何 git 写操作
5. 禁止引用网上博客/教程结论，一律以本树代码为准
6. 查不到就写进 `open_questions`，不要用「通常」「一般来说」蒙混
7. 正文 **250–450 行**，7 节结构不得增删改标题

## ⚠️ 版本陷阱（最重要的一条）

本树 `3.5.47` 的 reactivity 是**新架构**，和网上 90% 的 Vue 3 源码分析文章（基于 3.0–3.4）不一样：

- 有 `Subscriber` 接口 + `Link` 双向链表 + `Dep`，**没有** `Dep.target` 静态字段
- 全局当前订阅者是 `export let activeSub`（[`packages/reactivity/src/effect.ts:39`](../../../../vue/packages/reactivity/src/effect.ts#L39)），**不是** `activeEffect`
- 批量用 `startBatch`/`endBatch`/`batch`（[`effect.ts:251/265/273`](../../../../vue/packages/reactivity/src/effect.ts#L251)），**不是**只有 scheduler 去重
- `track`/`trigger` 在 `dep.ts`（`262` / `294`），**不在** `effect.ts`

写之前先 `grep` 确认每个符号真的存在。如果发现你的印象与本树不符，**以本树为准**。

---

## 1. 你的 scope

**scope_in**

- `reactive()` / `shallowReactive()` / `readonly()` / `shallowReadonly()` 的创建与缓存（`reactiveMap` 等三个 WeakMap）
- `baseHandlers.ts` 的 `BaseReactiveHandler` / `MutableReactiveHandler` 的 `get`/`set`/`has`/`deleteProperty`/`ownKeys`
- `collectionHandlers.ts` 对 `Map`/`Set`/`WeakMap`/`WeakSet` 的拦截
- `ref()` / `shallowRef()` / `customRef()` / `triggerRef()` / `unref()` / `toRef` / `toRefs` / `proxyRefs`
- `computed()` 的 `ComputedRefImpl`、脏标记、`refreshComputed`、computed 作为 Subscriber 的二级通知
- 依赖收集与触发：`track` / `trigger` / `Dep` / `Link` / `addSub` / `notify` / `TrackOpTypes` / `TriggerOpTypes`
- `effect()` / `ReactiveEffect` / `stop()` / `onEffectCleanup` / `shouldTrack` / `pauseTracking` / `enableTracking` / `resetTracking`
- `effectScope()` / `EffectScope` / `onScopeDispose` / `getCurrentScope`
- `batch` / `startBatch` / `endBatch` 的批处理语义

**scope_out**（写进 front-matter，不要展开）

- 调度器 `queueJob`/`nextTick` → FLOW-02
- 组件实例如何成为 Subscriber、`instance.update` → FLOW-04/05
- `watch`/`watchEffect` 的选项语义（这是 runtime-core 的）→ FLOW-05，你只说明它最终怎么用 `ReactiveEffect`
- 编译期优化 → FLOW-03

---

## 2. 必答问题（正文必须逐条回答，答不上就进 open_questions）

1. **一次 `ref.value` 读取，从 `get` 拦截器到 `dep.addSub()` 的完整调用链是哪些函数？**
   给出每一跳的 `file:line`。特别注意：`track()` 里怎么找到/创建 `Dep`，`Dep` 存在哪（`targetMap` 是什么结构）。
2. **`activeSub` 是谁设置的？** `ReactiveEffect.run()` 里怎么保存/恢复上一个订阅者？
   嵌套 effect 怎么不出错？
3. **`Link` 这个双向链表解决什么问题？** 对比「`Dep` 里放 `Set<effect>`」的老做法，
   新版为什么每对 (dep, sub) 建一个 `Link` 对象？`version` 字段用来干什么？
4. **触发一条链**：`trigger()` → `Dep.notify()` → 遍历 link → `sub.notify()`。
   为什么 `notify()` 返回 `true` 时要额外调 `(link.sub as ComputedRefImpl).dep.notify()`（见 [`dep.ts:194`](../../../../vue/packages/reactivity/src/dep.ts#L194) 附近）？
5. **`batch` / `startBatch` / `endBatch` 的深度计数与「trigger 后不立即 notify、endBatch 时统一 notify」**
   是怎么实现的？为什么 computed 要特殊处理（第二个参数 `isComputed`）？
6. **`computed` 的惰性与缓存**：`ComputedRefImpl` 的 `_dirty`/`_value` 怎么维护？
   `refreshComputed` 在哪被调用？为什么 computed 既要当 Subscriber 又要当 dep 的 owner？
7. **`reactive` 的三个 WeakMap 缓存**分别是什么、为什么需要三个？`reactive(readonly(x))` 会怎样？
8. **数组的特殊处理**：`arrayInstrumentations` 里哪些方法被改写、为什么（`push`/`pop` 的 length 依赖、
   `includes`/`indexOf` 的 raw 值回退）。给出 `file:line`。
9. **`ref` 被塞进 `reactive` 对象时**，`proxyRefs` 或 `get` 拦截器里的 `isRef` 判断在哪、为什么要 `unref`？
10. **`effectScope` 解决什么问题**：`scope.run()` 怎么让内部所有 effect 挂到 scope 上，
    `scope.stop()` 怎么递归停掉？

---

## 3. 已核实的锚点种子（你必须自己再验一遍行号）

总控已用 `grep` 核实下列符号存在。**行号仅供参考，你要重新 `grep -n` 确认后写入文档。**

| 符号 | 位置（待复验） |
| --- | --- |
| `export let activeSub` | [`packages/reactivity/src/effect.ts:39`](../../../../vue/packages/reactivity/src/effect.ts#L39) |
| `export class ReactiveEffect` | [`packages/reactivity/src/effect.ts:87`](../../../../vue/packages/reactivity/src/effect.ts#L87) |
| `export function batch` | [`packages/reactivity/src/effect.ts:251`](../../../../vue/packages/reactivity/src/effect.ts#L251) |
| `export function startBatch` | [`packages/reactivity/src/effect.ts:265`](../../../../vue/packages/reactivity/src/effect.ts#L265) |
| `export function endBatch` | [`packages/reactivity/src/effect.ts:273`](../../../../vue/packages/reactivity/src/effect.ts#L273) |
| `export function refreshComputed` | [`packages/reactivity/src/effect.ts:376`](../../../../vue/packages/reactivity/src/effect.ts#L376) |
| `export function effect` | [`packages/reactivity/src/effect.ts:484`](../../../../vue/packages/reactivity/src/effect.ts#L484) |
| `export function stop` | [`packages/reactivity/src/effect.ts:512`](../../../../vue/packages/reactivity/src/effect.ts#L512) |
| `export let shouldTrack` | [`packages/reactivity/src/effect.ts:519`](../../../../vue/packages/reactivity/src/effect.ts#L519) |
| `export function onEffectCleanup` | [`packages/reactivity/src/effect.ts:558`](../../../../vue/packages/reactivity/src/effect.ts#L558) |
| `export class Link` | [`packages/reactivity/src/dep.ts:32`](../../../../vue/packages/reactivity/src/dep.ts#L32) |
| `export class Dep` | [`packages/reactivity/src/dep.ts:67`](../../../../vue/packages/reactivity/src/dep.ts#L67) |
| `notify(` | [`packages/reactivity/src/dep.ts:173`](../../../../vue/packages/reactivity/src/dep.ts#L173) |
| `function addSub` | [`packages/reactivity/src/dep.ts:207`](../../../../vue/packages/reactivity/src/dep.ts#L207) |
| `export function track` | [`packages/reactivity/src/dep.ts:262`](../../../../vue/packages/reactivity/src/dep.ts#L262) |
| `export function trigger` | [`packages/reactivity/src/dep.ts:294`](../../../../vue/packages/reactivity/src/dep.ts#L294) |
| `export function getDepFromReactive` | [`packages/reactivity/src/dep.ts:391`](../../../../vue/packages/reactivity/src/dep.ts#L391) |
| `class BaseReactiveHandler` | [`packages/reactivity/src/baseHandlers.ts:49`](../../../../vue/packages/reactivity/src/baseHandlers.ts#L49) |
| `class MutableReactiveHandler` | [`packages/reactivity/src/baseHandlers.ts:137`](../../../../vue/packages/reactivity/src/baseHandlers.ts#L137) |
| `export const mutableHandlers` | [`packages/reactivity/src/baseHandlers.ts:251`](../../../../vue/packages/reactivity/src/baseHandlers.ts#L251) |
| `export const mutableCollectionHandlers` | [`packages/reactivity/src/collectionHandlers.ts:298`](../../../../vue/packages/reactivity/src/collectionHandlers.ts#L298) |
| `export function reactive` | [`packages/reactivity/src/reactive.ts:87`](../../../../vue/packages/reactivity/src/reactive.ts#L87) |
| `export function ref` | [`packages/reactivity/src/ref.ts:64`](../../../../vue/packages/reactivity/src/ref.ts#L64) |
| `class RefImpl` | [`packages/reactivity/src/ref.ts:114`](../../../../vue/packages/reactivity/src/ref.ts#L114) |
| `export function triggerRef` | [`packages/reactivity/src/ref.ts:192`](../../../../vue/packages/reactivity/src/ref.ts#L192) |
| `export function proxyRefs` | [`packages/reactivity/src/ref.ts:277`](../../../../vue/packages/reactivity/src/ref.ts#L277) |
| `export function toRefs` | [`packages/reactivity/src/ref.ts:361`](../../../../vue/packages/reactivity/src/ref.ts#L361) |
| `export class ComputedRefImpl` | [`packages/reactivity/src/computed.ts:47`](../../../../vue/packages/reactivity/src/computed.ts#L47) |
| `export class EffectScope` | [`packages/reactivity/src/effectScope.ts:6`](../../../../vue/packages/reactivity/src/effectScope.ts#L6) |
| `export function effectScope` | [`packages/reactivity/src/effectScope.ts:207`](../../../../vue/packages/reactivity/src/effectScope.ts#L207) |

---

## 4. 正文结构（严格照此写）

```
## 1. 一句话总览
## 2. 时序图
## 3. 分阶段详解
## 4. 关键数据结构 / 对象模型
## 5. 排查手段
## 6. 与其他流程的衔接
## 7. 锚点表
```

- **第 2 节**：一张 ```mermaid 图，画「读值 → track → 依赖登记」和「写值 → trigger → notify」两条路径。
  陷阱：节点文本含 `()` `[]` 要用引号包起来；stateDiagram 的迁移标签**不能用半角冒号**，用全角 `：`
- **第 3 节**分阶段建议：① 创建响应式对象 → ② 读值收集 → ③ 写值触发 → ④ 批处理与去重 →
  ⑤ computed 二级链路 → ⑥ effect/stop/scope
- **第 4 节**：画出 `Dep ↔ Link ↔ Subscriber` 的对象图，列关键字段与含义
- **第 5 节**：怎么在本地确认行为。⚠️ 本树**没有 node_modules**。
  允许的做法：写最小脚本到 `/tmp/vue-probe/`，用 `node --experimental-strip-types` 直接跑
  `packages/reactivity/src`（该包零外部依赖）。**禁止 `pnpm install`**。
  给 1–2 个可复现片段，并**贴真实输出**；跑不通就写 open_questions
- **第 6 节**：逐一呼应 front-matter 的 handoff（本文件至少要 `H-REACT-TO-SCHED` out）
- **第 7 节**：锚点表 `| 符号 | 文件:行号 | 作用 |`，这是脚本校验的依据

## 5. front-matter（照抄后填空）

```yaml
---
doc_id: FLOW-01
title: 响应式系统：track / trigger / effect 全链路
owner: vue-react
status: done
confidence: high
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in: ["..."]
scope_out: ["..."]
entry_anchor: "reactive @ packages/reactivity/src/reactive.ts:87"
exit_anchor:  "endBatch @ packages/reactivity/src/effect.ts:273"
handoff:
  - peer: FLOW-02
    direction: out
    anchor_id: "H-REACT-TO-SCHED"
    from: "Dep.notify → Subscriber.notify 触发组件 Job"
    to:   "queueJob(job) 入队"
open_questions: []
---
```

## 6. 交付前自检

- [ ] 10 个必答问题全部回答，或明确进 `open_questions`
- [ ] 7 个 `## ` 标题一字不差
- [ ] 每个 `file:line` 我都重新 grep 过
- [ ] 没有出现本树不存在的符号（`activeEffect`、`Dep.target`、`trackEffects`）
- [ ] 正文 250–450 行
- [ ] 只改了 `docs/01-reactivity-system.md` 一个文件，没碰源码
